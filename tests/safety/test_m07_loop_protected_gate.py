"""
tests/safety/test_m07_loop_protected_gate.py
----------------------------------------------
M07 (4A, owner decision O-M06-12): the trading loop's eligibility gate refuses
a signal whose model's STORED feature list contains a protected predictor
(`PROTECTED_PREDICTORS`) in EVERY session type -- including an experimental
session with `allow_experimental_models` -- with a named reason that is
counted. The check comes before the experimental test; no other gate
condition, and no order, sizing or broker code, changes.

Synthetic disposable databases and in-memory fixtures only. The protected
predictor appears only as a NAME on synthetic values; no real data is read.
"""
import ast
import json
import os
import re
import sqlite3
import sys
import tempfile
import types
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.train_models as train  # noqa: E402
from src.domain.trading_loop_models import EligibilityCode  # noqa: E402
from src.modeling import selection  # noqa: E402
from src.trading.eligibility import (  # noqa: E402
    EligibilityContext, EligibilityGate, EligibilityPolicy, summarize,
)
from src.trading.scenarios import NOW, a_live_signal  # noqa: E402
from tests.safety.test_m06_feature_policy import PREDICTOR, add_protected_predictor, run  # noqa: E402
from tests.scripts.test_train_models import seed  # noqa: E402

LEGACY = "tm-fixture-1"          # the model of `a_live_signal()`


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def context(**kwargs):
    return EligibilityContext(as_of=NOW, prices={"i-aapl": 100.0}, price_ages_days={"i-aapl": 0.5}, **kwargs)


def gate(experimental):
    return EligibilityGate(EligibilityPolicy(allow_experimental_models=experimental))


class TestTheGateRefusesAProtectedPredictorModel(unittest.TestCase):
    def test_refused_in_a_normal_session(self):
        verdict = gate(False).evaluate(a_live_signal(), "cyc-1", context(protected_predictor_models={LEGACY}))
        self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)
        self.assertFalse(verdict.is_eligible)
        self.assertIn("protected predictor", verdict.detail)
        self.assertIn("every session type", verdict.detail)

    def test_refused_in_an_experimental_session(self):
        verdict = gate(True).evaluate(a_live_signal(), "cyc-1", context(protected_predictor_models={LEGACY}))
        self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)
        self.assertFalse(verdict.is_eligible)
        self.assertTrue(verdict.experimental)                 # the label still travels on the row

    def test_refused_even_if_the_model_reads_deployable(self):
        ctx = context(protected_predictor_models={LEGACY}, model_deployable={LEGACY: True},
                      model_status={LEGACY: "active"})
        for experimental in (False, True):
            verdict = gate(experimental).evaluate(a_live_signal(), "cyc-1", ctx)
            self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)

    def test_the_refusal_comes_before_the_experimental_test(self):
        # In a strict session an unpromoted protected model would also fail the experimental
        # test; the named reason must be the protected one, at the same check count.
        protected = gate(False).evaluate(a_live_signal(), "cyc-1", context(protected_predictor_models={LEGACY}))
        unpromoted = gate(False).evaluate(a_live_signal(), "cyc-1", context())
        self.assertIs(unpromoted.code, EligibilityCode.MODEL_NOT_DEPLOYABLE)
        self.assertEqual(protected.checks_performed, unpromoted.checks_performed)

    def test_the_refusal_is_named_and_counted(self):
        signals = [a_live_signal(signal_id="s1"), a_live_signal(signal_id="s2")]
        verdicts = gate(True).evaluate_all(signals, "cyc-1", context(protected_predictor_models={LEGACY}))
        summary = summarize(verdicts)
        self.assertEqual(summary["by_code"], {"model_protected_predictor": 2})
        self.assertEqual(summary["eligible"], 0)
        self.assertEqual(len(verdicts), 2)                    # every signal still gets one verdict

    def test_a_signal_without_a_model_is_unaffected(self):
        ctx = context(protected_predictor_models={LEGACY})
        verdict = gate(True).evaluate(a_live_signal(with_model=False), "cyc-1", ctx)
        self.assertIs(verdict.code, EligibilityCode.ELIGIBLE)

    def _with_contributions(self, *contributions):
        from src.domain.signal_models import ModelContribution
        signal = a_live_signal(with_model=False)
        for index, (model_id, weight, abstains) in enumerate(contributions):
            signal.contributions.append(ModelContribution(
                prediction_id=f"pred-{index}", trained_model_id=model_id,
                model_qualified_id=f"ridge_abnormal_return:{'v1' if model_id == LEGACY else 'v1-fp2'}",
                predicted_value=None if abstains else 0.02, confidence=0.75, weight=weight,
                is_abstention=abstains))
        return signal

    def test_a_protected_model_cannot_hide_behind_an_equal_clean_one(self):
        # review F1: model_of() keeps the FIRST of equally weighted contributions
        signal = self._with_contributions(("tm-clean-fp2", 1.0, False), (LEGACY, 1.0, False))
        verdict = gate(True).evaluate(signal, "cyc-1", context(protected_predictor_models={LEGACY}))
        self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)
        self.assertIn(LEGACY, verdict.detail)

    def test_a_lighter_or_abstaining_protected_contribution_is_refused(self):
        for second in ((LEGACY, 0.1, False), (LEGACY, 1.0, True)):
            signal = self._with_contributions(("tm-clean-fp2", 1.0, False), second)
            verdict = gate(True).evaluate(signal, "cyc-1", context(protected_predictor_models={LEGACY}))
            self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)

    def test_an_unreadable_check_refuses_every_signal_with_a_model(self):
        ctx = context(protected_predictor_check_failed=True)
        for experimental in (False, True):
            verdict = gate(experimental).evaluate(a_live_signal(), "cyc-1", ctx)
            self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)
            self.assertIn("could not be read", verdict.detail)
        self.assertIs(gate(True).evaluate(a_live_signal(with_model=False), "cyc-1", ctx).code,
                      EligibilityCode.ELIGIBLE)


