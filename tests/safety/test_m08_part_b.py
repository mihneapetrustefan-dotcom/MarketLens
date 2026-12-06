"""
tests/safety/test_m08_part_b.py
-------------------------------
M08 Part B (owner addendum of 2026-12-06):

  * P12 -- the two M04 report steps no longer append their Markdown to the
    public run summary; the steps, the report files and the artifact upload stay;
  * P20 -- stage 4's skip counts no longer read as a subset ("4 ... of which
    32"), and the SPY benchmark no longer requests minute bars around the "now"
    anchor of display-only instruments (the TD-25 403 on the free plan);
  * P21 -- printed stage output never carries a protected identifier: a planted
    protected feature is withheld from captured stdout, other lines are
    unchanged, guard notices pass, and the stage's stored output is
    byte-identical with and without the filter (synthetic fixture).

Synthetic data only; no network, no real database.
"""
import contextlib
import hashlib
import importlib
import io
import logging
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
for path in (ROOT, os.path.join(ROOT, "src")):
    if path not in sys.path:
        sys.path.insert(0, path)

from src.safety import protected_content as pc  # noqa: E402
from src.safety import stage_output as so  # noqa: E402

PIPELINE = os.path.join(ROOT, ".github", "workflows", "pipeline.yml")
STAGE_SCRIPTS = ("backfill_article_entities", "populate_events", "fuse_events", "cache_price_candles",
                 "build_event_studies", "build_research_observations", "compute_features", "train_models",
                 "predict", "generate_signals", "measure_outcomes", "attribute_errors", "build_memory",
                 "run_experiment", "run_research", "build_dashboard", "build_pit_labels",
                 "data_health_report", "model_monitoring_report")


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


# ---------------------------------------------------------------- P12
class TestP12ReportMarkdownLeavesThePublicSummary(unittest.TestCase):
    def setUp(self):
        self.text = _read(".github", "workflows", "pipeline.yml")

    def test_the_two_cat_lines_are_gone(self):
        self.assertNotRegex(self.text, r'cat [^\n]*data_health_[^\n]*GITHUB_STEP_SUMMARY')
        self.assertNotRegex(self.text, r'cat [^\n]*model_monitoring_[^\n]*GITHUB_STEP_SUMMARY')

    def test_the_steps_reports_and_upload_stay(self):
        for needle in ("- name: Data-health report (read-only, report-only)",
                       'python scripts/data_health_report.py --db "$ML_DB" --out "$RUNNER_TEMP/data-health"',
                       "- name: Model monitoring report (read-only, report-only)",
                       'python scripts/model_monitoring_report.py --db "$ML_DB" --out "$RUNNER_TEMP/model-monitoring"',
                       "- name: Upload the read-only reports"):
            self.assertIn(needle, self.text)

    def test_only_the_run_health_summary_and_the_status_table_write_the_summary(self):
        writers = [line.strip() for line in self.text.splitlines() if "GITHUB_STEP_SUMMARY" in line
                   and not line.strip().startswith("#")]
        self.assertEqual(len(writers), 2, writers)


# ---------------------------------------------------------------- P20
class _FakeConnector:
    def __init__(self):
        self.minute_calls, self.daily_calls = [], []

    def fetch_minute_result(self, symbol, start, end):
        from src.impact.polygon_connector import FetchResult
        self.minute_calls.append((symbol, start, end))
        return FetchResult(True, [], "ok")

    def fetch_daily_result(self, symbol, start, end):
        from src.impact.polygon_connector import FetchResult
        self.daily_calls.append((symbol, start, end))
        return FetchResult(True, [], "ok")


class TestP20Benchmark(unittest.TestCase):
    def setUp(self):
        import scripts.cache_price_candles as stage4
        from src.data_access.price_cache_schema import initialize_price_cache_schema
        self.stage4 = stage4
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        initialize_price_cache_schema(self.conn)

    def test_minute_bars_only_around_event_anchors(self):
        now = datetime.now(timezone.utc)
        event = now - timedelta(days=30)
        fake = _FakeConnector()
        self.stage4.cache_benchmark(self.conn, fake, [event, now], False, minute_anchors=[event])
        days = {start.date() for _, start, _ in fake.minute_calls}
        self.assertEqual(len(fake.minute_calls), 1)
        self.assertNotIn(now.date(), {(s + self.stage4.MINUTE_MARGIN).date() for _, s, _ in fake.minute_calls})
        self.assertTrue(all(abs((d - event.date()).days) <= 1 for d in days))

    def test_without_minute_anchors_the_old_behaviour_is_kept(self):
        now = datetime.now(timezone.utc)
        event = now - timedelta(days=30)
        fake = _FakeConnector()
        self.stage4.cache_benchmark(self.conn, fake, [event, now], False)
        self.assertEqual(len(fake.minute_calls), 2)

    def test_main_passes_only_event_anchors(self):
        source = _read("scripts", "cache_price_candles.py")
        self.assertRegex(source, r"event_anchors = \[a for entry in by_instrument\.values\(\) "
                                 r"if not entry\.get\(\"display_only\"\)")
        self.assertIn("minute_anchors=event_anchors", source)


