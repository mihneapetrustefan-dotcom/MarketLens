"""
tests/scripts/test_train_walk_forward.py
----------------------------------------------
The scheduled training script with walk-forward validation (the default),
the point-in-time label path, and the rule that a model is never asked to
"predict" rows it was fitted on. Disposable databases only.
"""

import io
import json
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import scripts.build_pit_labels as pit_stage  # noqa: E402
import scripts.train_models as train  # noqa: E402
from src.data_access.model_schema import initialize_model_schema  # noqa: E402
from src.modeling import dataset as training_dataset  # noqa: E402
from src.modeling import inference  # noqa: E402
from src.modeling.selection import SelectionPolicy  # noqa: E402
from tests.impact import pit_fixture as fx  # noqa: E402
from tests.scripts.test_train_models import START, seed  # noqa: E402

SMALL = ["--folds", "3", "--min-train", "40", "--min-test", "20", "--bootstrap", "100"]


def run(module, db, *flags):
    argv, sys.argv = sys.argv, ["x", "--db", db, *flags]
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            code = module.main()
    finally:
        sys.argv = argv
    return code, out.getvalue()


class LegacyCase(unittest.TestCase):
    rows = 300

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "train.db")
        seed(self.db, n=self.rows)

    def tearDown(self):
        self.dir.cleanup()

    def query(self, sql, *params):
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()


