"""
src/research_store/security_master_v3.py
----------------------------------------
M10A2 WP4: `security-master-v3`, a class-aware, point-in-time security master built from per-class cover
evidence (`dei-cover-v2`). Replaces `security-master-v2`, whose v2 outputs are superseded and refused by the
v3 engines. Design: docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md §3.

SECURITIES are SEGMENTS of one listed COMMON class: `sm3:<cik10>:<class_key>:s<n>` (class keys from
`class-key-v3`; preferred, depositary, notes, warrants, rights and units never get segments). Each segment is
half-open [listed_from, listed_to) like v2 (None = before the evidence / still listed).

OPEN (`cover-listing`): the first cover (inside the evidence cutoff) that lists the class with an aligned
`dei:Security12bTitle`, unless its `NoTradingSymbolFlag` is true. A cover LISTS a class only when its line
shows a valid symbol (`symbol-validity-v1`) or a known exchange (not `OTHER`): a line with `*` / `*` or `N/A`
after a delisting shows a registered, not exchange-traded class (counted `no-valid-symbol-or-exchange`). The first segment of a class has
`listed_from = None` (listed before the evidence began); a later segment (a re-listing after a closure) starts
at the filing date of its first cover (an upper bound). A segment is knowable at its opening cover's
`knowable_at` (the acceptance when known): never earlier.

RENAMES. A new valid symbol (`symbol-validity-v1`) on a later cover of the SAME (CIK, class key) is a rename:
the segment continues; the symbol history gets a new run. Exchange changes are runs of the exchange history.
Neither ever closes a segment.

CLOSE, only these two rules (each inside `cessation-coverage-v1`):
  (a) `absent-from-cover`: a later fetched cover, inside coverage, with a COMPLETE cover state (`classes` or
      `no-12b`, and no unaligned 12(b) row) that does not list the class. Dated by a Form 25/25-NSE of the CIK
      filed between the last listing cover and this one (`form25-plus-10`, the Form 25 effective date), else
      by the absence cover's filing date (`absence-cover-upper-bound`). Knowable at the absence cover.
  (b) `item-201-301-no-cover`: an 8-K carrying item 2.01 or 3.01 filed after the last listing cover, with no
      later cover listing the class within `B_CONFIRM_DAYS` (120) and that window covered. Dated by a Form 25
      filed within [-30, +120] days of the 8-K (`form25-plus-10`), else the 8-K filing date
      (`item-8k-filed-date`). Knowable at the end of the 120-day window.
      `rule-b-chronological-v1` (M10A2 independent review F1): "the last listing cover" is the last one KNOWN when
      the window ends. Rule (b) is evaluated in filing order, before each later cover: a signal whose window ended
      before the next cover listing the class closes the segment at the end of that window, and that later cover
      opens a new segment (`relisting-cover-upper-bound`). Before, rule (b) looked only at signals after the last
      listing cover of the WHOLE evidence, so a cover filed later erased a closure already knowable (a look-ahead
      toward survivors). A consequence, counted on the sample: an issuer that files its next cover more than 120
      days after an 8-K 2.01 (an acquirer that completed an acquisition) is closed until that cover.
Forms 25, 25-NSE, 15-*, CERT* and 8-A12B are EVIDENCE ONLY: they date a closure, never cause one.

SEAL. A development build reads only evidence knowable by 2025-11-30 (the view refuses later evidence,
`evidence-seal-v1`). A segment with a closure signal (an 8-K 2.01/3.01 or a Form 25 after its last listing
cover) whose confirmation window ends after the evidence cutoff gets a `closure_unconfirmed_sealed` version,
knowable at the evidence cutoff; it stays listed (never closed by peeking at sealed evidence).

FAMILIES. `strict` (primary, stated from 2019-07, Q-M10A-5): versioned rows, each knowable when its evidence
was. `static-reference` (secondary, labelled): the FINAL row of every strict segment, read regardless of the
cutoff (a named relaxation: it uses later evidence about earlier dates). Segments for CIKs with no tagged cover
(delisted before 2019) are NOT built in either family (OWNER_QUESTIONS Q-M10A2-3).

RULES. Every row carries the rule set of its build (`evidence.rules`); a build whose rules differ from `RULES` is
SUPERSEDED (`require_current_build`) and refused by the bars, validation, universe and engine steps (builds made
before `class-key-v3` and `rule-b-chronological-v1`). DESCRIPTIVE FIELDS (review F6, recorded): `evidence` and
`company_name` of a strict row describe the segment as of the BUILD (its notes, signals, latest name), not as of the
row's `knowable_at`; no point-in-time decision reads them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.class_key import RULE_VERSION as CLASS_RULE, classify
from src.research_store.coverage import RULE_VERSION as COVERAGE_RULE, Coverage
from src.research_store.cover_v2 import ALIGNED, RULE_VERSION as COVER_RULE
from src.research_store.sec_listing import COVER_FORMS, DELISTING_FORMS, filed_date_eod
from src.research_store.symbols import RULE_VERSION as SYMBOL_RULE, check_symbol
from src.research_store.timeutil import end_of_day_utc, utc_iso

RULE_VERSION = "security-master-v3"
CLOSURE_RULE = "rule-b-chronological-v1"
FAMILIES = ("strict", "static-reference")
CLOSE_ABSENT = "absent-from-cover"
CLOSE_ITEM = "item-201-301-no-cover"
DATING_FORM25 = "form25-plus-10"
DATING_ABSENCE = "absence-cover-upper-bound"
DATING_ITEM = "item-8k-filed-date"
OPEN_BASIS = "cover-listing"
RELIST_BASIS = "relisting-cover-upper-bound"
STATUS = ("open", "closed", "closure_unconfirmed_sealed")
B_CONFIRM_DAYS = 120
FORM25_B_WINDOW = (-30, 120)
SIGNAL_ITEMS = ("2.01", "3.01")
STRICT_FAMILY_FROM = "2019-07-01"
RULES = {"master": RULE_VERSION, "cover": COVER_RULE, "class": CLASS_RULE, "symbol": SYMBOL_RULE,
         "coverage": COVERAGE_RULE, "closure": CLOSURE_RULE}


class SupersededBuild(ValueError):
    """A security-master-v3 build made under other rules than `RULES` (the message names the rules, never data)."""


def build_rules(reader, build_id: str) -> Optional[dict]:
    """The rule set recorded on a build's rows (`evidence.rules`), or None for an unknown build."""
    row = reader.conn.execute("SELECT evidence FROM rs_security_master_v3 WHERE build_id = ? ORDER BY id LIMIT 1",
                              (build_id,)).fetchone()
    if row is None:
        return None
    try:
        return (json.loads(row[0] or "{}") or {}).get("rules") or {}
    except ValueError:
        return {}


