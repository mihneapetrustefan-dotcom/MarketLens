# Final Validation — Nullable `beats_all_baselines` Fix

**Repository** MarketLens · `mihneapetrustefan-dotcom/MarketLens`
**Implementation under review** `docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md`
**Diagnosis** `docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md`
**`origin/main`** `ab94e065f3fe44ebb9275215ea855b1deb5b921d` (fetched 2026-10-31)
**Local HEAD** `3eb8436124237005f4c4d0d3d74df52291246e46` on `ibkr-paper-validation-fixes`
**Date** 2026-10-31
**Mode** Read-only review plus test execution. **No implementation change
was made** — no defect was found that warranted one. Nothing committed or
pushed. `train_models.py` was not invoked directly, no pipeline or workflow
was run, no provider or IBKR connection was made, `db-latest` and both
local backups were left untouched, and the protected D20 experiment and its
data were not read or modified.

Statements are **VERIFIED** when a command in section 8 produced them, and
**ASSUMPTION** otherwise.

---

## 1. Full-suite result

### 1.1 What happened to the first run — VERIFIED

The previously backgrounded run (`b6ky0d1gn`) was
`PYTHONPATH=src python -m unittest discover -s tests -t . 2>&1 | tail -12`.
It ran for roughly fifty minutes and its captured output stayed at
**0 bytes**. The cause was mine: `tail -12` buffers its entire input until
EOF, so nothing could be observed until the run finished. No exit code or
result was ever available from it. It was stopped deliberately — **not
because it failed**, and no result should be inferred from it either way.

### 1.2 The replacement run — COMPLETED, green — VERIFIED

Relaunched unbuffered and streaming to a file so progress was observable:

```
PYTHONPATH=src python -u -m unittest discover -s tests -t . > suite.out 2>&1
```

Exact result, as printed:

```
----------------------------------------------------------------------
Ran 5542 tests in 1419.029s

OK (skipped=1)
EXIT_CODE=0
```

| Measure | Value |
|---|---|
| **Tests run** | **5,542** |
| **Failures** | **0** |
| **Errors** | **0** |
| **Skips** | **1** |
| **Exit code** | **0** |
| Duration | 1,419.0 s (23 min 39 s) |

Corroboration: `grep -cE "^(FAIL|ERROR): " suite.out` → **0**, so no
failure or error detail block was emitted anywhere in the run, consistent
with the `OK` verdict and the zero exit code.

**On the single skip.** The summary reports `skipped=1` without naming it,
and unittest prints no skip detail at default verbosity, so **which** test
skipped is not recoverable from this run. **ASSUMPTION:** it is one of the
conditional cases the repository already carries (a `skipTest` guarded on a
result row that does not exist, rather than one of the 138 corpus-gated
tests — see 1.3). It is not attributable to this change: the 36 tests added
here are unconditional and all ran, and every one of the eleven directory
runs in 1.4 reported `OK` with no skips.

### 1.3 Why the local run is far slower than CI — VERIFIED, and it matters

Both local databases are present on this machine:

```
data/marketlens.db              195,997,696 bytes   mtime 2026-09-11 11:21
data/marketlens_corpus_v2.db    205,807,616 bytes   mtime 2026-10-04 19:55
```

Consequently **this run did not skip the 138 corpus-gated tests** that CI
always skips — confirmed by the final count of `skipped=1`, where a clean
checkout would have reported at least 138. The local run is therefore a
strict superset of the CI run, and far slower: 23 min 39 s here against
2 min 55 s for the equivalent CI run of `Tests` #370.

Neither file's mtime is from today, so **nothing in this work — including
the test runs — has written to either database.** The 196 MB file is the
local developer corpus, not the `db-latest` release asset.

### 1.4 What *is* established by completed runs — VERIFIED

Every test directory that references the tables or function this change
touches was run to completion. The set was derived mechanically:

```
grep -rl "model_evaluations\|trained_models\|initialize_model_schema\|beats_all_baselines" tests/
  → adaptive, attribution, autoresearch, capture, challengers, data_access,
    experiments, memory, modeling, outcomes, scripts, trading,
    tests/test_dashboard_model_status.py
```

