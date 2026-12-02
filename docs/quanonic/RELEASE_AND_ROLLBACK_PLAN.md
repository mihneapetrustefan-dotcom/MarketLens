# Release and rollback plan (M05 P6, updated by M06 and M07)

> **A plan only.** Nothing here has been executed and nothing here authorises anything. Every command marked
> **owner runs** is the owner's to run, at a time the owner chooses. Status of the code it describes:
> **implemented locally; committed on branch `quanonic-local-m01-m03`, which now contains today's `main` (merge commit
> `03ccc38`); the branch is pushed to `origin` by M07 only if the M07 push preconditions held (see the M07
> [`COMMIT_RECORD.md`](missions/M07_pre_merge_finalisation_2026_12_02/COMMIT_RECORD.md)); not merged into `main`, not
> deployed.** Updated 2026-12-02 by Mission M07 ([`missions/M07_pre_merge_finalisation_2026_12_02/`](missions/M07_pre_merge_finalisation_2026_12_02/))
> from the integration of `main`, the archive rehearsal with `main`'s archives, the trading-loop gap closure, the
> model identity version and the owner decisions O-M06-2…13. The M06 version of this file is
> `git show d14de76:docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md`.

## 1. What would be released

| Item | Value |
|---|---|
| Branch | `quanonic-local-m01-m03`: `f224abc` (= `origin/fix-historical-retention`, merged into `main` as PR #3) → `3ef3be8` (M01–M03) → `50e0517` (M04) → `d15421e` (M05) → `d14de76` (M06) → **`03ccc38` (merge of `origin/main` `cc5bbcf`)** → the M07 work commit (`COMMIT_RECORD.md` of M07) |
| `main` integrated | **`cc5bbcf150805db86d92dc3bf28958913a6e8377`** (fetched 2026-12-02 ~12:10Z; = `git ls-remote` at the M07 pre-flight). Since the merge base `f224abc`, `main` changed only `docs/index.html` and four `data/archives/` files (bots), and the merge took `main`'s versions with 0 conflicts (`MAIN_INTEGRATION_ANALYSIS.md`, `MERGE_RESOLUTION.md`). **The pull request should be conflict-free** as long as `main` keeps moving only by its bots' usual paths (this branch never touches them); if `main` moves otherwise before the release, re-check (step 6) |
| What runs on GitHub today | the workflows on `main`: the legacy database transfer (`gh release download/upload --clobber` of `db-latest/marketlens.db`); none of M02–M07 |
| Publication protocol of the new code | TD-35 scope B: immutable `marketlens-<sha256>.db` assets + hash-chained ledger on branch `db-publication-ledger`. **Not bootstrapped**: `git ls-remote origin` shows no `db-publication-ledger` (2026-12-02) |
| Published asset (M07 download) | `db-latest/marketlens.db`, 319,688,704 B, SHA-256 `3536544d2c906d2889996682a79bdff179738a6c0659eb3256e17e14cb755af5`, `ETag "0x8DF5069229171F3"`, `Last-Modified 2026-12-02 11:40:59 GMT` (changed since M06; it changes with every production run — step 5 records the value that counts) |
| Workflow triggers | **equal to `main`'s** for the 26 shared workflows (events, crons, branch filters, concurrency groups; one dispatch-input text differs in the retired `migrate_db_to_release.yml`, `MERGE_RESOLUTION.md` §2): `daily.yml` 13:00, 16:30, 21:15 UTC; `pipeline.yml` Sun + Wed 02:00 UTC; `tests.yml` on `push` to `main` and on pull requests; everything else `workflow_dispatch` only, including `bootstrap_db_publication.yml` and `version_comparison.yml` (branch-only) |
| Observed production cadence | from `main`'s bot commits (GitHub not queried): `daily.yml` runs land about **5–15 hours after** their cron times and some leave no commit (e.g. none between 2026-12-01T09:58Z and 2026-12-02T11:40Z); `pipeline.yml` runs land 6.5–9 hours late on Sundays and Wednesdays. Cause NOT VERIFIED (consistent with GitHub's best-effort scheduling). Practical consequence: a "paused" schedule can still have a delayed run queued — step 4 checks for it |

## 2. Release blockers and facts (M06, updated by M07)

1. **Without the ledger, the first run after a merge fails closed** (M06 `LEDGER_BOOTSTRAP_REHEARSAL.md` §1;
   VERIFIED by rehearsal on a disposable repository). Every database workflow starts with `scripts/db_publication.py download`;
   `resolve()` raises `ledger_missing` → exit 3 → the job fails before any data step, nothing is published, the
   failure alert fires; **no fallback** to the legacy asset. Verdict: **BLOCKER for a working release, no data risk** —
   the bootstrap (step 8) must happen before schedules are re-enabled.
