"""
scripts/audit_duplicate_comparisons.py
------------------------------------------
READ-ONLY audit of `experiments.duplicate_comparisons` (Mission M04, QB-253).

The integrity check (`src/experiments/api.py`, `_duplicate_comparisons`)
counts experiments that repeat another experiment's COMPARISON -- same
evaluators, same parameters, same dataset, same metric -- however their
hypotheses are worded. The register recorded 18 on the run #19 snapshot,
never investigated. This script lists each group under EXACTLY the identity
the integrity check uses (`Experiment.comparison_fingerprint`, recomputed
here from the stored columns without writing anything), its members, their
creation times, and whether their completed results agree, so the cause can
be recorded:

  * `same comparison, different wording`  -- the documented proposal-sweep
    cause (src/domain/experiment_models.py, comparison_fingerprint): several
    hypotheses resolve to one measurement and their results are identical;
  * `same comparison, results differ`     -- a real discrepancy to
    investigate (e.g. a cohort that grew between runs);
  * `same comparison, not all run`        -- at least one member has no
    completed, non-cached run, so agreement cannot be shown.

Usage (the OWNER runs it, on a disposable copy):

    python scripts/audit_duplicate_comparisons.py --db <copy> [--out <dir>]

The protected D20 experiment is excluded in the SQL itself
(`PROTECTED_EXPERIMENT_SQL`), so its rows and results are never read.

Opened through the M02 guard read-only (`apply=False`: `mode=ro`) with
`PRAGMA query_only`; it never writes the database. Exit 0 = report produced
(findings are not a failure); 2 = refused by the guard.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.data_access.connection import open_pipeline_db  # noqa: E402
from src.domain.experiment_models import DatasetSnapshot  # noqa: E402
from src.safety.protected_content import (  # noqa: E402
    PROTECTED_CONTENT_VERSION, exclusion_predicate, sqlite_columns_of,
)
from src.safety.protected_paths import add_db_arguments, allow_from_args  # noqa: E402

#: M06 (B, O-M05-11b): v2 = the M05 audit with protection rule v2 applied to the
#: experiments it reads (also experiments whose definition JSON names a protected
#: label, window or predictor). The M05 audit had no version field (v1).
REPORT_VERSION = "duplicate-comparisons-v2"

#: The stored columns `comparison_fingerprint` is computed from.
KEY_COLUMNS = ("experiment_id", "baseline_evaluator", "baseline_params_json", "candidate_evaluator",
               "candidate_params_json", "dataset_json", "dataset_version", "feature_version",
               "label_version", "metric", "created_at", "name")

#: Never read: the protected D20 experiment(s) (`exp-d20-reversal-anchor-v2-protected`).
#: M05 (P4): the name is checked for "protected" too (brief §3.4: id OR name contains d20 or protected).
PROTECTED_EXPERIMENT_SQL = ("experiment_id NOT LIKE '%d20%' AND experiment_id NOT LIKE '%protected%' "
                            "AND COALESCE(name, '') NOT LIKE '%d20%' AND COALESCE(name, '') NOT LIKE '%protected%'")

#: The result columns compared between members of one group.
RESULT_COLUMNS = ("effect", "effect_low", "effect_high", "baseline_oos_json", "candidate_oos_json")


def _tables(conn: sqlite3.Connection) -> set:
    return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _json(text: Optional[str], default):
    try:
        return json.loads(text or "null") or default
    except (TypeError, ValueError):
        return default


def comparison_key(record: Dict[str, Any]) -> str:
    """
    `Experiment.comparison_fingerprint`, recomputed from one stored row the
    way `src/experiments/api.py::load` rebuilds it (tested equal).
    """
    dataset = _json(record.get("dataset_json"), {})
    snapshot = DatasetSnapshot(
        as_of=dataset.get("as_of"), data_cutoff=dataset.get("data_cutoff"),
        universe=dataset.get("universe", "all"), filters=dataset.get("filters", {}),
        dataset_version=record.get("dataset_version"), feature_version=record.get("feature_version"),
        label_version=record.get("label_version"))
    payload = json.dumps({
        "baseline": {"evaluator": record.get("baseline_evaluator"),
                     "parameters": _json(record.get("baseline_params_json"), {})},
        "candidate": {"evaluator": record.get("candidate_evaluator"),
                      "parameters": _json(record.get("candidate_params_json"), {})},
        "dataset": snapshot.as_dict(),
        "metric": record.get("metric"),
    }, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


def _latest_result(conn: sqlite3.Connection, experiment_id: str) -> Optional[tuple]:
    """The newest completed, non-cached run's result (None if there is none)."""
    return conn.execute(f"""
        SELECT {', '.join('x.' + c for c in RESULT_COLUMNS)}
        FROM experiment_runs r JOIN experiment_results x ON x.run_id = r.run_id
        WHERE r.experiment_id = ? AND r.status = 'completed' AND COALESCE(r.cache_hit, 0) = 0
        ORDER BY r.completed_at DESC, r.run_id DESC LIMIT 1
    """, (experiment_id,)).fetchone()


