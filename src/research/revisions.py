"""
src/research/revisions.py
------------------------------
Revision logs for the research feature and label stores (Mission M03, WP-2:
QB-191 owner decision Q-M03-2 "revision log", QB-192).

WHY
---
`research_features` (PK observation_id, qualified_name) and `research_labels`
are rewritten by the stages that own them. A recomputation that changes a
stored value used to delete the old value with no record: a stored prediction
built from it could no longer be replayed, and a label somebody had read
changed silently (CLAUDE.md: never rewrite historical labels).

The table keys are NOT changed (owner decision Q-M03-2). Instead, before a
stage replaces its own rows, the rows it is about to replace are snapshotted;
after the write, every row whose content changed -- or that the stage no
longer produces -- is appended to

    research_feature_revisions   (observation_id, qualified_name, revision)
    research_label_revisions     (observation_id, name, revision)

with the old and the new value, both content digests, the writer, the run
and the time. The old value therefore stays retrievable. An unchanged
recomputation writes nothing.

APPEND-ONLY. Revision rows are never updated or deleted. Created only on a
stage's --apply path (or on a dry run's in-memory copy).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Dict, Iterable, Optional

#: The rule stage 6 uses to decide which labels are its own (QB-192).
STAGE6_LABEL_SCOPE = "research-labels-own-source-v1"
#: Stage 6 (scripts/build_research_observations.py) writes exactly these
#: `{window}.{metric}` names at label_version v1. Anything else in
#: `research_labels` (e.g. `{window}.raw_return.anchor-v2`) belongs to another
#: writer and is never deleted by stage 6.
STAGE6_LABEL_NAME = re.compile(
    r"^[^.]+\.(raw_return|abnormal_return|relative_volume|volume_zscore|volatility_change_pct)$")
STAGE6_LABEL_VERSION = "v1"

_FEATURE_COLUMNS = ("qualified_name", "namespace", "value_json", "as_of", "source",
                    "calculation", "feature_version", "is_contemporaneous")
_LABEL_COLUMNS = ("name", "value_json", "measured_at", "window_name", "label_version", "calculation")


def initialize_revision_schema(conn: sqlite3.Connection) -> None:
    """Additive tables. Idempotent; no commit."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS research_feature_revisions (
            observation_id      TEXT NOT NULL,
            qualified_name      TEXT NOT NULL,
            revision            INTEGER NOT NULL,
            change              TEXT NOT NULL,          -- 'changed' | 'removed'
            previous_value_json TEXT,
            previous_as_of      TEXT,
            previous_source     TEXT,
            previous_feature_version TEXT,
            previous_calculation TEXT,
            previous_digest     TEXT NOT NULL,
            new_value_json      TEXT,
            new_as_of           TEXT,
            new_source          TEXT,
            new_feature_version TEXT,
            new_digest          TEXT,
            writer              TEXT NOT NULL,
            run_id              TEXT NOT NULL,
            recorded_at         TEXT NOT NULL,
            PRIMARY KEY (observation_id, qualified_name, revision)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS research_label_revisions (
            observation_id       TEXT NOT NULL,
            name                 TEXT NOT NULL,
            revision             INTEGER NOT NULL,
            change               TEXT NOT NULL,         -- 'changed' | 'removed'
            previous_value_json  TEXT,
            previous_measured_at TEXT,
            previous_window_name TEXT,
            previous_label_version TEXT,
            previous_digest      TEXT NOT NULL,
            new_value_json       TEXT,
            new_measured_at      TEXT,
            new_label_version    TEXT,
            new_digest           TEXT,
            scope_rule           TEXT NOT NULL,
            writer               TEXT NOT NULL,
            run_id               TEXT NOT NULL,
            recorded_at          TEXT NOT NULL,
            PRIMARY KEY (observation_id, name, revision)
        )
    """)


def _digest(row: Dict[str, object], columns) -> str:
    payload = json.dumps([row.get(c) for c in columns], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def new_run_id(writer: str) -> str:
    return f"{writer}@{datetime.now(timezone.utc).isoformat()}"


# ------------------------------------------------------------------ features

def feature_rows(conn: sqlite3.Connection, observation_id: str,
                 names: Optional[Iterable[str]] = None, source: Optional[str] = None
                 ) -> Dict[str, Dict[str, object]]:
    """Stored feature rows of one observation, by name: those of `source` and/or in `names`."""
    rows = conn.execute(f"SELECT {', '.join(_FEATURE_COLUMNS)} FROM research_features "
                        f"WHERE observation_id = ?", (observation_id,)).fetchall()
    wanted = set(names or ())
    out = {}
    for row in rows:
        record = dict(zip(_FEATURE_COLUMNS, row))
        if record["qualified_name"] in wanted or (source is not None and record["source"] == source):
            out[record["qualified_name"]] = record
    return out


def log_feature_revisions(conn: sqlite3.Connection, observation_id: str,
                          before: Dict[str, Dict[str, object]], *, writer: str, run_id: str) -> int:
    """Compare `before` with what is stored now; append one revision per changed or removed row."""
    if not before:
        return 0
    initialize_revision_schema(conn)
    after = feature_rows(conn, observation_id, names=before.keys())
    stamp = datetime.now(timezone.utc).isoformat()
    written = 0
    for name, old in sorted(before.items()):
        new = after.get(name)
        old_digest = _digest(old, _FEATURE_COLUMNS)
        new_digest = _digest(new, _FEATURE_COLUMNS) if new else None
        if new_digest == old_digest:
            continue
        revision = conn.execute(
            "SELECT COALESCE(MAX(revision), 0) + 1 FROM research_feature_revisions "
            "WHERE observation_id = ? AND qualified_name = ?", (observation_id, name)).fetchone()[0]
        conn.execute(
            "INSERT INTO research_feature_revisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (observation_id, name, revision, "changed" if new else "removed",
             old["value_json"], old["as_of"], old["source"], old["feature_version"], old["calculation"],
             old_digest,
             new["value_json"] if new else None, new["as_of"] if new else None,
             new["source"] if new else None, new["feature_version"] if new else None,
             new_digest, writer, run_id, stamp))
        written += 1
    return written


# -------------------------------------------------------------------- labels

def stage6_owned_labels(conn: sqlite3.Connection, observation_id: str,
                        produced_names: Iterable[str]) -> Dict[str, Dict[str, object]]:
    """
    The labels stage 6 may replace for one observation under
    `research-labels-own-source-v1`: the names it writes now, plus earlier
    stage-6 labels (its name pattern at its label version) it no longer
    produces. Nothing else.
    """
    produced = set(produced_names)
    out = {}
    for row in conn.execute(f"SELECT {', '.join(_LABEL_COLUMNS)} FROM research_labels "
                            f"WHERE observation_id = ?", (observation_id,)).fetchall():
        record = dict(zip(_LABEL_COLUMNS, row))
        name = record["name"]
        own = (name in produced or (STAGE6_LABEL_NAME.match(name or "")
                                    and record["label_version"] == STAGE6_LABEL_VERSION))
        if own:
            out[name] = record
    return out


def log_label_revisions(conn: sqlite3.Connection, observation_id: str,
                        before: Dict[str, Dict[str, object]], *, writer: str, run_id: str,
                        scope_rule: str = STAGE6_LABEL_SCOPE) -> int:
    """Append one revision per changed or removed label of `before`."""
    if not before:
        return 0
    initialize_revision_schema(conn)
    after = {}
    for row in conn.execute(f"SELECT {', '.join(_LABEL_COLUMNS)} FROM research_labels "
                            f"WHERE observation_id = ?", (observation_id,)).fetchall():
        record = dict(zip(_LABEL_COLUMNS, row))
        if record["name"] in before:
            after[record["name"]] = record
    stamp = datetime.now(timezone.utc).isoformat()
    written = 0
    for name, old in sorted(before.items()):
        new = after.get(name)
        old_digest = _digest(old, _LABEL_COLUMNS)
        new_digest = _digest(new, _LABEL_COLUMNS) if new else None
        if new_digest == old_digest:
            continue
        revision = conn.execute(
            "SELECT COALESCE(MAX(revision), 0) + 1 FROM research_label_revisions "
            "WHERE observation_id = ? AND name = ?", (observation_id, name)).fetchone()[0]
        conn.execute(
            "INSERT INTO research_label_revisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (observation_id, name, revision, "changed" if new else "removed",
             old["value_json"], old["measured_at"], old["window_name"], old["label_version"], old_digest,
             new["value_json"] if new else None, new["measured_at"] if new else None,
             new["label_version"] if new else None, new_digest, scope_rule, writer, run_id, stamp))
        written += 1
    return written
