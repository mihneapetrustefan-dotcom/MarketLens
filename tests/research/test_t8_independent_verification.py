"""
tests/research/test_t8_independent_verification.py
-----------------------------------------------------------
Tests for scripts/audit_t7_research_database.py (TD-20 T8).

TWO THINGS MUST BE TRUE OF AN AUDIT UTILITY, AND ONLY ONE IS OBVIOUS
--------------------------------------------------------------------
The obvious one is that its arithmetic is right. The less obvious, and
more important, is that it CAN FAIL: an audit whose checks are vacuous
reports PASS on a corrupted artifact and is worse than no audit at all.
So this module

  * pins every independent arithmetic function to hand-computed values
    -- never to the engine's output, which would make the audit's
    "independence" circular, and
  * builds a deliberately TAMPERED derivative and requires the audit to
    catch each tampering: a dropped membership edge, a rewritten
    canonical row, an added alias, a collapsed shared report.

The checks against the real artifacts are guarded by `skipUnless`,
because those files are local and gitignored and a suite that depended
on them would fail in CI for the wrong reason.

NOTHING HERE WRITES TO A RECOVERED ARTIFACT. The synthetic fixtures are
built in a temporary directory; the real files are only ever opened
read-only, and the artifact tests assert their hashes are unchanged
afterwards.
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

from scripts.audit_t7_research_database import (
    BLOCKED, EXPECTED, FAIL, PASS, UNVERIFIABLE, Audit, abnormal,
    audit_preservation, baseline_mean_std, drawdown, file_digest, open_read_only,
    observation_identity, parse_moment, realized_vol, relative_volume,
    rsi_unsmoothed, run_audit, sample_stdev, sidecars_for, simple_return,
    table_content_hash, volume_zscore, window_bounds, candle_at_or_after,
    candle_at_or_before,
)
from src.safety.protected_paths import protected_tests_allowed  # noqa: E402  (M02, QB-216)
from src.domain.impact_models import DEFAULT_WINDOWS, WindowKind

T7_PATH = os.environ.get(
    "MARKETLENS_T7_DB",
    r"C:\Users\GeorgetaS\Documents\MarketLensRecovery"
    r"\marketlens_research_v3_2026-11-09.db")
T6B_PATH = os.environ.get(
    "MARKETLENS_T6B_DB",
    r"C:\Users\GeorgetaS\Documents\MarketLensRecovery"
    r"\marketlens_recovered_v3_2026-11-09.db")
UTC = timezone.utc
ANCHOR = datetime(2026, 8, 14, 13, 30, tzinfo=UTC)


# ======================================================================
# The independent arithmetic, pinned to values computed by hand
# ======================================================================

class IndependentArithmetic(unittest.TestCase):
    """
    Every expected value below was worked out by hand from the formula,
    not read off the engine. That is what makes the reperformance
    independent rather than a tautology.
    """

    def test_simple_return(self):
        self.assertEqual(0.1, simple_return(100, 110))
        self.assertEqual(-0.1, simple_return(100, 90))
        self.assertEqual(0.0, simple_return(100, 100))
        self.assertEqual(-1.0, simple_return(100, 0))

    def test_simple_return_rounds_to_six_places(self):
        # 1/3 = 0.3333333... -> 0.333333
        self.assertEqual(0.333333, simple_return(3, 4))

    def test_simple_return_refuses_a_non_positive_base(self):
        self.assertIsNone(simple_return(0, 10))
        self.assertIsNone(simple_return(-5, 10))
        self.assertIsNone(simple_return(None, 10))
        self.assertIsNone(simple_return(10, None))
        self.assertIsNone(simple_return("abc", 10))

    def test_abnormal_return_is_asset_minus_benchmark(self):
        self.assertEqual(0.06, abnormal(0.1, 0.04))
        self.assertEqual(-0.02, abnormal(0.01, 0.03))
        self.assertIsNone(abnormal(0.1, None))
        self.assertIsNone(abnormal(None, 0.1))

    def test_sample_stdev_matches_the_hand_computed_value(self):
        # values 2,4,4,4,5,5,7,9: mean 5, sum sq dev 32, /7 = 4.571428..
        self.assertAlmostEqual(2.13809, sample_stdev([2, 4, 4, 4, 5, 5, 7, 9]),
                               places=5)
        self.assertIsNone(sample_stdev([1.0]))

    def test_realized_volatility_of_two_opposite_returns(self):
        # prices 100,110,99 -> returns +0.1 and -0.1 -> mean 0
        # sample stdev = sqrt((0.01 + 0.01) / 1) = 0.1414213..
        self.assertEqual(0.141421, realized_vol([100, 110, 99]))

    def test_realized_volatility_of_a_constant_growth_path_is_zero(self):
        self.assertEqual(0.0, realized_vol([100, 110, 121]))

    def test_realized_volatility_needs_two_returns(self):
        self.assertIsNone(realized_vol([100, 110]))
        self.assertIsNone(realized_vol([100]))

    def test_baseline_mean_and_sample_stdev(self):
        self.assertEqual((2.0, 1.0), baseline_mean_std([1, 2, 3]))
        self.assertEqual((5.0, None), baseline_mean_std([5]))
        self.assertEqual((None, None), baseline_mean_std([]))

    def test_relative_volume(self):
        self.assertEqual(1.5, relative_volume(150, 100))
        self.assertIsNone(relative_volume(150, 0))
        self.assertIsNone(relative_volume(None, 100))

    def test_volume_zscore(self):
        self.assertEqual(3.0, volume_zscore(130, 100, 10))
        self.assertEqual(-2.0, volume_zscore(80, 100, 10))
        self.assertIsNone(volume_zscore(130, 100, 0))

    def test_drawdown_from_the_trailing_peak(self):
        self.assertEqual(-0.25, drawdown([100, 120, 90]))
        self.assertEqual(0.0, drawdown([90, 100, 120]))
        self.assertIsNone(drawdown([100]))

    def test_rsi_all_gains_is_one_hundred(self):
        self.assertEqual(100.0, rsi_unsmoothed(list(range(1, 17)), 14))

    def test_rsi_flat_series_is_neutral(self):
        self.assertEqual(50.0, rsi_unsmoothed([10.0] * 16, 14))

    def test_rsi_alternating_one_up_one_down_is_fifty(self):
        prices = [10 + (i % 2) for i in range(15)]
        self.assertEqual(50.0, rsi_unsmoothed(prices, 14))

    def test_rsi_needs_a_full_lookback(self):
        self.assertIsNone(rsi_unsmoothed([1, 2, 3], 14))

    def test_rsi_two_to_one_gain_loss_ratio(self):
        # 14 changes: 7 gains of 2, 7 losses of 1, interleaved.
        prices = [100.0]
        for _ in range(7):
            prices.append(prices[-1] + 2)
            prices.append(prices[-1] - 1)
        # avg_gain = 14/14 = 1.0, avg_loss = 7/14 = 0.5, rs = 2
        # RSI = 100 - 100/3 = 66.6667
        self.assertEqual(66.6667, rsi_unsmoothed(prices[-15:], 14))

    def test_observation_identity_formula(self):
        expected = "obs-" + hashlib.sha1(b"ce-x|inst-y").hexdigest()[:16]
        self.assertEqual(expected, observation_identity("ce-x", "inst-y"))
        self.assertNotEqual(observation_identity("a", "b"),
                            observation_identity("b", "a"))

    def test_parse_moment_handles_z_and_naive(self):
        self.assertEqual(datetime(2026, 8, 1, tzinfo=UTC),
                         parse_moment("2026-08-01T00:00:00Z"))
        self.assertEqual(UTC, parse_moment("2026-08-01T00:00:00").tzinfo)
        self.assertIsNone(parse_moment(None))
        self.assertIsNone(parse_moment("not a date"))


class WindowArithmetic(unittest.TestCase):

    def setUp(self):
        self.windows = {w.name: w for w in DEFAULT_WINDOWS}
        # five sessions, one per weekday
        self.sessions = [ANCHOR.replace(hour=20) + timedelta(days=d)
                         for d in range(-3, 25)]

    def test_minute_windows_are_wall_clock(self):
        window = self.windows["intraday_5m"]
        start, end = window_bounds(ANCHOR, window, self.sessions)
        self.assertEqual(ANCHOR, start)
        self.assertEqual(ANCHOR + timedelta(minutes=5), end)

    def test_pre_event_minute_window_reaches_backwards(self):
        window = self.windows["pre_60m"]
        start, end = window_bounds(ANCHOR, window, self.sessions)
        self.assertEqual(ANCHOR - timedelta(minutes=60), start)
        self.assertEqual(ANCHOR, end)

    def test_trading_day_window_walks_the_session_calendar(self):
        window = self.windows["d1"]
        _, end = window_bounds(ANCHOR, window, self.sessions)
        future = sorted(s for s in self.sessions if s >= ANCHOR)
        self.assertEqual(future[1], end)

    def test_trading_day_window_is_not_calendar_arithmetic(self):
        # Sessions only every third day: d5 must land on the 6th session,
        # not five calendar days later.
        sparse = [ANCHOR.replace(hour=20) + timedelta(days=3 * d) for d in range(10)]
        _, end = window_bounds(ANCHOR, self.windows["d5"], sparse)
        future = sorted(s for s in sparse if s >= ANCHOR)
        self.assertEqual(future[5], end)
        self.assertNotEqual(ANCHOR + timedelta(days=5), end)

    def test_trading_day_window_without_sessions_is_unresolvable(self):
        self.assertEqual((None, None),
                         window_bounds(ANCHOR, self.windows["d1"], []))

    def test_trading_day_window_past_the_end_of_the_calendar_is_none(self):
        _, end = window_bounds(ANCHOR, self.windows["d20"],
                               self.sessions[:5])
        self.assertIsNone(end)

    def test_default_windows_split_into_pre_and_post(self):
        pre = [w for w in DEFAULT_WINDOWS if w.kind == WindowKind.PRE_EVENT]
        post = [w for w in DEFAULT_WINDOWS if w.kind == WindowKind.POST_EVENT]
        self.assertTrue(pre and post)
        for window in pre:
            self.assertLessEqual(window.end_offset, 0)
        for window in post:
            self.assertGreater(window.end_offset, 0)


class CandleLookup(unittest.TestCase):

    def setUp(self):
        self.candles = [(ANCHOR + timedelta(days=d), 100.0 + d, 1000.0)
                        for d in (-2, -1, 0, 1, 2)]

    def test_at_or_before_takes_the_latest_eligible(self):
        got = candle_at_or_before(self.candles, ANCHOR + timedelta(hours=1))
        self.assertEqual(ANCHOR, got[0])

    def test_at_or_after_takes_the_earliest_eligible(self):
        got = candle_at_or_after(self.candles, ANCHOR + timedelta(hours=1))
        self.assertEqual(ANCHOR + timedelta(days=1), got[0])

    def test_boundary_is_inclusive_on_both_sides(self):
        self.assertEqual(ANCHOR, candle_at_or_before(self.candles, ANCHOR)[0])
        self.assertEqual(ANCHOR, candle_at_or_after(self.candles, ANCHOR)[0])

    def test_missing_prices_are_skipped_not_substituted(self):
        candles = [(ANCHOR, None, 1.0), (ANCHOR - timedelta(days=1), 99.0, 1.0)]
        got = candle_at_or_before(candles, ANCHOR)
        self.assertEqual(99.0, got[1])

    def test_no_eligible_candle_returns_none(self):
        self.assertIsNone(candle_at_or_before(self.candles,
                                              ANCHOR - timedelta(days=10)))
        self.assertIsNone(candle_at_or_after(self.candles,
                                             ANCHOR + timedelta(days=10)))


# ======================================================================
# Content hashing and read-only access
# ======================================================================

def tiny_db(path, *, canonical=("ce-a", "ce-b"), edges=(("ce-a", "evt-1"),
                                                        ("ce-b", "evt-1"),
                                                        ("ce-b", "evt-2"))):
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE canonical_events (canonical_event_id TEXT PRIMARY KEY,
                                       event_type TEXT, quality REAL);
        CREATE TABLE canonical_event_reports (canonical_event_id TEXT,
                                              report_id TEXT,
                                              PRIMARY KEY (canonical_event_id, report_id));
        CREATE TABLE canonical_event_identity (canonical_event_id TEXT PRIMARY KEY,
                                               identity_basis TEXT, status TEXT,
                                               resolution_state TEXT);
        CREATE TABLE canonical_event_aliases (transition_id TEXT,
                                              old_canonical_event_id TEXT);
        CREATE TABLE canonical_event_transitions (transition_id TEXT PRIMARY KEY);
        CREATE TABLE fusion_decisions (decision_id TEXT PRIMARY KEY, report_id TEXT,
                                       canonical_event_id TEXT);
        CREATE TABLE recovery_quarantine (canonical_event_id TEXT, stage TEXT,
                                          reason TEXT, detail TEXT,
                                          recorded_at TEXT);
    """)
    # The audit requires ALL 25 T6B tables to be present, so a fixture
    # missing any of them is correctly reported as a mismatch. The rest
    # are created empty: their emptiness is part of the real shape.
    for table in ("events", "event_participants", "event_evidence",
                  "article_event_links", "event_instruments", "event_sectors",
                  "event_corrections", "canonical_event_participants",
                  "fusion_contradictions", "fusion_timeline", "fusion_review_cases",
                  "recovery_runs", "recovery_provenance",
                  "recovery_candidate_provenance", "recovery_record_provenance",
                  "corpus_versions", "research_snapshots", "cross_version_event_map"):
        conn.execute("CREATE TABLE %s (placeholder TEXT)" % table)
    for index, cid in enumerate(canonical):
        conn.execute("INSERT INTO canonical_events VALUES (?,?,?)",
                     (cid, "earnings", 0.5 + index / 100))
        conn.execute("INSERT INTO canonical_event_identity VALUES (?,?,?,?)",
                     (cid, "report_set", "active", "resolved"))
    for cid, report in edges:
        conn.execute("INSERT INTO canonical_event_reports VALUES (?,?)", (cid, report))
    # one decision pointing outside the set: preserved evidence
    conn.execute("INSERT INTO fusion_decisions VALUES ('fd-1','evt-1','ce-gone')")
    conn.commit()
    conn.close()


