"""
tests/scripts/test_publication_hardening.py
----------------------------------------------
Hardening of the database publication protocol after the TD-35 Stage 2
reviews (findings L-3 and L-4):

  L-3  the outcome of a ledger push is decided from what the REMOTE shows,
       not from the push's exit code: an accepted push that someone else
       builds on is still a publication; a push whose response was lost is
       accepted; a remote REFUSAL (permission, branch rule, hook) is not
       reported as a lost compare-and-swap race.
  L-4  durability is asserted only about the run the fusion gate would
       consume: the latest committed populate run under the gate's ordering
       rule; ambiguous order asserts nothing.

Disposable fixtures only: local bare git repositories, a directory standing
in for the release, temporary SQLite files.
"""

import contextlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import db_publication as cli  # noqa: E402
from src.pipeline import db_publication as pub  # noqa: E402


# M09 (A8): publish and bootstrap now refuse without an encryption key and publish only
# db-publication-v2 assets. These tests exercise the publication protocol with a FIXED,
# TEST-ONLY key supplied through the module's key hook; no environment variable is set.
from src.pipeline import db_encryption as _db_encryption  # noqa: E402

TEST_KEY = _db_encryption.EncryptionKey(bytes(range(32)))
_KEY_HOOK = mock.patch.object(pub, "_default_key", lambda: TEST_KEY)


def setUpModule():
    _KEY_HOOK.start()


def tearDownModule():
    _KEY_HOOK.stop()
from tests.scripts.test_td35_scope_b_publication import LocalRemote, git, load, make_db  # noqa: E402

VERIFIER = pub.Identity("Research Pipeline", "91.1")


def failure(cmd, text=b"fatal: unable to access remote: connection timed out"):
    return subprocess.CompletedProcess(cmd, 128, b"", text)


class PushFixture(LocalRemote):
    def start(self):
        """Bootstrap, one writer job, and a commit of its own ready to push."""
        self.bootstrap()
        ledger_git, db, state = self.job("writer-a")
        base = json.loads(load(state))["ledger_commit"]
        commit = ledger_git.commit(base, ledger_git.read(base), "candidate")
        return ledger_git, base, commit

    def remote_head(self):
        return git("-C", self.bare, "rev-parse", f"refs/heads/{pub.LEDGER_BRANCH}").strip()


class TestPushOutcomeFromTheRemote(PushFixture):
    def test_accepted_push_that_another_writer_builds_on_is_still_published(self):
        ledger_git, base, commit = self.start()
        _, other = self.writer("other")
        real, state = subprocess.run, {"overtaken": None}

        def overtake_after_push(cmd, **kwargs):
            result = real(cmd, **kwargs)
            if "push" in cmd and result.returncode == 0 and state["overtaken"] is None:
                other.fetch()
                later = other.commit(commit, other.read(commit), "built on top")
                other.push(later, commit)
                state["overtaken"] = later
            return result
        ledger_git._run = overtake_after_push
        ledger_git.push(commit, base)                                    # must NOT raise
        self.assertEqual(self.remote_head(), state["overtaken"])         # the head is the later commit ...
        self.assertTrue(ledger_git.contains(commit))                     # ... and it contains ours

    def test_push_whose_response_was_lost_is_accepted(self):
        ledger_git, base, commit = self.start()
        real, pushes = subprocess.run, []

        def land_but_report_failure(cmd, **kwargs):
            if "push" not in cmd:
                return real(cmd, **kwargs)
            pushes.append(cmd)
            if len(pushes) == 1:
                real(cmd, **kwargs)                                      # it reaches the remote ...
            return failure(cmd)                                          # ... but the client never hears back
        ledger_git._run = land_but_report_failure
        ledger_git.push(commit, base)                                    # must NOT raise
        self.assertEqual(len(pushes), 3)                                 # the identical push was re-sent
        self.assertEqual(self.remote_head(), commit)

    def test_transport_failure_that_never_landed_is_a_failure_not_a_publication(self):
        ledger_git, base, commit = self.start()
        real = subprocess.run
        ledger_git._run = lambda cmd, **kwargs: failure(cmd) if "push" in cmd else real(cmd, **kwargs)
        with self.assertRaises(pub.PublicationError) as ctx:
            ledger_git.push(commit, base)
        self.assertEqual(ctx.exception.reason, "push_failed")
        self.assertNotIsInstance(ctx.exception, pub.CasRejected)
        self.assertEqual(self.remote_head(), base)

    def test_unrelated_commit_is_not_contained(self):
        ledger_git, base, commit = self.start()
        self.assertTrue(ledger_git.contains(base))
        self.assertFalse(ledger_git.contains(commit))                    # never pushed
        fresh_remote = LocalRemote()
        fresh_remote.setUp()
        self.addCleanup(fresh_remote.tearDown)
        _, nothing = fresh_remote.writer("w")
        self.assertFalse(nothing.contains(commit))                       # no branch at all


