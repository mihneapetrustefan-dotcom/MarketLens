# Post-Merge CI Verification — Nullable Model Evaluation Persistence (PR #2)

**Date:** 2026-10-31
**Scope:** strictly read-only verification of the merge of PR #2 into `main` and of the CI that the merge triggered.
**Verification time:** 2026-10-31 15:41–15:46 UTC
**Final status:** **MERGE AND CI VERIFIED**

Nothing was run, dispatched, committed, pushed, merged or deleted. No production database,
backup, release asset or external provider was touched. The only write performed was the
creation of this report.

---

## 1. Verdict

| Question | Answer | Basis |
|---|---|---|
| Is PR #2 merged into `main`? | **Yes** | `merged: true`, and `3ad5913` is an ancestor of `origin/main` (it *is* `origin/main`) |
| Did the post-merge CI run? | **Yes** | `Tests` run **#373**, id `41215713925` |
| Did it pass? | **Yes — genuinely** | `conclusion: success`, and `tests.yml` contains **no `continue-on-error`**, so the conclusion is not a masked failure |
| Does the tested SHA contain the fix and the migration? | **Yes** | Verified by blob hash, not by inspection of a working copy |
| Does `origin/main` contain exactly the four intended files? | **Yes** | `git diff --name-status ab94e06 origin/main` returns exactly four paths |
| Is `pipeline.yml` unchanged? | **Yes** | Blob `324203be...` identical at `f05ce23`, `23e1f1f`, `ab94e06`, `8c5ab63`, `3ad5913` and `origin/main` |
| Any failure or warning attributable to this change? | **No** | 2 annotations on the test job, both runner-infrastructure notices, both also present on pre-fix run #371 |

---

## 2. Merge verification

### 2.1 `origin/main` after fetch

`git fetch origin --prune` completed; `origin/main` = **`3ad5913be3b4b9b3ea15e527c533613ef1e71145`**.

```
3ad5913 Merge pull request #2 from mihneapetrustefan-dotcom/fix-nullable-evaluation-verdict
8c5ab63 Fix nullable model evaluation persistence
ab94e06 Pipeline run 2026-10-31 10:55 UTC
23e1f1f Merge pull request #1 from mihneapetrustefan-dotcom/ibkr-paper-validation-fixes
```

### 2.2 Ancestry

```
git merge-base --is-ancestor 3ad5913 origin/main   ->  YES
git merge-base --is-ancestor 8c5ab63 origin/main   ->  YES
```

Both the merge commit and the implementation commit are ancestors of `origin/main`.
`3ad5913` is in fact the tip of `origin/main`.

### 2.3 The merge commit is a real two-parent merge

```
sha       3ad5913be3b4b9b3ea15e527c533613ef1e71145
parents   ab94e065f3fe44ebb9275215ea855b1deb5b921d  8c5ab63f6ed61eec4f93e19d56a0c62396143c94
author    mihneapetrustefan-dotcom <mihneapetru.stefan@gmail.com>
committer GitHub <noreply@github.com>
date      2026-10-31T17:37:03+02:00  (15:37:03 UTC)
subject   Merge pull request #2 from mihneapetrustefan-dotcom/fix-nullable-evaluation-verdict
```

This matters because the merge strategy was a live question in the pre-merge review. The two
parents prove a **merge commit**, not a squash and not a rebase: the first parent is the
previous `main` (`ab94e06`), the second is the reviewed feature commit (`8c5ab63`) **unchanged**.
The feature commit's SHA is therefore still citable, and every report that quotes `8c5ab63`
remains accurate.

### 2.4 PR #2 metadata (GitHub API)

```
number            2
state             closed
merged            true
merged_at         2026-10-31T15:37:04Z
merged_by         mihneapetrustefan-dotcom
merge_commit_sha  3ad5913be3b4b9b3ea15e527c533613ef1e71145
commits           1          (8c5ab63 "Fix nullable model evaluation persistence")
changed_files     4
additions         767
deletions         22
head              fix-nullable-evaluation-verdict  8c5ab63
base              main                             ab94e06
created_at        2026-10-31T15:30:38Z
```

