"""
tests/safety/test_m04_orchestration.py
------------------------------------------
Mission M04, WP-5 and Phase 3: orchestration, CI hygiene, the CI working copy
(A1), the read-only reports, and the WP-5 code items.

The workflow checks read workflow TEXT (PyYAML only parses it; nothing is
run). Every database is a synthetic temporary one. No network, no broker, no
real database.
"""

import contextlib
import hashlib
import inspect
import io
import json
import math
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
UTC = timezone.utc

try:
    import yaml
except ImportError:  # pragma: no cover - PyYAML is in the test environment
    yaml = None


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


def _workflows():
    return sorted(name for name in os.listdir(WORKFLOWS) if name.endswith(".yml"))


def _doc(name):
    with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def _steps(doc):
    return [step for job in doc["jobs"].values() for step in job.get("steps", [])]


def _code_lines(run):
    return [line.split("#", 1)[0] for line in (run or "").splitlines()]


@unittest.skipUnless(yaml is not None and os.path.isdir(WORKFLOWS), "PyYAML or the workflows are unavailable")
class TestPipelineOrchestration(unittest.TestCase):
    """QB-001, QB-002, QB-003, QB-015 and the two read-only reports."""

    def setUp(self):
        self.doc = _doc("pipeline.yml")
        self.steps = self.doc["jobs"]["pipeline"]["steps"]
        self.by_id = {s["id"]: s for s in self.steps if "id" in s}
        self.index = {s.get("id") or s["name"]: i for i, s in enumerate(self.steps)}

    def test_a_failed_input_stage_skips_its_dependants(self):
        gates = {"s03": "s02", "s06": "s05", "s07": "s06", "s09": "s07", "s10": "s09", "s11": "s10"}
        for stage, upstream in gates.items():
            self.assertEqual(self.by_id[stage]["if"], f"steps.{upstream}.outcome == 'success'", stage)
            self.assertTrue(self.by_id[stage]["continue-on-error"], stage)
        self.assertIn("steps.s06.outcome == 'success'", self.by_id["s06b"]["if"])
        self.assertIn("steps.s10.outcome == 'success'", self.by_id["s11b"]["if"])
        for opt_in in ("s06b", "s08b", "s11b"):                    # still opt-in, never enabled here
            self.assertIn("vars.QUANT_PIT_PATH == 'enabled'", self.by_id[opt_in]["if"])

    def test_the_summary_names_a_skip_by_dependency(self):
        report = next(s for s in self.steps if s["name"] == "Report what actually ran")["run"]
        self.assertIn("skipped (dependency", report)
        self.assertIn('$(dep "${{ steps.s09.outcome }}" "${{ steps.s07.outcome }}" 7)', report)

    def test_the_verdict_counts_the_opt_in_stages_and_the_dashboard_commit(self):
        report = next(s for s in self.steps if s["name"] == "Report what actually ran")["run"]
        loop = report[report.index("for o in"):report.index("done")]
        for step in ("s06b", "s08b", "s11b", "commit_dashboard"):
            self.assertIn("${{ steps.%s.outcome }}" % step, loop)
        self.assertIn('[ "$o" = "failure" ] && FAILED=$((FAILED+1))', report)

    def test_the_dashboard_commit_is_identified_and_swallows_nothing(self):
        commit = self.by_id["commit_dashboard"]
        self.assertEqual(commit["if"], "always() && steps.publish.outcome == 'success'")
        self.assertNotIn("|| true", commit["run"])
        self.assertIn("git push", commit["run"])
        self.assertNotIn("continue-on-error", commit)

    def test_a_failed_run_alerts_once_without_data(self):
        alert = next(s for s in self.steps if s["name"].startswith("Alert on failure"))
        self.assertEqual(alert["if"], "failure()")
        self.assertTrue(alert["continue-on-error"])
        self.assertEqual(alert["run"], "python scripts/notify_workflow_failure.py")
        self.assertEqual(set(alert["env"]), {"SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD",
                                             "ALERT_EMAIL_TO"})
        self.assertEqual(self.steps[-1], alert)                           # after the verdict

    def test_the_reports_are_read_only_report_only_and_before_publication(self):
        for step_id, script in (("data_health", "data_health_report.py"), ("monitoring", "model_monitoring_report.py")):
            step = self.by_id[step_id]
            self.assertTrue(step["continue-on-error"], step_id)
            self.assertIn(script, step["run"])
            self.assertIn('--db "$ML_DB"', step["run"])
            self.assertNotIn("--apply", step["run"])
            self.assertGreater(self.index[step_id], self.index["s16"])
            self.assertLess(self.index[step_id], self.index["publish"])
        self.assertEqual(self.by_id["publish"]["if"], "always() && steps.verify_durability.outcome == 'success'")

    def test_incremental_studies_in_the_pipeline_only(self):
        self.assertIn("--incremental", self.by_id["s05"]["run"])
        for step in _steps(_doc("build_event_studies.yml")):
            self.assertNotIn("--incremental", step.get("run", "") or "")


