"""
tests/scripts/test_td35_scope_b_publication.py
-------------------------------------------------
TD-35 Stage 2 scope B: immutable content-addressed database assets, the
hash-chained `db-publication-ledger`, git-ref compare-and-swap publication,
verified reader resolution, durability integration and the workflow migration.

Everything runs against DISPOSABLE local files: a local BARE git repository
stands in for the remote, `LocalDirStore` (and a mocked `gh` runner) for the
release. No real remote, release, workflow or production database is touched.
"""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import yaml  # noqa: E402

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
from src.pipeline import run_ledger  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORKFLOWS = os.path.join(REPO, ".github", "workflows")
T0 = "2026-11-11T10:00:00.000000+00:00"
T1 = "2026-11-11T10:05:00.000000+00:00"
T2 = "2026-11-11T10:10:00.000000+00:00"
OP = pub.Identity("operator", "boot-1")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_db(path, rows=(1,)):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE IF NOT EXISTS t (x)")
    conn.executemany("INSERT INTO t VALUES (?)", [(r,) for r in rows])
    conn.commit()
    conn.close()
    return path


def load(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def decrypted(asset_path, directory):
    """M09 (A8): the plaintext of a published db-publication-v2 asset, decrypted with the TEST key."""
    out = os.path.join(directory, os.path.basename(asset_path) + ".plain")
    _db_encryption.decrypt_file(asset_path, out, TEST_KEY)
    return out


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


# ======================================================================
# Ledger format and validation (pure)
# ======================================================================

def ledger_with(*specs):
    """specs: (kind, recorded_at, fields) built in order through the real constructor."""
    ledger = pub.Ledger()
    for kind, at, fields in specs:
        pub.new_entry(ledger, kind, OP, recorded_at=at, **fields)
    return ledger


A, B, C = "a" * 64, "b" * 64, "c" * 64
STAGED = "populate-output-digest-v2:sha256:" + "d" * 64


def boot(new=A, at=T0):
    return ("publication", at, dict(parent_sha256=None, new_sha256=new, asset=f"marketlens-{new}.db",
                                    release_tag="db-latest", size_bytes=10, bootstrap=True))


def publ(parent, new, at=T1):
    return ("publication", at, dict(parent_sha256=parent, new_sha256=new, asset=f"marketlens-{new}.db",
                                    release_tag="db-latest", size_bytes=10, bootstrap=False))


def verified(asset, run="run-1", digest=STAGED, at=T1):
    return ("verified_run", at, dict(asset_sha256=asset, stage="populate_events", run_id=run,
                                     staged_digest=digest, verified_at=at))


class TestLedgerValidation(unittest.TestCase):
    def lines(self, ledger):
        return ledger.text().split("\n")[:-1]

    def corrupt(self, text, reason="ledger_corrupt"):
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.parse_ledger(text)
        self.assertEqual(ctx.exception.reason, reason, ctx.exception.detail)
        return ctx.exception.detail

    def rehash(self, entry):
        entry["entry_hash"] = pub.compute_entry_hash(entry)
        return pub.canonical(entry)

    def test_empty_ledger_is_structurally_valid_but_has_no_pointer(self):
        ledger = pub.parse_ledger("")
        self.assertIsNone(ledger.pointer)
        self.assertEqual(ledger.entries, [])

    def test_missing_ledger_file_fails_closed(self):
        self.corrupt(None, "ledger_missing")

    def test_bootstrap_publication_and_verification_entries_are_valid(self):
        ledger = ledger_with(boot(), verified(A), publ(A, B, T2))
        parsed = pub.parse_ledger(ledger.text())
        self.assertEqual(parsed.pointer["new_sha256"], B)
        self.assertEqual([e["type"] for e in parsed.entries], ["publication", "verified_run", "publication"])
        self.assertEqual(parsed.entries[1]["prev_entry_hash"], parsed.entries[0]["entry_hash"])

    def test_hashes_are_deterministic_and_documented(self):
        a, b = ledger_with(boot(), publ(A, B)), ledger_with(boot(), publ(A, B))
        self.assertEqual(a.text(), b.text())
        entry = a.entries[1]
        body = {k: v for k, v in entry.items() if k != "entry_hash"}
        self.assertEqual(entry["entry_hash"], hashlib.sha256(json.dumps(
            body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest())

    def test_verification_entries_do_not_move_the_pointer(self):
        ledger = ledger_with(boot(), publ(A, B), verified(B, at=T2))
        self.assertEqual(ledger.pointer["new_sha256"], B)
        self.assertEqual(ledger.pointer["type"], "publication")

    def test_broken_hash_chain_is_rejected(self):
        lines = self.lines(ledger_with(boot(), publ(A, B)))
        second = json.loads(lines[1])
        second["prev_entry_hash"] = "0" * 64
        detail = self.corrupt(lines[0] + "\n" + self.rehash(second) + "\n")
        self.assertIn("hash chain", detail)

    def test_tampered_entry_is_rejected(self):
        lines = self.lines(ledger_with(boot(), publ(A, B)))
        self.corrupt(lines[0] + "\n" + lines[1].replace('"size_bytes":10', '"size_bytes":11') + "\n")

    def test_malformed_or_missing_fields_are_rejected(self):
        base = json.loads(self.lines(ledger_with(boot()))[0])
        cases = {
            "missing field": lambda e: e.pop("workflow"),
            "extra field": lambda e: e.update(extra=1),
            "malformed digest": lambda e: e.update(new_sha256="xyz", asset="marketlens-xyz.db"),
            "empty workflow run": lambda e: e.update(workflow_run=""),
            "naive timestamp": lambda e: e.update(recorded_at="2026-11-11T10:00:00"),
            "wrong seq": lambda e: e.update(seq=1),
            "bootstrap with parent": lambda e: e.update(parent_sha256=B),
        }
        for name, change in cases.items():
            with self.subTest(name):
                entry = json.loads(json.dumps(base))
                change(entry)
                self.corrupt(self.rehash(entry) + "\n")

    def test_invalid_json_noncanonical_and_unterminated_lines_are_rejected(self):
        line = self.lines(ledger_with(boot()))[0]
        self.corrupt("{not json\n")
        self.corrupt(json.dumps(json.loads(line), indent=1).replace("\n", "") + "\n")
        self.corrupt(line)                                   # no trailing newline
        self.corrupt(line + "\n\n")                          # empty line

    def test_unsupported_version_is_rejected(self):
        # M09 (A8): v2 is now a supported schema (encrypted publications), so the
        # unknown version used here is v3; v1 and v2 are the only accepted ones.
        entry = json.loads(self.lines(ledger_with(boot()))[0])
        entry["schema"] = "db-publication-ledger-v3"
        self.assertIn("db-publication-ledger-v2", self.corrupt(self.rehash(entry) + "\n", "unsupported_version"))

    def test_duplicate_entry_is_rejected(self):
        lines = self.lines(ledger_with(boot()))
        self.corrupt(lines[0] + "\n" + lines[0] + "\n")

    def test_conflicting_entries_are_rejected(self):
        with self.subTest("digest published twice (rollback to old content)"):
            with self.assertRaises(pub.PublicationError):
                ledger_with(boot(), publ(A, B), publ(B, A, T2))
        with self.subTest("same run verified twice"):
            with self.assertRaises(pub.PublicationError):
                ledger_with(boot(), verified(A), verified(A, at=T2))
        with self.subTest("revocation of nothing"):
            with self.assertRaises(pub.PublicationError):
                ledger_with(boot(), ("durability_revoked", T1, dict(
                    asset_sha256=A, stage="populate_events", run_id="run-1", staged_digest=STAGED, reason="x",
                    revokes_entry_hash="e" * 64)))

    def test_invalid_asset_name_is_rejected(self):
        entry = json.loads(self.lines(ledger_with(boot()))[0])
        entry["asset"] = "marketlens.db"
        self.assertIn("asset name", self.corrupt(self.rehash(entry) + "\n"))

    def test_invalid_pointer_states_are_rejected(self):
        cases = {
            "parent is not the pointer": (boot(), publ(C, B)),
            "publishes its own parent": (boot(), publ(A, A)),
            "second bootstrap": (boot(), boot(B, T1)),
            "verification of a non-pointer asset": (boot(), publ(A, B), verified(A, at=T2)),
            "verification before any publication": (verified(A),),
            "non-v2 staged digest": (boot(), verified(A, digest="populate-output-digest-v1:sha256:" + "d" * 64)),
            "recorded before predecessor": (boot(at=T1), publ(A, B, T0)),
        }
        for name, specs in cases.items():
            with self.subTest(name):
                with self.assertRaises(pub.PublicationError) as ctx:
                    ledger_with(*specs)
                self.assertEqual(ctx.exception.reason, "ledger_corrupt")

    def test_backdated_verification_is_rejected(self):
        spec = verified(A)
        spec[2]["verified_at"] = T0
        with self.assertRaises(pub.PublicationError) as ctx:
            ledger_with(boot(), spec)
        self.assertIn("backdating", ctx.exception.detail)

    def test_revocation_after_verification_is_valid_and_keeps_the_pointer(self):
        ledger = ledger_with(boot(), verified(A))
        target = ledger.entries[1]["entry_hash"]
        pub.new_entry(ledger, "durability_revoked", OP, recorded_at=T2, asset_sha256=A, stage="populate_events",
                      run_id="run-1", staged_digest=STAGED, reason="absent", revokes_entry_hash=target)
        parsed = pub.parse_ledger(ledger.text())
        self.assertEqual(parsed.active_verifications(), [])
        self.assertEqual(parsed.pointer["new_sha256"], A)


# ======================================================================
# Local "remote": a bare repository, writer clones, a directory release
# ======================================================================

class LocalRemote(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.bare = os.path.join(self.root, "remote.git")
        git("init", "-q", "--bare", self.bare)
        self.store = pub.LocalDirStore(os.path.join(self.root, "release"))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def writer(self, name):
        path = os.path.join(self.root, name)
        os.makedirs(path)
        git("init", "-q", path)
        git("-C", path, "remote", "add", "origin", self.bare)
        return path, pub.GitLedger(path)

    def bootstrap(self, rows=(1,)):
        path, ledger_git = self.writer("operator")
        db = make_db(os.path.join(path, "seed.db"), rows)
        result = pub.bootstrap(ledger_git, self.store, db, pub.sha256_file(db), OP)
        return result

    def remote_ledger(self):
        head = git("-C", self.bare, "rev-parse", f"refs/heads/{pub.LEDGER_BRANCH}").strip()
        return head, pub.parse_ledger(git("-C", self.bare, "cat-file", "blob", f"{head}:{pub.LEDGER_PATH}"))

    def job(self, name):
        """A writer job: verified download into its own directory."""
        path, ledger_git = self.writer(name)
        db, state = os.path.join(path, "marketlens.db"), os.path.join(path, "state.json")
        pub.download(ledger_git, self.store, db, state)
        return ledger_git, db, state


class TestAssets(LocalRemote):
    def test_asset_name_is_the_exact_sha256_of_the_file(self):
        # M09 (A8): the asset is the ENCRYPTED container, named by the exact SHA-256 of
        # the plaintext database; the ledger records the exact SHA-256 of the ciphertext.
        result = self.bootstrap()
        name = result["asset"]
        with open(os.path.join(self.root, "operator", "seed.db"), "rb") as handle:
            plaintext = handle.read()
        self.assertEqual(name, f"marketlens-{sha(plaintext)}.db.enc")
        self.assertTrue(pub.ENC_ASSET_PATTERN.match(name))
        self.assertIsNone(pub.ASSET_PATTERN.match(name))
        with open(os.path.join(self.store.directory, name), "rb") as handle:
            stored = handle.read()
        self.assertNotIn(b"SQLite format 3", stored)                      # never plaintext
        self.assertEqual(self.remote_ledger()[1].pointer["ciphertext_sha256"], sha(stored))
        with open(decrypted(os.path.join(self.store.directory, name), self.root), "rb") as handle:
            self.assertEqual(handle.read(), plaintext)

    def test_existing_identical_asset_is_accepted_not_replaced(self):
        db = make_db(os.path.join(self.root, "x.db"))
        digest = pub.sha256_file(db)
        first = pub.ensure_encrypted_asset(self.store, db, digest, TEST_KEY, self.root)
        target = os.path.join(self.store.directory, pub.asset_name(digest, encrypted=True))
        before = os.stat(target).st_mtime_ns
        again = pub.ensure_encrypted_asset(self.store, db, digest, TEST_KEY, self.root)
        self.assertEqual(again, first)                     # same name, same ciphertext digest: accepted
        self.assertEqual(again["asset"], pub.asset_name(digest, encrypted=True))
        self.assertEqual(os.stat(target).st_mtime_ns, before)

    def test_same_name_with_different_bytes_is_rejected(self):
        db = make_db(os.path.join(self.root, "x.db"))
        digest = pub.sha256_file(db)
        target = os.path.join(self.store.directory, pub.asset_name(digest, encrypted=True))
        other = make_db(os.path.join(self.root, "other.db"), (7,))
        other_key = _db_encryption.EncryptionKey(bytes(range(1, 33)))
        def write_other_bytes():
            with open(target, "wb") as handle:
                handle.write(b"other bytes")
        cases = {
            "not a container": write_other_bytes,
            "a valid container of other content": lambda: _db_encryption.encrypt_file(other, target, TEST_KEY),
            "the same content under another key": lambda: _db_encryption.encrypt_file(db, target, other_key),
        }
        for label, plant in cases.items():
            with self.subTest(label):
                plant()
                planted = pub.sha256_file(target)
                with self.assertRaises(pub.PublicationError) as ctx:
                    pub.ensure_encrypted_asset(self.store, db, digest, TEST_KEY, self.root)
                self.assertEqual(ctx.exception.reason, "asset_conflict")
                self.assertEqual(pub.sha256_file(target), planted)       # never replaced
                os.remove(target)

    def test_upload_verification_detects_corrupt_or_incomplete_content(self):
        class Truncating(pub.LocalDirStore):
            def upload(self, path, name):
                with open(path, "rb") as src, open(os.path.join(self.directory, name), "wb") as out:
                    out.write(src.read()[:100])
        db = make_db(os.path.join(self.root, "x.db"))
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.ensure_encrypted_asset(Truncating(os.path.join(self.root, "r2")), db, pub.sha256_file(db),
                                       TEST_KEY, self.root)
        self.assertEqual(ctx.exception.reason, "asset_conflict")

    def test_missing_asset_fails_closed(self):
        self.bootstrap()
        os.remove(os.path.join(self.store.directory, os.listdir(self.store.directory)[0]))
        path, ledger_git = self.writer("reader")
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.download(ledger_git, self.store, os.path.join(path, "db"), None)
        self.assertEqual(ctx.exception.reason, "asset_missing")
        self.assertFalse(os.path.exists(os.path.join(path, "db")))

    def test_tampered_download_fails_digest_verification_and_leaves_no_file(self):
        result = self.bootstrap()
        with open(os.path.join(self.store.directory, result["asset"]), "ab") as handle:
            handle.write(b"tamper")
        path, ledger_git = self.writer("reader")
        dest = os.path.join(path, "marketlens.db")
        with open(dest, "wb") as handle:
            handle.write(b"previous file")
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.download(ledger_git, self.store, dest, None)
        self.assertEqual(ctx.exception.reason, "digest_mismatch")
        with open(dest, "rb") as handle:
            self.assertEqual(handle.read(), b"previous file")              # not replaced by bad bytes
        self.assertEqual([f for f in os.listdir(path) if f.startswith(".download-")], [])

    def test_gh_store_never_clobbers_and_downloads_the_exact_name(self):
        calls = []

        def runner(cmd, **kwargs):
            calls.append(cmd)
            if cmd[:3] == ["gh", "release", "download"]:
                with open(os.path.join(cmd[cmd.index("--dir") + 1], cmd[cmd.index("--pattern") + 1]), "wb") as h:
                    h.write(b"bytes")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        store = pub.GhReleaseStore("owner/repo", runner=runner)
        db = make_db(os.path.join(self.root, "x.db"))
        store.upload(db, pub.asset_name(pub.sha256_file(db)))
        store.download("marketlens-" + "a" * 64 + ".db", os.path.join(self.root, "out.db"))
        flat = [" ".join(c) for c in calls]
        self.assertTrue(all("--clobber" not in c for c in flat), flat)
        self.assertIn("--pattern marketlens-" + "a" * 64 + ".db", flat[1])
        self.assertTrue(flat[0].startswith("gh release upload db-latest "))
        self.assertTrue(calls[0][4].endswith(pub.asset_name(pub.sha256_file(db))))


# ======================================================================
# Compare-and-swap with two writers on a local bare repository
# ======================================================================

class TestCompareAndSwap(LocalRemote):
    def test_two_writers_from_the_same_parent_only_the_first_publishes(self):
        boot_result = self.bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        git_b, db_b, state_b = self.job("writer-b")
        self.assertEqual(json.loads(load(state_a))["ledger_commit"], json.loads(load(state_b))["ledger_commit"])
        make_db(db_a, (2,))
        make_db(db_b, (3,))
        result_a = pub.publish(git_a, self.store, db_a, state_a, pub.Identity("wf-a", "1"))
        self.assertEqual(result_a["status"], "published")
        state_b_before = load(state_b)
        with self.assertRaises(pub.CasRejected) as ctx:
            pub.publish(git_b, self.store, db_b, state_b, pub.Identity("wf-b", "1"))
        self.assertIn("NOT PUBLISHED", ctx.exception.detail)
        self.assertIn(result_a["sha256"], ctx.exception.detail)          # current pointer named
        self.assertIn(boot_result["sha256"], ctx.exception.detail)       # stale parent named
        head, ledger = self.remote_ledger()
        self.assertEqual(ledger.pointer["new_sha256"], result_a["sha256"])
        self.assertEqual(head, result_a["ledger_commit"])
        self.assertEqual(len(ledger.entries), 2)
        b_sha = pub.sha256_file(db_b)
        self.assertTrue(self.store.exists(pub.asset_name(b_sha, encrypted=True)))   # uploaded, harmlessly unreferenced
        self.assertNotIn(b_sha, ledger.published)
        self.assertEqual(load(state_b), state_b_before)           # B's state never claims publication
        # A reader now gets A's database, never B's.
        path, reader = self.writer("reader")
        state = pub.download(reader, self.store, os.path.join(path, "db"), None)
        self.assertEqual(state["sha256"], result_a["sha256"])

    def test_stale_writer_cannot_succeed_by_retrying(self):
        self.bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        git_b, db_b, state_b = self.job("writer-b")
        make_db(db_a, (2,))
        make_db(db_b, (3,))
        pub.publish(git_a, self.store, db_a, state_a, pub.Identity("wf-a", "1"))
        for _ in range(2):
            with self.assertRaises(pub.CasRejected):
                pub.publish(git_b, self.store, db_b, state_b, pub.Identity("wf-b", "1"))
        self.assertEqual(len(self.remote_ledger()[1].entries), 2)

    def test_push_is_never_forced_and_rejection_is_not_retried(self):
        self.bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        git_b, db_b, state_b = self.job("writer-b")
        make_db(db_a, (2,))
        make_db(db_b, (3,))
        pub.publish(git_a, self.store, db_a, state_a, pub.Identity("wf-a", "1"))
        pushes = []
        real = subprocess.run

        def spy(cmd, **kwargs):
            if "push" in cmd:
                pushes.append(cmd)
            return real(cmd, **kwargs)
        git_b._run = spy
        with self.assertRaises(pub.CasRejected):
            pub.publish(git_b, self.store, db_b, state_b, pub.Identity("wf-b", "1"))
        self.assertEqual(len(pushes), 1)                                  # rejected once, never retried
        refspec = pushes[0][-1]
        self.assertFalse(refspec.startswith("+"))
        self.assertTrue(all(flag not in pushes[0] for flag in ("-f", "--force", "--force-with-lease")))

    def test_fresh_resolve_publishes_with_the_new_parent(self):
        self.bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        make_db(db_a, (2,))
        first = pub.publish(git_a, self.store, db_a, state_a, pub.Identity("wf-a", "1"))
        git_c, db_c, state_c = self.job("writer-c")                     # resolves the CURRENT pointer
        self.assertEqual(pub.sha256_file(db_c), first["sha256"])
        make_db(db_c, (4,))
        second = pub.publish(git_c, self.store, db_c, state_c, pub.Identity("wf-c", "1"))
        self.assertEqual(second["parent_sha256"], first["sha256"])
        self.assertEqual(self.remote_ledger()[1].pointer["new_sha256"], second["sha256"])

    def test_unchanged_database_publishes_nothing(self):
        self.bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        head = self.remote_ledger()[0]
        self.assertEqual(pub.publish(git_a, self.store, db_a, state_a, pub.Identity("wf", "1"))["status"], "unchanged")
        self.assertEqual(self.remote_ledger()[0], head)

    def test_publish_without_a_verified_download_is_refused(self):
        self.bootstrap()
        path, ledger_git = self.writer("rogue")
        db = make_db(os.path.join(path, "marketlens.db"), (9,))
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.publish(ledger_git, self.store, db, os.path.join(path, "no-state.json"), pub.Identity("wf", "1"))
        self.assertEqual(ctx.exception.reason, "state_invalid")

    def test_state_that_does_not_match_its_ledger_commit_is_refused(self):
        self.bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        state = json.loads(load(state_a))
        state["sha256"] = "f" * 64                                       # claims a different parent
        pub.write_state(state_a, state)
        make_db(db_a, (2,))
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.publish(git_a, self.store, db_a, state_a, pub.Identity("wf", "1"))
        self.assertEqual(ctx.exception.reason, "state_invalid")

    def test_concurrent_bootstraps_cannot_both_succeed(self):
        path_1, git_1 = self.writer("op-1")
        path_2, git_2 = self.writer("op-2")
        db_1, db_2 = make_db(os.path.join(path_1, "a.db"), (1,)), make_db(os.path.join(path_2, "b.db"), (2,))
        with mock.patch.object(git_2, "remote_head", side_effect=[None, "irrelevant"]):
            pub.bootstrap(git_1, self.store, db_1, pub.sha256_file(db_1), OP)
            with self.assertRaises(pub.CasRejected):                     # both saw no branch; second loses
                pub.bootstrap(git_2, self.store, db_2, pub.sha256_file(db_2), pub.Identity("operator", "boot-2"))
        self.assertEqual(self.remote_ledger()[1].pointer["new_sha256"], pub.sha256_file(db_1))

    def test_bootstrap_refuses_an_existing_ledger_or_a_wrong_digest(self):
        self.bootstrap()
        path, ledger_git = self.writer("op-2")
        db = make_db(os.path.join(path, "a.db"), (5,))
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.bootstrap(ledger_git, self.store, db, pub.sha256_file(db), OP)
        self.assertEqual(ctx.exception.reason, "bootstrap_unavailable")
        fresh = LocalRemote()
        fresh.setUp()
        self.addCleanup(fresh.tearDown)
        path, ledger_git = fresh.writer("op")
        db = make_db(os.path.join(path, "a.db"))
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.bootstrap(ledger_git, fresh.store, db, "0" * 64, OP)
        self.assertEqual(ctx.exception.reason, "digest_mismatch")


class TestReaderResolution(LocalRemote):
    def test_missing_ledger_branch_fails_closed_without_legacy_fallback(self):
        with open(os.path.join(self.store.directory, pub.LEGACY_ASSET), "wb") as handle:
            handle.write(b"legacy mutable asset")
        path, reader = self.writer("reader")
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.download(reader, self.store, os.path.join(path, "db"), None)
        self.assertEqual(ctx.exception.reason, "ledger_missing")
        self.assertFalse(os.path.exists(os.path.join(path, "db")))

    def test_corrupt_remote_ledger_fails_closed(self):
        self.bootstrap()
        path, ledger_git = self.writer("vandal")
        head = ledger_git.remote_head()
        ledger_git.fetch()
        bad = ledger_git.commit(head, "{corrupt\n", "corrupt")
        ledger_git.push(bad)
        _, reader = self.writer("reader")
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.download(reader, self.store, os.path.join(self.root, "db"), None)
        self.assertEqual(ctx.exception.reason, "ledger_corrupt")

    def test_empty_ledger_has_no_pointer_and_fails_closed(self):
        path, ledger_git = self.writer("op")
        ledger_git.push(ledger_git.commit(None, "", "empty"))
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.resolve(ledger_git)
        self.assertEqual(ctx.exception.reason, "no_publication")

    def test_cli_exit_codes(self):
        path, _ = self.writer("cli")
        store = "dir:" + self.store.directory
        args = ["--git-dir", path, "--store", store, "--workflow", "wf", "--workflow-run", "1"]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(["download", "--db", os.path.join(path, "db"), *args]), pub.EXIT_FAIL_CLOSED)
        self.assertIn("REFUSED (ledger_missing)", err.getvalue())
        self.bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        git_b, db_b, state_b = self.job("writer-b")
        make_db(db_a, (2,))
        make_db(db_b, (3,))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["publish", "--db", db_a, "--state", state_a, "--git-dir", git_a.repo_dir,
                                       "--store", store, "--workflow", "a", "--workflow-run", "1"]), 0)
        self.assertIn("PUBLISHED", out.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(["publish", "--db", db_b, "--state", state_b, "--git-dir", git_b.repo_dir,
                                       "--store", store, "--workflow", "b", "--workflow-run", "1"]),
                             pub.EXIT_CAS_REJECTED)
        self.assertIn("NOT PUBLISHED - COMPARE-AND-SWAP REJECTED", err.getvalue())

    def test_publication_requires_an_identity(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(pub.PublicationError) as ctx:
                pub.Identity.from_env()
        self.assertEqual(ctx.exception.reason, "identity_missing")
        with mock.patch.dict(os.environ, {"GITHUB_WORKFLOW": "Daily", "GITHUB_RUN_ID": "77",
                                          "GITHUB_RUN_ATTEMPT": "2"}, clear=True):
            self.assertEqual(pub.Identity.from_env(), pub.Identity("Daily", "77.2"))


# ======================================================================
# Durability integration (Stage 2 run ledger)
# ======================================================================

class TestDurability(LocalRemote):
    def populated_db(self, tamper=None):
        from tests.scripts.test_td35_stage2_run_ledger import Fixture
        fixture = Fixture()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        code, _ = fixture.run_cli()
        self.assertEqual(code, 0)
        if tamper:
            fixture.sql(tamper)
        return fixture.db

    def bootstrap_with(self, db):
        path, ledger_git = self.writer("operator")
        target = os.path.join(path, "seed.db")
        shutil.copy(db, target)
        return pub.bootstrap(ledger_git, self.store, target, pub.sha256_file(target), OP)

    def run_state(self, db):
        conn = sqlite3.connect(db)
        try:
            return conn.execute("SELECT run_id, state, confirmed_at, durable_at, durable_verified_by_run "
                                "FROM pipeline_runs ORDER BY started_at DESC LIMIT 1").fetchone()
        finally:
            conn.close()

    def test_upload_alone_does_not_make_a_run_durable(self):
        boot = self.bootstrap_with(self.populated_db())
        asset = decrypted(os.path.join(self.store.directory, boot["asset"]), self.root)   # M09: encrypted asset
        self.assertEqual(self.run_state(asset)[1], "confirmed")
        self.assertEqual(self.remote_ledger()[1].verified, {})

    def test_later_verified_download_establishes_durability_and_records_it(self):
        self.bootstrap_with(self.populated_db())
        ledger_git, db, state = self.job("verifier")
        downloaded_at = json.loads(load(state))["downloaded_at"]
        outcome = pub.verify_durability(ledger_git, db, state, pub.Identity("Research Pipeline", "41.1"))
        self.assertEqual(outcome["queued"], ["verified_run"])
        run_id, run_state, confirmed_at, durable_at, by = self.run_state(db)
        self.assertEqual((run_state, by), ("durable", "Research Pipeline:41.1"))
        self.assertGreaterEqual(durable_at, downloaded_at)                 # not backdated
        self.assertGreater(durable_at, confirmed_at)
        self.assertEqual(self.remote_ledger()[1].verified, {})            # nothing recorded before publish
        published = pub.publish(ledger_git, self.store, db, state, pub.Identity("Research Pipeline", "41.1"))
        _, ledger = self.remote_ledger()
        self.assertEqual([e["type"] for e in ledger.entries], ["publication", "verified_run", "publication"])
        entry = ledger.entries[1]
        conn = sqlite3.connect(db)
        staged = conn.execute("SELECT output_digest FROM pipeline_run_staging WHERE run_id = ?", (run_id,)).fetchone()[0]
        conn.close()
        self.assertEqual((entry["run_id"], entry["staged_digest"], entry["verified_at"]), (run_id, staged, durable_at))
        self.assertEqual(entry["asset_sha256"], published["parent_sha256"])   # the downloaded asset
        self.assertEqual(ledger.pointer["new_sha256"], published["sha256"])   # only the publication moved it

    def test_mismatched_digest_cannot_establish_durability(self):
        self.bootstrap_with(self.populated_db(
            tamper="UPDATE events SET title = 'tampered' WHERE rowid = (SELECT MIN(rowid) FROM events)"))
        ledger_git, db, state = self.job("verifier")
        outcome = pub.verify_durability(ledger_git, db, state, pub.Identity("wf", "1"))
        self.assertEqual(outcome["queued"], [])
        self.assertEqual(self.run_state(db)[1], "orphaned")
        self.assertIsNone(self.run_state(db)[3])

    def test_database_without_runs_or_with_unconfirmed_or_legacy_runs_is_not_upgraded(self):
        cases = {
            "no run ledger": None,
            "started run": "UPDATE pipeline_runs SET state = 'started', confirmed_at = NULL",
            "failed run": "UPDATE pipeline_runs SET state = 'failed', confirmed_at = NULL",
            "v1 manifest run": "UPDATE pipeline_run_staging SET manifest_recipe = 'populate-manifest-v1'",
        }
        for name, statement in cases.items():
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                source = make_db(os.path.join(self.root, "plain.db")) if statement is None \
                    else self.populated_db(tamper=statement)
                self.bootstrap_with(source)
                ledger_git, db, state = self.job("verifier")
                before = pub.sha256_file(db)
                outcome = pub.verify_durability(ledger_git, db, state, pub.Identity("wf", "1"))
                self.assertEqual(outcome["queued"], [])
                self.assertEqual(pub.sha256_file(db), before)              # nothing written
                if statement:
                    self.assertNotEqual(self.run_state(db)[1], "durable")

    def test_database_changed_after_download_cannot_verify(self):
        self.bootstrap_with(self.populated_db())
        ledger_git, db, state = self.job("verifier")
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE scratch (x)")
        conn.commit()
        conn.close()
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.verify_durability(ledger_git, db, state, pub.Identity("wf", "1"))
        self.assertEqual(ctx.exception.reason, "db_changed_since_download")

    def test_missing_previously_verified_run_is_revoked_in_the_git_ledger(self):
        self.bootstrap_with(self.populated_db())
        ledger_git, db, state = self.job("verifier")
        pub.verify_durability(ledger_git, db, state, pub.Identity("wf", "1"))
        pub.publish(ledger_git, self.store, db, state, pub.Identity("wf", "1"))
        # A later writer publishes a database that LOST the run's rows.
        git_w, db_w, state_w = self.job("writer")
        conn = sqlite3.connect(db_w)
        conn.execute("DELETE FROM pipeline_run_staging")
        conn.execute("DELETE FROM pipeline_runs")
        conn.commit()
        conn.close()
        lost = pub.publish(git_w, self.store, db_w, state_w, pub.Identity("wf", "2"))
        # The next verifier: the database cannot record the loss, the Git ledger does.
        git_v, db_v, state_v = self.job("verifier-2")
        outcome = pub.verify_durability(git_v, db_v, state_v, pub.Identity("wf", "3"))
        self.assertEqual(outcome["queued"], ["durability_revoked"])
        result = pub.publish(git_v, self.store, db_v, state_v, pub.Identity("wf", "3"))
        self.assertEqual(result["status"], "events_recorded")               # database unchanged
        _, ledger = self.remote_ledger()
        self.assertEqual(ledger.entries[-1]["type"], "durability_revoked")
        self.assertIn("absent", ledger.entries[-1]["reason"])
        self.assertEqual(ledger.pointer["new_sha256"], lost["sha256"])       # pointer did not move
        self.assertEqual(ledger.active_verifications(), [])

    def test_changed_output_of_a_ledger_verified_run_is_revoked_in_both_places(self):
        self.bootstrap_with(self.populated_db())
        ledger_git, db, state = self.job("verifier")
        pub.verify_durability(ledger_git, db, state, pub.Identity("wf", "1"))
        pub.publish(ledger_git, self.store, db, state, pub.Identity("wf", "1"))
        git_w, db_w, state_w = self.job("writer")
        conn = sqlite3.connect(db_w)
        conn.execute("UPDATE events SET title = 'changed' WHERE rowid = (SELECT MIN(rowid) FROM events)")
        conn.commit()
        conn.close()
        pub.publish(git_w, self.store, db_w, state_w, pub.Identity("wf", "2"))
        git_v, db_v, state_v = self.job("verifier-2")
        outcome = pub.verify_durability(git_v, db_v, state_v, pub.Identity("wf", "3"))
        self.assertEqual(outcome["queued"], ["durability_revoked"])
        self.assertEqual(self.run_state(db_v)[1], "durability_revoked")       # recorded in the database too
        pub.publish(git_v, self.store, db_v, state_v, pub.Identity("wf", "3"))
        self.assertEqual(self.remote_ledger()[1].entries[-2]["type"], "durability_revoked")

    def test_rejected_publication_records_no_verification(self):
        self.bootstrap_with(self.populated_db())
        git_v, db_v, state_v = self.job("verifier")
        git_w, db_w, state_w = self.job("writer")
        pub.verify_durability(git_v, db_v, state_v, pub.Identity("wf", "1"))
        make_db(db_w, (7,))
        pub.publish(git_w, self.store, db_w, state_w, pub.Identity("wf", "2"))
        with self.assertRaises(pub.CasRejected):
            pub.publish(git_v, self.store, db_v, state_v, pub.Identity("wf", "1"))
        self.assertEqual(self.remote_ledger()[1].verified, {})


# ======================================================================
# Workflow migration: inventory and static checks (no workflow is run)
# ======================================================================

#: Every workflow file, classified. A new workflow fails this test until classified.
INVENTORY = {
    "archive_articles.yml": "writer", "backfill_article_entities.yml": "writer",
    "build_event_studies.yml": "writer", "build_research_observations.yml": "writer",
    "cache_price_candles.yml": "writer", "compute_features.yml": "writer", "daily.yml": "writer",
    "evaluate_portfolio_risk.yml": "reader", "evaluate_signals.yml": "writer", "fuse_events.yml": "writer",
    "generate_signals.yml": "writer", "migrate_phase1.yml": "writer", "monthly_backfill.yml": "writer",
    "pipeline.yml": "writer", "populate_events.yml": "writer", "predict.yml": "writer",
    "rebuild_dashboard.yml": "reader", "reduce_db_size.yml": "writer", "run_backtest.yml": "reader",
    "run_paper_session.yml": "writer", "run_trading_loop.yml": "writer", "train_models.yml": "writer",
    "verify_phases.yml": "reader",
    "migrate_db_to_release.yml": "retired", "bootstrap_db_publication.yml": "bootstrap",
    "tests.yml": "none", "test_email.yml": "none",
    # M08 (A7): a manual, data-free alert self-test e-mail; it reads no database and
    # publishes nothing. New at M08, so it has no HEAD version to compare.
    "alert-selftest.yml": "none",
    # M04 (P1): a manual, read-only report. It downloads the published database
    # and never publishes; new at M04, so it has no HEAD version to compare.
    "version_comparison.yml": "report",
}
#: Readers that legitimately keep contents: write for a NON-database reason.
READER_WRITE_EXCEPTIONS = {"rebuild_dashboard.yml": "commits docs/index.html"}


def workflow_steps(name):
    with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
        doc = yaml.safe_load(handle)
    return doc, [s for job in doc["jobs"].values() for s in job.get("steps", [])]


def head_text(rel):
    return subprocess.run(["git", "-C", REPO, "show", f"HEAD:{rel}"], capture_output=True, text=True,
                          encoding="utf-8").stdout


class TestWorkflowMigration(unittest.TestCase):
    def test_every_workflow_is_classified(self):
        self.assertEqual(set(f for f in os.listdir(WORKFLOWS) if f.endswith(".yml")), set(INVENTORY))

    def test_no_workflow_touches_the_legacy_mutable_asset(self):
        for name in INVENTORY:
            _, steps = workflow_steps(name)
            for step in steps:
                run = step.get("run", "") or ""
                with self.subTest(workflow=name, step=step.get("name")):
                    self.assertNotIn("--clobber", run)
                    self.assertNotRegex(run, r"gh release upload")
                    self.assertNotIn("gh release create", run)
                    if name != "bootstrap_db_publication.yml":
                        self.assertNotRegex(run, r"gh release download")
                        self.assertNotIn("marketlens.db --clobber", run)

    def test_readers_and_writers_resolve_the_pointer_and_writers_publish_with_cas(self):
        for name, role in INVENTORY.items():
            if role not in ("reader", "writer"):
                continue
            _, steps = workflow_steps(name)
            runs = [s.get("run", "") or "" for s in steps]
            downloads = [i for i, r in enumerate(runs) if "scripts/db_publication.py download" in r]
            publishes = [i for i, r in enumerate(runs) if "scripts/db_publication.py publish" in r]
            with self.subTest(workflow=name):
                self.assertEqual(len(downloads), 1)
                self.assertIn("--state", runs[downloads[0]])
                if role == "writer":
                    self.assertEqual(len(publishes), 1)
                    self.assertGreater(publishes[0], downloads[0])
                    step = steps[publishes[0]]
                    self.assertNotIn("continue-on-error", step)               # a CAS failure fails the job
                    self.assertNotIn("|| true", runs[publishes[0]])
                    self.assertEqual(step["env"]["GH_TOKEN"], "${{ secrets.GITHUB_TOKEN }}")
                else:
                    self.assertEqual(publishes, [])

    def test_permissions_are_minimal(self):
        for name, role in INVENTORY.items():
            doc, _ = workflow_steps(name)
            perms = doc.get("permissions")
            with self.subTest(workflow=name):
                if role in ("writer", "bootstrap"):
                    self.assertEqual(perms, {"contents": "write"})
                elif role == "reader":
                    expected = "write" if name in READER_WRITE_EXCEPTIONS else "read"
                    self.assertEqual(perms, {"contents": expected})
                elif role in ("retired", "report"):
                    self.assertEqual(perms, {"contents": "read"})

    def test_schedules_and_concurrency_groups_are_unchanged(self):
        for name, role in INVENTORY.items():
            if role not in ("reader", "writer"):
                continue
            old = yaml.safe_load(head_text(f".github/workflows/{name}"))
            new, _ = workflow_steps(name)
            with self.subTest(workflow=name):
                self.assertEqual(new.get("concurrency"), old.get("concurrency"))
                self.assertEqual(new.get(True, new.get("on")), old.get(True, old.get("on")))

    def test_durability_verification_runs_right_after_download_in_populate_workflows(self):
        for name in ("pipeline.yml", "populate_events.yml"):
            _, steps = workflow_steps(name)
            runs = [s.get("run", "") or "" for s in steps]
            verify = [i for i, r in enumerate(runs) if "db_publication.py verify-durability" in r]
            download = [i for i, r in enumerate(runs) if "db_publication.py download" in r][0]
            with self.subTest(workflow=name):
                self.assertEqual(len(verify), 1)
                between = [s.get("name") for s in steps[download + 1:verify[0]]]
                # M04 (QB-010): Python is now set up BEFORE the download. M09 (O-M09-2, owner
                # decision (a)): the install step now runs before the download too, so the
                # verification runs IMMEDIATELY after the download, with no step between.
                self.assertEqual(between, [])

    def test_pipeline_does_not_present_an_unpublished_database_as_current(self):
        doc, steps = workflow_steps("pipeline.yml")
        by_name = {s["name"]: s for s in steps}
        self.assertEqual(by_name["Commit the rebuilt dashboard"]["if"],
                         "always() && steps.publish.outcome == 'success'")
        report = by_name["Report what actually ran"]["run"]
        self.assertIn("steps.publish.outcome", report)
        self.assertIn("BAZA NU A FOST PUBLICATA", report)

    def test_bootstrap_workflow_is_operator_only_and_guarded(self):
        doc, steps = workflow_steps("bootstrap_db_publication.yml")
        triggers = doc.get(True, doc.get("on"))
        self.assertEqual(list(triggers), ["workflow_dispatch"])
        runs = " ".join(s.get("run", "") or "" for s in steps)
        self.assertIn('"$CONFIRM" != "BOOTSTRAP"', runs)
        self.assertIn("--expected-sha256", runs)
        self.assertNotIn("${{ github.event.inputs", runs)                 # inputs only via env

    def test_retired_migration_writes_nothing(self):
        _, steps = workflow_steps("migrate_db_to_release.yml")
        runs = " ".join(s.get("run", "") or "" for s in steps)
        self.assertNotIn("gh ", runs)
        self.assertNotIn("git push", runs)
        self.assertIn("exit 1", runs)

    def test_no_operational_code_outside_workflows_uses_release_assets(self):
        pattern = re.compile(r"gh release (upload|download|create|delete)|releases/download/")
        offenders = []
        for top in ("scripts", "src", "run_daily.py", "run_weekly_backfill.py"):
            base = os.path.join(REPO, top)
            paths = [base] if os.path.isfile(base) else [os.path.join(d, f) for d, _, files in os.walk(base)
                                                        for f in files if f.endswith(".py")]
            for path in paths:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    for number, line in enumerate(handle, 1):
                        code = line.split("#", 1)[0]
                        if pattern.search(code) and not path.endswith(os.path.join("pipeline", "db_publication.py")):
                            offenders.append(f"{os.path.relpath(path, REPO)}:{number}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
