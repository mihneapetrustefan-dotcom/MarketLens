"""
tests/impact/test_pit_study.py
------------------------------------
The point-in-time event study (`pit-study-v1`) against the legacy engine.

Each defect of the legacy study is shown on the legacy code first, then
the corrected behaviour on the same bars. Synthetic bars only.
"""

import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.impact import pit_study  # noqa: E402
from src.impact.engine import Candle, EventStudyEngine  # noqa: E402
from src.impact.session_labels import (  # noqa: E402
    EXCLUDE_DURING_SESSION, EXCLUDE_NO_BASE_BAR, EXCLUDE_NOT_US_EQUITY_CRYPTO,
    EXCLUDE_NOT_US_EQUITY_OTHER, LABEL_DEFINITION,
)
from src.marketdata.candle_availability import CLOSE_DISSEMINATION_MARGIN  # noqa: E402
from src.marketdata.price_basis import EXCLUDE_BASIS_BREAK, PriceBasisGuard  # noqa: E402
from tests.impact import pit_fixture as fx  # noqa: E402

DAYS = fx.sessions(date(2026, 2, 2), 70)          # 70 NYSE sessions
EVENT = DAYS[40]                                  # the "event day" D
PREVIOUS = DAYS[39]


def price(index, day):
    """A slow ramp, so every session has a distinct close."""
    return 100.0 + index


def series(conn, instrument=fx.INSTRUMENT):
    return pit_study.Series(instrument, pit_study.load_daily(conn, instrument))


def study(conn, cutoff, instrument=fx.INSTRUMENT, guard=None):
    return pit_study.build_study("obs-1", "ev-1", cutoff, series(conn, instrument),
                                 series(conn, fx.BENCHMARK), guard)


def legacy(conn, cutoff, instrument=fx.INSTRUMENT):
    def candles(iid):
        return [Candle(timestamp=b.stamp, open_=b.open, close=b.close, adjusted_close=b.adjusted_close,
                       volume=b.volume) for b in pit_study.load_daily(conn, iid)]
    own = candles(instrument)
    return EventStudyEngine().build_study(
        event_id="ev-1", instrument_id=instrument, candles=own, publication_time=cutoff,
        benchmark_id=fx.BENCHMARK, benchmark_candles=candles(fx.BENCHMARK),
        session_timestamps=[c.timestamp for c in own])


class Base(unittest.TestCase):
    def setUp(self):
        self.conn = fx.new_db()
        fx.add_bars(self.conn, fx.INSTRUMENT, DAYS, close=price)
        fx.add_bars(self.conn, fx.BENCHMARK, DAYS, close=lambda i, d: 400.0 + i * 0.5)

    def tearDown(self):
        self.conn.close()

    def window(self, result, name="d1"):
        return next(w for w in result.windows if w.window_name == name)


class TestBasePrice(Base):
    def test_legacy_takes_the_event_days_own_close_for_an_intraday_event(self):
        """THE DEFECT: at 11:00 the 16:00 close of the same day is the 'price before'."""
        cutoff = fx.at(EVENT, 11, 0)
        before = float(legacy(self.conn, cutoff).returns["d1"].price_before)
        self.assertEqual(before, price(40, EVENT))            # the event day's close: the future

    def test_an_intraday_event_gets_no_label_instead_of_a_future_close(self):
        result = study(self.conn, fx.at(EVENT, 11, 0))
        for window in result.windows:
            self.assertEqual(window.status, pit_study.STATUS_EXCLUDED)
            self.assertEqual(window.exclusion_reason, EXCLUDE_DURING_SESSION)
            self.assertIsNone(pit_study.label_row(result, window, "t")[14])     # no base price stored

    def test_a_pre_market_event_starts_from_the_previous_close(self):
        cutoff = fx.at(EVENT, 8, 0)
        self.assertEqual(float(legacy(self.conn, cutoff).returns["d1"].price_before), price(40, EVENT))
        label = self.window(study(self.conn, cutoff)).label
        self.assertEqual(label.reaction_session, EVENT)
        self.assertEqual(label.base_session, PREVIOUS)
        self.assertEqual(label.instrument_base_price, price(39, PREVIOUS))
        self.assertLessEqual(label.instrument_base_available_at, cutoff)        # published before the cutoff

    def test_an_after_close_event_reacts_in_the_next_session(self):
        label = self.window(study(self.conn, fx.at(EVENT, 17, 0))).label
        self.assertEqual(label.base_session, EVENT)
        self.assertEqual(label.reaction_session, DAYS[41])

    def test_the_close_dissemination_margin_is_not_treated_as_after_the_close(self):
        result = study(self.conn, fx.at(EVENT, 16, 5))
        self.assertEqual(self.window(result).exclusion_reason, EXCLUDE_DURING_SESSION)
        just_published = fx.at(EVENT, 16, 0) + CLOSE_DISSEMINATION_MARGIN
        self.assertEqual(self.window(study(self.conn, just_published)).label.base_session, EVENT)

    def test_a_weekend_or_holiday_cutoff_reacts_in_the_next_session(self):
        saturday = next(d for d in (EVENT + timedelta(days=n) for n in range(1, 8)) if d.weekday() == 5)
        label = self.window(study(self.conn, fx.at(saturday, 12, 0))).label
        self.assertEqual(label.reaction_session, fx.sessions(saturday, 1)[0])
        self.assertEqual(label.base_session, max(d for d in DAYS if d < saturday))
        holiday = next(d for d in (date(2026, 3, 30) + timedelta(days=n) for n in range(20))
                       if d.weekday() < 5 and not fx.CALENDAR.session(d).is_trading_day)
        label = self.window(study(self.conn, fx.at(holiday, 12, 0))).label
        self.assertEqual(label.reaction_session, fx.sessions(holiday, 1)[0])


