"""
src/research_store/security_master.py
-------------------------------------
M10A A2: `security-master-v2`, a point-in-time security master built from SEC listing
evidence (replaces `sec-current-ticker-v1`). Design: docs/quanonic/research/SECURITY_MASTER_V2_DESIGN.md.

Securities are `sm2:<cik10>:<class_key>`. A security has listing SEGMENTS, half-open
[listed_from, listed_to): listed on day d when listed_from <= d < listed_to (None = unknown
start before the evidence window / still listed).

Rules (each a version label):
* `start-cluster-v1`: an 8-A12B and a CERT* of the same CIK within 30 days are one listing
  start; the exchange comes from the CERT*. The start is knowable when its LAST member is.
* `delisting-corroborated-v1`: a Form 25/25-NSE closes a segment on its effective date only
  when corroborated by a 15-12B/15-12G/15-15D filed within [-30, +120] days of the Form 25,
  an 8-K item 3.01 within [-90, +10] days, or trading cessation (no v2 bar in the 5 sessions
  from the effective date, bars present before). Uncorroborated Form 25s (often notes or
  preferred classes) are kept as evidence and close nothing. Cessation is read only where the
  bars could show trading: the 5 sessions must end on or before `sessions_until` (default: the
  last development day, 2025-11-30; the seal hides later bars, so their absence proves nothing).
* `exchange-move-v1`: a new start on ANOTHER exchange while listed closes the segment on the
  new start date and opens the next one (same security); a Form 25 of the old exchange within
  [-60, +60] days of the move is consumed by it.
* `class-key-v1`: `primary`, unless the dei cover facts show several common-stock classes on
  an allowed exchange: then one security per class title (the CIK's segments are shared,
  flagged `multi-class-shared-interval`).
* `link-confidence-v1`: `sec-tagged` (dei TradingSymbol, knowable at acceptance), `vendor-asof`
  (a candidate symbol whose vendor `asof` bars fit the SEC segment, A3), `name-match` (vendor
  name equals the SEC conformed name, unvalidated), `unresolved`.

MODES. `strict`: every row is knowable when its evidence was (versioned rows: the open, the
exchange or type becoming known, the close); only `sec-tagged` links. `static-reference`
(a NAMED RELAXATION): the final state of every segment, knowable at the build time, read
through the reader's static paths; vendor reference data (asset master type/exchange, asof
links) is allowed. Prices are never part of the master.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.holdout import DEV_END
from src.research_store.timeutil import NEW_YORK, ResearchCalendar, parse_utc, utc_iso
from src.research_store.universe import ALLOWED_EXCHANGES, classify_name

RULE_VERSION = "security-master-v2"
START_RULE = "start-cluster-v1"
CORROBORATION_RULE = "delisting-corroborated-v1"
MOVE_RULE = "exchange-move-v1"
CLASS_RULE = "class-key-v1"
LINK_RULE = "link-confidence-v1"
MODES = ("strict", "static-reference")
CONFIDENCE = ("sec-tagged", "vendor-asof", "name-match", "unresolved")
DEFAULT_ALLOWED_CONFIDENCE = ("sec-tagged", "vendor-asof")
START_CLUSTER_DAYS = 30
TERMINATION_WINDOW = (-30, 120)
NOTICE_WINDOW = (-90, 10)
MOVE_WINDOW_DAYS = 60
CESSATION_SESSIONS = 5


def security_id(cik: str, class_key: str = "primary") -> str:
    return f"sm2:{cik.zfill(10)}:{class_key}"


def _d(text: str) -> date:
    return date.fromisoformat(text[:10])


def _local_date(store_time: str) -> str:
    return parse_utc(store_time).astimezone(NEW_YORK).date().isoformat()


def _days(a: str, b: str) -> int:
    return (_d(b) - _d(a)).days


def class_slug(title: Optional[str]) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    text = re.sub(r"-?par-value.*$", "", text)
    return text[:48] or "primary"


_NAME_DROP = re.compile(r"\b(THE|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LLC|LP|L P|NV|SA|AG|"
                        r"HOLDINGS?|GROUP|CLASS [A-C]|COMMON STOCK|COMMON SHARES|ORDINARY SHARES|NEW|DEL|DE)\b")


def normalize_name(name: Optional[str]) -> str:
    upper = re.sub(r"/[A-Z]{2}/?$", "", (name or "").upper().strip())   # SEC state suffix, e.g. /DE/
    upper = re.sub(r"[^A-Z0-9 ]+", " ", upper)
    return re.sub(r"\s+", " ", _NAME_DROP.sub(" ", upper)).strip()


# ---------------------------------------------------------------------------- evidence
@dataclass
class Evidence:
    cik: str
    events: List[dict] = field(default_factory=list)     # rs_listing_events (best-dated per accession)
    notices: List[dict] = field(default_factory=list)    # 8-K item 3.01: accession, filed_date, knowable_at
    covers: List[dict] = field(default_factory=list)     # rs_sec_cover_facts
    names: List[Tuple[str, str]] = field(default_factory=list)  # (filed_date, conformed name)


def best_dated(rows: Iterable[dict]) -> List[dict]:
    """One row per (accession, cik, role): the exact-acceptance version when present, else the earliest."""
    best: Dict[tuple, dict] = {}
    for row in rows:
        key = (row["accession"], row["cik"], row["role"])
        cur = best.get(key)
        rank = (0 if row.get("acceptance_datetime") else 1, row["knowable_at"])
        if cur is None or rank < (0 if cur.get("acceptance_datetime") else 1, cur["knowable_at"]):
            best[key] = row
    return list(best.values())


def group_evidence(listing_events: Iterable[dict], notices: Iterable[dict] = (), covers: Iterable[dict] = (),
                   names: Iterable[Tuple[str, str, str]] = ()) -> Dict[str, Evidence]:
    out: Dict[str, Evidence] = {}

    def get(cik):
        return out.setdefault(cik, Evidence(cik))
    for row in best_dated(listing_events):
        if row["role"] == "subject":
            get(row["cik"]).events.append(row)
        elif row["exchange"] is None:
            continue
    for row in notices:
        get(row["cik"]).notices.append(row)
    for row in covers:
        get(row["cik"]).covers.append(row)
    for cik, filed, name in names:
        if cik in out:
            out[cik].names.append((filed, name))
    return out


# ---------------------------------------------------------------------------- segments
@dataclass
class Segment:
    listed_from: Optional[str]
    start_basis: str
    start_knowable: str
    exchange: Optional[str]
    exchange_basis: str
    exchange_knowable: str
    listed_to: Optional[str] = None
    end_basis: Optional[str] = None
    end_knowable: Optional[str] = None
    notes: List[str] = field(default_factory=list)
    accessions: List[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return self.listed_from or f"pre:{self.accessions[0] if self.accessions else 'evidence'}"


def _start_clusters(events: List[dict]) -> List[dict]:
    starts = sorted((e for e in events if e["event_kind"] in ("listing-start", "listing-certification")
                     and not e["form"].endswith("/A")), key=lambda e: (e["effective_date"], e["accession"]))
    clusters: List[List[dict]] = []
    for event in starts:
        if clusters and _days(clusters[-1][0]["effective_date"], event["effective_date"]) <= START_CLUSTER_DAYS:
            clusters[-1].append(event)
        else:
            clusters.append([event])
    out = []
    for members in clusters:
        certs = [m for m in members if m["event_kind"] == "listing-certification" and m.get("exchange")]
        exchange = certs[-1]["exchange"] if certs else None
        out.append({"date": min(m["effective_date"] for m in members),
                    "knowable": max(m["knowable_at"] for m in members),
                    "exchange": exchange, "exchange_basis": certs[-1]["exchange_basis"] if certs else "unknown",
                    "basis": START_RULE + ":" + "+".join(sorted({m["form"].split("/")[0] for m in members})),
                    "accessions": [m["accession"] for m in members]})
    return out


def _cessation_knowable(effective: str, sessions: Optional[List[str]], calendar: ResearchCalendar,
                        lag_seconds: int, sessions_until: Optional[str] = None) -> Optional[str]:
    """
    Knowable time of `no bar in the 5 sessions from the effective date` (bars present before it).
    None when the 5 sessions end after `sessions_until` (default the last development day): bars
    after it are not visible to the build, so their absence is no evidence (Part B, F-B1 sample).
    """
    if not sessions:
        return None
    until = sessions_until or DEV_END.isoformat()
    if not any(s < effective for s in sessions):
        return None
    day = _d(effective)
    if not calendar.is_session(day):
        day = calendar.next_session(day)
    window = [day]
    while len(window) < CESSATION_SESSIONS:
        window.append(calendar.next_session(window[-1]))
    if window[-1].isoformat() > until:
        return None
    held = set(sessions)
    if any(d.isoformat() in held for d in window):
        return None
    return utc_iso(calendar.close_utc(window[-1]) + timedelta(seconds=lag_seconds))


def _corroboration(delisting: dict, evidence: Evidence, sessions: Optional[List[str]], calendar: ResearchCalendar,
                   lag_seconds: int, sessions_until: Optional[str] = None) -> Optional[Tuple[str, str]]:
    """(basis, knowable_at) of the earliest-knowable corroboration of a Form 25, or None."""
    filed = delisting["filed_date"]
    found: List[Tuple[str, str]] = []
    for event in evidence.events:
        if event["event_kind"] == "registration-termination" and not event["form"].endswith("/A"):
            if TERMINATION_WINDOW[0] <= _days(filed, event["filed_date"]) <= TERMINATION_WINDOW[1]:
                found.append((max(event["knowable_at"], delisting["knowable_at"]),
                              f"{CORROBORATION_RULE}:{event['form']}"))
    for notice in evidence.notices:
        if NOTICE_WINDOW[0] <= _days(filed, notice["filed_date"]) <= NOTICE_WINDOW[1]:
            found.append((max(notice["knowable_at"], delisting["knowable_at"]), f"{CORROBORATION_RULE}:8-K-3.01"))
    ceased = _cessation_knowable(delisting["effective_date"], sessions, calendar, lag_seconds, sessions_until)
    if ceased:
        found.append((max(ceased, delisting["knowable_at"]), f"{CORROBORATION_RULE}:trading-cessation"))
    if not found:
        return None
    knowable, basis = min(found)
    return basis, knowable


def build_segments(evidence: Evidence, *, sessions: Optional[List[str]] = None,
                   calendar: Optional[ResearchCalendar] = None, lag_seconds: int = 0,
                   sessions_until: Optional[str] = None) -> Tuple[List[Segment], dict]:
    """The listing segments of one CIK from its SEC evidence (and optional v2 bar sessions)."""
    calendar = calendar or ResearchCalendar()
    notes = {"uncorroborated_delistings": 0, "consumed_by_move": 0, "additional_starts": 0}
    timeline: List[Tuple[str, int, dict]] = []
    for cluster in _start_clusters(evidence.events):
        timeline.append((cluster["date"], 0, {"kind": "start", **cluster}))
    for event in evidence.events:
        if event["event_kind"] == "delisting" and not event["form"].endswith("/A"):
            timeline.append((event["effective_date"], 1, {"kind": "end", "event": event}))
    timeline.sort(key=lambda t: (t[0], t[1], t[2].get("accessions", [t[2].get("event", {}).get("accession", "")])[0]))
    segments: List[Segment] = []
    current: Optional[Segment] = None
    last_move: Optional[str] = None
    for day, _order, item in timeline:
        if item["kind"] == "start":
            if current is None:
                current = Segment(day, item["basis"], item["knowable"], item["exchange"], item["exchange_basis"],
                                  item["knowable"], accessions=list(item["accessions"]))
                segments.append(current)
            elif item["exchange"] and current.exchange and item["exchange"] != current.exchange:
                current.listed_to, current.end_basis, current.end_knowable = day, MOVE_RULE, item["knowable"]
                current = Segment(day, f"{MOVE_RULE}:{item['basis']}", item["knowable"], item["exchange"],
                                  item["exchange_basis"], item["knowable"], accessions=list(item["accessions"]))
                segments.append(current)
                last_move = day
            else:
                notes["additional_starts"] += 1
                if current.exchange is None and item["exchange"]:
                    current.exchange, current.exchange_basis = item["exchange"], item["exchange_basis"]
                    current.exchange_knowable = item["knowable"]
            continue
        event = item["event"]
        if last_move and abs(_days(last_move, event["effective_date"])) <= MOVE_WINDOW_DAYS \
                and (event.get("exchange") is None or current is None or event.get("exchange") != current.exchange):
            notes["consumed_by_move"] += 1
            continue
        corroborated = _corroboration(event, evidence, sessions, calendar, lag_seconds, sessions_until)
        if corroborated is None:
            notes["uncorroborated_delistings"] += 1
            continue
        basis, knowable = corroborated
        if current is None:  # listed before the evidence window (never tagged): the delisting proves it
            exchange = event.get("exchange")
            segment = Segment(None, "listed-before-evidence", knowable, exchange,
                              event.get("exchange_basis") or "unknown", knowable, listed_to=event["effective_date"],
                              end_basis=basis, end_knowable=knowable, accessions=[event["accession"]])
            segments.append(segment)
        else:
            current.listed_to, current.end_basis, current.end_knowable = event["effective_date"], basis, knowable
            current.accessions.append(event["accession"])
            if current.exchange is None and event.get("exchange"):
                current.exchange, current.exchange_basis = event["exchange"], event["exchange_basis"]
                current.exchange_knowable = knowable
            current = None
    return segments, notes


# ---------------------------------------------------------------------------- classes, types, covers
def cover_classes(covers: List[dict]) -> Dict[str, List[dict]]:
    """class_key -> cover facts. One common-stock class on an allowed exchange -> `primary`."""
    usable = [c for c in covers if c.get("parse_source") != "none" and (c.get("trading_symbol") or c.get("class_title"))]
    commons = {}
    for fact in usable:
        kind, _basis = classify_name(fact.get("trading_symbol") or "", fact.get("class_title"))
        if kind == "common_stock" and fact.get("exchange") in ALLOWED_EXCHANGES:
            commons.setdefault(class_slug(fact.get("class_title")), []).append(fact)
    if len(commons) <= 1:
        facts = next(iter(commons.values()), [])
        return {"primary": facts}
    return commons


def _first_cover_dei(covers: List[dict]) -> Optional[dict]:
    allowed = [c for c in covers if c.get("exchange") and c.get("parse_source") != "none"]
    return min(allowed, key=lambda c: c["knowable_at"]) if allowed else None


# ---------------------------------------------------------------------------- build
@dataclass
class VendorReference:
    """STATIC reference data (static-reference mode only)."""
    assets: List[dict] = field(default_factory=list)              # symbol, name, exchange, security_type
    current_tickers: Dict[str, List[str]] = field(default_factory=dict)  # cik -> symbols (SEC current)
    merger_actions: List[dict] = field(default_factory=list)       # acquiree symbol, effective_date
    asof_links: Dict[Tuple[str, str], dict] = field(default_factory=dict)  # (security_id, symbol) -> validation


def _row(sid, cik, class_key, seg: Segment, *, exchange, exchange_basis, security_type, type_basis, knowable,
         listed_to, end_basis, company, evidence) -> dict:
    return {"rule_version": RULE_VERSION, "security_id": sid, "cik": cik, "class_key": class_key,
            "listed_from": seg.listed_from, "listed_to": listed_to, "start_basis": seg.start_basis,
            "end_basis": end_basis, "exchange": exchange, "exchange_basis": exchange_basis,
            "security_type": security_type, "type_basis": type_basis, "company_name": company,
            "knowable_at": knowable, "evidence": evidence}


def build(evidence_by_cik: Dict[str, Evidence], *, mode: str, build_time: str,
          sessions_by_security: Optional[Dict[str, List[str]]] = None, vendor: Optional[VendorReference] = None,
          calendar: Optional[ResearchCalendar] = None, lag_seconds: int = 0,
          sessions_until: Optional[str] = None) -> Tuple[List[dict], List[dict], dict]:
    """(master_rows, link_rows, counts). Strict rows are versioned by knowable time; static rows are final."""
    if mode not in MODES:
        raise ValueError("mode is strict or static-reference")
    if mode == "strict" and vendor is not None:
        raise ValueError("strict mode takes no vendor reference data")
    calendar = calendar or ResearchCalendar()
    sessions_by_security = sessions_by_security or {}
    master: List[dict] = []
    links: List[dict] = []
    counts = {"ciks": 0, "securities": 0, "segments": 0, "uncorroborated_delistings": 0, "consumed_by_move": 0,
              "multi_class_ciks": 0, "dei_only_ciks": 0}
    for cik in sorted(evidence_by_cik):
        ev = evidence_by_cik[cik]
        counts["ciks"] += 1
        classes = cover_classes(ev.covers)
        if len(classes) > 1:
            counts["multi_class_ciks"] += 1
        company = sorted(ev.names)[-1][1] if ev.names else None
        for class_key, facts in sorted(classes.items()):
            sid = security_id(cik, class_key)
            segments, notes = build_segments(ev, sessions=sessions_by_security.get(sid), calendar=calendar,
                                             lag_seconds=lag_seconds, sessions_until=sessions_until)
            counts["uncorroborated_delistings"] += notes["uncorroborated_delistings"]
            counts["consumed_by_move"] += notes["consumed_by_move"]
            first_dei = _first_cover_dei(facts or ev.covers)
            if not segments and first_dei and first_dei["exchange"] in ALLOWED_EXCHANGES:
                counts["dei_only_ciks"] += 1   # listed before the evidence window, evidenced by its cover
                segments = [Segment(None, "dei-cover-pre-evidence", first_dei["knowable_at"], first_dei["exchange"],
                                    "dei-cover-v1", first_dei["knowable_at"], accessions=[first_dei["accession"]])]
            if not segments:
                continue
            counts["securities"] += 1
            shared = ["multi-class-shared-interval"] if len(classes) > 1 else []
            for seg in segments:
                counts["segments"] += 1
                master.extend(_segment_rows(sid, cik, class_key, seg, facts, mode, build_time, company, shared,
                                            vendor))
            links.extend(_links(sid, cik, segments, facts, mode, build_time, vendor, ev))
    return master, links, counts


def _type_from(facts: List[dict]) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """(type, basis, knowable_at) from the earliest cover fact with a class title."""
    titled = sorted((f for f in facts if f.get("class_title")), key=lambda f: f["knowable_at"])
    if not titled:
        return None, None, None
    kind, basis = classify_name(titled[0].get("trading_symbol") or "", titled[0]["class_title"])
    return kind, f"dei-class-title:{basis}", titled[0]["knowable_at"]


def _segment_rows(sid, cik, class_key, seg: Segment, facts, mode, build_time, company, shared, vendor) -> List[dict]:
    evidence = {"segment": seg.key, "accessions": seg.accessions, "flags": shared}
    sec_type, sec_type_basis, type_known = _type_from(facts)
    dei = [f for f in facts if f.get("exchange") and (seg.listed_to is None or _local_date(f["knowable_at"]) < seg.listed_to)
           and (seg.listed_from is None or _local_date(f["knowable_at"]) >= seg.listed_from)]
    dei_first = min(dei, key=lambda f: f["knowable_at"]) if dei else None
    if mode == "static-reference":
        exchange, basis = seg.exchange, seg.exchange_basis
        if exchange is None and dei_first:
            exchange, basis = dei_first["exchange"], "dei-cover-v1"
        stype, tbasis = (sec_type, sec_type_basis) if sec_type else ("uncertain", "no-sec-class-title")
        if vendor is not None and (exchange is None or stype == "uncertain"):
            asset = _vendor_asset(sid, vendor)
            if asset:
                if exchange is None and asset.get("exchange"):
                    exchange, basis = asset["exchange"], "vendor-asset-static"
                if stype == "uncertain" and asset.get("security_type"):
                    stype, tbasis = asset["security_type"], "vendor-asset-static:" + (asset.get("type_basis") or "")
        return [_row(sid, cik, class_key, seg, exchange=exchange, exchange_basis=basis, security_type=stype,
                     type_basis=tbasis, knowable=build_time, listed_to=seg.listed_to, end_basis=seg.end_basis,
                     company=company, evidence=evidence)]
    # strict: versions at each change point (open, exchange known, type known, close)
    points = {seg.start_knowable, seg.exchange_knowable if seg.exchange else seg.start_knowable}
    if dei_first:
        points.add(max(dei_first["knowable_at"], seg.start_knowable))
    if type_known:
        points.add(max(type_known, seg.start_knowable))
    if seg.end_knowable:
        points.add(seg.end_knowable)
    rows = []
    for moment in sorted(points):
        exchange, basis = (seg.exchange, seg.exchange_basis) if seg.exchange and seg.exchange_knowable <= moment \
            else (None, "unknown")
        if exchange is None and dei_first and dei_first["knowable_at"] <= moment:
            exchange, basis = dei_first["exchange"], "dei-cover-v1"
        if type_known and type_known <= moment:
            stype, tbasis = sec_type, sec_type_basis
        else:
            stype, tbasis = "uncertain", "no-sec-class-title-yet"
        closed = seg.end_knowable is not None and seg.end_knowable <= moment
        rows.append(_row(sid, cik, class_key, seg, exchange=exchange, exchange_basis=basis, security_type=stype,
                         type_basis=tbasis, knowable=moment, listed_to=seg.listed_to if closed else None,
                         end_basis=seg.end_basis if closed else None, company=company, evidence=evidence))
    return rows


def _vendor_asset(sid: str, vendor: VendorReference) -> Optional[dict]:
    symbols = [sym for (s, sym), v in vendor.asof_links.items() if s == sid and v.get("ok")]
    for asset in vendor.assets:
        if asset.get("symbol") in symbols:
            return asset
    return None


def _links(sid, cik, segments: List[Segment], facts, mode, build_time, vendor: Optional[VendorReference],
           ev: Evidence) -> List[dict]:
    out: List[dict] = []
    tagged = sorted((f for f in facts if f.get("trading_symbol") and f.get("parse_source") != "none"),
                    key=lambda f: f["knowable_at"])
    runs: List[dict] = []
    for fact in tagged:
        day = _local_date(fact["knowable_at"])
        if runs and runs[-1]["symbol"] == fact["trading_symbol"]:
            continue
        if runs:
            runs[-1]["valid_to"], runs[-1]["closed_knowable"] = day, fact["knowable_at"]
        runs.append({"symbol": fact["trading_symbol"], "valid_from": day, "valid_to": None,
                     "knowable": fact["knowable_at"], "closed_knowable": None, "accession": fact["accession"]})
    last_end = max((s.listed_to for s in segments if s.listed_to), default=None)
    still_listed = any(s.listed_to is None for s in segments)
    for run in runs:
        base = {"security_id": sid, "symbol": run["symbol"], "valid_from": run["valid_from"],
                "asof_date": None, "link_source": "sec-dei", "confidence": "sec-tagged", "rule_version": LINK_RULE,
                "evidence": {"accession": run["accession"]}}
        end = run["valid_to"] or (None if still_listed else last_end)
        if mode == "static-reference":
            out.append({**base, "valid_to": end, "knowable_at": build_time})
        else:
            out.append({**base, "valid_to": None, "knowable_at": run["knowable"]})
            if run["closed_knowable"]:
                out.append({**base, "valid_to": run["valid_to"], "knowable_at": run["closed_knowable"]})
    if mode == "static-reference" and vendor is not None:
        for (s, symbol), check in sorted(vendor.asof_links.items()):
            if s != sid:
                continue
            if check.get("ok"):
                out.append({"security_id": sid, "symbol": symbol, "valid_from": check.get("first"),
                            "valid_to": check.get("last_exclusive"), "asof_date": check.get("asof"),
                            "link_source": check.get("candidate_source", "vendor-asof"), "confidence": "vendor-asof",
                            "rule_version": LINK_RULE, "evidence": {"checks": check.get("checks", [])},
                            "knowable_at": build_time})
        if not any(l["security_id"] == sid for l in out):
            candidates = name_candidates(cik, ev, vendor)
            if len(candidates) == 1:
                out.append({"security_id": sid, "symbol": candidates[0], "valid_from": None, "valid_to": None,
                            "asof_date": None, "link_source": "vendor-name", "confidence": "name-match",
                            "rule_version": LINK_RULE, "evidence": {"rule": "normalized-name-equality"},
                            "knowable_at": build_time})
    if not any(l["security_id"] == sid for l in out):
        out.append({"security_id": sid, "symbol": "", "valid_from": None, "valid_to": None, "asof_date": None,
                    "link_source": "none", "confidence": "unresolved", "rule_version": LINK_RULE,
                    "evidence": {"candidates": len(name_candidates(cik, ev, vendor)) if vendor else 0},
                    "knowable_at": build_time if mode == "static-reference" else
                    min(s.start_knowable for s in segments)})
    return out


def name_candidates(cik: str, ev: Evidence, vendor: Optional[VendorReference]) -> List[str]:
    if vendor is None or not ev.names:
        return []
    names = {normalize_name(n) for _d_, n in ev.names} - {""}
    return sorted({a["symbol"] for a in vendor.assets if normalize_name(a.get("name")) in names})


def link_candidates(master_rows: List[dict], evidence_by_cik: Dict[str, Evidence], vendor: VendorReference,
                    today: str) -> List[dict]:
    """
    Candidate (security, symbol, asof date) pairs to validate with vendor `asof` bars (A3):
    SEC current tickers of a still-listed security, merger acquiree symbols whose effective date is
    within 10 days of a corroborated delisting, and unique name matches. asof = the last listed day.
    """
    out = []
    seen = set()
    by_sid: Dict[str, List[dict]] = {}
    for row in master_rows:
        by_sid.setdefault(row["security_id"], []).append(row)
    for sid, rows in sorted(by_sid.items()):
        cik = rows[0]["cik"]
        ends = sorted({r["listed_to"] for r in rows if r.get("listed_to")})
        open_now = any(r.get("listed_to") is None for r in rows)
        asof_open = today
        pairs = []
        if open_now:
            pairs += [(s, asof_open, "sec-current") for s in vendor.current_tickers.get(cik, [])]
        for end in ends:
            last_day = (_d(end) - timedelta(days=1)).isoformat()
            for action in vendor.merger_actions:
                symbol = action.get("acquiree_symbol") or action.get("symbol")
                if symbol and abs(_days(end, action["effective_date"])) <= 10:
                    pairs.append((symbol, last_day, "vendor-action-date-match"))
        names = name_candidates(cik, evidence_by_cik.get(cik, Evidence(cik)), vendor)
        if len(names) == 1:
            pairs.append((names[0], ends[-1] if ends and not open_now else asof_open, "vendor-name"))
        for symbol, asof, source in pairs:
            if (sid, symbol) not in seen:
                seen.add((sid, symbol))
                out.append({"security_id": sid, "symbol": symbol, "asof_date": asof, "candidate_source": source})
    return out


def gather_evidence(view) -> Dict[str, Evidence]:
    """The SEC evidence knowable by the view's cutoff (an `AsOfViewV2`): listing events, 8-K item 3.01
    notices (M09 data), cover facts and conformed names. Strict builds use a view at the build cutoff."""
    names = [(r["cik"], r["filed_date"], r["company_name"]) for r in view.filing_index() if r.get("company_name")]
    notices = [{"cik": r["cik"], "accession": r["accession"], "filed_date": r["filed_date"],
                "knowable_at": r["knowable_at"]} for r in view.item_filings(["3.01"]) if r["form"] == "8-K"]
    return group_evidence(view.listing_events(), notices, view.cover_facts(), names)


def listed_on(rows: List[dict], day: str) -> List[dict]:
    """The segment rows covering `day` (half-open intervals)."""
    return [r for r in rows if (r["listed_from"] is None or r["listed_from"] <= day)
            and (r["listed_to"] is None or day < r["listed_to"])]


def write_build(writer, master_rows: List[dict], link_rows: List[dict], *, build_id: str, mode: str,
                build_cutoff: str, fetched_at: str, run_id=None) -> dict:
    counts = {"master_rows": 0, "link_rows": 0}
    for row in master_rows:
        counts["master_rows"] += writer.add_security_master_row(row, build_id=build_id, build_mode=mode,
                                                                build_cutoff=build_cutoff, fetched_at=fetched_at,
                                                                run_id=run_id)
    for row in link_rows:
        counts["link_rows"] += writer.add_ticker_interval(row, build_id=build_id, fetched_at=fetched_at, run_id=run_id)
    return counts


__all__ = ["build", "build_segments", "group_evidence", "best_dated", "Evidence", "VendorReference", "Segment",
           "security_id", "cover_classes", "link_candidates", "listed_on", "write_build", "normalize_name",
           "MODES", "CONFIDENCE", "DEFAULT_ALLOWED_CONFIDENCE", "RULE_VERSION", "LINK_RULE"]
