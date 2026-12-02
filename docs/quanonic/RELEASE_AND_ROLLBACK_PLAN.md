# Release and rollback plan (M05 P6, updated by M06)

> **A plan only.** Nothing here has been executed and nothing here authorises anything. Every command marked
> **owner runs** is the owner's to run, at a time the owner chooses. Status of the code it describes:
> **implemented locally; committed on branch `quanonic-local-m01-m03`; the branch is pushed to `origin` by M06 only
> if the M06 push preconditions held (see the M06 [`COMMIT_RECORD.md`](missions/M06_release_readiness_2026_12_02/COMMIT_RECORD.md));
> not merged, not deployed.** Updated 2026-12-02 by Mission M06 from the M05/M06 real-data work, the ledger bootstrap
> rehearsal and the unique-index rehearsal ([`missions/M06_release_readiness_2026_12_02/`](missions/M06_release_readiness_2026_12_02/)).
> The M05 version of this file is `git show d15421e:docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md`.

## 1. What would be released

| Item | Value |
|---|---|
| Branch | `quanonic-local-m01-m03`: `f224abc` (= `origin/fix-historical-retention`) → `3ef3be8` (M01–M03) → `50e0517` (M04) → `d15421e` (M05) → the M06 commit |
| Default branch on GitHub | `main`. `git ls-remote origin` on 2026-12-01T23:2xZ: **`1f2525ce…`**; the last local fetch (`origin/main`) is `85489e3` (2026-11-17), so `main` has moved since (automatic pipeline/dashboard commits). **Not fetched by any mission (forbidden)**; mergeability of the PR is unknown |
| What runs on GitHub today | the workflows on `main`: the legacy database transfer (`gh release download/upload --clobber` of `db-latest/marketlens.db`); none of M02–M06 |
| Publication protocol of the new code | TD-35 scope B: immutable `marketlens-<sha256>.db` assets + hash-chained ledger on branch `db-publication-ledger`. **Not bootstrapped**: `git ls-remote origin` shows no `db-publication-ledger` (2026-12-01) |
| Published asset today | `db-latest/marketlens.db`, 319,500,288 B, SHA-256 `483b63d79fc8d79f627925e22679f95ad665179772b5ae14768c3f0c14c83c6e`, `ETag "0x8DF4F91AE56E3A4"`, `Last-Modified 2026-12-01 09:58:42 GMT` (identical at the M05 and M06 downloads) |
| Workflow triggers (unchanged by M06) | schedules **only from the default branch**: `daily.yml` 13:00, 16:30, 21:15 UTC; `pipeline.yml` Sun + Wed 02:00 UTC. `tests.yml`: `push` to `main` and every `pull_request` (`contents: read`, no secret). Every other workflow: `workflow_dispatch` only, including `bootstrap_db_publication.yml` |

## 2. Release blockers and facts (M06)

1. **Without the ledger, the first run after a merge fails closed** (`LEDGER_BOOTSTRAP_REHEARSAL.md` §1; REHEARSED on
   a disposable repository). Every database workflow starts with `scripts/db_publication.py download`
   (24 workflows, e.g. `pipeline.yml:155`, `daily.yml:90`; 19 of them also publish); `resolve()` raises `ledger_missing`
   (`src/pipeline/db_publication.py:588`) → exit 3 (`scripts/db_publication.py:123-126`) → the step and the job
   fail. No later data step runs, nothing is published (`pipeline.yml` publish needs a successful durability step;
   `daily.yml` publish has no `always()`), no dashboard commit; the failure alert e-mail fires. **There is no
   fallback to the legacy asset** in any workflow except the operator-only bootstrap. Verdict: **BLOCKER for a working
   release, no data risk** — the bootstrap (step 8) must happen before schedules are re-enabled.
2. **The bootstrap workflow can only be dispatched after the merge** (GitHub lists `workflow_dispatch` workflows from
   the default branch; `bootstrap_db_publication.yml` is not on `main` as last fetched). Hence the order in §3:
   pause schedules → merge → bootstrap → verify → re-enable. Alternative (not rehearsed against GitHub): a local
   bootstrap with `gh` before the merge (§3 step 8, variant B).
