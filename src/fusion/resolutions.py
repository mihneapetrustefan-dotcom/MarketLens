"""
src/fusion/resolutions.py
-----------------------------
Contradiction identity, resolution history and the `corroboration-v2`
derivation (Mission M03, WP-2: QB-044, QB-046, QB-054).

WHY THIS EXISTS
---------------
FusionEngine mints `contradiction_id` with uuid4 and starts from an empty
state every run, so `fuse_events.persist` appended a fresh duplicate set of
contradictions on every scheduled run (QB-044), and a human resolution could
never be recorded or survive (QB-046).

* `stable_contradiction_id` derives the id from what the contradiction IS:
  (persisted canonical id, type, field, report a, report b). Re-running
  writes the same id; `fuse_events` inserts with ON CONFLICT DO NOTHING, so
  the first detection time is kept.
* `fusion_contradiction_resolutions` is APPEND-ONLY. A resolution (or a
  re-opening) is a new row; the latest row per contradiction is its state.
* `corroboration-v2` is the v1 state recipe with RESOLVED contradictions
  filtered out. It is stored BESIDE v1 in `canonical_event_corroboration`
  (one row per canonical event and derivation version); the v1 column
  `canonical_events.corroboration_state` is never changed by it. Readers
  select a version explicitly; promotion is an owner decision (OG-1).
* `fusion_contradictions_dedup_v1` is a VIEW over the legacy table: one row
  per distinct contradiction, with the number of duplicate rows. Existing
  rows are never deleted.

`fusion_timeline` is not touched (owner decision D5).

SAFE TO RUN REPEATEDLY: CREATE TABLE / INDEX / VIEW IF NOT EXISTS only;
callers create it only on their --apply path (or on a dry run's in-memory
copy).
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from typing import Dict, Iterable, Optional

CORROBORATION_V2 = "corroboration-v2"


def stable_contradiction_id(canonical_event_id: Optional[str], contradiction_type: str,
                            field_name: Optional[str], report_id_a: Optional[str],
                            report_id_b: Optional[str]) -> str:
    """Deterministic id of one contradiction (QB-044)."""
    key = "|".join([canonical_event_id or "", contradiction_type or "", field_name or "",
                    report_id_a or "", report_id_b or ""])
    return f"con-{hashlib.sha1(key.encode('utf-8')).hexdigest()[:20]}"


def initialize_resolution_schema(conn: sqlite3.Connection) -> None:
    """Additive tables and the de-dup view. Idempotent; no commit."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fusion_contradiction_resolutions (
            resolution_id     TEXT PRIMARY KEY,
            contradiction_id  TEXT NOT NULL,
            -- 1 = resolved, 0 = re-opened. The LATEST row is the state.
            resolved          INTEGER NOT NULL CHECK (resolved IN (0, 1)),
            note              TEXT NOT NULL DEFAULT '',
            resolved_by       TEXT NOT NULL,
            recorded_at       TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_fcr_contradiction "
                 "ON fusion_contradiction_resolutions(contradiction_id, recorded_at)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS canonical_event_corroboration (
            canonical_event_id        TEXT NOT NULL,
            derivation_version        TEXT NOT NULL,
            corroboration_state       TEXT NOT NULL,
            unresolved_contradictions INTEGER NOT NULL DEFAULT 0,
            resolved_contradictions   INTEGER NOT NULL DEFAULT 0,
            first_computed_at         TEXT NOT NULL,
            last_changed_at           TEXT NOT NULL,
            PRIMARY KEY (canonical_event_id, derivation_version)
        )
    """)
    conn.execute("""
        CREATE VIEW IF NOT EXISTS fusion_contradictions_dedup_v1 AS
        SELECT canonical_event_id, contradiction_type, field_name, description,
               MIN(detected_at)        AS first_detected_at,
               MAX(detected_at)        AS last_detected_at,
               COUNT(*)                AS stored_rows,
               MIN(contradiction_id)   AS representative_id
        FROM fusion_contradictions
        GROUP BY canonical_event_id, contradiction_type, COALESCE(field_name, ''),
                 COALESCE(description, '')
    """)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_resolution(conn: sqlite3.Connection, contradiction_id: str, *, resolved: bool,
                      resolved_by: str, note: str = "", at: Optional[str] = None) -> str:
    """Append one resolution (or re-opening). Never updates or deletes. No commit."""
    if not resolved_by:
        raise ValueError("a resolution needs a named resolver")
    initialize_resolution_schema(conn)
    recorded_at = at or _now()
    sequence = conn.execute("SELECT COUNT(*) FROM fusion_contradiction_resolutions "
                            "WHERE contradiction_id = ?", (contradiction_id,)).fetchone()[0]
    resolution_id = "res-" + hashlib.sha1(
        f"{contradiction_id}|{sequence}|{recorded_at}".encode("utf-8")).hexdigest()[:20]
    conn.execute("INSERT INTO fusion_contradiction_resolutions "
                 "(resolution_id, contradiction_id, resolved, note, resolved_by, recorded_at) "
                 "VALUES (?,?,?,?,?,?)",
                 (resolution_id, contradiction_id, int(bool(resolved)), note, resolved_by, recorded_at))
    return resolution_id


def resolution_states(conn: sqlite3.Connection,
                      contradiction_ids: Optional[Iterable[str]] = None) -> Dict[str, bool]:
    """Latest resolution state per contradiction id (absent = never resolved)."""
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                          "AND name='fusion_contradiction_resolutions'").fetchone()
    if not exists:
        return {}
    states: Dict[str, bool] = {}
    for cid, resolved in conn.execute(
            "SELECT contradiction_id, resolved FROM fusion_contradiction_resolutions "
            "ORDER BY recorded_at, resolution_id"):
        states[cid] = bool(resolved)
    if contradiction_ids is not None:
        wanted = set(contradiction_ids)
        states = {k: v for k, v in states.items() if k in wanted}
    return states


def store_corroboration(conn: sqlite3.Connection, canonical_event_id: str, state: str,
                        unresolved: int, resolved: int,
                        derivation_version: str = CORROBORATION_V2,
                        at: Optional[str] = None) -> bool:
    """
    Upsert the derived state of one canonical event under one version.
    Unchanged -> nothing written (a re-run is a no-op). Returns True when a
    row was written. No commit.
    """
    stored = conn.execute(
        "SELECT corroboration_state, unresolved_contradictions, resolved_contradictions "
        "FROM canonical_event_corroboration WHERE canonical_event_id = ? AND derivation_version = ?",
        (canonical_event_id, derivation_version)).fetchone()
    if stored is not None and tuple(stored) == (state, unresolved, resolved):
        return False
    moment = at or _now()
    conn.execute("""
        INSERT INTO canonical_event_corroboration
          (canonical_event_id, derivation_version, corroboration_state,
           unresolved_contradictions, resolved_contradictions, first_computed_at, last_changed_at)
        VALUES (?,?,?,?,?,?,?)
        ON CONFLICT (canonical_event_id, derivation_version) DO UPDATE SET
          corroboration_state = excluded.corroboration_state,
          unresolved_contradictions = excluded.unresolved_contradictions,
          resolved_contradictions = excluded.resolved_contradictions,
          last_changed_at = excluded.last_changed_at
    """, (canonical_event_id, derivation_version, state, unresolved, resolved, moment, moment))
    return True
