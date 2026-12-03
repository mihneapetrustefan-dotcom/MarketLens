"""
tests/scripts/test_td35_manifest_v2.py
-----------------------------------------
TD-35 Stage 2 manifest-v2: `populate-manifest-v2` attributes the COMPLETE
eligible report set (produced + retained, with deletions recorded), and the
scope C fusion input gate verifies that complete set and fails closed.

Every case uses DISPOSABLE SQLite files in temporary directories and drives
the real CLIs (`populate_events.main()`, `fuse_events.main()`). No real,
historical, recovery or production database is opened.
"""

import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import fuse_events, populate_events  # noqa: E402
from src.data_access.event_repository import EventRepository, initialize_event_schema  # noqa: E402
from src.domain.fusion_models import EventReport  # noqa: E402
from src.events import retention  # noqa: E402
from src.events.content_hash import report_content_hash  # noqa: E402
from src.events.extractor import EventExtractor  # noqa: E402
from src.fusion.engine import FusionEngine  # noqa: E402
from src.pipeline import fusion_input_gate, run_ledger  # noqa: E402
from tests.scripts.test_td35_scope_c_fusion_gate import CANONICAL_TABLES, GateFixture  # noqa: E402
from tests.scripts.test_td35_stage2_run_ledger import ARTICLES  # noqa: E402

STAGE = populate_events.STAGE_NAME


def _extra_event(article_id="legacy-1", report_id="evt-extra-report"):
    event = EventExtractor().extract_from_article(
        {"article_id": article_id, "title": ARTICLES[2][1], "summary": "Deal.", "source_name": "Reuters",
         "published_at": datetime(2020, 1, 1, tzinfo=timezone.utc)}, entity_ids=["apple"])[0]
    event.event_id = report_id
    return event


class V2Fixture(GateFixture):
    """A populate cycle with every category: a1 produced, a3 retained (archived source), a2 deleted."""

    def retained_cycle(self):
        self.assertEqual(self.run_cli()[0], 0)                              # 3 reports, all produced
        self.sql("DELETE FROM articles WHERE article_id IN ('a2', 'a3')")   # a3 archived, a2 gone
        # M03 (QB-042): the archive is mocked whole -- contents AND completeness
        # (a missing archive directory now suspends retention deletions).
        with mock.patch.object(populate_events.ArticleArchive, "incomplete_reasons", lambda self: []), \
                mock.patch.object(populate_events.ArticleArchive, "contains",
                               lambda self, article_id: article_id == "a3"):
            code, out = self.run_cli()
        self.assertEqual(code, 0, out)
        return out

    def manifest(self, run_id=None):
        run_id = run_id or self.latest_run()[0]
        return json.loads(self.sql("SELECT manifest_json FROM pipeline_run_staging WHERE run_id = ?",
                                   (run_id,))[0][0])

    def edit_manifest(self, change, resort=True):
        run_id = self.latest_run()[0]
        m = self.manifest(run_id)
        change(m)
        if resort:
            for key in ("produced", "retained", "deleted"):
                m[key] = sorted(m[key], key=lambda e: e[0])
            m["links"] = sorted(m["links"])
        self.sql("UPDATE pipeline_run_staging SET manifest_json = ?, expected_report_count = ?, deleted_count = ?, "
                 "link_count = ? WHERE run_id = ?",
                 (run_ledger._canonical(m), len(m["produced"]), len(m["deleted"]), len(m["links"]), run_id))

    def retained_id(self):
        return self.manifest()["retained"][0][0]

    def stage_v1_instead(self):
        """A populate run as the pre-v2 code staged it (populate-manifest-v1)."""
        def v1_builder(conn, produced, decisions, links):
            return run_ledger.build_manifest(
                produced, [rid for rid, v in decisions.items() if v in run_ledger.REPORT_DELETE_VERDICTS], links)
        with mock.patch.object(populate_events.run_ledger, "build_manifest_v2", side_effect=v1_builder):
            code, out = self.run_cli()
        self.assertEqual(code, 0, out)


