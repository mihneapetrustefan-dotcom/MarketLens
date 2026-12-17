"""
M10A2 WP6 `bars-window-v2`, WP7 `bar-validation-v2` and `universe-v3`, offline on synthetic rows: windows per
(segment, symbol run) with the 90-day lead, rename overlap, closed segments and the seal; every failing check
and its first session (point in time: a failure applies from the next session only); bars never cross segments
(symbol reuse); membership rules, the family labels, the strict start, refusal of superseded rows.
"""

import unittest
from datetime import date

from src.research_store import bars_v3 as bv
from src.research_store import universe_v3 as uv
from src.research_store.reader_v3 import ResearchStoreReaderV3
from src.research_store.security_master_v3 import RULES
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir
from tests.research_store._v3_helpers import master_v3_row, write_bars_v3

CAL = ResearchCalendar()
FETCHED = "2026-12-15T12:00:00Z"
EVIDENCE = "2025-11-30T23:59:59Z"


def sessions(first, last):
    return [d.isoformat() for d in CAL.sessions(date.fromisoformat(first), date.fromisoformat(last))]


def bars(days, close=50.0, volume=1_000_000.0, symbol="AAA", **at):
    """Flat bars; `at` = {session: close} overrides from that session on (a level change)."""
    out, level = [], close
    for d in days:
        level = at.get(d, level)
        out.append({"session_date": d, "open": level, "high": level, "low": level, "close": level,
                    "volume": volume, "symbol": symbol})
    return out


def seg(sid="sm3:0000000001:common:s1", cik="0000000001", listed_to=None, **extra):
    row = master_v3_row(security_id=sid, cik=cik, listed_to=listed_to)
    row["evidence"] = {"open_filed": "2019-08-01", "rules": RULES}
    row.update(extra)
    return row


def attr(sid, attribute, value, valid_from=None, valid_to=None, last_seen=None):
    return {"security_id": sid, "attribute": attribute, "value": value, "valid_from": valid_from,
            "valid_to": valid_to, "last_seen": last_seen, "evidence_accession": "x", "rule_version": "security-master-v3",
            "knowable_at": "2019-08-01T20:05:00Z", "id": 1}


class TestWindows(unittest.TestCase):
    def test_lead_end_and_families(self):
        s = seg()
        runs = [attr(s["security_id"], "symbol", "AAA", last_seen="2019-08-01")]
        strict = bv.windows([s], runs, family="strict", end="2025-11-30")
        self.assertEqual([(w["symbol"], w["window_from"], w["window_to"], w["asof"]) for w in strict],
                         [("AAA", "2019-05-03", "2025-11-30", "2019-08-01")])        # 90 days before the cover;
        # asof = the last cover showing the symbol (a later day may map nothing or another issuer)
        static = bv.windows([s], runs, family="static-reference", end="2025-11-30")
        self.assertEqual(static[0]["window_from"], "2015-10-03")                     # the named relaxation
        known = [attr(s["security_id"], "symbol", "AAA", valid_from="2020-03-02")]
        self.assertEqual(bv.windows([s], known, family="strict", end="2025-11-30")[0]["window_from"], "2019-12-03")

    def test_rename_overlap_and_closed_segment(self):
        s = seg(listed_to="2023-03-01")
        runs = [attr(s["security_id"], "symbol", "FB", valid_to="2022-06-09", last_seen="2022-04-28"),
                attr(s["security_id"], "symbol", "META", valid_from="2022-06-09", last_seen="2022-07-28")]
        out = bv.windows([s], runs, family="strict", end="2025-11-30")
        self.assertEqual([(w["symbol"], w["window_from"], w["window_to"], w["run_index"]) for w in out],
                         [("FB", "2019-05-03", "2022-06-08", 0), ("META", "2022-04-29", "2023-02-28", 1)])
        # each run asks the vendor as of its last cover (FB no longer maps after the rename)
        self.assertEqual([w["asof"] for w in out], ["2022-04-28", "2022-07-28"])

    def test_one_series_per_segment_under_symbol_reuse(self):
        a, b = seg("sm3:0000000001:common:s1", listed_to="2020-04-01"), seg("sm3:0000000002:common:s1", "0000000002")
        b["evidence"] = {"open_filed": "2021-07-01", "rules": RULES}
        runs = [attr(a["security_id"], "symbol", "S"), attr(b["security_id"], "symbol", "S")]
        out = bv.windows([a, b], runs, family="strict", end="2025-11-30")
        self.assertEqual([(w["security_id"], w["window_from"], w["window_to"]) for w in out],
                         [(a["security_id"], "2019-05-03", "2020-03-31"), (b["security_id"], "2021-04-02", "2025-11-30")])


