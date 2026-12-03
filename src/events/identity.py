"""
src/events/identity.py
------------------------------------
Stable canonical event identity, and the recording of identity
transitions (TD-20, Design D, task T4).

THE DEFECT THIS REPLACES
------------------------
`fuse_events.canonical_id_for(report_ids)` keys a canonical event's
identity on the SET OF REPORTS that describe it:

    ce-<sha1("|".join(sorted(report_ids)))>

So attaching one more report to a group changes the group's id. Four
durable consumers treat that id as a persistent key, and the result was
1,166 of 1,303 research observations, 1,166 of 1,303 event studies and
421 of 545 signals pointing at a canonical event that no longer exists
(docs/CLEAN_ROWS_FEATURE_ATTRITION_DIAGNOSTIC_2026_11_04.md).

THE REPLACEMENT
---------------
Identity is anchored on the OCCURRENCE, via the fingerprint that
`src/events/fingerprint.py` already computes and `canonical_events`
already stores:

    event_type | sorted(primary+secondary entity ids) | 3-day time bucket

Adding a report about the same occurrence changes none of those three
inputs, so the id holds. Report membership becomes EVIDENCE about an
occurrence rather than the NAME of one -- which is the whole conceptual
correction.

THE UNKNOWN-TIME GUARD, AND WHY IT IS NOT OPTIONAL
--------------------------------------------------
`_time_bucket(None)` returns the literal string "unknown", so every
unknown-time event sharing a type and entity set collapses into ONE
bucket. Measured across three corpora (1,774 canonical events), that
produces a 0.34-0.38% collision rate, and EVERY colliding event was an
`earnings` row with a NULL `event_time`.

So an unknown event time does NOT get a fingerprint-anchored identity.
It gets an explicitly unresolved identity, carrying its report set:

    ce-unresolved-<sha1("|".join(sorted(report_ids)))>

That id is stable (so re-runs are idempotent) and makes no claim about
which occurrence it is. A missing event is never replaced with a
guessed one; an unresolved identity stays explicitly unresolved. No
placeholder time bucket is ever substituted.

WHAT THIS MODULE DOES NOT DO
----------------------------
It does not switch the pipeline over. `scripts/fuse_events.py` selects
a scheme explicitly and defaults to the legacy one, because flipping
the default would remap the 137 live canonical ids on the next
scheduled run -- a migration against the production database, which T4
is not authorized to perform. See the T4 report, "Database and
migration safety".

It also resolves nothing. `successors_of` / `predecessors_of` read the
lineage for auditing and tests; no production consumer is rewired to
them in T4.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from src.data_access.canonical_identity_schema import (
    IDENTITY_BASES,
    TRANSITION_TYPES,
)

#: Identity schemes `assign_identity` can be asked for.
#: `report_set` is what every id issued before Design D used, and
#: remains the pipeline default until the switch is approved.
SCHEME_REPORT_SET = "report_set"
SCHEME_FINGERPRINT = "fingerprint"
IDENTITY_SCHEMES = (SCHEME_REPORT_SET, SCHEME_FINGERPRINT)

#: Transition shapes. A merge has many predecessors and one successor;
#: a split has one predecessor and many successors. Treating every
#: transition as one-to-one would silently lose one side of each.
_MANY_TO_ONE = ("merge",)
_ONE_TO_MANY = ("split",)
_ONE_TO_ONE = ("rename", "identity_correction", "supersession")

#: Only a supersession may record a predecessor with no successor: a
#: retirement is an honest outcome, and inventing a successor to fill
#: the column would be the opposite.
_MAY_RETIRE = ("supersession",)


class IdentityError(RuntimeError):
    """Base class, so callers can catch the whole family."""


class IdentityConflict(IdentityError):
    """An identity row exists and says something different."""


class AliasConflict(IdentityError):
    """An alias would give one predecessor two different successors."""


class TransitionRejected(IdentityError):
    """The transition is malformed, unsupported or unevidenced."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: Optional[datetime]) -> str:
    return (moment or _now()).isoformat()


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _joined(report_ids: Iterable[str]) -> str:
    return "|".join(sorted(report_ids))


