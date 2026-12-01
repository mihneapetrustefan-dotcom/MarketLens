"""
src/data_access/unique_index_migrations.py
-----------------------------------------------
Additive UNIQUE indexes on natural keys (Mission M03, WP-2: QB-241, QB-193).

* `uq_signals_identity_hash` on `signals(signal_identity_hash)`: two
  concurrent generate_signals runs could both miss `find_by_identity` and
  insert the same claim twice (the existing index is not UNIQUE).
* `uq_predictions_current_model_observation` on
  `predictions(trained_model_id, observation_id) WHERE superseded_at IS NULL`:
  one CURRENT prediction per (model, observation). `--rescore` used to add a
  second one. Supersession is EXPLICIT: the migration adds the nullable
  marker columns `superseded_by` / `superseded_at` (ALTER TABLE ADD COLUMN,
  additive), and `src/modeling/inference.save_predictions` sets them on the
  old row when a new prediction for the same pair is written.

THE MIGRATION NEVER DELETES. Before each CREATE UNIQUE INDEX it counts the
duplicate groups for the key, inside the same transaction. Any duplicate ->
that index is REFUSED and reported; nothing is created or changed for it.
The owner then decides how to supersede or retire the duplicates.
It runs only with `apply=True` (scripts/migrate_unique_indexes.py --apply);
`plan()` is read-only.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class UniqueIndex:
    name: str
    table: str
    columns: tuple
    where: str = ""                      # partial-index predicate
    add_columns: tuple = ()              # (name, type) added first, nullable


UNIQUE_INDEXES = (
    UniqueIndex("uq_signals_identity_hash", "signals", ("signal_identity_hash",)),
    UniqueIndex("uq_predictions_current_model_observation", "predictions",
                ("trained_model_id", "observation_id"), where="superseded_at IS NULL",
                add_columns=(("superseded_by", "TEXT"), ("superseded_at", "TEXT"))),
)


@dataclass
class IndexReport:
    name: str
    table: str
    status: str                          # absent_table | exists | ready | duplicates | created | refused
    duplicate_groups: int = 0
    duplicate_rows: int = 0
    examples: List[tuple] = field(default_factory=list)
    detail: str = ""


def _tables(conn: sqlite3.Connection) -> set:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _index_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name = ?",
                        (name,)).fetchone() is not None


def duplicate_count(conn: sqlite3.Connection, spec: UniqueIndex, *, extra_where: str = "") -> Dict[str, object]:
    """
    Duplicate groups/rows for the key (the partial predicate applied when its columns exist).

    M05: `extra_where` (a trusted, module-built predicate, e.g. the protected-content
    exclusion of src/safety/protected_content.py) narrows the rows a READ-ONLY report
    counts. The migration itself never passes it, so what it checks is unchanged.
    """
    cols = ", ".join(spec.columns)
    where = ""
    if spec.where:
        needed = {c for c, _ in spec.add_columns}
        if needed <= _columns(conn, spec.table):
            where = f"WHERE {spec.where}"
    nonnull = " AND ".join(f"{c} IS NOT NULL" for c in spec.columns)
    where = f"{where} AND {nonnull}" if where else f"WHERE {nonnull}"
    if extra_where:
        where = f"{where} AND ({extra_where})"
    rows = conn.execute(f"SELECT {cols}, COUNT(*) FROM {spec.table} {where} "
                        f"GROUP BY {cols} HAVING COUNT(*) > 1 ORDER BY COUNT(*) DESC").fetchall()
    return {"groups": len(rows), "rows": sum(r[-1] for r in rows), "examples": rows[:5]}


def plan(conn: sqlite3.Connection) -> List[IndexReport]:
    """READ-ONLY readiness report (also used by scripts/data_health_report.py)."""
    reports = []
    tables = _tables(conn)
    for spec in UNIQUE_INDEXES:
        if spec.table not in tables:
            reports.append(IndexReport(spec.name, spec.table, "absent_table"))
            continue
        if _index_exists(conn, spec.name):
            reports.append(IndexReport(spec.name, spec.table, "exists"))
            continue
        dup = duplicate_count(conn, spec)
        reports.append(IndexReport(spec.name, spec.table,
                                   "duplicates" if dup["groups"] else "ready",
                                   dup["groups"], dup["rows"], list(dup["examples"])))
    return reports


def apply(conn: sqlite3.Connection) -> List[IndexReport]:
    """
    Create every index whose key has no duplicates. One transaction per
    index: BEGIN IMMEDIATE, add the marker columns if needed, count
    duplicates AGAIN inside the transaction, refuse or create, COMMIT.
    """
    reports = []
    for spec in UNIQUE_INDEXES:
        if spec.table not in _tables(conn):
            reports.append(IndexReport(spec.name, spec.table, "absent_table"))
            continue
        if _index_exists(conn, spec.name):
            reports.append(IndexReport(spec.name, spec.table, "exists"))
            continue
        if conn.in_transaction:
            conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            have = _columns(conn, spec.table)
            for column, kind in spec.add_columns:
                if column not in have:
                    conn.execute(f"ALTER TABLE {spec.table} ADD COLUMN {column} {kind}")
            dup = duplicate_count(conn, spec)
            if dup["groups"]:
                conn.rollback()
                reports.append(IndexReport(
                    spec.name, spec.table, "refused", dup["groups"], dup["rows"], list(dup["examples"]),
                    "duplicates exist; nothing was created or deleted (owner decision needed)"))
                continue
            where = f" WHERE {spec.where}" if spec.where else ""
            conn.execute(f"CREATE UNIQUE INDEX {spec.name} ON {spec.table} "
                         f"({', '.join(spec.columns)}){where}")
            conn.commit()
            reports.append(IndexReport(spec.name, spec.table, "created"))
        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise
    return reports
