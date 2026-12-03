"""
src/trading/scenarios.py
--------------------------------
Deterministic scenario builders for the mock paper stack (Mission M02,
QB-180).

`scripts/audit_trading_readiness.py` exercised its negative controls
with builders imported from `tests/trading/helpers.py`, so the audit
failed in any deployment shipped without `tests/`, and a change to a test
helper silently changed an operational audit. The builders live here now;
`tests/trading/helpers.py` re-exports them, so both read one definition.

Everything here is in-memory and mock-only: `build_loop` builds the stack
with `mock=True` (no gateway, no account, no network).
"""

import random
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence

from src.data_access.backtest_schema import initialize_backtest_schema
from src.data_access.execution_schema import initialize_execution_schema
from src.data_access.portfolio_schema import initialize_portfolio_schema
from src.data_access.price_cache_schema import initialize_price_cache_schema
from src.data_access.schema import initialize_schema
from src.data_access.signal_repository import SignalRepository
from src.data_access.signal_schema import initialize_signal_schema
from src.data_access.trading_loop_schema import initialize_trading_loop_schema
from src.domain.signal_models import (
    AgreementState, Signal, SignalContext, SignalDirection, SignalProvenance,
    SignalStatus, SignalType,
)
from src.domain.trading_loop_models import TradingMode
from src.execution.adapters.ibkr.mock_transport import MOCK_ACCOUNT, MockContract
from src.trading.eligibility import EligibilityPolicy
from src.trading.loop import LoopConfig, TradingLoop
from src.trading.mode import TradingModeStore
from src.trading.stack import build_stack

#: The backtest fixtures' default end date (tests/backtest/helpers.py END).
END = datetime(2026, 8, 27, 20, 0, tzinfo=timezone.utc)


def add_instrument(conn: sqlite3.Connection, instrument_id: str, ticker: str,
                   sector_id: Optional[str] = None,
                   asset_class: str = "stock") -> None:
    if sector_id:
        conn.execute("INSERT OR IGNORE INTO sectors VALUES (?,?)",
                     (sector_id, sector_id.replace("-", " ").title()))
    conn.execute("INSERT OR REPLACE INTO companies VALUES (?,?,'[]',?)",
                 (f"{ticker}-co", ticker, sector_id))
    conn.execute("INSERT OR REPLACE INTO securities VALUES (?,?,'common_stock','USD')",
                 (f"{ticker}-sec", f"{ticker}-co"))
    conn.execute("INSERT OR REPLACE INTO instruments VALUES (?,?, 'X', ?, ?)",
                 (instrument_id, f"{ticker}-sec", ticker, asset_class))
    conn.commit()


def add_bars(conn: sqlite3.Connection, instrument_id: str,
             end: datetime = END, days: int = 220, start_price: float = 100.0,
             seed: int = 1, drift: float = 0.0008, vol: float = 0.015,
             weekdays_only: bool = True, volume: float = 5_000_000.0,
             prices: Optional[Sequence[float]] = None) -> List[float]:
    """
    Daily bars ending at `end`.

    `weekdays_only` reproduces the real cache's shape: equities have no
    weekend sessions, crypto does. An explicit `prices` sequence
    overrides the walk so a test can state the exact series it needs.
    """
    generator = random.Random(seed)
    written: List[float] = []
    price = start_price
    index = 0
    for offset in range(days):
        timestamp = (end - timedelta(days=days - offset)).replace(
            hour=4, minute=0, second=0, microsecond=0)
        if weekdays_only and timestamp.weekday() >= 5:
            continue
        if prices is not None:
            if index >= len(prices):
                break
            price = prices[index]
        else:
            price *= (1 + generator.gauss(drift, vol))
        index += 1
        written.append(price)
        conn.execute(
            "INSERT OR REPLACE INTO price_candle_cache VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (instrument_id, "1d", timestamp.isoformat(), price * 0.995,
             price * 1.01, price * 0.99, price, price, volume, "test",
             end.isoformat()))
    conn.commit()
    return written


def make_signal(instrument_id: str, cutoff: datetime, signal_id: Optional[str] = None,
                confidence: float = 0.75, strength: float = 0.6,
                direction: SignalDirection = SignalDirection.LONG,
                valid_days: float = 20.0, event_type: str = "earnings",
                strategy_id: str = "test",
                suppressed: bool = False) -> Signal:
    signal = Signal(
        signal_id=signal_id or f"sig-{instrument_id}-{cutoff.date().isoformat()}",
        instrument_id=instrument_id, signal_type=SignalType.DIRECTIONAL,
        direction=direction, status=SignalStatus.ACTIVE, strength=strength,
        confidence=confidence, agreement_state=AgreementState.AGREEMENT,
        context=SignalContext(event_type=event_type, data_quality_level="high"),
        provenance=SignalProvenance(strategy_id=strategy_id, strategy_version="v1",
                                    source_information_cutoff=cutoff),
        created_at=cutoff, valid_from=cutoff,
        valid_until=cutoff + timedelta(days=valid_days))
    if suppressed:
        from src.domain.signal_models import SuppressionReason
        signal.suppress(SuppressionReason.LOW_CONFIDENCE)
    return signal


#: Anchored on a 15-minute boundary so `cycle_anchor` is the identity
#: and a test asserting on cycle ids does not depend on rounding.
NOW = datetime(2026, 9, 7, 15, 0, tzinfo=timezone.utc)


