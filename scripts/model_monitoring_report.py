"""
scripts/model_monitoring_report.py
-------------------------------------
READ-ONLY calibration and drift report for the models that score
(Mission M04, QB-097: "calibration and drift monitoring have no scheduled
caller").

For each of the most recently trained models that have scored observations
AFTER their training window (at most `MAX_MODELS`), it reports:

  * FEATURE DRIFT -- `ModelingEngine.detect_drift` (spec 44/45): the mean of
    each model feature on the observations the model scored after training,
    against the same feature on the training-window observations. A relative
    shift above `DriftReport.DRIFT_THRESHOLD` is flagged.
  * PERFORMANCE AFTER TRAINING -- on scored observations whose label has
    since resolved (legacy `research_labels`, the model's label name): sample
    size, directional accuracy and MAE, next to the same metrics of the
    model's stored evaluation. For a model that emits class probabilities:
    the Brier score and the expected calibration error
    (`src/modeling/calibration.py`).

A probabilistic model (P(up)) is scored at ITS decision threshold
(`algorithms.decision_threshold`), never at the regression threshold, and gets
no MAE. Below `MIN_SAMPLE` resolved rows nothing is claimed ("insufficient
sample").

PROTECTED DATA. The D20 study is never read: models whose label is a d20
label are skipped, and the predictor `market.return_60d` is excluded in the
SQL itself.
A point-in-time model (`label_version` pit-session-v1) has its labels in
`pit_event_labels`; this first version reports its drift only and says so.

SAFETY. `--db` is required and opened through the M02 guard read-only
(`open_pipeline_db(..., apply=False)`: `mode=ro`) with `PRAGMA query_only`.
Nothing is written to the database; two files (JSON + Markdown) go to `--out`.

M09 A9.5 (O-M08-6 (c), F11): `--out` is uploaded as a run artifact of a public
repository, and the Markdown is printed to the public step log. Both hold the
COUNTS-ONLY view `model-monitoring-public-v1` by default (`public_report`,
checked by `src/safety/public_report.py`): model identity, status and counts;
no accuracy, MAE, Brier or calibration figure, no feature name, no drift value,
no training window. The full report is written only with `--owner-detail`, on a
developer machine (refused on a GitHub runner).
Report only: no threshold fails the run (exit 0), 1 = the report could not be
produced, 2 = the guard refused.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import statistics
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.data_access.connection import open_pipeline_db  # noqa: E402
from src.domain.model_models import DriftReport, ModelEvaluation  # noqa: E402
from src.modeling import calibration  # noqa: E402
from src.modeling.engine import ModelingEngine  # noqa: E402
from src.safety.protected_content import (  # noqa: E402
    PROTECTED_CONTENT_VERSION, PROTECTED_PREDICTORS, exclusion_predicate, sqlite_columns_of,
)
from src.safety.protected_paths import add_db_arguments, allow_from_args  # noqa: E402
from src.safety import public_exposure as pe  # noqa: E402
from src.safety import public_report as pr  # noqa: E402  (M09 A9.5)

#: M06 (B, O-M05-11b): v2 = v1 with protection rule v2 (src/safety/protected_content.py)
#: ANDed into every SQL read, on top of v1's own exclusions (never weaker). Models whose
#: feature list holds the protected predictor stay ORDINARY (O-M05-10a); the predictor's
#: values are still never read.
REPORT_VERSION = "model-monitoring-v2"
#: Named constants (listed in the M04 OWNER_DECISIONS_TOUCHED.md).
MAX_MODELS = 5
MIN_SAMPLE = ModelEvaluation.MIN_EFFECTIVE_SAMPLE
PIT_LABEL_VERSION = "pit-session-v1"
#: Never read (D20 study, protected).
EXCLUDED_FEATURES = PROTECTED_PREDICTORS
EXCLUDED_LABEL_PREFIXES = ("d20.", "d60.")


def _tables(conn: sqlite3.Connection) -> set:
    return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _number(value_json: Optional[str]) -> Optional[float]:
    try:
        value = json.loads(value_json) if value_json is not None else None
    except (TypeError, ValueError):
        return None
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _features(conn: sqlite3.Connection, observation_ids: Sequence[str],
              names: Sequence[str]) -> Dict[str, List[float]]:
    out: Dict[str, List[float]] = {name: [] for name in names}
    wanted = set(names)
    ids = list(observation_ids)
    excluded = ",".join("?" * len(EXCLUDED_FEATURES))
    keep = exclusion_predicate("research_features", sqlite_columns_of(conn))     # M06: rule v2
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        for name, value_json in conn.execute(
                f"SELECT qualified_name, value_json FROM research_features "
                f"WHERE observation_id IN ({','.join('?' * len(chunk))}) "
                f"AND qualified_name NOT IN ({excluded}) AND {keep}", [*chunk, *EXCLUDED_FEATURES]):
            if name in wanted:
                value = _number(value_json)
                if value is not None:
                    out[name].append(value)
    return out


def _models(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    keep = exclusion_predicate("trained_models", sqlite_columns_of(conn), alias="m")   # M06: rule v2
    rows = conn.execute(f"""
        SELECT m.trained_model_id, m.model_qualified_id, m.label_name, COALESCE(m.label_version, 'v1'),
               m.status, m.feature_names_json, m.train_start, m.train_end, m.trained_at, m.parameters_json
        FROM trained_models m
        WHERE m.train_end IS NOT NULL AND COALESCE(m.label_name, '') NOT LIKE 'd20.%'
          AND COALESCE(m.label_name, '') NOT LIKE 'd60.%' AND {keep} AND EXISTS (
            SELECT 1 FROM predictions p WHERE p.trained_model_id = m.trained_model_id
              AND p.information_cutoff > m.train_end)
        ORDER BY m.trained_at DESC, m.trained_model_id LIMIT ?
    """, (MAX_MODELS,)).fetchall()
    keys = ("trained_model_id", "qualified_id", "label_name", "label_version", "status",
            "feature_names_json", "train_start", "train_end", "trained_at", "parameters_json")
    return [dict(zip(keys, row)) for row in rows]


def _stored_metrics(conn: sqlite3.Connection, trained_model_id: str) -> Dict[str, Any]:
    row = conn.execute("SELECT metrics_json FROM model_evaluations WHERE trained_model_id = ? "
                       "ORDER BY evaluated_at DESC LIMIT 1", (trained_model_id,)).fetchone()
    try:
        return json.loads(row[0]) if row and row[0] else {}
    except (TypeError, ValueError):
        return {}


def monitor_model(conn: sqlite3.Connection, model: Dict[str, Any]) -> Dict[str, Any]:
    names = [n for n in json.loads(model["feature_names_json"] or "[]") if n not in EXCLUDED_FEATURES]
    training = [r[0] for r in conn.execute(
        "SELECT observation_id FROM research_observations WHERE information_cutoff >= ? "
        "AND information_cutoff <= ?", (model["train_start"], model["train_end"]))]
    keep_p = exclusion_predicate("predictions", sqlite_columns_of(conn), alias="p")   # M06: rule v2
    scored = conn.execute(f"""
        SELECT p.observation_id, p.predicted_value, p.class_probabilities_json
        FROM predictions p
        WHERE p.trained_model_id = ? AND p.information_cutoff > ? AND COALESCE(p.is_abstention, 0) = 0
          AND {keep_p}
        ORDER BY p.information_cutoff, p.observation_id
    """, (model["trained_model_id"], model["train_end"])).fetchall()
    report: Dict[str, Any] = {
        "trained_model_id": model["trained_model_id"], "qualified_id": model["qualified_id"],
        "label": f"{model['label_name']} ({model['label_version']})", "status": model["status"],
        "train_window": f"{model['train_start']} .. {model['train_end']}",
        "training_observations": len(training), "scored_after_training": len(scored), "notes": [],
    }

    # ---- feature drift --------------------------------------------------
    drift = ModelingEngine().detect_drift(
        model["qualified_id"], _features(conn, training, names),
        _features(conn, [row[0] for row in scored], names))
    report["feature_drift"] = drift.feature_drift
    report["drifted_features"] = drift.drifted_features
    report["drift_threshold"] = DriftReport.DRIFT_THRESHOLD

    # ---- performance after the training window --------------------------
    if model["label_version"] == PIT_LABEL_VERSION:
        report["notes"].append("point-in-time labels: performance not monitored by "
                               f"{REPORT_VERSION} (drift only)")
        return report
    labels: Dict[str, float] = {}
    keep_l = exclusion_predicate("research_labels", sqlite_columns_of(conn))          # M06: rule v2
    ids = [row[0] for row in scored]
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        for observation_id, value_json in conn.execute(
                f"SELECT observation_id, value_json FROM research_labels WHERE name = ? AND {keep_l} "
                f"AND observation_id IN ({','.join('?' * len(chunk))})", [model["label_name"], *chunk]):
            value = _number(value_json)
            if value is not None:
                labels[observation_id] = value
    pairs = [(row[1], labels[row[0]], row[2]) for row in scored if row[0] in labels and row[1] is not None]
    report["resolved_after_training"] = len(pairs)
    if len(pairs) < MIN_SAMPLE:
        report["notes"].append(f"insufficient sample: {len(pairs)} resolved rows (< {MIN_SAMPLE}); "
                               "nothing is claimed")
        return report
    from src.modeling.algorithms import decision_threshold
    try:
        parameters = json.loads(model.get("parameters_json") or "{}") or {}
    except (TypeError, ValueError):
        parameters = {}
    threshold = decision_threshold(parameters)
    probabilistic = threshold != 0.0
    hits = sum(1 for predicted, actual, _ in pairs if (predicted > threshold) == (actual > 0))
    after = {"directional_accuracy": round(hits / len(pairs), 6), "decision_threshold": threshold}
    if not probabilistic:
        # MAE compares a predicted RETURN with the realised one; a probability is not a return.
        after["mae"] = round(statistics.fmean(abs(predicted - actual) for predicted, actual, _ in pairs), 8)
    probabilities = []
    for _, actual, probabilities_json in pairs:
        try:
            up = (json.loads(probabilities_json) or {}).get("up") if probabilities_json else None
        except (TypeError, ValueError):
            up = None
        probabilities.append(up)
    if any(p is not None for p in probabilities):
        outcomes = [actual for _, actual, _ in pairs]
        after["brier_score"] = calibration.brier_score(probabilities, outcomes)
        after["expected_calibration_error"] = calibration.expected_calibration_error(probabilities, outcomes)
    stored = _stored_metrics(conn, model["trained_model_id"])
    report["after_training"] = after
    report["stored_evaluation"] = {k: stored.get(k) for k in ("directional_accuracy", "mae") if k in stored}
    if "directional_accuracy" in stored and stored["directional_accuracy"] is not None:
        report["directional_accuracy_change"] = round(after["directional_accuracy"]
                                                      - float(stored["directional_accuracy"]), 6)
    return report


def build_report(conn: sqlite3.Connection) -> Dict[str, Any]:
    needed = {"trained_models", "predictions", "research_observations", "research_features",
              "research_labels"}
    missing = sorted(needed - _tables(conn))
    report: Dict[str, Any] = {"report_version": REPORT_VERSION, "protected_exclusion": PROTECTED_CONTENT_VERSION,
                              "generated_at": datetime.now(timezone.utc).isoformat(), "models": []}
    if missing:
        report["status"] = "absent"
        report["missing_tables"] = missing
        return report
    report["status"] = "ok"
    report["models"] = [monitor_model(conn, model) for model in _models(conn)]
    if not report["models"]:
        report["note"] = "no model has scored an observation after its training window"
    return report


# ----------------------------------------------------------------- public view

PUBLIC_VERSION = "model-monitoring-public-v1"
_MODEL_ID = re.compile(r"^[A-Za-z0-9._:@+\-]{1,120}$")


def _performance_scope(model: Dict[str, Any]) -> str:
    if "after_training" in model:
        return "monitored"
    if str(model.get("label", "")).endswith(f"({PIT_LABEL_VERSION})"):
        return "drift_only_point_in_time"
    return "insufficient_sample"


def _public_model(model: Dict[str, Any]) -> Dict[str, Any]:
    qid = model.get("qualified_id")
    return {"qualified_id": qid if isinstance(qid, str) and _MODEL_ID.match(qid) and not pe.never_hits(qid)
            else "(withheld)",
            "status": pr.code(model.get("status")),
            "training_observations": model.get("training_observations"),
            "scored_after_training": model.get("scored_after_training"),
            "resolved_after_training": model.get("resolved_after_training"),
            "features_monitored": len(model.get("feature_drift") or ()),
            "drifted_feature_count": len(model.get("drifted_features") or ()),
            "performance": _performance_scope(model)}


def public_report(report: Dict[str, Any]) -> Dict[str, Any]:
    """The counts-only view of `build_report`'s result (what `--out` and the log receive by default)."""
    view: Dict[str, Any] = {"report_version": report["report_version"], "public_version": PUBLIC_VERSION,
                            "public_rule": pr.PUBLIC_REPORT_VERSION,
                            "protected_exclusion": report["protected_exclusion"],
                            "generated_at": report["generated_at"], "status": report.get("status"),
                            "min_sample": MIN_SAMPLE, "drift_threshold": DriftReport.DRIFT_THRESHOLD,
                            "models": [_public_model(m) for m in report.get("models", [])]}
    if report.get("status") != "ok":
        view["missing_tables"] = list(report.get("missing_tables", []))
    if not view["models"] and report.get("status") == "ok":
        view["note"] = "no model has scored an observation after its training window"
    return view


