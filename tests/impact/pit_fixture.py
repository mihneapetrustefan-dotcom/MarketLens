"""
tests/impact/pit_fixture.py
---------------------------------
Disposable price-cache fixtures for the point-in-time tests.

Bars are stamped the way the production cache stamps them: New York
midnight of an NYSE session, for an instrument id that carries a venue.
Everything is synthetic; no production or research database is involved.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from typing import Callable, Dict, List, Optional, Sequence, Union

from src.data_access.price_cache_schema import initialize_price_cache_schema
from src.data_access.research_schema import initialize_research_schema
from src.marketdata.calendar import NEW_YORK, USEquityCalendar

CALENDAR = USEquityCalendar()
INSTRUMENT = "us_and_intl-test"
BENCHMARK = "benchmark-spy"

Number = Union[float, int]


def sessions(start: date, count: int) -> List[date]:
    """The next `count` NYSE sessions on or after `start`."""
    found, cursor = [], start
    while len(found) < count:
        if CALENDAR.session(cursor).is_trading_day:
            found.append(cursor)
        cursor += timedelta(days=1)
    return found


def stamp(day: date) -> datetime:
    """How the cache stamps a US day bar: New York midnight, in UTC."""
    return datetime.combine(day, time(0), NEW_YORK).astimezone(timezone.utc)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    """A New York wall-clock moment, in UTC."""
    return datetime.combine(day, time(hour, minute), NEW_YORK).astimezone(timezone.utc)


def after_close_fetch(day: date) -> datetime:
    """A fetch time safely after the session's close AND its extended hours."""
    return at(day, 23, 0)


def new_db(path: str = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    initialize_price_cache_schema(conn)
    initialize_research_schema(conn)
    return conn


def add_bars(conn: sqlite3.Connection, instrument_id: str, days: Sequence[date],
             close: Union[Number, Callable[[int, date], Number], Sequence[Number]] = 100.0,
             volume: Union[Number, Callable[[int, date], Number]] = 1_000_000,
             open_: Optional[Union[Number, Callable[[int, date], Number]]] = None,
             fetched_at: Optional[Union[datetime, Callable[[int, date], datetime]]] = None,
             source: str = "polygon") -> None:
    """Insert daily bars. `close`/`volume`/`open_` may be a constant, a list or f(index, day)."""
    def pick(value, index, day, default=None):
        if value is None:
            return default
        if callable(value):
            return value(index, day)
        if isinstance(value, (list, tuple)):
            return value[index]
        return value

    for index, day in enumerate(days):
        price = float(pick(close, index, day))
        opened = pick(open_, index, day, price)
        fetched = pick(fetched_at, index, day, after_close_fetch(day))
        conn.execute(
            "INSERT OR REPLACE INTO price_candle_cache (instrument_id, interval, timestamp, open, high, "
            "low, close, adjusted_close, volume, source, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (instrument_id, "1d", stamp(day).isoformat(), float(opened), max(price, float(opened)),
             min(price, float(opened)), price, price, float(pick(volume, index, day)), source,
             fetched.isoformat()))
    conn.commit()


def add_observation(conn: sqlite3.Connection, observation_id: str, cutoff: datetime,
                    instrument_id: str = INSTRUMENT, event_id: Optional[str] = None,
                    quality: str = "high") -> None:
    conn.execute(
        "INSERT OR REPLACE INTO research_observations (observation_id, event_id, instrument_id, "
        "benchmark_id, event_type, observation_created_at, information_cutoff, event_cluster_id, "
        "quality_level, dataset_version) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (observation_id, event_id or f"ev-{observation_id}", instrument_id, BENCHMARK, "earnings",
         cutoff.isoformat(), cutoff.isoformat(), instrument_id, quality, "v1"))
    conn.commit()


def record_break(conn: sqlite3.Connection, instrument_id: str, checked_at: datetime,
                 change: float = 0.5) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO price_cache_vintage_checks (instrument_id, interval, checked_at, "
        "overlap_start, overlap_end, compared_sessions, max_relative_change, consistent) "
        "VALUES (?,?,?,?,?,?,?,0)",
        (instrument_id, "1d", checked_at.isoformat(), checked_at.isoformat(), checked_at.isoformat(),
         5, change))
    conn.commit()


def build_synthetic_market(path: str, instruments: int = 36, events_per_instrument: int = 8,
                           beta: float = 0.0, seed: int = 1, start: date = date(2025, 6, 2),
                           daily_sigma: float = 0.01) -> dict:
    """
    A source database with a KNOWN answer, for end-to-end validation.

    Every instrument follows a random walk. Each has events before the open
    (08:00 New York) at regular intervals. With `beta = 0` nothing about an
    event relates to what follows. With `beta > 0` the reaction session and
    the next one each drift by `beta * 1% * sign(prior five-session return)`:
    a real, exploitable relationship between a feature known at the cutoff
    and the point-in-time d1 label.

    Returns {"observations", "instruments", "sessions"}.
    """
    import math
    import random

    generator = random.Random(seed)
    gap = 9
    total = 30 + gap * events_per_instrument + 15
    days = sessions(start, total)
    conn = new_db(path)

    level, closes = 400.0, []
    for _ in days:
        level *= math.exp(generator.gauss(0, 0.005))
        closes.append(level)
    add_bars(conn, BENCHMARK, days, close=closes)

    number = 0
    for k in range(instruments):
        instrument = f"us_and_intl-s{k:03d}"
        event_days = {30 + (k % gap) + gap * e for e in range(events_per_instrument)}
        level, closes, drift_for = 100.0, [], {}
        for index in range(total):
            drift = 0.0
            if index in event_days and index >= 6:
                prior = closes[index - 1] / closes[index - 6] - 1.0
                direction = 1.0 if prior > 0 else -1.0
                drift_for[index] = drift_for[index + 1] = beta * 0.01 * direction
            drift = drift_for.get(index, 0.0)
            level *= math.exp(generator.gauss(0, daily_sigma) + drift)
            closes.append(level)
        add_bars(conn, instrument, days, close=closes,
                 volume=lambda i, d: 1_000_000 * (1 + 0.1 * ((i * 7 + k) % 5)))
        for index in sorted(event_days):
            number += 1
            add_observation(conn, f"obs-{number:05d}", at(days[index], 8, 0) + timedelta(minutes=k % 30),
                            instrument_id=instrument, event_id=f"ce-{number:05d}")
    conn.commit()
    conn.close()
    return {"observations": number, "instruments": instruments, "sessions": total}
