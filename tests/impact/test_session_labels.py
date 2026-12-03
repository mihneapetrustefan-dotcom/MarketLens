"""
tests/impact/test_session_labels.py
-------------------------------------------------
TD-30: the pit-session-v1 d1 definition, and why anchor-v2 / restricted
anchor-v1 were not adopted.
"""

import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.domain.impact_models import DEFAULT_WINDOWS  # noqa: E402
from src.impact import session_labels as sl  # noqa: E402
from src.impact.anchoring import resolve_v2  # noqa: E402
from src.impact.engine import Candle  # noqa: E402
from src.marketdata.calendar import USEquityCalendar  # noqa: E402

UTC = timezone.utc
NY = ZoneInfo("America/New_York")
W = {w.name: w for w in DEFAULT_WINDOWS}


def U(*parts):
    return datetime(*parts, tzinfo=UTC)


def sessions(start: date, end: date):
    cal, day, out = USEquityCalendar(), start, []
    while day <= end:
        if cal.session(day).is_trading_day:
            out.append(day)
        day += timedelta(days=1)
    return out


def stamp(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=NY).astimezone(UTC)


def bars(days, base=100.0, step=1.0):
    return [sl.DailyBar(stamp(d), base + i * step) for i, d in enumerate(days)]


DAYS = sessions(date(2026, 7, 1), date(2026, 12, 31))
INST = bars(DAYS, 100.0, 1.0)
SPY = bars(DAYS, 500.0, 2.0)
PRICE = {b.stamp.astimezone(NY).date(): b.close for b in INST}
SPYP = {b.stamp.astimezone(NY).date(): b.close for b in SPY}


def label(cutoff, iid="us_and_intl-a", inst=INST, spy=SPY):
    return sl.resolve_session_label(cutoff, iid, inst, spy)


class TestEligibleTimings(unittest.TestCase):
    def test_pre_market_event_reacts_the_same_day(self):
        lab = label(U(2026, 9, 1, 12, 50, 57))            # NVDA case, 08:50 ET
        self.assertTrue(lab.eligible, lab.exclusion_reason)
        self.assertEqual((lab.base_session, lab.reaction_session, lab.outcome_session),
                         (date(2026, 8, 31), date(2026, 9, 1), date(2026, 9, 2)))
        self.assertLessEqual(lab.instrument_base_available_at, lab.cutoff)

    def test_after_close_event_reacts_next_session(self):
        lab = label(U(2026, 9, 1, 21, 31, 4))             # 17:31 ET
        self.assertTrue(lab.eligible)
        self.assertEqual((lab.base_session, lab.reaction_session, lab.outcome_session),
                         (date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3)))

    def test_weekend_event(self):
        lab = label(U(2026, 8, 1, 10, 2, 40))             # Saturday
        self.assertEqual((lab.base_session, lab.reaction_session, lab.outcome_session),
                         (date(2026, 7, 31), date(2026, 8, 3), date(2026, 8, 4)))

    def test_holiday_is_skipped(self):
        lab = label(U(2026, 9, 4, 22, 0))                 # Friday evening before Labor Day
        self.assertEqual((lab.base_session, lab.reaction_session, lab.outcome_session),
                         (date(2026, 9, 4), date(2026, 9, 8), date(2026, 9, 9)))

    def test_exactly_when_the_close_is_published(self):
        lab = label(U(2026, 9, 1, 20, 15))                # 16:15 ET
        self.assertTrue(lab.eligible)
        self.assertEqual(lab.base_session, date(2026, 9, 1))

    def test_dst_fall_back_week(self):
        lab = label(U(2026, 10, 30, 21, 30))              # Fri 17:30 EDT; DST ends Sun 1 Nov
        self.assertTrue(lab.eligible, lab.exclusion_reason)
        self.assertEqual((lab.base_session, lab.reaction_session, lab.outcome_session),
                         (date(2026, 10, 30), date(2026, 11, 2), date(2026, 11, 3)))
        self.assertEqual(lab.instrument_base_available_at, U(2026, 10, 30, 20, 15))   # 16:15 EDT
        self.assertEqual(lab.instrument_outcome_available_at, U(2026, 11, 3, 21, 15))  # 16:15 EST

    def test_monday_after_fall_back_pre_market(self):
        lab = label(U(2026, 11, 2, 13, 0))                # 08:00 EST
        self.assertTrue(lab.eligible)
        self.assertEqual(lab.reaction_session, date(2026, 11, 2))
        self.assertEqual(label(U(2026, 11, 2, 14, 45)).exclusion_reason, sl.EXCLUDE_DURING_SESSION)

    def test_early_close_day(self):
        # 27 Nov 2026 closes 13:00 EST (18:00Z): 18:30Z is after the published close.
        lab = label(U(2026, 11, 27, 18, 30))
        self.assertTrue(lab.eligible, lab.exclusion_reason)
        self.assertEqual((lab.base_session, lab.reaction_session), (date(2026, 11, 27), date(2026, 11, 30)))
        self.assertEqual(label(U(2026, 11, 27, 18, 5)).exclusion_reason, sl.EXCLUDE_DURING_SESSION)


