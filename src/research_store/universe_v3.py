"""
src/research_store/universe_v3.py
---------------------------------
M10A2 WP7 and WP9: `universe-v3`, membership from a `security-master-v3` build and `bars-window-v2` bars,
with `bar-validation-v2` ENFORCED. Replaces `universe-v2` (its outputs exist in the sample stores: superseded,
refused by the v3 engines). Design: SECURITY_MASTER_V3_DESIGN.md §9.

FAMILIES (Q-M10A-5, owner decision 2026-12-15): `strict` is the PRIMARY family, stated from 2019-07-01
(`STRICT_FROM`; covers are tagged from mid-2019, an earlier strict date is refused); `static-reference` is the
labelled SECONDARY family (final segment rows read regardless of the cutoff: a named relaxation).
G1 addendum item 3 (owner-approved 2026-12-16): every secondary-family month before 2019-07-01 carries
`SURVIVORSHIP_LABEL` ("survivorship-biased: descriptive only, never a gate input"; issuers delisted before mid-2019
have no tagged cover, so no segment): the v3 evidence report and the engine outputs label those months, and the
stage gate refuses them as gate inputs (`stage_gate.check_inputs`).

A segment is a MEMBER on session T when, as of `universe.membership_cutoff(T)` (the close of T-1 + bar lag):
1. a segment of the build covers T-1 (`closure_unconfirmed_sealed` segments count as listed, flagged);
2. its class kind is `common` (class-key-v3);
3. its exchange on T-1 (exchange history) is NYSE, NASDAQ or AMEX, or `MULTI` (several of them);
4. it has a valid symbol on T-1 (symbol history, symbol-validity-v1);
5. `bar-validation-v2` has no failure on or before T-1 (sticky first failure), and the series has bars;
6. liquidity from its v3 bars only: a T-1 bar with a raw close >= $5, at least 50 bars in the 60 sessions
   ending T-1, median dollar volume >= $5,000,000.
Every date stores its members and per-reason counts, with the family and its label.
"""

from __future__ import annotations

import json
from datetime import date
from statistics import median
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.bars_v3 import FAILING, VALIDATION_RULE, failed_by, validate_series, windows
from src.research_store.timeutil import ResearchCalendar, now_utc
from src.research_store.universe import (ALLOWED_EXCHANGES, LOOKBACK_SESSIONS, MIN_MEDIAN_DOLLAR_VOLUME,
                                         MIN_PRIOR_CLOSE, membership_cutoff)

RULE_VERSION = "universe-v3"
FAMILIES = ("strict", "static-reference")
FAMILY_LABEL = {"strict": "primary", "static-reference": "secondary"}
STRICT_FROM = "2019-07-01"
SURVIVORSHIP_LABEL = "survivorship-biased: descriptive only, never a gate input"
MIN_BARS_IN_LOOKBACK = 50
MULTI = "MULTI"
SUPERSEDED = {"universe-v2": RULE_VERSION, "security-master-v2": "security-master-v3",
              "bars-v2-asof": "bars-v3-segment", "bar-validation-v1": VALIDATION_RULE}


def survivorship_label(family: str, month_or_date: str) -> Optional[str]:
    """G1 addendum item 3: the label of a secondary-family month (or date) before STRICT_FROM, else None."""
    if family == "static-reference" and str(month_or_date)[:7] < STRICT_FROM[:7]:
        return SURVIVORSHIP_LABEL
    return None


class UniverseV3Refused(ValueError):
    """A universe-v3 request outside its rules (the message names the rule)."""


def _covers(row: dict, day: str, start: str, end: str) -> bool:
    return (row[start] is None or row[start] <= day) and (row[end] is None or day < row[end])


def attribute_on(rows: Iterable[dict], attribute: str, day: str) -> Optional[str]:
    live = [r for r in rows if r["attribute"] == attribute and _covers(r, day, "valid_from", "valid_to")]
    if not live:
        return None
    return sorted(live, key=lambda r: r["valid_from"] or "")[-1]["value"]


def _pit(rows: List[dict], cutoff: str, key) -> List[dict]:
    best: Dict[tuple, dict] = {}
    for row in rows:
        if row["knowable_at"] > cutoff:
            continue
        k = key(row)
        cur = best.get(k)
        if cur is None or (row["knowable_at"], row["id"]) > (cur["knowable_at"], cur["id"]):
            best[k] = row
    return list(best.values())


