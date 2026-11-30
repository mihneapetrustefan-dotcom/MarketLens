"""
tests/outcomes/test_outcome_method_v2.py
----------------------------------------------
Outcome methodology `v2` and the immutability of stored measurements.

Each defect of `v1` is shown on `v1` first, then the corrected behaviour
under `v2`, on the same synthetic bars. `v1` rows are never modified.
"""

import os
import sqlite3
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.data_access.outcome_schema import V2_COLUMNS, initialize_outcome_schema  # noqa: E402
from src.domain.outcome_models import (  # noqa: E402
    OUTCOME_METHOD_VERSION, OUTCOME_METHOD_VERSION_PIT, OutcomeStatus, ReferencePriceRule, SubjectKind,
)
from src.outcomes import measurement_v2, pipeline  # noqa: E402
from tests.impact import pit_fixture as fx  # noqa: E402

DAYS = fx.sessions(date(2026, 2, 2), 70)
EVENT = DAYS[30]
V1, V2 = OUTCOME_METHOD_VERSION, OUTCOME_METHOD_VERSION_PIT
HORIZONS = ("1d", "5d", "10d")


def price(index, day=None):
    return 100.0 + index


def bench(index, day=None):
    return 400.0 + index * 0.5


class Case(unittest.TestCase):
    def setUp(self):
        self.conn = fx.new_db()
        self.conn.executescript("""
            CREATE TABLE signals (signal_id TEXT PRIMARY KEY, instrument_id TEXT, direction TEXT,
                status TEXT, strength REAL, confidence REAL, expected_return REAL,
                expected_return_horizon_days REAL, source_information_cutoff TEXT, strategy_id TEXT,
                market_regime TEXT, event_type TEXT, observation_id TEXT, created_at TEXT);
            CREATE TABLE signal_contributions (signal_id TEXT, prediction_id TEXT,
                trained_model_id TEXT, is_abstention INTEGER DEFAULT 0);
            CREATE TABLE trained_models (trained_model_id TEXT PRIMARY KEY, status TEXT,
                label_name TEXT, label_version TEXT, family TEXT, trained_at TEXT);
            CREATE TABLE predictions (prediction_id TEXT PRIMARY KEY, observation_id TEXT,
                predicted_value REAL, predicted_class TEXT, confidence REAL, information_cutoff TEXT,
                trained_model_id TEXT, is_abstention INTEGER DEFAULT 0, predicted_at TEXT);
        """)
        initialize_outcome_schema(self.conn)
        fx.add_bars(self.conn, fx.INSTRUMENT, DAYS, close=price)
        fx.add_bars(self.conn, fx.BENCHMARK, DAYS, close=bench)

    def tearDown(self):
        self.conn.close()

    def model(self, model_id="tm-1", label="d5.abnormal_return", version="v1", status="evaluated",
              family="ridge_regression", trained_at="2026-01-01T00:00:00+00:00"):
        self.conn.execute("INSERT OR REPLACE INTO trained_models VALUES (?,?,?,?,?,?)",
                          (model_id, status, label, version, family, trained_at))

    def prediction(self, prediction_id="p-1", cutoff=None, value=0.02, model_id="tm-1",
                   predicted_at=None, predicted_class=None, observation_id="obs-1",
                   instrument=fx.INSTRUMENT):
        cutoff = cutoff or fx.at(EVENT, 8, 0)
        fx.add_observation(self.conn, observation_id, cutoff, instrument_id=instrument)
        self.conn.execute("INSERT INTO predictions VALUES (?,?,?,?,?,?,?,0,?)",
                          (prediction_id, observation_id, value, predicted_class, 0.6, cutoff.isoformat(),
                           model_id, (predicted_at or cutoff).isoformat()))
        self.conn.commit()

    def signal(self, signal_id="sig-1", cutoff=None, expected=0.01, horizon_days=5,
               models=("tm-1",), direction="long"):
        cutoff = cutoff or fx.at(EVENT, 8, 0)
        self.conn.execute("INSERT INTO signals VALUES (?,?,?,'active',0.5,0.3,?,?,?,'ml','bull','e','o',?)",
                          (signal_id, fx.INSTRUMENT, direction, expected, horizon_days, cutoff.isoformat(),
                           cutoff.isoformat()))
        for model_id in models:
            self.conn.execute("INSERT INTO signal_contributions VALUES (?,?,?,0)",
                              (signal_id, f"p-{model_id}", model_id))
        self.conn.commit()

    def measure(self, method=V2, kinds=(SubjectKind.PREDICTION,), horizons=HORIZONS, rescore=False,
                save=True, reason=None):
        outcomes, report = pipeline.run(self.conn, horizons=horizons, subject_kinds=kinds,
                                        method_version=method, rescore=rescore)
        counts = {}
        if save:
            pipeline.save(self.conn, outcomes, rescore_reason=reason, report=counts)
        return {o.horizon.key: o for o in outcomes}, report, counts

    def stored(self, method, horizon, subject="p-1", columns="status, simple_return, error"):
        return self.conn.execute(
            f"SELECT {columns} FROM outcome_measurements WHERE subject_id = ? AND horizon = ? "
            f"AND method_version = ?", (subject, horizon, method)).fetchone()


