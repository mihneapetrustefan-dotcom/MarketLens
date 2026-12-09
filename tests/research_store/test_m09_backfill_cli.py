"""
M09 A5: the backfill orchestrator `scripts/research_backfill.py`, offline. Every response
comes from a fake transport in the documented formats; the secrets are fake placeholders
passed in directly, and the secrets folder is pointed at an EMPTY temporary workspace so
no real secret file can ever be read by a test.
"""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts import research_backfill as cli
from src.research_store import location
from src.research_store.alpaca import NEWS_PATH
from src.research_store.http import HttpResponse
from src.research_store.reader import ResearchStoreReader
from src.research_store.sec_edgar import header_path, quarter_index_path
from tests.research_store._helpers import (FAKE_CONTACT, FAKE_KEY_ID, FAKE_SECRET, FakeClock, FakeTransport,
                                           TempDir, fake_alpaca_keys, fake_limiter, fake_sec_contact, ok_json,
                                           ok_text)
from tests.research_store.test_m09_alpaca import NEWS_PAGE_1, NEWS_PAGE_2
from tests.research_store.test_m09_sec import HDR_TAG_ALPHA, MASTER_IDX

ALPHA_ACCESSION = "0001000001-16-000001"


class CliCase(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.store = self.tmp.join("store", "research.db")
        workspace = self.tmp.join("workspace")                    # empty: no _secrets in it
        os.makedirs(workspace)
        patcher = mock.patch.dict(os.environ, {location.WORKSPACE_ENV: workspace})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.clock = FakeClock()

    def run_cli(self, argv, transport=None, secrets=True):
        out, err = io.StringIO(), io.StringIO()
        kwargs = {"transport": transport, "sleep": self.clock.sleep,
                  "sec_limiter": fake_limiter(8, 1.0, self.clock), "alpaca_limiter": fake_limiter(150, 60.0, self.clock)}
        if secrets:
            kwargs.update(sec_contact=fake_sec_contact(), alpaca_keys=fake_alpaca_keys())
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv, **kwargs)
        return code, out.getvalue(), err.getvalue()

    def sec_transport(self):
        transport = FakeTransport()
        transport.add(quarter_index_path(2016, 1), ok_text(MASTER_IDX))
        transport.add(header_path("1000001", ALPHA_ACCESSION), ok_text(HDR_TAG_ALPHA))
        return transport

    def records(self, out):
        return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


class TestPlanAndInputs(CliCase):
    def test_plan_makes_no_call_and_opens_no_store(self):
        transport = mock.Mock()
        code, out, _ = self.run_cli(["--plan", "--store", self.store], transport=transport)
        self.assertEqual(code, 0)
        transport.get.assert_not_called()
        self.assertFalse(os.path.exists(self.store))
        self.assertIn("no request was made", out)
        for source in ("sec", "alpaca-bars", "alpaca-news", "alpaca-actions", "universe"):
            self.assertIn(source, out)
        self.assertIn("NOT VERIFIED", out)

    def test_plan_for_a_sample_scales_down(self):
        _, full, _ = self.run_cli(["--plan", "--store", self.store])
        _, small, _ = self.run_cli(["--plan", "--store", self.store, "--sample", "AAA,BBB:123"])
        self.assertIn("sample of 2", small)
        self.assertNotEqual(full, small)

    def test_sample_parsing(self):
        self.assertEqual(cli.parse_sample("aapl, MSFT:789019 ,CIK:320193,aapl"),
                         [{"symbol": "AAPL", "cik": None}, {"symbol": "MSFT", "cik": "0000789019"},
                          {"symbol": None, "cik": "0000320193"}])
        for bad in ("A;B", "AAA:12x", ",", "CIK:12345678901"):
            with self.subTest(bad):
                with self.assertRaises(cli.Refused):
                    cli.parse_sample(bad)
        path = self.tmp.join("sample.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("# delisted names\nGONE:1000002  # acquired\n\nALPH\n")
        self.assertEqual(cli.parse_sample("@" + path), [{"symbol": "GONE", "cik": "0001000002"},
                                                        {"symbol": "ALPH", "cik": None}])

    def test_windows(self):
        from datetime import date
        self.assertEqual(cli.quarters_between(date(2016, 2, 1), date(2016, 7, 1)), [(2016, 1), (2016, 2), (2016, 3)])
        self.assertEqual(cli.month_windows(date(2016, 1, 15), date(2016, 3, 2)),
                         [("2016-01-15", "2016-01-31"), ("2016-02-01", "2016-02-29"), ("2016-03-01", "2016-03-02")])
        self.assertEqual(cli.year_windows(date(2016, 6, 1), date(2017, 2, 1)),
                         [("2016-06-01", "2016-12-31"), ("2017-01-01", "2017-02-01")])
        self.assertEqual(cli.batches(["a", "b", "c"], 2), [["a", "b"], ["c"]])

    def test_usage_refusals(self):
        for argv in (["--source", "sec", "--from", "2016-13-01"], ["--source", "sec", "--from", "2017-01-01",
                                                                    "--to", "2016-01-01"],
                     ["--source", "sec", "--max-requests", "0"], ["--source", "sec", "--sample", "A;B"]):
            with self.subTest(argv):
                code, _, err = self.run_cli(argv + ["--store", self.store])
                self.assertEqual(code, cli.EXIT_USAGE)
                self.assertIn("REFUSED", err)

    def test_a_store_inside_the_repository_is_refused(self):
        inside = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "research.db")
        code, _, err = self.run_cli(["--source", "sec", "--store", inside], transport=FakeTransport())
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("git working tree", err)
        self.assertFalse(os.path.exists(inside))