class TestValidation(unittest.TestCase):
    DAYS = sessions("2019-01-02", "2019-12-31")
    WINDOW = {"AAA": {"run_index": 0, "window_to": "2019-12-31"}}

    def check(self, series, actions=(), windows=None, **kw):
        return bv.validate_series({"AAA": series} if isinstance(series, list) else series,
                                  windows_by_symbol=windows or self.WINDOW, actions=actions, **kw)

    def test_clean_series_passes(self):
        result = self.check(bars(self.DAYS))
        self.assertEqual((result["outcome"], result["checked_through"]), ("pass", "2019-12-31"))
        self.assertIsNone(bv.failed_by(result, "2019-12-31"))

    def test_each_failing_check_and_its_first_session(self):
        cases = []
        bad = bars(self.DAYS)
        bad[100]["low"] = 0.0
        cases.append((bad, "non-positive-price", self.DAYS[100]))
        quiet = bars(self.DAYS)
        for i in range(40, 45):
            quiet[i]["volume"] = 0.0
        cases.append((quiet, "zero-volume-run", self.DAYS[44]))
        cases.append((bars(self.DAYS, **{self.DAYS[120]: 25.0}), "unexplained-discontinuity", self.DAYS[120]))
        cases.append((bars(self.DAYS[:150]), "low-session-coverage", None))          # bars stop inside the window
        sparse = [b for i, b in enumerate(bars(self.DAYS)) if i % 3 == 0]
        cases.append((sparse, "low-session-coverage", None))
        for series, reason, session in cases:
            result = self.check(series)
            self.assertEqual((result["outcome"], result["first_fail_reason"]), ("fail", reason), reason)
            if session:
                self.assertEqual(result["first_fail_session"], session)
            first = result["first_fail_session"]
            self.assertIsNone(bv.failed_by(result, CAL.previous_session(date.fromisoformat(first)).isoformat()))
            self.assertEqual(bv.failed_by(result, first), f"bar-validation-failed:{reason}")

    def test_splits_takeovers_and_crashes(self):
        split_day = self.DAYS[120]
        two_for_one = bars(self.DAYS, **{split_day: 25.0})
        explained = self.check(two_for_one, actions=[{"action_type": "forward_split", "effective_date": split_day}])
        self.assertEqual((explained["outcome"], explained["findings"]), ("pass", {"explained-split": 1}))
        late = self.check(two_for_one, actions=[{"action_type": "forward_split", "effective_date": self.DAYS[130]}])
        self.assertEqual(late["first_fail_reason"], "unexplained-discontinuity")
        premium = self.check(bars(self.DAYS, **{split_day: 75.0}))                  # +50%: not a 2-for-3 split
        crash = self.check(bars(self.DAYS, **{split_day: 22.5}))                    # -55%: large, not split-like
        self.assertEqual([(r["outcome"], r["findings"]) for r in (premium, crash)],
                         [("pass", {}), ("pass", {"large-move": 1})])
        self.assertEqual(self.check(bars(self.DAYS, **{split_day: 500.0}))["first_fail_reason"],
                         "unexplained-discontinuity")                                # a 1-for-10 reverse split

    def test_runs_boundaries_overlaps_and_vendor_anomalies(self):
        windows = {"FB": {"run_index": 0, "window_to": "2019-06-28"}, "META": {"run_index": 1, "window_to": "2019-12-31"}}
        first, second = self.DAYS[:120], self.DAYS[110:]
        ok = self.check({"FB": bars(first, symbol="FB"), "META": bars(second, symbol="META")}, windows=windows)
        self.assertEqual(ok["outcome"], "pass")
        mismatch = self.check({"FB": bars(first, symbol="FB"), "META": bars(second, 60.0, symbol="META")},
                              windows=windows)
        self.assertEqual((mismatch["first_fail_reason"], mismatch["first_fail_session"]),
                         ("cross-series-mismatch", self.DAYS[110]))
        gap = self.check({"FB": bars(self.DAYS[:100], symbol="FB"), "META": bars(self.DAYS[100:], 100.0, symbol="META")},
                         windows=windows)
        self.assertEqual((gap["first_fail_reason"], gap["first_fail_session"]),
                         ("boundary-discontinuity", self.DAYS[100]))
        for kw, reason in (({"echo_symbols": 2}, "symbol-echo"), ({"outside_window": 1}, "outside-window")):
            result = self.check(bars(self.DAYS), **kw)
            self.assertEqual((result["first_fail_reason"], result["first_fail_session"]), (reason, self.DAYS[0]))
        self.assertEqual(self.check({"AAA": []})["outcome"], "no-bars")
        self.assertEqual(bv.failed_by({"outcome": "no-bars"}, "2019-06-03"), "no-bars")
        self.assertEqual(bv.failed_by(None, "2019-06-03"), "bar-validation-missing")