class TestSessionCount(Base):
    def test_dN_ends_exactly_N_sessions_after_the_reaction_session_for_every_cutoff(self):
        cutoffs = {"pre_market": fx.at(EVENT, 8, 0), "after_close": fx.at(EVENT, 18, 0),
                   "overnight": fx.at(EVENT, 2, 0), "weekend": fx.at(EVENT + timedelta(days=(5 - EVENT.weekday()) % 7 or 7), 10)}
        for name, cutoff in cutoffs.items():
            result = study(self.conn, cutoff)
            for window in result.windows:
                with self.subTest(cutoff=name, window=window.window_name):
                    label, n = window.label, window.sessions_after_reaction
                    after_reaction = [d for d in DAYS if label.reaction_session < d <= label.outcome_session]
                    self.assertEqual(len(after_reaction), n)
                    self.assertEqual(window.sessions_in_interval, n + 1)
                    self.assertEqual(label.outcome_session, fx.sessions(label.reaction_session, n + 1)[n])
                    self.assertEqual(window.window_name, f"d{n}")

    def test_legacy_dN_ends_one_session_later_for_a_pre_market_event(self):
        """THE DEFECT: two horizons under one name."""
        pre = legacy(self.conn, fx.at(EVENT, 8, 0)).returns["d1"]
        self.assertEqual(float(pre.price_after), price(42, DAYS[42]))         # reaction session D + 2
        corrected = self.window(study(self.conn, fx.at(EVENT, 8, 0))).label
        self.assertEqual(corrected.outcome_session, DAYS[41])                 # reaction session D + 1

    def test_d20_is_not_a_scheduled_window(self):
        self.assertEqual([name for name, _ in pit_study.SCHEDULED_WINDOWS], ["d1", "d3", "d5", "d10"])


