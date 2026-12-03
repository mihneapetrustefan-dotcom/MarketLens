"""
tests/modeling/test_walk_forward.py
-----------------------------------------
Walk-forward validation for event data and the unified evaluation
contract. Synthetic rows only; every number is reproducible from a seed.
"""

import os
import random
import statistics
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.modeling import algorithms  # noqa: E402
from src.modeling import evaluation as ev  # noqa: E402
from src.modeling import walk_forward as wf  # noqa: E402
from src.modeling.walk_forward import Row, WalkForwardConfig  # noqa: E402

START = datetime(2026, 1, 5, 14, 0, tzinfo=timezone.utc)
NAMES = ["f1", "f2", "volatility.realized_20d"]


def make_rows(n=400, signal=0.0, seed=7, horizon_days=7.0, instruments=40, step_hours=12.0,
              missing_every=0):
    """Events every `step_hours`; label = signal * f1 + noise; resolves `horizon_days` later."""
    generator = random.Random(seed)
    rows = []
    for index in range(n):
        cutoff = START + timedelta(hours=step_hours * index)
        f1, f2, vol = generator.gauss(0, 1), generator.gauss(0, 1), abs(generator.gauss(0.02, 0.01))
        label = signal * f1 * 0.01 + generator.gauss(0, 0.02)
        features = [f1, f2, vol]
        if missing_every and index % missing_every == 0:
            features[1] = None
        rows.append(Row(observation_id=f"obs-{index:04d}", cutoff=cutoff,
                        resolved_at=cutoff + timedelta(days=horizon_days),
                        cluster_id=f"inst-{index % instruments}", label=label, features=features,
                        groups=frozenset({f"ev-{index}"}), day_cluster=cutoff.date().isoformat(),
                        aux_return=label * 0.8))
    return rows


CONFIG = WalkForwardConfig(n_folds=4, min_train=40, min_test=20, min_train_clusters=5, bootstrap=200)


class TestFoldConstruction(unittest.TestCase):
    def test_folds_are_deterministic_and_chronological(self):
        rows = wf.ordered(make_rows())
        first, second = wf.plan_folds(rows, CONFIG), wf.plan_folds(rows, CONFIG)
        self.assertEqual([(p.test_start, p.test_end, p.test) for p in first],
                         [(p.test_start, p.test_end, p.test) for p in second])
        self.assertEqual(len(first), 4)
        for plan in first:
            self.assertTrue(all(rows[i].cutoff < plan.test_start for i in plan.train_pool))
            self.assertTrue(all(rows[i].cutoff >= plan.test_start for i in plan.test))
        covered = [i for plan in first for i in plan.test]
        self.assertEqual(covered, list(range(covered[0], len(rows))))           # contiguous, no overlap

    def test_a_boundary_never_splits_observations_sharing_a_cutoff(self):
        rows = make_rows(200)
        for index in range(0, 200, 2):                                          # pairs share a cutoff
            rows[index + 1].cutoff = rows[index].cutoff
            rows[index + 1].resolved_at = rows[index].resolved_at
        rows = wf.ordered(rows)
        for plan in wf.plan_folds(rows, CONFIG):
            last_train = rows[plan.train_pool[-1]].cutoff
            self.assertLess(last_train, plan.test_start)

    def test_shuffled_input_gives_the_same_run(self):
        rows = make_rows()
        shuffled = list(rows)
        random.Random(1).shuffle(shuffled)
        self.assertEqual(wf.run(rows, NAMES, CONFIG).run_id, wf.run(shuffled, NAMES, CONFIG).run_id)


