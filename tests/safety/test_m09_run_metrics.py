"""
M09 A9.4 (P15, `run-metrics-v1`): stages 2, 7, 9 and 10 record their per-run COUNTS in
`$RUNNER_TEMP/run-metrics/<stage>.json`; `scripts/run_health_summary.py` prints them, so
its former "n/a (printed only in the stage log)" lines show numbers.

Hermetic: synthetic files in a temporary folder. The stage scripts are checked statically
(their call sites), never run.
"""

import ast
import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from src.pipeline import run_metrics as rm

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "run_health_summary.py")
STAGE_SCRIPTS = {"s02": "populate_events.py", "s07": "compute_features.py", "s09": "predict.py",
                 "s10": "generate_signals.py"}
GOOD = {"s02": {"events_deleted": 3, "events_preserved": 1200},
        "s07": {"feature_revisions": 0},
        "s09": {"predictions_written": 41},
        "s10": {"signal_candidates": 57, "signals_created": 9, "signal_duplicates": 40, "signals_suppressed": 8}}


def _summary_module():
    spec = importlib.util.spec_from_file_location("m09_run_health_summary", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MetricsCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="m09_run_metrics_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = os.path.join(self.tmp, rm.SUBDIR)


class TestWriter(MetricsCase):
    def test_round_trip_and_counts_only_payload(self):
        for stage, counts in GOOD.items():
            path = rm.write_stage_counts(stage, counts, directory=self.dir)
            self.assertEqual(path, os.path.join(self.dir, f"{stage}.json"))
            with open(path, encoding="utf-8") as handle:
                payload = json.load(handle)
            self.assertEqual(set(payload), {"version", "stage", "counts", "written_at"})
            self.assertEqual(payload["counts"], counts)
            self.assertEqual(rm.read_stage_counts(self.tmp, stage), (counts, "read"))
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(f"{s}.json" for s in GOOD))   # no temp file left

    def test_the_directory_is_runner_temp_and_nothing_is_written_off_a_runner(self):
        self.assertEqual(rm.metrics_dir({"RUNNER_TEMP": self.tmp}), self.dir)
        self.assertIsNone(rm.metrics_dir({}))
        self.assertIsNone(rm.write_stage_counts("s07", GOOD["s07"], env={}))
        self.assertIsNotNone(rm.write_stage_counts("s07", GOOD["s07"], env={"RUNNER_TEMP": self.tmp}))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "s07.json")))

    def test_the_hermetic_test_flag_ignores_the_ambient_runner_temp(self):
        from src.safety.protected_paths import HERMETIC_ENV
        with mock.patch.dict(os.environ, {"RUNNER_TEMP": self.tmp, HERMETIC_ENV: "1"}):
            self.assertIsNone(rm.write_stage_counts("s09", GOOD["s09"]))
        with mock.patch.dict(os.environ, {"RUNNER_TEMP": self.tmp, HERMETIC_ENV: ""}):
            self.assertIsNotNone(rm.write_stage_counts("s09", GOOD["s09"]))
        self.assertEqual(os.listdir(self.dir), ["s09.json"])

    def test_an_invalid_call_writes_nothing_and_never_raises(self):
        bad = [("s99", {"x": 1}), ("s07", {}), ("s07", {"feature_revisions": 1, "extra": 2}),
               ("s07", {"feature_revisions": -1}), ("s07", {"feature_revisions": 1.5}),
               ("s07", {"feature_revisions": True}), ("s07", {"feature_revisions": "ZZQT"}),
               ("s07", {"feature_revisions": rm.MAX_COUNT + 1}), ("s07", None)]
        for stage, counts in bad:
            with self.subTest(stage=stage, counts=counts):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertIsNone(rm.write_stage_counts(stage, counts, directory=self.dir))
                self.assertIn("run-metrics: nothing written", err.getvalue())
                self.assertNotIn("ZZQT", err.getvalue())
        self.assertFalse(os.path.exists(self.dir))

    def test_an_io_error_writes_nothing_and_never_raises(self):
        blocker = os.path.join(self.tmp, "a-file")
        with open(blocker, "w", encoding="utf-8") as handle:
            handle.write("x")
        self.assertIsNone(rm.write_stage_counts("s09", GOOD["s09"], directory=os.path.join(blocker, "sub")))


