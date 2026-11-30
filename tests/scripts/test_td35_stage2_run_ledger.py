"""
tests/scripts/test_td35_stage2_run_ledger.py
------------------------------------------------
TD-35 Stage 2 (Scope A): T0/T1/T2 for populate_events, the run ledger,
the repository's opt-in deferred-commit mode, reconciliation, and the
opt-in durability verification.

Every case runs against DISPOSABLE SQLite files (temporary directories)
or in-memory databases, mostly through the real `populate_events.main()`.
No real database is opened.
"""

import contextlib
import io
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import populate_events  # noqa: E402
from src.data_access.event_repository import EventRepository, initialize_event_schema  # noqa: E402
from src.data_access.news_schema import initialize_news_schema  # noqa: E402
from src.data_access.pipeline_runs_schema import initialize_pipeline_runs_schema  # noqa: E402
from src.domain.event_models import ArticleEventLink, ArticleEventRelation  # noqa: E402
from src.events.extractor import EventExtractor  # noqa: E402
from src.news_database import NewsDatabase  # noqa: E402
from src.pipeline import run_ledger  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REPORT_TABLES = run_ledger.REPORT_TABLES
ARTICLES = [
    ("a1", "NVIDIA agrees to acquire Company Y for $2 billion", "nvidia"),
    ("a2", "NVIDIA to acquire Company Z in a $3 billion deal", "nvidia"),
    ("a3", "Apple agrees to acquire Company Q for $1 billion", "apple"),
]

COMMITS = []


class CountingConnection(sqlite3.Connection):
    """Records, at each commit, whether staging exists and the run's state (inside the transaction)."""

    def commit(self):
        try:
            staged = self.execute("SELECT COUNT(*) FROM pipeline_run_staging").fetchone()[0]
            states = self.execute("SELECT state, confirmed_at FROM pipeline_runs ORDER BY started_at").fetchall()
            events = self.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        except sqlite3.OperationalError:
            staged, states, events = None, None, None
        COMMITS.append({"staged": staged, "states": [tuple(s) for s in states] if states else states,
                        "events": events})
        return super().commit()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "fixture.db")
        # M03 (QB-042): retention needs an archive directory it can read; a
        # MISSING one now suspends every "article gone" deletion. An empty one
        # is genuine "nothing archived yet".
        os.makedirs(os.path.join(self.dir, "archives"), exist_ok=True)
        NewsDatabase(self.db).close()
        conn = sqlite3.connect(self.db)
        initialize_news_schema(conn)
        initialize_event_schema(conn)
        conn.commit()
        conn.close()
        for article_id, title, entity in ARTICLES:
            self.add_article(article_id, title, entity)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def sql(self, statement, params=()):
        conn = sqlite3.connect(self.db)
        try:
            rows = conn.execute(statement, params).fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()

    def add_article(self, article_id, title, entity, extra_entity=None):
        self.sql("INSERT INTO articles (article_id, url, title, summary, source, published_at, collected_at, "
                 "stored_at) VALUES (?,?,?,?,?,?,?,?)",
                 (article_id, "http://x/" + article_id, title, "Deal expected to close.", "Reuters",
                  "2026-08-03T13:05:00+00:00", "2026-08-04T11:58:44+00:00", "2026-08-04T11:58:48+00:00"))
        for e in [entity] + ([extra_entity] if extra_entity else []):
            self.sql("INSERT INTO article_entities (article_id, entity_type, entity_id) VALUES (?,?,?)",
                     (article_id, "company", e))

    def run_cli(self, *extra, counting=False):
        argv = sys.argv
        sys.argv = ["populate_events.py", "--db", self.db, "--max-db-mb", "500", "--apply", *extra]
        real_connect = sqlite3.connect
        try:
            out = io.StringIO()
            ctx = (mock.patch.object(populate_events.sqlite3, "connect",
                                     side_effect=lambda path, *a, **k: real_connect(path, factory=CountingConnection))
                   if counting else contextlib.nullcontext())
            with ctx, contextlib.redirect_stdout(out):
                code = populate_events.main()
            return code, out.getvalue()
        finally:
            sys.argv = argv

    def snapshot(self):
        return {t: sorted(self.sql(f"SELECT * FROM {t}")) for t in REPORT_TABLES}

    def runs(self):
        return self.sql("SELECT run_id, state, confirmed_at, durable_at, durable_verified_by_run, attempt, note "
                        "FROM pipeline_runs ORDER BY started_at, run_id")

    def ledger_conn(self):
        conn = sqlite3.connect(self.db)
        initialize_pipeline_runs_schema(conn)
        conn.commit()
        return conn