class TestEvaluate(unittest.TestCase):
    SID = "sm3:0000000001:common:s1"
    WINDOW = list(reversed(sessions("2020-03-03", "2020-05-29")))[:60]
    PREV = "2020-05-29"

    def evaluate(self, segment=None, attributes=None, series=None, validation="pass", previous=None):
        segment = segment or seg(listed_from=None)
        attributes = attributes if attributes is not None else [attr(self.SID, "exchange", "NYSE"),
                                                                attr(self.SID, "symbol", "AAA")]
        series = series if series is not None else bars(sorted(self.WINDOW))
        if validation == "pass":
            validation = {"outcome": "pass"}
        return uv.evaluate([segment], attributes, series, validation, previous=previous or self.PREV,
                           window=self.WINDOW)

    def test_member_and_each_reason(self):
        member, reason, inputs = self.evaluate()
        self.assertEqual((member, reason, inputs["exchange"], inputs["symbol"]), (True, "member", "NYSE", "AAA"))
        cases = [
            (dict(segment=seg(listed_to="2020-05-01")), "not-listed"),
            (dict(segment=seg(class_kind="preferred_or_depositary")), "not-common:preferred_or_depositary"),
            (dict(attributes=[attr(self.SID, "symbol", "AAA")]), "exchange-unknown"),
            (dict(attributes=[attr(self.SID, "exchange", "OTHER"), attr(self.SID, "symbol", "AAA")]),
             "exchange-not-allowed"),
            (dict(attributes=[attr(self.SID, "exchange", "NYSE"), attr(self.SID, "symbol", "AAA", valid_to="2020-05-01")]),
             "no-symbol-on-date"),
            (dict(validation=None), "bar-validation-missing"),
            (dict(validation={"outcome": "fail", "first_fail_session": "2020-05-29",
                              "first_fail_reason": "zero-volume-run"}), "bar-validation-failed:zero-volume-run"),
            (dict(series=bars(sorted(self.WINDOW)[:-1])), "no-prior-bar"),
            (dict(series=bars(sorted(self.WINDOW), close=4.0)), "prior-close-below-5"),
            (dict(series=bars(sorted(self.WINDOW)[-40:])), "insufficient-bar-history"),
            (dict(series=bars(sorted(self.WINDOW), volume=10_000.0)), "median-dollar-volume-below-5m"),
        ]
        for kwargs, expected in cases:
            self.assertEqual(self.evaluate(**kwargs)[:2], (False, expected), expected)
        later = {"outcome": "fail", "first_fail_session": "2020-06-01", "first_fail_reason": "zero-volume-run"}
        self.assertTrue(self.evaluate(validation=later)[0])                     # a later failure is not known yet
        multi = [attr(self.SID, "exchange", "MULTI"), attr(self.SID, "symbol", "AAA")]
        self.assertTrue(self.evaluate(attributes=multi)[0])
        sealed = self.evaluate(segment=seg(status="closure_unconfirmed_sealed"))
        self.assertEqual((sealed[0], sealed[2]["flag"]), (True, "closure_unconfirmed_sealed"))


