"""
src/research_store/universe_v2.py
---------------------------------
M10A A4: `universe-v2`. Membership on session T uses only data knowable at the close of
the previous session T-1 (+ the documented bar lag): `universe.membership_cutoff`.

A security is a MEMBER on T when, as of that cutoff:
1. a `security-master-v2` segment covers T-1 on an allowed exchange (NYSE, NASDAQ, AMEX);
2. it is common stock (`security-type-rules-v1`; `uncertain` is flagged and EXCLUDED — the
   M09 "confirmed by a filing" exception is not carried over);
3. a ticker link covering T-1 has an allowed confidence (default `sec-tagged`, `vendor-asof`;
   `name-match` and `unresolved` are excluded with their own reasons);
4. liquidity from v2 bars ONLY (`bars-v2-asof`, never the M09 unscoped bars): the T-1 bar
   exists with a raw close >= $5, at least 50 bars in the 60 sessions ending T-1, and the
   median dollar volume (close x volume) of those bars >= $5,000,000.
Every row (member or not) carries the mode (`strict` / `static-reference`) and the inputs;
per-reason counts are stored per date. Bars are read through the sealed reader: a holdout
date needs the unseal (E9).
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import median
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.security_master import DEFAULT_ALLOWED_CONFIDENCE, MODES
from src.research_store.timeutil import ResearchCalendar
from src.research_store.universe import (ALLOWED_EXCHANGES, LOOKBACK_SESSIONS, MIN_MEDIAN_DOLLAR_VOLUME,
                                         MIN_PRIOR_CLOSE, membership_cutoff)

RULE_VERSION = "universe-v2"
MIN_BARS_IN_LOOKBACK = 50
LOOKBACK_CALENDAR_DAYS = 100  # enough calendar days to hold 60 sessions


def _pit(rows: List[dict], cutoff: str, key) -> List[dict]:
    """The latest version (knowable_at, id) per key among rows knowable by `cutoff`."""
    best: Dict[tuple, dict] = {}
    for row in rows:
        if row["knowable_at"] > cutoff:
            continue
        k = key(row)
        cur = best.get(k)
        if cur is None or (row["knowable_at"], row["id"]) > (cur["knowable_at"], cur["id"]):
            best[k] = row
    return list(best.values())


def _covers(row: dict, day: str, start: str = "listed_from", end: str = "listed_to") -> bool:
    return (row[start] is None or row[start] <= day) and (row[end] is None or day < row[end])


def evaluate(security_id: str, segments: List[dict], links: List[dict], bars: List[dict], *, previous: str,
             window: List[str], allowed_confidence: Iterable[str]) -> Tuple[bool, str, dict]:
    """(member, reason, inputs) for one security, given the rows knowable at the cutoff."""
    inputs: dict = {}
    covering = [s for s in segments if _covers(s, previous)]
    if not covering:
        return False, "not-listed", inputs
    seg = covering[-1]
    inputs.update(exchange=seg["exchange"], exchange_basis=seg["exchange_basis"], security_type=seg["security_type"],
                  type_basis=seg["type_basis"], start_basis=seg["start_basis"])
    if seg["exchange"] not in ALLOWED_EXCHANGES:
        return False, "exchange-not-allowed" if seg["exchange"] else "exchange-unknown", inputs
    if seg["security_type"] == "uncertain":
        return False, "type-uncertain", inputs
    if seg["security_type"] != "common_stock":
        return False, f"not-common-stock:{seg['security_type']}", inputs
    live = [l for l in links if l["symbol"] and _covers(l, previous, "valid_from", "valid_to")]
    allowed = [l for l in live if l["confidence"] in allowed_confidence]
    if not allowed:
        weakest = sorted({l["confidence"] for l in live} | {l["confidence"] for l in links if not l["symbol"]})
        return False, f"link-{weakest[0]}" if weakest else "no-link-on-date", inputs
    link = sorted(allowed, key=lambda l: (l["confidence"] != "sec-tagged", l["valid_from"] or ""))[0]
    inputs.update(symbol=link["symbol"], confidence=link["confidence"])
    by_session = {b["session_date"]: b for b in bars}
    prior = by_session.get(previous)
    if prior is None:
        return False, "no-prior-bar", inputs
    inputs["prior_close"] = prior["close"]
    if prior["close"] < MIN_PRIOR_CLOSE:
        return False, "prior-close-below-5", inputs
    held = [by_session[s] for s in window if s in by_session]
    inputs["bars_in_lookback"] = len(held)
    if len(held) < MIN_BARS_IN_LOOKBACK:
        return False, "insufficient-bar-history", inputs
    dollar = median(b["close"] * b["volume"] for b in held)
    inputs["median_dollar_volume"] = round(dollar, 2)
    if dollar < MIN_MEDIAN_DOLLAR_VOLUME:
        return False, "median-dollar-volume-below-5m", inputs
    return True, "member", inputs


class UniverseBuilder:
    """Membership over a date range from one master build (rows loaded once, selected per cutoff)."""

    def __init__(self, reader, *, build_id: str, mode: str, unseal=None,
                 allowed_confidence: Iterable[str] = DEFAULT_ALLOWED_CONFIDENCE,
                 calendar: Optional[ResearchCalendar] = None):
        if mode not in MODES:
            raise ValueError("mode is strict or static-reference")
        self.reader, self.build_id, self.mode = reader, build_id, mode
        self.unseal = unseal
        self.allowed = tuple(allowed_confidence)
        self.calendar = calendar or ResearchCalendar()
        if mode == "static-reference":
            self.master = reader.static_security_master(build_id)
            self.links = reader.static_ticker_intervals(build_id)
        else:
            self.master = _all_rows(reader, "rs_security_master_v2", build_id)
            self.links = _all_rows(reader, "rs_ticker_intervals_v2", build_id)
        self._bars: Dict[str, List[dict]] = {}

    def _segments_at(self, cutoff: str) -> Dict[str, List[dict]]:
        rows = self.master if self.mode == "static-reference" else _pit(
            self.master, cutoff, lambda r: (r["security_id"], r["evidence"].get("segment")))
        out: Dict[str, List[dict]] = {}
        for row in rows:
            out.setdefault(row["security_id"], []).append(row)
        return out

    def _links_at(self, cutoff: str) -> Dict[str, List[dict]]:
        rows = self.links if self.mode == "static-reference" else _pit(
            self.links, cutoff, lambda r: (r["security_id"], r["symbol"], r["valid_from"]))
        out: Dict[str, List[dict]] = {}
        for row in rows:
            out.setdefault(row["security_id"], []).append(row)
        return out

    def _bars_for(self, security_id: str, start: str, end: str, cutoff: str) -> List[dict]:
        view = self.reader.as_of_v2(cutoff, unseal=self.unseal)
        return view.daily_bars_v2(security_id, start, end)

    def build_day(self, as_of_date: str) -> Tuple[List[dict], Dict[str, int], str]:
        day = date.fromisoformat(as_of_date)
        if not self.calendar.is_session(day):
            raise ValueError("universe membership is defined for trading sessions only")
        previous, cutoff = membership_cutoff(day, self.calendar)
        window, cursor = [], previous
        while len(window) < LOOKBACK_SESSIONS:
            window.append(cursor.isoformat())
            cursor = self.calendar.previous_session(cursor)
        segments, links = self._segments_at(cutoff), self._links_at(cutoff)
        rows, counts = [], {}
        for security_id in sorted(segments):
            segs = segments[security_id]
            needs_bars = any(_covers(s, previous.isoformat()) for s in segs)
            bars = self._bars_for(security_id, window[-1], previous.isoformat(), cutoff) if needs_bars else []
            member, reason, inputs = evaluate(security_id, segs, links.get(security_id, []), bars,
                                              previous=previous.isoformat(), window=window,
                                              allowed_confidence=self.allowed)
            counts[reason] = counts.get(reason, 0) + 1
            if member:
                rows.append({"as_of_date": as_of_date, "security_id": security_id, "cik": segs[0]["cik"],
                             "symbol": inputs.get("symbol"), "mode": self.mode,
                             "inputs": {**inputs, "previous_session": previous.isoformat(), "cutoff": cutoff},
                             "knowable_at": cutoff})
        return rows, counts, cutoff


def _all_rows(reader, table: str, build_id: str) -> List[dict]:
    import json
    rows = [dict(r) for r in reader.conn.execute(f"SELECT * FROM {table} WHERE build_id = ? ORDER BY id", (build_id,))]
    for row in rows:
        row["evidence"] = json.loads(row.get("evidence") or "{}")
    if table == "rs_security_master_v2":
        rows = [r for r in rows if r["build_mode"] == "strict"]
    return rows


def write_day(writer, rows: List[dict], counts: Dict[str, int], *, as_of_date: str, mode: str, build_id: str,
              cutoff: str, fetched_at: str, run_id=None) -> dict:
    written = {"members": 0, "count_rows": 0}
    for row in rows:
        written["members"] += writer.add_universe_v2_member(
            as_of_date=as_of_date, security_id=row["security_id"], rule_version=RULE_VERSION, mode=mode,
            build_id=build_id, inputs=row["inputs"], knowable_at=row["knowable_at"], fetched_at=fetched_at,
            cik=row["cik"], symbol=row["symbol"], run_id=run_id)
    for reason, count in sorted(counts.items()):
        written["count_rows"] += writer.add_universe_v2_count(
            as_of_date=as_of_date, rule_version=RULE_VERSION, mode=mode, build_id=build_id, reason=reason,
            count=count, knowable_at=cutoff, fetched_at=fetched_at, run_id=run_id)
    return written


__all__ = ["UniverseBuilder", "evaluate", "write_day", "RULE_VERSION", "MIN_BARS_IN_LOOKBACK"]
_ = timedelta
