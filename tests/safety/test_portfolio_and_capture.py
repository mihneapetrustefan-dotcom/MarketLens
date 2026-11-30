"""
tests/safety/test_portfolio_and_capture.py
-------------------------------------------------
M02 G8 (portfolio and paper arithmetic: QB-141, QB-142, QB-143, QB-144,
QB-146, QB-147, QB-150) and G9 (capture read-only hardening: QB-161,
QB-173, QB-175, QB-177). Synthetic objects, in-memory or temporary
databases and the mock transport only.
"""

import contextlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.abspath(ROOT))

from src.domain.broker_models import CanonicalOrderSide, ExecutionFill  # noqa: E402
from src.domain.portfolio_models import (  # noqa: E402
    AllocationChange, ConstraintScope, ConstraintSet, ConstraintSeverity, RiskConstraint,
    RiskDecision, RiskDecisionState, RiskMetrics,
)
from src.domain.signal_models import SignalDirection  # noqa: E402
from src.execution.adapters.ibkr.config import IBKRConfig  # noqa: E402
from src.execution.adapters.ibkr.mapper import SNAPSHOT_FIELDS  # noqa: E402
from src.execution.adapters.ibkr.pacing import PacingRefused, SharedPacingBudget  # noqa: E402
from src.execution.adapters.submission_guard import (  # noqa: E402
    BrokerSubmissionForbidden, ReadOnlyTransport, capture_only,
)
from src.portfolio.risk_engine import RiskEngine, _Projection  # noqa: E402
from src.portfolio.sizing import FixedFractionSizing, VolatilityTargetSizing  # noqa: E402
from src.trading import outcomes as loop_outcomes  # noqa: E402
from tests.execution.ibkr.helpers import AT, INSTRUMENT, build_ibkr, ibkr_request  # noqa: E402
from tests.portfolio.helpers import AS_OF, make_signal, make_snapshot  # noqa: E402
from tests.portfolio.test_risk_engine import build_inputs  # noqa: E402
from tests.portfolio.test_sizing import context  # noqa: E402


# ======================================================================
# G8
# ======================================================================

class TestShortSizing(unittest.TestCase):
    """QB-142: v2 gives a SHORT a negative weight; v1 stays as it was."""

    def short(self):
        return context([make_signal("a", confidence=0.9, direction=SignalDirection.SHORT)],
                       prices={"a": 50.0})

    def test_v2_short_has_a_negative_weight_and_quantity(self):
        change = FixedFractionSizing(0.05).propose(self.short()).changes[0]
        self.assertLess(change.target_weight, 0)
        self.assertLess(change.target_quantity, 0)
        self.assertLess(change.weight_delta, 0)

    def test_v1_is_unchanged(self):
        proposal = FixedFractionSizing(0.05, version="v1").propose(self.short())
        self.assertGreater(proposal.changes[0].target_weight, 0)
        self.assertEqual(proposal.sizing_version, "v1")

    def test_a_long_is_unchanged_in_v2(self):
        proposal = FixedFractionSizing(0.05).propose(
            context([make_signal("a", confidence=0.9)], prices={"a": 50.0}))
        self.assertGreater(proposal.changes[0].target_weight, 0)

    def test_volatility_sizing_v2_signs_shorts(self):
        ctx = context([make_signal("a", confidence=0.9, direction=SignalDirection.SHORT)],
                      prices={"a": 50.0}, volatility={"a": 0.2})
        change = VolatilityTargetSizing().propose(ctx).changes[0]
        self.assertLess(change.target_weight, 0)
        with self.assertRaises(ValueError):
            VolatilityTargetSizing(version="v3")

    def test_a_short_becomes_a_sell_intent(self):
        from src.portfolio.service import PortfolioService
        change = FixedFractionSizing(0.05).propose(self.short()).changes[0]
        decision = RiskDecision(decision_id="d", portfolio_id="pf", state=RiskDecisionState.APPROVED,
                                as_of=AS_OF, approved_changes=[change])
        intents = PortfolioService.build_intents(None, decision, None, AS_OF)   # uses no state
        self.assertEqual(intents[0].side, "sell")


