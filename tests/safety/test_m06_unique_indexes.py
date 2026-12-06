"""
tests/safety/test_m06_unique_indexes.py
-----------------------------------------
M06 (F, owner decision O-M05-3b): the UNIQUE natural-key indexes of M03
(`scripts/migrate_unique_indexes.py --apply`) are an OWNER-RUN release step.
Before the owner runs it on the published database, this proves on SYNTHETIC
databases with both indexes applied that

  * the pipeline's signal writer (SignalRepository through SignalEngine, as
    scripts/generate_signals.py uses it) and prediction writers
    (`save_predictions` via scripts/predict.py and scripts/train_models.py)
    still work, including re-runs, `--rescore` and supersession;
  * a duplicate natural key is refused by SQLite;
  * re-running the migration is idempotent;
  * the rollback (DROP INDEX) leaves working writers;
  * no workflow applies the migration (it stays an owner step).

Stages 8-10 are never run on real data here. No network.
"""
import io
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.predict as predict  # noqa: E402
import scripts.train_models as train  # noqa: E402
from scripts.migrate_unique_indexes import main as migrate_main  # noqa: E402
from src.data_access import unique_index_migrations as uim  # noqa: E402
from src.domain.signal_models import SignalStatus  # noqa: E402
from src.signals.validator import SignalValidator, ValidationConfig  # noqa: E402
from tests.scripts.test_train_models import seed  # noqa: E402
from tests.signals.test_signal_output_consistency import CUTOFF, RepositoryCase  # noqa: E402

INDEXES = {"uq_signals_identity_hash", "uq_predictions_current_model_observation"}


def run(module, db, *flags):
    argv, sys.argv = sys.argv, ["x", "--db", db, *flags]
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            code = module.main()
    finally:
        sys.argv = argv
    return code, out.getvalue()


