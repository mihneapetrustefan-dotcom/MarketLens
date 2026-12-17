"""
src/research_store/backfill_v3.py
---------------------------------
M10A2: the `research-store-v3` backfill sources behind `scripts/research_backfill.py`. Every source is
resumable (checkpoints committed with the facts before them) and honours the per-run request cap.

| --source | Vendor | Unit of work / checkpoint | Needs first |
|---|---|---|---|
| `sec-cover-v2` | SEC | one filing (instance, else the inline primary document) (`sec-cover-v2`) | listing forms `index,submissions` |
| `security-master-v3-build` | none | one build per family (`security-master-v3-build`) | cover v2; the M09 8-K step for rule (b) |
| `alpaca-bars-v3` | Alpaca | one `bars-window-v2` series per (segment, symbol run) (`alpaca-bars-v3`) | a master v3 build |
| `bar-validation-v2` | none | one validation pass per build (`bar-validation-v2`) | bars v3; corporate actions v2 |
| `universe-v3-build` | none | one session (`universe-v3-build`) | a validated build |
| `sec-subtype-docs` | SEC | one document per 8-K with 5.02/1.01/2.01 of a universe-v3 member (`subtype-scope-v3`) | universe-v3 |

SUPERSEDED and REFUSED (their outputs exist in the M10A sample stores; version discipline): `sec-listing-forms
--steps cover` (`dei-cover-v1`, positional), `security-master-build` (`security-master-v2`), `alpaca-bars-v2`
daily series (`bars-v2-asof`; `--minute-pairs` stays allowed), `universe-v2-build` (`universe-v2`). The steps the
owner may run on `main` meanwhile keep their meaning: the M09 `--source sec`, `sec-listing-forms --steps
index,submissions` and `alpaca-actions-v2` (prompt §4.3). The M09 `alpaca-bars` step stays refused.

The development master reads only evidence knowable by 2025-11-30 (`evidence-seal-v1`); universe-v3 dates
after 2025-11-30 are built only after the one-time unseal (a later mission).
"""

from __future__ import annotations

import math
from collections import Counter
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from src.research_store import security_master_v3 as sm3
from src.research_store.backfill_v2 import BackfillRefused, SUBTYPE_ITEM_CODES, _add
from src.research_store.holdout import DEV_END, DEV_START
from src.research_store.reader_v3 import DEV_EVIDENCE_LAST
from src.research_store.timeutil import ResearchCalendar, now_utc

SOURCES_V3 = ("sec-cover-v2", "security-master-v3-build", "alpaca-bars-v3", "bar-validation-v2", "universe-v3-build")
CHECKPOINT_SOURCES = {"sec-cover-v2": ("sec-cover-v2",), "security-master-v3-build": ("security-master-v3-build",),
                      "alpaca-bars-v3": ("alpaca-bars-v3",), "bar-validation-v2": ("bar-validation-v2",),
                      "universe-v3-build": ("universe-v3-build",)}
VENDOR_OF = {"sec-cover-v2": "sec", "security-master-v3-build": None, "alpaca-bars-v3": "alpaca",
             "bar-validation-v2": None, "universe-v3-build": None}
#: superseded source -> what replaces it (the CLI refuses the old one with this pointer)
SUPERSEDED_SOURCES = {"security-master-build": "security-master-v3-build",
                      "alpaca-bars-v2": "alpaca-bars-v3 (daily series; --minute-pairs stays allowed)",
                      "universe-v2-build": "universe-v3-build"}
SUPERSEDED_STEPS = {"cover": "sec-cover-v2"}
SUBTYPE_SCOPE_V3 = "subtype-scope-v3"
BENCHMARK = ("benchmark:SPY", "SPY")
DEV_LAST_DAY = DEV_END.isoformat()

Emit = Callable[[dict], None]


def _reader(path):
    from src.research_store.reader_v3 import ResearchStoreReaderV3
    return ResearchStoreReaderV3(path)


def build_id_for(family: str, build_time: str) -> str:
    return f"sm3-{family}-{build_time.replace('-', '').replace(':', '')}"


def latest_build_v3(reader, family: str) -> Optional[str]:
    builds = [b for b in reader.master_builds_v3() if b["family"] == family]
    return builds[-1]["build_id"] if builds else None


