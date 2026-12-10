#!/usr/bin/env python3
"""
scripts/reduce_database_size.py
------------------------------------
Emergency fix for: "data/marketlens.db is 102.01 MB; this exceeds
GitHub's file size limit of 100.00 MB".

WHAT THIS DOES, IN ORDER:
  1. REPORTS the size of every table in the database — so we know
     exactly what is large BEFORE touching anything.
  2. PRUNES only `raw_articles` (Phase 2's raw provider-payload store)
     down to a retention window. This is safe to prune because:
       - it is a MarketLens Phase 2 addition, not part of the original
         app's schema
       - normalized articles (news_articles) are extracted from it and
         are NOT affected — nothing the UI/pipeline reads is touched
       - its whole purpose (spec §3: "preserve the original provider
         response... for reproducibility") is best served by a rolling
         window, not indefinite retention — recent raw payloads remain
         inspectable, old ones are superseded by their already-extracted
         normalized rows
  3. Runs VACUUM to actually reclaim the freed disk space — SQLite does
     NOT shrink a file automatically after DELETE; without VACUUM the
     file stays exactly as large as before.
  4. REPORTS the size again, so the fix is verifiable, not assumed.

WHAT THIS DELIBERATELY DOES NOT TOUCH: the pre-existing `articles`,
`recommendations`, and `portfolio_snapshots` tables, or any Phase 1/3/4/5
table. If the diagnostic step shows one of THOSE is actually the large
one, this script will say so explicitly rather than guessing at a fix
for the wrong table.

USAGE:
    python scripts/reduce_database_size.py [path/to/marketlens.db] [--keep-days N]

    Defaults to data/marketlens.db and a 14-day raw_articles retention
    window if not specified.
"""

import sys
import os
import sqlite3
import argparse
from datetime import datetime, timezone, timedelta
from typing import Optional

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.safety.protected_paths import allow_from_args, is_protected, refuse, resolve_db  # noqa: E402  (M02, QB-194)


def human_mb(byte_count: float) -> str:
    return f"{byte_count / (1024 * 1024):.2f} MB"


def report_table_sizes(conn: sqlite3.Connection) -> dict:
    """
    Report an approximate size per table, using SQLite's own page
    accounting (dbstat) when available, falling back to a rough
    row-count-based estimate otherwise. Printed BEFORE any change is
    made, so the user can see exactly what is large.
    """
    sizes = {}
    try:
        rows = conn.execute("""
            SELECT name, SUM(pgsize) as bytes
            FROM dbstat
            WHERE name NOT LIKE 'sqlite_%'
            GROUP BY name
            ORDER BY bytes DESC
        """).fetchall()
        for name, byte_count in rows:
            sizes[name] = byte_count or 0
    except sqlite3.OperationalError:
        # dbstat virtual table not compiled in on this SQLite build —
        # fall back to row counts, which are still informative even
        # without exact byte sizes.
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        for (name,) in tables:
            count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            sizes[name] = count   # row count, not bytes, in this fallback path

    print("\nDimensiune pe tabel (aproximativ):")
    for name, value in sorted(sizes.items(), key=lambda kv: kv[1], reverse=True):
        print(f"  {name:30s} {human_mb(value) if value > 1000 else f'{value} randuri (dbstat indisponibil)'}")
    return sizes


#: M03 (QB-025): archive file name of raw payloads. They live in their OWN
#: directory, never in the article archive directory (the T7 rebuild counts
#: every *.jsonl.gz there against its manifest).
RAW_ARCHIVE_PATTERN = "raw_articles_{month}.jsonl.gz"
#: An article archive month file; a directory holding one is refused for raw payloads.
ARTICLE_ARCHIVE_PREFIX = "articles_"


