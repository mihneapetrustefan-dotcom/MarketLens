"""
tests/safety/test_execution_perimeter.py
-----------------------------------------------
The execution side of the M02 safety perimeter (G3-G7): durable gates,
approval binding, intake, dry-run isolation, IBKR paper verification and
the order lifecycle. Backlog QB-137, QB-138, QB-140, QB-155, QB-156,
QB-157, QB-158, QB-159, QB-160, QB-162, QB-163, QB-164, QB-165, QB-166,
QB-167, QB-168, QB-169, QB-170, QB-171, QB-172.

Every venue is the mock transport or a fake; every database is in memory
or in a temporary directory. No network, no gateway, no broker.
"""

import contextlib
import hashlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.abspath(ROOT))

from src.data_access.execution_schema import initialize_execution_schema  # noqa: E402
from src.domain.broker_models import (  # noqa: E402
    CanonicalOrderSide, ExecutionEnvironment, ExecutionOrderState, ExecutionPermission,
    ExecutionRejectCode,
)
from src.domain.portfolio_models import (  # noqa: E402
    AllocationChange, OrderIntent, RiskDecision, RiskDecisionState, RiskProvenance,
)
from src.domain.trading_loop_models import TradingMode  # noqa: E402
from src.execution import intake  # noqa: E402
from src.execution.adapters.ibkr.config import IBKRConfig, IBKRConfigurationError  # noqa: E402
from src.execution.adapters.ibkr.errors import IBKRError, IBKRErrorCategory  # noqa: E402
from src.execution.adapters.ibkr.mock_transport import MOCK_ACCOUNT, MockIBKRTransport  # noqa: E402
from src.execution.adapters.ibkr.paper_verification import (  # noqa: E402
    mask_account, verify_paper_session,
)
from src.execution.approval_binding import (  # noqa: E402
    ApprovalBindingRefused, ApprovalConsumptionStore, bind_approval,
)
from src.execution.orchestrator import ExecutionOrchestrator, IntentRequest  # noqa: E402
from src.execution.order_guards import (  # noqa: E402
    CliWriterLease, durable_gate_guard, mock_execution_history, venue_duplicate_guard,
)
from src.execution.safety_factory import build_execution_safety  # noqa: E402
from src.execution.service import Caller, ExecutionService  # noqa: E402
from src.trading.mode import TradingModeStore  # noqa: E402
from tests.execution.ibkr.helpers import AT, INSTRUMENT, build_ibkr, ibkr_request  # noqa: E402

def store_conn(mode=TradingMode.PAPER, kill=False):
    conn = sqlite3.connect(":memory:")
    store = TradingModeStore(conn)
    if mode is not None:
        store.set_mode(mode, actor="test", reason="fixture", at=AT)
    if kill:
        store.activate_kill_switch(actor="test", reason="operator stop", at=AT)
    return conn


def durable_stack(mode=TradingMode.PAPER, kill=False, **ibkr):
    stack = build_ibkr(**ibkr)
    conn = store_conn(mode, kill)
    safety = build_execution_safety(conn, actor="test", clock=lambda: AT)
    orchestrator = ExecutionOrchestrator(stack["registry"], stack["instruments"], safety)
    orchestrator.pre_submit_guards.append(durable_gate_guard(safety))
    stack.update(conn=conn, safety=safety, orchestrator=orchestrator)
    return stack


def decision(instrument=INSTRUMENT, current=0.0, target=10.0, as_of=AT, portfolio="pf-1",
             state=RiskDecisionState.APPROVED, inputs=None, current_weight=0.0):
    return RiskDecision(
        decision_id="dec-1", portfolio_id=portfolio, state=state, as_of=as_of,
        approved_changes=[AllocationChange(
            instrument_id=instrument, current_weight=current_weight,
            target_weight=0.1 if target > (current or 0.0) else -0.1,
            current_quantity=current, target_quantity=target)],
        provenance=RiskProvenance(inputs=inputs or {}))


# ======================================================================
# G3: durable gates (QB-155, QB-140)
# ======================================================================

