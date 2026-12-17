"""
src/research_store/schema_v3.py
-------------------------------
`research-store-v3` (M10A2): an ADDITIVE migration, like `research-store-v2`.

* New tables only: no ALTER, no new column on a v1 or v2 table. The raw facts of the backfill steps allowed on
  `main` (M09 8-K tables; `rs_sec_filing_index`, `rs_listing_events`; `rs_corporate_actions_v2`) are read by
  the v3 code and never rewritten (mission prompt §4.3).
* Idempotent (`CREATE ... IF NOT EXISTS`, `INSERT OR IGNORE`); every new table is append-only (triggers).
* `rs_store_meta` gains the key `schema_v3` = `research-store-v3`.

Tables:
  rs_sec_cover_facts_v2      `dei-cover-v2` rows (one `filing` row per parsed filing, its `class` and `unaligned`
                             rows); replaces the `dei-cover-v1` table for the v3 master (the v1 rows stay, unread
                             by v3).
  rs_security_master_v3      `security-master-v3` segments (versioned rows in the strict family, final rows in
                             the static-reference family).
  rs_listing_attributes_v3   the symbol and exchange history inside each segment (versioned like the master).
  rs_bars_daily_v3           `bars-window-v2` series: one series per (segment, symbol run), scope `bars-v3-segment`.
  rs_bar_validation_v2       `bar-validation-v2` outcome per segment series and build.
  rs_universe_v3_members / rs_universe_v3_counts   `universe-v3` members and per-reason counts, by family.
"""

from __future__ import annotations

import sqlite3

from src.research_store.schema import _DATE, _FACT, _TS

SCHEMA_V3_VERSION = "research-store-v3"
SCHEMA_V3_KEY = "schema_v3"
BARS_V3_SCOPE = "bars-v3-segment"
FAMILIES = ("strict", "static-reference")