class TestWalkForwardIsTheScheduledDefault(LegacyCase):
    def test_the_default_run_is_a_walk_forward_run_and_stores_all_of_it(self):
        code, out = run(train, self.db, "--apply", *SMALL)
        self.assertEqual(code, 0, out)
        runs = self.query("SELECT run_id, label_name, label_version, feature_policy, folds_valid, rows, "
                          "trained_model_id FROM walk_forward_runs")
        self.assertEqual(len(runs), 1)
        run_id, label, version, policy, folds_valid, rows, model_id = runs[0]
        self.assertEqual((label, version, policy, rows), ("d5.abnormal_return", "v1", "all-numeric-v1", 300))
        self.assertEqual(folds_valid, 3)
        self.assertEqual(self.query("SELECT trained_model_id, label_version FROM trained_models"),
                         [(model_id, "v1")])
        self.assertEqual(self.query("SELECT window_label FROM model_evaluations"),
                         [(f"walk_forward:{run_id}",)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM walk_forward_folds")[0][0], 3)
        self.assertGreater(self.query("SELECT COUNT(*) FROM walk_forward_assignments")[0][0], 300)
        models = {row[0] for row in self.query("SELECT DISTINCT model_name FROM walk_forward_predictions")}
        self.assertIn("ridge_a1", models)
        self.assertIn("zero", models)

    def test_fold_predictions_never_become_live_predictions(self):
        run(train, self.db, "--apply", *SMALL)
        self.assertEqual(self.query("SELECT COUNT(*) FROM predictions")[0][0], 0)

    def test_a_dry_run_writes_nothing(self):
        code, out = run(train, self.db, *SMALL)
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        self.assertEqual(self.query("SELECT COUNT(*) FROM trained_models")[0][0], 0)
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name LIKE 'walk_forward%'"), [])

    def test_the_gates_are_persisted_as_comparisons_on_the_same_rows(self):
        run(train, self.db, "--apply", *SMALL)
        rows = self.query("SELECT baseline_name, metric_name, baseline_score, model_score "
                          "FROM model_baseline_comparisons ORDER BY 1, 2")
        names = {(name, metric) for name, metric, _, _ in rows}
        for baseline in ("wf:zero", "wf:train_mean", "wf:train_median"):
            self.assertIn((baseline, "mae"), names)
            self.assertIn((baseline, "mae_improvement_lower_bound"), names)
        self.assertIn(("wf:fold_majority", "share_of_folds_beating_every_baseline"), names)
        self.assertIn(("wf:min_valid_folds", "valid_folds"), names)
        self.assertFalse(any("majority_class" in name for name, _ in names))     # a regression task
        counts = {row[0] for row in self.query(
            "SELECT COUNT(*) FROM walk_forward_predictions GROUP BY fold, model_name")}
        per_fold = self.query("SELECT fold, COUNT(DISTINCT model_name), COUNT(*) "
                              "FROM walk_forward_predictions GROUP BY fold")
        for fold, models, total in per_fold:
            self.assertEqual(total % models, 0)                                  # identical row counts
        self.assertTrue(counts)

    def test_noise_features_do_not_produce_a_qualified_model(self):
        run(train, self.db, "--apply", *SMALL)
        beats, small = self.query("SELECT beats_all_baselines, small_sample FROM model_evaluations")[0]
        self.assertIn(beats, (0, None))
        summary = json.loads(self.query("SELECT summary_json FROM walk_forward_runs")[0][0])
        self.assertEqual(summary["walk_forward_version"], "walk-forward-v1")
        self.assertEqual(summary["evaluation_contract"], "eval-contract-v1")
        self.assertIn("ridge_a1", summary["verdicts"])

    def test_the_same_data_is_the_same_run(self):
        run(train, self.db, "--apply", *SMALL)
        first = self.query("SELECT run_id, dataset_digest FROM walk_forward_runs")
        predictions = self.query("SELECT * FROM walk_forward_predictions ORDER BY 1, 2, 3, 4")
        run(train, self.db, "--apply", *SMALL)
        self.assertEqual(self.query("SELECT run_id, dataset_digest FROM walk_forward_runs"), first)
        self.assertEqual(self.query("SELECT * FROM walk_forward_predictions ORDER BY 1, 2, 3, 4"),
                         predictions)

    def test_every_assignment_carries_a_role_and_excluded_rows_a_reason(self):
        run(train, self.db, "--apply", *SMALL)
        self.assertEqual(self.query("SELECT COUNT(*) FROM walk_forward_assignments "
                                    "WHERE role = 'excluded' AND reason = ''")[0][0], 0)
        reasons = {row[0] for row in self.query("SELECT DISTINCT reason FROM walk_forward_assignments "
                                                "WHERE role = 'excluded'")}
        self.assertIn("label_unresolved", reasons)                               # (it pre-empts the embargo here)
        leaks = self.query("""
            SELECT COUNT(*) FROM walk_forward_assignments a
            JOIN walk_forward_folds f ON f.run_id = a.run_id AND f.fold = a.fold
            JOIN research_labels l ON l.observation_id = a.observation_id
            WHERE a.role = 'train' AND l.measured_at >= f.test_start""")[0][0]
        self.assertEqual(leaks, 0)                                               # no label ends in a test period


class TestInsufficientDataIsNeverAQualifiedModel(LegacyCase):
    rows = 60

    def test_no_valid_fold_persists_an_unjudged_model_and_the_negative_run(self):
        code, out = run(train, self.db, "--apply", *SMALL)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.query("SELECT folds_valid FROM walk_forward_runs"), [(0,)])
        beats, notes = self.query("SELECT beats_all_baselines, notes_json FROM model_evaluations")[0]
        self.assertIsNone(beats)                                                 # not judged, not "lost"
        self.assertIn("NO out-of-sample evidence", notes)
        skipped = self.query("SELECT status, reason FROM walk_forward_folds")
        self.assertTrue(skipped and all(status == "skipped" and reason for status, reason in skipped))
        self.assertEqual(self.query("SELECT COUNT(*) FROM walk_forward_predictions")[0][0], 0)


class TestAModelNeverPredictsItsOwnTrainingRows(LegacyCase):
    def test_scoring_skips_every_observation_inside_the_training_window(self):
        run(train, self.db, "--apply", *SMALL)
        conn = sqlite3.connect(self.db)
        try:
            predictions, report = inference.score(conn, max_age_days=None,
                                                  policy=SelectionPolicy.EXPERIMENTAL)
        finally:
            conn.close()
        self.assertEqual(predictions, [])
        self.assertEqual(report.skipped_in_sample, 300)
        self.assertEqual(report.candidates, 0)

    def test_an_observation_after_the_training_window_is_scored(self):
        run(train, self.db, "--apply", *SMALL)
        conn = sqlite3.connect(self.db)
        later = START + timedelta(days=400)
        conn.execute("INSERT INTO research_observations (observation_id, event_id, instrument_id, "
                     "observation_created_at, information_cutoff, event_cluster_id, quality_level, "
                     "dataset_version) VALUES ('obs-new','ce-new','inst-1',?,?,'inst-1','high','v1')",
                     (later.isoformat(), later.isoformat()))
        for name in ("market.return_5d", "volatility.realized_20d", "event.count_7d"):
            conn.execute("INSERT INTO research_features (observation_id, qualified_name, namespace, "
                         "value_json, as_of, source) VALUES ('obs-new',?,'market','0.5',?,'phase8_feature_engine')",
                         (name, later.isoformat()))
        conn.commit()
        try:
            predictions, report = inference.score(conn, max_age_days=None,
                                                  policy=SelectionPolicy.EXPERIMENTAL)
        finally:
            conn.close()
        self.assertEqual([p.observation_id for p in predictions], ["obs-new"])
        self.assertEqual(report.skipped_in_sample, 300)


class TestLegacyDataset(LegacyCase):
    def test_a_legacy_label_resolves_a_day_after_its_end_stamp(self):
        conn = sqlite3.connect(self.db)
        try:
            names, rows, report = training_dataset.load_rows(conn, "d5.abnormal_return")
        finally:
            conn.close()
        self.assertEqual(names, ["event.count_7d", "market.return_5d", "volatility.realized_20d"])
        self.assertEqual(rows[0].resolved_at, rows[0].cutoff + timedelta(days=6))    # 5 + 1
        self.assertEqual(report["feature_policy"], "all-numeric-v1")
        self.assertEqual(report["feature_exclusions"], {})                       # the legacy path filters nothing

    def test_observations_sharing_an_article_share_a_group(self):
        conn = sqlite3.connect(self.db)
        conn.executescript("""
            CREATE TABLE canonical_event_reports (canonical_event_id TEXT, report_id TEXT);
            CREATE TABLE event_evidence (event_id TEXT, article_id TEXT);
            INSERT INTO canonical_event_reports VALUES ('ce-1','r-1'), ('ce-2','r-2'), ('ce-3','r-3');
            INSERT INTO event_evidence VALUES ('r-1','article-A'), ('r-2','article-A'), ('r-3','article-B');
        """)
        try:
            groups = training_dataset.information_groups(conn, ["ce-1", "ce-2", "ce-3"])
        finally:
            conn.close()
        self.assertTrue(groups["ce-1"] & groups["ce-2"])
        self.assertFalse(groups["ce-1"] & groups["ce-3"])


class PitCase(unittest.TestCase):
    """A database with prices, observations, features of every provenance, and built pit labels."""

    @classmethod
    def setUpClass(cls):
        """Built once; every test works on its own copy."""
        cls.template_dir = tempfile.TemporaryDirectory()
        cls.template = os.path.join(cls.template_dir.name, "template.db")
        cls.build(cls.template)

    @classmethod
    def tearDownClass(cls):
        cls.template_dir.cleanup()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "pit.db")
        shutil.copyfile(self.template, self.db)

    @classmethod
    def build(cls, path):
        self = cls
        self.db = path
        days = fx.sessions(date(2026, 1, 5), 62)
        generator = random.Random(11)
        conn = fx.new_db(self.db)
        initialize_model_schema(conn)
        fx.add_bars(conn, fx.BENCHMARK, days, close=lambda i, d: 400.0 * (1 + 0.0005 * i))
        self.instruments = [f"us_and_intl-t{k:02d}" for k in range(12)]
        for instrument in self.instruments:
            level, closes = 100.0, []
            for _ in days:
                level *= 1 + generator.gauss(0, 0.01)
                closes.append(level)
            fx.add_bars(conn, instrument, days, close=closes)
        number = 0
        for index in range(30, 56):
            for instrument in self.instruments:
                number += 1
                observation_id = f"obs-{number:04d}"
                cutoff = fx.at(days[index], 8, 0) + timedelta(minutes=number % 7)
                fx.add_observation(conn, observation_id, cutoff, instrument_id=instrument)
                for name, source, calculation in (
                        ("market.return_5d", "phase8_feature_engine", "ret [inputs: pit-availability-v1, prior-events-v1]"),
                        ("technical.rsi_14", "phase8_feature_engine", "rsi [inputs: pit-availability-v1, prior-events-v1]"),
                        ("market.return_1d", "phase8_feature_engine", "ret"),            # computed before the rule
                        ("volatility.pre_volatility", "phase6_event_study", ""),         # legacy phase 6
                        ("event.confidence", "phase8_feature_engine",
                         "x [inputs: pit-availability-v1, prior-events-v1]")):           # final fused state
                    conn.execute("INSERT INTO research_features (observation_id, qualified_name, namespace, "
                                 "value_json, as_of, source, calculation) VALUES (?,?,?,?,?,?,?)",
                                 (observation_id, name, name.split(".")[0], json.dumps(generator.gauss(0, 1)),
                                  cutoff.isoformat(), source, calculation))
        conn.commit()
        conn.close()
        code, out = run(pit_stage, self.db, "--apply")
        assert code == 0, out

    def tearDown(self):
        self.dir.cleanup()

    def query(self, sql, *params):
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()


