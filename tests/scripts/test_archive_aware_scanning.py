"""
tests/scripts/test_archive_aware_scanning.py
-----------------------------------------------------------
TD-20 T5 — archive-aware event source scanning.

THE FAILURE CHAIN THIS CLOSES
-----------------------------
`archive_old_articles.py` moves old articles out of `articles`;
`load_articles_with_entities` scans only `articles`; so an archived
article is absent from extraction and its report is never regenerated.
PR #3 fixed the retention half (an archived article's report is now
KEPT) but not the scan half, which is what T5 supplies.

THE TWO THINGS THESE TESTS GUARD HARDEST
----------------------------------------
DEFAULT SAFETY. The scheduled production run must keep scanning the
active table only. `archive=None` is the pre-T5 path, `--include-archived`
is off by default, and both are asserted -- a regression there would
change an unattended production run.

NOTHING IS INVENTED. The archive record is `dict(row)` over `articles`
only, so it carries NO entity links. Entity ids come from
`article_entities`, which archiving never deletes (39,500 archived ids
still have rows there). An archived article with no entity rows is
CLASSIFIED and EXCLUDED, never guessed at from article text.

ISOLATION
---------
Every test builds a `tempfile` database and a `tempfile` archive
directory. Nothing reads or writes `data/`, the real archive, the
preserved T1 snapshots, or any operational file. Archive fixtures are
hashed before and after scanning and asserted byte-identical.
"""

import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.data_access.article_archive import ArticleArchive, archive_dir_for
from src.data_access.news_schema import initialize_news_schema

import scripts.populate_events as pe

ARTICLES_DDL = """
CREATE TABLE IF NOT EXISTS articles (
    article_id TEXT PRIMARY KEY, url TEXT, title TEXT, summary TEXT,
    source TEXT, category TEXT, published_at TEXT, collected_at TEXT,
    duplicate_group_id TEXT, duplicate_group_size INTEGER,
    companies_mentioned TEXT, tickers_mentioned TEXT, sectors TEXT,
    sentiment TEXT, impact TEXT, stored_at TEXT)
"""
ENTITIES_DDL = """
CREATE TABLE IF NOT EXISTS article_entities (
    article_id TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL)
"""


def archived_record(article_id, title="A title", summary="A summary",
                    source="Reuters", published_at="2026-06-01T10:00:00+00:00",
                    **extra):
    """A record in the writer's exact shape: a full `articles` row."""
    record = {"article_id": article_id, "url": None, "title": title,
              "summary": summary, "source": source, "category": None,
              "published_at": published_at, "collected_at": None,
              "duplicate_group_id": None, "duplicate_group_size": None,
              "companies_mentioned": None, "tickers_mentioned": None,
              "sectors": None, "sentiment": None, "impact": None,
              "stored_at": "2026-06-02T00:00:00+00:00"}
    record.update(extra)
    return record


