"""
src/marketdata/candle_availability.py
-------------------------------------------
When a cached candle's values actually became knowable (TD-29).

THE DEFECT
--------------
Polygon's v2 aggregate timestamp `t` is the START of the aggregate
window. A US-equity day bar is stamped at New York MIDNIGHT (04:00 UTC
in EDT, 05:00 UTC in EST); a crypto day bar at 00:00 UTC. The feature
engine and the event-study engine treated a candle as known once its
STAMP was <= the cutoff, so a pre-market or intraday event "knew" the
close of a session that had not happened yet (TD-29: 880 of 1,096 T7
observations).

THE SEMANTICS, ESTABLISHED FROM THE CACHE ITSELF (2026-11-10)
------------------------------------------------------------------
* Every one of 62,708 US daily stamps in T7 is New York midnight of a
  NYSE trading day (USEquityCalendar), and none falls on a weekend or
  holiday. So the stamp identifies the session date unambiguously.
* The daily CLOSE is the official regular-session close: on 83 of the
  85 days where the minute tape can discriminate, the daily close lies
  inside the 16:00 ET minute bar (the closing cross), and on 81 it
  differs from the last extended-hours print.
* The daily VOLUME includes extended hours: median daily volume is
  1.037x the sum of all minute volume (04:00-20:00 ET) and 1.216x the
  regular-session sum. A day's full volume is therefore only knowable
  once after-hours trading ends.

So the two fields become knowable at different moments, and this module
says which, per field:

  close_available_at   = scheduled session close (16:00 ET, or 13:00 ET
                         on NYSE early-close days, DST via zoneinfo)
                         + CLOSE_DISSEMINATION_MARGIN
  volume_available_at  = 20:00 ET extended-hours end
                         + CLOSE_DISSEMINATION_MARGIN

The margin is a conservative buffer for publication of the official
close (2 of 85 tested days had a close outside the 16:00 bar). It can
only make a value LATER, never earlier.

Crypto day bars are UTC days. Whether the provider's window ends at the
stamp or 24 h after it, stamp + 24 h is never early, so both fields
become available then. This could not be verified against the minute
tape (no crypto minute bar reaches late in a UTC day) and is reported
as such.

Minute bars close one minute after their stamp.

UNRESOLVED IS NEVER KNOWN
------------------------------
A candle whose availability cannot be established -- a stamp that is not
New York midnight, a date the calendar says was not a session, a BVB or
unknown venue, an unsupported interval -- gets `None` for both times and
a named reason. Callers must treat None as "not known at any cutoff".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Optional

from src.marketdata.calendar import NEW_YORK, USEquityCalendar

AVAILABILITY_RULE_VERSION = "pit-availability-v1"

#: Conservative buffer after a scheduled close before the official close
#: is treated as published.
CLOSE_DISSEMINATION_MARGIN = timedelta(minutes=15)
#: US extended-hours trading ends at 20:00 ET; Polygon's daily volume
#: includes it.
EXTENDED_HOURS_END = time(20, 0)

US_EQUITY = "us_equity"
CRYPTO = "crypto"
UNSUPPORTED = "unsupported"

_CALENDAR = USEquityCalendar()


@dataclass(frozen=True)
class Availability:
    """When a candle's close and volume became knowable, or why that is unknown."""
    close_available_at: Optional[datetime]
    volume_available_at: Optional[datetime]
    rule: str
    session_close: Optional[datetime] = None
    reason: str = ""

    @property
    def resolved(self) -> bool:
        return self.close_available_at is not None


def venue_for(instrument_id: str) -> str:
    """
    Which availability regime governs an instrument.

    `us_and_intl-*` and the SPY benchmark carry Polygon US-equity day
    bars (every stamp matches a NYSE session; see module docstring).
    `crypto-*` carries UTC-day bars. Anything else (BVB, unknown) is
    unsupported: there is no verified close-time rule for it.
    """
    if instrument_id.startswith("us_and_intl-") or instrument_id == "benchmark-spy":
        return US_EQUITY
    if instrument_id.startswith("crypto-"):
        return CRYPTO
    return UNSUPPORTED


def _unresolved(reason: str) -> Availability:
    return Availability(None, None, AVAILABILITY_RULE_VERSION, None, reason)


def availability(instrument_id: str, interval: str, stamp: datetime) -> Availability:
    """The point-in-time availability of one cached candle."""
    if stamp.tzinfo is None:
        return _unresolved("naive timestamp: zone unknown")
    stamp = stamp.astimezone(timezone.utc)

    if interval == "1m":
        moment = stamp + timedelta(minutes=1)
        return Availability(moment, moment, AVAILABILITY_RULE_VERSION, None, "")

    if interval != "1d":
        return _unresolved(f"unsupported interval {interval!r}")

    venue = venue_for(instrument_id)
    if venue == CRYPTO:
        if stamp.time() != time(0) :
            return _unresolved("crypto day bar not stamped at 00:00 UTC")
        moment = stamp + timedelta(hours=24)
        return Availability(moment, moment, AVAILABILITY_RULE_VERSION, moment, "")

    if venue == US_EQUITY:
        local = stamp.astimezone(NEW_YORK)
        if local.time() != time(0):
            return _unresolved("US day bar not stamped at New York midnight")
        window = _CALENDAR.session(local.date())
        if not window.is_trading_day:
            return _unresolved(f"US day bar on a non-session date ({window.reason})")
        volume_end = datetime.combine(local.date(), EXTENDED_HOURS_END, NEW_YORK).astimezone(timezone.utc)
        return Availability(window.closes_at + CLOSE_DISSEMINATION_MARGIN,
                            volume_end + CLOSE_DISSEMINATION_MARGIN,
                            AVAILABILITY_RULE_VERSION, window.closes_at, "")

    return _unresolved(f"no verified close-time rule for venue of {instrument_id!r}")


def close_known(av: Availability, cutoff: datetime) -> bool:
    """Strict: a value published exactly AT the cutoff is known; unresolved never is."""
    return av.close_available_at is not None and av.close_available_at <= cutoff


def volume_known(av: Availability, cutoff: datetime) -> bool:
    return av.volume_available_at is not None and av.volume_available_at <= cutoff
