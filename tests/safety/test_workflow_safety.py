"""
tests/safety/test_workflow_safety.py
-------------------------------------------
Static checks over the workflow TEXT (Mission M02, G10; backlog QB-009,
QB-013, QB-194/AC-1.4, QB-202, QB-210). No workflow is run; nothing is
parsed with a YAML library (none is a project dependency), so run blocks
are read by indentation.
"""

import glob
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
WORKFLOWS = sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")))
NEEDS_DB = ("backfill_article_entities", "populate_events", "fuse_events", "cache_price_candles",
            "build_event_studies", "build_research_observations", "build_pit_labels",
            "compute_features", "train_models", "predict", "generate_signals", "measure_outcomes",
            "attribute_errors", "build_memory", "run_experiment", "run_research", "build_dashboard",
            "evaluate_signals", "migrate_news_to_canonical", "evaluate_portfolio_risk",
            "run_backtest", "run_paper_session", "run_trading_loop")
POSITIONAL = ("archive_old_articles", "reduce_database_size", "migrate_registries_to_canonical")


def run_blocks(path):
    """Every `run:` value of a workflow, as text."""
    lines = open(path, encoding="utf-8").read().splitlines()
    blocks, i = [], 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        indent, value = len(m.group(1)), m.group(2)
        if value.strip() in ("|", ">", "|-", ">-"):
            body, i = [], i + 1
            while i < len(lines) and (not lines[i].strip() or
                                      len(lines[i]) - len(lines[i].lstrip()) > indent):
                body.append(lines[i])
                i += 1
            if value.strip().startswith(">"):
                # M03 (Phase 0): a FOLDED scalar is ONE command spread over
                # several lines (YAML joins them with spaces). Checking it line
                # by line missed the `--db` of bootstrap_db_publication.yml.
                blocks.append(" ".join(line.strip() for line in body if line.strip()))
            else:
                blocks.append("\n".join(body))
        else:
            blocks.append(value)
            i += 1
    return blocks


def commands(block):
    text = re.sub(r"\\\s*\n\s*", " ", block)
    return [line.strip() for line in text.splitlines() if not line.strip().startswith("#")]


@unittest.skipUnless(os.path.isdir(os.path.join(ROOT, ".github", "workflows"))
                     and os.path.isfile(os.path.join(ROOT, "README.md")),
                     "the workflows and README are not in this tree (e.g. a restricted verification copy)")
class TestWorkflowSafety(unittest.TestCase):

    def test_workflows_were_found(self):
        self.assertGreater(len(WORKFLOWS), 20)

    def test_no_dispatch_input_reaches_shell_text_and_no_eval(self):
        """QB-009."""
        for path in WORKFLOWS:
            for block in run_blocks(path):
                self.assertNotRegex(block, r"\$\{\{\s*(github\.event\.)?inputs\.", path)
                for line in commands(block):
                    self.assertNotRegex(line, r"(^|[;&|\s])eval\s", (path, line))

    def test_every_stage_call_names_its_database(self):
        """QB-194 / AC-1.4: no workflow relies on a default database."""
        for path in WORKFLOWS:
            for block in run_blocks(path):
                for line in commands(block):
                    for script in NEEDS_DB:
                        if re.search(rf"python3? scripts/{script}\.py\b", line):
                            self.assertIn("--db ", line, (path, line))
                    for script in POSITIONAL:
                        if re.search(rf"python3? scripts/{script}\.py\b", line):
                            # M04 (A1): the CI working copy is "$ML_DB" (outside data/);
                            # still named explicitly on every call.
                            self.assertIn('"$ML_DB"', line, (path, line))
                    if re.search(r"python3? run_daily\.py\b", line):
                        self.assertIn("--db ", line, (path, line))
                    if re.search(r"scripts/db_publication\.py (download|publish|verify-durability|bootstrap)\b",
                                 line):
                        self.assertIn("--db ", line, (path, line))

    def test_no_test_runs_after_the_database_download(self):
        """QB-013: verify_phases.yml downloads the production database."""
        path = os.path.join(ROOT, ".github", "workflows", "verify_phases.yml")
        for block in run_blocks(path):
            self.assertNotRegex(block, r"unittest|pytest", block)

    def test_no_workflow_that_downloads_the_database_runs_tests(self):
        for path in WORKFLOWS:
            blocks = run_blocks(path)
            if any("db_publication.py download" in b for b in blocks):
                for block in blocks:
                    self.assertNotRegex(block, r"python3? -m (unittest|pytest)", path)

    def test_the_test_workflow_is_hermetic_and_read_only(self):
        """QB-202."""
        text = open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8").read()
        self.assertRegex(text, r"(?m)^permissions:\s*\n\s+contents:\s*read")
        self.assertRegex(text, r"MARKETLENS_TEST_HERMETIC:\s*\"1\"")
        self.assertIn("rm -rf research/protected_tests", text)
        self.assertLess(text.index("rm -rf research/protected_tests"), text.index("unittest discover"))

    def test_no_workflow_opts_in_to_protected_tests(self):
        for path in WORKFLOWS:
            self.assertNotIn("MARKETLENS_ALLOW_PROTECTED_TESTS", open(path, encoding="utf-8").read(), path)

    def test_the_readme_no_longer_instructs_an_unsafe_local_run(self):
        """QB-210."""
        text = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
        self.assertNotRegex(text, r"(?m)^python run_daily\.py\s*$")
        self.assertNotRegex(text, r"(?m)^python run_weekly_backfill\.py\s*$")
        self.assertNotIn("python -m pytest tests/", text)
        for line in text.splitlines():
            if re.match(r"\s*python scripts/[a-z_]+\.py", line):
                script = re.match(r"\s*python scripts/([a-z_]+)\.py", line).group(1)
                if script in NEEDS_DB:
                    self.assertIn("--db", line, line)


if __name__ == "__main__":
    unittest.main(verbosity=2)
