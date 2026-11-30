# Fix — Nullable `beats_all_baselines` in `model_evaluations`

**Repository** MarketLens · `mihneapetrustefan-dotcom/MarketLens`
**Baseline** `origin/main` `ab94e065f3fe44ebb9275215ea855b1deb5b921d`. The
three pre-existing files touched here were **verified byte-identical to
`origin/main`** before editing, so the change applies cleanly to main.
**Diagnosis this implements** `docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md`
**Date** 2026-10-31
**State** Working tree only. **Nothing committed, nothing pushed.**
`train_models.py` was not run; no pipeline script, workflow or provider
request was executed; the production database was never opened; `db-latest`
and both local backups were left untouched; no model was promoted or
qualified; and the protected D20 experiment and its data were not read or
modified (`git status -- research/ config/ data/ docs/PHASE_25_9*` is
empty).

Statements are **VERIFIED** when a command or test run in section 5 / 9
produced them, and **ASSUMPTION** otherwise.

---

## 1. Root cause

Two defects, one on each side of the same boundary:

1. **`scripts/train_models.py:242`** called
   `int(evaluation.beats_all_baselines)` on a value whose declared type is
   `Optional[bool]`. When no baseline comparison is usable the property
   returns `None`, and `int(None)` raises
   `TypeError: int() argument must be a string, a bytes-like object or a
   real number, not 'NoneType'`.
2. **`model_evaluations.beats_all_baselines` was `INTEGER NOT NULL
   DEFAULT 0`**, so simply passing the `None` through would have raised
   `sqlite3.IntegrityError: NOT NULL constraint failed`.

Both were reproduced in isolation before fixing anything (section 4.3), so
neither is inferred.

**Why `0` is not an acceptable substitute — VERIFIED.**
`src/autoresearch/observations.py:397` selects
`WHERE beats_all_baselines = 0` and reports those rows as models that
**lost** to their baselines. Writing `0` for "could not be judged" would
not merely lose information; it would record a comparison that never
happened as a measured defeat. The repository already states the rule
elsewhere — `compute_metrics`: *"Values that cannot be computed are
OMITTED, never defaulted to zero"* — and `ModelEvaluation.is_deployable`
spells out the three-way distinction: *"Returns None when it cannot be
judged — which is different from False, and both are different from True."*

---

## 2. Code changes

### 2.1 `scripts/train_models.py` — the call site

```python
         evaluation.effective_sample_size, int(evaluation.small_sample),
-        int(evaluation.beats_all_baselines), evaluation.abstention_rate,
+        # Three states, not two. `beats_all_baselines` is
+        # Optional[bool] and is None when no baseline comparison was
+        # usable -- which is NOT losing to the baselines. `int(None)`
+        # raised TypeError here, and `or 0` would have recorded a loss
+        # that src/autoresearch/observations.py then reports as fact.
+        # Same convention as src/modeling/promotion.py.
+        None if evaluation.beats_all_baselines is None
+        else int(evaluation.beats_all_baselines),
+        evaluation.abstention_rate,
```

This is the established convention in this repository, taken verbatim in
shape from `src/modeling/promotion.py:116`. `True → 1`, `False → 0`,
`None → SQL NULL`. No `or 0`, no `int(bool(...))`, no default.

`int(evaluation.small_sample)` on the line above is deliberately left
alone: `small_sample` is a plain `bool` property and can never be `None`
(it is `effective_sample_size < MIN_EFFECTIVE_SAMPLE`, and
`effective_sample_size` is `cluster_count or sample_size`). A regression
test pins that it still stores an integer.

### 2.2 `src/data_access/model_schema.py` — declaration, indexes, migration

Three structural changes:

1. The `model_evaluations` DDL moved into a module constant
   `_MODEL_EVALUATIONS_DDL`, parameterised by table name, so the declared
   table and the table the migration rebuilds **cannot drift apart**. The
   column is now `beats_all_baselines  INTEGER` — nullable, and with the
   `DEFAULT 0` removed.
2. The table's two indexes moved into `_create_model_evaluation_indexes`,
   called both by `initialize_model_schema` and by the migration, so
   "recreate exactly the same indexes" is guaranteed by construction
   rather than by remembering.
