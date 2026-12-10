#!/usr/bin/env python3
"""
scripts/migrate_news_to_canonical.py
------------------------------------------
Backfill `news_articles` from `articles` (Phase 17, TD-02).

WHY THIS EXISTS
-------------------
The Phase 17 audit found two competing definitions of "an article":

    articles        16 columns, 48,392 rows, ticker strings, populated
    news_articles   27 columns, 0 rows, provider + provenance + dedup
                    levels + processing state, EMPTY

The better schema was the empty one. Worse, the Phase 2 domain model
was written *expecting* this migration — `NormalizedArticle` carries
`sentiment_label`, `sentiment_score` and `impact_score` with a comment
saying they exist so migrated articles keep the values the existing
engines already produced. The design anticipated the migration; nobody
ran it.

WHAT THIS DOES
------------------
Reads every row of `articles`, maps it onto `NormalizedArticle`, and
writes it to `news_articles` through the canonical repository — the
same INSERT the ingestion path uses, so there is one definition of an
article row rather than two.

WHAT IT DELIBERATELY DOES NOT DO
------------------------------------
It does not touch `articles`. Not one UPDATE, not one DELETE, no DROP.
`articles` holds the only copy of 48,392 rows and seven modules still
read it. Retiring it is a separate decision, taken after its readers
are repointed, and it must not be smuggled into a backfill.

It does not invent data. Where the legacy row has no equivalent —
language, country, author, provider article id — the canonical column
is left NULL rather than guessed. A migration that fills gaps with
plausible values produces a table that looks complete and is not.

IDEMPOTENT
--------------
`INSERT OR REPLACE` on a stable `article_id`, which is carried across
unchanged. Running it twice writes the same rows twice and changes
nothing — and `article_entities` (26,400 rows, keyed on `article_id`)
stays valid precisely because the id does not change.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db
from src.data_access.connection import open_pipeline_db
from src.data_access.news_repository import NewsRepository
from src.events.extractor import platform_collection_time
from src.data_access.news_schema import initialize_news_schema
from src.domain.news_models import (
    DuplicateMatchLevel, NormalizedArticle, ProcessingStatus,
)

BATCH = 2000

#: The legacy pipeline collected from these three, and recorded none of
#: them per row. The provider is therefore unknown for migrated rows,
#: and is recorded as exactly that rather than guessed at from the URL.
LEGACY_PROVIDER = "legacy"


def line(title: str) -> None:
    print(f"\n--- {title} " + "-" * max(0, 68 - len(title)))


def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _json_field(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


def _decimal(value: Any) -> Optional[Decimal]:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def source_index(conn: sqlite3.Connection) -> Dict[str, str]:
    """
    Map a source NAME to a canonical `news_sources.source_id`.

    Only 13 of ~398 distinct legacy source names have a canonical row.
    The rest resolve to None, and `source_name` carries the string —
    which is what the domain model says to do, in a comment explaining
    that existing code joins on the name.
    """
    return {name: sid for sid, name
            in conn.execute("SELECT source_id, name FROM news_sources")}


def canonical_of_group(conn: sqlite3.Connection) -> Dict[str, str]:
    """
    Choose one canonical article per legacy duplicate group.

    The legacy model records a `duplicate_group_id` and a size; the
    canonical model records `duplicate_of` pointing at the original.
    Converting between them needs a rule for which member is the
    original, and the rule is the earliest publication time, falling
    back to the earliest time we stored it.

    Groups of one — 41,452 of 48,392 — have no duplicate at all, and
    their members are left with `duplicate_of = NULL`.
    """
    winners: Dict[str, str] = {}
    for group_id, article_id in conn.execute("""
        SELECT duplicate_group_id, article_id
        FROM articles
        WHERE duplicate_group_id IS NOT NULL AND duplicate_group_size > 1
        ORDER BY duplicate_group_id,
                 COALESCE(published_at, stored_at) ASC,
                 article_id ASC
    """):
        winners.setdefault(group_id, article_id)
    return winners


#: M03 (WP-3, QB-020/QB-021): version of the cross-source cluster records.
CLUSTER_V1 = "cluster-v1"
#: Default: the legacy duplicate_of rule for NEW rows (existing rows are never
#: rewritten, QB-019). `cluster-v1` (opt-in) leaves duplicate_of NULL for
#: cross-source group members: a second outlet is corroboration, not a copy.
DUPLICATE_RULES = ("legacy", CLUSTER_V1)


def initialize_cluster_schema(conn: sqlite3.Connection) -> None:
    """Append-only cross-source cluster membership (QB-020). No commit."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS article_clusters (
            cluster_id      TEXT NOT NULL,
            cluster_version TEXT NOT NULL,
            article_id      TEXT NOT NULL,
            source_name     TEXT,
            legacy_group_id TEXT,
            linked_at       TEXT NOT NULL,
            PRIMARY KEY (cluster_id, cluster_version, article_id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_article_clusters_article "
                 "ON article_clusters(article_id)")


