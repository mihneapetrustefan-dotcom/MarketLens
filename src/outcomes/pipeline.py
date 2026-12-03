"""
src/outcomes/pipeline.py
--------------------------------
Batch outcome measurement: signals and predictions, many horizons.

    subject  ->  resolve window  ->  load future bars  ->  measure
             ->  store  ->  aggregate

IDEMPOTENT BY CONSTRUCTION (§30)
------------------------------------
The primary key is
`(subject_kind, subject_id, horizon, method_version)` and writes are
`INSERT OR REPLACE`. Running twice with the same methodology replaces
each row with an identical one; the row COUNT cannot change. That is
stronger than "we remember what we did", because it survives a crash
halfway through and it needs no bookkeeping table of its own.

REPROCESSING (§31)
----------------------
Three things make a stored measurement stale, and they are handled
differently on purpose:

  * NEW MARKET DATA — a PENDING row whose window has since closed.
    Re-measured under the same version, which is a correction to a
    measurement that was explicitly incomplete, not a rewrite of a
    reported one.
  * A METHODOLOGY CHANGE — a new `OUTCOME_METHOD_VERSION`. Writes NEW
    rows beside the old ones. Nothing historical is touched.
  * A DATA CORRECTION — `--rescore` re-measures settled rows under
    the same version. It does NOT overwrite them: a recomputation that
    differs is appended to `outcome_measurement_revisions` beside the
    original (see `save`). Silently rewriting a number somebody has
    already read is the thing §31 warns about.

WHAT THIS NEVER DOES
------------------------
It does not write to `signals`, `predictions`, `research_features` or
`trained_models`. Outcomes flow one way. `tests/outcomes/test_leakage.py`
checks that by reading the source of this package.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence

from src.data_access.outcome_schema import initialize_outcome_schema
from src.domain.outcome_models import (
    DEFAULT_HORIZONS, ORIGIN_RECOMPUTED, OUTCOME_METHOD_VERSION, OutcomeMeasurement,
    OutcomeStatus, OutcomeWindow, SubjectKind, parse_horizons,
)
from src.impact.session_labels import BENCHMARK_ID
from src.marketdata.price_basis import PriceBasisGuard
from src.outcomes import measurement_v2
from src.outcomes.measurement import INTERVAL_FOR_UNIT, _calendar_bound, load_bars, measure

DATA_SOURCE = "price_candle_cache"


def _parse(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone() is not None


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


_LABEL_PATTERN = re.compile(r"^d(\d+)\.(abnormal_return|raw_return)$")


def forecast_for(label_name: Optional[str], label_version: Optional[str],
                 family: Optional[str], value: Optional[float]) -> Dict[str, Any]:
    """
    What a model's output is a forecast OF: the horizon and target of the
    label it was trained on. A `d5.abnormal_return` model forecasts the
    five-session abnormal return and nothing else; it is scored against
    that and only that (method `v2`).
    """
    match = _LABEL_PATTERN.match(label_name or "")
    target = match.group(2) if match else None
    if family == "logistic_regression":
        target = measurement_v2.TARGET_PROBABILITY          # P(up), not a return
    return {"horizon": f"{int(match.group(1))}d" if match else None, "target": target,
            "label_version": label_version or "v1", "label_name": label_name, "value": value}


def model_catalogue(conn: sqlite3.Connection) -> Dict[str, Dict[str, Any]]:
    """Every trained model's status, label and training time, tolerant of older schemas."""
    if not _table_exists(conn, "trained_models"):
        return {}
    have = _columns(conn, "trained_models")
    wanted = ["status", "label_name", "label_version", "family", "trained_at"]
    select = ", ".join(name if name in have else f"NULL AS {name}" for name in wanted)
    return {row[0]: dict(zip(wanted, row[1:])) for row in conn.execute(
        f"SELECT trained_model_id, {select} FROM trained_models")}


