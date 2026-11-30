#!/usr/bin/env python3
"""
scripts/audit_research_integrity.py
-----------------------------------------------------------
Phase 25.9D — one command that says whether the research record can be
trusted.

    python scripts/audit_research_integrity.py --db data/marketlens.db
    python scripts/audit_research_integrity.py --negative-controls

WHAT IT CHECKS
------------------
1. The three subsystem integrity checks that already existed
   (experiments, autoresearch, challengers), unchanged.
2. The Phase 25.9D checks: a cache hit that reused a different
   cohort, experiments stranded RUNNING by a crash, queue items that
   finished without an experiment, snooping-ledger uses inside a
   protected window, research code that writes outside research scope.
3. The protected-test ledger: chain intact, and the D20 test still
   registered and unconsumed. The D20 statistic is never computed; the
   ledger records only states and hashes.

IT CANNOT CHANGE WHAT IT AUDITS
-----------------------------------
The database is opened read-only (`mode=ro`) and copied into memory;
every check runs on the copy. The subsystem checks create their schema
if missing, and on a production file that would be a write -- the copy
is what makes calling them safe.

A CHECK THAT NEVER FIRES PROVES NOTHING
-------------------------------------------
`--negative-controls` builds a clean database, confirms every check
reads zero on it, then injects each defect once and confirms the check
for it -- and only a check -- turns non-zero. A control that fails
exits 2.

Exit codes: 0 clean, 1 a finding, 2 a negative control failed.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.research import protected_ledger as L
from src.safety.protected_paths import (add_db_arguments, RESEARCH_CATEGORIES, allow_from_args, guard_path,
                                         resolve_db_path)

D20_TEST_ID = "exp-d20-reversal-anchor-v2-protected"

#: A RUNNING experiment older than this with no run row was abandoned
#: by a crash between `set_status(RUNNING)` and `save_run`.
STRANDED_AFTER_SECONDS = 3600

RESEARCH_PACKAGES = ("experiments", "autoresearch", "challengers")

#: Tables the research packages may write. Anything else is a boundary
#: breach, however it is reached.
RESEARCH_TABLE_PREFIXES = ("experiment", "autoresearch_", "challenger")
RESEARCH_TABLES = {"experiments", "hypothesis_families"}


# ======================================================================
# Read-only access
# ======================================================================

def open_copy(path: str) -> sqlite3.Connection:
    """The database, read-only, copied into memory."""
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    uri = "file:%s?mode=ro" % os.path.abspath(path).replace("\\", "/")
    source = sqlite3.connect(uri, uri=True)
    try:
        copy = sqlite3.connect(":memory:")
        source.backup(copy)
    finally:
        source.close()
    return copy


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                        "AND name=?", (name,)).fetchone() is not None


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)}


def _scalar(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> int:
    try:
        return int(conn.execute(sql, params).fetchone()[0] or 0)
    except sqlite3.OperationalError:
        return 0


# ======================================================================
# Phase 25.9D checks
# ======================================================================

def cache_hits_on_a_different_cohort(conn: sqlite3.Connection) -> int:
    """A reused result whose source read different rows, seed or definition."""
    total = 0
    for runs in ("experiment_runs", "challenger_runs"):
        if not _table_exists(conn, runs) or "cohort_digest" not in _columns(conn, runs):
            continue
        total += _scalar(conn, """
            SELECT COUNT(*) FROM %s hit JOIN %s src
              ON src.run_id = hit.cached_from_run
            WHERE hit.cache_hit = 1
              AND (hit.cohort_digest != src.cohort_digest
                   OR hit.fingerprint != src.fingerprint
                   OR hit.seed != src.seed
                   OR src.cohort_digest = '')
        """ % (runs, runs))
    return total


def cache_hits_without_a_source(conn: sqlite3.Connection) -> int:
    total = 0
    for runs in ("experiment_runs", "challenger_runs"):
        if _table_exists(conn, runs):
            total += _scalar(conn, """
                SELECT COUNT(*) FROM %s hit WHERE hit.cache_hit = 1
                  AND NOT EXISTS (SELECT 1 FROM %s src
                                  WHERE src.run_id = hit.cached_from_run)
            """ % (runs, runs))
    return total


def experiments_stranded_running(conn: sqlite3.Connection, now: datetime) -> int:
    """RUNNING, started over an hour ago, and no run was ever saved."""
    if not _table_exists(conn, "experiments"):
        return 0
    cutoff = (now - timedelta(seconds=STRANDED_AFTER_SECONDS)).isoformat()
    return _scalar(conn, """
        SELECT COUNT(*) FROM experiments e
        WHERE e.status = 'running'
          AND COALESCE(e.started_at, e.created_at) < ?
          AND NOT EXISTS (SELECT 1 FROM experiment_runs r
                          WHERE r.experiment_id = e.experiment_id)
    """, (cutoff,))


def queue_items_completed_without_an_experiment(conn: sqlite3.Connection) -> int:
    if not _table_exists(conn, "autoresearch_queue"):
        return 0
    return _scalar(conn, """
        SELECT COUNT(*) FROM autoresearch_queue q
        WHERE q.state = 'completed' AND (
            q.experiment_id IS NULL OR NOT EXISTS (
                SELECT 1 FROM experiments e
                WHERE e.experiment_id = q.experiment_id))
    """)


def window_uses_inside_protected_windows(conn: sqlite3.Connection) -> int:
    """A snooping-ledger entry whose period overlaps a protected window."""
    if not (_table_exists(conn, "autoresearch_window_usage")
            and _table_exists(conn, "autoresearch_protected_windows")):
        return 0
    from src.autoresearch import governance
    count = 0
    for (key,) in conn.execute("SELECT window_key FROM autoresearch_window_usage"):
        start, _sep, end = str(key).partition("..")
        if not start or not end:
            continue
        try:
            governance.assert_window_allowed(conn, starts_at=start, ends_at=end)
        except governance.ProtectedWindowRefused:
            count += 1
    return count


def _executed_sql(source: str):
    """SQL literals passed to execute / executemany / executescript."""
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        if getattr(node.func, "attr", None) not in (
                "execute", "executemany", "executescript"):
            continue
        for argument in node.args:
            for inner in ast.walk(argument):
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                    yield inner.value


_WRITE = re.compile(
    r"\b(?:INSERT\s+OR\s+REPLACE\s+INTO|INSERT\s+OR\s+IGNORE\s+INTO|"
    r"INSERT\s+INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM|ALTER\s+TABLE|"
    r"DROP\s+TABLE(?:\s+IF\s+EXISTS)?)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE)


def written_tables(source: str) -> set:
    """Every table named as a write target, by whole-word verb."""
    found = set()
    for text in _executed_sql(source):
        for match in _WRITE.finditer(text):
            found.add(match.group(1).lower())
    return found


def is_research_table(table: str) -> bool:
    return table in RESEARCH_TABLES or table.startswith(RESEARCH_TABLE_PREFIXES)


def research_writes_outside_scope(root: str = ROOT) -> List[str]:
    """Static half of the boundary; the rehearsal measures the dynamic half."""
    offenders = []
    for package in RESEARCH_PACKAGES:
        folder = os.path.join(root, "src", package)
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                source = handle.read()
            for table in sorted(written_tables(source)):
                if not is_research_table(table):
                    offenders.append("src/%s/%s writes %s" % (package, name, table))
    return offenders


# ======================================================================
# Canonical event referential integrity (TD-20 / T3)
# ======================================================================
#
# WHY THIS CHECK DID NOT EXIST
# ----------------------------
# `canonical_event_id` is stored as a durable key by four consumers and
# declared as a FOREIGN KEY by none: the fusion and research schemas
# contain zero FOREIGN KEY clauses (TD-27). Nothing in the system could
# therefore detect a reference to a canonical event that no longer
# exists, and on the 2026-11-04 production snapshot 1,166 of 1,303
# observations, 1,166 of 1,303 event studies and 421 of 545 signals
# pointed at one. Three weeks of investigation missed it because the
# signal was one LEFT JOIN away and nobody had written the join.
#
# WHAT IT DOES NOT DO
# -------------------
# It counts and classifies. It resolves nothing, infers no replacement
# canonical event, and writes nothing. A dangling reference whose id
# appears in a preserved snapshot is reported as a RECOVERY CANDIDATE,
# never as recovered: actual recovery is T6 and is not authorized.

#: The durable consumers of `canonical_events.canonical_event_id`.
#: `signals.event_id` is nullable while the other two are NOT NULL, so
#: NULL is counted separately rather than assumed impossible.
CANONICAL_REFERENCES = (
    ("research_observations", "event_id"),
    ("event_studies", "event_id"),
    ("signals", "event_id"),
)

#: How many dangling ids to print per relationship. Chosen small
#: because the point is to give an investigator a starting row, not to
#: dump 1,166 ids into a report.
DANGLING_SAMPLE_SIZE = 5


def _snapshot_canonical_ids(paths) -> Dict[str, set]:
    """
    Canonical ids held by each preserved snapshot, read-only.

    A snapshot that cannot be opened, or has no `canonical_events`, is
    reported as unreadable rather than silently treated as empty: an
    unreadable snapshot is not evidence that an id is unrecoverable.
    """
    out: Dict[str, set] = {}
    for path in paths or ():
        try:
            conn = sqlite3.connect(
                "file:%s?mode=ro" % os.path.abspath(path).replace("\\", "/"),
                uri=True)
        except sqlite3.Error:
            out[path] = None
            continue
        try:
            if not _table_exists(conn, "canonical_events"):
                out[path] = None
                continue
            out[path] = {row[0] for row in conn.execute(
                "SELECT canonical_event_id FROM canonical_events")}
        except sqlite3.Error:
            out[path] = None
        finally:
            conn.close()
    return out


def _classify_dangling(conn: sqlite3.Connection, dangling_ids: List[str],
                       snapshots: Dict[str, set]) -> Dict[str, Any]:
    """
    Sort dangling ids into the four states the design distinguishes.

    The classes are deliberately not mutually exclusive except for
    `no_evidence_found`: an id may both appear in a snapshot and carry
    a lineage transition, and collapsing that would lose information.
    """
    with_transition, unresolved_identity, in_snapshot = [], [], []
    ids = set(dangling_ids)

    # A recorded lineage transition. T2's tables exist but are empty by
    # design, so this reads zero today; it is here so that once T4
    # starts recording transitions, an audit distinguishes "renamed,
    # and we know to what" from "simply gone".
    if ids and _table_exists(conn, "canonical_event_aliases"):
        for (old_id,) in conn.execute(
                "SELECT DISTINCT old_canonical_event_id "
                "FROM canonical_event_aliases"):
            if old_id in ids:
                with_transition.append(old_id)

    # An identity row that explicitly says the identity is unresolved.
    if ids and _table_exists(conn, "canonical_event_identity"):
        for (identity_id,) in conn.execute(
                "SELECT canonical_event_id FROM canonical_event_identity "
                "WHERE resolution_state <> 'resolved'"):
            if identity_id in ids:
                unresolved_identity.append(identity_id)

    # Present in a preserved snapshot. A CANDIDATE for recovery, which
    # is not the same claim as recoverable, and nothing like recovered.
    snapshot_hits: Dict[str, int] = {}
    readable = {path: held for path, held in snapshots.items() if held is not None}
    for path, held in readable.items():
        matched = sorted(ids & held)
        snapshot_hits[path] = len(matched)
        in_snapshot.extend(matched)

    assessed = bool(readable)
    accounted = set(with_transition) | set(unresolved_identity) | set(in_snapshot)
    return {
        "with_recorded_lineage_transition": len(set(with_transition)),
        "with_explicitly_unresolved_identity": len(set(unresolved_identity)),
        # None, not 0: "not assessed" and "assessed, none found" are
        # different facts and must not print the same way.
        "recovery_candidates_in_snapshots":
            len(set(in_snapshot)) if assessed else None,
        "snapshots_assessed": sorted(readable),
        "snapshots_unreadable": sorted(p for p, h in snapshots.items() if h is None),
        "per_snapshot_matches": snapshot_hits if assessed else None,
        "no_evidence_found": len(ids - accounted) if assessed else None,
    }


def canonical_reference_integrity(conn: sqlite3.Connection, *,
                                  snapshot_paths=()) -> Dict[str, Any]:
    """
    Every stored reference to a canonical event, checked by anti-join.

    Read-only. Reports per relationship: total rows, NULL references,
    matched rows, dangling rows, dangling distinct ids, the dangling
    percentage, and a deterministic sample.
    """
    snapshots = _snapshot_canonical_ids(snapshot_paths)
    canonical_present = _table_exists(conn, "canonical_events")
    relationships: Dict[str, Any] = {}

    for table, column in CANONICAL_REFERENCES:
        key = "%s.%s" % (table, column)
        if not _table_exists(conn, table):
            relationships[key] = {
                "table_present": False, "canonical_events_present": canonical_present,
                "note": "table absent from this database; nothing to check",
            }
            continue
        if column not in _columns(conn, table):
            relationships[key] = {
                "table_present": True, "column_present": False,
                "canonical_events_present": canonical_present,
                "note": "column absent from this database; nothing to check",
            }
            continue

        total = _scalar(conn, "SELECT COUNT(*) FROM %s" % table)
        nulls = _scalar(conn, "SELECT COUNT(*) FROM %s WHERE %s IS NULL"
                        % (table, column))
        non_null = total - nulls

        if not canonical_present:
            # Without `canonical_events` every non-NULL reference is
            # unresolvable, but calling that "dangling" would blame the
            # data for a missing table. Reported as its own state.
            relationships[key] = {
                "table_present": True, "column_present": True,
                "canonical_events_present": False,
                "total_rows": total, "null_references": nulls,
                "non_null_references": non_null,
                "note": "canonical_events absent; integrity not assessable",
            }
            continue

        # The anti-join. NULL is excluded explicitly: a NULL reference
        # is an absent reference, not a broken one.
        dangling_rows = _scalar(conn, """
            SELECT COUNT(*) FROM %s r
            LEFT JOIN canonical_events c ON c.canonical_event_id = r.%s
            WHERE r.%s IS NOT NULL AND c.canonical_event_id IS NULL
        """ % (table, column, column))
        dangling_ids = [row[0] for row in conn.execute("""
            SELECT DISTINCT r.%s FROM %s r
            LEFT JOIN canonical_events c ON c.canonical_event_id = r.%s
            WHERE r.%s IS NOT NULL AND c.canonical_event_id IS NULL
            ORDER BY r.%s
        """ % (column, table, column, column, column))]

        relationships[key] = {
            "table_present": True, "column_present": True,
            "canonical_events_present": True,
            "total_rows": total,
            "null_references": nulls,
            "non_null_references": non_null,
            "matched_rows": non_null - dangling_rows,
            "dangling_rows": dangling_rows,
            "dangling_distinct_ids": len(dangling_ids),
            "dangling_percent_of_non_null":
                round(100.0 * dangling_rows / non_null, 2) if non_null else 0.0,
            "dangling_percent_of_total":
                round(100.0 * dangling_rows / total, 2) if total else 0.0,
            # Lowest ids first, so two runs over one database print the
            # same sample and a report is reproducible.
            "dangling_sample": dangling_ids[:DANGLING_SAMPLE_SIZE],
            "classification": _classify_dangling(conn, dangling_ids, snapshots),
        }

    assessable = [r for r in relationships.values() if r.get("canonical_events_present")
                  and r.get("table_present") and r.get("column_present")]
    return {
        "canonical_events_present": canonical_present,
        "canonical_event_count": _scalar(
            conn, "SELECT COUNT(*) FROM canonical_events") if canonical_present else 0,
        "relationships": relationships,
        "total_dangling_rows": sum(r.get("dangling_rows", 0) for r in assessable),
        "total_null_references": sum(r.get("null_references", 0) for r in assessable),
        "relationships_assessed": len(assessable),
        "relationships_skipped": len(relationships) - len(assessable),
    }


def dangling_reference_notice(canonical: Dict[str, Any]) -> str:
    """
    The clause appended to the summary line.

    Without this, a database carrying 2,753 dangling references prints
    "RESEARCH INTEGRITY: CLEAN", which is true of what the audit gates
    on and badly misleading about the research record. The orphans stay
    out of the exit code and inside the headline.
    """
    dangling = canonical.get("total_dangling_rows", 0)
    if not dangling:
        return ""
    return ("  [+%d DANGLING canonical reference(s) across %d relationship(s)"
            " -- reported, not gated; pass --fail-on-dangling-references to gate]"
            % (dangling, sum(1 for r in canonical["relationships"].values()
                             if r.get("dangling_rows"))))


def print_canonical_references(canonical: Dict[str, Any]) -> None:
    """The canonical-reference section, in the existing column layout."""
    print("%-13s %-55s %s" % ("canonical", "canonical_events_present",
                              canonical["canonical_events_present"]))
    print("%-13s %-55s %s" % ("canonical", "canonical_event_count",
                              canonical["canonical_event_count"]))
    for key, entry in canonical["relationships"].items():
        if not entry.get("table_present"):
            print("%-13s %-55s %s" % ("canonical", "%s [SKIPPED]" % key,
                                      entry["note"]))
            continue
        if not entry.get("column_present", True) or \
                not entry.get("canonical_events_present"):
            print("%-13s %-55s %s" % ("canonical", "%s [SKIPPED]" % key,
                                      entry["note"]))
            continue
        print("%-13s %-55s %s" % ("canonical", "%s total_rows" % key,
                                  entry["total_rows"]))
        print("%-13s %-55s %s" % ("canonical", "%s matched_rows" % key,
                                  entry["matched_rows"]))
        print("%-13s %-55s %s" % ("canonical", "%s null_references" % key,
                                  entry["null_references"]))
        print("%-13s %-55s %s (%s%% of non-null)"
              % ("canonical", "%s dangling_rows" % key, entry["dangling_rows"],
                 entry["dangling_percent_of_non_null"]))
        print("%-13s %-55s %s" % ("canonical", "%s dangling_distinct_ids" % key,
                                  entry["dangling_distinct_ids"]))
        if entry["dangling_sample"]:
            print("%-13s %-55s %s" % ("canonical", "%s dangling_sample" % key,
                                      ", ".join(entry["dangling_sample"])))
        classification = entry["classification"]
        print("%-13s %-55s %s" % ("canonical", "%s with_lineage_transition" % key,
                                  classification["with_recorded_lineage_transition"]))
        print("%-13s %-55s %s" % ("canonical", "%s explicitly_unresolved" % key,
                                  classification["with_explicitly_unresolved_identity"]))
        candidates = classification["recovery_candidates_in_snapshots"]
        print("%-13s %-55s %s"
              % ("canonical", "%s recovery_candidates_in_snapshots" % key,
                 "NOT ASSESSED (no --snapshot given)" if candidates is None
                 else candidates))
        if classification["no_evidence_found"] is not None:
            print("%-13s %-55s %s" % ("canonical", "%s no_evidence_found" % key,
                                      classification["no_evidence_found"]))
        for path in classification["snapshots_unreadable"]:
            print("%-13s %-55s %s" % ("canonical", "%s snapshot_unreadable" % key,
                                      path))


# ======================================================================
# The ledger
# ======================================================================

def ledger_state(ledger_path: str) -> Dict[str, Any]:
    try:
        L.verify(ledger_path)
        intact = True
        error = ""
    except L.LedgerError as exc:
        intact, error = False, str(exc)
    try:
        state = L.status(D20_TEST_ID, ledger_path)["state"]
    except L.LedgerError as exc:
        state, error = "UNREADABLE", error or str(exc)
    return {"intact": intact, "d20_state": state, "error": error}


# ======================================================================
# The audit
# ======================================================================

def subsystem_checks(conn: sqlite3.Connection) -> Dict[str, Dict[str, int]]:
    from src.autoresearch import api as research_api
    from src.challengers import api as challenger_api
    from src.experiments import api as experiment_api
    return {"experiments": experiment_api.integrity_check(conn),
            "autoresearch": research_api.integrity_check(conn),
            "challengers": challenger_api.integrity_check(conn)}


def phase_checks(conn: sqlite3.Connection, now: datetime) -> Dict[str, int]:
    return {
        "cache_hits_on_a_different_cohort": cache_hits_on_a_different_cohort(conn),
        "cache_hits_without_a_source": cache_hits_without_a_source(conn),
        "experiments_stranded_running": experiments_stranded_running(conn, now),
        "queue_items_completed_without_an_experiment":
            queue_items_completed_without_an_experiment(conn),
        "window_uses_inside_protected_windows":
            window_uses_inside_protected_windows(conn),
    }


def audit(conn: sqlite3.Connection, *, now: datetime,
          ledger_path: Optional[str] = None, root: str = ROOT,
          snapshot_paths=(), fail_on_dangling_references: bool = False
          ) -> Dict[str, Any]:
    """
    Every check on `conn`, which the caller guarantees is a copy.

    `fail_on_dangling_references` is OFF by default, deliberately. The
    1,166 + 1,166 + 421 dangling references on the 2026-11-04 snapshot
    are known, recorded, and not fixable before T6; promoting them to
    findings by default would turn this command permanently red and
    change the exit code every existing caller relies on. They are
    instead reported in their own section AND named in the summary
    line, so a CLEAN verdict cannot be read as "no orphans". Pass the
    flag to gate on them -- which is what T8 will want once recovery
    has brought the count down to the explicitly unresolved remainder.
    """
    # Phase checks first: the subsystem checks initialise their schemas
    # on the copy, and must not be what makes a check find a table.
    phase = phase_checks(conn, now)
    # Canonical reference checks also run before the subsystem checks,
    # for the same reason: they must observe the tables the audited
    # database really has.
    canonical = canonical_reference_integrity(conn, snapshot_paths=snapshot_paths)
    subsystems = subsystem_checks(conn)
    boundary = research_writes_outside_scope(root)
    ledger = ledger_state(ledger_path)

    findings = [("%s.%s" % (group, key), value)
                for group, checks in subsystems.items()
                for key, value in checks.items() if value]
    findings += [("phase_25_9d.%s" % key, value)
                 for key, value in phase.items() if value]
    findings += [("write_boundary", item) for item in boundary]
    if not ledger["intact"]:
        findings.append(("ledger.chain", ledger["error"]))
    if ledger["d20_state"] != "NOT_CONSUMED":
        findings.append(("ledger.d20_state", ledger["d20_state"]))
    if fail_on_dangling_references:
        for key, entry in canonical["relationships"].items():
            if entry.get("dangling_rows"):
                findings.append(("canonical_references.%s" % key,
                                 entry["dangling_rows"]))

    return {"subsystems": subsystems, "phase_25_9d": phase,
            "canonical_references": canonical,
            "write_boundary_offenders": boundary, "ledger": ledger,
            "findings": findings, "clean": not findings}


# ======================================================================
# Negative controls
# ======================================================================

def _clean_database() -> sqlite3.Connection:
    from src.data_access.autoresearch_schema import initialize_autoresearch_schema
    from src.data_access.challenger_schema import initialize_challenger_schema
    from src.data_access.experiment_schema import initialize_experiment_schema
    from src.data_access.memory_schema import initialize_memory_schema
    conn = sqlite3.connect(":memory:")
    initialize_memory_schema(conn)
    initialize_experiment_schema(conn)
    initialize_autoresearch_schema(conn)
    initialize_challenger_schema(conn)
    return conn


def _run(conn, run_id, *, digest="cd-a", cache_hit=0, source=None,
         experiment_id="exp-1", seed=7, fingerprint="fp"):
    conn.execute("""
        INSERT INTO experiment_runs (run_id, experiment_id, status, seed,
            fingerprint, cohort_digest, cache_hit, cached_from_run)
        VALUES (?,?,?,?,?,?,?,?)
    """, (run_id, experiment_id, "completed", seed, fingerprint, digest,
          cache_hit, source))


def _experiment(conn, experiment_id="exp-1", status="passed",
                started_at="2026-09-01T00:00:00+00:00"):
    conn.execute("""
        INSERT INTO experiments (experiment_id, method_version, name,
            experiment_type, status, statement, mechanism, baseline_name,
            baseline_evaluator, candidate_name, candidate_evaluator,
            changed_variables_json, dataset_snapshot_id, fingerprint,
            created_at, started_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (experiment_id, "v1", "n", "signal", status, "s", "m", "b",
          "all_signals", "c", "signal_strength_threshold", '["x"]', "ds",
          "fp", started_at, started_at))