class TestPointInTimeTraining(PitCase):
    FLAGS = ("--label", "d1.abnormal_return", "--label-version", "pit-session-v1", *SMALL)

    def test_the_point_in_time_dataset_admits_only_provably_known_features(self):
        conn = sqlite3.connect(self.db)
        try:
            names, rows, report = training_dataset.load_rows(conn, "d1.abnormal_return", "pit-session-v1")
        finally:
            conn.close()
        self.assertEqual(names, ["liquidity.baseline_mean_volume_pit", "liquidity.baseline_std_volume_pit",
                                 "market.return_5d", "technical.rsi_14", "volatility.pre_volatility_pit"])
        self.assertEqual(report["feature_policy"], "pit-features-v1")
        self.assertEqual(report["feature_exclusions"], {
            training_dataset.REASON_UNTAGGED: 312, training_dataset.REASON_PHASE6: 312,
            training_dataset.REASON_FINAL_STATE: 312})
        self.assertEqual(len(rows), 312)
        for row in rows[:20]:
            self.assertGreater(row.resolved_at, row.cutoff)
            self.assertIsNotNone(row.day_cluster)

    def test_training_on_point_in_time_labels_records_the_definition(self):
        code, out = run(train, self.db, "--apply", *self.FLAGS)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.query("SELECT label_name, label_version, feature_set_id FROM trained_models"),
                         [("d1.abnormal_return", "pit-session-v1", "pit_numeric_v1")])
        run_row = self.query("SELECT label_version, feature_policy, folds_valid, versions_json "
                             "FROM walk_forward_runs")[0]
        self.assertEqual(run_row[:3], ("pit-session-v1", "pit-features-v1", 3))
        self.assertEqual(json.loads(run_row[3])["availability_rule"], "pit-availability-v1")
        names = json.loads(self.query("SELECT feature_names_json FROM trained_models")[0][0])
        self.assertIn("volatility.pre_volatility_pit", names)
        self.assertNotIn("volatility.pre_volatility", names)
        self.assertNotIn("event.confidence", names)
        self.assertNotIn("market.return_1d", names)

    def test_no_training_label_is_known_later_than_its_folds_test_boundary(self):
        run(train, self.db, "--apply", *self.FLAGS)
        leaks = self.query("""
            SELECT COUNT(*) FROM walk_forward_assignments a
            JOIN walk_forward_folds f ON f.run_id = a.run_id AND f.fold = a.fold
            JOIN pit_event_labels l ON l.observation_id = a.observation_id AND l.window_name = 'd1'
            WHERE a.role = 'train' AND l.resolved_at >= f.test_start""")[0][0]
        self.assertEqual(leaks, 0)
        self.assertGreater(self.query("SELECT COUNT(*) FROM walk_forward_assignments "
                                      "WHERE reason = 'label_unresolved'")[0][0], 0)

    def test_legacy_labels_are_neither_needed_nor_touched(self):
        self.assertEqual(self.query("SELECT COUNT(*) FROM research_labels")[0][0], 0)
        code, _ = run(train, self.db, "--apply", *self.FLAGS)
        self.assertEqual(code, 0)
        self.assertEqual(self.query("SELECT COUNT(*) FROM research_labels")[0][0], 0)

    def test_the_default_label_version_stays_legacy(self):
        code, out = run(train, self.db, "--label", "d1.abnormal_return", *SMALL)
        self.assertEqual(code, 2)                                                # no legacy labels here
        self.assertIn("versiune: v1", out)

    def test_point_in_time_labels_are_not_offered_to_the_single_split(self):
        code, out = run(train, self.db, "--validation", "single", "--label-version", "pit-session-v1")
        self.assertEqual(code, 1)
        self.assertIn("walk-forward", out)

    def test_a_point_in_time_model_is_served_the_features_it_was_trained_on(self):
        run(train, self.db, "--apply", *self.FLAGS)
        conn = sqlite3.connect(self.db)
        try:
            model, _ = inference.load_model(conn, label_name="d1.abnormal_return",
                                            policy=SelectionPolicy.EXPERIMENTAL)
            observation = self.query("SELECT observation_id, information_cutoff FROM research_observations "
                                     "ORDER BY information_cutoff DESC LIMIT 1")[0]
            report = inference.ScoringReport()
            X, ids, _ = inference.build_matrix(
                conn, model, [(observation[0], datetime.fromisoformat(observation[1]))], report)
        finally:
            conn.close()
        self.assertEqual(model.specification.label_version, "pit-session-v1")
        self.assertEqual(ids, [observation[0]])
        row = dict(zip(model.feature_names, X[0]))
        self.assertIsNotNone(row["volatility.pre_volatility_pit"])              # from pit_event_baselines
        self.assertIsNotNone(row["market.return_5d"])
        self.assertTrue(all(value is not None for value in X[0]))


if __name__ == "__main__":
    unittest.main()
