"""
Populates `events` (and related Phase 4 tables) from articles that
already have Phase 3 entity links.

PIPELINE THIS SCRIPT CONNECTS
------------------------------
    articles + article_entities (Phase 3, populated by
    backfill_article_entities.py)
        -> EventExtractor.extract_from_article  (Phase 4, deterministic)
        -> EventRepository.save + link_article

SCOPE, STATED PLAINLY
----------------------
This is Phase 4 only, and it writes at the EVENT REPORT level: one row
per (article, event_type). Three articles describing the same
acquisition produce THREE rows here, not one.

That is deliberate and follows the architecture rule that Article,
Event Report and Canonical Event stay distinct. Deciding that three
reports describe one occurrence is Phase 5's job (fusion,
corroboration counting, contradiction detection, lifecycle state) and
must not be pre-empted by a shortcut at write time — doing so would
destroy the per-source granularity Phase 5 needs to count independent
sources at all.

ONLY ARTICLES WITH AT LEAST ONE PHASE 3 ENTITY ARE CONSIDERED, by
construction: EventExtractor.extract_from_article returns nothing for
an article with no entity_ids (see its docstring — "an event with no
participants is not a financial event"). So this script implicitly
processes the intersection of `articles` and `article_entities`,
currently 23,504 of 51,794 articles.

SAFETY
------
- All schema creation is `CREATE TABLE IF NOT EXISTS`.
- `articles` and `article_entities` are read-only inputs, never
  written.
- Writes go through EventRepository.save, which itself refuses
  (raises) an invalid event rather than storing a broken one.
- --dry-run (the default) resolves and classifies everything and
  reports the outcome without opening a write transaction.
- Re-running is safe: report ids are derived deterministically from
  (article_id, event_type), so a second run rewrites the same rows
  rather than minting new ones.

RETENTION: ABSENCE FROM A REBUILD IS NOT EVIDENCE OF INVALIDITY
-------------------------------------------------------------------
A report this run does not re-produce is NOT deleted for that reason
alone. `archive_old_articles.py` moves old articles out of the live
`articles` table this script reads from, so "I did not produce it" and
"it is not valid" became the same thing — and deleting on it destroyed
the evidence 1,295 research observations were built from.

src/events/retention.py now decides, and deletes only on positive
evidence: no resolvable source article, an id the current scheme
cannot mint (the uuid4-migration remnants the sweep was written for),
or an explicitly superseded/retracted row. A report whose article is
merely ARCHIVED is kept, and one whose article is live and was read
but produced no such report is kept too — reported as UNRESOLVED,
because an extractor regression and a retraction are not the same
thing and this script cannot tell them apart.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sqlite3
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db
from src.data_access.article_archive import ArticleArchive
from src.data_access.news_schema import initialize_news_schema
from src.data_access.event_repository import initialize_event_schema, EventRepository
from src.events.extractor import EventExtractor
from src.events.retention import delete_event_reports, plan_event_report_retention
from src.source_credibility import get_source_tier
from src.events.fingerprint import compute_event_fingerprint
from src.events.content_hash import REPORT_CONTENT_RECIPE, preserve_report_first_seen
from src.data_access.pipeline_runs_schema import initialize_pipeline_runs_schema
from src.pipeline import run_ledger
from src.domain.event_models import ArticleEventLink, ArticleEventRelation, EventEvidence



def report_id_for(article_id: str, event_type: str) -> str:
    """
    Stable id for one report — one article's claim about one event type.

    Deterministic on purpose: it is what makes re-running this script a
    no-op instead of a duplicate-generator. See the call site.
    """
    digest = hashlib.sha1(f"{article_id}|{event_type}".encode("utf-8")).hexdigest()
    return f"evt-{digest[:16]}"


# Measured on the full eligible corpus (521 new events + participants +
# evidence + links, plus 325 corroborating evidence rows against
# existing events): 1.21 MB total, ~2320 bytes per NEW event including
# its share of shared corroboration overhead. Rounded up for margin.
ESTIMATED_BYTES_PER_EVENT = 2400

#: The stage name recorded in `pipeline_runs` (TD-35 Stage 2).
STAGE_NAME = "populate_events"


def parse_ts(value: Optional[str]) -> Optional[datetime]:
    """articles.published_at is stored as an ISO string; fingerprinting
    and candidate-window queries need real datetimes."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None


