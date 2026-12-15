"""
src/research_store/returns_v2.py
--------------------------------
M10A A3: returns derived ON READ from raw `bars-v2-asof` bars and corporate actions v2.
Nothing adjusted is ever stored. The caller reads bars and actions through an as-of view
(`AsOfViewV2`), so a return never uses a bar or an action not knowable at the view's cutoff,
and holdout prices are sealed upstream.

`return-convention-v1` (one share held from the entry price):
* actions effective on the ENTRY session are already in the entry price (entry at or after
  the open) and are not applied; actions effective on a later session apply at its open;
* split / unit split / reverse split: shares x new_rate / old_rate; stock dividend: shares x
  (1 + rate) (field semantics NOT VERIFIED, checked on the sample); cash dividend and capital
  gains distribution: cash += rate x shares (not reinvested); spin-off: the new shares
  (new_rate / source_rate per share) are valued at the new symbol's close on the ex date —
  if that close is unavailable the return is MISSING (`spin-off-value-unavailable`);
* rights distributions, partial calls and reorganizations have no documented value here:
  MISSING with a named reason, never zero.
`delisting-return-v1`: when the security stops trading inside the window, the terminal value
is the documented merger consideration (cash rate; stock rate x the acquirer's close on the
effective session; both for stock-and-cash) or a redemption rate; otherwise the return is
MISSING (`worthless-removal-documented`, `no-documented-consideration`). Never zero.
Bars of `rs_bars_daily` (M09, `bars-v1-unscoped`) are refused (`require_v2_scope`).
"""

from __future__ import annotations

from datetime import date
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from src.research_store.schema_v2 import BARS_V1_SCOPE, BARS_V2_SCOPE
from src.research_store.timeutil import ResearchCalendar

RETURN_RULE = "return-convention-v1"
DELISTING_RULE = "delisting-return-v1"
TERMINAL = ("cash_merger", "stock_merger", "stock_and_cash_merger", "redemption", "worthless_removal")
UNVALUED = {"rights_distribution": "rights-value-undocumented", "partial_call": "partial-call-undocumented",
            "reorganization": "reorganization-undocumented"}
MERGER_MATCH_DAYS = 10


class ScopeError(ValueError):
    """A bar that is not `bars-v2-asof` reached a v2 engine."""


def require_v2_scope(rows: Iterable[dict]) -> List[dict]:
    rows = list(rows)
    for row in rows:
        scope = row.get("scope")
        if scope != BARS_V2_SCOPE:
            raise ScopeError(f"refused: bars of scope {scope or 'unknown'} ({BARS_V1_SCOPE} bars are never used "
                             "by event-study-v2 or backtest-v2)")
    return rows


def _f(details: dict, key: str) -> Optional[float]:
    value = details.get(key)
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def effects_by_session(actions: Iterable[dict], calendar: Optional[ResearchCalendar] = None) -> Dict[str, List[dict]]:
    """Actions keyed by the session on which they take effect (the next session if not a session day)."""
    calendar = calendar or ResearchCalendar()
    out: Dict[str, List[dict]] = {}
    for action in actions:
        day = date.fromisoformat(action["effective_date"])
        session = calendar.session_open_on_or_after(day).isoformat()
        out.setdefault(session, []).append(action)
    return out


PriceOf = Callable[[str, str], Optional[float]]   # (symbol, session) -> raw close, PIT-read by the caller


def _terminal_value(action: dict, shares: float, session: str, price_of: Optional[PriceOf]) -> Tuple[Optional[float], str]:
    kind, d = action["action_type"], action.get("details") or {}
    if kind == "worthless_removal":
        return None, "worthless-removal-documented"
    if kind in ("cash_merger", "redemption"):
        rate = _f(d, "rate")
        return (shares * rate, f"{DELISTING_RULE}:{kind}") if rate is not None else (None, f"{kind}-rate-missing")
    acquirer_rate, acquiree_rate = _f(d, "acquirer_rate"), _f(d, "acquiree_rate") or 1.0
    other = action.get("other_symbol")
    if acquirer_rate is None or not other:
        return None, f"{kind}-terms-missing"
    acquirer_close = price_of(other, session) if price_of else None
    if acquirer_close is None:
        return None, "acquirer-price-unavailable"
    value = shares * acquirer_rate / acquiree_rate * acquirer_close
    if kind == "stock_and_cash_merger":
        cash_rate = _f(d, "cash_rate")
        if cash_rate is None:
            return None, "stock-and-cash-terms-missing"
        value += shares * cash_rate
    return value, f"{DELISTING_RULE}:{kind}"