# ======================================================================
# Manifest construction (inside T1)
# ======================================================================

class TestManifestConstruction(V2Fixture):
    def test_new_reports_are_produced_with_identity_fingerprint_hash_and_link(self):
        self.run_cli()
        m = self.manifest()
        self.assertEqual((m["recipe"], m["content_recipe"], m["eligible_table"]),
                         ("populate-manifest-v2", "report-content-v1", "events"))
        self.assertEqual(len(m["produced"]), 3)
        self.assertEqual((m["retained"], m["deleted"]), ([], []))
        conn = sqlite3.connect(self.db)
        repo = EventRepository(conn)
        for report_id, fingerprint, content in m["produced"]:
            stored = repo.get(report_id)
            self.assertEqual((fingerprint, content), (stored.fingerprint, report_content_hash(stored)))
            self.assertTrue(fingerprint)
        conn.close()
        self.assertEqual(sorted(l[1] for l in m["links"]), [p[0] for p in m["produced"]])
        self.assertTrue(all(l[2] == "creates" for l in m["links"]))

    def test_retained_report_is_included_with_identity_hash_and_keep_verdict_not_as_produced(self):
        self.retained_cycle()
        m = self.manifest()
        a3 = populate_events.report_id_for("a3", "acquisition")
        self.assertEqual([r[0] for r in m["retained"]], [a3])
        self.assertNotIn(a3, [p[0] for p in m["produced"]])
        self.assertNotIn(a3, [l[1] for l in m["links"]])
        _, fingerprint, content, verdict = m["retained"][0]
        self.assertEqual(verdict, retention.KEEP_ARCHIVED_SOURCE)
        conn = sqlite3.connect(self.db)
        stored = EventRepository(conn).get(a3)
        conn.close()
        self.assertEqual((fingerprint, content), (stored.fingerprint, report_content_hash(stored)))

    def test_deleted_report_is_recorded_with_its_delete_verdict_and_is_absent(self):
        self.retained_cycle()
        m = self.manifest()
        a2 = populate_events.report_id_for("a2", "acquisition")
        self.assertEqual(m["deleted"], [[a2, retention.DELETE_ARTICLE_GONE]])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM events WHERE event_id = ?", (a2,))[0][0], 0)
        self.assertEqual(self.latest_run()[1], "confirmed")

    def test_eligible_set_equals_the_whole_events_table(self):
        self.retained_cycle()
        m = self.manifest()
        self.assertEqual({e[0] for e in m["produced"] + m["retained"]},
                         {r[0] for r in self.sql("SELECT event_id FROM events")})

    def test_multiple_retained_reports_are_ordered_and_digested_deterministically(self):
        def build():
            f = V2Fixture()
            f.setUp()
            self.addCleanup(f.tearDown)
            f.run_cli()
            f.run_cli("--since", "2099-01-01")                   # nothing scanned: all 3 retained
            return f.sql("SELECT manifest_json, output_digest FROM pipeline_run_staging "
                         "ORDER BY rowid DESC LIMIT 1")[0], f
        (manifest_a, digest_a), f = build()
        (manifest_b, digest_b), _ = build()
        retained = json.loads(manifest_a)["retained"]
        self.assertEqual(len(retained), 3)
        self.assertEqual([r[0] for r in retained], sorted(r[0] for r in retained))
        self.assertTrue(all(r[3] == retention.KEEP_OUT_OF_SCAN_SCOPE for r in retained))
        self.assertEqual((manifest_a, digest_a), (manifest_b, digest_b))
        self.assertEqual(f.latest_run()[1], "confirmed")

    def test_same_logical_state_gives_the_same_manifest_regardless_of_row_order(self):
        events = [_extra_event(f"art-{i}", f"evt-{name}") for i, name in enumerate(("c", "a", "b"))]

        def manifest_for(order):
            conn = sqlite3.connect(":memory:")
            initialize_event_schema(conn)
            repo = EventRepository(conn)
            for i in order:
                repo.save(events[i])
            conn.execute("BEGIN")
            m = run_ledger.build_manifest_v2(conn, [], {e.event_id: retention.KEEP_UNRESOLVED for e in events}, [])
            read = run_ledger.read_back_v2(conn, m)
            conn.rollback()
            conn.close()
            return run_ledger._canonical(m), run_ledger.digest_of_v2(read)
        self.assertEqual(manifest_for([0, 1, 2]), manifest_for([2, 1, 0]))
        self.assertEqual(manifest_for([1, 0, 2]), manifest_for([0, 2, 1]))

    def test_changed_retained_content_changes_the_verified_result(self):
        self.retained_cycle()
        run_id = self.latest_run()[0]
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.verify_committed(conn, run_id), (True, ""))
        conn.execute("UPDATE events SET title = 'changed' WHERE event_id = ?", (self.retained_id(),))
        conn.commit()
        ok, problem = run_ledger.verify_committed(conn, run_id)
        conn.close()
        self.assertFalse(ok)
        self.assertIn("retained report content differs", problem)

    def test_retained_fingerprint_change_is_detected(self):
        self.retained_cycle()
        self.sql("UPDATE events SET fingerprint = 'forged' WHERE event_id = ?", (self.retained_id(),))
        conn = self.ledger_conn()
        ok, problem = run_ledger.verify_committed(conn, self.latest_run()[0])
        conn.close()
        self.assertFalse(ok)
        self.assertIn("retained report fingerprint differs", problem)

    def report_state(self):
        # repr-sorted: these cases deliberately store a NULL report id
        return {t: sorted(repr(tuple(r)) for r in self.sql(f"SELECT * FROM {t}")) for t in run_ledger.REPORT_TABLES}

    def assert_t1_fails_closed(self):
        before_snapshot, before_staging = self.report_state(), self.sql("SELECT * FROM pipeline_run_staging")
        code, out = self.run_cli()
        self.assertEqual(code, 1, out)
        self.assertIn("EROARE T1", out)
        self.assertEqual(self.report_state(), before_snapshot)          # T1 rolled back entirely
        self.assertEqual(self.sql("SELECT * FROM pipeline_run_staging"), before_staging)
        self.assertEqual(self.latest_run()[1], "started")               # never confirmable
        return out

    def test_report_row_without_usable_identity_fails_t1_instead_of_being_omitted(self):
        self.run_cli()
        self.sql("UPDATE events SET event_id = NULL WHERE event_id = ?",
                 (populate_events.report_id_for("a3", "acquisition"),))
        self.sql("DELETE FROM articles WHERE article_id = 'a3'")
        out = self.assert_t1_fails_closed()
        self.assertIn("no usable report id", out)

    def test_unreadable_retained_report_fails_t1_instead_of_being_omitted(self):
        self.run_cli()
        a3 = populate_events.report_id_for("a3", "acquisition")
        self.sql("UPDATE events SET attributes_json = '{' WHERE event_id = ?", (a3,))   # cannot be hydrated
        self.sql("DELETE FROM articles WHERE article_id = 'a3'")
        with mock.patch.object(populate_events.ArticleArchive, "incomplete_reasons", lambda self: []), \
                mock.patch.object(populate_events.ArticleArchive, "contains", lambda self, a: a == "a3"):
            out = self.assert_t1_fails_closed()
        self.assertIn("cannot be read or hashed", out)

    def test_retained_report_with_an_invalid_category_fails_t1(self):
        # The shape the pre-v2 test_event_retention fixture used ('corporate_action').
        self.run_cli()
        a3 = populate_events.report_id_for("a3", "acquisition")
        self.sql("UPDATE events SET category = 'corporate_action' WHERE event_id = ?", (a3,))
        self.sql("DELETE FROM articles WHERE article_id = 'a3'")
        with mock.patch.object(populate_events.ArticleArchive, "incomplete_reasons", lambda self: []), \
                mock.patch.object(populate_events.ArticleArchive, "contains", lambda self, a: a == "a3"):
            out = self.assert_t1_fails_closed()
        self.assertIn("is not a valid EventCategory", out)

    def test_present_report_without_a_retention_decision_fails_t1(self):
        self.run_cli()
        real_plan = populate_events.plan_event_report_retention

        def plan_then_insert(conn, **kwargs):
            plan = real_plan(conn, **kwargs)
            EventRepository(conn).save(_extra_event())             # appears after the plan was made
            return plan
        with mock.patch.object(populate_events, "plan_event_report_retention", side_effect=plan_then_insert):
            code, out = self.run_cli()
        self.assertEqual(code, 1, out)
        self.assertIn("has no retention decision", out)

    def test_builder_rejects_duplicate_and_conflicting_inputs(self):
        conn = sqlite3.connect(":memory:")
        initialize_event_schema(conn)
        event = _extra_event()
        EventRepository(conn).save(event)
        conn.execute("BEGIN")
        with self.assertRaisesRegex(run_ledger.LedgerError, "duplicate"):
            run_ledger.build_manifest_v2(conn, [event, event], {}, [])
        with self.assertRaisesRegex(run_ledger.LedgerError, "also carries a retention decision"):
            run_ledger.build_manifest_v2(conn, [event], {event.event_id: retention.KEEP_UNRESOLVED}, [])
        with self.assertRaisesRegex(run_ledger.LedgerError, "still present although retention decided"):
            run_ledger.build_manifest_v2(conn, [], {event.event_id: retention.DELETE_ARTICLE_GONE}, [])
        with self.assertRaisesRegex(run_ledger.LedgerError, "unknown retention verdict"):
            run_ledger.build_manifest_v2(conn, [], {event.event_id: retention.KEEP_UNRESOLVED,
                                                    "evt-other": "keep_forever"}, [])
        conn.rollback()
        with self.assertRaisesRegex(run_ledger.LedgerError, "inside the stage's output transaction"):
            run_ledger.build_manifest_v2(conn, [], {}, [])
        conn.close()