class TestPreEventBaseline(Base):
    def setUp(self):
        self.conn = fx.new_db()
        # Flat at 100 with a tiny wiggle; the event day jumps 50% on ten times the volume.
        closes = [100.0 + (0.1 if i % 2 else 0.0) for i in range(len(DAYS))]
        closes[40] = 150.0
        fx.add_bars(self.conn, fx.INSTRUMENT, DAYS, close=closes,
                    volume=lambda i, d: 10_000_000 if i == 40 else 1_000_000)
        fx.add_bars(self.conn, fx.BENCHMARK, DAYS, close=400.0)
        self.cutoff = fx.at(EVENT, 8, 0)

    def test_legacy_baselines_contain_the_event_session(self):
        """THE DEFECT: the 'pre-event' statistics already contain the reaction."""
        old = legacy(self.conn, self.cutoff)
        self.assertGreater(old.volatility["overall"].pre_volatility, 0.05)
        self.assertGreater(next(iter(old.volume.values())).baseline_mean_volume, 1_150_000)

    def test_pre_event_volatility_and_volume_exclude_the_event_session(self):
        baseline = study(self.conn, self.cutoff).baseline
        self.assertTrue(baseline.eligible)
        self.assertEqual(baseline.latest_session, PREVIOUS)
        self.assertLess(baseline.pre_volatility, 0.002)
        self.assertEqual(baseline.baseline_mean_volume, 1_000_000)
        self.assertEqual(baseline.stamp_known_held_back, 1)                   # the event day's bar
        self.assertLessEqual(baseline.latest_close_available_at, self.cutoff)

    def test_the_previous_days_volume_is_withheld_until_extended_hours_end(self):
        early = pit_study.pre_event_baseline(series(self.conn), fx.at(EVENT, 17, 0))    # volume of D not yet complete
        late = pit_study.pre_event_baseline(series(self.conn), fx.at(EVENT, 21, 0))
        self.assertEqual(early.volume_sessions + 1, late.volume_sessions)
        self.assertEqual(early.baseline_mean_volume, 1_000_000)
        self.assertGreater(late.baseline_mean_volume, 1_000_000)

    def test_reaction_volume_is_an_outcome_with_its_own_availability_time(self):
        baseline = study(self.conn, self.cutoff).baseline
        self.assertEqual(baseline.reaction_session, EVENT)
        self.assertEqual(baseline.reaction_volume, 10_000_000)
        self.assertEqual(baseline.relative_volume, 10.0)
        self.assertGreater(baseline.reaction_volume_available_at, fx.at(EVENT, 20, 0))

    def test_too_little_history_is_ineligible_not_estimated(self):
        baseline = pit_study.pre_event_baseline(series(self.conn), fx.at(DAYS[10], 8, 0))
        self.assertFalse(baseline.eligible)
        self.assertIsNone(baseline.pre_volatility)
        self.assertIn("insufficient point-in-time history", baseline.reason)


class TestFailClosed(Base):
    def test_a_venue_without_a_verified_close_rule_gets_no_label_and_no_baseline(self):
        for instrument, reason in (("bvb-snp", EXCLUDE_NOT_US_EQUITY_OTHER),
                                   ("crypto-btc", EXCLUDE_NOT_US_EQUITY_CRYPTO)):
            fx.add_bars(self.conn, instrument, DAYS, close=price)
            result = study(self.conn, fx.at(EVENT, 8, 0), instrument=instrument)
            self.assertFalse(result.baseline.eligible)
            for window in result.windows:
                self.assertEqual((window.status, window.exclusion_reason),
                                 (pit_study.STATUS_EXCLUDED, reason))

    def test_a_missing_base_bar_is_excluded_never_replaced_by_a_neighbour(self):
        self.conn.execute("DELETE FROM price_candle_cache WHERE instrument_id = ? AND timestamp = ?",
                          (fx.INSTRUMENT, fx.stamp(PREVIOUS).isoformat()))
        window = self.window(study(self.conn, fx.at(EVENT, 8, 0)))
        self.assertEqual((window.status, window.exclusion_reason),
                         (pit_study.STATUS_EXCLUDED, EXCLUDE_NO_BASE_BAR))
        self.assertIsNone(window.label.raw_return)

    def test_a_bar_fetched_before_its_close_is_not_an_official_close(self):
        """A mid-session fetch stores a partial bar, and the cache never overwrites it."""
        fx.add_bars(self.conn, fx.INSTRUMENT, [DAYS[41]], close=999.0, fetched_at=fx.at(DAYS[41], 11, 0))
        window = self.window(study(self.conn, fx.at(EVENT, 8, 0)))
        self.assertEqual((window.status, window.exclusion_reason),
                         (pit_study.STATUS_EXCLUDED, pit_study.EXCLUDE_BAR_NOT_FINAL))
        self.assertEqual(float(legacy(self.conn, fx.at(EVENT, 18, 0)).returns["d1"].price_after),
                         price(42, DAYS[42]))                      # legacy has no such check at all
        self.assertIn(DAYS[41], series(self.conn).not_final)

    def test_prices_from_two_split_vintages_are_never_combined(self):
        fx.add_bars(self.conn, fx.INSTRUMENT, DAYS[41:], close=lambda i, d: 50.0,
                    fetched_at=lambda i, d: fx.at(DAYS[-1], 23, 30))
        fx.record_break(self.conn, fx.INSTRUMENT, fx.at(DAYS[-1], 23, 15))
        guard = PriceBasisGuard(self.conn)
        window = self.window(study(self.conn, fx.at(EVENT, 8, 0), guard=guard))
        self.assertEqual((window.status, window.exclusion_reason),
                         (pit_study.STATUS_EXCLUDED, EXCLUDE_BASIS_BREAK))
        unguarded = self.window(study(self.conn, fx.at(EVENT, 8, 0)))
        self.assertLess(unguarded.label.raw_return, -0.4)          # the fabricated move the guard stops


