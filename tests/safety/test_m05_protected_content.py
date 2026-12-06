"""
tests/safety/test_m05_protected_content.py
---------------------------------------------
Mission M05 (P4 prerequisite): before any report runs on a copy of the real
(published) database, the protected D20 study must be excluded IN THE SQL of
every report: d20/d60 labels and windows, the predictor `market.return_60d`,
rows derived from a model trained on a d20/d60 label, and the protected
experiment (id or name containing "d20" or "protected").

Every database is synthetic, built by the test in a temporary directory with
the project's own schema initialisers. The protected rows are made DANGLING
or DUPLICATED on purpose, so that a report that failed to exclude them would
print their ids; the tests assert those ids never appear and the counts do
not include them. No network, no broker, no protected path.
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

import scripts.audit_duplicate_comparisons as adc  # noqa: E402
import scripts.data_health_report as dhr  # noqa: E402
import scripts.version_comparison_report as vcr  # noqa: E402
from src.data_access import unique_index_migrations as uim  # noqa: E402
from src.safety import protected_content as pc  # noqa: E402

#: Every id or value that belongs to the protected study in the fixture.
PROTECTED_MARKERS = ("obs-gone-d20", "obs-gone-p20", "hash-d20", "p20", "m20", "e20", "s20",
                     "obs-gone-ret60", "2026-01-01..2026-02-01", "exp-d20-reversal-anchor-v2-protected",
                     "exp-plain-protected-name", "s5c", "hash-via-model", "agg-m20")


def _fill(conn, table, values):
    """INSERT `values`, filling every other NOT NULL column without a default with a dummy."""
    info = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
    row = dict(values)
    for _cid, name, ctype, notnull, default, _pk in info:
        if name in row or not notnull or default is not None:
            continue
        row[name] = 0 if any(t in (ctype or "").upper() for t in ("INT", "REAL", "NUM")) else "x"
    cols = list(row)
    conn.execute(f'INSERT INTO "{table}" ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})',
                 [row[c] for c in cols])


def build_fixture(path):
    from src.data_access.attribution_schema import initialize_attribution_schema
    from src.data_access.autoresearch_schema import initialize_autoresearch_schema
    from src.data_access.experiment_schema import initialize_experiment_schema
    from src.data_access.model_schema import initialize_model_schema
    from src.data_access.outcome_schema import initialize_outcome_schema
    from src.data_access.research_schema import initialize_research_schema
    from src.data_access.signal_schema import initialize_signal_schema
    conn = sqlite3.connect(path)
    for init in (initialize_research_schema, initialize_model_schema, initialize_signal_schema,
                 initialize_outcome_schema, initialize_attribution_schema, initialize_experiment_schema,
                 initialize_autoresearch_schema):
        init(conn)
    _fill(conn, "research_observations", {"observation_id": "obs-1"})
    # labels: one protected (d20) and one ordinary (d5), both dangling (their observation is gone)
    _fill(conn, "research_labels", {"observation_id": "obs-gone-d20", "name": "d20.abnormal_return",
                                    "window_name": "d20", "value_json": "0.5"})
    _fill(conn, "research_labels", {"observation_id": "obs-gone-d5", "name": "d5.abnormal_return",
                                    "window_name": "d5", "value_json": "0.1"})
    # features: the protected predictor and an ordinary one, both dangling
    _fill(conn, "research_features", {"observation_id": "obs-gone-ret60", "qualified_name": "market.return_60d",
                                      "namespace": "market", "value_json": "0.9"})
    _fill(conn, "research_features", {"observation_id": "obs-gone-ret5", "qualified_name": "market.return_5d",
                                      "namespace": "market", "value_json": "0.2"})
    # models: m5 (ordinary) and m20 (trained on a d20 label)
    _fill(conn, "trained_models", {"trained_model_id": "m5", "label_name": "d5.abnormal_return",
                                   "label_version": "v1", "status": "trained"})
    _fill(conn, "trained_models", {"trained_model_id": "m20", "label_name": "d20.abnormal_return",
                                   "label_version": "v1", "status": "trained"})
    # predictions: dangling observation; m20's twice on one observation (duplicate key)
    _fill(conn, "predictions", {"prediction_id": "p5", "trained_model_id": "m5", "observation_id": "obs-gone-p5"})
    _fill(conn, "predictions", {"prediction_id": "p20", "trained_model_id": "m20", "observation_id": "obs-gone-p20"})
    _fill(conn, "predictions", {"prediction_id": "p20b", "trained_model_id": "m20", "observation_id": "obs-gone-p20"})
    _fill(conn, "model_evaluations", {"evaluation_id": "e5", "trained_model_id": "m5"})
    _fill(conn, "model_evaluations", {"evaluation_id": "e20", "trained_model_id": "m20"})
    # signals: duplicate identity hashes, one pair protected by horizon (20 days)
    for sid, digest, days in (("s5a", "hash-ok", 5), ("s5b", "hash-ok", 5), ("s20", "hash-d20", 20),
                              ("s20b", "hash-d20", 20), ("s5c", "hash-via-model", 5)):
        _fill(conn, "signals", {"signal_id": sid, "signal_identity_hash": digest,
                                "expected_return_horizon_days": days, "observation_id": "obs-1"})
    # review F2: s5c carries an ordinary horizon but derives from the d20 model's prediction
    _fill(conn, "signal_contributions", {"signal_id": "s5c", "prediction_id": "p20", "trained_model_id": "m20",
                                         "model_qualified_id": "q-m20"})
    _fill(conn, "signal_contributions", {"signal_id": "s5a", "prediction_id": "p5", "trained_model_id": "m5",
                                         "model_qualified_id": "q-m5"})
    # review F2: per-model cohort aggregates (cohort_value = trained_model_id)
    for agg, kind, value in (("agg-all", "overall", "all"), ("agg-m5", "model", "m5"), ("agg-m20", "model", "m20")):
        _fill(conn, "outcome_aggregates", {"aggregate_id": agg, "method_version": "v1", "subject_kind": "prediction",
                                           "cohort_kind": kind, "cohort_value": value, "horizon": "1d"})
    # outcomes: pending rows; only (p5, 1d) is ordinary
    for subject, kind, horizon, model in (("p5", "prediction", "1d", "m5"), ("p20", "prediction", "1d", "m20"),
                                          ("p5", "prediction", "20d", "m5"), ("s20", "signal", "1d", "")):
        _fill(conn, "outcome_measurements", {"subject_kind": kind, "subject_id": subject, "horizon": horizon,
                                             "method_version": "v1", "status": "pending",
                                             "trained_model_id": model})
    for subject, kind in (("p5", "prediction"), ("p20", "prediction"), ("s20", "signal")):
        _fill(conn, "error_attributions", {"subject_kind": kind, "subject_id": subject, "horizon": "1d",
                                           "method_version": "v1", "error_type": "unknown", "role": "primary"})
    # experiments: the protected one, one whose NAME says protected, and one ordinary
    for eid, name in (("exp-d20-reversal-anchor-v2-protected", "d20 reversal"),
                      ("exp-plain-protected-name", "a protected study"), ("exp-ordinary", "ordinary")):
        _fill(conn, "experiments", {"experiment_id": eid, "name": name, "statement": "s", "mechanism": "m",
                                    "baseline_evaluator": "b", "candidate_evaluator": "c",
                                    "baseline_params_json": "{}", "candidate_params_json": "{}",
                                    "dataset_json": "{}", "metric": "directional_accuracy",
                                    "created_at": "2026-01-01T00:00:00+00:00"})
    _fill(conn, "autoresearch_window_usage", {"usage_id": "u1", "window_key": "2026-01-01..2026-02-01",
                                              "experiment_id": "exp-d20-reversal-anchor-v2-protected",
                                              "used_at": "2026-01-02"})
    _fill(conn, "autoresearch_window_usage", {"usage_id": "u2", "window_key": "2026-03-01..2026-04-01",
                                              "experiment_id": "exp-ordinary", "used_at": "2026-03-02"})
    conn.commit()
    conn.close()


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m05_protected_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.db = os.path.join(self.folder, "published_copy.db")
        build_fixture(self.db)

    def ro(self):
        conn = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        conn.execute("PRAGMA query_only = ON")
        self.addCleanup(conn.close)
        return conn

    def assertNoProtected(self, payload):
        text = json.dumps(payload, default=str)
        for marker in PROTECTED_MARKERS:
            self.assertNotIn(marker, text, f"protected marker {marker!r} leaked into the report")


class TestPredicate(Fixture):
    def keep(self, table, key):
        conn = self.ro()
        columns_of = pc.sqlite_columns_of(conn)
        return sorted(r[0] for r in conn.execute(
            f"SELECT {key} FROM {table} WHERE {pc.exclusion_predicate(table, columns_of)}"))

    def test_each_table_keeps_only_ordinary_rows(self):
        self.assertEqual(self.keep("research_labels", "observation_id"), ["obs-gone-d5"])
        self.assertEqual(self.keep("research_features", "observation_id"), ["obs-gone-ret5"])
        self.assertEqual(self.keep("trained_models", "trained_model_id"), ["m5"])
        self.assertEqual(self.keep("predictions", "prediction_id"), ["p5"])
        self.assertEqual(self.keep("model_evaluations", "evaluation_id"), ["e5"])
        self.assertEqual(self.keep("signals", "signal_id"), ["s5a", "s5b"])
        self.assertEqual(self.keep("outcome_measurements", "subject_id || '/' || horizon"), ["p5/1d"])
        self.assertEqual(self.keep("error_attributions", "subject_id"), ["p5"])
        self.assertEqual(self.keep("experiments", "experiment_id"), ["exp-ordinary"])
        self.assertEqual(self.keep("autoresearch_window_usage", "usage_id"), ["u2"])
        self.assertEqual(self.keep("signal_contributions", "signal_id"), ["s5a"])
        self.assertEqual(self.keep("outcome_aggregates", "aggregate_id"), ["agg-all", "agg-m5"])

    def test_review_f2_a_signal_derived_from_a_protected_model_is_excluded(self):
        self.assertNotIn("s5c", self.keep("signals", "signal_id"))

    def test_review_f3_signal_evaluation_ids_are_not_model_evaluation_ids(self):
        columns = {"signal_evaluations": {"evaluation_id", "cohort_kind", "cohort_value", "horizon"},
                   "model_evaluations": {"evaluation_id", "trained_model_id"},
                   "trained_models": {"trained_model_id", "label_name"}}
        columns_of = lambda table: columns.get(table, set())                       # noqa: E731
        self.assertNotIn("model_evaluations", pc.exclusion_predicate("signal_evaluations", columns_of))
        self.assertIn("model_evaluations", pc.exclusion_predicate(
            "model_baseline_comparisons", lambda t: columns.get(t, {"evaluation_id"})))

    def test_a_protected_table_is_never_read(self):
        self.assertTrue(pc.protected_table("autoresearch_protected_windows"))
        self.assertEqual(pc.exclusion_predicate("autoresearch_protected_windows", lambda t: {"window_key"}), "1=0")
        self.assertFalse(pc.protected_table("research_labels"))

    def test_an_absent_table_gets_a_neutral_predicate(self):
        self.assertEqual(pc.exclusion_predicate("no_such_table", lambda t: set()), "1=1")

    def test_the_constants_match_the_m04_reports(self):
        import scripts.model_monitoring_report as mmr
        self.assertEqual(set(pc.EXCLUDED_WINDOWS), set(vcr.EXCLUDED_WINDOWS))
        self.assertEqual(set(pc.EXCLUDED_FEATURES), set(vcr.EXCLUDED_FEATURES) | set(mmr.EXCLUDED_FEATURES))
        self.assertEqual(set(pc.EXCLUDED_LABEL_PREFIXES), set(mmr.EXCLUDED_LABEL_PREFIXES))


class TestDataHealthReport(Fixture):
    def test_no_protected_id_is_counted_or_printed(self):
        report = dhr.build_report(self.ro(), "published_copy.db")
        self.assertEqual(report["report_version"], "data-health-v3")   # M06 (B): rule v2
        self.assertEqual(report["protected_exclusion"], pc.PROTECTED_CONTENT_VERSION)
        self.assertNoProtected(report)
        self.assertNoProtected(dhr.to_markdown(report))
        orphans = report["sections"]["orphans"]
        self.assertEqual(orphans["label->observation"]["rows"], 1)
        self.assertEqual(orphans["label->observation"]["sample"], ["obs-gone-d5"])
        self.assertEqual(orphans["feature->observation"]["sample"], ["obs-gone-ret5"])
        self.assertEqual(orphans["prediction->observation"]["sample"], ["obs-gone-p5"])
        self.assertEqual(report["sections"]["pending_outcomes"]["pending"], 1)
        self.assertEqual(report["sections"]["unknown_attributions"]["unknown"], 1)

    def test_unique_index_readiness_excludes_protected_duplicates(self):
        report = dhr.build_report(self.ro(), "published_copy.db")
        indexes = {i["name"]: i for i in report["sections"]["unique_index_readiness"]["indexes"]}
        signals = indexes["uq_signals_identity_hash"]
        self.assertEqual((signals["duplicate_groups"], signals["duplicate_rows"]), (1, 2))
        self.assertEqual(signals["examples"], [["hash-ok", "2"]])
        self.assertEqual(indexes["uq_predictions_current_model_observation"].get("duplicate_groups", 0), 0)

    def test_the_file_is_byte_identical_after_main(self):
        before = sha(self.db)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = dhr.main(["--db", self.db, "--out", os.path.join(self.folder, "out")])
        self.assertIn(code, (0, 1))
        self.assertEqual(sha(self.db), before)
        for name in os.listdir(os.path.join(self.folder, "out")):
            with open(os.path.join(self.folder, "out", name), encoding="utf-8") as handle:
                self.assertNoProtected(handle.read())


class TestUniqueIndexMigrationUnchanged(Fixture):
    def test_without_extra_where_the_migration_count_is_unchanged(self):
        conn = self.ro()
        spec = uim.UNIQUE_INDEXES[0]
        self.assertEqual(uim.duplicate_count(conn, spec)["groups"], 2)       # what the migration sees: all rows
        narrowed = uim.duplicate_count(conn, spec, extra_where=pc.exclusion_predicate(
            "signals", pc.sqlite_columns_of(conn)))
        self.assertEqual(narrowed["groups"], 1)


class TestVersionComparisonReport(Fixture):
    def test_sections_exclude_protected_rows(self):
        conn = self.ro()
        self.assertEqual(vcr.REPORT_VERSION, "version-comparison-v4")   # M06 (B): rule v2; M08 (O-M07-4): v4
        identity = vcr.signal_identity(conn)
        self.assertEqual(sum(identity["by_identity_version"].values()), 2)
        contract = vcr.evaluation_contract(conn)
        self.assertEqual(sum(contract["by_contract"].values()), 1)
        reuse = vcr.window_reuse(conn)
        self.assertEqual([w["window"] for w in reuse["windows"]], ["2026-03-01..2026-04-01"])
        self.assertEqual(sum(vcr.outcomes(conn)["rows_by_version"].values()), 1)
        self.assertEqual(sum(vcr.attribution(conn)["primaries_by_version"].values()), 1)
        report = vcr.build_report(conn)
        self.assertNoProtected(report)
        self.assertNoProtected(vcr.to_markdown(report))

    def test_load_outcomes_exclusion_is_optional_and_additive(self):
        from src.memory.experience import load_outcomes
        conn = self.ro()
        everything = load_outcomes(conn, exclude_horizons=vcr.EXCLUDED_WINDOWS)
        self.assertEqual(sorted(o["subject_id"] for o in everything), ["p20", "p5", "s20"])
        kept = load_outcomes(conn, exclude_horizons=vcr.EXCLUDED_WINDOWS,
                             exclude_sql=vcr._keep(conn, "outcome_measurements"))
        self.assertEqual([o["subject_id"] for o in kept], ["p5"])


class TestDuplicateAudit(Fixture):
    def test_an_experiment_named_protected_is_never_read(self):
        self.assertIn("COALESCE(name, '') NOT LIKE '%protected%'", adc.PROTECTED_EXPERIMENT_SQL)
        report = adc.audit(self.ro())
        self.assertNoProtected(report)


if __name__ == "__main__":
    unittest.main()
