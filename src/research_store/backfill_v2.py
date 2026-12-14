"""
src/research_store/backfill_v2.py
---------------------------------
M10A A9: the six `research-store-v2` backfill sources behind `scripts/research_backfill.py`.
Every source is resumable (checkpoints committed with the facts before them; finished scopes are
never requested again) and honours the per-run request cap (`RequestBudget`).

| --source | Vendor | Unit of work / checkpoint | Needs first |
|---|---|---|---|
| `sec-listing-forms` | SEC | L1 one `master.idx` per quarter (`sec-listing-index`); L2 submissions per CIK (`sec-listing-submissions`); L3 cover pages per filing (`sec-cover`) | — |
| `security-master-build` | none | one build (`security-master-build`) | listing forms |
| `alpaca-bars-v2` | Alpaca | one asof request series per (security, symbol, asof) (`alpaca-bars-v2`); minute bars on demand | a master build |
| `alpaca-actions-v2` | Alpaca | one month of all action types (`alpaca-actions-v2`) | — |
| `universe-v2-build` | none | one session (`universe-v2-build`) | a master build, bars v2 |
| `sec-subtype-docs` | SEC | one document per 8-K with 5.02/1.01/2.01 of a universe-v2 member (`sec-subtype-docs`) | the M09 8-K step, universe-v2 |

After bars v2, run `security-master-build` again (no request): trading cessation then corroborates
delistings, and in `static-reference` mode the validated `vendor-asof` links enter the build.
The universe is built for DEVELOPMENT dates only: holdout dates are refused by the sealed bar
reads, and are built after the one-time unseal (a later mission).

`subtype-scope-v2` (M10A gate G1 addendum, replacing `subtype-scope-v1` before any run): a subtype
document is fetched only for an original 8-K whose CIK is a universe-v2 member (allowed link
confidence) on the event's decision session, read exactly as the engines attach events
(`events_m10.decision_session`, `attach_securities`). So `sec-subtype-docs` runs AFTER
`universe-v2-build` and is refused for a development session the universe was not built for.
Holdout filings are counted and left for after the one-time unseal (their universe is sealed).
"""

from __future__ import annotations

import math
from collections import Counter
from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from src.research_store import security_master as sm
from src.research_store.holdout import DEV_END, DEV_START, HOLDOUT_END, HOLDOUT_START
from src.research_store.timeutil import ResearchCalendar, now_utc

SOURCES_V2 = ("sec-listing-forms", "security-master-build", "alpaca-bars-v2", "alpaca-actions-v2", "universe-v2-build",
              "sec-subtype-docs")
#: The checkpoint `source` names each CLI source writes (for the --resume refusal).
CHECKPOINT_SOURCES = {"sec-listing-forms": ("sec-listing-index", "sec-listing-submissions", "sec-cover"),
                      "security-master-build": ("security-master-build",), "alpaca-bars-v2": ("alpaca-bars-v2",),
                      "alpaca-actions-v2": ("alpaca-actions-v2",), "sec-subtype-docs": ("sec-subtype-docs",),
                      "universe-v2-build": ("universe-v2-build",)}
VENDOR_OF = {"sec-listing-forms": "sec", "security-master-build": None, "alpaca-bars-v2": "alpaca",
             "alpaca-actions-v2": "alpaca", "sec-subtype-docs": "sec", "universe-v2-build": None}
LISTING_START = "1996-01-01"
LISTING_STEPS = ("index", "submissions", "cover")
BENCHMARK = ("benchmark:SPY", "SPY")
SUBTYPE_ITEM_CODES = ("5.02", "1.01", "2.01")
SUBTYPE_SCOPE = "subtype-scope-v2"
MERGER_TYPES = ("cash_merger", "stock_merger", "stock_and_cash_merger")
ALLOWED_LINKS = sm.DEFAULT_ALLOWED_CONFIDENCE

Emit = Callable[[dict], None]


class BackfillRefused(Exception):
    """A prerequisite is missing; the message names it (never a value)."""


def _add(totals: dict, counts: dict) -> None:
    for key, value in counts.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            totals[key] = totals.get(key, 0) + value


