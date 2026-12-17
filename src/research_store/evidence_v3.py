"""
src/research_store/evidence_v3.py
---------------------------------
M10A2 WP9 (and the WP7 quality counts): `research-evidence-v3`, the evidence tables of one `security-master-v3`
build and its `universe-v3`, for ONE family, labelled in every output (`strict` = primary, stated from 2019-07;
`static-reference` = the labelled secondary family, Q-M10A-5). READ-ONLY and COUNTS ONLY: no identifier, no
company name, no price, no return. The report stays local (`_research_store\\reports\\`); committed documents
may quote its counts, never identifiers beyond the regression-set tickers.

Tables:
1. universe-v3 members per month (sessions built, member-days, distinct securities; development months only)
   and the first non-empty month; in the secondary family every month before 2019-07-01 carries the label
   "survivorship-biased: descriptive only, never a gate input" (G1 addendum item 3, owner-approved 2026-12-16);
2. segments per issuer (issuers with 1, 2, 3+ segments; issuers with several classes);
3. segment status and closures by rule — (a) `absent-from-cover`, (b) `item-201-301-no-cover` — and by dating;
4. `coverage_gap` notes by reason (a gap never closes a segment) and `closure_unconfirmed_sealed` segments;
5. `bar-validation-v2` outcomes and failures by reason (first failing reason, and every failing check);
6. the reasons universe-v3 gave on its built sessions (summed per reason).
"""

from __future__ import annotations

from collections import Counter
from typing import Dict, Optional

from src.research_store.universe_v3 import (FAMILY_LABEL, RULE_VERSION as UNIVERSE_RULE, STRICT_FROM,
                                            SURVIVORSHIP_LABEL, final_rows, survivorship_label)

REPORT_VERSION = "research-evidence-v3"


def _segments(master: list) -> dict:
    per_issuer = Counter(row["cik"] for row in master)
    classes = {}
    for row in master:
        classes.setdefault(row["cik"], set()).add(row["class_key"])
    closed = [r for r in master if r["status"] == "closed"]
    gaps: Counter = Counter()
    gap_segments = 0
    for row in master:
        notes = (row.get("evidence") or {}).get("notes") or {}
        found = {k: v for k, v in notes.items() if k.startswith("coverage_gap:")}
        gap_segments += bool(found)
        for key, n in found.items():
            gaps[key.split(":", 1)[1]] += int(n)
    return {
        "segments": len(master), "issuers": len(per_issuer),
        "issuers_by_segment_count": {"1": sum(1 for n in per_issuer.values() if n == 1),
                                     "2": sum(1 for n in per_issuer.values() if n == 2),
                                     "3+": sum(1 for n in per_issuer.values() if n >= 3)},
        "issuers_with_several_classes": sum(1 for keys in classes.values() if len(keys) > 1),
        "relisted_segments": sum(1 for r in master if r["segment_no"] > 1),
        "status": dict(sorted(Counter(r["status"] for r in master).items())),
        "closures_by_rule": dict(sorted(Counter(r["close_rule"] for r in closed).items())),
        "closures_by_dating": dict(sorted(Counter(r["close_dating"] for r in closed).items())),
        "closure_unconfirmed_sealed": sum(1 for r in master if r["status"] == "closure_unconfirmed_sealed"),
        "coverage_gap_notes_by_reason": dict(sorted(gaps.items())),
        "segments_with_a_coverage_gap": gap_segments,
    }


def _validation(reader, build_id: str) -> dict:
    rows = reader.validations_v2(build_id)
    outcomes = Counter(r["outcome"] for r in rows.values())
    first = Counter(r["first_fail_reason"] for r in rows.values() if r["outcome"] == "fail")
    every: Counter = Counter()
    findings: Counter = Counter()
    for r in rows.values():
        reasons = r["reasons"] or {}
        for key, n in (reasons.get("failing") or {}).items():
            every[key] += int(n)
        for key, n in (reasons.get("findings") or {}).items():
            findings[key] += int(n)
    return {"securities": len(rows), "outcomes": dict(sorted(outcomes.items())),
            "failures_by_first_reason": dict(sorted(first.items())),
            "failing_checks_by_reason": dict(sorted(every.items())),
            "non_failing_findings": dict(sorted(findings.items()))}


