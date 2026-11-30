# Pre-Commit Readiness — Historical Data Retention Repair

**Date:** 2026-11-01
**Repository:** `mihneapetrustefan-dotcom/MarketLens`
**Scope:** read-only Git readiness check for the retention repair described in
`docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md` and corrected by
`docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md`.

## FINAL STATUS: **BLOCKED**

**Exact reason:** the checkout is on **`fix-nullable-evaluation-verdict`**, the already-merged
PR #2 feature branch, whose tip `8c5ab63` is **5 commits behind `origin/main` and 0 ahead**.
There is no branch in this working tree that the retention repair can validly be committed
onto. The repair's *content* is ready and conflict-free; the *branch topology* is not.

**This is a one-command, non-destructive fix** — cut a fresh branch from `origin/main`, which
carries all eight code and test files over untouched (proven in §7). Nothing needs to be
rewritten, re-tested or recovered.

Nothing was committed, pushed, staged, reset, rebased, stashed or discarded. No file was
altered. The only Git write was `git fetch origin --prune`, which updates remote-tracking refs
and touches neither the working tree nor the index — run because "inspect `origin/main`" is
meaningless against a stale ref.

---

## 1. Branch alignment

| Item | Value |
|---|---|
| Current branch | **`fix-nullable-evaluation-verdict`** |
| HEAD | **`8c5ab63f6ed61eec4f93e19d56a0c62396143c94`** — *"Fix nullable model evaluation persistence"* |
| Upstream | `origin/fix-nullable-evaluation-verdict` (in sync: local == remote) |
| `origin/main` | **`1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082`** — *"Pipeline run 2026-11-01 08:47 UTC"* |
| **merge-base(HEAD, origin/main)** | **`8c5ab63…` — equal to HEAD** |
| Ahead / behind | **0 ahead, 5 behind** |
| Commits unique to HEAD | **none** |
| In-progress operation | none (`MERGE_HEAD`, `REBASE_HEAD`, `CHERRY_PICK_HEAD` all absent) |
| Stash entries | 0 |
| `core.autocrlf` | `true` |

Because the merge-base **equals HEAD**, the branch is strictly a prefix of `origin/main`: every
commit it contains is already in main, and it contains nothing main does not. That is exactly
the shape of a feature branch whose PR has been merged and which has not been updated since.

### 1.1 Recent commit graph

```
* 1b6e216 (origin/main, origin/HEAD) Pipeline run 2026-11-01 08:47 UTC
* 7161ef4 Actualizare automata 2026-11-01 00:12 UTC
* bf29e18 Actualizare automata 2026-10-31 20:10 UTC
* d35650f Actualizare automata 2026-10-31 17:37 UTC
*   3ad5913 Merge pull request #2 from mihneapetrustefan-dotcom/fix-nullable-evaluation-verdict
|\
| * 8c5ab63 (HEAD -> fix-nullable-evaluation-verdict, origin/fix-nullable-evaluation-verdict)
|/          Fix nullable model evaluation persistence
* ab94e06 Pipeline run 2026-10-31 10:55 UTC
*   23e1f1f Merge pull request #1 from mihneapetrustefan-dotcom/ibkr-paper-validation-fixes
|\
| * 3eb8436 (origin/ibkr-paper-validation-fixes) Fix adaptive test CI portability
```

HEAD sits on the side branch *below* the PR #2 merge. A commit made here would have `8c5ab63`
as its parent — five commits back from the tip of main.

### 1.2 The five missing commits

```
1b6e216  Pipeline run 2026-11-01 08:47 UTC
7161ef4  Actualizare automata 2026-11-01 00:12 UTC
bf29e18  Actualizare automata 2026-10-31 20:10 UTC
d35650f  Actualizare automata 2026-10-31 17:37 UTC
3ad5913  Merge pull request #2 …
```

Four are automated dashboard/data commits; one is the PR #2 merge itself.

---

## 2. PR #2 containment

Both halves of the question, answered separately because they have different answers.

