"""
src/data_access/signal_repository.py
-----------------------------------------
Read/write access for Phase 10 signals.

SIGNAL IDENTITY IS THE CORE IDEA HERE (spec §22)
----------------------------------------------------
`signal_identity_hash` is derived from (strategy_id, strategy_version,
configuration_version, instrument_id, source_information_cutoff). Two
generation runs over the SAME information state produce the same hash.

That is what makes generation idempotent without overwriting: calling
the generator twice does not create a second signal, because the
second one is recognized as the same claim about the same information.
It also means a genuinely NEW information state produces a genuinely
new signal, which is correct — the system did learn something new.

Note what is deliberately NOT in the hash: strength, confidence,
direction. If the same strategy on the same information produced a
different direction, that is a bug worth surfacing, not a new signal
worth storing. Including the output in the identity would hide it.

SUPERSEDING, NOT UPDATING (spec §15, §45)
---------------------------------------------
When a newer signal covers the same instrument and strategy, the older
one is marked SUPERSEDED and points at its replacement. Its row is not
modified otherwise. Reconstructing what the system believed at any past
moment stays possible, which is the whole point of an audit trail.
"""

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src.domain.signal_models import identity_hash_for  # noqa: E402  (M04, QB-105)
from src.domain.signal_models import (
    Signal, SignalCandidate, SignalContext, SignalDirection, SignalExplanation,
    SignalProvenance, SignalStatus, SignalStrategyDefinition, SignalType,
    AgreementState, ModelContribution, SuppressionReason,
)


class SignalHistoryConflict(Exception):
    """A save would replace a stored signal with a different claim."""


def compute_identity_hash(strategy_id: str, strategy_version: str,
                          configuration_version: str, instrument_id: str,
                          source_information_cutoff: Optional[datetime]) -> str:
    """
    Deterministic identity for a signal claim. See module docstring for
    what is included and, more importantly, what is not.
    """
    cutoff = source_information_cutoff.isoformat() if source_information_cutoff else "none"
    raw = f"{strategy_id}|{strategy_version}|{configuration_version}|{instrument_id}|{cutoff}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _parse(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value) if value else None


