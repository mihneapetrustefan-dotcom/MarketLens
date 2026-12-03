# Commit and Push — Nullable `beats_all_baselines` Fix

**Repository** MarketLens · `mihneapetrustefan-dotcom/MarketLens`
**Branch** `fix-nullable-evaluation-verdict`
**Commit** `8c5ab63f6ed61eec4f93e19d56a0c62396143c94`
**Date** 2026-10-31
**Authorisation** The user explicitly authorised one commit and a push to
this feature branch, and explicitly confirmed that keeping
`model_evaluations.beats_all_baselines` nullable **and** keeping the removal
of `DEFAULT 0` is intentional and semantically correct.
**Scope honoured** One commit, four files, one push to the feature branch.
**No pull request was opened.** Nothing was amended, squashed, rewritten or
force-pushed; nothing was pushed to `main`; nothing was merged. No report
was committed. No model training or evaluation was run, no pipeline script
or workflow was executed, no production database or either backup was
accessed, no provider was contacted, and the protected D20 experiment and
its data were left untouched.

All statements below are **VERIFIED** by a command whose output is quoted.

---

## 1. Branch and base

| | |
|---|---|
| Branch | **`fix-nullable-evaluation-verdict`** — confirmed before staging |
| Base | **`origin/main` = `ab94e065f3fe44ebb9275215ea855b1deb5b921d`** |
| Base re-confirmed by | `git fetch --no-tags origin main` immediately before committing — `origin/main` was still `ab94e06` |
| Commit's parent | `ab94e065f3fe44ebb9275215ea855b1deb5b921d` — **identical to the base**, so the commit sits directly on the latest `origin/main` with no merge and no intermediate |
| Commits on the branch | **1** |

### Pre-commit integrity check

Each of the four files was hashed and compared against the value recorded
when the implementation passed its 5,542-test validation:

| File | SHA-256 (first 16) | Result |
|---|---|---|
| `scripts/train_models.py` | `1b749a22b9c64934` | **MATCH** |
| `src/data_access/model_schema.py` | `9bebf8c36ecb61a0` | **MATCH** |
| `tests/scripts/test_train_models.py` | `deb2e7d41c05329c` | **MATCH** |
| `tests/data_access/test_model_evaluations_nullability.py` | `00ddf9b56c2f07f8` | **MATCH** |

So what was committed is byte-for-byte what was validated. **No defect was
found, so no file was modified.**

---

## 2. The four committed files

```
M	scripts/train_models.py
M	src/data_access/model_schema.py
A	tests/data_access/test_model_evaluations_nullability.py
M	tests/scripts/test_train_models.py
```

`git show --name-only` reports a file count of **4** — exactly the four
authorised paths, three modified and one added.

```
 scripts/train_models.py                            |  10 +-
 src/data_access/model_schema.py                    | 157 +++++++-
 tests/data_access/test_model_evaluations_nullability.py | 419 ++++++++++++++
 tests/scripts/test_train_models.py                 | 203 +++++++++-
 4 files changed, 767 insertions(+), 22 deletions(-)
```

### The change at the heart of it

```diff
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

plus, in `src/data_access/model_schema.py`: the column declared
`beats_all_baselines  INTEGER` (nullable, **no `DEFAULT 0`** — retained as
authorised), the table DDL extracted into one shared constant, the indexes
moved into a shared helper, and the guarded transactional migration
`_relax_beats_all_baselines` that rebuilds an existing table to drop the
`NOT NULL`.

---

## 3. Commit SHA and message

| | |
|---|---|
| **SHA** | **`8c5ab63f6ed61eec4f93e19d56a0c62396143c94`** |
| Short | `8c5ab63` |

Message, verbatim:

```
Fix nullable model evaluation persistence

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>
```

The subject is exactly the one specified. The `Co-Authored-By` trailer is
this session's required attribution and matches the convention of the two
preceding commits on this work, `0746464` and `3eb8436`, which carry the
same trailer. No body was invented beyond it.

---

## 4. Staging verification — the gate that had to pass

Only the four paths were staged, with an explicit pathspec rather than
`git add -A`. The staging set was then checked against the expected list,
with instructions to unstage everything and stop on any mismatch:

```
git diff --cached --name-only
  scripts/train_models.py
  src/data_access/model_schema.py
  tests/data_access/test_model_evaluations_nullability.py
  tests/scripts/test_train_models.py