def _defects() -> List[Tuple[str, Callable[[sqlite3.Connection], None]]]:
    def stale_cache(conn):
        _experiment(conn)
        _run(conn, "run-src", digest="cd-old")
        _run(conn, "run-hit", digest="cd-new", cache_hit=1, source="run-src")

    def orphan_hit(conn):
        _experiment(conn)
        _run(conn, "run-hit", cache_hit=1, source="run-missing")

    def stranded(conn):
        _experiment(conn, status="running")

    def completed_without_experiment(conn):
        conn.execute("""INSERT INTO autoresearch_hypotheses (hypothesis_id,
            method_version, statement, mechanism, claim_fingerprint,
            family_id, family_name, created_at)
            VALUES ('h1','v1','s','m','fp','f','f','2026-09-01')""")
        conn.execute("""INSERT INTO autoresearch_queue (queue_id,
            method_version, hypothesis_id, state, queued_at)
            VALUES ('q1','v1','h1','completed','2026-09-01')""")

    def protected_use(conn):
        conn.execute("""INSERT INTO autoresearch_protected_windows VALUES
            ('w1','final','2026-08-15','2026-08-27','protected','',
             '2026-09-01')""")
        conn.execute("""INSERT INTO autoresearch_window_usage (usage_id,
            window_key, used_at) VALUES ('u1','2026-08-20..2026-09-01',
            '2026-09-02')""")

    return [
        ("phase_25_9d.cache_hits_on_a_different_cohort", stale_cache),
        ("phase_25_9d.cache_hits_without_a_source", orphan_hit),
        ("phase_25_9d.experiments_stranded_running", stranded),
        ("phase_25_9d.queue_items_completed_without_an_experiment",
         completed_without_experiment),
        ("phase_25_9d.window_uses_inside_protected_windows", protected_use),
    ]


