"""
M10A Part B (`server-error-skip-v1`): one SEC document that keeps answering HTTP 5xx (measured on the
Part B sample: an R1 cover page answered 504 on every attempt) must not stop the cover or subtype
step for ever. The R1 page gets one 5xx back-off, then the primary document is read; a document that
still fails is counted, gets no fact (a later run retries it) and the step goes on; three failing
documents in a row stop the run (an outage). 403 refusals, 429s and network errors keep stopping the
run exactly as before.
"""

import unittest

from src.research_store import sec_listing as sl
from src.research_store import subtypes
from src.research_store.http import (HttpResponse, MAX_CONSECUTIVE_SERVER_FAILURES, ServerErrorStop,
                                     TransportError, VendorHttp, VendorStop)
from src.research_store.rate_limit import RequestBudget
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import FakeClock, FakeTransport, TempDir, fake_limiter, ok_text
from tests.research_store.test_m09_sec import _client

FETCHED = "2026-12-08T12:00:00Z"
R1 = ("<table><tr><td>Title of 12(b) Security</td><td>Common Stock</td></tr>"
      "<tr><td>Trading Symbol</td><td>AAA</td></tr><tr><td>Security Exchange Name</td><td>NYSE</td></tr></table>")
IX = ('<ix:nonNumeric name="dei:TradingSymbol" contextRef="c1">BBB</ix:nonNumeric>'
      '<ix:nonNumeric name="dei:SecurityExchangeName" contextRef="c1">NASDAQ</ix:nonNumeric>')
E504 = HttpResponse(504, b"")


def cover_target(n, primary="p.htm"):
    return {"cik": "0001000001", "accession": f"0001000001-19-{n:06d}", "form": "10-Q", "primary_document": primary,
            "knowable_at": "2019-08-07T20:00:00Z", "filed_date": "2019-08-07"}


def r1_path(t):
    return sl.archive_path(t["cik"], t["accession"], "R1.htm")


def doc_path(t):
    return sl.archive_path(t["cik"], t["accession"], t["primary_document"])


class Raising:
    def __init__(self):
        self.calls = 0

    def get(self, url, headers, params=None):
        self.calls += 1
        raise TransportError("ConnectionError")


class TestVendorHttp(unittest.TestCase):
    def http(self, transport, attempts=5):
        clock = FakeClock()
        return VendorHttp("sec-edgar", transport=transport, limiter=fake_limiter(8, 1.0, clock),
                          budget=RequestBudget("sec", 100), headers_factory=lambda: {}, sleep=clock.sleep,
                          attempts=attempts)

    def test_a_persistent_5xx_is_a_server_error_stop(self):
        transport = FakeTransport({"/x": [E504]})
        with self.assertRaises(ServerErrorStop) as caught:
            self.http(transport).get("https://www.sec.gov/x")
        self.assertIsInstance(caught.exception, VendorStop)          # the orchestrator still sees a stop
        self.assertEqual((len(transport.calls), caught.exception.status), (6, 504))
        transport = FakeTransport({"/x": [E504]})
        with self.assertRaises(ServerErrorStop):
            self.http(transport).get("https://www.sec.gov/x", attempts_5xx=1)
        self.assertEqual(len(transport.calls), 2)

    def test_refusals_and_network_errors_are_not_server_errors(self):
        transport = FakeTransport({"/x": [HttpResponse(403, b"")]})
        with self.assertRaises(VendorStop) as caught:
            self.http(transport).get("https://www.sec.gov/x", attempts_5xx=0)
        self.assertNotIsInstance(caught.exception, ServerErrorStop)
        self.assertIn("403", str(caught.exception))
        transport = FakeTransport({"/x": [HttpResponse(429, b"")]})
        with self.assertRaises(VendorStop) as caught:
            self.http(transport).get("https://www.sec.gov/x", attempts_5xx=0)
        self.assertNotIsInstance(caught.exception, ServerErrorStop)
        self.assertEqual(len(transport.calls), 6)                     # 429 keeps every back-off
        raising = Raising()
        with self.assertRaises(VendorStop) as caught:
            self.http(raising).get("https://www.sec.gov/x", attempts_5xx=0)
        self.assertNotIsInstance(caught.exception, ServerErrorStop)
        self.assertEqual(raising.calls, 6)

    def test_a_5xx_then_success_returns_the_response(self):
        transport = FakeTransport({"/x": [E504, ok_text("fine")]})
        self.assertEqual(self.http(transport).get("https://www.sec.gov/x", attempts_5xx=1).text(), "fine")


