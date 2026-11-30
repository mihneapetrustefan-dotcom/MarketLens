"""
tests/research/test_t7_rebuild_orchestration.py
-----------------------------------------------------------
Tests for scripts/rebuild_t7_research_database.py (TD-20 T9).

WHAT THESE TESTS DO AND DO NOT PROVE
------------------------------------
They prove the ORCHESTRATION: that planning mode writes nothing, that
`--execute` is refused unless every precondition passes, that the
builders are called in the preserved order with the explicit archive
directory, that a failure anywhere short of the final check leaves the
destination uncreated, and that the logical fingerprint is deterministic
and sensitive to a tampered stable field.

They do NOT prove end-to-end historical reproducibility. The builders
are MOCKED here. A real rerun was never performed -- T9 is explicitly
forbidden from invoking `--execute` -- so "the execution path is covered
by mocked tests" is the strongest claim available, and the report says
exactly that.

NO REAL ARTIFACT IS TOUCHED. Every fixture is a temporary synthetic
database. The real T6B/T7 files are only ever hashed, and the final test
class asserts they are byte-identical afterwards.
"""

import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import scripts.rebuild_t7_research_database as orch
from src.safety.protected_paths import protected_tests_allowed  # noqa: E402  (M02, QB-216)
from scripts.rebuild_t7_research_database import (
    BLOCKED, FAIL, PASS, REFERENCE, T6B_TABLES, file_digest, logical_fingerprint,
    open_read_only, preflight, run_specific_metadata, table_content_hash,
    temp_path_for,
)

UTC = timezone.utc
CUTOFF = datetime(2026, 8, 14, 13, 30, tzinfo=UTC)
GZIP_EMPTY = bytes.fromhex("1f8b08000000000000030300000000000000000000")


def observation_id(event_id, instrument_id):
    return "obs-" + hashlib.sha1(
        ("%s|%s" % (event_id, instrument_id)).encode()).hexdigest()[:16]


#: Small expected counts so a synthetic fixture can satisfy the real
#: reconciliation logic without carrying 1,129 events.
SMALL_OUTPUT = {
    "canonical_events": 2, "canonical_event_reports": 3,
    "canonical_event_identity": 2, "events": 2,
    "event_studies": 2, "studies_usable": 2, "studies_unusable": 0,
    "event_study_returns": 2, "event_study_volume": 1, "event_study_volatility": 1,
    "research_observations": 2, "observations_invalid": 0,
    "research_features": 2, "features_phase6": 1, "features_phase8": 1,
    "research_labels": 2, "shared_reports": 1, "outward_pointers": 1,
    "recovery_quarantine": 0,
}
SMALL_IMPORT = (("sectors", 1), ("instruments", 1), ("price_candle_cache", 2))
SMALL_CANDLES = {"1d": 2}


