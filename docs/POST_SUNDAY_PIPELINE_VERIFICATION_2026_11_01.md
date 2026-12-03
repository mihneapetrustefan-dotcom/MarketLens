# First Full Sunday Pipeline After PR #2 — Verification

**Date:** 2026-11-01
**Verification window:** 2026-11-01 10:28–12:40 UTC
**Repository:** `mihneapetrustefan-dotcom/MarketLens` (confirmed from `git remote -v`)
**Scope:** read-only inspection of scheduled pipeline run #18, plus one new verification copy
of the published database downloaded outside the repository.

**FINAL STATUS: SUCCESS**

No workflow was run or dispatched. No pipeline script, training or evaluation was executed. No
provider was contacted. `db-latest` was not modified and nothing was uploaded. Neither
pre-existing backup was written to. No source, test or workflow file was changed; nothing was
committed or pushed. D20 untouched.

---

## 1. Run identity and commit

### 1.1 The run

| Field | Value |
|---|---|
| Workflow | `Research Pipeline (all stages, automatic)` (`.github/workflows/pipeline.yml`, id `350321545`) |
| Run number | **#18** |
| Run ID | **`41288953846`** |
| Attempt | 1 (no re-runs) |
| Event | **`schedule`** |
| Branch | `main` |
| Head SHA | **`7161ef41eb210008ad81271bbdf191a2d7e7f268`** |
| Status / conclusion | `completed` / **`success`** |
| Created / started | 2026-11-01T09:27:37Z |
| Finished | 2026-11-01T09:47:37Z |
| Duration | **20 min 00 s** |
| Job | `pipeline`, id `124795991883`, 09:27:40Z → 09:47:36Z |
| URL | https://github.com/mihneapetrustefan-dotcom/MarketLens/actions/runs/41288953846 |

