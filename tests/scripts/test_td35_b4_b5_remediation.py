"""
tests/scripts/test_td35_b4_b5_remediation.py
-----------------------------------------------
TD-35 Stage 2 remediation of the integrated pre-adoption review:

  B-4  a database with a NEW durable transition is never published without
       its verified_run evidence in the same compare-and-swap publication;
       a failed verification step is never followed by publication.
  B-5  the legacy `legacy_unattributed` fusion bootstrap is permanently
       retired: a database with no populate run -- including one restored
       without the Stage 2 tables -- is rejected.

Everything runs on DISPOSABLE files: local bare git repositories, a local
directory standing in for the release, temporary SQLite databases.
"""

import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import yaml  # noqa: E402

from scripts import db_publication as cli  # noqa: E402
from scripts import fuse_events  # noqa: E402
from src.fusion.engine import FusionEngine  # noqa: E402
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
from src.pipeline import fusion_input_gate, run_ledger  # noqa: E402
from tests.scripts.test_td35_manifest_v2 import V2Fixture  # noqa: E402
from tests.scripts.test_td35_scope_b_publication import LocalRemote, decrypted, load, make_db  # noqa: E402
from tests.scripts.test_td35_scope_c_fusion_gate import CANONICAL_TABLES, GateFixture  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORKFLOWS = os.path.join(REPO, ".github", "workflows")
VERIFIER = pub.Identity("Research Pipeline", "77.1")


# ======================================================================
# B-4 fixtures
# ======================================================================

class B4Fixture(LocalRemote):
    def populated_db(self):
        from tests.scripts.test_td35_stage2_run_ledger import Fixture
        fixture = Fixture()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        code, _ = fixture.run_cli()
        self.assertEqual(code, 0)
        return fixture.db

    def start(self):
        """Bootstrap with a database holding one confirmed v2 run, then a verifier job downloads it."""
        path, ledger_git = self.writer("operator")
        seed = os.path.join(path, "seed.db")
        shutil.copy(self.populated_db(), seed)
        pub.bootstrap(ledger_git, self.store, seed, pub.sha256_file(seed), pub.Identity("operator", "boot"))
        return self.job("verifier")

    def run_row(self, db):
        conn = sqlite3.connect(db)
        try:
            return conn.execute("SELECT run_id, state, durable_at, durable_verified_by_run FROM pipeline_runs "
                                "ORDER BY started_at DESC LIMIT 1").fetchone()
        finally:
            conn.close()

    def pending(self, state):
        return json.loads(load(state))["pending"]

    def assert_nothing_published(self, head_before):
        self.assertEqual(self.remote_ledger()[0], head_before)

    def assert_no_new_durable_without_evidence(self, db, state):
        """The B-4 invariant, checked directly: a durable row from this job has its pending event."""
        row = self.run_row(db)
        if row[1] == "durable":
            events = [p for p in self.pending(state) if p["type"] == "verified_run"]
            self.assertEqual([(p["run_id"], p["verified_at"]) for p in events], [(row[0], row[2])])


class FailingCommit(sqlite3.Connection):
    def commit(self):
        raise sqlite3.OperationalError("disk I/O error (injected at commit)")


class CommitThenFail(sqlite3.Connection):
    def commit(self):
        super().commit()
        raise KeyboardInterrupt("killed right after the durable commit (injected)")


def connect_with(factory):
    real = sqlite3.connect

    def connect(path, *args, **kwargs):
        if str(path).startswith("file:"):
            return real(path, *args, **kwargs)
        return real(path, *args, factory=factory, **kwargs)
    return mock.patch.object(pub.sqlite3, "connect", side_effect=connect)


# ======================================================================
# B-4 failure injection
# ======================================================================

