"""
tests/safety/test_m06_feature_policy.py
-----------------------------------------
M06 (A, owner decision O-M05-10c): `feature-policy-v2`. The predictors of the
protected D20 study (`PROTECTED_PREDICTORS`) are never an input of a model
trained by scripts/train_models.py -- walk-forward folds, the final model and
the single-split path -- the policy is recorded on every new model, and a
legacy model whose stored feature list contains one is refused by
scripts/predict.py and by the trading loop's model gate.

Synthetic disposable databases only. The protected predictor appears here
only as a NAME on synthetic random values; no real data is read.
"""
import ast
import io
import json
import os
import random
import sqlite3
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.predict as predict  # noqa: E402
import scripts.train_models as train  # noqa: E402
from src.features.library import build_default_registry  # noqa: E402
from src.modeling import dataset as training_dataset  # noqa: E402
from src.modeling import inference  # noqa: E402
from src.modeling import selection  # noqa: E402
from src.modeling import walk_forward as wf  # noqa: E402
from src.modeling.selection import SelectionPolicy  # noqa: E402
from src.safety import protected_content  # noqa: E402
from tests.scripts.test_train_models import seed  # noqa: E402

PREDICTOR = "market.return_60d"
SMALL = ["--folds", "3", "--min-train", "40", "--min-test", "20", "--bootstrap", "50"]


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def run(module, db, *flags):
    argv, sys.argv = sys.argv, ["x", "--db", db, *flags]
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            code = module.main()
    finally:
        sys.argv = argv
    return code, out.getvalue()


def add_protected_predictor(db):
    """A synthetic, strongly predictive `market.return_60d` on every observation."""
    conn = sqlite3.connect(db)
    rnd = random.Random(7)
    rows = conn.execute("SELECT o.observation_id, o.information_cutoff, l.value_json FROM research_observations o "
                        "JOIN research_labels l ON l.observation_id = o.observation_id").fetchall()
    for oid, cutoff, label in rows:
        value = float(json.loads(label)) * 3.0 + rnd.gauss(0, 0.01)
        conn.execute("INSERT INTO research_features (observation_id,qualified_name,namespace,value_json,as_of,source) "
                     "VALUES (?,?,?,?,?,'phase8_feature_engine')", (oid, PREDICTOR, "market", json.dumps(value), cutoff))
    conn.commit()
    conn.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "m06.db")
        seed(self.db, n=300)
        add_protected_predictor(self.db)

    def tearDown(self):
        self.dir.cleanup()

    def query(self, sql, *params):
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()


class TestPolicyConstants(unittest.TestCase):
    def test_one_definition_of_the_protected_predictors(self):
        self.assertEqual(protected_content.PROTECTED_PREDICTORS, (PREDICTOR,))
        self.assertIs(training_dataset.PROTECTED_PREDICTORS, protected_content.PROTECTED_PREDICTORS)
        self.assertIs(protected_content.EXCLUDED_FEATURES, protected_content.PROTECTED_PREDICTORS)
        self.assertIs(selection.PROTECTED_PREDICTORS, protected_content.PROTECTED_PREDICTORS)
        self.assertEqual(training_dataset.TRAINING_FEATURE_POLICY, "feature-policy-v2")
        self.assertIn("feature-policy-v2", training_dataset.TRAINING_POLICY_NOTE)
        self.assertIn(PREDICTOR, training_dataset.TRAINING_POLICY_NOTE)


