"""
tests/scripts/test_archive_durability.py
-------------------------------------------
The article archiver is a verified, idempotent, atomic hand-off, and the
workflows push the archive BEFORE the database without those rows can
become current.

Defects fixed (2026-11-12 transformation audit):
  * the month file was appended to in place, unverified, and the rows were
    then deleted -- a kill mid-write could truncate the archive, after which
    later appends were invisible to every reader;
  * any failure between the append and the delete re-archived the same rows
    on the next run;
  * all rows were deleted by ONE statement with a bind variable per id;
  * daily.yml / archive_articles.yml published the shrunken database first
    and pushed the archives afterwards, resolving conflicts with "-X ours".

Disposable temporary directories only.
"""

import contextlib
import gzip
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import yaml  # noqa: E402

from scripts import archive_old_articles as archiver  # noqa: E402
from src.data_access.article_archive import ArticleArchive  # noqa: E402
from src.news_database import NewsDatabase  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
JAN, FEB, MAR = "2025-01-15T10:00:00+00:00", "2025-02-10T10:00:00+00:00", "2025-03-05T10:00:00+00:00"


class ArchiveFixture(unittest.TestCase):
    connection_factory = sqlite3.Connection

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "marketlens.db")
        self.archives = os.path.join(self.dir, "archives")
        NewsDatabase(self.db).close()
        self.conn = sqlite3.connect(self.db, factory=self.connection_factory)

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def add(self, article_id, published_at, title="Title"):
        self.conn.execute(
            "INSERT INTO articles (article_id, url, title, summary, source, published_at, collected_at, stored_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (article_id, "http://x/" + article_id, title, "Summary.", "Reuters", published_at, published_at,
             published_at))
        self.conn.commit()

    def run_archiver(self, conn=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            count = archiver.archive_old_articles(conn or self.conn, 60, self.archives)
        return count, out.getvalue()

    def live(self):
        return {r[0] for r in sqlite3.connect(self.db).execute("SELECT article_id FROM articles")}

    def path(self, month):
        return os.path.join(self.archives, f"articles_{month}.jsonl.gz")

    def lines(self, month):
        with gzip.open(self.path(month), "rt", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def raw(self, month):
        with open(self.path(month), "rb") as handle:
            return handle.read()


class TestVerifiedHandOff(ArchiveFixture):
    def test_old_rows_are_archived_verified_and_only_then_deleted(self):
        self.add("a1", JAN)
        self.add("a2", FEB)
        self.add("recent", datetime.now(timezone.utc).isoformat())
        count, _ = self.run_archiver()
        self.assertEqual(count, 2)
        self.assertEqual(self.live(), {"recent"})
        self.assertEqual([r["article_id"] for r in self.lines("2025-01")], ["a1"])
        self.assertEqual([r["article_id"] for r in self.lines("2025-02")], ["a2"])
        archive = ArticleArchive(self.archives)                       # the production reader sees them
        self.assertTrue(archive.contains("a1") and archive.contains("a2"))
        self.assertEqual([n for n in os.listdir(self.archives) if n.endswith(".tmp")], [])

    def test_rerun_over_rows_already_archived_does_not_duplicate_them(self):
        self.add("a1", JAN)
        self.run_archiver()
        self.add("a1", JAN)                                           # as if the delete had never happened
        count, out = self.run_archiver()
        self.assertEqual(count, 0)                                    # nothing new was written
        self.assertIn("deja in arhiva", out)
        self.assertEqual(len(self.lines("2025-01")), 1)               # still one copy
        self.assertEqual(self.live(), set())                          # and the row is now gone

    def test_changed_content_for_an_archived_id_keeps_both_versions(self):
        self.add("a1", JAN, title="first wording")
        self.run_archiver()
        self.add("a1", JAN, title="corrected wording")
        self.run_archiver()
        self.assertEqual([r["title"] for r in self.lines("2025-01")], ["first wording", "corrected wording"])
        self.assertEqual(self.live(), set())

    def test_existing_archive_bytes_are_preserved_verbatim(self):
        self.add("a1", JAN)
        self.run_archiver()
        before = self.raw("2025-01")
        self.add("a4", JAN)
        self.run_archiver()
        after = self.raw("2025-01")
        self.assertTrue(after.startswith(before) and len(after) > len(before))
        self.assertEqual([r["article_id"] for r in self.lines("2025-01")], ["a1", "a4"])

    def test_stale_temporary_from_a_killed_run_is_removed(self):
        os.makedirs(self.archives)
        stale = self.path("2025-01") + ".tmp"
        with open(stale, "wb") as handle:
            handle.write(b"half a write")
        self.add("a1", JAN)
        self.run_archiver()
        self.assertFalse(os.path.exists(stale))
        self.assertEqual(len(self.lines("2025-01")), 1)


class TestFailuresNeverLoseRows(ArchiveFixture):
    def test_crash_while_replacing_leaves_the_archive_and_the_rows_intact(self):
        self.add("a1", JAN)
        self.run_archiver()
        before = self.raw("2025-01")
        self.add("a4", JAN)
        with mock.patch.object(archiver.os, "replace", side_effect=OSError("killed (injected)")):
            with self.assertRaises(OSError):
                self.run_archiver()
        self.assertEqual(self.raw("2025-01"), before)                 # the real file was never touched
        self.assertEqual(self.live(), {"a4"})                         # nothing deleted
        self.assertEqual([n for n in os.listdir(self.archives) if n.endswith(".tmp")], [])

    def test_failed_read_back_keeps_the_rows_live(self):
        self.add("a1", JAN)
        real = archiver._read_archive

        def unverifiable(path, id_column):
            return (0, {}) if path.endswith(".tmp") else real(path, id_column)
        with mock.patch.object(archiver, "_read_archive", side_effect=unverifiable):
            count, out = self.run_archiver()
        self.assertEqual(count, 0)
        self.assertIn("::warning", out)
        self.assertEqual(self.live(), {"a1"})
        self.assertFalse(os.path.exists(self.path("2025-01")))

    def test_damaged_month_file_is_never_appended_to_and_other_months_proceed(self):
        self.add("a1", JAN)
        self.run_archiver()
        whole = self.raw("2025-01")
        with open(self.path("2025-01"), "wb") as handle:
            handle.write(whole[: len(whole) // 2])                    # truncated mid-member
        damaged = self.raw("2025-01")
        self.add("a4", JAN)
        self.add("a5", FEB)
        count, out = self.run_archiver()
        self.assertEqual(count, 1)                                    # February only
        self.assertIn("Arhiva deteriorata", out)
        self.assertEqual(self.raw("2025-01"), damaged)                # not appended to, not rewritten
        self.assertEqual(self.live(), {"a4"})                         # its rows stay live
        self.assertEqual([r["article_id"] for r in self.lines("2025-02")], ["a5"])

    def test_unserializable_row_fails_before_anything_is_deleted(self):
        self.add("a1", JAN)
        self.conn.execute("UPDATE articles SET summary = ? WHERE article_id = 'a1'", (b"\xff\xfe raw bytes",))
        self.conn.commit()
        with self.assertRaises(TypeError):
            self.run_archiver()
        self.assertEqual(self.live(), {"a1"})
        self.assertFalse(os.path.exists(self.path("2025-01")))


class TestDeletion(ArchiveFixture):
    def test_rows_are_deleted_in_bounded_chunks(self):
        for index in range(1201):
            self.conn.execute(
                "INSERT INTO articles (article_id, url, title, summary, source, published_at, collected_at, "
                "stored_at) VALUES (?,?,?,?,?,?,?,?)",
                (f"m{index:05d}", f"http://x/{index}", "T", "S", "Reuters", MAR, MAR, MAR))
        self.conn.commit()
        statements = []
        self.conn.set_trace_callback(statements.append)
        count, _ = self.run_archiver()
        self.conn.set_trace_callback(None)
        deletes = [s for s in statements if s.startswith("DELETE FROM articles")]
        self.assertEqual(count, 1201)
        self.assertEqual(len(deletes), 3)                             # 500 + 500 + 201
        self.assertEqual(self.live(), set())
        self.assertEqual(len(self.lines("2025-03")), 1201)


class FailingSecondDelete(sqlite3.Connection):
    seen = 0

    def execute(self, sql, *args):
        if sql.startswith("DELETE FROM articles"):
            FailingSecondDelete.seen += 1
            if FailingSecondDelete.seen == 2:
                raise sqlite3.OperationalError("database is locked (injected)")
        return super().execute(sql, *args)


class TestDeletionFailure(ArchiveFixture):
    connection_factory = FailingSecondDelete

    def test_failed_delete_rolls_back_every_chunk_and_the_next_run_recovers_without_duplicates(self):
        FailingSecondDelete.seen = 0
        for index in range(600):
            self.conn.execute(
                "INSERT INTO articles (article_id, url, title, summary, source, published_at, collected_at, "
                "stored_at) VALUES (?,?,?,?,?,?,?,?)",
                (f"m{index:05d}", f"http://x/{index}", "T", "S", "Reuters", MAR, MAR, MAR))
        self.conn.commit()
        with self.assertRaises(sqlite3.OperationalError):
            self.run_archiver()
        self.assertEqual(len(self.live()), 600)                       # the first chunk was rolled back too
        self.assertEqual(len(self.lines("2025-03")), 600)             # the archive already holds them
        plain = sqlite3.connect(self.db)
        try:
            count, _ = self.run_archiver(plain)
        finally:
            plain.close()
        self.assertEqual(count, 0)                                    # nothing re-archived
        self.assertEqual(len(self.lines("2025-03")), 600)
        self.assertEqual(self.live(), set())


class TestWorkflowsPushArchivesBeforePublishing(unittest.TestCase):
    def steps(self, name):
        with open(os.path.join(REPO, ".github", "workflows", name), encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        return [s for job in doc["jobs"].values() for s in job.get("steps", [])]

    def test_archives_are_pushed_before_the_database_is_published(self):
        for name in ("daily.yml", "archive_articles.yml"):
            steps = self.steps(name)
            names = [s.get("name", "") for s in steps]
            runs = [s.get("run", "") or "" for s in steps]
            archive = next(i for i, r in enumerate(runs) if "archive_old_articles.py" in r)
            push = next(i for i, r in enumerate(runs) if "git add data/archives/" in r)
            publish = next(i for i, r in enumerate(runs) if "db_publication.py publish" in r)
            report = next(i for i, r in enumerate(runs) if "git add docs/" in r)
            with self.subTest(workflow=name):
                self.assertLess(archive, push)
                self.assertLess(push, publish, names)                 # the fix: archives first
                self.assertLess(publish, report)
                self.assertIn("git push", runs[push])
                self.assertNotIn("-X ours", runs[push])               # never settle an archive conflict by side
                self.assertNotIn("|| true", runs[push])
                self.assertNotIn("continue-on-error", steps[push])
                self.assertNotIn("data/archives", runs[report])       # the lossy fallback cannot touch archives
                self.assertEqual(sum("git add data/archives" in r for r in runs), 1)


if __name__ == "__main__":
    unittest.main()