3. A new guarded migration, `_relax_beats_all_baselines`, called from
   `initialize_model_schema` immediately after the `CREATE TABLE`.

**On removing `DEFAULT 0` — a deliberate judgement, flagged for review.**
Keeping it would mean an insert that omits the column still asserts a
measured loss, which is the same defect in a quieter form. **VERIFIED** that
nothing depends on the default: the only two inserts into this table in the
entire repository (`scripts/train_models.py:233` and
`tests/modeling/test_model_quality_gate.py:104`) both name every column
explicitly. If a reviewer prefers the strictly minimal change, restoring
`DEFAULT 0` is a one-word edit and breaks none of the tests below.

---

## 3. Schema migration design and safety

### 3.1 Why a rebuild is unavoidable — VERIFIED

`initialize_model_schema` creates the table with
`CREATE TABLE IF NOT EXISTS`, which leaves an existing table exactly as it
is, and SQLite cannot drop a `NOT NULL` constraint with `ALTER TABLE`. An
existing database therefore needs the documented table rebuild. This is
not hypothetical — section 4.1 shows the published database still carries
the old definition.

### 3.2 Dependencies inspected before designing it — VERIFIED

| Dependency | Finding |
|---|---|
| Foreign keys **referencing** `model_evaluations` | **none** — `grep -rn "REFERENCES model_evaluations" src/` is empty |
| Foreign keys **declared by** `model_evaluations` | **none** — the table has no `REFERENCES` clause |
| Triggers | **none anywhere in the repository** — `grep -rn "CREATE TRIGGER" src/` is empty |
| Views | **none anywhere** — `grep -rn "CREATE VIEW" src/` is empty |
| Indexes on the table | exactly two named (`idx_evals_model`, `idx_evals_beats`) plus the PK's implicit `sqlite_autoindex_model_evaluations_1` |
| Other DDL for this table | none — `src/data_access/model_schema.py` is the only definition |
| Writers | two, both naming all columns explicitly |

### 3.3 The procedure

```
PRAGMA table_info(model_evaluations)        -- is the column already nullable?
  → yes, or column absent  → return False, touch nothing
PRAGMA foreign_keys                         -- remember the caller's setting
conn.commit()                               -- a PRAGMA is a no-op in a transaction
PRAGMA foreign_keys=OFF                     -- only if it was on
BEGIN IMMEDIATE
  DROP TABLE IF EXISTS model_evaluations_rebuild
  CREATE TABLE model_evaluations_rebuild (…nullable…)   -- same constant as the live DDL
  shared := columns present in BOTH tables   -- read back, never hand-written
  before := COUNT(*) FROM model_evaluations
  INSERT INTO model_evaluations_rebuild (shared) SELECT shared FROM model_evaluations
  copied := COUNT(*) FROM model_evaluations_rebuild
  if copied != before: raise  → ROLLBACK
  DROP TABLE model_evaluations
  ALTER TABLE model_evaluations_rebuild RENAME TO model_evaluations
  recreate both indexes (shared helper)
  PRAGMA foreign_key_check(model_evaluations)   -- scoped to this table
  if problems: raise  → ROLLBACK
COMMIT
PRAGMA foreign_keys=ON                      -- restore whatever the caller had
```

### 3.4 How each required property is met