class TestTemporalRules(unittest.TestCase):
    def setUp(self):
        self.rows = wf.ordered(make_rows())
        self.result = wf.run(self.rows, NAMES, CONFIG)

    def test_no_training_label_resolves_inside_the_test_period(self):
        self.assertEqual(len(self.result.valid_folds), 4)
        for fold in self.result.valid_folds:
            first_test = min(self.rows[i].cutoff for i in fold.test)
            for i in fold.train:
                self.assertLess(self.rows[i].resolved_at, first_test)
                self.assertLess(self.rows[i].cutoff, first_test)
            self.assertGreater(fold.exclusions["label_unresolved"], 0)          # the rule actually bit
            self.assertEqual(fold.violations, [])

    def test_a_label_with_no_resolution_time_is_never_trained_on(self):
        rows = make_rows()
        for row in rows[:50]:
            row.resolved_at = None
        result = wf.run(rows, NAMES, CONFIG)
        missing = {row.observation_id for row in rows[:50]}
        trained = {obs for _, obs, role, _ in result.assignments if role == wf.ROLE_TRAIN}
        self.assertFalse(missing & trained)

    def test_the_embargo_removes_rows_right_before_the_boundary(self):
        rows = wf.ordered(make_rows(horizon_days=0.1))                          # labels resolve at once
        config = WalkForwardConfig(n_folds=4, min_train=40, min_test=20, min_train_clusters=5,
                                   embargo_days=3.0, bootstrap=50)
        result = wf.run(rows, NAMES, config)
        for fold in result.valid_folds:
            self.assertEqual(fold.exclusions["embargo"], 5)                     # 12h steps: 2.5, 2.0 ... 0.5 days
            latest = max(rows[i].cutoff for i in fold.train)
            self.assertLessEqual(latest, fold.test_start - timedelta(days=3.0))
        boundary = result.valid_folds[0].test_start
        exactly = [r for r in rows if r.cutoff == boundary - timedelta(days=3.0)]
        self.assertTrue(exactly and exactly[0].observation_id in
                        {obs for f, obs, role, _ in result.assignments if f == 1 and role == wf.ROLE_TRAIN})

    def test_zero_embargo_drops_nothing(self):
        rows = make_rows(horizon_days=0.1)
        config = WalkForwardConfig(n_folds=4, min_train=40, min_test=20, min_train_clusters=5,
                                   embargo_days=0.0, bootstrap=50)
        self.assertTrue(all(f.exclusions["embargo"] == 0 for f in wf.run(rows, NAMES, config).valid_folds))

    def test_rows_sharing_a_report_with_a_test_row_are_purged(self):
        rows = wf.ordered(make_rows(horizon_days=0.1))
        plans = wf.plan_folds(rows, WalkForwardConfig(n_folds=4, embargo_days=0.0))
        shared_train, shared_test = plans[0].train_pool[10], plans[0].test[0]
        rows[shared_train].groups = rows[shared_train].groups | {"report-X"}
        rows[shared_test].groups = rows[shared_test].groups | {"report-X"}
        config = WalkForwardConfig(n_folds=4, min_train=40, min_test=20, min_train_clusters=5,
                                   embargo_days=0.0, bootstrap=50)
        result = wf.run(rows, NAMES, config)
        self.assertIn((1, rows[shared_train].observation_id, wf.ROLE_EXCLUDED, wf.REASON_SHARED),
                      result.assignments)
        self.assertEqual(result.folds[0].exclusions["shared_information"], 1)

    def test_the_independent_verifier_catches_a_leak(self):
        fold = self.result.valid_folds[0]
        leaked = wf.Fold(index=fold.index, status="valid", test_start=fold.test_start,
                         test_end=fold.test_end, train=fold.train + [fold.test[0] - 1], test=fold.test)
        violations = wf.verify_fold(self.rows, leaked, CONFIG)
        self.assertTrue(any("resolves inside the test period" in v for v in violations))
        self.assertTrue(any("inside the embargo" in v for v in violations))

    def test_every_row_of_every_fold_has_a_recorded_role_and_reason(self):
        for fold in self.result.folds:
            mine = [a for a in self.result.assignments if a[0] == fold.index]
            self.assertEqual(len(mine), len({a[1] for a in mine}))             # one role per row per fold
            excluded = [a for a in mine if a[2] == wf.ROLE_EXCLUDED]
            self.assertTrue(all(a[3] for a in excluded))                        # never excluded without a reason
            self.assertEqual(sum(fold.exclusions.values()), len(excluded))