def _reader(path):
    from src.research_store.reader_v2 import ResearchStoreReaderV2
    return ResearchStoreReaderV2(path)


def quarters(start: str, end: str) -> List[Tuple[int, int]]:
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    out, year, quarter = [], a.year, (a.month - 1) // 3 + 1
    while (year, quarter) <= (b.year, (b.month - 1) // 3 + 1):
        out.append((year, quarter))
        year, quarter = (year + 1, 1) if quarter == 4 else (year, quarter + 1)
    return out


# ---------------------------------------------------------------------------- SEC listing forms
def listing_forms(client, writer, *, start: str, end: str, run_id: str, emit: Emit,
                  cik_filter: Optional[set] = None, steps: Iterable[str] = LISTING_STEPS) -> dict:
    from src.research_store import sec_listing
    steps = tuple(steps)
    totals: dict = {}
    if "index" in steps:
        for year, quarter in quarters(start, end):
            counts = sec_listing.ingest_listing_quarter(client, writer, year=year, quarter=quarter, run_id=run_id,
                                                        cik_filter=cik_filter)
            emit({"source": "sec-listing-forms", "step": "index", "scope": f"{year}Q{quarter}", **counts})
            _add(totals, counts)
    if "submissions" in steps:
        with _reader(writer.path) as reader:
            ciks = {r["cik"] for r in reader.as_of_v2(now_utc()).listing_events()}
        if cik_filter is not None:
            ciks = (ciks & cik_filter) | set(cik_filter)
        counts = sec_listing.ingest_submissions(client, writer, ciks=sorted(ciks), run_id=run_id, since=start)
        emit({"source": "sec-listing-forms", "step": "submissions", **counts})
        _add(totals, counts)
    if "cover" in steps:
        with _reader(writer.path) as reader:
            view = reader.as_of_v2(now_utc())
            targets = sec_listing.select_cover_targets(view.filing_index(), view.listing_events())
        if cik_filter is not None:
            targets = [t for t in targets if t["cik"] in cik_filter]
        counts = sec_listing.ingest_cover_facts(client, writer, targets=targets, run_id=run_id)
        emit({"source": "sec-listing-forms", "step": "cover", "targets": len(targets), **counts})
        _add(totals, counts)
    return totals


# ---------------------------------------------------------------------------- security master
def vendor_reference(reader, cutoff: str) -> sm.VendorReference:
    """STATIC vendor reference data for a static-reference build (M09 asset master and SEC current
    tickers, v2 merger actions, and the validated asof links)."""
    assets = [{"symbol": r["symbol"], "name": r.get("name"), "exchange": r.get("exchange"),
               "security_type": r.get("security_type"), "type_basis": r.get("type_basis")}
              for r in reader.static_reference("rs_securities") if r.get("symbol")]
    current = {str(cik).zfill(10): sorted(symbols) for cik, symbols in reader.cik_symbols().items()}
    view = reader.as_of_v2(cutoff)
    mergers = [{"symbol": a["symbol"], "acquiree_symbol": a["symbol"], "effective_date": a["effective_date"],
                "action_type": a["action_type"]} for a in view.corporate_actions_v2()
               if a["action_type"] in MERGER_TYPES]
    return sm.VendorReference(assets=assets, current_tickers=current, merger_actions=mergers,
                              asof_links=reader.asof_validations())


def build_id_for(mode: str, build_time: str) -> str:
    return f"sm2-{mode}-{build_time.replace('-', '').replace(':', '')}"


def master_build(writer, *, mode: str, run_id: str, emit: Emit, build_time: Optional[str] = None) -> dict:
    if mode not in sm.MODES:
        raise BackfillRefused("--mode is strict or static-reference")
    build_time = build_time or now_utc()
    build_id = build_id_for(mode, build_time)
    with _reader(writer.path) as reader:
        view = reader.as_of_v2(build_time)
        evidence = sm.gather_evidence(view)
        if not evidence:
            raise BackfillRefused("no SEC listing evidence in the store: run --source sec-listing-forms first")
        vendor = vendor_reference(reader, build_time) if mode == "static-reference" else None
        master, links, counts = sm.build(evidence, mode=mode, build_time=build_time, vendor=vendor)
        sessions = reader.bar_sessions({r["security_id"] for r in master}, DEV_END.isoformat())
        if sessions:   # trading cessation corroborates delistings (bars v2 present; development dates only)
            master, links, counts = sm.build(evidence, mode=mode, build_time=build_time,
                                             sessions_by_security=sessions, vendor=vendor,
                                             sessions_until=DEV_END.isoformat())
        candidates = sm.link_candidates(master, evidence, vendor, build_time[:10]) if vendor else []
    written = sm.write_build(writer, master, links, build_id=build_id, mode=mode, build_cutoff=build_time,
                             fetched_at=build_time, run_id=run_id)
    confidence = Counter()
    for sid in {l["security_id"] for l in links}:
        best = sorted({l["confidence"] for l in links if l["security_id"] == sid}, key=sm.CONFIDENCE.index)[0]
        confidence[best] += 1
    result = {**counts, **written, "securities_with_cessation_evidence": len(sessions),
              "link_candidates": len(candidates), **{f"links_{k}": v for k, v in sorted(confidence.items())}}
    writer.checkpoint(source="security-master-build", scope_key=build_id, state="done", run_id=run_id, counts=result)
    emit({"source": "security-master-build", "build_id": build_id, "mode": mode, **result})
    return {"build_id": build_id, **result}


def latest_build(reader, mode: str) -> Optional[str]:
    builds = [b for b in reader.build_ids() if b["build_mode"] == mode]
    return builds[-1]["build_id"] if builds else None


def master_and_links(reader, mode: str, build_id: str) -> Tuple[List[dict], List[dict]]:
    if mode == "static-reference":
        return reader.static_security_master(build_id), reader.static_ticker_intervals(build_id)
    view = reader.as_of_v2(now_utc())
    return view.security_master(build_id), view.ticker_intervals(build_id)


# ---------------------------------------------------------------------------- bars v2
def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def bars_targets(reader, *, mode: str, build_id: str, start: str, end: str,
                 cik_filter: Optional[set] = None) -> List[dict]:
    """(security, symbol, asof, window) request series: every allowed-confidence link, the static-mode
    link candidates (to validate), and the SPY benchmark. asof lies inside the listing interval."""
    master, links = master_and_links(reader, mode, build_id)
    by_sid: Dict[str, List[dict]] = {}
    for row in master:
        if cik_filter is None or row["cik"] in cik_filter:
            by_sid.setdefault(row["security_id"], []).append(row)
    pairs: List[Tuple[str, str, Optional[str], Optional[str], str, Optional[str]]] = []
    for link in links:
        if link["security_id"] in by_sid and link["symbol"] and link["confidence"] in ALLOWED_LINKS:
            pairs.append((link["security_id"], link["symbol"], link.get("valid_from"), link.get("valid_to"),
                          link["confidence"], None))
    if mode == "static-reference":
        evidence = sm.gather_evidence(reader.as_of_v2(now_utc()))
        vendor = vendor_reference(reader, now_utc())
        for cand in sm.link_candidates([r for rows in by_sid.values() for r in rows], evidence, vendor,
                                       now_utc()[:10]):
            pairs.append((cand["security_id"], cand["symbol"], None, None, cand["candidate_source"], cand["asof_date"]))
    out, seen = [], set()
    for sid, symbol, valid_from, valid_to, source, asof_hint in pairs:
        rows = by_sid[sid]
        starts = [r["listed_from"] for r in rows if r.get("listed_from")]
        ends = [r["listed_to"] for r in rows if r.get("listed_to")]
        open_now = any(r.get("listed_to") is None for r in rows)
        lo = max([start] + ([valid_from] if valid_from else []) + ([min(starts)] if starts and
                                                                    not any(r.get("listed_from") is None for r in rows)
                                                                    else []))
        limits = [end] + ([_day_before(valid_to)] if valid_to else []) + ([_day_before(max(ends))] if ends and
                                                                           not open_now else [])
        hi = min(limits)
        asof = min(hi, asof_hint) if asof_hint else hi
        if lo > hi or asof < lo:
            continue
        key = (sid, symbol, asof)
        if key not in seen:
            seen.add(key)
            out.append({"security_id": sid, "symbol": symbol, "asof": asof, "start": lo, "end": hi,
                        "segments": rows, "candidate_source": source})
    out.append({"security_id": BENCHMARK[0], "symbol": BENCHMARK[1], "asof": end, "start": start, "end": end,
                "segments": [], "candidate_source": "benchmark"})
    return out


def bars(client, writer, *, targets: List[dict], run_id: str, emit: Emit) -> dict:
    from src.research_store.bars_v2 import fetch_security_bars
    totals = {"targets": len(targets), "skipped_done": 0, "fetched": 0, "requests": 0, "stored": 0, "validated_ok": 0,
              "validated_mismatch": 0}
    for t in targets:
        scope = f"bars:{t['security_id']}:{t['symbol']}:{t['asof']}:{t['start']}:{t['end']}"
        latest = writer.latest_checkpoint("alpaca-bars-v2", scope)
        if latest and latest["state"] == "done":
            totals["skipped_done"] += 1
            continue
        result = fetch_security_bars(client, writer, security_id=t["security_id"], symbol=t["symbol"], asof=t["asof"],
                                     start=t["start"], end=t["end"], segments=t["segments"], run_id=run_id,
                                     candidate_source=t["candidate_source"])
        stored = result["stored"]["inserted"] if isinstance(result["stored"], dict) else int(result["stored"] or 0)
        totals["fetched"] += 1
        totals["requests"] += result["requests"]
        totals["stored"] += stored
        totals["validated_ok" if result["ok"] else "validated_mismatch"] += 1
        writer.checkpoint(source="alpaca-bars-v2", scope_key=scope, state="done", run_id=run_id,
                          counts={"requests": result["requests"], "bars": result["bars"], "ok": result["ok"]})
    emit({"source": "alpaca-bars-v2", **totals})
    return totals


def parse_minute_pairs(lines: Iterable[str]) -> List[Tuple[str, str, str]]:
    """`security_id,symbol,YYYY-MM-DD` per line (# comments). Dates after 2026-11-30 are refused."""
    out = []
    for line in lines:
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 3:
            raise BackfillRefused("a minute pair is security_id,symbol,YYYY-MM-DD")
        day = date.fromisoformat(parts[2]).isoformat()
        if day > HOLDOUT_END.isoformat():
            raise BackfillRefused("no date after 2026-11-30 is used in M10")
        out.append((parts[0], parts[1].upper(), day))
    return out


# ---------------------------------------------------------------------------- actions, subtype documents
def actions(client, writer, *, start: str, end: str, run_id: str, emit: Emit) -> dict:
    from src.research_store.actions_v2 import ingest_actions_v2
    counts = ingest_actions_v2(client, writer, start=start, end=end, run_id=run_id)
    emit({"source": "alpaca-actions-v2", **counts})
    return counts


def _subtype_targets_v1(reader, *, mode: str, build_id: str, start: str, end: str,
                        cik_filter: Optional[set] = None) -> List[dict]:
    """`subtype-scope-v1` (Part A; superseded before any run, kept ONLY to report the reduction):
    E6 items of issuers on an allowed exchange with an allowed link at any time in the build."""
    from src.research_store.universe import ALLOWED_EXCHANGES
    master, links = master_and_links(reader, mode, build_id)
    linked = {l["security_id"] for l in links if l["symbol"] and l["confidence"] in ALLOWED_LINKS}
    ciks = {r["cik"] for r in master if r.get("exchange") in ALLOWED_EXCHANGES and r["security_id"] in linked}
    if cik_filter is not None:
        ciks &= cik_filter
    rows = reader.as_of_v2(now_utc()).item_filings(SUBTYPE_ITEM_CODES)
    return [r for r in rows if r["form"] == "8-K" and r["cik"] in ciks and start <= r["filed_date"] <= end]


def subtype_scope(reader, *, mode: str, build_id: str, start: str, end: str, cik_filter: Optional[set] = None,
                  calendar: Optional[ResearchCalendar] = None) -> Tuple[List[dict], dict]:
    """
    `subtype-scope-v2` targets and counts. One target per (original 8-K, E6 subtype item) whose filing has
    a universe-v2 member CIK (allowed link confidence) on the event's decision session, as the engines
    attach events: no member -> `no-universe-member`; member CIKs of different securities ->
    `co-registrant-ambiguous` (the engines exclude both). A decision session after the development period
    -> `holdout-after-unseal` (counted; fetched after the one-time unseal). An 8-K/A never creates an event.
    Refused (fail closed) when the universe of this build is missing for a development decision session.
    """
    from src.research_store.events_m10 import decision_session
    from src.research_store.universe_v2 import RULE_VERSION as UNIVERSE_RULE
    calendar = calendar or ResearchCalendar()
    if not reader.filing_ciks():
        raise BackfillRefused("no 8-K filings in the store: run the M09 --source sec step first")
    view = reader.as_of_v2(now_utc())
    filings: Dict[str, dict] = {}
    counts: Counter = Counter()
    for row in view.item_filings(SUBTYPE_ITEM_CODES):
        if not start <= row["filed_date"] <= end:
            continue
        if row["form"] != "8-K":
            counts["amendments_not_fetched"] += 1
            continue
        entry = filings.setdefault(row["accession"], {"acceptance": row["acceptance_datetime"], "ciks": set(),
                                                      "items": set(), "knowable_at": row["knowable_at"]})
        entry["ciks"].add(row["cik"])
        entry["items"].add(row["item_code"])
    if cik_filter is not None:
        filings = {a: f for a, f in filings.items() if f["ciks"] & cik_filter}
    dev_end = DEV_END.isoformat()
    sessions = {a: decision_session(f["acceptance"], calendar)[2] for a, f in filings.items()}
    members: Dict[str, Dict[str, dict]] = {}
    missing = []
    for session in sorted(set(sessions.values())):
        if session > dev_end:
            continue
        if not view.universe_v2_counts(session, UNIVERSE_RULE, mode, build_id):
            missing.append(session)
            continue
        members[session] = {m["cik"]: m for m in view.universe_v2(session, UNIVERSE_RULE, mode, build_id)}
    if missing:
        raise BackfillRefused(f"universe-v2 ({mode}) is not built for {len(missing)} decision session(s) of the "
                              f"range (first {missing[0]}): run --source universe-v2-build for the same period first")
    targets: List[dict] = []
    counts["filings_in_range"] = len(filings)
    for accession in sorted(filings):
        entry, session = filings[accession], sessions[accession]
        if session > dev_end:
            counts["excluded_holdout-after-unseal"] += 1
            continue
        found = [members[session][c] for c in sorted(entry["ciks"]) if c in members[session]]
        found = [m for m in found if (m.get("inputs") or {}).get("confidence") in ALLOWED_LINKS]
        if not found:
            counts["excluded_no-universe-member"] += 1
            continue
        if len({m["security_id"] for m in found}) > 1:
            counts["excluded_co-registrant-ambiguous"] += 1
            continue
        counts["filings_kept"] += 1
        for code in sorted(entry["items"]):
            targets.append({"cik": found[0]["cik"], "accession": accession, "item_code": code,
                            "primary_document": None, "knowable_at": entry["knowable_at"],
                            "decision_session": session})
    counts["targets"] = len(targets)
    counts["v1_targets"] = len(_subtype_targets_v1(reader, mode=mode, build_id=build_id, start=start, end=end,
                                                   cik_filter=cik_filter))
    targets.sort(key=lambda t: (t["accession"], t["item_code"]))
    return targets, {"scope": SUBTYPE_SCOPE, **dict(sorted(counts.items()))}


def subtype_targets(reader, *, mode: str, build_id: str, start: str, end: str,
                    cik_filter: Optional[set] = None, limit: Optional[int] = None,
                    calendar: Optional[ResearchCalendar] = None) -> List[dict]:
    """The `subtype-scope-v2` targets (see `subtype_scope`), at most `limit`."""
    targets, _counts = subtype_scope(reader, mode=mode, build_id=build_id, start=start, end=end,
                                     cik_filter=cik_filter, calendar=calendar)
    return targets[:limit] if limit else targets


def subtype_documents(client, writer, *, targets: List[dict], run_id: str, emit: Emit) -> dict:
    from src.research_store.subtypes import ingest_subtype_documents
    counts = ingest_subtype_documents(client, writer, targets=targets, run_id=run_id)
    emit({"source": "sec-subtype-docs", "scope": SUBTYPE_SCOPE, "targets": len(targets), **counts})
    return counts


# ---------------------------------------------------------------------------- universe-v2
def universe(writer, *, mode: str, build_id: str, start: str, end: str, run_id: str, emit: Emit,
             calendar: Optional[ResearchCalendar] = None) -> dict:
    from src.research_store.universe_v2 import RULE_VERSION, UniverseBuilder, write_day
    calendar = calendar or ResearchCalendar()
    if start > DEV_END.isoformat():
        raise BackfillRefused("universe-v2 is built for development dates only before the one-time unseal")
    last = min(end, DEV_END.isoformat())
    if last != end:
        emit({"source": "universe-v2-build", "note": "holdout dates are built after the one-time unseal",
              "clamped_to": last})
    totals = {"sessions": 0, "skipped_done": 0, "members": 0, "count_rows": 0}
    reasons: Counter = Counter()
    with _reader(writer.path) as reader:
        builder = UniverseBuilder(reader, build_id=build_id, mode=mode, calendar=calendar)
        for day in calendar.sessions(date.fromisoformat(max(start, DEV_START.isoformat())), date.fromisoformat(last)):
            day = day.isoformat()
            scope = f"{RULE_VERSION}:{mode}:{build_id}:{day}"
            latest = writer.latest_checkpoint("universe-v2-build", scope)
            if latest and latest["state"] == "done":
                totals["skipped_done"] += 1
                continue
            rows, counts, cutoff = builder.build_day(day)
            written = write_day(writer, rows, counts, as_of_date=day, mode=mode, build_id=build_id, cutoff=cutoff,
                                fetched_at=now_utc(), run_id=run_id)
            reasons.update(counts)
            totals["sessions"] += 1
            _add(totals, written)
            writer.checkpoint(source="universe-v2-build", scope_key=scope, state="done", run_id=run_id,
                              counts={"members": written["members"]})
    emit({"source": "universe-v2-build", "build_id": build_id, "mode": mode, **totals,
          **{f"reason_{k}": v for k, v in sorted(reasons.items())}})
    return totals


# ---------------------------------------------------------------------------- plan (no call)
SEC_PER_SECOND = 8.0
ALPACA_PER_SECOND = 150 / 60.0
SESSION_HOURS = 6.5


#: `subtype-scope-v1` estimate (Part A): 8-Ks 2016-01..2026-11 with items 5.02/1.01/2.01 of linked
#: allowed-exchange issuers (SECURITY_MASTER_V2_DESIGN.md section 6).
SUBTYPE_V1_ESTIMATE = 165_000
#: `subtype-scope-v2` ASSUMPTIONS (NOT VERIFIED; the run prints the exact count before any request):
#: the share of in-scope filings whose issuer is a liquid universe-v2 member on the decision session
#: (price >= $5, median dollar volume >= $5M; assumed 0.45..0.65, mid 0.55), and the first month with
#: strict `sec-tagged` links (dei cover tags of large accelerated filers from mid-2019).
SUBTYPE_MEMBER_SHARE = (0.45, 0.55, 0.65)
STRICT_LINKS_FROM = "2019-07-01"


def _months(first: str, last: str) -> int:
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    return max(0, (b.year - a.year) * 12 + b.month - a.month + 1)


def subtype_estimate(mode: str = "strict") -> Dict[str, object]:
    """`subtype-scope-v2` request estimate for a full run of development dates: the v1 estimate x the
    share of its months that can have members in `mode` x the assumed member share."""
    v1_months = _months(DEV_START.isoformat(), HOLDOUT_END.isoformat())
    first = STRICT_LINKS_FROM if mode == "strict" else DEV_START.isoformat()
    months = _months(first, DEV_END.isoformat())
    low, mid, high = (round(SUBTYPE_V1_ESTIMATE * months / v1_months * share, -2) for share in SUBTYPE_MEMBER_SHARE)
    holdout = round(SUBTYPE_V1_ESTIMATE * _months(HOLDOUT_START.isoformat(), HOLDOUT_END.isoformat()) / v1_months
                    * SUBTYPE_MEMBER_SHARE[1], -2)
    return {"requests": int(mid), "low": int(low), "high": int(high), "was": SUBTYPE_V1_ESTIMATE, "mode": mode,
            "months_with_members": months, "v1_months": v1_months, "holdout_after_unseal": int(holdout)}


def plan_v2(start: str, end: str, sample_size: int = 0, mode: str = "strict") -> Dict[str, dict]:
    """Request and time ESTIMATES per v2 source (SECURITY_MASTER_V2_DESIGN.md section 6; NOT VERIFIED
    until the Part B sample measures them). A sample scales the per-issuer steps."""
    months = len(quarters(start, end)) * 3
    listing_quarters = len(quarters(LISTING_START, end))
    n = sample_size
    sub = subtype_estimate(mode)
    sources = {
        "sec-listing-forms": {"requests": listing_quarters + (round(1.3 * n) + 12 * n if n else 22_000 + 58_000),
                              "per_second": SEC_PER_SECOND,
                              "basis": "L1 one index per quarter from 1996 + L2 submissions (18-26k) + L3 covers (58k)"},
        "security-master-build": {"requests": 0, "per_second": None, "basis": "reads the store; no request"},
        "alpaca-bars-v2": {"requests": (2 * n + 1) if n else 12_000, "per_second": ALPACA_PER_SECOND,
                           "basis": "one asof series per linked security and candidate (+ SPY)"},
        "alpaca-actions-v2": {"requests": months * 4, "per_second": ALPACA_PER_SECOND,
                              "basis": "one month of all 16 action types, about 4 pages"},
        "universe-v2-build": {"requests": 0, "per_second": None, "basis": "reads the store; CPU time NOT VERIFIED"},
        "sec-subtype-docs": {"requests": (20 if n else sub["requests"]), "per_second": SEC_PER_SECOND,
                             "was": (None if n else sub["was"]),
                             "basis": (f"{SUBTYPE_SCOPE}: one document per 8-K with 5.02/1.01/2.01 of a universe-v2 "
                                       f"member on the decision session ({mode}; range {sub['low']:,}-{sub['high']:,}; "
                                       f"was {sub['was']:,} under subtype-scope-v1; holdout ~{sub['holdout_after_unseal']:,} "
                                       f"after the unseal; exact count printed by the run before any request)")},
    }
    for entry in sources.values():
        rate = entry["per_second"]
        entry["seconds"] = int(math.ceil(entry["requests"] / rate)) if rate else 0
    total = sum(e["seconds"] for e in sources.values())
    sources["_total"] = {"requests": sum(e["requests"] for k, e in sources.items() if not k.startswith("_")),
                         "seconds": total, "daytime_sessions": math.ceil(total / (SESSION_HOURS * 3600)) if total else 0,
                         "per_second": None, "basis": f"{SESSION_HOURS} h battery sessions"}
    return sources


__all__ = ["SOURCES_V2", "CHECKPOINT_SOURCES", "VENDOR_OF", "LISTING_START", "LISTING_STEPS", "BackfillRefused",
           "listing_forms", "master_build", "latest_build", "bars_targets", "bars", "parse_minute_pairs", "actions",
           "subtype_scope", "subtype_targets", "subtype_documents", "universe", "plan_v2", "subtype_estimate",
           "vendor_reference", "build_id_for", "SUBTYPE_SCOPE", "SUBTYPE_V1_ESTIMATE"]