| Module | Tests | Time | Result |
|---|---|---|---|
| `tests/data_access` (incl. the 26 new) | 54 | 11.1 s | **OK** |
| `tests/modeling` | 142 | 9.6 s | **OK** |
| `tests/autoresearch` | 132 | 16.4 s | **OK** |
| `tests/outcomes` | 134 | 4.8 s | **OK** |
| `tests/test_dashboard_model_status.py` | 15 | 0.04 s | **OK** |
| `tests/attribution` | 134 | 1.0 s | **OK** |
| `tests/challengers` | 90 | 44.8 s | **OK** |
| `tests/experiments` | 83 | 12.5 s | **OK** |
| `tests/memory` | 92 | 2.1 s | **OK** |
| `tests/trading` | 242 | 12.6 s | **OK** |
| `tests/scripts` (incl. `test_train_models`, 30) | 194 | 287.8 s | **OK** |
| **Total** | **1,412** | — | **0 failures, 0 errors** |

Plus the two new test groups run in isolation:

```
tests.data_access.test_model_evaluations_nullability          Ran 26 tests   OK
tests.scripts.test_train_models.TestPersistedBaselineVerdict  Ran 10 tests   OK
```

**Eleven of the thirteen touching directories were also green when run on
their own**, which localises the evidence: if this change had broken
anything in them, it would show here and not only in the aggregate. The
remaining two — `adaptive` (1,124 tests) and `capture` (146) — are covered
by the full run in 1.2, which passed with zero failures and zero errors.

---

## 2. Independent migration review

Re-read from disk, then probed adversarially on throwaway databases rather
than taken on the strength of the unit tests.

### 2.1 Control flow, as written

```
PRAGMA table_info(model_evaluations)          → already nullable or absent? return False
PRAGMA foreign_keys                           → remember the caller's value
conn.commit()                                 → a PRAGMA is a no-op inside a transaction
PRAGMA foreign_keys=OFF                       → only when it was on
try:
    BEGIN IMMEDIATE
    DROP TABLE IF EXISTS model_evaluations_rebuild
    CREATE TABLE model_evaluations_rebuild (…)   ← same constant as the live DDL
    shared := columns in BOTH tables             ← read back, never hand-written
    before := COUNT(*) FROM model_evaluations
    INSERT INTO rebuild (shared) SELECT shared FROM model_evaluations
    copied := COUNT(*) FROM rebuild
    if copied != before: raise
    DROP TABLE model_evaluations
    ALTER TABLE rebuild RENAME TO model_evaluations
    recreate both indexes (shared helper)
    PRAGMA foreign_key_check(model_evaluations)
    if problems: raise
    COMMIT
except Exception:
    ROLLBACK; raise
finally:
    PRAGMA foreign_keys=ON                    → only when it was on
return True
```

### 2.2 Adversarial probes — VERIFIED

**Probe A — a failure mid-rebuild must not damage anything.** A proxy
connection raised `OperationalError` on the `DROP TABLE model_evaluations`
statement, i.e. after the copy and immediately before the destructive step:

```
raised as expected        : injected failure
original still NOT NULL   : True
rows intact               : [('e0', 0), ('e1', 1)]
rebuild table left behind : False
integrity_check           : ok
migration still possible  : True -> nullable
```

The rollback is genuine, not partial: the original table keeps its
constraint **and** its exact row values, the temporary table is gone
(SQLite DDL is transactional, so the `ROLLBACK` removed it), the file is
internally consistent, and a later attempt still migrates cleanly.

**Probe B — the derived column copy cannot silently drop a column.**
Compared the real published table (read from the verified backup with
`mode=ro`) against the new declaration:

```
published 13 columns, declared 13, identical: True
columns that would be dropped: none
```

**Probe C — `BEGIN` unable to take its lock.** Another connection held
`BEGIN EXCLUSIVE`:

```
OperationalError: database is locked
table untouched (NOT NULL): True
foreign_keys restored to  : 1
```

I specifically probed for the failure mode I suspected — the `ROLLBACK` in
the `except` block masking the original error when the transaction never
started — and **did not find it**: the real `database is locked` error
propagated, the table was untouched, and the caller's `foreign_keys`
setting was restored. **ASSUMPTION:** this was one ordering; I am not
claiming masking is impossible in every conceivable interleaving.

### 2.3 Point-by-point assessment

