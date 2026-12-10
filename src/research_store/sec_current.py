"""
src/research_store/sec_current.py
---------------------------------
EDGAR "latest filings" Atom feed client (M09, A2.7). DESIGN ONLY: tested on recorded
feed samples; not scheduled, not run in M09.

Feed: `https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&company=&dateb=
&owner=include&start=0&count=100&output=atom` (parameters documented on SEC's developer
resources page). Each entry carries the form type (category term), the accession number
(`id` urn), the filer CIK (title), the `updated` time (acceptance, with an offset) and,
in the summary, the item lines (`Item 2.02: ...`).

A polled entry is knowable at its `updated` time; the authoritative acceptance datetime
and items still come from the filing header (`sec_edgar.parse_header`) before storage.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Set

from src.research_store.sec_edgar import FORMS, norm_cik
from src.research_store.sec_items import map_items
from src.research_store.timeutil import vendor_time_to_store

ATOM = "{http://www.w3.org/2005/Atom}"
FEED_PATH = "/cgi-bin/browse-edgar"


def feed_params(form: str = "8-K", count: int = 100, start: int = 0) -> dict:
    if count not in (10, 20, 40, 80, 100):
        raise ValueError("the feed accepts count 10, 20, 40, 80 or 100")
    return {"action": "getcurrent", "type": form, "company": "", "dateb": "", "owner": "include",
            "start": str(start), "count": str(count), "output": "atom"}


@dataclass
class FeedEntry:
    accession: str
    form: str
    cik: Optional[str]
    company: str
    updated: str
    item_texts: List[str] = field(default_factory=list)

    @property
    def items(self):
        return map_items(self.item_texts)


_ACC = re.compile(r"accession-number=(\d{10}-\d{2}-\d{6})")
_TITLE = re.compile(r"^\s*(?P<form>[^ ]+(?: ?/A)?)\s+-\s+(?P<company>.*?)\s*\((?P<cik>\d{1,10})\)")
_ITEM_LINE = re.compile(r"Item\s+(\d{1,2}\.\d{2})\s*:?\s*([^<\n]*)", re.I)


class UnsafeFeedError(ValueError):
    """The feed declares a DOCTYPE or an entity: refused before parsing."""


def _safe_root(xml_text: str):
    """
    Parse with the standard library only after refusing any DTD or entity declaration,
    which removes the external-entity and entity-expansion attack classes without a new
    dependency (the Atom feed never needs a DTD).
    """
    upper = xml_text.upper() if isinstance(xml_text, str) else ""
    if not upper or "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise UnsafeFeedError("feed refused: DTD or entity declarations are not accepted")
    return ET.fromstring(xml_text)


def parse_feed(xml_text: str, forms: Iterable[str] = FORMS) -> List[FeedEntry]:
    wanted = set(forms)
    root = _safe_root(xml_text)
    out = []
    for entry in root.findall(f"{ATOM}entry"):
        ident = (entry.findtext(f"{ATOM}id") or "")
        acc = _ACC.search(ident)
        category = entry.find(f"{ATOM}category")
        form = category.get("term") if category is not None else None
        title = entry.findtext(f"{ATOM}title") or ""
        match = _TITLE.match(title)
        if not form and match:
            form = match.group("form")
        if not acc or form not in wanted:
            continue
        summary = html.unescape(entry.findtext(f"{ATOM}summary") or "")
        items = [f"{m.group(1)}" for m in _ITEM_LINE.finditer(summary)]
        updated = entry.findtext(f"{ATOM}updated")
        if not updated:
            continue  # no time, no knowable_at: skipped, never guessed
        out.append(FeedEntry(accession=acc.group(1), form=form,
                             cik=norm_cik(match.group("cik")) if match else None,
                             company=match.group("company") if match else "",
                             updated=vendor_time_to_store(updated), item_texts=items))
    return out


class CurrentFeedPoller:
    """Yields entries not seen before. The caller owns scheduling (none in M09)."""

    def __init__(self, fetch_feed, seen: Optional[Set[str]] = None):
        self._fetch = fetch_feed  # callable(params) -> feed XML text
        self.seen: Set[str] = set(seen or ())

    def poll_once(self, form: str = "8-K") -> List[FeedEntry]:
        fresh = []
        for entry in parse_feed(self._fetch(feed_params(form)), forms=(form, form + "/A")):
            if entry.accession in self.seen:
                continue
            self.seen.add(entry.accession)
            fresh.append(entry)
        return sorted(fresh, key=lambda e: (e.updated, e.accession))
