"""
tests/scripts/test_td35_scope_c_fusion_gate.py
--------------------------------------------------
TD-35 Stage 2 scope C: the fail-closed input gate of `fuse_events`.

Every case uses DISPOSABLE SQLite files in temporary directories and drives
the real CLIs: `populate_events.main()` (via the Stage 2 fixture) and
`fuse_events.main()`. One case runs `scripts/fuse_events.py` as a real
subprocess to prove the process exit code.
"""

import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import fuse_events, populate_events  # noqa: E402
from src.data_access.event_repository import EventRepository  # noqa: E402
from src.events.extractor import EventExtractor  # noqa: E402
from src.fusion.engine import FusionEngine  # noqa: E402
from src.pipeline import fusion_input_gate, run_ledger  # noqa: E402
from tests.scripts.test_td35_stage2_run_ledger import ARTICLES, Fixture  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CANONICAL_TABLES = ("canonical_events", "canonical_event_participants", "canonical_event_reports",
                    "fusion_decisions", "fusion_contradictions", "fusion_timeline", "fusion_review_cases",
                    "canonical_event_identity", "pipeline_run_consumption")
STAGE = populate_events.STAGE_NAME


class GateFixture(Fixture):
    def fuse(self, *extra, apply=True):
        argv = sys.argv
        sys.argv = ["fuse_events.py", "--db", self.db, "--max-db-mb", "500",
                    *(["--apply"] if apply else []), *extra]
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = fuse_events.main()
            return code, out.getvalue()
        finally:
            sys.argv = argv

    def canonical_snapshot(self):
        conn = sqlite3.connect(self.db)
        try:
            present = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            digest = {}
            for table in CANONICAL_TABLES:
                if table in present:
                    rows = sorted(repr(tuple(r)) for r in conn.execute(f"SELECT * FROM {table}"))
                    digest[table] = (len(rows), hashlib.sha256("\n".join(rows).encode()).hexdigest())
                else:   # absent == empty: fuse_events has always created its schema, even in a dry run
                    digest[table] = (0, hashlib.sha256(b"").hexdigest())
            return digest
        finally:
            conn.close()

    def consumptions(self):
        return self.sql("SELECT consumed_run_id, consumed_state, consumed_digest, bootstrap, consumed_at, "
                        "input_report_count, unattributed_report_count, input_report_digest "
                        "FROM pipeline_run_consumption ORDER BY consumed_at")

    def staged_digest(self, run_id):
        return self.sql("SELECT output_digest FROM pipeline_run_staging WHERE run_id = ?", (run_id,))[0][0]

    def latest_run(self):
        return self.runs()[-1]

    def assert_rejected(self, reason, *extra, apply=True):
        before = self.canonical_snapshot()
        with mock.patch.object(fuse_events, "persist") as persist, \
                mock.patch.object(fuse_events, "load_reports") as load, \
                mock.patch.object(FusionEngine, "process_batch") as process:
            code, out = self.fuse(*extra, apply=apply)
        self.assertEqual(code, 3, out)
        self.assertIn(f"REFUZ INTRARE FUZIUNE ({reason})", out)
        # The gate ran BEFORE anything downstream: nothing was even loaded.
        load.assert_not_called()
        process.assert_not_called()
        persist.assert_not_called()
        self.assertEqual(self.canonical_snapshot(), before)
        return out

    def tamper_events(self):
        self.sql("UPDATE events SET title = 'tampered' WHERE rowid = (SELECT MIN(rowid) FROM events)")


# ======================================================================
# Admitted inputs
# ======================================================================