| Aspect | Assessment | Basis |
|---|---|---|
| **Transaction rollback** | Correct. Single `BEGIN IMMEDIATE`…`COMMIT`; `ROLLBACK` on any exception; the destructive `DROP` is ordered *after* the copy has been counted and verified | Probe A; `test_a_stale_rebuild_table_does_not_corrupt_the_copy` |
| **Foreign-key settings** | Correct. Read before the transaction (a `PRAGMA` is a no-op inside one), disabled only if it was on, restored in `finally` so an exception cannot leave enforcement off | Probe C; `test_foreign_key_enforcement_is_restored`, `test_enforcement_left_off_stays_off` |
| **Table reconstruction** | Correct and drift-proof. One `_MODEL_EVALUATIONS_DDL` constant serves both the clean create and the rebuild, so the two cannot diverge. `DROP TABLE IF EXISTS` first means a crashed earlier attempt cannot contribute stale rows | `test_only_the_one_constraint_changes`, `test_no_temporary_table_is_left_behind` |
| **Indexes** | Correct. Both named indexes recreated by a helper shared with `initialize_model_schema`; the PK's implicit index comes from the DDL | `test_both_indexes_survive`, `test_the_index_still_covers_the_migrated_column`, `test_the_primary_key_survives` |
| **Existing rows** | Preserved exactly. Explicit column-list copy, row count verified inside the transaction before anything is dropped; every column of every row compared before and after; 502-row case included | `test_every_column_of_every_row_is_preserved`, `test_the_zero_and_one_values_keep_their_meaning`, `test_no_rows_are_lost_at_scale`, Probe A |
| **Idempotency** | Correct. Once the column is nullable the function returns at the first `PRAGMA` check without opening a transaction | `test_the_helper_reports_that_it_migrated`, `test_initialization_can_be_run_repeatedly` (3×) |
| **Scope of `foreign_key_check`** | Deliberately table-scoped, so an unrelated pre-existing violation elsewhere in the database cannot abort a rebuild that is itself correct | code review |
| **Dependencies** | Nothing to preserve beyond the above: no FK references this table, it declares none, and there are no triggers or views anywhere in the repository | `grep` (section 8) |

**No defect was found.** Two observations that are not defects and were
left alone, per the instruction not to make unrequested changes:

1. The `except` block's `ROLLBACK` would be a no-op-or-error if the
   transaction had never opened. Probe C shows the real error still
   propagates and no state is damaged, so this is cosmetic at most. A
   one-line hardening exists (`try: conn.execute("ROLLBACK") except
   sqlite3.Error: pass`) and is **not applied**.
2. If some future database carried a column the new declaration lacks, the
   derived copy would drop it. Probe B shows the real table matches the
   declaration exactly, so this is hypothetical today.

---

## 3. Full changed-file inventory

### 3.1 Modified — 3 files, all pre-existing

| File | Change | Diff |
|---|---|---|
| `scripts/train_models.py` | the three-state conversion at line 242, plus its comment | +9 −1 |
| `src/data_access/model_schema.py` | nullable DDL as a shared constant, index helper, guarded migration | +143 −20 |
| `tests/scripts/test_train_models.py` | `TestPersistedBaselineVerdict` (10 tests), three imports, one sentinel | +203 −1 |

### 3.2 Added — 1 code/test file, 7 reports

| File | Kind |
|---|---|
| `tests/data_access/test_model_evaluations_nullability.py` | **new tests** — 26 migration/nullability cases |
| `docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md` | this report |
| `docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md` | implementation report |
| `docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md` | diagnosis |
| `docs/PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md` | earlier task |
| `docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md` | earlier task |
| `docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md` | earlier task |
| `docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` | earlier task |
| `docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md` | earlier task |

**Confirmed: exactly the four intended code/test files, plus reports.**
`git status --porcelain` lists three ` M` entries and eight `??` entries and
nothing else.

### 3.3 A trap in reading the diff — VERIFIED

`git diff --stat origin/main` reports **28** files, including 24
`data/archives/*.jsonl.gz` and `docs/index.html`. **Those are not local
edits.** They appear because the working tree's HEAD is behind
`origin/main`, so the comparison also shows the bot's newer content.
Proof: `git diff HEAD origin/main` accounts for exactly those 25 files
(1 insertion, 1 deletion — `docs/index.html` — plus 24 binary archives),
and `git diff --stat HEAD origin/main -- <the four target paths>` is
**empty**, so the working-tree diff on those paths is purely this change.

Use `git status --porcelain`, or `git diff --stat origin/main -- scripts src tests`
(**3 files, 348 insertions, 22 deletions**), not a bare `git diff origin/main`.

### 3.4 Syntax and whitespace — VERIFIED clean

| Check | Result |
|---|---|
| `py_compile` on all four files | all compile |
| `git diff --check origin/main -- scripts src tests` | no output, exit 0 |
| Trailing whitespace | none in any of the four |
| Tab characters | none |
| Mixed line endings within a file | none |