class TestP20SkipMessage(unittest.TestCase):
    def test_the_uncovered_count_is_not_a_subset_line(self):
        source = _read("scripts", "cache_price_candles.py")
        self.assertNotIn("dintre care sarite (neacoperite de Polygon)", source)
        self.assertIn("Instrumente FARA evenimente NEADAUGATE (neacoperite de Polygon): {skipped_uncovered:,}",
                      source)

    def test_dry_run_prints_both_counts_as_separate_groups(self):
        tmp = tempfile.mkdtemp(prefix="m08_p20_")
        self.addCleanup(shutil.rmtree, tmp, True)
        db = os.path.join(tmp, "copy.db")
        conn = sqlite3.connect(db)
        conn.executescript("""
            CREATE TABLE canonical_events (canonical_event_id TEXT, event_time TEXT, first_reported_at TEXT);
            CREATE TABLE canonical_event_participants (canonical_event_id TEXT, entity_id TEXT, role TEXT);
            CREATE TABLE companies (company_id TEXT);
            CREATE TABLE securities (security_id TEXT, company_id TEXT);
            CREATE TABLE instruments (instrument_id TEXT, security_id TEXT, ticker TEXT, asset_class TEXT,
                                      exchange TEXT);
            INSERT INTO instruments VALUES ('i-us', 's1', 'AAPL', 'equity', 'NASDAQ');
            INSERT INTO instruments VALUES ('i-bvb', 's2', 'TLV.RO', 'equity', 'BVB');
            INSERT INTO instruments VALUES ('i-bvb2', 's3', 'SNP.RO', 'equity', 'BVB');
        """)
        conn.commit()
        conn.close()
        stage4 = importlib.import_module("scripts.cache_price_candles")
        out = io.StringIO()
        argv = ["cache_price_candles.py", "--db", db, "--include-unstudied", "--dry-run"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out):
            code = stage4.main()
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        added = int(re.search(r"adaugate \(--include-unstudied\): (\d+)", text).group(1))
        skipped = int(re.search(r"NEADAUGATE \(neacoperite de Polygon\): (\d+)", text).group(1))
        total = int(re.search(r"de interogat, total: (\d+)", text).group(1))
        self.assertEqual(added + skipped, 3)
        self.assertEqual(total, added)            # no event instruments: every queried one was added
        self.assertNotIn("dintre care", text)


# ---------------------------------------------------------------- P21
PREDICTOR = pc.PROTECTED_PREDICTORS[0]
LABEL = f"{pc.EXCLUDED_LABEL_PREFIXES[0]}abnormal_return"
WINDOW = pc.EXCLUDED_WINDOWS[0]