This is the only pipeline run in existence for 2026-11-01. A listing of **every** Actions run
created today returns exactly four: the daily pipeline (#291, 00:08Z, success), a pages
deployment for its commit (#734), this pipeline run (#18), and the pages deployment its own
commit triggered (#735, 09:47:34Z). There is no second, hidden or re-run attempt.

### 1.2 It was the Sunday FULL variant — verified mechanically

`pipeline.yml:98-107` decides the price cache:

```bash
elif [ "${{ github.event.schedule }}" = "0 2 * * 0" ]; then
  PRICES="true"
else
  PRICES="false"
fi
```

Stage 4 (`Cache price candles`) **executed for 18 min 07 s** rather than being skipped.
Because that step is gated on `steps.plan.outputs.prices == 'true'` and nothing else can set it
for a `schedule` event, its execution is proof that the `0 2 * * 0` Sunday cron fired and that
this was the full chain including price caching. (Verified consequence, not an assumption about
which cron ran.)

### 1.3 Scheduled for 02:00 UTC, actually started 09:27 UTC

The cron is `0 2 * * 0`; the run was created at **09:27:37Z** — a **7 h 27 m** delay. This is
GitHub's scheduled-run queueing, not a repository fault, and it is the historical norm here, not
a new symptom:

| Run | Date | Cron time | Actual start | Delay |
|---|---|---|---|---|
| #11 | 2026-10-11 | 02:00 | 08:02:58Z | 6 h 03 m |
| #13 | 2026-10-18 | 02:00 | 06:49:06Z | 4 h 49 m |
| #15 | 2026-10-25 | 02:00 | 07:07:35Z | 5 h 08 m |
| #16 | 2026-10-28 | 02:00 | 07:47:02Z | 5 h 47 m |
| **#18** | **2026-11-01** | **02:00** | **09:27:37Z** | **7 h 27 m** |

Consequence worth noting: `pipeline.yml:35-37` picks 02:00 deliberately to stay clear of the
daily pipeline's 13:00 / 16:30 / 21:15 UTC slots. With a 7½-hour drift the full chain actually
ran 09:27–09:47, and a long Sunday run could overlap the 13:00 daily job. It did not today
(finished 3 h 12 m before it), and `concurrency: marketlens-data-write` serialises the two in any
case — but the stated safety margin is being eroded by the queueing delay, not by the schedule.

### 1.4 The run used a commit containing PR #2

```
git merge-base --is-ancestor 3ad5913 7161ef4  ->  YES   (merge commit)
git merge-base --is-ancestor 8c5ab63 7161ef4  ->  YES   (fix commit)
```

`7161ef4` is three commits past the merge (`d35650f`, `bf29e18`, `7161ef4` — all automated
dashboard/data commits). All four implementation files at `7161ef4` are **byte-identical by blob
hash** to `8c5ab63`:

| File | at `7161ef4` vs `8c5ab63` |
|---|---|
| `scripts/train_models.py` | MATCH |
| `src/data_access/model_schema.py` | MATCH |
| `tests/data_access/test_model_evaluations_nullability.py` | MATCH |
| `tests/scripts/test_train_models.py` | MATCH |

So the code that ran in production is exactly the reviewed, CI-verified code.

---

## 2. Outcome of all 16 stages

### 2.1 Why the green ticks alone would not be enough — and what replaces them

All 16 stages carry `continue-on-error: true`, which rewrites a failed step's **conclusion** to
`success` while leaving its **outcome** as `failure`. The per-step conclusions below are
therefore *not* the evidence.

The evidence is the final step. `pipeline.yml:347-393`, `Report what actually ran`, carries
`if: always()` and **no `continue-on-error`**. It sums the pre-override `steps.sNN.outcome`
values and ends with:

```bash
[ "$o" = "failure" ] && FAILED=$((FAILED+1))
...
if [ "$FAILED" -gt 0 ]; then ... exit 1; fi
```

That step's conclusion is **`success`**, and the job's conclusion is **`success`**. Since the
step cannot succeed while any stage outcome is `failure`, **the actual failure count is 0**. This
is a mechanical proof that needs no log access.

A second, independent check: a stage whose `if:` was false would report conclusion `skipped`.
None did. So no stage was skipped either — all 16 ran and all 16 genuinely succeeded.

### 2.2 The stages

Durations are differences between step timestamps and are unaffected by the clock skew described
in §2.3. Times below are the runner's own (add 1 h for true UTC).

| # | Stage | Conclusion | Outcome (via gate) | Duration |
|---|---|---|---|---|
| — | Set up job | success | — | 0:00:01 |
| — | Checkout repository | success | — | 0:00:03 |
| — | Decide what this run does | success | — | 0:00:00 |
| — | Download database from release | success | — | 0:00:08 |
| — | Set up Python | success | — | 0:00:01 |
| — | Install dependencies | success | — | 0:00:10 |
| 1 | Backfill article entities | success | success | 0:00:02 |
| 2 | Populate events | success | success | 0:00:00 |
| 3 | Fuse events | success | success | 0:00:01 |
| **4** | **Cache price candles** | **success** | **success** | **0:18:07** |
| 5 | Build event studies | success | success | 0:00:09 |
| 6 | Build research observations | success | success | 0:00:00 |
| 7 | Compute features | success | success | 0:00:14 |
| **8** | **Train models** | **success** | **success** | **<0:00:01** |
| 9 | Predict (EXPERIMENTAL) | success | success | <0:00:01 |
| 10 | Generate signals | success | success | <0:00:01 |
| 11 | Measure outcomes | success | success | 0:00:23 |
| 12 | Attribute errors | success | success | 0:00:01 |
| 13 | Build trading memory | success | success | 0:00:05 |
| 14 | Propose experiments (drafts) | success | success | 0:00:01 |
| 15 | Observe and triage research questions | success | success | 0:00:00 |
| 16 | Rebuild dashboard | success | success | 0:00:14 |
| — | Upload updated database to release | success | — | 0:00:11 |
| — | Commit the rebuilt dashboard | success | — | 0:00:02 |
| — | **Report what actually ran** (the gate) | **success** | — | 0:00:00 |

**Actual failure count from the final summary: 0 of 16.**

Stage 4 accounts for 18 of the 20 minutes; the other fifteen stages together take about 70
seconds. Sub-second stages are plausible rather than suspicious — stage 8's own database row is
timestamped `08:46:36.519104`, i.e. 519 ms into the second in which the step started, so the
script really did start, work and commit inside that second.

Annotations on the job: **2**, both runner-infrastructure (`Node.js 20 is deprecated…`,
`ubuntu-latest will migrate to Ubuntu 26…`), identical to those on the pre-fix Tests run #371.
**Zero failure-level annotations.** Per the task's instruction these were not used as the basis
for any stage verdict — the gate step was.

### 2.3 Anomaly: the runner's clock was one hour behind UTC

Observed, verifiable, and cosmetic — but it is in the published data, so it is recorded here.

| Source | Timestamp | Clock |
|---|---|---|
| Job object (`started_at`) | 2026-11-01T09:27:40Z | control plane |
| Step 1 (`Set up job`, `started_at`) | 2026-11-01T**08**:27:40Z | runner |
| Step 23 upload end | 08:47:31 | runner |
| Release asset `updated_at` | 09:47:31Z | control plane |
| Step 24 commit end | 08:47:33 | runner |
| Pages run #735 `run_started_at` | 09:47:34Z | control plane |
| Dashboard commit `1b6e216` author/committer date | 2026-11-01T08:47:31Z | runner |
| Dashboard commit subject | `Pipeline run 2026-11-01 08:47 UTC` | runner |
| Published dashboard `meta.generated_at` | `2026-11-01 08:47 UTC` | runner |

Every runner-sourced timestamp is exactly one hour behind every control-plane timestamp, to the
second. The same comparison on Tests run #373 yesterday shows no offset (job 15:37:18Z, step 1
15:37:19Z), so this is specific to run #18's runner, not a systematic reporting difference.

What it affects: the dashboard's displayed "generated_at", the dashboard commit's message and
date, and the `trained_at` / `evaluated_at` / `fetched_at` / `checked_at` values this run wrote
(all stamped ~08:4x instead of ~09:4x). What it does not affect: any outcome, any count, any
integrity result, or `max_prediction_age_days` behaviour at a 7-day horizon. No action is
required; it is logged so that a future reader does not mistake the one-hour gap for two separate
events. **Cause not established** — I can show the skew but not why that runner's clock was off.

---

## 3. Stage 4 — Cache price candles (detailed)

| Item | Value | Source |
|---|---|---|
| Outcome | **success** (outcome, not just conclusion) | gate step |
| Duration | **18 min 07 s** (08:28:06 → 08:46:13 runner time) | step timestamps |
| Command | `python scripts/cache_price_candles.py --include-unstudied` | `pipeline.yml:176` |
| Job timeout | 240 min | `pipeline.yml:83` |
| **Timeout headroom** | used **7.5 %** of budget; 221 min 53 s unused | computed |
| Instruments in registry | 389 | `instruments` table |
| Instruments requested this run | **62 distinct** | `price_cache_requests` |
| Requests this run | **88** (1d: 62, 1m: 26) | `requested_at LIKE '2026-11-01%'` |
| Candle rows advertised by those requests | **6,999** (`SUM(row_count)`) | `price_cache_requests` |
| Candle rows actually stored this run | **6,387** (1d: 1,184; 1m: 5,203) | `fetched_at LIKE '2026-11-01%'` |
| Instruments that gained candles | **55** | `price_candle_cache` |
| Candle cache total after run | **162,341** rows (1m: 89,445; 1d: 72,896) across 351 instruments | `price_candle_cache` |
| Vintage checks written | **54**, all `1d`, all dated 2026-11-01 | `price_cache_vintage_checks` |
| → consistent | **53** | `consistent = 1` |
| → **inconsistent** | **1** | `consistent = 0` |

**It did not approach the timeout.** 18 minutes against a 240-minute limit. It also came in far
under the ~2 h 30 m the workflow's own comment budgets for a full Sunday run — the cache is
largely warm, so only 62 of 389 instruments needed any request at all.

### 3.1 The one inconsistent vintage check

```
instrument_id        us_and_intl-para
interval             1d
checked_at           2026-11-01T08:37:53.885858+00:00
overlap_start        2026-09-24T04:00:00+00:00
overlap_end          2026-10-02T04:00:00+00:00
compared_sessions    7
max_relative_change  9.000000000000002
consistent           0
```

Seven overlapping daily sessions were re-fetched and compared against what was already cached,
and one of them differs by a factor of 9 (`max_relative_change` ≈ 900 %). That is far too large
to be a rounding or adjustment artefact; it is the kind of gap a split, a ticker reassignment or
a provider correction produces. The check did its job — it recorded the disagreement instead of
silently overwriting history — and the stage still reported success, which is the designed
behaviour for a *recorded* inconsistency.

The `price_cache_vintage_checks` table **did not exist** in the 2026-10-31 backup, so this run is
the first to populate it. All 54 rows are from today; there is no historical series to compare
against yet.

### 3.2 Errors

No missing-key, rate-limit, HTTP or timeout error is visible, and the stage's outcome was
`success`, so `cache_price_candles.py` exited 0. **Stated as a limitation:** error *text* lives
only in the run log, which is inaccessible (§11), so "no errors" here means "the script exited
zero and the recorded data is coherent", not "I read the log and it was clean". Polygon was not
contacted independently.

One minor unexplained delta: 88 request rows carry today's timestamp while the table grew by only
86 against the 2026-10-31 backup. `price_cache_requests` has `PRIMARY KEY (instrument_id,
interval, range_start, range_end)`, so two of the 88 replaced existing rows for an identical
range rather than adding new ones. Verified from the schema, consistent, benign.

---

## 4. Stage 8 — Train models, and the nullable persistence evidence

| Item | Result | How established |
|---|---|---|
| Outcome | **success** | gate step (outcome, not conclusion) |
| Duration | **< 1 s** (08:46:36 → 08:46:36) | step timestamps; row written at `.519104` |
| `int(None)` TypeError | **DID NOT OCCUR** | a row exists; the TypeError fired *before* the insert, so a row could not exist if it had been raised |
| SQLite `NOT NULL constraint failed` | **DID NOT OCCUR** | the stored value is SQL NULL, which the old constraint would have rejected |
| Models trained and persisted | **1** (`trained_models` 14 → 15) | row counts, old vs new backup |
| Evaluation rows persisted | **1** (`model_evaluations` 14 → 15) | row counts |
| Baseline comparison rows | **2** (28 → 30) | row counts |
| Any evaluation with `beats_all_baselines IS NULL` | **YES — exactly 1, written by this run** | direct query |
| Model left unqualified / unpromoted | **YES** | `status='evaluated'`, `active=0`, `model_promotions` table does not exist |

### 4.1 The row this run wrote

```
evaluation_id        ev-cdd477f57a4a442d
trained_model_id     tm-974c54c4c5424ae0
model_qualified_id   ridge_abnormal_return:v1
window_label         single_chronological_split
sample_size          173
cluster_count        79
effective_sample_size 79
small_sample         0
beats_all_baselines  None          <-- SQLite typeof() = 'null'
abstention_rate      1.0
metrics_json         {}
notes_json           []
evaluated_at         2026-11-01T08:46:36.519147+00:00
```

`SELECT typeof(beats_all_baselines) … LIMIT 1` returns **`'null'`** — a true SQL NULL, not the
string `"None"`, not `0`.

### 4.2 Why the verdict was legitimately unavailable — the full causal chain, from production data

This is not a degenerate edge case invented by a test; it is what the production data did:

```
trained_models.parameters_json
  {"family": "ridge_regression", "coefficients": [], "intercept": 0.0,
   "insufficient_data": true}

trained_models.training_notes_json
  ["insufficient data to fit — model will abstain on every prediction",
   "835 rows from only 79 clusters — effective sample is far smaller than it appears"]
```

1. The ridge model **could not be fitted** — 835 rows but only 79 independent clusters. It was
   persisted with empty coefficients and `insufficient_data: true`.
2. Therefore it abstains on every input → `abstention_rate = 1.0`.
3. With no model scores, the baseline comparison has nothing to compare. Both comparison rows
   were written with `baseline_score` present and **`model_score = NULL`**:

```
('ev-cdd477f57a4a442d', 'baseline_historical_mean', 'mae', 0.097512, None)
('ev-cdd477f57a4a442d', 'baseline_majority_class',  'mae', 1.056526, None)
```
   For contrast, the previous evaluation (2026-10-07) has real model scores on both rows:
```
('ev-2827eda3ab2b4486', 'baseline_historical_mean', 'mae', -0.03862,  -0.083085)
('ev-2827eda3ab2b4486', 'baseline_majority_class',  'mae', -0.038535, -0.083085)
```
4. `ModelEvaluation.beats_all_baselines` filters out comparisons whose verdict is `None` and
   returns `None` when none remain — so the verdict is `None`: **not judgeable**, which is not
   the same as losing.
5. `metrics_json` is `{}` — nothing was computed, and nothing was defaulted to zero, honouring
   `compute_metrics`'s contract.
6. The model stayed `status='evaluated'`. Zero active models; the `model_promotions` table does
   not exist at all, so nothing has ever been promoted. **The qualification gates held while
   metrics were unavailable** — the explicit requirement of the original fix task.

### 4.3 What this means for the fix

The first production execution of the fix hit **exactly** the condition it was written for. Under
the old code this run would have raised `TypeError: int() argument must be ... not 'NoneType'`
at `train_models.py:242` and persisted nothing. Under the fix it recorded `NULL` — and, because
`src/autoresearch/observations.py` counts `beats_all_baselines = 0` as a model that *lost*, the
difference between `NULL` and `0` is the difference between "we could not judge this model" and a
fabricated finding that it underperformed. The fix is not merely installed; it is **exercised and
correct on production data**.

Stage 9 corroborates the same story end-to-end: **197 predictions** were written today and
**all 197** are abstentions, every one with
`abstention_reason = 'model could not produce a value for this input'`.

---

## 5. Other stages — failures, warnings, skips, oddities

| Stage | Observation |
|---|---|
| 1–3 | 0–2 s each. Ingestion counts moved (`Entitati` 48,634 → 48,685). `Ingestie` 13,022 → 12,964 and `Evenimente` 159 → 153 **decreased** — expected: `archive_old_articles.py --keep-days 60` and `reduce_database_size.py --keep-days 14` prune the legacy window, so the "legacy articles" counter falls while `health.total_articles` rose 62,558 → 62,567 |
| 5–6 | `Impact` and `Cercetare` unchanged at 1,295 each — no new event studies or observations this run |
| 7 | `Caracteristici` 39,047 → 39,080 (+33). New features is what made stage 8 retrain |
| 9 | 197 predictions, all abstentions (§4.3). Total 3,394 → 3,591 |
| 10 | `signals` 524 → 538; 14 written today |
| 11 | 23 s, the second-longest stage; outcome success |
| 12–15 | 0–5 s each, all success. Stage 14 writes drafts only; stage 15 is non-destructive by design |
| 16 | 14 s; produced the dashboard committed as `1b6e216` |
| — | **No stage was skipped. No stage had a non-zero outcome. There is nothing to report as a masked failure.** |
| — | `daily_summary` in the published dashboard is `null` where the 00:11 build had text. Cosmetic: the research pipeline does not compute that field, the daily pipeline does, and the next daily run restores it |

---

## 6. SQLite migration verification

Performed on the new verification copy, opened **read-only** (`file:…?mode=ro`) with a script run
under `python -I`.

### 6.1 Before and after, from the two backups

**2026-10-31 backup** (`marketlens-db-latest-after-manual-run-2026-10-31.db`):

```sql
CREATE TABLE model_evaluations (
    ...
    beats_all_baselines  INTEGER NOT NULL DEFAULT 0,
    ...
)
```
`PRAGMA table_info` → `(8, 'beats_all_baselines', 'INTEGER', notnull=1, default='0', pk=0)`

**2026-11-01, published by run #18:**

```sql
CREATE TABLE "model_evaluations" (
    evaluation_id        TEXT PRIMARY KEY,
    trained_model_id     TEXT NOT NULL,
    model_qualified_id   TEXT NOT NULL,
    window_label         TEXT NOT NULL DEFAULT '',
    sample_size          INTEGER NOT NULL DEFAULT 0,
    cluster_count        INTEGER,
    effective_sample_size INTEGER,
    small_sample         INTEGER NOT NULL DEFAULT 0,
    beats_all_baselines  INTEGER,
    abstention_rate      REAL,
    metrics_json         TEXT NOT NULL DEFAULT '{}',
    notes_json           TEXT NOT NULL DEFAULT '[]',
    evaluated_at         TEXT
)
```
`PRAGMA table_info` → `(8, 'beats_all_baselines', 'INTEGER', notnull=0, default=None, pk=0)`

| Requirement | Result |
|---|---|
| `beats_all_baselines` is nullable | **YES** — `notnull = 0` |
| Old `NOT NULL DEFAULT 0` is gone | **YES** — both removed; the column's DDL fragment contains neither `NOT NULL` nor `DEFAULT` |
| Existing evaluation rows preserved | **YES** — all 14 pre-existing rows present and still `beats_all_baselines = 0`; count of `= 0` is unchanged at 14 |
| Indexes remain present | **YES** — `idx_evals_beats`, `idx_evals_model`, plus `sqlite_autoindex_model_evaluations_1` for the PK |
| Neighbouring constraints untouched | **YES** — `sample_size` and `small_sample` keep `NOT NULL DEFAULT 0` |
| No leftover scaffolding | **YES** — `SELECT name FROM sqlite_master WHERE name LIKE '%rebuild%'` returns nothing |

### 6.2 The rebuild path demonstrably executed

The published DDL spells the table name as **`"model_evaluations"` in double quotes**, while the
old DDL and every other table in the file are unquoted. SQLite rewrites the stored `sql` with a
quoted identifier when a table is renamed via `ALTER TABLE … RENAME TO`. That is precisely step 7
of `_relax_beats_all_baselines`'s 12-step rebuild, and it cannot be produced by
`CREATE TABLE IF NOT EXISTS` against the pre-existing table. Combined with the dropped
constraint, the preserved rows, the recreated indexes and the absent `model_evaluations_rebuild`,
the migration ran once, completed, and committed. No partial state survived.

An independent corollary: the stored NULL is itself proof. A `NOT NULL` column cannot hold it, so
the migration must have completed *before* stage 8's insert — in the same process, in the right
order.

### 6.3 Counts

| Metric | 2026-10-31 backup | **2026-11-01 (this run)** | Δ |
|---|---|---|---|
| `model_evaluations` rows | 14 | **15** | +1 |
| → `beats_all_baselines IS NULL` | 0 | **1** | +1 |
| → `beats_all_baselines = 0` | 14 | **14** | 0 |
| → `beats_all_baselines = 1` | 0 | **0** | 0 |
| `trained_models` rows | 14 | **15** | +1 |
| `trained_models` by status | — | `evaluated: 15` (nothing active) | — |
| `model_baseline_comparisons` | 28 | **30** | +2 |
| `price_candle_cache` | 155,954 | **162,341** | +6,387 |
| `price_cache_requests` | 1,912 | **1,998** | +86 |
| `price_cache_vintage_checks` | *table absent* | **54** | new |
| `predictions` | 3,394 | **3,591** | +197 |
| `signals` | 524 | **538** | +14 |

Exactly one new model, one new evaluation, and that evaluation is the single NULL. The 14
historical rows were neither lost nor rewritten.

---

## 7. Database backup — size, hash, integrity

### 7.1 Release metadata, inspected before downloading

```
release id 378607152 | tag db-latest | "MarketLens database (rolling asset)"
asset  id 697794432  | marketlens.db
       size     310,513,664 bytes (296.13 MiB)
       state    uploaded
       created  2026-11-01T09:47:21Z
       updated  2026-11-01T09:47:31Z
       downloads 0
```

The asset's `updated_at` (09:47:31Z) matches run #18's upload step to the second, and the
published dashboard's own `health.size_bytes` is **310,513,664** — byte-identical to the asset
size. The asset currently in `db-latest` is therefore the one this run produced, cross-confirmed
from two independent sources.

### 7.2 The new verification copy

| Item | Value |
|---|---|
| Path | `C:\Users\GeorgetaS\Documents\MarketLensBackups\marketlens-db-latest-after-sunday-2026-11-01.db` |
| Staged as | `…-2026-11-01.db.part`, renamed with `mv -n` only after the size matched |
| HTTP | 200, 310,513,664 bytes transferred in 31.7 s |
| Advertised vs actual size | 310,513,664 = 310,513,664 → **MATCH** |
| **SHA-256** | **`f24dc3830a9642569d2732d9acdaa8b4a010a81b02154774d5e57373bfecfaee`** |
| `PRAGMA quick_check` | **ok** |
| `PRAGMA integrity_check` | **ok** |
| `page_size × page_count` | 4096 × 75,809 = 310,513,664 — **delta 0** against the file size |
| journal_mode / encoding | `delete` / `UTF-8` |
| Opened as | `file:…?mode=ro` (read-only URI), script run with `python -I` |

Pre-existing backups, read but never written, for comparison:

| File | Size | SHA-256 |
|---|---|---|
| `marketlens-db-latest-2026-10-31.db` | 303,603,712 | `af34fb88cb1dcf537144795d995a92e16565579621bb3ab39bf8f9eaa8e8e4bb` |
| `marketlens-db-latest-after-manual-run-2026-10-31.db` | 308,383,744 | `c8ee256db29b7f7fd174b43cdd4f66f812550b6854b696501c144e1042df5fac` |
| **`marketlens-db-latest-after-sunday-2026-11-01.db`** | **310,513,664** | **`f24dc383…fecfaee`** |

All three hashes differ, as expected — the database legitimately changed. Nothing was overwritten;
both earlier files retain their original sizes and mtimes (Oct 31 12:43 and 12:59).

### 7.3 The verification did not modify the file

Re-measured after every query, inside the same script:

```
size   : 310513664            (unchanged)
sha256 : f24dc3830a9642569d2732d9acdaa8b4a010a81b02154774d5e57373bfecfaee   (unchanged)
  -wal exists: False
  -shm exists: False
  -journal exists: False
```

Identical hash before and after, and no sidecar file was created.

---

## 8. Vintage consistency

| Metric | Value |
|---|---|
| Total checks in the published DB | **54** |
| **Consistent** (`consistent = 1`) | **53** |
| **Inconsistent** (`consistent = 0`) | **1** |
| Written by this run (`checked_at LIKE '2026-11-01%'`) | 54 of 54 |
| Intervals covered | `1d` only |
| Distinct check dates | `2026-11-01` only |

The single inconsistency is `us_and_intl-para`, 1d, 7 overlapping sessions compared,
`max_relative_change = 9.0` — detailed in §3.1. The table is new in this run, so there is no
prior series to compare the 53/1 split against; treat it as the first data point, not a trend.

---

## 9. Release publication and dashboard status

| Question | Answer | Evidence |
|---|---|---|
| Did the database upload complete? | **YES** | Step `Upload updated database to release`: success, 11 s. That step has no `continue-on-error` and `exit 1`s after three failed attempts, so success means the upload landed |
| Does `db-latest` contain *this run's* asset? | **YES** | asset `updated_at` 09:47:31Z = the upload step's end second; asset size 310,513,664 = the dashboard's own `health.size_bytes` |
| Did the dashboard rebuild complete? | **YES** | Stage 16: success, 14 s |
| Did the dashboard commit reach `main`? | **YES** | `1b6e216` is the tip of `origin/main`, author `marketlens-bot <actions@github.com>`, subject `Pipeline run 2026-11-01 08:47 UTC`, touching only `docs/index.html` (1 line). The push is independently corroborated by pages deployment #735 starting at 09:47:34Z on exactly that SHA |
| Did the published database pass integrity checks? | **YES** | `quick_check: ok`, `integrity_check: ok`, page arithmetic exact (§7.2) |
| Pages deployment | **success** | run #735 `41290331089`, 09:47:34Z → 09:48:14Z |

The dashboard's visible metadata reads `2026-11-01 08:47 UTC` because of the runner clock skew
(§2.3); true publication time was 09:47 UTC.

---

## 10. Historical scheduled failures — what changed and what did not

### 10.1 What is now verified

`trained_models` and `model_evaluations`, grouped by day, from the published database:

```
2026-11-01   1      <- run #18, today, success
2026-10-07   1      <- run #10, the last success before the failure streak
2026-10-04   1
2026-09-30   1
...
```

**There is no row on 2026-10-11, 10-14, 10-18, 10-21, 10-25 or 10-28** — the dates of runs
#11, #12, #13, #14, #15 and #16. Six consecutive scheduled runs persisted no model and no
evaluation. The streak begins immediately after the last success and ends with the first run
carrying the fix. That is a verified fact about the data.

A second verified fact narrows it further: `predictions` **were** written on 2026-10-18 (7),
10-21 (6), 10-25 (2) and 10-28 (9). Stage 9 runs *after* stage 8, so those runs reached stage 9 —
meaning whatever failed did not abort the job; it failed under `continue-on-error` and the chain
carried on. And the failures span **both** cadences (Sundays #11/#13/#15 and Wednesdays
#12/#14/#16), so the failing stage must be one that runs on both — which excludes stage 4, the
only stage gated to Sundays.

### 10.2 What remains unattributed — stated as such

- **Run #16** — its persistence defect was identified previously. Today's evidence is fully
  consistent with that: the same condition (an unfittable model → `None` verdict) occurred again
  today and was the exact case that used to raise `TypeError`.
- **Runs #11–#15** — **still unattributed.** I have no log access (§11), so I cannot name the
  failing stage or quote its error for any of them. The absence of model rows is consistent with
  a stage-8 persistence failure in all five, but it is equally consistent with stage 8 legitimately
  doing nothing while a different stage failed. Those are not distinguishable from the database.
  Two concrete counter-indications keep this open:
  - Run durations in the streak vary from 1 m 51 s to 17 m 47 s, which a single uniform cause does
    not obviously explain.
  - Run **#17** (2026-10-31, manual, pre-fix, `train = true`) **succeeded** and also left no model
    row. So "no model row" and "run failed" are not equivalent — `train_models.py` can
    legitimately no-op when nothing has changed. That weakens any inference from row absence alone.

**I therefore do not claim that today's success resolves all six historical failures.** It
demonstrates that one specific defect is fixed and that the full chain can complete end-to-end;
runs #11–#15 remain unexplained pending `actions:read`.

### 10.3 What has demonstrably changed

| | Runs #11–#16 | Run #18 |
|---|---|---|
| Conclusion | failure ×6 | **success** |
| Failing stage outcomes | ≥1 per run | **0** |
| Models persisted | 0 across all six | **1** |
| Evaluations persisted | 0 across all six | **1** |
| `beats_all_baselines IS NULL` possible | no — column was `NOT NULL` | **yes, and one was written** |
| Database published | yes (upload is `if: always()`) | yes |

---

## 11. Unresolved risks

1. **Runs #11–#15 remain unexplained** (§10.2). Missing access: a token with `actions:read`.
2. **The model cannot be fitted.** This is the finding today's run actually surfaced:
   `insufficient_data: true`, empty coefficients, abstention on 100 % of 197 predictions, and
   `835 rows from only 79 clusters — effective sample is far smaller than it appears`. The
   pipeline is green and honest; the research output is empty. The fix made this *visible* rather
   than fatal — it did not make the model work, and it was never meant to.
3. **One vintage inconsistency is recorded and unresolved** — `us_and_intl-para`, ~900 % relative
   change over 7 daily sessions (§3.1). The cached history for that instrument disagrees with what
   the provider now returns. Nothing downstream was blocked by it.
4. **Scheduled-run drift of 4–7½ hours** (§1.3) erodes the deliberate 02:00 separation from the
   daily pipeline's 13:00 slot. Today's margin was 3 h 12 m. Not a fault, but the documented
   rationale no longer matches reality.
5. **The runner clock was one hour behind** (§2.3), so this run's `trained_at`, `evaluated_at`,
   `fetched_at` and `checked_at` values — and the dashboard's displayed generation time — are all
   one hour early. Cause not established. Cosmetic at a 7-day prediction horizon; it would matter
   if any logic ever compared these timestamps against control-plane times.
6. **`continue-on-error` on all 16 stages remains the standing hazard.** Today it cost nothing
   because the gate step reported 0 failures, but any future reader checking the green tick instead
   of the gate will draw the wrong conclusion. This is a workflow design issue, deliberately left
   untouched by this read-only task.
7. **Log-derived detail is unavailable throughout.** Counts in §3 and §4 come from the published
   database rather than from stage output. Where the task asked for a number only a log can give —
   exact request/error text, per-stage stdout — it is marked as such rather than guessed.

---

## 12. Commands, sources and evidence

### 12.1 Git (offline, read-only)

```
git remote -v
git fetch origin --prune
git rev-parse origin/main                 -> 1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082
git merge-base --is-ancestor 3ad5913 7161ef4
git merge-base --is-ancestor 8c5ab63 7161ef4
git log -1 --format=... 1b6e216
git show --stat 1b6e216
git ls-tree <rev> <path> ; git cat-file blob <sha>
git grep -n "FROM model_evaluations" 1b6e216 -- "src/**/*.py"
```

Workflow and source files at a revision were read with `git ls-tree` + `git cat-file blob`, not
`git show <rev>:<path>`, because this shell mangles the `rev:path` argument into a Windows path.

### 12.2 GitHub REST (unauthenticated, public)

```
GET /repos/.../actions/workflows                              -> pipeline.yml = id 350321545
GET /repos/.../actions/workflows/350321545/runs?per_page=12   -> 18 runs, #18 = 41288953846
GET /repos/.../actions/runs/41288953846                       -> run object
GET /repos/.../actions/runs/41288953846/jobs                  -> job 124795991883 + 28 steps
GET /repos/.../actions/runs?created=2026-11-01&per_page=50    -> 4 runs today
GET /repos/.../check-runs/124795991883/annotations            -> 2, both infrastructure
GET /repos/.../releases/tags/db-latest                        -> asset 697794432
GET  https://github.com/.../releases/download/db-latest/marketlens.db   (the one download)
```

### 12.3 Published dashboard as evidence

`docs/index.html` at `7161ef4` (before) and `1b6e216` (after) embeds the pipeline's own output as
a JSON object. Decoded with an explicit `utf-8`/`replace` decode (the file contains bytes invalid
in this console's cp1252). Column order for the models table was read from
`src/dashboard.py:254-261` (`_collect_models`) so the positional tuple could be mapped without
guessing:

```
0 model_qualified_id  1 label_name     2 train_sample_size  3 train_cluster_count
4 small_sample        5 beats_all_baselines   6 metrics_json  7 status
8 trained_at          9 evaluated_at  10 dataset_version    11 feature_set_version
```

The newest row read `[… 835, 79, 0, null, "{}", "evaluated", "2026-11-01T08:46:36.519104+00:00" …]`
against `0` in all 14 older rows — the first signal of the NULL, later confirmed directly in
SQLite.

### 12.4 SQLite inspection

Four scripts in the session scratchpad, each run as `python -I <script> <db-path>` with the
database opened `file:…?mode=ro`. Nothing was written: hash and size re-verified identical
afterwards, and no `-wal`/`-shm`/`-journal` sidecar exists.

### 12.5 Access limitation

```
GET /repos/.../actions/runs/41288953846/logs             -> HTTP 403
GET /repos/.../actions/jobs/124795991883/logs            -> HTTP 403
GET /repos/.../actions/runs/41288953846/attempts/1/logs  -> HTTP 403
gh: NOT installed
GH_TOKEN / GITHUB_TOKEN: unset
~/.config/gh/hosts.yml, ~/.git-credentials, ~/.netrc: none present
```

No authentication was initiated and no credentials were requested, per the task's restriction.
What is missing specifically is a token with `actions:read`. Every stage verdict in this report
therefore rests on the gate step's arithmetic plus the published database — not on log text.

---

## 13. Final status

**SUCCESS**

Scheduled run **#18** (`41288953846`, `schedule`, 2026-11-01 09:27:37Z → 09:47:37Z, 20 min) ran
the full Sunday chain including price caching on commit `7161ef4`, which contains PR #2 with all
four implementation files byte-identical to the reviewed `8c5ab63`. **All 16 stages succeeded on
their true `outcome`, not merely their displayed conclusion**: the ungated summary step
`Report what actually ran` would have exited 1 on any failure and did not, so the actual failure
count is **0 of 16**.

Stage 4 took 18 min 07 s — 7.5 % of the 240-minute timeout — requesting 62 of 389 instruments and
storing 6,387 candles, with 54 vintage checks of which 53 are consistent and 1 is not.

Stage 8 is the headline. It trained and persisted one model and one evaluation, and that
evaluation carries **`beats_all_baselines = SQL NULL`** with `abstention_rate = 1.0` and empty
metrics, because the model could not be fitted from 835 rows in only 79 clusters and therefore
abstained on all 197 predictions. **No `int(None)` TypeError and no NOT NULL constraint error
occurred** — neither could have, given that the row exists and holds a NULL. The model remained
`evaluated`, unqualified and unpromoted.

The published database was verified independently: `quick_check: ok`, `integrity_check: ok`, page
arithmetic exact, `beats_all_baselines` now `INTEGER` with `notnull=0` and no `DEFAULT`, both
indexes intact, all 14 historical rows preserved, no rebuild scaffolding left behind — and the
quoted table name in the stored DDL proves the 12-step rebuild path actually executed on
production data. The upload, the dashboard rebuild and the dashboard commit all completed, and
`db-latest` holds this run's asset.

**Not claimed:** that this resolves runs #11–#15. Those remain unattributed for want of
`actions:read`.

---

## 14. Recommended next action

**Investigate why `ridge_abnormal_return:v1` cannot be fitted — the clustering problem recorded
in `training_notes_json` — because the pipeline is now green while producing a model that
abstains on 100 % of its predictions.**

The persistence defect is closed and proven closed. What today's run exposed, honestly and for
the first time, is the research blocker underneath it: 835 training rows drawn from only 79
independent clusters, which the trainer itself judges insufficient to fit. Every prediction this
run emitted was an abstention. Until that is addressed, each pipeline run will keep writing one
more unjudgeable evaluation — correctly recorded as `NULL`, correctly left unpromoted, and
correctly useless.

Start with `scripts/train_models.py`'s sufficiency check and the cluster construction that
produced 79 clusters from 835 rows; decide whether the remedy is more data, a coarser clustering,
or a model family tolerant of this structure. No workflow change is needed, and nothing about
run #18 requires intervention.

---

**Report:** `docs/POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md`
**New verification backup:** `C:\Users\GeorgetaS\Documents\MarketLensBackups\marketlens-db-latest-after-sunday-2026-11-01.db`