class TestSecRun(CliCase):
    def argv(self, *extra):
        return ["--source", "sec", "--from", "2016-01-01", "--to", "2016-03-31", "--sample", "ALPHA:1000001",
                "--store", self.store, *extra]

    def test_a_sample_run_writes_counts_only_and_records_the_run(self):
        transport = self.sec_transport()
        code, out, err = self.run_cli(self.argv(), transport=transport)
        self.assertEqual(code, 0, err)
        records = self.records(out)
        quarter = next(r for r in records if r.get("scope") == "2016Q1")
        self.assertEqual((quarter["filings_written"], quarter["earnings_events"]), (1, 1))
        self.assertEqual(records[-1]["run"], "finished")
        self.assertEqual(records[-1]["requests_used"], 2)                       # the index and one header
        self.assertEqual(records[-1]["http_2xx"], 2)                            # B1: responses by status class
        self.assertNotIn(FAKE_CONTACT, out + err)
        self.assertNotIn("ALPHA CORP", out + err)                               # no content in the log
        with ResearchStoreReader(self.store) as reader:
            self.assertEqual(reader.run_events(), {"finished": 1, "started": 1})
            self.assertEqual(reader.checkpoint_states()["sec-edgar"], {"done": 1})

    def test_a_finished_window_is_never_requested_again(self):
        self.run_cli(self.argv(), transport=self.sec_transport())
        transport = self.sec_transport()
        code, out, _ = self.run_cli(self.argv(), transport=transport)
        self.assertEqual(code, 0)
        self.assertEqual(transport.calls, [])
        self.assertEqual(self.records(out)[0]["skipped"], "quarter already done")

    def test_the_cap_stops_cleanly_and_resume_is_deliberate(self):
        transport = self.sec_transport()
        code, out, err = self.run_cli(self.argv("--max-requests", "1"), transport=transport)
        self.assertEqual(code, cli.EXIT_BUDGET)
        self.assertIn("resumable", err)
        self.assertEqual(len(transport.calls), 1)                               # the cap is never exceeded
        code, _, err = self.run_cli(self.argv(), transport=self.sec_transport())
        self.assertEqual(code, cli.EXIT_USAGE)                                  # unfinished: --resume required
        self.assertIn("--resume", err)
        code, out, err = self.run_cli(self.argv("--resume"), transport=self.sec_transport())
        self.assertEqual(code, 0, err)
        with ResearchStoreReader(self.store) as reader:
            self.assertEqual(reader.run_events(), {"finished": 1, "started": 2, "stopped": 1})
            self.assertEqual(reader.counts()["rs_filings_8k"], 1)

    def test_repeated_403_stops_the_run_resumably(self):
        transport = FakeTransport()
        transport.add(quarter_index_path(2016, 1), HttpResponse(403, b""))
        code, out, err = self.run_cli(self.argv(), transport=transport)
        self.assertEqual(code, cli.EXIT_VENDOR)
        self.assertIn("resumable", err)
        self.assertEqual(self.records(out)[-1]["run"], "stopped")
        self.assertEqual(self.records(out)[-1]["http_403"], 3)                  # every refusal is counted

    def test_a_missing_secret_file_names_the_variable_only(self):
        code, out, err = self.run_cli(self.argv(), transport=self.sec_transport(), secrets=False)
        self.assertEqual(code, cli.EXIT_SECRET)
        self.assertIn("QUANONIC_SEC_CONTACT_EMAIL", err + out)
        with ResearchStoreReader(self.store) as reader:
            self.assertEqual(reader.run_events(), {"failed": 1, "started": 1})

    def test_symbols_without_a_cik_are_resolved_by_one_ticker_lookup(self):
        transport = self.sec_transport()
        transport.add("/files/company_tickers_exchange.json", ok_json(
            {"fields": ["cik", "name", "ticker", "exchange"], "data": [[1000001, "ALPHA CORP", "ALPH", "Nasdaq"]]}))
        argv = ["--source", "sec", "--from", "2016-01-01", "--to", "2016-03-31", "--sample", "ALPH,NOPE",
                "--store", self.store]
        code, out, err = self.run_cli(argv, transport=transport)
        self.assertEqual(code, 0, err)
        final = self.records(out)[-1]
        self.assertEqual((final["ticker_lookups"], final["symbols_without_cik"], final["requests_used"]), (1, 1, 3))


