"""
src/research_store/subtypes.py
------------------------------
M10A A5: `subtype-rules-v1` — text subtypes for items 5.02 and 1.01/2.01 ONLY (E6).

The primary document of the 8-K is fetched (`sec-subtype-docs`), reduced to plain text in
memory, the item's section is located, the rules below are matched, and ONLY the extracted
fields, the matched rule ids and the document's SHA-256 are stored (`rs_filing_documents` has
no text column). Nothing matched -> `unclassified`. The rules are deliberately simple and
documented; their precision is measured on the Part B sample before any use.

5.02 (priority order): ceo-departure, cfo-departure, ceo-appointment, cfo-appointment,
director-change, compensation-only, unclassified.
1.01/2.01: merger-target (the filer is merged into an acquirer: "Merger Sub ... merge with and
into the Company"), merger-acquirer ("Merger Sub ... wholly owned subsidiary of the Company"),
acquisition-completed (2.01 "completion of the acquisition"), disposition-completed (2.01
"completion of the (sale|disposition)"), credit-agreement (1.01 credit or loan agreement),
other-agreement (1.01, none of the above), unclassified.
"""

from __future__ import annotations

import hashlib
import html
import re
from typing import Dict, List, Optional, Tuple

RULE_VERSION = "subtype-rules-v1"

_TAG = re.compile(r"<[^>]+>")
_SCRIPT = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.I | re.S)
_ITEM_HEAD = re.compile(r"item\s*(\d\.\d{2})", re.I)

_CEO = r"(chief executive officer|\bceo\b|president and chief executive)"
_CFO = r"(chief financial officer|\bcfo\b|principal financial officer)"
_DEPART = r"(resign|retire|terminat|step(ped|s)? down|depart|separat|will not stand for re-?election)"
_APPOINT = r"(appoint|named|elected|promot|will (serve|become)|hired)"
_RULES_502: Tuple[Tuple[str, str, str], ...] = (
    ("502-ceo-departure", "ceo-departure", rf"{_CEO}.{{0,160}}{_DEPART}|{_DEPART}.{{0,160}}{_CEO}"),
    ("502-cfo-departure", "cfo-departure", rf"{_CFO}.{{0,160}}{_DEPART}|{_DEPART}.{{0,160}}{_CFO}"),
    ("502-ceo-appointment", "ceo-appointment", rf"{_APPOINT}.{{0,160}}{_CEO}|{_CEO}.{{0,80}}{_APPOINT}"),
    ("502-cfo-appointment", "cfo-appointment", rf"{_APPOINT}.{{0,160}}{_CFO}|{_CFO}.{{0,80}}{_APPOINT}"),
    ("502-director", "director-change", r"(board of directors|\bdirector\b).{0,160}" + f"({_DEPART[1:-1]}|{_APPOINT[1:-1]})"),
    ("502-compensation", "compensation-only", r"(compensation|bonus|equity award|employment agreement|severance)"),
)
_RULES_MNA: Tuple[Tuple[str, str, str], ...] = (
    ("mna-target", "merger-target", r"merger sub.{0,200}merge with and into the company"),
    ("mna-acquirer", "merger-acquirer", r"merger sub.{0,120}(a )?wholly[- ]owned subsidiary of the company"),
    ("mna-completed-acquisition", "acquisition-completed", r"complet\w* (of )?(the|its) acquisition"),
    ("mna-completed-disposition", "disposition-completed", r"complet\w* (of )?(the|its) (sale|disposition|divestiture)"),
    ("mna-credit", "credit-agreement", r"(credit agreement|loan agreement|credit facility|indenture|note purchase)"),
)
_CASH_PER_SHARE = re.compile(r"\$\s?(\d{1,4}(?:\.\d{1,4})?)\s+per share,?\s+in cash", re.I)
_INTERIM = re.compile(r"\binterim\b", re.I)


def plain_text(document: str) -> str:
    text = _TAG.sub(" ", _SCRIPT.sub(" ", document))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def item_section(text: str, item_code: str) -> str:
    """The text from the item's heading to the next item heading (the whole text if no heading)."""
    heads = [(m.start(), m.group(1)) for m in _ITEM_HEAD.finditer(text)]
    starts = [pos for pos, code in heads if code == item_code]
    if not starts:
        return text
    start = starts[-1] if len(starts) > 1 and starts[0] < 400 else starts[0]  # skip a table-of-contents hit
    after = [pos for pos, code in heads if pos > start and code != item_code]
    return text[start:after[0]] if after else text[start:]