# ======================================================================
# T1 atomicity: injected failures leave the previous state intact
# ======================================================================

class TestT1Atomicity(Fixture):
    def setUp(self):
        super().setUp()
        code, _ = self.run_cli()
        self.assertEqual(code, 0)
        # Prepare a second run that would change state: one stale report
        # (article a3 gone everywhere -> retention deletes it), one changed
        # report (a1 retitled), one new report (a4).
        self.sql("DELETE FROM article_entities WHERE article_id = 'a3'")
        self.sql("DELETE FROM articles WHERE article_id = 'a3'")
        self.sql("UPDATE articles SET title = 'NVIDIA agrees to acquire Company Y for $2.5 billion' "
                 "WHERE article_id = 'a1'")
        self.add_article("a4", "Apple to acquire Company R in a $4 billion deal", "apple")
        self.baseline = self.snapshot()
        self.baseline_runs = self.runs()

    def assert_failed_run_left_no_trace(self, code, out):
        self.assertEqual(code, 1, out)
        self.assertIn("EROARE T1", out)
        self.assertEqual(self.snapshot(), self.baseline)                 # previous state intact
        runs = self.runs()
        self.assertEqual(len(runs), len(self.baseline_runs) + 1)
        self.assertEqual(runs[-1][1], "started")
        self.assertIsNone(runs[-1][2])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM pipeline_run_staging WHERE run_id = ?",
                                  (runs[-1][0],))[0][0], 0)
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.reconcile_runs(conn, populate_events.STAGE_NAME), {"failed": 1})
        conn.close()
        self.assertEqual(self.runs()[-1][1], "failed")
        self.baseline_runs = self.runs()                                 # allows repeated injections

    def test_failure_after_retention_deletion(self):
        real = populate_events.delete_event_reports

        def boom(conn, ids):
            real(conn, ids)
            raise RuntimeError("injected after retention deletion")
        with mock.patch.object(populate_events, "delete_event_reports", side_effect=boom):
            self.assert_failed_run_left_no_trace(*self.run_cli())

    def test_failure_after_selected_report_saves(self):
        for k in (1, 2):
            real = EventRepository.save
            calls = {"n": 0}

            def save(repo, event, **kw):
                real(repo, event, **kw)
                calls["n"] += 1
                if calls["n"] == k:
                    raise RuntimeError(f"injected after save {k}")
            with mock.patch.object(EventRepository, "save", save):
                self.assert_failed_run_left_no_trace(*self.run_cli())

    def test_failure_at_first_save_after_deletion(self):
        # The pre-Stage-2 code had already committed the retention deletion here.
        with mock.patch.object(EventRepository, "save", side_effect=RuntimeError("injected at first save")):
            self.assert_failed_run_left_no_trace(*self.run_cli())

    def test_failure_between_save_and_link(self):
        with mock.patch.object(EventRepository, "link_article", side_effect=RuntimeError("injected before link")):
            self.assert_failed_run_left_no_trace(*self.run_cli())

    def test_failure_before_staging(self):
        with mock.patch.object(populate_events.run_ledger, "stage_output",
                               side_effect=RuntimeError("injected before staging")):
            self.assert_failed_run_left_no_trace(*self.run_cli())

    def test_failure_after_staging_before_commit(self):
        real = run_ledger.stage_output

        def staged_then_boom(conn, run_id, manifest):
            real(conn, run_id, manifest)
            raise RuntimeError("injected after staging")
        with mock.patch.object(populate_events.run_ledger, "stage_output", side_effect=staged_then_boom):
            self.assert_failed_run_left_no_trace(*self.run_cli())

    def test_the_prepared_change_does_apply_when_nothing_fails(self):
        code, out = self.run_cli()
        self.assertEqual(code, 0, out)
        self.assertNotEqual(self.snapshot(), self.baseline)
        self.assertEqual(self.runs()[-1][1], "confirmed")