def indexes(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")} & INDEXES


def guarded_apply_argv(db, folder):
    """M08 (A5): `--apply` now also needs the explicit confirmation, the SHA-256 of
    the file and a verified backup; the migration itself is the same."""
    import hashlib
    import shutil
    backup = os.path.join(folder, "backup_%d.db" % len(os.listdir(folder)))
    shutil.copyfile(db, backup)
    with open(db, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    return ["--db", db, "--apply", "--confirm", "CREATE-UNIQUE-INDEXES", "--expected-sha256", sha,
            "--backup", backup]


class TestSignalWriterOnIndexedTable(RepositoryCase):
    def setUp(self):
        super().setUp()
        self.assertEqual({r.name: r.status for r in uim.apply(self.conn)},
                         {"uq_signals_identity_hash": "created", "uq_predictions_current_model_observation": "created"})

    def test_the_same_claim_twice_is_one_row_and_no_integrity_error(self):
        first, _ = self.process(0.04, CUTOFF)
        again, _ = self.process(0.04, CUTOFF)
        self.assertEqual(again.signal_id, first.signal_id)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 1)

    def test_a_distinct_claim_and_its_supersession_are_written(self):
        first, _ = self.process(0.04, CUTOFF)
        second, report = self.process(-0.04, CUTOFF, validator=SignalValidator(ValidationConfig(version="v2")))
        self.assertNotEqual(second.signal_id, first.signal_id)
        self.assertEqual(second.status, SignalStatus.SUPERSEDED)
        self.assertEqual(report.history_conflicts, 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 2)

    def test_resaving_the_same_claim_is_an_update(self):
        first, _ = self.process(0.04, CUTOFF)
        first.status = SignalStatus.EXPIRED
        self.repository.save(first)
        self.assertEqual(self.conn.execute("SELECT status FROM signals").fetchone()[0], "expired")

    def test_a_raw_duplicate_identity_is_refused_by_sqlite(self):
        self.process(0.04, CUTOFF)
        columns = [r[1] for r in self.conn.execute("PRAGMA table_info(signals)")]
        row = dict(zip(columns, self.conn.execute("SELECT * FROM signals").fetchone()))
        row["signal_id"] = "forged-duplicate"
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(f"INSERT INTO signals ({','.join(row)}) VALUES ({','.join('?' * len(row))})",
                              list(row.values()))


class TestPredictionWritersOnIndexedTable(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = os.path.join(self.dir.name, "indexed.db")
        seed(self.db, n=300)
        code, out = run(train, self.db, "--apply", "--validation", "single")      # creates `predictions`
        self.assertEqual(code, 0, out)
        from src.data_access.signal_schema import initialize_signal_schema
        conn = sqlite3.connect(self.db)
        initialize_signal_schema(conn)                                             # both tables, as published
        conn.close()
        self.assertEqual(migrate_main(guarded_apply_argv(self.db, self.dir.name)), 0)
        conn = sqlite3.connect(self.db)
        try:
            self.assertEqual(indexes(conn), INDEXES)
        finally:
            conn.close()

    def query(self, sql):
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(sql).fetchall()
        finally:
            conn.close()

    def test_training_and_scoring_write_under_the_index(self):
        code, out = run(train, self.db, "--apply", "--validation", "single")       # second model, own predictions
        self.assertEqual(code, 0, out)
        code, out = run(predict, self.db, "--apply", "--experimental", "--max-age-days", "0")
        self.assertEqual(code, 0, out)
        code, out = run(predict, self.db, "--apply", "--experimental", "--max-age-days", "0", "--rescore")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.query("SELECT COUNT(*) FROM (SELECT trained_model_id, observation_id FROM predictions "
                                    "WHERE superseded_at IS NULL GROUP BY 1, 2 HAVING COUNT(*) > 1)")[0][0], 0)
        self.assertGreater(self.query("SELECT COUNT(*) FROM predictions WHERE superseded_at IS NOT NULL")[0][0], 0)

    def test_rerunning_the_migration_is_idempotent(self):
        conn = sqlite3.connect(self.db)
        try:
            before = conn.execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall()
            self.assertEqual({r.status for r in uim.apply(conn)}, {"exists"})
            self.assertEqual({r.status for r in uim.plan(conn)}, {"exists"})
            self.assertEqual(conn.execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall(), before)
        finally:
            conn.close()
        self.assertEqual(migrate_main(guarded_apply_argv(self.db, self.dir.name)), 0)

    def test_the_rollback_drops_the_indexes_and_the_writers_still_work(self):
        conn = sqlite3.connect(self.db)
        try:
            for name in sorted(INDEXES):
                conn.execute(f"DROP INDEX IF EXISTS {name}")
            conn.commit()
            self.assertEqual(indexes(conn), set())
            self.assertEqual({r.status for r in uim.plan(conn)}, {"ready"})
        finally:
            conn.close()
        code, out = run(predict, self.db, "--apply", "--experimental", "--max-age-days", "0", "--rescore")
        self.assertEqual(code, 0, out)


class TestTheMigrationIsAnOwnerStep(unittest.TestCase):
    def test_no_workflow_applies_the_migration(self):
        folder = os.path.join(ROOT, ".github", "workflows")
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                text = fh.read()
            self.assertIsNone(re.search(r"migrate_unique_indexes|unique_index_migrations", text), name)

    def test_without_apply_the_cli_only_reports(self):
        source = open(os.path.join(ROOT, "scripts", "migrate_unique_indexes.py"), encoding="utf-8").read()
        # M08 (A5): the read-only modes (plan, --check) open the file read-only; only the guarded
        # --apply / --rollback open it for writing (behaviour: tests/safety/test_m08_unique_index_tooling.py).
        self.assertIn("open_pipeline_db(args.db, apply=False, allow_protected=False)", source)
        self.assertIn("uim.check(conn, sample=args.sample) if args.check else uim.plan(conn)", source)
        self.assertIn("real = _verified_inputs(args, token)", source)


if __name__ == "__main__":
    unittest.main()
