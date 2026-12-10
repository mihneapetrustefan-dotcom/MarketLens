"""
M09 A6: `research-data-quality-v1` (src/research_store/quality.py), its reader inputs and
the owner-run script `scripts/research_data_quality.py`. Synthetic stores in temp folders
only; every expected number below is worked out by hand from the rows the test writes.
"""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts import research_data_quality as cli
from src.research_store import location, quality
from src.research_store.reader import ResearchStoreReader
from src.research_store.universe import RULE_VERSION
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir

FETCHED = "2026-12-08T12:00:00Z"
COMPANY = "AAA CORP"
HEADLINE_WORDS = ("beats", "guidance", "Edited headline", "Planted")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _bar(symbol, day, close, key=None):
    return {"symbol": symbol, "session_date": day, "open": close, "high": close, "low": close, "close": close,
            "volume": 1000.0, "security_key": key}


def build_store(path, *, plant=False):
    """
    The clean store: 2 bar series (AAA with one missing session, one weekend bar and one
    unexplained jump; BBB with a recorded split and one revised bar), 4 earnings filings
    (2 matched to a headline, 1 without a headline in the window, 1 without a symbol),
    5 headlines (one edited), and universe-v1 membership with one now-delisted name.
    `plant=True` adds exactly 5 point-in-time violations.
    """
    w = ResearchStoreWriter(path)
    sec = dict(source="alpaca", security_type="common_stock", type_basis="test", fetched_at=FETCHED,
               knowable_at=FETCHED)
    w.add_security(security_key="alpaca:aaa", cik="0001000001", symbol="AAA", status="active",
                   listed_on="2016-01-04", name=COMPANY, **sec)
    w.add_security(security_key="alpaca:gone", symbol="GONE", status="inactive", delisted_on="2016-01-06", **sec)
    w.add_symbol_interval(source="sec", symbol="AAA", security_key="alpaca:aaa", cik="0001000001", basis="test",
                          fetched_at=FETCHED, knowable_at=FETCHED)
    bars = dict(source="alpaca", feed="sip", fetched_at=FETCHED, vintage="2026-12-08")
    w.add_bars(bars=[_bar("AAA", "2016-01-04", 10.0, "alpaca:aaa"), _bar("AAA", "2016-01-05", 10.0, "alpaca:aaa"),
                     _bar("AAA", "2016-01-07", 25.0, "alpaca:aaa"),           # 01-06 missing; x2.5, no split
                     _bar("AAA", "2016-01-08", 25.0, "alpaca:aaa"),
                     _bar("AAA", "2016-01-09", 25.0, "alpaca:aaa")], **bars)  # a Saturday
    w.add_bars(bars=[_bar("BBB", d, c) for d, c in (("2016-01-04", 20.0), ("2016-01-05", 20.0), ("2016-01-06", 20.0),
                                                    ("2016-01-07", 10.0), ("2016-01-08", 10.0))], **bars)
    w.add_bars(bars=[_bar("BBB", "2016-01-04", 20.5)], **bars)                  # a revision of 01-04
    w.add_corporate_action(source="alpaca", action_type="forward_split", symbol="BBB", ex_date="2016-01-07",
                           old_rate=1.0, new_rate=2.0, fetched_at=FETCHED)
    w.add_corporate_action(source="alpaca", action_type="cash_dividend", symbol="AAA", ex_date="2016-01-06",
                           cash_amount=0.1, fetched_at=FETCHED)
    filings = (("0001000001", "0001000001-16-000001", "2016-01-05T21:05:00Z", (("2.02", "earnings"),
                                                                                ("9.01", "exhibits"))),
               ("0001000001", "0001000001-16-000002", "2016-03-01T12:00:00Z", (("2.02", "earnings"),)),
               ("0001000001", "0001000001-16-000003", "2016-06-01T12:00:00Z", (("2.02", "earnings"),)),
               ("0009999999", "0009999999-17-000001", "2017-02-01T12:00:00Z", (("2.02", "earnings"),
                                                                                ("5.02", "officers"))))
    for cik, accession, accepted, items in filings:
        w.add_filing_8k(accession=accession, cik=cik, form="8-K", filed_date=accepted[:10],
                        acceptance_datetime=accepted, fetched_at=FETCHED, company_name=COMPANY)
        w.add_filing_items(accession=accession, items=items, map_version="test", acceptance_datetime=accepted,
                           fetched_at=FETCHED)
        w.add_earnings_event(accession=accession, cik=cik, acceptance_datetime=accepted, local_date=accepted[:10],
                             timing="post-close", reaction_session=accepted[:10], rule_version="test", fetched_at=FETCHED)
    for bid, symbols, created, updated, text in (
            ("101", ["AAA"], "2016-01-05T21:35:00Z", "2016-01-05T21:35:00Z", "AAA beats"),        # +30 min
            ("102", ["AAA", "BBB"], "2016-03-01T11:00:00Z", "2016-03-01T11:00:00Z", "guidance"),  # -60 min
            ("102", ["AAA", "BBB"], "2016-03-01T11:00:00Z", "2016-03-01T11:30:00Z", "Edited headline"),
            ("103", ["AAA"], "2016-03-01T13:00:00Z", "2016-03-01T13:00:00Z", "later guidance"),
            ("104", ["BBB"], "2016-06-05T12:00:00Z", "2016-06-05T12:00:00Z", "BBB beats"),
            ("105", ["AAA"], "2016-06-05T12:01:00Z", "2016-06-05T12:01:00Z", "AAA beats again")):  # > +72 h
        w.add_headline(benzinga_id=bid, headline=text, symbols=symbols, created_at=created, updated_at=updated,
                       fetched_at=FETCHED, summary=text + " summary")
    for day, key, member in (("2016-01-05", "alpaca:aaa", True), ("2016-01-06", "alpaca:aaa", True),
                             ("2016-01-05", "alpaca:gone", True), ("2016-01-06", "alpaca:gone", True),
                             ("2016-01-07", "alpaca:gone", False), ("2017-01-03", "alpaca:aaa", True)):
        w.add_universe_membership(as_of_date=day, security_key=key, rule_version=RULE_VERSION, member=member,
                                  reason="test", inputs={}, knowable_at=FETCHED, fetched_at=FETCHED)
    if plant:
        # Rows the writer itself would never stamp (as from a faulty import): planted raw.
        w.conn.execute(
            "INSERT INTO rs_bars_daily (symbol, session_date, open, high, low, close, volume, feed, adjustment, "
            "vintage, fact_hash, source, fetched_at, knowable_at) VALUES ('CCC', '2016-01-05', 5, 5, 5, 5, 1, 'sip', "
            "'raw', '2026-12-08', 'planted-bar', 'alpaca', ?, '2016-01-05T15:00:00Z')", (FETCHED,))
        w.conn.execute(
            "INSERT INTO rs_corporate_actions (action_type, symbol, ex_date, knowable_basis, fact_hash, source, "
            "fetched_at, knowable_at) VALUES ('cash_dividend', 'CCC', '2016-01-07', 'planted', 'planted-action', "
            "'alpaca', ?, '2016-01-06T12:00:00Z')", (FETCHED,))
        w.conn.execute(
            "INSERT INTO rs_news_headlines (benzinga_id, headline, symbols, created_at, updated_at, fact_hash, source, "
            "fetched_at, knowable_at) VALUES ('199', 'Planted', '[\"CCC\"]', '2016-01-05T10:00:00Z', "
            "'2016-01-05T12:00:00Z', 'planted-headline', 'alpaca-benzinga', ?, '2016-01-05T10:00:00Z')", (FETCHED,))
        w.add_security(security_key="alpaca:new", symbol="NEW", status="active", listed_on="2016-01-08", **sec)
        w.add_bars(bars=[_bar("NEW", "2016-01-07", 3.0, "alpaca:new"),       # before its listing
                         _bar("GONE", "2016-01-07", 3.0, "alpaca:gone")], **bars)  # after its delisting
    w.close()


