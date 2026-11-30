"""
src/impact/session_labels.py
-------------------------------------------
One d-window label definition with explicit session semantics (TD-30).

Definition `pit-session-v1`, stated as semantics, not as code:

    For an event published at information cutoff C on a US equity:

    * The REACTION SESSION R0 is the first NYSE session that had not yet
      closed (close + dissemination margin) at C.
    * The event is ELIGIBLE only if R0 had not yet OPENED at C -- the
      event arrived outside regular hours (overnight, pre-market,
      after the close, a weekend or a holiday). An event published
      during regular hours, or inside the close-dissemination margin,
      has no realized price that both precedes C and excludes the
      already-traded part of R0 on daily data, so it is excluded with
      that reason rather than given a different start.
    * The BASE is the official close of the session immediately before
      R0. It was published before C by construction.
    * The OUTCOME for window dN is the official close of session R_N,
      the N-th session after R0 (d1 = the session after the reaction
      session, preserving DEFAULT_WINDOWS' offsets 0 -> 1).
    * The BENCHMARK leg (SPY) uses the official closes of exactly the
      same two sessions. Alignment tolerance: zero -- same sessions.
    * raw = close(R_N) / close(base) - 1;  abnormal = raw - SPY raw
      (the project's market-adjusted definition, beta 1, unchanged).

WHY NOT anchor-v2 OR RESTRICTED anchor-v1 (see the TD-30 report)
---------------------------------------------------------------------
* anchor-v2's base is "the last close whose UTC DATE precedes the
  anchor's UTC date". For a US event published 16:00-20:00 ET (the same
  UTC date), that skips the event day's already-published close, so the
  label contains a session that had fully traded before the event.
* Both v1 and v2 end the window via `_trading_day_end`, which compares
  session DATE STAMPS (New York midnight) with the anchor. A pre-market
  event's reaction session is stamped before the anchor and is not
  counted, so its "d1" ends one session later than an after-close
  event's: two different horizons under one name.
* v1's base additionally depends on whether minute data exists.

This module changes neither the abnormal-return formula nor any
existing anchor function; it adds a third, explicitly named definition.

Crypto (continuous trading, no session to align with SPY) and BVB (no
verified close-time rule, no candles) are excluded with named reasons.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence

from src.impact.calculations import (
    compute_abnormal_return, compute_return, expected_return_market_adjusted,
)
from src.marketdata.calendar import NEW_YORK, USEquityCalendar
from src.marketdata.candle_availability import (
    CLOSE_DISSEMINATION_MARGIN, US_EQUITY, availability, venue_for,
)

LABEL_DEFINITION = "pit-session-v1"
BENCHMARK_ID = "benchmark-spy"

EXCLUDE_NOT_US_EQUITY_CRYPTO = "crypto: continuous trading has no session close to align with the SPY leg"
EXCLUDE_NOT_US_EQUITY_OTHER = "venue has no verified session calendar or close-time rule"
EXCLUDE_DURING_SESSION = ("cutoff during the reaction session (regular hours or close-dissemination "
                          "margin): no realized start price excludes already-traded R0")
EXCLUDE_NO_BASE_BAR = "no instrument daily bar for the base session"
EXCLUDE_NO_OUTCOME_BAR = "no instrument daily bar for the outcome session"
EXCLUDE_NO_BENCH_BASE = "no benchmark daily bar for the base session"
EXCLUDE_NO_BENCH_OUTCOME = "no benchmark daily bar for the outcome session"
EXCLUDE_UNRESOLVABLE = "outcome session beyond the available calendar horizon"
EXCLUDE_BAD_PRICE = "non-positive or missing price"

_CALENDAR = USEquityCalendar()
#: Calendar search bound; far beyond any d20 horizon.
_MAX_SEARCH_DAYS = 60


@dataclass(frozen=True)
class DailyBar:
    stamp: datetime
    close: Optional[float]


@dataclass
class SessionLabel:
    """Everything needed to audit one label, resolved or not."""
    definition: str
    window_name: str
    cutoff: datetime
    eligible: bool = False
    exclusion_reason: str = ""
    reaction_session: Optional[date] = None
    base_session: Optional[date] = None
    outcome_session: Optional[date] = None
    instrument_base_price: Optional[float] = None
    instrument_base_available_at: Optional[datetime] = None
    instrument_outcome_price: Optional[float] = None
    instrument_outcome_available_at: Optional[datetime] = None
    benchmark_base_price: Optional[float] = None
    benchmark_base_available_at: Optional[datetime] = None
    benchmark_outcome_price: Optional[float] = None
    benchmark_outcome_available_at: Optional[datetime] = None
    raw_return: Optional[float] = None
    benchmark_return: Optional[float] = None
    abnormal_return: Optional[float] = None

    def exclude(self, reason: str) -> "SessionLabel":
        self.eligible = False
        self.exclusion_reason = reason
        return self


def _sessions_from(day: date, count: int) -> List:
    """The next `count` NYSE sessions on or after `day`, as SessionWindows."""
    found, cursor = [], day
    for _ in range(_MAX_SEARCH_DAYS + count * 3):
        window = _CALENDAR.session(cursor)
        if window.is_trading_day:
            found.append(window)
            if len(found) == count:
                return found
        cursor += timedelta(days=1)
    return found


def _previous_session(day: date):
    cursor = day - timedelta(days=1)
    for _ in range(_MAX_SEARCH_DAYS):
        window = _CALENDAR.session(cursor)
        if window.is_trading_day:
            return window
        cursor -= timedelta(days=1)
    return None


def reaction_session(cutoff: datetime):
    """R0: the first NYSE session whose published close is after the cutoff."""
    local_day = cutoff.astimezone(NEW_YORK).date()
    for window in _sessions_from(local_day - timedelta(days=1), 10):
        if window.closes_at + CLOSE_DISSEMINATION_MARGIN > cutoff:
            return window
    return None


def _bars_by_session(bars: Sequence[DailyBar], instrument_id: str) -> Dict[date, DailyBar]:
    """Only bars whose availability resolves, keyed by NYSE session date."""
    out = {}
    for bar in bars:
        av = availability(instrument_id, "1d", bar.stamp)
        if av.resolved:
            out[bar.stamp.astimezone(NEW_YORK).date()] = bar
    return out


def resolve_session_label(cutoff: datetime, instrument_id: str,
                          instrument_bars: Sequence[DailyBar],
                          benchmark_bars: Sequence[DailyBar],
                          end_offset: int = 1, window_name: str = "d1") -> SessionLabel:
    """Resolve one `pit-session-v1` label. Never fills; every miss has a reason."""
    if cutoff.tzinfo is None:
        raise ValueError("cutoff must be timezone-aware")
    cutoff = cutoff.astimezone(timezone.utc)
    label = SessionLabel(LABEL_DEFINITION, window_name, cutoff)

    venue = venue_for(instrument_id)
    if venue != US_EQUITY:
        return label.exclude(EXCLUDE_NOT_US_EQUITY_CRYPTO if instrument_id.startswith("crypto-")
                             else EXCLUDE_NOT_US_EQUITY_OTHER)

    r0 = reaction_session(cutoff)
    if r0 is None:
        return label.exclude(EXCLUDE_UNRESOLVABLE)
    label.reaction_session = r0.day
    if r0.opens_at <= cutoff:
        return label.exclude(EXCLUDE_DURING_SESSION)

    base = _previous_session(r0.day)
    following = _sessions_from(r0.day, end_offset + 1)
    if base is None or len(following) < end_offset + 1:
        return label.exclude(EXCLUDE_UNRESOLVABLE)
    outcome = following[end_offset]
    label.base_session, label.outcome_session = base.day, outcome.day

    inst = _bars_by_session(instrument_bars, instrument_id)
    bench = _bars_by_session(benchmark_bars, BENCHMARK_ID)
    for key, store, reason in ((base.day, inst, EXCLUDE_NO_BASE_BAR),
                               (outcome.day, inst, EXCLUDE_NO_OUTCOME_BAR),
                               (base.day, bench, EXCLUDE_NO_BENCH_BASE),
                               (outcome.day, bench, EXCLUDE_NO_BENCH_OUTCOME)):
        if key not in store:
            return label.exclude(reason)

    label.instrument_base_price = inst[base.day].close
    label.instrument_outcome_price = inst[outcome.day].close
    label.benchmark_base_price = bench[base.day].close
    label.benchmark_outcome_price = bench[outcome.day].close
    label.instrument_base_available_at = base.closes_at + CLOSE_DISSEMINATION_MARGIN
    label.benchmark_base_available_at = label.instrument_base_available_at
    label.instrument_outcome_available_at = outcome.closes_at + CLOSE_DISSEMINATION_MARGIN
    label.benchmark_outcome_available_at = label.instrument_outcome_available_at

    raw = compute_return(label.instrument_base_price, label.instrument_outcome_price)
    bench_raw = compute_return(label.benchmark_base_price, label.benchmark_outcome_price)
    if raw is None or bench_raw is None:
        return label.exclude(EXCLUDE_BAD_PRICE)
    label.raw_return = raw
    label.benchmark_return = bench_raw
    label.abnormal_return = compute_abnormal_return(raw, expected_return_market_adjusted(bench_raw))
    label.eligible = True
    return label