class TestRemoteRefusalIsNotALostRace(PushFixture):
    def refuse_updates(self):
        """A server-side rule that declines every update of the ledger branch (as a branch rule would)."""
        hook = os.path.join(self.bare, "hooks", "update")
        with open(hook, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("#!/bin/sh\necho 'refused by a branch rule (test)' >&2\nexit 1\n")
        os.chmod(hook, 0o755)

    def test_refused_fast_forward_is_push_refused_with_the_remote_message(self):
        ledger_git, base, commit = self.start()
        self.refuse_updates()
        with self.assertRaises(pub.PublicationError) as ctx:
            ledger_git.push(commit, base)
        self.assertEqual(ctx.exception.reason, "push_refused")
        self.assertNotIsInstance(ctx.exception, pub.CasRejected)
        self.assertEqual(ctx.exception.exit_code, pub.EXIT_FAIL_CLOSED)
        self.assertIn("NOT PUBLISHED", ctx.exception.detail)
        self.assertIn("not a lost race", ctx.exception.detail)
        self.assertEqual(self.remote_head(), base)                       # nothing moved

    def test_publish_reports_a_refusal_as_refused_and_claims_nothing(self):
        self.bootstrap()
        ledger_git, db, state = self.job("writer-a")
        make_db(db, (2,))
        self.refuse_updates()
        state_before = load(state)
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.publish(ledger_git, self.store, db, state, pub.Identity("wf", "1"))
        self.assertEqual(ctx.exception.reason, "push_refused")
        self.assertEqual(load(state), state_before)                      # the state never claims publication
        self.assertEqual(len(self.remote_ledger()[1].entries), 1)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli.main(["publish", "--db", db, "--state", state, "--git-dir", ledger_git.repo_dir,
                             "--store", "dir:" + self.store.directory, "--workflow", "wf", "--workflow-run", "1"])
        self.assertIn("REFUSED (push_refused)", err.getvalue())
        self.assertEqual(code, pub.EXIT_FAIL_CLOSED)                     # 3, not the CAS exit code 4

    def test_a_real_race_is_still_a_compare_and_swap_rejection(self):
        self.bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        git_b, db_b, state_b = self.job("writer-b")
        make_db(db_a, (2,))
        make_db(db_b, (3,))
        pub.publish(git_a, self.store, db_a, state_a, pub.Identity("a", "1"))
        with self.assertRaises(pub.CasRejected) as ctx:
            pub.publish(git_b, self.store, db_b, state_b, pub.Identity("b", "1"))
        self.assertEqual(ctx.exception.exit_code, pub.EXIT_CAS_REJECTED)

    def test_refused_bootstrap_is_not_a_lost_race_either(self):
        path, ledger_git = self.writer("operator")
        db = make_db(os.path.join(path, "seed.db"))
        self.refuse_updates()
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.bootstrap(ledger_git, self.store, db, pub.sha256_file(db), pub.Identity("operator", "boot"))
        self.assertEqual(ctx.exception.reason, "push_refused")


class TestDurabilityRunSelection(LocalRemote):
    """L-4: durability follows the fusion gate's ordering rule; ambiguity asserts nothing."""

    def populated_db(self, runs=1):
        from tests.scripts.test_td35_stage2_run_ledger import Fixture
        fixture = Fixture()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        for _ in range(runs):
            self.assertEqual(fixture.run_cli()[0], 0)
        return fixture

    def job_with(self, fixture):
        path, ledger_git = self.writer("operator")
        seed = os.path.join(path, "seed.db")
        shutil.copy(fixture.db, seed)
        pub.bootstrap(ledger_git, self.store, seed, pub.sha256_file(seed), pub.Identity("operator", "boot"))
        return self.job("verifier")

    def states(self, db):
        conn = sqlite3.connect(db)
        try:
            return [r[0] for r in conn.execute("SELECT state FROM pipeline_runs ORDER BY started_at, run_id")]
        finally:
            conn.close()

    def test_latest_committed_run_is_selected_like_the_gate(self):
        fixture = self.populated_db(runs=2)
        conn = sqlite3.connect(fixture.db)
        run_id, state, recipe = pub._latest_staged_run(conn)[0]
        latest = conn.execute("SELECT run_id FROM pipeline_run_staging ORDER BY rowid DESC LIMIT 1").fetchone()[0]
        conn.close()
        self.assertEqual((run_id, recipe), (latest, "populate-manifest-v2"))
        ledger_git, db, state_path = self.job_with(fixture)
        outcome = pub.verify_durability(ledger_git, db, state_path, VERIFIER)
        self.assertEqual(outcome["queued"], ["verified_run"])
        self.assertEqual(self.states(db)[-1], "durable")
        self.assertEqual(json.loads(load(state_path))["pending"][0]["run_id"], latest)

    def assert_nothing_asserted(self, fixture, expected_reason):
        ledger_git, db, state_path = self.job_with(fixture)
        before = pub.sha256_file(db)
        outcome = pub.verify_durability(ledger_git, db, state_path, VERIFIER)
        self.assertIn(expected_reason, outcome["latest"])
        self.assertEqual(outcome["queued"], [])
        self.assertEqual(pub.sha256_file(db), before)                    # the database was not written
        self.assertNotIn("durable", self.states(db))

    def test_equal_started_at_is_ambiguous_and_asserts_nothing(self):
        fixture = self.populated_db(runs=2)
        fixture.sql("UPDATE pipeline_runs SET started_at = (SELECT MAX(started_at) FROM pipeline_runs)")
        self.assert_nothing_asserted(fixture, "ambiguous populate run order")

    def test_commit_order_disagreeing_with_started_at_asserts_nothing(self):
        fixture = self.populated_db(runs=2)
        fixture.sql("UPDATE pipeline_runs SET started_at = '2099-01-01T00:00:00.000000+00:00' "
                    "WHERE run_id = (SELECT run_id FROM pipeline_run_staging ORDER BY rowid LIMIT 1)")
        self.assert_nothing_asserted(fixture, "ambiguous populate run order")

    def test_unreadable_started_at_asserts_nothing(self):
        fixture = self.populated_db(runs=1)
        fixture.sql("UPDATE pipeline_runs SET started_at = 'not-a-time'")
        self.assert_nothing_asserted(fixture, "unreadable started_at")


if __name__ == "__main__":
    unittest.main()