class QualityCase(unittest.TestCase):
    plant = False

    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.store = self.tmp.join("store", "research.db")
        os.makedirs(os.path.dirname(self.store))
        build_store(self.store, plant=self.plant)
        with ResearchStoreReader(self.store) as reader:
            self.report = quality.build_report(reader)


class TestCleanStore(QualityCase):
    def test_coverage_per_source_and_year(self):
        cov = self.report["coverage_by_year"]
        self.assertEqual(cov["rs_filings_8k"], {"2016": 3, "2017": 1})
        self.assertEqual(cov["rs_earnings_events"], {"2016": 3, "2017": 1})
        self.assertEqual(cov["rs_bars_daily"], {"2016": 10})                   # distinct symbol-sessions
        self.assertEqual(cov["rs_corporate_actions"], {"2016": 2})
        self.assertEqual(cov["rs_news_headlines"], {"2016": 5})                # distinct ids, edits not counted
        self.assertEqual(cov["rs_universe_membership"], {"2016": 4, "2017": 1})  # members only

    def test_delisted_share_per_year(self):
        self.assertEqual(self.report["delisted_share_by_year"],
                         {"2016": {"member_days": 4, "member_days_of_now_delisted": 2, "share": 0.5},
                          "2017": {"member_days": 1, "member_days_of_now_delisted": 0, "share": 0.0}})

    def test_missing_sessions_and_jumps(self):
        self.assertEqual(self.report["sessions_and_jumps"],
                         {"series": 2, "series_with_missing_sessions": 1, "missing_sessions": 1,
                          "bars_on_non_session_days": 1, "jumps_with_split": 1, "jumps_without_split": 1,
                          "jump_ratio": quality.JUMP_RATIO})

    def test_duplicates(self):
        self.assertEqual(self.report["duplicates"],
                         {"bars_revised": 1, "bars_revised_with_other_values": 1, "filings_repeated": 0,
                          "items_repeated": 0, "headlines_edited": 1, "actions_repeated": 0})

    def test_a_clean_store_has_no_point_in_time_violation(self):
        pit = self.report["pit_violations"]
        self.assertEqual(quality.pit_violation_total(self.report), 0, pit)
        self.assertEqual(pit["bars_checked"], 11)                               # 10 bars + 1 revision
        self.assertEqual(pit["actions_checked"], 2)

    def test_symbol_mapping(self):
        self.assertEqual(self.report["symbol_mapping"],
                         {"bar_symbols": 2, "bar_symbols_without_history": 1, "bars_without_security_key": 6,
                          "earnings_ciks": 2, "earnings_ciks_without_symbol": 1})

    def test_item_distribution(self):
        self.assertEqual(self.report["item_distribution_by_year"],
                         {"2016": {"2.02": 3, "9.01": 1}, "2017": {"2.02": 1, "5.02": 1}})

    def test_headline_coverage_per_symbol(self):
        self.assertEqual(self.report["headline_coverage_by_year"],
                         {"2016": {"symbols_with_headlines": 2, "headlines_per_symbol_min": 2,
                                   "headlines_per_symbol_median": 3.0, "headlines_per_symbol_max": 4}})

    def test_sec_acceptance_to_first_headline(self):
        delay = self.report["sec_to_headline_delay"]
        self.assertEqual(delay["rule"], quality.MATCH_RULE)
        self.assertEqual((delay["events"], delay["events_without_symbol"], delay["events_without_headline"],
                          delay["matched"]), (4, 1, 1, 2))
        # delays +30 and -60 minutes, linear interpolation
        self.assertEqual((delay["delay_minutes_p10"], delay["delay_minutes_median"], delay["delay_minutes_p90"]),
                         (-51.0, -15.0, 21.0))
        self.assertEqual(delay["share_headline_before_acceptance"], 0.5)

    def test_counts_and_rates_only(self):
        text = quality.to_markdown(self.report) + quality.to_json(self.report)
        for content in (COMPANY, "AAA", "BBB", "GONE", "0001000001", "alpaca:aaa", "summary") + HEADLINE_WORDS:
            self.assertNotIn(content, text)
        json.loads(quality.to_json(self.report))
        self.assertIn("Local only, never published", text)

    def test_scalars_are_numbers(self):
        rows = list(quality.scalars(self.report))
        self.assertTrue(rows)
        for name, scope, value in rows:
            self.assertIsInstance(value, float)
            self.assertIsInstance(scope, str)
        names = {r[0] for r in rows}
        self.assertIn("pit_violations.bars_knowable_before_session_close", names)
        self.assertIn("coverage.rs_filings_8k", names)
        self.assertIn("sec_to_headline_delay.delay_minutes_median", names)

    def test_an_empty_store_reports_zeros(self):
        empty = self.tmp.join("store", "empty.db")
        ResearchStoreWriter(empty).close()
        with ResearchStoreReader(empty) as reader:
            report = quality.build_report(reader)
        self.assertEqual(quality.pit_violation_total(report), 0)
        self.assertEqual(report["sec_to_headline_delay"]["matched"], 0)
        self.assertIsNone(report["sec_to_headline_delay"]["delay_minutes_median"])
        self.assertIn("none", quality.to_markdown(report))


