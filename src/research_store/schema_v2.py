"""
src/research_store/schema_v2.py
-------------------------------
`research-store-v2` (M10A, A1): an ADDITIVE migration of the research store.

* New tables only (no ALTER, no new column on a v1 table): every v1 table and row stays
  valid and readable by the M09 code, unchanged.
* Idempotent: `CREATE ... IF NOT EXISTS` and `INSERT OR IGNORE`; running it twice is a
  no-op (tested on a v1 fixture store).
* Every new table is append-only (BEFORE UPDATE / BEFORE DELETE triggers abort), like v1.
* `rs_store_meta` keeps its v1 `schema_version` row (append-only); the migration adds
  the key `schema_v2` = `research-store-v2`.
* M09 bars (`rs_bars_daily`) were fetched without a per-security `asof`: they are
  `bars-v1-unscoped` BY DEFINITION, whenever written (the M09 connector never sends
  `asof`). The migration records a mark row (`rs_bars_scope_marks`) with the count and
  the highest id at migration time; `event-study-v2` and `backtest-v2` read only
  `rs_bars_daily_v2` (scope `bars-v2-asof`) and refuse anything else.
* M09 SEC 8-K rows (`rs_filings_8k`, `rs_filing_items`, `rs_earnings_events`) are used
  as they are, whenever they were written (an owner run with the M09 code before the
  M10A merge included): they are never re-fetched.

Table names are documented in docs/quanonic/research/RESEARCH_STORE_DESIGN.md (section 8).
"""

from __future__ import annotations

import sqlite3

from src.research_store.holdout import HOLDOUT_END, HOLDOUT_START, SEAL_VERSION
from src.research_store.schema import _DATE, _FACT, _TS

SCHEMA_V2_VERSION = "research-store-v2"
SCHEMA_V2_KEY = "schema_v2"
BARS_V1_SCOPE = "bars-v1-unscoped"
BARS_V2_SCOPE = "bars-v2-asof"
BARS_SCOPE_RULE = "bars-scope-v1"

