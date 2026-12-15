"""
src/research_store/actions_v2.py
--------------------------------
M10A A3: corporate actions v2 — every return-changing type the vendor documents.

    GET https://data.alpaca.markets/v1/corporate-actions?types=<all>&start&end&limit=1000&sort=asc
        [&page_token]   (symbols optional: a window of ALL actions is fetched, month by month)

Documentation read 2026-12-13 (`DOC_URL`; the page showed an update of 2026-12-12). Types
and response keys (plural) as documented; fields per type as documented (the
`worthless_removals` and `unit_splits` fields were read from the page summary, NOT VERIFIED
field by field). The vendor states no guarantee on the CREATION time of an action, so an
action is knowable at the regular open of its effective date (`action-knowable-v2`): the ex
date for distributions and splits, the effective date for mergers, the process date for
redemptions, name changes and worthless removals. A later revision is a new fact.
"""

from __future__ import annotations

import json
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.alpaca import ACTIONS_PATH, AlpacaFormatError
from src.research_store.timeutil import now_utc, parse_date, regular_open_utc, utc_iso

DOC_URL = "https://docs.alpaca.markets/reference/corporateactions-1"
DOC_READ = "2026-12-13"
KNOWABLE_RULE = "action-knowable-v2"
PAGE_LIMIT = 1000

#: response key -> (action_type, primary symbol field, other symbol field, effective-date fields in order)
TYPES: Dict[str, Tuple[str, str, Optional[str], Tuple[str, ...]]] = {
    "reverse_splits": ("reverse_split", "symbol", None, ("ex_date", "process_date")),
    "forward_splits": ("forward_split", "symbol", None, ("ex_date", "process_date")),
    "unit_splits": ("unit_split", "old_symbol", "new_symbol", ("effective_date", "process_date")),
    "cash_dividends": ("cash_dividend", "symbol", None, ("ex_date", "process_date")),
    "stock_dividends": ("stock_dividend", "symbol", None, ("ex_date", "process_date")),
    "spin_offs": ("spin_off", "source_symbol", "new_symbol", ("ex_date", "process_date")),
    "cash_mergers": ("cash_merger", "acquiree_symbol", "acquirer_symbol", ("effective_date", "process_date")),
    "stock_mergers": ("stock_merger", "acquiree_symbol", "acquirer_symbol", ("effective_date", "process_date")),
    "stock_and_cash_mergers": ("stock_and_cash_merger", "acquiree_symbol", "acquirer_symbol",
                               ("effective_date", "process_date")),
    "redemptions": ("redemption", "symbol", None, ("process_date",)),
    "name_changes": ("name_change", "old_symbol", "new_symbol", ("process_date",)),
    "worthless_removals": ("worthless_removal", "symbol", None, ("process_date",)),
    "rights_distributions": ("rights_distribution", "source_symbol", "new_symbol", ("ex_date", "process_date")),
    "partial_calls": ("partial_call", "symbol", None, ("process_date",)),
    "reorganizations": ("reorganization", "old_symbol", "new_symbol", ("effective_date", "process_date")),
    "capital_gains_distributions": ("capital_gains_distribution", "symbol", None, ("ex_date", "process_date")),
}
ACTION_TYPES_V2 = tuple(t[0] for t in TYPES.values())
#: Types that change a holder's return on their effective date (the returns engine uses them).
RETURN_CHANGING = ("reverse_split", "forward_split", "unit_split", "cash_dividend", "stock_dividend", "spin_off",
                   "cash_merger", "stock_merger", "stock_and_cash_merger", "redemption", "worthless_removal",
                   "rights_distribution", "partial_call", "reorganization", "capital_gains_distribution")
_DETAIL_FIELDS = ("id", "cusip", "old_rate", "new_rate", "rate", "cash_rate", "acquirer_rate", "acquiree_rate",
                  "source_rate", "new_rate", "special", "foreign", "ex_date", "record_date", "payable_date",
                  "process_date", "effective_date", "due_bill_on_date", "due_bill_off_date", "old_cusip",
                  "new_cusip", "acquirer_cusip", "acquiree_cusip")


def parse_actions_v2(payload: dict) -> List[dict]:
    groups = payload.get("corporate_actions") or {}
    if not isinstance(groups, dict):
        raise AlpacaFormatError("corporate_actions is not an object of arrays")
    out = []
    for key, rows in groups.items():
        spec = TYPES.get(key)
        if spec is None:
            continue  # an undocumented key: counted by the caller, never guessed
        action_type, sym_field, other_field, date_fields = spec
        for row in rows or []:
            symbol = row.get(sym_field) or row.get("symbol")
            effective, field = None, None
            for name in date_fields:
                if row.get(name):
                    effective, field = row[name], name
                    break
            if not symbol or not effective:
                raise AlpacaFormatError(f"{key} entry without its symbol or effective date")
            details = {k: row[k] for k in _DETAIL_FIELDS if row.get(k) is not None}
            out.append({"action_type": action_type, "symbol": symbol,
                        "other_symbol": row.get(other_field) if other_field else None,
                        "effective_date": effective[:10], "effective_field": field,
                        "process_date": (row.get("process_date") or "")[:10] or None,
                        "vendor_action_id": str(row["id"]) if row.get("id") is not None else None,
                        "details": details})
    return out


def knowable_at(effective_date: str) -> str:
    return utc_iso(regular_open_utc(parse_date(effective_date)))


def month_windows(start: str, end: str) -> List[Tuple[str, str]]:
    from datetime import date, timedelta
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    out, cursor = [], s.replace(day=1)
    while cursor <= e:
        nxt = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        out.append((max(cursor, s).isoformat(), min(nxt - timedelta(days=1), e).isoformat()))
        cursor = nxt
    return out


def ingest_actions_v2(client, writer, *, start: str, end: str, run_id: str, types: Iterable[str] = ACTION_TYPES_V2,
                      fetched_at: Optional[str] = None) -> dict:
    """All actions of all symbols, month by month (resumable per month). Counts only."""
    counts = {"months": 0, "skipped_done": 0, "requests": 0, "actions": 0, "inserted": 0}
    for first, last in month_windows(start, end):
        scope = f"actions-v2:{first[:7]}"
        latest = writer.latest_checkpoint("alpaca-actions-v2", scope)
        if latest and latest["state"] == "done":
            counts["skipped_done"] += 1
            continue
        counts["months"] += 1
        token = None
        while True:
            params = {"types": ",".join(types), "start": first, "end": last, "limit": str(PAGE_LIMIT), "sort": "asc"}
            if token:
                params["page_token"] = token
            payload = client._json(client.data_base + ACTIONS_PATH, params) or {}
            counts["requests"] += 1
            stamp = fetched_at or now_utc()
            for action in parse_actions_v2(payload):
                counts["actions"] += 1
                counts["inserted"] += writer.add_corporate_action_v2(
                    knowable_basis=KNOWABLE_RULE, knowable_at=knowable_at(action["effective_date"]),
                    fetched_at=stamp, run_id=run_id, **action)
            token = payload.get("next_page_token")
            if not token:
                break
        writer.checkpoint(source="alpaca-actions-v2", scope_key=scope, state="done", run_id=run_id,
                          counts={"requests": counts["requests"]})
    return counts


__all__ = ["parse_actions_v2", "ingest_actions_v2", "ACTION_TYPES_V2", "RETURN_CHANGING", "TYPES", "DOC_URL",
           "DOC_READ", "KNOWABLE_RULE", "knowable_at"]
_ = json