def require_current_build(reader, build_id: str) -> str:
    """Refuse (SupersededBuild) a build whose recorded rules are not the current `RULES` (version discipline)."""
    rules = build_rules(reader, build_id)
    if rules is None:
        raise SupersededBuild("no security-master-v3 rows for this build")
    if rules != RULES:
        changed = sorted(k for k in set(RULES) | set(rules or {}) if (rules or {}).get(k) != RULES.get(k))
        raise SupersededBuild("this security-master-v3 build is superseded (rules changed: " + ", ".join(
            f"{k} {(rules or {}).get(k) or 'none'} -> {RULES.get(k)}" for k in changed)
            + "); run --source security-master-v3-build again, then the steps after it")
    return build_id


def security_id(cik: str, class_key: str, segment_no: int) -> str:
    return f"sm3:{int(cik):010d}:{class_key}:s{int(segment_no)}"


def _plus(day: str, days: int) -> str:
    return (date.fromisoformat(day[:10]) + timedelta(days=days)).isoformat()


def _eod(day: str) -> str:
    return utc_iso(end_of_day_utc(date.fromisoformat(day[:10])))


# ---------------------------------------------------------------------------- cover listings
@dataclass
class CoverListing:
    """One fetched cover of one CIK, reduced to its common classes."""
    accession: str
    cik: str
    form: str
    filed_date: str
    knowable_at: str
    state: str
    complete: bool
    classes: Dict[str, dict] = field(default_factory=dict)
    other_kinds: Dict[str, int] = field(default_factory=dict)

    @property
    def absence_informative(self) -> bool:
        return self.complete and self.state in ("classes", "no-12b")


