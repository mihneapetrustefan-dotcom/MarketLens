"""
src/marketdata/price_basis.py
-------------------------------------
Which ADJUSTMENT BASIS a cached price belongs to, and whether two prices
may be combined into one return (`price-basis-v1`).

THE DEFECT THIS GUARDS AGAINST
----------------------------------
`price_candle_cache` stores Polygon daily bars requested with
`adjusted=true`. Both `close` and `adjusted_close` therefore hold the
close adjusted for every split known ON THE DAY OF THE FETCH
(`fetched_at`). There is no unadjusted series in the cache, and the two
columns are the same number.

Rows are written with INSERT OR IGNORE and never overwritten. After a
2-for-1 split, an incremental fetch returns the new sessions on the NEW
basis (prices halved all the way back), while the stored sessions keep
the OLD basis. A return taken across the two is a fabricated -50%.

`scripts/cache_price_candles.py` has detected this since Phase 25.9C: an
incremental fetch re-reads a few stored sessions and records the verdict
in `price_cache_vintage_checks`. Until 2026-11-13 the verdict was
recorded and then ignored -- the new-basis rows were still inserted next
to the old ones, and no stage that computes a return read the table.

WHAT THIS MODULE ESTABLISHES, AND FROM WHAT
-----------------------------------------------
* A recorded check with `consistent = 0` at time T is a BASIS BREAK:
  every row fetched before T is on one basis, every row fetched at or
  after T on another. That follows from how the check is made, not from
  a guess about prices.
* Two prices may be combined only if no break time lies between their
  `fetched_at` values. A leg whose `fetched_at` is unknown cannot be
  shown to be on either side, so with a break present it is treated as
  crossing (fail closed).
* Rows from different `source` values for one instrument and interval
  are a mixed-source series and are reported; this module does not
  decide they are incompatible, it makes them visible.
* A SUSPECTED break -- a split-sized move between two consecutive daily
  closes that were fetched in different batches, with no recorded check
  -- is reported as suspected, never as fact. No adjustment factor is
  inferred from it and no price is changed.

Nothing here writes to `price_candle_cache`, and nothing here adjusts a
price. Resolving a break (re-basing an instrument's stored history) is a
rewrite of price history and is an owner decision.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Union

BASIS_RULE_VERSION = "price-basis-v1"

#: A one-session move at least this large, between two closes fetched in
#: different batches, has the size of a split (2:1 is -50%, a 1:2 reverse
#: split is +100%). Used only to REPORT a suspicion.
SPLIT_LIKE_DROP = -0.45
SPLIT_LIKE_JUMP = 0.90

EXCLUDE_BASIS_BREAK = ("price basis break: the two prices were fetched on different "
                       "adjustment vintages and cannot be combined")

Moment = Union[str, datetime, None]


def _parse(value: Moment) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        moment = value
    else:
        try:
            moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (name,)).fetchone() is not None


@dataclass(frozen=True)
class BasisBreak:
    """One recorded adjustment-vintage break for an instrument."""
    instrument_id: str
    interval: str
    checked_at: datetime
    overlap_start: Optional[datetime]
    overlap_end: Optional[datetime]
    compared_sessions: int
    max_relative_change: Optional[float]


class PriceBasisGuard:
    """Read-only. Answers whether two cached prices share an adjustment basis."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._has_checks = _table_exists(conn, "price_cache_vintage_checks")
        self._breaks: Dict[tuple, List[BasisBreak]] = {}

    def breaks(self, instrument_id: str, interval: str = "1d") -> List[BasisBreak]:
        """Every recorded inconsistent vintage check, oldest first."""
        key = (instrument_id, interval)
        if key not in self._breaks:
            found: List[BasisBreak] = []
            if self._has_checks:
                for row in self.conn.execute(
                        "SELECT checked_at, overlap_start, overlap_end, compared_sessions, "
                        "max_relative_change FROM price_cache_vintage_checks "
                        "WHERE instrument_id = ? AND interval = ? AND consistent = 0 "
                        "ORDER BY checked_at", key):
                    checked = _parse(row[0])
                    if checked is None:
                        continue
                    found.append(BasisBreak(instrument_id, interval, checked, _parse(row[1]),
                                            _parse(row[2]), int(row[3] or 0), row[4]))
            self._breaks[key] = found
        return self._breaks[key]

    def crossing(self, instrument_id: str, fetched_a: Moment, fetched_b: Moment,
                 interval: str = "1d") -> Optional[BasisBreak]:
        """
        The break that separates two prices, or None if they share a basis.

        With no recorded break the answer is None whatever the fetch times
        are. With a break present, an unknown fetch time is treated as
        crossing: the price cannot be placed on either side of it.
        """
        found = self.breaks(instrument_id, interval)
        if not found:
            return None
        first, second = _parse(fetched_a), _parse(fetched_b)
        if first is None or second is None:
            return found[0]
        low, high = min(first, second), max(first, second)
        for item in found:
            if low < item.checked_at <= high:
                return item
        return None

    def crossing_any(self, instrument_id: str, fetched: Sequence[Moment],
                     interval: str = "1d") -> Optional[BasisBreak]:
        """The first break separating ANY two of several prices (a whole window)."""
        found = self.breaks(instrument_id, interval)
        if not found:
            return None
        moments = [_parse(value) for value in fetched]
        if any(moment is None for moment in moments):
            return found[0]
        if not moments:
            return None
        return self.crossing(instrument_id, min(moments), max(moments), interval)

    def sources(self, instrument_id: str, interval: str = "1d") -> List[str]:
        return [row[0] for row in self.conn.execute(
            "SELECT DISTINCT source FROM price_candle_cache WHERE instrument_id = ? "
            "AND interval = ? ORDER BY source", (instrument_id, interval))]


