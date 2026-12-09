"""
tests/safety/test_m08_run_health_summary.py
---------------------------------------------
M08 (A8): `scripts/run_health_summary.py` prints a public-safe run summary.

  * it reads only the run's own files (publication state, data-health JSON,
    the regenerated page) and the step outcomes, and prints only allowlisted,
    validated fields;
  * injected forbidden content -- tickers / instruments tied to signals, prices,
    returns, metric and feature values, a protected label in a model id, an
    e-mail address, a token-like secret, an absolute user path, a full hash --
    never reaches the output;
  * a missing or malformed input prints "n/a"; a page older than the run is
    ignored; the script always exits 0;
  * the two workflow steps are report-only (`if: always()`,
    `continue-on-error: true`), sit just before the failure alert, and receive
    no secret.

All inputs are synthetic, written to a temporary directory.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

SCRIPT = os.path.join(ROOT, "scripts", "run_health_summary.py")
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")

PARENT = "a" * 64
CHILD = "b1c2d3e4f5a6" + "0" * 52
LEDGER = "c" * 40
START = "2026-12-06T02:00:05.000000+00:00"
NOW = datetime(2026, 12, 6, 4, 40, tzinfo=timezone.utc)

#: A synthetic absolute user path, built in parts so no source file holds one literally.
USER_PATH = "C:" + "\\" + "Users" + "\\" + "someone"
#: Content that must never appear in the summary (all synthetic).
FORBIDDEN = ["ZZQT", "inst-zzqt-1", "123.4567", "0.0425", "0.987654", "feature_value_77.5",
             "d20.return", "alerts.bot@example.com", "ghp_" + "x" * 24, USER_PATH,
             "/home/runner/work", PARENT, LEDGER, "testonlypassword", "outputs-secret-value"]
#: The child digest appears only inside the published asset's name (a public release asset).


def _module():
    spec = importlib.util.spec_from_file_location("m08_run_health_summary", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _steps_json(publish="success", **extra):
    steps = {"plan": {"outputs": {"prices": "true", "train": "true", "leak": "outputs-secret-value"},
                      "outcome": "success", "conclusion": "success"},
             "verify_durability": {"outcome": "success"}, "s01": {"outcome": "success"},
             "s02": {"outcome": "success"}, "s03": {"outcome": "failure"}, "s04": {"outcome": "success"},
             "s09": {"outcome": "skipped"}, "s16": {"outcome": "success"},
             "data_health": {"outcome": "success"}, "publish": {"outcome": publish},
             "unknown_step": {"outcome": "success"}}
    steps.update(extra)
    return json.dumps(steps)


def _env(publish="success", **overrides):
    env = {"GITHUB_EVENT_NAME": "schedule", "EVENT_SCHEDULE": "0 2 * * 0",
           "GITHUB_WORKFLOW_REF": "someone/MarketLens/.github/workflows/pipeline.yml@refs/heads/main",
           "STEPS_JSON": _steps_json(publish), "JOB_STATUS": "failure",
           "SMTP_PASSWORD": "testonlypassword", "ALERT_EMAIL_TO": "alerts.bot@example.com"}
    env.update(overrides)
    return env


def _state(sha=CHILD, asset=None):
    return {"schema": "db-publication-state-v1", "ledger_commit": LEDGER, "pointer_entry_hash": "e" * 64,
            "sha256": sha, "asset": asset or f"marketlens-{sha}.db", "downloaded_at": START, "pending": []}


def _health():
    return {"report_version": "data-health-v3", "generated_at": "2026-12-06T04:30:00+00:00",
            "database": "/home/runner/work/_temp/marketlens-ci/marketlens_ci.db",
            "errors": ["open_vintages"],
            "sections": {
                "orphans": {"signals_x": {"status": "ok", "dangling_rows": 3, "sample": ["inst-zzqt-1"]},
                            "preds_x": {"status": "ok", "dangling_rows": 4, "sample": ["ZZQT"]},
                            "gone": {"status": "absent", "missing": "table gone"}},
                "price_coverage": {"status": "ok", "instruments_with_gaps": 2,
                                   "gaps": [{"instrument_id": "inst-zzqt-1", "worst_calendar_days": 123.4567}]},
                "open_vintages": {"status": "error", "detail": "x"},
                "failed_fetches": {"prices": {"groups": 5, "rows": [{"instrument_id": "ZZQT"}]},
                                   "news": {"failing_sources": 1,
                                            "rows": [{"last_error": "mail alerts.bot@example.com " + USER_PATH}]}},
                "ingestion_time": {"status": "ok", "events": 900, "null_ingestion_time": 0},
                "duplicate_contradictions": {"duplicate_groups": "7"},           # a string is not a count
                "review_cases": {"open": True},                                  # a bool is not a count
                "pending_outcomes": {"pending": 12},
                "unknown_attributions": {"unknown_on_non_settled": 6},
                "unique_index_readiness": {"indexes": [
                    {"name": "uq_signals_identity_hash", "state": "ready", "examples": [["ZZQT"]]},
                    {"name": "uq_predictions_current_model_observation", "state": "duplicates",
                     "duplicate_groups": 2, "examples": [["inst-zzqt-1", "0.0425"]]},
                    {"name": "bad name; rm", "state": "ready"}]},
                "articles": {"canonical_articles": {"total": 48955, "by_source": [{"source": "ZZQT"}]},
                             "refusals": {"total": 9}},
            }}


def _page(generated_at="2026-12-06T04:20:00+00:00", models=None):
    models = models if models is not None else [
        ["ridge_ret:v3@tm-0001", "d5.return", 900, 40, 0, 0, '{"mae": 0.987654}', "candidate"],
        ["ridge_ret:v3@d20.return", "d20.return", 900, 40, 0, 0, "{}", "candidate"],
        ["gbm_up:v1@tm-0002", "d5.up", 900, 40, 0, 1, "{}", "active"],
        ["bad id with spaces", "x", 1, 1, 0, None, "{}", "candidate"],
    ]
    data = {"meta": {"generated_at": generated_at, "protection": {"withheld_items": 4}},
            "signals": {"available": True, "total": 50, "by_status": [["active", 17], ["expired", 33]],
                        "recent": [["sig-1", "inst-zzqt-1", "long", "active", 0.9, 0.8, 0.0425, START, "ZZ Co",
                                    "ZZQT", "candidate"]]},
            "models": {"available": True, "models": models, "predictions": 1234,
                       "verdicts": ["EXPERIMENTAL \u2014 does not beat naive baselines",
                                    "EXPERIMENTAL \u2014 does not beat naive baselines",
                                    "beats naive baselines (promoted)",
                                    "EXPERIMENTAL \u2014 not evaluated against baselines"][:len(models)]},
            "market_data": {"ZZQT": {"price": 123.4567}},
            "research": {"features": [{"name": "momentum", "value": "feature_value_77.5"}]}}
    return "<html><body>\n<script>\nvar D = " + json.dumps(data) + ";\n</script>\n</body></html>\n"


class _Fixture(unittest.TestCase):
    def setUp(self):
        self.mod = _module()
        self.dir = tempfile.mkdtemp(prefix="m08_a8_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.page = os.path.join(self.dir, "page", "index.html")
        os.makedirs(os.path.dirname(self.page))

    def write(self, rel, content):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content if isinstance(content, str) else json.dumps(content))
        return path

    def full(self, state=None):
        self.write("db-publication-state.json", state or _state())
        self.write("data-health/data_health_20261206T043000Z.json", _health())
        self.write("data-health/data_health_20261205T000000Z.json", {"sections": {}})   # older: ignored
        self.write("page/index.html", _page())

    def run_main(self, env, argv=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.mod.main(argv if argv is not None else ["--from-dir", self.dir, "--page", self.page],
                                 env=env)
        return code, out.getvalue()

    def assert_public_safe(self, text):
        for item in FORBIDDEN:
            self.assertNotIn(item, text)
        from src.safety.public_exposure import never_hits
        self.assertEqual(never_hits(text.replace(self.mod.SUMMARY_VERSION, "")), [])


class TestFullRun(_Fixture):
    def test_a_published_pipeline_run(self):
        self.full()
        code, text = self.run_main(_env())
        self.assertEqual(code, 0)
        self.assert_public_safe(text)
        self.assertIn("## Run health summary (run-health-summary-v1)", text)
        self.assertIn("| Workflow | `pipeline.yml` |", text)
        self.assertIn("| Run type | scheduled full run (with the price cache) |", text)
        self.assertIn("| Plan | prices: true, train: true |", text)
        self.assertIn("| UTC start (database downloaded) | 2026-12-06 02:00:05 UTC |", text)
        self.assertIn("| Job status so far | failure |", text)
        self.assertIn("| 2 Populate events | success |", text)
        self.assertIn("| 3 Fuse events | failure |", text)
        self.assertIn("| 9 Predict (EXPERIMENTAL) | skipped |", text)
        self.assertNotIn("unknown_step", text)
        # ledger: the state holds the new pointer after a successful publish
        self.assertIn(f"| Child pointer (sha256 prefix) | {CHILD[:12]} |", text)
        self.assertIn(f"| Published asset | marketlens-{CHILD}.db |", text)
        self.assertIn("| Parent pointer (sha256 prefix) | n/a (in the publish step log", text)
        self.assertIn(f"| Ledger commit at the end (prefix) | {LEDGER[:12]} |", text)
        # per-run counts that no file records
        self.assertIn("| Events deleted / preserved (stage 2) | n/a (printed only in the stage 2 log", text)
        self.assertIn("| Feature revisions recorded (stage 7) | n/a", text)
        self.assertIn("| Predictions written this run (stage 9, EXPERIMENTAL) | n/a", text)
        # page counts and verdicts
        self.assertIn("| Active signals (all time, from the regenerated page) | 17 |", text)
        self.assertIn("| Predictions stored (all time, EXPERIMENTAL) | 1,234 |", text)
        self.assertIn("| Items withheld from the page by the exposure rule | 4 |", text)
        self.assertIn("| `ridge_ret:v3@tm-0001` | EXPERIMENTAL \u2014 does not beat naive baselines |", text)
        self.assertIn("| `gbm_up:v1@tm-0002` | beats naive baselines (promoted) |", text)
        self.assertIn("| `[unrecognised id]` | EXPERIMENTAL \u2014 not evaluated against baselines |", text)
        self.assertIn("[withheld: protected content]", text)            # the protected model id line
        # data health
        self.assertIn("| Orphan rows, all relations checked | 7 |", text)
        self.assertIn("| Relations checked | 2 |", text)
        self.assertIn("| Instruments with daily-price gaps | 2 |", text)
        self.assertIn("| Open price vintages | n/a |", text)
        self.assertIn("| Failed price-fetch groups | 5 |", text)
        self.assertIn("| Duplicate contradiction groups | n/a |", text)
        self.assertIn("| Open fusion review cases | n/a |", text)
        self.assertIn("| Canonical articles | 48,955 |", text)
        self.assertIn("| Unique index `uq_signals_identity_hash` | ready |", text)
        self.assertIn("| Unique index `uq_predictions_current_model_observation` | duplicates (2 duplicate groups) |",
                      text)
        self.assertNotIn("bad name", text)
        self.assertIn("| Report sections in error | 1 |", text)

    def test_the_published_asset_is_named_but_no_full_hash_is_printed(self):
        self.full()
        _, text = self.run_main(_env())
        line = next(x for x in text.splitlines() if x.startswith("| Published asset |"))
        # the asset name carries the full digest by design; it is printed as published (64-hex is not a secret),
        # but no OTHER line carries a full hash
        self.assertIn("marketlens-", line)
        rest = text.replace(line, "")
        self.assertNotRegex(rest, r"[0-9a-f]{40}")

    def test_an_encrypted_v2_asset_is_named_like_a_v1_asset(self):
        # M09 (A8): from the first db-publication-v2 publish the state names `marketlens-<sha>.db.enc`.
        self.full(state=_state(asset=f"marketlens-{CHILD}.db.enc"))
        _, text = self.run_main(_env())
        self.assertIn(f"| Published asset | marketlens-{CHILD}.db.enc |", text)
        self.assertIn(f"| Child pointer (sha256 prefix) | {CHILD[:12]} |", text)
        for bad in (f"marketlens-{CHILD}.db.enc.exe", f"marketlens-{CHILD}.enc", f"marketlens-{CHILD}.db.ENC"):
            with self.subTest(bad):
                self.full(state=_state(asset=bad))
                _, text = self.run_main(_env())
                self.assertIn("| Published asset | n/a |", text)

    def test_an_unpublished_run_names_the_parent_only(self):
        self.full(state=_state(sha=PARENT))
        _, text = self.run_main(_env(publish="failure"))
        self.assertIn(f"| Parent pointer (sha256 prefix) | {PARENT[:12]} |", text)
        self.assertIn("| Child pointer (sha256 prefix) | n/a (not published: publish failure) |", text)
        self.assertIn("| Published asset | none published |", text)

    def test_a_daily_run(self):
        self.write("db-publication-state.json", _state())
        self.write("page/index.html", _page())
        env = _env(GITHUB_WORKFLOW_REF="someone/MarketLens/.github/workflows/daily.yml@refs/heads/main",
                   EVENT_SCHEDULE="30 16 * * *",
                   STEPS_JSON=json.dumps({"sync_canonical": {"outcome": "success"}, "publish": {"outcome": "success"}}))
        code, text = self.run_main(env)
        self.assertEqual(code, 0)
        self.assertIn("| Run type | scheduled run (cron `30 16 * * *`) |", text)
        self.assertIn("| Sync canonical news table | success |", text)
        self.assertIn("no data-health report in this run (pipeline.yml only)", text)
        self.assert_public_safe(text)

    def test_a_manual_run(self):
        self.full()
        _, text = self.run_main(_env(GITHUB_EVENT_NAME="workflow_dispatch", EVENT_SCHEDULE=""))
        self.assertIn("| Run type | manual run |", text)


class TestMissingAndMalformed(_Fixture):
    def test_nothing_available(self):
        code, text = self.run_main({})
        self.assertEqual(code, 0)
        self.assertIn("| Workflow | n/a |", text)
        self.assertIn("| UTC start (database downloaded) | n/a |", text)
        self.assertIn("| (no step outcomes) | n/a |", text)
        self.assertIn("| Note | publication state not found |", text)
        self.assertIn("page not found", text)
        self.assert_public_safe(text)

    def test_no_from_dir(self):
        code, text = self.run_main(_env(), argv=["--page", self.page])
        self.assertEqual(code, 0)
        self.assertIn("| Note | no --from-dir |", text)

    def test_a_page_older_than_the_run_is_ignored(self):
        self.full()
        self.write("page/index.html", _page(generated_at="2026-12-05T21:15:00+00:00"))
        _, text = self.run_main(_env())
        self.assertIn("page not regenerated during this run", text)
        self.assertNotIn("tm-0001", text)
        self.assertNotIn("| 1,234 |", text)

    def test_malformed_inputs_print_na(self):
        self.write("db-publication-state.json", "{not json")
        self.write("data-health/data_health_20261206T043000Z.json", ["not", "a", "report"])
        self.write("page/index.html", "<html>var D = {broken;</html>")
        env = _env(STEPS_JSON="[not json", EVENT_SCHEDULE="0 2 * * 0; curl x", GITHUB_EVENT_NAME="sched ule!",
                   GITHUB_WORKFLOW_REF="../../etc/passwd", JOB_STATUS="hacked")
        code, text = self.run_main(env)
        self.assertEqual(code, 0)
        self.assertIn("| Note | publication state not valid JSON |", text)
        self.assertIn("| n/a | data-health report not in the expected format |", text)
        self.assertIn("page data not found", text)
        self.assertIn("| Run type | n/a |", text)
        self.assertIn("| Job status so far | n/a |", text)
        self.assertNotIn("curl", text)
        self.assertNotIn("hacked", text)
        self.assertNotIn("passwd", text)

    def test_invalid_values_are_not_echoed(self):
        self.write("db-publication-state.json", _state(sha="not-a-hash", asset="../../evil.db"))
        steps = json.dumps({"publish": {"outcome": "success"}, "s01": {"outcome": "succeeded; rm -rf /"}})
        _, text = self.run_main(_env(STEPS_JSON=steps))
        self.assertIn("| Child pointer (sha256 prefix) | n/a |", text)
        self.assertIn("| Published asset | n/a |", text)
        self.assertNotIn("evil", text)
        self.assertNotIn("rm -rf", text)

    def test_always_exits_0(self):
        with mock.patch.object(self.mod, "build_summary", side_effect=RuntimeError("boom " + USER_PATH)):
            code, text = self.run_main(_env())
        self.assertEqual(code, 0)
        self.assertIn("could not be built (RuntimeError)", text)
        self.assertNotIn("someone", text)
        code, text = self.run_main(_env(), argv=["--no-such-flag"])
        self.assertEqual(code, 0)
        self.assertIn("invalid arguments", text)

    def test_protected_paths_are_refused_without_being_opened(self):
        target = os.path.join(ROOT, "data", "marketlens.db")
        with mock.patch("builtins.open") as opened, mock.patch("os.path.isfile") as isfile:
            text, note = self.mod._read(target)
        self.assertIsNone(text)
        self.assertEqual(note, "refused (protected path)")
        opened.assert_not_called()
        isfile.assert_not_called()


class TestWorkflowSteps(unittest.TestCase):
    def steps(self, name):
        with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        return [s for job in doc["jobs"].values() for s in job.get("steps", [])]

    def test_one_report_only_step_just_before_the_alert(self):
        for name in ("pipeline.yml", "daily.yml"):
            steps = self.steps(name)
            summary = [s for s in steps if "run_health_summary.py" in (s.get("run") or "")]
            with self.subTest(workflow=name):
                self.assertEqual(len(summary), 1)
                step = summary[0]
                self.assertEqual(step["if"], "always()")
                self.assertIs(step["continue-on-error"], True)
                self.assertEqual(step["run"].strip(),
                                 'python scripts/run_health_summary.py --from-dir "$RUNNER_TEMP" >> "$GITHUB_STEP_SUMMARY"')
                self.assertEqual(step["env"], {"STEPS_JSON": "${{ toJSON(steps) }}", "JOB_STATUS": "${{ job.status }}",
                                               "EVENT_SCHEDULE": "${{ github.event.schedule }}"})
                self.assertNotIn("id", step)
                self.assertEqual(steps[-2], step)
                self.assertEqual(steps[-1]["run"], "python scripts/notify_workflow_failure.py")

    def test_no_other_workflow_runs_it(self):
        for name in sorted(os.listdir(WORKFLOWS)):
            if name in ("pipeline.yml", "daily.yml"):
                continue
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
                self.assertNotIn("run_health_summary", handle.read(), name)


if __name__ == "__main__":
    unittest.main()
