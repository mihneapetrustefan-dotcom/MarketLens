"""
tests/research/test_td29_td30_remediation.py
-------------------------------------------------
End-to-end TD-29/TD-30 remediation on a SYNTHETIC T7-shaped database:
point-in-time feature eligibility, daily/minute interaction, label
consistency, the protected D20 predictor, reproducibility, source
immutability, atomic build, and verifier independence.

Nothing here opens T6B, T7 or any production database.
"""

import ast
import json
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.marketdata.calendar import USEquityCalendar  # noqa: E402
from src.research import td29_td30_remediation as rem  # noqa: E402
from src.research import td29_td30_verifier as ver  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UTC = timezone.utc
NY = ZoneInfo("America/New_York")
NVDA = "obs-8adbf7ace6e8b879"
WINDOW = ["2026-08-15T01:23:31", "2026-08-27T17:09:32"]

SCHEMA = """
CREATE TABLE research_observations (observation_id TEXT PRIMARY KEY, event_id TEXT, instrument_id TEXT,
    information_cutoff TEXT, event_type TEXT);
CREATE TABLE research_features (observation_id TEXT NOT NULL, qualified_name TEXT NOT NULL,
    namespace TEXT NOT NULL, value_json TEXT, as_of TEXT, source TEXT NOT NULL DEFAULT '',
    calculation TEXT NOT NULL DEFAULT '', feature_version TEXT NOT NULL DEFAULT 'v1',
    is_contemporaneous INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (observation_id, qualified_name));
CREATE TABLE research_labels (observation_id TEXT NOT NULL, name TEXT NOT NULL, value_json TEXT,
    measured_at TEXT, window_name TEXT NOT NULL DEFAULT '', label_version TEXT NOT NULL DEFAULT 'v1',
    calculation TEXT NOT NULL DEFAULT '', PRIMARY KEY (observation_id, name));
CREATE TABLE price_candle_cache (instrument_id TEXT, interval TEXT, timestamp TEXT, open REAL, high REAL,
    low REAL, close REAL, adjusted_close REAL, volume REAL, source TEXT, fetched_at TEXT);
CREATE TABLE canonical_events (canonical_event_id TEXT PRIMARY KEY);
CREATE TABLE canonical_event_reports (canonical_event_id TEXT, report_id TEXT);
CREATE TABLE event_studies (study_id TEXT, event_id TEXT, instrument_id TEXT);
CREATE TABLE event_study_returns (study_id TEXT, window_name TEXT, raw_return REAL);
CREATE TABLE articles (article_id TEXT);
CREATE TABLE instruments (instrument_id TEXT);
"""

NVDA_CLOSES = {date(2026, 8, 27): 227.98, date(2026, 8, 28): 217.55, date(2026, 8, 31): 220.78,
               date(2026, 9, 1): 217.44, date(2026, 9, 2): 224.41}

OBSERVATIONS = [
    (NVDA, "us_and_intl-nvda", "2026-09-01T12:50:57+00:00"),       # pre-market
    ("obs-after", "us_and_intl-aaa", "2026-08-04T21:00:00+00:00"),  # 17:00 ET
    ("obs-intraday", "us_and_intl-aaa", "2026-08-04T14:05:00+00:00"),
    ("obs-weekend", "us_and_intl-aaa", "2026-08-08T10:00:00+00:00"),
    ("obs-protected", "us_and_intl-aaa", "2026-08-20T22:00:00+00:00"),
    ("obs-crypto", "crypto-btc", "2026-08-05T15:00:00+00:00"),
    ("obs-early", "us_and_intl-nvda", "2026-03-03T12:00:00+00:00"),  # too little history
]


def ny_stamp(day):
    return datetime(day.year, day.month, day.day, tzinfo=NY).astimezone(UTC).isoformat()