# ======================================================================
# Transaction boundaries
# ======================================================================

class TestBoundaries(Fixture):
    def test_one_output_commit_then_a_distinct_confirmation(self):
        COMMITS.clear()
        code, out = self.run_cli(counting=True)
        self.assertEqual(code, 0, out)
        t0 = next(i for i, c in enumerate(COMMITS) if c["states"] and any(s[0] == "started" for s in c["states"]))
        after = COMMITS[t0 + 1:]
        # Exactly two commits follow T0: T1 (staging appears, run still started,
        # confirmed_at NULL) and T2 (run confirmed).
        self.assertEqual(len(after), 2, COMMITS)
        t1, t2 = after
        self.assertEqual(t1["staged"], 1)
        self.assertEqual(t1["events"], 3)
        self.assertEqual(t1["states"][-1], ("started", None))            # confirmed_at never in T1
        self.assertEqual(t2["states"][-1][0], "confirmed")
        self.assertIsNotNone(t2["states"][-1][1])
        # T0 itself carried no output.
        self.assertEqual(COMMITS[t0]["events"], 0)
        self.assertEqual(COMMITS[t0]["staged"], 0)

    def test_confirmed_at_never_written_while_t1_is_open(self):
        conn = sqlite3.connect(self.db)
        initialize_pipeline_runs_schema(conn)
        conn.commit()
        conn.execute("INSERT INTO pipeline_runs (run_id, stage, state, started_at) VALUES ('r','s','started','x')")
        self.assertTrue(conn.in_transaction)
        with self.assertRaises(run_ledger.LedgerError):
            run_ledger.confirm_run(conn, "r")
        with self.assertRaises(run_ledger.LedgerError):
            run_ledger.reconcile_runs(conn, "s")
        with self.assertRaises(run_ledger.LedgerError):
            run_ledger.verify_prior_durability(conn, "s", "x")
        conn.rollback()
        conn.close()

    def test_t2_failure_rolls_back_and_leaves_the_run_started(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            self.run_cli()
        run_id = self.runs()[-1][0]
        conn = self.ledger_conn()
        with mock.patch.object(run_ledger, "verify_committed", side_effect=RuntimeError("injected in T2")):
            with self.assertRaises(RuntimeError):
                run_ledger.confirm_run(conn, run_id)
        self.assertFalse(conn.in_transaction)
        conn.close()
        self.assertEqual(self.runs()[-1][1:3], ("started", None))

    def test_t0_refuses_to_join_an_open_transaction(self):
        conn = self.ledger_conn()
        conn.execute("INSERT INTO events (event_id, event_type, category, title, description, status, "
                     "extraction_tier, confidence_json, confidence_score, attributes_json, version) "
                     "VALUES ('x','acquisition','corporate','t','d','detected','deterministic_rule','{}',0,'{}',1)")
        with self.assertRaises(run_ledger.LedgerError):
            run_ledger.start_run(conn, "populate_events")
        conn.rollback()
        conn.close()

    def test_schema_check_forbids_inconsistent_states(self):
        conn = self.ledger_conn()
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO pipeline_runs (run_id, stage, state, started_at) "
                         "VALUES ('r','s','confirmed','x')")                 # confirmed without confirmed_at
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO pipeline_runs (run_id, stage, state, started_at, confirmed_at) "
                         "VALUES ('r2','s','started','x','y')")              # started with confirmed_at
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO pipeline_runs (run_id, stage, state, started_at, confirmed_at) "
                         "VALUES ('r3','s','durable','x','y')")              # durable without verifier
        conn.close()


