"""
M10A A2: `security-master-v2` from SEC listing evidence. Scenarios: acquisition delisting,
bankruptcy, voluntary Form 25, exchange move, rename, reused ticker, never-tagged company,
an uncorroborated Form 25, trading cessation, and point-in-time reads with planted future rows.
Synthetic evidence and stores in temp folders only.
"""

import unittest

from src.research_store import security_master as sm
from src.research_store import sec_listing as sl
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.sec_edgar import IndexEntry, quarter_index_path
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import FakeTransport, TempDir, ok_json, ok_text
from tests.research_store.test_m09_sec import _client

FETCHED = "2026-12-08T12:00:00Z"
BUILD = "2026-12-13T00:00:00Z"


def ev(cik, form, filed, *, knowable=None, exchange=None, accession=None, role="subject"):
    kind = sl.event_kind(form)
    return {"cik": cik, "accession": accession or f"{cik[-4:]}-{form}-{filed}", "form": form, "event_kind": kind,
            "role": role, "exchange": exchange or sl.CERT_FORMS.get(form.split("/")[0]),
            "exchange_basis": "listing-forms-v1:cert-form" if form in sl.CERT_FORMS else (
                "exchange-filer-name-v1" if exchange else None),
            "filed_date": filed, "effective_date": sl.effective_date(form, filed),
            "knowable_at": knowable or f"{filed}T21:00:00Z", "acceptance_datetime": None}


def cover(cik, filed, symbol, exchange="NYSE", title="Common Stock", accession=None):
    return {"cik": cik, "accession": accession or f"{cik}-c-{filed}", "form": "10-K", "class_title": title,
            "trading_symbol": symbol, "exchange_name": exchange, "exchange": exchange, "parse_source": "r1",
            "knowable_at": f"{filed}T21:00:00Z"}


def segments(events, notices=(), sessions=None):
    evidence = sm.Evidence("0000000001", events=list(events), notices=list(notices))
    segs, notes = sm.build_segments(evidence, sessions=sessions)
    return segs, notes