def cover_listings(rows: Iterable[dict]) -> Dict[str, List[CoverListing]]:
    """{cik: [CoverListing]} in filing order, from `rs_sec_cover_facts_v2` rows (one view)."""
    filings: Dict[str, CoverListing] = {}
    class_rows: Dict[str, List[dict]] = {}
    for row in rows:
        if row["row_kind"] == "filing":
            current = filings.get(row["accession"])
            if current is None or row["knowable_at"] < current.knowable_at:
                filings[row["accession"]] = CoverListing(row["accession"], row["cik"], row["form"], row["filed_date"],
                                                         row["knowable_at"], row["cover_state"], True)
        else:
            class_rows.setdefault(row["accession"], []).append(row)
    for accession, listing in filings.items():
        seen = set()
        for row in class_rows.get(accession, []):
            ident = (row["row_kind"], row["context_ref"], row["class_member"], row["class_title_raw"],
                     row["symbol_raw"], row["exchange_raw"])
            if ident in seen:
                continue
            seen.add(ident)
            if row["row_kind"] != "class" or row["alignment"] not in ALIGNED:
                if row["class_title_raw"]:
                    listing.complete = False   # a 12(b) class we cannot place: the cover proves no absence
                continue
            if not row["class_title_raw"]:
                continue
            kind, key, _head = classify(row["class_title_raw"])
            if kind != "common":
                listing.other_kinds[kind] = listing.other_kinds.get(kind, 0) + 1
                continue
            info = listing.classes.setdefault(key, {"titles": [], "symbols": [], "invalid": [], "exchanges": [],
                                                    "no_symbol": False})
            if row["class_title_raw"] not in info["titles"]:
                info["titles"].append(row["class_title_raw"])
            if row["no_trading_symbol_flag"] == 1:
                info["no_symbol"] = True
            if row["symbol_raw"] is not None:
                canonical, reason = check_symbol(row["symbol_raw"])
                if canonical and canonical not in info["symbols"]:
                    info["symbols"].append(canonical)
                elif reason:
                    info["invalid"].append(reason)
            if row["exchange"] and row["exchange"] not in info["exchanges"]:
                info["exchanges"].append(row["exchange"])
        for key in [k for k, v in listing.classes.items() if v["no_symbol"] and not v["symbols"]]:
            listing.classes.pop(key)  # NoTradingSymbolFlag: registered, not traded: no listing
            listing.other_kinds["no-trading-symbol"] = listing.other_kinds.get("no-trading-symbol", 0) + 1
        for key in [k for k, v in listing.classes.items()
                    if not v["symbols"] and not any(e != "OTHER" for e in v["exchanges"])]:
            # neither a valid symbol nor a known exchange (`*` / `*` after a delisting, `N/A`): the class is
            # registered, not shown as exchange-traded, so the cover does not list it (`listed-line-v1`)
            listing.classes.pop(key)
            listing.other_kinds["no-valid-symbol-or-exchange"] = \
                listing.other_kinds.get("no-valid-symbol-or-exchange", 0) + 1
    out: Dict[str, List[CoverListing]] = {}
    for listing in filings.values():
        out.setdefault(listing.cik, []).append(listing)
    for items in out.values():
        items.sort(key=lambda l: (l.filed_date, l.knowable_at, l.accession))
    return out


# ---------------------------------------------------------------------------- segments
@dataclass
class Run:
    value: str
    first: CoverListing
    last: CoverListing
    valid_from: Optional[str]
    valid_to: Optional[str] = None
    to_knowable: Optional[str] = None