def _evidence_default(value: Any) -> str:
    """
    Serialise the few non-JSON types that carry real meaning, and
    refuse everything else.

    A blanket `default=str` would make any object "serialisable" by
    writing its repr -- so `<object object at 0x000001D4>` would land in
    the evidence column and be indistinguishable, later, from a fact.
    Evidence that cannot be read back is not evidence, so an unknown
    type raises and the transition is refused.
    """
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError("evidence values must be JSON types or datetimes, got %s"
                    % type(value).__name__)


# ======================================================================
# Identity derivation
# ======================================================================

def report_set_identity(report_ids: Iterable[str]) -> str:
    """
    The LEGACY id, byte-for-byte as `fuse_events.canonical_id_for`
    mints it. Reproduced here (not imported) so this module does not
    depend on a script, and asserted equal to it by test.
    """
    return "ce-%s" % _digest(_joined(report_ids))[:16]


def fingerprint_identity(fingerprint: str) -> str:
    """
    The Design-D id: anchored on the occurrence fingerprint.

    Deliberately carries the same `ce-` prefix and width as a legacy id
    rather than a distinguishing one. Design D specifies
    `ce-sha1(fingerprint)`, and the basis belongs in
    `canonical_event_identity.identity_basis`, which T2 added for
    exactly this purpose -- encoding it in the id too would put the
    same fact in two places and invite them to disagree.
    """
    if not fingerprint:
        raise TransitionRejected("a fingerprint-anchored identity needs a fingerprint")
    return "ce-%s" % _digest(fingerprint)[:16]


def unresolved_identity(report_ids: Iterable[str]) -> str:
    """
    An id that makes no claim about which occurrence this is.

    Keyed on the report set, so it is stable across re-runs, and
    prefixed so that it is obvious on sight -- including in a dangling
    reference, where the prefix tells an investigator that the identity
    was never asserted rather than lost.
    """
    return "ce-unresolved-%s" % _digest(_joined(report_ids))[:16]


@dataclass(frozen=True)
class IdentityAssignment:
    """What `assign_identity` decided, and on what basis."""
    canonical_event_id: str
    identity_basis: str
    resolution_state: str
    event_time_known: bool
    fingerprint: Optional[str] = None
    unresolved_reason: str = ""

    def __post_init__(self):
        if self.identity_basis not in IDENTITY_BASES:
            raise TransitionRejected("unknown identity basis: %s" % self.identity_basis)

    @property
    def is_resolved(self) -> bool:
        return self.resolution_state == "resolved"


def assign_identity(*, report_ids: Sequence[str], fingerprint: Optional[str] = None,
                    event_time: Optional[Any] = None,
                    scheme: str = SCHEME_REPORT_SET) -> IdentityAssignment:
    """
    Decide a canonical event's identity.

    `event_time` is the occurrence's time, or None when unknown. Only
    its presence is used; it is never parsed into a bucket here, so
    there is no path by which a missing time becomes a usable one.

    Under `SCHEME_FINGERPRINT` an unknown event time yields an
    EXPLICITLY UNRESOLVED identity rather than a fingerprint-anchored
    one. Under `SCHEME_REPORT_SET` the legacy id is returned unchanged,
    including for unknown-time events -- the legacy scheme never
    claimed occurrence identity, so there is nothing to guard.
    """
    if scheme not in IDENTITY_SCHEMES:
        raise TransitionRejected("unknown identity scheme: %s" % scheme)
    if not report_ids:
        raise TransitionRejected("an identity needs at least one report")

    event_time_known = event_time is not None

    if scheme == SCHEME_REPORT_SET:
        return IdentityAssignment(
            canonical_event_id=report_set_identity(report_ids),
            identity_basis="report_set",
            resolution_state="resolved",
            event_time_known=event_time_known,
            fingerprint=fingerprint or None,
        )

    if not event_time_known:
        # THE GUARD. No placeholder bucket, no manufactured identity.
        return IdentityAssignment(
            canonical_event_id=unresolved_identity(report_ids),
            identity_basis="unresolved",
            resolution_state="unresolved_unknown_time",
            event_time_known=False,
            fingerprint=fingerprint or None,
            unresolved_reason=(
                "event_time is unknown; a fingerprint time bucket would be "
                "the literal 'unknown' and would collide with every other "
                "unknown-time event of this type and entity set"),
        )

    if not fingerprint:
        return IdentityAssignment(
            canonical_event_id=unresolved_identity(report_ids),
            identity_basis="unresolved",
            resolution_state="unresolved_other",
            event_time_known=True,
            unresolved_reason="no fingerprint was computed for this event",
        )

    return IdentityAssignment(
        canonical_event_id=fingerprint_identity(fingerprint),
        identity_basis="fingerprint",
        resolution_state="resolved",
        event_time_known=True,
        fingerprint=fingerprint,
    )


