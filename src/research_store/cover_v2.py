"""
src/research_store/cover_v2.py
------------------------------
M10A2 WP1: `dei-cover-v2`, the per-class cover parser of the SEC listing evidence (replaces `dei-cover-v1`,
whose R1 parser paired title, symbol and exchange BY POSITION and misaligned multi-class covers).
Design: docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md §2.

ALIGNMENT IS BY XBRL CONTEXT, never by position. The cover facts of one class share one context: the same
member of the class-of-stock axis (`us-gaap:StatementClassOfStockAxis`, or a filer axis whose local name
ends in `ClassOfStockAxis`). The facts read, per class:
  `dei:Security12bTitle` (exchange-registered class), `dei:Security12gTitle` (non-exchange evidence),
  `dei:TradingSymbol`, `dei:SecurityExchangeName`, `dei:NoTradingSymbolFlag`.

Groups and alignment status (stored on every row):
  `context-member`   facts whose context carries a class-of-stock member: one group per member;
  `context-default`  facts in a context WITHOUT dimensions: one group (a context holds one value per concept);
  `single-class`     a fact whose class cannot be resolved (no or unknown context, an exchange-listing axis
                     only) attached to the cover's ONLY class;
  `unaligned`        the same when the cover has more or fewer than one class, a group holding two different
                     values of one concept, or an unknown axis: evidence only, NEVER a member;
  `other-entity`     a `dei:LegalEntityAxis` member (a co-registrant's line): evidence only.

SOURCES, in order (`parse_source`): the filing's XBRL instance (`<primary>_htm.xml`, the instance the SEC
extracts from an inline-XBRL filing), then the inline-XBRL primary document (`ix:nonNumeric` with
`contextRef`, contexts from `ix:resources`). A document with a DTD or entity declaration is refused (fail
closed). Rows record CIK, accession, form, filing date, acceptance, `knowable_at` (the acceptance when L2
gave it, else the filed-date end of day), the raw title / symbol / exchange, the alignment, the source and
the parser version. Each parsed filing also gets one `filing` row with its cover state:
  `classes`        at least one aligned 12(b) class;
  `no-12b`         2019 cover-tagging facts (`COVER_TAGGING_CONCEPTS`) but no 12(b) title: no exchange-listed
                   class (pre-2019 dei facts alone are NOT enough: state `none`);
  `unaligned-only` 12(b) facts, none aligned (cannot show the absence of a class);
  `none`           no cover-tagging fact, or the document was missing or refused.
Target selection (`cover-selection-v2`, `select_targets_v2`): the `cover-selection-v1` targets (every 10-K from
2019-06-15 and the first 10-Q after each listing event of the CIK) plus, for EVERY CIK, its first 10-K or 10-Q
from 2019-06-15. v1 added that first cover only for a CIK without any listing event, so a CIK whose listing forms
all came after its covers and that filed no 10-K after 2019-06-15 (acquired in late 2019 or early 2020) had no
cover at all, and a calendar-year filer whose only events came later entered the strict family in 2020.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.sec_listing import COVER_FORMS, COVER_SINCE, archive_path, dei_exchange, select_cover_targets
from src.research_store.sec_edgar import SEC_WWW
from src.research_store.timeutil import now_utc
from src.research_store.universe import ALLOWED_EXCHANGES

RULE_VERSION = "dei-cover-v2"
SOURCE_INSTANCE = "xbrl-instance"
SOURCE_IXBRL = "ixbrl-primary"
SOURCE_NONE = "none"
ALIGNED = ("context-member", "context-default", "single-class")
ALIGNMENTS = ALIGNED + ("unaligned", "other-entity")
COVER_STATES = ("classes", "no-12b", "unaligned-only", "none")
#: dei concept (local name) -> field
CONCEPTS = {"Security12bTitle": "title_12b", "Security12gTitle": "title_12g", "TradingSymbol": "symbol",
            "SecurityExchangeName": "exchange", "NoTradingSymbolFlag": "no_symbol_flag"}
#: dei concepts introduced by the 2019 cover-page tagging rule (phased in from 2019-06-15 to 2021-06-15 by filer
#: size). Only a document carrying one of them can show that NO class is 12(b)-registered (state `no-12b`): the
#: older dei facts (DocumentType, EntityRegistrantName, ...) appear in every XBRL filing since 2009-2011 and say
#: nothing about the cover's securities table.
COVER_TAGGING_CONCEPTS = ("EntityFileNumber", "EntityTaxIdentificationNumber", "EntityIncorporationStateCountryCode",
                          "EntityAddressAddressLine1", "EntityAddressCityOrTown", "LocalPhoneNumber",
                          "EntityInteractiveDataCurrent", "EntityShellCompany", "Security12gTitle",
                          "NoTradingSymbolFlag")
DEI_NAMESPACE_PREFIX = "http://xbrl.sec.gov/dei/"
EXCHANGE_AXIS = "EntityListingsExchangeAxis"
LEGAL_ENTITY_AXIS = "LegalEntityAxis"
INSTANCE_ATTEMPTS_5XX = 1


class CoverParseError(ValueError):
    """The document cannot be parsed safely (the message never holds document text)."""


# ---------------------------------------------------------------------------- facts and contexts
def _plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def _local(qname: str) -> str:
    return (qname or "").split("}")[-1].split(":")[-1]


_DTD = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)", re.I)


def _refuse_dtd(text) -> None:
    """Fail closed before any XML parse: a DOCTYPE or ENTITY declaration anywhere in the document is refused, so
    no entity can be declared or expanded (billion-laughs) and none can be external (XXE; expat in Python 3.12
    does not fetch external entities either). The stdlib parser is used on that basis (no new dependency)."""
    sample = text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text)
    if _DTD.search(sample):
        raise CoverParseError("a DTD or entity declaration is refused")


def instance_facts(text: str) -> Tuple[Dict[str, List[Tuple[str, str]]], List[dict], bool]:
    """(contexts, facts, has_cover_tags) of an XBRL instance. contexts: id -> [(dimension, member)]."""
    _refuse_dtd(text)
    try:
        root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    except ET.ParseError:
        raise CoverParseError("the instance is not well-formed XML") from None
    contexts: Dict[str, List[Tuple[str, str]]] = {}
    facts: List[dict] = []
    has_doc = False
    for child in root:
        tag = child.tag if isinstance(child.tag, str) else ""
        if _local(tag) == "context" and "xbrl.org/2003/instance" in tag:
            dims = []
            for member in child.iter():
                mtag = member.tag if isinstance(member.tag, str) else ""
                if _local(mtag) == "explicitMember":
                    dims.append((member.get("dimension") or "", (member.text or "").strip()))
                elif _local(mtag) == "typedMember":
                    dims.append((member.get("dimension") or "", "typed"))
            contexts[child.get("id") or ""] = dims
            continue
        namespace = tag[1:].split("}")[0] if tag.startswith("{") else ""
        if not namespace.startswith(DEI_NAMESPACE_PREFIX):
            continue
        name = _local(tag)
        if name in COVER_TAGGING_CONCEPTS:
            has_doc = True
        if name in CONCEPTS:
            facts.append({"field": CONCEPTS[name], "context": child.get("contextRef"),
                          "value": re.sub(r"\s+", " ", "".join(child.itertext())).strip(), "format": None})
    return contexts, facts, has_doc


_IX_CONTEXT = re.compile(r"<(?:[\w-]+:)?context\b([^>]*)>(.*?)</(?:[\w-]+:)?context\s*>", re.I | re.S)
_IX_MEMBER = re.compile(r"<(?:[\w-]+:)?(explicitMember|typedMember)\b([^>]*)>(.*?)</(?:[\w-]+:)?\1\s*>", re.I | re.S)
_IX_FACT = re.compile(r"<([\w-]+):nonNumeric\b([^>]*)>(.*?)</\1:nonNumeric\s*>", re.I | re.S)
_IX_FACT_EMPTY = re.compile(r"<([\w-]+):nonNumeric\b([^>]*)/>", re.I | re.S)
_ATTR = re.compile(r'([\w:.-]+)\s*=\s*"([^"]*)"')


def ixbrl_facts(text: str) -> Tuple[Dict[str, List[Tuple[str, str]]], List[dict], bool]:
    """(contexts, facts, has_cover_tags) of an inline-XBRL document (dei facts only)."""
    _refuse_dtd(text)
    contexts: Dict[str, List[Tuple[str, str]]] = {}
    for attrs_text, inner in _IX_CONTEXT.findall(text):
        attrs = {k.lower(): v for k, v in _ATTR.findall(attrs_text)}
        dims = []
        for kind, mattrs_text, minner in _IX_MEMBER.findall(inner):
            mattrs = {k.lower(): v for k, v in _ATTR.findall(mattrs_text)}
            dims.append((mattrs.get("dimension", ""), _plain(minner) if kind.lower() == "explicitmember" else "typed"))
        contexts[attrs.get("id", "")] = dims
    facts: List[dict] = []
    has_doc = False
    found = [(a, i) for _p, a, i in _IX_FACT.findall(text)] + [(a, "") for _p, a in _IX_FACT_EMPTY.findall(text)]
    for attrs_text, inner in found:
        attrs = {k.lower(): v for k, v in _ATTR.findall(attrs_text)}
        name = attrs.get("name", "")
        prefix, _, local = name.partition(":")
        if prefix.lower() != "dei":
            continue
        if local in COVER_TAGGING_CONCEPTS:
            has_doc = True
        if local in CONCEPTS:
            facts.append({"field": CONCEPTS[local], "context": attrs.get("contextref"), "value": _plain(inner),
                          "format": attrs.get("format")})
    return contexts, facts, has_doc


# ---------------------------------------------------------------------------- grouping
def _flag(value: Optional[str], fmt: Optional[str]) -> Optional[int]:
    text = (value or "").strip().lower()
    fmt = (fmt or "").lower()
    if "fixed-true" in fmt or text in ("true", "1", "yes", "x", "☒"):
        return 1
    if "fixed-false" in fmt or text in ("false", "0", "no", "☐"):
        return 0
    return None


def _group_of(dims: Optional[List[Tuple[str, str]]]) -> Tuple[str, Optional[str]]:
    """(group kind, member) of a context: `default`, `member`, `exchange-only`, `other-entity`, `unresolved`."""
    if dims is None:
        return "unresolved", None
    if not dims:
        return "default", None
    for dim, member in dims:
        if _local(dim) == LEGAL_ENTITY_AXIS:
            return "other-entity", member
    for dim, member in dims:
        if _local(dim).endswith("ClassOfStockAxis"):
            return "member", member
    if all(_local(dim) == EXCHANGE_AXIS for dim, _m in dims):
        return "exchange-only", None
    return "unresolved", None


#: `dei:SecurityExchangeName` display names beyond the v1 map (sec_listing.dei_exchange, unchanged): the inline
#: document shows the exchange's name, the instance its dei code. Tiers and the legal suffixes map to the exchange.
_EXCHANGE_NAMES_V2 = {
    "NASDAQ GLOBAL SELECT MARKET": "NASDAQ", "THE NASDAQ GLOBAL SELECT MARKET": "NASDAQ",
    "NASDAQ GLOBAL MARKET": "NASDAQ", "THE NASDAQ GLOBAL MARKET": "NASDAQ", "NASDAQ CAPITAL MARKET": "NASDAQ",
    "THE NASDAQ CAPITAL MARKET": "NASDAQ", "NASDAQ STOCK EXCHANGE": "NASDAQ", "THE NASDAQ STOCK EXCHANGE": "NASDAQ",
    "THE NEW YORK STOCK EXCHANGE": "NYSE", "NEW YORK STOCK EXCHANGE (NYSE)": "NYSE", "NYSE AMERICAN STOCK EXCHANGE": "AMEX",
    "NYSE AMERICAN EXCHANGE": "AMEX", "NYSE MKT": "AMEX", "NYSEAMERICAN": "AMEX",
}


def exchange_code(value: Optional[str]) -> Optional[str]:
    """The exchange code of one raw `dei:SecurityExchangeName` (v1 map first, then the v2 display names)."""
    code = dei_exchange(value)
    if code != "OTHER":
        return code
    key = re.sub(r"[.,]", "", (value or "").upper())
    key = re.sub(r"\b(LLC|INC|LTD|LIMITED|CORPORATION|CORP)\b", "", key)
    key = re.sub(r"\s+", " ", key).strip()
    return _EXCHANGE_NAMES_V2.get(key, "OTHER")


def _exchange_code(values: List[str]) -> Optional[str]:
    codes = []
    for value in values:
        code = exchange_code(value)
        if code and code not in codes:
            codes.append(code)
    allowed = [c for c in codes if c in ALLOWED_EXCHANGES]
    if len(allowed) == 1:
        return allowed[0]
    if len(allowed) > 1:
        return "MULTI"
    return codes[0] if codes else None


def _row(group: dict, alignment: str) -> dict:
    exchanges = group.get("exchange", [])
    return {"row_kind": "unaligned" if alignment in ("unaligned", "other-entity") else "class",
            "context_ref": group.get("context"), "class_member": group.get("member"), "alignment": alignment,
            "class_title_raw": _one(group.get("title_12b")), "class_12g_title_raw": _one(group.get("title_12g")),
            "symbol_raw": _one(group.get("symbol")),
            "exchange_raw": " | ".join(exchanges) if exchanges else None,
            "exchange": _exchange_code(exchanges), "no_trading_symbol_flag": group.get("no_symbol_flag")}


def _one(values) -> Optional[str]:
    if not values:
        return None
    return values[0]


def align(contexts: Dict[str, List[Tuple[str, str]]], facts: List[dict], has_doc: bool) -> Tuple[List[dict], dict]:
    """(rows, summary) of one cover. Rows are `class` (aligned) or `unaligned` rows; summary holds the state."""
    groups: Dict[str, dict] = {}
    loose: List[dict] = []
    other: List[dict] = []
    for fact in facts:
        kind, member = _group_of(contexts.get(fact["context"]) if fact["context"] in contexts else None)
        if kind in ("default", "member"):
            key = "default" if kind == "default" else f"member:{member}"
            group = groups.setdefault(key, {"context": fact["context"], "member": member, "kind": kind,
                                            "conflict": False})
            _put(group, fact)
        elif kind == "other-entity":
            other.append({**fact, "member": member})
        else:
            loose.append({**fact, "loose_kind": kind})
    classes = {k: g for k, g in groups.items() if g.get("title_12b") or g.get("symbol") or g.get("title_12g")}
    rows: List[dict] = []
    single = len(classes) == 1 or (not classes and loose and _consistent(loose))
    if single and loose:
        key = next(iter(classes)) if classes else "loose"
        target = classes.get(key) or {"context": None, "member": None, "kind": "loose", "conflict": False}
        for fact in loose:
            if fact["field"] == "exchange":
                target.setdefault("exchange", [])
                if fact["value"] and fact["value"] not in target["exchange"]:
                    target["exchange"].append(fact["value"])
            elif not target.get(fact["field"]):
                _put(target, fact)
            elif fact["field"] != "no_symbol_flag" and fact["value"] not in target[fact["field"]]:
                target["conflict"] = True
        if not classes:
            classes = {"loose": target}
        target["attached"] = True
        loose = []
    for key, group in sorted(classes.items()):
        if group.get("conflict"):
            rows.append(_row(group, "unaligned"))
            continue
        alignment = {"default": "context-default", "member": "context-member"}.get(group["kind"], "single-class")
        if group.get("attached") and group["kind"] == "loose":
            alignment = "single-class"
        rows.append(_row(group, alignment))
    for fact in loose:
        rows.append(_row(_put({"context": fact["context"], "member": None}, fact), "unaligned"))
    for fact in other:
        rows.append(_row(_put({"context": fact["context"], "member": fact["member"]}, fact), "other-entity"))
    aligned_12b = [r for r in rows if r["row_kind"] == "class" and r["class_title_raw"]]
    any_12b = any(f["field"] == "title_12b" and f["value"] for f in facts)
    if aligned_12b:
        state = "classes"
    elif any_12b:
        state = "unaligned-only"
    elif has_doc:
        state = "no-12b"
    else:
        state = "none"
    summary = {"cover_state": state, "classes": sum(1 for r in rows if r["row_kind"] == "class"),
               "unaligned": sum(1 for r in rows if r["row_kind"] == "unaligned"), "facts": len(facts),
               "has_cover_tags": bool(has_doc)}
    return rows, summary


def _put(group: dict, fact: dict) -> dict:
    field, value = fact["field"], fact["value"]
    if field == "no_symbol_flag":
        flag = _flag(value, fact.get("format"))
        if flag is not None:
            if group.get("no_symbol_flag") not in (None, flag):
                group["conflict"] = True
            group["no_symbol_flag"] = flag
        return group
    if not value:
        return group
    values = group.setdefault(field, [])
    if value not in values:
        if values and field != "exchange":
            group["conflict"] = True
        values.append(value)
    return group


def _consistent(loose: List[dict]) -> bool:
    """True when the loose facts hold at most one distinct value per concept (one class)."""
    seen: Dict[str, set] = {}
    for fact in loose:
        if fact["field"] in ("exchange", "no_symbol_flag") or not fact["value"]:
            continue
        seen.setdefault(fact["field"], set()).add(fact["value"])
    return bool(seen) and all(len(v) == 1 for v in seen.values())


def parse_instance(text: str) -> Tuple[List[dict], dict]:
    return align(*instance_facts(text))


def parse_ixbrl(text: str) -> Tuple[List[dict], dict]:
    return align(*ixbrl_facts(text))


# ---------------------------------------------------------------------------- fetching (L3 v2)
def instance_name(primary_document: Optional[str]) -> Optional[str]:
    """`<primary>_htm.xml`: the instance the SEC extracts from an inline-XBRL primary document."""
    if not primary_document or "/" in primary_document or "\\" in primary_document:
        return None
    base, dot, ext = primary_document.rpartition(".")
    if not dot or ext.lower() not in ("htm", "html"):
        return None
    return f"{base}_{ext.lower()}.xml"


SELECTION_RULE = "cover-selection-v2"


def select_targets_v2(index_rows: List[dict], listing_events: List[dict]) -> List[dict]:
    """`cover-selection-v2` targets (module text), with the exact acceptance of each filing (None when only L1
    gave it)."""
    targets = select_cover_targets(index_rows, listing_events)
    chosen = {t["accession"] for t in targets}
    best: Dict[str, dict] = {}
    for row in index_rows:
        if row["form"] not in COVER_FORMS or row["filed_date"] < COVER_SINCE:
            continue
        current = best.get(row["accession"])
        if current is None or (row.get("acceptance_datetime") and not current.get("acceptance_datetime")):
            best[row["accession"]] = row
    first: Dict[str, dict] = {}
    for row in sorted(best.values(), key=lambda r: (r["filed_date"], r["accession"])):
        first.setdefault(row["cik"], row)
    for row in first.values():
        if row["accession"] not in chosen:
            targets.append({"cik": row["cik"], "accession": row["accession"], "form": row["form"],
                            "primary_document": row.get("primary_document"), "knowable_at": row["knowable_at"],
                            "filed_date": row["filed_date"]})
    targets.sort(key=lambda r: (r["filed_date"], r["accession"]))
    acceptance = {}
    for row in index_rows:
        if row.get("acceptance_datetime"):
            acceptance[row["accession"]] = row["acceptance_datetime"]
    return [{**t, "acceptance_datetime": acceptance.get(t["accession"])} for t in targets]


_FETCH_COUNTS = ("requests", "instance_404", "instance_5xx", "instance_refused", "refused")


def fetch_cover_v2(client, target: dict) -> dict:
    """The requests and the parse of one filing, with no store access (M10A3: a `sec-fetch-parallel-v1` worker may
    run it ahead of the writer). The instance first (one 5xx back-off), then the inline-XBRL primary document.
    A primary document still failing with a 5xx returns `failed` (the writer counts it and writes no row)."""
    from src.research_store.http import ServerErrorStop
    out = {key: 0 for key in _FETCH_COUNTS}
    primary = target.get("primary_document")
    inst = instance_name(primary)
    rows, summary, source = None, None, SOURCE_NONE
    if inst:
        out["requests"] += 1
        try:
            resp = client._get(SEC_WWW + archive_path(target["cik"], target["accession"], inst),
                               attempts_5xx=INSTANCE_ATTEMPTS_5XX)
            if resp.status == 404:
                out["instance_404"] += 1
            else:
                rows, summary = parse_instance(resp.text())
                source = SOURCE_INSTANCE
        except ServerErrorStop:
            out["instance_5xx"] += 1
        except CoverParseError:
            out["instance_refused"] += 1
    if rows is None:
        out["requests"] += 1
        try:
            resp = client._get(SEC_WWW + archive_path(target["cik"], target["accession"], primary))
        except ServerErrorStop as stop:
            out.update(failed=stop)
            return out
        if resp.status == 404:
            rows, summary = [], {"cover_state": "none", "classes": 0, "unaligned": 0, "facts": 0,
                                 "has_cover_tags": False}
        else:
            try:
                rows, summary = parse_ixbrl(resp.text())
                source = SOURCE_IXBRL
            except CoverParseError:
                out["refused"] += 1
                rows, summary = [], {"cover_state": "none", "classes": 0, "unaligned": 0, "facts": 0,
                                     "has_cover_tags": False, "refused": True}
    out.update(failed=None, rows=rows, summary=summary, source=source)
    return out


def ingest_cover_facts_v2(client, writer, *, targets: Iterable[dict], run_id: str,
                          fetched_at: Optional[str] = None) -> dict:
    """The instance first (one 5xx back-off), then the inline-XBRL primary document. A filing without a primary
    document name (no L2 row) is skipped and counted; a document still failing with a 5xx is retried by a later
    run (no row written, `server-error-skip-v1`).

    M10A3: `fetch_cover_v2` runs through the client's fetcher (inline when serial; ahead of this loop with
    `sec-fetch-parallel-v1`); the results arrive in target order, so the counts, the 5xx rule, the writes and the
    checkpoints are the serial ones. Each filing is written whole (`writer.unit`)."""
    from src.research_store.http import ServerFailureCounter
    from src.research_store.sec_parallel import fetcher_of
    counts = {"filings": 0, "already_stored": 0, "requests": 0, SOURCE_INSTANCE: 0, SOURCE_IXBRL: 0,
              "no_cover": 0, "class_rows": 0, "unaligned_rows": 0, "no_primary_document": 0,
              "instance_404": 0, "instance_5xx": 0, "instance_refused": 0, "failed_5xx": 0, "refused": 0}
    failures = ServerFailureCounter()
    units = ((t, bool(t.get("primary_document")) and not writer.has_cover_facts_v2(t["accession"]))
             for t in targets)                          # read in this (the writer) thread
    with fetcher_of(client).ordered(units, lambda target: fetch_cover_v2(client, target)) as fetched:
        for target, got in fetched:
            if writer.has_cover_facts_v2(target["accession"]):
                counts["already_stored"] += 1
                continue
            if not target.get("primary_document"):
                counts["no_primary_document"] += 1
                continue
            counts["filings"] += 1
            if got is None:     # defensive (review R7): not reached (`has_cover_facts_v2` never turns back to False);
                # a target repeated within the look-ahead is fetched twice instead (one extra request, design note §6)
                got = fetcher_of(client).call(lambda: fetch_cover_v2(client, target))
            for key in _FETCH_COUNTS:
                counts[key] += got[key]
            if got["failed"] is not None:
                counts["failed_5xx"] += 1
                failures.failed(got["failed"])
                continue
            failures.ok()
            rows, summary, source = got["rows"], got["summary"], got["source"]
            stamp = fetched_at or now_utc()
            counts[source if source != SOURCE_NONE else "no_cover"] += 1
            with writer.unit():
                write_cover(writer, target, rows, summary, source=source, fetched_at=stamp, run_id=run_id)
            counts["class_rows"] += sum(1 for r in rows if r["row_kind"] == "class")
            counts["unaligned_rows"] += sum(1 for r in rows if r["row_kind"] == "unaligned")
            if counts["filings"] % 200 == 0:
                writer.checkpoint(source="sec-cover-v2", scope_key="cover-v2", state="in-progress", run_id=run_id,
                                  cursor=target["accession"], counts=counts)
    writer.checkpoint(source="sec-cover-v2", scope_key="cover-v2", state="done", run_id=run_id, counts=counts)
    return counts


def write_cover(writer, target: dict, rows: List[dict], summary: dict, *, source: str, fetched_at: str,
                run_id=None) -> int:
    """One `filing` row with the cover state, then the class and unaligned rows of one filing."""
    base = dict(cik=target["cik"], accession=target["accession"], form=target["form"],
                filed_date=target["filed_date"], acceptance_datetime=target.get("acceptance_datetime"),
                knowable_at=target["knowable_at"], cover_state=summary["cover_state"], parse_source=source,
                fetched_at=fetched_at, run_id=run_id)
    written = int(writer.add_cover_fact_v2(row_kind="filing", **base))
    for row in rows:
        written += int(writer.add_cover_fact_v2(**base, **{k: row[k] for k in (
            "row_kind", "context_ref", "class_member", "alignment", "class_title_raw", "class_12g_title_raw",
            "symbol_raw", "exchange_raw", "exchange", "no_trading_symbol_flag")}))
    return written


__all__ = ["RULE_VERSION", "ALIGNED", "ALIGNMENTS", "COVER_STATES", "CONCEPTS", "CoverParseError", "align",
           "instance_facts", "ixbrl_facts", "COVER_TAGGING_CONCEPTS", "SELECTION_RULE", "parse_instance", "parse_ixbrl", "instance_name", "select_targets_v2",
           "ingest_cover_facts_v2", "fetch_cover_v2", "write_cover", "exchange_code", "SOURCE_INSTANCE", "SOURCE_IXBRL", "SOURCE_NONE"]