class TestReferenceAndHorizon(Case):
    def test_v1_skips_the_session_the_claim_was_made_in(self):
        """THE DEFECT: an 08:00 claim is measured from the NEXT day's close."""
        self.model()
        self.prediction()
        old = self.measure(method=V1)[0]["1d"]
        self.assertEqual(old.reference_price, price(31))               # D+1, not D
        new = self.measure()[0]["1d"]
        self.assertEqual(new.reference_price, price(30))               # the close of the claim's own session
        self.assertEqual(new.end_price, price(31))
        self.assertEqual(new.reference_rule,
                         ReferencePriceRule.FIRST_PUBLISHED_SESSION_CLOSE_AT_OR_AFTER_CUTOFF)

    def test_the_reference_is_the_first_close_at_or_after_the_cutoff(self):
        cases = {fx.at(EVENT, 8, 0): 30, fx.at(EVENT, 11, 0): 30, fx.at(EVENT, 16, 0): 30,
                 fx.at(EVENT, 16, 5): 31, fx.at(EVENT, 19, 0): 31}
        self.model()
        for number, (cutoff, expected) in enumerate(cases.items()):
            self.prediction(f"p-{number}", cutoff=cutoff, observation_id=f"obs-{number}")
        outcomes, _ = pipeline.run(self.conn, horizons=("1d",), subject_kinds=(SubjectKind.PREDICTION,),
                                   method_version=V2)
        by_id = {o.subject_id: o for o in outcomes}
        for number, expected in enumerate(cases.values()):
            self.assertEqual(by_id[f"p-{number}"].reference_price, price(expected), number)
            self.assertGreaterEqual(by_id[f"p-{number}"].reference_at, list(cases)[number])

    def test_a_daily_horizon_is_exactly_N_sessions(self):
        self.model()
        self.prediction()
        for key, outcome in self.measure()[0].items():
            n = int(key[:-1])
            self.assertEqual(outcome.end_price, price(30 + n))
            self.assertEqual(outcome.end_at, fx.CALENDAR.session(DAYS[30 + n]).closes_at)
            self.assertEqual(outcome.bars_observed, n + 1)

    def test_v1_silently_shifts_the_window_over_a_missing_bar_and_v2_does_not(self):
        self.model()
        self.prediction()
        self.conn.execute("DELETE FROM price_candle_cache WHERE instrument_id = ? AND timestamp = ?",
                          (fx.INSTRUMENT, fx.stamp(DAYS[33]).isoformat()))
        old = self.measure(method=V1)[0]["5d"]
        self.assertEqual((old.status, old.end_price), (OutcomeStatus.AVAILABLE, price(37)))   # one session late
        new = self.measure(save=False)[0]["5d"]
        self.assertEqual(new.end_price, price(35))                     # the calendar's 5th session
        self.conn.execute("DELETE FROM price_candle_cache WHERE instrument_id = ? AND timestamp = ?",
                          (fx.INSTRUMENT, fx.stamp(DAYS[35]).isoformat()))
        gone = self.measure(save=False)[0]["5d"]
        self.assertEqual(gone.status, OutcomeStatus.INSUFFICIENT_DATA)
        self.assertIn("neighbouring bar is not substituted", gone.notes[0])
        self.assertIsNone(gone.simple_return)

    def test_excursions_exclude_the_reference_session(self):
        self.model()
        self.prediction()
        self.conn.execute("UPDATE price_candle_cache SET high = 500 WHERE instrument_id = ? AND timestamp = ?",
                          (fx.INSTRUMENT, fx.stamp(EVENT).isoformat()))
        self.assertLess(self.measure(save=False)[0]["5d"].mfe, 0.2)    # the spike preceded the reference close


