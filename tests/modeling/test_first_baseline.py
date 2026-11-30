"""
tests/modeling/test_first_baseline.py
------------------------------------------
QUANT & MODELS first baseline: temporal split integrity, leakage
prevention, preprocessing isolation and reproducibility.

Every test runs on synthetic data, built in memory or in a temporary
directory. None touches T6B, T7 or any production database.
"""

import io
import json
import os
import random
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.modeling import first_baseline as fb  # noqa: E402
from src.modeling import algorithms  # noqa: E402

UTC = timezone.utc


def U(*parts):
    return datetime(*parts, tzinfo=UTC)


# ------------------------------------------------------------------
# Synthetic T7-shaped database
# ------------------------------------------------------------------

SCHEMA = """
CREATE TABLE research_observations (observation_id TEXT, event_id TEXT, instrument_id TEXT,
    information_cutoff TEXT, event_type TEXT);
CREATE TABLE research_labels (observation_id TEXT, name TEXT, value_json TEXT, measured_at TEXT,
    window_name TEXT);
CREATE TABLE research_features (observation_id TEXT, qualified_name TEXT, value_json TEXT);
CREATE TABLE canonical_event_reports (canonical_event_id TEXT, report_id TEXT);
CREATE TABLE article_event_links (article_id TEXT, event_id TEXT);
CREATE TABLE price_candle_cache (instrument_id TEXT, interval TEXT, timestamp TEXT, close REAL,
    adjusted_close REAL);
CREATE TABLE event_studies (study_id TEXT, event_id TEXT, instrument_id TEXT, benchmark_id TEXT);
CREATE TABLE event_study_returns (study_id TEXT, window_name TEXT, price_before TEXT,
    price_after TEXT);
"""

EVENT_TYPES = ["earnings", "acquisition", "litigation", "partnership"]


def weekdays(start, end):
    day = start
    while day < end:
        if day.weekday() < 5:
            yield day
        day += timedelta(days=1)


def build_db(conn, n_instruments=12, seed=7, signal=False, extra_features=()):
    """
    After-close events (21:00 UTC) on every weekday 2026-07-06..2026-09-01,
    daily candles at 04:00 UTC priced 100.0, SPY likewise. Every label
    base is therefore the same-day 16:00 ET close: pre-event and aligned.
    `signal=True` makes the label follow sentiment.mean_7d.
    """
    conn.executescript(SCHEMA)
    rng = random.Random(seed)
    instruments = [f"us_and_intl-s{i}" for i in range(n_instruments)] + ["benchmark-spy"]
    days = list(weekdays(U(2026, 6, 29), U(2026, 9, 12)))
    for iid in instruments:
        for day in days:
            conn.execute("INSERT INTO price_candle_cache VALUES (?,?,?,?,?)",
                         (iid, "1d", day.replace(hour=4).isoformat(), 100.0, 100.0))
    obs_days = [d for d in days if U(2026, 7, 6) <= d < U(2026, 9, 2)]
    k = 0
    for di, day in enumerate(obs_days):
        for iid in instruments[:-1]:
            if rng.random() < 0.55:
                continue
            k += 1
            oid, eid, sid = f"obs-{k:04d}", f"ce-{k:04d}", f"es-{k:04d}"
            cutoff = day.replace(hour=21)
            end_session = [d for d in days if d > day][1].replace(hour=4)
            sentiment = rng.uniform(-1, 1)
            label = (sentiment + rng.gauss(0, 0.3)) if signal else rng.gauss(0, 0.02)
            etype = EVENT_TYPES[k % len(EVENT_TYPES)]
            conn.execute("INSERT INTO research_observations VALUES (?,?,?,?,?)",
                         (oid, eid, iid, cutoff.isoformat(), etype))
            conn.execute("INSERT INTO research_labels VALUES (?,?,?,?,?)",
                         (oid, fb.TARGET_LABEL, json.dumps(round(label, 6)), end_session.isoformat(), "d1"))
            values = {"event.count_7d": rng.randint(1, 5), "event.count_30d": rng.randint(1, 12),
                      "event.novelty_365d": rng.choice([0.5, 0.333333, 0.25]),
                      "news.article_count_7d": rng.randint(1, 80),
                      "news.source_diversity_7d": rng.uniform(0.01, 1),
                      "sentiment.mean_7d": sentiment, "sentiment.dispersion_7d": rng.uniform(0, 1.2),
                      "event.event_type": etype}
            values.update({name: label for name in extra_features})   # planted leak, if asked
            for name, value in values.items():
                conn.execute("INSERT INTO research_features VALUES (?,?,?)", (oid, name, json.dumps(value)))
            conn.execute("INSERT INTO canonical_event_reports VALUES (?,?)", (eid, f"evt-{k:04d}"))
            conn.execute("INSERT INTO article_event_links VALUES (?,?)", (f"art-{k:04d}", f"evt-{k:04d}"))
            conn.execute("INSERT INTO event_studies VALUES (?,?,?,?)", (sid, eid, iid, "benchmark-spy"))
            conn.execute("INSERT INTO event_study_returns VALUES (?,?,?,?)", (sid, "d1", "100.0", "100.0"))
    conn.commit()
    return k


