"""
src/research_store/sizing.py
----------------------------
Request, time and storage estimates for the research-store backfill (M09, A1.6 and
A5 `--plan`), and the free-disk check by metadata.

Nothing here makes a call or opens a database. Every volume assumption is NAMED. The
arithmetic itself is TESTED.

`research-sizing-v2` (M09 Part B, B3): the default volumes are the rates MEASURED on the
live sample of 2026-12-09 (`evidence/A1_SIZING.md`, which replaced the Part A estimate),
except the byte sizes, which stay assumptions. Two changes of arithmetic against v1:
headlines are counted only from the first day the news source returned any item
(`news_first_available`; None = every day, as in v1), and the universe counts the rows
`write_membership` stores (every evaluated security, member or not), not the members.
The full-history totals stay extrapolations (NOT VERIFIED until the backfill runs).

Rates come from the connectors: SEC at 8 requests/second (`rate_limit.SEC_MAX_PER_SECOND`),
Alpaca at 150 requests/minute (`rate_limit.ALPACA_MAX_PER_MINUTE`); page sizes from
`alpaca.py` (news 50, bars 10,000, corporate actions 1,000).
"""

from __future__ import annotations

import math
import os
import shutil
from dataclasses import asdict, dataclass
from datetime import date
from typing import Dict, Optional

from src.research_store.rate_limit import ALPACA_MAX_PER_MINUTE, SEC_MAX_PER_SECOND

SIZING_VERSION = "research-sizing-v2"
SESSIONS_PER_YEAR = 252
NEWS_PAGE_LIMIT = 50
BARS_PAGE_LIMIT = 10_000
ACTIONS_PAGE_LIMIT = 1_000
#: SQLite pages, indexes and free space on top of the raw row bytes.
STORAGE_OVERHEAD = 1.3
#: Free space required = estimate x this margin (a VACUUM or a backup copy needs room).
FREE_DISK_MARGIN = 2.0


@dataclass(frozen=True)
class Assumptions:
    """Volumes per source. Defaults: MEASURED on the M09 Part B live sample (2026-12-09) unless marked
    "assumed". A measured rate is VERIFIED for the measured window only; its use for 2016-2026 is an
    extrapolation."""

    # measured: 18,235 / 18,528 / 15,341 8-K + 8-K/A accessions in 2016Q1 / 2021Q1 / 2026Q3 (mean 17,368 a quarter)
    sec_8k_filings_per_year: int = 69_500
    sec_universe_share: float = 1.0                # the runbook runs SEC first, unfiltered (no universe yet)
    sec_bytes_per_filing: int = 1_200              # assumed: filing row + ~2 item rows (+ earnings event)
    # measured: asset master of 2026-12-09, NYSE/Nasdaq/NYSE American, inactive included:
    # common_stock 3,690 + uncertain 2,991 (the full-run types, `research_backfill.FULL_RUN_TYPES`)
    bar_symbols: int = 6_681
    bytes_per_bar: int = 220                       # assumed
    news_items_per_day: int = 1_516                # measured: 10,610 headlines 2026-11-09..15 (all symbols)
    # measured: no headline before this day for any window from 2015 (free plan, 2026-12-09)
    news_first_available: Optional[str] = "2026-04-29"
    bytes_per_headline: int = 1_100                # assumed: headline + summary + metadata (no body, D7)
    # measured: 793 actions for 31 symbols over 11 years = 2.33 a symbol-year, x 6,681 symbols
    corporate_actions_per_year: int = 15_500
    bytes_per_action: int = 300                    # assumed
    # measured: `write_membership` stores every evaluated security: 33,603 rows per date (B2)
    universe_rows_per_session: int = 33_603
    bytes_per_membership: int = 180                # assumed


def news_days(start_year: int, end_year: int, first_available: Optional[str]) -> int:
    """Calendar days of the plan on which the news source can return headlines (v1: 365 a year)."""
    years = _years(start_year, end_year)
    if first_available is None:
        return years * 365
    first = max(date(start_year, 1, 1), date.fromisoformat(first_available))
    last = date(end_year, 12, 31)
    return max(0, (last - first).days + 1)


def sec_requests_for_quarter(accessions_kept: int) -> int:
    """One `master.idx` request, then one header request per distinct accession kept."""
    if accessions_kept < 0:
        raise ValueError("accessions_kept must be >= 0")
    return 1 + accessions_kept


