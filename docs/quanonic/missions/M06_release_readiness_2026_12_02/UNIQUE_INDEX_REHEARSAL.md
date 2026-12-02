# M06 — Unique indexes: static analysis (F) and rehearsal on a real copy (I)

## 1. How `scripts/migrate_unique_indexes.py --apply` works (static, `src/data_access/unique_index_migrations.py`)

| Aspect | Behaviour |
|---|---|
| Indexes | `uq_signals_identity_hash` on `signals(signal_identity_hash)`; `uq_predictions_current_model_observation` on `predictions(trained_model_id, observation_id) WHERE superseded_at IS NULL` (partial) |
| Without `--apply` | opened read-only through the M02 guard (`open_pipeline_db(apply=False)`); `plan()` reports `absent_table` / `exists` / `ready` / `duplicates` per index; nothing is written |
| With `--apply` | per index, ONE transaction: `BEGIN IMMEDIATE` → add the nullable marker columns `superseded_by`, `superseded_at` if absent (additive `ALTER TABLE ADD COLUMN`) → **count the duplicate groups again inside the transaction** → duplicates: `ROLLBACK`, status `refused`, nothing created or deleted → none: `CREATE UNIQUE INDEX` → `COMMIT` |
| Refusal | exit 3 when any index is refused; the CLI prints counts only (no key values) |
| Rollback of the migration | `DROP INDEX` (the marker columns stay: additive, NULL); the writers work with and without the indexes |
| Idempotence | an existing index reports `exists` and is not touched |
| Writers | signals: `SignalRepository` finds a claim by identity before inserting (no second row for one identity); predictions: `src/modeling/inference.save_predictions` supersedes the current prediction of the same (model, observation) explicitly when the marker columns exist (QB-193) |
| Workflows | **none applies it** (TESTED: `test_no_workflow_applies_the_migration`). It is an owner-run release step: `RELEASE_AND_ROLLBACK_PLAN.md` §3 step 10 (after the bootstrap and its verification, before the first run), rollback in §5.2 |

## 2. Writers on indexed copies (TESTED, synthetic; stages 8–10 never run on real data)

`tests/safety/test_m06_unique_indexes.py` (9 tests, run `m06f2` and the final regression):

* signal writer (`SignalEngine` + `SignalRepository`, as `generate_signals.py` uses them) on a table with the index:
  the same claim twice → one row, no `IntegrityError`; a distinct claim and its supersession are written; resaving
  the same claim is an update; a raw duplicate identity INSERT is refused by SQLite;
* prediction writers: `train_models.py --validation single --apply` (test-slice predictions) and `predict.py --apply
  --experimental` then `--rescore` on an indexed database: no `IntegrityError`, exactly one current prediction per
  (model, observation), the superseded ones marked;
* re-running the migration: `exists`, `sqlite_master` unchanged, CLI exit 0;
* rollback: `DROP INDEX` both → plan `ready` again → `predict.py --rescore` still works.

## 3. Rehearsal on a working copy of the published database (I; VERIFIED, 2026-12-01)

Copy `I\index_copy.db` (SHA-256 = pristine `483b63d7…` before), code `code_new`, network black-holed. Log:
`reports\I\index_rehearsal_log.json`.

| Step | Exit | Output |
|---|---|---|
| `migrate_unique_indexes.py --db <copy>` (plan) | 0 | both `ready` — **0 duplicate groups over ALL rows** of both keys |
| `--apply` | 0 | both `created` |
| plan again | 0 | both `exists` |
| `--apply` again | 0 | both `exists` (**idempotent**) |
| `data_health_report.py` on the indexed copy | 0 | unique-index section: both `exists`; 12 sections, 0 errors |

After the migration the copy was 319,778,816 B (+278,528 B: two indexes). The copy was deleted with the others.

**Not done on the real copy:** a duplicate INSERT (§3.4 forbids ad-hoc SQL on the copy). The refusal is TESTED on
synthetic copies (§2) and follows from the `UNIQUE` index definition that `plan` and the data-health report read.

## 4. Release step

Owner runs, after the ledger bootstrap and its verification, with the schedules still paused
(`RELEASE_AND_ROLLBACK_PLAN.md` §3 step 10): download the pointer, plan, apply, publish as the second ledger entry.
Stop and ask on `duplicates`/`refused` or a publish exit 3/4. Rollback: §5.2 item 5.