class Fixture:
    """A synthetic T6B + run #19 + manifest + archive, in a temp directory."""

    def __init__(self):
        self.dir = tempfile.mkdtemp()
        self.t6b = os.path.join(self.dir, "t6b.db")
        self.run19 = os.path.join(self.dir, "run19.db")
        self.t7_ref = os.path.join(self.dir, "t7_reference.db")
        self.attempt1 = os.path.join(self.dir, "attempt1.building.db")
        self.archive_dir = os.path.join(self.dir, "archives")
        self.manifest = os.path.join(self.dir, "manifest.json")
        self.out = os.path.join(self.dir, "out", "research_new.db")
        os.makedirs(os.path.dirname(self.out), exist_ok=True)
        self._build_t6b()
        self._build_run19()
        shutil.copy2(self.t6b, self.t7_ref)
        shutil.copy2(self.t6b, self.attempt1)
        self._build_archive()
        self.reference = {
            "t6b": {"path": self.t6b, "sha256": file_digest(self.t6b),
                    "size": os.path.getsize(self.t6b),
                    "recovery_run_id": "rec-test", "recovery_run_status": "complete"},
            "run19": {"path": self.run19, "sha256": file_digest(self.run19),
                      "size": os.path.getsize(self.run19)},
            "manifest": {"path": self.manifest, "sha256": file_digest(self.manifest)},
            "t7_reference": {"path": self.t7_ref, "sha256": file_digest(self.t7_ref),
                             "size": os.path.getsize(self.t7_ref),
                             "t7_run_id": "t7-test"},
            "attempt1_evidence": {"path": self.attempt1,
                                  "sha256": file_digest(self.attempt1)},
            "archive_dir": self.archive_dir,
            "archive_file_count": 1,
        }

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _build_t6b(self):
        conn = sqlite3.connect(self.t6b)
        conn.executescript("""
            CREATE TABLE canonical_events (canonical_event_id TEXT PRIMARY KEY,
                event_type TEXT, first_reported_at TEXT, quality_confidence REAL,
                independent_source_count INTEGER);
            CREATE TABLE canonical_event_reports (canonical_event_id TEXT,
                report_id TEXT, PRIMARY KEY (canonical_event_id, report_id));
            CREATE TABLE canonical_event_identity (canonical_event_id TEXT PRIMARY KEY,
                identity_basis TEXT, status TEXT, resolution_state TEXT);
            CREATE TABLE events (event_id TEXT PRIMARY KEY, event_type TEXT);
            CREATE TABLE fusion_decisions (decision_id TEXT PRIMARY KEY,
                report_id TEXT, canonical_event_id TEXT);
            CREATE TABLE recovery_runs (recovery_run_id TEXT PRIMARY KEY,
                status TEXT NOT NULL);
            CREATE TABLE recovery_quarantine (canonical_event_id TEXT, stage TEXT);
        """)
        for table in [t for t in T6B_TABLES if t not in (
                "canonical_events", "canonical_event_reports",
                "canonical_event_identity", "events", "fusion_decisions",
                "recovery_runs", "recovery_quarantine")]:
            conn.execute("CREATE TABLE %s (placeholder TEXT)" % table)
        for cid in ("ce-a", "ce-b"):
            conn.execute("INSERT INTO canonical_events VALUES (?,?,?,?,?)",
                         (cid, "earnings", CUTOFF.isoformat(), 0.5, 1))
            conn.execute("INSERT INTO canonical_event_identity VALUES (?,?,?,?)",
                         (cid, "report_set", "active", "resolved"))
        # 'evt-1' has TWO owners: the shared-report shape T6B really has
        for cid, report in (("ce-a", "evt-1"), ("ce-b", "evt-1"), ("ce-b", "evt-2")):
            conn.execute("INSERT INTO canonical_event_reports VALUES (?,?)",
                         (cid, report))
        for report in ("evt-1", "evt-2"):
            conn.execute("INSERT INTO events VALUES (?,?)", (report, "earnings"))
        conn.execute("INSERT INTO fusion_decisions VALUES ('fd-1','evt-1','ce-gone')")
        conn.execute("INSERT INTO recovery_runs VALUES ('rec-test','complete')")
        conn.commit()
        conn.close()

    def _build_run19(self):
        conn = sqlite3.connect(self.run19)
        conn.executescript("""
            CREATE TABLE sectors (sector_id TEXT PRIMARY KEY, name TEXT);
            CREATE TABLE instruments (instrument_id TEXT PRIMARY KEY, ticker TEXT,
                                      exchange_id TEXT);
            CREATE TABLE price_candle_cache (instrument_id TEXT, interval TEXT,
                timestamp TEXT, close REAL, adjusted_close REAL, volume REAL);
        """)
        conn.execute("INSERT INTO sectors VALUES ('tech','Tech')")
        conn.execute("INSERT INTO instruments VALUES ('inst-a','ACME','US')")
        for offset in (-1, 1):
            moment = CUTOFF + timedelta(days=offset)
            conn.execute("INSERT INTO price_candle_cache VALUES (?,?,?,?,?,?)",
                         ("inst-a", "1d", moment.isoformat(), 100.0 + offset,
                          100.0 + offset, 1000.0))
        conn.commit()
        conn.close()

    def _build_archive(self):
        os.makedirs(self.archive_dir, exist_ok=True)
        path = os.path.join(self.archive_dir, "articles_2026-08.jsonl.gz")
        with open(path, "wb") as handle:
            handle.write(GZIP_EMPTY)
        with open(self.manifest, "w", encoding="utf-8") as handle:
            json.dump({"authoritative_sources": {"article_archive": {
                "sha256_by_file": {
                    "articles_2026-08.jsonl.gz": file_digest(path)}}}}, handle)