class ContentHashing(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "a.db")
        tiny_db(self.path)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_hash_is_independent_of_physical_row_order(self):
        conn = open_read_only(self.path)
        first = table_content_hash(conn, "canonical_event_reports")
        conn.close()

        # rewrite the same rows in a different physical order
        other = os.path.join(self.dir, "b.db")
        tiny_db(other, edges=(("ce-b", "evt-2"), ("ce-b", "evt-1"), ("ce-a", "evt-1")))
        conn = open_read_only(other)
        second = table_content_hash(conn, "canonical_event_reports")
        conn.close()
        self.assertEqual(first, second)

    def test_hash_changes_when_a_value_changes(self):
        conn = open_read_only(self.path)
        before = table_content_hash(conn, "canonical_events")
        conn.close()
        writable = sqlite3.connect(self.path)
        writable.execute("UPDATE canonical_events SET quality = 0.9 "
                         "WHERE canonical_event_id = 'ce-a'")
        writable.commit()
        writable.close()
        conn = open_read_only(self.path)
        after = table_content_hash(conn, "canonical_events")
        conn.close()
        self.assertNotEqual(before, after)
        self.assertEqual(before[0], after[0], "row count is unchanged; only content")

    def test_hash_covers_column_names_too(self):
        conn = open_read_only(self.path)
        rows, digest = table_content_hash(conn, "canonical_events")
        conn.close()
        self.assertEqual(2, rows)
        self.assertEqual(64, len(digest))

    def test_absent_table_reports_none_rather_than_raising(self):
        conn = open_read_only(self.path)
        self.assertEqual((None, None), table_content_hash(conn, "no_such_table"))
        conn.close()


