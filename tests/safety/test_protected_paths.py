"""
tests/safety/test_protected_paths.py
-------------------------------------------
The protected-path guard and the hermetic test flag (Mission M02, G1;
backlog QB-194 base, QB-216, QB-202).

Every path used here lives in a temporary directory. The real protected
files are only ever NAMED, to assert that the guard refuses them; the
guard never opens a path to classify it.
"""

import argparse
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)

from src.safety import protected_paths as P  # noqa: E402

HERMETIC = P.HERMETIC_ENV
ALLOW = P.ALLOW_PROTECTED_TESTS_ENV

#: The 17 protected-touching modules of 07_VERIFICATION_CONSTRAINTS.md §1.1.
PROTECTED_MODULES = (
    "tests/adaptive/test_corpus_recovery.py", "tests/adaptive/test_dynamic_universe.py",
    "tests/adaptive/test_event_boundary.py", "tests/adaptive/test_f6b_frozen_experiment.py",
    "tests/adaptive/test_f6c_calibration.py", "tests/adaptive/test_f6d_feature_information.py",
    "tests/adaptive/test_freshness_and_legacy.py", "tests/adaptive/test_market_data_boundary.py",
    "tests/adaptive/test_recovery_boundary.py", "tests/adaptive/test_research_discipline.py",
    "tests/adaptive/test_research_snapshot_integrity.py", "tests/adaptive/test_sample_adequacy.py",
    "tests/adaptive/test_signal_boundary.py", "tests/adaptive/test_thesis_boundary.py",
    "tests/research/test_canonical_reference_integrity.py",
    "tests/research/test_protected_ledger.py", "tests/research/test_research_integrity_25_9d.py",
)


def env(**values):
    """Patch the two flags exactly: a value of None removes the variable."""
    patcher = mock.patch.dict(os.environ, {}, clear=False)

    class _Ctx:
        def __enter__(self):
            patcher.start()
            for key, value in values.items():
                name = {"hermetic": HERMETIC, "allow": ALLOW}[key]
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
            return self

        def __exit__(self, *exc):
            patcher.stop()
            return False

    return _Ctx()


