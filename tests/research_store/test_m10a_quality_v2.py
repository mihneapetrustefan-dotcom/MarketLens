"""
M10A A10: `research-data-quality-v2` — counts and rates only: survivorship per delisting year,
link confidence and unresolved links, bar-validation mismatches, delisting returns computed or
missing with reasons (no values), subtype coverage, development events per type/year/variant,
and ONE holdout count. Synthetic store only.
"""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date

from scripts import research_data_quality as cli
from src.research_store import quality_v2
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir

CAL = ResearchCalendar()
FETCHED = "2026-12-08T12:00:00Z"
BUILD = "sm2-strict-20261208T120000Z"
A, B = "sm2:0000000001:primary", "sm2:0000000002:primary"
CLOSE = 37.25


def master_row(sid, cik, listed_to):
    return {"rule_version": "security-master-v2", "security_id": sid, "cik": cik, "class_key": "primary",
            "listed_from": "2016-01-04", "listed_to": listed_to, "start_basis": "8-A12B",
            "end_basis": "delisting-corroborated-v1", "exchange": "NYSE", "exchange_basis": "dei-cover-v1",
            "security_type": "common_stock", "type_basis": "dei-class-title", "company_name": "X",
            "evidence": {"segment": "2016-01-04"}, "knowable_at": "2016-01-04T21:00:00Z"}


def filing(w, accession, cik, accepted, code):
    w.add_filing_8k(accession=accession, cik=cik, form="8-K", filed_date=accepted[:10], acceptance_datetime=accepted,
                    fetched_at=FETCHED)
    w.add_filing_items(accession=accession, items=[(code, "x")], map_version="t", acceptance_datetime=accepted,
                       fetched_at=FETCHED)


class TestQualityV2(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.store = self.tmp.join("research.db")
        days = [d.isoformat() for d in CAL.sessions(date(2018, 1, 2), date(2018, 6, 29))]
        with ResearchStoreWriter(self.store) as w:
            for sid, symbol, last in ((A, "AAA", "2018-06-29"), (B, "BBB", "2018-03-29")):
                w.add_bars_v2(security_id=sid, symbol=symbol, asof_date=last, feed="sip", fetched_at=FETCHED,
                              vintage="2026-12-08", bars=[{"session_date": d, "open": CLOSE, "high": CLOSE,
                                                           "low": CLOSE, "close": CLOSE, "volume": 1e6}
                                                          for d in days if d <= last])
            w.add_security_master_row(master_row(A, "0000000001", "2018-07-02"), build_id=BUILD, build_mode="strict",
                                      build_cutoff=FETCHED, fetched_at=FETCHED)
            w.add_security_master_row(master_row(B, "0000000002", "2018-04-02"), build_id=BUILD, build_mode="strict",
                                      build_cutoff=FETCHED, fetched_at=FETCHED)
            w.add_ticker_interval({"security_id": A, "symbol": "AAA", "valid_from": "2016-01-04", "valid_to": None,
                                   "link_source": "sec-dei", "confidence": "sec-tagged", "rule_version": "t",
                                   "knowable_at": "2016-01-04T21:00:00Z"}, build_id=BUILD, fetched_at=FETCHED)
            w.add_ticker_interval({"security_id": B, "symbol": "", "valid_from": None, "valid_to": None,
                                   "link_source": "none", "confidence": "unresolved", "rule_version": "t",
                                   "knowable_at": "2016-01-04T21:00:00Z"}, build_id=BUILD, fetched_at=FETCHED)
            w.add_corporate_action_v2(action_type="cash_merger", symbol="AAA", effective_date="2018-07-02",
                                      effective_field="effective_date", details={"rate": 40.0},
                                      knowable_basis="t", knowable_at="2018-07-02T13:30:00Z", fetched_at=FETCHED)
            w.add_bar_validation(security_id=A, symbol="AAA", check_name="covers-asof", outcome="ok",
                                 rule_version="bar-validation-v1", asof_date="2018-06-29")
            w.add_bar_validation(security_id=B, symbol="BBB", check_name="within-listing-end", outcome="mismatch",
                                 rule_version="bar-validation-v1", asof_date="2018-03-29")
            w.add_universe_v2_member(as_of_date="2018-03-01", security_id=A, rule_version="universe-v2",
                                     mode="strict", build_id=BUILD, inputs={}, knowable_at="2018-02-28T21:00:00Z",
                                     fetched_at=FETCHED, cik="0000000001", symbol="AAA")
            filing(w, "0000000001-19-000001", "0000000001", "2019-03-05T21:00:00Z", "5.02")
            filing(w, "0000000001-19-000002", "0000000001", "2019-11-29T12:00:00Z", "2.02")
            filing(w, "0000000001-26-000001", "0000000001", "2026-01-15T21:00:00Z", "2.02")   # holdout
            filing(w, "0000000001-26-000002", "0000000001", "2026-12-04T21:00:00Z", "4.02")   # after 2026-11-30
            w.add_filing_document(accession="0000000001-19-000001", cik="0000000001", item_code="5.02",
                                  rule_version="subtype-rules-v1", subtype="departure:ceo", fields={"role": "ceo"},
                                  matched_rules=["r1"], knowable_at="2019-03-05T21:00:00Z", fetched_at=FETCHED)
            w.commit()

    def test_counts_only_report(self):
        with ResearchStoreReaderV2(self.store) as reader:
            report = quality_v2.build_report(reader)
        s = report["survivorship"]
        self.assertEqual(s["delisted_by_year"], {"2018": {"delisted": 2, "ever_member": 1, "with_v2_bars": 2}})
        self.assertEqual((s["link_confidence"], s["unresolved_links"]), ({"sec-tagged": 1, "unresolved": 1}, 1))
        self.assertEqual(report["bar_mismatches"], 1)
        self.assertEqual(report["delisting_returns"], {"computed:delisting-return-v1:cash_merger": 1,
                                                       "missing:no-documented-consideration": 1})
        self.assertEqual(report["subtypes"], {"5.02|departure:ceo": 1})
        e = report["events"]
        self.assertEqual((e["holdout_event_count"], e["after_holdout_ignored"]), (1, 1))
        self.assertEqual(e["development_by_type_year_variant"]["management|2019|B"], 1)
        self.assertEqual(e["development_by_type_year_variant"]["earnings|2019|A"], 1)
        text = json.dumps(report) + quality_v2.to_markdown(report)
        for value in (str(CLOSE), "40.0", "0.0738"):                  # no price, no rate, no return value
            self.assertNotIn(value, text)
        self.assertIn("count only, no outcome", quality_v2.to_markdown(report))

    def test_script_writes_both_reports(self):
        out_dir = self.tmp.join("reports")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["--store", self.store, "--out", out_dir, "--report", "both"])
        self.assertIn(code, (0, 3), err.getvalue())
        names = sorted(os.listdir(out_dir))
        self.assertEqual(sum(n.startswith("research-data-quality-v2") for n in names), 2)
        self.assertEqual(sum(n.startswith("research-data-quality-v1") for n in names), 2)
        self.assertIn("holdout events (count only): 1", out.getvalue())


if __name__ == "__main__":
    unittest.main()
