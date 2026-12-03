"""
src/impact/pit_study.py
-------------------------------
The point-in-time event study (`pit-study-v1`): labels, pre-event
baselines and the reaction-session volume, for the scheduled pipeline.

WHAT IS REUSED AND WHAT IS NEW
----------------------------------
The LABEL is not defined here. Every return label is resolved by
`src/impact/session_labels.resolve_session_label` -- the existing
`pit-session-v1` definition, unchanged -- once per window. This module
only decides which bars that function may see, classifies a label that
cannot be resolved yet, and adds the surrounding measurements.

THE DEFECTS OF THE LEGACY STUDY THIS REPLACES (src/impact/engine.py)
------------------------------------------------------------------------
The legacy engine treats a daily bar as known once its STAMP is at or
before the anchor. A US day bar is stamped at New York midnight and
carries that day's close, so for any event after midnight and before the
close is published:

  1. `price_before` is the event day's own close -- a price from the
     future of the event;
  2. the pre-event volatility includes the event day's return;
  3. the pre-event volume baseline includes the event day's volume;
  4. `dN` ends at the (N+1)-th session after the reaction session for a
     pre-market or intraday event, and at the N-th for an after-close
     one: two horizons under one name;
  5. the "event volume" is the bar stamped after the anchor, i.e. the
     NEXT session's volume for the same events;
  6. "post volatility" is taken over every bar after the anchor, so the
     value changes each time the price cache grows.

WHAT `dN` MEANS HERE (pit-session-v1, stated once, exactly)
---------------------------------------------------------------
R0 is the reaction session: the first session not yet closed at the
cutoff. The base is the official close of the session before R0. `dN` is
measured to the official close of the N-th session AFTER R0. So:

    sessions_after_reaction = N          (always, for every cutoff)
    sessions_in_interval    = N + 1      (R0 itself plus N)

`d1` is therefore the move over the reaction session AND the next one.
That is the definition the research database and the protected D20
design already use, and it is not altered here; both counts are stored
with every label so the name can never be misread.

THREE GUARDS THE LEGACY PATH DOES NOT HAVE
----------------------------------------------
* AVAILABILITY: a bar's close is used only once it was published, its
  volume only once extended hours ended (`pit-availability-v1`).
* FINALITY: a bar fetched BEFORE its own close was published is a
  partial-session snapshot, not an official close, and the cache never
  overwrites a stored bar. Such a bar is not used for any price here.
* BASIS: prices fetched on different split-adjustment vintages are never
  combined (`price-basis-v1`).

A label that fails any guard is `excluded` with the reason. A label
whose outcome session simply is not in the data yet is `pending`. Nothing
is filled, shifted to a neighbouring session, or estimated.

d20 IS NOT PRODUCED HERE. It is the target of the protected D20
experiment; the scheduled point-in-time windows are d1, d3, d5 and d10.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.impact import calculations as calc
from src.impact.engine import MIN_BASELINE_OBSERVATIONS
from src.impact.session_labels import (
    BENCHMARK_ID, EXCLUDE_NO_BENCH_OUTCOME, EXCLUDE_NO_OUTCOME_BAR, LABEL_DEFINITION,
    DailyBar, SessionLabel, resolve_session_label,
)
from src.marketdata.calendar import NEW_YORK, USEquityCalendar
from src.marketdata.candle_availability import (
    AVAILABILITY_RULE_VERSION, US_EQUITY, availability, close_known, venue_for, volume_known,
)
from src.marketdata.price_basis import BASIS_RULE_VERSION, EXCLUDE_BASIS_BREAK, PriceBasisGuard

PIT_STUDY_VERSION = "pit-study-v1"

#: The scheduled point-in-time windows: name -> N (sessions after the
#: reaction session). d20 is deliberately absent; see the module docstring.
SCHEDULED_WINDOWS: Tuple[Tuple[str, int], ...] = (("d1", 1), ("d3", 3), ("d5", 5), ("d10", 10))

#: Pre-event statistics use at most this many of the latest known
#: sessions, so the value does not depend on how much history happens to
#: be cached for an instrument.
BASELINE_SESSIONS = 60

#: How far one leg's data may run past an outcome session the other leg
#: still lacks before the label stops waiting (same bound, same reasoning,
#: as `STALE_SERIES` in the outcome engine).
STALE_SERIES_DAYS = 10

STATUS_RESOLVED = "resolved"
STATUS_PENDING = "pending"
STATUS_EXCLUDED = "excluded"

EXCLUDE_BAR_NOT_FINAL = ("a required daily bar was fetched before its session's close was "
                         "published: a partial-session snapshot, not an official close")
EXCLUDE_NO_BASELINE = "insufficient point-in-time history for the pre-event baseline"

_CALENDAR = USEquityCalendar()


def _parse(value) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        moment = value
    else:
        try:
            moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _iso(value) -> Optional[str]:
    return value.isoformat() if value is not None else None


@dataclass(frozen=True)
class PricedBar:
    """One cached daily bar with the provenance the guards need."""
    stamp: datetime
    open: Optional[float]
    close: Optional[float]
    adjusted_close: Optional[float]
    volume: Optional[float]
    fetched_at: Optional[datetime]
    source: str = ""

    @property
    def price(self) -> Optional[float]:
        return self.adjusted_close if self.adjusted_close is not None else self.close


def load_daily(conn: sqlite3.Connection, instrument_id: str) -> List[PricedBar]:
    """Every cached daily bar of one instrument, oldest first. Read-only."""
    bars = []
    for stamp, open_, close, adjusted, volume, fetched, source in conn.execute(
            "SELECT timestamp, open, close, adjusted_close, volume, fetched_at, source "
            "FROM price_candle_cache WHERE instrument_id = ? AND interval = '1d' "
            "ORDER BY timestamp", (instrument_id,)):
        moment = _parse(stamp)
        if moment is None:
            continue
        bars.append(PricedBar(moment, open_, close, adjusted, volume, _parse(fetched), source or ""))
    return bars


class Series:
    """
    One instrument's daily bars, classified once.

    `final` holds bars whose availability resolves AND that were fetched
    after their close was published, keyed by session date. `not_final`
    holds the session dates of bars that exist but fail the finality rule.
    """

    def __init__(self, instrument_id: str, bars: Sequence[PricedBar]):
        self.instrument_id = instrument_id
        self.final: Dict[date, PricedBar] = {}
        self.availability: Dict[date, Any] = {}
        self.not_final: set = set()
        self.unresolved = 0
        for bar in bars:
            av = availability(instrument_id, "1d", bar.stamp)
            if not av.resolved:
                self.unresolved += 1
                continue
            session = bar.stamp.astimezone(NEW_YORK).date() if venue_for(instrument_id) == US_EQUITY \
                else bar.stamp.astimezone(timezone.utc).date()
            if bar.fetched_at is None or bar.fetched_at < av.close_available_at:
                self.not_final.add(session)
                continue
            self.final[session] = bar
            self.availability[session] = av
        self.sessions: List[date] = sorted(self.final)
        self.latest_session: Optional[date] = self.sessions[-1] if self.sessions else None

    def volume_final(self, session: date) -> bool:
        """The bar's VOLUME is complete: fetched after extended hours ended."""
        bar, av = self.final.get(session), self.availability.get(session)
        return (bar is not None and av is not None and av.volume_available_at is not None
                and bar.fetched_at is not None and bar.fetched_at >= av.volume_available_at)

    def near(self, cutoff: datetime, before_days: int, after_days: int) -> List[DailyBar]:
        """Final bars in a window around the cutoff, in the form the label resolver takes."""
        low = (cutoff - timedelta(days=before_days)).date()
        high = (cutoff + timedelta(days=after_days)).date()
        return [DailyBar(self.final[s].stamp, self.final[s].price)
                for s in self.sessions if low <= s <= high]


