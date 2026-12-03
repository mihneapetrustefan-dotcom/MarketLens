"""
tests/research/test_canonical_reference_integrity.py
-----------------------------------------------------------
TD-20 T3 — the canonical-event referential integrity checks added to
`scripts/audit_research_integrity.py`.

WHY THESE CHECKS EXIST
----------------------
`canonical_event_id` is stored as a durable key by three tables and
declared as a FOREIGN KEY by none. On the 2026-11-04 production
snapshot that left 1,166 of 1,303 observations, 1,166 of 1,303 event
studies and 421 of 545 signals pointing at a canonical event that no
longer exists -- and nothing in the system could see it, because the
join had never been written.

WHAT THESE TESTS GUARD MOST CAREFULLY
-------------------------------------
NULL IS NOT AN ORPHAN. `signals.event_id` is nullable while the other
two columns are NOT NULL. A NULL reference means "no event was
claimed", which is a different fact from "an event was claimed and is
gone". Counting the two together would inflate every report and send an
investigator hunting an event that never existed.

A SNAPSHOT MATCH IS NOT A RECOVERY. An id found in a preserved snapshot
is a CANDIDATE. Recovery is T6 and is not authorized, so a match must
not reduce the dangling count or imply the reference is fixed.

NOT ASSESSED IS NOT ZERO. With no snapshot given, the recovery-candidate
count is None, never 0: "we did not look" and "we looked and found
none" must not print the same way.

READ-ONLY. The audit already copies the database into memory before
checking it; these tests assert the file on disk is byte-identical
afterwards, and that seeded rows are untouched.
"""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.data_access.fusion_schema import initialize_fusion_schema
from src.data_access.impact_schema import initialize_impact_schema
from src.data_access.research_schema import initialize_research_schema
from src.data_access.signal_schema import initialize_signal_schema

import scripts.audit_research_integrity as audit
from tests.research.synthetic_ledger import SyntheticLedger

#: M02 (QB-202; D-NEW-CI-LEDGER option (a)): audit.audit() reads the default
#: ledger, so the whole module runs against a synthetic temporary ledger.
_SYNTHETIC_LEDGER = SyntheticLedger()


def setUpModule():
    _SYNTHETIC_LEDGER.start()


def tearDownModule():
    _SYNTHETIC_LEDGER.stop()

LIVE = "ce-live"
GONE = "ce-vanished"


def a_database(*, canonical_ids=(LIVE,), with_tables=True):
    """An in-memory database with the canonical and referencing tables."""
    conn = sqlite3.connect(":memory:")
    initialize_fusion_schema(conn)
    if with_tables:
        initialize_impact_schema(conn)
        initialize_research_schema(conn)
        initialize_signal_schema(conn)
    for canonical_id in canonical_ids:
        conn.execute("""
            INSERT INTO canonical_events (canonical_event_id, event_type, category,
                attributes_json, lifecycle_state, corroboration_state, fingerprint)
            VALUES (?,?,?,?,?,?,?)
        """, (canonical_id, "earnings", "corporate", "{}", "confirmed",
              "single_source", "evt-%s" % canonical_id))
    conn.commit()
    return conn


def reference(conn, table, event_id, suffix):
    audit._reference_row(conn, table, event_id, suffix)


def relationship(conn, table, **kwargs):
    return audit.canonical_reference_integrity(conn, **kwargs)[
        "relationships"]["%s.event_id" % table]


ALL_TABLES = ("research_observations", "event_studies", "signals")


