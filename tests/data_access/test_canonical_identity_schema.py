"""
tests/data_access/test_canonical_identity_schema.py
-----------------------------------------------------------
Tests for src/data_access/canonical_identity_schema.py (TD-20, Design D,
task T2).

T2 adds data structures and nothing else, so these tests are about two
things: that the migration cannot hurt a database that already holds
canonical events, and that the invariants Design D's safeguards depend
on are enforced by the schema rather than left to a caller's good
intentions.

THE TWO INVARIANTS THAT MATTER MOST
-----------------------------------
THE UNKNOWN-TIME GUARD: `compute_event_fingerprint` buckets time, and
`_time_bucket(None)` returns the literal string "unknown", so every
unknown-time event of one type and entity set lands in one bucket.
Measured across three corpora, 0.34-0.38% of canonical events collide
that way and EVERY colliding event is an `earnings` row with a NULL
`event_time`. An identity anchored on a fingerprint therefore requires
a known event time, and an event without one must stay EXPLICITLY
unresolved -- never merged into a guess.

LINEAGE IS NOT ONE-TO-ONE: a split has one predecessor and many
successors, a merge has many predecessors and one successor. A schema
that can only express old->new in a single column would silently lose
one side of each, so both shapes are tested for real.

Preservation is tested by content, not by row count alone: the point of
T2 is that the 137 production canonical ids would survive it untouched,
so the tests assert full-row equality before and after.
"""

import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.data_access.canonical_identity_schema import (
    IDENTITY_BASES,
    IDENTITY_STATUSES,
    RESOLUTION_STATES,
    ROLLBACK_STATEMENTS,
    SCHEMA_VERSION,
    TRANSITION_STATES,
    TRANSITION_TYPES,
    initialize_canonical_identity_schema,
    migrate_canonical_identity_schema,
    rollback_canonical_identity_schema,
)
from src.data_access.fusion_schema import initialize_fusion_schema

NOW = "2026-11-04T12:00:00+00:00"
T2_TABLES = ("canonical_event_identity", "canonical_event_transitions",
             "canonical_event_aliases")


