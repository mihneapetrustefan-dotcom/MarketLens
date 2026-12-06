"""
tests/safety/test_m08_owner_view.py
------------------------------------
M08 (A9.5): the local owner view (`scripts/build_owner_dashboard.py`) and its
database reader (`src/safety/denylist_reader.py`).

  * the output guard refuses the repository working tree, any other git working
    tree and protected paths -- before any input is read -- and accepts an
    ordinary folder;
  * the reader refuses protected paths, is read-only, and its authorizer denies
    protected tables and columns, writes, ATTACH and pragmas;
  * rows linked to the protected study (planted synthetic rows) never reach the
    page; ordinary rows do; every model carries its verdict label;
  * the publication ledger is validated and shown as asset names, hash prefixes
    and parents; a tampered ledger is shown as INVALID;
  * NEVER-class content makes the build refuse to write (exit 3);
  * saved run summaries give status and staleness;
  * the research-progress file parses into the five stages M09-M13.

Synthetic files in temporary folders only; no real data is read.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.pipeline import db_publication as pub  # noqa: E402
from src.safety.denylist_reader import DenylistReader  # noqa: E402
from src.safety.protected_paths import ProtectedPathError  # noqa: E402
from tests.safety.test_m08_dashboard_exposure import HID, VIS, a_database_with_protected_links  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "build_owner_dashboard.py")
NOW = "2026-12-06T04:00:00+00:00"
DIGEST_A, DIGEST_B = "a1" * 32, "b2" * 32


def _module():
    spec = importlib.util.spec_from_file_location("m08_build_owner_dashboard", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def a_ledger_text():
    ledger = pub.Ledger()
    first = pub.Identity(workflow="bootstrap_db_publication.yml", workflow_run="1001")
    second = pub.Identity(workflow="pipeline.yml", workflow_run="1002")
    pub.new_entry(ledger, "publication", first, recorded_at="2026-12-01T02:10:00.000000+00:00",
                  parent_sha256=None, new_sha256=DIGEST_A, asset=f"marketlens-{DIGEST_A}.db",
                  release_tag=pub.RELEASE_TAG, size_bytes=1000, bootstrap=True)
    pub.new_entry(ledger, "publication", second, recorded_at="2026-12-06T03:30:00.000000+00:00",
                  parent_sha256=DIGEST_A, new_sha256=DIGEST_B, asset=f"marketlens-{DIGEST_B}.db",
                  release_tag=pub.RELEASE_TAG, size_bytes=1100, bootstrap=False)
    return ledger.text()


def a_summary(workflow, end, status="success", stages=(("Download database", "success"),)):
    lines = ["## Run health summary (run-health-summary-v1)", "", "| Run | |", "|---|---|",
             f"| Workflow | `{workflow}` |", "| Run type | scheduled run |",
             f"| UTC end (this summary) | {end} |", f"| Job status so far | {status} |", "",
             "| Stage | Outcome |", "|---|---|"] + [f"| {a} | {b} |" for a, b in stages] + [""]
    return "\n".join(lines)


class _Folder(unittest.TestCase):
    def setUp(self):
        self.mod = _module()
        self.tmp = tempfile.mkdtemp(prefix="m08_owner_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out = os.path.join(self.tmp, "_owner_view")

    def write(self, rel, text, mode="w"):
        path = os.path.join(self.tmp, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode, **({"encoding": "utf-8", "newline": "\n"} if mode == "w" else {})) as handle:
            handle.write(text)
        return path

    def a_db_file(self):
        path = os.path.join(self.tmp, "copy", "marketlens.db")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        source, target = a_database_with_protected_links(), sqlite3.connect(path)
        source.backup(target)
        target.execute("CREATE TABLE d20_labels (observation_id TEXT, value REAL)")
        target.execute("CREATE TABLE notes (note_id TEXT, protected_flag INTEGER)")
        target.commit()
        target.close()
        source.close()
        return path

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.mod.main(["--now", NOW, *argv])
        return code, out.getvalue() + err.getvalue()

    def page(self):
        with open(os.path.join(self.out, self.mod.OUTPUT_NAME), encoding="utf-8") as handle:
            return handle.read()


class TestTheOutputGuard(_Folder):
    def test_the_repository_and_its_subfolders_are_refused(self):
        for target in (ROOT, os.path.join(ROOT, "docs"), os.path.join(ROOT, "docs", "owner_view_new")):
            with self.assertRaises(self.mod.OutputRefused, msg=target):
                self.mod.check_output_dir(target)

    def test_any_git_working_tree_is_refused(self):
        os.makedirs(os.path.join(self.tmp, "other_repo", ".git"))
        with self.assertRaises(self.mod.OutputRefused):
            self.mod.check_output_dir(os.path.join(self.tmp, "other_repo", "sub", "view"))

    def test_a_protected_path_is_refused(self):
        with self.assertRaises(self.mod.OutputRefused):
            self.mod.check_output_dir(os.path.join(self.tmp, "docs", "recovery"))

    def test_an_ordinary_folder_is_accepted(self):
        self.assertEqual(self.mod.check_output_dir(self.out), os.path.realpath(self.out))

    def test_refusal_comes_before_any_input_is_read(self):
        code, text = self.run_main("--out", os.path.join(ROOT, "docs"),
                                   "--db", os.path.join(self.tmp, "missing.db"))
        self.assertEqual(code, self.mod.EXIT_REFUSED)
        self.assertIn("inside this repository", text)
        self.assertNotIn("missing.db", text)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "docs", self.mod.OUTPUT_NAME)))

    def test_the_default_is_outside_the_repository(self):
        self.assertEqual(os.path.basename(self.mod.DEFAULT_OUT), "_owner_view")
        self.assertFalse(os.path.normcase(os.path.realpath(self.mod.DEFAULT_OUT)).startswith(
            os.path.normcase(os.path.realpath(ROOT)) + os.sep))


class TestTheDenylistReader(_Folder):
    def setUp(self):
        super().setUp()
        self.reader = DenylistReader(self.a_db_file())
        self.addCleanup(self.reader.close)

    def test_protected_paths_are_refused_before_opening(self):
        for path in (os.path.join(self.tmp, "data", "marketlens.db"),
                     os.path.join(self.tmp, "research", "protected_tests", "x.db")):
            with self.assertRaises(ProtectedPathError):
                DenylistReader(path)

    def test_a_protected_table_or_column_cannot_be_read(self):
        for sql in ("SELECT * FROM d20_labels", "SELECT COUNT(*) FROM d20_labels",
                    "SELECT protected_flag FROM notes", "SELECT * FROM notes"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.reader.rows(sql)
        self.assertGreaterEqual(self.reader.denied, 4)
        self.assertEqual(self.reader.rows("SELECT note_id FROM notes"), [])

    def test_identifier_form_protected_columns_are_denied(self):
        # M08 Part B (harness acceptance test): v1 let these through.
        path = os.path.join(self.tmp, "copy2", "marketlens.db")
        os.makedirs(os.path.dirname(path))
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE plain (id TEXT, abnormal_return_60d REAL, ret_20d REAL, "
                    "market_return_60d REAL, MarketReturn60d REAL, period_120d REAL)")
        con.commit()
        con.close()
        reader = DenylistReader(path)
        self.addCleanup(reader.close)
        for column in ("abnormal_return_60d", "ret_20d", "market_return_60d", "MarketReturn60d"):
            with self.assertRaises(sqlite3.DatabaseError, msg=column):
                reader.rows(f"SELECT {column} FROM plain")
        self.assertEqual(reader.rows("SELECT id, period_120d FROM plain"), [])   # 120d is not a window token

    def test_reader_v2_denies_everything_v1_denied(self):
        from src.safety import denylist_reader as drm
        from src.safety import protected_content as pc
        from src.safety import public_exposure as pe

        def v1(name):
            return pc.protected_table(name or "") or bool(pe.never_hits(name or ""))
        samples = ("d20_labels", "x_d60", "protected_flag", "market.return_60d", "notes", "id",
                   "abnormal_return_60d", "exp-d20-1", "period_120d")
        for name in samples:
            if v1(name):
                self.assertTrue(drm.protected_name(name), name)
        self.assertEqual(drm.READER_VERSION, "denylist-reader-v2")

    def test_writes_attach_and_pragmas_are_denied(self):
        for sql in ("INSERT INTO notes (note_id) VALUES ('x')", "DELETE FROM signals",
                    "CREATE TABLE t (a)", "DROP TABLE notes", "ATTACH DATABASE ':memory:' AS other",
                    "PRAGMA journal_mode", "PRAGMA query_only = OFF", "PRAGMA table_info(d20_labels)"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.reader.rows(sql)

    def test_rule_v2_is_available_for_every_query(self):
        self.assertEqual(self.reader.keep("d20_labels"), "1=0")
        visible = self.reader.rows(f"SELECT signal_id FROM signals WHERE {self.reader.keep('signals')}")
        self.assertEqual(visible, [(f"sig-{VIS}",)])


class TestTheBuild(_Folder):
    def setUp(self):
        super().setUp()
        self.db = self.a_db_file()
        self.ledger = self.write("inputs/db-publications.jsonl", a_ledger_text())
        self.write("summaries/pipeline_20261206.md",
                   a_summary("octo/example/.github/workflows/pipeline.yml@refs/heads/main", "2026-12-06 03:40:00 UTC",
                             stages=(("Download database", "success"), ("Train models", "failure"))))
        self.write("summaries/daily_20261204.md", a_summary("daily.yml", "2026-12-04 21:20:00 UTC"))
        self.write("summaries/data-health/data_health_20261206T030000Z.json",
                   json.dumps({"sections": {"review_cases": {"open": 3}}, "errors": []}))

    def build(self, *extra):
        return self.run_main("--out", self.out, "--db", self.db, "--ledger", self.ledger,
                             "--summaries", os.path.join(self.tmp, "summaries"), *extra)

    def test_the_page_is_written_without_protected_links(self):
        code, text = self.build()
        self.assertEqual(code, 0, text)
        page = self.page()
        self.assertNotIn(HID, page)
        self.assertIn(f"sig-{VIS}", page)
        self.assertIn(f"pr-{VIS}", page)
        self.assertIn("denied operations: 0", page)

    def test_every_model_carries_its_verdict(self):
        self.build()
        page = self.page()
        self.assertIn("EXPERIMENTAL", page)
        self.assertIn("r_squared=-0.1", page)                              # the stored baseline comparison

    def test_the_ledger_chain_shows_names_prefixes_and_parents(self):
        self.build()
        page = self.page()
        self.assertIn("valid chain: 2 entries", page)
        self.assertIn(f"marketlens-{DIGEST_B}.db", page)
        self.assertIn(DIGEST_A[:12], page)
        self.assertIn("bootstrap", page)

    def test_a_tampered_ledger_is_shown_invalid(self):
        text = a_ledger_text().replace('"size_bytes":1100', '"size_bytes":1101')
        self.assertNotEqual(text, a_ledger_text())
        self.ledger = self.write("inputs/db-publications.jsonl", text)
        code, _ = self.build()
        self.assertEqual(code, 0)
        self.assertIn("INVALID (ledger_corrupt)", self.page())
        self.assertNotIn(DIGEST_B[:12], self.page())

    def test_status_and_staleness_come_from_the_saved_summaries(self):
        self.build()
        page = self.page()
        self.assertIn("STALE: daily.yml", page)                            # 30.7 h > 24 h
        self.assertIn("Train models: failure", page)
        self.assertIn("pipeline.yml", page)
        self.assertIn("Open fusion review cases", page)

    def test_never_class_content_makes_the_build_refuse(self):
        page = "<html><body>" + "exp-d20-reversal-anchor-v2-protected" + "</body></html>"
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.mod.write_view(page, self.out)
        self.assertEqual(code, self.mod.EXIT_NEVER)
        self.assertFalse(os.path.exists(os.path.join(self.out, self.mod.OUTPUT_NAME)))
        self.assertNotIn("anchor-v2", err.getvalue())                      # pattern names only

    def test_never_class_rows_in_inputs_are_withheld(self):
        self.write("summaries/leak.md", a_summary("daily.yml", "2026-12-05 21:20:00 UTC", status="failure",
                                                  stages=(("contact owner.inbox@example.org", "failure"),)))
        code, text = self.build()
        self.assertEqual(code, 0, text)
        self.assertNotIn("example.org", self.page())
        self.assertIn("items withheld by the exposure rule: 1", self.page())

    # ---- M08 Part B (P6, P8, P10, P11): the sections moved from the public page
    def test_the_moved_sections_are_shown_here(self):
        code, text = self.build()
        self.assertEqual(code, 0, text)
        page = self.page()
        self.assertIn("7. Moved from the public page", page)
        for title, _method, _fields in self.mod.OWNER_ONLY_COLLECTORS:
            self.assertIn(title.replace("&", "&amp;"), page)
        self.assertIn(f"xp-{VIS}", page)                                   # memory: recent experiences (P6)
        self.assertNotIn(HID, page)
        self.assertNotIn("withheld: the database reader stopped a read", page)

    def test_a_stopped_read_withholds_only_its_own_section(self):
        # The collectors run on the reader's connection, so the authorizer stands behind
        # them: a collector that tries a protected table is stopped, and only it is withheld.
        def reads_a_protected_table(_self, conn):
            return conn.execute("SELECT * FROM d20_labels").fetchall()
        from unittest import mock
        with mock.patch.object(self.mod.DashboardGenerator, "_collect_portfolio", reads_a_protected_table):
            code, text = self.build()
        self.assertEqual(code, 0, text)
        page = self.page()
        self.assertIn("withheld: the database reader stopped a read (DatabaseError)", page)
        self.assertEqual(page.count("withheld: the database reader stopped a read"), 1)
        self.assertIn(f"xp-{VIS}", page)

    def test_records_render_as_one_table(self):
        # B6: ratings arrive as {company: {fields}}; they are one table, one row per company.
        ratings = {"Alpha Co": {"recommendation": "BUY", "confidence": 0.6},
                   "Beta Co": {"recommendation": "HOLD", "confidence": 0.5}}
        self.assertTrue(self.mod._is_records(ratings))
        html = self.mod._value_table(ratings, "empty")
        self.assertEqual(html.count("<table>"), 1)
        self.assertIn("<th>Key</th><th>confidence</th><th>recommendation</th>", html)
        nested = {"cached_prices": {"AAA": {"current_price": 1.0}}, "price_history_points": {"Alpha Co": 3}}
        self.assertFalse(self.mod._is_records(nested))                    # a section of sub-tables stays as is

    def test_a_write_from_a_collector_is_stopped(self):
        def writes(_self, conn):
            conn.execute("DELETE FROM signals")
            return {}
        from unittest import mock
        with mock.patch.object(self.mod.DashboardGenerator, "_collect_paper", writes):
            code, text = self.build()
        self.assertEqual(code, 0, text)
        self.assertIn("withheld: the database reader stopped a read", self.page())
        check = sqlite3.connect(self.db)
        try:
            self.assertGreater(check.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0)
        finally:
            check.close()

    def test_the_pre_check_refuses_before_sqlite_sees_the_query(self):
        # B9 review F2: the collectors get DenylistReader.rows's pre-check, so a query naming a
        # protected table never reaches SQLite, whatever the SQLite version's authorizer does
        # with a column-free read such as COUNT(*). (SQLite 3.49.1 here refuses it on its own too.)
        seen = []

        class Recording:
            def execute(self, sql, params=()):
                seen.append(sql)
                return None

        class Reader:
            conn = Recording()
            denied = 0

        reader = Reader()
        conn = self.mod._PreCheckedConnection(reader)
        for sql in ("SELECT COUNT(*) FROM d20_labels", 'SELECT COUNT(*) FROM "d20_labels"',
                    "SELECT 1 FROM signals s JOIN d20_labels l ON 1=1"):
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute(sql)
        self.assertEqual(seen, [])
        self.assertEqual(reader.denied, 3)
        conn.execute("SELECT COUNT(*) FROM signals")
        self.assertEqual(seen, ["SELECT COUNT(*) FROM signals"])

    def test_a_column_free_read_of_a_protected_table_is_refused(self):
        # B9 review F2, end to end on the synthetic database (the table exists).
        setup = sqlite3.connect(self.db)
        try:
            setup.execute("CREATE TABLE IF NOT EXISTS d20_labels (id INTEGER)")
            setup.commit()
        finally:
            setup.close()

        given = []

        def counts_a_protected_table(_self, conn):
            given.append(type(conn).__name__)
            return {"n": conn.execute("SELECT COUNT(*) FROM d20_labels").fetchone()[0]}
        from unittest import mock
        with mock.patch.object(self.mod.DashboardGenerator, "_collect_portfolio", counts_a_protected_table):
            code, text = self.build()
        self.assertEqual(code, 0, text)
        self.assertEqual(given, ["_PreCheckedConnection"])                 # the collectors get the pre-check
        self.assertEqual(self.page().count("withheld: the database reader stopped a read (DatabaseError)"), 1)

    def test_a_failing_collector_withholds_only_its_own_section(self):
        # B9 review F8: any failure of one collector, not only a database error
        def fails(_self, conn):
            raise TypeError("planted")
        from unittest import mock
        with mock.patch.object(self.mod.DashboardGenerator, "_collect_paper", fails):
            code, text = self.build()
        self.assertEqual(code, 0, text)
        page = self.page()
        self.assertEqual(page.count("withheld: the collector failed (TypeError)"), 1)
        self.assertNotIn("planted", page)
        self.assertIn(f"xp-{VIS}", page)

    def test_an_empty_section_is_never_a_bare_heading(self):
        def unavailable(_self, conn):
            return {"available": False}
        from unittest import mock
        with mock.patch.object(self.mod.DashboardGenerator, "_collect_signals", unavailable):
            code, text = self.build()
        self.assertEqual(code, 0, text)
        page = self.page()
        start = page.index("Signals: the per-signal table (P6)")
        self.assertIn("not available in this database", page[start:start + 300])

    def test_without_inputs_every_section_says_not_provided(self):
        code, _ = self.run_main("--out", self.out, "--progress", os.path.join(self.tmp, "none.md"))
        self.assertEqual(code, 0)
        self.assertIn(self.mod.NA, self.page())


class TestResearchProgress(unittest.TestCase):
    def test_the_progress_file_has_the_five_stages(self):
        mod = _module()
        progress = mod.research_progress(mod.DEFAULT_PROGRESS)
        self.assertEqual([row[0] for row in progress["rows"]], ["M09", "M10", "M11", "M12", "M13"])
        self.assertEqual(progress["columns"][:3], ["Stage", "Title", "Status"])


if __name__ == "__main__":
    unittest.main()
