"""
M09 A9.2 (O-M08-15, owner decision (a); `feature-source-owner-v1`): exactly one stage owns
`event.independent_source_count`. Stage 7 (compute_features) writes it; stage 6
(build_research_observations) neither writes nor deletes it. Before M09 the two stages
flipped the row's `source` on every run and appended about 380 no-op revision rows a run.

Hermetic: in-memory SQLite only, synthetic rows.
"""

import sqlite3
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

import scripts.build_research_observations as stage6
import scripts.compute_features as stage7
from src.data_access.research_schema import initialize_research_schema
from src.domain.research_models import FeatureNamespace, FeatureValue
from src.features.library import build_default_registry

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
NAME = "event.independent_source_count"
STAGE6_SOURCE = stage6.FEATURE_SOURCE
STAGE7_SOURCE = stage7.FEATURE_SOURCE


def _stage6_features(count=2):
    return {f.qualified_name: f for f in (
        FeatureValue(name="event_type", namespace=FeatureNamespace.EVENT, value="earnings", as_of=NOW,
                     source=STAGE6_SOURCE, is_contemporaneous_event_attribute=True),
        FeatureValue(name="independent_source_count", namespace=FeatureNamespace.EVENT, value=count, as_of=NOW,
                     source=STAGE6_SOURCE, is_contemporaneous_event_attribute=True),
    )}


def _stage7_values(count=2):
    def value(qualified, namespace, v, contemporaneous):
        return SimpleNamespace(qualified_name=qualified, namespace=namespace, value=v, as_of=NOW,
                               calculation="calc", feature_version="v1",
                               is_contemporaneous_event_attribute=contemporaneous)
    return {NAME: value(NAME, FeatureNamespace.EVENT, count, True),
            "market.return_1d": value("market.return_1d", FeatureNamespace.MARKET, 0.01, False)}


class OwnerCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_research_schema(self.conn)
        self.addCleanup(self.conn.close)

    def run_stage6(self, run_id, count=2):
        obs = mock.MagicMock()
        obs.observation_id = "obs-1"
        obs.information = SimpleNamespace(features=_stage6_features(count))
        obs.outcomes = SimpleNamespace(labels={})
        obs.quality.level.value = "valid"
        obs.quality.exclusions = []
        obs.quality.notes = []
        for name in ("event_time", "information_time", "observation_created_at", "information_cutoff"):
            setattr(obs, name, NOW)
        for name in ("event_id", "instrument_id", "benchmark_id", "event_type", "sector_id", "geography",
                     "market_regime", "event_cluster_id", "dataset_version", "label_version", "feature_version"):
            setattr(obs, name, "x")
        stage6.persist(self.conn, obs, run_id=run_id)

    def run_stage7(self, run_id, count=2):
        stage7.persist(self.conn, "obs-1", _stage7_values(count), run_id=run_id)

    def pipeline_run(self, n, count=2):
        self.run_stage6(f"s6-{n}", count)
        self.run_stage7(f"s7-{n}", count)

    def revisions(self):
        return self.conn.execute("SELECT COUNT(*) FROM research_feature_revisions").fetchone()[0]

    def row(self, name=NAME):
        return self.conn.execute("SELECT source, value_json FROM research_features WHERE qualified_name = ?",
                                 (name,)).fetchone()

    def store_legacy_row(self, source):
        """The row exactly as the given stage wrote it before M09."""
        calculation = f"calc [{stage7.INPUT_RULES}]" if source == STAGE7_SOURCE else ""
        self.conn.execute(
            "INSERT INTO research_features (observation_id, qualified_name, namespace, value_json, as_of, source, "
            "calculation, feature_version, is_contemporaneous) VALUES ('obs-1', ?, 'event', '2', ?, ?, ?, 'v1', 1)",
            (NAME, NOW.isoformat(), source, calculation))


class TestSingleOwner(OwnerCase):
    def test_the_only_shared_name_is_owned_by_stage_7(self):
        """The registry (stage 7) defines the name; no other stage-6 name collides with it."""
        self.assertEqual(stage6.STAGE7_OWNED_FEATURES, frozenset({NAME}))
        self.assertIn(NAME, build_default_registry()._definitions)

    def test_two_consecutive_runs_append_zero_revisions_for_unchanged_values(self):
        self.pipeline_run(1)
        self.pipeline_run(2)
        self.assertEqual(self.revisions(), 0)
        self.assertEqual(self.row(), (STAGE7_SOURCE, "2"))
        self.assertEqual(self.row("event.event_type")[0], STAGE6_SOURCE)        # stage 6 keeps its own rows

    def test_from_the_pre_m09_steady_state_no_revision_is_appended(self):
        self.store_legacy_row(STAGE7_SOURCE)        # what a complete pre-M09 run left behind
        self.pipeline_run(1)
        self.pipeline_run(2)
        self.assertEqual(self.revisions(), 0)

    def test_stage_6_never_touches_the_row_even_with_its_old_source(self):
        """A row stage 6 wrote before M09 (e.g. stage 7 failed) stays; stage 6 records no revision of it."""
        self.store_legacy_row(STAGE6_SOURCE)
        self.run_stage6("s6-1")
        self.run_stage6("s6-2")
        self.assertEqual(self.row(), (STAGE6_SOURCE, "2"))
        self.assertEqual(self.revisions(), 0)
        self.run_stage7("s7-1")                     # the owner re-stamps it once, recorded, then never again
        self.pipeline_run(2)
        rows = self.conn.execute("SELECT qualified_name, change, previous_source, new_source, writer "
                                 "FROM research_feature_revisions").fetchall()
        self.assertEqual(rows, [(NAME, "changed", STAGE6_SOURCE, STAGE7_SOURCE, stage7.REVISION_WRITER)])

    def test_a_real_value_change_is_still_recorded_once(self):
        self.pipeline_run(1, count=2)
        self.pipeline_run(2, count=3)
        rows = self.conn.execute("SELECT previous_value_json, new_value_json, writer FROM research_feature_revisions "
                                 "WHERE qualified_name = ?", (NAME,)).fetchall()
        self.assertEqual(rows, [("2", "3", stage7.REVISION_WRITER)])

    def test_the_pre_m09_behaviour_would_have_churned(self):
        """Control: without the owner rule the same two runs flip the source (the M08 B3 finding)."""
        with mock.patch.object(stage6, "STAGE7_OWNED_FEATURES", frozenset()):
            self.pipeline_run(1)
            self.pipeline_run(2)
        sources = self.conn.execute("SELECT previous_source, new_source FROM research_feature_revisions "
                                    "WHERE qualified_name = ? ORDER BY rowid", (NAME,)).fetchall()
        self.assertGreaterEqual(len(sources), 2)
        self.assertIn((STAGE7_SOURCE, STAGE6_SOURCE), sources)


if __name__ == "__main__":
    unittest.main()
