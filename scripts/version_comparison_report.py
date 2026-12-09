"""
scripts/version_comparison_report.py
---------------------------------------
Side-by-side comparison of the coexisting methodology versions (Mission M04,
Phase 4, P1). NOTHING IS PROMOTED: the report only states, per version pair,
how much was stored under each and where they agree, so an owner decision
(OG-1, D-* items) can be made on evidence.

WHAT IT COMPARES (stored side by side, so computable here)
  * outcome method v1 vs v2              (outcome_measurements.method_version)
  * attribution v1 vs attribution-v2     (error_attributions.method_version)
  * memory v1 vs memory-v2               (trading_experiences / trading_experiences_v2)
  * corroboration v1 vs corroboration-v2 (canonical_events / canonical_event_corroboration)
  * labels v1 vs pit-session-v1          (research_labels / pit_event_labels; d1, d5 only)
  * feature-inputs-v1 vs feature-inputs-v2 (research_features / research_features_inputs_v2)
  * signal-identity v1 vs v2             (signals.identity_version)
  * evaluation-contract v1 vs v2         (model_evaluations.evaluation_contract_version)
  * model identity pre-policy vs -fp2    (trained_models.model_version; M07 4B)
  * window reuse exact-key-v1 vs window-overlap-v1 (recomputed from the usage log)
  * memory "unexpected": v1 whole-history band vs the memory-v3 as-of band (recomputed)

and lists the versions that are LIBRARY-ONLY (nothing stored beside v1): they
are "not computable here" -- comparing them means re-running a stage under the
version on a copy, which this report never does.

PROTECTED DATA. The D20 study is never read: windows/horizons d20, 20d, 60d
and the predictor `market.return_60d` are excluded in the SQL itself, and no
experiment, ledger or capture table is touched.

SAFETY. `--db` is required; the file is opened through the M02 guard with
`apply=False, scratch=True`: it is read once into an IN-MEMORY copy, and that
copy is put in `PRAGMA query_only` -- no statement here writes, not even to
memory (the recomputations use pure helpers). The file is byte-identical
afterwards. JSON + Markdown go to
`--out`. Exit 0 = report produced, 1 = could not be produced, 2 = refused.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.data_access.connection import open_pipeline_db  # noqa: E402
from src.safety.protected_paths import add_db_arguments, allow_from_args  # noqa: E402
from src.safety.protected_content import PROTECTED_CONTENT_VERSION, exclusion_predicate  # noqa: E402

#: M05 (P4): v2 = v1 plus the shared protected-content exclusion (rows derived
#: from d20/d60 models, signals by horizon, protected experiments' window use,
#: evaluations of d20/d60 models), applied in the SQL of every section.
#: M06 (B, O-M05-11b): v3 = v2 under protection rule v2 (`excluded.rule` =
#: protected-content-exclusion-v2). Derived rows stay ordinary (O-M05-10a).
#: M08 (A3, owner decision O-M07-4): v4 = v3 plus the M07 `model_identity` section
#: (trained models by model and feature-set version, pre-policy vs feature-policy-v2).
#: No v3 field changed meaning; the bump marks the added section.
REPORT_VERSION = "version-comparison-v4"
#: Never read (D20 study, protected): windows/horizons and the predictor.
EXCLUDED_WINDOWS = ("d20", "20d", "60d", "d60")
EXCLUDED_FEATURES = ("market.return_60d",)
LABEL_WINDOWS = ("d1", "d5")
#: Library-only versions: nothing is stored beside v1, so no comparison here.
NOT_COMPUTABLE_HERE = {
    "denial-markers-v2": "in-memory only; fuse_events.py --denial-markers on a copy (refused with --apply)",
    "cluster-v1": "needs migrate_news_to_canonical.py --duplicate-rule cluster-v1 on a copy",
    "url-normalization-v2": "needs a collection run with NewsCleaner(url_normalization=...)",
    "taxonomy-v2": "needs the event extraction re-run with classify_v2 (OG-1)",
    "resolver-context-v2": "needs mention extraction re-run with EntityResolver(context_matching=...)",
    "roles-title-position-v1": "needs the event extraction re-run with title_mention_roles",
    "entity-links-v2": "a per-cutoff reader (links_known_at); needs a cutoff-by-cutoff run",
    "source-tiers-v2": "a lookup table; needs the scoring re-run with get_source_tier_v2",
    "valuation-v2": "needs a backtest run with valuation_version=valuation-v2",
    "research-sources-v1": "needs build_event_studies.py --price-sources research-sources-v1 on a copy",
}


def _tables(conn: sqlite3.Connection) -> set:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _keep(conn: sqlite3.Connection, table: str, alias: str = "") -> str:
    """M05: the protected-content exclusion for `table` (a predicate; never reads the rows it excludes)."""
    return exclusion_predicate(table, lambda name: _columns(conn, name), alias=alias)


def _absent(*names: str) -> Dict[str, Any]:
    return {"status": "absent", "missing": list(names)}


def _excluded_sql(column: str) -> str:
    return f"COALESCE({column}, '') NOT IN ({', '.join(repr(w) for w in EXCLUDED_WINDOWS)})"


def _pair(conn: sqlite3.Connection, sql_a: str, sql_b: str, params: Tuple = ()) -> Dict[str, Any]:
    """Agreement between two {key: value} mappings."""
    a = {tuple(r[:-1]): r[-1] for r in conn.execute(sql_a, params)}
    b = {tuple(r[:-1]): r[-1] for r in conn.execute(sql_b, params)}
    shared = set(a) & set(b)
    agree = sum(1 for key in shared if a[key] == b[key])
    return {"left": len(a), "right": len(b), "shared": len(shared), "agree": agree,
            "disagree": len(shared) - agree, "only_left": len(set(a) - set(b)), "only_right": len(set(b) - set(a))}


# ---------------------------------------------------------------- comparisons

def outcomes(conn) -> Dict[str, Any]:
    if "outcome_measurements" not in _tables(conn):
        return _absent("outcome_measurements")
    keep = _keep(conn, "outcome_measurements")
    by_version = dict(conn.execute(f"SELECT method_version, COUNT(*) FROM outcome_measurements "
                                   f"WHERE {_excluded_sql('horizon')} AND {keep} GROUP BY 1"))
    base = ("SELECT subject_kind, subject_id, horizon, direction_result FROM outcome_measurements "
            f"WHERE method_version = '{{v}}' AND status = 'available' AND {_excluded_sql('horizon')} "
            f"AND {keep.replace('{', '{{').replace('}', '}}')}")
    agreement = _pair(conn, base.format(v="v1"), base.format(v="v2"))
    return {"status": "ok", "rows_by_version": by_version, "direction_result_v1_vs_v2": agreement}


def attribution(conn) -> Dict[str, Any]:
    if "error_attributions" not in _tables(conn):
        return _absent("error_attributions")
    keep = _keep(conn, "error_attributions")
    by_version = dict(conn.execute(f"SELECT method_version, COUNT(*) FROM error_attributions "
                                   f"WHERE role = 'primary' AND {_excluded_sql('horizon')} AND {keep} GROUP BY 1"))
    base = ("SELECT subject_kind, subject_id, horizon, error_type FROM error_attributions "
            f"WHERE role = 'primary' AND method_version = '{{v}}' AND {_excluded_sql('horizon')} "
            f"AND {keep.replace('{', '{{').replace('}', '}}')}")
    return {"status": "ok", "primaries_by_version": by_version,
            "error_type_v1_vs_v2": _pair(conn, base.format(v="v1"), base.format(v="attribution-v2"))}


def memory(conn) -> Dict[str, Any]:
    tables = _tables(conn)
    if "trading_experiences" not in tables:
        return _absent("trading_experiences")
    keep_v1 = _keep(conn, "trading_experiences")
    out: Dict[str, Any] = {"status": "ok", "v1_rows": conn.execute(
        f"SELECT COUNT(*) FROM trading_experiences WHERE {_excluded_sql('horizon')} AND {keep_v1}").fetchone()[0]}
    if "trading_experiences_v2" not in tables:
        out["memory-v2"] = "not stored (build_memory.py --memory-version memory-v2 never ran)"
        return out
    keep_v2 = _keep(conn, "trading_experiences_v2")
    out["rows_by_version"] = dict(conn.execute(f"SELECT memory_version, COUNT(*) FROM trading_experiences_v2 "
                                               f"WHERE {_excluded_sql('horizon')} AND {keep_v2} GROUP BY 1"))

    def select(table: str, version: str = "") -> str:
        return (f"SELECT subject_kind, subject_id, horizon, experience_class FROM {table} "
                f"WHERE {_excluded_sql('horizon')} AND {_keep(conn, table)}{version}")
    out["experience_class_v1_vs_v2"] = _pair(conn, select("trading_experiences"),
                                             select("trading_experiences_v2", " AND memory_version = 'memory-v2'"))
    out["experience_class_v2_vs_v3"] = _pair(conn, select("trading_experiences_v2",
                                                          " AND memory_version = 'memory-v2'"),
                                             select("trading_experiences_v2", " AND memory_version = 'memory-v3'"))
    return out


def corroboration(conn) -> Dict[str, Any]:
    tables = _tables(conn)
    if "canonical_events" not in tables or "canonical_event_corroboration" not in tables:
        return _absent(*[t for t in ("canonical_events", "canonical_event_corroboration") if t not in tables])
    return {"status": "ok", "state_v1_vs_v2": _pair(
        conn, "SELECT canonical_event_id, corroboration_state FROM canonical_events",
        "SELECT canonical_event_id, corroboration_state FROM canonical_event_corroboration "
        "WHERE derivation_version = 'corroboration-v2'")}


def labels(conn) -> Dict[str, Any]:
    tables = _tables(conn)
    if "research_labels" not in tables or "pit_event_labels" not in tables:
        return _absent(*[t for t in ("research_labels", "pit_event_labels") if t not in tables])
    out: Dict[str, Any] = {"status": "ok", "windows": list(LABEL_WINDOWS), "by_window": {}}
    for window in LABEL_WINDOWS:
        legacy = {r[0]: r[1] for r in conn.execute(
            "SELECT observation_id, value_json FROM research_labels WHERE name = ?",
            (f"{window}.abnormal_return",))}
        pit = {r[0]: r[1] for r in conn.execute(
            "SELECT observation_id, abnormal_return FROM pit_event_labels WHERE window_name = ? "
            "AND label_definition = 'pit-session-v1' AND status = 'resolved' AND abnormal_return IS NOT NULL",
            (window,))}
        shared = [o for o in legacy if o in pit]
        signs = 0
        for observation_id in shared:
            try:
                value = float(json.loads(legacy[observation_id]))
            except (TypeError, ValueError):
                continue
            signs += (value > 0) == (pit[observation_id] > 0)
        out["by_window"][window] = {"v1": len(legacy), "pit_session_v1_resolved": len(pit),
                                    "shared": len(shared), "same_sign": signs}
    return out


def feature_inputs(conn) -> Dict[str, Any]:
    tables = _tables(conn)
    if "research_features" not in tables:
        return _absent("research_features")
    if "research_features_inputs_v2" not in tables:
        return {"status": "ok", "feature-inputs-v2": "not stored (compute_features.py --feature-inputs "
                                                    "feature-inputs-v2 never ran)"}
    excluded = ", ".join(repr(f) for f in EXCLUDED_FEATURES)
    base = (f"SELECT observation_id, qualified_name, value_json FROM {{t}} "
            f"WHERE qualified_name NOT IN ({excluded})")
    return {"status": "ok", "value_v1_vs_v2": _pair(conn, base.format(t="research_features"),
                                                     base.format(t="research_features_inputs_v2"))}


def signal_identity(conn) -> Dict[str, Any]:
    if "signals" not in _tables(conn):
        return _absent("signals")
    keep = _keep(conn, "signals")
    if "identity_version" not in _columns(conn, "signals"):
        return {"status": "ok", "by_identity_version": {"signal-identity-v1 (column absent)": conn.execute(
            f"SELECT COUNT(*) FROM signals WHERE {keep}").fetchone()[0]}}
    return {"status": "ok", "by_identity_version": dict(conn.execute(
        f"SELECT COALESCE(identity_version, 'signal-identity-v1'), COUNT(*) FROM signals WHERE {keep} GROUP BY 1"))}


def evaluation_contract(conn) -> Dict[str, Any]:
    if "model_evaluations" not in _tables(conn):
        return _absent("model_evaluations")
    keep = _keep(conn, "model_evaluations")
    if "evaluation_contract_version" not in _columns(conn, "model_evaluations"):
        return {"status": "ok", "by_contract": {"evaluation-contract-v1 (column absent)": conn.execute(
            f"SELECT COUNT(*) FROM model_evaluations WHERE {keep}").fetchone()[0]}}
    return {"status": "ok", "by_contract": dict(conn.execute(
        "SELECT COALESCE(evaluation_contract_version, 'evaluation-contract-v1'), COUNT(*) "
        f"FROM model_evaluations WHERE {keep} GROUP BY 1"))}


def model_identity(conn) -> Dict[str, Any]:
    """
    M07 (4B, owner decision O-M06-13): trained models by identity version. Models
    trained under feature-policy-v2 carry the "-fp2" identity suffix and are never
    grouped with pre-policy models. Counts only; no feature list or parameter is read.
    An additive section: no existing section changes, so the report version is unchanged.
    """
    if "trained_models" not in _tables(conn):
        return _absent("trained_models")
    columns = _columns(conn, "trained_models")
    if not {"model_version", "feature_set_version"} <= columns:
        return _absent("trained_models.model_version", "trained_models.feature_set_version")
    from src.modeling.dataset import FEATURE_POLICY_IDENTITY_SUFFIX
    keep = _keep(conn, "trained_models")
    rows = conn.execute(
        "SELECT COALESCE(model_version, 'v1'), COALESCE(feature_set_version, ''), COUNT(*) FROM trained_models "
        f"WHERE COALESCE(label_name, '') NOT LIKE 'd20.%' AND COALESCE(label_name, '') NOT LIKE 'd60.%' AND {keep} "
        "GROUP BY 1, 2 ORDER BY 1, 2").fetchall()
    return {"status": "ok", "by_identity": [
        {"model_version": version, "feature_set_version": feature_set_version, "models": count,
         "feature_policy": ("feature-policy-v2" if str(version).endswith(FEATURE_POLICY_IDENTITY_SUFFIX)
                            else "pre-policy")}
        for version, feature_set_version, count in rows]}


def window_reuse(conn) -> Dict[str, Any]:
    if "autoresearch_window_usage" not in _tables(conn):
        return _absent("autoresearch_window_usage")
    from src.autoresearch import governance
    recorded = [r[0] for r in conn.execute(                              # M05: protected experiments excluded
        f"SELECT window_key FROM autoresearch_window_usage WHERE {_keep(conn, 'autoresearch_window_usage')}")]
    rows = []
    for key in sorted(set(recorded), key=str):
        start, _, end = (key or "").partition("..")
        rows.append({"window": key,
                     governance.WINDOW_USE_EXACT_KEY_V1: governance.count_window_uses(
                         recorded, start, end, method=governance.WINDOW_USE_EXACT_KEY_V1),
                     governance.WINDOW_USE_OVERLAP_V1: governance.count_window_uses(
                         recorded, start, end, method=governance.WINDOW_USE_OVERLAP_V1)})
    return {"status": "ok", "windows": rows,
            "windows_whose_count_rises": sum(1 for r in rows if r[governance.WINDOW_USE_OVERLAP_V1]
                                             > r[governance.WINDOW_USE_EXACT_KEY_V1])}


def unexpectedness(conn) -> Dict[str, Any]:
    if "outcome_measurements" not in _tables(conn):
        return _absent("outcome_measurements")
    from src.domain.memory_models import MIN_PATTERN_SAMPLE
    from src.memory.experience import expanding_unexpectedness, load_outcomes, load_unexpectedness
    rows = load_outcomes(conn, exclude_horizons=EXCLUDED_WINDOWS,            # excluded in the SQL
                         exclude_sql=_keep(conn, "outcome_measurements"))   # M05: d20/d60-model subjects too
    bands = load_unexpectedness(conn, exclude_horizons=EXCLUDED_WINDOWS)
    as_of = expanding_unexpectedness(rows, minimum=MIN_PATTERN_SAMPLE)
    changed = same = undecided = 0
    for o in rows:
        key = (o["subject_kind"], o["subject_id"], o["horizon"])
        band = bands.get((o["subject_kind"], o["horizon"]))
        v1 = None
        if band and o.get("simple_return") is not None:
            low, high, sample = band
            if low is not None and high is not None and sample >= MIN_PATTERN_SAMPLE:
                v1 = not (low <= o["simple_return"] <= high)
        v2 = as_of.get(key)
        if v1 is None or v2 is None:
            undecided += 1
        elif v1 == v2:
            same += 1
        else:
            changed += 1
    return {"status": "ok", "outcomes": len(rows), "same_class": same, "changed_class": changed,
            "undecided_in_either": undecided}


SECTIONS: List[Tuple[str, str, Callable]] = [
    ("outcomes", "Outcome method v1 vs v2", outcomes),
    ("attribution", "Attribution v1 vs attribution-v2", attribution),
    ("memory", "Memory v1 vs memory-v2", memory),
    ("corroboration", "Corroboration v1 vs corroboration-v2", corroboration),
    ("labels", "Labels v1 vs pit-session-v1 (d1, d5)", labels),
    ("feature_inputs", "Feature inputs v1 vs feature-inputs-v2", feature_inputs),
    ("signal_identity", "Signal identity v1 vs v2", signal_identity),
    ("evaluation_contract", "Evaluation contract v1 vs v2", evaluation_contract),
    ("model_identity", "Model identity: pre-policy vs feature-policy-v2 (-fp2)", model_identity),
    ("window_reuse", "Window reuse exact-key-v1 vs window-overlap-v1", window_reuse),
    ("unexpectedness", "Memory 'unexpected': v1 band vs memory-v3 as-of band", unexpectedness),
]


def build_report(conn: sqlite3.Connection) -> Dict[str, Any]:
    report: Dict[str, Any] = {"report_version": REPORT_VERSION,
                              "generated_at": datetime.now(timezone.utc).isoformat(),
                              "excluded": {"windows": list(EXCLUDED_WINDOWS), "features": list(EXCLUDED_FEATURES),
                                           "rule": PROTECTED_CONTENT_VERSION},
                              "sections": {}, "not_computable_here": NOT_COMPUTABLE_HERE}
    for key, _title, function in SECTIONS:
        try:
            report["sections"][key] = function(conn)
        except sqlite3.Error as error:
            report["sections"][key] = {"status": "error", "error": str(error)[:300]}
    return report


def to_markdown(report: Dict[str, Any]) -> str:
    lines = [f"# Version comparison ({report['report_version']})", "",
             "Report only: nothing is promoted. D20 windows/horizons and `market.return_60d` are never read.", ""]
    for key, title, _function in SECTIONS:
        lines.append(f"## {title}")
        lines.append("```json")
        lines.append(json.dumps(report["sections"].get(key), indent=2, default=str, sort_keys=True))
        lines.append("```")
        lines.append("")
    lines.append("## Not computable here (library-only versions)")
    lines += [f"- `{name}`: {reason}" for name, reason in sorted(report["not_computable_here"].items())]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Side-by-side comparison of coexisting versions (M04, P1).")
    add_db_arguments(parser, help_text="database to read (required; read into an in-memory copy)")
    parser.add_argument("--out", required=True, help="directory for version_comparison_<UTC>.json and .md")
    args = parser.parse_args(argv)
    conn = open_pipeline_db(args.db, apply=False, allow_protected=allow_from_args(args), scratch=True)
    try:
        # Read only, even on the in-memory copy: no query here writes anything.
        conn.execute("PRAGMA query_only = ON")
        report = build_report(conn)
    finally:
        conn.close()
    os.makedirs(args.out, exist_ok=True)
    stem = os.path.join(args.out, "version_comparison_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    with open(stem + ".json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, default=str, allow_nan=False)
    with open(stem + ".md", "w", encoding="utf-8") as handle:
        handle.write(to_markdown(report))
    print(to_markdown(report))
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M09 A9.5 (F11): printed output only
    with public_stage_output():
        sys.exit(main())