class ScanCase(unittest.TestCase):
    """A disposable database plus a disposable archive directory."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="t5-")
        self.db_path = os.path.join(self.folder, "marketlens.db")
        self.archive_dir = os.path.join(self.folder, "archives")
        self.conn = sqlite3.connect(self.db_path)
        initialize_news_schema(self.conn)
        self.conn.execute(ARTICLES_DDL)
        self.conn.execute(ENTITIES_DDL)
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.folder)

    # -------------------------------------------------------- fixtures

    def live(self, article_id, title="A title", summary="A summary",
             source="Reuters", published_at="2026-08-01T10:00:00+00:00"):
        self.conn.execute(
            "INSERT INTO articles (article_id, title, summary, source, published_at)"
            " VALUES (?,?,?,?,?)",
            (article_id, title, summary, source, published_at))
        self.conn.commit()

    def entities(self, article_id, *entity_ids, entity_type="company"):
        for entity_id in entity_ids:
            self.conn.execute("INSERT INTO article_entities VALUES (?,?,?)",
                              (article_id, entity_type, entity_id))
        self.conn.commit()

    def archive_file(self, month, *records, raw_lines=()):
        os.makedirs(self.archive_dir, exist_ok=True)
        path = os.path.join(self.archive_dir, "articles_%s.jsonl.gz" % month)
        with gzip.open(path, "at", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            for line in raw_lines:
                handle.write(line + "\n")
        return path

    def broken_file(self, month, payload=b"this is not gzip at all"):
        os.makedirs(self.archive_dir, exist_ok=True)
        path = os.path.join(self.archive_dir, "articles_%s.jsonl.gz" % month)
        with open(path, "wb") as handle:
            handle.write(payload)
        return path

    def archive(self):
        return ArticleArchive(self.archive_dir)

    def scan(self, **kwargs):
        kwargs.setdefault("archive", self.archive())
        return pe.load_articles_from_sources(self.conn, **kwargs)

    def digests(self):
        if not os.path.isdir(self.archive_dir):
            return {}
        out = {}
        for name in sorted(os.listdir(self.archive_dir)):
            path = os.path.join(self.archive_dir, name)
            with open(path, "rb") as handle:
                out[name] = (os.path.getsize(path),
                             hashlib.sha256(handle.read()).hexdigest())
        return out

    def ids(self, rows):
        return sorted(row["article_id"] for row in rows)


# ======================================================================
# 1. Default behaviour unchanged
# ======================================================================

class DefaultBehaviourIsUnchanged(ScanCase):

    def test_archive_none_reads_only_the_active_table(self):
        self.live("a-live")
        self.entities("a-live", "AAPL")
        self.archive_file("2026-06", archived_record("a-arch"))
        self.entities("a-arch", "MSFT")
        rows, report = pe.load_articles_from_sources(self.conn)
        self.assertEqual(["a-live"], self.ids(rows))
        self.assertFalse(report.archive_available)
        self.assertEqual(0, report.archive_rows)

    def test_archive_none_matches_the_pre_t5_loader_exactly(self):
        for index in range(3):
            self.live("a-%d" % index)
            self.entities("a-%d" % index, "E%d" % index)
        legacy = pe.load_articles_with_entities(self.conn, None, None)
        rows, _ = pe.load_articles_from_sources(self.conn)
        self.assertEqual([r["article_id"] for r in legacy],
                         [r["article_id"] for r in rows])
        for original, returned in zip(legacy, rows):
            for key in ("title", "summary", "source_name", "published_at",
                        "_entity_ids"):
                self.assertEqual(original[key], returned[key])

    def test_the_cli_flag_is_off_by_default(self):
        """A regression here would change an unattended production run."""
        captured = {}
        import argparse
        original = argparse.ArgumentParser.parse_args

        def capture(parser, *args, **kwargs):
            captured.update({a.dest: a.default for a in parser._actions})
            raise SystemExit(0)

        argparse.ArgumentParser.parse_args = capture
        try:
            with self.assertRaises(SystemExit):
                pe.main()
        finally:
            argparse.ArgumentParser.parse_args = original
        self.assertIs(False, captured.get("include_archived"))
        self.assertIsNone(captured.get("archive_dir"))
        self.assertIs(False, captured.get("allow_incomplete_archive"))

    def test_limit_and_since_still_apply(self):
        self.live("a-old", published_at="2026-01-01T00:00:00+00:00")
        self.entities("a-old", "E1")
        self.live("a-new", published_at="2026-09-01T00:00:00+00:00")
        self.entities("a-new", "E2")
        rows, _ = pe.load_articles_from_sources(self.conn, since="2026-06-01")
        self.assertEqual(["a-new"], self.ids(rows))
        rows, _ = pe.load_articles_from_sources(self.conn, limit=1)
        self.assertEqual(1, len(rows))


# ======================================================================
# 2-3. Archive-aware mode, field preservation
# ======================================================================

class ArchiveAwareMode(ScanCase):

    def test_both_sources_are_read(self):
        self.live("a-live")
        self.entities("a-live", "AAPL")
        self.archive_file("2026-06", archived_record("a-arch"))
        self.entities("a-arch", "MSFT")
        rows, report = self.scan()
        self.assertEqual(["a-arch", "a-live"], self.ids(rows))
        self.assertEqual(1, report.active_rows)
        self.assertEqual(1, report.archive_rows)
        self.assertTrue(report.archive_available)
        self.assertTrue(report.complete)

    def test_required_fields_are_preserved(self):
        self.archive_file("2026-06", archived_record(
            "a-arch", title="Boeing wins contract", summary="A big one",
            source="Reuters", published_at="2026-06-03T08:30:00+00:00"))
        self.entities("a-arch", "BA")
        rows, _ = self.scan()
        row = rows[0]
        self.assertEqual("Boeing wins contract", row["title"])
        self.assertEqual("A big one", row["summary"])
        self.assertEqual("Reuters", row["source_name"])
        self.assertEqual(pe.parse_ts("2026-06-03T08:30:00+00:00"),
                         row["published_at"])
        self.assertEqual(["BA"], row["_entity_ids"])

    def test_published_at_is_parsed_like_a_live_row(self):
        self.archive_file("2026-06", archived_record("a-arch"))
        self.entities("a-arch", "BA")
        rows, _ = self.scan()
        self.assertIsNotNone(rows[0]["published_at"])
        self.assertTrue(hasattr(rows[0]["published_at"], "year"))

    def test_an_unparseable_published_at_becomes_none_not_an_error(self):
        self.archive_file("2026-06", archived_record("a-arch",
                                                     published_at="not a date"))
        self.entities("a-arch", "BA")
        rows, report = self.scan()
        self.assertIsNone(rows[0]["published_at"])
        self.assertTrue(report.complete)

    def test_archive_dir_resolution_follows_the_existing_convention(self):
        """`archive_dir_for` is the repository's rule; T5 does not invent one."""
        self.assertEqual(self.archive_dir, archive_dir_for(self.db_path))
        self.assertEqual(self.archive_dir,
                         ArticleArchive.for_database(self.db_path).archive_dir)


