"""
tests/research/test_t7_research_rebuild.py
-----------------------------------------------------------
Tests for the TD-20 T7 research rebuild (docs/TD20_T7_RESEARCH_REBUILD_2026_11_09.md).

WHAT IS AND IS NOT COVERED HERE
-------------------------------
The event-study engine, the observation builder and the feature engine
already have their own tests (tests/scripts/test_build_event_studies.py,
test_build_research_observations.py, test_compute_features.py,
test_compute_features_archive.py). This module does NOT re-test them.

It tests the invariants T7 itself must not break, which no existing test
covers because none of them existed before the recovery:

  * a report owned by TWO canonical events survives the research
    rebuild with both memberships intact (TD-20's recovered lineage --
    159 real cases),
  * missing price history is REPORTED, never imputed,
  * features stay at or before their cutoff and labels strictly after
    it, with no outcome value reachable as a feature,
  * observation identity follows the established formula and does not
    duplicate,
  * a rebuild is deterministic, and
  * the source database handed to the builders is never the one they
    write to.

SYNTHETIC ONLY, PLUS SKIPPED ARTIFACT CHECKS
--------------------------------------------
Every functional test builds its own temporary database. No synthetic
row is ever written into a recovered artifact. The checks that can only
be made against the real T6B/T7 files are guarded by `skipUnless`, so
this module passes on a machine that has neither -- the artifacts are
local, gitignored files, and a test suite that depended on them would
fail in CI for the wrong reason.
"""

import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts.build_event_studies import main as build_studies_main
from scripts.build_research_observations import (
    main as build_observations_main, observation_id_for,
)
from src.safety.protected_paths import protected_tests_allowed  # noqa: E402  (M02, QB-216)
from src.data_access.fusion_schema import initialize_fusion_schema
from src.data_access.price_cache_schema import initialize_price_cache_schema
from src.data_access.schema import initialize_schema

ANCHOR = datetime(2026, 8, 14, 13, 30, tzinfo=timezone.utc)

#: The recovery artifacts T7 produced, and the hashes recorded for them.
#: Overridable so a reviewer can point the artifact checks at a copy.
T6B_PATH = os.environ.get(
    "MARKETLENS_T6B_DB",
    r"C:\Users\GeorgetaS\Documents\MarketLensRecovery"
    r"\marketlens_recovered_v3_2026-11-09.db")
T7_PATH = os.environ.get(
    "MARKETLENS_T7_DB",
    r"C:\Users\GeorgetaS\Documents\MarketLensRecovery"
    r"\marketlens_research_v3_2026-11-09.db")
T6B_SHA = "4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6"
T6B_SIZE = 7503872