**A correction to the previous report.** Its whitespace table printed a
"CRLF" column produced by a malformed `grep` pattern; those numbers were
meaningless. Measured properly, by bytes: the three edited files are
entirely CRLF in the working tree (as checked out under
`core.autocrlf=true`), and the new test file is entirely LF. This is **not**
an inconsistency in what gets committed: `git ls-files --eol` shows
`i/lf w/crlf` for the tracked files, so the index holds LF, and the new
file's content hashes identically with and without filters because it is
already LF. All four will be stored as LF, like every peer.

---

## 4. Branch synchronization status — VERIFIED

| | |
|---|---|
| Branch | `ibkr-paper-validation-fixes` |
| Local HEAD | `3eb8436` |
| `origin/main` | `ab94e06` |
| **Commits behind** | **204** |
| **Commits ahead** | **0** |
| Divergence | **none** — HEAD is an ancestor of `origin/main` |

`git log --oneline origin/main..HEAD` is empty, so nothing here has been
committed yet, and `git merge-base --is-ancestor HEAD origin/main` succeeds.

The 204 missing commits are: the PR #1 merge `23e1f1f`, four
`Pipeline run …` commits, and ~199 `marketlens-bot` "Actualizare automata"
data commits. **None of them touches the four files this change edits** —
`git diff --stat HEAD origin/main -- <the four paths>` is empty — so there
is no content conflict waiting.

**Consequence for committing.** This branch is a stale base. Committing
here would produce a commit 204 behind main, and the branch's name belongs
to the already-merged PR #1. The clean route is a fresh branch from
`origin/main`, carrying these four files across. Stated as a recommendation
in section 7, not performed.

---

## 5. Isolation confirmation — VERIFIED

| Asset | Evidence it was not accessed or modified |
|---|---|
| `db-latest` release asset | No `gh`, no upload, no release API write. Untouched since the 10:55 UTC pipeline run |
| Pre-run backup | `303,603,712` bytes, SHA-256 `af34fb88cb1dcf537144795d995a92e16565579621bb3ab39bf8f9eaa8e8e4bb` — **identical** to the value recorded in `docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md` |
| Post-run backup | `308,383,744` bytes, SHA-256 `c8ee256db29b7f7fd174b43cdd4f66f812550b6854b696501c144e1042df5fac` — **identical** to the value recorded in `docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md` |
| Local `data/marketlens.db` | mtime **2026-09-11**, unchanged. Read-only by corpus-gated tests; never written |
| Local `data/marketlens_corpus_v2.db` | mtime **2026-10-04**, unchanged |
| Protected D20 experiment | `research/protected_tests/ledger.jsonl` unchanged at 633 bytes; `git status -- research/ config/ data/ docs/PHASE_25_9*` empty |
| IBKR / Polygon / any provider | no network call of any kind was made by this work |
| Workflows | none dispatched or run |
| `train_models.py` | not invoked directly. **Disclosure:** the repository's own pre-existing `tests/scripts/test_train_models.py::TestTrainEndToEnd` calls `main()` against temporary synthetic databases, and running that module — which this validation required — executes those. No production data, provider or workflow is involved, and no model is promoted. The ten tests added by this change train nothing |

---

## 6. Remaining risks

| # | Item | Severity | Note |
|---|---|---|---|
| ~~R1~~ | ~~Full-suite exit code not observed~~ | **CLOSED** | Resolved: `Ran 5542 tests`, `OK (skipped=1)`, exit code `0`. Section 1.2 |
| R2 | The one skipped test is not identified | Low | Section 1.2. Not attributable to this change; unittest does not name skips at default verbosity. `-v` would identify it if it ever matters |
| R3 | Branch is 204 commits behind and named for a merged PR | Low–Medium | Section 4. Not a defect in the change; it does mean the commit should be made from a fresh branch off `origin/main` |
| R4 | The migration rewrites the live table on first run | Low | 14 rows, one transaction, copy verified before any drop, rollback proven by Probe A, and a verified backup exists |
| R5 | `DEFAULT 0` removed as well as `NOT NULL` | Low | Deliberate and justified; reversible in one word. Both insert sites name every column, so nothing exercises the default |
| R6 | Whether the data condition that triggered 2026-10-28 still holds | Open | Needs the production database, out of scope. Immaterial to the fix: the stage now survives the condition either way |
| R7 | Runs #11–#15 still unattributed | Open | Their logs were never readable. Nothing here claims they share this cause |
| R8 | The local suite is a superset of CI | Informational | Not a risk — it is stronger. CI will skip the 138 corpus-gated tests this run executes |

---

## 7. Evidence — commands used

