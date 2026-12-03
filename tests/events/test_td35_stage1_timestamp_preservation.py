"""
tests/events/test_td35_stage1_timestamp_preservation.py
-------------------------------------------------------------
TD-35 Stage 1: re-runs must not erase first-seen evidence for unchanged
content (owner decision D8), with versioned equality recipes (Q1, Q2)
and the canonical `ingested_at` collection-clock semantics (Q3).

End-to-end cases run the real `populate_events`, `fuse_events` and
`migrate_news_to_canonical` code against DISPOSABLE SQLite files and
assert the PERSISTED values. No real database is opened.
"""

import contextlib
import copy
import importlib.util
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unicodedata
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import fuse_events  # noqa: E402
from scripts import populate_events  # noqa: E402
from src.data_access.event_repository import EventRepository, initialize_event_schema  # noqa: E402
from src.data_access.news_schema import initialize_news_schema  # noqa: E402
from src.domain.event_models import EventConfidence, ParticipationRole  # noqa: E402
from src.events import content_hash as ch  # noqa: E402
from src.events.extractor import EventExtractor  # noqa: E402
from src.news_database import NewsDatabase  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "migrate_news_to_canonical",
    os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "migrate_news_to_canonical.py"))
migrate_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migrate_mod)

UTC = timezone.utc
PUB = datetime(2026, 8, 3, 13, 5, tzinfo=UTC)
TITLE = "NVIDIA agrees to acquire Company Y for $2 billion"
SUMMARY = "The deal is expected to close next quarter."


def extract(**overrides):
    article = {"article_id": "a1", "title": TITLE, "summary": SUMMARY, "source_name": "Reuters",
               "published_at": PUB, "collected_at": "2026-08-04T11:58:44+00:00"}
    article.update(overrides)
    return EventExtractor().extract_from_article(article, entity_ids=["nvidia", "company-y"])[0]


# ======================================================================
# Q1 -- report-content-v1
# ======================================================================

