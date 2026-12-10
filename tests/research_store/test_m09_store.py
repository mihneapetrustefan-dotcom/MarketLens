"""
M09 A1: the research store (`research-store-v1`): schema, append-only writer,
location guards and the point-in-time reader. Synthetic stores in temp folders only.
"""

import os
import sqlite3
import unittest
from datetime import date, datetime

from src.research_store import location
from src.research_store.reader import ResearchStoreReadError, ResearchStoreReader
from src.research_store.schema import FACT_TABLES, MARKER_VALUE, SCHEMA_VERSION, TABLES
from src.research_store.timeutil import (ResearchCalendar, TimeFormatError, classify_session_timing,
                                         parse_sec_acceptance, parse_utc, utc_iso, vendor_time_to_store)
from src.research_store.writer import ResearchStoreError, ResearchStoreWriter
from tests.research_store._helpers import TempDir

FETCHED = "2026-12-08T12:00:00Z"


def _store(tmp, name="research.db"):
    return ResearchStoreWriter(tmp.join(name))


class TestSchemaAndWriter(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.writer = _store(self.tmp)

    def tearDown(self):
        self.writer.close()
        self.tmp.cleanup()

    def test_marker_and_version_are_written(self):
        meta = dict(self.writer.conn.execute("SELECT key, value FROM rs_store_meta"))
        self.assertEqual(meta["marker"], MARKER_VALUE)
        self.assertEqual(meta["schema_version"], SCHEMA_VERSION)
        self.writer.commit()
        self.assertTrue(location.carries_research_store_marker(self.tmp.join("research.db")))

    def test_every_table_exists_and_is_append_only(self):
        names = {r[0] for r in self.writer.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue(set(TABLES) <= names)
        triggers = {r[0] for r in self.writer.conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        for table in TABLES:
            self.assertIn(f"{table}_no_update", triggers)
            self.assertIn(f"{table}_no_delete", triggers)
        self.writer.add_headline(benzinga_id="1", headline="h", symbols=["AAA"], created_at=FETCHED,
                                 updated_at=FETCHED, fetched_at=FETCHED)
        self.writer.commit()
        for table in ("rs_store_meta", "rs_vendor_lags", "rs_news_headlines"):
            with self.assertRaises(sqlite3.DatabaseError, msg=table):
                self.writer.conn.execute(f"DELETE FROM {table}")
        with self.assertRaises(sqlite3.DatabaseError):
            self.writer.conn.execute("UPDATE rs_news_headlines SET headline = 'x'")

    def test_every_fact_table_carries_provenance(self):
        for table in FACT_TABLES:
            cols = {r[1] for r in self.writer.conn.execute(f"PRAGMA table_info({table})")}
            self.assertTrue({"source", "fetched_at", "knowable_at", "fact_hash"} <= cols, table)

    def test_no_article_body_column_exists(self):
        cols = {r[1] for r in self.writer.conn.execute("PRAGMA table_info(rs_news_headlines)")}
        self.assertNotIn("content", cols)
        self.assertNotIn("body", cols)
        self.assertNotIn("images", cols)

    def test_idempotent_reingestion(self):
        for _ in range(3):
            self.writer.add_filing_8k(accession="0000000001-16-000001", cik="0000000001", form="8-K",
                                      filed_date="2016-01-04", acceptance_datetime="2016-01-04T22:25:12Z",
                                      fetched_at=FETCHED)
        self.assertEqual(self.writer.conn.execute("SELECT COUNT(*) FROM rs_filings_8k").fetchone()[0], 1)

    def test_timestamps_have_one_fixed_format(self):
        with self.assertRaises(ResearchStoreError):
            self.writer.add_headline(benzinga_id="1", headline="h", symbols=[], created_at="2016-01-04 10:00",
                                     updated_at=FETCHED, fetched_at=FETCHED)
        with self.assertRaises(sqlite3.IntegrityError):
            self.writer.conn.execute(
                "INSERT INTO rs_ingestion_checkpoints (source, scope_key, state, at, run_id) "
                "VALUES ('x', 'y', 'done', '2016-01-04 10:00:00', 'r')")

    def test_bars_are_raw_only_and_knowable_after_the_close(self):
        self.writer.add_bars(source="alpaca", feed="sip", fetched_at=FETCHED, vintage="2026-12-08",
                             bars=[{"symbol": "AAA", "session_date": "2016-07-05", "open": 1, "high": 1,
                                    "low": 1, "close": 1, "volume": 10}])
        row = self.writer.conn.execute("SELECT adjustment, knowable_at FROM rs_bars_daily").fetchone()
        self.assertEqual(row[0], "raw")
        # 2016-07-05 close 16:00 EDT = 20:00Z, plus the documented 1 h lag
        self.assertEqual(row[1], "2016-07-05T21:00:00Z")
        with self.assertRaises(sqlite3.IntegrityError):
            self.writer.conn.execute(
                "INSERT INTO rs_bars_daily (symbol, session_date, open, high, low, close, volume, feed, "
                "adjustment, vintage, fact_hash, source, fetched_at, knowable_at) VALUES ('A', '2016-01-04', "
                "1, 1, 1, 1, 1, 'sip', 'split', '2026-12-08', 'h', 'alpaca', ?, ?)", (FETCHED, FETCHED))

    def test_early_close_bar_knowable_at(self):
        # 2016-11-25 (day after Thanksgiving): early close 13:00 EST = 18:00Z
        self.assertEqual(self.writer.bar_knowable_at("alpaca", "2016-11-25"), "2016-11-25T19:00:00Z")

    def test_news_knowable_at_is_the_later_of_created_and_updated(self):
        self.writer.add_headline(benzinga_id="7", headline="v2", symbols=["AAA"], created_at="2016-01-04T14:00:00Z",
                                 updated_at="2016-01-04T15:30:00Z", fetched_at=FETCHED)
        self.assertEqual(self.writer.conn.execute("SELECT knowable_at FROM rs_news_headlines").fetchone()[0],
                         "2016-01-04T15:30:00Z")

    def test_amendment_links_to_its_original_and_keeps_its_own_time(self):
        self.writer.add_filing_8k(accession="0000000001-16-000001", cik="0000000001", form="8-K",
                                  filed_date="2016-02-01", acceptance_datetime="2016-02-01T21:05:00Z",
                                  period_of_report="2016-02-01", fetched_at=FETCHED)
        self.writer.add_filing_8k(accession="0000000001-16-000009", cik="0000000001", form="8-K/A",
                                  filed_date="2016-03-10", acceptance_datetime="2016-03-10T13:00:00Z",
                                  period_of_report="2016-02-01", fetched_at=FETCHED)
        rows = dict((r[0], r[1:]) for r in self.writer.conn.execute(
            "SELECT accession, amends_accession, amendment_link, knowable_at FROM rs_filings_8k"))
        self.assertEqual(rows["0000000001-16-000009"][0], "0000000001-16-000001")
        self.assertTrue(rows["0000000001-16-000009"][1].startswith("linked:"))
        self.assertEqual(rows["0000000001-16-000001"][2], "2016-02-01T21:05:00Z")
        self.assertEqual(rows["0000000001-16-000009"][2], "2016-03-10T13:00:00Z")

    def test_amendment_without_original_is_unresolved_not_guessed(self):
        self.writer.add_filing_8k(accession="0000000002-16-000009", cik="0000000002", form="8-K/A",
                                  filed_date="2016-03-10", acceptance_datetime="2016-03-10T13:00:00Z",
                                  period_of_report="2016-02-01", fetched_at=FETCHED)
        link = self.writer.conn.execute("SELECT amends_accession, amendment_link FROM rs_filings_8k").fetchone()
        self.assertEqual(link, (None, "unresolved:no-original-in-store"))

    def test_checkpoints_and_runs_are_append_only_logs(self):
        run = self.writer.start_run("sec-edgar", {"from": "2016Q1"})
        self.writer.checkpoint(source="sec-edgar", scope_key="q", state="in-progress", run_id=run, cursor="a")
        self.writer.checkpoint(source="sec-edgar", scope_key="q", state="done", run_id=run)
        self.writer.end_run(run, "sec-edgar", "finished", {"filings": 1})
        self.assertEqual(self.writer.latest_checkpoint("sec-edgar", "q")["state"], "done")
        self.assertEqual(self.writer.conn.execute("SELECT COUNT(*) FROM rs_ingestion_checkpoints").fetchone()[0], 2)


class TestLocationGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_refuses_a_git_working_tree(self):
        os.makedirs(self.tmp.join("repo", ".git"))
        with self.assertRaises(location.ResearchStoreLocationError):
            ResearchStoreWriter(self.tmp.join("repo", "sub", "research.db"))

    def test_refuses_protected_paths(self):
        for path in (self.tmp.join("data", "marketlens.db"), self.tmp.join("data", "capture", "x.db"),
                     self.tmp.join("docs", "recovery", "x.db")):
            with self.assertRaises(location.ResearchStoreLocationError, msg=path):
                ResearchStoreWriter(path)
            with self.assertRaises(location.ResearchStoreLocationError, msg=path):
                ResearchStoreReader(path)

    def test_refuses_an_existing_non_store_file_without_opening_it(self):
        path = self.tmp.join("other.db")
        with open(path, "wb") as handle:
            handle.write(b"SQLite format 3\x00 not a research store")
        with self.assertRaises(ResearchStoreError):
            ResearchStoreWriter(path)
        with self.assertRaises(ResearchStoreReadError):
            ResearchStoreReader(path)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), b"SQLite format 3\x00 not a research store")

    def test_research_store_path_detection(self):
        self.assertTrue(location.is_research_store_path(os.path.join("C:\\x", "_research_store", "research.db")))
        self.assertTrue(location.is_research_store_path("/home/u/_Research_Store/sample/research_sample.db"))
        self.assertFalse(location.is_research_store_path("/home/u/data/marketlens.db"))

    def test_default_locations_are_outside_the_repository(self):
        repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        old = os.environ.pop(location.WORKSPACE_ENV, None)
        try:
            for path in (location.full_store_path(), location.sample_store_path(), location.reports_dir()):
                self.assertFalse(os.path.abspath(str(path)).lower().startswith(repo.lower() + os.sep), path)
                self.assertTrue(location.is_research_store_path(path))
            self.assertEqual(location.sample_store_path().name, "research_sample.db")
        finally:
            if old is not None:
                os.environ[location.WORKSPACE_ENV] = old


class TestPointInTimeReader(unittest.TestCase):
    """Planted future rows must never be returned by as_of(T)."""

    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")
        w = ResearchStoreWriter(self.path)
        w.add_filing_8k(accession="0000000001-16-000001", cik="0000000001", form="8-K", filed_date="2016-02-01",
                        acceptance_datetime="2016-02-01T21:05:00Z", period_of_report="2016-02-01",
                        fetched_at=FETCHED)
        w.add_filing_items(accession="0000000001-16-000001", items=[("2.02", "earnings_results")],
                           map_version="sec-8k-item-map-v1", acceptance_datetime="2016-02-01T21:05:00Z",
                           fetched_at=FETCHED)
        # planted future amendment and its items
        w.add_filing_8k(accession="0000000001-16-000009", cik="0000000001", form="8-K/A", filed_date="2016-03-10",
                        acceptance_datetime="2016-03-10T13:00:00Z", period_of_report="2016-02-01",
                        fetched_at=FETCHED)
        w.add_filing_items(accession="0000000001-16-000009", items=[("4.02", "non_reliance_restatement")],
                           map_version="sec-8k-item-map-v1", acceptance_datetime="2016-03-10T13:00:00Z",
                           fetched_at=FETCHED)
        # a headline and its later edit
        w.add_headline(benzinga_id="9", headline="first", symbols=["AAA"], created_at="2016-02-01T21:10:00Z",
                       updated_at="2016-02-01T21:10:00Z", fetched_at=FETCHED)
        w.add_headline(benzinga_id="9", headline="edited", symbols=["AAA"], created_at="2016-02-01T21:10:00Z",
                       updated_at="2016-02-03T09:00:00Z", fetched_at=FETCHED)
        # bars: a revised vintage of one session; a 2:1 split on 2016-02-03
        for vintage, close in (("2016-02-02", 100.0), ("2016-02-05", 101.0)):
            w.add_bars(source="alpaca", feed="sip", fetched_at=f"{vintage}T23:00:00Z", vintage=vintage,
                       bars=[{"symbol": "AAA", "session_date": "2016-02-02", "open": 99, "high": 102, "low": 98,
                              "close": close, "volume": 1000}])
        w.add_bars(source="alpaca", feed="sip", fetched_at=FETCHED, vintage="2026-12-08",
                   bars=[{"symbol": "AAA", "session_date": "2016-02-03", "open": 51, "high": 52, "low": 50,
                          "close": 51, "volume": 2000}])
        w.add_corporate_action(source="alpaca", action_type="forward_split", symbol="AAA", ex_date="2016-02-03",
                               old_rate=1, new_rate=2, fetched_at=FETCHED)
        w.close()
        self.reader = ResearchStoreReader(self.path)

    def tearDown(self):
        self.reader.close()
        self.tmp.cleanup()

    def _all_knowable(self, view):
        rows = (view.filings() + view.filing_items() + view.headlines() + view.raw_bars("AAA")
                + view.corporate_actions())
        return [r["knowable_at"] for r in rows]

    def test_no_row_after_the_cutoff_is_ever_returned(self):
        for cutoff in ("2016-02-01T21:05:00Z", "2016-02-02T12:00:00Z", "2016-02-03T15:00:00Z",
                       "2016-03-10T12:59:59Z", "2026-12-08T00:00:00Z"):
            view = self.reader.as_of(cutoff)
            self.assertTrue(all(k <= cutoff for k in self._all_knowable(view)), cutoff)

    def test_amendment_never_back_dates_the_original(self):
        before = self.reader.as_of("2016-03-10T12:59:59Z")
        self.assertEqual([f["accession"] for f in before.filings()], ["0000000001-16-000001"])
        self.assertEqual([i["item_code"] for i in before.filing_items()], ["2.02"])
        after = self.reader.as_of("2016-03-10T13:00:00Z")
        self.assertEqual(len(after.filings()), 2)
        self.assertEqual(sorted(i["item_code"] for i in after.filing_items()), ["2.02", "4.02"])

    def test_latest_version_knowable_at_t(self):
        self.assertEqual(self.reader.as_of("2016-02-01T21:09:59Z").headlines(), [])
        early = self.reader.as_of("2016-02-02T00:00:00Z").headlines("AAA")
        self.assertEqual([h["headline"] for h in early], ["first"])
        late = self.reader.as_of("2016-02-04T00:00:00Z").headlines("AAA")
        self.assertEqual([h["headline"] for h in late], ["edited"])

    def test_bar_revision_is_not_visible_before_its_time(self):
        # first observation: knowable at the close (16:00 EST = 21:00Z) + 1 h lag
        self.assertEqual(self.reader.as_of("2016-02-02T21:59:59Z").raw_bars("AAA"), [])
        first = self.reader.as_of("2016-02-02T22:00:00Z").raw_bars("AAA")
        self.assertEqual([b["close"] for b in first], [100.0])
        # the revision was observed only when fetched (2016-02-05 23:00Z)
        self.assertEqual([b["close"] for b in self.reader.as_of("2016-02-05T22:59:59Z").raw_bars("AAA")][:1], [100.0])
        self.assertEqual([b["close"] for b in self.reader.as_of("2016-02-05T23:00:00Z").raw_bars("AAA")][:1], [101.0])

    def test_adjusted_prices_are_derived_on_read_with_known_actions_only(self):
        before_split = self.reader.as_of("2016-02-03T14:29:59Z").adjusted_bars("AAA")
        self.assertEqual([b["close"] for b in before_split["bars"]], [100.0])
        after = self.reader.as_of("2016-02-04T00:00:00Z").adjusted_bars("AAA")
        self.assertEqual([round(b["close"], 4) for b in after["bars"]], [50.0, 51.0])
        self.assertEqual([b["volume"] for b in after["bars"]], [2000.0, 2000.0])
        raw = self.reader.as_of("2016-02-04T00:00:00Z").raw_bars("AAA")
        self.assertEqual([b["close"] for b in raw], [100.0, 51.0])  # stored facts stay raw

    def test_dividend_without_previous_close_is_an_issue_not_imputed(self):
        w = ResearchStoreWriter(self.path)
        w.add_corporate_action(source="alpaca", action_type="cash_dividend", symbol="BBB", ex_date="2016-02-03",
                               cash_amount=0.5, fetched_at=FETCHED)
        w.close()
        result = self.reader.as_of("2016-03-01T00:00:00Z").adjusted_bars("BBB", mode="all")
        self.assertEqual(result["bars"], [])
        self.assertEqual(len(result["issues"]), 1)

    def test_reader_is_read_only(self):
        with self.assertRaises(sqlite3.OperationalError):
            self.reader.conn.execute("INSERT INTO rs_store_meta VALUES ('x', 'y', 'z')")

    def test_counts_only_summary(self):
        counts = self.reader.counts()
        self.assertEqual(counts["rs_filings_8k"], 2)
        self.assertTrue(all(isinstance(v, int) for v in counts.values()))


class TestTime(unittest.TestCase):
    def test_utc_text_rounds_fractional_seconds_up(self):
        self.assertEqual(vendor_time_to_store("2016-01-04T14:30:00.000001Z"), "2016-01-04T14:30:01Z")
        self.assertEqual(vendor_time_to_store("2016-01-04T09:30:00-05:00"), "2016-01-04T14:30:00Z")
        with self.assertRaises(TimeFormatError):
            vendor_time_to_store("2016-01-04T09:30:00")  # no offset: never guessed
        with self.assertRaises(TimeFormatError):
            utc_iso(datetime(2016, 1, 4, 9, 30))

    def test_sec_acceptance_is_eastern_with_dst(self):
        self.assertEqual(utc_iso(parse_sec_acceptance("20160104172512")), "2016-01-04T22:25:12Z")  # EST
        self.assertEqual(utc_iso(parse_sec_acceptance("20160705172512")), "2016-07-05T21:25:12Z")  # EDT

    def test_session_timing(self):
        cal = ResearchCalendar()
        cases = (("2016-01-04T13:00:00Z", "pre-open", "2016-01-04"),   # 08:00 EST
                 ("2016-01-04T15:00:00Z", "intraday", "2016-01-04"),   # 10:00 EST
                 ("2016-01-04T21:00:00Z", "post-close", "2016-01-05"),  # 16:00 EST exactly
                 ("2016-07-05T19:59:59Z", "intraday", "2016-07-05"),   # 15:59:59 EDT
                 ("2016-11-25T18:30:00Z", "post-close", "2016-11-28"),  # after the 13:00 early close
                 ("2016-01-09T15:00:00Z", "non-session-day", "2016-01-11"),
                 ("2018-12-05T15:00:00Z", "non-session-day", "2018-12-06"))  # unscheduled closure
        for moment, timing, reaction in cases:
            _day, got, react = classify_session_timing(parse_utc(moment), cal)
            self.assertEqual((got, react.isoformat()), (timing, reaction), moment)

    def test_unscheduled_closures_are_not_sessions(self):
        cal = ResearchCalendar()
        self.assertFalse(cal.is_session(date(2025, 1, 9)))
        self.assertEqual(cal.previous_session(date(2018, 12, 6)), date(2018, 12, 4))
        self.assertTrue(cal.is_session(date(2016, 1, 4)))


if __name__ == "__main__":
    unittest.main()