@unittest.skipUnless(yaml is not None and os.path.isdir(WORKFLOWS), "PyYAML or the workflows are unavailable")
class TestWorkflowHygiene(unittest.TestCase):
    """QB-010, QB-011, QB-014, QB-018, A1 and the owner decisions O-M03-4 / O-M03-5."""

    def test_every_job_has_a_timeout_and_every_workflow_a_permission_block(self):
        for name in _workflows():
            doc = _doc(name)
            self.assertIn("permissions", doc, name)
            for job_id, job in doc["jobs"].items():
                self.assertIsInstance(job.get("timeout-minutes"), int, (name, job_id))
                self.assertLessEqual(job["timeout-minutes"], 240, (name, job_id))

    def test_python_is_set_up_before_the_first_call_and_requirements_installed(self):
        for name in _workflows():
            for job_id, job in _doc(name)["jobs"].items():
                steps = job.get("steps", [])
                runs = [s.get("run", "") or "" for s in steps]
                calls = [i for i, r in enumerate(runs) if re.search(r"\bpython3?\s", "\n".join(_code_lines(r)))]
                if not calls:
                    continue
                setup = [i for i, s in enumerate(steps) if "setup-python" in str(s.get("uses", ""))]
                self.assertTrue(setup and setup[0] < calls[0], (name, job_id))
                self.assertTrue(any("pip install -r requirements.txt" in r for r in runs), (name, job_id))

    def test_no_push_or_pull_is_ever_swallowed(self):
        for name in _workflows():
            for step in _steps(_doc(name)):
                for line in _code_lines(step.get("run")):
                    if re.search(r"git (push|pull)\b", line):
                        self.assertNotIn("|| true", line, (name, line))

    def test_the_ci_working_copy_lives_outside_data(self):
        """A1: one variable per job, set before its first use; no protected path, no waiver."""
        for name in _workflows():
            for job_id, job in _doc(name)["jobs"].items():
                runs = [s.get("run", "") or "" for s in job.get("steps", [])]
                for run in runs:
                    for line in _code_lines(run):
                        self.assertNotIn("data/marketlens.db", line, (name, line))
                        self.assertNotIn("--allow-protected-db", line, (name, line))
                uses = [i for i, r in enumerate(runs) if "$ML_DB" in r and "ML_DB=" not in r]
                sets = [i for i, r in enumerate(runs)
                        if 'echo "ML_DB=$RUNNER_TEMP/marketlens-ci/marketlens_ci.db" >> "$GITHUB_ENV"' in r]
                if uses:
                    self.assertEqual(len(sets), 1, (name, job_id))
                    self.assertLess(sets[0], uses[0], (name, job_id))
                    downloads = [i for i, r in enumerate(runs) if "db_publication.py download" in r]
                    self.assertTrue(downloads and sets[0] < downloads[0], (name, job_id))

    def test_the_guard_does_not_protect_the_ci_copy_and_still_protects_data(self):
        from src.safety.protected_paths import is_protected
        folder = tempfile.mkdtemp(prefix="m04-a1-")
        try:
            self.assertFalse(is_protected(os.path.join(folder, "marketlens-ci", "marketlens_ci.db")))
            self.assertTrue(is_protected(os.path.join(folder, "data", "marketlens.db")))      # unchanged
            self.assertTrue(is_protected(os.path.join(folder, "data", "marketlens_corpus_v2.db")))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_archives_stay_in_the_repository_and_follow_a_successful_sync(self):
        for name in ("daily.yml", "archive_articles.yml"):
            steps = _steps(_doc(name))
            runs = [s.get("run", "") or "" for s in steps]
            sync = next(i for i, r in enumerate(runs) if "migrate_news_to_canonical.py" in r)
            archive = next(i for i, r in enumerate(runs) if "archive_old_articles.py" in r)
            self.assertEqual(steps[sync]["id"], "sync_canonical", name)
            self.assertLess(sync, archive, name)
            self.assertEqual(steps[archive]["if"], "steps.sync_canonical.outcome == 'success'", name)
            for i in (sync, archive):
                self.assertIn("--archive-dir data/archives", runs[i], name)
        for name in _workflows():
            for step in _steps(_doc(name)):
                run = step.get("run", "") or ""
                if "populate_events.py" in run or "compute_features.py" in run:
                    for line in _code_lines(run):
                        if re.search(r"python3? scripts/(populate_events|compute_features)\.py", line):
                            self.assertIn("--archive-dir data/archives", line, (name, line))

    def test_owner_decisions_raw_pruning_unwired_and_no_index_migration(self):
        for name in _workflows():
            text = "\n".join(line for s in _steps(_doc(name)) for line in _code_lines(s.get("run")))
            for line in text.splitlines():
                if "reduce_database_size.py" in line:
                    self.assertNotIn("--archive-dir", line, name)                    # O-M03-5
            self.assertNotRegex(text, r"unique_index_migrations|apply-unique|--migrate-unique", name)  # O-M03-4

    def test_the_daily_run_alerts_on_failure(self):
        steps = _steps(_doc("daily.yml"))
        self.assertEqual(steps[-1]["if"], "failure()")
        self.assertEqual(steps[-1]["run"], "python scripts/notify_workflow_failure.py")


