#!/usr/bin/env python3
"""
scripts/run_health_summary.py
-------------------------------
M08 (A8): a short, PUBLIC-SAFE Markdown health summary of one `daily.yml` or
`pipeline.yml` run, written to the run's summary page:

    python scripts/run_health_summary.py --from-dir "$RUNNER_TEMP" >> "$GITHUB_STEP_SUMMARY"

WHAT IT READS -- only files the workflows already produce, plus the step
outcomes GitHub already knows:

  * `<from-dir>/db-publication-state.json` (written by `db_publication.py
    download`, rewritten by a successful `publish`): the ledger pointer hash,
    asset name and the download time;
  * `<from-dir>/data-health/data_health_*.json` (pipeline.yml's read-only
    data-health report): headline COUNTS only;
  * `<from-dir>/run-metrics/<stage>.json` (M09 P15, `run-metrics-v1`): the
    per-run counts of stages 2, 7, 9 and 10, validated as counts;
  * the dashboard page the run regenerated (`--page`, default
    `docs/index.html`): the active-signal count, the stored-prediction count,
    and each model's identity with its verdict against the naive baselines --
    used only when the page was generated during this run;
  * environment: `STEPS_JSON` (`${{ toJSON(steps) }}`: each step's outcome),
    `JOB_STATUS`, `EVENT_SCHEDULE`, and GitHub's own `GITHUB_EVENT_NAME` /
    `GITHUB_WORKFLOW_REF`.

WHAT IT PRINTS -- an explicit allowlist (`FIELDS`): run type, UTC start and
end, stage outcomes, per-run pipeline counts, signal and prediction counts,
model verdicts (EXPERIMENTAL), ledger hash PREFIXES and the asset name, and
data-health headline counts. Every value is validated (a number, a known
outcome word, a hex prefix, an id pattern) before it is printed.

NEVER PRINTED: a ticker or instrument tied to a signal or prediction, a price,
a return, a feature value, a metric value, a protected identifier or value
(protection rule v2), a secret, an account id, an absolute path. As a last
line of defence every output line passes the public-exposure NEVER patterns
(`src/safety/public_exposure.py`); a line that matches is withheld.

A missing or unreadable input, or a field no file records, prints "n/a" with
the reason. The script always exits 0: a summary never changes a run's
outcome (the workflow step is also `continue-on-error: true`).
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

SUMMARY_VERSION = "run-health-summary-v1"
NA = "n/a"
MAX_INPUT_BYTES = 20 * 1024 * 1024
MAX_MODELS = 10
OUTCOMES = ("success", "failure", "cancelled", "skipped")
HASH_PREFIX = 12

#: The allowlist of what the summary may print (documentation and test anchor).
FIELDS = (
    "run_type", "workflow", "utc_start", "utc_end", "job_status", "stage_outcomes",
    "events_deleted", "events_preserved", "feature_revisions",
    "signal_candidates", "signals_created", "signal_duplicates", "signals_suppressed", "signals_active",
    "predictions_written", "predictions_stored",
    "model_identity", "model_verdict",
    "ledger_parent_prefix", "ledger_child_prefix", "published_asset", "ledger_commit_prefix",
    "data_health_counts",
)

#: Step id -> stage label, for the two workflows (any other id is ignored).
STAGES: Tuple[Tuple[str, str], ...] = (
    ("verify_durability", "Verify durability (TD-35 Stage 2)"),
    ("s01", "1 Backfill article entities"), ("s02", "2 Populate events"), ("s03", "3 Fuse events"),
    ("s04", "4 Cache price candles"), ("s05", "5 Build event studies"),
    ("s06", "6 Build research observations"), ("s06b", "6b Point-in-time labels (opt-in)"),
    ("s07", "7 Compute features"), ("s08", "8 Train models"), ("s08b", "8b Train on point-in-time labels (opt-in)"),
    ("s09", "9 Predict (EXPERIMENTAL)"), ("s10", "10 Generate signals"), ("s11", "11 Measure outcomes"),
    ("s11b", "11b Outcomes, method v2 (opt-in)"), ("s12", "12 Attribute errors"),
    ("s13", "13 Build trading memory"), ("s14", "14 Propose experiments (drafts)"),
    ("s15", "15 Observe and triage research questions"), ("s16", "16 Rebuild dashboard"),
    ("sync_canonical", "Sync canonical news table"),
    ("data_health", "Data-health report (report-only)"), ("monitoring", "Model monitoring report (report-only)"),
    ("publish", "Publish database (compare-and-swap)"), ("commit_dashboard", "Commit the rebuilt dashboard"),
)

#: Per-run counts. Until M09 the stage scripts printed them to their step log only. Since M09
#: (P15, `run-metrics-v1`) stages 2, 7, 9 and 10 also write them, counts only, to
#: `<from-dir>/run-metrics/<stage>.json` (`src/pipeline/run_metrics.py`). A stage that did not
#: run, or recorded nothing, still prints n/a with the reason.
STAGE_METRICS = (
    ("Events deleted / preserved (stage 2)", "s02", "stage 2 log"),
    ("Feature revisions recorded (stage 7)", "s07", "stage 7 log"),
    ("Signal candidates / created / duplicates / suppressed (stage 10)", "s10", "stage 10 log"),
    ("Predictions written this run (stage 9, EXPERIMENTAL)", "s09", "stage 9 log"),
)

PIPELINE_SCHEDULES = {"0 2 * * 0": "scheduled full run (with the price cache)",
                      "0 2 * * 3": "scheduled refresh (no price cache)"}

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
#: v1 plaintext asset, or (M09 A8) the db-publication-v2 encrypted asset `.db.enc`.
_ASSET = re.compile(r"^marketlens-[0-9a-f]{64}\.db(?:\.enc)?$")
_CRON = re.compile(r"^[0-9*/,\- ]{1,40}$")
_WORKFLOW_FILE = re.compile(r"\.github/workflows/([A-Za-z0-9_.\-]{1,80}\.ya?ml)(?:@|$)")
_MODEL_ID = re.compile(r"^[A-Za-z0-9._:@+\-]{1,120}$")
_NAME = re.compile(r"^[a-z0-9_]{1,80}$")


# ----------------------------------------------------------------- helpers

def _count(value: Any) -> str:
    """A non-negative integer as text, else n/a (a bool, float or string is never a count here)."""
    return f"{value:,}" if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else NA


def _parse_utc(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _fmt_utc(moment: Optional[datetime]) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S UTC") if moment else NA


def _protected(path: str) -> bool:
    from src.safety.protected_paths import is_protected
    try:
        return is_protected(path)
    except Exception:  # noqa: BLE001 -- unknown means refused
        return True


def _read(path: str) -> Tuple[Optional[str], str]:
    """(text, note). Refuses protected paths and oversized files; never raises."""
    if _protected(path):
        return None, "refused (protected path)"
    try:
        if not os.path.isfile(path):
            return None, "not found"
        if os.path.getsize(path) > MAX_INPUT_BYTES:
            return None, "too large"
        with open(path, encoding="utf-8") as handle:
            return handle.read(), "read"
    except (OSError, UnicodeDecodeError):
        return None, "unreadable"


def _read_json(path: str) -> Tuple[Optional[Any], str]:
    text, note = _read(path)
    if text is None:
        return None, note
    try:
        return json.loads(text), "read"
    except ValueError:
        return None, "not valid JSON"


def _latest(pattern: str) -> Optional[str]:
    matches = sorted(glob.glob(pattern))
    return matches[-1] if matches else None


def _get(node: Any, *keys: Any) -> Any:
    for key in keys:
        if isinstance(node, dict):
            node = node.get(key)
        elif isinstance(node, list) and isinstance(key, int) and -len(node) <= key < len(node):
            node = node[key]
        else:
            return None
    return node


# ----------------------------------------------------------------- inputs

def run_context(env: Mapping[str, str]) -> Dict[str, Any]:
    workflow = None
    match = _WORKFLOW_FILE.search(env.get("GITHUB_WORKFLOW_REF") or "")
    if match:
        workflow = match.group(1)
    event = env.get("GITHUB_EVENT_NAME") or ""
    cron = (env.get("EVENT_SCHEDULE") or "").strip()
    cron = cron if _CRON.match(cron) else ""
    try:
        steps = json.loads(env.get("STEPS_JSON") or "{}")
    except ValueError:
        steps = {}
    steps = steps if isinstance(steps, dict) else {}
    outcomes = {}
    for step_id, _label in STAGES:
        outcome = _get(steps, step_id, "outcome")
        if outcome in OUTCOMES:
            outcomes[step_id] = outcome
    plan = {}
    for key in ("prices", "train"):
        value = _get(steps, "plan", "outputs", key)
        if value in ("true", "false"):
            plan[key] = value
    if event == "schedule":
        run_type = PIPELINE_SCHEDULES.get(cron) if workflow == "pipeline.yml" else None
        run_type = run_type or ("scheduled run" + (f" (cron `{cron}`)" if cron else ""))
    elif event == "workflow_dispatch":
        run_type = "manual run"
    else:
        run_type = NA if not event or not _NAME.match(event) else f"{event} run"
    job_status = env.get("JOB_STATUS") if env.get("JOB_STATUS") in OUTCOMES else NA
    return {"workflow": workflow or NA, "run_type": run_type, "outcomes": outcomes, "plan": plan,
            "job_status": job_status}


def ledger_facts(from_dir: Optional[str], outcomes: Mapping[str, str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"start": None, "parent": NA, "child": NA, "asset": NA, "commit": NA, "note": ""}
    if not from_dir:
        out["note"] = "no --from-dir"
        return out
    state, note = _read_json(os.path.join(from_dir, "db-publication-state.json"))
    if not isinstance(state, dict):
        out["note"] = f"publication state {note}"
        return out
    out["start"] = _parse_utc(state.get("downloaded_at"))
    sha = state.get("sha256") if isinstance(state.get("sha256"), str) and _HEX64.match(state["sha256"]) else None
    asset = state.get("asset") if isinstance(state.get("asset"), str) and _ASSET.match(state["asset"]) else None
    commit = state.get("ledger_commit")
    out["commit"] = commit[:HASH_PREFIX] if isinstance(commit, str) and _HEX40.match(commit) else NA
    publish = outcomes.get("publish")
    if publish == "success":
        # A successful publish rewrites the state with the NEW pointer (or leaves it
        # unchanged when the database did not change); the parent is in the step log.
        out["child"] = sha[:HASH_PREFIX] if sha else NA
        out["asset"] = asset or NA
        out["parent"] = f"{NA} (in the publish step log; the state file keeps only the new pointer)"
    else:
        out["parent"] = sha[:HASH_PREFIX] if sha else NA
        out["child"] = f"{NA} (not published: publish {publish or 'not run'})"
        out["asset"] = "none published"
    return out


def data_health_counts(from_dir: Optional[str]) -> Tuple[List[Tuple[str, str]], str]:
    if not from_dir:
        return [], "no --from-dir"
    path = _latest(os.path.join(glob.escape(from_dir), "data-health", "data_health_*.json"))
    if not path:
        return [], "no data-health report in this run (pipeline.yml only)"
    report, note = _read_json(path)
    if not isinstance(report, dict) or not isinstance(report.get("sections"), dict):
        return [], f"data-health report {note if report is None else 'not in the expected format'}"
    s = report["sections"]
    orphans = s.get("orphans") if isinstance(s.get("orphans"), dict) else {}
    relations = [v for v in orphans.values() if isinstance(v, dict) and v.get("status") == "ok"]
    dangling = [v.get("dangling_rows") for v in relations]
    rows = [
        ("Orphan rows, all relations checked", _count(sum(dangling)) if dangling and all(
            isinstance(x, int) and not isinstance(x, bool) for x in dangling) else NA),
        ("Relations checked", _count(len(relations)) if orphans else NA),
        ("Instruments with daily-price gaps", _count(_get(s, "price_coverage", "instruments_with_gaps"))),
        ("Open price vintages", _count(_get(s, "open_vintages", "open"))),
        ("Failed price-fetch groups", _count(_get(s, "failed_fetches", "prices", "groups"))),
        ("Failing news sources", _count(_get(s, "failed_fetches", "news", "failing_sources"))),
        ("Events without ingestion_time", _count(_get(s, "ingestion_time", "null_ingestion_time"))),
        ("Duplicate contradiction groups", _count(_get(s, "duplicate_contradictions", "duplicate_groups"))),
        ("Open fusion review cases", _count(_get(s, "review_cases", "open"))),
        ("PENDING outcomes", _count(_get(s, "pending_outcomes", "pending"))),
        ("UNKNOWN attributions on non-settled outcomes",
         _count(_get(s, "unknown_attributions", "unknown_on_non_settled"))),
        ("Canonical articles", _count(_get(s, "articles", "canonical_articles", "total"))),
        ("URL-less article refusals", _count(_get(s, "articles", "refusals", "total"))),
    ]
    for item in _get(s, "unique_index_readiness", "indexes") or []:
        name, state = _get(item, "name"), _get(item, "state")
        if isinstance(name, str) and _NAME.match(name) and isinstance(state, str) and _NAME.match(state):
            extra = f" ({_count(_get(item, 'duplicate_groups'))} duplicate groups)" if state == "duplicates" else ""
            rows.append((f"Unique index `{name}`", state + extra))
    errors = report.get("errors")
    rows.append(("Report sections in error", _count(len(errors)) if isinstance(errors, list) else NA))
    return rows, "read"


def stage_metric_rows(from_dir: Optional[str]) -> List[Tuple[str, str]]:
    """(label, value) per STAGE_METRICS row: the counts joined by " / ", or n/a with the reason."""
    from src.pipeline.run_metrics import STAGE_COUNTS, read_stage_counts
    rows = []
    for label, stage, log in STAGE_METRICS:
        counts, note = read_stage_counts(from_dir, stage)
        if counts is None:
            rows.append((label, f"{NA} (printed only in the {log}; {note})"))
        else:
            rows.append((label, " / ".join(_count(counts[name]) for name in STAGE_COUNTS[stage])))
    return rows


def page_facts(page: Optional[str], start: Optional[datetime]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"note": "", "active": NA, "predictions": NA, "models": [], "withheld": NA}
    if not page:
        out["note"] = "no page"
        return out
    text, note = _read(page)
    if text is None:
        out["note"] = f"page {note}"
        return out
    from src.safety.public_exposure import DATA_LINE
    data = None
    for line in text.splitlines():
        match = DATA_LINE.match(line)
        if match:
            try:
                data = json.loads(match.group(1))
            except ValueError:
                data = None
            break
    if not isinstance(data, dict):
        out["note"] = "page data not found"
        return out
    generated = _parse_utc(_get(data, "meta", "generated_at"))
    if start is None or generated is None or generated < start:
        out["note"] = "page not regenerated during this run"
        return out
    for row in _get(data, "signals", "by_status") or []:
        if isinstance(row, list) and len(row) == 2 and row[0] == "active":
            out["active"] = _count(row[1])
    if out["active"] == NA and _get(data, "signals", "available") is True:
        out["active"] = "0"
    out["predictions"] = _count(_get(data, "models", "predictions"))
    out["withheld"] = _count(_get(data, "meta", "protection", "withheld_items"))
    models = _get(data, "models", "models") or []
    verdicts = _get(data, "models", "verdicts") or []
    for index, row in enumerate(models[:MAX_MODELS] if isinstance(models, list) else []):
        identity = _get(row, 0)
        verdict = _get(verdicts, index)
        if not (isinstance(identity, str) and _MODEL_ID.match(identity)):
            identity = "[unrecognised id]"
        if not (isinstance(verdict, str) and len(verdict) <= 80
                and re.match(r"^[A-Za-z —(),.-]+$", verdict)):
            verdict = NA
        out["models"].append((identity, verdict))
    out["note"] = "read"
    return out


# ----------------------------------------------------------------- output

def build_summary(from_dir: Optional[str], page: Optional[str], env: Mapping[str, str],
                  now: Optional[datetime] = None) -> str:
    now = now or datetime.now(timezone.utc)
    ctx = run_context(env)
    ledger = ledger_facts(from_dir, ctx["outcomes"])
    health, health_note = data_health_counts(from_dir)
    pf = page_facts(page, ledger["start"])
    lines = [f"## Run health summary ({SUMMARY_VERSION})", "",
             "Public-safe: counts, outcomes and hash prefixes only. Predictions and signals are "
             "**EXPERIMENTAL** research output, not advice.", "",
             "| Run | |", "|---|---|",
             f"| Workflow | `{ctx['workflow']}` |" if ctx["workflow"] != NA else f"| Workflow | {NA} |",
             f"| Run type | {ctx['run_type']} |"]
    if ctx["plan"]:
        lines.append("| Plan | " + ", ".join(f"{k}: {v}" for k, v in sorted(ctx["plan"].items())) + " |")
    lines += [f"| UTC start (database downloaded) | {_fmt_utc(ledger['start'])} |",
              f"| UTC end (this summary) | {_fmt_utc(now)} |",
              f"| Job status so far | {ctx['job_status']} |", ""]

    lines += ["| Stage | Outcome |", "|---|---|"]
    shown = [(label, ctx["outcomes"][sid]) for sid, label in STAGES if sid in ctx["outcomes"]]
    lines += [f"| {label} | {outcome} |" for label, outcome in shown] or [f"| (no step outcomes) | {NA} |"]
    lines.append("")

    lines += ["| Pipeline counts | |", "|---|---|"]
    lines += [f"| {label} | {value} |" for label, value in stage_metric_rows(from_dir)]
    page_note = "" if pf["note"] == "read" else f" ({pf['note']})"
    lines += [f"| Active signals (all time, from the regenerated page) | {pf['active']}{page_note} |",
              f"| Predictions stored (all time, EXPERIMENTAL) | {pf['predictions']}{page_note} |",
              f"| Items withheld from the page by the exposure rule | {pf['withheld']}{page_note} |", ""]

    lines += ["| Model (EXPERIMENTAL unless promoted) | Verdict vs naive baselines |", "|---|---|"]
    if pf["models"]:
        lines += [f"| `{identity}` | {verdict} |" for identity, verdict in pf["models"]]
    else:
        lines.append(f"| {NA}{page_note} | {NA} |")
    lines.append("")

    lines += ["| Ledger | |", "|---|---|",
              f"| Parent pointer (sha256 prefix) | {ledger['parent']} |",
              f"| Child pointer (sha256 prefix) | {ledger['child']} |",
              f"| Published asset | {ledger['asset']} |",
              f"| Ledger commit at the end (prefix) | {ledger['commit']} |"]
    if ledger["note"]:
        lines.append(f"| Note | {ledger['note']} |")
    lines.append("")

    lines += ["| Data health (headline counts) | |", "|---|---|"]
    lines += [f"| {label} | {value} |" for label, value in health] or [f"| {NA} | {health_note} |"]
    lines.append("")
    return "\n".join(_public_safe(lines)) + "\n"


def _public_safe(lines: List[str]) -> List[str]:
    """Last line of defence: any line matching a NEVER pattern is withheld whole."""
    from src.safety.public_exposure import WITHHELD, never_hits
    return [WITHHELD if never_hits(line) else line for line in lines]


def main(argv: Optional[List[str]] = None, env: Optional[Mapping[str, str]] = None) -> int:
    try:
        parser = argparse.ArgumentParser(description="Public-safe run health summary (Markdown on stdout).")
        parser.add_argument("--from-dir", default=None,
                            help="the run's report directory (in a workflow: $RUNNER_TEMP)")
        parser.add_argument("--page", default=os.path.join(REPO_ROOT, "docs", "index.html"),
                            help="the dashboard page this run regenerated (default docs/index.html)")
        args = parser.parse_args(argv)
        sys.stdout.write(build_summary(args.from_dir, args.page, os.environ if env is None else env))
    except SystemExit:
        sys.stdout.write(f"## Run health summary ({SUMMARY_VERSION})\n\n{NA}: invalid arguments.\n")
    except Exception as exc:  # noqa: BLE001 -- a summary must never change a run's outcome
        sys.stdout.write(f"## Run health summary ({SUMMARY_VERSION})\n\n{NA}: the summary could not be "
                         f"built ({type(exc).__name__}).\n")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M09 A9.5 (F11): printed output only
    with public_stage_output():
        sys.exit(main())
