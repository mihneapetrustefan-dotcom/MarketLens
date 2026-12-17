"""
M10A A9: the research-store-v2 backfill sources of `scripts/research_backfill.py`, offline on synthetic
responses: listing forms (index); resume without new requests; the v2 plan; the E9 end-date refusal; the E14
cumulative sample caps; minute pairs after 2026-11-30 refused.
M10A2: the v2 cover, master, daily-bars and universe steps are SUPERSEDED and refused (the v3 pipeline,
including the 8-K prerequisite of the subtype step and `subtype-scope-v3`, is tested in
test_m10a2_backfill_v3.py).
"""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from unittest import mock

from scripts import research_backfill as cli
from src.research_store import backfill_v2, location
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.sec_edgar import quarter_index_path
from src.research_store.sec_listing import archive_path
from src.research_store.timeutil import ResearchCalendar
from tests.research_store._helpers import (FakeClock, FakeTransport, TempDir, fake_alpaca_keys, fake_limiter,
                                           fake_sec_contact, ok_json, ok_text)

CAL = ResearchCalendar()
HEADER = "Description: Master Index\n\nCIK|Company Name|Form Type|Date Filed|Filename\n" + "-" * 40 + "\n"
INDEX_2016Q1 = HEADER + "1000001|ALPHA CORP|8-A12B|2016-01-04|edgar/data/1000001/0001000001-16-000001.txt\n"
COVER_ACC = "0001000001-19-000020"
INDEX_2019Q3 = HEADER + f"1000001|ALPHA CORP|10-K|2019-08-01|edgar/data/1000001/{COVER_ACC}.txt\n"
R1 = ("<table><tr><td>Title of 12(b) Security</td><td>Common Stock</td></tr>"
      "<tr><td>Trading Symbol</td><td>AAA</td></tr><tr><td>Security Exchange Name</td><td>NYSE</td></tr></table>")


def bars_page(symbol, first, last, close=50.0, volume=1_000_000):
    days = [d.isoformat() for d in CAL.sessions(date.fromisoformat(first), date.fromisoformat(last))]
    return {"bars": {symbol: [{"t": f"{d}T05:00:00Z", "o": close, "h": close, "l": close, "c": close, "v": volume,
                               "n": 10, "vw": close} for d in days]}, "next_page_token": None}


class V2Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.store = self.tmp.join("store", "research_sample_m10a.db")
        workspace = self.tmp.join("workspace")
        os.makedirs(workspace)
        patcher = mock.patch.dict(os.environ, {location.WORKSPACE_ENV: workspace})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.clock = FakeClock()

    def run_cli(self, argv, transport=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv, transport=transport or FakeTransport(), sleep=self.clock.sleep,
                            sec_limiter=fake_limiter(8, 1.0, self.clock),
                            alpaca_limiter=fake_limiter(150, 60.0, self.clock), sec_contact=fake_sec_contact(),
                            alpaca_keys=fake_alpaca_keys())
        return code, out.getvalue(), err.getvalue()

    @staticmethod
    def records(out):
        return [json.loads(line) for line in out.splitlines() if line.startswith("{")]

    def sec(self):
        return FakeTransport({quarter_index_path(2016, 1): [ok_text(INDEX_2016Q1)],
                              quarter_index_path(2019, 3): [ok_text(INDEX_2019Q3)],
                              archive_path("1000001", COVER_ACC, "R1.htm"): [ok_text(R1)]})

    def listing(self, transport=None, extra=()):
        return self.run_cli(["--source", "sec-listing-forms", "--store", self.store, "--sample", "AAA:1000001",
                             "--from", "2016-01-01", "--to", "2019-09-30", "--steps", "index", *extra],
                            transport or self.sec())