2. **Bootstrap: variant A, the Actions dispatch after the merge (owner decision O-M06-2).** GitHub lists
   `workflow_dispatch` workflows from the default branch, so the order is: pause schedules → merge → protect the
   ledger branch → bootstrap → verify → first run → re-enable. The local `gh` variant is not used.
3. **Stage 2 and the archives (O-M06-1, answered by M07 H2; VERIFIED by rehearsal on a real copy, merged code).** With
   `main`'s archives (`origin/main` `cc5bbcf`: 36 files up to `articles_2026-10`), the first stage-2 run deletes
   **0** events: the 95 events whose source left the live table are kept ("source article is archived"); without
   archives the same run deletes 95 (sources published 2026-09-03 → 2026-10-02). After the merge CI uses `main`'s
   archives. **Stop condition (step 11):** any "N randuri sterse cu dovada" with N > 0 — read it before continuing
   (if the live window and the archives move before the release, a small N is possible).
4. **Predictions after release are EXPERIMENTAL** (O-M05-2a): stage 9 runs `predict.py --experimental`; no model is
   promoted and none passes its baselines (M05). No trading is enabled by anything here.
5. **`feature-policy-v2` and its model identity.** Every model trained from now on excludes `market.return_60d`
   (O-M05-10c; the protected set is exactly that predictor, O-M06-6) and carries its own identity, e.g.
   `ridge_abnormal_return:v1-fp2` (M07 4B, O-M06-13; D3 superseded for model identities only). A model whose stored
   feature list contains the predictor is refused by `predict.py` (exit 1) and — new in M07 4A (O-M06-12) — **its
   signals are refused by the trading-loop eligibility gate in every session type**, experimental included. The
   published database holds only pre-policy models (all `ridge_abnormal_return:v1` in the M07 model-monitoring
   report; that they carry the predictor is REPORTED by M06, not re-checked by M07): if stage 8 does not produce a new model, or a legacy model is
   `active` (none is), stage 9 exits 1 and stage 10 is skipped by its gate — **accepted by the owner (O-M06-8)**:
   visible, fail closed, no data risk.