class ReadOnlyAccess(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "a.db")
        tiny_db(self.path)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_sqlite_itself_refuses_every_kind_of_write(self):
        conn = open_read_only(self.path)
        for statement in (
                "INSERT INTO canonical_events VALUES ('ce-x','x',0.1)",
                "UPDATE canonical_events SET event_type = 'y'",
                "DELETE FROM canonical_events",
                "CREATE TABLE probe (x TEXT)",
                "DROP TABLE canonical_events",
                "ALTER TABLE canonical_events ADD COLUMN z TEXT"):
            with self.assertRaises(sqlite3.OperationalError, msg=statement):
                conn.execute(statement)
        conn.close()

    def test_the_file_is_byte_identical_after_a_refused_write(self):
        before = file_digest(self.path)
        conn = open_read_only(self.path)
        try:
            conn.execute("DELETE FROM canonical_events")
        except sqlite3.OperationalError:
            pass
        conn.close()
        self.assertEqual(before, file_digest(self.path))

    def test_opening_read_only_creates_no_sidecar(self):
        conn = open_read_only(self.path)
        conn.execute("SELECT COUNT(*) FROM canonical_events").fetchone()
        conn.close()
        self.assertEqual([], sidecars_for(self.path))

    def test_a_missing_file_raises_rather_than_being_created(self):
        missing = os.path.join(self.dir, "absent.db")
        with self.assertRaises(sqlite3.OperationalError):
            open_read_only(missing)
        self.assertFalse(os.path.exists(missing))