class TestB4FailureInjection(B4Fixture):
    def assert_failed_cleanly(self, ledger_git, db, state, expected=Exception):
        before_hash, before_state = pub.sha256_file(db), load(state)
        with self.assertRaises(expected):
            pub.verify_durability(ledger_git, db, state, VERIFIER)
        self.assertEqual(self.run_row(db)[1], "confirmed")                 # durable rolled back
        self.assertEqual(pub.sha256_file(db), before_hash)                 # database byte-identical
        self.assertEqual(load(state), before_state)                        # no evidence saved
        # Nothing to publish: the database is exactly the downloaded asset.
        self.assertEqual(pub.publish(ledger_git, self.store, db, state, VERIFIER)["status"], "unchanged")

    def test_1_ledger_event_admission_failure_rolls_the_durable_state_back(self):
        ledger_git, db, state = self.start()
        # Real admission failure: the verifier's clock is behind the ledger (durable_at before its last entry).
        with mock.patch.object(run_ledger, "_now", return_value="2000-01-01T00:00:00.000000+00:00"):
            self.assert_failed_cleanly(ledger_git, db, state, pub.PublicationError)

    def test_2_failure_saving_the_pending_state_rolls_the_durable_state_back(self):
        ledger_git, db, state = self.start()
        with mock.patch.object(pub, "write_state", side_effect=OSError("disk full (injected)")):
            self.assert_failed_cleanly(ledger_git, db, state, OSError)

    def test_3a_sqlite_failure_inside_the_durability_transaction(self):
        ledger_git, db, state = self.start()
        real = run_ledger._verify_durability

        def write_then_fail(conn, *args):
            real(conn, *args)                                              # the durable UPDATE happened
            raise sqlite3.OperationalError("database is locked (injected)")
        with mock.patch.object(run_ledger, "_verify_durability", side_effect=write_then_fail):
            self.assert_failed_cleanly(ledger_git, db, state, sqlite3.OperationalError)

    def test_3b_sqlite_failure_at_commit_withdraws_the_saved_evidence(self):
        ledger_git, db, state = self.start()
        with connect_with(FailingCommit):
            self.assert_failed_cleanly(ledger_git, db, state, sqlite3.OperationalError)

    def test_4_exception_after_the_durable_commit_is_caught_at_publish(self):
        ledger_git, db, state = self.start()
        head = self.remote_ledger()[0]
        with connect_with(CommitThenFail):
            with self.assertRaises(KeyboardInterrupt):
                pub.verify_durability(ledger_git, db, state, VERIFIER)
        self.assertEqual(self.run_row(db)[1], "durable")                   # committed before the "kill"
        self.assertEqual(self.pending(state), [])                          # the evidence was withdrawn
        assets_before = sorted(os.listdir(self.store.directory))
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.publish(ledger_git, self.store, db, state, VERIFIER)
        self.assertEqual(ctx.exception.reason, "durability_evidence_missing")
        self.assert_nothing_published(head)
        self.assertEqual(sorted(os.listdir(self.store.directory)), assets_before)   # nothing even uploaded

    def test_5_failed_verify_step_leaves_a_durable_database_that_cannot_be_published(self):
        # The pre-B-4 code path: the Stage 2 rule commits durable, the event is never saved.
        ledger_git, db, state = self.start()
        head = self.remote_ledger()[0]
        conn = sqlite3.connect(db)
        run_ledger.verify_prior_durability(conn, pub.STAGE, "Research Pipeline:77.1")
        conn.close()
        self.assertEqual(self.run_row(db)[1], "durable")
        store = "dir:" + self.store.directory
        args = ["--db", db, "--state", state, "--git-dir", ledger_git.repo_dir, "--store", store,
                "--workflow", VERIFIER.workflow, "--workflow-run", VERIFIER.workflow_run]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(["publish", *args]), pub.EXIT_FAIL_CLOSED)
        self.assertIn("REFUSED (durability_evidence_missing)", err.getvalue())
        self.assert_nothing_published(head)
        # The same failure through the CLI verify step: a nonzero exit.
        ledger_2, db_2, state_2 = self.job("verifier-2")
        with mock.patch.object(run_ledger, "_now", return_value="2000-01-01T00:00:00.000000+00:00"), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertNotEqual(cli.main(["verify-durability", "--db", db_2, "--state", state_2,
                                          "--git-dir", ledger_2.repo_dir, "--workflow", "wf",
                                          "--workflow-run", "1"]), 0)

    def test_pending_event_without_its_committed_durable_row_cannot_be_recorded(self):
        ledger_git, db, state = self.start()
        pub.verify_durability(ledger_git, db, state, VERIFIER)
        conn = sqlite3.connect(db)                                         # the durable row "did not commit"
        conn.execute("UPDATE pipeline_runs SET state = 'confirmed', durable_at = NULL, "
                     "durable_verified_by_run = NULL")
        conn.commit()
        conn.close()
        head = self.remote_ledger()[0]
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.publish(ledger_git, self.store, db, state, VERIFIER)
        self.assertEqual(ctx.exception.reason, "durability_evidence_mismatch")
        self.assert_nothing_published(head)

    def test_7_success_publishes_the_durable_state_and_its_ledger_event_together(self):
        ledger_git, db, state = self.start()
        outcome = pub.verify_durability(ledger_git, db, state, VERIFIER)
        self.assertEqual(outcome["queued"], ["verified_run"])
        self.assert_no_new_durable_without_evidence(db, state)
        result = pub.publish(ledger_git, self.store, db, state, VERIFIER)
        _, ledger = self.remote_ledger()
        run_id, run_state, durable_at, by = self.run_row(db)
        verified = ledger.entries[-2]
        self.assertEqual((verified["type"], verified["run_id"], verified["verified_at"]),
                         ("verified_run", run_id, durable_at))
        self.assertEqual(ledger.pointer["new_sha256"], result["sha256"])
        # the published bytes say durable (M09: the asset is encrypted; decrypted with the test key)
        published = decrypted(os.path.join(self.store.directory, result["asset"]), self.root)
        self.assertEqual(self.run_row(published)[1:3], ("durable", durable_at))

    def test_8_cas_rejection_publishes_neither_the_durable_state_nor_the_event(self):
        ledger_git, db, state = self.start()
        git_w, db_w, state_w = self.job("writer")
        pub.verify_durability(ledger_git, db, state, VERIFIER)
        make_db(db_w, (7,))
        winner = pub.publish(git_w, self.store, db_w, state_w, pub.Identity("daily", "1"))
        with self.assertRaises(pub.CasRejected):
            pub.publish(ledger_git, self.store, db, state, VERIFIER)
        _, ledger = self.remote_ledger()
        self.assertEqual(ledger.pointer["new_sha256"], winner["sha256"])
        self.assertEqual(ledger.verified, {})
        path, reader = self.writer("reader")
        current = os.path.join(path, "current.db")
        pub.download(reader, self.store, current, None)
        self.assertEqual(self.run_row(current)[1], "confirmed")            # the current database is not durable

    def test_9_a_fresh_job_retries_the_verification_safely(self):
        ledger_git, db, state = self.start()
        git_w, db_w, state_w = self.job("writer")
        pub.verify_durability(ledger_git, db, state, VERIFIER)
        conn = sqlite3.connect(db_w)
        conn.execute("CREATE TABLE IF NOT EXISTS daily_marker (x)")
        conn.commit()
        conn.close()
        pub.publish(git_w, self.store, db_w, state_w, pub.Identity("daily", "1"))
        with self.assertRaises(pub.CasRejected):
            pub.publish(ledger_git, self.store, db, state, VERIFIER)
        retry_git, retry_db, retry_state = self.job("verifier-retry")      # downloads the CURRENT pointer
        self.assertEqual(self.run_row(retry_db)[1], "confirmed")
        retry = pub.Identity("Research Pipeline", "78.1")
        self.assertEqual(pub.verify_durability(retry_git, retry_db, retry_state, retry)["queued"], ["verified_run"])
        result = pub.publish(retry_git, self.store, retry_db, retry_state, retry)
        _, ledger = self.remote_ledger()
        self.assertEqual(len(ledger.verified), 1)
        self.assertEqual(ledger.pointer["new_sha256"], result["sha256"])
        self.assertEqual(next(iter(ledger.verified.values()))["workflow_run"], "78.1")

    def test_preexisting_durable_runs_with_ledger_evidence_still_publish(self):
        ledger_git, db, state = self.start()
        pub.verify_durability(ledger_git, db, state, VERIFIER)
        pub.publish(ledger_git, self.store, db, state, VERIFIER)
        git_n, db_n, state_n = self.job("next")                             # durable from an earlier job
        make_db(db_n, (5,))
        self.assertEqual(pub.publish(git_n, self.store, db_n, state_n, pub.Identity("daily", "2"))["status"],
                         "published")


