# Branch Preparation — Nullable `beats_all_baselines` Fix

**Repository** MarketLens · `mihneapetrustefan-dotcom/MarketLens`
**Validation this carries forward** `docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md`
(5,542 tests, 0 failures, 0 errors, 1 skip, exit code 0)
**Date** 2026-10-31
**Mode** Branch creation and verification only. **Nothing committed, nothing
pushed, no PR opened, no merge performed.** No source logic or schema was
changed beyond the already-validated fix; no model training or evaluation
was run; no pipeline script or workflow was executed; no production
database, release asset or backup was accessed; no provider was contacted;
and the protected D20 experiment and its data were left untouched. No
report was deleted or overwritten.

Statements are **VERIFIED** when a command in this report produced them,
and **ASSUMPTION** otherwise.

---

## 1. Original branch and latest `origin/main`

| | |
|---|---|
| Original branch | `ibkr-paper-validation-fixes` |
| Its HEAD | `3eb8436124237005f4c4d0d3d74df52291246e46` |
| Read-only fetch | `git fetch --no-tags origin main` |
| **Latest `origin/main`** | **`ab94e065f3fe44ebb9275215ea855b1deb5b921d`** |
| `origin/main` tip | `ab94e06` — "Pipeline run 2026-10-31 10:55 UTC" (`marketlens-bot`), on top of `23e1f1f` "Merge pull request #1" |

`origin/main` is unchanged from the SHA the previous validation recorded,
so the base is the same one the fix was validated against.

**The original branch is preserved untouched** — `ibkr-paper-validation-fixes`
still points at `3eb8436`. Nothing was reset, deleted or rewritten.

---

## 2. New branch and base SHA

| | |
|---|---|
| **New branch** | **`fix-nullable-evaluation-verdict`** |
| **Base** | **`origin/main` = `ab94e065f3fe44ebb9275215ea855b1deb5b921d`** |
| Branch HEAD | `ab94e065f3fe44ebb9275215ea855b1deb5b921d` — identical to the base |
| Commits ahead of base | **0** (nothing has been committed) |
| Created with | `git checkout -b fix-nullable-evaluation-verdict origin/main` |

Git reported:

```
Switched to a new branch 'fix-nullable-evaluation-verdict'
M	scripts/train_models.py
M	src/data_access/model_schema.py
M	tests/scripts/test_train_models.py
branch 'fix-nullable-evaluation-verdict' set up to track 'origin/main'.
```

The three `M` lines are git confirming it carried the local modifications
across — see section 4.

---

## 3. Procedure, and the preflight that made it safe

The switch was not attempted blind. Four checks ran first, and all four had
to pass:

| Preflight check | Result |
|---|---|
| Do the three modified paths differ between `3eb8436` and `origin/main`? | **No** — `git diff --name-only HEAD origin/main -- <the three>` was empty. Git therefore carries local edits across without conflict |
| Does `origin/main` already contain `tests/data_access/test_model_evaluations_nullability.py`? | **No** — no collision |
| Would the checkout overwrite any untracked file? | **No** — none of the nine untracked paths exists on `origin/main` |
| Is `origin/main` still the SHA the fix was validated against? | **Yes** — `ab94e06` |

**No conflict arose, so nothing was improvised.** Had any of those checks
failed, this report would have stopped at the conflict instead.

Before touching anything, the four target files **and** all eight reports
were copied outside the repository, into the session scratchpad
(`…/scratchpad/branch_prep/four/` and `…/reports/`), and each copy was
verified byte-identical to its source. Those copies were not needed — git
carried everything across — but they existed throughout.

---

## 4. The four files transferred — VERIFIED byte-identical

Each file's SHA-256 was recorded before the branch switch and recomputed
after. All four are unchanged, so the fresh branch carries **exactly** the
implementation that passed the 5,542-test run:

| File | SHA-256 (first 16) | Status |
|---|---|---|
| `scripts/train_models.py` | `1b749a22b9c64934` | **MATCH** |
| `src/data_access/model_schema.py` | `9bebf8c36ecb61a0` | **MATCH** |
| `tests/scripts/test_train_models.py` | `deb2e7d41c05329c` | **MATCH** |
| `tests/data_access/test_model_evaluations_nullability.py` | `00ddf9b56c2f07f8` | **MATCH** |

Content spot-checks on the fresh branch:

