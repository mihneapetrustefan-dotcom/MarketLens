"""
src/data_access/canonical_identity_schema.py
------------------------------------------------
Canonical event identity lifecycle and auditable identity transitions
(TD-20, Design D, task T2).

WHY THIS EXISTS
---------------
`canonical_id_for(report_ids)` keys a canonical event's identity on the
SET OF REPORTS that describe it, so attaching one more report to a
group changes the group's id. Four durable consumers
(`research_observations.event_id`, `event_studies.event_id`,
`signals.event_id`, and `research_observations.observation_id`, which
hashes the event id) treat that id as a PERSISTENT KEY. The result was
1,166 orphaned observations, measured in
docs/CLEAN_ROWS_FEATURE_ATTRITION_DIAGNOSTIC_2026_11_04.md.

Design D moves identity onto the occurrence fingerprint and records
every id transition explicitly. This module is the data structure half
of that: it stores identity lifecycle and lineage. It changes NO
identity formula and resolves NO alias — T2 is structures only.

WHY A SEPARATE TABLE AND NOT COLUMNS ON `canonical_events`
----------------------------------------------------------
`events` carries its lifecycle inline (`supersedes_event_id`,
`version`, `status`), and mirroring that on `canonical_events` was the
obvious move. It would have been a silent data-loss bug.

`fuse_events.persist()` writes canonical rows with
`INSERT OR REPLACE ... (17 named columns)`. REPLACE is DELETE+INSERT,
so any column it does not name reverts to its default on every fusion
run. Lifecycle state written today would be gone after the next
Wednesday refresh, without an error. Measured, not assumed.

`canonical_event_identity` is therefore keyed BY `canonical_event_id`
and written separately, so re-fusing an event cannot erase what we
recorded about its identity.

WHY NOT REUSE `cross_version_event_map`
---------------------------------------
It is close, and it was considered seriously. It belongs to the
historical corpus COMPARISON context (Phase 25.9I-F.7): one row per
v1->v2 correspondence, with `old_corpus_version` / `new_corpus_version`
mandatory and the id sets held as JSON arrays. Three properties make it
wrong as an operational ledger:

  1. Its grain is "two corpus versions being compared", not "one
     identity transition that happened at runtime". Every row needs a
     corpus version pair that an operational merge does not have.
  2. `old_event_ids_json` / `new_event_ids_json` cannot be indexed or
     joined. Resolving "what did this id become?" means scanning every
     row and parsing JSON. An operational resolver (T4+) needs an index
     seek.
  3. It records no reason, no evidence, no actor and no revert state,
     so a transition it holds is not auditable in the sense Design D
     requires.

Overwriting that table's meaning to save one table would damage the
F.7 lineage record, which
docs/CORPUS_V2_PROVENANCE_VERIFICATION_2026_11_04.md shows is load-
bearing evidence for the Tier-1 recovery. It stays as it is.

`event_corrections` was also considered and rejected: it is keyed on
`events.event_id` (a REPORT), and its grain is a single field's
old/new value. An identity transition is neither report-level nor
field-level.

WHY EDGES, NOT A 1:1 ALIAS COLUMN
---------------------------------
A split has one predecessor and many successors; a merge has many
predecessors and one successor. `canonical_event_aliases` therefore
holds one ROW PER EDGE, grouped by `transition_id`:

    merge   N rows, distinct old_*, same new_*,   one transition
    split   N rows, same old_*,   distinct new_*, one transition

Both directions are indexed, and the composite primary key makes a
duplicate edge impossible rather than merely discouraged.

SAFETY
------
- Purely additive: three NEW tables. No existing table is altered, so
  initialization IS the migration and no ALTER TABLE is needed.
- Every statement is CREATE TABLE / CREATE INDEX IF NOT EXISTS, so
  running it repeatedly is a no-op.
- Writes nothing. Creating these tables does not create an alias,
  remap an id, or resolve anything.
- Rollback is three DROP TABLE statements; see the module docstring
  section in the T2 report.
"""

import sqlite3

#: Mirrors the convention in the other schema modules.
SCHEMA_VERSION = "25.9I-TD20.T2"

#: How a canonical event's id was derived. `report_set` is every id
#: issued before Design D; `fingerprint` is the Design-D anchor;
#: `unresolved` is an id that deliberately claims no occurrence
#: identity yet.
IDENTITY_BASES = ("fingerprint", "report_set", "unresolved")

#: `unresolved_unknown_time` is the unknown-time guard's landing state:
#: the fingerprint buckets time, and `_time_bucket(None)` returns the
#: literal "unknown", which collapses every unknown-time event of one
#: type and entity set into a single bucket. Measured collision rate
#: 0.34-0.38% across three corpora, and EVERY colliding event was an
#: `earnings` row with a NULL `event_time`. Such an event must stay
#: explicitly unresolved rather than be merged into a guess.
RESOLUTION_STATES = ("resolved", "unresolved_unknown_time", "unresolved_other")

