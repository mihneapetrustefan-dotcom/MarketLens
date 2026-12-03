"""
tests/outcomes/test_measurement_correctness.py
-------------------------------------------------
Outcome-measurement defects found by the 2026-11-12 transformation audit,
each with the test that fails on the previous code:

  1. One bar cache per (instrument, interval), filled from the FIRST
     subject's cutoff. Subjects arrive newest first, so every older subject
     on the same instrument was measured from the newest subject's date.
  2. An intraday outcome was AVAILABLE as soon as two bars existed, whether
     or not the horizon had elapsed in the data.
  3. "No candle at or after the cutoff" was settled as INSUFFICIENT_DATA
     immediately, so a signal newer than the price cache was never revisited.
  4. The open/closed clock was market-wide: one instrument's late fetch was
     judged by another instrument's fresh bars.

In-memory SQLite only.
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.domain.outcome_models import OutcomeStatus, OutcomeWindow, SubjectKind  # noqa: E402
from src.outcomes.measurement import STALE_SERIES, measure  # noqa: E402
from src.outcomes.pipeline import run, save, series_as_of, suspect_reference_gaps  # noqa: E402
from tests.outcomes.test_pipeline import CUTOFF, PipelineCase  # noqa: E402

T0 = datetime(2026, 9, 1, 14, 30, tzinfo=timezone.utc)


def minute_bars(start, minutes, price=100.0, step=0.01):
    return [{"timestamp": start + timedelta(minutes=i), "open": price + i * step, "high": price + i * step + 0.05,
             "low": price + i * step - 0.05, "close": price + i * step, "adjusted_close": None, "volume": 10}
            for i in range(minutes)]


def measure_intraday(bars, horizon="4h", **clocks):
    return measure(SubjectKind.SIGNAL, "sig", OutcomeWindow.parse(horizon), cutoff=T0, direction="long",
                   bars=bars, interval="1m", **clocks)


class TestEachSubjectIsMeasuredFromItsOwnCutoff(PipelineCase):
    def test_older_subject_on_the_same_instrument_uses_its_own_reference_bar(self):
        self.add_candles(days=60)                          # one bar a day from CUTOFF, price 100, 101, ...
        self.add_signal("sig-old", offset_days=1)
        self.add_signal("sig-new", offset_days=20)         # loaded FIRST (newest cutoff first)
        outcomes, _ = run(self.conn, horizons=("1d",), subject_kinds=(SubjectKind.SIGNAL,))
        by_id = {o.subject_id: o for o in outcomes}
        old, new = by_id["sig-old"], by_id["sig-new"]
        self.assertEqual(old.status, OutcomeStatus.AVAILABLE)
        self.assertEqual(old.reference_at, CUTOFF + timedelta(days=1))      # NOT the newer subject's date
        self.assertEqual(new.reference_at, CUTOFF + timedelta(days=20))
        self.assertAlmostEqual(old.reference_price, 101.0)
        self.assertAlmostEqual(old.simple_return, 102.0 / 101.0 - 1)
        self.assertAlmostEqual(new.simple_return, 121.0 / 120.0 - 1)

    def test_reference_never_drifts_far_from_the_cutoff_and_the_audit_counts_none(self):
        self.add_candles(days=60)
        for index in range(6):
            self.add_signal(f"sig-{index}", offset_days=index * 7)
        outcomes, _ = run(self.conn, horizons=("1d", "5d"), subject_kinds=(SubjectKind.SIGNAL,))
        save(self.conn, outcomes)
        for outcome in outcomes:
            if outcome.status == OutcomeStatus.AVAILABLE:
                self.assertLessEqual(outcome.reference_at - outcome.information_cutoff, timedelta(days=1))
        self.assertEqual(suspect_reference_gaps(self.conn), 0)

    def test_audit_counts_rows_whose_reference_is_far_after_the_cutoff(self):
        self.add_candles(days=60)
        self.add_signal("sig-old", offset_days=1)
        outcomes, _ = run(self.conn, horizons=("1d",), subject_kinds=(SubjectKind.SIGNAL,))
        outcomes[0].reference_at = outcomes[0].information_cutoff + timedelta(days=19)   # the old defect's shape
        save(self.conn, outcomes)
        self.assertEqual(suspect_reference_gaps(self.conn), 1)

    def test_a_subject_newer_than_the_price_cache_is_pending_not_written_off(self):
        self.add_candles(days=10)                          # the cache ends at CUTOFF + 9 days
        self.add_signal("sig-fresh", offset_days=11)       # issued after the newest cached bar
        self.add_signal("sig-old", offset_days=1)
        outcomes, _ = run(self.conn, horizons=("1d",), subject_kinds=(SubjectKind.SIGNAL,))
        by_id = {o.subject_id: o for o in outcomes}
        self.assertEqual(by_id["sig-fresh"].status, OutcomeStatus.PENDING)
        self.assertEqual(by_id["sig-old"].status, OutcomeStatus.AVAILABLE)   # and it does not spread
        save(self.conn, outcomes)
        self.add_candles(days=40)                          # the cache catches up (same bars, extended)
        outcomes, _ = run(self.conn, horizons=("1d",), subject_kinds=(SubjectKind.SIGNAL,))
        fresh = [o for o in outcomes if o.subject_id == "sig-fresh"]
        self.assertEqual([o.status for o in fresh], [OutcomeStatus.AVAILABLE])   # revisited and measured


class TestIntradayHorizonMustElapse(unittest.TestCase):
    def test_two_bars_are_not_a_four_hour_outcome(self):
        bars = minute_bars(T0, 2)                          # the cache ends one minute after the reference
        outcome = measure_intraday(bars, data_as_of=T0 + timedelta(minutes=1),
                                   series_as_of=T0 + timedelta(minutes=1))
        self.assertEqual(outcome.status, OutcomeStatus.PENDING)
        self.assertIsNone(outcome.simple_return)

    def test_complete_window_is_available(self):
        bars = minute_bars(T0, 300)
        outcome = measure_intraday(bars, data_as_of=T0 + timedelta(minutes=299),
                                   series_as_of=T0 + timedelta(minutes=299))
        self.assertEqual(outcome.status, OutcomeStatus.AVAILABLE)
        self.assertEqual(outcome.end_at, T0 + timedelta(hours=4))

    def test_session_that_ends_inside_the_window_has_no_four_hour_return(self):
        bars = minute_bars(T0, 120)                        # trading stops two hours in
        outcome = measure_intraday(bars, data_as_of=T0 + timedelta(days=1),
                                   series_as_of=T0 + timedelta(days=1))
        self.assertEqual(outcome.status, OutcomeStatus.INSUFFICIENT_DATA)
        self.assertIsNone(outcome.simple_return)
        self.assertIn("session", " ".join(outcome.notes))

    def test_single_clock_callers_also_wait_for_the_horizon(self):
        bars = minute_bars(T0, 2)
        self.assertEqual(measure_intraday(bars, data_as_of=T0 + timedelta(minutes=1)).status,
                         OutcomeStatus.PENDING)
        self.assertEqual(measure_intraday(bars, data_as_of=None).status, OutcomeStatus.PENDING)


class TestPerInstrumentClock(unittest.TestCase):
    def test_lagging_series_is_pending_while_the_market_clock_is_merely_ahead(self):
        bars = minute_bars(T0, 30)                         # this instrument's fetch stopped 30 minutes in
        outcome = measure_intraday(bars, data_as_of=T0 + timedelta(days=2),
                                   series_as_of=T0 + timedelta(minutes=29))
        self.assertEqual(outcome.status, OutcomeStatus.PENDING)           # other instruments are ahead

    def test_series_silent_beyond_the_stale_bound_is_given_up(self):
        bars = minute_bars(T0, 30)
        outcome = measure_intraday(bars, data_as_of=T0 + timedelta(hours=4) + STALE_SERIES,
                                   series_as_of=T0 + timedelta(minutes=29))
        self.assertEqual(outcome.status, OutcomeStatus.INSUFFICIENT_DATA)

    def test_no_reference_bar_waits_for_this_instruments_own_data(self):
        late = measure_intraday([], data_as_of=T0 + timedelta(days=6), series_as_of=T0 - timedelta(days=1))
        self.assertEqual(late.status, OutcomeStatus.PENDING)
        gone = measure_intraday([], data_as_of=T0 + timedelta(days=30), series_as_of=T0 - timedelta(days=1))
        self.assertEqual(gone.status, OutcomeStatus.INSUFFICIENT_DATA)


class TestSeriesClock(PipelineCase):
    def test_series_as_of_is_per_instrument(self):
        self.add_candles("i-1", days=30)
        self.add_candles("i-2", days=5)
        self.assertEqual(series_as_of(self.conn, "i-1", "1d"), CUTOFF + timedelta(days=29))
        self.assertEqual(series_as_of(self.conn, "i-2", "1d"), CUTOFF + timedelta(days=4))
        self.assertIsNone(series_as_of(self.conn, "i-none", "1d"))

    def test_lagging_instrument_is_not_judged_by_another_instruments_bars(self):
        self.add_candles("i-1", days=20)                   # the market clock is past the window bound,
                                                           # but not beyond the stale-series allowance
        self.add_candles("i-2", days=3)                    # i-2's daily fetch lags
        self.add_signal("sig-lag", instrument_id="i-2", offset_days=1)
        outcomes, _ = run(self.conn, horizons=("5d",), subject_kinds=(SubjectKind.SIGNAL,))
        self.assertEqual([o.status for o in outcomes], [OutcomeStatus.PENDING])


if __name__ == "__main__":
    unittest.main()
