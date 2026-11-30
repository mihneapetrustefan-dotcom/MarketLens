"""
tests/safety/test_loss_limit.py
---------------------------------------
The automatic, durable, fail-closed loss limit (Mission M02, G11).
In-memory or temporary SQLite only; no broker; equity is supplied.
"""

import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.abspath(ROOT))

from src.domain.broker_models import CanonicalOrderSide, ExecutionEnvironment  # noqa: E402
from src.domain.trading_loop_models import TradingMode  # noqa: E402
from src.execution import loss_limit as LL  # noqa: E402
from src.execution.safety_factory import build_execution_safety  # noqa: E402
from src.trading.mode import TradingModeStore  # noqa: E402

MONDAY = datetime(2026, 9, 7, 14, 0, tzinfo=timezone.utc)      # a Monday


def paper(conn):
    TradingModeStore(conn).set_mode(TradingMode.PAPER, actor="t", reason="fixture", at=MONDAY)
    return conn


def order(side="buy", quantity=10.0, instrument="i-a"):
    return SimpleNamespace(instrument_id=instrument, quantity=quantity,
                           side=CanonicalOrderSide(side))


class TestTrips(unittest.TestCase):

    def setUp(self):
        self.conn = paper(sqlite3.connect(":memory:"))
        self.limit = LL.LossLimit(self.conn, "acct-1")

    def test_a_daily_breach_trips_and_blocks_the_next_submission(self):
        self.assertEqual(self.limit.evaluate(MONDAY, 100_000.0, apply=True).state, LL.OK)
        verdict = self.limit.evaluate(MONDAY + timedelta(hours=1), 97_900.0, apply=True)
        self.assertEqual(verdict.state, LL.TRIPPED)
        self.assertIn(LL.REASON_DAILY, verdict.reason)
        active, reason = TradingModeStore(self.conn).kill_switch()
        self.assertTrue(active)
        self.assertTrue(reason.startswith(LL.REASON_DAILY))
        safety = build_execution_safety(self.conn, "t", clock=lambda: MONDAY,
                                        extra_gate=LL.durable_gate(self.limit))
        self.assertFalse(safety.check(ExecutionEnvironment.PAPER).permitted)
        # A recovered equity does not clear it: never automatic.
        self.assertEqual(self.limit.evaluate(MONDAY + timedelta(hours=2), 120_000.0,
                                             apply=True).state, LL.TRIPPED)

    def test_the_weekly_limit_is_checked_separately(self):
        self.limit.evaluate(MONDAY, 100_000.0, apply=True)
        tuesday = MONDAY + timedelta(days=1)
        self.assertEqual(self.limit.evaluate(tuesday, 96_500.0, apply=True).state, LL.OK)
        wednesday = MONDAY + timedelta(days=2)
        verdict = self.limit.evaluate(wednesday, 95_000.0, apply=True)
        self.assertEqual(verdict.state, LL.TRIPPED)
        self.assertIn(LL.REASON_WEEKLY, verdict.reason)

    def test_a_new_week_has_a_new_baseline(self):
        self.limit.evaluate(MONDAY, 100_000.0, apply=True)
        next_monday = MONDAY + timedelta(days=7)
        self.assertEqual(self.limit.evaluate(next_monday, 94_000.0, apply=True).state, LL.OK)

    def test_a_dry_run_reports_and_writes_nothing(self):
        conn = sqlite3.connect(":memory:")
        limit = LL.LossLimit(conn, "acct-1")
        self.assertEqual(limit.evaluate(MONDAY, 100_000.0, apply=False).state, LL.UNMEASURABLE)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0], 0)

    def test_a_dry_run_breach_is_reported_but_not_recorded(self):
        self.limit.evaluate(MONDAY, 100_000.0, apply=True)
        verdict = self.limit.evaluate(MONDAY + timedelta(hours=1), 90_000.0, apply=False)
        self.assertEqual(verdict.state, LL.TRIPPED)
        self.assertIsNone(self.limit.active_trip())
        self.assertFalse(TradingModeStore(self.conn).kill_switch()[0])


