"""
src/research_store/coverage.py
------------------------------
M10A2 WP5: `cessation-coverage-v1`, when the store's SEC evidence for one CIK is complete enough to show that a
class is NO LONGER listed. A cessation (security-master-v3 rules a and b) is allowed only inside coverage;
outside it the class stays open (never imputed closed). Design: SECURITY_MASTER_V3_DESIGN.md §5.

A date window [start, end] of one CIK is COVERED when all of these hold:
  1. `start >= COVER_SINCE` (2019-06-15): before it covers are not dei-tagged and L1 stores no periodic rows;
  2. every SEC full-index quarter touching the window ended `done` in the L1 listing step (so every 10-K/10-Q of
     the CIK filed in the window is in the filing index);
  3. every 10-K/10-Q of the CIK filed in the window has a fetched `dei-cover-v2` filing row whose cover state is
     informative (`classes` or `no-12b`).
A single cover is INSIDE coverage when its own quarter is `done`, it is filed on or after COVER_SINCE and its
state is informative. Reasons for an uncovered window: `before-cover-tagging`, `index-quarter-missing`,
`periodic-cover-not-fetched`, `periodic-cover-uninformative`. The master records each as `coverage_gap:<reason>`
on the segment, and a gap never closes a segment.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Optional, Set, Tuple

from src.research_store.sec_listing import COVER_FORMS, COVER_SINCE

RULE_VERSION = "cessation-coverage-v1"
INFORMATIVE = ("classes", "no-12b")
REASONS = ("before-cover-tagging", "index-quarter-missing", "periodic-cover-not-fetched",
           "periodic-cover-uninformative")


def quarter_of(day: str) -> Tuple[int, int]:
    d = date.fromisoformat(day[:10])
    return d.year, (d.month - 1) // 3 + 1


def quarters_between(start: str, end: str) -> List[Tuple[int, int]]:
    out, (y, q) = [], quarter_of(start)
    last = quarter_of(end)
    while (y, q) <= last:
        out.append((y, q))
        y, q = (y + 1, 1) if q == 4 else (y, q + 1)
    return out


class Coverage:
    """Coverage of the evidence knowable at one cutoff (inputs come from one sealed as-of view)."""

    def __init__(self, *, quarters_done: Set[Tuple[int, int]], periodic_rows: Iterable[dict],
                 cover_filings: Iterable[dict], cover_since: str = COVER_SINCE):
        self.quarters_done = set(quarters_done)
        self.cover_since = cover_since
        self.periodic: Dict[str, List[dict]] = {}
        for row in periodic_rows:
            if row["form"] in COVER_FORMS:
                self.periodic.setdefault(row["cik"], []).append(row)
        for rows in self.periodic.values():
            rows.sort(key=lambda r: (r["filed_date"], r["accession"]))
        self.cover_state: Dict[str, str] = {}
        for row in cover_filings:
            if row.get("row_kind", "filing") == "filing":
                self.cover_state[row["accession"]] = row["cover_state"]

    def window(self, cik: str, start: str, end: str) -> Tuple[bool, Optional[str]]:
        """(covered, reason) of [start, end] for one CIK."""
        if start < self.cover_since:
            return False, "before-cover-tagging"
        if any(q not in self.quarters_done for q in quarters_between(start, end)):
            return False, "index-quarter-missing"
        for row in self.periodic.get(cik, []):
            if not start <= row["filed_date"] <= end:
                continue
            state = self.cover_state.get(row["accession"])
            if state is None:
                return False, "periodic-cover-not-fetched"
            if state not in INFORMATIVE:
                return False, "periodic-cover-uninformative"
        return True, None

    def cover_inside(self, filing: dict) -> bool:
        """True when one fetched cover may show the ABSENCE of a class (rule a)."""
        return (filing["cover_state"] in INFORMATIVE and filing["filed_date"] >= self.cover_since
                and quarter_of(filing["filed_date"]) in self.quarters_done)

    def summary(self, cik: str) -> dict:
        rows = self.periodic.get(cik, [])
        fetched = [r for r in rows if r["accession"] in self.cover_state]
        return {"periodic_filings": len(rows), "covers_fetched": len(fetched),
                "covers_informative": sum(1 for r in fetched if self.cover_state[r["accession"]] in INFORMATIVE)}


__all__ = ["RULE_VERSION", "INFORMATIVE", "REASONS", "Coverage", "quarter_of", "quarters_between"]
