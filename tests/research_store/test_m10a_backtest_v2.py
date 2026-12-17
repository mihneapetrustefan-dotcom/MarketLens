"""
M10A A7: `backtest-v2` — exact IBKR Tiered costs, zero edge, injected edge, each loss limit
(day, week, month, full stop), no look-ahead in sizing, holdout refusal, the fill log, the
2x slippage stress, the SPY and placebo benchmarks. Synthetic data only; paper only.
"""

import unittest
from datetime import date

from src.research_store import backtest_v2 as bt
from src.research_store.costs import CostParams, order_cost
from src.research_store.event_study_v2 import BENCHMARK_ID, Prices
from src.research_store.holdout import SealedReadError
from src.research_store.prereg import RunContext, SAMPLE_LABEL
from src.research_store.reader_v3 import ResearchStoreReaderV3
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir
from tests.research_store._v3_helpers import write_bars_v3

CAL = ResearchCalendar()
FETCHED = "2026-12-08T12:00:00Z"
CTX = RunContext("sample", None, SAMPLE_LABEL)
DAYS = [d.isoformat() for d in CAL.sessions(date(2019, 1, 2), date(2020, 12, 31))]


def zigzag(n, base=50.0, amp=0.01):
    return [base * (1 + (amp if i % 2 else -amp)) for i in range(n)]


def to_bars(closes, opens=None, volume=1_000_000.0):
    opens = opens or closes
    return [{"session_date": d, "open": o, "high": max(o, c), "low": min(o, c), "close": c, "volume": volume}
            for d, o, c in zip(DAYS, opens, closes)]


def decision_before(session):
    """A decision at the previous session's close: variant B enters at `session`'s open."""
    prev = CAL.previous_session(date.fromisoformat(session))
    return CAL.close_utc(prev).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, series):
        self.tmp = TempDir()
        self.path = self.tmp.join("r.db")
        with ResearchStoreWriter(self.path) as writer:
            for sid, (closes, opens) in series.items():
                write_bars_v3(writer, security_id=sid, symbol=sid.split(":")[-1], asof_date="2020-12-31",
                              feed="sip", bars=to_bars(closes, opens), fetched_at=FETCHED, vintage="2026-12-08")
        self.reader = ResearchStoreReaderV3(self.path)

    def close(self):
        self.reader.close()
        self.tmp.cleanup()

    def prices(self):
        return Prices(self.reader, CTX, FETCHED)


class TestCosts(unittest.TestCase):
    def test_exact_sell_costs(self):
        c = order_cost(shares=100, price=50.0, side="sell", month_volume_before=0)
        self.assertAlmostEqual(c.commission, 0.35)
        self.assertAlmostEqual(c.exchange_fee, 0.30)
        self.assertAlmostEqual(c.clearing, 0.02)
        self.assertAlmostEqual(c.pass_through, 0.35 * (0.000175 + 0.000565))
        self.assertAlmostEqual(c.sec_fee, 5000 * 0.0000206)
        self.assertAlmostEqual(c.finra_taf, 100 * 0.000166)
        self.assertAlmostEqual(c.finra_cat, 100 * 0.000003)
        self.assertAlmostEqual(c.slippage, 5.0)
        buy = order_cost(shares=100, price=50.0, side="buy", month_volume_before=0)
        self.assertEqual((buy.sec_fee, buy.finra_taf), (0.0, 0.0))

    def test_marginal_tiers_and_the_maximum(self):
        c = order_cost(shares=1000, price=50.0, side="buy", month_volume_before=299_500)
        self.assertAlmostEqual(c.commission, 500 * 0.0035 + 500 * 0.0020)
        tiny = order_cost(shares=10, price=1.0, side="buy", month_volume_before=0)
        self.assertAlmostEqual(tiny.commission, 0.10)   # the 1% maximum is below the 0.35 minimum
        self.assertTrue(tiny.capped_by_max)
        self.assertFalse(tiny.counts_toward_tiers)
        self.assertAlmostEqual(order_cost(shares=100, price=50.0, side="buy", month_volume_before=0,
                                          params=CostParams().stressed(2.0)).slippage, 10.0)


