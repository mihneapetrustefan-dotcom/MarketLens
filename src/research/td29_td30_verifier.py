"""
src/research/td29_td30_verifier.py
-------------------------------------------
INDEPENDENT verifier for the TD-29/TD-30 research artifact.

INDEPENDENCE, STATED PRECISELY
-----------------------------------
This module imports only the Python standard library (plus zoneinfo).
It does NOT import src.marketdata (calendar, candle_availability),
src.impact (calculations, session_labels, engine), src.features, or the
remediation builder. A test asserts that by parsing this file.

* The NYSE calendar here is an EXPLICIT TABLE of the 2025-2028 sessions
  that differ from Mon-Fri 09:30-16:00 (holidays and early closes), not
  the rule-based calendar the builder uses. A date outside the table's
  years cannot be verified and FAILS.
* Every candle feature formula is re-implemented here from its written
  definition (src/features/library.py docstrings and calculations'
  documented rounding), not called.
* Labels are reconstructed from price_candle_cache directly.

What it shares with the builder, unavoidably: the SPECIFICATION (close
at 16:00/13:00 ET + 15 min, volume at 20:00 ET + 15 min, crypto +24 h,
minute +1 min; the pit-session-v1 semantics) and the input prices. It
therefore proves the artifact implements that specification on that
data. It does not prove the specification matches the provider beyond
the evidence in the TD-29 report, nor that the prices are true.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import statistics
from datetime import date, datetime, time, timedelta, timezone
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UTC = timezone.utc
MARGIN = timedelta(minutes=15)
VERIFIER_VERSION = "td29-td30-verifier-v1"

#: NYSE full-day closures, 2025-2028 (explicit; independent of rules).
#: M03 (WP-3, QB-250): extended past 2026-12-31 with the published 2027 and
#: 2028 NYSE holiday schedules (observed dates; 1 Jan 2028 is a Saturday and
#: is not observed). tests/safety/test_m03_data_correctness.py asserts the
#: table reaches at least 365 days beyond today and agrees, day by day, with
#: the rules calendar in src/marketdata/calendar.py.
NYSE_CLOSED = {
    date(2025, 1, 1), date(2025, 1, 9), date(2025, 1, 20), date(2025, 2, 17), date(2025, 4, 18),
    date(2025, 5, 26), date(2025, 6, 19), date(2025, 7, 4), date(2025, 9, 1), date(2025, 11, 27),
    date(2025, 12, 25),
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25),
    date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31),
    date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24),
    date(2028, 1, 17), date(2028, 2, 21), date(2028, 4, 14), date(2028, 5, 29), date(2028, 6, 19),
    date(2028, 7, 4), date(2028, 9, 4), date(2028, 11, 23), date(2028, 12, 25),
}
#: NYSE 13:00 ET closes, 2025-2028.
NYSE_EARLY = {date(2025, 7, 3), date(2025, 11, 28), date(2025, 12, 24),
              date(2026, 11, 27), date(2026, 12, 24),
              date(2027, 11, 26),
              date(2028, 7, 3), date(2028, 11, 24)}
TABLE_YEARS = (2025, 2026, 2027, 2028)
#: The last day the explicit table covers (QB-250 coverage test).
TABLE_END = date(2028, 12, 31)

PHASE8 = ("market.return_1d", "market.return_5d", "market.return_20d", "market.return_60d",
          "market.distance_from_ma20", "market.drawdown_60d", "volatility.realized_5d",
          "volatility.realized_20d", "volatility.percentile_20d", "liquidity.relative_volume_20d",
          "liquidity.volume_zscore_20d", "technical.rsi_14")
PHASE6 = ("volatility.pre_volatility", "liquidity.baseline_mean_volume", "liquidity.baseline_std_volume")
RECOMPUTED = PHASE8 + PHASE6
PROTECTED_FEATURE = "market.return_60d"
LABEL_VERSION = "pit-session-v1"
NVDA_OBSERVATION = "obs-8adbf7ace6e8b879"


# ==================================================================
# Independent calendar and availability
# ==================================================================

class OutsideTable(Exception):
    pass


def is_session(day: date) -> bool:
    if day.year not in TABLE_YEARS:
        raise OutsideTable(day)
    return day.weekday() < 5 and day not in NYSE_CLOSED


def close_utc(day: date) -> datetime:
    hour = 13 if day in NYSE_EARLY else 16
    return datetime(day.year, day.month, day.day, hour, 0, tzinfo=NY).astimezone(UTC)


def open_utc(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 9, 30, tzinfo=NY).astimezone(UTC)


def venue(instrument_id: str) -> str:
    if instrument_id.startswith("us_and_intl-") or instrument_id == "benchmark-spy":
        return "us"
    if instrument_id.startswith("crypto-"):
        return "crypto"
    return "other"


def avail(instrument_id: str, interval: str, stamp: datetime) -> Tuple[Optional[datetime], Optional[datetime]]:
    """(close_available_at, volume_available_at), or (None, None) when unresolvable."""
    stamp = stamp.astimezone(UTC)
    if interval == "1m":
        return stamp + timedelta(seconds=60), stamp + timedelta(seconds=60)
    if interval != "1d":
        return None, None
    v = venue(instrument_id)
    if v == "crypto":
        if (stamp.hour, stamp.minute, stamp.second) != (0, 0, 0):
            return None, None
        return stamp + timedelta(days=1), stamp + timedelta(days=1)
    if v == "us":
        local = stamp.astimezone(NY)
        if (local.hour, local.minute, local.second) != (0, 0, 0):
            return None, None
        day = local.date()
        if not is_session(day):
            return None, None
        volume = datetime(day.year, day.month, day.day, 20, 0, tzinfo=NY).astimezone(UTC)
        return close_utc(day) + MARGIN, volume + MARGIN
    return None, None


# ==================================================================
# Independent formulas
# ==================================================================

def r6(x: float) -> float:
    return round(x, 6)


def simple_return(a, b) -> Optional[float]:
    if a is None or b is None or a <= 0:
        return None
    return r6((b - a) / a)


def sample_variance_exact(values: Sequence[float]) -> Optional[Fraction]:
    """Exact rational sample variance: equal multisets give EQUAL results, whatever the order."""
    vals = [Fraction(v) for v in values if v is not None]
    if len(vals) < 2:
        return None
    mean = sum(vals) / len(vals)
    return sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)


def sample_std(values: Sequence[float]) -> Optional[float]:
    variance = sample_variance_exact(values)
    return None if variance is None else math.sqrt(variance)


def realized_vol(values: Sequence[float]) -> Optional[float]:
    """Sample stdev rounded to 6 dp -- the documented rounding of the realized-volatility definition."""
    std = sample_std(values)
    return None if std is None else r6(std)


def base_stats(values: Sequence[float]):
    vals = [v for v in values if v is not None]
    if not vals:
        return None, None
    mean = sum(vals) / len(vals)
    if len(vals) < 2:
        return mean, None
    return r6(mean), r6(sample_std(vals))


def phase8(prices: List[float], volumes: List[float]) -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {}

    def ret(n):
        return simple_return(prices[-(n + 1)], prices[-1]) if len(prices) >= n + 1 else None

    def vol(n):
        p = prices[-(n + 1):]
        if len(p) < n + 1:
            return None
        return realized_vol([simple_return(a, b) for a, b in zip(p, p[1:])])

    for n, name in ((1, "market.return_1d"), (5, "market.return_5d"), (20, "market.return_20d"),
                    (60, "market.return_60d")):
        out[name] = ret(n)
    if len(prices) >= 20:
        avg = sum(prices[-20:]) / 20
        out["market.distance_from_ma20"] = r6((prices[-1] - avg) / avg) if avg != 0 else None
    else:
        out["market.distance_from_ma20"] = None
    window = prices[-60:]
    out["market.drawdown_60d"] = (r6((window[-1] - max(window)) / max(window))
                                  if len(window) >= 2 and max(window) != 0 else None)
    out["volatility.realized_5d"] = vol(5)
    out["volatility.realized_20d"] = vol(20)
    if len(prices) >= 120:
        rets = [simple_return(a, b) for a, b in zip(prices, prices[1:])]
        # Ranked on the definition's 6-dp volatilities, computed from exact
        # variances, so equal windows tie exactly as they should.
        current = realized_vol(rets[-20:])
        rolling = [realized_vol(rets[i:i + 20]) for i in range(len(rets) - 20)]
        rolling = [r for r in rolling if r is not None]
        out["volatility.percentile_20d"] = (round(sum(1 for r in rolling if r < current) / len(rolling), 6)
                                            if current is not None and rolling else None)
    else:
        out["volatility.percentile_20d"] = None
    if len(volumes) >= 21:
        mean, std = base_stats(volumes[-21:-1])
        last = volumes[-1]
        out["liquidity.relative_volume_20d"] = round(last / mean, 4) if mean and mean > 0 else None
        out["liquidity.volume_zscore_20d"] = round((last - mean) / std, 4) if std and std > 0 else None
    else:
        out["liquidity.relative_volume_20d"] = out["liquidity.volume_zscore_20d"] = None
    p = prices[-15:]
    if len(p) >= 15:
        gains = [max(0.0, b - a) for a, b in zip(p, p[1:])]
        losses = [max(0.0, a - b) for a, b in zip(p, p[1:])]
        g, l = sum(gains) / len(gains), sum(losses) / len(losses)
        out["technical.rsi_14"] = (100.0 if g > 0 else 50.0) if l == 0 else round(100 - 100 / (1 + g / l), 4)
    else:
        out["technical.rsi_14"] = None
    return out


def close_enough(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


# ==================================================================
# Verification
# ==================================================================

class Report:
    def __init__(self):
        self.checks: List[Dict[str, Any]] = []

    def add(self, name: str, ok: bool, detail: Any = "") -> bool:
        self.checks.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": detail})
        return ok

    def result(self) -> Dict[str, Any]:
        fails = sum(1 for c in self.checks if c["status"] == "FAIL")
        return {"verifier": VERIFIER_VERSION, "status": "PASS" if fails == 0 else "FAIL",
                "fail_count": fails, "checks": self.checks}


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _ro(path: str) -> sqlite3.Connection:
    return sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)


def _dt(text):
    if text is None:
        return None
    d = datetime.fromisoformat(text)
    return d if d.tzinfo else d.replace(tzinfo=UTC)


DEFAULT_LEDGER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                              "research", "protected_tests", "ledger.jsonl")
PROTECTED_TEST_ID = "exp-d20-reversal-anchor-v2-protected"


class LedgerPathRefused(SystemExit):
    """Exit status 2, like src.safety.protected_paths.ProtectedPathError."""

    def __init__(self, message: str):
        super().__init__(2)
        self.message = message

    def __str__(self) -> str:
        return self.message


def _protected_category(path: str) -> Optional[str]:
    """
    Standard-library MIRROR of src.safety.protected_paths.protected_category.

    M03 (Phase 0 regression fix): M02 imported the shared guard here, which
    broke this module's rule that it imports nothing from `src`. The rules are
    therefore restated with `os` only; tests/safety/test_m03_regression_fixes.py
    asserts that this mirror and the shared guard classify every sample path
    identically, so the refusal is exactly as strict as before.
    """
    real = os.path.normcase(os.path.realpath(os.path.abspath(str(path))))
    lowered = [p.lower() for p in real.replace("\\", "/").split("/") if p]
    if not lowered:
        return None
    last = lowered[-1]
    for suffix in ("-wal", "-shm", "-journal"):
        if last.endswith(suffix):
            last = last[: -len(suffix)]
            break
    parent = lowered[-2] if len(lowered) >= 2 else ""
    if parent == "data" and last == "marketlens.db":
        return "canonical_db"
    if parent == "data" and last == "marketlens_corpus_v2.db":
        return "corpus_v2"
    for index in range(len(lowered) - 1):
        pair = (lowered[index], lowered[index + 1])
        if pair == ("data", "capture"):
            return "capture"
        if pair == ("research", "protected_tests"):
            return "ledger"
        if pair == ("docs", "recovery"):
            return "recovery"
    if any("marketlensrecovery" in part or "marketlensbackup" in part for part in lowered[:-1]):
        return "recovery"
    return None


def _hermetic_refusal(path: str, purpose: str) -> None:
    """Refuse a protected path while MARKETLENS_TEST_HERMETIC is exactly "1" (as hermetic_guard)."""
    if not path or os.environ.get("MARKETLENS_TEST_HERMETIC", "").strip() != "1":
        return
    category = _protected_category(path)
    if category is not None:
        raise LedgerPathRefused(f"hermetic test mode (MARKETLENS_TEST_HERMETIC=1): refusing to "
                                f"{purpose} the protected {category} path {path}")


def ledger_window(path: str):
    """Read the protected window straight from the ledger file (no shared code)."""
    _hermetic_refusal(path, purpose="read the protected-test ledger")   # M02/M03: refused under test
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            if entry.get("test_id") == PROTECTED_TEST_ID and entry.get("protected_window"):
                return tuple(_dt(x) for x in entry["protected_window"])
    return None


def verify(artifact_path: str, source_path: str, expected_source_sha256: Optional[str] = None,
           ledger_path: Optional[str] = None) -> Dict[str, Any]:
    rep = Report()
    source_hash = _sha(source_path)
    if expected_source_sha256:
        rep.add("source hash matches expected", source_hash == expected_source_sha256, source_hash)
    art = _ro(artifact_path)
    src = _ro(source_path)
    try:
        from_ledger = ledger_window(ledger_path or DEFAULT_LEDGER)
        rep.add("artifact's protected window equals the ledger's", from_ledger == _protected_window(art),
                [w.isoformat() for w in from_ledger] if from_ledger else None)
        _verify(rep, art, src)
    finally:
        art.close()
        src.close()
    rep.add("source hash unchanged by verification", _sha(source_path) == source_hash, source_hash)
    return rep.result()


def _verify(rep: Report, art: sqlite3.Connection, src: sqlite3.Connection) -> None:
    rep.add("sqlite integrity_check", art.execute("PRAGMA integrity_check").fetchone()[0] == "ok")

    # ---------------- copied data unchanged --------------------------
    obs_a = sorted(art.execute("SELECT * FROM research_observations").fetchall())
    obs_s = sorted(src.execute("SELECT * FROM research_observations").fetchall())
    rep.add("research_observations identical to source", obs_a == obs_s, f"{len(obs_a)} rows")
    marks = ",".join("?" for _ in RECOMPUTED)
    copied_a = sorted(art.execute(f"SELECT * FROM research_features WHERE qualified_name NOT IN ({marks})",
                                  RECOMPUTED).fetchall())
    copied_s = sorted(src.execute(f"SELECT * FROM research_features WHERE qualified_name NOT IN ({marks})",
                                  RECOMPUTED).fetchall())
    rep.add("non-candle features identical to source", copied_a == copied_s, f"{len(copied_a)} rows")
    for table in ("price_candle_cache", "canonical_events", "canonical_event_reports", "event_studies",
                  "event_study_returns", "articles", "instruments"):
        a = art.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        s = src.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        rep.add(f"{table} row count unchanged", a == s, f"{a} vs {s}")
    candle_digest = lambda c: hashlib.sha256("\n".join(repr(r) for r in c.execute(
        "SELECT * FROM price_candle_cache ORDER BY instrument_id, interval, timestamp")).encode()).hexdigest()
    rep.add("price_candle_cache content identical to source", candle_digest(art) == candle_digest(src))

    # ---------------- candle availability ----------------------------
    candles: Dict[str, List[Tuple[str, datetime, Optional[float], Optional[float]]]] = {}
    stored_av = {(r[0], r[1], r[2]): r for r in art.execute("SELECT * FROM pit_candle_availability")}
    mismatches, outside, total = 0, 0, 0
    for iid, interval, ts, close, adj, volume in art.execute(
            "SELECT instrument_id, interval, timestamp, close, adjusted_close, volume FROM price_candle_cache"):
        total += 1
        stamp = _dt(ts)
        try:
            c_at, v_at = avail(iid, interval, stamp)
        except OutsideTable:
            outside += 1
            continue
        row = stored_av.get((iid, interval, ts))
        if row is None or _dt(row[3]) != c_at or _dt(row[4]) != v_at:
            mismatches += 1
        candles.setdefault(iid, []).append((interval, stamp, adj if adj is not None else close, volume))
    rep.add("availability row for every candle", len(stored_av) == total, f"{len(stored_av)} / {total}")
    rep.add("candle dates inside the verifier's explicit calendar", outside == 0, outside)
    rep.add("availability independently re-derived for every candle", mismatches == 0,
            f"{mismatches} mismatches of {total}")
    for iid in candles:
        candles[iid].sort(key=lambda c: c[1])

    # ---------------- features ---------------------------------------
    observations = art.execute("SELECT observation_id, instrument_id, information_cutoff FROM "
                               "research_observations ORDER BY observation_id").fetchall()
    stored = {(r[0], r[1]): r for r in art.execute(
        f"SELECT observation_id, qualified_name, value_json FROM research_features "
        f"WHERE qualified_name IN ({marks})", RECOMPUTED)}
    prov = {(r[0], r[1]): r for r in art.execute("SELECT * FROM remediation_feature_provenance")}
    window = _protected_window(art)

    value_mismatch, post_cutoff, not_tight, contaminated_differs, missing_rows = 0, 0, 0, 0, 0
    withheld_ok, withheld_bad = 0, 0
    examples = []
    for oid, iid, cut in observations:
        cutoff = _dt(cut)
        series = candles.get(iid, [])
        daily = [c for c in series if c[0] == "1d"]
        known = [c for c in daily if avail(iid, "1d", c[1])[0] is not None and avail(iid, "1d", c[1])[0] <= cutoff]
        prices = [c[2] for c in known if c[2] is not None]
        volumes = [c[3] for c in known
                   if c[3] is not None and avail(iid, "1d", c[1])[1] <= cutoff]
        expected = phase8(prices, volumes)
        # The pre-fix (stamp-based) set, to show what changed.
        stamp_known = [c for c in daily if c[1] <= cutoff]
        old = phase8([c[2] for c in stamp_known if c[2] is not None],
                     [c[3] for c in stamp_known if c[3] is not None])
        in_window = window is not None and window[0] <= cutoff <= window[1]
        for name in PHASE8:
            row = stored.get((oid, name))
            if row is None:
                missing_rows += 1
                continue
            value = json.loads(row[2]) if row[2] is not None else None
            if name == PROTECTED_FEATURE and in_window:
                status = prov.get((oid, name), (None, None, None))[2]
                if value is None and status == "withheld_protected_d20":
                    withheld_ok += 1
                else:
                    withheld_bad += 1
                continue
            if not close_enough(value, expected[name]):
                value_mismatch += 1
                if len(examples) < 5:
                    examples.append((oid, name, value, expected[name]))
            if name != PROTECTED_FEATURE and not close_enough(old[name], expected[name]):
                contaminated_differs += 1
        # Structural: the latest input candle was available, and the next was not.
        p = prov.get((oid, "market.return_1d"))
        if p is not None and p[5] is not None:
            latest_stamp = _dt(p[5])
            if avail(iid, "1d", latest_stamp)[0] is None or avail(iid, "1d", latest_stamp)[0] > cutoff:
                post_cutoff += 1
            later = [c for c in daily if c[1] > latest_stamp and c[1] <= cutoff]
            if any(avail(iid, "1d", c[1])[0] is not None and avail(iid, "1d", c[1])[0] <= cutoff for c in later):
                not_tight += 1

        # Phase-6
        merged = []
        for interval, stamp, price, volume in series:
            if stamp > cutoff:
                continue
            c_at, v_at = avail(iid, interval, stamp)
            if c_at is None or c_at > cutoff:
                continue
            merged.append((stamp, price, volume if v_at <= cutoff else None))
        merged.sort(key=lambda m: m[0])
        if len(merged) >= 20:
            ps = [m[1] for m in merged if m[1] is not None]
            exp6 = {"volatility.pre_volatility": realized_vol([simple_return(a, b) for a, b in zip(ps, ps[1:])])}
            mean, std = base_stats([m[2] for m in merged if m[2] is not None])
            exp6["liquidity.baseline_mean_volume"], exp6["liquidity.baseline_std_volume"] = mean, std
        else:
            exp6 = {n: None for n in PHASE6}
        for name in PHASE6:
            row = stored.get((oid, name))
            if row is None:
                missing_rows += 1
                continue
            value = json.loads(row[2]) if row[2] is not None else None
            if not close_enough(value, exp6[name]):
                value_mismatch += 1
                if len(examples) < 5:
                    examples.append((oid, name, value, exp6[name]))

    rep.add("every recomputed feature row present", missing_rows == 0, missing_rows)
    rep.add("recomputed features independently re-performed", value_mismatch == 0,
            {"mismatches": value_mismatch, "examples": examples})
    rep.add("no post-cutoff candle is the latest feature input", post_cutoff == 0, post_cutoff)
    rep.add("no available candle was over-excluded", not_tight == 0, not_tight)
    rep.add("protected predictor withheld inside its window", withheld_bad == 0,
            {"withheld": withheld_ok, "violations": withheld_bad})
    rep.add("protected window readable from the artifact", window is not None,
            [w.isoformat() for w in window] if window else None)
    rep.add("TD-29 changed values (informational, must be > 0)", contaminated_differs > 0, contaminated_differs)

    # NVDA, by name
    nv = stored.get((NVDA_OBSERVATION, "market.return_1d"))
    nv_value = json.loads(nv[2]) if nv and nv[2] is not None else None
    rep.add("NVDA obs-8adbf7ace6e8b879 return_1d is not the contaminated -0.015128",
            nv_value is not None and not close_enough(nv_value, -0.015128), nv_value)
    rep.add("NVDA return_1d equals close(31 Aug)/close(28 Aug)-1", close_enough(nv_value, 0.014847), nv_value)

    # ---------------- labels -----------------------------------------
    versions = art.execute("SELECT DISTINCT label_version FROM research_labels").fetchall()
    names = art.execute("SELECT DISTINCT name FROM research_labels ORDER BY 1").fetchall()
    rep.add("exactly one label version", versions == [(LABEL_VERSION,)], versions)
    rep.add("only d1 labels present", [n[0] for n in names] == ["d1.abnormal_return", "d1.raw_return"], names)
    lprov = {r[0]: r for r in art.execute("SELECT * FROM remediation_label_provenance")}
    labels = {(r[0], r[1]): r[2] for r in art.execute("SELECT observation_id, name, value_json FROM research_labels")}
    spy = {c[1].astimezone(NY).date(): c[2] for c in candles.get("benchmark-spy", []) if c[0] == "1d"}
    elig_mismatch, value_bad, timing_bad, missing = 0, 0, 0, 0
    lexamples = []
    for oid, iid, cut in observations:
        cutoff = _dt(cut)
        exp = _expected_label(iid, cutoff, candles.get(iid, []), spy)
        row = lprov.get(oid)
        if row is None or (oid, "d1.abnormal_return") not in labels or (oid, "d1.raw_return") not in labels:
            missing += 1
            continue
        if bool(row[4]) != exp["eligible"]:
            elig_mismatch += 1
            if len(lexamples) < 5:
                lexamples.append((oid, row[5], exp))
            continue
        stored_abn = json.loads(labels[(oid, "d1.abnormal_return")])
        stored_raw = json.loads(labels[(oid, "d1.raw_return")])
        if not exp["eligible"]:
            if stored_abn is not None or stored_raw is not None:
                value_bad += 1
            continue
        if not (close_enough(stored_raw, exp["raw"]) and close_enough(stored_abn, exp["abnormal"])
                and row[7] == exp["base"].isoformat() and row[8] == exp["outcome"].isoformat()):
            value_bad += 1
            if len(lexamples) < 5:
                lexamples.append((oid, stored_raw, stored_abn, exp))
        base_av = _dt(row[10])
        if not (base_av <= cutoff < open_utc(exp["r0"]) and _dt(row[15]) == base_av
                and _dt(row[12]) > cutoff and _dt(row[17]) == _dt(row[12])):
            timing_bad += 1
    rep.add("label row and provenance for every observation", missing == 0, missing)
    rep.add("label eligibility independently reconstructed", elig_mismatch == 0,
            {"mismatches": elig_mismatch, "examples": lexamples})
    rep.add("label values and sessions independently reconstructed", value_bad == 0, value_bad)
    rep.add("both legs: base published before cutoff, outcome after, same sessions", timing_bad == 0, timing_bad)

    # ---------------- referential ------------------------------------
    for table in ("research_features", "research_labels", "remediation_feature_provenance",
                  "remediation_label_provenance"):
        orphans = art.execute(f"SELECT COUNT(*) FROM {table} t LEFT JOIN research_observations o "
                              f"ON o.observation_id = t.observation_id WHERE o.observation_id IS NULL").fetchone()[0]
        rep.add(f"{table}: no orphaned observation ids", orphans == 0, orphans)
    unresolved_events = art.execute(
        "SELECT COUNT(*) FROM research_observations o LEFT JOIN canonical_events c "
        "ON c.canonical_event_id = o.event_id WHERE c.canonical_event_id IS NULL").fetchone()[0]
    rep.add("every observation's event_id resolves to a canonical event", unresolved_events == 0, unresolved_events)
    unprov = art.execute("SELECT COUNT(*) FROM research_features f LEFT JOIN remediation_feature_provenance p "
                         "ON p.observation_id = f.observation_id AND p.qualified_name = f.qualified_name "
                         "WHERE p.observation_id IS NULL").fetchone()[0]
    extra = art.execute("SELECT COUNT(*) FROM remediation_feature_provenance p LEFT JOIN research_features f "
                        "ON p.observation_id = f.observation_id AND p.qualified_name = f.qualified_name "
                        "WHERE f.observation_id IS NULL").fetchone()[0]
    rep.add("feature provenance 1:1 with feature rows", unprov == 0 and extra == 0, (unprov, extra))


def _protected_window(art: sqlite3.Connection):
    row = art.execute("SELECT value FROM remediation_run WHERE key = 'build_report'").fetchone()
    if not row:
        return None
    window = json.loads(row[0]).get("protected_window")
    return (_dt(window[0]), _dt(window[1])) if window else None


def _expected_label(iid: str, cutoff: datetime, series, spy: Dict[date, float]) -> Dict[str, Any]:
    if venue(iid) != "us":
        return {"eligible": False}
    day = cutoff.astimezone(NY).date() - timedelta(days=1)
    r0 = None
    for _ in range(30):
        if is_session(day) and close_utc(day) + MARGIN > cutoff:
            r0 = day
            break
        day += timedelta(days=1)
    if r0 is None or open_utc(r0) <= cutoff:
        return {"eligible": False}
    base = r0 - timedelta(days=1)
    while not is_session(base):
        base -= timedelta(days=1)
    outcome = r0 + timedelta(days=1)
    while not is_session(outcome):
        outcome += timedelta(days=1)
    bars = {c[1].astimezone(NY).date(): c[2] for c in series if c[0] == "1d"}
    if base not in bars or outcome not in bars or base not in spy or outcome not in spy:
        return {"eligible": False}
    raw = simple_return(bars[base], bars[outcome])
    bench = simple_return(spy[base], spy[outcome])
    if raw is None or bench is None:
        return {"eligible": False}
    return {"eligible": True, "raw": raw, "abnormal": r6(raw - bench), "base": base, "outcome": outcome, "r0": r0}