def evaluate(segments: List[dict], attributes: List[dict], bars: List[dict], validation: Optional[dict], *,
             previous: str, window: List[str]) -> Tuple[bool, str, dict]:
    """(member, reason, inputs) of one security given the rows knowable at the cutoff."""
    inputs: dict = {}
    covering = [s for s in segments if _covers(s, previous, "listed_from", "listed_to")]
    if not covering:
        return False, "not-listed", inputs
    seg = covering[-1]
    inputs.update(status=seg["status"], class_key=seg["class_key"], open_basis=seg["open_basis"])
    if seg["class_kind"] != "common":
        return False, f"not-common:{seg['class_kind']}", inputs
    exchange = attribute_on(attributes, "exchange", previous)
    inputs["exchange"] = exchange
    if exchange is None:
        return False, "exchange-unknown", inputs
    if exchange not in ALLOWED_EXCHANGES and exchange != MULTI:
        return False, "exchange-not-allowed", inputs
    symbol = attribute_on(attributes, "symbol", previous)
    inputs["symbol"] = symbol
    if symbol is None:
        return False, "no-symbol-on-date", inputs
    refused = failed_by(validation, previous)
    if refused:
        return False, refused, inputs
    by_session: Dict[str, dict] = {}
    for bar in bars:
        current = by_session.get(bar["session_date"])
        if current is None or (bar["symbol"] == attribute_on(attributes, "symbol", bar["session_date"])):
            by_session[bar["session_date"]] = bar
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
    if seg["status"] == "closure_unconfirmed_sealed":
        inputs["flag"] = "closure_unconfirmed_sealed"
    return True, "member", inputs


class UniverseBuilderV3:
    """Membership over a date range from one master v3 build (rows loaded once, selected per cutoff)."""

    def __init__(self, reader, *, build_id: str, family: str, unseal=None,
                 calendar: Optional[ResearchCalendar] = None):
        if family not in FAMILIES:
            raise UniverseV3Refused("family is strict or static-reference")
        self.reader, self.build_id, self.family, self.unseal = reader, build_id, family, unseal
        self.calendar = calendar or ResearchCalendar()
        if family == "static-reference":
            self.master = reader.static_security_master_v3(build_id)
            self.attributes = reader.static_listing_attributes_v3(build_id)
        else:
            self.master = _rows(reader, "rs_security_master_v3", build_id, "strict")
            self.attributes = _rows(reader, "rs_listing_attributes_v3", build_id, "strict")
        if not self.master:
            raise UniverseV3Refused("no security-master-v3 rows for this build and family")
        if any(r["rule_version"] != "security-master-v3" for r in self.master):
            raise UniverseV3Refused("superseded master rows are refused (security-master-v2 -> v3)")
        from src.research_store.security_master_v3 import SupersededBuild, require_current_build
        try:
            require_current_build(reader, build_id)       # review F1/F2: builds under older rules are superseded
        except SupersededBuild as exc:
            raise UniverseV3Refused(str(exc)) from None
        self.validations = reader.validations_v2(build_id)

    def _at(self, cutoff: str) -> Tuple[Dict[str, List[dict]], Dict[str, List[dict]]]:
        if self.family == "static-reference":
            master, attrs = self.master, self.attributes
        else:
            master = _pit(self.master, cutoff, lambda r: (r["security_id"],))
            attrs = _pit(self.attributes, cutoff,
                         lambda r: (r["security_id"], r["attribute"], r["value"], r["valid_from"]))
        segs: Dict[str, List[dict]] = {}
        for row in master:
            segs.setdefault(row["security_id"], []).append(row)
        by_attr: Dict[str, List[dict]] = {}
        for row in attrs:
            by_attr.setdefault(row["security_id"], []).append(row)
        return segs, by_attr

    def build_day(self, as_of_date: str) -> Tuple[List[dict], Dict[str, int], str]:
        if self.family == "strict" and as_of_date < STRICT_FROM:
            raise UniverseV3Refused(f"the strict family is stated from {STRICT_FROM} (Q-M10A-5)")
        day = date.fromisoformat(as_of_date)
        if not self.calendar.is_session(day):
            raise UniverseV3Refused("universe membership is defined for trading sessions only")
        previous, cutoff = membership_cutoff(day, self.calendar)
        window, cursor = [], previous
        while len(window) < LOOKBACK_SESSIONS:
            window.append(cursor.isoformat())
            cursor = self.calendar.previous_session(cursor)
        segments, attributes = self._at(cutoff)
        view = self.reader.as_of_v3(cutoff, unseal=self.unseal)
        rows, counts = [], {}
        for security_id in sorted(segments):
            segs = segments[security_id]
            listed = any(_covers(s, previous.isoformat(), "listed_from", "listed_to") for s in segs)
            bars = view.daily_bars_v3(security_id, window[-1], previous.isoformat()) if listed else []
            member, reason, inputs = evaluate(segs, attributes.get(security_id, []), bars,
                                              self.validations.get(security_id), previous=previous.isoformat(),
                                              window=window)
            counts[reason] = counts.get(reason, 0) + 1
            if member:
                rows.append({"as_of_date": as_of_date, "security_id": security_id, "cik": segs[0]["cik"],
                             "class_key": segs[0]["class_key"], "symbol": inputs.get("symbol"),
                             "exchange": inputs.get("exchange"),
                             "inputs": {**inputs, "previous_session": previous.isoformat(), "cutoff": cutoff},
                             "knowable_at": cutoff})
        return rows, counts, cutoff


def _rows(reader, table: str, build_id: str, family: str) -> List[dict]:
    rows = [dict(r) for r in reader.conn.execute(
        f"SELECT * FROM {table} WHERE build_id = ? AND family = ? ORDER BY id", (build_id, family))]
    for row in rows:
        if "evidence" in row:
            row["evidence"] = json.loads(row["evidence"] or "{}")
    return rows