class TestFailureAlert(unittest.TestCase):
    """QB-015: the message carries the run's identity and nothing else."""

    ENV = {"GITHUB_WORKFLOW": "Research Pipeline (all stages, automatic)",
           "GITHUB_WORKFLOW_REF": "someone/somerepo/.github/workflows/pipeline.yml@refs/heads/main",
           "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "someone/somerepo",
           "GITHUB_RUN_ID": "123456", "GITHUB_RUN_ATTEMPT": "2", "GITHUB_SHA": "a" * 40,
           "SMTP_PASSWORD": "not-a-real-password-xyz", "POLYGON_API_KEY": "not-a-real-key-xyz"}

    def test_the_body_holds_only_validated_identity_fields(self):
        from scripts import notify_workflow_failure as alert
        subject, body = alert.build_alert(alert.fields_from_env(self.ENV),
                                          now=datetime(2026, 12, 1, 3, 0, tzinfo=UTC))
        self.assertIn("pipeline.yml@refs/heads/main", body)
        self.assertIn("Research Pipeline (all stages, automatic)", subject)   # a comma is allowed (review F11)
        self.assertNotIn("someone/somerepo/.github", body)                  # the file, not the ref prefix
        self.assertIn("https://github.com/someone/somerepo/actions/runs/123456", body)
        self.assertIn("a" * 40, body)
        for secret in ("not-a-real-password-xyz", "not-a-real-key-xyz"):
            self.assertNotIn(secret, subject + body)

    def test_an_unexpected_value_is_never_copied_into_the_message(self):
        from scripts import notify_workflow_failure as alert
        env = dict(self.ENV, GITHUB_WORKFLOW="x\nSMTP_PASSWORD=leak", GITHUB_RUN_ID="12; rm -rf /",
                   GITHUB_SHA="not-a-sha")
        subject, body = alert.build_alert(alert.fields_from_env(env))
        self.assertNotIn("leak", subject + body)
        self.assertNotIn("rm -rf", body)
        self.assertIn(alert.UNAVAILABLE, body)

    def test_sending_never_fails_the_job(self):
        from scripts import notify_workflow_failure as alert
        sent = []
        configured = SimpleNamespace(is_configured=lambda: True,
                                     send_message=lambda subject, body: sent.append((subject, body)) or False)
        missing = SimpleNamespace(is_configured=lambda: False, send_message=lambda *a: self.fail("sent"))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(alert.main(self.ENV, notifier=configured), 0)
            self.assertEqual(alert.main(self.ENV, notifier=missing), 0)
        self.assertEqual(len(sent), 1)
        self.assertNotIn("not-a-real-password-xyz", out.getvalue())


