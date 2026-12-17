"""
M10A A11: `research-owner-section-v1` — the counts-only "Research (local)" section built from a
synthetic research store and the latest local stage-gate verdict, written OUTSIDE every git
working tree, and rendered by the local owner view. Synthetic store only.
"""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts import research_owner_view as cli
from src.research_store import owner_section
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir

FETCHED = "2026-12-08T12:00:00Z"


class TestOwnerSection(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.store = self.tmp.join("research.db")
        with ResearchStoreWriter(self.store) as w:
            w.migrate_v2()
            run = w.start_run("sec-listing-forms", {"from": "1996-01-01"})
            w.checkpoint(source="sec-listing-index", scope_key="index:1996Q1", state="done", run_id=run)
            w.checkpoint(source="sec-listing-index", scope_key="index:1996Q2", state="failed", run_id=run)
            w.add_bar_validation(security_id="s", symbol="AAA", check_name="covers-asof", outcome="mismatch",
                                 rule_version="bar-validation-v1")
            w.end_run(run, "sec-listing-forms", "finished", counts={"requests_used": 2})
        self.reports = self.tmp.join("reports")
        os.makedirs(self.reports)
        with open(os.path.join(self.reports, "stage-gate-e11-v1_20261213T100000Z.json"), "w", encoding="utf-8") as h:
            json.dump({"label": "SAMPLE: NOT EVIDENCE", "kill_rule_applies": True,
                       "types": {"earnings": {"pass": False, "hypotheses": {"x": {"p": 0.2}}},
                                 "mna": {"pass": True}}}, h)

    def test_counts_states_and_verdicts_only(self):
        with ResearchStoreReaderV2(self.store) as reader:
            section = owner_section.build_section(reader, reports_dir=self.reports)
        self.assertEqual(owner_section.validate(section), [])
        self.assertEqual(section["backfill"], [["sec-listing-index", 1, 1]])
        self.assertIn(["bar-validation mismatches", 1], section["quality"])
        self.assertEqual(section["gate"]["types"], [["earnings", "FAIL"], ["mna", "PASS"]])
        self.assertTrue(section["gate"]["kill_rule_applies"])
        self.assertNotIn("0.2", json.dumps(section["gate"]))          # no statistic leaves the verdict file

    def test_script_writes_outside_the_repo_and_refuses_inside(self):
        out = self.tmp.join("owner_view")
        with redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(cli.main(["--store", self.store, "--reports", self.reports, "--out", out]), 0)
        self.assertIn("gate verdict available: True", printed.getvalue())
        with open(os.path.join(out, owner_section.FILE_NAME), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["version"], owner_section.SECTION_VERSION)
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(["--store", self.store, "--out", os.path.join(repo, "docs")]), 2)
        self.assertIn("git working tree", err.getvalue())

    def test_m10a2_reads_the_v2_gate_and_marks_paper_only_passes(self):
        with ResearchStoreReaderV2(self.store) as reader:
            old = owner_section.build_section(reader, reports_dir=self.reports)["gate"]
        self.assertEqual((old["gate_version"], "superseded" in old["note"]), ("stage-gate-e11-v1", True))
        with open(os.path.join(self.reports, "stage-gate-e11-v2_20261215T100000Z.json"), "w", encoding="utf-8") as h:
            json.dump({"label": "SAMPLE: NOT EVIDENCE", "kill_rule_applies": False,
                       "types": {"earnings": {"pass": True, "real_money_tradeable": True},
                                 "mna": {"pass": True, "real_money_tradeable": False, "flag": "short sign"},
                                 "restatement": {"pass": False, "real_money_tradeable": None}}}, h)
        with ResearchStoreReaderV2(self.store) as reader:
            section = owner_section.build_section(reader, reports_dir=self.reports)
        self.assertEqual(owner_section.validate(section), [])
        self.assertEqual(section["gate"]["types"], [["earnings", "PASS"], ["mna", "PASS (paper only)"],
                                                    ["restatement", "FAIL"]])
        self.assertEqual(section["gate"]["gate_version"], "stage-gate-e11-v2")
        self.assertNotIn("note", section["gate"])
        self.assertEqual(section["version"], "research-owner-section-v1")       # structure unchanged

    def test_no_verdict_yet(self):
        with ResearchStoreReaderV2(self.store) as reader:
            section = owner_section.build_section(reader, reports_dir=self.tmp.join("absent"))
        self.assertEqual(section["gate"], {"available": False})


if __name__ == "__main__":
    unittest.main()
