"""
src/execution/loss_limit.py
-----------------------------------
The automatic, durable, fail-closed loss limit of the PAPER trading path
(Mission M02, G11; owner-requested; implemented locally, paper only, not
deployed).

THE RULE
------------
Loss = start-of-period equity - current equity (realised plus unrealised,
as one number). When the loss reaches

    DAILY_LOSS_LIMIT  (2% of start-of-day equity, UTC day), or
    WEEKLY_LOSS_LIMIT (5% of start-of-week equity, UTC week from Monday 00:00),

the limit TRIPS: a `loss_limit_events` row is appended (reason
`loss_limit_daily` / `loss_limit_weekly`, the measured loss, the limit,
the baseline, the time) and the durable kill switch in `TradingModeStore`
is activated with the same reason. From then on every order on every
path is refused by the durable gate (`safety_factory.py`): the CLIs and
the loop alike, re-checked immediately before each submission.

A trip is NEVER cleared automatically. Only `release(...)`, reached from
the explicit operator command `--release-loss-limit --reason "..."`,
appends a release row and releases the kill switch it set. If the loss is
still beyond the limit, the next check trips again.

FAIL CLOSED
---------------
When the loss cannot be measured reliably -- no current equity, no
start-of-day or start-of-week baseline, or an order still UNKNOWN in the
persisted book (unresolved reconciliation) -- the state is UNMEASURABLE
and every order that would INCREASE exposure is refused
(`exposure_guard`).

REDUCTIONS (the rule chosen)
--------------------------------
* Tripped: no new order at all, reductions included. This is the existing
  kill-switch rule (Phase 14/25: the switch stops new orders; working
  orders are not cancelled and positions are not closed); exits after a
  trip need a person.
* Unmeasurable but not tripped: reductions and exits pass this gate and
  remain subject to every other existing gate.

MEASUREMENT
---------------
The baseline is a persisted snapshot (`loss_limit_snapshots`), recorded
on an --apply path at the first check of each UTC day / week (so a loss
taken before the first check of a day is not counted -- a documented
limit of this design). The current
equity is supplied by the caller: the broker-reported account equity
(net of the fees the broker has charged, in the account currency), which
is consistent with the like-for-like rule of QB-150. Reconstructing
equity from the persisted fill history is NOT implemented (gap recorded
in CLOSURE_MATRIX.md). In-process state alone never decides: the trip
lives in the database.

CONFIGURATION
-----------------
`DAILY_LOSS_LIMIT` and `WEEKLY_LOSS_LIMIT` are the owner's provisional
defaults (M02 Section 6). Change them here, under review; they are not
read from the environment.
"""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Optional

from src.data_access.execution_safety_schema import (
    initialize_execution_safety_schema, table_exists,
)

#: Owner default (provisional): 2% of start-of-day paper equity.
DAILY_LOSS_LIMIT = 0.02
#: Owner default (provisional): 5% of start-of-week paper equity.
WEEKLY_LOSS_LIMIT = 0.05

REASON_DAILY = "loss_limit_daily"
REASON_WEEKLY = "loss_limit_weekly"
ACTOR = "loss-limit"

OK = "OK"
TRIPPED = "TRIPPED"
UNMEASURABLE = "UNMEASURABLE"


def day_start(now: datetime) -> datetime:
    now = now.astimezone(timezone.utc)
    return datetime(now.year, now.month, now.day, tzinfo=timezone.utc)


def week_start(now: datetime) -> datetime:
    start = day_start(now)
    return start - timedelta(days=start.weekday())


@dataclass
class LossLimitVerdict:
    state: str
    reason: str = ""
    values: Dict[str, Any] = field(default_factory=dict)

    @property
    def blocks_everything(self) -> bool:
        return self.state == TRIPPED

    @property
    def blocks_increases(self) -> bool:
        return self.state in (TRIPPED, UNMEASURABLE)