class TestAlpacaRun(CliCase):
    def test_news_logs_counts_never_headlines_or_keys(self):
        transport = FakeTransport()
        transport.add(NEWS_PATH, ok_json(NEWS_PAGE_1), ok_json(NEWS_PAGE_2))
        code, out, err = self.run_cli(["--source", "alpaca-news", "--from", "2016-01-01", "--to", "2016-01-31",
                                       "--sample", "ALPH", "--store", self.store], transport=transport)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.records(out)[0]["inserted"], 2)
        for text in ("Alpha beats estimates", "Beta guidance", "Short summary", FAKE_KEY_ID, FAKE_SECRET,
                     "FULL ARTICLE BODY"):
            self.assertNotIn(text, out + err)

    def test_a_full_bars_run_needs_the_asset_master_first(self):
        code, _, err = self.run_cli(["--source", "alpaca-bars", "--store", self.store], transport=FakeTransport())
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("alpaca-assets first", err)

    def test_a_full_run_fetches_every_type_the_universe_can_admit(self):
        # M09 Part B fix: `uncertain` names (most NYSE common stocks in the live asset master) are admitted
        # by `universe-v1` once SEC data confirms them, so a full bars/actions run must fetch them too.
        from src.research_store.writer import ResearchStoreWriter
        when = "2026-12-09T00:00:00Z"
        with ResearchStoreWriter(self.store) as writer:
            for key, symbol, kind, exchange, status in (
                    ("a1", "CSTK", "common_stock", "NASDAQ", "active"), ("a2", "UNCN", "uncertain", "NYSE", "active"),
                    ("a3", "GONE", "uncertain", "NYSE", "inactive"), ("a4", "FUND", "etf_etn_fund", "NYSE", "active"),
                    ("a5", "OTCX", "common_stock", "OTC", "inactive"), ("a6", "PREF", "preferred", "NYSE", "active")):
                writer.add_security(source="alpaca", security_key=f"alpaca:{key}", security_type=kind,
                                    type_basis="security-type-rules-v1:test", fetched_at=when, knowable_at=when,
                                    symbol=symbol, exchange=exchange, status=status)
        self.assertEqual(cli._universe_symbols(self.store), ["CSTK", "GONE", "UNCN"])
        self.assertEqual(cli.FULL_RUN_TYPES, ("common_stock", "uncertain"))

    def test_status_prints_counts(self):
        self.run_cli(["--source", "sec", "--from", "2016-01-01", "--to", "2016-03-31", "--sample", "A:1000001",
                      "--store", self.store], transport=self.sec_transport())
        code, out, _ = self.run_cli(["--status", "--store", self.store])
        self.assertEqual(code, 0)
        records = self.records(out)
        self.assertEqual(records[0]["rs_filings_8k"], 1)
        self.assertIn({"status": "checkpoints", "source": "sec-edgar", "done": 1}, records)


if __name__ == "__main__":
    unittest.main()
