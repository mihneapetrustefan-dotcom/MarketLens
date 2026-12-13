"""
tests/safety/test_m10a_research_guards.py
-----------------------------------------
M10A guards (A1, A6, A8, A11, §2.5). They EXTEND the M09 research-store guards
(tests/safety/test_m09_research_store_guards.py), never replace them:

* the public dashboard never reads or names the local "Research (local)" owner-view section;
* the owner view reads that section only as a JSON file, still meets the P7 criterion, never names
  the research store, and withholds a section file that is not plain counts;
* only `scripts/research_unseal_holdout.py` may unseal the holdout and only
  `scripts/research_engines.py` may record the pre-registration hash;
* every v2 reader path that returns prices is sealed (`guard_range`), and only the reader and the
  writer open a research database;
* the v2 engines never read `bars-v1-unscoped` rows.
"""

import ast
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tests._owner_view_criterion import reasons_against  # noqa: E402

PUBLIC_DASHBOARD = ("src/dashboard.py", "scripts/build_dashboard.py")
OWNER_VIEW = "scripts/build_owner_dashboard.py"
SECTION_NAMES = ("research_owner_section", "research-owner-section-v1", "Research (local)", "research_owner_view")
STORE_NAMES = ("_research_store", "research_sample.db", "src.research_store", "src/research_store")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


def python_files(*folders):
    for folder in folders:
        for base, dirs, files in os.walk(os.path.join(ROOT, folder)):
            dirs[:] = [d for d in dirs if d not in ("__pycache__",)]
            for name in files:
                if name.endswith(".py"):
                    yield os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/")


def calls_named(rel, name):
    tree = ast.parse(read(rel))
    return any(isinstance(n, ast.Call) and ((isinstance(n.func, ast.Attribute) and n.func.attr == name)
                                            or (isinstance(n.func, ast.Name) and n.func.id == name))
               for n in ast.walk(tree))


class TestPublicDashboardNeverReadsTheResearchSection(unittest.TestCase):
    def test_no_public_file_names_the_section_or_the_store(self):
        for rel in PUBLIC_DASHBOARD:
            text = read(rel)
            for needle in SECTION_NAMES + STORE_NAMES:
                with self.subTest(file=rel, needle=needle):
                    self.assertNotIn(needle, text)

    def test_no_workflow_names_the_section(self):
        folder = os.path.join(ROOT, ".github", "workflows")
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                text = handle.read()
            for needle in SECTION_NAMES + ("research_engines", "research_unseal_holdout", "research_stage_gate"):
                with self.subTest(workflow=name, needle=needle):
                    self.assertNotIn(needle, text)


class TestOwnerViewSection(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="m10a_owner_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        spec = importlib.util.spec_from_file_location("m10a_owner_view", os.path.join(ROOT, OWNER_VIEW))
        self.view = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.view)

    def test_the_owner_view_still_meets_p7_and_never_names_the_store(self):
        text = read(OWNER_VIEW)
        self.assertEqual(reasons_against(text), [])
        for needle in STORE_NAMES:
            self.assertNotIn(needle, text)

    def section(self, **override):
        base = {"version": "research-owner-section-v1", "generated_at": "2026-12-13T10:00:00Z",
                "label": "LOCAL RESEARCH (counts only; never published)",
                "backfill": [["sec-listing-index", 124, 0]], "runs": [["finished", 3]],
                "tables": [["rs_bars_daily_v2", 1000]], "quality": [["bar-validation mismatches", 2]],
                "gate": {"available": True, "label": "SAMPLE: NOT EVIDENCE", "file": "x.json",
                         "types": [["earnings", "FAIL"]], "kill_rule_applies": True}}
        base.update(override)
        path = os.path.join(self.tmp, "research_owner_section.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(base, handle)
        return path

    def build(self, path):
        out = os.path.join(self.tmp, "view")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = self.view.main(["--out", out, "--research-section", path, "--progress", os.path.join(self.tmp, "x"),
                                   "--now", "2026-12-13T10:00:00Z"])
        with open(os.path.join(out, "owner_view.html"), encoding="utf-8") as handle:
            return code, handle.read()

    def test_a_plain_section_is_rendered(self):
        code, page = self.build(self.section())
        self.assertEqual(code, 0)
        self.assertIn("8. Research (local)", page)
        self.assertIn("E12 kill rule applies", page)
        self.assertIn("sec-listing-index", page)

    def test_a_section_that_is_not_plain_counts_is_withheld(self):
        for override in ({"tables": [["<script>x</script>", 1]]}, {"quality": [["x", {"nested": 1}]]},
                         {"runs": [["y" * 200, 1]]}, {"version": "other"}, {"gate": {"types": [["a", [1]]]}}):
            with self.subTest(override=list(override)):
                code, page = self.build(self.section(**override))
                self.assertEqual(code, 0)
                self.assertIn("withheld", page)
                self.assertNotIn("<script>x", page)

    def test_a_missing_section_is_not_provided(self):
        code, page = self.build(os.path.join(self.tmp, "absent.json"))
        self.assertEqual(code, 0)
        self.assertIn("8. Research (local)", page)


class TestSealAndOneTimeActs(unittest.TestCase):
    def test_only_the_unseal_tool_unseals_and_only_the_runner_records_the_hash(self):
        unsealers, recorders = [], []
        for rel in python_files("src", "scripts"):
            if rel == "src/research_store/writer.py":
                continue
            if calls_named(rel, "record_unseal"):
                unsealers.append(rel)
            if calls_named(rel, "record_prereg"):
                recorders.append(rel)
        self.assertEqual(unsealers, ["scripts/research_unseal_holdout.py"])
        self.assertEqual(recorders, ["scripts/research_engines.py"])

    def test_every_v2_price_path_is_sealed(self):
        tree = ast.parse(read("src/research_store/reader_v2.py"))
        methods = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        for name in ("daily_bars_v2", "close_by_symbol", "minute_bars", "v1_bars_labelled", "bar_sessions"):
            with self.subTest(name):
                self.assertTrue(any(isinstance(c, ast.Call) and getattr(c.func, "id", None) == "guard_range"
                                    for c in ast.walk(methods[name])), name)

    def test_only_the_reader_and_the_writer_open_a_research_database(self):
        openers = sorted(rel for rel in python_files("src/research_store") if calls_named(rel, "connect"))
        self.assertEqual(openers, ["src/research_store/reader.py", "src/research_store/writer.py"])

    def test_the_v2_engines_never_read_v1_bars(self):
        for rel in ("src/research_store/event_study_v2.py", "src/research_store/backtest_v2.py",
                    "src/research_store/returns_v2.py", "src/research_store/universe_v2.py",
                    "src/research_store/engine_runner.py"):
            text = read(rel)
            with self.subTest(rel):
                self.assertNotIn("v1_bars_labelled", text)
                self.assertNotIn("raw_bars(", text)
                self.assertNotIn("rs_bars_daily ", text)


if __name__ == "__main__":
    unittest.main()
