#!/usr/bin/env python3
"""
scripts/diagnose_missing_canonical_refs.py
--------------------------------------------
M06 (D, owner decision O-M05-1b): READ-ONLY diagnosis of the canonical-event
references M05 found dangling on the published database (observations, event
studies and signals whose `event_id` is not a `canonical_events` row).

Every missing id is classified from SCHEMA AND ID STRUCTURE ONLY (no article
text, no titles, no prices), with this precedence (first match wins):

  (c) alias_or_identity      the id is a known identity: an
                             `canonical_event_aliases.old_canonical_event_id`, or a
                             `canonical_event_identity` id / superseded id;
  (b) canonical_removed      a canonical-scheme id (`ce-`/`cev-` + 16 hex, minted by
                             scripts/fuse_events.py / src/fusion/engine.py) that a
                             `fusion_decisions` row still points to: the canonical
                             row was pruned by a fusion re-run (fuse_events.py
                             `canonical_id_for`: a group's id changes when a report
                             joins it, and persist() prunes rows absent from the run);
  (a) legacy_scheme          a Phase-4 report id (`evt-` + 16/20 hex,
                             scripts/populate_events.py, src/events/fingerprint.py):
                             the row references a legacy event, not a canonical one
                             (sub-count: whether that report still exists in `events`);
  (d) unclassifiable         anything else (sub-count: canonical scheme with no trace,
                             or another scheme).

Per relation and category it reports counts, the created-at range of the
referencing rows, and at most `MAX_SAMPLE_IDS` ids (ids only). Referencing rows
that protection rule v2 (src/safety/protected_content.py) excludes are never
selected: they are only COUNTED, in SQL ("excluded_by_protection_rule_rows";
brief M06 §6.D). The protected TIME windows of the protected experiment
(`autoresearch_protected_windows`) are a protected table and are never read, so
no count against them is made (DEFERRED in the M06 record). Nothing is repaired;
repair is OG-4.

SAFETY. `--db` is required and opened through the M02 guard read-only
(`open_pipeline_db(..., apply=False)`: `mode=ro`) with `PRAGMA query_only`; the
file is byte-identical after a run. Two files (JSON + Markdown) go to `--out`.
Exit 0 = report produced; 2 = refused by the guard (protected path, missing file).

    python scripts/diagnose_missing_canonical_refs.py --db <copy> --out <dir>
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.data_access.connection import open_pipeline_db  # noqa: E402
from src.safety.protected_content import (  # noqa: E402
    PROTECTED_CONTENT_VERSION, exclusion_predicate, sqlite_columns_of,
)
from src.safety.protected_paths import add_db_arguments, allow_from_args, is_protected, refuse  # noqa: E402

REPORT_VERSION = "missing-canonical-refs-v1"
#: Owner-configurable: ids listed per category (ids only).
MAX_SAMPLE_IDS = 10
#: (relation, referencing table, reference column, created-at column candidates)
RELATIONS = (
    ("observation->canonical_event", "research_observations", "event_id", ("observation_created_at", "created_at")),
    ("event_study->canonical_event", "event_studies", "event_id", ("computed_at", "created_at")),
    ("signal->canonical_event", "signals", "event_id", ("created_at",)),
)
CANONICAL_TABLE, CANONICAL_KEY = "canonical_events", "canonical_event_id"
#: Canonical ids: scripts/fuse_events.py `ce-` + sha1[:16]; src/fusion/engine.py `cev-` + uuid4 hex[:16].
CANONICAL_SCHEME = re.compile(r"^(ce|cev)-[0-9a-f]{16}$")
#: Phase-4 report ids: scripts/populate_events.py `evt-` + 16 hex; src/events/fingerprint.py `evt-` + 20 hex;
#: src/events/extractor.py `evt-` + uuid4 hex[:16].
LEGACY_SCHEME = re.compile(r"^evt-[0-9a-f]{16}([0-9a-f]{4})?$")
CATEGORIES = ("c_alias_or_identity", "b_canonical_removed_by_fusion", "a_legacy_scheme", "d_unclassifiable")


def _tables(conn: sqlite3.Connection) -> Set[str]:
    return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _ids(conn: sqlite3.Connection, columns_of, table: str, *columns: str) -> Set[str]:
    """Distinct non-null ids from `table` (rule v2 applied in the SQL); empty when absent."""
    have = columns_of(table)
    found: Set[str] = set()
    keep = exclusion_predicate(table, columns_of)
    for column in columns:
        if column in have:
            found.update(str(r[0]) for r in conn.execute(
                f'SELECT DISTINCT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL AND {keep}'))
    return found


def known_identities(conn: sqlite3.Connection, columns_of) -> Dict[str, Set[str]]:
    return {
        "aliases": _ids(conn, columns_of, "canonical_event_aliases", "old_canonical_event_id"),
        "identity": _ids(conn, columns_of, "canonical_event_identity", "canonical_event_id",
                         "supersedes_canonical_event_id"),
        "fusion_decisions": _ids(conn, columns_of, "fusion_decisions", "canonical_event_id"),
        "legacy_events": _ids(conn, columns_of, "events", "event_id"),
    }


def classify(event_id: str, known: Dict[str, Set[str]]) -> Tuple[str, str]:
    """(category, sub-reason) for one missing id; see the module docstring for the precedence."""
    if event_id in known["aliases"]:
        return "c_alias_or_identity", "alias (old id of a recorded transition)"
    if event_id in known["identity"]:
        return "c_alias_or_identity", "canonical_event_identity"
    canonical = bool(CANONICAL_SCHEME.match(event_id))
    if canonical and event_id in known["fusion_decisions"]:
        return "b_canonical_removed_by_fusion", "a fusion decision still points to it"
    if LEGACY_SCHEME.match(event_id):
        return "a_legacy_scheme", ("report still in events" if event_id in known["legacy_events"]
                                   else "report not in events")
    return "d_unclassifiable", ("canonical scheme, no trace" if canonical else "other id scheme")


def _range(values: Sequence[Optional[str]]) -> Optional[List[str]]:
    present = sorted(str(v) for v in values if v)
    return [present[0], present[-1]] if present else None


def diagnose_relation(conn: sqlite3.Connection, columns_of, known, relation: str, table: str, column: str,
                      created_candidates: Sequence[str]) -> Dict[str, Any]:
    have = columns_of(table)
    if column not in have:
        return {"status": "absent", "missing": [f"{table}.{column}"]}
    if CANONICAL_KEY not in columns_of(CANONICAL_TABLE):
        return {"status": "absent", "missing": [f"{CANONICAL_TABLE}.{CANONICAL_KEY}"]}
    created = next((c for c in created_candidates if c in have), None)
    keep = exclusion_predicate(table, columns_of, alias="t")
    canonical_keep = exclusion_predicate(CANONICAL_TABLE, columns_of)
    dangling = (f't."{column}" IS NOT NULL AND t."{column}" NOT IN '
                f'(SELECT {CANONICAL_KEY} FROM {CANONICAL_TABLE} WHERE {CANONICAL_KEY} IS NOT NULL AND {canonical_keep})')
    total = conn.execute(f'SELECT COUNT(*) FROM "{table}" t WHERE {keep}').fetchone()[0]
    nulls = conn.execute(f'SELECT COUNT(*) FROM "{table}" t WHERE t."{column}" IS NULL AND {keep}').fetchone()[0]
    # Rows excluded by the protection rule are never selected: only counted (brief §6.D).
    protected = conn.execute(f'SELECT COUNT(*) FROM "{table}" t WHERE {dangling} AND NOT ({keep})').fetchone()[0]
    created_sql = f't."{created}"' if created else "NULL"
    rows = conn.execute(f'SELECT t."{column}", {created_sql} FROM "{table}" t WHERE {dangling} AND {keep}').fetchall()
    out: Dict[str, Any] = {"status": "ok", "referencing_rows": total, "null_references": nulls,
                           "dangling_rows": len(rows), "distinct_missing_ids": len({r[0] for r in rows}),
                           "created_at_column": created, "excluded_by_protection_rule_rows": protected,
                           "categories": {}}
    by_category: Dict[str, Dict[str, Any]] = {c: {"ids": {}, "rows": 0, "created": []} for c in CATEGORIES}
    for event_id, created_at in rows:
        category, reason = classify(str(event_id), known)
        bucket = by_category[category]
        bucket["ids"][str(event_id)] = reason
        bucket["rows"] += 1
        bucket["created"].append(created_at)
    for category, bucket in by_category.items():
        reasons: Dict[str, int] = {}
        for reason in bucket["ids"].values():
            reasons[reason] = reasons.get(reason, 0) + 1
        out["categories"][category] = {
            "distinct_ids": len(bucket["ids"]), "rows": bucket["rows"],
            "created_at_range": _range(bucket["created"]), "ids_by_reason": dict(sorted(reasons.items())),
            "sample_ids": sorted(bucket["ids"])[:MAX_SAMPLE_IDS]}
    out["_missing_ids"] = sorted({str(r[0]) for r in rows})
    return out


def build_report(conn: sqlite3.Connection, database_name: str = "") -> Dict[str, Any]:
    columns_of = sqlite_columns_of(conn)
    known = known_identities(conn, columns_of)
    report: Dict[str, Any] = {
        "report_version": REPORT_VERSION, "generated_at": datetime.now(timezone.utc).isoformat(),
        "database": database_name, "protected_exclusion": PROTECTED_CONTENT_VERSION,
        "max_sample_ids": MAX_SAMPLE_IDS,
        "known_id_sets": {name: len(ids) for name, ids in known.items()},
        "relations": {}, "repair": "none (read-only; repair is OG-4)"}
    missing_by_relation: Dict[str, Set[str]] = {}
    for relation, table, column, created in RELATIONS:
        result = diagnose_relation(conn, columns_of, known, relation, table, column, created)
        missing_by_relation[relation] = set(result.pop("_missing_ids", []))
        report["relations"][relation] = result
    every = set().union(*missing_by_relation.values()) if missing_by_relation else set()
    report["distinct_missing_ids_all_relations"] = len(every)
    names = list(missing_by_relation)
    report["shared_missing_ids"] = {
        f"{a} & {b}": len(missing_by_relation[a] & missing_by_relation[b])
        for i, a in enumerate(names) for b in names[i + 1:]}
    return report


def to_markdown(report: Dict[str, Any]) -> str:
    lines = [f"# Missing canonical-event references ({report['report_version']})", "",
             f"- database: `{report['database']}`; protection rule: {report['protected_exclusion']}",
             f"- known id sets: {report['known_id_sets']}",
             f"- distinct missing ids over all relations: {report['distinct_missing_ids_all_relations']}",
             f"- shared between relations: {report['shared_missing_ids']}",
             f"- repair: {report['repair']}", ""]
    for relation, result in report["relations"].items():
        lines.append(f"## {relation}")
        if result.get("status") != "ok":
            lines += [f"absent: {result.get('missing')}", ""]
            continue
        lines.append(f"referencing rows {result['referencing_rows']}, null references {result['null_references']}, "
                     f"dangling rows {result['dangling_rows']} ({result['distinct_missing_ids']} distinct ids), "
                     f"excluded by the protection rule (counted, never read): "
                     f"{result['excluded_by_protection_rule_rows']}")
        lines += ["", "| category | distinct ids | rows | created-at range | by reason | sample ids |",
                  "|---|---|---|---|---|---|"]
        for category, item in result["categories"].items():
            span = " .. ".join(item["created_at_range"]) if item["created_at_range"] else "-"
            lines.append(f"| {category} | {item['distinct_ids']} | {item['rows']} | {span} | "
                         f"{item['ids_by_reason']} | {', '.join(item['sample_ids'])} |")
        lines.append("")
    return "\n".join(lines)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Read-only diagnosis of missing canonical-event references (M06 D).")
    add_db_arguments(parser, help_text="database to diagnose (required; opened read-only). "
                                       "Use a disposable copy, never the protected database.")
    parser.add_argument("--out", required=True, help="directory for missing_canonical_refs_<UTC>.json and .md")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    out_dir = os.path.abspath(args.out)
    if is_protected(os.path.join(out_dir, "missing_canonical_refs.json")):
        refuse(f"refusing to write the report into a protected location: {args.out}")
    conn = open_pipeline_db(args.db, apply=False, allow_protected=allow_from_args(args))
    try:
        conn.execute("PRAGMA query_only = ON")
        report = build_report(conn, os.path.basename(args.db))
    finally:
        conn.close()
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, "missing_canonical_refs_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    with open(stem + ".json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True, default=str)
    with open(stem + ".md", "w", encoding="utf-8") as handle:
        handle.write(to_markdown(report))
    print(f"missing-canonical-refs report: {stem}.json / .md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
