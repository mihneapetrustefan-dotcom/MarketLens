"""
src/execution/approval_binding.py
-----------------------------------------
Binds one order request to the risk approval that authorises it
(Mission M02, G4; backlog QB-156, QB-138, QB-137, QB-172).

WHY
-------
Before M02 the CLI boundary checked only that the named decision was
APPROVED and mentioned the instrument. A decision that approved "buy 5 X"
months ago authorised "sell 1000 X", any number of times, for any
account. `bind_approval` is the single rule used by both execution CLIs
(`scripts/run_ibkr.py`, `scripts/run_execution.py`) and by
`src/execution/intake.py::from_decision` (the trading loop).

THE RULE (every check must pass; any failure refuses)
---------------------------------------------------------
1. the decision exists and is APPROVED;
2. the request names this decision (`request.decision_id`), or none;
3. the decision approved a change for the request's instrument;
4. the request's side is the direction of that change;
5. quantity <= |approved target - current| (unknown quantities refuse);
6. the request's portfolio is the decision's portfolio;
7. the account: the one the decision recorded, if it recorded one,
   otherwise the account verified for this session (`session_account_id`);
   with neither, refuse;
8. the strategy, when the decision recorded one;
9. decision age <= `max_decision_age` (and not from the future);
10. a limit price lies within `limit_price_band` of a VERIFIED,
    non-delayed reference price; without one, a limit order refuses;
11. the (decision, instrument) pair has not been consumed before.

Decisions do not record an account or a strategy today
(`risk_decisions` has neither column), so 7 and 8 bind against the
session and the portfolio. That gap is an open owner question
(OWNER_DECISIONS_TOUCHED.md).

CONFIGURATION (owner defaults, M02 Section 6)
-------------------------------------------------
`DEFAULT_APPROVAL_POLICY` holds the named values. Change them here, in
code, under review; there is deliberately no environment variable that
could loosen them.
"""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

from src.data_access.execution_safety_schema import (
    initialize_execution_safety_schema, table_exists,
)

#: QB-156 owner default: a decision older than this authorises nothing.
MAX_DECISION_AGE = timedelta(minutes=15)
#: QB-156 owner default: a limit price within 2% of the verified reference.
LIMIT_PRICE_BAND = 0.02
#: QB-172: intents expire with the decision that produced them.
INTENT_VALIDITY = MAX_DECISION_AGE
#: A decision stamped this far in the future is a clock problem, not approval.
FUTURE_SKEW = timedelta(minutes=2)
_EPSILON = 1e-9


@dataclass(frozen=True)
class ApprovalPolicy:
    max_decision_age: timedelta = MAX_DECISION_AGE
    limit_price_band: float = LIMIT_PRICE_BAND
    single_use: bool = True


DEFAULT_APPROVAL_POLICY = ApprovalPolicy()