def cluster_id_for(legacy_group_id: str) -> str:
    """Deterministic: the legacy group id is stored once (INSERT OR IGNORE) and never changes."""
    import hashlib
    return "clu-" + hashlib.sha1(f"{CLUSTER_V1}|{legacy_group_id}".encode("utf-8")).hexdigest()[:16]


def winner_sources(conn: sqlite3.Connection) -> Dict[str, Optional[str]]:
    """M03 (QB-020): the source of each group's winner (same ordering as canonical_of_group)."""
    sources: Dict[str, Optional[str]] = {}
    for group_id, source in conn.execute("""
        SELECT duplicate_group_id, source
        FROM articles
        WHERE duplicate_group_id IS NOT NULL AND duplicate_group_size > 1
        ORDER BY duplicate_group_id,
                 COALESCE(published_at, stored_at) ASC,
                 article_id ASC
    """):
        sources.setdefault(group_id, source)
    return sources


def to_normalized(row: sqlite3.Row, sources: Dict[str, str],
                  group_winner: Dict[str, str],
                  duplicate_rule: str = "legacy",
                  winner_source: Optional[Dict[str, Optional[str]]] = None) -> NormalizedArticle:
    """One legacy row → one canonical article. No field is invented."""
    sentiment = _json_field(row["sentiment"], {}) or {}
    impact = _json_field(row["impact"], {}) or {}

    group_id = row["duplicate_group_id"]
    size = row["duplicate_group_size"] or 1
    duplicate_of = None
    match_level = DuplicateMatchLevel.NONE
    # cluster-v1: a member from ANOTHER source is corroboration, not a copy;
    # a member from the winner's own source is still its duplicate.
    same_source = winner_source is not None and winner_source.get(group_id) == row["source"]
    if group_id and size > 1 and (duplicate_rule != CLUSTER_V1 or same_source):
        winner = group_winner.get(group_id)
        if winner and winner != row["article_id"]:
            duplicate_of = winner
            # The legacy deduplicator matched on normalised title and
            # source within a time window. That is Level 3, and saying
            # so keeps the decision auditable rather than a black box.
            match_level = DuplicateMatchLevel.TITLE_SOURCE_TIME

    category = row["category"]
    published = _parse_iso(row["published_at"])
    # TD-35 Stage 1 (Q3): canonical `ingested_at` IS the platform
    # collection clock -- legacy `collected_at`. It used to fall back to
    # `stored_at`, blending the persistence clock in with no record of
    # which one was used. Now a missing, unparsable or naive
    # `collected_at` stays NULL (unknown); `stored_at` and `published_at`
    # are never substituted. Same rule as TD-36's extractor helper.
    ingested = platform_collection_time({"collected_at": row["collected_at"]})

    return NormalizedArticle(
        article_id=row["article_id"],
        provider=LEGACY_PROVIDER,
        provider_article_id=None,
        raw_id=None,
        source_id=sources.get(row["source"] or ""),
        source_name=row["source"],
        source_url=row["url"],
        canonical_url=row["url"],
        title=row["title"] or "",
        summary=row["summary"] or None,
        language=None,
        country=None,
        author=None,
        categories=[category] if category else [],
        published_at=published,
        ingested_at=ingested,
        updated_at=None,
        fingerprint=None,
        content_fingerprint=None,
        duplicate_of=duplicate_of,
        duplicate_match_level=match_level,
        sentiment_label=sentiment.get("label"),
        sentiment_score=_decimal(sentiment.get("score")),
        impact_score=_decimal(impact.get("score")),
        # These rows went through cleaning, deduplication, entity
        # detection and scoring in the legacy pipeline. READY is the
        # honest status: they are not freshly ingested.
        processing_status=ProcessingStatus.READY,
        rejection_reason=None,
        version=1,
    )