def prune_raw_articles(conn: sqlite3.Connection, keep_days: int,
                       archive_dir: Optional[str] = None) -> int:
    """
    ARCHIVE, THEN prune raw_articles rows older than `keep_days` (keyed on
    fetched_at). Returns the number of rows deleted. A no-op (returns 0)
    if the table does not exist — this script must not fail on a
    database that never had Phase 2 installed.

    M03 (WP-2, QB-025, owner decision Q-M03-3 "archive before prune"): a raw
    payload is the original provider response; it used to be hard-deleted
    after 14 days with no copy. Every old row is now handed to the SAME
    verified hand-off as `scripts/archive_old_articles.py` (month file
    rebuilt beside the real one, fsynced, read back, atomically replaced) as
    `raw_articles_YYYY-MM.jsonl.gz`, and a row is deleted ONLY once it is
    verified present there. No archive directory, or a month file that
    cannot be read to its end -> nothing of that month is deleted.
    """
    exists = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='raw_articles'"
    ).fetchone()
    if not exists:
        print("Tabelul 'raw_articles' nu exista in aceasta baza de date — nimic de curatat aici.")
        return 0
    if not archive_dir:
        print("REFUZ (M03, QB-025): niciun director de arhiva — raw_articles NU se sterge fara arhivare.")
        return 0
    if os.path.isdir(archive_dir) and any(
            name.startswith(ARTICLE_ARCHIVE_PREFIX) and name.endswith(".jsonl.gz")
            for name in os.listdir(archive_dir)):
        print(f"REFUZ (M03, QB-025): {archive_dir} contine arhive de articole; raw_articles se arhiveaza "
              f"intr-un director separat — nimic sters.")
        return 0

    from scripts.archive_old_articles import (  # same verified hand-off (QB-025)
        DELETE_CHUNK, ArchiveDamaged, _remove_stale_temporaries, append_verified,
    )

    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).isoformat()
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM raw_articles WHERE fetched_at < ?", (cutoff,)).fetchall()
    conn.row_factory = None
    if not rows:
        print(f"raw_articles: nimic mai vechi de {keep_days} zile.")
        return 0
    by_month = {}
    for row in rows:
        by_month.setdefault(str(row["fetched_at"])[:7] or "unknown", []).append(dict(row))
    os.makedirs(archive_dir, exist_ok=True)
    _remove_stale_temporaries(archive_dir)
    verified, damaged = [], []
    for month, records in sorted(by_month.items()):
        path = os.path.join(archive_dir, RAW_ARCHIVE_PATTERN.format(month=month))
        try:
            append_verified(path, records, "raw_id")
        except ArchiveDamaged as exc:
            damaged.append(month)
            print(f"::warning title=Arhiva raw deteriorata::{path}: {exc}. {len(records)} randuri raman.")
            continue
        verified.extend(r["raw_id"] for r in records)
    deleted = 0
    if verified:
        try:
            for offset in range(0, len(verified), DELETE_CHUNK):
                chunk = verified[offset:offset + DELETE_CHUNK]
                conn.execute(f"DELETE FROM raw_articles WHERE raw_id IN ({','.join('?' * len(chunk))})",
                             chunk)
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        deleted = len(verified)
    print(f"raw_articles: {len(rows)} randuri vechi; arhivate si verificate {deleted}, sterse {deleted}"
          + (f"; luni cu arhiva deteriorata (nimic sters): {damaged}" if damaged else ""))
    return deleted


def vacuum(conn: sqlite3.Connection) -> None:
    """
    Physically reclaim the space freed by DELETE. SQLite marks deleted
    rows' pages as free but does NOT shrink the file until VACUUM runs
    — skipping this step would leave the file exactly as large as
    before despite the deletions above.
    """
    print("\nRulez VACUUM (poate dura cateva secunde)...")
    conn.execute("VACUUM")
    print("VACUUM complet.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnose and reduce MarketLens database file size.")
    # M02 (QB-194): the database is required (no default); the protected
    # snapshot additionally needs the explicit --allow-protected-db.
    parser.add_argument("db_path", help="database to modify (required, no default)")
    parser.add_argument("--allow-protected-db", action="store_true",
                        help="explicitly accept a protected database path (owner or CI only)")
    parser.add_argument("--keep-days", type=int, default=14,
                         help="Days of raw_articles payloads to retain (default: 14).")
    parser.add_argument("--archive-dir", default=None,
                        help="Where old raw payloads are archived before they are pruned "
                             "(M03, QB-025). No default: without it NOTHING is pruned. It must be "
                             "its own directory (not the article archive) and must be preserved "
                             "(e.g. committed) before the database is published.")
    args = parser.parse_args()

    if not os.path.exists(args.db_path):
        print(f"EROARE: nu gasesc baza de date la {args.db_path}")
        return 1

    size_before = os.path.getsize(args.db_path)
    print(f"Dimensiune fisier INAINTE: {human_mb(size_before)}")

    conn = resolve_db(args.db_path, apply=True, allow_protected=allow_from_args(args))
    report_table_sizes(conn)

    # M03 (QB-025, review finding): no implicit archive location. A default
    # beside the database meant a CI runner "verified" raw payloads on a
    # disposable disk, deleted them and published the database without them.
    archive_dir = args.archive_dir
    if archive_dir and is_protected(os.path.join(os.path.abspath(archive_dir), RAW_ARCHIVE_PATTERN)):
        refuse(f"refusing a protected location as the raw archive directory: {archive_dir}")
    prune_raw_articles(conn, args.keep_days, archive_dir)
    vacuum(conn)
    conn.close()

    size_after = os.path.getsize(args.db_path)
    print(f"\nDimensiune fisier DUPA: {human_mb(size_after)}")
    print(f"Redus cu: {human_mb(size_before - size_after)}")

    # Acelasi prag invechit ca in archive_old_articles.py — vezi
    # comentariul de acolo. Baza traieste acum intr-un GitHub Release
    # asset (plafon 2 GB), nu mai e limitata de git la 100 MB.
    if size_after > 1800 * 1024 * 1024:
        print("\nATENTIE: fisierul se apropie de limita de 2 GB a GitHub Release asset-ului.")
        print("Verifica raportul de mai sus — daca alt tabel (nu raw_articles) e mare,")
        print("acela trebuie tratat separat, cu grija (nu e curatat automat de acest script).")

    print("\nOK — fisierul e verificat. Pipeline-ul continua normal.")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M09 A9.5 (F11): printed output only
    with public_stage_output():
        sys.exit(main())
