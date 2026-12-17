"""
M10A A5/A6: `exchange-calendar-v1`, `decision-time-v1`, `entry-variants-v1` (worked examples:
pre-market, intraday, after-close, weekend/holiday, early close, DST), `event-types-m10-v1`,
`event-overlap-v1`, `subtype-rules-v1`, and `event-study-v2` (injected abnormal return, market
model, naive baseline, the seal with planted holdout rows, the variant registry).
Synthetic data only.
"""

import unittest
from datetime import date

from src.research_store import event_clock as ec
from src.research_store import event_study_v2 as es
from src.research_store import events_m10 as em
from src.research_store import subtypes
from src.research_store.costs import order_cost
from src.research_store.prereg import RefusedRun, RunContext, SAMPLE_LABEL, check_run
from src.research_store.reader_v3 import ResearchStoreReaderV3
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir
from tests.research_store._v3_helpers import write_bars_v3

CAL = ResearchCalendar()
FETCHED = "2026-12-08T12:00:00Z"
SID = "sm2:0000000001:primary"

#: Versioned closure / early-close table (`exchange-calendar-v1`), checked against the rules.
KNOWN_DAYS = {"2016-03-25": "closed", "2016-11-25": "early", "2018-12-05": "closed", "2019-07-03": "early",
              "2020-11-27": "early", "2021-04-02": "closed", "2022-06-20": "closed", "2023-06-19": "closed",
              "2024-07-03": "early", "2024-12-24": "early", "2025-01-09": "closed", "2025-11-28": "early",
              "2026-04-03": "closed"}


class TestCalendarAndClock(unittest.TestCase):
    def test_versioned_closures(self):
        for day, kind in KNOWN_DAYS.items():
            opens, closes = CAL.session_window(date.fromisoformat(day))
            if kind == "closed":
                self.assertIsNone(opens, day)
            else:
                self.assertEqual(closes.hour, 18 if closes.month in (11, 12) else 17, day)  # 13:00 ET
        table = ec.calendar_table(range(2016, 2027))
        self.assertTrue(table["2018-12-05"].startswith("closed"))
        self.assertEqual(table["2019-07-03"], "early-close")

    def test_decision_time_is_acceptance_plus_two_minutes(self):
        self.assertEqual(ec.decision_time("2020-03-02T14:58:30Z"), "2020-03-02T15:00:30Z")

    def test_pre_market_example(self):   # 07:00 ET accepted (EST) -> same-day entries
        d = ec.decision_time("2020-03-02T12:00:00Z")
        self.assertEqual(ec.entry_plan(d, "A").entry_time_utc, "2020-03-02T14:35:00Z")
        self.assertEqual(ec.entry_plan(d, "B").entry_time_utc, "2020-03-02T14:30:00Z")
        self.assertEqual(ec.entry_plan(d, "C").entry_time_utc, "2020-03-02T15:00:00Z")
        self.assertEqual(ec.entry_plan(d, "B").timing, "pre-open")

    def test_intraday_example(self):     # 10:00 ET accepted -> decision 10:02
        d = ec.decision_time("2020-03-02T15:00:00Z")
        self.assertEqual(ec.entry_plan(d, "A").entry_time_utc, "2020-03-02T15:07:00Z")
        self.assertEqual(ec.entry_plan(d, "B").entry_session, "2020-03-03")
        self.assertEqual(ec.entry_plan(d, "C").entry_time_utc, "2020-03-03T15:00:00Z")

    def test_after_close_example_in_summer_time(self):   # 16:30 EDT
        d = ec.decision_time("2020-07-01T20:30:00Z")
        self.assertEqual(ec.entry_plan(d, "A").entry_time_utc, "2020-07-02T13:35:00Z")
        self.assertEqual(ec.entry_plan(d, "B").entry_session, "2020-07-02")
        self.assertEqual(ec.entry_plan(d, "C").entry_time_utc, "2020-07-02T14:00:00Z")

    def test_late_intraday_rolls_to_next_session(self):   # decision 15:58 ET: A would be 16:03
        d = ec.decision_time("2020-03-02T20:56:00Z")
        self.assertEqual(ec.entry_plan(d, "A").entry_time_utc, "2020-03-03T14:35:00Z")

    def test_weekend_and_holiday_example(self):   # Good Friday 2021-04-02 -> Monday 04-05
        d = ec.decision_time("2021-04-02T15:00:00Z")
        for variant, expected in (("A", "2021-04-05T13:35:00Z"), ("B", "2021-04-05T13:30:00Z"),
                                  ("C", "2021-04-05T14:00:00Z")):
            self.assertEqual(ec.entry_plan(d, variant).entry_time_utc, expected)
        self.assertEqual(ec.entry_plan(d, "B").timing, "non-session-day")

    def test_early_close_example(self):   # 2019-07-03 closes 13:00 ET; decision 12:58 -> A after close
        d = ec.decision_time("2019-07-03T16:56:00Z")
        self.assertEqual(ec.entry_plan(d, "A").entry_time_utc, "2019-07-05T13:35:00Z")
        self.assertEqual(ec.entry_plan(d, "B").entry_session, "2019-07-05")

    def test_dst_switch_week(self):   # 2020-03-09 is the first EDT Monday: the open is 13:30Z
        d = ec.decision_time("2020-03-06T22:00:00Z")
        self.assertEqual(ec.entry_plan(d, "B").entry_time_utc, "2020-03-09T13:30:00Z")

    def test_horizon_sessions_skip_holidays(self):
        self.assertEqual(ec.horizon_sessions("2021-04-01", 3), ["2021-04-01", "2021-04-05", "2021-04-06"])