class ValidReferences(unittest.TestCase):
    """A database whose references all resolve reads zero dangling."""

    def setUp(self):
        self.conn = a_database()
        for table in ALL_TABLES:
            reference(self.conn, table, LIVE, "ok")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_no_dangling_references(self):
        result = audit.canonical_reference_integrity(self.conn)
        self.assertEqual(0, result["total_dangling_rows"])

    def test_all_three_relationships_are_assessed(self):
        result = audit.canonical_reference_integrity(self.conn)
        self.assertEqual(3, result["relationships_assessed"])
        self.assertEqual(0, result["relationships_skipped"])

    def test_matched_rows_are_counted(self):
        for table in ALL_TABLES:
            with self.subTest(table=table):
                entry = relationship(self.conn, table)
                self.assertEqual(1, entry["total_rows"])
                self.assertEqual(1, entry["matched_rows"])
                self.assertEqual(0, entry["dangling_rows"])
                self.assertEqual(0.0, entry["dangling_percent_of_non_null"])

    def test_canonical_event_count_is_reported(self):
        result = audit.canonical_reference_integrity(self.conn)
        self.assertTrue(result["canonical_events_present"])
        self.assertEqual(1, result["canonical_event_count"])


class DanglingReferences(unittest.TestCase):
    """Each of the three relationships sees its own orphan."""

    def setUp(self):
        self.conn = a_database()
        for table in ALL_TABLES:
            reference(self.conn, table, LIVE, "ok")
            reference(self.conn, table, GONE, "bad")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_each_relationship_reports_its_dangling_row(self):
        for table in ALL_TABLES:
            with self.subTest(table=table):
                entry = relationship(self.conn, table)
                self.assertEqual(2, entry["total_rows"])
                self.assertEqual(1, entry["matched_rows"])
                self.assertEqual(1, entry["dangling_rows"])
                self.assertEqual(1, entry["dangling_distinct_ids"])

    def test_total_is_the_sum_across_relationships(self):
        self.assertEqual(3, audit.canonical_reference_integrity(
            self.conn)["total_dangling_rows"])

    def test_percentages_are_reported(self):
        entry = relationship(self.conn, "signals")
        self.assertEqual(50.0, entry["dangling_percent_of_non_null"])
        self.assertEqual(50.0, entry["dangling_percent_of_total"])

    def test_one_table_in_isolation_does_not_implicate_the_others(self):
        """A single orphan must locate itself, not light up all three."""
        conn = a_database()
        reference(conn, "signals", GONE, "bad")
        conn.commit()
        result = audit.canonical_reference_integrity(conn)
        self.assertEqual(1, result["relationships"]["signals.event_id"]["dangling_rows"])
        for table in ("research_observations", "event_studies"):
            self.assertEqual(0, result["relationships"]["%s.event_id" % table]
                             ["dangling_rows"])
        conn.close()


class NullReferences(unittest.TestCase):
    """NULL is an absent reference, never an orphan."""

    def setUp(self):
        self.conn = a_database()

    def tearDown(self):
        self.conn.close()

    def test_a_null_reference_is_counted_as_null(self):
        reference(self.conn, "signals", None, "null")
        self.conn.commit()
        entry = relationship(self.conn, "signals")
        self.assertEqual(1, entry["total_rows"])
        self.assertEqual(1, entry["null_references"])
        self.assertEqual(0, entry["non_null_references"])
        self.assertEqual(0, entry["dangling_rows"])

    def test_nulls_do_not_distort_the_dangling_percentage(self):
        """
        The percentage is of NON-NULL references, so adding NULLs must
        not dilute it. One real orphan out of one real reference is
        100%, however many NULLs sit beside it.
        """
        reference(self.conn, "signals", GONE, "bad")
        for index in range(8):
            reference(self.conn, "signals", None, "null-%d" % index)
        self.conn.commit()
        entry = relationship(self.conn, "signals")
        self.assertEqual(9, entry["total_rows"])
        self.assertEqual(8, entry["null_references"])
        self.assertEqual(1, entry["dangling_rows"])
        self.assertEqual(100.0, entry["dangling_percent_of_non_null"])
        self.assertAlmostEqual(11.11, entry["dangling_percent_of_total"], places=2)

    def test_nulls_and_orphans_are_reported_separately(self):
        reference(self.conn, "signals", LIVE, "ok")
        reference(self.conn, "signals", GONE, "bad")
        reference(self.conn, "signals", None, "null")
        self.conn.commit()
        entry = relationship(self.conn, "signals")
        self.assertEqual(1, entry["matched_rows"])
        self.assertEqual(1, entry["dangling_rows"])
        self.assertEqual(1, entry["null_references"])
        self.assertEqual(3, entry["total_rows"])


