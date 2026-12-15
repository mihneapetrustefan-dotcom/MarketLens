"""
M10A A4: `universe-v2` — survivorship (a later-delisted company is a member while listed; a
reused ticker never makes the later owner a member before its listing), the exclusion
reasons, liquidity from v2 bars only, the mode on every row, strict point-in-time builds,
and the seal on holdout dates. Synthetic stores in temp folders only.
"""

import unittest
from datetime import date

from src.research_store import security_master as sm
from src.research_store import universe_v2 as uv
from src.research_store.holdout import SealedReadError
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir

BUILD_TIME = "2026-12-13T00:00:00Z"
FETCHED = "2026-12-08T12:00:00Z"
CAL = ResearchCalendar()


def sessions(start, end):
    return [d.isoformat() for d in CAL.sessions(date.fromisoformat(start), date.fromisoformat(end))]


def seg(cik, listed_from, listed_to, exchange="NYSE", stype="common_stock", knowable=BUILD_TIME, segment=None):
    return {"rule_version": sm.RULE_VERSION, "security_id": sm.security_id(cik), "cik": cik, "class_key": "primary",
            "listed_from": listed_from, "listed_to": listed_to, "start_basis": "t", "end_basis": None,
            "exchange": exchange, "exchange_basis": "t", "security_type": stype, "type_basis": "t",
            "company_name": None, "knowable_at": knowable,
            "evidence": {"segment": segment or listed_from or "pre", "accessions": [], "flags": []}}


def link(cik, symbol, valid_from, valid_to, confidence, knowable=BUILD_TIME):
    return {"security_id": sm.security_id(cik), "symbol": symbol, "valid_from": valid_from, "valid_to": valid_to,
            "asof_date": None, "link_source": "t", "confidence": confidence, "rule_version": sm.LINK_RULE,
            "evidence": {}, "knowable_at": knowable}


def daily(days, close=10.0, volume=1_000_000.0):
    return [{"session_date": d, "open": close, "high": close, "low": close, "close": close, "volume": volume}
            for d in days]