@dataclass
class PreEventBaseline:
    """Statistics of the sessions whose data was published before the cutoff."""
    version: str = PIT_STUDY_VERSION
    eligible: bool = False
    reason: str = ""
    sessions_used: int = 0
    latest_session: Optional[date] = None
    latest_close_available_at: Optional[datetime] = None
    stamp_known_held_back: int = 0
    pre_volatility: Optional[float] = None
    volatility_returns: int = 0
    baseline_mean_volume: Optional[float] = None
    baseline_std_volume: Optional[float] = None
    volume_sessions: int = 0
    reaction_session: Optional[date] = None
    reaction_volume: Optional[float] = None
    reaction_volume_available_at: Optional[datetime] = None
    relative_volume: Optional[float] = None
    volume_zscore: Optional[float] = None
    inputs: List[Any] = field(default_factory=list)


def _consecutive(first: date, second: date) -> bool:
    """True when `second` is the NYSE session immediately after `first`."""
    cursor = first + timedelta(days=1)
    for _ in range(15):
        if _CALENDAR.session(cursor).is_trading_day:
            return cursor == second
        cursor += timedelta(days=1)
    return False


def pre_event_baseline(series: Series, cutoff: datetime, guard: Optional[PriceBasisGuard] = None,
                       lookback: int = BASELINE_SESSIONS,
                       minimum: int = MIN_BASELINE_OBSERVATIONS) -> PreEventBaseline:
    """
    Pre-event volatility and volume baseline from sessions published
    before the cutoff -- the event session can never be among them.

    Volatility is the realized volatility of close-to-close returns between
    CONSECUTIVE sessions only; a return across a missing session is not a
    one-session return and is left out. Volume uses only sessions whose
    full-day volume was complete and published by the cutoff.
    """
    out = PreEventBaseline()
    instrument_id = series.instrument_id
    if venue_for(instrument_id) != US_EQUITY:
        out.reason = "no verified session calendar for this venue: pre-event baseline not computed"
        return out

    known: List[date] = []
    for session in series.sessions:
        av = series.availability[session]
        if series.final[session].stamp > cutoff:
            break
        if close_known(av, cutoff):
            known.append(session)
        else:
            out.stamp_known_held_back += 1          # stamped before the cutoff, close not yet published
    known = known[-lookback:]
    out.sessions_used = len(known)
    if len(known) < minimum:
        out.reason = f"{EXCLUDE_NO_BASELINE}: {len(known)} known sessions, need {minimum}"
        return out

    bars = [series.final[s] for s in known]
    if guard is not None and guard.crossing_any(instrument_id, [b.fetched_at for b in bars]) is not None:
        out.reason = EXCLUDE_BASIS_BREAK
        return out

    returns = []
    for previous, current in zip(known, known[1:]):
        if _consecutive(previous, current):
            value = calc.compute_return(series.final[previous].price, series.final[current].price)
            if value is not None:
                returns.append(value)
    out.volatility_returns = len(returns)
    out.pre_volatility = calc.realized_volatility(returns)

    volumes = [series.final[s].volume for s in known
               if series.final[s].volume is not None
               and volume_known(series.availability[s], cutoff) and series.volume_final(s)]
    out.volume_sessions = len(volumes)
    out.baseline_mean_volume, out.baseline_std_volume = calc.baseline_statistics(volumes)

    out.latest_session = known[-1]
    out.latest_close_available_at = series.availability[known[-1]].close_available_at
    out.inputs = [[s.isoformat(), series.final[s].price, series.final[s].volume] for s in known]
    out.eligible = True
    return out


