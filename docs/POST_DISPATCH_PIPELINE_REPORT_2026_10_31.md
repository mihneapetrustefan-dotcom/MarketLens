# Post-Dispatch Verification — Manual `pipeline.yml` Run

**Repository** MarketLens · `mihneapetrustefan-dotcom/MarketLens`
**Run** `Research Pipeline (all stages, automatic)` **#17**, id
**`41194640420`**, event `workflow_dispatch`
**Date** 2026-10-31
**Mode** Read-only against GitHub, plus one new local verification copy of
the published database. No workflow was run or dispatched, `db-latest` was
not modified, nothing was uploaded, neither backup was altered, no
financial-data provider was contacted, no pipeline script was executed, no
source or workflow file was edited, and nothing was committed or pushed.

**Method** Run and step results were read from the GitHub REST API; the
release asset metadata was compared against the copy captured before the
run in `docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md`; the newly published
database was downloaded to a separate file and verified with read-only
SQLite; and the two backups were compared schema-to-schema and row-count
to-row-count. Statements are **VERIFIED** when a command in section 9
produced them, **INFERRED** when they follow necessarily from the
workflow's own logic, and **ASSUMPTION** otherwise.

---

## 1. Objective and scope

Verify what the manual dispatch actually did — not what it appeared to do.
Specifically: identify the run, record every step outcome, confirm the
database was really published to `db-latest`, capture and verify the
published database as a second backup without disturbing the first, compare
the two, and confirm whether the dashboard commit reached `main`.

Out of scope: running anything, and any write to GitHub.

---

## 2. Run identity — VERIFIED

| Field | Value |
|---|---|
| Workflow | Research Pipeline (all stages, automatic) |
| Run number | **#17** |
| Run id | **41194640420** |
| URL | https://github.com/mihneapetrustefan-dotcom/MarketLens/actions/runs/41194640420 |
| Event | **`workflow_dispatch`** |
| Actor | `mihneapetrustefan-dotcom` |
| Branch | `main` |
| Head SHA | **`23e1f1f97ae8df6c4cdcf9221751506d351ce78e`** — the PR #1 merge commit |
| Run started | 2026-10-31T10:54:27Z |
| Run updated | 2026-10-31T10:55:49Z |
| Job window | 2026-10-31T10:54:30Z → 2026-10-31T10:55:48Z |
| **Job duration** | **78 s (1 min 18 s)** — matches the reported figure exactly |
| Status / conclusion | `completed` / **`success`** |
| Job id / runner | `124518241595` / GitHub Actions 1000002831 |

The run executed against the merge commit itself, so it tested the merged
code rather than the pre-merge tree. The 82-second run-level window versus
the 78-second job window is queueing and bookkeeping.

---

## 3. All stage outcomes — VERIFIED

Every one of the job's 29 steps, as reported by the API:

| # | Step | Conclusion | Elapsed |
|---|---|---|---|
| 1 | Set up job | success | <1 s |
| 2 | Checkout repository | success | 3 s |
| 3 | Decide what this run does | success | <1 s |
| 4 | **Download database from release** | **success** | 4 s |
| 5 | Set up Python | success | <1 s |
| 6 | Install dependencies | success | 10 s |
| 7 | 1/16 Backfill article entities | success | 1 s |
| 8 | 2/16 Populate events | success | 1 s |
| 9 | 3/16 Fuse events | success | <1 s |
| 10 | **4/16 Cache price candles** | **skipped — EXPECTED** | — |
| 11 | 5/16 Build event studies | success | 4 s |
| 12 | 6/16 Build research observations | success | 1 s |
| 13 | 7/16 Compute features | success | 10 s |
| 14 | **8/16 Train models** | **skipped — EXPECTED** | — |
| 15 | 9/16 Predict (EXPERIMENTAL) | success | <1 s |
| 16 | 10/16 Generate signals | success | <1 s |
| 17 | 11/16 Measure outcomes | success | 16 s |
| 18 | 12/16 Attribute errors | success | <1 s |
| 19 | 13/16 Build trading memory | success | 4 s |
| 20 | 14/16 Propose experiments (drafts only) | success | <1 s |
| 21 | 15/16 Observe and triage research questions | success | <1 s |
| 22 | 16/16 Rebuild dashboard | success | 10 s |
| 23 | **Upload updated database to release** | **success** | 9 s |
| 24 | **Commit the rebuilt dashboard** | **success** | 2 s |
| 25 | **Report what actually ran** | **success** | <1 s |
| 49 | Post Set up Python | success | <1 s |
| 50 | Post Checkout repository | success | <1 s |
| 51 | Complete job | success | <1 s |

