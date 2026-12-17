"""
M10A B3: regression tests for the confirmed findings of the independent read-only review (F1-F11).
Each test fails on the code before the fix. Synthetic data only; paper only.

* F1  the seal accepted non-canonical date text (`20251130`) that SQL then compared as text;
* F2  a holdout run chose its trade direction from holdout data (prereg section 5: the development sign);
* F3  trials for the deflated Sharpe restarted with each recorded pre-registration hash;
* F4  backtest-v2 ignored corporate actions (a split tripped the stop; dividends; the SPY benchmark);
* F5  a missing bar on the exit session held a position to the end of the window; a full-stop
      liquidation was dropped for a position without a bar that day;
* F6  corporate actions v2 and universe inputs were returned for holdout dates without the unseal;
* F8  the -100% sensitivity of missing exits was promised but not computed;
* F9  the placebo drew securities that were not members on the drawn session; no earnings or
      delisting exits;
* F11 the liquidity check used the last 60 bars, not the 60 sessions before the entry.
"""

import unittest
from datetime import date

from src.research_store import backtest_v2 as bt
from src.research_store import engine_runner, holdout
from src.research_store.costs import CostParams
from src.research_store.event_clock import entry_plan
from src.research_store.event_study_v2 import BENCHMARK_ID, Prices, direction_summary
from src.research_store.holdout import SealedReadError, UnsealToken
from src.research_store.prereg import PREREG_VERSION, RefusedRun, RunContext, SAMPLE_LABEL
from src.research_store.reader import ResearchStoreReader
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.reader_v3 import ResearchStoreReaderV3
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir
from tests.research_store._v3_helpers import write_bars_v3

CAL = ResearchCalendar()
FETCHED = "2026-12-08T12:00:00Z"
HASH_A, HASH_B = "a" * 64, "b" * 64
SID = "sm2:0000000001:primary"
CTX = RunContext("sample", None, SAMPLE_LABEL)
DAYS = [d.isoformat() for d in CAL.sessions(date(2019, 1, 2), date(2020, 12, 31))]
HOLDOUT_CTX = RunContext("holdout", HASH_A, f"HOLDOUT {PREREG_VERSION}", UnsealToken(HASH_A),
                         holdout.HOLDOUT_START.isoformat(), holdout.HOLDOUT_END.isoformat())


def zigzag(n, base=50.0, amp=0.01):
    return [base * (1 + (amp if i % 2 else -amp)) for i in range(n)]


def decision_before(session):
    prev = CAL.previous_session(date.fromisoformat(session))
    return CAL.close_utc(prev).strftime("%Y-%m-%dT%H:%M:%SZ")


def action(kind, symbol, day, **details):
    return {"action_type": kind, "symbol": symbol, "effective_date": day, "details": details}


class Store:
    """Bars ({sid: [bar]}) and corporate actions v2 written BEFORE the reader opens."""

    def __init__(self, bars_by_sid, actions=()):
        self.tmp = TempDir()
        self.path = self.tmp.join("r.db")
        with ResearchStoreWriter(self.path) as writer:
            for sid, bars in bars_by_sid.items():
                write_bars_v3(writer, security_id=sid, symbol=sid.split(":")[-1], asof_date="2020-12-31", feed="sip",
                              bars=bars, fetched_at=FETCHED, vintage="2026-12-08")
            for a in actions:
                writer.add_corporate_action_v2(action_type=a["action_type"], symbol=a["symbol"],
                                               effective_date=a["effective_date"], effective_field="ex_date",
                                               details=a["details"], knowable_basis="test",
                                               knowable_at="2019-01-02T12:00:00Z", fetched_at=FETCHED,
                                               other_symbol=a.get("other_symbol"))
            writer.commit()
        self.reader = ResearchStoreReaderV3(self.path)

    def prices(self):
        return Prices(self.reader, CTX, FETCHED)

    def close(self):
        self.reader.close()
        self.tmp.cleanup()


def bars_of(closes, days=DAYS, opens=None, skip=()):
    opens = opens or closes
    return [{"session_date": d, "open": o, "high": max(o, c), "low": min(o, c), "close": c, "volume": 1_000_000.0}
            for d, o, c in zip(days, opens, closes) if d not in skip]