# ======================================================================
# Archive-aware source scanning (TD-20 / Design D, task T5)
# ======================================================================
#
# THE FAILURE CHAIN THIS CLOSES
# -----------------------------
#   archive_old_articles.py moves old articles out of `articles`
#     -> load_articles_with_entities scans only `articles`
#     -> the archived article is absent from extraction
#     -> its report is absent from a rebuild
#     -> (pre-PR#3) retention deleted the report as stale
#     -> re-fusion changed the canonical id
#     -> research_observations / event_studies / signals dangled
#
# PR #3 fixed the retention link: a report whose article is archived is
# now KEPT. It did not fix the SCAN, so an archived article's report is
# still never REGENERATED. T5 supplies the missing read path.
#
# WHAT T5 IS NOT
# --------------
# It is not the recovery. It reads sources; it generates no canonical
# event, asserts no historical identity, and runs against nothing but
# a database the caller names. Being able to read an archived article
# is not evidence that a historical canonical identity was what we
# think it was -- that remains T6's problem, with T3's evidence.
#
# ENTITY LINKS COME FROM `article_entities`, NOT FROM THE ARCHIVE
# ---------------------------------------------------------------
# The archive record is `dict(row)` over `articles` ONLY: the writer
# (scripts/archive_old_articles.py) copies the row and then runs
# `DELETE FROM articles`. It never touches `article_entities`, so the
# entity table is both INTACT and AUTHORITATIVE for archived articles.
# Measured on the 2026-11-04 production snapshot: 43,130 distinct ids
# in `article_entities` against 12,534 live articles -- 39,500 entity
# id sets belong to articles that have already been archived.
#
# So no entity relationship is ever read from archived JSON (it is not
# there) and none is inferred from article text. An archived article
# with no entity rows is CLASSIFIED and EXCLUDED, never guessed at.

#: Fields the extractor actually reads. Two records that agree on all
#: of these produce the same extraction input, so a difference outside
#: this projection (`stored_at`, say) is not a conflict worth
#: reporting, and a difference inside it is.
EXTRACTION_FIELDS = ("title", "summary", "source", "published_at")

#: Where a record came from, carried on every row the scan returns.
SOURCE_ACTIVE = "active"
SOURCE_ARCHIVE = "archive"
SOURCE_BOTH = "active+archive"


@dataclass
class ScanReport:
    """
    What a scan actually read, and what it could not use.

    Counted and returned rather than printed from inside the loader, so
    a caller can assert on it and a test can read it. `complete` is the
    one field that is not a count: it is False when any archive file
    could not be fully read, which is the difference between "there
    were no archived articles" and "we could not tell".
    """
    active_rows: int = 0
    archive_rows: int = 0
    archive_available: bool = False
    archive_dir: Optional[str] = None
    complete: bool = True
    files_seen: int = 0
    files_read: int = 0
    files_unreadable: List[str] = field(default_factory=list)
    malformed_lines: int = 0
    records_without_id: int = 0
    archive_duplicates_identical: int = 0
    archive_duplicates_conflicting: int = 0
    cross_source_identical: int = 0
    cross_source_conflicting: int = 0
    missing_required_fields: List[str] = field(default_factory=list)
    missing_entity_links: List[str] = field(default_factory=list)
    conflicts: List[Dict[str, str]] = field(default_factory=list)
    returned: int = 0
    #: M04 (QB-256): archived-only rows left out by --since / --limit.
    archive_bounded_out: int = 0

    @property
    def usable(self) -> int:
        return self.returned

    def summary(self) -> str:
        parts = [f"activ {self.active_rows:,}", f"arhiva {self.archive_rows:,}",
                 f"utilizabile {self.returned:,}"]
        if self.cross_source_identical:
            parts.append(f"{self.cross_source_identical:,} identice in ambele surse")
        if self.cross_source_conflicting:
            parts.append(f"{self.cross_source_conflicting:,} CONFLICTE intre surse")
        if self.archive_duplicates_identical:
            parts.append(f"{self.archive_duplicates_identical:,} duplicate in arhiva")
        if self.archive_duplicates_conflicting:
            parts.append(f"{self.archive_duplicates_conflicting:,} duplicate divergente")
        if self.malformed_lines:
            parts.append(f"{self.malformed_lines:,} linii corupte")
        if self.records_without_id:
            parts.append(f"{self.records_without_id:,} fara id")
        if self.missing_entity_links:
            parts.append(f"{len(self.missing_entity_links):,} fara entitati")
        if self.missing_required_fields:
            parts.append(f"{len(self.missing_required_fields):,} fara campuri cerute")
        if self.files_unreadable:
            parts.append(f"{len(self.files_unreadable)} FISIERE NECITIBILE")
        if not self.complete:
            parts.append("SCANARE INCOMPLETA")
        return ", ".join(parts)