**The two skips are expected, not failures.** Both are the dispatch inputs
working as designed: stage 4 carries
`if: steps.plan.outputs.prices == 'true'` and `include_price_cache=false`
made `prices=false`; stage 8 carries `if: steps.plan.outputs.train == 'true'`
and `train=false`. **No step failed, and nothing was cancelled.**

### 3.1 Why step 25 is the only trustworthy pass/fail signal — INFERRED

All sixteen stages carry `continue-on-error: true`. For such a step the
API reports the post-`continue-on-error` **conclusion**, which is
`success` even when the step actually failed; the pre-override `outcome` is
not exposed by the jobs endpoint. **A stage conclusion of `success` is
therefore not by itself proof that the stage succeeded.**

What *is* proof is step 25, "Report what actually ran". It sums
`steps.sNN.outcome` — the pre-override value — and `exit 1`s if any equals
`failure`. **Step 25 concluded `success`, so the failure count was zero,
so no stage reported a `failure` outcome.** That is the rigorous basis for
calling this run clean, and it is independent of how the API renders the
individual stage conclusions. The run-level conclusion of `success` says
the same thing, since step 25 is not `continue-on-error`.

---

## 4. Database upload verification — VERIFIED

The `db-latest` asset metadata, before the run (captured in this session at
10:4x UTC, pre-dispatch) and after:

| Asset field | **Before the run** | **After the run** |
|---|---|---|
| Asset id | `693916554` | **`695131260`** — a different asset |
| Name | `marketlens.db` | `marketlens.db` |
| Size | 303,603,712 | **308,383,744** (**+4,780,032 bytes**) |
| State | `uploaded` | `uploaded` |
| Created | 2026-10-31T00:50:44Z | **2026-10-31T10:55:36Z** |
| Updated | 2026-10-31T00:50:53Z | **2026-10-31T10:55:44Z** |
| Asset count on tag | 1 | 1 |

**The upload demonstrably succeeded.** The asset id changed — `--clobber`
deletes and re-uploads, so a new id is exactly the expected fingerprint of
a real replacement — and the asset's created/updated timestamps
(10:55:36Z / 10:55:44Z) fall precisely inside step 23's window
(10:55:35Z → 10:55:44Z). The release itself is otherwise unchanged: same
release id `378607152`, same tag `db-latest`, same `published_at`
2026-08-28T16:10:09Z, still exactly one asset.

The database grew by 4.56 MiB, which is consistent with the additive row
counts in section 7.

---

## 5. New verification copy — VERIFIED

| | |
|---|---|
| **Full path** | `C:\Users\GeorgetaS\Documents\MarketLensBackups\marketlens-db-latest-after-manual-run-2026-10-31.db` |
| Temporary file | `…​.db.part`, removed by the rename |
| Advertised size | 308,383,744 bytes |
| Downloaded size | **308,383,744 bytes — exact match** |
| `curl` result | exit `0`, HTTP `200` |
| **SHA-256** | **`c8ee256db29b7f7fd174b43cdd4f66f812550b6854b696501c144e1042df5fac`** |
| File mtime (UTC) | 2026-10-31T10:59:45.709Z |
| Free space before | 11,272,089,600 bytes (10.50 GB) against 294.10 MiB needed |

The target filename did not exist beforehand; the download went to a
`.part` file and was renamed with `[System.IO.File]::Move` only after the
size check, under a guard that would have aborted rather than overwrite.
An internal cross-check agrees: `page_size × page_count = 4096 × 75289 =
308,383,744`, exactly the file size — no truncation, no trailing bytes.

### 5.1 Integrity — both checks `ok`

Opened read-only via
`file:…/marketlens-db-latest-after-manual-run-2026-10-31.db?mode=ro`
(Python `sqlite3`, library 3.49.1). No write connection, no migration,
repair or vacuum.

| Check | Result | Duration |
|---|---|---|
| `PRAGMA quick_check` | **`ok`** | 9.1 s |
| `PRAGMA integrity_check` | **`ok`** | 11.0 s |

**The checks did not modify the file — VERIFIED three ways:** size
identical before and after (308,383,744 / 308,383,744); mtime identical to
the microsecond (`1793444385.7090714` both times); and **no `-wal`, `-shm`
or `-journal` side file was created.**

### 5.2 The original backup was not touched — VERIFIED

