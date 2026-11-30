"""
src/data_access/pit_schema.py
-------------------------------------
Tables of the versioned, opt-in POINT-IN-TIME label path (2026-11-13).

WHY NEW TABLES, NOT `research_labels`
-----------------------------------------
`research_labels` is keyed (observation_id, name). A point-in-time
`d5.abnormal_return` written there would REPLACE the legacy value of the
same name, and the next run of the legacy stage would replace it back.
Either way one definition silently stands in for the other. The legacy
labels are production records and are not this change's to rewrite, so
the corrected labels live beside them, keyed by their definition:

    pit_event_labels      one row per (observation, definition, window)
    pit_event_baselines   pre-event statistics + reaction-session volume
    pit_label_revisions   a RESOLVED label whose recomputation differs

IMMUTABILITY
----------------
A `resolved` label is never overwritten. If a later run computes a
different value from the same definition -- which can only mean the
stored prices changed -- the stored row stays and the disagreement is
recorded in `pit_label_revisions` for a human. `pending` and `excluded`
rows are recomputed on every run: they are explicitly not final.

SAFE TO RUN REPEATEDLY: CREATE TABLE / INDEX IF NOT EXISTS only. Nothing
here alters or drops an existing table.
"""

from __future__ import annotations

import sqlite3

LABEL_COLUMNS = (
    "observation_id", "label_definition", "window_name", "event_id", "instrument_id",
    "benchmark_id", "information_cutoff", "status", "exclusion_reason",
    "reaction_session", "base_session", "outcome_session",
    "sessions_after_reaction", "sessions_in_interval",
    "instrument_base_price", "instrument_base_available_at",
    "instrument_outcome_price", "instrument_outcome_available_at",
    "benchmark_base_price", "benchmark_base_available_at",
    "benchmark_outcome_price", "benchmark_outcome_available_at",
    "raw_return", "benchmark_return", "abnormal_return",
    "reaction_open_price", "benchmark_reaction_open_price",
    "open_to_close_return", "open_to_close_abnormal",
    "post_volatility", "volatility_change_pct",
    "resolved_at", "inputs_digest", "study_version", "computed_at",
)

BASELINE_COLUMNS = (
    "observation_id", "study_version", "event_id", "instrument_id", "information_cutoff",
    "eligible", "reason", "sessions_used", "latest_session", "latest_close_available_at",
    "stamp_known_held_back", "pre_volatility", "volatility_returns",
    "baseline_mean_volume", "baseline_std_volume", "volume_sessions",
    "reaction_session", "reaction_volume", "reaction_volume_available_at",
    "relative_volume", "volume_zscore", "inputs_digest", "computed_at",
)