| Question | Answer | Evidence |
|---|---|---|
| Does the branch contain merge commit `3ad5913`? | **NO** | `git merge-base --is-ancestor 3ad5913 HEAD` → false. `3ad5913` is a *descendant* of HEAD, not an ancestor — HEAD is its second parent |
| Is `3ad5913` an ancestor of `origin/main`? | **YES** | `git merge-base --is-ancestor 3ad5913 origin/main` → true |
| Is HEAD (`8c5ab63`) an ancestor of `origin/main`? | **YES** | `git merge-base --is-ancestor HEAD origin/main` → true |
| Is PR #2's *content* in the branch? | **YES** | `8c5ab63` **is** the PR #2 implementation commit |

So PR #2 is **safely merged and safely contained**: its content is in the branch by being the
branch tip, and the merge that carried it into main is an ancestor of `origin/main`. Nothing
about PR #2 is at risk, lost, or duplicated.

`3ad5913`'s parents, for the record: `ab94e06` (then-main) and `8c5ab63` (this branch) — a true
two-parent merge, as verified on 2026-10-31.

---

## 3. Exact files belonging to this repair

Twelve files. **This is the proposed commit set.**

### 3.1 Three modified scripts (tracked)

```
 M scripts/compute_features.py    480 lines   archive-aware article lookup
 M scripts/fuse_events.py         363 lines   canonical sweep scoped to loaded reports
 M scripts/populate_events.py     335 lines   blanket sweep -> evidence-based policy
```

`git diff --shortstat` → **3 files changed, 257 insertions(+), 37 deletions(-)**

### 3.2 Two new source modules (untracked)

```
?? src/data_access/article_archive.py    316 lines   streaming archive reader
?? src/events/retention.py               471 lines   retention policy + deletion helpers
```

### 3.3 Three new test files (untracked)

```
?? tests/data_access/test_article_archive.py          377 lines   36 tests
?? tests/scripts/test_event_retention.py              969 lines   51 tests
?? tests/scripts/test_compute_features_archive.py     407 lines   21 tests
```

Five new code/test files total **2,540 lines**, carrying **108 tests**.

### 3.4 Four relevant reports (untracked)

```
?? docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md            710   the audit (source of truth)
?? docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md      579   the repair, with 5 corrections
?? docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md             447   the review that found the defects
?? docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md 446   the corrective patch
```

**2,182 lines.** These four form one chain: the audit identified the cause, the repair
implemented it, the review found two defects and a reporting error, and the patch corrected
them. Splitting them would leave the repair report's correction notices pointing at a file that
is not in the repository.

### 3.5 Not yet written when this set was defined

`docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md` — this file. It is a Git-state
record rather than part of the repair, so it is **not** in the twelve. Including it is
reasonable if the commit is meant to carry its own readiness evidence; excluding it is equally
defensible. Stated here rather than decided.

### 3.6 Pre-commit safety checks on the set

| Check | Result |
|---|---|
| Any proposed file matched by `.gitignore`? | **No** — `git check-ignore -v` clean on all 12 |
| Any new file already present on `origin/main`? | **No** — all 5 are genuinely new |
| Anything currently staged? | **No** — index empty, `git diff --cached` returns nothing |
| Modified scripts identical at HEAD and `origin/main`? | **Yes, all three** (blobs `4b836569…`, `0443362444…`, `a150aa52…`) |

That last row matters: the edits were made against the same blob content `origin/main` has, so
they are **not** based on a stale version of those files.

---

## 4. Unrelated untracked reports — explicitly excluded

Twelve files, all under `docs/`, all from earlier work in this session and unrelated to the
retention repair. **None belongs in this commit.**