class TestDurableGates(unittest.TestCase):

    def test_the_durable_kill_switch_refuses_every_check(self):
        safety = build_execution_safety(store_conn(kill=True), actor="t", clock=lambda: AT)
        verdict = safety.check(ExecutionEnvironment.PAPER)
        self.assertFalse(verdict.permitted)
        self.assertIs(verdict.code, ExecutionRejectCode.EMERGENCY_STOP)
        self.assertIn("kill switch", verdict.detail)
        self.assertTrue(safety.kill_switch_active)

    def test_a_mode_that_is_not_paper_refuses(self):
        for conn in (store_conn(mode=None), store_conn(mode=TradingMode.OFF)):
            verdict = build_execution_safety(conn, "t", clock=lambda: AT).check(ExecutionEnvironment.PAPER)
            self.assertFalse(verdict.permitted)
            self.assertIn("trading mode", verdict.detail)

    def test_paper_mode_without_kill_switch_permits(self):
        verdict = build_execution_safety(store_conn(), "t", clock=lambda: AT).check(
            ExecutionEnvironment.PAPER)
        self.assertTrue(verdict.permitted)

    def test_an_unreadable_store_fails_closed(self):
        conn = store_conn()
        safety = build_execution_safety(conn, "t", clock=lambda: AT)
        conn.close()
        verdict = safety.check(ExecutionEnvironment.PAPER)
        self.assertFalse(verdict.permitted)
        self.assertIn("could not be read", verdict.detail)

    def test_real_money_is_still_refused_first(self):
        verdict = build_execution_safety(store_conn(), "t", clock=lambda: AT).check(
            ExecutionEnvironment.LIVE)
        self.assertIs(verdict.code, ExecutionRejectCode.REAL_MONEY_BLOCKED)

    def test_a_cli_style_submit_never_reaches_the_venue_with_the_switch_on(self):
        stack = durable_stack(kill=True)
        result = stack["orchestrator"].execute(ibkr_request())
        self.assertFalse(result.accepted)
        self.assertEqual(stack["transport"].place_calls, 0)
        self.assertIn("kill switch", result.validation.explanation)

    def test_a_switch_pulled_between_validation_and_submission_stops_the_order(self):
        stack = durable_stack()

        def another_process_pulls_the_switch(order, now):
            TradingModeStore(stack["conn"]).activate_kill_switch(
                actor="other", reason="pulled mid-cycle", at=AT)
            return None
        stack["orchestrator"].pre_submit_guards.insert(0, another_process_pulls_the_switch)
        result = stack["orchestrator"].execute(ibkr_request())
        self.assertFalse(result.accepted)
        self.assertEqual(stack["transport"].place_calls, 0)

    def test_without_the_switch_the_mock_order_is_placed(self):
        stack = durable_stack()
        result = stack["orchestrator"].execute(ibkr_request())
        self.assertTrue(result.accepted, result.validation.explanation)
        self.assertEqual(stack["transport"].place_calls, 1)


# ======================================================================
# G4: approval binding (QB-156), intake (QB-137, QB-138), expiry (QB-172)
# ======================================================================