class TestFailClosed(unittest.TestCase):

    def setUp(self):
        self.conn = paper(sqlite3.connect(":memory:"))
        self.limit = LL.LossLimit(self.conn, "acct-1")

    def guard(self, equity, held):
        return LL.exposure_guard(self.limit, lambda now: equity, lambda instrument: held, apply=True)

    def test_unmeasurable_loss_refuses_increases_and_allows_reductions(self):
        no_equity = self.guard(None, 20.0)
        self.assertIn("unmeasurable", no_equity(order("buy"), MONDAY))
        self.assertIsNone(no_equity(order("sell", 10.0), MONDAY))           # 20 -> 10: a reduction
        self.assertIn("unmeasurable", no_equity(order("sell", 50.0), MONDAY))  # 20 -> -30: larger
        self.assertIn("unmeasurable", self.guard(None, 0.0)(order("sell"), MONDAY))

    def test_an_unknown_order_makes_the_loss_unmeasurable(self):
        self.conn.execute("CREATE TABLE execution_orders (order_id TEXT, account_id TEXT, state TEXT)")
        self.conn.execute("INSERT INTO execution_orders VALUES ('o1', 'acct-1', 'unknown')")
        verdict = self.limit.evaluate(MONDAY, 100_000.0, apply=True)
        self.assertEqual(verdict.state, LL.UNMEASURABLE)
        self.assertIn("UNKNOWN", verdict.reason)

    def test_a_measurable_breach_trips_even_with_an_unknown_order(self):
        """Review finding 7: an UNKNOWN order does not hide a measured breach."""
        self.limit.evaluate(MONDAY, 100_000.0, apply=True)
        self.conn.execute("CREATE TABLE execution_orders (order_id TEXT, account_id TEXT, state TEXT)")
        self.conn.execute("INSERT INTO execution_orders VALUES ('o1', 'acct-1', 'unknown')")
        verdict = self.limit.evaluate(MONDAY + timedelta(hours=1), 97_000.0, apply=True)
        self.assertEqual(verdict.state, LL.TRIPPED)

    def test_an_equal_magnitude_flip_is_an_increase(self):
        """Review finding 7: +50 -> -50 opens a new short."""
        guard = self.guard(None, 50.0)
        self.assertIn("unmeasurable", guard(order("sell", 100.0), MONDAY))

    def test_a_tripped_limit_refuses_reductions_too(self):
        self.limit.evaluate(MONDAY, 100_000.0, apply=True)
        self.limit.evaluate(MONDAY + timedelta(hours=1), 50_000.0, apply=True)
        refusal = self.guard(50_000.0, 20.0)(order("sell", 10.0), MONDAY + timedelta(hours=2))
        self.assertIn(LL.REASON_DAILY, refusal)

    def test_a_guard_that_cannot_read_the_position_refuses(self):
        def broken(instrument):
            raise RuntimeError("venue down")
        guard = LL.exposure_guard(self.limit, lambda now: None, broken, apply=True)
        self.assertIsNotNone(guard(order("sell"), MONDAY))


class TestDurabilityAndRelease(unittest.TestCase):

    def test_the_trip_survives_a_restart_and_only_an_explicit_release_clears_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "copy.db")
            conn = paper(sqlite3.connect(path))
            limit = LL.LossLimit(conn, "acct-1")
            limit.evaluate(MONDAY, 100_000.0, apply=True)
            limit.evaluate(MONDAY + timedelta(hours=1), 97_000.0, apply=True)
            conn.close()

            restarted = sqlite3.connect(path)
            again = LL.LossLimit(restarted, "acct-1")
            self.assertIsNotNone(again.active_trip())
            with self.assertRaises(ValueError):
                again.release(actor="op", reason="  ", at=MONDAY + timedelta(hours=2))
            self.assertTrue(again.release(actor="op", reason="reviewed the loss",
                                          at=MONDAY + timedelta(hours=2)))
            self.assertIsNone(again.active_trip())
            self.assertFalse(TradingModeStore(restarted).kill_switch()[0])
            events = [r[0] for r in restarted.execute(
                "SELECT event FROM loss_limit_events ORDER BY occurred_at")]
            self.assertEqual(events, ["trip", "release"])
            self.assertFalse(again.release(actor="op", reason="again", at=MONDAY + timedelta(hours=3)))
            restarted.close()

    def test_a_release_does_not_release_an_operator_kill_switch(self):
        conn = paper(sqlite3.connect(":memory:"))
        limit = LL.LossLimit(conn, "acct-1")
        limit.evaluate(MONDAY, 100_000.0, apply=True)
        limit.evaluate(MONDAY + timedelta(hours=1), 90_000.0, apply=True)
        TradingModeStore(conn).activate_kill_switch(actor="op", reason="manual stop",
                                                    at=MONDAY + timedelta(hours=1))
        limit.release(actor="op", reason="loss reviewed", at=MONDAY + timedelta(hours=2))
        self.assertTrue(TradingModeStore(conn).kill_switch()[0])

    def test_release_all_releases_every_tripped_account(self):
        conn = paper(sqlite3.connect(":memory:"))
        for account in ("a-1", "a-2"):
            limit = LL.LossLimit(conn, account)
            limit.evaluate(MONDAY, 100_000.0, apply=True)
            limit.evaluate(MONDAY + timedelta(hours=1), 90_000.0, apply=True)
        released = LL.release_all(conn, actor="op", reason="reviewed", at=MONDAY + timedelta(hours=2))
        self.assertEqual(sorted(released), ["a-1", "a-2"])
        with self.assertRaises(ValueError):
            LL.release_all(conn, actor="op", reason="", at=MONDAY)

    def test_the_limits_are_the_owner_defaults(self):
        self.assertEqual((LL.DAILY_LOSS_LIMIT, LL.WEEKLY_LOSS_LIMIT), (0.02, 0.05))
        self.assertEqual(LL.week_start(MONDAY + timedelta(days=3)).weekday(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