class SignalRepository:
    """Persists and retrieves signals, strategies, and their contributions."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ---------------- strategies ----------------

    def save_strategy(self, definition: SignalStrategyDefinition) -> None:
        self.conn.execute("""
            INSERT OR REPLACE INTO signal_strategies
            (strategy_id, version, name, signal_type, description, is_active,
             configuration_version, parameters_json, created_at)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (definition.strategy_id, definition.version, definition.name,
              definition.signal_type.value, definition.description,
              int(definition.is_active), definition.configuration_version,
              json.dumps(definition.parameters), _iso(definition.created_at)))
        self.conn.commit()

    def get_strategy(self, strategy_id: str, version: str) -> Optional[SignalStrategyDefinition]:
        row = self.conn.execute("""
            SELECT strategy_id, version, name, signal_type, description, is_active,
                   configuration_version, parameters_json, created_at
            FROM signal_strategies WHERE strategy_id = ? AND version = ?
        """, (strategy_id, version)).fetchone()
        if row is None:
            return None
        return SignalStrategyDefinition(
            strategy_id=row[0], version=row[1], name=row[2],
            signal_type=SignalType(row[3]), description=row[4],
            is_active=bool(row[5]), configuration_version=row[6],
            parameters=json.loads(row[7]), created_at=_parse(row[8]),
        )

    def active_strategies(self) -> List[SignalStrategyDefinition]:
        rows = self.conn.execute(
            "SELECT strategy_id, version FROM signal_strategies WHERE is_active = 1").fetchall()
        found = [self.get_strategy(sid, ver) for sid, ver in rows]
        return [s for s in found if s is not None]

    # ---------------- signals ----------------

    def find_by_identity(self, identity_hash: str) -> Optional[Signal]:
        """The idempotency check: has this exact claim already been recorded?"""
        row = self.conn.execute(
            "SELECT signal_id FROM signals WHERE signal_identity_hash = ? LIMIT 1",
            (identity_hash,)).fetchone()
        return self.get(row[0]) if row else None

    def _identity(self, signal: Signal) -> str:
        # M04 (QB-105): the identity under the signal's own identity version
        # (v1 is byte-identical to compute_identity_hash above).
        return identity_hash_for(signal)

    # ---------------- M04 (QB-112): lifecycle log ----------------

    def _has_table(self, name: str) -> bool:
        return self.conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                                 (name,)).fetchone() is not None

    def record_transition(self, signal_id: str, from_status: Optional[str], to_status: str,
                          at: Optional[datetime] = None, reason: str = "") -> None:
        """Append one status change (no commit). A no-op on a database without the log."""
        if not self._has_table("signal_status_transitions") or from_status == to_status:
            return
        sequence = self.conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 FROM signal_status_transitions WHERE signal_id = ?",
            (signal_id,)).fetchone()[0]
        moment = (at or datetime.now(timezone.utc)).isoformat()
        self.conn.execute("INSERT INTO signal_status_transitions VALUES (?,?,?,?,?,?)",
                          (signal_id, sequence, from_status, to_status, moment, reason))

    def status_as_of(self, signal_id: str, moment: datetime) -> Optional[str]:
        """The status the log says the signal had at `moment`; None when the log has nothing for it."""
        if not self._has_table("signal_status_transitions"):
            return None
        row = self.conn.execute(
            "SELECT to_status FROM signal_status_transitions WHERE signal_id = ? AND at <= ? "
            "ORDER BY at DESC, sequence DESC LIMIT 1", (signal_id, moment.isoformat())).fetchone()
        return row[0] if row else None

    def history_conflict(self, signal: Signal) -> Optional[str]:
        """
        The identity hash ALREADY stored under this signal's id, when it is a
        different claim. `signal_id` and the identity hash are derived from
        different version fields, so two different claims can share an id;
        saving the second would silently replace the first.
        """
        row = self.conn.execute(
            "SELECT signal_identity_hash FROM signals WHERE signal_id = ?",
            (signal.signal_id,)).fetchone()
        return row[0] if row and row[0] != self._identity(signal) else None

    def save(self, signal: Signal, commit: bool = True) -> str:
        """
        Write a signal and its children. Returns the signal_id.

        Uses INSERT OR REPLACE on signal_id: a caller re-saving the
        SAME signal object (e.g. after a status transition) updates it,
        while a genuinely different claim gets a different id. Duplicate
        prevention happens earlier, via find_by_identity.

        A stored signal is never replaced by a DIFFERENT claim: if the id is
        taken by another identity the write is refused
        (`SignalHistoryConflict`) rather than erasing a recorded signal.

        `commit=False` leaves the transaction open, so a caller can make the
        save and a supersession one atomic change.
        """
        p = signal.provenance
        c = signal.context
        identity = self._identity(signal)
        stored = self.history_conflict(signal)
        previous_status = self.conn.execute(
            "SELECT status FROM signals WHERE signal_id = ?", (signal.signal_id,)).fetchone()
        if stored is not None:
            raise SignalHistoryConflict(
                f"signal id {signal.signal_id} already records a different claim "
                f"(identity {stored}); refusing to overwrite it with identity {identity}")

        try:
            self.conn.execute("""
                INSERT INTO signals (
                    signal_id, signal_identity_hash, instrument_id, security_id, company_id,
                    signal_type, direction, status, strength, confidence, expected_return,
                    expected_return_horizon_days, probability_up, agreement_state,
                    observation_id, event_id, strategy_id, strategy_version,
                    configuration_version, feature_set_version, dataset_version,
                    source_information_cutoff, provenance_inputs_json,
                    market_regime, volatility_percentile, relative_volume, liquidity_note,
                    event_type, event_corroboration_state, independent_source_count,
                    data_quality_level, explanation_summary, explanation_factors_json,
                    explanation_caveats_json, suppression_note, created_at, valid_from,
                    valid_until, superseded_by, metadata_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                -- M03 (QB-241): an upsert on signal_id. A REPLACE would also resolve a
                -- conflict on the UNIQUE identity-hash index by DELETING the other row;
                -- this raises instead (refused as SignalHistoryConflict below).
                ON CONFLICT (signal_id) DO UPDATE SET
                    signal_identity_hash = excluded.signal_identity_hash,
                    instrument_id = excluded.instrument_id,
                    security_id = excluded.security_id,
                    company_id = excluded.company_id,
                    signal_type = excluded.signal_type,
                    direction = excluded.direction,
                    status = excluded.status,
                    strength = excluded.strength,
                    confidence = excluded.confidence,
                    expected_return = excluded.expected_return,
                    expected_return_horizon_days = excluded.expected_return_horizon_days,
                    probability_up = excluded.probability_up,
                    agreement_state = excluded.agreement_state,
                    observation_id = excluded.observation_id,
                    event_id = excluded.event_id,
                    strategy_id = excluded.strategy_id,
                    strategy_version = excluded.strategy_version,
                    configuration_version = excluded.configuration_version,
                    feature_set_version = excluded.feature_set_version,
                    dataset_version = excluded.dataset_version,
                    source_information_cutoff = excluded.source_information_cutoff,
                    provenance_inputs_json = excluded.provenance_inputs_json,
                    market_regime = excluded.market_regime,
                    volatility_percentile = excluded.volatility_percentile,
                    relative_volume = excluded.relative_volume,
                    liquidity_note = excluded.liquidity_note,
                    event_type = excluded.event_type,
                    event_corroboration_state = excluded.event_corroboration_state,
                    independent_source_count = excluded.independent_source_count,
                    data_quality_level = excluded.data_quality_level,
                    explanation_summary = excluded.explanation_summary,
                    explanation_factors_json = excluded.explanation_factors_json,
                    explanation_caveats_json = excluded.explanation_caveats_json,
                    suppression_note = excluded.suppression_note,
                    created_at = excluded.created_at,
                    valid_from = excluded.valid_from,
                    valid_until = excluded.valid_until,
                    superseded_by = excluded.superseded_by,
                    metadata_json = excluded.metadata_json
            """, (
                signal.signal_id, identity, signal.instrument_id, signal.security_id,
                signal.company_id, signal.signal_type.value, signal.direction.value,
                signal.status.value, signal.strength, signal.confidence,
                signal.expected_return, signal.expected_return_horizon_days,
                signal.probability_up, signal.agreement_state.value,
                p.observation_id, p.event_id, p.strategy_id, p.strategy_version,
                p.configuration_version, p.feature_set_version, p.dataset_version,
                _iso(p.source_information_cutoff), json.dumps(p.inputs, default=str),
                c.market_regime, c.volatility_percentile, c.relative_volume, c.liquidity_note,
                c.event_type, c.event_corroboration_state, c.independent_source_count,
                c.data_quality_level, signal.explanation.summary,
                json.dumps(signal.explanation.factors), json.dumps(signal.explanation.caveats),
                signal.suppression_note, _iso(signal.created_at), _iso(signal.valid_from),
                _iso(signal.valid_until), signal.superseded_by,
                json.dumps(signal.metadata, default=str),
            ))
        except sqlite3.IntegrityError as exc:
            # M03 (QB-241): the UNIQUE identity-hash index (scripts/migrate_unique_indexes.py)
            # refused a second row for the same claim: a concurrent writer recorded it first.
            raise SignalHistoryConflict(
                f"signal identity {identity} is already recorded under another signal id; "
                f"refusing to insert {signal.signal_id} ({exc})") from exc

        self.conn.execute("DELETE FROM signal_contributions WHERE signal_id = ?", (signal.signal_id,))
        for contribution in signal.contributions:
            self.conn.execute("""
                INSERT OR REPLACE INTO signal_contributions
                (signal_id, prediction_id, trained_model_id, model_qualified_id,
                 predicted_value, probability_up, confidence, weight, reliability,
                 is_abstention, note)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (signal.signal_id, contribution.prediction_id, contribution.trained_model_id,
                  contribution.model_qualified_id, contribution.predicted_value,
                  contribution.probability_up, contribution.confidence, contribution.weight,
                  contribution.reliability, int(contribution.is_abstention), contribution.note))

        self.conn.execute("DELETE FROM signal_suppressions WHERE signal_id = ?", (signal.signal_id,))
        for reason in signal.suppression_reasons:
            self.conn.execute(
                "INSERT OR REPLACE INTO signal_suppressions (signal_id, reason) VALUES (?,?)",
                (signal.signal_id, reason.value))

        # M04 (QB-105): the additive identity columns, set ONCE on a newly
        # inserted row (a re-save never touches them: the upsert above lists
        # its own columns only, so they keep what was recorded at creation).
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(signals)")}
        if previous_status is None and {"validation_config_version", "identity_version"} <= columns:
            self.conn.execute(
                "UPDATE signals SET validation_config_version = ?, identity_version = ? WHERE signal_id = ?",
                (p.validation_config_version, p.identity_version, signal.signal_id))
        # M04 (QB-112): the lifecycle log.
        self.record_transition(signal.signal_id, previous_status[0] if previous_status else None,
                               signal.status.value,
                               at=signal.created_at if previous_status is None else None,
                               reason="created" if previous_status is None else "re-saved")
        # M04 (P2): the signal's lineage, append-only, in THIS transaction
        # (a later re-save never rewrites what was known when it was made).
        from src.signals.provenance import record_provenance
        record_provenance(self.conn, signal)

        if commit:
            self.conn.commit()
        return signal.signal_id

    def get(self, signal_id: str) -> Optional[Signal]:
        row = self.conn.execute("SELECT * FROM signals WHERE signal_id = ?", (signal_id,)).fetchone()
        if row is None:
            return None
        columns = [d[0] for d in self.conn.execute("SELECT * FROM signals LIMIT 0").description]
        data = dict(zip(columns, row))

        signal = Signal(
            signal_id=data["signal_id"], instrument_id=data["instrument_id"],
            signal_type=SignalType(data["signal_type"]),
            direction=SignalDirection(data["direction"]),
            status=SignalStatus(data["status"]),
            strength=data["strength"], confidence=data["confidence"],
            expected_return=data["expected_return"],
            expected_return_horizon_days=data["expected_return_horizon_days"],
            probability_up=data["probability_up"],
            security_id=data["security_id"], company_id=data["company_id"],
            agreement_state=AgreementState(data["agreement_state"]),
            provenance=SignalProvenance(
                observation_id=data["observation_id"], event_id=data["event_id"],
                instrument_id=data["instrument_id"],
                feature_set_version=data["feature_set_version"],
                dataset_version=data["dataset_version"],
                strategy_id=data["strategy_id"], strategy_version=data["strategy_version"],
                configuration_version=data["configuration_version"],
                validation_config_version=data.get("validation_config_version"),
                identity_version=data.get("identity_version") or "signal-identity-v1",
                source_information_cutoff=_parse(data["source_information_cutoff"]),
                inputs=json.loads(data["provenance_inputs_json"]),
            ),
            context=SignalContext(
                market_regime=data["market_regime"],
                volatility_percentile=data["volatility_percentile"],
                relative_volume=data["relative_volume"],
                liquidity_note=data["liquidity_note"],
                event_type=data["event_type"],
                event_corroboration_state=data["event_corroboration_state"],
                independent_source_count=data["independent_source_count"],
                data_quality_level=data["data_quality_level"],
            ),
            explanation=SignalExplanation(
                summary=data["explanation_summary"],
                factors=json.loads(data["explanation_factors_json"]),
                caveats=json.loads(data["explanation_caveats_json"]),
            ),
            suppression_note=data["suppression_note"],
            created_at=_parse(data["created_at"]),
            valid_from=_parse(data["valid_from"]),
            valid_until=_parse(data["valid_until"]),
            superseded_by=data["superseded_by"],
            metadata=json.loads(data["metadata_json"]),
        )

        for r in self.conn.execute("""
            SELECT prediction_id, trained_model_id, model_qualified_id, predicted_value,
                   probability_up, confidence, weight, reliability, is_abstention, note
            FROM signal_contributions WHERE signal_id = ?
        """, (signal_id,)):
            signal.contributions.append(ModelContribution(
                prediction_id=r[0], trained_model_id=r[1], model_qualified_id=r[2],
                predicted_value=r[3], probability_up=r[4], confidence=r[5],
                weight=r[6], reliability=r[7], is_abstention=bool(r[8]), note=r[9]))

        for (reason,) in self.conn.execute(
                "SELECT reason FROM signal_suppressions WHERE signal_id = ?", (signal_id,)):
            signal.suppression_reasons.append(SuppressionReason(reason))

        return signal

    def supersede(self, old_signal_id: str, new_signal_id: str, commit: bool = True) -> None:
        """
        Mark an older signal as replaced. Its claim is left intact:
        only the lifecycle pointer changes (spec 15, 45).
        """
        previous = self.conn.execute("SELECT status FROM signals WHERE signal_id = ?",
                                     (old_signal_id,)).fetchone()
        self.conn.execute(
            "UPDATE signals SET status = ?, superseded_by = ? WHERE signal_id = ?",
            (SignalStatus.SUPERSEDED.value, new_signal_id, old_signal_id))
        if previous is not None:
            self.record_transition(old_signal_id, previous[0], SignalStatus.SUPERSEDED.value,
                                   reason=f"superseded by {new_signal_id}")
        if commit:
            self.conn.commit()

    def expire_before(self, moment: datetime) -> int:
        """
        Move ACTIVE signals whose validity has passed into EXPIRED.

        Returns the number changed. Only ACTIVE rows are touched:
        expiring a SUPPRESSED or REJECTED signal would erase why it was
        withheld.
        """
        expiring = [row[0] for row in self.conn.execute(
            "SELECT signal_id FROM signals WHERE status = ? AND valid_until IS NOT NULL AND valid_until < ?",
            (SignalStatus.ACTIVE.value, moment.isoformat()))]
        cursor = self.conn.execute("""
            UPDATE signals SET status = ?
            WHERE status = ? AND valid_until IS NOT NULL AND valid_until < ?
        """, (SignalStatus.EXPIRED.value, SignalStatus.ACTIVE.value, moment.isoformat()))
        for signal_id in expiring:
            self.record_transition(signal_id, SignalStatus.ACTIVE.value, SignalStatus.EXPIRED.value,
                                   at=moment, reason="validity passed")
        self.conn.commit()
        return cursor.rowcount

    def active_signals(self, instrument_id: Optional[str] = None) -> List[Signal]:
        sql = "SELECT signal_id FROM signals WHERE status = ?"
        params: List[Any] = [SignalStatus.ACTIVE.value]
        if instrument_id:
            sql += " AND instrument_id = ?"
            params.append(instrument_id)
        sql += " ORDER BY created_at DESC"
        found = [self.get(row[0]) for row in self.conn.execute(sql, params)]
        return [s for s in found if s is not None]

    def signals_as_of(self, moment: datetime, instrument_id: Optional[str] = None,
                      known_at_moment: bool = False) -> List[Signal]:
        """
        What the system believed at a past moment (spec §28, historical
        replay).

        Filters on source_information_cutoff, not created_at: the
        question is what INFORMATION the signal was built from, not
        when the row happened to be written. A backfill run today over
        last month's data must not appear as if it were known today.
        """
        sql = ("SELECT signal_id FROM signals "
               "WHERE source_information_cutoff IS NOT NULL AND source_information_cutoff <= ?")
        params: List[Any] = [moment.isoformat()]
        if instrument_id:
            sql += " AND instrument_id = ?"
            params.append(instrument_id)
        if known_at_moment:
            # M04 (QB-112): only signals that EXISTED at the moment (a later
            # backfill over old information is excluded).
            sql += " AND created_at IS NOT NULL AND created_at <= ?"
            params.append(moment.isoformat())
        sql += " ORDER BY source_information_cutoff DESC"
        found = [self.get(row[0]) for row in self.conn.execute(sql, params)]
        out = []
        for signal in found:
            if signal is None:
                continue
            # M04 (QB-112): the STATUS at the moment, from the lifecycle log;
            # a signal saved before M04 has no log and keeps its stored status.
            status = self.status_as_of(signal.signal_id, moment)
            if status is not None:
                signal.status = SignalStatus(status)
                if signal.status != SignalStatus.SUPERSEDED:
                    signal.superseded_by = None
            out.append(signal)
        return out