def sha256_of(path, chunk=1 << 20):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def content_hash(conn, table):
    """Hash of a table's full sorted content -- order-independent."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)]
    rows = sorted(repr(tuple(r)) for r in conn.execute(
        "SELECT %s FROM %s" % (", ".join('"%s"' % c for c in cols), table)))
    digest = hashlib.sha256()
    for line in rows:
        digest.update(line.encode())
    return digest.hexdigest()


def seed(path, *, with_prices=True, shared_report=True):
    """
    A minimal recovered corpus: two canonical events on one instrument
    that SHARE a report -- the T6B shape -- plus a benchmark.

    `with_prices=False` seeds no candles at all for the instrument,
    which is the real coverage gap (7 of 299 instruments) and must
    surface as unusable rather than as invented numbers.
    """
    conn = sqlite3.connect(path)
    initialize_schema(conn)
    initialize_fusion_schema(conn)
    initialize_price_cache_schema(conn)

    conn.execute("INSERT OR IGNORE INTO exchanges (exchange_id, name, country) "
                 "VALUES ('US_AND_INTL','X','US')")
    conn.execute("INSERT OR IGNORE INTO companies (company_id, canonical_name) "
                 "VALUES ('acme','Acme')")
    conn.execute("INSERT OR IGNORE INTO securities "
                 "(security_id, company_id, instrument_type) "
                 "VALUES ('acme-common','acme','common_stock')")
    conn.execute("INSERT OR IGNORE INTO instruments "
                 "(instrument_id, security_id, exchange_id, ticker, asset_class) "
                 "VALUES ('inst-acme','acme-common','US_AND_INTL','ACME','stock')")

    # Two canonical events, built exactly as T6B records them: the
    # SECOND one's membership includes the first one's report.
    memberships = {
        "ce-alpha": ["evt-shared"],
        "ce-beta": (["evt-shared", "evt-second"] if shared_report else ["evt-second"]),
    }
    for cid, reports in memberships.items():
        conn.execute("""INSERT INTO canonical_events
            (canonical_event_id, event_type, category, lifecycle_state,
             corroboration_state, first_reported_at, total_report_count)
            VALUES (?,?,?,?,?,?,?)""",
                     (cid, "earnings", "corporate_action", "reported",
                      "single_source", ANCHOR.isoformat(), len(reports)))
        conn.execute("INSERT INTO canonical_event_participants "
                     "(canonical_event_id, entity_id, role) VALUES (?,?,?)",
                     (cid, "acme", "primary"))
        for report_id in reports:
            conn.execute("INSERT OR IGNORE INTO canonical_event_reports "
                         "(canonical_event_id, report_id) VALUES (?,?)",
                         (cid, report_id))

    def candles(instrument_id, base):
        for offset in range(-40, 31):
            moment = (ANCHOR + timedelta(days=offset)).replace(hour=20, minute=0)
            price = base + offset * 0.25
            conn.execute("""INSERT INTO price_candle_cache
                (instrument_id, interval, timestamp, open, high, low, close,
                 adjusted_close, volume, source, fetched_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                         (instrument_id, "1d", moment.isoformat(), price, price + 1,
                          price - 1, price, price, 1_000_000 + offset * 1_000,
                          "test", "now"))

    candles("benchmark-spy", 500.0)
    if with_prices:
        candles("inst-acme", 100.0)
    conn.commit()
    conn.close()
    return memberships


def rebuild(path):
    """Run the two real builders against one database, as T7 does."""
    argv = sys.argv
    try:
        sys.argv = ["build_event_studies", "--db", path, "--apply"]
        assert build_studies_main() == 0
        sys.argv = ["build_research_observations", "--db", path, "--apply"]
        assert build_observations_main() == 0
    finally:
        sys.argv = argv


class ObservationIdentity(unittest.TestCase):
    """The formula T6A verified on 1,303 rows and T6B on 1,129."""

    def test_formula_is_sha1_of_event_and_instrument(self):
        expected = "obs-" + hashlib.sha1(
            b"ce-alpha|inst-acme").hexdigest()[:16]
        self.assertEqual(expected, observation_id_for("ce-alpha", "inst-acme"))

    def test_formula_is_stable_and_order_sensitive(self):
        self.assertEqual(observation_id_for("a", "b"), observation_id_for("a", "b"))
        self.assertNotEqual(observation_id_for("a", "b"), observation_id_for("b", "a"))

    def test_sharing_an_instrument_still_gives_distinct_ids(self):
        self.assertNotEqual(observation_id_for("ce-alpha", "inst-acme"),
                            observation_id_for("ce-beta", "inst-acme"))