def item(accession, cik, code, acceptance, form="8-K", amends=None):
    return {"accession": accession, "cik": cik, "form": form, "filed_date": acceptance[:10],
            "acceptance_datetime": acceptance, "amends_accession": amends, "amendment_link": None,
            "knowable_at": acceptance, "item_code": code}


class TestEventTypes(unittest.TestCase):
    def test_one_event_per_filing_and_type_and_amendments(self):
        rows = [item("a1", "1", "1.01", "2020-03-02T15:00:00Z"), item("a1", "1", "2.01", "2020-03-02T15:00:00Z"),
                item("a1", "1", "9.01", "2020-03-02T15:00:00Z"),
                item("a2", "1", "2.02", "2020-03-03T21:00:00Z"),
                item("a3", "1", "1.01", "2020-03-05T15:00:00Z", form="8-K/A", amends="a1"),
                item("a4", "1", "5.02", "2020-03-06T15:00:00Z", form="8-K/A", amends=None)]
        out = em.build_events(rows)
        events = {(e.accession, e.event_type): e for e in out["events"]}
        self.assertEqual(sorted(events), [("a1", "mna"), ("a2", "earnings")])
        self.assertEqual(events[("a1", "mna")].items, ["1.01", "2.01"])
        self.assertEqual(events[("a1", "mna")].amendments, ["a3"])
        self.assertEqual(out["counts"]["amendment-unlinked"], 1)
        self.assertEqual(events[("a1", "mna")].flags, [])                     # 9.01 exhibits never flag
        more = em.build_events(rows + [item("a2", "1", "7.01", "2020-03-03T21:00:00Z")])["events"]
        flagged = {(e.accession, e.event_type): e.flags for e in more}
        self.assertEqual(flagged[("a2", "earnings")], ["confound:other-material-items:7.01"])
        self.assertEqual(events[("a2", "earnings")].first_session, "2020-03-04")

    def test_attach_and_overlap(self):
        rows = [item("b1", "1", "5.02", "2020-03-02T15:00:00Z"), item("b2", "1", "2.02", "2020-03-03T15:00:00Z"),
                item("b3", "1", "4.02", "2020-03-12T15:00:00Z"), item("b4", "1", "1.01", "2020-03-16T15:00:00Z"),
                item("b5", "2", "2.02", "2020-03-02T15:00:00Z"), item("b5", "3", "2.02", "2020-03-02T15:00:00Z")]
        events = em.build_events(rows)["events"]
        members = {}
        for e in events:
            members.setdefault(e.first_session, {}).update({"1": {"security_id": "S1", "symbol": "AAA"},
                                                           "2": {"security_id": "S2", "symbol": "BBB"},
                                                           "3": {"security_id": "S3", "symbol": "CCC"}})
        em.attach_securities(events, members)
        by_acc = {e.accession: e for e in events}
        self.assertEqual(by_acc["b5"].excluded, "co-registrant-ambiguous")
        counts = em.apply_overlap(events, entry_session_of=lambda e: ec.entry_plan(e.decision_utc, "B").entry_session,
                                  horizon_sessions=5)
        self.assertTrue(by_acc["b2"].excluded.startswith("clustered-into:"))
        self.assertTrue(any(f.startswith("confound:contrary-event-v1") for f in by_acc["b3"].flags))
        self.assertTrue(by_acc["b4"].excluded.startswith("clustered-into:"))   # 2 sessions after b3
        self.assertEqual(counts["clustered"], 2)