class ApprovalBindingRefused(Exception):
    """The request is not covered by the approval it names."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class BoundApproval:
    decision_id: str
    instrument_id: str
    side: str                 # "buy" | "sell"
    max_quantity: float
    portfolio_id: str
    account_id: str


def _value(obj: Any, name: str) -> Any:
    value = getattr(obj, name, None)
    return getattr(value, "value", value)


def approved_change_for(decision: Any, instrument_id: str):
    for change in getattr(decision, "approved_changes", None) or []:
        if change.instrument_id == instrument_id:
            return change
    return None


def approved_delta(change: Any):
    """
    `(side, max_quantity)` of one approved change, or refuse.

    The quantity bound is |target - current|. An unknown current
    quantity counts as zero only when the current weight is zero or
    unknown too (a flat position); otherwise the bound is unknown.
    """
    target_q = change.target_quantity
    current_q = change.current_quantity
    if current_q is None and not (change.current_weight or 0.0):
        current_q = 0.0
    if target_q is None or current_q is None:
        raise ApprovalBindingRefused(
            "approved_quantity_unknown",
            f"the approved change for {change.instrument_id} has no target or current "
            f"quantity, so the order size cannot be bounded")
    delta = float(target_q) - float(current_q)
    if not math.isfinite(delta) or abs(delta) <= _EPSILON:
        weight = change.weight_delta
        if weight is None or weight == 0:
            raise ApprovalBindingRefused(
                "no_actionable_delta",
                f"the approved change for {change.instrument_id} moves nothing")
        raise ApprovalBindingRefused(
            "approved_quantity_unknown",
            f"the approved change for {change.instrument_id} has a weight change but "
            f"no quantity change")
    side = "buy" if delta > 0 else "sell"
    weight = change.weight_delta
    if weight is not None and weight != 0 and (weight > 0) != (delta > 0):
        raise ApprovalBindingRefused(
            "approved_direction_ambiguous",
            f"the approved change for {change.instrument_id} moves weight and quantity "
            f"in opposite directions")
    return side, abs(delta)


def bind_approval(decision: Any, request: Any, now: datetime, *,
                  policy: ApprovalPolicy = DEFAULT_APPROVAL_POLICY,
                  session_account_id: Optional[str] = None,
                  reference_price: Optional[float] = None,
                  reference_verified: bool = False,
                  consumption: Optional["ApprovalConsumptionStore"] = None,
                  quantity_bound_by_caller: bool = False) -> BoundApproval:
    """
    Every check of the module docstring; returns the binding or raises.

    `quantity_bound_by_caller=True` is for the trading loop only: its
    order size is the outstanding delta it computed from actual holdings
    and working orders. When the approval records no current quantity for
    a held line (sizing never does), the side is then the direction of the
    weight change and the size bound is that delta. Every other check is
    unchanged. The CLIs never pass it, so for them an unknown bound refuses.
    """
    if decision is None:
        raise ApprovalBindingRefused("no_decision", "no risk decision was supplied")
    if not getattr(decision, "is_approved", False):
        raise ApprovalBindingRefused(
            "risk_not_approved",
            f"risk decision {decision.decision_id} is {_value(decision, 'state')}")
    named = getattr(request, "decision_id", None)
    if named and named != decision.decision_id:
        raise ApprovalBindingRefused(
            "decision_mismatch",
            f"the request names decision {named}, not {decision.decision_id}")

    change = approved_change_for(decision, request.instrument_id)
    if change is None:
        raise ApprovalBindingRefused(
            "instrument_not_approved",
            f"risk decision {decision.decision_id} approved no change for "
            f"{request.instrument_id}")
    try:
        side, max_quantity = approved_delta(change)
    except ApprovalBindingRefused as refusal:
        weight = change.weight_delta
        if not (quantity_bound_by_caller and refusal.code == "approved_quantity_unknown"
                and weight is not None and weight != 0):
            raise
        side, max_quantity = ("buy" if weight > 0 else "sell"), math.inf

    requested_side = str(_value(request, "side")).lower()
    if requested_side != side:
        raise ApprovalBindingRefused(
            "side_mismatch",
            f"the approval is a {side} of {request.instrument_id}; the request is a "
            f"{requested_side}")
    quantity = float(request.quantity)
    if not math.isfinite(quantity) or quantity <= 0:
        raise ApprovalBindingRefused("invalid_quantity", f"quantity {request.quantity}")
    if quantity > max_quantity + _EPSILON:
        raise ApprovalBindingRefused(
            "quantity_above_approval",
            f"{quantity:g} exceeds the approved change of {max_quantity:g}")

    if (getattr(request, "portfolio_id", None) or "") != decision.portfolio_id:
        raise ApprovalBindingRefused(
            "portfolio_mismatch",
            f"the decision is for portfolio {decision.portfolio_id}, the request for "
            f"{getattr(request, 'portfolio_id', None)}")

    inputs = getattr(getattr(decision, "provenance", None), "inputs", None) or {}
    bound_account = inputs.get("account_id") or session_account_id
    if not bound_account:
        raise ApprovalBindingRefused(
            "account_unbound",
            "neither the decision nor a verified session names the account")
    if request.account_id != bound_account:
        raise ApprovalBindingRefused(
            "account_mismatch", "the request's account is not the approved account")
    bound_strategy = inputs.get("strategy_id")
    if bound_strategy and getattr(request, "strategy_id", None) != bound_strategy:
        raise ApprovalBindingRefused(
            "strategy_mismatch",
            f"the decision was for strategy {bound_strategy}")

    as_of = decision.as_of
    if now - as_of > policy.max_decision_age:
        raise ApprovalBindingRefused(
            "decision_stale",
            f"decision {decision.decision_id} is from {as_of.isoformat()}, older than "
            f"{policy.max_decision_age}")
    if as_of - now > FUTURE_SKEW:
        raise ApprovalBindingRefused(
            "decision_from_the_future", f"decision as_of {as_of.isoformat()} is after now")

    limit = getattr(request, "limit_price", None)
    if limit is not None:
        if not reference_verified or reference_price is None or reference_price <= 0:
            raise ApprovalBindingRefused(
                "no_verified_reference_price",
                "a limit price needs a verified, non-delayed reference price to be "
                "checked against the band")
        if abs(float(limit) - reference_price) / reference_price > policy.limit_price_band + _EPSILON:
            raise ApprovalBindingRefused(
                "limit_price_outside_band",
                f"limit {limit:g} is more than {policy.limit_price_band:.1%} from the "
                f"reference {reference_price:g}")

    if policy.single_use and consumption is not None and \
            consumption.is_consumed(decision.decision_id, request.instrument_id):
        raise ApprovalBindingRefused(
            "decision_already_consumed",
            f"decision {decision.decision_id} has already authorised an order for "
            f"{request.instrument_id}")

    return BoundApproval(decision_id=decision.decision_id,
                         instrument_id=request.instrument_id, side=side,
                         max_quantity=max_quantity, portfolio_id=decision.portfolio_id,
                         account_id=bound_account)


class ApprovalConsumptionStore:
    """
    `risk_decision_consumption`: one order per (decision, instrument).

    Reads work on any connection (an absent table means nothing was
    consumed). `consume` is a write: only an --apply path calls it, and it
    creates the table first. A second consume of the same pair raises.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def is_consumed(self, decision_id: str, instrument_id: str) -> bool:
        if not table_exists(self.conn, "risk_decision_consumption"):
            return False
        return self.conn.execute(
            "SELECT 1 FROM risk_decision_consumption WHERE decision_id=? AND instrument_id=?",
            (decision_id, instrument_id)).fetchone() is not None

    def consume(self, binding: BoundApproval, *, intent_id: str, actor: str,
                at: datetime) -> None:
        initialize_execution_safety_schema(self.conn)
        try:
            self.conn.execute(
                "INSERT INTO risk_decision_consumption "
                "(decision_id, instrument_id, intent_id, account_id, actor, consumed_at) "
                "VALUES (?,?,?,?,?,?)",
                (binding.decision_id, binding.instrument_id, intent_id, binding.account_id,
                 actor, at.isoformat()))
            self.conn.commit()
        except sqlite3.IntegrityError:
            self.conn.rollback()
            raise ApprovalBindingRefused(
                "decision_already_consumed",
                f"decision {binding.decision_id} has already authorised an order for "
                f"{binding.instrument_id}")