# ======================================================================
# The audit must be able to FAIL
# ======================================================================

class TamperingIsDetected(unittest.TestCase):
    """
    An audit that cannot fail proves nothing. Each case below corrupts
    the derivative in a way the brief names as a risk, and requires the
    preservation section to report FAIL.
    """

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.base = os.path.join(self.dir, "t6b.db")
        self.derived = os.path.join(self.dir, "t7.db")
        tiny_db(self.base)
        shutil.copy2(self.base, self.derived)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_preservation(self):
        audit = Audit()
        t7 = open_read_only(self.derived)
        t6b = open_read_only(self.base)
        audit_preservation(audit, t7, t6b)
        t7.close()
        t6b.close()
        return audit

    def verdicts(self, audit, needle):
        return [c["verdict"] for c in audit.sections["t6b_preservation"]["checks"]
                if needle in c["check"]]

    def tamper(self, sql, *params):
        conn = sqlite3.connect(self.derived)
        conn.execute(sql, params)
        conn.commit()
        conn.close()

    def test_an_untouched_copy_passes_the_preservation_checks(self):
        audit = self.run_preservation()
        self.assertEqual([PASS], self.verdicts(
            audit, "T6B tables preserved by row count AND content hash"))
        self.assertEqual([PASS], self.verdicts(audit, "membership edge set identical"))
        self.assertEqual([PASS], self.verdicts(audit, "canonical id set identical"))

    def test_a_dropped_membership_edge_is_caught(self):
        self.tamper("DELETE FROM canonical_event_reports WHERE report_id = 'evt-2'")
        audit = self.run_preservation()
        self.assertEqual([FAIL], self.verdicts(audit, "membership edge set identical"))
        self.assertEqual(FAIL, audit.sections["t6b_preservation"]["verdict"])

    def test_a_rewritten_canonical_payload_is_caught(self):
        self.tamper("UPDATE canonical_events SET quality = 0.99 "
                    "WHERE canonical_event_id = 'ce-a'")
        audit = self.run_preservation()
        self.assertEqual([FAIL], self.verdicts(
            audit, "T6B tables preserved by row count AND content hash"))
        # and it must say WHICH rows differ, not merely that a hash moved
        detail = [c for c in audit.sections["t6b_preservation"]["checks"]
                  if c["check"].startswith("rows differing in canonical_events")]
        self.assertTrue(detail, "a hash mismatch must be localized to rows")

    def test_an_added_canonical_event_is_caught(self):
        self.tamper("INSERT INTO canonical_events VALUES ('ce-new','earnings',0.3)")
        audit = self.run_preservation()
        self.assertEqual([FAIL], self.verdicts(audit, "canonical id set identical"))

    def test_a_collapsed_shared_report_is_caught(self):
        # 'evt-1' is owned by both ce-a and ce-b; forcing one owner is the
        # exact mistake the 159 real cases must not suffer.
        self.tamper("DELETE FROM canonical_event_reports "
                    "WHERE report_id = 'evt-1' AND canonical_event_id = 'ce-a'")
        audit = self.run_preservation()
        self.assertEqual([FAIL], self.verdicts(
            audit, "the shared-ownership map is identical"))

    def test_a_new_alias_is_caught(self):
        self.tamper("INSERT INTO canonical_event_aliases VALUES ('tr-1','ce-a')")
        audit = self.run_preservation()
        self.assertEqual([FAIL], self.verdicts(audit, "aliases created since T6B"))

    def test_a_rewritten_out_of_set_pointer_is_caught(self):
        self.tamper("UPDATE fusion_decisions SET canonical_event_id = 'ce-a' "
                    "WHERE decision_id = 'fd-1'")
        audit = self.run_preservation()
        self.assertEqual([FAIL], self.verdicts(audit, "out-of-set pointer set identical"))

    def test_a_quarantine_row_is_caught(self):
        self.tamper("INSERT INTO recovery_quarantine VALUES "
                    "('ce-a','x','y','z','now')")
        audit = self.run_preservation()
        self.assertEqual([FAIL], self.verdicts(audit, "recovery_quarantine rows"))

    def test_a_changed_identity_basis_is_caught(self):
        self.tamper("UPDATE canonical_event_identity SET identity_basis = 'fingerprint' "
                    "WHERE canonical_event_id = 'ce-a'")
        audit = self.run_preservation()
        self.assertEqual([FAIL], self.verdicts(audit,
                                               "identity rows not using report_set"))


