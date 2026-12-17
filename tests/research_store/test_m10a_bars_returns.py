"""
M10A A3: per-security `asof` bars with validation findings, minute bars on demand,
corporate actions v2, returns derived on read (`return-convention-v1`) and
`delisting-return-v1` (missing with a reason, never zero). Synthetic data only.
"""

import unittest

from src.research_store import actions_v2, bars_v2, returns_v2
from src.research_store.alpaca import ACTIONS_PATH, BARS_PATH
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.schema_v2 import BARS_V1_SCOPE, BARS_V2_SCOPE
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import FakeTransport, TempDir, ok_json
from tests.research_store.test_m09_alpaca import _client

FETCHED = "2026-12-08T12:00:00Z"
SID = "sm2:0000000001:primary"


def bar(day, close, scope="bars-v3-segment", symbol="AAA"):     # M10A2 review F7: the engines' only scope
    return {"symbol": symbol, "session_date": day, "open": close, "high": close, "low": close, "close": close,
            "volume": 1000.0, "scope": scope}


def action(kind, day, other=None, **details):
    return {"action_type": kind, "effective_date": day, "symbol": "AAA", "other_symbol": other, "details": details}


def alpaca_bar(day, close):
    return {"t": f"{day}T05:00:00Z", "o": close, "h": close, "l": close, "c": close, "v": 1000, "n": 10, "vw": close}


class TestValidation(unittest.TestCase):
    def test_reused_ticker_response_of_the_later_owner_is_a_mismatch(self):
        old_segments = [{"listed_from": "2016-01-04", "listed_to": "2018-03-12"}]
        # asof the old owner's last day: the vendor returns the old company's bars -> fits
        fits = [bar("2017-06-01", 10), bar("2018-03-09", 9)]
        self.assertTrue(bars_v2.validate_bars(fits, symbol="AAA", asof="2018-03-09", segments=old_segments)["ok"])
        # a response of the LATER owner (bars long after the old company's delisting) fails
        later = [bar("2020-05-01", 30), bar("2021-01-04", 31)]
        result = bars_v2.validate_bars(later, symbol="AAA", asof="2018-03-09", segments=old_segments)
        self.assertFalse(result["ok"])
        failed = {c["check"] for c in result["checks"] if c["outcome"] == "mismatch"}
        self.assertEqual(failed, {"within-listing-end", "covers-asof"})

    def test_empty_and_foreign_symbol_responses_fail(self):
        segs = [{"listed_from": None, "listed_to": None}]
        self.assertFalse(bars_v2.validate_bars([], symbol="AAA", asof="2020-01-02", segments=segs)["ok"])
        other = [bar("2020-01-02", 5, symbol="BBB")]
        self.assertFalse(bars_v2.validate_bars(other, symbol="AAA", asof="2020-01-02", segments=segs)["ok"])

    def test_fetch_stores_bars_and_findings(self):
        tmp = TempDir()
        try:
            transport = FakeTransport({BARS_PATH: [ok_json({"bars": {"AAA": [alpaca_bar("2018-03-08", 9),
                                                                              alpaca_bar("2018-03-09", 9)]},
                                                            "next_page_token": None})]})
            with ResearchStoreWriter(tmp.join("r.db")) as writer:
                result = bars_v2.fetch_security_bars(_client(transport), writer, security_id=SID, symbol="AAA",
                                                     asof="2018-03-09", start="2016-01-01", end="2018-12-31",
                                                     segments=[{"listed_from": "2016-01-04", "listed_to": "2018-03-12"}],
                                                     run_id="r", fetched_at=FETCHED)
            self.assertTrue(result["ok"])
            self.assertEqual(transport.calls[0]["params"]["asof"], "2018-03-09")
            self.assertEqual(transport.calls[0]["params"]["adjustment"], "raw")
            self.assertEqual(transport.calls[0]["params"]["feed"], "sip")
            with ResearchStoreReaderV2(tmp.join("r.db")) as reader:
                rows = reader.as_of_v2(FETCHED).daily_bars_v2(SID, "2018-01-01", "2018-12-31")
                self.assertEqual({r["scope"] for r in rows}, {BARS_V2_SCOPE})
                self.assertEqual(reader.scalar("bar_validations"), len(result["checks"]))
                self.assertEqual(reader.scalar("bar_mismatches"), 0)
        finally:
            tmp.cleanup()

    def test_minute_bars_batched_per_session_with_asof(self):
        tmp = TempDir()
        try:
            payload = {"bars": {"AAA": [{"t": "2020-03-02T14:35:00Z", "o": 1, "h": 1, "l": 1, "c": 1, "v": 5}],
                                "BBB": [{"t": "2020-03-02T14:36:00Z", "o": 2, "h": 2, "l": 2, "c": 2, "v": 7}]},
                       "next_page_token": None}
            transport = FakeTransport({BARS_PATH: [ok_json(payload)]})
            pairs = [(SID, "AAA", "2020-03-02"), ("sm2:0000000002:primary", "BBB", "2020-03-02")]
            with ResearchStoreWriter(tmp.join("r.db")) as writer:
                counts = bars_v2.fetch_minute_bars(_client(transport), writer, pairs=pairs, run_id="r",
                                                   fetched_at=FETCHED)
                again = bars_v2.fetch_minute_bars(_client(transport), writer, pairs=pairs, run_id="r",
                                                  fetched_at=FETCHED)
            self.assertEqual((counts["requests"], counts["inserted"]), (1, 2))
            self.assertEqual(again["already_stored"], 2)
            params = transport.calls[0]["params"]
            self.assertEqual((params["timeframe"], params["asof"], params["symbols"]), ("1Min", "2020-03-02", "AAA,BBB"))
        finally:
            tmp.cleanup()


