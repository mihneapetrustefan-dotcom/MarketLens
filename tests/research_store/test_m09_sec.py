"""
M09 A2: the SEC EDGAR connector, on synthetic fixtures in the documented formats
(master.idx, SGML headers in both layouts, the latest-filings Atom feed). No network:
every response comes from a fake transport. CIKs and company names are fictitious.
"""

import io

import unittest
from contextlib import redirect_stderr, redirect_stdout

from src.research_store import local_secrets
from src.research_store.http import VendorStop
from src.research_store.rate_limit import BudgetExceeded, RateLimiter, RequestBudget, shared_limiter
from src.research_store.reader import ResearchStoreReader
from src.research_store.sec_current import CurrentFeedPoller, UnsafeFeedError, parse_feed
from src.research_store.sec_edgar import (SecEdgarClient, SecFormatError, header_path, ingest_quarter,
                                          parse_header, parse_master_index, quarter_index_path)
from src.research_store.sec_items import ITEM_MAP, MAP_VERSION, REQUIRED_CODES, code_for, map_items
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import (FAKE_CONTACT, FakeClock, FakeTransport, TempDir, fake_limiter,
                                           fake_sec_contact, ok_text)
from src.research_store.http import HttpResponse

MASTER_IDX = """Description:           Master Index of EDGAR Dissemination Feed
Last Data Received:    March 31, 2016
Comments:              webmaster@sec.gov
Anonymous FTP:         ftp://ftp.sec.gov/edgar/
Cloud HTTP:            https://www.sec.gov/Archives/




CIK|Company Name|Form Type|Date Filed|Filename
--------------------------------------------------------------------------------
1000001|ALPHA CORP|8-K|2016-01-04|edgar/data/1000001/0001000001-16-000001.txt
1000001|ALPHA CORP|10-Q|2016-02-01|edgar/data/1000001/0001000001-16-000002.txt
1000002|BETA HOLDINGS|8-K/A|2016-03-10|edgar/data/1000002/0001000002-16-000010.txt
1000002|BETA HOLDINGS|8-K|2016-02-01|edgar/data/1000002/0001000002-16-000005.txt
1000003|GAMMA UTILITY|8-K|2016-02-02|edgar/data/1000003/0001000004-16-000007.txt
1000004|GAMMA UTILITY OPERATING CO|8-K|2016-02-02|edgar/data/1000004/0001000004-16-000007.txt
"""

HDR_TAG_ALPHA = """<SEC-HEADER>0001000001-16-000001.hdr.sgml : 20160104
<ACCEPTANCE-DATETIME>20160104172512
<ACCESSION-NUMBER>0001000001-16-000001
<TYPE>8-K
<PUBLIC-DOCUMENT-COUNT>2
<PERIOD>20160104
<ITEMS>2.02
<ITEMS>9.01
<FILING-DATE>20160104
<DATE-OF-FILING-DATE-CHANGE>20160104
<FILER>
<COMPANY-DATA>
<CONFORMED-NAME>ALPHA CORP
<CIK>0001000001
</COMPANY-DATA>
</FILER>
</SEC-HEADER>
"""

HDR_TEXT_BETA = """<SEC-HEADER>0001000002-16-000005.txt : 20160201
<ACCEPTANCE-DATETIME>20160201080005
ACCESSION NUMBER:\t\t0001000002-16-000005
CONFORMED SUBMISSION TYPE:\t8-K
PUBLIC DOCUMENT COUNT:\t\t3
CONFORMED PERIOD OF REPORT:\t20160201
ITEM INFORMATION:\t\tResults of Operations and Financial Condition
ITEM INFORMATION:\t\tFinancial Statements and Exhibits
ITEM INFORMATION:\t\tA Future Item Title Nobody Mapped
FILED AS OF DATE:\t\t20160201
DATE AS OF CHANGE:\t\t20160201

FILER:

\tCOMPANY DATA:\t
\t\tCOMPANY CONFORMED NAME:\t\t\tBETA HOLDINGS
\t\tCENTRAL INDEX KEY:\t\t\t0001000002
</SEC-HEADER>
"""