| Requirement | How | Evidence |
|---|---|---|
| Column becomes nullable | rebuild from the same constant used for a clean create | `test_initialization_migrates_it` |
| Every row and its 0/1 value preserved | explicit column-list copy, verified by row count inside the transaction | `test_every_column_of_every_row_is_preserved`, `test_the_zero_and_one_values_keep_their_meaning`, `test_no_rows_are_lost_at_scale` (502 rows) |
| PK, FKs, indexes, triggers, constraints, other columns preserved | PK is in the DDL; indexes recreated by the shared helper; no FKs/triggers/views exist to preserve; other columns compared field by field | `test_only_the_one_constraint_changes`, `test_the_primary_key_survives`, `test_both_indexes_survive`, `test_the_index_still_covers_the_migrated_column` |
| Idempotent, safe to run repeatedly | first check returns `False` once nullable — no transaction is even opened | `test_the_migration_is_…`/`test_initialization_can_be_run_repeatedly` (3×), `test_the_helper_reports_that_it_migrated`, `test_repeated_initialization_does_not_touch_a_null` |
| Transactional, correct FK handling | single `BEGIN IMMEDIATE` … `COMMIT`, `ROLLBACK` on any exception; `PRAGMA foreign_keys` read, disabled and **restored to the caller's value** | `test_foreign_key_enforcement_is_restored`, `test_enforcement_left_off_stays_off`, `test_an_uncommitted_write_does_not_break_the_migration` |
| No destructive or lossy intermediate state | the old table is dropped only after the copy has been counted and verified; a crashed earlier attempt is cleaned by `DROP TABLE IF EXISTS` before the copy, so stale rows cannot be carried forward | `test_a_stale_rebuild_table_does_not_corrupt_the_copy`, `test_no_temporary_table_is_left_behind` |
| Works on a clean database | the `CREATE TABLE` already declares the column nullable, and the migration is a no-op | `TestCleanDatabase` (4 tests) |
| Works on an old database | the rebuild path | `TestOldDatabaseIsMigrated` (4 tests) |

Two further guards worth naming:

- **`PRAGMA foreign_key_check` is scoped to the table** (`foreign_key_check(model_evaluations)`),
  not the whole database. An unrelated pre-existing violation elsewhere
  must not abort a rebuild that is itself correct.
- **The copied column list is read back from both tables** rather than
  written out in the migration, so it cannot disagree with either. A
  column an older database never had simply keeps the new table's value.

---

## 4. Existing-data preservation evidence

### 4.1 The published database really does need this — VERIFIED

Read **read-only** (`mode=ro`) from the verified backup
`marketlens-db-latest-after-manual-run-2026-10-31.db`, not from the
production database or the release asset:

```
beats_all_baselines    INTEGER  NOT NULL  default='0'
rows            : 14
by verdict      : {0: 14}
indexes         : idx_evals_beats, idx_evals_model, sqlite_autoindex_model_evaluations_1
```

So the live table still carries the old definition, holds 14 evaluation
rows, and every one of them is `0`.

### 4.2 Those 14 zeros are genuine measurements, not masked `None`s — INFERRED