def write_day(writer, rows: List[dict], counts: Dict[str, int], *, as_of_date: str, family: str, build_id: str,
              cutoff: str, fetched_at: str, run_id=None) -> dict:
    written = {"members": 0, "count_rows": 0}
    for row in rows:
        written["members"] += writer.add_universe_v3_member(
            as_of_date=as_of_date, security_id=row["security_id"], rule_version=RULE_VERSION, family=family,
            family_label=FAMILY_LABEL[family], build_id=build_id, inputs=row["inputs"],
            knowable_at=row["knowable_at"], fetched_at=fetched_at, cik=row["cik"], class_key=row["class_key"],
            symbol=row["symbol"], exchange=row["exchange"], run_id=run_id)
    for reason, count in sorted(counts.items()):
        written["count_rows"] += writer.add_universe_v3_count(
            as_of_date=as_of_date, rule_version=RULE_VERSION, family=family, build_id=build_id, reason=reason,
            count=count, knowable_at=cutoff, fetched_at=fetched_at, run_id=run_id)
    return written


def final_rows(reader, build_id: str, family: str) -> Tuple[List[dict], List[dict]]:
    """The latest master and attribute rows of a build (both families), for windows and validation."""
    if family == "static-reference":
        return reader.static_security_master_v3(build_id), reader.static_listing_attributes_v3(build_id)
    from src.research_store.reader_v3 import attributes_latest, master_latest
    return (master_latest(_rows(reader, "rs_security_master_v3", build_id, "strict")),
            attributes_latest(_rows(reader, "rs_listing_attributes_v3", build_id, "strict")))


def validate_build(reader, writer, *, build_id: str, family: str, end: str, fetched_at: Optional[str] = None,
                   run_id=None, calendar: Optional[ResearchCalendar] = None) -> dict:
    """`bar-validation-v2` of every segment series of a build, from the stored v3 bars (development reads only
    unless the reader was unsealed) and the corporate actions v2 knowable at `end`. One row per security."""
    from src.research_store.reader_v3 import DEV_EVIDENCE_LAST
    stamp = fetched_at or now_utc()
    master, attrs = final_rows(reader, build_id, family)
    series = windows(master, attrs, family=family, end=end)
    by_sid: Dict[str, List[dict]] = {}
    for item in series:
        by_sid.setdefault(item["security_id"], []).append(item)
    view = reader.as_of_v3(DEV_EVIDENCE_LAST if end <= DEV_EVIDENCE_LAST[:10] else f"{end}T23:59:59Z")
    counts = {"securities": 0, "pass": 0, "fail": 0, "no-bars": 0, "rows": 0}
    reasons_total: Dict[str, int] = {}
    for sid in sorted(by_sid):
        items = by_sid[sid]
        bars_by_symbol: Dict[str, List[dict]] = {}
        echo = outside = 0
        for item in items:
            bars_by_symbol[item["symbol"]] = view.daily_bars_v3(sid, item["window_from"], item["window_to"],
                                                                 symbol=item["symbol"])
            mark = writer.latest_checkpoint("alpaca-bars-v3", series_scope(item))
            if mark:
                echo += int(mark["counts"].get("other_symbols", 0))
                outside += int(mark["counts"].get("outside_window", 0))
        actions = view.corporate_actions_v2([i["symbol"] for i in items])
        result = validate_series(bars_by_symbol, windows_by_symbol={i["symbol"]: i for i in items}, actions=actions,
                                 echo_symbols=echo, outside_window=outside, calendar=calendar)
        last_bar = max((b["knowable_at"] for rows in bars_by_symbol.values() for b in rows), default=stamp)
        counts["securities"] += 1
        counts[result["outcome"]] += 1
        for reason, n in result["reasons"].items():
            reasons_total[reason] = reasons_total.get(reason, 0) + n
        counts["rows"] += int(writer.add_bar_validation_v2(
            build_id=build_id, security_id=sid, rule_version=VALIDATION_RULE, outcome=result["outcome"],
            reasons={"failing": result["reasons"], "findings": result["findings"]}, fetched_at=stamp,
            knowable_at=min(last_bar, stamp), first_fail_session=result["first_fail_session"],
            first_fail_reason=result["first_fail_reason"], checked_through=result["checked_through"], run_id=run_id))
    return {**counts, "reasons": dict(sorted(reasons_total.items())), "failing_checks": list(FAILING)}


def series_scope(item: dict) -> str:
    return f"bars3:{item['security_id']}:{item['symbol']}:{item['window_from']}:{item['window_to']}"


__all__ = ["RULE_VERSION", "FAMILIES", "FAMILY_LABEL", "STRICT_FROM", "SURVIVORSHIP_LABEL", "survivorship_label",
           "SUPERSEDED", "UniverseBuilderV3",
           "UniverseV3Refused", "evaluate", "write_day", "final_rows", "validate_build", "series_scope",
           "attribute_on"]
