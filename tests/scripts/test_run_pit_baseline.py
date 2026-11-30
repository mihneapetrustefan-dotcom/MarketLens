"""
tests/scripts/test_run_pit_baseline.py
--------------------------------------------
The isolated point-in-time baseline, end to end, on synthetic markets
with a KNOWN answer:

  * a market with no relationship must yield "no predictive value";
  * a market with a planted relationship must yield a qualified model.

A pipeline that cannot tell these apart has no business reporting either.
Nothing here is evidence about any real market.
"""

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import scripts.run_pit_baseline as baseline  # noqa: E402
from src.modeling import walk_forward as wf  # noqa: E402
from tests.impact import pit_fixture as fx  # noqa: E402

CONFIG = wf.WalkForwardConfig(n_folds=3, min_train=60, min_test=30, bootstrap=300)
STAMP = "2026-11-13T00:00:00+00:00"
LABELS = ("d1.abnormal_return",)


def build(source, out, **kwargs):
    options = dict(authorization="test: synthetic market", no_protected_window=True,
                   labels=LABELS, config=CONFIG, created_at=STAMP)
    options.update(kwargs)
    return baseline.run(source, out, **options)


class Markets(unittest.TestCase):
    """Two synthetic sources and their artifacts, built once."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.null_source = os.path.join(cls.dir.name, "null.db")
        cls.planted_source = os.path.join(cls.dir.name, "planted.db")
        fx.build_synthetic_market(cls.null_source, beta=0.0, seed=3)
        fx.build_synthetic_market(cls.planted_source, beta=1.5, seed=3)
        # Things a source may contain that must never reach the artifact.
        conn = sqlite3.connect(cls.null_source)
        conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at, "
                     "window_name) VALUES ('obs-00001','d20.abnormal_return','0.9','2026-01-01T00:00:00+00:00','d20')")
        conn.execute("INSERT INTO research_features (observation_id, qualified_name, namespace, value_json, "
                     "as_of, source) VALUES ('obs-00001','market.return_60d','market','0.5',"
                     "'2026-01-01T00:00:00+00:00','phase8_feature_engine')")
        conn.commit()
        conn.close()
        cls.null_out = os.path.join(cls.dir.name, "null_artifact.db")
        cls.planted_out = os.path.join(cls.dir.name, "planted_artifact.db")
        cls.null_report = build(cls.null_source, cls.null_out)
        cls.planted_report = build(cls.planted_source, cls.planted_out)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def artifact(self, path, sql, *params):
        conn = sqlite3.connect(path)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()


class TestKnownAnswers(Markets):
    def test_a_market_with_no_relationship_yields_no_qualified_model(self):
        summary = self.null_report["labels"]["d1.abnormal_return"]["summary"]
        self.assertEqual(summary["folds_valid"], 3)
        self.assertTrue(summary["verdicts"])
        for name, verdict in summary["verdicts"].items():
            self.assertFalse(verdict["qualified"], name)
        self.assertIn("no predictive value is demonstrated", baseline.headline(self.null_report)[-1])

    def test_a_planted_relationship_is_detected(self):
        summary = self.planted_report["labels"]["d1.abnormal_return"]["summary"]
        verdict = summary["verdicts"]["ridge_a1"]
        self.assertTrue(verdict["qualified"], verdict["reasons"])
        against_zero = summary["comparisons"]["ridge_a1"]["zero"]
        self.assertGreater(against_zero["low"], 0)
        self.assertGreater(summary["pooled"]["ridge_a1"]["r2_oos"], 0.05)
        self.assertIn("passed every gate", baseline.headline(self.planted_report)[-1])
        self.assertIn("not a live result", baseline.headline(self.planted_report)[-1])

    def test_the_planted_effect_survives_costs_only_where_it_exists(self):
        planted = self.planted_report["labels"]["d1.abnormal_return"]["summary"]["usefulness"]["ridge_a1"]
        null = self.null_report["labels"]["d1.abnormal_return"]["summary"]["usefulness"]["ridge_a1"]
        self.assertGreater(planted["label_interval"]["mean_net"], 0.005)
        self.assertLess(null["label_interval"]["mean_net"], 0.004)
        self.assertIn("reachable_interval", planted)                    # entered at the reaction open


class TestIsolation(Markets):
    def test_nothing_but_prices_and_observation_identities_is_copied(self):
        self.assertEqual(self.artifact(self.null_out, "SELECT COUNT(*) FROM research_labels"), [(0,)])
        self.assertEqual(self.artifact(self.null_out, "SELECT COUNT(*) FROM research_features "
                                                      "WHERE source != ?", baseline.FEATURE_SOURCE), [(0,)])
        self.assertEqual(self.artifact(self.null_out, "SELECT COUNT(*) FROM research_observations"),
                         [(288,)])

    def test_the_protected_predictor_and_d20_never_exist_in_the_artifact(self):
        self.assertEqual(self.artifact(self.null_out, "SELECT COUNT(*) FROM research_features "
                                                      "WHERE qualified_name = 'market.return_60d'"), [(0,)])
        self.assertEqual(self.artifact(self.null_out, "SELECT COUNT(*) FROM pit_event_labels "
                                                      "WHERE window_name = 'd20'"), [(0,)])
        self.assertEqual(self.null_report["features"]["never_computed"], "market.return_60d")
        with self.assertRaises(baseline.Refused):
            build(self.null_source, os.path.join(self.dir.name, "d20.db"), labels=("d20.abnormal_return",))

    def test_every_feature_is_recomputed_under_the_availability_rule(self):
        rows = self.artifact(self.null_out, "SELECT DISTINCT source, calculation FROM research_features")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "pit_baseline_recompute_v1")
        self.assertIn("pit-availability-v1", rows[0][1])
        late = self.artifact(self.null_out, """
            SELECT COUNT(*) FROM research_features f JOIN research_observations o
            ON o.observation_id = f.observation_id WHERE f.as_of > o.information_cutoff""")
        self.assertEqual(late, [(0,)])

    def test_the_source_is_not_modified(self):
        before = baseline.sha256_file(self.planted_source)
        build(self.planted_source, os.path.join(self.dir.name, "again.db"))
        self.assertEqual(baseline.sha256_file(self.planted_source), before)
        self.assertTrue(self.planted_report["source_sha256_unchanged"])

    def test_provenance_is_stored_in_the_artifact(self):
        stored = dict(self.artifact(self.null_out, "SELECT key, value FROM baseline_run"))
        self.assertEqual(stored["baseline_version"], "pit-baseline-v1")
        self.assertEqual(stored["source_sha256"], baseline.sha256_file(self.null_source))
        self.assertEqual(stored["source_authorization"], "test: synthetic market")
        self.assertEqual(stored["never_copied"], "labels, feature values, predictions, outcomes")
        versions = json.loads(stored["versions"])
        self.assertEqual(versions["label_version"], "pit-session-v1")
        self.assertEqual(versions["availability_rule"], "pit-availability-v1")
        self.assertEqual(json.loads(stored["config"])["seed"], 20261113)

    def test_fold_assignments_and_purged_rows_are_recorded(self):
        roles = dict(self.artifact(self.null_out, "SELECT role, COUNT(*) FROM walk_forward_assignments "
                                                  "GROUP BY role"))
        self.assertGreater(roles["train"], 0)
        self.assertGreater(roles["test"], 0)
        self.assertGreater(roles["excluded"], 0)
        self.assertEqual(self.artifact(self.null_out, "SELECT COUNT(*) FROM walk_forward_assignments "
                                                      "WHERE role = 'excluded' AND reason = ''"), [(0,)])


class TestRefusals(Markets):
    def test_an_undeclared_source_is_refused(self):
        with self.assertRaises(baseline.Refused):
            build(self.null_source, os.path.join(self.dir.name, "x1.db"), authorization="  ")

    def test_the_protected_window_must_be_stated_or_denied(self):
        with self.assertRaises(baseline.Refused):
            build(self.null_source, os.path.join(self.dir.name, "x2.db"), no_protected_window=False)

    def test_an_existing_output_is_never_overwritten(self):
        before = baseline.sha256_file(self.null_out)
        with self.assertRaises(baseline.Refused):
            build(self.null_source, self.null_out)
        self.assertEqual(baseline.sha256_file(self.null_out), before)

    def test_a_refusal_writes_nothing(self):
        path = os.path.join(self.dir.name, "x3.db")
        with self.assertRaises(baseline.Refused):
            build(self.null_source, path, authorization="")
        self.assertFalse(os.path.exists(path))
        self.assertFalse(os.path.exists(path + ".building"))


class TestWindowExclusionAndReproducibility(Markets):
    def test_observations_inside_a_stated_window_never_enter_the_artifact(self):
        cutoffs = sorted(row[0] for row in self.artifact(
            self.null_source, "SELECT information_cutoff FROM research_observations"))
        start = datetime.fromisoformat(cutoffs[200])
        end = datetime.fromisoformat(cutoffs[-1]) + timedelta(days=1)
        out = os.path.join(self.dir.name, "windowed.db")
        report = build(self.null_source, out, no_protected_window=False, windows=[(start, end)],
                       margin_days=10.0)
        kept = [datetime.fromisoformat(row[0]) for row in self.artifact(
            out, "SELECT information_cutoff FROM research_observations")]
        self.assertTrue(kept)
        self.assertLess(max(kept), start - timedelta(days=10))
        self.assertEqual(report["inputs"]["observations"] + report["inputs"]["observations_excluded_by_window"],
                         288)
        stored = dict(self.artifact(out, "SELECT key, value FROM baseline_run"))
        self.assertEqual(json.loads(stored["excluded_windows"]), [[start.isoformat(), end.isoformat()]])

    def test_the_same_source_and_configuration_reproduce_the_same_run(self):
        out = os.path.join(self.dir.name, "planted_again.db")
        again = build(self.planted_source, out)
        first = self.planted_report["labels"]["d1.abnormal_return"]
        self.assertEqual(again["labels"]["d1.abnormal_return"]["run_id"], first["run_id"])
        self.assertEqual(again["labels"]["d1.abnormal_return"]["summary"], first["summary"])
        query = "SELECT * FROM walk_forward_predictions ORDER BY 1, 2, 3, 4"
        self.assertEqual(self.artifact(out, query), self.artifact(self.planted_out, query))
        labels = "SELECT observation_id, window_name, status, raw_return, inputs_digest FROM pit_event_labels ORDER BY 1, 2"
        self.assertEqual(self.artifact(out, labels), self.artifact(self.planted_out, labels))


class TestCommandLine(Markets):
    def test_the_command_writes_the_artifact_and_a_summary_and_states_the_result(self):
        out = os.path.join(self.dir.name, "cli.db")
        argv, sys.argv = sys.argv, ["x", "--source", self.null_source, "--out", out,
                                    "--source-authorized", "test", "--no-protected-window",
                                    "--labels", "d1.abnormal_return", "--folds", "3",
                                    "--min-train", "60", "--min-test", "30", "--bootstrap", "100"]
        stream = io.StringIO()
        try:
            with redirect_stdout(stream):
                code = baseline.main()
        finally:
            sys.argv = argv
        self.assertEqual(code, 0, stream.getvalue())
        self.assertTrue(os.path.exists(out))
        with open(out + ".summary.json", encoding="utf-8") as handle:
            summary = json.load(handle)
        self.assertEqual(summary["baseline_version"], "pit-baseline-v1")
        self.assertIn("RESULT: no model passed the gates", stream.getvalue())


if __name__ == "__main__":
    unittest.main()
