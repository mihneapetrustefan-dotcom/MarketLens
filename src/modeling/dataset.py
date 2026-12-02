"""
src/modeling/dataset.py
-------------------------------
The training dataset as rows that carry their own temporal facts: for
every observation, the decision cutoff, the features available at it,
the label, WHEN the label became known, and what it shares with others.

TWO LABEL VERSIONS, NEVER MIXED
-----------------------------------
`v1` (the production default, unchanged): labels from `research_labels`,
every numeric feature, exactly what scheduled training has always read.

`pit-session-v1` (opt-in): labels from `pit_event_labels`, resolved by
the point-in-time definition, with a FEATURE POLICY (`pit-features-v1`)
that admits only features shown to be knowable at the cutoff:

  excluded  the three legacy phase-6 statistics (they include the event
            session); the point-in-time baselines of `pit_event_baselines`
            take their place under their own names (`*_pit`);
  excluded  features that are the FINAL fused state of an event and may
            contain reports published after the cutoff (TD-32);
  excluded  feature-store rows computed before the availability rule was
            applied (their `calculation` does not carry its tag);
  excluded  any feature whose `as_of` is after the observation's cutoff.

Every exclusion is counted by reason in the dataset report, so the
evaluation population is explicit and reproducible.

LABEL RESOLUTION TIME
-------------------------
A point-in-time label carries `resolved_at`: the publication of its
outcome close. A legacy label carries `measured_at`, which is the START
stamp of its end session (New York midnight); the close of that session
is known only later the same day, so one day is added. The correction
can only make a label resolve later, i.e. purge more, never less.

Read-only. Nothing here writes to any table.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from src.impact.session_labels import LABEL_DEFINITION
from src.marketdata.candle_availability import AVAILABILITY_RULE_VERSION, availability
from src.modeling.walk_forward import Row
from src.safety.protected_content import PROTECTED_PREDICTORS

#: M06 (A, owner decision O-M05-10c): the TRAINING feature policy. Applied on
#: top of the label version's own policy (all-numeric-v1 / pit-features-v1):
#: the predictors of the protected D20 study (PROTECTED_PREDICTORS, defined
#: once in src/safety/protected_content.py) are never an input of a model
#: trained by scripts/train_models.py. They are excluded IN THE SQL that reads
#: the feature store, so neither the walk-forward folds nor the final model
#: ever see them. EXPLICIT (`exclude_protected_predictors=True`, passed only by
#: scripts/train_models.py, M06 review F2): the frozen research scripts that
#: share these builders (research_f6b/f6c/f6d, research_model_quality,
#: research_multi_horizon, run_pit_baseline) keep their recorded recipes. Stage 7 still computes the feature (the protected study's
#: data is unchanged); existing models and their rows are never modified.
TRAINING_FEATURE_POLICY = "feature-policy-v2"
#: Recorded in `trained_models.training_notes_json` of every new model.
TRAINING_POLICY_NOTE = (f"training_feature_policy={TRAINING_FEATURE_POLICY}; protected predictors never used "
                        f"as inputs: {', '.join(PROTECTED_PREDICTORS)}")

#: M07 (4B, owner decision O-M06-13 -- supersedes D3 for MODEL identities only):
#: a model trained under `feature-policy-v2` gets its own identity. The suffix
#: is appended to the model identity version (so `qualified_id` changes) and to
#: the feature-set version (so the fingerprint changes): "v1" -> "v1-fp2",
#: "pit-v1" -> "pit-v1-fp2". Pre-policy models keep their stored identities and
#: are never renamed; D3 still holds for events, reports and research identities.
FEATURE_POLICY_IDENTITY_SUFFIX = "-fp2"


def policy_identity_version(version: str) -> str:
    """`version` with the feature-policy-v2 identity suffix (idempotent; an empty version is refused)."""
    version = str(version or "").strip()
    if not version:
        raise ValueError("an identity version is required")
    if version.endswith(FEATURE_POLICY_IDENTITY_SUFFIX):
        return version
    return version + FEATURE_POLICY_IDENTITY_SUFFIX


def protected_predictors_in(names) -> List[str]:
    """The protected predictors present in a feature list (sorted, unique)."""
    return sorted({name for name in (names or ()) if name in PROTECTED_PREDICTORS})


def _not_protected_sql(column: str) -> Tuple[str, Tuple[str, ...]]:
    """`<column> NOT IN (<protected predictors>)` (NULL-safe) and its parameters."""
    return (f"COALESCE({column}, '') NOT IN ({','.join('?' * len(PROTECTED_PREDICTORS))})",
            tuple(PROTECTED_PREDICTORS))

LEGACY_LABEL_VERSION = "v1"
PIT_LABEL_VERSION = LABEL_DEFINITION
LABEL_VERSIONS = (LEGACY_LABEL_VERSION, PIT_LABEL_VERSION)

PIT_FEATURE_POLICY = "pit-features-v1"
LEGACY_FEATURE_POLICY = "all-numeric-v1"

PHASE8_SOURCE = "phase8_feature_engine"

LEGACY_PHASE6_STATISTICS = (
    "volatility.pre_volatility", "liquidity.baseline_mean_volume", "liquidity.baseline_std_volume")
FINAL_STATE_FEATURES = ("event.confidence", "event.quality_confidence", "event.independent_source_count")
PIT_BASELINE_FEATURES = {
    "volatility.pre_volatility_pit": "pre_volatility",
    "liquidity.baseline_mean_volume_pit": "baseline_mean_volume",
    "liquidity.baseline_std_volume_pit": "baseline_std_volume",
}

REASON_PHASE6 = "legacy phase-6 statistic: includes the event session (replaced by *_pit)"
REASON_FINAL_STATE = "final fused state: may include reports published after the cutoff (TD-32)"
REASON_UNTAGGED = f"computed before the availability rule ({AVAILABILITY_RULE_VERSION}) was applied"
REASON_AS_OF = "as_of is after the observation's cutoff"

#: See the module docstring: a legacy label's `measured_at` is the start
#: stamp of its end session.
LEGACY_RESOLUTION_ALLOWANCE = timedelta(days=1)

_LABEL_NAME = re.compile(r"^(d\d+)\.(abnormal_return|raw_return)$")

#: M04 (QB-083): a resolved PIT label whose stored cutoff is not the
#: observation's current cutoff describes a different decision moment.
REASON_PIT_CUTOFF_MISMATCH = "pit label cutoff differs from the observation's information_cutoff"


def legacy_label_resolution(measured_at: Optional[datetime],
                            instrument_id: Optional[str] = None) -> Optional[datetime]:
    """
    M04 (QB-077/QB-088, evaluation-contract-v2): when a legacy label became
    KNOWABLE. `measured_at` is the start stamp of the label's end session
    (New York midnight), ~16 h before that session's close is published. The
    label is never treated as known before BOTH the allowance (+1 day) and
    the end session's close publication (`close_available_at`) have passed.
    Computed at training time; stored label rows are never rewritten.
    """
    if measured_at is None:
        return None
    resolved = measured_at + LEGACY_RESOLUTION_ALLOWANCE
    if instrument_id:
        published = availability(instrument_id, "1d", measured_at).close_available_at
        if published is not None and published > resolved:
            resolved = published
    return resolved


def _parse(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (name,)).fetchone() is not None


def _number(value_json) -> Optional[float]:
    try:
        value = json.loads(value_json) if value_json else None
    except (ValueError, TypeError):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def pit_exclusion_reason(name: str, source: Optional[str], calculation: Optional[str],
                         as_of, cutoff: Optional[datetime]) -> Optional[str]:
    """
    Why the point-in-time feature policy refuses one feature value, or
    None when it admits it. ONE definition, used by training and by
    scoring, so a model is served exactly the features it was fitted on.
    """
    if name in LEGACY_PHASE6_STATISTICS:
        return REASON_PHASE6
    if name in FINAL_STATE_FEATURES:
        return REASON_FINAL_STATE
    if source == PHASE8_SOURCE and AVAILABILITY_RULE_VERSION not in (calculation or ""):
        return REASON_UNTAGGED
    moment = _parse(as_of)
    if moment is not None and cutoff is not None and moment > cutoff:
        return REASON_AS_OF
    return None


def pit_baseline_features(conn: sqlite3.Connection, observation_ids=None) -> Dict[str, Dict[str, float]]:
    """The point-in-time pre-event baselines, as `*_pit` features per observation."""
    if not _table_exists(conn, "pit_event_baselines"):
        return {}
    wanted = set(observation_ids) if observation_ids is not None else None
    columns = ", ".join(PIT_BASELINE_FEATURES.values())
    out: Dict[str, Dict[str, float]] = {}
    for row in conn.execute(f"SELECT observation_id, {columns} FROM pit_event_baselines WHERE eligible = 1"):
        if wanted is not None and row[0] not in wanted:
            continue
        for name, value in zip(PIT_BASELINE_FEATURES, row[1:]):
            if value is not None:
                out.setdefault(row[0], {})[name] = float(value)
    return out


def information_groups(conn: sqlite3.Connection, event_ids) -> Dict[str, FrozenSet[str]]:
    """
    What each canonical event is made of: itself, its reports, and the
    articles behind those reports. Two observations that share any of
    these are one piece of information seen twice.
    """
    groups: Dict[str, set] = {event_id: {f"event:{event_id}"} for event_id in event_ids if event_id}
    if not groups or not _table_exists(conn, "canonical_event_reports"):
        return {key: frozenset(value) for key, value in groups.items()}
    has_evidence = _table_exists(conn, "event_evidence")
    ids = sorted(groups)
    for offset in range(0, len(ids), 400):
        chunk = ids[offset:offset + 400]
        marks = ",".join("?" * len(chunk))
        reports: Dict[str, List[str]] = {}
        for event_id, report_id in conn.execute(
                f"SELECT canonical_event_id, report_id FROM canonical_event_reports "
                f"WHERE canonical_event_id IN ({marks})", chunk):
            groups[event_id].add(f"report:{report_id}")
            reports.setdefault(report_id, []).append(event_id)
        if has_evidence and reports:
            report_ids = sorted(reports)
            for inner in range(0, len(report_ids), 400):
                part = report_ids[inner:inner + 400]
                for report_id, article_id in conn.execute(
                        f"SELECT event_id, article_id FROM event_evidence "
                        f"WHERE event_id IN ({','.join('?' * len(part))})", part):
                    for event_id in reports.get(report_id, []):
                        groups[event_id].add(f"article:{article_id}")
    return {key: frozenset(value) for key, value in groups.items()}


def load_rows(conn: sqlite3.Connection, label_name: str,
              label_version: str = LEGACY_LABEL_VERSION, *,
              exclude_protected_predictors: bool = False) -> Tuple[List[str], List[Row], Dict[str, Any]]:
    """
    Returns (feature_names, rows, report). Rows are ordered by cutoff and
    contain only observations that are usable AND have a resolved label.
    """
    if label_version not in LABEL_VERSIONS:
        raise ValueError(f"unknown label version {label_version!r}; expected one of {LABEL_VERSIONS}")
    pit = label_version == PIT_LABEL_VERSION
    report: Dict[str, Any] = {
        "label_name": label_name, "label_version": label_version,
        "feature_policy": PIT_FEATURE_POLICY if pit else LEGACY_FEATURE_POLICY,
        "feature_exclusions": {}, "features_excluded_by_name": {},
    }
    if exclude_protected_predictors:
        # M06 (A): recorded with the dataset; the values are never read.
        report["training_feature_policy"] = TRAINING_FEATURE_POLICY
        report["protected_predictors_excluded"] = list(PROTECTED_PREDICTORS)

    observations = conn.execute(
        "SELECT observation_id, information_cutoff, event_cluster_id, quality_level, event_id, "
        "instrument_id FROM research_observations WHERE information_cutoff IS NOT NULL "
        "ORDER BY information_cutoff, observation_id").fetchall()
    report["observations_by_quality"] = dict(Counter(row[3] for row in observations))
    usable = [row for row in observations if row[3] != "invalid"]
    report["observations_usable"] = len(usable)
    cutoffs = {row[0]: _parse(row[1]) for row in usable}
    instruments = {row[0]: row[5] for row in usable}

    # ---- labels ---------------------------------------------------------
    labels: Dict[str, Tuple[float, Optional[datetime], Optional[str], Optional[float]]] = {}
    if pit:
        match = _LABEL_NAME.match(label_name or "")
        if not match:
            raise ValueError(f"{label_name!r} is not a point-in-time label name (dN.abnormal_return "
                             f"or dN.raw_return)")
        window, target = match.groups()
        report["label_status"] = {}
        if _table_exists(conn, "pit_event_labels"):
            aux = "open_to_close_abnormal" if target == "abnormal_return" else "open_to_close_return"
            mismatched = 0
            for observation_id, status, value, resolved_at, session, reachable, label_cutoff in conn.execute(
                    f"SELECT observation_id, status, {target}, resolved_at, reaction_session, {aux}, "
                    f"information_cutoff FROM pit_event_labels WHERE label_definition = ? AND window_name = ?",
                    (PIT_LABEL_VERSION, window)):
                report["label_status"][status] = report["label_status"].get(status, 0) + 1
                if status == "resolved" and value is not None:
                    # M04 (QB-083): a label resolved for an OLD cutoff is not
                    # joined to the observation's current cutoff and features.
                    stored, current = _parse(label_cutoff), cutoffs.get(observation_id)
                    if observation_id in cutoffs and (stored is None or current is None or stored != current):
                        mismatched += 1
                        continue
                    labels[observation_id] = (float(value), _parse(resolved_at), session, reachable)
            report["label_exclusions"] = {REASON_PIT_CUTOFF_MISMATCH: mismatched} if mismatched else {}
        else:
            report["note"] = "pit_event_labels does not exist: run scripts/build_pit_labels.py first"
    else:
        for observation_id, value_json, measured_at in conn.execute(
                "SELECT observation_id, value_json, measured_at FROM research_labels WHERE name = ?",
                (label_name,)):
            value = _number(value_json)
            if value is None:
                continue
            end = _parse(measured_at)
            labels[observation_id] = (value, legacy_label_resolution(end, instruments.get(observation_id)),
                                      None, None)

    # ---- features -------------------------------------------------------
    by_observation: Dict[str, Dict[str, float]] = {}
    names = set()
    excluded = Counter()
    excluded_names: Dict[str, str] = {}
    # M06 (A, feature-policy-v2): when asked, the protected predictors are
    # excluded in the SQL, so their values are never read into the dataset.
    not_protected, protected_params = (_not_protected_sql("qualified_name") if exclude_protected_predictors
                                       else ("1=1", ()))
    for observation_id, name, value_json, as_of, source, calculation in conn.execute(
            "SELECT observation_id, qualified_name, value_json, as_of, source, calculation "
            f"FROM research_features WHERE {not_protected}", protected_params):
        if observation_id not in cutoffs:
            continue
        value = _number(value_json)
        if value is None:
            continue                                   # categorical or null: never in a design matrix
        if pit:
            reason = pit_exclusion_reason(name, source, calculation, as_of, cutoffs[observation_id])
            if reason is not None:
                excluded[reason] += 1
                if reason in (REASON_PHASE6, REASON_FINAL_STATE):
                    excluded_names[name] = reason
                continue
        by_observation.setdefault(observation_id, {})[name] = value
        names.add(name)

    if pit:
        for observation_id, values in pit_baseline_features(conn, cutoffs).items():
            by_observation.setdefault(observation_id, {}).update(values)
            names.update(values)
    report["feature_exclusions"] = dict(excluded)
    report["features_excluded_by_name"] = excluded_names

    # M06 (A): belt and braces -- no protected predictor can reach the design
    # matrix whatever added the name (e.g. a future baseline feature).
    feature_names = sorted(name for name in names
                           if not (exclude_protected_predictors and name in PROTECTED_PREDICTORS))
    groups = information_groups(conn, {row[4] for row in usable})
    rows: List[Row] = []
    without_label = 0
    for observation_id, _cutoff, cluster_id, _quality, event_id, instrument_id in usable:
        if observation_id not in labels or cutoffs[observation_id] is None:
            without_label += 1
            continue
        value, resolved_at, session, reachable = labels[observation_id]
        own = by_observation.get(observation_id, {})
        rows.append(Row(
            observation_id=observation_id, cutoff=cutoffs[observation_id], resolved_at=resolved_at,
            cluster_id=cluster_id or instrument_id or observation_id, label=value,
            features=[own.get(name) for name in feature_names],
            groups=groups.get(event_id, frozenset()),
            day_cluster=session or cutoffs[observation_id].date().isoformat(),
            aux_return=reachable))
    report["rows"] = len(rows)
    report["observations_without_resolved_label"] = without_label
    report["features"] = len(feature_names)
    report["clusters"] = len({row.cluster_id for row in rows})
    if rows:
        report["first_cutoff"], report["last_cutoff"] = rows[0].cutoff.isoformat(), rows[-1].cutoff.isoformat()
    return feature_names, rows, report
