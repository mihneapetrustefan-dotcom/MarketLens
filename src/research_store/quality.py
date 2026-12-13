"""
src/research_store/quality.py
-----------------------------
`research-data-quality-v1` (M09, A6): the LOCAL data-quality report of a research store.
It runs on the owner's machine and is never published. It holds COUNTS AND RATES ONLY:
no headline, summary, company name or other content, and no secret.

Sections (A6):
  coverage per source and year            delisted share of the universe per year
  missing sessions and gaps               duplicates (revisions, repeats, edits)
  point-in-time violations                split/dividend consistency (raw jumps without a split)
  symbol-mapping failures                 8-K item distribution per year
  headline coverage per symbol            SEC acceptance -> first Benzinga headline delay

Every input comes through `ResearchStoreReader` (read-only, marker-checked). The results
are written as Markdown and JSON to `_research_store\\reports\\` and, as scalars, to
`rs_data_quality` through the writer (`scripts/research_data_quality.py`).
"""

from __future__ import annotations

import bisect
import json
import statistics
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from src.research_store.timeutil import ResearchCalendar, parse_utc, regular_open_utc, utc_iso
from src.research_store.universe import RULE_VERSION as UNIVERSE_RULE

REPORT_VERSION = "research-data-quality-v1"
MATCH_RULE = "sec-benzinga-match-v1"
#: A raw close-to-close move at least this large (up or down) on a day without a recorded
#: split is reported as an unexplained jump (a missing split, or a real move: report only).
JUMP_RATIO = 1.8
#: SEC -> headline matching window around the acceptance time.
MATCH_BEFORE = timedelta(hours=24)
MATCH_AFTER = timedelta(hours=72)


def _percentile(values: List[float], q: float) -> Optional[float]:
    """Linear interpolation between closest ranks (numpy's default), rounded to 0.1."""
    if not values:
        return None
    ordered = sorted(values)
    position = q * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (position - low), 1)


def _gaps_and_jumps(reader, calendar: ResearchCalendar) -> Dict:
    splits = reader.split_dates()
    session_cache: Dict[str, bool] = {}

    def is_session(day: str) -> bool:
        if day not in session_cache:
            session_cache[day] = calendar.is_session(date.fromisoformat(day))
        return session_cache[day]

    series = gaps = missing = non_session = jumps = explained = 0
    current, previous = None, None
    first = last = None
    present = 0

    def close_series():
        nonlocal gaps, missing
        if current is None or first is None:
            return
        expected = sum(1 for _ in calendar.sessions(date.fromisoformat(first), date.fromisoformat(last)))
        lost = max(0, expected - present)
        if lost:
            gaps += 1
            missing += lost

    for source, feed, symbol, day, close in reader.iter_bar_closes():
        key = (source, feed, symbol)
        if key != current:
            close_series()
            current, previous, first, present = key, None, day, 0
            series += 1
        last = day
        if not is_session(day):
            non_session += 1
        else:
            present += 1
        # M10A seal: a sealed holdout close is withheld (None) and is never compared.
        if previous is not None and close is not None and previous > 0 and close > 0:
            ratio = close / previous
            if ratio >= JUMP_RATIO or ratio <= 1 / JUMP_RATIO:
                if (symbol, day) in splits:
                    explained += 1
                else:
                    jumps += 1
        previous = close
    close_series()
    return {"series": series, "series_with_missing_sessions": gaps, "missing_sessions": missing,
            "bars_on_non_session_days": non_session, "jumps_with_split": explained,
            "jumps_without_split": jumps, "jump_ratio": JUMP_RATIO}


def _time_pit(reader, calendar: ResearchCalendar) -> Dict:
    """Bars knowable before their session close; actions knowable before their ex-date open."""
    closes: Dict[str, Optional[str]] = {}
    opens: Dict[str, Optional[str]] = {}
    bars_early = bars_checked = actions_early = actions_checked = 0
    for day, knowable in reader.iter_bar_times():
        if day not in closes:
            window = calendar.session_window(date.fromisoformat(day))
            closes[day] = utc_iso(window[1]) if window[1] else None
        bars_checked += 1
        if closes[day] is not None and knowable < closes[day]:
            bars_early += 1
    for _type, ex_date, knowable in reader.iter_action_times():
        if ex_date not in opens:  # `ex-date-open-v1`: 09:30 ET on the ex-date, as the writer stamps it
            opens[ex_date] = utc_iso(regular_open_utc(date.fromisoformat(ex_date)))
        actions_checked += 1
        if knowable < opens[ex_date]:
            actions_early += 1
    return {"bars_knowable_before_session_close": bars_early, "bars_checked": bars_checked,
            "actions_knowable_before_ex_date_open": actions_early, "actions_checked": actions_checked}


def _delisted_share(reader) -> Dict:
    securities = {r["security_key"]: r for r in reader.static_reference("rs_securities")}
    out = {}
    for year, members in sorted(reader.members_by_year(UNIVERSE_RULE).items()):
        total = sum(members.values())
        gone = sum(n for key, n in members.items()
                   if key in securities and (securities[key].get("status") == "inactive"
                                             or securities[key].get("delisted_on")))
        out[year] = {"member_days": total, "member_days_of_now_delisted": gone,
                     "share": round(gone / total, 4) if total else None}
    return out


def _headline_coverage(reader) -> Dict:
    out = {}
    for year, per_symbol in sorted(reader.headline_counts_by_symbol_year().items()):
        counts = sorted(per_symbol.values())
        out[year] = {"symbols_with_headlines": len(counts), "headlines_per_symbol_min": counts[0],
                     "headlines_per_symbol_median": statistics.median(counts), "headlines_per_symbol_max": counts[-1]}
    return out


