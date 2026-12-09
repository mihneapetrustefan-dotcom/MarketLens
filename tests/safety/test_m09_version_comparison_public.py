"""
M09 Part B, owner decision O-M09-10: `public-report-v1` for the version-comparison report.

`version_comparison.yml` appends `version_comparison_*.md` to the public run
summary and uploads the folder as a run artifact. Checked here:

  * by default `--out` receives the counts-only view `version-comparison-public-v1`:
    no version value outside the short-code form, no window key, no database
    error text, no protected window or predictor name; planted values never reach
    the files or the printed log, and the counts are those of the full report;
  * a view that fails the check is not written (exit 1);
  * `--owner-detail` is refused on a GitHub runner before the database is opened
    (exit 2) and off a runner writes the full `version-comparison-v4` report;
  * the workflow invocation is unchanged (no workflow change for O-M09-10).

Synthetic databases in temporary folders only; no network, no real database.
"""

import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _path in (ROOT, os.path.join(ROOT, "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import scripts.version_comparison_report as vcr  # noqa: E402
from src.safety import public_report as pr  # noqa: E402

PLANT = "zzqt"
RUNNER = {"GITHUB_ACTIONS": "true"}
PLANTED_VERSION = "ZZQT Free Text: see /home/runner/x"
PLANTED_WINDOW = "ZZQT-2026-01-01..2026-03-31"
#: The protected predictor names, taken from the script (no literal here), each in its bare form too.
PROTECTED_NAMES = sorted({n.lower() for f in vcr.EXCLUDED_FEATURES for n in (f, f.split(".")[-1])})


def build_db(path: str) -> None:
    from src.data_access.attribution_schema import initialize_attribution_schema
    from src.data_access.model_schema import initialize_model_schema
    from src.data_access.outcome_schema import initialize_outcome_schema
    from src.data_access.signal_schema import initialize_signal_schema
    conn = sqlite3.connect(path)
    initialize_outcome_schema(conn)
    initialize_attribution_schema(conn)
    initialize_model_schema(conn)
    initialize_signal_schema(conn)
    rows = [("v1", "s1", "5d", "hit"), ("v1", "s2", "5d", "hit"), ("v2", "s1", "5d", "miss"),
            ("v2", "s2", "5d", "hit"), (PLANTED_VERSION, "s1", "5d", "hit"), ("v1", "s3", "20d", "hit")]
    for version, subject, horizon, result in rows:
        conn.execute("""INSERT INTO outcome_measurements (subject_kind, subject_id, horizon, method_version,
            horizon_value, horizon_unit, status, reference_rule, direction_result, expected_direction,
            simple_return, computed_at) VALUES ('signal',?,?,?,5.0,'d','available','r',?,'long',0.01,
            '2026-09-01T00:00:00+00:00')""", (subject, horizon, version, result))
    conn.execute("""CREATE TABLE autoresearch_window_usage (usage_id TEXT PRIMARY KEY, window_key TEXT,
        hypothesis_id TEXT, experiment_id TEXT, family_id TEXT, cycle_id TEXT, used_at TEXT)""")
    conn.execute("INSERT INTO autoresearch_window_usage VALUES ('u1',?,'','','',NULL,'x')", (PLANTED_WINDOW,))
    conn.execute("INSERT INTO autoresearch_window_usage VALUES ('u2','2026-03-01..2026-06-30','','','',NULL,'x')")
    conn.commit()
    conn.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m09_version_public_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.db = os.path.join(self.folder, "copy-zzqt.db")
        build_db(self.db)
        self.out = os.path.join(self.folder, "public", "version-comparison")

    def run_main(self, argv, env=None):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            try:
                code = vcr.main(argv, env={} if env is None else env)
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

    def full_report(self):
        conn = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        try:
            return vcr.build_report(conn)
        finally:
            conn.close()

    def assert_public(self, *texts):
        for text in texts:
            lowered = text.lower()
            self.assertNotIn(PLANT, lowered)
            self.assertNotIn("/home/", lowered)
            self.assertNotIn(self.folder.lower(), lowered)
            self.assertNotIn("copy-zzqt", lowered)
            for name in PROTECTED_NAMES:
                self.assertNotIn(name, lowered)
            self.assertNotIn("2026-03-01..2026-06-30", lowered)    # no window key
            self.assertNotIn('"d20"', lowered)
            self.assertNotIn('"error":', lowered)


class TestPublicView(Case):
    def test_the_default_files_and_log_are_counts_only(self):
        code, printed = self.run_main(["--db", self.db, "--out", self.out])
        self.assertEqual(code, 0, printed)
        view, json_text, markdown = self.files(self.out)
        self.assert_public(json_text, markdown, printed)
        self.assertEqual(view["report_version"], vcr.REPORT_VERSION)
        self.assertEqual(view["public_version"], vcr.PUBLIC_VERSION)
        self.assertEqual(view["public_rule"], pr.PUBLIC_REPORT_VERSION)
        self.assertEqual(pr.public_report_problems(view, markdown), [])
        self.assertIn("version-comparison-public-v1", markdown)
        full = json.dumps(self.full_report(), default=str).lower()  # the planted values are really there
        self.assertIn(PLANT, full)
        self.assertTrue(all(name in full for name in PROTECTED_NAMES))

    def test_the_counts_are_kept(self):
        self.run_main(["--db", self.db, "--out", self.out])
        view = self.files(self.out)[0]
        full = self.full_report()
        s, f = view["sections"], full["sections"]
        # The planted version merges into "(other)"; the 20d row is never read.
        self.assertEqual(s["outcomes"]["rows_by_version"], {"v1": 2, "v2": 2, pr.OTHER: 1})
        self.assertEqual(sum(s["outcomes"]["rows_by_version"].values()),
                         sum(f["outcomes"]["rows_by_version"].values()))
        self.assertEqual(s["outcomes"]["direction_result_v1_vs_v2"], f["outcomes"]["direction_result_v1_vs_v2"])
        self.assertEqual(s["outcomes"]["direction_result_v1_vs_v2"]["disagree"], 1)
        self.assertEqual(s["window_reuse"], {"status": "ok", "reuse_keys_counted": 2,
                                             "reuse_keys_whose_count_rises": f["window_reuse"]["windows_whose_count_rises"]})
        self.assertEqual(s["unexpectedness"], f["unexpectedness"])
        self.assertEqual(s["corroboration"], {"status": "absent", "missing": f["corroboration"]["missing"]})
        self.assertEqual(view["excluded"], {"rule": full["excluded"]["rule"],
                                            "windows_excluded": len(vcr.EXCLUDED_WINDOWS),
                                            "predictors_excluded": len(vcr.EXCLUDED_FEATURES)})
        self.assertEqual(view["not_computable_here"], sorted(vcr.NOT_COMPUTABLE_HERE))
        self.assertEqual(list(s), [key for key, _title, _function in vcr.SECTIONS])

    def test_a_failed_section_carries_no_database_text(self):
        def broken(_conn):
            raise sqlite3.OperationalError("no such column: ZZQT_secret_column in /home/runner/x")
        sections = [(key, title, broken if key == "attribution" else function)
                    for key, title, function in vcr.SECTIONS]
        with mock.patch.object(vcr, "SECTIONS", sections):
            code, printed = self.run_main(["--db", self.db, "--out", self.out])
            self.assertEqual(code, 0, printed)
            view, json_text, markdown = self.files(self.out)
        self.assert_public(json_text, markdown, printed)
        self.assertEqual(view["sections"]["attribution"], {"status": "error"})
        self.assertIn("1 error(s)", printed)

    def test_model_identity_and_codes(self):
        report = self.full_report()
        report["sections"]["model_identity"] = {"status": "ok", "by_identity": [
            {"model_version": "v1", "feature_set_version": "v1", "models": 2, "feature_policy": "pre-policy"},
            {"model_version": "v1-fp2", "feature_set_version": "", "models": 1, "feature_policy": "feature-policy-v2"},
            {"model_version": "ZZQT Model/A", "feature_set_version": "v1", "models": 3, "feature_policy": "pre-policy"},
            {"model_version": "ZZQT Model/B", "feature_set_version": "v1", "models": 4, "feature_policy": "pre-policy"}]}
        report["sections"]["signal_identity"] = {"status": "ok", "by_identity_version": {
            "signal-identity-v2": 5, PLANTED_VERSION: 1}}
        report["sections"]["a_future_section"] = {"status": "ok", "rows": [{"window": PLANTED_WINDOW}]}
        view = vcr.public_report(report)
        self.assertEqual(view["sections"]["model_identity"]["by_identity"], [
            {"model_version": pr.OTHER, "feature_set_version": "v1", "models": 7, "feature_policy": "pre-policy"},
            {"model_version": "v1", "feature_set_version": "v1", "models": 2, "feature_policy": "pre-policy"},
            {"model_version": "v1-fp2", "feature_set_version": "(none)", "models": 1,
             "feature_policy": "feature-policy-v2"}])
        self.assertEqual(view["sections"]["signal_identity"]["by_identity_version"],
                         {"signal-identity-v2": 5, pr.OTHER: 1})
        self.assertEqual(view["sections"]["a_future_section"], {"status": "withheld"})
        markdown = vcr.to_markdown(view)
        self.assertEqual(pr.public_report_problems(view, markdown), [])
        self.assertNotIn(PLANT, (json.dumps(view) + markdown).lower())

    def test_window_counts_of_20_or_60_are_published(self):
        # M09 B5 review: 20 and 60 are protected horizons under a "window" or "horizon" key, so
        # the window-reuse counts use other key names; a real count of 20 or 60 must not stop the report.
        for windows, rising in ((20, 60), (60, 20)):
            report = self.full_report()
            report["sections"]["window_reuse"] = {
                "status": "ok", "windows": [{"window": f"{PLANTED_WINDOW}-{i}"} for i in range(windows)],
                "windows_whose_count_rises": rising}
            view = vcr.public_report(report)
            self.assertEqual(view["sections"]["window_reuse"], {
                "status": "ok", "reuse_keys_counted": windows, "reuse_keys_whose_count_rises": rising})
            self.assertEqual(pr.public_report_problems(view, vcr.to_markdown(view)), [])
        with mock.patch.object(vcr, "build_report", return_value=report):
            code, printed = self.run_main(["--db", self.db, "--out", self.out])
        self.assertEqual(code, 0, printed)
        view, json_text, markdown = self.files(self.out)
        self.assertEqual(view["sections"]["window_reuse"]["reuse_keys_counted"], 60)
        self.assert_public(json_text, markdown, printed)

    def test_the_full_report_would_fail_the_rule(self):
        # Why O-M09-10 was needed: the pre-M09 output carries the protected names and free text.
        report = self.full_report()
        self.assertNotEqual(pr.public_report_problems(report, vcr.to_markdown(report)), [])

    def test_a_view_that_fails_the_check_is_not_written(self):
        bad = {"report_version": "x", "public_version": "x", "sections": {"window_reuse": {"window": PLANTED_WINDOW,
                                                                                          "path": "/home/x"}}}
        with mock.patch.object(vcr, "public_report", return_value=bad), \
                mock.patch.object(vcr, "to_markdown", return_value="# x\n"):
            code, printed = self.run_main(["--db", self.db, "--out", self.out])
        self.assertEqual(code, 1)
        self.assertIn("NOT written", printed)
        self.assertNotIn(PLANT, printed.lower())
        self.assertFalse(os.path.exists(self.out))


class TestOwnerDetail(Case):
    def test_owner_detail_is_refused_on_a_runner_before_the_database_is_opened(self):
        missing = os.path.join(self.folder, "never-opened.db")
        code, printed = self.run_main(["--db", missing, "--out", self.out, "--owner-detail"], env=RUNNER)
        self.assertEqual(code, 2)
        self.assertIn("--owner-detail", printed)
        self.assertFalse(os.path.exists(self.out))
        self.assertFalse(os.path.exists(missing))
        code, printed = self.run_main(["--db", self.db, "--out", self.out], env=RUNNER)
        self.assertEqual(code, 0, printed)                     # the default view still runs on a runner
        self.assert_public(*self.files(self.out)[1:], printed)

    def test_owner_detail_off_a_runner_is_the_full_report(self):
        code, _printed = self.run_main(["--db", self.db, "--out", self.out, "--owner-detail"])
        self.assertEqual(code, 0)
        report, json_text, _markdown = self.files(self.out)
        self.assertNotIn("public_version", report)
        self.assertIn(PLANT, json_text.lower())
        self.assertIn("windows", report["sections"]["window_reuse"])


class TestWorkflowUnchanged(unittest.TestCase):
    def test_the_invocation_is_unchanged_and_never_asks_for_owner_detail(self):
        with open(os.path.join(ROOT, ".github", "workflows", "version_comparison.yml"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('python scripts/version_comparison_report.py --db "$ML_DB" --out '
                      '"$RUNNER_TEMP/version-comparison"', text)
        self.assertIn('cat "$RUNNER_TEMP"/version-comparison/version_comparison_*.md >> "$GITHUB_STEP_SUMMARY"', text)
        self.assertNotIn("--owner-detail", text)


if __name__ == "__main__":
    unittest.main()
