"""
M10A A1: `research-store-v2`, an additive, idempotent migration of an M09 (`research-store-v1`)
store; the `bars-v1-unscoped` mark; M09 SEC 8-K data kept valid and never re-fetched; the
holdout seal (E9) on the v1 and v2 price paths; one unseal per pre-registration hash.
Synthetic stores in temp folders only (fixtures shaped like M09 output).
"""

import sqlite3
import unittest
from unittest import mock

from src.research_store import holdout
from src.research_store.holdout import SealedReadError, UnsealToken
from src.research_store.reader import ResearchStoreReadError, ResearchStoreReader
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.schema import TABLES
from src.research_store.schema_v2 import (BARS_V1_SCOPE, FACT_TABLES_V2, SCHEMA_V2_KEY, SCHEMA_V2_VERSION, TABLES_V2,
                                          has_v2)
from src.research_store.sec_edgar import ingest_quarter
from src.research_store.writer import ResearchStoreError, ResearchStoreWriter
from tests.research_store._helpers import FakeTransport, TempDir
from tests.research_store.test_m09_sec import _client, _routes

FETCHED = "2026-12-08T12:00:00Z"
HASH_A = "a" * 64
HASH_B = "b" * 64
SID = "sm2:0000000001:primary"


def _bar(symbol, day, close=10.0):
    return {"symbol": symbol, "session_date": day, "open": close, "high": close, "low": close, "close": close,
            "volume": 1000}


def make_v1_store(path):
    """An M09-shaped store WITHOUT the v2 tables: SEC 8-K quarter, bars (one in the holdout), an action."""
    with mock.patch.object(ResearchStoreWriter, "migrate_v2", lambda self: {}):
        with ResearchStoreWriter(path) as writer:
            run = writer.start_run("sec-edgar")
            ingest_quarter(_client(FakeTransport(_routes())), writer, year=2016, quarter=1, run_id=run,
                           fetched_at=FETCHED)
            writer.add_bars(source="alpaca", feed="sip", fetched_at=FETCHED, vintage="2026-12-08",
                            bars=[_bar("AAA", "2025-11-26"), _bar("AAA", "2025-11-28"), _bar("AAA", "2025-12-01")])
            writer.add_corporate_action(source="alpaca", action_type="cash_dividend", symbol="AAA",
                                        ex_date="2016-03-01", cash_amount=0.1, fetched_at=FETCHED)
            writer.commit()


def _snapshot(path, tables):
    conn = sqlite3.connect(str(path))
    try:
        return {t: conn.execute(f"SELECT * FROM {t} ORDER BY id").fetchall() for t in tables}
    finally:
        conn.close()


