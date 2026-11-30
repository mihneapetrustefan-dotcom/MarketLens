"""
src/research/td29_td30_remediation.py
-------------------------------------------
Builds the point-in-time-correct research artifact (TD-29 + TD-30).

WHAT IT DOES
---------------
1. Verifies the T7 source hash, byte-copies it to a UNIQUE temporary
   file, and never opens T7 writable (reads use `mode=ro`).
2. Records the availability of all 162,341 cached candles
   (`pit_candle_availability`, src/marketdata/candle_availability.py).
3. Recomputes the 12 phase-8 candle features with the EXISTING feature
   definitions (src/features/library.py via FeatureEngine). Only the
   candles handed to the engine change: a daily candle is included only
   once its close is published, and its volume only once the day's
   extended-hours volume is complete. The engine's own stamp filter then
   has nothing left to leak.
4. Recomputes the 3 phase-6 statistics (pre_volatility, baseline mean/std
   volume) with the existing EventStudyEngine/calculations code over the
   same corrected merged known-set.
5. Replaces ALL legacy v1 labels with one definition, `pit-session-v1`
   d1 (src/impact/session_labels.py). Legacy labels stay in T7.
6. Writes row-level provenance distinguishing copied, recomputed,
   withheld and null values, plus a source inventory and table status.
7. Runs the INDEPENDENT verifier (src/research/td29_td30_verifier.py)
   against the temporary file, and renames it into place only if every
   check passes. A failed temp is kept as evidence.

THE PROTECTED D20 TEST
--------------------------
`market.return_60d` is the registered predictor of
`exp-d20-reversal-anchor-v2-protected`. Inside its protected window it
is WITHHELD -- never computed, stored as an explicit null with a reason.
T7's stored values of it are never read. Legacy d5/d20 labels are
deleted from the copy by name without being read.

DETERMINISM: the run id is derived from the input hash and rule
versions; the only wall-clock value is `remediation_run.created_at`,
which the logical fingerprint excludes by name.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.features.engine import FeatureContext, FeatureEngine
from src.features.library import build_default_registry
from src.impact import calculations as calc
from src.impact.engine import MIN_BASELINE_OBSERVATIONS, Candle, EventStudyEngine
from src.impact.session_labels import LABEL_DEFINITION, BENCHMARK_ID, DailyBar, resolve_session_label
from src.marketdata.candle_availability import (
    AVAILABILITY_RULE_VERSION, availability, close_known, volume_known,
)
from src.research import protected_ledger

REMEDIATION_VERSION = "td29-td30-remediation-v1"
FEATURE_SOURCE = "td29_pit_recompute_v1"
PHASE6_SOURCE = "td29_pit_recompute_v1_phase6"
EXPECTED_T7_SHA256 = "00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45"
PROTECTED_TEST_ID = "exp-d20-reversal-anchor-v2-protected"
PROTECTED_FEATURE = "market.return_60d"

PHASE8_CANDLE_FEATURES: Tuple[str, ...] = (
    "market.return_1d", "market.return_5d", "market.return_20d", "market.return_60d",
    "market.distance_from_ma20", "market.drawdown_60d",
    "volatility.realized_5d", "volatility.realized_20d", "volatility.percentile_20d",
    "liquidity.relative_volume_20d", "liquidity.volume_zscore_20d",
    "technical.rsi_14",
)
PHASE6_CANDLE_FEATURES: Tuple[str, ...] = (
    "volatility.pre_volatility", "liquidity.baseline_mean_volume", "liquidity.baseline_std_volume",
)
RECOMPUTED_FEATURES = PHASE8_CANDLE_FEATURES + PHASE6_CANDLE_FEATURES

#: Copied features with a KNOWN, unremediated defect. Copied so nothing
#: is silently dropped, flagged so nothing is silently trusted.
KNOWN_DEFECT_FEATURES = {
    "event.days_since_last": "TD-31: constant 0.0 (counts the event itself)",
    "event.independent_source_count": "TD-31: constant 0, a default rather than an observation",
    "event.confidence": "TD-32: fused final state; may include post-cutoff reports",
    "event.quality_confidence": "TD-32: fused final state; may include post-cutoff reports",
    "peer.relative_return_5d": "unavailable for every row (no entity_relationships)",
    "peer.dispersion_5d": "unavailable for every row (no entity_relationships)",
}

#: Status of every table in the new artifact.
TABLE_STATUS = {
    "research_features": "partially recomputed: 15 candle-derived features replaced (TD-29); "
                         "others copied, see remediation_feature_provenance",
    "research_labels": f"replaced: only d1 under {LABEL_DEFINITION}; all legacy v1 labels removed "
                       "(they remain in T7)",
    "event_studies": "copied legacy phase-6 output (anchor-v1); NOT point-in-time verified; "
                     "do not derive labels or features from it",
    "event_study_returns": "copied legacy anchor-v1 returns; NOT point-in-time verified (TD-30)",
    "event_study_volume": "copied legacy; baseline volumes superseded in research_features (TD-29)",
    "event_study_volatility": "copied legacy; pre_volatility superseded in research_features (TD-29)",
    "price_candle_cache": "copied unchanged (directly preserved from run #19); availability in "
                          "pit_candle_availability",
}


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def open_read_only(path: str) -> sqlite3.Connection:
    return sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value is not None else None


def _parse(text: Optional[str]) -> Optional[datetime]:
    if not text:
        return None
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


# ==================================================================
# Inputs
# ==================================================================

@dataclass
class CachedCandle:
    instrument_id: str
    interval: str
    timestamp: datetime
    close: Optional[float]
    adjusted_close: Optional[float]
    volume: Optional[float]

    @property
    def price(self) -> Optional[float]:
        return self.adjusted_close if self.adjusted_close is not None else self.close


@dataclass(frozen=True)
class _FeatureCandle:
    """What FeatureContext reads: .timestamp, .price, .volume."""
    timestamp: datetime
    price: Optional[float]
    volume: Optional[float]


def load_candles(conn: sqlite3.Connection) -> Dict[str, List[CachedCandle]]:
    out: Dict[str, List[CachedCandle]] = {}
    for iid, interval, ts, close, adjusted, volume in conn.execute(
            "SELECT instrument_id, interval, timestamp, close, adjusted_close, volume "
            "FROM price_candle_cache ORDER BY instrument_id, timestamp, interval"):
        out.setdefault(iid, []).append(CachedCandle(iid, interval, _parse(ts), close, adjusted, volume))
    return out


def protected_window(ledger_path: Optional[str] = None) -> Tuple[datetime, datetime]:
    """The registered protected window. Fails closed if it cannot be read."""
    entries = protected_ledger.read(ledger_path or protected_ledger.DEFAULT_LEDGER)
    for entry in entries:
        if entry.get("test_id") == PROTECTED_TEST_ID and entry.get("protected_window"):
            start, end = entry["protected_window"]
            return _parse(start), _parse(end)
    raise RuntimeError(f"protected window for {PROTECTED_TEST_ID} not found; refusing to build")


# ==================================================================
# Availability
# ==================================================================

def availability_rows(candles: Dict[str, List[CachedCandle]]):
    for iid in sorted(candles):
        for c in candles[iid]:
            av = availability(iid, c.interval, c.timestamp)
            yield (iid, c.interval, c.timestamp.isoformat(), _iso(av.close_available_at),
                   _iso(av.volume_available_at), _iso(av.session_close), av.rule,
                   "resolved" if av.resolved else "unresolved", av.reason)


# ==================================================================
# Phase-8 candle features (existing definitions, corrected inputs)
# ==================================================================

def known_daily_for_features(candles: Sequence[CachedCandle], cutoff: datetime
                             ) -> Tuple[List[_FeatureCandle], Optional[CachedCandle], int]:
    """
    Daily candles whose CLOSE was published by the cutoff; a volume not
    yet complete is withheld (None), never zero. Returns the list, the
    latest included candle, and how many stamp-known candles were held
    back.
    """
    out, latest, held_back = [], None, 0
    for c in candles:
        if c.interval != "1d" or c.timestamp > cutoff:
            continue
        av = availability(c.instrument_id, "1d", c.timestamp)
        if not close_known(av, cutoff):
            held_back += 1
            continue
        out.append(_FeatureCandle(c.timestamp, c.price, c.volume if volume_known(av, cutoff) else None))
        latest = c
    return out, latest, held_back


def recompute_phase8(engine: FeatureEngine, registry, instrument_id: str, cutoff: datetime,
                     candles: Sequence[CachedCandle], withhold_protected: bool) -> Dict[str, Any]:
    feature_candles, latest, held_back = known_daily_for_features(candles, cutoff)
    context = FeatureContext(cutoff=cutoff, instrument_id=instrument_id, candles=feature_candles)
    wanted = [f for f in PHASE8_CANDLE_FEATURES if not (withhold_protected and f == PROTECTED_FEATURE)]
    values = {}
    for feature_id in registry.resolution_order(wanted):
        if withhold_protected and feature_id == PROTECTED_FEATURE:
            continue
        fv = engine.compute_one(feature_id, context, use_cache=False)
        if fv is None:
            continue
        values[feature_id] = fv
        context.resolved[feature_id] = fv.value
    return {"values": values, "latest": latest, "held_back": held_back,
            "inputs": len(feature_candles)}


# ==================================================================
# Phase-6 statistics (existing code, corrected known-set)
# ==================================================================

def known_merged_for_phase6(candles: Sequence[CachedCandle], cutoff: datetime) -> List[Candle]:
    """The merged daily+minute view EventStudyEngine used, filtered by real availability."""
    known = []
    for c in candles:
        if c.timestamp > cutoff:
            continue
        av = availability(c.instrument_id, c.interval, c.timestamp)
        if not close_known(av, cutoff):
            continue
        known.append(Candle(timestamp=c.timestamp, close=c.close, adjusted_close=c.adjusted_close,
                            volume=c.volume if volume_known(av, cutoff) else None))
    return sorted(known, key=lambda c: c.timestamp)


def recompute_phase6(study_engine: EventStudyEngine, candles: Sequence[CachedCandle],
                     cutoff: datetime) -> Dict[str, Any]:
    known = known_merged_for_phase6(candles, cutoff)
    if len(known) < MIN_BASELINE_OBSERVATIONS:
        reason = f"insufficient history: {len(known)} known candles < {MIN_BASELINE_OBSERVATIONS}"
        return {"values": {n: None for n in PHASE6_CANDLE_FEATURES}, "reason": reason,
                "inputs": len(known), "latest": known[-1] if known else None}
    pre_vol = calc.realized_volatility(study_engine._series_returns(known))
    mean, std = calc.baseline_statistics([c.volume for c in known if c.volume is not None])
    return {"values": {"volatility.pre_volatility": pre_vol,
                       "liquidity.baseline_mean_volume": mean,
                       "liquidity.baseline_std_volume": std},
            "reason": "", "inputs": len(known), "latest": known[-1]}


# ==================================================================
# Schema for the new tables
# ==================================================================

NEW_SCHEMA = """
CREATE TABLE pit_candle_availability (
    instrument_id TEXT NOT NULL, interval TEXT NOT NULL, timestamp TEXT NOT NULL,
    close_available_at TEXT, volume_available_at TEXT, session_close TEXT,
    rule TEXT NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL,
    PRIMARY KEY (instrument_id, interval, timestamp));