class TestCoverStep(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.path = self.tmp.join("research.db")

    def facts(self):
        with ResearchStoreReaderV2(self.path) as reader:
            return reader.as_of_v2(FETCHED).cover_facts()

    def test_an_r1_that_keeps_failing_falls_back_to_the_primary_document(self):
        bad, good = cover_target(1), cover_target(2)
        transport = FakeTransport({r1_path(bad): [E504], doc_path(bad): [ok_text(IX)], r1_path(good): [ok_text(R1)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = sl.ingest_cover_facts(_client(transport), writer, targets=[bad, good], run_id="r",
                                           fetched_at=FETCHED)
        self.assertEqual((counts["r1_5xx"], counts["ixbrl"], counts["r1"], counts["failed_5xx"]), (1, 1, 1, 0))
        self.assertEqual([c["path"] for c in transport.calls], [r1_path(bad)] * 2 + [doc_path(bad), r1_path(good)])
        self.assertEqual(sorted(f["trading_symbol"] for f in self.facts()), ["AAA", "BBB"])

    def test_a_document_that_keeps_failing_is_skipped_and_retried_later(self):
        bad, good = cover_target(1), cover_target(2)
        transport = FakeTransport({r1_path(bad): [E504], doc_path(bad): [E504], r1_path(good): [ok_text(R1)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = sl.ingest_cover_facts(_client(transport), writer, targets=[bad, good], run_id="r",
                                           fetched_at=FETCHED)
        self.assertEqual((counts["failed_5xx"], counts["r1"]), (1, 1))
        self.assertEqual({f["accession"] for f in self.facts()}, {good["accession"]})   # no fact for the failure
        again = FakeTransport({r1_path(bad): [ok_text(R1)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = sl.ingest_cover_facts(_client(again), writer, targets=[bad, good], run_id="r2",
                                           fetched_at=FETCHED)
        self.assertEqual((counts["already_stored"], counts["r1"]), (1, 1))
        self.assertEqual([c["path"] for c in again.calls], [r1_path(bad)])

    def test_three_failing_documents_in_a_row_stop_the_run(self):
        targets = [cover_target(n) for n in range(1, 6)]
        routes = {}
        for t in targets:
            routes[r1_path(t)] = [E504]
            routes[doc_path(t)] = [E504]
        transport = FakeTransport(routes)
        with ResearchStoreWriter(self.path) as writer:
            with self.assertRaises(ServerErrorStop) as caught:
                sl.ingest_cover_facts(_client(transport), writer, targets=targets, run_id="r", fetched_at=FETCHED)
        self.assertIn(f"{MAX_CONSECUTIVE_SERVER_FAILURES} documents in a row", str(caught.exception))
        touched = {c["path"] for c in transport.calls}
        self.assertNotIn(r1_path(targets[3]), touched)              # stopped after the third
        self.assertEqual(self.facts(), [])

    def test_an_r1_failure_is_never_recorded_as_no_cover(self):
        # B3 review F10: R1 answers 5xx, the primary document has no dei fact -> no permanent `none` row.
        bad = cover_target(1)
        transport = FakeTransport({r1_path(bad): [E504], doc_path(bad): [ok_text("<html>no cover</html>")]})
        with ResearchStoreWriter(self.path) as writer:
            counts = sl.ingest_cover_facts(_client(transport), writer, targets=[bad], run_id="r", fetched_at=FETCHED)
            self.assertFalse(writer.has_cover_facts(bad["accession"]))
        self.assertEqual((counts["r1_5xx"], counts["r1_5xx_retry"], counts["no_cover"]), (1, 1, 0))
        again = FakeTransport({r1_path(bad): [ok_text(R1)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = sl.ingest_cover_facts(_client(again), writer, targets=[bad], run_id="r2", fetched_at=FETCHED)
        self.assertEqual((counts["already_stored"], counts["r1"]), (0, 1))
        self.assertEqual([f["trading_symbol"] for f in self.facts()], ["AAA"])

    def test_an_r1_failure_without_a_primary_document_is_skipped(self):
        bad = cover_target(1, primary=None)
        transport = FakeTransport({r1_path(bad): [E504]})
        with ResearchStoreWriter(self.path) as writer:
            counts = sl.ingest_cover_facts(_client(transport), writer, targets=[bad], run_id="r", fetched_at=FETCHED)
        self.assertEqual((counts["r1_5xx"], counts["failed_5xx"], counts["no_cover"]), (1, 1, 0))
        self.assertEqual(self.facts(), [])


class TestSubtypeStep(unittest.TestCase):
    def test_a_failing_document_is_skipped_once_per_filing_and_retried_later(self):
        tmp = TempDir()
        self.addCleanup(tmp.cleanup)
        path = tmp.join("research.db")
        bad = "0001000001-21-000001"
        good = "0001000001-21-000002"
        targets = [{"cik": "0001000001", "accession": bad, "item_code": code, "primary_document": None,
                    "knowable_at": "2021-03-10T15:00:00Z"} for code in ("1.01", "2.01")]
        targets.append({"cik": "0001000001", "accession": good, "item_code": "5.02", "primary_document": None,
                        "knowable_at": "2021-03-10T15:00:00Z"})
        doc = "Item 5.02 Departure of Directors or Certain Officers. The Chief Executive Officer resigned."
        transport = FakeTransport({f"/Archives/edgar/data/1000001/{bad}.txt": [E504],
                                   f"/Archives/edgar/data/1000001/{good}.txt": [ok_text(doc)]})
        with ResearchStoreWriter(path) as writer:
            counts = subtypes.ingest_subtype_documents(_client(transport), writer, targets=targets, run_id="r",
                                                       fetched_at=FETCHED)
            self.assertEqual((counts["failed_5xx"], counts["classified"]), (2, 1))
            self.assertEqual(len(transport.calls), 6 + 1)            # the failing filing is fetched once
            self.assertFalse(writer.has_filing_document(bad, "1.01", subtypes.RULE_VERSION))
            self.assertTrue(writer.has_filing_document(good, "5.02", subtypes.RULE_VERSION))


if __name__ == "__main__":
    unittest.main()