class TestAdmitted(GateFixture):
    def test_confirmed_run_with_matching_digest_permits_fusion_and_is_recorded(self):
        self.run_cli()
        run_id, state = self.latest_run()[:2]
        self.assertEqual(state, "confirmed")
        code, out = self.fuse()
        self.assertEqual(code, 0, out)
        self.assertGreater(self.sql("SELECT COUNT(*) FROM canonical_events")[0][0], 0)
        (consumed_run_id, consumed_state, digest, bootstrap, consumed_at, count, unattributed, input_digest), = \
            self.consumptions()
        self.assertEqual((consumed_run_id, consumed_state, bootstrap), (run_id, "confirmed", 0))
        self.assertEqual(digest, self.staged_digest(run_id))
        self.assertEqual((count, unattributed), (3, 0))
        self.assertTrue(input_digest.startswith("fusion-input-v1:sha256:"))
        self.assertGreaterEqual(consumed_at, self.latest_run()[2])         # after confirmation

    def test_reconciled_confirmed_run_permits_fusion_after_interrupted_t2(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            self.run_cli()
        self.assertEqual(self.latest_run()[1], "started")
        code, out = self.fuse()
        self.assertEqual(code, 0, out)
        self.assertIn("reconciled_confirmed", out)
        self.assertEqual(self.latest_run()[1], "reconciled_confirmed")
        self.assertEqual(self.consumptions()[0][:2], (self.latest_run()[0], "reconciled_confirmed"))

    def test_durable_run_permits_fusion(self):
        self.run_cli()
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.verify_prior_durability(conn, STAGE, "run-external")["result"], "durable")
        conn.close()
        code, out = self.fuse()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.consumptions()[0][1], "durable")

    def test_older_superseded_run_does_not_block_a_confirmed_latest_run(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            self.run_cli()
        with mock.patch.object(populate_events.run_ledger, "reconcile_runs", return_value={}):
            self.run_cli()
        code, out = self.fuse()
        self.assertEqual(code, 0, out)
        self.assertEqual([r[1] for r in self.runs()], ["superseded_unconfirmed", "confirmed"])

    def test_later_populate_run_replaces_the_consumed_attribution(self):
        self.run_cli()
        first = self.latest_run()[0]
        self.assertEqual(self.fuse()[0], 0)
        self.sql("UPDATE articles SET title = 'NVIDIA agrees to acquire Company Y for $9 billion' "
                 "WHERE article_id = 'a1'")
        self.run_cli()
        second = self.latest_run()[0]
        self.assertNotEqual(first, second)
        self.assertNotEqual(self.staged_digest(first), self.staged_digest(second))
        self.assertEqual(self.fuse()[0], 0)
        records = self.consumptions()
        self.assertEqual([(r[0], r[2]) for r in records],
                         [(first, self.staged_digest(first)), (second, self.staged_digest(second))])
        manifest = json.loads(self.sql("SELECT manifest_json FROM pipeline_run_staging WHERE run_id = ?",
                                       (second,))[0][0])
        fused = {r[0] for r in self.sql("SELECT report_id FROM canonical_event_reports")}
        # Manifest v2: the fused set is the whole attributed set (produced + retained).
        self.assertEqual(fused, {e[0] for e in manifest["produced"] + manifest["retained"]})
        self.assertNotEqual(self.consumptions()[0][7], self.consumptions()[1][7])   # input digests differ

    def test_dry_run_is_gated_but_writes_nothing(self):
        self.run_cli()
        before = self.canonical_snapshot()
        code, out = self.fuse(apply=False)
        self.assertEqual(code, 0, out)
        self.assertIn("Poarta intrare fuziune: admis", out)
        self.assertEqual(self.canonical_snapshot(), before)

    def test_dry_run_previews_reconciliation_without_settling(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            self.run_cli()
        code, out = self.fuse(apply=False)
        self.assertEqual(code, 0, out)
        self.assertIn("reconcilierea care ar urma", out)
        self.assertEqual(self.latest_run()[1:3], ("started", None))         # nothing settled

    def test_report_outside_the_manifest_is_now_rejected_not_counted(self):
        # PREMISE SUPERSEDED by manifest v2: under v1 this row was fused and
        # merely counted as unattributed (count 4, unattributed 1). v2 covers
        # the whole eligible set, so an eligible report no run attributes rejects.
        self.run_cli()
        # A retained report produced by an earlier, unattributed run (not in this manifest).
        event = EventExtractor().extract_from_article(
            {"article_id": "legacy-1", "title": ARTICLES[2][1], "summary": "Deal.", "source_name": "Reuters",
             "published_at": __import__("datetime").datetime(2020, 1, 1, tzinfo=__import__("datetime").timezone.utc)},
            entity_ids=["apple"])[0]
        event.event_id = "evt-legacy-retained"
        conn = sqlite3.connect(self.db)
        EventRepository(conn).save(event)
        conn.close()
        out = self.assert_rejected("digest_mismatch")
        self.assertIn("eligible report not in the manifest (unattributed): evt-legacy-retained", out)


# ======================================================================
# Rejected inputs: exit 3, nothing loaded, canonical state unchanged
# ======================================================================

class TestRejected(GateFixture):
    def setUp(self):
        super().setUp()
        # A successful first cycle, so there IS committed canonical state to protect.
        self.run_cli()
        self.assertEqual(self.fuse()[0], 0)

    def test_started_run_that_cannot_be_confirmed_is_rejected_after_reconciliation(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            self.run_cli()
        self.tamper_events()
        self.assert_rejected("upstream_orphaned")
        self.assertEqual(self.latest_run()[1], "orphaned")                  # reconciliation ran first

    def test_interrupted_t1_failed_run_is_rejected_even_though_older_output_verifies(self):
        with mock.patch.object(EventRepository, "link_article", side_effect=RuntimeError("crash in T1")):
            self.assertEqual(self.run_cli()[0], 1)
        self.assertEqual(self.latest_run()[1], "started")
        out = self.assert_rejected("latest_run_not_committed")
        self.assertIn("failed", out)
        self.assertEqual(self.latest_run()[1], "failed")

    def test_failed_run_is_rejected(self):
        with mock.patch.object(EventRepository, "save", side_effect=RuntimeError("crash")):
            self.run_cli()
        conn = self.ledger_conn()
        run_ledger.reconcile_runs(conn, STAGE)
        conn.close()
        self.assertEqual(self.latest_run()[1], "failed")
        self.assert_rejected("latest_run_not_committed")

    def test_orphaned_run_is_rejected(self):
        real = run_ledger.confirm_run

        def tamper_then_confirm(conn, run_id):
            conn.execute("UPDATE events SET title = 'x' WHERE rowid = (SELECT MIN(rowid) FROM events)")
            conn.commit()
            return real(conn, run_id)
        with mock.patch.object(populate_events.run_ledger, "confirm_run", side_effect=tamper_then_confirm):
            self.run_cli()
        self.assertEqual(self.latest_run()[1], "orphaned")
        self.assert_rejected("upstream_orphaned")

    def test_superseded_unconfirmed_latest_run_is_rejected(self):
        self.run_cli()
        self.sql("UPDATE pipeline_runs SET state = 'superseded_unconfirmed', confirmed_at = NULL WHERE run_id = ?",
                 (self.latest_run()[0],))
        self.assert_rejected("upstream_superseded_unconfirmed")

    def test_durability_revoked_run_is_rejected(self):
        self.run_cli()
        conn = self.ledger_conn()
        run_ledger.verify_prior_durability(conn, STAGE, "run-v1")
        conn.execute("UPDATE events SET title = 'changed' WHERE rowid = (SELECT MIN(rowid) FROM events)")
        conn.commit()
        self.assertEqual(run_ledger.verify_prior_durability(conn, STAGE, "run-v2")["result"], "durability_revoked")
        conn.close()
        self.assert_rejected("upstream_durability_revoked")

    def test_tampered_report_row_child_row_or_link_is_a_digest_mismatch(self):
        tampering = {
            "report": "UPDATE events SET title = 'tampered' WHERE rowid = (SELECT MIN(rowid) FROM events)",
            "child": "DELETE FROM event_participants WHERE rowid = (SELECT MIN(rowid) FROM event_participants)",
            "link": "DELETE FROM article_event_links WHERE rowid = (SELECT MIN(rowid) FROM article_event_links)",
        }
        for name, statement in tampering.items():
            with self.subTest(name):
                self.run_cli()                                              # fresh confirmed run
                self.sql(statement)
                self.assert_rejected("digest_mismatch")

    def test_missing_staging_record_for_the_latest_run_is_rejected(self):
        self.run_cli()
        self.sql("DELETE FROM pipeline_run_staging WHERE run_id = ?", (self.latest_run()[0],))
        self.assert_rejected("latest_run_not_committed")

    def test_no_staging_record_for_any_recorded_run_is_rejected(self):
        self.sql("DELETE FROM pipeline_run_staging")
        self.assert_rejected("no_committed_output")

    def test_corrupt_or_incomplete_manifest_is_rejected(self):
        def manifest_without(key):
            m = json.loads(self.sql("SELECT manifest_json FROM pipeline_run_staging WHERE run_id = ?",
                                    (self.latest_run()[0],))[0][0])
            m.pop(key)
            return run_ledger._canonical(m)
        cases = {
            "not json": ("manifest_json", lambda: "{"),
            "missing key": ("manifest_json", lambda: manifest_without("links")),
            "non-canonical form": ("manifest_json", lambda: json.dumps(json.loads(self.sql(
                "SELECT manifest_json FROM pipeline_run_staging WHERE run_id = ?",
                (self.latest_run()[0],))[0][0]), indent=1)),
            "count mismatch": ("expected_report_count", lambda: 99),
            "unknown manifest recipe": ("manifest_recipe", lambda: "populate-manifest-v0"),
            "unknown digest recipe": ("digest_recipe", lambda: "populate-output-digest-v9"),
            "malformed digest": ("output_digest", lambda: "populate-output-digest-v1:sha256:abc"),
        }
        for name, (column, value) in cases.items():
            with self.subTest(name):
                self.run_cli()
                self.sql(f"UPDATE pipeline_run_staging SET {column} = ? WHERE run_id = ?",
                         (value(), self.latest_run()[0]))
                reason = "unknown_recipe" if "recipe" in name else "corrupt_manifest"
                self.assert_rejected(reason)

    def test_digest_altered_in_the_ledger_is_rejected(self):
        self.run_cli()
        self.sql("UPDATE pipeline_run_staging SET output_digest = ? WHERE run_id = ?",
                 (run_ledger.DIGEST_RECIPE_V2 + ":sha256:" + "0" * 64, self.latest_run()[0]))
        self.assert_rejected("digest_mismatch")

    def test_inconsistent_or_corrupt_ledger_is_rejected(self):
        with self.subTest("staging table missing"):
            self.sql("ALTER TABLE pipeline_run_staging RENAME TO staging_aside")
            self.assert_rejected("ledger_inconsistent")
            self.sql("ALTER TABLE staging_aside RENAME TO pipeline_run_staging")
        with self.subTest("dangling staging row"):
            self.sql("INSERT INTO pipeline_run_staging VALUES ('run-ghost','a','b','c','{}',0,0,0)")
            self.assert_rejected("ledger_inconsistent")
            self.sql("DELETE FROM pipeline_run_staging WHERE run_id = 'run-ghost'")
        with self.subTest("missing column"):
            self.sql("ALTER TABLE pipeline_run_consumption DROP COLUMN code_commit")
            self.assert_rejected("ledger_corrupt")

    def test_missing_or_corrupt_timestamps_are_rejected(self):
        for value, reason in (("", "missing_timestamp"), ("not-a-time", "corrupt_timestamp"),
                              ("2026-11-11T10:00:00", "corrupt_timestamp")):
            with self.subTest(value):
                self.run_cli()
                run_id = self.latest_run()[0]
                original = self.sql("SELECT started_at FROM pipeline_runs WHERE run_id = ?", (run_id,))[0][0]
                self.sql("UPDATE pipeline_runs SET started_at = ? WHERE run_id = ?", (value, run_id))
                self.assert_rejected(reason)
                self.sql("UPDATE pipeline_runs SET started_at = ? WHERE run_id = ?", (original, run_id))

    def test_confirmation_before_start_is_inconsistent(self):
        self.run_cli()
        self.sql("UPDATE pipeline_runs SET confirmed_at = '2000-01-01T00:00:00+00:00' WHERE run_id = ?",
                 (self.latest_run()[0],))
        self.assert_rejected("ledger_inconsistent")

    def test_ambiguous_ordering_is_rejected(self):
        self.run_cli()
        first, second = self.runs()[-2][0], self.runs()[-1][0]
        with self.subTest("equal started_at"):
            start = self.sql("SELECT started_at FROM pipeline_runs WHERE run_id = ?", (second,))[0][0]
            original = self.sql("SELECT started_at FROM pipeline_runs WHERE run_id = ?", (first,))[0][0]
            self.sql("UPDATE pipeline_runs SET started_at = ? WHERE run_id = ?", (start, first))
            self.assert_rejected("ambiguous_order")
            self.sql("UPDATE pipeline_runs SET started_at = ? WHERE run_id = ?", (original, first))
        with self.subTest("insertion order disagrees with started_at"):
            self.sql("UPDATE pipeline_runs SET started_at = '2099-01-01T00:00:00+00:00' WHERE run_id = ?", (first,))
            self.assert_rejected("ambiguous_order")

    def test_dry_run_rejects_too(self):
        self.tamper_events()
        self.assert_rejected("digest_mismatch", apply=False)

    def test_rejection_is_a_nonzero_process_exit(self):
        self.tamper_events()
        before = self.canonical_snapshot()
        result = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "fuse_events.py"), "--db", self.db,
                                 "--max-db-mb", "500", "--apply"], capture_output=True, text=True,
                                env={**os.environ, "PYTHONIOENCODING": "utf-8"}, cwd=REPO)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn("REFUZ INTRARE FUZIUNE (digest_mismatch)", result.stdout)
        self.assertEqual(self.canonical_snapshot(), before)


