"""
tests/modeling/test_v4_baseline.py
-------------------------------------------------
Corrected V4 baseline: feature-eligibility manifest, protected-predictor
isolation, provenance/point-in-time gates, reuse of the first baseline's
temporal machinery, the copied-feature audit, reproducibility, and the
runner's safety gates. All data is synthetic; no real database is opened.
"""

import gzip
import hashlib
import io
import json
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.modeling import first_baseline as fb  # noqa: E402
from src.modeling import v4_baseline as v4  # noqa: E402
from src.modeling import v4_feature_audit as audit  # noqa: E402

UTC = timezone.utc
ALL_T7_FEATURES = sorted(m["feature"] for m in v4.MANIFEST)
TYPES = ["earnings", "acquisition", "litigation", "partnership"]

SCHEMA = """
CREATE TABLE research_observations (observation_id TEXT PRIMARY KEY, event_id TEXT, instrument_id TEXT,
    information_cutoff TEXT);
CREATE TABLE research_labels (observation_id TEXT, name TEXT, value_json TEXT, measured_at TEXT,
    window_name TEXT, label_version TEXT, calculation TEXT);
CREATE TABLE research_features (observation_id TEXT, qualified_name TEXT, value_json TEXT);
CREATE TABLE remediation_label_provenance (observation_id TEXT, label_definition TEXT, window_name TEXT,
    eligible INTEGER, exclusion_reason TEXT, instrument_outcome_available_at TEXT,
    benchmark_outcome_available_at TEXT);
CREATE TABLE remediation_feature_provenance (observation_id TEXT, qualified_name TEXT, status TEXT,
    latest_input_close_available_at TEXT);
CREATE TABLE canonical_event_reports (canonical_event_id TEXT, report_id TEXT);
CREATE TABLE article_event_links (article_id TEXT, event_id TEXT);
"""


def weekdays(start, end):
    d = start
    while d < end:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def build_v4(conn, seed=5, signal=False):
    """A V4-shaped DB: after-close cutoffs Jul 6 - Sep 1, every manifest feature present."""
    conn.executescript(SCHEMA)
    rng = random.Random(seed)
    k = 0
    for day in weekdays(datetime(2026, 7, 6, tzinfo=UTC), datetime(2026, 9, 2, tzinfo=UTC)):
        for inst in range(14):
            if rng.random() < 0.4:
                continue
            k += 1
            oid, eid = f"obs-{k:04d}", f"ce-{k:04d}"
            cutoff = day.replace(hour=22)
            resolved = cutoff + timedelta(days=2)
            momentum = rng.gauss(0, 0.03)
            label = (momentum + rng.gauss(0, 0.01)) if signal else rng.gauss(0, 0.02)
            conn.execute("INSERT INTO research_observations VALUES (?,?,?,?)",
                         (oid, eid, f"us_and_intl-s{inst}", cutoff.isoformat()))
            conn.execute("INSERT INTO research_labels VALUES (?,?,?,?,?,?,?)",
                         (oid, v4.TARGET_LABEL, json.dumps(round(label, 6)), resolved.isoformat(), "d1",
                          v4.TARGET_VERSION, ""))
            conn.execute("INSERT INTO remediation_label_provenance VALUES (?,?,?,?,?,?,?)",
                         (oid, v4.TARGET_VERSION, "d1", 1, "", resolved.isoformat(), resolved.isoformat()))
            for name in ALL_T7_FEATURES:
                if name == v4.CATEGORICAL_FEATURE:
                    value = TYPES[k % 4]
                elif name == "market.return_1d":
                    value = momentum
                elif name in v4.NUMERIC_FEATURES:
                    value = rng.uniform(0.5, 5.0) if name in v4.LOG1P_FEATURES else rng.gauss(0, 1)
                elif name == v4.PROTECTED_FEATURE:
                    value = label * 1000          # planted: would be a perfect leak
                else:
                    value = 0.0
                conn.execute("INSERT INTO research_features VALUES (?,?,?)", (oid, name, json.dumps(value)))
                manifest = {m["feature"]: m for m in v4.MANIFEST}[name]
                status = ("recomputed_td29" if name in v4.RECOMPUTED_INCLUDED
                          else "withheld_protected_d20" if name == v4.PROTECTED_FEATURE
                          else manifest["provenance"])
                latest = (cutoff - timedelta(hours=2)).isoformat() if name in v4.RECOMPUTED_INCLUDED else None
                conn.execute("INSERT INTO remediation_feature_provenance VALUES (?,?,?,?)",
                             (oid, name, status, latest))
            conn.execute("INSERT INTO canonical_event_reports VALUES (?,?)", (eid, f"evt-{k:04d}"))
            conn.execute("INSERT INTO article_event_links VALUES (?,?)", (f"art-{k:04d}", f"evt-{k:04d}"))
    conn.commit()
    return k


