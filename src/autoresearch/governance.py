"""
src/autoresearch/governance.py
----------------------------------------
Phase 23 §21-§25, §74 — the rules that stop a researcher fooling itself.

Four separate defences live here, and they guard four different
mistakes:

1. **Decision-time leakage** (§74). A cohort defined on a field that
   only exists AFTER the outcome cannot be a filter. This one is not
   hypothetical: the first triage run on real data produced two
   top-priority questions asking whether excluding signals whose
   `primary_error` is `prediction_error` improves accuracy. That
   sounds reasonable and is unimplementable — `primary_error` is Phase
   20's verdict about what went wrong, knowable only once the outcome
   is in. A filter cannot consult it, and a backtest that does will
   look superb.

   46 of this database's memory patterns are keyed on `primary_error`.
   Without this check every one of them was a candidate research
   question.

2. **Protected test regions** (§23). Data the autonomous researcher may
   not touch at all, so that something is left to be wrong against.

3. **Data snooping** (§22). A ledger counting how often each window has
   been tested. A researcher permitted to retune against the same
   held-out period will eventually find something, and no statistical
   correction applied afterwards can undo it.

4. **Multiple testing** (§21). Counting hypotheses, variants and
   comparisons so a conclusion can state how many attempts stand
   behind it.

WHY THESE ARE REFUSALS RATHER THAN WARNINGS
-----------------------------------------------
A warning attached to a result is read once and then read past. A
refusal changes what gets run. Leakage and protected-window violations
raise; snooping and multiple-testing produce numbers that travel with
the conclusion.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.data_access.autoresearch_schema import initialize_autoresearch_schema
from src.data_access.governance_history import record_revision, row_as_dict
from src.domain.autoresearch_models import _digest, utcnow


class LeakageRefused(Exception):
    """A hypothesis would require knowing the future. Never softened."""


class ProtectedWindowRefused(Exception):
    """Research tried to reach into a region reserved from it (§23)."""


# ======================================================================
# 1. Decision-time knowability
# ======================================================================

#: Fields a decision could actually consult at the moment it is made.
#: Everything here is either context (what was true) or configuration
#: (what the system chose); nothing is derived from the outcome.
DECISION_TIME_FIELDS = frozenset({
    "event_type", "expected_direction", "expected_return", "horizon",
    "asset_class", "sector_id", "instrument_id", "market_regime",
    "signal_strength", "signal_confidence", "confidence_score",
    "strategy_id", "trained_model_id", "subject_kind",
    "threshold", "direction", "min_strength", "min_confidence",
})

#: M04 (QB-132): fields that describe a LATER state, not what was knowable when
#: the decision was made. `model_status` is the model's status NOW (a model
#: promoted after the decision reads "active"); `quality` is the experience
#: quality, settled after the outcome. Both used to be classed decision-time.
#: A cohort keyed on them is refused like an outcome field.
LATER_STATE_FIELDS = frozenset({"model_status", "quality"})

#: Fields that exist only because the outcome is already known. A
#: cohort keyed on any of these describes hindsight, and a filter built
#: from it cannot be run forward.
OUTCOME_DERIVED_FIELDS = frozenset({
    "primary_error", "contributing_errors", "direction_result",
    "experience_class", "actual_return", "realized_return", "deviation",
    "mfe", "mae", "hit_rate", "was_correct", "error_type", "severity",
    "outcome_status", "window_end",
    # Phase 25.9D: columns of `trading_experiences` that are filled in
    # only after the outcome, and were classified neither way.
    "actual_direction", "time_to_mfe_seconds", "attribution_confidence",
    "attribution_severity", "evidence_count",
})


def _field(key: Any) -> str:
    """
    The column a condition key names (Phase 25.9D, F9).

    Matching was exact, so `Primary_Error`, ` actual_return` and
    `outcome.primary_error` were not recognised as the outcome fields
    they plainly are. Case, surrounding space and a qualifying prefix
    no longer hide a field from the check.
    """
    return str(key).strip().lower().rsplit(".", 1)[-1].strip()


def leaking_fields(condition: Dict[str, Any]) -> List[str]:
    """
    Which parts of a cohort definition are only knowable afterwards.

    Unknown field names are NOT treated as leaking. Guessing would make
    the check unpredictable as the schema grows, and a false refusal
    trains people to disable the guard. Unknown names are reported
    separately by `unknown_fields` so they can be classified
    deliberately.
    """
    return sorted(key for key in condition
                  if _field(key) in OUTCOME_DERIVED_FIELDS or _field(key) in LATER_STATE_FIELDS)


def unknown_fields(condition: Dict[str, Any]) -> List[str]:
    """Condition keys classified neither way — for a human to place."""
    return sorted(key for key in condition
                  if _field(key) not in DECISION_TIME_FIELDS
                  and _field(key) not in OUTCOME_DERIVED_FIELDS
                  and _field(key) not in LATER_STATE_FIELDS)


def assert_decision_time(condition: Dict[str, Any]) -> None:
    """Raise if a cohort could not be identified at decision time."""
    leaking = leaking_fields(condition)
    if leaking:
        raise LeakageRefused(
            "cohort is defined on %s, which %s only knowable after the "
            "outcome. A filter cannot consult it at decision time, so any "
            "improvement measured this way is hindsight rather than a "
            "result." % (", ".join(leaking),
                         "are" if len(leaking) > 1 else "is"))
    # M04 (QB-132): fail closed on a field nobody classified. It used to be
    # allowed, so a new outcome-derived column was usable as a filter until a
    # human noticed it.
    unknown = unknown_fields(condition)
    if unknown:
        raise LeakageRefused(
            "cohort uses unclassified field(s) %s: a field must be classified as decision-time "
            "or outcome-derived (src/autoresearch/governance.py) before research may filter on it"
            % ", ".join(unknown))


# ======================================================================
# 2. Protected windows
# ======================================================================

def declare_window(conn: sqlite3.Connection, *, label: str,
                   starts_at: str, ends_at: str,
                   policy: str = "protected", reason: str = "") -> str:
    """
    Reserve a period from autonomous research (§23).

    `protected` means the researcher may not evaluate on it at all.
    `monitored` means it may, and every touch is counted.
    """
    if policy not in ("protected", "monitored"):
        raise ValueError("policy must be 'protected' or 'monitored'")
    initialize_autoresearch_schema(conn)
    window_id = "win-" + _digest({"label": label, "starts": starts_at,
                                  "ends": ends_at})[:16]
    # M03 (QB-196): a declaration is history. A `protected` window can NEVER
    # be downgraded (re-declaring it `monitored` used to silently make it
    # evaluable and erase the original reason and created_at). Re-declaring
    # with the same policy keeps the original row; upgrading `monitored` to
    # `protected` records the previous declaration in governance_revisions.
    stored = row_as_dict(conn, "autoresearch_protected_windows", "window_id = ?", (window_id,))
    if stored is not None:
        if stored["policy"] == "protected" and policy != "protected":
            raise WindowDowngradeRefused(
                f"window {label!r} ({window_id}) is protected; a protected window is never "
                f"downgraded to {policy!r}")
        if stored["policy"] == policy:
            return window_id                              # unchanged: original kept
        record_revision(conn, "autoresearch_protected_windows", window_id, stored,
                        {**stored, "policy": policy, "reason": reason},
                        reason=f"policy {stored['policy']} -> {policy}")
        conn.execute("UPDATE autoresearch_protected_windows SET policy = ?, reason = ? "
                     "WHERE window_id = ?", (policy, reason, window_id))
        conn.commit()
        return window_id
    conn.execute("""
        INSERT INTO autoresearch_protected_windows (
            window_id, label, starts_at, ends_at, policy, reason, created_at
        ) VALUES (?,?,?,?,?,?,?)
    """, (window_id, label, starts_at, ends_at, policy, reason, utcnow()))
    conn.commit()
    return window_id


class WindowDowngradeRefused(ValueError):
    """M03 (QB-196): a protected autoresearch window cannot be downgraded."""


def protected_windows(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    initialize_autoresearch_schema(conn)
    keys = ("window_id", "label", "starts_at", "ends_at", "policy", "reason")
    return [dict(zip(keys, row)) for row in conn.execute("""
        SELECT window_id, label, starts_at, ends_at, policy, reason
        FROM autoresearch_protected_windows ORDER BY starts_at
    """)]


def assert_window_allowed(conn: sqlite3.Connection, *,
                          starts_at: Optional[str],
                          ends_at: Optional[str]) -> None:
    """
    Refuse research that would evaluate inside a protected region.

    Overlap, not containment: a cohort that merely clips the edge of a
    protected window has still seen part of it, and "only a little" is
    not a property that survives repetition.
    """
    if not starts_at or not ends_at:
        # M04 (QB-131): fail CLOSED. A period with a missing bound cannot be
        # shown to lie outside a protected window; it used to be allowed.
        protected = [w for w in _declared_windows(conn) if w["policy"] == "protected"]
        if protected:
            raise ProtectedWindowRefused(
                "the requested period has a missing bound (%r..%r) and %d protected window(s) are "
                "declared; a period that cannot be placed is refused" % (starts_at, ends_at, len(protected)))
        return
    period_start = _instant(starts_at, end=False)
    period_end = _instant(ends_at, end=True)
    for window in _declared_windows(conn):
        if window["policy"] != "protected":
            continue
        window_start = _instant(window["starts_at"], end=False)
        window_end = _instant(window["ends_at"], end=True)
        if None in (period_start, period_end, window_start, window_end):
            # Fail closed: a bound nobody can read cannot be shown to
            # lie outside the window.
            overlaps = True
        else:
            overlaps = (period_start <= window_end
                        and period_end >= window_start)
        if overlaps:
            raise ProtectedWindowRefused(
                "the requested period %s..%s overlaps protected window %r "
                "(%s..%s). %s"
                % (starts_at, ends_at, window["label"], window["starts_at"],
                   window["ends_at"],
                   window["reason"] or "This region is reserved so that "
                   "something remains for a final, un-tuned-against test."))


def _instant(value: Optional[str], *, end: bool) -> Optional[datetime]:
    """
    A window bound as a UTC instant (Phase 25.9D, F7).

    The overlap test compared raw strings. A window declared by date,
    `2026-08-27`, sorts BEFORE `2026-08-27T10:00:00+00:00`, so a cohort
    starting that morning was allowed into a window that includes the
    whole day; `Z` versus `+00:00` and non-UTC offsets misordered the
    same way. A date-only END means the end of that day.
    """
    text = str(value or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    parsed = parsed.astimezone(timezone.utc)
    if end and len(text) == 10:
        parsed = parsed + timedelta(days=1) - timedelta(microseconds=1)
    return parsed


def _declared_windows(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """
    Declared windows, read without creating anything.

    The experiment engine calls the check on every run, on databases
    that may hold no research tables at all; a guard must not change
    the schema of the database it guards.
    """
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' "
        "AND name = 'autoresearch_protected_windows'").fetchone()
    if not exists:
        return []
    keys = ("window_id", "label", "starts_at", "ends_at", "policy", "reason")
    return [dict(zip(keys, row)) for row in conn.execute("""
        SELECT window_id, label, starts_at, ends_at, policy, reason
        FROM autoresearch_protected_windows ORDER BY starts_at
    """)]


# ======================================================================
# 3. Data snooping ledger
# ======================================================================

def window_key(starts_at: Optional[str], ends_at: Optional[str]) -> str:
    """A stable key for an evaluation period, to the day."""
    return "%s..%s" % ((starts_at or "")[:10], (ends_at or "")[:10])


def record_window_use(conn: sqlite3.Connection, *, starts_at: Optional[str],
                      ends_at: Optional[str], hypothesis_id: str = "",
                      experiment_id: str = "", family_id: str = "",
                      cycle_id: Optional[str] = None) -> str:
    """Count one touch of an evaluation period (§22)."""
    initialize_autoresearch_schema(conn)
    key = window_key(starts_at, ends_at)
    usage_id = "use-" + _digest({"key": key, "h": hypothesis_id,
                                 "e": experiment_id, "t": utcnow()})[:20]
    conn.execute("""
        INSERT OR REPLACE INTO autoresearch_window_usage (
            usage_id, window_key, hypothesis_id, experiment_id, family_id,
            cycle_id, used_at
        ) VALUES (?,?,?,?,?,?,?)
    """, (usage_id, key, hypothesis_id, experiment_id, family_id, cycle_id,
          utcnow()))
    conn.commit()
    return usage_id


#: M04 (QB-130): how window reuse is counted. `exact-key-v1` (before M04)
#: counted only identical day strings, so overlapping windows looked fresh;
#: `window-overlap-v1` (default, stricter) counts every recorded use whose
#: period overlaps, and a recorded use with an unreadable bound as overlapping.
WINDOW_USE_EXACT_KEY_V1 = "exact-key-v1"
WINDOW_USE_OVERLAP_V1 = "window-overlap-v1"
WINDOW_USE_METHOD = WINDOW_USE_OVERLAP_V1


def count_window_uses(recorded_keys, starts_at: Optional[str], ends_at: Optional[str],
                      method: str = WINDOW_USE_METHOD) -> int:
    """
    Pure: how many recorded uses (`window_key` values) count against a period.
    `exact-key-v1` counts identical keys; `window-overlap-v1` counts every use
    whose period overlaps, and a use with an unreadable bound as overlapping.
    A period with a missing bound is counted by exact key under either method.
    """
    start, end = (starts_at or "")[:10], (ends_at or "")[:10]
    keys = list(recorded_keys)
    if method == WINDOW_USE_EXACT_KEY_V1 or not start or not end:
        wanted = window_key(starts_at, ends_at)
        return sum(1 for key in keys if key == wanted)
    count = 0
    for key in keys:
        used_start, _, used_end = (key or "").partition("..")
        if not used_start or not used_end or (used_start <= end and used_end >= start):
            count += 1
    return count


def window_use_count(conn: sqlite3.Connection, starts_at: Optional[str],
                     ends_at: Optional[str], method: str = WINDOW_USE_METHOD) -> int:
    initialize_autoresearch_schema(conn)
    keys = [row[0] for row in conn.execute("SELECT window_key FROM autoresearch_window_usage")]
    return count_window_uses(keys, starts_at, ends_at, method)


def origin_test_window(conn: sqlite3.Connection, experiment_id: str) -> Optional[Tuple[str, str]]:
    """
    M04 (QB-129): the test window (start day, end day) an experiment was
    evaluated on by the autoresearch cycle (uses recorded with a cycle id), the
    latest one; None when nothing was recorded.
    """
    initialize_autoresearch_schema(conn)
    row = conn.execute(
        "SELECT window_key FROM autoresearch_window_usage WHERE experiment_id = ? AND cycle_id IS NOT NULL "
        "ORDER BY used_at DESC LIMIT 1", (experiment_id,)).fetchone()
    if not row:
        return None
    start, _, end = (row[0] or "").partition("..")
    return (start, end) if start and end else None


def snooping_report(conn: sqlite3.Connection, *, limit: int = 20
                    ) -> List[Dict[str, Any]]:
    """
    Which evaluation periods have been tested how often (§22).

    A window with a high count is not proof of anything wrong. It is
    the number a reader needs in order to discount a result found on
    the fortieth pass over the same fortnight.
    """
    initialize_autoresearch_schema(conn)
    return [{"window": row[0], "uses": row[1], "distinct_hypotheses": row[2]}
            for row in conn.execute("""
        SELECT window_key, COUNT(*), COUNT(DISTINCT hypothesis_id)
        FROM autoresearch_window_usage
        GROUP BY window_key ORDER BY 2 DESC LIMIT ?
    """, (limit,))]


# ======================================================================
# 4. Multiple testing
# ======================================================================

def multiple_testing_state(conn: sqlite3.Connection,
                           family_id: str = "") -> Dict[str, Any]:
    """
    How many attempts stand behind a conclusion (§21).

    Counts hypotheses, the experiments they became, and the distinct
    comparisons those experiments make. The last is the one that
    matters: Phase 22 found three differently-named experiments making
    one comparison, and a family count would have called that three
    attempts when it was one.
    """
    initialize_autoresearch_schema(conn)
    where = "WHERE family_id = ?" if family_id else ""
    params: Tuple[Any, ...] = (family_id,) if family_id else ()

    hypotheses = conn.execute(
        "SELECT COUNT(*) FROM autoresearch_hypotheses " + where,
        params).fetchone()[0]
    distinct_claims = conn.execute(
        "SELECT COUNT(DISTINCT claim_fingerprint) FROM autoresearch_hypotheses "
        + where, params).fetchone()[0]
    experiments = conn.execute(
        "SELECT COUNT(*) FROM autoresearch_hypotheses "
        + (where + " AND " if where else "WHERE ")
        + "experiment_id IS NOT NULL AND experiment_id != ''",
        params).fetchone()[0]

    return {
        "hypotheses": hypotheses,
        "distinct_claims": distinct_claims,
        "repeated_claims": max(0, hypotheses - distinct_claims),
        "experiments": experiments,
        "note": _multiple_testing_note(hypotheses, distinct_claims),
    }


def _multiple_testing_note(hypotheses: int, distinct_claims: int) -> str:
    if hypotheses <= 1:
        return ("one hypothesis, so no multiple-testing correction applies. "
                "That stops being true as soon as a second is tested.")
    repeated = hypotheses - distinct_claims
    base = ("%d hypotheses have been tested here; with that many attempts, "
            "one apparently significant result is expected by chance alone."
            % hypotheses)
    if repeated:
        base += (" %d of them repeat a claim another already makes, so the "
                 "evidence is thinner than the count suggests." % repeated)
    return base
