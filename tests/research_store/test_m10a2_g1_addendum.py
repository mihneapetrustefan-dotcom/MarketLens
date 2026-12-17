"""
M10A2 G1 addendum (owner-approved 2026-12-16).
* Item 3: every secondary-family (static-reference) month before 2019-07-01 is labelled "survivorship-biased:
  descriptive only, never a gate input" in the v3 evidence report and in the engine outputs, and the stage-gate
  evaluator refuses those months as gate inputs (fail closed: an input that does not state its family or period
  is refused too); the pre-registration DRAFT records items 1-3.
* Item 7 (G1-7): no daily `bars-v2-asof` series (nor an M09 `bars-v1-unscoped` bar) can reach an engine path after
  the `returns_v2.require_v2_scope` widening; only the minute pairs (`rs_bars_minute`) are read through v2 code.
Synthetic data only; no vendor call.
"""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts import research_stage_gate
from src.research_store import backtest_v2 as bt, evidence_v3, stage_gate
from src.research_store.backtest_v2 import EXIT_RULES
from src.research_store.returns_v2 import ACTION_RULE
from src.research_store.costs import CostParams
from src.research_store.engine_runner import family_fields
from src.research_store.prereg import SAMPLE_LABEL
from src.research_store.reader_v3 import ResearchStoreReaderV3
from src.research_store.universe_v3 import STRICT_FROM, SURVIVORSHIP_LABEL, survivorship_label
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir
from tests.research_store.test_m10a_review_fixes import CTX, DAYS, Store, action, bars_of, decision_before, zigzag

FETCHED = "2026-12-16T12:00:00Z"
HID = "direction:earnings:h5:B"


def study(mode="strict", first="2016-01-01", **extra):
    out = {"label": SAMPLE_LABEL, "summaries": [], "mode": mode, "period": {"first": first, "last": "2025-11-30"},
           "actions": ACTION_RULE}
    out.update(extra)
    return out


def backtest(mode="strict", start="2019-07-01", exits=EXIT_RULES, actions=ACTION_RULE):
    return {"label": SAMPLE_LABEL, "mode": mode,
            "spec": {"start": start, "end": "2025-11-30", "exits": exits, "actions": actions}}


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = research_stage_gate.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestTheLabel(unittest.TestCase):
    def test_the_label_text_and_its_boundary(self):
        self.assertEqual(SURVIVORSHIP_LABEL, "survivorship-biased: descriptive only, never a gate input")
        self.assertEqual(STRICT_FROM, "2019-07-01")
        self.assertEqual(survivorship_label("static-reference", "2016-01"), SURVIVORSHIP_LABEL)
        self.assertEqual(survivorship_label("static-reference", "2019-06-28"), SURVIVORSHIP_LABEL)
        self.assertIsNone(survivorship_label("static-reference", "2019-07"))
        self.assertIsNone(survivorship_label("static-reference", "2019-07-01"))
        self.assertIsNone(survivorship_label("strict", "2016-01"))       # the strict family is refused before 2019-07

    def test_engine_outputs_state_family_period_and_label(self):
        self.assertEqual(family_fields("strict", "2016-01-01"), {"mode": "strict", "family_label": "primary"})
        static = family_fields("static-reference", "2016-01-01")
        self.assertEqual((static["mode"], static["family_label"]), ("static-reference", "secondary"))
        self.assertEqual(static["survivorship"], {"before": "2019-07-01", "label": SURVIVORSHIP_LABEL})
        self.assertNotIn("survivorship", family_fields("static-reference", "2019-07-01"))