class TestUniverseV2(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")
        master = [seg("0000000001", "2016-01-04", "2018-03-12"),                    # delisted later
                  seg("0000000002", "2020-05-01", None, exchange="NASDAQ"),           # reuses XYZ
                  seg("0000000003", "2016-01-04", None),                              # name-match only
                  seg("0000000004", "2016-01-04", None, stype="uncertain"),
                  seg("0000000005", "2016-01-04", None),                              # penny stock
                  seg("0000000006", "2016-01-04", None, exchange="OTHER")]
        links = [link("0000000001", "XYZ", "2016-01-04", "2018-03-12", "vendor-asof"),
                 link("0000000002", "XYZ", "2020-05-01", None, "sec-tagged"),
                 link("0000000003", "NMC", None, None, "name-match"),
                 link("0000000004", "UNC", None, None, "vendor-asof"),
                 link("0000000005", "PNY", None, None, "vendor-asof"),
                 link("0000000006", "OTH", None, None, "vendor-asof")]
        with ResearchStoreWriter(self.path) as writer:
            sm.write_build(writer, master, links, build_id="s1", mode="static-reference", build_cutoff=BUILD_TIME,
                           fetched_at=BUILD_TIME)
            days = sessions("2016-10-01", "2018-03-09")
            for cik, close in (("0000000001", 10.0), ("0000000003", 10.0), ("0000000004", 10.0),
                               ("0000000005", 4.0), ("0000000006", 10.0)):
                writer.add_bars_v2(security_id=sm.security_id(cik), symbol="X", asof_date="2018-03-09", feed="sip",
                                   bars=daily(days, close), fetched_at=FETCHED, vintage="2026-12-08")
            writer.add_bars_v2(security_id=sm.security_id("0000000002"), symbol="XYZ", asof_date="2021-01-04",
                               feed="sip", bars=daily(sessions("2020-05-01", "2021-03-01"), 30.0),
                               fetched_at=FETCHED, vintage="2026-12-08")
            writer.commit()

    def tearDown(self):
        self.tmp.cleanup()

    def test_survivorship_and_reasons(self):
        with ResearchStoreReaderV2(self.path) as reader:
            builder = uv.UniverseBuilder(reader, build_id="s1", mode="static-reference")
            rows, counts, _cutoff = builder.build_day("2017-06-01")
            self.assertEqual([r["security_id"] for r in rows], [sm.security_id("0000000001")])
            self.assertEqual(rows[0]["symbol"], "XYZ")
            self.assertEqual(rows[0]["mode"], "static-reference")
            self.assertEqual(counts, {"member": 1, "not-listed": 1, "link-name-match": 1, "type-uncertain": 1,
                                      "prior-close-below-5": 1, "exchange-not-allowed": 1})
            rows_2021, counts_2021, _ = builder.build_day("2021-01-05")
            self.assertEqual([r["security_id"] for r in rows_2021], [sm.security_id("0000000002")])
            self.assertEqual(counts_2021["not-listed"], 1)  # the delisted owner of XYZ

    def test_written_rows_carry_mode_and_counts(self):
        with ResearchStoreReaderV2(self.path) as reader:
            rows, counts, cutoff = uv.UniverseBuilder(reader, build_id="s1", mode="static-reference").build_day(
                "2017-06-01")
        with ResearchStoreWriter(self.path) as writer:
            uv.write_day(writer, rows, counts, as_of_date="2017-06-01", mode="static-reference", build_id="s1",
                         cutoff=cutoff, fetched_at=BUILD_TIME)
        with ResearchStoreReaderV2(self.path) as reader:
            view = reader.as_of_v2(BUILD_TIME)
            members = view.universe_v2("2017-06-01", uv.RULE_VERSION, "static-reference")
            self.assertEqual(len(members), 1)
            self.assertEqual(members[0]["inputs"]["confidence"], "vendor-asof")
            self.assertEqual(view.universe_v2_counts("2017-06-01", uv.RULE_VERSION, "static-reference")["member"], 1)
            self.assertEqual(view.universe_v2("2017-06-01", uv.RULE_VERSION, "strict"), [])

    def test_allowing_name_match_is_an_explicit_choice(self):
        with ResearchStoreReaderV2(self.path) as reader:
            builder = uv.UniverseBuilder(reader, build_id="s1", mode="static-reference",
                                         allowed_confidence=("sec-tagged", "vendor-asof", "name-match"))
            rows, _counts, _ = builder.build_day("2017-06-01")
        self.assertEqual(len(rows), 2)

    def test_holdout_dates_are_sealed(self):
        with ResearchStoreReaderV2(self.path) as reader:
            builder = uv.UniverseBuilder(reader, build_id="s1", mode="static-reference")
            with self.assertRaises(SealedReadError):
                builder.build_day("2025-12-02")


class TestStrictPit(unittest.TestCase):
    def test_strict_membership_uses_rows_knowable_at_the_cutoff(self):
        tmp = TempDir()
        try:
            cik = "0000000007"
            master = [seg(cik, "2016-01-04", None, stype="uncertain", knowable="2016-01-04T21:00:00Z", segment="s"),
                      seg(cik, "2016-01-04", None, knowable="2017-03-01T21:00:00Z", segment="s")]   # type known later
            links = [link(cik, "SEC", "2017-03-01", None, "sec-tagged", knowable="2017-03-01T21:00:00Z")]
            with ResearchStoreWriter(tmp.join("r.db")) as writer:
                sm.write_build(writer, master, links, build_id="b", mode="strict", build_cutoff=BUILD_TIME,
                               fetched_at=BUILD_TIME)
                writer.add_bars_v2(security_id=sm.security_id(cik), symbol="SEC", asof_date="2017-06-01", feed="sip",
                                   bars=daily(sessions("2016-09-01", "2017-06-01")), fetched_at=FETCHED,
                                   vintage="2026-12-08")
            with ResearchStoreReaderV2(tmp.join("r.db")) as reader:
                builder = uv.UniverseBuilder(reader, build_id="b", mode="strict")
                _rows, early, _ = builder.build_day("2017-03-01")
                self.assertEqual(early, {"type-uncertain": 1})   # the 2017-03-01 evening cover is not knowable yet
                rows, late, _ = builder.build_day("2017-03-03")
                self.assertEqual(late, {"member": 1})
                self.assertEqual(rows[0]["mode"], "strict")
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