def public_markdown(view: Dict[str, Any]) -> str:
    lines = [f"## Model monitoring ({view['report_version']}, report-only)", "",
             f"Public view {view['public_version']}: counts only. Accuracy and calibration figures, feature "
             "names and drift values are written only on a developer machine with --owner-detail.", ""]
    if view.get("status") != "ok":
        lines.append(f"Not available: missing tables {', '.join(view.get('missing_tables', []))}.")
        return "\n".join(lines) + "\n"
    if not view["models"]:
        lines.append(view.get("note", "no model"))
        return "\n".join(lines) + "\n"
    lines += ["| Model | Status | Training observations | Scored after training | Resolved | Features monitored "
              "| Drifted features | Performance |", "|---|---|---|---|---|---|---|---|"]
    for m in view["models"]:
        resolved = m["resolved_after_training"] if m["resolved_after_training"] is not None else "-"
        lines.append(f"| `{m['qualified_id']}` | {m['status']} | {m['training_observations']} | "
                     f"{m['scored_after_training']} | {resolved} | {m['features_monitored']} | "
                     f"{m['drifted_feature_count']} | {m['performance']} |")
    return "\n".join(lines) + "\n"


def to_markdown(report: Dict[str, Any]) -> str:
    lines = [f"## Model monitoring ({report['report_version']}, report-only)", ""]
    if report.get("status") != "ok":
        lines.append(f"Not available: missing tables {', '.join(report.get('missing_tables', []))}.")
        return "\n".join(lines) + "\n"
    if not report["models"]:
        lines.append(report.get("note", "no model"))
        return "\n".join(lines) + "\n"
    lines += ["| Model | Label | Scored after training | Resolved | Dir. acc. after (stored) | Drifted features |",
              "|---|---|---|---|---|---|"]
    for m in report["models"]:
        after = m.get("after_training", {})
        stored = m.get("stored_evaluation", {})
        accuracy = (f"{after['directional_accuracy']:.3f} ({stored.get('directional_accuracy')})"
                    if "directional_accuracy" in after else "-")
        drifted = ", ".join(m.get("drifted_features", [])[:5]) or "none"
        lines.append(f"| `{m['qualified_id']}` | {m['label']} | {m['scored_after_training']} | "
                     f"{m.get('resolved_after_training', '-')} | {accuracy} | {drifted} |")
    notes = [f"- `{m['qualified_id']}`: {note}" for m in report["models"] for note in m.get("notes", [])]
    if notes:
        lines += ["", *notes]
    return "\n".join(lines) + "\n"