class TestReportContentRecipe(unittest.TestCase):
    def test_recipe_is_versioned_in_the_hash(self):
        self.assertTrue(ch.report_content_hash(extract()).startswith("report-content-v1:sha256:"))
        self.assertEqual(ch.REPORT_CONTENT_RECIPE, "report-content-v1")
        self.assertEqual(ch.report_content_payload(extract())["recipe"], "report-content-v1")

    def test_two_extractions_of_the_same_article_hash_alike(self):
        a = extract()
        time.sleep(0.002)
        b = extract()
        self.assertNotEqual(a.detection_time, b.detection_time)
        self.assertNotEqual(a.event_id, b.event_id)          # extractor mints uuids
        self.assertEqual(ch.report_content_hash(a), ch.report_content_hash(b))

    def test_round_trip_through_the_repository_is_stable(self):
        event = extract()
        conn = sqlite3.connect(":memory:")
        initialize_event_schema(conn)
        repo = EventRepository(conn)
        repo.save(event)
        self.assertEqual(ch.report_content_hash(repo.get(event.event_id)), ch.report_content_hash(event))

    def test_volatile_metadata_is_excluded(self):
        base = extract()
        h = ch.report_content_hash(base)
        for field, value in (("detection_time", datetime(2030, 1, 1, tzinfo=UTC)),
                             ("created_at", datetime(2030, 1, 1, tzinfo=UTC)),
                             ("updated_at", datetime(2030, 1, 1, tzinfo=UTC)),
                             ("ingestion_time", datetime(2030, 1, 1, tzinfo=UTC)),
                             ("event_id", "evt-other"), ("fingerprint", "evt-x"), ("version", 9),
                             ("supersedes_event_id", "evt-y")):
            other = copy.deepcopy(base)
            setattr(other, field, value)
            self.assertEqual(ch.report_content_hash(other), h, field)

    def test_meaningful_changes_change_the_hash(self):
        base = extract()
        h = ch.report_content_hash(base)
        mutations = {
            "title": lambda e: setattr(e, "title", e.title + " (updated)"),
            "description": lambda e: setattr(e, "description", "Reported: something else"),
            "publication_time": lambda e: setattr(e, "publication_time", PUB + timedelta(seconds=1)),
            "event_time": lambda e: setattr(e, "event_time", PUB),
            "attributes": lambda e: e.attributes.update({"deal_value": 3.0}),
            "participant role": lambda e: setattr(e.participants[0], "role", ParticipationRole.AFFECTED),
            "participant removed": lambda e: e.participants.pop(),
            "evidence excerpt": lambda e: setattr(e.evidence[0], "excerpt", "different excerpt"),
            "confidence": lambda e: setattr(e, "confidence",
                                            EventConfidence(**{**{n: getattr(e.confidence, n)
                                                                  for n in EventConfidence.WEIGHTS},
                                                               "source_quality": 0.123})),
            "instrument_ids": lambda e: setattr(e, "instrument_ids", ["us_and_intl-nvda"]),
        }
        for name, mutate in mutations.items():
            other = copy.deepcopy(base)
            mutate(other)
            self.assertNotEqual(ch.report_content_hash(other), h, name)

    def test_unordered_lists_are_order_insensitive(self):
        base = extract()
        other = copy.deepcopy(base)
        other.participants.reverse()
        self.assertEqual(ch.report_content_hash(other), ch.report_content_hash(base))

    def test_float_rounding_policy(self):
        base = extract()
        tiny, real = copy.deepcopy(base), copy.deepcopy(base)
        base.participants[0].resolution_confidence = 0.9
        tiny.participants[0].resolution_confidence = 0.9 + 1e-9         # below 6 dp
        real.participants[0].resolution_confidence = 0.9 + 1e-5         # above 6 dp
        self.assertEqual(ch.report_content_hash(tiny), ch.report_content_hash(base))
        self.assertNotEqual(ch.report_content_hash(real), ch.report_content_hash(base))
        self.assertEqual(ch._norm(-0.0), 0.0)

    def test_unicode_is_nfc_normalised(self):
        composed = extract(title="Société Générale agrees to acquire Company Y")
        decomposed = extract(title=unicodedata.normalize("NFD", "Société Générale agrees to acquire Company Y"))
        self.assertEqual(ch.report_content_hash(composed), ch.report_content_hash(decomposed))

    def test_timezone_representation_does_not_matter_but_naive_is_refused(self):
        base = extract()
        other = copy.deepcopy(base)
        other.publication_time = PUB.astimezone(timezone(timedelta(hours=3)))
        self.assertEqual(ch.report_content_hash(other), ch.report_content_hash(base))
        with self.assertRaises(ValueError):
            ch._norm(datetime(2026, 8, 3, 13, 5))

    def test_non_finite_floats_are_refused(self):
        with self.assertRaises(ValueError):
            ch._norm(float("nan"))

    def test_identity_fingerprint_is_not_content_equality(self):
        base = extract()
        reworded = extract(title="NVIDIA to acquire Company Y in a $2 billion deal")
        self.assertEqual(base.fingerprint, reworded.fingerprint)                     # same identity
        self.assertNotEqual(ch.report_content_hash(base), ch.report_content_hash(reworded))


# ======================================================================
# Q2 -- fusion-decision-eq-v1
# ======================================================================

DECISION = {"canonical_event_id": "ce-1", "state": "same_event", "method": "structured_comparison",
            "candidate_count": 3, "score": 0.812345, "reason": "fusion score 0.812345 >= 0.75 (shared entities: x)"}


class TestFusionDecisionRecipe(unittest.TestCase):
    def test_identical_decisions_are_equal(self):
        self.assertTrue(ch.fusion_decisions_equal(DECISION, dict(DECISION)))

    def test_every_field_is_significant(self):
        for field, value in (("canonical_event_id", "ce-2"), ("state", "possible_same_event"),
                             ("method", "deterministic_blocking"), ("candidate_count", 4),
                             ("score", 0.81236), ("reason", "fusion score 0.81236 >= 0.75 (shared entities: x)")):
            self.assertFalse(ch.fusion_decisions_equal(DECISION, {**DECISION, field: value}), field)

    def test_score_precision_is_six_decimals(self):
        self.assertTrue(ch.fusion_decisions_equal(DECISION, {**DECISION, "score": 0.8123450000004}))
        self.assertFalse(ch.fusion_decisions_equal(DECISION, {**DECISION, "score": 0.812346}))
        self.assertFalse(ch.fusion_decisions_equal({**DECISION, "score": None}, {**DECISION, "score": 0.0}))
        self.assertTrue(ch.fusion_decisions_equal({**DECISION, "score": None}, {**DECISION, "score": None}))

    def test_recipe_is_versioned_in_the_key(self):
        self.assertEqual(ch.fusion_decision_key(**{k: DECISION[k] for k in DECISION})[0], "fusion-decision-eq-v1")


# ======================================================================
# Persistence through the real writers
# ======================================================================

