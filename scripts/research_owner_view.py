"""
scripts/research_owner_view.py
------------------------------
M10A A11 (E13): write the counts-only "Research (local)" section of the LOCAL owner view,
`research_owner_section.json` (`research-owner-section-v1`), to the owner-view folder
(default `<home>\\Documents\\marketlens\\_owner_view`). `scripts/build_owner_dashboard.py` renders it
when the file is present. OWNER-RUN ONLY: no workflow runs it; the file is never published or
committed, and the public dashboard never reads it.

    python scripts/research_owner_view.py [--store PATH | --sample-store] [--reports DIR] [--out DIR]

Exit codes: 0 written; 2 refused (not a research store, or an output folder inside a git working tree).
"""

from __future__ import annotations

import argparse
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.research_store import location, owner_section  # noqa: E402

DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Documents", "marketlens", "_owner_view")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--store", default=None)
    parser.add_argument("--sample-store", action="store_true")
    parser.add_argument("--reports", default=None, help="the local reports folder (default: _research_store\\reports)")
    parser.add_argument("--out", default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    if location.git_worktree_of(os.path.abspath(args.out)) is not None:
        print("REFUSED: the output folder is inside a git working tree (it would be committable)", file=sys.stderr)
        return 2
    store = args.store or str(location.sample_store_path() if args.sample_store else location.full_store_path())
    reports = args.reports or str(location.reports_dir())
    from src.research_store.reader import ResearchStoreReadError, ResearchStoreReader
    from src.research_store.reader_v2 import ResearchStoreReaderV2
    from src.research_store.reader_v3 import ResearchStoreReaderV3
    try:
        reader = None
        for kind in (ResearchStoreReaderV3, ResearchStoreReaderV2):      # M10A2: the v3 tables when present
            try:
                reader = kind(store)
                break
            except ResearchStoreReadError as exc:
                if "not migrated" not in str(exc):
                    raise
        reader = reader or ResearchStoreReader(store)
        with reader:
            section = owner_section.build_section(reader, reports_dir=reports)
    except (ResearchStoreReadError, location.ResearchStoreLocationError, ValueError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    path = owner_section.write_section(section, args.out)
    print(f"WROTE {os.path.basename(path)} ({owner_section.SECTION_VERSION}); backfill sources: "
          f"{len(section['backfill'])}; gate verdict available: {section['gate'].get('available')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
