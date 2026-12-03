"""
tests/scripts/test_build_pit_labels.py
--------------------------------------------
The scheduled point-in-time label stage, end to end on a disposable
database: what it writes, what it must never touch, and that a resolved
label is immutable.
"""

import hashlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import scripts.build_pit_labels as stage  # noqa: E402
from src.data_access.pit_schema import initialize_pit_schema  # noqa: E402
from src.impact import pit_study  # noqa: E402
from tests.impact import pit_fixture as fx  # noqa: E402

DAYS = fx.sessions(date(2026, 2, 2), 60)
LEGACY_TABLES = ("research_labels", "research_features", "research_observations", "price_candle_cache")


def table_digest(conn, table):
    rows = sorted(repr(row) for row in conn.execute(f"SELECT * FROM {table}"))
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def run(db, *flags):
    argv, sys.argv = sys.argv, ["build_pit_labels.py", "--db", db, *flags]
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            code = stage.main()
    finally:
        sys.argv = argv
    return code, out.getvalue()


class StageCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "fixture.db")
        conn = fx.new_db(self.db)
        fx.add_bars(conn, fx.INSTRUMENT, DAYS, close=lambda i, d: 100.0 + i)
        fx.add_bars(conn, fx.BENCHMARK, DAYS, close=lambda i, d: 400.0 + i)
        fx.add_observation(conn, "obs-pre", fx.at(DAYS[30], 8, 0))
        fx.add_observation(conn, "obs-intraday", fx.at(DAYS[31], 11, 0))
        fx.add_observation(conn, "obs-late", fx.at(DAYS[-2], 18, 0))
        fx.add_observation(conn, "obs-bvb", fx.at(DAYS[30], 8, 0), instrument_id="bvb-snp")
        # A legacy label that must survive untouched.
        conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at, "
                     "window_name) VALUES ('obs-pre','d5.abnormal_return','0.5','2026-04-01T00:00:00+00:00','d5')")
        conn.commit()
        conn.close()

    def tearDown(self):
        self.dir.cleanup()

    def conn(self):
        return sqlite3.connect(self.db)