def audit(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Read only. Groups of experiments that share one comparison."""
    tables = _tables(conn)
    if "experiments" not in tables:
        return {"status": "absent", "groups": [], "redundant": 0}
    have = _columns(conn, "experiments")
    missing = [c for c in KEY_COLUMNS if c not in have]
    if missing:
        return {"status": "absent", "missing": missing, "groups": [], "redundant": 0}
    results_readable = ({"experiment_runs", "experiment_results"} <= tables
                        and set(RESULT_COLUMNS) <= _columns(conn, "experiment_results"))

    by_key: Dict[str, List[Dict[str, Any]]] = {}
    # M06 (B): the M05 filter AND protection rule v2 (never weaker than M05).
    keep = exclusion_predicate("experiments", sqlite_columns_of(conn))
    for row in conn.execute(f"SELECT {', '.join(KEY_COLUMNS)} FROM experiments "
                            f"WHERE {PROTECTED_EXPERIMENT_SQL} AND {keep} ORDER BY experiment_id"):
        record = dict(zip(KEY_COLUMNS, row))
        by_key.setdefault(comparison_key(record), []).append(record)

    groups: List[Dict[str, Any]] = []
    for key, records in sorted(by_key.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(records) < 2:
            continue
        outcomes, unrun = set(), 0
        for record in records:
            found = _latest_result(conn, record["experiment_id"]) if results_readable else None
            if found is None:
                unrun += 1
            else:
                outcomes.add(json.dumps(list(found), default=str))
        cause = ("same comparison, not all run" if unrun else
                 "same comparison, different wording" if len(outcomes) <= 1 else
                 "same comparison, results differ")
        groups.append({
            "comparison_fingerprint": key, "experiments": len(records),
            "members": [{"experiment_id": r["experiment_id"], "name": r["name"],
                         "created_at": r["created_at"]} for r in records],
            "baseline_evaluator": records[0]["baseline_evaluator"],
            "candidate_evaluator": records[0]["candidate_evaluator"], "metric": records[0]["metric"],
            "distinct_results": len(outcomes), "unrun": unrun, "cause": cause})
    return {"status": "ok", "results_readable": results_readable, "groups": groups,
            "redundant": sum(g["experiments"] - 1 for g in groups)}


def to_markdown(report: Dict[str, Any]) -> str:
    lines = ["# Duplicate comparisons audit (QB-253)", "",
             f"- redundant experiments: {report.get('redundant', 0)}",
             f"- groups: {len(report.get('groups', []))}", ""]
    if report.get("report_version"):
        lines[1:1] = [f"- report version: {report['report_version']}; protection rule: "
                      f"{report.get('protected_exclusion')}"]
    for group in report.get("groups", []):
        lines.append(f"## {group['cause']}: {group['experiments']} experiments, "
                     f"{group['distinct_results']} distinct result(s)")
        lines.append(f"`{group['baseline_evaluator']}` vs `{group['candidate_evaluator']}` on "
                     f"`{group['metric']}`")
        lines += [f"- `{m['experiment_id']}` ({m['created_at']}) {m['name']}" for m in group["members"]]
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Read-only duplicate-comparison audit (M04, QB-253).")
    add_db_arguments(parser, help_text="database to audit (required; opened read-only)")
    parser.add_argument("--out", default=None, help="optional directory for the JSON and Markdown report")
    args = parser.parse_args(argv)
    conn = open_pipeline_db(args.db, apply=False, allow_protected=allow_from_args(args))
    try:
        conn.execute("PRAGMA query_only = ON")
        # M06 (B): the report names its version and the protection rule it applied.
        report = {"report_version": REPORT_VERSION, "protected_exclusion": PROTECTED_CONTENT_VERSION,
                  **audit(conn)}
    finally:
        conn.close()
    print(to_markdown(report))
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        stem = os.path.join(args.out, "duplicate_comparisons_" +
                            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        with open(stem + ".json", "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, default=str)
        with open(stem + ".md", "w", encoding="utf-8") as handle:
            handle.write(to_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