class RecordingBuilder:
    """
    Stands in for the real builder subprocesses, recording the order in
    which the orchestrator calls them and writing just enough rows for
    the real reconciliation to run.
    """

    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on

    def __call__(self, script, args):
        self.calls.append((script, list(args)))
        if self.fail_on == script:
            return 1, "simulated failure in %s" % script, 0.0
        db = args[args.index("--db") + 1]
        conn = sqlite3.connect(db)
        if script == "build_event_studies.py":
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS event_studies (study_id TEXT PRIMARY KEY,
                    event_id TEXT, instrument_id TEXT, quality_level TEXT,
                    market_visibility_latest TEXT, computed_at TEXT);
                CREATE TABLE IF NOT EXISTS event_study_returns (study_id TEXT,
                    window_name TEXT, raw_return REAL);
                CREATE TABLE IF NOT EXISTS event_study_volume (study_id TEXT,
                    window_name TEXT);
                CREATE TABLE IF NOT EXISTS event_study_volatility (study_id TEXT,
                    window_name TEXT);
            """)
            for index, cid in enumerate(("ce-a", "ce-b")):
                conn.execute("INSERT INTO event_studies VALUES (?,?,?,?,?,?)",
                             ("es-%d" % index, cid, "inst-a", "high",
                              CUTOFF.isoformat(), datetime.now(UTC).isoformat()))
                conn.execute("INSERT INTO event_study_returns VALUES (?,?,?)",
                             ("es-%d" % index, "d1", 0.01))
            conn.execute("INSERT INTO event_study_volume VALUES ('es-0','d1')")
            conn.execute("INSERT INTO event_study_volatility VALUES ('es-0','d1')")
        elif script == "build_research_observations.py":
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS research_observations (
                    observation_id TEXT PRIMARY KEY, event_id TEXT,
                    instrument_id TEXT, information_cutoff TEXT, event_type TEXT,
                    quality_level TEXT, observation_created_at TEXT);
                CREATE TABLE IF NOT EXISTS research_features (observation_id TEXT,
                    qualified_name TEXT, value_json TEXT, as_of TEXT, source TEXT,
                    feature_version TEXT, is_contemporaneous INTEGER, namespace TEXT);
                CREATE TABLE IF NOT EXISTS research_labels (observation_id TEXT,
                    name TEXT, value_json TEXT, measured_at TEXT, window_name TEXT,
                    label_version TEXT);
            """)
            for cid in ("ce-a", "ce-b"):
                oid = observation_id(cid, "inst-a")
                conn.execute("INSERT INTO research_observations VALUES (?,?,?,?,?,?,?)",
                             (oid, cid, "inst-a", CUTOFF.isoformat(), "earnings",
                              "high", datetime.now(UTC).isoformat()))
                conn.execute("INSERT INTO research_labels VALUES (?,?,?,?,?,?)",
                             (oid, "d1.raw_return", "0.01",
                              (CUTOFF + timedelta(days=1)).isoformat(), "d1", "v1"))
            conn.execute("INSERT INTO research_features VALUES (?,?,?,?,?,?,?,?)",
                         (observation_id("ce-a", "inst-a"), "event.event_type",
                          '"earnings"', CUTOFF.isoformat(), "phase6_event_study",
                          "v1", 1, "event"))
        conn.commit()
        conn.close()
        return 0, "ok", 0.0


class RecordingFeatureRunner:
    """Records the archive directory the orchestrator supplies."""

    def __init__(self, fail=False, rows=1):
        self.calls = []
        self.fail = fail
        self.rows = rows

    def __call__(self, db_path, archive_dir):
        self.calls.append({"db_path": db_path, "archive_dir": archive_dir})
        if self.fail:
            raise RuntimeError("simulated feature failure")
        conn = sqlite3.connect(db_path)
        for index in range(self.rows):
            conn.execute("INSERT INTO research_features VALUES (?,?,?,?,?,?,?,?)",
                         (observation_id("ce-b", "inst-a"),
                          "market.return_1d_%d" % index, "0.02",
                          CUTOFF.isoformat(), "phase8_feature_engine", "v1", 0,
                          "market"))
        conn.commit()
        conn.close()
        return {"written": self.rows, "archive_dir": archive_dir}


