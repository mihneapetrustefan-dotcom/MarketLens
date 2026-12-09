"""
M09 A9.1 (O-M08-14, owner decision (a)): `signal-eval-v2` beside `signal-eval-v1`.

* v2 (the default) never scores a protected horizon; the protected horizons come from
  `src/safety/protected_content.py` (EXCLUDED_WINDOWS, EXCLUDED_LABEL_PREFIXES), never a
  literal in this test;
* v2 writes to its own tables, so every stored v1 row stays untouched;
* v1 refuses, before the database is opened, while it would score a protected horizon,
  unless the owner opt-in is in force. The opt-in is simulated by patching the gate
  function; the environment variable itself is never set by a test.

Hermetic: a synthetic database in a temporary folder, synthetic labels.
"""

import io
import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

import scripts.evaluate_signals as es
from src.data_access.research_schema import initialize_research_schema
from src.data_access.signal_outcome_schema import initialize_signal_outcome_schema
from src.data_access.signal_repository import SignalRepository
from src.data_access.signal_schema import initialize_signal_schema
from src.domain.signal_models import (Signal, SignalContext, SignalDirection, SignalProvenance, SignalStatus,
                                      SignalType)
from src.safety import protected_content as pc

NOW = datetime(2026, 11, 2, 15, 0, tzinfo=timezone.utc)
PROTECTED = {h for h, label in es.HORIZONS.items() if es.is_protected_horizon(h, label)}
OPEN = set(es.HORIZONS) - PROTECTED


def _signal(n, direction):
    return Signal(signal_id=f"sig-{n}", instrument_id=f"inst-{n}", signal_type=SignalType.DIRECTIONAL,
                  direction=direction, status=SignalStatus.ACTIVE, strength=0.5, confidence=0.6,
                  expected_return=0.01, created_at=NOW,
                  provenance=SignalProvenance(observation_id=f"obs-{n}", strategy_id="st", strategy_version="v1",
                                              source_information_cutoff=NOW),
                  context=SignalContext(market_regime="normal", event_type="earnings"))


class SignalEvalCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="m09_signal_eval_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.db = os.path.join(self.tmp, "work.db")
        self.page = os.path.join(self.tmp, "site", "signals.html")
        conn = sqlite3.connect(self.db)
        initialize_signal_schema(conn)
        initialize_signal_outcome_schema(conn)
        initialize_research_schema(conn)
        repository = SignalRepository(conn)
        for n, direction in enumerate((SignalDirection.LONG, SignalDirection.SHORT, SignalDirection.LONG)):
            repository.save(_signal(n, direction))
            for horizon, label in es.HORIZONS.items():          # one synthetic label per horizon
                conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at, "
                             "window_name, label_version, calculation) VALUES (?,?,?,?,?,?,?)",
                             (f"obs-{n}", label, "0.02", (NOW + timedelta(days=30)).isoformat(), horizon, "v1",
                              "synthetic"))
        # rows a pre-M09 v1 run left behind: they must never change
        conn.execute("INSERT INTO signal_outcomes (signal_id, horizon, signal_direction, scored_at) "
                     "VALUES ('sig-old', 'd1', 'long', '2026-09-04T00:00:00+00:00')")
        conn.execute("INSERT INTO signal_evaluations (evaluation_id, cohort_kind, cohort_value, horizon, "
                     "evaluated_at) VALUES ('ev-old', 'overall', 'all', 'd1', '2026-09-04T00:00:00+00:00')")
        conn.commit()
        conn.close()

    def run_main(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            code = es.main(["--db", self.db, "--apply", "--page", self.page, *extra])
        return code, out.getvalue()

    def query(self, sql):
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(sql).fetchall()
        finally:
            conn.close()

    def v1_rows(self):
        return [self.query(f"SELECT * FROM {t} ORDER BY 1") for t in ("signal_outcomes", "signal_evaluations")]


class TestVersions(unittest.TestCase):
    def test_the_fixture_has_both_kinds_of_horizon(self):
        self.assertTrue(PROTECTED)
        self.assertTrue(OPEN)

    def test_v2_is_the_default_and_drops_every_protected_horizon(self):
        self.assertEqual(es.DEFAULT_EVALUATION_VERSION, es.EVAL_V2)
        self.assertEqual(set(es.horizons_for(es.EVAL_V2)), OPEN)
        for window in pc.EXCLUDED_WINDOWS:
            self.assertTrue(es.is_protected_horizon(window, "x"))
        for prefix in pc.EXCLUDED_LABEL_PREFIXES:                 # protected by label name alone
            self.assertTrue(es.is_protected_horizon("unnamed", prefix + "abnormal_return"))
        with mock.patch.object(es, "HORIZONS", {"dz": pc.EXCLUDED_LABEL_PREFIXES[0] + "abnormal_return"}):
            self.assertEqual(es.horizons_for(es.EVAL_V2), {})

    def test_v1_refuses_without_the_opt_in(self):
        with mock.patch.object(es, "protected_tests_allowed", return_value=False):
            with self.assertRaises(es.ProtectedHorizonRefused):
                es.horizons_for(es.EVAL_V1)

    def test_v1_meaning_is_unchanged_under_the_opt_in(self):
        with mock.patch.object(es, "protected_tests_allowed", return_value=True):
            self.assertEqual(es.horizons_for(es.EVAL_V1), es.HORIZONS)

    def test_the_gate_is_the_owner_opt_in_that_the_hermetic_flag_overrides(self):
        from src.safety import protected_paths
        self.assertIs(es.protected_tests_allowed, protected_paths.protected_tests_allowed)
        with mock.patch.dict(os.environ, {protected_paths.HERMETIC_ENV: "1"}):
            self.assertFalse(protected_paths.protected_tests_allowed())

    def test_tables_are_never_shared(self):
        v1, v2 = es.TABLES_BY_VERSION[es.EVAL_V1], es.TABLES_BY_VERSION[es.EVAL_V2]
        self.assertFalse(set(v1) & set(v2))
        with self.assertRaises(ValueError):
            es.persist_outcome(sqlite3.connect(":memory:"), mock.Mock(), "signals")


class TestV2Run(SignalEvalCase):
    def test_v2_scores_only_open_horizons_into_its_own_tables(self):
        before = self.v1_rows()
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertEqual({r[0] for r in self.query("SELECT DISTINCT horizon FROM signal_outcomes_v2")}, OPEN)
        self.assertEqual({r[0] for r in self.query("SELECT DISTINCT horizon FROM signal_evaluations_v2")}, OPEN)
        self.assertEqual(self.query("SELECT DISTINCT evaluation_version FROM signal_outcomes_v2"), [(es.EVAL_V2,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM signal_outcomes_v2")[0][0], 3 * len(OPEN))
        self.assertEqual(self.v1_rows(), before)                    # every stored v1 row untouched

    def test_the_page_shows_v2_evaluations_and_no_protected_horizon(self):
        self.run_main()
        with open(self.page, encoding="utf-8") as handle:
            page = handle.read()
        for horizon in OPEN:
            self.assertIn(f"<td>{horizon}</td>", page)
        for horizon in PROTECTED:
            self.assertNotIn(f"<td>{horizon}</td>", page)

    def test_a_second_run_rewrites_nothing_in_v1(self):
        self.run_main()
        before = self.v1_rows()
        self.run_main()
        self.assertEqual(self.v1_rows(), before)


class TestV1Refusal(SignalEvalCase):
    def test_v1_is_refused_before_the_database_is_opened(self):
        before = self.v1_rows()
        with mock.patch.object(es, "protected_tests_allowed", return_value=False), \
                mock.patch.object(es, "resolve_db") as opened:
            code, out = self.run_main("--evaluation-version", es.EVAL_V1)
        self.assertEqual(code, es.EXIT_REFUSED)
        self.assertIn("REFUSED", out)
        opened.assert_not_called()
        self.assertFalse(os.path.exists(self.page))
        self.assertEqual(self.v1_rows(), before)
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name = 'signal_outcomes_v2'"), [])


if __name__ == "__main__":
    unittest.main()
