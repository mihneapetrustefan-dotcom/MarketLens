"""
tests/safety/test_m09_research_store_guards.py
-----------------------------------------------
M09 guard tests for the LOCAL research store (owner decision D2: never published,
never committed, never read by production).

A1.2  * the publication tool refuses any path under `_research_store` and any file that
        carries the research-store marker (by byte scan, never opened);
      * the dashboard and the owner view never read the research store (no optional
        owner-view summary section exists in M09, so there is no exception);
      * `.gitignore` and the path guard prevent adding a research-store file to the
        repository.
A7    * the production pipeline does not ingest M09 data: no production module, stage
        script or workflow imports or names the research store.

Static scans (`ast`, nothing imported or executed) and synthetic stores in temporary
folders only. No real store, secret or database is opened.
"""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.pipeline import db_publication as pub  # noqa: E402
from src.research_store import location  # noqa: E402
from src.research_store.schema import MARKER_KEY, MARKER_VALUE  # noqa: E402
from src.research_store.writer import ResearchStoreError, ResearchStoreWriter  # noqa: E402

#: The only modules outside src/research_store/ that may import it, and why.
ALLOWED_IMPORTERS = {
    "src/pipeline/db_publication.py": "the refusal to publish a research store (location only)",
    "scripts/research_backfill.py": "the owner-run backfill orchestrator (A5), never run by a workflow",
    "scripts/research_data_quality.py": "the local data-quality report (A6), never run by a workflow",
    # M10A (each owner-run only, never run by a workflow; tests/safety/test_m10a_research_guards.py):
    "scripts/research_unseal_holdout.py": "M10A A8: the one-time holdout unseal (owner act, later mission)",
    "scripts/research_stage_gate.py": "M10A A8: the local E11/E12 stage-gate verdict (reads output files only)",
    "scripts/research_engines.py": "M10A A9: the local event-study-v2 / backtest-v2 runner (sample-only in M10A)",
    "scripts/research_owner_view.py": "M10A A11: the local counts-only 'Research (local)' owner-view section",
}
#: Names that identify the research store in source text.
STORE_NAMES = ("_research_store", "research_sample.db", "src.research_store", "src/research_store")
DASHBOARD_FILES = ("src/dashboard.py", "scripts/build_dashboard.py", "scripts/build_owner_dashboard.py")


#: Frozen, protected-touching modules that M09 tooling never reads (§2.2). They are not
#: changed by M09, so they cannot have gained an import of the research store.
NEVER_SCANNED = ("src/modeling/first_baseline.py", "src/modeling/v4_baseline.py", "src/modeling/v4_feature_audit.py")


def _never_scanned(path):
    name = os.path.basename(path).lower()
    return (path in NEVER_SCANNED or "t7" in name or "t8" in name
            or name.startswith("v4_") or "_v4_" in name)


def python_files():
    for top in ("src", "scripts"):
        for folder, _, files in os.walk(os.path.join(ROOT, top)):
            if "__pycache__" in folder:
                continue
            for name in files:
                rel = os.path.relpath(os.path.join(folder, name), ROOT).replace(os.sep, "/")
                if name.endswith(".py") and not _never_scanned(rel):
                    yield rel
    for name in os.listdir(ROOT):
        if name.endswith(".py") and not _never_scanned(name):
            yield name


def imported_modules(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) in (
                "import_module", "__import__"):
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.add(arg.value)
    return found


def touches_research_store(modules):
    return sorted(m for m in modules if m in ("research_store", "src.research_store")
                  or m.startswith(("research_store.", "src.research_store.")))


class TestPublicationRefusesTheResearchStore(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="m09_guard_")
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_any_path_under_research_store_is_refused_before_it_is_read(self):
        for parts in (("_research_store", "research.db"), ("_research_store", "sample", "research_sample.db"),
                      ("x", "_RESEARCH_STORE", "copy.db"), ("_research_store", "does-not-exist.db")):
            with self.subTest(parts):
                path = os.path.join(self.root, *parts)
                with self.assertRaises(pub.PublicationError) as ctx:
                    pub.refuse_research_store(path)
                self.assertEqual(ctx.exception.reason, "research_store_refused")

    def test_a_file_carrying_the_marker_is_refused_wherever_it_is(self):
        store = os.path.join(self.root, "renamed_copy.db")
        with ResearchStoreWriter(store) as writer:
            writer.commit()
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.refuse_research_store(store)
        self.assertEqual(ctx.exception.reason, "research_store_refused")
        # A byte-level copy with another name and extension is refused too.
        disguised = os.path.join(self.root, "marketlens.db")
        shutil.copyfile(store, disguised)
        with self.assertRaises(pub.PublicationError):
            pub.refuse_research_store(disguised)

    def test_the_marker_scan_never_opens_the_file_as_a_database(self):
        not_sqlite = os.path.join(self.root, "blob.bin")
        with open(not_sqlite, "wb") as handle:
            handle.write(b"\x00" * 5000 + MARKER_VALUE.encode("ascii") + b"\x00" * 10)
        self.assertTrue(location.carries_research_store_marker(not_sqlite))
        self.assertTrue(location.carries_research_store_marker(not_sqlite, chunk_size=7))   # across chunk edges
        self.assertIn("marker", MARKER_KEY)

    def test_an_ordinary_database_is_not_refused(self):
        import sqlite3
        plain = os.path.join(self.root, "plain.db")
        conn = sqlite3.connect(plain)
        conn.execute("CREATE TABLE t (x)")
        conn.commit()
        conn.close()
        pub.refuse_research_store(plain)                         # no exception


