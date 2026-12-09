"""
src/research_store/schema.py
----------------------------
`research-store-v1` (M09, A1): the schema of the local research store.

Conventions (the M03 append-only conventions, applied to a separate store):

* additive DDL only (`CREATE ... IF NOT EXISTS`); a change of meaning is a new
  version beside the old one, never a rewrite;
* every `rs_*` table is append-only: a BEFORE UPDATE and a BEFORE DELETE trigger abort;
* every fact row carries `source`, `fetched_at` and `knowable_at` (fixed-format UTC
  text, see `timeutil`), plus a `fact_hash` that makes re-ingestion idempotent
  (`INSERT OR IGNORE`); a changed fact is a NEW row with its own `knowable_at`;
* the only writer is `src/research_store/writer.py` (declared in
  `src/data_access/table_owners.py`);
* adjusted prices are never stored: they are derived on read (`reader`).

The marker table `rs_store_meta` (key `marker` = `quanonic-research-store`) identifies a
research store; `src/pipeline/db_publication.py` refuses any file that carries it.
"""

from __future__ import annotations

import sqlite3

SCHEMA_VERSION = "research-store-v1"
MARKER_TABLE = "rs_store_meta"
MARKER_KEY = "marker"
MARKER_VALUE = "quanonic-research-store"

#: Byte patterns that identify a research-store file without opening it as a database:
#: the marker value (stored as UTF-8 text in a row) and the marker table's schema text
#: (SQLite stores CREATE statements normalised, without IF NOT EXISTS).
MARKER_BYTE_PATTERNS = (MARKER_VALUE.encode("ascii"), b"CREATE TABLE " + MARKER_TABLE.encode("ascii"))

#: Documented vendor publication lags, versioned (A1.4). The bar of a session is
#: knowable at the session close plus this lag.
VENDOR_LAG_VERSION = "vendor-lag-v1"
VENDOR_LAGS = (
    # (source, dataset, lag_seconds, basis)
    ("alpaca", "bars-daily", 3600,
     "Alpaca market data: a daily bar is final only after the session; the Basic plan "
     "restricts the latest 15 minutes of SIP data (docs read 2026-12-08). One hour after "
     "the close, chosen conservatively; Part B verifies."),
    ("eodhd", "bars-daily", 6 * 3600,
     "Reserved for an EODHD adapter (D6, not implemented). End-of-day data a few hours after "
     "the close; six hours, conservatively."),
)

_TS = "GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'"
_DATE = "GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'"

#: The common provenance columns of every fact table.
_FACT = f"""
    fact_hash   TEXT NOT NULL UNIQUE,
    source      TEXT NOT NULL,
    fetched_at  TEXT NOT NULL CHECK (fetched_at {_TS}),
    knowable_at TEXT NOT NULL CHECK (knowable_at {_TS}),
    run_id      TEXT
"""