class TestP21Filter(unittest.TestCase):
    def test_protected_lines_are_detected_from_the_codes_definitions(self):
        for line in (f"  {PREDICTOR:34s}    934 /    969  ( 96.4%)",
                     f"label {LABEL} written",
                     "experiment exp-2026-d20-holdout queued",
                     f"  {WINDOW}       0.0181   0.0042"):
            self.assertTrue(so.protected_line(line), line)

    def test_ordinary_lines_pass_unchanged(self):
        lines = ["  liquidity.volume_zscore_20d         934 /    969  ( 96.4%)",
                 "  market.drawdown_60d                 934 /    969  ( 96.4%)",
                 "  market.return_20d                   934 /    969  ( 96.4%)",
                 "| `ridge_abnormal_return:v1-fp2` | d5.abnormal_return (v1) | 5 | 0 |",
                 "Semnale create        : 3", "fereastra 1: antrenare 10 / testare 5  test de la 2026-07-31",
                 "INCREMENTAL (event-study-inputs-v1): 0 studii neschimbate, sarite", ""]
        text = "\n".join(lines) + "\n"
        self.assertEqual(so.filter_text(text), (text, 0))

    def test_the_stage_8_guard_notice_passes(self):
        notice = f"Politica de antrenare  : feature-policy-v2 (predictori protejati exclusi: {PREDICTOR})"
        self.assertFalse(so.protected_line(notice))

    def test_line_endings_are_kept_and_counts_reported(self):
        text = f"a\r\n  {PREDICTOR} 1 / 2\r\nb\n"
        filtered, n = so.filter_text(text)
        self.assertEqual(n, 1)
        self.assertEqual(filtered, f"a\r\n{so.WITHHELD_LINE}\r\nb\n")

    def test_partial_writes_and_flush(self):
        raw = io.StringIO()
        stream = so.FilteredStream(raw)
        for piece in ("ok line\n  ", PREDICTOR, " 5 / 9\nlast"):
            stream.write(piece)
        stream.flush()
        self.assertEqual(raw.getvalue(), f"ok line\n{so.WITHHELD_LINE}\nlast")
        self.assertNotIn(PREDICTOR, raw.getvalue())
        self.assertEqual(stream.withheld, 1)

    def test_streams_and_logging_handlers_are_restored(self):
        handler = logging.StreamHandler(sys.stderr)
        log = logging.getLogger("m08.p21.test")
        log.addHandler(handler)
        self.addCleanup(log.removeHandler, handler)
        before_out, before_err = sys.stdout, sys.stderr
        captured = io.StringIO()
        with contextlib.redirect_stderr(captured):
            handler.stream = sys.stderr
            with so.public_stage_output():
                log.error("feature %s missing", PREDICTOR)
                log.error("ordinary message")
            self.assertIs(handler.stream, captured)
        self.assertIs(sys.stdout, before_out)
        self.assertIs(sys.stderr, before_err)
        self.assertNotIn(PREDICTOR, captured.getvalue())
        self.assertIn("ordinary message", captured.getvalue())

    # B9 review F4, F5: failures go through the filter and keep their exit codes.
    def run_wrapped(self, body):
        code = ("from src.safety.stage_output import public_stage_output\n"
                "def main():\n" + "".join(f"    {line}\n" for line in body.splitlines()) +
                "with public_stage_output():\n"
                "    raise SystemExit(main())\n")
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True,
                              text=True, encoding="utf-8", timeout=120)

    def test_an_uncaught_exception_is_printed_through_the_filter(self):
        result = self.run_wrapped(f"print('ordinary line')\nraise KeyError({PREDICTOR!r})")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ordinary line", result.stdout)
        self.assertIn("Traceback", result.stderr)
        self.assertIn(so.WITHHELD_LINE, result.stderr)
        self.assertNotIn(PREDICTOR, result.stdout + result.stderr)

    def test_a_message_exit_is_printed_through_the_filter_and_exits_1(self):
        result = self.run_wrapped(f"raise SystemExit('feature {PREDICTOR} missing')")
        self.assertEqual(result.returncode, 1)
        self.assertIn(so.WITHHELD_LINE, result.stderr)
        self.assertNotIn(PREDICTOR, result.stderr)
        self.assertEqual(self.run_wrapped("raise SystemExit('ordinary failure')").stderr.strip(),
                         "ordinary failure")

    def test_exit_codes_are_unchanged(self):
        self.assertEqual(self.run_wrapped("return 0").returncode, 0)
        self.assertEqual(self.run_wrapped("return 3").returncode, 3)
        self.assertEqual(self.run_wrapped("return None").returncode, 0)

    def test_in_process_the_hook_is_restored_unless_an_exception_escapes(self):
        before = sys.excepthook
        self.addCleanup(setattr, sys, "excepthook", before)
        with self.assertRaises(SystemExit):
            with so.public_stage_output():
                raise SystemExit(0)
        self.assertIs(sys.excepthook, before)
        with self.assertRaises(KeyError):
            with so.public_stage_output():
                raise KeyError("x")
        self.assertIs(sys.excepthook, so._filtered_excepthook)      # the interpreter prints it after the block

    def test_a_deferred_write_error_is_raised_not_swallowed(self):
        class Refuses(io.StringIO):
            def write(self, s):
                if "boom" in s:
                    raise UnicodeEncodeError("cp1252", s, 0, 1, "planted")
                return super().write(s)
        before = sys.excepthook
        self.addCleanup(setattr, sys, "excepthook", before)
        with contextlib.redirect_stdout(Refuses()):
            with self.assertRaises(UnicodeEncodeError):
                with so.public_stage_output():
                    sys.stdout.write("boom")          # no newline: the filter holds it until the flush
                    raise SystemExit(0)
        self.assertIs(sys.excepthook, before)

    def test_every_pipeline_stage_script_runs_under_the_filter(self):
        for name in STAGE_SCRIPTS:
            source = _read("scripts", f"{name}.py")
            main_block = source[source.index('if __name__ == "__main__":'):]
            self.assertIn("with public_stage_output():", main_block, name)

    def test_the_filter_is_not_a_guard_weakening(self):
        # The filter changes printed output only: it imports no writer, opens no database.
        source = _read("src", "safety", "stage_output.py")
        for forbidden in ("sqlite3", "open(", "apply=True", "subprocess"):
            self.assertNotIn(forbidden, source)