#: Mirrors `EventStatus` on the report side, at canonical grain.
IDENTITY_STATUSES = ("active", "superseded", "merged", "split", "retired")

#: `rename` is kept distinct from `identity_correction` because the
#: observed real case is neither a correction nor a supersession of the
#: occurrence: F.7 re-fusion produced 12 events that are the SAME
#: occurrence (identical fingerprint) under a different id. Folding
#: that into `identity_correction` would assert the first id was wrong,
#: which it was not.
TRANSITION_TYPES = ("merge", "split", "supersession", "identity_correction", "rename")

#: A transition can be recorded before it is acted on, and un-acted
#: afterwards. `reverted` keeps the row instead of deleting it, so a
#: rollback is itself auditable.
TRANSITION_STATES = ("proposed", "applied", "reverted")


def _in_list(column: str, values) -> str:
    """Render a CHECK (col IN (...)) clause from a Python tuple."""
    return "%s IN (%s)" % (column, ", ".join("'%s'" % v for v in values))


def initialize_canonical_identity_schema(conn: sqlite3.Connection) -> None:
    """
    Create the canonical identity lifecycle and lineage tables.

    Idempotent and additive. Safe on an empty database and on one that
    already holds canonical events: nothing existing is read, altered
    or rewritten.

    CHECK constraints are used more here than elsewhere in the
    data-access layer (which validates JSON in Python and declares one
    CHECK in total). The departure is deliberate and narrow: these
    tables encode the invariants Design D's safeguards depend on --
    a missing event must never be replaced with a guessed one, an
    unresolved identity must stay explicitly unresolved -- and an
    invariant enforced only by the caller is an invariant that a future
    caller will break. Every CHECK below rejects a state that is
    meaningless, never a state that is merely unusual.
    """

    # ------------------------------------------------------------------
    # 1. Identity lifecycle, one row per canonical id ever issued.
    #    Keyed by canonical_event_id and written separately from
    #    `canonical_events` so that re-fusion's INSERT OR REPLACE
    #    cannot silently reset it -- see the module docstring.
    # ------------------------------------------------------------------
    conn.execute("""
        CREATE TABLE IF NOT EXISTS canonical_event_identity (
            canonical_event_id            TEXT PRIMARY KEY,
            identity_basis                TEXT NOT NULL,
            fingerprint                   TEXT,
            resolution_state              TEXT NOT NULL DEFAULT 'resolved',
            unresolved_reason             TEXT NOT NULL DEFAULT '',
            event_time_known              INTEGER NOT NULL DEFAULT 1,
            status                        TEXT NOT NULL DEFAULT 'active',
            supersedes_canonical_event_id TEXT,
            version                       INTEGER NOT NULL DEFAULT 1,
            first_seen_at                 TEXT,
            updated_at                    TEXT,
            code_commit                   TEXT NOT NULL DEFAULT '',
            note                          TEXT NOT NULL DEFAULT '',

            CHECK (%s),
            CHECK (%s),
            CHECK (%s),
            CHECK (event_time_known IN (0, 1)),
            CHECK (version >= 1),

            -- THE UNKNOWN-TIME GUARD, in the schema.
            -- A fingerprint-anchored identity requires a known event
            -- time. Without one the fingerprint's time bucket is the
            -- literal "unknown" and collides with every other
            -- unknown-time event of the same type and entities.
            CHECK (identity_basis <> 'fingerprint' OR event_time_known = 1),

            -- An unresolved identity must say so in both fields, and
            -- must carry a reason. "Unresolved" is a stated position,
            -- not an empty one.
            CHECK ((resolution_state = 'resolved') = (identity_basis <> 'unresolved')),
            CHECK (resolution_state = 'resolved' OR unresolved_reason <> ''),

            -- The unknown-time state means what it says.
            CHECK (resolution_state <> 'unresolved_unknown_time' OR event_time_known = 0),

            -- An id cannot supersede itself.
            CHECK (supersedes_canonical_event_id IS NULL
                   OR supersedes_canonical_event_id <> canonical_event_id)
        )
    """ % (_in_list("identity_basis", IDENTITY_BASES),
           _in_list("resolution_state", RESOLUTION_STATES),
           _in_list("status", IDENTITY_STATUSES)))

    # ------------------------------------------------------------------
    # 2. Transition header, one row per identity transition.
    #    Carries why it happened, on what evidence, by whom, and
    #    whether it has since been reverted.
    # ------------------------------------------------------------------
    conn.execute("""
        CREATE TABLE IF NOT EXISTS canonical_event_transitions (
            transition_id   TEXT PRIMARY KEY,
            transition_type TEXT NOT NULL,
            state           TEXT NOT NULL DEFAULT 'applied',
            reason          TEXT NOT NULL,
            evidence_json   TEXT NOT NULL DEFAULT '{}',
            fingerprint     TEXT,
            recorded_at     TEXT NOT NULL,
            recorded_by     TEXT NOT NULL DEFAULT '',
            code_commit     TEXT NOT NULL DEFAULT '',
            source_context  TEXT NOT NULL DEFAULT '',
            reverted_at     TEXT,
            reverted_by     TEXT NOT NULL DEFAULT '',
            revert_reason   TEXT NOT NULL DEFAULT '',

            CHECK (%s),
            CHECK (%s),

            -- No silent transitions. A transition without a stated
            -- reason is exactly the thing TD-20 is about.
            CHECK (reason <> ''),

            -- A reverted transition records when and why; anything
            -- else must not claim a revert.
            CHECK ((state = 'reverted') = (reverted_at IS NOT NULL)),
            CHECK (state <> 'reverted' OR revert_reason <> '')
        )
    """ % (_in_list("transition_type", TRANSITION_TYPES),
           _in_list("state", TRANSITION_STATES)))

    # ------------------------------------------------------------------
    # 3. The lineage edges. One row per (old -> new) pair, grouped by
    #    transition_id, so a merge is many rows sharing one successor
    #    and a split is many rows sharing one predecessor. Neither
    #    needs a JSON array, and both are index-resolvable in either
    #    direction.
    #
    #    new_canonical_event_id is NULLABLE on purpose: a retirement or
    #    an explicitly unresolved outcome has a predecessor and no
    #    successor, and recording that is the honest option. Forcing a
    #    successor would mean inventing one.
    # ------------------------------------------------------------------
    conn.execute("""
        CREATE TABLE IF NOT EXISTS canonical_event_aliases (
            transition_id             TEXT NOT NULL,
            old_canonical_event_id    TEXT NOT NULL,
            new_canonical_event_id    TEXT,
            recorded_at               TEXT NOT NULL,
            note                      TEXT NOT NULL DEFAULT '',

            -- Duplicate-edge rejection is enforced by the unique
            -- expression index `ux_cea_edge` below, not by a PRIMARY
            -- KEY: SQLite prohibits expressions in PRIMARY KEY and
            -- UNIQUE constraints, and a plain composite key would let
            -- (t, old, NULL) repeat, because it treats each NULL as
            -- distinct. COALESCE in an index does not have that hole.

            -- A self-alias carries no information and would make a
            -- resolver loop.
            CHECK (new_canonical_event_id IS NULL
                   OR new_canonical_event_id <> old_canonical_event_id),

            FOREIGN KEY (transition_id)
                REFERENCES canonical_event_transitions (transition_id)
        )
    """)

    # --- Indexes: one per intended query pattern ---
    # Duplicate-edge rejection. Recording the same (transition, old,
    # new) edge twice is a bug in the caller, so the schema refuses it
    # rather than silently holding two copies of one fact.
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_cea_edge "
                 "ON canonical_event_aliases(transition_id, old_canonical_event_id, "
                 "COALESCE(new_canonical_event_id, ''))")
    # Forward resolution: "what did this id become?"
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cea_old "
                 "ON canonical_event_aliases(old_canonical_event_id)")
    # Reverse resolution: "what ids fed into this one?" -- needed to
    # audit a merge without scanning.
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cea_new "
                 "ON canonical_event_aliases(new_canonical_event_id)")
    # All edges of one transition, for auditing it as a unit.
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cea_transition "
                 "ON canonical_event_aliases(transition_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cet_type "
                 "ON canonical_event_transitions(transition_type, recorded_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cet_state "
                 "ON canonical_event_transitions(state)")
    # Find every id still awaiting an occurrence identity.
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cei_resolution "
                 "ON canonical_event_identity(resolution_state)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cei_fingerprint "
                 "ON canonical_event_identity(fingerprint)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cei_status "
                 "ON canonical_event_identity(status)")

    conn.commit()


