"""
src/signals/provenance.py
-----------------------------
Signal provenance (Mission M04, Phase 4, P2).

WHAT IT RECORDS
---------------
When a signal is first written, `record_provenance` appends to
`signal_provenance` -- IN THE SAME TRANSACTION as the signal row, so a signal
never exists without its lineage and a rolled-back signal leaves none:

  * one SIGNAL-LEVEL row (`prediction_id = ''`): instrument, direction,
    status at creation, strategy id/version/configuration version, the
    validation configuration version and the identity version
    (signal-identity-v2, QB-105), and the information cutoff;
  * one row per CONTRIBUTING PREDICTION: the prediction (value, observation,
    cutoff, feature set version, prediction time), the model's status and
    the selection policy AT PREDICTION TIME (QB-111), and the trained model
    (qualified id, family, label name and label DEFINITION version, training
    window, evaluation contract version).

APPEND-ONLY. Rows are `INSERT OR IGNORE`: the first record of a signal is
kept; a later re-save (a status change) never rewrites what was known when
the signal was made. Nothing here is ever updated or deleted.

`explain_signal(conn, signal_id)` reads it back, with the lifecycle log
(`signal_status_transitions`). A signal written before M04 has no
provenance rows and is reported as "provenance not recorded (pre-M04)" --
never reconstructed from today's tables, which could have moved since.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

PROVENANCE_VERSION = "signal-provenance-v1"
PRE_M04 = "provenance not recorded (pre-M04)"
#: The signal-level row's prediction_id; a contribution can never carry it.
SIGNAL_LEVEL = ""

COLUMNS = (
    "signal_id", "prediction_id", "recorded_at", "provenance_version",
    "instrument_id", "direction", "status_at_creation", "strategy_id", "strategy_version",
    "configuration_version", "validation_config_version", "identity_version", "information_cutoff",
    "trained_model_id", "model_qualified_id", "predicted_value", "observation_id",
    "prediction_cutoff", "feature_set_version", "predicted_at", "model_status_at_prediction",
    "selection_policy", "model_family", "label_name", "label_version", "train_start", "train_end",
    "evaluation_contract_version",
)


def _iso(value) -> Optional[str]:
    return value.isoformat() if isinstance(value, datetime) else value


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def has_table(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='signal_provenance'"
                        ).fetchone() is not None


def _prediction_lineage(conn: sqlite3.Connection, prediction_id: str) -> Dict[str, Any]:
    """The prediction and its model as stored NOW, at the signal's write time."""
    out: Dict[str, Any] = {}
    predictions = _columns(conn, "predictions")
    if prediction_id and predictions:
        wanted = [c for c in ("observation_id", "information_cutoff", "feature_set_version", "predicted_at",
                              "model_status", "selection_policy", "trained_model_id") if c in predictions]
        row = conn.execute(f"SELECT {', '.join(wanted)} FROM predictions WHERE prediction_id = ?",
                           (prediction_id,)).fetchone()
        if row:
            values = dict(zip(wanted, row))
            out.update(observation_id=values.get("observation_id"),
                       prediction_cutoff=values.get("information_cutoff"),
                       feature_set_version=values.get("feature_set_version"),
                       predicted_at=values.get("predicted_at"),
                       model_status_at_prediction=values.get("model_status"),
                       selection_policy=values.get("selection_policy"),
                       trained_model_id=values.get("trained_model_id"))
    models = _columns(conn, "trained_models")
    model_id = out.get("trained_model_id")
    if model_id and models:
        wanted = [c for c in ("family", "label_name", "label_version", "train_start", "train_end",
                              "evaluation_contract_version") if c in models]
        row = conn.execute(f"SELECT {', '.join(wanted)} FROM trained_models WHERE trained_model_id = ?",
                           (model_id,)).fetchone()
        if row:
            values = dict(zip(wanted, row))
            out.update(model_family=values.get("family"), label_name=values.get("label_name"),
                       label_version=values.get("label_version"), train_start=values.get("train_start"),
                       train_end=values.get("train_end"),
                       evaluation_contract_version=values.get("evaluation_contract_version"))
    return out


def record_provenance(conn: sqlite3.Connection, signal, recorded_at: Optional[datetime] = None) -> int:
    """
    Append the provenance of `signal` (no commit: the caller's transaction).
    Returns the number of rows inserted (0 when already recorded or when the
    database has no `signal_provenance` table).
    """
    if not has_table(conn):
        return 0
    p = signal.provenance
    stamp = (recorded_at or signal.created_at or datetime.now(timezone.utc))
    base = {
        "signal_id": signal.signal_id, "recorded_at": _iso(stamp), "provenance_version": PROVENANCE_VERSION,
        "instrument_id": signal.instrument_id,
        "direction": getattr(signal.direction, "value", signal.direction),
        "status_at_creation": getattr(signal.status, "value", signal.status),
        "strategy_id": p.strategy_id, "strategy_version": p.strategy_version,
        "configuration_version": p.configuration_version,
        "validation_config_version": getattr(p, "validation_config_version", None),
        "identity_version": getattr(p, "identity_version", None),
        "information_cutoff": _iso(p.source_information_cutoff),
    }
    rows = [dict(base, prediction_id=SIGNAL_LEVEL)]
    for index, contribution in enumerate(signal.contributions):
        # A contribution without a prediction id is still recorded, under a
        # positional key that cannot collide with the signal-level row.
        row = dict(base, prediction_id=contribution.prediction_id or f"(no prediction id #{index})",
                   trained_model_id=contribution.trained_model_id,
                   model_qualified_id=contribution.model_qualified_id,
                   predicted_value=contribution.predicted_value)
        lineage = _prediction_lineage(conn, contribution.prediction_id)
        lineage["trained_model_id"] = lineage.get("trained_model_id") or contribution.trained_model_id
        row.update({k: v for k, v in lineage.items() if v is not None})
        rows.append(row)
    before = conn.total_changes
    conn.executemany(
        f"INSERT OR IGNORE INTO signal_provenance ({', '.join(COLUMNS)}) VALUES ({','.join('?' * len(COLUMNS))})",
        [tuple(row.get(column) for column in COLUMNS) for row in rows])
    return conn.total_changes - before