```
scripts/train_models.py:248   None if evaluation.beats_all_baselines is None
                      :249   else int(evaluation.beats_all_baselines),
src/data_access/model_schema.py:80   beats_all_baselines  INTEGER,
_relax_beats_all_baselines  → 4 occurrences (definition, docstring reference, call, comment)
```

**Note on the line number.** The historical failure was at
`train_models.py:242`. The fix now sits at **lines 248–249**, because the
six-line explanatory comment precedes it. Same statement, same function,
moved down by the comment — not a different change.

---

## 5. All previous reports intact — VERIFIED

Twelve files were hashed before the switch and re-hashed after; `diff` of
the two hash listings is empty:

```
ALL 12 FILES BYTE-IDENTICAL - no report lost, altered or overwritten
```

Eight reports present and unchanged:

| Report | SHA-256 (first 16) |
|---|---|
| `docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md` | `0e23cf1c96df503b` |
| `docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` | `bb9356761aa37e59` |
| `docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md` | `7702d721575c182f` |
| `docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md` | `b4bed746e60cb752` |
| `docs/PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md` | `948e49c5e74c5d7d` |
| `docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md` | `6109eaca9092ad00` |
| `docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md` | `fd5c4f6ebf426fd6` |
| `docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md` | `2dca436bc7c8a444` |

They remain **untracked**, so nothing is staged and no report can be swept
into a commit by accident. Nothing is staged at all: `git status --porcelain`
shows only ` M` (worktree-modified, unstaged) and `??` entries.

---

## 6. Complete diff summary

### 6.1 Against `origin/main` — exactly the fix, nothing else

```
 scripts/train_models.py            |  10 +-
 src/data_access/model_schema.py    | 157 ++++++++++++++++++++++++----
 tests/scripts/test_train_models.py | 203 ++++++++++++++++++++++++++++++++++++-
 3 files changed, 348 insertions(+), 22 deletions(-)
```

```
M	scripts/train_models.py
M	src/data_access/model_schema.py
M	tests/scripts/test_train_models.py
```

Plus one untracked addition, `tests/data_access/test_model_evaluations_nullability.py`.

**Three modified files, one new file. No other implementation change.**

### 6.2 The stale-base noise is gone — VERIFIED

This is the clearest gain from the fresh branch. On the old branch a bare
`git diff origin/main` reported **28** files, because the branch was 204
commits behind and the comparison swept in 24 regenerated
`data/archives/*.jsonl.gz` files plus `docs/index.html`. On the new branch:

```
git diff --name-only origin/main -- data/ docs/index.html
  → (empty)
```

`git diff origin/main` and `git diff --stat origin/main -- scripts src tests`
now agree on the same three files. The diff can be read without a caveat.

### 6.3 Nothing unrelated was carried over — VERIFIED

| Check | Result |
|---|---|
| `git status --porcelain` before vs after the switch | **identical** — same three ` M`, same nine `??` |
| Implementation changes vs `origin/main` | exactly the three intended files |
| `data/`, `docs/index.html` | identical to `origin/main` |
| `research/`, `config/`, `docs/PHASE_25_9*` | no change (`git status` on those paths is empty) |
| `research/protected_tests/ledger.jsonl` | 633 bytes, unchanged — **D20 untouched** |
| Commits on the new branch | **none** |

---

## 7. Test results on the fresh branch

### 7.1 The 36 new regression tests — VERIFIED

```
tests.data_access.test_model_evaluations_nullability          Ran 26 tests in 8.775s  OK
tests.scripts.test_train_models.TestPersistedBaselineVerdict  Ran 10 tests in 3.124s  OK
```

### 7.2 Targeted — every directory that references the changed tables

The set was derived mechanically in the previous validation
(`grep -rl "model_evaluations\|trained_models\|initialize_model_schema\|beats_all_baselines" tests/`).

| Module | Tests | Time | Result |
|---|---|---|---|
| `tests/data_access` | 54 | 8.4 s | **OK** |
| `tests/modeling` | 142 | 4.9 s | **OK** |
| `tests/autoresearch` | 132 | 6.4 s | **OK** |
| `tests/outcomes` | 134 | 1.9 s | **OK** |
| `tests/attribution` | 134 | 0.6 s | **OK** |
| `tests/challengers` | 90 | 28.4 s | **OK** |
| `tests/experiments` | 83 | 10.6 s | **OK** |
| `tests/memory` | 92 | 1.1 s | **OK** |
| `tests/trading` | 242 | 11.2 s | **OK** |
| `tests/scripts` | 194 | 332.4 s | **OK** |
| `tests/test_dashboard_model_status.py` | 15 | 0.05 s | **OK** |
| **Total** | **1,412** | — | **0 failures, 0 errors** |

