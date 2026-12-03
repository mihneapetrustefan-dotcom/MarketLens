"""
tests/events/test_canonical_identity_t4.py
-----------------------------------------------------------
TD-20 T4 — stable canonical event identity, transition recording, and
the retention protection for identity evidence.

THE PROPERTY THAT MATTERS MOST
------------------------------
Under the legacy scheme, attaching one more report to a group changes
the group's id, and four durable consumers store that id as a
persistent key. That is the mechanism that orphaned 1,166 of 1,303
research observations. The first test below is therefore the one to
read: the same occurrence, described by one more report, keeps its id.

THE GUARD
---------
`_time_bucket(None)` returns the literal string "unknown", so every
unknown-time event sharing a type and entity set collapses into one
bucket -- a measured 0.34-0.38% collision rate across three corpora, in
which every colliding event was an `earnings` row with a NULL
`event_time`. An unknown event time must therefore produce an
EXPLICITLY UNRESOLVED identity, never a fingerprint-anchored one and
never a placeholder bucket.

WHAT THESE TESTS DELIBERATELY DO NOT ASSERT
-------------------------------------------
That the pipeline uses the new scheme. It does not: `fuse_events`
defaults to `report_set`, because switching the default would remap the
137 live canonical ids on the next scheduled run. `LegacyDefaultIsKept`
asserts that default, and it is a feature rather than an omission.

ISOLATION
---------
Every test uses `:memory:` or a `tempfile` database. Nothing reads or
writes `data/`, the preserved T1 snapshots, or any operational file.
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

from src.data_access.event_repository import initialize_event_schema
from src.data_access.fusion_schema import initialize_fusion_schema
from src.events import identity, retention

import scripts.fuse_events as fuse

NOW = datetime(2026, 11, 4, 12, 0, 0, tzinfo=timezone.utc)
KNOWN_TIME = datetime(2026, 8, 1, 10, 0, 0, tzinfo=timezone.utc)


def a_database():
    conn = sqlite3.connect(":memory:")
    initialize_event_schema(conn)
    initialize_fusion_schema(conn)
    return conn


def a_canonical_row(conn, canonical_id, *, fingerprint="evt-fp", reports=()):
    conn.execute("""
        INSERT OR REPLACE INTO canonical_events (
            canonical_event_id, event_type, category, attributes_json,
            lifecycle_state, corroboration_state, fingerprint)
        VALUES (?,?,?,?,?,?,?)
    """, (canonical_id, "earnings", "corporate", "{}", "confirmed",
          "single_source", fingerprint))
    for report_id in reports:
        conn.execute("INSERT OR IGNORE INTO canonical_event_reports "
                     "(canonical_event_id, report_id) VALUES (?,?)",
                     (canonical_id, report_id))


def an_event_report(conn, report_id):
    conn.execute("INSERT OR REPLACE INTO events (event_id, event_type, category) "
                 "VALUES (?,?,?)", (report_id, "earnings", "corporate"))


# ======================================================================
# 1-3. Stable identity, unknown time, stability across runs
# ======================================================================

class StableIdentityGeneration(unittest.TestCase):

    def test_adding_a_report_does_not_change_the_id(self):
        """The defect this whole task exists to remove."""
        one = identity.assign_identity(
            report_ids=["r1"], fingerprint="evt-abc", event_time=KNOWN_TIME,
            scheme=identity.SCHEME_FINGERPRINT)
        two = identity.assign_identity(
            report_ids=["r1", "r2"], fingerprint="evt-abc", event_time=KNOWN_TIME,
            scheme=identity.SCHEME_FINGERPRINT)
        three = identity.assign_identity(
            report_ids=["r1", "r2", "r3"], fingerprint="evt-abc",
            event_time=KNOWN_TIME, scheme=identity.SCHEME_FINGERPRINT)
        self.assertEqual(one.canonical_event_id, two.canonical_event_id)
        self.assertEqual(one.canonical_event_id, three.canonical_event_id)

    def test_the_legacy_scheme_does_change_the_id(self):
        """The contrast, so the fix is measured against the defect."""
        one = identity.assign_identity(report_ids=["r1"],
                                       scheme=identity.SCHEME_REPORT_SET)
        two = identity.assign_identity(report_ids=["r1", "r2"],
                                       scheme=identity.SCHEME_REPORT_SET)
        self.assertNotEqual(one.canonical_event_id, two.canonical_event_id)

    def test_a_different_occurrence_gets_a_different_id(self):
        a = identity.assign_identity(report_ids=["r1"], fingerprint="evt-aaa",
                                     event_time=KNOWN_TIME,
                                     scheme=identity.SCHEME_FINGERPRINT)
        b = identity.assign_identity(report_ids=["r1"], fingerprint="evt-bbb",
                                     event_time=KNOWN_TIME,
                                     scheme=identity.SCHEME_FINGERPRINT)
        self.assertNotEqual(a.canonical_event_id, b.canonical_event_id)

    def test_identity_is_stable_across_repeated_derivation(self):
        ids = {identity.assign_identity(
            report_ids=["r2", "r1"], fingerprint="evt-abc", event_time=KNOWN_TIME,
            scheme=identity.SCHEME_FINGERPRINT).canonical_event_id
            for _ in range(5)}
        self.assertEqual(1, len(ids))

    def test_report_order_does_not_matter(self):
        a = identity.assign_identity(report_ids=["r1", "r2"],
                                     scheme=identity.SCHEME_REPORT_SET)
        b = identity.assign_identity(report_ids=["r2", "r1"],
                                     scheme=identity.SCHEME_REPORT_SET)
        self.assertEqual(a.canonical_event_id, b.canonical_event_id)

    def test_the_legacy_formula_is_byte_for_byte_the_old_one(self):
        """Guards against a silent reformulation of existing ids."""
        for reports in (["r1"], ["r1", "r2"], ["z", "a", "m"]):
            self.assertEqual(fuse.canonical_id_for(reports),
                             identity.report_set_identity(reports))

    def test_an_unknown_scheme_is_refused(self):
        with self.assertRaises(identity.TransitionRejected):
            identity.assign_identity(report_ids=["r1"], scheme="vibes")

    def test_an_identity_needs_at_least_one_report(self):
        with self.assertRaises(identity.TransitionRejected):
            identity.assign_identity(report_ids=[], scheme=identity.SCHEME_REPORT_SET)


class UnknownTimeStaysUnresolved(unittest.TestCase):

    def assignment(self, **kwargs):
        base = dict(report_ids=["r1"], fingerprint="evt-abc",
                    scheme=identity.SCHEME_FINGERPRINT)
        base.update(kwargs)
        return identity.assign_identity(**base)

    def test_unknown_time_is_explicitly_unresolved(self):
        a = self.assignment(event_time=None)
        self.assertEqual("unresolved", a.identity_basis)
        self.assertEqual("unresolved_unknown_time", a.resolution_state)
        self.assertFalse(a.event_time_known)
        self.assertFalse(a.is_resolved)

    def test_unknown_time_never_gets_a_fingerprint_anchored_id(self):
        unknown = self.assignment(event_time=None)
        known = self.assignment(event_time=KNOWN_TIME)
        self.assertNotEqual(known.canonical_event_id, unknown.canonical_event_id)
        self.assertTrue(unknown.canonical_event_id.startswith("ce-unresolved-"))

    def test_no_placeholder_time_bucket_is_substituted(self):
        """
        Two unknown-time events with the SAME fingerprint must not
        collapse into one identity -- that is the measured collision
        class, and it is what the guard exists to prevent.
        """
        a = self.assignment(event_time=None, report_ids=["r1"])
        b = self.assignment(event_time=None, report_ids=["r2"])
        self.assertNotEqual(a.canonical_event_id, b.canonical_event_id)

    def test_unknown_time_carries_a_stated_reason(self):
        self.assertIn("unknown", self.assignment(event_time=None).unresolved_reason)

    def test_an_unresolved_id_is_stable_across_runs(self):
        ids = {self.assignment(event_time=None).canonical_event_id for _ in range(5)}
        self.assertEqual(1, len(ids))

    def test_a_missing_fingerprint_is_also_unresolved(self):
        a = self.assignment(event_time=KNOWN_TIME, fingerprint=None)
        self.assertEqual("unresolved", a.identity_basis)
        self.assertEqual("unresolved_other", a.resolution_state)
        self.assertTrue(a.event_time_known)

    def test_the_legacy_scheme_is_not_guarded(self):
        """
        The legacy id never claimed occurrence identity, so there is
        nothing for the guard to protect; it must keep working for
        unknown-time events rather than refusing them.
        """
        a = identity.assign_identity(report_ids=["r1"], event_time=None,
                                     scheme=identity.SCHEME_REPORT_SET)
        self.assertEqual("report_set", a.identity_basis)
        self.assertEqual("resolved", a.resolution_state)
        self.assertFalse(a.event_time_known)

    def test_a_fingerprint_identity_cannot_be_built_without_a_fingerprint(self):
        with self.assertRaises(identity.TransitionRejected):
            identity.fingerprint_identity("")


# ======================================================================
# 4. Idempotent registration, no silent overwrite
# ======================================================================

class IdentityRegistration(unittest.TestCase):

    def setUp(self):
        self.conn = a_database()
        self.assignment = identity.assign_identity(
            report_ids=["r1"], fingerprint="evt-abc", event_time=KNOWN_TIME,
            scheme=identity.SCHEME_FINGERPRINT)

    def tearDown(self):
        self.conn.close()

    def test_registration_creates_a_row(self):
        self.assertEqual(identity.REGISTERED_CREATED,
                         identity.register_identity(self.conn, self.assignment))
        row = identity.identity_of(self.conn, self.assignment.canonical_event_id)
        self.assertEqual("fingerprint", row["identity_basis"])
        self.assertEqual("evt-abc", row["fingerprint"])
        self.assertEqual("active", row["status"])
        self.assertEqual(1, row["version"])

    def test_registration_is_idempotent(self):
        identity.register_identity(self.conn, self.assignment)
        for _ in range(3):
            self.assertEqual(identity.REGISTERED_UNCHANGED,
                             identity.register_identity(self.conn, self.assignment))
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_identity").fetchone()[0])

    def test_a_conflicting_registration_is_refused_not_overwritten(self):
        identity.register_identity(self.conn, self.assignment)
        conflicting = identity.IdentityAssignment(
            canonical_event_id=self.assignment.canonical_event_id,
            identity_basis="report_set", resolution_state="resolved",
            event_time_known=True, fingerprint="evt-DIFFERENT")
        with self.assertRaises(identity.IdentityConflict):
            identity.register_identity(self.conn, conflicting)
        row = identity.identity_of(self.conn, self.assignment.canonical_event_id)
        self.assertEqual("evt-abc", row["fingerprint"])
        self.assertEqual("fingerprint", row["identity_basis"])

    def test_an_unresolved_identity_can_be_registered(self):
        unresolved = identity.assign_identity(
            report_ids=["r9"], fingerprint="evt-abc", event_time=None,
            scheme=identity.SCHEME_FINGERPRINT)
        identity.register_identity(self.conn, unresolved)
        row = identity.identity_of(self.conn, unresolved.canonical_event_id)
        self.assertEqual("unresolved_unknown_time", row["resolution_state"])
        self.assertEqual(0, row["event_time_known"])
        self.assertTrue(row["unresolved_reason"])

    def test_identity_of_returns_none_for_an_unregistered_id(self):
        self.assertIsNone(identity.identity_of(self.conn, "ce-nope"))

    def test_an_invalid_basis_is_refused_at_construction(self):
        with self.assertRaises(identity.TransitionRejected):
            identity.IdentityAssignment(
                canonical_event_id="ce-x", identity_basis="made_up",
                resolution_state="resolved", event_time_known=True)


# ======================================================================
# 5-7. Transitions: merge, split, reason + evidence, conflicts
# ======================================================================

class TransitionRecording(unittest.TestCase):

    def setUp(self):
        self.conn = a_database()

    def tearDown(self):
        self.conn.close()

    def record(self, **kwargs):
        base = dict(transition_type="rename", predecessors=["ce-a"],
                    successors=["ce-b"], reason="because",
                    evidence={"observed": "in this run"}, now=NOW)
        base.update(kwargs)
        return identity.record_transition(self.conn, **base)

    def test_a_merge_records_every_predecessor(self):
        record = self.record(transition_type="merge",
                             predecessors=["ce-1", "ce-2", "ce-3"],
                             successors=["ce-merged"])
        self.assertTrue(record.created)
        self.assertEqual(3, record.edges_written)
        self.assertEqual(["ce-1", "ce-2", "ce-3"],
                         identity.predecessors_of(self.conn, "ce-merged"))

    def test_a_split_records_every_successor(self):
        self.record(transition_type="split", predecessors=["ce-src"],
                    successors=["ce-s1", "ce-s2", "ce-s3"])
        self.assertEqual(["ce-s1", "ce-s2", "ce-s3"],
                         identity.successors_of(self.conn, "ce-src"))

    def test_lineage_is_not_assumed_one_to_one(self):
        """Both shapes survive in one database without interfering."""
        self.record(transition_type="merge", predecessors=["ce-a", "ce-b"],
                    successors=["ce-m"])
        self.record(transition_type="split", predecessors=["ce-m"],
                    successors=["ce-x", "ce-y"])
        self.assertEqual(["ce-a", "ce-b"], identity.predecessors_of(self.conn, "ce-m"))
        self.assertEqual(["ce-x", "ce-y"], identity.successors_of(self.conn, "ce-m"))

    def test_a_malformed_merge_is_refused(self):
        with self.assertRaises(identity.TransitionRejected):
            self.record(transition_type="merge", predecessors=["ce-1"],
                        successors=["ce-2"])

    def test_a_malformed_split_is_refused(self):
        with self.assertRaises(identity.TransitionRejected):
            self.record(transition_type="split", predecessors=["ce-1"],
                        successors=["ce-2"])

    def test_a_rename_may_not_fan_out(self):
        with self.assertRaises(identity.TransitionRejected):
            self.record(transition_type="rename", predecessors=["ce-1"],
                        successors=["ce-2", "ce-3"])

    def test_a_retirement_is_allowed_only_for_supersession(self):
        record = self.record(transition_type="supersession",
                             predecessors=["ce-gone"], successors=[])
        self.assertTrue(record.created)
        self.assertEqual([], identity.successors_of(self.conn, "ce-gone"))
        with self.assertRaises(identity.TransitionRejected):
            self.record(transition_type="rename", predecessors=["ce-x"],
                        successors=[])

    def test_an_id_cannot_be_its_own_successor(self):
        with self.assertRaises(identity.TransitionRejected):
            self.record(predecessors=["ce-a"], successors=["ce-a"])

    def test_a_reason_is_required(self):
        for bad in ("", "   "):
            with self.assertRaises(identity.TransitionRejected):
                self.record(reason=bad)

    def test_evidence_is_required(self):
        for bad in (None, {}):
            with self.assertRaises(identity.TransitionRejected):
                self.record(evidence=bad)

    def test_unserialisable_evidence_is_refused(self):
        with self.assertRaises(identity.TransitionRejected):
            self.record(evidence={"conn": object()})

    def test_evidence_and_reason_are_stored(self):
        record = self.record(reason="re-anchored",
                             evidence={"fingerprint": "evt-abc", "reports": 2},
                             recorded_by="tester", code_commit="cafe",
                             source_context="unit test")
        row = self.conn.execute(
            "SELECT reason, evidence_json, recorded_by, code_commit, source_context,"
            " recorded_at FROM canonical_event_transitions WHERE transition_id = ?",
            (record.transition_id,)).fetchone()
        self.assertEqual("re-anchored", row[0])
        self.assertEqual({"fingerprint": "evt-abc", "reports": 2},
                         json.loads(row[1]))
        self.assertEqual("tester", row[2])
        self.assertEqual("cafe", row[3])
        self.assertEqual("unit test", row[4])
        self.assertEqual(NOW.isoformat(), row[5])

    def test_recording_the_same_transition_twice_is_idempotent(self):
        first = self.record()
        second = self.record()
        self.assertTrue(first.created)
        self.assertFalse(second.created)
        self.assertEqual(0, second.edges_written)
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_transitions").fetchone()[0])
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_aliases").fetchone()[0])

    def test_the_transition_id_is_order_independent(self):
        a = identity.transition_id_for("merge", ["ce-1", "ce-2"], ["ce-m"])
        b = identity.transition_id_for("merge", ["ce-2", "ce-1"], ["ce-m"])
        self.assertEqual(a, b)

    def test_a_conflicting_alias_is_refused(self):
        """One predecessor may not get two different successors."""
        self.record(predecessors=["ce-a"], successors=["ce-b"])
        with self.assertRaises(identity.AliasConflict):
            self.record(predecessors=["ce-a"], successors=["ce-c"])
        self.assertEqual(["ce-b"], identity.successors_of(self.conn, "ce-a"))

    def test_a_reverted_transition_does_not_block_a_new_alias(self):
        self.record(predecessors=["ce-a"], successors=["ce-b"])
        self.conn.execute(
            "UPDATE canonical_event_transitions SET state='reverted', reverted_at=?,"
            " revert_reason='wrong' WHERE 1=1", (NOW.isoformat(),))
        self.record(predecessors=["ce-a"], successors=["ce-c"])
        self.assertEqual(["ce-c"], identity.successors_of(self.conn, "ce-a"))

    def test_an_unknown_transition_type_is_refused(self):
        with self.assertRaises(identity.TransitionRejected):
            self.record(transition_type="teleport")

    def test_duplicate_predecessors_are_refused(self):
        with self.assertRaises(identity.TransitionRejected):
            self.record(transition_type="merge", predecessors=["ce-1", "ce-1"],
                        successors=["ce-m"])

    def test_ids_with_lineage_covers_identities_and_edges(self):
        identity.register_identity(self.conn, identity.assign_identity(
            report_ids=["r1"], scheme=identity.SCHEME_REPORT_SET))
        self.record(predecessors=["ce-old"], successors=["ce-new"])
        found = identity.ids_with_lineage(self.conn)
        self.assertIn("ce-old", found)
        self.assertIn("ce-new", found)
        self.assertIn(identity.report_set_identity(["r1"]), found)


# ======================================================================
# 8-9. Retention: archived sources and identity evidence
# ======================================================================

class RetentionProtectsIdentityEvidence(unittest.TestCase):

    def setUp(self):
        self.conn = a_database()

    def tearDown(self):
        self.conn.close()

    def test_the_cascade_never_names_an_identity_table(self):
        overlap = (set(retention.CANONICAL_CASCADE_TABLES)
                   & set(retention.IDENTITY_EVIDENCE_TABLES))
        self.assertEqual(set(), overlap)

    def test_fusion_decisions_is_protected_by_name(self):
        """
        It survived the original sweep by being forgotten, and turned
        out to hold the lineage for 1,153 of 1,166 orphaned ids. The
        protection is now stated rather than lucky.
        """
        self.assertIn("fusion_decisions", retention.IDENTITY_EVIDENCE_TABLES)

    def test_identity_evidence_survives_a_canonical_delete(self):
        a_canonical_row(self.conn, "ce-doomed", reports=["r1"])
        identity.register_identity(self.conn, identity.IdentityAssignment(
            canonical_event_id="ce-doomed", identity_basis="report_set",
            resolution_state="resolved", event_time_known=True))
        identity.record_transition(
            self.conn, transition_type="rename", predecessors=["ce-doomed"],
            successors=["ce-successor"], reason="re-anchored",
            evidence={"why": "test"}, now=NOW)
        self.conn.execute("INSERT INTO fusion_decisions (decision_id, report_id,"
                          " canonical_event_id, state) VALUES ('fd-1','r1',"
                          "'ce-doomed','attached')")
        self.conn.commit()

        retention.delete_canonical_events(self.conn, ["ce-doomed"])

        self.assertIsNone(self.conn.execute(
            "SELECT 1 FROM canonical_events WHERE canonical_event_id='ce-doomed'"
        ).fetchone())
        # Every piece of identity evidence is still there.
        self.assertIsNotNone(identity.identity_of(self.conn, "ce-doomed"))
        self.assertEqual(["ce-successor"],
                         identity.successors_of(self.conn, "ce-doomed"))
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM fusion_decisions WHERE canonical_event_id="
            "'ce-doomed'").fetchone()[0])

    def test_a_registered_identity_is_kept_by_the_plan(self):
        a_canonical_row(self.conn, "ce-kept", reports=["r1"])
        an_event_report(self.conn, "r1")
        identity.register_identity(self.conn, identity.IdentityAssignment(
            canonical_event_id="ce-kept", identity_basis="report_set",
            resolution_state="resolved", event_time_known=True))
        self.conn.commit()
        plan = retention.plan_canonical_retention(
            self.conn, produced_ids=set(), loaded_report_ids={"r1"},
            protected_ids=identity.ids_with_lineage(self.conn))
        self.assertEqual([], plan.to_delete)
        self.assertEqual([retention.KEEP_IDENTITY_EVIDENCE],
                         [d.verdict for d in plan.decisions])

    def test_a_row_with_no_provenance_is_still_deleted(self):
        """
        Provenance keeps precedence: a registered identity must not
        become a way to immortalise a row with no report links at all.
        """
        a_canonical_row(self.conn, "ce-orphan", reports=())
        identity.register_identity(self.conn, identity.IdentityAssignment(
            canonical_event_id="ce-orphan", identity_basis="report_set",
            resolution_state="resolved", event_time_known=True))
        self.conn.commit()
        plan = retention.plan_canonical_retention(
            self.conn, produced_ids=set(),
            protected_ids=identity.ids_with_lineage(self.conn))
        self.assertEqual(["ce-orphan"], plan.to_delete)
        self.assertEqual([retention.DELETE_NO_PROVENANCE],
                         [d.verdict for d in plan.decisions])

    def test_an_archived_source_report_is_still_kept(self):
        """
        PR #3's report-level archive protection must keep working: an
        event whose article is archived is kept, so it never leaves
        `events` and its canonical row is never orphaned one level up.
        """
        self.conn.execute("INSERT INTO events (event_id, event_type, category) "
                          "VALUES ('r-arch','earnings','corporate')")
        self.conn.execute("INSERT INTO article_event_links (article_id, event_id,"
                          " relation) VALUES ('a-arch','r-arch','primary')")
        self.conn.commit()
        plan = retention.plan_event_report_retention(
            self.conn, produced_ids=set(), scanned_article_ids=set(),
            live_article_ids=set(),
            archive_contains=lambda article_id: article_id == "a-arch")
        self.assertEqual([], plan.to_delete)
        self.assertEqual([retention.KEEP_ARCHIVED_SOURCE],
                         [d.verdict for d in plan.decisions])

    def test_an_archived_source_event_can_still_be_given_an_identity(self):
        """
        "Archived source articles must remain eligible for identity
        operations" -- nothing about the archive gates registration.
        """
        assignment = identity.assign_identity(
            report_ids=["r-arch"], fingerprint="evt-arch", event_time=KNOWN_TIME,
            scheme=identity.SCHEME_FINGERPRINT)
        self.assertEqual(identity.REGISTERED_CREATED,
                         identity.register_identity(self.conn, assignment))


class PreT4BehaviourPreserved(unittest.TestCase):
    """With the new argument omitted, the plan is the pre-T4 plan."""

    def setUp(self):
        self.conn = a_database()
        a_canonical_row(self.conn, "ce-regrouped", reports=["r1"])
        an_event_report(self.conn, "r1")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_without_protected_ids_a_regrouped_row_is_still_deleted(self):
        plan = retention.plan_canonical_retention(
            self.conn, produced_ids=set(), loaded_report_ids={"r1"})
        self.assertEqual(["ce-regrouped"], plan.to_delete)
        self.assertEqual([retention.DELETE_RECOMPUTED],
                         [d.verdict for d in plan.decisions])

    def test_an_empty_identity_table_changes_nothing(self):
        """
        Passing `protected_ids` from an empty identity table must give
        the same plan -- which is why wiring this into `fuse_events`
        cannot change production behaviour before registration has run.
        """
        without = retention.plan_canonical_retention(
            self.conn, produced_ids=set(), loaded_report_ids={"r1"})
        with_empty = retention.plan_canonical_retention(
            self.conn, produced_ids=set(), loaded_report_ids={"r1"},
            protected_ids=identity.ids_with_lineage(self.conn))
        self.assertEqual([(d.row_id, d.verdict) for d in without.decisions],
                         [(d.row_id, d.verdict) for d in with_empty.decisions])
        self.assertEqual(without.to_delete, with_empty.to_delete)

    def test_out_of_scan_scope_still_wins_over_deletion(self):
        plan = retention.plan_canonical_retention(
            self.conn, produced_ids=set(), loaded_report_ids=set())
        self.assertEqual([], plan.to_delete)
        self.assertEqual([retention.KEEP_OUT_OF_SCAN_SCOPE],
                         [d.verdict for d in plan.decisions])


# ======================================================================
# 10-12. Rerun safety, fuse_events integration, compatibility
# ======================================================================

class LegacyDefaultIsKept(unittest.TestCase):
    """
    The pipeline must NOT switch schemes by itself. Flipping the
    default would remap the 137 live canonical ids on the next
    scheduled run, which is a production migration.
    """

    def test_persist_defaults_to_the_legacy_scheme(self):
        import inspect
        default = inspect.signature(fuse.persist).parameters["identity_scheme"].default
        self.assertEqual(identity.SCHEME_REPORT_SET, default)

    def test_the_cli_defaults_to_the_legacy_scheme(self):
        parser_defaults = {}
        import argparse
        original = argparse.ArgumentParser.parse_args

        def capture(self_parser, *args, **kwargs):
            parser_defaults.update(
                {a.dest: a.default for a in self_parser._actions})
            raise SystemExit(0)

        argparse.ArgumentParser.parse_args = capture
        try:
            with self.assertRaises(SystemExit):
                fuse.main()
        finally:
            argparse.ArgumentParser.parse_args = original
        self.assertEqual(identity.SCHEME_REPORT_SET,
                         parser_defaults.get("identity_scheme"))


class FuseEventsIntegration(unittest.TestCase):
    """
    `persist` end to end against a disposable database, under both
    schemes. Nothing here touches `data/` or any preserved snapshot.
    """

    class FakeEvent:
        def __init__(self, engine_id, report_ids, fingerprint, event_time):
            self.canonical_event_id = engine_id
            self.report_ids = list(report_ids)
            self.fingerprint = fingerprint
            self.event_time = event_time
            self.event_type = _Value("earnings")
            self.category = _Value("corporate")
            self.subtype = None
            self.title = "An event"
            self.geography = None
            self.attributes = {}
            self.first_reported_at = KNOWN_TIME
            self.last_updated_at = KNOWN_TIME
            self.lifecycle_state = _Value("confirmed")
            self.corroboration_state = _Value("single_source")
            self.independent_source_count = 0
            self.total_report_count = len(report_ids)
            self.has_contradictions = False
            self.quality_confidence = 0.5
            self.participants = []

    class FakeEngine:
        def __init__(self, events):
            self.canonical_events = {e.canonical_event_id: e for e in events}
            self.decisions = []
            self.contradictions = []
            self.timeline = []
            self.review_cases = []

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "t4.db")
        self.conn = sqlite3.connect(self.path)
        initialize_event_schema(self.conn)
        initialize_fusion_schema(self.conn)
        an_event_report(self.conn, "r1")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.folder)

    def an_engine(self, *, event_time=KNOWN_TIME, reports=("r1",)):
        return self.FakeEngine([self.FakeEvent("cev-1", reports, "evt-abc",
                                               event_time)])

    def test_legacy_scheme_writes_the_legacy_id_and_registers_it(self):
        fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"})
        expected = identity.report_set_identity(["r1"])
        self.assertIsNotNone(self.conn.execute(
            "SELECT 1 FROM canonical_events WHERE canonical_event_id=?",
            (expected,)).fetchone())
        row = identity.identity_of(self.conn, expected)
        self.assertEqual("report_set", row["identity_basis"])

    def test_fingerprint_scheme_writes_the_anchored_id(self):
        fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"},
                     identity_scheme=identity.SCHEME_FINGERPRINT)
        expected = identity.fingerprint_identity("evt-abc")
        row = identity.identity_of(self.conn, expected)
        self.assertEqual("fingerprint", row["identity_basis"])
        self.assertEqual("evt-abc", row["fingerprint"])

    def test_unknown_event_time_lands_unresolved_through_persist(self):
        fuse.persist(self.conn, self.an_engine(event_time=None),
                     loaded_report_ids={"r1"},
                     identity_scheme=identity.SCHEME_FINGERPRINT)
        expected = identity.unresolved_identity(["r1"])
        row = identity.identity_of(self.conn, expected)
        self.assertIsNotNone(row)
        self.assertEqual("unresolved_unknown_time", row["resolution_state"])

    def test_persist_is_safe_to_rerun(self):
        for _ in range(3):
            fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"})
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_events").fetchone()[0])
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_identity").fetchone()[0])
        self.assertEqual(0, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_transitions").fetchone()[0])

    def test_switching_schemes_records_a_rename_with_evidence(self):
        fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"})
        legacy = identity.report_set_identity(["r1"])
        fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"},
                     identity_scheme=identity.SCHEME_FINGERPRINT)
        anchored = identity.fingerprint_identity("evt-abc")
        self.assertEqual([anchored], identity.successors_of(self.conn, legacy))
        row = self.conn.execute(
            "SELECT transition_type, reason, evidence_json FROM "
            "canonical_event_transitions").fetchone()
        self.assertEqual("rename", row[0])
        self.assertIn("Design D", row[1])
        evidence = json.loads(row[2])
        self.assertEqual(legacy, evidence["old_canonical_event_id"])
        self.assertEqual(anchored, evidence["new_canonical_event_id"])
        self.assertEqual(["r1"], evidence["report_ids"])

    def test_no_rename_is_recorded_without_the_legacy_row(self):
        """
        No alias for a reference whose membership is not re-derivable
        here. With no legacy row present, nothing is asserted.
        """
        fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"},
                     identity_scheme=identity.SCHEME_FINGERPRINT)
        self.assertEqual(0, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_transitions").fetchone()[0])

    def test_switching_schemes_twice_is_idempotent(self):
        fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"})
        for _ in range(2):
            fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"},
                         identity_scheme=identity.SCHEME_FINGERPRINT)
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_transitions").fetchone()[0])
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_aliases").fetchone()[0])

    def test_the_renamed_predecessor_is_then_protected_from_retention(self):
        """The two halves of T4 meeting: lineage recorded, row kept."""
        fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"})
        legacy = identity.report_set_identity(["r1"])
        fuse.persist(self.conn, self.an_engine(), loaded_report_ids={"r1"},
                     identity_scheme=identity.SCHEME_FINGERPRINT)
        self.assertIsNotNone(self.conn.execute(
            "SELECT 1 FROM canonical_events WHERE canonical_event_id=?",
            (legacy,)).fetchone())
        self.assertIn(legacy, identity.ids_with_lineage(self.conn))

    def test_schema_initialisation_is_safe_to_rerun(self):
        for _ in range(3):
            initialize_event_schema(self.conn)
            initialize_fusion_schema(self.conn)
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM events").fetchone()[0])


class _Value:
    """Stands in for an enum member, which the writer reads `.value` from."""

    def __init__(self, value):
        self.value = value


if __name__ == "__main__":
    unittest.main()