class TestGateRefusesTheMonths(unittest.TestCase):
    def test_a_strict_input_with_family_and_period_is_accepted(self):
        self.assertEqual(stage_gate.check_inputs(study(), {HID: backtest()}), "strict")
        self.assertEqual(stage_gate.check_inputs(study(), {}), "strict")

    def test_secondary_months_before_2019_07_are_refused_as_gate_inputs(self):
        for first in ("2016-01-01", "2019-06-30"):
            with self.assertRaises(stage_gate.GateInputRefused) as caught:
                stage_gate.check_inputs(study("static-reference", first))
            self.assertIn(SURVIVORSHIP_LABEL, str(caught.exception))
        with self.assertRaises(stage_gate.GateInputRefused) as caught:     # a backtest reaching before 2019-07
            stage_gate.check_inputs(study(), {HID: backtest("static-reference", "2018-01-02")})
        self.assertIn(SURVIVORSHIP_LABEL, str(caught.exception))
        self.assertIn(HID, str(caught.exception))

    def test_the_secondary_family_is_never_gate_eligible(self):
        with self.assertRaises(stage_gate.GateInputRefused) as caught:
            stage_gate.check_inputs(study("static-reference", "2019-07-01"))
        self.assertIn("never gate-eligible", str(caught.exception))

    def test_fail_closed_without_family_or_period_and_on_mixed_families(self):
        for bad in ({"label": SAMPLE_LABEL, "summaries": []},                     # an M10A-era output
                    study(mode=None), study(mode="v2-strict"),
                    {**study(), "period": None}, {**study(), "period": {"first": ""}}):
            with self.assertRaises(stage_gate.GateInputRefused):
                stage_gate.check_inputs(bad)
        with self.assertRaises(stage_gate.GateInputRefused):
            stage_gate.check_inputs(study(), {HID: {"label": SAMPLE_LABEL,
                                                    "spec": {"start": "2019-07-01", "exits": EXIT_RULES,
                                                             "actions": ACTION_RULE}}})
        with self.assertRaises(stage_gate.GateInputRefused):
            stage_gate.check_inputs(study(), {HID: {"label": SAMPLE_LABEL, "mode": "strict",
                                                    "spec": {"exits": EXIT_RULES, "actions": ACTION_RULE}}})

    def test_the_script_refuses_before_writing_any_verdict(self):
        tmp = TempDir()
        try:
            out_dir = tmp.join("reports")
            path = tmp.join("es.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(study("static-reference", "2016-01-01"), handle)
            code, out, err = run(["--event-study", path, "--out", out_dir])
            self.assertEqual(code, research_stage_gate.EXIT_REFUSED)
            self.assertIn(SURVIVORSHIP_LABEL, err)
            self.assertFalse(os.path.exists(out_dir))                      # nothing evaluated, nothing written
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(study(), handle)
            bts = tmp.join("bt.json")
            with open(bts, "w", encoding="utf-8") as handle:
                json.dump({HID: backtest("static-reference", "2016-01-04")}, handle)
            code, _, err = run(["--event-study", path, "--backtests", bts, "--out", out_dir])
            self.assertEqual(code, research_stage_gate.EXIT_REFUSED)
            self.assertIn(SURVIVORSHIP_LABEL, err)
            code, out, err = run(["--event-study", path, "--out", out_dir])
            self.assertEqual(code, research_stage_gate.EXIT_OK, err)
            self.assertIn("E12 KILL RULE", out)
        finally:
            tmp.cleanup()


class TestEvidenceReportLabel(unittest.TestCase):
    def test_secondary_months_before_2019_07_carry_the_label(self):
        tmp = TempDir()
        try:
            store = tmp.join("research_sample_g1.db")
            build = "sm3-static-reference-test"
            with ResearchStoreWriter(store) as w:
                for family, label, build_id in (("static-reference", "secondary", build), ("strict", "primary",
                                                                                          "sm3-strict-test")):
                    for day in ("2019-05-15", "2019-06-28", "2019-07-01", "2019-08-01"):
                        if family == "strict" and day < STRICT_FROM:
                            continue
                        w.add_universe_v3_member(as_of_date=day, security_id="sm3:0000000001:common:s1",
                                                 rule_version="universe-v3", family=family, family_label=label,
                                                 build_id=build_id, inputs={}, knowable_at=f"{day}T00:00:00Z",
                                                 fetched_at=FETCHED, cik="0000000001", class_key="common",
                                                 symbol="AAA", exchange="NYSE")
                w.commit()
            with ResearchStoreReaderV3(store) as reader:
                report = evidence_v3.build_report(reader, family="static-reference", build_id=build)
                strict = evidence_v3.build_report(reader, family="strict", build_id="sm3-strict-test")
            months = report["members_per_month"]
            self.assertEqual([m for m, c in months.items() if c.get("label") == SURVIVORSHIP_LABEL],
                             ["2019-05", "2019-06"])
            self.assertNotIn("label", months["2019-07"])
            self.assertEqual(report["survivorship_biased_months"],
                             {"months": 2, "first": "2019-05", "last": "2019-06", "label": SURVIVORSHIP_LABEL,
                              "before": "2019-07-01"})
            markdown = evidence_v3.to_markdown(report)
            self.assertIn(SURVIVORSHIP_LABEL, markdown)
            self.assertIn(f"| 2019-05 | 1 | 1 | 1 | {SURVIVORSHIP_LABEL} |", markdown)
            self.assertIsNone(strict["survivorship_biased_months"])
            self.assertNotIn(SURVIVORSHIP_LABEL, evidence_v3.to_markdown(strict))
        finally:
            tmp.cleanup()


ENGINE_MODULES = ("event_study_v2", "backtest_v2", "engine_runner", "events_m10", "universe_v3", "bars_v3",
                  "stage_gate", "event_clock", "costs")
#: every reader method that returns daily bars of another scope than `bars-v3-segment`
V1_V2_DAILY_READS = ("daily_bars_v2", "close_by_symbol(", "raw_bars", "v1_bars_labelled", "security_bars(",
                     "rs_bars_daily_v2")


class TestNoDailyV2BarsReachAnEngine(unittest.TestCase):
    """G1-7: `require_v2_scope` accepts `bars-v2-asof` by default (kept for the unchanged return algorithms and their
    unit tests), but no engine path can hand it such a series."""

    def test_the_engine_modules_never_name_a_v1_or_v2_daily_read(self):
        import re
        from src.research_store.prereg import repo_root
        for name in ENGINE_MODULES:
            text = (repo_root() / "src" / "research_store" / f"{name}.py").read_text(encoding="utf-8")
            for needle in V1_V2_DAILY_READS:
                self.assertNotIn(needle, text, f"{name}.py names {needle}")
            self.assertIsNone(re.search(r"rs_bars_daily(?!_v3)", text), f"{name}.py names a v1/v2 bars table")

    def test_prices_refuses_any_daily_scope_but_bars_v3_segment(self):
        from unittest import mock
        from src.research_store.event_study_v2 import Prices
        from src.research_store.returns_v2 import ScopeError
        for scope in ("bars-v2-asof", "bars-v1-unscoped", None):
            view = mock.Mock()
            view.security_bars_v3.return_value = [{"session_date": "2020-01-02", "close": 1.0, "scope": scope}]
            prices = Prices(mock.Mock(), mock.Mock(unseal=None), "2026-12-16T00:00:00Z")
            with mock.patch.object(Prices, "view", return_value=view):
                with self.assertRaises(ScopeError):
                    prices.bars("sid", "2020-01-01", "2020-01-31")
        view.security_bars_v3.return_value = [{"session_date": "2020-01-02", "close": 1.0,
                                               "scope": "bars-v3-segment"}]
        with mock.patch.object(Prices, "view", return_value=view):
            self.assertEqual(len(prices.bars("sid", "2020-01-01", "2020-01-31")), 1)

    def test_the_engine_chain_never_reads_v1_or_v2_daily_bars(self):
        """The M10A dry-run store, plus a `bars-v2-asof` series for the same security and SPY (other prices): the
        event study, the backtest and the gate run with every v1/v2 daily read patched to fail."""
        from unittest import mock
        from scripts import research_engines
        from src.research_store.event_study_v2 import BENCHMARK_ID
        from src.research_store.reader import AsOfView
        from src.research_store.reader_v2 import AsOfViewV2
        from tests.research_store import test_m10a_engines_dry_run as dry

        class Store:                                   # the dry-run store, built by its own setUpClass
            pass
        dry.TestDryRun.setUpClass.__func__(Store)
        try:
            days = [d.isoformat() for d in dry.CAL.sessions(__import__("datetime").date(2018, 6, 1),
                                                            __import__("datetime").date(2020, 12, 31))]
            with ResearchStoreWriter(Store.store) as w:
                for sid, symbol in ((dry.SID, "AAA"), (BENCHMARK_ID, "SPY")):
                    w.add_bars_v2(security_id=sid, symbol=symbol, asof_date="2020-12-31", feed="sip",
                                  bars=[{"session_date": d, "open": 9e3, "high": 9e3, "low": 9e3, "close": 9e3,
                                         "volume": 1.0} for d in days], fetched_at=dry.FETCHED, vintage="2026-12-08")
                w.commit()
            with ResearchStoreReaderV3(Store.store) as reader:
                self.assertGreater(reader.counts_v2()["rs_bars_daily_v2"], 0)
            fail = AssertionError("a v1/v2 daily bar read reached an engine path")
            patches = [mock.patch.object(AsOfViewV2, "daily_bars_v2", side_effect=fail),
                       mock.patch.object(AsOfViewV2, "close_by_symbol", side_effect=fail),
                       mock.patch.object(AsOfViewV2, "v1_bars_labelled", side_effect=fail),
                       mock.patch.object(AsOfView, "raw_bars", side_effect=fail)]
            started = [patcher.start() for patcher in patches]
            try:
                code, out, err = dry.run(research_engines, ["event-study", "--store", Store.store, "--run-kind",
                                                            "sample", "--out", Store.out])
                self.assertEqual(code, 0, err)
                study_path = os.path.join(Store.out, sorted(os.listdir(Store.out))[-1])
                with open(study_path, encoding="utf-8") as handle:
                    study = json.load(handle)
                self.assertEqual(study["event_counts"]["attached"], 12)
                code, out, err = dry.run(research_engines, ["backtest", "--store", Store.store, "--run-kind",
                                                            "sample", "--event-study", study_path,
                                                            "--placebo-draws", "3", "--from", "2019-01-02",
                                                            "--to", "2020-06-30", "--out", Store.out])
                self.assertEqual(code, 0, err)
                bt_path = os.path.join(Store.out, sorted(n for n in os.listdir(Store.out)
                                                         if n.startswith("backtest"))[-1])
                code, out, err = run(["--event-study", study_path, "--backtests", bt_path, "--out",
                                      Store.tmp.join("gate")])
                self.assertEqual(code, 0, err)
                self.assertEqual([m.call_count for m in started], [0, 0, 0, 0])
            finally:
                for patcher in patches:
                    patcher.stop()
            with open(bt_path, encoding="utf-8") as handle:
                backtests = json.load(handle)
            fills = [f for b in backtests.values() for f in b["fills"]]
            self.assertTrue(fills)
            self.assertTrue(all(0 < f["reference_price"] < 1000 for f in fills))     # never the v2 price 9e3
        finally:
            Store.tmp.cleanup()


class TestBarsEndInsideAnOpenSegment(unittest.TestCase):
    """G1-6: a position whose bars end while its segment is still open (no closure date, or one dated after the
    planned exit: a coverage gap or an unconfirmed closure). Under `exit-rules-v1` it stayed open at its stale close
    until the closure date or, without one, the end of the window, uncounted (on the sample: 1,424 and 1,513
    sessions for the Sprint and Celgene segments with their closure unset). `exit-rules-v2` closes it at its last
    close on its planned exit session at the latest, counted as a missing exit; `exit-rules-v3` (review F8) also when
    the run ends first."""

    def run_bt(self, bars_by_sid, signals, actions=(), *, end="2019-07-31"):
        store = Store(bars_by_sid, actions)
        try:
            symbols = {sid: [sid.split(":")[-1]] for sid in bars_by_sid}
            data = bt.BarData(store.prices(), bars_by_sid.keys(), DAYS[0], end, symbols=symbols)
            return bt.Backtest(data, params=CostParams(), ctx=CTX).run(signals, start="2019-06-03", end=end)
        finally:
            store.close()

    def test_the_version_and_the_rule_ids(self):
        self.assertEqual((bt.EXIT_RULES, bt.SUPERSEDED_EXIT_RULES, bt.BARS_ENDED_RULE),
                         ("exit-rules-v3", ("exit-rules-v1", "exit-rules-v2"), "backtest-bars-ended-v1"))

    def test_bars_ending_inside_an_open_segment_close_as_a_counted_missing_exit(self):
        days = [d for d in DAYS if d <= "2019-07-03"]
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2019-07-01"), horizon=5)]     # listed_to unset
        result = self.run_bt({"sm2:A": bars_of(zigzag(len(days)), days)}, sig)
        trade, entry, exit_ = result["trades"][0], result["fills"][0], result["fills"][-1]
        self.assertEqual((trade["reason"], trade["missing_exit"], exit_["price_basis"]),
                         (bt.BARS_ENDED_RULE, True, "last-close"))
        self.assertEqual(trade["exit_session"], entry["planned_exit"])        # not the end of the window
        self.assertLess(trade["exit_session"], "2019-07-31")
        self.assertEqual(exit_["reference_price"], bars_of(zigzag(len(days)), days)[-1]["close"])
        self.assertEqual((result["unresolved_exits"], result["bars_ended_exits"]), (1, 1))
        m = bt.metrics(result, initial=10_000.0)
        self.assertEqual((m["unresolved_exits"], m["bars_ended_exits"]), (1, 1))
        self.assertAlmostEqual(m["net_return"] - m["net_return_missing_exits_worthless"],
                               trade["exit_value"] / 10_000.0)

    def test_a_documented_consideration_before_the_planned_exit_is_still_applied(self):
        days = [d for d in DAYS if d <= "2019-07-03"]
        sig = [bt.Signal("s", "sm2:B", "B", decision_before("2019-07-01"), horizon=10)]
        result = self.run_bt({"sm2:B": bars_of(zigzag(len(days)), days)}, sig,
                             [action("cash_merger", "B", "2019-07-08", rate=56.0)])
        trade = result["trades"][0]
        self.assertTrue(trade["reason"].startswith("delisting-return-v1:cash_merger"))
        self.assertEqual((trade["exit_session"], result["unresolved_exits"], result["bars_ended_exits"]),
                         ("2019-07-08", 0, 0))

    def test_a_halt_with_later_bars_is_a_late_exit(self):
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2019-07-01"), horizon=5)]
        halt = {"2019-07-05", "2019-07-08", "2019-07-09"}
        result = self.run_bt({"sm2:A": bars_of(zigzag(len(DAYS)), skip=halt)}, sig)
        trade = result["trades"][0]
        self.assertEqual((trade["exit_session"], trade["reason"], trade["missing_exit"]),
                         ("2019-07-10", "horizon:late", False))
        self.assertEqual((result["late_exits"], result["bars_ended_exits"]), (1, 0))

    def test_a_known_closure_keeps_its_own_rule(self):
        days = [d for d in DAYS if d <= "2019-07-03"]
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2019-07-01"), horizon=10, listed_to="2019-07-05")]
        result = self.run_bt({"sm2:A": bars_of(zigzag(len(days)), days)}, sig)
        trade = result["trades"][0]
        self.assertEqual((trade["reason"], trade["exit_session"], result["bars_ended_exits"]),
                         (bt.MISSING_EXIT_RULE, "2019-07-05", 0))

    def test_a_closure_dated_after_the_planned_exit_does_not_keep_a_stale_position(self):
        # a coverage gap can date a closure months after the last bar (on the sample: RAD, 113 sessions)
        days = [d for d in DAYS if d <= "2019-07-03"]
        sig = [bt.Signal("s", "sm2:A", "A", decision_before("2019-07-01"), horizon=5, listed_to="2019-10-15")]
        result = self.run_bt({"sm2:A": bars_of(zigzag(len(days)), days)}, sig)
        trade, entry = result["trades"][0], result["fills"][0]
        self.assertEqual((trade["reason"], trade["exit_session"], trade["missing_exit"]),
                         (bt.BARS_ENDED_RULE, entry["planned_exit"], True))
        self.assertEqual((result["unresolved_exits"], result["bars_ended_exits"]), (1, 1))

    def test_the_gate_refuses_backtests_under_superseded_or_unstated_exit_rules(self):
        for exits in ("exit-rules-v1", "exit-rules-v2", None):
            with self.assertRaises(stage_gate.GateInputRefused) as caught:
                stage_gate.check_inputs(study(), {HID: backtest(exits=exits)})
            self.assertIn("superseded", str(caught.exception))
            self.assertIn(HID, str(caught.exception))
        self.assertEqual(stage_gate.check_inputs(study(), {HID: backtest()}), "strict")


class TestPreregDraft(unittest.TestCase):
    def test_the_draft_records_the_g1_decisions_without_a_hash(self):
        from src.research_store.prereg import PREREG_RELPATH, repo_root
        text = (repo_root() / PREREG_RELPATH).read_text(encoding="utf-8")
        self.assertIn("superseded by Q-M10A2-1", text)                                  # item 1
        self.assertIn("planned M10B rule", text)                                        # item 2
        self.assertIn("highest 60-session median dollar volume on T−1", text)
        self.assertIn("not implemented", text)
        self.assertGreaterEqual(text.count(SURVIVORSHIP_LABEL), 3)                     # item 3: §1, §4, §6
        self.assertIn("stage_gate.check_inputs", text)
        self.assertIn("no hash computed or recorded", text)
        self.assertNotIn("OWNER DECISION (open", text)
        self.assertIn("Exits (`exit-rules-v3`", text)                                   # G1-6, review F8
        self.assertIn("`backtest-bars-ended-v1`", text)
        self.assertNotIn("Exits (`exit-rules-v1`)", text)
        self.assertIn("`action-subject-v1`", text)                                       # review F3


if __name__ == "__main__":
    unittest.main()
