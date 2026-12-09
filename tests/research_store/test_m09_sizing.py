"""
tests/research_store/test_m09_sizing.py
---------------------------------------
M09 A1.6 / A5 `--plan`: the sizing arithmetic and the free-disk check by metadata.
M09 Part B (B3): `research-sizing-v2`, defaults measured on the live sample, headlines
only from the first day the source returned any, universe rows = every evaluated security.
"""

import math
import os
import shutil
import tempfile
import unittest
from unittest import mock

from src.research_store import sizing


class TestSizing(unittest.TestCase):
    def test_sec_requests_per_quarter_are_the_index_plus_one_header_per_accession(self):
        self.assertEqual(sizing.sec_requests_for_quarter(0), 1)
        self.assertEqual(sizing.sec_requests_for_quarter(16_250), 16_251)
        with self.assertRaises(ValueError):
            sizing.sec_requests_for_quarter(-1)

    def test_plan_arithmetic_follows_the_rate_limits_and_page_sizes(self):
        a = sizing.Assumptions(sec_8k_filings_per_year=1000, sec_universe_share=0.5, bar_symbols=10,
                               news_items_per_day=100, news_first_available=None, corporate_actions_per_year=4000,
                               universe_rows_per_session=5)
        result = sizing.plan(2016, 2017, a)
        sec, bars, news, actions = (result["sources"][k] for k in ("sec", "alpaca-bars", "alpaca-news",
                                                                     "alpaca-actions"))
        self.assertEqual(result["sessions"], 2 * 252)
        self.assertEqual(sec["requests"], 8 + 1000)                       # 8 quarters + 1,000 filings kept
        self.assertEqual(sec["seconds"], math.ceil(1008 / 8))
        self.assertEqual(bars["rows"], 10 * 504)
        self.assertEqual(bars["requests"], 1)                             # 5,040 bars fit in one 10,000 page
        self.assertEqual(news["rows"], 2 * 365 * 100)
        self.assertEqual(news["requests"], math.ceil(73_000 / 50))
        self.assertEqual(news["seconds"], math.ceil(news["requests"] / 2.5))   # 150 per minute
        self.assertEqual(actions["requests"], 8)                          # 1,000 a quarter: one page each
        self.assertEqual(result["sources"]["universe"]["requests"], 0)
        self.assertEqual(result["total_stored_bytes"], sum(s["stored_bytes"] for s in result["sources"].values()))
        self.assertEqual(result["required_free_bytes"], math.ceil(result["total_stored_bytes"] * 2.0))
        self.assertIn("NOT VERIFIED", result["evidence"])

    def test_news_is_counted_from_the_first_available_day(self):
        self.assertEqual(sizing.news_days(2016, 2017, None), 730)
        self.assertEqual(sizing.news_days(2016, 2026, "2026-04-29"), 247)         # 2026-04-29 .. 2026-12-31
        self.assertEqual(sizing.news_days(2016, 2025, "2026-04-29"), 0)
        self.assertEqual(sizing.news_days(2027, 2027, "2026-04-29"), 365)
        result = sizing.plan(2016, 2026)
        self.assertEqual(result["sources"]["alpaca-news"]["rows"], 247 * 1_516)

    def test_the_defaults_are_the_measured_rates(self):
        a = sizing.Assumptions()
        self.assertEqual(sizing.SIZING_VERSION, "research-sizing-v2")
        self.assertEqual((a.sec_8k_filings_per_year, a.bar_symbols, a.news_items_per_day, a.news_first_available,
                          a.corporate_actions_per_year, a.universe_rows_per_session),
                         (69_500, 6_681, 1_516, "2026-04-29", 15_500, 33_603))
        self.assertIn("MEASURED", sizing.plan()["evidence"])
        self.assertIn("NOT VERIFIED", sizing.plan()["evidence"])

    def test_default_plan_covers_2016_onward(self):
        result = sizing.plan()
        self.assertEqual((result["start_year"], result["end_year"]), (2016, 2026))
        self.assertGreater(result["total_stored_bytes"], 0)
        with self.assertRaises(ValueError):
            sizing.plan(2020, 2019)

    def test_free_disk_uses_metadata_of_the_nearest_existing_folder(self):
        root = tempfile.mkdtemp(prefix="m09_size_")
        self.addCleanup(shutil.rmtree, root, True)
        missing = os.path.join(root, "not", "yet", "created", "research.db")
        usage = mock.Mock(free=123)
        with mock.patch.object(sizing.shutil, "disk_usage", return_value=usage) as disk:
            self.assertEqual(sizing.free_disk_bytes(missing), 123)
            self.assertEqual(disk.call_args[0][0], root)                 # never creates the folder
            self.assertEqual(sizing.check_free_disk(missing, 100), {"free_bytes": 123, "required_bytes": 100,
                                                                    "enough": True})
            self.assertFalse(sizing.check_free_disk(missing, 124)["enough"])
        self.assertFalse(os.path.exists(os.path.join(root, "not")))

    def test_human_units(self):
        self.assertEqual(sizing.human_bytes(512), "512 B")
        self.assertEqual(sizing.human_bytes(3 * (1 << 30)), "3.0 GB")
        self.assertEqual(sizing.human_seconds(59), "0 min")
        self.assertEqual(sizing.human_seconds(3600 * 25 + 120), "25 h 02 min")


if __name__ == "__main__":
    unittest.main()