def _years(start_year: int, end_year: int) -> int:
    if end_year < start_year:
        raise ValueError("end_year must be >= start_year")
    return end_year - start_year + 1


def plan(start_year: int = 2016, end_year: int = 2026, assumptions: Optional[Assumptions] = None) -> Dict:
    """
    The estimate per source: requests, seconds at the rate limit, and stored bytes
    (raw rows x STORAGE_OVERHEAD). Counts only; nothing is called.
    """
    a = assumptions or Assumptions()
    years = _years(start_year, end_year)
    sessions = years * SESSIONS_PER_YEAR
    quarters = years * 4
    alpaca_per_second = ALPACA_MAX_PER_MINUTE / 60.0

    sec_filings = int(round(years * a.sec_8k_filings_per_year * a.sec_universe_share))
    bars = a.bar_symbols * sessions
    news = news_days(start_year, end_year, a.news_first_available) * a.news_items_per_day
    actions = years * a.corporate_actions_per_year
    members = sessions * a.universe_rows_per_session

    sources = {
        "sec": {"requests": quarters + sec_filings, "rate_per_second": float(SEC_MAX_PER_SECOND),
                "rows": sec_filings, "raw_bytes": sec_filings * a.sec_bytes_per_filing},
        "alpaca-bars": {"requests": math.ceil(bars / BARS_PAGE_LIMIT), "rate_per_second": alpaca_per_second,
                        "rows": bars, "raw_bytes": bars * a.bytes_per_bar},
        "alpaca-news": {"requests": math.ceil(news / NEWS_PAGE_LIMIT), "rate_per_second": alpaca_per_second,
                        "rows": news, "raw_bytes": news * a.bytes_per_headline},
        "alpaca-actions": {"requests": quarters * max(1, math.ceil(a.corporate_actions_per_year / 4
                                                                   / ACTIONS_PAGE_LIMIT)),
                           "rate_per_second": alpaca_per_second,
                           "rows": actions, "raw_bytes": actions * a.bytes_per_action},
        "universe": {"requests": 0, "rate_per_second": None,
                     "rows": members, "raw_bytes": members * a.bytes_per_membership},
    }
    for entry in sources.values():
        rate = entry["rate_per_second"]
        entry["seconds"] = int(math.ceil(entry["requests"] / rate)) if rate else 0
        entry["stored_bytes"] = int(math.ceil(entry["raw_bytes"] * STORAGE_OVERHEAD))
    total_bytes = sum(e["stored_bytes"] for e in sources.values())
    evidence = ("MEASURED rates (M09 Part B live sample, 2026-12-09); the full-history totals are "
                "extrapolations, NOT VERIFIED until the backfill runs" if a == Assumptions()
                else "custom volumes, NOT VERIFIED")
    return {"version": SIZING_VERSION, "start_year": start_year, "end_year": end_year, "sessions": sessions,
            "assumptions": asdict(a), "evidence": evidence,
            "sources": sources, "total_stored_bytes": total_bytes,
            "required_free_bytes": int(math.ceil(total_bytes * FREE_DISK_MARGIN))}


def _existing_anchor(path) -> str:
    """The nearest existing folder at or above `path` (metadata only)."""
    current = os.path.abspath(str(path))
    while not os.path.exists(current):
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return current if os.path.isdir(current) else os.path.dirname(current)


def free_disk_bytes(path) -> int:
    """Free bytes on the drive that holds `path` (or its nearest existing parent). Metadata only."""
    return shutil.disk_usage(_existing_anchor(path)).free


def check_free_disk(path, required_bytes: int) -> Dict:
    free = free_disk_bytes(path)
    return {"free_bytes": free, "required_bytes": int(required_bytes), "enough": free >= required_bytes}


def human_bytes(value: int) -> str:
    for unit, size in (("TB", 1 << 40), ("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if value >= size:
            return f"{value / size:.1f} {unit}"
    return f"{value} B"


def human_seconds(value: int) -> str:
    hours, rest = divmod(int(value), 3600)
    minutes = rest // 60
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


__all__ = ["Assumptions", "plan", "sec_requests_for_quarter", "free_disk_bytes", "check_free_disk",
           "human_bytes", "human_seconds", "SIZING_VERSION", "FREE_DISK_MARGIN", "STORAGE_OVERHEAD"]