TABLES = {
    MARKER_TABLE: """
        CREATE TABLE IF NOT EXISTS rs_store_meta (
            key        TEXT PRIMARY KEY,
            value      TEXT NOT NULL,
            written_at TEXT NOT NULL
        )""",
    "rs_vendor_lags": f"""
        CREATE TABLE IF NOT EXISTS rs_vendor_lags (
            version     TEXT NOT NULL,
            source      TEXT NOT NULL,
            dataset     TEXT NOT NULL,
            lag_seconds INTEGER NOT NULL CHECK (lag_seconds >= 0),
            basis       TEXT NOT NULL,
            recorded_at TEXT NOT NULL CHECK (recorded_at {_TS}),
            PRIMARY KEY (version, source, dataset)
        )""",
    "rs_securities": f"""
        CREATE TABLE IF NOT EXISTS rs_securities (
            id             INTEGER PRIMARY KEY,
            security_key   TEXT NOT NULL,
            cik            TEXT,
            symbol         TEXT,
            name           TEXT,
            security_type  TEXT NOT NULL,
            type_basis     TEXT NOT NULL,
            exchange       TEXT,
            status         TEXT,
            listed_on      TEXT CHECK (listed_on IS NULL OR listed_on {_DATE}),
            delisted_on    TEXT CHECK (delisted_on IS NULL OR delisted_on {_DATE}),
            attributes     TEXT NOT NULL DEFAULT '{{}}',
            {_FACT}
        )""",
    "rs_symbol_history": f"""
        CREATE TABLE IF NOT EXISTS rs_symbol_history (
            id           INTEGER PRIMARY KEY,
            symbol       TEXT NOT NULL,
            security_key TEXT NOT NULL,
            cik          TEXT,
            vendor_id    TEXT,
            valid_from   TEXT CHECK (valid_from IS NULL OR valid_from {_DATE}),
            valid_to     TEXT CHECK (valid_to IS NULL OR valid_to {_DATE}),
            basis        TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_bars_daily": f"""
        CREATE TABLE IF NOT EXISTS rs_bars_daily (
            id           INTEGER PRIMARY KEY,
            symbol       TEXT NOT NULL,
            security_key TEXT,
            session_date TEXT NOT NULL CHECK (session_date {_DATE}),
            open         REAL NOT NULL,
            high         REAL NOT NULL,
            low          REAL NOT NULL,
            close        REAL NOT NULL,
            volume       REAL NOT NULL,
            trade_count  INTEGER,
            vwap         REAL,
            feed         TEXT NOT NULL,
            adjustment   TEXT NOT NULL CHECK (adjustment = 'raw'),
            vintage      TEXT NOT NULL CHECK (vintage {_DATE}),
            {_FACT}
        )""",
    "rs_corporate_actions": f"""
        CREATE TABLE IF NOT EXISTS rs_corporate_actions (
            id              INTEGER PRIMARY KEY,
            action_type     TEXT NOT NULL,
            symbol          TEXT NOT NULL,
            security_key    TEXT,
            ex_date         TEXT NOT NULL CHECK (ex_date {_DATE}),
            record_date     TEXT CHECK (record_date IS NULL OR record_date {_DATE}),
            payable_date    TEXT CHECK (payable_date IS NULL OR payable_date {_DATE}),
            process_date    TEXT CHECK (process_date IS NULL OR process_date {_DATE}),
            old_rate        REAL,
            new_rate        REAL,
            cash_amount     REAL,
            vendor_action_id TEXT,
            knowable_basis  TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_filings_8k": f"""
        CREATE TABLE IF NOT EXISTS rs_filings_8k (
            id                  INTEGER PRIMARY KEY,
            accession           TEXT NOT NULL,
            cik                 TEXT NOT NULL,
            company_name        TEXT,
            form                TEXT NOT NULL CHECK (form IN ('8-K', '8-K/A')),
            filed_date          TEXT NOT NULL CHECK (filed_date {_DATE}),
            acceptance_datetime TEXT NOT NULL CHECK (acceptance_datetime {_TS}),
            period_of_report    TEXT CHECK (period_of_report IS NULL OR period_of_report {_DATE}),
            amends_accession    TEXT,
            amendment_link      TEXT NOT NULL,
            {_FACT},
            CHECK (knowable_at = acceptance_datetime)
        )""",
    "rs_filing_items": f"""
        CREATE TABLE IF NOT EXISTS rs_filing_items (
            id          INTEGER PRIMARY KEY,
            accession   TEXT NOT NULL,
            item_code   TEXT NOT NULL,
            event_type  TEXT NOT NULL,
            map_version TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_news_headlines": f"""
        CREATE TABLE IF NOT EXISTS rs_news_headlines (
            id           INTEGER PRIMARY KEY,
            benzinga_id  TEXT NOT NULL,
            headline     TEXT NOT NULL,
            summary      TEXT,
            author       TEXT,
            url          TEXT,
            symbols      TEXT NOT NULL,
            created_at   TEXT NOT NULL CHECK (created_at {_TS}),
            updated_at   TEXT NOT NULL CHECK (updated_at {_TS}),
            news_source  TEXT,
            {_FACT}
        )""",
    "rs_earnings_events": f"""
        CREATE TABLE IF NOT EXISTS rs_earnings_events (
            id                   INTEGER PRIMARY KEY,
            accession            TEXT NOT NULL,
            cik                  TEXT NOT NULL,
            acceptance_datetime  TEXT NOT NULL CHECK (acceptance_datetime {_TS}),
            local_date           TEXT NOT NULL CHECK (local_date {_DATE}),
            timing               TEXT NOT NULL CHECK (timing IN ('pre-open', 'intraday', 'post-close', 'non-session-day')),
            reaction_session     TEXT NOT NULL CHECK (reaction_session {_DATE}),
            rule_version         TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_universe_membership": f"""
        CREATE TABLE IF NOT EXISTS rs_universe_membership (
            id            INTEGER PRIMARY KEY,
            as_of_date    TEXT NOT NULL CHECK (as_of_date {_DATE}),
            security_key  TEXT NOT NULL,
            cik           TEXT,
            symbol        TEXT,
            rule_version  TEXT NOT NULL,
            member        INTEGER NOT NULL CHECK (member IN (0, 1)),
            reason        TEXT NOT NULL,
            inputs        TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_ingestion_runs": f"""
        CREATE TABLE IF NOT EXISTS rs_ingestion_runs (
            id         INTEGER PRIMARY KEY,
            run_id     TEXT NOT NULL,
            event      TEXT NOT NULL CHECK (event IN ('started', 'finished', 'stopped', 'failed')),
            at         TEXT NOT NULL CHECK (at {_TS}),
            source     TEXT NOT NULL,
            parameters TEXT NOT NULL DEFAULT '{{}}',
            counts     TEXT NOT NULL DEFAULT '{{}}',
            detail     TEXT,
            UNIQUE (run_id, event)
        )""",
    "rs_ingestion_checkpoints": f"""
        CREATE TABLE IF NOT EXISTS rs_ingestion_checkpoints (
            id        INTEGER PRIMARY KEY,
            source    TEXT NOT NULL,
            scope_key TEXT NOT NULL,
            state     TEXT NOT NULL CHECK (state IN ('in-progress', 'done', 'stopped', 'failed')),
            cursor    TEXT,
            counts    TEXT NOT NULL DEFAULT '{{}}',
            at        TEXT NOT NULL CHECK (at {_TS}),
            run_id    TEXT NOT NULL
        )""",
    "rs_data_quality": f"""
        CREATE TABLE IF NOT EXISTS rs_data_quality (
            id             INTEGER PRIMARY KEY,
            report_version TEXT NOT NULL,
            report_id      TEXT NOT NULL,
            check_name     TEXT NOT NULL,
            scope          TEXT NOT NULL,
            value          REAL,
            detail         TEXT NOT NULL DEFAULT '{{}}',
            at             TEXT NOT NULL CHECK (at {_TS}),
            UNIQUE (report_id, check_name, scope)
        )""",
}

INDEXES = (
    "CREATE INDEX IF NOT EXISTS rs_securities_key ON rs_securities(security_key, knowable_at)",
    "CREATE INDEX IF NOT EXISTS rs_securities_cik ON rs_securities(cik)",
    "CREATE INDEX IF NOT EXISTS rs_symbol_history_symbol ON rs_symbol_history(symbol, knowable_at)",
    "CREATE INDEX IF NOT EXISTS rs_bars_daily_symbol ON rs_bars_daily(symbol, session_date, knowable_at)",
    "CREATE INDEX IF NOT EXISTS rs_bars_daily_key ON rs_bars_daily(security_key, session_date)",
    "CREATE INDEX IF NOT EXISTS rs_corporate_actions_symbol ON rs_corporate_actions(symbol, ex_date)",
    "CREATE INDEX IF NOT EXISTS rs_filings_8k_accession ON rs_filings_8k(accession)",
    "CREATE INDEX IF NOT EXISTS rs_filings_8k_cik ON rs_filings_8k(cik, acceptance_datetime)",
    "CREATE INDEX IF NOT EXISTS rs_filing_items_accession ON rs_filing_items(accession)",
    "CREATE INDEX IF NOT EXISTS rs_news_headlines_id ON rs_news_headlines(benzinga_id)",
    "CREATE INDEX IF NOT EXISTS rs_news_headlines_created ON rs_news_headlines(created_at)",
    "CREATE INDEX IF NOT EXISTS rs_earnings_events_cik ON rs_earnings_events(cik, acceptance_datetime)",
    "CREATE INDEX IF NOT EXISTS rs_universe_membership_date ON rs_universe_membership(as_of_date, rule_version)",
    "CREATE INDEX IF NOT EXISTS rs_ingestion_checkpoints_scope ON rs_ingestion_checkpoints(source, scope_key, id)",
)

#: The fact tables (every one carries source / fetched_at / knowable_at / fact_hash).
FACT_TABLES = ("rs_securities", "rs_symbol_history", "rs_bars_daily", "rs_corporate_actions",
               "rs_filings_8k", "rs_filing_items", "rs_news_headlines", "rs_earnings_events",
               "rs_universe_membership")


def _append_only_triggers(table: str):
    message = f"{SCHEMA_VERSION}: {table} is append-only"
    return (
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table} "
        f"BEGIN SELECT RAISE(ABORT, '{message}'); END",
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table} "
        f"BEGIN SELECT RAISE(ABORT, '{message}'); END",
    )


def ddl_statements():
    statements = list(TABLES.values()) + list(INDEXES)
    for table in TABLES:
        statements.extend(_append_only_triggers(table))
    return statements


def has_marker(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
                       (MARKER_TABLE,)).fetchone()
    if not row:
        return False
    marker = conn.execute(f"SELECT value FROM {MARKER_TABLE} WHERE key = ?", (MARKER_KEY,)).fetchone()
    return bool(marker) and marker[0] == MARKER_VALUE