class TestActions(unittest.TestCase):
    PAGE = {"corporate_actions": {
        "cash_mergers": [{"id": "m1", "acquirer_symbol": "BIG", "acquiree_symbol": "AAA", "rate": 25.0,
                          "effective_date": "2020-03-04", "process_date": "2020-03-04"}],
        "spin_offs": [{"id": "s1", "source_symbol": "AAA", "source_rate": 1, "new_symbol": "SPN", "new_rate": 0.5,
                       "ex_date": "2019-06-03", "process_date": "2019-06-03"}],
        "worthless_removals": [{"id": "w1", "symbol": "ZZZ", "process_date": "2020-05-01"}],
        "name_changes": [{"id": "n1", "old_symbol": "OLD", "new_symbol": "NEW", "process_date": "2019-01-02"}],
        "unknown_future_key": [{"id": "x"}]}, "next_page_token": None}

    def test_every_documented_type_is_parsed_and_unknown_keys_ignored(self):
        self.assertEqual(len(actions_v2.ACTION_TYPES_V2), 16)
        rows = {r["action_type"]: r for r in actions_v2.parse_actions_v2(self.PAGE)}
        self.assertEqual(set(rows), {"cash_merger", "spin_off", "worthless_removal", "name_change"})
        self.assertEqual((rows["cash_merger"]["symbol"], rows["cash_merger"]["other_symbol"],
                          rows["cash_merger"]["effective_field"]), ("AAA", "BIG", "effective_date"))
        self.assertEqual(rows["name_change"]["symbol"], "OLD")

    def test_ingest_by_month_is_resumable_and_pit(self):
        tmp = TempDir()
        try:
            transport = FakeTransport({ACTIONS_PATH: [ok_json(self.PAGE)]})
            with ResearchStoreWriter(tmp.join("r.db")) as writer:
                counts = actions_v2.ingest_actions_v2(_client(transport), writer, start="2020-03-01",
                                                      end="2020-04-30", run_id="r", fetched_at=FETCHED)
                again = actions_v2.ingest_actions_v2(_client(transport), writer, start="2020-03-01",
                                                     end="2020-04-30", run_id="r", fetched_at=FETCHED)
            self.assertEqual(counts["months"], 2)
            self.assertNotIn("symbols", transport.calls[0]["params"])
            self.assertEqual(again["skipped_done"], 2)
            with ResearchStoreReaderV2(tmp.join("r.db")) as reader:
                before = reader.as_of_v2("2020-03-04T14:00:00Z").corporate_actions_v2(["AAA"])
                after = reader.as_of_v2("2020-03-04T14:31:00Z").corporate_actions_v2(["AAA"])
            self.assertEqual({a["action_type"] for a in before}, {"spin_off"})   # the merger is not knowable yet
            self.assertIn("cash_merger", {a["action_type"] for a in after})
        finally:
            tmp.cleanup()