`merge_commit_sha` is trustworthy **here** only because the PR is closed and merged, and
because git independently confirms the same SHA with the right two parents. On an *open* PR
that field is GitHub's ephemeral test-merge commit and proves nothing — the distinction that
mattered during the PR #1 audit.

PR lifetime: opened 15:30:38 UTC, merged 15:37:04 UTC — **6 min 26 s**.

---

## 3. CI evidence

### 3.1 The post-merge run

| Field | Value |
|---|---|
| Workflow | `Tests` (`.github/workflows/tests.yml`, workflow_id `326953151`) |
| Run number | **#373** |
| Run ID | **`41215713925`** |
| Attempt | 1 (no re-runs) |
| Event | `push` |
| Branch | `main` |
| Head SHA | **`3ad5913be3b4b9b3ea15e527c533613ef1e71145`** — the merge commit |
| Status | `completed` |
| Conclusion | **`success`** |
| Created / started | 2026-10-31T15:37:06Z |
| Updated (finished) | 2026-10-31T15:40:44Z |
| Duration | **3 min 38 s** |
| Triggering actor | mihneapetrustefan-dotcom |
| URL | https://github.com/mihneapetrustefan-dotcom/MarketLens/actions/runs/41215713925 |

The run was triggered by the merge itself: the head SHA is the merge commit, the event is
`push`, and `created_at` is 2 seconds after `merged_at`.

### 3.2 Job and step breakdown (job `124579677497`, `test`)

```
step  1  Set up job                            success
step  2  Run actions/checkout@v4               success
step  3  Run actions/setup-python@v5           success
step  4  Install dependencies                  success   12 s
step  5  Run full test suite                   success   3 min 04 s
step  6  Check company registry for collisions success
step 11  Post Run actions/setup-python@v5      success
step 12  Post Run actions/checkout@v4          success
step 13  Complete job                          success
```

Every step succeeded. The gap in step numbering (6 to 11) is GitHub's reserved numbering for
post-run steps, not skipped work: the identical gap appears in run #372 and in the pre-fix
baseline run #371.

### 3.3 The `success` is genuine, not a masked failure

This is the check that mattered most. `pipeline.yml` sets `continue-on-error: true` on 16
stages, which rewrites a failed step's reported *conclusion* to `success` in both the API and
the web UI — the mechanism that hid the real failure in scheduled runs #11 to #16.

`tests.yml` was re-read at `3ad5913` (30 lines, blob `f19d1666...`) and contains **zero
occurrences of `continue-on-error`**. The reported `success` on run #373 is therefore the
runner's true result.

The workflow body, in full relevant part:

```yaml
on:
  push:
    branches: [main]
  pull_request:
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.12' }
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Run full test suite
        run: PYTHONPATH=src python -m unittest discover -s tests -t . -v
      - name: Check company registry for collisions
        run: PYTHONPATH=src python src/check_registry_collisions.py
```

### 3.4 Annotations

Two annotations on the test job of run #373, both runner-infrastructure, neither code-related:

| Level | Message |
|---|---|
| `warning` | "Node.js 20 is deprecated. The following actions target Node.js 20 but are being forced to run on Node.js 24: `actions/checkout@v4`, `actions/setup-python@v5`." |
| `notice` | "The `ubuntu-latest` label will migrate to Ubuntu 26 beginning October 19, 2026." |

**Zero failure-level annotations.** Both annotations are byte-identical on run **#372** (the PR
run) and on run **#371** (`23e1f1f`, *before* this change existed), which establishes they are
pre-existing platform notices and not a consequence of the merge. They are genuine future
maintenance items for the repository, but they are unrelated to this fix and affect every
workflow in the repo equally.

### 3.5 All check-runs on the merge commit

```
test                 completed  success   2 annotations  (github-actions)
build                completed  success   2 annotations  (github-actions)
deploy               completed  success   1 annotation   (github-actions)
report-build-status  completed  success   1 annotation   (github-actions)
```