TABLES_V3 = {
    "rs_sec_cover_facts_v2": f"""
        CREATE TABLE IF NOT EXISTS rs_sec_cover_facts_v2 (
            id                     INTEGER PRIMARY KEY,
            cik                    TEXT NOT NULL,
            accession              TEXT NOT NULL,
            form                   TEXT NOT NULL,
            filed_date             TEXT NOT NULL CHECK (filed_date {_DATE}),
            acceptance_datetime    TEXT CHECK (acceptance_datetime IS NULL OR acceptance_datetime {_TS}),
            row_kind               TEXT NOT NULL CHECK (row_kind IN ('filing', 'class', 'unaligned')),
            context_ref            TEXT,
            class_member           TEXT,
            alignment              TEXT CHECK (alignment IS NULL OR alignment IN ('context-member', 'context-default',
                                       'single-class', 'unaligned', 'other-entity')),
            class_title_raw        TEXT,
            class_12g_title_raw    TEXT,
            symbol_raw             TEXT,
            exchange_raw           TEXT,
            exchange               TEXT,
            no_trading_symbol_flag INTEGER CHECK (no_trading_symbol_flag IS NULL OR no_trading_symbol_flag IN (0, 1)),
            cover_state            TEXT NOT NULL CHECK (cover_state IN ('classes', 'no-12b', 'unaligned-only', 'none')),
            parse_source           TEXT NOT NULL CHECK (parse_source IN ('xbrl-instance', 'ixbrl-primary', 'none')),
            parser_version         TEXT NOT NULL,
            {_FACT},
            CHECK (acceptance_datetime IS NULL OR knowable_at >= acceptance_datetime)
        )""",
    "rs_security_master_v3": f"""
        CREATE TABLE IF NOT EXISTS rs_security_master_v3 (
            id               INTEGER PRIMARY KEY,
            build_id         TEXT NOT NULL,
            family           TEXT NOT NULL CHECK (family IN ('strict', 'static-reference')),
            build_cutoff     TEXT NOT NULL CHECK (build_cutoff {_TS}),
            evidence_cutoff  TEXT NOT NULL CHECK (evidence_cutoff {_TS}),
            rule_version     TEXT NOT NULL,
            security_id      TEXT NOT NULL,
            cik              TEXT NOT NULL,
            class_key        TEXT NOT NULL,
            class_kind       TEXT NOT NULL,
            segment_no       INTEGER NOT NULL CHECK (segment_no >= 1),
            listed_from      TEXT CHECK (listed_from IS NULL OR listed_from {_DATE}),
            listed_to        TEXT CHECK (listed_to IS NULL OR listed_to {_DATE}),
            open_basis       TEXT NOT NULL,
            open_accession   TEXT NOT NULL,
            open_known_asof  TEXT NOT NULL CHECK (open_known_asof {_TS}),
            status           TEXT NOT NULL CHECK (status IN ('open', 'closed', 'closure_unconfirmed_sealed')),
            close_rule       TEXT,
            close_dating     TEXT,
            close_accession  TEXT,
            close_known_asof TEXT CHECK (close_known_asof IS NULL OR close_known_asof {_TS}),
            company_name     TEXT,
            evidence         TEXT NOT NULL DEFAULT '{{}}',
            {_FACT}
        )""",
    "rs_listing_attributes_v3": f"""
        CREATE TABLE IF NOT EXISTS rs_listing_attributes_v3 (
            id                 INTEGER PRIMARY KEY,
            build_id           TEXT NOT NULL,
            family             TEXT NOT NULL CHECK (family IN ('strict', 'static-reference')),
            security_id        TEXT NOT NULL,
            attribute          TEXT NOT NULL CHECK (attribute IN ('symbol', 'exchange')),
            value              TEXT NOT NULL,
            valid_from         TEXT CHECK (valid_from IS NULL OR valid_from {_DATE}),
            valid_to           TEXT CHECK (valid_to IS NULL OR valid_to {_DATE}),
            last_seen          TEXT CHECK (last_seen IS NULL OR last_seen {_DATE}),
            evidence_accession TEXT NOT NULL,
            rule_version       TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_bars_daily_v3": f"""
        CREATE TABLE IF NOT EXISTS rs_bars_daily_v3 (
            id           INTEGER PRIMARY KEY,
            security_id  TEXT NOT NULL,
            symbol       TEXT NOT NULL,
            asof_date    TEXT NOT NULL CHECK (asof_date {_DATE}),
            window_from  TEXT NOT NULL CHECK (window_from {_DATE}),
            window_to    TEXT NOT NULL CHECK (window_to {_DATE}),
            window_rule  TEXT NOT NULL,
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
            scope        TEXT NOT NULL CHECK (scope = '{BARS_V3_SCOPE}'),
            vintage      TEXT NOT NULL CHECK (vintage {_DATE}),
            {_FACT},
            CHECK (window_from <= window_to)
        )""",
    "rs_bar_validation_v2": f"""
        CREATE TABLE IF NOT EXISTS rs_bar_validation_v2 (
            id                 INTEGER PRIMARY KEY,
            build_id           TEXT NOT NULL,
            security_id        TEXT NOT NULL,
            rule_version       TEXT NOT NULL,
            outcome            TEXT NOT NULL CHECK (outcome IN ('pass', 'fail', 'no-bars')),
            first_fail_session TEXT CHECK (first_fail_session IS NULL OR first_fail_session {_DATE}),
            first_fail_reason  TEXT,
            reasons            TEXT NOT NULL DEFAULT '{{}}',
            checked_through    TEXT CHECK (checked_through IS NULL OR checked_through {_DATE}),
            {_FACT}
        )""",
    "rs_universe_v3_members": f"""
        CREATE TABLE IF NOT EXISTS rs_universe_v3_members (
            id           INTEGER PRIMARY KEY,
            as_of_date   TEXT NOT NULL CHECK (as_of_date {_DATE}),
            security_id  TEXT NOT NULL,
            rule_version TEXT NOT NULL,
            family       TEXT NOT NULL CHECK (family IN ('strict', 'static-reference')),
            family_label TEXT NOT NULL CHECK (family_label IN ('primary', 'secondary')),
            build_id     TEXT NOT NULL,
            cik          TEXT,
            class_key    TEXT,
            symbol       TEXT,
            exchange     TEXT,
            inputs       TEXT NOT NULL,
            {_FACT}
        )""",
    "rs_universe_v3_counts": f"""
        CREATE TABLE IF NOT EXISTS rs_universe_v3_counts (
            id           INTEGER PRIMARY KEY,
            as_of_date   TEXT NOT NULL CHECK (as_of_date {_DATE}),
            rule_version TEXT NOT NULL,
            family       TEXT NOT NULL CHECK (family IN ('strict', 'static-reference')),
            build_id     TEXT NOT NULL,
            reason       TEXT NOT NULL,
            count        INTEGER NOT NULL CHECK (count >= 0),
            {_FACT}
        )""",
}

INDEXES_V3 = (
    "CREATE INDEX IF NOT EXISTS rs_sec_cover_facts_v2_cik ON rs_sec_cover_facts_v2(cik, knowable_at)",
    "CREATE INDEX IF NOT EXISTS rs_sec_cover_facts_v2_acc ON rs_sec_cover_facts_v2(accession)",
    "CREATE INDEX IF NOT EXISTS rs_security_master_v3_build ON rs_security_master_v3(build_id, security_id)",
    "CREATE INDEX IF NOT EXISTS rs_listing_attributes_v3_build ON rs_listing_attributes_v3(build_id, security_id)",
    "CREATE INDEX IF NOT EXISTS rs_bars_daily_v3_sec ON rs_bars_daily_v3(security_id, session_date, knowable_at)",
    "CREATE INDEX IF NOT EXISTS rs_bar_validation_v2_build ON rs_bar_validation_v2(build_id, security_id)",
    "CREATE INDEX IF NOT EXISTS rs_universe_v3_members_date ON rs_universe_v3_members(as_of_date, rule_version, family)",
    "CREATE INDEX IF NOT EXISTS rs_universe_v3_counts_date ON rs_universe_v3_counts(as_of_date, rule_version, family)",
)

FACT_TABLES_V3 = tuple(TABLES_V3)


def _append_only_triggers(table: str):
    message = f"{SCHEMA_V3_VERSION}: {table} is append-only"
    return (
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table} "
        f"BEGIN SELECT RAISE(ABORT, '{message}'); END",
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table} "
        f"BEGIN SELECT RAISE(ABORT, '{message}'); END",
    )


def ddl_statements_v3():
    statements = list(TABLES_V3.values()) + list(INDEXES_V3)
    for table in TABLES_V3:
        statements.extend(_append_only_triggers(table))
    return statements


def has_v3(conn: sqlite3.Connection) -> bool:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='rs_store_meta'").fetchone():
        return False
    row = conn.execute("SELECT value FROM rs_store_meta WHERE key = ?", (SCHEMA_V3_KEY,)).fetchone()
    return bool(row) and row[0] == SCHEMA_V3_VERSION


__all__ = ["SCHEMA_V3_VERSION", "SCHEMA_V3_KEY", "TABLES_V3", "FACT_TABLES_V3", "ddl_statements_v3", "has_v3",
           "BARS_V3_SCOPE", "FAMILIES"]
