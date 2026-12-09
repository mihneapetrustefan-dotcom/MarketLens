"""
src/research_store/sizing.py
----------------------------
Request, time and storage estimates for the research-store backfill (M09, A1.6 and
A5 `--plan`), and the free-disk check by metadata.

Nothing here makes a call or opens a database. Every volume assumption is NAMED and
labelled NOT VERIFIED: Part B measures the real rates on a sample (D11) and the full-
backfill plan (B3) replaces them. The arithmetic itself is TESTED.

Rates come from the connectors: SEC at 8 requests/second (`rate_limit.SEC_MAX_PER_SECOND`),
Alpaca at 150 requests/minute (`rate_limit.ALPACA_MAX_PER_MINUTE`); page sizes from
`alpaca.py` (news 50, bars 10,000, corporate actions 1,000).
"""

from __future__ import annotations

import math
import os
import shutil
from dataclasses import asdict, dataclass
from typing import Dict, Optional

from src.research_store.rate_limit import ALPACA_MAX_PER_MINUTE, SEC_MAX_PER_SECOND

SIZING_VERSION = "research-sizing-v1"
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
    """Volumes per source. Every default is an ASSUMPTION (NOT VERIFIED) until Part B measures it."""

    sec_8k_filings_per_year: int = 65_000          # 8-K + 8-K/A accessions, all registrants
    sec_universe_share: float = 1.0                # 1.0 = unfiltered; < 1 when filtered to universe CIKs
    sec_bytes_per_filing: int = 1_200              # filing row + ~2.5 item rows (+ earnings event)
    bar_symbols: int = 8_000                       # universe candidates incl. delisted names
    bytes_per_bar: int = 220
    news_items_per_day: int = 1_500                # Benzinga via Alpaca, all symbols
    bytes_per_headline: int = 1_100                # headline + summary + metadata (no body, D7)
    corporate_actions_per_year: int = 15_000
    bytes_per_action: int = 300
    universe_members_per_session: int = 4_000
    bytes_per_membership: int = 180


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
    news = years * 365 * a.news_items_per_day
    actions = years * a.corporate_actions_per_year
    members = sessions * a.universe_members_per_session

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
    return {"version": SIZING_VERSION, "start_year": start_year, "end_year": end_year, "sessions": sessions,
            "assumptions": asdict(a), "evidence": "NOT VERIFIED (assumed volumes; Part B measures)",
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
