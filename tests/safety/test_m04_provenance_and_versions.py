"""
tests/safety/test_m04_provenance_and_versions.py
---------------------------------------------------
Mission M04, Phase 4: signal provenance (P2) and the version-comparison report
(P1). Synthetic temporary databases only.
"""

import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UTC = timezone.utc
NOW = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


def _sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class ProvenanceCase(unittest.TestCase):
    def setUp(self):
        from src.data_access.model_schema import initialize_model_schema
        from src.data_access.research_schema import initialize_research_schema
        from tests.signals.test_signal_engine import EngineTestCase
        self.case = EngineTestCase()
        self.case.setUp()
        self.conn = self.case.conn
        initialize_research_schema(self.conn)
        initialize_model_schema(self.conn)
        for model_id, label_version, contract in (("tm-1", "v1", "evaluation-contract-v2"),
                                                  ("tm-2", "pit-session-v1", None)):
            self.conn.execute("""INSERT INTO trained_models (trained_model_id, model_id, model_qualified_id, name,
                task, family, model_version, label_name, label_version, hyperparameters_json, parameters_json,
                feature_names_json, train_start, train_end, train_sample_size, status, training_notes_json,
                trained_at, evaluation_contract_version)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                              (model_id, "ridge", f"m{model_id[-1]}:v1", "Ridge", "abnormal_return",
                               "ridge_regression", "v1", "d5.abnormal_return", label_version, "{}", "{}", "[]",
                               "2026-01-01T00:00:00+00:00", "2026-06-01T00:00:00+00:00", 100, "evaluated", "[]",
                               "2026-06-02T00:00:00+00:00", contract))
        for prediction_id, model_id in (("pr-1", "tm-1"), ("pr-2", "tm-2")):
            self.conn.execute("""INSERT INTO predictions (prediction_id, trained_model_id, model_qualified_id,
                observation_id, predicted_value, information_cutoff, feature_set_version, predicted_at,
                model_status, selection_policy) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                              (prediction_id, model_id, f"m{model_id[-1]}:v1", "obs-1", 0.03, NOW.isoformat(), "v1",
                               NOW.isoformat(), "evaluated", "experimental"))
        self.conn.commit()

    def tearDown(self):
        self.case.tearDown()

    def run_engine(self, context=None):
        from tests.signals.test_signal_engine import make_context, make_strategy
        return self.case.engine.run([make_strategy()], [context or make_context()], now=NOW)