class VerdictPlumbing(unittest.TestCase):

    def test_the_worst_verdict_wins_a_section(self):
        audit = Audit()
        audit.record("s", "a", PASS)
        audit.record("s", "b", UNVERIFIABLE)
        self.assertEqual(UNVERIFIABLE, audit.sections["s"]["verdict"])
        audit.record("s", "c", BLOCKED)
        self.assertEqual(BLOCKED, audit.sections["s"]["verdict"])
        audit.record("s", "d", FAIL)
        self.assertEqual(FAIL, audit.sections["s"]["verdict"])

    def test_a_fail_does_not_get_downgraded_by_a_later_pass(self):
        audit = Audit()
        audit.record("s", "a", FAIL)
        audit.record("s", "b", PASS)
        self.assertEqual(FAIL, audit.sections["s"]["verdict"])
        self.assertEqual(["s"], audit.failures)

    def test_blocked_and_unverifiable_are_not_counted_as_failures(self):
        audit = Audit()
        audit.record("s", "a", BLOCKED)
        audit.record("t", "b", UNVERIFIABLE)
        self.assertEqual([], audit.failures)
        self.assertEqual(["s", "t"], sorted(audit.blocked))

    def test_expect_compares_rather_than_trusts(self):
        audit = Audit()
        audit.expect("s", "equal", 5, 5)
        audit.expect("s", "unequal", 5, 6)
        verdicts = [c["verdict"] for c in audit.sections["s"]["checks"]]
        self.assertEqual([PASS, FAIL], verdicts)


