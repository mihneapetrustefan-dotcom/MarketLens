"""
tests/signals/test_signal_output_consistency.py
-----------------------------------------------------
Signal and model output consistency (2026-11-13): which predictions speak
for an observation, how a probability is read, what `--allow-small-sample`
may remove, and that a stored signal is never silently replaced.
"""

import os
import sqlite3
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import scripts.generate_signals as generate  # noqa: E402
from src.data_access.model_schema import initialize_model_schema  # noqa: E402
from src.data_access.research_schema import initialize_research_schema  # noqa: E402
from src.data_access.signal_repository import SignalHistoryConflict, SignalRepository  # noqa: E402
from src.data_access.signal_schema import initialize_signal_schema  # noqa: E402
from src.domain.model_models import Prediction  # noqa: E402
from src.domain.signal_models import (  # noqa: E402
    AgreementState, ModelContribution, SignalContext, SignalDirection, SignalStatus,
    SuppressionReason,
)
from src.signals.engine import GenerationReport, SignalEngine  # noqa: E402
from src.signals.strategy import (  # noqa: E402
    GenerationContext, MLDirectionalStrategy, classify_agreement, current_predictions,
    directional_view,
)
from src.signals.validator import SignalValidator, ValidationConfig  # noqa: E402

NOW = datetime(2026, 9, 10, 12, 0, tzinfo=timezone.utc)
CUTOFF = NOW - timedelta(days=1)


def prediction(pid, model_id, value, qualified="ridge_abnormal_return:v1", probability=None,
               predicted_at=None):
    return Prediction(prediction_id=pid, trained_model_id=model_id, model_qualified_id=qualified,
                      observation_id="obs-1", predicted_value=value,
                      class_probabilities={"up": probability, "down": 1 - probability}
                      if probability is not None else None,
                      confidence=0.6, information_cutoff=CUTOFF, predicted_at=predicted_at or NOW)


def context(predictions, small_sample=False, cutoff=CUTOFF, instrument="inst-1"):
    return GenerationContext(instrument_id=instrument, information_cutoff=cutoff,
                             predictions=predictions, observation_id="obs-1",
                             small_sample_evidence=small_sample,
                             context=SignalContext(data_quality_level="high"))


class TestCurrentPredictions(unittest.TestCase):
    MODELS = {"tm-old": {"trained_at": "2026-08-01T00:00:00+00:00", "label_name": "d5.abnormal_return"},
              "tm-new": {"trained_at": "2026-09-01T00:00:00+00:00", "label_name": "d5.abnormal_return"},
              "tm-d1": {"trained_at": "2026-09-05T00:00:00+00:00", "label_name": "d1.abnormal_return"}}

    def test_only_the_most_recently_trained_refit_of_a_specification_speaks(self):
        old, new = prediction("p-old", "tm-old", +0.04), prediction("p-new", "tm-new", -0.01)
        for order in ([old, new], [new, old]):
            kept, counts = current_predictions(order, self.MODELS, horizon_days=5)
            self.assertEqual([p.prediction_id for p in kept], ["p-new"])
            self.assertEqual(counts["superseded_refit"], 1)

    def test_the_old_behaviour_averaged_a_retired_model_into_the_claim(self):
        """THE DEFECT, on the unchanged strategy: +4% and -1% 'averaged' to a long."""
        old, new = prediction("p-old", "tm-old", +0.04), prediction("p-new", "tm-new", -0.01)
        strategy = MLDirectionalStrategy(generate.STRATEGY)
        both = strategy.generate(context([old, new]))[0]
        self.assertEqual(both.direction, SignalDirection.LONG)
        kept, _ = current_predictions([old, new], self.MODELS, horizon_days=5)
        current = strategy.generate(context(kept))[0]
        self.assertEqual(current.direction, SignalDirection.SHORT)
        self.assertAlmostEqual(current.expected_return, -0.01)
        self.assertEqual(len(current.contributions), 1)

    def test_a_model_trained_for_another_horizon_is_not_an_opinion_on_this_one(self):
        kept, counts = current_predictions(
            [prediction("p-new", "tm-new", -0.01), prediction("p-d1", "tm-d1", 0.03)],
            self.MODELS, horizon_days=5)
        self.assertEqual([p.prediction_id for p in kept], ["p-new"])
        self.assertEqual(counts["other_horizon"], 1)

    def test_two_different_specifications_both_speak(self):
        ridge = prediction("p-r", "tm-new", 0.02)
        logistic = prediction("p-l", "tm-old", 0.7, qualified="logistic_direction:v1", probability=0.7)
        kept, _ = current_predictions([ridge, logistic], self.MODELS, horizon_days=5)
        self.assertEqual(sorted(p.prediction_id for p in kept), ["p-l", "p-r"])

    def test_ties_do_not_depend_on_row_order(self):
        same = {"tm-a": {"trained_at": "2026-09-01T00:00:00+00:00", "label_name": "d5.abnormal_return"},
                "tm-b": {"trained_at": "2026-09-01T00:00:00+00:00", "label_name": "d5.abnormal_return"}}
        a, b = prediction("p-a", "tm-a", 0.01), prediction("p-b", "tm-b", 0.02)
        self.assertEqual(current_predictions([a, b], same)[0][0].prediction_id, "p-b")
        self.assertEqual(current_predictions([b, a], same)[0][0].prediction_id, "p-b")


