"""
src/research_store/sec_listing.py
---------------------------------
M10A A2: the SEC listing evidence of `security-master-v2`. Design, endpoints and request
counts: docs/quanonic/research/SECURITY_MASTER_V2_DESIGN.md.

Phases (each resumable, checkpointed, capped by the caller's RequestBudget):

* L1 `sec-listing-index`  one `master.idx` per quarter -> `rs_sec_filing_index` rows for the
  listing forms and 10-K/10-Q, and `rs_listing_events` (knowable at the END of the filing
  date, US/Eastern: `sec-filed-date-eod-v1`, conservative until the exact acceptance is read).
* L2 `sec-listing-submissions`  `submissions/CIK##########.json` per candidate CIK ->
  the same filings with the EXACT acceptance (`sec-acceptance`), the primary document
  and the file number. The reader keeps the earliest-knowable version per accession.
* L3 `sec-cover`  the cover page (`R1.htm`, falling back to the inline-XBRL primary
  document) of selected 10-K/10-Q filings from 2019-06-15 -> dei `Security12bTitle`,
  `TradingSymbol`, `SecurityExchangeName` per class (`dei-cover-v1`). Facts only.

Form roles (`listing-forms-v1`):
  8-A12B            listing-start (registration of a class on an exchange)
  CERT*             listing-certification by the exchange (CERTNYS/CERTNAS/CERTAMX/...; NOT VERIFIED
                    against an official list: checked on the Part B sample)
  25-NSE            delisting filed by the exchange; 25 = the issuer's voluntary delisting
  15-12B/15-12G/15-15D  registration termination (corroborates a delisting)
  `/A` amendments are stored and never open or close an interval.
Effective dates (`listing-effective-v1`): 8-A12B, CERT* and 15-* on the filing date;
Form 25/25-NSE on the filing date + 10 days (17 CFR 240.12d2-2(d); NOT VERIFIED here,
checked on the sample).
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from src.research_store.sec_edgar import (SEC_DATA, SEC_WWW, IndexEntry, SecFormatError, norm_cik,
                                          parse_master_index, quarter_index_path)
from src.research_store.timeutil import end_of_day_utc, now_utc, parse_date, utc_iso, vendor_time_to_store

FORMS_RULE = "listing-forms-v1"
EFFECTIVE_RULE = "listing-effective-v1"
KNOWABLE_FILED_EOD = "sec-filed-date-eod-v1"
KNOWABLE_ACCEPTANCE = "sec-acceptance"
EXCHANGE_FILER_RULE = "exchange-filer-name-v1"
COVER_RULE = "dei-cover-v1"
COVER_SELECTION_RULE = "cover-selection-v1"
COVER_SINCE = "2019-06-15"   # dei cover tagging (inline XBRL cover page) phase-in; NOT VERIFIED per filer size
FORM25_DELAY_DAYS = 10

LISTING_START_FORMS = ("8-A12B", "8-A12B/A")
#: Exchange certification forms -> exchange code (NOT VERIFIED; unknown CERT* forms map to None).
CERT_FORMS = {"CERTNYS": "NYSE", "CERTNAS": "NASDAQ", "CERTAMX": "AMEX", "CERTARCA": "ARCA",
              "CERTPAC": "ARCA", "CERTBATS": "BATS", "CERTCBO": "CBOE", "CERTBSE": "OTHER", "CERTCSE": "OTHER",
              "CERTPHLX": "OTHER", "CERTCHX": "OTHER", "CERTIEX": "OTHER"}
DELISTING_FORMS = ("25-NSE", "25-NSE/A", "25", "25/A")
TERMINATION_FORMS = ("15-12B", "15-12B/A", "15-12G", "15-12G/A", "15-15D", "15-15D/A")
COVER_FORMS = ("10-K", "10-Q")
LISTING_FORMS = LISTING_START_FORMS + tuple(CERT_FORMS) + DELISTING_FORMS + TERMINATION_FORMS
INDEX_FORMS = LISTING_FORMS + COVER_FORMS

#: Exchange filers recognised by name on a 25-NSE (`exchange-filer-name-v1`).
_EXCHANGE_FILERS = (
    (re.compile(r"NASDAQ STOCK MARKET|^NASDAQ\b"), "NASDAQ"),
    (re.compile(r"NYSE AMERICAN|NYSE MKT|AMERICAN STOCK EXCHANGE|NYSE ALTERNEXT"), "AMEX"),
    (re.compile(r"NYSE ARCA|ARCHIPELAGO|PACIFIC EXCHANGE"), "ARCA"),
    (re.compile(r"NEW YORK STOCK EXCHANGE|^NYSE\b"), "NYSE"),
    (re.compile(r"CBOE BZX|BATS (GLOBAL|EXCHANGE)|BATS BZX"), "BATS"),
    (re.compile(r"CBOE|CHICAGO (STOCK|BOARD)|BOSTON STOCK|PHILADELPHIA STOCK|NASDAQ OMX (BX|PHLX)|"
                r"INVESTORS EXCHANGE"), "OTHER"),
)
#: dei `SecurityExchangeName` values (and their rendered labels) -> exchange code (NOT VERIFIED list).
_DEI_EXCHANGES = {
    "NYSE": "NYSE", "NEW YORK STOCK EXCHANGE": "NYSE",
    "NASDAQ": "NASDAQ", "THE NASDAQ STOCK MARKET": "NASDAQ", "NASDAQ STOCK MARKET": "NASDAQ",
    "NYSEAMER": "AMEX", "NYSE AMERICAN": "AMEX", "NYSEMKT": "AMEX", "NYSE MKT": "AMEX",
    "NYSEARCA": "ARCA", "NYSE ARCA": "ARCA",
    "BZX": "BATS", "CBOE BZX": "BATS", "CBOEBZX": "BATS",
}


def exchange_filer(name: Optional[str]) -> Optional[str]:
    upper = (name or "").upper().strip()
    for rx, code in _EXCHANGE_FILERS:
        if rx.search(upper):
            return code
    return None


def dei_exchange(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    key = re.sub(r"\s+", " ", value.upper().replace(",", "").replace(" LLC", "").replace(" INC.", "")
                 .replace(" INC", "")).strip()
    return _DEI_EXCHANGES.get(key, "OTHER")


def filed_date_eod(filed_date: str) -> str:
    return utc_iso(end_of_day_utc(parse_date(filed_date)))


def effective_date(form: str, filed: str) -> str:
    base = form.split("/")[0]
    if base in ("25", "25-NSE"):
        return (parse_date(filed) + timedelta(days=FORM25_DELAY_DAYS)).isoformat()
    return filed


def event_kind(form: str) -> Optional[str]:
    base = form.split("/")[0]
    if base == "8-A12B":
        return "listing-start"
    if base in CERT_FORMS:
        return "listing-certification"
    if base in ("25", "25-NSE"):
        return "delisting"
    if base in ("15-12B", "15-12G", "15-15D"):
        return "registration-termination"
    return None


def classify_group(entries: List[IndexEntry]) -> List[dict]:
    """
    The listing events of ONE accession (the master index lists a filing once per entity).
    On a 25-NSE or CERT*, an entity recognised as an exchange is the `exchange` role and
    names the exchange; the others are the `subject` (the issuer).
    """
    if not entries:
        return []
    form = entries[0].form
    kind = event_kind(form)
    if kind is None:
        return []
    filers = {e.cik: exchange_filer(e.company) for e in entries}
    exchange, basis = None, None
    base = form.split("/")[0]
    if base in CERT_FORMS:
        exchange, basis = CERT_FORMS[base], f"{FORMS_RULE}:cert-form"
    elif base == "25-NSE":
        named = sorted({code for code in filers.values() if code})
        if len(named) == 1:
            exchange, basis = named[0], EXCHANGE_FILER_RULE
    out = []
    for entry in entries:
        role = "exchange" if (filers[entry.cik] and len(entries) > 1 and kind in ("delisting", "listing-certification")) \
            else "subject"
        out.append({"cik": entry.cik, "accession": entry.accession, "form": form, "event_kind": kind, "role": role,
                    "exchange": exchange, "exchange_basis": basis, "filed_date": entry.date_filed,
                    "effective_date": effective_date(form, entry.date_filed), "company_name": entry.company})
    return out


# ---------------------------------------------------------------------------- L1: quarter index
def ingest_listing_quarter(client, writer, *, year: int, quarter: int, run_id: str,
                           cik_filter: Optional[set] = None, fetched_at: Optional[str] = None,
                           cover_since: str = COVER_SINCE) -> dict:
    """One `master.idx` (ONE request) -> filing-index rows and listing events. Resumable per quarter."""
    scope = f"listing:{year}Q{quarter}"
    counts = {"index_rows": 0, "listing_events": 0, "cover_candidates": 0, "requests": 0}
    latest = writer.latest_checkpoint("sec-listing-index", scope)
    if latest and latest["state"] == "done":
        return {"skipped": "quarter already done", **counts}
    writer.checkpoint(source="sec-listing-index", scope_key=scope, state="in-progress", run_id=run_id, counts=counts)
    resp = client._get(SEC_WWW + quarter_index_path(year, quarter))
    counts["requests"] = 1
    entries = [] if resp.status == 404 else parse_master_index(resp.text(), INDEX_FORMS)
    if cik_filter is not None:
        wanted = {norm_cik(c) for c in cik_filter}
        entries = [e for e in entries if e.cik in wanted]
    stamp = fetched_at or now_utc()
    groups: Dict[str, List[IndexEntry]] = {}
    for entry in entries:
        if entry.form in COVER_FORMS and entry.date_filed < cover_since:
            continue
        groups.setdefault(entry.accession, []).append(entry)
    for accession, group in sorted(groups.items()):
        for entry in group:
            knowable = filed_date_eod(entry.date_filed)
            if writer.add_filing_index_row(cik=entry.cik, accession=accession, form=entry.form,
                                           filed_date=entry.date_filed, knowable_at=knowable,
                                           knowable_basis=KNOWABLE_FILED_EOD, fetched_at=stamp,
                                           company_name=entry.company, run_id=run_id,
                                           source="sec-master-index"):
                counts["index_rows"] += 1
                counts["cover_candidates"] += entry.form in COVER_FORMS
        for event in classify_group(group):
            if writer.add_listing_event(knowable_at=filed_date_eod(event["filed_date"]),
                                        knowable_basis=KNOWABLE_FILED_EOD, effective_rule=EFFECTIVE_RULE,
                                        fetched_at=stamp, run_id=run_id, source="sec-master-index", **event):
                counts["listing_events"] += 1
    writer.checkpoint(source="sec-listing-index", scope_key=scope, state="done", run_id=run_id, counts=counts)
    return counts


# ---------------------------------------------------------------------------- L2: submissions
_RECENT_KEYS = ("accessionNumber", "filingDate", "reportDate", "acceptanceDateTime", "form", "fileNumber",
                "items", "primaryDocument")


def parse_submission_filings(payload: dict) -> Tuple[List[dict], List[dict]]:
    """(filings, extra_files) from a submissions JSON (`filings.recent`) or an extra page (top level)."""
    block = payload.get("filings", {}).get("recent") if "filings" in payload else payload
    if not isinstance(block, dict) or "accessionNumber" not in block:
        raise SecFormatError("submissions JSON without a filings block")
    columns = {k: block.get(k) or [] for k in _RECENT_KEYS}
    n = len(columns["accessionNumber"])
    rows = []
    for i in range(n):
        row = {k: (columns[k][i] if i < len(columns[k]) else None) for k in _RECENT_KEYS}
        rows.append(row)
    extra = list(payload.get("filings", {}).get("files") or []) if "filings" in payload else []
    return rows, extra


def acceptance_to_store(text: Optional[str]) -> Optional[str]:
    """`acceptanceDateTime` (true UTC, measured in M09) -> store time; None if absent."""
    if not text:
        return None
    return vendor_time_to_store(text)


def ingest_submissions(client, writer, *, ciks: Iterable[str], run_id: str, forms: Iterable[str] = INDEX_FORMS,
                       since: str = "1996-01-01", fetched_at: Optional[str] = None) -> dict:
    """
    The exact acceptance and primary document of the listing and cover filings of each CIK.
    Extra pages are fetched only when they can hold filings on or after `since`.
    """
    from src.research_store.sec_parallel import fetcher_of
    wanted = set(forms)
    counts = {"ciks": 0, "missing": 0, "requests": 0, "rows": 0, "listing_events": 0, "skipped_done": 0}

    def done(cik: str) -> bool:
        latest = writer.latest_checkpoint("sec-listing-submissions", f"cik:{cik}")
        return bool(latest and latest["state"] == "done")

    def units():                           # read in this (the writer) thread
        for raw in ciks:
            cik = norm_cik(raw)
            yield cik, not done(cik)

    # M10A3: `fetch_submissions` runs through the client's fetcher (inline when serial); the CIKs arrive in order
    with fetcher_of(client).ordered(units(), lambda cik: fetch_submissions(client, cik, since=since)) as fetched:
        for cik, got in fetched:
            _write_submissions(writer, cik, got, client=client, counts=counts, wanted=wanted, since=since,
                               run_id=run_id, fetched_at=fetched_at, done=done)
    return counts


def fetch_submissions(client, cik: str, *, since: str) -> dict:
    """The submissions JSON of one CIK and its extra pages that can hold filings on or after `since`, parsed, with no
    store access (M10A3: a `sec-fetch-parallel-v1` worker may run it ahead of the writer)."""
    resp = client._get(f"{SEC_DATA}/submissions/CIK{cik}.json")
    if resp.status == 404:
        return {"missing": True, "requests": 1}
    payload = resp.json()
    rows, extra = parse_submission_filings(payload)
    requests = 1
    for page in extra:
        if (page.get("filingTo") or "9999") < since or not page.get("name"):
            continue
        more = client._get(f"{SEC_DATA}/submissions/{page['name']}")
        requests += 1
        if more.status != 404:
            rows.extend(parse_submission_filings(more.json())[0])
    return {"missing": False, "requests": requests, "rows": rows, "company": payload.get("name")}


def _write_submissions(writer, cik: str, got: Optional[dict], *, client, counts: dict, wanted: set, since: str,
                       run_id: str, fetched_at: Optional[str], done) -> None:
    scope = f"cik:{cik}"
    if done(cik):
        counts["skipped_done"] += 1
        return
    counts["ciks"] += 1
    if got is None:     # defensive (review R7): not reached (a CIK's `done` checkpoint never turns back); a CIK
        # repeated within the look-ahead is fetched twice instead (one extra request, design note §6)
        from src.research_store.sec_parallel import fetcher_of
        got = fetcher_of(client).call(lambda: fetch_submissions(client, cik, since=since))
    counts["requests"] += got["requests"]
    if got["missing"]:
        counts["missing"] += 1
        writer.checkpoint(source="sec-listing-submissions", scope_key=scope, state="done", run_id=run_id,
                          counts={"missing": 1})
        return
    rows, company = got["rows"], got["company"]
    stamp = fetched_at or now_utc()
    for row in rows:
        form = row.get("form")
        if form not in wanted or not row.get("filingDate") or row["filingDate"] < since:
            continue
        acceptance = acceptance_to_store(row.get("acceptanceDateTime"))
        knowable = acceptance or filed_date_eod(row["filingDate"])
        basis = KNOWABLE_ACCEPTANCE if acceptance else KNOWABLE_FILED_EOD
        counts["rows"] += writer.add_filing_index_row(
            cik=cik, accession=row["accessionNumber"], form=form, filed_date=row["filingDate"],
            report_date=row.get("reportDate") or None, acceptance_datetime=acceptance,
            primary_document=row.get("primaryDocument") or None, file_number=row.get("fileNumber") or None,
            items=row.get("items") or None, knowable_at=knowable, knowable_basis=basis, fetched_at=stamp,
            company_name=company, run_id=run_id, source="sec-submissions")
        kind = event_kind(form)
        if kind:
            counts["listing_events"] += writer.add_listing_event(
                cik=cik, accession=row["accessionNumber"], form=form, event_kind=kind, role="subject",
                filed_date=row["filingDate"], effective_date=effective_date(form, row["filingDate"]),
                effective_rule=EFFECTIVE_RULE, knowable_at=knowable, knowable_basis=basis,
                acceptance_datetime=acceptance, exchange=CERT_FORMS.get(form.split("/")[0]),
                exchange_basis=f"{FORMS_RULE}:cert-form" if form.split("/")[0] in CERT_FORMS else None,
                company_name=company, fetched_at=stamp, run_id=run_id, source="sec-submissions")
    writer.checkpoint(source="sec-listing-submissions", scope_key=scope, state="done", run_id=run_id,
                      counts={"filings": len(rows)})


# ---------------------------------------------------------------------------- L3: cover facts
_IX_FACT = re.compile(r"<ix:nonNumeric\b([^>]*)>(.*?)</ix:nonNumeric>", re.I | re.S)
_ATTR = re.compile(r'(\w[\w:.-]*)\s*=\s*"([^"]*)"')
_TAG = re.compile(r"<[^>]+>")
_DEI_NAMES = {"dei:security12btitle": "class_title", "dei:tradingsymbol": "trading_symbol",
              "dei:securityexchangename": "exchange_name"}
_R1_LABELS = {"title of 12(b) security": "class_title", "trading symbol": "trading_symbol",
              "security exchange name": "exchange_name", "name of each exchange on which registered":
              "exchange_name"}


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", fragment))).strip()


def parse_cover_ixbrl(document: str) -> List[dict]:
    """dei cover facts of an inline-XBRL document, one dict per class (grouped by contextRef)."""
    by_context: Dict[str, dict] = {}
    order: List[str] = []
    for attrs_text, inner in _IX_FACT.findall(document):
        attrs = {k.lower(): v for k, v in _ATTR.findall(attrs_text)}
        field = _DEI_NAMES.get(attrs.get("name", "").lower())
        if not field:
            continue
        context = attrs.get("contextref", "")
        if context not in by_context:
            by_context[context] = {}
            order.append(context)
        by_context[context].setdefault(field, _text(inner))
    return [by_context[c] for c in order if by_context[c].get("trading_symbol") or by_context[c].get("class_title")]


def parse_cover_r1(document: str) -> List[dict]:
    """dei cover facts of the rendered cover page (`R1.htm`), in order of appearance."""
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", document, re.I | re.S)
    seq: List[Tuple[str, str]] = []
    for row in rows:
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.I | re.S)
        if len(cells) < 2:
            continue
        label = _text(cells[0]).lower().rstrip(":")
        field = _R1_LABELS.get(label)
        if field:
            for cell in cells[1:]:
                value = _text(cell)
                if value:
                    seq.append((field, value))
    classes: List[dict] = []
    current: dict = {}
    for field, value in seq:
        if field in current:
            classes.append(current)
            current = {}
        current[field] = value
    if current:
        classes.append(current)
    return [c for c in classes if c.get("trading_symbol") or c.get("class_title")]


def archive_path(cik: str, accession: str, name: str) -> str:
    return f"/Archives/edgar/data/{int(norm_cik(cik))}/{accession.replace('-', '')}/{name}"


def select_cover_targets(index_rows: List[dict], listing_events: List[dict], *, since: str = COVER_SINCE) -> List[dict]:
    """
    `cover-selection-v1`: per CIK, every 10-K from `since`, plus the first 10-Q after each listing
    start, certification or delisting of that CIK. One filing per accession (the exact-acceptance row
    when present). Returns dicts: cik, accession, form, primary_document, knowable_at, filed_date.
    """
    best: Dict[str, dict] = {}
    for row in index_rows:
        if row["form"] not in COVER_FORMS or row["filed_date"] < since:
            continue
        current = best.get(row["accession"])
        if current is None or (row.get("acceptance_datetime") and not current.get("acceptance_datetime")):
            best[row["accession"]] = row
    events_by_cik: Dict[str, List[str]] = {}
    for event in listing_events:
        if event["role"] == "subject" and not event["form"].endswith("/A"):
            events_by_cik.setdefault(event["cik"], []).append(event["filed_date"])
    picked = []
    by_cik: Dict[str, List[dict]] = {}
    for row in best.values():
        by_cik.setdefault(row["cik"], []).append(row)
    for cik, rows in by_cik.items():
        rows.sort(key=lambda r: (r["filed_date"], r["accession"]))
        chosen = {r["accession"] for r in rows if r["form"] == "10-K"}
        for day in events_by_cik.get(cik, []):
            first_q = next((r for r in rows if r["form"] == "10-Q" and r["filed_date"] >= day), None)
            if first_q:
                chosen.add(first_q["accession"])
        if cik not in events_by_cik and rows:
            chosen.add(rows[0]["accession"])  # a never-tagged company: its first cover from `since`
        picked.extend({"cik": cik, "accession": r["accession"], "form": r["form"],
                       "primary_document": r.get("primary_document"), "knowable_at": r["knowable_at"],
                       "filed_date": r["filed_date"]} for r in rows if r["accession"] in chosen)
    return sorted(picked, key=lambda r: (r["filed_date"], r["accession"]))


#: `server-error-skip-v1` (M10A Part B, measured: an R1 page answered HTTP 504 on every attempt while the
#: filing's primary document was served): a rendered R1 page gets ONE 5xx back-off, then the primary
#: document is read as if R1 were missing. A document whose fetch still ends in a 5xx is counted
#: (`failed_5xx`), gets no fact (a later run retries it) and the step goes on; 3 in a row stop the run.
R1_ATTEMPTS_5XX = 1


def ingest_cover_facts(client, writer, *, targets: Iterable[dict], run_id: str,
                       fetched_at: Optional[str] = None) -> dict:
    """R1.htm first (one request); the primary document only when R1 is missing, has no dei rows or keeps
    failing with a 5xx (`server-error-skip-v1`)."""
    from src.research_store.http import ServerErrorStop, ServerFailureCounter
    counts = {"filings": 0, "already_stored": 0, "requests": 0, "r1": 0, "ixbrl": 0, "no_cover": 0, "facts": 0,
              "r1_5xx": 0, "failed_5xx": 0, "r1_5xx_retry": 0}
    failures = ServerFailureCounter()
    for target in targets:
        if writer.has_cover_facts(target["accession"]):
            counts["already_stored"] += 1
            continue
        counts["filings"] += 1
        facts, parse_source, r1_stop = ([], None, None)
        counts["requests"] += 1
        try:
            resp = client._get(SEC_WWW + archive_path(target["cik"], target["accession"], "R1.htm"),
                               attempts_5xx=R1_ATTEMPTS_5XX)
        except ServerErrorStop as stop:
            counts["r1_5xx"] += 1
            resp, r1_stop = None, stop
        if resp is not None and resp.status != 404:
            facts, parse_source = parse_cover_r1(resp.text()), "r1"
        if not facts and target.get("primary_document"):
            counts["requests"] += 1
            try:
                resp = client._get(SEC_WWW + archive_path(target["cik"], target["accession"],
                                                           target["primary_document"]))
            except ServerErrorStop as stop:
                counts["failed_5xx"] += 1
                failures.failed(stop)
                continue
            if resp.status != 404:
                facts, parse_source = parse_cover_ixbrl(resp.text()), "ixbrl"
        elif not facts and r1_stop is not None:
            counts["failed_5xx"] += 1          # no primary document to fall back to: retried by a later run
            failures.failed(r1_stop)
            continue
        failures.ok()
        stamp = fetched_at or now_utc()
        if not facts and r1_stop is not None:
            # R1 failed with a 5xx and the primary document gave no dei fact: R1 may still hold the cover,
            # so no permanent `none` row is written (it would skip the filing for ever); a later run
            # retries it (M10A B3 review, finding F10).
            counts["r1_5xx_retry"] += 1
            continue
        if not facts:
            counts["no_cover"] += 1
            writer.add_cover_fact(cik=target["cik"], accession=target["accession"], form=target["form"],
                                  knowable_at=target["knowable_at"], fetched_at=stamp, parse_source="none",
                                  rule_version=COVER_RULE, run_id=run_id)
            continue
        counts[parse_source] += 1
        for fact in facts:
            counts["facts"] += writer.add_cover_fact(
                cik=target["cik"], accession=target["accession"], form=target["form"],
                knowable_at=target["knowable_at"], fetched_at=stamp, parse_source=parse_source,
                rule_version=COVER_RULE, class_title=fact.get("class_title"),
                trading_symbol=(fact.get("trading_symbol") or "").upper() or None,
                exchange_name=fact.get("exchange_name"), exchange=dei_exchange(fact.get("exchange_name")),
                run_id=run_id)
        if counts["filings"] % 200 == 0:
            writer.checkpoint(source="sec-cover", scope_key="cover", state="in-progress", run_id=run_id,
                              cursor=target["accession"], counts=counts)
    writer.checkpoint(source="sec-cover", scope_key="cover", state="done", run_id=run_id, counts=counts)
    return counts


__all__ = ["ingest_listing_quarter", "ingest_submissions", "ingest_cover_facts", "select_cover_targets",
           "classify_group", "parse_cover_ixbrl", "parse_cover_r1", "parse_submission_filings", "exchange_filer",
           "dei_exchange", "effective_date", "event_kind", "filed_date_eod", "LISTING_FORMS", "INDEX_FORMS",
           "CERT_FORMS", "COVER_FORMS", "FORM25_DELAY_DAYS"]
_ = date
