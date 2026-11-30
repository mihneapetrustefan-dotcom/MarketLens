"""
tests/safety/test_m03_writers.py
------------------------------------
Mission M03, Phase 1 (WP-2): append-only and idempotent writers.

Every test is hermetic: in-memory SQLite or a temporary directory, no
network, no broker, no protected path. Each names the backlog item it
proves.
"""

import gzip
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)

from src.data_access import connection as dbc  # noqa: E402
from src.data_access import unique_index_migrations as uim  # noqa: E402
from src.safety.protected_paths import ProtectedPathError  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def _temp_db(test):
    folder = tempfile.mkdtemp(prefix="m03_wp2_")
    test.addCleanup(shutil.rmtree, folder, True)
    return os.path.join(folder, "work.db"), folder


# ======================================================================
# QB-189 -- shared connection helper
# ======================================================================

class TestConnectionHelper(unittest.TestCase):

    def test_apply_sets_busy_timeout_and_foreign_keys(self):
        path, _ = _temp_db(self)
        sqlite3.connect(path).close()
        conn = dbc.open_pipeline_db(path, apply=True)
        self.addCleanup(conn.close)
        self.assertEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], dbc.BUSY_TIMEOUT_MS)
        self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_a_dry_run_stays_read_only(self):
        path, _ = _temp_db(self)
        sqlite3.connect(path).close()
        conn = dbc.open_pipeline_db(path, apply=False)
        self.addCleanup(conn.close)
        with self.assertRaises(sqlite3.OperationalError):
            conn.execute("CREATE TABLE x (a)")

    def test_a_scratch_dry_run_never_reaches_the_file(self):
        path, _ = _temp_db(self)
        sqlite3.connect(path).close()
        before = open(path, "rb").read()
        conn = dbc.open_pipeline_db(path, apply=False, scratch=True)
        conn.execute("CREATE TABLE x (a)")
        conn.commit()
        conn.close()
        self.assertEqual(open(path, "rb").read(), before)

    def test_the_m02_guard_still_refuses_a_protected_path(self):
        folder = tempfile.mkdtemp(prefix="m03_guard_")
        self.addCleanup(shutil.rmtree, folder, True)
        protected = os.path.join(folder, "data", "marketlens.db")
        with self.assertRaises(ProtectedPathError):
            dbc.open_pipeline_db(protected, apply=False)

    def test_foreign_key_check_is_report_only(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.executescript("CREATE TABLE p (id TEXT PRIMARY KEY);"
                           "CREATE TABLE c (id TEXT, p TEXT REFERENCES p(id));"
                           "INSERT INTO c VALUES ('c1', 'missing');")
        count, rows = dbc.foreign_key_report(conn)
        self.assertEqual(count, 1)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM c").fetchone()[0], 1)   # nothing deleted

    def test_transaction_rolls_back_on_error(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE t (a)")
        conn.commit()
        with self.assertRaises(RuntimeError):
            with dbc.transaction(conn):
                conn.execute("INSERT INTO t VALUES (1)")
                raise RuntimeError("boom")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM t").fetchone()[0], 0)

    def test_no_stage_script_opens_its_database_with_bare_sqlite_connect(self):
        """QB-189 closure: static, over the stage scripts M03 adopted."""
        import ast
        for name in ("fuse_events", "build_research_observations", "compute_features",
                     "build_event_studies", "cache_price_candles", "migrate_unique_indexes",
                     "migrate_news_to_canonical", "data_health_report"):
            path = os.path.join(ROOT, "scripts", f"{name}.py")
            tree = ast.parse(open(path, encoding="utf-8").read())
            bare = [n.lineno for n in ast.walk(tree)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr == "connect" and isinstance(n.func.value, ast.Name)
                    and n.func.value.id == "sqlite3"]
            self.assertEqual(bare, [], f"{name}: bare sqlite3.connect at {bare}")
            self.assertIn("open_pipeline_db", open(path, encoding="utf-8").read(), name)


# ======================================================================
# QB-044, QB-045, QB-046, QB-054 -- fusion
# ======================================================================

class FusionCase(unittest.TestCase):
    """
    Three reports about one acquisition -- an attribute conflict and a denial
    -- fused by the REAL engine and written by `fuse_events.persist`. Each
    "run" is a fresh FusionEngine over fresh report objects, exactly as a
    scheduled run starts from an empty in-memory state.
    """

    def setUp(self):
        from src.data_access.event_repository import initialize_event_schema
        from src.data_access.fusion_schema import initialize_fusion_schema
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        initialize_event_schema(self.conn)
        initialize_fusion_schema(self.conn)

    @staticmethod
    def reports():
        from tests.fusion.test_fusion_engine import JAN, make_report
        from src.events.taxonomy import EventType
        return [
            make_report("r1", EventType.ACQUISITION, ("x", "y"), title="X to acquire Y",
                        attributes={"deal_value": "2000000000"}),
            make_report("r2", EventType.ACQUISITION, ("x", "y"), title="X to acquire Y in big deal",
                        attributes={"deal_value": "3000000000"}, moment=JAN + timedelta(hours=1),
                        source_name="CNBC"),
            make_report("r3", EventType.ACQUISITION, ("x", "y"), title="X denies acquisition discussions",
                        description="X denies the talks.", moment=JAN + timedelta(days=1),
                        source_name="Bloomberg"),
        ]

    def run_fusion(self, **engine_kwargs):
        import scripts.fuse_events as fuse
        from src.fusion.engine import FusionEngine
        engine = FusionEngine(**engine_kwargs)
        engine.process_batch(self.reports())
        fuse.persist(self.conn, engine, loaded_report_ids={"r1", "r2", "r3"})
        return engine

    def snapshot(self):
        out = {}
        for table in ("canonical_events", "canonical_event_participants", "canonical_event_reports",
                      "fusion_decisions", "fusion_contradictions", "fusion_review_cases",
                      "canonical_event_corroboration", "canonical_event_identity"):
            out[table] = sorted(map(tuple, self.conn.execute(f"SELECT * FROM {table}")))
        return out

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()


class TestFusionIdempotency(FusionCase):

    def test_two_runs_leave_every_fusion_table_identical(self):
        """QB-054 closure (fusion_timeline excluded under D5)."""
        self.run_fusion()
        self.assertGreater(self.query("SELECT COUNT(*) FROM fusion_contradictions")[0][0], 0,
                           "the fixture must produce contradictions")
        self.assertGreater(self.query("SELECT COUNT(*) FROM fusion_review_cases")[0][0], 0,
                           "the fixture must produce a review case")
        first = self.snapshot()
        self.run_fusion()
        self.assertEqual(self.snapshot(), first)

    def test_contradiction_ids_are_deterministic_and_not_duplicated(self):
        """QB-044 closure."""
        self.run_fusion()
        ids = sorted(r[0] for r in self.query("SELECT contradiction_id FROM fusion_contradictions"))
        self.run_fusion()
        self.run_fusion()
        self.assertEqual(sorted(r[0] for r in self.query("SELECT contradiction_id FROM fusion_contradictions")),
                         ids)
        self.assertTrue(ids and all(i.startswith("con-") for i in ids))

    def test_a_resolved_review_case_and_its_created_at_survive_a_rerun(self):
        """QB-045 closure."""
        self.run_fusion()
        review_id, created_at = self.query("SELECT review_id, created_at FROM fusion_review_cases "
                                           "ORDER BY review_id")[0]
        self.conn.execute("UPDATE fusion_review_cases SET resolved = 1 WHERE review_id = ?", (review_id,))
        self.conn.commit()
        self.run_fusion()
        self.assertEqual(self.query("SELECT resolved, created_at FROM fusion_review_cases WHERE review_id = ?",
                                    (review_id,)), [(1, created_at)])

    def test_a_resolution_persists_and_drives_corroboration_v2_only(self):
        """QB-046: a resolved denial no longer forces CONTRADICTED under v2; v1 is unchanged."""
        from src.fusion.resolutions import record_resolution
        self.run_fusion()
        denied = self.query("SELECT canonical_event_id FROM fusion_contradictions "
                            "WHERE contradiction_type IN ('direct_denial','retraction','cancellation')")
        self.assertTrue(denied, "the fixture must produce a denial")
        v1_before = self.query("SELECT canonical_event_id, corroboration_state FROM canonical_events "
                               "ORDER BY canonical_event_id")
        v2_before = dict(self.query("SELECT canonical_event_id, corroboration_state "
                                    "FROM canonical_event_corroboration"))
        self.assertIn(v2_before[denied[0][0]], ("contradicted", "retracted"))
        for (cid,) in self.query("SELECT contradiction_id FROM fusion_contradictions"):
            record_resolution(self.conn, cid, resolved=True, resolved_by="test", note="false positive")
        self.conn.commit()
        self.run_fusion()
        self.assertEqual(self.query("SELECT canonical_event_id, corroboration_state FROM canonical_events "
                                    "ORDER BY canonical_event_id"), v1_before, "v1 must not change")
        v2 = dict(self.query("SELECT canonical_event_id, corroboration_state FROM canonical_event_corroboration "
                             "WHERE derivation_version = 'corroboration-v2'"))
        self.assertNotIn(v2[denied[0][0]], ("contradicted", "retracted"))
        self.assertGreater(self.query("SELECT COUNT(*) FROM fusion_contradiction_resolutions")[0][0], 0)

    def test_the_legacy_duplicate_view_collapses_duplicates(self):
        self.run_fusion()
        row = self.query("SELECT canonical_event_id, contradiction_type, field_name, description, detected_at "
                         "FROM fusion_contradictions ORDER BY contradiction_id LIMIT 1")[0]
        self.conn.execute("INSERT INTO fusion_contradictions VALUES ('con-legacy-uuid',?,?,?,?,?)", tuple(row))
        self.conn.commit()
        groups = self.query("SELECT stored_rows FROM fusion_contradictions_dedup_v1 "
                            "WHERE canonical_event_id = ? AND contradiction_type = ? "
                            "AND COALESCE(field_name,'') = COALESCE(?,'') AND COALESCE(description,'') = "
                            "COALESCE(?, '')", (row[0], row[1], row[2], row[3]))
        self.assertEqual(groups, [(2,)])

    def test_denial_markers_v2_does_not_force_a_marginal_merge(self):
        """QB-047: under v2 the denial is not attached on a marginal score by force."""
        from src.fusion.engine import FusionEngine
        v1 = FusionEngine()
        v1.process_batch(self.reports())
        v2 = FusionEngine(denial_markers_version="denial-markers-v2")
        v2.process_batch(self.reports())
        self.assertGreaterEqual(len(v2.canonical_events), len(v1.canonical_events))

    def test_denial_markers_v2_is_refused_with_apply(self):
        """QB-047: v2 would rewrite the v1 canonical rows; it is a dry-run comparison only."""
        from scripts.fuse_events import main as fuse_main
        path, _ = _temp_db(self)
        sqlite3.connect(path).close()
        argv = sys.argv
        sys.argv = ["x", "--db", path, "--apply", "--denial-markers", "denial-markers-v2"]
        try:
            self.assertEqual(fuse_main(), 2)
        finally:
            sys.argv = argv


# ======================================================================
# QB-192, QB-191, QB-079 -- research tables
# ======================================================================

def _research_db():
    from src.data_access.research_schema import initialize_research_schema
    conn = sqlite3.connect(":memory:")
    initialize_research_schema(conn)
    return conn


def _observation(labels, features=()):
    from src.domain.research_models import LabelValue
    outcomes = SimpleNamespace(labels={l[0]: LabelValue(name=l[0], value=l[1], measured_at=NOW,
                                                        window_name=l[0].split(".")[0]) for l in labels})
    return outcomes


class TestStage6Labels(unittest.TestCase):

    def setUp(self):
        import scripts.build_research_observations as stage6
        self.stage6 = stage6
        self.conn = _research_db()
        self.addCleanup(self.conn.close)

    def persist(self, labels):
        obs = mock.MagicMock()
        obs.observation_id = "obs-1"
        obs.information = None
        obs.outcomes = _observation(labels)
        obs.quality.level.value = "valid"
        obs.quality.exclusions = []
        obs.quality.notes = []
        for name in ("event_time", "information_time", "observation_created_at", "information_cutoff"):
            setattr(obs, name, NOW)
        for name in ("event_id", "instrument_id", "benchmark_id", "event_type", "sector_id", "geography",
                     "market_regime", "event_cluster_id", "dataset_version", "label_version",
                     "feature_version"):
            setattr(obs, name, "x")
        self.stage6.persist(self.conn, obs, run_id="run-test")

    def labels(self):
        return dict(self.conn.execute("SELECT name, value_json FROM research_labels"))

    def test_a_foreign_label_survives_a_stage6_rerun(self):
        """QB-192 closure."""
        self.conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at, "
                          "window_name, label_version, calculation) VALUES "
                          "('obs-1','d1.raw_return.anchor-v2','0.5',?, 'd1','v2','anchor')", (NOW.isoformat(),))
        self.persist([("d1.raw_return", 0.01)])
        self.persist([("d1.raw_return", 0.01)])
        self.assertIn("d1.raw_return.anchor-v2", self.labels())

    def test_a_changed_recomputation_is_recorded_not_silently_replaced(self):
        self.persist([("d1.raw_return", 0.01)])
        self.persist([("d1.raw_return", 0.02)])
        rows = self.conn.execute("SELECT change, previous_value_json, new_value_json FROM research_label_revisions "
                                 "WHERE name = 'd1.raw_return'").fetchall()
        self.assertEqual(rows, [("changed", "0.01", "0.02")])

    def test_an_unchanged_recomputation_writes_no_revision(self):
        self.persist([("d1.raw_return", 0.01)])
        self.persist([("d1.raw_return", 0.01)])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM research_label_revisions").fetchone()[0], 0)

    def test_an_own_label_no_longer_produced_is_removed_with_a_revision(self):
        self.persist([("d1.raw_return", 0.01), ("d5.raw_return", 0.03)])
        self.persist([("d1.raw_return", 0.01)])
        self.assertNotIn("d5.raw_return", self.labels())
        self.assertEqual(self.conn.execute("SELECT change, previous_value_json FROM research_label_revisions "
                                           "WHERE name='d5.raw_return'").fetchall(), [("removed", "0.03")])


class TestFeatureRevisions(unittest.TestCase):

    def test_a_changed_feature_value_stays_retrievable(self):
        """QB-191 closure (owner decision Q-M03-2: revision log, key unchanged)."""
        import scripts.compute_features as stage7
        conn = _research_db()
        self.addCleanup(conn.close)
        from src.domain.research_models import FeatureNamespace

        def value(v):
            return SimpleNamespace(qualified_name="market.return_1d", namespace=FeatureNamespace.MARKET,
                                   value=v, as_of=NOW, calculation="calc", feature_version="v1",
                                   is_contemporaneous_event_attribute=False)
        stage7.persist(conn, "obs-1", {"market.return_1d": value(0.01)}, run_id="r1")
        stage7.persist(conn, "obs-1", {"market.return_1d": value(0.01)}, run_id="r2")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM research_feature_revisions").fetchone()[0], 0)
        stage7.persist(conn, "obs-1", {"market.return_1d": value(0.05)}, run_id="r3")
        rows = conn.execute("SELECT previous_value_json, new_value_json, run_id FROM research_feature_revisions"
                            ).fetchall()
        self.assertEqual(rows, [("0.01", "0.05", "r3")])
        keys = {r[1] for r in conn.execute("SELECT * FROM pragma_table_info('research_features') WHERE pk > 0")}
        self.assertEqual(keys, {"observation_id", "qualified_name"})          # key unchanged


class TestEventStudyChildRows(unittest.TestCase):

    def test_an_unusable_rerun_leaves_no_stale_child_rows(self):
        """QB-079 closure."""
        import scripts.build_event_studies as studies
        from src.data_access.impact_schema import initialize_impact_schema
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        initialize_impact_schema(conn)

        def study(with_returns):
            quality = SimpleNamespace(level=SimpleNamespace(value="good" if with_returns else "unusable"),
                                      issues=[], observations_available=1, observations_expected=1)
            ret = SimpleNamespace(method=SimpleNamespace(value="m"), price_before=1.0, price_after=1.1,
                                  raw_return=0.1, benchmark_id="b", benchmark_return=0.0, expected_return=0.0,
                                  abnormal_return=0.1, benchmark_model=None, quality=quality)
            return SimpleNamespace(event_id="e1", instrument_id="i1", benchmark_id="b", event_time=NOW,
                                   publication_time=NOW, ingestion_time=NOW, market_visibility_earliest=NOW,
                                   market_visibility_latest=NOW, visibility_basis="x", is_direct=True,
                                   quality=quality, gap=None, computed_at=NOW,
                                   returns={"d1": ret} if with_returns else {}, volume={}, volatility={})
        studies.persist(conn, study(True))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM event_study_returns").fetchone()[0], 1)
        studies.persist(conn, study(False))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM event_study_returns").fetchone()[0], 0)


# ======================================================================
# QB-082 -- pit_event_baselines
# ======================================================================

class TestPitBaselines(unittest.TestCase):

    def baseline_study(self, pre_volatility, reaction_volume):
        baseline = SimpleNamespace(
            eligible=True, reason="", sessions_used=20, latest_session=NOW, latest_close_available_at=NOW,
            stamp_known_held_back=0, pre_volatility=pre_volatility, volatility_returns=19,
            baseline_mean_volume=1000.0, baseline_std_volume=10.0, volume_sessions=20, reaction_session=NOW,
            reaction_volume=reaction_volume, reaction_volume_available_at=NOW,
            relative_volume=None if reaction_volume is None else reaction_volume / 1000.0,
            volume_zscore=None, inputs={"bars": [pre_volatility]})
        return SimpleNamespace(observation_id="obs-1", event_id="e1", instrument_id="i1", cutoff=NOW,
                               baseline=baseline, windows=[])

    def test_a_changed_pre_cutoff_bar_leaves_a_revision_and_the_final_outcome(self):
        """QB-082 closure."""
        from src.data_access.pit_schema import initialize_pit_schema
        from src.impact import pit_study
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        initialize_pit_schema(conn)
        pit_study.persist(conn, [self.baseline_study(0.02, 1500.0)], computed_at="t1")
        counts = pit_study.persist(conn, [self.baseline_study(0.02, 1500.0)], computed_at="t2")
        self.assertEqual(counts["baselines_unchanged"], 1)
        self.assertEqual(conn.execute("SELECT computed_at FROM pit_event_baselines").fetchone()[0], "t1")
        before = conn.execute("SELECT * FROM pit_event_baselines").fetchone()
        pit_study.persist(conn, [self.baseline_study(0.03, 9999.0)], computed_at="t3")
        # A FINAL row is kept whole (review finding: features, outcome and
        # digest stay consistent); the recomputation lives in the revision.
        self.assertEqual(conn.execute("SELECT * FROM pit_event_baselines").fetchone(), before)
        revision = conn.execute("SELECT outcome_kept, changed_fields_json, recomputed_row_json "
                                "FROM pit_event_baseline_revisions").fetchone()
        self.assertEqual(revision[0], 1)
        self.assertIn("pre_volatility", json.loads(revision[1]))
        self.assertEqual(json.loads(revision[2])["pre_volatility"], 0.03)
        # The same divergence on later runs is recorded once, not every run.
        pit_study.persist(conn, [self.baseline_study(0.03, 9999.0)], computed_at="t4")
        pit_study.persist(conn, [self.baseline_study(0.03, 9999.0)], computed_at="t5")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM pit_event_baseline_revisions").fetchone()[0], 1)

    def test_a_non_final_baseline_takes_the_recomputation(self):
        from src.data_access.pit_schema import initialize_pit_schema
        from src.impact import pit_study
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        initialize_pit_schema(conn)
        pit_study.persist(conn, [self.baseline_study(0.02, None)], computed_at="t1")
        pit_study.persist(conn, [self.baseline_study(0.03, 1500.0)], computed_at="t2")
        self.assertEqual(conn.execute("SELECT pre_volatility, reaction_volume FROM pit_event_baselines"
                                      ).fetchone(), (0.03, 1500.0))
        self.assertEqual(conn.execute("SELECT outcome_kept FROM pit_event_baseline_revisions").fetchone()[0], 0)


# ======================================================================
# QB-118 -- outcome agreement predicate
# ======================================================================

class TestOutcomeAgreement(unittest.TestCase):

    def measurement(self, abnormal, digest):
        from src.domain.outcome_models import OutcomeMeasurement, OutcomeStatus, SubjectKind, parse_horizons
        return OutcomeMeasurement(
            subject_kind=SubjectKind.SIGNAL, subject_id="sig-1", horizon=parse_horizons(["5d"])[0],
            method_version="v2", status=OutcomeStatus.AVAILABLE, simple_return=0.02,
            reference_at=NOW - timedelta(days=7), end_at=NOW, abnormal_return=abnormal,
            inputs_digest=digest, computed_at=NOW)

    def test_a_benchmark_only_change_produces_a_revision(self):
        """QB-118 closure."""
        from src.outcomes import pipeline
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        pipeline.save(conn, [self.measurement(0.004, "d-1")])
        report = {}
        pipeline.save(conn, [self.measurement(0.012, "d-2")], rescore_reason="benchmark revised", report=report)
        self.assertEqual(report["revisions"], 1)
        self.assertEqual(conn.execute("SELECT abnormal_return FROM outcome_measurements").fetchone()[0], 0.004)
        report = {}
        pipeline.save(conn, [self.measurement(0.004, "d-1")], report=report)
        self.assertEqual(report["confirmed"], 1)


# ======================================================================
# QB-120 -- attribution
# ======================================================================

from tests.attribution.test_engine_and_leakage import PersistenceCase  # noqa: E402


class TestAttributionV2(PersistenceCase):

    def primaries(self, method):
        return self.conn.execute("SELECT error_type FROM error_attributions WHERE method_version = ? "
                                 "AND role = 'primary'", (method,)).fetchall()

    def test_pending_then_available_is_rediagnosed_under_v2(self):
        """QB-120 closure: diagnosed on the next scheduled run (no --recompute)."""
        self.add_outcome(status="pending", direction_result="insufficient_data", simple_return=None)
        self.go(method_version="attribution-v2")
        pending_primary = self.primaries("attribution-v2")
        self.add_outcome(status="available")
        self.go(method_version="attribution-v2")
        after = self.primaries("attribution-v2")
        self.assertEqual(len(after), 1, "at most one primary per subject")
        self.assertNotEqual(after, pending_primary)
        self.assertEqual(self.count("error_attribution_revisions"), 1)
        # settled now: a third run does not touch it
        self.go(method_version="attribution-v2")
        self.assertEqual(self.count("error_attribution_revisions"), 1)

    def test_v1_scheduled_behaviour_is_unchanged(self):
        self.add_outcome(status="pending", direction_result="insufficient_data", simple_return=None)
        self.go()
        before = self.primaries("v1")
        self.add_outcome(status="available")
        self.go()
        self.assertEqual(self.primaries("v1"), before)

    def test_recompute_leaves_exactly_one_primary(self):
        self.add_outcome(status="pending", direction_result="insufficient_data", simple_return=None)
        self.go()
        self.add_outcome(status="available")
        self.go(recompute=True)
        self.assertEqual(len(self.primaries("v1")), 1)
        self.assertEqual(self.count("error_attribution_revisions"), 1)


# ======================================================================
# QB-123 -- memory
# ======================================================================

class TestMemoryV2(unittest.TestCase):

    def outcome(self, method_version="v1"):
        return {"subject_kind": "signal", "subject_id": "sig-1", "horizon": "5d", "method_version": method_version,
                "status": "available", "window_end": NOW.isoformat(), "simple_return": 0.01,
                "direction_result": "hit", "expected_direction": "long"}

    def test_v1_ids_are_unchanged_and_v2_ids_include_the_versions(self):
        from src.domain.memory_models import experience_id_for
        v1 = experience_id_for("signal", "sig-1", "5d", "v1")
        self.assertEqual(v1, experience_id_for("signal", "sig-1", "5d", "v1", "v2", "attribution-v2"))
        a = experience_id_for("signal", "sig-1", "5d", "memory-v2", "v1", "v1")
        b = experience_id_for("signal", "sig-1", "5d", "memory-v2", "v2", "v1")
        self.assertNotEqual(a, b)

    def test_v1_and_v2_outcome_experiences_coexist(self):
        from src.memory.experience import build_experience, save
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        attribution = {"primary": "timing", "basis_outcome_status": "available"}
        save(conn, [build_experience(self.outcome("v1"), attribution=attribution, memory_version="memory-v2"),
                    build_experience(self.outcome("v2"), attribution=attribution, memory_version="memory-v2")])
        # memory-v2 rows live in their own table, keyed by both versions; the
        # v1 table (PK without the outcome version) is never written by v2.
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM trading_experiences_v2").fetchone()[0], 2)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM trading_experiences").fetchone()[0], 0)

    def test_unknown_primary_from_an_unsettled_outcome_is_incomplete(self):
        from src.domain.memory_models import ExperienceQuality
        from src.memory.experience import build_experience
        pending = build_experience(self.outcome(), attribution={"primary": "unknown",
                                                                "basis_outcome_status": "pending"},
                                   memory_version="memory-v2")
        self.assertIs(pending.quality, ExperienceQuality.INCOMPLETE)
        legacy = build_experience(self.outcome(), attribution={"primary": "unknown"}, memory_version="v1")
        self.assertIsNot(legacy.quality, ExperienceQuality.INCOMPLETE)    # v1 rule unchanged

    def test_a_changed_rebuild_is_auditable(self):
        from src.memory.experience import build_experience, save
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        save(conn, [build_experience(self.outcome(), attribution={"primary": "timing"})])
        save(conn, [build_experience(self.outcome(), attribution={"primary": "timing"})])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM trading_experience_revisions").fetchone()[0], 0)
        save(conn, [build_experience(self.outcome(), attribution={"primary": "sizing"})])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM trading_experience_revisions").fetchone()[0], 1)