class TestSegments(unittest.TestCase):
    CIK = "0000000001"

    def test_acquisition_delisting_closed_by_form_15(self):
        segs, _ = segments([ev(self.CIK, "8-A12B", "2016-03-01"), ev(self.CIK, "CERTNYS", "2016-03-02"),
                            ev(self.CIK, "25-NSE", "2020-06-01", exchange="NYSE"),
                            ev(self.CIK, "15-12B", "2020-06-15")])
        self.assertEqual(len(segs), 1)
        self.assertEqual((segs[0].listed_from, segs[0].listed_to, segs[0].exchange),
                         ("2016-03-01", "2020-06-11", "NYSE"))
        self.assertIn("15-12B", segs[0].end_basis)
        self.assertEqual(segs[0].end_knowable, "2020-06-15T21:00:00Z")  # knowable when corroborated

    def test_bankruptcy_closed_by_item_301(self):
        notice = {"cik": self.CIK, "accession": "n1", "filed_date": "2019-01-10", "knowable_at": "2019-01-10T13:00:00Z"}
        segs, _ = segments([ev(self.CIK, "8-A12B", "2017-05-01"), ev(self.CIK, "CERTNAS", "2017-05-01"),
                            ev(self.CIK, "25-NSE", "2019-01-15", exchange="NASDAQ")], [notice])
        self.assertEqual(segs[0].listed_to, "2019-01-25")
        self.assertIn("8-K-3.01", segs[0].end_basis)
        self.assertEqual(segs[0].end_knowable, "2019-01-15T21:00:00Z")

    def test_voluntary_form_25(self):
        segs, _ = segments([ev(self.CIK, "8-A12B", "2016-01-05"), ev(self.CIK, "25", "2021-05-03"),
                            ev(self.CIK, "15-12B", "2021-05-14")])
        self.assertEqual(segs[0].listed_to, "2021-05-13")

    def test_exchange_move_is_one_security_two_segments(self):
        segs, notes = segments([ev(self.CIK, "8-A12B", "2016-02-01"), ev(self.CIK, "CERTNYS", "2016-02-01"),
                                ev(self.CIK, "8-A12B", "2018-07-02"), ev(self.CIK, "CERTNAS", "2018-07-03"),
                                ev(self.CIK, "25", "2018-07-01", exchange="NYSE")])
        self.assertEqual([(s.listed_from, s.listed_to, s.exchange) for s in segs],
                         [("2016-02-01", "2018-07-02", "NYSE"), ("2018-07-02", None, "NASDAQ")])
        self.assertEqual(notes["consumed_by_move"], 1)

    def test_uncorroborated_form_25_closes_nothing(self):
        segs, notes = segments([ev(self.CIK, "8-A12B", "2016-02-01"), ev(self.CIK, "25-NSE", "2019-03-01")])
        self.assertIsNone(segs[0].listed_to)
        self.assertEqual(notes["uncorroborated_delistings"], 1)

    def test_amendments_never_open_or_close(self):
        segs, _ = segments([ev(self.CIK, "8-A12B/A", "2016-02-01")])
        self.assertEqual(segs, [])

    def test_trading_cessation_corroborates(self):
        sessions = ["2019-02-25", "2019-02-26", "2019-02-27", "2019-02-28"]
        segs, _ = segments([ev(self.CIK, "8-A12B", "2016-02-01"), ev(self.CIK, "25-NSE", "2019-02-19")], sessions=sessions)
        self.assertEqual(segs[0].listed_to, "2019-03-01")
        self.assertIn("trading-cessation", segs[0].end_basis)
        still = sessions + ["2019-03-04"]
        segs, _ = segments([ev(self.CIK, "8-A12B", "2016-02-01"), ev(self.CIK, "25-NSE", "2019-02-19")], sessions=still)
        self.assertIsNone(segs[0].listed_to)

    def test_cessation_needs_visible_sessions(self):
        """Part B (F-B1 sample): bars after the last development day are sealed, so a Form 25 in the holdout,
        or one whose 5 sessions reach past 2025-11-30, is not corroborated by the missing bars."""
        sessions = ["2025-11-17", "2025-11-18", "2025-11-19", "2025-11-20", "2025-11-21"]
        start = ev(self.CIK, "8-A12B", "2016-02-01")
        for form25 in ("2026-03-02", "2025-11-14"):      # effective 2026-03-12 / 2025-11-24 (+10 days)
            segs, notes = segments([start, ev(self.CIK, "25-NSE", form25)], sessions=sessions)
            self.assertIsNone(segs[0].listed_to, form25)
            self.assertEqual(notes["uncorroborated_delistings"], 1)
        # the 5 sessions inside the visible range: cessation still corroborates
        segs, _ = segments([start, ev(self.CIK, "25-NSE", "2025-11-10")], sessions=sessions[:2])
        self.assertEqual(segs[0].listed_to, "2025-11-20")
        self.assertIn("trading-cessation", segs[0].end_basis)
        # an explicit later limit (an unsealed build) reads the holdout window
        evidence = sm.Evidence(self.CIK, events=[start, ev(self.CIK, "25-NSE", "2026-03-02")])
        segs, _ = sm.build_segments(evidence, sessions=sessions, sessions_until="2026-11-30")
        self.assertEqual(segs[0].listed_to, "2026-03-12")

    def test_never_tagged_company_delisted(self):
        segs, _ = segments([ev(self.CIK, "25-NSE", "2017-04-03", exchange="NYSE"), ev(self.CIK, "15-12B", "2017-04-20")])
        self.assertEqual((segs[0].listed_from, segs[0].listed_to, segs[0].start_basis),
                         (None, "2017-04-13", "listed-before-evidence"))
        self.assertEqual(segs[0].start_knowable, "2017-04-20T21:00:00Z")  # nothing knowable before the proof