def patched(fixture):
    """Patch the module's reference constants to the synthetic fixture."""
    return mock.patch.multiple(
        orch, EXPECTED_OUTPUT=SMALL_OUTPUT, IMPORT_TABLES=SMALL_IMPORT,
        EXPECTED_CANDLES=SMALL_CANDLES, BUILD_RESERVE_BYTES=1024)


class PlanningModeIsTheDefault(unittest.TestCase):

    def setUp(self):
        self.fixture = Fixture()

    def tearDown(self):
        self.fixture.close()

    def test_default_invocation_writes_nothing_and_calls_no_builder(self):
        builder = RecordingBuilder()
        runner = RecordingFeatureRunner()
        with patched(self.fixture), \
             mock.patch.object(orch, "_run_builder", builder), \
             mock.patch.object(orch, "compute_phase8_features", runner), \
             mock.patch.object(orch, "execute_rebuild") as executed, \
             mock.patch.object(sys, "argv", ["rebuild", "--out", self.fixture.out]), \
             mock.patch.dict(orch.REFERENCE, self.fixture.reference, clear=True):
            code = orch.main()
        self.assertEqual(0, code)
        self.assertEqual([], builder.calls, "planning mode must call no builder")
        self.assertEqual([], runner.calls)
        executed.assert_not_called()
        self.assertFalse(os.path.exists(self.fixture.out))
        self.assertFalse(os.path.exists(temp_path_for(self.fixture.out)))

    def test_planning_mode_is_clean_with_a_valid_destination(self):
        with patched(self.fixture):
            plan = preflight(self.fixture.out, reference=self.fixture.reference,
                             import_tables=SMALL_IMPORT, reserve=1024)
        self.assertEqual([], plan.failures)
        self.assertEqual([], plan.blocked)
        self.assertTrue(plan.ok)

    def test_omitting_the_destination_blocks_rather_than_fails(self):
        with patched(self.fixture):
            plan = preflight(None, reference=self.fixture.reference,
                             import_tables=SMALL_IMPORT, reserve=1024)
        self.assertEqual([], plan.failures)
        self.assertEqual(["output path supplied"],
                         [c["check"] for c in plan.blocked])

    def test_execute_without_a_destination_is_refused(self):
        with patched(self.fixture), \
             mock.patch.object(orch, "execute_rebuild") as executed, \
             mock.patch.object(sys, "argv", ["rebuild", "--execute"]), \
             mock.patch.dict(orch.REFERENCE, self.fixture.reference, clear=True):
            code = orch.main()
        self.assertEqual(2, code)
        executed.assert_not_called()

    def test_execute_is_refused_when_preflight_fails(self):
        with open(self.fixture.t6b, "ab") as handle:
            handle.write(b"tamper")
        with patched(self.fixture), \
             mock.patch.object(orch, "execute_rebuild") as executed, \
             mock.patch.object(sys, "argv",
                               ["rebuild", "--execute", "--out", self.fixture.out]), \
             mock.patch.dict(orch.REFERENCE, self.fixture.reference, clear=True):
            code = orch.main()
        self.assertEqual(2, code)
        executed.assert_not_called()
        self.assertFalse(os.path.exists(self.fixture.out))

    def test_t9_never_invoked_execute_against_the_real_artifacts(self):
        """
        The real T7 artifact still carries T7's own run id. If T9 had
        executed a rebuild over it, the id would have changed.
        """
        real = REFERENCE["t7_reference"]["path"]
        if not (protected_tests_allowed() and os.path.exists(real)):
            self.skipTest("the real T7 artifact is not on this machine, or the owner opt-in "
                          "MARKETLENS_ALLOW_PROTECTED_TESTS=1 is absent")
        conn = open_read_only(real)
        try:
            run_id = conn.execute("SELECT t7_run_id FROM t7_run").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(REFERENCE["t7_reference"]["t7_run_id"], run_id)