class SqlTrace:
    """Records every statement (with bound values expanded) that reaches SQLite."""

    def __init__(self, conn):
        self.statements = []
        conn.set_trace_callback(self.statements.append)


class TestManifest(unittest.TestCase):
    def test_static_guards_pass(self):
        self.assertEqual(v4.manifest_problems(), [])

    def test_protected_and_defective_features_are_excluded(self):
        decisions = {m["feature"]: m["decision"] for m in v4.MANIFEST}
        self.assertEqual(decisions[v4.PROTECTED_FEATURE], "exclude")
        self.assertEqual(decisions["event.novelty_365d"], "exclude")
        for m in v4.MANIFEST:
            if m["provenance"] == "copied_known_defect":
                self.assertEqual(m["decision"], "exclude", m["feature"])
        self.assertNotIn(v4.PROTECTED_FEATURE, v4.INCLUDED)

    def test_every_manifest_entry_documents_its_validation(self):
        for m in v4.MANIFEST:
            for key in ("feature", "provenance", "decision", "reason", "pit_validation"):
                self.assertTrue(m.get(key), (m, key))

    def test_reuses_the_first_baseline_methodology(self):
        self.assertEqual(fb.LOGISTIC_HYPERPARAMETERS["l2"], 0.1)
        self.assertEqual(fb.FINAL_HOLDOUT_START, datetime(2026, 8, 17, tzinfo=UTC))
        self.assertEqual(fb.FIRST_TEST_START, datetime(2026, 7, 27, tzinfo=UTC))
        self.assertEqual((fb.EMBARGO_DAYS, fb.MIN_TRAIN_ROWS, fb.BOOTSTRAP_SEED), (1.0, 100, 20261110))


