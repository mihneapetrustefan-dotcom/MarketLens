"""
tests/safety/test_m08_unique_index_tooling.py
-----------------------------------------------
M08 (A5, owner decision D-M08-11): the guarded tooling for the owner-run
release step 10 (`scripts/migrate_unique_indexes.py`). The REHEARSAL: every
database here is SYNTHETIC, built by the test in a temporary directory.
Nothing is executed on a real database.

Covered:
  * `--check` is read-only (file bytes unchanged), reports counts, a BOUNDED
    sample of duplicate keys and the file's SHA-256;
  * `--apply` refuses (exit 2, file unchanged) without the confirmation
    token, without / with a wrong `--expected-sha256`, without a backup, with
    a backup that is the file itself, differs from it or is not a database;
    and for protected or in-repository paths and `--allow-protected-db`;
  * clean data: both indexes created, the backup untouched;
  * re-run: idempotent, nothing written;
  * duplicates: exit 3, ALL-OR-NOTHING (the ready index is not created
    either, no column added, no row deleted);
  * interrupted apply (an error, and a KeyboardInterrupt, after the first
    CREATE INDEX): everything rolled back, the file byte-identical;
  * a file changed between the verification and the write lock: refused;
  * `--rollback`: guarded the same way, drops the indexes, keeps the columns;
  * the library's default per-index `apply()` (M03 callers) is unchanged.
"""
import contextlib
import hashlib
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.migrate_unique_indexes as cli  # noqa: E402
from src.data_access import unique_index_migrations as uim  # noqa: E402
from src.data_access.model_schema import initialize_model_schema  # noqa: E402
from src.data_access.signal_schema import initialize_signal_schema  # noqa: E402

INDEXES = {"uq_signals_identity_hash", "uq_predictions_current_model_observation"}


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def build_db(path, duplicate_groups=0):
    conn = sqlite3.connect(path)
    try:
        initialize_signal_schema(conn)
        initialize_model_schema(conn)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(signals)")]
        n = 0
        for group in range(duplicate_groups):
            for copy in range(2):
                n += 1
                values = {c: "x" for c in cols}
                values.update(signal_id=f"s{n}", signal_identity_hash=f"hash-{group:03d}")
                conn.execute(f"INSERT INTO signals ({','.join(values)}) VALUES ({','.join('?' * len(values))})",
                             list(values.values()))
        values = {c: "x" for c in cols}
        values.update(signal_id="s-unique", signal_identity_hash="hash-unique")
        conn.execute(f"INSERT INTO signals ({','.join(values)}) VALUES ({','.join('?' * len(values))})",
                     list(values.values()))
        conn.commit()
    finally:
        conn.close()


def schema(path):
    conn = sqlite3.connect(path)
    try:
        return (conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall(),
                [r[1] for r in conn.execute("PRAGMA table_info(predictions)")],
                conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0])
    finally:
        conn.close()


def index_names(path):
    conn = sqlite3.connect(path)
    try:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")} & INDEXES
    finally:
        conn.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="m08_uim_")
        self.addCleanup(self.tmp.cleanup)
        self.db = os.path.join(self.tmp.name, "published_copy.db")

    def backup(self, name="backup.db"):
        path = os.path.join(self.tmp.name, name)
        shutil.copyfile(self.db, path)
        return path

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def apply_argv(self, backup=None, digest=None, token=cli.CONFIRM_APPLY, mode="--apply"):
        return ["--db", self.db, mode, "--confirm", token, "--expected-sha256", digest or sha(self.db),
                "--backup", backup or self.backup()]


class TestCheckIsReadOnly(Case):
    def test_clean_check_reports_ready_and_the_sha_and_writes_nothing(self):
        build_db(self.db)
        before = open(self.db, "rb").read()
        code, out, _ = self.run_cli("--db", self.db, "--check")
        self.assertEqual(code, 0)
        self.assertEqual(open(self.db, "rb").read(), before)
        self.assertEqual(len([line for line in out.splitlines() if line.endswith(" ready")]), 2)
        self.assertIn(f"SHA-256 of --db: {sha(self.db)}", out)
        self.assertIn("READ-ONLY", out)
        self.assertIn("key: (trained_model_id, observation_id  WHERE superseded_at IS NULL)", out)

    def test_duplicates_are_counted_with_a_bounded_sample(self):
        build_db(self.db, duplicate_groups=30)
        before = open(self.db, "rb").read()
        code, out, _ = self.run_cli("--db", self.db, "--check", "--sample", "3")
        self.assertEqual(code, 0)
        self.assertIn("duplicates  (30 duplicate group(s), 60 row(s))", out)
        self.assertEqual(out.count("duplicate key "), 3)
        code, out, _ = self.run_cli("--db", self.db, "--check", "--sample", "500")
        self.assertEqual(out.count("duplicate key "), uim.MAX_SAMPLE)
        self.assertIn(f"sample capped at {uim.MAX_SAMPLE}", out)
        self.assertEqual(open(self.db, "rb").read(), before)

    def test_check_opens_the_file_read_only(self):
        build_db(self.db)
        conn = cli.open_pipeline_db(self.db, apply=False, allow_protected=False)
        try:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("CREATE TABLE intruder (x)")
        finally:
            conn.close()