HDR_TEXT_BETA_AMENDMENT = HDR_TEXT_BETA.replace("0001000002-16-000005", "0001000002-16-000010") \
    .replace("<ACCEPTANCE-DATETIME>20160201080005", "<ACCEPTANCE-DATETIME>20160310091500") \
    .replace("CONFORMED SUBMISSION TYPE:\t8-K", "CONFORMED SUBMISSION TYPE:\t8-K/A") \
    .replace("FILED AS OF DATE:\t\t20160201", "FILED AS OF DATE:\t\t20160310") \
    .replace("ITEM INFORMATION:\t\tResults of Operations and Financial Condition\n", "") \
    .replace("ITEM INFORMATION:\t\tA Future Item Title Nobody Mapped\n", "")

HDR_TAG_GAMMA = """<SEC-HEADER>0001000004-16-000007.hdr.sgml : 20160202
<ACCEPTANCE-DATETIME>20160202110000
<ACCESSION-NUMBER>0001000004-16-000007
<TYPE>8-K
<PERIOD>20160202
<ITEMS>5.02
<FILING-DATE>20160202
<FILER>
<COMPANY-DATA>
<CONFORMED-NAME>GAMMA UTILITY
<CIK>0001000003
</COMPANY-DATA>
</FILER>
<FILER>
<COMPANY-DATA>
<CONFORMED-NAME>GAMMA UTILITY OPERATING CO
<CIK>0001000004
</COMPANY-DATA>
</FILER>
</SEC-HEADER>
"""

ATOM = """<?xml version="1.0" encoding="ISO-8859-1" ?>
<feed xmlns="http://www.w3.org/2005/Atom">
<title>Latest Filings</title>
<entry>
<title>8-K - ALPHA CORP (0001000001) (Filer)</title>
<link rel="alternate" type="text/html" href="https://www.sec.gov/Archives/edgar/data/1000001/000100000116000001/0001000001-16-000001-index.htm"/>
<summary type="html"> &lt;b&gt;Filed:&lt;/b&gt; 2016-01-04 &lt;b&gt;AccNo:&lt;/b&gt; 0001000001-16-000001 &lt;b&gt;Size:&lt;/b&gt; 25 KB&lt;br&gt;Item 2.02: Results of Operations and Financial Condition&lt;br&gt;Item 9.01: Financial Statements and Exhibits</summary>
<updated>2016-01-04T17:25:12-05:00</updated>
<category scheme="https://www.sec.gov/" label="form type" term="8-K"/>
<id>urn:tag:sec.gov,2008:accession-number=0001000001-16-000001</id>
</entry>
<entry>
<title>10-Q - DELTA INC (0001000009) (Filer)</title>
<updated>2016-01-04T17:20:00-05:00</updated>
<category scheme="https://www.sec.gov/" label="form type" term="10-Q"/>
<id>urn:tag:sec.gov,2008:accession-number=0001000009-16-000001</id>
</entry>
</feed>
"""


def _routes():
    return {
        quarter_index_path(2016, 1): [ok_text(MASTER_IDX)],
        header_path("1000001", "0001000001-16-000001"): [ok_text(HDR_TAG_ALPHA)],
        header_path("1000002", "0001000002-16-000005"): [ok_text(HDR_TEXT_BETA)],
        header_path("1000002", "0001000002-16-000010"): [ok_text(HDR_TEXT_BETA_AMENDMENT)],
        header_path("1000003", "0001000004-16-000007"): [ok_text(HDR_TAG_GAMMA)],
    }


def _client(transport, budget=None, clock=None):
    clock = clock or FakeClock()
    return SecEdgarClient(transport=transport, budget=budget or RequestBudget("sec", 2000),
                          contact=fake_sec_contact(), limiter=fake_limiter(8, 1.0, clock), sleep=clock.sleep)