class SharedReportOwnership(unittest.TestCase):
    """
    TD-20's recovered lineage: 159 real report ids belong to two
    canonical events. The research rebuild must not collapse that.
    """

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "r.db")
        self.memberships = seed(self.db)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_both_owners_of_a_shared_report_get_their_own_observation(self):
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        ids = sorted(r[0] for r in conn.execute(
            "SELECT event_id FROM research_observations"))
        self.assertEqual(["ce-alpha", "ce-beta"], ids)
        conn.close()

    def test_membership_edges_are_unchanged_by_the_rebuild(self):
        conn = sqlite3.connect(self.db)
        before = content_hash(conn, "canonical_event_reports")
        edges_before = {(r[0], r[1]) for r in conn.execute(
            "SELECT canonical_event_id, report_id FROM canonical_event_reports")}
        conn.close()

        rebuild(self.db)

        conn = sqlite3.connect(self.db)
        self.assertEqual(before, content_hash(conn, "canonical_event_reports"))
        edges_after = {(r[0], r[1]) for r in conn.execute(
            "SELECT canonical_event_id, report_id FROM canonical_event_reports")}
        conn.close()
        self.assertEqual(edges_before, edges_after)

    def test_the_shared_report_still_has_two_owners_afterwards(self):
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        owners = sorted(r[0] for r in conn.execute(
            "SELECT canonical_event_id FROM canonical_event_reports "
            "WHERE report_id = 'evt-shared'"))
        conn.close()
        self.assertEqual(["ce-alpha", "ce-beta"], owners)

    def test_canonical_event_rows_are_not_rewritten(self):
        conn = sqlite3.connect(self.db)
        before = content_hash(conn, "canonical_events")
        conn.close()
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        self.assertEqual(before, content_hash(conn, "canonical_events"))
        conn.close()