class LossLimit:
    """The loss limit of one paper account, persisted in the M02 tables."""

    def __init__(self, conn: sqlite3.Connection, account_id: str, *,
                 daily_limit: float = DAILY_LOSS_LIMIT,
                 weekly_limit: float = WEEKLY_LOSS_LIMIT):
        self.conn = conn
        self.account_id = account_id
        self.daily_limit = daily_limit
        self.weekly_limit = weekly_limit

    # ---------------- reading (any connection) ----------------

    def active_trip(self) -> Optional[Dict[str, Any]]:
        """The latest event if it is a trip; None when never tripped or released since."""
        if not table_exists(self.conn, "loss_limit_events"):
            return None
        row = self.conn.execute(
            "SELECT event, reason, measured_loss, limit_value, baseline, occurred_at "
            "FROM loss_limit_events WHERE account_id = ? "
            "ORDER BY occurred_at DESC, rowid DESC LIMIT 1", (self.account_id,)).fetchone()
        if row is None or row[0] != "trip":
            return None
        return {"reason": row[1], "measured_loss": row[2], "limit": row[3],
                "baseline": row[4], "occurred_at": row[5]}

    def baseline(self, period: str, start: datetime) -> Optional[float]:
        if not table_exists(self.conn, "loss_limit_snapshots"):
            return None
        row = self.conn.execute(
            "SELECT equity FROM loss_limit_snapshots WHERE account_id=? AND period=? "
            "AND period_start=?", (self.account_id, period, start.isoformat())).fetchone()
        return float(row[0]) if row else None

    def unresolved_orders(self) -> int:
        try:
            return self.conn.execute(
                "SELECT COUNT(*) FROM execution_orders WHERE account_id=? AND state='unknown'",
                (self.account_id,)).fetchone()[0]
        except sqlite3.OperationalError:
            return 0

    # ---------------- writing (--apply paths only) ----------------

    def record_baselines(self, now: datetime, equity: Optional[float], currency: str,
                         source: str) -> None:
        """Record the start-of-day / start-of-week equity if absent. Never overwrites."""
        if equity is None or equity <= 0:
            return
        initialize_execution_safety_schema(self.conn)
        for period, start in (("day", day_start(now)), ("week", week_start(now))):
            self.conn.execute(
                "INSERT OR IGNORE INTO loss_limit_snapshots "
                "(snapshot_id, account_id, period, period_start, equity, currency, source, "
                "recorded_at) VALUES (?,?,?,?,?,?,?,?)",
                (uuid.uuid4().hex, self.account_id, period, start.isoformat(), float(equity),
                 currency, source, now.isoformat()))
        self.conn.commit()

    def _event(self, event: str, reason: str, at: datetime, actor: str,
               measured: Optional[float] = None, limit: Optional[float] = None,
               baseline: Optional[float] = None) -> None:
        initialize_execution_safety_schema(self.conn)
        self.conn.execute(
            "INSERT INTO loss_limit_events (event_id, account_id, event, reason, measured_loss, "
            "limit_value, baseline, actor, occurred_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (uuid.uuid4().hex, self.account_id, event, reason, measured, limit, baseline,
             actor, at.isoformat()))
        self.conn.commit()

    def trip(self, reason: str, at: datetime, measured: float, limit: float,
             baseline: float) -> None:
        """Append the trip and activate the durable kill switch with the same reason."""
        from src.trading.mode import TradingModeStore
        self._event("trip", reason, at, ACTOR, measured, limit, baseline)
        TradingModeStore(self.conn).activate_kill_switch(
            actor=ACTOR, at=at,
            reason=(f"{reason}: loss {measured:.4%} of {baseline:,.2f} reached the "
                    f"limit {limit:.2%}"))

    def release(self, *, actor: str, reason: str, at: datetime) -> bool:
        """The explicit operator release. Returns False when nothing was tripped."""
        if not actor or not reason or not reason.strip():
            raise ValueError("releasing the loss limit requires an actor and a reason")
        trip = self.active_trip()
        if trip is None:
            return False
        from src.trading.mode import TradingModeStore
        self._event("release", reason.strip(), at, actor)
        store = TradingModeStore(self.conn)
        active, kill_reason = store.kill_switch()
        if active and str(kill_reason).startswith(("loss_limit_daily", "loss_limit_weekly")):
            store.release_kill_switch(actor=actor, at=at,
                                      reason=f"loss limit released: {reason.strip()}")
        return True

    # ---------------- the check ----------------

    def evaluate(self, now: datetime, equity: Optional[float], *, apply: bool) -> LossLimitVerdict:
        """
        Measure, and with `apply` trip durably. Without `apply` (a dry run)
        it reports what it would do and writes nothing.
        """
        trip = self.active_trip()
        if trip is not None:
            return LossLimitVerdict(TRIPPED, f"{trip['reason']} tripped at {trip['occurred_at']}; "
                                             f"release needs the explicit operator command", trip)
        unresolved = self.unresolved_orders()
        if apply and equity is not None and equity > 0 and not unresolved:
            # The first --apply check of each UTC day / week records its
            # baseline (never overwritten). A dry run records nothing.
            self.record_baselines(now, equity, "", source="first_check_broker_equity")
        day_base = self.baseline("day", day_start(now))
        week_base = self.baseline("week", week_start(now))
        values = {"equity": equity, "day_baseline": day_base, "week_baseline": week_base,
                  "unresolved_orders": unresolved}
        if equity is None or equity <= 0:
            return LossLimitVerdict(UNMEASURABLE, "current equity is not available", values)
        # M02 (review finding 7): a breach that CAN be measured trips even while an
        # order is still UNKNOWN; unresolved orders only stop an "OK".
        for reason, base, limit in ((REASON_DAILY, day_base, self.daily_limit),
                                    (REASON_WEEKLY, week_base, self.weekly_limit)):
            if base is None:
                continue
            loss = (base - equity) / base
            values[reason] = loss
            if loss >= limit - 1e-12:
                if apply:
                    self.trip(reason, now, loss, limit, base)
                return LossLimitVerdict(TRIPPED, f"{reason}: loss {loss:.4%} reached the limit "
                                                 f"{limit:.2%}" + ("" if apply else " (dry run: not "
                                                                    "recorded)"), values)
        if unresolved:
            return LossLimitVerdict(UNMEASURABLE, f"{unresolved} order(s) are UNKNOWN; "
                                                  f"reconciliation is unresolved", values)
        if day_base is None or week_base is None:
            return LossLimitVerdict(UNMEASURABLE, "no start-of-day or start-of-week baseline "
                                                  "has been recorded", values)
        return LossLimitVerdict(OK, "", values)


