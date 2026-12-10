"""
src/research_store/universe.py
------------------------------
`universe-v1` (M09, A4; D5): the point-in-time research universe.

Membership of a security on session T uses data knowable by the CUTOFF = the close of
the previous session plus the documented bar lag (`knowable_at <= T-1 session`):

1. security type `common_stock` (rules `security-type-rules-v1` on the vendor asset
   name and symbol), or `uncertain` CONFIRMED by SEC data: the linked CIK filed an 8-K
   accepted before the cutoff. An 8-K filer is a domestic SEC registrant: foreign private
   issuers and most registered funds file none, but some trusts and partnerships do, so a
   confirmed name is a registrant, not proven common stock (owner question O-M09-18).
   ETFs/ETNs, funds, ADRs, preferreds, warrants, units, rights and debt are excluded;
   an unconfirmed `uncertain` is excluded with its reason;
2. listed on NYSE, Nasdaq or NYSE American (Alpaca `NYSE`, `NASDAQ`, `AMEX`);
3. prior raw close >= $5 (the last bar, at most 5 sessions old);
4. median raw dollar volume (close x volume, both raw) over the prior 60 sessions >= $5M,
   with a bar on every one of those 60 sessions (missing sessions are never imputed:
   the security is excluded as `insufficient-history`);
5. bars must come from the consolidated feed (`sip`): IEX-only volume would understate
   dollar volume, so other feeds are refused (fail closed);
6. names that later delisted are evaluated like any other: they are members on the
   dates they qualified (the input is the store, which keeps inactive assets).

Symbols map to securities through `rs_symbol_history` intervals; a symbol held by two
securities on the same date is `ambiguous-symbol` (excluded). Only the evaluated vendor's
own securities can hold a symbol: SEC symbology rows (`cik:` keys) never count as a second
holder (M09 B2 fix). LIMIT (M09 B5 review): this keeps two companies' bars apart only when
both are vendor securities. The vendor's intervals carry no dates and its asset master
lacks most delisted companies, so when one current security holds a reused ticker, bars
of the ticker's earlier company (returned by a request without `asof`) are attributed to
it. Not guarded here; owner question O-M09-15.

Zero-volume bars are not trades. The vendor returns carry-forward bars (volume 0, the
previous close) after trading stops, for example after a delisting (measured in M09 B1).
They are ignored: they never count as a session with a price, a prior close or a window bar
(`zero-volume-not-a-trade`, fail closed).

SEC confirmation of an `uncertain` type needs a CIK. An ACTIVE vendor security takes the CIK
of an exact match of its CURRENT ticker in SEC symbology (`sec-current-ticker-v1`) when exactly
one CIK holds that ticker; an older symbol of the security is never used, and inactive
securities are never linked this way (a ticker may since have been reused). Static-reference
only; added after the O-M09-1 decision, so it is owner question O-M09-18. A missing or
ambiguous link stays unconfirmed and excluded.

CLASSIFICATION MODE. Security type, listing exchange and symbol intervals come from
vendor/SEC reference files fetched today, so they are not knowable in the past. Mode
`static-reference` (the default of v1) treats them as time-invariant reference data;
mode `strict` uses only reference rows knowable at the cutoff (which, for history
fetched today, yields an empty universe). Prices, volumes and SEC filings are always
point-in-time. Owner question O-M09-1.
"""

from __future__ import annotations

import re
import statistics
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from src.research_store.reader import ResearchStoreReader
from src.research_store.schema import VENDOR_LAGS
from src.research_store.timeutil import ResearchCalendar, parse_date, utc_iso

RULE_VERSION = "universe-v1"
TYPE_RULES_VERSION = "security-type-rules-v1"
ALLOWED_EXCHANGES = ("NYSE", "NASDAQ", "AMEX")
REQUIRED_FEED = "sip"
MIN_PRIOR_CLOSE = 5.0
MIN_MEDIAN_DOLLAR_VOLUME = 5_000_000.0
LOOKBACK_SESSIONS = 60
MAX_STALE_SESSIONS = 5
CLASSIFICATION_MODES = ("static-reference", "strict")
SEC_LINK_RULE = "sec-current-ticker-v1"
SEC_SYMBOLOGY_SOURCE = "sec-submissions"
SEC_SYMBOLOGY_BASIS = "sec-submissions-current"

_SYMBOL_RULES = (
    (re.compile(r"[.\-/ ](WS|WT|W|WTS)$"), "warrant"),
    (re.compile(r"[.\-/ ](U|UN|UT)$"), "unit"),
    (re.compile(r"[.\-/ ](R|RT|RTS)$"), "right"),
    (re.compile(r"[.\-/ ]P[A-Z]?$|[.\-/ ]PR[A-Z]?$"), "preferred"),
)
_NAME_RULES = (
    (re.compile(r"\bETF\b|\bETN\b|EXCHANGE[- ]TRADED|\bFUND\b|\bINDEX\b|\bISHARES\b|\bSPDR\b|\bPROSHARES\b"),
     "etf_etn_fund"),
    (re.compile(r"AMERICAN DEPOSITARY|DEPOSITARY (SHARES?|RECEIPTS?)|\bADRS?\b|\bADSS?\b"), "adr"),
    (re.compile(r"PREFERRED|\bPFD\b"), "preferred"),
    (re.compile(r"\bWARRANTS?\b"), "warrant"),
    (re.compile(r"\bUNITS?\b"), "unit"),
    (re.compile(r"\bRIGHTS?\b"), "right"),
    (re.compile(r"\bNOTES?\b|\bDEBENTURES?\b|\bBONDS?\b"), "debt"),
    (re.compile(r"COMMON STOCK|COMMON SHARES|ORDINARY SHARES|CLASS [A-C] (COMMON|ORDINARY)|COMMON CLASS|"
                r"SHARES OF BENEFICIAL INTEREST"), "common_stock"),
)


