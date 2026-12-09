"""
M09 A3: the Alpaca connectors (news, raw daily bars, assets, corporate actions, the
WebSocket news skeleton) on synthetic payloads shaped like the documented responses.
No network; keys are fake values created here.
"""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from src.research_store import local_secrets
from src.research_store.alpaca import (ACTIONS_PATH, ASSETS_PATH, BARS_PATH, NEWS_PATH, AlpacaClient,
                                       AlpacaFormatError, AlpacaPriceSource, bar_session_date, ingest_actions,
                                       ingest_assets, ingest_bars, ingest_news, news_window_end)
from src.research_store.alpaca_stream import NewsStreamClient, StreamError, subscribe_message
from src.research_store.http import HttpResponse, VendorStop
from src.research_store.price_source import PriceSource
from src.research_store.rate_limit import RateLimiter, RequestBudget, alpaca_limiter
from src.research_store.reader import ResearchStoreReader
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import (FAKE_KEY_ID, FAKE_SECRET, FakeClock, FakeTransport, TempDir,
                                           fake_alpaca_keys, fake_limiter, ok_json)

NEWS_PAGE_1 = {"news": [
    {"id": 101, "headline": "Alpha beats estimates", "author": "Desk", "created_at": "2016-01-04T21:30:00Z",
     "updated_at": "2016-01-04T21:30:00Z", "summary": "Short summary", "url": "https://example.org/a",
     "symbols": ["ALPH"], "source": "benzinga", "content": "<p>FULL ARTICLE BODY MUST NOT BE STORED</p>",
     "images": [{"size": "thumb", "url": "https://example.org/i.png"}]}],
    "next_page_token": "token-page-2"}
NEWS_PAGE_2 = {"news": [
    {"id": 102, "headline": "Beta guidance", "author": "Desk", "created_at": "2016-01-05T13:00:00.250Z",
     "updated_at": "2016-01-05T13:05:00Z", "summary": "", "url": None, "symbols": ["BETA", "ALPH"],
     "source": "benzinga", "content": "", "images": []}],
    "next_page_token": None}
BARS_PAGE = {"bars": {"ALPH": [
    {"t": "2016-01-04T05:00:00Z", "o": 10.0, "h": 11.0, "l": 9.5, "c": 10.5, "v": 100000, "n": 900, "vw": 10.4},
    {"t": "2016-07-05T04:00:00Z", "o": 12.0, "h": 12.5, "l": 11.5, "c": 12.2, "v": 120000, "n": 950, "vw": 12.1}]},
    "next_page_token": None}
ASSETS = [
    {"id": "aaaaaaaa-0000-0000-0000-000000000001", "class": "us_equity", "exchange": "NASDAQ", "symbol": "ALPH",
     "name": "Alpha Corp. Common Stock", "status": "active", "tradable": True, "attributes": []},
    {"id": "aaaaaaaa-0000-0000-0000-000000000002", "class": "us_equity", "exchange": "NYSE", "symbol": "GONE",
     "name": "Gone Inc. Common Stock", "status": "inactive", "tradable": False, "attributes": []},
    {"id": "aaaaaaaa-0000-0000-0000-000000000003", "class": "us_equity", "exchange": "ARCA", "symbol": "FNDX",
     "name": "Example Index Fund ETF", "status": "active", "tradable": True, "attributes": []}]
ACTIONS = {"corporate_actions": {
    "forward_splits": [{"id": "fs-1", "symbol": "ALPH", "new_rate": 4, "old_rate": 1, "process_date": "2016-03-01",
                        "ex_date": "2016-03-01", "record_date": "2016-02-25", "payable_date": "2016-02-29"}],
    "cash_dividends": [{"id": "cd-1", "symbol": "ALPH", "rate": 0.25, "special": False, "foreign": False,
                        "process_date": "2016-02-10", "ex_date": "2016-02-10", "record_date": "2016-02-11",
                        "payable_date": "2016-02-20"}],
    "future_type_nobody_maps": [{"symbol": "ALPH"}]},
    "next_page_token": None}