class TestDatasetLayer(Case):
    def test_load_rows_with_the_policy_never_returns_the_predictor_legacy_label_path(self):
        conn = sqlite3.connect(self.db)
        try:
            names, rows, report = training_dataset.load_rows(conn, "d5.abnormal_return",
                                                             exclude_protected_predictors=True)
        finally:
            conn.close()
        self.assertNotIn(PREDICTOR, names)
        self.assertEqual(len(rows[0].features), len(names))
        self.assertEqual(report["training_feature_policy"], "feature-policy-v2")
        self.assertEqual(report["protected_predictors_excluded"], [PREDICTOR])
        self.assertEqual(report["feature_policy"], "all-numeric-v1")   # the label policy is unchanged

    def test_load_rows_with_the_policy_never_returns_the_predictor_pit_label_path(self):
        from src.marketdata.candle_availability import AVAILABILITY_RULE_VERSION
        conn = sqlite3.connect(self.db)
        try:
            # tag every synthetic feature row as computed under the availability rule, so the
            # point-in-time policy admits them and only feature-policy-v2 can remove the predictor
            conn.execute("UPDATE research_features SET calculation = ?", (AVAILABILITY_RULE_VERSION,))
            names, _rows, report = training_dataset.load_rows(
                conn, "d5.abnormal_return", training_dataset.PIT_LABEL_VERSION, exclude_protected_predictors=True)
            plain, _r, _p = training_dataset.load_rows(conn, "d5.abnormal_return", training_dataset.PIT_LABEL_VERSION)
        finally:
            conn.close()
        self.assertIn("market.return_5d", names)
        self.assertNotIn(PREDICTOR, names)
        self.assertIn(PREDICTOR, plain)                      # the research path keeps its recipe
        self.assertEqual(report["feature_policy"], "pit-features-v1")
        self.assertEqual(report["training_feature_policy"], "feature-policy-v2")

    def test_the_predictor_values_are_excluded_in_the_sql(self):
        seen = []
        real = sqlite3.connect(self.db)
        conn = mock.MagicMock(wraps=real)
        conn.execute.side_effect = lambda sql, *a: (seen.append((sql, a)), real.execute(sql, *a))[1]
        try:
            training_dataset.load_rows(conn, "d5.abnormal_return", exclude_protected_predictors=True)
        finally:
            real.close()
        feature_reads = [(s, a) for s, a in seen if "FROM research_features" in s]
        self.assertTrue(feature_reads)
        for sql, args in feature_reads:
            self.assertIn("NOT IN", sql)
            self.assertIn(PREDICTOR, args[0])

    def test_single_split_dataset_never_contains_the_predictor(self):
        conn = sqlite3.connect(self.db)
        try:
            names = train.load_dataset(conn, "d5.abnormal_return", exclude_protected_predictors=True)[0]
        finally:
            conn.close()
        self.assertNotIn(PREDICTOR, names)
        self.assertIn("market.return_5d", names)

    def test_frozen_research_callers_keep_their_recipe_by_default(self):
        """Review F2: research_f6b/f6c/f6d, research_model_quality, research_multi_horizon and
        run_pit_baseline call the builders without the flag; their inputs are unchanged."""
        conn = sqlite3.connect(self.db)
        try:
            names, _rows, report = training_dataset.load_rows(conn, "d5.abnormal_return")
            legacy = train.load_dataset(conn, "d5.abnormal_return")[0]
        finally:
            conn.close()
        self.assertIn(PREDICTOR, names)
        self.assertIn(PREDICTOR, legacy)
        self.assertNotIn("training_feature_policy", report)
        self.assertNotIn("protected_predictors_excluded", report)

    def test_train_models_main_always_passes_the_flag(self):
        source = _read("scripts", "train_models.py")
        self.assertEqual(source.count("exclude_protected_predictors=True"), 2)   # walk-forward and single split


