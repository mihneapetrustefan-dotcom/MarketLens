"""
tests/safety/test_m06_proposal_dedup.py
-----------------------------------------
M06 (C, owner decision O-M05-4a): experiment proposals (stage 14,
`scripts/run_experiment.py --propose --apply`) are de-duplicated by
`comparison_fingerprint` at proposal time.

  * within one batch, error types that resolve to one comparison give ONE
    draft that lists every trigger;
  * a later batch with the same comparison creates no draft: it is counted as
    deduplicated and logged, append-only, against the existing experiment;
  * a different dataset snapshot (a longer record) is a new comparison;
  * the protected experiment is excluded from the lookup (never loaded);
  * existing experiments, including old redundant drafts, are never updated
    or deleted.

The stage itself is never run here except through its script on a synthetic
disposable database. No real data, no network.
"""
import ast
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.run_experiment as run_experiment  # noqa: E402
from src.data_access.attribution_schema import initialize_attribution_schema  # noqa: E402
from src.data_access.experiment_schema import initialize_experiment_schema  # noqa: E402
from src.data_access.memory_schema import initialize_memory_schema  # noqa: E402
from src.experiments import api, templates  # noqa: E402
from tests.safety.test_m05_protected_content import _fill  # noqa: E402

BASE = datetime(2026, 3, 1, tzinfo=timezone.utc)
SAME_COMPARISON = ("magnitude_error", "prediction_error", "signal_error")   # all directional_accuracy


def seed(path, error_types=SAME_COMPARISON, per_type=35, experiences=40):
    conn = sqlite3.connect(path)
    for init in (initialize_memory_schema, initialize_experiment_schema, initialize_attribution_schema):
        init(conn)
    for error_type in error_types:
        for i in range(per_type):
            _fill(conn, "error_attributions", {"subject_kind": "signal", "subject_id": f"s-{error_type}-{i}",
                                               "horizon": "5d", "method_version": "v1", "error_type": error_type,
                                               "role": "primary", "observability": "observed"})
    add_experiences(conn, 0, experiences)
    conn.commit()
    conn.close()


def add_experiences(conn, start, count):
    for i in range(start, start + count):
        _fill(conn, "trading_experiences", {"experience_id": f"x-{i:04d}", "memory_version": "v1",
                                            "subject_kind": "signal", "subject_id": f"sig-{i}", "horizon": "5d",
                                            "available_at": (BASE + timedelta(days=i)).isoformat()})


def run_cli(db, *flags):
    argv, sys.argv = sys.argv, ["run_experiment.py", "--db", db, *flags]
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            code = run_experiment.main()
    finally:
        sys.argv = argv
    return code, out.getvalue()


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m06_dedup_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.db = os.path.join(self.folder, "lab.db")
        seed(self.db)

    def conn(self):
        conn = sqlite3.connect(self.db)
        self.addCleanup(conn.close)
        return conn

    def rows(self, sql, *params):
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()


class TestWithinOneBatch(Case):
    def test_three_error_types_of_one_comparison_give_one_draft_listing_every_type(self):
        batch = templates.propose_batch(self.conn())
        self.assertEqual(len(batch.proposals), 1)
        self.assertEqual(batch.merged_in_batch, 2)
        draft = batch.proposals[0]
        for error_type in SAME_COMPARISON:
            self.assertIn(error_type, draft.name)
            self.assertIn(error_type, draft.hypothesis.source_reference)
        self.assertEqual(len(batch.triggers[draft.experiment_id]), 3)
        self.assertTrue(any(templates.PROPOSAL_DEDUP_VERSION in note for note in draft.notes))

    def test_without_dedup_the_same_record_gave_three(self):
        candidates = templates._propose_candidates(self.conn())
        self.assertEqual(len(candidates), 3)
        self.assertEqual(len({c.comparison_fingerprint for c in candidates}), 1)

    def test_propose_all_returns_the_deduplicated_drafts(self):
        self.assertEqual(len(templates.propose_all(self.conn())), 1)