PASS - exactly the four intended paths are staged (4 files)
```

A category sweep over the staged set confirmed nothing forbidden was
included:

| Pattern | Staged | |
|---|---|---|
| `docs/` | 0 | OK |
| `data/` | 0 | OK |
| `config/` | 0 | OK |
| `research/` | 0 | OK |
| `*.gz` | 0 | OK |
| `*.db` | 0 | OK |
| `*.md` | 0 | OK |
| `*.yml` | 0 | OK |
| `.gitignore` | 0 | OK |
| `.gitattributes` | 0 | OK |

No report, database, configuration file, news archive, workflow file,
protected-experiment file or unrelated file was staged or committed.

---

## 5. Test results

The 36 new regression tests were re-run immediately before staging, on this
branch:

```
tests.data_access.test_model_evaluations_nullability          Ran 26 tests in 2.485s  OK
tests.scripts.test_train_models.TestPersistedBaselineVerdict  Ran 10 tests in 0.905s  OK
```

Carried forward from the validation that this commit implements, unchanged
because the files are byte-identical:

| Scope | Result |
|---|---|
| Full offline suite (`unittest discover -s tests -t .`) | **5,542 tests, 0 failures, 0 errors, 1 skip, exit code 0** |
| Targeted — the 11 directories referencing the changed tables, on this branch | **1,412 tests, 0 failures, 0 errors** |
| The 36 new regression tests | **OK**, three separate runs |
| `py_compile` on all four files | clean |
| `git diff --check` | clean, exit 0 |

---

## 6. Push result and remote SHA

Pushed with an explicit refspec and upstream, never a bare `git push`:

```
git push -u origin fix-nullable-evaluation-verdict

remote: Create a pull request for 'fix-nullable-evaluation-verdict' on GitHub by visiting:
remote:      https://github.com/mihneapetrustefan-dotcom/MarketLens/pull/new/fix-nullable-evaluation-verdict
To https://github.com/mihneapetrustefan-dotcom/MarketLens.git
 * [new branch]      fix-nullable-evaluation-verdict -> fix-nullable-evaluation-verdict