class TestAPolicyV2ModelBehavesExactlyAsBefore(unittest.TestCase):
    def _fields(self, verdict):
        return (verdict.code, verdict.detail, verdict.checks_performed, verdict.experimental,
                verdict.trained_model_id, verdict.model_status, verdict.strategy_id)

    def test_identical_verdicts_with_and_without_a_refused_set(self):
        cases = [a_live_signal(), a_live_signal(suppressed=True), a_live_signal(with_model=False)]
        for experimental in (False, True):
            for signal in cases:
                before = gate(experimental).evaluate(signal, "cyc-1", context())
                after = gate(experimental).evaluate(signal, "cyc-1",
                                                     context(protected_predictor_models={"tm-other-legacy"}))
                self.assertEqual(self._fields(before), self._fields(after))

    def test_the_default_context_refuses_nothing(self):
        self.assertEqual(context().protected_predictor_models, set())
        self.assertIs(gate(True).evaluate(a_live_signal(), "cyc-1", context()).code, EligibilityCode.ELIGIBLE)


class TestTheLoopPassesEveryRefusedModel(unittest.TestCase):
    """`_model_governance` hands the gate the ids of EVERY trained model whose stored list holds one."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "m07.db")
        seed(self.db, n=300)
        add_protected_predictor(self.db)

    def tearDown(self):
        self.dir.cleanup()

    def _train(self):
        code, out = run(train, self.db, "--apply", "--validation", "single")
        self.assertEqual(code, 0, out)

    def _governance(self):
        from src.trading.loop import TradingLoop
        holder = types.SimpleNamespace(conn=sqlite3.connect(self.db))
        try:
            result = TradingLoop._model_governance(holder)
            return result, holder.protected_predictor_model_ids
        finally:
            holder.conn.close()

    def test_a_legacy_model_reaches_the_gate_as_refused(self):
        self._train()
        conn = sqlite3.connect(self.db)
        (legacy, features), = conn.execute("SELECT trained_model_id, feature_names_json FROM trained_models")
        conn.execute("UPDATE trained_models SET feature_names_json = ? WHERE trained_model_id = ?",
                     (json.dumps(json.loads(features) + [PREDICTOR]), legacy))
        conn.commit()
        conn.close()
        self._train()                                        # a policy-v2 model beside it
        (deployable, _statuses, detail), refused = self._governance()
        self.assertEqual(detail, "")
        self.assertEqual(refused, frozenset({legacy}))
        self.assertEqual(len(deployable), 2)
        verdict = gate(True).evaluate(
            a_live_signal(), "cyc-1", context(protected_predictor_models=set(refused), model_deployable=deployable))
        self.assertIs(verdict.code, EligibilityCode.ELIGIBLE)       # tm-fixture-1 is not the legacy model
        signal = a_live_signal()
        signal.contributions[0].trained_model_id = legacy
        verdict = gate(True).evaluate(signal, "cyc-1",
                                      context(protected_predictor_models=set(refused), model_deployable=deployable))
        self.assertIs(verdict.code, EligibilityCode.MODEL_PROTECTED_PREDICTOR)

    def test_a_model_of_another_label_is_also_passed(self):
        self._train()
        conn = sqlite3.connect(self.db)
        (model_id, features), = conn.execute("SELECT trained_model_id, feature_names_json FROM trained_models")
        conn.execute("UPDATE trained_models SET feature_names_json = ? WHERE trained_model_id = ?",
                     (json.dumps(json.loads(features) + [PREDICTOR]), model_id))
        conn.commit()
        conn.close()
        self._train()
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE trained_models SET label_name = 'd1.abnormal_return' WHERE trained_model_id = ?",
                     (model_id,))
        conn.commit()
        conn.close()
        (_deployable, _statuses, detail), refused = self._governance()
        self.assertEqual(detail, "")
        self.assertIn(model_id, refused)                     # not judged by the pin, still refused at the gate

    def test_no_model_table_refuses_nothing_and_does_not_fail(self):
        empty = os.path.join(self.dir.name, "empty.db")
        sqlite3.connect(empty).close()
        from src.trading.loop import TradingLoop
        holder = types.SimpleNamespace(conn=sqlite3.connect(empty))
        try:
            self.assertEqual(TradingLoop._model_governance(holder), ({}, {}, ""))
            self.assertEqual(holder.protected_predictor_model_ids, frozenset())
            self.assertFalse(holder.protected_predictor_check_failed)
        finally:
            holder.conn.close()

    def test_an_unreadable_check_fails_closed_before_any_other_read(self):
        # review F3: the check runs first; if it cannot be read, the gate is told so
        from src.trading.loop import TradingLoop
        original = selection.protected_predictor_models

        def explode(conn):
            raise RuntimeError("feature lists unreadable")

        selection.protected_predictor_models = explode
        holder = types.SimpleNamespace(conn=sqlite3.connect(self.db))
        try:
            deployable, statuses, detail = TradingLoop._model_governance(holder)
        finally:
            selection.protected_predictor_models = original
            holder.conn.close()
        self.assertEqual((deployable, statuses), ({}, {}))
        self.assertIn("protected-predictor check raised RuntimeError", detail)
        self.assertTrue(holder.protected_predictor_check_failed)


class TestAWholeLoopCycle(unittest.TestCase):
    """End to end (review F5): one cycle of the real loop on the mock venue, experimental session."""

    def _database(self, feature_names):
        from src.data_access.model_schema import initialize_model_schema
        from src.trading.scenarios import enable_paper, make_connection, store_signals, universe
        conn = make_connection()
        universe(conn)
        store_signals(conn, [a_live_signal()])
        enable_paper(conn)
        initialize_model_schema(conn)
        conn.execute("""
            INSERT INTO trained_models (
                trained_model_id, model_id, model_qualified_id, name, task, family, model_version, label_name,
                label_version, feature_set_id, feature_set_version, dataset_version, hyperparameters_json,
                parameters_json, feature_names_json, train_start, train_end, train_sample_size,
                train_cluster_count, status, training_notes_json, trained_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (LEGACY, "ridge_abnormal_return", "ridge_abnormal_return:v1", "Ridge", "abnormal_return",
             "ridge_regression", "v1", "d5.abnormal_return", "v1", "all_numeric_v1", "v1", "v1", "{}", "{}",
             json.dumps(feature_names), "2026-07-01T00:00:00+00:00", "2026-08-20T00:00:00+00:00", 200, 60,
             "evaluated", "[]", "2026-08-21T00:00:00+00:00"))
        conn.commit()
        return conn

    def _cycle(self, conn, session_id):
        from src.trading.scenarios import build_loop
        loop = build_loop(conn, session_id=session_id, experimental=True)
        result = loop.run_cycle(NOW)
        codes = [row[0] for row in conn.execute("SELECT code FROM signal_eligibility")]
        return result, codes

    def test_a_protected_model_signal_is_refused_and_places_no_order(self):
        conn = self._database(["market.return_5d", PREDICTOR])
        try:
            result, codes = self._cycle(conn, "m07-protected")
            self.assertEqual(codes, ["model_protected_predictor"])
            self.assertEqual(result.orders_submitted, 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM execution_orders").fetchone()[0], 0)
        finally:
            conn.close()

    def test_the_same_cycle_with_a_clean_model_still_trades_experimentally(self):
        conn = self._database(["market.return_5d"])
        try:
            result, codes = self._cycle(conn, "m07-clean")
            self.assertEqual(codes, ["eligible"])
            self.assertEqual(result.orders_submitted, 1)
        finally:
            conn.close()

    def test_an_unreadable_check_blocks_the_cycle_and_refuses_the_signal(self):
        conn = self._database(["market.return_5d"])
        original = selection.protected_predictor_models

        def explode(c):
            raise RuntimeError("feature lists unreadable")

        selection.protected_predictor_models = explode
        try:
            result, codes = self._cycle(conn, "m07-broken")
        finally:
            selection.protected_predictor_models = original
            conn.close()
        self.assertEqual(codes, ["model_protected_predictor"])
        self.assertEqual(result.orders_submitted, 0)
        from src.domain.trading_loop_models import BlockReason
        self.assertIn(BlockReason.MODEL_NOT_DEPLOYABLE, [b.reason for b in result.blocks])


class TestStaticShape(unittest.TestCase):
    def test_the_protected_test_precedes_the_experimental_test(self):
        source = _read("src", "trading", "eligibility.py")
        protected = source.index("signal_models & context.protected_predictor_models")
        experimental = source.index("if experimental and not self.policy.allow_experimental_models")
        self.assertLess(protected, experimental)

    def test_the_loop_passes_the_set_to_the_gate(self):
        source = _read("src", "trading", "loop.py")
        self.assertIn("protected_predictor_models=", source)

    def test_no_order_sizing_or_broker_code_in_the_gate_change(self):
        tree = ast.parse(_read("src", "trading", "eligibility.py"))
        imports = {ast.unparse(n) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))}
        forbidden = re.compile(r"execution|broker|ibkr|order|sizing|risk|portfolio", re.I)
        self.assertEqual(sorted(i for i in imports if forbidden.search(i)), [])

    def test_the_policy_object_is_unchanged(self):
        policy = EligibilityPolicy()
        # M08 (A3, O-M07-3): the gate is versioned elig-v2; the fields are unchanged.
        self.assertEqual(policy.version, "elig-v2")
        self.assertFalse(policy.allow_experimental_models)
        self.assertEqual(sorted(policy.as_dict()), sorted([
            "version", "min_confidence", "min_strength", "max_signal_age_hours", "max_price_age_days",
            "allow_experimental_models", "paused_instruments", "disabled_strategies"]))


if __name__ == "__main__":
    unittest.main()