class TestTrainedModels(Case):
    def test_walk_forward_folds_and_final_model_never_see_the_predictor(self):
        calls = {}
        real_run, real_final = wf.run, wf.fit_final

        def spy_run(rows, feature_names, *a, **k):
            calls["run"] = list(feature_names)
            return real_run(rows, feature_names, *a, **k)

        def spy_final(rows, feature_names, *a, **k):
            calls["final"] = list(feature_names)
            return real_final(rows, feature_names, *a, **k)

        with mock.patch.object(wf, "run", spy_run), mock.patch.object(wf, "fit_final", spy_final):
            code, out = run(train, self.db, "--apply", *SMALL)
        self.assertEqual(code, 0, out)
        self.assertNotIn(PREDICTOR, calls["run"])
        self.assertNotIn(PREDICTOR, calls["final"])
        (features_json, notes_json), = self.query("SELECT feature_names_json, training_notes_json FROM trained_models")
        self.assertNotIn(PREDICTOR, json.loads(features_json))
        self.assertIn(training_dataset.TRAINING_POLICY_NOTE, json.loads(notes_json))
        (versions, report), = self.query("SELECT versions_json, dataset_report_json FROM walk_forward_runs")
        self.assertEqual(json.loads(versions)["training_feature_policy"], "feature-policy-v2")
        self.assertEqual(json.loads(report)["protected_predictors_excluded"], [PREDICTOR])
        for (assignment_features,) in self.query("SELECT summary_json FROM walk_forward_runs"):
            self.assertNotIn(PREDICTOR, assignment_features)
        self.assertIn("feature-policy-v2", out)

    def test_single_split_model_never_contains_the_predictor(self):
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        (features_json, notes_json), = self.query("SELECT feature_names_json, training_notes_json FROM trained_models")
        self.assertNotIn(PREDICTOR, json.loads(features_json))
        self.assertIn(training_dataset.TRAINING_POLICY_NOTE, json.loads(notes_json))

    def test_existing_model_rows_are_never_modified(self):
        code, out = run(train, self.db, "--apply", *SMALL)
        self.assertEqual(code, 0, out)
        (first_id,), = self.query("SELECT trained_model_id FROM trained_models")
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE trained_models SET feature_names_json = ? WHERE trained_model_id = ?",
                     (json.dumps(["market.return_5d", PREDICTOR]), first_id))
        conn.commit()
        conn.close()
        before = self.query("SELECT * FROM trained_models WHERE trained_model_id = ?", first_id)
        code, out = run(train, self.db, "--apply", *SMALL)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.query("SELECT * FROM trained_models WHERE trained_model_id = ?", first_id), before)