class IncompleteArchiveScan(RuntimeError):
    """An archive file could not be fully read, and the caller required completeness."""


def _extraction_projection(record: Dict) -> Tuple:
    """The comparable part of a record: what the extractor would read."""
    return tuple(record.get(name) for name in EXTRACTION_FIELDS)


def _entity_ids_for(conn: sqlite3.Connection, article_ids) -> Dict[str, List[str]]:
    """
    Company entity ids per article, from the authoritative table.

    One query for the whole batch rather than one per article: the
    archived population is tens of thousands of rows, and the existing
    per-article query is already the slow part of this script.
    """
    wanted = [a for a in article_ids if a]
    out: Dict[str, List[str]] = {}
    if not wanted:
        return out
    chunk = 500
    for start in range(0, len(wanted), chunk):
        batch = wanted[start:start + chunk]
        placeholders = ",".join("?" * len(batch))
        for article_id, entity_id in conn.execute(
                f"SELECT article_id, entity_id FROM article_entities "
                f"WHERE entity_type = 'company' AND article_id IN ({placeholders}) "
                f"ORDER BY article_id, entity_id", batch):
            out.setdefault(article_id, []).append(entity_id)
    return out


def load_articles_with_entities(conn: sqlite3.Connection,
                                limit: Optional[int],
                                since: Optional[str]) -> List[Dict]:
    where = ["a.article_id IN (SELECT DISTINCT article_id FROM article_entities)"]
    params: List[object] = []
    if since:
        where.append("a.published_at >= ?")
        params.append(since)

    sql = f"""
        SELECT a.article_id, a.title, a.summary, a.source, a.published_at, a.collected_at
        FROM articles a
        WHERE {' AND '.join(where)}
        ORDER BY a.published_at DESC
    """
    if limit:
        sql += " LIMIT ?"
        params.append(limit)

    rows = conn.execute(sql, params).fetchall()

    # M04 (QB-036): ONE batched lookup instead of one query per article. The
    # order is stated (entity_id ascending): it is the order the per-article
    # query returned through the (article_id, entity_type, entity_id) primary
    # key, and the order the archive path already used. The first id becomes
    # the PRIMARY participant, so the order is part of the research meaning
    # (tests/safety/test_m04_orchestration.py checks the equivalence).
    entities_by_article = _entity_ids_for(conn, [row[0] for row in rows])

    out = []
    for article_id, title, summary, source, published_at, collected_at in rows:
        entity_ids = entities_by_article.get(article_id, [])
        if not entity_ids:
            continue
        out.append({
            "article_id": article_id,
            "title": title or "",
            "summary": summary or "",
            "source_name": source,
            "published_at": parse_ts(published_at),
            "ingested_at": None,
            # TD-36: the platform's collection time, raw. The extractor
            # normalises it (platform_collection_time); missing stays None.
            "collected_at": collected_at,
            "_entity_ids": entity_ids,
        })
    return out