class TestStage(StageCase):
    def test_a_dry_run_writes_nothing_and_creates_no_table(self):
        code, out = run(self.db)
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        conn = self.conn()
        self.assertIsNone(conn.execute("SELECT 1 FROM sqlite_master WHERE name='pit_event_labels'").fetchone())
        conn.close()

    def test_apply_writes_only_the_point_in_time_tables(self):
        conn = self.conn()
        before = {t: table_digest(conn, t) for t in LEGACY_TABLES}
        conn.close()
        self.assertEqual(run(self.db, "--apply")[0], 0)
        conn = self.conn()
        self.assertEqual({t: table_digest(conn, t) for t in LEGACY_TABLES}, before)
        self.assertEqual(conn.execute("SELECT value_json FROM research_labels WHERE observation_id='obs-pre'"
                                      ).fetchone()[0], "0.5")                    # legacy label intact
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM pit_event_labels").fetchone()[0], 16)
        self.assertEqual(conn.execute("SELECT DISTINCT label_definition, study_version FROM pit_event_labels"
                                      ).fetchall(), [("pit-session-v1", "pit-study-v1")])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM pit_event_labels WHERE window_name='d20'"
                                      ).fetchone()[0], 0)
        conn.close()

    def test_every_observation_is_accounted_for_with_a_status_and_a_reason(self):
        run(self.db, "--apply")
        conn = self.conn()
        status = dict(conn.execute("SELECT observation_id, GROUP_CONCAT(status || ':' || window_name, ',') "
                                   "FROM (SELECT * FROM pit_event_labels ORDER BY sessions_after_reaction) "
                                   "GROUP BY observation_id"))
        self.assertEqual(status["obs-pre"], "resolved:d1,resolved:d3,resolved:d5,resolved:d10")
        self.assertEqual(status["obs-intraday"], "excluded:d1,excluded:d3,excluded:d5,excluded:d10")
        self.assertEqual(status["obs-late"], "pending:d1,pending:d3,pending:d5,pending:d10")
        self.assertEqual(status["obs-bvb"], "excluded:d1,excluded:d3,excluded:d5,excluded:d10")
        blank = conn.execute("SELECT COUNT(*) FROM pit_event_labels WHERE status='excluded' "
                             "AND exclusion_reason = ''").fetchone()[0]
        self.assertEqual(blank, 0)
        fabricated = conn.execute("SELECT COUNT(*) FROM pit_event_labels WHERE status != 'resolved' "
                                  "AND (raw_return IS NOT NULL OR abnormal_return IS NOT NULL "
                                  "OR resolved_at IS NOT NULL)").fetchone()[0]
        self.assertEqual(fabricated, 0)
        sessions = conn.execute("SELECT window_name, sessions_after_reaction, sessions_in_interval "
                                "FROM pit_event_labels WHERE observation_id='obs-pre' ORDER BY 2").fetchall()
        self.assertEqual(sessions, [("d1", 1, 2), ("d3", 3, 4), ("d5", 5, 6), ("d10", 10, 11)])
        conn.close()

    def test_resolution_is_after_the_cutoff_and_the_base_before_it(self):
        run(self.db, "--apply")
        conn = self.conn()
        rows = conn.execute("SELECT information_cutoff, instrument_base_available_at, resolved_at, "
                            "benchmark_outcome_available_at FROM pit_event_labels WHERE status='resolved'"
                            ).fetchall()
        self.assertEqual(len(rows), 4)
        for cutoff, base_at, resolved_at, bench_at in rows:
            self.assertLessEqual(base_at, cutoff)
            self.assertGreater(resolved_at, cutoff)
            self.assertEqual(resolved_at, bench_at)
        conn.close()

    def test_a_second_run_changes_nothing(self):
        run(self.db, "--apply")
        conn = self.conn()
        first = conn.execute("SELECT observation_id, window_name, status, raw_return, inputs_digest "
                             "FROM pit_event_labels ORDER BY 1, 2").fetchall()
        conn.close()
        code, out = run(self.db, "--apply")
        conn = self.conn()
        self.assertEqual(conn.execute("SELECT observation_id, window_name, status, raw_return, inputs_digest "
                                      "FROM pit_event_labels ORDER BY 1, 2").fetchall(), first)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM pit_label_revisions").fetchone()[0], 0)
        conn.close()
        self.assertIn("4 etichete rezolvate pastrate neschimbate", out)

    def test_a_pending_label_resolves_when_the_data_arrives(self):
        run(self.db, "--apply")
        more = fx.sessions(DAYS[-1], 4)[1:]
        conn = self.conn()
        fx.add_bars(conn, fx.INSTRUMENT, more, close=200.0)
        fx.add_bars(conn, fx.BENCHMARK, more, close=500.0)
        conn.close()
        run(self.db, "--apply")
        conn = self.conn()
        self.assertEqual(dict(conn.execute("SELECT window_name, status FROM pit_event_labels "
                                           "WHERE observation_id='obs-late'")),
                         {"d1": "resolved", "d3": "resolved", "d5": "pending", "d10": "pending"})
        conn.close()

    def test_a_resolved_label_is_never_rewritten_when_prices_change(self):
        run(self.db, "--apply")
        conn = self.conn()
        stored = conn.execute("SELECT raw_return, inputs_digest FROM pit_event_labels "
                              "WHERE observation_id='obs-pre' AND window_name='d1'").fetchone()
        conn.execute("UPDATE price_candle_cache SET close = 999, adjusted_close = 999 "
                     "WHERE instrument_id = ? AND timestamp = ?", (fx.INSTRUMENT, fx.stamp(DAYS[31]).isoformat()))
        conn.commit()
        conn.close()
        run(self.db, "--apply")
        conn = self.conn()
        self.assertEqual(conn.execute("SELECT raw_return, inputs_digest FROM pit_event_labels "
                                      "WHERE observation_id='obs-pre' AND window_name='d1'").fetchone(), stored)
        revision = conn.execute("SELECT stored_raw_return, recomputed_raw_return, recomputed_status "
                                "FROM pit_label_revisions WHERE observation_id='obs-pre' AND window_name='d1'"
                                ).fetchone()
        self.assertEqual(revision[0], stored[0])
        self.assertGreater(revision[1], 5.0)
        self.assertEqual(revision[2], "resolved")
        conn.close()

    def test_the_report_counts_legacy_base_leaks_structurally(self):
        conn = self.conn()
        report = stage.build(conn)["report"]
        conn.close()
        self.assertEqual(report["cutoff_categories"],
                         {"after_close": 1, "pre_market": 2, "regular_hours": 1})
        self.assertEqual(report["legacy_base_leak_observations"], 3)
        self.assertEqual(report["methodology"]["label_definition"], "pit-session-v1")

    def test_a_database_without_observations_is_refused_cleanly(self):
        empty = os.path.join(self.dir.name, "empty.db")
        sqlite3.connect(empty).close()
        self.assertEqual(run(empty, "--apply")[0], 2)

    def test_schema_creation_is_idempotent(self):
        conn = self.conn()
        initialize_pit_schema(conn)
        initialize_pit_schema(conn)
        self.assertEqual(len(pit_study.SCHEDULED_WINDOWS), 4)
        conn.close()


if __name__ == "__main__":
    unittest.main()