| | Recorded 2026-10-31 (pre-run) | Re-measured now |
|---|---|---|
| SHA-256 | `af34fb88cb1dcf537144795d995a92e16565579621bb3ab39bf8f9eaa8e8e4bb` | **identical** |
| Size | 303,603,712 | **identical** |
| mtime (UTC) | 2026-10-31T10:43:15.300Z | **identical** |

`marketlens-db-latest-2026-10-31.db` is byte-for-byte the pre-run snapshot.
Two independent generations of backup now exist side by side.

---

## 6. Dashboard commit — VERIFIED, it reached `main`

| | |
|---|---|
| Commit | **`ab94e065f3fe44ebb9275215ea855b1deb5b921d`** |
| Author | `marketlens-bot` |
| Date | 2026-10-31 10:55:44 +0000 |
| Subject | `Pipeline run 2026-10-31 10:55 UTC` |
| Changes | **1 file changed, 1 insertion(+), 1 deletion(−)** — `docs/index.html` only |
| Position | tip of `origin/main`, directly on top of the merge commit `23e1f1f` |

This is a genuine confirmation rather than an absence of evidence: the
workflow's push is written `git push || true`, so a failed push would have
been silent and the step would still have concluded `success`. Fetching
`origin/main` and finding the commit there proves the push landed. The
commit touches nothing but the dashboard, as designed.

---

## 7. Comparison of the two backups — VERIFIED

Task 11's instruction not to assume identical contents is well founded:
the databases differ, and they differ in exactly the direction a successful
additive run predicts.

| Property | Pre-run backup | Post-run backup |
|---|---|---|
| Size | 303,603,712 | 308,383,744 (+4,780,032) |
| Pages × page size | 74,122 × 4096 | 75,289 × 4096 |
| `schema_version` | 636 | **637** (+1) |
| `journal_mode` | `delete` | `delete` |
| `encoding` | UTF-8 | UTF-8 |
| `user_version` | 0 | 0 |
| Tables / indexes | 72 / 166 | **72 / 166** |
| SHA-256 | `af34fb88…` | `c8ee256d…` |

### 7.1 Schema delta — exactly one column, and it is PR #1's

| Item | Before | After | Reading |
|---|---|---|---|
| Tables added / removed | — | **none / none** | no table was created or dropped |
| `experiment_runs.cohort_digest` | absent | **present** | **PR #1's migration applied**, and it is the single change that accounts for `schema_version` 636 → 637 |
| `experiments.baseline_description` | present | present | already existed; the `PRAGMA table_info` guard correctly made this ALTER a no-op |
| `experiments.candidate_description` | present | present | same — guard worked |
| `price_cache_vintage_checks` (table) | absent | **still absent** | expected: only `initialize_price_cache_schema` creates it, and that runs inside the skipped stage 4 |

No column was removed from any table. The migration behaved exactly as the
pre-merge audit predicted: additive, idempotent, and silent where the
column already existed.

### 7.2 Row-count delta — additive everywhere, nothing lost

| Table | Before | After | Δ |
|---|---|---|---|
| `article_entities` | 48,281 | 48,634 | **+353** |
| `canonical_events` | 126 | 134 | **+8** |
| `event_studies` | 1,281 | 1,295 | **+14** |
| `event_study_returns` | 13,969 | 14,065 | **+96** |
| `event_study_volatility` | 1,243 | 1,256 | **+13** |
| `event_study_volume` | 1,211 | 1,212 | **+1** |
| `research_observations` | 1,281 | 1,295 | **+14** |
| `research_features` | 38,630 | 39,047 | **+417** |
| `predictions` | 3,382 | 3,394 | **+12** |
| `signals` | 513 | 524 | **+11** |
| `trained_models` | 14 | **14** | **0** — training was skipped and nothing overwrote a model |
| `price_candle_cache` | 155,954 | **155,954** | **0** — stage 4 truly made no price write |
| `price_cache_requests` | 1,912 | **1,912** | **0** — and recorded no new request |
| `outcome_measurements` | 25,067 | 25,067 | 0 |
| `outcome_aggregates` | 3,769 | 3,769 | 0 |
| `trading_experiences` | 25,067 | 25,067 | 0 |
| `error_attributions` | 28,428 | 28,428 | 0 |
| `attribution_evidence` | 68,295 | 68,295 | 0 |
| `memory_patterns` / `memory_pattern_evidence` | 800 / 131,613 | 800 / 131,613 | 0 |
| `experiments` | 46 | 46 | 0 |
| `experiment_runs` / `experiment_results` / `experiment_artifacts` | 0 / 0 / 0 | 0 / 0 / 0 | 0 |
| `autoresearch_questions` | 36 | 36 | 0 |
| `signal_outcomes` | 10 | 10 | 0 |

