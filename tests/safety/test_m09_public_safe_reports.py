"""
M09 A9.5 (O-M08-6 option (c), M08 review finding F11).

  * The data-health and model-monitoring reports that `pipeline.yml` uploads as
    a run artifact are COUNTS ONLY by default (`public-report-v1`): no sample,
    no example row, no identifier, no free error text, no database path, no
    accuracy figure, no feature name. Planted values never reach the files or
    the printed log.
  * The full report is written only with `--owner-detail`, which is refused on
    a GitHub runner before the database is opened.
  * `scripts/run_health_summary.py` reads the same headline counts from the
    public file as from the full one.
  * Every Python script that a workflow runs prints through
    `stage-output-filter-v1` (static inventory of the workflow files).

Synthetic databases in temporary folders only; no network, no real database.
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _path in (ROOT, os.path.join(ROOT, "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import scripts.data_health_report as dhr  # noqa: E402
import scripts.model_monitoring_report as mmr  # noqa: E402
from src.safety import protected_content as pc  # noqa: E402
from src.safety import public_report as pr  # noqa: E402
from src.safety import stage_output as so  # noqa: E402
from tests.safety.test_data_health_report import build_relations_db  # noqa: E402

PLANT = "zzqt"
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
RUNNER = {"GITHUB_ACTIONS": "true"}


def _token_like() -> str:
    return "gh" + "p_" + "Z" * 24          # built at run time: no secret-shaped literal in the file


def plant_health_db(path: str) -> None:
    """The QB-188 relations (each with one orphan id) plus planted identifiers and free text."""
    build_relations_db(path)
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE price_candle_cache (instrument_id TEXT, interval TEXT, timestamp TEXT);
        INSERT INTO price_candle_cache VALUES ('ZZQT-inst-1', '1d', '2026-11-02T05:00:00+00:00'),
            ('ZZQT-inst-1', '1d', '2026-11-17T05:00:00+00:00'), ('ZZQT-inst-2', '1d', '2026-11-02T05:00:00+00:00');
        CREATE TABLE price_cache_vintage_checks (instrument_id TEXT, interval TEXT, checked_at TEXT,
            consistent INTEGER, max_relative_change REAL);
        INSERT INTO price_cache_vintage_checks VALUES ('ZZQT-inst-2', '1d', '2026-11-18T00:00:00+00:00', 0, 0.37);
        CREATE TABLE price_fetch_outcomes (instrument_id TEXT, interval TEXT, outcome TEXT, range_start TEXT,
            range_end TEXT, attempted_at TEXT);
        INSERT INTO price_fetch_outcomes VALUES
            ('ZZQT-inst-2', '1m', 'forbidden', '2026-11-01', '2026-11-02', '2026-11-03'),
            ('ZZQT-inst-1', '1d', 'forbidden', '2026-11-01', '2026-11-02', '2026-11-03'),
            ('ZZQT-inst-1', '1d', 'ZZQT Free Text: see /home/runner/x', 's', 'e', 't');
        CREATE TABLE news_fetch_outcomes (run_id TEXT, provider TEXT, source TEXT, outcome TEXT,
            fetched_at TEXT, error TEXT);
        ALTER TABLE events ADD COLUMN ingestion_time TEXT;
        INSERT INTO events (event_id, ingestion_time) VALUES ('e2', '2026-11-20T00:00:00+00:00');
        CREATE TABLE fusion_review_cases (review_id TEXT, reason TEXT, resolved INTEGER);
        INSERT INTO fusion_review_cases VALUES ('r1', 'marginal', 0), ('r2', 'ZZQT Reason: C:/x', 0);
        CREATE TABLE brokers (broker_id TEXT, adapter TEXT);
        INSERT INTO brokers VALUES ('ZZQT-acct-mock', 'ibkr/mock'), ('real', 'ibkr/gateway');
        CREATE TABLE execution_orders (order_id TEXT, broker_id TEXT);
        INSERT INTO execution_orders VALUES ('o1', 'ZZQT-acct-mock'), ('o2', 'real');
        CREATE TABLE articles (source TEXT);
        INSERT INTO articles VALUES ('ZZQT Source'), ('Reuters'), ('Reuters');
        CREATE TABLE article_ingest_refusals (reason TEXT, source TEXT);
        INSERT INTO article_ingest_refusals VALUES ('missing_url', 'ZZQT Source');
        ALTER TABLE signals ADD COLUMN signal_identity_hash TEXT;
        UPDATE signals SET signal_identity_hash = 'ZZQT-hash';
        ALTER TABLE outcome_measurements ADD COLUMN status TEXT;
        ALTER TABLE outcome_measurements ADD COLUMN method_version TEXT;
        UPDATE outcome_measurements SET status = 'pending', method_version = 'v1';
    """)
    error_text = (f"HTTP 401 for https://feeds.example.invalid/ZZQT?token={_token_like()} "
                  "contact ops@example.invalid")
    conn.execute("INSERT INTO news_fetch_outcomes VALUES ('run-1', 'rss', 'ZZQT Feed', 'error', '2026-11-20', ?)",
                 (error_text,))
    conn.execute("INSERT INTO news_fetch_outcomes VALUES ('run-2', 'rss', 'Reuters', 'ok', '2026-11-20', NULL)")
    conn.commit()
    conn.close()