@dataclass
class SegmentV3:
    cik: str
    class_key: str
    segment_no: int
    opened: CoverListing
    listed_from: Optional[str]
    open_basis: str
    last: CoverListing = None
    listings: int = 0
    symbols: List[Run] = field(default_factory=list)
    exchanges: List[Run] = field(default_factory=list)
    status: str = "open"
    listed_to: Optional[str] = None
    close_rule: Optional[str] = None
    close_dating: Optional[str] = None
    close_accession: Optional[str] = None
    close_known: Optional[str] = None
    notes: Dict[str, int] = field(default_factory=dict)
    signals: List[dict] = field(default_factory=list)
    titles: List[str] = field(default_factory=list)
    checked: set = field(default_factory=set)

    @property
    def security_id(self) -> str:
        return security_id(self.cik, self.class_key, self.segment_no)

    def note(self, name: str) -> None:
        self.notes[name] = self.notes.get(name, 0) + 1

    def observe(self, listing: CoverListing, info: dict) -> None:
        self.last = listing
        self.listings += 1
        for title in info["titles"]:
            if title not in self.titles and len(self.titles) < 5:
                self.titles.append(title)
        for reason in info["invalid"]:
            self.note(f"symbol-invalid:{reason}")
        if len(info["symbols"]) == 1:
            _advance(self.symbols, info["symbols"][0], listing, self.listed_from)
        elif len(info["symbols"]) > 1:
            self.note("symbol-ambiguous")
        else:
            self.note("symbol-missing")
        if len(info["exchanges"]) == 1:
            _advance(self.exchanges, info["exchanges"][0], listing, self.listed_from)
        elif len(info["exchanges"]) > 1:
            self.note("exchange-ambiguous")
        else:
            self.note("exchange-missing")


def _advance(runs: List[Run], value: str, listing: CoverListing, listed_from: Optional[str]) -> None:
    if runs and runs[-1].value == value:
        runs[-1].last = listing
        return
    if runs:
        runs[-1].valid_to = listing.filed_date
        runs[-1].to_knowable = listing.knowable_at
        runs.append(Run(value, listing, listing, listing.filed_date))
    else:
        runs.append(Run(value, listing, listing, listed_from))


def _form25s(events: Iterable[dict]) -> List[dict]:
    return sorted((e for e in events if e["role"] == "subject" and e["form"] in DELISTING_FORMS
                   and not e["form"].endswith("/A")), key=lambda e: (e["filed_date"], e["accession"]))


def build_cik(cik: str, listings: List[CoverListing], *, coverage: Coverage, events: Iterable[dict] = (),
              items: Iterable[dict] = (), evidence_cutoff: str, sealed_cutoff: bool) -> List[SegmentV3]:
    """The segments of one CIK from the evidence knowable at `evidence_cutoff` (store time)."""
    form25 = _form25s(events)
    segments: List[SegmentV3] = []
    open_by_key: Dict[str, SegmentV3] = {}
    count_by_key: Dict[str, int] = {}
    eight_k = sorted((i for i in items if i["form"] == "8-K" and i["item_code"] in SIGNAL_ITEMS),
                     key=lambda i: (i["filed_date"], i["accession"]))
    cutoff_day = evidence_cutoff[:10]
    for listing in listings:
        listed = set(listing.classes) if listing.state == "classes" else set()
        # rule (b) first, in filing order: a window that ended before this cover closed the segment then
        for key in sorted(open_by_key):
            seg = open_by_key[key]
            _rule_b(seg, eight_k, form25, coverage, cutoff_day, evidence_cutoff, sealed_cutoff,
                    before=listing.filed_date)
            if seg.status == "closed":
                del open_by_key[key]
        if listing.absence_informative and coverage.cover_inside(
                {"cover_state": listing.state, "filed_date": listing.filed_date}):
            for key in sorted(set(open_by_key) - listed):
                seg = open_by_key.pop(key)
                between = [f for f in form25 if seg.last.filed_date <= f["filed_date"] <= listing.filed_date]
                if between:
                    listed_to = min(between[0]["effective_date"], listing.filed_date)
                    dating = DATING_FORM25
                else:
                    listed_to, dating = listing.filed_date, DATING_ABSENCE
                _close(seg, listed_to=listed_to, rule=CLOSE_ABSENT, dating=dating, accession=listing.accession,
                       known=listing.knowable_at)
        elif open_by_key and set(open_by_key) - listed:
            for key in set(open_by_key) - listed:
                open_by_key[key].note("absent-cover-not-informative" if not listing.absence_informative
                                      else "coverage_gap:cover-outside-coverage")
        for key in sorted(listed):
            seg = open_by_key.get(key)
            if seg is None:
                count_by_key[key] = count_by_key.get(key, 0) + 1
                first = count_by_key[key] == 1
                seg = SegmentV3(cik, key, count_by_key[key], listing, None if first else listing.filed_date,
                                OPEN_BASIS if first else RELIST_BASIS)
                segments.append(seg)
                open_by_key[key] = seg
            seg.observe(listing, listing.classes[key])
    for seg in open_by_key.values():
        _rule_b(seg, eight_k, form25, coverage, cutoff_day, evidence_cutoff, sealed_cutoff)
    return segments