class TestV2Pipeline(V2Cli):
    def test_superseded_v2_steps_are_refused(self):
        """M10A2: the v2 cover, master, daily bars and universe steps are superseded (their outputs exist in the
        M10A sample stores) and refused before any request; the steps allowed on `main` still run (§4.3)."""
        code, out, err = self.listing()
        self.assertEqual(code, 0, err)
        final = self.records(out)[-1]
        self.assertEqual(final["run"], "finished")
        self.assertEqual(final["requests_used"], 15)               # 15 quarter indexes, no cover step
        again = self.sec()
        code, out, _ = self.listing(again)                         # finished scopes are never requested again
        self.assertEqual((code, len(again.calls)), (0, 0))
        for argv, replacement in ((["--source", "sec-listing-forms", "--steps", "index,cover"], "sec-cover-v2"),
                                  (["--source", "security-master-build"], "security-master-v3-build"),
                                  (["--source", "alpaca-bars-v2", "--sample", "AAA:1000001"], "alpaca-bars-v3"),
                                  (["--source", "universe-v2-build"], "universe-v3-build")):
            transport = FakeTransport()
            code, _, err = self.run_cli(argv + ["--store", self.store], transport)
            self.assertEqual((code, transport.calls), (cli.EXIT_USAGE, []), argv)
            self.assertIn("superseded", err)
            self.assertIn(replacement, err)

    def test_the_holdout_is_not_built_and_nothing_after_2026_11_30(self):
        code, _, err = self.run_cli(["--source", "alpaca-bars-v2", "--store", self.store, "--to", "2026-12-05"])
        self.assertEqual(code, 2)
        self.assertIn("2026-11-30", err)
        self.listing()
        code, out, _ = self.run_cli(["--source", "universe-v3-build", "--store", self.store, "--from", "2025-12-01"])
        self.assertEqual(code, 2)      # no v3 build yet; the holdout refusal itself: test_m10a2_backfill_v3
        with self.assertRaises(backfill_v2.BackfillRefused):
            backfill_v2.parse_minute_pairs(["sm2:0000000001:primary,AAA,2026-12-01"])
        self.assertEqual(backfill_v2.parse_minute_pairs(["x,aaa,2020-03-02  # a comment", ""]),
                         [("x", "AAA", "2020-03-02")])

    def test_e14_caps_are_cumulative_on_a_sample_store(self):
        with mock.patch.dict(cli.SAMPLE_BUDGETS_V2, {"sec": 5}):
            code, out, _ = self.listing()
            self.assertEqual(code, cli.EXIT_BUDGET)
            self.assertEqual(self.records(out)[-1]["requests_used"], 5)
            code, _, err = self.listing(extra=["--resume"])
            self.assertEqual(code, cli.EXIT_USAGE)
            self.assertIn("used up", err)
        with ResearchStoreReaderV2(self.store) as reader:
            self.assertEqual(reader.requests_used_by(["sec-listing-forms"]), 5)

    def test_migrate_and_plan(self):
        code, out, _ = self.run_cli(["--migrate", "--store", self.store])
        self.assertEqual(code, 0)
        with ResearchStoreReaderV2(self.store) as reader:
            self.assertEqual(reader.unseal_count(), 0)
        transport = FakeTransport()
        code, out, _ = self.run_cli(["--plan", "--store", self.store], transport)
        self.assertEqual((code, transport.calls), (0, []))
        for name in backfill_v2.SOURCES_V2 + ("total",):
            self.assertIn(name, out)
        self.assertIn("PLAN research-store-v3 sources", out)                    # M10A2
        for name in ("sec-cover-v2", "security-master-v3-build", "alpaca-bars-v3", "universe-v3-build"):
            self.assertIn(name, out)
        self.assertIn("daytime sessions", out)
        plan = backfill_v2.plan_v2("2016-01-01", "2026-11-30")
        self.assertEqual(plan["sec-listing-forms"]["requests"], 124 + 80_000)
        self.assertLess(plan["_total"]["requests"], 400_000)


if __name__ == "__main__":
    unittest.main()