class TestBuild(unittest.TestCase):
    def test_never_tagged_company_evidenced_by_its_cover(self):
        evidence = sm.group_evidence([], covers=[cover("0000000002", "2020-02-20", "OLDCO")])
        master, links, counts = sm.build(evidence, mode="strict", build_time=BUILD)
        self.assertEqual(counts["dei_only_ciks"], 1)
        self.assertEqual(master[-1]["listed_from"], None)
        self.assertEqual(master[-1]["exchange"], "NYSE")
        self.assertEqual(master[-1]["security_type"], "common_stock")
        self.assertTrue(all(r["knowable_at"] >= "2020-02-20T21:00:00Z" for r in master))
        self.assertEqual([(l["symbol"], l["confidence"]) for l in links], [("OLDCO", "sec-tagged")])

    def test_rename_is_two_sec_tagged_runs_and_pit(self):
        cik = "0000000003"
        evidence = sm.group_evidence([ev(cik, "8-A12B", "2016-01-04"), ev(cik, "CERTNYS", "2016-01-04")],
                                     covers=[cover(cik, "2020-02-20", "OLD"), cover(cik, "2021-02-20", "OLD"),
                                             cover(cik, "2022-02-22", "NEW")])
        _master, links, _ = sm.build(evidence, mode="strict", build_time=BUILD)
        visible_2021 = [l for l in links if l["knowable_at"] <= "2021-12-31T00:00:00Z"]
        self.assertEqual({(l["symbol"], l["valid_to"]) for l in visible_2021}, {("OLD", None)})
        visible_2023 = [l for l in links if l["knowable_at"] <= "2023-01-01T00:00:00Z"]
        self.assertIn(("OLD", "2022-02-22"), {(l["symbol"], l["valid_to"]) for l in visible_2023})
        self.assertIn(("NEW", None), {(l["symbol"], l["valid_to"]) for l in visible_2023})

    def test_reused_ticker_belongs_to_two_securities_at_different_times(self):
        old, new = "0000000004", "0000000005"
        evidence = sm.group_evidence(
            [ev(old, "8-A12B", "2016-01-04"), ev(old, "CERTNYS", "2016-01-04"), ev(old, "25-NSE", "2018-03-01"),
             ev(old, "15-12B", "2018-03-12"), ev(new, "8-A12B", "2020-05-01"), ev(new, "CERTNAS", "2020-05-01")],
            covers=[cover(new, "2021-03-01", "XYZ", exchange="NASDAQ")])
        vendor = sm.VendorReference(asof_links={(sm.security_id(old), "XYZ"): {
            "ok": True, "first": "2016-01-04", "last_exclusive": "2018-03-11", "asof": "2018-03-09"}})
        _master, links, _ = sm.build(evidence, mode="static-reference", build_time=BUILD, vendor=vendor)
        xyz = sorted((l["security_id"], l["valid_from"], l["valid_to"], l["confidence"]) for l in links
                     if l["symbol"] == "XYZ")
        self.assertEqual(xyz, [(sm.security_id(old), "2016-01-04", "2018-03-11", "vendor-asof"),
                               (sm.security_id(new), "2021-03-01", None, "sec-tagged")])

    def test_strict_mode_refuses_vendor_data_and_has_no_vendor_links(self):
        with self.assertRaises(ValueError):
            sm.build({}, mode="strict", build_time=BUILD, vendor=sm.VendorReference())
        cik = "0000000006"
        evidence = sm.group_evidence([ev(cik, "8-A12B", "2016-01-04")])
        _master, links, _ = sm.build(evidence, mode="strict", build_time=BUILD)
        self.assertEqual([l["confidence"] for l in links], ["unresolved"])

    def test_multi_class_company(self):
        cik = "0000000007"
        evidence = sm.group_evidence([ev(cik, "8-A12B", "2016-01-04"), ev(cik, "CERTNAS", "2016-01-04")],
                                     covers=[cover(cik, "2020-02-01", "GOOGL", "NASDAQ", "Class A Common Stock", "a1"),
                                             cover(cik, "2020-02-01", "GOOG", "NASDAQ", "Class C Capital Stock", "a1"),
                                             cover(cik, "2020-02-01", "GOOB", "NASDAQ", "Class B Common Stock", "a1")])
        master, _links, counts = sm.build(evidence, mode="static-reference", build_time=BUILD)
        self.assertEqual(counts["multi_class_ciks"], 1)
        self.assertEqual(len({r["security_id"] for r in master}), 2)  # two common classes (capital stock: no keyword)
        self.assertTrue(all("multi-class-shared-interval" in r["evidence"]["flags"] for r in master))

    def test_name_candidates_and_link_candidates(self):
        cik = "0000000008"
        evidence = sm.group_evidence([ev(cik, "8-A12B", "2016-01-04"), ev(cik, "25-NSE", "2019-06-03"),
                                      ev(cik, "15-12B", "2019-06-20")],
                                     names=[(cik, "2016-01-04", "ACME WIDGETS INC /DE/")])
        vendor = sm.VendorReference(assets=[{"symbol": "ACW", "name": "Acme Widgets, Inc. Common Stock"}],
                                    merger_actions=[{"acquiree_symbol": "ACW", "effective_date": "2019-06-12"}])
        master, links, _ = sm.build(evidence, mode="static-reference", build_time=BUILD, vendor=vendor)
        self.assertEqual([(l["symbol"], l["confidence"]) for l in links], [("ACW", "name-match")])
        candidates = sm.link_candidates(master, evidence, vendor, today="2026-12-13")
        self.assertEqual({(c["symbol"], c["asof_date"], c["candidate_source"]) for c in candidates},
                         {("ACW", "2019-06-12", "vendor-action-date-match")})