CREATE TABLE remediation_feature_provenance (
    observation_id TEXT NOT NULL, qualified_name TEXT NOT NULL, status TEXT NOT NULL,
    reason TEXT NOT NULL, input_candles INTEGER, latest_input_timestamp TEXT,
    latest_input_close_available_at TEXT, stamp_known_held_back INTEGER,
    PRIMARY KEY (observation_id, qualified_name));
CREATE TABLE remediation_label_provenance (
    observation_id TEXT NOT NULL, label_definition TEXT NOT NULL, window_name TEXT NOT NULL,
    information_cutoff TEXT NOT NULL, eligible INTEGER NOT NULL, exclusion_reason TEXT NOT NULL,
    reaction_session TEXT, base_session TEXT, outcome_session TEXT,
    instrument_base_price REAL, instrument_base_available_at TEXT,
    instrument_outcome_price REAL, instrument_outcome_available_at TEXT,
    benchmark_id TEXT, benchmark_base_price REAL, benchmark_base_available_at TEXT,
    benchmark_outcome_price REAL, benchmark_outcome_available_at TEXT,
    raw_return REAL, benchmark_return REAL, abnormal_return REAL,
    PRIMARY KEY (observation_id, label_definition, window_name));
CREATE TABLE remediation_source_inventory (
    item TEXT PRIMARY KEY, path TEXT, sha256 TEXT, size_bytes INTEGER, role TEXT, provenance TEXT);
