"""
src/research_store/events_m10.py
--------------------------------
M10A A5: the research events of M10, derived ON READ from the M09 8-K data (nothing new is
fetched for them; the subtype documents are a separate, optional step).

`event-types-m10-v1` (E5):
    earnings                  2.02             (volatility hypotheses)
    management                5.02
    mna                       1.01, 2.01
    bankruptcy-restructuring  1.03, 2.05
    restatement               4.02
* One event per (filing, type): an 8-K with items 1.01 and 2.01 is ONE `mna` event.
* An 8-K/A is never a new event: it is attached to its original through the M09 amendment
  link (`same-cik-same-period-v1`); an amendment without a resolved original is counted and
  dropped (`amendment-unlinked`).
* Co-registrants share one filing: the event belongs to the one security of the universe on
  the decision session; none -> `no-universe-member`; several -> `co-registrant-ambiguous`.
* Decision time (E8) = acceptance + 2 minutes (`event_clock.decision_time`).

`event-overlap-v1`:
* clustering: same security, entry sessions within 2 sessions of an earlier kept event of
  ANY type -> the later one is clustered into the earlier (counted, not tested);
* contrary-event rule (`contrary-event-v1`): a new E6 event of a DIFFERENT type on the same
  security inside the holding horizon is a confound; the event study flags it and the
  backtest exits at that event's decision (no sign is assumed for any type);
* confound flags: `confound:earnings-within-1-session` (a 2.02 on the same security within
  one session of a non-earnings event), `confound:multi-type-filing` (the filing carries
  more than one E6 type), `confound:other-material-items:<codes>` (the filing carries other
  8-K items; 9.01 exhibits never count). The caller passes ALL items of the filings.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.event_clock import decision_time
from src.research_store.timeutil import NEW_YORK, ResearchCalendar, classify_session_timing, parse_utc

TYPES_VERSION = "event-types-m10-v1"
OVERLAP_RULE = "event-overlap-v1"
CONTRARY_RULE = "contrary-event-v1"
TYPE_OF_ITEM = {"2.02": "earnings", "5.02": "management", "1.01": "mna", "2.01": "mna",
                "1.03": "bankruptcy-restructuring", "2.05": "bankruptcy-restructuring", "4.02": "restatement"}
EVENT_TYPES = ("earnings", "management", "mna", "bankruptcy-restructuring", "restatement")
SUBTYPE_ITEMS = ("5.02", "1.01", "2.01")
#: Items that never flag a confound: financial statements and exhibits.
NON_MATERIAL_ITEMS = ("9.01",)
CLUSTER_SESSIONS = 2


@dataclass
class Event:
    event_id: str
    accession: str
    event_type: str
    items: List[str]
    ciks: List[str]
    acceptance_utc: str
    decision_utc: str
    timing: str
    first_session: str
    amendments: List[str] = field(default_factory=list)
    security_id: Optional[str] = None
    symbol: Optional[str] = None
    subtype: Optional[str] = None
    flags: List[str] = field(default_factory=list)
    excluded: Optional[str] = None

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def event_id(accession: str, event_type: str) -> str:
    return "ev-" + hashlib.sha256(f"{TYPES_VERSION}|{accession}|{event_type}".encode()).hexdigest()[:16]


def decision_session(acceptance_utc: str, calendar: Optional[ResearchCalendar] = None) -> Tuple[str, str, str]:
    """(decision_utc, timing, first session) of a filing: the session on which `attach_securities`
    reads universe-v2 membership (also the M10A G1 scope of the subtype documents)."""
    calendar = calendar or ResearchCalendar()
    decision = decision_time(acceptance_utc)
    _local, timing, first = classify_session_timing(parse_utc(decision), calendar)
    return decision, timing, first.isoformat()


def build_events(item_rows: Iterable[dict], calendar: Optional[ResearchCalendar] = None) -> Dict[str, object]:
    """
    Events from `AsOfViewV2.item_filings(TYPE_OF_ITEM)` rows (accession, cik, form, acceptance,
    amends_accession, amendment_link, item_code). -> {"events": [Event], "counts": {...}}.
    """
    calendar = calendar or ResearchCalendar()
    originals: Dict[str, dict] = {}
    amendments: List[dict] = []
    other_items: Dict[str, set] = {}
    for row in item_rows:
        if row["item_code"] not in TYPE_OF_ITEM:
            if row["form"] != "8-K/A" and row["item_code"] not in NON_MATERIAL_ITEMS:
                other_items.setdefault(row["accession"], set()).add(row["item_code"])
            continue
        if row["form"] == "8-K/A":
            amendments.append(row)
            continue
        entry = originals.setdefault(row["accession"], {"acceptance": row["acceptance_datetime"], "ciks": set(),
                                                        "items": set()})
        entry["ciks"].add(row["cik"])
        entry["items"].add(row["item_code"])
    counts = {"amendments_linked": 0, "amendment-unlinked": 0, "filings": len(originals)}
    amended: Dict[str, set] = {}
    for row in amendments:
        target = row.get("amends_accession")
        if target and target in originals:
            amended.setdefault(target, set()).add(row["accession"])
        else:
            counts["amendment-unlinked"] += 1
    counts["amendments_linked"] = sum(len(v) for v in amended.values())
    events: List[Event] = []
    for accession, entry in sorted(originals.items(), key=lambda kv: (kv[1]["acceptance"], kv[0])):
        types: Dict[str, List[str]] = {}
        for code in sorted(entry["items"]):
            types.setdefault(TYPE_OF_ITEM[code], []).append(code)
        decision, timing, first = decision_session(entry["acceptance"], calendar)
        for event_type, codes in sorted(types.items()):
            event = Event(event_id(accession, event_type), accession, event_type, codes, sorted(entry["ciks"]),
                          entry["acceptance"], decision, timing, first,
                          amendments=sorted(amended.get(accession, ())))
            if len(types) > 1:
                event.flags.append("confound:multi-type-filing")
            if other_items.get(accession):
                event.flags.append("confound:other-material-items:" + ",".join(sorted(other_items[accession])))
            events.append(event)
    return {"events": events, "counts": counts}


def attach_securities(events: List[Event], members_by_session: Dict[str, Dict[str, dict]]) -> None:
    """
    `members_by_session[session][cik] -> member row`, or a LIST of member rows (universe-v3 is class-aware:
    one CIK may have several member classes), on the event's first session. Sets security_id/symbol or the
    exclusion reason: `no-universe-member`; `multi-class-ambiguous` (one CIK, several member classes: excluded,
    fail closed, OWNER_QUESTIONS Q-M10A2-4); `co-registrant-ambiguous` (several CIKs, several securities).
    """
    for event in events:
        members = members_by_session.get(event.first_session, {})
        found, multi = [], False
        for cik in event.ciks:
            rows = members.get(cik)
            if rows is None:
                continue
            rows = rows if isinstance(rows, list) else [rows]
            multi = multi or len({m["security_id"] for m in rows}) > 1
            found.extend(rows)
        if not found:
            event.excluded = "no-universe-member"
        elif multi:
            event.excluded = "multi-class-ambiguous"
        elif len({m["security_id"] for m in found}) > 1:
            event.excluded = "co-registrant-ambiguous"
        else:
            event.security_id, event.symbol = found[0]["security_id"], found[0].get("symbol")


def apply_overlap(events: List[Event], *, entry_session_of, horizon_sessions: int,
                  calendar: Optional[ResearchCalendar] = None) -> Dict[str, int]:
    """
    `event-overlap-v1` over attached events (mutates flags/exclusions). `entry_session_of(event)` -> the
    entry session (variant-specific). Returns counts.
    """
    calendar = calendar or ResearchCalendar()
    counts = {"clustered": 0, "contrary": 0, "earnings-confound": 0}
    by_security: Dict[str, List[Event]] = {}
    for event in events:
        if event.excluded is None and event.security_id:
            by_security.setdefault(event.security_id, []).append(event)

    ordinals: Dict[str, int] = {}

    def ordinal(day: str) -> int:
        """Sessions from 1996-01-02 to `day` (cached; a non-session day counts as the next session)."""
        if day not in ordinals:
            known = [d for d in ordinals if d <= day]
            base = max(known) if known else "1996-01-02"
            n, cursor = (ordinals[base] if known else 0), date.fromisoformat(base)
            target = date.fromisoformat(day)
            while cursor < target:
                cursor = calendar.next_session(cursor)
                n += 1
            ordinals[day] = n
        return ordinals[day]

    def index_of(day: str, base: str) -> int:
        return ordinal(day) - ordinal(base)

    for security_events in by_security.values():
        security_events.sort(key=lambda e: (e.decision_utc, e.event_type))
        kept: List[Event] = []
        for event in security_events:
            entry = entry_session_of(event)
            prior = [k for k in kept if 0 <= index_of(entry, entry_session_of(k)) <= CLUSTER_SESSIONS]
            if prior:
                event.excluded = f"clustered-into:{prior[-1].event_id}"
                counts["clustered"] += 1
                continue
            kept.append(event)
        for event in kept:
            entry = entry_session_of(event)
            for other in security_events:
                if other is event:
                    continue
                gap = index_of(entry_session_of(other), entry)
                if other.event_type != event.event_type and other.decision_utc > event.decision_utc \
                        and 0 < gap < horizon_sessions + 1:
                    event.flags.append(f"confound:{CONTRARY_RULE}:{other.event_id}")
                    counts["contrary"] += 1
                    break
            if event.event_type != "earnings" and any(
                    o.event_type == "earnings" and abs(index_of(entry_session_of(o), entry)) <= 1
                    for o in security_events if o is not event):
                event.flags.append("confound:earnings-within-1-session")
                counts["earnings-confound"] += 1
    return counts


def contrary_exit(event: Event, later_events: Iterable[Event]) -> Optional[str]:
    """The decision time of the first later event of another type on the same security (backtest exit)."""
    for other in sorted(later_events, key=lambda e: e.decision_utc):
        if other.security_id == event.security_id and other.event_type != event.event_type \
                and other.decision_utc > event.decision_utc:
            return other.decision_utc
    return None


__all__ = ["Event", "build_events", "decision_session", "attach_securities", "apply_overlap", "contrary_exit",
           "event_id", "TYPE_OF_ITEM", "EVENT_TYPES", "SUBTYPE_ITEMS", "TYPES_VERSION", "OVERLAP_RULE",
           "CONTRARY_RULE"]
_ = NEW_YORK