def load_articles_from_sources(
    conn: sqlite3.Connection,
    *,
    limit: Optional[int] = None,
    since: Optional[str] = None,
    archive: Optional[ArticleArchive] = None,
    require_complete_archive: bool = True,
) -> Tuple[List[Dict], ScanReport]:
    """
    Articles for extraction, from the active table and optionally the
    archive (TD-20 / Design D, task T5).

    `archive` None -- the default -- reads the active table ONLY and is
    byte-for-byte the pre-T5 behaviour, so a caller that does not ask
    for archived articles cannot accidentally get them. The scheduled
    production run does not ask.

    Returns `(articles, report)`. Every returned row carries
    `_source`, so provenance is observable per record rather than
    inferred from counts.

    DETERMINISM. The active table is read in the existing
    `published_at DESC` order; the archive is read in sorted-filename
    order, which is chronological because the names carry `YYYY-MM`.
    The merged result is ordered active-first, then archived by
    `article_id`, so two scans over the same inputs return the same
    list in the same order regardless of filesystem enumeration.

    COMPLETENESS. An archive file that cannot be fully read is data
    loss, not absence, so it sets `report.complete = False` and raises
    `IncompleteArchiveScan` unless `require_complete_archive=False`.
    Failing closed is the right default here precisely because this
    read path exists to feed a faithful reconstruction: a silently
    partial scan would let T6 re-derive from data it believes is whole.
    An archive that is MISSING or EMPTY is absence, not loss -- it
    reports `archive_available=False` with zero archived rows and does
    not fail.
    """
    report = ScanReport()

    active = load_articles_with_entities(conn, limit, since)
    for row in active:
        row["_source"] = SOURCE_ACTIVE
    report.active_rows = len(active)
    by_id: Dict[str, Dict] = {row["article_id"]: row for row in active}

    if archive is None:
        report.returned = len(active)
        return active, report

    report.archive_dir = archive.archive_dir
    report.archive_available = archive.available

    # One streaming pass. Duplicates are resolved HERE rather than by
    # the reader, because what a duplicate means differs between a
    # feature lookup and an extraction input.
    archived_raw: Dict[str, Dict] = {}
    for article_id, record in archive.records():
        if article_id in archived_raw:
            if _extraction_projection(record) == _extraction_projection(
                    archived_raw[article_id]):
                report.archive_duplicates_identical += 1
            else:
                # The writer appends, and its own comment records an
                # incident producing seven copies of one article, so
                # divergent copies are expected. First wins (sorted
                # file order), and the divergence is REPORTED rather
                # than resolved by whichever file the filesystem
                # happened to list first.
                report.archive_duplicates_conflicting += 1
                report.conflicts.append({
                    "article_id": article_id, "kind": "archive_vs_archive",
                    "resolution": "first archive record wins (sorted file order)"})
            continue
        archived_raw[article_id] = record

    report.archive_rows = len(archived_raw)
    stats = archive.stats
    report.files_seen = stats.files_seen
    report.files_read = stats.files_read
    report.files_unreadable = list(stats.files_unreadable)
    report.malformed_lines = stats.malformed_lines
    report.records_without_id = stats.records_without_id
    if stats.files_unreadable:
        report.complete = False

    # Entity links, for the archived candidates only, from the
    # authoritative table. The active rows already carry theirs.
    archived_only = [a for a in sorted(archived_raw) if a not in by_id]

    # M04 (QB-256): --since and --limit bound the ARCHIVED rows exactly as
    # they bound the active query (they used to bound only the active one, so
    # a bounded run resolved and extracted every archived article). `since`
    # is the same text comparison SQLite applies to `published_at`; a record
    # without a published_at cannot be shown to be after it and is left out.
    # `limit` caps the TOTAL returned, newest first, like `ORDER BY
    # published_at DESC LIMIT n`. The archive files are still streamed (their
    # names do not establish publication dates); out-of-bound rows are counted.
    if since or limit:
        candidates = archived_only
        if since:
            candidates = [a for a in candidates
                          if isinstance(archived_raw[a].get("published_at"), str)
                          and archived_raw[a]["published_at"] >= since]
        if limit:
            remaining = max(0, limit - len(active))
            newest = sorted(candidates, key=lambda a: (archived_raw[a].get("published_at") or "", a),
                            reverse=True)[:remaining]
            candidates = sorted(newest)
        report.archive_bounded_out = len(archived_only) - len(candidates)
        archived_only = candidates
    entity_ids = _entity_ids_for(conn, archived_only)

    merged: List[Dict] = list(active)
    for article_id in archived_only:
        record = archived_raw[article_id]

        # The extractor reads title and summary. Neither usable means
        # there is nothing to extract from, so the record is
        # classified and excluded rather than fed in empty.
        def _text(name):
            value = record.get(name)
            return value.strip() if isinstance(value, str) else ""

        if not _text("title") and not _text("summary"):
            report.missing_required_fields.append(article_id)
            continue

        entities = entity_ids.get(article_id, [])
        if not entities:
            # CLASSIFIED, NOT GUESSED. `article_entities` is the only
            # authoritative source and the archive carries no entity
            # data, so an article with no rows there cannot be
            # extracted without inventing a relationship.
            report.missing_entity_links.append(article_id)
            continue

        merged.append({
            "article_id": article_id,
            "title": record.get("title") or "",
            "summary": record.get("summary") or "",
            "source_name": record.get("source"),
            "published_at": parse_ts(record.get("published_at")),
            "ingested_at": None,
            # TD-36: archived records keep the collector's collected_at verbatim.
            "collected_at": record.get("collected_at"),
            "_entity_ids": entities,
            "_source": SOURCE_ARCHIVE,
        })

    # Records present in BOTH sources. The active table is the live
    # authoritative row, so it wins -- a stated precedence rule, not
    # file order. A divergence is reported either way, so nothing is
    # resolved silently and no evidence is discarded unrecorded.
    for article_id in sorted(set(archived_raw) & set(by_id)):
        live = by_id[article_id]
        record = archived_raw[article_id]
        # `published_at` is compared through `parse_ts`, because the
        # live row carries a parsed datetime and the archive carries
        # the raw string the column held. Comparing those directly
        # would report a conflict on formatting alone.
        live_projection = (live.get("title"), live.get("summary"),
                           live.get("source_name"), live.get("published_at"))
        archived_projection = (record.get("title"), record.get("summary"),
                               record.get("source"),
                               parse_ts(record.get("published_at")))
        if live_projection == archived_projection:
            report.cross_source_identical += 1
        else:
            report.cross_source_conflicting += 1
            report.conflicts.append({
                "article_id": article_id, "kind": "active_vs_archive",
                "resolution": "active table wins (live authoritative row)"})
        live["_source"] = SOURCE_BOTH

    report.returned = len(merged)
    if not report.complete and require_complete_archive:
        raise IncompleteArchiveScan(
            "archive scan incomplete: %d of %d file(s) unreadable (%s). "
            "Pass require_complete_archive=False to proceed on a partial read."
            % (len(report.files_unreadable), report.files_seen,
               ", ".join(report.files_unreadable)))
    return merged, report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_db_arguments(parser)
    parser.add_argument("--limit", type=int, default=None,
                        help="Max articles to process, newest first.")
    parser.add_argument("--since", default=None,
                        help="Only articles published on/after this ISO date.")
    parser.add_argument("--min-confidence", type=float, default=0.3,
                        help="Passed to EventExtractor. Events scoring below this are dropped.")
    parser.add_argument("--max-db-mb", type=float, default=1400.0,
                        help="Refuse to write if the projected size exceeds this "
                             "(MB). The database lives in a GitHub Release asset "
                             "(2 GB limit), not in git (100 MB limit) -- this "
                             "guard catches runaway growth, it does not enforce "
                             "the old repository ceiling.")
    parser.add_argument(
        "--include-archived", action="store_true",
        help="ALSO read articles from the gzip JSONL archive, not just the "
             "active `articles` table (TD-20 T5). OFF BY DEFAULT: the "
             "scheduled production run must keep scanning the active table "
             "only. Archived articles are read strictly read-only; their "
             "entity links come from `article_entities`, which archiving "
             "never deletes.")
    parser.add_argument(
        "--archive-dir", default=None,
        help="Archive directory to read. Defaults to the database's own "
             "sibling `archives/` folder, exactly as archive_old_articles.py "
             "resolves it. Only meaningful with --include-archived.")
    parser.add_argument(
        "--allow-incomplete-archive", action="store_true",
        help="Proceed even when an archive file cannot be fully read. OFF by "
             "default: an unreadable file is data loss, not absence, and a "
             "silently partial scan would let a later reconstruction treat "
             "incomplete inputs as whole. A MISSING or EMPTY archive is "
             "absence and never fails.")
    parser.add_argument("--apply", action="store_true",
                        help="Actually write. Without this the script is a dry run.")
    parser.add_argument(
        "--assert-published-download", action="store_true",
        help="TD-35 Stage 2, OPT-IN. Assert that --db is the published db-latest, "
             "freshly downloaded, with no write to the report tables since. Only then "
             "is the previous run's output verified and marked durable (revocable). "
             "No workflow passes this flag; without it nothing is marked durable.")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"EROARE: baza nu exista: {args.db}")
        return 1

    size_before = os.path.getsize(args.db)
    print(f"Baza          : {args.db}")
    print(f"Marime curenta: {size_before / 1024 / 1024:.2f} MB")

    conn = resolve_db(args.db, apply=args.apply, allow_protected=allow_from_args(args), scratch=True)
    initialize_news_schema(conn)
    initialize_event_schema(conn)
    conn.commit()

    # Archive-aware scanning is opt-in (TD-20 T5). Without the flag
    # `scan_archive` stays None and this is the pre-T5 code path.
    scan_archive = None
    if args.include_archived:
        scan_archive = (ArticleArchive(args.archive_dir) if args.archive_dir
                        else ArticleArchive.for_database(args.db))
    try:
        articles, scan = load_articles_from_sources(
            conn, limit=args.limit, since=args.since, archive=scan_archive,
            require_complete_archive=not args.allow_incomplete_archive)
    except IncompleteArchiveScan as exc:
        print(f"REFUZ: {exc}")
        conn.close()
        return 1
    print(f"Articole cu entitati Faza 3: {len(articles):,}")
    if scan_archive is not None:
        print(f"Scanare surse : {scan.summary()}")
        print(f"  director arhiva: {scan.archive_dir}")
        for conflict in scan.conflicts[:10]:
            print(f"  CONFLICT {conflict['article_id']} ({conflict['kind']}): "
                  f"{conflict['resolution']}")
        if scan.missing_entity_links:
            print(f"  {len(scan.missing_entity_links):,} articole arhivate fara "
                  f"legaturi de entitate — excluse, nu ghicite")

    extractor = EventExtractor(min_confidence=args.min_confidence)
    repo = EventRepository(conn)

    reports = []             # one StructuredEvent per (article, event_type)
    filtered_irrelevant = 0
    no_classification = 0
    type_counts: Counter = Counter()

    for article in articles:
        if not extractor.is_potentially_relevant(article):
            filtered_irrelevant += 1
            continue

        candidates = extractor.extract_from_article(
            article,
            entity_ids=article["_entity_ids"],
            # Passed at last. The extractor has always accepted this and
            # weighted it at 0.20; without it every event scored the
            # `unclassified` 0.4 default, leaving source_quality one of
            # four constant components in a five-component confidence.
            source_tier=get_source_tier(article.get("source_name")),
        )
        if not candidates:
            no_classification += 1
            continue

        for candidate in candidates:
            # DETERMINISTIC REPORT IDENTITY.
            #
            # EventExtractor assigns event_id = uuid4(), which is right
            # for a pure in-memory extractor but makes re-running this
            # script non-idempotent: every run would mint 846 brand-new
            # rows. A report IS one article's claim about one event
            # type, so (article_id, event_type) is its natural key.
            # Hashing it gives a stable id, and INSERT OR REPLACE in
            # EventRepository.save then makes re-runs a no-op.
            candidate.event_id = report_id_for(
                candidate.evidence[0].article_id, candidate.event_type.value
            )
            candidate.fingerprint = compute_event_fingerprint(candidate)
            reports.append(candidate)
            type_counts[candidate.event_type.value] += 1

    print()
    print(f"Articole irelevante (filtru Tier 1): {filtered_irrelevant:,}")
    print(f"Fara clasificare deterministica    : {no_classification:,}")
    print(f"Rapoarte de eveniment (Faza 4)     : {len(reports):,}")
    if type_counts:
        print("Pe tip:")
        for t, n in type_counts.most_common():
            print(f"  {t:28s} {n:>6,}")

    already = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    print(f"Randuri events deja existente      : {already:,}")

    projected = size_before + max(0, len(reports) - already) * ESTIMATED_BYTES_PER_EVENT
    print()
    print(f"Proiectie marime : {projected / 1024 / 1024:.2f} MB (prag {args.max_db_mb:.1f} MB)")

    if projected / 1024 / 1024 > args.max_db_mb:
        print("REFUZ: proiectia depaseste pragul. Nimic nu a fost scris.")
        conn.close()
        return 2

    if not args.apply:
        print("DRY RUN — nimic nu a fost scris. Adaugati --apply pentru a scrie.")
        conn.close()
        return 0

    # ---- TD-35 Stage 2: run ledger, T0 (see src/pipeline/run_ledger.py) ----
    # Reconcile runs a crash left 'started', then record THIS run's start
    # in its own committed transaction -- before any output is written.
    initialize_pipeline_runs_schema(conn)
    conn.commit()
    settled = run_ledger.reconcile_runs(conn, STAGE_NAME)
    if settled:
        print(f"Reconciliere rulari anterioare: {settled}")
    run_id = run_ledger.start_run(conn, STAGE_NAME, run_ledger.input_digest(articles))
    print(f"Rulare (T0): {run_id}")
    if args.assert_published_download:
        verdict = run_ledger.verify_prior_durability(conn, STAGE_NAME, run_id)
        print(f"Durabilitate rulare anterioara (REVOCABILA): {verdict}")

    current_ids = {e.event_id for e in reports}

    # WHAT MAY BE DELETED, AND WHAT MAY NOT.
    #
    # This used to be `existing_ids - current_ids`, deleted wholesale.
    # That set difference conflated a retracted report with one whose
    # source article had simply been archived out of the live table by
    # `archive_old_articles.py --keep-days 60` -- and the second kind
    # is the evidence 1,295 research observations were built from.
    # Measured cost of the conflation: `events` 846 -> 153 rows,
    # `canonical_events` 581 -> 129, and seven article-derived features
    # down from ~100% coverage to 8.6-10.3%. See
    # docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md.
    #
    # Absence from a rebuild is not evidence of invalidity. The policy
    # in src/events/retention.py deletes only on positive evidence and
    # keeps everything else, including rows it cannot decide about --
    # those are reported as UNRESOLVED rather than silently dropped.
    # M03 (QB-042, review finding): retention reads the SAME archive as the
    # scan (`--archive-dir` when given), never an implied one beside a copy.
    archive = (ArticleArchive(args.archive_dir) if args.archive_dir
               else ArticleArchive.for_database(args.db))
    plan = plan_event_report_retention(
        conn,
        produced_ids=current_ids,
        # Exactly the articles this run READ, so a run narrowed by
        # --limit/--since never judges what it did not look at.
        scanned_article_ids={a["article_id"] for a in articles},
        archive_contains=archive.contains,
        report_id_for=report_id_for,
        # M03 (QB-042): a partly unreadable archive suspends every
        # "article gone" deletion instead of deleting on a partial read.
        archive_incomplete=archive.incomplete_reasons,
    )
    stale = plan.to_delete
    if plan.archive_incomplete:
        print(f"::warning title=Arhiva incompleta::retentia NU sterge niciun raport cat timp arhiva "
              f"nu poate fi citita complet: {'; '.join(plan.archive_incomplete[:5])}")

    print()
    print("Retentie randuri derivate (events):")
    for line in plan.summary_lines() or ["      0  nimic de clasificat"]:
        print(line)
    if archive.files():
        print(f"  arhiva: {archive.stats.summary()}")
    else:
        print("  arhiva: niciun fisier gasit — nicio sursa arhivata nu poate fi confirmata")
    for decision in plan.unresolved[:10]:
        print(f"  NEREZOLVAT {decision.row_id}: {decision.detail}")
    if len(plan.unresolved) > 10:
        print(f"  ... si {len(plan.unresolved) - 10:,} alte randuri nerezolvate")

    # ---- TD-35 Stage 2: T1 -- ONE transaction, ONE commit -------------
    # Retention deletions, every report with its reconciled child rows,
    # every article link (first-seen preserved), and the staged manifest
    # + digest. Repository calls run in deferred-commit mode
    # (commit=False) and never commit on their own. Any exception rolls
    # the whole stage back: the previous output state stays intact and
    # this run stays 'started' until reconciliation marks it 'failed'.
    #
    # TD-35 Stage 1 (owner decision D8) still applies inside T1: an
    # unchanged report (`report-content-v1`) inherits its first-seen
    # created_at / detection_time.
    first_seen: Counter = Counter()
    links = [(event.evidence[0].article_id, event.event_id, ArticleEventRelation.CREATES.value)
             for event in reports]
    t1_started = time.perf_counter()
    try:
        # T1 is opened EXPLICITLY (manifest-v2): a run that writes and
        # deletes nothing (e.g. only retained reports) must still stage its
        # manifest inside a transaction, and the first-seen reads below now
        # share T1's snapshot. Still one transaction, one commit.
        run_ledger._begin_own_transaction(conn, "T1")
        if stale:
            delete_event_reports(conn, stale)
        for event in reports:
            first_seen[preserve_report_first_seen(repo.get(event.event_id), event)] += 1
            repo.save(event, commit=False)
            repo.link_article(ArticleEventLink(
                article_id=event.evidence[0].article_id,
                event_id=event.event_id,
                relation=ArticleEventRelation.CREATES,
            ), commit=False)
        # populate-manifest-v2: built HERE, after the writes and deletions,
        # inside T1 -- it describes the complete `events` state fusion
        # will consume: produced, retained (with retention's keep verdict)
        # and deleted (with its delete verdict). Anything it cannot account
        # for raises and rolls T1 back.
        manifest = run_ledger.build_manifest_v2(
            conn, reports, {d.row_id: d.verdict for d in plan.decisions}, links)
        staged_digest = run_ledger.stage_output(conn, run_id, manifest)
        conn.commit()                                  # <-- the only commit of stage output
    except Exception as exc:                           # noqa: BLE001 -- roll back, report, fail
        conn.rollback()
        conn.close()
        print(f"EROARE T1 ({type(exc).__name__}: {exc}). Tranzactia a fost anulata; "
              f"rularea {run_id} ramane 'started' pana la reconciliere.")
        return 1
    t1_seconds = time.perf_counter() - t1_started
    print(f"Primul-vazut ({REPORT_CONTENT_RECIPE}): "
          f"{first_seen['unchanged']:,} pastrate (continut neschimbat), "
          f"{first_seen['changed']:,} continut schimbat (ceas nou), "
          f"{first_seen['new']:,} noi")
    print(f"T1 comis in {t1_seconds:.2f}s; digest {staged_digest}")

    # ---- TD-35 Stage 2: T2 -- separate post-commit confirmation ------
    state = run_ledger.confirm_run(conn, run_id)
    print(f"T2: rularea {run_id} -> {state}")

    # M09 (P15, run-metrics-v1): counts only, for the run health summary. No-op off a runner.
    from src.pipeline.run_metrics import write_stage_counts
    write_stage_counts("s02", {"events_deleted": len(stale), "events_preserved": len(plan.to_keep)})

    conn.close()
    size_after = os.path.getsize(args.db)
    print(f"SCRIS: {len(reports):,} rapoarte de eveniment"
          + (f", {len(stale):,} randuri sterse cu dovada" if stale else "")
          + (f", {len(plan.to_keep):,} pastrate" if plan.to_keep else ""))
    print(f"Marime dupa: {size_after / 1024 / 1024:.2f} MB "
          f"(+{(size_after - size_before) / 1024 / 1024:.2f} MB)")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        raise SystemExit(main())