def obs(oid, cutoff, resolved_days=2.5, keys=(), label=0.01, event_type="earnings", **numeric):
    values = {name: 1.0 for name in fb.NUMERIC_FEATURES}
    values.update(numeric)
    return fb.Observation(observation_id=oid, event_id="ce-" + oid, instrument_id="us_and_intl-x",
                          cutoff=cutoff, label=label,
                          label_resolved_at=cutoff + timedelta(days=resolved_days),
                          event_type=event_type, numeric=values, relation_keys=set(keys))


# ==================================================================
# Point-in-time label base
# ==================================================================

class TestRealization(unittest.TestCase):
    def test_daily_us_candle_is_realized_at_the_close_not_its_stamp(self):
        self.assertEqual(fb.realized_at("us_and_intl-a", U(2026, 9, 1, 4), "1d"), U(2026, 9, 1, 20))

    def test_crypto_daily_candle_is_realized_at_end_of_utc_day(self):
        self.assertEqual(fb.realized_at("crypto-btc", U(2026, 9, 1), "1d"), U(2026, 9, 2))

    def test_minute_bar_closes_one_minute_after_stamp(self):
        self.assertEqual(fb.realized_at("x", U(2026, 9, 1, 13, 0), "1m"), U(2026, 9, 1, 13, 1))

    def test_unknown_interval_is_refused(self):
        with self.assertRaises(ValueError):
            fb.realized_at("x", U(2026, 9, 1), "1h")


class TestLabelBaseClassification(unittest.TestCase):
    def setUp(self):
        self.daily = [fb.CachedCandle(U(2026, 8, 31, 4), "1d", 220.78),
                      fb.CachedCandle(U(2026, 9, 1, 4), "1d", 217.44)]

    def test_pre_market_event_on_daily_data_starts_after_the_cutoff(self):
        # The NVDA case from T7: 12:50 UTC event, the 1 Sep candle is
        # stamped 04:00 but priced at the 20:00 UTC close.
        cls, base = fb.classify_base("us_and_intl-nvda", self.daily, U(2026, 9, 1, 12, 50, 57))
        self.assertEqual(cls, fb.BASE_POST_CUTOFF)
        self.assertEqual(base.price, 217.44)

    def test_after_close_event_uses_a_realized_close(self):
        cls, _ = fb.classify_base("us_and_intl-nvda", self.daily, U(2026, 9, 1, 21, 31))
        self.assertEqual(cls, fb.BASE_PRE_EVENT)

    def test_minute_bar_containing_the_event_is_accepted(self):
        candles = self.daily + [fb.CachedCandle(U(2026, 9, 1, 12, 50), "1m", 216.92)]
        cls, base = fb.classify_base("us_and_intl-nvda", candles, U(2026, 9, 1, 12, 50, 57), 216.92)
        self.assertEqual((cls, base.interval), (fb.BASE_PRE_EVENT, "1m"))

    def test_stale_base_is_rejected(self):
        # A pre-market print on Friday sorts after Friday's 04:00 daily
        # candle, but Friday's close was realized before a Saturday event.
        candles = [fb.CachedCandle(U(2026, 7, 31, 4), "1d", 360.07),
                   fb.CachedCandle(U(2026, 7, 31, 8, 3), "1m", 355.94)]
        cls, _ = fb.classify_base("us_and_intl-ge", candles, U(2026, 8, 1, 10, 2))
        self.assertEqual(cls, fb.BASE_STALE)

    def test_stored_price_that_does_not_match_the_reconstruction_is_flagged(self):
        cls, _ = fb.classify_base("us_and_intl-nvda", self.daily, U(2026, 9, 1, 21, 31), 999.0)
        self.assertEqual(cls, fb.BASE_MISMATCH)

    def test_no_candle_before_the_event(self):
        self.assertEqual(fb.classify_base("x", self.daily, U(2026, 8, 1))[0], fb.BASE_MISSING)