class Fixture(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "fixture.db")
        NewsDatabase(self.db).close()
        conn = sqlite3.connect(self.db)
        initialize_news_schema(conn)
        initialize_event_schema(conn)
        conn.commit()
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def sql(self, statement, params=()):
        conn = sqlite3.connect(self.db)
        rows = conn.execute(statement, params).fetchall()
        conn.commit()
        conn.close()
        return rows

    def article(self, article_id, title, published="2026-08-03T13:05:00+00:00"):
        self.sql("INSERT INTO articles (article_id, url, title, summary, source, published_at, collected_at, "
                 "stored_at) VALUES (?,?,?,?,?,?,?,?)",
                 (article_id, "http://x/" + article_id, title, SUMMARY, "Reuters", published,
                  "2026-08-04T11:58:44+00:00", "2026-08-04T11:58:48+00:00"))
        self.sql("INSERT INTO article_entities (article_id, entity_type, entity_id) VALUES (?,?,?)",
                 (article_id, "company", "nvidia"))

    def cli(self, module, name):
        argv = sys.argv
        sys.argv = [name, "--db", self.db, "--max-db-mb", "500", "--apply"]
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = module.main()
            self.assertEqual(code, 0)
            return out.getvalue()
        finally:
            sys.argv = argv

    def report_clocks(self):
        return {r[0]: (r[1], r[2]) for r in self.sql(
            "SELECT ev.article_id, e.created_at, e.detection_time FROM events e "
            "JOIN event_evidence ev ON ev.event_id = e.event_id")}


class TestReportFirstSeen(Fixture):
    def test_unchanged_rerun_preserves_first_seen(self):
        self.article("a1", TITLE)
        self.cli(populate_events, "populate_events.py")
        first = self.report_clocks()
        time.sleep(0.01)
        out = self.cli(populate_events, "populate_events.py")
        self.assertEqual(self.report_clocks(), first)
        self.assertIn("1 pastrate", out)

    def test_changed_content_gets_fresh_clocks_and_unchanged_siblings_keep_theirs(self):
        self.article("a1", TITLE)
        self.article("a2", "NVIDIA to acquire Company Z in a $3 billion deal", "2026-08-03T15:00:00+00:00")
        self.cli(populate_events, "populate_events.py")
        first = self.report_clocks()
        ids_before = {r[0] for r in self.sql("SELECT event_id FROM events")}
        time.sleep(0.01)
        # Same article, same event type (same report id), different wording.
        self.sql("UPDATE articles SET title = ? WHERE article_id = 'a1'",
                 ("NVIDIA agrees to acquire Company Y for $2.1 billion",))
        out = self.cli(populate_events, "populate_events.py")
        after = self.report_clocks()
        self.assertEqual({r[0] for r in self.sql("SELECT event_id FROM events")}, ids_before)   # same ids
        self.assertGreater(after["a1"][0], first["a1"][0])          # changed content: new clock
        self.assertGreater(after["a1"][1], first["a1"][1])
        self.assertEqual(after["a2"], first["a2"])                  # unchanged sibling: preserved
        self.assertIn("1 continut schimbat", out)

    def test_identity_and_classification_unchanged_by_preservation(self):
        self.article("a1", TITLE)
        self.cli(populate_events, "populate_events.py")
        before = self.sql("SELECT event_id, event_type, fingerprint, title FROM events ORDER BY 1")
        self.cli(populate_events, "populate_events.py")
        self.assertEqual(self.sql("SELECT event_id, event_type, fingerprint, title FROM events ORDER BY 1"), before)


