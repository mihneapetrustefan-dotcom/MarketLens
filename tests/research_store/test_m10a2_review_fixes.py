"""
M10A2 §8.5 independent review: the confirmed findings and their fixes (synthetic data only; no vendor call).

F1 `rule-b-chronological-v1`: a later cover never erases a rule (b) closure that was knowable earlier.
F2 `class-key-v3`: one class keeps one key whatever the wording of its covers.
F3 `action-subject-v1`: an action applies to its subject only, inside the symbol's window.
F4 development-only reads; F5 inverted seal ranges; F7 the scope default; F8 `exit-rules-v3`; F9 the gate checks
its inputs itself; superseded master builds are refused.
"""

import json
import unittest
from datetime import date

from src.research_store import backtest_v2 as bt, returns_v2, security_master_v3 as sm3, stage_gate
from src.research_store import universe_v3 as uv
from src.research_store.class_key import RULE_VERSION as CLASS_RULE, classify
from src.research_store.costs import CostParams
from src.research_store.holdout import SealedReadError, guard_range
from src.research_store.prereg import SAMPLE_LABEL
from src.research_store.reader_v3 import DEV_EVIDENCE_LAST, ResearchStoreReaderV3
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir
from tests.research_store._v3_helpers import master_v3_row
from tests.research_store.test_m10a2_listing_evidence import CIK, build, coverage, item, listing
from tests.research_store.test_m10a_review_fixes import CTX, DAYS, Store, action, bars_of, decision_before, zigzag

FETCHED = "2026-12-16T12:00:00Z"


class TestRuleBChronological(unittest.TestCase):
    """F1: rule (b) is decided with the covers known when its window ends."""

    def test_a_late_relisting_cover_opens_a_new_segment_instead_of_erasing_the_closure(self):
        covers = [listing("a1", "2020-02-01", {"common": ("XYZ", "NYSE")}),
                  listing("a2", "2020-09-15", {"common": ("XYZ", "NYSE")})]     # 228 days after the 8-K
        signals = [item("k1", "2020-03-01", "3.01")]
        segs = build(covers, items=signals)
        self.assertEqual([(s.segment_no, s.status, s.listed_from, s.open_basis) for s in segs],
                         [(1, "closed", None, sm3.OPEN_BASIS), (2, "open", "2020-09-15", sm3.RELIST_BASIS)])
        first = segs[0]
        self.assertEqual((first.close_rule, first.listed_to, first.close_dating),
                         (sm3.CLOSE_ITEM, "2020-03-01", sm3.DATING_ITEM))
        self.assertEqual(first.close_known, "2020-06-30T03:59:59Z")       # New York end of 2020-06-29 (8-K + 120 days)
        # the same answer as a build from the evidence known on 2020-07-15 (no look-ahead)
        known = build(covers[:1], items=signals, cutoff="2020-07-15T00:00:00Z", sealed=False)
        self.assertEqual((known[0].status, known[0].listed_to), ("closed", "2020-03-01"))

    def test_a_cover_inside_the_window_keeps_the_segment_open(self):
        covers = [listing("a1", "2020-02-01", {"common": ("XYZ", "NYSE")}),
                  listing("a2", "2020-05-01", {"common": ("XYZ", "NYSE")})]
        segs = build(covers, items=[item("k1", "2020-03-01", "2.01")])
        self.assertEqual([(s.segment_no, s.status) for s in segs], [(1, "open")])

    def test_a_signal_is_decided_once(self):
        covers = [listing("a1", "2020-02-01", {"common": ("XYZ", "NYSE")}),
                  listing("a2", "2020-09-15", {}, state="no-12b", complete=False),
                  listing("a3", "2021-01-15", {"common": ("XYZ", "NYSE")})]
        periodic = [{"cik": CIK, "accession": "q1", "form": "10-Q", "filed_date": "2020-05-01"}]
        segs = build(covers, items=[item("k1", "2020-03-01", "3.01")], cov=coverage(periodic))
        self.assertEqual(segs[0].status, "open")                            # the window has a gap
        self.assertEqual(segs[0].notes.get("coverage_gap:periodic-cover-not-fetched"), 1)
        self.assertEqual(len(segs[0].signals), 1)

    def test_the_rule_id(self):
        self.assertEqual((sm3.CLOSURE_RULE, sm3.RULES["closure"], sm3.RULES["class"]),
                         ("rule-b-chronological-v1", "rule-b-chronological-v1", "class-key-v3"))


