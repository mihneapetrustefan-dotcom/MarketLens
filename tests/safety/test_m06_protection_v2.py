"""
tests/safety/test_m06_protection_v2.py
----------------------------------------
M06 (B, owner decision O-M05-11b): protection rule v2
(`protected-content-exclusion-v2`). On top of M05's synthetic fixture
(tests/safety/test_m05_protected_content.py) this adds rows that only v2
excludes -- anchor-v2 labels (by name and by `calculation`), a model trained on
an anchor-v2 label, experiments whose definition JSON names a protected label,
window, horizon or predictor (and one whose JSON is unreadable), and a window
use linked to such an experiment -- plus a model whose stored feature list
contains the protected predictor with rows derived from it, which only the
explicit `exclude_derived=True` removes (O-M05-10a: off for reporting).

v1 stays selectable and unchanged; the four M04/M05 reports use v2 and their
versions are bumped. Synthetic databases only; no real data, no network.
"""
import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.audit_duplicate_comparisons as adc  # noqa: E402
import scripts.data_health_report as dhr  # noqa: E402
import scripts.model_monitoring_report as mmr  # noqa: E402
import scripts.version_comparison_report as vcr  # noqa: E402
from src.impact import label_readiness  # noqa: E402
from src.safety import protected_content as pc  # noqa: E402
from tests.safety.test_m05_protected_content import _fill, build_fixture, sha  # noqa: E402

V1, V2 = pc.PROTECTED_CONTENT_VERSION_V1, pc.PROTECTED_CONTENT_VERSION_V2
#: Ids that only v2 excludes (must never appear in a v2 report).
V2_MARKERS = ("obs-gone-anchor5", "obs-gone-anchorcalc", "m5anchor", "p5anchor", "exp-json-label",
              "exp-json-predictor", "exp-json-window", "exp-json-horizon", "exp-json-anchor", "exp-json-invalid",
              "exp-json-array", "exp-json-calc", "exp-json-case", "2026-05-01..2026-06-01")
ORDINARY_EXPERIMENT = {"statement": "s", "mechanism": "m", "baseline_evaluator": "b", "candidate_evaluator": "c",
                       "baseline_params_json": "{}", "candidate_params_json": "{}", "metric": "directional_accuracy",
                       "created_at": "2026-01-01T00:00:00+00:00"}


