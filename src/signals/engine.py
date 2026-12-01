"""
src/signals/engine.py
--------------------------
Orchestration for Phase 10: strategies produce candidates, the
validator turns them into signals, and this engine handles identity,
deduplication, superseding and persistence.

WHY AN ENGINE RATHER THAN CALLING THE PIECES DIRECTLY
---------------------------------------------------------
The strategy does not know about the database. The validator does not
know about previously stored signals. Neither should: a strategy that
could query history could accidentally condition on it, and a
validator that could read past signals would make validation depend on
call order.

The engine is the only place that sees both, which keeps the
duplicate/supersede decision in exactly one auditable location.

DEDUPLICATION AND SUPERSEDING ARE DIFFERENT THINGS (spec §22, §15)
----------------------------------------------------------------------
DUPLICATE: the same strategy, same instrument, same information state.
Nothing new was learned, so nothing new is stored. The existing signal
is returned unchanged. This is what makes the generator safe to call
repeatedly — an endpoint hit a hundred times produces one signal.

SUPERSEDED: the same strategy and instrument, but a NEWER information
state. Something genuinely new was learned. A new signal is stored and
the previous one is marked superseded, pointing forward. The old row's
claim is never altered — only its lifecycle pointer.

Confusing the two would either flood the table with identical rows or
silently erase the history of what was believed and when.

SUPPRESSED SIGNALS ARE STORED TOO (spec §23)
------------------------------------------------
A suppressed signal is a record of the system declining to act, and
that is data. Storing only successes would make the engine's own
selectivity invisible.

NOTHING HERE DECIDES ANYTHING TRADEABLE
-------------------------------------------
The engine emits signals. It does not size, allocate, route or
execute. Phase 11 consumes what this produces.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

from src.data_access.signal_repository import SignalRepository, compute_identity_hash
from src.domain.signal_models import (  # M04 (QB-105)
    SIGNAL_IDENTITY_V2, Signal, SignalCandidate, SignalStatus, identity_hash_for, legacy_identity_hash,
)
from src.signals.strategy import GenerationContext, SignalStrategy
from src.signals.validator import SignalValidator

logger = logging.getLogger("marketlens.signals.engine")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)


@dataclass
class GenerationReport:
    """
    What one generation run did. Every candidate is accounted for —
    the counts must add up, which is how a silent drop would be caught.
    """
    candidates_generated: int = 0
    signals_created: int = 0
    signals_suppressed: int = 0
    duplicates_skipped: int = 0
    signals_superseded: int = 0
    #: Signals stored already SUPERSEDED because a newer ACTIVE signal for
    #: the same strategy and instrument existed when they arrived (they are
    #: included in `signals_created`: the claim is recorded, never active).
    stale_on_arrival: int = 0
    #: Candidates whose signal id was already taken by a DIFFERENT recorded
    #: claim. Not written (included in `duplicates_skipped`).
    history_conflicts: int = 0
    #: M04 (QB-105, signal-identity-v2): signals of a DIFFERENT configuration
    #: (strategy or validation version) for a cutoff that already has an ACTIVE
    #: signal from the same strategy and instrument. Recorded -- the claim is no
    #: longer lost -- but never active, pointing at the live view (included in
    #: `signals_created`), so a configuration change never puts two live views
    #: of one instrument side by side.
    configuration_variants: int = 0
    strategies_run: int = 0
    suppression_reasons: Dict[str, int] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)

    @property
    def accounted_for(self) -> int:
        """Created + suppressed + duplicates should equal candidates."""
        return self.signals_created + self.signals_suppressed + self.duplicates_skipped

    @property
    def is_balanced(self) -> bool:
        return self.accounted_for == self.candidates_generated


class SignalEngine:
    """Runs strategies over contexts and persists the resulting signals."""

    def __init__(self, repository: SignalRepository,
                 validator: Optional[SignalValidator] = None,
                 persist_suppressed: bool = True):
        self.repository = repository
        self.validator = validator or SignalValidator()
        #: Suppressed signals are stored by default. Turning this off
        #: is supported for dry-run inspection, never as a way to hide
        #: them in production.
        self.persist_suppressed = persist_suppressed

    def _identity_for(self, signal: Signal) -> str:
        # M04 (QB-105): the identity under the signal's own identity version.
        return identity_hash_for(signal)

    def _find_superseded(self, signal: Signal) -> Optional[Signal]:
        """
        The most recent ACTIVE signal from the same strategy for the
        same instrument, built from OLDER information.

        Older information only: a signal built from newer information
        must never be superseded by one built from older, which could
        otherwise happen when backfilling out of chronological order.
        """
        cutoff = signal.provenance.source_information_cutoff
        if cutoff is None:
            return None
        rows = self.repository.conn.execute("""
            SELECT signal_id FROM signals
            WHERE instrument_id = ? AND strategy_id = ? AND status = ?
              AND source_information_cutoff IS NOT NULL
              AND source_information_cutoff < ?
            ORDER BY source_information_cutoff DESC LIMIT 1
        """, (signal.instrument_id, signal.provenance.strategy_id,
              SignalStatus.ACTIVE.value, cutoff.isoformat())).fetchall()
        return self.repository.get(rows[0][0]) if rows else None

    def _find_newer_active(self, signal: Signal) -> Optional[str]:
        """
        The id of an ACTIVE signal from the same strategy for the same
        instrument built from NEWER information, if one exists.

        `_find_superseded` only looks backwards, so a signal arriving out
        of chronological order -- contexts are not processed oldest first --
        used to be stored ACTIVE next to the newer one: two live views of
        one instrument, possibly in opposite directions, until one expired.
        A signal that is already out of date when it arrives is recorded
        (its claim is history) but is never active.
        """
        cutoff = signal.provenance.source_information_cutoff
        if cutoff is None:
            return None
        row = self.repository.conn.execute("""
            SELECT signal_id FROM signals
            WHERE instrument_id = ? AND strategy_id = ? AND status = ?
              AND source_information_cutoff IS NOT NULL
              AND source_information_cutoff > ?
            ORDER BY source_information_cutoff ASC LIMIT 1
        """, (signal.instrument_id, signal.provenance.strategy_id,
              SignalStatus.ACTIVE.value, cutoff.isoformat())).fetchone()
        return row[0] if row else None

    def _find_same_cutoff_active(self, signal: Signal) -> Optional[str]:
        """
        M04 (QB-105): the id of an ACTIVE signal from the same strategy for the
        same instrument and the SAME information cutoff under another identity
        (another configuration). Under signal-identity-v1 such a claim was
        refused or dropped as a duplicate; under v2 it is a distinct claim.
        """
        cutoff = signal.provenance.source_information_cutoff
        if cutoff is None:
            return None
        row = self.repository.conn.execute("""
            SELECT signal_id FROM signals
            WHERE instrument_id = ? AND strategy_id = ? AND status = ?
              AND source_information_cutoff = ? AND signal_id != ?
            ORDER BY created_at, signal_id LIMIT 1
        """, (signal.instrument_id, signal.provenance.strategy_id, SignalStatus.ACTIVE.value,
              cutoff.isoformat(), signal.signal_id)).fetchone()
        return row[0] if row else None

    def process_candidate(self, candidate: SignalCandidate,
                          report: GenerationReport,
                          now: Optional[datetime] = None,
                          apply: bool = True) -> Optional[Signal]:
        """
        Validate one candidate and store the result, unless it is a
        duplicate of an already-recorded claim.

        Returns the resulting signal, or the existing one when this was
        a duplicate.
        """
        signal = self.validator.validate(candidate, now=now)
        identity = self._identity_for(signal)

        existing = self.repository.find_by_identity(identity)
        if existing is None and signal.provenance.identity_version == SIGNAL_IDENTITY_V2:
            # The same claim recorded before M04 under signal-identity-v1 is a
            # duplicate, not a new signal (no population change across versions).
            existing = self.repository.find_by_identity(legacy_identity_hash(signal))
        if existing is not None:
            report.duplicates_skipped += 1
            return existing

        if apply and self.repository.history_conflict(signal) is not None:
            # The id is taken by a DIFFERENT recorded claim. Writing would
            # erase that signal; it is kept and this one is not stored.
            report.duplicates_skipped += 1
            report.history_conflicts += 1
            report.notes.append(
                f"signal id {signal.signal_id} already records a different claim for "
                f"{signal.instrument_id}; the stored signal was kept, the new one not written")
            return self.repository.get(signal.signal_id)

        is_suppressed = signal.status == SignalStatus.SUPPRESSED
        if is_suppressed:
            report.signals_suppressed += 1
            for reason in signal.suppression_reasons:
                report.suppression_reasons[reason.value] = (
                    report.suppression_reasons.get(reason.value, 0) + 1)
        else:
            report.signals_created += 1

        if not apply:
            return signal
        if is_suppressed and not self.persist_suppressed:
            return signal

        # Supersede only when this signal is itself actionable: a
        # suppressed signal represents the system declining to speak,
        # which must not silence a previous, valid view.
        superseded = None if is_suppressed else self._find_superseded(signal)
        newer_active = None if is_suppressed else self._find_newer_active(signal)
        same_cutoff = None
        if not is_suppressed and newer_active is None:
            same_cutoff = self._find_same_cutoff_active(signal)
            if same_cutoff is not None:
                superseded = None                  # the live view stays the live view

        # ONE TRANSACTION. The save and the supersession used to be two
        # commits; a failure between them left two ACTIVE signals for one
        # strategy and instrument, with nothing to say which was current.
        conn = self.repository.conn
        # M04 review (F9): a signal that is never live is SAVED with its final
        # status, so its lifecycle log, its provenance and signals_as_of never
        # show it active, not even for an instant (it used to be saved ACTIVE
        # and superseded a moment later, at wall-clock time).
        never_live = newer_active if newer_active is not None else same_cutoff
        if never_live is not None:
            signal.status = SignalStatus.SUPERSEDED
            signal.superseded_by = never_live
        try:
            self.repository.save(signal, commit=False)
            if never_live is not None:
                pass        # out of date on arrival (or another configuration's view): never active
            elif superseded is not None:
                self.repository.supersede(superseded.signal_id, signal.signal_id, commit=False)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        if newer_active is not None:
            report.stale_on_arrival += 1
            return self.repository.get(signal.signal_id) or signal
        if same_cutoff is not None:
            report.configuration_variants += 1
            report.notes.append(
                f"signal {signal.signal_id} ({signal.provenance.configuration_version}/"
                f"{signal.provenance.validation_config_version}) recorded beside the live signal "
                f"{same_cutoff} for the same cutoff; not active")
            return self.repository.get(signal.signal_id) or signal
        if superseded is not None:
            report.signals_superseded += 1

        return signal

    def run(self, strategies: Sequence[SignalStrategy],
            contexts: Sequence[GenerationContext],
            now: Optional[datetime] = None,
            apply: bool = True) -> GenerationReport:
        """
        Run every strategy over every context.

        A strategy that raises is logged and skipped for that context
        rather than aborting the batch — one broken strategy must not
        prevent the others from producing signals (spec §40). The
        failure is recorded in the report, not swallowed.
        """
        report = GenerationReport(strategies_run=len(strategies))

        for strategy in strategies:
            if not strategy.definition.is_active:
                report.notes.append(
                    f"strategy {strategy.definition.qualified_id} is inactive — skipped")
                continue

            for context in contexts:
                try:
                    candidates = strategy.generate(context)
                except Exception as exc:  # noqa: BLE001 — isolate one failure
                    logger.error("Strategy %s failed on %s: %s",
                                 strategy.definition.qualified_id,
                                 context.instrument_id, exc)
                    report.notes.append(
                        f"{strategy.definition.qualified_id} failed on "
                        f"{context.instrument_id}: {exc}")
                    continue

                for candidate in candidates:
                    report.candidates_generated += 1
                    self.process_candidate(candidate, report, now=now, apply=apply)

        if not report.is_balanced:
            report.notes.append(
                f"ACCOUNTING MISMATCH: {report.candidates_generated} candidates but "
                f"{report.accounted_for} accounted for — a candidate was lost")

        return report

    def expire_stale(self, moment: Optional[datetime] = None) -> int:
        """Move ACTIVE signals past their validity into EXPIRED."""
        return self.repository.expire_before(moment or datetime.now(timezone.utc))