class TestFusionFirstSeen(Fixture):
    def setUp(self):
        super().setUp()
        self.article("a1", TITLE)
        self.article("a2", "NVIDIA to acquire Company Y in a $2 billion deal", "2026-08-03T15:00:00+00:00")
        self.cli(populate_events, "populate_events.py")
        self.cli(fuse_events, "fuse_events.py")
        self.first = dict(self.sql("SELECT decision_id, decided_at FROM fusion_decisions"))
        self.assertTrue(self.first)
        time.sleep(0.01)

    def decided(self):
        return dict(self.sql("SELECT decision_id, decided_at FROM fusion_decisions"))

    def test_unchanged_rerun_preserves_decided_at(self):
        out = self.cli(fuse_events, "fuse_events.py")
        self.assertEqual(self.decided(), self.first)
        self.assertIn(f"{len(self.first)} decided_at pastrat", out)

    def test_changed_decision_does_not_inherit_the_old_time(self):
        target = sorted(self.first)[0]
        self.sql("UPDATE fusion_decisions SET state = 'needs_review' WHERE decision_id = ?", (target,))
        self.cli(fuse_events, "fuse_events.py")
        after = self.decided()
        self.assertGreater(after[target], self.first[target])
        for other in self.first:
            if other != target:
                self.assertEqual(after[other], self.first[other])

    def test_score_change_beyond_six_decimals_is_a_change_below_is_not(self):
        a, b = sorted(self.first)[:2] if len(self.first) > 1 else (sorted(self.first)[0], None)
        self.sql("UPDATE fusion_decisions SET score = COALESCE(score, 0) + 0.01 WHERE decision_id = ?", (a,))
        if b:
            self.sql("UPDATE fusion_decisions SET score = score + 0.0000000001 WHERE decision_id = ? "
                     "AND score IS NOT NULL", (b,))
        self.cli(fuse_events, "fuse_events.py")
        after = self.decided()
        self.assertGreater(after[a], self.first[a])
        if b:
            self.assertEqual(after[b], self.first[b])

    def test_fusion_timeline_behaviour_is_unchanged(self):
        """D5: Stage 1 must NOT change fusion_timeline -- its occurred_at is still rewritten each run."""
        before = dict(self.sql("SELECT entry_id, occurred_at FROM fusion_timeline"))
        self.assertTrue(before)
        self.cli(fuse_events, "fuse_events.py")
        after = dict(self.sql("SELECT entry_id, occurred_at FROM fusion_timeline"))
        self.assertEqual(set(after), set(before))
        self.assertTrue(all(after[k] > before[k] for k in before))


# ======================================================================
# Q3 -- canonical ingested_at is the collection clock
# ======================================================================

class TestCanonicalIngestedAt(unittest.TestCase):
    LEGACY = """CREATE TABLE articles (article_id TEXT PRIMARY KEY, url TEXT NOT NULL, title TEXT,
        summary TEXT, source TEXT, category TEXT, published_at TEXT, collected_at TEXT,
        duplicate_group_id TEXT, duplicate_group_size INTEGER, companies_mentioned TEXT,
        tickers_mentioned TEXT, sectors TEXT, sentiment TEXT, impact TEXT, stored_at TEXT NOT NULL)"""

    def migrate(self, collected_at, stored_at="2026-08-04T11:58:48+00:00",
                published_at="2026-08-03T13:05:00+00:00"):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute(self.LEGACY)
        conn.execute("CREATE TABLE news_sources (source_id TEXT PRIMARY KEY, name TEXT NOT NULL, "
                     "source_type TEXT NOT NULL, url TEXT, active INTEGER NOT NULL DEFAULT 1)")
        initialize_news_schema(conn)
        conn.execute("INSERT INTO articles (article_id, url, title, summary, source, published_at, collected_at, "
                     "stored_at) VALUES ('a1','http://x/1','A headline','s','Reuters',?,?,?)",
                     (published_at, collected_at, stored_at))
        migrate_mod.migrate(conn, None, False, quiet=True)
        return conn.execute("SELECT ingested_at, published_at FROM news_articles WHERE article_id='a1'").fetchone()

    def test_valid_collection_time_is_carried_exactly(self):
        self.assertEqual(self.migrate("2026-08-04T11:58:44.546436+00:00")[0], "2026-08-04T11:58:44.546436+00:00")

    def test_non_utc_collection_time_is_normalised(self):
        self.assertEqual(self.migrate("2026-08-04T14:58:44+03:00")[0], "2026-08-04T11:58:44+00:00")

    def test_missing_collection_time_stays_null_and_stored_at_is_not_used(self):
        self.assertIsNone(self.migrate(None)[0])

    def test_published_at_is_never_substituted(self):
        row = self.migrate(None, published_at="2026-08-01T00:00:00+00:00")
        self.assertIsNone(row[0])
        self.assertEqual(row[1], "2026-08-01T00:00:00+00:00")

    def test_invalid_and_naive_collection_times_fail_closed(self):
        for bad in ("not-a-time", "", "2026-08-04T11:58:44"):
            self.assertIsNone(self.migrate(bad)[0], bad)

    def test_the_documented_meaning_is_collection(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..", "src", "domain", "news_models.py")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertNotIn("when WE first stored it", text)
        self.assertIn("collection clock", text)


if __name__ == "__main__":
    unittest.main()