def build_v2_fixture(path):
    from src.data_access.memory_schema import initialize_memory_schema
    build_fixture(path)
    conn = sqlite3.connect(path)
    initialize_memory_schema(conn)
    # anchor-v2 labels: by name, and by calculation under another name
    _fill(conn, "research_labels", {"observation_id": "obs-gone-anchor5", "name": "d5.abnormal_return.anchor-v2",
                                    "window_name": "d5", "value_json": "0.3", "label_version": "v2",
                                    "calculation": "anchor-v2"})
    _fill(conn, "research_labels", {"observation_id": "obs-gone-anchorcalc", "name": "d5.custom",
                                    "window_name": "d5", "value_json": "0.3", "calculation": "anchor-v2"})
    # models: one on an anchor-v2 label (v2 protected); one whose features hold the predictor (derived only)
    _fill(conn, "trained_models", {"trained_model_id": "m5anchor", "label_name": "d5.abnormal_return.anchor-v2",
                                   "label_version": "v2", "status": "trained"})
    _fill(conn, "trained_models", {"trained_model_id": "m5feat", "label_name": "d5.abnormal_return",
                                   "label_version": "v1", "status": "trained",
                                   "feature_names_json": json.dumps(["market.return_5d", "market.return_60d"])})
    conn.execute("UPDATE trained_models SET feature_names_json = ? WHERE trained_model_id = 'm5'",
                 (json.dumps(["market.return_5d"]),))
    _fill(conn, "predictions", {"prediction_id": "p5anchor", "trained_model_id": "m5anchor",
                                "observation_id": "obs-gone-p5anchor"})
    _fill(conn, "predictions", {"prediction_id": "p5feat", "trained_model_id": "m5feat",
                                "observation_id": "obs-gone-p5feat"})
    _fill(conn, "signals", {"signal_id": "s5feat", "signal_identity_hash": "hash-feat",
                            "expected_return_horizon_days": 5, "observation_id": "obs-1"})
    _fill(conn, "signal_contributions", {"signal_id": "s5feat", "prediction_id": "p5feat", "trained_model_id": "m5feat",
                                         "model_qualified_id": "q-m5feat"})
    _fill(conn, "outcome_measurements", {"subject_kind": "prediction", "subject_id": "p5feat", "horizon": "1d",
                                         "method_version": "v1", "status": "pending", "trained_model_id": "m5feat"})
    _fill(conn, "error_attributions", {"subject_kind": "prediction", "subject_id": "p5feat", "horizon": "1d",
                                       "method_version": "v1", "error_type": "unknown", "role": "primary",
                                       "trained_model_id": "m5feat"})
    _fill(conn, "trading_experiences", {"experience_id": "x5feat", "subject_kind": "prediction",
                                        "subject_id": "p5feat", "horizon": "1d", "trained_model_id": "m5feat"})
    _fill(conn, "trading_experiences", {"experience_id": "x5", "subject_kind": "prediction",
                                        "subject_id": "p5", "horizon": "1d", "trained_model_id": "m5"})
    # experiments whose definition JSON names protected content (two identical twins for the audit)
    for eid, column, document in (
            ("exp-json-label", "dataset_json", {"label": "d20.abnormal_return", "universe": "all"}),
            ("exp-json-label-twin", "dataset_json", {"label": "d20.abnormal_return", "universe": "all"}),
            ("exp-json-predictor", "candidate_params_json", {"features": ["market.return_5d", "market.return_60d"]}),
            ("exp-json-window", "protocol_json", {"split": {"window": "d20"}}),
            ("exp-json-horizon", "protocol_json", {"horizon_days": 60}),
            ("exp-json-anchor", "dataset_json", {"label_name": "d5.abnormal_return.anchor-v2"}),
            # review F5: array horizons, a bare method name, upper case
            ("exp-json-array", "protocol_json", {"horizons": [5, 20]}),
            ("exp-json-calc", "dataset_json", {"calculation": "anchor-v2"}),
            ("exp-json-case", "candidate_params_json", {"window": "D20", "features": ["MARKET.RETURN_60D"]}),
            ("exp-json-ordinary", "dataset_json", {"label": "d5.abnormal_return", "universe": "all",
                                                   "horizon_days": 5}),
            ("exp-ordinary-twin", "dataset_json", {})):
        values = dict(ORDINARY_EXPERIMENT, experiment_id=eid, name="study " + eid[4:8], dataset_json="{}")
        values[column] = json.dumps(document)
        _fill(conn, "experiments", values)
    _fill(conn, "experiments", dict(ORDINARY_EXPERIMENT, experiment_id="exp-json-invalid", name="broken",
                                    dataset_json="{not json"))
    _fill(conn, "autoresearch_window_usage", {"usage_id": "u3", "window_key": "2026-05-01..2026-06-01",
                                              "experiment_id": "exp-json-label", "used_at": "2026-05-02"})
    conn.commit()
    conn.close()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m06_protected_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.db = os.path.join(self.folder, "published_copy.db")
        build_v2_fixture(self.db)

    def ro(self):
        conn = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        conn.execute("PRAGMA query_only = ON")
        self.addCleanup(conn.close)
        return conn

    def keep(self, table, key, **options):
        conn = self.ro()
        predicate = pc.exclusion_predicate(table, pc.sqlite_columns_of(conn), **options)
        return sorted(r[0] for r in conn.execute(f"SELECT {key} FROM {table} WHERE {predicate}"))

    def assertNoV2(self, payload):
        text = json.dumps(payload, default=str)
        for marker in V2_MARKERS:
            self.assertNotIn(marker, text, f"v2-protected marker {marker!r} leaked into the report")