def _universe_reasons(reader, build_id: str, family: str) -> Dict[str, int]:
    totals: Counter = Counter()
    for reason, count in reader.conn.execute(
            "SELECT reason, count FROM rs_universe_v3_counts WHERE build_id = ? AND family = ? AND rule_version = ? "
            "AND as_of_date <= '2025-11-30'", (build_id, family, UNIVERSE_RULE)):
        totals[reason] += int(count)
    return dict(sorted(totals.items()))


def build_report(reader, *, family: str = "strict", build_id: Optional[str] = None) -> dict:
    """The WP9 tables of one family's build (the latest one when `build_id` is None)."""
    from src.research_store.backfill_v3 import latest_build_v3
    from src.research_store.timeutil import now_utc
    if family not in FAMILY_LABEL:
        raise ValueError("family is strict or static-reference")
    from src.research_store.security_master_v3 import RULES, build_rules
    build_id = build_id or latest_build_v3(reader, family)
    rules = build_rules(reader, build_id) if build_id else None
    report = {"version": REPORT_VERSION, "generated_at": now_utc(), "family": family,
              "family_label": FAMILY_LABEL[family], "build_id": build_id,
              "build_rules": "current" if rules == RULES else ("superseded" if build_id else None),
              "label": f"{family} family ({FAMILY_LABEL[family]}); counts only; local, never published",
              "strict_stated_from": STRICT_FROM}
    if build_id is None:
        return {**report, "note": "no security-master-v3 build of this family in the store"}
    master = final_rows(reader, build_id, family)[0]
    months = reader.universe_v3_month_counts(build_id, family)
    for month, counts in months.items():
        label = survivorship_label(family, month)
        if label:
            counts["label"] = label
    first = next((m for m, c in months.items() if c["member_days"] > 0), None)
    labelled = [m for m, c in months.items() if c.get("label")]
    survivorship = ({"months": len(labelled), "first": labelled[0], "last": labelled[-1], "label": SURVIVORSHIP_LABEL,
                     "before": STRICT_FROM} if labelled else None)
    return {**report, "members_per_month": months, "first_non_empty_month": first,
            "survivorship_biased_months": survivorship,
            "segments": _segments(master), "bar_validation": _validation(reader, build_id),
            "universe_reasons": _universe_reasons(reader, build_id, family)}


def _cell(value) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{k}: {v}" for k, v in value.items()) or "none"
    return str(value)


def to_markdown(report: dict) -> str:
    lines = [f"# {REPORT_VERSION} — {report['family']} family ({report['family_label']})", "",
             f"Build `{report['build_id']}`; generated {report['generated_at']}; {report['label']}. The strict "
             f"family is stated from {report['strict_stated_from']}.", ""]
    if "note" in report:
        return "\n".join(lines + [report["note"], ""])
    lines += ["## 1. Universe-v3 members per month", "",
              f"First non-empty month: **{report['first_non_empty_month']}**.", ""]
    survivorship = report.get("survivorship_biased_months")
    if survivorship:
        lines += [f"**{survivorship['months']} months ({survivorship['first']} .. {survivorship['last']}), every "
                  f"secondary-family month before {survivorship['before']}: {survivorship['label']}.**", ""]
    lines += ["| Month | Sessions built | Member-days | Distinct securities | Label |", "|---|---:|---:|---:|---|"]
    lines += [f"| {m} | {c['sessions']} | {c['member_days']} | {c['securities']} | {c.get('label', '')} |"
              for m, c in report["members_per_month"].items()]
    lines += ["", "## 2–4. Segments, closures, coverage", "", "| Count | Value |", "|---|---|"]
    lines += [f"| {k.replace('_', ' ')} | {_cell(v)} |" for k, v in report["segments"].items()]
    lines += ["", "## 5. Bar validation (`bar-validation-v2`)", "", "| Count | Value |", "|---|---|"]
    lines += [f"| {k.replace('_', ' ')} | {_cell(v)} |" for k, v in report["bar_validation"].items()]
    lines += ["", "## 6. Universe-v3 reasons (summed over built sessions)", "", "| Reason | Security-days |",
              "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in report["universe_reasons"].items()]
    return "\n".join(lines + [""])


__all__ = ["REPORT_VERSION", "build_report", "to_markdown"]