# ======================================================================
# Crash reconciliation, tampering, supersession, retries
# ======================================================================

class TestReconciliation(Fixture):
    def test_interruption_between_t1_and_t2_is_reconciled_without_backdating(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            code, _ = self.run_cli()
        self.assertEqual(code, 0)
        run_id, state, confirmed_at = self.runs()[-1][:3]
        self.assertEqual((state, confirmed_at), ("started", None))
        before = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.reconcile_runs(conn, populate_events.STAGE_NAME), {"reconciled_confirmed": 1})
        conn.close()
        row = self.runs()[-1]
        self.assertEqual(row[1], "reconciled_confirmed")
        self.assertGreaterEqual(row[2], before)                          # never earlier than reconciliation

    def test_tampered_output_is_orphaned_at_t2(self):
        real = run_ledger.confirm_run

        def tamper_then_confirm(conn, run_id):
            conn.execute("UPDATE events SET title = 'tampered' WHERE rowid = (SELECT MIN(rowid) FROM events)")
            conn.commit()
            return real(conn, run_id)
        with mock.patch.object(populate_events.run_ledger, "confirm_run", side_effect=tamper_then_confirm):
            code, out = self.run_cli()
        self.assertEqual(code, 0)
        self.assertEqual(self.runs()[-1][1], "orphaned")
        self.assertIn("T2:", self.runs()[-1][6])

    def test_tampered_output_is_orphaned_at_reconciliation(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            self.run_cli()
        self.sql("DELETE FROM article_event_links WHERE rowid = (SELECT MIN(rowid) FROM article_event_links)")
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.reconcile_runs(conn, populate_events.STAGE_NAME), {"orphaned": 1})
        conn.close()

    def test_a_later_t1_supersedes_an_older_unconfirmed_run(self):
        with mock.patch.object(populate_events.run_ledger, "confirm_run", return_value="skipped"):
            self.run_cli()
        with mock.patch.object(populate_events.run_ledger, "reconcile_runs", return_value={}):
            self.run_cli()                                                  # commits T1, confirms itself
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.reconcile_runs(conn, populate_events.STAGE_NAME), {"superseded_unconfirmed": 1})
        conn.close()
        states = [r[1] for r in self.runs()]
        self.assertEqual(states, ["superseded_unconfirmed", "confirmed"])

    def test_retry_gets_a_new_run_identity(self):
        with mock.patch.object(EventRepository, "link_article", side_effect=RuntimeError("boom")):
            self.run_cli()
        code, _ = self.run_cli()
        self.assertEqual(code, 0)
        rows = self.runs()
        self.assertEqual(len({r[0] for r in rows}), 2)
        self.assertEqual([r[1] for r in rows], ["failed", "confirmed"])
        self.assertEqual([r[5] for r in rows], [1, 2])                     # attempt numbering
        for run_id, *_ in rows:
            self.assertRegex(run_id, r"^run-[0-9a-f]{24}$")


# ======================================================================
# Manifest and digest
# ======================================================================