def explain_signal(conn: sqlite3.Connection, signal_id: str) -> Dict[str, Any]:
    """What produced `signal_id`, as recorded when it was made. Read only."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "signals" not in tables:
        return {"signal_id": signal_id, "found": False, "provenance": "no signals table"}
    signal = conn.execute(
        "SELECT signal_id, instrument_id, direction, status, strategy_id, strategy_version, "
        "configuration_version, source_information_cutoff, created_at, superseded_by "
        "FROM signals WHERE signal_id = ?", (signal_id,)).fetchone()
    if signal is None:
        return {"signal_id": signal_id, "found": False, "provenance": "no such signal"}
    keys = ("signal_id", "instrument_id", "direction", "status", "strategy_id", "strategy_version",
            "configuration_version", "information_cutoff", "created_at", "superseded_by")
    out: Dict[str, Any] = {"found": True, "signal": dict(zip(keys, signal))}
    rows: List[Dict[str, Any]] = []
    if "signal_provenance" in tables:
        rows = [dict(zip(COLUMNS, r)) for r in conn.execute(
            f"SELECT {', '.join(COLUMNS)} FROM signal_provenance WHERE signal_id = ? ORDER BY prediction_id",
            (signal_id,))]
    if not rows:
        out["provenance"] = PRE_M04
        out["contributions"] = []
    else:
        level = next((r for r in rows if r["prediction_id"] == ""), rows[0])
        out["provenance"] = level["provenance_version"]
        out["recorded"] = {k: level[k] for k in ("recorded_at", "status_at_creation", "strategy_id",
                                                 "strategy_version", "configuration_version",
                                                 "validation_config_version", "identity_version",
                                                 "information_cutoff")}
        out["contributions"] = [{k: r[k] for k in COLUMNS[13:]} | {"prediction_id": r["prediction_id"]}
                                for r in rows if r["prediction_id"] != ""]
    out["status_history"] = ([{"sequence": r[0], "from": r[1], "to": r[2], "at": r[3], "reason": r[4]}
                              for r in conn.execute(
                                  "SELECT sequence, from_status, to_status, at, reason FROM "
                                  "signal_status_transitions WHERE signal_id = ? ORDER BY sequence",
                                  (signal_id,))]
                             if "signal_status_transitions" in tables else [])
    return out


def format_explanation(explanation: Dict[str, Any]) -> str:
    """Plain text for the CLI."""
    if not explanation.get("found"):
        return f"Signal {explanation['signal_id']}: {explanation['provenance']}."
    s = explanation["signal"]
    lines = [f"Signal {s['signal_id']}", f"  instrument {s['instrument_id']}  direction {s['direction']}  "
             f"status now {s['status']}", f"  strategy {s['strategy_id']} {s['strategy_version']} "
             f"(configuration {s['configuration_version']})", f"  information cutoff {s['information_cutoff']}",
             f"  provenance: {explanation['provenance']}"]
    recorded = explanation.get("recorded")
    if recorded:
        lines.append(f"  recorded {recorded['recorded_at']}: status {recorded['status_at_creation']}, "
                     f"validation config {recorded['validation_config_version']}, "
                     f"identity {recorded['identity_version']}")
    for c in explanation.get("contributions", []):
        lines.append(f"  prediction {c['prediction_id']} = {c['predicted_value']} by {c['model_qualified_id']} "
                     f"({c['model_family']}; label {c['label_name']} {c['label_version']}; "
                     f"contract {c['evaluation_contract_version'] or 'evaluation-contract-v1'})")
        lines.append(f"    model status at prediction {c['model_status_at_prediction'] or 'not recorded'}, "
                     f"policy {c['selection_policy'] or 'not recorded'}; observation {c['observation_id']} "
                     f"cutoff {c['prediction_cutoff']}; trained on {c['train_start']} .. {c['train_end']}")
    for h in explanation.get("status_history", []):
        lines.append(f"  [{h['sequence']}] {h['from'] or '-'} -> {h['to']} at {h['at']} ({h['reason']})")
    return "\n".join(lines)


def as_json(explanation: Dict[str, Any]) -> str:
    return json.dumps(explanation, indent=2, default=str, allow_nan=False)