class TestBenchmarkAlignment(unittest.TestCase):
    def test_same_close_is_aligned_despite_after_hours_benchmark_prints(self):
        spy = [fb.CachedCandle(U(2026, 9, 1, 4), "1d", 640.0),
               fb.CachedCandle(U(2026, 9, 1, 20, 30), "1m", 640.5)]
        base = fb.CachedCandle(U(2026, 9, 1, 4), "1d", 217.44)
        self.assertEqual(fb.classify_benchmark_base("benchmark-spy", spy, "us_and_intl-a", base,
                                                    U(2026, 9, 1, 21, 31)), fb.BASE_PRE_EVENT)

    def test_benchmark_realized_after_the_cutoff_is_rejected(self):
        spy = [fb.CachedCandle(U(2026, 9, 1, 4), "1d", 640.0)]
        base = fb.CachedCandle(U(2026, 9, 1, 12, 50), "1m", 216.92)
        self.assertEqual(fb.classify_benchmark_base("benchmark-spy", spy, "us_and_intl-a", base,
                                                    U(2026, 9, 1, 12, 50, 57)), fb.BASE_POST_CUTOFF)

    def test_benchmark_starting_at_a_different_moment_is_misaligned(self):
        spy = [fb.CachedCandle(U(2026, 9, 1, 12, 30), "1m", 640.0)]
        base = fb.CachedCandle(U(2026, 9, 1, 12, 50), "1m", 216.92)
        self.assertEqual(fb.classify_benchmark_base("benchmark-spy", spy, "us_and_intl-a", base,
                                                    U(2026, 9, 1, 12, 50, 57)), fb.BASE_MISALIGNED)


# ==================================================================
# Leakage prevention: features
# ==================================================================