def window_return(bars: List[dict], actions: Iterable[dict], *, entry_session: str, entry_price: float,
                  exit_session: str, listed_to: Optional[str] = None, price_of: Optional[PriceOf] = None,
                  calendar: Optional[ResearchCalendar] = None) -> Tuple[Optional[float], str]:
    """
    (return, basis) of one share bought at `entry_price` in `entry_session` and valued at the close
    of `exit_session`. `bars` must be bars-v2-asof rows of ONE security. Missing -> (None, reason).
    """
    calendar = calendar or ResearchCalendar()
    require_v2_scope(bars)
    if not entry_price or entry_price <= 0:
        return None, "no-entry-price"
    by_session = {b["session_date"]: b for b in bars}
    effects = effects_by_session(actions, calendar)
    shares, cash = 1.0, 0.0
    cursor = date.fromisoformat(entry_session)
    end = date.fromisoformat(exit_session)
    while cursor < end:
        cursor = calendar.next_session(cursor)
        day = cursor.isoformat()
        for action in sorted(effects.get(day, []), key=lambda a: a["action_type"]):
            kind, d = action["action_type"], action.get("details") or {}
            if kind in TERMINAL:
                value, basis = _terminal_value(action, shares, day, price_of)
                if value is None:
                    return None, basis
                return (value + cash) / entry_price - 1.0, basis
            if kind in UNVALUED:
                return None, UNVALUED[kind]
            if kind in ("forward_split", "reverse_split", "unit_split"):
                old, new = _f(d, "old_rate"), _f(d, "new_rate")
                if not old or not new:
                    return None, f"{kind}-rate-missing"
                shares *= new / old
            elif kind == "stock_dividend":
                rate = _f(d, "rate")
                if rate is None:
                    return None, "stock-dividend-rate-missing"
                shares *= 1.0 + rate
            elif kind in ("cash_dividend", "capital_gains_distribution"):
                rate = _f(d, "rate")
                if rate is None:
                    return None, f"{kind}-rate-missing"
                cash += shares * rate
            elif kind == "spin_off":
                new_rate, source_rate = _f(d, "new_rate"), _f(d, "source_rate") or 1.0
                close = price_of(action.get("other_symbol"), day) if price_of and action.get("other_symbol") else None
                if new_rate is None or close is None:
                    return None, "spin-off-value-unavailable"
                cash += shares * new_rate / source_rate * close
        if listed_to and day >= listed_to and day not in by_session:
            return None, "no-documented-consideration"
    if exit_session not in by_session:
        if listed_to and listed_to <= exit_session:
            return None, "no-documented-consideration"
        return None, "no-exit-bar"
    return (shares * by_session[exit_session]["close"] + cash) / entry_price - 1.0, RETURN_RULE


def holding_effect(actions_today: Iterable[dict], *, day: str, price_of: Optional[PriceOf] = None) -> dict:
    """
    What the actions taking effect on `day` do to ONE share held since the previous close, with the order
    and the field semantics of `return-convention-v1` (backtest-v2 applies it to open positions at the open
    of `day`). `ratio`: shares now per share before; `cash`: cash per share before (dividends,
    distributions, the spin-off value); `terminal`: (consideration per share before, basis) when the
    security is taken out; `missing`: the named reason when an effect has no documented value (never zero).
    """
    shares, cash = 1.0, 0.0

    def result(terminal=None, missing=None) -> dict:
        return {"ratio": shares, "cash": cash, "terminal": terminal, "missing": missing}

    for action in sorted(actions_today, key=lambda a: a["action_type"]):
        kind, d = action["action_type"], action.get("details") or {}
        if kind in TERMINAL:
            value, basis = _terminal_value(action, shares, day, price_of)
            return result(missing=basis) if value is None else result(terminal=(value + cash, basis))
        if kind in UNVALUED:
            return result(missing=UNVALUED[kind])
        if kind in ("forward_split", "reverse_split", "unit_split"):
            old, new = _f(d, "old_rate"), _f(d, "new_rate")
            if not old or not new:
                return result(missing=f"{kind}-rate-missing")
            shares *= new / old
        elif kind == "stock_dividend":
            rate = _f(d, "rate")
            if rate is None:
                return result(missing="stock-dividend-rate-missing")
            shares *= 1.0 + rate
        elif kind in ("cash_dividend", "capital_gains_distribution"):
            rate = _f(d, "rate")
            if rate is None:
                return result(missing=f"{kind}-rate-missing")
            cash += shares * rate
        elif kind == "spin_off":
            new_rate, source_rate = _f(d, "new_rate"), _f(d, "source_rate") or 1.0
            close = price_of(action.get("other_symbol"), day) if price_of and action.get("other_symbol") else None
            if new_rate is None or close is None:
                return result(missing="spin-off-value-unavailable")
            cash += shares * new_rate / source_rate * close
    return result()


def delisting_return(last_bar: dict, actions: Iterable[dict], *, listed_to: str,
                     price_of: Optional[PriceOf] = None, calendar: Optional[ResearchCalendar] = None
                     ) -> Tuple[Optional[float], str]:
    """`delisting-return-v1` from the last trade: the documented consideration within 10 days of the delisting."""
    calendar = calendar or ResearchCalendar()
    end = date.fromisoformat(listed_to)
    for action in sorted(actions, key=lambda a: a["effective_date"]):
        if action["action_type"] not in TERMINAL:
            continue
        if abs((date.fromisoformat(action["effective_date"]) - end).days) > MERGER_MATCH_DAYS:
            continue
        session = calendar.session_open_on_or_after(date.fromisoformat(action["effective_date"])).isoformat()
        value, basis = _terminal_value(action, 1.0, session, price_of)
        if value is None:
            return None, basis
        return value / last_bar["close"] - 1.0, basis
    return None, "no-documented-consideration"


def daily_returns(bars: List[dict], actions: Iterable[dict], calendar: Optional[ResearchCalendar] = None
                  ) -> Dict[str, Optional[float]]:
    """Close-to-close total returns on consecutive sessions (a gap or a missing effect -> no return)."""
    calendar = calendar or ResearchCalendar()
    require_v2_scope(bars)
    ordered = sorted(bars, key=lambda b: b["session_date"])
    actions = list(actions)
    out: Dict[str, Optional[float]] = {}
    for prev, cur in zip(ordered, ordered[1:]):
        if calendar.next_session(date.fromisoformat(prev["session_date"])).isoformat() != cur["session_date"]:
            continue
        value, _basis = window_return([prev, cur], actions, entry_session=prev["session_date"],
                                      entry_price=prev["close"], exit_session=cur["session_date"], calendar=calendar)
        if value is not None:
            out[cur["session_date"]] = value
    return out


__all__ = ["window_return", "delisting_return", "daily_returns", "require_v2_scope", "effects_by_session",
           "holding_effect",
           "ScopeError", "RETURN_RULE", "DELISTING_RULE"]