def _preserve_existing_duplicates(conn: sqlite3.Connection, batch: List[NormalizedArticle]) -> int:
    """
    M03 (WP-3, QB-019): an EXISTING news_articles row keeps its
    `duplicate_of` and match level byte-identical. Winners are computed from
    live `articles` only, so once a group's winner was archived the next sync
    rewrote the survivors (a second "original", a destroyed duplicate
    status). Returns how many rows kept a stored value that differs.
    """
    if not batch:
        return 0
    ids = [a.article_id for a in batch]
    stored = {}
    for offset in range(0, len(ids), 500):
        chunk = ids[offset:offset + 500]
        for article_id, duplicate_of, level in conn.execute(
                f"SELECT article_id, duplicate_of, duplicate_match_level FROM news_articles "
                f"WHERE article_id IN ({','.join('?' * len(chunk))})", chunk):
            stored[article_id] = (duplicate_of, level)
    kept = 0
    for article in batch:
        if article.article_id not in stored:
            continue
        duplicate_of, level = stored[article.article_id]
        if article.duplicate_of != duplicate_of:
            kept += 1
        article.duplicate_of = duplicate_of
        try:
            article.duplicate_match_level = DuplicateMatchLevel(level) if level else DuplicateMatchLevel.NONE
        except ValueError:
            article.duplicate_match_level = DuplicateMatchLevel.NONE
    return kept


def _record_clusters(conn: sqlite3.Connection, rows) -> int:
    """QB-020: append the cross-source group membership (additive provenance)."""
    initialize_cluster_schema(conn)
    from datetime import datetime as _dt, timezone as _tz
    stamp = _dt.now(_tz.utc).isoformat()
    written = 0
    for group_id, article_id, source in rows:
        cursor = conn.execute("INSERT OR IGNORE INTO article_clusters VALUES (?,?,?,?,?,?)",
                              (cluster_id_for(group_id), CLUSTER_V1, article_id, source, group_id, stamp))
        written += cursor.rowcount
    return written


def migrate(conn: sqlite3.Connection, limit: Optional[int],
            dry_run: bool, quiet: bool = False,
            duplicate_rule: str = "legacy") -> Dict[str, int]:
    say = (lambda *a, **k: None) if quiet else print
    repository = NewsRepository(conn)
    sources = source_index(conn)
    winners = canonical_of_group(conn)
    winner_src = winner_sources(conn) if duplicate_rule == CLUSTER_V1 else None

    total = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    say(f"  legacy articles       {total:,}")
    say(f"  canonical sources     {len(sources)}")
    say(f"  duplicate groups >1   {len(winners):,}")

    sql = "SELECT * FROM articles ORDER BY stored_at ASC"
    if limit:
        sql += f" LIMIT {int(limit)}"

    stats = {"read": 0, "written": 0, "skipped_no_title": 0, "duplicates": 0,
             "duplicate_of_kept": 0, "cluster_links": 0}
    batch: List[NormalizedArticle] = []
    cluster_rows = []

    for row in conn.execute(sql):
        stats["read"] += 1
        if not (row["title"] or "").strip():
            # `news_articles.title` is NOT NULL. A titleless legacy row
            # is skipped and counted rather than written as an empty
            # string, which would look like a real article.
            stats["skipped_no_title"] += 1
            continue

        article = to_normalized(row, sources, winners, duplicate_rule, winner_src)
        if row["duplicate_group_id"] and (row["duplicate_group_size"] or 1) > 1:
            cluster_rows.append((row["duplicate_group_id"], row["article_id"], row["source"]))
        batch.append(article)

        if len(batch) >= BATCH:
            stats["duplicate_of_kept"] += _preserve_existing_duplicates(conn, batch)
            stats["duplicates"] += sum(1 for a in batch if a.duplicate_of)
            if not dry_run:
                stats["written"] += repository.bulk_write(batch)
            else:
                stats["written"] += len(batch)
            batch = []
            print(f"    {stats['written']:>7,} / {total:,}", end="\r")

    if batch:
        stats["duplicate_of_kept"] += _preserve_existing_duplicates(conn, batch)
        stats["duplicates"] += sum(1 for a in batch if a.duplicate_of)
        if not dry_run:
            stats["written"] += repository.bulk_write(batch)
        else:
            stats["written"] += len(batch)
    if cluster_rows and not dry_run:
        stats["cluster_links"] = _record_clusters(conn, cluster_rows)
        conn.commit()

    print(" " * 40, end="\r")
    return stats