def durable_gate(loss_limit: LossLimit) -> Callable[[datetime], Optional[str]]:
    """For `build_execution_safety(extra_gate=...)`: a recorded trip blocks every order."""
    def gate(at: datetime) -> Optional[str]:
        trip = loss_limit.active_trip()
        if trip is None:
            return None
        return f"{trip['reason']} tripped at {trip['occurred_at']} (release: --release-loss-limit)"
    return gate


def exposure_guard(loss_limit: LossLimit, equity_source: Callable[[datetime], Optional[float]],
                   position_source: Callable[[str], float], *, apply: bool):
    """
    For `ExecutionOrchestrator.pre_submit_guards`: measure right before the
    venue; trip (with apply) or refuse an exposure-increasing order when
    the loss cannot be measured.
    """
    def guard(order: Any, now: datetime) -> Optional[str]:
        try:
            equity = equity_source(now)
        except Exception:                                  # noqa: BLE001
            equity = None
        verdict = loss_limit.evaluate(now, equity, apply=apply)
        if verdict.state == TRIPPED:
            return verdict.reason
        if verdict.state == UNMEASURABLE:
            try:
                held = float(position_source(order.instrument_id) or 0.0)
            except Exception:                              # noqa: BLE001
                return (f"loss limit unmeasurable ({verdict.reason}) and the position "
                        f"cannot be read; refused")
            sign = 1 if getattr(order.side, "value", order.side) == "buy" else -1
            after = held + sign * float(order.quantity)
            flipped = held != 0 and after * held < 0
            if abs(after) > abs(held) + 1e-12 or flipped:   # a new, larger or flipped position
                return (f"loss limit unmeasurable ({verdict.reason}); an order that "
                        f"increases exposure is refused")
        return None
    return guard


def release_all(conn: sqlite3.Connection, *, actor: str, reason: str, at: datetime) -> list:
    """
    The operator command `--release-loss-limit --reason "..."`: release every
    account whose latest loss-limit event is a trip. Returns the released
    account ids (callers print them masked). Appends; never deletes.
    """
    if not reason or not reason.strip():
        raise ValueError("--release-loss-limit needs --reason")
    if not table_exists(conn, "loss_limit_events"):
        return []
    accounts = [r[0] for r in conn.execute(
        "SELECT DISTINCT account_id FROM loss_limit_events")]
    released = []
    for account in accounts:
        if LossLimit(conn, account).release(actor=actor, reason=reason, at=at):
            released.append(account)
    return released
