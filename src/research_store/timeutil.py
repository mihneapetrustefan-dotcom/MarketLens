"""
src/research_store/timeutil.py
------------------------------
Fixed-format UTC timestamps and the research session calendar (M09, A1).

Every timestamp in the research store is TEXT in exactly one format,
`YYYY-MM-DDTHH:MM:SSZ` (UTC, whole seconds), so a string comparison is a time
comparison and `knowable_at <= ?` is a correct point-in-time filter.

Point-in-time rounding is conservative: a vendor time with a fractional second is
rounded UP to the next whole second (a fact is never made knowable earlier than it was).

The session calendar reuses the production rules (`src/marketdata/calendar.py`,
read-only; not modified) and adds, for research only, the unscheduled full-day
closures since 2016 that those rules do not know (national days of mourning).
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterator, Optional, Tuple

from src.marketdata.calendar import NEW_YORK, REGULAR_OPEN, USEquityCalendar

UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
UTC_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

#: Unscheduled NYSE full-day closures since 2016 (not in the production rules).
UNSCHEDULED_CLOSURES = {
    date(2018, 12, 5): "national day of mourning (President George H. W. Bush)",
    date(2025, 1, 9): "national day of mourning (President Jimmy Carter)",
}

_RFC3339 = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$")


class TimeFormatError(ValueError):
    """A timestamp is not in an accepted format (the value itself is never echoed)."""


def utc_iso(moment: datetime) -> str:
    """`moment` (timezone-aware) as the store's fixed UTC text. Naive datetimes are refused."""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise TimeFormatError("naive datetime refused: research-store times must be timezone-aware")
    moment = moment.astimezone(timezone.utc)
    if moment.microsecond:
        moment = moment.replace(microsecond=0) + timedelta(seconds=1)
    return moment.strftime(UTC_FORMAT)


def now_utc() -> str:
    return utc_iso(datetime.now(timezone.utc))


def parse_utc(text: str) -> datetime:
    """The store's fixed UTC text back to an aware datetime (strict)."""
    if not isinstance(text, str) or not UTC_PATTERN.match(text):
        raise TimeFormatError("not a research-store UTC timestamp (YYYY-MM-DDTHH:MM:SSZ)")
    return datetime.strptime(text, UTC_FORMAT).replace(tzinfo=timezone.utc)


def is_store_time(text) -> bool:
    return isinstance(text, str) and bool(UTC_PATTERN.match(text))


def parse_vendor_time(text: str) -> datetime:
    """
    An RFC 3339 vendor time (`2016-01-04T05:00:00Z`, `...:00.123456Z`, `...+00:00`).
    A time without an offset is refused: guessing a zone would be imputation.
    """
    if not isinstance(text, str):
        raise TimeFormatError("vendor time is not text")
    match = _RFC3339.match(text.strip())
    if not match or match.group(8) is None:
        raise TimeFormatError("vendor time is not RFC 3339 with an offset")
    year, month, day, hour, minute, second = (int(match.group(i)) for i in range(1, 7))
    fraction = match.group(7)
    micro = int((fraction[1:] + "000000")[:6]) if fraction else 0
    offset_text = match.group(8)
    if offset_text == "Z":
        tz = timezone.utc
    else:
        sign = 1 if offset_text[0] == "+" else -1
        digits = offset_text[1:].replace(":", "")
        tz = timezone(sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:])))
    return datetime(year, month, day, hour, minute, second, micro, tzinfo=tz).astimezone(timezone.utc)


def vendor_time_to_store(text: str) -> str:
    return utc_iso(parse_vendor_time(text))


def parse_sec_acceptance(text: str) -> datetime:
    """
    An EDGAR header ACCEPTANCE-DATETIME (`YYYYMMDDHHMMSS`, US/Eastern wall time, DST
    handled by the zone database) as an aware UTC datetime.
    """
    if not isinstance(text, str) or not re.match(r"^\d{14}$", text.strip()):
        raise TimeFormatError("ACCEPTANCE-DATETIME is not YYYYMMDDHHMMSS")
    local = datetime.strptime(text.strip(), "%Y%m%d%H%M%S").replace(tzinfo=NEW_YORK)
    return local.astimezone(timezone.utc)


def parse_date(text: str) -> date:
    if not isinstance(text, str) or not DATE_PATTERN.match(text):
        raise TimeFormatError("not a YYYY-MM-DD date")
    return date.fromisoformat(text)


class ResearchCalendar:
    """US equity sessions for research: the production rules plus `UNSCHEDULED_CLOSURES`."""

    def __init__(self):
        self._rules = USEquityCalendar()

    def session_window(self, day: date) -> Tuple[Optional[datetime], Optional[datetime]]:
        if day in UNSCHEDULED_CLOSURES:
            return None, None
        window = self._rules.session(day)
        return window.opens_at, window.closes_at

    def is_session(self, day: date) -> bool:
        return self.session_window(day)[0] is not None

    def close_utc(self, day: date) -> datetime:
        closes = self.session_window(day)[1]
        if closes is None:
            raise ValueError("not a trading session")
        return closes

    def open_utc(self, day: date) -> datetime:
        opens = self.session_window(day)[0]
        if opens is None:
            raise ValueError("not a trading session")
        return opens

    def previous_session(self, day: date) -> date:
        cursor = day - timedelta(days=1)
        for _ in range(15):
            if self.is_session(cursor):
                return cursor
            cursor -= timedelta(days=1)
        raise ValueError("no session in the previous 15 days")

    def next_session(self, day: date) -> date:
        cursor = day + timedelta(days=1)
        for _ in range(15):
            if self.is_session(cursor):
                return cursor
            cursor += timedelta(days=1)
        raise ValueError("no session in the next 15 days")

    def sessions(self, start: date, end: date) -> Iterator[date]:
        cursor = start
        while cursor <= end:
            if self.is_session(cursor):
                yield cursor
            cursor += timedelta(days=1)

    def session_open_on_or_after(self, day: date) -> date:
        return day if self.is_session(day) else self.next_session(day)


#: Timing labels for an event time against the regular session (US/Eastern).
TIMING_PRE_OPEN = "pre-open"
TIMING_INTRADAY = "intraday"
TIMING_POST_CLOSE = "post-close"
TIMING_NON_SESSION_DAY = "non-session-day"


def classify_session_timing(moment_utc: datetime, calendar: Optional[ResearchCalendar] = None):
    """
    (`local_date`, `timing`, `first_reaction_session`) for an event time.

    * pre-open: before 09:30 ET on a session day -> reacts that session;
    * intraday: from the open up to (not including) the close -> reacts that session;
    * post-close: at or after the close (13:00 on early closes) -> next session;
    * non-session-day: a weekend or holiday -> the next session.
    """
    calendar = calendar or ResearchCalendar()
    local = moment_utc.astimezone(NEW_YORK)
    day = local.date()
    opens, closes = calendar.session_window(day)
    if opens is None:
        return day, TIMING_NON_SESSION_DAY, calendar.next_session(day)
    if moment_utc < opens:
        return day, TIMING_PRE_OPEN, day
    if moment_utc < closes:
        return day, TIMING_INTRADAY, day
    return day, TIMING_POST_CLOSE, calendar.next_session(day)


def regular_open_utc(day: date) -> datetime:
    """09:30 ET on `day` in UTC (whether or not it is a session)."""
    return datetime.combine(day, REGULAR_OPEN, NEW_YORK).astimezone(timezone.utc)


def end_of_day_utc(day: date) -> datetime:
    """23:59:59 ET on `day` in UTC."""
    return datetime.combine(day, time(23, 59, 59), NEW_YORK).astimezone(timezone.utc)