class TestSubtypes(unittest.TestCase):
    def test_502_rules_and_no_text_kept(self):
        doc = ("<html><body><p>Item 5.02 Departure of Directors or Certain Officers</p>"
               "<p>On March 1, John Doe notified the Board that he will resign as Chief Executive Officer.</p>"
               "<p>Item 9.01 Exhibits</p></body></html>")
        result = subtypes.classify(doc, "5.02")
        self.assertEqual(result["subtype"], "ceo-departure")
        self.assertIn("502-ceo-departure", result["matched_rules"])
        self.assertNotIn("John", str(result["fields"]))
        self.assertEqual(len(result["document_sha256"]), 64)

    def test_merger_target_and_unclassified(self):
        doc = ("Item 1.01 Entry into a Material Definitive Agreement. Merger Sub will merge with and into the "
               "Company, and holders will receive $45.50 per share in cash. Item 9.01")
        result = subtypes.classify(doc, "1.01")
        self.assertEqual(result["subtype"], "merger-target")
        self.assertEqual(result["fields"]["cash_per_share"], 45.5)
        self.assertEqual(subtypes.classify("Item 2.01 something else", "2.01")["subtype"], "unclassified")
        self.assertEqual(subtypes.classify("Item 1.01 a supply agreement", "1.01")["subtype"], "other-agreement")


def bars(days, closes, opens=None, volume=1_000_000.0):
    opens = opens or closes
    return [{"session_date": d, "open": o, "high": max(o, c), "low": min(o, c), "close": c, "volume": volume}
            for d, o, c in zip(days, opens, closes)]