class EmptyAndMissingTables(unittest.TestCase):
    """Empty tables and absent optional tables are reported explicitly."""

    def test_empty_tables_read_zero_and_are_still_assessed(self):
        conn = a_database()
        result = audit.canonical_reference_integrity(conn)
        self.assertEqual(3, result["relationships_assessed"])
        self.assertEqual(0, result["total_dangling_rows"])
        for table in ALL_TABLES:
            entry = result["relationships"]["%s.event_id" % table]
            self.assertEqual(0, entry["total_rows"])
            self.assertEqual(0.0, entry["dangling_percent_of_non_null"])
            self.assertEqual([], entry["dangling_sample"])
        conn.close()

    def test_absent_referencing_tables_are_skipped_with_a_note(self):
        conn = a_database(with_tables=False)
        result = audit.canonical_reference_integrity(conn)
        self.assertEqual(0, result["relationships_assessed"])
        self.assertEqual(3, result["relationships_skipped"])
        for table in ALL_TABLES:
            entry = result["relationships"]["%s.event_id" % table]
            self.assertFalse(entry["table_present"])
            self.assertIn("absent", entry["note"])
        conn.close()

    def test_absent_canonical_events_is_not_reported_as_dangling(self):
        """
        Without `canonical_events`, nothing can resolve -- but calling
        that 2,753 orphans would blame the data for a missing table.
        """
        conn = sqlite3.connect(":memory:")
        initialize_impact_schema(conn)
        initialize_research_schema(conn)
        initialize_signal_schema(conn)
        reference(conn, "signals", LIVE, "ok")
        conn.commit()
        result = audit.canonical_reference_integrity(conn)
        self.assertFalse(result["canonical_events_present"])
        self.assertEqual(0, result["total_dangling_rows"])
        entry = result["relationships"]["signals.event_id"]
        self.assertEqual(1, entry["total_rows"])
        self.assertNotIn("dangling_rows", entry)
        self.assertIn("not assessable", entry["note"])
        conn.close()

    def test_an_empty_database_does_not_raise(self):
        conn = sqlite3.connect(":memory:")
        result = audit.canonical_reference_integrity(conn)
        self.assertFalse(result["canonical_events_present"])
        self.assertEqual(0, result["canonical_event_count"])
        self.assertEqual(3, result["relationships_skipped"])
        conn.close()


class DistinctCountsAndSamples(unittest.TestCase):
    """Rows and distinct ids are different numbers, and must stay so."""

    def setUp(self):
        self.conn = a_database()
        # Five rows, two distinct missing ids.
        for index in range(3):
            reference(self.conn, "signals", "ce-missing-a", "a%d" % index)
        for index in range(2):
            reference(self.conn, "signals", "ce-missing-b", "b%d" % index)
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_rows_and_distinct_ids_differ(self):
        entry = relationship(self.conn, "signals")
        self.assertEqual(5, entry["dangling_rows"])
        self.assertEqual(2, entry["dangling_distinct_ids"])

    def test_the_sample_is_distinct_and_sorted(self):
        entry = relationship(self.conn, "signals")
        self.assertEqual(["ce-missing-a", "ce-missing-b"], entry["dangling_sample"])

    def test_the_sample_is_deterministic_across_runs(self):
        first = relationship(self.conn, "signals")["dangling_sample"]
        second = relationship(self.conn, "signals")["dangling_sample"]
        self.assertEqual(first, second)

    def test_the_sample_is_capped(self):
        conn = a_database()
        for index in range(audit.DANGLING_SAMPLE_SIZE + 7):
            reference(conn, "signals", "ce-missing-%02d" % index, "s%d" % index)
        conn.commit()
        entry = relationship(conn, "signals")
        self.assertEqual(audit.DANGLING_SAMPLE_SIZE + 7,
                         entry["dangling_distinct_ids"])
        self.assertEqual(audit.DANGLING_SAMPLE_SIZE, len(entry["dangling_sample"]))
        # Lowest ids first, so the sample is reproducible.
        self.assertEqual(["ce-missing-00", "ce-missing-01", "ce-missing-02",
                          "ce-missing-03", "ce-missing-04"],
                         entry["dangling_sample"])
        conn.close()