# ======================================================================
# QB-195 -- execution fills
# ======================================================================

class TestExecutionFills(unittest.TestCase):

    def setUp(self):
        from src.data_access.execution_schema import initialize_execution_schema
        from src.data_access.execution_repository import ExecutionRepository
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        initialize_execution_schema(self.conn)
        self.repo = ExecutionRepository(self.conn)

    def fill(self, fill_id, idem="", commission=0.0, quantity=50.0):
        from src.domain.broker_models import CanonicalOrderSide, ExecutionFill
        return ExecutionFill(fill_id=fill_id, order_id="o1", broker_id="ibkr", account_id="[REDACTED]",
                             instrument_id="i1", side=CanonicalOrderSide.BUY, quantity=quantity, price=10.0,
                             filled_at=NOW, idempotency_key=idem, commission=commission)

    def rows(self):
        return self.conn.execute("SELECT fill_id, quantity, commission FROM execution_fills ORDER BY fill_id"
                                 ).fetchall()

    def test_two_partial_fills_without_execution_ids_are_both_stored(self):
        """QB-195 closure (mapper fallback id)."""
        from src.execution.adapters.ibkr.mapper import fallback_fill_id
        first = {"orderId": "7", "trade_time_r": 1, "size": 50, "price": 10.0, "side": "B"}
        second = {"orderId": "7", "trade_time_r": 2, "size": 50, "price": 10.0, "side": "B"}
        self.assertNotEqual(fallback_fill_id(first), fallback_fill_id(second))
        self.assertEqual(fallback_fill_id(first), fallback_fill_id(dict(first, commission=1.0)))
        self.repo._save_fills([self.fill(fallback_fill_id(first)), self.fill(fallback_fill_id(second))])
        self.assertEqual(len(self.rows()), 2)

    def test_an_idempotency_conflict_never_deletes_the_stored_fill(self):
        self.repo._save_fills([self.fill("f1", idem="exec-1")])
        self.repo._save_fills([self.fill("f2", idem="exec-1", quantity=99.0)])
        self.assertEqual(self.rows(), [("f1", 50.0, 0.0)])
        self.assertEqual(len(self.repo.fill_conflicts), 1)

    def test_only_commission_fields_are_updated_on_a_resave(self):
        self.repo._save_fills([self.fill("f1", idem="exec-1")])
        self.repo._save_fills([self.fill("f1", idem="exec-1", commission=1.25, quantity=77.0)])
        self.assertEqual(self.rows(), [("f1", 50.0, 1.25)])

    def test_a_replay_without_commission_never_resets_a_recorded_one(self):
        """Review finding: a zero/absent commission would make P&L (and the M02 loss limit) laxer."""
        self.repo._save_fills([self.fill("f1", idem="exec-1", commission=1.25)])
        self.repo._save_fills([self.fill("f1", idem="exec-1", commission=0.0)])
        self.assertEqual(self.rows(), [("f1", 50.0, 1.25)])

    def test_an_integrity_error_other_than_the_idempotency_key_is_raised(self):
        import dataclasses
        broken = dataclasses.replace(self.fill("f9"), instrument_id=None)
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo._save_fills([broken])

    def test_a_fill_stored_under_the_legacy_fallback_id_is_not_stored_twice(self):
        import dataclasses
        legacy = dataclasses.replace(self.fill("ibkr-fill-7"), broker_order_id="7")
        self.repo._save_fills([legacy])
        replay = dataclasses.replace(self.fill("ibkr-fill-7-0123456789abcdef"), broker_order_id="7")
        self.repo._save_fills([replay])
        self.assertEqual([r[0] for r in self.rows()], ["ibkr-fill-7"])