6. **Unique indexes: later, by owner decision (O-M06-4).** Rehearsed on a real copy (M06: ready → created →
   idempotent; M07's download still `ready`/`ready`, 0 duplicate groups). Not part of the release: step 10 is
   **deferred by the owner** until a few scheduled runs have succeeded on the new protocol.
7. **Other owner decisions recorded (M07 4C).** O-M06-3: the ledger never republishes an earlier digest (accepted;
   §5.2 item 4). O-M06-5: the dangling canonical references stay as they are (no repair planned; OG-4). O-M06-7: a
   merged proposal draft keeps the first trigger's hypothesis family. O-M06-10: rule v2 keeps parsing the
   experiments' parameter JSON (the stricter reading). O-M06-11: the owner has acknowledged the local user-path
   occurrences in published files. O-M06-9: answered by the merge (§1).

## 3. Owner checklist (ordered; every command: **owner runs**)

`<owner>/MarketLens` is the repository. Durations are estimates. "Stop and ask" means: do not continue; ask for a
decision (a mission may help read-only).

| # | Step | Exact action / command (owner runs) | Expected duration | Stop and ask if |
|---|---|---|---|---|
| 1 | Confirm the pushed branch | `git ls-remote origin refs/heads/quanonic-local-m01-m03` | 1 min | the SHA is not the M07 work commit in the M07 `COMMIT_RECORD.md` |
| 2 | Decide to release | owner decision (no mission decides); read §2 and the open M07 owner questions | — | any §2 item is not accepted |
| 3 | SMTP check (O-M04-8) | GitHub → Settings → Secrets and variables → Actions: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `ALERT_EMAIL_TO` exist (never copy values anywhere); optionally Actions → `test_email.yml` → Run workflow | 5 min | a secret is missing (alerts would only log "not configured") |
| 4 | Pause the schedules | Actions → `daily.yml` → ⋯ → Disable workflow; same for `pipeline.yml`; then check the Actions list for a queued or running run of either (scheduled runs start hours late, §1) | 2–10 min | a run of either is in progress or queued (wait for it to finish, then continue) |
| 5 | Back up the published asset | see §5.1 (download with `curl.exe`, record SHA-256 and size) | 2–5 min | size ≠ the `Content-Length`, or the SHA-256 changes between two downloads |
| 6 | Pull request and merge | GitHub web UI: New pull request, base `main` ← compare `quanonic-local-m01-m03`; expected: **no conflict** (`main` `cc5bbcf` is integrated); wait for `tests.yml` (PR run); merge | 15–60 min | `tests.yml` fails; GitHub reports a conflict (then `main` moved by more than its bots' usual paths: stop and ask) |
| 7 | Protect the ledger branch (TD-35 B-1), before it exists | Settings → Rules → New branch ruleset targeting the branch name `db-publication-ledger`: block force pushes and deletion (a ruleset can name a branch that does not exist yet; `bootstrap_db_publication.yml` asks for this before the dispatch) | 5 min | the rule cannot be created |
| 8 | Bootstrap the ledger (E), **variant A** (O-M06-2) | Actions → "BOOTSTRAP - Database publication ledger" → Run workflow on `main`, `confirm` = `BOOTSTRAP`, `expected_sha256` = the step-5 SHA-256 | 5–10 min | the run is red; "REFUSED (digest_mismatch)" (the asset changed since step 5: redo step 5); "bootstrap_unavailable" (a ledger already exists) |
| 9 | Verify the bootstrap | the bootstrap log says `BOOTSTRAPPED marketlens-<sha>.db at ledger <commit>` with `<sha>` = step 5; `git ls-remote origin refs/heads/db-publication-ledger` shows one commit; optionally `python scripts/db_publication.py status --repo <owner>/MarketLens` from a checkout (read-only git fetch) prints `"entries": 1` and that SHA | 5 min | any mismatch |
| 10 | Unique indexes (F) — **DEFERRED BY OWNER (O-M06-4)** | not part of the release. Later, after a few successful scheduled runs: the procedure of the M06 version of this plan (download from the ledger → plan → `--apply` → publish as a new digest; needs `gh`) | — | — |
| 11 | First run, watched | Actions → `pipeline.yml` → Run workflow on `main`, `include_price_cache` empty (no Polygon); watch §4 | 30–60 min | the download step is refused; stage 2 reports deletions ("N randuri sterse cu dovada" with N > 0 — §2.3; 0 expected with `main`'s archives); any stage fails other than a documented skip |
| 12 | Re-enable the schedules | Actions → `daily.yml` / `pipeline.yml` → Enable workflow | 2 min | step 11 was not clean |
| 13 | Read-only follow-up | optional: a mission re-runs the G reports on the newly published asset (download by HTTPS from the ledger asset) | — | — |

Which workflows run when, after the merge: `tests.yml` on the merge push to `main`; `daily.yml` and `pipeline.yml`
on their schedules once re-enabled; everything else only by manual dispatch.

## 4. First-run checklist (owner watches; read-only)

1. **Download step**: `DOWNLOADED verified marketlens-<sha256>.db … at ledger <commit>`; any `REFUSED (…)` stops the
   job by design.
2. **Verify durability**: `DURABILITY: {...}` with no revocation; publication is refused after a failed verification.
3. **Job summary "Pipeline run"**: every stage `success`, or `skipped` with the stated reason (stage 4 on a refresh
   run; 6b/8b/11b while `QUANT_PIT_PATH` is not enabled; "skipped (dependency N: …)" means stage N failed).
4. **Stage 2**: the line "Retentie randuri derivate (events)": expected "N PASTRAT: articolul sursa e arhivat" and
   "SCRIS: … N pastrate" with **no** "randuri sterse cu dovada" (H2); any deletion: stop and ask.
5. **Stage 8**: "Politica de antrenare : feature-policy-v2 (predictori protejati exclusi: market.return_60d)"; a
   walk-forward run and a final model whose qualified id ends in **`-fp2`** (e.g. `ridge_abnormal_return:v1-fp2`), or
   a documented "PREA PUTINE DATE".
6. **Stage 9**: `EXPERIMENTAL` scoring by the new `-fp2` model; "REFUSED - PROTECTED PREDICTOR" only if stage 8 made
   no model or a legacy model is `active` (none is today; accepted as fail closed, O-M06-8).
7. **Stage 14**: "new drafts: N   merged in this batch: M   deduplicated: K" (C): an existing comparison creates no draft.
8. **Data-health / model-monitoring reports** (artifact `pipeline-reports-<run id>`): `data-health-v3` /
   `model-monitoring-v2` under `protected-content-exclusion-v2`; compare with the M07 `REAL_DATA_FOLLOWUP.md`
   (orphans, unique-index state, `events.ingestion_time`); the new model appears under its `-fp2` qualified id.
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
   publication leave it untouched: VERIFIED by rehearsal, M06 `LEDGER_BOOTSTRAP_REHEARSAL.md`). Data published by the new code
   since the release is NOT in it: it lives in the immutable `marketlens-<sha>.db` assets named by the ledger. To
   carry it over, the owner may deliberately replace the legacy asset with the latest ledger asset (`gh release
   upload db-latest <file> --repo <owner>/MarketLens --clobber`, the legacy protocol) — an owner decision.
4. **The ledger cannot roll back to old content — accepted by the owner (O-M06-3)**: a digest is never published
   twice, so republishing an earlier database is refused as a conflict (VERIFIED by rehearsal). A data rollback inside the ledger
   needs a NEW database file (new digest) built deliberately from the old one. Never edit, delete or force-push the
   ledger branch.
5. **Unique indexes**: not applied at release (step 10 deferred); if applied later, the M06 version of this plan
   describes their rollback (`DROP INDEX`, publish as a new digest; the writers work with and without them, TESTED).
6. Verify (backup SHA-256 vs the legacy asset; `db_publication.py status` validates the whole chain), then re-enable
   the schedules.

| Who | Does |
|---|---|
| Owner | every command above, every decision, secrets, branch rules, enabling/disabling workflows, installing `gh` |
| Claude Code (on request, read-only) | prepare commands, re-run the read-only reports on a downloaded copy, compare |

## 6. What is proven and what is not

| Proved (VERIFIED / TESTED, rehearsals included, 2026-12-01/02) | Not proved (NOT VERIFIED) |
|---|---|
| `main` (`cc5bbcf`) merged into the branch with 0 conflicts; trigger events, schedules and concurrency equal `main`'s for the 26 shared workflows (one retired workflow's dispatch-input text differs, O-M07-1); full hermetic regression on the merged tree (230 modules, 6,261 tests) and on the final working tree (232 modules, 6,295 tests, 2 skips); only environmental failures | the PR's checks on GitHub (`tests.yml` on a runner); `main` moving again before the release |
| Published asset downloaded three times (M05/M06 `483b63d7…`, M07 `3536544d…`); the read-only reports and the D diagnosis run on it, the copy byte-identical afterwards | anything on GitHub runners: `gh`, `GITHUB_TOKEN` permissions, the real CAS push (TD-35 B-2), schedules, concurrency between workflows |
| The bootstrap → resolve → verified download → second publication → CAS rejection → tampered-asset and broken-chain refusals, on disposable local repositories (M06, 32/32) | the bootstrap against GitHub (variant A), the release upload, branch rules |
| Stages 1, 2, 3, 10–13 of the merged code on a real copy **with `main`'s archives: 0 deletions**; without archives: 95; history preservation holds both ways (M07 H2) | CI's archives on the release day (the bots keep rewriting them); stages 4–9, 14–16 on real data (never run: network or protected-touching) |
| Loop gate refuses protected-predictor models in every session type (any contribution; fail closed when the check cannot be read; whole loop cycles on the mock venue); `-fp2` model identity; selection, promotion, monitoring and version comparison keep them distinct — TESTED on synthetic data (M07) | the gate and the identity on a real trading-loop session or a real training run (none was run) |
| Unique indexes on a real copy (M06): ready, created, idempotent | a duplicate INSERT on the real copy (no ad-hoc SQL allowed) |
| `feature-policy-v2`, protection rule v2, proposal de-duplication: TESTED on synthetic data (M06) | **any predictive or trading value: none of M01–M07 is evidence of it** (M05: no model beats its baselines) |

## 7. Remaining owner gates

| Gate | Content | Input |
|---|---|---|
| OG-1 | PIT adoption (`QUANT_PIT_PATH`, opt-in versions); `feature-policy-v2` and its `-fp2` identity are part of its trail | M05 `REAL_DATA_DIAGNOSTICS.md` §3; M06 A; M07 4B |
| OG-2 | Outcome v2 promotion | not computable on the published database |
| OG-3 | TD-35 Stage 2 adoption (B-1 step 8, B-2, B-3 = steps 4–9, B-6 asset retention), commit strategy | this plan; M06 `LEDGER_BOOTSTRAP_REHEARSAL.md` |
| OG-4 | Canonical versioning; the dangling references stay as they are (O-M06-5) | M06 D: 1,153 of 1,173 missing ids are canonical ids still named by a fusion decision (unchanged in M07 G) |
| OG-5 | Broker, capture, market data | untouched |
| OG-6 | Re-basing | superseded by the M07 merge of `main` (no re-basing needed while `main` moves only by bots) |
| OG-7 | Policy decisions (thresholds, cash, workflow dedup, licensing) | M06 C de-duplicates new proposals; the 18 old drafts are kept |
