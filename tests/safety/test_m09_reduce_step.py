"""
M09 A9.7: `daily.yml` no longer calls `scripts/reduce_database_size.py`. M09 Part B
(O-M09-9, owner decision): `archive_articles.yml` gets the same explicit skip.

The call had no `--archive-dir`, so the M03 guard (QB-025, O-M03-5) pruned no
`raw_articles` row and the step only ran VACUUM. It is now an explicit, logged
skip: no row changes, as before. The script and its guard are unchanged.

Static checks of the workflow files plus one synthetic database.
"""

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _path in (ROOT, os.path.join(ROOT, "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

WORKFLOWS = os.path.join(ROOT, ".github", "workflows")


def _steps(name):
    with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
        doc = yaml.safe_load(handle)
    return [step for job in doc["jobs"].values() for step in job.get("steps", [])]


class TestTheDailyStepIsAnExplicitSkip(unittest.TestCase):
    def test_daily_no_longer_runs_the_script(self):
        steps = _steps("daily.yml")
        self.assertFalse(any("reduce_database_size.py" in (s.get("run") or "") for s in steps))
        (skip,) = [s for s in steps if s.get("name", "").startswith("Keep database size under control")]
        self.assertEqual(skip["name"], "Keep database size under control (explicit skip, M09 A9.7)")
        self.assertTrue(skip["run"].startswith('echo "reduce_database_size skipped by design (M09 A9.7)'))
        self.assertNotIn("python", skip["run"])
        self.assertNotIn("${{", skip["run"])
        for key in ("if", "env", "continue-on-error", "id"):
            self.assertNotIn(key, skip)

    def test_the_archive_step_and_its_order_are_unchanged(self):
        names = [s.get("name", "") for s in _steps("daily.yml")]
        archive = names.index("Archive old articles (preserves history, shrinks live DB)")
        skip = names.index("Keep database size under control (explicit skip, M09 A9.7)")
        commit = names.index("Commit and push article archives (BEFORE the database is published)")
        self.assertLess(archive, skip)
        self.assertEqual(commit, skip + 1)

    def test_the_archive_workflow_step_is_the_same_explicit_skip(self):
        steps = _steps("archive_articles.yml")
        self.assertFalse(any("reduce_database_size.py" in (s.get("run") or "") for s in steps))
        (skip,) = [s for s in steps if s.get("name", "").startswith("Keep database size under control")]
        self.assertEqual(skip["name"], "Keep database size under control (explicit skip, M09 O-M09-9)")
        self.assertTrue(skip["run"].startswith('echo "reduce_database_size skipped by design (M09 O-M09-9)'))
        self.assertNotIn("python", skip["run"])
        self.assertNotIn("${{", skip["run"])
        for key in ("if", "env", "continue-on-error", "id"):
            self.assertNotIn(key, skip)
        names = [s.get("name", "") for s in steps]
        archive = names.index("Archive old articles (preserves history, shrinks live DB)")
        position = names.index("Keep database size under control (explicit skip, M09 O-M09-9)")
        commit = names.index("Commit and push article archives (BEFORE the database is published)")
        self.assertLess(archive, position)
        self.assertEqual(commit, position + 1)

    def test_the_dispatch_only_reduce_workflow_still_calls_it_without_an_archive_dir(self):
        for name in ("reduce_db_size.yml",):
            runs = [s.get("run") or "" for s in _steps(name) if "reduce_database_size.py" in (s.get("run") or "")]
            self.assertTrue(runs, name)
            for run in runs:
                self.assertNotIn("--archive-dir", run, name)                     # O-M03-5 unchanged


class TestTheGuardIsIntact(unittest.TestCase):
    def test_without_an_archive_dir_nothing_is_pruned(self):
        from scripts.reduce_database_size import prune_raw_articles
        folder = tempfile.mkdtemp(prefix="m09_reduce_")
        self.addCleanup(shutil.rmtree, folder, True)
        conn = sqlite3.connect(os.path.join(folder, "copy.db"))
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE raw_articles (raw_id TEXT, fetched_at TEXT, payload TEXT)")
        conn.execute("INSERT INTO raw_articles VALUES ('r1', '2020-01-01T00:00:00+00:00', '{}')")
        conn.commit()
        self.assertEqual(prune_raw_articles(conn, 14, None), 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM raw_articles").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