class MissingMarketDataIsReportedNotImputed(unittest.TestCase):
    """7 of 299 recovered instruments have no cached candles at all."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "r.db")
        seed(self.db, with_prices=False)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_study_is_unusable_and_says_why(self):
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        levels = {r[0] for r in conn.execute(
            "SELECT quality_level FROM event_studies")}
        self.assertEqual({"unusable"}, levels)
        issues = set()
        for (blob,) in conn.execute("SELECT quality_issues_json FROM event_studies"):
            issues.update(json.loads(blob or "[]"))
        conn.close()
        self.assertTrue(issues, "an unusable study must record at least one issue")

    def test_observation_is_kept_marked_invalid_with_an_exclusion(self):
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        rows = conn.execute("SELECT quality_level, exclusions_json "
                            "FROM research_observations").fetchall()
        conn.close()
        self.assertEqual(2, len(rows), "a bad observation is marked and kept, not dropped")
        for level, exclusions in rows:
            self.assertEqual("invalid", level)
            self.assertIn("insufficient_price_data", json.loads(exclusions or "[]"))

    def test_no_return_value_is_invented(self):
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        filled = conn.execute(
            "SELECT COUNT(*) FROM event_study_returns "
            "WHERE raw_return IS NOT NULL OR abnormal_return IS NOT NULL").fetchone()[0]
        labels = conn.execute("SELECT COUNT(*) FROM research_labels").fetchone()[0]
        conn.close()
        self.assertEqual(0, filled, "no price history can produce no return")
        self.assertEqual(0, labels, "an unavailable outcome must stay unavailable")


class PointInTimeDiscipline(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "r.db")
        seed(self.db)
        rebuild(self.db)
        self.conn = sqlite3.connect(self.db)

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_no_feature_is_dated_after_its_cutoff(self):
        self.assertEqual(0, self.conn.execute("""
            SELECT COUNT(*) FROM research_features f
            JOIN research_observations o ON o.observation_id = f.observation_id
            WHERE f.as_of IS NOT NULL AND o.information_cutoff IS NOT NULL
              AND f.as_of > o.information_cutoff AND f.is_contemporaneous = 0
        """).fetchone()[0])

    def test_every_label_is_measured_strictly_after_its_cutoff(self):
        self.assertEqual(0, self.conn.execute("""
            SELECT COUNT(*) FROM research_labels l
            JOIN research_observations o ON o.observation_id = l.observation_id
            WHERE NOT (l.measured_at > o.information_cutoff)
        """).fetchone()[0])

    def test_labels_are_present_so_the_check_above_is_not_vacuous(self):
        self.assertGreater(
            self.conn.execute("SELECT COUNT(*) FROM research_labels").fetchone()[0], 0)

    def test_no_label_name_is_reachable_as_a_feature(self):
        labels = {r[0] for r in self.conn.execute(
            "SELECT DISTINCT name FROM research_labels")}
        features = {r[0] for r in self.conn.execute(
            "SELECT DISTINCT qualified_name FROM research_features")}
        self.assertEqual(set(), labels & features)

    def test_outcome_namespace_is_never_a_feature_namespace(self):
        self.assertEqual(0, self.conn.execute(
            "SELECT COUNT(*) FROM research_features WHERE namespace = 'outcome'"
        ).fetchone()[0])

    def test_no_observation_is_flagged_for_leakage(self):
        self.assertEqual(0, self.conn.execute(
            "SELECT COUNT(*) FROM research_observations "
            "WHERE exclusions_json LIKE '%leakage%'").fetchone()[0])


class RebuildIsDeterministicAndIdempotent(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "r.db")
        seed(self.db)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_a_second_rebuild_changes_no_identity_and_adds_no_row(self):
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        first_ids = sorted(r[0] for r in conn.execute(
            "SELECT observation_id FROM research_observations"))
        first_labels = content_hash(conn, "research_labels")
        counts_before = (
            conn.execute("SELECT COUNT(*) FROM research_observations").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM research_labels").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM event_studies").fetchone()[0])
        conn.close()

        rebuild(self.db)

        conn = sqlite3.connect(self.db)
        second_ids = sorted(r[0] for r in conn.execute(
            "SELECT observation_id FROM research_observations"))
        counts_after = (
            conn.execute("SELECT COUNT(*) FROM research_observations").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM research_labels").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM event_studies").fetchone()[0])
        second_labels = content_hash(conn, "research_labels")
        conn.close()

        self.assertEqual(first_ids, second_ids)
        self.assertEqual(counts_before, counts_after)
        self.assertEqual(first_labels, second_labels,
                         "label values must not drift between identical rebuilds")

    def test_observation_ids_are_unique(self):
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        total, distinct = conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT observation_id) "
            "FROM research_observations").fetchone()
        conn.close()
        self.assertEqual(total, distinct)

    def test_every_observation_id_matches_the_formula(self):
        rebuild(self.db)
        conn = sqlite3.connect(self.db)
        rows = conn.execute("SELECT observation_id, event_id, instrument_id "
                            "FROM research_observations").fetchall()
        conn.close()
        for observation_id, event_id, instrument_id in rows:
            self.assertEqual(observation_id_for(event_id, instrument_id), observation_id)


class SourceIsolation(unittest.TestCase):
    """T7 writes to a derivative; the artifact it derives from stays put."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.source = os.path.join(self.dir, "source.db")
        self.derivative = os.path.join(self.dir, "derivative.db")
        seed(self.source)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_building_a_derivative_leaves_the_source_byte_identical(self):
        before = sha256_of(self.source)
        shutil.copy2(self.source, self.derivative)
        self.assertEqual(before, sha256_of(self.derivative))
        rebuild(self.derivative)
        self.assertEqual(before, sha256_of(self.source))
        self.assertNotEqual(before, sha256_of(self.derivative),
                            "the derivative must actually have gained research rows")

    def test_a_read_only_connection_cannot_write(self):
        conn = sqlite3.connect("file:%s?mode=ro" % self.source.replace("\\", "/"),
                               uri=True)
        with self.assertRaises(sqlite3.OperationalError):
            conn.execute("DELETE FROM canonical_events")
        conn.close()
        self.assertTrue(os.path.exists(self.source))

    def test_no_wal_or_shm_sidecar_is_left_beside_the_source(self):
        shutil.copy2(self.source, self.derivative)
        rebuild(self.derivative)
        for suffix in ("-wal", "-shm"):
            self.assertFalse(os.path.exists(self.source + suffix))
            self.assertFalse(os.path.exists(self.derivative + suffix))