# ======================================================================
# Legacy bootstrap -- RETIRED (TD-35 B-5)
# ======================================================================
#
# PREMISE SUPERSEDED. These tests used to prove that the one-time
# `legacy_unattributed` bootstrap was available while no populate run had
# ever been recorded, and only then. B-5 (integrated pre-adoption review)
# showed that condition is read from rows a restored database can lack, so
# the adopted code retires the exception: every case below is now REJECTED.
# The two cases that already expected rejection keep their assertions.

class TestBootstrap(GateFixture):
    def save_legacy_reports(self):
        conn = sqlite3.connect(self.db)
        repo = EventRepository(conn)
        for article_id, title, entity in ARTICLES:
            event = EventExtractor().extract_from_article(
                {"article_id": article_id, "title": title, "summary": "Deal.", "source_name": "Reuters",
                 "published_at": __import__("datetime").datetime(2026, 8, 3, 13, 5,
                                                                 tzinfo=__import__("datetime").timezone.utc)},
                entity_ids=[entity])[0]
            repo.save(event)
        conn.close()

    def test_no_populate_run_ever_recorded_is_rejected_bootstrap_retired(self):
        # Was: test_no_populate_run_ever_recorded_allows_the_legacy_bootstrap (admitted, 3 unattributed).
        self.save_legacy_reports()
        out = self.assert_rejected("no_populate_run")
        self.assertIn("retired", out)
        self.assertNotIn("BOOTSTRAP", out)
        self.assertEqual(self.consumptions(), [])

    def test_failed_run_after_legacy_reports_is_rejected(self):
        # Was: test_bootstrap_is_unavailable_once_any_populate_run_is_recorded (first fused via bootstrap).
        self.save_legacy_reports()
        self.assert_rejected("no_populate_run")                             # no bootstrap use first
        with mock.patch.object(EventRepository, "save", side_effect=RuntimeError("crash")):
            self.run_cli()                                                  # a recorded, failed run
        out = self.assert_rejected("no_committed_output")
        self.assertNotIn("BOOTSTRAP", out)

    def test_bootstrap_never_bypasses_a_started_or_orphaned_run(self):
        self.save_legacy_reports()
        for state, confirmed_at in (("started", None), ("orphaned", None), ("superseded_unconfirmed", None),
                                    ("failed", None)):
            with self.subTest(state):
                conn = self.ledger_conn()
                conn.execute("DELETE FROM pipeline_runs")
                conn.execute("INSERT INTO pipeline_runs (run_id, stage, state, started_at, confirmed_at) "
                             "VALUES ('run-x', ?, ?, '2026-11-11T00:00:00+00:00', ?)", (STAGE, state, confirmed_at))
                conn.commit()
                conn.close()
                out = self.assert_rejected("no_committed_output")
                self.assertNotIn("BOOTSTRAP", out)

    def test_wiped_ledger_after_an_attributed_consumption_is_rejected(self):
        # Was: rejected as `bootstrap_unavailable`; the reason is now the general `no_populate_run`.
        self.run_cli()
        self.assertEqual(self.fuse()[0], 0)                                 # attributed consumption
        self.sql("DELETE FROM pipeline_run_staging")
        self.sql("DELETE FROM pipeline_runs")                               # ledger rows wiped
        self.assert_rejected("no_populate_run")

    def test_dry_run_without_a_populate_run_is_rejected_and_writes_nothing(self):
        # Was: test_bootstrap_dry_run_writes_no_attribution (dry-run bootstrap admitted, exit 0).
        self.save_legacy_reports()
        self.assert_rejected("no_populate_run", apply=False)
        # M02 (QB-194): a dry run no longer creates the ledger tables in the file.
        present = self.sql("SELECT 1 FROM sqlite_master WHERE name = 'pipeline_run_consumption'")
        self.assertEqual(self.consumptions() if present else [], [])


