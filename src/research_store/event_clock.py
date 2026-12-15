"""
src/research_store/event_clock.py
---------------------------------
M10A (E7, E8): the decision time and the entry plan of an event.

* `exchange-calendar-v1`: the regular session 09:30-16:00 America/New_York, the NYSE
  holidays and 13:00 early closes of `src/marketdata/calendar.py` (rules, read-only),
  plus the unscheduled full-day closures of `timeutil.UNSCHEDULED_CLOSURES`. DST is the
  zone database's. Tested against a versioned table of 2016-2026 closures and early closes.
* `decision-time-v1` (E8): decision = SEC acceptance datetime + 2 minutes. No trading
  outside the regular session.
* `entry-variants-v1` (E7), with the effective decision D = the decision time, or the next
  regular open when the decision is outside a session:
    B  the first regular-session OPEN strictly after the decision (daily bars);
    A  D + 5 minutes, inside the session of D; if that is not before the session close, the
       next session's open + 5 minutes (minute bars);
    C  the session's open + 30 minutes, for the first session whose open + 30 minutes is at
       or after the decision (minute bars).
  The entry price is the OPEN of the first bar that starts at or after the entry time with
  volume > 0, inside the entry session (never a later session; missing = excluded, named).
* Horizon h (1, 3, 5, 10): h sessions counting the entry session; the exit is the CLOSE of
  the h-th session (entry session = session 1).

Worked examples: docs/quanonic/research/EVENT_STUDY_V2_SPEC.md section 3 (and the tests).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from src.research_store.timeutil import NEW_YORK, ResearchCalendar, parse_utc, utc_iso

CALENDAR_VERSION = "exchange-calendar-v1"
DECISION_RULE = "decision-time-v1"
ENTRY_RULE = "entry-variants-v1"
DECISION_DELAY = timedelta(minutes=2)
VARIANT_A_DELAY = timedelta(minutes=5)
VARIANT_C_DELAY = timedelta(minutes=30)
VARIANTS = ("A", "B", "C")
HORIZONS = (1, 3, 5, 10)


@dataclass(frozen=True)
class EntryPlan:
    variant: str
    decision_utc: str
    entry_session: str            # US/Eastern date of the entry session
    entry_time_utc: str           # the earliest moment the entry bar may start
    bar_kind: str                 # 'daily-open' (B) or 'minute' (A, C)
    timing: str                   # pre-open | intraday | post-close | non-session-day (of the decision)

    def exit_session(self, horizon: int, calendar: Optional[ResearchCalendar] = None) -> str:
        return horizon_sessions(self.entry_session, horizon, calendar)[-1]


def decision_time(acceptance_utc: str) -> str:
    """E8: the SEC acceptance datetime (store UTC text) + 2 minutes."""
    return utc_iso(parse_utc(acceptance_utc) + DECISION_DELAY)


def _timing(moment: datetime, calendar: ResearchCalendar) -> str:
    day = moment.astimezone(NEW_YORK).date()
    opens, closes = calendar.session_window(day)
    if opens is None:
        return "non-session-day"
    if moment < opens:
        return "pre-open"
    if moment < closes:
        return "intraday"
    return "post-close"


def _next_open_after(moment: datetime, calendar: ResearchCalendar, *, strictly: bool) -> datetime:
    day = moment.astimezone(NEW_YORK).date()
    opens, _closes = calendar.session_window(day)
    if opens is not None and (opens > moment or (not strictly and opens == moment)):
        return opens
    return calendar.open_utc(calendar.next_session(day))


def _session_of(moment: datetime) -> date:
    return moment.astimezone(NEW_YORK).date()


def entry_plan(decision_utc: str, variant: str, calendar: Optional[ResearchCalendar] = None) -> EntryPlan:
    if variant not in VARIANTS:
        raise ValueError("variant is A, B or C")
    calendar = calendar or ResearchCalendar()
    decision = parse_utc(decision_utc)
    timing = _timing(decision, calendar)
    if variant == "B":
        opens = _next_open_after(decision, calendar, strictly=True)
        return EntryPlan("B", decision_utc, _session_of(opens).isoformat(), utc_iso(opens), "daily-open", timing)
    if variant == "A":
        if timing == "intraday":
            effective = decision
        else:
            effective = _next_open_after(decision, calendar, strictly=False)
        entry = effective + VARIANT_A_DELAY
        day = _session_of(effective)
        _opens, closes = calendar.session_window(day)
        if entry >= closes:
            nxt = calendar.open_utc(calendar.next_session(day))
            entry = nxt + VARIANT_A_DELAY
        return EntryPlan("A", decision_utc, _session_of(entry).isoformat(), utc_iso(entry), "minute", timing)
    # C: the first session whose open + 30 min is at or after the decision
    day = _session_of(decision)
    opens, _closes = calendar.session_window(day)
    if opens is not None and opens + VARIANT_C_DELAY >= decision:
        entry = opens + VARIANT_C_DELAY
    else:
        entry = calendar.open_utc(calendar.next_session(day)) + VARIANT_C_DELAY
    return EntryPlan("C", decision_utc, _session_of(entry).isoformat(), utc_iso(entry), "minute", timing)


def horizon_sessions(entry_session: str, horizon: int, calendar: Optional[ResearchCalendar] = None) -> List[str]:
    """The h sessions of a horizon, the entry session first."""
    if horizon < 1:
        raise ValueError("a horizon is at least one session")
    calendar = calendar or ResearchCalendar()
    day = date.fromisoformat(entry_session)
    if not calendar.is_session(day):
        raise ValueError("the entry session is not a trading session")
    out = [day]
    while len(out) < horizon:
        out.append(calendar.next_session(out[-1]))
    return [d.isoformat() for d in out]


def sessions_before(session: str, count: int, calendar: Optional[ResearchCalendar] = None) -> List[str]:
    """`count` sessions strictly before `session`, oldest first."""
    calendar = calendar or ResearchCalendar()
    out, cursor = [], date.fromisoformat(session)
    while len(out) < count:
        cursor = calendar.previous_session(cursor)
        out.append(cursor)
    return [d.isoformat() for d in reversed(out)]


def entry_from_minutes(plan: EntryPlan, minute_bars: List[dict]) -> Optional[dict]:
    """The first minute bar of the entry session starting at/after the entry time with volume > 0."""
    for bar in sorted(minute_bars, key=lambda b: b["minute_utc"]):
        if bar["session_date"] != plan.entry_session or bar["minute_utc"] < plan.entry_time_utc:
            continue
        if bar["volume"] and bar["volume"] > 0:
            return bar
    return None


def calendar_table(years) -> dict:
    """{date: 'closed:<reason>' | 'early-close'} for the given years (the versioned test table source)."""
    from src.marketdata.calendar import early_closes, holidays
    from src.research_store.timeutil import UNSCHEDULED_CLOSURES
    out = {}
    for year in years:
        for day, name in holidays(year).items():
            out[day.isoformat()] = "closed:" + name
        for day in early_closes(year):
            out[day.isoformat()] = "early-close"
    for day, name in UNSCHEDULED_CLOSURES.items():
        if day.year in years:
            out[day.isoformat()] = "closed:" + name
    return out


__all__ = ["CALENDAR_VERSION", "DECISION_RULE", "ENTRY_RULE", "EntryPlan", "decision_time", "entry_plan",
           "horizon_sessions", "sessions_before", "entry_from_minutes", "VARIANTS", "HORIZONS", "calendar_table"]
_ = timezone  # imported for type clarity of aware datetimes
