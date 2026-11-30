"""
tests/scripts/test_run_execution_risk_verdict.py
---------------------------------------------------
`risk_verdict_for` exists twice: scripts/run_ibkr.py and
scripts/run_execution.py. The first was fixed so that an APPROVED risk
decision which approved NO position change authorises nothing; the second
copy was missed and still approved any instrument (found 2026-11-12).

These tests hold the two copies to one rule. Nothing here connects to a
broker or opens a database: the decision repository is a test double.
"""

import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import scripts.run_execution as run_execution  # noqa: E402
import scripts.run_ibkr as run_ibkr  # noqa: E402
import src.data_access.portfolio_repository as repository_module  # noqa: E402
from src.domain.portfolio_models import RiskDecisionState  # noqa: E402
from tests.scripts.test_run_ibkr_risk_verdict import _change, _Connection, _decision, _Repository  # noqa: E402


def verdict(module, decision, instrument_id, decision_id="risk-test-1"):
    original = repository_module.PortfolioRepository
    repository_module.PortfolioRepository = lambda conn: _Repository(decision)
    try:
        return module.risk_verdict_for(_Connection(), SimpleNamespace(decision_id=decision_id), instrument_id)
    finally:
        repository_module.PortfolioRepository = original


class TestExecutionCliRiskVerdict(unittest.TestCase):
    def test_approved_decision_with_no_changes_authorises_nothing(self):
        decision = _decision(RiskDecisionState.APPROVED, changes=(),
                             summary="no changes proposed; current state is within all limits")
        approved, detail = verdict(run_execution, decision, "i-aapl")
        self.assertIsNone(approved)                                   # was True before the fix
        self.assertIn("authorises no instrument", detail)
        self.assertIn("no changes proposed", detail)

    def test_covered_instrument_is_approved_and_uncovered_is_refused_by_name(self):
        decision = _decision(RiskDecisionState.APPROVED, changes=(_change("i-aapl"),))
        self.assertIs(verdict(run_execution, decision, "i-aapl")[0], True)
        approved, detail = verdict(run_execution, decision, "i-msft")
        self.assertIsNone(approved)
        self.assertIn("says nothing about i-msft", detail)

    def test_rejected_missing_or_absent_decision_is_never_approval(self):
        rejected = _decision(RiskDecisionState.REJECTED, changes=(_change("i-aapl"),))
        self.assertIsNone(verdict(run_execution, rejected, "i-aapl")[0])
        self.assertIsNone(verdict(run_execution, None, "i-aapl")[0])
        self.assertIsNone(verdict(run_execution, rejected, "i-aapl", decision_id=None)[0])


class TestBothClisApplyOneRule(unittest.TestCase):
    def test_the_two_copies_agree_on_every_case(self):
        cases = []
        for state in RiskDecisionState:
            for changes in ((), (_change("i-aapl"),), (_change("i-aapl"), _change("i-msft"))):
                for instrument in ("i-aapl", "i-msft", "i-other"):
                    cases.append((state, changes, instrument))
        self.assertGreater(len(cases), 20)
        for state, changes, instrument in cases:
            with self.subTest(state=state.value, changes=len(changes), instrument=instrument):
                decision = _decision(state, changes=changes, summary="s")
                first = verdict(run_ibkr, decision, instrument)
                second = verdict(run_execution, decision, instrument)
                self.assertEqual(first[0], second[0])
                if first[0] is True:                                  # approval only for a covered instrument
                    self.assertIn(instrument, {c.instrument_id for c in changes})
                    self.assertTrue(changes)


if __name__ == "__main__":
    unittest.main()
