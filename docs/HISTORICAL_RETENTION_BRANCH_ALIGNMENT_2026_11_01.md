# Branch Alignment — Historical Retention Repair

**Date:** 2026-11-01
**Repository:** `mihneapetrustefan-dotcom/MarketLens`
**Clears the blocker in:** `docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md`
**Final status:** **ALIGNED — READY TO COMMIT**

The working tree is now on **`fix-historical-retention`**, cut from `origin/main`
(`1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082`), **0 ahead and 0 behind**. All 25 working-tree
entries survived the switch, and every one of the thirteen repair files is byte-identical
across it, verified by SHA-256.

Nothing was staged, committed, pushed, stashed, reset or rebased. No code or test file was
modified. No pipeline ran. The only Git writes were one `fetch --prune` (remote-tracking refs)
and the `switch -c` itself.

---

## 1. Preconditions — all passed

### 1.1 Current branch and working tree (step 1)

```
branch : fix-nullable-evaluation-verdict
HEAD   : 8c5ab63f6ed61eec4f93e19d56a0c62396143c94
status : ## fix-nullable-evaluation-verdict...origin/fix-nullable-evaluation-verdict
entries: 25
staged : 0
```

**One documented deviation from the task's stated expectation.** The task expected **24**
entries; the tree held **25**. The extra entry is
`docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md`, created *after* the 24-entry
count was taken — by the readiness check that produced that very number. This is expected drift
from writing a report into `docs/`, not a precondition failure, so the check proceeded against
the **25-entry** snapshot and preservation is verified against that. (This alignment report adds
a 26th.)

### 1.2 `origin/main` unchanged (step 2)

```
git fetch origin --prune
origin/main = 1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082     MATCH (expected 1b6e216…)
tip         = 1b6e216  2026-11-01 08:47:31 +0000  Pipeline run 2026-11-01 08:47 UTC
```

Identical to what the readiness check recorded, so that report's conflict analysis still
applies without revision.

### 1.3 Target branch did not exist (step 3)

```
git branch --list fix-historical-retention        -> 0 matches
git branch -r --list origin/fix-historical-retention -> 0 matches
git ls-remote --heads origin fix-historical-retention -> no output (absent on origin)
```

Confirmed absent **locally and on the remote**, so `switch -c` could not collide with or
fast-forward onto an existing branch.

### 1.4 No in-progress operation, nothing staged (step 4)

```
.git/MERGE_HEAD          absent
.git/REBASE_HEAD         absent
.git/CHERRY_PICK_HEAD    absent
.git/REVERT_HEAD         absent
.git/BISECT_LOG          absent
.git/rebase-merge/       absent
.git/rebase-apply/       absent
.git/sequencer/          absent

staged files   : 0
stash entries  : 0
unmerged paths : 0
```

### 1.5 Pre-switch snapshot taken

The full 25-entry `git status --porcelain` listing and SHA-256 for all thirteen repair files
were recorded to the session scratchpad **before** the switch, so preservation could be proven
afterwards rather than asserted. The two tracked files the checkout was expected to update were
identified in advance:

```
data/archives/articles_2026-09.jsonl.gz
docs/index.html
```

Both were unmodified locally, so the checkout could update them cleanly — the condition the
readiness check had verified.

---

## 2. The command executed (step 5)

```bash
git switch -c fix-historical-retention origin/main
```

Output, verbatim:

```
Switched to a new branch 'fix-historical-retention'
M	scripts/compute_features.py
M	scripts/fuse_events.py
M	scripts/populate_events.py
branch 'fix-historical-retention' set up to track 'origin/main'.
exit: 0
```

The three `M` lines are Git reporting that it **carried the uncommitted modifications across**,
which is the intended behaviour and the reason this operation is non-destructive.

---

## 3. Verification (step 6)

### 3.1 `git status -sb`

```
## fix-historical-retention...origin/main
```

### 3.2 `git rev-list --left-right --count origin/main...HEAD`

```
behind: 0   ahead: 0
```

```
HEAD        = 1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082
origin/main = 1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082     identical
```

### 3.3 `git status --porcelain`

```
 M scripts/compute_features.py
 M scripts/fuse_events.py
 M scripts/populate_events.py
?? docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md
?? docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md
?? docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md
?? docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md
?? docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md
?? docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md
?? docs/PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md
?? docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md
?? docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md
?? docs/POST_MERGE_NULLABLE_FIX_CI_REPORT_2026_10_31.md
?? docs/POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md
?? docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md
?? docs/TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md
?? docs/TRAIN_MODELS_PERSISTENCE_COMMIT_REPORT_2026_10_31.md
?? docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md
?? docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md
?? docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md
?? src/data_access/article_archive.py
?? src/events/retention.py
?? tests/data_access/test_article_archive.py
?? tests/scripts/test_compute_features_archive.py
?? tests/scripts/test_event_retention.py

entries: 25
```

### 3.4 Entry-list comparison, pre vs post

`diff` of the two captured `--porcelain` listings returns **no output**:

> **IDENTICAL — all 25 entries preserved, none added, none lost, no status character changed.**

Not one entry became `D` (deleted), `A` (added), `R` (renamed) or `U` (unmerged). The three
modified files are still ` M`; the twenty-two untracked files are still `??`.

### 3.5 Content integrity — SHA-256 across the switch

`sha256sum -c` against the pre-switch manifest:

```
scripts/compute_features.py                                       : OK
scripts/fuse_events.py                                            : OK
scripts/populate_events.py                                        : OK
src/data_access/article_archive.py                                : OK
src/events/retention.py                                           : OK
tests/data_access/test_article_archive.py                         : OK
tests/scripts/test_event_retention.py                             : OK
tests/scripts/test_compute_features_archive.py                    : OK
docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md              : OK
docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md        : OK
docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md               : OK
docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md   : OK
docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md       : OK
```