class PreflightRejections(unittest.TestCase):

    def setUp(self):
        self.fixture = Fixture()

    def tearDown(self):
        self.fixture.close()

    def plan(self, out=None):
        with patched(self.fixture):
            return preflight(out if out is not None else self.fixture.out,
                             reference=self.fixture.reference,
                             import_tables=SMALL_IMPORT, reserve=1024)

    def failed(self, plan):
        return [c["check"] for c in plan.failures]

    def blocked(self, plan):
        return [c["check"] for c in plan.blocked]

    def test_a_missing_source_file_blocks(self):
        os.remove(self.fixture.t6b)
        plan = self.plan()
        self.assertIn("t6b present", self.blocked(plan))
        self.assertFalse(plan.ok)

    def test_a_wrong_source_hash_fails(self):
        self.fixture.reference["t6b"]["sha256"] = "0" * 64
        plan = self.plan()
        self.assertIn("t6b sha256", self.failed(plan))

    def test_a_wrong_source_size_fails(self):
        self.fixture.reference["t6b"]["size"] = 123
        plan = self.plan()
        self.assertIn("t6b size", self.failed(plan))

    def test_an_incomplete_recovery_run_fails(self):
        conn = sqlite3.connect(self.fixture.t6b)
        conn.execute("UPDATE recovery_runs SET status = 'running'")
        conn.commit()
        conn.close()
        self.fixture.reference["t6b"]["sha256"] = file_digest(self.fixture.t6b)
        self.fixture.reference["t6b"]["size"] = os.path.getsize(self.fixture.t6b)
        plan = self.plan()
        self.assertIn("T6B recovery run status", self.failed(plan))

    def test_a_changed_archive_file_fails(self):
        path = os.path.join(self.fixture.archive_dir, "articles_2026-08.jsonl.gz")
        with open(path, "ab") as handle:
            handle.write(b"extra")
        plan = self.plan()
        self.assertIn("archive files whose digest differs from the manifest",
                      self.failed(plan))

    def test_a_missing_archive_file_fails(self):
        os.remove(os.path.join(self.fixture.archive_dir,
                               "articles_2026-08.jsonl.gz"))
        plan = self.plan()
        self.assertIn("archive file count", self.failed(plan))

    def test_an_extra_unrecorded_archive_file_fails(self):
        with open(os.path.join(self.fixture.archive_dir,
                               "articles_2026-09.jsonl.gz"), "wb") as handle:
            handle.write(GZIP_EMPTY)
        plan = self.plan()
        self.assertIn("archive files present but not in the manifest",
                      self.failed(plan))

    def test_an_existing_final_destination_is_refused(self):
        with open(self.fixture.out, "wb") as handle:
            handle.write(b"already here")
        plan = self.plan()
        self.assertIn("final output does not already exist", self.failed(plan))

    def test_an_existing_temporary_destination_is_refused(self):
        with open(temp_path_for(self.fixture.out), "wb") as handle:
            handle.write(b"half-built")
        plan = self.plan()
        self.assertIn("temporary output does not already exist", self.failed(plan))

    def test_writing_over_a_source_artifact_is_refused(self):
        plan = self.plan(out=self.fixture.t6b)
        self.assertIn("output path is not a source or reference artifact",
                      self.failed(plan))

    def test_writing_over_the_t7_reference_is_refused(self):
        plan = self.plan(out=self.fixture.t7_ref)
        self.assertIn("output path is not a source or reference artifact",
                      self.failed(plan))

    def test_writing_into_a_protected_directory_is_refused(self):
        with patched(self.fixture), \
             mock.patch.object(orch, "protected_directories",
                               lambda: [os.path.dirname(self.fixture.out)]):
            plan = preflight(self.fixture.out, reference=self.fixture.reference,
                             import_tables=SMALL_IMPORT, reserve=1024)
        self.assertIn("output directory is not a protected directory",
                      [c["check"] for c in plan.failures])

    def test_insufficient_disk_space_fails(self):
        with patched(self.fixture):
            plan = preflight(self.fixture.out, reference=self.fixture.reference,
                             import_tables=SMALL_IMPORT,
                             reserve=10 ** 18)
        self.assertIn("free space exceeds the build reserve",
                      [c["check"] for c in plan.failures])

    def test_a_source_table_with_the_wrong_row_count_fails(self):
        conn = sqlite3.connect(self.fixture.run19)
        conn.execute("INSERT INTO sectors VALUES ('extra','Extra')")
        conn.commit()
        conn.close()
        self.fixture.reference["run19"]["sha256"] = file_digest(self.fixture.run19)
        self.fixture.reference["run19"]["size"] = os.path.getsize(self.fixture.run19)
        plan = self.plan()
        self.assertIn("run19 sectors rows", self.failed(plan))


