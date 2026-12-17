"""
scripts/research_stage_gate.py
------------------------------
M10A A8 (E11, E12): evaluate the Stage B stop gate (`stage-gate-e11-v2` since M10A2) from the LOCAL outputs
of `event-study-v2` and `backtest-v2` (JSON files written by scripts/research_engines.py) and
write a local verdict report (Markdown + JSON) to `_research_store\\reports\\` (or --out).
OWNER-RUN ONLY: no workflow runs it; the verdict is never published or committed (E13).

    python scripts/research_stage_gate.py --event-study ES.json [--backtests BT.json] [--out DIR]

* The primary families (direction, volatility: 5 types x 4 horizons each, entry B) are fixed by
  the pre-registration; Holm runs over the whole family (a missing result counts as p = 1).
* Every criterion is reported with pass/fail and its reason.
* When no type passes, the E12 kill rule is printed.
* M10A2 (v2): volatility needs >= 300 events too; a short-sign direction hypothesis needs the long/short paper
  backtest and is flagged not tradeable with real money; every backtest must state the conservative
  deflated-Sharpe trial basis (every pre-registration hash).
* The label of the inputs (e.g. `SAMPLE: NOT EVIDENCE`) is carried into the verdict; inputs with
  different labels are refused.
* G1 addendum item 3 (owner-approved 2026-12-16): inputs that do not state their universe family and period, inputs
  of different families, and every `static-reference` input (its months before 2019-07-01 are survivorship-biased:
  descriptive only, never a gate input; the secondary family is never gate-eligible) are refused (exit 2).
This tool never opens a research store.

Exit codes: 0 written (whatever the verdict); 2 refused (unreadable inputs, mixed labels, a refused family or
period, or an output folder inside a git working tree).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.research_store import location, stage_gate  # noqa: E402

EXIT_OK, EXIT_REFUSED = 0, 2


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--event-study", required=True, help="event-study-v2 output JSON")
    parser.add_argument("--backtests", default=None, help="JSON object: hypothesis id -> backtest-v2 output")
    parser.add_argument("--out", default=None, help="report folder (default: _research_store\\reports)")
    args = parser.parse_args(argv)
    out_dir = args.out or str(location.reports_dir())
    if location.git_worktree_of(os.path.abspath(out_dir)) is not None:
        print("REFUSED: the report folder is inside a git working tree (it would be committable)", file=sys.stderr)
        return EXIT_REFUSED
    try:
        study = _load(args.event_study)
        backtests = _load(args.backtests) if args.backtests else {}
    except (OSError, ValueError):
        print("REFUSED: an input file is missing or is not JSON", file=sys.stderr)
        return EXIT_REFUSED
    if not isinstance(study, dict) or not isinstance(study.get("summaries"), list) or not isinstance(backtests, dict):
        print("REFUSED: the inputs are not event-study-v2 / backtest-v2 outputs", file=sys.stderr)
        return EXIT_REFUSED
    labels = {study.get("label")} | {b.get("label") for b in backtests.values() if isinstance(b, dict)}
    if len(labels) != 1 or None in labels:
        print("REFUSED: the inputs carry different (or no) run labels", file=sys.stderr)
        return EXIT_REFUSED
    try:
        stage_gate.check_inputs(study, backtests)
    except stage_gate.GateInputRefused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    verdict = stage_gate.evaluate(study, backtests, label=labels.pop())
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, f"{stage_gate.GATE_VERSION}_{stamp}")
    with open(base + ".md", "w", encoding="utf-8") as handle:
        handle.write(stage_gate.to_markdown(verdict))
    with open(base + ".json", "w", encoding="utf-8") as handle:
        json.dump(verdict, handle, indent=2, sort_keys=True)
    passed = [t for t, v in verdict["types"].items() if v["pass"]]
    print(f"{verdict['label']} | {stage_gate.GATE_VERSION}: {len(passed)} of {len(verdict['types'])} types pass"
          + (f" ({', '.join(passed)})" if passed else ""))
    if verdict["kill_rule_applies"]:
        print(stage_gate.KILL_RULE)
    print(f"verdict written: {os.path.basename(base)}.md/.json")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