# ---------------------------------------------------------------------------- cover v2 (SEC)
def _cover_targets(writer, end: str, cik_filter: Optional[set]) -> List[dict]:
    from src.research_store.cover_v2 import select_targets_v2
    with _reader(writer.path) as reader:
        view = reader.as_of_v2(now_utc())   # target selection reads dates only (no price, no cover content)
        targets = select_targets_v2(view.filing_index(), view.listing_events())
    targets = [t for t in targets if t["filed_date"] <= end]
    if cik_filter is not None:
        targets = [t for t in targets if t["cik"] in cik_filter]
    return targets


def cover_v2(client, writer, *, end: str, run_id: str, emit: Emit, cik_filter: Optional[set] = None) -> dict:
    """L3 v2: the `cover-selection-v2` targets filed on or before `end`, parsed with `dei-cover-v2`.

    The instance and inline documents are named after the filing's primary document, which only L2 (submissions)
    gives. L2 fetches the CIKs with a listing form since 1996, so an issuer listed before 1996 that never filed
    another listing form has none: its submissions are fetched FIRST, with the L2 function and arguments
    (`sec_listing.ingest_submissions`, since 1996-01-01; the same raw-fact rows, table and checkpoint scope as the
    L2 step, prompt §4.3), one request per such CIK (`submissions-for-covers`)."""
    from src.research_store.backfill_v2 import LISTING_START
    from src.research_store.cover_v2 import ingest_cover_facts_v2
    from src.research_store.sec_listing import ingest_submissions
    targets = _cover_targets(writer, end, cik_filter)
    missing = sorted({t["cik"] for t in targets if not t.get("primary_document")})
    if missing:
        sub = ingest_submissions(client, writer, ciks=missing, run_id=run_id, since=LISTING_START)
        emit({"source": "sec-cover-v2", "step": "submissions-for-covers", "ciks_without_l2": len(missing), **sub})
        targets = _cover_targets(writer, end, cik_filter)
    emit({"source": "sec-cover-v2", "step": "scope", "targets": len(targets)})
    counts = ingest_cover_facts_v2(client, writer, targets=targets, run_id=run_id)
    if missing:
        counts["submissions_requests"] = sub["requests"]
        counts["requests"] = counts.get("requests", 0) + sub["requests"]
    emit({"source": "sec-cover-v2", "targets": len(targets), **counts})
    return counts


# ---------------------------------------------------------------------------- master v3 (no vendor)
def master_build_v3(writer, *, family: str, run_id: str, emit: Emit, build_time: Optional[str] = None,
                    evidence_cutoff: str = DEV_EVIDENCE_LAST) -> dict:
    if family not in sm3.FAMILIES:
        raise BackfillRefused("--mode is strict or static-reference")
    build_time = build_time or now_utc()
    build_id = build_id_for(family, build_time)
    with _reader(writer.path) as reader:
        view = reader.as_of_v3(evidence_cutoff)
        evidence = sm3.gather_v3(view)
        if not evidence["covers"]:
            raise BackfillRefused("no dei-cover-v2 rows in the store: run --source sec-cover-v2 first")
        result = sm3.build(evidence, quarters_done=reader.quarters_done(), evidence_cutoff=evidence_cutoff,
                           sealed_cutoff=evidence_cutoff >= DEV_EVIDENCE_LAST)
    written = sm3.write_build_v3(writer, result, build_id=build_id, family=family, build_cutoff=build_time,
                                 evidence_cutoff=evidence_cutoff, fetched_at=build_time, run_id=run_id)
    summary = {k: v for k, v in result["summary"].items() if not isinstance(v, dict)}
    out = {**summary, **written, **{f"status_{k}": v for k, v in result["summary"]["by_status"].items()},
           **{f"other_kind_{k}": v for k, v in result["summary"]["other_kinds"].items()}}
    writer.checkpoint(source="security-master-v3-build", scope_key=build_id, state="done", run_id=run_id, counts=out)
    emit({"source": "security-master-v3-build", "build_id": build_id, "family": family, **out})
    return {"build_id": build_id, **out}


# ---------------------------------------------------------------------------- bars v3 (Alpaca)
def bars_series(reader, *, family: str, build_id: str, start: str, end: str,
                cik_filter: Optional[set] = None) -> List[dict]:
    """The `bars-window-v2` series of one build (and the SPY benchmark over [start - 90 days, end])."""
    from src.research_store.bars_v3 import LINK_LEAD_DAYS, WINDOW_RULE, windows
    from src.research_store.universe_v3 import final_rows
    master, attrs = final_rows(reader, build_id, family)
    if cik_filter is not None:
        master = [m for m in master if m["cik"] in cik_filter]
    series = windows(master, attrs, family=family, end=end)
    bench_from = (date.fromisoformat(start) - timedelta(days=LINK_LEAD_DAYS)).isoformat()
    series.append({"security_id": BENCHMARK[0], "symbol": BENCHMARK[1], "window_from": bench_from,
                   "window_to": end, "asof": end, "run_index": 0, "family": family, "window_rule": WINDOW_RULE})
    return series