def classify_name(symbol: str, name: Optional[str], asset_class: Optional[str] = "us_equity") -> Tuple[str, str]:
    """(security_type, basis) by `security-type-rules-v1`. Never guesses: no keyword -> `uncertain`."""
    if asset_class not in (None, "us_equity"):
        return "non_equity", f"{TYPE_RULES_VERSION}:asset-class"
    upper_symbol = (symbol or "").upper()
    for rx, kind in _SYMBOL_RULES:
        if rx.search(upper_symbol):
            return kind, f"{TYPE_RULES_VERSION}:symbol-suffix"
    upper = (name or "").upper()
    for rx, kind in _NAME_RULES:
        if rx.search(upper):
            return kind, f"{TYPE_RULES_VERSION}:name-keyword"
    return "uncertain", f"{TYPE_RULES_VERSION}:no-type-keyword"


def classify_alpaca_asset(asset) -> Tuple[str, str]:
    return classify_name(asset.symbol, asset.name, asset.asset_class)


def _bar_lag(source: str) -> int:
    for src, dataset, lag, _basis in VENDOR_LAGS:
        if src == source and dataset == "bars-daily":
            return lag
    raise ValueError("no documented bar lag")


def membership_cutoff(as_of: date, calendar: ResearchCalendar, source: str = "alpaca") -> Tuple[date, str]:
    previous = calendar.previous_session(as_of)
    cutoff = calendar.close_utc(previous) + timedelta(seconds=_bar_lag(source))
    return previous, utc_iso(cutoff)


def _owners(intervals_by_symbol: Dict[str, List[dict]], by_symbol: Dict[str, List[str]], symbol: str,
            day: str) -> List[str]:
    """
    The securities holding `symbol` on `day`: from the symbol intervals when the symbol
    has any; otherwise every security whose recorded symbol it is. More than one owner
    means the bars cannot be attributed (ticker reuse without intervals): ambiguous.
    `intervals_by_symbol` holds only the evaluated vendor's own securities' intervals.
    """
    rows = intervals_by_symbol.get(symbol, [])
    if not rows:
        return sorted(by_symbol.get(symbol, []))
    owners = set()
    for row in rows:
        if row["valid_from"] and day < row["valid_from"]:
            continue
        if row["valid_to"] and day > row["valid_to"]:
            continue
        owners.add(row["security_key"])
    return sorted(owners)


