"""
tests/data_access/test_event_hydration_order.py
--------------------------------------------------
`EventRepository._hydrate` returns a report's child rows in an EXPLICIT
order (TD-35 review finding L-1).

Fusion reads these lists positionally (`evidence[0]`, the first PRIMARY
participant) while the content hash sorts them, so a reordering would change
fusion input without changing any digest. The order used to be whatever
SQLite's planner produced; it is now pinned to the primary-key order, which
is the order it already had.
"""

import inspect
import os
import sqlite3
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.data_access.event_repository import EventRepository, initialize_event_schema  # noqa: E402
from src.events.content_hash import report_content_hash  # noqa: E402
from src.events.extractor import EventExtractor  # noqa: E402


def base_event():
    return EventExtractor().extract_from_article(
        {"article_id": "a1", "title": "NVIDIA agrees to acquire Company Y for $2 billion", "summary": "Deal.",
         "source_name": "Reuters", "published_at": datetime(2026, 8, 3, 13, 5, tzinfo=timezone.utc)},
        entity_ids=["nvidia"])[0]


class TestHydrationOrder(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_event_schema(self.conn)
        self.repo = EventRepository(self.conn)
        self.event = base_event()
        self.repo.save(self.event)
        event_id = self.event.event_id
        # Extra child rows inserted in DESCENDING key order, so insertion order != key order.
        for entity in ("zeta", "mid", "alpha"):
            for role in ("secondary", "primary"):
                self.conn.execute("INSERT OR IGNORE INTO event_participants (event_id, entity_id, role, entity_type) "
                                  "VALUES (?,?,?,'company')", (event_id, entity, role))
        for article in ("z9", "m5", "a0"):
            self.conn.execute("INSERT INTO event_evidence (event_id, article_id, source_name, excerpt, is_syndicated) "
                              "VALUES (?,?,?,?,0)", (event_id, article, f"source-{article}", f"excerpt-{article}"))
        for key in ("z", "m", "a"):
            self.conn.execute("INSERT INTO event_instruments (event_id, instrument_id) VALUES (?,?)", (event_id, key))
            self.conn.execute("INSERT INTO event_sectors (event_id, sector_id) VALUES (?,?)", (event_id, key))
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_child_rows_come_back_in_primary_key_order(self):
        stored = self.repo.get(self.event.event_id)
        evidence = [e.article_id for e in stored.evidence]
        participants = [(p.entity_id, p.role.value) for p in stored.participants]
        self.assertEqual(evidence, sorted(evidence))
        self.assertEqual(participants, sorted(participants))
        self.assertEqual(stored.instrument_ids, sorted(stored.instrument_ids))
        self.assertEqual(stored.sector_ids, sorted(stored.sector_ids))
        self.assertEqual(evidence[0], "a0")                           # what fusion reads as evidence[0]
        self.assertEqual(stored.primary_entity_id(), "alpha")         # the first PRIMARY participant

    def test_order_is_stable_across_repeated_reads_and_does_not_change_the_content_hash(self):
        first, second = self.repo.get(self.event.event_id), self.repo.get(self.event.event_id)
        self.assertEqual([e.article_id for e in first.evidence], [e.article_id for e in second.evidence])
        self.assertEqual(report_content_hash(first), report_content_hash(second))

    def test_order_does_not_depend_on_the_query_plan(self):
        # An extra index offers the planner another way to answer the lookup;
        # an unordered query could then return rows in THAT index's order.
        self.conn.execute("CREATE INDEX test_evidence_by_source ON event_evidence (event_id, source_name DESC)")
        self.conn.execute("CREATE INDEX test_participants_by_role ON event_participants (event_id, role DESC)")
        self.conn.execute("ANALYZE")
        stored = self.repo.get(self.event.event_id)
        evidence = [e.article_id for e in stored.evidence]
        participants = [(p.entity_id, p.role.value) for p in stored.participants]
        self.assertEqual(evidence, sorted(evidence))
        self.assertEqual(participants, sorted(participants))

    def test_every_child_query_states_its_order(self):
        source = inspect.getsource(EventRepository._hydrate)
        for table, order in (("event_participants", "ORDER BY entity_id, role"),
                             ("event_evidence", "ORDER BY article_id"),
                             ("event_instruments", "ORDER BY instrument_id"),
                             ("event_sectors", "ORDER BY sector_id")):
            start = source.index(f"FROM {table}")
            self.assertIn(order, " ".join(source[start:start + 200].replace('"', " ").split()), table)


if __name__ == "__main__":
    unittest.main()