class TestPreprocessingBelongsToTheTrainingFold(unittest.TestCase):
    def test_test_rows_cannot_change_what_the_model_learned(self):
        rows = wf.ordered(make_rows(signal=1.0))
        base = wf.run(rows, NAMES, CONFIG)
        altered = [Row(**{**r.__dict__}) for r in rows]
        last_test = set(base.valid_folds[-1].test)
        for index in last_test:                                                 # wreck the final test block
            altered[index].features = [v * 1000 for v in altered[index].features]
            altered[index].label *= 50
        again = wf.run(altered, NAMES, CONFIG)
        self.assertEqual(base.valid_folds[-1].parameters, again.valid_folds[-1].parameters)
        self.assertEqual(base.valid_folds[-1].features, again.valid_folds[-1].features)

    def test_standardisation_statistics_are_the_training_rows_own(self):
        rows = wf.ordered(make_rows())
        fold = wf.run(rows, NAMES, CONFIG).valid_folds[0]
        X = [[rows[i].features[c] for c in fold.columns] for i in fold.train]
        parameters = algorithms.fit_ridge(X, [rows[i].label for i in fold.train])
        self.assertAlmostEqual(parameters["means"][0], statistics.fmean(row[0] for row in X), places=12)
        self.assertAlmostEqual(parameters["stds"][0], statistics.stdev(row[0] for row in X), places=12)

    def test_feature_selection_uses_training_coverage_only(self):
        rows = wf.ordered(make_rows())
        cut = int(len(rows) * 0.4)
        for row in rows[:cut + 40]:
            row.features[1] = None                                              # f2 absent early, present later
        fold = wf.run(rows, NAMES, CONFIG).folds[0]
        self.assertNotIn("f2", fold.features)
        self.assertIn("training coverage", fold.dropped_features["f2"])

    def test_a_constant_training_column_is_dropped(self):
        rows = make_rows()
        for row in rows:
            row.features[1] = 3.0
        result = wf.run(rows, NAMES, CONFIG)
        self.assertEqual(result.folds[0].dropped_features["f2"], "constant in the training rows")


class TestOnePopulation(unittest.TestCase):
    def test_every_model_and_baseline_is_scored_on_identical_rows(self):
        result = wf.run(make_rows(missing_every=7), NAMES, CONFIG)
        by_fold_model = {}
        for fold, observation_id, model, *_ in result.predictions:
            by_fold_model.setdefault((fold, model), []).append(observation_id)
        for fold in result.valid_folds:
            populations = {tuple(ids) for (f, _), ids in by_fold_model.items() if f == fold.index}
            self.assertEqual(len(populations), 1)                               # one population per fold
            models = {m for (f, m) in by_fold_model if f == fold.index}
            self.assertEqual(models, {"zero", "train_mean", "train_median", "base_rate", "coin",
                                      "majority_class", "ridge_a1", "ridge_a10", "ridge_a100",
                                      "logistic_l2"})
            self.assertEqual({m["n"] for m in fold.metrics.values()}, {len(fold.test)})

    def test_rows_with_a_missing_feature_are_out_for_everyone_and_counted(self):
        result = wf.run(make_rows(missing_every=7), NAMES, CONFIG)
        scored = {obs for _, obs, *_ in result.predictions}
        missing = {a[1] for a in result.assignments if a[3] == wf.REASON_MISSING}
        self.assertTrue(missing)
        for fold in result.valid_folds:
            fold_missing = {a[1] for a in result.assignments if a[0] == fold.index and a[3] == wf.REASON_MISSING}
            fold_scored = {obs for f, obs, *_ in result.predictions if f == fold.index}
            self.assertFalse(fold_missing & fold_scored)
            self.assertGreater(fold.exclusions["test_missing_features"], 0)

    def test_regression_and_classification_metrics_are_kept_apart(self):
        fold = wf.run(make_rows(), NAMES, CONFIG).valid_folds[0]
        self.assertIn("mae", fold.metrics["ridge_a1"])
        self.assertNotIn("brier", fold.metrics["ridge_a1"])
        self.assertIn("brier", fold.metrics["logistic_l2"])
        self.assertNotIn("mae", fold.metrics["logistic_l2"])
        self.assertNotIn("majority_class", [b.name for b in wf.baselines_for(ev.TASK_REGRESSION)])
        self.assertEqual([b.name for b in wf.baselines_for(ev.TASK_REGRESSION)],
                         ["zero", "train_mean", "train_median"])