class TestDashboardsNeverReadTheResearchStore(unittest.TestCase):
    def test_the_dashboard_and_the_owner_view_do_not_import_or_name_the_store(self):
        for path in DASHBOARD_FILES:
            with self.subTest(path):
                self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)
                self.assertEqual(touches_research_store(imported_modules(path)), [])
                with open(os.path.join(ROOT, path), encoding="utf-8") as handle:
                    text = handle.read()
                for name in STORE_NAMES:
                    self.assertNotIn(name, text)


class TestProductionDoesNotIngestM09Data(unittest.TestCase):
    """A7: no change to production; the research store is reachable only from its own tools."""

    def test_only_the_allowed_modules_import_the_research_store(self):
        offenders = {}
        for path in python_files():
            if path.startswith("src/research_store/") or path in ALLOWED_IMPORTERS:
                continue
            hits = touches_research_store(imported_modules(path))
            if hits:
                offenders[path] = hits
        self.assertEqual(offenders, {})

    def test_the_publication_module_uses_only_the_location_guard(self):
        hits = touches_research_store(imported_modules("src/pipeline/db_publication.py"))
        self.assertEqual(set(hits) - {"src.research_store", "src.research_store.location"}, set())

    def test_no_workflow_runs_or_names_research_store_tooling(self):
        folder = os.path.join(ROOT, ".github", "workflows")
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                text = handle.read()
            for needle in STORE_NAMES + ("research_backfill", "research_data_quality", "QUANONIC_SEC_CONTACT",
                                         "ALPACA_API_KEY", "ALPACA_API_SECRET", "research_unseal_holdout",
                                         "research_stage_gate", "research_engines", "research_owner_view",
                                         "research_owner_section"):
                with self.subTest(workflow=name, needle=needle):
                    self.assertNotIn(needle, text)


class TestTheStoreCannotLandInTheRepository(unittest.TestCase):
    REQUIRED = ("_research_store/", "research.db", "research_sample.db", "_secrets/", "db_encryption.key",
                "alpaca.env", "sec_contact.env", "eodhd.env", "*.db.enc", "_m09_realdata/")

    def test_gitignore_names_every_local_only_file(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as handle:
            lines = {line.strip() for line in handle}
        for pattern in self.REQUIRED:
            self.assertIn(pattern, lines)

    def test_git_itself_ignores_them(self):
        if not os.path.isdir(os.path.join(ROOT, ".git")) and not os.path.isfile(os.path.join(ROOT, ".git")):
            self.skipTest("not a git working tree")
        paths = ["_research_store/research.db", "_research_store/sample/research_sample.db", "x/research.db",
                 "_secrets/alpaca.env", "_secrets/sec_contact.env", "_secrets/db_encryption.key",
                 "db_encryption.key", "marketlens-" + "a" * 64 + ".db.enc", "_m09_realdata/copy.db"]
        result = subprocess.run(["git", "-C", ROOT, "check-ignore", "--no-index", *paths],
                                capture_output=True, text=True)
        self.assertEqual(sorted(result.stdout.split()), sorted(paths))

    def test_the_writer_refuses_a_store_inside_a_git_working_tree(self):
        root = tempfile.mkdtemp(prefix="m09_repo_")
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, ".git"))
        for target in (os.path.join(root, "research.db"), os.path.join(root, "deep", "er", "store.db")):
            with self.subTest(target):
                with self.assertRaises(location.ResearchStoreLocationError):
                    ResearchStoreWriter(target)
                self.assertFalse(os.path.exists(target))

    def test_the_writer_refuses_this_repository_and_protected_paths(self):
        for target in (os.path.join(ROOT, "research.db"), os.path.join(ROOT, "data", "marketlens.db")):
            with self.subTest(target):
                with self.assertRaises(location.ResearchStoreLocationError):
                    location.guard_store_path(target, purpose="write")

    def test_the_writer_refuses_an_existing_file_that_is_not_a_research_store(self):
        root = tempfile.mkdtemp(prefix="m09_other_")
        self.addCleanup(shutil.rmtree, root, True)
        other = os.path.join(root, "other.db")
        with open(other, "wb") as handle:
            handle.write(b"SQLite format 3\x00" + b"\x00" * 100)
        with self.assertRaises(ResearchStoreError):
            ResearchStoreWriter(other)


if __name__ == "__main__":
    unittest.main()