#: Initialization is the whole migration: all three tables are new, so
#: `CREATE TABLE IF NOT EXISTS` covers the empty-database case and the
#: existing-canonical-events case identically. Exposed under a second
#: name so callers that talk about migrating read naturally, and so a
#: future non-additive step has an obvious home.
migrate_canonical_identity_schema = initialize_canonical_identity_schema


#: The documented rollback. These tables hold no production data at the
#: end of T2, so dropping them restores the pre-T2 shape exactly.
#: Ordered child-first so the declared foreign key stays satisfied even
#: with `PRAGMA foreign_keys = ON`.
ROLLBACK_STATEMENTS = (
    "DROP TABLE IF EXISTS canonical_event_aliases",
    "DROP TABLE IF EXISTS canonical_event_transitions",
    "DROP TABLE IF EXISTS canonical_event_identity",
)


def rollback_canonical_identity_schema(conn: sqlite3.Connection) -> None:
    """
    Drop the T2 tables, restoring the pre-T2 schema.

    Provided and tested so the rollback is a known-good path rather
    than an improvisation under pressure. It touches ONLY the three
    tables this module creates; `canonical_events` and every other
    table are not named here and cannot be affected.
    """
    for statement in ROLLBACK_STATEMENTS:
        conn.execute(statement)
    conn.commit()
