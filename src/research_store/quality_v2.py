"""
src/research_store/quality_v2.py
--------------------------------
M10A A10: `research-data-quality-v2`, COUNTS AND RATES ONLY (never a price, a return value or
text). It stays local (`_research_store\\reports\\`, E13).

1. survivorship coverage: per delisting year (security-master-v2, latest build of the mode),
   delisted securities, how many were ever universe-v2 members, how many have v2 bars;
2. ticker-link confidence counts (securities per best confidence) and unresolved links;
3. bar-validation outcomes per check (mismatches are findings, never silent);
4. delisting returns (`delisting-return-v1`) of development-period delistings: computed or missing,
   with the reasons counted (the values themselves are not reported);
5. subtype coverage per item and subtype;
6. events per type, per year and per entry variant for the DEVELOPMENT period only; the holdout
   shows ONE count (events whose first session is in the holdout) and no outcome.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Optional

from src.research_store import events_m10 as em
from src.research_store import security_master as sm
from src.research_store.event_clock import VARIANTS, entry_plan
from src.research_store.holdout import DEV_END, DEV_START, HOLDOUT_END, HOLDOUT_START, SealedReadError
from src.research_store.timeutil import ResearchCalendar

REPORT_VERSION = "research-data-quality-v2"
#: The last trade of a delisted security is searched in the 40 calendar days before its delisting.
LAST_TRADE_LOOKBACK_DAYS = 40


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _survivorship(reader, view, mode: str, build_id: Optional[str]) -> Dict:
    from src.research_store.backfill_v2 import master_and_links
    from src.research_store.universe_v2 import RULE_VERSION
    if not build_id:
        return {"build_id": None}
    master, links = master_and_links(reader, mode, build_id)
    ends: Dict[str, str] = {}
    for row in master:
        if row.get("listed_to"):
            ends[row["security_id"]] = max(ends.get(row["security_id"], ""), row["listed_to"])
    ever_members = {r[0] for r in reader.conn.execute(
        "SELECT DISTINCT security_id FROM rs_universe_v2_members WHERE build_id = ? AND rule_version = ? AND mode = ?",
        (build_id, RULE_VERSION, mode))}
    with_bars = set(reader.bar_sessions(list(ends), DEV_END.isoformat()))
    by_year: Dict[str, Counter] = {}
    for sid, end in ends.items():
        c = by_year.setdefault(end[:4], Counter())
        c["delisted"] += 1
        c["ever_member"] += sid in ever_members
        c["with_v2_bars"] += sid in with_bars
    best = Counter()
    for sid in {l["security_id"] for l in links}:
        best[sorted({l["confidence"] for l in links if l["security_id"] == sid}, key=sm.CONFIDENCE.index)[0]] += 1
    return {"build_id": build_id, "mode": mode, "securities": len({r["security_id"] for r in master}),
            "delisted_by_year": {y: dict(c) for y, c in sorted(by_year.items())},
            "link_confidence": dict(sorted(best.items())), "unresolved_links": best.get("unresolved", 0)}


def _delisting_returns(reader, mode: str, build_id: Optional[str], calendar: ResearchCalendar) -> Dict:
    from src.research_store.backfill_v2 import master_and_links
    from src.research_store.returns_v2 import delisting_return
    if not build_id:
        return {}
    master, links = master_and_links(reader, mode, build_id)
    view = reader.as_of_v2(_now())
    reasons = Counter()
    for sid in sorted({r["security_id"] for r in master}):
        end = max((r["listed_to"] for r in master if r["security_id"] == sid and r.get("listed_to")), default=None)
        if not end or not DEV_START.isoformat() < end <= DEV_END.isoformat():
            continue
        symbols = sorted({l["symbol"] for l in links if l["security_id"] == sid and l["symbol"]})
        try:
            bars = view.daily_bars_v2(sid, (date.fromisoformat(end) - timedelta(days=LAST_TRADE_LOOKBACK_DAYS))
                                      .isoformat(), end)
        except SealedReadError:
            reasons["sealed"] += 1
            continue
        if not bars:
            reasons["missing:no-last-bar"] += 1
            continue
        value, basis = delisting_return(bars[-1], view.corporate_actions_v2(symbols), listed_to=end,
                                        price_of=lambda symbol, day: view.close_by_symbol(symbol, day)
                                        if day <= DEV_END.isoformat() else None, calendar=calendar)
        reasons[("computed:" if value is not None else "missing:") + basis] += 1
    return dict(sorted(reasons.items()))


def _events(reader, view, calendar: ResearchCalendar) -> Dict:
    built = em.build_events(view.item_filings(tuple(em.TYPE_OF_ITEM)), calendar)
    dev, holdout_count, after = {}, 0, 0
    for event in built["events"]:
        first = event.first_session
        if HOLDOUT_START.isoformat() <= first <= HOLDOUT_END.isoformat():
            holdout_count += 1
            continue
        if first > HOLDOUT_END.isoformat():
            after += 1
            continue
        if first < DEV_START.isoformat():
            continue
        for variant in VARIANTS:
            entry = entry_plan(event.decision_utc, variant, calendar).entry_session
            if entry > DEV_END.isoformat():
                continue
            key = f"{event.event_type}|{entry[:4]}|{variant}"
            dev[key] = dev.get(key, 0) + 1
    return {"development_by_type_year_variant": dict(sorted(dev.items())), "holdout_event_count": holdout_count,
            "after_holdout_ignored": after, "filings": built["counts"]["filings"],
            "amendments_linked": built["counts"]["amendments_linked"],
            "amendments_unlinked": built["counts"]["amendment-unlinked"]}


def build_report(reader, *, mode: str = "strict", calendar: Optional[ResearchCalendar] = None) -> Dict:
    from src.research_store.backfill_v2 import latest_build
    calendar = calendar or ResearchCalendar()
    generated = _now()
    view = reader.as_of_v2(generated)
    build_id = latest_build(reader, mode)
    checks = {}
    for check, outcome, n in reader.grouped("bar_checks"):
        checks.setdefault(check, {})[outcome] = int(n)
    return {"version": REPORT_VERSION, "generated_at": generated, "mode": mode,
            "label": "counts and rates only; local, never published (E13)",
            "tables": reader.counts_v2(),
            "survivorship": _survivorship(reader, view, mode, build_id),
            "bar_validation": checks,
            "bar_mismatches": reader.scalar("bar_mismatches"),
            "delisting_returns": _delisting_returns(reader, mode, build_id, calendar),
            "subtypes": {f"{item}|{subtype}": int(n) for item, subtype, n in reader.grouped("subtypes")},
            "events": _events(reader, view, calendar),
            "variants_registered": reader.variant_counts(), "unseal_rows": reader.unseal_count()}


def scalars(report: Dict):
    yield "bar_mismatches", "all", report["bar_mismatches"]
    yield "unresolved_links", report["mode"], report["survivorship"].get("unresolved_links", 0)
    yield "holdout_event_count", "count-only", report["events"]["holdout_event_count"]
    missing = sum(v for k, v in report["delisting_returns"].items() if k.startswith("missing:"))
    yield "delisting_returns_missing", "development", missing


def to_markdown(report: Dict) -> str:
    s = report["survivorship"]
    lines = [f"# {REPORT_VERSION}", "", f"Generated {report['generated_at']} — {report['label']}.", "",
             f"Mode `{report['mode']}`, build `{s.get('build_id')}`.", "", "## Survivorship (delisted securities)", "",
             "| Year | Delisted | Ever a universe-v2 member | With v2 bars |", "|---|---:|---:|---:|"]
    for year, c in s.get("delisted_by_year", {}).items():
        lines.append(f"| {year} | {c.get('delisted', 0)} | {c.get('ever_member', 0)} | {c.get('with_v2_bars', 0)} |")
    lines += ["", "## Ticker links (securities by best confidence)", "", "| Confidence | Securities |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in s.get("link_confidence", {}).items()]
    lines += ["", f"Unresolved: {s.get('unresolved_links', 0)}", "", "## Bar validation (`bar-validation-v1`)", "",
              "| Check | ok | mismatch |", "|---|---:|---:|"]
    lines += [f"| {k} | {v.get('ok', 0)} | {v.get('mismatch', 0)} |" for k, v in sorted(report["bar_validation"].items())]
    lines += ["", "## Delisting returns (`delisting-return-v1`, development period; counts only)", "",
              "| Outcome | Count |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in report["delisting_returns"].items()]
    lines += ["", "## Subtypes (`subtype-rules-v1`)", "", "| Item / subtype | Documents |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(report["subtypes"].items())]
    e = report["events"]
    lines += ["", "## Events (development period; per type, entry year and variant)", "",
              "| Type | Year | Variant | Events |", "|---|---|---|---:|"]
    for key, n in e["development_by_type_year_variant"].items():
        etype, year, variant = key.split("|")
        lines.append(f"| {etype} | {year} | {variant} | {n} |")
    lines += ["", f"Holdout (sealed): **{e['holdout_event_count']} events** (count only, no outcome).",
              f"After 2026-11-30 (ignored): {e['after_holdout_ignored']}.", "",
              f"Variants registered: `{report['variants_registered']}`; unseal rows: {report['unseal_rows']}.", ""]
    return "\n".join(lines)


__all__ = ["build_report", "scalars", "to_markdown", "REPORT_VERSION"]