# ======================================================================
# QB-196 -- governance and audit
# ======================================================================

class TestGovernance(unittest.TestCase):

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)

    def test_a_protected_window_cannot_be_downgraded(self):
        """QB-196 closure (a)."""
        from src.autoresearch import governance as gov
        wid = gov.declare_window(self.conn, label="holdout", starts_at="2026-07-01", ends_at="2026-09-30",
                                 policy="protected", reason="holdout")
        with self.assertRaises(gov.WindowDowngradeRefused):
            gov.declare_window(self.conn, label="holdout", starts_at="2026-07-01", ends_at="2026-09-30",
                               policy="monitored")
        self.assertEqual(self.conn.execute("SELECT policy, reason FROM autoresearch_protected_windows "
                                           "WHERE window_id = ?", (wid,)).fetchone(), ("protected", "holdout"))

    def test_an_upgrade_keeps_the_previous_declaration(self):
        from src.autoresearch import governance as gov
        gov.declare_window(self.conn, label="w", starts_at="2026-01-01", ends_at="2026-02-01",
                           policy="monitored", reason="first")
        gov.declare_window(self.conn, label="w", starts_at="2026-01-01", ends_at="2026-02-01",
                           policy="protected", reason="second")
        previous = json.loads(self.conn.execute("SELECT previous_json FROM governance_revisions").fetchone()[0])
        self.assertEqual((previous["policy"], previous["reason"]), ("monitored", "first"))

    def test_a_conflicting_identity_change_keeps_the_stored_row(self):
        """QB-196 closure (c)."""
        from src.data_access.entity_repository import EntityRepository
        from src.data_access.entity_schema import initialize_entity_schema
        from src.domain.entity_models import IdentityChange, IdentityChangeType
        initialize_entity_schema(self.conn)
        repo = EntityRepository(self.conn)
        kind = list(IdentityChangeType)[0]
        repo.save_identity_change(IdentityChange(entity_id="cmp-a", change_type=kind, effective_at=NOW,
                                                 previous_value="A", new_value="B", source="s1"))
        repo.save_identity_change(IdentityChange(entity_id="cmp-a", change_type=kind, effective_at=NOW,
                                                 previous_value="A", new_value="C", source="s2"))
        self.assertEqual([tuple(r) for r in self.conn.execute("SELECT new_value FROM entity_identity_changes")],
                         [("B",)])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM governance_revisions").fetchone()[0], 1)

    def test_audit_tables_are_append_only_on_a_duplicate_id(self):
        """QB-196 closure (e): no audit/history table is written with INSERT OR REPLACE."""
        import ast
        for path in ("src/autoresearch/audit.py", "src/challengers/workflow.py",
                     "src/autoresearch/governance.py", "src/data_access/entity_repository.py"):
            tree = ast.parse(open(os.path.join(ROOT, path), encoding="utf-8").read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for table in ("autoresearch_audit", "challenger_audit", "autoresearch_protected_windows",
                                  "entity_identity_changes"):
                        self.assertNotRegex(node.value, rf"INSERT\s+OR\s+REPLACE\s+INTO\s+{table}\b", path)

    def test_a_reevaluated_risk_decision_keeps_the_earlier_one(self):
        """QB-196 closure (b): both evaluations retrievable."""
        from src.data_access.portfolio_repository import PortfolioRepository
        from src.data_access.portfolio_schema import initialize_portfolio_schema
        initialize_portfolio_schema(self.conn)
        repo = PortfolioRepository(self.conn)

        def decision(summary):
            provenance = SimpleNamespace(risk_engine_version="r1", constraint_set_version="c1",
                                         sizing_version="v1", portfolio_snapshot_as_of=NOW,
                                         information_cutoff=NOW, price_data_as_of=NOW, inputs={"p": summary})
            return SimpleNamespace(decision_id="rd-1", portfolio_id="pf", proposal_id="pp",
                                   state=SimpleNamespace(value="approved"), as_of=NOW, summary=summary,
                                   reasons=[], evaluated_scopes=[], skipped_scopes=[], provenance=provenance,
                                   violations=[], metrics=None)
        repo.save_decision(decision("prices A"))
        repo.save_decision(decision("prices B"))
        # Review finding: same count, different violation CONTENT is a change too.
        def violated(limit):
            item = decision("prices B")
            item.violations = [SimpleNamespace(
                constraint_id="max_weight", scope=SimpleNamespace(value="position"),
                severity=SimpleNamespace(value="block"), message="too big", observed_value=0.3,
                current_value=0.3, limit_value=limit, applies_to="i1", remediated=False)]
            return item
        repo.save_decision(violated(0.2))
        repo.save_decision(violated(0.25))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM governance_revisions "
                                           "WHERE table_name='risk_decisions'").fetchone()[0], 3)
        self.assertEqual(self.conn.execute("SELECT summary FROM risk_decisions").fetchone()[0], "prices B")
        previous = json.loads(self.conn.execute("SELECT previous_json FROM governance_revisions "
                                                "WHERE table_name='risk_decisions'").fetchone()[0])
        self.assertEqual(previous["summary"], "prices A")


