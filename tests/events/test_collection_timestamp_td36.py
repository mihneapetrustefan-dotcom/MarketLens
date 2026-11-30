"""
tests/events/test_collection_timestamp_td36.py
-------------------------------------------------
TD-36: the platform's collection time must reach `events.ingestion_time`.

Unit semantics of `platform_collection_time`, then end-to-end runs of
the real `scripts/populate_events.py` (and `scripts/fuse_events.py`)
against DISPOSABLE SQLite files in a temporary directory, asserting the
exact values PERSISTED in `events` -- not just the in-memory objects.
No real database is opened.
"""

import contextlib
import gzip
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import fuse_events  # noqa: E402
from scripts import populate_events  # noqa: E402
from src.data_access.event_repository import EventRepository, initialize_event_schema  # noqa: E402
from src.data_access.news_schema import initialize_news_schema  # noqa: E402
from src.events.extractor import EventExtractor, platform_collection_time  # noqa: E402
from src.news_database import NewsDatabase  # noqa: E402

UTC = timezone.utc
PUB = "2026-08-03T13:05:00+00:00"
COLLECTED = "2026-08-04T11:58:44.546436+00:00"
STORED = "2026-08-04T11:58:48.310346+00:00"
TITLE = "NVIDIA agrees to acquire Company Y for $2 billion"
SUMMARY = "The deal is expected to close next quarter."


class TestPlatformCollectionTimeSemantics(unittest.TestCase):
    def test_utc_string_is_propagated(self):
        self.assertEqual(platform_collection_time({"collected_at": COLLECTED}),
                         datetime(2026, 8, 4, 11, 58, 44, 546436, tzinfo=UTC))

    def test_non_utc_offset_string_is_normalised_to_utc(self):
        got = platform_collection_time({"collected_at": "2026-08-04T14:58:44+03:00"})
        self.assertEqual(got, datetime(2026, 8, 4, 11, 58, 44, tzinfo=UTC))
        self.assertEqual(got.utcoffset(), timedelta(0))

    def test_non_utc_aware_datetime_is_normalised(self):
        eastern = timezone(timedelta(hours=-4))
        got = platform_collection_time({"collected_at": datetime(2026, 8, 4, 7, 58, 44, tzinfo=eastern)})
        self.assertEqual(got, datetime(2026, 8, 4, 11, 58, 44, tzinfo=UTC))

    def test_z_suffix_is_accepted(self):
        self.assertEqual(platform_collection_time({"collected_at": "2026-08-04T11:58:44Z"}),
                         datetime(2026, 8, 4, 11, 58, 44, tzinfo=UTC))

    def test_missing_is_none(self):
        self.assertIsNone(platform_collection_time({}))
        self.assertIsNone(platform_collection_time({"collected_at": None, "ingested_at": None}))

    def test_invalid_is_none_not_fabricated(self):
        for bad in ("now", "", "2026-13-45T99:00:00+00:00", 1754308724, ["2026-08-04"]):
            self.assertIsNone(platform_collection_time({"collected_at": bad}), bad)

    def test_naive_timestamp_has_no_knowable_zone(self):
        self.assertIsNone(platform_collection_time({"collected_at": "2026-08-04T11:58:44"}))
        self.assertIsNone(platform_collection_time({"collected_at": datetime(2026, 8, 4, 11, 58)}))

    def test_stored_at_is_never_substituted(self):
        self.assertIsNone(platform_collection_time({"stored_at": STORED}))
        self.assertIsNone(platform_collection_time({"collected_at": None, "stored_at": STORED}))

    def test_published_at_is_never_substituted(self):
        self.assertIsNone(platform_collection_time({"published_at": PUB}))

    def test_canonical_ingested_at_takes_precedence(self):
        ingested = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)
        self.assertEqual(platform_collection_time({"ingested_at": ingested, "collected_at": COLLECTED}), ingested)

    def test_an_unreadable_canonical_value_is_not_masked_by_another_field(self):
        self.assertIsNone(platform_collection_time({"ingested_at": "garbage", "collected_at": COLLECTED}))

    def test_explicit_none_ingested_at_falls_through_to_collected_at(self):
        # Exactly what populate_events passes: "ingested_at": None plus the legacy field.
        self.assertEqual(platform_collection_time({"ingested_at": None, "collected_at": COLLECTED}),
                         datetime(2026, 8, 4, 11, 58, 44, 546436, tzinfo=UTC))