def _canonical_database() -> sqlite3.Connection:
    """
    A database with `canonical_events` and all three referencing tables,
    for exercising the canonical-reference checks.

    Built from the real schema initializers, so a schema change that
    renames a column breaks the control rather than quietly making it
    test nothing.
    """
    from src.data_access.fusion_schema import initialize_fusion_schema
    from src.data_access.impact_schema import initialize_impact_schema
    from src.data_access.research_schema import initialize_research_schema
    from src.data_access.signal_schema import initialize_signal_schema
    conn = sqlite3.connect(":memory:")
    initialize_fusion_schema(conn)
    initialize_impact_schema(conn)
    initialize_research_schema(conn)
    initialize_signal_schema(conn)
    conn.execute("""
        INSERT INTO canonical_events (canonical_event_id, event_type, category,
            attributes_json, lifecycle_state, corroboration_state)
        VALUES ('ce-live','earnings','corporate','{}','confirmed','single_source')
    """)
    return conn


def _reference_row(conn: sqlite3.Connection, table: str, event_id, suffix: str
                   ) -> None:
    """One row in `table` pointing at `event_id` (which may be None)."""
    if table == "research_observations":
        conn.execute("""
            INSERT INTO research_observations (observation_id, event_id,
                instrument_id, observation_created_at, information_cutoff,
                quality_level, dataset_version)
            VALUES (?,?,?,?,?,?,?)
        """, ("obs-%s" % suffix, event_id, "inst-1",
              "2026-08-01T00:00:00+00:00", "2026-08-01T00:00:00+00:00",
              "high", "v1"))
    elif table == "event_studies":
        conn.execute("""
            INSERT INTO event_studies (study_id, event_id, instrument_id,
                quality_level, computed_at)
            VALUES (?,?,?,?,?)
        """, ("st-%s" % suffix, event_id, "inst-1", "high",
              "2026-08-01T00:00:00+00:00"))
    elif table == "signals":
        conn.execute("""
            INSERT INTO signals (signal_id, signal_identity_hash, instrument_id,
                signal_type, direction, status, agreement_state, event_id)
            VALUES (?,?,?,?,?,?,?,?)
        """, ("sig-%s" % suffix, "hash-%s" % suffix, "inst-1", "event_driven",
              "long", "active", "single_model", event_id))
    else:
        raise ValueError(table)