# ======================================================================
# 4. Entity relationships
# ======================================================================

class EntityRelationships(ScanCase):

    def test_entity_links_come_from_the_table_not_the_archive(self):
        """
        The archive record carries no entity data, so the table is the
        only authoritative source -- and archiving never deletes it.
        """
        self.archive_file("2026-06", archived_record("a-arch"))
        self.entities("a-arch", "MSFT", "AAPL")
        rows, _ = self.scan()
        self.assertEqual(["AAPL", "MSFT"], rows[0]["_entity_ids"])

    def test_an_archived_article_without_entities_is_classified_and_excluded(self):
        self.archive_file("2026-06", archived_record("a-noent"))
        rows, report = self.scan()
        self.assertEqual([], self.ids(rows))
        self.assertEqual(["a-noent"], report.missing_entity_links)

    def test_a_non_company_entity_does_not_count(self):
        """The existing loader filters on `entity_type='company'`."""
        self.archive_file("2026-06", archived_record("a-arch"))
        self.entities("a-arch", "SECTOR-X", entity_type="sector")
        rows, report = self.scan()
        self.assertEqual([], self.ids(rows))
        self.assertEqual(["a-arch"], report.missing_entity_links)

    def test_entities_are_fetched_in_batches_without_loss(self):
        """Guards the chunked IN-clause against an off-by-one."""
        expected = []
        for index in range(1100):
            article_id = "a-%04d" % index
            self.archive_file("2026-06", archived_record(article_id))
            self.entities(article_id, "E%04d" % index)
            expected.append(article_id)
        rows, report = self.scan()
        self.assertEqual(sorted(expected), self.ids(rows))
        self.assertEqual([], report.missing_entity_links)

    def test_a_record_with_no_usable_text_is_classified(self):
        self.archive_file("2026-06", archived_record("a-empty", title="",
                                                     summary="   "))
        self.entities("a-empty", "BA")
        rows, report = self.scan()
        self.assertEqual([], self.ids(rows))
        self.assertEqual(["a-empty"], report.missing_required_fields)

    def test_a_title_only_record_is_still_usable(self):
        self.archive_file("2026-06", archived_record("a-title", summary=""))
        self.entities("a-title", "BA")
        rows, report = self.scan()
        self.assertEqual(["a-title"], self.ids(rows))
        self.assertEqual([], report.missing_required_fields)


