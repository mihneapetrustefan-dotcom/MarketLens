#!/usr/bin/env python3
"""
scripts/migrate_unique_indexes.py
--------------------------------------
Mission M03 (WP-2, QB-241, QB-193): add the UNIQUE natural-key indexes on
`signals` and `predictions`, ONLY when the key has no duplicates.

    python scripts/migrate_unique_indexes.py --db <disposable copy>           # read-only report
    python scripts/migrate_unique_indexes.py --db <disposable copy> --apply   # create

* Without --apply the database is opened read-only and the duplicate count
  per key is reported. Nothing is written.
* With --apply each index is created in its own transaction AFTER the
  duplicate count is repeated inside that transaction. A key with
  duplicates is REFUSED and reported; nothing is ever deleted.
* Run it on a disposable copy first (M01 blueprint WP-2). The protected
  snapshot needs the explicit --allow-protected-db, as everywhere.

Exit status: 0 when every index exists or was created (or its table is
absent), 3 when at least one was refused because of duplicates.
"""

from __future__ import annotations

import argparse
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.safety.protected_paths import add_db_arguments, allow_from_args  # noqa: E402
from src.data_access.connection import open_pipeline_db  # noqa: E402
from src.data_access import unique_index_migrations as uim  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    add_db_arguments(parser)
    parser.add_argument("--apply", action="store_true",
                        help="create the indexes that have no duplicates (default: read-only report)")
    args = parser.parse_args(argv)
    conn = open_pipeline_db(args.db, apply=args.apply, allow_protected=allow_from_args(args))
    try:
        reports = uim.apply(conn) if args.apply else uim.plan(conn)
    finally:
        conn.close()
    refused = False
    for r in reports:
        line = f"{r.name:45s} {r.table:12s} {r.status}"
        if r.duplicate_groups:
            line += f"  ({r.duplicate_groups} duplicate group(s), {r.duplicate_rows} row(s))"
        if r.detail:
            line += f"  -- {r.detail}"
        print(line)
        refused = refused or r.status == "refused"
    if not args.apply:
        print("READ-ONLY: nothing was written. Add --apply to create the indexes that are ready.")
    return 3 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