def bars_v3(client, writer, *, series: List[dict], run_id: str, emit: Emit) -> dict:
    from src.research_store.bars_v3 import fetch_series
    from src.research_store.universe_v3 import series_scope
    totals = {"series": len(series), "skipped_done": 0, "fetched": 0, "requests": 0, "inserted": 0,
              "outside_window": 0, "other_symbols": 0}
    for item in series:
        scope = series_scope(item)
        latest = writer.latest_checkpoint("alpaca-bars-v3", scope)
        if latest and latest["state"] == "done":
            totals["skipped_done"] += 1
            continue
        result = fetch_series(client, writer, series=item, run_id=run_id)
        totals["fetched"] += 1
        for key in ("requests", "inserted", "outside_window", "other_symbols"):
            totals[key] += int(result.get(key, 0))
        writer.checkpoint(source="alpaca-bars-v3", scope_key=scope, state="done", run_id=run_id,
                          counts={k: result.get(k, 0) for k in ("requests", "bars", "inserted", "duplicate",
                                                                 "revisions", "outside_window", "other_symbols")})
    emit({"source": "alpaca-bars-v3", **totals})
    return totals


# ---------------------------------------------------------------------------- validation and universe (no vendor)
def validation(writer, *, family: str, build_id: str, end: str, run_id: str, emit: Emit,
               calendar: Optional[ResearchCalendar] = None) -> dict:
    from src.research_store.universe_v3 import validate_build
    if end > DEV_LAST_DAY:
        raise BackfillRefused("bar-validation-v2 reads development bars only before the one-time unseal")
    with _reader(writer.path) as reader:
        if not reader.counts_v2().get("rs_corporate_actions_v2"):
            raise BackfillRefused("no corporate actions v2 in the store (a split would read as an unexplained "
                                  "discontinuity): run --source alpaca-actions-v2 first")
        counts = validate_build(reader, writer, build_id=build_id, family=family, end=end, run_id=run_id,
                                calendar=calendar)
    flat = {k: v for k, v in counts.items() if not isinstance(v, (dict, list))}
    flat.update({f"reason_{k}": v for k, v in counts["reasons"].items()})
    writer.checkpoint(source="bar-validation-v2", scope_key=build_id, state="done", run_id=run_id, counts=flat)
    emit({"source": "bar-validation-v2", "build_id": build_id, "family": family, **flat})
    return counts


def universe_v3(writer, *, family: str, build_id: str, start: str, end: str, run_id: str, emit: Emit,
                calendar: Optional[ResearchCalendar] = None) -> dict:
    from src.research_store.universe_v3 import RULE_VERSION, STRICT_FROM, UniverseBuilderV3, UniverseV3Refused, write_day
    calendar = calendar or ResearchCalendar()
    if start > DEV_LAST_DAY:
        raise BackfillRefused("universe-v3 is built for development dates only before the one-time unseal")
    first = max(start, DEV_START.isoformat(), STRICT_FROM if family == "strict" else DEV_START.isoformat())
    last = min(end, DEV_LAST_DAY)
    if first != start or last != end:
        emit({"source": "universe-v3-build", "note": "range clamped (strict from 2019-07-01; development only)",
              "from": first, "to": last})
    totals = {"sessions": 0, "skipped_done": 0, "members": 0, "count_rows": 0}
    reasons: Counter = Counter()
    with _reader(writer.path) as reader:
        if not reader.validations_v2(build_id):
            raise BackfillRefused("no bar-validation-v2 rows for this build: run --source bar-validation-v2 first")
        try:
            builder = UniverseBuilderV3(reader, build_id=build_id, family=family, calendar=calendar)
        except UniverseV3Refused as exc:
            raise BackfillRefused(str(exc)) from None
        for day in calendar.sessions(date.fromisoformat(first), date.fromisoformat(last)):
            day = day.isoformat()
            scope = f"{RULE_VERSION}:{family}:{build_id}:{day}"
            latest = writer.latest_checkpoint("universe-v3-build", scope)
            if latest and latest["state"] == "done":
                totals["skipped_done"] += 1
                continue
            rows, counts, cutoff = builder.build_day(day)
            written = write_day(writer, rows, counts, as_of_date=day, family=family, build_id=build_id, cutoff=cutoff,
                                fetched_at=now_utc(), run_id=run_id)
            reasons.update(counts)
            totals["sessions"] += 1
            _add(totals, written)
            writer.checkpoint(source="universe-v3-build", scope_key=scope, state="done", run_id=run_id,
                              counts={"members": written["members"]})
    emit({"source": "universe-v3-build", "build_id": build_id, "family": family, **totals,
          **{f"reason_{k}": v for k, v in sorted(reasons.items())}})
    return totals