def _sec_to_headline_delay(reader) -> Dict:
    events = reader.earnings_acceptances()
    by_cik = reader.cik_symbols()
    symbols = set().union(*by_cik.values()) if by_cik else set()
    times = reader.headline_times(symbols) if symbols else {}
    delays, unmapped, unmatched = [], 0, 0
    for cik, acceptance in events:
        mapped = by_cik.get(cik)
        if not mapped:
            unmapped += 1
            continue
        accepted = parse_utc(acceptance)
        low, high = utc_iso(accepted - MATCH_BEFORE), utc_iso(accepted + MATCH_AFTER)
        first = None
        for symbol in mapped:
            series = times.get(symbol, [])
            i = bisect.bisect_left(series, low)
            if i < len(series) and series[i] <= high and (first is None or series[i] < first):
                first = series[i]
        if first is None:
            unmatched += 1
            continue
        delays.append((parse_utc(first) - accepted).total_seconds() / 60.0)
    return {"rule": MATCH_RULE, "window_hours": [-24, 72], "events": len(events), "events_without_symbol": unmapped,
            "events_without_headline": unmatched, "matched": len(delays),
            "delay_minutes_p10": _percentile(delays, 0.10), "delay_minutes_median": _percentile(delays, 0.50),
            "delay_minutes_p90": _percentile(delays, 0.90),
            "share_headline_before_acceptance": round(sum(1 for d in delays if d < 0) / len(delays), 4)
            if delays else None}


def build_report(reader, *, calendar: Optional[ResearchCalendar] = None, now: Optional[datetime] = None) -> Dict:
    calendar = calendar or ResearchCalendar()
    stamp = utc_iso(now or datetime.now(timezone.utc))
    pit = reader.pit_counts()
    pit.update(_time_pit(reader, calendar))
    return {
        "version": REPORT_VERSION, "generated_at": stamp, "counts_only": True,
        "coverage_by_year": reader.coverage_by_year(),
        "delisted_share_by_year": _delisted_share(reader),
        "sessions_and_jumps": _gaps_and_jumps(reader, calendar),
        "duplicates": reader.duplicate_counts(),
        "pit_violations": pit,
        "symbol_mapping": reader.symbol_mapping_counts(),
        "item_distribution_by_year": reader.item_counts_by_year(),
        "headline_coverage_by_year": _headline_coverage(reader),
        "sec_to_headline_delay": _sec_to_headline_delay(reader),
    }


def scalars(report: Dict):
    """(check_name, scope, value) for `rs_data_quality` (numbers only)."""
    for section in ("sessions_and_jumps", "duplicates", "pit_violations", "symbol_mapping"):
        for name, value in report[section].items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                yield section + "." + name, "store", float(value)
    for table, years in report["coverage_by_year"].items():
        for year, n in years.items():
            yield "coverage." + table, year, float(n)
    delay = report["sec_to_headline_delay"]
    for name in ("events", "matched", "delay_minutes_median"):
        if isinstance(delay.get(name), (int, float)):
            yield "sec_to_headline_delay." + name, "store", float(delay[name])


def pit_violation_total(report: Dict) -> int:
    pit = report["pit_violations"]
    return sum(v for k, v in pit.items() if not k.endswith("_checked"))


def to_markdown(report: Dict) -> str:
    lines = [f"# Research data quality ({report['version']})", "",
             f"Generated {report['generated_at']}. **Local only, never published. Counts and rates only.**", ""]

    def table(title, header, rows):
        lines.extend([f"## {title}", "", "| " + " | ".join(header) + " |", "|" + "---|" * len(header)])
        lines.extend("| " + " | ".join("n/a" if c is None else str(c) for c in row) + " |" for row in rows)
        if not rows:
            lines.append("| " + " | ".join(["none"] + [""] * (len(header) - 1)) + " |")
        lines.append("")

    cov = report["coverage_by_year"]
    years = sorted({y for t in cov.values() for y in t})
    table("Coverage per source and year", ["Table"] + years,
          [[t] + [cov[t].get(y, 0) for y in years] for t in sorted(cov)])
    table("Delisted share of the universe (member-days of names inactive or delisted today)",
          ["Year", "Member-days", "Of now-delisted names", "Share"],
          [[y, v["member_days"], v["member_days_of_now_delisted"], v["share"]]
           for y, v in report["delisted_share_by_year"].items()])
    for title, key in (("Missing sessions, gaps and raw jumps", "sessions_and_jumps"), ("Duplicates", "duplicates"),
                       ("Point-in-time violations (expected 0)", "pit_violations"),
                       ("Symbol mapping", "symbol_mapping")):
        table(title, ["Check", "Value"], [[k, v] for k, v in report[key].items()])
    items = report["item_distribution_by_year"]
    codes = sorted({c for y in items.values() for c in y})
    table("8-K item distribution per year (filings carrying the item)", ["Item"] + sorted(items),
          [[c] + [items[y].get(c, 0) for y in sorted(items)] for c in codes])
    table("Headline coverage per symbol", ["Year", "Symbols", "Min", "Median", "Max"],
          [[y, v["symbols_with_headlines"], v["headlines_per_symbol_min"], v["headlines_per_symbol_median"],
            v["headlines_per_symbol_max"]] for y, v in report["headline_coverage_by_year"].items()])
    delay = report["sec_to_headline_delay"]
    table(f"SEC acceptance to first Benzinga headline (item 2.02 events, {delay['rule']}, window -24 h / +72 h)",
          ["Measure", "Value"], [[k, v] for k, v in delay.items() if k not in ("rule", "window_hours")])
    return "\n".join(lines)


def to_json(report: Dict) -> str:
    return json.dumps(report, indent=2, sort_keys=True, default=str)


__all__ = ["REPORT_VERSION", "build_report", "to_markdown", "to_json", "scalars", "pit_violation_total"]