class TestConstants(unittest.TestCase):
    def test_versions_and_default(self):
        self.assertEqual(V1, "protected-content-exclusion-v1")
        self.assertEqual(V2, "protected-content-exclusion-v2")
        self.assertEqual(pc.PROTECTED_CONTENT_VERSION, V2)

    def test_anchor_labels_are_derived_from_label_readiness(self):
        self.assertEqual(label_readiness.METHOD_VERSION, "anchor-v2")
        self.assertEqual(pc.ANCHOR_LABEL_NAMES, ("d5.abnormal_return.anchor-v2", "d20.abnormal_return.anchor-v2"))
        self.assertEqual(pc.ANCHOR_LABEL_NAMES, tuple(f"{w}.abnormal_return.{label_readiness.METHOD_VERSION}"
                                                      for w in label_readiness.WINDOWS))
        self.assertIn(label_readiness.FEATURE, pc.PROTECTED_PREDICTORS)

    def test_invalid_options_are_refused(self):
        with self.assertRaises(ValueError):
            pc.exclusion_predicate("signals", lambda t: set(), version="protected-content-exclusion-v9")
        with self.assertRaises(ValueError):
            pc.exclusion_predicate("signals", lambda t: set(), version=V1, exclude_derived=True)


class TestV2Patterns(Fixture):
    def test_anchor_v2_labels_are_excluded(self):
        self.assertEqual(self.keep("research_labels", "observation_id"), ["obs-gone-d5"])
        self.assertEqual(self.keep("research_labels", "observation_id", version=V1),
                         ["obs-gone-anchor5", "obs-gone-anchorcalc", "obs-gone-d5"])

    def test_a_model_of_an_anchor_v2_label_and_its_rows_are_excluded(self):
        self.assertEqual(self.keep("trained_models", "trained_model_id"), ["m5", "m5feat"])
        self.assertEqual(self.keep("predictions", "prediction_id"), ["p5", "p5feat"])

    def test_experiments_naming_protected_content_in_their_json_are_excluded(self):
        self.assertEqual(self.keep("experiments", "experiment_id"),
                         ["exp-json-ordinary", "exp-ordinary", "exp-ordinary-twin"])
        self.assertEqual(self.keep("experiments", "experiment_id", version=V1),
                         ["exp-json-anchor", "exp-json-array", "exp-json-calc", "exp-json-case", "exp-json-horizon",
                          "exp-json-invalid", "exp-json-label", "exp-json-label-twin", "exp-json-ordinary",
                          "exp-json-predictor", "exp-json-window", "exp-ordinary", "exp-ordinary-twin"])

    def test_rows_linked_to_such_an_experiment_are_excluded(self):
        self.assertEqual(self.keep("autoresearch_window_usage", "usage_id"), ["u2"])
        self.assertEqual(self.keep("autoresearch_window_usage", "usage_id", version=V1), ["u2", "u3"])


class TestV1Unchanged(Fixture):
    def test_m05_expectations_hold_under_v1(self):
        # The M05 fixture rows keep exactly their M05 result when v1 is selected.
        self.assertEqual(self.keep("trained_models", "trained_model_id", version=V1), ["m5", "m5anchor", "m5feat"])
        self.assertEqual(self.keep("signals", "signal_id", version=V1), ["s5a", "s5b", "s5feat"])
        self.assertEqual(self.keep("outcome_measurements", "subject_id || '/' || horizon", version=V1),
                         ["p5/1d", "p5feat/1d"])
        self.assertEqual(self.keep("model_evaluations", "evaluation_id", version=V1), ["e5"])
        self.assertEqual(self.keep("outcome_aggregates", "aggregate_id", version=V1), ["agg-all", "agg-m5"])

    def test_v1_predicate_is_a_subset_of_v2(self):
        conn = self.ro()
        columns_of = pc.sqlite_columns_of(conn)
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for table in tables:
            v1 = {tuple(r) for r in conn.execute(
                f"SELECT * FROM \"{table}\" WHERE {pc.exclusion_predicate(table, columns_of, version=V1)}")}
            v2 = {tuple(r) for r in conn.execute(
                f"SELECT * FROM \"{table}\" WHERE {pc.exclusion_predicate(table, columns_of)}")}
            self.assertLessEqual(v2, v1, table)                   # v2 never keeps a row v1 excludes