**13 of 13 byte-identical.** The branch change moved the base, not the work.

### 3.6 The diff is unchanged against the new base

```
 scripts/compute_features.py | 175 +++++++++++++++++++++++++++++++++++++++++---
 scripts/fuse_events.py      |  41 ++++++++---
 scripts/populate_events.py  |  78 ++++++++++++++++----
 3 files changed, 257 insertions(+), 37 deletions(-)
```

Identical to the pre-switch diffstat — **+257 / −37 across the same three files**. This is the
readiness check's central prediction confirmed: because all three scripts had identical blobs at
`8c5ab63` and at `origin/main`, re-basing the work produced no change to the diff. Nothing had to
be re-resolved or re-tested for content.

### 3.7 Clean state retained

```
staged: 0     stash: 0     unmerged: 0
MERGE_HEAD / REBASE_HEAD / CHERRY_PICK_HEAD : none present
```

### 3.8 The two tracked files the checkout updated

```
data/archives/articles_2026-09.jsonl.gz   now MATCHES origin/main   (684 -> 85,748 bytes)
docs/index.html                           now MATCHES origin/main
```

Both are regenerated artifacts, neither is in the repair set, and neither was locally modified —
so the checkout replaced them cleanly, exactly as predicted.

The archive file's growth from 684 to **85,748 bytes** is worth recording: the daily pipeline has
kept archiving September articles into it while this work proceeded. That is the mechanism the
repair exists to serve, still running.

### 3.9 Sanity check — focused suites on the new base

Read-only confirmation that re-basing disturbed nothing. No code or test file was touched.

```
tests.data_access.test_article_archive          Ran 36 tests in  1.610s   OK
tests.scripts.test_event_retention              Ran 51 tests in 29.399s   OK
tests.scripts.test_compute_features_archive     Ran 21 tests in 15.041s   OK
```

**108 tests, 0 failures, 0 errors** — the same counts and the same results as on the old base.

### 3.10 The previous branch is untouched

```
  backup-before-redact            7cd520f
* fix-historical-retention        1b6e216 [origin/main]
  fix-nullable-evaluation-verdict 8c5ab63 [origin/fix-nullable-evaluation-verdict]
  fix/daily-pipeline-collision    f05ce23 [origin/fix/daily-pipeline-collision]
  ibkr-paper-validation-fixes     3eb8436 [origin/ibkr-paper-validation-fixes]
  main                            3a664d7 [origin/main: behind 276]
```

`fix-nullable-evaluation-verdict` still points at `8c5ab63` and is still in sync with its
remote. PR #2's branch is exactly as it was.

---

## 4. Expected-vs-actual

| Expectation | Actual | |
|---|---|---|
| branch `fix-historical-retention` | `fix-historical-retention` | ✓ |
| ahead 0 | 0 | ✓ |
| behind 0 | 0 | ✓ |
| all existing working-tree entries preserved | 25 of 25, entry list byte-identical | ✓ (25, not 24 — §1.1) |
| no files staged | 0 staged | ✓ |
| no files deleted | no `D` entry; 13/13 hashes OK | ✓ |
| no files overwritten | 13/13 hashes OK | ✓ |
| no files discarded | 25 of 25 entries present | ✓ |

---

## 5. One hazard carried over — flag for the committing step

The switch set the new branch's upstream to **`origin/main`**:

```
tracking                                   : origin/main
branch.fix-historical-retention.merge      : refs/heads/main
push.default                               : (unset -> simple)
```

That is normal for `switch -c <name> <remote-branch>`, and it is the same condition that arose
on the PR #2 branch. It means **a bare `git push` from here aims at `main`.** With
`push.default=simple` Git refuses a mismatched push rather than performing it, so the fallback is
an error and not an accident — but the push must still be explicit:

```bash
git push -u origin fix-historical-retention
```

which also repoints `branch.*.merge` at the feature branch. Recorded here so the committing step
does not rediscover it.

---

## 6. Final status

**ALIGNED — READY TO COMMIT**

The blocker from `docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md` is cleared.
`fix-historical-retention` is a fresh branch at the tip of `origin/main`, 0 ahead and 0 behind;
all 25 working-tree entries are intact with an identical entry list; all 13 repair files are
byte-identical by SHA-256; the diff against the new base is unchanged at +257/−37; the index,
stash and in-progress state are clean; the 108 focused tests still pass; and
`fix-nullable-evaluation-verdict` is untouched.

Every other finding of the readiness check stands unchanged, because `origin/main` did not move:
the proposed commit is the same **12 files**, the same **12 unrelated reports** must be excluded,
and no PR #1 or PR #2 change is being reintroduced.

---

## 7. Recommended next action

**Stage the twelve repair paths explicitly and verify the staged set before committing.**

Never `git add -A` or `git commit -a` — either would sweep in the twelve unrelated reports
listed in §4 of the readiness report. Stage by explicit pathspec, then confirm
`git diff --cached --name-only` returns exactly:

```
scripts/compute_features.py
scripts/fuse_events.py
scripts/populate_events.py
src/data_access/article_archive.py
src/events/retention.py
tests/data_access/test_article_archive.py
tests/scripts/test_compute_features_archive.py
tests/scripts/test_event_retention.py
docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md
docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md
docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md
docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md
```

— and nothing else — before the commit is made. Whether to add the readiness report and this
alignment report as a thirteenth and fourteenth file is a judgement call for that step; they are
Git-state records rather than part of the repair, and §3.5 of the readiness report sets out the
case either way. Then push with `git push -u origin fix-historical-retention`, per §5.