def negative_controls(now: datetime, ledger_path: Optional[str] = None
                      ) -> List[Dict[str, Any]]:
    """Every check silent on clean data, and firing on its own defect."""
    import shutil
    import tempfile

    outcomes = []
    clean = audit(_clean_database(), now=now, ledger_path=ledger_path)
    outcomes.append({"control": "clean database reads clean",
                     "passed": clean["clean"], "detail": clean["findings"]})

    for expected, inject in _defects():
        conn = _clean_database()
        inject(conn)
        conn.commit()
        found = [name for name, _value in
                 audit(conn, now=now, ledger_path=ledger_path)["findings"]]
        # Only its own Phase 25.9D check may fire: a check that fires on
        # every defect is as blind as one that fires on none.
        phase_found = [n for n in found if n.startswith("phase_25_9d.")]
        outcomes.append({"control": "detects " + expected,
                         "passed": phase_found == [expected], "detail": found})

    # The scanner must find the writes the research code really makes. A
    # scanner that matches nothing reports a clean boundary every time --
    # which is exactly what a lost regex escape did while this was built.
    real = set()
    for package in RESEARCH_PACKAGES:
        folder = os.path.join(ROOT, "src", package)
        for name in os.listdir(folder):
            if name.endswith(".py"):
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    real |= written_tables(handle.read())
    known = {"experiment_runs", "autoresearch_queue", "challenger_runs"}
    outcomes.append({"control": "finds the known research writes",
                     "passed": known <= real, "detail": sorted(real)})

    # The static boundary scanner must see a write it is shown.
    fake = tempfile.mkdtemp()
    try:
        for package in RESEARCH_PACKAGES:
            os.makedirs(os.path.join(fake, "src", package))
        with open(os.path.join(fake, "src", "autoresearch", "leak.py"), "w",
                  encoding="utf-8") as handle:
            handle.write('def f(conn):\n    conn.execute("UPDATE trained_models '
                         'SET status = \'active\'")\n')
        offenders = research_writes_outside_scope(fake)
        outcomes.append({"control": "detects a research write to trained_models",
                         "passed": any("trained_models" in o for o in offenders),
                         "detail": offenders})
    finally:
        shutil.rmtree(fake)

    # The canonical-reference checks. Each relationship must see its own
    # dangling reference and leave the other two at zero, or a single
    # orphan anywhere would light up all three and locate nothing.
    for table, column in CANONICAL_REFERENCES:
        conn = _canonical_database()
        _reference_row(conn, table, "ce-live", "ok")
        _reference_row(conn, table, "ce-vanished", "bad")
        conn.commit()
        result = canonical_reference_integrity(conn)
        mine = result["relationships"]["%s.%s" % (table, column)]
        others = [key for key, entry in result["relationships"].items()
                  if key != "%s.%s" % (table, column) and entry.get("dangling_rows")]
        outcomes.append({
            "control": "detects a dangling %s.%s" % (table, column),
            "passed": (mine.get("dangling_rows") == 1
                       and mine.get("dangling_distinct_ids") == 1
                       and mine.get("matched_rows") == 1
                       and mine.get("dangling_sample") == ["ce-vanished"]
                       and not others),
            "detail": {"mine": mine.get("dangling_rows"),
                       "matched": mine.get("matched_rows"),
                       "sample": mine.get("dangling_sample"),
                       "others_firing": others},
        })
        conn.close()

    # A NULL reference is an absent reference, not a broken one. Counting
    # it as an orphan would inflate every report and send an investigator
    # looking for an event that was never claimed to exist.
    conn = _canonical_database()
    _reference_row(conn, "signals", None, "null")
    conn.commit()
    nulls = canonical_reference_integrity(conn)["relationships"]["signals.event_id"]
    outcomes.append({
        "control": "counts a NULL reference as NULL, not as dangling",
        "passed": nulls.get("null_references") == 1
                  and nulls.get("dangling_rows") == 0,
        "detail": {"null_references": nulls.get("null_references"),
                   "dangling_rows": nulls.get("dangling_rows")},
    })
    conn.close()

    # A clean canonical database must read zero, or the check is simply
    # reporting the row count under another name.
    conn = _canonical_database()
    for table, _column in CANONICAL_REFERENCES:
        _reference_row(conn, table, "ce-live", "ok")
    conn.commit()
    clean_canonical = canonical_reference_integrity(conn)
    outcomes.append({
        "control": "valid canonical references read zero dangling",
        "passed": clean_canonical["total_dangling_rows"] == 0
                  and clean_canonical["relationships_assessed"] == 3,
        "detail": {"total_dangling": clean_canonical["total_dangling_rows"],
                   "assessed": clean_canonical["relationships_assessed"]},
    })
    conn.close()

    # A snapshot match must be reported as a CANDIDATE and must not make
    # the dangling count go down: nothing has been recovered.
    folder = tempfile.mkdtemp()
    try:
        snapshot_path = os.path.join(folder, "snapshot.db")
        snapshot = _canonical_database()
        snapshot.execute("""
            INSERT INTO canonical_events (canonical_event_id, event_type, category,
                attributes_json, lifecycle_state, corroboration_state)
            VALUES ('ce-vanished','earnings','corporate','{}','confirmed','single_source')
        """)
        snapshot.commit()
        disk = sqlite3.connect(snapshot_path)
        snapshot.backup(disk)
        disk.close()
        snapshot.close()

        conn = _canonical_database()
        _reference_row(conn, "signals", "ce-vanished", "bad")
        conn.commit()
        with_snapshot = canonical_reference_integrity(
            conn, snapshot_paths=[snapshot_path])["relationships"]["signals.event_id"]
        classification = with_snapshot["classification"]
        outcomes.append({
            "control": "a snapshot match is a recovery candidate, still dangling",
            "passed": (with_snapshot["dangling_rows"] == 1
                       and classification["recovery_candidates_in_snapshots"] == 1
                       and classification["no_evidence_found"] == 0),
            "detail": classification,
        })
        # Without a snapshot the same database must say NOT ASSESSED
        # rather than zero: "we did not look" is not "we found none".
        without = canonical_reference_integrity(
            conn)["relationships"]["signals.event_id"]["classification"]
        outcomes.append({
            "control": "no snapshot given reports not-assessed, not zero",
            "passed": without["recovery_candidates_in_snapshots"] is None
                      and without["no_evidence_found"] is None,
            "detail": without,
        })
        conn.close()
    finally:
        shutil.rmtree(folder)

    # The ledger checks must see a tampered chain and a consumed test.
    fake = tempfile.mkdtemp()
    try:
        path = os.path.join(fake, "ledger.jsonl")
        L.register(D20_TEST_ID, "fp", {}, path)
        L.append(D20_TEST_ID, L.OPENING, {}, path)
        state = ledger_state(path)
        outcomes.append({"control": "detects a consumed D20 test",
                         "passed": state["d20_state"] == "CONSUMED",
                         "detail": state})
        with open(path, encoding="utf-8") as handle:
            lines = handle.readlines()
        with open(path, "w", encoding="utf-8") as handle:
            handle.writelines(lines[:1] + [lines[1].replace("OPENING", "REGISTERED")])
        state = ledger_state(path)
        outcomes.append({"control": "detects a tampered ledger",
                         "passed": not state["intact"], "detail": state})
    finally:
        shutil.rmtree(fake)
    return outcomes