The full 5,542-test suite was **not** re-run here. It does not need to be:
the four files are byte-identical to the ones it passed against, and the
only other difference between the two branches is 204 commits of bot data
files that the suite does not read. **ASSUMPTION**, and the reason R2 in
section 9 is listed rather than dismissed.

### 7.3 Syntax and whitespace — VERIFIED

```
python -m py_compile <all four files>     → all four compile
git diff --check origin/main              → no output, exit 0
```

---

## 8. Problems and limitations

### 8.1 One real hazard, left in place deliberately

`git checkout -b <name> origin/main` set the new branch's upstream to
**`origin/main`**, not to a branch of its own name:

```
branch.fix-nullable-evaluation-verdict.remote = origin
branch.fix-nullable-evaluation-verdict.merge  = refs/heads/main
push.default                                   = (unset → simple)
```

So the branch is configured to track `main`. **ASSUMPTION**, from git's
documented `simple` semantics rather than from a test here (pushing was out
of scope): under `push.default=simple` a bare `git push` is *refused* when
the upstream's name differs from the local branch's, so this should error
rather than write to `main`. That is a guard, not a design — the upstream
is still wrong for a feature branch.

**Fix it at push time, not now**, by naming the remote branch explicitly:

```bash
git push -u origin fix-nullable-evaluation-verdict
```

which both creates the remote branch and corrects the upstream. I did not
change the config, because doing so was neither requested nor necessary
before a commit exists.

### 8.2 Limitations

| # | Item | Severity | Note |
|---|---|---|---|
| R1 | Branch upstream points at `main` | **Medium** | Section 8.1. Harmless until push, and corrected by one flag |
| R2 | Full 5,542-test suite not re-run on this branch | Low | Section 7.2. The four files are byte-identical to the validated ones; 1,412 targeted tests pass here |
| R3 | The one skipped test is still unidentified | Low | Carried over from the previous validation; not attributable to this change |
| R4 | `DEFAULT 0` removed as well as `NOT NULL` | Low | A deliberate, justified decision from the implementation report; reversible in one word |
| R5 | Local `main` branch is 270 behind | Informational | Unrelated to this work; the fresh branch was cut from `origin/main`, not from local `main` |

No defect was found, and nothing was improvised. Two conditions that could
have forced a stop — a content conflict on any of the four files, or an
untracked file colliding with `origin/main` — were checked for in advance
and did not occur.

---

## 9. Final verdict

### READY FOR COMMIT

- **Fresh branch `fix-nullable-evaluation-verdict` sits exactly on
  `origin/main` `ab94e06`**, with zero commits of its own.
- **The four intended files, and only those, carry the change** — all four
  byte-identical to the implementation that passed 5,542 tests.
- **`git diff origin/main` is now exactly three modified files** (+348/−22)
  plus one new test file. The 25 files of stale-base noise are gone.
- **All eight reports are intact**, byte-identical, and untracked, so none
  can be staged accidentally.
- **1,412 targeted tests pass on this branch**, including all 36 new
  regression tests.
- **Syntax clean, `git diff --check` clean**, nothing staged, nothing
  committed, nothing pushed.
- **`ibkr-paper-validation-fixes` is preserved** at `3eb8436`, and D20,
  `research/`, `config/` and `data/` are untouched.

---

## 10. Recommended next action

**Commit the four files on this branch — and only those four — then push
with an explicit upstream.**

```bash
git add scripts/train_models.py src/data_access/model_schema.py \
        tests/scripts/test_train_models.py \
        tests/data_access/test_model_evaluations_nullability.py
git status            # confirm the eight reports are still untracked
git commit            # message describing the three-state fix and the migration
git push -u origin fix-nullable-evaluation-verdict
```

The `-u origin fix-nullable-evaluation-verdict` matters: it creates the
remote branch and corrects the upstream that currently points at `main`
(section 8.1).

Decide one thing consciously before committing — R4, whether `DEFAULT 0`
stays removed (recommended, and argued in the implementation report) or is
restored for a strictly minimal schema delta. Everything else in the change
is forced by the defect.

The eight reports are a separate decision: they are untracked and will not
be included unless you add them. If they belong in the repository, commit
them separately so the fix's diff stays readable.

Nothing is committed or pushed. The branch is ready for review.
