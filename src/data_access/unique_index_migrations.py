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

M08 (A5, owner decision D-M08-11) adds, for the owner-run release step 10:

* `check(conn, sample=N)`: READ-ONLY, like `plan()`, with a bounded sample
  of duplicate keys (at most `MAX_SAMPLE`) for every index that would fail.
* `apply(conn, atomic=True)`: ALL-OR-NOTHING. One `BEGIN IMMEDIATE`
  transaction for every index still to create: marker columns, the duplicate
  count of every key, then every CREATE UNIQUE INDEX, then one COMMIT. Any
  duplicate refuses the whole migration (nothing created, no column added);
  any error or interruption rolls everything back. `under_lock` (optional)
  runs first inside the transaction (the CLI re-verifies the file's SHA-256
  there, while no other writer can change it). The default `atomic=False`
  keeps the M03 per-index behaviour unchanged for existing callers.
* `drop(conn)`: the documented rollback (`DROP INDEX`), in one transaction.
  The additive marker columns stay (the writers work with and without the
  indexes, `tests/safety/test_m06_unique_indexes.py`).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

#: Upper bound of the duplicate-key sample `check()` returns per index (M08).
MAX_SAMPLE = 20
DEFAULT_SAMPLE = 5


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


def duplicate_count(conn: sqlite3.Connection, spec: UniqueIndex, *, extra_where: str = "",
                    examples: int = DEFAULT_SAMPLE) -> Dict[str, object]:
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
    return {"groups": len(rows), "rows": sum(r[-1] for r in rows), "examples": rows[:max(0, int(examples))]}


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


def check(conn: sqlite3.Connection, *, sample: int = DEFAULT_SAMPLE) -> List[IndexReport]:
    """
    READ-ONLY (M08 `--check`): the `plan()` statuses, with up to `sample`
    duplicate keys (and their row counts) per index, bounded by MAX_SAMPLE.
    Issues SELECTs only; the CLI also opens the file read-only.
    """
    sample = max(0, min(int(sample), MAX_SAMPLE))
    reports = []
    tables = _tables(conn)
    for spec in UNIQUE_INDEXES:
        if spec.table not in tables:
            reports.append(IndexReport(spec.name, spec.table, "absent_table"))
            continue
        if _index_exists(conn, spec.name):
            reports.append(IndexReport(spec.name, spec.table, "exists"))
            continue
        dup = duplicate_count(conn, spec, examples=sample)
        reports.append(IndexReport(spec.name, spec.table, "duplicates" if dup["groups"] else "ready",
                                   dup["groups"], dup["rows"], list(dup["examples"])))
    return reports


def _add_marker_columns(conn: sqlite3.Connection, spec: UniqueIndex) -> None:
    """The additive, nullable marker columns of a partial index (inside the caller's transaction)."""
    have = _columns(conn, spec.table)
    for column, kind in spec.add_columns:
        if column not in have:
            conn.execute(f"ALTER TABLE {spec.table} ADD COLUMN {column} {kind}")


def _create_index(conn: sqlite3.Connection, spec: UniqueIndex) -> None:
    where = f" WHERE {spec.where}" if spec.where else ""
    conn.execute(f"CREATE UNIQUE INDEX {spec.name} ON {spec.table} ({', '.join(spec.columns)}){where}")


def _apply_atomic(conn: sqlite3.Connection,
                  under_lock: Optional[Callable[[sqlite3.Connection], None]]) -> List[IndexReport]:
    tables = _tables(conn)
    reports: Dict[str, IndexReport] = {}
    pending = []
    for spec in UNIQUE_INDEXES:
        if spec.table not in tables:
            reports[spec.name] = IndexReport(spec.name, spec.table, "absent_table")
        elif _index_exists(conn, spec.name):
            reports[spec.name] = IndexReport(spec.name, spec.table, "exists")
        else:
            pending.append(spec)
    if not pending:                                   # idempotent re-run: nothing is written
        return [reports[s.name] for s in UNIQUE_INDEXES]
    if conn.in_transaction:
        raise RuntimeError("apply(atomic=True) needs a connection without an open transaction")
    conn.execute("BEGIN IMMEDIATE")
    try:
        if under_lock is not None:
            under_lock(conn)
        refused = {}
        for spec in pending:
            _add_marker_columns(conn, spec)
            dup = duplicate_count(conn, spec)
            if dup["groups"]:
                refused[spec.name] = dup
        if refused:
            conn.rollback()
            for spec in pending:
                dup = refused.get(spec.name)
                if dup:
                    reports[spec.name] = IndexReport(
                        spec.name, spec.table, "refused", dup["groups"], dup["rows"], list(dup["examples"]),
                        "duplicates exist; NOTHING was created, added or deleted for any index "
                        "(all-or-nothing; owner decision needed)")
                else:
                    reports[spec.name] = IndexReport(
                        spec.name, spec.table, "not_created",
                        detail="ready, but rolled back because another index was refused (all-or-nothing)")
            return [reports[s.name] for s in UNIQUE_INDEXES]
        for spec in pending:
            _create_index(conn, spec)
        conn.commit()
    except BaseException:
        if conn.in_transaction:
            conn.rollback()
        raise
    for spec in pending:
        reports[spec.name] = IndexReport(spec.name, spec.table, "created")
    return [reports[s.name] for s in UNIQUE_INDEXES]


def drop(conn: sqlite3.Connection,
         under_lock: Optional[Callable[[sqlite3.Connection], None]] = None) -> List[IndexReport]:
    """
    The documented rollback of step 10 (M08): DROP every unique index of
    this module that exists, in one transaction. Never drops a column,
    never touches a row. Idempotent (`absent` when there is nothing to drop).
    """
    present = [spec for spec in UNIQUE_INDEXES if _index_exists(conn, spec.name)]
    reports = {spec.name: IndexReport(spec.name, spec.table, "absent")
               for spec in UNIQUE_INDEXES if spec not in present}
    if present:
        if conn.in_transaction:
            raise RuntimeError("drop() needs a connection without an open transaction")
        conn.execute("BEGIN IMMEDIATE")
        try:
            if under_lock is not None:
                under_lock(conn)
            for spec in present:
                conn.execute(f"DROP INDEX {spec.name}")
            conn.commit()
        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise
        for spec in present:
            reports[spec.name] = IndexReport(spec.name, spec.table, "dropped")
    return [reports[s.name] for s in UNIQUE_INDEXES]


def apply(conn: sqlite3.Connection, *, atomic: bool = False,
          under_lock: Optional[Callable[[sqlite3.Connection], None]] = None) -> List[IndexReport]:
    """
    Create every index whose key has no duplicates. One transaction per
    index: BEGIN IMMEDIATE, add the marker columns if needed, count
    duplicates AGAIN inside the transaction, refuse or create, COMMIT.

    M08: `atomic=True` (what the CLI uses) makes it all-or-nothing instead;
    see the module docstring. `under_lock` is honoured only then.
    """
    if atomic:
        return _apply_atomic(conn, under_lock)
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
            _add_marker_columns(conn, spec)
            dup = duplicate_count(conn, spec)
            if dup["groups"]:
                conn.rollback()
                reports.append(IndexReport(
                    spec.name, spec.table, "refused", dup["groups"], dup["rows"], list(dup["examples"]),
                    "duplicates exist; nothing was created or deleted (owner decision needed)"))
                continue
            _create_index(conn, spec)
            conn.commit()
            reports.append(IndexReport(spec.name, spec.table, "created"))
        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise
    return reports