# ======================================================================
# QB-241, QB-193 -- unique indexes
# ======================================================================

class TestUniqueIndexes(unittest.TestCase):

    def setUp(self):
        from src.data_access.signal_schema import initialize_signal_schema
        from src.data_access.model_schema import initialize_model_schema
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        initialize_signal_schema(self.conn)
        initialize_model_schema(self.conn)

    def test_duplicates_refuse_the_index_and_delete_nothing(self):
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(signals)")]
        for sid in ("s1", "s2"):
            values = {c: "x" for c in cols}
            values.update(signal_id=sid, signal_identity_hash="same")
            self.conn.execute(f"INSERT INTO signals ({','.join(values)}) VALUES ({','.join('?' * len(values))})",
                              list(values.values()))
        self.conn.commit()
        plan = {r.name: r for r in uim.plan(self.conn)}
        self.assertEqual(plan["uq_signals_identity_hash"].status, "duplicates")
        reports = {r.name: r for r in uim.apply(self.conn)}
        self.assertEqual(reports["uq_signals_identity_hash"].status, "refused")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 2)
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='uq_signals_identity_hash'"
                                            ).fetchone())

    def test_a_clean_table_gets_the_index_and_a_second_claim_is_refused(self):
        """QB-241 closure: one row for one identity."""
        reports = {r.name: r.status for r in uim.apply(self.conn)}
        self.assertEqual(reports["uq_signals_identity_hash"], "created")
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(signals)")]
        values = {c: "x" for c in cols}
        values.update(signal_id="s1", signal_identity_hash="h")
        sql = f"INSERT INTO signals ({','.join(values)}) VALUES ({','.join('?' * len(values))})"
        self.conn.execute(sql, list(values.values()))
        values["signal_id"] = "s2"
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(sql, list(values.values()))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 1)

    def test_rescoring_supersedes_explicitly_one_current_prediction(self):
        """QB-193 closure."""
        from src.modeling.inference import save_predictions
        self.assertEqual({r.name: r.status for r in uim.apply(self.conn)}
                         ["uq_predictions_current_model_observation"], "created")

        def prediction(pid, at):
            return SimpleNamespace(prediction_id=pid, trained_model_id="tm-1", model_qualified_id="m",
                                   observation_id="obs-1", predicted_value=0.1, predicted_class=None,
                                   class_probabilities=None, confidence=0.5, prediction_interval_low=None,
                                   prediction_interval_high=None, uncertainty_basis="", information_cutoff=NOW,
                                   feature_set_version="f1", predicted_at=at, is_abstention=False,
                                   abstention_reason=None)
        save_predictions(self.conn, [prediction("pr-1", NOW)])
        save_predictions(self.conn, [prediction("pr-2", NOW + timedelta(days=1))])
        self.assertEqual(self.conn.execute("SELECT prediction_id FROM predictions WHERE superseded_at IS NULL"
                                           ).fetchall(), [("pr-2",)])
        self.assertEqual(self.conn.execute("SELECT superseded_by FROM predictions WHERE prediction_id='pr-1'"
                                           ).fetchone()[0], "pr-2")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0], 2)

    def test_the_cli_is_read_only_without_apply(self):
        from scripts.migrate_unique_indexes import main
        path, _ = _temp_db(self)
        disk = sqlite3.connect(path)
        from src.data_access.signal_schema import initialize_signal_schema
        initialize_signal_schema(disk)
        disk.close()
        before = open(path, "rb").read()
        self.assertEqual(main(["--db", path]), 0)
        self.assertEqual(open(path, "rb").read(), before)


