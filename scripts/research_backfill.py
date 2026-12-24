"""
scripts/research_backfill.py
----------------------------
M09 (A5, owner decision D1): the research-store backfill orchestrator. OWNER-RUN ONLY:
no workflow runs it (tests/safety/test_m09_research_store_guards.py). It writes only the
LOCAL research store, never the production database, and the production pipeline never
reads what it writes (D2, A7).

    --plan                 dry run: requests, time and storage per source, and the free-disk
                           check. NO call is made and no store is opened.
    --status               progress: row counts per table and checkpoint states (counts only).
    --source SOURCE        M09: sec, sec-symbology, alpaca-assets, alpaca-news, alpaca-bars (SUPERSEDED by
                           alpaca-bars-v2: do not run), alpaca-actions.
                           M10A (research-store-v2, src/research_store/backfill_v2.py): sec-listing-forms,
                           security-master-build, alpaca-bars-v2, alpaca-actions-v2, universe-v2-build,
                           sec-subtype-docs (see RUNBOOK_RESEARCH_BACKFILL.md in the M10A folder for the order).
                           M10A2 (research-store-v3, src/research_store/backfill_v3.py): sec-cover-v2,
                           security-master-v3-build, alpaca-bars-v3, bar-validation-v2, universe-v3-build; and
                           sec-subtype-docs now reads universe-v3 (`subtype-scope-v3`). SUPERSEDED and REFUSED:
                           `sec-listing-forms --steps cover` (dei-cover-v1), security-master-build, alpaca-bars-v2
                           daily series (--minute-pairs stays allowed) and universe-v2-build (see
                           RUNBOOK_RESEARCH_BACKFILL_V3.md in the M10A2 folder for the order).
    --migrate              open the store once with the writer: the additive research-store-v2 migration
                           (idempotent; also done by every v2 source). No request.
    --from / --to          the period (YYYY-MM-DD; default 2016-01-01 to today, D4). For the v2 sources the
                           default end is 2026-11-30 and a later end is refused (E9: nothing after it is
                           used in M10); sec-listing-forms starts its quarter indexes at 1996-01-01.
    --mode MODE            v2: strict (default) or static-reference (a named relaxation): the master build
                           to make or to use.
    --build-id ID          v2: the master build to use (default: the latest build of --mode).
    --steps LIST           sec-listing-forms only: index,submissions (default both). The `cover` step
                           (dei-cover-v1) is superseded and refused: run --source sec-cover-v2.
    --minute-pairs @FILE   alpaca-bars-v2 only: fetch MINUTE bars for `security_id,symbol,YYYY-MM-DD` lines
                           (on demand, entry variants A and C) instead of daily bars.
    --limit N              sec-subtype-docs only: at most N documents (the Part B sample: about 20).
                           sec-subtype-docs (`subtype-scope-v2`) fetches only 8-Ks of universe-v2 members on the
                           decision session: run it AFTER universe-v2-build; it prints the exact target count
                           (`"step": "scope"`) before its first request.
    --sample LIST          a comma-separated sample: `SYMBOL`, `SYMBOL:CIK` or `CIK:<digits>`
                           (or `@file` with one entry per line). Writes go to the SAMPLE store
                           and the D11 budgets apply (SEC 2,000, Alpaca 1,500 requests). For the v2
                           sources the E14 caps apply CUMULATIVELY over every v2 run of the sample
                           store (SEC 1,000, Alpaca 500 requests in all).
    --resume               continue a run that stopped (a checkpoint not `done`). Without it a
                           source with unfinished checkpoints is refused, so a resume is always
                           deliberate. Finished windows are never requested again.
    --max-requests N       a hard request cap for this run (stops cleanly when reached).
    --sec-concurrency N    M10A3 (`sec-fetch-parallel-v1`, src/research_store/sec_parallel.py): up to N SEC
                           requests in flight (1-6; default 1 = the serial path, unchanged). The cap stays 8
                           requests per rolling second for the whole process, back-offs pause every worker, one
                           thread writes the store, and the facts, checkpoints, messages and exit codes are the
                           serial ones. Above 1 only for sec, sec-cover-v2 and sec-subtype-docs.
    --store PATH          override the store file (default: _research_store\\research.db, or
                           _research_store\\sample\\research_sample.db with --sample).

Behaviour: idempotent (facts are content-hashed, INSERT OR IGNORE); checkpoints per source,
symbol batch and period, committed with the facts before them, so the run is safe to
interrupt at any moment; the SEC (8/s) and Alpaca (150/min) rate limits are process-global;
every run is recorded in rs_ingestion_runs, with its responses counted by status class
(`http_2xx`, `http_404`, `http_403`, `http_429`, `http_5xx`, `http_network-error`); the log
lines are COUNTS ONLY (no secret, no header, no headline or other content).

Exit codes: 0 finished; 2 usage or refused (store location, unfinished run without --resume,
missing prerequisite); 3 a secret file is missing (the message names the variable);
4 the request cap was reached (stopped, resumable); 5 the vendor refused repeatedly (403s;
stopped, resumable); 130 interrupted (resumable); 1 unexpected error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.research_store import backfill_v2, backfill_v3, location, local_secrets, sec_parallel, sizing  # noqa: E402
from src.research_store.http import TransportError, VendorStop  # noqa: E402
from src.research_store.rate_limit import BudgetExceeded, RequestBudget  # noqa: E402

SOURCES_V1 = ("sec", "sec-symbology", "alpaca-assets", "alpaca-news", "alpaca-bars", "alpaca-actions")
SOURCES = SOURCES_V1 + backfill_v2.SOURCES_V2 + backfill_v3.SOURCES_V3
#: The checkpoint `source` names each CLI source writes (for the --resume refusal).
CHECKPOINT_PREFIX = {"sec": "sec-edgar", "sec-symbology": "sec-submissions", "alpaca-assets": "alpaca-assets",
                     "alpaca-news": "alpaca-news", "alpaca-bars": "alpaca-bars", "alpaca-actions": "alpaca-actions"}
#: D11 / §B1 hard caps for a sample run (per run, per vendor).
SAMPLE_BUDGETS = {"sec": 2000, "alpaca": 1500}
#: M10A E14: hard caps for the v2 sources on a sample store, CUMULATIVE over every v2 run of that store.
SAMPLE_BUDGETS_V2 = {"sec": 1000, "alpaca": 500}
#: M10A2 §8.2: hard caps for the v3 sources on a sample store, CUMULATIVE over every run of that store (all sources).
SAMPLE_BUDGETS_V3 = {"sec": 15000, "alpaca": 3000}
DEFAULT_START = "2016-01-01"
V2_LAST_DAY = "2026-11-30"
V3_DEFAULT_LAST_DAY = backfill_v3.DEV_LAST_DAY
SYMBOLS_PER_REQUEST = 100

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_SECRET, EXIT_BUDGET, EXIT_VENDOR, EXIT_INTERRUPTED = 0, 1, 2, 3, 4, 5, 130


class Refused(Exception):
    """A usage refusal; the message names the rule, never a value."""


# ---------------------------------------------------------------------------- inputs
def parse_day(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise Refused(f"not a YYYY-MM-DD date: {text!r}") from None


def parse_sample(text: Optional[str]) -> List[Dict[str, Optional[str]]]:
    """Sample entries: SYMBOL, SYMBOL:CIK or CIK:<digits>; `@file` reads one entry per line (# comments)."""
    if not text:
        return []
    if text.startswith("@"):
        with open(text[1:], encoding="utf-8") as handle:
            raw = [line.split("#", 1)[0].strip() for line in handle]
    else:
        raw = [part.strip() for part in text.split(",")]
    out, seen = [], set()
    for entry in raw:
        if not entry:
            continue
        head, _, tail = entry.partition(":")
        if head.upper() == "CIK":
            symbol, cik = None, tail
        else:
            symbol, cik = head.upper(), (tail or None)
        if symbol is not None and not all(ch.isalnum() or ch in ".-" for ch in symbol):
            raise Refused(f"not a ticker symbol: {symbol!r}")
        if cik is not None and (not cik.isdigit() or len(cik) > 10):
            raise Refused(f"not a CIK: {cik!r}")
        key = (symbol, cik.zfill(10) if cik else None)
        if key not in seen:
            seen.add(key)
            out.append({"symbol": symbol, "cik": key[1]})
    if not out:
        raise Refused("the sample is empty")
    return out


def quarters_between(start: date, end: date) -> List[Tuple[int, int]]:
    out, year, quarter = [], start.year, (start.month - 1) // 3 + 1
    while (year, quarter) <= (end.year, (end.month - 1) // 3 + 1):
        out.append((year, quarter))
        year, quarter = (year + 1, 1) if quarter == 4 else (year, quarter + 1)
    return out


def _windows(start: date, end: date, step_months: int) -> List[Tuple[str, str]]:
    out, cursor = [], start
    while cursor <= end:
        month = cursor.month - 1 + step_months
        nxt = date(cursor.year + month // 12, month % 12 + 1, 1)
        if step_months == 12:
            nxt = date(cursor.year + 1, 1, 1)
        last = min(end, nxt - timedelta(days=1))
        out.append((cursor.isoformat(), last.isoformat()))
        cursor = nxt
    return out


def month_windows(start: date, end: date) -> List[Tuple[str, str]]:
    return _windows(start, end, 1)


def year_windows(start: date, end: date) -> List[Tuple[str, str]]:
    return _windows(start, end, 12)


def batches(items: Sequence[str], size: int) -> List[List[str]]:
    return [list(items[i:i + size]) for i in range(0, len(items), size)]


def emit(record: dict) -> None:
    """One JSON line of COUNTS (and scope labels): never a secret, a header or content."""
    print(json.dumps(record, sort_keys=True), flush=True)


# ---------------------------------------------------------------------------- plan / status
def run_plan(args, sample) -> int:
    start, end = parse_day(args.start), parse_day(args.end)
    n = len(sample)
    defaults = sizing.Assumptions()
    if sample:
        assumptions = sizing.Assumptions(
            sec_universe_share=min(1.0, n / 7000), bar_symbols=n,
            news_items_per_day=max(1, round(defaults.news_items_per_day * n / defaults.bar_symbols)),
            corporate_actions_per_year=max(1, round(defaults.corporate_actions_per_year * n / defaults.bar_symbols)),
            universe_rows_per_session=n)
    else:
        assumptions = defaults
    result = sizing.plan(start.year, end.year, assumptions)
    store = args.store or str(location.sample_store_path() if sample else location.full_store_path())
    disk = sizing.check_free_disk(store, result["required_free_bytes"])
    print(f"PLAN {result['version']} {start.isoformat()} .. {end.isoformat()} "
          f"({'sample of ' + str(n) if sample else 'full universe'}); volumes are {result['evidence']}")
    for name, entry in result["sources"].items():
        print(f"  {name:15} requests {entry['requests']:>10,}   time {sizing.human_seconds(entry['seconds']):>12}"
              f"   rows {entry['rows']:>12,}   storage {sizing.human_bytes(entry['stored_bytes'])}")
    print(f"  total storage {sizing.human_bytes(result['total_stored_bytes'])}; required free "
          f"{sizing.human_bytes(result['required_free_bytes'])}; free on the store drive "
          f"{sizing.human_bytes(disk['free_bytes'])}: {'ENOUGH' if disk['enough'] else 'NOT ENOUGH'}")
    v2 = backfill_v2.plan_v2(start.isoformat(), min(end.isoformat(), V2_LAST_DAY), n, mode=args.mode)
    print(f"PLAN research-store-v2 sources (M10A; ESTIMATES from SECURITY_MASTER_V2_DESIGN.md, NOT VERIFIED; "
          f"SEC 8/s, Alpaca 150/min; mode {args.mode})")
    for name, entry in v2.items():
        label = "total" if name == "_total" else name
        extra = f"   daytime sessions {entry['daytime_sessions']}" if name == "_total" else ""
        was = f"   (was {entry['was']:,})" if entry.get("was") else ""
        print(f"  {label:22} requests {entry['requests']:>10,}{was}   time {sizing.human_seconds(entry['seconds']):>12}"
              f"{extra}   ({entry['basis']})")
    v3 = backfill_v3.plan_v3(mode=args.mode)
    print(f"PLAN research-store-v3 sources (M10A2; ESTIMATES, NOT VERIFIED; at the caps SEC 8/s and Alpaca 150/min, "
          f"and at the M10A Part B measured rates; mode {args.mode})")
    for name, entry in v3.items():
        label = "total" if name == "_total" else name
        extra = (f"   daytime sessions {entry['daytime_sessions']} (measured rates: "
                 f"{entry['daytime_sessions_measured_rate']})") if name == "_total" else ""
        print(f"  {label:24} requests {entry['requests']:>10,}   time {sizing.human_seconds(entry['seconds']):>12}"
              f"   measured-rate time {sizing.human_seconds(entry['seconds_measured_rate']):>12}{extra}"
              f"   ({entry['basis']})")
    print(f"  {sec_parallel.describe(args.sec_concurrency)}")
    print("  no request was made; no store was opened")
    return EXIT_OK


def run_status(args, sample) -> int:
    from src.research_store.reader import ResearchStoreReadError, ResearchStoreReader
    store = args.store or str(location.sample_store_path() if sample or args.sample_store else location.full_store_path())
    try:
        with ResearchStoreReader(store) as reader:
            emit({"status": "counts", **reader.counts()})
            emit({"status": "runs", **reader.run_events()})
            for source, states in reader.checkpoint_states().items():
                emit({"status": "checkpoints", "source": source, **states})
    except ResearchStoreReadError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_USAGE
    return EXIT_OK


def run_migrate(args, sample) -> int:
    """The additive research-store-v2 migration (idempotent; the writer runs it on open). No request."""
    from src.research_store.writer import ResearchStoreWriter
    store = args.store or str(location.sample_store_path() if sample or args.sample_store else location.full_store_path())
    try:
        with ResearchStoreWriter(store) as writer:
            writer.commit()
    except location.ResearchStoreLocationError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_USAGE
    emit({"migrate": "research-store-v2+v3", "status": "done"})
    return EXIT_OK


# ---------------------------------------------------------------------------- sources
def _sec_client(ctx, budget):
    from src.research_store.sec_edgar import SecEdgarClient
    kwargs = {"transport": ctx["transport"], "budget": budget, "contact": ctx.get("sec_contact")}
    if ctx.get("sec_limiter"):
        kwargs["limiter"] = ctx["sec_limiter"]
    if ctx.get("sleep"):
        kwargs["sleep"] = ctx["sleep"]
    if ctx.get("sec_concurrency", 1) > 1:              # M10A3: sec-fetch-parallel-v1 (main() checked the source)
        kwargs["concurrency"] = ctx["sec_concurrency"]
    client = SecEdgarClient(**kwargs)
    ctx.setdefault("http", []).append(client.http)
    ctx.setdefault("clients", []).append(client)
    return client


def _alpaca_source(ctx, budget):
    from src.research_store.alpaca import AlpacaClient, AlpacaPriceSource
    kwargs = {"transport": ctx["transport"], "budget": budget, "keys": ctx.get("alpaca_keys")}
    if ctx.get("alpaca_limiter"):
        kwargs["limiter"] = ctx["alpaca_limiter"]
    if ctx.get("sleep"):
        kwargs["sleep"] = ctx["sleep"]
    client = AlpacaClient(**kwargs)
    ctx.setdefault("http", []).append(client.http)
    return client, AlpacaPriceSource(client)


def _sample_ciks(client, sample, totals) -> set:
    ciks = {e["cik"] for e in sample if e["cik"]}
    need = {e["symbol"] for e in sample if e["symbol"] and not e["cik"]}
    if need:
        by_ticker = {row["ticker"].upper(): row["cik"] for row in client.company_tickers_exchange()
                     if isinstance(row.get("ticker"), str)}
        totals["ticker_lookups"] = 1
        found = {by_ticker[s] for s in need if s in by_ticker}
        totals["symbols_without_cik"] = len(need - set(by_ticker))
        ciks |= {str(c).zfill(10) for c in found}
    return ciks


#: M09 Part B fix: the security types a full bars/actions run fetches. `uncertain` is included because
#: `universe-v1` admits an `uncertain` security once SEC data confirms it (an 8-K by its linked CIK).
#: Measured on the live asset master (B2): most NYSE common stocks carry no type keyword in the vendor
#: name, so they are `uncertain`; without their bars the universe would exclude them as `no-bars`.
FULL_RUN_TYPES = ("common_stock", "uncertain")


def _universe_symbols(store) -> List[str]:
    """Bar/action symbols for a full run: allowed-exchange securities of the asset master whose type
    `universe-v1` can admit (`FULL_RUN_TYPES`), inactive included."""
    from src.research_store.reader import ResearchStoreReader
    from src.research_store.universe import ALLOWED_EXCHANGES
    with ResearchStoreReader(store) as reader:
        rows = reader.static_reference("rs_securities")
    symbols = sorted({r["symbol"] for r in rows if r.get("symbol") and r["security_type"] in FULL_RUN_TYPES
                      and r.get("exchange") in ALLOWED_EXCHANGES})
    if not symbols:
        raise Refused("no common stocks in the store yet: run --source alpaca-assets first")
    return symbols


def _v2_cap(args, sample, writer, vendor: str) -> Optional[int]:
    """The request cap of a v2 run: --max-requests, and on a sample store the E14 cap minus what earlier v2
    runs of that store used (cumulative; refused when nothing is left)."""
    cap = args.max_requests
    if sample or args.sample_store:
        from src.research_store.reader_v2 import ResearchStoreReaderV2
        with ResearchStoreReaderV2(writer.path) as reader:
            used = reader.requests_used_by(s for s, v in backfill_v2.VENDOR_OF.items() if v == vendor)
        left = SAMPLE_BUDGETS_V2[vendor] - used
        if left <= 0:
            raise Refused(f"the E14 {vendor} cap for this sample store is used up")
        cap = left if cap is None else min(cap, left)
    return cap


def run_source_v2(args, sample, ctx, writer, run_id, totals) -> None:
    start, end = args.start, args.end
    source = args.source
    vendor = backfill_v2.VENDOR_OF[source]
    budget = RequestBudget(vendor, _v2_cap(args, sample, writer, vendor)) if vendor else None
    ctx["budget"] = budget
    cik_filter = None
    if sample and source in ("sec-listing-forms", "sec-subtype-docs", "alpaca-bars-v2"):
        cik_filter = {e["cik"] for e in sample if e["cik"]} or None
        if cik_filter is None:
            raise Refused("a v2 sample needs CIKs (SYMBOL:CIK or CIK:<digits>)")
    collect = lambda record: (emit(record), backfill_v2._add(totals, {k: v for k, v in record.items()
                                                                      if k not in ("scope",)}))
    try:
        if source == "sec-listing-forms":
            steps = tuple(x.strip() for x in (args.steps or "index,submissions").split(",") if x.strip())
            if not steps or set(steps) - set(backfill_v2.LISTING_STEPS):
                raise Refused("--steps is a comma list of index, submissions")
            if set(steps) & set(backfill_v3.SUPERSEDED_STEPS):
                raise Refused("the cover step (dei-cover-v1) is superseded (M10A2): run --source sec-cover-v2")
            backfill_v2.listing_forms(_sec_client(ctx, budget), writer, start=start, end=end, run_id=run_id,
                                      emit=collect, cik_filter=cik_filter, steps=steps)
        elif source == "security-master-build":
            raise Refused(f"{source} is superseded (M10A2): run --source {backfill_v3.SUPERSEDED_SOURCES[source]}")
        elif source == "alpaca-actions-v2":
            client, _source = _alpaca_source(ctx, budget)
            backfill_v2.actions(client, writer, start=start, end=end, run_id=run_id, emit=collect)
        elif source == "alpaca-bars-v2":
            client, _source = _alpaca_source(ctx, budget)
            if args.minute_pairs:
                from src.research_store.bars_v2 import fetch_minute_bars
                if not args.minute_pairs.startswith("@"):
                    raise Refused("--minute-pairs takes @FILE")
                with open(args.minute_pairs[1:], encoding="utf-8") as handle:
                    pairs = backfill_v2.parse_minute_pairs(handle)
                collect({"source": "alpaca-bars-v2", "step": "minute",
                         **fetch_minute_bars(client, writer, pairs=pairs, run_id=run_id)})
            else:
                raise Refused(f"{source} daily series are superseded (M10A2): run --source "
                              f"{backfill_v3.SUPERSEDED_SOURCES[source]}")
        elif source == "sec-subtype-docs":
            targets, scope = _with_build_v3(writer, args, lambda reader, build: backfill_v3.subtype_scope_v3(
                reader, family=args.mode, build_id=build, start=start, end=end, cik_filter=cik_filter))
            emit({"source": "sec-subtype-docs", "step": "scope", "mode": args.mode, **scope,
                  "limit": args.limit})    # the exact count, before any request (Ctrl+C here costs nothing)
            targets = targets[:args.limit] if args.limit else targets
            backfill_v3.subtype_documents_v3(_sec_client(ctx, budget), writer, targets=targets, run_id=run_id,
                                             emit=collect)
        elif source == "universe-v2-build":
            raise Refused(f"{source} is superseded (M10A2): run --source {backfill_v3.SUPERSEDED_SOURCES[source]}")
    except backfill_v2.BackfillRefused as exc:
        raise Refused(str(exc)) from None


def _v3_cap(args, sample, writer, vendor: str) -> Optional[int]:
    """The request cap of a v3 run: --max-requests, and on a sample store the M10A2 §8.2 cap minus what EVERY
    earlier run of that store used from this vendor (cumulative; refused when nothing is left)."""
    cap = args.max_requests
    if sample or args.sample_store:
        from src.research_store.reader_v2 import ResearchStoreReaderV2
        with ResearchStoreReaderV2(writer.path) as reader:
            sources = [s for s in SOURCES if _vendor_of(s) == vendor]
            used = reader.requests_used_by(sources)
        left = SAMPLE_BUDGETS_V3[vendor] - used
        if left <= 0:
            raise Refused(f"the M10A2 {vendor} cap for this sample store is used up")
        cap = left if cap is None else min(cap, left)
    return cap


def _vendor_of(source: str) -> Optional[str]:
    if source in backfill_v3.VENDOR_OF:
        return backfill_v3.VENDOR_OF[source]
    if source in backfill_v2.VENDOR_OF:
        return backfill_v2.VENDOR_OF[source]
    return "sec" if source.startswith("sec") else "alpaca"


def run_source_v3(args, sample, ctx, writer, run_id, totals) -> None:
    start, end, source = args.start, args.end, args.source
    vendor = backfill_v3.VENDOR_OF[source]
    budget = RequestBudget(vendor, _v3_cap(args, sample, writer, vendor)) if vendor else None
    ctx["budget"] = budget
    cik_filter = None
    if sample and source in ("sec-cover-v2", "alpaca-bars-v3"):
        cik_filter = {e["cik"] for e in sample if e["cik"]} or None
        if cik_filter is None:
            raise Refused("a v3 sample needs CIKs (SYMBOL:CIK or CIK:<digits>)")
    # a `"step": "scope"` record announces the targets; only the step's own result is added to the run totals
    # (M10A2 Part B: the sample's cover run reported its targets twice)
    collect = lambda record: (emit(record), None if record.get("step") == "scope" else backfill_v2._add(
        totals, {k: v for k, v in record.items() if k not in ("scope",)}))
    try:
        if source == "sec-cover-v2":
            backfill_v3.cover_v2(_sec_client(ctx, budget), writer, end=end, run_id=run_id, emit=collect,
                                 cik_filter=cik_filter)
        elif source == "security-master-v3-build":
            backfill_v3.master_build_v3(writer, family=args.mode, run_id=run_id, emit=collect)
        elif source == "alpaca-bars-v3":
            client, _source = _alpaca_source(ctx, budget)
            series = _with_build_v3(writer, args, lambda reader, build: backfill_v3.bars_series(
                reader, family=args.mode, build_id=build, start=start, end=end, cik_filter=cik_filter))
            emit({"source": "alpaca-bars-v3", "step": "scope", "series": len(series)})
            backfill_v3.bars_v3(client, writer, series=series, run_id=run_id, emit=collect)
        elif source == "bar-validation-v2":
            build = _with_build_v3(writer, args, lambda reader, build: build)
            backfill_v3.validation(writer, family=args.mode, build_id=build, end=end, run_id=run_id, emit=collect)
        elif source == "universe-v3-build":
            build = _with_build_v3(writer, args, lambda reader, build: build)
            backfill_v3.universe_v3(writer, family=args.mode, build_id=build, start=start, end=end, run_id=run_id,
                                    emit=collect)
    except backfill_v2.BackfillRefused as exc:
        raise Refused(str(exc)) from None


def _with_build_v3(writer, args, use):
    from src.research_store.reader_v3 import ResearchStoreReaderV3
    with ResearchStoreReaderV3(writer.path) as reader:
        build = args.build_id or backfill_v3.latest_build_v3(reader, args.mode)
        if not build:
            raise Refused(f"no {args.mode} security-master-v3 build: run --source security-master-v3-build first")
        if not build.startswith("sm3-"):
            raise Refused("a security-master-v2 build is superseded (M10A2): use a security-master-v3 build")
        from src.research_store.security_master_v3 import SupersededBuild, require_current_build
        try:
            require_current_build(reader, build)
        except SupersededBuild as exc:
            raise Refused(str(exc)) from None
        return use(reader, build)


def _with_build(writer, args, use):
    from src.research_store.reader_v2 import ResearchStoreReaderV2
    with ResearchStoreReaderV2(writer.path) as reader:
        build = args.build_id or backfill_v2.latest_build(reader, args.mode)
        if not build:
            raise Refused(f"no {args.mode} security-master build: run --source security-master-build first")
        return use(reader, build)


def run_source(args, sample, ctx, writer, run_id, totals) -> None:
    if args.source in backfill_v3.SOURCES_V3:
        return run_source_v3(args, sample, ctx, writer, run_id, totals)
    if args.source in backfill_v2.SOURCES_V2:
        return run_source_v2(args, sample, ctx, writer, run_id, totals)
    start, end = parse_day(args.start), parse_day(args.end)
    vendor = "sec" if args.source.startswith("sec") else "alpaca"
    cap = args.max_requests if args.max_requests is not None else (SAMPLE_BUDGETS[vendor] if sample else None)
    budget = RequestBudget(vendor, cap)
    ctx["budget"] = budget
    symbols = [e["symbol"] for e in sample if e["symbol"]]

    if args.source == "sec":
        from src.research_store.sec_edgar import SKIP_COUNTS, QuarterRefused, ingest_quarter
        client = _sec_client(ctx, budget)
        cik_filter = _sample_ciks(client, sample, totals) if sample else None
        if sample and not cik_filter:
            raise Refused("no sample entry resolved to a CIK")
        for year, quarter in quarters_between(start, end):
            progress: dict = {}
            try:
                counts = ingest_quarter(client, writer, year=year, quarter=quarter, run_id=run_id,
                                        cik_filter=cik_filter, progress=progress)
            except BaseException as exc:     # M10A4: a stopped quarter's skipped headers still reach the final line
                _add(totals, {key: progress[key] for key in SKIP_COUNTS if key in progress})
                if isinstance(exc, QuarterRefused):
                    raise Refused(str(exc)) from None
                raise
            emit({"source": "sec", "scope": f"{year}Q{quarter}", **counts})
            _add(totals, counts)
    elif args.source == "sec-symbology":
        from src.research_store.reader import ResearchStoreReader
        from src.research_store.sec_edgar import ingest_symbology
        client = _sec_client(ctx, budget)
        if sample:
            ciks = sorted(_sample_ciks(client, sample, totals))
        else:
            with ResearchStoreReader(writer.path) as reader:
                ciks = reader.filing_ciks()
        if not ciks:
            raise Refused("no CIKs: run --source sec first, or give --sample")
        counts = ingest_symbology(client, writer, ciks=ciks, run_id=run_id)
        emit({"source": "sec-symbology", **counts})
        _add(totals, counts)
    elif args.source == "alpaca-assets":
        from src.research_store.alpaca import ingest_assets
        _client, source = _alpaca_source(ctx, budget)
        counts = ingest_assets(source, writer, run_id=run_id)
        emit({"source": "alpaca-assets", **counts})
        _add(totals, counts)
    elif args.source == "alpaca-news":
        from src.research_store.alpaca import ingest_news
        client, _source = _alpaca_source(ctx, budget)
        for first, last in month_windows(start, end):
            counts = ingest_news(client, writer, symbols=symbols or None, start=first, end=last, run_id=run_id)
            emit({"source": "alpaca-news", "scope": first[:7], **counts})
            _add(totals, counts)
    elif args.source in ("alpaca-bars", "alpaca-actions"):
        from src.research_store.alpaca import ingest_actions, ingest_bars
        _client, source = _alpaca_source(ctx, budget)
        universe = symbols or _universe_symbols(writer.path)
        ingest = ingest_bars if args.source == "alpaca-bars" else ingest_actions
        for index, batch in enumerate(batches(universe, args.symbols_per_request)):
            for first, last in year_windows(start, end):
                counts = ingest(source, writer, symbols=batch, start=first, end=last, run_id=run_id)
                emit({"source": args.source, "scope": f"batch{index:04d}:{first[:4]}", "symbols": len(batch),
                      **counts})
                _add(totals, counts)


def _add(totals: dict, counts: dict) -> None:
    for key, value in counts.items():
        if isinstance(value, int) and not isinstance(value, bool):
            totals[key] = totals.get(key, 0) + value
        elif key == "skipped":
            totals["windows_skipped"] = totals.get("windows_skipped", 0) + 1


# ---------------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--source", choices=SOURCES)
    mode.add_argument("--migrate", action="store_true")
    parser.add_argument("--from", dest="start", default=None)
    parser.add_argument("--to", dest="end", default=None)
    parser.add_argument("--mode", dest="mode", choices=("strict", "static-reference"), default="strict")
    parser.add_argument("--build-id", default=None)
    parser.add_argument("--steps", default=None)
    parser.add_argument("--minute-pairs", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--sample", default=None)
    parser.add_argument("--sample-store", action="store_true", help="--status of the sample store")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-requests", type=int, default=None)
    parser.add_argument("--sec-concurrency", type=int, default=1)
    parser.add_argument("--symbols-per-request", type=int, default=SYMBOLS_PER_REQUEST)
    parser.add_argument("--store", default=None)
    return parser


def main(argv=None, *, transport=None, sec_contact=None, alpaca_keys=None, sec_limiter=None,
         alpaca_limiter=None, sleep=None) -> int:
    """`transport`, secrets, limiters and `sleep` are injected by tests; the owner run uses the real ones."""
    args = build_parser().parse_args(argv)
    v3 = args.source in backfill_v3.SOURCES_V3
    v2 = args.source in backfill_v2.SOURCES_V2 or v3
    if args.start is None:
        args.start = backfill_v2.LISTING_START if args.source == "sec-listing-forms" else DEFAULT_START
    if args.end is None:
        args.end = V3_DEFAULT_LAST_DAY if v3 else (V2_LAST_DAY if v2 else date.today().isoformat())
    try:
        if v2 and args.end > V2_LAST_DAY:
            raise Refused("the v2 sources use nothing after 2026-11-30 (E9)")
        if args.limit is not None and args.limit < 1:
            raise Refused("--limit must be at least 1")
        sample = parse_sample(args.sample)
        if args.max_requests is not None and args.max_requests < 1:
            raise Refused("--max-requests must be at least 1")
        if not 1 <= args.symbols_per_request <= 500:
            raise Refused("--symbols-per-request must be between 1 and 500")
        try:
            sec_parallel.check_concurrency(args.sec_concurrency)
        except ValueError as exc:
            raise Refused(str(exc)) from None
        if args.sec_concurrency > 1 and args.source and args.source not in sec_parallel.PARALLEL_SOURCES:
            raise Refused(f"--sec-concurrency above 1 ({sec_parallel.TRANSPORT_ID}) applies only to "
                          f"{', '.join(sec_parallel.PARALLEL_SOURCES)}")
        start, end = parse_day(args.start), parse_day(args.end)
        if end < start:
            raise Refused("--to is before --from")
        if args.plan:
            return run_plan(args, sample)
        if args.status:
            return run_status(args, sample)
        if args.migrate:
            return run_migrate(args, sample)
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_USAGE

    from src.research_store.writer import ResearchStoreWriter
    store = args.store or str(location.sample_store_path() if sample else location.full_store_path())
    try:
        writer = ResearchStoreWriter(store)
    except location.ResearchStoreLocationError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_USAGE
    totals: dict = {}
    with writer:
        prefixes = backfill_v3.CHECKPOINT_SOURCES.get(args.source) or backfill_v2.CHECKPOINT_SOURCES.get(args.source) \
            or (CHECKPOINT_PREFIX[args.source],)
        unfinished = [scope for prefix in prefixes for scope in writer.unfinished_scopes(prefix)]
        if unfinished and not args.resume:
            print(f"REFUSED: {len(unfinished)} unfinished window(s) of {args.source} from an earlier run; "
                  f"pass --resume to continue them", file=sys.stderr)
            return EXIT_USAGE
        parallel = args.sec_concurrency > 1
        if transport is None:
            from src.research_store.http import RequestsTransport
            # M10A3: one keep-alive session per worker thread (a requests.Session is not thread-safe)
            transport = sec_parallel.ThreadLocalTransport(RequestsTransport) if parallel else RequestsTransport()
        ctx = {"transport": transport, "sec_contact": sec_contact, "alpaca_keys": alpaca_keys,
               "sec_limiter": sec_limiter, "alpaca_limiter": alpaca_limiter, "sleep": sleep,
               "sec_concurrency": args.sec_concurrency}
        parameters = {"from": args.start, "to": args.end, "sample_size": len(sample), "resume": args.resume,
                      "max_requests": args.max_requests, "resumed_windows": len(unfinished)}
        if parallel:                                     # recorded only off the default, so a serial run is unchanged
            parameters.update(sec_transport=sec_parallel.TRANSPORT_ID, sec_concurrency=args.sec_concurrency)
            totals["sec_concurrency"] = args.sec_concurrency
        run_id = writer.start_run(args.source, parameters)
        outcome, code, detail = "finished", EXIT_OK, None
        try:
            try:
                run_source(args, sample, ctx, writer, run_id, totals)
            finally:
                for client in ctx.get("clients", []):    # M10A3: stops the worker threads of a parallel client
                    client.close()
        except local_secrets.MissingSecretError as exc:
            outcome, code, detail = "failed", EXIT_SECRET, str(exc)
        except BudgetExceeded:
            outcome, code, detail = "stopped", EXIT_BUDGET, "request cap reached"
        except VendorStop as exc:
            outcome, code, detail = "stopped", EXIT_VENDOR, f"{exc.vendor}: {exc.reason}"
        except TransportError as exc:
            outcome, code, detail = "stopped", EXIT_VENDOR, f"transport error {exc}"
        except Refused as exc:
            outcome, code, detail = "failed", EXIT_USAGE, str(exc)
        except KeyboardInterrupt:
            outcome, code, detail = "stopped", EXIT_INTERRUPTED, "interrupted"
        except Exception as exc:  # noqa: BLE001 -- recorded by class name only (no data in the message)
            outcome, code, detail = "failed", EXIT_ERROR, f"unexpected {type(exc).__name__}"
        budget = ctx.get("budget")
        if budget is not None:
            totals["requests_used"] = budget.used
        for http in ctx.get("http", []):  # responses by status class (B1: every error class is recorded)
            for status_class, count in dict(http.stats).items():     # a copy (M10A3: workers may still answer)
                totals[f"http_{status_class}"] = totals.get(f"http_{status_class}", 0) + count
        writer.end_run(run_id, args.source, outcome, totals, detail)
    emit({"run": outcome, "source": args.source, **{k: v for k, v in totals.items() if v is not None}})
    if code != EXIT_OK:
        hint = " (resumable: run again with --resume)" if code in (EXIT_BUDGET, EXIT_VENDOR, EXIT_INTERRUPTED) else ""
        print(f"{outcome.upper()}: {detail}{hint}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