class TestResolution(Base):
    def test_resolution_time_is_the_publication_of_the_outcome_close(self):
        cutoff = fx.at(EVENT, 8, 0)
        for window in study(self.conn, cutoff).windows:
            label = window.label
            close_time = fx.CALENDAR.session(label.outcome_session).closes_at
            self.assertEqual(window.resolved_at, close_time + CLOSE_DISSEMINATION_MARGIN)
            self.assertGreater(window.resolved_at, cutoff)
            self.assertLessEqual(label.instrument_base_available_at, cutoff)
            self.assertEqual(label.benchmark_outcome_available_at, window.resolved_at)

    def test_the_benchmark_leg_uses_exactly_the_same_two_sessions(self):
        label = self.window(study(self.conn, fx.at(EVENT, 8, 0)), "d5").label
        raw = price(45, None) / price(39, None) - 1
        bench = (400.0 + 45 * 0.5) / (400.0 + 39 * 0.5) - 1
        self.assertAlmostEqual(label.raw_return, raw, places=6)
        self.assertAlmostEqual(label.benchmark_return, bench, places=6)
        self.assertAlmostEqual(label.abnormal_return, raw - bench, places=6)

    def test_an_outcome_session_not_yet_in_the_data_is_pending(self):
        cutoff = fx.at(DAYS[-3], 8, 0)                             # d1 resolves, d3..d10 cannot yet
        result = study(self.conn, cutoff)
        self.assertEqual(self.window(result, "d1").status, pit_study.STATUS_RESOLVED)
        for name in ("d3", "d5", "d10"):
            window = self.window(result, name)
            self.assertEqual(window.status, pit_study.STATUS_PENDING)
            self.assertIsNone(window.resolved_at)
            self.assertIsNone(pit_study.label_row(result, window, "t")[22])     # no return stored

    def test_a_series_that_stopped_is_excluded_once_the_other_leg_has_moved_on(self):
        self.conn.execute("DELETE FROM price_candle_cache WHERE instrument_id = ? AND timestamp > ?",
                          (fx.INSTRUMENT, fx.stamp(DAYS[41]).isoformat()))
        window = self.window(study(self.conn, fx.at(EVENT, 8, 0)), "d3")
        self.assertEqual(window.status, pit_study.STATUS_EXCLUDED)
        self.assertIn("the series ends at", window.exclusion_reason)

    def test_the_open_to_close_measure_starts_at_the_reaction_open(self):
        fx.add_bars(self.conn, fx.INSTRUMENT, [EVENT], close=price(40, EVENT), open_=120.0)
        window = self.window(study(self.conn, fx.at(EVENT, 8, 0)))
        self.assertEqual(window.reaction_open_price, 120.0)
        self.assertAlmostEqual(window.open_to_close_return, price(41, None) / 120.0 - 1, places=6)

    def test_the_same_inputs_give_the_same_digest(self):
        first = study(self.conn, fx.at(EVENT, 8, 0))
        second = study(self.conn, fx.at(EVENT, 8, 0))
        self.assertEqual([w.inputs_digest for w in first.windows], [w.inputs_digest for w in second.windows])
        self.assertTrue(all(len(w.inputs_digest) == 64 for w in first.windows))


class TestCutoffCategory(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(pit_study.cutoff_category(fx.at(EVENT, 8, 0)), "pre_market")
        self.assertEqual(pit_study.cutoff_category(fx.at(EVENT, 11, 0)), "regular_hours")
        self.assertEqual(pit_study.cutoff_category(fx.at(EVENT, 16, 5)), "close_margin")
        self.assertEqual(pit_study.cutoff_category(fx.at(EVENT, 17, 0)), "after_close")
        self.assertEqual(pit_study.LEGACY_LEAK_CATEGORIES, ("pre_market", "regular_hours", "close_margin"))


class TestDefinitionIdentity(unittest.TestCase):
    def test_the_label_definition_is_the_existing_one(self):
        self.assertEqual(LABEL_DEFINITION, "pit-session-v1")
        self.assertEqual(pit_study.METHODOLOGY["label_definition"], "pit-session-v1")
        self.assertEqual(pit_study.METHODOLOGY["windows"]["d5"],
                         {"sessions_after_reaction": 5, "sessions_in_interval": 6})


if __name__ == "__main__":
    unittest.main()
