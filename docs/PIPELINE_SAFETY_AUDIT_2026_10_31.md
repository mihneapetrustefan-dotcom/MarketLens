# Post-Merge Pipeline Safety Audit — `pipeline.yml`

**Repository** MarketLens · audit target: `main`
**`origin/main`** `23e1f1f97ae8df6c4cdcf9221751506d351ce78e` — "Merge pull request #1
from mihneapetrustefan-dotcom/ibkr-paper-validation-fixes", 2026-10-31 12:21:50 +0200
**Merge base of PR #1** `3a664d774569a220754930b528c793708a33c603`
**PR head now in `main`** `3eb8436124237005f4c4d0d3d74df52291246e46` — VERIFIED
ancestor of `origin/main`
**Run under audit** the next scheduled `pipeline.yml`: **Sunday 2026-11-01,
02:00 UTC** (04:00 Bucharest) — the *full* cadence, with the price cache
**Date** 2026-10-31
**Mode** Strictly read-only. The workflow was not executed, no
`workflow_dispatch` was called, no pipeline script was run, no external
provider or broker was contacted, no market-data request was made, no
production database or release asset was read or written, no schedule was
changed, and no source or workflow file was edited. This report is the only
file written.

**Method** The workflow was read in full, then every one of its sixteen
`run:` commands was traced into the script it invokes and from there into
the schema and engine modules those scripts import. Statements are marked
**VERIFIED** when a command in section 8 produced them, and **ASSUMPTION**
where the conclusion is inference. Nothing about the live contents of the
production database is asserted: it was not opened.

---

## 1. Objective and scope

Decide whether the first `pipeline.yml` run after PR #1 is safe to execute
unattended against the production database and the `db-latest` release
asset, and recommend what to do about the Sunday 02:00 UTC cron.

**In scope:** the twelve audit questions — state confirmation, the full
workflow, command-to-code tracing, database/artifact/model/file/release
effects, whether `train_models.py --apply` can promote or overwrite,
whether `cache_price_candles.py --include-unstudied` costs money or alters
production data, secrets and permissions and concurrency and retries,
backup/restore and partial-state behaviour, host-specific dependencies,
dry-run availability, and manual dispatch versus the scheduled run.

**Out of scope:** the live contents of the production database (not
opened), the correctness of the research conclusions, and any execution of
anything.

**Starting state — VERIFIED.** Local branch `ibkr-paper-validation-fixes`
at `3eb8436`, working tree carrying one untracked file
(`docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md`, written by the previous audit)
and nothing else. All 26 workflow files are byte-identical between
`origin/main` and the local checkout, so the file read here is the file
`main` will run. The post-merge `Tests` run (#371) is reported green by the
user; this audit did not re-verify it.

---

## 2. Workflow execution map

`.github/workflows/pipeline.yml`, 393 lines, name "Research Pipeline (all
stages, automatic)". Single job `pipeline` on `ubuntu-latest`,
`timeout-minutes: 240`.

**Triggers — VERIFIED.** `schedule: '0 2 * * 0'` (Sunday) and `'0 2 * * 3'`
(Wednesday), plus `workflow_dispatch` with two inputs:
`include_price_cache` (choice `''`/`true`/`false`, default `''`) and
`train` (choice `true`/`false`, default `'true'`).

**What Sunday resolves to — VERIFIED** from the "Decide what this run does"
step: `github.event.inputs.include_price_cache` is empty on a scheduled
run, and `github.event.schedule == '0 2 * * 0'`, so `prices=true`;
`train` is empty, so `train=true`. **The Sunday run therefore executes all
sixteen stages, including the price cache and training.**

**Preamble.** Checkout → plan → `gh release download db-latest --pattern
'marketlens.db' --dir data/ --clobber`, retried 5× with 15 s pauses,
hard-failing the job if all five fail → `setup-python@v5` 3.12 → `pip
install -r requirements.txt`.

**The chain.** Every stage carries `continue-on-error: true`.