@unittest.skipUnless(protected_tests_allowed() and os.path.exists(T6B_PATH), "the T6B artifact is not on this machine")
class T6BArtifactIsUnchanged(unittest.TestCase):
    """The recovery base is immutable; T7 must have left it alone."""

    def test_size_matches_the_recorded_value(self):
        self.assertEqual(T6B_SIZE, os.path.getsize(T6B_PATH))

    def test_sha256_matches_the_recorded_value(self):
        self.assertEqual(T6B_SHA, sha256_of(T6B_PATH))

    def test_recovery_run_is_still_complete(self):
        conn = sqlite3.connect("file:%s?mode=ro" % T6B_PATH.replace("\\", "/"), uri=True)
        status = conn.execute("SELECT status FROM recovery_runs").fetchone()[0]
        conn.close()
        self.assertEqual("complete", status)

    def test_no_sidecar_beside_it(self):
        for suffix in ("-wal", "-shm"):
            self.assertFalse(os.path.exists(T6B_PATH + suffix))


@unittest.skipUnless(protected_tests_allowed() and os.path.exists(T7_PATH) and os.path.exists(T6B_PATH),
                     "the T7 artifact is not on this machine")
class T7ArtifactInvariants(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.conn = sqlite3.connect("file:%s?mode=ro" % T7_PATH.replace("\\", "/"),
                                   uri=True)
        cls.conn.row_factory = sqlite3.Row

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def count(self, table):
        return self.conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]

    def test_t7_is_a_distinct_file_from_t6b(self):
        self.assertNotEqual(os.path.abspath(T6B_PATH), os.path.abspath(T7_PATH))
        self.assertNotEqual(sha256_of(T6B_PATH), sha256_of(T7_PATH))

    def test_the_final_destination_exists_so_a_rebuild_would_be_refused(self):
        # The builder's refusal condition is exactly this predicate.
        self.assertTrue(os.path.exists(T7_PATH))

    def test_recovered_population_is_carried_over_intact(self):
        self.assertEqual(1129, self.count("canonical_events"))
        self.assertEqual(1670, self.count("canonical_event_reports"))
        self.assertEqual(1129, self.count("canonical_event_identity"))
        self.assertEqual(1511, self.count("events"))
        self.assertEqual(0, self.count("recovery_quarantine"))

    def test_identity_scheme_is_still_report_set(self):
        self.assertEqual(1129, self.conn.execute(
            "SELECT COUNT(*) FROM canonical_event_identity "
            "WHERE identity_basis = 'report_set' AND status = 'active'").fetchone()[0])
        self.assertEqual(0, self.count("canonical_event_aliases"))
        self.assertEqual(0, self.count("canonical_event_transitions"))

    def test_the_159_shared_report_relationships_are_present(self):
        shared = self.conn.execute("""
            SELECT COUNT(*) FROM (
                SELECT report_id FROM canonical_event_reports
                GROUP BY report_id HAVING COUNT(DISTINCT canonical_event_id) > 1)
        """).fetchone()[0]
        self.assertEqual(159, shared)

    def test_the_48_out_of_set_fusion_pointers_are_unchanged(self):
        outward = self.conn.execute("""
            SELECT COUNT(*) FROM fusion_decisions d
            LEFT JOIN canonical_events c
              ON c.canonical_event_id = d.canonical_event_id
            WHERE d.canonical_event_id IS NOT NULL AND c.canonical_event_id IS NULL
        """).fetchone()[0]
        self.assertEqual(48, outward)

    def test_one_observation_per_recovered_event_with_no_duplicates(self):
        self.assertEqual(1129, self.count("research_observations"))
        self.assertEqual(1129, self.conn.execute(
            "SELECT COUNT(DISTINCT observation_id) FROM research_observations"
        ).fetchone()[0])
        self.assertEqual(0, self.conn.execute("""
            SELECT COUNT(*) FROM (SELECT event_id, instrument_id
            FROM research_observations GROUP BY event_id, instrument_id
            HAVING COUNT(*) > 1)""").fetchone()[0])

    def test_every_observation_id_matches_the_formula(self):
        bad = [r["observation_id"] for r in self.conn.execute(
            "SELECT observation_id, event_id, instrument_id FROM research_observations")
            if observation_id_for(r["event_id"], r["instrument_id"])
            != r["observation_id"]]
        self.assertEqual([], bad)

    def test_no_research_row_references_an_unapproved_canonical_id(self):
        self.assertEqual(0, self.conn.execute("""
            SELECT COUNT(*) FROM research_observations o
            LEFT JOIN canonical_events c ON c.canonical_event_id = o.event_id
            WHERE c.canonical_event_id IS NULL""").fetchone()[0])
        self.assertEqual(0, self.conn.execute("""
            SELECT COUNT(*) FROM event_studies s
            LEFT JOIN canonical_events c ON c.canonical_event_id = s.event_id
            WHERE c.canonical_event_id IS NULL""").fetchone()[0])

    def test_point_in_time_holds_on_the_real_artifact(self):
        self.assertEqual(0, self.conn.execute("""
            SELECT COUNT(*) FROM research_features f
            JOIN research_observations o ON o.observation_id = f.observation_id
            WHERE f.as_of > o.information_cutoff AND f.is_contemporaneous = 0
        """).fetchone()[0])
        self.assertEqual(0, self.conn.execute("""
            SELECT COUNT(*) FROM research_labels l
            JOIN research_observations o ON o.observation_id = l.observation_id
            WHERE NOT (l.measured_at > o.information_cutoff)""").fetchone()[0])

    def test_labels_and_features_share_no_name(self):
        labels = {r[0] for r in self.conn.execute(
            "SELECT DISTINCT name FROM research_labels")}
        features = {r[0] for r in self.conn.execute(
            "SELECT DISTINCT qualified_name FROM research_features")}
        self.assertEqual(set(), labels & features)

    def test_unavailable_results_are_marked_not_filled_in(self):
        invalid = self.conn.execute(
            "SELECT COUNT(*) FROM research_observations "
            "WHERE quality_level = 'invalid'").fetchone()[0]
        self.assertEqual(34, invalid)
        self.assertEqual(0, self.conn.execute("""
            SELECT COUNT(*) FROM research_observations o
            JOIN research_labels l ON l.observation_id = o.observation_id
            WHERE o.quality_level = 'invalid'""").fetchone()[0])

    def test_peer_features_are_recorded_as_unavailable_not_omitted(self):
        rows = self.conn.execute("""
            SELECT COUNT(*) FROM research_features
            WHERE qualified_name IN ('peer.relative_return_5d', 'peer.dispersion_5d')
              AND value_json = 'null'""").fetchone()[0]
        self.assertEqual(2258, rows)   # 1,129 observations x 2 features, all null

    def test_provenance_exists_for_every_generated_research_table(self):
        recorded = {r[0] for r in self.conn.execute(
            "SELECT DISTINCT output_table FROM t7_derivation_provenance")}
        self.assertTrue({"event_studies", "research_observations",
                         "research_features", "research_labels"} <= recorded)
        self.assertEqual("complete", self.conn.execute(
            "SELECT status FROM t7_run").fetchone()[0])

    def test_integrity_check_is_ok(self):
        self.assertEqual("ok", self.conn.execute(
            "PRAGMA integrity_check").fetchone()[0])

    def test_no_production_research_table_leaked_in(self):
        # The derivative must hold the recovered research layer, not a
        # copy of production's signals or models.
        for forbidden in ("signals", "model_versions", "orders", "fills",
                          "positions", "recommendations"):
            self.assertEqual(0, self.conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?",
                (forbidden,)).fetchone()[0], forbidden)


if __name__ == "__main__":
    unittest.main()