def build_source(path, seed=11):
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    rng = random.Random(seed)
    cal = USEquityCalendar()
    day, sessions = date(2026, 2, 2), []
    while day <= date(2026, 10, 30):
        if cal.session(day).is_trading_day:
            sessions.append(day)
        day += timedelta(days=1)
    rows = []
    for iid, base in (("us_and_intl-nvda", 180.0), ("us_and_intl-aaa", 50.0), ("benchmark-spy", 600.0)):
        price = base
        for d in sessions:
            price = round(price * (1 + rng.gauss(0, 0.012)), 2)
            close = NVDA_CLOSES.get(d, price) if iid == "us_and_intl-nvda" else price
            volume = 9e9 if (iid == "us_and_intl-aaa" and d == date(2026, 8, 4)) else float(rng.randint(10**6, 2 * 10**6))
            rows.append((iid, "1d", ny_stamp(d), close, close, close, close, close, volume, "polygon", "x"))
    day = datetime(2026, 2, 1, tzinfo=UTC)
    price = 60000.0
    while day < datetime(2026, 10, 31, tzinfo=UTC):
        price = round(price * (1 + rng.gauss(0, 0.02)), 2)
        rows.append(("crypto-btc", "1d", day.isoformat(), price, price, price, price, price, 1000.0, "polygon", "x"))
        day += timedelta(days=1)
    for minute in range(0, 70):                                    # 4 Aug 13:30-14:39 UTC
        stamp = datetime(2026, 8, 4, 13, 30, tzinfo=UTC) + timedelta(minutes=minute)
        p = 70.0 + minute * 0.01
        rows.append(("us_and_intl-aaa", "1m", stamp.isoformat(), p, p, p, p, p, 1000.0, "polygon", "x"))
    conn.executemany("INSERT INTO price_candle_cache VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)

    for oid, iid, cutoff in OBSERVATIONS:
        eid = "ce-" + oid
        conn.execute("INSERT INTO research_observations VALUES (?,?,?,?,?)", (oid, eid, iid, cutoff, "earnings"))
        conn.execute("INSERT INTO canonical_events VALUES (?)", (eid,))
        conn.execute("INSERT INTO canonical_event_reports VALUES (?,?)", (eid, "evt-" + oid))
        conn.execute("INSERT INTO event_studies VALUES (?,?,?)", ("es-" + oid, eid, iid))
        conn.execute("INSERT INTO event_study_returns VALUES (?,?,?)", ("es-" + oid, "d1", 0.0))
        for name in rem.RECOMPUTED_FEATURES:                      # stale contaminated values
            conn.execute("INSERT INTO research_features (observation_id, qualified_name, namespace, value_json, "
                         "source) VALUES (?,?,?,?,?)", (oid, name, name.split(".")[0], "999.0", "old"))
        for name, value in (("sentiment.mean_7d", 0.25), ("event.days_since_last", 0.0),
                            ("event.event_type", "earnings")):
            conn.execute("INSERT INTO research_features (observation_id, qualified_name, namespace, value_json, "
                         "source) VALUES (?,?,?,?,?)", (oid, name, name.split(".")[0], json.dumps(value), "kept"))
        for name in ("d1.abnormal_return", "d5.abnormal_return", "d20.abnormal_return"):
            conn.execute("INSERT INTO research_labels (observation_id, name, value_json, window_name) "
                         "VALUES (?,?,?,?)", (oid, name, "0.01", name.split(".")[0]))
    conn.execute("INSERT INTO articles VALUES ('a1')")
    conn.execute("INSERT INTO instruments VALUES ('us_and_intl-nvda')")
    conn.commit()
    conn.close()


def write_ledger(path, window=WINDOW):
    entry = {"test_id": rem.PROTECTED_TEST_ID, "state": "REGISTERED", "protected_window": window}
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.source = os.path.join(cls.dir, "t7_synthetic.db")
        build_source(cls.source)
        cls.ledger = os.path.join(cls.dir, "ledger.jsonl")
        write_ledger(cls.ledger)
        cls.source_hash = rem.sha256_file(cls.source)
        cls.out = os.path.join(cls.dir, "pit.db")
        cls.report = rem.build(cls.source, cls.out, REPO, expected_sha256=cls.source_hash,
                               ledger_path=cls.ledger, created_at="2026-11-10T00:00:00+00:00")
        cls.conn = rem.open_read_only(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def feature(self, oid, name):
        row = self.conn.execute("SELECT value_json FROM research_features WHERE observation_id=? AND "
                                "qualified_name=?", (oid, name)).fetchone()
        return json.loads(row[0]) if row and row[0] is not None else None

    def prov(self, oid, name):
        return self.conn.execute("SELECT * FROM remediation_feature_provenance WHERE observation_id=? AND "
                                 "qualified_name=?", (oid, name)).fetchone()

    def label_prov(self, oid):
        return self.conn.execute("SELECT * FROM remediation_label_provenance WHERE observation_id=?",
                                 (oid,)).fetchone()


class TestBuildAndVerify(Fixture):
    def test_independent_verification_passes(self):
        self.assertEqual(self.report["verification"]["status"], "PASS")
        result = ver.verify(self.out, self.source, ledger_path=self.ledger)
        self.assertEqual(result["status"], "PASS", [c for c in result["checks"] if c["status"] == "FAIL"])

    def test_source_unchanged_and_no_sidecars(self):
        self.assertEqual(rem.sha256_file(self.source), self.source_hash)
        self.assertEqual(self.report["source_sha256_after"], self.source_hash)
        for suffix in ("-wal", "-shm", "-journal"):
            self.assertFalse(os.path.exists(self.out + suffix))
        self.assertFalse(os.path.exists(self.out + ".building"))

    def test_integrity(self):
        self.assertEqual(self.report["integrity_check"], "ok")


class TestPointInTimeFeatures(Fixture):
    def test_nvda_case_uses_the_last_published_close(self):
        self.assertAlmostEqual(self.feature(NVDA, "market.return_1d"), 0.014847, places=6)
        self.assertNotAlmostEqual(self.feature(NVDA, "market.return_1d"), -0.015128, places=4)
        prov = self.prov(NVDA, "market.return_1d")
        self.assertEqual(prov[5], ny_stamp(date(2026, 8, 31)))          # latest input = 31 Aug
        self.assertLessEqual(prov[6], "2026-09-01T12:50:57+00:00")

    def test_contaminated_t7_values_are_gone(self):
        names = ",".join("?" for _ in rem.RECOMPUTED_FEATURES)
        stale = self.conn.execute(f"SELECT COUNT(*) FROM research_features WHERE value_json = '999.0' "
                                  f"AND qualified_name IN ({names})", rem.RECOMPUTED_FEATURES).fetchone()[0]
        self.assertEqual(stale, 0)

    def test_after_close_volume_is_not_known_until_extended_hours_end(self):
        # The 4 Aug volume is 9e9; at 17:00 ET its close is published but
        # its (extended-hours) volume is not, so relative volume must not see it.
        rel = self.feature("obs-after", "liquidity.relative_volume_20d")
        self.assertIsNotNone(rel)
        self.assertLess(rel, 10.0)
        # The 4 Aug CLOSE is used.
        self.assertEqual(self.prov("obs-after", "market.return_1d")[5], ny_stamp(date(2026, 8, 4)))

    def test_mixed_minute_and_daily_inputs_for_phase6(self):
        prov = self.prov("obs-intraday", "volatility.pre_volatility")
        latest = datetime.fromisoformat(prov[5])
        self.assertEqual(latest, datetime(2026, 8, 4, 14, 4, tzinfo=UTC))   # 14:04 bar closes 14:05
        self.assertLessEqual(datetime.fromisoformat(prov[6]), datetime(2026, 8, 4, 14, 5, tzinfo=UTC))
        # The same day's daily candle (close 20:15Z) is NOT a phase-8 input.
        self.assertEqual(self.prov("obs-intraday", "market.return_1d")[5], ny_stamp(date(2026, 8, 3)))

    def test_insufficient_history_is_an_explicit_null(self):
        self.assertIsNone(self.feature("obs-early", "market.return_60d"))
        self.assertEqual(self.prov("obs-early", "market.return_60d")[2], "recomputed_null")

    def test_crypto_day_bar_known_only_after_its_utc_day(self):
        prov = self.prov("obs-crypto", "market.return_1d")
        self.assertEqual(prov[5], "2026-08-04T00:00:00+00:00")             # 5 Aug bar not yet closed

    def test_non_candle_features_copied_and_known_defects_flagged(self):
        self.assertEqual(self.feature(NVDA, "sentiment.mean_7d"), 0.25)
        self.assertEqual(self.prov(NVDA, "sentiment.mean_7d")[2], "copied_unaffected")
        self.assertEqual(self.prov(NVDA, "event.days_since_last")[2], "copied_known_defect")


class TestProtectedD20(Fixture):
    def test_predictor_withheld_inside_the_window(self):
        self.assertIsNone(self.feature("obs-protected", rem.PROTECTED_FEATURE))
        self.assertEqual(self.prov("obs-protected", rem.PROTECTED_FEATURE)[2], "withheld_protected_d20")

    def test_predictor_recomputed_outside_the_window(self):
        self.assertIsNotNone(self.feature("obs-after", rem.PROTECTED_FEATURE))

    def test_no_d5_or_d20_label_survives(self):
        names = {r[0] for r in self.conn.execute("SELECT DISTINCT name FROM research_labels")}
        self.assertEqual(names, {"d1.raw_return", "d1.abnormal_return"})

    def test_missing_protected_window_refuses_before_writing(self):
        bad = os.path.join(self.dir, "empty_ledger.jsonl")
        open(bad, "w").close()
        out = os.path.join(self.dir, "never.db")
        with self.assertRaises(RuntimeError):
            rem.build(self.source, out, REPO, expected_sha256=self.source_hash, ledger_path=bad)
        self.assertFalse(os.path.exists(out + ".building"))


class TestLabels(Fixture):
    def test_one_definition_only(self):
        versions = self.conn.execute("SELECT DISTINCT label_version FROM research_labels").fetchall()
        self.assertEqual(versions, [("pit-session-v1",)])

    def test_every_observation_has_a_label_row_and_a_reason(self):
        for oid, _, _ in OBSERVATIONS:
            prov = self.label_prov(oid)
            self.assertIsNotNone(prov, oid)
            self.assertTrue(prov[4] == 1 or prov[5], oid)

    def test_exclusions_are_named(self):
        self.assertIn("reaction session", self.label_prov("obs-intraday")[5])
        self.assertIn("crypto", self.label_prov("obs-crypto")[5])
        value = self.conn.execute("SELECT value_json FROM research_labels WHERE observation_id='obs-crypto' "
                                  "AND name='d1.abnormal_return'").fetchone()[0]
        self.assertEqual(json.loads(value), None)

    def test_nvda_label_sessions(self):
        prov = self.label_prov(NVDA)
        self.assertEqual(prov[4], 1)
        self.assertEqual((prov[7], prov[6], prov[8]), ("2026-08-31", "2026-09-01", "2026-09-02"))
        self.assertAlmostEqual(prov[18], round(224.41 / 220.78 - 1, 6))

    def test_both_legs_aligned(self):
        for oid, _, _ in OBSERVATIONS:
            prov = self.label_prov(oid)
            if prov[4] == 1:
                self.assertEqual(prov[10], prov[15])
                self.assertEqual(prov[12], prov[17])


class TestReproducibilityAndSafety(Fixture):
    def test_second_build_has_the_same_logical_fingerprint(self):
        out = os.path.join(self.dir, "pit_again.db")
        again = rem.build(self.source, out, REPO, expected_sha256=self.source_hash,
                          ledger_path=self.ledger, created_at="2030-01-01T00:00:00+00:00")
        self.assertEqual(again["fingerprint"]["logical_fingerprint"],
                         self.report["fingerprint"]["logical_fingerprint"])

    def test_existing_output_is_refused(self):
        with self.assertRaises(rem.BuildRefused):
            rem.build(self.source, self.out, REPO, expected_sha256=self.source_hash, ledger_path=self.ledger)

    def test_existing_temp_is_refused(self):
        out = os.path.join(self.dir, "has_temp.db")
        open(out + ".building", "w").close()
        with self.assertRaises(rem.BuildRefused):
            rem.build(self.source, out, REPO, expected_sha256=self.source_hash, ledger_path=self.ledger)

    def test_wrong_source_hash_is_refused(self):
        with self.assertRaises(rem.BuildRefused):
            rem.build(self.source, os.path.join(self.dir, "x.db"), REPO, expected_sha256="0" * 64,
                      ledger_path=self.ledger)

    def test_failed_verification_keeps_the_temp_and_publishes_nothing(self):
        out = os.path.join(self.dir, "fails.db")
        with mock.patch.object(ver, "verify", return_value={"status": "FAIL", "fail_count": 1, "checks": [{}]}):
            with self.assertRaises(rem.BuildRefused):
                rem.build(self.source, out, REPO, expected_sha256=self.source_hash, ledger_path=self.ledger)
        self.assertFalse(os.path.exists(out))
        self.assertTrue(os.path.exists(out + ".building"))

    def test_source_is_never_writable(self):
        conn = rem.open_read_only(self.source)
        with self.assertRaises(sqlite3.OperationalError):
            conn.execute("DELETE FROM research_labels")
        conn.close()


class TestVerifierCatchesTampering(Fixture):
    def tampered(self, sql, params=()):
        path = os.path.join(self.dir, f"tampered_{abs(hash(sql))}.db")
        shutil.copyfile(self.out, path)
        conn = sqlite3.connect(path)
        conn.execute(sql, params)
        conn.commit()
        conn.close()
        return ver.verify(path, self.source, ledger_path=self.ledger)

    def failed(self, result):
        return {c["check"] for c in result["checks"] if c["status"] == "FAIL"}

    def test_reinserting_the_contaminated_nvda_value_fails(self):
        result = self.tampered("UPDATE research_features SET value_json='-0.015128' WHERE observation_id=? "
                               "AND qualified_name='market.return_1d'", (NVDA,))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("recomputed features independently re-performed", self.failed(result))

    def test_a_changed_label_fails(self):
        result = self.tampered("UPDATE research_labels SET value_json='0.5' WHERE observation_id=? "
                               "AND name='d1.abnormal_return'", (NVDA,))
        self.assertIn("label values and sessions independently reconstructed", self.failed(result))

    def test_a_second_label_version_fails(self):
        result = self.tampered("UPDATE research_labels SET label_version='v1' WHERE observation_id=?", (NVDA,))
        self.assertIn("exactly one label version", self.failed(result))

    def test_an_unwithheld_protected_value_fails(self):
        result = self.tampered("UPDATE research_features SET value_json='0.1' WHERE observation_id="
                               "'obs-protected' AND qualified_name='market.return_60d'")
        self.assertIn("protected predictor withheld inside its window", self.failed(result))

    def test_a_wrong_availability_row_fails(self):
        result = self.tampered("UPDATE pit_candle_availability SET close_available_at='2026-09-01T04:00:00+00:00' "
                               "WHERE instrument_id='us_and_intl-nvda' AND timestamp=?",
                               (ny_stamp(date(2026, 9, 1)),))
        self.assertIn("availability independently re-derived for every candle", self.failed(result))


class TestVerifierIndependence(unittest.TestCase):
    def test_verifier_imports_nothing_it_verifies(self):
        path = os.path.join(REPO, "src", "research", "td29_td30_verifier.py")
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add(node.module or "")
        self.assertFalse([m for m in modules if m.startswith("src")], modules)
        allowed = {"__future__", "hashlib", "json", "math", "os", "sqlite3", "statistics", "datetime",
                   "fractions", "typing", "zoneinfo"}
        self.assertTrue(modules <= allowed, modules - allowed)

    def test_explicit_calendar_agrees_with_the_rules_calendar(self):
        # From February 2025: the explicit table also lists 9 Jan 2025 (an
        # unscheduled national day of mourning), which a rules calendar
        # cannot know. T7's candles start 29 Oct 2025.
        cal = USEquityCalendar()
        self.assertFalse(ver.is_session(date(2025, 1, 9)))
        day = date(2025, 2, 1)
        while day <= ver.TABLE_END:
            rules = cal.session(day)
            self.assertEqual(ver.is_session(day), rules.is_trading_day, day)
            if rules.is_trading_day:
                self.assertEqual(ver.close_utc(day), rules.closes_at, day)
            day += timedelta(days=1)

    def test_outside_the_explicit_table_cannot_be_verified(self):
        # M03 (QB-250): the table now runs through 2028; the first day after it
        # is still refused rather than guessed.
        with self.assertRaises(ver.OutsideTable):
            ver.is_session(date(2029, 1, 2))


if __name__ == "__main__":
    unittest.main()