# ---------------------------------------------------------------------------- subtype scope v3
def subtype_scope_v3(reader, *, family: str, build_id: str, start: str, end: str, cik_filter: Optional[set] = None,
                     calendar: Optional[ResearchCalendar] = None) -> Tuple[List[dict], dict]:
    """
    `subtype-scope-v3` (replaces `subtype-scope-v2`, which read universe-v2): one target per (original 8-K, E6
    subtype item) whose filing has a universe-v3 member on the event's decision session, read exactly as the
    engines attach events: no member -> `no-universe-member`; one CIK with several member classes ->
    `multi-class-ambiguous`; several CIKs of different securities -> `co-registrant-ambiguous`. Holdout decision
    sessions are counted (`holdout-after-unseal`). Refused when the universe is not built for a development
    session: "built" is the build's `done` checkpoint of that session (M10A2 Part B: a strict session before any
    segment is knowable is built with no candidate and so no count row; its events are `no-universe-member`).
    The strict family's range starts at 2019-07-01 at the earliest, as its universe does (the runbook's default
    range would otherwise be refused; no strict member exists before, so no target changes).
    """
    from src.research_store.events_m10 import decision_session
    from src.research_store.universe_v3 import RULE_VERSION as UNIVERSE_RULE, STRICT_FROM
    calendar = calendar or ResearchCalendar()
    if family == "strict":
        start = max(start, STRICT_FROM)
    if not reader.filing_ciks():
        raise BackfillRefused("no 8-K filings in the store: run the M09 --source sec step first")
    view = reader.as_of_v3(DEV_EVIDENCE_LAST)
    filings: Dict[str, dict] = {}
    counts: Counter = Counter()
    for row in reader.as_of_v2(now_utc()).item_filings(SUBTYPE_ITEM_CODES):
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
    sessions = {a: decision_session(f["acceptance"], calendar)[2] for a, f in filings.items()}
    members: Dict[str, Dict[str, List[dict]]] = {}
    missing = []
    built = reader.universe_v3_days_done(family, build_id, UNIVERSE_RULE)    # a built day may hold no count row
    for session in sorted(set(sessions.values())):
        if session > DEV_LAST_DAY:
            continue
        if session not in built:
            missing.append(session)
            continue
        by_cik: Dict[str, List[dict]] = {}
        for m in view.universe_v3(session, UNIVERSE_RULE, family, build_id):
            by_cik.setdefault(m["cik"], []).append(m)
        members[session] = by_cik
    if missing:
        raise BackfillRefused(f"universe-v3 ({family}) is not built for {len(missing)} decision session(s) of the "
                              f"range (first {missing[0]}): run --source universe-v3-build for the same period first")
    targets: List[dict] = []
    counts["filings_in_range"] = len(filings)
    for accession in sorted(filings):
        entry, session = filings[accession], sessions[accession]
        if session > DEV_LAST_DAY:
            counts["excluded_holdout-after-unseal"] += 1
            continue
        groups = [members[session][c] for c in sorted(entry["ciks"]) if c in members[session]]
        found = [m for rows in groups for m in rows]
        if not found:
            counts["excluded_no-universe-member"] += 1
            continue
        if any(len({m["security_id"] for m in rows}) > 1 for rows in groups):
            counts["excluded_multi-class-ambiguous"] += 1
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
    targets.sort(key=lambda t: (t["accession"], t["item_code"]))
    return targets, {"scope": SUBTYPE_SCOPE_V3, **dict(sorted(counts.items()))}


def subtype_documents_v3(client, writer, *, targets: List[dict], run_id: str, emit: Emit) -> dict:
    from src.research_store.subtypes import ingest_subtype_documents
    counts = ingest_subtype_documents(client, writer, targets=targets, run_id=run_id)
    emit({"source": "sec-subtype-docs", "scope": SUBTYPE_SCOPE_V3, "targets": len(targets), **counts})
    return counts