def suspected_breaks(conn: sqlite3.Connection, instrument_id: str) -> List[Dict[str, Any]]:
    """
    Split-sized one-session moves between closes fetched in different
    batches. A SUSPICION for a human to check, not a finding: a real
    crash or a real doubling looks the same from prices alone.
    """
    rows = conn.execute(
        "SELECT timestamp, close, adjusted_close, fetched_at FROM price_candle_cache "
        "WHERE instrument_id = ? AND interval = '1d' ORDER BY timestamp", (instrument_id,)).fetchall()
    found = []
    previous = None
    for stamp, close, adjusted, fetched in rows:
        price = adjusted if adjusted is not None else close
        if price is None or price <= 0:
            continue
        if previous is not None and previous[2] != fetched:
            move = price / previous[1] - 1.0
            if move <= SPLIT_LIKE_DROP or move >= SPLIT_LIKE_JUMP:
                found.append({"from_session": previous[0], "to_session": stamp,
                              "one_session_return": round(move, 6),
                              "from_fetched_at": previous[2], "to_fetched_at": fetched})
        previous = (stamp, price, fetched)
    return found


def audit(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    Every instrument whose daily series cannot be assumed to be on one
    basis: recorded breaks, mixed sources, and suspected breaks. Read-only.
    """
    guard = PriceBasisGuard(conn)
    instruments = [row[0] for row in conn.execute(
        "SELECT DISTINCT instrument_id FROM price_candle_cache WHERE interval = '1d' "
        "ORDER BY instrument_id")]
    recorded, mixed, suspected = {}, {}, {}
    for instrument_id in instruments:
        found = guard.breaks(instrument_id)
        if found:
            recorded[instrument_id] = [
                {"checked_at": item.checked_at.isoformat(),
                 "max_relative_change": item.max_relative_change,
                 "compared_sessions": item.compared_sessions} for item in found]
        sources = guard.sources(instrument_id)
        if len(sources) > 1:
            mixed[instrument_id] = sources
        suspicion = suspected_breaks(conn, instrument_id)
        if suspicion:
            suspected[instrument_id] = suspicion
    return {"rule": BASIS_RULE_VERSION, "instruments": len(instruments),
            "recorded_breaks": recorded, "mixed_sources": mixed, "suspected_breaks": suspected,
            "note": ("close and adjusted_close are the same split-adjusted figure as of fetched_at; "
                     "no unadjusted series is stored")}