def tables(conn):
    return {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def indexes(conn):
    return {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name IS NOT NULL")}


def add_transition(conn, transition_id, transition_type="merge",
                   reason="test reason", **extra):
    columns = {"transition_id": transition_id, "transition_type": transition_type,
               "reason": reason, "recorded_at": NOW}
    columns.update(extra)
    names = ", ".join(columns)
    marks = ", ".join("?" * len(columns))
    conn.execute("INSERT INTO canonical_event_transitions (%s) VALUES (%s)"
                 % (names, marks), tuple(columns.values()))


def add_edge(conn, transition_id, old_id, new_id=None, note=""):
    conn.execute(
        "INSERT INTO canonical_event_aliases (transition_id, old_canonical_event_id,"
        " new_canonical_event_id, recorded_at, note) VALUES (?,?,?,?,?)",
        (transition_id, old_id, new_id, NOW, note))


def seed_canonical_event(conn, canonical_id, fingerprint="evt-seed",
                         event_time="2026-08-01T10:00:00+00:00"):
    """A canonical event in the shape `fuse_events.persist()` writes."""
    conn.execute("""
        INSERT INTO canonical_events (
            canonical_event_id, event_type, category, subtype, title,
            geography_json, attributes_json, first_reported_at, last_updated_at,
            event_time, lifecycle_state, corroboration_state,
            independent_source_count, total_report_count, has_contradictions,
            quality_confidence, fingerprint
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (canonical_id, "earnings", "corporate", None, "Seed event", None, "{}",
          "2026-08-01T09:00:00+00:00", "2026-08-01T09:30:00+00:00", event_time,
          "confirmed", "single_source", 0, 1, 0, 0.5, fingerprint))


class FreshInitialization(unittest.TestCase):
    """A new database gets the tables, the indexes and nothing else."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")

    def tearDown(self):
        self.conn.close()

    def test_initialize_creates_all_three_tables(self):
        initialize_canonical_identity_schema(self.conn)
        for table in T2_TABLES:
            self.assertIn(table, tables(self.conn))

    def test_initialize_creates_the_query_indexes(self):
        initialize_canonical_identity_schema(self.conn)
        present = indexes(self.conn)
        for name in ("ux_cea_edge", "idx_cea_old", "idx_cea_new", "idx_cea_transition",
                     "idx_cet_type", "idx_cet_state", "idx_cei_resolution",
                     "idx_cei_fingerprint", "idx_cei_status"):
            self.assertIn(name, present, name)

    def test_fusion_schema_initializer_includes_the_t2_tables(self):
        """The wiring: existing callers get the new tables with no extra step."""
        initialize_fusion_schema(self.conn)
        for table in T2_TABLES:
            self.assertIn(table, tables(self.conn))

    def test_schema_version_is_declared(self):
        self.assertTrue(SCHEMA_VERSION)

    def test_migrate_is_the_same_callable_as_initialize(self):
        """All three tables are new, so migration IS initialization."""
        self.assertIs(migrate_canonical_identity_schema,
                      initialize_canonical_identity_schema)


class Idempotency(unittest.TestCase):
    """Running the migration again must change nothing at all."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_canonical_identity_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_repeated_initialization_does_not_raise(self):
        for _ in range(3):
            initialize_canonical_identity_schema(self.conn)

    def test_repeated_initialization_preserves_the_schema_exactly(self):
        before = sorted(self.conn.execute(
            "SELECT type, name, sql FROM sqlite_master").fetchall())
        initialize_canonical_identity_schema(self.conn)
        initialize_canonical_identity_schema(self.conn)
        after = sorted(self.conn.execute(
            "SELECT type, name, sql FROM sqlite_master").fetchall())
        self.assertEqual(before, after)

    def test_repeated_initialization_preserves_rows(self):
        add_transition(self.conn, "tr-1")
        add_edge(self.conn, "tr-1", "ce-old", "ce-new")
        self.conn.commit()
        initialize_canonical_identity_schema(self.conn)
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_transitions").fetchone()[0])
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_aliases").fetchone()[0])


class MigrationOverExistingCanonicalEvents(unittest.TestCase):
    """
    The case that matters in production: a database that already holds
    canonical events. Nothing about them may change.
    """

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        # A pre-T2 database: fusion schema as it was, with rows in it.
        initialize_fusion_schema(self.conn)
        rollback_canonical_identity_schema(self.conn)   # back to pre-T2 shape
        for index, canonical_id in enumerate(("ce-aaa", "ce-bbb", "ce-ccc")):
            seed_canonical_event(self.conn, canonical_id,
                                 fingerprint="evt-%d" % index)
        self.conn.execute(
            "INSERT INTO canonical_event_reports (canonical_event_id, report_id)"
            " VALUES ('ce-aaa','evt-r1')")
        self.conn.commit()
        self.before = self.conn.execute(
            "SELECT * FROM canonical_events ORDER BY canonical_event_id").fetchall()
        self.before_links = self.conn.execute(
            "SELECT * FROM canonical_event_reports ORDER BY 1,2").fetchall()

    def tearDown(self):
        self.conn.close()

    def test_pre_t2_database_really_lacked_the_tables(self):
        """Guards the fixture: otherwise the migration test proves nothing."""
        for table in T2_TABLES:
            self.assertNotIn(table, tables(self.conn))

    def test_migration_adds_the_tables(self):
        migrate_canonical_identity_schema(self.conn)
        for table in T2_TABLES:
            self.assertIn(table, tables(self.conn))

    def test_existing_canonical_rows_are_byte_for_byte_unchanged(self):
        migrate_canonical_identity_schema(self.conn)
        after = self.conn.execute(
            "SELECT * FROM canonical_events ORDER BY canonical_event_id").fetchall()
        self.assertEqual(self.before, after)

    def test_existing_report_links_are_unchanged(self):
        migrate_canonical_identity_schema(self.conn)
        after = self.conn.execute(
            "SELECT * FROM canonical_event_reports ORDER BY 1,2").fetchall()
        self.assertEqual(self.before_links, after)

    def test_canonical_events_columns_are_not_altered(self):
        """
        Lifecycle metadata deliberately does NOT become columns here:
        `fuse_events.persist()` uses INSERT OR REPLACE naming the
        original columns, so an added column would be reset to its
        default by the next fusion run. See test_PersistCannotEraseLineage.
        """
        before = [row[1] for row in self.conn.execute(
            "PRAGMA table_info(canonical_events)")]
        migrate_canonical_identity_schema(self.conn)
        after = [row[1] for row in self.conn.execute(
            "PRAGMA table_info(canonical_events)")]
        self.assertEqual(before, after)

    def test_migration_creates_no_alias_and_no_identity_row(self):
        """No automatic alias creation, no automatic fingerprint merging."""
        migrate_canonical_identity_schema(self.conn)
        for table in T2_TABLES:
            self.assertEqual(0, self.conn.execute(
                "SELECT COUNT(*) FROM %s" % table).fetchone()[0], table)

    def test_migration_is_idempotent_over_existing_events(self):
        migrate_canonical_identity_schema(self.conn)
        migrate_canonical_identity_schema(self.conn)
        after = self.conn.execute(
            "SELECT * FROM canonical_events ORDER BY canonical_event_id").fetchall()
        self.assertEqual(self.before, after)


class PersistCannotEraseLineage(unittest.TestCase):
    """
    The measurement behind the design decision, kept as a regression
    test: a canonical row rewritten exactly as `fuse_events.persist()`
    rewrites it must not disturb what we recorded about its identity.
    """

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_fusion_schema(self.conn)
        seed_canonical_event(self.conn, "ce-aaa")
        self.conn.execute(
            "INSERT INTO canonical_event_identity (canonical_event_id, identity_basis,"
            " fingerprint, event_time_known, status, version, first_seen_at)"
            " VALUES ('ce-aaa','fingerprint','evt-seed',1,'superseded',2,?)", (NOW,))
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_insert_or_replace_on_canonical_events_leaves_identity_intact(self):
        seed_canonical_event_sql = """
            INSERT OR REPLACE INTO canonical_events (
                canonical_event_id, event_type, category, subtype, title,
                geography_json, attributes_json, first_reported_at, last_updated_at,
                event_time, lifecycle_state, corroboration_state,
                independent_source_count, total_report_count, has_contradictions,
                quality_confidence, fingerprint
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """
        self.conn.execute(seed_canonical_event_sql,
                          ("ce-aaa", "earnings", "corporate", None, "Re-fused", None,
                           "{}", "2026-08-01T09:00:00+00:00", "2026-08-02T09:30:00+00:00",
                           "2026-08-01T10:00:00+00:00", "confirmed", "corroborated",
                           2, 3, 0, 0.8, "evt-seed"))
        self.conn.commit()
        status, version = self.conn.execute(
            "SELECT status, version FROM canonical_event_identity"
            " WHERE canonical_event_id = 'ce-aaa'").fetchone()
        self.assertEqual("superseded", status)
        self.assertEqual(2, version)


class UnknownTimeGuard(unittest.TestCase):
    """An event whose time is unknown stays explicitly unresolved."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_canonical_identity_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def insert_identity(self, **columns):
        columns.setdefault("first_seen_at", NOW)
        names = ", ".join(columns)
        marks = ", ".join("?" * len(columns))
        self.conn.execute("INSERT INTO canonical_event_identity (%s) VALUES (%s)"
                          % (names, marks), tuple(columns.values()))

    def test_fingerprint_identity_with_known_time_is_accepted(self):
        self.insert_identity(canonical_event_id="ce-ok", identity_basis="fingerprint",
                             fingerprint="evt-1", event_time_known=1)
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_identity").fetchone()[0])

    def test_fingerprint_identity_with_unknown_time_is_rejected(self):
        """The guard. This is the 0.38% collision class, refused."""
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_identity(canonical_event_id="ce-bad",
                                 identity_basis="fingerprint",
                                 fingerprint="evt-1", event_time_known=0)

    def test_unresolved_unknown_time_is_representable(self):
        self.insert_identity(canonical_event_id="ce-u", identity_basis="unresolved",
                             resolution_state="unresolved_unknown_time",
                             unresolved_reason="event_time is NULL; fingerprint bucket "
                                               "would be 'unknown'",
                             event_time_known=0)
        row = self.conn.execute(
            "SELECT resolution_state, event_time_known, unresolved_reason"
            " FROM canonical_event_identity WHERE canonical_event_id='ce-u'").fetchone()
        self.assertEqual("unresolved_unknown_time", row[0])
        self.assertEqual(0, row[1])
        self.assertTrue(row[2])

    def test_unresolved_requires_a_stated_reason(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_identity(canonical_event_id="ce-u2",
                                 identity_basis="unresolved",
                                 resolution_state="unresolved_unknown_time",
                                 event_time_known=0)

    def test_unknown_time_state_requires_unknown_time(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_identity(canonical_event_id="ce-u3",
                                 identity_basis="unresolved",
                                 resolution_state="unresolved_unknown_time",
                                 unresolved_reason="inconsistent",
                                 event_time_known=1)

    def test_resolution_state_and_basis_must_agree(self):
        """`resolved` and basis `unresolved` cannot both hold."""
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_identity(canonical_event_id="ce-u4",
                                 identity_basis="unresolved",
                                 resolution_state="resolved",
                                 event_time_known=1)

    def test_legacy_report_set_identity_is_representable(self):
        """Every id issued before Design D has basis `report_set`."""
        self.insert_identity(canonical_event_id="ce-legacy",
                             identity_basis="report_set", event_time_known=1)
        self.assertEqual("report_set", self.conn.execute(
            "SELECT identity_basis FROM canonical_event_identity"
            " WHERE canonical_event_id='ce-legacy'").fetchone()[0])

    def test_report_set_identity_may_have_unknown_time(self):
        """
        The guard constrains the fingerprint basis only. A legacy id
        with an unknown event time is a fact about history, and the
        schema must be able to hold it.
        """
        self.insert_identity(canonical_event_id="ce-legacy2",
                             identity_basis="report_set", event_time_known=0)
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_identity"
            " WHERE canonical_event_id='ce-legacy2'").fetchone()[0])

    def test_rejects_unknown_enum_values(self):
        for column, value in (("identity_basis", "guessed"),
                              ("resolution_state", "maybe"),
                              ("status", "deleted")):
            with self.subTest(column=column):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.insert_identity(
                        canonical_event_id="ce-%s" % column,
                        **{"identity_basis": "report_set", column: value})

    def test_rejects_self_supersession(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_identity(canonical_event_id="ce-self",
                                 identity_basis="report_set",
                                 supersedes_canonical_event_id="ce-self")

    def test_declared_vocabularies_are_non_empty(self):
        for vocabulary in (IDENTITY_BASES, RESOLUTION_STATES, IDENTITY_STATUSES,
                           TRANSITION_TYPES, TRANSITION_STATES):
            self.assertTrue(vocabulary)


class MergeAndSplitLineage(unittest.TestCase):
    """Many-to-one and one-to-many must both round-trip without loss."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_canonical_identity_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_merge_records_every_predecessor(self):
        add_transition(self.conn, "tr-merge", "merge",
                       "three reports of one occurrence")
        for old in ("ce-1", "ce-2", "ce-3"):
            add_edge(self.conn, "tr-merge", old, "ce-merged")
        self.conn.commit()
        predecessors = [row[0] for row in self.conn.execute(
            "SELECT old_canonical_event_id FROM canonical_event_aliases"
            " WHERE new_canonical_event_id='ce-merged'"
            " ORDER BY old_canonical_event_id")]
        self.assertEqual(["ce-1", "ce-2", "ce-3"], predecessors)

    def test_split_records_every_successor(self):
        add_transition(self.conn, "tr-split", "split", "two distinct occurrences")
        for new in ("ce-s1", "ce-s2", "ce-s3"):
            add_edge(self.conn, "tr-split", "ce-source", new)
        self.conn.commit()
        successors = [row[0] for row in self.conn.execute(
            "SELECT new_canonical_event_id FROM canonical_event_aliases"
            " WHERE old_canonical_event_id='ce-source'"
            " ORDER BY new_canonical_event_id")]
        self.assertEqual(["ce-s1", "ce-s2", "ce-s3"], successors)

    def test_forward_and_reverse_resolution_both_work(self):
        add_transition(self.conn, "tr-m", "merge", "merge")
        add_edge(self.conn, "tr-m", "ce-a", "ce-z")
        add_edge(self.conn, "tr-m", "ce-b", "ce-z")
        add_transition(self.conn, "tr-s", "split", "split")
        add_edge(self.conn, "tr-s", "ce-z", "ce-p")
        add_edge(self.conn, "tr-s", "ce-z", "ce-q")
        self.conn.commit()
        forward = {row[0] for row in self.conn.execute(
            "SELECT new_canonical_event_id FROM canonical_event_aliases"
            " WHERE old_canonical_event_id='ce-z'")}
        reverse = {row[0] for row in self.conn.execute(
            "SELECT old_canonical_event_id FROM canonical_event_aliases"
            " WHERE new_canonical_event_id='ce-z'")}
        self.assertEqual({"ce-p", "ce-q"}, forward)
        self.assertEqual({"ce-a", "ce-b"}, reverse)

    def test_retirement_with_no_successor_is_representable(self):
        """A predecessor with no successor is recorded, not invented."""
        add_transition(self.conn, "tr-r", "supersession", "retired, no successor")
        add_edge(self.conn, "tr-r", "ce-gone", None)
        self.conn.commit()
        row = self.conn.execute(
            "SELECT old_canonical_event_id, new_canonical_event_id"
            " FROM canonical_event_aliases").fetchone()
        self.assertEqual("ce-gone", row[0])
        self.assertIsNone(row[1])

    def test_every_transition_type_is_accepted(self):
        for index, transition_type in enumerate(TRANSITION_TYPES):
            add_transition(self.conn, "tr-%d" % index, transition_type,
                           "exercising %s" % transition_type)
        self.conn.commit()
        self.assertEqual(len(TRANSITION_TYPES), self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_transitions").fetchone()[0])

    def test_transition_carries_reason_evidence_and_timestamp(self):
        add_transition(self.conn, "tr-e", "identity_correction",
                       "entity resolution corrected",
                       evidence_json='{"fingerprint":"evt-9","reports":2}',
                       recorded_by="owner", code_commit="deadbeef",
                       source_context="T4 dry run")
        self.conn.commit()
        row = self.conn.execute(
            "SELECT reason, evidence_json, recorded_at, recorded_by, code_commit,"
            " source_context FROM canonical_event_transitions"
            " WHERE transition_id='tr-e'").fetchone()
        self.assertEqual("entity resolution corrected", row[0])
        self.assertIn("evt-9", row[1])
        self.assertEqual(NOW, row[2])
        self.assertEqual("owner", row[3])
        self.assertEqual("deadbeef", row[4])
        self.assertEqual("T4 dry run", row[5])


class InvalidTransitionRejection(unittest.TestCase):
    """Invalid lineage is refused by the schema, not merely discouraged."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_canonical_identity_schema(self.conn)
        add_transition(self.conn, "tr-1")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_duplicate_edge_is_rejected(self):
        add_edge(self.conn, "tr-1", "ce-a", "ce-b")
        with self.assertRaises(sqlite3.IntegrityError):
            add_edge(self.conn, "tr-1", "ce-a", "ce-b")

    def test_duplicate_no_successor_edge_is_rejected(self):
        """
        A plain composite key would allow this, because SQLite treats
        each NULL as distinct. The COALESCE index closes that hole.
        """
        add_edge(self.conn, "tr-1", "ce-a", None)
        with self.assertRaises(sqlite3.IntegrityError):
            add_edge(self.conn, "tr-1", "ce-a", None)

    def test_same_edge_under_a_different_transition_is_allowed(self):
        """Two separate transitions may legitimately touch one id."""
        add_transition(self.conn, "tr-2", "split", "a later split")
        add_edge(self.conn, "tr-1", "ce-a", "ce-b")
        add_edge(self.conn, "tr-2", "ce-a", "ce-b")
        self.conn.commit()
        self.assertEqual(2, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_aliases").fetchone()[0])

    def test_self_alias_is_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            add_edge(self.conn, "tr-1", "ce-a", "ce-a")

    def test_duplicate_transition_id_is_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            add_transition(self.conn, "tr-1", "split", "different reason")

    def test_transition_without_a_reason_is_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            add_transition(self.conn, "tr-empty", "merge", "")

    def test_unknown_transition_type_is_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            add_transition(self.conn, "tr-weird", "teleport", "nope")

    def test_unknown_transition_state_is_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            add_transition(self.conn, "tr-state", "merge", "r", state="half-applied")

    def test_duplicate_identity_row_is_rejected(self):
        self.conn.execute(
            "INSERT INTO canonical_event_identity (canonical_event_id, identity_basis,"
            " first_seen_at) VALUES ('ce-x','report_set',?)", (NOW,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO canonical_event_identity (canonical_event_id,"
                " identity_basis, first_seen_at) VALUES ('ce-x','fingerprint',?)",
                (NOW,))

    def test_version_must_be_positive(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO canonical_event_identity (canonical_event_id,"
                " identity_basis, version, first_seen_at)"
                " VALUES ('ce-v','report_set',0,?)", (NOW,))

    def test_orphan_edge_is_rejected_when_foreign_keys_are_enforced(self):
        """
        The declared foreign key bites only with `PRAGMA foreign_keys =
        ON`, and that pragma is a NO-OP inside a transaction, so it has
        to be set on a clean connection. Documented because a caller
        who sets it mid-transaction will believe it took effect.
        """
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA foreign_keys = ON")
        initialize_canonical_identity_schema(conn)
        self.assertEqual(1, conn.execute("PRAGMA foreign_keys").fetchone()[0])
        with self.assertRaises(sqlite3.IntegrityError):
            add_edge(conn, "tr-does-not-exist", "ce-a", "ce-b")
            conn.commit()
        conn.close()


class RevertAndRollback(unittest.TestCase):
    """A transition can be un-applied, and T2 itself can be removed."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_canonical_identity_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_revert_keeps_the_row_and_records_why(self):
        add_transition(self.conn, "tr-1", "merge", "merged on fingerprint")
        add_edge(self.conn, "tr-1", "ce-a", "ce-b")
        self.conn.execute(
            "UPDATE canonical_event_transitions SET state='reverted', reverted_at=?,"
            " reverted_by='owner', revert_reason='merge was wrong'"
            " WHERE transition_id='tr-1'", (NOW,))
        self.conn.commit()
        row = self.conn.execute(
            "SELECT state, reverted_at, revert_reason FROM canonical_event_transitions"
            " WHERE transition_id='tr-1'").fetchone()
        self.assertEqual("reverted", row[0])
        self.assertEqual(NOW, row[1])
        self.assertEqual("merge was wrong", row[2])
        # The edges stay, so the reverted transition remains auditable.
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_aliases").fetchone()[0])

    def test_revert_without_a_timestamp_is_rejected(self):
        add_transition(self.conn, "tr-2", "merge", "r")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "UPDATE canonical_event_transitions SET state='reverted',"
                " revert_reason='x' WHERE transition_id='tr-2'")

    def test_revert_without_a_reason_is_rejected(self):
        add_transition(self.conn, "tr-3", "merge", "r")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "UPDATE canonical_event_transitions SET state='reverted',"
                " reverted_at=? WHERE transition_id='tr-3'", (NOW,))

    def test_rollback_removes_only_the_t2_tables(self):
        initialize_fusion_schema(self.conn)
        seed_canonical_event(self.conn, "ce-keep")
        self.conn.commit()
        before = self.conn.execute("SELECT * FROM canonical_events").fetchall()
        rollback_canonical_identity_schema(self.conn)
        remaining = tables(self.conn)
        for table in T2_TABLES:
            self.assertNotIn(table, remaining)
        self.assertIn("canonical_events", remaining)
        self.assertIn("canonical_event_reports", remaining)
        self.assertIn("fusion_decisions", remaining)
        self.assertEqual(before,
                         self.conn.execute("SELECT * FROM canonical_events").fetchall())

    def test_rollback_is_idempotent(self):
        rollback_canonical_identity_schema(self.conn)
        rollback_canonical_identity_schema(self.conn)

    def test_schema_can_be_reapplied_after_rollback(self):
        add_transition(self.conn, "tr-1")
        self.conn.commit()
        rollback_canonical_identity_schema(self.conn)
        initialize_canonical_identity_schema(self.conn)
        for table in T2_TABLES:
            self.assertIn(table, tables(self.conn))
        self.assertEqual(0, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_transitions").fetchone()[0])

    def test_rollback_statements_name_only_t2_tables(self):
        """Reading the constant is cheaper than trusting the function."""
        joined = " ".join(ROLLBACK_STATEMENTS)
        for table in T2_TABLES:
            self.assertIn(table, joined)
        for forbidden in ("canonical_events", "canonical_event_reports",
                          "fusion_decisions", "research_observations",
                          "event_studies", "signals"):
            self.assertNotIn("EXISTS %s" % forbidden, joined)


if __name__ == "__main__":
    unittest.main()
