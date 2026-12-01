# M04 documentation corrections (2026-11-30 / 12-01)

> Correction notes for statements in earlier pages that do not match the code. The earlier text is **not
> edited** (historical reports never are); each note says what the code shows, with its evidence tag. Counts are
> re-checked by `tests/safety/test_m04_orchestration.py::TestDocumentedCounts`.

## QB-187 — foreign keys

* The schema declares **7** executable `REFERENCES` clauses (earlier pages say 9). [VERIFIED: source scan]

  | File | Clause |
  |---|---|
  | `src/data_access/schema.py` | `companies.sector_id → sectors`, `securities.company_id → companies`, `instruments.security_id → securities`, `instruments.exchange_id → exchanges` |
  | `src/data_access/pipeline_runs_schema.py` | `pipeline_run_staging.run_id → pipeline_runs` |
  | `src/data_access/pipeline_consumption_schema.py` | `consumed_run_id → pipeline_runs` |
  | `src/data_access/canonical_identity_schema.py` | `→ canonical_event_transitions (transition_id)` |

* `PRAGMA foreign_keys`: M03's `open_pipeline_db` turns it ON for the stage scripts that use it. The connections
  M04 moved onto the helper (`run_daily.py`, `run_weekly_backfill.py`, `migrate_registries_to_canonical.py`) keep it
  **OFF**, exactly as before: their writers upsert parent rows with `INSERT OR REPLACE`. Turning it on there is an
  owner decision. [VERIFIED]

## QB-208 — "Immutable and append-only records" and deployment

The catalogue's §5 lists the enforcing code without saying whether it is deployed. The table with a "Deployed?"
column is in [DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md §9](DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md): everything
introduced by M01–M04 is committed locally only and **not deployed**; the publication ledger is not bootstrapped.

## QB-209 — the root README

The root `README.md` described the system as of "Faza 17": `daily.yml` "at 07:00 UTC" (the crons are 13:00, 16:30
and 21:15 UTC), a `weekly_backfill.yml` that does not exist, and `data/marketlens.db` "saved in this repository"
(the database is published as a release asset and the local copy is a protected snapshot). Its body is replaced by
a pointer to this suite; the previous text is preserved in git history (base commit `3ef3be8`, `README.md`).

## QB-213 — additive migrations

The catalogue (§2) says "10 such statements under `src/data_access/`". The code has **9** executable
`ALTER TABLE … ADD COLUMN` sites there — 7 before M04 and 2 added by M04 — plus one `ALTER TABLE … RENAME` (the
`model_evaluations` rebuild, which is not an additive migration). [VERIFIED: source scan]

| Site | Since |
|---|---|
| `autoresearch_schema.py` | before M04 |
| `challenger_schema.py` | before M04 |
| `experiment_schema.py` (two sites: `experiments`, `experiment_runs`) | before M04 |
| `outcome_schema.py` | before M04 |
| `trading_loop_schema.py` | before M04 |
| `unique_index_migrations.py` (`--apply` only) | M03 |
| `model_schema.py` (`evaluation_contract_version`, `model_status`, `selection_policy`) | **M04** |
| `signal_schema.py` (`validation_config_version`, `identity_version`) | **M04** |

## QB-243 — the open-decision count

[ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md](ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md) Part B holds **12**
`B-*` decisions (B-PIT, B-LABEL, B-OUT, B-REBASE, B-BASELINE, B-TD35, B-GUARD, B-MDATA, B-CAPTURE, B-COMMIT,
B-BRANCH, B-TEST) plus one "Other open items recorded in reports" block — not 13 decisions. [VERIFIED]

## QB-251 — TD-09 "six unused feature tables"

TD-09 names seven tables. Their writers today (from `src/data_access/table_owners.py`; whether a scheduled stage
calls each writer is NOT VERIFIED here):

| Table | Writer declared | Note |
|---|---|---|
| `event_instruments`, `event_sectors` | `src/data_access/event_repository.py` (event child rows) | written whenever an event with instruments/sectors is saved |
| `fusion_contradictions` | `scripts/fuse_events.py` | written every fuse run (M03 QB-044 made it idempotent) |
| `event_corrections` | `src/data_access/event_repository.py` | API exists; a scheduled caller is NOT VERIFIED |
| `ingestion_checkpoints` | `src/data_access/news_repository.py` | API exists; a scheduled caller is NOT VERIFIED |
| `allocation_changes`, `allocation_proposals` | `src/data_access/portfolio_repository.py` | API exists; a scheduled caller is NOT VERIFIED |

So TD-09 is partly out of date: at least three of the seven are produced. Dropping a declared table is an owner decision;
M04 drops nothing.

## QB-252 — the historical recovery procedure (TD-28)

Now documented for operators: [OPERATIONS_AND_RUNBOOKS.md R15](OPERATIONS_AND_RUNBOOKS.md).