@dataclass
class WindowLabel:
    """One resolved, pending or excluded label, with everything needed to audit it."""
    window_name: str
    sessions_after_reaction: int
    status: str
    label: SessionLabel
    exclusion_reason: str = ""
    resolved_at: Optional[datetime] = None
    reaction_open_price: Optional[float] = None
    benchmark_reaction_open_price: Optional[float] = None
    open_to_close_return: Optional[float] = None
    open_to_close_abnormal: Optional[float] = None
    post_volatility: Optional[float] = None
    volatility_change_pct: Optional[float] = None
    inputs_digest: str = ""

    @property
    def sessions_in_interval(self) -> int:
        return self.sessions_after_reaction + 1


def _digest(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _sessions_between(first: date, last: date) -> List[date]:
    out, cursor = [], first
    while cursor <= last:
        if _CALENDAR.session(cursor).is_trading_day:
            out.append(cursor)
        cursor += timedelta(days=1)
    return out


def resolve_window(cutoff: datetime, instrument: Series, benchmark: Series, window_name: str,
                   sessions_after: int, guard: Optional[PriceBasisGuard] = None,
                   pre_volatility: Optional[float] = None) -> WindowLabel:
    """
    Resolve one `pit-session-v1` window and classify the result.

    The resolver sees only FINAL bars. A session it cannot find is then
    told apart here: the bar exists but is a partial snapshot (excluded),
    the session is later than the newest data held (pending), or the bar
    is simply missing (excluded, with the resolver's own reason).
    """
    span = sessions_after * 2 + 20
    label = resolve_session_label(
        cutoff, instrument.instrument_id, instrument.near(cutoff, 14, span),
        benchmark.near(cutoff, 14, span), end_offset=sessions_after, window_name=window_name)
    out = WindowLabel(window_name, sessions_after, STATUS_EXCLUDED, label, label.exclusion_reason)

    if not label.eligible:
        needed = [(instrument, label.base_session), (instrument, label.outcome_session),
                  (benchmark, label.base_session), (benchmark, label.outcome_session)]
        if any(day is not None and day in series.not_final for series, day in needed):
            out.exclusion_reason = EXCLUDE_BAR_NOT_FINAL
        elif label.exclusion_reason in (EXCLUDE_NO_OUTCOME_BAR, EXCLUDE_NO_BENCH_OUTCOME):
            waiting_on = instrument if label.exclusion_reason == EXCLUDE_NO_OUTCOME_BAR else benchmark
            other = benchmark if waiting_on is instrument else instrument
            if (label.outcome_session is not None and (waiting_on.latest_session is None
                                                       or waiting_on.latest_session < label.outcome_session)):
                # The data has not reached the outcome session yet -- unless
                # the OTHER series is already well past it, in which case
                # this one has stopped (delisting, a frozen basis) and will
                # never deliver the bar: say so instead of waiting forever.
                moved_on = (other.latest_session is not None and other.latest_session
                            >= label.outcome_session + timedelta(days=STALE_SERIES_DAYS))
                if moved_on:
                    out.exclusion_reason = (f"{label.exclusion_reason}; the series ends at "
                                            f"{_iso(waiting_on.latest_session)} while the other leg is "
                                            f"already past {_iso(label.outcome_session)}")
                else:
                    out.status = STATUS_PENDING
        return out

    base_bar, outcome_bar = instrument.final[label.base_session], instrument.final[label.outcome_session]
    bench_base, bench_outcome = benchmark.final[label.base_session], benchmark.final[label.outcome_session]
    if guard is not None and (
            guard.crossing(instrument.instrument_id, base_bar.fetched_at, outcome_bar.fetched_at) is not None
            or guard.crossing(benchmark.instrument_id, bench_base.fetched_at,
                              bench_outcome.fetched_at) is not None):
        out.exclusion_reason = EXCLUDE_BASIS_BREAK
        return out

    out.status = STATUS_RESOLVED
    out.exclusion_reason = ""
    out.resolved_at = label.instrument_outcome_available_at

    # Auxiliary: the same window entered at the reaction session's open.
    reaction, bench_reaction = instrument.final.get(label.reaction_session), \
        benchmark.final.get(label.reaction_session)
    if (reaction is not None and bench_reaction is not None and reaction.open and bench_reaction.open
            and (guard is None or guard.crossing(instrument.instrument_id, reaction.fetched_at,
                                                 outcome_bar.fetched_at) is None)):
        out.reaction_open_price, out.benchmark_reaction_open_price = reaction.open, bench_reaction.open
        raw = calc.compute_return(reaction.open, outcome_bar.price)
        bench_raw = calc.compute_return(bench_reaction.open, bench_outcome.price)
        if raw is not None and bench_raw is not None:
            out.open_to_close_return = raw
            out.open_to_close_abnormal = calc.compute_abnormal_return(
                raw, calc.expected_return_market_adjusted(bench_raw))

    # Realized volatility over the label's own sessions (base -> R0 -> ... -> R_N),
    # only when every one of them has a final bar on one basis.
    path = [label.base_session] + _sessions_between(label.reaction_session, label.outcome_session)
    if all(day in instrument.final for day in path) and (
            guard is None or guard.crossing_any(
                instrument.instrument_id, [instrument.final[d].fetched_at for d in path]) is None):
        returns = [calc.compute_return(instrument.final[a].price, instrument.final[b].price)
                   for a, b in zip(path, path[1:])]
        out.post_volatility = calc.realized_volatility(returns)
        out.volatility_change_pct = calc.volatility_change_pct(pre_volatility, out.post_volatility)

    out.inputs_digest = _digest({
        "definition": LABEL_DEFINITION, "window": window_name, "cutoff": cutoff.isoformat(),
        "instrument": instrument.instrument_id,
        "sessions": [_iso(label.base_session), _iso(label.reaction_session), _iso(label.outcome_session)],
        "prices": [label.instrument_base_price, label.instrument_outcome_price,
                   label.benchmark_base_price, label.benchmark_outcome_price],
    })
    return out


def reaction_volume(baseline: PreEventBaseline, instrument: Series,
                    reaction_session: Optional[date]) -> None:
    """
    The reaction session's volume against the pre-event baseline. An
    OUTCOME: knowable only once that session's extended hours have ended,
    and recorded with that moment. Fills `baseline` in place.
    """
    if not baseline.eligible or reaction_session is None:
        return
    baseline.reaction_session = reaction_session
    if not instrument.volume_final(reaction_session):
        return
    bar = instrument.final[reaction_session]
    baseline.reaction_volume = bar.volume
    baseline.reaction_volume_available_at = instrument.availability[reaction_session].volume_available_at
    baseline.relative_volume = calc.relative_volume(bar.volume, baseline.baseline_mean_volume)
    baseline.volume_zscore = calc.volume_zscore(bar.volume, baseline.baseline_mean_volume,
                                                baseline.baseline_std_volume)


@dataclass
class PitStudy:
    observation_id: str
    event_id: Optional[str]
    instrument_id: str
    cutoff: datetime
    baseline: PreEventBaseline
    windows: List[WindowLabel]


def build_study(observation_id: str, event_id: Optional[str], cutoff: datetime,
                instrument: Series, benchmark: Series,
                guard: Optional[PriceBasisGuard] = None,
                windows: Sequence[Tuple[str, int]] = SCHEDULED_WINDOWS) -> PitStudy:
    """One observation: its pre-event baseline and every scheduled window."""
    if cutoff.tzinfo is None:
        raise ValueError("cutoff must be timezone-aware")
    cutoff = cutoff.astimezone(timezone.utc)
    baseline = pre_event_baseline(instrument, cutoff, guard)
    resolved = [resolve_window(cutoff, instrument, benchmark, name, offset, guard,
                               pre_volatility=baseline.pre_volatility if baseline.eligible else None)
                for name, offset in windows]
    reaction = next((w.label.reaction_session for w in resolved if w.label.reaction_session), None)
    eligible_event = any(w.label.eligible or w.status == STATUS_PENDING for w in resolved)
    # The reaction-session volume is reported only for events the label
    # definition accepts: for an event during a session, "the reaction
    # session's volume" already contains volume traded before the event.
    if eligible_event:
        reaction_volume(baseline, instrument, reaction)
    return PitStudy(observation_id, event_id, instrument.instrument_id, cutoff, baseline, resolved)


# ======================================================================
# Persistence
# ======================================================================

def label_row(study: PitStudy, window: WindowLabel, computed_at: str) -> Tuple:
    label = window.label
    resolved = window.status == STATUS_RESOLVED
    return (
        study.observation_id, label.definition, window.window_name, study.event_id,
        study.instrument_id, BENCHMARK_ID, study.cutoff.isoformat(), window.status,
        window.exclusion_reason,
        _iso(label.reaction_session), _iso(label.base_session), _iso(label.outcome_session),
        window.sessions_after_reaction, window.sessions_in_interval,
        label.instrument_base_price if resolved else None,
        _iso(label.instrument_base_available_at) if resolved else None,
        label.instrument_outcome_price if resolved else None,
        _iso(label.instrument_outcome_available_at) if resolved else None,
        label.benchmark_base_price if resolved else None,
        _iso(label.benchmark_base_available_at) if resolved else None,
        label.benchmark_outcome_price if resolved else None,
        _iso(label.benchmark_outcome_available_at) if resolved else None,
        label.raw_return if resolved else None,
        label.benchmark_return if resolved else None,
        label.abnormal_return if resolved else None,
        window.reaction_open_price, window.benchmark_reaction_open_price,
        window.open_to_close_return, window.open_to_close_abnormal,
        window.post_volatility, window.volatility_change_pct,
        _iso(window.resolved_at), window.inputs_digest, PIT_STUDY_VERSION, computed_at,
    )


def baseline_row(study: PitStudy, computed_at: str) -> Tuple:
    b = study.baseline
    return (
        study.observation_id, PIT_STUDY_VERSION, study.event_id, study.instrument_id,
        study.cutoff.isoformat(), int(b.eligible), b.reason, b.sessions_used,
        _iso(b.latest_session), _iso(b.latest_close_available_at), b.stamp_known_held_back,
        b.pre_volatility, b.volatility_returns, b.baseline_mean_volume, b.baseline_std_volume,
        b.volume_sessions, _iso(b.reaction_session), b.reaction_volume,
        _iso(b.reaction_volume_available_at), b.relative_volume, b.volume_zscore,
        _digest({"cutoff": study.cutoff.isoformat(), "inputs": b.inputs}) if b.eligible else "",
        computed_at,
    )


def persist(conn: sqlite3.Connection, studies: Sequence[PitStudy],
            computed_at: Optional[str] = None) -> Dict[str, int]:
    """
    Write studies. A stored RESOLVED label is never replaced: a different
    recomputation is logged to `pit_label_revisions` and the stored row
    stays. Pending and excluded rows are replaced. No commit here.
    """
    from src.data_access.pit_schema import BASELINE_COLUMNS, LABEL_COLUMNS

    stamp = computed_at or datetime.now(timezone.utc).isoformat()
    counts = {"written": 0, "kept_resolved": 0, "revisions": 0, "baselines": 0}
    label_sql = (f"INSERT OR REPLACE INTO pit_event_labels ({', '.join(LABEL_COLUMNS)}) "
                 f"VALUES ({','.join('?' * len(LABEL_COLUMNS))})")
    baseline_sql = (f"INSERT OR REPLACE INTO pit_event_baselines ({', '.join(BASELINE_COLUMNS)}) "
                    f"VALUES ({','.join('?' * len(BASELINE_COLUMNS))})")
    for study in studies:
        stored = {row[0]: row[1:] for row in conn.execute(
            "SELECT window_name, status, inputs_digest, raw_return FROM pit_event_labels "
            "WHERE observation_id = ? AND label_definition = ?", (study.observation_id, LABEL_DEFINITION))}
        for window in study.windows:
            previous = stored.get(window.window_name)
            if previous is not None and previous[0] == STATUS_RESOLVED:
                if window.status != STATUS_RESOLVED or window.inputs_digest != previous[1]:
                    conn.execute(
                        "INSERT OR IGNORE INTO pit_label_revisions VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (study.observation_id, LABEL_DEFINITION, window.window_name,
                         window.inputs_digest or f"status:{window.status}:{window.exclusion_reason}",
                         previous[1], previous[2],
                         window.label.raw_return if window.status == STATUS_RESOLVED else None,
                         window.status,
                         "recomputation differs from the stored resolved label; stored row kept",
                         stamp))
                    counts["revisions"] += 1
                counts["kept_resolved"] += 1
                continue
            conn.execute(label_sql, label_row(study, window, stamp))
            counts["written"] += 1
        _persist_baseline(conn, study, stamp, baseline_sql, counts)
    return counts


