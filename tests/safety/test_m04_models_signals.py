"""
tests/safety/test_m04_models_signals.py
-------------------------------------------
Mission M04, WP-4: model, signal and outcome correctness.

Every test is hermetic: in-memory SQLite or a temporary file database,
synthetic rows only, no network, no real database. Each class names the
backlog item it defends. Evaluation-strictness fixes are the default for NEW
runs under `evaluation-contract-v2`; changes of research meaning are opt-in
versions beside the old ones (memory-v2, window-overlap-v1, feature v2).
"""

import hashlib
import inspect
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UTC = timezone.utc


def _source(relative):
    with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
        return handle.read()


def _observation(conn, observation_id, instrument_id, cutoff, cluster=None):
    conn.execute("""
        INSERT INTO research_observations
        (observation_id, event_id, instrument_id, benchmark_id, event_type, event_time,
         information_time, information_cutoff, quality_level, event_cluster_id,
         observation_created_at, dataset_version)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, (observation_id, "e-" + observation_id, instrument_id, "benchmark-spy", "earnings", cutoff,
          cutoff, cutoff, "high", cluster or "c-" + observation_id, cutoff, "v1"))


# ======================================================================
# Evaluation contract (all WP-4 modelling items)
# ======================================================================

class TestEvaluationContract(unittest.TestCase):
    def test_new_rows_record_contract_v2_and_old_rows_stay_null(self):
        from src.data_access.model_schema import initialize_model_schema
        from src.domain.model_models import EVALUATION_CONTRACT_V2, EVALUATION_CONTRACT_VERSION
        self.assertEqual(EVALUATION_CONTRACT_VERSION, EVALUATION_CONTRACT_V2)
        conn = sqlite3.connect(":memory:")
        initialize_model_schema(conn)
        for table in ("trained_models", "model_evaluations"):
            columns = {row[1]: row for row in conn.execute(f"PRAGMA table_info({table})")}
            self.assertIn("evaluation_contract_version", columns)
            self.assertEqual(columns["evaluation_contract_version"][3], 0)   # nullable: NULL = v1
        initialize_model_schema(conn)                                         # idempotent
        conn.close()
        from scripts import train_models
        persist = inspect.getsource(train_models.persist)
        self.assertEqual(persist.count("EVALUATION_CONTRACT_VERSION"), 2)      # both tables
        self.assertEqual(persist.count("evaluation_contract_version"), 2)


# ======================================================================
# QB-077 / QB-088: purge on label AVAILABILITY
# ======================================================================

class TestLabelAvailabilityPurge(unittest.TestCase):
    def test_legacy_resolution_is_never_before_the_allowance_or_the_close(self):
        from src.modeling.dataset import LEGACY_RESOLUTION_ALLOWANCE, legacy_label_resolution
        measured = datetime(2026, 3, 10, 4, 0, tzinfo=UTC)               # New York midnight (EDT)
        resolved = legacy_label_resolution(measured, "us_and_intl-aapl")
        self.assertGreaterEqual(resolved, measured + LEGACY_RESOLUTION_ALLOWANCE)
        self.assertGreater(resolved, datetime(2026, 3, 10, 20, 0, tzinfo=UTC))   # after the close
        self.assertIsNone(legacy_label_resolution(None, "us_and_intl-aapl"))
        self.assertEqual(legacy_label_resolution(measured), measured + LEGACY_RESOLUTION_ALLOWANCE)

    def test_a_label_still_unknown_at_an_intraday_first_test_cutoff_is_purged(self):
        from scripts.train_models import label_end_times, purge_label_overlap
        from src.data_access.research_schema import initialize_research_schema
        conn = sqlite3.connect(":memory:")
        initialize_research_schema(conn)
        _observation(conn, "o1", "us_and_intl-aapl", "2026-03-04T15:00:00+00:00")
        # The label's end session starts 2026-03-10 at New York midnight.
        conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at) "
                     "VALUES ('o1','d5.abnormal_return','0.01','2026-03-10T04:00:00+00:00')")
        ends = label_end_times(conn, "d5.abnormal_return", ["o1"])
        conn.close()
        cutoffs = [datetime(2026, 3, 4, 15, 0, tzinfo=UTC),
                   datetime(2026, 3, 10, 15, 0, tzinfo=UTC)]           # first TEST cutoff: intraday
        # Under the raw measured_at stamp (contract v1) the row was KEPT: its
        # label "ended" at 04:00, before the 15:00 test cutoff, although the
        # end session had not even closed.
        raw = datetime(2026, 3, 10, 4, 0, tzinfo=UTC)
        self.assertEqual(purge_label_overlap([0], [1], cutoffs, [raw, None], "d5.abnormal_return"), ([0], 0))
        self.assertEqual(purge_label_overlap([0], [1], cutoffs, [ends["o1"], None], "d5.abnormal_return"),
                         ([], 1))

    def test_the_walk_forward_and_split_paths_share_one_rule(self):
        self.assertIn("legacy_label_resolution(end, instruments.get(observation_id))",
                      _source("src/modeling/dataset.py"))
        self.assertIn("training_dataset.legacy_label_resolution(moment, instrument_id)",
                      _source("scripts/train_models.py"))


# ======================================================================
# QB-083: a PIT label resolved for an older cutoff is excluded
# ======================================================================

class TestPitCutoffMismatch(unittest.TestCase):
    def test_a_moved_cutoff_is_excluded_with_a_named_reason(self):
        from src.data_access.research_schema import initialize_research_schema
        from src.modeling.dataset import PIT_LABEL_VERSION, REASON_PIT_CUTOFF_MISMATCH, load_rows
        conn = sqlite3.connect(":memory:")
        initialize_research_schema(conn)
        conn.execute("""CREATE TABLE pit_event_labels (
            observation_id TEXT, label_definition TEXT, window_name TEXT, status TEXT,
            abnormal_return REAL, raw_return REAL, resolved_at TEXT, reaction_session TEXT,
            open_to_close_abnormal REAL, open_to_close_return REAL, information_cutoff TEXT)""")
        for index, (obs, stored) in enumerate((("o1", "2026-03-02T15:00:00+00:00"),
                                               ("o2", "2026-03-03T14:00:00+00:00"))):
            cutoff = f"2026-03-0{index + 2}T15:00:00+00:00"
            _observation(conn, obs, "us_and_intl-aapl", cutoff)
            conn.execute("INSERT INTO pit_event_labels VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (obs, PIT_LABEL_VERSION, "d5", "resolved", 0.01, 0.02,
                          "2026-03-12T21:00:00+00:00", "2026-03-03", 0.0, 0.0, stored))
        _names, rows, report = load_rows(conn, "d5.abnormal_return", PIT_LABEL_VERSION)
        conn.close()
        self.assertEqual([row.observation_id for row in rows], ["o1"])
        self.assertEqual(report["label_exclusions"], {REASON_PIT_CUTOFF_MISMATCH: 1})


# ======================================================================
# QB-089: clusters counted on the answered rows
# ======================================================================

class TestAnsweredClusters(unittest.TestCase):
    def test_abstentions_concentrated_in_clusters_shrink_the_count(self):
        from src.domain.model_models import ModelFamily, ModelSpecification, PredictionTask
        from src.modeling.engine import ModelingEngine
        spec = ModelSpecification(model_id="r", name="ridge", task=PredictionTask.ABNORMAL_RETURN,
                                  family=ModelFamily.RIDGE_REGRESSION, label_name="d5.abnormal_return")
        X_train = [[float(i), float(i % 3)] for i in range(40)]
        Y_train = [0.01 * i - 0.2 for i in range(40)]
        X_test = [[1.0, 2.0], [2.0, 1.0], [None, 1.0], [None, 2.0], [3.0, 0.0]]
        Y_test = [0.01, -0.01, 0.02, 0.03, 0.0]
        clusters = ["A", "A", "B", "C", "A"]
        _model, evaluation = ModelingEngine().train_and_evaluate(
            spec, X_train, Y_train, X_test, Y_test, feature_names=["f1", "f2"],
            cluster_count=3, test_cluster_ids=clusters)
        self.assertEqual(evaluation.sample_size, 3)
        self.assertEqual(evaluation.cluster_count, 1)                  # B and C were never answered
        self.assertTrue(any("clusters counted on the 3 answered" in note for note in evaluation.notes))

    def test_without_cluster_ids_the_caller_count_is_kept(self):
        from src.domain.model_models import ModelFamily, ModelSpecification, PredictionTask
        from src.modeling.engine import ModelingEngine
        spec = ModelSpecification(model_id="r", name="ridge", task=PredictionTask.ABNORMAL_RETURN,
                                  family=ModelFamily.RIDGE_REGRESSION)
        X = [[float(i)] for i in range(30)]
        Y = [0.01 * i for i in range(30)]
        _model, evaluation = ModelingEngine().train_and_evaluate(
            spec, X[:20], Y[:20], X[20:], Y[20:], feature_names=["f"], cluster_count=7)
        self.assertEqual(evaluation.cluster_count, 7)

    def test_the_training_script_passes_the_test_cluster_ids(self):
        self.assertIn("test_cluster_ids=[cluster_ids[i] for i in test_idx]", _source("scripts/train_models.py"))


# ======================================================================
# QB-091 / QB-093 / QB-094: families, fitters and the random baseline
# ======================================================================

class TestFamiliesAndBaselines(unittest.TestCase):
    def test_every_family_is_trainable_or_refused_at_configuration(self):
        from src.domain.model_models import (UNTRAINABLE_FAMILIES, ModelFamily, ModelSpecification,
                                             PredictionTask)
        from src.modeling.algorithms import FITTERS
        for family in ModelFamily:
            self.assertTrue((family in FITTERS) != (family in UNTRAINABLE_FAMILIES), family)
        with self.assertRaises(ValueError):
            ModelSpecification(model_id="s", name="stump", task=PredictionTask.DIRECTION,
                               family=ModelFamily.DECISION_STUMP)

    def test_linear_regression_records_its_own_family(self):
        from src.domain.model_models import ModelFamily
        from src.modeling.algorithms import FITTERS
        X = [[float(i), float(i * i % 7)] for i in range(20)]
        Y = [0.5 * i + 1.0 for i in range(20)]
        self.assertEqual(FITTERS[ModelFamily.LINEAR_REGRESSION](X, Y)["family"], "linear_regression")
        self.assertEqual(FITTERS[ModelFamily.RIDGE_REGRESSION](X, Y)["family"], "ridge_regression")
        self.assertEqual(FITTERS[ModelFamily.LINEAR_REGRESSION](X[:1], Y[:1])["family"], "linear_regression")

    def test_the_random_baseline_draws_per_row_deterministically(self):
        from src.modeling.algorithms import fit_random_baseline, predict_batch
        X = [[0.0]] * 200
        Y = [1.0 if i % 2 else -1.0 for i in range(200)]
        parameters = fit_random_baseline(X, Y, seed=7)
        self.assertTrue(parameters["per_row"])
        first, second = predict_batch(parameters, X), predict_batch(parameters, X)
        self.assertEqual(first, second)                                # seeded
        self.assertEqual(set(first), {0.0, 1.0})                       # really varies across rows
        self.assertLess(abs(sum(first) / len(first) - 0.5), 0.15)      # at the base rate

    def test_stored_parameters_without_per_row_keep_the_old_behaviour(self):
        from src.modeling.algorithms import predict_batch, predict_one
        legacy = {"family": "baseline_random", "base_rate": 0.5, "seed": 42}
        X = [[0.0]] * 10
        self.assertEqual(predict_batch(legacy, X), [predict_one(legacy, row) for row in X])


# ======================================================================
# QB-095 / QB-096: one label definition per selection and identity
# ======================================================================

class _Models(unittest.TestCase):
    def setUp(self):
        from tests.modeling.test_inference import InferenceCase
        self.case = InferenceCase()
        self.case.setUp()
        self.conn = self.case.conn

    def tearDown(self):
        self.case.tearDown()


class TestSelectionByLabelVersion(_Models):
    def test_a_newer_model_of_another_definition_is_never_selected(self):
        from src.modeling.selection import SelectionPolicy, candidates, select
        now = datetime(2026, 9, 4, 12, 0, tzinfo=UTC)
        self.case.add_model(trained_model_id="tm-legacy", trained_at=now - timedelta(days=3))
        self.case.add_model(trained_model_id="tm-pit", trained_at=now - timedelta(days=1))
        self.conn.execute("UPDATE trained_models SET label_version='pit-session-v1' "
                          "WHERE trained_model_id='tm-pit'")
        self.conn.commit()
        self.assertEqual([c.trained_model_id for c in candidates(self.conn, "d5.abnormal_return", "v1")],
                         ["tm-legacy"])
        self.assertEqual(select(self.conn, "d5.abnormal_return", SelectionPolicy.ACTIVE_ONLY,
                                label_version="v1").trained_model_id, "tm-legacy")
        self.assertEqual(select(self.conn, "d5.abnormal_return", SelectionPolicy.ACTIVE_ONLY,
                                label_version="pit-session-v1").trained_model_id, "tm-pit")
        self.assertEqual(len(candidates(self.conn, "d5.abnormal_return")), 2)   # unfiltered: unchanged

    def test_the_cli_defaults_to_the_legacy_definition(self):
        source = _source("scripts/predict.py")
        self.assertIn('"--label-version", default="v1"', source)
        self.assertIn("label_version=args.label_version", source)

    def test_promotion_retires_only_the_same_definition(self):
        source = _source("src/modeling/promotion.py")
        self.assertIn("COALESCE(label_version, 'v1') = ?", source)

    def test_pit_models_get_their_own_identity_version(self):
        from scripts.train_models import MODEL_IDENTITY_VERSION, POLICY_MODEL_IDENTITY_VERSION, specification_for
        _wf, legacy = specification_for("ridge", "d5.abnormal_return", "v1")
        _wf, pit = specification_for("ridge", "d5.abnormal_return", "pit-session-v1")
        # M07 (4B, owner decision O-M06-13): a NEW model carries the feature-policy-v2
        # identity ("-fp2"); the pre-policy identities are unchanged and never renamed.
        self.assertEqual(MODEL_IDENTITY_VERSION["v1"], "v1")           # legacy pre-policy identity unchanged
        self.assertEqual(legacy.version, POLICY_MODEL_IDENTITY_VERSION["v1"])
        self.assertEqual(pit.version, POLICY_MODEL_IDENTITY_VERSION["pit-session-v1"])
        self.assertNotEqual(legacy.qualified_id, pit.qualified_id)


# ======================================================================
# QB-101: deployed feature columns compared with the folds'
# ======================================================================

class TestDeployedColumns(unittest.TestCase):
    def test_each_differing_valid_fold_is_noted(self):
        from types import SimpleNamespace
        from scripts.train_models import deployed_column_differences
        names = ["a", "b", "c"]
        result = SimpleNamespace(folds=[
            SimpleNamespace(index=0, status="valid", columns=[0, 1]),
            SimpleNamespace(index=1, status="valid", columns=[0, 1, 2]),
            SimpleNamespace(index=2, status="skipped", columns=[]),
        ])
        notes = deployed_column_differences(result, names, ["a", "b", "c"])
        self.assertEqual(len(notes), 1)
        self.assertIn("fold 0", notes[0])
        self.assertIn("'c'", notes[0])
        against_two = deployed_column_differences(result, names, ["a", "b"])
        self.assertEqual(len(against_two), 1)
        self.assertIn("fold 1", against_two[0])                        # the skipped fold is not reported


# ======================================================================
# QB-111: predictions record the model status and policy
# ======================================================================

class TestPredictionStatus(_Models):
    def test_status_and_policy_travel_with_each_prediction(self):
        from src.modeling.inference import save_predictions, score
        from src.modeling.selection import SelectionPolicy
        now = datetime(2026, 9, 4, 12, 0, tzinfo=UTC)
        self.case.add_model()
        self.case.add_observation()
        predictions, _report = score(self.conn, now=now)
        self.assertTrue(predictions)
        save_predictions(self.conn, predictions)
        rows = self.conn.execute("SELECT model_status, selection_policy FROM predictions").fetchall()
        self.assertEqual(set(rows), {("active", SelectionPolicy.ACTIVE_ONLY.value)})
        # A later promotion or retirement does not rewrite what was recorded.
        self.conn.execute("UPDATE trained_models SET status='retired'")
        save_predictions(self.conn, predictions)
        self.assertEqual(set(self.conn.execute("SELECT model_status FROM predictions")), {("active",)})


# ======================================================================
# QB-105: signal identity v2
# ======================================================================

class TestSignalIdentity(unittest.TestCase):
    def _signal(self, version="v7"):
        from tests.signals.test_strategy_and_validation import FakePrediction, make_context, make_strategy
        from src.signals.validator import SignalValidator, ValidationConfig
        now = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)
        candidate = make_strategy().generate(make_context([
            FakePrediction("pr-1", "tm-1", "m1:v1", 0.03, 0.7),
            FakePrediction("pr-2", "tm-2", "m2:v1", 0.02, 0.6)]))[0]
        strategy_configuration = candidate.provenance.configuration_version
        return SignalValidator(ValidationConfig(version=version)).validate(candidate, now=now), strategy_configuration

    def test_both_configurations_are_kept_and_one_tuple_derives_id_and_hash(self):
        from src.domain.signal_models import SIGNAL_IDENTITY_V2, identity_hash_for, signal_id_for_identity
        signal, strategy_configuration = self._signal("v7")
        p = signal.provenance
        self.assertEqual(p.validation_config_version, "v7")
        self.assertEqual(p.configuration_version, strategy_configuration)   # no longer overwritten
        self.assertEqual(p.identity_version, SIGNAL_IDENTITY_V2)
        self.assertEqual(signal.signal_id, signal_id_for_identity(identity_hash_for(signal)))
        other, _ = self._signal("v8")
        self.assertNotEqual(other.signal_id, signal.signal_id)             # validation config is identity

    def test_v1_hash_is_byte_identical_and_the_legacy_hash_matches_pre_m04(self):
        from src.data_access.signal_repository import compute_identity_hash
        from src.domain.signal_models import identity_hash_v1, legacy_identity_hash
        cutoff = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)
        self.assertEqual(identity_hash_v1("s", "v1", "c", "i", cutoff),
                         compute_identity_hash("s", "v1", "c", "i", cutoff))
        self.assertEqual(identity_hash_v1("s", "v1", "c", "i", None),
                         compute_identity_hash("s", "v1", "c", "i", None))
        signal, _ = self._signal("v7")
        p = signal.provenance
        # Before M04 the validator wrote its version into configuration_version.
        self.assertEqual(legacy_identity_hash(signal),
                         compute_identity_hash(p.strategy_id, p.strategy_version, "v7",
                                               signal.instrument_id, p.source_information_cutoff))

    def test_a_claim_recorded_under_v1_is_a_duplicate_not_a_new_signal(self):
        from tests.signals.test_signal_engine import EngineTestCase, make_context, make_strategy
        from src.domain.signal_models import legacy_identity_hash
        now = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)
        case = EngineTestCase()
        case.setUp()
        try:
            case.engine.run([make_strategy()], [make_context()], now=now)
            stored = case.repo.get(case.conn.execute("SELECT signal_id FROM signals").fetchone()[0])
            # Make the stored row look as a pre-M04 writer left it.
            case.conn.execute("UPDATE signals SET signal_identity_hash = ?, identity_version = NULL",
                              (legacy_identity_hash(stored),))
            case.conn.commit()
            report = case.engine.run([make_strategy()], [make_context()], now=now)
            self.assertEqual(report.duplicates_skipped, 1)
            self.assertEqual(case.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 1)
            self.assertEqual(case.repo.get(stored.signal_id).provenance.identity_version, "signal-identity-v1")
        finally:
            case.tearDown()


# ======================================================================
# QB-112: the status a signal had at a past moment
# ======================================================================

class TestSignalStatusAsOf(unittest.TestCase):
    def test_a_later_supersession_does_not_rewrite_the_past(self):
        from tests.signals.test_signal_engine import EngineTestCase, make_context, make_strategy
        from src.domain.signal_models import SignalStatus
        now = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)
        case = EngineTestCase()
        case.setUp()
        try:
            case.engine.run([make_strategy()], [make_context()], now=now)
            signal_id = case.conn.execute("SELECT signal_id FROM signals").fetchone()[0]
            case.repo.supersede(signal_id, "sig-later")                     # happens "today"
            self.assertEqual(case.repo.get(signal_id).status, SignalStatus.SUPERSEDED)
            past = now + timedelta(days=1)
            as_of = {s.signal_id: s for s in case.repo.signals_as_of(past)}
            self.assertNotEqual(as_of[signal_id].status, SignalStatus.SUPERSEDED)
            self.assertIsNone(as_of[signal_id].superseded_by)
            log = case.conn.execute("SELECT sequence, from_status, to_status FROM signal_status_transitions "
                                    "WHERE signal_id = ? ORDER BY sequence", (signal_id,)).fetchall()
            self.assertEqual(log[-1][2], SignalStatus.SUPERSEDED.value)
            self.assertIsNone(log[0][1])                                    # creation
        finally:
            case.tearDown()

    def test_known_at_moment_excludes_a_later_backfill(self):
        from tests.signals.test_signal_engine import EngineTestCase, make_context, make_strategy
        now = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)
        case = EngineTestCase()
        case.setUp()
        try:
            case.engine.run([make_strategy()], [make_context()], now=now)
            case.conn.execute("UPDATE signals SET created_at = ?", ((now + timedelta(days=30)).isoformat(),))
            case.conn.commit()
            moment = now + timedelta(days=1)
            self.assertEqual(len(case.repo.signals_as_of(moment)), 1)       # default: unchanged
            self.assertEqual(case.repo.signals_as_of(moment, known_at_moment=True), [])
        finally:
            case.tearDown()


# ======================================================================
# QB-113: unknown horizon or specification is excluded and counted
# ======================================================================

class TestCurrentPredictions(unittest.TestCase):
    def test_unknown_inputs_fail_closed_with_named_counts(self):
        from tests.signals.test_strategy_and_validation import FakePrediction
        from src.signals.strategy import current_predictions
        models = {"tm-1": {"label_name": "d5.abnormal_return"}, "tm-3": {"label_name": "d5.abnormal_return"}}
        predictions = [FakePrediction("p1", "tm-1", "m1:v1", 0.01),
                       FakePrediction("p2", "tm-unknown", "m2:v1", 0.01),
                       FakePrediction("p3", "tm-3", "", 0.01)]
        kept, counts = current_predictions(predictions, models, horizon_days=5)
        self.assertEqual([p.prediction_id for p in kept], ["p1"])
        self.assertEqual(counts["unknown_horizon"], 1)
        self.assertEqual(counts["unknown_specification"], 1)


# ======================================================================
# QB-121: attribution pinned to one outcome version, subject kinds apart
# ======================================================================

class TestAttributionOutcomeVersion(unittest.TestCase):
    def test_the_dashboard_and_analytics_never_pool_outcome_versions(self):
        from tests.attribution.test_api_and_dashboard import SeededCase
        from src.attribution import analytics, api
        from src.attribution.pipeline import run, save
        from src.dashboard import DashboardGenerator
        case = SeededCase()
        case.setUp()
        try:
            case.add_outcome("sig-1")
            case.attribute_all()
            case.conn.execute("UPDATE error_attributions SET attributed_at='2026-01-01T00:00:00+00:00'")
            case.conn.execute("""
                INSERT INTO outcome_measurements (subject_kind, subject_id, horizon, method_version,
                    horizon_value, horizon_unit, status, reference_rule, direction_result,
                    expected_direction, expected_return, simple_return, mfe, mae, instrument_id,
                    trained_model_id, model_status, signal_status, confidence, strength, computed_at)
                VALUES ('signal','sig-2','5d','v2',5.0,'d','available','first_close_at_or_after_cutoff',
                        'miss','long',0.02,-0.03,0.01,-0.02,'i-1','tm-1','evaluated','active',0.3,0.5,
                        '2026-09-05T00:00:00+00:00')""")
            case.conn.commit()
            found, _, _ = run(case.conn, outcome_method_version="v2")
            save(case.conn, found)
            data = DashboardGenerator.__new__(DashboardGenerator)._collect_attribution(case.conn)
            self.assertEqual(data["outcome_method_version"], "v2")
            self.assertEqual(data["total"], 1)                              # sig-2 only, not both
            self.assertEqual([tuple(row) for row in data["by_subject_kind"]], [("signal", 1)])
            self.assertEqual({r["subject_id"] for r in api.list_attributions(
                case.conn, outcome_method_version="v1")}, {"sig-1"})
            self.assertEqual({r["subject_id"] for r in analytics.load_attributions(
                case.conn, outcome_method_version="v2")}, {"sig-2"})
            self.assertEqual({r["subject_id"] for r in analytics.load_attributions(case.conn)},
                             {"sig-2"})                                         # default: newest version only
            self.assertEqual({r["subject_id"] for r in api.list_attributions(case.conn)}, {"sig-2"})
            self.assertEqual(len(analytics.load_attributions(case.conn, outcome_method_version=None)), 2)  # asked
        finally:
            case.tearDown()


# ======================================================================
# QB-122: memory-v2 classifies against the past only
# ======================================================================

def _outcomes(count, start=datetime(2026, 1, 1, tzinfo=UTC)):
    return [{"subject_kind": "signal", "subject_id": f"s{i:03d}", "horizon": "5d",
             "simple_return": ((i * 37) % 23 - 11) / 100.0,
             "window_end": (start + timedelta(days=i)).isoformat()} for i in range(count)]


class TestExpandingBands(unittest.TestCase):
    def test_the_as_of_band_is_its_own_version_beside_memory_v2(self):
        from src.domain.memory_models import (MEMORY_METHOD_VERSION_V2, MEMORY_METHOD_VERSION_V3,
                                              experience_id_for)
        self.assertEqual(MEMORY_METHOD_VERSION_V3, "memory-v3")
        self.assertNotEqual(experience_id_for("signal", "s", "5d", MEMORY_METHOD_VERSION_V2, "v1", "v1"),
                            experience_id_for("signal", "s", "5d", MEMORY_METHOD_VERSION_V3, "v1", "v1"))
        source = _source("src/memory/experience.py")
        self.assertIn("if memory_version == MEMORY_METHOD_VERSION_V3 else {})", source)   # memory-v2 unchanged

    def test_later_outcomes_never_change_an_earlier_class(self):
        from src.memory.experience import expanding_unexpectedness
        early = expanding_unexpectedness(_outcomes(50), minimum=30)
        late = expanding_unexpectedness(_outcomes(90), minimum=30)
        for key, value in early.items():
            self.assertEqual(late[key], value, key)
        self.assertTrue(all(early[("signal", f"s{i:03d}", "5d")] is None for i in range(30)))
        self.assertTrue(any(value is not None for value in early.values()))

    def test_the_band_quantiles_are_a_known_answer(self):
        from src.memory.experience import _quantile
        values = [float(v) for v in range(11)]                             # 0..10
        self.assertAlmostEqual(_quantile(values, 0.10), 1.0)
        self.assertAlmostEqual(_quantile(values, 0.90), 9.0)
        self.assertAlmostEqual(_quantile([0.0, 1.0], 0.25), 0.25)

    def test_an_incremental_build_classifies_like_a_full_one(self):
        from src.data_access.attribution_schema import initialize_attribution_schema
        from src.data_access.memory_schema import initialize_memory_schema
        from src.data_access.outcome_schema import initialize_outcome_schema
        from src.domain.memory_models import MEMORY_METHOD_VERSION_V3
        from src.memory.experience import build_all
        conn = sqlite3.connect(":memory:")
        initialize_outcome_schema(conn)
        initialize_attribution_schema(conn)
        initialize_memory_schema(conn)
        for row in _outcomes(70):
            conn.execute("""INSERT INTO outcome_measurements (subject_kind, subject_id, horizon,
                method_version, horizon_value, horizon_unit, status, reference_rule, information_cutoff,
                window_end, direction_result, expected_direction, simple_return, computed_at)
                VALUES ('signal',?,'5d','v1',5.0,'d','available','first_close_at_or_after_cutoff',?,?,
                        'miss','long',?,'2026-09-05T00:00:00+00:00')""",
                         (row["subject_id"], row["window_end"], row["window_end"], row["simple_return"]))
        conn.commit()
        full = {e.subject_id: e.experience_class for e in build_all(conn, memory_version=MEMORY_METHOD_VERSION_V3)}
        since = _outcomes(70)[49]["window_end"]
        part = {e.subject_id: e.experience_class
                for e in build_all(conn, memory_version=MEMORY_METHOD_VERSION_V3, since=since)}
        conn.close()
        self.assertEqual(len(part), 20)
        for subject, value in part.items():
            self.assertEqual(full[subject], value, subject)


# ======================================================================
# QB-126 / QB-127: the code version of the run that EXECUTED
# ======================================================================

def _git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=m04", "-c", "user.email=m04@example.invalid",
                           "-c", "commit.gpgsign=false", *args], cwd=cwd, capture_output=True, text=True,
                          check=True)


class TestCodeVersion(unittest.TestCase):
    def setUp(self):
        if shutil.which("git") is None:
            self.skipTest("git is not available")
        self.repo = tempfile.mkdtemp(prefix="m04-code-version-")

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def test_clean_dirty_and_unknown(self):
        from src.research.code_version import DIRTY_MARKER, code_version, is_known
        empty = tempfile.mkdtemp(prefix="m04-no-git-")
        try:
            self.assertEqual(code_version(empty) if not _inside_git(empty) else "", "")
        finally:
            shutil.rmtree(empty, ignore_errors=True)
        _git(self.repo, "init", "-q")
        path = os.path.join(self.repo, "module.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("A = 1\n")
        _git(self.repo, "add", "module.py")
        _git(self.repo, "commit", "-q", "-m", "one")
        clean = code_version(self.repo)
        self.assertTrue(clean)
        self.assertNotIn(DIRTY_MARKER, clean)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("A = 2\n")
        dirty_two = code_version(self.repo)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("A = 3\n")
        dirty_three = code_version(self.repo)
        self.assertTrue(dirty_two.startswith(clean + DIRTY_MARKER))
        self.assertEqual(len(dirty_two.split(DIRTY_MARKER)[1]), 12)
        self.assertNotEqual(dirty_two, dirty_three)                        # two dirty states differ
        self.assertTrue(is_known(clean) and is_known(dirty_two) and is_known(""))
        self.assertFalse(is_known(clean + DIRTY_MARKER + "unknown"))
        # Only CODE counts: a changed document leaves the version clean (review F6).
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("A = 1\n")
        notes = os.path.join(self.repo, "notes.md")
        with open(notes, "w", encoding="utf-8") as handle:
            handle.write("one\n")
        _git(self.repo, "add", "notes.md")
        _git(self.repo, "commit", "-q", "-m", "notes")
        with open(notes, "w", encoding="utf-8") as handle:
            handle.write("two\n")
        self.assertNotIn(DIRTY_MARKER, code_version(self.repo))

    def test_the_version_of_some_paths_ignores_unrelated_commits(self):
        from src.research.code_version import DIRTY_MARKER, code_version_of
        _git(self.repo, "init", "-q")
        os.makedirs(os.path.join(self.repo, "pkg"))
        for name, text in (("pkg/a.py", "A = 1\n"), ("other.md", "x\n")):
            with open(os.path.join(self.repo, name), "w", encoding="utf-8") as handle:
                handle.write(text)
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "one")
        before = code_version_of(["pkg"], self.repo)
        self.assertTrue(before.startswith("tree:"))
        with open(os.path.join(self.repo, "other.md"), "w", encoding="utf-8") as handle:
            handle.write("y\n")
        _git(self.repo, "commit", "-q", "-am", "unrelated")
        self.assertEqual(code_version_of(["pkg"], self.repo), before)        # a docs commit changes nothing
        with open(os.path.join(self.repo, "pkg/a.py"), "w", encoding="utf-8") as handle:
            handle.write("A = 2\n")
        self.assertTrue(code_version_of(["pkg"], self.repo).startswith(before + DIRTY_MARKER))
        self.assertEqual(code_version_of(["missing"], self.repo), "")

    def test_all_four_lineage_writers_use_the_shared_helper(self):
        for relative in ("src/experiments/engine.py", "src/modeling/promotion.py",
                         "src/challengers/evaluation.py", "src/challengers/registry.py",
                         "src/autoresearch/candidates.py"):
            source = _source(relative)
            self.assertIn("src.research.code_version", source, relative)
            self.assertNotIn('["git", "rev-parse", "--short", "HEAD"]', source, relative)


def _inside_git(path):
    try:
        return subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=path,
                              capture_output=True, text=True).returncode == 0
    except OSError:
        return False


class TestCacheKeyedOnCodeVersion(unittest.TestCase):
    def test_an_experiment_run_under_new_code_is_not_served_from_cache(self):
        from tests.experiments.test_engine_and_safety import an_experiment, build_conn
        from src.experiments import engine
        conn = build_conn()
        try:
            experiment = an_experiment()
            engine.save_experiment(conn, experiment)
            def run_and_save():
                record, result = engine.run(conn, experiment, seed=5)
                engine.save_run(conn, record, result)
                return record
            with mock.patch.object(engine, "code_version", return_value="aaa1111"):
                first = run_and_save()
                same = run_and_save()
            with mock.patch.object(engine, "code_version", return_value="bbb2222"):
                changed = run_and_save()
            self.assertFalse(first.cache_hit)
            self.assertTrue(same.cache_hit)
            self.assertFalse(changed.cache_hit)
            self.assertEqual(changed.code_version, "bbb2222")              # the EXECUTING code
        finally:
            conn.close()

    def test_a_challenger_run_under_new_code_is_not_served_from_cache(self):
        from tests.challengers.test_challenger_lifecycle import a_challenger, a_database
        from src.challengers import evaluation
        conn = a_database()
        try:
            challenger = a_challenger(conn)
            with mock.patch.object(evaluation, "_current_code_version", return_value="aaa1111"):
                evaluation.evaluate(conn, challenger)
                same, _ = evaluation.evaluate(conn, challenger)
            with mock.patch.object(evaluation, "_current_code_version", return_value="bbb2222"):
                changed, _ = evaluation.evaluate(conn, challenger)
            self.assertTrue(same["cache_hit"])
            self.assertFalse(changed["cache_hit"])
            self.assertEqual(changed["code_version"], "bbb2222")
        finally:
            conn.close()


# ======================================================================
# QB-129: a challenger is not evaluated on its origin's selection window
# ======================================================================

class TestChallengerOriginWindow(unittest.TestCase):
    def test_overlap_with_the_origin_window_is_refused(self):
        from tests.challengers.test_challenger_lifecycle import a_challenger, a_database
        from src.autoresearch import governance
        from src.challengers import evaluation
        conn = a_database()
        try:
            challenger = a_challenger(conn)
            governance.record_window_use(conn, starts_at="2026-06-01", ends_at="2028-12-31",
                                         experiment_id=challenger.experiment_id, cycle_id="cyc-1")
            run, result = evaluation.evaluate(conn, challenger, allow_cache=False)
            self.assertIsNone(result)
            self.assertEqual(run["status"], "failed")
            self.assertIn("originating experiment", run["error"])
        finally:
            conn.close()

    def test_an_earlier_origin_window_is_allowed_and_an_unknown_one_is_disclosed(self):
        from tests.challengers.test_challenger_lifecycle import a_challenger, a_database
        from src.autoresearch import governance
        from src.challengers import evaluation
        conn = a_database()
        try:
            challenger = a_challenger(conn)
            _run, unknown = evaluation.evaluate(conn, challenger, allow_cache=False)
            self.assertTrue(any("QB-129" in text for text in unknown.limitations))
            governance.record_window_use(conn, starts_at="2026-01-01", ends_at="2026-02-01",
                                         experiment_id=challenger.experiment_id, cycle_id="cyc-1")
            self.assertEqual(governance.origin_test_window(conn, challenger.experiment_id),
                             ("2026-01-01", "2026-02-01"))
            _run, known = evaluation.evaluate(conn, challenger, allow_cache=False)
            self.assertIsNotNone(known)
            self.assertFalse(any("QB-129" in text for text in known.limitations))
        finally:
            conn.close()


# ======================================================================
# QB-130 / QB-131 / QB-132: governance
# ======================================================================

class TestGovernance(unittest.TestCase):
    def setUp(self):
        from src.data_access.autoresearch_schema import initialize_autoresearch_schema
        self.conn = sqlite3.connect(":memory:")
        initialize_autoresearch_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_overlapping_windows_count_as_reuse(self):
        from src.autoresearch import governance as g
        g.record_window_use(self.conn, starts_at="2026-01-01", ends_at="2026-03-31")
        g.record_window_use(self.conn, starts_at="2025-01-01", ends_at="2025-02-01")
        self.assertEqual(g.WINDOW_USE_METHOD, g.WINDOW_USE_OVERLAP_V1)
        self.assertEqual(g.window_use_count(self.conn, "2026-03-01", "2026-06-30"), 1)
        self.assertEqual(g.window_use_count(self.conn, "2026-03-01", "2026-06-30",
                                            method=g.WINDOW_USE_EXACT_KEY_V1), 0)   # the old blind spot
        self.assertEqual(g.window_use_count(self.conn, "2026-01-01", "2026-03-31"), 1)
        self.assertEqual(g.window_use_count(self.conn, "2027-01-01", "2027-02-01"), 0)

    def test_a_missing_bound_is_refused_when_protected_windows_exist(self):
        from src.autoresearch import governance as g
        g.assert_window_allowed(self.conn, starts_at=None, ends_at="2026-05-01")   # nothing protected
        g.declare_window(self.conn, label="holdout", starts_at="2026-06-01", ends_at="2026-07-01")
        for start, end in ((None, "2026-05-01"), ("2026-01-01", None), ("", "")):
            with self.assertRaises(g.ProtectedWindowRefused):
                g.assert_window_allowed(self.conn, starts_at=start, ends_at=end)
        g.assert_window_allowed(self.conn, starts_at="2026-01-01", ends_at="2026-05-01")

    def test_later_state_and_unclassified_fields_are_refused(self):
        from src.autoresearch import governance as g
        for condition in ({"model_status": "active"}, {"quality": "validated"},
                          {"a_new_column": 1}):
            with self.assertRaises(g.LeakageRefused):
                g.assert_decision_time(condition)
        g.assert_decision_time({"event_type": "earnings", "horizon": "5d"})
        self.assertFalse(g.LATER_STATE_FIELDS & g.DECISION_TIME_FIELDS)


# ======================================================================
# QB-190: the one non-additive migration never commits a caller's work
# ======================================================================

class TestRebuildInsideATransaction(unittest.TestCase):
    def test_pending_work_is_never_committed_by_the_rebuild(self):
        from tests.data_access.test_model_evaluations_nullability import OLD_MODEL_EVALUATIONS_DDL
        from src.data_access.model_schema import initialize_model_schema
        handle, path = tempfile.mkstemp(suffix=".sqlite")
        os.close(handle)
        try:
            conn = sqlite3.connect(path)
            conn.execute(OLD_MODEL_EVALUATIONS_DDL)
            conn.execute("CREATE TABLE caller (x INTEGER)")
            conn.commit()
            conn.execute("INSERT INTO caller VALUES (1)")
            self.assertTrue(conn.in_transaction)
            with self.assertRaises(RuntimeError):
                initialize_model_schema(conn)
            conn.rollback()
            conn.close()
            conn = sqlite3.connect(path)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM caller").fetchone()[0], 0)
            initialize_model_schema(conn)                                   # outside a transaction: migrates
            notnull = {row[1]: row[3] for row in conn.execute("PRAGMA table_info(model_evaluations)")}
            self.assertEqual(notnull["beats_all_baselines"], 0)
            conn.close()
        finally:
            for suffix in ("", "-journal", "-wal", "-shm"):
                try:
                    os.remove(path + suffix)
                except OSError:
                    pass


# ======================================================================
# QB-249: feature cache keyed on the context, not only instrument/cutoff
# ======================================================================

class TestFeatureCacheContext(unittest.TestCase):
    def test_two_contexts_at_one_cutoff_do_not_share_a_value(self):
        from tests.features.test_features import CUTOFF, Event, context
        from src.features.engine import FeatureEngine
        from src.features.library import build_default_registry
        engine = FeatureEngine(build_default_registry())
        events = [Event(CUTOFF - timedelta(days=10), "earnings"), Event(CUTOFF - timedelta(days=40), "earnings")]
        first = context(events=events)
        first.metadata["event_type"] = "earnings"
        second = context(events=events)
        second.metadata["event_type"] = "merger"
        a = engine.compute_one("event.novelty_365d", first).value
        b = engine.compute_one("event.novelty_365d", second).value
        self.assertAlmostEqual(a, 1.0 / 3.0, places=5)
        self.assertEqual(b, 1.0)                                           # used to be served a's value
        self.assertEqual(engine.compute_one("event.novelty_365d", first).value, a)   # still cached

    def test_definitions_unchanged_and_only_context_readers_are_context_keyed(self):
        from tests.features.test_features import context
        from src.features.engine import CONTEXT_KEYED_FEATURES, FeatureEngine
        from src.features.library import build_default_registry
        registry = build_default_registry()
        for feature_id in ("event.confidence", "event.independent_source_count", "event.novelty_365d"):
            self.assertEqual(registry.get(feature_id).version, "v1", feature_id)   # definition unchanged
        self.assertEqual(CONTEXT_KEYED_FEATURES, {"event.confidence", "event.independent_source_count",
                                                  "event.novelty_365d"})
        engine = FeatureEngine(registry)
        first, second = context(), context()
        first.metadata["event_type"], second.metadata["event_type"] = "earnings", "merger"
        engine.compute_one("technical.rsi_14", first)
        hits = engine.cache_hits
        engine.compute_one("technical.rsi_14", second)
        self.assertEqual(engine.cache_hits, hits + 1)        # instrument/cutoff features keep their cache


# ======================================================================
# QB-255: RSI is the simple-average variant (documented, unchanged)
# ======================================================================

class TestRsiKnownAnswer(unittest.TestCase):
    def _context(self, prices):
        from tests.features.test_features import CUTOFF, Candle, context
        return context(candles=[Candle(CUTOFF - timedelta(days=len(prices) - 1 - i), p)
                                for i, p in enumerate(prices)])

    def test_simple_average_rsi(self):
        from src.features.engine import FeatureEngine
        from src.features.library import build_default_registry
        tail = [100.0]
        for i in range(14):
            tail.append(tail[-1] + (2.0 if i % 2 == 0 else -1.0))         # 7 gains of 2, 7 losses of 1
        engine = FeatureEngine(build_default_registry())
        value = engine.compute_one("technical.rsi_14", self._context(tail), use_cache=False).value
        self.assertAlmostEqual(value, 66.6667, places=4)                   # 100 - 100/(1 + 1.0/0.5)
        # Wilder smoothing would depend on the earlier history; this does not.
        history = [50.0 + 3 * (i % 5) for i in range(30)]
        longer = engine.compute_one("technical.rsi_14", self._context(history + tail), use_cache=False).value
        self.assertAlmostEqual(longer, value, places=6)

    def test_the_description_no_longer_claims_wilder(self):
        from src.features.library import build_default_registry
        definition = build_default_registry().get("technical.rsi_14")
        self.assertIn("not Wilder", definition.formula)


# ======================================================================
# QB-253: the duplicate-comparison audit is read-only and exact
# ======================================================================

class TestDuplicateComparisonAudit(unittest.TestCase):
    def setUp(self):
        handle, self.path = tempfile.mkstemp(suffix=".sqlite")
        os.close(handle)

    def tearDown(self):
        for suffix in ("", "-journal", "-wal", "-shm"):
            try:
                os.remove(self.path + suffix)
            except OSError:
                pass

    def _seed(self):
        from tests.experiments.test_engine_and_safety import an_experiment, build_conn
        from src.experiments import engine
        memory = build_conn()
        disk = sqlite3.connect(self.path)
        memory.backup(disk)
        memory.close()
        names = []
        for index, statement in enumerate(("first wording", "second wording", "third wording")):
            experiment = an_experiment()
            experiment.experiment_id = f"exp-dup-{index}"
            experiment.hypothesis.statement = statement
            engine.save_experiment(disk, experiment)
            names.append(experiment.experiment_id)
        for experiment_id in names[:2]:
            record, result = engine.run(disk, engine_load(disk, experiment_id), seed=3, allow_cache=False)
            engine.save_run(disk, record, result)
        disk.commit()
        disk.close()
        return names

    def test_groups_match_the_integrity_check_and_the_file_is_untouched(self):
        from scripts import audit_duplicate_comparisons as audit_script
        from src.experiments import api
        self._seed()
        conn = sqlite3.connect(self.path)
        expected = api.integrity_check(conn)["duplicate_comparisons"]
        for (experiment_id,) in conn.execute("SELECT experiment_id FROM experiments"):
            record = dict(zip(audit_script.KEY_COLUMNS, conn.execute(
                f"SELECT {', '.join(audit_script.KEY_COLUMNS)} FROM experiments WHERE experiment_id = ?",
                (experiment_id,)).fetchone()))
            self.assertEqual(audit_script.comparison_key(record), api.load(conn, experiment_id).comparison_fingerprint)
        conn.close()
        with open(self.path, "rb") as handle:
            before = hashlib.sha256(handle.read()).hexdigest()
        out = tempfile.mkdtemp(prefix="m04-audit-")
        try:
            with mock.patch("sys.stdout"):
                self.assertEqual(audit_script.main(["--db", self.path, "--out", out]), 0)
            reports = [name for name in os.listdir(out) if name.endswith(".json")]
            self.assertEqual(len(reports), 1)
            with open(os.path.join(out, reports[0]), encoding="utf-8") as handle:
                report = json.load(handle)
        finally:
            shutil.rmtree(out, ignore_errors=True)
        with open(self.path, "rb") as handle:
            self.assertEqual(hashlib.sha256(handle.read()).hexdigest(), before)
        group = next(g for g in report["groups"] if {m["experiment_id"] for m in g["members"]} >=
                     {"exp-dup-0", "exp-dup-1", "exp-dup-2"})
        self.assertEqual(group["cause"], "same comparison, not all run")   # exp-dup-2 never ran
        self.assertEqual(report["redundant"], expected)
        self.assertGreaterEqual(expected, 2)

    def test_the_protected_experiment_is_never_read(self):
        from scripts import audit_duplicate_comparisons as audit_script
        self._seed()
        conn = sqlite3.connect(self.path)
        conn.execute("UPDATE experiments SET experiment_id = 'exp-d20-reversal-anchor-v2-protected' "
                     "WHERE experiment_id = 'exp-dup-2'")
        conn.commit()
        report = audit_script.audit(conn)
        conn.close()
        members = {m["experiment_id"] for g in report["groups"] for m in g["members"]}
        self.assertNotIn("exp-d20-reversal-anchor-v2-protected", members)
        self.assertIn("d20", audit_script.PROTECTED_EXPERIMENT_SQL)

    def test_the_audit_never_writes(self):
        source = _source("scripts/audit_duplicate_comparisons.py")
        self.assertIn("apply=False", source)
        self.assertIn("PRAGMA query_only = ON", source)
        for verb in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ", ".commit("):
            self.assertNotIn(verb, source)


def engine_load(conn, experiment_id):
    from src.experiments import api
    return api.load(conn, experiment_id)


if __name__ == "__main__":
    unittest.main()
