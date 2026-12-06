#!/usr/bin/env python3
"""
scripts/migrate_unique_indexes.py
--------------------------------------
Mission M03 (WP-2, QB-241, QB-193): add the UNIQUE natural-key indexes on
`signals` and `predictions`, ONLY when the key has no duplicates.
Mission M08 (A5, owner decision D-M08-11): the guarded tooling for the
OWNER-RUN release step 10 (docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md §3;
runbook: docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/
RUNBOOK_UNIQUE_INDEXES.md). No workflow runs it.

    python scripts/migrate_unique_indexes.py --db <copy>                       # read-only plan (M03)
    python scripts/migrate_unique_indexes.py --db <copy> --check [--sample N]   # read-only, with key sample
    python scripts/migrate_unique_indexes.py --db <copy> --apply \\
        --confirm CREATE-UNIQUE-INDEXES --expected-sha256 <sha256 of the copy> --backup <backup file>
    python scripts/migrate_unique_indexes.py --db <copy> --rollback \\
        --confirm DROP-UNIQUE-INDEXES --expected-sha256 <sha256 of the copy> --backup <backup file>

* Without --apply / --rollback the database is opened read-only
  (`mode=ro`): nothing can be written. `--check` adds, per index, the key
  columns, the duplicate counts, a bounded sample of duplicate keys (at most
  20) and the file's SHA-256 (the value --apply then expects).
* --apply / --rollback REFUSE (exit 2, the database is not opened for
  writing) unless ALL of these hold:
    - `--confirm` is exactly the token of the mode;
    - `--expected-sha256` equals the SHA-256 of the --db file, checked before
      opening it AND again inside the write transaction (under the lock, so
      no other writer can change it in between);
    - `--backup` names an existing file, not the --db file itself, whose
      SHA-256 also equals `--expected-sha256` and that SQLite reads as a
      sound database (`PRAGMA quick_check`, read-only): a verified backup;
    - neither path is protected (src/safety/protected_paths.py) or inside
      this repository's working tree, and `--allow-protected-db` is not given
      (this tool never opens data/marketlens.db, data/marketlens_corpus_v2.db
      or any other protected path);
    - no `-wal` file sits next to the --db file (its bytes would not be the
      whole database).
* --apply is ALL-OR-NOTHING (one transaction): a key with duplicates refuses
  the whole migration (exit 3; nothing created, no column added, nothing
  deleted); any error or interruption rolls everything back (exit 1).
  Re-running it when the indexes exist writes nothing (idempotent).
* --rollback drops the indexes (the documented rollback); the additive
  columns `superseded_by` / `superseded_at` stay.

Exit status: 0 done (or nothing to do); 2 refused by a guard; 3 refused
because of duplicates; 1 unexpected error (rolled back).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sqlite3
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.safety.protected_paths import (  # noqa: E402
    add_db_arguments, connect_read_only, guard_path, refuse, resolve_db_path,
)
from src.data_access.connection import open_pipeline_db  # noqa: E402
from src.data_access import unique_index_migrations as uim  # noqa: E402

CONFIRM_APPLY = "CREATE-UNIQUE-INDEXES"
CONFIRM_ROLLBACK = "DROP-UNIQUE-INDEXES"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
EXIT_DUPLICATES = 3
EXIT_ERROR = 1


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def inside_repository(path: str) -> bool:
    real = os.path.normcase(os.path.realpath(os.path.abspath(path)))
    root = os.path.normcase(os.path.realpath(REPO_ROOT))
    return real == root or real.startswith(root + os.sep)


def _verified_inputs(args, token: str) -> str:
    """Every --apply / --rollback guard, before the database is opened for writing. Returns its real path."""
    mode = "--apply" if token == CONFIRM_APPLY else "--rollback"
    if args.confirm != token:
        refuse(f"{mode} needs the explicit confirmation --confirm {token}")
    expected = (args.expected_sha256 or "").strip().lower()
    if not SHA256_RE.match(expected):
        refuse(f"{mode} needs --expected-sha256 <the 64-hex SHA-256 of the --db file> "
               f"(run --check first: it prints it)")
    if not args.backup:
        refuse(f"{mode} needs --backup <a verified copy of the --db file>")
    for label, path in (("--db", args.db), ("--backup", args.backup)):
        if inside_repository(path):
            refuse(f"{label} is inside the repository working tree; use a folder outside it")
    real = resolve_db_path(args.db, apply=True, allow_protected=False)
    backup = guard_path(args.backup, allow_protected=False, purpose="verify the backup")
    if not os.path.isfile(backup):
        refuse("--backup does not exist")
    if os.path.normcase(real) == os.path.normcase(backup) or os.path.samefile(real, backup):
        refuse("--backup is the --db file itself; a backup must be a separate copy")
    if os.path.exists(real + "-wal"):
        refuse("a -wal file sits next to the database: open it once with SQLite and close it cleanly first")
    if file_sha256(real) != expected:
        refuse("the SHA-256 of the --db file is not --expected-sha256 (it is not the file you checked)")
    if file_sha256(backup) != expected:
        refuse("the SHA-256 of --backup is not --expected-sha256 (the backup is not a copy of this file)")
    probe = connect_read_only(backup)
    try:
        verdict = probe.execute("PRAGMA quick_check").fetchone()
    finally:
        probe.close()
    if not verdict or verdict[0] != "ok":
        refuse("--backup fails SQLite's quick_check; make a new copy")
    return real


def _print_reports(reports, *, show_keys: bool) -> bool:
    specs = {spec.name: spec for spec in uim.UNIQUE_INDEXES}
    refused = False
    for r in reports:
        line = f"{r.name:45s} {r.table:12s} {r.status}"
        if r.duplicate_groups:
            line += f"  ({r.duplicate_groups} duplicate group(s), {r.duplicate_rows} row(s))"
        if r.detail:
            line += f"  -- {r.detail}"
        print(line)
        if show_keys:
            spec = specs[r.name]
            key = ", ".join(spec.columns) + (f"  WHERE {spec.where}" if spec.where else "")
            print(f"    key: ({key})")
            for example in r.examples:
                print(f"    duplicate key {tuple(example[:-1])!r}: {example[-1]} row(s)")
        refused = refused or r.status == "refused"
    return refused


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    add_db_arguments(parser, help_text="path of a COPY of the published database, in a folder outside the "
                                       "repository (required; no default)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true",
                       help="read-only: duplicate counts, a bounded key sample and the file's SHA-256")
    modes.add_argument("--apply", action="store_true",
                       help="create the indexes, all-or-nothing (needs --confirm, --expected-sha256, --backup)")
    modes.add_argument("--rollback", action="store_true",
                       help="drop the indexes (needs --confirm, --expected-sha256, --backup)")
    parser.add_argument("--sample", type=int, default=uim.DEFAULT_SAMPLE,
                        help=f"--check: duplicate keys shown per index (at most {uim.MAX_SAMPLE})")
    parser.add_argument("--confirm", default="", help=f"{CONFIRM_APPLY} (--apply) or {CONFIRM_ROLLBACK} (--rollback)")
    parser.add_argument("--expected-sha256", default=None, help="SHA-256 of the --db file, as --check printed it")
    parser.add_argument("--backup", default=None, help="a separate, byte-identical copy of the --db file")
    args = parser.parse_args(argv)
    if args.allow_protected_db:
        refuse("this tool never opens a protected database (M08); --allow-protected-db is not accepted")

    if not (args.apply or args.rollback):
        conn = open_pipeline_db(args.db, apply=False, allow_protected=False)
        try:
            reports = uim.check(conn, sample=args.sample) if args.check else uim.plan(conn)
        finally:
            conn.close()
        refused = _print_reports(reports, show_keys=args.check)
        if args.check:
            if args.sample > uim.MAX_SAMPLE:
                print(f"(sample capped at {uim.MAX_SAMPLE} keys per index)")
            print(f"SHA-256 of --db: {file_sha256(resolve_db_path(args.db, apply=False))}")
        print("READ-ONLY: nothing was written. Use --apply (guarded) to create the indexes that are ready.")
        return EXIT_DUPLICATES if refused else 0

    token = CONFIRM_APPLY if args.apply else CONFIRM_ROLLBACK
    real = _verified_inputs(args, token)
    expected = args.expected_sha256.strip().lower()

    def recheck_under_lock(_conn):
        # BEGIN IMMEDIATE holds the write lock: no other writer can change the file now.
        if file_sha256(real) != expected:
            raise RuntimeError("the database changed after it was verified; nothing was written")

    conn = open_pipeline_db(real, apply=True, allow_protected=False)
    try:
        if args.apply:
            reports = uim.apply(conn, atomic=True, under_lock=recheck_under_lock)
        else:
            reports = uim.drop(conn, under_lock=recheck_under_lock)
    except (sqlite3.Error, RuntimeError) as exc:
        print(f"ERROR ({type(exc).__name__}): {exc} -- rolled back; nothing was changed", file=sys.stderr)
        return EXIT_ERROR
    finally:
        conn.close()
    refused = _print_reports(reports, show_keys=False)
    changed = any(r.status in ("created", "dropped") for r in reports)
    if refused:
        print("REFUSED: duplicates exist; nothing was created, added or deleted. Owner decision needed.")
        return EXIT_DUPLICATES
    if changed:
        print(f"SHA-256 of --db after the change: {file_sha256(real)}")
        print(f"The backup is unchanged ({os.path.basename(args.backup)}). Publish the changed copy as a new digest "
              f"(runbook), or restore by copying the backup back.")
    else:
        print("Nothing to do: the database already is in the requested state; nothing was written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
