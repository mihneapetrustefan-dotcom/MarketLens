"""
src/data_access/walk_forward_schema.py
----------------------------------------------
Persistence of walk-forward validation runs: what was evaluated, on
which rows, with which exclusions, and what came of it.

WHY A RUN IS STORED WHOLE
-----------------------------
A result nobody can re-derive is an anecdote. Each run keeps:

    walk_forward_runs          configuration, versions, dataset digest,
                               pooled results, verdicts
    walk_forward_folds         each fold's windows, sizes, exclusions,
                               selected features, metrics -- INCLUDING
                               folds that were skipped, with the reason
    walk_forward_assignments   every row's role in every fold, and why it
                               was excluded when it was
    walk_forward_predictions   every out-of-sample prediction of every
                               model and baseline

`run_id` is derived from the dataset, the configuration and the versions,
so the same evaluation is the same run: re-running replaces its own rows
and cannot accumulate copies. A run that found NOTHING (no valid fold,
no qualified model) is stored exactly like one that found something --
negative results are results.

Fold predictions live here and NOT in `predictions`: they were made by
models fitted on earlier data for evaluation, are not claims about the
present, and must never become signals.

SAFE TO RUN REPEATEDLY: CREATE TABLE / INDEX IF NOT EXISTS only.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def initialize_walk_forward_schema(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS walk_forward_runs (
            run_id            TEXT PRIMARY KEY,
            created_at        TEXT NOT NULL,
            label_name        TEXT NOT NULL,
            label_version     TEXT NOT NULL,
            feature_policy    TEXT NOT NULL,
            dataset_digest    TEXT NOT NULL,
            rows              INTEGER NOT NULL,
            folds_planned     INTEGER NOT NULL,
            folds_valid       INTEGER NOT NULL,
            config_json       TEXT NOT NULL,
            versions_json     TEXT NOT NULL,
            models_json       TEXT NOT NULL,
            dataset_report_json TEXT NOT NULL,
            summary_json      TEXT NOT NULL,
            -- The model fitted for deployment from this run's specification,
            -- if one was fitted. Its evidence is this run, nothing else.
            trained_model_id  TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS walk_forward_folds (
            run_id         TEXT NOT NULL,
            fold           INTEGER NOT NULL,
            status         TEXT NOT NULL,      -- 'valid' | 'skipped'
            reason         TEXT NOT NULL DEFAULT '',
            train_start    TEXT,
            train_end      TEXT,
            test_start     TEXT,
            test_end       TEXT,
            n_train        INTEGER NOT NULL,
            n_test         INTEGER NOT NULL,
            train_clusters INTEGER NOT NULL,
            test_clusters  INTEGER NOT NULL,
            exclusions_json TEXT NOT NULL,
            features_json  TEXT NOT NULL,
            dropped_features_json TEXT NOT NULL,
            parameters_json TEXT NOT NULL,
            metrics_json   TEXT NOT NULL,
            PRIMARY KEY (run_id, fold)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS walk_forward_assignments (
            run_id         TEXT NOT NULL,
            fold           INTEGER NOT NULL,
            observation_id TEXT NOT NULL,
            role           TEXT NOT NULL,      -- 'train' | 'test' | 'excluded'
            reason         TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (run_id, fold, observation_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS walk_forward_predictions (
            run_id         TEXT NOT NULL,
            fold           INTEGER NOT NULL,
            observation_id TEXT NOT NULL,
            model_name     TEXT NOT NULL,
            task           TEXT NOT NULL,
            prediction     REAL NOT NULL,
            actual         REAL NOT NULL,
            cluster_id     TEXT,
            information_cutoff TEXT,
            PRIMARY KEY (run_id, fold, observation_id, model_name)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_wf_runs_label ON walk_forward_runs(label_name, label_version)")
    conn.commit()


def _iso(value) -> Optional[str]:
    return value.isoformat() if value is not None else None


def persist_walk_forward(conn: sqlite3.Connection, result, *, label_name: str, label_version: str,
                         feature_policy: str, dataset_report: Dict[str, Any],
                         trained_model_id: Optional[str] = None,
                         created_at: Optional[str] = None) -> str:
    """Store one run, replacing only this run's own rows. No commit."""
    initialize_walk_forward_schema(conn)
    run_id = result.run_id
    for table in ("walk_forward_folds", "walk_forward_assignments", "walk_forward_predictions"):
        conn.execute(f"DELETE FROM {table} WHERE run_id = ?", (run_id,))
    summary = result.summary
    conn.execute(
        "INSERT OR REPLACE INTO walk_forward_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (run_id, created_at or datetime.now(timezone.utc).isoformat(), label_name, label_version,
         feature_policy, result.dataset_digest, summary.get("rows", 0),
         summary.get("folds_planned", 0), summary.get("folds_valid", 0),
         json.dumps(summary.get("config", {}), sort_keys=True),
         json.dumps(summary.get("versions", {}), sort_keys=True),
         json.dumps(summary.get("models", []), sort_keys=True),
         json.dumps(dataset_report, sort_keys=True, default=str),
         json.dumps(summary, sort_keys=True, default=str), trained_model_id))
    for fold in result.folds:
        conn.execute(
            "INSERT INTO walk_forward_folds VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, fold.index, fold.status, fold.reason, _iso(fold.train_start), _iso(fold.train_end),
             _iso(fold.test_start), _iso(fold.test_end), len(fold.train), len(fold.test),
             fold.train_clusters, fold.test_clusters, json.dumps(fold.exclusions, sort_keys=True),
             json.dumps(fold.features), json.dumps(fold.dropped_features, sort_keys=True),
             json.dumps(fold.parameters, sort_keys=True), json.dumps(fold.metrics, sort_keys=True)))
    conn.executemany("INSERT INTO walk_forward_assignments VALUES (?,?,?,?,?)",
                     [(run_id, *row) for row in result.assignments])
    conn.executemany("INSERT INTO walk_forward_predictions VALUES (?,?,?,?,?,?,?,?,?)",
                     [(run_id, *row) for row in result.predictions])
    return run_id
