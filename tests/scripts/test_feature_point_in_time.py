"""
tests/scripts/test_feature_point_in_time.py
----------------------------------------------
The scheduled feature stage (scripts/compute_features.py) hands the feature
engine only what was KNOWABLE at the observation's cutoff.

Defects fixed (2026-11-12 transformation audit):

  * LOOK-AHEAD. A daily bar is stamped at the start of its session but
    carries that session's close and full-day volume. With "stamp <= cutoff"
    as the only filter, an event reported during a session got that same
    day's close and volume as "known" features -- the market's reaction to
    the event itself. Diagnosed as TD-29 and fixed in the offline research
    artifact; the scheduled pipeline kept the leak. The stage now applies
    the same rule, pit-availability-v1.
  * SELF-INCLUSION. The entity's event "history" contained the event being
    described, so event.days_since_last was always 0 and
    event.novelty_365d could never reach its documented 1.0.

Disposable temporary databases only.
"""

import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import compute_features as stage7  # noqa: E402
from src.marketdata.candle_availability import AVAILABILITY_RULE_VERSION, availability  # noqa: E402
from tests.scripts.test_compute_features import ANCHOR, seed  # noqa: E402

INSTRUMENT = "us_and_intl-nvda"
NEW_YORK = ZoneInfo("America/New_York")
#: Wednesday 2026-08-12 14:00 UTC = 10:00 in New York: the session is open.
INTRADAY = ANCHOR - timedelta(days=3)


def stamp(year, month, day):
    """How the price cache stamps a US daily bar: New York midnight of the session date."""
    return datetime(year, month, day, tzinfo=NEW_YORK).astimezone(timezone.utc)


def session_candles():
    days = [stamp(2026, 8, d) for d in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14)]
    candles = [stage7._FeatureCandle(moment, 100.0 + index, 1000.0 + index) for index, moment in enumerate(days)]
    return candles, [availability(INSTRUMENT, "1d", c.timestamp) for c in candles]


class TestCandlesKnownAt(unittest.TestCase):
    def test_event_day_bar_is_not_known_while_its_session_is_open(self):
        candles, when = session_candles()
        known, held_back, _ = stage7.candles_known_at(candles, when, INTRADAY)
        self.assertEqual(known[-1].timestamp, stamp(2026, 8, 11))        # Tuesday's close is the newest known
        self.assertEqual(held_back, 1)                                   # Wednesday's bar: stamped, not known
        self.assertLessEqual(stamp(2026, 8, 12), INTRADAY)               # ... although its stamp is <= cutoff

    def test_close_is_known_after_the_close_and_volume_only_after_extended_hours(self):
        candles, when = session_candles()
        after_close = datetime(2026, 8, 12, 20, 30, tzinfo=timezone.utc)          # 16:30 New York
        known, held_back, withheld = stage7.candles_known_at(candles, when, after_close)
        self.assertEqual((known[-1].timestamp, held_back, withheld), (stamp(2026, 8, 12), 0, 1))
        self.assertIsNone(known[-1].volume)                              # withheld, never zero
        self.assertEqual(known[-1].price, candles[7].price)
        after_hours = datetime(2026, 8, 13, 0, 30, tzinfo=timezone.utc)           # 20:30 New York
        known, _, withheld = stage7.candles_known_at(candles, when, after_hours)
        self.assertEqual((known[-1].volume, withheld), (candles[7].volume, 0))

    def test_nothing_after_the_cutoff_is_ever_returned(self):
        candles, when = session_candles()
        known, _, _ = stage7.candles_known_at(candles, when, INTRADAY)
        self.assertTrue(all(c.timestamp <= INTRADAY for c in known))
        self.assertEqual(len(known), 7)

    def test_candle_whose_availability_cannot_be_established_is_never_known(self):
        candles, _ = session_candles()
        unknown_venue = [availability("inst-unknown", "1d", c.timestamp) for c in candles]
        known, held_back, _ = stage7.candles_known_at(candles, unknown_venue, ANCHOR)
        self.assertEqual((known, held_back), ([], len(candles)))


