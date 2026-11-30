"""
tests/marketdata/test_price_basis.py
------------------------------------------
Split-adjustment vintages (`price-basis-v1`): detection, the read-side
guard, and the cache write path that no longer mixes two bases.

No network: the price provider is a test double.
"""

import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import scripts.cache_price_candles as cache  # noqa: E402
from src.marketdata import price_basis  # noqa: E402
from src.marketdata.price_basis import PriceBasisGuard  # noqa: E402
from tests.impact import pit_fixture as fx  # noqa: E402

DAYS = fx.sessions(date(2026, 3, 2), 30)
# M03 (QB-062): a day bar is final once its extended-hours volume is (20:00 New York +
# margin), i.e. after midnight UTC; the fixture's "now" is taken half a day later.
FINAL = timedelta(hours=12)


def candle(day, close):
    return SimpleNamespace(timestamp=fx.stamp(day), open=close, high=close, low=close, close=close,
                           adjusted_close=close, volume=1000.0)


class FakeConnector:
    """Returns whatever closes it was told to, for the sessions inside the requested range."""

    def __init__(self, closes):
        self.closes = closes
        self.calls = []

    def get_daily_candles(self, symbol, start, end):
        self.calls.append((symbol, start, end))
        return [candle(day, self.closes[day]) for day in sorted(self.closes) if start <= day <= end]


class TestGuard(unittest.TestCase):
    def setUp(self):
        self.conn = fx.new_db()
        fx.add_bars(self.conn, fx.INSTRUMENT, DAYS, close=100.0)
        self.break_at = fx.at(DAYS[20], 23, 30)

    def test_without_a_recorded_break_nothing_crosses(self):
        guard = PriceBasisGuard(self.conn)
        self.assertEqual(guard.breaks(fx.INSTRUMENT), [])
        self.assertIsNone(guard.crossing(fx.INSTRUMENT, None, "2026-01-01T00:00:00+00:00"))

    def test_a_guard_works_on_a_database_that_has_no_checks_table(self):
        self.conn.execute("DROP TABLE price_cache_vintage_checks")
        self.assertIsNone(PriceBasisGuard(self.conn).crossing(fx.INSTRUMENT, self.break_at, self.break_at))

    def test_prices_on_opposite_sides_of_a_break_cross_it(self):
        fx.record_break(self.conn, fx.INSTRUMENT, self.break_at)
        guard = PriceBasisGuard(self.conn)
        before, after = self.break_at - timedelta(hours=1), self.break_at + timedelta(hours=1)
        self.assertIsNotNone(guard.crossing(fx.INSTRUMENT, before, after))
        self.assertIsNotNone(guard.crossing(fx.INSTRUMENT, after, before))          # order does not matter
        self.assertIsNone(guard.crossing(fx.INSTRUMENT, before, before - timedelta(days=3)))
        self.assertIsNone(guard.crossing(fx.INSTRUMENT, after, after + timedelta(days=3)))
        self.assertIsNotNone(guard.crossing(fx.INSTRUMENT, before, self.break_at))   # fetched AT the break is new basis
        self.assertIsNone(guard.crossing("us_and_intl-other", before, after))        # another instrument

    def test_an_unknown_fetch_time_fails_closed_when_a_break_exists(self):
        fx.record_break(self.conn, fx.INSTRUMENT, self.break_at)
        guard = PriceBasisGuard(self.conn)
        self.assertIsNotNone(guard.crossing(fx.INSTRUMENT, None, self.break_at))
        self.assertIsNotNone(guard.crossing_any(fx.INSTRUMENT, [self.break_at, "not a date"]))

    def test_mixed_sources_are_reported(self):
        fx.add_bars(self.conn, fx.INSTRUMENT, DAYS[:3], close=100.0, source="yfinance")
        self.assertEqual(PriceBasisGuard(self.conn).sources(fx.INSTRUMENT), ["polygon", "yfinance"])
        self.assertEqual(price_basis.audit(self.conn)["mixed_sources"], {fx.INSTRUMENT: ["polygon", "yfinance"]})

    def test_a_split_sized_move_across_two_fetch_batches_is_a_suspicion_only(self):
        later = fx.at(DAYS[-1], 23, 45)
        fx.add_bars(self.conn, fx.INSTRUMENT, DAYS[20:], close=50.0, fetched_at=lambda i, d: later)
        found = price_basis.suspected_breaks(self.conn, fx.INSTRUMENT)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0]["one_session_return"], -0.5)
        report = price_basis.audit(self.conn)
        self.assertIn(fx.INSTRUMENT, report["suspected_breaks"])
        self.assertEqual(report["recorded_breaks"], {})                               # suspected is not recorded

    def test_the_same_move_inside_one_fetch_batch_is_a_market_move(self):
        one_fetch = fx.at(DAYS[-1], 23, 45)
        fx.add_bars(self.conn, fx.INSTRUMENT, DAYS, close=lambda i, d: 100.0 if i < 20 else 50.0,
                    fetched_at=lambda i, d: one_fetch)
        self.assertEqual(price_basis.suspected_breaks(self.conn, fx.INSTRUMENT), [])