class TestExcludeDerived(Fixture):
    def test_off_by_default_derived_rows_stay_ordinary(self):
        self.assertIn("m5feat", self.keep("trained_models", "trained_model_id"))
        self.assertIn("p5feat", self.keep("predictions", "prediction_id"))
        self.assertIn("s5feat", self.keep("signals", "signal_id"))
        self.assertIn("p5feat", self.keep("outcome_measurements", "subject_id"))
        self.assertIn("p5feat", self.keep("error_attributions", "subject_id"))
        self.assertIn("x5feat", self.keep("trading_experiences", "experience_id"))

    def test_on_excludes_the_model_and_everything_derived_from_it(self):
        strict = {"exclude_derived": True}
        self.assertEqual(self.keep("trained_models", "trained_model_id", **strict), ["m5"])
        self.assertEqual(self.keep("predictions", "prediction_id", **strict), ["p5"])
        self.assertEqual(self.keep("signals", "signal_id", **strict), ["s5a", "s5b"])
        self.assertEqual(self.keep("signal_contributions", "signal_id", **strict), ["s5a"])
        self.assertEqual(self.keep("outcome_measurements", "subject_id || '/' || horizon", **strict), ["p5/1d"])
        self.assertEqual(self.keep("error_attributions", "subject_id", **strict), ["p5"])
        self.assertEqual(self.keep("trading_experiences", "experience_id", **strict), ["x5"])

    def test_an_unreadable_feature_list_counts_as_protected_under_the_strict_rule(self):
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE trained_models SET feature_names_json = '{broken' WHERE trained_model_id = 'm5'")
        conn.commit()
        conn.close()
        self.assertEqual(self.keep("trained_models", "trained_model_id", exclude_derived=True), [])
        self.assertIn("m5", self.keep("trained_models", "trained_model_id"))


class TestReportsUseV2(Fixture):
    def test_versions_are_bumped_and_record_the_rule(self):
        self.assertEqual(dhr.REPORT_VERSION, "data-health-v3")
        self.assertEqual(vcr.REPORT_VERSION, "version-comparison-v4")   # M08 (O-M07-4): v3 + model_identity
        self.assertEqual(mmr.REPORT_VERSION, "model-monitoring-v2")
        self.assertEqual(adc.REPORT_VERSION, "duplicate-comparisons-v2")

    def test_data_health_counts(self):
        report = dhr.build_report(self.ro(), "published_copy.db")
        self.assertEqual(report["protected_exclusion"], V2)
        self.assertNoV2(report)
        self.assertNoV2(dhr.to_markdown(report))
        orphans = report["sections"]["orphans"]
        self.assertEqual(orphans["label->observation"]["rows"], 1)                 # anchor-v2 labels excluded
        self.assertEqual(sorted(orphans["prediction->observation"]["sample"]), ["obs-gone-p5", "obs-gone-p5feat"])
        self.assertEqual(report["sections"]["pending_outcomes"]["pending"], 2)      # p5, p5feat (derived: ordinary)

    def test_version_comparison_counts(self):
        conn = self.ro()
        report = vcr.build_report(conn)
        self.assertEqual(report["excluded"]["rule"], V2)
        self.assertEqual([w["window"] for w in vcr.window_reuse(conn)["windows"]], ["2026-03-01..2026-04-01"])
        self.assertNoV2(report)
        self.assertNoV2(vcr.to_markdown(report))

    def test_duplicate_audit_counts(self):
        report = adc.audit(self.ro())
        # The comparison key reads only the snapshot fields of dataset_json, so the ordinary JSON experiment
        # is the same comparison as exp-ordinary and its twin; the protected twins are never read.
        self.assertEqual(report["redundant"], 2)
        self.assertEqual([sorted(m["experiment_id"] for m in g["members"]) for g in report["groups"]],
                         [["exp-json-ordinary", "exp-ordinary", "exp-ordinary-twin"]])
        self.assertNoV2(report)
        buffer = io.StringIO()
        before = sha(self.db)
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(adc.main(["--db", self.db, "--out", os.path.join(self.folder, "audit")]), 0)
        self.assertEqual(sha(self.db), before)
        self.assertIn("duplicate-comparisons-v2", buffer.getvalue())
        self.assertIn(V2, buffer.getvalue())
        self.assertNoV2(buffer.getvalue())

    def test_model_monitoring_reads_no_v2_protected_model(self):
        conn = self.ro()
        self.assertNotIn("m5anchor", [m["trained_model_id"] for m in mmr._models(conn)])
        report = mmr.build_report(conn)
        self.assertEqual(report["protected_exclusion"], V2)
        self.assertNoV2(report)


if __name__ == "__main__":
    unittest.main()