class TestApplyGuards(Case):
    def setUp(self):
        super().setUp()
        build_db(self.db)
        self.before = open(self.db, "rb").read()

    def assertRefused(self, argv, needle):
        code, out, err = self.run_cli(*argv)
        self.assertEqual(code, 2, out + err)
        self.assertIn(needle, err)
        self.assertEqual(open(self.db, "rb").read(), self.before)
        self.assertEqual(index_names(self.db), set())

    def test_no_confirmation(self):
        argv = self.apply_argv()
        argv[argv.index("--confirm") + 1] = "yes"
        self.assertRefused(argv, "--confirm CREATE-UNIQUE-INDEXES")
        self.assertRefused(["--db", self.db, "--apply"], "--confirm CREATE-UNIQUE-INDEXES")

    def test_the_rollback_token_does_not_apply(self):
        self.assertRefused(self.apply_argv(token=cli.CONFIRM_ROLLBACK), "--confirm CREATE-UNIQUE-INDEXES")

    def test_missing_or_malformed_sha(self):
        argv = self.apply_argv()
        argv[argv.index("--expected-sha256") + 1] = "abc"
        self.assertRefused(argv, "--expected-sha256")

    def test_wrong_sha(self):
        self.assertRefused(self.apply_argv(digest="0" * 64), "is not --expected-sha256")

    def test_no_backup(self):
        argv = self.apply_argv()
        del argv[argv.index("--backup"):]
        self.assertRefused(argv, "--backup")

    def test_backup_missing_on_disk(self):
        self.assertRefused(self.apply_argv(backup=os.path.join(self.tmp.name, "nope.db")), "does not exist")

    def test_backup_is_the_file_itself(self):
        self.assertRefused(self.apply_argv(backup=self.db), "the --db file itself")

    def test_backup_with_other_content(self):
        other = os.path.join(self.tmp.name, "other.db")
        build_db(other, duplicate_groups=1)
        self.assertRefused(self.apply_argv(backup=other), "the backup is not a copy of this file")

    def test_backup_that_is_not_a_database(self):
        # same digest is impossible for different bytes, so a non-database "backup" fails on its digest
        junk = os.path.join(self.tmp.name, "junk.db")
        with open(junk, "wb") as fh:
            fh.write(b"not a database")
        self.assertRefused(self.apply_argv(backup=junk), "the backup is not a copy of this file")

    def test_a_backup_that_fails_quick_check_is_refused(self):
        backup = self.backup()
        with mock.patch.object(cli, "connect_read_only") as probe:
            probe.return_value.execute.return_value.fetchone.return_value = ("*** in database main ***",)
            self.assertRefused(self.apply_argv(backup=backup), "quick_check")

    def test_a_wal_file_next_to_the_database(self):
        open(self.db + "-wal", "wb").close()
        self.addCleanup(os.remove, self.db + "-wal")
        self.assertRefused(self.apply_argv(), "-wal")

    def test_allow_protected_db_is_not_accepted(self):
        self.assertRefused(self.apply_argv() + ["--allow-protected-db"], "--allow-protected-db is not accepted")
        self.assertRefused(["--db", self.db, "--check", "--allow-protected-db"], "--allow-protected-db")

    def test_protected_paths_are_refused_unopened(self):
        fake = os.path.join(self.tmp.name, "layout", "data", "marketlens.db")
        os.makedirs(os.path.dirname(fake))
        open(fake, "wb").close()                       # an empty stand-in; the guard never opens it
        for argv in (["--db", fake, "--check"], ["--db", fake],
                     ["--db", fake, "--apply", "--confirm", cli.CONFIRM_APPLY, "--expected-sha256", "0" * 64,
                      "--backup", self.backup()],
                     self.apply_argv(backup=fake)):
            code, out, err = self.run_cli(*argv)
            self.assertEqual(code, 2, (argv, out, err))
            self.assertIn("protected", err)
        self.assertEqual(os.path.getsize(fake), 0)

    def test_paths_inside_the_repository_are_refused(self):
        inside = os.path.join(ROOT, "m08-never-created.db")
        self.assertFalse(os.path.exists(inside))
        argv = self.apply_argv()
        argv[argv.index("--db") + 1] = inside
        code, _, err = self.run_cli(*argv)
        self.assertEqual(code, 2)
        self.assertIn("inside the repository", err)
        self.assertFalse(os.path.exists(inside))