class TestCacheDoesNotMixBases(unittest.TestCase):
    """The write path: an incremental fetch after a split."""

    def setUp(self):
        self.conn = fx.new_db()
        self.symbol = "TEST"
        self.start = datetime.combine(DAYS[0], datetime.min.time(), timezone.utc)
        first = FakeConnector({day: 100.0 for day in DAYS[:20]})
        end = datetime.combine(DAYS[19], datetime.min.time(), timezone.utc) + timedelta(days=1)
        self.assertEqual(cache.refresh_daily(self.conn, first, fx.INSTRUMENT, self.symbol, self.start,
                                             self.start, end, False, end + FINAL)[0], "stored")
        self.conn.commit()
        self.fetch_start = datetime.combine(DAYS[12], datetime.min.time(), timezone.utc)
        self.fetch_end = datetime.combine(DAYS[29], datetime.min.time(), timezone.utc) + timedelta(days=1)

    def stored(self):
        return dict(self.conn.execute("SELECT timestamp, close FROM price_candle_cache "
                                      "WHERE instrument_id = ? ORDER BY timestamp", (fx.INSTRUMENT,)))

    def refetch(self, closes):
        return cache.refresh_daily(self.conn, FakeConnector(closes), fx.INSTRUMENT, self.symbol,
                                   self.start, self.fetch_start, self.fetch_end, True, self.fetch_end + FINAL)

    def test_a_refetch_is_idempotent(self):
        before = self.stored()
        outcome, _ = self.refetch({day: 100.0 for day in DAYS[:20]})
        self.assertEqual((outcome, self.stored()), ("stored", before))

    def test_a_consistent_incremental_fetch_extends_the_series(self):
        outcome, _ = self.refetch({day: 100.0 for day in DAYS})
        self.assertEqual(outcome, "stored")
        self.assertEqual(len(self.stored()), 30)

    def test_after_a_split_the_new_basis_is_kept_aside_and_the_series_is_not_extended(self):
        before = self.stored()
        outcome, kept = self.refetch({day: 50.0 for day in DAYS})          # 2:1 split: history restated
        self.assertEqual(outcome, "basis_break")
        self.assertEqual(self.stored(), before)                            # nothing added, nothing changed
        vintages = self.conn.execute("SELECT COUNT(*), MIN(close), MAX(close), COUNT(DISTINCT vintage_id) "
                                     "FROM price_candle_vintages").fetchone()
        self.assertEqual(vintages, (kept, 50.0, 50.0, 1))
        self.assertEqual(len(PriceBasisGuard(self.conn).breaks(fx.INSTRUMENT)), 1)
        self.assertEqual(price_basis.suspected_breaks(self.conn, fx.INSTRUMENT), [])   # no mixed series exists

    def test_the_break_is_not_recorded_as_coverage(self):
        self.refetch({day: 50.0 for day in DAYS})
        through = cache.covered_through(self.conn, fx.INSTRUMENT, "1d", self.start)
        self.assertLess(through, self.fetch_end)

    def test_an_open_vintage_keeps_later_fetches_aside_without_piling_up_breaks(self):
        self.refetch({day: 50.0 for day in DAYS})
        self.conn.commit()
        outcome, _ = self.refetch({day: 50.0 for day in DAYS})
        self.assertEqual(outcome, "basis_break")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM price_cache_vintage_checks "
                                           "WHERE consistent = 0").fetchone()[0], 1)
        self.assertEqual(self.conn.execute("SELECT COUNT(DISTINCT vintage_id) FROM price_candle_vintages"
                                           ).fetchone()[0], 1)

    def test_the_benchmark_is_checked_too(self):
        closes = {day: 400.0 for day in DAYS[:20]}
        anchors = [datetime.combine(DAYS[10], datetime.min.time(), timezone.utc)]

        class Both(FakeConnector):
            def get_minute_candles(self, symbol, start, end):
                return []

        cache.cache_benchmark(self.conn, Both(closes), anchors, dry_run=False)
        stored = self.conn.execute("SELECT COUNT(*) FROM price_candle_cache WHERE instrument_id = ?",
                                   (cache.BENCHMARK_INSTRUMENT_ID,)).fetchone()[0]
        self.assertGreater(stored, 0)
        later = [datetime.combine(DAYS[25], datetime.min.time(), timezone.utc)]
        cache.cache_benchmark(self.conn, Both({day: 200.0 for day in DAYS}), anchors + later, dry_run=False)
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*), MAX(close) FROM price_candle_cache WHERE instrument_id = ?",
            (cache.BENCHMARK_INSTRUMENT_ID,)).fetchone(), (stored, 400.0))
        self.assertGreater(self.conn.execute("SELECT COUNT(*) FROM price_candle_vintages").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