A masked `None` could never have reached the table: the historical code
raised `TypeError` *before* the `INSERT` executed, so a run that produced
`None` wrote nothing at all. Every stored `0` therefore came from an
evaluation that really was compared to its baselines and really lost —
which `src/adaptive/model_inventory.py` independently documents ("it loses
to the historical-mean and majority-class baselines on MAE"). The
migration preserves them as `0`, which is the truth, and nothing in the
existing data needs reinterpreting.

### 4.3 Negative control — both defects were real, and both needed fixing

Run in the scratchpad against throwaway in-memory databases, touching no
repository file:

```
1. the historical expression, int(evaluation.beats_all_baselines):
   TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'
2. preserving None against the historical NOT NULL column:
   sqlite3.IntegrityError: NOT NULL constraint failed: model_evaluations.beats_all_baselines
3. preserving None against the migrated nullable column:
   stored value: None   counted by 'WHERE beats_all_baselines = 0': 0
```

Line 1 reproduces the reported exception **verbatim**. Line 2 proves the
Python-only fix would not have been a fix. Line 3 proves the pair works
and that a NULL is not counted as a loss.

---

## 5. Tests added and exact results

### 5.1 New file — `tests/data_access/test_model_evaluations_nullability.py` (26 tests)

Temporary SQLite files only; the pre-fix DDL is copied into the test as a
fixed historical fixture so it stays correct even if the live declaration
changes again.

```
PYTHONPATH=src python -m unittest tests.data_access.test_model_evaluations_nullability -v
…
Ran 26 tests in 8.963s
OK
```

| Class | Tests |
|---|---|
| `TestCleanDatabase` | column nullable from the start; no default; migration reports nothing to do; all three states storable |
| `TestOldDatabaseIsMigrated` | **the old schema really rejects NULL** (the premise); initialization migrates it; NULL storable afterwards; helper returns True then False |
| `TestExistingDataSurvives` | every column of every row preserved; 0 and 1 keep their meaning; an existing 0 is still found by the detector query; **a NULL is not counted as a loss**; 502 rows survive |
| `TestStructureSurvives` | only the one constraint changes (every other column compared field by field); PK survives and still rejects duplicates; both indexes survive; the index still covers the migrated column; no temp table left behind; `integrity_check` = ok and `foreign_key_check` empty; FK enforcement restored when on **and** left off when off; the other Phase 9 tables still created |
| `TestIdempotency` | initialization run 3× leaves data unchanged; repeated initialization does not touch a NULL; a stale rebuild table does not corrupt the copy; an uncommitted caller write does not break the migration |

### 5.2 New class — `tests/scripts/test_train_models.py::TestPersistedBaselineVerdict` (10 tests)

```
PYTHONPATH=src python -m unittest tests.scripts.test_train_models.TestPersistedBaselineVerdict -v
…
Ran 10 tests in 3.603s
OK
```

| Test | Requirement |
|---|---|
| `test_true_is_stored_as_one` | Part 3 (1) |
| `test_false_is_stored_as_zero` | Part 3 (2) |
| `test_none_is_stored_as_sql_null` | Part 3 (3) |
| `test_no_usable_baseline_comparison_stores_null` | Part 3 (4) — comparisons present, `model_score=None` on all of them, `metrics == {}`, `abstention_rate == 1.0`: the 2026-10-28 shape |
| `test_no_usable_test_observations_stores_null` | Part 3 (5) — no comparisons at all, `abstention_rate is None`, the engine's note carried through |
| `test_an_unavailable_verdict_is_not_reported_as_a_loss` | the detector query returns 0 rows |
| `test_a_real_loss_is_still_reported_as_a_loss` | the counterpart: NULL must not swallow a measured defeat |
| `test_persisting_an_unjudgeable_evaluation_does_not_raise` | the regression itself — guards against both `TypeError` and `IntegrityError` |
| `test_the_model_row_is_written_alongside` | an attempt that could not be judged still happened; its record survives |
| `test_small_sample_is_still_written_as_an_integer` | the neighbouring `int()` was not disturbed |

These build the `ModelEvaluation` directly instead of training a model.
That is both a restriction (no training was run) and a design choice: the
three states are properties of `ModelEvaluation`, so constructing one is
enough to pin what persistence does with it. **Limitation, stated plainly:**
these tests do not prove that the *engine* produces such an evaluation —
that is covered separately by
`tests/modeling/test_modeling.py::test_no_baselines_means_the_result_is_uninterpretable`,
which already existed.

**One fixture correction during development, recorded for honesty.** The
first version of `test_no_usable_baseline_comparison_stores_null` failed —
my helper attached `metrics={"mae": 0.01}` whenever any comparison existed,
including comparisons that were meant to be unusable. That is a state the
engine cannot produce: the primary metric is what gives a comparison its
`model_score`. The helper now derives `metrics` from whether any
comparison has a usable `model_score`. **The production code was correct;
the test fixture was wrong.**

### 5.3 Related modules — all green

```
tests.data_access                   Ran  54 tests in 11.121s  OK
tests.scripts.test_train_models     Ran  30 tests in 17.696s  OK
tests.modeling                      Ran 142 tests in  9.636s  OK
tests.autoresearch                  Ran 132 tests in 16.414s  OK
tests.outcomes                      Ran 134 tests in  4.822s  OK
tests.test_dashboard_model_status   Ran  15 tests in  0.036s  OK
                                        ---
                                        507 tests, 0 failures, 0 errors
```

These cover every consumer identified in section 6: the autoresearch
detector that reads `= 0`, the model quality gate, inference, selection,
the outcomes comparison API and the dashboard model-status panel.

**Disclosure:** running the *whole* of `tests/scripts/test_train_models.py`
and `tests/modeling/` executes the repository's pre-existing end-to-end
tests, which fit tiny synthetic models inside temporary databases. No
production data, provider or workflow is involved, and no model is
promoted. The ten tests added here train nothing.

### 5.4 Full offline suite

```
PYTHONPATH=src python -m unittest discover -s tests -t .
```

**Still running when this report was written** — it exceeded a
ten-minute foreground budget and was moved to the background. It is the
same command CI runs. The 507 targeted tests above are the relevant
subset and all pass. **This line is the one unverified item in this
report**; section 7 carries it as an open risk.

---

## 6. Compatibility review (Part 4) — VERIFIED

| Consumer | Reads | NULL-safe? |
|---|---|---|
| `src/autoresearch/observations.py:397` | `WHERE beats_all_baselines = 0` | **Yes.** SQL `NULL = 0` is unknown, so a NULL row is not selected and is not reported as a loss. Pinned by two tests |
| `src/adaptive/model_inventory.py:358` | the column, via `bool(beats) if beats is not None else None` | **Yes — it was already written for NULL.** The reader expected a state the schema forbade |
| `src/dashboard.py:5622` | the column, rendered in JS | **Yes — it already renders three states:** `beats ? 'bate baseline' : (beats === 0 ? 'nu bate baseline' : 'fara baseline — nejudecabil')`. The front end has been able to display "unjudgeable" all along |
| `src/outcomes/api.py:302` | the column, passed through untransformed as `"beats_all_baselines": row[4]` | **Yes.** `None` propagates as `None`; no arithmetic or truth test |
| `src/modeling/selection.py:311` | **not the column** — it rebuilds a `ModelEvaluation` from `model_baseline_comparisons` and recomputes the property | **Unaffected.** The gate never read the stored integer |
| `src/modeling/promotion.py:108` | writes `model_promotions`, whose column is already nullable | **Unaffected** |

**No gate is weakened — VERIFIED.** The deployability gate is
`evaluation.is_deployable is True`, and `is_deployable` returns `None` the
moment `beats_all_baselines` is `None`. An unjudgeable evaluation therefore
cannot pass; it does not even reach the "passes the gate" branch. Promotion
remains reachable only from `scripts/promote_model.py`, which nothing here
touches. No model was promoted or qualified by this work.

**A reinforcing point:** both dashboard queries and `outcomes/api.py` use
`LEFT JOIN model_evaluations`, so these readers could *already* receive
`NULL` for this column whenever a trained model has no evaluation row.
NULL is not a new possibility for any consumer — it is a possibility they
were already handling, which the schema had been preventing the writer from
expressing.

---

## 7. Risks and unresolved issues

| # | Item | Severity | Note |
|---|---|---|---|
| R1 | **Full offline suite not yet confirmed** | Medium | Section 5.4. 507 targeted tests pass, including every identified consumer, but the whole-suite result is outstanding. Confirm before merging |
| R2 | The migration runs inside `initialize_model_schema`, which calls `conn.commit()` before opening its transaction | Low | A caller with uncommitted *other* work would have it committed early. Pre-existing contract: `initialize_model_schema` already ended with an unconditional `conn.commit()`, so the function has always committed the caller's work. Covered by `test_an_uncommitted_write_does_not_break_the_migration` |
| R3 | The migration rewrites the table on first run against the production database | Low | 14 rows. It runs inside one transaction, verifies the copy count before dropping anything, and rolls back on any error. A verified backup exists (`docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md`) |
| R4 | `DEFAULT 0` removed as well as `NOT NULL` | Low | Deliberate, justified in 2.2, and reversible in one word. Both insert sites name every column, so nothing exercises the default |
| R5 | The new tests do not prove the *engine* emits an unjudgeable evaluation | Low | By design — training was out of bounds. Existing `tests/modeling` coverage closes that side |
| R6 | Whether the data condition that triggered 2026-10-28 still holds | Open | Needs the production database, which was out of bounds. Stage 8 was skipped in the green manual run #17, so #17 says nothing about it. The fix makes the stage survive the condition either way |
| R7 | Runs #11–#15 | Open | Still unattributed; their logs were never readable. Nothing here claims they share this cause |
| R8 | `sqlite3` version behaviour | Low | Developed and tested on SQLite 3.49.1 (Python 3.12). `ALTER TABLE … RENAME TO` semantics relied on here are ≥ 3.25; CI and the runners use Python 3.12 |

---

## 8. Files modified

| File | Change | Lines |
|---|---|---|
| `scripts/train_models.py` | the one-line fix plus its comment | +9 −1 |
| `src/data_access/model_schema.py` | nullable DDL as a shared constant, index helper, guarded migration | +143 −20 |
| `tests/scripts/test_train_models.py` | new `TestPersistedBaselineVerdict` (10 tests), three imports, one sentinel | +203 −1 |
| `tests/data_access/test_model_evaluations_nullability.py` | **new** — 26 migration and nullability tests | +349 |
| `docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md` | **new** — this report | — |

`git diff --stat origin/main -- scripts src tests` →
**3 files changed, 348 insertions(+), 22 deletions(−)**, plus the two new
files. Nothing else is modified: `git status` shows no change under
`research/`, `config/`, `data/` or `docs/PHASE_25_9*`.

---

## 9. Commands used

```
# baseline check — the files match origin/main before editing
git rev-parse origin/main:<file> vs git hash-object <file>      # identical ×3

# dependency inspection, before designing the migration
grep -rn "REFERENCES model_evaluations" src/                     # empty
grep -rn "CREATE TRIGGER\|CREATE VIEW" src/                      # empty
grep -rn "INSERT INTO model_evaluations" src/ scripts/ tests/    # two sites
grep -rn "beats_all_baselines" src/ scripts/ tests/              # all consumers

# syntax
python -I -m py_compile scripts/train_models.py src/data_access/model_schema.py

# tests
PYTHONPATH=src python -m unittest tests.data_access.test_model_evaluations_nullability -v
PYTHONPATH=src python -m unittest tests.scripts.test_train_models.TestPersistedBaselineVerdict -v
PYTHONPATH=src python -m unittest discover -s tests/<module> -t .     # ×6
PYTHONPATH=src python -m unittest discover -s tests -t .              # full suite, backgrounded

# negative control and real-shape check (scratchpad, read-only)
python -I negative_control.py          # in-memory databases only
python -I inspect_backup.py            # backup opened with mode=ro

# change surface
git status --porcelain
git diff --stat origin/main -- scripts src tests
git diff origin/main -- src/data_access/model_schema.py
```

---

## 10. Final status

### FIXED

Both halves of the defect are addressed, and each claim is backed by a
test that fails against the old behaviour:

- `True → 1`, `False → 0`, `None → SQL NULL`, using the convention already
  established in `src/modeling/promotion.py`. No default-to-zero anywhere.
- The column is nullable on a clean database, and an existing database is
  migrated by a guarded, transactional, idempotent rebuild that preserves
  every row, both 0/1 values, the primary key, both indexes and every other
  column definition — verified column by column and at 502 rows.
- 36 new tests, all passing; 507 tests across every affected module,
  all passing.
- Every consumer handles NULL; two of them (`model_inventory.py`,
  `dashboard.py`) were **already written for it**. No qualification or
  promotion gate is weakened — the gate never read this column, and
  `is_deployable` already treats `None` as "cannot be judged".

**One qualification on "FIXED":** the full offline suite was still running
when this was written (R1). The targeted 507 tests cover every consumer
identified, but the whole-suite result should be confirmed before this is
merged.

Nothing is committed or pushed. The working tree is ready for review.

---

## 11. Recommended next action

**Confirm the full offline suite is green, then review and commit the four
code/test files as one change.** The suite is already running; the command
to reproduce it is `PYTHONPATH=src python -m unittest discover -s tests -t .`,
which is exactly what the `Tests` workflow runs, so a green local result
predicts a green CI run.

When you commit, the one decision worth making consciously is R4 — whether
to keep `DEFAULT 0` removed (recommended, and justified in 2.2) or restore
it for a strictly minimal schema delta. Everything else in this change is
forced by the defect.

After merging, the Train models stage will survive the 2026-10-28 data
condition rather than failing silently behind `continue-on-error: true`. It
will record an unjudgeable evaluation as unjudgeable — which is also the
first time that state becomes visible in the dashboard panel that has been
ready to display it all along.
