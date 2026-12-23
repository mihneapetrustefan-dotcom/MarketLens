"""
src/research_store/sec_edgar.py
-------------------------------
SEC EDGAR connector for the research store (M09, A2; D8).

Backfill path (A2.1):

1. one request per quarter: `/Archives/edgar/full-index/<YYYY>/QTR<n>/master.idx`
   (pipe-delimited `CIK|Company Name|Form Type|Date Filed|Filename`), filtered to
   8-K and 8-K/A (and, optionally, to the universe's CIKs);
2. one request per accession (co-registrants share one): the filing's SGML header
   `/Archives/edgar/data/<CIK>/<accession without dashes>/<accession>.hdr.sgml`, for
   the ACCEPTANCE-DATETIME (US/Eastern) and the items.

Request count per quarter = 1 + the number of distinct 8-K/8-K/A accessions kept
(`sizing.sec_requests_for_quarter`). A filing already in the store is never
requested again, so a resumed run repeats only the quarter's index request.

Symbology (A2.2): `/files/company_tickers_exchange.json` and
`data.sec.gov/submissions/CIK##########.json` (current tickers, exchanges, former names).

Every call goes through the process-global SEC limiter (8 requests/second), a hard
budget, and the 403/429 back-off of `http.VendorHttp`. The User-Agent is
`Quanonic research <contact e-mail>` from `_secrets/sec_contact.env`; it is built only
inside the request-header factory and never logged. Part A makes no SEC call: every
test uses recorded or synthetic fixtures in the documented formats.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

from src.research_store import local_secrets, sec_parallel
from src.research_store.http import HttpResponse, ServerErrorStop, ServerFailureCounter, VendorHttp
from src.research_store.rate_limit import RequestBudget, sec_limiter
from src.research_store.sec_items import EARNINGS_CODE, MAP_VERSION, map_items
from src.research_store.timeutil import (classify_session_timing, now_utc, parse_sec_acceptance, parse_utc,
                                         utc_iso)

SEC_WWW = "https://www.sec.gov"
SEC_DATA = "https://data.sec.gov"
FORMS = ("8-K", "8-K/A")
EARNINGS_RULE = "earnings-from-8k-item-2.02-v1"
USER_AGENT_PREFIX = "Quanonic research"

_ACCESSION = re.compile(r"^\d{10}-\d{2}-\d{6}$")


class SecFormatError(ValueError):
    """A recorded or fetched SEC document is not in the documented format."""


def norm_cik(value) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if not digits:
        raise SecFormatError("empty CIK")
    return digits.zfill(10)


def _date8(text: str) -> str:
    text = (text or "").strip()
    if re.match(r"^\d{8}$", text):
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    if re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        return text
    raise SecFormatError("not a YYYYMMDD or YYYY-MM-DD date")


# ---------------------------------------------------------------------------- full index
@dataclass(frozen=True)
class IndexEntry:
    cik: str
    company: str
    form: str
    date_filed: str
    filename: str
    accession: str


def quarter_index_path(year: int, quarter: int) -> str:
    if quarter not in (1, 2, 3, 4):
        raise ValueError("quarter is 1-4")
    return f"/Archives/edgar/full-index/{year}/QTR{quarter}/master.idx"


def parse_master_index(text: str, forms: Iterable[str] = FORMS) -> List[IndexEntry]:
    """Parse `master.idx`. The header block ends at the dashed line under the column names."""
    wanted = set(forms)
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip().replace(" ", "") == "CIK|CompanyName|FormType|DateFiled|Filename":
            start = i + 1
            break
    if start is None:
        raise SecFormatError("master.idx column header not found")
    if start < len(lines) and set(lines[start].strip()) == {"-"}:
        start += 1
    out = []
    for line in lines[start:]:
        if not line.strip():
            continue
        parts = line.split("|")
        if len(parts) < 5:
            raise SecFormatError("master.idx row without five fields")
        cik, form, date_filed, filename = parts[0], parts[-3], parts[-2], parts[-1]
        company = "|".join(parts[1:-3])
        if form.strip() not in wanted:
            continue
        base = filename.strip().rsplit("/", 1)[-1]
        accession = base[:-4] if base.endswith(".txt") else base
        if not _ACCESSION.match(accession):
            raise SecFormatError("master.idx file name without an accession number")
        out.append(IndexEntry(norm_cik(cik), company.strip(), form.strip(), _date8(date_filed),
                              filename.strip(), accession))
    return out


# ---------------------------------------------------------------------------- headers
@dataclass
class FilingHeader:
    accession: str
    form: str
    acceptance_utc: str
    filed_date: str
    period_of_report: Optional[str]
    item_texts: List[str] = field(default_factory=list)
    filers: List[Dict[str, str]] = field(default_factory=list)

    @property
    def items(self):
        return map_items(self.item_texts)


def header_path(cik: str, accession: str) -> str:
    if not _ACCESSION.match(accession):
        raise SecFormatError("bad accession number")
    return f"/Archives/edgar/data/{int(norm_cik(cik))}/{accession.replace('-', '')}/{accession}.hdr.sgml"


_TAG_LINE = re.compile(r"^<([A-Z0-9-]+)>(.*)$")
_TEXT_LINE = re.compile(r"^([A-Z][A-Z0-9 ,'()/-]*?):\s*(.*)$")


def parse_header(text: str, accession: Optional[str] = None) -> FilingHeader:
    """
    Parse an EDGAR SGML header in either documented layout:

    * tag layout (`.hdr.sgml`): `<ACCEPTANCE-DATETIME>`, `<TYPE>`, `<ITEMS>`, `<PERIOD>`,
      `<FILING-DATE>`, `<CONFORMED-NAME>`, `<CIK>`;
    * text layout (`<SEC-HEADER>` / index-headers): `ACCEPTANCE-DATETIME`,
      `CONFORMED SUBMISSION TYPE:`, `ITEM INFORMATION:`, `CONFORMED PERIOD OF REPORT:`,
      `FILED AS OF DATE:`, `COMPANY CONFORMED NAME:`, `CENTRAL INDEX KEY:`.

    The acceptance datetime is required (fail closed): a header without one raises.
    """
    acceptance = form = filed = period = acc = None
    items, filers = [], []
    pending_name = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        tag = _TAG_LINE.match(line)
        if tag:
            name, value = tag.group(1), tag.group(2).strip()
            if name == "ACCEPTANCE-DATETIME" and value:
                acceptance = value
            elif name == "TYPE" and value and form is None:
                form = value
            elif name == "ITEMS" and value:
                items.append(value)
            elif name == "PERIOD" and value:
                period = value
            elif name == "FILING-DATE" and value:
                filed = value
            elif name == "ACCESSION-NUMBER" and value:
                acc = value
            elif name == "CONFORMED-NAME" and value:
                pending_name = value
            elif name == "CIK" and value:
                filers.append({"cik": norm_cik(value), "name": pending_name or ""})
                pending_name = None
            continue
        text_line = _TEXT_LINE.match(line)
        if text_line:
            name, value = text_line.group(1).strip(), text_line.group(2).strip()
            if name == "CONFORMED SUBMISSION TYPE" and form is None:
                form = value
            elif name == "ITEM INFORMATION" and value:
                items.append(value)
            elif name == "CONFORMED PERIOD OF REPORT" and value:
                period = value
            elif name == "FILED AS OF DATE" and value:
                filed = value
            elif name == "ACCESSION NUMBER" and value:
                acc = value
            elif name == "COMPANY CONFORMED NAME" and value:
                pending_name = value
            elif name == "CENTRAL INDEX KEY" and value:
                filers.append({"cik": norm_cik(value), "name": pending_name or ""})
                pending_name = None
    if not acceptance:
        raise SecFormatError("header without ACCEPTANCE-DATETIME")
    if not form:
        raise SecFormatError("header without a submission type")
    if not filed:
        raise SecFormatError("header without a filing date")
    acc = (acc or accession or "").strip()
    if not _ACCESSION.match(acc):
        raise SecFormatError("header without a valid accession number")
    if accession and acc != accession:
        raise SecFormatError("header accession does not match the request")
    seen, unique_filers = set(), []
    for filer in filers:
        if filer["cik"] not in seen:
            seen.add(filer["cik"])
            unique_filers.append(filer)
    return FilingHeader(accession=acc, form=form, acceptance_utc=utc_iso(parse_sec_acceptance(acceptance)),
                        filed_date=_date8(filed), period_of_report=_date8(period) if period else None,
                        item_texts=items, filers=unique_filers)


def earnings_event(header: FilingHeader, cik: str):
    """The `rs_earnings_events` fields for an item-2.02 filing, or None."""
    if EARNINGS_CODE not in [code for code, _ in header.items]:
        return None
    local_date, timing, reaction = classify_session_timing(parse_utc(header.acceptance_utc))
    return {"accession": header.accession, "cik": norm_cik(cik), "acceptance_datetime": header.acceptance_utc,
            "local_date": local_date.isoformat(), "timing": timing, "reaction_session": reaction.isoformat(),
            "rule_version": EARNINGS_RULE}


# ---------------------------------------------------------------------------- symbology
def parse_company_tickers_exchange(payload: dict) -> List[Dict[str, str]]:
    """`company_tickers_exchange.json`: {"fields": [...], "data": [[cik, name, ticker, exchange], ...]}."""
    fields = payload.get("fields")
    rows = payload.get("data")
    if not isinstance(fields, list) or not isinstance(rows, list):
        raise SecFormatError("company_tickers_exchange.json without fields/data")
    out = []
    for row in rows:
        record = dict(zip(fields, row))
        out.append({"cik": norm_cik(record.get("cik")), "name": record.get("name"),
                    "ticker": record.get("ticker"), "exchange": record.get("exchange")})
    return out


def parse_submissions(payload: dict) -> dict:
    """The symbology subset of `submissions/CIK##########.json` (current tickers, former names)."""
    if "cik" not in payload:
        raise SecFormatError("submissions JSON without cik")
    former = []
    for entry in payload.get("formerNames") or []:
        former.append({"name": entry.get("name"), "from": (entry.get("from") or "")[:10] or None,
                       "to": (entry.get("to") or "")[:10] or None})
    return {"cik": norm_cik(payload["cik"]), "name": payload.get("name"),
            "tickers": list(payload.get("tickers") or []), "exchanges": list(payload.get("exchanges") or []),
            "sic": payload.get("sic"), "entity_type": payload.get("entityType"), "former_names": former}


# ---------------------------------------------------------------------------- client
class SecEdgarClient:
    """`concurrency` 1 (the default) is the serial client of M09-M10A2, unchanged. 2-6 selects
    `sec-fetch-parallel-v1` (M10A3, `sec_parallel`): the same headers, limiter, budget, retries and messages, with
    up to `concurrency` requests in flight and the results handed to the step in the serial order (`fetcher`).
    A parallel client starts worker threads on first use: `close()` it when the run ends."""

    def __init__(self, *, transport, budget: RequestBudget, contact: Optional[local_secrets.Secret] = None,
                 secrets_dir=None, limiter=None, sleep=None, max_consecutive_refusals: int = 3,
                 concurrency: int = 1):
        # Refuse to run without the declared contact (A2.4). Never stored in a printable form.
        contact = contact if contact is not None else local_secrets.load_sec_contact(secrets_dir)
        if not isinstance(contact, local_secrets.Secret) or not contact:
            raise local_secrets.MissingSecretError(f"missing {local_secrets.SEC_CONTACT_KEY}")

        def headers():
            return {"User-Agent": f"{USER_AGENT_PREFIX} {contact.reveal()}",
                    "Accept-Encoding": "gzip, deflate"}

        self.concurrency = sec_parallel.check_concurrency(concurrency)
        self._sleep = sleep                        # injected by tests; None = a real wait
        if concurrency == 1:
            kwargs = {"sleep": sleep} if sleep else {}
            self.http = VendorHttp("sec-edgar", transport=transport, limiter=limiter or sec_limiter(),
                                   budget=budget, headers_factory=headers,
                                   max_consecutive_refusals=max_consecutive_refusals, **kwargs)
            self.fetcher = sec_parallel.SERIAL_FETCHER
        else:
            limiter = limiter or sec_limiter()
            gate = sec_parallel.FetchGate(concurrency=concurrency, limiter=limiter, sleep=sleep)
            self.http = sec_parallel.ParallelVendorHttp("sec-edgar", gate=gate, transport=transport, limiter=limiter,
                                                        budget=budget, headers_factory=headers,
                                                        max_consecutive_refusals=max_consecutive_refusals)
            self.fetcher = sec_parallel.ParallelFetcher(gate)

    def close(self) -> None:
        self.fetcher.close()

    def wait(self, seconds: float) -> None:
        """A wait of the calling (writer) thread between requests, in short polls: Ctrl+C ends it at once."""
        if seconds <= 0:
            return
        if self._sleep is not None:
            self._sleep(seconds)
            return
        deadline = time.monotonic() + seconds
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, sec_parallel.POLL_SECONDS))

    def _get(self, url: str, *, attempts_5xx: Optional[int] = None, local_5xx: bool = False) -> HttpResponse:
        return self.http.get(url, attempts_5xx=attempts_5xx, local_5xx=local_5xx)

    def quarter_index(self, year: int, quarter: int, forms: Iterable[str] = FORMS) -> List[IndexEntry]:
        resp = self._get(SEC_WWW + quarter_index_path(year, quarter))
        if resp.status == 404:
            return []
        return parse_master_index(resp.text(), forms)

    def filing_header(self, cik: str, accession: str, *, attempts_5xx: Optional[int] = None,
                      local_5xx: bool = False) -> Optional[FilingHeader]:
        resp = self._get(SEC_WWW + header_path(cik, accession), attempts_5xx=attempts_5xx, local_5xx=local_5xx)
        if resp.status == 404:
            return None
        return parse_header(resp.text(), accession)

    def company_tickers_exchange(self) -> List[Dict[str, str]]:
        resp = self._get(SEC_WWW + "/files/company_tickers_exchange.json")
        if resp.status == 404:
            return []
        return parse_company_tickers_exchange(resp.json())

    def submissions(self, cik: str) -> Optional[dict]:
        resp = self._get(f"{SEC_DATA}/submissions/CIK{norm_cik(cik)}.json")
        if resp.status == 404:
            return None
        return parse_submissions(resp.json())


# ---------------------------------------------------------------------------- ingestion
#: M10A4: the rule for a filing header that keeps answering 5xx (docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md, 8)
HEADER_SKIP_RULE = "sec-header-skip-v1"
#: back-offs (2 s, 4 s) before a header is skipped for now: 3 requests; they delay only the worker that holds it
HEADER_ATTEMPTS_5XX = 2
#: seconds waited before each retry round at the end of a phase
RETRY_WAITS = (0, 30, 60, 120, 240)
#: the retry rounds of one quarter, waits and requests together: no wait starts that would pass this many seconds
RETRY_LIMIT_SECONDS = 900
SKIP_COUNTS = ("headers_skipped", "headers_recovered", "headers_missing")

_clock = time.monotonic
_QUARTER_SCOPE = re.compile(r"sec-8k:(\d{4})Q([1-4])")


class QuarterRefused(ValueError):
    """This quarter must not run now: a filing listed as missing would be passed over."""


class _HeaderFailed:
    """What a fetch returns for a header given up with 5xx: a value, so it does not stop the other workers."""
    __slots__ = ("stop",)

    def __init__(self, stop: ServerErrorStop):
        self.stop = stop


class _Filing:
    """One accession of the quarter with its index rows (one per co-registrant)."""
    __slots__ = ("accession", "group", "ciks", "held")

    def __init__(self, accession: str, group: List[IndexEntry]):
        self.accession, self.group = accession, group
        self.ciks = frozenset(entry.cik for entry in group)
        self.held = None                  # (header, fetch time): answered, but not written yet (see `run_pass`)


class _QuarterIngest:
    """The passes over one quarter's filings (`sec-header-skip-v1`). Everything here runs in the writer thread
    except `fetch`."""

    def __init__(self, client: SecEdgarClient, writer, *, year: int, quarter: int, run_id: str, counts: dict,
                 fetched_at: Optional[str], checkpoint_every: int):
        self.client, self.writer, self.run_id, self.counts = client, writer, run_id, counts
        self.fetcher = sec_parallel.fetcher_of(client)
        self.name, self.scope = f"{year}Q{quarter}", f"sec-8k:{year}Q{quarter}"
        self.fetched_at, self.checkpoint_every = fetched_at, checkpoint_every
        self.unsaved = 0                  # filings written since the last checkpoint
        self.skipped = set()              # given up at least once in this run
        self.missing = set()              # header still unanswered (from this run, or listed by an earlier one)
        self.held = set()                 # answered, waiting for an earlier filing of the same company
        self.retrying = 0.0               # seconds spent in retry rounds so far (both phases)
        self.last_stop: Optional[ServerErrorStop] = None

    # -------------------------------------------------------------- records
    def save(self, state: str, cursor: Optional[str] = None) -> None:
        """A checkpoint (it commits the filings written so far). The accessions still missing are listed in it."""
        counts = dict(self.counts)
        if self.missing:
            counts.update(missing_accessions=sorted(self.missing), skip_rule=HEADER_SKIP_RULE)
        if self.held:
            counts["filings_held"] = len(self.held)
        self.writer.checkpoint(source="sec-edgar", scope_key=self.scope, state=state, run_id=self.run_id,
                               cursor=cursor, counts=counts)
        self.unsaved = 0

    def set_missing(self, accessions: Iterable[str]) -> None:
        self.missing = set(accessions)
        self.counts["headers_missing"] = len(self.missing)

    def _skip(self, filing: _Filing) -> None:
        self.skipped.add(filing.accession)
        self.counts["headers_skipped"] = len(self.skipped)
        self.set_missing(self.missing | {filing.accession})

    def _answered(self, filing: _Filing) -> None:
        if filing.accession in self.missing:
            self.counts["headers_recovered"] += 1
            self.set_missing(self.missing - {filing.accession})

    # -------------------------------------------------------------- one filing
    def fetch(self, filing: _Filing, *, full: bool = False):
        """The header, None (404), or `_HeaderFailed`. `full`: every back-off, each pausing the whole run."""
        limits = {} if full else {"attempts_5xx": HEADER_ATTEMPTS_5XX, "local_5xx": True}
        try:
            return self.client.filing_header(filing.group[0].cik, filing.accession, **limits)
        except ServerErrorStop as stop:
            return _HeaderFailed(stop)

    def write(self, filing: _Filing, header: Optional[FilingHeader], stamp: str) -> None:
        counts, writer, accession = self.counts, self.writer, filing.accession
        if header is None:
            counts["header_missing"] += 1
            return
        counts["headers_fetched"] += 1
        if header.form not in FORMS:
            counts["form_mismatch"] += 1
            return
        # the unit's counts join the step's counts only once the unit is written (M10A3 review R5: a unit rolled
        # back by an error is not counted in the `stopped` checkpoint)
        unit_counts = {"filings_written": 0, "earnings_events": 0, "unmapped_items": 0, "items_written": 0}
        with writer.unit():
            for entry in filing.group:
                if writer.add_filing_8k(accession=accession, cik=entry.cik, form=header.form,
                                        filed_date=header.filed_date, acceptance_datetime=header.acceptance_utc,
                                        fetched_at=stamp, company_name=entry.company,
                                        period_of_report=header.period_of_report, run_id=self.run_id):
                    unit_counts["filings_written"] += 1
                event = earnings_event(header, entry.cik)
                if event and writer.add_earnings_event(fetched_at=stamp, run_id=self.run_id, **event):
                    unit_counts["earnings_events"] += 1
            items = header.items
            unit_counts["unmapped_items"] += sum(1 for _c, t in items if t == "unmapped")
            unit_counts["items_written"] += writer.add_filing_items(
                accession=accession, items=items, map_version=MAP_VERSION,
                acceptance_datetime=header.acceptance_utc, fetched_at=stamp, run_id=self.run_id)
        for key, value in unit_counts.items():
            counts[key] += value
        self.unsaved += 1
        if self.unsaved >= self.checkpoint_every:
            self.save("in-progress", cursor=accession)

    # -------------------------------------------------------------- passes
    def run_pass(self, filings: Iterable[_Filing], *, first: bool) -> List[_Filing]:
        """
        One pass over `filings` in input order. Returns those still open, in input order: the skipped ones, and the
        ones held behind them.

        Held: an amendment is linked by reading the originals already stored for its CIK, so the filings of one
        company are written in input order, whatever failed between them. (The phases order them by the form in the
        index; the link goes by the form in the header, and the two can differ.) A filing whose company has an
        earlier one open is therefore kept, not written, until that one is answered.

        The outage rule applies to the `first` pass only: filings left open are never three in a row in input order,
        because the third would have stopped the run.
        """
        failures = ServerFailureCounter()
        still_open: List[_Filing] = []
        blocked = set()
        units = ((f, f.held is None and not self.writer.has_filing(f.accession)) for f in filings)
        with self.fetcher.ordered(units, self.fetch,
                                  lookahead_per_worker=sec_parallel.HEADER_LOOKAHEAD_PER_WORKER) as fetched:
            for filing, value in fetched:
                if filing.held is None and self.writer.has_filing(filing.accession):
                    self.counts["already_stored"] += 1
                    if filing.accession in self.missing:            # stored just before an abrupt end
                        self.set_missing(self.missing - {filing.accession})
                    failures.ok()
                    continue
                if isinstance(value, _HeaderFailed):
                    self._skip(filing)
                    if first and failures.consecutive + 1 >= failures.limit:      # an outage, or a few bad seconds?
                        value = self.fetcher.call(lambda: self.fetch(filing, full=True))
                if isinstance(value, _HeaderFailed):
                    self.last_stop = value.stop
                    if first:
                        failures.failed(value.stop)                               # raises at the limit
                    still_open.append(filing)
                    blocked |= filing.ciks
                    continue
                failures.ok()
                header, stamp = filing.held or (value, self.fetched_at or now_utc())
                self._answered(filing)
                if header is not None and header.form in FORMS and filing.ciks & blocked:
                    filing.held = (header, stamp)
                    self.held.add(filing.accession)
                    still_open.append(filing)
                    blocked |= filing.ciks
                    continue
                self.held.discard(filing.accession)
                self.write(filing, header, stamp)
        return still_open

    def run_phase(self, filings: List[_Filing]) -> None:
        """Every filing of the phase stored or answered, or `ServerErrorStop`."""
        still_open = self.run_pass(filings, first=True)
        for wait in RETRY_WAITS:
            if not still_open:
                return
            if wait and self.retrying + wait > RETRY_LIMIT_SECONDS:
                break
            self.save("in-progress")                       # nothing written may hang on a long wait
            started = _clock()
            self.client.wait(wait)
            still_open = self.run_pass(still_open, first=False)
            self.retrying += _clock() - started
        if still_open:
            failed = sum(1 for filing in still_open if filing.held is None)
            stop = self.last_stop
            raise ServerErrorStop(stop.vendor, f"HTTP {stop.status} persisted for {failed} filing(s) at the end of "
                                               f"{self.name}", stop.status)


def _listed_missing(checkpoint: Optional[dict]) -> List[str]:
    return list(((checkpoint or {}).get("counts") or {}).get("missing_accessions") or [])


def _refuse_after_a_missing_filing(writer, year: int, quarter: int) -> None:
    """A later amendment can link back to a filing an earlier quarter still misses, so that quarter goes first."""
    for scope in writer.unfinished_scopes("sec-edgar"):
        match = _QUARTER_SCOPE.fullmatch(scope["scope_key"])
        if not match or (int(match[1]), int(match[2])) >= (year, quarter):
            continue
        missing = _listed_missing(writer.latest_checkpoint("sec-edgar", scope["scope_key"]))
        if missing:
            raise QuarterRefused(f"{match[1]}Q{match[2]} still misses {len(missing)} filing(s) that answered HTTP "
                                 f"5xx; run it before {year}Q{quarter} (start --from at or before it)")


def ingest_quarter(client: SecEdgarClient, writer, *, year: int, quarter: int, run_id: str,
                   cik_filter: Optional[set] = None, fetched_at: Optional[str] = None,
                   checkpoint_every: int = 200, progress: Optional[dict] = None) -> dict:
    """
    One quarter into the store, resumably. Originals are processed before amendments
    (so an 8-K/A can link to an original already stored), then by filing date.
    A filing already stored is skipped without a request. Returns counts only.

    M10A3: the headers are fetched through the client's fetcher (`sec_parallel`): inline with the serial client,
    ahead of the writer with `sec-fetch-parallel-v1`. Either way they reach this loop in the order above, so the
    writes, the amendment links (which read the filings already stored), the counts and the checkpoints are the
    serial ones; each accession is written whole (`writer.unit`), so its `rs_filings_8k` row (the "done" mark a
    resumed run reads) never exists without its items.

    M10A4 (`sec-header-skip-v1`): a header that keeps answering 5xx is skipped, listed in the checkpoint and asked
    for again at the end of its phase. The amendments start only when every original is stored or answered, and the
    quarter is `done` only when nothing is missing; otherwise `ServerErrorStop` (resumable). Three filings in a row
    that fail, the last also with the full back-off, are an outage and stop the run at once. The stored rows are
    those of a run without errors. `progress`, when given, is the dict the counts are kept in, for a caller that
    reports them after a stop.
    """
    counts = progress if progress is not None else {}
    counts.update({"index_rows": 0, "accessions": 0, "already_stored": 0, "headers_fetched": 0,
                   "header_missing": 0, "header_unparseable": 0, "filings_written": 0, "items_written": 0,
                   "earnings_events": 0, "unmapped_items": 0, "form_mismatch": 0,
                   **{key: 0 for key in SKIP_COUNTS}})
    run = _QuarterIngest(client, writer, year=year, quarter=quarter, run_id=run_id, counts=counts,
                         fetched_at=fetched_at, checkpoint_every=checkpoint_every)
    latest = writer.latest_checkpoint("sec-edgar", run.scope)
    if latest and latest["state"] == "done":
        return {"skipped": "quarter already done", **counts}
    _refuse_after_a_missing_filing(writer, year, quarter)
    run.set_missing(_listed_missing(latest))
    run.save("in-progress")
    entries = run.fetcher.call(lambda: client.quarter_index(year, quarter))
    unlisted = run.missing - {e.accession for e in entries}
    if unlisted:                                          # an index that answers 404 or lost rows must not close the gap
        raise QuarterRefused(f"{run.name} still misses {len(unlisted)} filing(s) that SEC's index of the quarter does "
                             f"not list now; try again later")
    if cik_filter is not None:
        wanted = {norm_cik(c) for c in cik_filter}
        entries = [e for e in entries if e.cik in wanted]
    counts["index_rows"] = len(entries)
    groups: Dict[str, List[IndexEntry]] = {}
    for entry in entries:
        groups.setdefault(entry.accession, []).append(entry)
    if run.missing - set(groups):
        raise QuarterRefused(f"{run.name} still misses {len(run.missing - set(groups))} filing(s) outside this run's "
                             f"companies; resume it with the companies it was started with")
    order = sorted(groups.items(), key=lambda kv: (kv[1][0].form != "8-K", kv[1][0].date_filed, kv[0]))
    counts["accessions"] = len(order)
    originals = [_Filing(accession, group) for accession, group in order if group[0].form == "8-K"]
    amendments = [_Filing(accession, group) for accession, group in order if group[0].form != "8-K"]
    try:
        run.run_phase(originals)
        run.run_phase(amendments)
        if run.missing or run.held:                       # cannot happen; a quarter is never `done` on a gap
            raise RuntimeError("the quarter still has a missing filing")
    except Exception:
        run.save("stopped")
        raise
    except KeyboardInterrupt:
        if run.missing:                                   # no error seen: no extra checkpoint, as before
            run.save("in-progress")
        raise
    run.save("done")
    return counts


def ingest_symbology(client: SecEdgarClient, writer, *, ciks: Iterable[str], run_id: str,
                     fetched_at: Optional[str] = None) -> dict:
    """Current tickers and former names per CIK (knowable at fetch: current-state data)."""
    counts = {"ciks": 0, "missing": 0, "symbols_written": 0}
    for cik in ciks:
        info = client.submissions(cik)
        stamp = fetched_at or now_utc()
        counts["ciks"] += 1
        if info is None:
            counts["missing"] += 1
            continue
        for ticker in info["tickers"]:
            counts["symbols_written"] += writer.add_symbol_interval(
                source="sec-submissions", symbol=ticker, security_key=f"cik:{info['cik']}", cik=info["cik"],
                basis="sec-submissions-current", fetched_at=stamp, knowable_at=stamp, run_id=run_id)
        writer.checkpoint(source="sec-submissions", scope_key=f"cik:{info['cik']}", state="done",
                          run_id=run_id, counts={"tickers": len(info["tickers"]),
                                                 "former_names": len(info["former_names"])})
    return counts


__all__ = ["SecEdgarClient", "IndexEntry", "FilingHeader", "parse_master_index", "parse_header",
           "parse_submissions", "parse_company_tickers_exchange", "quarter_index_path", "header_path",
           "ingest_quarter", "ingest_symbology", "earnings_event", "norm_cik", "SecFormatError",
           "EARNINGS_RULE", "HEADER_SKIP_RULE", "HEADER_ATTEMPTS_5XX", "RETRY_WAITS", "SKIP_COUNTS",
           "QuarterRefused"]