class TestHonestVerdicts(unittest.TestCase):
    def test_pure_noise_qualifies_nothing(self):
        result = wf.run(make_rows(signal=0.0, n=600), NAMES, CONFIG)
        for name, verdict in result.summary["verdicts"].items():
            self.assertFalse(verdict["qualified"], name)
            self.assertTrue(verdict["reasons"])

    def test_a_real_planted_relationship_is_found(self):
        result = wf.run(make_rows(signal=2.0, n=600), NAMES, CONFIG)
        verdict = result.summary["verdicts"]["ridge_a1"]
        self.assertTrue(verdict["qualified"], verdict["reasons"])
        comparison = result.summary["comparisons"]["ridge_a1"]["zero"]
        self.assertGreater(comparison["low"], 0)
        self.assertTrue(comparison["shown_better"])
        self.assertGreater(result.summary["pooled"]["ridge_a1"]["r2_oos"], 0.2)

    def test_too_little_data_yields_no_fold_and_says_so(self):
        result = wf.run(make_rows(n=60), NAMES, CONFIG)
        self.assertEqual(result.summary["folds_valid"], 0)
        self.assertIn("NO out-of-sample evidence", result.summary["note"])
        self.assertEqual(result.summary["verdicts"], {})
        self.assertTrue(all(f["reason"] for f in result.summary["folds_skipped"]))
        self.assertEqual(result.predictions, [])

    def test_too_many_features_for_the_rows_skips_the_fold(self):
        config = WalkForwardConfig(n_folds=4, min_train=40, min_test=20, min_train_clusters=5,
                                   min_rows_per_feature=200.0, bootstrap=50)
        result = wf.run(make_rows(), NAMES, config)
        self.assertEqual(result.summary["folds_valid"], 0)
        self.assertIn("rows per feature", result.folds[0].reason)

    def test_few_clusters_means_no_interval_and_no_qualification(self):
        result = wf.run(make_rows(signal=2.0, n=600, instruments=8), NAMES,
                        WalkForwardConfig(n_folds=4, min_train=40, min_test=20, min_train_clusters=5,
                                          bootstrap=100))
        comparison = result.summary["comparisons"]["ridge_a1"]["zero"]
        self.assertIsNone(comparison["low"])
        self.assertIsNone(comparison["shown_better"])
        self.assertFalse(result.summary["verdicts"]["ridge_a1"]["qualified"])

    def test_the_bar_is_raised_for_the_number_of_challengers(self):
        result = wf.run(make_rows(), NAMES, CONFIG)
        self.assertAlmostEqual(result.summary["verdicts"]["ridge_a1"]["interval_level"], 1 - 0.05 / 3)
        self.assertAlmostEqual(result.summary["verdicts"]["logistic_l2"]["interval_level"], 0.95)


class TestReproducibility(unittest.TestCase):
    def test_the_same_rows_and_configuration_reproduce_everything(self):
        first = wf.run(make_rows(signal=1.0), NAMES, CONFIG)
        second = wf.run(make_rows(signal=1.0), NAMES, CONFIG)
        self.assertEqual(first.run_id, second.run_id)
        self.assertEqual(first.assignments, second.assignments)
        self.assertEqual(first.predictions, second.predictions)
        self.assertEqual(first.summary, second.summary)

    def test_a_different_configuration_or_dataset_is_a_different_run(self):
        base = wf.run(make_rows(), NAMES, CONFIG).run_id
        self.assertNotEqual(base, wf.run(make_rows(seed=8), NAMES, CONFIG).run_id)
        other = WalkForwardConfig(n_folds=3, min_train=40, min_test=20, min_train_clusters=5, bootstrap=200)
        self.assertNotEqual(base, wf.run(make_rows(), NAMES, other).run_id)

    def test_the_summary_records_versions_configuration_and_models(self):
        summary = wf.run(make_rows(), NAMES, CONFIG, versions={"label": "pit-session-v1"}).summary
        self.assertEqual(summary["walk_forward_version"], "walk-forward-v1")
        self.assertEqual(summary["evaluation_contract"], "eval-contract-v1")
        self.assertEqual(summary["versions"], {"label": "pit-session-v1"})
        self.assertEqual(summary["config"]["seed"], 20261113)
        self.assertEqual([m["name"] for m in summary["models"]],
                         ["ridge_a1", "ridge_a10", "ridge_a100", "logistic_l2"])


class TestUsefulness(unittest.TestCase):
    def test_costs_are_charged_once_per_traded_event(self):
        out = ev.directional_usefulness([1, -1, 1, 0], [0.02, 0.01, None, 0.05],
                                        [1, 2, 3, 4], ["a", "b", "c", "d"], cost_bps=20, slippage_bps=10)
        self.assertEqual((out["events"], out["traded"]), (4, 2))
        self.assertAlmostEqual(out["mean_gross"], (0.02 - 0.01) / 2)
        self.assertAlmostEqual(out["mean_net"], (0.02 - 0.01) / 2 - 0.003)
        self.assertAlmostEqual(out["max_drawdown_of_cumulative_net"], 0.013)
        self.assertIsNone(out["mean_net_interval"]["low"])                      # 2 clusters: no interval

    def test_noise_leaves_nothing_after_costs(self):
        usefulness = wf.run(make_rows(signal=0.0, n=600), NAMES, CONFIG).summary["usefulness"]["ridge_a1"]
        self.assertLess(usefulness["label_interval"]["mean_net"], 0.002)
        self.assertIn("reachable_interval", usefulness)
        self.assertIn("could not be traded", usefulness["label_interval"]["note"])
        self.assertEqual(usefulness["by_regime"]["thresholds"], "training-fold terciles")