Four check-runs, **all `success`**. The `build` / `deploy` / `report-build-status` triple is the
`pages build and deployment` run **#731** (`41215713717`, success, 15:37:06 to 15:37:53Z) that the
same push triggered. Their annotations were read individually and are the same two
infrastructure notices — nothing substantive.

Repo-wide, there are **0 queued and 0 in-progress runs** as of 15:46 UTC: the post-merge CI is
fully settled.

### 3.6 The pre-merge PR run, for comparison

| | #372 (PR) | #373 (post-merge) | #371 (pre-fix baseline) |
|---|---|---|---|
| Run ID | `41215195337` | `41215713925` | `41192449113` |
| Event | `pull_request` | `push` | `push` |
| Head SHA | `8c5ab63` | `3ad5913` | `23e1f1f` |
| Conclusion | success | success | success |
| Suite step | 3 min 17 s | 3 min 04 s | 3 min 05 s |
| Total | 3 min 41 s | 3 min 38 s | 3 min 27 s |

The fix was therefore green **twice** — once on the feature commit under `pull_request`, once on
the merge commit under `push` — and the suite duration is unchanged from the pre-fix baseline,
so the 36 added tests cost no measurable time and nothing began hanging or retrying.

---

## 4. The tested SHA contains the fix and the migration

Verified by content at `origin/main`, not by inspecting the local working copy.

### 4.1 Blob-level identity with the validated implementation

| File | blob on `origin/main` | blob on `8c5ab63` | |
|---|---|---|---|
| `scripts/train_models.py` | `2570b8c30d74df15...` | `2570b8c30d74df15...` | **MATCH** |
| `src/data_access/model_schema.py` | `fb872229b5e7d908...` | `fb872229b5e7d908...` | **MATCH** |
| `tests/data_access/test_model_evaluations_nullability.py` | `243ee099f9cfc4b9...` | `243ee099f9cfc4b9...` | **MATCH** |
| `tests/scripts/test_train_models.py` | `b402c82166ffcf57...` | `b402c82166ffcf57...` | **MATCH** |

All four blobs on `main` are byte-identical to the commit that passed the full 5,542-test local
suite. The merge introduced no content drift and resolved no conflicts in these files.

### 4.2 The persistence fix, read back from `origin/main`

`scripts/train_models.py`, lines 242 to 250 at `3ad5913`:

```python
        evaluation.effective_sample_size, int(evaluation.small_sample),
        # Three states, not two. `beats_all_baselines` is
        # Optional[bool] and is None when no baseline comparison was
        # usable -- which is NOT losing to the baselines. `int(None)`
        # raised TypeError here, and `or 0` would have recorded a loss
        # that src/autoresearch/observations.py then reports as fact.
        # Same convention as src/modeling/promotion.py.
        None if evaluation.beats_all_baselines is None
        else int(evaluation.beats_all_baselines),
        evaluation.abstention_rate,
```

A scan of the complete merged diff (`ab94e06..origin/main`) for the forbidden conversions
`or 0` and `int(bool(` produced exactly **one** hit — the words `or 0` inside the explanatory
comment above. No defaulting conversion exists in the merged code.

### 4.3 The SQLite migration, read back from `origin/main`

`src/data_access/model_schema.py` at `3ad5913`:

```
 52  (see `_relax_beats_all_baselines`).          <- module docstring reference
 70  _MODEL_EVALUATIONS_DDL = """                 <- shared DDL constant
 80          beats_all_baselines  INTEGER,        <- nullable; NOT NULL and DEFAULT 0 both gone
 91  _REBUILD_TABLE = "model_evaluations_rebuild"
106  def _relax_beats_all_baselines(conn) -> bool:
143      conn.execute("DROP TABLE IF EXISTS %s" % _REBUILD_TABLE)
144      conn.execute(_MODEL_EVALUATIONS_DDL % _REBUILD_TABLE)
218  conn.execute(_MODEL_EVALUATIONS_DDL % "model_evaluations")
221  _relax_beats_all_baselines(conn)             <- called from initialize_model_schema
```

Line 80 confirms the intended final shape on `main`: `beats_all_baselines INTEGER`, with both
`NOT NULL` and `DEFAULT 0` removed, as explicitly authorised. Neighbouring columns
(`sample_size`, `small_sample`) retain their `NOT NULL DEFAULT 0`, so the relaxation is scoped
to the one column that genuinely has three states.