# ======================================================================
# Fusion input gate with v2
# ======================================================================

class TestGateV2(V2Fixture):
    def test_valid_v2_with_produced_and_retained_reports_is_accepted_and_fully_attributed(self):
        self.retained_cycle()
        run_id = self.latest_run()[0]
        code, out = self.fuse()
        self.assertEqual(code, 0, out)
        self.assertIn("populate-manifest-v2: 1 produse + 1 pastrate = 2 atribuite", out)
        (consumed, state, digest, bootstrap, _, count, unattributed, input_digest), = self.consumptions()
        self.assertEqual((consumed, state, bootstrap, count, unattributed), (run_id, "confirmed", 0, 2, 0))
        self.assertEqual(digest, self.staged_digest(run_id))
        self.assertTrue(digest.startswith("populate-output-digest-v2:sha256:"))
        fused = {r[0] for r in self.sql("SELECT report_id FROM canonical_event_reports")}
        self.assertIn(self.retained_id(), fused)

    def test_successful_apply_records_the_exact_validated_run_and_manifest_digest(self):
        self.retained_cycle()
        self.assertEqual(self.fuse()[0], 0)
        run_id = self.latest_run()[0]
        conn = sqlite3.connect(self.db)
        recomputed = run_ledger.digest_of_v2(run_ledger.read_back_v2(conn, self.manifest(run_id)))
        conn.close()
        (consumed, _, digest, *_rest, input_digest), = self.consumptions()
        self.assertEqual((consumed, digest), (run_id, recomputed))
        conn = sqlite3.connect(self.db)
        repo = EventRepository(conn)
        loaded = [repo.get(r[0]) for r in conn.execute("SELECT event_id FROM events")]
        conn.close()
        self.assertEqual(input_digest, fusion_input_gate.fusion_input_digest(loaded))

    def test_missing_retained_report_is_rejected(self):
        self.retained_cycle()
        self.assertEqual(self.fuse()[0], 0)
        self.sql("DELETE FROM events WHERE event_id = ?", (self.retained_id(),))
        out = self.assert_rejected("digest_mismatch")
        self.assertIn("manifest report missing from events", out)
        self.assertIn("(retained)", out)

    def test_extra_manifest_report_is_rejected(self):
        self.retained_cycle()
        ghost = ["evt-ghost", None, "report-content-v1:sha256:" + "a" * 64, retention.KEEP_UNRESOLVED]
        self.edit_manifest(lambda m: m["retained"].append(ghost))
        out = self.assert_rejected("digest_mismatch")
        self.assertIn("manifest report missing from events: evt-ghost", out)

    def test_changed_retained_content_is_rejected(self):
        self.retained_cycle()
        self.assertEqual(self.fuse()[0], 0)
        self.sql("UPDATE events SET title = 'changed' WHERE event_id = ?", (self.retained_id(),))
        out = self.assert_rejected("digest_mismatch")
        self.assertIn("retained report content differs", out)

    def test_forged_retained_fingerprint_is_rejected(self):
        self.retained_cycle()
        self.sql("UPDATE events SET fingerprint = 'forged' WHERE event_id = ?", (self.retained_id(),))
        out = self.assert_rejected("digest_mismatch")
        self.assertIn("retained report fingerprint differs", out)

    def test_eligible_report_absent_from_the_manifest_is_rejected(self):
        self.retained_cycle()
        conn = sqlite3.connect(self.db)
        EventRepository(conn).save(_extra_event())
        conn.close()
        out = self.assert_rejected("digest_mismatch")
        self.assertIn("eligible report not in the manifest (unattributed): evt-extra-report", out)

    def test_eligible_row_without_identity_is_rejected(self):
        self.retained_cycle()
        self.sql("UPDATE events SET event_id = '' WHERE event_id = ?", (self.retained_id(),))
        out = self.assert_rejected("digest_mismatch")
        self.assertIn("no usable report id", out)

    def test_v1_manifest_cannot_be_consumed(self):
        self.stage_v1_instead()
        self.assertEqual(self.latest_run()[1], "confirmed")                # v1 still verifies for T2
        self.assertEqual(self.sql("SELECT manifest_recipe FROM pipeline_run_staging")[0][0],
                         "populate-manifest-v1")
        out = self.assert_rejected("manifest_v1_incomplete")
        self.assertNotIn("BOOTSTRAP", out)
        self.assert_rejected("manifest_v1_incomplete", apply=False)
        self.assertEqual(self.consumptions(), [])

    def test_v1_manifest_relabelled_as_v2_is_rejected(self):
        self.stage_v1_instead()
        run_id = self.latest_run()[0]
        m = self.manifest(run_id)
        m["recipe"] = "populate-manifest-v2"
        self.sql("UPDATE pipeline_run_staging SET manifest_recipe = 'populate-manifest-v2', "
                 "digest_recipe = 'populate-output-digest-v2', manifest_json = ?, "
                 "output_digest = replace(output_digest, 'populate-output-digest-v1', 'populate-output-digest-v2') "
                 "WHERE run_id = ?", (run_ledger._canonical(m), run_id))
        out = self.assert_rejected("corrupt_manifest")
        self.assertIn("manifest keys are incomplete or unexpected for populate-manifest-v2", out)

    def test_v1_shaped_entries_inside_a_v2_manifest_are_rejected(self):
        self.retained_cycle()
        self.edit_manifest(lambda m: m.update(produced=[[p[0], p[2]] for p in m["produced"]]))
        self.assert_rejected("corrupt_manifest")

    def test_a_v2_run_after_a_v1_run_restores_fusion(self):
        self.stage_v1_instead()
        self.assert_rejected("manifest_v1_incomplete")
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.fuse()[0], 0)
        self.assertEqual(self.consumptions()[0][0], self.latest_run()[0])

    def test_stale_or_mismatched_staging_digest_is_rejected(self):
        self.retained_cycle()
        previous, latest = self.runs()[-2][0], self.runs()[-1][0]
        with self.subTest("stale: digest of the previous run"):
            self.sql("UPDATE pipeline_run_staging SET output_digest = ? WHERE run_id = ?",
                     (self.staged_digest(previous), latest))
            self.assert_rejected("digest_mismatch")
        with self.subTest("well-formed but wrong"):
            self.sql("UPDATE pipeline_run_staging SET output_digest = ? WHERE run_id = ?",
                     ("populate-output-digest-v2:sha256:" + "f" * 64, latest))
            self.assert_rejected("digest_mismatch")

    def test_duplicate_and_conflicting_manifest_entries_are_rejected(self):
        cases = {
            "duplicate produced": (lambda m: m["produced"].append(list(m["produced"][0])), "corrupt_manifest"),
            "report both produced and retained": (
                lambda m: m["retained"].append(list(m["produced"][0]) + [retention.KEEP_UNRESOLVED]),
                "corrupt_manifest"),
            "report both retained and deleted": (
                lambda m: m["deleted"].append([m["retained"][0][0], retention.DELETE_ARTICLE_GONE]),
                "corrupt_manifest"),
            "missing hash": (lambda m: m["retained"][0].__setitem__(2, None), "corrupt_manifest"),
            "malformed hash": (lambda m: m["retained"][0].__setitem__(2, "report-content-v1:sha256:xyz"),
                               "corrupt_manifest"),
            "empty identity": (lambda m: m["retained"][0].__setitem__(0, ""), "corrupt_manifest"),
            "retained without a keep verdict": (
                lambda m: m["retained"][0].__setitem__(3, retention.DELETE_ARTICLE_GONE), "category_mismatch"),
            "deleted without a delete verdict": (
                lambda m: m["deleted"][0].__setitem__(1, retention.KEEP_UNRESOLVED), "category_mismatch"),
            "retained report relabelled produced": (
                lambda m: (m["produced"].append(m["retained"][0][:3]), m["retained"].clear()), "category_mismatch"),
            # Relabelled CONSISTENTLY (its link dropped too) the manifest is
            # well formed, so the binding of the manifest into the staged
            # digest (manifest_sha256) is what rejects it.
            "produced report relabelled retained": (
                lambda m: (m["retained"].append(m["produced"][0] + [retention.KEEP_UNRESOLVED]),
                           m["produced"].clear(), m["links"].clear()), "digest_mismatch"),
        }
        for name, (change, reason) in cases.items():
            with self.subTest(name):
                self.tearDown()
                self.setUp()                                                # a fresh fixture per case
                self.retained_cycle()
                self.edit_manifest(change)
                self.assert_rejected(reason)

    def test_manifest_entries_out_of_canonical_order_are_rejected(self):
        self.run_cli()
        self.edit_manifest(lambda m: m["produced"].reverse(), resort=False)
        out = self.assert_rejected("corrupt_manifest")
        self.assertIn("not in canonical order", out)

    def test_rejected_dry_run_persists_nothing(self):
        self.retained_cycle()
        self.assertEqual(self.fuse()[0], 0)
        consumptions = self.consumptions()
        self.sql("UPDATE events SET title = 'changed' WHERE event_id = ?", (self.retained_id(),))
        self.assert_rejected("digest_mismatch", apply=False)
        self.assertEqual(self.consumptions(), consumptions)

    def test_legacy_bootstrap_cannot_bypass_v2_once_a_populate_run_exists(self):
        self.retained_cycle()
        with self.subTest("latest run v2 tampered"):
            self.sql("UPDATE events SET title = 'changed' WHERE event_id = ?", (self.retained_id(),))
            out = self.assert_rejected("digest_mismatch")
            self.assertNotIn("BOOTSTRAP", out)
        with self.subTest("staging wiped, runs kept"):
            self.sql("DELETE FROM pipeline_run_staging")
            out = self.assert_rejected("no_committed_output")
            self.assertNotIn("BOOTSTRAP", out)