class TestReader(MetricsCase):
    def write_raw(self, stage, content):
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, f"{stage}.json"), "w", encoding="utf-8") as handle:
            handle.write(content if isinstance(content, str) else json.dumps(content))

    def test_malformed_files_are_never_trusted(self):
        cases = {
            "not json": "{",
            "wrong version": {"version": "run-metrics-v0", "stage": "s09", "counts": GOOD["s09"]},
            "wrong stage": {"version": rm.METRICS_VERSION, "stage": "s10", "counts": GOOD["s09"]},
            "text count": {"version": rm.METRICS_VERSION, "stage": "s09", "counts": {"predictions_written": "ZZQT"}},
            "extra name": {"version": rm.METRICS_VERSION, "stage": "s09",
                           "counts": {"predictions_written": 1, "ticker": 2}},
            "list": [1, 2],
        }
        for label, content in cases.items():
            with self.subTest(label):
                self.write_raw("s09", content)
                counts, note = rm.read_stage_counts(self.tmp, "s09")
                self.assertIsNone(counts)
                self.assertNotIn("ZZQT", note)
        self.write_raw("s09", " " * (rm.MAX_BYTES + 1))
        self.assertEqual(rm.read_stage_counts(self.tmp, "s09"), (None, "run-metrics file too large"))
        self.assertEqual(rm.read_stage_counts(self.tmp, "s02"), (None, "no run-metrics file in this run"))
        self.assertEqual(rm.read_stage_counts(None, "s02"), (None, "no --from-dir"))


class TestSummaryPrintsTheCounts(MetricsCase):
    def summary(self):
        module = _summary_module()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            module.main(["--from-dir", self.tmp, "--page", os.path.join(self.tmp, "none.html")], env={})
        return out.getvalue()

    def test_the_n_a_lines_disappear_when_the_stages_recorded_counts(self):
        for stage, counts in GOOD.items():
            rm.write_stage_counts(stage, counts, directory=self.dir)
        text = self.summary()
        self.assertIn("| Events deleted / preserved (stage 2) | 3 / 1,200 |", text)
        self.assertIn("| Feature revisions recorded (stage 7) | 0 |", text)
        self.assertIn("| Signal candidates / created / duplicates / suppressed (stage 10) | 57 / 9 / 40 / 8 |", text)
        self.assertIn("| Predictions written this run (stage 9, EXPERIMENTAL) | 41 |", text)
        self.assertNotIn("printed only in the", text)

    def test_a_stage_without_a_file_still_says_why(self):
        rm.write_stage_counts("s07", GOOD["s07"], directory=self.dir)
        text = self.summary()
        self.assertIn("| Feature revisions recorded (stage 7) | 0 |", text)
        self.assertIn("| Predictions written this run (stage 9, EXPERIMENTAL) | n/a (printed only in the stage 9 log; "
                      "no run-metrics file in this run) |", text)

    def test_a_planted_file_cannot_inject_text(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "s10.json"), "w", encoding="utf-8") as handle:
            json.dump({"version": rm.METRICS_VERSION, "stage": "s10",
                       "counts": {"signal_candidates": "ZZQT inst-zzqt-1", "signals_created": 1,
                                  "signal_duplicates": 1, "signals_suppressed": 1}}, handle)
        text = self.summary()
        self.assertNotIn("ZZQT", text)
        self.assertIn("(stage 10) | n/a (printed only in the stage 10 log; run-metrics file not in the expected "
                      "format) |", text)


class TestStageCallSites(unittest.TestCase):
    """Each stage records exactly its allowed names (static: the scripts are never run here)."""

    def calls(self, script):
        with open(os.path.join(ROOT, "scripts", script), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "write_stage_counts":
                stage = node.args[0].value
                keys = {k.value for k in node.args[1].keys}
                found.append((stage, keys))
        return found

    def test_every_stage_records_its_counts(self):
        for stage, script in STAGE_SCRIPTS.items():
            with self.subTest(script):
                calls = self.calls(script)
                self.assertTrue(calls)
                for called_stage, keys in calls:
                    self.assertEqual(called_stage, stage)
                    self.assertEqual(keys, set(rm.STAGE_COUNTS[stage]))

    def test_no_workflow_change_is_needed(self):
        """RUNNER_TEMP is set by GitHub on every runner; the summary already reads --from-dir "$RUNNER_TEMP"."""
        workflows = os.path.join(ROOT, ".github", "workflows")
        for name in ("daily.yml", "pipeline.yml"):
            with open(os.path.join(workflows, name), encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn('scripts/run_health_summary.py --from-dir "$RUNNER_TEMP"', text)
            self.assertNotIn("run-metrics", text)


if __name__ == "__main__":
    unittest.main()
