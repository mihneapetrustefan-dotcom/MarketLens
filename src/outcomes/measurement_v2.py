"""
src/outcomes/measurement_v2.py
--------------------------------------
Outcome methodology `v2`: point-in-time, calendar-exact, forecast-aware.

`v1` (src/outcomes/measurement.py) is untouched and stays the default.
`v2` writes NEW rows beside it under its own method version; it never
reads or rewrites a `v1` row. What changes in MEANING:

REFERENCE PRICE
-------------------
`v1` takes the first daily bar whose STAMP is at or after the cutoff. A
US day bar is stamped at New York midnight, so for a claim made at 08:00
or 11:00 the bar of that very session is stamped BEFORE the cutoff and
`v1` skips it: the reference becomes the NEXT session's close, a day
after the claim. `v2` takes the first official session close PUBLISHED
at or after the cutoff, from the venue calendar -- the close of the
session the claim was made in, or of the next session if the market had
already closed.

HORIZON
-----------
`Nd` ends at the close of the N-th calendar session after the reference
session: exactly N sessions. `v1` took "the next N bars in the cache";
one missing bar moved the window a session later without a trace. In
`v2` a missing bar for the reference or end session is PENDING (the data
has not reached it) or INSUFFICIENT_DATA (the series went past it) --
a neighbouring bar is never substituted.

EXCURSIONS
--------------
MFE and MAE use the sessions AFTER the reference session. `v1` included
the reference bar's own high and low, most of which was traded before
the reference close existed.

FORECAST ERROR
------------------
`v1` subtracted the subject's one expected return from the realized
return of EVERY horizon: a five-day forecast was "scored" against the
15-minute, one-day and ten-day outcomes alike. `v2` scores a forecast
only on the row of its own horizon, against its own target (abnormal or
raw). When the forecasting model was trained on `pit-session-v1`, the
realized value is the label's own interval (base close to the close of
the N-th session after the reaction session), resolved by the label
definition itself -- the forecast is compared with exactly the quantity
it was trained to predict. Otherwise the outcome window is used and the
row says so.

THE BENCHMARK LEG
---------------------
The benchmark return is measured over the SAME reference and end
sessions, zero tolerance.

GUARDS
----------
A bar fetched before its close was published is not an official close
and is not used. Prices from two split-adjustment vintages are never
combined (`price-basis-v1`). A venue with no verified close-time rule is
INSUFFICIENT_DATA: there is no honest way to say when its close was
known.

Intraday horizons keep the `v1` arithmetic (minute bars close one minute
after their stamp, so the stamp rule is already point-in-time) and gain
the forecast rule: no daily forecast is ever scored on an intraday row.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from src.domain.outcome_models import (
    NEUTRAL_BAND, OUTCOME_METHOD_VERSION_PIT, DirectionResult, OutcomeMeasurement,
    OutcomeStatus, OutcomeWindow, ReferencePriceRule, SubjectKind, classify_direction,
    excursions, log_return, realized_direction, simple_return,
)
from src.impact.session_labels import BENCHMARK_ID, LABEL_DEFINITION, DailyBar, resolve_session_label
from src.marketdata.calendar import NEW_YORK, USEquityCalendar
from src.marketdata.candle_availability import (
    CLOSE_DISSEMINATION_MARGIN, CRYPTO, US_EQUITY, venue_for,
)
from src.marketdata.price_basis import EXCLUDE_BASIS_BREAK, PriceBasisGuard
from src.outcomes.measurement import IMPLAUSIBLE_RETURN, STALE_SERIES, _adjustment_factor, _parse
from src.outcomes.measurement import measure as measure_v1

_CALENDAR = USEquityCalendar()

TARGET_ABNORMAL = "abnormal_return"
TARGET_RAW = "raw_return"
TARGET_PROBABILITY = "direction_probability"

TIMING_BEFORE = "before_window"
TIMING_DURING = "during_window"
TIMING_AFTER = "after_window"
TIMING_UNKNOWN = "unknown"


def uses_pit_method(method_version: str) -> bool:
    """True for `v2` and its dotted refinements (`v2.1`), false for everything else."""
    return method_version == OUTCOME_METHOD_VERSION_PIT or \
        method_version.startswith(OUTCOME_METHOD_VERSION_PIT + ".")


@dataclass(frozen=True)
class Session:
    """One session of a venue, with the moments that matter."""
    day: date
    stamp: datetime          # how the price cache stamps this session's daily bar
    closes_at: datetime
    published_at: datetime   # when the official close became knowable


class SessionAxis:
    """A venue's sessions: the calendar for US equities, UTC days for crypto."""

    def __init__(self, venue: str):
        if venue not in (US_EQUITY, CRYPTO):
            raise ValueError(f"no session rule for venue {venue!r}")
        self.venue = venue

    def _session(self, day: date) -> Optional[Session]:
        if self.venue == CRYPTO:
            stamp = datetime.combine(day, time(0), timezone.utc)
            return Session(day, stamp, stamp + timedelta(hours=24), stamp + timedelta(hours=24))
        window = _CALENDAR.session(day)
        if not window.is_trading_day:
            return None
        stamp = datetime.combine(day, time(0), NEW_YORK).astimezone(timezone.utc)
        return Session(day, stamp, window.closes_at, window.closes_at + CLOSE_DISSEMINATION_MARGIN)

    def reference(self, cutoff: datetime) -> Optional[Session]:
        """The first session whose close is at or after the cutoff."""
        local = cutoff.astimezone(NEW_YORK if self.venue == US_EQUITY else timezone.utc).date()
        cursor = local - timedelta(days=1)
        for _ in range(30):
            session = self._session(cursor)
            if session is not None and session.closes_at >= cutoff:
                return session
            cursor += timedelta(days=1)
        return None

    def after(self, session: Session, count: int) -> List[Session]:
        """The `count` sessions that follow `session`, in order."""
        found, cursor = [], session.day + timedelta(days=1)
        for _ in range(count * 3 + 40):
            if len(found) == count:
                break
            candidate = self._session(cursor)
            if candidate is not None:
                found.append(candidate)
            cursor += timedelta(days=1)
        return found


