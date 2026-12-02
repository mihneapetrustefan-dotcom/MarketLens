"""
tests/safety/test_m06_missing_refs.py
---------------------------------------
M06 (D, owner decision O-M05-1b): `scripts/diagnose_missing_canonical_refs.py`
classifies every canonical-event id that observations, event studies and
signals reference but `canonical_events` lacks -- (c) alias or identity,
(b) canonical id removed by a fusion re-run, (a) legacy report scheme,
(d) unclassifiable -- read-only, through the M02 guard, with protection
rule v2 in the SQL.

Synthetic databases only (one per category, a mostly-absent one); the file is
byte-identical after a run; the guard refuses protected or missing paths.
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
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

import scripts.diagnose_missing_canonical_refs as dmr  # noqa: E402
from src.data_access.canonical_identity_schema import initialize_canonical_identity_schema  # noqa: E402
from src.data_access.event_repository import initialize_event_schema  # noqa: E402
from src.data_access.fusion_schema import initialize_fusion_schema  # noqa: E402
from src.data_access.impact_schema import initialize_impact_schema  # noqa: E402
from src.data_access.research_schema import initialize_research_schema  # noqa: E402
from src.data_access.signal_schema import initialize_signal_schema  # noqa: E402
from tests.safety.test_m05_protected_content import _fill  # noqa: E402

PRESENT = "ce-" + "1" * 16
ALIASED = "ce-" + "a" * 16
FUSED_AWAY = "ce-" + "b" * 16
UNTRACED = "cev-" + "c" * 16
LEGACY_KEPT = "evt-" + "d" * 16
LEGACY_GONE = "evt-" + "e" * 20
OTHER = "event-42"


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def schema(conn):
    for init in (initialize_research_schema, initialize_impact_schema, initialize_signal_schema,
                 initialize_fusion_schema, initialize_canonical_identity_schema, initialize_event_schema):
        init(conn)


def observation(conn, oid, event_id, created, label_version="v1"):
    _fill(conn, "research_observations", {"observation_id": oid, "event_id": event_id, "instrument_id": "i",
                                          "observation_created_at": created, "label_version": label_version})


def build(path, protected_rows=True):
    conn = sqlite3.connect(path)
    schema(conn)
    _fill(conn, "canonical_events", {"canonical_event_id": PRESENT, "event_type": "x", "category": "x",
                                     "lifecycle_state": "x", "corroboration_state": "x"})
    _fill(conn, "canonical_event_aliases", {"transition_id": "t1", "old_canonical_event_id": ALIASED,
                                            "new_canonical_event_id": PRESENT, "recorded_at": "2026-01-01"})
    _fill(conn, "fusion_decisions", {"decision_id": "fd-1", "report_id": "r1", "canonical_event_id": FUSED_AWAY,
                                     "state": "merged"})
    _fill(conn, "events", {"event_id": LEGACY_KEPT})
    for i, (event_id, created) in enumerate(((PRESENT, "2026-01-01"), (ALIASED, "2026-01-02"),
                                             (FUSED_AWAY, "2026-01-03"), (FUSED_AWAY, "2026-01-05"),
                                             (UNTRACED, "2026-01-04"), (LEGACY_KEPT, "2026-01-06"),
                                             (LEGACY_GONE, "2026-01-07"), (OTHER, "2026-01-08"))):
        observation(conn, f"obs-{i}", event_id, created)
        _fill(conn, "event_studies", {"study_id": f"st-{i}", "event_id": event_id, "instrument_id": f"i{i}",
                                      "computed_at": created})
    _fill(conn, "signals", {"signal_id": "s-null", "event_id": None, "expected_return_horizon_days": 5,
                            "created_at": "2026-02-01"})
    _fill(conn, "signals", {"signal_id": "s-1", "event_id": FUSED_AWAY, "expected_return_horizon_days": 5,
                            "created_at": "2026-02-01"})
    _fill(conn, "signals", {"signal_id": "s-2", "event_id": PRESENT, "expected_return_horizon_days": 5,
                            "created_at": "2026-02-02"})
    if protected_rows:
        # dangling rows that protection rule v2 excludes: counted only, never classified or listed
        _fill(conn, "signals", {"signal_id": "s-protected", "event_id": "ce-" + "f" * 16,
                                "expected_return_horizon_days": 20, "created_at": "2026-02-03"})
        observation(conn, "obs-anchor", "ce-" + "9" * 16, "2026-02-04", label_version="anchor-v2")
    conn.commit()
    conn.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m06_missing_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.db = os.path.join(self.folder, "published_copy.db")
        self.out = os.path.join(self.folder, "reports")

    def report(self):
        conn = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        try:
            return dmr.build_report(conn, "published_copy.db")
        finally:
            conn.close()

    def run_main(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            try:
                code = dmr.main(argv)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, buffer.getvalue()


class TestClassification(Case):
    def setUp(self):
        super().setUp()
        build(self.db)

    def test_each_category_on_the_observation_relation(self):
        result = self.report()["relations"]["observation->canonical_event"]
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["null_references"], 0)
        self.assertEqual(self.report()["relations"]["signal->canonical_event"]["null_references"], 1)
        self.assertEqual(result["dangling_rows"], 7)
        self.assertEqual(result["distinct_missing_ids"], 6)
        cats = result["categories"]
        self.assertEqual(cats["c_alias_or_identity"]["sample_ids"], [ALIASED])
        self.assertEqual(cats["b_canonical_removed_by_fusion"]["sample_ids"], [FUSED_AWAY])
        self.assertEqual(cats["b_canonical_removed_by_fusion"]["rows"], 2)
        self.assertEqual(cats["b_canonical_removed_by_fusion"]["created_at_range"], ["2026-01-03", "2026-01-05"])
        self.assertEqual(cats["a_legacy_scheme"]["sample_ids"], [LEGACY_KEPT, LEGACY_GONE])
        self.assertEqual(cats["a_legacy_scheme"]["ids_by_reason"],
                         {"report not in events": 1, "report still in events": 1})
        self.assertEqual(sorted(cats["d_unclassifiable"]["sample_ids"]), sorted([UNTRACED, OTHER]))
        self.assertEqual(cats["d_unclassifiable"]["ids_by_reason"],
                         {"canonical scheme, no trace": 1, "other id scheme": 1})

    def test_protected_rows_are_counted_never_listed(self):
        report = self.report()
        self.assertEqual(report["protected_exclusion"], "protected-content-exclusion-v2")
        self.assertEqual(report["relations"]["observation->canonical_event"]["excluded_by_protection_rule_rows"], 1)
        self.assertEqual(report["relations"]["signal->canonical_event"]["excluded_by_protection_rule_rows"], 1)
        text = json.dumps(report)
        for marker in ("ce-" + "f" * 16, "ce-" + "9" * 16, "s-protected", "obs-anchor"):
            self.assertNotIn(marker, text)

    def test_other_relations_and_cross_relation_counts(self):
        report = self.report()
        self.assertEqual(report["relations"]["event_study->canonical_event"]["distinct_missing_ids"], 6)
        signals = report["relations"]["signal->canonical_event"]
        self.assertEqual((signals["dangling_rows"], signals["distinct_missing_ids"]), (1, 1))
        self.assertEqual(report["distinct_missing_ids_all_relations"], 6)
        self.assertEqual(report["shared_missing_ids"]["observation->canonical_event & signal->canonical_event"], 1)

    def test_sample_is_capped(self):
        with mock.patch.object(dmr, "MAX_SAMPLE_IDS", 1):
            cats = self.report()["relations"]["observation->canonical_event"]["categories"]
        self.assertEqual(len(cats["a_legacy_scheme"]["sample_ids"]), 1)
        self.assertEqual(cats["a_legacy_scheme"]["distinct_ids"], 2)

    def test_main_writes_two_files_and_leaves_the_database_byte_identical(self):
        before = sha(self.db)
        code, output = self.run_main(["--db", self.db, "--out", self.out])
        self.assertEqual(code, 0, output)
        self.assertEqual(sha(self.db), before)
        names = sorted(os.listdir(self.out))
        self.assertEqual([n.rsplit(".", 1)[1] for n in names], ["json", "md"])
        with open(os.path.join(self.out, names[1]), encoding="utf-8") as fh:
            self.assertIn("b_canonical_removed_by_fusion", fh.read())


class TestMostlyAbsent(Case):
    def test_missing_tables_are_reported_as_absent(self):
        conn = sqlite3.connect(self.db)
        initialize_research_schema(conn)
        observation(conn, "obs-1", "ce-" + "2" * 16, "2026-01-01")
        conn.commit()
        conn.close()
        report = self.report()
        self.assertEqual(report["relations"]["observation->canonical_event"],
                         {"status": "absent", "missing": ["canonical_events.canonical_event_id"]})
        self.assertEqual(report["relations"]["signal->canonical_event"]["status"], "absent")
        self.assertEqual(report["known_id_sets"], {"aliases": 0, "identity": 0, "fusion_decisions": 0,
                                                   "legacy_events": 0})

    def test_no_identity_tables_still_classifies(self):
        conn = sqlite3.connect(self.db)
        initialize_research_schema(conn)
        initialize_fusion_schema(conn)
        observation(conn, "obs-1", LEGACY_GONE, "2026-01-01")
        observation(conn, "obs-2", UNTRACED, "2026-01-02")
        conn.commit()
        conn.close()
        cats = self.report()["relations"]["observation->canonical_event"]["categories"]
        self.assertEqual(cats["a_legacy_scheme"]["distinct_ids"], 1)
        self.assertEqual(cats["d_unclassifiable"]["distinct_ids"], 1)


class TestGuard(Case):
    def test_db_and_out_are_required(self):
        self.assertEqual(self.run_main(["--out", self.out])[0], 2)
        self.assertEqual(self.run_main(["--db", self.db])[0], 2)

    def test_a_missing_database_is_refused_not_created(self):
        self.assertEqual(self.run_main(["--db", self.db, "--out", self.out])[0], 2)
        self.assertFalse(os.path.exists(self.db))

    def test_a_protected_name_is_refused_even_with_the_flag(self):
        protected = os.path.join(self.folder, "data", "marketlens.db")
        os.makedirs(os.path.dirname(protected))
        build(protected)
        before = sha(protected)
        with mock.patch.dict(os.environ, {"MARKETLENS_TEST_HERMETIC": "1"}):
            for extra in ([], ["--allow-protected-db"]):
                self.assertEqual(self.run_main(["--db", protected, "--out", self.out] + extra)[0], 2, extra)
        self.assertEqual(sha(protected), before)
        self.assertFalse(os.path.exists(self.out))

    def test_the_script_never_writes(self):
        with open(os.path.join(ROOT, "scripts", "diagnose_missing_canonical_refs.py"), encoding="utf-8") as fh:
            source = fh.read()
        import re
        self.assertIsNone(re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|CREATE)\b", source))
        self.assertIn("apply=False", source)
        self.assertIn("PRAGMA query_only = ON", source)


if __name__ == "__main__":
    unittest.main()
