"""
M10A gate G1 addendum: `subtype-scope-v2`. A subtype document is fetched only for an original 8-K
whose CIK is a universe-v2 member (allowed link confidence) on the event's DECISION session, read
exactly as the engines attach events; holdout filings wait for the unseal; a development decision
session the universe was not built for is refused (fail closed). Also: universe-v2 rows of a second
master build are kept under that build (the build id is part of the fact hash).
"""

import unittest
from datetime import date

from src.research_store import backfill_v2
from src.research_store.events_m10 import attach_securities, build_events, decision_session
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir

CAL = ResearchCalendar()
FETCHED = "2026-12-08T12:00:00Z"
BUILD = "sm2-strict-test"
C1, C2, C3, C4 = "0001000001", "0001000002", "0001000003", "0001000004"
RULE = "universe-v2"
#: sessions the universe was built for, and the member CIKs (with the link confidence) on each
UNIVERSE = {
    "2021-03-10": {C1: "sec-tagged", C3: "sec-tagged", C4: "sec-tagged"},
    "2021-03-11": {},                       # C1 is NOT a member on the filed date of F2 ...
    "2021-03-12": {C1: "sec-tagged"},       # ... but is on its decision session (post-close filing)
    "2021-03-15": {},
    "2021-03-17": {C1: "name-match"},       # never an allowed confidence (defensive check)
}
#: (accession, ciks, form, acceptance UTC, items)
FILINGS = [
    ("0001000001-21-000001", [C1], "8-K", "2021-03-10T15:00:00Z", ["5.02", "9.01"]),   # intraday: kept
    ("0001000001-21-000002", [C1], "8-K", "2021-03-11T22:30:00Z", ["1.01", "2.01"]),   # post-close: kept (2)
    ("0001000001-21-000003", [C1], "8-K", "2021-03-15T15:00:00Z", ["5.02"]),           # not a member
    ("0001000002-21-000004", [C2], "8-K", "2021-03-10T15:00:00Z", ["5.02"]),           # never a member
    ("0001000001-21-000005", [C1], "8-K/A", "2021-03-16T15:00:00Z", ["5.02"]),         # amendment
    ("0001000003-21-000006", [C3, C4], "8-K", "2021-03-10T16:00:00Z", ["1.01"]),       # two member securities
    ("0001000001-21-000007", [C1], "8-K", "2021-03-17T15:00:00Z", ["5.02"]),           # name-match link
    ("0001000001-26-000008", [C1], "8-K", "2026-02-10T15:00:00Z", ["5.02"]),           # holdout
]


