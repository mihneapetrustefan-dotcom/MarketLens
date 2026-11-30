"""
tests/trading/helpers.py
------------------------------
Fixtures for the Phase 25 loop tests.

WHAT IS REAL HERE AND WHAT IS NOT
-------------------------------------
Real: the database and every schema, the Phase 11 portfolio and risk
engine, the Phase 14 orchestrator, validator, state machine and
reconciler, the Phase 15 IBKR gateway, the Phase 17 intake, and the
Phase 25 loop itself.

A double: only the VENUE. `MockIBKRTransport` stands where the Client
Portal Gateway would be. That is the same seam Phase 15's own suite
uses, and the same caveat applies — the mock proves the adapter behaves
correctly against IBKR's shapes, not that IBKR behaves the way the mock
does. Closing that gap needs an actual paper account, which is what
`scripts/run_trading_loop.py --real` is for.
"""

import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.data_access.backtest_schema import initialize_backtest_schema
from src.data_access.execution_schema import initialize_execution_schema
from src.data_access.portfolio_schema import initialize_portfolio_schema
from src.data_access.price_cache_schema import initialize_price_cache_schema
from src.data_access.schema import initialize_schema
from src.data_access.signal_repository import SignalRepository
from src.data_access.signal_schema import initialize_signal_schema
from src.data_access.trading_loop_schema import initialize_trading_loop_schema
from src.domain.signal_models import Signal
from src.domain.trading_loop_models import TradingMode
from src.execution.adapters.ibkr.mock_transport import MOCK_ACCOUNT, MockContract
from src.trading.eligibility import EligibilityPolicy
from src.trading.loop import LoopConfig, TradingLoop
from src.trading.mode import TradingModeStore
from src.trading.stack import build_stack
from tests.backtest.helpers import add_bars, add_instrument, make_signal

# M02 (QB-180): the scenario builders moved to src/trading/scenarios.py so the
# operational readiness audit no longer imports tests/. Re-exported here so
# every test keeps importing them from this module, from one definition.
from src.trading.scenarios import (  # noqa: E402,F401
    NOW, AlwaysOpenCalendar, a_live_signal, build_loop, enable_paper, make_connection,
    store_signals, universe,
)


def table_counts(conn: sqlite3.Connection) -> Dict[str, int]:
    """
    Row counts for every table in the database.

    The Phase 23.5 boundary method: count before, count after, and
    assert that ONLY the expected tables moved. A boundary claim that
    cannot see what it certifies is worse than no claim, because it
    gets quoted.
    """
    counts: Dict[str, int] = {}
    for (name,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"):
        try:
            counts[name] = conn.execute(
                'SELECT COUNT(*) FROM "%s"' % name).fetchone()[0]
        except sqlite3.OperationalError:
            counts[name] = -1
    return counts


def moved(before: Dict[str, int], after: Dict[str, int]) -> Dict[str, int]:
    """Tables whose row count changed, and by how much."""
    names = set(before) | set(after)
    return {name: after.get(name, 0) - before.get(name, 0)
            for name in sorted(names)
            if after.get(name, 0) != before.get(name, 0)}


def settle(loop, order, price: float, commission: float = 1.0) -> None:
    """
    Fill an order at the venue.

    Named rather than calling `transport.fill` inline because the venue
    does more than record an execution: `MockIBKRTransport.fill` also
    moves the position book and debits cash, which is what makes the
    NEXT cycle see a smaller equity and therefore not top the position
    up. A first version of this helper debited cash a second time and
    the loop dutifully sold the difference — the fixture was wrong and
    the loop was right, which is the failure mode worth naming here.
    """
    loop.stack.transport.fill(order.broker_order_id, order.quantity, price,
                              commission=commission)