class Classification(unittest.TestCase):
    """
    The four states the design distinguishes, kept distinguishable.
    Recoverability is never asserted from an id match alone.
    """

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.conn = a_database()
        reference(self.conn, "signals", GONE, "bad")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.folder)

    def snapshot_holding(self, *canonical_ids):
        path = os.path.join(self.folder, "snap-%s.db" % "-".join(canonical_ids or ["none"]))
        source = a_database(canonical_ids=canonical_ids)
        disk = sqlite3.connect(path)
        source.backup(disk)
        disk.close()
        source.close()
        return path

    def test_without_a_snapshot_recoverability_is_not_assessed(self):
        classification = relationship(self.conn, "signals")["classification"]
        self.assertIsNone(classification["recovery_candidates_in_snapshots"])
        self.assertIsNone(classification["no_evidence_found"])
        self.assertEqual([], classification["snapshots_assessed"])

    def test_a_snapshot_match_is_a_candidate_and_still_dangling(self):
        path = self.snapshot_holding(GONE)
        entry = relationship(self.conn, "signals", snapshot_paths=[path])
        self.assertEqual(1, entry["dangling_rows"])          # NOT reduced
        self.assertEqual(1, entry["classification"]["recovery_candidates_in_snapshots"])
        self.assertEqual(0, entry["classification"]["no_evidence_found"])

    def test_a_snapshot_without_the_id_leaves_it_unaccounted(self):
        path = self.snapshot_holding("ce-something-else")
        classification = relationship(
            self.conn, "signals", snapshot_paths=[path])["classification"]
        self.assertEqual(0, classification["recovery_candidates_in_snapshots"])
        self.assertEqual(1, classification["no_evidence_found"])

    def test_per_snapshot_matches_are_attributed(self):
        holding = self.snapshot_holding(GONE)
        empty = self.snapshot_holding("ce-other")
        classification = relationship(
            self.conn, "signals",
            snapshot_paths=[holding, empty])["classification"]
        self.assertEqual({holding: 1, empty: 0},
                         classification["per_snapshot_matches"])

    def test_an_unreadable_snapshot_is_reported_not_treated_as_empty(self):
        missing = os.path.join(self.folder, "does-not-exist.db")
        classification = relationship(
            self.conn, "signals", snapshot_paths=[missing])["classification"]
        self.assertIn(missing, classification["snapshots_unreadable"])
        self.assertEqual([], classification["snapshots_assessed"])
        # Nothing was assessed, so recoverability stays unassessed.
        self.assertIsNone(classification["recovery_candidates_in_snapshots"])

    def test_a_recorded_lineage_transition_is_reported(self):
        """
        T2's tables are empty in production, so this reads zero there.
        It is tested with a row present so that T4 inherits a working
        check rather than an untested one.
        """
        self.conn.execute("""
            INSERT INTO canonical_event_transitions (transition_id, transition_type,
                reason, recorded_at) VALUES ('tr-1','rename','re-fused',?)
        """, ("2026-11-04T12:00:00+00:00",))
        self.conn.execute("""
            INSERT INTO canonical_event_aliases (transition_id,
                old_canonical_event_id, new_canonical_event_id, recorded_at)
            VALUES ('tr-1',?,?,?)
        """, (GONE, "ce-renamed", "2026-11-04T12:00:00+00:00"))
        self.conn.commit()
        classification = relationship(self.conn, "signals")["classification"]
        self.assertEqual(1, classification["with_recorded_lineage_transition"])

    def test_an_explicitly_unresolved_identity_is_reported(self):
        self.conn.execute("""
            INSERT INTO canonical_event_identity (canonical_event_id, identity_basis,
                resolution_state, unresolved_reason, event_time_known, first_seen_at)
            VALUES (?, 'unresolved', 'unresolved_unknown_time',
                    'event_time is NULL', 0, ?)
        """, (GONE, "2026-11-04T12:00:00+00:00"))
        self.conn.commit()
        classification = relationship(self.conn, "signals")["classification"]
        self.assertEqual(1, classification["with_explicitly_unresolved_identity"])

    def test_lineage_classification_works_without_the_t2_tables(self):
        """A pre-T2 database must not make the check raise."""
        conn = a_database()
        conn.execute("DROP TABLE canonical_event_aliases")
        conn.execute("DROP TABLE canonical_event_identity")
        reference(conn, "signals", GONE, "bad")
        conn.commit()
        classification = relationship(conn, "signals")["classification"]
        self.assertEqual(0, classification["with_recorded_lineage_transition"])
        self.assertEqual(0, classification["with_explicitly_unresolved_identity"])
        conn.close()


