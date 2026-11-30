"""
src/execution/safety_factory.py
---------------------------------------
The one way an order-capable path builds its `ExecutionSafety`
(Mission M02, G3; backlog QB-155, QB-140, G11).

WHY
-------
`TradingModeStore` holds the durable trading mode and the durable kill
switch, but only the trading loop ever read it. `scripts/run_ibkr.py`,
`scripts/run_execution.py` and `scripts/run_operations.py` each built a
fresh `ExecutionSafety(actor=...)`, whose emergency stop is an
in-memory False, so a pulled kill switch or a mode of OFF did not stop
a CLI submission.

WHAT THIS BUILDS
--------------------
`DurableExecutionSafety` is an `ExecutionSafety` that re-reads the
durable state on EVERY `check()`. The validator calls `check()` for
every order immediately before the venue is contacted, so the kill
switch is re-read right before each submission, on every path: the
CLIs and the loop alike (QB-140).

`check()` refuses with EMERGENCY_STOP when:
  * the trading mode does not resolve to PAPER (absent, OFF, "live",
    unreadable, or the environment forcing it off);
  * the durable kill switch is active;
  * the automatic loss limit (G11) has tripped, or the loss cannot be
    measured and the order would increase exposure (checked by the
    callers that know the order's direction; see `loss_limit.py`);
  * the store cannot be read at all (fail closed).

Nothing here GRANTS: the in-memory switches of the parent class still
apply on top, and real money is still refused unconditionally by it.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Callable, Optional

from src.domain.broker_models import ExecutionRejectCode
from src.domain.trading_loop_models import TradingMode
from src.execution.safety import ExecutionSafety, SafetySwitches, SafetyVerdict


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DurableExecutionSafety(ExecutionSafety):
    """An `ExecutionSafety` whose every check consults the durable state first."""

    def __init__(self, conn: sqlite3.Connection, switches: Optional[SafetySwitches] = None,
                 actor: str = "system", clock: Callable[[], datetime] = _utc_now,
                 extra_gate: Optional[Callable[[datetime], Optional[str]]] = None):
        super().__init__(switches=switches, actor=actor)
        self.conn = conn
        self.clock = clock
        #: An optional further durable gate (the G11 loss limit); returns a
        #: blocking reason or None.
        self.extra_gate = extra_gate
        self.last_durable_reason: Optional[str] = None

    def durable_block_reason(self, at: Optional[datetime] = None) -> Optional[str]:
        """The reason the durable state blocks new orders now, or None."""
        from src.trading.mode import TradingModeStore
        at = at or self.clock()
        try:
            store = TradingModeStore(self.conn)
            resolution = store.resolve(at)
            active, kill_reason = store.kill_switch()
        except Exception as error:  # noqa: BLE001 -- unreadable means refuse
            return f"the trading mode store could not be read ({type(error).__name__}); failing closed"
        if active:
            return "durable kill switch is active" + (f": {kill_reason}" if kill_reason else "")
        if resolution.mode is not TradingMode.PAPER:
            return f"trading mode resolves to {resolution.mode.value}: {resolution.reason}"
        if self.extra_gate is not None:
            try:
                reason = self.extra_gate(at)
            except Exception as error:  # noqa: BLE001 -- a broken gate refuses
                return f"durable gate could not be evaluated ({type(error).__name__}); failing closed"
            if reason:
                return reason
        return None

    @property
    def kill_switch_active(self) -> bool:
        return super().kill_switch_active or self.durable_block_reason() is not None

    def check(self, environment, broker_id=None, account_id=None, strategy_id=None,
              portfolio_id=None) -> SafetyVerdict:
        if environment.is_real_money:
            # The parent's first and unconditional refusal stays first.
            return super().check(environment, broker_id=broker_id, account_id=account_id,
                                 strategy_id=strategy_id, portfolio_id=portfolio_id)
        reason = self.durable_block_reason()
        self.last_durable_reason = reason
        if reason is not None:
            return SafetyVerdict(False, ExecutionRejectCode.EMERGENCY_STOP, reason)
        return super().check(environment, broker_id=broker_id, account_id=account_id,
                             strategy_id=strategy_id, portfolio_id=portfolio_id)


def build_execution_safety(conn: sqlite3.Connection, actor: str, *,
                           switches: Optional[SafetySwitches] = None,
                           clock: Callable[[], datetime] = _utc_now,
                           extra_gate: Optional[Callable[[datetime], Optional[str]]] = None
                           ) -> DurableExecutionSafety:
    """
    The `ExecutionSafety` for every order-capable path.

    Reads the store once here so a refusal is visible at start-up, and
    again on every check. Never raises on an unreadable store: it returns
    a safety that refuses every order.
    """
    safety = DurableExecutionSafety(conn, switches=switches, actor=actor, clock=clock,
                                    extra_gate=extra_gate)
    safety.last_durable_reason = safety.durable_block_reason()
    return safety
