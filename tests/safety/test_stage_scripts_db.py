"""
tests/safety/test_stage_scripts_db.py
-------------------------------------------
Every script that used to default to a protected database now requires
an explicit database, refuses a protected path without the explicit
`--allow-protected-db`, and performs no write without `--apply`
(Mission M02, G2; backlog QB-194, QB-254, QB-210).

Every database here is a throwaway file in a temporary directory. The
"protected" ones are only NAMED like the protected snapshot
(<tmp>/data/marketlens.db) to prove the guard refuses the name. No test
needs a network, a broker or a real database.
"""

import contextlib
import hashlib
import importlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.abspath(ROOT))
sys.path.insert(0, os.path.abspath(os.path.join(ROOT, "src")))

#: Pipeline stage scripts with an --apply flag (dry run without it).
APPLY_SCRIPTS = (
    "attribute_errors", "backfill_article_entities", "build_event_studies", "build_memory",
    "build_pit_labels", "build_research_observations", "compute_features", "evaluate_signals",
    "fuse_events", "generate_signals", "measure_outcomes", "populate_events", "predict",
    "promote_model", "run_challenger", "run_experiment", "run_research", "train_models",
)
#: Scripts whose dry-run flag is --dry-run.
DRY_RUN_SCRIPTS = ("cache_price_candles", "migrate_news_to_canonical")
#: Read-only report scripts and research/adaptive scripts with --db and no default.
REQUIRED_DB_SCRIPTS = APPLY_SCRIPTS + DRY_RUN_SCRIPTS + (
    "build_dashboard", "adaptive_allocation", "adaptive_market_data", "adaptive_universe",
    "audit_historical_corpus", "audit_intraday_data", "validate_market_data_billing",
    "freeze_research_handoff", "research_multi_horizon", "signal_horizon_status",
    "capture_report", "capture_status", "run_capture", "check_d20_readiness",
)
#: Maintenance scripts whose database is a required positional argument.
POSITIONAL_SCRIPTS = ("archive_old_articles", "reduce_database_size")
#: Dry-run executions that need no network (cache_price_candles is excluded: its
#: dry run may still query the price provider).
DRY_RUN_EXECUTABLE = tuple(s for s in APPLY_SCRIPTS) + ("migrate_news_to_canonical",)


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def make_db(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE placeholder (x INTEGER)")
    conn.execute("INSERT INTO placeholder VALUES (1)")
    conn.commit()
    conn.close()
    return path


def run_main(module_name, argv):
    """Run scripts.<module>.main with `argv`; return (exit code, output). Never raises."""
    module = importlib.import_module(f"scripts.{module_name}")
    out = io.StringIO()
    old = sys.argv
    sys.argv = [f"{module_name}.py"] + list(argv)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = module.main()
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
            except Exception as exc:  # noqa: BLE001 -- the file check is what matters
                code = f"raised {type(exc).__name__}: {exc}"
    finally:
        sys.argv = old
    return code, out.getvalue()


def extra_args(module_name, folder):
    if module_name == "compute_features":
        archive = os.path.join(folder, "archives")
        os.makedirs(archive, exist_ok=True)
        return ["--archive-dir", archive]
    if module_name == "run_capture":
        return ["--log-dir", folder, "--stop-file", os.path.join(folder, "STOP")]
    if module_name == "check_d20_readiness":
        return ["--ledger", os.path.join(folder, "ledger.jsonl")]
    if module_name == "adaptive_allocation":
        return ["--as-of", "2026-08-27", "--equity", "250"]
    if module_name == "adaptive_universe":
        return ["--as-of", "2026-08-27"]
    return []


class _Folder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.addCleanup(self._tmp.cleanup)


class TestDatabaseIsRequired(_Folder):

    def test_every_script_exits_2_without_a_database(self):
        for name in REQUIRED_DB_SCRIPTS + POSITIONAL_SCRIPTS:
            with self.subTest(script=name):
                code, out = run_main(name, extra_args(name, self.folder))
                self.assertEqual(code, 2, out[-400:])

    def test_no_script_keeps_a_protected_default(self):
        """The argparse default of --db is None everywhere (static, over the parsers)."""
        import argparse
        for name in REQUIRED_DB_SCRIPTS:
            with self.subTest(script=name):
                captured = {}

                def capture(parser, *args, **kwargs):
                    captured["actions"] = list(parser._actions)
                    raise SystemExit(0)
                module = importlib.import_module(f"scripts.{name}")
                with mock.patch.object(argparse.ArgumentParser, "parse_args", capture), \
                        contextlib.redirect_stdout(io.StringIO()):
                    try:
                        module.main()
                    except SystemExit:
                        pass
                db = [a for a in captured["actions"] if "--db" in a.option_strings]
                self.assertEqual(len(db), 1, name)
                self.assertIsNone(db[0].default, name)


class TestProtectedNamesAreRefused(_Folder):

    def setUp(self):
        super().setUp()
        self.protected = make_db(os.path.join(self.folder, "data", "marketlens.db"))
        self.before = sha(self.protected)

    def test_a_copy_named_like_the_snapshot_is_refused_and_untouched(self):
        for name in APPLY_SCRIPTS + DRY_RUN_SCRIPTS + ("build_dashboard",):
            modes = ([], ["--apply"]) if name in APPLY_SCRIPTS else (
                (["--dry-run"],) if name == "cache_price_candles" else ([],))
            for mode in modes:
                with self.subTest(script=name, mode=mode):
                    code, out = run_main(name, ["--db", self.protected] + mode
                                         + extra_args(name, self.folder))
                    self.assertEqual(code, 2, out[-400:])
                    self.assertIn("protected", out)
                    self.assertEqual(sha(self.protected), self.before)

    def test_positional_maintenance_scripts_refuse_it(self):
        for name in POSITIONAL_SCRIPTS:
            with self.subTest(script=name):
                code, out = run_main(name, [self.protected])
                self.assertEqual(code, 2, out[-400:])
                self.assertEqual(sha(self.protected), self.before)

    def test_research_scripts_refuse_it(self):
        for name in ("adaptive_allocation", "adaptive_universe", "audit_historical_corpus",
                     "audit_intraday_data", "research_multi_horizon", "signal_horizon_status",
                     "freeze_research_handoff"):
            with self.subTest(script=name):
                code, out = run_main(name, ["--db", self.protected] + extra_args(name, self.folder))
                self.assertEqual(code, 2, out[-400:])
                self.assertIn("protected", out)
                self.assertEqual(sha(self.protected), self.before)

    def test_capture_scripts_refuse_the_capture_store_name(self):
        store = make_db(os.path.join(self.folder, "data", "capture", "intraday_capture.db"))
        before = sha(store)
        for name in ("run_capture", "capture_status", "capture_report"):
            with self.subTest(script=name):
                code, out = run_main(name, ["--db", store] + extra_args(name, self.folder))
                self.assertEqual(code, 2, out[-400:])
                self.assertEqual(sha(store), before)

    def test_the_daily_entry_points_refuse_it_before_any_collection(self):
        import run_daily
        with mock.patch.object(run_daily, "RSSCollector") as collector, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                run_daily.main(["--db", self.protected])
            self.assertEqual(caught.exception.code, 2)
            with self.assertRaises(SystemExit) as caught:
                run_daily.main([])
            self.assertEqual(caught.exception.code, 2)
        collector.assert_not_called()
        self.assertEqual(sha(self.protected), self.before)

    def test_the_publication_cli_refuses_a_missing_or_protected_db(self):
        from scripts import db_publication as cli
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for argv in (["download"], ["publish"], ["download", "--db", self.protected]):
                with self.subTest(argv=argv):
                    with self.assertRaises(SystemExit) as caught:
                        cli.main(argv)
                    self.assertEqual(caught.exception.code, 2)
        self.assertEqual(sha(self.protected), self.before)


class TestDryRunsCannotWrite(_Folder):
    """QB-194 closure: without --apply the database file is byte-identical."""

    def test_every_stage_dry_run_leaves_the_file_identical(self):
        for name in DRY_RUN_EXECUTABLE:
            with self.subTest(script=name):
                db = make_db(os.path.join(self.folder, name, "copy.db"))
                before = (sha(db), os.path.getmtime(db), os.path.getsize(db))
                argv = ["--db", db] + extra_args(name, os.path.dirname(db))
                if name == "migrate_news_to_canonical":
                    argv.append("--dry-run")
                run_main(name, argv)
                self.assertEqual((sha(db), os.path.getmtime(db), os.path.getsize(db)), before, name)
                self.assertFalse(os.path.exists(db + "-journal"), name)
                self.assertFalse(os.path.exists(db + "-wal"), name)

    def test_fuse_events_dry_run_creates_no_schema_in_the_file(self):
        db = make_db(os.path.join(self.folder, "fuse", "copy.db"))
        run_main("fuse_events", ["--db", db, "--max-db-mb", "500"])
        conn = sqlite3.connect(db)
        try:
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
        finally:
            conn.close()
        self.assertEqual(names, {"placeholder"})

    def test_the_fusion_gate_runs_no_ddl_on_a_file_in_a_dry_run(self):
        from src.pipeline import fusion_input_gate
        db = make_db(os.path.join(self.folder, "gate", "copy.db"))
        before = sha(db)
        conn = sqlite3.connect(db)
        try:
            with self.assertRaises(fusion_input_gate.FusionInputRejected) as caught:
                fusion_input_gate.prepare_ledger(conn, apply=False)
            self.assertEqual(caught.exception.reason, "ledger_absent")
        finally:
            conn.close()
        self.assertEqual(sha(db), before)

    def test_the_fusion_gate_still_creates_its_ledger_with_apply(self):
        from src.pipeline import fusion_input_gate
        db = make_db(os.path.join(self.folder, "gate2", "copy.db"))
        conn = sqlite3.connect(db)
        try:
            fusion_input_gate.prepare_ledger(conn, apply=True)
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
        self.assertTrue({"pipeline_runs", "pipeline_run_staging", "pipeline_run_consumption"} <= names)


class TestArchiveDirectory(_Folder):
    """QB-254: compute_features needs an explicit, existing --archive-dir."""

    def test_a_missing_archive_directory_is_refused(self):
        db = make_db(os.path.join(self.folder, "copy.db"))
        before = sha(db)
        code, out = run_main("compute_features", ["--db", db, "--archive-dir",
                                                  os.path.join(self.folder, "absent"), "--apply"])
        self.assertEqual(code, 2, out[-400:])
        self.assertIn("archive directory does not exist", out)
        self.assertEqual(sha(db), before)

    def test_the_archive_directory_is_required(self):
        db = make_db(os.path.join(self.folder, "copy.db"))
        code, out = run_main("compute_features", ["--db", db])
        self.assertEqual(code, 2, out[-400:])
        self.assertIn("--archive-dir", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