def _article(**extra):
    base = {"article_id": "a1", "title": TITLE, "summary": SUMMARY, "source_name": "Reuters",
            "published_at": datetime.fromisoformat(PUB)}
    base.update(extra)
    return base


class TestExtractionClocksStayDistinct(unittest.TestCase):
    def setUp(self):
        self.extractor = EventExtractor()

    def test_four_clocks(self):
        before = datetime.now(UTC)
        event = self.extractor.extract_from_article(_article(collected_at=COLLECTED), entity_ids=["nvidia"])[0]
        after = datetime.now(UTC)
        self.assertEqual(event.ingestion_time, datetime.fromisoformat(COLLECTED))
        self.assertEqual(event.publication_time, datetime.fromisoformat(PUB))           # unchanged
        self.assertTrue(before <= event.detection_time <= after)                         # extraction clock
        self.assertEqual(event.created_at, event.detection_time)
        self.assertNotEqual(event.detection_time, event.ingestion_time)

    def test_only_ingestion_differs_from_an_extraction_without_collection_time(self):
        with_time = self.extractor.extract_from_article(_article(collected_at=COLLECTED), entity_ids=["nvidia"])
        without = self.extractor.extract_from_article(_article(), entity_ids=["nvidia"])
        self.assertEqual(len(with_time), len(without))
        for a, b in zip(with_time, without):
            self.assertEqual((a.event_type, a.category, a.subtype, a.title, a.publication_time, a.fingerprint,
                              a.attributes, a.confidence.score(), [p.entity_id for p in a.participants]),
                             (b.event_type, b.category, b.subtype, b.title, b.publication_time, b.fingerprint,
                              b.attributes, b.confidence.score(), [p.entity_id for p in b.participants]))
            self.assertIsNotNone(a.ingestion_time)
            self.assertIsNone(b.ingestion_time)

    def test_canonical_representation_is_persisted_exactly(self):
        """A canonical-model article (ingested_at) extracted and saved via EventRepository."""
        ingested = datetime(2026, 8, 5, 9, 30, 15, tzinfo=UTC)
        event = self.extractor.extract_from_article(_article(ingested_at=ingested), entity_ids=["nvidia"])[0]
        conn = sqlite3.connect(":memory:")
        initialize_event_schema(conn)
        repo = EventRepository(conn)
        repo.save(event)
        conn.commit()
        stored = conn.execute("SELECT ingestion_time, publication_time FROM events WHERE event_id=?",
                              (event.event_id,)).fetchone()
        self.assertEqual(tuple(stored), (ingested.isoformat(), PUB))
        self.assertEqual(repo.get(event.event_id).ingestion_time, ingested)