class TestLoadedReportCheck(V2Fixture):
    """Step 8: what fuse_events LOADED must equal what the verified manifest attributes."""

    def assert_rejected_after_load(self, reason, load):
        before = self.canonical_snapshot()
        with mock.patch.object(fuse_events, "load_reports", side_effect=load), \
                mock.patch.object(FusionEngine, "process_batch") as process, \
                mock.patch.object(fuse_events, "persist") as persist:
            code, out = self.fuse()
        self.assertEqual(code, 3, out)
        self.assertIn(f"REFUZ INTRARE FUZIUNE ({reason})", out)
        process.assert_not_called()
        persist.assert_not_called()
        self.assertEqual(self.canonical_snapshot(), before)
        self.assertEqual(self.consumptions(), [])

    def test_loaded_report_not_in_the_manifest_is_rejected(self):
        self.retained_cycle()
        real = fuse_events.load_reports
        extra = EventReport(report_id="evt-extra-report", structured_event=_extra_event())
        self.assert_rejected_after_load("unattributed_report", lambda conn, limit: real(conn, limit) + [extra])

    def test_loaded_report_differing_from_the_manifest_is_rejected(self):
        self.retained_cycle()
        real = fuse_events.load_reports

        def load(conn, limit):
            reports = real(conn, limit)
            reports[0].structured_event.title = "altered after verification"
            return reports
        self.assert_rejected_after_load("loaded_report_mismatch", load)

    def test_incomplete_load_without_limit_is_rejected(self):
        self.retained_cycle()
        real = fuse_events.load_reports
        self.assert_rejected_after_load("loaded_report_mismatch", lambda conn, limit: real(conn, limit)[:1])

    def test_limited_load_is_a_subset_and_fully_attributed(self):
        self.retained_cycle()
        code, out = self.fuse("--limit", "1")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.consumptions()[0][5:7], (1, 0))

    def test_record_consumption_refuses_an_unattributed_report(self):
        self.retained_cycle()
        conn = self.ledger_conn()
        # M03 (Phase 0, intended M02 contract change): a dry run on a database
        # FILE no longer creates the ledger tables (QB-194), so this apply-path
        # check (record_consumption is only ever called with --apply) prepares
        # the ledger with apply=True, on the disposable test database.
        prepared = fusion_input_gate.prepare_ledger(conn, apply=True)
        conn.execute("BEGIN")
        admitted = fusion_input_gate.admit(conn, prepared)
        with self.assertRaisesRegex(run_ledger.LedgerError, "not attributed"):
            fusion_input_gate.record_consumption(conn, admitted, [_extra_event()])
        conn.rollback()
        conn.close()


