"""
scripts/research_data_quality.py
--------------------------------
M09 (A6): run `research-data-quality-v1` on a LOCAL research store and write the report as
Markdown and JSON to `_research_store\\reports\\` (or --out). OWNER-RUN ONLY: no workflow runs
it, and its output is never published or committed. Counts and rates only.

    python scripts/research_data_quality.py                 the full store
    python scripts/research_data_quality.py --sample-store  the Part B sample store
    python scripts/research_data_quality.py --store PATH --out DIR
    --report v1|v2|both    M10A: `research-data-quality-v2` (src/research_store/quality_v2.py) on a
                           research-store-v2 store. Default v1 (the M09 behaviour, unchanged); with `both`
                           v2 is skipped, with a note, on a store that is not migrated.
                           --mode strict|static-reference picks the master build.
    --report v3            M10A2 WP9 (and the WP7 quality counts): `research-evidence-v3`
                           (src/research_store/evidence_v3.py) on a research-store-v3 store, for one family
                           (--mode; labelled primary/secondary). READ-ONLY: writes the report files only.
    --report option-b      M10A2 WP8: `option-b-counts-v1` (src/research_store/option_b_counts.py): Form 25 /
                           25-NSE / 8-A12B counts and the option (b) request estimate. READ-ONLY; no request.
    --build-id ID          v3 / option-b: a security-master-v3 build (default: the latest of --mode).

The scalar results are also appended to `rs_data_quality` (through the writer).
Exit codes: 0 written; 2 refused (not a research store, or an output folder inside a git
working tree); 3 written, but point-in-time violations were found (see the report).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.research_store import location, quality  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--store", default=None)
    parser.add_argument("--sample-store", action="store_true")
    parser.add_argument("--out", default=None, help="report folder (default: _research_store\\reports)")
    parser.add_argument("--report", choices=("v1", "v2", "both", "v3", "option-b"), default="v1")
    parser.add_argument("--mode", choices=("strict", "static-reference"), default="strict")
    parser.add_argument("--build-id", default=None)
    args = parser.parse_args(argv)
    store = args.store or str(location.sample_store_path() if args.sample_store else location.full_store_path())
    out_dir = args.out or str(location.reports_dir())
    if location.git_worktree_of(os.path.abspath(out_dir)) is not None:
        print("REFUSED: the report folder is inside a git working tree (it would be committable)", file=sys.stderr)
        return 2

    from src.research_store.reader import ResearchStoreReadError, ResearchStoreReader
    from src.research_store.writer import ResearchStoreWriter
    code = 0
    if args.report in ("v3", "option-b"):
        return _report_v3(store, out_dir, args.report, args.mode, args.build_id)
    if args.report in ("v2", "both"):
        code = _report_v2(store, out_dir, args.mode, required=args.report == "v2")
        if args.report == "v2" or code == 2:
            return code
    try:
        with ResearchStoreReader(store) as reader:
            report = quality.build_report(reader)
    except (ResearchStoreReadError, location.ResearchStoreLocationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    report_id = f"{report['generated_at']}-{uuid.uuid4().hex[:8]}"
    with ResearchStoreWriter(store) as writer:
        for check, scope, value in quality.scalars(report):
            writer.add_quality_result(report_version=quality.REPORT_VERSION, report_id=report_id, check_name=check,
                                      scope=scope, value=value)
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, f"{quality.REPORT_VERSION}_{report['generated_at'].replace(':', '')}")
    with open(base + ".md", "w", encoding="utf-8") as handle:
        handle.write(quality.to_markdown(report))
    with open(base + ".json", "w", encoding="utf-8") as handle:
        handle.write(quality.to_json(report))
    violations = quality.pit_violation_total(report)
    print(f"WRITTEN {os.path.basename(base)}.md and .json ({quality.REPORT_VERSION}); "
          f"point-in-time violations: {violations}")
    return 3 if violations else code


def _report_v2(store: str, out_dir: str, mode: str, *, required: bool) -> int:
    """`research-data-quality-v2`: counts only; scalars appended to rs_data_quality through the writer."""
    from src.research_store import quality_v2
    from src.research_store.reader import ResearchStoreReadError
    from src.research_store.reader_v2 import ResearchStoreReaderV2
    from src.research_store.writer import ResearchStoreWriter
    try:
        with ResearchStoreReaderV2(store) as reader:
            report = quality_v2.build_report(reader, mode=mode)
    except (ResearchStoreReadError, location.ResearchStoreLocationError) as exc:
        if required or "not migrated" not in str(exc):
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 2
        print("NOTE: research-data-quality-v2 skipped (the store is not migrated to research-store-v2)")
        return 0
    report_id = f"{report['generated_at']}-{uuid.uuid4().hex[:8]}"
    with ResearchStoreWriter(store) as writer:
        for check, scope, value in quality_v2.scalars(report):
            writer.add_quality_result(report_version=quality_v2.REPORT_VERSION, report_id=report_id,
                                      check_name=check, scope=scope, value=value)
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, f"{quality_v2.REPORT_VERSION}_{report['generated_at'].replace(':', '')}")
    with open(base + ".md", "w", encoding="utf-8") as handle:
        handle.write(quality_v2.to_markdown(report))
    with open(base + ".json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
    print(f"WRITTEN {os.path.basename(base)}.md and .json ({quality_v2.REPORT_VERSION}); "
          f"holdout events (count only): {report['events']['holdout_event_count']}")
    return 0


def _report_v3(store: str, out_dir: str, which: str, family: str, build_id) -> int:
    """M10A2 WP8/WP9: read-only reports (no store write, no request); counts only."""
    from src.research_store import evidence_v3, option_b_counts
    from src.research_store.reader import ResearchStoreReadError
    from src.research_store.reader_v3 import ResearchStoreReaderV3
    module = evidence_v3 if which == "v3" else option_b_counts
    try:
        with ResearchStoreReaderV3(store) as reader:
            report = module.build_report(reader, family=family, build_id=build_id)
    except (ResearchStoreReadError, location.ResearchStoreLocationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, f"{module.REPORT_VERSION}_{family}_{report['generated_at'].replace(':', '')}")
    with open(base + ".md", "w", encoding="utf-8") as handle:
        handle.write(module.to_markdown(report))
    with open(base + ".json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
    print(f"WRITTEN {os.path.basename(base)}.md and .json ({module.REPORT_VERSION}, {family} family, "
          f"{report['family_label']}); read-only, counts only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