class TestReturns(unittest.TestCase):
    def test_v1_unscoped_bars_are_refused(self):
        with self.assertRaises(returns_v2.ScopeError):
            returns_v2.window_return([bar("2020-01-02", 10, scope=BARS_V1_SCOPE)], [], entry_session="2020-01-02",
                                     entry_price=10, exit_session="2020-01-02")
        with self.assertRaises(returns_v2.ScopeError):
            returns_v2.daily_returns([{"session_date": "2020-01-02", "close": 1.0}], [])

    def test_v2_asof_bars_need_the_legacy_scopes_named(self):
        """M10A2 review F7: the default accepts `bars-v3-segment` only; `bars-v2-asof` must be named explicitly."""
        self.assertEqual(returns_v2.ENGINE_BAR_SCOPES, ("bars-v3-segment",))
        v2 = [bar("2020-01-02", 10, scope=BARS_V2_SCOPE), bar("2020-01-03", 11, scope=BARS_V2_SCOPE)]
        with self.assertRaises(returns_v2.ScopeError):
            returns_v2.window_return(v2, [], entry_session="2020-01-02", entry_price=10, exit_session="2020-01-03")
        with self.assertRaises(returns_v2.ScopeError):
            returns_v2.daily_returns(v2, [])
        value, _ = returns_v2.window_return(v2, [], entry_session="2020-01-02", entry_price=10,
                                            exit_session="2020-01-03", scopes=returns_v2.LEGACY_BAR_SCOPES)
        self.assertAlmostEqual(value, 0.1)
        self.assertEqual(list(returns_v2.daily_returns(v2, [], scopes=returns_v2.LEGACY_BAR_SCOPES)), ["2020-01-03"])

    def test_split_and_dividend(self):
        bars = [bar("2020-01-02", 100), bar("2020-01-03", 50), bar("2020-01-06", 51)]
        acts = [action("forward_split", "2020-01-03", old_rate=1, new_rate=2),
                action("cash_dividend", "2020-01-06", rate=0.5)]
        value, basis = returns_v2.window_return(bars, acts, entry_session="2020-01-02", entry_price=100,
                                                exit_session="2020-01-06")
        self.assertAlmostEqual(value, (2 * 51 + 2 * 0.5) / 100 - 1)
        self.assertEqual(basis, returns_v2.RETURN_RULE)

    def test_action_on_the_entry_session_is_already_in_the_price(self):
        bars = [bar("2020-01-02", 50), bar("2020-01-03", 51)]
        acts = [action("forward_split", "2020-01-02", old_rate=1, new_rate=2)]
        value, _ = returns_v2.window_return(bars, acts, entry_session="2020-01-02", entry_price=50,
                                            exit_session="2020-01-03")
        self.assertAlmostEqual(value, 51 / 50 - 1)

    def test_spin_off_valued_or_missing(self):
        bars = [bar("2019-05-31", 100), bar("2019-06-03", 80), bar("2019-06-04", 81)]
        acts = [action("spin_off", "2019-06-03", other="SPN", new_rate=0.5, source_rate=1)]
        value, _ = returns_v2.window_return(bars, acts, entry_session="2019-05-31", entry_price=100,
                                            exit_session="2019-06-04",
                                            price_of=lambda s, d: 40.0 if (s, d) == ("SPN", "2019-06-03") else None)
        self.assertAlmostEqual(value, (81 + 0.5 * 40) / 100 - 1)
        missing, reason = returns_v2.window_return(bars, acts, entry_session="2019-05-31", entry_price=100,
                                                   exit_session="2019-06-04")
        self.assertIsNone(missing)
        self.assertEqual(reason, "spin-off-value-unavailable")

    def test_cash_merger_consideration(self):
        bars = [bar("2020-03-02", 24), bar("2020-03-03", 24.5)]
        acts = [action("cash_merger", "2020-03-04", other="BIG", rate=25.0)]
        value, basis = returns_v2.window_return(bars, acts, entry_session="2020-03-02", entry_price=24,
                                                exit_session="2020-03-06", listed_to="2020-03-04")
        self.assertAlmostEqual(value, 25 / 24 - 1)
        self.assertIn("cash_merger", basis)
        value, basis = returns_v2.delisting_return(bars[-1], acts, listed_to="2020-03-04")
        self.assertAlmostEqual(value, 25 / 24.5 - 1)

    def test_stock_merger_needs_the_acquirer_close(self):
        acts = [action("stock_merger", "2020-03-04", other="BIG", acquirer_rate=0.5, acquiree_rate=1)]
        value, _ = returns_v2.delisting_return(bar("2020-03-03", 10), acts, listed_to="2020-03-04",
                                               price_of=lambda s, d: 22.0)
        self.assertAlmostEqual(value, 0.5 * 22 / 10 - 1)
        missing, reason = returns_v2.delisting_return(bar("2020-03-03", 10), acts, listed_to="2020-03-04")
        self.assertEqual((missing, reason), (None, "acquirer-price-unavailable"))

    def test_bankruptcy_without_consideration_is_missing_never_zero(self):
        bars = [bar("2019-01-22", 0.4), bar("2019-01-24", 0.3)]
        value, reason = returns_v2.window_return(bars, [], entry_session="2019-01-22", entry_price=0.4,
                                                 exit_session="2019-01-29", listed_to="2019-01-25")
        self.assertEqual((value, reason), (None, "no-documented-consideration"))
        value, reason = returns_v2.delisting_return(bars[-1], [], listed_to="2019-01-25")
        self.assertEqual((value, reason), (None, "no-documented-consideration"))
        worthless = [action("worthless_removal", "2019-01-28")]
        value, reason = returns_v2.window_return(bars, worthless, entry_session="2019-01-22", entry_price=0.4,
                                                 exit_session="2019-01-29")
        self.assertEqual((value, reason), (None, "worthless-removal-documented"))

    def test_undocumented_values_are_missing(self):
        bars = [bar("2020-01-02", 10), bar("2020-01-03", 10)]
        value, reason = returns_v2.window_return(bars, [action("rights_distribution", "2020-01-03")],
                                                 entry_session="2020-01-02", entry_price=10, exit_session="2020-01-03")
        self.assertEqual((value, reason), (None, "rights-value-undocumented"))

    def test_daily_returns_skip_gaps(self):
        bars = [bar("2020-01-02", 10), bar("2020-01-03", 11), bar("2020-01-07", 12)]
        out = returns_v2.daily_returns(bars, [])
        self.assertEqual(list(out), ["2020-01-03"])
        self.assertAlmostEqual(out["2020-01-03"], 0.1)


if __name__ == "__main__":
    unittest.main()