class TestMetrics(unittest.TestCase):
    def test_regression_metrics(self):
        out = ev.regression_metrics([0.0, 0.02, -0.02], [0.01, 0.01, 0.01], reference_mean=0.0)
        self.assertAlmostEqual(out["mae"], (0.01 + 0.01 + 0.03) / 3)
        self.assertAlmostEqual(out["bias"], 0.01)
        self.assertAlmostEqual(out["r2_oos"], 1 - (0.0001 + 0.0001 + 0.0009) / 0.0008)

    def test_roc_auc_matches_a_hand_count_and_handles_ties(self):
        outcomes = [1] * 10 + [0] * 10
        self.assertEqual(ev.roc_auc(outcomes, [0.9] * 10 + [0.1] * 10), 1.0)
        self.assertEqual(ev.roc_auc(outcomes, [0.5] * 20), 0.5)
        self.assertIsNone(ev.roc_auc([1] * 3 + [0] * 30, [0.5] * 33))           # too few of one class

    def test_classification_metrics(self):
        outcomes, probabilities = [1, 1, 0, 0], [0.8, 0.4, 0.6, 0.2]
        out = ev.classification_metrics(outcomes, probabilities)
        self.assertAlmostEqual(out["brier"], (0.04 + 0.36 + 0.36 + 0.04) / 4)
        self.assertEqual((out["precision"], out["recall"], out["balanced_accuracy"]), (0.5, 0.5, 0.5))
        self.assertIn("roc_auc_note", out)
        self.assertNotIn("precision", ev.classification_metrics([1, 0], [0.1, 0.2]))    # nobody predicted up

    def test_the_cluster_bootstrap_is_deterministic_and_wider_than_a_row_bootstrap(self):
        generator = random.Random(3)
        clusters, values = [], []
        for cluster in range(30):
            shift = generator.gauss(0, 1)
            for _ in range(10):
                clusters.append(cluster)
                values.append(shift + generator.gauss(0, 0.1))
        first = ev.cluster_bootstrap(values, clusters, seed=5, resamples=300)
        self.assertEqual(first, ev.cluster_bootstrap(values, clusters, seed=5, resamples=300))
        rows = ev.cluster_bootstrap(values, list(range(len(values))), seed=5, resamples=300)
        self.assertGreater(first["high"] - first["low"], 2 * (rows["high"] - rows["low"]))

    def test_paired_improvement_requires_the_same_rows(self):
        with self.assertRaises(ValueError):
            ev.paired_improvement([0.1, 0.2], [0.1], ["a", "b"])


class TestFinalFit(unittest.TestCase):
    def test_the_final_model_uses_only_rows_with_a_resolved_label(self):
        rows = make_rows(n=200, signal=1.0)
        for row in rows[-30:]:
            row.resolved_at = None
        final = wf.fit_final(rows, NAMES, wf.RIDGE_SCHEDULED, CONFIG)
        self.assertEqual(final["n_train"], 170)
        self.assertEqual(final["train_end"], wf.ordered(rows)[169].cutoff)
        self.assertEqual(len(final["parameters"]["coefficients"]), 3)


class TestFeatureAblation(unittest.TestCase):
    def test_removing_the_namespace_that_carries_the_signal_is_shown_to_hurt(self):
        result = wf.feature_ablation(make_rows(signal=2.0, n=600), NAMES, CONFIG)
        self.assertEqual(result["folds_valid"], 4)
        carrier = result["namespaces"]["f1"]
        self.assertGreater(carrier["contribution"], 0)
        self.assertTrue(carrier["shown_to_help"])
        self.assertEqual(carrier["features_removed"], ["f1"])
        self.assertFalse(result["namespaces"]["f2"]["shown_to_help"])           # pure noise column

    def test_the_comparison_is_made_on_identical_test_rows(self):
        result = wf.feature_ablation(make_rows(signal=1.0, n=400, missing_every=9), NAMES, CONFIG)
        self.assertGreater(result["rows_dropped_incomplete"], 0)                # complete cases only
        self.assertEqual(len({block["test_rows"] for block in result["namespaces"].values()}), 1)

    def test_no_valid_fold_means_nothing_is_claimed(self):
        result = wf.feature_ablation(make_rows(n=60), NAMES, CONFIG)
        self.assertEqual(result["namespaces"], {})
        self.assertIn("cannot be measured", result["note"])


if __name__ == "__main__":
    unittest.main()