def build_membership(reader: ResearchStoreReader, as_of_date: str, *, source: str = "alpaca",
                     classification_mode: str = "static-reference",
                     calendar: Optional[ResearchCalendar] = None) -> List[dict]:
    """Membership rows (member or excluded, each with a reason) for one session."""
    if classification_mode not in CLASSIFICATION_MODES:
        raise ValueError("classification_mode is static-reference or strict")
    calendar = calendar or ResearchCalendar()
    day = parse_date(as_of_date)
    if not calendar.is_session(day):
        raise ValueError("universe membership is defined for trading sessions only")
    previous, cutoff = membership_cutoff(day, calendar, source)
    view = reader.as_of(cutoff)
    if classification_mode == "static-reference":
        securities = reader.static_reference("rs_securities")
        intervals = reader.static_reference("rs_symbol_history")
    else:
        securities = view.securities()
        intervals = view.symbol_history()
    securities = [s for s in securities if s["source"] == source]
    own_keys = {s["security_key"] for s in securities}
    intervals_by_symbol: Dict[str, List[dict]] = {}
    intervals_by_key: Dict[str, List[dict]] = {}
    sec_ciks_by_symbol: Dict[str, set] = {}
    for row in intervals:
        if row["security_key"] in own_keys:
            intervals_by_symbol.setdefault(row["symbol"], []).append(row)
            intervals_by_key.setdefault(row["security_key"], []).append(row)
        elif (row.get("source") == SEC_SYMBOLOGY_SOURCE and row.get("basis") == SEC_SYMBOLOGY_BASIS
              and row.get("cik")):
            sec_ciks_by_symbol.setdefault(row["symbol"], set()).add(row["cik"])
    window = []
    cursor = previous
    while len(window) < LOOKBACK_SESSIONS:
        window.append(cursor.isoformat())
        cursor = calendar.previous_session(cursor)
    window_set = set(window)
    stale_floor = previous
    for _ in range(MAX_STALE_SESSIONS - 1):
        stale_floor = calendar.previous_session(stale_floor)
    filers = {f["cik"] for f in view.filings()}
    by_symbol: Dict[str, List[str]] = {}
    for sec in securities:
        if sec.get("symbol"):
            by_symbol.setdefault(sec["symbol"], []).append(sec["security_key"])
    out = []
    for sec in securities:
        key = sec["security_key"]
        inputs: Dict[str, object] = {"cutoff": cutoff, "previous_session": previous.isoformat(),
                                     "classification_mode": classification_mode,
                                     "security_type": sec["security_type"], "type_basis": sec["type_basis"],
                                     "exchange": sec["exchange"]}
        own = intervals_by_key.get(key, [])
        symbols = sorted({row["symbol"] for row in own} | ({sec["symbol"]} if sec.get("symbol") else set()))
        ciks = sorted({row["cik"] for row in own if row.get("cik")} | ({sec["cik"]} if sec.get("cik") else set()))
        if not ciks and sec.get("status") == "active" and sec.get("symbol"):
            # The exact CURRENT ticker only (M09 B5 review): an older symbol of this security, kept
            # from an earlier asset-master fetch, may since belong to another issuer in SEC data.
            found = sec_ciks_by_symbol.get(sec["symbol"], set())
            if len(found) == 1:
                ciks = sorted(found)
                inputs["cik_link"] = SEC_LINK_RULE
        inputs["ciks"] = ciks

        def result(member: bool, reason: str, symbol: Optional[str] = None):
            out.append({"as_of_date": as_of_date, "security_key": key, "cik": ciks[0] if ciks else None,
                        "symbol": symbol, "rule_version": RULE_VERSION, "member": member, "reason": reason,
                        "inputs": dict(inputs), "knowable_at": cutoff})

        kind = sec["security_type"]
        if kind == "uncertain":
            confirmed = any(c in filers for c in ciks)
            inputs["sec_confirmed"] = confirmed
            if not confirmed:
                result(False, "uncertain-security-type")
                continue
        elif kind != "common_stock":
            result(False, f"excluded-type:{kind}")
            continue
        if sec["exchange"] not in ALLOWED_EXCHANGES:
            result(False, "exchange-not-allowed")
            continue
        # bars of this security: every symbol it held, on the dates it held it
        bars, ambiguous, refused_feed, held_by, zero_volume = {}, False, None, {}, 0
        for symbol in symbols:
            for bar in view.raw_bars(symbol, start=window[-1], end=previous.isoformat()):
                owners = _owners(intervals_by_symbol, by_symbol, symbol, bar["session_date"])
                if key not in owners:
                    continue
                if len(owners) > 1:
                    ambiguous = True
                    continue
                if bar["feed"] != REQUIRED_FEED:
                    refused_feed = bar["feed"]
                    continue
                if not bar["volume"] or bar["volume"] <= 0:
                    zero_volume += 1  # a carry-forward bar, not a trade (fail closed)
                    continue
                bars[bar["session_date"]] = bar
                held_by[bar["session_date"]] = symbol
        if refused_feed:
            inputs["refused_feed"] = refused_feed
        if zero_volume:
            inputs["zero_volume_bars_ignored"] = zero_volume
        current_symbol = held_by[max(bars)] if bars else None
        if ambiguous:
            result(False, "ambiguous-symbol")
            continue
        if refused_feed and not bars:
            result(False, "feed-not-consolidated")
            continue
        if not bars:
            result(False, "no-bars")
            continue
        last_day = max(bars)
        if last_day < stale_floor.isoformat():
            result(False, "stale-price", current_symbol)
            continue
        prior_close = bars[last_day]["close"]
        inputs["prior_close"] = prior_close
        inputs["prior_close_session"] = last_day
        in_window = [bars[d] for d in window if d in bars]
        inputs["window_sessions"] = len(window_set)
        inputs["window_bars"] = len(in_window)
        if len(in_window) < LOOKBACK_SESSIONS:
            result(False, "insufficient-history", current_symbol)
            continue
        median_dv = statistics.median(b["close"] * b["volume"] for b in in_window)
        inputs["median_dollar_volume_60"] = median_dv
        if prior_close < MIN_PRIOR_CLOSE:
            result(False, "price-below-5", current_symbol)
            continue
        if median_dv < MIN_MEDIAN_DOLLAR_VOLUME:
            result(False, "dollar-volume-below-5m", current_symbol)
            continue
        result(True, "member", current_symbol)
    return out


def write_membership(writer, rows: List[dict], *, run_id: Optional[str] = None, fetched_at: str) -> int:
    inserted = 0
    for row in rows:
        inserted += writer.add_universe_membership(
            as_of_date=row["as_of_date"], security_key=row["security_key"], rule_version=row["rule_version"],
            member=row["member"], reason=row["reason"], inputs=row["inputs"], knowable_at=row["knowable_at"],
            fetched_at=fetched_at, cik=row["cik"], symbol=row["symbol"], run_id=run_id)
    return inserted


__all__ = ["RULE_VERSION", "build_membership", "write_membership", "classify_name", "classify_alpaca_asset",
           "membership_cutoff", "ALLOWED_EXCHANGES"]