class TestLegacyModelIsRefused(Case):
    def legacy_model(self):
        """Train a model, then make it look like a pre-policy model (synthetic)."""
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        (model_id, features_json), = self.query("SELECT trained_model_id, feature_names_json FROM trained_models")
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE trained_models SET feature_names_json = ? WHERE trained_model_id = ?",
                     (json.dumps(json.loads(features_json) + [PREDICTOR]), model_id))
        conn.execute("DELETE FROM predictions")
        conn.commit()
        conn.close()
        return model_id

    def test_inference_raises_with_the_named_reason(self):
        model_id = self.legacy_model()
        conn = sqlite3.connect(self.db)
        try:
            with self.assertRaises(selection.ProtectedPredictorModel) as ctx:
                inference.score(conn, trained_model_id=model_id, policy=SelectionPolicy.EXPERIMENTAL,
                                max_age_days=None)
        finally:
            conn.close()
        self.assertIn(selection.REASON_PROTECTED_PREDICTOR_MODEL, str(ctx.exception))
        self.assertIsInstance(ctx.exception, selection.NoUsableModel)   # existing callers fail closed

    def test_predict_refuses_counts_and_writes_nothing(self):
        model_id = self.legacy_model()
        code, out = run(predict, self.db, "--apply", "--experimental", "--model", model_id, "--max-age-days", "0")
        self.assertEqual(code, 1, out)
        self.assertIn("REFUSED - PROTECTED PREDICTOR", out)
        self.assertIn("models refused (protected predictor): 1", out)
        self.assertIn(selection.REASON_PROTECTED_PREDICTOR_MODEL, out)
        self.assertEqual(self.query("SELECT COUNT(*) FROM predictions")[0][0], 0)

    def test_scoring_never_reads_the_predictor_values(self):
        """Review F6: build_matrix excludes the protected predictors in its SQL."""
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        seen = []
        real = sqlite3.connect(self.db)
        conn = mock.MagicMock(wraps=real)
        conn.execute.side_effect = lambda sql, *a: (seen.append((sql, a)), real.execute(sql, *a))[1]
        try:
            inference.score(conn, policy=SelectionPolicy.EXPERIMENTAL, max_age_days=None, rescore=True)
        finally:
            real.close()
        reads = [(s, a) for s, a in seen if "FROM research_features" in s]
        self.assertTrue(reads)
        for sql, args in reads:
            self.assertIn("NOT IN", sql)
            self.assertIn(PREDICTOR, args[0])

    def test_a_policy_v2_model_still_scores(self):
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        conn = sqlite3.connect(self.db)
        conn.execute("DELETE FROM predictions")
        conn.commit()
        conn.close()
        code, out = run(predict, self.db, "--experimental", "--max-age-days", "0", "--rescore")
        self.assertNotIn("PROTECTED PREDICTOR", out)
        self.assertEqual(code, 0, out)

    def _governance(self):
        from src.trading.loop import TradingLoop
        holder = types.SimpleNamespace(conn=sqlite3.connect(self.db))
        try:
            return TradingLoop._model_governance(holder) + (holder.protected_predictor_refusals,)
        finally:
            holder.conn.close()

    def test_the_loop_model_check_never_deploys_it_and_names_the_reason(self):
        # Scope (M06 review F1): `deployable` is False and the reason is named. The eligibility
        # gate (unchanged by M06) still treats a non-deployable model as EXPERIMENTAL, so in a
        # session that allows experimental models its signals stay eligible -- DEFERRED, O-M06-12.
        legacy = self.legacy_model()
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE trained_models SET status = 'active'")
        conn.commit()
        conn.close()
        deployable, statuses, detail, refusals = self._governance()
        self.assertEqual(detail, "")
        self.assertFalse(deployable[legacy])
        self.assertEqual(statuses[legacy], "active")                   # status untouched
        others = [m for m in deployable if m != legacy]
        self.assertEqual(len(others), 1)
        self.assertTrue(deployable[others[0]])
        self.assertEqual(refusals, {legacy: selection.REASON_PROTECTED_PREDICTOR_MODEL})

    def test_an_unreadable_feature_list_fails_closed(self):
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE trained_models SET feature_names_json = '{not json'")
        conn.commit()
        try:
            refused = selection.protected_predictor_models(conn)
        finally:
            conn.close()
        self.assertEqual(list(refused.values()), [["<unreadable feature list>"]])


class TestStageSevenStillComputesTheFeature(unittest.TestCase):
    def test_the_feature_library_still_defines_it(self):
        definition = build_default_registry().get(PREDICTOR)
        self.assertIsNotNone(definition)
        self.assertEqual(definition.lookback_periods, 60)

    def test_the_feature_code_is_not_filtered(self):
        source = _read("src", "features", "library.py")
        self.assertIn("for periods in (1, 5, 20, 60):", source)
        self.assertNotIn("PROTECTED_PREDICTORS", source)
        self.assertNotIn("PROTECTED_PREDICTORS", _read("scripts", "compute_features.py"))


class TestNoExecutionPathChanged(unittest.TestCase):
    def test_the_loop_change_calls_no_broker_order_or_risk_code(self):
        tree = ast.parse(_read("src", "trading", "loop.py"))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_model_governance")
        calls = {ast.unparse(n.func) for n in ast.walk(method) if isinstance(n, ast.Call)}
        self.assertIn("protected_predictor_models", calls)
        import re
        forbidden = re.compile(r"submit|order|broker|ibkr|transport|risk|gate\.|stack|place|route|size", re.I)
        self.assertEqual(sorted(c for c in calls if forbidden.search(c)), [])


if __name__ == "__main__":
    unittest.main()
