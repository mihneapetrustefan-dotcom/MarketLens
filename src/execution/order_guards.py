"""
src/execution/order_guards.py
-------------------------------------
Last gates between an approved order and the venue (Mission M02, G3/G7;
backlog QB-140, QB-170, QB-168).

`ExecutionOrchestrator.pre_submit_guards` runs each guard immediately
before `gateway.submit_order`. A guard returns a refusal reason or None;
a refusal (or a guard that raises) REJECTS the order, which is then never
sent. Nothing here can permit an order another gate refused.

  durable_gate_guard     re-reads the durable mode / kill switch / loss
                         limit right before the venue (QB-140)
  venue_duplicate_guard  refuses when the venue already holds an
                         equivalent working order: same instrument, side
                         and quantity (QB-170)
  CliWriterLease         the CLIs take the same per-account lease the loop
                         runner holds, so a CLI cannot trade an account a
                         loop is operating, and vice versa (QB-170)
  mock_execution_history detects a database carrying mock execution rows
                         (QB-168): real stacks and publication refuse it
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any, Callable, Optional

Guard = Callable[[Any, datetime], Optional[str]]


def durable_gate_guard(safety: Any) -> Guard:
    def guard(order: Any, now: datetime) -> Optional[str]:
        reason_for = getattr(safety, "durable_block_reason", None)
        if reason_for is None:
            return "the execution safety is not the durable one; failing closed"
        return reason_for(now)
    return guard


def venue_duplicate_guard(gateway: Any, account_id: str) -> Guard:
    def guard(order: Any, now: datetime) -> Optional[str]:
        try:
            views = gateway.get_open_orders(account_id)
        except Exception as error:                       # noqa: BLE001
            return (f"the venue's open orders could not be read ({type(error).__name__}); "
                    f"an equivalent working order cannot be ruled out")
        for view in views or []:
            if (view.instrument_id == order.instrument_id
                    and getattr(view.side, "value", view.side) == getattr(order.side, "value", order.side)
                    and abs(float(view.quantity) - float(order.quantity)) <= 1e-9
                    and view.broker_order_id != (order.broker_order_id or "")):
                return (f"the venue already holds an equivalent working order "
                        f"{view.broker_order_id} ({order.instrument_id}, "
                        f"{getattr(order.side, 'value', order.side)} {order.quantity:g})")
        return None
    return guard


class CliWriterLease:
    """The single-writer lease, taken by a CLI for the duration of one submission."""

    def __init__(self, conn: sqlite3.Connection, broker_id: str, account_id: str,
                 worker: str, ttl_seconds: float = 120.0):
        from src.trading import leases
        self._leases = leases
        self.conn = conn
        self.scope = leases.lease_scope(broker_id, account_id)
        self.owner = leases.new_owner(worker)
        self.ttl_seconds = ttl_seconds
        self.lease = None

    def acquire(self, now: datetime) -> Optional[str]:
        """None when held; otherwise the refusal (another runner holds it)."""
        try:
            self.lease = self._leases.acquire(self.conn, self.scope, self.owner, now,
                                              ttl_seconds=self.ttl_seconds)
        except self._leases.LeaseRefused as refused:
            return str(refused)
        return None

    def release(self, now: datetime) -> None:
        if self.lease is not None:
            self._leases.release(self.conn, self.lease, now)
            self.lease = None


def mock_execution_history(conn: sqlite3.Connection) -> Optional[str]:
    """
    A description of the mock execution history in `conn`, or None.

    The mock transport registers its broker with an adapter ending in
    "/mock". A database whose broker record says so and that holds
    execution orders for that broker carries orders no venue ever saw.
    """
    def absent(error: sqlite3.OperationalError) -> bool:
        return "no such table" in str(error).lower()

    found = []
    try:
        rows = conn.execute(
            "SELECT b.broker_id, COUNT(o.order_id) FROM brokers b "
            "JOIN execution_orders o ON o.broker_id = b.broker_id "
            "WHERE b.adapter LIKE '%/mock' GROUP BY b.broker_id").fetchall()
        found += [f"broker {b} has {c} order(s) placed through the mock transport"
                  for b, c in rows if c]
    except sqlite3.OperationalError as error:
        if not absent(error):
            raise          # an unreadable book is not a clean one
    try:
        # The broker row can be rewritten by a later real run (save_broker is
        # INSERT OR REPLACE), so the orders themselves are checked too: the
        # mock transport issues order ids `ib-NNNNNN`, real IBKR ids are
        # numeric (UNVERIFIED against live IBKR).
        count = conn.execute("SELECT COUNT(*) FROM execution_orders "
                             "WHERE broker_order_id LIKE 'ib-%'").fetchone()[0]
        if count:
            found.append(f"{count} order(s) carry mock broker order ids")
    except sqlite3.OperationalError as error:
        if not absent(error):
            raise
    return "; ".join(found) if found else None