class TestPendingAndInsufficient(Case):
    def test_a_window_the_data_has_not_reached_is_pending(self):
        self.model()
        self.prediction(cutoff=fx.at(DAYS[-3], 8, 0))
        outcomes = self.measure()[0]
        self.assertEqual(outcomes["1d"].status, OutcomeStatus.AVAILABLE)
        self.assertEqual(outcomes["5d"].status, OutcomeStatus.PENDING)
        self.assertIsNone(outcomes["5d"].simple_return)
        self.assertEqual(self.stored(V2, "5d")[0], "pending")

    def test_a_pending_row_resolves_later_and_is_then_settled(self):
        self.model()
        self.prediction(cutoff=fx.at(DAYS[-3], 8, 0))
        self.measure()
        more = fx.sessions(DAYS[-1], 12)[1:]
        fx.add_bars(self.conn, fx.INSTRUMENT, more, close=lambda i, d: 200.0 + i)
        fx.add_bars(self.conn, fx.BENCHMARK, more, close=lambda i, d: 500.0 + i)
        _, report, counts = self.measure()
        self.assertEqual(self.stored(V2, "5d")[0], "available")
        self.assertEqual(report.skipped_existing, 1)                   # the 1d row was already settled

    def test_each_instrument_has_its_own_clock(self):
        other = "us_and_intl-lagging"
        fx.add_bars(self.conn, other, DAYS[:32], close=price)          # its fetch stopped early
        self.model()
        self.prediction("p-lag", observation_id="obs-lag", instrument=other)
        outcome = pipeline.run(self.conn, horizons=("5d",), subject_kinds=(SubjectKind.PREDICTION,),
                               method_version=V2)[0][0]
        self.assertEqual(outcome.status, OutcomeStatus.INSUFFICIENT_DATA)      # the market is weeks past it
        self.assertIn("stopped before it", outcome.notes[0])

    def test_a_venue_without_a_close_rule_is_not_measured(self):
        fx.add_bars(self.conn, "bvb-snp", DAYS, close=price)
        self.model()
        self.prediction("p-bvb", observation_id="obs-bvb", instrument="bvb-snp")
        outcome = pipeline.run(self.conn, horizons=("1d",), subject_kinds=(SubjectKind.PREDICTION,),
                               method_version=V2)[0][0]
        self.assertEqual(outcome.status, OutcomeStatus.INSUFFICIENT_DATA)
        self.assertIn("no verified close-time rule", outcome.notes[0])

    def test_a_bar_fetched_before_its_close_is_not_used(self):
        fx.add_bars(self.conn, fx.INSTRUMENT, [DAYS[31]], close=999.0, fetched_at=fx.at(DAYS[31], 11, 0))
        self.model()
        self.prediction()
        outcome = self.measure(save=False)[0]["1d"]
        self.assertEqual(outcome.status, OutcomeStatus.INSUFFICIENT_DATA)
        self.assertIn("partial-session snapshot", outcome.notes[0])