# ---------------------------------------------------------------------------- plan (no call)
SEC_PER_SECOND = 8.0
ALPACA_PER_SECOND = 150 / 60.0
SESSION_HOURS = 6.5
#: M10A2 ESTIMATES (NOT VERIFIED; Part B measures the sample): the `cover-selection-v2` targets (the M10A L3
#: figure, + at most one first cover per CIK) with one instance request each plus the inline primary document when the instance is missing (assumed
#: 10% of filings) and one submissions request per cover CIK L2 did not fetch (assumed 4,000); the segment series
#: of a strict build (one per listed common class and symbol run, + SPY); the measured sequential sample rates of
#: M10A Part B (SEC covers ~2.0/s, Alpaca bars ~1.5/s).
COVER_TARGETS = 58_000
INSTANCE_MISS_SHARE = 0.10
COVER_CIKS_WITHOUT_L2 = 4_000      # 10-K/10-Q filers from 2019-06-15 with no listing form since 1996
SEGMENT_SERIES = (8_000, 12_000)
MEASURED_PER_SECOND = {"sec-cover-v2": 2.0, "alpaca-bars-v3": 1.5, "sec-subtype-docs": 2.0}


def plan_v3(mode: str = "strict") -> Dict[str, dict]:
    """Request and time ESTIMATES per v3 source (no request, no store): at the rate caps and at the rates the
    M10A Part B sample measured."""
    from src.research_store.backfill_v2 import subtype_estimate
    sub = subtype_estimate(mode)
    rows = {
        "sec-cover-v2": {"requests": int(COVER_TARGETS * (1 + INSTANCE_MISS_SHARE)) + COVER_CIKS_WITHOUT_L2,
                         "per_second": SEC_PER_SECOND,
                         "basis": f"cover-selection-v2 targets (~{COVER_TARGETS:,}, from 2019-06-15): the XBRL instance, "
                                  f"+ the inline primary document when it is missing (assumed {INSTANCE_MISS_SHARE:.0%}), "
                                  f"+ one submissions request per cover CIK without L2 (~{COVER_CIKS_WITHOUT_L2:,})"},
        "security-master-v3-build": {"requests": 0, "per_second": None, "basis": "reads the store; CPU"},
        "alpaca-bars-v3": {"requests": SEGMENT_SERIES[1] + 1, "per_second": ALPACA_PER_SECOND,
                           "basis": f"one bars-window-v2 series per segment and symbol run "
                                    f"({SEGMENT_SERIES[0]:,}-{SEGMENT_SERIES[1]:,}, upper bound used) + SPY"},
        "bar-validation-v2": {"requests": 0, "per_second": None, "basis": "reads the store; CPU"},
        "universe-v3-build": {"requests": 0, "per_second": None, "basis": "reads the store; CPU (~1.2 ms per security "
                                                                         "and session measured for v2)"},
        "sec-subtype-docs": {"requests": sub["requests"], "per_second": SEC_PER_SECOND,
                             "basis": f"{SUBTYPE_SCOPE_V3}: one document per 8-K with 5.02/1.01/2.01 of a universe-v3 "
                                      f"member ({mode}; range {sub['low']:,}-{sub['high']:,}); exact count printed "
                                      f"before any request"},
    }
    for name, entry in rows.items():
        rate = entry["per_second"]
        entry["seconds"] = int(math.ceil(entry["requests"] / rate)) if rate else 0
        measured = MEASURED_PER_SECOND.get(name)
        entry["seconds_measured_rate"] = int(math.ceil(entry["requests"] / measured)) if measured else 0
    total = sum(e["seconds"] for e in rows.values())
    slow = sum(e["seconds_measured_rate"] for e in rows.values())
    rows["_total"] = {"requests": sum(e["requests"] for k, e in rows.items() if not k.startswith("_")),
                      "seconds": total, "seconds_measured_rate": slow, "per_second": None,
                      "daytime_sessions": math.ceil(total / (SESSION_HOURS * 3600)) if total else 0,
                      "daytime_sessions_measured_rate": math.ceil(slow / (SESSION_HOURS * 3600)) if slow else 0,
                      "basis": f"{SESSION_HOURS} h battery sessions; CPU steps on top"}
    return rows


__all__ = ["SOURCES_V3", "CHECKPOINT_SOURCES", "VENDOR_OF", "SUPERSEDED_SOURCES", "SUPERSEDED_STEPS", "cover_v2",
           "master_build_v3", "bars_series", "bars_v3", "validation", "universe_v3", "subtype_scope_v3",
           "subtype_documents_v3", "latest_build_v3", "build_id_for", "SUBTYPE_SCOPE_V3", "plan_v3"]
