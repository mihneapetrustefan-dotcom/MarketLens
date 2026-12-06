"""
Runs Phase 5 (Event Fusion) over the event reports persisted by
Phase 4, and stores the canonical events it produces.

PIPELINE THIS SCRIPT CONNECTS
------------------------------
    events (Phase 4 = EVENT REPORTS, one per article-claim)
        -> EventReport wrappers
        -> FusionEngine.process_batch  (blocking -> scoring ->
           decision -> merge -> corroboration -> contradiction ->
           timeline)
        -> canonical_events + decisions + contradictions + timeline
           + review cases

WHY THE INPUT IS REPORT-LEVEL
------------------------------
Fusion counts INDEPENDENT SOURCES. If Phase 4 had already collapsed
three articles about one acquisition into a single row, fusion would
see one report and could never count three sources. populate_events.py
therefore writes one row per (article, event_type), and the collapsing
happens here — which is the whole point of the phase.

SOURCE CATEGORY IS DERIVED, NOT INVENTED
-----------------------------------------
SourceCategory feeds quality scoring. It is mapped from the article's
source name through an explicit, inspectable table below. Anything not
in that table is UNKNOWN — never guessed into a flattering category.

LINEAGE IS LEFT UNKNOWN, ON PURPOSE
------------------------------------
EventReport.is_independent() returns True only for a lineage
explicitly marked ORIGINAL_REPORT. The legacy corpus carries no
syndication information, so this script attaches NO lineage at all.
The consequence is stated plainly rather than papered over:
independent_source_count will be 0 for every canonical event, and
corroboration states will be conservative. Inventing lineage to make
the numbers look better would be fabricating provenance.

SAFETY
------
- Schema creation is CREATE TABLE IF NOT EXISTS.
- `events` and its child tables are read-only inputs.
- --dry-run (the default) runs the whole fusion in memory and reports
  the outcome without writing.
- Re-running is safe: decision ids are derived from report ids, and
  every write is keyed on a stable primary key. M03 (WP-2): contradictions
  carry a deterministic id and are never rewritten (QB-044); review cases
  never lose `resolved` / `created_at` (QB-045); `corroboration-v2` is
  stored beside v1 in `canonical_event_corroboration` (QB-046).
  `fusion_timeline` is unchanged (D5).
- TD-35 Stage 2 scope C: a FAIL-CLOSED input gate runs first on every
  invocation. Input is admitted only from the latest populate_events run
  whose output transaction committed, in a confirmed state, with its
  staged digest re-verified against the current report tables. The
  former one-time `legacy_unattributed` bootstrap is RETIRED (TD-35 B-5):
  a database with no populate_events run is rejected, with no flag or
  environment variable that restores it. Rejection exits 3 and writes nothing
  canonical. A successful --apply records the consumed run in
  `pipeline_run_consumption`, in the same transaction as the output.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import sqlite3
import sys
from collections import Counter
from typing import List, Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db
from src.data_access.event_repository import EventRepository, initialize_event_schema
from src.data_access.fusion_schema import initialize_fusion_schema
from src.domain.fusion_models import EventReport, SourceCategory
from src.events import identity
from src.events.content_hash import FUSION_DECISION_RECIPE, fusion_decisions_equal
from src.events.retention import delete_canonical_events, plan_canonical_retention
from src.fusion.corroboration import (
    DENIAL_MARKER_VERSIONS, DENIAL_MARKERS_V1, determine_corroboration_state_v2,
)
from src.fusion.engine import FusionEngine
from src.fusion.resolutions import (
    initialize_resolution_schema, resolution_states, stable_contradiction_id, store_corroboration,
)
from src.data_access.connection import open_pipeline_db
from src.pipeline import fusion_input_gate, run_ledger


# Measured on the real corpus; see the report at the end of this run.
ESTIMATED_BYTES_PER_CANONICAL = 2600

#: Explicit, inspectable mapping. Substring match on the article's
#: source name, first hit wins. Absent -> UNKNOWN.
SOURCE_CATEGORY_RULES = [
    ("reuters", SourceCategory.MAJOR_FINANCIAL_PRESS),
    ("bloomberg", SourceCategory.MAJOR_FINANCIAL_PRESS),
    ("financial times", SourceCategory.MAJOR_FINANCIAL_PRESS),
    ("wall street journal", SourceCategory.MAJOR_FINANCIAL_PRESS),
    ("cnbc", SourceCategory.MAJOR_FINANCIAL_PRESS),
    ("marketwatch", SourceCategory.MAJOR_FINANCIAL_PRESS),
    ("barron", SourceCategory.MAJOR_FINANCIAL_PRESS),
    ("investing.com", SourceCategory.SPECIALIZED_PRESS),
    ("seeking alpha", SourceCategory.ANALYST_COMMENTARY),
    ("benzinga", SourceCategory.SPECIALIZED_PRESS),
    ("techcrunch", SourceCategory.SPECIALIZED_PRESS),
    ("sec.gov", SourceCategory.REGULATORY_FILING),
]


def categorize_source(source_name: Optional[str]) -> SourceCategory:
    """Map a source name to a category, or UNKNOWN if unrecognized."""
    if not source_name:
        return SourceCategory.UNKNOWN
    lowered = source_name.lower()
    for needle, category in SOURCE_CATEGORY_RULES:
        if needle in lowered:
            return category
    return SourceCategory.UNKNOWN


def decision_id_for(report_id: str) -> str:
    """Stable decision id, so re-running rewrites rather than appends."""
    return f"fd-{hashlib.sha1(report_id.encode('utf-8')).hexdigest()[:16]}"


def canonical_id_for(report_ids: List[str]) -> str:
    """
    Stable id for a canonical event, derived from the reports it fuses.

    FusionEngine mints canonical_event_id with uuid4() and starts from
    an empty in-memory state on every run, so persisting its ids
    directly would create a fresh duplicate set each time. The
    occurrence itself, however, is identified by the set of reports
    that describe it, so hashing that set gives a stable key.

    CONSEQUENCE, STATED PLAINLY: if a later run attaches an additional
    report to a group, the group's id changes. That is why persist()
    prunes canonical rows absent from the current run — the fusion
    output is a derived view over `events`, and a half-updated view
    would be worse than a recomputed one. The underlying reports in
    `events` are never touched.
    """
    joined = "|".join(sorted(report_ids))
    return f"ce-{hashlib.sha1(joined.encode('utf-8')).hexdigest()[:16]}"


def load_reports(conn: sqlite3.Connection, limit: Optional[int]) -> List[EventReport]:
    """Rehydrate Phase 4 rows as EventReports, newest first."""
    repo = EventRepository(conn)
    conn.row_factory = sqlite3.Row
    # Secondary sort on event_id: publication_time has ties, and fusion
    # grouping depends on processing order, so an unstable sort would
    # make the whole run non-reproducible.
    sql = "SELECT event_id FROM events ORDER BY publication_time DESC, event_id"
    params: List[object] = []
    if limit:
        sql += " LIMIT ?"
        params.append(limit)

    reports = []
    ordered = [row["event_id"] for row in conn.execute(sql, params).fetchall()]
    # M04 (QB-057): one batched hydration instead of five queries per report;
    # the order (and every child list's order) is unchanged.
    events = repo.get_many(ordered)
    for event_id in ordered:
        event = events.get(event_id)
        if event is None:
            continue
        source_name = event.evidence[0].source_name if event.evidence else None
        reports.append(EventReport(
            report_id=event.event_id,
            structured_event=event,
            source_category=categorize_source(source_name),
            # lineage deliberately omitted — see module docstring.
        ))
    return reports


class UnmappedCanonicalReference(RuntimeError):
    """M04 (QB-058): fusion output names a canonical event this run did not produce."""


def persist(conn: sqlite3.Connection, engine: FusionEngine,
            loaded_report_ids: Optional[set] = None,
            identity_scheme: str = identity.SCHEME_REPORT_SET) -> int:
    """
    Write the fusion output. Returns the number of stale canonical rows
    pruned.

    Every engine-minted uuid is remapped to a deterministic id first,
    so the whole write is idempotent.

    `loaded_report_ids` is the set of reports this run actually fused.
    It matters under `--limit`: a canonical row whose reports still
    exist in `events` but were not loaded was never re-examined, so
    its absence from this run's output is not evidence about it. Pass
    None only when every report was loaded.

    `identity_scheme` selects how ids are derived (TD-20 / Design D,
    task T4). It DEFAULTS TO THE LEGACY SCHEME, so this function's
    behaviour is unchanged unless a caller asks otherwise -- switching
    the default would remap every live canonical id on the next
    scheduled run, which is a production migration and not T4's to
    make. See `src/events/identity.py`.

    Whichever scheme is used, every id written is REGISTERED in
    `canonical_event_identity`. That is additive evidence about ids
    this run produced anyway, it is idempotent, and it is what lets
    retention protect them (`KEEP_IDENTITY_EVIDENCE`).
    """
    assignments = {
        event.canonical_event_id: identity.assign_identity(
            report_ids=list(event.report_ids),
            fingerprint=event.fingerprint,
            event_time=event.event_time,
            scheme=identity_scheme)
        for event in engine.canonical_events.values()
    }
    id_map = {engine_id: assignment.canonical_event_id
              for engine_id, assignment in assignments.items()}
    current_ids = set(id_map.values())

    # M04 (QB-058): FAIL CLOSED before any write. A decision, contradiction or
    # review case naming an engine id with no persisted canonical row used to
    # be written with canonical_event_id NULL (`id_map.get`), silently
    # detaching it. Such a run is refused instead and nothing is written.
    # (fusion_timeline is frozen by D5 and not part of this check.)
    unmapped = sorted({str(ref) for ref in
                       [d.canonical_event_id for d in engine.decisions]
                       + [c.canonical_event_id for c in engine.contradictions]
                       + [r.canonical_event_id for r in engine.review_cases]
                       if ref is not None and ref not in id_map})
    if unmapped:
        raise UnmappedCanonicalReference(
            f"{len(unmapped)} engine canonical id(s) referenced by decisions, contradictions or review "
            f"cases have no canonical event in this run (e.g. {unmapped[:3]}); nothing was written")

    # Prune canonical rows this run superseded. Reports in `events` are
    # never touched.
    #
    # Pruning here is legitimate in a way the `events` sweep was not:
    # a canonical row is a DERIVED VIEW keyed on the set of reports it
    # fuses, so when a report joins or leaves a group the id changes by
    # design and the old row is a stale view of inputs that were fully
    # re-fused. That is positive evidence. What is NOT evidence is a
    # row whose reports this run did not load at all — see
    # src/events/retention.py.
    # Canonical rows whose identity is recorded are history, not a
    # stale view, and are kept (TD-20 / Design D, task T4). Reads zero
    # until identities have actually been registered, so this changes
    # nothing on a database that has never run T4's registration.
    plan = plan_canonical_retention(
        conn, produced_ids=current_ids, loaded_report_ids=loaded_report_ids,
        protected_ids=identity.ids_with_lineage(conn))
    stale = plan.to_delete
    delete_canonical_events(conn, stale)
    if plan.to_keep:
        print(f"  pastrate {len(plan.to_keep):,} randuri canonice neexaminate "
              f"de aceasta rulare")

    for event in engine.canonical_events.values():
        cid = id_map[event.canonical_event_id]
        geo = event.geography
        conn.execute("""
            INSERT OR REPLACE INTO canonical_events (
                canonical_event_id, event_type, category, subtype, title, geography_json,
                attributes_json, first_reported_at, last_updated_at, event_time,
                lifecycle_state, corroboration_state, independent_source_count,
                total_report_count, has_contradictions, quality_confidence, fingerprint
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            cid, event.event_type.value, event.category.value,
            event.subtype, event.title,
            json.dumps(geo.__dict__) if geo else None,
            json.dumps({k: str(v) for k, v in event.attributes.items()}),
            _iso(event.first_reported_at), _iso(event.last_updated_at), _iso(event.event_time),
            event.lifecycle_state.value, event.corroboration_state.value,
            event.independent_source_count, event.total_report_count,
            int(event.has_contradictions), event.quality_confidence, event.fingerprint,
        ))
        for p in event.participants:
            conn.execute("""
                INSERT OR REPLACE INTO canonical_event_participants
                (canonical_event_id, entity_id, role, entity_type, resolution_confidence)
                VALUES (?,?,?,?,?)
            """, (cid, p.entity_id, p.role.value, p.entity_type, p.resolution_confidence))
        for report_id in event.report_ids:
            conn.execute(
                "INSERT OR IGNORE INTO canonical_event_reports (canonical_event_id, report_id) VALUES (?,?)",
                (cid, report_id))

        # Register the identity (TD-20 / Design D, task T4). Idempotent,
        # and it never overwrites: a conflicting registration raises
        # rather than editing an established identity.
        identity.register_identity(conn, assignments[event.canonical_event_id],
                                   note="written by fuse_events")

        # A RENAME IS RECORDED ONLY ON EVIDENCE OBSERVED IN THIS RUN.
        #
        # When the fingerprint scheme gives this occurrence a different
        # id from the one its own report set would have produced, and
        # that legacy row is actually present, both ids are derivable
        # from the same membership right here -- that is the verified
        # evidence, not an inference about history. No alias is ever
        # created for a dangling reference whose membership cannot be
        # re-derived.
        legacy_id = canonical_id_for(event.report_ids)
        if legacy_id != cid and _canonical_row_exists(conn, legacy_id):
            identity.record_transition(
                conn, transition_type="rename",
                predecessors=[legacy_id], successors=[cid],
                reason=("identity re-anchored from the report set to the "
                        "occurrence fingerprint (Design D)"),
                evidence={"old_canonical_event_id": legacy_id,
                          "new_canonical_event_id": cid,
                          "fingerprint": event.fingerprint,
                          "report_ids": sorted(event.report_ids),
                          "observed_by": "fuse_events.persist"},
                recorded_by="fuse_events", source_context="identity_scheme=fingerprint")

    # TD-35 Stage 1 (owner decision D8): keep the FIRST decided_at of a
    # decision that is unchanged under `fusion-decision-eq-v1`
    # (src/events/content_hash.py). A changed decision -- different
    # canonical id, state, method, candidate count, score (6 dp) or
    # reason -- gets this run's time. INSERT OR REPLACE is unchanged.
    decision_first_seen: Counter = Counter()
    # M04 (QB-057): the stored decisions are read once, not once per decision.
    stored_decisions = {}
    decision_ids = [decision_id_for(d.report_id) for d in engine.decisions]
    for start in range(0, len(decision_ids), 500):
        part = decision_ids[start:start + 500]
        for row in conn.execute(
                "SELECT decision_id, canonical_event_id, state, score, method, reason, candidate_count, "
                f"decided_at FROM fusion_decisions WHERE decision_id IN ({','.join('?' * len(part))})", part):
            stored_decisions[row[0]] = tuple(row[1:])
    for d in engine.decisions:
        decision_id = decision_id_for(d.report_id)
        new = {"canonical_event_id": id_map.get(d.canonical_event_id), "state": d.state.value,
               "score": d.score.score() if d.score else None,
               "method": d.method.value if d.method else None,
               "reason": d.reason, "candidate_count": d.candidate_count}
        decided_at = _iso(d.decided_at)
        stored = stored_decisions.get(decision_id)
        if stored is None:
            decision_first_seen["new"] += 1
        else:
            old = dict(zip(("canonical_event_id", "state", "score", "method", "reason",
                            "candidate_count"), stored[:6]))
            if fusion_decisions_equal(old, new) and stored[6]:
                decided_at = stored[6]
                decision_first_seen["unchanged"] += 1
            else:
                decision_first_seen["changed"] += 1
        conn.execute("""
            INSERT OR REPLACE INTO fusion_decisions
            (decision_id, report_id, canonical_event_id, state, score, method, reason, candidate_count, decided_at)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (
            decision_id, d.report_id,
            new["canonical_event_id"], new["state"], new["score"], new["method"],
            new["reason"], new["candidate_count"], decided_at,
        ))
    print(f"Decizii de fuziune ({FUSION_DECISION_RECIPE}): "
          f"{decision_first_seen['unchanged']:,} decided_at pastrat, "
          f"{decision_first_seen['changed']:,} schimbate, {decision_first_seen['new']:,} noi")

    # M03 (QB-044): the engine mints contradiction ids with uuid4, so the old
    # INSERT OR REPLACE never matched and every run appended a new duplicate
    # set. The id is now derived from what the contradiction IS, and an
    # existing row is never rewritten (its first detection time is kept).
    # Legacy duplicates stay; `fusion_contradictions_dedup_v1` collapses them.
    initialize_resolution_schema(conn)
    contradictions_by_event = {}
    for c in engine.contradictions:
        persisted_canonical = id_map.get(c.canonical_event_id)
        stable_id = stable_contradiction_id(persisted_canonical, c.contradiction_type.value,
                                            c.field_name, c.report_id_a, c.report_id_b)
        contradictions_by_event.setdefault(c.canonical_event_id, []).append((stable_id, c))
        conn.execute("""
            INSERT INTO fusion_contradictions
            (contradiction_id, canonical_event_id, contradiction_type, field_name, description, detected_at)
            VALUES (?,?,?,?,?,?)
            ON CONFLICT (contradiction_id) DO NOTHING
        """, (stable_id, persisted_canonical, c.contradiction_type.value,
              c.field_name, c.description, _iso(c.detected_at)))

    # M03 (QB-046): `corroboration-v2` -- the v1 recipe with RESOLVED
    # contradictions filtered out -- stored BESIDE v1. The v1 column written
    # above (`canonical_events.corroboration_state`) is unchanged.
    resolved_by_id = resolution_states(conn)
    engine_reports = getattr(engine, "reports", None) or {}
    for event in engine.canonical_events.values():
        flagged = [dataclasses.replace(c, resolved=resolved_by_id.get(stable_id, False))
                   for stable_id, c in contradictions_by_event.get(event.canonical_event_id, [])]
        reports = [engine_reports[r] for r in event.report_ids if r in engine_reports]
        if not reports:
            continue          # the reports are not available here: no state is derived (never guessed)
        resolved_count = sum(1 for c in flagged if c.resolved)
        store_corroboration(conn, id_map[event.canonical_event_id],
                            determine_corroboration_state_v2(reports, flagged).value,
                            len(flagged) - resolved_count, resolved_count)
    if stale:
        # The derived v2 state of a canonical row pruned above is a view of
        # that row; it goes with it (the resolutions table is never touched).
        conn.executemany("DELETE FROM canonical_event_corroboration WHERE canonical_event_id = ?",
                         [(s,) for s in stale])

    for t in engine.timeline:
        # Timeline entry ids are uuid-minted per run; derive a stable id
        # from the canonical event, entry type and report so re-running
        # rewrites the same rows.
        stable_entry = f"tl-{hashlib.sha1(f'{id_map.get(t.canonical_event_id)}|{t.entry_type.value}|{t.report_id}'.encode()).hexdigest()[:16]}"
        conn.execute("""
            INSERT OR REPLACE INTO fusion_timeline
            (entry_id, canonical_event_id, entry_type, occurred_at, description, report_id, old_value, new_value)
            VALUES (?,?,?,?,?,?,?,?)
        """, (stable_entry, id_map.get(t.canonical_event_id), t.entry_type.value, _iso(t.occurred_at),
              t.description, t.report_id, t.old_value, t.new_value))

    for r in engine.review_cases:
        stable_review = f"rev-{hashlib.sha1(f'{r.report_id}|{r.reason.value}'.encode()).hexdigest()[:16]}"
        # M03 (QB-045): an upsert that NEVER touches `resolved` or
        # `created_at`. A person's resolution and the first detection time
        # survive every re-run (the old INSERT OR REPLACE reset both).
        conn.execute("""
            INSERT INTO fusion_review_cases
            (review_id, reason, report_id, canonical_event_id, description, created_at, resolved)
            VALUES (?,?,?,?,?,?,0)
            ON CONFLICT (review_id) DO UPDATE SET
                reason = excluded.reason,
                report_id = excluded.report_id,
                canonical_event_id = excluded.canonical_event_id,
                description = excluded.description
        """, (stable_review, r.reason.value, r.report_id, id_map.get(r.canonical_event_id),
              r.description, _iso(r.created_at)))

    conn.commit()
    return len(stale)


def _canonical_row_exists(conn: sqlite3.Connection, canonical_id: str) -> bool:
    return conn.execute("SELECT 1 FROM canonical_events WHERE canonical_event_id = ?",
                        (canonical_id,)).fetchone() is not None


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_db_arguments(parser)
    parser.add_argument("--limit", type=int, default=None,
                        help="Max reports to fuse, newest first.")
    parser.add_argument("--max-db-mb", type=float, default=1400.0,
                        help="Refuse to write if the projected size exceeds this "
                             "(MB). See populate_events.py -- the old 96 MB "
                             "default protected a 100 MB git limit the database "
                             "no longer lives under.")
    parser.add_argument("--apply", action="store_true",
                        help="Actually write. Without this the script is a dry run.")
    parser.add_argument(
        "--identity-scheme", choices=identity.IDENTITY_SCHEMES,
        default=identity.SCHEME_REPORT_SET,
        help="How canonical event ids are derived. 'report_set' (the default) is "
             "the legacy scheme and keeps every existing id. 'fingerprint' is "
             "Design D's stable identity: it anchors on the occurrence instead "
             "of the report set, and leaves an unknown-time event EXPLICITLY "
             "UNRESOLVED rather than guessing. Switching it REMAPS existing "
             "canonical ids and is a production migration -- do not pass it "
             "against an operational database without owner approval.")
    parser.add_argument(
        "--denial-markers", choices=DENIAL_MARKER_VERSIONS, default=DENIAL_MARKERS_V1,
        help="Denial/cancellation/retraction recipe. v1 (default) is unchanged; "
             "denial-markers-v2 (word boundaries, negation window, no forced merge) "
             "is allowed in a dry run only (M03, QB-047).")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"EROARE: baza nu exista: {args.db}")
        return 1

    size_before = os.path.getsize(args.db)
    print(f"Baza          : {args.db}")
    print(f"Marime curenta: {size_before / 1024 / 1024:.2f} MB")

    if args.denial_markers != DENIAL_MARKERS_V1 and args.apply:
        # M03 (QB-047): denial-markers-v2 changes WHICH reports fuse and the
        # canonical rows it would write would replace the v1 rows. It is a
        # dry-run comparison only until the owner promotes it (OG-1).
        print(f"REFUZ: --denial-markers {args.denial_markers} is a dry-run comparison only; "
              f"writing it would overwrite the v1 canonical events (owner decision OG-1).")
        return 2
    # M03 (QB-189): the shared helper, built on M02's resolve_db (same
    # read-only / in-memory dry-run semantics), adds busy_timeout + FK pragma.
    conn = open_pipeline_db(args.db, apply=args.apply, allow_protected=allow_from_args(args),
                            scratch=True)
    # M02 (QB-194): without --apply `conn` is an in-memory copy of the file,
    # which was opened read-only (mode=ro); this DDL and commit reach the
    # database file only with --apply.
    initialize_event_schema(conn)
    initialize_fusion_schema(conn)
    conn.commit()

    # ---- TD-35 Stage 2 scope C: FAIL-CLOSED INPUT GATE ------------------
    # Runs on EVERY invocation (dry run and --apply, pipeline or
    # standalone); there is no flag that skips it. Before a single report
    # is loaded it reconciles populate_events runs, selects the latest run
    # whose T1 committed, requires a confirmed state, and re-verifies its
    # staged digest against the CURRENT report tables
    # (src/pipeline/fusion_input_gate.py). The verification, the report
    # load and the fusion output then share ONE transaction, so the
    # snapshot verified is the snapshot fused. On rejection nothing
    # canonical is written and the exit code is 3.
    try:
        prepared = fusion_input_gate.prepare_ledger(conn, apply=args.apply)
        if prepared["settled"]:
            print(f"Reconciliere populate_events: {prepared['settled']}")
        conn.execute("BEGIN")
        admitted = fusion_input_gate.admit(conn, prepared)
    except (fusion_input_gate.FusionInputRejected, run_ledger.LedgerError, sqlite3.Error) as exc:
        reason = getattr(exc, "reason", type(exc).__name__)
        detail = getattr(exc, "detail", str(exc))
        if conn.in_transaction:
            conn.rollback()
        conn.close()
        print(f"REFUZ INTRARE FUZIUNE ({reason}): {detail}")
        print("Nimic canonic nu a fost scris (canonical_events, fusion_decisions, fusion_timeline "
              "neatinse). Fara revenire la rapoartele curente neconfirmate.")
        return 3
    print(f"Poarta intrare fuziune: {admitted.describe()}")

    reports = load_reports(conn, args.limit)
    print(f"Rapoarte de eveniment incarcate: {len(reports):,}")
    # Manifest v2: every loaded report must be attributed by the verified
    # manifest (same transaction, before any fusion work). Same refusal.
    try:
        fusion_input_gate.check_loaded(admitted, [r.structured_event for r in reports],
                                       limited=bool(args.limit))
    except fusion_input_gate.FusionInputRejected as exc:
        conn.rollback()
        conn.close()
        print(f"REFUZ INTRARE FUZIUNE ({exc.reason}): {exc.detail}")
        print("Nimic canonic nu a fost scris (canonical_events, fusion_decisions, fusion_timeline "
              "neatinse). Fara revenire la rapoartele curente neconfirmate.")
        return 3

    cat_counts = Counter(r.source_category.value for r in reports)
    print("Categorii de sursa:")
    for c, n in cat_counts.most_common():
        print(f"  {c:26s} {n:>6,}")

    engine = FusionEngine(denial_markers_version=args.denial_markers)
    events, stats = engine.process_batch(reports)

    if stats.errors:
        # FAIL CLOSED (2026-11-12). The engine keeps a batch alive past a
        # report it cannot process and only COUNTS it (`stats.errors`); this
        # script used to ignore that count and persist. The failed report
        # then silently vanished from every canonical event, the report-set
        # identities around it changed, and retention could prune the
        # canonical row it used to support -- all with exit code 0. Every
        # loaded report was verified by the input gate, so a failure here is
        # an engineering defect, not bad input: nothing is written, in a
        # dry run or with --apply, and the exit code says so.
        if conn.in_transaction:
            conn.rollback()
        conn.close()
        print(f"EROARE FUZIUNE: {stats.errors:,} din {len(reports):,} rapoarte nu au putut fi procesate "
              f"(vezi mesajele 'Fusion failed for report' din jurnal). Nimic canonic nu a fost scris: "
              f"un rezultat partial ar schimba in tacere identitatile canonice.")
        return 1

    corr_counts = Counter(e.corroboration_state.value for e in engine.canonical_events.values())
    life_counts = Counter(e.lifecycle_state.value for e in engine.canonical_events.values())

    print()
    print(f"Evenimente canonice        : {len(engine.canonical_events):,}")
    print(f"Rata de colapsare          : {len(reports):,} rapoarte -> {len(engine.canonical_events):,} evenimente")
    print(f"Decizii de fuziune         : {len(engine.decisions):,}")
    print(f"Contradictii detectate     : {len(engine.contradictions):,}")
    print(f"Cazuri pentru revizuire    : {len(engine.review_cases):,}")
    print(f"Intrari cronologie         : {len(engine.timeline):,}")
    print("Stare de corroborare:")
    for c, n in corr_counts.most_common():
        print(f"  {c:26s} {n:>6,}")
    print("Stare ciclu de viata:")
    for c, n in life_counts.most_common():
        print(f"  {c:26s} {n:>6,}")

    projected = size_before + len(engine.canonical_events) * ESTIMATED_BYTES_PER_CANONICAL
    print()
    print(f"Proiectie marime : {projected / 1024 / 1024:.2f} MB (prag {args.max_db_mb:.1f} MB)")

    if projected / 1024 / 1024 > args.max_db_mb:
        print("REFUZ: proiectia depaseste pragul. Nimic nu a fost scris.")
        conn.close()
        return 2

    if not args.apply:
        print("DRY RUN — nimic nu a fost scris. Adaugati --apply pentru a scrie.")
        conn.close()
        return 0

    # The reports actually fused. Under `--limit` this is a subset, and
    # persist() must not retire canonical rows built from reports it
    # never looked at.
    #
    # The consumption record is written in the SAME transaction that
    # persist() commits, so it exists if and only if the output does.
    try:
        consumption = fusion_input_gate.record_consumption(
            conn, admitted, [r.structured_event for r in reports])
        pruned = persist(conn, engine, loaded_report_ids={r.report_id for r in reports},
                         identity_scheme=args.identity_scheme)
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        conn.close()
        raise
    conn.close()
    print(f"Consum inregistrat: {consumption['consumption_id']} <- "
          f"{consumption['consumed_run_id'] or 'NULL'} ({consumption['consumed_state']}); "
          f"intrare {consumption['input_report_count']:,} rapoarte, "
          f"{consumption['unattributed_report_count']:,} neatribuite rularii consumate")
    size_after = os.path.getsize(args.db)
    print(f"SCRIS: {len(engine.canonical_events):,} evenimente canonice"
          + (f", {pruned:,} randuri invechite curatate" if pruned else ""))
    print(f"Marime dupa: {size_after / 1024 / 1024:.2f} MB "
          f"(+{(size_after - size_before) / 1024 / 1024:.2f} MB)")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        raise SystemExit(main())