class TestRehearsal(Case):
    def test_clean_data_creates_both_indexes_and_leaves_the_backup(self):
        build_db(self.db)
        backup = self.backup()
        backup_sha = sha(backup)
        code, out, err = self.run_cli(*self.apply_argv(backup=backup))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(out.count(" created"), 2)
        self.assertEqual(index_names(self.db), INDEXES)
        self.assertEqual(sha(backup), backup_sha)
        self.assertIn(f"SHA-256 of --db after the change: {sha(self.db)}", out)

    def test_a_rerun_is_idempotent_and_writes_nothing(self):
        build_db(self.db)
        self.assertEqual(self.run_cli(*self.apply_argv())[0], 0)
        before = open(self.db, "rb").read()
        code, out, _ = self.run_cli(*self.apply_argv(backup=self.backup("backup2.db")))
        self.assertEqual(code, 0)
        self.assertEqual(out.count(" exists"), 2)
        self.assertIn("nothing was written", out)
        self.assertEqual(open(self.db, "rb").read(), before)

    def test_duplicates_refuse_everything(self):
        build_db(self.db, duplicate_groups=2)
        before_schema, before_bytes = schema(self.db), open(self.db, "rb").read()
        code, out, _ = self.run_cli(*self.apply_argv())
        self.assertEqual(code, 3)
        self.assertIn("uq_signals_identity_hash", out)
        self.assertIn("refused", out)
        self.assertIn("not_created", out)                           # the ready index is rolled back too
        self.assertEqual(index_names(self.db), set())
        self.assertEqual(schema(self.db), before_schema)            # no superseded_* column, same rows
        self.assertNotIn("superseded_at", schema(self.db)[1])
        self.assertEqual(open(self.db, "rb").read(), before_bytes)

    def _interrupted(self, error):
        build_db(self.db)
        before_schema, before_sha = schema(self.db), sha(self.db)
        real_create = uim._create_index
        calls = []

        def create_then_fail(conn, spec):
            calls.append(spec.name)
            real_create(conn, spec)
            raise error

        with mock.patch.object(uim, "_create_index", side_effect=create_then_fail):
            if isinstance(error, KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    self.run_cli(*self.apply_argv())
            else:
                code, _, err = self.run_cli(*self.apply_argv())
                self.assertEqual(code, cli.EXIT_ERROR)
                self.assertIn("rolled back", err)
        self.assertEqual(len(calls), 1)                             # it failed right after the first CREATE
        self.assertEqual(index_names(self.db), set())
        self.assertEqual(schema(self.db), before_schema)
        self.assertEqual(sha(self.db), before_sha)

    def test_an_error_mid_apply_rolls_everything_back(self):
        self._interrupted(sqlite3.OperationalError("disk I/O error (simulated)"))

    def test_an_interruption_mid_apply_rolls_everything_back(self):
        self._interrupted(KeyboardInterrupt())

    def test_a_change_after_verification_is_refused_under_the_lock(self):
        build_db(self.db)
        argv = self.apply_argv()
        real_sha = cli.file_sha256
        seen = []

        def drifting(path):
            # calls 1-2: the --db file and the backup before opening; call 3: the re-check under the lock
            seen.append(path)
            return real_sha(path) if len(seen) < 3 else "f" * 64
        with mock.patch.object(cli, "file_sha256", side_effect=drifting):
            code, _, err = self.run_cli(*argv)
        self.assertEqual(code, cli.EXIT_ERROR)
        self.assertIn("changed after it was verified", err)
        self.assertEqual(index_names(self.db), set())

    def test_rollback_drops_the_indexes_and_keeps_the_columns(self):
        build_db(self.db)
        self.assertEqual(self.run_cli(*self.apply_argv())[0], 0)
        code, out, err = self.run_cli(*self.apply_argv(mode="--rollback", token=cli.CONFIRM_ROLLBACK,
                                                       backup=self.backup("before_rollback.db")))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(out.count(" dropped"), 2)
        self.assertEqual(index_names(self.db), set())
        self.assertIn("superseded_at", schema(self.db)[1])
        code, out, _ = self.run_cli(*self.apply_argv(mode="--rollback", token=cli.CONFIRM_ROLLBACK,
                                                     backup=self.backup("again.db")))
        self.assertEqual(code, 0)
        self.assertEqual(out.count(" absent"), 2)

    def test_rollback_needs_its_own_token(self):
        build_db(self.db)
        code, _, err = self.run_cli(*self.apply_argv(mode="--rollback", token=cli.CONFIRM_APPLY))
        self.assertEqual(code, 2)
        self.assertIn(cli.CONFIRM_ROLLBACK, err)


class TestLibraryDefaultUnchanged(unittest.TestCase):
    def test_per_index_apply_still_creates_the_ready_index_beside_a_refused_one(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        initialize_signal_schema(conn)
        initialize_model_schema(conn)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(signals)")]
        for sid in ("s1", "s2"):
            values = {c: "x" for c in cols}
            values.update(signal_id=sid, signal_identity_hash="same")
            conn.execute(f"INSERT INTO signals ({','.join(values)}) VALUES ({','.join('?' * len(values))})",
                         list(values.values()))
        conn.commit()
        self.assertEqual({r.name: r.status for r in uim.apply(conn)},
                         {"uq_signals_identity_hash": "refused", "uq_predictions_current_model_observation": "created"})

    def test_check_clamps_the_sample(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        initialize_signal_schema(conn)
        initialize_model_schema(conn)
        self.assertEqual({r.status for r in uim.check(conn, sample=-5)}, {"ready"})


if __name__ == "__main__":
    unittest.main()