class TestClassKeyV3(unittest.TestCase):
    """F2 and Q-M10A2-6: the wording of a cover never splits one class."""

    def test_one_key_per_class_whatever_the_wording(self):
        groups = {
            "class-a-common": ("Class A Common Stock", "Common Stock, Class A", "Class A Common Stock, $.01 par",
                               "Class A common stock, par value $0.0001 per share", "Class A Shares",
                               "Shares of Class A Common Stock", "Common Stock - Class A"),
            "common": ("Common Stock", "Shares of Common Stock", "Common Shares of Beneficial Interest",
                       "Shares of Beneficial Interest", "Common Stock - NYSE", "Common Stock $.01 par",
                       "Common Stock, par $.01", "Common Stock of 50 cents par value",
                       "Common Stock - The Nasdaq Stock Market LLC"),
            "series-a-liberty-siriusxm-common": ("Series A Liberty SiriusXM Common Stock",
                                                 "Liberty SiriusXM Series A Common Stock"),
        }
        for key, titles in groups.items():
            for title in titles:
                with self.subTest(title=title):
                    self.assertEqual(classify(title)[:2], ("common", key))
        self.assertEqual(CLASS_RULE, "class-key-v3")

    def test_distinct_classes_and_kinds_stay_distinct(self):
        self.assertNotEqual(classify("Class A Common Stock")[1], classify("Class B Common Stock")[1])
        self.assertEqual(classify("Class A - Common Stock")[:2], ("common", "class-a-common"))
        for title, kind in (("Depositary Shares, each representing 1/1000th of a share of Series A Preferred",
                             "preferred_or_depositary"), ("Warrants to purchase Class A Common Stock",
                                                          "warrant_or_right"),
                            ("5.375% Senior Notes due 2029", "notes_or_debt"), ("SPDR Gold Shares", "other"),
                            ("Common Units representing limited partner interests", "unit")):
            self.assertEqual(classify(title)[0], kind, title)

    def test_a_wording_switch_keeps_one_segment(self):
        def key(title):
            return classify(title)[1]
        covers = [listing("a1", "2020-02-01", {key("Class A Common Stock"): ("XYZ", "NASDAQ")}),
                  listing("a2", "2020-05-01", {key("Common Stock, Class A"): ("XYZ", "NASDAQ")}),
                  listing("a3", "2020-08-01", {key("Shares of Class A Common Stock"): ("XYZ", "NASDAQ")})]
        segs = build(covers)
        self.assertEqual([(s.class_key, s.segment_no, s.status, s.listings) for s in segs],
                         [("class-a-common", 1, "open", 3)])


class TestActionsMatchTheirSubject(unittest.TestCase):
    """F3: on the live sample a WMT long was taken out at the cash price of a merger in which WMT was the acquirer."""

    def test_subject_actions(self):
        bars = [{"symbol": "ACQ", "session_date": "2020-03-02", "window_from": "2020-01-02", "window_to": "2020-06-30"}]
        target_merger = {"action_type": "cash_merger", "symbol": "TGT", "other_symbol": "ACQ",
                         "effective_date": "2020-03-03", "details": {"rate": 10.0}}
        own_split = {"action_type": "forward_split", "symbol": "ACQ", "effective_date": "2020-04-01", "details": {}}
        reused = {"action_type": "forward_split", "symbol": "ACQ", "effective_date": "2021-04-01", "details": {}}
        paid_after = {"action_type": "cash_merger", "symbol": "ACQ", "effective_date": "2020-07-08", "details": {}}
        kept = returns_v2.subject_actions([target_merger, own_split, reused, paid_after], bars, ["ACQ"])
        self.assertEqual(kept, [own_split, paid_after])
        self.assertEqual(returns_v2.ACTION_RULE, "action-subject-v1")

    def test_an_acquirer_is_not_taken_out_by_its_targets_cash_merger(self):
        sig = [bt.Signal("s", "sm3:ACQ", "ACQ", decision_before("2019-07-01"), horizon=10)]
        merger = dict(action("cash_merger", "TGT", "2019-07-08", rate=5.0), other_symbol="ACQ")
        store = Store({"sm3:ACQ": bars_of(zigzag(len(DAYS)))}, [merger])
        try:
            data = bt.BarData(store.prices(), ["sm3:ACQ"], DAYS[0], "2019-07-31", symbols={"sm3:ACQ": ["ACQ"]})
            self.assertEqual(data.effects("sm3:ACQ"), {})
            result = bt.Backtest(data, params=CostParams(), ctx=CTX).run(sig, start="2019-06-03", end="2019-07-31")
        finally:
            store.close()
        trade = result["trades"][0]
        self.assertEqual(trade["reason"], "horizon")
        self.assertFalse(any(f["price_basis"] == "consideration" for f in result["fills"]))