class TestSignalProvenance(ProvenanceCase):
    def test_a_new_signal_records_its_lineage(self):
        from src.signals.provenance import PROVENANCE_VERSION, explain_signal
        self.run_engine()
        signal_id = self.conn.execute("SELECT signal_id FROM signals").fetchone()[0]
        rows = self.conn.execute("SELECT prediction_id, provenance_version, identity_version, "
                                 "validation_config_version, label_version, evaluation_contract_version, "
                                 "model_status_at_prediction, selection_policy FROM signal_provenance "
                                 "WHERE signal_id = ? ORDER BY prediction_id", (signal_id,)).fetchall()
        self.assertEqual([r[0] for r in rows], ["", "pr-1", "pr-2"])
        self.assertTrue(all(r[1] == PROVENANCE_VERSION for r in rows))
        self.assertTrue(all(r[2] == "signal-identity-v2" for r in rows))
        self.assertEqual(rows[1][4:], ("v1", "evaluation-contract-v2", "evaluated", "experimental"))
        self.assertEqual(rows[2][4:6], ("pit-session-v1", None))
        explained = explain_signal(self.conn, signal_id)
        self.assertEqual(explained["provenance"], PROVENANCE_VERSION)
        self.assertEqual([c["prediction_id"] for c in explained["contributions"]], ["pr-1", "pr-2"])
        self.assertEqual(explained["status_history"][0]["reason"], "created")

    def test_provenance_is_append_only(self):
        self.run_engine()
        signal_id = self.conn.execute("SELECT signal_id FROM signals").fetchone()[0]
        before = self.conn.execute("SELECT * FROM signal_provenance ORDER BY 1, 2").fetchall()
        self.conn.execute("UPDATE predictions SET model_status = 'active'")    # a later promotion
        self.conn.commit()
        signal = self.case.repo.get(signal_id)
        signal.status = signal.status.__class__("expired")
        self.case.repo.save(signal)                                          # a re-save
        self.assertEqual(self.conn.execute("SELECT * FROM signal_provenance ORDER BY 1, 2").fetchall(), before)

    def test_a_rolled_back_signal_leaves_no_provenance(self):
        from tests.signals.test_signal_engine import make_context, make_strategy
        original = self.case.repo.supersede

        def explode(*args, **kwargs):
            raise RuntimeError("simulated failure after the save")
        self.run_engine(make_context(cutoff=NOW - timedelta(hours=12)))
        self.case.repo.supersede = explode
        try:
            with self.assertRaises(RuntimeError):
                self.case.engine.run([make_strategy()], [make_context(value=-0.03)], now=NOW)
        finally:
            self.case.repo.supersede = original
        signals = {r[0] for r in self.conn.execute("SELECT signal_id FROM signals")}
        recorded = {r[0] for r in self.conn.execute("SELECT DISTINCT signal_id FROM signal_provenance")}
        self.assertEqual(recorded, signals)                                 # nothing for the rolled-back one

    def test_a_signal_that_is_never_live_is_recorded_superseded_from_the_start(self):
        from src.signals.validator import SignalValidator, ValidationConfig
        from src.signals.engine import SignalEngine
        from tests.signals.test_signal_engine import make_context, make_strategy
        self.run_engine()
        variant_engine = SignalEngine(self.case.repo, SignalValidator(ValidationConfig(
            version="v9", min_confidence=0.05, min_strength=0.01, max_prediction_age_days=3650)))
        report = variant_engine.run([make_strategy()], [make_context()], now=NOW)
        self.assertEqual(report.configuration_variants, 1)
        variant = self.conn.execute("SELECT signal_id FROM signals WHERE status = 'superseded'").fetchone()[0]
        log = self.conn.execute("SELECT from_status, to_status FROM signal_status_transitions WHERE signal_id = ?",
                                (variant,)).fetchall()
        self.assertEqual(log, [(None, "superseded")])                        # never active, not for an instant
        status = self.conn.execute("SELECT status_at_creation FROM signal_provenance WHERE signal_id = ? AND "
                                   "prediction_id = ''", (variant,)).fetchone()[0]
        self.assertEqual(status, "superseded")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM signals WHERE status = 'active'").fetchone()[0], 1)

    def test_a_contribution_without_a_prediction_id_is_kept(self):
        from src.signals.provenance import record_provenance
        self.run_engine()
        signal = self.case.repo.get(self.conn.execute("SELECT signal_id FROM signals").fetchone()[0])
        signal.signal_id = "sig-synthetic"
        signal.contributions[0].prediction_id = ""
        self.assertEqual(record_provenance(self.conn, signal), 3)              # signal row + both contributions
        ids = [r[0] for r in self.conn.execute("SELECT prediction_id FROM signal_provenance WHERE signal_id = "
                                               "'sig-synthetic' ORDER BY 1")]
        self.assertEqual(ids[0], "")
        self.assertIn("(no prediction id #0)", ids)

    def test_a_pre_m04_signal_is_reported_as_such(self):
        from src.signals.provenance import PRE_M04, explain_signal
        self.run_engine()
        signal_id = self.conn.execute("SELECT signal_id FROM signals").fetchone()[0]
        self.conn.execute("DELETE FROM signal_provenance")                  # as a pre-M04 row would be
        self.conn.commit()
        self.assertEqual(explain_signal(self.conn, signal_id)["provenance"], PRE_M04)
        self.assertEqual(explain_signal(self.conn, "sig-unknown")["found"], False)

    def test_the_cli_is_read_only_and_explains(self):
        from scripts import explain_signal as cli
        self.run_engine()
        signal_id = self.conn.execute("SELECT signal_id FROM signals").fetchone()[0]
        self.conn.commit()
        before = _sha(self.case.db_path)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--db", self.case.db_path, "--explain", signal_id]), 0)
        self.assertIn("pr-1", out.getvalue())
        self.assertIn("evaluation-contract-v2", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--db", self.case.db_path, "--explain", signal_id, "--json"]), 0)
        self.assertEqual(json.loads(out.getvalue())["signal"]["signal_id"], signal_id)
        self.assertEqual(_sha(self.case.db_path), before)

    def test_the_owner_map_declares_the_new_tables(self):
        from src.data_access import table_owners
        text = open(table_owners.__file__, encoding="utf-8").read()
        for table, owner in (("signal_provenance", "src/signals/provenance.py"),
                             ("signal_status_transitions", "src/data_access/signal_repository.py"),
                             ("event_study_inputs", "scripts/build_event_studies.py")):
            self.assertIn(f"'{table}': '{owner}'", text)


class TestVersionComparisonReport(unittest.TestCase):
    def setUp(self):
        from src.data_access.attribution_schema import initialize_attribution_schema
        from src.data_access.model_schema import initialize_model_schema
        from src.data_access.outcome_schema import initialize_outcome_schema
        from src.data_access.signal_schema import initialize_signal_schema
        handle, self.path = tempfile.mkstemp(suffix=".sqlite")
        os.close(handle)
        conn = sqlite3.connect(self.path)
        initialize_outcome_schema(conn)
        initialize_attribution_schema(conn)
        initialize_model_schema(conn)
        initialize_signal_schema(conn)
        for version, result in (("v1", "hit"), ("v2", "miss")):
            for subject, horizon in (("s1", "5d"), ("s2", "5d"), ("s3", "20d")):
                conn.execute("""INSERT INTO outcome_measurements (subject_kind, subject_id, horizon, method_version,
                    horizon_value, horizon_unit, status, reference_rule, direction_result, expected_direction,
                    simple_return, computed_at) VALUES ('signal',?,?,?,5.0,'d','available','r',?,'long',0.01,
                    '2026-09-01T00:00:00+00:00')""",
                             (subject, horizon, version, result if subject == "s1" else "hit"))
        conn.execute("""CREATE TABLE autoresearch_window_usage (usage_id TEXT PRIMARY KEY, window_key TEXT,
            hypothesis_id TEXT, experiment_id TEXT, family_id TEXT, cycle_id TEXT, used_at TEXT)""")
        conn.execute("INSERT INTO autoresearch_window_usage VALUES ('u1','2026-01-01..2026-03-31','','','',NULL,'x')")
        conn.execute("INSERT INTO autoresearch_window_usage VALUES ('u2','2026-03-01..2026-06-30','','','',NULL,'x')")
        conn.commit()
        conn.close()

    def tearDown(self):
        for suffix in ("", "-journal", "-wal", "-shm"):
            try:
                os.remove(self.path + suffix)
            except OSError:
                pass

    def test_the_report_compares_and_leaves_the_file_identical(self):
        from scripts import version_comparison_report as report_script
        before = _sha(self.path)
        out = tempfile.mkdtemp(prefix="m04-versions-")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(report_script.main(["--db", self.path, "--out", out]), 0)
            name = next(n for n in os.listdir(out) if n.endswith(".json"))
            with open(os.path.join(out, name), encoding="utf-8") as handle:
                report = json.load(handle)
        finally:
            shutil.rmtree(out, ignore_errors=True)
        self.assertEqual(_sha(self.path), before)
        outcomes = report["sections"]["outcomes"]
        self.assertEqual(outcomes["rows_by_version"], {"v1": 2, "v2": 2})       # the 20d rows never read
        self.assertEqual(outcomes["direction_result_v1_vs_v2"]["disagree"], 1)
        reuse = report["sections"]["window_reuse"]
        # M09 (O-M09-10): `--out` receives the counts-only public view; its count keys avoid "window".
        self.assertEqual(reuse["reuse_keys_whose_count_rises"], 2)
        self.assertIn("resolver-context-v2", report["not_computable_here"])
        self.assertEqual(report["sections"]["unexpectedness"]["outcomes"], 2)  # the 20d row never read
        self.assertEqual(report["sections"]["signal_identity"]["status"], "ok")
        self.assertEqual(report["sections"]["corroboration"]["status"], "absent")

    def test_protected_windows_and_predictors_are_excluded_in_the_sql(self):
        from scripts import version_comparison_report as report_script
        source = open(report_script.__file__, encoding="utf-8").read()
        self.assertEqual(report_script.LABEL_WINDOWS, ("d1", "d5"))
        for token in ("d20", "20d", "60d"):
            self.assertIn(token, report_script.EXCLUDED_WINDOWS)
        self.assertIn("market.return_60d", report_script.EXCLUDED_FEATURES)
        for forbidden in ("protected_tests", "experiments", "ledger", "capture"):
            self.assertNotIn(f"FROM {forbidden}", source)
        self.assertIn("scratch=True", source)
        self.assertIn("apply=False", source)

    def test_the_report_refuses_a_protected_path(self):
        from scripts import version_comparison_report as report_script
        folder = tempfile.mkdtemp(prefix="m04-guard-")
        try:
            protected = os.path.join(folder, "data", "marketlens.db")
            os.makedirs(os.path.dirname(protected))
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                report_script.main(["--db", protected, "--out", folder])
            self.assertEqual(caught.exception.code, 2)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


@unittest.skipUnless(yaml is not None, "PyYAML unavailable")
class TestVersionComparisonWorkflow(unittest.TestCase):
    def test_manual_read_only_and_never_publishes(self):
        path = os.path.join(ROOT, ".github", "workflows", "version_comparison.yml")
        with open(path, encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        self.assertEqual(list(doc.get(True, doc.get("on"))), ["workflow_dispatch"])
        self.assertEqual(doc["permissions"], {"contents": "read"})
        self.assertNotIn("concurrency", doc)
        runs = [s.get("run", "") or "" for job in doc["jobs"].values() for s in job["steps"]]
        self.assertEqual(sum("db_publication.py download" in r for r in runs), 1)
        self.assertFalse(any("db_publication.py publish" in r or "git push" in r for r in runs))
        self.assertTrue(any("version_comparison_report.py" in r and "--apply" not in r for r in runs))
        self.assertTrue(all(job.get("timeout-minutes") for job in doc["jobs"].values()))


if __name__ == "__main__":
    unittest.main()