def _rule_b(seg: SegmentV3, eight_k: List[dict], form25: List[dict], coverage: Coverage, cutoff_day: str,
            evidence_cutoff: str, sealed_cutoff: bool, before: Optional[str] = None) -> None:
    """Rule (b) on the signals after the segment's last listing cover. With `before` (the filing date of the next
    cover, `rule-b-chronological-v1`) only the signals whose 120-day window ended before it are decided, each once;
    without it (after the last cover) every remaining signal, with the sealed-window rule."""
    after = seg.last.filed_date
    signals = [("8-K", i) for i in eight_k if i["filed_date"] > after]
    signals += [("25", f) for f in form25 if f["filed_date"] > after]
    signals.sort(key=lambda s: (s[1]["filed_date"], s[0]))
    unconfirmed_sealed = False
    for kind, signal in signals:
        day = signal["filed_date"]
        horizon = _plus(day, B_CONFIRM_DAYS)
        if before is not None and horizon >= before:
            continue                      # a cover inside the window may still list the class: decided later
        mark = (kind, signal["accession"], signal.get("item_code"))
        if mark in seg.checked:
            continue
        seg.checked.add(mark)
        seg.signals.append({"kind": kind, "accession": signal["accession"], "filed_date": day,
                            **({"item": signal["item_code"]} if kind == "8-K" else {})})
        if horizon > cutoff_day:
            unconfirmed_sealed = unconfirmed_sealed or sealed_cutoff
            seg.note("closure-window-past-cutoff")
            continue
        if kind != "8-K":
            seg.note("form25-unconfirmed")
            continue
        covered, reason = coverage.window(seg.cik, day, horizon)
        if not covered:
            seg.note(f"coverage_gap:{reason}")
            continue
        lo, hi = _plus(day, FORM25_B_WINDOW[0]), _plus(day, FORM25_B_WINDOW[1])
        near = [f for f in form25 if lo <= f["filed_date"] <= hi]
        if near:
            listed_to, dating = near[0]["effective_date"], DATING_FORM25
        else:
            listed_to, dating = day, DATING_ITEM
        listed_to = max(listed_to, _plus(after, 1))
        known = max([_eod(horizon), signal["knowable_at"]] + [f["knowable_at"] for f in near])
        _close(seg, listed_to=listed_to, rule=CLOSE_ITEM, dating=dating, accession=signal["accession"], known=known)
        return
    if unconfirmed_sealed and before is None:
        seg.status = "closure_unconfirmed_sealed"
        seg.close_known = evidence_cutoff


def _close(seg: SegmentV3, *, listed_to: str, rule: str, dating: str, accession: str, known: str) -> None:
    if seg.listed_from is not None and listed_to <= seg.listed_from:
        listed_to = _plus(seg.listed_from, 1)
    seg.status, seg.listed_to, seg.close_rule, seg.close_dating = "closed", listed_to, rule, dating
    seg.close_accession, seg.close_known = accession, known
    for runs in (seg.symbols, seg.exchanges):
        if runs:
            runs[-1].valid_to = listed_to
            runs[-1].to_knowable = known


