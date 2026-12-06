"""
tests/safety/test_m08_versions.py
-----------------------------------
M08 (A3). Owner decisions O-M07-3 and O-M07-4:

* the trading-loop eligibility gate is versioned `elig-v2` (the M07 4A
  semantics: protected-predictor models refused in every session type, fail
  closed when the check cannot be read); `elig-v1` names the pre-M07 gate and is
  recorded for provenance only;
* every eligibility verdict carries its gate version: on the verdict object,
  in its `as_dict()`, and in the `signal_eligibility.gate_version` column
  (additive, nullable; rows written before M08 keep NULL);
* NO behavioural change: a protected-predictor model is still ineligible in
  every session type, whatever label the policy object carries;
* the version-comparison report is `version-comparison-v4` (v3 + the M07
  `model_identity` section).

Synthetic in-memory fixtures only; no real data is read.
"""
import os
import sqlite3
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.version_comparison_report as vcr  # noqa: E402
from src.data_access.trading_loop_schema import initialize_trading_loop_schema  # noqa: E402
from src.domain import trading_loop_models as tlm  # noqa: E402
from src.domain.trading_loop_models import EligibilityCode  # noqa: E402
from src.trading.eligibility import (  # noqa: E402
    EligibilityContext, EligibilityGate, EligibilityPolicy,
)
from src.trading.repository import TradingLoopRepository  # noqa: E402
from src.trading.scenarios import NOW, a_live_signal  # noqa: E402

LEGACY = "tm-fixture-1"          # the model of `a_live_signal()`


def context(**kwargs):
    return EligibilityContext(as_of=NOW, prices={"i-aapl": 100.0}, price_ages_days={"i-aapl": 0.5}, **kwargs)


class TestGateVersionRegistry(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(tlm.ELIGIBILITY_GATE_VERSION, "elig-v2")
        self.assertEqual(tlm.ELIGIBILITY_GATE_VERSION_V1, "elig-v1")
        self.assertEqual(sorted(tlm.ELIGIBILITY_GATE_VERSIONS), ["elig-v1", "elig-v2"])
        self.assertIn("provenance only", tlm.ELIGIBILITY_GATE_VERSIONS["elig-v1"])
        self.assertIn("protected-predictor", tlm.ELIGIBILITY_GATE_VERSIONS["elig-v2"])

    def test_the_default_policy_is_elig_v2(self):
        self.assertEqual(EligibilityPolicy().version, "elig-v2")
        self.assertEqual(EligibilityPolicy().as_dict()["version"], "elig-v2")

    def test_a_verdict_defaults_to_the_current_gate_version(self):
        verdict = tlm.SignalEligibility(cycle_id="c", signal_id="s", instrument_id="i",
                                        code=EligibilityCode.ELIGIBLE, evaluated_at=NOW)
        self.assertEqual(verdict.gate_version, "elig-v2")
        self.assertEqual(verdict.as_dict()["gate_version"], "elig-v2")


class TestNoBehaviouralChange(unittest.TestCase):
    """The M07 refusal holds under elig-v2, and every verdict names elig-v2."""

    def test_protected_model_refused_in_every_session_type(self):
        for experimental in (False, True):
            gate = EligibilityGate(EligibilityPolicy(allow_experimental_models=experimental))
            verdict = gate.evaluate(a_live_signal(), "cyc-1", context(protected_predictor_models={LEGACY}))
            self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)
            self.assertFalse(verdict.is_eligible)
            self.assertEqual(verdict.gate_version, "elig-v2")

    def test_a_policy_labelled_v1_does_not_restore_v1_semantics(self):
        gate = EligibilityGate(EligibilityPolicy(version="elig-v1", allow_experimental_models=True))
        verdict = gate.evaluate(a_live_signal(), "cyc-1", context(protected_predictor_models={LEGACY}))
        self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)
        self.assertEqual(verdict.gate_version, "elig-v2")       # the code's semantics, not the label

    def test_fail_closed_still_holds(self):
        gate = EligibilityGate(EligibilityPolicy(allow_experimental_models=True))
        verdict = gate.evaluate(a_live_signal(), "cyc-1", context(protected_predictor_check_failed=True))
        self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)
        self.assertEqual(verdict.gate_version, "elig-v2")

    def test_every_verdict_code_carries_the_version(self):
        gate = EligibilityGate(EligibilityPolicy(allow_experimental_models=True))
        eligible = gate.evaluate(a_live_signal(with_model=False), "cyc-1", context())
        self.assertIs(eligible.code, EligibilityCode.ELIGIBLE)
        self.assertEqual(eligible.gate_version, "elig-v2")
        strict = EligibilityGate(EligibilityPolicy()).evaluate(a_live_signal(), "cyc-1", context())
        self.assertIs(strict.code, EligibilityCode.MODEL_NOT_DEPLOYABLE)
        self.assertEqual(strict.gate_version, "elig-v2")