class TestFeatureEligibility(unittest.TestCase):
    def test_no_candle_label_identifier_or_peer_feature_is_used(self):
        fb.assert_no_forbidden_features()
        for name in list(fb.NUMERIC_FEATURES) + [fb.CATEGORICAL_FEATURE]:
            self.assertNotIn(name.split(".")[0], fb.FORBIDDEN_NAMESPACES)
            self.assertNotIn(name, fb.EXCLUDED_FEATURES)

    def test_every_t7_candle_feature_is_excluded_with_a_reason(self):
        for name in ("market.return_1d", "market.return_5d", "volatility.realized_20d",
                     "liquidity.relative_volume_20d", "technical.rsi_14", "volatility.pre_volatility"):
            self.assertIn(name, fb.EXCLUDED_FEATURES)
            self.assertTrue(fb.EXCLUDED_FEATURES[name])

    def test_unreviewed_feature_fails_closed(self):
        self.assertEqual(fb.check_feature_inventory(["sentiment.mean_7d", "market.return_1d"]), [])
        self.assertEqual(fb.check_feature_inventory(["sentiment.mean_7d", "news.brand_new"]),
                         ["news.brand_new"])
        conn = sqlite3.connect(":memory:")
        build_db(conn, n_instruments=2, extra_features=("news.brand_new",))
        with self.assertRaises(ValueError):
            fb.load_observations(conn)

    def test_planted_perfect_leak_in_an_excluded_feature_never_reaches_the_model(self):
        # market.return_1d is set EQUAL to the label. If it leaked in, the
        # model would be perfect; it must not even appear as a column.
        conn = sqlite3.connect(":memory:")
        build_db(conn, n_instruments=12, extra_features=("market.return_1d",))
        result = fb.run_experiment(conn)
        for fold in result["folds"]:
            for column in fold.get("encoder_columns", []):
                self.assertFalse(column.startswith("market."))
        auc = result["all_out_of_sample"]["model"]["roc_auc"]
        self.assertLess(auc, 0.75, "a planted label copy appears to have leaked into the model")

    def test_missing_feature_removes_the_row_and_is_never_filled(self):
        conn = sqlite3.connect(":memory:")
        build_db(conn, n_instruments=2)
        conn.execute("UPDATE research_features SET value_json = NULL "
                     "WHERE observation_id = 'obs-0001' AND qualified_name = 'sentiment.dispersion_7d'")
        observations, audit = fb.load_observations(conn)
        target = [o for o in observations if o.observation_id == "obs-0001"][0]
        self.assertEqual(target.exclusion, "missing feature: sentiment.dispersion_7d")
        self.assertIsNone(target.numeric["sentiment.dispersion_7d"])
        self.assertEqual(audit["exclusions"]["missing feature: sentiment.dispersion_7d"], 1)

    def test_model_abstains_on_a_missing_value_instead_of_guessing(self):
        train = [obs(f"t{i}", U(2026, 7, 1) + timedelta(hours=i), label=(0.01 if i % 2 else -0.01),
                     **{"sentiment.mean_7d": float(i % 5)}) for i in range(40)]
        fold = fb.Fold("f", U(2026, 8, 1), U(2026, 8, 8), False, train, [])
        fitted = fb.fit_fold(fold)
        hole = obs("h", U(2026, 8, 2))
        hole.numeric["sentiment.mean_7d"] = None
        self.assertIsNone(fb.predict_fold(fitted, [hole])[0]["p_model"])

    def test_pre_cutoff_daily_base_rows_are_excluded_by_the_loader(self):
        conn = sqlite3.connect(":memory:")
        build_db(conn, n_instruments=2)
        conn.execute("UPDATE research_observations SET information_cutoff = "
                     "replace(information_cutoff, 'T21:00', 'T14:00') WHERE observation_id = 'obs-0002'")
        observations, _ = fb.load_observations(conn)
        target = [o for o in observations if o.observation_id == "obs-0002"][0]
        self.assertEqual(target.exclusion, "label base: " + fb.BASE_POST_CUTOFF)


# ==================================================================
# Temporal split integrity
# ==================================================================