# ---------------------------------------------------------------------------- rows
def _evidence(seg: SegmentV3) -> dict:
    return {"titles": seg.titles, "listings": seg.listings, "open_form": seg.opened.form,
            "open_filed": seg.opened.filed_date, "last_listing": seg.last.accession,
            "last_listing_filed": seg.last.filed_date, "notes": dict(sorted(seg.notes.items())),
            "signals": seg.signals[:10], "rules": RULES}


def _master_row(seg: SegmentV3, *, status: str, knowable: str, names: Dict[str, str], closed: bool) -> dict:
    return {"rule_version": RULE_VERSION, "security_id": seg.security_id, "cik": seg.cik,
            "class_key": seg.class_key, "class_kind": "common", "segment_no": seg.segment_no,
            "listed_from": seg.listed_from, "listed_to": seg.listed_to if closed else None,
            "open_basis": seg.open_basis, "open_accession": seg.opened.accession,
            "open_known_asof": seg.opened.knowable_at, "status": status,
            "close_rule": seg.close_rule if closed else None, "close_dating": seg.close_dating if closed else None,
            "close_accession": seg.close_accession if closed else None,
            "close_known_asof": seg.close_known if status != "open" else None,
            "company_name": names.get(seg.cik), "evidence": _evidence(seg), "knowable_at": knowable}


def _attribute_rows(seg: SegmentV3, attribute: str, runs: List[Run], *, final: bool) -> List[dict]:
    out = []
    for run in runs:
        base = {"security_id": seg.security_id, "attribute": attribute, "value": run.value,
                "valid_from": run.valid_from, "evidence_accession": run.first.accession,
                "rule_version": RULE_VERSION}
        if final:
            out.append({**base, "valid_to": run.valid_to, "last_seen": run.last.filed_date,
                        "knowable_at": max(run.to_knowable or run.first.knowable_at, run.last.knowable_at)})
            continue
        out.append({**base, "valid_to": None, "last_seen": run.first.filed_date, "knowable_at": run.first.knowable_at})
        if run.valid_to is not None:
            out.append({**base, "valid_to": run.valid_to, "last_seen": run.last.filed_date,
                        "knowable_at": max(run.to_knowable, run.first.knowable_at, run.last.knowable_at)})
    return out


def segment_rows(seg: SegmentV3, *, family: str, names: Dict[str, str]) -> Tuple[List[dict], List[dict]]:
    """(master rows, attribute rows) of one segment: versions in `strict`, the final row in `static-reference`."""
    if family not in FAMILIES:
        raise ValueError("family is strict or static-reference")
    if family == "static-reference":
        known = seg.close_known or seg.opened.knowable_at
        master = [_master_row(seg, status=seg.status, knowable=known, names=names, closed=seg.status == "closed")]
        attrs = _attribute_rows(seg, "symbol", seg.symbols, final=True) + \
            _attribute_rows(seg, "exchange", seg.exchanges, final=True)
        return master, attrs
    master = [_master_row(seg, status="open", knowable=seg.opened.knowable_at, names=names, closed=False)]
    if seg.status != "open":
        master.append(_master_row(seg, status=seg.status, knowable=max(seg.close_known, seg.opened.knowable_at),
                                  names=names, closed=seg.status == "closed"))
    attrs = _attribute_rows(seg, "symbol", seg.symbols, final=False) + \
        _attribute_rows(seg, "exchange", seg.exchanges, final=False)
    return master, attrs


# ---------------------------------------------------------------------------- build
def gather_v3(view) -> dict:
    """The sealed SEC evidence of one `AsOfViewV3` (refuses a cutoff past development without an unseal)."""
    covers = view.cover_facts_v2()
    index = view.sealed_filing_index()
    return {"covers": covers, "periodic": [r for r in index if r["form"] in COVER_FORMS],
            "names": _names(index), "events": view.sealed_listing_events(),
            "items": [i for i in view.sealed_item_filings(SIGNAL_ITEMS) if i["form"] == "8-K"]}


def _names(index_rows: Iterable[dict]) -> Dict[str, str]:
    names: Dict[str, Tuple[str, str]] = {}
    for row in index_rows:
        if row.get("company_name"):
            cur = names.get(row["cik"])
            if cur is None or row["filed_date"] >= cur[0]:
                names[row["cik"]] = (row["filed_date"], row["company_name"])
    return {cik: v[1] for cik, v in names.items()}


