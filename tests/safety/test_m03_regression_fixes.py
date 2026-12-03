"""
tests/safety/test_m03_regression_fixes.py
-------------------------------------------
Mission M03, Phase 0: the M02 regressions found by the first full hermetic
regression run, and proof that each fix keeps the M02 guard AT LEAST AS
STRICT as before (Section 3.9 of the M03 brief).

  * IBKR gateway: a transport failure while verifying the paper account is
    still refused before the venue, and now reports its real cause
    (RATE_LIMITED / BROKER_DISCONNECTED) instead of ACCOUNT_DISABLED.
  * TD-29/30 verifier: the hermetic ledger refusal is restated with the
    standard library only (the verifier must import nothing from `src`);
    it classifies every sample path exactly as src.safety.protected_paths.

Hermetic: no network, no broker, no protected path is opened.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.domain.broker_models import ExecutionOrderState, ExecutionRejectCode  # noqa: E402
from src.research import td29_td30_verifier as ver  # noqa: E402
from src.safety import protected_paths as pp  # noqa: E402
from tests.execution.ibkr.helpers import build_ibkr, submit  # noqa: E402


class TestGatewayVerificationTransportFailure(unittest.TestCase):

    def setUp(self):
        self.stack = build_ibkr()
        self.transport = self.stack["transport"]

    def _refused_before_venue(self, outcome, before):
        self.assertIsNotNone(outcome.order)
        self.assertIs(outcome.order.state, ExecutionOrderState.REJECTED)
        self.assertIsNone(outcome.order.broker_order_id)
        self.assertEqual(self.transport.place_calls, before, "an order reached the venue")

    def test_rate_limited_verification_is_refused_and_reported_as_rate_limited(self):
        before = self.transport.place_calls
        self.transport.rate_limited = True
        outcome = submit(self.stack, intent_id="int-m03-rate")
        self._refused_before_venue(outcome, before)
        self.assertIs(outcome.order.reject_code, ExecutionRejectCode.RATE_LIMITED)
        self.assertIn("was not sent", outcome.order.reject_detail)

    def test_lost_authentication_is_refused_and_reported_as_disconnected(self):
        before = self.transport.place_calls
        self.transport.authenticated = False
        outcome = submit(self.stack, intent_id="int-m03-auth")
        self._refused_before_venue(outcome, before)
        self.assertIs(outcome.order.reject_code, ExecutionRejectCode.BROKER_DISCONNECTED)

    def test_a_verification_that_answers_not_paper_is_still_account_disabled(self):
        """The M02 refusal for a non-paper answer is unchanged."""
        before = self.transport.place_calls
        self.transport.reports_paper = False
        outcome = submit(self.stack, intent_id="int-m03-live")
        self._refused_before_venue(outcome, before)
        self.assertIs(outcome.order.reject_code, ExecutionRejectCode.ACCOUNT_DISABLED)

    def test_a_healthy_session_still_submits(self):
        outcome = submit(self.stack, intent_id="int-m03-ok")
        self.assertIsNotNone(outcome.order)
        self.assertIsNotNone(outcome.order.broker_order_id)


class TestVerifierLedgerGuardParity(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="m03_parity_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def samples(self):
        base = self.dir
        rel = [("data", "marketlens.db"), ("data", "marketlens.db-wal"), ("data", "marketlens.db-shm"),
               ("data", "marketlens_corpus_v2.db"), ("data", "MARKETLENS.DB"),
               ("data", "capture", "capture.db"), ("research", "protected_tests", "ledger.jsonl"),
               ("Research", "Protected_Tests", "x.jsonl"), ("docs", "recovery", "m.json"),
               ("MarketLensRecovery", "a.db"), ("x", "MarketLensBackup_2026", "b.db"),
               ("data", "other.db"), ("data", "archives", "articles_2026-01.jsonl.gz"),
               ("research", "ledger.jsonl"), ("docs", "x.md"), ("synthetic_ledger.jsonl",),
               ("capture", "data", "x.db"), ("protected_tests", "research", "y.jsonl")]
        paths = [os.path.join(base, *parts) for parts in rel]
        paths += [os.path.join(*parts) for parts in rel]          # relative to the cwd
        return paths

    def test_the_mirror_classifies_exactly_like_the_shared_guard(self):
        for path in self.samples():
            self.assertEqual(ver._protected_category(path), pp.protected_category(path), path)

    def test_hermetic_flag_refuses_a_protected_ledger_without_opening_it(self):
        protected = os.path.join(self.dir, "research", "protected_tests", "ledger.jsonl")
        with mock.patch.dict(os.environ, {"MARKETLENS_TEST_HERMETIC": "1"}):
            with self.assertRaises(SystemExit) as raised:
                ver.ledger_window(protected)      # the file does not exist: opening would raise OSError
        self.assertEqual(raised.exception.code, 2)

    def test_a_synthetic_ledger_is_still_read_under_the_hermetic_flag(self):
        path = os.path.join(self.dir, "synthetic_ledger.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"test_id": ver.PROTECTED_TEST_ID,
                                     "protected_window": ["2026-01-01T00:00:00+00:00",
                                                          "2026-02-01T00:00:00+00:00"]}) + "\n")
        with mock.patch.dict(os.environ, {"MARKETLENS_TEST_HERMETIC": "1"}):
            window = ver.ledger_window(path)
        self.assertEqual(window[0].isoformat(), "2026-01-01T00:00:00+00:00")

    def test_the_verifier_imports_nothing_from_src(self):
        import ast
        tree = ast.parse(open(ver.__file__, encoding="utf-8").read())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.add(node.module or "")
        self.assertFalse([n for n in names if n.startswith("src")], names)


if __name__ == "__main__":
    unittest.main()