class TestProbabilitiesAreNotReturns(unittest.TestCase):
    def contribution(self, value, probability=None, qualified="m:v1"):
        return ModelContribution(prediction_id="p", trained_model_id="tm", model_qualified_id=qualified,
                                 predicted_value=value, probability_up=probability, weight=1.0)

    def test_a_probability_below_one_half_is_a_view_that_the_price_falls(self):
        self.assertLess(directional_view(self.contribution(0.3, probability=0.3)), 0)
        self.assertGreater(directional_view(self.contribution(0.7, probability=0.7)), 0)
        self.assertEqual(directional_view(self.contribution(-0.02)), -0.02)

    def test_agreement_reads_a_classifier_by_its_probability(self):
        up = self.contribution(0.02, qualified="ridge:v1")
        down = self.contribution(0.3, probability=0.3, qualified="logistic:v1")   # 0.3 > 0 used to be "up"
        self.assertEqual(classify_agreement([up, down]), AgreementState.CONFLICT)
        agree = self.contribution(0.7, probability=0.7, qualified="logistic:v1")
        self.assertEqual(classify_agreement([up, agree]), AgreementState.AGREEMENT)

    def test_a_probability_never_enters_the_expected_return(self):
        strategy = MLDirectionalStrategy(generate.STRATEGY)
        ridge = prediction("p-r", "tm-1", 0.01)
        logistic = prediction("p-l", "tm-2", 0.55, qualified="logistic_direction:v1", probability=0.55)
        candidate = strategy.generate(context([ridge, logistic]))[0]
        self.assertAlmostEqual(candidate.expected_return, 0.01)                    # was (0.01 + 0.55) / 2 = 0.28
        self.assertEqual(candidate.direction, SignalDirection.LONG)

    def test_classifiers_alone_give_a_direction_but_claim_no_return(self):
        strategy = MLDirectionalStrategy(generate.STRATEGY)
        logistic = prediction("p-l", "tm-2", 0.3, qualified="logistic_direction:v1", probability=0.3)
        candidate = strategy.generate(context([logistic]))[0]
        self.assertEqual(candidate.direction, SignalDirection.SHORT)
        self.assertIsNone(candidate.expected_return)
        self.assertIn("no expected return", candidate.explanation.summary)