class TestPriorEvents(unittest.TestCase):
    def test_history_excludes_the_event_being_described(self):
        events = [stage7._FeatureEvent(INTRADAY - timedelta(days=30), "acquisition"),
                  stage7._FeatureEvent(INTRADAY, "acquisition"),                    # the observation's own event
                  stage7._FeatureEvent(INTRADAY + timedelta(days=1), "acquisition")]
        self.assertEqual(stage7.prior_events(events, INTRADAY), events[:1])
        self.assertEqual(stage7.prior_events(events[1:], INTRADAY), [])            # first ever: no history


class TestScheduledStageHasNoLookAhead(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        seed(self.db)
        conn = sqlite3.connect(self.db)
        # An observation whose event (ce-3) was first reported DURING Wednesday's session ...
        conn.execute("""INSERT INTO research_observations
            (observation_id, event_id, instrument_id, observation_created_at, information_cutoff,
             event_cluster_id, quality_level, dataset_version, event_type)
            VALUES ('obs-intraday','ce-3',?,?,?,?,'high','v1','acquisition')""",
                     (INSTRUMENT, INTRADAY.isoformat(), INTRADAY.isoformat(), INSTRUMENT))
        # ... and a violent reaction on that very day, which nobody could know at 10:00.
        conn.execute("UPDATE price_candle_cache SET close = close * 2, adjusted_close = adjusted_close * 2, "
                     "volume = volume * 50 WHERE instrument_id = ? AND timestamp = ?",
                     (INSTRUMENT, stamp(2026, 8, 12).isoformat()))
        conn.commit()
        self.closes = dict(conn.execute("SELECT timestamp, adjusted_close FROM price_candle_cache "
                                        "WHERE instrument_id = ? AND interval = '1d'", (INSTRUMENT,)))
        conn.close()
        argv = sys.argv
        archive_dir = tempfile.mkdtemp(prefix="archives_")   # M02 (QB-254): required, empty
        self.addCleanup(os.rmdir, archive_dir)
        sys.argv = ["x", "--db", self.db, "--archive-dir", archive_dir, "--apply"]
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(stage7.main(), 0)
        finally:
            sys.argv = argv
        self.output = out.getvalue()

    def tearDown(self):
        os.remove(self.db)

    def features(self, observation):
        conn = sqlite3.connect(self.db)
        try:
            return {name: (json.loads(value), calculation) for name, value, calculation in conn.execute(
                "SELECT qualified_name, value_json, calculation FROM research_features "
                "WHERE observation_id = ? AND source = ?", (observation, stage7.FEATURE_SOURCE))}
        finally:
            conn.close()

    def close(self, day):
        return self.closes[stamp(2026, 8, day).isoformat()]

    def test_return_feature_does_not_contain_the_event_day_close(self):
        value = self.features("obs-intraday")["market.return_1d"][0]
        honest = self.close(11) / self.close(10) - 1                     # Tuesday over Monday: known at 10:00 Wed
        leaked = self.close(12) / self.close(11) - 1                     # what "stamp <= cutoff" used to give
        self.assertGreater(leaked, 0.9)                                  # the reaction is unmistakable
        self.assertAlmostEqual(value, honest, places=6)
        self.assertLess(abs(value), 0.05)

    def test_volume_features_do_not_contain_the_event_day_volume(self):
        features = self.features("obs-intraday")
        relative = [value for name, (value, _) in features.items() if "relative_volume" in name and value is not None]
        self.assertTrue(relative)
        self.assertTrue(all(value < 5 for value in relative), relative)   # 50x on the event day is not visible

    def test_event_history_features_describe_the_past_not_the_event_itself(self):
        features = self.features("obs-intraday")
        self.assertAlmostEqual(features["event.days_since_last"][0], 27.0, places=3)   # ce-2, 27 days earlier
        self.assertAlmostEqual(features["event.novelty_365d"][0], 1 / (1 + 3), places=6)

    def test_every_row_records_the_input_rules_and_the_run_reports_what_was_held_back(self):
        features = self.features("obs-intraday")
        self.assertTrue(features)
        for name, (_, calculation) in features.items():
            self.assertIn(AVAILABILITY_RULE_VERSION, calculation, name)
            self.assertIn("prior-events-v1", calculation, name)
        self.assertIn(f"Regula de disponibilitate a lumanarilor: {AVAILABILITY_RULE_VERSION}", self.output)


if __name__ == "__main__":
    unittest.main()