class TestManifestDigest(unittest.TestCase):
    def build(self):
        fixture = Fixture()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        code, _ = fixture.run_cli()
        self.assertEqual(code, 0)
        return fixture.sql("SELECT manifest_json, output_digest, manifest_recipe, digest_recipe "
                           "FROM pipeline_run_staging")[0]

    def test_identical_inputs_give_identical_manifest_and_digest(self):
        a, b = self.build(), self.build()
        self.assertEqual(a, b)
        # Manifest-v2 task: populate_events now stages populate-manifest-v2 (v1 superseded).
        self.assertEqual(a[2:], ("populate-manifest-v2", "populate-output-digest-v2"))
        self.assertTrue(a[1].startswith("populate-output-digest-v2:sha256:"))

    def test_manifest_is_sorted_canonical_json(self):
        manifest_json = self.build()[0]
        import json
        manifest = json.loads(manifest_json)
        self.assertEqual(manifest_json, json.dumps(manifest, sort_keys=True, separators=(",", ":"),
                                                   ensure_ascii=False))
        for key in ("produced", "retained", "deleted"):
            self.assertEqual(manifest[key], sorted(manifest[key], key=lambda e: e[0]))
        self.assertEqual(manifest["links"], sorted(manifest["links"]))
        # v2 entries are [report_id, fingerprint, report-content-v1 hash]
        self.assertTrue(all(e[2].startswith("report-content-v1:sha256:") for e in manifest["produced"]))


# ======================================================================
# Persistence defects fixed on the opt-in path
# ======================================================================

def _event(entity_ids, article_id="a1"):
    return EventExtractor().extract_from_article(
        {"article_id": article_id, "title": ARTICLES[0][1], "summary": "Deal.", "source_name": "Reuters",
         "published_at": datetime(2026, 8, 3, 13, 5, tzinfo=timezone.utc)}, entity_ids=entity_ids)[0]