class TestSmallSampleCaveat(unittest.TestCase):
    def candidate(self):
        return MLDirectionalStrategy(generate.STRATEGY).generate(
            context([prediction("p", "tm", 0.04)], small_sample=True))[0]

    def test_the_default_still_suppresses(self):
        signal = SignalValidator(ValidationConfig()).validate(self.candidate(), now=NOW)
        self.assertIn(SuppressionReason.SMALL_SAMPLE_EVIDENCE, signal.suppression_reasons)

    def test_allowing_small_samples_keeps_the_caveat_and_the_confidence_penalty(self):
        candidate = self.candidate()
        clean = MLDirectionalStrategy(generate.STRATEGY).generate(
            context([prediction("p", "tm", 0.04)], small_sample=False))[0]
        self.assertAlmostEqual(candidate.confidence, clean.confidence / 2)         # still halved
        config = ValidationConfig(suppress_on_small_sample=False, min_confidence=0.05)
        signal = SignalValidator(config).validate(candidate, now=NOW)
        self.assertNotIn(SuppressionReason.SMALL_SAMPLE_EVIDENCE, signal.suppression_reasons)
        self.assertTrue(any("small-sample" in caveat for caveat in signal.explanation.caveats))
        self.assertEqual(signal.status, SignalStatus.ACTIVE)

    def test_the_script_no_longer_clears_the_flag(self):
        with open(generate.__file__, encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn("context.small_sample_evidence = False", source)
        self.assertIn("suppress_on_small_sample=not args.allow_small_sample", source)


class TestBornExpired(unittest.TestCase):
    def test_a_signal_whose_validity_is_already_over_is_not_issued(self):
        candidate = MLDirectionalStrategy(generate.STRATEGY).generate(
            context([prediction("p", "tm", 0.04)], cutoff=NOW - timedelta(days=6)))[0]
        signal = SignalValidator(ValidationConfig()).validate(candidate, now=NOW)
        self.assertLess(signal.valid_until, NOW)                                   # 6 days old, valid for 5
        self.assertEqual(signal.status, SignalStatus.SUPPRESSED)
        self.assertIn(SuppressionReason.STALE_PREDICTION, signal.suppression_reasons)
        self.assertIn("had already ended", signal.suppression_note)

    def test_a_fresh_signal_is_unaffected(self):
        candidate = MLDirectionalStrategy(generate.STRATEGY).generate(
            context([prediction("p", "tm", 0.04)], cutoff=NOW - timedelta(days=2)))[0]
        signal = SignalValidator(ValidationConfig()).validate(candidate, now=NOW)
        self.assertEqual(signal.status, SignalStatus.ACTIVE)


class RepositoryCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_signal_schema(self.conn)
        initialize_model_schema(self.conn)
        initialize_research_schema(self.conn)
        self.repository = SignalRepository(self.conn)
        self.repository.save_strategy(generate.STRATEGY)
        self.engine = SignalEngine(self.repository, SignalValidator(ValidationConfig()))
        self.strategy = MLDirectionalStrategy(generate.STRATEGY)

    def tearDown(self):
        self.conn.close()

    def process(self, value, cutoff, validator=None, now=NOW):
        engine = self.engine if validator is None else SignalEngine(self.repository, validator)
        candidate = self.strategy.generate(context([prediction("p", "tm", value)], cutoff=cutoff))[0]
        report = GenerationReport(candidates_generated=1)
        return engine.process_candidate(candidate, report, now=now), report


class TestSignalHistory(RepositoryCase):
    def test_a_stored_signal_is_never_replaced_by_a_different_claim(self):
        """
        A new validation config version. Under signal-identity-v1 it kept the
        signal id but changed the identity (a history conflict: the new claim
        was not written). M04 (QB-105, signal-identity-v2): one tuple derives
        both, so it is a DISTINCT claim with its own id. The stored signal is
        untouched and stays the live view; the new one is recorded, never active.
        """
        first, _ = self.process(0.04, CUTOFF)
        stored = self.conn.execute("SELECT signal_id, direction, signal_identity_hash, status "
                                   "FROM signals").fetchone()
        other = SignalValidator(ValidationConfig(version="v2"))
        second, report = self.process(-0.04, CUTOFF, validator=other)
        self.assertEqual(self.conn.execute("SELECT signal_id, direction, signal_identity_hash, status "
                                           "FROM signals WHERE signal_id = ?", (first.signal_id,)).fetchone(),
                         stored)                                                   # history intact
        self.assertEqual(report.history_conflicts, 0)
        self.assertEqual(report.configuration_variants, 1)
        self.assertTrue(report.is_balanced)
        self.assertNotEqual(second.signal_id, first.signal_id)
        self.assertEqual(second.status, SignalStatus.SUPERSEDED)                  # recorded, never active
        self.assertEqual(second.superseded_by, first.signal_id)
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*) FROM signals WHERE status = 'active'").fetchone()[0], 1)

    def test_the_repository_itself_refuses_the_overwrite(self):
        # The guard is unchanged: a signal id that already records a claim
        # is never overwritten by a different one (forced collision here,
        # since signal-identity-v2 ids no longer collide by construction).
        first, _ = self.process(0.04, CUTOFF)
        candidate = self.strategy.generate(context([prediction("p", "tm", -0.04)], cutoff=CUTOFF))[0]
        clash = SignalValidator(ValidationConfig(version="v2")).validate(candidate, now=NOW)
        self.assertNotEqual(clash.signal_id, first.signal_id)
        clash.signal_id = first.signal_id
        with self.assertRaises(SignalHistoryConflict):
            self.repository.save(clash)

    def test_resaving_the_same_claim_is_still_an_update(self):
        first, _ = self.process(0.04, CUTOFF)
        first.status = SignalStatus.EXPIRED
        self.repository.save(first)
        self.assertEqual(self.conn.execute("SELECT status FROM signals").fetchone()[0], "expired")


