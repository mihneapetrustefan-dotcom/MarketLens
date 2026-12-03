"""
tests/safety/test_m07_model_identity_fp2.py
---------------------------------------------
M07 (4B, owner decision O-M06-13; supersedes D3 for MODEL identities only):
models trained under `feature-policy-v2` get their own identity -- the model
identity version and the feature-set version carry the suffix "-fp2" -- so
their fingerprint and `qualified_id` differ from every pre-policy model.
Pre-policy models keep their identities and are never rewritten; selection by
label, promotion with incumbent retirement, the monitoring report and the
version-comparison report treat the two as distinct and keep working.

Synthetic disposable databases only; no real data is read.
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.model_monitoring_report as monitoring  # noqa: E402
import scripts.train_models as train  # noqa: E402
import scripts.version_comparison_report as version_report  # noqa: E402
from src.data_access.model_promotion_schema import initialize_model_promotion_schema  # noqa: E402
from src.data_access.model_schema import initialize_model_schema  # noqa: E402
from src.domain.model_models import ModelEvaluation, ModelFamily, ModelSpecification, PredictionTask  # noqa: E402
from src.modeling import dataset as training_dataset  # noqa: E402
from src.modeling.promotion import promote  # noqa: E402
from src.modeling.selection import SelectionPolicy, candidates, select  # noqa: E402
from tests.safety.test_m06_feature_policy import run  # noqa: E402
from tests.scripts.test_train_models import seed  # noqa: E402

SMALL = ["--folds", "3", "--min-train", "40", "--min-test", "20", "--bootstrap", "50"]
NOW = datetime(2026, 9, 5, 12, 0, tzinfo=timezone.utc)


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class TestConstants(unittest.TestCase):
    def test_the_suffix_and_the_helper(self):
        self.assertEqual(training_dataset.FEATURE_POLICY_IDENTITY_SUFFIX, "-fp2")
        self.assertEqual(training_dataset.policy_identity_version("v1"), "v1-fp2")
        self.assertEqual(training_dataset.policy_identity_version("pit-v1"), "pit-v1-fp2")
        self.assertEqual(training_dataset.policy_identity_version("v1-fp2"), "v1-fp2")      # idempotent
        with self.assertRaises(ValueError):
            training_dataset.policy_identity_version("")

    def test_the_pre_policy_map_is_frozen(self):
        self.assertEqual(train.MODEL_IDENTITY_VERSION, {"v1": "v1", "pit-session-v1": "pit-v1"})
        self.assertEqual(train.POLICY_MODEL_IDENTITY_VERSION, {"v1": "v1-fp2", "pit-session-v1": "pit-v1-fp2"})
        self.assertEqual(train.POLICY_FEATURE_SET_VERSION, "v1-fp2")


class TestSpecifications(unittest.TestCase):
    def test_every_scheduled_specification_is_fp2(self):
        for family in ("ridge", "logistic"):
            for label_version, expected in (("v1", "v1-fp2"), ("pit-session-v1", "pit-v1-fp2")):
                _wf, spec = train.specification_for(family, "d5.abnormal_return", label_version)
                self.assertEqual(spec.version, expected)
                self.assertEqual(spec.feature_set_version, "v1-fp2")
                self.assertTrue(spec.qualified_id.endswith(":" + expected))

    def test_qualified_id_and_fingerprint_differ_from_the_pre_policy_identity(self):
        for label_version, old_version in (("v1", "v1"), ("pit-session-v1", "pit-v1")):
            _wf, new = train.specification_for("ridge", "d5.abnormal_return", label_version)
            old = ModelSpecification(
                model_id=new.model_id, name=new.name, task=new.task, family=new.family, version=old_version,
                label_name=new.label_name, label_version=new.label_version, feature_set_id=new.feature_set_id,
                feature_set_version="v1", dataset_version=new.dataset_version,
                hyperparameters=dict(new.hyperparameters))
            self.assertNotEqual(new.qualified_id, old.qualified_id)
            self.assertNotEqual(new.fingerprint(), old.fingerprint())
            self.assertEqual(old.qualified_id, f"{new.model_id}:{old_version}")      # the old identity, unchanged

    def test_the_single_split_path_uses_the_same_identity(self):
        import re
        source = _read("scripts", "train_models.py")
        # no pre-policy literal left in a new spec (dataset_version="v1" is not an identity and is unchanged)
        self.assertIsNone(re.search(r'\bversion="v1"', source))
        self.assertIsNone(re.search(r'\bfeature_set_version="v1"', source))
        self.assertEqual(source.count("POLICY_MODEL_IDENTITY_VERSION[training_dataset.LEGACY_LABEL_VERSION]"), 2)


class TrainedCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "m07.db")
        seed(self.db, n=300)

    def tearDown(self):
        self.dir.cleanup()

    def query(self, sql, *params):
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def make_pre_policy(self):
        """Train once, then give the row the pre-policy identity (synthetic stand-in for a stored legacy model)."""
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        (model_id,), = self.query("SELECT trained_model_id FROM trained_models")
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE trained_models SET model_version = 'v1', feature_set_version = 'v1', "
                     "model_qualified_id = 'ridge_abnormal_return:v1', trained_at = ? WHERE trained_model_id = ?",
                     ((NOW - timedelta(days=30)).isoformat(), model_id))
        conn.execute("UPDATE predictions SET model_qualified_id = 'ridge_abnormal_return:v1', "
                     "feature_set_version = 'v1' WHERE trained_model_id = ?", (model_id,))
        conn.commit()
        conn.close()
        return model_id


class TestTrainedModelsCarryTheNewIdentity(TrainedCase):
    def test_walk_forward_model_and_provenance(self):
        code, out = run(train, self.db, "--apply", *SMALL)
        self.assertEqual(code, 0, out)
        (version, fs_version, qualified), = self.query(
            "SELECT model_version, feature_set_version, model_qualified_id FROM trained_models")
        self.assertEqual((version, fs_version, qualified), ("v1-fp2", "v1-fp2", "ridge_abnormal_return:v1-fp2"))
        (versions_json,), = self.query("SELECT versions_json FROM walk_forward_runs")
        versions = json.loads(versions_json)
        self.assertEqual(versions["model_identity_version"], "v1-fp2")
        self.assertEqual(versions["feature_set_version"], "v1-fp2")
        self.assertEqual(versions["training_feature_policy"], "feature-policy-v2")

    def test_single_split_model_and_its_predictions(self):
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        (version, fs_version, qualified), = self.query(
            "SELECT model_version, feature_set_version, model_qualified_id FROM trained_models")
        self.assertEqual((version, fs_version, qualified), ("v1-fp2", "v1-fp2", "ridge_abnormal_return:v1-fp2"))
        rows = self.query("SELECT DISTINCT feature_set_version, model_qualified_id FROM predictions")
        self.assertEqual(rows, [("v1-fp2", "ridge_abnormal_return:v1-fp2")])

    def test_an_old_model_is_never_rewritten(self):
        old = self.make_pre_policy()
        before = self.query("SELECT * FROM trained_models WHERE trained_model_id = ?", old)
        predictions_before = self.query("SELECT * FROM predictions WHERE trained_model_id = ? ORDER BY 1", old)
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        code, out = run(train, self.db, "--apply", *SMALL)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.query("SELECT * FROM trained_models WHERE trained_model_id = ?", old), before)
        self.assertEqual(self.query("SELECT * FROM predictions WHERE trained_model_id = ? ORDER BY 1", old),
                         predictions_before)
        identities = sorted(r[0] for r in self.query("SELECT DISTINCT model_qualified_id FROM trained_models"))
        self.assertEqual(identities, ["ridge_abnormal_return:v1", "ridge_abnormal_return:v1-fp2"])

    def test_selection_by_label_sees_both_as_distinct(self):
        old = self.make_pre_policy()
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        conn = sqlite3.connect(self.db)
        try:
            pool = candidates(conn, "d5.abnormal_return", "v1")
            self.assertEqual(len(pool), 2)
            self.assertEqual(len({c.model_qualified_id for c in pool}), 2)
            self.assertEqual(pool[-1].trained_model_id, old)                       # newest first
            self.assertTrue(select(conn, "d5.abnormal_return", SelectionPolicy.EXPERIMENTAL,
                                   label_version="v1").model_qualified_id.endswith(":v1-fp2"))
        finally:
            conn.close()

    def test_the_monitoring_report_lists_both(self):
        self.make_pre_policy()
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        out_dir = os.path.join(self.dir.name, "mon")
        code, text = run(monitoring, self.db, "--out", out_dir)
        self.assertEqual(code, 0, text)
        report = json.load(open(os.path.join(out_dir, next(f for f in os.listdir(out_dir) if f.endswith(".json"))),
                                encoding="utf-8"))
        qualified = sorted(m["qualified_id"] for m in report["models"])
        self.assertEqual(qualified, ["ridge_abnormal_return:v1", "ridge_abnormal_return:v1-fp2"])

    def test_the_version_comparison_report_separates_them(self):
        self.make_pre_policy()
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        out_dir = os.path.join(self.dir.name, "vc")
        code, text = run(version_report, self.db, "--out", out_dir)
        self.assertEqual(code, 0, text)
        report = json.load(open(os.path.join(out_dir, next(f for f in os.listdir(out_dir) if f.endswith(".json"))),
                                encoding="utf-8"))
        identity = report["sections"]["model_identity"]
        self.assertEqual(identity["status"], "ok")
        by = {(r["model_version"], r["feature_set_version"]): (r["models"], r["feature_policy"])
              for r in identity["by_identity"]}
        self.assertEqual(by, {("v1", "v1"): (1, "pre-policy"), ("v1-fp2", "v1-fp2"): (1, "feature-policy-v2")})


class TestPromotionAcrossTheTwo(unittest.TestCase):
    """Incumbent retirement is by label definition, so an fp2 model supersedes a pre-policy one."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_model_schema(self.conn)
        initialize_model_promotion_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def add(self, trained_model_id, version, status, trained_at):
        _wf, spec = train.specification_for("ridge", "d5.abnormal_return", "v1")
        qualified = f"{spec.model_id}:{version}"
        self.conn.execute("""
            INSERT INTO trained_models (
                trained_model_id, model_id, model_qualified_id, name, task, family, model_version, label_name,
                label_version, feature_set_id, feature_set_version, dataset_version, hyperparameters_json,
                parameters_json, feature_names_json, train_start, train_end, train_sample_size,
                train_cluster_count, status, training_notes_json, trained_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (trained_model_id, spec.model_id, qualified, spec.name, spec.task.value, spec.family.value, version,
             "d5.abnormal_return", "v1", spec.feature_set_id, version if version.endswith("-fp2") else "v1", "v1",
             "{}", "{}", '["f.a"]', (NOW - timedelta(days=40)).isoformat(), (NOW - timedelta(days=8)).isoformat(),
             200, 60, status, "[]", trained_at.isoformat()))
        evaluation_id = "ev-" + trained_model_id
        self.conn.execute("""
            INSERT INTO model_evaluations (evaluation_id, trained_model_id, model_qualified_id, window_label,
                sample_size, cluster_count, effective_sample_size, small_sample, beats_all_baselines,
                abstention_rate, metrics_json, notes_json, evaluated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (evaluation_id, trained_model_id, qualified, "single_chronological_split", 120, 60, 60,
             int(60 < ModelEvaluation.MIN_EFFECTIVE_SAMPLE), 1, 0.0,
             '{"r_squared": 0.12, "directional_accuracy": 0.55}', "[]", (NOW - timedelta(days=1)).isoformat()))
        self.conn.execute("INSERT INTO model_baseline_comparisons (evaluation_id, baseline_name, metric_name, "
                          "baseline_score, model_score) VALUES (?,?,?,?,?)",
                          (evaluation_id, "baseline_historical_mean", "directional_accuracy", 0.50, 0.55))
        self.conn.commit()

    def test_promoting_an_fp2_model_retires_the_pre_policy_incumbent(self):
        self.add("tm-old", "v1", "active", NOW - timedelta(days=20))
        self.add("tm-new", "v1-fp2", "evaluated", NOW - timedelta(days=1))
        self.assertEqual(select(self.conn, "d5.abnormal_return", label_version="v1").trained_model_id, "tm-old")
        promote(self.conn, "tm-new", approved_by="a person", reason="M07 test")
        status = dict(self.conn.execute("SELECT trained_model_id, status FROM trained_models"))
        self.assertEqual(status, {"tm-old": "retired", "tm-new": "active"})
        chosen = select(self.conn, "d5.abnormal_return", label_version="v1")
        self.assertEqual(chosen.model_qualified_id, "ridge_abnormal_return:v1-fp2")
        qualified = dict(self.conn.execute("SELECT trained_model_id, model_qualified_id FROM trained_models"))
        self.assertEqual(qualified["tm-old"], "ridge_abnormal_return:v1")            # identity untouched


if __name__ == "__main__":
    unittest.main()