class TestB4WorkflowGuard(unittest.TestCase):
    def steps(self, name):
        with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        return [s for job in doc["jobs"].values() for s in job.get("steps", [])]

    def test_6_pipeline_publication_is_skipped_after_a_failed_verification(self):
        by_name = {s["name"]: s for s in self.steps("pipeline.yml")}
        verify = by_name["Verify durability of the previous populate run (TD-35 Stage 2)"]
        publish = by_name["Publish database (content-addressed asset + compare-and-swap pointer)"]
        self.assertEqual(verify["id"], "verify_durability")
        self.assertNotIn("continue-on-error", verify)
        self.assertEqual(publish["if"], "always() && steps.verify_durability.outcome == 'success'")
        # Unrelated stage failures still publish (stages are continue-on-error; `always()` is kept).
        self.assertTrue(all(s.get("continue-on-error") for s in self.steps("pipeline.yml")
                            if s.get("id", "").startswith("s") and s["id"][1:].isdigit()))
        # The dashboard is committed only after a successful publication.
        self.assertEqual(by_name["Commit the rebuilt dashboard"]["if"], "always() && steps.publish.outcome == 'success'")

    def test_every_workflow_that_verifies_durability_guards_its_publication(self):
        for name in sorted(os.listdir(WORKFLOWS)):
            if not name.endswith(".yml"):
                continue
            steps = self.steps(name)
            runs = [s.get("run", "") or "" for s in steps]
            verify = [i for i, r in enumerate(runs) if "db_publication.py verify-durability" in r]
            if not verify:
                continue
            publish = [i for i, r in enumerate(runs) if "db_publication.py publish" in r]
            with self.subTest(workflow=name):
                self.assertEqual(len(publish), 1)
                self.assertGreater(publish[0], verify[0])
                condition = steps[publish[0]].get("if")
                # Either the default (success(): skipped after ANY failed step) or an explicit guard.
                self.assertIn(condition, (None, "always() && steps.verify_durability.outcome == 'success'"))
                self.assertNotIn("continue-on-error", steps[verify[0]])
        self.assertIsNone(next(s for s in self.steps("populate_events.yml")
                               if "db_publication.py publish" in (s.get("run") or "")).get("if"))