class TestBacktest(unittest.TestCase):
    def run_bt(self, series, signals, *, start="2019-06-03", end="2020-06-30", rules=bt.CapitalRules(),
               params=CostParams(), long_short=False):
        store = Store(series)
        try:
            data = bt.BarData(store.prices(), series.keys(), DAYS[0], end)
            engine = bt.Backtest(data, rules=rules, params=params, ctx=CTX, long_short=long_short)
            return engine.run(signals, start=start, end=end)
        finally:
            store.close()

    def test_zero_edge_loses_exactly_the_costs(self):
        closes = zigzag(len(DAYS))
        sig = [bt.Signal("s1", "sm2:A", "A", decision_before("2019-07-01"), horizon=3)]
        result = self.run_bt({"sm2:A": (closes, None)}, sig)
        self.assertEqual(len(result["fills"]), 2)
        final = result["curve"][-1]["equity"]
        self.assertAlmostEqual(final, 10_000 - result["costs_total"], places=6)
        self.assertGreater(result["costs_total"], 0)

    def test_injected_edge_is_positive_and_slippage_stress_costs_more(self):
        closes = zigzag(len(DAYS))
        opens = list(closes)
        entries = ["2019-07-01", "2019-09-03", "2019-11-01", "2020-02-03"]
        for day in entries:   # +6% from the entry day's close on: an edge the strategy can capture
            i = DAYS.index(day)
            for j in range(i, len(DAYS)):
                closes[j] *= 1.06
                if j > i:
                    opens[j] *= 1.06
        signals = [bt.Signal(f"s{k}", "sm2:A", "A", decision_before(d), horizon=3) for k, d in enumerate(entries)]
        base = self.run_bt({"sm2:A": (closes, opens)}, signals)
        stressed = self.run_bt({"sm2:A": (closes, opens)}, signals, params=CostParams().stressed(2.0))
        self.assertGreater(base["curve"][-1]["equity"], 10_000)
        self.assertLess(stressed["curve"][-1]["equity"], base["curve"][-1]["equity"])
        entry_fill = base["fills"][0]
        self.assertEqual(entry_fill["reason"], "entry")
        for key in ("sizing", "costs", "reference_price", "decision_utc", "entry_time_utc", "month_volume_before",
                    "cost_version", "label"):
            self.assertIn(key, entry_fill)

    def _crash(self, n_stocks, drop, day, *, stop_multiple=10.0):
        series = {}
        for k in range(n_stocks):
            closes = zigzag(len(DAYS))
            opens = list(closes)
            i = DAYS.index(day)
            for j in range(i, len(DAYS)):
                closes[j] *= 1 - drop
                if j > i:
                    opens[j] *= 1 - drop
            series[f"sm2:S{k}"] = (closes, opens)
        # a risk budget large enough that the 25% position cap binds (the loss-limit mechanics are under test)
        rules = bt.CapitalRules(risk_per_trade=0.5, stop_multiple=stop_multiple)
        return series, rules

    def test_daily_loss_limit_blocks_the_next_session(self):
        series, rules = self._crash(1, 0.10, "2019-07-02")
        series["sm2:B"] = (zigzag(len(DAYS)), None)
        signals = [bt.Signal("s1", "sm2:S0", "S0", decision_before("2019-07-01"), horizon=10),
                   bt.Signal("s2", "sm2:B", "B", decision_before("2019-07-03"), horizon=3)]
        result = self.run_bt(series, signals, rules=rules)
        self.assertEqual(result["skipped"].get("blocked-by-loss-limit"), 1)
        self.assertEqual(result["days_blocked"], 1)
        self.assertEqual([t["limit"] for t in result["loss_limit_triggers"]], ["daily"])

    def test_weekly_loss_limit_blocks_the_rest_of_the_week(self):
        series, rules = self._crash(2, 0.11, "2019-07-09")
        series["sm2:B"] = (zigzag(len(DAYS)), None)
        signals = [bt.Signal("s0", "sm2:S0", "S0", decision_before("2019-07-08"), horizon=10),
                   bt.Signal("s1", "sm2:S1", "S1", decision_before("2019-07-08"), horizon=10),
                   bt.Signal("s2", "sm2:B", "B", decision_before("2019-07-11"), horizon=3),
                   bt.Signal("s3", "sm2:B", "B", decision_before("2019-07-15"), horizon=3)]
        result = self.run_bt(series, signals, rules=rules)
        self.assertEqual(result["skipped"].get("blocked-by-loss-limit"), 1)   # Thursday blocked, Monday trades
        self.assertIn("s3", {f["signal_id"] for f in result["fills"]})

    def test_monthly_loss_limit(self):
        series, rules = self._crash(4, 0.16, "2019-07-09")
        series["sm2:B"] = (zigzag(len(DAYS)), None)
        signals = [bt.Signal(f"s{k}", f"sm2:S{k}", f"S{k}", decision_before("2019-07-08"), horizon=10)
                   for k in range(4)]
        signals += [bt.Signal("late", "sm2:B", "B", decision_before("2019-07-29"), horizon=3),
                    bt.Signal("next", "sm2:B", "B", decision_before("2019-08-12"), horizon=3)]
        result = self.run_bt(series, signals, rules=rules)
        self.assertFalse(result["halted"])
        ids = {f["signal_id"] for f in result["fills"]}
        self.assertNotIn("late", ids)
        self.assertIn("next", ids)

    def test_full_stop(self):
        series, rules = self._crash(4, 0.35, "2019-07-09")
        series["sm2:B"] = (zigzag(len(DAYS)), None)
        signals = [bt.Signal(f"s{k}", f"sm2:S{k}", f"S{k}", decision_before("2019-07-08"), horizon=10)
                   for k in range(4)]
        signals.append(bt.Signal("after", "sm2:B", "B", decision_before("2019-09-03"), horizon=3))
        result = self.run_bt(series, signals, rules=rules)
        self.assertTrue(result["halted"])
        self.assertIn("full-stop", {t["reason"] for t in result["trades"]})
        self.assertNotIn("after", {f["signal_id"] for f in result["fills"]})

    def test_wide_volatility_stop_fills_at_the_stop(self):
        series, _ = self._crash(1, 0.30, "2019-07-03")
        sig = [bt.Signal("s1", "sm2:S0", "S0", decision_before("2019-07-01"), horizon=10)]
        result = self.run_bt(series, sig)
        exit_fill = result["fills"][-1]
        self.assertEqual(exit_fill["reason"], bt.STOP_RULE)
        self.assertEqual(exit_fill["price_basis"], "stop")

    def test_contrary_event_and_earnings_exits(self):
        closes = zigzag(len(DAYS))
        sig = [bt.Signal("c", "sm2:A", "A", decision_before("2019-07-01"), horizon=10,
                         contrary_decisions=[decision_before("2019-07-05")]),
               bt.Signal("e", "sm2:A", "A", decision_before("2019-08-01"), horizon=10,
                         earnings_sessions=["2019-08-07"]),
               bt.Signal("x", "sm2:A", "A", decision_before("2019-09-03"), horizon=10,
                         earnings_sessions=["2019-09-03"])]
        result = self.run_bt({"sm2:A": (closes, None)}, sig)
        reasons = {t["signal_id"]: (t["reason"], t["exit_session"]) for t in result["trades"]}
        self.assertEqual(reasons["c"], ("contrary-event", "2019-07-05"))
        self.assertEqual(reasons["e"], ("before-earnings", "2019-08-06"))
        self.assertEqual(result["skipped"].get("earnings-at-entry"), 1)

    def test_no_look_ahead_in_sizing(self):
        quiet = zigzag(len(DAYS))
        wild = list(quiet)
        i = DAYS.index("2019-07-01")
        for j in range(i, len(DAYS)):
            wild[j] = quiet[j] * (3.0 if j % 2 else 0.4)   # the future is wildly different
        sig = [bt.Signal("s1", "sm2:A", "A", decision_before("2019-07-01"), horizon=3)]
        a = self.run_bt({"sm2:A": (quiet, None)}, sig)["fills"][0]["sizing"]
        b = self.run_bt({"sm2:A": (wild, quiet)}, sig)["fills"][0]["sizing"]
        self.assertEqual((a["sigma"], a["median_dollar_volume"], a["prior_close"]),
                         (b["sigma"], b["median_dollar_volume"], b["prior_close"]))

    def test_shorts_need_long_short_mode(self):
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2019-07-01"), direction=-1, horizon=3)]
        result = self.run_bt({"sm2:A": (zigzag(len(DAYS)), None)}, sig)
        self.assertEqual(result["skipped"], {"short-not-allowed": 1})
        result = self.run_bt({"sm2:A": (zigzag(len(DAYS)), None)}, sig, long_short=True)
        self.assertEqual(result["fills"][0]["side"], "sell")

    def test_holdout_refusal(self):
        store = Store({"sm2:A": (zigzag(len(DAYS)), None)})
        try:
            data = bt.BarData(store.prices(), ["sm2:A"], DAYS[0], "2020-12-31")
            engine = bt.Backtest(data, ctx=CTX)
            with self.assertRaises(SealedReadError):
                engine.run([], start="2025-11-03", end="2025-12-05")
            with self.assertRaises(SealedReadError):
                bt.BarData(store.prices(), ["sm2:A"], "2025-11-01", "2025-12-31")
        finally:
            store.close()

    def test_run_registers_and_reports_benchmarks(self):
        series = {"sm2:A": (zigzag(len(DAYS)), None), BENCHMARK_ID: ([100 + 0.01 * i for i in range(len(DAYS))], None)}
        store = Store(series)
        calls = []
        try:
            sig = [bt.Signal("s1", "sm2:A", "A", decision_before("2019-07-01"), horizon=3)]
            out = bt.run(sig, store.prices(), CTX, lambda **kw: calls.append(kw) or True, start="2019-06-03",
                         end="2019-12-31", hypothesis_id="bt:test", family="sample",
                         universe_by_month={"2019-07": [("sm2:A", "A")]}, placebo_draws=5)
        finally:
            store.close()
        self.assertEqual(len(calls), 1)
        self.assertGreater(out["benchmarks"]["spy_buy_and_hold"]["net_return"], 0)
        self.assertEqual(out["benchmarks"]["placebo"]["draws"], 5)
        self.assertIn("deflated_sharpe", out["metrics"])
        self.assertLess(out["stress_2x_slippage"]["net_return"], out["metrics"]["net_return"])
        self.assertEqual(out["label"], SAMPLE_LABEL)


if __name__ == "__main__":
    unittest.main()