class TestDevelopmentOnlyReads(unittest.TestCase):
    """F4: without an unseal, a view past development returns development evidence and master rows only."""

    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("r.db")
        with ResearchStoreWriter(self.path) as w:
            for accession, accepted in (("dev", "2025-11-20T15:00:00Z"), ("hold", "2025-12-05T15:00:00Z")):
                w.add_filing_8k(accession=accession, cik="1", form="8-K", filed_date=accepted[:10],
                                acceptance_datetime=accepted, fetched_at=FETCHED)
                w.add_filing_items(accession=accession, items=[("2.01", "x")], map_version="t",
                                   acceptance_datetime=accepted, fetched_at=FETCHED)
                w.add_filing_index_row(cik="1", accession=accession, form="8-K", filed_date=accepted[:10],
                                       knowable_at=accepted, knowable_basis="test", fetched_at=FETCHED)
            for build_id, known in (("sm3-strict-dev", "2025-11-30T21:00:00Z"),
                                    ("sm3-strict-hold", "2025-12-10T21:00:00Z")):
                w.add_security_master_v3_row(master_v3_row(security_id=f"sm3:{build_id}", cik="1",
                                                           open_known_asof=known),
                                             build_id=build_id, family="strict", build_cutoff=known,
                                             evidence_cutoff=known, fetched_at=FETCHED)
                w.add_security_master_v3_row(master_v3_row(security_id=f"sm3:{build_id}", cik="1",
                                                           open_known_asof=known),
                                             build_id=build_id, family="static-reference", build_cutoff=known,
                                             evidence_cutoff=known, fetched_at=FETCHED)
            w.commit()
        self.reader = ResearchStoreReaderV3(self.path)

    def tearDown(self):
        self.reader.close()
        self.tmp.cleanup()

    def test_evidence_and_master_reads_stop_at_development(self):
        view = self.reader.as_of_v3("2026-12-16T00:00:00Z")
        self.assertEqual([r["accession"] for r in view.item_filings(["2.01"])], ["dev"])
        self.assertEqual([r["accession"] for r in view.filing_index()], ["dev"])
        self.assertEqual(view.security_master_v3()[0]["security_id"], "sm3:sm3-strict-dev")
        self.assertEqual(view.security_master_v3("sm3-strict-hold"), [])
        self.assertEqual([r["accession"] for r in self.reader.as_of_v3(DEV_EVIDENCE_LAST).item_filings(["2.01"])],
                         ["dev"])

    def test_static_reads_refuse_a_build_past_development(self):
        self.assertEqual(len(self.reader.static_security_master_v3("sm3-strict-dev")), 1)
        with self.assertRaises(SealedReadError):
            self.reader.static_security_master_v3("sm3-strict-hold")
        with self.assertRaises(SealedReadError):
            self.reader.static_listing_attributes_v3("sm3-strict-hold")


class TestSealRanges(unittest.TestCase):
    def test_an_inverted_range_is_refused(self):
        """F5: the start of `2026-11-30T23:00:00-10:00`..`2026-11-30` is 2026-12-01 in New York."""
        for start, end in (("2026-11-30T23:00:00-10:00", "2026-11-30"), ("2020-03-02", "2020-03-01")):
            with self.assertRaises(SealedReadError):
                guard_range(start, end, unsealed=True)
        guard_range("2020-03-01", "2020-03-01", unsealed=False)