def load_daily(conn: sqlite3.Connection, instrument_id: str,
               start: datetime, end: Optional[datetime] = None) -> Dict[datetime, Dict[str, Any]]:
    """Daily bars keyed by stamp, with `fetched_at` (finality and basis need it)."""
    sql = ("SELECT timestamp, open, high, low, close, adjusted_close, volume, fetched_at "
           "FROM price_candle_cache WHERE instrument_id = ? AND interval = '1d' AND timestamp >= ?")
    params: List[Any] = [instrument_id, start.isoformat()]
    if end is not None:
        sql += " AND timestamp <= ?"
        params.append(end.isoformat())
    bars = {}
    for stamp, open_, high, low, close, adjusted, volume, fetched in conn.execute(
            sql + " ORDER BY timestamp", params):
        moment = _parse(stamp)
        if moment is None:
            continue
        bars[moment] = {"timestamp": moment, "open": open_, "high": high, "low": low,
                        "close": close, "adjusted_close": adjusted, "volume": volume,
                        "fetched_at": _parse(fetched)}
    return bars


def _final(bars: Dict[datetime, Dict[str, Any]], session: Session):
    """(bar, state) with state 'ok' | 'missing' | 'not_final'."""
    bar = bars.get(session.stamp)
    if bar is None or not bar.get("close"):
        return None, "missing"
    fetched = bar.get("fetched_at")
    if fetched is None or fetched < session.published_at:
        return None, "not_final"
    return bar, "ok"


