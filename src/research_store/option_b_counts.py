"""
src/research_store/option_b_counts.py
-------------------------------------
M10A2 WP8 (Q-M10A-15: build the counting tool, do NOT implement option (b)). `option-b-counts-v1`: a READ-ONLY
report over the L1/L2 listing facts already in a research store (the full-index rows and the submissions rows
of `sec-listing-forms --steps index,submissions`) and one `security-master-v3` build. It makes no request and
writes nothing to the store. COUNTS ONLY: no identifier, no company name, no text.

Option (b) would fetch the Form 25 / 25-NSE / 8-A12B DOCUMENTS (to read the class and exchange they name).
The report states what that would cost, so the owner can decide on it with numbers:
1. those filings per year, by form (amendments counted with their base form and apart);
2. how many fall on issuers that have a common-stock segment in the build;
3. how many closed segments lack a corroborating Form 25 (closure dated without one), by closure rule, and the
   `closure_unconfirmed_sealed` segments;
4. the SEC request estimate for option (b): one request per filing whose primary document the submissions
   rows name, two (the filing index page, then the document) otherwise; the time at <= 8 requests per second
   and the number of 6.5-hour battery sessions — for all those filings and for the common-issuer subset.
Development evidence only (knowable by 2025-11-30, `evidence-seal-v1`); later filings are sealed.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Dict, Optional

from src.research_store.reader_v3 import DEV_EVIDENCE_LAST

REPORT_VERSION = "option-b-counts-v1"
FORM_GROUPS = {"25": "25", "25/A": "25", "25-NSE": "25-NSE", "25-NSE/A": "25-NSE", "8-A12B": "8-A12B",
               "8-A12B/A": "8-A12B"}
DOCUMENT_FORMS = tuple(FORM_GROUPS)
SEC_PER_SECOND = 8.0
SESSION_HOURS = 6.5
FAMILY_LABEL = {"strict": "primary", "static-reference": "secondary"}


def _estimate(with_document: int, without_document: int) -> Dict[str, object]:
    requests = with_document + 2 * without_document
    seconds = requests / SEC_PER_SECOND
    return {"filings": with_document + without_document, "requests": requests,
            "requests_rule": "1 per filing with a known primary document, 2 otherwise",
            "hours_at_8_per_second": round(seconds / 3600.0, 2),
            "battery_sessions_6_5h": max(1, math.ceil(seconds / (SESSION_HOURS * 3600.0))) if requests else 0}


def build_report(reader, *, family: str = "strict", build_id: Optional[str] = None) -> dict:
    """The WP8 counts of one store (a `ResearchStoreReaderV3`) and one master v3 build of `family`."""
    from src.research_store.backfill_v3 import latest_build_v3
    from src.research_store.timeutil import now_utc
    from src.research_store.universe_v3 import final_rows
    if family not in FAMILY_LABEL:
        raise ValueError("family is strict or static-reference")
    view = reader.as_of_v3(DEV_EVIDENCE_LAST)
    filings = view.sealed_filing_index(forms=DOCUMENT_FORMS)
    build_id = build_id or latest_build_v3(reader, family)
    master = final_rows(reader, build_id, family)[0] if build_id else []
    common_ciks = {row["cik"] for row in master if row["class_kind"] == "common"}

    by_year: Dict[str, Counter] = {}
    on_common: Counter = Counter()
    docs = {"all": Counter(), "common": Counter()}
    for row in filings:
        group = FORM_GROUPS[row["form"]]
        year = row["filed_date"][:4]
        counter = by_year.setdefault(year, Counter())
        counter[group] += 1
        if row["form"].endswith("/A"):
            counter[f"{group} amendments"] += 1
        key = "with_document" if row.get("primary_document") else "without_document"
        docs["all"][key] += 1
        if row["cik"] in common_ciks:
            on_common[group] += 1
            docs["common"][key] += 1

    closed = [r for r in master if r["status"] == "closed"]
    uncorroborated: Counter = Counter()
    for row in closed:
        if row["close_dating"] != "form25-plus-10":
            uncorroborated[row["close_rule"]] += 1
    return {
        "version": REPORT_VERSION, "generated_at": now_utc(), "family": family, "family_label": FAMILY_LABEL[family],
        "build_id": build_id,
        "label": "counts only; read-only; local, never published or committed; option (b) NOT implemented",
        "evidence": f"development filings knowable by {DEV_EVIDENCE_LAST[:10]} (later filings are sealed)",
        "filings_by_year": {y: dict(sorted(c.items())) for y, c in sorted(by_year.items())},
        "filings_total": dict(sorted(sum(by_year.values(), Counter()).items())),
        "on_issuers_with_a_common_segment": dict(sorted(on_common.items())),
        "issuers_with_a_common_segment": len(common_ciks),
        "segments": {"total": len(master), "closed": len(closed),
                     "closed_by_rule": dict(sorted(Counter(r["close_rule"] for r in closed).items())),
                     "closed_without_a_corroborating_form25": sum(uncorroborated.values()),
                     "closed_without_a_corroborating_form25_by_rule": dict(sorted(uncorroborated.items())),
                     "closure_unconfirmed_sealed": sum(1 for r in master if r["status"] == "closure_unconfirmed_sealed"),
                     "open": sum(1 for r in master if r["status"] == "open")},
        "option_b_estimate": {"all_filings": _estimate(docs["all"]["with_document"], docs["all"]["without_document"]),
                              "common_issuers_only": _estimate(docs["common"]["with_document"],
                                                               docs["common"]["without_document"]),
                              "rate": "<= 8 requests per second (SEC fair access)",
                              "basis": "the L1/L2 rows in this store; a store whose listing steps are partial "
                                       "under-counts"},
    }


def to_markdown(report: dict) -> str:
    lines = [f"# {REPORT_VERSION}", "", f"Family **{report['family']}** ({report['family_label']}), build "
             f"`{report['build_id']}`. {report['label']}.", "", f"Evidence: {report['evidence']}.", "",
             "## Form 25 / 25-NSE / 8-A12B filings per year", "",
             "| Year | 25 | 25-NSE | 8-A12B | amendments (25 / 25-NSE / 8-A12B) |", "|---|---:|---:|---:|---|"]
    for year, c in report["filings_by_year"].items():
        amend = " / ".join(str(c.get(f"{g} amendments", 0)) for g in ("25", "25-NSE", "8-A12B"))
        lines.append(f"| {year} | {c.get('25', 0)} | {c.get('25-NSE', 0)} | {c.get('8-A12B', 0)} | {amend} |")
    t, oc = report["filings_total"], report["on_issuers_with_a_common_segment"]
    lines += [f"| **all** | {t.get('25', 0)} | {t.get('25-NSE', 0)} | {t.get('8-A12B', 0)} | |", "",
              f"On issuers with a common-stock segment ({report['issuers_with_a_common_segment']} issuers): "
              f"25 {oc.get('25', 0)}, 25-NSE {oc.get('25-NSE', 0)}, 8-A12B {oc.get('8-A12B', 0)}.", "",
              "## Segments of the build", "", "| Count | Value |", "|---|---:|"]
    for key, value in report["segments"].items():
        if isinstance(value, dict):
            value = ", ".join(f"{k}: {v}" for k, v in value.items()) or "none"
        lines.append(f"| {key.replace('_', ' ')} | {value} |")
    lines += ["", "## Option (b) estimate (not implemented)", "",
              "| Scope | Filings | SEC requests | Hours at 8/s | 6.5 h battery sessions |", "|---|---:|---:|---:|---:|"]
    for scope in ("all_filings", "common_issuers_only"):
        e = report["option_b_estimate"][scope]
        lines.append(f"| {scope.replace('_', ' ')} | {e['filings']} | {e['requests']} | {e['hours_at_8_per_second']} "
                     f"| {e['battery_sessions_6_5h']} |")
    lines += ["", f"Requests: {report['option_b_estimate']['all_filings']['requests_rule']}. "
              f"{report['option_b_estimate']['basis']}.", ""]
    return "\n".join(lines)


__all__ = ["REPORT_VERSION", "build_report", "to_markdown", "DOCUMENT_FORMS"]