class TestStrictDashboardJson(unittest.TestCase):
    """QB-248: no NaN or Infinity reaches the page."""

    def test_non_finite_numbers_become_null_and_the_blob_is_strict(self):
        from src.dashboard import strict_json
        data = {"a": float("nan"), "b": [1.5, float("inf"), {"c": -float("inf")}], "d": (2, float("nan")),
                "e": "text", "f": None, "g": 0.25}
        blob = strict_json(data)

        def refuse(token):
            raise ValueError(token)
        parsed = json.loads(blob, parse_constant=refuse)
        self.assertEqual(parsed, {"a": None, "b": [1.5, None, {"c": None}], "d": [2, None],
                                  "e": "text", "f": None, "g": 0.25})

    def test_the_page_uses_the_strict_serialiser(self):
        source = _read("src", "dashboard.py")
        self.assertIn("json_blob = strict_json(data)", source)
        self.assertNotIn("json.dumps(data, ensure_ascii=False, default=str)", source)


class TestPopulateEvents(unittest.TestCase):
    """QB-036 (batched entity lookup, same order) and QB-256 (archive bounds)."""

    def setUp(self):
        from tests.scripts.test_archive_aware_scanning import ScanCase
        self.case = ScanCase()
        self.case.setUp()

    def tearDown(self):
        self.case.tearDown()

    def test_the_batched_lookup_returns_the_per_article_order(self):
        import scripts.populate_events as pe
        c = self.case
        for index, article in enumerate(("a1", "a2", "a3")):
            c.live(article, published_at=f"2026-08-0{index + 1}T10:00:00+00:00")
            c.entities(article, "zeta", "mu", "alpha", "beta")              # inserted out of order
        per_article = {a: [r[0] for r in c.conn.execute(
            "SELECT entity_id FROM article_entities WHERE article_id = ? AND entity_type = 'company'", (a,))]
            for a in ("a1", "a2", "a3")}
        rows = pe.load_articles_with_entities(c.conn, None, None)
        self.assertEqual({r["article_id"]: r["_entity_ids"] for r in rows}, per_article)
        self.assertEqual(per_article["a1"], ["alpha", "beta", "mu", "zeta"])  # the primary key's order
        self.assertNotIn('WHERE article_id = ? AND entity_type', inspect.getsource(pe.load_articles_with_entities))

    def test_since_and_limit_bound_the_archived_rows_too(self):
        from tests.scripts.test_archive_aware_scanning import archived_record
        c = self.case
        c.live("live-1", published_at="2026-08-01T10:00:00+00:00")
        c.entities("live-1", "co")
        records = []
        for index, day in enumerate(("2026-05-01", "2026-06-01", "2026-07-01", "2026-07-15")):
            records.append(archived_record(f"arch-{index}", published_at=f"{day}T10:00:00+00:00"))
            c.entities(f"arch-{index}", "co")
        records.append(archived_record("arch-undated", published_at=None))
        c.entities("arch-undated", "co")
        c.archive_file("2026-07", *records)
        everything, report = c.scan()
        self.assertEqual(report.archive_bounded_out, 0)
        self.assertEqual(len(everything), 6)
        since, report = c.scan(since="2026-06-15")
        self.assertEqual(c.ids(since), ["arch-2", "arch-3", "live-1"])
        self.assertEqual(report.archive_bounded_out, 3)                     # incl. the undated one
        limited, report = c.scan(limit=3)
        self.assertEqual(c.ids(limited), ["arch-2", "arch-3", "live-1"])     # newest first, total 3
        self.assertEqual(report.archive_bounded_out, 3)


class TestPriceCacheCounts(unittest.TestCase):
    """QB-240: the counts are rows actually inserted."""

    def test_vintage_and_cache_counts_skip_ignored_rows(self):
        from scripts import cache_price_candles as cpc
        from src.data_access.price_cache_schema import initialize_price_cache_schema
        from src.impact.engine import Candle
        conn = sqlite3.connect(":memory:")
        initialize_price_cache_schema(conn)
        moment = datetime(2026, 8, 3, 4, 0, tzinfo=UTC)
        candles = [Candle(timestamp=moment + timedelta(days=i), open_=1, high=2, low=0.5, close=1.5,
                          volume=100, adjusted_close=1.5) for i in range(3)]
        self.assertEqual(cpc.store_candles(conn, "i", "1d", candles), 3)
        self.assertEqual(cpc.store_candles(conn, "i", "1d", candles + [Candle(
            timestamp=moment + timedelta(days=9), open_=1, high=2, low=0.5, close=1.5, volume=1,
            adjusted_close=1.5)]), 1)
        self.assertEqual(cpc.store_vintage(conn, "i", "1d", candles, "v1"), 3)
        self.assertEqual(cpc.store_vintage(conn, "i", "1d", candles, "v1"), 0)
        conn.close()


