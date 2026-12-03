"""
src/data_access/pipeline_runs_schema.py
-------------------------------------------
Additive schema for TD-35 Stage 2 (Scope A): the pipeline run ledger.

Two tables, both new. No existing table is altered.

`pipeline_runs`        one row per stage execution. Written in T0
                       (state='started'), then ONLY by the post-commit
                       confirmation (T2), crash reconciliation, and
                       next-run durability verification. `confirmed_at`
                       and `durable_at` are never written inside the
                       stage's output transaction.
`pipeline_run_staging` written INSIDE the output transaction (T1): the
                       expected-output manifest and the staged digest.
                       Its presence proves T1 committed; its absence on
                       a 'started' run proves T1 never committed.

Run states:
  started                 T0 committed; outputs not confirmed
  confirmed               T2 verified the committed outputs
  reconciled_confirmed    T1 committed, T2 missing; verified LATER, with
                          confirmed_at = reconciliation time (never backdated)
  durable                 a later run verified this run's outputs in a
                          database it asserted was the published download
                          (REVOCABLE until publication protection exists)
  durability_revoked      a durable run whose outputs no longer verify,
                          detected while its row survives
  failed                  T1 never committed (no staging row)
  orphaned                committed outputs do not match the staged digest
  superseded_unconfirmed  T1 committed but never confirmed before a later
                          run's T1 committed; can no longer be verified
"""

import sqlite3

SCHEMA_VERSION = "td35-stage2-v1"

RUN_STATES = ("started", "confirmed", "reconciled_confirmed", "durable", "durability_revoked",
              "failed", "orphaned", "superseded_unconfirmed")
#: States in which a run's outputs count as confirmed (run-local).
CONFIRMED_STATES = ("confirmed", "reconciled_confirmed", "durable")


def _in_list(column: str, values) -> str:
    return "%s IN (%s)" % (column, ", ".join("'%s'" % v for v in values))


def initialize_pipeline_runs_schema(conn: sqlite3.Connection) -> None:
    """Idempotent and additive (CREATE ... IF NOT EXISTS). Does not commit."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            run_id                  TEXT PRIMARY KEY,
            stage                   TEXT NOT NULL,
            state                   TEXT NOT NULL,
            started_at              TEXT NOT NULL,
            confirmed_at            TEXT,
            durable_at              TEXT,
            durable_verified_by_run TEXT,
            code_commit             TEXT NOT NULL DEFAULT '',
            input_digest            TEXT,
            attempt                 INTEGER NOT NULL DEFAULT 1,
            note                    TEXT NOT NULL DEFAULT '',
            CHECK (%s),
            CHECK (state NOT IN ('confirmed','reconciled_confirmed','durable','durability_revoked')
                   OR confirmed_at IS NOT NULL),
            CHECK (state NOT IN ('started','failed','superseded_unconfirmed') OR confirmed_at IS NULL),
            CHECK (state <> 'durable' OR (durable_at IS NOT NULL AND durable_verified_by_run IS NOT NULL))
        )
    """ % _in_list("state", RUN_STATES))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pipeline_run_staging (
            run_id                TEXT PRIMARY KEY REFERENCES pipeline_runs (run_id),
            manifest_recipe       TEXT NOT NULL,
            digest_recipe         TEXT NOT NULL,
            output_digest         TEXT NOT NULL,
            manifest_json         TEXT NOT NULL,
            expected_report_count INTEGER NOT NULL,
            deleted_count         INTEGER NOT NULL,
            link_count            INTEGER NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pipeline_runs_stage ON pipeline_runs (stage, started_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pipeline_runs_state ON pipeline_runs (state)")