def main(argv=None, env=None) -> int:
    parser = argparse.ArgumentParser(description="Read-only model calibration and drift report (M04, QB-097).")
    add_db_arguments(parser, help_text="database to read (required; opened read-only)")
    parser.add_argument("--out", required=True, help="directory for model_monitoring_<UTC>.json and .md")
    parser.add_argument("--owner-detail", action="store_true",
                        help="M09: write and print the FULL report (accuracy, calibration, feature names, drift) "
                             "instead of the public counts-only view. Developer machine only: refused on a "
                             "GitHub runner.")
    args = parser.parse_args(argv)
    if args.owner_detail:
        refusal = pr.refuse_owner_detail_on_runner(os.environ if env is None else env)
        if refusal:
            print(f"model monitoring report {refusal}", file=sys.stderr)
            return 2
    conn = open_pipeline_db(args.db, apply=False, allow_protected=allow_from_args(args))
    try:
        conn.execute("PRAGMA query_only = ON")
        report = build_report(conn)
    except sqlite3.Error as error:
        print(f"model monitoring report could not be produced: {error}")
        return 1
    finally:
        conn.close()
    # M09 A9.5 (O-M08-6 (c), F11): the files are a public run artifact and the printed text is the
    # public step log, so by default both get the counts-only view, checked first (fail closed).
    if args.owner_detail:
        content, markdown = report, to_markdown(report)
    else:
        content = public_report(report)
        markdown = public_markdown(content)
        problems = pr.public_report_problems(content, markdown)
        if problems:
            print(f"model monitoring report NOT written: the public view failed {pr.PUBLIC_REPORT_VERSION} "
                  f"({len(problems)} problem(s): {'; '.join(problems[:5])})")
            return 1
    os.makedirs(args.out, exist_ok=True)
    stem = os.path.join(args.out, "model_monitoring_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    with open(stem + ".json", "w", encoding="utf-8") as handle:
        json.dump(content, handle, indent=2, default=str, allow_nan=False)
    with open(stem + ".md", "w", encoding="utf-8") as handle:
        handle.write(markdown)
    print(markdown)
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        sys.exit(main())