class TestFormats(unittest.TestCase):
    def test_master_index(self):
        rows = parse_master_index(MASTER_IDX)
        self.assertEqual([r.form for r in rows], ["8-K", "8-K/A", "8-K", "8-K", "8-K"])
        self.assertEqual(rows[0].cik, "0001000001")
        self.assertEqual(rows[0].accession, "0001000001-16-000001")
        self.assertEqual(rows[0].date_filed, "2016-01-04")
        with self.assertRaises(SecFormatError):
            parse_master_index("no header here\n1|x|8-K|2016-01-01|edgar/data/1/x.txt\n")

    def test_header_tag_layout(self):
        header = parse_header(HDR_TAG_ALPHA, "0001000001-16-000001")
        self.assertEqual(header.acceptance_utc, "2016-01-04T22:25:12Z")  # 17:25:12 EST
        self.assertEqual(header.form, "8-K")
        self.assertEqual(header.items, [("2.02", "earnings_results"), ("9.01", "financial_statements_exhibits")])
        self.assertEqual(header.period_of_report, "2016-01-04")

    def test_header_text_layout_maps_titles_and_keeps_unknown_unmapped(self):
        header = parse_header(HDR_TEXT_BETA, "0001000002-16-000005")
        self.assertEqual(header.acceptance_utc, "2016-02-01T13:00:05Z")
        codes = header.items
        self.assertEqual(codes[0], ("2.02", "earnings_results"))
        self.assertEqual(codes[1], ("9.01", "financial_statements_exhibits"))
        self.assertTrue(codes[2][0].startswith("title:"))
        self.assertEqual(codes[2][1], "unmapped")
        self.assertEqual(header.filers, [{"cik": "0001000002", "name": "BETA HOLDINGS"}])

    def test_header_fails_closed(self):
        with self.assertRaises(SecFormatError):
            parse_header(HDR_TAG_ALPHA.replace("<ACCEPTANCE-DATETIME>20160104172512\n", ""))
        with self.assertRaises(SecFormatError):
            parse_header(HDR_TAG_ALPHA, "0001000001-16-999999")

    def test_item_map_v1(self):
        self.assertEqual(MAP_VERSION, "sec-8k-item-map-v1")
        for code in REQUIRED_CODES:
            self.assertIn(code, ITEM_MAP)
        expected = {"1.03": "bankruptcy_or_receivership", "2.02": "earnings_results", "3.01": "delisting_notice",
                    "4.02": "non_reliance_restatement", "5.02": "officer_director_change",
                    "7.01": "reg_fd_disclosure", "8.01": "other_events"}
        for code, event in expected.items():
            self.assertEqual(ITEM_MAP[code][0], event)
        self.assertEqual(code_for("Item 2.02"), "2.02")
        self.assertEqual(map_items(["10.01"]), [("10.01", "unmapped")])
        self.assertEqual(map_items(["2.02", "Item 2.02", "Results of Operations and Financial Condition"]),
                         [("2.02", "earnings_results")])

    def test_current_feed(self):
        entries = parse_feed(ATOM)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].accession, "0001000001-16-000001")
        self.assertEqual(entries[0].updated, "2016-01-04T22:25:12Z")
        self.assertEqual(entries[0].items, [("2.02", "earnings_results"), ("9.01", "financial_statements_exhibits")])
        poller = CurrentFeedPoller(lambda params: ATOM)
        self.assertEqual(len(poller.poll_once()), 1)
        self.assertEqual(poller.poll_once(), [])

    def test_current_feed_refuses_dtd_and_entities(self):
        hostile = '<?xml version="1.0"?><!DOCTYPE f [<!ENTITY x "y">]><feed xmlns="http://www.w3.org/2005/Atom"/>'
        with self.assertRaises(UnsafeFeedError):
            parse_feed(hostile)