| # | Step | Command | Schema module initialised | Changed by PR #1 |
|---|---|---|---|---|
| 1 | Backfill article entities | `backfill_article_entities.py --apply` | `news_schema` | no |
| 2 | Populate events | `populate_events.py --apply` | `news_schema`, `event_repository` | no |
| 3 | Fuse events | `fuse_events.py --apply` | `event_repository`, `fusion_schema` | no |
| 4 | Cache price candles | `cache_price_candles.py --include-unstudied` *(only if `prices==true`)* | `price_cache_schema` | **script YES** |
| 5 | Build event studies | `build_event_studies.py --apply` | `impact_schema` | no |
| 6 | Build research observations | `build_research_observations.py --apply` | `research_schema` | no |
| 7 | Compute features | `compute_features.py --apply` | `research_schema` | no |
| 8 | Train models | `train_models.py --apply` *(only if `train==true`)* | `model_schema` | **script YES** |
| 9 | Predict | `predict.py --apply --experimental` | `model_schema` | via `src/modeling` |
| 10 | Generate signals | `generate_signals.py --apply` | `signal_schema`, `model_schema` | via `src/signals/strategy.py` |
| 11 | Measure outcomes | `measure_outcomes.py --apply --predictions` | `outcome_schema` | no |
| 12 | Attribute errors | `attribute_errors.py --apply` | `attribution_schema` | no |
| 13 | Build trading memory | `build_memory.py --apply` | `memory_schema` | no |
| 14 | Propose experiments | `run_experiment.py --propose --apply` | `experiment_schema` | via `src/experiments` |
| 15 | Observe/triage questions | `run_research.py --questions --apply` | `autoresearch_schema` | via `src/autoresearch/governance.py` |
| 16 | Rebuild dashboard | `build_dashboard.py` | none | no |

**Epilogue, all three `if: always()`.** Upload `data/marketlens.db` to
`db-latest` with `--clobber`, retried 3× with 20 s/40 s backoff, failing
loudly after the third → commit `docs/index.html` as `marketlens-bot`
(`git add || true`, commit only if staged diff, `git pull --rebase origin
main || true`, `git push || true`) → write a per-stage outcome table to
`$GITHUB_STEP_SUMMARY` and `exit 1` if any stage reported `failure`, so a
partial run reads red.

**What the merge actually changed in this chain — VERIFIED.** Of the
sixteen scripts, only two were modified by PR #1:
`cache_price_candles.py` and `train_models.py`. Stages 9, 10, 14 and 15
are affected indirectly through modified imports (`src/modeling/engine.py`
+60/−15, `src/modeling/algorithms.py` +26, `src/signals/strategy.py` +21,
`src/experiments/engine.py` +120/−21, `src/experiments/api.py` +2/−1,
`src/autoresearch/governance.py` +80/−5). `src/impact/polygon_connector.py`
was **not** modified, so per-request external behaviour is unchanged.

---

## 3. Database and artifact impact

### 3.1 The database is a downloaded copy — VERIFIED

Every stage operates on `data/marketlens.db`, downloaded from the
`db-latest` release at the start of the job and uploaded once at the end.
Nothing in the chain writes to the release asset mid-run. Until the upload
step, all damage is confined to the runner.

### 3.2 Schema effects — VERIFIED, all additive