class TestSizingVersionIdentity(unittest.TestCase):
    """Review finding 5: the sizing version is part of backtest and paper identity."""

    def test_v2_runs_never_share_an_identity_with_v1_runs(self):
        from tests.backtest.helpers import make_config
        v1, v2 = make_config(sizing_version="v1"), make_config()
        self.assertEqual(v2.sizing_version, "v2")
        self.assertNotEqual(v1.fingerprint(), v2.fingerprint())
        self.assertEqual(v1.fingerprint(), make_config(sizing_version="v1").fingerprint())

    def test_the_engine_records_and_uses_the_configured_version(self):
        from src.backtest.engine import BacktestEngine
        from tests.backtest.helpers import make_config, make_connection
        engine = BacktestEngine(make_connection(), make_config(sizing_version="v1"))
        self.assertEqual(engine._identity().sizing_version, "v1")
        self.assertEqual(BacktestEngine(make_connection(), make_config())._identity().sizing_version, "v2")

    def test_a_stored_paper_session_without_the_field_is_v1(self):
        from src.data_access.paper_repository import PaperRepository
        from src.data_access.paper_schema import initialize_paper_schema
        from src.domain.paper_models import PaperSession, PaperSessionConfig
        conn = sqlite3.connect(":memory:")
        initialize_paper_schema(conn)
        repository = PaperRepository(conn)
        repository.save_session(PaperSession(session_id="s", account_id="a", name="n",
                                             config=PaperSessionConfig(universe=["i-a"])))
        raw = conn.execute("SELECT config_json FROM paper_sessions").fetchone()[0]
        import json
        stored = json.loads(raw)
        stored.pop("sizing_version", None)                     # a pre-M02 row
        conn.execute("UPDATE paper_sessions SET config_json = ?", (json.dumps(stored),))
        self.assertEqual(repository.get_session("s").config.sizing_version, "v1")
        self.assertNotEqual(PaperSessionConfig(universe=["i-a"]).fingerprint(),
                            PaperSessionConfig(universe=["i-a"], sizing_version="v1").fingerprint())


def only(*constraints):
    return ConstraintSet(version="test", constraints=list(constraints))


class TestRiskOnTheProjectedBook(unittest.TestCase):

    def decision(self):
        return RiskDecision(decision_id="d", portfolio_id="pf", state=RiskDecisionState.APPROVED,
                            as_of=AS_OF)

    def test_a_flat_book_proposing_concentration_breaches_the_hhi_cap(self):
        """QB-143: five 20% positions from a flat book -> HHI 0.2 > 0.05."""
        hhi = RiskConstraint("hhi", ConstraintScope.CONCENTRATION_HHI, ConstraintSeverity.HARD,
                             max_value=0.05)
        inputs = build_inputs(make_snapshot([], cash=10_000.0), constraint_set=only(hhi))
        projection = _Projection()
        projection.weights = {f"i{k}": 0.2 for k in range(5)}
        decision = self.decision()
        RiskEngine(only(hhi))._check_measured_risk(decision, inputs, [], projection)
        self.assertTrue(decision.violations, "the projected concentration must breach")

    def test_an_empty_projection_is_not_concentrated(self):
        hhi = RiskConstraint("hhi", ConstraintScope.CONCENTRATION_HHI, ConstraintSeverity.HARD,
                             max_value=0.05)
        decision = self.decision()
        RiskEngine(only(hhi))._check_measured_risk(
            decision, build_inputs(make_snapshot([], cash=1.0), constraint_set=only(hhi)), [],
            _Projection())
        self.assertFalse(decision.violations)
        self.assertEqual(decision.hard_skipped_scopes, [])

    def test_a_skipped_hard_drawdown_downgrades_to_insufficient_data(self):
        """QB-144: structured flag, not a substring."""
        drawdown = RiskConstraint("dd", ConstraintScope.DRAWDOWN, ConstraintSeverity.HARD,
                                  max_value=0.2)
        engine = RiskEngine(only(drawdown))
        for metrics in (RiskMetrics(as_of=AS_OF), None):
            decision = self.decision()
            inputs = build_inputs(make_snapshot([], cash=1.0), constraint_set=only(drawdown),
                                  metrics=metrics)
            if metrics is None:
                inputs.metrics = None
            engine._check_measured_risk(decision, inputs, [], _Projection())
            self.assertIn("drawdown", decision.hard_skipped_scopes, metrics)
            self.assertTrue(engine._hard_scope_skipped(decision))

    def test_a_soft_skip_does_not_downgrade(self):
        drawdown = RiskConstraint("dd", ConstraintScope.DRAWDOWN, ConstraintSeverity.SOFT,
                                  max_value=0.2)
        decision = self.decision()
        RiskEngine(only(drawdown))._check_measured_risk(
            decision, build_inputs(make_snapshot([], cash=1.0), constraint_set=only(drawdown)), [],
            _Projection())
        self.assertEqual(decision.hard_skipped_scopes, [])