def classify(document: str, item_code: str) -> Dict[str, object]:
    """-> {subtype, matched_rules, fields, document_sha256}. No text is returned."""
    digest = hashlib.sha256(document.encode("utf-8", "replace")).hexdigest()
    section = item_section(plain_text(document), item_code).lower()
    rules = _RULES_502 if item_code == "5.02" else _RULES_MNA
    matched = [rule_id for rule_id, _subtype, rx in rules if re.search(rx, section)]
    subtype = next((s for rid, s, _rx in rules if rid in matched), None)
    if subtype is None:
        subtype = "other-agreement" if item_code == "1.01" else "unclassified"
    fields: Dict[str, object] = {"item": item_code, "section_chars": len(section)}
    if item_code == "5.02":
        fields["interim"] = bool(_INTERIM.search(section))
    else:
        cash = _CASH_PER_SHARE.search(section)
        fields["cash_per_share"] = float(cash.group(1)) if cash else None
    return {"subtype": subtype, "matched_rules": matched, "fields": fields, "document_sha256": digest}


_FAILED = object()


def ingest_subtype_documents(client, writer, *, targets: List[dict], run_id: str,
                             fetched_at: Optional[str] = None) -> dict:
    """
    `targets`: cik, accession, item_code, primary_document (from the L2 index; None -> the complete
    submission text file), knowable_at (the 8-K acceptance). One request per filing; resumable.
    """
    from src.research_store.http import ServerErrorStop, ServerFailureCounter
    from src.research_store.sec_edgar import SEC_WWW
    from src.research_store.sec_listing import archive_path
    from src.research_store.timeutil import now_utc
    counts = {"filings": 0, "already_stored": 0, "requests": 0, "missing": 0, "classified": 0, "unclassified": 0,
              "failed_5xx": 0}
    cache: Dict[str, Optional[str]] = {}
    failures = ServerFailureCounter()      # `server-error-skip-v1` (see sec_listing.ingest_cover_facts)
    for target in targets:
        if writer.has_filing_document(target["accession"], target["item_code"], RULE_VERSION):
            counts["already_stored"] += 1
            continue
        counts["filings"] += 1
        if target["accession"] not in cache:
            name = target.get("primary_document") or f"{target['accession']}.txt"
            path = archive_path(target["cik"], target["accession"], name) if target.get("primary_document") else \
                f"/Archives/edgar/data/{int(target['cik'])}/{name}"
            counts["requests"] += 1
            try:
                resp = client._get(SEC_WWW + path)
            except ServerErrorStop as stop:
                cache = {target["accession"]: _FAILED}
                failures.failed(stop)
            else:
                failures.ok()
                cache = {target["accession"]: None if resp.status == 404 else resp.text()}
        document = cache[target["accession"]]
        if document is _FAILED:
            counts["failed_5xx"] += 1         # no fact: a later run retries it
            continue
        if document is None:
            counts["missing"] += 1
            continue
        result = classify(document, target["item_code"])
        counts["unclassified" if result["subtype"] == "unclassified" else "classified"] += 1
        writer.add_filing_document(accession=target["accession"], cik=target["cik"], item_code=target["item_code"],
                                   rule_version=RULE_VERSION, subtype=result["subtype"], fields=result["fields"],
                                   matched_rules=result["matched_rules"], knowable_at=target["knowable_at"],
                                   fetched_at=fetched_at or now_utc(),
                                   document_name=target.get("primary_document"),
                                   document_sha256=result["document_sha256"], run_id=run_id)
        if counts["filings"] % 200 == 0:
            writer.checkpoint(source="sec-subtype-docs", scope_key="subtypes", state="in-progress", run_id=run_id,
                              cursor=target["accession"], counts=counts)
    writer.checkpoint(source="sec-subtype-docs", scope_key="subtypes", state="done", run_id=run_id, counts=counts)
    return counts


__all__ = ["classify", "plain_text", "item_section", "ingest_subtype_documents", "RULE_VERSION"]
