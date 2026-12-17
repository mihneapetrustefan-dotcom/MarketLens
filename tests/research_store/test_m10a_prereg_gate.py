"""
M10A A8: the pre-registration document (constants match the code), the pre-registration hash
check of the engines, the ONE-TIME unseal tool (`scripts/research_unseal_holdout.py`) and the
Stage B gate (`stage-gate-e11-v1`, E11 with Holm, the E12 kill rule). Temporary stores and
synthetic summaries only: the unseal tool is never run on a real store.
"""

import io
import json
import os
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts import research_stage_gate, research_unseal_holdout
from src.research_store import holdout, prereg as prereg_module, stage_gate
from src.research_store.events_m10 import EVENT_TYPES
from src.research_store.prereg import (PREREG_RELPATH, PREREG_VERSION, RefusedRun, SAMPLE_LABEL, check_run,
                                       current_prereg_sha256, repo_root)
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir

PREREG = repo_root() / PREREG_RELPATH


def run_script(module, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = module.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestPreregistrationDocument(unittest.TestCase):
    def setUp(self):
        self.text = PREREG.read_text(encoding="utf-8")

    def test_states_the_binding_values_the_code_uses(self):
        for needle in (PREREG_VERSION, holdout.DEV_START.isoformat(), holdout.DEV_END.isoformat(),
                       holdout.HOLDOUT_START.isoformat(), holdout.HOLDOUT_END.isoformat(), holdout.SEAL_VERSION,
                       stage_gate.GATE_VERSION, "**300**", "Holm-adjusted p < 0.05", "≥ 60%", "2× slippage",
                       "placebo p ≤ 0.05", "1,000 draws", "ibkr-tiered-v1", "capital-rules-draft-v1",
                       "--i-understand-this-is-one-time", "holdout-horizon-v1", "event-net-cost-v1",
                       "vol-walk-forward-v1", "naive-abs-move-v1", "subtype-rules-v1", "event-overlap-v1",
                       prereg_module.PREREG_HASH_RULE, "--confirm-m10b-start", "--direction-from"):
            with self.subTest(needle):
                self.assertIn(needle, self.text)
        for etype in EVENT_TYPES:
            self.assertIn(f"`{etype}`", self.text)
        self.assertEqual(stage_gate.TYPES, EVENT_TYPES)
        self.assertEqual(len(stage_gate.direction_ids()), 20)
        self.assertEqual(len(stage_gate.volatility_ids()), 20)
        self.assertEqual((stage_gate.MIN_EVENTS, stage_gate.ALPHA, stage_gate.MIN_SAME_SIGN), (300, 0.05, 0.60))

    def test_kill_rule_and_named_relaxations_are_written_before_any_run(self):
        self.assertIn("If no event type passes, M11 does not run", self.text)
        for needle in ("static-reference", "2.02 dates stand in for scheduled earnings", "2026-04-29"):
            self.assertIn(needle, self.text)
        self.assertIn("no data", self.text)


def fake_repo(tmp):
    """A copy of the pre-registration at its committed relative path in a folder that is not a git working
    tree; the scripts read only the committed path (`prereg.repo_root` is patched to this folder)."""
    root = tmp.join("repo")
    target = os.path.join(root, *PREREG_RELPATH.split("/"))
    os.makedirs(os.path.dirname(target))
    shutil.copyfile(PREREG, target)
    return root, target


class TestPreregHashAndUnseal(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.store = self.tmp.join("research.db")
        with ResearchStoreWriter(self.store) as writer:
            writer.commit()
        root, self.prereg = fake_repo(self.tmp)
        patcher = mock.patch.object(prereg_module, "repo_root", return_value=__import__("pathlib").Path(root))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.digest = current_prereg_sha256(self.prereg)

    def tearDown(self):
        self.tmp.cleanup()

    def record(self, digest=None):
        with ResearchStoreWriter(self.store) as writer:
            writer.record_prereg(prereg_sha256=digest or self.digest, prereg_version=PREREG_VERSION,
                                 document_name="M10B_STAGE_B_PREREG.md")
            writer.commit()

    def unseal(self, *extra, digest=None):
        argv = ["--store", self.store, "--prereg-sha256", digest or self.digest, *extra]
        return run_script(research_unseal_holdout, argv)

    def test_development_run_requires_the_matching_recorded_hash(self):
        with ResearchStoreReaderV2(self.store) as reader:
            with self.assertRaises(RefusedRun):
                check_run(reader, run_kind="development", store_path=self.store, prereg_path=self.prereg)
        self.record()
        with ResearchStoreReaderV2(self.store) as reader:
            ctx = check_run(reader, run_kind="development", store_path=self.store, prereg_path=self.prereg)
            self.assertEqual((ctx.run_kind, ctx.prereg_sha256), ("development", self.digest))
            with self.assertRaises(RefusedRun):   # the holdout stays sealed
                check_run(reader, run_kind="holdout", store_path=self.store, prereg_path=self.prereg)
        with open(self.prereg, "a", encoding="utf-8") as handle:
            handle.write("\nA silent edit.\n")
        with ResearchStoreReaderV2(self.store) as reader:
            with self.assertRaises(RefusedRun):
                check_run(reader, run_kind="development", store_path=self.store, prereg_path=self.prereg)

    def test_unseal_refusals_before_anything_is_written(self):
        code, _, err = self.unseal()
        self.assertEqual((code, "--i-understand-this-is-one-time" in err), (2, True))
        code, _, err = self.unseal("--i-understand-this-is-one-time", digest="abc")
        self.assertEqual(code, 2)
        code, _, err = self.unseal("--i-understand-this-is-one-time")
        self.assertEqual(code, 2)
        self.assertIn("no pre-registration hash is recorded", err)
        self.record("f" * 64)
        code, _, err = self.unseal("--i-understand-this-is-one-time")
        self.assertIn("not the latest", err)
        self.record()
        with open(self.prereg, "a", encoding="utf-8") as handle:
            handle.write("\nedited\n")
        code, _, err = self.unseal("--i-understand-this-is-one-time")
        self.assertEqual(code, 2)
        self.assertIn("does not match", err)
        with ResearchStoreReaderV2(self.store) as reader:
            self.assertEqual(reader.unseal_count(), 0)

    def test_one_unseal_per_hash(self):
        self.record()
        code, out, _ = self.unseal("--i-understand-this-is-one-time")
        self.assertEqual(code, 0)
        self.assertIn("ONE-TIME", out)
        self.assertIn("UNSEALED", out)
        self.assertNotIn(self.digest, out)   # only a short prefix is printed
        code, _, err = self.unseal("--i-understand-this-is-one-time")
        self.assertEqual(code, 2)
        self.assertIn("already unsealed", err)
        with ResearchStoreReaderV2(self.store) as reader:
            self.assertEqual(reader.unseal_count(), 1)
            ctx = check_run(reader, run_kind="holdout", store_path=self.store, prereg_path=self.prereg)
        self.assertEqual((ctx.first_date, ctx.last_date), (holdout.HOLDOUT_START.isoformat(),
                                                           holdout.HOLDOUT_END.isoformat()))

    def test_the_scripts_hash_only_the_committed_path(self):
        # B3 review F3: no option names another file; the hash ignores CRLF vs LF (one hash per text).
        other = self.tmp.join("other.md")
        with open(other, "w", encoding="utf-8") as handle:
            handle.write("any other document\n")
        with self.assertRaises(SystemExit):
            run_script(research_unseal_holdout, ["--store", self.store, "--prereg-sha256", self.digest,
                                                 "--prereg-file", other, "--i-understand-this-is-one-time"])
        with open(self.prereg, "rb") as handle:
            data = handle.read()
        crlf = self.tmp.join("crlf.md")
        with open(crlf, "wb") as handle:
            handle.write(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(current_prereg_sha256(crlf), self.digest)
        self.assertEqual(prereg_module.prereg_text_sha256(crlf), self.digest)
        self.assertIsNone(prereg_module.prereg_uncommitted())          # not a git working tree: nothing to compare
        os.remove(self.prereg)
        self.assertIn("missing", prereg_module.prereg_uncommitted())

    def test_the_committed_file_check_in_a_git_working_tree(self):
        root = self.tmp.join("repo")
        os.makedirs(os.path.join(root, ".git"))
        with mock.patch.object(prereg_module.subprocess, "run",
                               return_value=mock.Mock(returncode=0, stdout=" M " + PREREG_RELPATH + "\n")) as git:
            self.assertIn("uncommitted", prereg_module.prereg_uncommitted(root))
            self.assertIn("--no-optional-locks", git.call_args[0][0])
        with mock.patch.object(prereg_module.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="")):
            self.assertIsNone(prereg_module.prereg_uncommitted(root))
        with mock.patch.object(prereg_module.subprocess, "run", side_effect=OSError("no git")):
            self.assertIn("not available", prereg_module.prereg_uncommitted(root))
        self.record()
        with mock.patch.object(prereg_module.subprocess, "run",
                               return_value=mock.Mock(returncode=0, stdout="?? x\n")):
            code, _, err = self.unseal("--i-understand-this-is-one-time")
        self.assertEqual(code, 2)
        self.assertIn("uncommitted", err)

    def test_a_sample_run_never_reads_the_full_store(self):
        from src.research_store import location
        with ResearchStoreReaderV2(self.store) as reader:
            with self.assertRaises(RefusedRun):
                check_run(reader, run_kind="sample", store_path=location.full_store_path())


def direction_result(n=400, mean=0.01, p=1e-6, share=0.8, mean_2x=0.008, p_2x=1e-5):
    return {"n": n, "caar": mean + 0.002, "direction": 1,
            "net": {"n": n, "mean": mean, "p": p, "same_sign_year_share": share},
            "net_2x_slippage": {"n": n, "mean": mean_2x, "p": p_2x, "same_sign_year_share": share}}


def backtest(placebo_p=0.01, stress=0.05, label="L", basis="all-prereg-hashes", trials=12, long_short=False,
             short_sign=False):
    from src.research_store.backtest_v2 import EXIT_RULES
    from src.research_store.returns_v2 import ACTION_RULE
    out = {"label": label, "benchmarks": {"placebo": {"p_value": placebo_p, "draws": 1000}},
           "stress_2x_slippage": {"net_return": stress}, "trial_basis": basis, "mode": "strict",
           "spec": {"long_short": long_short, "exits": EXIT_RULES, "actions": ACTION_RULE, "start": "2019-07-01"},
           "metrics": {"deflated_sharpe": {"dsr": 0.9, "trials": trials}}}
    if short_sign:
        out["short_sign"] = {"rule": "short-sign-paper-v1", "variant": "long-short-paper"}
    return out


def study_of(summaries):
    """A strict development event-study output around `summaries` (the gate checks its inputs first, review F9)."""
    from src.research_store.returns_v2 import ACTION_RULE
    return {"summaries": list(summaries), "mode": "strict", "period": {"first": "2019-07-01", "last": "2025-11-30"},
            "actions": ACTION_RULE}


class TestStageGate(unittest.TestCase):
    HID = "direction:mna:h5:B"

    def verdict(self, result, bt=None, extra=()):
        summaries = [{"hypothesis_id": self.HID, "result": result}, *extra]
        return stage_gate.evaluate(study_of(summaries), {self.HID: bt} if bt else {}, label="L")

    def hyp(self, verdict, hid=None):
        return next(h for h in verdict["hypotheses"] if h["hypothesis_id"] == (hid or self.HID))

    def test_a_hypothesis_passing_every_criterion(self):
        v = self.verdict(direction_result(), backtest())
        h = self.hyp(v)
        self.assertTrue(h["pass"], h["criteria"])
        self.assertAlmostEqual(h["holm_p"], 20 * 1e-6)   # the other 19 enter with p = 1
        self.assertEqual(v["types"]["mna"], {"pass": True, "passing_hypotheses": [self.HID],
                                             "real_money_tradeable": True})
        self.assertEqual((h["real_money_tradeable"], h["deflated_sharpe"]), (True, 0.9))
        self.assertFalse(v["kill_rule_applies"])

    def test_each_direction_criterion_fails_alone(self):
        cases = {"events": (direction_result(n=299), backtest()),
                 "net_mean_holm": (direction_result(p=0.004), backtest()),       # 0.004 x 20 > 0.05
                 "placebo": (direction_result(), backtest(placebo_p=0.2)),
                 "years_same_sign": (direction_result(share=0.5), backtest()),
                 "slippage_2x": (direction_result(), backtest(stress=-0.01)),
                 "trial_count": (direction_result(), backtest(basis="current-hash"))}
        for name, (result, bt) in cases.items():
            with self.subTest(name):
                h = self.hyp(self.verdict(result, bt))
                self.assertFalse(h["pass"])
                self.assertEqual([k for k, c in h["criteria"].items() if not c["pass"]], [name])
        h = self.hyp(self.verdict(direction_result(mean=-0.01), backtest()))
        self.assertFalse(h["criteria"]["net_mean_holm"]["pass"])
        self.assertFalse(self.hyp(self.verdict(direction_result(), None))["criteria"]["placebo"]["pass"])

    def test_v2_owner_decisions(self):
        """M10A2 `stage-gate-e11-v2`: Q-M10A-9, Q-M10A-11, Q-M10A-16 (owner-approved 2026-12-15)."""
        self.assertEqual((stage_gate.GATE_VERSION, stage_gate.SUPERSEDES), ("stage-gate-e11-v2", "stage-gate-e11-v1"))
        short = dict(direction_result(), direction=-1)
        h = self.hyp(self.verdict(short, backtest()))                     # long-only backtest of a short sign
        self.assertEqual([k for k, c in h["criteria"].items() if not c["pass"]], ["short_sign_paper_variant"])
        v = self.verdict(short, backtest(long_short=True, short_sign=True))
        h = self.hyp(v)
        self.assertTrue(h["pass"], h["criteria"])
        self.assertEqual((h["real_money_tradeable"], h["flag"]), (False, stage_gate.NOT_TRADEABLE))
        self.assertFalse(v["types"]["mna"]["real_money_tradeable"])
        self.assertIn("margin account", v["types"]["mna"]["flag"])
        self.assertIn("margin account", stage_gate.to_markdown(v))
        for bt in (backtest(trials=0), backtest(basis=None)):
            self.assertFalse(self.hyp(self.verdict(direction_result(), bt))["criteria"]["trial_count"]["pass"])
        sample = stage_gate.evaluate(study_of([{"hypothesis_id": self.HID, "result": direction_result()}]),
                                     {self.HID: backtest(label=SAMPLE_LABEL, basis="sample-variants")},
                                     label=SAMPLE_LABEL)
        self.assertTrue(self.hyp(sample)["criteria"]["trial_count"]["pass"])
        vol = {"hypothesis_id": "volatility:earnings:h1:B",
               "result": {"n": 299, "n_predicted": 250, "mae_improvement": 0.002, "p": 1e-5}}
        h = self.hyp(self.verdict(direction_result(p=0.5), backtest(), extra=[vol]), "volatility:earnings:h1:B")
        self.assertEqual([k for k, c in h["criteria"].items() if not c["pass"]], ["events"])

    def test_volatility_and_the_kill_rule(self):
        vol = {"hypothesis_id": "volatility:earnings:h1:B",
               "result": {"n": 900, "n_predicted": 700, "mae_improvement": 0.002, "p": 1e-5}}
        v = self.verdict(direction_result(p=0.5), backtest(), extra=[vol])
        self.assertTrue(self.hyp(v, "volatility:earnings:h1:B")["pass"])
        self.assertEqual(v["types"]["earnings"]["pass"], True)
        self.assertFalse(v["kill_rule_applies"])
        none = stage_gate.evaluate(study_of([]), {}, label=SAMPLE_LABEL)
        self.assertTrue(none["kill_rule_applies"])
        self.assertEqual(none["kill_rule"], stage_gate.KILL_RULE)
        self.assertTrue(all("not-evaluated" in h["criteria"]["evaluated"]["reason"] for h in none["hypotheses"]))
        self.assertIn("E12 KILL RULE", stage_gate.to_markdown(none))

    def test_secondary_results_never_enter_the_gate(self):
        secondary = [{"hypothesis_id": "direction:mna:h5:A", "result": direction_result()},
                     {"hypothesis_id": "direction:mna:merger-target:h5:B", "result": direction_result()}]
        v = stage_gate.evaluate(study_of(secondary), {"direction:mna:h5:A": backtest()}, label="L")
        self.assertTrue(v["kill_rule_applies"])

    def test_script_writes_a_local_report_and_prints_the_kill_rule(self):
        tmp = TempDir()
        try:
            study = tmp.join("es.json")
            with open(study, "w", encoding="utf-8") as handle:
                json.dump({"label": SAMPLE_LABEL, "summaries": [], "mode": "strict",       # M10A2 G1: family and
                           "period": {"first": "2016-01-01", "last": "2025-11-30"},             # period are required
                           "actions": "action-subject-v1"}, handle)                            # review F3
            out_dir = tmp.join("reports")
            code, out, _ = run_script(research_stage_gate, ["--event-study", study, "--out", out_dir])
            self.assertEqual(code, 0)
            self.assertIn(SAMPLE_LABEL, out)
            self.assertIn("E12 KILL RULE", out)
            self.assertEqual(sorted(os.path.splitext(n)[1] for n in os.listdir(out_dir)), [".json", ".md"])
            bts = tmp.join("bt.json")
            with open(bts, "w", encoding="utf-8") as handle:
                json.dump({self.HID: backtest(label="DEVELOPMENT")}, handle)
            code, _, err = run_script(research_stage_gate, ["--event-study", study, "--backtests", bts,
                                                            "--out", out_dir])
            self.assertEqual(code, 2)
            self.assertIn("different", err)
            code, _, err = run_script(research_stage_gate, ["--event-study", study, "--out",
                                                            os.path.join(str(repo_root()), "docs")])
            self.assertEqual(code, 2)
            self.assertIn("git working tree", err)
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