class TestEventStudy(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")
        days = [d.isoformat() for d in CAL.sessions(date(2018, 6, 1), date(2025, 12, 31))]
        self.days = days
        spy = [100.0 * (1.0005 ** i) for i in range(len(days))]
        stock = [50.0 * (1.0005 ** i) * (1.0 + (0.01 if i % 2 else -0.01)) for i in range(len(days))]
        i_event = days.index("2020-03-04")
        stock_open = list(stock)
        for j in range(i_event, len(days)):   # injected +4% jump at the 2020-03-04 open, kept afterwards
            stock[j] *= 1.04
            stock_open[j] = stock[j]
        stock_open[i_event] = stock[i_event - 1]   # the event-day open is the prior close
        with ResearchStoreWriter(self.path) as writer:
            write_bars_v3(writer, security_id=es.BENCHMARK_ID, symbol="SPY", asof_date="2025-12-31", feed="sip",
                          bars=bars(days, spy), fetched_at=FETCHED, vintage="2026-12-08")
            write_bars_v3(writer, security_id=SID, symbol="AAA", asof_date="2025-12-31", feed="sip",
                          bars=bars(days, stock, stock_open), fetched_at=FETCHED, vintage="2026-12-08")
            writer.commit()
        self.spy, self.stock, self.stock_open = spy, stock, stock_open

    def tearDown(self):
        self.tmp.cleanup()

    def _event(self, acceptance, accession="x1", etype="management"):
        rows = [item(accession, "1", {"management": "5.02", "earnings": "2.02"}[etype], acceptance)]
        event = em.build_events(rows)["events"][0]
        event.security_id, event.symbol = SID, "AAA"
        return event

    def test_injected_abnormal_return_and_registry(self):
        calls = []
        ctx = RunContext("sample", None, SAMPLE_LABEL)
        with ResearchStoreReaderV3(self.path) as reader:
            prices = es.Prices(reader, ctx, FETCHED)
            event = self._event("2020-03-03T22:00:00Z")    # after close -> B enters at the 03-04 open
            result = es.run([event], prices, ctx, lambda **kw: calls.append(kw) or True, variant="B")
        rows = {r["horizon"]: r for r in result["rows"]}
        i = self.days.index("2020-03-04")
        expected = (self.stock[i] / self.stock_open[i] - 1) - (self.spy[i] / self.spy[i] - 1)
        self.assertAlmostEqual(rows[1]["ar"], expected, places=10)
        self.assertIsNotNone(rows[1].get("ar_mm"))
        self.assertIsNotNone(rows[5]["naive_abs"])
        self.assertIsNotNone(rows[3]["vol_ratio"])
        self.assertEqual(result["label"], SAMPLE_LABEL)
        self.assertEqual(len(calls), 8)                    # 4 horizons x 2 families, registered first
        self.assertEqual({c["family"] for c in calls}, {"sample"})

    def test_net_of_cost_return_per_event(self):
        ctx = RunContext("sample", None, SAMPLE_LABEL)
        with ResearchStoreReaderV3(self.path) as reader:
            result = es.run([self._event("2020-03-03T22:00:00Z")], es.Prices(reader, ctx, FETCHED), ctx,
                            lambda **kw: True, variant="B")
        row = {r["horizon"]: r for r in result["rows"]}[1]
        i = self.days.index("2020-03-04")
        entry, exit_ = self.stock_open[i], self.stock_open[i] * (1 + row["r_stock"])
        shares = int(es.REFERENCE_POSITION // entry)
        by_hand = (order_cost(shares=shares, price=entry, side="buy", month_volume_before=0).total
                   + order_cost(shares=shares, price=exit_, side="sell", month_volume_before=0).total) / (shares * entry)
        self.assertAlmostEqual(row["cost_long"], by_hand, places=12)
        self.assertGreater(row["cost_long_2x"], row["cost_long"])
        summary = next(s for s in result["summaries"] if s["hypothesis_id"] == "direction:management:h1:B")["result"]
        self.assertEqual(summary["direction"], 1)
        self.assertAlmostEqual(summary["net"]["mean"], row["ar"] - row["cost_long"], places=12)
        self.assertLess(summary["net_2x_slippage"]["mean"], summary["net"]["mean"])
        self.assertEqual(es.net_returns([{**row, "ar": -0.05}], -1)[0], 0.05 - row["cost_short"])

    def test_summaries_refuse_without_registry(self):
        ctx = RunContext("sample", None, SAMPLE_LABEL)
        with ResearchStoreReaderV3(self.path) as reader:
            with self.assertRaises(RefusedRun):
                es.run([self._event("2020-03-03T22:00:00Z")], es.Prices(reader, ctx, FETCHED), ctx, None)

    def test_planted_holdout_rows_are_never_read(self):
        ctx = RunContext("sample", None, SAMPLE_LABEL)
        with ResearchStoreReaderV3(self.path) as reader:
            prices = es.Prices(reader, ctx, FETCHED)
            crossing = self._event("2025-11-24T22:00:00Z", "h1")   # entry 11-25; h=5 exit in December
            inside = self._event("2025-12-03T15:00:00Z", "h2")
            rows = es.run([crossing, inside], prices, ctx, lambda **kw: True, variant="B")["rows"]
        crossing_rows = {r["horizon"]: r for r in rows if r["event_id"] == crossing.event_id}
        self.assertIsNone(crossing_rows[1]["excluded"])
        self.assertIn("horizon-crosses-holdout", crossing_rows[5]["excluded"])
        inside_rows = [r for r in rows if r["event_id"] == inside.event_id]
        self.assertTrue(all(r["excluded"] for r in inside_rows))
        self.assertTrue(all(r.get("ar") is None for r in inside_rows))

    def test_variant_a_needs_minute_bars(self):
        ctx = RunContext("sample", None, SAMPLE_LABEL)
        with ResearchStoreReaderV3(self.path) as reader:
            rows = es.run([self._event("2020-03-03T22:00:00Z")], es.Prices(reader, ctx, FETCHED), ctx,
                          lambda **kw: True, variant="A")["rows"]
        self.assertEqual({r["excluded"] for r in rows}, {"no-minute-entry-bar"})

    def test_development_run_needs_the_recorded_prereg_hash(self):
        with ResearchStoreReaderV3(self.path) as reader:
            with self.assertRaises(RefusedRun):
                check_run(reader, run_kind="development", store_path=self.path)
            self.assertEqual(check_run(reader, run_kind="sample", store_path=self.path).label, SAMPLE_LABEL)


if __name__ == "__main__":
    unittest.main()
