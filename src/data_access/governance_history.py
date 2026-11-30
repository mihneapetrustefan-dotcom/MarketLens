"""
src/data_access/governance_history.py
------------------------------------------
Append-only revision log for governance and audit records (Mission M03,
WP-2, QB-196).

Several governance/history tables were written with INSERT OR REPLACE:
re-declaring an autoresearch window, re-evaluating a risk anchor, re-saving
an identity change. Each replaced the earlier record with no trace. Their
writers now keep the earlier record:

* audit tables whose ids already include a timestamp
  (`autoresearch_audit`, `challenger_audit`, `paper_control_actions`) are
  written with INSERT ... ON CONFLICT DO NOTHING -- a duplicate id can never
  erase a row;
* records that legitimately get a NEW current version (a risk decision
  re-evaluated with different inputs, a window upgraded to `protected`)
  append the PREVIOUS version here, in `governance_revisions`, before the
  current row changes.

`governance_revisions` is never updated or deleted. It is created by the
writers on their write path only.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def initialize_governance_history_schema(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS governance_revisions (
            table_name    TEXT NOT NULL,
            row_key       TEXT NOT NULL,
            revision      INTEGER NOT NULL,
            previous_json TEXT NOT NULL,
            current_json  TEXT,
            reason        TEXT NOT NULL,
            recorded_at   TEXT NOT NULL,
            PRIMARY KEY (table_name, row_key, revision)
        )
    """)


def row_as_dict(conn: sqlite3.Connection, table: str, where: str, params) -> Optional[Dict[str, Any]]:
    cursor = conn.execute(f"SELECT * FROM {table} WHERE {where}", params)
    row = cursor.fetchone()
    if row is None:
        return None
    return dict(zip([d[0] for d in cursor.description], row))


def record_revision(conn: sqlite3.Connection, table: str, row_key: str,
                    previous: Dict[str, Any], current: Optional[Dict[str, Any]], reason: str,
                    at: Optional[str] = None) -> int:
    """Append the previous version of one governance record. No commit."""
    initialize_governance_history_schema(conn)
    revision = conn.execute(
        "SELECT COALESCE(MAX(revision), 0) + 1 FROM governance_revisions "
        "WHERE table_name = ? AND row_key = ?", (table, row_key)).fetchone()[0]
    conn.execute("INSERT INTO governance_revisions VALUES (?,?,?,?,?,?,?)",
                 (table, row_key, revision, json.dumps(previous, sort_keys=True, default=str),
                  json.dumps(current, sort_keys=True, default=str) if current is not None else None,
                  reason, at or datetime.now(timezone.utc).isoformat()))
    return revision
