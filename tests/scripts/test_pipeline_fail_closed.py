"""
tests/scripts/test_pipeline_fail_closed.py
---------------------------------------------
Two silent-failure defects in the scheduled pipeline (2026-11-12 audit):

  * fuse_events ignored the engine's per-report error count and persisted a
    canonical state that silently lacked the failed reports, exit code 0;
  * build_research_observations (stage 6) deleted EVERY feature of an
    observation, including the rows of compute_features (stage 7), so a
    failed stage 7 left the table gutted for training -- and training ran.

Disposable temporary databases only.
"""

import contextlib
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import yaml  # noqa: E402

from scripts import build_research_observations as stage6  # noqa: E402
from scripts.build_event_studies import main as build_studies_main  # noqa: E402
from src.fusion.engine import FusionEngine  # noqa: E402
from tests.scripts.test_build_research_observations import seed_full_db  # noqa: E402
from tests.scripts.test_td35_scope_c_fusion_gate import GateFixture  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class TestFusionFailsClosedOnReportErrors(GateFixture):
    def failing_for_one_report(self):
        real = FusionEngine.process_report
        state = {"failed": None}

        def process(engine, report):
            if state["failed"] is None:
                state["failed"] = report.report_id
                raise RuntimeError("engine defect (injected)")
            return real(engine, report)
        return mock.patch.object(FusionEngine, "process_report", process), state

    def test_report_error_writes_nothing_and_exits_nonzero(self):
        self.run_cli()
        self.assertEqual(self.fuse()[0], 0)                          # a good canonical state to protect
        before = self.canonical_snapshot()
        patcher, state = self.failing_for_one_report()
        with patcher, self.assertLogs("marketlens.fusion.engine", level="ERROR"):
            code, out = self.fuse()
        self.assertEqual(code, 1, out)
        self.assertIn("EROARE FUZIUNE: 1 din 3 rapoarte", out)
        self.assertIsNotNone(state["failed"])
        self.assertEqual(self.canonical_snapshot(), before)          # canonical + fusion tables + consumption
        self.assertEqual(len(self.consumptions()), 1)                # only the earlier good run

    def test_dry_run_reports_the_failure_too(self):
        self.run_cli()
        patcher, _ = self.failing_for_one_report()
        with patcher, self.assertLogs("marketlens.fusion.engine", level="ERROR"):
            code, out = self.fuse(apply=False)
        self.assertEqual(code, 1, out)
        self.assertNotIn("DRY RUN", out)

    def test_clean_batch_still_persists(self):
        self.run_cli()
        code, out = self.fuse()
        self.assertEqual(code, 0, out)
        self.assertGreater(self.sql("SELECT COUNT(*) FROM canonical_events")[0][0], 0)


class TestStageSixKeepsOtherStagesFeatures(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "fixture.db")
        seed_full_db(self.db)
        self.run_script(build_studies_main, "--apply")
        self.assertEqual(self.run_script(stage6.main, "--apply"), 0)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_script(self, main, *extra):
        argv = sys.argv
        sys.argv = ["x", "--db", self.db, *extra]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                return main()
        finally:
            sys.argv = argv

    def sql(self, statement, params=()):
        conn = sqlite3.connect(self.db)
        try:
            rows = conn.execute(statement, params).fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()

    def test_rerun_keeps_feature_store_and_other_sources_and_does_not_duplicate_its_own(self):
        observation = self.sql("SELECT observation_id FROM research_observations LIMIT 1")[0][0]
        own_before = self.sql("SELECT qualified_name, value_json FROM research_features "
                              "WHERE observation_id = ? AND source = ? ORDER BY 1", (observation, stage6.FEATURE_SOURCE))
        self.assertTrue(own_before)
        for source, name in (("phase8_feature_engine", "market.return_1d"), ("td29_pit_recompute_v1", "pit.sample")):
            self.sql("INSERT INTO research_features (observation_id, qualified_name, namespace, value_json, as_of, "
                     "source, calculation, feature_version, is_contemporaneous) VALUES (?,?,?,?,?,?,?,?,0)",
                     (observation, name, "market", "0.01", "2026-08-15T14:00:00+00:00", source, "test", "v1"))
        self.assertEqual(self.run_script(stage6.main, "--apply"), 0)       # stage 6 again
        kept = {r[0] for r in self.sql("SELECT source FROM research_features WHERE observation_id = ?",
                                       (observation,))}
        self.assertEqual(kept, {stage6.FEATURE_SOURCE, "phase8_feature_engine", "td29_pit_recompute_v1"})
        own_after = self.sql("SELECT qualified_name, value_json FROM research_features "
                             "WHERE observation_id = ? AND source = ? ORDER BY 1", (observation, stage6.FEATURE_SOURCE))
        self.assertEqual(own_after, own_before)

    def test_same_named_row_under_an_older_source_label_is_superseded_not_a_crash(self):
        observation, name = self.sql("SELECT observation_id, qualified_name FROM research_features "
                                     "WHERE source = ? LIMIT 1", (stage6.FEATURE_SOURCE,))[0]
        self.sql("UPDATE research_features SET source = 'legacy_label' WHERE observation_id = ? "
                 "AND qualified_name = ?", (observation, name))
        self.assertEqual(self.run_script(stage6.main, "--apply"), 0)
        self.assertEqual(self.sql("SELECT source FROM research_features WHERE observation_id = ? "
                                  "AND qualified_name = ?", (observation, name)), [(stage6.FEATURE_SOURCE,)])


class TestTrainingRequiresTheFeatureStage(unittest.TestCase):
    def test_training_is_skipped_when_the_feature_stage_failed(self):
        with open(os.path.join(REPO, ".github", "workflows", "pipeline.yml"), encoding="utf-8") as handle:
            steps = yaml.safe_load(handle)["jobs"]["pipeline"]["steps"]
        by_id = {s["id"]: s for s in steps if "id" in s}
        self.assertEqual(by_id["s08"]["if"], "steps.plan.outputs.train == 'true' && steps.s07.outcome == 'success'")
        self.assertIn("compute_features.py", by_id["s07"]["run"])
        self.assertIn("train_models.py", by_id["s08"]["run"])


if __name__ == "__main__":
    unittest.main()