class TestLedgerIdentity(unittest.TestCase):
    """QB-203: the ledger names the workflow FILE and the code commit."""

    def test_the_identity_adds_file_and_commit_and_degrades_to_the_name(self):
        from src.pipeline.db_publication import Identity, workflow_identity
        env = {"GITHUB_WORKFLOW": "MarketLens Daily Pipeline",
               "GITHUB_WORKFLOW_REF": "owner/repo/.github/workflows/daily.yml@refs/heads/main",
               "GITHUB_SHA": "b" * 40}
        self.assertEqual(workflow_identity(env),
                         "MarketLens Daily Pipeline (.github/workflows/daily.yml@refs/heads/main, code %s)" % ("b" * 40))
        self.assertEqual(workflow_identity({"GITHUB_WORKFLOW": "MarketLens Daily Pipeline"}),
                         "MarketLens Daily Pipeline")                       # exactly the old value
        self.assertEqual(workflow_identity({}), "")
        twin = dict(env, GITHUB_WORKFLOW_REF="owner/repo/.github/workflows/archive_articles.yml@refs/heads/main")
        self.assertNotEqual(workflow_identity(env), workflow_identity(twin))  # same display name, told apart
        with mock.patch.dict(os.environ, dict(env, GITHUB_RUN_ID="7"), clear=False):
            self.assertIn(".github/workflows/daily.yml", Identity.from_env().workflow)
            self.assertEqual(Identity.from_env(workflow="explicit").workflow, "explicit")

    def test_the_ledger_schema_is_unchanged(self):
        from src.pipeline import db_publication as pub
        self.assertEqual(pub.COMMON_FIELDS, frozenset({"schema", "seq", "type", "prev_entry_hash", "recorded_at",
                                                       "workflow", "workflow_run", "entry_hash"}))


class TestFusion(unittest.TestCase):
    """QB-057 (batched hydration, identical) and QB-058 (unmapped ids fail closed)."""

    def test_get_many_equals_get(self):
        from tests.events.test_event_repository import make_event, new_repo
        repo = new_repo()
        events = [make_event("e1", entity_ids=("tsmc", "nvidia", "amd"), article_id="a9",
                             instruments=("i-2", "i-1"), sectors=("s-b", "s-a")),
                  make_event("e2", entity_ids=("apple",), article_id="a1"),
                  make_event("e3", entity_ids=("x", "y"), article_id="a5", instruments=("i-9",))]
        for event in events:
            repo.save(event)
        many = repo.get_many(["e3", "e1", "missing", "e2", "e1"], chunk=2)
        self.assertEqual(set(many), {"e1", "e2", "e3"})
        for event_id in ("e1", "e2", "e3"):
            self.assertEqual(many[event_id], repo.get(event_id), event_id)

    def test_an_unmapped_canonical_reference_writes_nothing(self):
        import scripts.fuse_events as fuse
        conn = sqlite3.connect(":memory:")
        engine = SimpleNamespace(
            canonical_events={},
            decisions=[SimpleNamespace(canonical_event_id="engine-uuid-1", report_id="r1")],
            contradictions=[], review_cases=[], timeline=[])
        before = conn.total_changes
        with self.assertRaises(fuse.UnmappedCanonicalReference):
            fuse.persist(conn, engine)
        self.assertEqual(conn.total_changes, before)
        # D5: the fusion_timeline write is untouched (still id_map.get).
        self.assertIn("id_map.get(t.canonical_event_id)", inspect.getsource(fuse.persist))
        conn.close()

    def test_stored_decisions_are_read_once(self):
        import scripts.fuse_events as fuse
        source = inspect.getsource(fuse.persist)
        self.assertNotIn("FROM fusion_decisions WHERE decision_id = ?", source)
        self.assertNotIn("repo.get(row", inspect.getsource(fuse.load_reports))