# ======================================================================
# Registration
# ======================================================================

#: What `register_identity` did, so a caller can report it without
#: re-reading the row.
REGISTERED_CREATED = "created"
REGISTERED_UNCHANGED = "unchanged"


def register_identity(conn: sqlite3.Connection, assignment: IdentityAssignment, *,
                      code_commit: str = "", note: str = "",
                      now: Optional[datetime] = None) -> str:
    """
    Record an identity, idempotently, and never silently overwrite one.

    Re-registering the same assignment is a no-op returning
    `REGISTERED_UNCHANGED`. Registering a DIFFERENT basis, fingerprint
    or resolution state for an id that already has one raises
    `IdentityConflict`: canonical identity is immutable once
    established, so a change of mind is a TRANSITION to a new id, not
    an edit of the old row.
    """
    existing = conn.execute(
        "SELECT identity_basis, fingerprint, resolution_state, event_time_known "
        "FROM canonical_event_identity WHERE canonical_event_id = ?",
        (assignment.canonical_event_id,)).fetchone()

    if existing is not None:
        current = (existing[0], existing[1], existing[2], bool(existing[3]))
        proposed = (assignment.identity_basis, assignment.fingerprint,
                    assignment.resolution_state, assignment.event_time_known)
        if current == proposed:
            return REGISTERED_UNCHANGED
        raise IdentityConflict(
            "%s is already registered as %r; refusing to overwrite with %r. "
            "Record a transition to a new id instead."
            % (assignment.canonical_event_id, current, proposed))

    moment = _iso(now)
    conn.execute("""
        INSERT INTO canonical_event_identity (
            canonical_event_id, identity_basis, fingerprint, resolution_state,
            unresolved_reason, event_time_known, status, version,
            first_seen_at, updated_at, code_commit, note)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, (assignment.canonical_event_id, assignment.identity_basis,
          assignment.fingerprint, assignment.resolution_state,
          assignment.unresolved_reason, int(assignment.event_time_known),
          "active", 1, moment, moment, code_commit, note))
    return REGISTERED_CREATED


def identity_of(conn: sqlite3.Connection, canonical_event_id: str
                ) -> Optional[Dict[str, Any]]:
    """The registered identity row, or None. Read-only."""
    row = conn.execute(
        "SELECT canonical_event_id, identity_basis, fingerprint, resolution_state,"
        " unresolved_reason, event_time_known, status, supersedes_canonical_event_id,"
        " version, first_seen_at, updated_at, code_commit, note"
        " FROM canonical_event_identity WHERE canonical_event_id = ?",
        (canonical_event_id,)).fetchone()
    if row is None:
        return None
    keys = ("canonical_event_id", "identity_basis", "fingerprint", "resolution_state",
            "unresolved_reason", "event_time_known", "status",
            "supersedes_canonical_event_id", "version", "first_seen_at",
            "updated_at", "code_commit", "note")
    return dict(zip(keys, row))


# ======================================================================
# Transitions and aliases
# ======================================================================

def transition_id_for(transition_type: str, predecessors: Sequence[str],
                      successors: Sequence[str]) -> str:
    """
    A deterministic transition id.

    Derived from the type and both id sets, so recording the same
    transition twice is idempotent instead of producing a second row
    that says the same thing. Sets are sorted, so argument order does
    not create a different transition.
    """
    basis = "%s|%s|%s" % (transition_type, _joined(predecessors), _joined(successors))
    return "tr-%s" % _digest(basis)[:16]


@dataclass
class TransitionRecord:
    """What was written, for the caller's report."""
    transition_id: str
    transition_type: str
    predecessors: List[str] = field(default_factory=list)
    successors: List[str] = field(default_factory=list)
    created: bool = False
    edges_written: int = 0


def _validate_shape(transition_type: str, predecessors: Sequence[str],
                    successors: Sequence[str]) -> None:
    if transition_type not in TRANSITION_TYPES:
        raise TransitionRejected("unknown transition type: %s" % transition_type)
    if not predecessors:
        raise TransitionRejected("a transition needs at least one predecessor")
    if len(set(predecessors)) != len(predecessors):
        raise TransitionRejected("duplicate predecessor ids")
    if len(set(successors)) != len(successors):
        raise TransitionRejected("duplicate successor ids")
    overlap = set(predecessors) & set(successors)
    if overlap:
        raise TransitionRejected(
            "an id cannot be its own predecessor and successor: %s" % sorted(overlap))

    if not successors and transition_type not in _MAY_RETIRE:
        raise TransitionRejected(
            "only a %s may record no successor; %s must name one"
            % ("/".join(_MAY_RETIRE), transition_type))

    if transition_type in _MANY_TO_ONE:
        if len(predecessors) < 2 or len(successors) != 1:
            raise TransitionRejected(
                "a merge needs 2+ predecessors and exactly 1 successor, got %d -> %d"
                % (len(predecessors), len(successors)))
    elif transition_type in _ONE_TO_MANY:
        if len(predecessors) != 1 or len(successors) < 2:
            raise TransitionRejected(
                "a split needs exactly 1 predecessor and 2+ successors, got %d -> %d"
                % (len(predecessors), len(successors)))
    elif transition_type in _ONE_TO_ONE:
        if len(predecessors) != 1 or len(successors) > 1:
            raise TransitionRejected(
                "a %s is one-to-one, got %d -> %d"
                % (transition_type, len(predecessors), len(successors)))


def _check_alias_conflicts(conn: sqlite3.Connection, transition_id: str,
                           transition_type: str, predecessors: Sequence[str],
                           successors: Sequence[str]) -> None:
    """
    Refuse an alias that would make lineage ambiguous.

    A one-to-one transition kind may not give a predecessor a SECOND,
    different successor: a resolver asked "what did this become?" would
    have two answers and no way to choose. A split legitimately gives
    one predecessor several successors, but records them as one
    transition, so it does not reach this rule.
    """
    if transition_type not in _ONE_TO_ONE:
        return
    for old_id in predecessors:
        for (other_transition, other_new) in conn.execute(
                "SELECT a.transition_id, a.new_canonical_event_id "
                "FROM canonical_event_aliases a "
                "JOIN canonical_event_transitions t "
                "  ON t.transition_id = a.transition_id "
                "WHERE a.old_canonical_event_id = ? AND t.state <> 'reverted' "
                "  AND t.transition_type IN (%s)"
                % ",".join("'%s'" % t for t in _ONE_TO_ONE), (old_id,)):
            if other_transition == transition_id:
                continue
            if other_new not in successors:
                raise AliasConflict(
                    "%s already resolves to %s via %s; refusing to also point it at %s"
                    % (old_id, other_new, other_transition,
                       successors[0] if successors else None))


def record_transition(conn: sqlite3.Connection, *, transition_type: str,
                      predecessors: Sequence[str], successors: Sequence[str] = (),
                      reason: str, evidence: Optional[Mapping[str, Any]] = None,
                      recorded_by: str = "", code_commit: str = "",
                      source_context: str = "", state: str = "applied",
                      now: Optional[datetime] = None) -> TransitionRecord:
    """
    Record an identity transition and its alias edges.

    Idempotent: the transition id is derived from the type and both id
    sets, and the edges carry a unique index, so re-recording the same
    transition writes nothing new and reports `created=False`.

    A reason and evidence are BOTH required. The schema already refuses
    an empty reason; evidence is required here because a transition
    whose justification cannot be inspected later is exactly the kind
    of silent identity change TD-20 exists to prevent.
    """
    _validate_shape(transition_type, predecessors, successors)
    if not (reason or "").strip():
        raise TransitionRejected("a transition needs a stated reason")
    if not evidence:
        raise TransitionRejected(
            "a transition needs evidence; pass what was observed, not an empty mapping")
    try:
        evidence_json = json.dumps(dict(evidence), sort_keys=True,
                                   default=_evidence_default)
    except (TypeError, ValueError) as exc:
        raise TransitionRejected("evidence is not JSON-serialisable: %s" % exc)

    transition_id = transition_id_for(transition_type, predecessors, successors)
    _check_alias_conflicts(conn, transition_id, transition_type,
                           predecessors, successors)

    moment = _iso(now)
    record = TransitionRecord(transition_id=transition_id,
                              transition_type=transition_type,
                              predecessors=sorted(predecessors),
                              successors=sorted(successors))

    existing = conn.execute(
        "SELECT transition_type, reason FROM canonical_event_transitions "
        "WHERE transition_id = ?", (transition_id,)).fetchone()
    if existing is None:
        conn.execute("""
            INSERT INTO canonical_event_transitions (
                transition_id, transition_type, state, reason, evidence_json,
                recorded_at, recorded_by, code_commit, source_context)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (transition_id, transition_type, state, reason, evidence_json,
              moment, recorded_by, code_commit, source_context))
        record.created = True

    # Edges. `INSERT OR IGNORE` against the unique index makes a repeat
    # run a no-op rather than an IntegrityError, which is what makes
    # the whole operation safe to rerun.
    pairs: List[Tuple[str, Optional[str]]] = []
    if successors:
        for old_id in predecessors:
            for new_id in successors:
                pairs.append((old_id, new_id))
    else:
        pairs = [(old_id, None) for old_id in predecessors]

    for old_id, new_id in pairs:
        cursor = conn.execute("""
            INSERT OR IGNORE INTO canonical_event_aliases (
                transition_id, old_canonical_event_id, new_canonical_event_id,
                recorded_at, note)
            VALUES (?,?,?,?,?)
        """, (transition_id, old_id, new_id, moment, ""))
        record.edges_written += cursor.rowcount if cursor.rowcount > 0 else 0

    return record


def successors_of(conn: sqlite3.Connection, canonical_event_id: str) -> List[str]:
    """
    Ids this one became, from non-reverted transitions. READ-ONLY, and
    not wired into any production consumer in T4.
    """
    return [row[0] for row in conn.execute(
        "SELECT DISTINCT a.new_canonical_event_id FROM canonical_event_aliases a "
        "JOIN canonical_event_transitions t ON t.transition_id = a.transition_id "
        "WHERE a.old_canonical_event_id = ? AND t.state <> 'reverted' "
        "  AND a.new_canonical_event_id IS NOT NULL "
        "ORDER BY a.new_canonical_event_id", (canonical_event_id,))]


def predecessors_of(conn: sqlite3.Connection, canonical_event_id: str) -> List[str]:
    """Ids that became this one. READ-ONLY."""
    return [row[0] for row in conn.execute(
        "SELECT DISTINCT a.old_canonical_event_id FROM canonical_event_aliases a "
        "JOIN canonical_event_transitions t ON t.transition_id = a.transition_id "
        "WHERE a.new_canonical_event_id = ? AND t.state <> 'reverted' "
        "ORDER BY a.old_canonical_event_id", (canonical_event_id,))]


def ids_with_lineage(conn: sqlite3.Connection) -> set:
    """
    Every canonical id named by a registered identity or a non-reverted
    transition. This is the set retention must not destroy.
    """
    found = set()
    for (identity_id,) in conn.execute(
            "SELECT canonical_event_id FROM canonical_event_identity"):
        found.add(identity_id)
    for old_id, new_id in conn.execute(
            "SELECT a.old_canonical_event_id, a.new_canonical_event_id "
            "FROM canonical_event_aliases a "
            "JOIN canonical_event_transitions t ON t.transition_id = a.transition_id "
            "WHERE t.state <> 'reverted'"):
        found.add(old_id)
        if new_id:
            found.add(new_id)
    return found