def _utc(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def write_universe(writer, build=BUILD, sessions=UNIVERSE):
    for day, members in sessions.items():
        cutoff = _utc(CAL.close_utc(CAL.previous_session(date.fromisoformat(day))))
        for cik, confidence in members.items():
            writer.add_universe_v2_member(as_of_date=day, security_id=f"sm2:{cik}:primary", rule_version=RULE,
                                          mode="strict", build_id=build, inputs={"confidence": confidence},
                                          knowable_at=cutoff, fetched_at=FETCHED, cik=cik, symbol="X" + cik[-1])
        writer.add_universe_v2_count(as_of_date=day, rule_version=RULE, mode="strict", build_id=build,
                                     reason="member", count=len(members), knowable_at=cutoff, fetched_at=FETCHED)


def write_filings(writer, filings=FILINGS):
    for accession, ciks, form, accepted, items in filings:
        for cik in ciks:
            writer.add_filing_8k(accession=accession, cik=cik, form=form, filed_date=accepted[:10],
                                 acceptance_datetime=accepted, fetched_at=FETCHED, period_of_report=accepted[:10])
        writer.add_filing_items(accession=accession, items=[(code, "x") for code in items], map_version="t",
                                acceptance_datetime=accepted, fetched_at=FETCHED)


class TestSubtypeScopeV2(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.store = self.tmp.join("research_sample_m10a.db")
        with ResearchStoreWriter(self.store) as writer:
            write_universe(writer)
            write_filings(writer)
            writer.commit()

    def scope(self, **kw):
        with ResearchStoreReaderV2(self.store) as reader:
            return backfill_v2.subtype_scope(reader, mode="strict", build_id=BUILD, start=kw.get("start", "2021-01-01"),
                                             end=kw.get("end", "2026-11-30"), cik_filter=kw.get("cik_filter"))

    def test_only_members_on_the_decision_session_are_fetched(self):
        targets, counts = self.scope()
        self.assertEqual([(t["accession"][-6:], t["item_code"], t["decision_session"]) for t in targets],
                         [("000001", "5.02", "2021-03-10"), ("000002", "1.01", "2021-03-12"),
                          ("000002", "2.01", "2021-03-12")])
        self.assertEqual({t["cik"] for t in targets}, {C1})
        self.assertEqual(counts["scope"], backfill_v2.SUBTYPE_SCOPE)
        self.assertEqual((counts["filings_in_range"], counts["filings_kept"], counts["targets"]), (7, 2, 3))
        self.assertEqual(counts["excluded_no-universe-member"], 3)          # F3, F4, F7 (name-match)
        self.assertEqual(counts["excluded_co-registrant-ambiguous"], 1)     # F6
        self.assertEqual(counts["excluded_holdout-after-unseal"], 1)        # F8
        self.assertEqual(counts["amendments_not_fetched"], 1)               # F5
        self.assertEqual(counts["v1_targets"], 0)                            # no master build in this store

    def test_the_scope_is_the_set_the_engines_attach(self):
        targets, _ = self.scope(end="2025-11-30")
        with ResearchStoreReaderV2(self.store) as reader:
            view = reader.as_of_v2("2026-12-08T12:00:00Z")
            events = build_events(view.item_filings(("5.02", "1.01", "2.01", "9.01")), CAL)["events"]
            members = {day: {m["cik"]: m for m in view.universe_v2(day, RULE, "strict", BUILD)
                             if m["inputs"].get("confidence") in backfill_v2.ALLOWED_LINKS} for day in UNIVERSE}
        events = [e for e in events if e.first_session <= "2025-11-30"]
        attach_securities(events, members)
        attached = {e.accession for e in events if e.excluded is None}
        self.assertEqual({t["accession"] for t in targets}, attached)

    def test_the_decision_session_not_the_filed_date(self):
        self.assertEqual(decision_session("2021-03-11T22:30:00Z", CAL)[2], "2021-03-12")    # 17:30 ET -> next session
        self.assertEqual(decision_session("2021-03-10T15:00:00Z", CAL)[1:], ("intraday", "2021-03-10"))

    def test_a_session_without_a_built_universe_is_refused(self):
        with ResearchStoreWriter(self.store) as writer:
            write_filings(writer, [("0001000001-21-000009", [C1], "8-K", "2021-03-18T15:00:00Z", ["5.02"])])
            writer.commit()
        with self.assertRaises(backfill_v2.BackfillRefused) as caught:
            self.scope()
        self.assertIn("universe-v2-build", str(caught.exception))
        targets, _ = self.scope(end="2021-03-17")                        # a range the universe covers
        self.assertEqual(len(targets), 3)

    def test_a_universe_of_another_build_does_not_count(self):
        with ResearchStoreReaderV2(self.store) as reader:
            with self.assertRaises(backfill_v2.BackfillRefused):
                backfill_v2.subtype_scope(reader, mode="strict", build_id="sm2-strict-other", start="2021-01-01",
                                          end="2021-03-17")

    def test_the_sample_filter_and_the_limit(self):
        targets, counts = self.scope(cik_filter={C2})
        self.assertEqual((targets, counts["filings_in_range"]), ([], 1))
        with ResearchStoreReaderV2(self.store) as reader:
            limited = backfill_v2.subtype_targets(reader, mode="strict", build_id=BUILD, start="2021-01-01",
                                                  end="2026-11-30", limit=1)
        self.assertEqual(len(limited), 1)

    def test_the_8k_step_is_still_required(self):
        empty = self.tmp.join("empty", "research_sample_m10a.db")
        with ResearchStoreWriter(empty) as writer:
            write_universe(writer)
            writer.commit()
        with ResearchStoreReaderV2(empty) as reader:
            with self.assertRaises(backfill_v2.BackfillRefused) as caught:
                backfill_v2.subtype_scope(reader, mode="strict", build_id=BUILD, start="2021-01-01", end="2021-12-31")
        self.assertIn("--source sec", str(caught.exception))


class TestUniverseRowsPerBuild(unittest.TestCase):
    def test_a_second_build_keeps_its_own_rows(self):
        tmp = TempDir()
        self.addCleanup(tmp.cleanup)
        store = tmp.join("research_sample_m10a.db")
        with ResearchStoreWriter(store) as writer:
            write_universe(writer, build="b1")
            write_universe(writer, build="b2")       # identical membership under a later master build
            writer.commit()
        with ResearchStoreReaderV2(store) as reader:
            view = reader.as_of_v2("2026-12-08T12:00:00Z")
            for build in ("b1", "b2"):
                self.assertEqual([m["cik"] for m in view.universe_v2("2021-03-10", RULE, "strict", build)],
                                 [C1, C3, C4])
                self.assertEqual(view.universe_v2_counts("2021-03-10", RULE, "strict", build), {"member": 3})


class TestPlan(unittest.TestCase):
    def test_the_new_estimate_is_reported_next_to_the_old_one(self):
        strict = backfill_v2.subtype_estimate("strict")
        static = backfill_v2.subtype_estimate("static-reference")
        self.assertEqual(strict["was"], 165_000)
        self.assertLess(strict["low"], strict["requests"])
        self.assertLess(strict["requests"], strict["high"])
        self.assertLess(strict["high"], static["requests"])
        self.assertLess(static["high"], 165_000)
        plan = backfill_v2.plan_v2("2016-01-01", "2026-11-30")
        entry = plan["sec-subtype-docs"]
        self.assertEqual((entry["requests"], entry["was"]), (strict["requests"], 165_000))
        self.assertIn(backfill_v2.SUBTYPE_SCOPE, entry["basis"])
        order = list(plan)
        self.assertLess(order.index("universe-v2-build"), order.index("sec-subtype-docs"))
        self.assertLess(backfill_v2.SOURCES_V2.index("universe-v2-build"),
                        backfill_v2.SOURCES_V2.index("sec-subtype-docs"))


if __name__ == "__main__":
    unittest.main()