CREATE TABLE remediation_table_status (table_name TEXT PRIMARY KEY, status TEXT NOT NULL);
CREATE TABLE remediation_run (key TEXT PRIMARY KEY, value TEXT);
"""

#: Tables and columns the logical fingerprint skips, BY NAME.
VOLATILE = {"remediation_run": None, "remediation_source_inventory": {"path"}}
FINGERPRINT_TABLES = ("research_observations", "research_features", "research_labels",
                      "pit_candle_availability", "remediation_feature_provenance",
                      "remediation_label_provenance", "remediation_source_inventory",
                      "remediation_table_status")


def logical_fingerprint(conn: sqlite3.Connection) -> Dict[str, Any]:
    tables = {}
    outer = hashlib.sha256()
    for table in FINGERPRINT_TABLES:
        columns = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        skip = VOLATILE.get(table) or set()
        kept = [c for c in columns if c not in skip]
        rows = sorted(repr(tuple(r)) for r in conn.execute(
            f"SELECT {', '.join(kept)} FROM {table}"))
        digest = hashlib.sha256(("|".join(kept) + "\n" + "\n".join(rows)).encode("utf-8")).hexdigest()
        tables[table] = {"rows": len(rows), "sha256": digest}
        outer.update(f"{table}:{digest}\n".encode("utf-8"))
    return {"logical_fingerprint": outer.hexdigest(), "tables": tables,
            "excluded_by_name": {k: (sorted(v) if v else "whole table") for k, v in VOLATILE.items()}}


# ==================================================================
# Build
# ==================================================================

def _code_inventory(repo_root: str) -> List[Tuple[str, str]]:
    files = ["src/marketdata/candle_availability.py", "src/marketdata/calendar.py",
             "src/impact/session_labels.py", "src/impact/calculations.py", "src/impact/engine.py",
             "src/features/library.py", "src/features/engine.py",
             "src/research/td29_td30_remediation.py", "src/research/td29_td30_verifier.py"]
    return [(f, sha256_file(os.path.join(repo_root, f))) for f in files]


def populate(source: sqlite3.Connection, target: sqlite3.Connection, *,
             protected: Tuple[datetime, datetime], inventory: Sequence[Tuple],
             created_at: str) -> Dict[str, Any]:
    """Fill the copied database `target` from the read-only `source`. Returns the build report."""
    target.executescript(NEW_SCHEMA)
    candles = load_candles(source)

    # --- availability -------------------------------------------------
    av_rows = list(availability_rows(candles))
    target.executemany("INSERT INTO pit_candle_availability VALUES (?,?,?,?,?,?,?,?,?)", av_rows)
    av_counts = Counter((r[1], r[7]) for r in av_rows)
    unresolved_reasons = Counter(r[8] for r in av_rows if r[7] == "unresolved")

    observations = source.execute(
        "SELECT observation_id, instrument_id, information_cutoff FROM research_observations "
        "ORDER BY observation_id").fetchall()

    # --- coverage before (T7), excluding the protected predictor -------
    before = {}
    for name in RECOMPUTED_FEATURES:
        if name == PROTECTED_FEATURE:
            continue
        before[name] = source.execute(
            "SELECT COUNT(*), SUM(value_json IS NOT NULL AND value_json <> 'null') "
            "FROM research_features WHERE qualified_name = ?", (name,)).fetchone()

    # --- remove superseded rows, by NAME only (values never read) -----
    placeholders = ",".join("?" for _ in RECOMPUTED_FEATURES)
    target.execute(f"DELETE FROM research_features WHERE qualified_name IN ({placeholders})",
                   RECOMPUTED_FEATURES)
    legacy_labels = target.execute("SELECT COUNT(*) FROM research_labels").fetchone()[0]
    target.execute("DELETE FROM research_labels")

    registry = build_default_registry()
    engine = FeatureEngine(registry)
    study_engine = EventStudyEngine()
    feature_rows, prov_rows = [], []
    affected_observations = 0
    withheld = 0
    p_start, p_end = protected

    spy_bars = [DailyBar(c.timestamp, c.price) for c in candles.get(BENCHMARK_ID, []) if c.interval == "1d"]
    label_rows, label_prov = [], []
    exclusions = Counter()

    for oid, iid, cutoff_text in observations:
        cutoff = _parse(cutoff_text)
        inst = candles.get(iid, [])
        in_window = p_start <= cutoff <= p_end

        p8 = recompute_phase8(engine, registry, iid, cutoff, inst, withhold_protected=in_window)
        if p8["held_back"]:
            affected_observations += 1
        latest = p8["latest"]
        latest_av = availability(iid, "1d", latest.timestamp) if latest else None
        for name in PHASE8_CANDLE_FEATURES:
            if in_window and name == PROTECTED_FEATURE:
                withheld += 1
                feature_rows.append((oid, name, name.split(".")[0], "null", cutoff.isoformat(),
                                     FEATURE_SOURCE, "withheld: protected D20 predictor", "v1", 0))
                prov_rows.append((oid, name, "withheld_protected_d20",
                                  f"cutoff inside the {PROTECTED_TEST_ID} protected window; never computed",
                                  None, None, None, None))
                continue
            fv = p8["values"].get(name)
            value = fv.value if fv is not None else None
            feature_rows.append((oid, name, name.split(".")[0], json.dumps(value), cutoff.isoformat(),
                                 FEATURE_SOURCE, fv.calculation if fv else "", fv.feature_version if fv else "v1",
                                 0))
            prov_rows.append((oid, name, "recomputed_td29" if value is not None else "recomputed_null",
                              "" if value is not None else "insufficient point-in-time history",
                              p8["inputs"], _iso(latest.timestamp) if latest else None,
                              _iso(latest_av.close_available_at) if latest_av else None, p8["held_back"]))

        p6 = recompute_phase6(study_engine, inst, cutoff)
        last6 = p6["latest"]
        last6_av = availability(iid, "1m" if last6 is not None and _is_minute(inst, last6) else "1d",
                                last6.timestamp) if last6 else None
        for name in PHASE6_CANDLE_FEATURES:
            value = p6["values"][name]
            feature_rows.append((oid, name, name.split(".")[0], json.dumps(value), cutoff.isoformat(),
                                 PHASE6_SOURCE, "existing phase-6 statistic over the availability-corrected "
                                 "merged known view", "v1", 0))
            prov_rows.append((oid, name, "recomputed_td29" if value is not None else "recomputed_null",
                              p6["reason"] if value is None else "", p6["inputs"],
                              _iso(last6.timestamp) if last6 else None,
                              _iso(last6_av.close_available_at) if last6_av else None, None))

        # --- label ----------------------------------------------------
        bars = [DailyBar(c.timestamp, c.price) for c in inst if c.interval == "1d"]
        label = resolve_session_label(cutoff, iid, bars, spy_bars)
        exclusions[label.exclusion_reason or "eligible"] += 1
        calculation = (f"{LABEL_DEFINITION}: close(R1)/close(base)-1 [minus SPY over the same sessions for "
                       f"abnormal]; base = session before reaction session R0")
        measured = _iso(label.instrument_outcome_available_at)
        for name, value in (("d1.raw_return", label.raw_return), ("d1.abnormal_return", label.abnormal_return)):
            label_rows.append((oid, name, json.dumps(value if label.eligible else None), measured, "d1",
                               LABEL_DEFINITION, calculation))
        label_prov.append((oid, LABEL_DEFINITION, "d1", cutoff.isoformat(), int(label.eligible),
                           label.exclusion_reason, _d(label.reaction_session), _d(label.base_session),
                           _d(label.outcome_session), label.instrument_base_price,
                           _iso(label.instrument_base_available_at), label.instrument_outcome_price,
                           _iso(label.instrument_outcome_available_at), BENCHMARK_ID,
                           label.benchmark_base_price, _iso(label.benchmark_base_available_at),
                           label.benchmark_outcome_price, _iso(label.benchmark_outcome_available_at),
                           label.raw_return, label.benchmark_return, label.abnormal_return))

    target.executemany("INSERT INTO research_features VALUES (?,?,?,?,?,?,?,?,?)", feature_rows)

    # Copied features: provenance for every remaining row.
    recomputed = set(RECOMPUTED_FEATURES)
    for oid, name in target.execute(
            "SELECT observation_id, qualified_name FROM research_features ORDER BY 1, 2").fetchall():
        if name in recomputed:
            continue
        if name in KNOWN_DEFECT_FEATURES:
            prov_rows.append((oid, name, "copied_known_defect", KNOWN_DEFECT_FEATURES[name],
                              None, None, None, None))
        else:
            prov_rows.append((oid, name, "copied_unaffected",
                              "not candle-derived; copied verbatim from T7", None, None, None, None))
    target.executemany("INSERT INTO remediation_feature_provenance VALUES (?,?,?,?,?,?,?,?)", prov_rows)
    target.executemany("INSERT INTO research_labels VALUES (?,?,?,?,?,?,?)", label_rows)
    target.executemany("INSERT INTO remediation_label_provenance VALUES "
                       "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", label_prov)

    target.executemany("INSERT INTO remediation_source_inventory VALUES (?,?,?,?,?,?)", inventory)
    statuses = dict(TABLE_STATUS)
    for (name,) in source.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        statuses.setdefault(name, "copied unchanged from T7")
    for name in ("pit_candle_availability", "remediation_feature_provenance", "remediation_label_provenance",
                 "remediation_source_inventory", "remediation_table_status", "remediation_run"):
        statuses[name] = "new (TD-29/TD-30 remediation)"
    target.executemany("INSERT INTO remediation_table_status VALUES (?,?)", sorted(statuses.items()))

    after = {}
    for name in RECOMPUTED_FEATURES:
        after[name] = target.execute(
            "SELECT COUNT(*), SUM(value_json IS NOT NULL AND value_json <> 'null') "
            "FROM research_features WHERE qualified_name = ?", (name,)).fetchone()

    eligible_rows = [r for r in label_prov if r[4] == 1]
    report = {
        "remediation_version": REMEDIATION_VERSION,
        "availability_rule": AVAILABILITY_RULE_VERSION,
        "label_definition": LABEL_DEFINITION,
        "candles_inspected": len(av_rows),
        "candle_availability": {f"{k[0]}:{k[1]}": v for k, v in sorted(av_counts.items())},
        "unresolved_reasons": dict(unresolved_reasons),
        "observations": len(observations),
        "observations_with_stamp_known_daily_held_back": affected_observations,
        "protected_window": [p_start.isoformat(), p_end.isoformat()],
        "protected_feature_withheld_rows": withheld,
        "coverage_before_t7": {k: {"rows": v[0], "non_null": v[1] or 0} for k, v in before.items()},
        "coverage_after": {k: {"rows": v[0], "non_null": v[1] or 0} for k, v in after.items()},
        "legacy_labels_removed": legacy_labels,
        "label_exclusions": dict(sorted(exclusions.items())),
        "label_eligible": len(eligible_rows),
        "label_positive_abnormal": sum(1 for r in eligible_rows if r[20] is not None and r[20] > 0),
        "label_nonpositive_abnormal": sum(1 for r in eligible_rows if r[20] is not None and r[20] <= 0),
    }
    run_id = "rem-" + hashlib.sha256(json.dumps(
        [EXPECTED_T7_SHA256, REMEDIATION_VERSION, AVAILABILITY_RULE_VERSION, LABEL_DEFINITION]
    ).encode()).hexdigest()[:16]
    for key, value in (("run_id", run_id), ("created_at", created_at),
                       ("remediation_version", REMEDIATION_VERSION),
                       ("availability_rule", AVAILABILITY_RULE_VERSION),
                       ("label_definition", LABEL_DEFINITION),
                       ("build_report", json.dumps(report, sort_keys=True))):
        target.execute("INSERT INTO remediation_run VALUES (?,?)", (key, value))
    report["run_id"] = run_id
    return report


def _d(value) -> Optional[str]:
    return value.isoformat() if value is not None else None


def _is_minute(candles: Sequence[CachedCandle], known: Candle) -> bool:
    for c in candles:
        if c.timestamp == known.timestamp and c.interval == "1m":
            return True
    return False


class BuildRefused(RuntimeError):
    pass


def build(source_path: str, out_path: str, repo_root: str, *,
          expected_sha256: str = EXPECTED_T7_SHA256, ledger_path: Optional[str] = None,
          extra_inventory: Sequence[Tuple] = (), created_at: Optional[str] = None,
          verify: bool = True) -> Dict[str, Any]:
    """
    Build the artifact at `out_path` (which must not exist) from `source_path`.
    Atomic: written to `<out>.building`, verified, then renamed.
    """
    from src.research import td29_td30_verifier as verifier

    if os.path.exists(out_path):
        raise BuildRefused(f"output exists and will not be overwritten: {out_path}")
    temp = out_path + ".building"
    if os.path.exists(temp):
        raise BuildRefused(f"temporary path exists (kept evidence?): {temp}")
    source_before = sha256_file(source_path)
    if source_before != expected_sha256:
        raise BuildRefused(f"source hash {source_before} is not the expected {expected_sha256}")

    protected = protected_window(ledger_path)      # fail closed BEFORE anything is written

    shutil.copyfile(source_path, temp)
    if sha256_file(temp) != source_before:
        raise BuildRefused("byte copy does not match the source")

    ledger_file = ledger_path or protected_ledger.DEFAULT_LEDGER
    from src.safety.protected_paths import hermetic_guard
    hermetic_guard(ledger_file, purpose="hash the protected-test ledger")   # M02: refused under test
    inventory = [
        ("source_t7", os.path.basename(source_path), source_before, os.path.getsize(source_path),
         "sole data input (opened mode=ro)", "T7 research rebuild, PARTIALLY VERIFIED"),
        ("protected_ledger", "research/protected_tests/ledger.jsonl", sha256_file(ledger_file),
         os.path.getsize(ledger_file), "read for the protected window only", "git-tracked, append-only"),
    ] + [("code:" + f, f, h, None, "transformation code", "") for f, h in _code_inventory(repo_root)] \
      + list(extra_inventory)

    source = open_read_only(source_path)
    target = sqlite3.connect(temp)
    try:
        report = populate(source, target, protected=protected, inventory=inventory,
                          created_at=created_at or datetime.now(timezone.utc).isoformat())
        target.commit()
    finally:
        target.close()
        source.close()

    check = open_read_only(temp)
    try:
        integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
        report["integrity_check"] = integrity
        report["fingerprint"] = logical_fingerprint(check)
    finally:
        check.close()
    if integrity != "ok":
        raise BuildRefused(f"integrity_check failed: {integrity}; kept {temp}")

    if verify:
        result = verifier.verify(temp, source_path, ledger_path=ledger_path)
        report["verification"] = {"status": result["status"], "checks": len(result["checks"]),
                                  "fail": result["fail_count"]}
        if result["status"] != "PASS":
            raise BuildRefused(f"independent verification failed ({result['fail_count']} FAIL); kept {temp}")

    if sha256_file(source_path) != source_before:
        raise BuildRefused(f"SOURCE CHANGED during the build; kept {temp}")
    for suffix in ("-wal", "-shm", "-journal"):
        if os.path.exists(temp + suffix):
            raise BuildRefused(f"sidecar {temp + suffix} left behind; kept {temp}")
    if os.path.exists(out_path):
        raise BuildRefused(f"output appeared during the build; kept {temp}")
    os.rename(temp, out_path)
    report["artifact"] = {"path": out_path, "sha256": sha256_file(out_path),
                          "size_bytes": os.path.getsize(out_path)}
    report["source_sha256_before"] = source_before
    report["source_sha256_after"] = sha256_file(source_path)
    return report