class TestIncrementalEventStudies(unittest.TestCase):
    """QB-078: an incremental build is byte-identical to a full one."""

    TABLES = ("event_studies", "event_study_returns", "event_study_volume", "event_study_volatility")

    def setUp(self):
        from tests.scripts.test_build_event_studies import seed_db
        handle, self.path = tempfile.mkstemp(suffix=".sqlite")
        os.close(handle)
        os.remove(self.path)
        seed_db(self.path)

    def tearDown(self):
        for suffix in ("", "-journal", "-wal", "-shm"):
            try:
                os.remove(self.path + suffix)
            except OSError:
                pass

    def run_stage(self, *extra, code="abc1234"):
        from scripts import build_event_studies as stage
        argv, sys.argv = sys.argv, ["build_event_studies.py", "--db", self.path, "--apply", *extra]
        try:
            with mock.patch("src.research.code_version.code_version_of", return_value=code), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(stage.main(), 0)
        finally:
            sys.argv = argv
        return out.getvalue()

    def snapshot(self, with_computed_at=True):
        conn = sqlite3.connect(self.path)
        try:
            out = {}
            for table in self.TABLES:
                columns = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")
                           if with_computed_at or r[1] != "computed_at"]
                out[table] = conn.execute(f"SELECT {', '.join(columns)} FROM {table} ORDER BY 1, 2").fetchall()
            return out
        finally:
            conn.close()

    def test_unchanged_inputs_are_skipped_and_the_rows_stay_identical(self):
        self.run_stage()
        full = self.snapshot()
        self.assertEqual(len(full["event_studies"]), 1)
        self.assertTrue(full["event_study_returns"])
        printed = self.run_stage("--incremental")
        self.assertIn("1 studii neschimbate", printed)
        self.assertEqual(self.snapshot(), full)                              # byte-identical, computed_at kept
        self.run_stage()                                                    # a full rebuild recomputes ...
        self.assertEqual(self.snapshot(with_computed_at=False),
                         {t: [tuple(v for c, v in zip(self.columns(t), r) if c != "computed_at") for r in rows]
                          for t, rows in full.items()})                     # ... the same values
        self.assertNotEqual(self.snapshot()["event_studies"], full["event_studies"])   # restamped only

    def columns(self, table):
        conn = sqlite3.connect(self.path)
        try:
            return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        finally:
            conn.close()

    def test_a_changed_input_or_an_unknown_code_version_rebuilds(self):
        self.run_stage()
        conn = sqlite3.connect(self.path)
        conn.execute("UPDATE price_candle_cache SET close = close + 1 WHERE instrument_id = 'inst-nvda' "
                     "AND timestamp = (SELECT MAX(timestamp) FROM price_candle_cache WHERE instrument_id='inst-nvda')")
        conn.commit()
        conn.close()
        self.assertIn("0 studii neschimbate", self.run_stage("--incremental"))
        self.assertIn("1 studii neschimbate", self.run_stage("--incremental"))
        self.assertIn("0 studii neschimbate", self.run_stage("--incremental", code="def5678"))
        self.assertIn("nothing is skipped", self.run_stage("--incremental", code=""))

    def test_without_the_flag_every_study_is_rebuilt(self):
        self.run_stage()
        self.assertNotIn("neschimbate", self.run_stage())


class TestConnectionAdoption(unittest.TestCase):
    """QB-189 remainder: the last entry points open through the shared M02 helper."""

    def test_the_entry_points_use_open_pipeline_db(self):
        for parts in (("run_daily.py",), ("run_weekly_backfill.py",),
                      ("scripts", "migrate_registries_to_canonical.py")):
            source = _read(*parts)
            self.assertIn("open_pipeline_db(", source, parts)
            self.assertIn("foreign_keys=False", source, parts)             # behaviour unchanged (QB-187)
        self.assertNotIn("dashboard_conn = sqlite3.connect(db_path)", _read("run_daily.py"))

    def test_a_given_connection_is_used(self):
        from scripts.migrate_registries_to_canonical import run_migration
        from src.news_database import NewsDatabase
        conn = sqlite3.connect(":memory:")
        summary = run_migration(conn=conn)
        self.assertGreater(conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0], 0)
        self.assertGreater(summary["companies"], 0)
        database = NewsDatabase(":memory:", conn=conn)
        self.assertIs(database._conn, conn)
        conn.close()