class TestFolds(unittest.TestCase):
    def setUp(self):
        start = U(2026, 7, 6, 21)
        self.observations = [obs(f"o{i:03d}", start + timedelta(hours=12 * i), keys=[f"article:a{i}"])
                             for i in range(120)]   # 6 Jul .. 4 Sep

    def folds(self, **kw):
        params = dict(first_test_start=U(2026, 8, 3), final_holdout_start=U(2026, 8, 24),
                      data_end=U(2026, 9, 2), min_train=20, min_test=3)
        params.update(kw)
        return fb.build_folds(self.observations, **params)

    def test_training_strictly_precedes_test_and_labels_resolve_before_it(self):
        for fold in self.folds():
            for o in fold.train:
                self.assertLess(o.cutoff, fold.test_start)
                self.assertLessEqual(o.label_resolved_at, fold.test_start)
            for o in fold.test:
                self.assertTrue(fold.test_start <= o.cutoff < fold.test_end)
            self.assertEqual(fb.verify_fold(fold), [])

    def test_label_overlap_is_purged_and_counted(self):
        fold = self.folds()[0]
        # 2.5-day labels: everything with cutoff after test_start - 2.5d is purged.
        expected = sum(1 for o in self.observations
                       if o.cutoff < fold.test_start and o.label_resolved_at > fold.test_start)
        self.assertEqual(fold.purged_label_overlap, expected)
        self.assertGreater(expected, 0)

    def test_per_row_label_horizon_is_respected(self):
        self.observations[40].label_resolved_at = U(2026, 9, 30)   # unusually long label
        fold = [f for f in self.folds() if f.test_start == U(2026, 8, 3)][0]
        self.assertNotIn("o040", {o.observation_id for o in fold.train})

    def test_embargo_removes_rows_close_to_the_boundary(self):
        for o in self.observations:
            o.label_resolved_at = o.cutoff + timedelta(hours=1)
        fold = self.folds(embargo_days=2.0)[0]
        self.assertGreater(fold.embargoed, 0)
        for o in fold.train:
            self.assertLessEqual(o.cutoff, fold.test_start - timedelta(days=2))

    def test_related_observation_sharing_an_article_is_removed_from_training(self):
        fold_start = U(2026, 8, 3)
        early = [o for o in self.observations if o.cutoff < fold_start - timedelta(days=5)][0]
        test_row = [o for o in self.observations if fold_start <= o.cutoff < fold_start + timedelta(days=7)][0]
        test_row.relation_keys.add("article:shared")
        early.relation_keys.add("article:shared")
        fold = self.folds()[0]
        self.assertNotIn(early.observation_id, {o.observation_id for o in fold.train})
        self.assertEqual(fold.purged_related, 1)

    def test_insufficient_history_is_skipped_not_weakened(self):
        folds = self.folds(min_train=60)
        first = folds[0]
        self.assertTrue(first.skipped_reason.startswith("insufficient history"))
        # The constraint itself is unchanged: the skipped fold's training
        # set is still clean, it simply is not evaluated.
        self.assertEqual(fb.verify_fold(first), [])

    def test_final_holdout_is_one_separate_block(self):
        folds = self.folds()
        self.assertTrue(folds[-1].is_final_holdout)
        self.assertEqual(sum(1 for f in folds if f.is_final_holdout), 1)
        dev_ids = {o.observation_id for f in folds[:-1] for o in f.test}
        self.assertFalse(dev_ids & {o.observation_id for o in folds[-1].test})

    def test_verifier_detects_planted_violations(self):
        fold = self.folds()[0]
        future = obs("future", fold.test_start + timedelta(hours=1))
        late_label = obs("late", fold.test_start - timedelta(hours=1), resolved_days=3)
        shared = obs("shared", fold.test_start - timedelta(days=9), keys=list(fold.test[0].relation_keys))
        fold.train.extend([future, late_label, shared])
        problems = fb.verify_fold(fold)
        self.assertTrue(any("future" in p for p in problems))
        self.assertTrue(any("late" in p and "label" in p for p in problems))
        self.assertTrue(any("shared" in p for p in problems))

    def test_ineligible_rows_never_enter_a_fold(self):
        self.observations[50].exclusion = "label base: " + fb.BASE_POST_CUTOFF
        for fold in self.folds():
            ids = {o.observation_id for o in fold.train + fold.test}
            self.assertNotIn("o050", ids)


# ==================================================================
# Preprocessing isolation
# ==================================================================