class ReadOnlyBehaviour(unittest.TestCase):
    """The audit must not change what it audits."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "db.sqlite")
        source = a_database()
        for table in ALL_TABLES:
            reference(source, table, LIVE, "ok")
            reference(source, table, GONE, "bad")
        source.commit()
        disk = sqlite3.connect(self.path)
        source.backup(disk)
        disk.close()
        source.close()

    def tearDown(self):
        shutil.rmtree(self.folder)

    def test_the_audited_file_is_byte_identical_afterwards(self):
        with open(self.path, "rb") as handle:
            before = handle.read()
        report = audit.audit(audit.open_copy(self.path),
                             now=datetime.now(timezone.utc))
        self.assertIn("canonical_references", report)
        with open(self.path, "rb") as handle:
            self.assertEqual(before, handle.read())

    def test_seeded_rows_are_unchanged(self):
        audit.audit(audit.open_copy(self.path), now=datetime.now(timezone.utc))
        conn = sqlite3.connect(self.path)
        try:
            self.assertEqual(1, conn.execute(
                "SELECT COUNT(*) FROM canonical_events").fetchone()[0])
            for table in ALL_TABLES:
                self.assertEqual(2, conn.execute(
                    "SELECT COUNT(*) FROM %s" % table).fetchone()[0], table)
            ids = [row[0] for row in conn.execute(
                "SELECT event_id FROM signals ORDER BY event_id")]
            self.assertEqual(sorted([LIVE, GONE]), ids)
        finally:
            conn.close()

    def test_no_lineage_row_is_created_by_auditing(self):
        """The audit resolves nothing and records nothing."""
        audit.audit(audit.open_copy(self.path), now=datetime.now(timezone.utc))
        conn = sqlite3.connect(self.path)
        try:
            for table in ("canonical_event_aliases", "canonical_event_transitions",
                          "canonical_event_identity"):
                self.assertEqual(0, conn.execute(
                    "SELECT COUNT(*) FROM %s" % table).fetchone()[0], table)
        finally:
            conn.close()

    def test_a_snapshot_is_not_modified_either(self):
        snapshot = os.path.join(self.folder, "snap.db")
        source = a_database(canonical_ids=(GONE,))
        disk = sqlite3.connect(snapshot)
        source.backup(disk)
        disk.close()
        source.close()
        with open(snapshot, "rb") as handle:
            before = handle.read()
        audit.canonical_reference_integrity(
            audit.open_copy(self.path), snapshot_paths=[snapshot])
        with open(snapshot, "rb") as handle:
            self.assertEqual(before, handle.read())


class ReportIntegration(unittest.TestCase):
    """The new section is in the report, and the old contract is kept."""

    def setUp(self):
        self.conn = a_database()
        for table in ALL_TABLES:
            reference(self.conn, table, GONE, "bad")
        self.conn.commit()
        self.now = datetime.now(timezone.utc)

    def tearDown(self):
        self.conn.close()

    def test_the_report_carries_the_canonical_section(self):
        report = audit.audit(self.conn, now=self.now)
        self.assertIn("canonical_references", report)
        self.assertEqual(3, report["canonical_references"]["total_dangling_rows"])

    def test_existing_report_keys_are_preserved(self):
        report = audit.audit(self.conn, now=self.now)
        for key in ("subsystems", "phase_25_9d", "write_boundary_offenders",
                    "ledger", "findings", "clean"):
            self.assertIn(key, report)

    def test_dangling_references_are_not_findings_by_default(self):
        """
        The known historical orphans are not fixable before T6.
        Promoting them by default would change the exit code every
        existing caller relies on.
        """
        report = audit.audit(self.conn, now=self.now)
        self.assertEqual([], [name for name, _ in report["findings"]
                              if name.startswith("canonical_references.")])

    def test_the_flag_promotes_them_to_findings(self):
        report = audit.audit(self.conn, now=self.now,
                             fail_on_dangling_references=True)
        promoted = sorted(name for name, _ in report["findings"]
                          if name.startswith("canonical_references."))
        self.assertEqual([
            "canonical_references.event_studies.event_id",
            "canonical_references.research_observations.event_id",
            "canonical_references.signals.event_id",
        ], promoted)
        self.assertFalse(report["clean"])

    def test_the_flag_changes_nothing_when_there_are_no_orphans(self):
        conn = a_database()
        for table in ALL_TABLES:
            reference(conn, table, LIVE, "ok")
        conn.commit()
        report = audit.audit(conn, now=self.now, fail_on_dangling_references=True)
        self.assertEqual([], [name for name, _ in report["findings"]
                              if name.startswith("canonical_references.")])
        conn.close()

    def test_the_summary_notice_names_the_orphans(self):
        """A CLEAN verdict must not be readable as "no orphans"."""
        report = audit.audit(self.conn, now=self.now)
        notice = audit.dangling_reference_notice(report["canonical_references"])
        self.assertIn("3 DANGLING", notice)
        self.assertIn("not gated", notice)

    def test_no_notice_when_there_is_nothing_to_disclose(self):
        conn = a_database()
        report = audit.audit(conn, now=self.now)
        self.assertEqual("", audit.dangling_reference_notice(
            report["canonical_references"]))
        conn.close()

    def test_the_report_is_json_serialisable(self):
        report = audit.audit(self.conn, now=self.now)
        restored = json.loads(json.dumps(report, default=str))
        self.assertEqual(3, restored["canonical_references"]["total_dangling_rows"])

    def test_the_text_printer_runs_for_every_shape(self):
        """Covers the skipped, empty and populated branches."""
        for conn in (a_database(), a_database(with_tables=False), self.conn):
            audit.print_canonical_references(
                audit.canonical_reference_integrity(conn))


class NegativeControlsStillPass(unittest.TestCase):
    """The new checks come with controls, and the old ones still hold."""

    def test_every_negative_control_passes(self):
        outcomes = audit.negative_controls(datetime.now(timezone.utc))
        failed = [o["control"] for o in outcomes if not o["passed"]]
        self.assertEqual([], failed)

    def test_the_canonical_controls_are_present(self):
        controls = {o["control"] for o in
                    audit.negative_controls(datetime.now(timezone.utc))}
        for expected in (
                "detects a dangling research_observations.event_id",
                "detects a dangling event_studies.event_id",
                "detects a dangling signals.event_id",
                "counts a NULL reference as NULL, not as dangling",
                "valid canonical references read zero dangling",
                "a snapshot match is a recovery candidate, still dangling",
                "no snapshot given reports not-assessed, not zero"):
            self.assertIn(expected, controls)


if __name__ == "__main__":
    unittest.main()