### 4.4 The new tests are actually discoverable (not silently skipped)

A green suite proves nothing if the new file was never imported. CI runs
`python -m unittest discover -s tests -t .`, and since Python 3.11 `unittest` discovery requires
real packages — a directory without `__init__.py` is silently not traversed.

```
tests/__init__.py              blob 8b13789...  present
tests/data_access/__init__.py  blob 8b13789...  present
tests/data_access/test_model_evaluations_nullability.py  present
```

`tests/data_access/` is a proper package on `main`, so the 26 new migration tests were imported
and executed by run #373, as were the 10 new persistence tests in the already-packaged
`tests/scripts/`.

*Limitation, stated plainly:* the per-test log output would make this direct rather than
inferential, and the raw logs are **not** accessible — `GET /actions/runs/41215713925/logs`
returns **HTTP 403** without authentication, and `gh` is unavailable on this machine. The
evidence above (package layout + job success + unchanged suite duration) is strong but
indirect. The exact count of tests executed in CI is **not** verified from CI itself; it is
verified locally at the identical blob SHAs.

---

## 5. `origin/main` contains exactly the expected four files

```
git diff --name-status ab94e06 origin/main
M  scripts/train_models.py
M  src/data_access/model_schema.py
A  tests/data_access/test_model_evaluations_nullability.py
M  tests/scripts/test_train_models.py
```

```
 scripts/train_models.py                                 |  10 +-
 src/data_access/model_schema.py                         | 157 +++++++-
 tests/data_access/test_model_evaluations_nullability.py | 419 +++++++++++++
 tests/scripts/test_train_models.py                      | 203 +++++++++-
 4 files changed, 767 insertions(+), 22 deletions(-)
```

4 files, +767 / -22 — identical to the PR's own API-reported totals and to the staged diffstat
recorded before the commit. **No report Markdown, no data file, no config, no workflow and no
`.gitignore` / `.gitattributes` change entered `main`.** The ten dated reports under `docs/`
remain untracked locally, as intended.

`git diff --name-only ab94e06 origin/main -- .github/` is **empty**: the merge changed no
workflow file whatsoever.

---

## 6. `pipeline.yml` is unchanged, and when it next runs

### 6.1 Unchanged

`.github/workflows/pipeline.yml` is blob **`324203be3113590c12935a836164a60e8d7bc7d6`** at every
one of `f05ce23`, `23e1f1f`, `ab94e06`, `8c5ab63`, `3ad5913` and `origin/main` — one identical
blob across all six. The last commit to touch the file is **`f05ce23`, 2026-09-19**
("Fix the daily pipeline: stop the duplicate run, retry the upload, heal TD-02"), six weeks
before this work. Neither PR #2 nor the merge altered it.

### 6.2 Next scheduled execution

The two crons in `pipeline.yml`, unchanged:

```yaml
- cron: '0 2 * * 0'   # duminica — complet, cu preturi
- cron: '0 2 * * 3'   # miercuri — reimprospatare, fara preturi
```

Reference time 2026-10-31 15:42 UTC (a **Saturday**):

| Schedule | Next execution (UTC) | In | Variant |
|---|---|---|---|
| `0 2 * * 0` | **2026-11-01 02:00** | **~10 h 18 m** | **FULL chain, including the price cache (~2 h 30 m, calls Polygon)** |
| `0 2 * * 3` | 2026-11-04 02:00 | ~3 d 10 h | refresh, no price cache (~7 min) |

**The next execution is the full Sunday variant, roughly ten hours from this verification.**

That run is the first time the fix executes against production. `pipeline.yml:197` runs
`python scripts/train_models.py --apply`, and `train_models.py:303` calls
`initialize_model_schema(conn)` — which is where `_relax_beats_all_baselines` fires. The
migration will therefore run on the production database **at the `train_models` stage of
tomorrow's 02:00 UTC run**, before the `predict` (line 215) and `generate_signals` (line 220)
stages that also call the same initializer and will find the work already done (the function
returns early when the column is already nullable).

