"""
Caches Polygon daily and minute candles for the primary instrument of
every canonical event, so EventStudyEngine never depends on a live API
call.

WHY CACHING AT ALL, GIVEN POLYGON'S FREE TIER HAS ~2 YEARS OF MINUTE
HISTORY (not yfinance's fragile 60 days)
----------------------------------------------------------------------
Reproducibility (spec rules 11, 12) does not stop mattering just
because the expiry window is longer. Even with two years of headroom,
a study computed today and recomputed in six months should read the
same recorded prices, not whatever the provider happens to return on
a second live call — a provider outage, a data revision, or eventual
expiry of that older window would otherwise change history. Caching
once and computing from the cache is what makes an event study exactly
as reproducible as any other derived table in this database.

RATE LIMIT SHAPES THIS SCRIPT'S STRUCTURE
--------------------------------------------
Polygon's free Basic tier allows 5 requests/minute (enforced by
PolygonConnector's built-in 12.5s pacing). With ~244 instruments this
script needs, a full run makes on the order of a few hundred requests
and can take one to several hours. That is why fetches are grouped:
ONE daily request per instrument covers baseline + all post-event
windows for every event on that instrument; minute requests are
grouped per (instrument, calendar day) so multiple events on the same
instrument the same day cost one request, not several.

price_cache_requests records which ranges have already been fetched —
including ranges that came back empty — so a re-run after adding new
events only fetches what is actually new.

ONLY THE PRIMARY PARTICIPANT DRIVES INSTRUMENT RESOLUTION
------------------------------------------------------------
A canonical event can have secondary participants; only the primary
one (spec-defined as the entity the event centers on) is used to pick
the instrument to study. This mirrors the same PRIMARY-vs-SECONDARY
distinction the extractor already establishes — not a new judgment
call invented here.

WHAT IS SKIPPED, AND WHY
----------------------------
BVB (Bucharest) instruments are skipped, honestly: Polygon's coverage
is US/global-listed equities, and this project's own yfinance
integration already documents the same gap. No fetch is attempted for
them; they are recorded as skipped so this is visible, not silent.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db
from src.data_access.connection import open_pipeline_db
from src.data_access.price_cache_schema import initialize_price_cache_schema
from src.impact.polygon_connector import FetchResult, PolygonConnector, normalize_ticker_for_polygon
from src.marketdata.candle_availability import availability
from src.pointintime.view import market_visibility_time


#: Trading-day baseline the event study engine requires, converted to
#: a calendar-day fetch window with margin for weekends/holidays.
#: 150 trading days ~ 220 calendar days; +30 days of headroom on top.
BASELINE_CALENDAR_DAYS = 250
#: Forward margin past the latest anchor, for the d1..d20 post-event
#: windows plus weekend/holiday slack.
FORWARD_CALENDAR_DAYS = 35
#: Minute-window margin around each anchor, wider than the largest
#: DEFAULT_WINDOWS minute offset (60) so edge candles are covered.
MINUTE_MARGIN = timedelta(minutes=65)


#: Reserved instrument_id for the market benchmark, used to key its
#: candles in the SAME price_candle_cache table as real instruments.
#: SPY is not in `instruments` — that table comes from the company
#: registry, and an index ETF is not a company — so it needs this
#: separate, explicit key rather than a fabricated company/security/
#: instrument chain (spec rule 3: no parallel data model without a
#: strong reason, and an ETF is not the same kind of thing as a
#: security tied to a company).
BENCHMARK_INSTRUMENT_ID = "benchmark-spy"
BENCHMARK_TICKER = "SPY"


def cache_benchmark(conn: sqlite3.Connection, connector: PolygonConnector,
                    all_anchors: List[datetime], dry_run: bool,
                    minute_anchors: Optional[List[datetime]] = None) -> Tuple[int, int, int, int]:
    """
    Cache SPY as the market benchmark, covering every event's window.

    Uses the SAME daily-per-range and minute-per-day logic as
    per-instrument caching, just keyed under BENCHMARK_INSTRUMENT_ID
    and spanning ALL events at once rather than one instrument's
    events — there is only one benchmark series, shared by everything.

    Returns (daily_calls, daily_rows, minute_calls, minute_rows).

    M08 P20 (TD-25): `minute_anchors` are the anchors that need minute bars
    (default: all of them). A display-only instrument added by
    --include-unstudied is anchored at "now"; no event study reads minute
    bars around it, and on Polygon's free plan a minute request for the
    current trading day is refused with HTTP 403 -- the SPY 403 logged on
    every full run. The caller passes only the event anchors.
    """
    if not all_anchors:
        return (0, 0, 0, 0)

    daily_calls = daily_rows = minute_calls = minute_rows = 0

    d_start = min(all_anchors) - timedelta(days=BASELINE_CALENDAR_DAYS)
    d_end = max(all_anchors) + timedelta(days=FORWARD_CALENDAR_DAYS)
    # M03 (WP-3, QB-068): the benchmark uses the SAME incremental plan as an
    # instrument. Its end lay in the future, so the whole SPY range was
    # refetched and compared on every run, and one session revised by more
    # than the tolerance (a partial bar, a provider revision) opened a
    # permanent SPY vintage that froze every abnormal return. A benchmark
    # vintage now also needs SPLIT-SIZED evidence (BENCHMARK_SPLIT_EVIDENCE).
    run_now = datetime.now(timezone.utc)
    plan = plan_daily_fetch(conn, BENCHMARK_INSTRUMENT_ID, d_start, d_end, run_now)
    if plan is not None:
        daily_calls += 1
        if not dry_run:
            fetch_start, fetch_end, incremental = plan
            outcome, n = refresh_daily(conn, connector, BENCHMARK_INSTRUMENT_ID, BENCHMARK_TICKER,
                                       d_start, fetch_start, fetch_end, incremental, run_now,
                                       min_break=BENCHMARK_SPLIT_EVIDENCE)
            if outcome == "basis_break":
                print(f"  BASIS BREAK {BENCHMARK_INSTRUMENT_ID}: {n} bar(s) kept in "
                      f"price_candle_vintages; the stored benchmark series is unchanged.")
            elif outcome == "stored":
                daily_rows += n
            conn.commit()

    by_day: Dict[str, List[datetime]] = defaultdict(list)
    for a in (all_anchors if minute_anchors is None else minute_anchors):
        by_day[a.date().isoformat()].append(a)

    for _, day_anchors in by_day.items():
        m_start = min(day_anchors) - MINUTE_MARGIN
        m_end = max(day_anchors) + MINUTE_MARGIN
        if is_range_cached(conn, BENCHMARK_INSTRUMENT_ID, "1m", m_start, m_end):
            continue
        minute_calls += 1
        if not dry_run:
            minute_rows += refresh_minutes(conn, connector, BENCHMARK_INSTRUMENT_ID, BENCHMARK_TICKER,
                                           m_start, m_end)
            conn.commit()

    return (daily_calls, daily_rows, minute_calls, minute_rows)


def resolve_event_instruments(conn: sqlite3.Connection) -> List[Tuple[str, str, str, str]]:
    """
    One row per canonical event with a resolvable primary instrument:
    (canonical_event_id, instrument_id, ticker, asset_class).

    Events whose primary participant has no company/security/
    instrument chain are silently excluded — there is nothing to
    fetch a price for.
    """
    sql = """
        SELECT ce.canonical_event_id, i.instrument_id, i.ticker, i.asset_class
        FROM canonical_events ce
        JOIN canonical_event_participants cep
            ON cep.canonical_event_id = ce.canonical_event_id AND cep.role = 'primary'
        JOIN companies co ON co.company_id = cep.entity_id
        JOIN securities s ON s.company_id = co.company_id
        JOIN instruments i ON i.security_id = s.security_id
    """
    return conn.execute(sql).fetchall()


def resolve_unstudied_instruments(conn: sqlite3.Connection
                                  ) -> List[Tuple[str, str, str]]:
    """
    Registry instruments with NO candles yet: (instrument_id, ticker,
    asset_class).

    These are not part of any event study -- nothing has asked a
    research question about them. They are fetched only for display, so
    the dashboard has a chart on every company page it lists rather
    than on the 75% that happen to have been studied.

    Deliberately keyed on "has no candles" rather than "has no event":
    an instrument studied once already has its history, and re-fetching
    it would spend calls to learn nothing.
    """
    return conn.execute("""
        SELECT i.instrument_id, i.ticker, i.asset_class
        FROM instruments i
        WHERE NOT EXISTS (
            SELECT 1 FROM price_candle_cache p
            WHERE p.instrument_id = i.instrument_id
        )
        ORDER BY i.instrument_id
    """).fetchall()


def anchor_for_event(conn: sqlite3.Connection, canonical_event_id: str) -> Optional[datetime]:
    """
    The market-visibility anchor for one canonical event: the LATEST
    plausible moment the information became public, same conservative
    rule EventStudyEngine itself uses.

    event_time is not populated anywhere upstream yet (Phase 4 does
    not extract it), so this always resolves through
    first_reported_at, which fusion sets to the earliest report's
    publication_time — the correct fallback per market_visibility_time
    when only a publication time is known.
    """
    row = conn.execute(
        "SELECT event_time, first_reported_at FROM canonical_events WHERE canonical_event_id = ?",
        (canonical_event_id,),
    ).fetchone()
    if not row:
        return None
    event_time_str, first_reported_str = row
    event_time = datetime.fromisoformat(event_time_str) if event_time_str else None
    publication_time = datetime.fromisoformat(first_reported_str) if first_reported_str else None
    visibility = market_visibility_time(event_time, publication_time)
    return visibility.latest if visibility else None


#: Sessions re-read on an incremental daily fetch, to detect an
#: adjustment-vintage break (see price_cache_vintage_checks).
VINTAGE_OVERLAP_DAYS = 10

#: Relative change in an already-stored close that counts as a vintage
#: break. Half a percent ignores rounding and minor provider revisions
#: and still catches any split, which moves prices by tens of percent.
VINTAGE_TOLERANCE = 0.005

#: M03 (QB-068), owner-configurable: a benchmark vintage opens only on a
#: change at least this large -- split-sized evidence. A smaller revision of
#: a stored SPY close is recorded (consistent=1 with its max change) but does
#: not freeze the benchmark.
BENCHMARK_SPLIT_EVIDENCE = 0.20


def is_range_cached(conn: sqlite3.Connection, instrument_id: str, interval: str,
                    start: datetime, end: datetime) -> bool:
    """
    True if a recorded request fully covers [start, end] WITH DATA THAT
    COULD EXIST WHEN IT WAS REQUESTED.

    PHASE 25.9C FIX. A recorded range used to count as covered all the
    way to its `range_end`, even when that end was in the future at
    request time. Daily requests reach `anchor + 35 days`, so a range
    fetched a week after an event was marked complete for four weeks
    that had not happened yet -- and skipped forever afterwards. On the
    production database EVERY protected-window instrument, and the SPY
    benchmark, carried such a range: their d20 labels could never have
    resolved.

    Coverage now ends at min(range_end, requested_at).
    """
    row = conn.execute("""
        SELECT 1 FROM price_cache_requests
        WHERE instrument_id = ? AND interval = ? AND range_start <= ?
          AND MIN(range_end, requested_at) >= ?
        LIMIT 1
    """, (instrument_id, interval, start.isoformat(), end.isoformat())).fetchone()
    return row is not None


def covered_through(conn: sqlite3.Connection, instrument_id: str, interval: str,
                    start: datetime) -> Optional[datetime]:
    """
    The furthest moment for which data covering `start` onward was
    genuinely observable when requested, or None if nothing covers
    `start`.
    """
    row = conn.execute("""
        SELECT MAX(MIN(range_end, requested_at)) FROM price_cache_requests
        WHERE instrument_id = ? AND interval = ? AND range_start <= ?
    """, (instrument_id, interval, start.isoformat())).fetchone()
    return datetime.fromisoformat(row[0]) if row and row[0] else None


def plan_daily_fetch(conn: sqlite3.Connection, instrument_id: str,
                     start: datetime, end: datetime, now: datetime
                     ) -> Optional[Tuple[datetime, datetime, bool]]:
    """
    What daily range to request, if any.

    Returns None when covered, otherwise (fetch_start, fetch_end,
    incremental). Never asks for the future: the end is capped at `now`.
    An incremental fetch starts VINTAGE_OVERLAP_DAYS before existing
    coverage, so stored sessions can be re-compared.
    """
    needed_end = min(end, now)
    if needed_end <= start:
        return None
    through = covered_through(conn, instrument_id, "1d", start)
    if through is not None and through >= needed_end:
        return None
    if through is None:
        fetch_start, fetch_end = _reach_stored_session(conn, instrument_id, start, needed_end, now)
        return fetch_start, fetch_end, False
    # M03 (QB-060/QB-068): the overlap must contain STORED sessions. The
    # recorded coverage end can lie well past the last bar the provider
    # actually returned (a range asked for beyond the data); an overlap
    # measured from it then compares nothing, a split goes unseen, and bars on
    # the new basis are stored beside the old ones. Anchor the overlap at the
    # last stored session instead.
    last = conn.execute(
        "SELECT MAX(timestamp) FROM price_candle_cache WHERE instrument_id = ? AND interval = '1d' "
        "AND timestamp <= ?", (instrument_id, through.isoformat())).fetchone()[0]
    anchor = through
    if last:
        try:
            anchor = min(through, datetime.fromisoformat(last))
        except (TypeError, ValueError):
            anchor = through
    fetch_start = anchor - timedelta(days=VINTAGE_OVERLAP_DAYS)
    if anchor >= start:
        fetch_start = max(start, fetch_start)
    fetch_start, fetch_end = _reach_stored_session(conn, instrument_id, fetch_start, needed_end, now)
    return fetch_start, fetch_end, True


def _reach_stored_session(conn: sqlite3.Connection, instrument_id: str, fetch_start: datetime,
                          fetch_end: datetime, now: datetime) -> Tuple[datetime, datetime]:
    """
    M03 (QB-060, review finding): a fetch must contain at least one STORED
    daily session when the instrument has any, or `check_vintage` compares
    nothing and a split goes unseen (e.g. backfilling an earlier event when
    only later bars are cached). The range is widened to the nearest stored
    session before it, else after it (never past `now`). Unchanged when the
    instrument has no stored bars or the range already contains one.
    """
    def stamp(query, value):
        row = conn.execute(query, (instrument_id, value.isoformat())).fetchone()
        try:
            return datetime.fromisoformat(row[0]) if row and row[0] else None
        except (TypeError, ValueError):
            return None

    inside = conn.execute(
        "SELECT 1 FROM price_candle_cache WHERE instrument_id = ? AND interval = '1d' "
        "AND timestamp >= ? AND timestamp <= ? LIMIT 1",
        (instrument_id, fetch_start.isoformat(), fetch_end.isoformat())).fetchone()
    if inside:
        return fetch_start, fetch_end
    before = stamp("SELECT MAX(timestamp) FROM price_candle_cache WHERE instrument_id = ? "
                   "AND interval = '1d' AND timestamp < ?", fetch_start)
    if before is not None:
        return before, fetch_end
    after = stamp("SELECT MIN(timestamp) FROM price_candle_cache WHERE instrument_id = ? "
                  "AND interval = '1d' AND timestamp > ?", fetch_end)
    if after is not None and after <= now:
        return fetch_start, min(now, after + timedelta(days=1))
    return fetch_start, fetch_end


def check_vintage(conn: sqlite3.Connection, instrument_id: str, candles,
                  overlap_end: datetime, now: datetime, min_break: Optional[float] = None) -> bool:
    """
    Compare freshly fetched closes with already-stored ones for the
    overlapping sessions, and record the verdict. True when consistent
    or when nothing overlaps.

    `min_break` (M03, QB-068): when given, a change below it is not a basis
    break (the benchmark requires split-sized evidence).
    """
    stored = {ts: close for ts, close in conn.execute("""
        SELECT timestamp, close FROM price_candle_cache
        WHERE instrument_id = ? AND interval = '1d' AND timestamp <= ?
    """, (instrument_id, overlap_end.isoformat()))}
    changes = []
    for candle in candles:
        key = candle.timestamp.isoformat()
        if key in stored and stored[key] and candle.close is not None:
            changes.append(abs(candle.close - stored[key]) / abs(stored[key]))
    worst = max(changes) if changes else None
    consistent = worst is None or worst <= VINTAGE_TOLERANCE or (
        min_break is not None and worst < min_break)
    if changes:
        overlap = sorted(c.timestamp.isoformat() for c in candles
                         if c.timestamp.isoformat() in stored)
        conn.execute("""
            INSERT OR REPLACE INTO price_cache_vintage_checks
              (instrument_id, interval, checked_at, overlap_start, overlap_end,
               compared_sessions, max_relative_change, consistent)
            VALUES (?,?,?,?,?,?,?,?)
        """, (instrument_id, "1d", now.isoformat(), overlap[0], overlap[-1],
              len(changes), worst, int(consistent)))
    return consistent


def record_request(conn: sqlite3.Connection, instrument_id: str, interval: str,
                   start: datetime, end: datetime, row_count: int) -> None:
    conn.execute("""
        INSERT OR REPLACE INTO price_cache_requests
        (instrument_id, interval, range_start, range_end, row_count, requested_at)
        VALUES (?,?,?,?,?,?)
    """, (instrument_id, interval, start.isoformat(), end.isoformat(),
          row_count, datetime.now(timezone.utc).isoformat()))


def open_vintage(conn: sqlite3.Connection, instrument_id: str, interval: str = "1d") -> Optional[str]:
    """
    The id of the instrument's unresolved adjustment vintage, if it has one:
    the `checked_at` of its EARLIEST inconsistent vintage check. While one is
    open the stored series is on an older split basis than anything Polygon
    returns now.
    """
    row = conn.execute("""
        SELECT MIN(checked_at) FROM price_cache_vintage_checks
        WHERE instrument_id = ? AND interval = ? AND consistent = 0
    """, (instrument_id, interval)).fetchone()
    return row[0] if row and row[0] else None


def store_vintage(conn: sqlite3.Connection, instrument_id: str, interval: str, candles,
                  vintage_id: str) -> int:
    """
    Keep bars fetched after a basis break in `price_candle_vintages`,
    NOT in `price_candle_cache`.

    They used to be inserted beside the stored sessions (INSERT OR IGNORE),
    which left one instrument's series on two split bases: every return
    spanning the join was fabricated, and nothing downstream could tell.
    The fetched bars are preserved whole, under the vintage that produced
    them; the main series is left exactly as it was. Idempotent.
    """
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        (instrument_id, interval, c.timestamp.isoformat(), vintage_id, c.open, c.high, c.low,
         c.close, c.adjusted_close, c.volume, "polygon", now)
        for c in candles
    ]
    # M04 (QB-240): the count is the rows actually INSERTED; INSERT OR
    # IGNORE skips a vintage row already stored, which len(rows) counted.
    before = conn.total_changes
    conn.executemany("""
        INSERT OR IGNORE INTO price_candle_vintages
        (instrument_id, interval, timestamp, vintage_id, open, high, low, close,
         adjusted_close, volume, source, fetched_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    return conn.total_changes - before


def store_candles(conn: sqlite3.Connection, instrument_id: str, interval: str, candles) -> int:
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        (instrument_id, interval, c.timestamp.isoformat(), c.open, c.high, c.low,
         c.close, c.adjusted_close, c.volume, "polygon", now)
        for c in candles
    ]
    # M04 (QB-240): rows actually INSERTED (a refetch of stored bars is 0).
    before = conn.total_changes
    conn.executemany("""
        INSERT OR IGNORE INTO price_candle_cache
        (instrument_id, interval, timestamp, open, high, low, close, adjusted_close, volume, source, fetched_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    return conn.total_changes - before


def record_fetch_outcome(conn: sqlite3.Connection, instrument_id: str, interval: str,
                         start: datetime, end: datetime, outcome: str, http_status=None,
                         row_count: int = 0, partial_dropped: int = 0, detail: str = "") -> None:
    """M03 (QB-061): one row per fetch attempt (price_fetch_outcomes)."""
    conn.execute("INSERT OR IGNORE INTO price_fetch_outcomes VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (instrument_id, interval, start.isoformat(), end.isoformat(),
                  datetime.now(timezone.utc).isoformat(), outcome, http_status, row_count,
                  partial_dropped, detail[:300]))


def fetch_daily(connector, symbol: str, start: datetime, end: datetime):
    """M03 (QB-061): the fetch WITH its outcome. A connector without one (a test fake) is taken as ok."""
    method = getattr(connector, "fetch_daily_result", None)
    if callable(method):
        return method(symbol, start.date(), end.date())
    return FetchResult(True, list(connector.get_daily_candles(symbol, start.date(), end.date()) or []), "ok")


def fetch_minutes(connector, symbol: str, start: datetime, end: datetime):
    method = getattr(connector, "fetch_minute_result", None)
    if callable(method):
        return method(symbol, start, end)
    return FetchResult(True, list(connector.get_minute_candles(symbol, start, end) or []), "ok")


def final_daily_bars(instrument_id: str, candles, now: datetime):
    """
    M03 (QB-062): a daily bar whose official close is not yet knowable at
    `now` (a partial session fetched during trading hours) is NOT stored:
    INSERT OR IGNORE would keep it forever as final, and the next check could
    open a false basis break against it. Bars whose availability cannot be
    resolved (no verified close-time rule) are kept, as before.
    Returns (final, dropped_count).
    """
    final, dropped = [], 0
    for candle in candles:
        av = availability(instrument_id, "1d", candle.timestamp)
        # M03 (review finding): the bar is final only once its VOLUME is
        # (extended hours included); a bar fetched between the close and the
        # end of extended hours carries a partial volume that INSERT OR IGNORE
        # would keep forever. Unresolved availability is kept, as before (its
        # readers never treat it as known: candle_availability.close_known).
        final_at = av.volume_available_at or av.close_available_at
        if final_at is not None and final_at > now:
            dropped += 1
            continue
        final.append(candle)
    return final, dropped


def refresh_minutes(conn: sqlite3.Connection, connector, instrument_id: str, symbol: str,
                    m_start: datetime, m_end: datetime) -> int:
    """
    M03 (QB-063, QB-061): minute bars are REFUSED while the instrument's
    daily series has an open basis vintage (they would be on the new basis
    beside a frozen old-basis daily series), and a failed fetch is never
    recorded as coverage. Returns rows stored. No commit.
    """
    vintage = open_vintage(conn, instrument_id)
    if vintage is not None:
        record_fetch_outcome(conn, instrument_id, "1m", m_start, m_end, "refused_open_vintage",
                             detail=f"daily vintage {vintage} is open")
        return 0
    result = fetch_minutes(connector, symbol, m_start, m_end)
    if not result.ok:
        record_fetch_outcome(conn, instrument_id, "1m", m_start, m_end, result.reason,
                             result.http_status, detail=result.detail)
        return 0
    n = store_candles(conn, instrument_id, "1m", result.candles)
    # M04 review (F13): the stored row_count keeps its meaning (rows FETCHED);
    # the inserted count (QB-240) is what this function reports.
    fetched = len(result.candles)
    record_request(conn, instrument_id, "1m", m_start, m_end, fetched)
    record_fetch_outcome(conn, instrument_id, "1m", m_start, m_end, result.reason, row_count=fetched)
    return n


def refresh_daily(conn: sqlite3.Connection, connector, instrument_id: str, symbol: str,
                  d_start: datetime, fetch_start: datetime, fetch_end: datetime,
                  incremental: bool, run_now: datetime,
                  min_break: Optional[float] = None) -> Tuple[str, int]:
    """
    Fetch one instrument's daily range and store it WITHOUT mixing split bases.

    Returns ("stored", rows) or ("basis_break", rows kept aside). No commit.

    On an incremental fetch the overlap with stored sessions is compared
    (`check_vintage`). If the stored closes changed -- a split since they
    were fetched -- everything just fetched is on a different basis from
    the stored series. It is kept whole in `price_candle_vintages` and the
    main series is left exactly as it was. The request is deliberately NOT
    recorded as covered: the main series was not refreshed, and saying it
    was would hide the gap from every reader of `price_cache_requests`.

    An instrument with an OPEN vintage is not re-checked: its stored series
    is already known to be on the older basis.

    M03 (WP-3): returns ("fetch_failed", 0) for a failed fetch, which is
    recorded in price_fetch_outcomes and NOT as coverage (QB-061); the
    vintage check runs on EVERY fetch that overlaps stored sessions and an
    open vintage is honoured on every path, incremental or not (QB-060); a
    partial-session bar is not stored (QB-062).
    """
    result = fetch_daily(connector, symbol, fetch_start, fetch_end)
    if not result.ok:
        record_fetch_outcome(conn, instrument_id, "1d", fetch_start, fetch_end, result.reason,
                             result.http_status, detail=result.detail)
        return "fetch_failed", 0
    candles, partial = final_daily_bars(instrument_id, result.candles, run_now)
    vintage = open_vintage(conn, instrument_id)
    if vintage is None and not check_vintage(conn, instrument_id, candles, fetch_end, run_now,
                                             min_break=min_break):
        vintage = open_vintage(conn, instrument_id)
    if vintage is not None:
        n = store_vintage(conn, instrument_id, "1d", candles, vintage)
        record_fetch_outcome(conn, instrument_id, "1d", fetch_start, fetch_end, "basis_break",
                             row_count=len(candles), partial_dropped=partial, detail=f"vintage {vintage}")
        return "basis_break", n
    n = store_candles(conn, instrument_id, "1d", candles)
    # The recorded end is never in the future any more, so a range cannot
    # be marked complete before it happened.
    record_request(conn, instrument_id, "1d", d_start, fetch_end, len(candles))
    record_fetch_outcome(conn, instrument_id, "1d", fetch_start, fetch_end, result.reason,
                         row_count=len(candles), partial_dropped=partial)
    return "stored", n


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_db_arguments(parser)
    parser.add_argument("--limit-instruments", type=int, default=None,
                        help="Cap the number of distinct instruments processed (testing).")
    parser.add_argument("--skip-minute", action="store_true",
                        help="Fetch only daily candles, skip the minute-level cache.")
    parser.add_argument("--include-unstudied", action="store_true",
                        help="Also cache instruments that have no events yet, "
                             "so the dashboard has a chart on every company "
                             "page. Costs one daily request each. BVB stays "
                             "excluded: Polygon does not cover Bucharest.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Report what would be fetched without calling Polygon or writing.")
    args = parser.parse_args()

    api_key = os.environ.get("POLYGON_API_KEY")
    connector = PolygonConnector(api_key=api_key)
    if not connector.is_configured() and not args.dry_run:
        print("EROARE: POLYGON_API_KEY nu este setat. Folositi --dry-run pentru a vedea planul fara cheie.")
        return 1

    if not os.path.exists(args.db):
        print(f"EROARE: baza nu exista: {args.db}")
        return 1

    # M03 (QB-189): shared helper over M02's resolve_db (same dry-run semantics).
    conn = open_pipeline_db(args.db, apply=not args.dry_run, allow_protected=allow_from_args(args),
                            scratch=True)
    initialize_price_cache_schema(conn)

    event_instruments = resolve_event_instruments(conn)
    print(f"Evenimente cu instrument rezolvabil: {len(event_instruments):,}")

    by_instrument: Dict[str, Dict] = {}
    skipped_bvb = 0
    for canonical_event_id, instrument_id, ticker, asset_class in event_instruments:
        symbol = normalize_ticker_for_polygon(ticker, asset_class)
        if symbol is None:
            skipped_bvb += 1
            continue
        anchor = anchor_for_event(conn, canonical_event_id)
        if anchor is None:
            continue
        entry = by_instrument.setdefault(instrument_id, {"symbol": symbol, "anchors": []})
        entry["anchors"].append(anchor)

    print(f"Instrumente distincte de interogat: {len(by_instrument):,}")
    print(f"Evenimente sarite (BVB, neacoperit) : {skipped_bvb:,}")

    if args.include_unstudied:
        # Instruments no event has touched. Fetched for DISPLAY, so the
        # dashboard has a chart on every company page rather than on
        # the subset that happens to have been studied.
        #
        # The anchor is "now": there is no event to centre a window on,
        # and the daily fetch below spans a fixed lookback from it.
        now = datetime.now(timezone.utc)
        added = 0
        skipped_uncovered = 0
        for instrument_id, ticker, asset_class in resolve_unstudied_instruments(conn):
            if instrument_id in by_instrument:
                continue
            symbol = normalize_ticker_for_polygon(ticker, asset_class)
            if symbol is None:
                skipped_uncovered += 1     # BVB and anything else Polygon lacks
                continue
            by_instrument[instrument_id] = {"symbol": symbol, "anchors": [now],
                                            "display_only": True}
            added += 1
        print(f"Instrumente FARA evenimente adaugate (--include-unstudied): {added:,}")
        # M08 P20: these are NOT a subset of the line above. They are the other unstudied
        # instruments, never added because Polygon does not cover them (e.g. BVB).
        print(f"Instrumente FARA evenimente NEADAUGATE (neacoperite de Polygon): {skipped_uncovered:,}")
        print(f"Instrumente distincte de interogat, total: {len(by_instrument):,}")

    if args.limit_instruments:
        keys = list(by_instrument.keys())[:args.limit_instruments]
        by_instrument = {k: by_instrument[k] for k in keys}
        print(f"LIMITAT la {len(by_instrument):,} instrumente (--limit-instruments)")

    daily_calls = 0
    daily_rows = 0
    basis_breaks = 0
    fetch_failures = 0
    daily_skipped_cached = 0
    minute_calls = 0
    minute_rows = 0
    minute_skipped_cached = 0

    for instrument_id, entry in by_instrument.items():
        symbol = entry["symbol"]
        anchors = entry["anchors"]

        # --- Daily: one request per instrument covers every event on it ---
        d_start = min(anchors) - timedelta(days=BASELINE_CALENDAR_DAYS)
        d_end = max(anchors) + timedelta(days=FORWARD_CALENDAR_DAYS)
        run_now = datetime.now(timezone.utc)
        plan = plan_daily_fetch(conn, instrument_id, d_start, d_end, run_now)
        if plan is not None:
            fetch_start, fetch_end, incremental = plan
            daily_calls += 1
            if not args.dry_run:
                outcome, n = refresh_daily(conn, connector, instrument_id, symbol,
                                           d_start, fetch_start, fetch_end, incremental, run_now)
                conn.commit()
                if outcome == "fetch_failed":
                    fetch_failures += 1
                    print(f"  FETCH FAILED {instrument_id}: not recorded as covered; retried next run "
                          f"(price_fetch_outcomes).")
                    continue
                if outcome == "basis_break":
                    basis_breaks += 1
                    print(f"  BASIS BREAK {instrument_id}: stored closes differ from the refetch "
                          f"(split-adjustment vintage). {n} bar(s) kept in price_candle_vintages; "
                          f"the stored series is unchanged and NOT extended.")
                    continue
                daily_rows += n
        else:
            daily_skipped_cached += 1

        if args.skip_minute:
            continue

        if entry.get("display_only"):
            # Added by --include-unstudied purely so the dashboard has a
            # chart. The chart is daily; minute candles for an
            # instrument no event has touched are an API call and a
            # pile of rows that nothing reads.
            continue

        # --- Minute: grouped per (instrument, calendar day) ---
        by_day: Dict[str, List[datetime]] = defaultdict(list)
        for a in anchors:
            by_day[a.date().isoformat()].append(a)

        for _, day_anchors in by_day.items():
            m_start = min(day_anchors) - MINUTE_MARGIN
            m_end = max(day_anchors) + MINUTE_MARGIN
            if is_range_cached(conn, instrument_id, "1m", m_start, m_end):
                minute_skipped_cached += 1
                continue
            minute_calls += 1
            if not args.dry_run:
                minute_rows += refresh_minutes(conn, connector, instrument_id, symbol, m_start, m_end)
                conn.commit()

    # --- Benchmark (SPY): one shared series covering every event ---
    all_anchors = [a for entry in by_instrument.values() for a in entry["anchors"]]
    # M08 P20: minute bars only around EVENT anchors (display-only entries are anchored at "now").
    event_anchors = [a for entry in by_instrument.values() if not entry.get("display_only")
                     for a in entry["anchors"]]
    b_daily_calls, b_daily_rows, b_minute_calls, b_minute_rows = cache_benchmark(
        conn, connector, all_anchors, args.dry_run, minute_anchors=event_anchors)
    daily_calls += b_daily_calls
    daily_rows += b_daily_rows
    minute_calls += b_minute_calls
    minute_rows += b_minute_rows
    if b_daily_calls or b_minute_calls:
        print(f"Benchmark ({BENCHMARK_TICKER}): {b_daily_calls} cerere zilnica, "
              f"{b_minute_calls} cereri pe minute noi")
    else:
        print(f"Benchmark ({BENCHMARK_TICKER}): deja in cache")

    print()
    print(f"Cereri zilnice   : {daily_calls:,} noi, {daily_skipped_cached:,} deja in cache")
    print(f"Cereri pe minute : {minute_calls:,} noi, {minute_skipped_cached:,} deja in cache")
    total_calls = daily_calls + minute_calls
    est_minutes = total_calls * 12.5 / 60
    print(f"Total cereri Polygon: {total_calls:,} (~{est_minutes:.0f} minute la 5/min)")

    if args.dry_run:
        print("DRY RUN — nicio cerere reala, nimic scris.")
        conn.close()
        return 0

    if basis_breaks:
        print(f"Instrumente cu ruptura de baza de pret (split): {basis_breaks:,} — seria stocata "
              f"NU a fost extinsa; vezi price_cache_vintage_checks / price_candle_vintages")
    if fetch_failures:
        print(f"Cereri zilnice ESUATE (neinregistrate ca acoperite, M03 QB-061): {fetch_failures:,}")
    print(f"Randuri zilnice scrise: {daily_rows:,}")
    print(f"Randuri pe minute scrise: {minute_rows:,}")
    conn.close()
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        raise SystemExit(main())