class ExecutionSequence(unittest.TestCase):
    """
    The execution path, with MOCKED builders. This is not an end-to-end
    rebuild and does not claim to be.
    """

    def setUp(self):
        self.fixture = Fixture()
        self.builder = RecordingBuilder()
        self.runner = RecordingFeatureRunner()

    def tearDown(self):
        self.fixture.close()

    def execute(self, **kwargs):
        with patched(self.fixture):
            return orch.execute_rebuild(
                self.fixture.out, reference=self.fixture.reference,
                archive_dir=self.fixture.archive_dir,
                builder=kwargs.get("builder", self.builder),
                feature_runner=kwargs.get("feature_runner", self.runner))

    def test_the_builder_order_is_preserved(self):
        result = self.execute()
        self.assertEqual(PASS, result["verdict"])
        self.assertEqual(["build_event_studies.py",
                          "build_research_observations.py"],
                         [script for script, _ in self.builder.calls])
        stages = [s["stage"] for s in result["stages"]]
        self.assertEqual(["copy_t6b", "import_reference_data", "event_studies",
                          "research_observations", "phase8_features",
                          "record_provenance"], stages)

    def test_every_builder_is_called_with_apply_against_the_temporary_file(self):
        self.execute()
        temp = temp_path_for(self.fixture.out)
        for _script, args in self.builder.calls:
            self.assertIn("--apply", args)
            self.assertEqual(temp, args[args.index("--db") + 1])
            self.assertNotIn(self.fixture.t6b, args)

    def test_the_explicit_archive_directory_is_passed_to_the_feature_runner(self):
        self.execute()
        self.assertEqual(1, len(self.runner.calls))
        self.assertEqual(self.fixture.archive_dir,
                         self.runner.calls[0]["archive_dir"])
        self.assertEqual(temp_path_for(self.fixture.out),
                         self.runner.calls[0]["db_path"])

    def test_no_alternative_feature_implementation_is_introduced(self):
        """
        The orchestrator must delegate feature computation, not reimplement
        it: its own feature step is a thin wrapper over compute_features'
        functions.
        """
        import inspect
        source = inspect.getsource(orch.compute_phase8_features)
        for delegated in ("cf.load_archived_articles", "cf.load_candles",
                         "cf.load_entity_events", "cf.load_entity_articles",
                         "cf.persist", "build_default_registry", "FeatureEngine",
                         "FeatureContext"):
            self.assertIn(delegated, source)
        for forbidden in ("def _return_over", "def _rsi", "statistics.stdev",
                          "def simple_return"):
            self.assertNotIn(forbidden, source)

    def test_the_source_is_never_opened_writable(self):
        before = file_digest(self.fixture.t6b)
        self.execute()
        self.assertEqual(before, file_digest(self.fixture.t6b))
        self.assertEqual([], orch.sidecars_for(self.fixture.t6b))
        self.assertEqual([], orch.sidecars_for(self.fixture.run19))

    def test_finalization_is_atomic_and_leaves_no_temporary_file(self):
        result = self.execute()
        self.assertTrue(os.path.exists(self.fixture.out))
        self.assertFalse(os.path.exists(temp_path_for(self.fixture.out)))
        self.assertEqual(result["final_sha256"], file_digest(self.fixture.out))
        self.assertEqual(result["temp_sha256"], result["final_sha256"])

    def test_a_failed_builder_does_not_finalize(self):
        builder = RecordingBuilder(fail_on="build_research_observations.py")
        result = self.execute(builder=builder)
        self.assertEqual(FAIL, result["verdict"])
        self.assertFalse(os.path.exists(self.fixture.out))
        self.assertTrue(os.path.exists(temp_path_for(self.fixture.out)),
                        "the partial build is kept as evidence")

    def test_a_failed_reconciliation_does_not_finalize(self):
        # write one feature row too many: the real reconciliation notices
        runner = RecordingFeatureRunner(rows=9)
        result = self.execute(feature_runner=runner)
        self.assertEqual(FAIL, result["verdict"])
        self.assertFalse(os.path.exists(self.fixture.out))
        failing = [c["check"] for c in result["reconciliation"]
                   if c["verdict"] == FAIL]
        self.assertIn("research_features", failing)

    def test_a_repeated_run_cannot_overwrite_the_earlier_artifact(self):
        first = self.execute()
        self.assertEqual(PASS, first["verdict"])
        digest_before = file_digest(self.fixture.out)
        with patched(self.fixture), self.assertRaises(RuntimeError):
            orch.execute_rebuild(self.fixture.out, reference=self.fixture.reference,
                                 archive_dir=self.fixture.archive_dir,
                                 builder=RecordingBuilder(),
                                 feature_runner=RecordingFeatureRunner())
        self.assertEqual(digest_before, file_digest(self.fixture.out))

    def test_execute_rebuild_refuses_a_dirty_preflight_even_when_called_directly(self):
        self.fixture.reference["t6b"]["sha256"] = "0" * 64
        with patched(self.fixture), self.assertRaises(RuntimeError):
            orch.execute_rebuild(self.fixture.out, reference=self.fixture.reference,
                                 archive_dir=self.fixture.archive_dir,
                                 builder=self.builder,
                                 feature_runner=self.runner)
        self.assertEqual([], self.builder.calls)
        self.assertFalse(os.path.exists(self.fixture.out))
        self.assertFalse(os.path.exists(temp_path_for(self.fixture.out)))

    def test_t6b_tables_are_unaltered_by_the_rebuild(self):
        result = self.execute()
        self.assertEqual(PASS, result["verdict"])
        altered = [c for c in result["reconciliation"]
                   if c["check"] == "T6B tables altered by the rebuild"]
        self.assertEqual([[]], [c["observed"] for c in altered])

    def test_the_result_reports_the_logical_fingerprint_and_variable_metadata(self):
        result = self.execute()
        self.assertIn("logical_fingerprint", result)
        self.assertIn("run_specific_metadata", result)
        self.assertEqual(64, len(result["logical_fingerprint"]
                                 ["logical_fingerprint"]))