class TestModelMonitoringReport(unittest.TestCase):
    """QB-097: read-only calibration and drift report."""

    def setUp(self):
        from src.data_access.model_schema import initialize_model_schema
        from src.data_access.research_schema import initialize_research_schema
        handle, self.path = tempfile.mkstemp(suffix=".sqlite")
        os.close(handle)
        conn = sqlite3.connect(self.path)
        initialize_research_schema(conn)
        initialize_model_schema(conn)
        start = datetime(2026, 1, 1, 15, 0, tzinfo=UTC)
        conn.execute("""INSERT INTO trained_models (trained_model_id, model_id, model_qualified_id, name, task,
            family, model_version, label_name, label_version, hyperparameters_json, parameters_json,
            feature_names_json, train_start, train_end, train_sample_size, status, training_notes_json, trained_at)
            VALUES ('tm-1','ridge','ridge:v1','Ridge','abnormal_return','ridge_regression','v1',
                    'd5.abnormal_return','v1','{}','{}','["f.a"]',?,?,40,'evaluated','[]',?)""",
                     (start.isoformat(), (start + timedelta(days=39)).isoformat(),
                      (start + timedelta(days=40)).isoformat()))
        for day in range(80):
            cutoff = (start + timedelta(days=day)).isoformat()
            obs = f"o{day:03d}"
            conn.execute("""INSERT INTO research_observations (observation_id, event_id, instrument_id,
                benchmark_id, event_type, event_time, information_time, information_cutoff, quality_level,
                event_cluster_id, observation_created_at, dataset_version)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", (obs, "e" + obs, "i", "b", "earnings", cutoff, cutoff,
                                                       cutoff, "high", "c", cutoff, "v1"))
            value = 1.0 if day < 40 else 5.0                                  # drift after training
            conn.execute("INSERT INTO research_features (observation_id, qualified_name, namespace, value_json, "
                         "as_of, source, calculation, feature_version, is_contemporaneous) VALUES (?,?,?,?,?,?,?,?,?)",
                         (obs, "f.a", "f", json.dumps(value), cutoff, "t", "t", "v1", 0))
            if day >= 40:
                conn.execute("INSERT INTO predictions (prediction_id, trained_model_id, model_qualified_id, "
                             "observation_id, predicted_value, information_cutoff, predicted_at) "
                             "VALUES (?,?,?,?,?,?,?)", ("p" + obs, "tm-1", "ridge:v1", obs,
                                                        0.01 if day % 2 else -0.01, cutoff, cutoff))
                conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at) "
                             "VALUES (?,?,?,?)", (obs, "d5.abnormal_return", json.dumps(0.02), cutoff))
        conn.commit()
        conn.close()

    def tearDown(self):
        for suffix in ("", "-journal", "-wal", "-shm"):
            try:
                os.remove(self.path + suffix)
            except OSError:
                pass

    def test_drift_and_performance_after_training_and_the_file_is_untouched(self):
        from scripts import model_monitoring_report as report_script
        with open(self.path, "rb") as handle:
            before = hashlib.sha256(handle.read()).hexdigest()
        out = tempfile.mkdtemp(prefix="m04-monitor-")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                # M09 A9.5: the full report is the owner-detail view (the default is counts only).
                self.assertEqual(report_script.main(["--db", self.path, "--out", out, "--owner-detail"], env={}), 0)
            name = next(n for n in os.listdir(out) if n.endswith(".json"))
            with open(os.path.join(out, name), encoding="utf-8") as handle:
                report = json.load(handle)
            self.assertTrue(any(n.endswith(".md") for n in os.listdir(out)))
        finally:
            shutil.rmtree(out, ignore_errors=True)
        with open(self.path, "rb") as handle:
            self.assertEqual(hashlib.sha256(handle.read()).hexdigest(), before)
        model = report["models"][0]
        self.assertEqual(model["drifted_features"], ["f.a"])
        self.assertEqual(model["resolved_after_training"], 40)
        self.assertAlmostEqual(model["after_training"]["directional_accuracy"], 0.5)

    def test_a_probabilistic_model_is_scored_at_its_own_threshold(self):
        from scripts import model_monitoring_report as report_script
        conn = sqlite3.connect(self.path)
        conn.execute("UPDATE trained_models SET family = 'logistic_regression', "
                     "parameters_json = '{\"family\": \"logistic_regression\"}'")
        conn.execute("UPDATE predictions SET predicted_value = CASE WHEN observation_id > 'o060' "
                     "THEN 0.8 ELSE 0.3 END")                                # P(up), always > 0
        conn.commit()
        report = report_script.build_report(conn)
        conn.close()
        after = report["models"][0]["after_training"]
        self.assertEqual(after["decision_threshold"], 0.5)
        self.assertNotIn("mae", after)                                       # a probability is not a return
        self.assertAlmostEqual(after["directional_accuracy"], 19 / 40)        # not the base rate (1.0)

    def test_the_protected_predictor_and_d20_models_are_never_read(self):
        from scripts import model_monitoring_report as report_script
        conn = sqlite3.connect(self.path)
        conn.execute("UPDATE trained_models SET feature_names_json = '[\"f.a\", \"market.return_60d\"]'")
        conn.execute("INSERT INTO research_features (observation_id, qualified_name, namespace, value_json, as_of, "
                     "source, calculation, feature_version, is_contemporaneous) "
                     "SELECT observation_id, 'market.return_60d', 'market', '9.9', as_of, 't', 't', 'v1', 0 "
                     "FROM research_features WHERE qualified_name = 'f.a'")
        conn.commit()
        report = report_script.build_report(conn)
        self.assertNotIn("market.return_60d", report["models"][0]["feature_drift"])
        conn.execute("UPDATE trained_models SET label_name = 'd20.abnormal_return'")
        conn.commit()
        self.assertEqual(report_script.build_report(conn)["models"], [])
        conn.close()
        source = _read("scripts", "model_monitoring_report.py")
        self.assertIn("AND qualified_name NOT IN", source)
        self.assertIn("NOT LIKE 'd20.%'", source)

    def test_below_the_minimum_sample_nothing_is_claimed(self):
        from scripts import model_monitoring_report as report_script
        conn = sqlite3.connect(self.path)
        conn.execute("DELETE FROM research_labels WHERE observation_id > 'o050'")
        conn.commit()
        conn.close()
        conn = sqlite3.connect(self.path)
        report = report_script.build_report(conn)
        conn.close()
        model = report["models"][0]
        self.assertNotIn("after_training", model)
        self.assertTrue(any("insufficient sample" in note for note in model["notes"]))

    def test_the_new_report_scripts_require_a_database_and_refuse_a_protected_one(self):
        from scripts import audit_duplicate_comparisons, model_monitoring_report
        folder = tempfile.mkdtemp(prefix="m04-guard-")
        try:
            protected = os.path.join(folder, "data", "marketlens.db")
            os.makedirs(os.path.dirname(protected))
            for module in (model_monitoring_report, audit_duplicate_comparisons):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                    module.main(["--out", folder])
                self.assertEqual(caught.exception.code, 2)
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as refused:
                    module.main(["--db", protected, "--out", folder])
                self.assertEqual(refused.exception.code, 2)
                self.assertFalse(os.path.exists(protected))                   # never created
        finally:
            shutil.rmtree(folder, ignore_errors=True)


@unittest.skipUnless(os.path.isfile(os.path.join(ROOT, "docs", "quanonic", "M04_DOCUMENTATION_CORRECTIONS.md")),
                     "the documentation suite is not in this tree (e.g. a restricted verification copy)")
class TestDocumentedCounts(unittest.TestCase):
    """QB-187, QB-213, QB-243: the counts in the M04 correction note equal the code."""

    @staticmethod
    def _sql_constants(path):
        import ast
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                      if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                      and node.body and isinstance(node.body[0], ast.Expr)
                      and isinstance(getattr(node.body[0], "value", None), ast.Constant)}
        return [node.value for node in ast.walk(tree)
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings]

    def test_counts_match_the_code(self):
        note = _read("docs", "quanonic", "M04_DOCUMENTATION_CORRECTIONS.md")
        references, add_column_sites = 0, 0
        for folder, _dirs, files in os.walk(os.path.join(ROOT, "src")):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(folder, name)
                for text in self._sql_constants(path):
                    references += len(re.findall(r"\bREFERENCES\s+\w+\s*\(", text))
                if os.path.basename(folder) == "data_access":
                    with open(path, encoding="utf-8") as handle:
                        add_column_sites += sum(1 for line in handle if "conn.execute(" in line
                                                and "ALTER TABLE" in line and "ADD COLUMN" in line)
        self.assertEqual(references, 7)
        self.assertIn("**7** executable `REFERENCES` clauses", note)
        self.assertEqual(add_column_sites, 9)
        self.assertIn("**9** executable", note)
        decisions = _read("docs", "quanonic", "ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md")
        self.assertEqual(len(re.findall(r"(?m)^### B-", decisions)), 12)
        self.assertIn("**12**", note)


if __name__ == "__main__":
    unittest.main()