Production callers of `initialize_model_schema`, exhaustively:
`scripts/train_models.py`, `scripts/predict.py`, `scripts/generate_signals.py`,
`scripts/promote_model.py`.

**The daily pipeline will not trigger the migration.** `daily.yml` (crons `0 13`, `30 16`,
`15 21` daily — next at 16:30 UTC today) runs `run_daily.py`,
`scripts/migrate_news_to_canonical.py`, `scripts/archive_old_articles.py` and
`scripts/reduce_database_size.py`. None of them references `model_schema`, and `run_daily.py`'s
72 imports contain no path to any of the four callers. Verified, not assumed.

`train_models.yml` exists as a separate workflow but has **no cron** — `workflow_dispatch` only.
Across all 26 workflows on `3ad5913`, only `daily.yml` and `pipeline.yml` carry schedules.

---

## 7. Warnings

| Warning | Severity | Attributable to this change? |
|---|---|---|
| Node.js 20 deprecation (`actions/checkout@v4`, `actions/setup-python@v5` forced onto Node 24) | low, future | **No** — present on pre-fix run #371 and on every workflow in the repo |
| `ubuntu-latest` migrating to Ubuntu 26 from 2026-10-19 | low, future | **No** — same |
| `git add` reported "LF will be replaced by CRLF" for the new test file | none | Expected under `core.autocrlf=true`; the committed blob is LF, matching every peer test file. CI (Linux) is unaffected |

No warning in any form was introduced by this merge.

---

## 8. Unresolved risks

1. **The migration has never run against the production database.** It is proven correct by 26
   isolated tests — including adversarial fault injection proving the rollback path, and a
   negative control reproducing both original failure modes — but every one of those ran on
   temporary SQLite files. Tomorrow 02:00 UTC is its first contact with the real 139 MB
   `db-latest`. *Assumption, not verified fact (verifying it would require opening the
   production DB or a backup, which this task forbids):* the production table still carries the
   old `INTEGER NOT NULL DEFAULT 0` shape, so the rebuild path — not the early return — is what
   will execute.

2. **Mitigation is in place but is manual.** Two verified pre-pipeline backups exist from
   earlier today (`marketlens-db-latest-2026-10-31.db` and
   `marketlens-db-latest-after-manual-run-2026-10-31.db`, both `quick_check` + `integrity_check`
   clean, both SHA-256 recorded). Recovery, if the migration were to fail mid-flight, is a
   manual re-upload. The migration's own safety net is a single transaction with an explicit
   `ROLLBACK` on any exception plus a row-count equality check and a
   `PRAGMA foreign_key_check`, so a partial rebuild should not be reachable — but "should not"
   is reasoning, not an observation on production data.

3. **The lost evaluations are not recovered by this fix.** Before the fix, an unjudgeable verdict
   raised `TypeError` and the **whole evaluation row failed to persist** — it was never written
   as a `0`. Two consequences: the good news is that no historical row mis-encodes "unavailable"
   as "lost to baseline", so `src/autoresearch/observations.py` has never reported a false loss;
   the bad news is that the evaluations from scheduled runs #11 to #16 are simply **absent** and
   will only reappear when training re-runs and re-evaluates those models.

4. **The root cause of scheduled runs #11 to #16 is still only partly established.** The
   investigation proved exactly one stage failed per run (2 red annotations vs 0 green) and that
   no code changed in the window, so the trigger is data or environment rather than code — but
   *which* stage, and the stage's actual error text, remain unread because
   `GET /actions/runs/{id}/logs` requires an authenticated token with `actions:read` and none is
   available here. It is consistent with, but not proven to be, this persistence defect. If
   tomorrow's run is green end-to-end, that is the strongest available evidence; if it fails
   again at a different stage, a second, independent defect exists.

5. **Whether the triggering data condition still holds is unknown.** If no model happens to
   produce an unjudgeable verdict in tomorrow's run, the run will go green without ever
   exercising the new `None` branch at line 248. A green run is then necessary but not
   sufficient to confirm the fix in production.