def fill(side, quantity, price, commission=1.0, fid="f"):
    return ExecutionFill(fill_id=fid, order_id="o", broker_id="ibkr", account_id="a",
                         instrument_id="i-a", side=side, quantity=quantity, price=price,
                         filled_at=AT, commission=commission)


class TestPnlLikeForLike(unittest.TestCase):
    """QB-150."""

    def account(self, realized):
        return SimpleNamespace(realized_pnl=realized, unrealized_pnl=0.0, equity=100_000.0,
                               cash=100_000.0, base_currency="USD")

    def round_trip(self):
        return [fill(CanonicalOrderSide.BUY, 10, 100.0, fid="f1"),
                fill(CanonicalOrderSide.SELL, 10, 101.0, fid="f2")]

    def test_a_clean_round_trip_with_commission_agrees_net_of_fees(self):
        pnl = loop_outcomes.compute_pnl(self.account(8.0), self.round_trip(), [], AT)
        self.assertTrue(pnl.agrees_within())

    def test_an_adopted_baseline_position_is_not_comparable(self):
        positions = [SimpleNamespace(instrument_id="i-baseline", quantity=50.0)]
        pnl = loop_outcomes.compute_pnl(self.account(1234.0), self.round_trip(), positions, AT)
        self.assertIsNone(pnl.agrees_within())
        self.assertIn("i-baseline", pnl.not_comparable)

    def test_a_real_disagreement_still_disagrees(self):
        pnl = loop_outcomes.compute_pnl(self.account(500.0), self.round_trip(), [], AT)
        self.assertFalse(pnl.agrees_within())


class TestPaperSession(unittest.TestCase):

    def test_working_orders_are_netted(self):
        """QB-146."""
        from src.domain.backtest_models import OrderSide
        from src.paper.session import PaperTradingSession
        session = object.__new__(PaperTradingSession)
        session.ledger = SimpleNamespace(positions={})
        resting = SimpleNamespace(instrument_id="a", quantity=10.0, filled_quantity=0.0,
                                  side=OrderSide.BUY)
        session.executor = SimpleNamespace(get_orders=lambda open_only=False: [resting])
        intent = SimpleNamespace(instrument_id="a", target_weight=0.1, target_quantity=None)
        self.assertAlmostEqual(session._target_quantity(intent, 10_000.0, 100.0), 0.0)
        resting.filled_quantity = 4.0
        self.assertAlmostEqual(session._target_quantity(intent, 10_000.0, 100.0), 4.0)

    def test_a_pause_survives_a_new_process(self):
        """QB-147."""
        import scripts.run_paper_session as cli
        from src.data_access.paper_repository import PaperRepository
        from src.domain.paper_models import PaperSessionStatus
        from src.trading.scenarios import NOW, add_bars, add_instrument, make_connection
        with tempfile.TemporaryDirectory() as folder:
            memory = make_connection()
            add_instrument(memory, "i-aapl", "AAPL", "technology")
            add_bars(memory, "i-aapl", end=NOW, days=140)
            path = os.path.join(folder, "copy.db")
            disk = sqlite3.connect(path)
            memory.backup(disk)
            disk.close()
            old = sys.argv
            sys.argv = ["x", "--db", path, "--session", "s-1", "--pause", "--status"]
            try:
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = cli.main()
            finally:
                sys.argv = old
            self.assertEqual(code, 0, out.getvalue()[-800:])
            conn = sqlite3.connect(path)
            try:
                session = PaperRepository(conn).get_session("s-1")
                self.assertIs(session.status, PaperSessionStatus.PAUSED)
                account = PaperRepository(conn).get_account(session.account_id)
                self.assertEqual(account.status.value, "paused")
            finally:
                conn.close()