class TestPlantedViolations(QualityCase):
    plant = True

    def test_each_planted_violation_is_counted_once(self):
        pit = self.report["pit_violations"]
        expected = {"bars_knowable_before_session_close": 1, "actions_knowable_before_ex_date_open": 1,
                    "headlines_knowable_before_created_or_updated": 1, "bars_before_listing": 1,
                    "bars_after_delisting": 1, "filings_knowable_before_acceptance": 0,
                    "items_knowable_before_acceptance": 0, "earnings_knowable_before_acceptance": 0}
        self.assertEqual({k: pit[k] for k in expected}, expected)
        self.assertEqual(quality.pit_violation_total(self.report), 5)


class TestScript(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        workspace = self.tmp.join("workspace")
        os.makedirs(workspace)
        patcher = mock.patch.dict(os.environ, {location.WORKSPACE_ENV: workspace})
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def make(self, plant=False):
        path = location.full_store_path()
        os.makedirs(path.parent, exist_ok=True)
        build_store(str(path), plant=plant)
        return str(path)

    def test_writes_markdown_and_json_to_the_reports_folder_and_records_scalars(self):
        store = self.make()
        code, out, err = self.run_cli([])
        self.assertEqual(code, 0, err)
        written = sorted(os.listdir(location.reports_dir()))
        self.assertEqual([os.path.splitext(f)[1] for f in written], [".json", ".md"])
        self.assertTrue(all(f.startswith(quality.REPORT_VERSION) for f in written))
        self.assertIn("point-in-time violations: 0", out)
        with ResearchStoreReader(store) as reader:
            expected = len(list(quality.scalars(quality.build_report(reader))))
            self.assertEqual(reader.counts()["rs_data_quality"], expected)
        for f in written:
            with open(os.path.join(location.reports_dir(), f), encoding="utf-8") as handle:
                text = handle.read()
            for content in (COMPANY, "AAA", "0001000001") + HEADLINE_WORDS:
                self.assertNotIn(content, text)

    def test_violations_give_exit_3(self):
        self.make(plant=True)
        out_dir = self.tmp.join("out")
        code, out, _ = self.run_cli(["--out", out_dir])
        self.assertEqual(code, 3)
        self.assertIn("point-in-time violations: 5", out)
        self.assertEqual(len(os.listdir(out_dir)), 2)

    def test_a_report_folder_inside_the_repository_is_refused(self):
        self.make()
        inside = os.path.join(REPO_ROOT, "_m09_quality_report_must_not_exist")
        code, _, err = self.run_cli(["--out", inside])
        self.assertEqual(code, 2)
        self.assertIn("git working tree", err)
        self.assertFalse(os.path.exists(inside))

    def test_a_missing_store_or_a_non_store_file_is_refused(self):
        code, _, err = self.run_cli(["--sample-store", "--out", self.tmp.join("out")])
        self.assertEqual(code, 2)
        self.assertIn("not found", err)
        other = self.tmp.join("other.db")
        with open(other, "wb") as handle:
            handle.write(b"not a research store")
        code, _, err = self.run_cli(["--store", other, "--out", self.tmp.join("out")])
        self.assertEqual(code, 2)
        self.assertIn("not a research store", err)
        self.assertFalse(os.path.exists(self.tmp.join("out")))


if __name__ == "__main__":
    unittest.main()