def build(evidence: dict, *, quarters_done, evidence_cutoff: str, sealed_cutoff: bool) -> dict:
    """Segments of every CIK with a tagged cover; returns {"segments", "coverage", "summary"}."""
    listings = cover_listings(evidence["covers"])
    filings = []
    for items in listings.values():
        filings.extend({"accession": l.accession, "cover_state": l.state if l.complete else "unaligned-only",
                        "row_kind": "filing"} for l in items)
    coverage = Coverage(quarters_done=quarters_done, periodic_rows=evidence["periodic"], cover_filings=filings)
    events_by: Dict[str, List[dict]] = {}
    for event in evidence["events"]:
        events_by.setdefault(event["cik"], []).append(event)
    items_by: Dict[str, List[dict]] = {}
    for item in evidence["items"]:
        items_by.setdefault(item["cik"], []).append(item)
    segments: List[SegmentV3] = []
    summary = {"ciks_with_covers": len(listings), "covers": sum(len(v) for v in listings.values()),
               "covers_incomplete": sum(1 for v in listings.values() for l in v if not l.complete),
               "other_kinds": {}}
    for cik in sorted(listings):
        for listing in listings[cik]:
            for kind, n in listing.other_kinds.items():
                summary["other_kinds"][kind] = summary["other_kinds"].get(kind, 0) + n
        segments.extend(build_cik(cik, listings[cik], coverage=coverage, events=events_by.get(cik, ()),
                                  items=items_by.get(cik, ()), evidence_cutoff=evidence_cutoff,
                                  sealed_cutoff=sealed_cutoff))
    by_status: Dict[str, int] = {}
    for seg in segments:
        label = seg.status if seg.status != "closed" else f"closed:{seg.close_rule}"
        by_status[label] = by_status.get(label, 0) + 1
    summary.update(segments=len(segments), by_status=dict(sorted(by_status.items())),
                   multi_class_ciks=sum(1 for cik in {s.cik for s in segments}
                                        if len({s.class_key for s in segments if s.cik == cik}) > 1),
                   renamed_segments=sum(1 for s in segments if len(s.symbols) > 1),
                   without_symbol=sum(1 for s in segments if not s.symbols))
    return {"segments": segments, "coverage": coverage, "summary": summary, "names": evidence["names"]}


def write_build_v3(writer, result: dict, *, build_id: str, family: str, build_cutoff: str, evidence_cutoff: str,
                   fetched_at: str, run_id=None) -> dict:
    counts = {"master_rows": 0, "attribute_rows": 0}
    for seg in result["segments"]:
        master, attrs = segment_rows(seg, family=family, names=result["names"])
        for row in master:
            counts["master_rows"] += writer.add_security_master_v3_row(
                row, build_id=build_id, family=family, build_cutoff=build_cutoff, evidence_cutoff=evidence_cutoff,
                fetched_at=fetched_at, run_id=run_id)
        for row in attrs:
            counts["attribute_rows"] += writer.add_listing_attribute_v3(row, build_id=build_id, family=family,
                                                                        fetched_at=fetched_at, run_id=run_id)
    return counts


def listed_on(rows: List[dict], day: str) -> List[dict]:
    """The segment rows covering `day` (half-open intervals)."""
    return [r for r in rows if (r["listed_from"] is None or r["listed_from"] <= day)
            and (r["listed_to"] is None or day < r["listed_to"])]


__all__ = ["RULE_VERSION", "CLOSURE_RULE", "RULES", "SupersededBuild", "build_rules", "require_current_build",
           "FAMILIES", "CLOSE_ABSENT", "CLOSE_ITEM", "B_CONFIRM_DAYS", "STRICT_FAMILY_FROM",
           "CoverListing", "SegmentV3", "cover_listings", "build_cik", "build", "gather_v3", "segment_rows",
           "write_build_v3", "security_id", "listed_on", "filed_date_eod"]