def initialize_pit_schema(conn: sqlite3.Connection) -> None:
    """Create the point-in-time label tables. Idempotent and additive."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pit_event_labels (
            observation_id      TEXT NOT NULL,
            label_definition    TEXT NOT NULL,   -- e.g. 'pit-session-v1'
            window_name         TEXT NOT NULL,   -- 'd1','d3','d5','d10'
            event_id            TEXT,
            instrument_id       TEXT NOT NULL,
            benchmark_id        TEXT,
            information_cutoff  TEXT NOT NULL,   -- the decision cutoff the features share

            -- 'resolved' | 'pending' (outcome session not in the data yet)
            -- | 'excluded' (never resolvable under this definition; see reason)
            status              TEXT NOT NULL,
            exclusion_reason    TEXT NOT NULL DEFAULT '',

            -- THE SESSIONS, EXPLICIT. sessions_after_reaction is the N of
            -- dN; sessions_in_interval counts every session whose close-to-
            -- close move is inside the return (the reaction session + N).
            reaction_session    TEXT,
            base_session        TEXT,
            outcome_session     TEXT,
            sessions_after_reaction INTEGER,
            sessions_in_interval    INTEGER,

            instrument_base_price            REAL,
            instrument_base_available_at     TEXT,
            instrument_outcome_price         REAL,
            instrument_outcome_available_at  TEXT,
            benchmark_base_price             REAL,
            benchmark_base_available_at      TEXT,
            benchmark_outcome_price          REAL,
            benchmark_outcome_available_at   TEXT,

            raw_return          REAL,
            benchmark_return    REAL,
            abnormal_return     REAL,

            -- AUXILIARY, not a training target: the same window entered at
            -- the reaction session's OPEN, i.e. the part of the move a
            -- trader who learned of the event at the cutoff could reach.
            reaction_open_price            REAL,
            benchmark_reaction_open_price  REAL,
            open_to_close_return           REAL,
            open_to_close_abnormal         REAL,

            post_volatility       REAL,
            volatility_change_pct REAL,

            -- When the label became knowable: publication of the outcome
            -- session's official close. Training purges on this.
            resolved_at         TEXT,
            inputs_digest       TEXT NOT NULL DEFAULT '',
            study_version       TEXT NOT NULL,
            computed_at         TEXT NOT NULL,
            PRIMARY KEY (observation_id, label_definition, window_name)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pit_event_baselines (
            observation_id      TEXT NOT NULL,
            study_version       TEXT NOT NULL,
            event_id            TEXT,
            instrument_id       TEXT NOT NULL,
            information_cutoff  TEXT NOT NULL,
            eligible            INTEGER NOT NULL,
            reason              TEXT NOT NULL DEFAULT '',
            sessions_used       INTEGER NOT NULL DEFAULT 0,
            latest_session      TEXT,
            latest_close_available_at TEXT,
            stamp_known_held_back INTEGER NOT NULL DEFAULT 0,
            pre_volatility      REAL,
            volatility_returns  INTEGER NOT NULL DEFAULT 0,
            baseline_mean_volume REAL,
            baseline_std_volume REAL,
            volume_sessions     INTEGER NOT NULL DEFAULT 0,
            -- The reaction-session volume is an OUTCOME (known only after
            -- the reaction session's extended hours end), stored with the
            -- moment it became knowable.
            reaction_session    TEXT,
            reaction_volume     REAL,
            reaction_volume_available_at TEXT,
            relative_volume     REAL,
            volume_zscore       REAL,
            inputs_digest       TEXT NOT NULL DEFAULT '',
            computed_at         TEXT NOT NULL,
            PRIMARY KEY (observation_id, study_version)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pit_label_revisions (
            observation_id      TEXT NOT NULL,
            label_definition    TEXT NOT NULL,
            window_name         TEXT NOT NULL,
            recomputed_digest   TEXT NOT NULL,
            stored_digest       TEXT NOT NULL,
            stored_raw_return   REAL,
            recomputed_raw_return REAL,
            recomputed_status   TEXT NOT NULL,
            note                TEXT NOT NULL DEFAULT '',
            detected_at         TEXT NOT NULL,
            PRIMARY KEY (observation_id, label_definition, window_name, recomputed_digest)
        )
    """)
    # M03 (QB-082): a baseline whose recomputation differs is logged here,
    # append-only, with both versions. Once the reaction-session OUTCOME
    # fields are final (reaction_volume known) they are never replaced.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pit_event_baseline_revisions (
            observation_id      TEXT NOT NULL,
            study_version       TEXT NOT NULL,
            revision            INTEGER NOT NULL,
            changed_fields_json TEXT NOT NULL,
            stored_row_json     TEXT NOT NULL,
            recomputed_row_json TEXT NOT NULL,
            outcome_kept        INTEGER NOT NULL,   -- 1: the final outcome fields were kept
            stored_digest       TEXT NOT NULL DEFAULT '',
            recomputed_digest   TEXT NOT NULL DEFAULT '',
            detected_at         TEXT NOT NULL,
            PRIMARY KEY (observation_id, study_version, revision)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pit_labels_window "
                 "ON pit_event_labels(label_definition, window_name, status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pit_labels_instrument "
                 "ON pit_event_labels(instrument_id)")
    conn.commit()
