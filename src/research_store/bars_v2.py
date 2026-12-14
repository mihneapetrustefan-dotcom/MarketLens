"""
src/research_store/bars_v2.py
-----------------------------
M10A A3: daily bars per SECURITY, scoped by the vendor `asof` date (`bars-v2-asof`).

    GET https://data.alpaca.markets/v2/stocks/bars?symbols=<one>&timeframe=1Day&adjustment=raw
        &feed=sip&asof=<a day inside the security's listing segment>&start&end&limit=10000&sort=asc

`asof` names WHICH company a symbol meant on that day (renames are followed, a reused ticker is
not confused with its later owner). One request series per (security, candidate symbol); the
response is validated against the SEC listing segments (`bar-validation-v1`) and every failed
check is stored as a finding in `rs_bar_validation` (counts in the quality report). The bars
are stored even when a check fails (raw facts). The validation selects `vendor-asof` link
candidates (static-reference mode); for `sec-tagged` links it is a finding only: universe-v2 and
the engines do NOT read it (Part B finding F-B3, owner question Q-M10A-15: `covers-asof` fails for
most acquired companies, whose `asof` falls between the last trade and the Form 25 effective date,
so enforcing it as it stands would drop them).

Minute bars (`1Min`, raw, sip) are fetched ON DEMAND for (security, session) pairs: one
request per session and batch of up to 25 symbols, `asof` = that session (every symbol is
read as of the day it traded under it).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.alpaca import BARS_PATH, AlpacaFormatError, parse_bars_page
from src.research_store.timeutil import NEW_YORK, ResearchCalendar, now_utc, parse_vendor_time, utc_iso

VALIDATION_RULE = "bar-validation-v1"
EDGE_SESSIONS = 5
MINUTE_BATCH = 25
FEED = "sip"


def _shift_sessions(day: str, n: int, calendar: ResearchCalendar) -> str:
    cursor = date.fromisoformat(day)
    step = calendar.next_session if n > 0 else calendar.previous_session
    for _ in range(abs(n)):
        cursor = step(cursor)
    return cursor.isoformat()


#: Checks recorded as data findings that never fail a link.
NON_FAILING_CHECKS = ("ohlc-sane",)


def validate_bars(bars: List[dict], *, symbol: str, asof: str, segments: List[dict],
                  calendar: Optional[ResearchCalendar] = None) -> dict:
    """
    `bar-validation-v1` checks of one asof response against the security's segments:
    non-empty; the response holds only the requested symbol; no bar more than 5 sessions before
    the first known listing start or on/after 5 sessions past the last known listing end; a bar
    within the 5 sessions up to `asof`; OHLC sane. -> {ok, checks:[{check, outcome}], first, last_exclusive}.
    """
    calendar = calendar or ResearchCalendar()
    checks = []

    def check(name, passed, detail=None):
        checks.append({"check": name, "outcome": "ok" if passed else "mismatch", "detail": detail})
        return passed

    sessions = sorted({b["session_date"] for b in bars})
    ok = check("non-empty", bool(sessions))
    ok &= check("symbol-echo", all(b["symbol"] == symbol for b in bars),
                {"symbols": sorted({b["symbol"] for b in bars})[:3]})
    starts = [s["listed_from"] for s in segments if s.get("listed_from")]
    ends = [s["listed_to"] for s in segments if s.get("listed_to")]
    open_now = any(s.get("listed_to") is None for s in segments)
    if sessions and starts and not any(s.get("listed_from") is None for s in segments):
        earliest = _shift_sessions(min(starts), -EDGE_SESSIONS, calendar)
        ok &= check("within-listing-start", sessions[0] >= earliest, {"first_bar": sessions[0]})
    if sessions and ends and not open_now:
        latest = _shift_sessions(max(ends), EDGE_SESSIONS, calendar)
        ok &= check("within-listing-end", sessions[-1] < latest, {"last_bar": sessions[-1]})
    if sessions:
        floor = _shift_sessions(asof, -EDGE_SESSIONS, calendar) if calendar.is_session(date.fromisoformat(asof)) \
            else _shift_sessions(asof, -EDGE_SESSIONS + 1, calendar)
        ok &= check("covers-asof", any(floor <= s <= asof for s in sessions), {"asof": asof})
    sane = all(b["low"] <= min(b["open"], b["close"]) and max(b["open"], b["close"]) <= b["high"]
               and b["low"] > 0 and b["volume"] >= 0 for b in bars)
    check("ohlc-sane", sane)  # a data finding; does not fail the link
    last_exclusive = None
    if sessions:
        last_exclusive = calendar.next_session(date.fromisoformat(sessions[-1])).isoformat()
    return {"ok": bool(ok), "checks": checks, "first": sessions[0] if sessions else None,
            "last_exclusive": last_exclusive, "asof": asof, "bars": len(bars)}


def fetch_security_bars(client, writer, *, security_id: str, symbol: str, asof: str, start: str, end: str,
                        segments: List[dict], run_id: str, fetched_at: Optional[str] = None,
                        candidate_source: str = "vendor-asof", calendar: Optional[ResearchCalendar] = None) -> dict:
    """One request series; stores the bars (scope bars-v2-asof) and every validation outcome."""
    bars: List[dict] = []
    requests = 0
    for page, _token in client.bars_pages(symbols=[symbol], start=start, end=end, feed=FEED, asof=asof):
        requests += 1
        bars.extend(b.as_row() if hasattr(b, "as_row") else dict(b.__dict__) for b in page)
    stamp = fetched_at or now_utc()
    result = validate_bars(bars, symbol=symbol, asof=asof, segments=segments, calendar=calendar)
    stored = writer.add_bars_v2(security_id=security_id, symbol=symbol, asof_date=asof, feed=FEED,
                                bars=[b for b in bars if b["symbol"] == symbol], fetched_at=stamp,
                                vintage=stamp[:10], run_id=run_id)
    for item in result["checks"]:
        writer.add_bar_validation(security_id=security_id, symbol=symbol, asof_date=asof, check_name=item["check"],
                                  outcome=item["outcome"], rule_version=VALIDATION_RULE,
                                  detail={"candidate_source": candidate_source, **(item["detail"] or {})},
                                  run_id=run_id)
    result.update({"requests": requests, "stored": stored, "candidate_source": candidate_source})
    return result


# ---------------------------------------------------------------------------- minute bars
def parse_minute_page(payload: dict) -> List[dict]:
    rows = []
    bars = payload.get("bars")
    if bars is None:
        return rows
    if not isinstance(bars, dict):
        raise AlpacaFormatError("bars is not keyed by symbol")
    for symbol, items in bars.items():
        for item in items or []:
            try:
                moment = parse_vendor_time(item["t"])
                rows.append({"symbol": symbol, "minute_utc": utc_iso(moment),
                             "session_date": moment.astimezone(NEW_YORK).date().isoformat(),
                             "open": float(item["o"]), "high": float(item["h"]), "low": float(item["l"]),
                             "close": float(item["c"]), "volume": float(item["v"]), "trade_count": item.get("n"),
                             "vwap": float(item["vw"]) if item.get("vw") is not None else None})
            except (KeyError, TypeError, ValueError):
                raise AlpacaFormatError("minute bar without t/o/h/l/c/v") from None
    return rows


def fetch_minute_bars(client, writer, *, pairs: Iterable[Tuple[str, str, str]], run_id: str,
                      fetched_at: Optional[str] = None, calendar: Optional[ResearchCalendar] = None) -> dict:
    """`pairs`: (security_id, symbol, session_date). Skips pairs already stored."""
    calendar = calendar or ResearchCalendar()
    counts = {"pairs": 0, "already_stored": 0, "requests": 0, "inserted": 0}
    by_session: Dict[str, Dict[str, str]] = {}
    for security_id, symbol, session in pairs:
        counts["pairs"] += 1
        if writer.conn.execute("SELECT 1 FROM rs_bars_minute WHERE security_id = ? AND session_date = ? LIMIT 1",
                               (security_id, session)).fetchone():
            counts["already_stored"] += 1
            continue
        by_session.setdefault(session, {})[symbol] = security_id
    for session in sorted(by_session):
        opens, closes = calendar.session_window(date.fromisoformat(session))
        if opens is None:
            continue
        symbols = sorted(by_session[session])
        for i in range(0, len(symbols), MINUTE_BATCH):
            batch = symbols[i:i + MINUTE_BATCH]
            token = None
            rows: List[dict] = []
            while True:
                params = {"symbols": ",".join(batch), "timeframe": "1Min", "start": utc_iso(opens),
                          "end": utc_iso(closes - timedelta(seconds=1)), "limit": "10000", "adjustment": "raw",
                          "feed": FEED, "sort": "asc", "asof": session}
                if token:
                    params["page_token"] = token
                payload = client._json(client.data_base + BARS_PATH, params) or {}
                counts["requests"] += 1
                rows.extend(parse_minute_page(payload))
                token = payload.get("next_page_token")
                if not token:
                    break
            stamp = fetched_at or now_utc()
            for symbol in batch:
                mine = [r for r in rows if r["symbol"] == symbol and r["session_date"] == session]
                result = writer.add_minute_bars(security_id=by_session[session][symbol], symbol=symbol,
                                                asof_date=session, feed=FEED, bars=mine, fetched_at=stamp,
                                                run_id=run_id)
                counts["inserted"] += result["inserted"]
    return counts


__all__ = ["validate_bars", "fetch_security_bars", "fetch_minute_bars", "parse_minute_page", "VALIDATION_RULE",
           "NON_FAILING_CHECKS"]
_ = parse_bars_page
