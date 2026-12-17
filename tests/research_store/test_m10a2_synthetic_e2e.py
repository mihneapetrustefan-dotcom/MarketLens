"""
M10A2 Part A close (mission prompt §7 item 2): the synthetic end-to-end run of `m10a2_synthetic_world` — every
regression pattern of §8.3 through cover -> master v3 -> bars scoping -> validation -> universe, beside the M10A
logic on the same raw facts. FIXTURE only (invented issuers, tickers and prices; fake SEC and vendor).
"""

import unittest

from src.research_store.symbols import check_symbol
from tests.research_store import m10a2_synthetic_world as w
from tests.research_store._helpers import TempDir

JPM, XOM, AAPL, MSFT, META, SPRINT, SENTINEL, GOOG, BRK, JCP, GAP, SEALED = (f"{2000001 + i:010d}" for i in range(12))


class TestSyntheticEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TempDir()
        cls.result = w.run(cls.tmp.path)
        cls.issuers = cls.result["summary"]["issuers"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def segs(self, cik):
        return self.issuers[cik]["v3_segments"]

    def symbols(self, cik):
        return [a["symbol"] for a in self.issuers[cik]["v3_symbols"]]

    def members(self, cik, side="v3"):
        return {day: tuple(v) for day, v in self.issuers[cik][f"{side}_members"].items()}

    # ------------------------------------------------------------------ after (M10A2 logic): §8.3
    def test_jpm_and_xom_one_nyse_segment_each_member_throughout(self):
        for cik, symbol in ((JPM, "JPMX"), (XOM, "XOMX")):
            segs = self.segs(cik)
            self.assertEqual([(s["id"].split(":")[2], s["status"]) for s in segs], [("common", "open")], cik)
            self.assertEqual(self.issuers[cik]["v3_exchanges"], ["NYSE"])
            self.assertEqual(self.symbols(cik), [symbol])
            self.assertTrue(all(v == (symbol,) for v in self.members(cik).values()), cik)

    def test_aapl_and_msft_resolve_to_nasdaq(self):
        for cik in (AAPL, MSFT):
            self.assertEqual(self.issuers[cik]["v3_exchanges"], ["NASDAQ"])
        self.assertIn("symbol-invalid:non-ascii", self.segs(AAPL)[0]["notes"])     # U+FFFD kept as evidence only
        self.assertEqual(self.symbols(AAPL), ["AAPX"])

    def test_meta_rename_is_one_class_a_segment_and_class_b_is_never_a_member(self):
        segs = self.segs(META)
        self.assertEqual([s["id"] for s in segs], ["sm3:0002000005:class-a-common:s1"])
        self.assertEqual(self.symbols(META), ["FBX", "METX"])
        self.assertEqual(self.members(META)["2025-10-15"], ("METX",))

    def test_sprint_and_sentinel_stay_separate(self):
        sprint, sentinel = self.segs(SPRINT), self.segs(SENTINEL)
        self.assertEqual([(s["status"], s["to"], s["rule"], s["dating"]) for s in sprint],
                         [("closed", "2020-04-02", "item-201-301-no-cover", "form25-plus-10")])
        self.assertEqual([(s["id"], s["status"]) for s in sentinel], [("sm3:0002000007:class-a-common:s1", "open")])
        series = {s["security_id"]: s for s in self.result["summary"]["v3_series"]}
        self.assertLessEqual(series[sprint[0]["id"]]["asof"], "2020-04-01")       # S as Sprint's, never later
        self.assertLessEqual(series[sprint[0]["id"]]["window_to"], "2020-04-01")
        self.assertGreaterEqual(series[sentinel[0]["id"]]["window_from"], "2021-06-01")
        self.assertEqual(self.result["summary"]["cross_issuer_bars"]["v3"], [])
        self.assertEqual(self.members(SPRINT)["2019-12-18"], ("S",))
        self.assertEqual(self.members(SENTINEL)["2022-12-14"], ("S",))

    def test_two_listed_common_classes_are_two_segments(self):
        self.assertEqual([s["id"].split(":")[2] for s in self.segs(GOOG)], ["class-a-common", "class-c-common"])
        self.assertEqual(self.issuers[GOOG]["v3_exchanges"], ["NASDAQ"])
        self.assertEqual([s["id"].split(":")[2] for s in self.segs(BRK)], ["class-a-common", "class-b-common"])
        self.assertEqual(sorted(self.symbols(BRK)), ["BRKX.A", "BRKX.B"])        # `BRKX-B` is the same symbol
        self.assertEqual(self.issuers[BRK]["v3_exchanges"], ["NYSE"])
        self.assertEqual(self.members(BRK)["2022-12-14"], ("BRKX.A", "BRKX.B"))

    def test_delisted_closure_dated_by_form25_and_star_is_no_link(self):
        segs = self.segs(JCP)
        self.assertEqual([(s["status"], s["to"], s["rule"], s["dating"]) for s in segs],
                         [("closed", "2020-05-28", "absent-from-cover", "form25-plus-10")])
        self.assertEqual(self.symbols(JCP), ["JCPX"])
        self.assertEqual(self.members(JCP)["2019-12-18"], ("JCPX",))
        self.assertEqual(self.members(JCP)["2020-06-17"], ())

    def test_coverage_gap_never_closes(self):
        seg = self.segs(GAP)[0]
        self.assertEqual(seg["status"], "open")
        self.assertIn("coverage_gap:periodic-cover-not-fetched", seg["notes"])
        self.assertEqual(self.members(GAP)["2025-10-15"], ("GAPX",))

    def test_sealed_closure_stays_listed_and_bars_exclude_it(self):
        seg = self.segs(SEALED)[0]
        self.assertEqual((seg["status"], seg["to"]), ("closure_unconfirmed_sealed", None))
        val = self.issuers[SEALED]["v3_validation"][0]
        self.assertEqual((val["outcome"], val["first_fail_reason"]), ("fail", "low-session-coverage"))
        self.assertEqual(self.members(SEALED)["2022-12-14"], ("SLDX",))
        self.assertEqual(self.members(SEALED)["2025-10-15"], ())

    def test_no_junk_symbol_and_every_series_inside_its_issuer(self):
        for cik, entry in self.issuers.items():
            for attr in entry["v3_symbols"]:
                self.assertIsNotNone(check_symbol(attr["symbol"])[0], (cik, attr))
        self.assertEqual(len([s for e in self.issuers.values() for s in e["v3_segments"]]), 14)
        cover = self.result["summary"]["cover_v3"]
        self.assertGreater(cover.get("submissions_requests", 0), 0)    # issuers without L2 rows got their covers

    # ------------------------------------------------------------------ before (M10A logic): the failures
    def test_the_m10a_logic_fails_on_the_same_facts(self):
        self.assertTrue(self.issuers[XOM]["v1_symbol_rows_without_title"])       # R1 rows without a title
        self.assertTrue(all(not v for v in self.members(XOM, "v2").values()))   # XOM never a member
        self.assertTrue(all(not v for v in self.members(JPM, "v2").values()))
        self.assertGreater(len(self.issuers[JPM]["v2_segments"]), 1)           # notes forms cut the common stock
        self.assertEqual(len({s["id"] for s in self.issuers[META]["v2_segments"]}), 2)   # par wording splits
        self.assertEqual(self.issuers[GOOG]["v2_segments"], [])
        for cik in (AAPL, MSFT):                                                # notes CERTNYS read as the exchange
            self.assertEqual({s["exchange"] for s in self.issuers[cik]["v2_segments"]}, {"NYSE"})

    def test_markdown_renders_every_issuer(self):
        text = w.to_markdown(self.result["summary"])
        for entry in self.issuers.values():
            self.assertIn(entry["name"], text)
        self.assertIn("FIXTURE", text)


if __name__ == "__main__":
    unittest.main()