class TestExitRulesV3(unittest.TestCase):
    """F8: the end of the run no longer hides a position whose bars ended; shorts carry an adverse sensitivity."""

    def run_bt(self, bars, signals, *, end, long_short=False):
        store = Store({"sm3:A": bars})
        try:
            data = bt.BarData(store.prices(), ["sm3:A"], DAYS[0], end, symbols={"sm3:A": ["A"]})
            return bt.Backtest(data, params=CostParams(), ctx=CTX, long_short=long_short).run(
                signals, start="2019-06-03", end=end)
        finally:
            store.close()

    def test_bars_ending_before_the_run_end_with_a_later_planned_exit(self):
        days = [d for d in DAYS if d <= "2019-07-03"]
        sig = [bt.Signal("s", "sm3:A", "A", decision_before("2019-07-01"), horizon=10)]
        result = self.run_bt(bars_of(zigzag(len(days)), days), sig, end="2019-07-09")    # planned exit later
        trade = result["trades"][0]
        self.assertEqual((trade["reason"], trade["exit_session"], trade["missing_exit"]),
                         (bt.BARS_ENDED_RULE, "2019-07-09", True))
        self.assertEqual((result["unresolved_exits"], result["bars_ended_exits"]), (1, 1))

    def test_a_position_with_a_bar_on_the_last_session_stays_end_of_window(self):
        sig = [bt.Signal("s", "sm3:A", "A", decision_before("2019-07-01"), horizon=10)]
        result = self.run_bt(bars_of(zigzag(len(DAYS))), sig, end="2019-07-09")
        self.assertEqual((result["trades"][0]["reason"], result["bars_ended_exits"]), ("end-of-window", 0))

    def test_a_short_missing_exit_is_in_the_adverse_sensitivity(self):
        days = [d for d in DAYS if d <= "2019-07-03"]
        sig = [bt.Signal("s", "sm3:A", "A", decision_before("2019-07-01"), horizon=5, direction=-1)]
        result = self.run_bt(bars_of(zigzag(len(days)), days), sig, end="2019-07-31", long_short=True)
        trade = result["trades"][0]
        self.assertEqual((trade["direction"], trade["missing_exit"]), (-1, True))
        m = bt.metrics(result, initial=10_000.0)
        self.assertAlmostEqual(m["net_return_missing_exits_worthless"], m["net_return"])        # longs only
        self.assertAlmostEqual(m["net_return"] - m["net_return_missing_exits_adverse"], trade["exit_value"] / 10_000)


class TestGateChecksItsInputs(unittest.TestCase):
    """F9 and F3: `evaluate` itself refuses unchecked or superseded inputs."""

    def study(self, **extra):
        out = {"label": SAMPLE_LABEL, "summaries": [], "mode": "strict", "actions": returns_v2.ACTION_RULE,
               "period": {"first": "2019-07-01", "last": "2025-11-30"}}
        out.update(extra)
        return out

    def test_evaluate_refuses_what_check_inputs_refuses(self):
        for bad in (self.study(mode="static-reference"), self.study(period=None), self.study(actions=None),
                    {"summaries": []}):
            with self.assertRaises(stage_gate.GateInputRefused):
                stage_gate.evaluate(bad, {}, label=SAMPLE_LABEL)
        backtest = {"mode": "strict", "spec": {"start": "2019-07-01", "exits": bt.EXIT_RULES}}
        with self.assertRaises(stage_gate.GateInputRefused) as caught:
            stage_gate.evaluate(self.study(), {"direction:mna:h5:B": backtest}, label=SAMPLE_LABEL)
        self.assertIn("action rule", str(caught.exception))
        self.assertTrue(stage_gate.evaluate(self.study(), {}, label=SAMPLE_LABEL)["kill_rule_applies"])


class TestSupersededBuilds(unittest.TestCase):
    """F1/F2 version discipline: a master build made under older rules is refused downstream."""

    def test_old_rules_are_refused(self):
        tmp = TempDir()
        try:
            path = tmp.join("r.db")
            old = dict(sm3.RULES, **{"class": "class-key-v2"})
            old.pop("closure")
            with ResearchStoreWriter(path) as w:
                for build_id, rules in (("sm3-strict-old", old), ("sm3-strict-new", sm3.RULES)):
                    row = master_v3_row(security_id=f"sm3:{build_id}", cik="1")
                    row["evidence"] = {"rules": rules}
                    w.add_security_master_v3_row(row, build_id=build_id, family="strict", build_cutoff=FETCHED,
                                                 evidence_cutoff=DEV_EVIDENCE_LAST, fetched_at=FETCHED)
                w.commit()
            with ResearchStoreReaderV3(path) as reader:
                self.assertEqual(sm3.require_current_build(reader, "sm3-strict-new"), "sm3-strict-new")
                with self.assertRaises(sm3.SupersededBuild) as caught:
                    sm3.require_current_build(reader, "sm3-strict-old")
                self.assertIn("class class-key-v2 -> class-key-v3", str(caught.exception))
                self.assertIn("closure none -> rule-b-chronological-v1", str(caught.exception))
                with self.assertRaises(uv.UniverseV3Refused):
                    uv.UniverseBuilderV3(reader, build_id="sm3-strict-old", family="strict")
                from src.research_store.engine_runner import require_v3_build
                from src.research_store.prereg import RefusedRun
                with self.assertRaises(RefusedRun):
                    require_v3_build("sm3-strict-old", reader)
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