class TestLoopHealthInputs(unittest.TestCase):
    """QB-141: derived, not hard-coded True."""

    def loop(self, conn, dry_run=False):
        from src.trading.loop import TradingLoop
        loop = object.__new__(TradingLoop)
        loop.conn = conn
        loop.config = SimpleNamespace(dry_run=dry_run)
        return loop

    def test_the_database_probe_is_real(self):
        conn = sqlite3.connect(":memory:")
        self.assertTrue(self.loop(conn)._database_probe())
        self.assertTrue(self.loop(conn, dry_run=True)._database_probe())
        conn.close()
        self.assertFalse(self.loop(conn)._database_probe())

    def test_the_risk_input_is_derived_from_the_constraint_set(self):
        loop = self.loop(sqlite3.connect(":memory:"))

        class Broken:
            constraint_version = "v1"

            class constraints:
                @staticmethod
                def load_or_default(version):
                    raise RuntimeError("unreadable")
        self.assertFalse(loop._risk_inputs_known(Broken()))


# ======================================================================
# G9
# ======================================================================

class Recorder:
    def __init__(self):
        self.calls = []

    def request(self, method, endpoint, payload=None, params=None):
        self.calls.append((method, endpoint))
        return {}


class TestReadOnlyTransport(unittest.TestCase):

    def test_request_is_allow_listed(self):
        """QB-161."""
        inner = Recorder()
        guarded = ReadOnlyTransport(inner)
        guarded.request("GET", "/iserver/account/orders")
        guarded.request("POST", "/tickle")
        guarded.request("POST", "/iserver/secdef/search")
        for method, endpoint in (("POST", "/iserver/account/X/orders"), ("DELETE", "/iserver/account/X/order/1"),
                                 ("POST", "/iserver/reply/abc"), ("PUT", "/anything")):
            with self.assertRaises(BrokerSubmissionForbidden):
                guarded.request(method, endpoint)
        self.assertEqual(len(inner.calls), 3)
        with self.assertRaises(BrokerSubmissionForbidden):
            guarded._session  # noqa: B018

    def test_the_resolver_gets_the_guarded_transport(self):
        stack = build_ibkr()
        gateway = stack["gateway"]
        capture_only(gateway)
        self.assertIs(gateway.resolver.transport, gateway.transport)
        with self.assertRaises(BrokerSubmissionForbidden):
            gateway.resolver.transport.place_order("acct", {})
        self.assertEqual(stack["transport"].place_calls, 0)


class TestPortSeparation(unittest.TestCase):
    """QB-175 (code half)."""

    def test_the_capture_port_never_takes_orders(self):
        self.assertIsNotNone(IBKRConfig(port=5000, capture_port=5000).order_port_conflict)
        self.assertIsNone(IBKRConfig(port=5000, capture_port=5001).order_port_conflict)
        self.assertIsNone(IBKRConfig(port=5000).order_port_conflict)
        stack = build_ibkr(capture_port=5000)
        result = stack["orchestrator"].execute(ibkr_request())
        self.assertFalse(result.accepted)
        self.assertEqual(stack["transport"].place_calls, 0)
        self.assertIn("capture", result.validation.explanation)


class TestDelayedQuotes(unittest.TestCase):
    """QB-173."""

    def test_the_marker_is_requested_and_honoured(self):
        from src.domain.market_data_models import MarketDataAvailability
        self.assertIn("6509", SNAPSHOT_FIELDS)
        stack = build_ibkr()
        gateway = stack["gateway"]
        conid = gateway._conid_for(INSTRUMENT)
        stack["transport"].quotes[conid]["6509"] = "D"
        now = datetime.now(timezone.utc)
        quote = gateway.quote(INSTRUMENT, now)
        self.assertIs(quote.availability, MarketDataAvailability.DELAYED)
        self.assertFalse(quote.is_fresh(now))
        stack["transport"].quotes[conid]["6509"] = "R"
        self.assertIs(gateway.quote(INSTRUMENT, now).availability, MarketDataAvailability.AVAILABLE)
        stack["transport"].quotes[conid].pop("6509")
        self.assertIs(gateway.quote(INSTRUMENT, now).availability, MarketDataAvailability.UNKNOWN)


class TestSharedPacing(unittest.TestCase):
    """QB-177: two transports on one gateway share one budget."""

    def test_two_budgets_on_one_gateway_share_the_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            first = SharedPacingBudget("localhost", 5000, 2, directory=folder)
            second = SharedPacingBudget("localhost", 5000, 2, directory=folder)
            other = SharedPacingBudget("localhost", 5001, 2, directory=folder)
            now = 1_000_000.0
            first.acquire(now)
            second.acquire(now + 1)
            with self.assertRaises(PacingRefused):
                first.acquire(now + 2)
            other.acquire(now + 2)
            first.acquire(now + 61.5)   # the window has moved on


if __name__ == "__main__":
    unittest.main(verbosity=2)