Across all thirteen schema modules the chain initialises, **every DDL
statement actually executed is `CREATE TABLE IF NOT EXISTS` or
`CREATE INDEX IF NOT EXISTS`, plus guarded `ALTER TABLE … ADD COLUMN`.**
There is no `DROP TABLE`, no `DROP COLUMN` and no destructive migration.
(The three apparent bare `CREATE TABLE` hits are docstring prose — "every
statement is CREATE TABLE / CREATE INDEX" — not executed SQL.)

Three migrations will touch the production database on this run:

| Migration | Reached via | Status |
|---|---|---|
| New table `price_cache_vintage_checks` | stage 4, `initialize_price_cache_schema` (called at `cache_price_candles.py:371`, before the fetch loop) | **new in PR #1**; `IF NOT EXISTS`; created before anything writes to it, so no "no such table" risk |
| `experiments.baseline_description`, `experiments.candidate_description`, `experiment_runs.cohort_digest` | stage 14, `initialize_experiment_schema` | **new in PR #1**; each guarded by a `PRAGMA table_info` membership test, `NOT NULL DEFAULT ''` |
| `autoresearch_schema`'s guarded `ADD COLUMN` loop | stage 15 | **predates the merge**; already applied on earlier runs |

The other two `ALTER TABLE` sites PR #1 introduced — in
`challenger_schema.py` and `trading_loop_schema.py` — are **not reachable
from this pipeline**: `initialize_challenger_schema` is called only by
`scripts/audit_research_integrity.py`, and `initialize_trading_loop_schema`
only from `src/trading/{leases,mode,repository}.py`, none of which this
workflow imports.

### 3.3 Models: nothing is promoted and nothing is overwritten (Task 5) — VERIFIED

- `train_models.py` without `--apply` is an explicit dry run
  ("DRY RUN — nimic nu a fost scris"). With `--apply` it calls
  `persist(conn, model, evaluation)` and `persist_predictions(...)`.
- `persist` issues `INSERT OR REPLACE INTO trained_models` keyed on
  `trained_model_id`, and `src/modeling/engine.py:254` generates that key as
  `f"tm-{uuid.uuid4().hex[:16]}"` — **a fresh id on every run**. The
  `OR REPLACE` can therefore only insert; it cannot overwrite a previously
  trained model. The same holds for `model_evaluations`, keyed on a
  per-run `evaluation_id`.
- **No model artifact is written to the filesystem.** `train_models.py`
  contains no `open(...)`, `joblib`, `pickle` or file write; parameters are
  serialised into the `trained_models` row as JSON.
- **Promotion cannot happen here.** The only caller of `promote()` in the
  repository is `scripts/promote_model.py:168`, which this workflow never
  invokes; `src/modeling/promotion.py` states as its design that nothing
  calls `promote()` on a schedule, and stage 9 passes `--experimental`
  precisely because no promoted model exists. Predictions and signals this
  run produces are labelled experimental end to end.
- The new `--family` argument defaults to `ridge`, and the workflow does
  not pass `--family`, so the specification trained is byte-for-byte the
  one trained before the merge (`ridge_abnormal_return`, `alpha 1.0`).
  The `logistic_direction` specification is reachable only by an explicit
  operator flag.

**Answer to Task 5: no.** `train_models.py --apply` appends a new trained
model, its evaluation and test-set-only predictions. It cannot replace,
overwrite or promote anything another workflow consumes.

### 3.4 Files and release assets — VERIFIED

- **Repository files:** exactly one — `docs/index.html`, committed and
  pushed as `marketlens-bot` with `git pull --rebase origin main || true;
  git push || true`. Both are `|| true`, so a push failure is silent; the
  dashboard then simply stays stale until the next run.
- **Release asset:** exactly one — `db-latest/marketlens.db`, replaced via
  `--clobber`.
- **No other artifact is uploaded** (`actions/upload-artifact` is not used),
  so no run-scoped copy of the database is retained anywhere.

---

## 4. External requests and potential costs (Task 6)

**Only one stage reaches the network for data: stage 4.** VERIFIED by
inspecting all sixteen scripts — the only environment-variable read among
them is `POLYGON_API_KEY` at `cache_price_candles.py:360`.

- **Provider and tier.** Polygon, **free Basic tier**, documented in the
  script header as 5 requests/minute, enforced client-side by
  `PolygonConnector`'s default `min_interval_seconds = 12.5`.
  **No per-request monetary cost.** VERIFIED from source; **ASSUMPTION**
  that the account behind the secret is still on that tier — the key was
  not read and no provider account was contacted.
- **No broker contact.** Nothing in the chain touches IBKR; `run_ibkr.py`,
  `run_trading_loop.py` and `run_session.py` are not invoked.
- **Failure contract.** `get_daily_candles` / `get_minute_candles` "never
  raise" — an HTTP error, network failure or unexpected shape returns
  empty. So a provider outage yields zero candles, not an exception.
- **Missing secret is harmless.** If `POLYGON_API_KEY` is unset,
  `main()` prints an error and returns 1 **before** `sqlite3.connect`, so
  no database write occurs and `continue-on-error` carries the run on.
- **`--include-unstudied`** adds instruments no event has touched, for
  dashboard display only; the header budgets "~13 minutes extra" and skips
  minute candles for them.

**The cost that changed with the merge — the main new operational risk.**
PR #1 rewrote coverage detection in `cache_price_candles.py`:

```sql
-- before
AND range_start <= ? AND range_end >= ?
-- after
AND range_start <= ? AND MIN(range_end, requested_at) >= ?
```

The commit's own rationale states that daily requests reached
`anchor + 35 days`, so ranges were recorded as covering time that had not
happened yet, and that **on the production database every protected-window
instrument and the SPY benchmark carried such a range**. Those ranges no
longer count as covered, so `plan_daily_fetch` will now schedule an
*incremental* daily fetch for them, starting `VINTAGE_OVERLAP_DAYS = 10`
days before existing coverage.

**Consequence:** this run issues materially more daily requests than any
previous run — in the worst case one per instrument. At the script's own
"~244 instruments" and 12.5 s pacing, 244 extra daily requests is
**≈ 51 minutes** of additional wall time on top of the header's ~2h30m
Sunday estimate, before counting minute fetches newly planned for
instruments that had been skipped. That puts a worst-case run in the
3h20m–4h range against `timeout-minutes: 240`. **ASSUMPTION** — the exact
number of affected instruments cannot be established without querying
`price_cache_requests` in the production database, which this audit is
forbidden to open.

**A second, quieter consequence.** `check_vintage` compares re-fetched
closes against stored ones and records the verdict in
`price_cache_vintage_checks`, but the call site is:

```python
if incremental and not check_vintage(...):
    print(f"  VINTAGE BREAK {instrument_id}: ...")
n = store_candles(conn, instrument_id, "1d", candles)
```

The warning **does not stop the store**. A genuine adjustment-vintage break
(a split) is therefore *recorded and printed*, while the new rows still
enter `price_candle_cache` alongside the old vintage. That is the design
the comment describes — "detected rather than silently priced" — but it
means data quality on this run depends on somebody reading stage 4's log
and the new table afterwards. VERIFIED from source.

---

## 5. Secrets, permissions and operational dependencies (Task 7)

| Item | Value | Evidence |
|---|---|---|
| Secrets used | `secrets.GITHUB_TOKEN` (download + upload steps), `secrets.POLYGON_API_KEY` (stage 4 only) | VERIFIED; no secret value was read or printed |
| `permissions` | `contents: write` — the minimum for release upload and the dashboard push | VERIFIED |
| Concurrency | `group: marketlens-data-write`, `cancel-in-progress: false` | VERIFIED |
| Job timeout | `timeout-minutes: 240` | VERIFIED |
| Python / deps | `setup-python@v5` 3.12, `pip install -r requirements.txt` — the same file and version the green `Tests` run installed, including the merge's one new pin `requests==2.34.2` | VERIFIED |
| Download retries | 5 attempts, 15 s apart, job fails if all fail | VERIFIED |
| Upload retries | 3 attempts, 20 s then 40 s backoff, step fails loudly after the third | VERIFIED |
| Per-stage failure | all 16 stages `continue-on-error: true`; final step counts failures and `exit 1` | VERIFIED |
| Host-specific dependencies | **none found.** No pipeline script references the gitignored corpus (`marketlens_corpus_v2.db`), `data/capture/`, or any absolute Windows path. The database arrives from the release, not from a developer machine | VERIFIED |

**A gap worth naming (Task 7).** The concurrency inventory across all 26
workflows shows 21 workflows in `marketlens-data-write` — and
**`daily.yml` in no concurrency group at all.** `pipeline.yml` is therefore
*not* serialised against `daily.yml`, which is exactly the class of race
the merge's own `archive_articles.yml` change was fixing. On schedule they
do not collide (02:00 versus 13:00/16:30/21:15 UTC, and even a 240-minute
pipeline ends by 06:00), so this is not a risk for the scheduled run. It
*is* a risk for a manual pipeline run started during the day. The merge
mitigated the consequence rather than the race: the upload is now retried
three times, so a lost `--clobber` race self-heals instead of failing.
VERIFIED.

---

## 6. Failure and recovery analysis (Task 8)

### 6.1 There is no backup, and this is the decisive finding

**VERIFIED:** across all 26 workflows there is exactly one release tag,
`db-latest` — 23 `gh release download db-latest` sites, 21
`gh release upload db-latest` sites, 13 of them `--clobber`, one
`gh release create` and one `gh release view`. There is **no dated
snapshot, no second asset, no `upload-artifact` copy and no
backup-before-write step anywhere.** `--clobber` is delete-then-upload, so
the previous database is destroyed as part of publishing the new one.

### 6.2 A failed run does leave partially updated state — VERIFIED

This is deliberate and documented in the workflow's own header
("O ETAPA CAZUTA NU PIERDE CELELALTE"), and it is the correct trade-off for
idempotent additive scripts. Mechanically:

- Any stage may fail; the chain continues.
- The upload runs `if: always()`, so **whatever state the database is in —
  including the product of a half-finished chain — is published over the
  only copy.**
- The final step then `exit 1`, so the run reads red and says which stages
  failed; it does not hide the partial result.
- Because the scripts are idempotent and additive, the next run resumes
  rather than double-counting. **ASSUMPTION:** idempotence is asserted by
  the workflow header and by the per-stage design; this audit verified it
  only for the specific writes it traced (`INSERT OR REPLACE` on
  uuid-keyed rows, `INSERT OR IGNORE` candles, guarded `ADD COLUMN`), not
  for all sixteen stages.

### 6.3 Recovery paths that exist, and the one that does not

| Failure | Outcome | Recovery |
|---|---|---|
| Download fails 5× | Job fails before any stage | None needed; `db-latest` untouched |
| One or more stages fail | Partial state uploaded, run red, summary names the stages | Re-run; scripts resume |
| Upload fails 3× | Step fails; the run's database work is **lost**, `db-latest` keeps the pre-run version | Re-run the whole pipeline |
| Job hits the 240-minute timeout mid-fetch | Job cancelled | **UNRESOLVED:** whether the `if: always()` upload still runs on a `timeout-minutes` cancellation was not verified. Either outcome is survivable — a partial upload, or lost work with `db-latest` intact — but which one occurs is unknown |
| A stage corrupts or mis-writes data | Partial state uploaded over the only copy | **No recovery path.** There is no previous version of the asset to restore |

The last row is why this audit does not return "safe as scheduled". The
mechanism is sound for *known* code; this is the first unattended run of
**substantially changed** code (two modified pipeline scripts, six modified
imported modules, three migrations), and the publishing step has no undo.

---

## 7. Risks and unresolved questions

| # | Risk | Severity | Basis |
|---|---|---|---|
| R1 | No backup of `db-latest` before a `--clobber` upload that runs `if: always()`, on the first run of changed code | **High** | VERIFIED (6.1, 6.2) |
| R2 | Stage 4 will fetch materially more than any previous run; worst case approaches the 240-minute timeout | Medium | VERIFIED mechanism; **ASSUMPTION** on magnitude (production DB not queried) |
| R3 | A detected adjustment-vintage break is logged but the mixed-vintage candles are still stored | Medium | VERIFIED from the call site |
| R4 | Stricter `governance.py` guards (fail-closed `_instant`, broader `leaking_fields`, new `ProtectedWindowRefused` overlap logic) may raise on stages 14/15 where earlier runs passed | Low–Medium | VERIFIED diff; direction is safety, failure is contained by `continue-on-error`, but the run will read red |
| R5 | Timeout-versus-`always()` upload behaviour unknown | Low | UNRESOLVED (6.3) |
| R6 | `daily.yml` is in no concurrency group, so it is not serialised against this pipeline | Low for the cron, higher for a daytime manual run | VERIFIED (section 5) |
| R7 | Dashboard push is `|| true`, so a push failure is silent | Low | VERIFIED |
| R8 | Polygon account tier assumed still free-tier | Low | ASSUMPTION; key not read |

**Unresolved questions**, all requiring access this audit is forbidden:
how many instruments stage 4 will actually re-fetch; whether the production
database already holds the three new columns and the new table from any
earlier manual run; and the real duration of the first post-merge run.

---

## 8. Evidence, inspected files and commands

**Inspected (read-only):** `.github/workflows/pipeline.yml` (all 393
lines); all 26 files in `.github/workflows/` for triggers and concurrency;
all sixteen pipeline scripts under `scripts/`;
`src/data_access/price_cache_schema.py`, `experiment_schema.py`,
`autoresearch_schema.py`, `model_schema.py`;
`src/impact/polygon_connector.py`; `src/modeling/engine.py`,
`promotion.py`, `inference.py`; `src/autoresearch/governance.py`,
`questions.py`; and the PR #1 diffs for `cache_price_candles.py`,
`train_models.py`, `price_cache_schema.py` and `governance.py`.

**Created:** `docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` (this file). The
dated filename follows the convention of
`docs/AUTOMATION_AUDIT_2026_09_11.md`; no existing report was overwritten.

**Commands** — every one read-only; none executed a pipeline script,
contacted a provider, or opened the production database:

```
git fetch --no-tags origin main
git rev-parse HEAD / origin/main ; git status --porcelain
git merge-base --is-ancestor 3eb8436 origin/main          # exit 0 → merged
git log origin/main -6 --format='%h %an %ad %s'
git diff --name-only origin/main HEAD -- .github/workflows # empty → parity
git diff <base>..3eb8436 -- scripts/cache_price_candles.py
git diff <base>..3eb8436 -- scripts/train_models.py
git diff <base>..3eb8436 -- src/data_access/price_cache_schema.py
git diff <base>..3eb8436 -- src/autoresearch/governance.py
git diff --name-status <base>..3eb8436 -- src/impact src/pointintime
grep -n 'initialize_.*schema' over all 16 pipeline scripts
grep -oiE 'CREATE TABLE( IF NOT EXISTS)?|ALTER TABLE|DROP ...' over 13 schema modules
grep -n 'ALTER TABLE' -B4 -A3 src/data_access/autoresearch_schema.py
grep -rn 'initialize_trading_loop_schema|initialize_challenger_schema'
grep -rn 'promote(' scripts/ src/ ; ls scripts/ | grep -i promote
grep -n 'trained_model_id *=' src/modeling/*.py
grep -nE 'open\(|\.write\(|joblib|pickle' scripts/train_models.py
grep -n '12.5|sleep|RATE|POLYGON_API_KEY|raise|timeout' src/impact/polygon_connector.py
grep -rho 'gh release [a-z]* [a-z0-9-]*' .github/workflows/ | sort | uniq -c
grep -rln 'backup|snapshot' .github/workflows/
per-workflow concurrency group / cancel-in-progress extraction
per-script '--apply' / '--dry-run' flag census
sed -n ranges over pipeline.yml, cache_price_candles.py, train_models.py,
  run_research.py, run_experiment.py
```

**Dry-run availability (Task 10) — VERIFIED.**

- **At workflow level: there is no dry-run.** `workflow_dispatch` offers
  only `include_price_cache` and `train`; every other stage is hard-coded
  with `--apply`. The safest manual configuration is
  `include_price_cache=false` + `train=false`, which still runs fourteen
  writing stages.
- **At script level: almost every stage is dry by default.** Fourteen of
  the sixteen take `--apply` and write nothing without it;
  `cache_price_candles.py` takes `--dry-run` (which also makes the missing
  API key non-fatal and reports the fetch plan without calling Polygon);
  `build_dashboard.py` has neither flag and only regenerates
  `docs/index.html`.
- **ASSUMPTION:** a true end-to-end dry run would require running the
  scripts manually with the `--apply` flags omitted against a *copy* of the
  database — which this audit was not permitted to do, and which no
  workflow currently offers.

**Manual dispatch versus the scheduled run (Task 11).** Manual dispatch is
safer in three specific ways and worse in one:

- *Safer:* its defaults invert the two expensive, highest-change stages —
  `include_price_cache` defaults to `''` → `prices=false`, so stage 4 is
  skipped, and `train` can be set to `false`. That exercises the fourteen
  cheap stages (including the new `experiment_schema` migration) in ~7
  minutes instead of hours.
- *Safer:* it is attended. A failure is seen immediately rather than at
  04:40 on a Sunday.
- *Safer:* `cancel-in-progress: false` on the shared `marketlens-data-write`
  group means a later scheduled run queues behind it rather than racing it.
- *Worse:* if started during the day it can overlap `daily.yml`, which has
  no concurrency group (R6). Run it outside 13:00/16:30/21:15 UTC.

---

## 9. Final verdict

### SAFE ONLY AFTER SPECIFIC PRECAUTIONS

The workflow's own design is sound and conservative: it works on a
downloaded copy; every migration it applies is additive, idempotent and
guarded; `train_models.py --apply` provably cannot promote or overwrite a
model (fresh uuid per run, `promote()` reachable only from a script this
workflow never calls); stage 9 is explicitly experimental; stage 14
proposes drafts and stage 15 triages questions, neither running an
experiment; the only network data path is Polygon's free tier with
client-side pacing and a never-raises failure contract; a missing
`POLYGON_API_KEY` fails before any write; no pipeline script depends on a
host-specific or gitignored file; and the post-merge test suite is green.

It is nevertheless not "safe as scheduled", for three verified reasons:

1. **The publishing step has no undo (R1).** `db-latest` is a single
   asset, written with `--clobber` by a step that runs `if: always()`.
   A partial or misbehaving run's state is published over the only copy of
   a ~139–276 MB database, and no backup, snapshot or second asset exists
   anywhere in the 26 workflows. For a routine run that is an accepted
   trade-off; for the **first unattended run of two modified pipeline
   scripts, six modified imported modules and three migrations** it is an
   unnecessary one-way door.
2. **Stage 4's workload genuinely changed (R2).** The coverage fix
   deliberately invalidates ranges that extended into the future — by the
   commit's own account, every protected-window instrument and SPY carried
   one — so this run re-fetches far more than any previous run, with a
   worst case that approaches `timeout-minutes: 240`, and with the
   timeout-versus-`always()`-upload interaction unverified (R5).
3. **A detected vintage break is recorded, not prevented (R3).** Mixed
   adjustment vintages can still enter `price_candle_cache`; somebody has
   to read stage 4's output and the new `price_cache_vintage_checks` table
   for that detection to mean anything.

None of these is a defect in the merged code. They are reasons to spend one
cheap, attended run before handing the expensive unattended one a database
it cannot give back.

---

## 10. Recommended next action

**Before Sunday 2026-11-01 02:00 UTC, do these three things in order.**

1. **Take a copy of the current `db-latest` asset** so an undo exists —
   download it and keep it off the release, or publish it under a second,
   dated tag. This is the single highest-value precaution and the only one
   that addresses R1. *(This audit was forbidden to touch release assets,
   so it was not done here.)*
2. **Run `pipeline.yml` once manually via `workflow_dispatch` with
   `include_price_cache=false` and `train=false`**, outside
   13:00/16:30/21:15 UTC. That exercises the fourteen cheap stages and the
   new `experiment_schema` migration in roughly seven minutes, attended,
   and will surface any stage-14/15 governance refusal (R4) before the
   long run. Confirm the step summary shows no `failure`.
3. **Then let the Sunday cron run as scheduled**, and afterwards check two
   things: the step summary for stage 4's duration and outcome, and the new
   `price_cache_vintage_checks` table for any row with `consistent = 0`
   (R3).

If step 1 cannot be done, the honest alternative is to accept R1
explicitly — the pipeline will very probably behave correctly, but a bad
outcome would be unrecoverable.

Executing the workflow, dispatching it, and copying the release asset are
all write operations outside the scope of this read-only audit; they
require an explicit decision by the repository owner.