class TestLimitsAndRefusals(unittest.TestCase):
    def test_sliding_window_never_exceeds_eight_per_second(self):
        clock = FakeClock()
        limiter = RateLimiter(8, 1.0, clock=clock.clock, sleep=clock.sleep)
        stamps = []
        for _ in range(100):
            limiter.acquire()
            stamps.append(clock.now)
        self.assertLessEqual(limiter.max_in_any_window(stamps), 8)
        self.assertGreaterEqual(clock.now - stamps[0], 11.0)

    def test_shared_limiter_is_process_global(self):
        a = shared_limiter("m09-test-limiter", 8, 1.0)
        self.assertIs(a, shared_limiter("m09-test-limiter", 8, 1.0))
        with self.assertRaises(ValueError):
            shared_limiter("m09-test-limiter", 9, 1.0)

    def test_budget_refuses_before_the_request(self):
        transport = FakeTransport(_routes())
        client = _client(transport, RequestBudget("sec", 1))
        client.quarter_index(2016, 1)
        with self.assertRaises(BudgetExceeded):
            client.filing_header("1000001", "0001000001-16-000001")
        self.assertEqual(len(transport.calls), 1)

    def test_repeated_403_stops_the_run(self):
        transport = FakeTransport({quarter_index_path(2016, 1): [HttpResponse(403)]})
        clock = FakeClock()
        client = _client(transport, clock=clock)
        with self.assertRaises(VendorStop) as ctx:
            client.quarter_index(2016, 1)
        self.assertIn("403", str(ctx.exception))
        self.assertEqual(len(transport.calls), 3)
        self.assertEqual(clock.slept[:2], [2.0, 4.0])

    def test_429_backs_off_then_succeeds(self):
        transport = FakeTransport({quarter_index_path(2016, 1): [HttpResponse(429, b"", {"retry-after": "5"}),
                                                                   ok_text(MASTER_IDX)]})
        clock = FakeClock()
        client = _client(transport, clock=clock)
        self.assertEqual(len(client.quarter_index(2016, 1)), 5)
        self.assertIn(5.0, clock.slept)

    def test_refuses_without_the_contact_and_never_logs_it(self):
        tmp = TempDir()
        try:
            with self.assertRaises(local_secrets.MissingSecretError) as ctx:
                SecEdgarClient(transport=FakeTransport(), budget=RequestBudget("sec", 1), secrets_dir=tmp.path)
            self.assertIn("sec_contact.env", str(ctx.exception))
            with open(tmp.join("sec_contact.env"), "w", encoding="utf-8") as handle:
                handle.write("QUANONIC_SEC_CONTACT_EMAIL=<your e-mail>\n")
            with self.assertRaises(local_secrets.MissingSecretError) as ctx:
                SecEdgarClient(transport=FakeTransport(), budget=RequestBudget("sec", 1), secrets_dir=tmp.path)
            self.assertIn("QUANONIC_SEC_CONTACT_EMAIL", str(ctx.exception))
        finally:
            tmp.cleanup()

    def test_user_agent_is_declared_and_kept_out_of_output(self):
        transport = FakeTransport(_routes())
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            client = _client(transport)
            client.quarter_index(2016, 1)
        self.assertEqual(transport.header_values[0]["User-Agent"], f"Quanonic research {FAKE_CONTACT}")
        self.assertNotIn(FAKE_CONTACT, out.getvalue() + err.getvalue())
        self.assertNotIn(FAKE_CONTACT, repr(client.__dict__) + repr(client.http.__dict__) + str(client.http.stats))