def orphaned_link_ids(conn: sqlite3.Connection) -> set:
    """
    Articles an entity link points at that exist in NEITHER table.

    The article left `articles` before it ever reached `news_articles`.
    Measured on the production snapshot of 2026-09-17: 503 links, 427
    articles, every one of them archived in `articles_2026-07.jsonl.gz`.
    They aged past the 60-day window and were archived by the duplicate
    `archive_articles.yml` schedule, which archives WITHOUT running this
    sync first -- `daily.yml` runs it before archiving precisely so this
    cannot happen.
    """
    return {row[0] for row in conn.execute("""
        SELECT DISTINCT e.article_id FROM article_entities e
         WHERE NOT EXISTS (SELECT 1 FROM news_articles n
                           WHERE n.article_id = e.article_id)
           AND NOT EXISTS (SELECT 1 FROM articles a
                           WHERE a.article_id = e.article_id)
    """)}


def recover_from_archives(conn: sqlite3.Connection, archive_dir: str,
                          dry_run: bool = False,
                          quiet: bool = False) -> Dict[str, int]:
    """
    Give orphaned entity links their canonical row back, from the archive.

    Nothing is invented: a row is written only when the archive holds
    the article itself, and it goes through the same `to_normalized`
    mapping and the same `NewsRepository` write as a live row, so an
    archived article is not a second kind of article. `articles` is not
    touched -- the archive stays archived.

    A link whose article is in no archive stays unresolved, and
    verification keeps failing on it. That would be real loss, and it
    must stay loud.
    """
    import glob
    import gzip

    wanted = orphaned_link_ids(conn)
    stats = {"orphaned": len(wanted), "recovered": 0, "not_in_archive": 0}
    if not wanted:
        return stats

    sources = source_index(conn)
    winners = canonical_of_group(conn)
    found: List[NormalizedArticle] = []
    for path in sorted(glob.glob(os.path.join(archive_dir, "*.jsonl.gz"))):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for text in handle:
                try:
                    row = json.loads(text)
                except ValueError:
                    continue
                article_id = row.get("article_id")
                if article_id not in wanted or not (row.get("title") or "").strip():
                    continue
                found.append(to_normalized(row, sources, winners))
                wanted.discard(article_id)

    stats["not_in_archive"] = len(wanted)
    if found and not dry_run:
        stats["recovered"] = NewsRepository(conn).bulk_write(found)
    else:
        stats["recovered"] = len(found)
    return stats


