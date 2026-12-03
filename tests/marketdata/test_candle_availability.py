"""
tests/marketdata/test_candle_availability.py
-------------------------------------------------
TD-29: when a cached candle's close and volume became knowable.
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.marketdata import candle_availability as ca  # noqa: E402

UTC = timezone.utc


def U(*parts):
    return datetime(*parts, tzinfo=UTC)


class TestUSEquityDailyClose(unittest.TestCase):
    def test_nvda_case_close_is_not_known_pre_market(self):
        # obs-8adbf7ace6e8b879: cutoff 2026-09-01T12:50:57Z, the 1 Sep bar
        # is stamped 04:00Z and priced at the 16:00 ET (20:00Z) close.
        av = ca.availability("us_and_intl-nvda", "1d", U(2026, 9, 1, 4))
        self.assertEqual(av.session_close, U(2026, 9, 1, 20))
        self.assertEqual(av.close_available_at, U(2026, 9, 1, 20, 15))
        self.assertFalse(ca.close_known(av, U(2026, 9, 1, 12, 50, 57)))

    def test_event_before_the_close(self):
        av = ca.availability("us_and_intl-a", "1d", U(2026, 8, 4, 4))
        self.assertFalse(ca.close_known(av, U(2026, 8, 4, 19, 59)))

    def test_event_after_the_close(self):
        av = ca.availability("us_and_intl-a", "1d", U(2026, 8, 4, 4))
        self.assertTrue(ca.close_known(av, U(2026, 8, 4, 21, 0)))

    def test_exactly_at_the_close_is_not_yet_published(self):
        av = ca.availability("us_and_intl-a", "1d", U(2026, 8, 4, 4))
        self.assertFalse(ca.close_known(av, U(2026, 8, 4, 20, 0)))
        self.assertFalse(ca.close_known(av, U(2026, 8, 4, 20, 14, 59)))
        self.assertTrue(ca.close_known(av, U(2026, 8, 4, 20, 15)))

    def test_volume_includes_extended_hours_so_it_is_known_later(self):
        av = ca.availability("us_and_intl-a", "1d", U(2026, 8, 4, 4))
        cutoff = U(2026, 8, 4, 21, 0)                     # 17:00 ET
        self.assertTrue(ca.close_known(av, cutoff))
        self.assertFalse(ca.volume_known(av, cutoff))
        self.assertEqual(av.volume_available_at, U(2026, 8, 5, 0, 15))   # 20:15 ET
        self.assertTrue(ca.volume_known(av, U(2026, 8, 5, 0, 15)))

    def test_benchmark_follows_the_us_equity_rule(self):
        self.assertEqual(ca.availability("benchmark-spy", "1d", U(2026, 8, 4, 4)).close_available_at,
                         U(2026, 8, 4, 20, 15))


class TestDaylightSaving(unittest.TestCase):
    def test_winter_bar_is_stamped_05z_and_closes_21z(self):
        av = ca.availability("us_and_intl-a", "1d", U(2026, 1, 6, 5))
        self.assertEqual(av.session_close, U(2026, 1, 6, 21))

    def test_first_session_after_spring_forward(self):
        # DST began Sunday 2026-03-08; Monday is EDT.
        av = ca.availability("us_and_intl-a", "1d", U(2026, 3, 9, 4))
        self.assertEqual(av.session_close, U(2026, 3, 9, 20))

    def test_last_session_before_spring_forward(self):
        av = ca.availability("us_and_intl-a", "1d", U(2026, 3, 6, 5))
        self.assertEqual(av.session_close, U(2026, 3, 6, 21))

    def test_first_session_after_fall_back(self):
        # DST ended Sunday 2026-11-01; Monday is EST.
        av = ca.availability("us_and_intl-a", "1d", U(2026, 11, 2, 5))
        self.assertEqual(av.session_close, U(2026, 11, 2, 21))

    def test_a_stamp_with_the_wrong_offset_for_its_date_is_unresolved(self):
        # 05:00Z in August is 01:00 EDT -- not New York midnight.
        av = ca.availability("us_and_intl-a", "1d", U(2026, 8, 4, 5))
        self.assertFalse(av.resolved)
        self.assertIn("midnight", av.reason)


class TestCalendarEdges(unittest.TestCase):
    def test_weekend_bar_is_unresolved(self):
        av = ca.availability("us_and_intl-a", "1d", U(2026, 8, 1, 4))     # Saturday
        self.assertFalse(av.resolved)
        self.assertFalse(ca.close_known(av, U(2027, 1, 1)))

    def test_holiday_bar_is_unresolved(self):
        av = ca.availability("us_and_intl-a", "1d", U(2026, 9, 7, 4))     # Labor Day
        self.assertFalse(av.resolved)
        self.assertIn("holiday", av.reason)

    def test_early_close_day_after_thanksgiving(self):
        av = ca.availability("us_and_intl-a", "1d", U(2025, 11, 28, 5))
        self.assertEqual(av.session_close, U(2025, 11, 28, 18))         # 13:00 EST
        self.assertEqual(av.close_available_at, U(2025, 11, 28, 18, 15))

    def test_early_close_christmas_eve(self):
        av = ca.availability("us_and_intl-a", "1d", U(2025, 12, 24, 5))
        self.assertTrue(ca.close_known(av, U(2025, 12, 24, 18, 15)))
        self.assertFalse(ca.close_known(av, U(2025, 12, 24, 18, 14)))


class TestCryptoAndMinute(unittest.TestCase):
    def test_crypto_day_bar_is_known_only_at_end_of_its_utc_day(self):
        av = ca.availability("crypto-btc", "1d", U(2026, 9, 1))
        self.assertEqual(av.close_available_at, U(2026, 9, 2))
        self.assertFalse(ca.close_known(av, U(2026, 9, 1, 23, 59)))
        self.assertTrue(ca.close_known(av, U(2026, 9, 2)))

    def test_crypto_bar_not_at_midnight_is_unresolved(self):
        self.assertFalse(ca.availability("crypto-btc", "1d", U(2026, 9, 1, 4)).resolved)

    def test_minute_bar_closes_one_minute_after_its_stamp(self):
        av = ca.availability("us_and_intl-a", "1m", U(2026, 9, 1, 13, 30))
        self.assertEqual(av.close_available_at, U(2026, 9, 1, 13, 31))
        self.assertFalse(ca.close_known(av, U(2026, 9, 1, 13, 30, 30)))

    def test_mixed_daily_and_minute_at_one_cutoff(self):
        cutoff = U(2026, 9, 1, 14, 0)                    # 10:00 ET, in session
        daily = ca.availability("us_and_intl-a", "1d", U(2026, 9, 1, 4))
        minute = ca.availability("us_and_intl-a", "1m", U(2026, 9, 1, 13, 58))
        self.assertFalse(ca.close_known(daily, cutoff))
        self.assertTrue(ca.close_known(minute, cutoff))


class TestUnresolvable(unittest.TestCase):
    def test_bvb_has_no_verified_rule(self):
        av = ca.availability("bvb-tlv", "1d", U(2026, 9, 1, 0))
        self.assertFalse(av.resolved)
        self.assertFalse(ca.close_known(av, U(2030, 1, 1)))

    def test_unsupported_interval(self):
        self.assertFalse(ca.availability("us_and_intl-a", "1h", U(2026, 9, 1, 14)).resolved)

    def test_naive_timestamp_is_unresolved(self):
        self.assertFalse(ca.availability("us_and_intl-a", "1d", datetime(2026, 9, 1, 4)).resolved)

    def test_unresolved_is_never_known_at_any_cutoff(self):
        av = ca.Availability(None, None, ca.AVAILABILITY_RULE_VERSION, None, "x")
        self.assertFalse(ca.close_known(av, U(2100, 1, 1)))
        self.assertFalse(ca.volume_known(av, U(2100, 1, 1)))

    def test_margin_can_only_delay(self):
        self.assertGreaterEqual(ca.CLOSE_DISSEMINATION_MARGIN, timedelta(0))


if __name__ == "__main__":
    unittest.main()