class TestBuilder(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.path = self.tmp.join("research.db")

    def write(self, rows, rule="security-master-v3"):
        days = sessions("2019-05-01", "2020-12-31")
        with ResearchStoreWriter(self.path) as writer:
            for sid, cik, symbol, listed_from, listed_to, close in rows:
                row = master_v3_row(security_id=sid, cik=cik, listed_from=listed_from, listed_to=listed_to,
                                    rule_version=rule)
                writer.add_security_master_v3_row(row, build_id="sm3-strict-t", family="strict", build_cutoff=FETCHED,
                                                  evidence_cutoff=EVIDENCE, fetched_at=FETCHED)
                for attribute, value in (("symbol", symbol), ("exchange", "NYSE")):
                    writer.add_listing_attribute_v3({"security_id": sid, "attribute": attribute, "value": value,
                                                     "valid_from": listed_from, "valid_to": listed_to,
                                                     "evidence_accession": "x", "rule_version": rule,
                                                     "knowable_at": "2016-01-04T21:00:00Z"},
                                                    build_id="sm3-strict-t", family="strict", fetched_at=FETCHED)
                inside = [d for d in days if (listed_from or "") <= d and (listed_to is None or d < listed_to)]
                write_bars_v3(writer, security_id=sid, symbol=symbol, asof_date=inside[-1], bars=bars(inside, close,
                              symbol=symbol), fetched_at=FETCHED, vintage="2026-12-15")
                writer.add_bar_validation_v2(build_id="sm3-strict-t", security_id=sid, rule_version="bar-validation-v2",
                                             outcome="pass", reasons={}, fetched_at=FETCHED,
                                             knowable_at="2020-12-31T22:00:00Z")
            writer.commit()

    def test_symbol_reuse_never_joins_segments(self):
        old, new = "sm3:0000000001:common:s1", "sm3:0000000002:common:s1"
        self.write([(old, "0000000001", "S", None, "2020-04-01", 10.0),
                    (new, "0000000002", "S", "2020-06-30", None, 30.0)])
        with ResearchStoreReaderV3(self.path) as reader:
            view = reader.as_of_v3(EVIDENCE)
            self.assertEqual({b["close"] for b in view.security_bars_v3(old, "2019-05-01", "2020-12-31")}, {10.0})
            self.assertEqual({b["close"] for b in view.security_bars_v3(new, "2019-05-01", "2020-12-31")}, {30.0})
            self.assertEqual(view.close_by_symbol_v3("S", "2020-03-02"), 10.0)
            self.assertEqual(view.close_by_symbol_v3("S", "2020-12-01"), 30.0)
            builder = uv.UniverseBuilderV3(reader, build_id="sm3-strict-t", family="strict")
            march, counts, _ = builder.build_day("2020-03-02")
            self.assertEqual(([r["security_id"] for r in march], counts), ([old], {"member": 1, "not-listed": 1}))
            december, _, _ = builder.build_day("2020-12-01")
            self.assertEqual([r["security_id"] for r in december], [new])
            with self.assertRaises(uv.UniverseV3Refused):
                builder.build_day("2019-06-28")                      # strict is stated from 2019-07-01
            with self.assertRaises(uv.UniverseV3Refused):
                builder.build_day("2020-03-01")                      # a Sunday
        with ResearchStoreWriter(self.path) as writer:
            written = uv.write_day(writer, december, {"member": 1}, as_of_date="2020-12-01", family="strict",
                                   build_id="sm3-strict-t", cutoff="2020-11-30T22:00:00Z", fetched_at=FETCHED)
            writer.commit()
        self.assertEqual(written, {"members": 1, "count_rows": 1})
        with ResearchStoreReaderV3(self.path) as reader:
            rows = reader.as_of_v3("2020-12-02T00:00:00Z").universe_v3("2020-12-01", uv.RULE_VERSION, "strict")
        self.assertEqual([(r["family_label"], r["class_key"], r["exchange"]) for r in rows], [("primary", "common", "NYSE")])

    def test_superseded_rows_are_refused(self):
        self.write([("sm3:0000000001:common:s1", "0000000001", "AAA", None, None, 10.0)], rule="security-master-v2")
        with ResearchStoreReaderV3(self.path) as reader:
            with self.assertRaises(uv.UniverseV3Refused):
                uv.UniverseBuilderV3(reader, build_id="sm3-strict-t", family="strict")
            with self.assertRaises(uv.UniverseV3Refused):
                uv.UniverseBuilderV3(reader, build_id="sm3-strict-none", family="strict")
        self.assertEqual(uv.SUPERSEDED["universe-v2"], "universe-v3")
        self.assertEqual(uv.FAMILY_LABEL, {"strict": "primary", "static-reference": "secondary"})


if __name__ == "__main__":
    unittest.main()