def _client(transport, budget=None, clock=None):
    clock = clock or FakeClock()
    return AlpacaClient(transport=transport, budget=budget or RequestBudget("alpaca", 1500),
                        keys=fake_alpaca_keys(), limiter=fake_limiter(150, 60.0, clock), sleep=clock.sleep)


class TestAlpaca(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_news_pages_send_include_content_false_and_drop_bodies(self):
        transport = FakeTransport({NEWS_PATH: [ok_json(NEWS_PAGE_1), ok_json(NEWS_PAGE_2)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_news(_client(transport), writer, symbols=["ALPH", "BETA"], start="2016-01-01",
                                 end="2016-01-31", run_id="r1")
        self.assertEqual(counts["items"], 2)
        self.assertEqual(len(transport.calls), 2)
        for call in transport.calls:
            self.assertEqual(call["params"]["include_content"], "false")
            self.assertEqual(call["params"]["sort"], "asc")
            self.assertLessEqual(int(call["params"]["limit"]), 50)
        self.assertEqual(transport.calls[1]["params"]["page_token"], "token-page-2")
        with open(self.path, "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"FULL ARTICLE BODY", raw)
        self.assertNotIn(b"i.png", raw)
        with ResearchStoreReader(self.path) as reader:
            heads = reader.as_of("2016-02-01T00:00:00Z").headlines("ALPH")
        self.assertEqual([h["benzinga_id"] for h in heads], ["101", "102"])
        self.assertEqual(heads[1]["created_at"], "2016-01-05T13:00:01Z")  # fractional second rounded up
        self.assertEqual(heads[1]["knowable_at"], "2016-01-05T13:05:00Z")
        self.assertNotIn("content", heads[0])

    def test_news_window_covers_the_whole_last_day(self):
        # M09 B1 (measured): a bare-date `end` was read as midnight at the START of that day,
        # so every month window lost its last day. A date-only end now means the whole day.
        transport = FakeTransport({NEWS_PATH: [ok_json(NEWS_PAGE_2)]})
        list(_client(transport).news_pages(symbols=None, start="2026-07-01", end="2026-07-31"))
        params = transport.calls[0]["params"]
        self.assertEqual((params["start"], params["end"]), ("2026-07-01T00:00:00Z", "2026-08-01T00:00:00Z"))
        transport = FakeTransport({NEWS_PATH: [ok_json(NEWS_PAGE_2)]})
        list(_client(transport).news_pages(symbols=None, start="2026-07-01T00:00:00Z", end="2026-07-31T12:00:00Z"))
        params = transport.calls[0]["params"]
        self.assertEqual((params["start"], params["end"]), ("2026-07-01T00:00:00Z", "2026-07-31T12:00:00Z"))
        self.assertEqual(news_window_end("2016-12-31"), "2017-01-01T00:00:00Z")
        self.assertEqual(news_window_end("2016-02-28"), "2016-02-29T00:00:00Z")  # leap year

    def test_news_resume_from_page_token(self):
        failing = FakeTransport({NEWS_PATH: [ok_json(NEWS_PAGE_1), HttpResponse(403)]})
        with ResearchStoreWriter(self.path) as writer:
            with self.assertRaises(VendorStop):
                ingest_news(_client(failing), writer, symbols=["ALPH"], start="2016-01-01", end="2016-01-31",
                            run_id="r1")
        resumed = FakeTransport({NEWS_PATH: [ok_json(NEWS_PAGE_2)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_news(_client(resumed), writer, symbols=["ALPH"], start="2016-01-01", end="2016-01-31",
                                 run_id="r2")
        self.assertEqual(resumed.calls[0]["params"]["page_token"], "token-page-2")
        self.assertEqual(counts["items"], 1)

    def test_a_window_done_before_news_window_v2_is_fetched_again(self):
        # M09 B5 review: the v1 window lost its last day, so its "done" checkpoint (and any page
        # token it left) must not stop or steer a v2 fetch of the same dates.
        from src.research_store.alpaca import NEWS_WINDOW_RULE, _scope
        self.assertEqual(NEWS_WINDOW_RULE, "news-window-v2")
        old_scope = _scope("alpaca-news", ["ALPH"], "2016-01-01", "2016-01-31")
        with ResearchStoreWriter(self.path) as writer:
            writer.checkpoint(source="alpaca-news", scope_key=old_scope, state="done", run_id="r0",
                              counts={"items": 1})
        transport = FakeTransport({NEWS_PATH: [ok_json(NEWS_PAGE_1), ok_json(NEWS_PAGE_2)]})
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_news(_client(transport), writer, symbols=["ALPH"], start="2016-01-01",
                                 end="2016-01-31", run_id="r1")
        self.assertNotIn("skipped", counts)
        self.assertEqual(counts["pages"], 2)
        self.assertNotIn("page_token", transport.calls[0]["params"])
        self.assertEqual(transport.calls[0]["params"]["end"], "2016-02-01T00:00:00Z")
        # ...and a v2 window that is done is skipped as before.
        again = FakeTransport({NEWS_PATH: []})
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_news(_client(again), writer, symbols=["ALPH"], start="2016-01-01",
                                 end="2016-01-31", run_id="r2")
        self.assertEqual(counts.get("skipped"), "window already done")
        self.assertEqual(again.calls, [])

    def test_bars_raw_with_feed_and_session_dates(self):
        transport = FakeTransport({BARS_PATH: [ok_json(BARS_PAGE)]})
        source = AlpacaPriceSource(_client(transport), feed="sip")
        self.assertIsInstance(source, PriceSource)
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_bars(source, writer, symbols=["ALPH"], start="2016-01-01", end="2016-12-31", run_id="r")
        self.assertEqual(counts["inserted"], 2)
        params = transport.calls[0]["params"]
        self.assertEqual((params["adjustment"], params["feed"], params["timeframe"]), ("raw", "sip", "1Day"))
        with ResearchStoreReader(self.path) as reader:
            bars = reader.as_of("2016-12-31T00:00:00Z").raw_bars("ALPH")
        self.assertEqual([b["session_date"] for b in bars], ["2016-01-04", "2016-07-05"])
        self.assertEqual(bars[1]["knowable_at"], "2016-07-05T21:00:00Z")
        self.assertEqual(bar_session_date("2016-03-14T04:00:00Z"), "2016-03-14")  # DST start week
        with self.assertRaises(ValueError):
            AlpacaPriceSource(_client(transport), feed="otc")

    def test_assets_include_inactive_and_are_classified(self):
        transport = FakeTransport({ASSETS_PATH: [ok_json(ASSETS)]})
        source = AlpacaPriceSource(_client(transport))
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_assets(source, writer, run_id="r")
        self.assertEqual((counts["assets"], counts["inactive"]), (3, 1))
        self.assertNotIn("status", transport.calls[0]["params"])  # no filter: inactive assets included
        with ResearchStoreReader(self.path) as reader:
            types = {s["symbol"]: s["security_type"] for s in reader.static_reference("rs_securities")}
        self.assertEqual(types, {"ALPH": "common_stock", "GONE": "common_stock", "FNDX": "etf_etn_fund"})

    def test_corporate_actions(self):
        transport = FakeTransport({ACTIONS_PATH: [ok_json(ACTIONS)]})
        source = AlpacaPriceSource(_client(transport))
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_actions(source, writer, symbols=["ALPH"], start="2016-01-01", end="2016-12-31",
                                    run_id="r")
        self.assertEqual(counts["actions"], 2)
        with ResearchStoreReader(self.path) as reader:
            actions = reader.as_of("2016-12-31T00:00:00Z").corporate_actions("ALPH")
            self.assertEqual([(a["action_type"], a["ex_date"]) for a in actions],
                             [("cash_dividend", "2016-02-10"), ("forward_split", "2016-03-01")])
            self.assertEqual(reader.as_of("2016-03-01T14:29:59Z").corporate_actions("ALPH")[-1]["action_type"],
                             "cash_dividend")  # the split is not knowable before the ex-date open

    def test_malformed_payloads_fail_closed(self):
        bad = FakeTransport({BARS_PATH: [ok_json({"bars": {"ALPH": [{"t": "2016-01-04T05:00:00Z"}]}})]})
        with self.assertRaises(AlpacaFormatError):
            list(AlpacaPriceSource(_client(bad)).daily_bars(["ALPH"], "2016-01-01", "2016-01-31"))
        bad_news = FakeTransport({NEWS_PATH: [ok_json({"news": [{"id": 1, "headline": "x"}]})]})
        with self.assertRaises(AlpacaFormatError):
            list(_client(bad_news).news_pages(symbols=None, start="2016-01-01", end="2016-01-02"))

    def test_keys_required_and_never_logged(self):
        tmp = TempDir()
        try:
            with self.assertRaises(local_secrets.MissingSecretError) as ctx:
                AlpacaClient(transport=FakeTransport(), budget=RequestBudget("a", 1), secrets_dir=tmp.path)
            self.assertIn("alpaca.env", str(ctx.exception))
        finally:
            tmp.cleanup()
        transport = FakeTransport({ASSETS_PATH: [HttpResponse(403)]})
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            client = _client(transport)
            with self.assertRaises(VendorStop) as ctx:
                client.assets()
        text = out.getvalue() + err.getvalue() + str(ctx.exception) + repr(client.__dict__) \
            + repr(client.http.__dict__) + json.dumps(transport.calls)
        self.assertNotIn(FAKE_KEY_ID, text)
        self.assertNotIn(FAKE_SECRET, text)
        self.assertEqual(transport.header_values[0]["APCA-API-KEY-ID"], FAKE_KEY_ID)

    def test_rate_limit_150_per_minute(self):
        clock = FakeClock()
        limiter = RateLimiter(150, 60.0, clock=clock.clock, sleep=clock.sleep)
        stamps = []
        for _ in range(400):
            limiter.acquire()
            stamps.append(clock.now)
        self.assertLessEqual(limiter.max_in_any_window(stamps), 150)
        self.assertEqual((alpaca_limiter().max_requests, alpaca_limiter().per_seconds), (150, 60.0))


class _Conn:
    def __init__(self, frames):
        self.frames = list(frames)
        self.sent = []

    def send(self, text):
        self.sent.append(text)

    def recv(self):
        return self.frames.pop(0)


class TestNewsStreamSkeleton(unittest.TestCase):
    def test_recorded_frames(self):
        frames = ['[{"T":"success","msg":"connected"}]', '[{"T":"success","msg":"authenticated"}]',
                  '[{"T":"subscription","news":["*"]}]',
                  json.dumps([{"T": "n", "id": 5, "headline": "Live headline", "summary": "s", "author": "a",
                               "created_at": "2026-12-08T14:00:00Z", "updated_at": "2026-12-08T14:00:00Z",
                               "url": "https://example.org/n", "content": "BODY", "symbols": ["ALPH"],
                               "source": "benzinga"}])]
        conn = _Conn(frames)
        client = NewsStreamClient(conn, fake_alpaca_keys())
        news = client.run(max_frames=4)
        self.assertEqual(client.state, "subscribed")
        self.assertEqual([n["id"] for n in news], ["5"])
        self.assertNotIn("content", news[0])
        self.assertEqual(json.loads(conn.sent[0])["action"], "auth")
        self.assertEqual(conn.sent[1], subscribe_message(None))
        self.assertNotIn(FAKE_SECRET, repr(client.__dict__))

    def test_error_frame_and_out_of_order_news(self):
        with self.assertRaises(StreamError) as ctx:
            NewsStreamClient(_Conn([]), fake_alpaca_keys()).handle(
                '[{"T":"error","code":406,"msg":"connection limit exceeded"}]')
        self.assertIn("406", str(ctx.exception))
        with self.assertRaises(StreamError):
            NewsStreamClient(_Conn([]), fake_alpaca_keys()).handle(
                '[{"T":"n","id":1,"headline":"x","created_at":"2026-12-08T14:00:00Z",'
                '"updated_at":"2026-12-08T14:00:00Z"}]')


if __name__ == "__main__":
    unittest.main()