branch 'fix-nullable-evaluation-verdict' set up to track 'origin/fix-nullable-evaluation-verdict'
```

| | |
|---|---|
| Local `HEAD` | `8c5ab63f6ed61eec4f93e19d56a0c62396143c94` |
| `origin/fix-nullable-evaluation-verdict` | `8c5ab63f6ed61eec4f93e19d56a0c62396143c94` |
| **Match** | **Yes** — verified after a read-only fetch of the remote branch |
| Remote branch | **newly created** (`* [new branch]`), so nothing existing was overwritten |
| Force-push | **not used** |
| `origin/main` after the push | `ab94e065f3fe44ebb9275215ea855b1deb5b921d` — **unchanged** |

### The upstream hazard is resolved

The previous report flagged that `git checkout -b … origin/main` had left
this branch tracking `main`, so a bare push was mis-aimed. The explicit
push corrected it:

```
git rev-parse --abbrev-ref @{upstream}   → origin/fix-nullable-evaluation-verdict
branch.fix-nullable-evaluation-verdict.merge → refs/heads/fix-nullable-evaluation-verdict
```

A bare `git push` from this branch now targets the feature branch, not
`main`.

### No CI has run yet — expected, not a problem

`.github/workflows/tests.yml` triggers on `push: branches: [main]` and on
`pull_request`. A push to a feature branch matches neither, and the API
confirms **zero** workflow runs on `fix-nullable-evaluation-verdict`; the
most recent `Tests` run is still #371 on `main`. **CI will run when the
pull request is opened**, which is the next step and deliberately not taken
here.

---

## 7. Reports were not committed — VERIFIED

All nine Markdown reports remain **untracked**:

```
?? docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md
?? docs/PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md
?? docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md
?? docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md
?? docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md
?? docs/TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md
?? docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md
?? docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md
?? docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md
```

None is in the commit (`*.md` staged count: 0), none was deleted, and none
was overwritten. This report is the tenth and is likewise untracked.

---

## 8. Final working-tree state

| Check | Result |
|---|---|
| Branch | `fix-nullable-evaluation-verdict` at `8c5ab63`, tracking `origin/fix-nullable-evaluation-verdict`, in sync |
| Staging area | **empty** — `git diff --cached --name-only` returns nothing |
| Unstaged changes | **none** — `git diff --name-only` returns nothing; the working tree matches the commit |
| Untracked | the ten reports, and nothing else |
| `research/`, `data/`, `config/`, `docs/PHASE_25_9*` | unchanged; `research/protected_tests/ledger.jsonl` still 633 bytes — **D20 untouched** |
| Other branches | `ibkr-paper-validation-fixes` still at `3eb8436`; local `main` untouched |

---

## 9. Errors and limitations

| # | Item | Severity | Note |
|---|---|---|---|
| 1 | `git add` warned `LF will be replaced by CRLF` for the new test file | **None — expected** | The file was written with LF; `core.autocrlf=true` stores LF in the index and checks out CRLF, which is exactly how every peer file in this repository behaves. The committed blob is LF, consistent with the rest of the tree. Predicted in the final-validation report |
| 2 | No CI result yet | Low | Section 6. By design: the workflow does not trigger on a feature-branch push. Opening the PR will run it |
| 3 | The one skipped test in the full suite is still unidentified | Low | Carried over; not attributable to this change, and the 36 new tests are unconditional |
| 4 | The migration will rewrite the live `model_evaluations` table on its first run after merge | Low | 14 rows, one transaction, copy count verified before any drop, rollback proven by an injected-failure probe, and a verified backup exists (`docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md`) |
| 5 | `DEFAULT 0` removed as well as `NOT NULL` | **Accepted by the user** | Explicitly authorised as intentional and semantically correct |

No error occurred during staging, committing or pushing. Nothing had to be
unstaged, retried or undone.

---

## 10. Final status

### COMMITTED AND PUSHED

- **Commit `8c5ab63f6ed61eec4f93e19d56a0c62396143c94`** on
  `fix-nullable-evaluation-verdict`, parented directly on `origin/main`
  `ab94e06`.
- **Exactly four files**, byte-identical to the validated implementation;
  the staging gate passed on the first attempt and the category sweep found
  nothing forbidden.
- Message exactly as specified, with the required attribution trailer.
- **Pushed as a new remote branch**; local and remote both at `8c5ab63`.
  No force-push, no push to `main`, `origin/main` unchanged.
- **No report committed**; all ten remain untracked.
- Working tree and index clean; D20 and all data, config and archive paths
  untouched.
- **No pull request opened**, as instructed.

---

## 11. Recommended next action

**Open the pull request** — `fix-nullable-evaluation-verdict` → `main` — so
that CI runs for the first time on this change:

https://github.com/mihneapetrustefan-dotcom/MarketLens/pull/new/fix-nullable-evaluation-verdict

Opening it is what triggers `.github/workflows/tests.yml` via its
`pull_request` trigger. Expect green: CI runs the same
`unittest discover -s tests -t .` that passed locally with 5,542 tests, and
it runs against a checkout **without** the local corpus, so it will skip
the 138 corpus-gated tests this machine executed — a strictly smaller set
than what already passed.

When the PR description is written, the three reports worth citing are
`docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md` (why),
`docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md` (what) and
`docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md` (evidence).

Separately, decide whether the ten reports belong in the repository. They
are untracked and were deliberately excluded from this commit; if they
should be kept, commit them on their own so this fix's diff stays four
files wide.