#: M03 (QB-082): the reaction-session OUTCOME fields of a baseline row. Once
#: final (reaction_volume known) they are immutable, like a resolved label.
BASELINE_OUTCOME_FIELDS = ("reaction_session", "reaction_volume", "reaction_volume_available_at",
                           "relative_volume", "volume_zscore")


def _persist_baseline(conn: sqlite3.Connection, study: PitStudy, stamp: str, baseline_sql: str,
                      counts: Dict[str, int]) -> None:
    """
    M03 (QB-082). A new baseline is written; an UNCHANGED one is left alone
    (its computed_at too, so a re-run writes nothing); a CHANGED one is
    appended to pit_event_baseline_revisions with both versions first. A row
    whose outcome is not final then takes the recomputed values; a FINAL row
    is kept whole (features, outcome and digest stay consistent), and the
    same divergence is recorded once, not on every later run.
    """
    import json
    from src.data_access.pit_schema import BASELINE_COLUMNS

    new = dict(zip(BASELINE_COLUMNS, baseline_row(study, stamp)))
    stored_row = conn.execute(
        f"SELECT {', '.join(BASELINE_COLUMNS)} FROM pit_event_baselines "
        f"WHERE observation_id = ? AND study_version = ?",
        (new["observation_id"], new["study_version"])).fetchone()
    counts.setdefault("baselines_unchanged", 0)
    counts.setdefault("baseline_revisions", 0)
    if stored_row is None:
        conn.execute(baseline_sql, tuple(new[c] for c in BASELINE_COLUMNS))
        counts["baselines"] += 1
        return
    stored = dict(zip(BASELINE_COLUMNS, stored_row))
    changed = [c for c in BASELINE_COLUMNS if c != "computed_at" and stored[c] != new[c]]
    if not changed:
        counts["baselines_unchanged"] += 1
        return
    outcome_final = stored["reaction_volume"] is not None
    # Review finding: a final row is kept WHOLE (its features, outcome and
    # digest stay mutually consistent); a non-final row takes the new values.
    merged = dict(stored) if outcome_final else dict(new)
    comparable = json.dumps({k: v for k, v in new.items() if k != "computed_at"}, sort_keys=True, default=str)
    last = conn.execute(
        "SELECT recomputed_row_json FROM pit_event_baseline_revisions WHERE observation_id = ? "
        "AND study_version = ? ORDER BY revision DESC LIMIT 1",
        (new["observation_id"], new["study_version"])).fetchone()
    if outcome_final and last is not None:
        previous = {k: v for k, v in json.loads(last[0]).items() if k != "computed_at"}
        if json.dumps(previous, sort_keys=True, default=str) == comparable:
            counts["baselines_unchanged"] += 1      # this divergence is already recorded
            return
    revision = conn.execute(
        "SELECT COALESCE(MAX(revision), 0) + 1 FROM pit_event_baseline_revisions "
        "WHERE observation_id = ? AND study_version = ?",
        (new["observation_id"], new["study_version"])).fetchone()[0]
    conn.execute("INSERT INTO pit_event_baseline_revisions VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (new["observation_id"], new["study_version"], revision, json.dumps(changed),
                  json.dumps(stored, sort_keys=True, default=str),
                  json.dumps(new, sort_keys=True, default=str), int(outcome_final),
                  stored.get("inputs_digest") or "", new.get("inputs_digest") or "", stamp))
    counts["baseline_revisions"] += 1
    if any(stored[c] != merged[c] for c in BASELINE_COLUMNS if c != "computed_at"):
        conn.execute(baseline_sql, tuple(merged[c] for c in BASELINE_COLUMNS))
        counts["baselines"] += 1
    else:
        counts["baselines_unchanged"] += 1