class TestOneInterpretation(unittest.TestCase):
    def test_every_eligible_label_spans_base_to_the_session_after_r0(self):
        cal = USEquityCalendar()
        for cutoff in (U(2026, 9, 1, 12, 50), U(2026, 9, 1, 21, 31), U(2026, 8, 1, 10, 2),
                       U(2026, 9, 4, 22, 0), U(2026, 8, 10, 3, 0)):
            lab = label(cutoff)
            self.assertTrue(lab.eligible)
            between = [d for d in DAYS if lab.base_session < d <= lab.outcome_session]
            self.assertEqual(len(between), 2, cutoff)           # exactly R0 and R1
            self.assertGreater(cal.session(lab.reaction_session).opens_at, cutoff)

    def test_abnormal_is_raw_minus_spy_over_the_same_sessions(self):
        lab = label(U(2026, 9, 1, 21, 31))
        raw = round(PRICE[date(2026, 9, 3)] / PRICE[date(2026, 9, 1)] - 1, 6)
        bench = round(SPYP[date(2026, 9, 3)] / SPYP[date(2026, 9, 1)] - 1, 6)
        self.assertEqual(lab.raw_return, raw)
        self.assertEqual(lab.abnormal_return, round(raw - bench, 6))
        self.assertEqual(lab.instrument_base_available_at, lab.benchmark_base_available_at)
        self.assertEqual(lab.instrument_outcome_available_at, lab.benchmark_outcome_available_at)

    def test_outcome_is_after_the_cutoff_and_base_before(self):
        lab = label(U(2026, 8, 10, 3, 0))
        self.assertLessEqual(lab.instrument_base_available_at, lab.cutoff)
        self.assertGreater(lab.instrument_outcome_available_at, lab.cutoff)


class TestExclusions(unittest.TestCase):
    def test_intraday_event_is_excluded(self):
        lab = label(U(2026, 9, 1, 15, 0))                 # 11:00 ET
        self.assertFalse(lab.eligible)
        self.assertEqual(lab.exclusion_reason, sl.EXCLUDE_DURING_SESSION)
        self.assertIsNone(lab.abnormal_return)

    def test_inside_the_close_dissemination_margin_is_excluded(self):
        lab = label(U(2026, 9, 1, 20, 5))                 # 16:05 ET
        self.assertEqual(lab.exclusion_reason, sl.EXCLUDE_DURING_SESSION)

    def test_crypto_is_excluded(self):
        self.assertEqual(label(U(2026, 9, 1, 3), iid="crypto-btc").exclusion_reason,
                         sl.EXCLUDE_NOT_US_EQUITY_CRYPTO)

    def test_bvb_is_excluded(self):
        self.assertEqual(label(U(2026, 9, 1, 3), iid="bvb-tlv").exclusion_reason,
                         sl.EXCLUDE_NOT_US_EQUITY_OTHER)

    def test_missing_bars_are_named_not_filled(self):
        missing_base = [b for b in INST if b.stamp.astimezone(NY).date() != date(2026, 9, 1)]
        self.assertEqual(label(U(2026, 9, 1, 21, 31), inst=missing_base).exclusion_reason,
                         sl.EXCLUDE_NO_BASE_BAR)
        missing_out = [b for b in INST if b.stamp.astimezone(NY).date() != date(2026, 9, 3)]
        self.assertEqual(label(U(2026, 9, 1, 21, 31), inst=missing_out).exclusion_reason,
                         sl.EXCLUDE_NO_OUTCOME_BAR)
        no_spy_base = [b for b in SPY if b.stamp.astimezone(NY).date() != date(2026, 9, 1)]
        lab = label(U(2026, 9, 1, 21, 31), spy=no_spy_base)
        self.assertEqual(lab.exclusion_reason, sl.EXCLUDE_NO_BENCH_BASE)
        self.assertIsNone(lab.raw_return)

    def test_bar_with_unresolvable_stamp_is_not_used(self):
        shifted = [sl.DailyBar(b.stamp + timedelta(hours=1), b.close) for b in INST]
        self.assertEqual(label(U(2026, 9, 1, 21, 31), inst=shifted).exclusion_reason,
                         sl.EXCLUDE_NO_BASE_BAR)

    def test_naive_cutoff_is_refused(self):
        with self.assertRaises(ValueError):
            sl.resolve_session_label(datetime(2026, 9, 1, 21), "us_and_intl-a", INST, SPY)


class TestWhyNotTheExistingAnchors(unittest.TestCase):
    """The defects that ruled out anchor-v2 and restricted anchor-v1."""

    def daily_candles(self):
        return [Candle(timestamp=b.stamp, close=b.close) for b in INST]

    def test_v2_base_skips_a_published_same_day_close(self):
        cutoff = U(2026, 9, 1, 21, 31)                    # 17:31 ET, same UTC date
        v2 = resolve_v2(cutoff, W["d1"], [], self.daily_candles(), [b.stamp for b in INST])
        self.assertEqual(v2.before.timestamp.astimezone(NY).date(), date(2026, 8, 31))
        self.assertEqual(label(cutoff).base_session, date(2026, 9, 1))

    def test_v2_horizon_depends_on_the_hour_of_the_event(self):
        candles, stamps = self.daily_candles(), [b.stamp for b in INST]
        pre = resolve_v2(U(2026, 9, 1, 12, 50), W["d1"], [], candles, stamps)
        post = resolve_v2(U(2026, 9, 1, 21, 31), W["d1"], [], candles, stamps)
        # Same base (31 Aug) for both, but a pre-market event's reaction
        # session (1 Sep) is stamped before the anchor and not counted.
        self.assertEqual(pre.after.timestamp.astimezone(NY).date(), date(2026, 9, 3))
        self.assertEqual(post.after.timestamp.astimezone(NY).date(), date(2026, 9, 3))
        sessions_pre = len([d for d in DAYS if date(2026, 8, 31) < d <= date(2026, 9, 3)])
        self.assertEqual(sessions_pre, 3)                 # R0, R1, R2: not "d1"
        self.assertEqual(label(U(2026, 9, 1, 12, 50)).outcome_session, date(2026, 9, 2))


if __name__ == "__main__":
    unittest.main()
