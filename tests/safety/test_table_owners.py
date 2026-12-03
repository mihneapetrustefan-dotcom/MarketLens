"""
tests/safety/test_table_owners.py
-------------------------------------
Mission M03, WP-2, QB-197: one declared writer per production table.

Static only: the SQL in non-docstring string literals of src/, scripts/ and
the root *.py is parsed with `ast` (nothing is imported or executed), and
every INSERT / REPLACE / UPDATE / DELETE target is mapped to the module that
writes it. The map must match `src/data_access/table_owners.py`:

* a table in OWNERS has exactly that one writer;
* a table in SHARED has exactly the named writers;
* modules in ARTIFACT_WRITERS (isolated artifact builders, self-test
  fixtures) are excluded explicitly;
* no table may be written by an undeclared module.
"""

import ast
import os
import re
import sys
import unittest
from collections import defaultdict

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)

from src.data_access.table_owners import ARTIFACT_WRITERS, DYNAMIC_WRITERS, OWNERS, SHARED  # noqa: E402

WRITE = re.compile(
    r"\b(INSERT\s+OR\s+REPLACE\s+INTO|INSERT\s+OR\s+IGNORE\s+INTO|REPLACE\s+INTO|INSERT\s+INTO|"
    r"DELETE\s+FROM|UPDATE)\s+[\"`]?([A-Za-z_][A-Za-z0-9_]*)\b", re.I)


def _docstring_nodes(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None),
                                                                     ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def sql_writes(path):
    """(table, verb) for every SQL write in a file's non-docstring string literals."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    skip = _docstring_nodes(tree)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            for match in WRITE.finditer(node.value):
                verb, table = re.sub(r"\s+", " ", match.group(1).upper()), match.group(2)
                if verb == "UPDATE" and not re.match(r"\s+SET\b", node.value[match.end():], re.I):
                    continue
                if table.upper() in ("SET", "OF", "VALUES", "SELECT"):
                    continue
                found.add((table, verb))
    return found


def writer_map():
    files = []
    for top in ("src", "scripts"):
        for d, dirs, fs in os.walk(os.path.join(ROOT, top)):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            files += [os.path.join(d, f) for f in fs if f.endswith(".py")]
    files += [os.path.join(ROOT, f) for f in os.listdir(ROOT) if f.endswith(".py")]
    writers = defaultdict(set)
    for path in files:
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        for table, _verb in sql_writes(path):
            writers[table].add(rel)
    return writers


class TestOneWriterPerTable(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.writers = writer_map()

    def test_every_written_table_is_declared(self):
        undeclared = {}
        for table, files in self.writers.items():
            real = files - set(ARTIFACT_WRITERS)
            if real and table not in OWNERS and table not in SHARED:
                undeclared[table] = sorted(real)
        self.assertEqual(undeclared, {}, "declare these in src/data_access/table_owners.py")

    def test_owned_tables_have_exactly_their_owner(self):
        wrong = {}
        for table, owner in OWNERS.items():
            real = self.writers.get(table, set()) - set(ARTIFACT_WRITERS)
            # M03 review: a declared owner must actually be DETECTED writing.
            if real != {owner}:
                wrong[table] = sorted(real)
        self.assertEqual(wrong, {})

    def test_shared_tables_have_exactly_the_named_writers(self):
        wrong = {}
        for table, (files, reason) in SHARED.items():
            self.assertTrue(reason, table)
            real = self.writers.get(table, set()) - set(ARTIFACT_WRITERS)
            if not real or not real <= set(files):
                wrong[table] = sorted(real - set(files)) or ["no detected writer"]
        self.assertEqual(wrong, {})

    def test_no_table_is_both_owned_and_shared(self):
        self.assertEqual(set(OWNERS) & set(SHARED), set())

    def test_every_dynamic_table_write_is_declared(self):
        """
        M03 review: a write whose TABLE is an f-string placeholder is invisible
        to the SQL-text scan. Every file with one must be declared in
        DYNAMIC_WRITERS with the tables it may touch and why; no stale entry.
        """
        rx = re.compile(r"\b(INSERT\s+(?:OR\s+\w+\s+)?INTO|DELETE\s+FROM|UPDATE|REPLACE\s+INTO)\s+\{\}", re.I)
        found = set()
        files = []
        for top in ("src", "scripts"):
            for d, dirs, fs in os.walk(os.path.join(ROOT, top)):
                dirs[:] = [x for x in dirs if x != "__pycache__"]
                files += [os.path.join(d, f) for f in fs if f.endswith(".py")]
        files += [os.path.join(ROOT, f) for f in os.listdir(ROOT) if f.endswith(".py")]
        for path in files:
            tree = ast.parse(open(path, encoding="utf-8").read())
            for node in ast.walk(tree):
                if isinstance(node, ast.JoinedStr):
                    text = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
                    if rx.search(text):
                        found.add(os.path.relpath(path, ROOT).replace("\\", "/"))
        self.assertEqual(found, set(DYNAMIC_WRITERS))
        for path, (tables, reason) in DYNAMIC_WRITERS.items():
            self.assertTrue(tables and reason, path)

    def test_the_m03_history_tables_have_one_writer(self):
        for table, owner in (("fusion_contradiction_resolutions", "src/fusion/resolutions.py"),
                             ("research_feature_revisions", "src/research/revisions.py"),
                             ("research_label_revisions", "src/research/revisions.py"),
                             ("governance_revisions", "src/data_access/governance_history.py"),
                             ("pit_event_baseline_revisions", "src/impact/pit_study.py"),
                             ("error_attribution_revisions", "src/attribution/pipeline.py"),
                             ("trading_experience_revisions", "src/memory/experience.py")):
            self.assertEqual(self.writers.get(table), {owner}, table)

    def test_the_m03_wp3_tables_have_one_writer(self):
        """The additive provenance and versioned tables of Phase 2 (WP-3)."""
        for table, owner in (("article_entity_link_provenance", "src/entities/link_provenance.py"),
                             ("article_ingest_refusals", "src/news_database.py"),
                             ("article_cluster_members", "src/news_database.py"),
                             ("article_clusters", "scripts/migrate_news_to_canonical.py"),
                             ("news_fetch_outcomes", "src/news/fetch_outcomes.py"),
                             ("price_fetch_outcomes", "scripts/cache_price_candles.py"),
                             ("research_features_inputs_v2", "scripts/compute_features.py"),
                             ("trading_experiences", "src/memory/experience.py"),
                             ("trading_experiences_v2", "src/memory/experience.py")):
            self.assertEqual(self.writers.get(table), {owner}, table)


if __name__ == "__main__":
    unittest.main()