class AlwaysOpenCalendar:
    """
    Reports every instrument open.

    Same stub Phase 15's suite uses and for the same reason: the Phase
    12 calendar is built from cached bars, and an instrument the
    calendar has never seen is correctly UNKNOWN, which the validator
    correctly refuses. That is right behaviour that would block every
    test order, so the session gate is stubbed while the rest stays
    real.
    """

    def has_data(self, instrument_id: str) -> bool:
        return True

    def is_open(self, instrument_id, day) -> bool:
        return True


def make_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    for initialize in (initialize_schema, initialize_price_cache_schema,
                       initialize_portfolio_schema, initialize_signal_schema,
                       initialize_backtest_schema, initialize_execution_schema,
                       initialize_trading_loop_schema):
        initialize(conn)
    conn.execute("INSERT OR IGNORE INTO exchanges VALUES ('X','X','US','UTC')")
    conn.commit()
    return conn


def universe(conn: sqlite3.Connection, price: float = 100.0) -> List[str]:
    """
    One instrument on a flat series.

    Flat rather than a random walk: a test asserting on a fill price or
    a target quantity should depend on the behaviour under test, not on
    a seed.
    """
    add_instrument(conn, "i-aapl", "AAPL", "technology")
    add_bars(conn, "i-aapl", end=NOW, days=60, prices=[price] * 45,
             volume=5_000_000.0)
    return ["i-aapl"]


def store_signals(conn: sqlite3.Connection,
                  signals: Sequence[Signal]) -> None:
    repository = SignalRepository(conn)
    for signal in signals:
        repository.save(signal)
    conn.commit()


def a_live_signal(instrument_id: str = "i-aapl",
                  cutoff: Optional[datetime] = None,
                  with_model: bool = True, **kwargs) -> Signal:
    """
    A live signal, carrying a model contribution by default.

    `with_model=True` matters more than it looks: a Phase 10 signal
    that scored an observation always carries a `ModelContribution`,
    and the fixture did not. That absence hid a real defect for a whole
    phase -- every order reached `trade_outcomes` with an empty model,
    prediction and strategy, and no test could see it because the
    fixture had no model to lose.
    """
    signal = make_signal(instrument_id, cutoff or (NOW - timedelta(hours=6)),
                         signal_id=kwargs.pop("signal_id", "sig-live-1"),
                         **kwargs)
    if with_model:
        from src.domain.signal_models import ModelContribution
        signal.contributions.append(ModelContribution(
            prediction_id="pred-" + signal.signal_id,
            trained_model_id="tm-fixture-1",
            model_qualified_id="ridge_abnormal_return:v1",
            predicted_value=0.02, confidence=0.75, weight=1.0))
    return signal


def enable_paper(conn: sqlite3.Connection, at: Optional[datetime] = None) -> None:
    TradingModeStore(conn).set_mode(
        TradingMode.PAPER, actor="test", reason="fixture", at=at or NOW)


def build_loop(conn: sqlite3.Connection, *, dry_run: bool = False,
               allow_paper_orders: bool = True,
               experimental: bool = True,
               session_id: str = "sess-test",
               contracts: Sequence[str] = ("AAPL",),
               positions: Optional[Dict[str, float]] = None,
               **config_overrides) -> TradingLoop:
    """
    A loop wired to the mock venue, ready to advance.

    `experimental=True` by default because no model is promoted in a
    fresh database — the eligibility gate would refuse every signal for
    the right reason, and a test about order flow would then be
    testing model governance instead.
    """
    stack = build_stack(conn, actor="test", mock=True,
                        allow_paper_orders=allow_paper_orders, persist=True)
    stack.gateway.calendar = AlwaysOpenCalendar()
    # The same stub for the Phase 25.9E exchange rules: `NOW` is Labor Day
    # 2026, which the real calendar correctly calls a holiday. These tests
    # are about order flow; the exchange rules have their own tests in
    # tests/trading/test_execution_readiness_25_9e.py.
    stack.gateway.exchange_calendar = None

    # The mock seeds AAPL, MSFT and IBM. Adding a second contract for a
    # symbol it already knows makes `search_contracts` return two, the
    # resolver correctly reports it AMBIGUOUS, and every order is then
    # refused for NO_INSTRUMENT_MAPPING -- which cost a debugging pass
    # the first time. Only unseeded symbols get a contract added.
    known = {c.symbol for c in stack.transport.contracts.values()}
    for index, symbol in enumerate(contracts):
        if symbol not in known:
            stack.transport.add_contract(
                MockContract(conid=str(900000 + index), symbol=symbol))
        resolution = stack.gateway.resolve_contract(
            f"i-{symbol.lower()}", symbol, sec_type="STK", currency="USD")
        if not resolution.ok:
            raise AssertionError(
                f"the fixture could not resolve {symbol}: {resolution.detail}")

    for instrument_id, quantity in (positions or {}).items():
        conid = stack.gateway._conid_for(instrument_id)
        if conid:
            stack.transport.set_position(conid, quantity, 100.0)

    policy = EligibilityPolicy(allow_experimental_models=experimental)
    # The suite pins its clock to a fixed NOW, which is by construction
    # far behind the real wall clock. The drift guard exists to stop a
    # REPLAY trading on month-old information at today's venue; a test
    # that pins its clock is not that, so it widens the limit
    # explicitly rather than the guard being weakened for everyone.
    config_overrides.setdefault("max_anchor_drift_seconds", 3650 * 86400.0)
    config = LoopConfig(session_id=session_id, name="test loop",
                        account_id=MOCK_ACCOUNT, actor="test",
                        allow_paper_orders=allow_paper_orders,
                        experimental=experimental, eligibility=policy,
                        dry_run=dry_run, **config_overrides)
    return TradingLoop(conn, stack, config)
