"""
scripts/research_engines.py
---------------------------
M10A A9: run the research engines on a LOCAL research store and write their outputs to
`_research_store\\reports\\` (or --out, never inside a git working tree). OWNER-RUN ONLY: no
workflow runs it; outputs are never published or committed (E13).

    record-prereg  --store PATH --confirm-m10b-start   record the pre-registration hash (M10B START ONLY;
                   the committed file only, refused while it has uncommitted changes)
    event-study    --store PATH --run-kind KIND    event-study-v2 (all types, horizons 1/3/5/10); a
                   holdout run also needs --direction-from DEV.json (the development event study of the
                   same pre-registration: each trade direction is the development sign, prereg section 5)
    backtest       --store PATH --run-kind KIND --event-study ES.json [--hypothesis ID ...] [--long-short]

KIND: `sample` (Part B: a sample store only, development dates, every output labelled
`SAMPLE: NOT EVIDENCE`), `development` (needs the recorded pre-registration hash: M10B), or
`holdout` (needs the one-time unseal). The full store is never used for a sample run, and in
M10A only sample runs happen (§2.3).

Common options: --mode strict|static-reference (default strict), --build-id ID (default: the latest v3
build of the mode; a security-master-v2 build is refused as superseded, M10A2), --variant A|B|C (event-study;
default B), --from/--to (backtest window; default
the run kind's period), --placebo-draws N (default 1000), --out DIR.
Exit codes: 0 written; 2 refused (the message names the rule).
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

from src.research_store import location  # noqa: E402

EXIT_OK, EXIT_REFUSED = 0, 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("record-prereg", "event-study", "backtest"))
    parser.add_argument("--store", required=True)
    parser.add_argument("--run-kind", choices=("sample", "development", "holdout"), default=None)
    parser.add_argument("--mode", choices=("strict", "static-reference"), default="strict")
    parser.add_argument("--build-id", default=None)
    parser.add_argument("--variant", choices=("A", "B", "C"), default="B")
    parser.add_argument("--event-study", default=None)
    parser.add_argument("--hypothesis", action="append", default=None)
    parser.add_argument("--long-short", action="store_true")
    parser.add_argument("--placebo-draws", type=int, default=1000)
    parser.add_argument("--from", dest="start", default=None)
    parser.add_argument("--to", dest="end", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--confirm-m10b-start", dest="confirm_start", action="store_true")
    parser.add_argument("--direction-from", default=None)
    return parser


def _write(out_dir: str, name: str, payload: dict) -> str:
    os.makedirs(out_dir, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = os.path.join(out_dir, f"{name}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True, default=str)
    return path


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    from src.research_store import backfill_v3, engine_runner
    from src.research_store.prereg import (PREREG_RELPATH, PREREG_VERSION, RefusedRun, check_run,
                                           current_prereg_sha256, prereg_uncommitted)
    from src.research_store.reader import ResearchStoreReadError
    from src.research_store.reader_v3 import ResearchStoreReaderV3
    from src.research_store.timeutil import now_utc
    from src.research_store.writer import ResearchStoreError, ResearchStoreWriter

    out_dir = args.out or str(location.reports_dir())
    if location.git_worktree_of(os.path.abspath(out_dir)) is not None:
        print("REFUSED: the output folder is inside a git working tree (it would be committable)", file=sys.stderr)
        return EXIT_REFUSED
    try:
        if args.command == "record-prereg":
            if not args.confirm_start:
                raise RefusedRun("record-prereg starts M10B: it needs --confirm-m10b-start")
            problem = prereg_uncommitted()
            if problem:
                raise RefusedRun(problem)
            digest = current_prereg_sha256()
            with ResearchStoreWriter(args.store) as writer:
                new = writer.record_prereg(prereg_sha256=digest, prereg_version=PREREG_VERSION,
                                           document_name=os.path.basename(PREREG_RELPATH))
                writer.commit()
            print(f"{'RECORDED' if new else 'ALREADY RECORDED'}: pre-registration {PREREG_VERSION} "
                  f"hash {digest[:12]}...")
            return EXIT_OK
        if args.run_kind is None:
            raise RefusedRun("--run-kind is required (sample, development or holdout)")
        if args.placebo_draws < 0:
            raise RefusedRun("--placebo-draws must be >= 0")
        with ResearchStoreReaderV3(args.store) as reader:
            ctx = check_run(reader, run_kind=args.run_kind, store_path=args.store)
            build = args.build_id or backfill_v3.latest_build_v3(reader, args.mode)
            if not build:
                raise RefusedRun(f"no {args.mode} security-master-v3 build in the store")
            engine_runner.require_v3_build(build, reader)
            cutoff = now_utc()
            with ResearchStoreWriter(args.store) as writer:
                if args.command == "event-study":
                    development = None
                    if args.direction_from:
                        with open(args.direction_from, encoding="utf-8") as handle:
                            development = json.load(handle)
                    result = engine_runner.event_study(reader, writer, ctx, run_cutoff=cutoff, mode=args.mode,
                                                       build_id=build, variant=args.variant,
                                                       development_study=development)
                    writer.commit()
                    path = _write(out_dir, f"event-study-v2_{ctx.run_kind}", result)
                    print(f"{ctx.label} | event-study-v2: {result['event_counts'].get('attached', 0)} attached "
                          f"events, {len(result['summaries'])} registered summaries -> {os.path.basename(path)}")
                    return EXIT_OK
                if not args.event_study:
                    raise RefusedRun("backtest needs --event-study (the direction of each hypothesis)")
                with open(args.event_study, encoding="utf-8") as handle:
                    study = json.load(handle)
                result = engine_runner.backtest(reader, writer, ctx, study=study, run_cutoff=cutoff, mode=args.mode,
                                                build_id=build, start=args.start or ctx.first_date,
                                                end=args.end or ctx.last_date, hypotheses=args.hypothesis,
                                                long_short=args.long_short, placebo_draws=args.placebo_draws)
                writer.commit()
                path = _write(out_dir, f"backtest-v2_{ctx.run_kind}", result)
                print(f"{ctx.label} | backtest-v2: {len(result)} hypotheses -> {os.path.basename(path)}")
                return EXIT_OK
    except (RefusedRun, ResearchStoreReadError, ResearchStoreError, location.ResearchStoreLocationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except (OSError, ValueError) as exc:
        print(f"REFUSED: unreadable input ({type(exc).__name__})", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