def cutoff_category(cutoff: datetime) -> str:
    """
    Where a cutoff falls relative to the NYSE session it would react in.
    `legacy_leak` marks the categories in which the legacy study took the
    event day's own close as `price_before`.
    """
    local = cutoff.astimezone(NEW_YORK)
    window = _CALENDAR.session(local.date())
    if not window.is_trading_day:
        return "non_session_day"
    published = window.closes_at + timedelta(minutes=15)
    if cutoff < window.opens_at:
        return "pre_market"                    # legacy: event day's close used as base (leak)
    if cutoff < window.closes_at:
        return "regular_hours"                 # legacy: same leak; pit-session-v1: excluded
    if cutoff < published:
        return "close_margin"                  # legacy: same leak; pit-session-v1: excluded
    return "after_close"


LEGACY_LEAK_CATEGORIES = ("pre_market", "regular_hours", "close_margin")

METHODOLOGY = {
    "study_version": PIT_STUDY_VERSION,
    "label_definition": LABEL_DEFINITION,
    "availability_rule": AVAILABILITY_RULE_VERSION,
    "price_basis_rule": BASIS_RULE_VERSION,
    "windows": {name: {"sessions_after_reaction": n, "sessions_in_interval": n + 1}
                for name, n in SCHEDULED_WINDOWS},
    "baseline_sessions": BASELINE_SESSIONS,
    "min_baseline_sessions": MIN_BASELINE_OBSERVATIONS,
}