# ======================================================================
# CLI
# ======================================================================

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    add_db_arguments(parser, required=False,
                     help_text="database to audit (required unless --negative-controls); no default")
    parser.add_argument("--ledger", default=None,
                        help="protected-test ledger to check (required, no default: M02, "
                             "QB-202); always refused under MARKETLENS_TEST_HERMETIC=1")
    parser.add_argument("--negative-controls", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--snapshot", action="append", default=[], metavar="PATH",
        help="A preserved historical database to check dangling canonical ids "
             "against. Repeatable. Opened READ-ONLY. A match marks the id a "
             "RECOVERY CANDIDATE -- not recovered, and not recoverable.")
    parser.add_argument(
        "--fail-on-dangling-references", action="store_true",
        help="Promote dangling canonical references to findings, so the exit "
             "code reflects them. Off by default: the known historical "
             "orphans are not fixable before T6 and would make this command "
             "permanently red.")
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)

    if not args.ledger:
        parser.error("--ledger is required (no default path: M02, QB-202)")
    ledger_path = guard_path(args.ledger, allow_protected=["ledger"],
                             purpose="read the protected-test ledger")

    if args.negative_controls:
        outcomes = negative_controls(now, ledger_path)
        for item in outcomes:
            print("%-4s %s" % ("PASS" if item["passed"] else "FAIL", item["control"]))
        failed = [o for o in outcomes if not o["passed"]]
        print("negative controls: %d/%d passed" % (len(outcomes) - len(failed),
                                                    len(outcomes)))
        return 2 if failed else 0

    allow = allow_from_args(args, RESEARCH_CATEGORIES)
    db_path = resolve_db_path(args.db, apply=False, allow_protected=allow)
    snapshots = [guard_path(p, allow_protected=allow, purpose="open the snapshot")
                 for p in args.snapshot]
    report = audit(open_copy(db_path), now=now, ledger_path=ledger_path,
                   snapshot_paths=snapshots,
                   fail_on_dangling_references=args.fail_on_dangling_references)
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        for group, checks in report["subsystems"].items():
            for key, value in checks.items():
                print("%-13s %-55s %s" % (group, key, value))
        for key, value in report["phase_25_9d"].items():
            print("%-13s %-55s %s" % ("phase_25_9d", key, value))
        print_canonical_references(report["canonical_references"])
        print("%-13s %-55s %s" % ("boundary", "research_writes_outside_scope",
                                  len(report["write_boundary_offenders"])))
        print("%-13s %-55s %s" % ("ledger", "chain_intact", report["ledger"]["intact"]))
        print("%-13s %-55s %s" % ("ledger", "d20_state", report["ledger"]["d20_state"]))
        print("RESEARCH INTEGRITY: %s%s"
              % ("CLEAN" if report["clean"] else
                 "%d FINDING(S)" % len(report["findings"]),
                 dangling_reference_notice(report["canonical_references"])))
    return 0 if report["clean"] else 1


if __name__ == "__main__":
    sys.exit(main())
