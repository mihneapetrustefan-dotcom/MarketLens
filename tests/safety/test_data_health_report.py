"""
tests/safety/test_data_health_report.py
-------------------------------------------
Mission M03, Phase 3: the read-only data-health report.

Every database is synthetic, built in a temporary directory by the test
itself. No network, no broker, no protected path is opened (the protected
one is only NAMED like it, to prove the guard refuses the name).
"""

import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.abspath(ROOT))
SRC = os.path.abspath(os.path.join(ROOT, "src"))
if SRC not in sys.path:
    sys.path.insert(0, SRC)

import scripts.data_health_report as dhr  # noqa: E402


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m03_health_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.db = os.path.join(self.folder, "copy.db")
        self.out = os.path.join(self.folder, "reports")

    def run_main(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            try:
                code = dhr.main(argv, env={})      # M09: never the ambient runner environment
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, buffer.getvalue()

    def report(self):
        # M09 A9.5: these known answers are the FULL report, written only with --owner-detail; the
        # default public view is tested in tests/safety/test_m09_public_safe_reports.py.
        code, output = self.run_main(["--db", self.db, "--out", self.out, "--owner-detail"])
        self.assertEqual(code, 0, output)
        files = sorted(os.listdir(self.out))
        self.assertEqual([os.path.splitext(f)[1] for f in files], [".json", ".md"])
        with open(os.path.join(self.out, files[0]), encoding="utf-8") as handle:
            data = json.load(handle)
        with open(os.path.join(self.out, files[1]), encoding="utf-8") as handle:
            self.markdown = handle.read()
        return data


def build_relations_db(path, with_orphans=True):
    """One parent row, one valid child, one NULL and (optionally) one orphan per QB-188 relation."""
    conn = sqlite3.connect(path)
    columns = {}
    for _name, child, ccol, parent, pcol, extra in dhr.ORPHAN_RELATIONS:
        columns.setdefault(child, set()).add(ccol)
        if extra:
            columns[child].add(extra.split()[0])
        columns.setdefault(parent, set()).add(pcol)
    for table, cols in columns.items():
        conn.execute(f"CREATE TABLE {table} ({', '.join(sorted(cols))})")
    for table in {p for _n, _c, _cc, p, _pc, _e in dhr.ORPHAN_RELATIONS}:
        pcols = {pc for _n, _c, _cc, p, pc, _e in dhr.ORPHAN_RELATIONS if p == table}
        for pcol in pcols:
            conn.execute(f"INSERT INTO {table} ({pcol}) VALUES (?)", (f"ok-{table}",))
    for name, child, ccol, parent, _pcol, extra in dhr.ORPHAN_RELATIONS:
        values = [f"ok-{parent}", None] + ([f"gone-{name}"] if with_orphans else [])
        for value in values:
            if extra:
                kind_col, _eq, kind = extra.split()
                conn.execute(f"INSERT INTO {child} ({ccol}, {kind_col}) VALUES (?, ?)", (value, kind.strip("'")))
            else:
                conn.execute(f"INSERT INTO {child} ({ccol}) VALUES (?)", (value,))
    conn.commit()
    conn.close()


class TestOrphans(Case):
    """QB-188 required test: one orphan per relation -> each reported; clean -> zero."""

    def test_one_orphan_per_relation_is_reported(self):
        build_relations_db(self.db)
        orphans = self.report()["sections"]["orphans"]
        self.assertEqual(set(orphans), {r[0] for r in dhr.ORPHAN_RELATIONS})
        for name, item in orphans.items():
            self.assertEqual(item["status"], "ok", name)
            self.assertEqual((item["dangling_rows"], item["dangling_ids"]), (1, 1), name)
            self.assertEqual(item["sample"], [f"gone-{name}"], name)

    def test_a_clean_database_reports_zero(self):
        build_relations_db(self.db, with_orphans=False)
        for name, item in self.report()["sections"]["orphans"].items():
            self.assertEqual(item["dangling_rows"], 0, name)


class TestKnownNumbers(Case):
    """Each section on a small synthetic database with known answers."""

    def setUp(self):
        super().setUp()
        from news_database import NewsDatabase
        from src.data_access.price_cache_schema import initialize_price_cache_schema
        from src.news.fetch_outcomes import FetchOutcomes, persist_outcomes
        db = NewsDatabase(self.db)
        db.save_articles([
            {"article_id": "a1", "url": "https://x/1", "title": "One headline here", "source": "Reuters",
             "collected_at": "2026-11-20T10:00:00+00:00"},
            {"article_id": "a2", "url": "https://x/2", "title": "Two headline here", "source": "Reuters",
             "collected_at": "2026-11-20T10:00:00+00:00"},
            {"article_id": "a3", "url": "", "title": "No url headline", "source": "Feed",
             "collected_at": "2026-11-20T10:00:00+00:00"}])
        outcomes = FetchOutcomes()
        outcomes.record("Feed", "rss", 0, 3, error=OSError("down"))
        outcomes.record("Reuters", "rss", 2, 1)
        persist_outcomes(db._conn, outcomes, run_id="run-1")
        db.close()

        conn = sqlite3.connect(self.db)
        initialize_price_cache_schema(conn)
        for instrument, stamps in (("us_and_intl-aaa", ("2026-11-02", "2026-11-03", "2026-11-17")),
                                   ("benchmark-spy", ("2026-11-02", "2026-11-03"))):
            for day in stamps:
                conn.execute("INSERT INTO price_candle_cache (instrument_id, interval, timestamp, close, source, "
                             "fetched_at) VALUES (?, '1d', ?, 1.0, 'polygon', 'f')", (instrument, day + "T05:00:00+00:00"))
        conn.execute("INSERT INTO price_cache_vintage_checks (instrument_id, interval, checked_at, overlap_start, "
                     "overlap_end, compared_sessions, max_relative_change, consistent) VALUES "
                     "('benchmark-spy', '1d', '2026-11-18T00:00:00+00:00', 'a', 'b', 2, 0.3, 0)")
        conn.execute("INSERT INTO price_fetch_outcomes (instrument_id, interval, range_start, range_end, "
                     "attempted_at, outcome, http_status) VALUES ('benchmark-spy', '1m', 's', 'e', 't', "
                     "'forbidden', 403)")
        conn.executescript("""
            CREATE TABLE events (event_id TEXT PRIMARY KEY, ingestion_time TEXT);
            INSERT INTO events VALUES ('e1', NULL), ('e2', '2026-11-20T00:00:00+00:00');
            CREATE TABLE fusion_contradictions (contradiction_id TEXT, canonical_event_id TEXT,
                contradiction_type TEXT, field_name TEXT, description TEXT);
            INSERT INTO fusion_contradictions VALUES ('c1', 'ce', 'denial', NULL, 'd'), ('c2', 'ce', 'denial', NULL, 'd'),
                ('c3', 'ce', 'attribute', 'deal_value', 'x');
            CREATE TABLE fusion_review_cases (review_id TEXT, reason TEXT, resolved INTEGER);
            INSERT INTO fusion_review_cases VALUES ('r1', 'marginal', 0), ('r2', 'marginal', 1);
            CREATE TABLE outcome_measurements (subject_kind TEXT, subject_id TEXT, horizon TEXT,
                method_version TEXT, status TEXT);
            INSERT INTO outcome_measurements VALUES ('signal', 's1', '1d', 'v1', 'pending'),
                ('signal', 's2', '1d', 'v1', 'available'), ('signal', 's3', '1d', 'v2', 'pending');
            CREATE TABLE error_attributions (subject_kind TEXT, subject_id TEXT, horizon TEXT, error_type TEXT,
                outcome_method_version TEXT);
            INSERT INTO error_attributions VALUES ('signal', 's1', '1d', 'unknown', 'v1'),
                ('signal', 's2', '1d', 'unknown', 'v1'), ('signal', 's2', '1d', 'signal_error', 'v1');
            CREATE TABLE brokers (broker_id TEXT, adapter TEXT);
            INSERT INTO brokers VALUES ('mockb', 'ibkr/mock'), ('real', 'ibkr/gateway');
            CREATE TABLE execution_orders (order_id TEXT, broker_id TEXT);
            INSERT INTO execution_orders VALUES ('o1', 'mockb'), ('o2', 'mockb'), ('o3', 'real');
            CREATE TABLE signals (signal_id TEXT, signal_identity_hash TEXT);
            INSERT INTO signals VALUES ('s1', 'h'), ('s2', 'h'), ('s3', 'k');
        """)
        conn.commit()
        conn.close()

    def test_every_section_has_its_known_answer(self):
        sections = self.report()["sections"]
        coverage = sections["price_coverage"]
        self.assertEqual([g["instrument_id"] for g in coverage["gaps"]], ["us_and_intl-aaa"])
        vintages = sections["open_vintages"]
        self.assertEqual((vintages["open"], vintages["benchmark_open"]), (1, True))
        fetches = sections["failed_fetches"]
        self.assertEqual(fetches["prices"]["rows"][0]["outcome"], "forbidden")
        self.assertEqual([(r["source"], r["failed_runs"]) for r in fetches["news"]["rows"]], [("Feed", 1)])
        self.assertEqual(sections["ingestion_time"]["null_ingestion_time"], 1)
        self.assertEqual((sections["duplicate_contradictions"]["duplicate_groups"],
                          sections["duplicate_contradictions"]["rows_in_duplicate_groups"]), (1, 2))
        self.assertEqual((sections["review_cases"]["cases"], sections["review_cases"]["open"]), (2, 1))
        self.assertEqual(sections["pending_outcomes"]["pending"], 2)
        self.assertEqual({(x["method_version"], x["pending"]) for x in sections["pending_outcomes"]
                          ["pending_by_method"]}, {("v1", 1), ("v2", 1)})
        self.assertEqual(sections["unknown_attributions"]["unknown_on_non_settled"], 1)
        mock = sections["mock_execution"]
        self.assertEqual((mock["mock_brokers"], mock["execution_orders"]), (["mockb"], 2))
        index = {x["name"]: x for x in sections["unique_index_readiness"]["indexes"]}
        self.assertEqual(index["uq_signals_identity_hash"]["state"], "duplicates")
        self.assertEqual(index["uq_predictions_current_model_observation"]["state"], "absent_table")
        articles = sections["articles"]
        self.assertEqual(articles["legacy_articles"]["by_source"], [{"source": "Reuters", "articles": 2}])
        self.assertEqual(articles["refusals"]["total"], 1)
        self.assertIn("## Articles per source and URL-less refusals", self.markdown)

    def test_the_database_is_byte_identical_and_no_side_file_appears(self):
        before, listing = sha(self.db), sorted(os.listdir(self.folder))
        self.report()
        self.assertEqual(sha(self.db), before)
        self.assertEqual(sorted(x for x in os.listdir(self.folder) if x != "reports"), listing)

    def test_nothing_is_created_in_the_database(self):
        conn = sqlite3.connect(self.db)
        before = sorted(conn.execute("SELECT type, name FROM sqlite_master").fetchall())
        conn.close()
        self.report()
        conn = sqlite3.connect(self.db)
        self.addCleanup(conn.close)
        self.assertEqual(sorted(conn.execute("SELECT type, name FROM sqlite_master").fetchall()), before)


class TestAbsentTables(Case):
    def test_a_mostly_absent_database_reports_absent_and_exits_zero(self):
        conn = sqlite3.connect(self.db)
        conn.execute("CREATE TABLE placeholder (x INTEGER)")
        conn.commit()
        conn.close()
        before = sha(self.db)
        data = self.report()
        self.assertEqual(data["errors"], [])
        for key, body in data["sections"].items():
            if key == "orphans":
                self.assertTrue(all(item["status"] == "absent" for item in body.values()))
            elif key == "unique_index_readiness":
                self.assertEqual({x["state"] for x in body["indexes"]}, {"absent_table"})
            elif key == "failed_fetches":
                self.assertEqual({body["prices"]["status"], body["news"]["status"]}, {"absent"})
            else:
                self.assertEqual(body["status"], "absent", key)
        self.assertEqual(sha(self.db), before)
        conn = sqlite3.connect(self.db)
        self.addCleanup(conn.close)
        self.assertEqual([r[0] for r in conn.execute("SELECT name FROM sqlite_master")], ["placeholder"])
        self.assertIn("**ABSENT**", self.markdown)


class TestGuard(Case):
    def test_db_and_out_are_required(self):
        self.assertEqual(self.run_main(["--out", self.out])[0], 2)
        self.assertEqual(self.run_main(["--db", self.db])[0], 2)

    def test_a_missing_database_is_refused_not_created(self):
        code, _ = self.run_main(["--db", self.db, "--out", self.out])
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.db))

    def test_a_protected_name_is_refused_even_with_the_flag_under_the_hermetic_flag(self):
        protected = os.path.join(self.folder, "data", "marketlens.db")
        os.makedirs(os.path.dirname(protected))
        conn = sqlite3.connect(protected)
        conn.execute("CREATE TABLE placeholder (x INTEGER)")
        conn.commit()
        conn.close()
        before = sha(protected)
        from unittest import mock
        with mock.patch.dict(os.environ, {"MARKETLENS_TEST_HERMETIC": "1"}):
            for extra in ([], ["--allow-protected-db"]):
                code, _ = self.run_main(["--db", protected, "--out", self.out] + extra)
                self.assertEqual(code, 2, extra)
        self.assertEqual(sha(protected), before)
        self.assertFalse(os.path.exists(self.out))

    def test_the_report_is_never_written_into_a_protected_location(self):
        conn = sqlite3.connect(self.db)
        conn.execute("CREATE TABLE placeholder (x INTEGER)")
        conn.commit()
        conn.close()
        capture = os.path.join(self.folder, "data", "capture")
        code, _ = self.run_main(["--db", self.db, "--out", capture])
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(capture))

    def test_the_script_opens_its_database_only_through_the_guard(self):
        import ast
        tree = ast.parse(open(dhr.__file__, encoding="utf-8").read())
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute) and n.func.attr == "connect"]
        self.assertEqual(calls, [])
        text = open(dhr.__file__, encoding="utf-8").read()
        self.assertIn("open_pipeline_db(args.db, apply=False", text)
        self.assertIn("PRAGMA query_only = ON", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
