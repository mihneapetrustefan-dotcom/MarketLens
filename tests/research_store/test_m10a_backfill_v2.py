"""
M10A A9: the research-store-v2 backfill sources of `scripts/research_backfill.py`, offline and
end to end on synthetic responses: listing forms (index + cover) -> security-master build
(strict) -> bars v2 per security with asof (+ SPY) -> universe-v2; resume without new requests;
the v2 plan; the E9 end-date refusal; the E14 cumulative sample caps; the 8-K prerequisite of
the subtype step; minute pairs after 2026-11-30 refused; gate G1 addendum: the subtype documents
run after universe-v2 and fetch only members on the decision session (`subtype-scope-v2`).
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
from src.research_store.alpaca import BARS_PATH
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.sec_edgar import quarter_index_path
from src.research_store.sec_listing import archive_path
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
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
                             "--from", "2016-01-01", "--to", "2019-09-30", "--steps", "index,cover", *extra],
                            transport or self.sec())


class TestV2Pipeline(V2Cli):
    def test_listing_master_bars_universe_end_to_end(self):
        code, out, err = self.listing()
        self.assertEqual(code, 0, err)
        final = self.records(out)[-1]
        self.assertEqual(final["run"], "finished")
        self.assertEqual(final["requests_used"], 15 + 1)          # 15 quarter indexes + one R1 cover page
        again = self.sec()
        code, out, _ = self.listing(again)                         # finished scopes are never requested again
        self.assertEqual((code, len(again.calls)), (0, 0))

        code, out, err = self.run_cli(["--source", "security-master-build", "--store", self.store])
        self.assertEqual(code, 0, err)
        build = next(r for r in self.records(out) if r.get("source") == "security-master-build")
        self.assertEqual((build["securities"], build["links_sec-tagged"]), (1, 1))

        alpaca = FakeTransport({BARS_PATH: [ok_json(bars_page("AAA", "2019-08-01", "2019-12-31")),
                                            ok_json(bars_page("SPY", "2019-01-02", "2019-12-31", close=300.0))]})
        code, out, err = self.run_cli(["--source", "alpaca-bars-v2", "--store", self.store, "--sample", "AAA:1000001",
                                       "--to", "2019-12-31"], alpaca)
        self.assertEqual(code, 0, err)
        result = next(r for r in self.records(out) if r.get("source") == "alpaca-bars-v2")
        self.assertEqual((result["targets"], result["validated_ok"]), (2, 2))
        sent = [c["params"] for c in alpaca.calls]
        self.assertEqual([(p["symbols"], p["asof"], p["start"]) for p in sent],
                         [("AAA", "2019-12-31", "2019-08-01"), ("SPY", "2019-12-31", "2016-01-01")])
        self.assertEqual({p["adjustment"] for p in sent}, {"raw"})

        code, out, err = self.run_cli(["--source", "universe-v2-build", "--store", self.store,
                                       "--from", "2019-12-16", "--to", "2019-12-20"])
        self.assertEqual(code, 0, err)
        uni = next(r for r in self.records(out) if r.get("source") == "universe-v2-build")
        self.assertEqual((uni["sessions"], uni["members"], uni["reason_member"]), (5, 5, 5))
        with ResearchStoreReaderV2(self.store) as reader:
            build_id = backfill_v2.latest_build(reader, "strict")
            members = reader.as_of_v2("2019-12-21T00:00:00Z").universe_v2("2019-12-20", "universe-v2", "strict",
                                                                          build_id)
        self.assertEqual([m["symbol"] for m in members], ["AAA"])

        # gate G1 addendum: subtype documents after universe-v2, members on the decision session only
        with ResearchStoreWriter(self.store) as writer:
            for accession, accepted in (("0001000001-19-000031", "2019-12-17T15:00:00Z"),    # member: fetched
                                        ("0001000001-19-000032", "2019-12-13T15:00:00Z")):   # before the universe
                writer.add_filing_8k(accession=accession, cik="0001000001", form="8-K", filed_date=accepted[:10],
                                     acceptance_datetime=accepted, fetched_at="2026-12-08T12:00:00Z")
                writer.add_filing_items(accession=accession, items=[("5.02", "x")], map_version="t",
                                        acceptance_datetime=accepted, fetched_at="2026-12-08T12:00:00Z")
            writer.commit()
        sec = FakeTransport({"/Archives/edgar/data/1000001/0001000001-19-000031.txt":
                             [ok_text("Item 5.02 Departure of Directors or Certain Officers. The Chief Executive "
                                      "Officer resigned.")]})
        code, _, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, "--sample", "AAA:1000001",
                                     "--from", "2019-12-01", "--to", "2019-12-20"], sec)
        self.assertEqual((code, sec.calls), (2, []))                    # 2019-12-13 has no universe: refused
        self.assertIn("universe-v2-build", err)
        code, out, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, "--sample", "AAA:1000001",
                                       "--from", "2019-12-16", "--to", "2019-12-20"], sec)
        self.assertEqual(code, 0, err)
        lines = self.records(out)
        scope = lines[0]
        self.assertEqual((scope["step"], scope["scope"], scope["targets"], scope["v1_targets"]),
                         ("scope", "subtype-scope-v2", 1, 1))
        docs = next(r for r in lines if r.get("source") == "sec-subtype-docs" and r.get("step") != "scope")
        self.assertEqual((docs["requests"], docs["classified"]), (1, 1))
        self.assertEqual([c["path"] for c in sec.calls], ["/Archives/edgar/data/1000001/0001000001-19-000031.txt"])

    def test_the_holdout_is_not_built_and_nothing_after_2026_11_30(self):
        code, _, err = self.run_cli(["--source", "alpaca-bars-v2", "--store", self.store, "--to", "2026-12-05"])
        self.assertEqual(code, 2)
        self.assertIn("2026-11-30", err)
        self.listing()
        self.run_cli(["--source", "security-master-build", "--store", self.store])
        code, out, _ = self.run_cli(["--source", "universe-v2-build", "--store", self.store, "--from", "2025-12-01"])
        self.assertEqual(code, 2)
        with self.assertRaises(backfill_v2.BackfillRefused):
            backfill_v2.parse_minute_pairs(["sm2:0000000001:primary,AAA,2026-12-01"])
        self.assertEqual(backfill_v2.parse_minute_pairs(["x,aaa,2020-03-02  # a comment", ""]),
                         [("x", "AAA", "2020-03-02")])

    def test_subtype_docs_need_the_8k_step(self):
        self.listing()
        self.run_cli(["--source", "security-master-build", "--store", self.store])
        code, _, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, "--sample", "AAA:1000001"])
        self.assertEqual(code, 2)
        self.assertIn("--source sec", err)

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
        self.assertIn("daytime sessions", out)
        plan = backfill_v2.plan_v2("2016-01-01", "2026-11-30")
        self.assertEqual(plan["sec-listing-forms"]["requests"], 124 + 80_000)
        self.assertLess(plan["_total"]["requests"], 400_000)


if __name__ == "__main__":
    unittest.main()