class _TempCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def make_db(self, *parts):
        path = self.path(*parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE t (x INTEGER)")
        conn.execute("INSERT INTO t VALUES (1)")
        conn.commit()
        conn.close()
        return path

    @staticmethod
    def read_bytes(path):
        with open(path, "rb") as handle:
            return handle.read()


class TestClassification(_TempCase):

    def test_every_protected_pattern_is_recognised(self):
        cases = {
            ("data", "marketlens.db"): "canonical_db",
            ("data", "marketlens_corpus_v2.db"): "corpus_v2",
            ("data", "capture", "intraday_capture.db"): "capture",
            ("data", "capture", "logs", "x.log"): "capture",
            ("research", "protected_tests", "ledger.jsonl"): "ledger",
            ("docs", "recovery", "manifest.json"): "recovery",
            ("MarketLensRecovery", "marketlens_research_v3.db"): "recovery",
            ("MarketLensBackups", "marketlens-db-latest-run19.db"): "recovery",
        }
        for parts, category in cases.items():
            self.assertEqual(P.protected_category(self.path(*parts)), category, parts)

    def test_sqlite_side_files_are_protected_with_their_database(self):
        for suffix in ("-wal", "-shm", "-journal"):
            self.assertEqual(P.protected_category(self.path("data", "marketlens.db" + suffix)),
                             "canonical_db")

    def test_matching_ignores_case(self):
        self.assertEqual(P.protected_category(self.path("DATA", "MarketLens.DB")), "canonical_db")
        self.assertEqual(P.protected_category(self.path("Research", "Protected_Tests", "x")), "ledger")

    def test_ordinary_paths_are_not_protected(self):
        for parts in (("marketlens.db",), ("work", "marketlens_copy.db"), ("data", "other.db"),
                      ("capture", "x.db"), ("tests", "data", "fixture.db")):
            self.assertIsNone(P.protected_category(self.path(*parts)), parts)
        self.assertIsNone(P.protected_category(None))
        self.assertIsNone(P.protected_category(""))

    def test_the_repository_files_are_classified_without_being_opened(self):
        with mock.patch("builtins.open", side_effect=AssertionError("opened")):
            self.assertEqual(P.protected_category(os.path.join(ROOT, "data", "marketlens.db")),
                             "canonical_db")
            self.assertEqual(P.protected_category(
                os.path.join(ROOT, "research", "protected_tests", "ledger.jsonl")), "ledger")


class TestFlags(unittest.TestCase):

    def test_truth_table(self):
        table = [
            (None, None, False, False),
            ("1", None, True, False),
            (None, "1", False, True),
            ("1", "1", True, False),      # the hermetic flag wins
            ("0", "1", False, True),
            (" 1 ", "1", True, False),
            ("true", "1", False, True),   # only the exact value "1" counts
        ]
        for hermetic_value, allow_value, is_hermetic, allowed in table:
            with env(hermetic=hermetic_value, allow=allow_value):
                self.assertEqual(P.hermetic(), is_hermetic, (hermetic_value, allow_value))
                self.assertEqual(P.protected_tests_allowed(), allowed, (hermetic_value, allow_value))

    def test_the_test_package_forced_the_hermetic_flag(self):
        """tests/__init__.py sets the flag unless the owner opted in."""
        if os.environ.get(ALLOW, "").strip() == "1":
            self.skipTest("owner opt-in is set for this process")
        self.assertTrue(P.hermetic())
        self.assertFalse(P.protected_tests_allowed())

    def test_the_package_rule_reproduced_in_a_clean_environment(self):
        source = open(os.path.join(ROOT, "tests", "__init__.py"), encoding="utf-8").read()
        for allow_value, expected in ((None, "1"), ("1", None), ("0", "1")):
            with env(hermetic=None, allow=allow_value):
                exec(compile(source, "tests/__init__.py", "exec"), {"__name__": "probe"})
                self.assertEqual(os.environ.get(HERMETIC), expected, allow_value)


class TestGuard(_TempCase):

    def test_hermetic_mode_refuses_every_protected_path_even_when_allowed(self):
        with env(hermetic="1"):
            for parts in (("data", "marketlens.db"), ("data", "capture", "x.db"),
                          ("research", "protected_tests", "ledger.jsonl"), ("docs", "recovery", "y")):
                with self.assertRaises(P.ProtectedPathError) as caught:
                    P.guard_path(self.path(*parts), allow_protected=True)
                self.assertEqual(caught.exception.code, 2)
                self.assertIn("hermetic", str(caught.exception))

    def test_hermetic_mode_refuses_the_real_repository_paths(self):
        with env(hermetic="1"):
            for parts in (("data", "marketlens.db"), ("data", "marketlens_corpus_v2.db"),
                          ("research", "protected_tests", "ledger.jsonl")):
                with self.assertRaises(P.ProtectedPathError):
                    P.guard_path(os.path.join(ROOT, *parts), allow_protected=True)

    def test_outside_hermetic_mode_a_protected_path_needs_an_explicit_allowance(self):
        target = self.path("data", "marketlens.db")
        with env(hermetic=None):
            with self.assertRaises(P.ProtectedPathError):
                P.guard_path(target)
            with self.assertRaises(P.ProtectedPathError):
                P.guard_path(target, allow_protected=["capture"])
            self.assertEqual(P.guard_path(target, allow_protected=True),
                             os.path.realpath(target))
            self.assertEqual(P.guard_path(target, allow_protected=["canonical_db"]),
                             os.path.realpath(target))

    def test_an_ordinary_path_passes_in_every_mode(self):
        target = self.path("work", "copy.db")
        for value in (None, "1"):
            with env(hermetic=value):
                self.assertEqual(P.guard_path(target), os.path.realpath(target))

    def test_hermetic_guard_only_acts_under_the_flag(self):
        target = self.path("research", "protected_tests", "ledger.jsonl")
        with env(hermetic=None):
            self.assertEqual(P.hermetic_guard(target), target)
        with env(hermetic="1"):
            with self.assertRaises(P.ProtectedPathError):
                P.hermetic_guard(target)

    def test_a_missing_path_is_refused_with_exit_2(self):
        for value in (None, ""):
            with self.assertRaises(P.ProtectedPathError) as caught:
                P.guard_path(value)
            self.assertEqual(caught.exception.code, 2)

    def test_the_refusal_is_a_system_exit_with_status_2(self):
        self.assertTrue(issubclass(P.ProtectedPathError, SystemExit))


class TestDatabases(_TempCase):

    def test_no_database_argument_is_refused(self):
        for apply in (False, True):
            with self.assertRaises(P.ProtectedPathError) as caught:
                P.resolve_db(None, apply=apply)
            self.assertEqual(caught.exception.code, 2)

    def test_a_nonexistent_database_is_refused_unless_created_on_purpose(self):
        target = self.path("work", "new.db")
        with self.assertRaises(P.ProtectedPathError):
            P.resolve_db(target, apply=False)
        with self.assertRaises(P.ProtectedPathError):
            P.resolve_db(target, apply=True)
        with self.assertRaises(P.ProtectedPathError):
            P.resolve_db(target, apply=False, create=True)
        self.assertFalse(os.path.exists(target))
        os.makedirs(os.path.dirname(target))
        conn = P.resolve_db(target, apply=True, create=True)
        conn.close()
        self.assertTrue(os.path.exists(target))

    def test_a_dry_run_connection_is_read_only_and_leaves_the_file_identical(self):
        target = self.make_db("work", "copy.db")
        before = self.read_bytes(target)
        conn = P.resolve_db(target, apply=False)
        try:
            self.assertEqual(conn.execute("SELECT x FROM t").fetchone()[0], 1)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("INSERT INTO t VALUES (2)")
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("CREATE TABLE IF NOT EXISTS u (y INTEGER)")
        finally:
            conn.close()
        self.assertEqual(self.read_bytes(target), before)

    def test_a_scratch_dry_run_writes_only_to_memory(self):
        target = self.make_db("work", "copy.db")
        before = self.read_bytes(target)
        conn = P.resolve_db(target, apply=False, scratch=True)
        conn.execute("CREATE TABLE IF NOT EXISTS u (y INTEGER)")
        conn.execute("INSERT INTO t VALUES (2)")
        conn.commit()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM t").fetchone()[0], 2)
        conn.close()
        self.assertEqual(self.read_bytes(target), before)
        check = sqlite3.connect(target)
        self.assertEqual(check.execute("SELECT COUNT(*) FROM t").fetchone()[0], 1)
        self.assertIsNone(check.execute("SELECT 1 FROM sqlite_master WHERE name='u'").fetchone())
        check.close()

    def test_scratch_is_ignored_when_applying(self):
        target = self.make_db("work", "copy.db")
        conn = P.resolve_db(target, apply=True, scratch=True)
        conn.execute("INSERT INTO t VALUES (2)")
        conn.commit()
        conn.close()
        check = sqlite3.connect(target)
        self.assertEqual(check.execute("SELECT COUNT(*) FROM t").fetchone()[0], 2)
        check.close()

    def test_an_applied_connection_writes(self):
        target = self.make_db("work", "copy.db")
        conn = P.resolve_db(target, apply=True)
        conn.execute("INSERT INTO t VALUES (2)")
        conn.commit()
        conn.close()
        check = sqlite3.connect(target)
        self.assertEqual(check.execute("SELECT COUNT(*) FROM t").fetchone()[0], 2)
        check.close()

    def test_a_database_named_like_the_protected_snapshot_is_refused(self):
        """Blueprint: a path named like data/marketlens.db inside a temp dir is refused."""
        target = self.make_db("data", "marketlens.db")
        before = self.read_bytes(target)
        for apply in (False, True):
            with self.assertRaises(P.ProtectedPathError):
                P.resolve_db(target, apply=apply)
        self.assertEqual(self.read_bytes(target), before)

    def test_the_explicit_flag_opens_a_protected_copy_only_outside_hermetic_mode(self):
        target = self.make_db("data", "marketlens.db")
        with env(hermetic=None):
            conn = P.resolve_db(target, apply=False, allow_protected=True)
            conn.close()
        with env(hermetic="1"):
            with self.assertRaises(P.ProtectedPathError):
                P.resolve_db(target, apply=False, allow_protected=True)

    def test_the_read_only_helper_handles_spaces_and_hashes_in_paths(self):
        target = self.make_db("odd dir #1", "copy.db")
        conn = P.connect_read_only(target)
        self.assertEqual(conn.execute("SELECT x FROM t").fetchone()[0], 1)
        conn.close()


class TestArguments(unittest.TestCase):

    def parser(self):
        parser = argparse.ArgumentParser()
        P.add_db_arguments(parser)
        return parser

    def test_db_is_required(self):
        with mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as caught:
                self.parser().parse_args([])
        self.assertEqual(caught.exception.code, 2)

    def test_the_allowance_comes_only_from_the_explicit_flag(self):
        args = self.parser().parse_args(["--db", "copy.db"])
        self.assertEqual(args.db, "copy.db")
        self.assertFalse(P.allow_from_args(args))
        args = self.parser().parse_args(["--db", "copy.db", "--allow-protected-db"])
        self.assertTrue(P.allow_from_args(args))
        self.assertFalse(P.allow_from_args(argparse.Namespace()))


class TestProtectedModulesNeedTheOptIn(unittest.TestCase):
    """
    The invariant of QB-216, checked statically over the 17 modules: no
    protected test is enabled by the mere existence of a file, and the
    ledger modules no longer read the real ledger.
    """

    PROTECTED_CONSTANTS = ("SOURCE_DB", "V2_DB", "V1_DB", "RESEARCH_DB", "CAPTURE_DB")

    def source(self, rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
            return handle.read()

    def test_no_existence_only_guard_remains(self):
        for rel in PROTECTED_MODULES:
            text = self.source(rel)
            for name in self.PROTECTED_CONSTANTS:
                self.assertNotIn(f"os.path.exists({name})", text, rel)

    def test_every_adaptive_module_uses_the_opt_in_helper(self):
        for rel in PROTECTED_MODULES[:14]:
            self.assertIn("protected_tests_allowed()", self.source(rel), rel)

    def test_the_ledger_modules_do_not_open_the_real_ledger(self):
        for rel in PROTECTED_MODULES[14:]:
            text = self.source(rel)
            self.assertNotIn("open(L.DEFAULT_LEDGER", text, rel)
            self.assertNotIn("open(REAL_LEDGER", text, rel)
            self.assertIn("SyntheticLedger", text, rel)

    def test_without_the_opt_in_the_helper_is_false_even_when_the_file_exists(self):
        with tempfile.TemporaryDirectory() as folder:
            present = os.path.join(folder, "present.db")
            open(present, "w").close()
            with env(hermetic="1", allow=None):
                self.assertFalse(P.protected_tests_allowed() and os.path.exists(present))
            with env(hermetic=None, allow=None):
                self.assertFalse(P.protected_tests_allowed() and os.path.exists(present))


if __name__ == "__main__":
    unittest.main(verbosity=2)