# ======================================================================
# Ordering and atomicity of the gate relative to persistence
# ======================================================================

class TestOrdering(GateFixture):
    def test_gate_runs_before_loading_and_before_persistence(self):
        self.run_cli()
        order = []
        real_admit, real_load, real_persist = fusion_input_gate.admit, fuse_events.load_reports, fuse_events.persist

        def admit(*a, **k):
            order.append("admit")
            return real_admit(*a, **k)

        def load(*a, **k):
            order.append("load_reports")
            return real_load(*a, **k)

        def persist(*a, **k):
            order.append("persist")
            return real_persist(*a, **k)
        with mock.patch.object(fusion_input_gate, "admit", side_effect=admit), \
                mock.patch.object(fuse_events, "load_reports", side_effect=load), \
                mock.patch.object(fuse_events, "persist", side_effect=persist):
            self.assertEqual(self.fuse()[0], 0)
        self.assertEqual(order, ["admit", "load_reports", "persist"])

    def test_verification_load_and_output_share_one_transaction(self):
        self.run_cli()
        seen = {}
        real_load = fuse_events.load_reports

        def load(conn, limit):
            seen["in_transaction_at_load"] = conn.in_transaction
            return real_load(conn, limit)
        with mock.patch.object(fuse_events, "load_reports", side_effect=load):
            self.assertEqual(self.fuse()[0], 0)
        self.assertTrue(seen["in_transaction_at_load"])

    def test_consumption_record_exists_only_with_committed_output(self):
        self.run_cli()
        before = self.canonical_snapshot()

        def boom(conn, *a, **k):
            conn.execute("DELETE FROM canonical_events")
            raise RuntimeError("persist failed mid-way")
        with mock.patch.object(fuse_events, "persist", side_effect=boom):
            with self.assertRaises(RuntimeError):
                self.fuse()
        self.assertEqual(self.canonical_snapshot(), before)
        self.assertEqual(self.consumptions(), [])

    def test_gate_changes_no_fusion_output_including_fusion_timeline(self):
        """Gated fusion writes exactly what the pre-gate path writes (time-of-run columns masked)."""
        self.run_cli()
        twin = os.path.join(self.dir, "twin.db")
        shutil.copy(self.db, twin)
        self.assertEqual(self.fuse()[0], 0)                                 # through the gate
        conn = sqlite3.connect(twin)                                        # the pre-gate path, directly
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
                for table in CANONICAL_TABLES[:-1]:                         # all but pipeline_run_consumption
                    cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})") if not r[1].endswith("_at")]
                    out[table] = sorted(tuple(r) for r in c.execute(f"SELECT {', '.join(cols)} FROM {table}"))
                return out
            finally:
                c.close()
        gated, direct = tables(self.db), tables(twin)
        self.assertTrue(gated["fusion_timeline"])
        self.assertEqual(gated, direct)


# ======================================================================
# Workflow compatibility (static; no workflow is run or changed)
# ======================================================================

class TestWorkflowCompatibility(unittest.TestCase):
    def read(self, rel):
        with open(os.path.join(REPO, rel), encoding="utf-8") as handle:
            return handle.read()

    def test_pipeline_step_3_still_counts_a_nonzero_fusion_exit_as_failure(self):
        text = self.read(".github/workflows/pipeline.yml")
        self.assertIn("name: '3/16 Fuse events'\n        id: s03\n        continue-on-error: true\n"
                      "        run: python scripts/fuse_events.py --apply", text)
        self.assertIn('"${{ steps.s03.outcome }}"', text)
        self.assertIn('[ "$o" = "failure" ] && FAILED=$((FAILED+1))', text)

    def test_no_workflow_passes_a_gate_bypass(self):
        folder = os.path.join(REPO, ".github", "workflows")
        for name in os.listdir(folder):
            text = self.read(os.path.join(".github", "workflows", name))
            for marker in ("skip-gate", "no-gate", "legacy_unattributed", "pipeline_run_consumption"):
                self.assertNotIn(marker, text, name)


if __name__ == "__main__":
    unittest.main()