class TestBenchmarkLeg(Case):
    def test_the_benchmark_is_measured_over_the_same_two_sessions(self):
        self.model()
        self.prediction()
        outcome = self.measure()[0]["5d"]
        raw = price(35) / price(30) - 1
        market = bench(35) / bench(30) - 1
        self.assertAlmostEqual(outcome.simple_return, raw, places=9)
        self.assertAlmostEqual(outcome.benchmark_return, market, places=9)
        self.assertAlmostEqual(outcome.abnormal_return, raw - market, places=9)

    def test_a_missing_benchmark_bar_gives_no_abnormal_return_not_a_shifted_one(self):
        self.conn.execute("DELETE FROM price_candle_cache WHERE instrument_id = ? AND timestamp = ?",
                          (fx.BENCHMARK, fx.stamp(DAYS[35]).isoformat()))
        self.model()
        self.prediction()
        outcome = self.measure(save=False)[0]["5d"]
        self.assertEqual(outcome.status, OutcomeStatus.AVAILABLE)
        self.assertIsNone(outcome.abnormal_return)
        self.assertIsNone(outcome.error)                               # an abnormal forecast cannot be scored


class TestForecastHorizon(Case):
    def test_v1_scores_one_forecast_against_every_horizon(self):
        """THE DEFECT: a five-day forecast 'scored' on 1d and 10d."""
        self.model()
        self.prediction()
        outcomes = self.measure(method=V1)[0]
        self.assertTrue(all(o.error is not None for o in outcomes.values()))

    def test_a_forecast_is_scored_only_on_its_own_horizon(self):
        self.model(label="d5.abnormal_return")
        self.prediction(value=0.02)
        outcomes, report, _ = self.measure()
        self.assertIsNone(outcomes["1d"].error)
        self.assertIsNone(outcomes["10d"].error)
        self.assertIsNone(outcomes["1d"].expected_return)
        self.assertIsNotNone(outcomes["5d"].error)
        self.assertEqual(report.forecasts_scored, 1)
        for outcome in outcomes.values():
            self.assertEqual((outcome.forecast_horizon, outcome.forecast_target), ("5d", "abnormal_return"))
        self.assertIsNone(self.stored(V2, "1d")[2])

    def test_an_abnormal_forecast_is_scored_against_the_abnormal_return(self):
        self.model(label="d5.abnormal_return")
        self.prediction(value=0.02)
        outcome = self.measure()[0]["5d"]
        self.assertAlmostEqual(outcome.forecast_realized, outcome.abnormal_return, places=9)
        self.assertAlmostEqual(outcome.error, outcome.abnormal_return - 0.02, places=9)
        self.assertIn("outcome window", outcome.error_basis)

    def test_a_point_in_time_forecast_is_scored_on_the_labels_own_sessions(self):
        self.model(label="d5.abnormal_return", version="pit-session-v1")
        self.prediction(value=0.02)
        outcome = self.measure()[0]["5d"]
        label_raw = price(35) / price(29) - 1                          # base close D-1 -> close R5
        label_market = bench(35) / bench(29) - 1
        self.assertAlmostEqual(outcome.forecast_realized, label_raw - label_market, places=6)
        self.assertIn("label-aligned: pit-session-v1 d5 abnormal_return", outcome.error_basis)
        self.assertNotAlmostEqual(outcome.forecast_realized, outcome.abnormal_return, places=6)

    def test_a_point_in_time_forecast_with_no_resolvable_label_is_not_scored(self):
        self.model(version="pit-session-v1")
        self.prediction(cutoff=fx.at(EVENT, 11, 0))                    # during the session
        outcome = self.measure(save=False)[0]["5d"]
        self.assertEqual(outcome.status, OutcomeStatus.AVAILABLE)      # the outcome itself is measurable
        self.assertIsNone(outcome.error)
        self.assertIn("not scored", outcome.error_basis)

    def test_a_probability_is_never_scored_as_a_return_and_reads_its_direction_from_its_class(self):
        self.model(family="logistic_regression")
        self.prediction(value=0.3, predicted_class="down")
        outcome = self.measure(save=False)[0]["5d"]
        self.assertEqual(outcome.expected_direction, "short")          # 0.3 > 0 used to read as 'long'
        self.assertIsNone(outcome.error)
        self.assertIsNone(outcome.expected_return)
        self.assertIn("probability forecast", outcome.error_basis)

    def test_a_signal_is_scored_on_the_horizon_it_states(self):
        self.model(label="d5.abnormal_return")
        self.signal(horizon_days=5)
        outcomes = self.measure(kinds=(SubjectKind.SIGNAL,))[0]
        self.assertIsNotNone(outcomes["5d"].error)
        self.assertIsNone(outcomes["1d"].error)