6. **Housekeeping, non-blocking:** the local `main` branch is 272 commits behind
   `origin/main`, and the merged remote branch `origin/fix-nullable-evaluation-verdict` still
   exists. Neither affects anything — work happens on fresh branches cut from `origin/main`, and
   the branch is now fully contained in `main`
   (`git merge-base --is-ancestor HEAD origin/main` -> yes). Deleting the branch was explicitly
   out of scope and was not done.

`research/protected_tests/ledger.jsonl` is unchanged at 633 bytes and
`git diff HEAD -- research/` is empty: **D20 untouched.**

---

## 9. Recommended next action

**Let tomorrow's 02:00 UTC Sunday pipeline run as scheduled, and inspect the `train_models`
stage's outcome specifically — not the run's overall conclusion.**

The reason the stage matters more than the run: `pipeline.yml` marks all 16 stages
`continue-on-error: true`, so a failed `train_models` stage still reports `success` in both the
API and the web UI. Only the final summary step, which sums the pre-override `outcome` values,
exits non-zero. Read the stage-level outcome, or the run's annotation counts, rather than the
green tick.

Three things worth confirming after that run:

1. `train_models` completed without `TypeError`, and the summary step did not flag it.
2. The migration ran once and only once — the later callers (`predict`, `generate_signals`)
   should take the early-return path.
3. At least one `model_evaluations` row was written with `beats_all_baselines IS NULL`. That is
   the positive confirmation that the new branch actually executed in production. If none
   exists, the fix is installed but still unexercised, and the verdict on runs #11 to #16 stays
   open.

No action is needed before then. Nothing about the merge or its CI requires intervention.

---

## 10. Evidence index and method

Read-only commands used, all offline git or unauthenticated public GitHub API:

```
git fetch origin --prune
git rev-parse origin/main
git merge-base --is-ancestor <sha> origin/main
git log -1 --format=... 3ad5913 ; git rev-list --parents -n 1 3ad5913
git diff --stat / --name-status ab94e06 origin/main
git ls-tree [-r] 3ad5913 <path> ; git cat-file blob <sha>
git grep -n initialize_model_schema 3ad5913 -- "*.py"
GET /repos/.../actions/runs?per_page=15
GET /repos/.../actions/runs/41215713925        and /jobs
GET /repos/.../actions/runs/41215195337/jobs   (PR run #372)
GET /repos/.../actions/runs/41192449113/jobs   (baseline #371)
GET /repos/.../check-runs/{job_id}             and /annotations
GET /repos/.../commits/3ad5913.../check-runs
GET /repos/.../pulls/2  and /commits  and /files
GET /repos/.../actions/runs?status=queued|in_progress
```

Note on method: workflow file contents at a revision were read via
`git ls-tree` + `git cat-file blob` rather than `git show <rev>:<path>`, because this shell
mangles the `rev:path` argument into a Windows path and the command fails. Timestamps are UTC
unless a `+02:00` offset is shown.

Access limitation, restated: **raw CI logs are unavailable.**
`GET /actions/runs/{id}/logs` returns HTTP 403 unauthenticated, `gh` is not installed, and no
`GH_TOKEN` / `GITHUB_TOKEN` is set. What is missing specifically is a token with `actions:read`.
Every CI claim in this report rests on run, job, step, check-run and annotation metadata, all of
which are readable without authentication — not on log text.

---

## 11. Final status

**MERGE AND CI VERIFIED**

PR #2 is merged into `main` as a true two-parent merge commit `3ad5913`, preserving the reviewed
commit `8c5ab63` unchanged. The merge triggered `Tests` run **#373** (`41215713925`) on the merge
commit, which completed **`success`** in 3 min 38 s with every step green, four green check-runs
on the commit, and zero failure annotations — a conclusion that is trustworthy because
`tests.yml` has no `continue-on-error`. All four implementation files on `origin/main` are
byte-identical to the validated commit, the nullable persistence fix and the SQLite migration
are both present in the tested tree, and `pipeline.yml` is untouched. Its next execution is the
full Sunday chain at **2026-11-01 02:00 UTC**, which will be the migration's first contact with
the production database.