def verify(conn: sqlite3.Connection, quiet: bool = False) -> bool:
    """
    Check the migration against the source, and report rather than
    assume. Every number here is recomputed from both tables.
    """
    legacy = conn.execute(
        "SELECT COUNT(*) FROM articles WHERE TRIM(COALESCE(title,'')) != ''"
    ).fetchone()[0]
    canonical = conn.execute("SELECT COUNT(*) FROM news_articles").fetchone()[0]

    missing = conn.execute("""
        SELECT COUNT(*) FROM articles a
        LEFT JOIN news_articles n ON a.article_id = n.article_id
        WHERE n.article_id IS NULL AND TRIM(COALESCE(a.title,'')) != ''
    """).fetchone()[0]

    orphan_dupes = conn.execute("""
        SELECT COUNT(*) FROM news_articles n
        WHERE n.duplicate_of IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM news_articles o
                          WHERE o.article_id = n.duplicate_of)
    """).fetchone()[0]

    entity_links = conn.execute("SELECT COUNT(*) FROM article_entities").fetchone()[0]
    linked_ok = conn.execute("""
        SELECT COUNT(*) FROM article_entities e
        JOIN news_articles n ON e.article_id = n.article_id
    """).fetchone()[0]

    with_sentiment = conn.execute(
        "SELECT COUNT(*) FROM news_articles WHERE sentiment_label IS NOT NULL"
    ).fetchone()[0]

    say = (lambda *a, **k: None) if quiet else print
    if not quiet:
        line("VERIFICATION")
    say(f"  legacy rows with a title      {legacy:,}")
    say(f"  canonical rows                {canonical:,}")
    say(f"  legacy rows NOT migrated      {missing:,}")
    say(f"  duplicate_of pointing nowhere {orphan_dupes:,}")
    say(f"  sentiment carried across      {with_sentiment:,}")
    say(f"  entity links still resolvable {linked_ok:,} / {entity_links:,}")

    ok = (missing == 0 and orphan_dupes == 0 and linked_ok == entity_links)
    say()
    if ok:
        say("  VERIFIED. Every legacy article with a title has a canonical")
        say("  row, every duplicate points at a row that exists, and every")
        say("  Phase 5 entity link still resolves.")
    else:
        say("  FAILED. See the non-zero counts above.")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill news_articles from articles (TD-02). "
                    "Never modifies the articles table.")
    add_db_arguments(parser)
    parser.add_argument("--limit", type=int,
                        help="migrate only the first N rows (for a trial run)")
    parser.add_argument("--dry-run", action="store_true",
                        help="map every row and write nothing")
    parser.add_argument("--verify-only", action="store_true",
                        help="check a previous migration without writing")
    parser.add_argument("--archive-dir", default=None,
                        help="where archived articles live (default: the "
                             "'archives' folder beside the database)")
    parser.add_argument("--duplicate-rule", choices=DUPLICATE_RULES, default="legacy",
                        help="legacy (default): new rows get duplicate_of from the legacy "
                             "group winner. cluster-v1 (opt-in, M03 QB-020): cross-source group "
                             "members keep duplicate_of NULL; the group is recorded in "
                             "article_clusters either way. Existing rows are never rewritten.")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"No database at {args.db}.")
        return 1

    # M03 (QB-189): shared helper over M02's resolve_db (same dry-run semantics).
    conn = open_pipeline_db(args.db, apply=not args.dry_run, allow_protected=allow_from_args(args),
                            scratch=True)
    conn.row_factory = sqlite3.Row

    print("=" * 72)
    print("MarketLens - migrate news to the canonical schema (TD-02)")
    print("SOURCE: articles        (read only, never modified)")
    print("TARGET: news_articles   (INSERT OR REPLACE, idempotent)")
    if args.dry_run:
        print("MODE:   DRY RUN - nothing is written")
    print("=" * 72)

    initialize_news_schema(conn)

    if not args.verify_only:
        line("MIGRATION")
        stats = migrate(conn, args.limit, args.dry_run, duplicate_rule=args.duplicate_rule)
        print(f"  read                  {stats['read']:,}")
        print(f"  duplicate_of kept     {stats['duplicate_of_kept']:,}  (existing rows, M03 QB-019)")
        print(f"  cluster links         {stats['cluster_links']:,}  (article_clusters, {CLUSTER_V1})")
        print(f"  written               {stats['written']:,}")
        print(f"  skipped (no title)    {stats['skipped_no_title']:,}")
        print(f"  marked duplicate      {stats['duplicates']:,}")

        line("RECOVERY FROM ARCHIVES")
        archive_dir = args.archive_dir or os.path.join(
            os.path.dirname(os.path.abspath(args.db)), "archives")
        recovered = recover_from_archives(conn, archive_dir, args.dry_run)
        print(f"  orphaned entity links' articles  {recovered['orphaned']:,}")
        print(f"  recovered from the archive       {recovered['recovered']:,}")
        print(f"  in no archive (genuinely lost)   {recovered['not_in_archive']:,}")

    if args.dry_run:
        print("\n  Dry run: no verification, because nothing was written.")
        return 0

    ok = verify(conn)

    line("WHAT THIS DID NOT DO")
    print("  The articles table was not modified. No UPDATE, no DELETE,")
    print("  no DROP. It remains the only copy of the legacy rows and")
    print("  seven modules still read it; retiring it is a separate")
    print("  decision, taken after those readers are repointed.")

    conn.close()
    return 0 if ok else 1


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M09 A9.5 (F11): printed output only
    with public_stage_output():
        raise SystemExit(main())