class TestApprovalBinding(unittest.TestCase):

    def request(self, **overrides):
        base = dict(side=CanonicalOrderSide.BUY, quantity=10.0, portfolio_id="pf-1",
                    decision_id="dec-1", account_id=MOCK_ACCOUNT)
        base.update(overrides)
        return ibkr_request(**base)

    def bind(self, dec=None, req=None, now=AT, **kwargs):
        kwargs.setdefault("session_account_id", MOCK_ACCOUNT)
        return bind_approval(dec or decision(), req or self.request(), now, **kwargs)

    def refused(self, code, **kwargs):
        with self.assertRaises(ApprovalBindingRefused) as caught:
            self.bind(**kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_a_matching_request_binds(self):
        binding = self.bind()
        self.assertEqual((binding.side, binding.max_quantity), ("buy", 10.0))

    def test_each_mismatch_refuses(self):
        self.refused("side_mismatch", req=self.request(side=CanonicalOrderSide.SELL))
        self.refused("quantity_above_approval", req=self.request(quantity=11.0))
        self.refused("portfolio_mismatch", req=self.request(portfolio_id="other"))
        self.refused("account_mismatch", req=self.request(account_id="PAPER-OTHER"))
        self.refused("account_unbound", session_account_id=None)
        self.refused("strategy_mismatch", dec=decision(inputs={"strategy_id": "s-x"}))
        self.refused("decision_stale", now=AT + timedelta(minutes=16))
        self.refused("decision_from_the_future", now=AT - timedelta(minutes=5))
        self.refused("decision_mismatch", req=self.request(decision_id="dec-other"))
        self.refused("instrument_not_approved", dec=decision(instrument="i-other"))
        self.refused("risk_not_approved", dec=decision(state=RiskDecisionState.REJECTED))
        with self.assertRaises(ApprovalBindingRefused):
            bind_approval(None, self.request(), AT, session_account_id=MOCK_ACCOUNT)

    def test_a_limit_price_needs_a_verified_reference_within_the_band(self):
        self.refused("no_verified_reference_price", req=self.request(limit_price=100.0),
                     reference_price=100.0, reference_verified=False)
        self.refused("limit_price_outside_band", req=self.request(limit_price=103.0),
                     reference_price=100.0, reference_verified=True)
        self.bind(req=self.request(limit_price=101.9), reference_price=100.0,
                  reference_verified=True)

    def test_a_held_line_without_a_current_quantity_is_bounded_only_by_the_caller(self):
        held = decision(current=None, current_weight=0.05)
        self.refused("approved_quantity_unknown", dec=held)
        self.bind(dec=held, quantity_bound_by_caller=True)

    def test_a_decision_authorises_one_order_per_instrument(self):
        conn = sqlite3.connect(":memory:")
        store = ApprovalConsumptionStore(conn)
        self.assertFalse(store.is_consumed("dec-1", INSTRUMENT))
        self.assertIsNone(conn.execute("SELECT 1 FROM sqlite_master WHERE "
                                       "name='risk_decision_consumption'").fetchone(),
                          "a read must not create the table")
        binding = self.bind(consumption=store)
        store.consume(binding, intent_id="int-1", actor="t", at=AT)
        self.refused("decision_already_consumed", consumption=store)
        with self.assertRaises(ApprovalBindingRefused):
            store.consume(binding, intent_id="int-2", actor="t", at=AT)


class TestIntake(unittest.TestCase):

    def two_line_decision(self):
        return RiskDecision(
            decision_id="dec-1", portfolio_id="pf-1", state=RiskDecisionState.APPROVED, as_of=AT,
            approved_changes=[
                AllocationChange(instrument_id="i-a", current_weight=0.0, target_weight=0.1,
                                 current_quantity=0.0, target_quantity=100.0),
                AllocationChange(instrument_id="i-b", current_weight=0.0, target_weight=0.05,
                                 current_quantity=0.0, target_quantity=50.0)])

    def intent(self, instrument, **overrides):
        base = dict(intent_id=f"int-{instrument}", portfolio_id="pf-1", instrument_id=instrument,
                    side="buy", target_quantity=100.0 if instrument == "i-a" else 50.0,
                    source_signal_id="sig-1", decision_id="dec-1")
        base.update(overrides)
        return OrderIntent(**base)

    def convert(self, intents, **kwargs):
        kwargs.setdefault("quantities", {"i-b": 50.0})
        return intake.from_decision(self.two_line_decision(), intents, broker_id="ibkr",
                                    account_id=MOCK_ACCOUNT, now=AT,
                                    prices={"i-a": 10.0, "i-b": 10.0}, **kwargs)

    def test_a_working_order_is_never_reordered_from_the_target(self):
        """QB-137: A is already working (no delta), B is new -> exactly one request, for B."""
        result = self.convert([self.intent("i-a"), self.intent("i-b")])
        self.assertEqual([r.instrument_id for r in result.requests], ["i-b"])
        self.assertEqual([(r.instrument_id, r.reason) for r in result.rejected],
                         [("i-a", "no_actionable_delta")])

    def test_an_intent_from_another_decision_raises(self):
        with self.assertRaises(intake.RiskNotApproved):
            self.convert([self.intent("i-b", decision_id="dec-other")])

    def test_an_expired_intent_is_rejected(self):
        result = self.convert([self.intent("i-b", valid_until=AT - timedelta(seconds=1))])
        self.assertEqual(result.requests, [])
        self.assertEqual(result.rejected[0].reason, "intent_expired")

    def test_the_request_carries_the_decision_and_expiry(self):
        result = self.convert([self.intent("i-b", valid_until=AT + timedelta(minutes=10))])
        self.assertEqual(result.requests[0].decision_id, "dec-1")
        self.assertEqual(result.requests[0].expires_at, AT + timedelta(minutes=10))

    def test_the_validator_refuses_an_expired_request_before_the_venue(self):
        stack = build_ibkr()
        result = stack["orchestrator"].execute(
            ibkr_request(expires_at=AT - timedelta(minutes=1)))
        self.assertFalse(result.accepted)
        self.assertEqual(stack["transport"].place_calls, 0)
        self.assertIn("expired", result.validation.explanation)

    def test_portfolio_service_intents_expire(self):
        from src.execution.approval_binding import INTENT_VALIDITY
        from src.portfolio.service import PortfolioService
        intents = PortfolioService.build_intents(None, self.two_line_decision(), None, AT)
        self.assertTrue(all(i.valid_until == AT + INTENT_VALIDITY for i in intents))


# ======================================================================
# G5: --dry-run cannot reach a venue or a database (QB-157)
# ======================================================================

def file_db(folder):
    from src.trading.scenarios import make_connection, universe
    memory = make_connection()
    universe(memory)
    path = os.path.join(folder, "copy.db")
    disk = sqlite3.connect(path)
    memory.backup(disk)
    disk.close()
    memory.close()
    return path


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def run_script(module, argv):
    out = io.StringIO()
    old = sys.argv
    sys.argv = ["x"] + argv
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = module.main()
            except SystemExit as exc:
                code = exc.code
    finally:
        sys.argv = old
    return code, out.getvalue()


class TestDryRunIsolation(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db = file_db(self._tmp.name)

    def test_dry_run_cannot_be_combined_with_a_write(self):
        import scripts.run_execution as run_execution
        import scripts.run_ibkr as run_ibkr
        for module, flags in ((run_ibkr, ("--submit", "--reconcile", "--resolve-unknown")),
                              (run_execution, ("--submit", "--reconcile", "--resolve-unknown",
                                               "--kill-switch"))):
            for flag in flags:
                argv = ["--db", self.db, "--dry-run", flag] + (["on"] if flag == "--kill-switch" else [])
                code, out = run_script(module, argv)
                self.assertEqual(code, 2, (module.__name__, flag, out[-300:]))
                self.assertIn("--dry-run cannot be combined", out)

    def test_a_paper_dry_run_leaves_the_database_byte_identical(self):
        import scripts.run_execution as run_execution
        before = sha(self.db)
        with mock.patch.dict(os.environ, {}, clear=False):
            code, out = run_script(run_execution, ["--db", self.db, "--dry-run", "--status",
                                                   "--dry-run-order", "--instrument", "i-aapl"])
        self.assertEqual(sha(self.db), before, out[-600:])
        self.assertFalse(os.path.exists(self.db + "-journal"))

    def test_the_kill_switch_cli_writes_the_durable_store(self):
        import scripts.run_execution as run_execution
        code, out = run_script(run_execution, ["--db", self.db, "--kill-switch", "on",
                                               "--reason", "test stop"])
        self.assertEqual(code, 0, out[-600:])
        conn = sqlite3.connect(self.db)
        try:
            active, reason = TradingModeStore(conn).kill_switch()
        finally:
            conn.close()
        self.assertTrue(active)
        self.assertEqual(reason, "test stop")

    def test_the_paper_ledger_is_rebuilt_from_persisted_fills(self):
        """QB-171: a second process sees the first process's fill."""
        import scripts.run_execution as run_execution
        from src.domain.broker_models import ExecutionFill
        conn = sqlite3.connect(self.db)
        initialize_execution_schema(conn)
        fill = ExecutionFill(fill_id="f-1", order_id="o-1", broker_id="paper",
                             account_id="paper-account", instrument_id="i-aapl",
                             side=CanonicalOrderSide.BUY, quantity=10.0, price=100.0,
                             filled_at=AT, commission=1.0)
        args = SimpleNamespace(universe_limit=10, capital=100_000.0, commission_bps=2.0,
                               slippage_bps=5.0, account="paper-account", actor="t",
                               dry_run=True, broker="paper")
        with mock.patch("src.data_access.execution_repository.ExecutionRepository.fills_for",
                        return_value=[fill]):
            service = run_execution.build(conn, args)
        ledger = service._cli_context["ledger"]
        self.assertAlmostEqual(ledger.positions["i-aapl"].quantity, 10.0)
        self.assertEqual(service._cli_context["recovery"]["ledger_fills_replayed"], 1)
        self.assertLess(ledger.cash, 100_000.0)
        conn.close()


# ======================================================================
# G6: IBKR paper verification and gates
# ======================================================================

class TestPaperVerification(unittest.TestCase):

    def verify(self, info, account=MOCK_ACCOUNT, previous=None):
        return verify_paper_session(info, account, AT, previous=previous)

    def test_only_a_broker_reported_single_paper_account_verifies(self):
        good = {"accounts": [MOCK_ACCOUNT], "isPaper": True, "selectedAccount": MOCK_ACCOUNT}
        self.assertTrue(self.verify(good).verified)
        cases = [
            ({**good, "isPaper": False}, "did not report"),
            ({"accounts": [MOCK_ACCOUNT]}, "did not report"),
            ({**good, "isPaper": "true"}, "did not report"),
            ({**good, "accounts": [MOCK_ACCOUNT, "PAPERX2"]}, "exactly one"),
            ({**good, "accounts": ["ZZ9999999"], "selectedAccount": "ZZ9999999"}, "not the configured"),
            ({**good, "selectedAccount": "OTHER"}, "selected account"),
            (None, "missing"),
            ({"accounts": "x"}, "list of accounts"),
        ]
        for info, words in cases:
            result = self.verify(info)
            self.assertFalse(result.verified, info)
            self.assertIn(words, result.detail, info)

    def test_a_live_looking_account_is_refused_even_if_flagged_paper(self):
        result = verify_paper_session({"accounts": ["U0000001"], "isPaper": True}, "U0000001", AT)
        self.assertFalse(result.verified)
        self.assertIn("prefix", result.detail)

    def test_no_configured_account_and_an_account_change_refuse(self):
        self.assertFalse(verify_paper_session({"accounts": [MOCK_ACCOUNT], "isPaper": True},
                                              None, AT).verified)
        first = self.verify({"accounts": [MOCK_ACCOUNT], "isPaper": True})
        changed = verify_paper_session({"accounts": ["DU7777777"], "isPaper": True}, "DU7777777",
                                       AT, previous=first)
        self.assertFalse(changed.verified)

    def test_masking_never_shows_the_whole_id(self):
        self.assertNotIn(MOCK_ACCOUNT, mask_account(MOCK_ACCOUNT))
        self.assertEqual(mask_account(None), "(none)")
        self.assertNotIn(MOCK_ACCOUNT, str(IBKRConfig(account_id=MOCK_ACCOUNT).describe()))

    def test_the_gateway_refuses_a_session_the_broker_does_not_call_paper(self):
        for setup in (lambda t: setattr(t, "reports_paper", False),
                      lambda t: setattr(t, "reports_paper", None),
                      lambda t: t.extra_session_accounts.append("DU0000002")):
            stack = build_ibkr()
            setup(stack["transport"])
            result = stack["orchestrator"].execute(ibkr_request())
            self.assertFalse(result.accepted)
            self.assertEqual(stack["transport"].place_calls, 0)
            self.assertIs(result.order.reject_code, ExecutionRejectCode.ACCOUNT_DISABLED)

    def test_an_unknown_confirmation_is_never_answered_yes(self):
        stack = build_ibkr()
        stack["transport"].requires_confirmation = True
        with mock.patch.object(stack["transport"], "reply",
                               wraps=stack["transport"].reply) as reply:
            result = stack["orchestrator"].execute(ibkr_request())
        self.assertFalse(result.accepted)
        reply.assert_not_called()
        self.assertEqual(len(stack["gateway"].refused_confirmations), 1)

    def test_an_allow_listed_confirmation_is_answered(self):
        stack = build_ibkr()
        stack["transport"].requires_confirmation = True
        stack["gateway"].confirmable_message_ids = frozenset({"mock-outside-rth"})
        result = stack["orchestrator"].execute(ibkr_request())
        self.assertTrue(result.accepted, result.validation.explanation)

    def test_a_failure_after_sending_is_unknown_not_rejected(self):
        stack = build_ibkr()

        def reset_after_send(account_id, order):
            stack["transport"].place_calls += 1
            raise IBKRError(category=IBKRErrorCategory.CONNECTION_ERROR,
                            message="Connection aborted", endpoint="/iserver/account/orders",
                            context={"possibly_sent": True})
        stack["transport"].place_order = reset_after_send
        result = stack["orchestrator"].execute(ibkr_request())
        self.assertIs(result.order.state, ExecutionOrderState.UNKNOWN)

    def test_the_transport_marks_what_may_have_been_sent(self):
        from src.execution.adapters.ibkr.pacing import SharedPacingBudget
        from src.execution.adapters.ibkr.transport import ClientPortalTransport

        class Session:
            def __init__(self, behaviour):
                self.behaviour = behaviour

            def request(self, *args, **kwargs):
                if isinstance(self.behaviour, Exception):
                    raise self.behaviour
                return self.behaviour

        class ConnectionError(Exception):
            pass

        class Response:
            status_code = 502
            text = "bad gateway"

            def json(self):
                return {"error": "bad gateway"}

        cases = ((ConnectionError("('Connection aborted.', RemoteDisconnected())"), True),
                 (ConnectionError("Failed to establish a new connection: refused"), False),
                 (Response(), True))
        with tempfile.TemporaryDirectory() as folder:
            for behaviour, sent in cases:
                transport = ClientPortalTransport(IBKRConfig(enabled=True), session=Session(behaviour))
                transport._shared_budget = SharedPacingBudget("localhost", 5000, 50, directory=folder)
                with self.assertRaises(IBKRError) as caught:
                    transport.request("POST", "/iserver/account/X/orders", payload={})
                self.assertIs(caught.exception.context.get("possibly_sent"), sent, behaviour)

    def test_unparsable_numbers_raise(self):
        for name, value in (("IBKR_PORT", "5OO1"), ("IBKR_MAX_RETRIES", "five"),
                            ("IBKR_TIMEOUT_SECONDS", "fast"), ("IBKR_CAPTURE_PORT", "x")):
            with mock.patch.dict(os.environ, {name: value}):
                with self.assertRaises(IBKRConfigurationError, msg=name):
                    IBKRConfig.from_environment()

    def build_real(self, env, allow_paper_orders=True):
        import scripts.run_ibkr as run_ibkr
        from src.trading.scenarios import make_connection
        conn = make_connection()
        args = SimpleNamespace(mock=False, account=None, allow_paper_orders=allow_paper_orders,
                               actor="t", dry_run=True, instrument=None, symbol="AAPL")
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(run_ibkr, "ClientPortalTransport",
                                  lambda config: MockIBKRTransport(config, account_id=MOCK_ACCOUNT)):
            for key in ("IBKR_PAPER_ORDERING_ENABLED", "IBKR_ACCOUNT_ID"):
                if key not in env:
                    os.environ.pop(key, None)
            return run_ibkr.build(conn, args)

    def test_the_cli_flag_no_longer_opens_the_environment_gate(self):
        """QB-160: environment unset + flag set -> ordering stays closed on a real gateway."""
        stack = self.build_real({"IBKR_ENABLED": "true", "IBKR_ACCOUNT_ID": MOCK_ACCOUNT})
        self.assertFalse(stack["config"].ordering_enabled)
        self.assertFalse(stack["config"].can_submit_orders)
        both = self.build_real({"IBKR_ENABLED": "true", "IBKR_ACCOUNT_ID": MOCK_ACCOUNT,
                                "IBKR_PAPER_ORDERING_ENABLED": "true"})
        self.assertTrue(both["config"].can_submit_orders)

    def test_a_real_transport_without_an_account_registers_none(self):
        """QB-162: no mock account on the real transport."""
        stack = self.build_real({"IBKR_ENABLED": "true"})
        self.assertEqual(stack["account_id"], "")
        self.assertEqual(stack["orchestrator"].registry.get("ibkr").accounts, {})


# ======================================================================
# G7: order lifecycle
# ======================================================================

class TestLifecycle(unittest.TestCase):

    def test_a_cancel_waits_for_the_venue(self):
        """QB-158: acknowledged is CANCEL_REQUESTED, never CANCELLED."""
        stack = build_ibkr()
        service = ExecutionService(stack["orchestrator"])
        result = stack["orchestrator"].execute(ibkr_request())
        caller = Caller(name="t", permissions=(ExecutionPermission.PAPER_EXECUTION,))
        service.cancel(caller, "ibkr", result.order.order_id, AT)
        self.assertIs(result.order.state, ExecutionOrderState.CANCEL_REQUESTED)

    def unknown_order(self):
        stack = build_ibkr()
        result = stack["orchestrator"].execute(ibkr_request())
        stack["orchestrator"].machine.apply(result.order, ExecutionOrderState.UNKNOWN, at=AT,
                                            reason="test", strict=False)
        stack["gateway"].get_order = lambda lookup: None
        return stack, result.order

    def test_resolution_searches_executions_before_failing(self):
        """QB-167: found in executions -> FILLED, broker id attached."""
        stack, order = self.unknown_order()
        stack["gateway"].find_executions_by_client_id = lambda cid: ("ib-777", order.quantity)
        stack["orchestrator"].resolve_unknown_orders("ibkr", AT)
        self.assertIs(order.state, ExecutionOrderState.FILLED)
        self.assertEqual(order.broker_order_id, "ib-777")
        self.assertEqual(stack["gateway"]._broker_ids[order.order_id], "ib-777")

    def test_a_failed_execution_search_leaves_it_unknown(self):
        stack, order = self.unknown_order()

        def unreachable(cid):
            raise IBKRError(category=IBKRErrorCategory.CONNECTION_ERROR, message="down")
        stack["gateway"].find_executions_by_client_id = unreachable
        stack["orchestrator"].resolve_unknown_orders("ibkr", AT)
        self.assertIs(order.state, ExecutionOrderState.UNKNOWN)

    def test_no_record_anywhere_is_still_failed(self):
        stack, order = self.unknown_order()
        stack["gateway"].find_executions_by_client_id = lambda cid: None
        stack["orchestrator"].resolve_unknown_orders("ibkr", AT)
        self.assertIs(order.state, ExecutionOrderState.FAILED)

    def test_the_gateway_reads_client_ids_from_executions(self):
        stack = build_ibkr()
        stack["transport"].executions_log.append(
            {"execution_id": "ex-1", "order_ref": "cid-1", "orderId": "ib-9", "size": "4"})
        self.assertEqual(stack["gateway"].find_executions_by_client_id("cid-1"), ("ib-9", 4.0))
        self.assertIsNone(stack["gateway"].find_executions_by_client_id("cid-2"))

    def test_restore_keeps_open_orders_and_keys_beyond_the_limit(self):
        """QB-169."""
        from src.data_access.execution_repository import ExecutionRepository
        conn = sqlite3.connect(":memory:")
        initialize_execution_schema(conn)
        stack = build_ibkr()
        service = ExecutionService(stack["orchestrator"], ExecutionRepository(conn))
        caller = Caller(name="t", permissions=(ExecutionPermission.PAPER_EXECUTION,))
        result = service.submit(caller, ibkr_request())
        self.assertTrue(result.accepted, result.validation.explanation)
        fresh = build_ibkr()
        repository = ExecutionRepository(conn)
        with mock.patch.object(ExecutionRepository, "orders_for", return_value=[]):
            repository.restore(fresh["orchestrator"], broker_id="ibkr")
        self.assertIn(result.order.order_id, fresh["orchestrator"].orders)
        self.assertIn(result.order.idempotency_key, fresh["orchestrator"]._by_key)

    def test_a_cli_cannot_trade_an_account_the_loop_runner_holds(self):
        """QB-170: the CLI lease."""
        from src.trading import leases
        conn = sqlite3.connect(":memory:")
        loop = leases.acquire(conn, leases.lease_scope("ibkr", MOCK_ACCOUNT), "loop-runner-1", AT)
        cli = CliWriterLease(conn, "ibkr", MOCK_ACCOUNT, worker="cli")
        self.assertIn("operated by", cli.acquire(AT))
        leases.release(conn, loop, AT)
        self.assertIsNone(cli.acquire(AT))
        cli.release(AT)

    def test_an_equivalent_working_order_at_the_venue_refuses(self):
        view = SimpleNamespace(instrument_id=INSTRUMENT, side=CanonicalOrderSide.BUY,
                               quantity=10.0, broker_order_id="ib-1")
        order = SimpleNamespace(instrument_id=INSTRUMENT, side=CanonicalOrderSide.BUY,
                                quantity=10.0, broker_order_id=None)
        guard = venue_duplicate_guard(SimpleNamespace(get_open_orders=lambda a: [view]), "acct")
        self.assertIn("equivalent", guard(order, AT))
        order.quantity = 5.0
        self.assertIsNone(guard(order, AT))

        def down(account):
            raise IBKRError(category=IBKRErrorCategory.CONNECTION_ERROR, message="down")
        self.assertIn("cannot be ruled out", venue_duplicate_guard(
            SimpleNamespace(get_open_orders=down), "acct")(order, AT))

    def test_mock_history_is_detected_and_never_published(self):
        """QB-168 (refusal half)."""
        from scripts import db_publication as cli
        from src.data_access.execution_repository import ExecutionRepository
        from src.domain.broker_models import Broker
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "copy.db")
            conn = sqlite3.connect(path)
            initialize_execution_schema(conn)
            stack = build_ibkr()
            repository = ExecutionRepository(conn)
            repository.save_broker(Broker(broker_id="ibkr", name="mock", adapter="ibkr-gateway-v1/mock",
                                          environment=ExecutionEnvironment.PAPER))
            service = ExecutionService(stack["orchestrator"], repository)
            service.submit(Caller(name="t", permissions=(ExecutionPermission.PAPER_EXECUTION,)),
                           ibkr_request())
            self.assertIn("mock transport", mock_execution_history(conn))
            conn.close()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = cli.main(["publish", "--db", path, "--state", os.path.join(folder, "s.json"),
                                 "--store", "dir:" + folder, "--git-dir", folder])
            self.assertEqual(code, 3)
        self.assertIsNone(mock_execution_history(sqlite3.connect(":memory:")))


class TestReviewFindings(unittest.TestCase):
    """Fixes for the M02 independent review (findings 1, 2, 10, 14, 15)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db = file_db(self._tmp.name)

    def test_a_submission_cannot_be_backdated(self):
        """Finding 1: --as-of evaluates the session; it cannot time a submission."""
        import scripts.run_ibkr as run_ibkr
        code, out = run_script(run_ibkr, ["--db", self.db, "--mock", "--submit", "--as-of",
                                          "2026-09-01T10:05:00", "--decision-id", "d"])
        self.assertEqual(code, 2, out[-300:])
        self.assertIn("--as-of cannot be combined with --submit", out)

    def test_mock_history_survives_a_rewritten_broker_row(self):
        """Finding 2: the orders themselves carry the mock marker."""
        from src.data_access.execution_repository import ExecutionRepository
        from src.domain.broker_models import Broker
        conn = sqlite3.connect(":memory:")
        initialize_execution_schema(conn)
        stack = build_ibkr()
        repository = ExecutionRepository(conn)
        ExecutionService(stack["orchestrator"], repository).submit(
            Caller(name="t", permissions=(ExecutionPermission.PAPER_EXECUTION,)), ibkr_request())
        repository.save_broker(Broker(broker_id="ibkr", name="real", adapter="ibkr-gateway-v1/client_portal",
                                      environment=ExecutionEnvironment.PAPER))
        self.assertIn("mock broker order ids", mock_execution_history(conn))

    def test_a_schema_error_is_not_a_clean_book(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE brokers (broker_id TEXT)")          # no adapter column
        conn.execute("CREATE TABLE execution_orders (order_id TEXT)")  # no broker columns
        with self.assertRaises(sqlite3.OperationalError):
            mock_execution_history(conn)

    def test_a_real_loop_stack_refuses_mock_history_before_restoring_anything(self):
        """Finding 2: a hard refusal; nothing restored, resolved or saved."""
        from src.data_access.execution_repository import ExecutionRepository
        from src.domain.broker_models import Broker
        from src.trading import stack as stack_module
        from src.trading.scenarios import make_connection
        conn = make_connection()
        repository = ExecutionRepository(conn)
        repository.save_broker(Broker(broker_id="ibkr", name="mock", adapter="ibkr-gateway-v1/mock",
                                      environment=ExecutionEnvironment.PAPER))
        ExecutionService(build_ibkr()["orchestrator"], repository).submit(
            Caller(name="t", permissions=(ExecutionPermission.PAPER_EXECUTION,)), ibkr_request())
        before = conn.execute("SELECT adapter FROM brokers").fetchall()
        with mock.patch.dict(os.environ, {"IBKR_ENABLED": "true", "IBKR_ACCOUNT_ID": MOCK_ACCOUNT}), \
                mock.patch.object(stack_module, "ClientPortalTransport",
                                  lambda config: MockIBKRTransport(config, account_id=MOCK_ACCOUNT)):
            with self.assertRaises(stack_module.MockHistoryRefused):
                stack_module.build_stack(conn, actor="t", mock=False, persist=True)
        self.assertEqual(conn.execute("SELECT adapter FROM brokers").fetchall(), before)

    def test_accepting_broker_positions_needs_a_real_run(self):
        """Finding 10."""
        import scripts.run_trading_loop as loop_cli
        code, out = run_script(loop_cli, ["--db", self.db, "--accept-broker-positions",
                                          "--reason", "baseline"])
        self.assertEqual(code, 2, out[-300:])
        self.assertIn("--no-dry-run", out)

    def test_the_explicit_flag_admits_only_the_canonical_databases(self):
        """Finding 14: --allow-protected-db does not open the capture store, the ledger or recovery."""
        from src.safety import protected_paths as P
        args = SimpleNamespace(allow_protected_db=True)
        allowed = P.allow_from_args(args)
        self.assertEqual(set(allowed), {"canonical_db", "corpus_v2"})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(P.HERMETIC_ENV, None)
            for parts in (("data", "capture", "c.db"), ("docs", "recovery", "r.db"),
                          ("research", "protected_tests", "l.jsonl")):
                with self.assertRaises(P.ProtectedPathError):
                    P.guard_path(os.path.join(self._tmp.name, *parts), allow_protected=allowed)
            self.assertTrue(P.guard_path(os.path.join(self._tmp.name, "MarketLensRecovery", "x.db"),
                                         allow_protected=P.allow_from_args(args, P.RESEARCH_CATEGORIES)))

    def test_a_pacing_file_error_refuses_without_sending(self):
        """Finding 15."""
        from src.execution.adapters.ibkr.pacing import PacingRefused, SharedPacingBudget
        budget = SharedPacingBudget("localhost", 5000, 5, directory=self._tmp.name)
        with mock.patch("src.execution.adapters.ibkr.pacing.os.replace", side_effect=OSError("locked")):
            with self.assertRaises(PacingRefused):
                budget.acquire()


if __name__ == "__main__":
    unittest.main(verbosity=2)
