"""
Computes Phase 6 event studies for every canonical event with a
resolvable instrument, reading prices exclusively from
price_candle_cache — never live from Polygon.

WHY THIS SCRIPT NEVER TOUCHES THE NETWORK
--------------------------------------------
cache_price_candles.py is the only piece of Phase 6 allowed to call
Polygon. This script is downstream of it by design: an event study is
a derived calculation that must be exactly reproducible from recorded
inputs (spec rules 11, 12). If this script fetched live prices, two
runs on different days could silently disagree about the same
historical event.

WINDOWS MIX TWO GRANULARITIES — HANDLED EXPLICITLY, NOT BY ACCIDENT
----------------------------------------------------------------------
DEFAULT_WINDOWS mixes MINUTES windows (wall-clock arithmetic) and
TRADING_DAYS windows (walked over a real session calendar). The
engine derives that calendar from `session_timestamps`, or — if the
caller omits it — from the candle series itself. Passing one merged
daily+minute candle series WITHOUT an explicit session_timestamps
would corrupt the day-window calendar: every minute bar would be
miscounted as its own "trading day".

This script avoids that by passing session_timestamps EXPLICITLY as
the daily-only timestamps, while still handing the engine a merged
daily+minute candle series for price lookups — so minute windows get
wall-clock precision and day windows get an honest session calendar,
at the same time, from the same call.

ONLY THE PRIMARY PARTICIPANT'S INSTRUMENT IS STUDIED
--------------------------------------------------------
Same scoping as cache_price_candles.py: a canonical event centers on
its primary participant. Secondary participants are not studied here.

SCOPE: build_study() OUTPUT ONLY
------------------------------------
This persists returns, volume, volatility, gap, and the quality
verdict — what build_study() itself computes. EventStudy's
cross-event fields (sector/peer/macro context, market regime,
confounders) come from separate engine methods that operate across
many studies at once; they are not part of this script. See
impact_schema.py's docstring for the same note.

SAFETY
------
- Schema creation is CREATE TABLE IF NOT EXISTS.
- price_candle_cache, events, and canonical_events are read-only
  inputs.
- --dry-run computes every study in memory and reports the outcome
  without writing.
- Re-running is safe: study ids are derived deterministically from
  (event_id, instrument_id), and every write is INSERT OR REPLACE.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db
from src.data_access.connection import open_pipeline_db
from src.data_access.impact_schema import initialize_impact_schema
from src.domain.impact_models import BenchmarkModel
from src.impact.engine import Candle, EventStudyEngine

# Reused from cache_price_candles.py rather than duplicated — same
# resolution logic, same anchor rule, same reserved benchmark key.
# Importing keeps the two scripts from silently drifting apart on
# what "the primary instrument" or "the anchor" means.
from scripts.cache_price_candles import (
    resolve_event_instruments, anchor_for_event, BENCHMARK_INSTRUMENT_ID,
)



def study_id_for(event_id: str, instrument_id: str) -> str:
    """Stable study id, so re-running rewrites rather than duplicates."""
    digest = hashlib.sha1(f"{event_id}|{instrument_id}".encode("utf-8")).hexdigest()
    return f"es-{digest[:16]}"


#: M03 (WP-3, QB-070): price-source rules. `all-sources` (the default) is the
#: legacy behaviour, unchanged. `research-sources-v1` (opt-in) reads only the
#: split-adjusted research source, so raw IBKR operational minute bars
#: (source 'ibkr_operational_archive', adjusted_close = close) can never be
#: merged into a study beside Polygon bars. Selecting it changes study inputs,
#: so it is a version, promoted only by the owner (OG-1).
PRICE_SOURCE_RULES = {"all-sources": None, "research-sources-v1": ("polygon",)}

#: M04 (QB-078): what a study is a function of. `EventStudyEngine.build_study`
#: is pure apart from `computed_at`: the instrument's candle series (merged and
#: daily), the benchmark series, the anchor time, the ids, the price-source
#: rule and the CODE. Equal digests mean an equal study.
STUDY_INPUTS_RECIPE = "event-study-inputs-v1"
#: The code a study is a function of (M04 review F7): keyed on these paths'
#: committed trees, not on HEAD, so a dashboard or docs commit does not make
#: every study look new.
STUDY_CODE_PATHS = ("src/impact", "src/domain", "src/marketdata", "src/data_access/impact_schema.py",
                    "scripts/build_event_studies.py", "scripts/cache_price_candles.py")


def series_digest(candles: List[Candle], daily_timestamps: List[datetime]) -> str:
    """SHA-256 over every candle field the engine can read, and the session calendar."""
    h = hashlib.sha256(STUDY_INPUTS_RECIPE.encode("utf-8"))
    for c in candles:
        h.update(json.dumps([c.timestamp.isoformat(), c.open, c.high, c.low, c.close, c.adjusted_close,
                             c.volume, bool(getattr(c, "is_halted", False))]).encode("utf-8"))
        h.update(b"\n")
    h.update(b"|sessions|")
    for moment in daily_timestamps:
        h.update(moment.isoformat().encode("utf-8") + b"\n")
    return h.hexdigest()


def study_inputs_digest(canonical_event_id: str, instrument_id: str, anchor: Optional[datetime],
                        instrument_series: str, benchmark_series: str, price_sources: str,
                        code: str) -> str:
    payload = json.dumps({"recipe": STUDY_INPUTS_RECIPE, "event": canonical_event_id,
                          "instrument": instrument_id, "anchor": _iso(anchor),
                          "instrument_series": instrument_series, "benchmark_series": benchmark_series,
                          "benchmark_model": BenchmarkModel.MARKET_ADJUSTED.value,
                          "price_sources": price_sources, "code": code}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_candles(conn: sqlite3.Connection, instrument_id: str,
                 price_sources: str = "all-sources") -> Tuple[List[Candle], List[datetime]]:
    """
    Load one instrument's cached candles.

    Returns (merged, daily_timestamps):
      merged           — daily + minute candles combined, sorted by
                          time, for the engine's price lookups.
      daily_timestamps — daily-only timestamps, for session_timestamps
                          (see module docstring for why this must stay
                          separate from `merged`).
    """
    allowed = PRICE_SOURCE_RULES[price_sources]
    if allowed is None:
        rows = conn.execute("""
            SELECT interval, timestamp, open, high, low, close, adjusted_close, volume
            FROM price_candle_cache WHERE instrument_id = ? ORDER BY timestamp
        """, (instrument_id,)).fetchall()
    else:
        rows = conn.execute(f"""
            SELECT interval, timestamp, open, high, low, close, adjusted_close, volume
            FROM price_candle_cache WHERE instrument_id = ?
              AND source IN ({','.join('?' * len(allowed))}) ORDER BY timestamp
        """, (instrument_id, *allowed)).fetchall()

    merged: List[Candle] = []
    daily_timestamps: List[datetime] = []
    for interval, ts, o, h, l, c, adj, vol in rows:
        moment = datetime.fromisoformat(ts)
        candle = Candle(timestamp=moment, open_=o, high=h, low=l, close=c,
                        volume=vol, adjusted_close=adj)
        merged.append(candle)
        if interval == "1d":
            daily_timestamps.append(moment)
    return merged, daily_timestamps


def persist(conn: sqlite3.Connection, study) -> None:
    sid = study_id_for(study.event_id, study.instrument_id)
    gap = study.gap
    conn.execute("""
        INSERT OR REPLACE INTO event_studies (
            study_id, event_id, instrument_id, benchmark_id,
            event_time, publication_time, ingestion_time,
            market_visibility_earliest, market_visibility_latest, visibility_basis,
            is_direct, quality_level, quality_issues_json,
            observations_available, observations_expected,
            gap_occurred_during_session, gap_previous_close, gap_next_open,
            gap_return, gap_intraday_followthrough, computed_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        sid, study.event_id, study.instrument_id, study.benchmark_id,
        _iso(study.event_time), _iso(study.publication_time), _iso(study.ingestion_time),
        _iso(study.market_visibility_earliest), _iso(study.market_visibility_latest), study.visibility_basis,
        int(study.is_direct), study.quality.level.value, json.dumps([i.value for i in study.quality.issues]),
        study.quality.observations_available, study.quality.observations_expected,
        int(gap.occurred_during_session) if gap else None,
        str(gap.previous_close) if gap and gap.previous_close is not None else None,
        str(gap.next_open) if gap and gap.next_open is not None else None,
        gap.gap_return if gap else None,
        gap.intraday_followthrough if gap else None,
        _iso(study.computed_at),
    ))

    # M03 (QB-079): a rewritten study replaces its child rows WHOLE, in the
    # same transaction as the parent. The child writes below are keyed per
    # (study_id, window_name), so a window the new computation no longer
    # produces (e.g. a study that became UNUSABLE) used to survive with its
    # old values, and stage 6 still turned them into labels.
    for child in ("event_study_returns", "event_study_volume", "event_study_volatility"):
        conn.execute(f"DELETE FROM {child} WHERE study_id = ?", (sid,))

    for window_name, r in study.returns.items():
        conn.execute("""
            INSERT OR REPLACE INTO event_study_returns (
                study_id, window_name, method, price_before, price_after, raw_return,
                benchmark_id, benchmark_return, expected_return, abnormal_return,
                benchmark_model, quality_level, quality_issues_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            sid, window_name, r.method.value,
            str(r.price_before) if r.price_before is not None else None,
            str(r.price_after) if r.price_after is not None else None,
            r.raw_return, r.benchmark_id, r.benchmark_return, r.expected_return, r.abnormal_return,
            r.benchmark_model.value if r.benchmark_model else None,
            r.quality.level.value, json.dumps([i.value for i in r.quality.issues]),
        ))

    for window_name, v in study.volume.items():
        conn.execute("""
            INSERT OR REPLACE INTO event_study_volume (
                study_id, window_name, event_volume, baseline_mean_volume, baseline_std_volume,
                relative_volume, volume_zscore, quality_level, quality_issues_json
            ) VALUES (?,?,?,?,?,?,?,?,?)
        """, (sid, window_name, v.event_volume, v.baseline_mean_volume, v.baseline_std_volume,
              v.relative_volume, v.volume_zscore, v.quality.level.value,
              json.dumps([i.value for i in v.quality.issues])))

    for window_name, vo in study.volatility.items():
        conn.execute("""
            INSERT OR REPLACE INTO event_study_volatility (
                study_id, window_name, pre_volatility, post_volatility, volatility_change_pct,
                quality_level, quality_issues_json
            ) VALUES (?,?,?,?,?,?,?)
        """, (sid, window_name, vo.pre_volatility, vo.post_volatility, vo.volatility_change_pct,
              vo.quality.level.value, json.dumps([i.value for i in vo.quality.issues])))


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_db_arguments(parser)
    parser.add_argument("--limit", type=int, default=None,
                        help="Max events to study, newest first.")
    parser.add_argument("--price-sources", choices=sorted(PRICE_SOURCE_RULES), default="all-sources",
                        help="all-sources (default, unchanged) or research-sources-v1 (opt-in, M03 "
                             "QB-070): read only the split-adjusted research source, never raw "
                             "operational IBKR bars.")
    parser.add_argument("--incremental", action="store_true",
                        help="M04 (QB-078): skip a study whose stored inputs digest "
                             f"({STUDY_INPUTS_RECIPE}) equals this run's -- the result would be "
                             "identical; its first computed_at is kept. Never skips when the code "
                             "version is unknown. Without it every study is rebuilt (unchanged).")
    parser.add_argument("--apply", action="store_true",
                        help="Actually write. Without this the script is a dry run.")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"EROARE: baza nu exista: {args.db}")
        return 1

    # M03 (QB-189): shared helper over M02's resolve_db (same dry-run semantics).
    conn = open_pipeline_db(args.db, apply=args.apply, allow_protected=allow_from_args(args),
                            scratch=True)
    initialize_impact_schema(conn)

    event_instruments = resolve_event_instruments(conn)
    if args.limit:
        event_instruments = event_instruments[:args.limit]
    print(f"Evenimente de studiat: {len(event_instruments):,}")

    benchmark_candles, benchmark_sessions = load_candles(conn, BENCHMARK_INSTRUMENT_ID, args.price_sources)
    if not benchmark_candles:
        print("ATENTIE: niciun candle de benchmark (SPY) in cache. "
              "Randamentele ajustate la piata vor lipsi din toate studiile.")

    engine = EventStudyEngine()
    candle_cache: Dict[str, Tuple[List[Candle], List[datetime]]] = {}
    series_cache: Dict[str, str] = {}
    studies = []
    quality_counts: Counter = Counter()

    # M04 (QB-078): the anchors are read in one query, not one per event.
    anchors: Dict[str, Optional[str]] = {}
    wanted = sorted({row[0] for row in event_instruments})
    for start in range(0, len(wanted), 500):
        part = wanted[start:start + 500]
        for canonical_event_id, first_reported_at in conn.execute(
                "SELECT canonical_event_id, first_reported_at FROM canonical_events "
                f"WHERE canonical_event_id IN ({','.join('?' * len(part))})", part):
            anchors[canonical_event_id] = first_reported_at

    from src.research.code_version import code_version_of, is_known
    code = code_version_of(STUDY_CODE_PATHS)
    benchmark_series = series_digest(benchmark_candles, benchmark_sessions)
    stored_digests: Dict[str, str] = {}
    can_skip = bool(args.incremental and code and is_known(code))
    if args.incremental and not can_skip:
        print("INCREMENTAL: code version unknown -- nothing is skipped, every study is rebuilt.")
    if can_skip:
        stored_digests = dict(conn.execute(
            "SELECT i.study_id, i.inputs_digest FROM event_study_inputs i "
            "JOIN event_studies s ON s.study_id = i.study_id WHERE i.recipe = ?", (STUDY_INPUTS_RECIPE,)))
    skipped = 0

    for canonical_event_id, instrument_id, _ticker, _asset_class in event_instruments:
        anchor_publication = None
        first_reported_at = anchors.get(canonical_event_id)
        if first_reported_at:
            anchor_publication = datetime.fromisoformat(first_reported_at)

        if instrument_id not in candle_cache:
            candle_cache[instrument_id] = load_candles(conn, instrument_id, args.price_sources)
            series_cache[instrument_id] = series_digest(*candle_cache[instrument_id])
        candles, daily_timestamps = candle_cache[instrument_id]
        digest = study_inputs_digest(canonical_event_id, instrument_id, anchor_publication,
                                     series_cache[instrument_id], benchmark_series, args.price_sources, code)
        if can_skip and stored_digests.get(study_id_for(canonical_event_id, instrument_id)) == digest:
            skipped += 1
            continue

        study = engine.build_study(
            event_id=canonical_event_id,
            instrument_id=instrument_id,
            candles=candles,
            event_time=None,
            publication_time=anchor_publication,
            benchmark_id=BENCHMARK_INSTRUMENT_ID if benchmark_candles else None,
            benchmark_candles=benchmark_candles or None,
            benchmark_model=BenchmarkModel.MARKET_ADJUSTED,
            is_direct=True,
            session_timestamps=daily_timestamps,
        )
        studies.append((study, digest))
        quality_counts[study.quality.level.value] += 1

    print("Calitate studii:")
    for level, n in quality_counts.most_common():
        print(f"  {level:16s} {n:>6,}")

    usable = sum(1 for s, _d in studies if s.quality.level.value != "unusable")
    print(f"Studii utilizabile: {usable:,} / {len(studies):,}")
    if args.incremental:
        print(f"INCREMENTAL ({STUDY_INPUTS_RECIPE}): {skipped:,} studii neschimbate, sarite")

    if not args.apply:
        print("DRY RUN — nimic nu a fost scris. Adaugati --apply pentru a scrie.")
        conn.close()
        return 0

    recorded_at = datetime.now(timezone.utc).isoformat()
    for study, digest in studies:
        persist(conn, study)
        # M04 (QB-078): the inputs this study was computed from (same transaction).
        conn.execute("INSERT OR REPLACE INTO event_study_inputs "
                     "(study_id, inputs_digest, recipe, code_version, recorded_at) VALUES (?,?,?,?,?)",
                     (study_id_for(study.event_id, study.instrument_id), digest, STUDY_INPUTS_RECIPE,
                      code, recorded_at))
    conn.commit()
    conn.close()
    print(f"SCRIS: {len(studies):,} studii de impact")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        raise SystemExit(main())