class TestPreprocessingIsolation(unittest.TestCase):
    def make_fold(self):
        rng = random.Random(3)
        train = [obs(f"t{i}", U(2026, 7, 1) + timedelta(hours=i), label=rng.gauss(0, 1),
                     event_type=EVENT_TYPES[i % 3],
                     **{"sentiment.mean_7d": rng.uniform(-1, 1), "news.article_count_7d": rng.randint(1, 50)})
                 for i in range(60)]
        test = [obs(f"x{i}", U(2026, 8, 2) + timedelta(hours=i), event_type="cybersecurity_incident",
                    **{"sentiment.mean_7d": 1000.0, "news.article_count_7d": 1e6}) for i in range(5)]
        return fb.Fold("f", U(2026, 8, 1), U(2026, 8, 8), False, train, test)

    def test_fit_depends_only_on_training_rows(self):
        fold = self.make_fold()
        fitted_a = fb.fit_fold(fold)
        for o in fold.test:
            o.numeric["sentiment.mean_7d"] = -5e5
            o.label = 123.0
        fold.test.append(obs("extra", U(2026, 8, 3), event_type="earnings"))
        fitted_b = fb.fit_fold(fold)
        self.assertEqual(fitted_a["model"], fitted_b["model"])
        self.assertEqual(fitted_a["encoder"], fitted_b["encoder"])
        self.assertEqual(fitted_a["baseline"], fitted_b["baseline"])

    def test_scaling_parameters_come_from_training_rows(self):
        fold = self.make_fold()
        fitted = fb.fit_fold(fold)
        column = fitted["encoder"].columns.index("sentiment.mean_7d")
        train_values = [o.numeric["sentiment.mean_7d"] for o in fold.train]
        self.assertAlmostEqual(fitted["model"]["means"][column], sum(train_values) / len(train_values))

    def test_category_vocabulary_is_learned_from_training_only(self):
        fold = self.make_fold()
        encoder = fb.fit_encoder(fold.train)
        self.assertNotIn("cybersecurity_incident", encoder.categories)
        row = encoder.transform(fold.test[0])
        other = encoder.columns.index(f"{fb.CATEGORICAL_FEATURE}={fb.OTHER_CATEGORY}")
        self.assertEqual(row[other], 1.0)

    def test_rare_training_types_share_the_other_indicator(self):
        train = [obs(f"t{i}", U(2026, 7, 1), event_type="earnings") for i in range(12)]
        train += [obs("r", U(2026, 7, 1), event_type="bankruptcy")]
        encoder = fb.fit_encoder(train)
        self.assertEqual(encoder.categories, ("earnings", fb.OTHER_CATEGORY))

    def test_log1p_is_a_fixed_transform(self):
        encoder = fb.Encoder(numeric=("news.article_count_7d", "sentiment.mean_7d"), categories=())
        row = encoder.transform(obs("a", U(2026, 7, 1), **{"news.article_count_7d": 9.0,
                                                          "sentiment.mean_7d": 0.5}))
        self.assertAlmostEqual(row[0], __import__("math").log1p(9.0))
        self.assertEqual(row[1], 0.5)

    def test_baseline_and_model_score_identical_rows(self):
        fold = self.make_fold()
        rows = fb.predict_fold(fb.fit_fold(fold), fold.test)
        self.assertEqual([r["observation_id"] for r in rows], [o.observation_id for o in fold.test])
        for r in rows:
            self.assertIn("p_model", r)
            self.assertIn("p_baseline", r)


# ==================================================================
# Metrics
# ==================================================================

class TestMetrics(unittest.TestCase):
    def test_auc_reference_values(self):
        self.assertEqual(fb.roc_auc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]), 1.0)
        self.assertEqual(fb.roc_auc([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]), 0.0)
        self.assertEqual(fb.roc_auc([0, 1, 0, 1], [0.5, 0.5, 0.5, 0.5]), 0.5)
        self.assertEqual(fb.roc_auc([0, 1, 1, 0], [0.1, 0.4, 0.35, 0.8]), 0.5)
        self.assertIsNone(fb.roc_auc([1, 1], [0.2, 0.3]))

    def test_average_precision_reference_values(self):
        self.assertEqual(fb.average_precision([1, 1, 0, 0], [0.9, 0.8, 0.2, 0.1]), 1.0)
        self.assertAlmostEqual(fb.average_precision([0, 1], [0.9, 0.1]), 0.5)
        self.assertAlmostEqual(fb.average_precision([1, 0, 1, 0], [0.5] * 4), 0.5)

    def test_constant_baseline_scores_balanced_accuracy_one_half(self):
        m = fb.classification_metrics([1, 0, 1, 1], [0.6] * 4, decision=[1] * 4)
        self.assertEqual(m["balanced_accuracy"], 0.5)
        self.assertEqual(m["roc_auc"], 0.5)
        self.assertAlmostEqual(m["brier"], (3 * 0.16 + 0.36) / 4, places=6)

    def test_compare_counts_abstentions_and_uses_the_same_rows(self):
        rows = [{"y": 1, "p_model": 0.7, "p_baseline": 0.5, "class_baseline": 1, "cutoff": "2026-08-01"},
                {"y": 0, "p_model": None, "p_baseline": 0.5, "class_baseline": 1, "cutoff": "2026-08-01"},
                {"y": 0, "p_model": 0.2, "p_baseline": 0.5, "class_baseline": 1, "cutoff": "2026-08-02"}]
        c = fb.compare(rows)
        self.assertEqual((c["n_rows"], c["n_scored"], c["abstained"]), (3, 2, 1))
        self.assertEqual(c["model"]["n"], c["baseline"]["n"])

    def test_bootstrap_is_deterministic(self):
        rng = random.Random(1)
        rows = [{"y": rng.randint(0, 1), "p_model": rng.random(), "p_baseline": 0.5,
                 "class_baseline": 1, "cutoff": f"2026-08-{1 + i % 20:02d}T00:00"} for i in range(80)]
        self.assertEqual(fb.cluster_bootstrap(rows, resamples=200), fb.cluster_bootstrap(rows, resamples=200))