class TestAcrossBatches(Case):
    def test_a_second_batch_with_the_same_fingerprint_creates_no_draft(self):
        code, out = run_cli(self.db, "--propose", "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("new drafts: 1   merged in this batch: 2   deduplicated: 0", out)
        first = self.rows("SELECT * FROM experiments")
        self.assertEqual(len(first), 1)
        code, out = run_cli(self.db, "--propose", "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("new drafts: 0   merged in this batch: 0   deduplicated: 1", out)
        self.assertEqual(self.rows("SELECT * FROM experiments"), first)          # untouched
        log = self.rows("SELECT outcome, experiment_id, triggers_json, dedup_version FROM experiment_proposal_log "
                        "ORDER BY logged_at, log_id")
        self.assertEqual([r[0] for r in log], ["created", "deduplicated"])
        self.assertEqual(log[0][1], log[1][1])                                     # logged against the existing one
        self.assertEqual(len(json.loads(log[1][2])), 3)
        self.assertEqual({r[3] for r in log}, {"proposal-dedup-v1"})

    def test_a_dry_run_writes_no_log(self):
        code, out = run_cli(self.db, "--propose")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM experiment_proposal_log")[0][0], 0)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM experiments")[0][0], 0)

    def test_a_different_dataset_snapshot_produces_a_new_draft(self):
        run_cli(self.db, "--propose", "--apply")
        conn = sqlite3.connect(self.db)
        add_experiences(conn, 40, 5)                       # the record grows: a later data cutoff
        conn.commit()
        conn.close()
        code, out = run_cli(self.db, "--propose", "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("new drafts: 1", out)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM experiments")[0][0], 2)

    def test_old_redundant_drafts_are_never_modified_or_deleted(self):
        conn = sqlite3.connect(self.db)
        for candidate in templates._propose_candidates(conn):    # the pre-M06 behaviour: three drafts
            api.create(conn, candidate)
        conn.commit()
        conn.close()
        before = self.rows("SELECT * FROM experiments ORDER BY experiment_id")
        self.assertEqual(len(before), 3)
        code, out = run_cli(self.db, "--propose", "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("deduplicated: 1", out)
        self.assertEqual(self.rows("SELECT * FROM experiments ORDER BY experiment_id"), before)


class TestAnExistingIdIsNeverRewritten(Case):
    def test_a_draft_hidden_from_the_lookup_is_not_replaced(self):
        """Review F10: the engine stores with INSERT OR REPLACE; a draft whose id already exists is skipped."""
        code, out = run_cli(self.db, "--propose", "--apply")
        self.assertEqual(code, 0, out)
        conn = sqlite3.connect(self.db)
        # make the stored draft invisible to the lookup (rule v2 now excludes it), as a draft
        # naming a protected horizon would be; the next batch must still not rewrite it
        conn.execute("UPDATE experiments SET protocol_json = ?", ('{"horizon_days": 20}',))
        conn.commit()
        conn.close()
        before = self.rows("SELECT * FROM experiments")
        code, out = run_cli(self.db, "--propose", "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("new drafts: 0", out)
        self.assertIn("deduplicated: 1", out)
        self.assertEqual(self.rows("SELECT * FROM experiments"), before)
        self.assertEqual(self.rows("SELECT outcome FROM experiment_proposal_log ORDER BY logged_at, log_id"),
                         [("created",), ("deduplicated",)])


class TestProtectedExperimentIsIgnored(Case):
    def test_a_protected_twin_neither_blocks_the_draft_nor_is_loaded(self):
        conn = sqlite3.connect(self.db)
        twin = templates.propose_batch(conn).proposals[0]
        twin.experiment_id = "exp-d20-reversal-anchor-v2-protected"
        twin.name = "protected twin"
        api.create(conn, twin)
        conn.commit()
        loaded = []
        real_load = api.load
        with mock.patch.object(api, "load", side_effect=lambda c, i: (loaded.append(i), real_load(c, i))[1]):
            batch = templates.propose_batch(conn)
        conn.close()
        self.assertEqual(len(batch.proposals), 1)                 # the protected one is not a match
        self.assertEqual(batch.deduplicated, [])
        self.assertNotIn("exp-d20-reversal-anchor-v2-protected", loaded)


class TestStaticNoWrites(unittest.TestCase):
    def test_the_dedup_code_never_updates_or_deletes(self):
        with open(os.path.join(ROOT, "src", "experiments", "templates.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        names = {"ProposalBatch", "existing_comparisons", "_merge", "propose_batch", "record_proposal_batch",
                 "propose_all", "_propose_candidates"}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
                source = ast.unparse(node)
                self.assertIsNone(re.search(r"\b(UPDATE|DELETE|DROP|REPLACE)\b", source), node.name)
                inserts = re.findall(r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+(\w+)", source)
                self.assertTrue(set(inserts) <= {"experiment_proposal_log"}, (node.name, inserts))


if __name__ == "__main__":
    unittest.main()