class TestSaveAndSupersedeAreOneTransaction(RepositoryCase):
    def test_a_failed_supersession_leaves_no_second_active_signal(self):
        self.process(0.04, CUTOFF - timedelta(hours=12))
        original = self.repository.supersede

        def explode(*args, **kwargs):
            raise RuntimeError("simulated failure between save and supersede")

        self.repository.supersede = explode
        try:
            with self.assertRaises(RuntimeError):
                self.process(-0.04, CUTOFF)
        finally:
            self.repository.supersede = original
        active = self.conn.execute("SELECT COUNT(*) FROM signals WHERE status = 'active'").fetchone()[0]
        self.assertEqual(active, 1)                                                # the new one was rolled back
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 1)

    def test_the_normal_path_still_supersedes(self):
        self.process(0.04, CUTOFF - timedelta(hours=12))
        _, report = self.process(-0.04, CUTOFF)
        self.assertEqual(report.signals_superseded, 1)
        self.assertEqual(sorted(row[0] for row in self.conn.execute("SELECT status FROM signals")),
                         ["active", "superseded"])


class TestGenerationScriptSelection(RepositoryCase):
    def test_load_contexts_keeps_one_prediction_per_specification(self):
        self.conn.execute("CREATE TABLE canonical_events (canonical_event_id TEXT, event_type TEXT, "
                          "corroboration_state TEXT, independent_source_count INTEGER)")
        self.conn.execute("INSERT INTO research_observations (observation_id, event_id, instrument_id, "
                          "observation_created_at, information_cutoff, quality_level, dataset_version) "
                          "VALUES ('obs-1','ev-1','inst-1',?,?,'high','v1')",
                          (CUTOFF.isoformat(), CUTOFF.isoformat()))
        for model_id, trained_at, label in (("tm-old", "2026-08-01T00:00:00+00:00", "d5.abnormal_return"),
                                            ("tm-new", "2026-09-01T00:00:00+00:00", "d5.abnormal_return"),
                                            ("tm-d1", "2026-09-05T00:00:00+00:00", "d1.abnormal_return")):
            self.conn.execute(
                "INSERT INTO trained_models (trained_model_id, model_id, model_qualified_id, task, family, "
                "model_version, label_name, status, trained_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (model_id, "ridge_abnormal_return", "ridge_abnormal_return:v1", "abnormal_return",
                 "ridge_regression", "v1", label, "evaluated", trained_at))
        for pid, model_id, value in (("p-old", "tm-old", 0.04), ("p-new", "tm-new", -0.01),
                                     ("p-d1", "tm-d1", 0.03)):
            self.conn.execute(
                "INSERT INTO predictions (prediction_id, trained_model_id, model_qualified_id, "
                "observation_id, predicted_value, information_cutoff, predicted_at) VALUES (?,?,?,?,?,?,?)",
                (pid, model_id, "ridge_abnormal_return:v1", "obs-1", value, CUTOFF.isoformat(),
                 NOW.isoformat()))
        self.conn.commit()
        contexts = generate.load_contexts(self.conn, None)
        self.assertEqual(len(contexts), 1)
        self.assertEqual([p.prediction_id for p in contexts[0].predictions], ["p-new"])
        # M04 (QB-113): the two fail-closed reasons are always counted.
        self.assertEqual(generate.SELECTION_COUNTS, {"superseded_refit": 1, "other_horizon": 1,
                                                     "unknown_horizon": 0, "unknown_specification": 0})


if __name__ == "__main__":
    unittest.main()