class TestModelAttribution(Case):
    def test_attribution_does_not_depend_on_row_order(self):
        for order in (("tm-a", "tm-b", "tm-c"), ("tm-c", "tm-b", "tm-a")):
            self.conn.executescript("DELETE FROM signals; DELETE FROM signal_contributions; "
                                    "DELETE FROM trained_models;")
            self.model("tm-a", status="active", trained_at="2026-03-01T00:00:00+00:00")
            self.model("tm-b", status="evaluated", trained_at="2026-02-01T00:00:00+00:00")
            self.model("tm-c", status="evaluated", trained_at="2026-04-01T00:00:00+00:00")
            self.signal(models=order)
            subject = pipeline.load_signal_subjects(self.conn)[0]
            self.assertEqual(subject["trained_model_id"], "tm-c")      # weakest status, then newest
            self.assertEqual(subject["contributing_models"], ["tm-a", "tm-b", "tm-c"])

    def test_an_abstaining_model_is_never_the_attributed_one(self):
        self.model("tm-a", status="active")
        self.model("tm-b", status="evaluated")
        self.signal(models=("tm-a", "tm-b"))
        self.conn.execute("UPDATE signal_contributions SET is_abstention = 1 WHERE trained_model_id = 'tm-b'")
        self.assertEqual(pipeline.load_signal_subjects(self.conn)[0]["trained_model_id"], "tm-a")

    def test_each_prediction_carries_the_label_of_the_model_that_made_it(self):
        self.model("tm-1", label="d1.abnormal_return")
        self.model("tm-5", label="d5.raw_return")
        self.prediction("p-1", model_id="tm-1")
        self.prediction("p-5", model_id="tm-5", observation_id="obs-5")
        outcomes, _ = pipeline.run(self.conn, horizons=HORIZONS, subject_kinds=(SubjectKind.PREDICTION,),
                                   method_version=V2)
        scored = {(o.subject_id, o.horizon.key, o.forecast_target) for o in outcomes if o.error is not None}
        self.assertEqual(scored, {("p-1", "1d", "abnormal_return"), ("p-5", "5d", "raw_return")})
        self.assertEqual({o.trained_model_id for o in outcomes if o.subject_id == "p-5"}, {"tm-5"})