class TestIngestionAndPit(unittest.TestCase):
    INDEX = """Description:           Master Index of EDGAR Dissemination Feed

CIK|Company Name|Form Type|Date Filed|Filename
--------------------------------------------------------------------------------
1000001|ALPHA CORP|8-A12B|2016-01-04|edgar/data/1000001/0001000001-16-000001.txt
1000001|ALPHA CORP|CERTNYS|2016-01-05|edgar/data/1000001/0000876661-16-000002.txt
1000001|ALPHA CORP|25-NSE|2016-02-01|edgar/data/1000001/0000876661-16-000009.txt
876661|NEW YORK STOCK EXCHANGE LLC|25-NSE|2016-02-01|edgar/data/876661/0000876661-16-000009.txt
1000001|ALPHA CORP|15-12B|2016-02-12|edgar/data/1000001/0001000001-16-000010.txt
1000002|BETA INC|10-K|2016-02-20|edgar/data/1000002/0001000002-16-000003.txt
1000002|BETA INC|8-K|2016-02-20|edgar/data/1000002/0001000002-16-000004.txt
"""

    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_classify_group_roles(self):
        group = [IndexEntry("0001000001", "ALPHA CORP", "25-NSE", "2016-02-01", "x", "0000876661-16-000009"),
                 IndexEntry("0000876661", "NEW YORK STOCK EXCHANGE LLC", "25-NSE", "2016-02-01", "x",
                            "0000876661-16-000009")]
        events = {e["cik"]: e for e in sl.classify_group(group)}
        self.assertEqual(events["0001000001"]["role"], "subject")
        self.assertEqual(events["0000876661"]["role"], "exchange")
        self.assertEqual(events["0001000001"]["exchange"], "NYSE")
        self.assertEqual(events["0001000001"]["effective_date"], "2016-02-11")

    def test_quarter_ingest_once_and_pit_reads(self):
        transport = FakeTransport({quarter_index_path(2016, 1): [ok_text(self.INDEX)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = sl.ingest_listing_quarter(_client(transport), writer, year=2016, quarter=1, run_id="r",
                                               fetched_at=FETCHED, cover_since="2016-01-01")
            again = sl.ingest_listing_quarter(_client(transport), writer, year=2016, quarter=1, run_id="r",
                                              fetched_at=FETCHED)
        self.assertEqual(counts["listing_events"], 5)
        self.assertEqual(counts["cover_candidates"], 1)
        self.assertIn("skipped", again)
        self.assertEqual(len(transport.calls), 1)
        with ResearchStoreReaderV2(self.path) as reader:
            before = reader.as_of_v2("2016-02-05T00:00:00Z")
            evidence = sm.gather_evidence(before)
            segs, _ = sm.build_segments(evidence["0001000001"])
            self.assertEqual([(s.listed_from, s.listed_to) for s in segs], [("2016-01-04", None)])
            after = reader.as_of_v2("2016-03-01T00:00:00Z")
            segs, _ = sm.build_segments(sm.gather_evidence(after)["0001000001"])
            self.assertEqual([(s.listed_from, s.listed_to) for s in segs], [("2016-01-04", "2016-02-11")])

    def test_submissions_give_exact_acceptance_and_win(self):
        payload = {"cik": "1000001", "name": "ALPHA CORP", "filings": {"recent": {
            "accessionNumber": ["0001000001-16-000001", "0001000001-16-000011"],
            "filingDate": ["2016-01-04", "2016-03-01"], "reportDate": ["", "2015-12-31"],
            "acceptanceDateTime": ["2016-01-04T15:01:02.000Z", "2016-03-01T21:30:00.000Z"],
            "form": ["8-A12B", "10-K"], "fileNumber": ["001-1", "001-1"], "items": ["", ""],
            "primaryDocument": ["a.htm", "k.htm"]}, "files": []}}
        transport = FakeTransport({quarter_index_path(2016, 1): [ok_text(self.INDEX)],
                                   "/submissions/CIK0001000001.json": [ok_json(payload)]})
        with ResearchStoreWriter(self.path) as writer:
            sl.ingest_listing_quarter(_client(transport), writer, year=2016, quarter=1, run_id="r", fetched_at=FETCHED)
            counts = sl.ingest_submissions(_client(transport), writer, ciks=["1000001"], run_id="r",
                                           fetched_at=FETCHED)
            again = sl.ingest_submissions(_client(transport), writer, ciks=["1000001"], run_id="r",
                                          fetched_at=FETCHED)
        self.assertEqual(counts["requests"], 1)
        self.assertEqual(again["skipped_done"], 1)
        with ResearchStoreReaderV2(self.path) as reader:
            view = reader.as_of_v2("2016-01-04T16:00:00Z")   # after acceptance, before the end of the day
            rows = sm.best_dated(view.listing_events("0001000001"))
            self.assertEqual([r["acceptance_datetime"] for r in rows], ["2016-01-04T15:01:02Z"])
            index = view.filing_index("0001000001", forms=["8-A12B"])
            self.assertEqual(index[0]["knowable_basis"], "sec-acceptance")

    def test_cover_parsers(self):
        r1 = ("<table><tr><td>Title of 12(b) Security</td><td>Class A Common Stock</td></tr>"
              "<tr><td>Trading Symbol</td><td>AAA</td></tr><tr><td>Security Exchange Name</td><td>NYSE</td></tr>"
              "<tr><td>Title of 12(b) Security</td><td>5% Notes due 2030</td></tr>"
              "<tr><td>Trading Symbol</td><td>AAA30</td></tr><tr><td>Security Exchange Name</td><td>NYSE</td></tr>"
              "</table>")
        facts = sl.parse_cover_r1(r1)
        self.assertEqual([f["trading_symbol"] for f in facts], ["AAA", "AAA30"])
        ix = ('<ix:nonNumeric name="dei:TradingSymbol" contextRef="c1">BBB</ix:nonNumeric>'
              '<ix:nonNumeric name="dei:Security12bTitle" contextRef="c1">Common Stock</ix:nonNumeric>'
              '<ix:nonNumeric name="dei:SecurityExchangeName" contextRef="c1">NASDAQ</ix:nonNumeric>')
        self.assertEqual(sl.parse_cover_ixbrl(ix), [{"trading_symbol": "BBB", "class_title": "Common Stock",
                                                      "exchange_name": "NASDAQ"}])
        self.assertEqual(sl.dei_exchange("NYSEAMER"), "AMEX")
        self.assertEqual(sl.dei_exchange("The Nasdaq Stock Market LLC"), "NASDAQ")
        self.assertEqual(sl.dei_exchange("Chicago Board Options Exchange"), "OTHER")

    def test_cover_ingest_falls_back_to_primary_document(self):
        target = {"cik": "0001000002", "accession": "0001000002-20-000003", "form": "10-K",
                  "primary_document": "k.htm", "knowable_at": "2020-02-20T21:00:00Z", "filed_date": "2020-02-20"}
        ix = '<ix:nonNumeric name="dei:TradingSymbol" contextRef="c1">bbb</ix:nonNumeric>'
        transport = FakeTransport({sl.archive_path("0001000002", target["accession"], "k.htm"): [ok_text(ix)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = sl.ingest_cover_facts(_client(transport), writer, targets=[target], run_id="r", fetched_at=FETCHED)
            again = sl.ingest_cover_facts(_client(transport), writer, targets=[target], run_id="r", fetched_at=FETCHED)
        self.assertEqual((counts["requests"], counts["ixbrl"], counts["facts"]), (2, 1, 1))
        self.assertEqual(again["already_stored"], 1)
        with ResearchStoreReaderV2(self.path) as reader:
            facts = reader.as_of_v2(FETCHED).cover_facts("0001000002")
        self.assertEqual(facts[0]["trading_symbol"], "BBB")

    def test_select_cover_targets(self):
        index = [{"cik": "1", "accession": "k1", "form": "10-K", "filed_date": "2020-02-01", "knowable_at": "x"},
                 {"cik": "1", "accession": "q1", "form": "10-Q", "filed_date": "2020-05-01", "knowable_at": "x"},
                 {"cik": "1", "accession": "q2", "form": "10-Q", "filed_date": "2020-08-01", "knowable_at": "x"},
                 {"cik": "1", "accession": "k0", "form": "10-K", "filed_date": "2018-02-01", "knowable_at": "x"}]
        events = [{"cik": "1", "role": "subject", "form": "8-A12B", "filed_date": "2020-06-01"}]
        picked = [t["accession"] for t in sl.select_cover_targets(index, events)]
        self.assertEqual(picked, ["k1", "q2"])

    def test_strict_master_rows_are_versioned_and_pit(self):
        cik = "0000000009"
        evidence = sm.group_evidence([ev(cik, "8-A12B", "2016-01-04"), ev(cik, "CERTNYS", "2016-01-06"),
                                      ev(cik, "25-NSE", "2023-01-03"), ev(cik, "15-12B", "2023-01-17")])
        master, links, _ = sm.build(evidence, mode="strict", build_time=BUILD)
        with ResearchStoreWriter(self.path) as writer:
            sm.write_build(writer, master, links, build_id="b1", mode="strict", build_cutoff=BUILD, fetched_at=BUILD)
        with ResearchStoreReaderV2(self.path) as reader:
            self.assertEqual(reader.as_of_v2("2016-01-05T00:00:00Z").security_master("b1"), [])  # CERT not yet
            mid = reader.as_of_v2("2022-06-01T00:00:00Z").security_master("b1")
            self.assertEqual([(r["listed_from"], r["listed_to"], r["exchange"]) for r in mid],
                             [("2016-01-04", None, "NYSE")])   # the planted 2023 delisting is invisible
            late = reader.as_of_v2("2023-02-01T00:00:00Z").security_master("b1")
            self.assertEqual([(r["listed_from"], r["listed_to"]) for r in late], [("2016-01-04", "2023-01-13")])
            self.assertEqual(reader.static_security_master("b1"), [])  # a strict build is not static reference


if __name__ == "__main__":
    unittest.main()