**Every delta is non-negative.** The chain ingested 353 entity links, 8 new
canonical events, 14 event studies and observations, 417 features, 12
predictions and 11 signals. The zeroes corroborate the skips
independently of the step log: `trained_models` unchanged proves stage 8
wrote nothing, and `price_candle_cache` plus `price_cache_requests`
unchanged prove stage 4 contacted no provider and recorded nothing. Stages
11–15 ran and completed without adding rows, which is the expected result
when no outcome window has newly resolved — **ASSUMPTION**: that reading is
inference from the counts, not from the stage logs, which are not readable
(section 8).

`experiment_runs` holding zero rows also explains why adding
`cohort_digest TEXT NOT NULL DEFAULT ''` was risk-free: there was nothing
to backfill.

---

## 8. Warnings, failures, skips and limitations

| Item | Classification | Detail |
|---|---|---|
| Stage 4 skipped | **Expected skip** | `include_price_cache=false` → `prices=false`. Confirmed twice: the step `if`, and zero price-table growth |
| Stage 8 skipped | **Expected skip** | `train=false`. Confirmed twice: the step `if`, and `trained_models` unchanged at 14 |
| Failed steps in run #17 | **None** | All 29 steps concluded `success` except the two intended skips |
| Warnings | **None observable** | Annotations are not exposed on the endpoints used; **ASSUMPTION** that none exist, based on step 25 passing |
| Step logs unreadable | **Limitation** | `GET …/logs` returns `403 Must have admin rights to Repository` unauthenticated, and `gh` is not installed on this machine. The `$GITHUB_STEP_SUMMARY` table printed by step 25 could not be read; its **exit status** was used instead, which carries the same information for pass/fail but not the per-stage wording |
| `continue-on-error` masks stage failures in the API | **Limitation, important** | See 3.1. Stage conclusions cannot be taken at face value; step 25's status is the real signal |
| **Runs #11–#16 all failed** | **Pre-existing, unresolved** | Six consecutive *scheduled* runs failed: #11 (10-11), #12 (10-14), #13 (10-18), #14 (10-21), #15 (10-25), #16 (10-28). The last green scheduled run was **#10, 2026-10-07**. In run #16 the only non-success steps were stage 4 (`skipped`, expected on a Wednesday refresh) and **"Report what actually ran" (`failure`)** — which by 3.1 means at least one stage reported a `failure` outcome while every stage's conclusion still read `success`. **Which stage, and why, cannot be determined without the logs.** These failures predate the merge |
| Neither modified script ran | **Limitation, important** | PR #1 modified exactly two pipeline scripts — `cache_price_candles.py` and `train_models.py` — and this run **skipped both**. The run validated the fourteen unmodified stages and the `experiment_schema` migration; it did not exercise the merge's riskiest code |
| `price_cache_vintage_checks` not yet created | **Observation** | Sunday's run will be the first to create it, inside the first execution of the rewritten fetch planner |
| `download_count` still 0 | **Observation** | Unchanged across both downloads; GitHub's counter evidently does not reflect redirected object fetches. No bearing on contents |
| Backups are single local copies | **Risk** | Both files sit on drive `C:` of one machine (10.19 GB free after this download). Not offsite, not redundant |
| Restore never rehearsed | **Unresolved** | Rehearsing would mean uploading over `db-latest`, which is forbidden here. Readability is proven; restorability is not |

---

## 9. Evidence — commands used

All read-only against GitHub (`GET` only — no `POST`, `PATCH`, `PUT` or
`DELETE`); no credential was read or exposed; `gh` was not used.