class PopulateFixture(unittest.TestCase):
    """A disposable legacy database plus an `archives/` directory next to it."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "fixture.db")
        NewsDatabase(self.db).close()                      # the legacy `articles` table
        conn = sqlite3.connect(self.db)
        initialize_news_schema(conn)
        initialize_event_schema(conn)
        conn.commit()
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def insert_live(self, article_id, title, collected_at, stored_at=STORED, published_at=PUB, entity="nvidia"):
        conn = sqlite3.connect(self.db)
        conn.execute("INSERT INTO articles (article_id, url, title, summary, source, published_at, collected_at, "
                     "stored_at) VALUES (?,?,?,?,?,?,?,?)",
                     (article_id, "http://x/" + article_id, title, SUMMARY, "Reuters", published_at,
                      collected_at, stored_at))
        conn.execute("INSERT INTO article_entities (article_id, entity_type, entity_id) VALUES (?,?,?)",
                     (article_id, "company", entity))
        conn.commit()
        conn.close()

    def run_populate(self, *extra):
        argv = sys.argv
        sys.argv = ["populate_events.py", "--db", self.db, "--max-db-mb", "500", "--apply", *extra]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                return populate_events.main()
        finally:
            sys.argv = argv

    def persisted(self):
        conn = sqlite3.connect(self.db)
        rows = conn.execute("""SELECT ev.article_id, e.ingestion_time, e.publication_time, e.detection_time,
                                      e.created_at FROM events e JOIN event_evidence ev ON ev.event_id = e.event_id
                               ORDER BY ev.article_id""").fetchall()
        conn.close()
        return {r[0]: r[1:] for r in rows}


class TestLegacyPersistence(PopulateFixture):
    def test_valid_collected_at_is_persisted_exactly(self):
        self.insert_live("a1", TITLE, COLLECTED)
        self.assertEqual(self.run_populate(), 0)
        ingestion, publication, detection, created = self.persisted()["a1"]
        self.assertEqual(ingestion, COLLECTED)
        self.assertEqual(publication, PUB)
        self.assertNotEqual(detection, ingestion)
        self.assertEqual(detection, created)

    def test_non_utc_collected_at_is_persisted_as_utc(self):
        self.insert_live("a1", TITLE, "2026-08-04T14:58:44+03:00")
        self.run_populate()
        self.assertEqual(self.persisted()["a1"][0], "2026-08-04T11:58:44+00:00")

    def test_missing_collected_at_stays_null_and_stored_at_is_not_used(self):
        self.insert_live("a1", TITLE, None, stored_at=STORED)
        self.run_populate()
        self.assertIsNone(self.persisted()["a1"][0])

    def test_invalid_collected_at_stays_null(self):
        self.insert_live("a1", TITLE, "not-a-timestamp")
        self.run_populate()
        self.assertIsNone(self.persisted()["a1"][0])

    def test_naive_collected_at_stays_null(self):
        self.insert_live("a1", TITLE, "2026-08-04T11:58:44")
        self.run_populate()
        self.assertIsNone(self.persisted()["a1"][0])


class TestArchivedPersistence(PopulateFixture):
    def test_archived_article_collection_time_is_persisted(self):
        os.makedirs(os.path.join(self.dir, "archives"))
        record = {"article_id": "arch1", "url": "http://x/arch1", "title": TITLE, "summary": SUMMARY,
                  "source": "Reuters", "category": "stocks", "published_at": PUB, "collected_at": COLLECTED,
                  "stored_at": STORED, "sentiment": json.dumps({"score": 0.0})}
        with gzip.open(os.path.join(self.dir, "archives", "articles_2026-08.jsonl.gz"), "wt",
                       encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
        conn = sqlite3.connect(self.db)
        conn.execute("INSERT INTO article_entities (article_id, entity_type, entity_id) VALUES "
                     "('arch1','company','nvidia')")
        conn.commit()
        conn.close()
        # Archive-aware scanning is opt-in (TD-20 T5).
        self.assertEqual(self.run_populate("--include-archived"), 0)
        persisted = self.persisted()
        self.assertIn("arch1", persisted)
        self.assertEqual(persisted["arch1"][0], COLLECTED)
        self.assertEqual(persisted["arch1"][1], PUB)


class TestFusionUnchanged(unittest.TestCase):
    """Two fixtures identical except for collected_at: everything but the clocks must match."""

    def build(self, collected):
        fixture = PopulateFixture()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        fixture.insert_live("a1", TITLE, collected)
        fixture.insert_live("a2", "NVIDIA to acquire Company Y in a $2 billion deal",
                            collected, published_at="2026-08-03T15:00:00+00:00")
        self.assertEqual(fixture.run_populate(), 0)
        argv = sys.argv
        sys.argv = ["fuse_events.py", "--db", fixture.db, "--max-db-mb", "500", "--apply"]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fuse_events.main(), 0)
        finally:
            sys.argv = argv
        conn = sqlite3.connect(fixture.db)
        events = conn.execute("SELECT event_id, event_type, category, subtype, title, publication_time, "
                              "fingerprint, confidence_score, attributes_json, ingestion_time "
                              "FROM events ORDER BY event_id").fetchall()
        canonical = conn.execute("SELECT canonical_event_id, event_type, first_reported_at, total_report_count "
                                 "FROM canonical_events ORDER BY 1").fetchall()
        members = conn.execute("SELECT canonical_event_id, report_id FROM canonical_event_reports "
                               "ORDER BY 1, 2").fetchall()
        conn.close()
        return events, canonical, members

    def test_identity_classification_and_fusion_are_unchanged(self):
        events_a, canonical_a, members_a = self.build(COLLECTED)
        events_b, canonical_b, members_b = self.build(None)
        self.assertTrue(events_a)
        self.assertEqual([e[:-1] for e in events_a], [e[:-1] for e in events_b])   # all but ingestion_time
        self.assertEqual(canonical_a, canonical_b)
        self.assertEqual(members_a, members_b)
        self.assertTrue(all(e[-1] == COLLECTED for e in events_a))
        self.assertTrue(all(e[-1] is None for e in events_b))


if __name__ == "__main__":
    unittest.main()
