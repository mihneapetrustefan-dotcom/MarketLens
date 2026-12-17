"""
src/research_store/bars_v3.py
-----------------------------
M10A2 WP6 and WP7: daily bars per SEGMENT (`bars-window-v2`) and their point-in-time validation
(`bar-validation-v2`). Design: SECURITY_MASTER_V3_DESIGN.md §7-§8.

`bars-window-v2`. One request series per (segment, symbol run) of a `security-master-v3` build:
  * the first run of a segment starts 90 calendar days before its first link (`LINK_LEAD_DAYS`): the run's
    `valid_from` when known; otherwise, in the strict family, the filing date of the cover that first showed
    the link, and in the static-reference family (the named relaxation) the study start 2016-01-01;
  * a later run (a rename) starts the day after the last cover that still showed the previous symbol, so the
    uncertain rename date is covered by both series (the overlap is checked, `cross-series-mismatch`);
  * a run ends the day before its `valid_to`; the last run ends the day before the segment's `listed_to`, or
    at the build's evidence date for an open segment; never after 2025-11-30 in development (the seal);
  * `asof` = the filing date of a cover that showed the run's symbol for this segment (`last_seen` of the build's
    row: the last such cover in the final rows, the first in a strict version knowable before the next): the
    vendor's symbol map identified the segment's entity on that day. A later day could map nothing (a rename, a
    delisting the evidence has not closed yet, an acquisition behind the seal) or another issuer (symbol reuse);
    the run's last day only when `last_seen` is unknown. `asof` never moves the window.
Bars outside the window are not stored (the writer counts them); they are never attached to another segment.

`bar-validation-v2` (enforced by `universe-v3`). Checks walk the series session by session and record the
FIRST failing session; a security fails from that session on (sticky), so a check at session s uses only
bars up to s and corporate actions effective on or before s: membership on T reads only failures at or
before T-1, which makes the outcome point-in-time. Failing checks:
  `non-positive-price`, `zero-volume-run` (5 sessions in a row), `low-session-coverage` (fewer than 30 bars
  in the 60 sessions ending s, once 60 sessions have passed since the first bar; walked to the end of the
  requested windows, so bars that stop early fail), `unexplained-discontinuity`
  (a split-like close ratio with no split or reverse split effective in the 3 sessions up to s),
  `boundary-discontinuity` (the same at a symbol-run boundary), `cross-series-mismatch` (two runs disagree
  on a close by more than 1% on one session), and the series-level `symbol-echo` and `outside-window`
  (a vendor response outside its request: the series fails from its first bar).
Large moves that are NOT split-like are recorded as the non-failing finding `large-move` (a crash is kept); an
explained split is the finding `explained-split`. Known limit (fail closed, counted in the quality report): a
genuine move whose ratio happens to be split-like with no split action (for example a crash of -50% +/- 3%) fails
`unexplained-discontinuity`.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.holdout import DEV_START
from src.research_store.timeutil import ResearchCalendar, now_utc

WINDOW_RULE = "bars-window-v2"
VALIDATION_RULE = "bar-validation-v2"
FEED = "sip"
LINK_LEAD_DAYS = 90
ZERO_VOLUME_RUN = 5
COVERAGE_SESSIONS = 60
COVERAGE_MIN_BARS = 30
#: price-ratio sizes of splits: a DROP of 1.5x (3-for-2) and more is split-like; a RISE is split-like (a reverse
#: split) from 2x only, so a +50% takeover premium is not mistaken for a 2-for-3 reverse split (none seen in practice).
SPLIT_RATIOS = (1.5, 2.0, 3.0, 4.0, 5.0, 8.0, 10.0, 15.0, 20.0, 25.0, 30.0, 40.0, 50.0, 100.0)
REVERSE_SPLIT_RATIOS = tuple(k for k in SPLIT_RATIOS if k >= 2.0)
SPLIT_TOLERANCE = 0.03
LARGE_MOVE = math.log(1.8)
MISMATCH_TOLERANCE = 0.01
ACTION_SESSIONS = 3
SPLIT_ACTIONS = ("forward_split", "reverse_split", "unit_split", "stock_dividend")
FAILING = ("non-positive-price", "zero-volume-run", "low-session-coverage", "unexplained-discontinuity",
           "boundary-discontinuity", "cross-series-mismatch", "symbol-echo", "outside-window")
NON_FAILING = ("large-move", "explained-split")


def _day(text: str) -> date:
    return date.fromisoformat(text[:10])


def _minus(text: str, days: int) -> str:
    return (_day(text) - timedelta(days=days)).isoformat()


def _plus(text: str, days: int) -> str:
    return (_day(text) + timedelta(days=days)).isoformat()


# ---------------------------------------------------------------------------- WP6 windows
def windows(master_rows: List[dict], attribute_rows: List[dict], *, family: str, end: str) -> List[dict]:
    """
    `bars-window-v2` series of one build's FINAL rows (latest versions): one per (segment, symbol run).
    `end` is the last day bars may be requested (the evidence date; 2025-11-30 for a development build).
    """
    runs_by: Dict[str, List[dict]] = {}
    for row in attribute_rows:
        if row["attribute"] == "symbol":
            runs_by.setdefault(row["security_id"], []).append(row)
    out = []
    for seg in master_rows:
        sid = seg["security_id"]
        runs = sorted(runs_by.get(sid, []), key=lambda r: r["valid_from"] or "")
        seg_end = min(_minus(seg["listed_to"], 1), end) if seg.get("listed_to") else end
        for index, run in enumerate(runs):
            if index == 0:
                if run["valid_from"]:
                    link = run["valid_from"]
                elif family == "static-reference":
                    link = DEV_START.isoformat()
                else:
                    link = (seg.get("evidence") or {}).get("open_filed") or seg["open_known_asof"][:10]
                start = _minus(link, LINK_LEAD_DAYS)
            else:
                previous = runs[index - 1]
                start = _plus(previous["last_seen"], 1) if previous.get("last_seen") else run["valid_from"]
            stop = min(_minus(run["valid_to"], 1), seg_end) if run.get("valid_to") else seg_end
            if start > stop:
                continue
            asof = max(start, min(stop, run["last_seen"])) if run.get("last_seen") else stop
            out.append({"security_id": sid, "symbol": run["value"], "window_from": start, "window_to": stop,
                        "asof": asof, "run_index": index, "family": family, "window_rule": WINDOW_RULE})
    return out


# ---------------------------------------------------------------------------- fetch (Part B; vendor)
def fetch_series(client, writer, *, series: dict, run_id: str, fetched_at: Optional[str] = None) -> dict:
    """One `bars-window-v2` request series: stores the in-window bars of the requested symbol only."""
    bars: List[dict] = []
    requests = 0
    for page, _token in client.bars_pages(symbols=[series["symbol"]], start=series["window_from"],
                                          end=series["window_to"], feed=FEED, asof=series["asof"]):
        requests += 1
        bars.extend(b.as_row() if hasattr(b, "as_row") else dict(b.__dict__) for b in page)
    stamp = fetched_at or now_utc()
    echo = [b for b in bars if b["symbol"] != series["symbol"]]
    stored = writer.add_bars_v3(security_id=series["security_id"], symbol=series["symbol"], asof_date=series["asof"],
                                window_from=series["window_from"], window_to=series["window_to"],
                                window_rule=WINDOW_RULE, feed=FEED,
                                bars=[b for b in bars if b["symbol"] == series["symbol"]], fetched_at=stamp,
                                vintage=stamp[:10], run_id=run_id)
    return {"requests": requests, "bars": len(bars), "other_symbols": len(echo), **stored}


# ---------------------------------------------------------------------------- WP7 validation
def _split_like(ratio: float) -> bool:
    """`ratio` = close / previous close. A drop near 1/k (k in SPLIT_RATIOS) or a rise near k (k in
    REVERSE_SPLIT_RATIOS), within 3%."""
    if ratio <= 0:
        return False
    if ratio >= 1:
        return any(abs(ratio - k) / k <= SPLIT_TOLERANCE for k in REVERSE_SPLIT_RATIOS)
    r = 1.0 / ratio
    return any(abs(r - k) / k <= SPLIT_TOLERANCE for k in SPLIT_RATIOS)


def validate_series(series_bars: Dict[str, List[dict]], *, windows_by_symbol: Dict[str, dict],
                    actions: Iterable[dict] = (), echo_symbols: int = 0, outside_window: int = 0,
                    calendar: Optional[ResearchCalendar] = None) -> dict:
    """
    `bar-validation-v2` of ONE security (all its symbol runs). `series_bars` maps a symbol to its stored bars
    (sorted or not); `windows_by_symbol` gives each run's window and index; `actions` are corporate actions v2
    of the security's symbols (knowable by the build). Returns {outcome, first_fail_session, first_fail_reason,
    reasons, checked_through, findings}.
    """
    calendar = calendar or ResearchCalendar()
    reasons: Dict[str, int] = {}
    findings: Dict[str, int] = {}
    fails: List[Tuple[str, str]] = []

    def fail(session: str, reason: str):
        reasons[reason] = reasons.get(reason, 0) + 1
        fails.append((session, reason))

    all_bars = [b for rows in series_bars.values() for b in rows]
    if not all_bars:
        return {"outcome": "no-bars", "first_fail_session": None, "first_fail_reason": None, "reasons": {},
                "checked_through": None, "findings": {}}
    first_session = min(b["session_date"] for b in all_bars)
    if echo_symbols:
        fail(first_session, "symbol-echo")
    if outside_window:
        fail(first_session, "outside-window")
    split_days = sorted({a["effective_date"][:10] for a in actions if a.get("action_type") in SPLIT_ACTIONS})

    def explained(session: str) -> bool:
        lo = session
        for _ in range(ACTION_SESSIONS):
            lo = calendar.previous_session(_day(lo)).isoformat()
        return any(lo <= d <= session for d in split_days)

    ordered_runs = sorted(windows_by_symbol.items(), key=lambda kv: kv[1]["run_index"])
    by_symbol_session: Dict[str, Dict[str, dict]] = {}
    for symbol, rows in series_bars.items():
        by_symbol_session[symbol] = {b["session_date"]: b for b in rows}
    for symbol, _w in ordered_runs:
        rows = sorted(by_symbol_session.get(symbol, {}).values(), key=lambda b: b["session_date"])
        zero_run, previous = 0, None
        for bar in rows:
            s = bar["session_date"]
            if min(bar["open"], bar["high"], bar["low"], bar["close"]) <= 0:
                fail(s, "non-positive-price")
            zero_run = zero_run + 1 if bar["volume"] <= 0 else 0
            if zero_run == ZERO_VOLUME_RUN:
                fail(s, "zero-volume-run")
            if previous is not None and previous["close"] > 0 and bar["close"] > 0:
                ratio = bar["close"] / previous["close"]
                if _split_like(ratio):
                    if explained(s):
                        findings["explained-split"] = findings.get("explained-split", 0) + 1
                    else:
                        fail(s, "unexplained-discontinuity")
                elif abs(math.log(ratio)) >= LARGE_MOVE:
                    findings["large-move"] = findings.get("large-move", 0) + 1
            previous = bar
    # run boundaries and overlaps
    for (sym_a, _wa), (sym_b, _wb) in zip(ordered_runs, ordered_runs[1:]):
        a, b = by_symbol_session.get(sym_a, {}), by_symbol_session.get(sym_b, {})
        for s in sorted(set(a) & set(b)):
            ca, cb = a[s]["close"], b[s]["close"]
            if ca > 0 and cb > 0 and abs(ca - cb) / max(ca, cb) > MISMATCH_TOLERANCE:
                fail(s, "cross-series-mismatch")
                break
        if a and b:
            last_a = max(s for s in a if s not in b) if any(s not in b for s in a) else None
            first_b = min(s for s in b if s not in a) if any(s not in a for s in b) else None
            if last_a and first_b and last_a < first_b and a[last_a]["close"] > 0 and b[first_b]["close"] > 0:
                ratio = b[first_b]["close"] / a[last_a]["close"]
                if _split_like(ratio) and not explained(first_b):
                    fail(first_b, "boundary-discontinuity")
    # session coverage (rolling 60 sessions over the union of the runs, walked to the end of the requested
    # windows: bars that stop early inside the window fail at the session the gap becomes too long)
    sessions = {b["session_date"] for b in all_bars}
    last_session = max([max(sessions)] + [w["window_to"] for w in windows_by_symbol.values() if w.get("window_to")])
    cursor = _day(first_session)
    lookback: List[str] = []
    while cursor.isoformat() <= last_session:
        if calendar.is_session(cursor):
            lookback.append(cursor.isoformat())
            if len(lookback) > COVERAGE_SESSIONS:
                lookback.pop(0)
            if len(lookback) == COVERAGE_SESSIONS and sum(1 for s in lookback if s in sessions) < COVERAGE_MIN_BARS:
                fail(cursor.isoformat(), "low-session-coverage")
                break
        cursor += timedelta(days=1)
    if fails:
        session, reason = min(fails)
        return {"outcome": "fail", "first_fail_session": session, "first_fail_reason": reason, "reasons": reasons,
                "checked_through": last_session, "findings": findings}
    return {"outcome": "pass", "first_fail_session": None, "first_fail_reason": None, "reasons": {},
            "checked_through": last_session, "findings": findings}


def failed_by(validation: Optional[dict], previous_session: str) -> Optional[str]:
    """The failure reason a membership on the session after `previous_session` must apply, or None."""
    if validation is None:
        return "bar-validation-missing"
    if validation["outcome"] == "no-bars":
        return "no-bars"
    if validation["outcome"] == "fail" and validation["first_fail_session"] <= previous_session:
        return f"bar-validation-failed:{validation['first_fail_reason']}"
    return None


__all__ = ["WINDOW_RULE", "VALIDATION_RULE", "LINK_LEAD_DAYS", "FAILING", "NON_FAILING", "windows", "fetch_series",
           "validate_series", "failed_by"]