class TestIngestion(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_quarter_end_to_end(self):
        transport = FakeTransport(_routes())
        with ResearchStoreWriter(self.path) as writer:
            run = writer.start_run("sec-edgar")
            counts = ingest_quarter(_client(transport), writer, year=2016, quarter=1, run_id=run,
                                    fetched_at="2026-12-08T12:00:00Z")
        self.assertEqual(counts["accessions"], 4)
        self.assertEqual(counts["headers_fetched"], 4)  # co-registrants share one header request
        self.assertEqual(len(transport.calls), 5)       # + the quarter index
        self.assertEqual(counts["filings_written"], 5)
        self.assertEqual(counts["earnings_events"], 2)
        self.assertEqual(counts["unmapped_items"], 1)
        with ResearchStoreReader(self.path) as reader:
            view = reader.as_of("2026-12-08T12:00:00Z")
            filings = {f["accession"] + "/" + f["cik"]: f for f in view.filings()}
            amendment = filings["0001000002-16-000010/0001000002"]
            self.assertEqual(amendment["amends_accession"], "0001000002-16-000005")  # original processed first
            events = {e["accession"]: e for e in view.earnings_events()}
            self.assertEqual(events["0001000001-16-000001"]["timing"], "post-close")
            self.assertEqual(events["0001000001-16-000001"]["reaction_session"], "2016-01-05")
            self.assertEqual(events["0001000002-16-000005"]["timing"], "pre-open")
            self.assertEqual(events["0001000002-16-000005"]["reaction_session"], "2016-02-01")
            # the amendment's items are not knowable before its own acceptance
            early = reader.as_of("2016-03-10T14:14:59Z").filing_items("0001000002-16-000010")
            self.assertEqual(early, [])

    def test_stop_and_resume_without_repeating_requests(self):
        routes = _routes()
        routes[header_path("1000003", "0001000004-16-000007")] = [HttpResponse(403)]
        transport = FakeTransport(routes)
        with ResearchStoreWriter(self.path) as writer:
            run = writer.start_run("sec-edgar")
            with self.assertRaises(VendorStop):
                ingest_quarter(_client(transport), writer, year=2016, quarter=1, run_id=run)
            self.assertEqual(writer.latest_checkpoint("sec-edgar", "sec-8k:2016Q1")["state"], "stopped")
        stored_before = self._count("rs_filings_8k")
        self.assertEqual(stored_before, 2)  # ALPHA and BETA (before the stop) were committed
        resumed = FakeTransport(_routes())
        with ResearchStoreWriter(self.path) as writer:
            run = writer.start_run("sec-edgar")
            counts = ingest_quarter(_client(resumed), writer, year=2016, quarter=1, run_id=run)
        self.assertEqual(counts["already_stored"], 2)
        self.assertEqual(len(resumed.calls), 3)  # the index + the two headers never fetched
        again = FakeTransport(_routes())
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_quarter(_client(again), writer, year=2016, quarter=1, run_id="r3")
        self.assertEqual(counts.get("skipped"), "quarter already done")
        self.assertEqual(again.calls, [])
        self.assertEqual(self._count("rs_filings_8k"), 5)

    def test_cik_filter(self):
        transport = FakeTransport(_routes())
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_quarter(_client(transport), writer, year=2016, quarter=1, run_id="r",
                                    cik_filter={"1000001"})
        self.assertEqual(counts["accessions"], 1)
        self.assertEqual(len(transport.calls), 2)

    def _count(self, table):
        with ResearchStoreReader(self.path) as reader:
            return reader.counts()[table]


class TestSecrets(unittest.TestCase):
    def test_secret_never_prints(self):
        secret = local_secrets.Secret("value-that-must-not-print")
        self.assertEqual(str(secret), "[REDACTED]")
        self.assertEqual(repr({"k": secret}), "{'k': [REDACTED]}")
        self.assertEqual(secret.reveal(), "value-that-must-not-print")

    def test_file_status_is_metadata_only(self):
        tmp = TempDir()
        try:
            self.assertEqual(local_secrets.file_status("alpaca.env", tmp.path),
                             {"file": "alpaca.env", "exists": False, "non_empty": False})
            with open(tmp.join("alpaca.env"), "w", encoding="utf-8") as handle:
                handle.write("ALPACA_API_KEY_ID=x\n")
            self.assertEqual(local_secrets.file_status("alpaca.env", tmp.path)["non_empty"], True)
        finally:
            tmp.cleanup()

    def test_errors_name_the_variable_never_the_value(self):
        tmp = TempDir()
        try:
            with open(tmp.join("alpaca.env"), "w", encoding="utf-8") as handle:
                handle.write("# keys\nALPACA_API_KEY_ID = 'abc-visible-value'\n")
            with self.assertRaises(local_secrets.MissingSecretError) as ctx:
                local_secrets.load_alpaca(tmp.path)
            self.assertIn("ALPACA_API_SECRET_KEY", str(ctx.exception))
            self.assertNotIn("abc-visible-value", str(ctx.exception))
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()