class TestImmutability(Case):
    def setUp(self):
        super().setUp()
        self.model()
        self.prediction()

    def all_rows(self, method):
        return self.conn.execute("SELECT * FROM outcome_measurements WHERE method_version = ? "
                                 "ORDER BY subject_id, horizon", (method,)).fetchall()

    def test_v2_is_written_beside_v1_and_v1_is_untouched(self):
        self.measure(method=V1)
        before = self.all_rows(V1)
        self.measure(method=V2)
        self.assertEqual(self.all_rows(V1), before)
        self.assertEqual(len(self.all_rows(V2)), len(before))
        self.assertNotEqual(self.stored(V1, "1d")[1], None)
        self.assertNotEqual(self.stored(V1, "5d")[1], self.stored(V2, "5d")[1])   # different meaning

    def test_rescoring_never_overwrites_a_settled_v1_measurement(self):
        self.measure(method=V1)
        before = self.all_rows(V1)
        self.conn.execute("UPDATE price_candle_cache SET close = 300, adjusted_close = 300 "
                          "WHERE instrument_id = ? AND timestamp > ?",
                          (fx.INSTRUMENT, fx.stamp(DAYS[31]).isoformat()))   # a "data correction"
        _, _, counts = self.measure(method=V1, rescore=True, reason="vendor restated closes")
        self.assertEqual(self.all_rows(V1), before)                    # byte for byte
        self.assertEqual(counts["written"], 0)
        self.assertEqual(counts["revisions"], counts["preserved"])
        self.assertGreater(counts["revisions"], 0)

    def test_a_recomputed_result_is_kept_apart_and_labelled(self):
        self.measure(method=V2)
        original = self.stored(V2, "5d", columns="simple_return, measurement_origin, computed_at")
        self.conn.execute("UPDATE price_candle_cache SET close = 300, adjusted_close = 300 "
                          "WHERE instrument_id = ? AND timestamp = ?",
                          (fx.INSTRUMENT, fx.stamp(DAYS[35]).isoformat()))
        self.measure(method=V2, rescore=True, reason="restated close")
        self.assertEqual(self.stored(V2, "5d", columns="simple_return, measurement_origin, computed_at"),
                         original)
        revision = self.conn.execute(
            "SELECT revision, measurement_origin, reason, simple_return, original_simple_return, "
            "original_status FROM outcome_measurement_revisions WHERE horizon = '5d'").fetchone()
        self.assertEqual(revision[:3], (1, "recomputed", "restated close"))
        self.assertAlmostEqual(revision[3], 300.0 / price(30) - 1)
        self.assertEqual(revision[4:], (original[0], "available"))
        self.assertEqual(original[1], "original")
        self.measure(method=V2, rescore=True, reason="again")          # revisions are numbered, not replaced
        self.assertEqual(self.conn.execute("SELECT MAX(revision), COUNT(*) FROM "
                                           "outcome_measurement_revisions WHERE horizon = '5d'").fetchone(),
                         (2, 2))

    def test_an_identical_recomputation_writes_nothing(self):
        self.measure(method=V2)
        before = self.all_rows(V2)
        _, _, counts = self.measure(method=V2, rescore=True)
        self.assertEqual((counts["written"], counts["revisions"]), (0, 0))
        self.assertEqual(counts["confirmed"], len(before))
        self.assertEqual(self.all_rows(V2), before)

    def test_the_five_states_are_distinguishable(self):
        """Original, new methodology, recomputed, pending, insufficient."""
        self.prediction("p-late", cutoff=fx.at(DAYS[-3], 8, 0), observation_id="obs-late")
        fx.add_bars(self.conn, "bvb-snp", DAYS, close=price)
        self.prediction("p-bvb", observation_id="obs-bvb", instrument="bvb-snp")
        self.measure(method=V1)
        self.measure(method=V2)
        self.conn.execute("UPDATE price_candle_cache SET close = 300, adjusted_close = 300 "
                          "WHERE instrument_id = ? AND timestamp = ?",
                          (fx.INSTRUMENT, fx.stamp(DAYS[35]).isoformat()))
        self.measure(method=V2, rescore=True, reason="restated")
        states = {(row[0], row[1], row[2]) for row in self.conn.execute(
            "SELECT method_version, measurement_origin, status FROM outcome_measurements")}
        self.assertIn(("v1", "original", "available"), states)         # original
        self.assertIn(("v2", "original", "available"), states)         # new methodology
        self.assertIn(("v2", "original", "pending"), states)           # pending
        self.assertIn(("v2", "original", "insufficient_data"), states)  # insufficient evidence
        self.assertEqual(self.conn.execute("SELECT DISTINCT measurement_origin FROM "
                                           "outcome_measurement_revisions").fetchall(), [("recomputed",)])