| # | Excluded file | Belongs to |
|---|---|---|
| 1 | `docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md` | PR #1 review |
| 2 | `docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` | pipeline safety audit |
| 3 | `docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md` | database backup |
| 4 | `docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md` | manual dispatch verification |
| 5 | `docs/PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md` | scheduled-run failure investigation |
| 6 | `docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md` | nullable fix (PR #2) |
| 7 | `docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md` | nullable fix (PR #2) |
| 8 | `docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md` | nullable fix (PR #2) |
| 9 | `docs/TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md` | nullable fix (PR #2) |
| 10 | `docs/TRAIN_MODELS_PERSISTENCE_COMMIT_REPORT_2026_10_31.md` | nullable fix (PR #2) |
| 11 | `docs/POST_MERGE_NULLABLE_FIX_CI_REPORT_2026_10_31.md` | PR #2 post-merge CI |
| 12 | `docs/POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md` | Sunday pipeline verification |

**Practical consequence: `git add -A` and `git commit -a` must not be used.** They would sweep
all twelve in. The commit must use an explicit twelve-path pathspec, and the staged set must be
verified against it before committing — the same gate that passed first time on the PR #2
commit.

---

## 5. No PR #1 or PR #2 change is being reintroduced

Computed as a set intersection against each merge's own diff.

| | files in that PR | overlap with the proposed 12 |
|---|---|---|
| **PR #1** (`23e1f1f`, `ibkr-paper-validation-fixes`) | 254 | **EMPTY** |
| **PR #2** (`3ad5913`, `fix-nullable-evaluation-verdict`) | 4 | **EMPTY** |

Checked a second way, against the whole working tree rather than just the proposed set: of the
24 working-tree entries, **zero** touch any of PR #1's 254 files or PR #2's 4 files.

PR #2's four files — `scripts/train_models.py`, `src/data_access/model_schema.py`,
`tests/data_access/test_model_evaluations_nullability.py`, `tests/scripts/test_train_models.py`
— are **unmodified** in this working tree and absent from the proposed commit.

The structural reason this holds: HEAD *is* the PR #2 commit and contains PR #1 as an ancestor,
so both PRs' contents are already the baseline rather than pending changes. A commit here adds
only what `git status` shows.

---

## 6. Working-tree status

24 entries: 3 modified tracked files, 21 untracked.

```
 M scripts/compute_features.py                              <- repair
 M scripts/fuse_events.py                                   <- repair
 M scripts/populate_events.py                               <- repair
?? src/data_access/article_archive.py                       <- repair
?? src/events/retention.py                                  <- repair
?? tests/data_access/test_article_archive.py                <- repair
?? tests/scripts/test_compute_features_archive.py           <- repair
?? tests/scripts/test_event_retention.py                    <- repair
?? docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md     <- repair
?? docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md      <- repair
?? docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md             <- repair
?? docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md <- repair
?? docs/… 12 further reports                                <- EXCLUDE (§4)

index: 0 staged      stash: 0 entries      in-progress operation: none
```

No deleted file, no renamed file, no conflicted path, no submodule change. `research/` is
untouched — `git diff HEAD -- research/` is empty and
`research/protected_tests/ledger.jsonl` is unchanged at 633 bytes (D20 intact).

---

## 7. The blocker, and why the fix is safe

### 7.1 Why committing here is wrong

1. **The branch is the merged PR #2 branch.** Its PR is closed and its name describes the
   nullable-persistence fix. Adding unrelated retention work to it puts two unrelated changes on
   one branch and makes the branch name actively misleading.
2. **It is 5 commits behind `origin/main`.** A PR opened from it would report "5 commits behind",
   and the branch would not reflect the current state of main.
3. **It contradicts this repository's own established practice.** On 2026-10-31 the PR #2 work
   was deliberately moved to a *fresh branch cut from the latest `origin/main`*, for exactly this
   reason — `docs/TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md` records that the earlier
   stale base produced 25 files of unrelated diff noise. Repeating the mistake one day later
   would be a regression in process, not just in tidiness.

### 7.2 Why it is a *topology* blocker, not a content blocker

Everything about the change itself is clean, and this was verified rather than assumed:

| Check | Result |
|---|---|
| Files changed by the 5 missing commits | `data/archives/articles_2026-09.jsonl.gz`, `docs/index.html` — **neither is in the repair set** |
| Those two files locally modified? | **No** — 0 working-tree entries, so a checkout updates them cleanly |
| Three modified scripts: HEAD blob == `origin/main` blob? | **Yes, all three** |
| Five new files present on `origin/main`? | **No** — nothing to clobber |
| Merge-base == HEAD? | **Yes** — main is a strict superset, so no merge is even required |

So a fresh branch from `origin/main` inherits byte-identical versions of all three modified
scripts, and the untracked files are unaffected by a branch switch. **The working-tree
modifications transfer without conflict and without re-testing the content.**

One cosmetic note: `data/archives/articles_2026-09.jsonl.gz` has grown on `origin/main` (the
daily pipeline is still archiving into it). Moving to a fresh branch brings the newer file in.
Harmless — the archive reader is content-agnostic and every test builds its own archive in a
temporary directory.

### 7.3 The unblocking command

Not run, as instructed. Non-destructive: `switch -c` creates a branch and carries uncommitted
changes across; untracked files are never touched.

```bash
git switch -c fix-historical-retention origin/main
```

After it, re-verify before staging:

```bash
git status -sb && git rev-list --left-right --count origin/main...HEAD
```

Expect `0 behind, 0 ahead` and the same 24 working-tree entries.

---

## 8. Other observations, none blocking

1. **Local `main` is 276 commits behind `origin/main`.** Long-standing and harmless — work is
   cut from `origin/main`, not from local `main`. Worth a `git fetch` + fast-forward at some
   point for clarity, but it has no bearing on this commit.
2. **`core.autocrlf=true`**, so `git add` will warn "LF will be replaced by CRLF" for the new
   LF files. Expected, benign, and identical to the PR #2 commit's behaviour: the committed
   blobs stay LF.
3. **Three other local branches exist** (`backup-before-redact`, `fix/daily-pipeline-collision`,
   `ibkr-paper-validation-fixes`). None is a candidate base — the first two are unrelated, the
   third is PR #1's merged branch and would reproduce the same problem.
4. **CI will not run on a plain push.** `tests.yml` triggers on `push: branches:[main]` and on
   `pull_request`, so the full 5,542-test suite runs only when the PR is opened — the same
   pattern observed for PR #2.
5. **No commit message is proposed here.** That is the committing task's business, not the
   readiness check's.

---

## 9. Summary

| | |
|---|---|
| **Branch alignment** | on the merged PR #2 branch; 0 ahead, 5 behind `origin/main`; merge-base == HEAD |
| **PR #2 containment** | content contained (HEAD *is* the PR #2 commit); merge `3ad5913` not in the branch but is an ancestor of `origin/main` — safe |
| **Proposed commit** | **12 files** — 3 modified scripts (+257/−37), 2 new modules + 3 new test files (2,540 lines, 108 tests), 4 reports (2,182 lines) |
| **Excluded** | **12 unrelated untracked reports** under `docs/` (§4) |
| **PR #1 / PR #2 reintroduction** | none — both intersections empty, verified two ways |
| **Working tree** | 24 entries, 0 staged, 0 stashed, no in-progress operation, no conflicts, D20 intact |
| **Blockers** | **1** — no valid branch to commit onto |

## FINAL STATUS: **BLOCKED**

**Reason:** the working tree is on `fix-nullable-evaluation-verdict`, the already-merged PR #2
branch, 0 commits ahead and 5 behind `origin/main`. Committing the retention repair here would
place unrelated work on a closed PR's branch over a five-commit-stale base, repeating the exact
problem this repository corrected one day earlier.

**Nothing is wrong with the change.** The content is verified conflict-free against
`origin/main`, no PR #1 or PR #2 change is being reintroduced, nothing is staged, and the twelve
proposed files are correctly identified and separable from the twelve excluded ones. The blocker
is resolved by `git switch -c fix-historical-retention origin/main`, after which this check
should pass as **READY TO COMMIT** with no other change.

---

## 10. Recommended next action

**Create a fresh branch from `origin/main` and re-run this readiness check before staging
anything.**

```bash
git switch -c fix-historical-retention origin/main
```

Then stage the twelve paths explicitly — never `git add -A`, which would sweep in all twelve
unrelated reports — and verify that `git diff --cached --name-only` returns exactly those twelve
before committing. That staged-set gate is the same one that passed first time on the PR #2
commit, and §4 is the reason it still matters here.