# ======================================================================
# 5-7. Duplicates, conflicts, determinism
# ======================================================================

class DuplicatesAndConflicts(ScanCase):

    def test_an_identical_record_in_both_sources_is_not_duplicated(self):
        self.live("a-same", published_at="2026-06-01T10:00:00+00:00")
        self.entities("a-same", "GOOG")
        self.archive_file("2026-06", archived_record(
            "a-same", published_at="2026-06-01T10:00:00+00:00"))
        rows, report = self.scan()
        self.assertEqual(["a-same"], self.ids(rows))
        self.assertEqual(1, report.cross_source_identical)
        self.assertEqual(0, report.cross_source_conflicting)
        self.assertEqual(pe.SOURCE_BOTH, rows[0]["_source"])

    def test_a_conflicting_record_is_reported_and_the_live_row_wins(self):
        self.live("a-conflict", title="LIVE title")
        self.entities("a-conflict", "AMZN")
        self.archive_file("2026-06", archived_record("a-conflict",
                                                     title="ARCHIVED title"))
        rows, report = self.scan()
        self.assertEqual(1, report.cross_source_conflicting)
        self.assertEqual("LIVE title", rows[0]["title"])
        self.assertEqual(pe.SOURCE_BOTH, rows[0]["_source"])
        conflict = next(c for c in report.conflicts
                        if c["kind"] == "active_vs_archive")
        self.assertEqual("a-conflict", conflict["article_id"])
        self.assertIn("active table wins", conflict["resolution"])

    def test_an_identical_duplicate_inside_the_archive_is_counted_once(self):
        record = archived_record("a-dup")
        self.archive_file("2026-06", record, record, record)
        self.entities("a-dup", "TSLA")
        rows, report = self.scan()
        self.assertEqual(["a-dup"], self.ids(rows))
        self.assertEqual(2, report.archive_duplicates_identical)
        self.assertEqual(0, report.archive_duplicates_conflicting)

    def test_a_divergent_duplicate_inside_the_archive_is_reported(self):
        self.archive_file("2026-06", archived_record("a-dup", title="First copy"),
                          archived_record("a-dup", title="Divergent copy"))
        self.entities("a-dup", "TSLA")
        rows, report = self.scan()
        self.assertEqual("First copy", rows[0]["title"])
        self.assertEqual(1, report.archive_duplicates_conflicting)
        conflict = next(c for c in report.conflicts
                        if c["kind"] == "archive_vs_archive")
        self.assertIn("sorted file order", conflict["resolution"])

    def test_a_difference_outside_the_extraction_fields_is_not_a_conflict(self):
        """`stored_at` differing is not something the extractor can see."""
        self.archive_file("2026-06",
                          archived_record("a-dup", stored_at="2026-06-02"),
                          archived_record("a-dup", stored_at="2026-06-09"))
        self.entities("a-dup", "TSLA")
        _rows, report = self.scan()
        self.assertEqual(1, report.archive_duplicates_identical)
        self.assertEqual(0, report.archive_duplicates_conflicting)

    def test_multiple_archive_files_are_read_in_deterministic_order(self):
        self.archive_file("2026-07", archived_record("a-dup", title="July copy"))
        self.archive_file("2026-06", archived_record("a-dup", title="June copy"))
        self.entities("a-dup", "TSLA")
        rows, report = self.scan()
        # Sorted filename order is chronological, so June wins.
        self.assertEqual("June copy", rows[0]["title"])
        self.assertEqual(2, report.files_seen)
        self.assertEqual(2, report.files_read)

    def test_repeated_scans_return_equivalent_results(self):
        self.live("a-live")
        self.entities("a-live", "AAPL")
        self.archive_file("2026-06", archived_record("a-1"),
                          archived_record("a-2"))
        self.archive_file("2026-07", archived_record("a-3"))
        for suffix in ("1", "2", "3"):
            self.entities("a-" + suffix, "E" + suffix)
        first, _ = self.scan()
        second, _ = self.scan()
        self.assertEqual([r["article_id"] for r in first],
                         [r["article_id"] for r in second])
        self.assertEqual([r["_source"] for r in first],
                         [r["_source"] for r in second])