def attribute_model(contributions: Sequence[Dict[str, Any]],
                    catalogue: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    The ONE model a signal's outcome is attributed to, chosen by a rule
    that does not depend on the order rows come back from SQLite.

    Abstentions made no claim and are never the attributed model. Among
    the rest the WEAKEST contributor wins (a signal is only as validated
    as its least-validated input, the rule the dashboard uses); ties go
    to the most recently trained model, then to the lowest id.
    """
    usable = [c for c in contributions if not c.get("is_abstention") and c.get("trained_model_id")]
    if not usable:
        return None

    def key(contribution):
        model = catalogue.get(contribution["trained_model_id"], {})
        return (0 if model.get("status") != "active" else 1,
                # ISO timestamps sort as text; negated so the newest comes first.
                tuple(-ord(ch) for ch in (model.get("trained_at") or "")),
                contribution["trained_model_id"])

    return min(usable, key=key)


@dataclass
class MeasurementReport:
    """What one pass did, and what it declined to do."""
    subjects: int = 0
    measured: int = 0
    pending: int = 0
    insufficient: int = 0
    invalid: int = 0
    skipped_existing: int = 0
    skipped_no_direction: int = 0
    #: Rows whose forecast was scored (an `error` exists) -- under `v2`
    #: only the row of the forecast's own horizon can be.
    forecasts_scored: int = 0
    horizons: List[str] = field(default_factory=list)
    data_as_of: Optional[datetime] = None
    method_version: str = OUTCOME_METHOD_VERSION

    def count(self, outcome: OutcomeMeasurement) -> None:
        if outcome.status == OutcomeStatus.AVAILABLE:
            self.measured += 1
        elif outcome.status == OutcomeStatus.PENDING:
            self.pending += 1
        elif outcome.status == OutcomeStatus.INVALID:
            self.invalid += 1
        else:
            self.insufficient += 1

    def as_dict(self) -> Dict[str, Any]:
        return {
            "subjects": self.subjects, "measured": self.measured,
            "pending": self.pending, "insufficient": self.insufficient,
            "invalid": self.invalid, "skipped_existing": self.skipped_existing,
            "horizons": self.horizons,
            "method_version": self.method_version,
            "data_as_of": self.data_as_of.isoformat() if self.data_as_of else None,
        }


def data_as_of(conn: sqlite3.Connection) -> Optional[datetime]:
    """
    The newest price bar we hold, over all instruments.

    This is the clock that decides PENDING versus INSUFFICIENT_DATA
    (§32, §33). Wall-clock time would be wrong: the question is not
    "has enough time passed in the world" but "has enough time passed
    in the data we actually have", and those differ by however stale
    the price cache is.
    """
    if not _table_exists(conn, "price_candle_cache"):
        return None
    row = conn.execute("SELECT MAX(timestamp) FROM price_candle_cache").fetchone()
    return _parse(row[0]) if row else None


def series_as_of(conn: sqlite3.Connection, instrument_id: str,
                 interval: str) -> Optional[datetime]:
    """
    The newest price bar held for ONE instrument at one interval.

    `data_as_of` is market-wide; a single instrument whose fetch lags
    would otherwise be judged closed by other instruments' fresh bars
    and written off permanently. See `measurement.measure`.
    """
    row = conn.execute("SELECT MAX(timestamp) FROM price_candle_cache "
                       "WHERE instrument_id = ? AND interval = ?",
                       (instrument_id, interval)).fetchone()
    return _parse(row[0]) if row and row[0] else None


def suspect_reference_gaps(conn: sqlite3.Connection,
                           method_version: str = OUTCOME_METHOD_VERSION,
                           max_gap_days: float = 7.0) -> int:
    """
    How many stored AVAILABLE measurements took their reference price more
    than `max_gap_days` after their information cutoff.

    A read-only audit of rows written BEFORE the per-subject bar fix: a
    large gap is the signature of an older subject having been measured
    from a newer subject's date. Such rows are settled and are not
    re-measured automatically; whether to re-measure them (and under which
    method version) is an owner decision. Nothing is modified here.
    """
    if not _table_exists(conn, "outcome_measurements"):
        return 0
    row = conn.execute(
        "SELECT COUNT(*) FROM outcome_measurements WHERE method_version = ? AND status = ? "
        "AND reference_at IS NOT NULL AND information_cutoff IS NOT NULL "
        "AND julianday(reference_at) - julianday(information_cutoff) > ?",
        (method_version, OutcomeStatus.AVAILABLE.value, max_gap_days)).fetchone()
    return int(row[0]) if row else 0


def load_signal_subjects(conn: sqlite3.Connection,
                         limit: Optional[int] = None,
                         since: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Signals to measure, with the context needed to slice them later.

    EVERY signal is measured, including suppressed and expired ones
    (§38). A suppressed signal still made a claim about the market, and
    "what would have happened had we not suppressed it" is the only way
    to find out whether the suppression rule is any good. They are
    outcomes, never trades — no order existed and none is implied.

    The model comes through `signal_contributions`, which is the direct
    link Phase 18 verified for all 408 signals. `model_status` is read
    live so an experimental signal stays labelled experimental.
    """
    if not _table_exists(conn, "signals"):
        return []
    has_contributions = _table_exists(conn, "signal_contributions")
    have = _columns(conn, "signals")
    horizon_days = "s.expected_return_horizon_days" if "expected_return_horizon_days" in have else "NULL"
    created_at = "s.created_at" if "created_at" in have else "NULL"

    sql = f"""
        SELECT s.signal_id, s.instrument_id, s.direction, s.status,
               s.strength, s.confidence, s.expected_return,
               s.source_information_cutoff, s.strategy_id,
               s.market_regime, s.event_type, s.observation_id,
               {horizon_days}, {created_at}
        FROM signals s
        WHERE s.source_information_cutoff IS NOT NULL
    """
    params: List[Any] = []
    if since:
        sql += " AND s.source_information_cutoff >= ?"
        params.append(since)
    sql += " ORDER BY s.source_information_cutoff DESC, s.signal_id"
    if limit:
        sql += " LIMIT ?"
        params.append(limit)

    rows = conn.execute(sql, params).fetchall()

    # Model attribution is looked up SEPARATELY and guarded, for the
    # reason Phase 17.5 recorded: joining an optional table into the
    # main query makes it a hard dependency, and a missing table would
    # silently return no subjects at all rather than unattributed ones.
    #
    # DETERMINISTIC since 2026-11-13. The contributions used to be read
    # with no ORDER BY and reduced with "last non-active row wins", so
    # which model a signal's outcome was booked to depended on the order
    # SQLite happened to return the rows. See `attribute_model`.
    catalogue = model_catalogue(conn)
    contributions: Dict[str, List[Dict[str, Any]]] = {}
    if has_contributions:
        abstention = "is_abstention" if "is_abstention" in _columns(conn, "signal_contributions") else "0"
        try:
            for signal_id, trained_model_id, is_abstention in conn.execute(
                    f"SELECT signal_id, trained_model_id, {abstention} FROM signal_contributions "
                    f"ORDER BY signal_id, trained_model_id"):
                contributions.setdefault(signal_id, []).append(
                    {"trained_model_id": trained_model_id, "is_abstention": bool(is_abstention)})
        except sqlite3.OperationalError:
            contributions = {}

    subjects = []
    for row in rows:
        chosen = attribute_model(contributions.get(row[0], []), catalogue)
        trained_model_id = chosen["trained_model_id"] if chosen else None
        model = catalogue.get(trained_model_id, {}) if trained_model_id else {}
        forecast = forecast_for(model.get("label_name"), model.get("label_version"),
                                model.get("family"), row[6])
        if row[12]:
            # The signal states its own horizon; it outranks the model's label.
            forecast["horizon"] = f"{int(row[12])}d"
        if forecast["target"] == measurement_v2.TARGET_PROBABILITY:
            forecast["target"] = None                       # a signal's expected_return is a return
        subjects.append({
            "subject_kind": SubjectKind.SIGNAL,
            "subject_id": row[0],
            "instrument_id": row[1],
            "direction": row[2],
            "signal_status": row[3],
            "strength": row[4],
            "confidence": row[5],
            "expected_return": row[6],
            "cutoff": _parse(row[7]),
            "strategy_id": row[8],
            "market_regime": row[9],
            "event_type": row[10],
            "trained_model_id": trained_model_id,
            "model_status": model.get("status"),
            "forecast": forecast,
            "decision_at": _parse(row[13]),
            "contributing_models": sorted({c["trained_model_id"] for c in contributions.get(row[0], [])
                                           if c.get("trained_model_id")}),
        })
    return subjects


def load_prediction_subjects(conn: sqlite3.Connection,
                             limit: Optional[int] = None,
                             since: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Predictions to measure (§3, §4).

    A prediction is a NUMBER, not a direction, so its direction is
    derived from the sign of `predicted_value` purely to make the
    excursion arithmetic well-defined. That derived direction is not a
    trading claim — the signal layer is what turns a number into a
    claim — and keeping the two measurements separate is the whole
    point of §2: a model can be directionally right while the signal
    built on it is suppressed, and vice versa.

    Abstentions are skipped. A model that declined to predict made no
    claim, and scoring the absence of a claim would make abstaining a
    way to improve one's record.
    """
    if not (_table_exists(conn, "predictions")
            and _table_exists(conn, "research_observations")):
        return []

    have = _columns(conn, "predictions")
    predicted_at = "p.predicted_at" if "predicted_at" in have else "NULL"
    predicted_class = "p.predicted_class" if "predicted_class" in have else "NULL"
    sql = f"""
        SELECT p.prediction_id, o.instrument_id, p.predicted_value,
               p.confidence, p.information_cutoff, p.trained_model_id,
               o.market_regime, o.event_type, p.observation_id,
               {predicted_at}, {predicted_class}
        FROM predictions p
        JOIN research_observations o ON o.observation_id = p.observation_id
        WHERE p.information_cutoff IS NOT NULL
          AND COALESCE(p.is_abstention, 0) = 0
          AND p.predicted_value IS NOT NULL
    """
    # M03 (QB-193, review finding): ONE current prediction per (model,
    # observation) takes effect only through EXPLICIT supersession: once the
    # owner has applied scripts/migrate_unique_indexes.py (columns
    # superseded_by / superseded_at), a superseded prediction is no longer a
    # new subject. Before that the legacy population (every prediction) is
    # unchanged -- choosing subjects silently would change which outcomes
    # enter research (versioning rule). A superseded prediction that already
    # has a PENDING outcome is still measured, so it can settle.
    if "superseded_at" in have:
        still_pending = ""
        if _table_exists(conn, "outcome_measurements"):
            still_pending = (" OR EXISTS (SELECT 1 FROM outcome_measurements m "
                             "WHERE m.subject_kind = 'prediction' AND m.subject_id = p.prediction_id "
                             "AND m.status = 'pending')")
        sql += f" AND (p.superseded_at IS NULL{still_pending})"
    params: List[Any] = []
    if since:
        sql += " AND p.information_cutoff >= ?"
        params.append(since)
    sql += " ORDER BY p.information_cutoff DESC, p.prediction_id"
    if limit:
        sql += " LIMIT ?"
        params.append(limit)

    catalogue = model_catalogue(conn)

    subjects = []
    for row in conn.execute(sql, params):
        predicted = row[2]
        model = catalogue.get(row[5], {})
        forecast = forecast_for(model.get("label_name"), model.get("label_version"),
                                model.get("family"), predicted)
        probabilistic = forecast["target"] == measurement_v2.TARGET_PROBABILITY
        if row[10] in ("up", "down"):
            # A probabilistic model emits P(up) in [0, 1]. Its SIGN says
            # nothing -- every probability is positive -- so the claim is
            # read from the class it predicted.
            direction = "long" if row[10] == "up" else "short"
        elif probabilistic:
            direction = "long" if predicted > 0.5 else ("short" if predicted < 0.5 else "neutral")
        else:
            direction = "long" if predicted > 0 else ("short" if predicted < 0 else "neutral")
        subjects.append({
            "subject_kind": SubjectKind.PREDICTION,
            "subject_id": row[0],
            "instrument_id": row[1],
            "direction": direction,
            # A probability is not an expected return and is never stored as one.
            "expected_return": None if probabilistic else predicted,
            "confidence": row[3],
            "cutoff": _parse(row[4]),
            "trained_model_id": row[5],
            "model_status": model.get("status"),
            "market_regime": row[6],
            "event_type": row[7],
            "forecast": forecast,
            "decision_at": _parse(row[9]),
        })
    return subjects


def existing_identities(conn: sqlite3.Connection, method_version: str,
                        statuses: Sequence[str]) -> set:
    """Which (kind, id, horizon) rows already hold a settled measurement."""
    if not _table_exists(conn, "outcome_measurements"):
        return set()
    placeholders = ",".join("?" * len(statuses))
    return {
        tuple(row) for row in conn.execute(f"""
            SELECT subject_kind, subject_id, horizon FROM outcome_measurements
            WHERE method_version = ? AND status IN ({placeholders})
        """, (method_version, *statuses))
    }


SETTLED_STATUSES = (OutcomeStatus.AVAILABLE.value, OutcomeStatus.INSUFFICIENT_DATA.value,
                    OutcomeStatus.INVALID.value)

_MEASUREMENT_COLUMNS = (
    "subject_kind", "subject_id", "horizon", "method_version",
    "horizon_value", "horizon_unit", "status",
    "information_cutoff", "window_start", "window_end",
    "reference_price", "reference_at", "reference_rule",
    "end_price", "end_at", "simple_return", "log_return",
    "mfe", "mae", "mfe_at", "mae_at",
    "time_to_mfe_seconds", "time_to_mae_seconds",
    "expected_direction", "realized_direction", "direction_result",
    "expected_return", "error", "absolute_error",
    "data_source", "data_interval", "bars_observed", "data_as_of",
    "instrument_id", "trained_model_id", "model_status", "strategy_id",
    "market_regime", "event_type", "confidence", "strength",
    "signal_status", "notes_json", "computed_at",
    "benchmark_id", "benchmark_return", "abnormal_return",
    "forecast_horizon", "forecast_target", "forecast_label_version",
    "forecast_realized", "error_basis", "decision_at", "decision_timing",
    "inputs_digest", "measurement_origin",
)


def _iso(value):
    return value.isoformat() if value else None


def _row(outcome: OutcomeMeasurement) -> tuple:
    import json
    return (
        outcome.subject_kind.value, outcome.subject_id,
        outcome.horizon.key, outcome.method_version,
        outcome.horizon.horizon_value, outcome.horizon.horizon_unit,
        outcome.status.value,
        _iso(outcome.information_cutoff), _iso(outcome.window_start),
        _iso(outcome.window_end),
        outcome.reference_price, _iso(outcome.reference_at),
        outcome.reference_rule.value,
        outcome.end_price, _iso(outcome.end_at),
        outcome.simple_return, outcome.log_return,
        outcome.mfe, outcome.mae, _iso(outcome.mfe_at), _iso(outcome.mae_at),
        outcome.time_to_mfe_seconds, outcome.time_to_mae_seconds,
        outcome.expected_direction, outcome.realized_direction,
        outcome.direction_result.value,
        outcome.expected_return, outcome.error, outcome.absolute_error,
        outcome.data_source, outcome.data_interval, outcome.bars_observed,
        _iso(outcome.data_as_of),
        outcome.instrument_id, outcome.trained_model_id,
        outcome.model_status, outcome.strategy_id, outcome.market_regime,
        outcome.event_type, outcome.confidence, outcome.strength,
        outcome.signal_status, json.dumps(outcome.notes),
        _iso(outcome.computed_at) or datetime.now(timezone.utc).isoformat(),
        outcome.benchmark_id, outcome.benchmark_return, outcome.abnormal_return,
        outcome.forecast_horizon, outcome.forecast_target, outcome.forecast_label_version,
        outcome.forecast_realized, outcome.error_basis, _iso(outcome.decision_at),
        outcome.decision_timing, outcome.inputs_digest, outcome.measurement_origin,
    )


def _same(first: Optional[float], second: Optional[float]) -> bool:
    if first is None or second is None:
        return first is None and second is None
    return abs(first - second) <= 1e-12


def save(conn: sqlite3.Connection,
         outcomes: Iterable[OutcomeMeasurement],
         rescore_reason: Optional[str] = None,
         report: Optional[Dict[str, int]] = None) -> int:
    """
    Persist. Returns the number of rows written to `outcome_measurements`.

    A SETTLED MEASUREMENT IS IMMUTABLE (2026-11-13). The write used to be
    INSERT OR REPLACE for every row, so `--rescore` overwrote AVAILABLE
    results in place: a number somebody had already read changed under
    them, with no record of what it had been. Now:

      * a row that does not exist, or is still PENDING, is written;
      * a row that is settled (available, insufficient, invalid) is never
        replaced. A recomputation that agrees with it writes nothing; one
        that DIFFERS is appended to `outcome_measurement_revisions`,
        numbered, marked `recomputed`, with the reason and with what the
        original said. The original stays exactly as it was.

    A different METHODOLOGY is a different `method_version` and therefore a
    different row; it never meets this rule.
    """
    import json

    initialize_outcome_schema(conn)
    counts = report if report is not None else {}
    for key in ("written", "confirmed", "preserved", "revisions"):
        counts.setdefault(key, 0)
    insert = (f"INSERT OR REPLACE INTO outcome_measurements ({', '.join(_MEASUREMENT_COLUMNS)}) "
              f"VALUES ({','.join('?' * len(_MEASUREMENT_COLUMNS))})")

    for outcome in outcomes:
        identity = (outcome.subject_kind.value, outcome.subject_id, outcome.horizon.key,
                    outcome.method_version)
        stored = conn.execute(
            "SELECT status, simple_return, reference_at, end_at, inputs_digest, computed_at, "
            "abnormal_return, error "
            "FROM outcome_measurements WHERE subject_kind = ? AND subject_id = ? AND horizon = ? "
            "AND method_version = ?", identity).fetchone()
        if stored is not None and stored[0] in SETTLED_STATUSES:
            # M03 (QB-118): "agrees" also requires the same abnormal return,
            # the same forecast error and -- when both rows carry one -- the
            # same inputs digest. A corrected benchmark bar used to change the
            # abnormal return while the subject leg matched, so the
            # recomputation was counted "confirmed" and discarded with no
            # revision. A legacy row with no digest is compared on values.
            digest_agrees = (not stored[4] or not outcome.inputs_digest
                             or stored[4] == outcome.inputs_digest)
            agrees = (stored[0] == outcome.status.value and _same(stored[1], outcome.simple_return)
                      and stored[2] == _iso(outcome.reference_at) and stored[3] == _iso(outcome.end_at)
                      and _same(stored[6], outcome.abnormal_return) and _same(stored[7], outcome.error)
                      and digest_agrees)
            if agrees:
                counts["confirmed"] += 1
                continue
            if outcome.status == OutcomeStatus.PENDING:
                counts["preserved"] += 1            # a settled result is never downgraded to "not yet"
                continue
            revision = conn.execute(
                "SELECT COALESCE(MAX(revision), 0) + 1 FROM outcome_measurement_revisions "
                "WHERE subject_kind = ? AND subject_id = ? AND horizon = ? AND method_version = ?",
                identity).fetchone()[0]
            outcome.measurement_origin = ORIGIN_RECOMPUTED
            conn.execute(
                "INSERT INTO outcome_measurement_revisions VALUES "
                "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (*identity, revision, ORIGIN_RECOMPUTED,
                 rescore_reason or "recomputation differs from the stored measurement",
                 outcome.status.value, outcome.simple_return, outcome.abnormal_return,
                 outcome.reference_price, _iso(outcome.reference_at), outcome.end_price,
                 _iso(outcome.end_at), outcome.error, outcome.inputs_digest,
                 stored[0], stored[1], stored[4], stored[5],
                 json.dumps(dict(zip(_MEASUREMENT_COLUMNS, _row(outcome))), sort_keys=True),
                 _iso(outcome.computed_at) or datetime.now(timezone.utc).isoformat()))
            counts["revisions"] += 1
            counts["preserved"] += 1
            continue
        conn.execute(insert, _row(outcome))
        counts["written"] += 1
    conn.commit()
    return counts["written"]


def run(conn: sqlite3.Connection, *,
        horizons: Sequence[str] = DEFAULT_HORIZONS,
        subject_kinds: Sequence[SubjectKind] = (SubjectKind.SIGNAL,),
        limit: Optional[int] = None,
        since: Optional[str] = None,
        rescore: bool = False,
        method_version: str = OUTCOME_METHOD_VERSION,
        now: Optional[datetime] = None) -> tuple:
    """
    Measure everything measurable and return `(outcomes, report)`.

    Nothing is written here — persistence is the caller's, so a dry run
    is the default shape rather than a flag threaded through every
    layer. That is the same convention `inference.score()` uses.
    """
    windows = parse_horizons(horizons)
    as_of = data_as_of(conn) or now
    report = MeasurementReport(horizons=[w.key for w in windows],
                               data_as_of=as_of, method_version=method_version)

    subjects: List[Dict[str, Any]] = []
    if SubjectKind.SIGNAL in subject_kinds:
        subjects += load_signal_subjects(conn, limit, since)
    if SubjectKind.PREDICTION in subject_kinds:
        subjects += load_prediction_subjects(conn, limit, since)
    report.subjects = len(subjects)

    # A settled row is skipped unless --rescore. PENDING is never
    # skipped: it exists precisely to be revisited once the data
    # catches up (§31, §33).
    settled = existing_identities(
        conn, method_version,
        (OutcomeStatus.AVAILABLE.value, OutcomeStatus.INSUFFICIENT_DATA.value,
         OutcomeStatus.INVALID.value)) if not rescore else set()

    # Bars are loaded once per (instrument, interval) and reused across
    # every horizon, rather than once per horizon per subject. With
    # seven horizons that is a sevenfold reduction in queries, and it is
    # the difference between a minute and ten.
    #
    # THE CACHE IS PER SUBJECT (fixed 2026-11-12). It used to be keyed by
    # (instrument, interval) for the whole run but filled with the bars at
    # or after the FIRST subject's cutoff. Subjects arrive newest first, so
    # every older subject on the same instrument was measured from the
    # newest subject's date: its "reference price" was a bar weeks after
    # its own cutoff, stored AVAILABLE and never revisited. Bars now start
    # at each subject's own cutoff; only the horizons of one subject share
    # them. The load is bounded to what those horizons can use.
    daily_bars = max([w.bars or 0 for w in windows if w.horizon_unit == "d"] or [0])
    intraday_span = max([w.duration for w in windows if w.horizon_unit != "d"] or [timedelta(0)])
    series_clock: Dict[tuple, Optional[datetime]] = {}
    outcomes: List[OutcomeMeasurement] = []

    # METHOD v2 (opt-in): point-in-time reference, calendar-exact horizon,
    # forecast scored on its own horizon only. See measurement_v2.
    pit = measurement_v2.uses_pit_method(method_version)
    guard = PriceBasisGuard(conn) if pit else None
    benchmark_daily: Optional[Dict[datetime, Dict[str, Any]]] = None

    for subject in subjects:
        cutoff = subject.get("cutoff")
        instrument_id = subject.get("instrument_id")
        direction = (subject.get("direction") or "").strip().lower()
        if cutoff is None or not instrument_id:
            report.skipped_no_direction += 1
            continue
        if direction in ("", "no_signal", "none"):
            # An abstention is not a claim, so there is nothing to score.
            report.skipped_no_direction += 1
            continue

        bar_cache: Dict[str, List[Dict[str, Any]]] = {}       # this subject only
        for window in windows:
            identity = (subject["subject_kind"].value, subject["subject_id"],
                        window.key)
            if identity in settled:
                report.skipped_existing += 1
                continue

            interval = INTERVAL_FOR_UNIT[window.horizon_unit]
            key = interval
            clock_key = (instrument_id, interval)
            if clock_key not in series_clock:
                series_clock[clock_key] = series_as_of(conn, instrument_id, interval)
            common = dict(
                instrument_id=instrument_id,
                trained_model_id=subject.get("trained_model_id"),
                model_status=subject.get("model_status"),
                strategy_id=subject.get("strategy_id"),
                market_regime=subject.get("market_regime"),
                event_type=subject.get("event_type"),
                confidence=subject.get("confidence"),
                strength=subject.get("strength"),
                signal_status=subject.get("signal_status"))

            if pit:
                if window.horizon_unit == "d":
                    if "daily_v2" not in bar_cache:
                        # From BEFORE the cutoff: the reference session's bar is
                        # stamped at midnight, hours before an intraday claim.
                        bar_cache["daily_v2"] = measurement_v2.load_daily(
                            conn, instrument_id, cutoff - timedelta(days=14),
                            cutoff + _calendar_bound(daily_bars + 2))
                    if benchmark_daily is None:
                        benchmark_daily = measurement_v2.load_daily(
                            conn, BENCHMARK_ID, datetime(1990, 1, 1, tzinfo=timezone.utc))
                    outcome = measurement_v2.measure_daily(
                        subject["subject_kind"], subject["subject_id"], window,
                        cutoff=cutoff, direction=direction, bars=bar_cache["daily_v2"],
                        benchmark_bars=benchmark_daily, data_as_of=as_of,
                        series_as_of=series_clock[clock_key], guard=guard,
                        forecast=subject.get("forecast"), decision_at=subject.get("decision_at"),
                        data_source=DATA_SOURCE, method_version=method_version, **common)
                else:
                    if key not in bar_cache:
                        bar_cache[key] = load_bars(
                            conn, instrument_id, interval, cutoff, limit=20000,
                            end=cutoff + intraday_span + timedelta(days=7))
                    outcome = measurement_v2.measure_intraday(
                        subject["subject_kind"], subject["subject_id"], window,
                        cutoff=cutoff, direction=direction, bars=bar_cache[key],
                        data_as_of=as_of, series_as_of=series_clock[clock_key],
                        forecast=subject.get("forecast"), decision_at=subject.get("decision_at"),
                        interval=interval, data_source=DATA_SOURCE,
                        method_version=method_version, **common)
                contributors = subject.get("contributing_models") or []
                if len(contributors) > 1:
                    outcome.notes.append(
                        f"attributed to {subject.get('trained_model_id')}; "
                        f"{len(contributors)} models contributed: {', '.join(contributors)}")
                outcomes.append(outcome)
                report.count(outcome)
                if outcome.error is not None:
                    report.forecasts_scored += 1
                continue

            if key not in bar_cache:
                if window.horizon_unit == "d":
                    bar_cache[key] = load_bars(conn, instrument_id, interval, cutoff,
                                               limit=daily_bars + 2)
                else:
                    bar_cache[key] = load_bars(
                        conn, instrument_id, interval, cutoff, limit=20000,
                        end=cutoff + intraday_span + timedelta(days=7))
            outcome = measure(
                subject["subject_kind"], subject["subject_id"], window,
                cutoff=cutoff, direction=direction, bars=bar_cache[key],
                series_as_of=series_clock[clock_key],
                data_as_of=as_of, expected_return=subject.get("expected_return"),
                interval=interval, data_source=DATA_SOURCE,
                method_version=method_version, **common)
            outcomes.append(outcome)
            report.count(outcome)
            if outcome.error is not None:
                report.forecasts_scored += 1

    return outcomes, report