class LogicalFingerprint(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.a = os.path.join(self.dir, "a.db")
        self.b = os.path.join(self.dir, "b.db")
        for path, order in ((self.a, (1, 2, 3)), (self.b, (3, 1, 2))):
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE canonical_events (canonical_event_id TEXT "
                         "PRIMARY KEY, event_type TEXT)")
            conn.execute("CREATE TABLE event_studies (study_id TEXT PRIMARY KEY, "
                         "event_id TEXT, computed_at TEXT)")
            for index in order:
                conn.execute("INSERT INTO canonical_events VALUES (?,?)",
                             ("ce-%d" % index, "earnings"))
                conn.execute("INSERT INTO event_studies VALUES (?,?,?)",
                             ("es-%d" % index, "ce-%d" % index,
                              "built-at-%d" % index))
            conn.commit()
            conn.close()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def fingerprint(self, path):
        conn = open_read_only(path)
        try:
            return logical_fingerprint(conn)
        finally:
            conn.close()

    def test_it_is_independent_of_physical_row_order(self):
        self.assertEqual(self.fingerprint(self.a)["logical_fingerprint"],
                         self.fingerprint(self.b)["logical_fingerprint"])

    def test_it_ignores_the_volatile_build_time_columns(self):
        before = self.fingerprint(self.a)["logical_fingerprint"]
        conn = sqlite3.connect(self.a)
        conn.execute("UPDATE event_studies SET computed_at = 'a different moment'")
        conn.commit()
        conn.close()
        self.assertEqual(before, self.fingerprint(self.a)["logical_fingerprint"])

    def test_tampering_with_a_stable_field_changes_it(self):
        before = self.fingerprint(self.a)["logical_fingerprint"]
        conn = sqlite3.connect(self.a)
        conn.execute("UPDATE canonical_events SET event_type = 'guidance' "
                     "WHERE canonical_event_id = 'ce-1'")
        conn.commit()
        conn.close()
        self.assertNotEqual(before, self.fingerprint(self.a)["logical_fingerprint"])

    def test_adding_a_stable_row_changes_it(self):
        before = self.fingerprint(self.a)["logical_fingerprint"]
        conn = sqlite3.connect(self.a)
        conn.execute("INSERT INTO canonical_events VALUES ('ce-99','earnings')")
        conn.commit()
        conn.close()
        self.assertNotEqual(before, self.fingerprint(self.a)["logical_fingerprint"])

    def test_the_excluded_columns_are_declared_not_implicit(self):
        result = self.fingerprint(self.a)
        self.assertEqual(["computed_at"],
                         result["tables"]["event_studies"]["excluded_columns"])
        self.assertIn("event_studies", result["volatile_columns_excluded"])
        self.assertIn("t7_run", result["volatile_columns_excluded"])

    def test_run_specific_metadata_is_classified_separately(self):
        conn = sqlite3.connect(self.a)
        conn.execute("CREATE TABLE t7_run (t7_run_id TEXT, started_at TEXT, "
                     "status TEXT)")
        conn.execute("INSERT INTO t7_run VALUES ('t7-x','2026-01-01','complete')")
        conn.execute("CREATE TABLE research_observations (observation_id TEXT, "
                     "observation_created_at TEXT)")
        conn.execute("INSERT INTO research_observations VALUES ('obs-1','now')")
        conn.commit()
        conn.close()
        conn = open_read_only(self.a)
        try:
            variable = run_specific_metadata(conn)
        finally:
            conn.close()
        self.assertEqual("t7-x", variable["t7_run"]["t7_run_id"])
        self.assertIn("event_studies.computed_at", variable)
        self.assertIn("research_observations.observation_created_at", variable)

    def test_a_table_hash_is_sensitive_to_a_column_rename(self):
        conn = open_read_only(self.a)
        try:
            before = table_content_hash(conn, "canonical_events")
        finally:
            conn.close()
        conn = sqlite3.connect(self.a)
        conn.execute("ALTER TABLE canonical_events RENAME COLUMN event_type TO kind")
        conn.commit()
        conn.close()
        conn = open_read_only(self.a)
        try:
            after = table_content_hash(conn, "canonical_events")
        finally:
            conn.close()
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])