TABLES_V2 = {
    # --- SEC: listing forms, reporting filings, cover-page (dei) facts --------------------------
    "rs_listing_events": f"""
        CREATE TABLE IF NOT EXISTS rs_listing_events (
            id                  INTEGER PRIMARY KEY,
            cik                 TEXT NOT NULL,
            accession           TEXT NOT NULL,
            form                TEXT NOT NULL,
            event_kind          TEXT NOT NULL CHECK (event_kind IN ('listing-start', 'listing-certification',
                                    'delisting', 'registration-termination', 'delisting-notice')),
            role                TEXT NOT NULL CHECK (role IN ('subject', 'filer', 'exchange')),
            exchange            TEXT,
            exchange_basis      TEXT,
            filed_date          TEXT NOT NULL CHECK (filed_date {_DATE}),
            effective_date      TEXT NOT NULL CHECK (effective_date {_DATE}),
            effective_rule      TEXT NOT NULL,
            acceptance_datetime TEXT CHECK (acceptance_datetime IS NULL OR acceptance_datetime {_TS}),
            knowable_basis      TEXT NOT NULL,
            company_name        TEXT,
            {_FACT},
            CHECK (acceptance_datetime IS NULL OR knowable_at >= acceptance_datetime)
        )""",
    "rs_sec_filing_index": f"""
        CREATE TABLE IF NOT EXISTS rs_sec_filing_index (
            id                  INTEGER PRIMARY KEY,
            cik                 TEXT NOT NULL,
            accession           TEXT NOT NULL,
            form                TEXT NOT NULL,
            filed_date          TEXT NOT NULL CHECK (filed_date {_DATE}),
            report_date         TEXT CHECK (report_date IS NULL OR report_date {_DATE}),
            acceptance_datetime TEXT CHECK (acceptance_datetime IS NULL OR acceptance_datetime {_TS}),
            primary_document    TEXT,
            file_number         TEXT,
            items               TEXT,
            knowable_basis      TEXT NOT NULL,
            company_name        TEXT,
            {_FACT}
        )""",
    "rs_sec_cover_facts": f"""
        CREATE TABLE IF NOT EXISTS rs_sec_cover_facts (
            id             INTEGER PRIMARY KEY,
            cik            TEXT NOT NULL,
            accession      TEXT NOT NULL,
            form           TEXT NOT NULL,
            class_title    TEXT,
            trading_symbol TEXT,
            exchange_name  TEXT,
            exchange       TEXT,
            parse_source   TEXT NOT NULL,
            rule_version   TEXT NOT NULL,
            {_FACT}
        )""",
    # --- security master v2 and ticker intervals -----------------------------------------------
    "rs_security_master_v2": f"""
        CREATE TABLE IF NOT EXISTS rs_security_master_v2 (
            id             INTEGER PRIMARY KEY,
            build_id       TEXT NOT NULL,
            build_mode     TEXT NOT NULL CHECK (build_mode IN ('strict', 'static-reference')),
            build_cutoff   TEXT NOT NULL CHECK (build_cutoff {_TS}),
            rule_version   TEXT NOT NULL,
            security_id    TEXT NOT NULL,
            cik            TEXT NOT NULL,
            class_key      TEXT NOT NULL,
            listed_from    TEXT CHECK (listed_from IS NULL OR listed_from {_DATE}),
            listed_to      TEXT CHECK (listed_to IS NULL OR listed_to {_DATE}),
            start_basis    TEXT NOT NULL,
            end_basis      TEXT,
            exchange       TEXT,
            exchange_basis TEXT NOT NULL,
            security_type  TEXT NOT NULL,
            type_basis     TEXT NOT NULL,
            company_name   TEXT,
            evidence       TEXT NOT NULL DEFAULT '{{}}',
            {_FACT}
        )""",
    "rs_ticker_intervals_v2": f"""
        CREATE TABLE IF NOT EXISTS rs_ticker_intervals_v2 (
            id           INTEGER PRIMARY KEY,
            build_id     TEXT NOT NULL,
            security_id  TEXT NOT NULL,
            symbol       TEXT NOT NULL,
            valid_from   TEXT CHECK (valid_from IS NULL OR valid_from {_DATE}),
            valid_to     TEXT CHECK (valid_to IS NULL OR valid_to {_DATE}),
            asof_date    TEXT CHECK (asof_date IS NULL OR asof_date {_DATE}),
            link_source  TEXT NOT NULL,
            confidence   TEXT NOT NULL CHECK (confidence IN ('sec-tagged', 'vendor-asof', 'name-match',
                                                             'unresolved')),
            rule_version TEXT NOT NULL,
            evidence     TEXT NOT NULL DEFAULT '{{}}',
            {_FACT}
        )""",
    # --- vendor data v2 ----------------------------------------------------------------------
    "rs_corporate_actions_v2": f"""
        CREATE TABLE IF NOT EXISTS rs_corporate_actions_v2 (
            id               INTEGER PRIMARY KEY,
            action_type      TEXT NOT NULL,
            vendor_action_id TEXT,
            symbol           TEXT NOT NULL,
            other_symbol     TEXT,
            security_id      TEXT,
            effective_date   TEXT NOT NULL CHECK (effective_date {_DATE}),
            effective_field  TEXT NOT NULL,
            process_date     TEXT CHECK (process_date IS NULL OR process_date {_DATE}),
            details          TEXT NOT NULL,
            knowable_basis   TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_bars_daily_v2": f"""
        CREATE TABLE IF NOT EXISTS rs_bars_daily_v2 (
            id           INTEGER PRIMARY KEY,
            security_id  TEXT NOT NULL,
            symbol       TEXT NOT NULL,
            asof_date    TEXT NOT NULL CHECK (asof_date {_DATE}),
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
            scope        TEXT NOT NULL CHECK (scope = '{BARS_V2_SCOPE}'),
            vintage      TEXT NOT NULL CHECK (vintage {_DATE}),
            {_FACT}
        )""",
    "rs_bars_minute": f"""
        CREATE TABLE IF NOT EXISTS rs_bars_minute (
            id           INTEGER PRIMARY KEY,
            security_id  TEXT NOT NULL,
            symbol       TEXT NOT NULL,
            asof_date    TEXT NOT NULL CHECK (asof_date {_DATE}),
            session_date TEXT NOT NULL CHECK (session_date {_DATE}),
            minute_utc   TEXT NOT NULL CHECK (minute_utc {_TS}),
            open         REAL NOT NULL,
            high         REAL NOT NULL,
            low          REAL NOT NULL,
            close        REAL NOT NULL,
            volume       REAL NOT NULL,
            trade_count  INTEGER,
            vwap         REAL,
            feed         TEXT NOT NULL,
            adjustment   TEXT NOT NULL CHECK (adjustment = 'raw'),
            {_FACT}
        )""",
    "rs_bar_validation": f"""
        CREATE TABLE IF NOT EXISTS rs_bar_validation (
            id           INTEGER PRIMARY KEY,
            security_id  TEXT NOT NULL,
            symbol       TEXT NOT NULL,
            asof_date    TEXT,
            check_name   TEXT NOT NULL,
            outcome      TEXT NOT NULL CHECK (outcome IN ('ok', 'mismatch')),
            detail       TEXT NOT NULL DEFAULT '{{}}',
            rule_version TEXT NOT NULL,
            at           TEXT NOT NULL CHECK (at {_TS}),
            run_id       TEXT
        )""",
    # --- E6 subtypes: extracted fields only, never the document text ----------------------------
    "rs_filing_documents": f"""
        CREATE TABLE IF NOT EXISTS rs_filing_documents (
            id            INTEGER PRIMARY KEY,
            accession     TEXT NOT NULL,
            cik           TEXT NOT NULL,
            item_code     TEXT NOT NULL,
            document_name TEXT,
            rule_version  TEXT NOT NULL,
            subtype       TEXT NOT NULL,
            fields        TEXT NOT NULL DEFAULT '{{}}',
            matched_rules TEXT NOT NULL DEFAULT '[]',
            document_sha256 TEXT,
            {_FACT}
        )""",
    # --- universe-v2 (O-M09-17: members plus per-reason counts) --------------------------------
    "rs_universe_v2_members": f"""
        CREATE TABLE IF NOT EXISTS rs_universe_v2_members (
            id           INTEGER PRIMARY KEY,
            as_of_date   TEXT NOT NULL CHECK (as_of_date {_DATE}),
            security_id  TEXT NOT NULL,
            rule_version TEXT NOT NULL,
            mode         TEXT NOT NULL CHECK (mode IN ('strict', 'static-reference')),
            build_id     TEXT NOT NULL,
            cik          TEXT,
            symbol       TEXT,
            inputs       TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_universe_v2_counts": f"""
        CREATE TABLE IF NOT EXISTS rs_universe_v2_counts (
            id           INTEGER PRIMARY KEY,
            as_of_date   TEXT NOT NULL CHECK (as_of_date {_DATE}),
            rule_version TEXT NOT NULL,
            mode         TEXT NOT NULL CHECK (mode IN ('strict', 'static-reference')),
            build_id     TEXT NOT NULL,
            reason       TEXT NOT NULL,
            count        INTEGER NOT NULL CHECK (count >= 0),
            {_FACT}
        )""",
    # --- holdout seal, pre-registration and variant registry ------------------------------------
    "rs_holdout_seal": f"""
        CREATE TABLE IF NOT EXISTS rs_holdout_seal (
            seal_version TEXT PRIMARY KEY,
            start_date   TEXT NOT NULL CHECK (start_date {_DATE}),
            end_date     TEXT NOT NULL CHECK (end_date {_DATE}),
            sealed_at    TEXT NOT NULL CHECK (sealed_at {_TS})
        )""",
    "rs_unseal_log": f"""
        CREATE TABLE IF NOT EXISTS rs_unseal_log (
            id             INTEGER PRIMARY KEY,
            seal_version   TEXT NOT NULL,
            prereg_sha256  TEXT NOT NULL UNIQUE CHECK (length(prereg_sha256) = 64),
            unsealed_at    TEXT NOT NULL CHECK (unsealed_at {_TS}),
            acknowledgement TEXT NOT NULL,
            tool_version   TEXT NOT NULL
        )""",
    "rs_prereg_registry": f"""
        CREATE TABLE IF NOT EXISTS rs_prereg_registry (
            id             INTEGER PRIMARY KEY,
            prereg_sha256  TEXT NOT NULL UNIQUE CHECK (length(prereg_sha256) = 64),
            prereg_version TEXT NOT NULL,
            document_name  TEXT NOT NULL,
            recorded_at    TEXT NOT NULL CHECK (recorded_at {_TS})
        )""",
    "rs_variant_registry": f"""
        CREATE TABLE IF NOT EXISTS rs_variant_registry (
            id            INTEGER PRIMARY KEY,
            variant_key   TEXT NOT NULL UNIQUE,
            prereg_sha256 TEXT NOT NULL,
            engine        TEXT NOT NULL,
            family        TEXT NOT NULL CHECK (family IN ('primary-direction', 'primary-volatility',
                                                          'secondary', 'exploratory', 'sample')),
            hypothesis_id TEXT NOT NULL,
            spec          TEXT NOT NULL,
            run_kind      TEXT NOT NULL CHECK (run_kind IN ('development', 'holdout', 'sample')),
            registered_at TEXT NOT NULL CHECK (registered_at {_TS})
        )""",
    "rs_bars_scope_marks": f"""
        CREATE TABLE IF NOT EXISTS rs_bars_scope_marks (
            id           INTEGER PRIMARY KEY,
            table_name   TEXT NOT NULL,
            mark         TEXT NOT NULL,
            rule_version TEXT NOT NULL,
            max_id       INTEGER,
            row_count    INTEGER NOT NULL,
            marked_at    TEXT NOT NULL CHECK (marked_at {_TS}),
            UNIQUE (table_name, mark, rule_version)
        )""",
}

INDEXES_V2 = (
    "CREATE INDEX IF NOT EXISTS rs_listing_events_cik ON rs_listing_events(cik, effective_date)",
    "CREATE INDEX IF NOT EXISTS rs_listing_events_acc ON rs_listing_events(accession)",
    "CREATE INDEX IF NOT EXISTS rs_sec_filing_index_cik ON rs_sec_filing_index(cik, filed_date)",
    "CREATE INDEX IF NOT EXISTS rs_sec_filing_index_acc ON rs_sec_filing_index(accession)",
    "CREATE INDEX IF NOT EXISTS rs_sec_cover_facts_cik ON rs_sec_cover_facts(cik, knowable_at)",
    "CREATE INDEX IF NOT EXISTS rs_security_master_v2_build ON rs_security_master_v2(build_id, security_id)",
    "CREATE INDEX IF NOT EXISTS rs_ticker_intervals_v2_build ON rs_ticker_intervals_v2(build_id, security_id)",
    "CREATE INDEX IF NOT EXISTS rs_ticker_intervals_v2_symbol ON rs_ticker_intervals_v2(symbol)",
    "CREATE INDEX IF NOT EXISTS rs_corporate_actions_v2_symbol ON rs_corporate_actions_v2(symbol, effective_date)",
    "CREATE INDEX IF NOT EXISTS rs_corporate_actions_v2_other ON rs_corporate_actions_v2(other_symbol)",
    "CREATE INDEX IF NOT EXISTS rs_bars_daily_v2_sec ON rs_bars_daily_v2(security_id, session_date, knowable_at)",
    "CREATE INDEX IF NOT EXISTS rs_bars_minute_sec ON rs_bars_minute(security_id, session_date, minute_utc)",
    "CREATE INDEX IF NOT EXISTS rs_bar_validation_sec ON rs_bar_validation(security_id)",
    "CREATE INDEX IF NOT EXISTS rs_filing_documents_acc ON rs_filing_documents(accession, item_code)",
    "CREATE INDEX IF NOT EXISTS rs_universe_v2_members_date ON rs_universe_v2_members(as_of_date, rule_version, mode)",
    "CREATE INDEX IF NOT EXISTS rs_universe_v2_counts_date ON rs_universe_v2_counts(as_of_date, rule_version, mode)",
)

#: v2 fact tables: every one carries source / fetched_at / knowable_at / fact_hash.
FACT_TABLES_V2 = ("rs_listing_events", "rs_sec_filing_index", "rs_sec_cover_facts", "rs_security_master_v2",
                  "rs_ticker_intervals_v2", "rs_corporate_actions_v2", "rs_bars_daily_v2", "rs_bars_minute",
                  "rs_filing_documents", "rs_universe_v2_members", "rs_universe_v2_counts")


def _append_only_triggers(table: str):
    message = f"{SCHEMA_V2_VERSION}: {table} is append-only"
    return (
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table} "
        f"BEGIN SELECT RAISE(ABORT, '{message}'); END",
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table} "
        f"BEGIN SELECT RAISE(ABORT, '{message}'); END",
    )


def ddl_statements_v2():
    statements = list(TABLES_V2.values()) + list(INDEXES_V2)
    for table in TABLES_V2:
        statements.extend(_append_only_triggers(table))
    return statements


def has_v2(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM rs_store_meta WHERE key = ?", (SCHEMA_V2_KEY,)).fetchone() \
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='rs_store_meta'").fetchone() else None
    return bool(row) and row[0] == SCHEMA_V2_VERSION


__all__ = ["SCHEMA_V2_VERSION", "SCHEMA_V2_KEY", "TABLES_V2", "FACT_TABLES_V2", "ddl_statements_v2", "has_v2",
           "BARS_V1_SCOPE", "BARS_V2_SCOPE", "BARS_SCOPE_RULE", "SEAL_VERSION", "HOLDOUT_START", "HOLDOUT_END"]