def _digest(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _bar_key(bar: Dict[str, Any]) -> List[Any]:
    return [bar["timestamp"].isoformat(), bar.get("close"), bar.get("adjusted_close"),
            bar.get("high"), bar.get("low")]


def decision_timing(decision_at: Optional[datetime], window_start: Optional[datetime],
                    window_end: Optional[datetime]) -> str:
    """Where the moment the claim was MADE sits relative to the measured window."""
    if decision_at is None or window_start is None or window_end is None:
        return TIMING_UNKNOWN
    if decision_at <= window_start:
        return TIMING_BEFORE
    return TIMING_DURING if decision_at <= window_end else TIMING_AFTER


def _apply_forecast(outcome: OutcomeMeasurement, window: OutcomeWindow,
                    forecast: Optional[Dict[str, Any]], realized: Optional[float],
                    basis: str) -> None:
    """Record the forecast's own horizon and target; score it only on its own row."""
    if not forecast:
        return
    outcome.forecast_horizon = forecast.get("horizon")
    outcome.forecast_target = forecast.get("target")
    outcome.forecast_label_version = forecast.get("label_version")
    if not forecast.get("horizon") or forecast.get("horizon") != window.key:
        return                                   # another horizon: this row carries no forecast error
    value = forecast.get("value")
    if forecast.get("target") == TARGET_PROBABILITY:
        outcome.error_basis = "probability forecast: scored by direction only, no return error"
        return
    if value is None or forecast.get("target") not in (TARGET_ABNORMAL, TARGET_RAW):
        outcome.error_basis = "not scored: the forecast has no numeric return target"
        return
    outcome.expected_return = value
    outcome.error_basis = basis
    if realized is None:
        return
    outcome.forecast_realized = realized
    outcome.error = realized - value
    outcome.absolute_error = abs(outcome.error)


def _label_aligned(cutoff: datetime, instrument_id: str, window: OutcomeWindow,
                   forecast: Dict[str, Any], bars: Dict[datetime, Dict[str, Any]],
                   benchmark_bars: Dict[datetime, Dict[str, Any]],
                   guard: Optional[PriceBasisGuard]):
    """
    The realized value of a `pit-session-v1` forecast over the label's OWN
    sessions. Returns (value or None, basis text).
    """
    axis = SessionAxis(US_EQUITY)

    def final_bars(series):
        out, fetched = [], {}
        for stamp, bar in series.items():
            session = axis._session(stamp.astimezone(NEW_YORK).date())
            if session is None or session.stamp != stamp:
                continue
            if bar.get("fetched_at") is None or bar["fetched_at"] < session.published_at:
                continue
            price = bar["adjusted_close"] if bar.get("adjusted_close") is not None else bar.get("close")
            out.append(DailyBar(stamp, price))
            fetched[session.day] = bar["fetched_at"]
        return out, fetched

    own, own_fetched = final_bars(bars)
    bench, bench_fetched = final_bars(benchmark_bars)
    name = f"d{window.bars}"
    label = resolve_session_label(cutoff, instrument_id, own, bench,
                                  end_offset=window.bars or 0, window_name=name)
    target = forecast.get("target")
    if not label.eligible:
        return None, f"not scored: {LABEL_DEFINITION} {name} is not resolvable ({label.exclusion_reason})"
    if guard is not None and (
            guard.crossing(instrument_id, own_fetched.get(label.base_session),
                           own_fetched.get(label.outcome_session)) is not None
            or guard.crossing(BENCHMARK_ID, bench_fetched.get(label.base_session),
                              bench_fetched.get(label.outcome_session)) is not None):
        return None, f"not scored: {EXCLUDE_BASIS_BREAK}"
    value = label.abnormal_return if target == TARGET_ABNORMAL else label.raw_return
    return value, (f"label-aligned: {LABEL_DEFINITION} {name} {target}, base "
                   f"{label.base_session.isoformat()} to {label.outcome_session.isoformat()}")


def measure_daily(subject_kind: SubjectKind, subject_id: str, window: OutcomeWindow, *,
                  cutoff: datetime, direction: str, instrument_id: str,
                  bars: Dict[datetime, Dict[str, Any]],
                  benchmark_bars: Dict[datetime, Dict[str, Any]],
                  data_as_of: Optional[datetime], series_as_of: Optional[datetime],
                  guard: Optional[PriceBasisGuard] = None,
                  forecast: Optional[Dict[str, Any]] = None,
                  decision_at: Optional[datetime] = None,
                  data_source: str = "", method_version: str = OUTCOME_METHOD_VERSION_PIT,
                  neutral_band: float = NEUTRAL_BAND, now: Optional[datetime] = None,
                  **context: Any) -> OutcomeMeasurement:
    """One subject, one DAILY horizon, method `v2`. Always returns a measurement."""
    outcome = OutcomeMeasurement(
        subject_kind=subject_kind, subject_id=subject_id, horizon=window,
        method_version=method_version, information_cutoff=cutoff,
        expected_direction=(direction or "").strip().lower(),
        data_interval="1d", data_source=data_source, data_as_of=data_as_of,
        instrument_id=instrument_id, decision_at=decision_at,
        reference_rule=ReferencePriceRule.FIRST_PUBLISHED_SESSION_CLOSE_AT_OR_AFTER_CUTOFF,
        computed_at=now or datetime.now(timezone.utc))
    for key, value in context.items():
        if hasattr(outcome, key):
            setattr(outcome, key, value)
    _apply_forecast(outcome, window, forecast, None, "not scored yet: the outcome is not available")

    venue = venue_for(instrument_id)
    if venue not in (US_EQUITY, CRYPTO):
        outcome.status = OutcomeStatus.INSUFFICIENT_DATA
        outcome.notes.append("no verified close-time rule for this venue: when its close was "
                             "known cannot be established, so no outcome is measured")
        outcome.decision_timing = TIMING_UNKNOWN
        return outcome

    axis = SessionAxis(venue)
    reference = axis.reference(cutoff)
    following = axis.after(reference, window.bars or 0) if reference is not None else []
    if reference is None or len(following) < (window.bars or 0):
        outcome.status = OutcomeStatus.INSUFFICIENT_DATA
        outcome.notes.append("the session calendar could not resolve this horizon")
        outcome.decision_timing = TIMING_UNKNOWN
        return outcome
    end = following[-1] if following else reference
    outcome.window_start, outcome.window_end = reference.closes_at, end.closes_at
    outcome.reference_at = reference.closes_at
    outcome.decision_timing = decision_timing(decision_at, outcome.window_start, outcome.window_end)

    def unavailable(session: Session, state: str, which: str) -> OutcomeMeasurement:
        if state == "not_final":
            outcome.status = OutcomeStatus.INSUFFICIENT_DATA
            outcome.notes.append(
                f"the {which} session's bar ({session.day.isoformat()}) was fetched before its close "
                f"was published: a partial-session snapshot, not an official close")
            return outcome
        series_past = series_as_of is not None and series_as_of > session.stamp
        market_past = data_as_of is not None and data_as_of >= session.published_at + STALE_SERIES
        if series_past:
            outcome.status = OutcomeStatus.INSUFFICIENT_DATA
            outcome.notes.append(
                f"no bar for the {which} session {session.day.isoformat()} although the series "
                f"continues past it; a neighbouring bar is not substituted")
        elif market_past:
            outcome.status = OutcomeStatus.INSUFFICIENT_DATA
            outcome.notes.append(
                f"no bar for the {which} session {session.day.isoformat()}: the instrument's series "
                f"stopped before it while other price data is well past it")
        else:
            outcome.status = OutcomeStatus.PENDING
            outcome.notes.append(
                f"the {which} session {session.day.isoformat()} is not in the price data yet")
        return outcome

    reference_bar, state = _final(bars, reference)
    if reference_bar is None:
        return unavailable(reference, state, "reference")
    end_bar, state = _final(bars, end)
    if end_bar is None:
        return unavailable(end, state, "end")
    if guard is not None and guard.crossing(instrument_id, reference_bar["fetched_at"],
                                            end_bar["fetched_at"]) is not None:
        outcome.status = OutcomeStatus.INSUFFICIENT_DATA
        outcome.notes.append(EXCLUDE_BASIS_BREAK)
        return outcome

    reference_price = reference_bar["close"] * _adjustment_factor(reference_bar)
    end_price = end_bar["close"] * _adjustment_factor(end_bar)
    outcome.reference_price = reference_price if reference_price > 0 else None
    outcome.end_price = end_price if end_price > 0 else None
    outcome.end_at = end.closes_at
    outcome.bars_observed = (window.bars or 0) + 1
    outcome.simple_return = simple_return(outcome.reference_price, outcome.end_price)
    outcome.log_return = log_return(outcome.reference_price, outcome.end_price)
    if outcome.simple_return is None:
        outcome.status = OutcomeStatus.INSUFFICIENT_DATA
        outcome.notes.append("a price was missing or non-positive")
        return outcome
    if abs(outcome.simple_return) > IMPLAUSIBLE_RETURN:
        outcome.status = OutcomeStatus.INVALID
        outcome.notes.append(
            f"implausible return {outcome.simple_return:+.1%} over {window.key} -- almost certainly "
            f"an unadjusted corporate action rather than a market move. Flagged, not clamped.")
        return outcome

    # Excursions: only sessions AFTER the reference close.
    used = [reference_bar, end_bar]
    path = [(session, _final(bars, session)[0]) for session in following]
    if path and all(bar is not None and bar.get("high") and bar.get("low") for _, bar in path) and (
            guard is None or guard.crossing_any(
                instrument_id, [reference_bar["fetched_at"]] + [bar["fetched_at"] for _, bar in path]) is None):
        highs = [bar["high"] * _adjustment_factor(bar) for _, bar in path]
        lows = [bar["low"] * _adjustment_factor(bar) for _, bar in path]
        found = excursions(outcome.expected_direction, outcome.reference_price, highs, lows)
        outcome.mfe, outcome.mae = found["mfe"], found["mae"]
        for key, at_name, seconds_name in (("mfe_index", "mfe_at", "time_to_mfe_seconds"),
                                           ("mae_index", "mae_at", "time_to_mae_seconds")):
            if found[key] is not None:
                session = path[found[key]][0]
                # A daily bar does not say WHEN inside the session the extreme
                # printed; the session close is the latest it can have been.
                setattr(outcome, at_name, session.closes_at)
                setattr(outcome, seconds_name, (session.closes_at - reference.closes_at).total_seconds())
        used += [bar for _, bar in path[:-1]]
    elif path:
        outcome.notes.append("high/low unavailable for every session of the window -- MFE and MAE "
                             "not computed rather than computed over a subset")

    outcome.realized_direction = realized_direction(outcome.simple_return, neutral_band)
    outcome.direction_result = classify_direction(
        outcome.expected_direction, outcome.simple_return, neutral_band)

    # The benchmark leg: the same two sessions, or nothing.
    benchmark_used: List[Dict[str, Any]] = []
    if venue == US_EQUITY:
        outcome.benchmark_id = BENCHMARK_ID
        bench_reference, bench_end = _final(benchmark_bars, reference)[0], _final(benchmark_bars, end)[0]
        if bench_reference is None or bench_end is None:
            outcome.notes.append("benchmark bar missing or not final for the reference or end session: "
                                 "no abnormal return")
        elif guard is not None and guard.crossing(BENCHMARK_ID, bench_reference["fetched_at"],
                                                  bench_end["fetched_at"]) is not None:
            outcome.notes.append(f"benchmark: {EXCLUDE_BASIS_BREAK}")
        else:
            outcome.benchmark_return = simple_return(
                bench_reference["close"] * _adjustment_factor(bench_reference),
                bench_end["close"] * _adjustment_factor(bench_end))
            if outcome.benchmark_return is not None:
                outcome.abnormal_return = outcome.simple_return - outcome.benchmark_return
            benchmark_used = [bench_reference, bench_end]

    outcome.status = OutcomeStatus.AVAILABLE

    # The forecast, on its own horizon only.
    if forecast and forecast.get("horizon") == window.key and \
            forecast.get("target") in (TARGET_ABNORMAL, TARGET_RAW):
        if forecast.get("label_version") == LABEL_DEFINITION and venue == US_EQUITY:
            realized, basis = _label_aligned(cutoff, instrument_id, window, forecast, bars,
                                             benchmark_bars, guard)
        else:
            realized = (outcome.abnormal_return if forecast.get("target") == TARGET_ABNORMAL
                        else outcome.simple_return)
            basis = ("outcome window: the forecast's label definition is not "
                     f"{LABEL_DEFINITION}, so its training interval and this window are not "
                     "the same sessions")
            if realized is None:
                basis = "not scored: no abnormal return (benchmark leg unavailable)"
        outcome.expected_return, outcome.error, outcome.absolute_error = None, None, None
        _apply_forecast(outcome, window, forecast, realized, basis)

    outcome.inputs_digest = _digest({
        "method": method_version, "instrument": instrument_id, "cutoff": cutoff.isoformat(),
        "horizon": window.key, "direction": outcome.expected_direction,
        "bars": sorted(_bar_key(bar) for bar in used),
        "benchmark": sorted(_bar_key(bar) for bar in benchmark_used),
        "forecast": [forecast.get("horizon"), forecast.get("target"), forecast.get("label_version"),
                     forecast.get("value")] if forecast else None,
    })
    return outcome


def measure_intraday(subject_kind: SubjectKind, subject_id: str, window: OutcomeWindow, *,
                     cutoff: datetime, direction: str, bars: Sequence[Dict[str, Any]],
                     data_as_of: Optional[datetime], series_as_of: Optional[datetime],
                     forecast: Optional[Dict[str, Any]] = None,
                     decision_at: Optional[datetime] = None, interval: str = "1m",
                     data_source: str = "", method_version: str = OUTCOME_METHOD_VERSION_PIT,
                     **context: Any) -> OutcomeMeasurement:
    """
    An intraday horizon under `v2`: the `v1` arithmetic (already point-in-time
    for minute bars), no expected return carried in, and the forecast rule
    applied -- a daily forecast is never scored on an intraday row.
    """
    outcome = measure_v1(subject_kind, subject_id, window, cutoff=cutoff, direction=direction,
                         bars=bars, data_as_of=data_as_of, series_as_of=series_as_of,
                         expected_return=None, interval=interval, data_source=data_source,
                         method_version=method_version, **context)
    outcome.decision_at = decision_at
    outcome.decision_timing = decision_timing(decision_at, outcome.window_start, outcome.window_end)
    realized = outcome.simple_return if outcome.status == OutcomeStatus.AVAILABLE else None
    _apply_forecast(outcome, window, forecast, realized if (forecast or {}).get("target") == TARGET_RAW
                    else None, "outcome window (intraday)")
    inside = [bar for bar in bars if outcome.reference_at is not None
              and outcome.reference_at <= bar["timestamp"] <= (outcome.end_at or outcome.reference_at)]
    outcome.inputs_digest = _digest({
        "method": method_version, "instrument": context.get("instrument_id"),
        "cutoff": cutoff.isoformat(), "horizon": window.key,
        "direction": outcome.expected_direction, "status": outcome.status.value,
        "bars": [_bar_key(bar) for bar in inside]})
    return outcome