3. **93 events may be deleted by the first stage-2 run** (`ARCHIVE_REHEARSAL.md`; REHEARSED on a real copy): with the
   archives committed on this branch (`git archive d15421e -- data/archives`, 35 files up to `articles_2026-09`) the
   new stage 2 still deletes the same 93 events as without archives (sources published 2026-09-03 → 2026-10-02, in
   neither the live table nor those archives). CI uses the archives on `main`, which differ (`articles_2026-09` has
   another blob on the last-fetched `main`; a `2026-10` file may exist on today's `main`). **Not verified.** Stop and
   ask if the first run reports deletions (step 11).
4. **Predictions after release are EXPERIMENTAL** (O-M05-2a): stage 9 runs `predict.py --experimental`; no model is
   promoted and none passes its baselines (M05). No trading is enabled by anything here.
5. **`feature-policy-v2`** (O-M05-10c): every model trained from now on excludes `market.return_60d`; a model whose
   stored feature list contains it is refused by `predict.py` (exit 1, "REFUSED - PROTECTED PREDICTOR") and is never
   deployable in the trading loop — but the loop's eligibility gate (unchanged by M06) still treats a non-deployable model as EXPERIMENTAL, so in a trading-loop session that allows experimental models its signals remain eligible (DEFERRED, O-M06-12). Every model on the published
   database is such a model, so if stage 8 does not produce a new model (it trains on every scheduled run; `TRAIN`
   defaults to true), or if a legacy model has status `active` (none has today; `select()` prefers an ACTIVE model even
   under `--experimental`), stage 9 exits 1 and stage 10 is skipped by its gate — visible, no data risk.
6. **Unique indexes** (O-M05-3b): `migrate_unique_indexes.py --apply` on a copy of the published database created
   both indexes (0 duplicate groups over all rows), re-runs are idempotent (`UNIQUE_INDEX_REHEARSAL.md`). It is an
   owner step (step 10); no workflow applies it.

## 3. Owner checklist (ordered; every command: **owner runs**)

`<owner>/MarketLens` is the repository. Durations are estimates. "Stop and ask" means: do not continue; ask for a
decision (a mission may help read-only).

| # | Step | Exact action / command (owner runs) | Expected duration | Stop and ask if |
|---|---|---|---|---|
| 1 | Confirm the pushed branch | `git ls-remote origin refs/heads/quanonic-local-m01-m03` | 1 min | the SHA is not the M06 commit in `COMMIT_RECORD.md` |
| 2 | Decide to release | owner decision (no mission decides); read §2 and the M06 owner questions | — | any §2 item is not accepted |
| 3 | SMTP check (O-M04-8) | GitHub → Settings → Secrets and variables → Actions: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `ALERT_EMAIL_TO` exist (never copy values anywhere); optionally Actions → `test_email.yml` → Run workflow | 5 min | a secret is missing (alerts would only log "not configured") |
| 4 | Pause the schedules | Actions → `daily.yml` → ⋯ → Disable workflow; same for `pipeline.yml` | 2 min | a run of either is in progress (wait for it, then disable) |
| 5 | Back up the published asset | see §5.1 (download with `curl.exe`, record SHA-256 and size) | 2–5 min | size ≠ the `Content-Length`, or the SHA-256 changes between two downloads |
| 6 | Pull request and merge | GitHub web UI: New pull request, base `main` ← compare `quanonic-local-m01-m03`; wait for `tests.yml` (PR run); resolve conflicts in the UI; merge | 15–60 min | `tests.yml` fails; a conflict touches `src/`, `scripts/`, `tests/`, `.github/` or `data/archives/` |
| 7 | Protect the ledger branch (TD-35 B-1), before it exists | Settings → Rules → New branch ruleset targeting the branch name `db-publication-ledger`: block force pushes and deletion (a ruleset can name a branch that does not exist yet; `bootstrap_db_publication.yml` asks for this before the dispatch) | 5 min | the rule cannot be created |
| 8 | Bootstrap the ledger (E) | **Variant A (designed path):** Actions → "BOOTSTRAP - Database publication ledger" → Run workflow on `main`, `confirm` = `BOOTSTRAP`, `expected_sha256` = the step-5 SHA-256. **Variant B (local, before the merge; needs `gh` installed and authenticated by the owner; not rehearsed against GitHub):** from a checkout of this branch (cwd = the checkout): `python scripts/db_publication.py bootstrap --confirm BOOTSTRAP --repo <owner>/MarketLens --db <backup>\published_copy.db --expected-sha256 <sha> --workflow owner-bootstrap --workflow-run 1` | 5–10 min | the run is red; "REFUSED (digest_mismatch)" (the asset changed since step 5: redo step 5); "bootstrap_unavailable" (a ledger already exists) |
| 9 | Verify the bootstrap | the bootstrap log says `BOOTSTRAPPED marketlens-<sha>.db at ledger <commit>` with `<sha>` = step 5; `git ls-remote origin refs/heads/db-publication-ledger` shows one commit; optionally `python scripts/db_publication.py status --repo <owner>/MarketLens` from a checkout (read-only git fetch) prints `"entries": 1` and that SHA | 5 min | any mismatch |
| 10 | Unique indexes (F), optional before the first run | needs `gh` (owner). From a checkout of the merged `main` (cwd = the checkout), with `<dir>` an empty folder outside it: `python scripts/db_publication.py download --repo <owner>/MarketLens --db <dir>\published_copy.db --state <dir>\state.json`; `python scripts/migrate_unique_indexes.py --db <dir>\published_copy.db` (read-only plan: both `ready`); `python scripts/migrate_unique_indexes.py --db <dir>\published_copy.db --apply` (both `created`); `python scripts/db_publication.py publish --repo <owner>/MarketLens --db <dir>\published_copy.db --state <dir>\state.json --workflow owner-index-migration --workflow-run 1` (`PUBLISHED … parent <step-5 sha>`) | 10–15 min | the plan reports `duplicates`; the apply exits 3 (`refused`); publish exits 4 (a workflow published in between: redo from the download) or 3 |
| 11 | First run, watched | Actions → `pipeline.yml` → Run workflow on `main`, `include_price_cache` empty (no Polygon); watch §4 | 30–60 min | the download step is refused; stage 2 reports deletions ("N randuri sterse cu dovada" with N > 0 — §2.3); any stage fails other than a documented skip |
| 12 | Re-enable the schedules | Actions → `daily.yml` / `pipeline.yml` → Enable workflow | 2 min | step 11 was not clean |
| 13 | Read-only follow-up | optional: a mission re-runs the M06 G reports on the newly published asset (download by HTTPS from the ledger asset) | — | — |

Which workflows run when, after the merge: `tests.yml` on the merge push to `main`; `daily.yml` and `pipeline.yml`
on their schedules once re-enabled; everything else only by manual dispatch.

## 4. First-run checklist (owner watches; read-only)

1. **Download step**: `DOWNLOADED verified marketlens-<sha256>.db … at ledger <commit>`; any `REFUSED (…)` stops the
   job by design.
2. **Verify durability**: `DURABILITY: {...}` with no revocation; publication is refused after a failed verification.
3. **Job summary "Pipeline run"**: every stage `success`, or `skipped` with the stated reason (stage 4 on a refresh
   run; 6b/8b/11b while `QUANT_PIT_PATH` is not enabled; "skipped (dependency N: …)" means stage N failed).
4. **Stage 2**: the line "Retentie randuri derivate (events)" and "SCRIS: … N randuri sterse cu dovada" — N = 0
   expected if `main`'s archives hold the sources (§2.3); N > 0: stop and ask.
5. **Stage 8**: "Politica de antrenare : feature-policy-v2 (predictori protejati exclusi: market.return_60d)"; a
   walk-forward run and a final model, or a documented "PREA PUTINE DATE".
6. **Stage 9**: `EXPERIMENTAL` scoring by the new model; "REFUSED - PROTECTED PREDICTOR" only if stage 8 made no model
   or a legacy model is `active` (none is today: stop and ask).
7. **Stage 14**: "new drafts: N   merged in this batch: M   deduplicated: K" (C): an existing comparison creates no draft.
8. **Data-health / model-monitoring reports** (artifact `pipeline-reports-<run id>`): now `data-health-v3` /
   `model-monitoring-v2` under `protected-content-exclusion-v2`; compare with `REAL_DATA_FOLLOWUP.md` (orphans,
   unique-index state, `events.ingestion_time`).
9. **Publish**: `PUBLISHED marketlens-<new>.db parent <old>` or `NOTHING TO PUBLISH`; exit 4 = another writer
   published first (nothing published, nothing to repair).
10. **Dashboard commit** succeeds or fails visibly; the verdict line and at most one alert e-mail (no data in it).

## 5. Rollback

### 5.1 Backup before anything (owner runs)

```powershell
# owner runs: read-only HTTPS download of the current asset into a backup folder outside the repository
$b = "$env:USERPROFILE\Documents\marketlens\_release_backup\$(Get-Date -Format yyyyMMddTHHmmss)"
New-Item -ItemType Directory -Force $b | Out-Null
curl.exe -sS -L --fail --proto =https -o "$b\published_copy.db" "https://github.com/<owner>/MarketLens/releases/download/db-latest/marketlens.db"
Get-FileHash -Algorithm SHA256 "$b\published_copy.db" | Format-List
(Get-Item "$b\published_copy.db").Length
```

Keep the folder; record the SHA-256 and size next to the date (they are the bootstrap input of step 8).

### 5.2 Revert the release (owner runs)

1. Pause the schedules (step 4).
2. Revert the merge on `main` in the GitHub UI (the PR page → Revert → merge the revert PR).
3. The reverted (legacy) workflows read `db-latest/marketlens.db`, which the new code never modifies (bootstrap and
   publication leave it untouched: REHEARSED, `LEDGER_BOOTSTRAP_REHEARSAL.md`). Data published by the new code since
   the release is NOT in it: it lives in the immutable `marketlens-<sha>.db` assets named by the ledger. To carry it
   over, the owner may deliberately replace the legacy asset with the latest ledger asset (`gh release upload
   db-latest <file> --repo <owner>/MarketLens --clobber`, the legacy protocol) — an owner decision.
4. **The ledger cannot roll back to old content**: a digest is never published twice, so republishing an earlier
   database is refused as a conflict (REHEARSED). A data rollback inside the ledger needs a NEW database file (new
   digest) built deliberately from the old one (owner question O-M06-3). Never edit, delete or force-push the ledger
   branch.
5. **Unique indexes rollback** (step 10): download the current pointer, then
   `python -c "import sqlite3; c = sqlite3.connect(r'<dir>\published_copy.db'); c.execute('DROP INDEX IF EXISTS uq_signals_identity_hash'); c.execute('DROP INDEX IF EXISTS uq_predictions_current_model_observation'); c.commit()"`
   and publish it (a new digest). The additive columns `superseded_by` / `superseded_at` stay; the writers work with
   and without the indexes (TESTED, `test_m06_unique_indexes.py`).
6. Verify (backup SHA-256 vs the legacy asset; `db_publication.py status` validates the whole chain), then re-enable
   the schedules.

| Who | Does |
|---|---|
| Owner | every command above, every decision, secrets, branch rules, enabling/disabling workflows, installing `gh` |
| Claude Code (on request, read-only) | prepare commands, re-run the read-only reports on a downloaded copy, compare |

## 6. What is proven and what is not

| Proved (VERIFIED / TESTED / REHEARSED, 2026-12-01/02) | Not proved (NOT VERIFIED) |
|---|---|
| Published asset downloaded twice (M05, M06), identical; the four reports + the D diagnosis run read-only on it, byte-identical afterwards | anything on GitHub runners: `gh`, `GITHUB_TOKEN` permissions, the real CAS push (TD-35 B-2), schedules, concurrency between workflows |
| The bootstrap → resolve → verified download → second publication → CAS rejection → tampered-asset and broken-chain refusals, on disposable local repositories (32/32) | the bootstrap against GitHub (variant A or B), the release upload, branch rules |
| Stages 1, 2, 3, 10–13 of the new code on a real copy, with and without the committed archives; history preservation | the archives on today's `main` (§2.3); stages 4–9, 14–16 on real data (never run: network or protected-touching) |
| Unique indexes on a real copy: ready, created, idempotent; writers on indexed synthetic copies | a duplicate INSERT on the real copy (no ad-hoc SQL allowed) |
| `feature-policy-v2`, protection rule v2, proposal de-duplication: TESTED on synthetic data | **any predictive or trading value: none of M01–M06 is evidence of it** (M05: no model beats its baselines) |

## 7. Remaining owner gates

| Gate | Content | Input |
|---|---|---|
| OG-1 | PIT adoption (`QUANT_PIT_PATH`, opt-in versions); `feature-policy-v2` is part of its trail | M05 `REAL_DATA_DIAGNOSTICS.md` §3; M06 A |
| OG-2 | Outcome v2 promotion | not computable on the published database |
| OG-3 | TD-35 Stage 2 adoption (B-1 step 8, B-2, B-3 = steps 4–9, B-6 asset retention), commit strategy | this plan; `LEDGER_BOOTSTRAP_REHEARSAL.md` |
| OG-4 | Canonical versioning and repair of the dangling references | M06 D: 1,153 of 1,173 missing ids were canonical ids still named by a fusion decision |
| OG-5 | Broker, capture, market data | untouched |
| OG-6 | Re-basing | untouched |
| OG-7 | Policy decisions (thresholds, cash, workflow dedup, licensing) | M06 C de-duplicates new proposals; the 18 old drafts are kept |
