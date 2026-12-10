"""
scripts/research_data_quality.py
--------------------------------
M09 (A6): run `research-data-quality-v1` on a LOCAL research store and write the report as
Markdown and JSON to `_research_store\\reports\\` (or --out). OWNER-RUN ONLY: no workflow runs
it, and its output is never published or committed. Counts and rates only.

    python scripts/research_data_quality.py                 the full store
    python scripts/research_data_quality.py --sample-store  the Part B sample store
    python scripts/research_data_quality.py --store PATH --out DIR

The scalar results are also appended to `rs_data_quality` (through the writer).
Exit codes: 0 written; 2 refused (not a research store, or an output folder inside a git
working tree); 3 written, but point-in-time violations were found (see the report).
"""

from __future__ import annotations

import argparse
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
    args = parser.parse_args(argv)
    store = args.store or str(location.sample_store_path() if args.sample_store else location.full_store_path())
    out_dir = args.out or str(location.reports_dir())
    if location.git_worktree_of(os.path.abspath(out_dir)) is not None:
        print("REFUSED: the report folder is inside a git working tree (it would be committable)", file=sys.stderr)
        return 2

    from src.research_store.reader import ResearchStoreReadError, ResearchStoreReader
    from src.research_store.writer import ResearchStoreWriter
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
    return 3 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