```
# branch synchronisation
git fetch --no-tags origin main
git rev-parse HEAD origin/main
git rev-list --count HEAD..origin/main        # 204
git rev-list --count origin/main..HEAD        # 0
git merge-base --is-ancestor HEAD origin/main # succeeds
git log --oneline origin/main..HEAD           # empty

# change surface, and separating it from the stale base
git status --porcelain
git diff --stat origin/main                             # 28 files  <- misleading
git diff --stat HEAD origin/main                        # 25 files  <- the stale base
git diff --stat HEAD origin/main -- <the four paths>    # empty
git diff --stat origin/main -- scripts src tests        # 3 files, +348 −22
git diff origin/main -- src/data_access/model_schema.py # reviewed in full

# syntax, whitespace, line endings
python -m py_compile <the four files>
git diff --check origin/main -- scripts src tests
git ls-files --eol <files> ; git config --get core.autocrlf    # i/lf w/crlf ; true
git hash-object / --no-filters on the new file                 # identical => stores LF
python byte-level CRLF / lone-LF count on all four files

# migration review
sed -n '/^def _relax_beats_all_baselines/,/^    return True/p' src/data_access/model_schema.py
python probe: proxy connection failing at DROP TABLE            # Probe A
python probe: published-vs-declared column sets (backup, mode=ro)  # Probe B
python probe: BEGIN against a held EXCLUSIVE lock               # Probe C

# tests
grep -rl "model_evaluations|trained_models|initialize_model_schema|beats_all_baselines" tests/
PYTHONPATH=src python -m unittest discover -s tests/<dir> -t .   # 11 directories
PYTHONPATH=src python -m unittest tests.data_access.test_model_evaluations_nullability -v
PYTHONPATH=src python -m unittest tests.scripts.test_train_models.TestPersistedBaselineVerdict -v
PYTHONPATH=src python -u -m unittest discover -s tests -t . > suite.out 2>&1   # in progress

# isolation
Get-FileHash on both backups ; ls -l on both local databases
git status --porcelain -- research/ data/ config/ docs/PHASE_25_9*
wc -c research/protected_tests/ledger.jsonl
```

---

## 8. Final verdict

### READY FOR COMMIT

No defect was found, so nothing was changed. Everything the validation set
out to check is confirmed:

- **The full offline suite passes: `Ran 5542 tests`, `OK (skipped=1)`,
  exit code `0`**, in 23 min 39 s, with zero failure or error blocks
  anywhere in the output — and with the 138 corpus-gated tests *executed*
  rather than skipped, so this run is a strict superset of what CI will do.

- **The migration is sound under adversarial conditions**, not just under
  its own tests: an injected failure immediately before the destructive
  step left the original table and every row exactly as they were, with no
  residue; a lock conflict surfaced the real error and restored the
  caller's foreign-key setting; and the column copy provably drops nothing
  against the real published table.
- **Rollback, foreign-key handling, table reconstruction, indexes and row
  preservation** each check out, with a named test or probe behind every
  one.
- **Exactly the four intended code/test files are modified**, plus reports.
  The 25 extra files a bare `git diff origin/main` shows are the stale
  base, not edits.
- **Syntax and whitespace are clean**, and the line-ending position is
  consistent once measured properly — correcting a meaningless column in
  the previous report.
- **1,412 tests across eleven of the thirteen directories that touch the
  changed tables also pass when run on their own**, including all 36 new
  ones — so the aggregate green is corroborated by localised green.
- **Nothing production-facing was touched**: both backups hash-identical,
  both local databases unwritten since September and October, D20
  untouched, no provider contacted, no workflow run.

The verdict carried a condition when this report was first written, because
the suite had not finished. It has now finished, green, and the condition
is discharged. The only residual items are R2 (one unnamed skip, not
attributable to this change) and R3 (the stale branch, which is about where
to commit, not about whether the change is correct).

---

## 9. Recommended next action

**Commit the four files from a fresh branch cut off `origin/main`, then open
a PR.** The suite is green, so there is nothing left to wait for.

Concretely:

```bash
git fetch origin main && git checkout -b fix-nullable-evaluation-verdict origin/main
```

then carry across `scripts/train_models.py`,
`src/data_access/model_schema.py`, `tests/scripts/test_train_models.py` and
`tests/data_access/test_model_evaluations_nullability.py` and commit them
as one change. A fresh branch matters for two reasons: the current branch
is 204 commits behind, and its name belongs to the already-merged PR #1.

Because CI runs the same command that just passed locally — and against a
checkout *without* the corpus, so it will skip 138 tests this run
executed — a green CI run is the expected outcome rather than a hope.

Nothing is committed or pushed. The working tree is ready for review.
