"""
src/data_access/pipeline_consumption_schema.py
-------------------------------------------------
Additive schema for TD-35 Stage 2 scope C: which upstream run a stage
invocation CONSUMED.

One new table. No existing table (including the Stage 2 core tables
`pipeline_runs` / `pipeline_run_staging`) is altered, and no run state is
added or redefined.

`pipeline_run_consumption`  one row per SUCCESSFUL consuming invocation
                            (today: `fuse_events --apply`). It is written
                            INSIDE the consumer's own output transaction,
                            so it exists if and only if that output
                            committed. A rejected or dry-run invocation
                            writes no row.

Why not a `pipeline_runs` row for fuse_events: `fuse_events` has no
T0/T2 lifecycle and no staged output digest of its own. A `pipeline_runs`
row would have to be either 'started' (false: its output is committed,
and reconciliation would later mark it 'failed') or 'confirmed' (no
evidence of its own verified output). Both would be misleading, so the
invocation is recorded here instead.

Attribution forms (enforced by CHECK):
  attributed  bootstrap = 0, consumed_run_id NOT NULL,
              consumed_state IN ('confirmed','reconciled_confirmed','durable'),
              consumed_digest NOT NULL
  bootstrap   bootstrap = 1, consumed_run_id NULL,
              consumed_state = 'legacy_unattributed', consumed_digest NULL
"""

import sqlite3

SCHEMA_VERSION = "td35-stage2-scope-c-v1"
LEGACY_UNATTRIBUTED = "legacy_unattributed"


def initialize_consumption_schema(conn: sqlite3.Connection) -> None:
    """Idempotent and additive (CREATE ... IF NOT EXISTS). Does not commit."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pipeline_run_consumption (
            consumption_id            TEXT PRIMARY KEY,
            consumer_stage            TEXT NOT NULL,
            consumed_stage            TEXT NOT NULL,
            consumed_run_id           TEXT REFERENCES pipeline_runs (run_id),
            consumed_state            TEXT NOT NULL,
            consumed_digest           TEXT,
            bootstrap                 INTEGER NOT NULL CHECK (bootstrap IN (0, 1)),
            consumed_at               TEXT NOT NULL,
            input_recipe              TEXT NOT NULL,
            input_report_digest       TEXT NOT NULL,
            input_report_count        INTEGER NOT NULL,
            unattributed_report_count INTEGER NOT NULL,
            code_commit               TEXT NOT NULL DEFAULT '',
            CHECK ((bootstrap = 1 AND consumed_run_id IS NULL AND consumed_digest IS NULL
                    AND consumed_state = 'legacy_unattributed')
                OR (bootstrap = 0 AND consumed_run_id IS NOT NULL AND consumed_digest IS NOT NULL
                    AND consumed_state IN ('confirmed', 'reconciled_confirmed', 'durable')))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pipeline_run_consumption_run "
                 "ON pipeline_run_consumption (consumed_run_id)")