class TestLoadGates(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        build_v4(self.conn)

    def test_loads_and_counts(self):
        observations, info = v4.load(self.conn)
        self.assertEqual(info["eligible"], len([o for o in observations if not o.exclusion]))
        self.assertEqual(info["target_versions"], [v4.TARGET_VERSION])

    def test_protected_predictor_values_are_never_selected(self):
        trace = SqlTrace(self.conn)
        observations, _ = v4.load(self.conn)
        self.assertFalse([s for s in trace.statements if v4.PROTECTED_FEATURE in s])
        for o in observations:
            self.assertNotIn(v4.PROTECTED_FEATURE, o.numeric)

    def test_unreviewed_feature_fails_closed(self):
        self.conn.execute("INSERT INTO research_features VALUES ('obs-0001','news.brand_new','1')")
        with self.assertRaises(ValueError):
            v4.load(self.conn)

    def test_a_second_label_version_fails_closed(self):
        self.conn.execute("UPDATE research_labels SET label_version='v1' WHERE observation_id='obs-0001'")
        with self.assertRaises(ValueError):
            v4.load(self.conn)

    def test_post_cutoff_feature_input_fails_closed(self):
        self.conn.execute("UPDATE remediation_feature_provenance SET latest_input_close_available_at="
                          "'2027-01-01T00:00:00+00:00' WHERE observation_id='obs-0002' "
                          "AND qualified_name='market.return_1d'")
        with self.assertRaises(AssertionError):
            v4.load(self.conn)

    def test_wrong_provenance_status_fails_closed(self):
        self.conn.execute("UPDATE remediation_feature_provenance SET status='copied_known_defect' "
                          "WHERE observation_id='obs-0003' AND qualified_name='sentiment.mean_7d'")
        with self.assertRaises(AssertionError):
            v4.load(self.conn)

    def test_ineligible_label_is_excluded_with_its_reason(self):
        self.conn.execute("UPDATE remediation_label_provenance SET eligible=0, exclusion_reason='crypto: x' "
                          "WHERE observation_id='obs-0004'")
        observations, _ = v4.load(self.conn)
        target = [o for o in observations if o.observation_id == "obs-0004"][0]
        self.assertEqual(target.exclusion, "label: crypto: x")

    def test_missing_value_is_excluded_never_zeroed(self):
        self.conn.execute("UPDATE research_features SET value_json=NULL WHERE observation_id='obs-0005' "
                          "AND qualified_name='technical.rsi_14'")
        observations, _ = v4.load(self.conn)
        target = [o for o in observations if o.observation_id == "obs-0005"][0]
        self.assertIn("technical.rsi_14", target.exclusion)
        self.assertIsNone(target.numeric["technical.rsi_14"])

    def test_label_resolution_is_the_per_row_outcome_publication(self):
        observations, _ = v4.load(self.conn)
        o = [o for o in observations if not o.exclusion][0]
        self.assertEqual(o.label_resolved_at, o.cutoff + timedelta(days=2))

    def test_misaligned_label_legs_are_excluded(self):
        self.conn.execute("UPDATE remediation_label_provenance SET benchmark_outcome_available_at="
                          "'2030-01-01T00:00:00+00:00' WHERE observation_id='obs-0006'")
        observations, _ = v4.load(self.conn)
        self.assertEqual([o for o in observations if o.observation_id == "obs-0006"][0].exclusion,
                         "label legs resolve at different times")


class TestRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = sqlite3.connect(":memory:")
        build_v4(cls.conn)
        cls.result = v4.run(cls.conn)

    def test_every_fold_verifies_and_is_temporally_clean(self):
        for f in self.result["folds"]:
            self.assertEqual(f["verification_problems"], [])
            if f["train_rows"]:
                self.assertLessEqual(f["latest_train_label_resolution"], f["test_window"][0])

    def test_reproducible_digest(self):
        self.assertEqual(v4.run(self.conn)["result_digest"], self.result["result_digest"])

    def test_planted_protected_leak_does_not_reach_the_model(self):
        for f in self.result["folds"]:
            self.assertNotIn(v4.PROTECTED_FEATURE, f.get("encoder_columns", []))
        self.assertLess(self.result["all_out_of_sample"]["model"]["roc_auc"], 0.75)

    def test_noise_shows_no_advantage_and_signal_is_detected(self):
        auc = self.result["all_out_of_sample"]["model"]["roc_auc"]
        self.assertTrue(0.35 < auc < 0.65, auc)
        conn = sqlite3.connect(":memory:")
        build_v4(conn, signal=True)
        signal = v4.run(conn)
        self.assertGreater(signal["all_out_of_sample"]["model"]["roc_auc"], 0.8)

    def test_model_and_benchmark_score_identical_rows(self):
        for block in ("development", "final_holdout", "all_out_of_sample"):
            c = self.result[block]
            self.assertEqual(c["model"]["n"], c["baseline"]["n"])

    def test_preprocessing_is_fitted_on_training_rows_only(self):
        observations, _ = v4.load(self.conn)
        fold = [f for f in fb.build_folds(observations) if not f.skipped_reason][0]
        first = v4.fit_fold(fold)
        for o in fold.test:
            o.numeric["market.return_1d"] = 1e9
            o.event_type = "never_seen_in_training"
        second = v4.fit_fold(fold)
        self.assertEqual(first["model"], second["model"])
        self.assertEqual(first["encoder"], second["encoder"])
        row = second["encoder"].transform(fold.test[0])
        other = second["encoder"].columns.index(f"{v4.CATEGORICAL_FEATURE}={fb.OTHER_CATEGORY}")
        self.assertEqual(row[other], 1.0)

    def test_volume_levels_are_log_transformed(self):
        encoder = v4.Encoder(numeric=("liquidity.baseline_mean_volume", "market.return_1d"), categories=())
        o = fb.Observation("x", "e", "i", datetime(2026, 8, 1, tzinfo=UTC), 0.1, None, "earnings",
                           numeric={"liquidity.baseline_mean_volume": 1e6, "market.return_1d": 0.01})
        row = encoder.transform(o)
        self.assertAlmostEqual(row[0], __import__("math").log1p(1e6))
        self.assertEqual(row[1], 0.01)


class TestCopiedFeatureAudit(unittest.TestCase):
    """The audit re-performs copied features from canonical events and archived articles."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.archive = os.path.join(self.dir, "archives")
        os.makedirs(self.archive)
        cut = datetime(2026, 8, 4, 22, tzinfo=UTC)
        records = [
            {"article_id": "a1", "published_at": (cut - timedelta(days=1)).isoformat(), "source": "S1",
             "sentiment": json.dumps({"score": 0.5}), "collected_at": (cut + timedelta(days=3)).isoformat()},
            {"article_id": "a2", "published_at": (cut - timedelta(hours=1)).isoformat(), "source": "S2",
             "sentiment": json.dumps({"score": -0.5}), "collected_at": (cut - timedelta(minutes=30)).isoformat()},
            {"article_id": "a3", "published_at": (cut + timedelta(hours=1)).isoformat(), "source": "S3",
             "sentiment": json.dumps({"score": 1.0}), "collected_at": (cut + timedelta(hours=2)).isoformat()},
            {"article_id": "a1", "published_at": (cut - timedelta(days=9)).isoformat(), "source": "DUP",
             "sentiment": json.dumps({"score": 9.0}), "collected_at": cut.isoformat()},   # later duplicate loses
        ]
        path = os.path.join(self.archive, "articles_2026-08.jsonl.gz")
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            for r in records:
                handle.write(json.dumps(r) + "\n")
        with open(path, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        self.manifest = os.path.join(self.dir, "manifest.json")
        with open(self.manifest, "w") as handle:
            json.dump({"authoritative_sources": {"article_archive": {"sha256_by_file":
                                                                     {"articles_2026-08.jsonl.gz": digest}}}}, handle)
        c = sqlite3.connect(":memory:")
        c.executescript("""
            CREATE TABLE research_observations (observation_id TEXT, event_id TEXT, instrument_id TEXT,
                information_cutoff TEXT);
            CREATE TABLE research_features (observation_id TEXT, qualified_name TEXT, value_json TEXT);
            CREATE TABLE canonical_events (canonical_event_id TEXT, event_type TEXT, first_reported_at TEXT);
            CREATE TABLE canonical_event_participants (canonical_event_id TEXT, entity_id TEXT, role TEXT);
            CREATE TABLE companies (company_id TEXT); CREATE TABLE securities (security_id TEXT, company_id TEXT);
            CREATE TABLE instruments (instrument_id TEXT, security_id TEXT);
            CREATE TABLE events (event_id TEXT, event_type TEXT, publication_time TEXT);
            CREATE TABLE canonical_event_reports (canonical_event_id TEXT, report_id TEXT);
            CREATE TABLE article_entities (article_id TEXT, entity_type TEXT, entity_id TEXT);
            CREATE TABLE articles (article_id TEXT, published_at TEXT, source TEXT, sentiment TEXT);
        """)
        c.execute("INSERT INTO companies VALUES ('co1')")
        c.execute("INSERT INTO securities VALUES ('se1','co1')")
        c.execute("INSERT INTO instruments VALUES ('us_and_intl-x','se1')")
        for i, (ts, et) in enumerate([(cut, "earnings"), (cut, "acquisition"),
                                      (cut - timedelta(days=3), "earnings"), (cut - timedelta(days=20), "earnings")]):
            c.execute("INSERT INTO canonical_events VALUES (?,?,?)", (f"ce{i}", et, ts.isoformat()))
            c.execute("INSERT INTO canonical_event_participants VALUES (?,?,?)", (f"ce{i}", "co1", "primary"))
            c.execute("INSERT INTO canonical_event_reports VALUES (?,?)", (f"ce{i}", f"r{i}"))
            c.execute("INSERT INTO events VALUES (?,?,?)", (f"r{i}", et, ts.isoformat()))
        for aid in ("a1", "a2", "a3"):
            c.execute("INSERT INTO article_entities VALUES (?,?,?)", (aid, "company", "co1"))
        # Two observations, same instrument and instant, different types.
        for oid, eid, et, novelty in (("o-earn", "ce0", "earnings", 0.25), ("o-acq", "ce1", "acquisition", 0.5)):
            c.execute("INSERT INTO research_observations VALUES (?,?,?,?)", (oid, eid, "us_and_intl-x", cut.isoformat()))
            values = {"event.count_7d": 3, "event.count_30d": 4, "event.novelty_365d": novelty,
                      "event.event_type": et, "news.article_count_7d": 2, "news.source_diversity_7d": 1.0,
                      "sentiment.mean_7d": 0.0, "sentiment.dispersion_7d": 0.707107}
            for name, value in values.items():
                c.execute("INSERT INTO research_features VALUES (?,?,?)", (oid, name, json.dumps(value)))
        self.conn = c

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_correct_values_re_perform(self):
        r = audit.audit(self.conn, self.archive, self.manifest)
        self.assertTrue(r["archive"]["ok"])
        for name in ("event.count_7d", "event.count_30d", "news.article_count_7d", "news.source_diversity_7d",
                     "sentiment.mean_7d", "sentiment.dispersion_7d", "event.event_type"):
            self.assertEqual(r["features"][name]["mismatch"], 0, (name, r["features"][name]))

    def test_post_cutoff_article_is_not_counted_and_first_duplicate_wins(self):
        r = audit.audit(self.conn, self.archive, self.manifest)
        self.assertEqual(r["features"]["news.article_count_7d"]["match"], 2)

    def test_the_novelty_cache_collision_is_detected(self):
        # The acquisition observation received the earnings sibling's value.
        self.conn.execute("UPDATE research_features SET value_json='0.25' WHERE observation_id='o-acq' "
                          "AND qualified_name='event.novelty_365d'")
        r = audit.audit(self.conn, self.archive, self.manifest)
        self.assertEqual(r["features"]["event.novelty_365d"]["mismatch"], 1)
        self.assertFalse(r["ok"])

    def test_backfilled_articles_are_measured(self):
        r = audit.audit(self.conn, self.archive, self.manifest)
        self.assertEqual(r["window_articles"], 4)                    # 2 articles x 2 observations
        self.assertEqual(r["window_articles_collected_after_cutoff"], 2)

    def test_archive_digest_mismatch_fails(self):
        with gzip.open(os.path.join(self.archive, "articles_2026-08.jsonl.gz"), "at", encoding="utf-8") as h:
            h.write(json.dumps({"article_id": "zz"}) + "\n")
        r = audit.audit(self.conn, self.archive, self.manifest)
        self.assertFalse(r["archive"]["ok"])
        self.assertFalse(r["ok"])

    def test_tampered_sentiment_is_a_mismatch(self):
        self.conn.execute("UPDATE research_features SET value_json='0.9' WHERE qualified_name='sentiment.mean_7d'")
        r = audit.audit(self.conn, self.archive, self.manifest)
        self.assertEqual(r["features"]["sentiment.mean_7d"]["mismatch"], 2)

    def test_audit_imports_no_feature_code(self):
        import ast
        path = os.path.join(os.path.dirname(__file__), "..", "..", "src", "modeling", "v4_feature_audit.py")
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        modules |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        self.assertFalse([m for m in modules if m and m.startswith("src")], modules)


class TestRunnerGates(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "v4_synthetic.db")
        conn = sqlite3.connect(self.db)
        build_v4(conn)
        conn.execute("CREATE TABLE remediation_run (key TEXT, value TEXT)")
        conn.commit()
        conn.close()
        self.hash = fb.sha256_file(self.db)
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
        import run_v4_baseline
        self.script = run_v4_baseline
        self.ok_audit = {"archive": {"ok": True}, "features": {m["feature"]: {"rows": 1, "match": 1, "mismatch": 0}
                                                               for m in v4.MANIFEST},
                         "window_articles": 0, "window_articles_collected_after_cutoff": 0, "ok": True}

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_main(self, *argv, audit_result=None):
        # M03 (Phase 0, intended M02 contract change): `--manifest` is required
        # (no default under docs/recovery/). A disposable path is named; the
        # audit that would read it is mocked below, so nothing is read.
        if "--manifest" not in argv:
            argv = (*argv, "--manifest", os.path.join(self.dir, "t6a_manifest.json"))
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["run_v4_baseline.py", *argv]), redirect_stdout(out), \
                mock.patch.object(audit, "audit", return_value=audit_result or self.ok_audit):
            code = self.script.main()
        return code, out.getvalue()

    def test_wrong_hash_is_refused(self):
        code, text = self.run_main("--db", self.db, "--skip-verifier")
        self.assertEqual(code, 1)
        self.assertIn("REFUSED", text)

    def test_failed_audit_is_refused(self):
        bad = json.loads(json.dumps(self.ok_audit))
        bad["features"]["sentiment.mean_7d"]["mismatch"] = 1
        code, text = self.run_main("--db", self.db, "--skip-verifier", "--expected-sha256", self.hash,
                                   audit_result=bad)
        self.assertEqual(code, 1)

    def test_failed_verifier_is_refused(self):
        with mock.patch.object(self.script.verifier, "verify",
                               return_value={"status": "FAIL", "checks": [{}], "fail_count": 1}):
            # M03 (Phase 0): `--source-t7` is required unless --skip-verifier
            # (M02); the verifier is mocked, so the disposable path is not read.
            code, text = self.run_main("--db", self.db, "--expected-sha256", self.hash,
                                       "--source-t7", os.path.join(self.dir, "t7.db"))
        self.assertEqual(code, 1)

    def test_successful_run_leaves_the_db_identical_and_never_overwrites(self):
        out = os.path.join(self.dir, "result.json")
        code, text = self.run_main("--db", self.db, "--skip-verifier", "--expected-sha256", self.hash, "--out", out)
        self.assertEqual(code, 0, text)
        self.assertEqual(fb.sha256_file(self.db), self.hash)
        with open(out, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["input"]["sha256"], self.hash)
        code, text = self.run_main("--db", self.db, "--skip-verifier", "--expected-sha256", self.hash, "--out", out)
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