def _summary_module():
    spec = importlib.util.spec_from_file_location("m09_rhs", os.path.join(ROOT, "scripts", "run_health_summary.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m09_public_reports_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.db = os.path.join(self.folder, "copy-zzqt.db")

    def run_main(self, module, argv, env=None):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            try:
                code = module.main(argv, env={} if env is None else env)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, buffer.getvalue()

    def files(self, out):
        names = sorted(os.listdir(out))
        self.assertEqual([os.path.splitext(n)[1] for n in names], [".json", ".md"])
        texts = []
        for name in names:
            with open(os.path.join(out, name), encoding="utf-8") as handle:
                texts.append(handle.read())
        return json.loads(texts[0]), texts[0], texts[1]

    def assert_public(self, *texts):
        for text in texts:
            lowered = text.lower()
            self.assertNotIn(PLANT, lowered)
            self.assertNotIn("gone-", lowered)
            self.assertNotIn(self.folder.lower(), lowered)
            self.assertNotIn(self.folder.replace("\\", "\\\\").lower(), lowered)
            self.assertNotIn("example.invalid", lowered)
            self.assertNotIn("p_zzzz", lowered)
            for key in ("sample", "examples", "last_error", "database", "drifted_features", "train_window",
                        "directional_accuracy", "mae", "brier_score", "expected_calibration_error"):
                self.assertNotIn(f'"{key}"', text)


# ---------------------------------------------------------------- data health
class TestDataHealthPublicView(Case):
    def setUp(self):
        super().setUp()
        plant_health_db(self.db)
        self.out = os.path.join(self.folder, "public", "data-health")

    def full_report(self):
        conn = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        try:
            return dhr.build_report(conn, os.path.basename(self.db), datetime(2026, 12, 8, tzinfo=timezone.utc))
        finally:
            conn.close()

    def test_the_default_files_and_log_are_counts_only(self):
        code, printed = self.run_main(dhr, ["--db", self.db, "--out", self.out])
        self.assertEqual(code, 0, printed)
        view, json_text, markdown = self.files(self.out)
        self.assert_public(json_text, markdown, printed)
        self.assertEqual(view["public_version"], dhr.PUBLIC_VERSION)
        self.assertEqual(pr.public_report_problems(view, markdown), [])
        full = self.full_report()                                    # the planted values are really there
        self.assertIn(PLANT, json.dumps(full, default=str).lower())

    def test_the_counts_are_kept(self):
        self.run_main(dhr, ["--db", self.db, "--out", self.out])
        view = self.files(self.out)[0]
        full = self.full_report()
        s, f = view["sections"], full["sections"]
        for name, item in s["orphans"].items():
            self.assertEqual((item["dangling_rows"], item["dangling_ids"]), (1, 1), name)
        self.assertEqual(s["price_coverage"]["instruments_with_gaps"], f["price_coverage"]["instruments_with_gaps"])
        self.assertEqual(s["price_coverage"]["gap_count"], 1)
        self.assertEqual((s["open_vintages"]["open"], s["open_vintages"]["inconsistent_checks"]), (1, 1))
        prices = s["failed_fetches"]["prices"]
        self.assertEqual((prices["groups"], prices["attempts"]), (f["failed_fetches"]["prices"]["groups"], 3))
        self.assertEqual(prices["attempts_by_outcome"], {"forbidden": 2, pr.OTHER: 1})
        news = s["failed_fetches"]["news"]
        self.assertEqual((news["runs"], news["failing_sources"], news["failed_runs"]), (2, 1, 1))
        self.assertEqual(s["review_cases"]["by_reason"], {"marginal": {"open": 1, "resolved": 0},
                                                          pr.OTHER: {"open": 1, "resolved": 0}})
        self.assertEqual((s["mock_execution"]["mock_brokers"], s["mock_execution"]["execution_orders"]), (1, 1))
        index = {x["name"]: x for x in s["unique_index_readiness"]["indexes"]}
        self.assertEqual(index["uq_signals_identity_hash"]["state"], "duplicates")
        self.assertNotIn("examples", index["uq_signals_identity_hash"])
        articles = s["articles"]
        self.assertEqual(articles["legacy_articles"], {"total": 3, "sources": 2})
        self.assertEqual(articles["refusals"], {"total": 1, "by_reason": {"missing_url": 1}})
        self.assertEqual(view["errors"], full["errors"])

    def test_the_run_health_summary_reads_the_same_counts_from_the_public_file(self):
        full_dir, public_dir = os.path.join(self.folder, "a"), os.path.join(self.folder, "b")
        self.assertEqual(self.run_main(dhr, ["--db", self.db, "--out", os.path.join(full_dir, "data-health"),
                                             "--owner-detail"])[0], 0)
        self.assertEqual(self.run_main(dhr, ["--db", self.db, "--out", os.path.join(public_dir, "data-health")])[0], 0)
        module = _summary_module()
        full_rows, note_a = module.data_health_counts(full_dir)
        public_rows, note_b = module.data_health_counts(public_dir)
        self.assertEqual((note_a, note_b), ("read", "read"))
        self.assertEqual(public_rows, full_rows)
        self.assertTrue(any(label == "Orphan rows, all relations checked" and value != "n/a"
                            for label, value in public_rows))

    def test_owner_detail_is_refused_on_a_runner_before_the_database_is_opened(self):
        missing = os.path.join(self.folder, "never-opened.db")
        code, printed = self.run_main(dhr, ["--db", missing, "--out", self.out, "--owner-detail"], env=RUNNER)
        self.assertEqual(code, 2)
        self.assertIn("--owner-detail", printed)
        self.assertFalse(os.path.exists(self.out))
        self.assertFalse(os.path.exists(missing))
        code, printed = self.run_main(dhr, ["--db", self.db, "--out", self.out], env=RUNNER)
        self.assertEqual(code, 0, printed)                            # the default view still runs on a runner
        self.assert_public(*self.files(self.out)[1:], printed)

    def test_owner_detail_off_a_runner_is_the_full_report(self):
        code, _ = self.run_main(dhr, ["--db", self.db, "--out", self.out, "--owner-detail"])
        self.assertEqual(code, 0)
        view, json_text, markdown = self.files(self.out)
        self.assertIn("sample", next(iter(view["sections"]["orphans"].values())))
        self.assertIn(PLANT, json_text.lower())

    def test_a_view_that_fails_the_check_is_not_written(self):
        bad = {"report_version": "x", "sections": {"orphans": {"r": {"sample": ["ZZQT-1"]}}}, "errors": []}
        with mock.patch.object(dhr, "public_report", return_value=bad), \
                mock.patch.object(dhr, "to_markdown", return_value="# x\n"):
            code, printed = self.run_main(dhr, ["--db", self.db, "--out", self.out])
        self.assertEqual(code, 1)
        self.assertIn("NOT written", printed)
        self.assertNotIn(PLANT, printed.lower())
        self.assertFalse(os.path.exists(self.out))

    def test_unknown_absent_and_error_sections_carry_no_text(self):
        report = self.full_report()
        report["sections"]["a_future_section"] = {"status": "ok", "rows": [{"instrument_id": "ZZQT"}]}
        report["sections"]["ingestion_time"] = {"status": "error", "detail": "ZZQT no such column"}
        view = dhr.public_report(report)
        self.assertEqual(view["sections"]["a_future_section"], {"status": "withheld"})
        self.assertEqual(view["sections"]["ingestion_time"], {"status": "error"})
        self.assertNotIn(PLANT, json.dumps(view).lower())


# ---------------------------------------------------------------- model monitoring
class TestModelMonitoringPublicView(Case):
    FEATURE = "f.zzqt_feature"

    def setUp(self):
        super().setUp()
        from src.data_access.model_schema import initialize_model_schema
        from src.data_access.research_schema import initialize_research_schema
        conn = sqlite3.connect(self.db)
        initialize_research_schema(conn)
        initialize_model_schema(conn)
        start = datetime(2026, 1, 1, 15, 0, tzinfo=timezone.utc)
        conn.execute("""INSERT INTO trained_models (trained_model_id, model_id, model_qualified_id, name, task,
            family, model_version, label_name, label_version, hyperparameters_json, parameters_json,
            feature_names_json, train_start, train_end, train_sample_size, status, training_notes_json, trained_at)
            VALUES ('tm-zzqt-1','ridge','ridge:v1','Ridge','abnormal_return','ridge_regression','v1',
                    'd5.abnormal_return','v1','{}','{}',?,?,?,40,'evaluated','[]',?)""",
                     (json.dumps([self.FEATURE]), start.isoformat(), (start + timedelta(days=39)).isoformat(),
                      (start + timedelta(days=40)).isoformat()))
        for day in range(80):
            cutoff = (start + timedelta(days=day)).isoformat()
            obs = f"o{day:03d}"
            conn.execute("""INSERT INTO research_observations (observation_id, event_id, instrument_id,
                benchmark_id, event_type, event_time, information_time, information_cutoff, quality_level,
                event_cluster_id, observation_created_at, dataset_version)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", (obs, "e" + obs, "i", "b", "earnings", cutoff, cutoff,
                                                       cutoff, "high", "c", cutoff, "v1"))
            conn.execute("INSERT INTO research_features (observation_id, qualified_name, namespace, value_json, "
                         "as_of, source, calculation, feature_version, is_contemporaneous) VALUES (?,?,?,?,?,?,?,?,?)",
                         (obs, self.FEATURE, "f", json.dumps(1.0 if day < 40 else 5.0), cutoff, "t", "t", "v1", 0))
            if day >= 40:
                conn.execute("INSERT INTO predictions (prediction_id, trained_model_id, model_qualified_id, "
                             "observation_id, predicted_value, information_cutoff, predicted_at) "
                             "VALUES (?,?,?,?,?,?,?)", ("p" + obs, "tm-zzqt-1", "ridge:v1", obs,
                                                        0.01 if day % 2 else -0.01, cutoff, cutoff))
                conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at) "
                             "VALUES (?,?,?,?)", (obs, "d5.abnormal_return", json.dumps(0.02), cutoff))
        conn.commit()
        conn.close()
        self.out = os.path.join(self.folder, "model-monitoring")

    def test_the_default_files_and_log_are_counts_only(self):
        code, printed = self.run_main(mmr, ["--db", self.db, "--out", self.out])
        self.assertEqual(code, 0, printed)
        view, json_text, markdown = self.files(self.out)
        self.assert_public(json_text, markdown, printed)
        self.assertEqual(pr.public_report_problems(view, markdown), [])
        self.assertEqual(view["public_version"], mmr.PUBLIC_VERSION)
        (model,) = view["models"]
        self.assertEqual(model, {"qualified_id": "ridge:v1", "status": "evaluated", "training_observations": 40,
                                 "scored_after_training": 40, "resolved_after_training": 40,
                                 "features_monitored": 1, "drifted_feature_count": 1, "performance": "monitored"})

    def test_owner_detail_is_refused_on_a_runner_and_full_off_it(self):
        missing = os.path.join(self.folder, "never-opened.db")
        code, _ = self.run_main(mmr, ["--db", missing, "--out", self.out, "--owner-detail"], env=RUNNER)
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.out) or os.path.exists(missing))
        code, printed = self.run_main(mmr, ["--db", self.db, "--out", self.out, "--owner-detail"])
        self.assertEqual(code, 0)
        view = self.files(self.out)[0]
        self.assertEqual(view["models"][0]["drifted_features"], [self.FEATURE])
        self.assertIn("directional_accuracy", view["models"][0]["after_training"])

    def test_identities_and_scopes(self):
        marker = sorted(pc.PROTECTED_EXPERIMENT_MARKERS)[0]
        self.assertEqual(mmr._public_model({"qualified_id": f"exp-{marker}-x"})["qualified_id"], "(withheld)")
        self.assertEqual(mmr._public_model({"qualified_id": "a/b"})["qualified_id"], "(withheld)")
        self.assertEqual(mmr._performance_scope({"label": f"d1.x ({mmr.PIT_LABEL_VERSION})"}),
                         "drift_only_point_in_time")
        self.assertEqual(mmr._performance_scope({"label": "d1.x (v1)", "resolved_after_training": 3}),
                         "insufficient_sample")


# ---------------------------------------------------------------- the rule itself
class TestPublicReportRule(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(pr.code("forbidden"), "forbidden")
        for value in ("ZZQT Free Text: https://x", "Capital", "a/b", None, 3, "x" * 41,
                      sorted(pc.EXCLUDED_LABEL_PREFIXES)[0] + "abnormal_return"):
            self.assertEqual(pr.code(value), pr.OTHER, value)

    def test_problems_name_the_place_never_the_value(self):
        predictor = sorted(pc.PROTECTED_PREDICTORS)[0]
        windows_path = "C:" + "\\" + "Users" + "\\" + "zzqt"        # built at run time: no path literal in the file
        cases = [{"sample": [1]}, {"note": "/home/runner/zzqt"}, {"note": windows_path},
                 {"note": "zzqt@example.invalid"}, {"note": predictor}, {"n": object()},
                 {"Bad Key!": 1}, {"note": "x" * 121}]
        for view in cases:
            with self.subTest(view=list(view)):
                problems = pr.public_report_problems(view)
                self.assertTrue(problems)
                self.assertNotIn(PLANT, " ".join(problems).lower())
                with self.assertRaises(pr.NotPublicSafe):
                    pr.check_public_report(view)
        self.assertTrue(pr.public_report_problems({"a": 1}, markdown="see /home/runner/x"))
        self.assertTrue(pr.public_report_problems({"a": 1}, markdown=f"| {predictor} |"))
        self.assertEqual(pr.public_report_problems({"a": 1, "b": [1.5, True, None, "ok text (v1)"]},
                                                   markdown="| a | n/a |"), [])

    def test_owner_detail_refusal(self):
        self.assertIsNotNone(pr.refuse_owner_detail_on_runner({"GITHUB_ACTIONS": "true"}))
        self.assertIsNone(pr.refuse_owner_detail_on_runner({}))
        self.assertIsNone(pr.refuse_owner_detail_on_runner({"GITHUB_ACTIONS": "false"}))


# ---------------------------------------------------------------- workflows (static)
def _workflow_texts():
    for name in sorted(os.listdir(WORKFLOWS)):
        if name.endswith((".yml", ".yaml")):
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
                yield name, handle.read()


_INVOCATION = re.compile(r"\bpython3?\s+((?:scripts/|src/)?[A-Za-z0-9_]+\.py)\b")


class TestWorkflows(unittest.TestCase):
    def test_no_workflow_asks_for_owner_detail(self):
        for name, text in _workflow_texts():
            self.assertNotIn("--owner-detail", text, name)

    def test_the_report_invocations_are_unchanged(self):
        pipeline = dict(_workflow_texts())["pipeline.yml"]
        self.assertIn('python scripts/data_health_report.py --db "$ML_DB" --out "$RUNNER_TEMP/data-health"', pipeline)
        self.assertIn('python scripts/model_monitoring_report.py --db "$ML_DB" --out '
                      '"$RUNNER_TEMP/model-monitoring"', pipeline)

    def test_every_script_a_workflow_runs_prints_through_the_filter(self):
        scripts = sorted({m.group(1) for _name, text in _workflow_texts() for m in _INVOCATION.finditer(text)})
        self.assertGreaterEqual(len(scripts), 37)                     # the inventory of 2026-12-08
        unwrapped = []
        for script in scripts:
            with open(os.path.join(ROOT, *script.split("/")), encoding="utf-8") as handle:
                source = handle.read()
            guard = source.find('if __name__ == "__main__":')
            block = source[guard:] if guard >= 0 else ""
            if "with public_stage_output():" in block:
                continue
            if "_PUBLIC_OUTPUT.__enter__()" in block and "atexit.register(_PUBLIC_OUTPUT.__exit__" in block:
                continue                                              # a module-level script (the live-safety audit)
            unwrapped.append(script)
        self.assertEqual(unwrapped, [])

    def test_the_module_level_form_filters_and_keeps_the_exit_code(self):
        folder = tempfile.mkdtemp(prefix="m09_filter_form_")
        self.addCleanup(shutil.rmtree, folder, True)
        script = os.path.join(folder, "module_level.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write("import sys\n"
                         'if __name__ == "__main__":\n'
                         "    import atexit\n"
                         "    from src.safety.stage_output import public_stage_output\n"
                         "    _PUBLIC_OUTPUT = public_stage_output()\n"
                         "    _PUBLIC_OUTPUT.__enter__()\n"
                         "    atexit.register(_PUBLIC_OUTPUT.__exit__, None, None, None)\n"
                         "print('ordinary line')\n"
                         "print('| ' + sys.argv[1] + ' | 0.1 |')\n"
                         "sys.exit(3)\n")
        env = dict(os.environ, PYTHONPATH=ROOT)
        result = subprocess.run([sys.executable, script, sorted(pc.PROTECTED_PREDICTORS)[0]], cwd=folder,
                                env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["ordinary line", so.WITHHELD_LINE])


if __name__ == "__main__":
    unittest.main()