def _stage7_fixture(path):
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE canonical_events (canonical_event_id TEXT PRIMARY KEY, quality_confidence REAL,
                                       independent_source_count INTEGER, first_reported_at TEXT,
                                       event_type TEXT);
        CREATE TABLE canonical_event_participants (canonical_event_id TEXT, entity_id TEXT, role TEXT);
        CREATE TABLE companies (company_id TEXT);
        CREATE TABLE securities (security_id TEXT, company_id TEXT);
        CREATE TABLE instruments (instrument_id TEXT, security_id TEXT, ticker TEXT, asset_class TEXT);
        CREATE TABLE articles (article_id TEXT, published_at TEXT, source TEXT, sentiment TEXT);
        CREATE TABLE article_entities (article_id TEXT, entity_id TEXT);
        INSERT INTO companies VALUES ('co-1');
        INSERT INTO securities VALUES ('se-1', 'co-1');
        INSERT INTO instruments VALUES ('inst-1', 'se-1', 'SYN', 'equity');
        INSERT INTO canonical_event_participants VALUES ('ev-1', 'co-1', 'primary');
    """)
    conn.commit()
    conn.close()
    from src.data_access.price_cache_schema import initialize_price_cache_schema
    from src.data_access.research_schema import initialize_research_schema
    conn = sqlite3.connect(path)
    initialize_research_schema(conn)
    initialize_price_cache_schema(conn)
    conn.execute("INSERT INTO canonical_events VALUES ('ev-1', 0.9, 2, '2026-11-01T12:00:00+00:00', 'earnings')")
    conn.execute("INSERT INTO research_observations (observation_id, event_id, instrument_id, event_type, "
                 "observation_created_at, information_cutoff, quality_level, dataset_version) VALUES "
                 "('obs-1', 'ev-1', 'inst-1', 'earnings', '2026-11-02T12:00:00+00:00', "
                 "'2026-11-02T12:00:00+00:00', 'good', 'synthetic-v1')")
    conn.commit()
    conn.close()


class TestP21Stage7(unittest.TestCase):
    """compute_features on a synthetic copy: the planted (registered) protected predictor's coverage row."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="m08_p21_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.archive = os.path.join(self.tmp, "archives")
        os.makedirs(self.archive)

    def run_stage(self, db, filtered):
        stage7 = importlib.import_module("scripts.compute_features")
        argv = ["compute_features.py", "--apply", "--db", db, "--archive-dir", self.archive]
        out = io.StringIO()
        with mock.patch.object(sys, "argv", argv), mock.patch.object(stage7, "new_run_id",
                                                                       lambda writer: "run-fixed"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            if filtered:
                with so.public_stage_output():
                    code = stage7.main()
            else:
                code = stage7.main()
        return code, out.getvalue()

    def test_planted_protected_feature_never_reaches_stdout_and_stored_output_is_identical(self):
        plain_db, filtered_db = os.path.join(self.tmp, "a.db"), os.path.join(self.tmp, "b.db")
        _stage7_fixture(plain_db)
        shutil.copyfile(plain_db, filtered_db)
        code_a, text_a = self.run_stage(plain_db, filtered=False)
        code_b, text_b = self.run_stage(filtered_db, filtered=True)
        self.assertEqual((code_a, code_b), (0, 0), text_a + text_b)
        self.assertIn(PREDICTOR, text_a)                                   # the planted row exists unfiltered
        self.assertNotIn(PREDICTOR, text_b)
        self.assertIn(so.WITHHELD_LINE, text_b)
        self.assertIn("Observatii de procesat: 1", text_b)
        with sqlite3.connect(filtered_db) as check:
            self.assertGreater(check.execute("SELECT COUNT(*) FROM research_features").fetchone()[0], 0)
        unchanged = [l for l in text_a.splitlines() if PREDICTOR not in l]
        self.assertEqual([l for l in text_b.splitlines() if l != so.WITHHELD_LINE], unchanged)
        digest = [hashlib.sha256(open(p, "rb").read()).hexdigest() for p in (plain_db, filtered_db)]
        self.assertEqual(digest[0], digest[1])


# ---------------------------------------------------------------- P7: the §52 guards
class TestP7OwnerViewOnTheGuardLists(unittest.TestCase):
    """
    P7: `scripts/build_owner_dashboard.py` is on the read-only lists of the three
    §52 leakage guards, under a structural criterion. A script with that name that
    breaks the criterion (planted in a temporary folder) is still an offender to
    every guard, and so is a mutation of the real script that bypasses
    `DenylistReader`.
    """

    @classmethod
    def setUpClass(cls):
        from tests.attribution.test_engine_and_leakage import attribution_table_offenders
        from tests.memory.test_patterns_and_leakage import memory_table_offenders
        from tests.outcomes.test_leakage import outcome_table_offenders
        cls.guards = (outcome_table_offenders, attribution_table_offenders, memory_table_offenders)
        cls.real = _read("scripts", "build_owner_dashboard.py")

    def offenders_for(self, body, name="build_owner_dashboard.py"):
        folder = tempfile.mkdtemp(prefix="m08_p7_")
        self.addCleanup(shutil.rmtree, folder, True)
        with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
            handle.write(body)
        return [guard(folder) for guard in self.guards]

    def test_the_real_script_names_every_guarded_table_and_meets_the_criterion(self):
        from tests._owner_view_criterion import reasons_against
        for table in ("outcome_measurements", "error_attributions", "trading_experiences", "memory_patterns"):
            self.assertIn(table, self.real)
        self.assertEqual(reasons_against(self.real), [])
        self.assertEqual(self.offenders_for(self.real), [[], [], []])

    def test_the_real_guards_pass_on_the_repository(self):
        for guard in self.guards:
            self.assertEqual(guard(os.path.join(ROOT, "scripts")), [])

    def test_the_same_source_under_another_name_is_an_offender(self):
        self.assertEqual(self.offenders_for(self.real, name="some_stage.py"), [["some_stage.py"]] * 3)

    def test_planted_violations_fail_every_guard(self):
        planted = {
            "bypasses the reader (mutation)": self.real.replace("reader = DenylistReader(db)",
                                                                "reader = sqlite3.connect(db)"),
            "removes the authorizer": self.real + "\n# reader.conn.set_authorizer(None)\n",
            "apply mode": self.real + "\nopen_db(path, apply=True)\n",
            "a SQL write": self.real + '\nSQL = "INSERT INTO outcome_measurements VALUES (1)"\n',
            "a stage write path": "from scripts.measure_outcomes import main\n" + self.real,
            "a writer package": "from src.memory.store import save\n" + self.real,
            "no reader at all": "import sqlite3\nT = ('outcome_measurements', 'error_attributions', "
                                "'trading_experiences')\n",
            # B9 review F3: the bypasses of the text-only criterion
            "a writer package, imported as a name": self.real + "\nfrom src import outcomes\n",
            "a stage loaded by path": self.real + '\nimportlib.util.spec_from_file_location("x", '
                                                  '"scripts/measure_outcomes.py")\n',
            "a module that opens its own connection": "import news_database\n" + self.real,
            "a repository module off the allowlist": "from src.news_database import NewsDatabase\n" + self.real,
            "apply mode, spaced": self.real + "\nopen_db(path, apply = True)\n",
            "apply mode, unpacked": self.real + '\nopen_db(path, **{"apply": True})\n',
            "a SQL write on a qualified table": self.real + '\nSQL = "UPDATE main.outcome_measurements SET x = 1"\n',
            "a SQL write on a quoted table": self.real + "\nSQL = 'UPDATE \"outcome_measurements\" SET x = 1'\n",
            "an opener, spaced": self.real + "\nconn = sqlite3.connect (path)\n",
            "an opener, imported by name": "from sqlite3 import connect\n" + self.real,
            "an opener, aliased": self.real + "\nconn = __import__('sqlite3').connect(path)\n",
            "a source that does not parse": self.real + "\ndef broken(:\n",
        }
        for label, body in planted.items():
            self.assertNotEqual(body, self.real, label)
            self.assertEqual(self.offenders_for(body), [["build_owner_dashboard.py"]] * 3, label)


# ---------------------------------------------------------------- P6 / P5: docs/signals.html
class TestSignalsPagePublishesAggregatesOnly(unittest.TestCase):
    """
    `scripts/evaluate_signals.py` writes the public docs/signals.html. M08 Part B:
    the per-signal table is owner-only (P6) and evaluations at a protected
    window are not shown (rule v2, P5). Synthetic in-memory database; the page
    is written to a temporary directory.
    """

    def setUp(self):
        from src.data_access.signal_outcome_schema import initialize_signal_outcome_schema
        from src.data_access.signal_schema import initialize_signal_schema
        self.conn = sqlite3.connect(":memory:")
        initialize_signal_schema(self.conn)
        initialize_signal_outcome_schema(self.conn)
        self.conn.execute(
            "INSERT INTO signals (signal_id, signal_identity_hash, instrument_id, signal_type, direction, "
            "status, agreement_state, explanation_summary) VALUES (?,?,?,?,?,?,?,?)",
            ("sig-1", "h1", "ZZPLANTED-INSTRUMENT", "event", "long", "active", "agree", "zzplanted summary"))
        self.conn.execute("INSERT INTO signal_suppressions (signal_id, reason) VALUES ('sig-2', 'low_confidence')")
        # B9 review F6: a signal at a protected horizon (rule v2), and a suppression linked to it
        self.conn.execute(
            "INSERT INTO signals (signal_id, signal_identity_hash, instrument_id, signal_type, direction, "
            "status, agreement_state, explanation_summary, expected_return_horizon_days) VALUES (?,?,?,?,?,?,?,?,?)",
            ("sig-p", "hp", "ZZPROTECTED-INSTRUMENT", "event", "long", "zzprotectedstatus", "agree", "x",
             pc.EXCLUDED_HORIZON_DAYS[0]))
        self.conn.execute("INSERT INTO signal_suppressions (signal_id, reason) VALUES ('sig-p', 'zzprotectedreason')")
        for horizon, cohort in (("d5", "zzvisible-cohort"), (pc.EXCLUDED_WINDOWS[0], "zzhidden-cohort")):
            self.conn.execute(
                "INSERT INTO signal_evaluations (evaluation_id, cohort_kind, cohort_value, horizon, sample_size, "
                "hit_rate, baseline_hit_rate, beats_baseline, small_sample, evaluated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (f"ev-{horizon}", "overall", cohort, horizon, 40, 0.5, 0.5, 0, 0, "2026-12-06T00:00:00Z"))
        self.conn.commit()
        self.tmp = tempfile.mkdtemp(prefix="m08_signals_page_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(self.conn.close)
        self.module = importlib.import_module("scripts.evaluate_signals")

    def render(self):
        path = os.path.join(self.tmp, "signals.html")
        self.module.render_page(self.conn, path)
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_no_per_signal_row(self):
        page = self.render()
        self.assertNotIn("ZZPLANTED-INSTRUMENT", page)
        self.assertNotIn("zzplanted summary", page)
        self.assertIn("Nepublicat pe pagina publica", page)

    def test_protected_window_evaluations_are_not_shown(self):
        page = self.render()
        self.assertIn("zzvisible-cohort", page)
        self.assertNotIn("zzhidden-cohort", page)
        self.assertIn("1 evaluari protejate (ferestre sau modele protejate, regula v2) nu sunt afisate", page)

    def test_rule_v2_applies_to_the_counts(self):
        # B9 review F6: the page counts what the main page counts, never a protected signal
        page = self.render()
        self.assertNotIn("zzprotectedstatus", page)
        self.assertNotIn("zzprotectedreason", page)
        self.assertIn("active: 1", page)

    def test_aggregates_and_notice_stay(self):
        page = self.render()
        self.assertIn("low_confidence", page)
        self.assertIn("active: 1", page)
        self.assertIn("Nu este o recomandare de investitii.", page)

    def test_stored_rows_are_unchanged(self):
        before = [self.conn.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
                  for t in ("signals", "signal_suppressions", "signal_evaluations")]
        self.render()
        after = [self.conn.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
                 for t in ("signals", "signal_suppressions", "signal_evaluations")]
        self.assertEqual(before, after)

    def test_its_printed_output_runs_under_the_filter(self):
        source = _read("scripts", "evaluate_signals.py")
        self.assertIn("with public_stage_output():", source[source.index('if __name__ == "__main__":'):])


if __name__ == "__main__":
    unittest.main()