```
# run identity and step results
curl -sS -H 'Accept: application/vnd.github+json' \
  .../actions/workflows/pipeline.yml/runs?per_page=10        # 17 runs; #17 is the dispatch
curl ... /actions/runs/41194640420/jobs                      # 29 steps, per-step conclusions
curl ... /actions/runs/40652302363/jobs                      # run #16, for the failure context

# release asset, after the run, diffed against the pre-run capture
curl ... /releases/tags/db-latest -o release_after_run.json
  # asset id 693916554 -> 695131260 ; size 303,603,712 -> 308,383,744
  # created/updated 10:55:36Z / 10:55:44Z, inside step 23's window

# dashboard commit
git fetch --no-tags origin main ; git rev-parse origin/main
git log origin/main -5 --format='%h %an %ad %s' --date=iso
git show --stat ab94e06                                      # 1 file, docs/index.html

# new verification copy
Get-PSDrive C ; Test-Path <new file>                          # 10.50 GB free ; False
curl -sS -L --fail-with-body -w '%{http_code}' -o '<new>.part' \
  https://github.com/.../releases/download/db-latest/marketlens.db
[System.IO.File]::Move($part, $new)                           # guarded by size + existence checks
Get-FileHash <new> -Algorithm SHA256                          # before and after the SQLite checks
Get-FileHash <original> -Algorithm SHA256                     # proof the first backup is untouched

# read-only SQLite verification and comparison (python -I, scripts outside the backup
# directory, paths passed as arguments)
sqlite3.connect('file:<path>?mode=ro', uri=True)
  PRAGMA quick_check / integrity_check / page_size / page_count /
         journal_mode / schema_version / user_version / encoding
  SELECT COUNT(*) FROM sqlite_master WHERE type IN ('table','index')
  PRAGMA table_info(<table>) on both backups, diffed
  SELECT COUNT(*) FROM <table> on both backups, for 24 stage-output tables
  os.stat() before and after; existence check for -wal / -shm / -journal
```

**Files created by this task:** the new backup (outside the repository) and
this report. Nothing else was written.

---

## 10. Final status

### COMPLETE

Every task was carried out and each conclusion rests on evidence
reproducible from section 9:

- The dispatch is identified unambiguously: run **#17**, id
  **41194640420**, `workflow_dispatch`, head `23e1f1f` (the merge commit),
  78-second job, conclusion **success**.
- All 29 steps accounted for. **No failures.** The two skips — stages 4
  and 8 — are the dispatch inputs working as intended, each confirmed a
  second time by zero growth in the tables those stages write.
- Step 25 concluded `success`, which by the workflow's own logic means
  **zero stages reported a `failure` outcome** — the one claim that
  `continue-on-error` cannot mask.
- The upload **really happened**: a new asset id, +4,780,032 bytes, and
  created/updated timestamps inside step 23's window.
- The published database is **intact**: exact size match, `quick_check`
  `ok`, `integrity_check` `ok`, internal page product equal to the file
  size, SHA-256 `c8ee256d…`, unmodified by verification.
- The pre-run backup is **untouched** — identical hash, size and mtime.
- PR #1's `experiment_runs.cohort_digest` migration **applied**, the two
  already-present columns were correctly skipped, and **no table or column
  was dropped**. Every row-count delta is non-negative.
- The dashboard commit `ab94e06` **reached `main`**, touching only
  `docs/index.html`.

Two caveats carry forward, both honest limits rather than problems with
this run: the run skipped both scripts PR #1 modified, and six consecutive
scheduled runs before the merge failed for a reason the inaccessible logs
will not disclose.

---

## 11. Recommended next action

**Let the Sunday 2026-11-01 02:00 UTC scheduled run proceed**, with both
backups in place. Precautions 1 and 2 of
`docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` are now satisfied: a verified
recovery copy exists in two generations, and the fourteen cheap stages plus
the `experiment_schema` migration have been exercised attended, clean, on
the merge commit.

**Afterwards, check these four things specifically**, because Sunday is the
first run of code this dispatch did not touch:

1. **Stage 4's duration.** It executes the rewritten fetch planner for the
   first time, which deliberately re-fetches ranges that had been recorded
   as covering the future. Watch for it approaching
   `timeout-minutes: 240`.
2. **`price_cache_vintage_checks`.** The table will be created on that
   run. Any row with `consistent = 0` is a detected adjustment-vintage
   break — and the detection only warns, it does not stop the candles
   being stored.
3. **`trained_models`.** It should gain exactly one row (currently 14 →
   expect 15), still `ridge_abnormal_return`, and still unpromoted.
4. **Step 25's status, not the stage conclusions.** If it fails while
   every stage reads `success`, that is the signature of the #11–#16
   failures and the point at which the logs become worth obtaining.

Separately, worth doing when convenient: copy one backup to a second
physical location, and — if the #11–#16 scheduled failures matter beyond
curiosity — read run #16's logs from an authenticated session, since that
is the one question this audit could not answer.

---

**New verification copy (full local path, outside the repository):**
`C:\Users\GeorgetaS\Documents\MarketLensBackups\marketlens-db-latest-after-manual-run-2026-10-31.db`

**Original pre-run backup, unchanged:**
`C:\Users\GeorgetaS\Documents\MarketLensBackups\marketlens-db-latest-2026-10-31.db`

**This report:** `docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md`