# ======================================================================
# Lifecycle: T1 boundary, T2, reconciliation, legacy v1 runs
# ======================================================================

class TestLifecycleV2(V2Fixture):
    def test_manifest_is_staged_in_the_single_t1_commit(self):
        from tests.scripts import test_td35_stage2_run_ledger as stage2
        stage2.COMMITS.clear()
        self.run_cli(counting=True)
        staged_commits = [c for c in stage2.COMMITS if c["staged"]]
        self.assertEqual(staged_commits[0]["states"][-1][0], "started")    # staged while 'started' (T1)
        self.assertEqual(staged_commits[0]["events"], 3)

    def test_run_with_only_retained_reports_still_stages_inside_t1(self):
        self.run_cli()
        code, out = self.run_cli("--since", "2099-01-01")                 # writes and deletes nothing
        self.assertEqual(code, 0, out)
        m = self.manifest()
        self.assertEqual((len(m["produced"]), len(m["retained"]), m["links"]), (0, 3, []))
        self.assertEqual(self.latest_run()[1], "confirmed")
        self.assertEqual(self.fuse()[0], 0)
        self.assertEqual(self.consumptions()[0][5:7], (3, 0))

    def test_report_added_between_t1_and_t2_orphans_the_run(self):
        real = run_ledger.confirm_run

        def insert_then_confirm(conn, run_id):
            EventRepository(conn).save(_extra_event())
            return real(conn, run_id)
        with mock.patch.object(populate_events.run_ledger, "confirm_run", side_effect=insert_then_confirm):
            self.run_cli()
        self.assertEqual(self.latest_run()[1], "orphaned")
        self.assertIn("unattributed", self.latest_run()[6])
        self.assert_rejected("upstream_orphaned")

    def test_interrupted_t2_reconciles_with_the_v2_recipe(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            self.retained_cycle()
        self.assertEqual(self.latest_run()[1], "started")
        self.assertEqual(self.fuse()[0], 0)
        self.assertEqual(self.latest_run()[1], "reconciled_confirmed")

    def test_v1_runs_still_verify_with_the_v1_recipe(self):
        self.stage_v1_instead()
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.verify_committed(conn, self.latest_run()[0]), (True, ""))
        conn.close()

    def test_durability_verification_uses_the_complete_set(self):
        self.retained_cycle()
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.verify_prior_durability(conn, STAGE, "run-v1")["result"], "durable")
        conn.execute("UPDATE events SET title = 'changed' WHERE event_id = ?", (self.retained_id(),))
        conn.commit()
        self.assertEqual(run_ledger.verify_prior_durability(conn, STAGE, "run-v2")["result"], "durability_revoked")
        conn.close()


