"""
M10A A9/A8: the engine runner end to end on a synthetic store — the Part B dry-run chain in
miniature: `research_engines.py event-study` -> `backtest` (benchmarks, placebo) ->
`research_stage_gate.py`; every output labelled `SAMPLE: NOT EVIDENCE`, every summary
registered (E10); a development run refused without the recorded pre-registration hash and
after any edit of the file; outputs refused inside the git working tree.
"""

import io
import json
import os
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from unittest import mock

from scripts import research_engines, research_stage_gate
from src.research_store.event_study_v2 import BENCHMARK_ID
from src.research_store import prereg as prereg_module
from src.research_store.prereg import PREREG_RELPATH, SAMPLE_LABEL, repo_root
from src.research_store.reader_v3 import ResearchStoreReaderV3
from src.research_store.timeutil import ResearchCalendar
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir
from tests.research_store._v3_helpers import master_v3_row, write_bars_v3

CAL = ResearchCalendar()
FETCHED = "2026-12-08T12:00:00Z"
SID, CIK, BUILD = "sm3:0000000001:common:s1", "0000000001", "sm3-strict-test"   # M10A2: the engines read v3


def run(module, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = module.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestDryRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TempDir()
        cls.store = cls.tmp.join("research_sample_m10a.db")
        cls.out = cls.tmp.join("reports")
        days = [d.isoformat() for d in CAL.sessions(date(2018, 6, 1), date(2020, 12, 31))]

        def bars(base, amp):
            closes = [base * (1.0003 ** i) * (1 + (amp if i % 2 else -amp)) for i in range(len(days))]
            return [{"session_date": d, "open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 2e6}
                    for d, c in zip(days, closes)]
        with ResearchStoreWriter(cls.store) as w:
            write_bars_v3(w, security_id=SID, symbol="AAA", asof_date="2020-12-31", feed="sip", bars=bars(50.0, 0.01),
                          fetched_at=FETCHED, vintage="2026-12-08")
            write_bars_v3(w, security_id=BENCHMARK_ID, symbol="SPY", asof_date="2020-12-31", feed="sip",
                          bars=bars(300.0, 0.002), fetched_at=FETCHED, vintage="2026-12-08")
            w.add_security_master_v3_row(master_v3_row(security_id=SID, cik=CIK), build_id=BUILD, family="strict",
                                         build_cutoff=FETCHED, evidence_cutoff="2025-11-30T23:59:59Z",
                                         fetched_at=FETCHED)
            for day in [d for d in days if "2019-01-02" <= d]:
                prev = CAL.previous_session(date.fromisoformat(day))
                w.add_universe_v3_member(as_of_date=day, security_id=SID, rule_version="universe-v3", family="strict",
                                         family_label="primary", build_id=BUILD, inputs={},
                                         knowable_at=CAL.close_utc(prev).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                         fetched_at=FETCHED, cik=CIK, class_key="common", symbol="AAA",
                                         exchange="NYSE")
            for k, (month, code) in enumerate([(m, "5.02" if m % 2 else "2.02") for m in range(1, 13)]):
                accepted = f"2019-{month:02d}-15T21:00:00Z"
                if not CAL.is_session(date.fromisoformat(accepted[:10])):
                    accepted = f"2019-{month:02d}-16T21:00:00Z"
                accession = f"0000000001-19-{k:06d}"
                w.add_filing_8k(accession=accession, cik=CIK, form="8-K", filed_date=accepted[:10],
                                acceptance_datetime=accepted, fetched_at=FETCHED)
                w.add_filing_items(accession=accession, items=[(code, "x"), ("9.01", "x")], map_version="t",
                                   acceptance_datetime=accepted, fetched_at=FETCHED)
            w.commit()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_1_sample_chain_end_to_end(self):
        code, out, err = run(research_engines, ["event-study", "--store", self.store, "--run-kind", "sample",
                                                "--out", self.out])
        self.assertEqual(code, 0, err)
        self.assertIn(SAMPLE_LABEL, out)
        study_path = os.path.join(self.out, sorted(n for n in os.listdir(self.out) if n.startswith("event-study"))[-1])
        with open(study_path, encoding="utf-8") as handle:
            study = json.load(handle)
        self.assertEqual((study["label"], study["event_counts"]["attached"]), (SAMPLE_LABEL, 12))
        self.assertEqual((study["mode"], study["family_label"], study["period"]["first"]),    # M10A2 G1 item 3
                         ("strict", "primary", "2016-01-01"))
        self.assertNotIn("survivorship", study)
        with ResearchStoreReaderV3(self.store) as reader:
            self.assertEqual(reader.variant_counts(), {"sample": {"sample": 16}})   # 2 types x 4 h x 2 families

        code, out, err = run(research_engines, ["backtest", "--store", self.store, "--run-kind", "sample",
                                                "--event-study", study_path, "--placebo-draws", "3",
                                                "--from", "2019-01-02", "--to", "2020-06-30", "--out", self.out])
        self.assertEqual(code, 0, err)
        bt_path = os.path.join(self.out, sorted(n for n in os.listdir(self.out) if n.startswith("backtest"))[-1])
        with open(bt_path, encoding="utf-8") as handle:
            backtests = json.load(handle)
        self.assertEqual(sorted(backtests), sorted(f"direction:{t}:h{h}:B" for t in ("earnings", "management")
                                                   for h in (1, 3, 5, 10)))
        one = backtests["direction:management:h5:B"]
        self.assertEqual(one["label"], SAMPLE_LABEL)
        self.assertEqual(set(one["benchmarks"]), {"zero", "spy_buy_and_hold", "placebo"})
        self.assertIn("deflated_sharpe", one["metrics"])
        self.assertEqual((one["mode"], one["family_label"], one["spec"]["start"], one["spec"]["exits"]),
                         ("strict", "primary", "2019-01-02", "exit-rules-v3"))

        gate_out = self.tmp.join("gate")
        code, out, err = run(research_stage_gate, ["--event-study", study_path, "--backtests", bt_path,
                                                   "--out", gate_out])
        self.assertEqual(code, 0, err)
        self.assertIn(SAMPLE_LABEL, out)
        self.assertIn("E12 KILL RULE", out)          # 12 synthetic events can never reach 300

    def test_2_development_needs_the_recorded_hash(self):
        code, _, err = run(research_engines, ["event-study", "--store", self.store, "--run-kind", "development",
                                              "--out", self.out])
        self.assertEqual(code, 2)
        self.assertIn("no pre-registration hash", err)
        root = self.tmp.join("repo")
        prereg = os.path.join(root, *PREREG_RELPATH.split("/"))
        os.makedirs(os.path.dirname(prereg))
        shutil.copyfile(repo_root() / PREREG_RELPATH, prereg)
        patcher = mock.patch.object(prereg_module, "repo_root", return_value=__import__("pathlib").Path(root))
        patcher.start()
        self.addCleanup(patcher.stop)
        code, _, err = run(research_engines, ["record-prereg", "--store", self.store])
        self.assertEqual(code, 2)
        self.assertIn("--confirm-m10b-start", err)
        code, out, _ = run(research_engines, ["record-prereg", "--store", self.store, "--confirm-m10b-start"])
        self.assertEqual(code, 0)
        self.assertIn("RECORDED", out)
        code, out, err = run(research_engines, ["event-study", "--store", self.store, "--run-kind", "development",
                                                "--out", self.out])
        self.assertEqual(code, 0, err)
        self.assertIn("DEVELOPMENT", out)
        with open(prereg, "a", encoding="utf-8") as handle:
            handle.write("\nedited after the hash was recorded\n")
        code, _, err = run(research_engines, ["event-study", "--store", self.store, "--run-kind", "development",
                                              "--out", self.out])
        self.assertEqual(code, 2)
        self.assertIn("does not match", err)
        code, _, err = run(research_engines, ["event-study", "--store", self.store, "--run-kind", "holdout",
                                              "--out", self.out])
        self.assertEqual(code, 2)

    def test_3_outputs_never_inside_the_repository(self):
        code, _, err = run(research_engines, ["event-study", "--store", self.store, "--run-kind", "sample",
                                              "--out", os.path.join(str(repo_root()), "docs")])
        self.assertEqual(code, 2)
        self.assertIn("git working tree", err)


if __name__ == "__main__":
    unittest.main()