class TestTheVersionIsRecorded(unittest.TestCase):
    def _verdict(self):
        gate = EligibilityGate(EligibilityPolicy(allow_experimental_models=True))
        return gate.evaluate(a_live_signal(), "cyc-1", context(protected_predictor_models={LEGACY}))

    def test_the_row_carries_the_gate_version(self):
        conn = sqlite3.connect(":memory:")
        initialize_trading_loop_schema(conn)
        TradingLoopRepository(conn).save_eligibility([self._verdict()])
        rows = conn.execute("SELECT code, gate_version FROM signal_eligibility").fetchall()
        self.assertEqual(rows, [("model_protected_predictor", "elig-v2")])

    def test_a_rewrite_of_the_same_verdict_updates_the_version(self):
        conn = sqlite3.connect(":memory:")
        initialize_trading_loop_schema(conn)
        repo = TradingLoopRepository(conn)
        verdict = self._verdict()
        repo.save_eligibility([verdict])
        repo.save_eligibility([verdict])
        self.assertEqual(conn.execute("SELECT COUNT(*), MAX(gate_version) FROM signal_eligibility").fetchone(),
                         (1, "elig-v2"))

    def test_an_older_table_gains_the_column_and_keeps_its_rows(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("""
            CREATE TABLE signal_eligibility (
                cycle_id TEXT NOT NULL, signal_id TEXT NOT NULL, method_version TEXT NOT NULL,
                instrument_id TEXT NOT NULL DEFAULT '', code TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
                checks_performed INTEGER NOT NULL DEFAULT 0, trained_model_id TEXT, model_status TEXT,
                strategy_id TEXT, experimental INTEGER NOT NULL DEFAULT 1, evaluated_at TEXT NOT NULL,
                PRIMARY KEY (cycle_id, signal_id, method_version))""")
        conn.execute("INSERT INTO signal_eligibility (cycle_id, signal_id, method_version, code, evaluated_at) "
                     "VALUES ('old', 's-old', 'phase25-v1', 'eligible', '2026-11-30T00:00:00+00:00')")
        initialize_trading_loop_schema(conn)
        initialize_trading_loop_schema(conn)                    # idempotent
        columns = [row[1] for row in conn.execute("PRAGMA table_info(signal_eligibility)")]
        self.assertEqual(columns.count("gate_version"), 1)
        self.assertEqual(conn.execute("SELECT gate_version FROM signal_eligibility WHERE cycle_id = 'old'")
                         .fetchone(), (None,))                  # never back-filled
        TradingLoopRepository(conn).save_eligibility([self._verdict()])
        self.assertEqual(conn.execute("SELECT gate_version FROM signal_eligibility WHERE cycle_id = 'cyc-1'")
                         .fetchone(), ("elig-v2",))


class TestReportVersion(unittest.TestCase):
    def test_version_comparison_is_v4_with_the_model_identity_section(self):
        self.assertEqual(vcr.REPORT_VERSION, "version-comparison-v4")
        self.assertIn("model_identity", [section[0] for section in vcr.SECTIONS])


if __name__ == "__main__":
    unittest.main()