class TestReproducibility(Case):
    def test_the_same_inputs_reproduce_the_same_measurement_and_digest(self):
        self.model(version="pit-session-v1")
        self.prediction()
        first = self.measure(save=False)[0]
        second = self.measure(save=False)[0]
        for key in HORIZONS:
            a, b = pipeline._row(first[key]), pipeline._row(second[key])
            names = pipeline._MEASUREMENT_COLUMNS
            volatile = names.index("computed_at")
            self.assertEqual(a[:volatile] + a[volatile + 1:], b[:volatile] + b[volatile + 1:])
            self.assertEqual(len(first[key].inputs_digest), 64)

    def test_a_changed_price_changes_the_digest(self):
        self.model()
        self.prediction()
        before = self.measure(save=False)[0]["5d"].inputs_digest
        self.conn.execute("UPDATE price_candle_cache SET close = 300, adjusted_close = 300 "
                          "WHERE instrument_id = ? AND timestamp = ?",
                          (fx.INSTRUMENT, fx.stamp(DAYS[35]).isoformat()))
        self.assertNotEqual(self.measure(save=False)[0]["5d"].inputs_digest, before)

    def test_when_the_claim_was_made_is_recorded(self):
        self.model()
        self.prediction("p-early", predicted_at=fx.at(EVENT, 9, 0))
        self.prediction("p-late", predicted_at=fx.at(DAYS[50], 9, 0), observation_id="obs-late")
        outcomes, _ = pipeline.run(self.conn, horizons=("5d",), subject_kinds=(SubjectKind.PREDICTION,),
                                   method_version=V2)
        timing = {o.subject_id: o.decision_timing for o in outcomes}
        self.assertEqual(timing, {"p-early": "before_window", "p-late": "after_window"})


class TestSchema(unittest.TestCase):
    def test_the_v2_columns_are_added_to_an_existing_v1_table_without_touching_its_rows(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("""CREATE TABLE outcome_measurements (subject_kind TEXT NOT NULL, subject_id TEXT NOT NULL,
            horizon TEXT NOT NULL, method_version TEXT NOT NULL, horizon_value REAL NOT NULL,
            horizon_unit TEXT NOT NULL, status TEXT NOT NULL, information_cutoff TEXT, window_start TEXT,
            window_end TEXT, reference_price REAL, reference_at TEXT, reference_rule TEXT NOT NULL,
            end_price REAL, end_at TEXT, simple_return REAL, log_return REAL, mfe REAL, mae REAL,
            mfe_at TEXT, mae_at TEXT, time_to_mfe_seconds REAL, time_to_mae_seconds REAL,
            expected_direction TEXT NOT NULL DEFAULT '', realized_direction TEXT,
            direction_result TEXT NOT NULL, expected_return REAL, error REAL, absolute_error REAL,
            data_source TEXT NOT NULL DEFAULT '', data_interval TEXT NOT NULL DEFAULT '',
            bars_observed INTEGER NOT NULL DEFAULT 0, data_as_of TEXT, instrument_id TEXT NOT NULL DEFAULT '',
            trained_model_id TEXT, model_status TEXT, strategy_id TEXT, market_regime TEXT, event_type TEXT,
            confidence REAL, strength REAL, signal_status TEXT, notes_json TEXT NOT NULL DEFAULT '[]',
            computed_at TEXT NOT NULL, PRIMARY KEY (subject_kind, subject_id, horizon, method_version))""")
        conn.execute("INSERT INTO outcome_measurements (subject_kind, subject_id, horizon, method_version, "
                     "horizon_value, horizon_unit, status, reference_rule, direction_result, simple_return, "
                     "computed_at) VALUES ('signal','s','5d','v1',5,'d','available','r','hit',0.0123,'t')")
        before = conn.execute("SELECT subject_id, simple_return, computed_at FROM outcome_measurements").fetchall()
        initialize_outcome_schema(conn)
        initialize_outcome_schema(conn)                                 # idempotent
        columns = {row[1] for row in conn.execute("PRAGMA table_info(outcome_measurements)")}
        self.assertTrue({name for name, _ in V2_COLUMNS} <= columns)
        self.assertEqual(conn.execute("SELECT subject_id, simple_return, computed_at FROM outcome_measurements"
                                      ).fetchall(), before)
        self.assertEqual(conn.execute("SELECT measurement_origin, abnormal_return FROM outcome_measurements"
                                      ).fetchone(), ("original", None))
        conn.close()

    def test_method_version_routing(self):
        self.assertTrue(measurement_v2.uses_pit_method("v2"))
        self.assertTrue(measurement_v2.uses_pit_method("v2.1"))
        self.assertFalse(measurement_v2.uses_pit_method("v1"))
        self.assertFalse(measurement_v2.uses_pit_method("v20"))


if __name__ == "__main__":
    unittest.main()