# ======================================================================
# Regression: fusion output and the inclusion rule
# ======================================================================

class TestFusionOutputUnchanged(V2Fixture):
    def test_gated_fusion_with_retained_reports_equals_the_pre_gate_path_including_fusion_timeline(self):
        self.retained_cycle()
        twin = os.path.join(self.dir, "twin.db")
        shutil.copy(self.db, twin)
        self.assertEqual(self.fuse()[0], 0)
        conn = sqlite3.connect(twin)
        fuse_events.initialize_event_schema(conn)
        fuse_events.initialize_fusion_schema(conn)
        reports = fuse_events.load_reports(conn, None)
        engine = FusionEngine()
        engine.process_batch(reports)
        with contextlib.redirect_stdout(io.StringIO()):
            fuse_events.persist(conn, engine, loaded_report_ids={r.report_id for r in reports})
        conn.close()

        def tables(path):
            c = sqlite3.connect(path)
            try:
                out = {}
                for table in CANONICAL_TABLES[:-1]:
                    cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})") if not r[1].endswith("_at")]
                    out[table] = sorted(tuple(r) for r in c.execute(f"SELECT {', '.join(cols)} FROM {table}"))
                return out
            finally:
                c.close()
        gated, direct = tables(self.db), tables(twin)
        self.assertTrue(gated["fusion_timeline"])
        self.assertEqual(gated, direct)
        self.assertIn(self.retained_id(), {r[0] for r in self.sql("SELECT report_id FROM canonical_event_reports")})

    def test_inclusion_rule_matches_the_fusion_report_selection_query(self):
        import inspect
        source = inspect.getsource(fuse_events.load_reports)
        self.assertIn('"SELECT event_id FROM events ORDER BY publication_time DESC, event_id"', source)
        self.assertNotIn("WHERE", source)
        self.assertEqual(run_ledger.ELIGIBLE_TABLE, "events")


if __name__ == "__main__":
    unittest.main()