# ======================================================================
# B-5: legacy bootstrap permanently retired
# ======================================================================

class TestB5BootstrapRetired(GateFixture):
    def legacy_reports(self):
        from tests.scripts.test_td35_scope_c_fusion_gate import TestBootstrap
        TestBootstrap.save_legacy_reports(self)

    def tables(self):
        return {r[0] for r in self.sql("SELECT name FROM sqlite_master WHERE type = 'table'")}

    def test_1_database_without_run_tables_is_rejected(self):
        self.legacy_reports()
        self.assertFalse({"pipeline_runs", "pipeline_run_staging", "pipeline_run_consumption"} & self.tables())
        out = self.assert_rejected("no_populate_run")
        self.assertIn("legacy_unattributed", out)
        self.assertEqual(self.consumptions(), [])

    def test_2_database_with_empty_run_tables_is_rejected(self):
        self.legacy_reports()
        self.ledger_conn().close()                                          # creates empty run tables
        conn = sqlite3.connect(self.db)
        fusion_input_gate.initialize_consumption_schema(conn)
        conn.commit()
        conn.close()
        self.assert_rejected("no_populate_run")

    def test_3_database_with_runs_of_other_stages_only_is_rejected(self):
        self.legacy_reports()
        self.ledger_conn().close()
        self.sql("INSERT INTO pipeline_runs (run_id, stage, state, started_at, confirmed_at) VALUES "
                 "('run-o', 'other_stage', 'confirmed', '2026-11-11T00:00:00+00:00', '2026-11-11T00:01:00+00:00')")
        self.assert_rejected("no_populate_run")

    def test_5_failed_orphaned_or_started_runs_are_rejected(self):
        self.legacy_reports()
        for state in ("failed", "orphaned", "started", "superseded_unconfirmed"):
            with self.subTest(state):
                conn = self.ledger_conn()
                conn.execute("DELETE FROM pipeline_runs")
                conn.execute("INSERT INTO pipeline_runs (run_id, stage, state, started_at) "
                             "VALUES ('run-x', 'populate_events', ?, '2026-11-11T00:00:00+00:00')", (state,))
                conn.commit()
                conn.close()
                out = self.assert_rejected("no_committed_output")
                self.assertNotIn("BOOTSTRAP", out)

    def test_6_restored_database_without_the_stage2_tables_is_rejected(self):
        self.run_cli()
        self.assertEqual(self.fuse()[0], 0)                                 # a normal attributed cycle
        for table in ("pipeline_run_consumption", "pipeline_run_staging", "pipeline_runs"):
            self.sql(f"DROP TABLE {table}")                                 # "restored" without Stage 2 tables
        out = self.assert_rejected("no_populate_run")
        self.assertNotIn("BOOTSTRAP", out)

    def test_8_a_valid_confirmed_v2_run_is_admitted(self):
        self.run_cli()
        code, out = self.fuse()
        self.assertEqual(code, 0, out)
        (run_id, state, digest, bootstrap, *_), = self.consumptions()
        self.assertEqual((run_id, state, bootstrap), (self.latest_run()[0], "confirmed", 0))

    def test_9_a_rejected_gate_loads_nothing_and_writes_no_canonical_state(self):
        self.run_cli()
        self.assertEqual(self.fuse()[0], 0)
        before = self.canonical_snapshot()
        for table in ("pipeline_run_consumption", "pipeline_run_staging", "pipeline_runs"):
            self.sql(f"DROP TABLE {table}")
        self.assert_rejected("no_populate_run")                             # asserts load/process/persist uncalled
        after = self.canonical_snapshot()
        for table in CANONICAL_TABLES[:-1]:                                 # consumption table was dropped on purpose
            self.assertEqual(after[table], before[table], table)

    def test_10_no_cli_environment_or_construction_path_restores_the_exception(self):
        with self.assertRaises(run_ledger.LedgerError):
            fusion_input_gate.AdmittedInput(bootstrap=True, consumed_run_id=None, consumed_state="legacy_unattributed",
                                            consumed_digest=None, verified_at="2026-11-11T00:00:00+00:00")
        with self.assertRaises(run_ledger.LedgerError):
            fusion_input_gate.AdmittedInput(bootstrap=False, consumed_run_id=None, consumed_state="confirmed",
                                            consumed_digest=None, verified_at="2026-11-11T00:00:00+00:00")
        options = [a.option_strings for a in fuse_events_parser_actions()]
        flat = " ".join(o for opts in options for o in opts)
        for word in ("bootstrap", "legacy", "unattributed", "skip", "bypass", "no-gate"):
            self.assertNotIn(word, flat)
        for path in ("scripts/fuse_events.py", "src/pipeline/fusion_input_gate.py"):
            with open(os.path.join(REPO, path), encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn("os.environ", text, path)
            self.assertNotIn("getenv", text, path)
        for name in ("fuse_events.yml", "pipeline.yml"):
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
                self.assertNotIn("legacy_unattributed", handle.read(), name)
        self.legacy_reports()
        with mock.patch.dict(os.environ, {"LEGACY_UNATTRIBUTED": "1", "FUSION_BOOTSTRAP": "1",
                                          "ALLOW_LEGACY_BOOTSTRAP": "true"}):
            self.assert_rejected("no_populate_run")


def fuse_events_parser_actions():
    """The argparse actions of fuse_events.main, captured without running it."""
    captured = {}
    real = fuse_events.argparse.ArgumentParser.parse_args

    def capture(parser, *args, **kwargs):
        captured["actions"] = list(parser._actions)
        raise SystemExit(0)
    with mock.patch.object(fuse_events.argparse.ArgumentParser, "parse_args", capture):
        try:
            fuse_events.main()
        except SystemExit:
            pass
    assert real is not None
    return captured["actions"]


class TestB5V1Rejected(V2Fixture):
    def test_4_a_v1_run_is_rejected_for_consumption(self):
        self.stage_v1_instead()
        out = self.assert_rejected("manifest_v1_incomplete")
        self.assertNotIn("BOOTSTRAP", out)


class TestB5RepeatedPublication(B4Fixture):
    def fuse(self, db, apply=True):
        argv = sys.argv
        sys.argv = ["fuse_events.py", "--db", db, "--max-db-mb", "500", *(["--apply"] if apply else [])]
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), \
                    mock.patch.object(fuse_events, "load_reports") as load_reports, \
                    mock.patch.object(FusionEngine, "process_batch") as process:
                code = fuse_events.main()
            return code, out.getvalue(), load_reports.called or process.called
        finally:
            sys.argv = argv

    def test_7_repeated_publication_of_a_restored_database_never_restores_eligibility(self):
        ledger_git, db, state = self.start()                                # a database with a confirmed v2 run
        conn = sqlite3.connect(db)
        for table in ("pipeline_run_staging", "pipeline_runs"):
            conn.execute(f"DROP TABLE {table}")                             # a "restore" without Stage 2 tables
        conn.commit()
        conn.close()
        pub.publish(ledger_git, self.store, db, state, pub.Identity("restore", "1"))
        for round_ in range(1, 4):
            with self.subTest(round=round_):
                job_git, job_db, job_state = self.job(f"fusion-{round_}")
                code, out, worked = self.fuse(job_db)
                self.assertEqual(code, 3, out)
                self.assertIn("REFUZ INTRARE FUZIUNE (no_populate_run)", out)
                self.assertFalse(worked)
                # The rejected fusion may only have added EMPTY ledger tables; publishing that again
                # must not make the next round eligible either.
                pub.publish(job_git, self.store, job_db, job_state, pub.Identity("republish", str(round_)))


if __name__ == "__main__":
    unittest.main()