class TestMigration(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")
        make_v1_store(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_fixture_is_v1_only(self):
        conn = sqlite3.connect(str(self.path))
        try:
            self.assertFalse(has_v2(conn))
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
        self.assertTrue(set(TABLES) <= names)
        self.assertFalse(set(TABLES_V2) & names)
        with self.assertRaises(ResearchStoreReadError):
            ResearchStoreReaderV2(self.path)

    def test_additive_migration_keeps_every_v1_row(self):
        v1_tables = [t for t in TABLES if t not in ("rs_store_meta", "rs_vendor_lags", "rs_ingestion_runs",
                                                    "rs_ingestion_checkpoints")]
        before = _snapshot(self.path, v1_tables)
        with ResearchStoreWriter(self.path) as writer:
            names = {r[0] for r in writer.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue(set(TABLES_V2) <= names)
            meta = dict(writer.conn.execute("SELECT key, value FROM rs_store_meta"))
        self.assertEqual(meta[SCHEMA_V2_KEY], SCHEMA_V2_VERSION)
        self.assertEqual(meta["schema_version"], "research-store-v1")  # the v1 key is never rewritten
        self.assertEqual(_snapshot(self.path, v1_tables), before)

    def test_migration_is_idempotent(self):
        for _ in range(3):
            with ResearchStoreWriter(self.path):
                pass
        with ResearchStoreReaderV2(self.path) as reader:
            self.assertEqual(len(reader.bars_scope_marks()), 1)
            self.assertEqual(len(reader.seal_rows()), 1)
            meta = reader.conn.execute("SELECT COUNT(*) FROM rs_store_meta WHERE key = ?",
                                       (SCHEMA_V2_KEY,)).fetchone()[0]
        self.assertEqual(meta, 1)

    def test_m09_bars_are_marked_unscoped(self):
        with ResearchStoreWriter(self.path):
            pass
        with ResearchStoreReaderV2(self.path) as reader:
            marks = reader.bars_scope_marks()
        self.assertEqual(marks[0]["table_name"], "rs_bars_daily")
        self.assertEqual(marks[0]["mark"], BARS_V1_SCOPE)
        self.assertEqual(marks[0]["row_count"], 3)

    def test_v2_tables_are_append_only_with_provenance(self):
        with ResearchStoreWriter(self.path) as writer:
            writer.record_prereg(prereg_sha256=HASH_A, prereg_version="prereg-m10b-v1", document_name="x.md")
            writer.commit()
            triggers = {r[0] for r in writer.conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
            for table in TABLES_V2:
                self.assertIn(f"{table}_no_update", triggers, table)
                self.assertIn(f"{table}_no_delete", triggers, table)
            for table in FACT_TABLES_V2:
                cols = {r[1] for r in writer.conn.execute(f"PRAGMA table_info({table})")}
                self.assertTrue({"source", "fetched_at", "knowable_at", "fact_hash"} <= cols, table)
            for table in ("rs_holdout_seal", "rs_prereg_registry", "rs_bars_scope_marks"):
                with self.assertRaises(sqlite3.DatabaseError, msg=table):
                    writer.conn.execute(f"DELETE FROM {table}")
            with self.assertRaises(sqlite3.DatabaseError):
                writer.conn.execute("UPDATE rs_holdout_seal SET end_date = '2025-12-31'")

    def test_no_document_text_column_in_subtype_table(self):
        with ResearchStoreWriter(self.path) as writer:
            cols = {r[1] for r in writer.conn.execute("PRAGMA table_info(rs_filing_documents)")}
        self.assertFalse({"text", "body", "content", "document_text"} & cols)


class TestM09SecDataStaysValid(unittest.TestCase):
    """The M09 8-K output is valid under v2 and is never fetched again."""

    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")
        make_v1_store(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_done_quarter_is_not_requested_again_after_migration(self):
        transport = FakeTransport({})  # any request would be a 404 and be recorded
        with ResearchStoreWriter(self.path) as writer:
            counts = ingest_quarter(_client(transport), writer, year=2016, quarter=1, run_id="m10",
                                    fetched_at=FETCHED)
            self.assertTrue(writer.has_filing("0001000001-16-000001"))
        self.assertEqual(transport.calls, [])
        self.assertIn("skipped", counts)

    def test_m09_filings_read_through_the_v1_reader_unchanged(self):
        with ResearchStoreReader(self.path) as reader:
            before = reader.counts()
        with ResearchStoreWriter(self.path):
            pass
        with ResearchStoreReader(self.path) as reader:
            after = reader.counts()
        for key, value in before.items():
            if key != "rs_store_meta":  # the migration adds exactly one meta key (schema_v2)
                self.assertEqual(after.get(key), value, key)
        self.assertEqual(after["rs_store_meta"], before["rs_store_meta"] + 1)


class TestHoldoutRules(unittest.TestCase):
    def test_periods(self):
        self.assertEqual(holdout.period_of("2016-01-01"), "development")
        self.assertEqual(holdout.period_of("2025-11-30"), "development")
        self.assertEqual(holdout.period_of("2025-12-01"), "holdout")
        self.assertEqual(holdout.period_of("2026-11-30"), "holdout")
        self.assertEqual(holdout.period_of("2026-12-01"), "post-window")
        self.assertEqual(holdout.period_of("2015-12-31"), "pre-window")

    def test_guard_range(self):
        holdout.guard_range("2016-01-01", "2025-11-30", unsealed=False, what="t")
        with self.assertRaises(SealedReadError):
            holdout.guard_range("2025-11-01", "2025-12-01", unsealed=False, what="t")
        holdout.guard_range("2025-11-01", "2025-12-01", unsealed=True, what="t")
        with self.assertRaises(SealedReadError):  # never past the M10 window, even unsealed
            holdout.guard_range("2026-11-01", "2026-12-01", unsealed=True, what="t")

    def test_horizon_crossing_into_the_holdout_is_excluded_not_truncated(self):
        self.assertIsNone(holdout.horizon_allowed("2025-11-20", "2025-11-28", unsealed=False))
        self.assertEqual(holdout.horizon_allowed("2025-11-24", "2025-12-02", unsealed=False),
                         f"{holdout.HORIZON_RULE}:horizon-crosses-holdout")

    def test_token_needs_a_sha256(self):
        with self.assertRaises(SealedReadError):
            UnsealToken("not-a-hash")


class TestSeal(unittest.TestCase):
    """Planted holdout rows are refused on every price path unless unsealed for the EXACT hash."""

    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("research.db")
        make_v1_store(self.path)
        with ResearchStoreWriter(self.path) as writer:
            bars = [{"session_date": d, "open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0, "volume": 1000}
                    for d in ("2025-11-26", "2025-11-28", "2025-12-01", "2025-12-02")]
            writer.add_bars_v2(security_id=SID, symbol="AAA", asof_date="2025-12-02", feed="sip", bars=bars,
                               fetched_at=FETCHED, vintage="2026-12-08")
            writer.add_minute_bars(security_id=SID, symbol="AAA", asof_date="2025-12-01", feed="sip",
                                   fetched_at=FETCHED,
                                   bars=[{"session_date": "2025-12-01", "minute_utc": "2025-12-01T14:35:00Z",
                                          "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 5}])
            writer.commit()

    def tearDown(self):
        self.tmp.cleanup()

    def test_v2_daily_bars_sealed(self):
        with ResearchStoreReaderV2(self.path) as reader:
            view = reader.as_of_v2(FETCHED)
            self.assertEqual(len(view.daily_bars_v2(SID, "2025-11-01", "2025-11-30")), 2)
            with self.assertRaises(SealedReadError):
                view.daily_bars_v2(SID, "2025-11-01", "2025-12-05")
            with self.assertRaises(SealedReadError):
                view.minute_bars(SID, "2025-12-01")
            with self.assertRaises(SealedReadError):
                view.daily_bars_v2(SID, "", "")

    def test_v1_bars_sealed_and_labelled(self):
        with ResearchStoreReaderV2(self.path) as reader:
            view = reader.as_of_v2(FETCHED)
            rows = view.v1_bars_labelled("AAA", "2025-11-01", "2025-11-30")
            self.assertEqual({r["scope"] for r in rows}, {BARS_V1_SCOPE})
            with self.assertRaises(SealedReadError):
                view.v1_bars_labelled("AAA", "2025-11-01", "2025-12-31")
        with ResearchStoreReader(self.path) as reader:  # the M09 reader is sealed too
            view = reader.as_of(FETCHED)
            with self.assertRaises(SealedReadError):
                view.raw_bars("AAA")
            self.assertEqual(len(view.raw_bars("AAA", end="2025-11-30")), 2)

    def test_unseal_only_for_the_exact_hash(self):
        with ResearchStoreWriter(self.path) as writer:
            writer.record_unseal(prereg_sha256=HASH_A, acknowledgement="i-understand-this-is-one-time",
                                 tool_version="test")
        with ResearchStoreReaderV2(self.path) as reader:
            wrong = reader.as_of_v2(FETCHED, unseal=UnsealToken(HASH_B))
            with self.assertRaises(SealedReadError):
                wrong.daily_bars_v2(SID, "2025-11-01", "2025-12-05")
            right = reader.as_of_v2(FETCHED, unseal=UnsealToken(HASH_A))
            self.assertEqual(len(right.daily_bars_v2(SID, "2025-11-01", "2025-12-05")), 4)
            with self.assertRaises(SealedReadError):  # never past the window
                right.daily_bars_v2(SID, "2025-11-01", "2026-12-05")
            with self.assertRaises(SealedReadError):
                reader.as_of_v2(FETCHED, unseal=HASH_A)  # a bare string is not a token

    def test_second_unseal_for_the_same_hash_is_refused(self):
        with ResearchStoreWriter(self.path) as writer:
            with self.assertRaises(ResearchStoreError):
                writer.record_unseal(prereg_sha256=HASH_A, acknowledgement="yes", tool_version="test")
            writer.record_unseal(prereg_sha256=HASH_A, acknowledgement="i-understand-this-is-one-time",
                                 tool_version="test")
            with self.assertRaises(ResearchStoreError):
                writer.record_unseal(prereg_sha256=HASH_A.upper(), acknowledgement="i-understand-this-is-one-time",
                                     tool_version="test")
            with self.assertRaises(sqlite3.DatabaseError):
                writer.conn.execute("DELETE FROM rs_unseal_log")
        with ResearchStoreReaderV2(self.path) as reader:
            self.assertEqual(reader.unseal_count(), 1)


class TestVariantRegistry(unittest.TestCase):
    def test_each_variant_is_counted_once(self):
        tmp = TempDir()
        try:
            with ResearchStoreWriter(tmp.join("r.db")) as writer:
                for _ in range(3):
                    writer.register_variant(variant_key="k1", prereg_sha256=HASH_A, engine="event-study-v2",
                                            family="primary-direction", hypothesis_id="H1", spec={"h": 1},
                                            run_kind="development")
                writer.register_variant(variant_key="k2", prereg_sha256=HASH_A, engine="event-study-v2",
                                        family="exploratory", hypothesis_id="X1", spec={}, run_kind="development")
                writer.commit()
            with ResearchStoreReaderV2(tmp.join("r.db")) as reader:
                self.assertEqual(reader.total_variants(), 2)
                self.assertEqual(reader.variant_counts()["primary-direction"]["development"], 1)
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