class TestSealHardening(unittest.TestCase):
    """F1 and F6."""

    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")
        with ResearchStoreWriter(self.path) as writer:
            bars = [{"session_date": d, "open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0, "volume": 1000}
                    for d in ("2025-11-26", "2025-11-28", "2025-12-01", "2025-12-31")]
            writer.add_bars_v2(security_id=SID, symbol="AAA", asof_date="2025-12-31", feed="sip", bars=bars,
                               fetched_at=FETCHED, vintage="2026-12-08")
            for kind, day in (("cash_dividend", "2025-06-02"), ("cash_merger", "2025-12-15"),
                              ("cash_dividend", "2027-01-04")):
                writer.add_corporate_action_v2(action_type=kind, symbol="AAA", effective_date=day,
                                               effective_field="ex_date", details={"rate": 1.0},
                                               knowable_basis="test", knowable_at="2025-05-01T12:00:00Z",
                                               fetched_at=FETCHED)
            for day in ("2025-11-28", "2025-12-02"):
                writer.add_universe_v2_member(as_of_date=day, security_id=SID, rule_version="universe-v2",
                                              mode="strict", build_id="b", inputs={"prior_close": 10.0},
                                              knowable_at="2025-11-01T12:00:00Z", fetched_at=FETCHED, cik="1",
                                              symbol="AAA")
                writer.add_universe_membership(as_of_date=day, security_key="AAA", rule_version="universe-v1",
                                               member=True, reason="member", inputs={"prior_close": 10.0},
                                               knowable_at="2025-11-01T12:00:00Z", fetched_at=FETCHED)
            writer.commit()

    def tearDown(self):
        self.tmp.cleanup()

    def test_non_canonical_dates_are_refused(self):
        with ResearchStoreReaderV2(self.path) as reader:
            view = reader.as_of_v2(FETCHED)
            for end in ("20251130", "2025-W48-7", "2025-11-30junk"):
                with self.assertRaises(SealedReadError, msg=end):   # before the fix: returned holdout bars
                    view.daily_bars_v2(SID, "2025-11-01", end)
            with self.assertRaises(SealedReadError):
                view.daily_bars_v2(SID, "20251101", "2025-11-30")
            self.assertEqual(len(view.daily_bars_v2(SID, "2025-11-01", "2025-11-30T23:59:59Z")), 2)
        with self.assertRaises(SealedReadError):
            holdout.guard_range("2025-11-01", "20251130", unsealed=False)

    def test_returned_rows_are_checked_again(self):
        rows = [{"session_date": "2025-11-28"}, {"session_date": "2025-12-01"}]
        with self.assertRaises(SealedReadError):
            holdout.guard_rows(rows, unsealed=False)
        self.assertEqual(len(holdout.guard_rows(rows, unsealed=True)), 2)
        with self.assertRaises(SealedReadError):
            holdout.guard_rows([{"session_date": "2026-12-01"}], unsealed=True)

    def test_actions_are_sealed_by_effective_date(self):
        with ResearchStoreWriter(self.path) as writer:
            writer.record_unseal(prereg_sha256=HASH_A, acknowledgement="i-understand-this-is-one-time",
                                 tool_version="test")
        with ResearchStoreReaderV2(self.path) as reader:
            sealed = reader.as_of_v2(FETCHED).corporate_actions_v2(["AAA"])
            self.assertEqual([a["effective_date"] for a in sealed], ["2025-06-02"])
            self.assertEqual(len(reader.as_of_v2(FETCHED).corporate_actions_v2()), 1)
            unsealed = reader.as_of_v2(FETCHED, unseal=UnsealToken(HASH_A)).corporate_actions_v2(["AAA"])
            self.assertEqual([a["effective_date"] for a in unsealed], ["2025-06-02", "2025-12-15"])

    def test_universe_inputs_are_sealed(self):
        with ResearchStoreReaderV2(self.path) as reader:
            view = reader.as_of_v2(FETCHED)
            self.assertEqual(len(view.universe_v2("2025-11-28", "universe-v2", "strict", "b")), 1)
            with self.assertRaises(SealedReadError):
                view.universe_v2("2025-12-02", "universe-v2", "strict", "b")
            self.assertEqual(len(view.universe("2025-11-28", "universe-v1")), 1)
            with self.assertRaises(SealedReadError):
                view.universe("2025-12-02", "universe-v1")
        with ResearchStoreReader(self.path) as reader:
            with self.assertRaises(SealedReadError):
                reader.as_of(FETCHED).universe("2025-12-02", "universe-v1")


def es_row(ar, session="2020-03-02", year=2020):
    return {"excluded": None, "ar": ar, "entry_session": session, "year": year, "ar_mm": None, "bhar": ar,
            "car": ar, "flags": [], "cost_long": 0.001, "cost_short": 0.001, "cost_long_2x": 0.002,
            "cost_short_2x": 0.002, "abs_ar": None, "naive_abs": None, "event_id": f"e{session}{ar}",
            "event_type": "earnings", "subtype": None, "horizon": 5, "variant": "B"}


class TestHoldoutDirection(unittest.TestCase):
    """F2: the holdout trades the development sign, never one chosen from holdout data."""

    def test_the_given_direction_is_used(self):
        rows = [es_row(-0.02, f"2020-03-{d:02d}") for d in (2, 3, 4, 5, 6)]
        chosen = direction_summary(rows)
        self.assertEqual((chosen["direction"], chosen["direction_source"]), (-1, "data"))
        fixed = direction_summary(rows, 1)
        self.assertEqual((fixed["direction"], fixed["direction_source"]), (1, "development"))
        self.assertAlmostEqual(fixed["net"]["mean"], -0.021)

    def test_holdout_summaries_need_a_development_direction(self):
        from src.research_store.event_study_v2 import summarize
        rows = [es_row(0.01, f"2020-03-{d:02d}") for d in (2, 3, 4)]
        calls = []
        out = summarize(rows, HOLDOUT_CTX, lambda **kw: calls.append(kw) or True, directions={})
        self.assertEqual([s["hypothesis_id"] for s in out], ["volatility:earnings:h5:B"])
        out = summarize(rows, HOLDOUT_CTX, lambda **kw: calls.append(kw) or True,
                        directions={"direction:earnings:h5:B": -1})
        direction = [s for s in out if s["hypothesis_id"].startswith("direction:")][0]["result"]
        self.assertEqual((direction["direction"], direction["direction_source"]), (-1, "development"))

    def test_runner_refusals(self):
        with self.assertRaises(RefusedRun):   # refused before anything is read
            engine_runner.event_study(None, None, HOLDOUT_CTX, run_cutoff=FETCHED, mode="strict", build_id="b")
        good = {"run_kind": "development", "prereg_sha256": HASH_A, "mode": "strict",
                "summaries": [{"hypothesis_id": "direction:earnings:h5:B", "result": {"direction": -1}},
                              {"hypothesis_id": "volatility:earnings:h5:B", "result": {}}]}
        self.assertEqual(engine_runner.development_directions(good, HOLDOUT_CTX, mode="strict"),
                         {"direction:earnings:h5:B": -1})
        for bad in ({**good, "prereg_sha256": HASH_B}, {**good, "mode": "static-reference"},
                    {**good, "run_kind": "sample"}, None):
            with self.assertRaises(RefusedRun):
                engine_runner.development_directions(bad, HOLDOUT_CTX, mode="strict")
        study = {"label": HOLDOUT_CTX.label, "run_kind": "holdout", "prereg_sha256": HASH_A, "direction_source": "data"}
        for wrong in (study, {**study, "direction_source": "development", "prereg_sha256": HASH_B}):
            with self.assertRaises(RefusedRun):
                engine_runner.backtest(None, None, HOLDOUT_CTX, study=wrong, run_cutoff=FETCHED, mode="strict",
                                       build_id="b", start="2025-12-01", end="2026-11-30")


class TestTrialCount(unittest.TestCase):
    """F3: a new pre-registration hash never restarts the deflated-Sharpe trial count."""

    def test_every_hash_counts(self):
        tmp = TempDir()
        try:
            path = tmp.join("r.db")
            with ResearchStoreWriter(path) as writer:
                for key, digest, family, kind in (("k1", HASH_A, "primary-direction", "development"),
                                                  ("k2", HASH_A, "secondary", "development"),
                                                  ("k3", HASH_B, "primary-direction", "development"),
                                                  ("k4", "0" * 64, "sample", "sample")):
                    writer.register_variant(variant_key=key, prereg_sha256=digest, engine="e", family=family,
                                            hypothesis_id=key, spec={}, run_kind=kind)
                writer.commit()
            with ResearchStoreReaderV2(path) as reader:
                dev_b = RunContext("development", HASH_B, f"DEVELOPMENT {PREREG_VERSION}")
                self.assertEqual(engine_runner.trial_count(reader, dev_b), 4)   # 3 non-sample + this one
                self.assertEqual(engine_runner.trial_count(reader, CTX), 2)
        finally:
            tmp.cleanup()


class TestBacktestFixes(unittest.TestCase):
    """F4, F5, F8, F9, F11."""

    def run_bt(self, bars_by_sid, signals, actions=(), *, end="2020-06-30", rules=bt.CapitalRules()):
        store = Store(bars_by_sid, actions)
        try:
            symbols = {sid: [sid.split(":")[-1]] for sid in bars_by_sid}
            data = bt.BarData(store.prices(), bars_by_sid.keys(), DAYS[0], end, symbols=symbols)
            engine = bt.Backtest(data, rules=rules, params=CostParams(), ctx=CTX)
            return engine.run(signals, start="2019-06-03", end=end)
        finally:
            store.close()

    def split_series(self):
        split = DAYS.index("2020-05-15")
        return [c / 2 if i >= split else c for i, c in enumerate(zigzag(len(DAYS)))]

    def test_a_split_rescales_the_position(self):
        # Before the fix: the post-split open tripped the wide stop and booked a -50% trade.
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2020-05-13"), horizon=5)]
        acts = [action("forward_split", "A", "2020-05-15", old_rate=1, new_rate=2),
                action("cash_dividend", "A", "2020-05-18", rate=0.5)]
        result = self.run_bt({"sm2:A": bars_of(self.split_series())}, sig, acts)
        trade = result["trades"][0]
        self.assertEqual(trade["reason"], "horizon")
        entry, exit_ = result["fills"][0], result["fills"][-1]
        self.assertEqual(exit_["shares"], 2 * entry["shares"])
        self.assertAlmostEqual(trade["income"], 2 * entry["shares"] * 0.5)
        self.assertAlmostEqual(result["income_total"], trade["income"])
        self.assertLess(abs(trade["gross_return"] - trade["income"] / (entry["shares"] * entry["reference_price"])),
                        0.03)
        self.assertGreater(result["curve"][-1]["equity"], 10_000 - result["costs_total"] - 100)

    def test_a_split_in_the_lookback_does_not_inflate_the_volatility(self):
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2020-05-26"), horizon=3)]
        acts = [action("forward_split", "A", "2020-05-15", old_rate=1, new_rate=2)]
        with_action = self.run_bt({"sm2:A": bars_of(self.split_series())}, sig, acts)
        self.assertLess(with_action["fills"][0]["sizing"]["sigma"], 0.03)
        without = self.run_bt({"sm2:A": bars_of(self.split_series())}, sig)
        self.assertGreater(without["fills"][0]["sizing"]["sigma"], 0.05)

    def test_a_cash_merger_closes_at_the_consideration(self):
        days = [d for d in DAYS if d <= "2020-05-29"]
        sig = [bt.Signal("s", "sm2:B", "B", decision_before("2020-05-26"), horizon=10)]
        acts = [action("cash_merger", "B", "2020-06-01", rate=56.0)]
        result = self.run_bt({"sm2:B": bars_of(zigzag(len(days)), days)}, sig, acts)
        trade, exit_ = result["trades"][0], result["fills"][-1]
        self.assertEqual((trade["exit_session"], exit_["price_basis"], exit_["reference_price"]),
                         ("2020-06-01", "consideration", 56.0))
        self.assertTrue(trade["reason"].startswith("delisting-return-v1:cash_merger"))
        self.assertEqual(result["unresolved_exits"], 0)

    def test_the_spy_benchmark_counts_dividends(self):
        store = Store({BENCHMARK_ID: bars_of([100.0] * len(DAYS))},
                      [action("cash_dividend", "SPY", "2019-09-03", rate=1.0)])
        try:
            data = bt.BarData(store.prices(), [BENCHMARK_ID], DAYS[0], "2019-12-31",
                              symbols={BENCHMARK_ID: ["SPY"]})
            out = bt.spy_buy_and_hold(data, start="2019-06-03", end="2019-12-31", initial=10_000.0,
                                      params=CostParams(), security_id=BENCHMARK_ID)
        finally:
            store.close()
        self.assertGreater(out["net_return"], 0.005)    # price-only: about -0.3% (costs only)
        self.assertGreater(out["income"], 90)

    def test_a_missing_exit_bar_closes_at_the_next_open(self):
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2019-07-01"), horizon=5)]
        result = self.run_bt({"sm2:A": bars_of(zigzag(len(DAYS)), skip={"2019-07-08"})}, sig)
        trade = result["trades"][0]
        self.assertEqual((trade["exit_session"], trade["reason"]), ("2019-07-09", "horizon:late"))
        self.assertEqual(result["late_exits"], 1)

    def test_a_full_stop_liquidation_waits_for_the_next_bar(self):
        series = {}
        for k in range(4):
            closes = zigzag(len(DAYS))
            opens = list(closes)
            i = DAYS.index("2019-07-09")
            for j in range(i, len(DAYS)):
                closes[j] *= 0.65
                if j > i:
                    opens[j] *= 0.65
            series[f"sm2:S{k}"] = bars_of(closes, opens=opens, skip={"2019-07-10"} if k == 0 else ())
        signals = [bt.Signal(f"s{k}", f"sm2:S{k}", f"S{k}", decision_before("2019-07-08"), horizon=10)
                   for k in range(4)]
        result = self.run_bt(series, signals, rules=bt.CapitalRules(risk_per_trade=0.5, stop_multiple=10.0))
        self.assertTrue(result["halted"])
        by_signal = {t["signal_id"]: (t["reason"], t["exit_session"]) for t in result["trades"]}
        self.assertEqual(by_signal["s0"], ("full-stop", "2019-07-11"))
        self.assertEqual(by_signal["s1"], ("full-stop", "2019-07-10"))

    def test_missing_exits_carry_the_worthless_sensitivity(self):
        days = [d for d in DAYS if d <= "2019-07-03"]
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2019-07-01"), horizon=10, listed_to="2019-07-05")]
        result = self.run_bt({"sm2:A": bars_of(zigzag(len(days)), days)}, sig, end="2019-07-31")
        self.assertEqual(result["unresolved_exits"], 1)
        trade = result["trades"][0]
        self.assertTrue(trade["missing_exit"])
        m = bt.metrics(result, initial=10_000.0)
        self.assertAlmostEqual(m["net_return"] - m["net_return_missing_exits_worthless"],
                               trade["exit_value"] / 10_000.0)

    def test_liquidity_uses_the_sixty_sessions_before_the_entry(self):
        closes = zigzag(len(DAYS))
        gap = {d for d in DAYS if "2019-04-01" <= d <= "2019-06-27"}
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2019-07-01"), horizon=3)]
        result = self.run_bt({"sm2:A": bars_of(closes, skip=gap)}, sig)   # 60 bars exist, but not in 60 sessions
        self.assertEqual(result["skipped"], {"liquidity": 1})
        result = self.run_bt({"sm2:A": bars_of(closes, skip={"2019-06-28"})}, sig)
        self.assertEqual(result["skipped"], {"no-prior-bar": 1})

    def test_the_placebo_draws_members_of_the_drawn_session(self):
        captured = []

        class Stub:
            def run(self, signals, start, end):
                captured.extend(signals)
                return {"curve": []}
        signals = [bt.Signal(f"s{k}", "sm2:X", "X", decision_before("2019-07-10"), horizon=5) for k in range(3)]
        pool = {"2019-07": [("2019-07-01", "sm2:A", "A"), ("2019-07-15", "sm2:B", "B")]}
        bt.placebo(lambda: Stub(), signals, pool, start="2019-06-03", end="2019-12-31", draws=20,
                   initial=10_000.0, listed_to={"sm2:B": "2019-07-20"}, earnings={"sm2:A": ["2019-07-03"]})
        self.assertEqual(len(captured), 60)
        for fake in captured:
            entry = entry_plan(fake.decision_utc, "B", CAL).entry_session
            self.assertEqual(entry, {"sm2:A": "2019-07-01", "sm2:B": "2019-07-15"}[fake.security_id])
            self.assertEqual(fake.listed_to, "2019-07-20" if fake.security_id == "sm2:B" else None)
            self.assertEqual(fake.earnings_sessions, ["2019-07-03"] if fake.security_id == "sm2:A" else [])


if __name__ == "__main__":
    unittest.main()