# ======================================================================
# QB-024, QB-025, QB-042, QB-030 -- archive, retention, event children
# ======================================================================

class TestArchiveAndRetention(unittest.TestCase):

    def test_the_legacy_archiver_raises_and_touches_nothing(self):
        """QB-024 closure."""
        from src.news_database import ArchiveMethodDeprecated, NewsDatabase
        folder = tempfile.mkdtemp(prefix="m03_legacy_")
        self.addCleanup(shutil.rmtree, folder, True)
        archive = os.path.join(folder, "archive.json")
        open(archive, "w").write("{corrupt")
        db = NewsDatabase(":memory:")
        self.addCleanup(db.close)
        with self.assertRaises(ArchiveMethodDeprecated):
            db.archive_old_articles(0, archive_path=archive)
        self.assertEqual(open(archive).read(), "{corrupt")

    def raw_db(self, folder, rows):
        from src.data_access.news_schema import initialize_news_schema
        path = os.path.join(folder, "work.db")
        conn = sqlite3.connect(path)
        initialize_news_schema(conn)
        for raw_id, fetched in rows:
            conn.execute("INSERT INTO raw_articles (raw_id, provider, fetched_at, payload_json) VALUES (?,?,?,?)",
                         (raw_id, "p", fetched, json.dumps({"id": raw_id})))
        conn.commit()
        return conn

    def test_raw_payloads_are_archived_and_verified_before_any_delete(self):
        """QB-025 closure (owner decision Q-M03-3)."""
        from scripts.reduce_database_size import prune_raw_articles
        folder = tempfile.mkdtemp(prefix="m03_raw_")
        self.addCleanup(shutil.rmtree, folder, True)
        old = (datetime.now(UTC) - timedelta(days=40)).isoformat()
        new = datetime.now(UTC).isoformat()
        conn = self.raw_db(folder, [("r-old", old), ("r-new", new)])
        self.addCleanup(conn.close)
        archive_dir = os.path.join(folder, "archives")
        self.assertEqual(prune_raw_articles(conn, 14, archive_dir), 1)
        self.assertEqual([r[0] for r in conn.execute("SELECT raw_id FROM raw_articles")], ["r-new"])
        files = os.listdir(archive_dir)
        self.assertEqual(len(files), 1)
        with gzip.open(os.path.join(archive_dir, files[0]), "rt", encoding="utf-8") as handle:
            self.assertEqual([json.loads(l)["raw_id"] for l in handle], ["r-old"])

    def test_no_archive_dir_or_a_damaged_month_deletes_nothing(self):
        from scripts.reduce_database_size import prune_raw_articles
        folder = tempfile.mkdtemp(prefix="m03_raw2_")
        self.addCleanup(shutil.rmtree, folder, True)
        old = (datetime.now(UTC) - timedelta(days=40)).isoformat()
        conn = self.raw_db(folder, [("r-old", old)])
        self.addCleanup(conn.close)
        self.assertEqual(prune_raw_articles(conn, 14, None), 0)
        archive_dir = os.path.join(folder, "archives")
        os.makedirs(archive_dir)
        open(os.path.join(archive_dir, f"raw_articles_{old[:7]}.jsonl.gz"), "wb").write(b"\x1f\x8bnot gzip")
        self.assertEqual(prune_raw_articles(conn, 14, archive_dir), 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM raw_articles").fetchone()[0], 1)

    def test_a_damaged_archive_suspends_every_article_gone_deletion(self):
        """QB-042 closure."""
        from src.data_access.article_archive import ArticleArchive
        from src.data_access.event_repository import initialize_event_schema
        from src.data_access.news_schema import initialize_news_schema
        from src.events.retention import DELETE_ARTICLE_GONE, KEEP_UNRESOLVED, plan_event_report_retention
        from src.news_database import NewsDatabase
        folder = tempfile.mkdtemp(prefix="m03_ret_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "work.db")
        NewsDatabase(path).close()
        conn = sqlite3.connect(path)
        self.addCleanup(conn.close)
        initialize_news_schema(conn)
        initialize_event_schema(conn)
        conn.execute("INSERT INTO events (event_id, event_type, category, title, confidence_json, "
                     "confidence_score, status, extraction_tier, attributes_json) VALUES "
                     "('ev-1','earnings','corporate','t','{}',0.5,'detected','rule','{}')")
        conn.execute("INSERT INTO event_evidence (event_id, article_id, source_name) VALUES ('ev-1','gone','s')")
        conn.commit()
        archive_dir = os.path.join(folder, "archives")
        os.makedirs(archive_dir)
        good = gzip.compress((json.dumps({"article_id": "other"}) + "\n").encode())
        open(os.path.join(archive_dir, "articles_2026-07.jsonl.gz"), "wb").write(good + b"\x1f\x8btruncated")
        archive = ArticleArchive(archive_dir)
        undamaged = plan_event_report_retention(conn, produced_ids=set(), scanned_article_ids=set(),
                                                archive_contains=archive.contains)
        self.assertEqual([d.verdict for d in undamaged.decisions], [DELETE_ARTICLE_GONE])
        plan = plan_event_report_retention(conn, produced_ids=set(), scanned_article_ids=set(),
                                           archive_contains=archive.contains,
                                           archive_incomplete=archive.incomplete_reasons)
        self.assertEqual(plan.to_delete, [])
        self.assertEqual([d.verdict for d in plan.decisions], [KEEP_UNRESOLVED])
        self.assertTrue(plan.archive_incomplete)

    def test_event_save_reconciles_owned_children_and_keeps_added_evidence(self):
        """QB-030 (partial): commit=True reconciles participants; add_evidence rows stay."""
        from tests.events.test_event_repository import make_event, new_repo
        repo = new_repo()
        conn = repo._conn
        event = make_event(entity_ids=("nvidia", "tsmc"))
        repo.save(event)
        extra = event.evidence[0].__class__(**{**event.evidence[0].__dict__, "article_id": "art-extra"})
        repo.add_evidence(event.event_id, extra)
        repo.save(make_event(entity_ids=("nvidia",)))
        participants = {r[0] for r in conn.execute("SELECT entity_id FROM event_participants")}
        self.assertEqual(participants, {"nvidia"})
        evidence = {r[0] for r in conn.execute("SELECT article_id FROM event_evidence")}
        self.assertIn("art-extra", evidence)


if __name__ == "__main__":
    unittest.main()