class RealArtifactsAreUntouched(unittest.TestCase):
    """The whole point: T9 preserves a procedure, it does not run one."""

    PATHS = ("t6b", "t7_reference", "attempt1_evidence", "run19", "manifest")

    @unittest.skipUnless(
        protected_tests_allowed() and all(os.path.exists(REFERENCE[k]["path"]) for k in
            ("t6b", "t7_reference", "attempt1_evidence")),
        "the recovery artifacts are not on this machine")
    def test_published_hashes_still_match(self):
        for key in self.PATHS:
            spec = REFERENCE[key]
            if not os.path.exists(spec["path"]):
                continue
            self.assertEqual(spec["sha256"], file_digest(spec["path"]), key)

    @unittest.skipUnless(protected_tests_allowed() and os.path.exists(REFERENCE["t6b"]["path"]),
                         "the recovery artifacts are not on this machine")
    def test_no_sidecar_beside_any_artifact(self):
        for key in self.PATHS:
            path = REFERENCE[key]["path"]
            if os.path.exists(path):
                self.assertEqual([], orch.sidecars_for(path), key)

    @unittest.skipUnless(protected_tests_allowed() and os.path.exists(REFERENCE["t7_reference"]["path"]),
                         "the recovery artifacts are not on this machine")
    def test_planning_mode_against_the_real_artifacts_changes_nothing(self):
        before = {k: file_digest(REFERENCE[k]["path"]) for k in self.PATHS
                  if os.path.exists(REFERENCE[k]["path"])}
        plan = preflight(None)
        self.assertEqual([], plan.failures)
        after = {k: file_digest(REFERENCE[k]["path"]) for k in before}
        self.assertEqual(before, after)

    @unittest.skipUnless(protected_tests_allowed() and os.path.exists(REFERENCE["t7_reference"]["path"]),
                         "the recovery artifacts are not on this machine")
    def test_the_real_t7_fingerprint_is_stable_across_two_reads(self):
        path = REFERENCE["t7_reference"]["path"]
        first = self.fingerprint_of(path)
        second = self.fingerprint_of(path)
        self.assertEqual(first, second)
        self.assertEqual(64, len(first))

    @staticmethod
    def fingerprint_of(path):
        conn = open_read_only(path)
        try:
            return logical_fingerprint(conn)["logical_fingerprint"]
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
