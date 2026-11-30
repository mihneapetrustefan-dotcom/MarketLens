"""
src/data_access/execution_safety_schema.py
-------------------------------------------------
Additive tables of the Mission M02 safety perimeter (WP-1). New tables
only: no ALTER of an existing table, no DROP, no rebuild, no UPDATE of
history. Every writer creates them only on an `--apply` path, so a dry
run never runs this DDL.

  risk_decision_consumption    an approved risk decision authorises ONE
                               order per instrument (QB-156)
  broker_session_verifications the broker-reported account type of every
                               order-capable session (QB-159); the account
                               id is stored MASKED
  loss_limit_snapshots         start-of-day / start-of-week paper equity
                               the loss limit is measured against (G11)
  loss_limit_events            every trip and every release of the
                               automatic loss limit, append-only (G11)

Rollback is ignoring the tables: no pre-existing reader depends on them.
"""

import sqlite3

M02_SAFETY_SCHEMA_VERSION = "m02-safety-v1"


def initialize_execution_safety_schema(conn: sqlite3.Connection) -> None:
    """Create the M02 tables if absent. Call only on an --apply path."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS risk_decision_consumption (
            decision_id    TEXT NOT NULL,
            instrument_id  TEXT NOT NULL,
            intent_id      TEXT NOT NULL,
            account_id     TEXT,
            actor          TEXT NOT NULL DEFAULT '',
            consumed_at    TEXT NOT NULL,
            UNIQUE (decision_id, instrument_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS broker_session_verifications (
            verification_id  TEXT PRIMARY KEY,
            broker_id        TEXT NOT NULL,
            account_masked   TEXT NOT NULL,
            verified         INTEGER NOT NULL,
            method           TEXT NOT NULL,
            detail           TEXT NOT NULL DEFAULT '',
            verified_at      TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS loss_limit_snapshots (
            snapshot_id    TEXT PRIMARY KEY,
            account_id     TEXT NOT NULL,
            period         TEXT NOT NULL,          -- 'day' | 'week'
            period_start   TEXT NOT NULL,          -- UTC boundary
            equity         REAL NOT NULL,
            currency       TEXT NOT NULL,
            source         TEXT NOT NULL,
            recorded_at    TEXT NOT NULL,
            UNIQUE (account_id, period, period_start)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS loss_limit_events (
            event_id       TEXT PRIMARY KEY,
            account_id     TEXT NOT NULL,
            event          TEXT NOT NULL,          -- 'trip' | 'release'
            reason         TEXT NOT NULL,          -- loss_limit_daily | loss_limit_weekly | operator text
            measured_loss  REAL,
            limit_value    REAL,
            baseline       REAL,
            actor          TEXT NOT NULL DEFAULT '',
            occurred_at    TEXT NOT NULL
        )
    """)
    conn.commit()


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (name,)).fetchone() is not None