# ======================================================================
# 8-10. Archive absence, damage, completeness semantics
# ======================================================================

class ArchiveAbsenceAndDamage(ScanCase):

    def test_a_missing_archive_directory_is_absence_not_failure(self):
        self.live("a-live")
        self.entities("a-live", "AAPL")
        self.assertFalse(os.path.isdir(self.archive_dir))
        rows, report = self.scan()
        self.assertEqual(["a-live"], self.ids(rows))
        self.assertFalse(report.archive_available)
        self.assertTrue(report.complete)
        self.assertEqual(0, report.files_seen)

    def test_an_empty_archive_directory_is_absence_not_failure(self):
        os.makedirs(self.archive_dir)
        self.live("a-live")
        self.entities("a-live", "AAPL")
        rows, report = self.scan()
        self.assertEqual(["a-live"], self.ids(rows))
        self.assertFalse(report.archive_available)
        self.assertTrue(report.complete)

    def test_malformed_json_is_counted_not_silently_skipped(self):
        self.archive_file("2026-06", archived_record("a-ok"),
                          raw_lines=["{not json", "[1,2,3]", ""])
        self.entities("a-ok", "BA")
        rows, report = self.scan()
        self.assertEqual(["a-ok"], self.ids(rows))
        self.assertEqual(2, report.malformed_lines)
        # A malformed LINE is a per-record loss, visible and counted;
        # the file was still read to the end, so the scan is complete.
        self.assertTrue(report.complete)

    def test_a_record_without_an_id_is_counted(self):
        record = archived_record("a-ok")
        bad = archived_record("x")
        del bad["article_id"]
        self.archive_file("2026-06", record, bad)
        self.entities("a-ok", "BA")
        _rows, report = self.scan()
        self.assertEqual(1, report.records_without_id)

    def test_an_unreadable_file_fails_the_scan_by_default(self):
        self.archive_file("2026-06", archived_record("a-ok"))
        self.entities("a-ok", "BA")
        self.broken_file("2026-07")
        with self.assertRaises(pe.IncompleteArchiveScan):
            self.scan()

    def test_an_unreadable_file_can_be_tolerated_explicitly(self):
        self.archive_file("2026-06", archived_record("a-ok"))
        self.entities("a-ok", "BA")
        self.broken_file("2026-07")
        rows, report = self.scan(require_complete_archive=False)
        self.assertEqual(["a-ok"], self.ids(rows))
        self.assertFalse(report.complete)
        self.assertEqual(1, len(report.files_unreadable))
        self.assertIn("SCANARE INCOMPLETA", report.summary())

    def test_a_truncated_gzip_member_is_reported(self):
        path = self.archive_file("2026-06", archived_record("a-ok"),
                                 archived_record("a-two"))
        with open(path, "rb") as handle:
            payload = handle.read()
        with open(path, "wb") as handle:
            handle.write(payload[:len(payload) // 2])
        self.entities("a-ok", "BA")
        _rows, report = self.scan(require_complete_archive=False)
        self.assertFalse(report.complete)

    def test_an_incomplete_scan_never_reports_complete_success(self):
        """The explicit requirement: no silent 'complete' on damage."""
        self.broken_file("2026-06")
        _rows, report = self.scan(require_complete_archive=False)
        self.assertFalse(report.complete)
        self.assertNotEqual(0, len(report.files_unreadable))


# ======================================================================
# 11-12. Provenance and source integrity
# ======================================================================

class ProvenanceAndIntegrity(ScanCase):

    def populate(self):
        self.live("a-live")
        self.entities("a-live", "AAPL")
        self.live("a-both", published_at="2026-06-01T10:00:00+00:00")
        self.entities("a-both", "GOOG")
        self.archive_file("2026-06", archived_record(
            "a-both", published_at="2026-06-01T10:00:00+00:00"))
        self.archive_file("2026-07", archived_record("a-arch"))
        self.entities("a-arch", "MSFT")

    def test_every_returned_record_carries_its_source(self):
        self.populate()
        rows, _ = self.scan()
        sources = {row["article_id"]: row["_source"] for row in rows}
        self.assertEqual(pe.SOURCE_ACTIVE, sources["a-live"])
        self.assertEqual(pe.SOURCE_ARCHIVE, sources["a-arch"])
        self.assertEqual(pe.SOURCE_BOTH, sources["a-both"])
        self.assertTrue(all(row.get("_source") for row in rows))

    def test_the_archive_directory_is_reported(self):
        self.populate()
        _rows, report = self.scan()
        self.assertEqual(self.archive_dir, report.archive_dir)

    def test_scanning_does_not_modify_the_archive_files(self):
        self.populate()
        before = self.digests()
        self.assertEqual(2, len(before))
        self.scan()
        self.scan()
        self.assertEqual(before, self.digests())

    def test_scanning_creates_no_new_archive_file(self):
        self.populate()
        before = sorted(os.listdir(self.archive_dir))
        self.scan()
        self.assertEqual(before, sorted(os.listdir(self.archive_dir)))

    def test_scanning_does_not_write_to_the_database(self):
        self.populate()
        counts_before = {
            table: self.conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
            for table in ("articles", "article_entities")}
        self.scan()
        counts_after = {
            table: self.conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
            for table in ("articles", "article_entities")}
        self.assertEqual(counts_before, counts_after)

    def test_no_event_row_is_created_by_scanning(self):
        """T5 reads sources. It generates no event, canonical or otherwise."""
        from src.data_access.event_repository import initialize_event_schema
        initialize_event_schema(self.conn)
        self.populate()
        self.scan()
        self.assertEqual(0, self.conn.execute(
            "SELECT COUNT(*) FROM events").fetchone()[0])


# ======================================================================
# 13-14. Compatibility with the earlier stages
# ======================================================================

class CompatibilityWithEarlierStages(ScanCase):

    def test_the_t4_identity_scheme_is_still_on_its_legacy_default(self):
        import inspect
        import scripts.fuse_events as fuse
        from src.events import identity
        self.assertEqual(
            identity.SCHEME_REPORT_SET,
            inspect.signature(fuse.persist).parameters["identity_scheme"].default)

    def test_t4_retention_still_protects_identity_evidence(self):
        from src.events import retention
        self.assertEqual(set(), set(retention.CANONICAL_CASCADE_TABLES)
                         & set(retention.IDENTITY_EVIDENCE_TABLES))

    def test_the_archive_reader_keeps_its_pre_t5_api(self):
        """`records()` is additive; nothing existing changed shape."""
        archive = self.archive()
        for name in ("files", "available", "article_ids", "contains", "fetch",
                     "stats", "records"):
            self.assertTrue(hasattr(archive, name), name)

    def test_fetch_still_returns_the_reduced_feature_shape(self):
        self.archive_file("2026-06", archived_record("a-arch"))
        found = self.archive().fetch(["a-arch"])
        self.assertEqual({"a-arch"}, set(found))
        self.assertEqual("a-arch", found["a-arch"].article_id)
        self.assertFalse(hasattr(found["a-arch"], "title"))

    def test_records_exposes_the_full_row(self):
        self.archive_file("2026-06", archived_record("a-arch", title="Full row"))
        records = dict(self.archive().records())
        self.assertEqual("Full row", records["a-arch"]["title"])
        self.assertIn("stored_at", records["a-arch"])


if __name__ == "__main__":
    unittest.main()