# ==================================================================
# End-to-end reproducibility and honest null results
# ==================================================================

class TestEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = sqlite3.connect(":memory:")
        build_db(cls.conn, n_instruments=12)
        cls.result = fb.run_experiment(cls.conn)

    def test_rerun_produces_an_identical_digest(self):
        again = fb.run_experiment(self.conn)
        self.assertEqual(again["result_digest"], self.result["result_digest"])
        self.assertEqual(fb.digest(again), again["result_digest"])

    def test_digest_changes_when_a_label_changes(self):
        conn = sqlite3.connect(":memory:")
        build_db(conn, n_instruments=12)
        conn.execute("UPDATE research_labels SET value_json = '0.5' WHERE observation_id = "
                     "(SELECT observation_id FROM research_observations "
                     " WHERE information_cutoff >= '2026-08-20' ORDER BY observation_id LIMIT 1)")
        self.assertNotEqual(fb.run_experiment(conn)["result_digest"], self.result["result_digest"])

    def test_every_evaluated_fold_verifies_clean(self):
        evaluated = [f for f in self.result["folds"] if "metrics" in f]
        self.assertTrue(evaluated)
        for f in self.result["folds"]:
            self.assertEqual(f["verification_problems"], [])

    def test_pure_noise_shows_no_advantage(self):
        auc = self.result["all_out_of_sample"]["model"]["roc_auc"]
        self.assertGreater(auc, 0.35)
        self.assertLess(auc, 0.65)

    def test_a_real_signal_is_detected(self):
        conn = sqlite3.connect(":memory:")
        build_db(conn, n_instruments=12, signal=True)
        result = fb.run_experiment(conn)
        self.assertGreater(result["all_out_of_sample"]["model"]["roc_auc"], 0.8)
        self.assertGreater(result["all_out_of_sample"]["brier_skill_vs_baseline"], 0.0)

    def test_no_wall_clock_or_trading_output(self):
        text = json.dumps(self.result, default=str)
        for word in ("order", "allocation", "position_size", "signal_id"):
            self.assertNotIn(f'"{word}', text)

    def test_predictions_belong_to_their_fold_window(self):
        windows = {f["fold"]: f["test_window"] for f in self.result["folds"]}
        for row in self.result["predictions"]:
            start, end = windows[row["fold"]]
            self.assertTrue(start <= row["cutoff"] < end)


class TestScriptSafety(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "synthetic.db")
        conn = sqlite3.connect(self.db)
        build_db(conn, n_instruments=12)
        conn.close()
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
        import run_first_baseline
        self.script = run_first_baseline

    def run_main(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["run_first_baseline.py", *argv]), redirect_stdout(out):
            code = self.script.main()
        return code, out.getvalue()

    def test_unexpected_database_is_refused_by_default(self):
        code, text = self.run_main("--db", self.db)
        self.assertEqual(code, 1)
        self.assertIn("REFUSED", text)

    def test_existing_output_is_never_overwritten(self):
        target = os.path.join(self.dir, "result.json")
        with open(target, "w") as handle:
            handle.write("keep me")
        code, text = self.run_main("--db", self.db, "--allow-unexpected-db", "--out", target)
        self.assertEqual(code, 1)
        with open(target) as handle:
            self.assertEqual(handle.read(), "keep me")

    def test_run_leaves_the_database_byte_identical(self):
        before = fb.sha256_file(self.db)
        target = os.path.join(self.dir, "result.json")
        code, text = self.run_main("--db", self.db, "--allow-unexpected-db", "--out", target)
        self.assertEqual(code, 0, text)
        self.assertEqual(fb.sha256_file(self.db), before)
        with open(target, encoding="utf-8") as handle:
            written = json.load(handle)
        self.assertEqual(written["input"]["sha256"], before)

    def test_read_only_connection_cannot_write(self):
        conn = fb.open_read_only(self.db)
        with self.assertRaises(sqlite3.OperationalError):
            conn.execute("DELETE FROM research_labels")
        conn.close()


if __name__ == "__main__":
    unittest.main()