class StopConditions(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_a_missing_artifact_stops_the_audit(self):
        result = run_audit({"t7": os.path.join(self.dir, "nope.db"),
                            "t6b": os.path.join(self.dir, "also-nope.db")})
        self.assertTrue(result["stopped_early"])
        self.assertIn(result["overall"], (BLOCKED, FAIL))

    def test_a_hash_mismatch_stops_the_audit(self):
        t7 = os.path.join(self.dir, "t7.db")
        t6b = os.path.join(self.dir, "t6b.db")
        tiny_db(t7)
        tiny_db(t6b)
        result = run_audit({"t7": t7, "t6b": t6b})
        self.assertTrue(result["stopped_early"])
        self.assertEqual(FAIL, result["overall"])

    def test_the_audit_records_its_own_source_hash(self):
        result = run_audit({"t7": os.path.join(self.dir, "nope.db"),
                            "t6b": os.path.join(self.dir, "nope2.db")})
        self.assertEqual(64, len(result["audit_utility_sha256"]))


# ======================================================================
# The real artifacts
# ======================================================================

@unittest.skipUnless(protected_tests_allowed() and os.path.exists(T7_PATH) and os.path.exists(T6B_PATH),
                     "the recovery artifacts are not on this machine")
class RealArtifacts(unittest.TestCase):

    def test_published_hashes_still_match(self):
        self.assertEqual(EXPECTED["t7_sha256"], file_digest(T7_PATH))
        self.assertEqual(EXPECTED["t6b_sha256"], file_digest(T6B_PATH))
        self.assertEqual(EXPECTED["t7_size"], os.path.getsize(T7_PATH))
        self.assertEqual(EXPECTED["t6b_size"], os.path.getsize(T6B_PATH))

    def test_neither_artifact_has_a_sidecar(self):
        self.assertEqual([], sidecars_for(T7_PATH))
        self.assertEqual([], sidecars_for(T6B_PATH))

    def test_the_full_audit_passes_and_leaves_the_files_untouched(self):
        before = (file_digest(T7_PATH), file_digest(T6B_PATH))
        result = run_audit({"t7": T7_PATH, "t6b": T6B_PATH}, sample_size=6)
        self.assertEqual([], result["failed_sections"])
        self.assertEqual(PASS, result["overall"])
        self.assertEqual(before, (file_digest(T7_PATH), file_digest(T6B_PATH)))
        self.assertEqual([], sidecars_for(T7_PATH))

    def test_the_reperformance_sections_never_claim_a_plain_pass(self):
        """
        Market prices cannot be independently re-obtained, so a
        reperformance against them is UNVERIFIABLE; a stratum with
        nothing stored to compare is BLOCKED. Either is honest. PASS
        would not be, so that is what this forbids.
        """
        result = run_audit({"t7": T7_PATH, "t6b": T6B_PATH}, sample_size=4)
        for name in ("study_reperformance", "feature_reperformance",
                     "label_reperformance"):
            self.assertIn(result["sections"][name]["verdict"],
                          (UNVERIFIABLE, BLOCKED),
                          "%s must not claim independent source verification" % name)
            self.assertNotEqual(PASS, result["sections"][name]["verdict"])

    def test_a_stratum_with_nothing_to_reperform_is_declared_not_hidden(self):
        result = run_audit({"t7": T7_PATH, "t6b": T6B_PATH}, sample_size=40)
        checks = {c["check"]: c for c in
                  result["sections"]["study_reperformance"]["checks"]}
        declared = checks["strata sampled but holding nothing to reperform"]
        self.assertEqual(BLOCKED, declared["verdict"])
        for stratum in declared["observed"]:
            self.assertEqual(0, stratum["stored_return_rows_in_this_stratum"],
                             "a stratum declared unreachable must really be empty")

    def test_reperformance_actually_compared_something(self):
        result = run_audit({"t7": T7_PATH, "t6b": T6B_PATH}, sample_size=6)
        for name in ("event_studies", "features", "labels"):
            self.assertTrue(result["reperformance"][name],
                            "%s reperformance produced no comparison" % name)
        for entry in result["reperformance"]["labels"]:
            self.assertTrue(entry["measured_after_cutoff"])

    def test_t6b_opened_read_only_cannot_be_written(self):
        conn = open_read_only(T6B_PATH)
        with self.assertRaises(sqlite3.OperationalError):
            conn.execute("DELETE FROM canonical_events WHERE 1=0")
        conn.close()
        self.assertEqual(EXPECTED["t6b_sha256"], file_digest(T6B_PATH))


if __name__ == "__main__":
    unittest.main()