class TestChildReconciliation(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_event_schema(self.conn)
        self.repo = EventRepository(self.conn)

    def children(self, event_id):
        return {t: self.conn.execute(f"SELECT COUNT(*) FROM {t} WHERE event_id = ?", (event_id,)).fetchone()[0]
                for t in EventRepository._CHILD_TABLES}

    def test_deferred_save_removes_every_kind_of_stale_child(self):
        rich = _event(["nvidia", "company-y"])
        rich.event_id = "evt-x"
        rich.instrument_ids, rich.sector_ids = ["i1", "i2"], ["s1", "s2"]
        self.repo.save(rich, commit=False)
        lean = _event(["nvidia"])
        lean.event_id = "evt-x"
        lean.instrument_ids, lean.sector_ids = ["i1"], []
        lean.evidence = []
        lean.evidence = _event(["nvidia"], article_id="a9").evidence           # different evidence article
        self.repo.save(lean, commit=False)
        self.conn.commit()
        stored = self.repo.get("evt-x")
        self.assertEqual(sorted(p.entity_id for p in stored.participants), ["nvidia"])
        self.assertEqual([e.article_id for e in stored.evidence], ["a9"])
        self.assertEqual(stored.instrument_ids, ["i1"])
        self.assertEqual(stored.sector_ids, [])

    def test_default_save_commits_and_reconciles_owned_children(self):
        """
        Default mode commits. M03 (WP-2, QB-030, intended contract change): it
        now also reconciles the children the extraction owns -- a participant
        the re-extraction no longer produces does not survive -- while
        evidence (which `add_evidence()` may have attached) is kept.
        """
        rich = _event(["nvidia", "company-y"])
        rich.event_id = "evt-x"
        self.repo.save(rich)
        self.assertFalse(self.conn.in_transaction)                         # committed
        lean = _event(["nvidia"])
        lean.event_id = "evt-x"
        self.repo.save(lean)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(sorted(p.entity_id for p in self.repo.get("evt-x").participants), ["nvidia"])

    def test_deferred_mode_never_commits(self):
        event = _event(["nvidia"])
        self.repo.save(event, commit=False)
        self.repo.link_article(ArticleEventLink(article_id="a1", event_id=event.event_id,
                                                relation=ArticleEventRelation.CREATES), commit=False)
        self.assertTrue(self.conn.in_transaction)
        self.conn.rollback()
        self.assertIsNone(self.repo.get(event.event_id))


class TestLinkFirstSeen(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        initialize_event_schema(self.conn)
        self.repo = EventRepository(self.conn)
        self.first = datetime(2026, 8, 4, 12, 0, tzinfo=timezone.utc)
        self.later = datetime(2026, 9, 1, 12, 0, tzinfo=timezone.utc)

    def link(self, when):
        return ArticleEventLink(article_id="a1", event_id="evt-1", relation=ArticleEventRelation.CREATES,
                                created_at=when)

    def created(self):
        return [tuple(r) for r in self.conn.execute("SELECT created_at FROM article_event_links").fetchall()]

    def test_deferred_mode_keeps_the_original_created_at(self):
        self.repo.link_article(self.link(self.first), commit=False)
        self.repo.link_article(self.link(self.later), commit=False)
        self.conn.commit()
        self.assertEqual(self.created(), [(self.first.isoformat(),)])

    def test_default_mode_behaviour_is_unchanged(self):
        """Pinned: default mode replaces created_at and commits, as before."""
        self.repo.link_article(self.link(self.first))
        self.repo.link_article(self.link(self.later))
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(self.created(), [(self.later.isoformat(),)])


class TestEndToEndPersistence(Fixture):
    def test_link_first_seen_survives_a_rerun(self):
        self.run_cli()
        first = dict(self.sql("SELECT event_id, created_at FROM article_event_links"))
        self.run_cli()
        self.assertEqual(dict(self.sql("SELECT event_id, created_at FROM article_event_links")), first)

    def test_retention_still_removes_obsolete_links(self):
        self.run_cli()
        report_a3 = self.sql("SELECT event_id FROM article_event_links WHERE article_id = 'a3'")[0][0]
        self.sql("DELETE FROM article_entities WHERE article_id = 'a3'")
        self.sql("DELETE FROM articles WHERE article_id = 'a3'")
        code, _ = self.run_cli()
        self.assertEqual(code, 0)
        for table in REPORT_TABLES:
            self.assertEqual(self.sql(f"SELECT COUNT(*) FROM {table} WHERE event_id = ?", (report_a3,))[0][0], 0)
        self.assertEqual(self.runs()[-1][1], "confirmed")

    def test_participant_removal_then_stage1_preservation_holds(self):
        self.sql("DELETE FROM article_entities WHERE article_id = 'a1'")
        self.sql("DELETE FROM articles WHERE article_id = 'a1'")
        self.add_article("a1", ARTICLES[0][1], "nvidia", extra_entity="company-y")
        self.run_cli()
        rid = self.sql("SELECT event_id FROM article_event_links WHERE article_id = 'a1'")[0][0]
        self.assertEqual(sorted(r[0] for r in self.sql(
            "SELECT entity_id FROM event_participants WHERE event_id = ?", (rid,))), ["company-y", "nvidia"])
        self.sql("DELETE FROM article_entities WHERE article_id = 'a1' AND entity_id = 'company-y'")
        self.run_cli()                                                       # participant removed
        self.assertEqual([r[0] for r in self.sql(
            "SELECT entity_id FROM event_participants WHERE event_id = ?", (rid,))], ["nvidia"])
        created = self.sql("SELECT created_at FROM events WHERE event_id = ?", (rid,))[0][0]
        code, out = self.run_cli()                                           # unchanged now
        self.assertEqual(self.sql("SELECT created_at FROM events WHERE event_id = ?", (rid,))[0][0], created)
        self.assertIn("3 pastrate", out)

    def test_input_digest_and_code_commit_recorded(self):
        with mock.patch.dict(os.environ, {"GITHUB_SHA": "abc123"}):
            self.run_cli()
        digest, commit = self.sql("SELECT input_digest, code_commit FROM pipeline_runs")[0]
        self.assertTrue(digest.startswith("populate-input-v1:sha256:"))
        self.assertEqual(commit, "abc123")


# ======================================================================
# Durability: opt-in only, revocable, never silent
# ======================================================================

class TestDurability(Fixture):
    def test_nothing_is_marked_durable_without_the_assertion(self):
        self.run_cli()
        self.run_cli()
        self.assertFalse([r for r in self.runs() if r[1] == "durable"])

    def test_assertion_marks_the_previous_run_durable(self):
        self.run_cli()
        code, out = self.run_cli("--assert-published-download")
        self.assertEqual(code, 0)
        first, second = self.runs()
        self.assertEqual(first[1], "durable")
        self.assertEqual(first[4], second[0])                            # verified by the next run
        self.assertGreater(first[3], first[2])                           # durable after confirmation
        self.assertIn("REVOCABILA", out)

    def test_revocation_and_orphaning_are_recorded_when_the_row_survives(self):
        self.run_cli()
        conn = self.ledger_conn()
        prior = run_ledger.verify_prior_durability(conn, populate_events.STAGE_NAME, "run-verifier-1")
        self.assertEqual(prior["result"], "durable")
        conn.execute("UPDATE events SET title = 'changed outside the protocol' "
                     "WHERE rowid = (SELECT MIN(rowid) FROM events)")
        conn.commit()
        revoked = run_ledger.verify_prior_durability(conn, populate_events.STAGE_NAME, "run-verifier-2")
        self.assertEqual(revoked["result"], "durability_revoked")
        conn.close()
        self.assertEqual(self.runs()[-1][1], "durability_revoked")

    def test_confirmed_but_changed_output_is_orphaned_not_durable(self):
        self.run_cli()
        self.sql("UPDATE events SET title = 'changed' WHERE rowid = (SELECT MIN(rowid) FROM events)")
        conn = self.ledger_conn()
        self.assertEqual(run_ledger.verify_prior_durability(conn, populate_events.STAGE_NAME, "v")["result"],
                         "orphaned")
        conn.close()


# ======================================================================
# Scope boundaries: no Scope B / C / Stage 3 / Stage 4 leakage
# ======================================================================

class TestScopeBoundaries(unittest.TestCase):
    def read(self, rel):
        with open(os.path.join(REPO, rel), encoding="utf-8") as handle:
            return handle.read()

    def test_fuse_events_uses_only_the_scope_c_gate(self):
        # Originally a Scope A boundary (fuse_events untouched). Scope C was
        # authorized on 2026-11-11, so fuse_events now imports the gate; it
        # must still never mark durability or bypass the gate with a flag.
        text = self.read("scripts/fuse_events.py")
        self.assertIn("fusion_input_gate.prepare_ledger", text)
        for marker in ("verify_prior_durability", "assert-published-download", "skip-gate", "no-gate"):
            self.assertNotIn(marker, text)

    def test_no_scope_c_columns_or_stage3_tables(self):
        conn = sqlite3.connect(":memory:")
        initialize_pipeline_runs_schema(conn)
        columns = {r[1] for r in conn.execute("PRAGMA table_info(pipeline_runs)")}
        self.assertFalse(columns & {"consumed_run_id", "consumed_state"})
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(tables, {"pipeline_runs", "pipeline_run_staging"})

    def test_no_workflow_uses_the_new_mechanisms(self):
        # Originally a Scope A boundary (no workflow change at all). Scope B was
        # authorized on 2026-11-11, so workflows now mention the publication
        # ledger -- but only through the shared scripts/db_publication.py, still
        # never pass the Stage 2 opt-in assertion, and never hardcode a digest.
        folder = os.path.join(REPO, ".github", "workflows")
        for name in os.listdir(folder):
            text = self.read(os.path.join(".github", "workflows", name))
            self.assertNotIn("assert-published-download", text, name)
            if "db-publication-ledger" in text:
                self.assertIn("scripts/db_publication.py", text, name)
            self.assertIsNone(re.search(r"marketlens-[0-9a-f]{64}\.db", text), name)


if __name__ == "__main__":
    unittest.main()
