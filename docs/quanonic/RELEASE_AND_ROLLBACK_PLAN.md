# Release and rollback plan (M05, P6)

> **A plan only.** Nothing here has been executed and nothing here authorises anything. Every step marked
> **owner runs** is the owner's to run, at a time the owner chooses. Status of the code it describes:
> **implemented locally, committed only locally (branch `quanonic-local-m01-m03`), not pushed, not deployed.**
> Written 2026-12-01 by Mission M05 from the repository state, the M05 real-data diagnostics and the M05 shadow
> rehearsal ([`missions/M05_real_data_and_release_preparation_2026_12_01/`](missions/M05_real_data_and_release_preparation_2026_12_01/)).

## 1. What would be released

| Item | Value |
|---|---|
| Local branch | `quanonic-local-m01-m03`: `f224abc` (pushed as `origin/fix-historical-retention`) → `3ef3be8` (M01–M03) → `50e0517` (M04) → the M05 commit |
| Default branch on GitHub | `main`; last fetched locally as `origin/main` `85489e3` (2026-11-17). The local `main` (`3a664d7`) is 330 commits behind it (automatic dashboard/data commits). **Not refreshed by M05 (no fetch allowed).** |
| What runs on GitHub today | the workflows on `origin/main`: legacy database transfer (`gh release download/upload --clobber` of `db-latest/marketlens.db`), none of M02–M05 |
| Workflow triggers (all versions) | `daily.yml` 3×/day and `pipeline.yml` Sun + Wed 02:00 UTC (**schedules run only from the default branch**); `tests.yml` on `push` to `main` and on every `pull_request`; every other workflow `workflow_dispatch` only |
| Publication protocol in the new code | TD-35 scope B: immutable `marketlens-<sha256>.db` assets + hash-chained ledger on branch `db-publication-ledger`. **The ledger is not bootstrapped**: merged as is, every database workflow fails closed with `ledger_missing` (by design; B-3) |

## 2. Preconditions for a first release (all must hold)

1. **Owner decision** to release, and which option (§3). Not taken by any mission.
2. **SMTP secrets checked by the owner** (O-M04-8): `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`,
   `ALERT_EMAIL_TO` exist in the repository secrets (values never written anywhere). Without them a failed run only
   logs "not configured" (QB-015).
3. **Backup of the currently published state, taken immediately before the first run** (owner runs; §6.1): the
   release asset `db-latest/marketlens.db` with its SHA-256, plus the ledger state (today: no ledger branch; after a
   bootstrap: the `db-publication-ledger` head commit id and `ledger/db-publications.jsonl`).
4. **TD-35 adoption blockers** (`DEPLOYMENT_AND_RELEASE_GOVERNANCE.md`): B-1 branch protection on
   `db-publication-ledger`; B-2 runner verification on a disposable repository; B-3 the controlled adoption order
   (bootstrap the ledger with the operator-verified SHA-256 of the backed-up asset, **before** any new-definition
   writer runs, and with no old-definition writer running after the snapshot); B-6 asset retention decided.
5. **M05 real-data findings resolved or explicitly accepted** (see §7 and the M05 owner questions O-M05-1…12):
   in particular F-R1 (86 % of observations reference a missing canonical event) and the shadow finding that the
   new training stage fits a model where the deployed one abstains (`SHADOW_COMPARISON.md` §3).
6. **Action pins** (P7) reviewed: every `uses:` is pinned to a commit SHA resolved on 2026-12-01; the owner may
   re-resolve them on the release day (`git ls-remote https://github.com/actions/<name>.git refs/tags/<tag>`).
7. **Model selection pin** (P8): the trading loop and `promote_model.py` select only `d5.abnormal_return` / `v1`
   (`src/modeling/selection.py`). No model is promoted; no order path is changed.

## 3. Release options (for the owner to choose; risks stated, no recommendation)

| Option | What happens on GitHub | Risks | Reversible by |
|---|---|---|---|
| **A. Push the branch only** (`git push origin quanonic-local-m01-m03`) | Nothing runs: no workflow listens to a push to this branch; schedules run only from `main`. The code becomes visible on GitHub and backed up off the laptop | none operational; the branch is public in a public repository (it carries no secret: M02–M05 scans). `backup-before-redact` must never be pushed | deleting the remote branch (owner) |
| **B. Pull request into `main`** (after A) | `tests.yml` runs on the PR (read-only token, hermetic flag): the first GitHub run of the modified test workflow and of the pinned actions | merge conflicts with the 330 automatic commits on `main` (dashboard/data files); a red PR is information, not damage | closing the PR |
| **C. Merge the PR** | the next schedule (`daily.yml` 13:00/16:30/21:15 UTC, `pipeline.yml` Sun/Wed 02:00 UTC) runs the new workflows | **without B-3 every database workflow fails closed (`ledger_missing`)**: no data loss, but the daily collection stops until the bootstrap; after B-3, the first real run of M02–M05 code on GitHub | revert of the merge (§6) |
| **C1. First run as a manual dispatch** (after merge, schedules paused by the owner via the Actions UI "Disable workflow" on `daily.yml` and `pipeline.yml`) | the owner starts one `pipeline.yml` run with `include_price_cache` empty (= no Polygon) and watches it | one controlled run; the owner must remember to re-enable the schedules | re-enable / revert |
| **C2. Wait for the schedule** | the first new run happens at the next cron slot | unattended first run; `daily.yml` runs 3×/day | revert |

Facts that bound every option: dispatch inputs are never interpolated into scripts (M02); every data workflow has a
timeout (M04); the dashboard commit fails loudly instead of `|| true` (M04 QB-003); a failed run e-mails only the
workflow name, run link and commit (QB-015).

## 4. First-run checklist (owner watches; read-only)

1. **Job summary table "Pipeline run"**: every stage `success`, or `skipped` with the stated reason (stage 4/8 on a
   refresh run; 6b/8b/11b while `QUANT_PIT_PATH` is not enabled; "skipped (dependency N: …)" means stage N failed).
2. **Download step**: `DOWNLOADED verified marketlens-<sha256>.db … at ledger <commit>`; any `REFUSED (…)` stops the
   job by design.
3. **Verify durability step**: `DURABILITY: {...}` with no revocation; publication is refused after a failed
   verification (TD-35 B-4).
4. **Data-health report** (report-only, summary + artifact `pipeline-reports-<run id>`): compare with
   `REAL_DATA_DIAGNOSTICS.md` §2 of M05 (orphans, unique-index readiness 0/0, `events.ingestion_time`, absent tables
   now present). A large change is a question, not an automatic failure.
5. **Model monitoring report**: whether the new models still abstain everywhere (M05 §4) or score.
6. **Publish step**: `PUBLISHED marketlens-<new sha256>.db parent <old sha256>` or `NOTHING TO PUBLISH`; exit 4
   (`COMPARE-AND-SWAP REJECTED`) means another writer published first: nothing was published, nothing to repair.
7. **Commit the rebuilt dashboard**: success, or a visible failure counted in the verdict.
8. **Verdict line** ("Etape esuate: N") and, on failure, exactly one alert e-mail (no data in it).
9. Afterwards, the owner may repeat M05 Phase 2 on the newly published asset (read-only) and compare.

## 5. What M05 proved and did not prove

| Proved (VERIFIED / TESTED, 2026-12-01) | Not proved (NOT VERIFIED) |
|---|---|
| The published asset (319,500,288 B, SHA-256 `483b63d7…3c6e`) opens read-only with the four vetted reports, byte-identical afterwards | anything about GitHub runners, `gh` on runners, `GITHUB_TOKEN` permissions, the CAS push (B-2) |
| Stages 1, 2, 3, 10, 11, 12, 13 of the M04 code run on a copy of the real data with exit 0 (and 7, 8, 9, run in error, also exit 0) | the network stages (4 price cache, collection in `daily.yml`, alerts) |
| The new code's additive tables/columns are created on the real schema without error (`SHADOW_COMPARISON.md`) | publication (download/verify-durability/publish), the dashboard commit |
| The history-preservation results in `SHADOW_COMPARISON.md` §4 (what was deleted or overwritten on each side, with causes) | schedules, concurrency between workflows, time limits, real-time behaviour |
| The SQL exclusion rule for the protected D20 study (`src/safety/protected_content.py`) is TESTED on a synthetic fixture and was applied by the four reports and the comparison (REPORTED); limits: incident I-2 (stages 7–9 ran), and rows derived from models that consume `market.return_60d` are reported as counts (O-M05-10) | stages 5, 6, 14, 15, 16 (never run: protected-touching or publication) |
| | any trading performance: nothing in M01–M05 is evidence of predictive or trading value |

## 6. Rollback

### 6.1 Before the first run: backup (owner runs)

```powershell
# owner runs — read-only download of the current asset into a backup folder outside the repository
$b = "$env:USERPROFILE\Documents\marketlens\_release_backup\$(Get-Date -Format yyyyMMddTHHmmss)"
New-Item -ItemType Directory -Force $b | Out-Null
gh release download db-latest --repo <owner>/MarketLens --pattern marketlens.db --dir $b
Get-FileHash -Algorithm SHA256 "$b\marketlens.db" | Format-List
```

Record the SHA-256 and size next to the date. After a bootstrap also record
`git ls-remote origin refs/heads/db-publication-ledger` (owner runs).

### 6.2 Revert the release (owner runs)

1. Pause the schedules: Actions → `daily.yml` / `pipeline.yml` → "Disable workflow" (owner, UI).
2. Revert the merge on `main` and push (owner runs):
   `git revert -m 1 <merge commit>` then `git push origin main`.
3. If a new-definition run published a database: the previous database is the **parent** in the ledger and its asset
   still exists (assets are immutable and never deleted). For the reverted (legacy) workflows the operative file is
   `db-latest/marketlens.db`; restore it from the §6.1 backup only if it was changed (owner runs, deliberately with
   `--clobber`, because that is the legacy protocol):
   `gh release upload db-latest "<backup>\marketlens.db" --repo <owner>/MarketLens --clobber`.
4. Verify (owner runs): download the asset again and compare its SHA-256 with the backup; for the ledger, run
   `python scripts/db_publication.py status --repo <owner>/MarketLens` on a checkout of the new code: the whole chain
   must validate (TD-35 checks: canonical lines, hash chain, parent = previous pointer). Never edit or force-push the
   ledger branch (B-1).
5. Re-enable the schedules.

| Who | Does |
|---|---|
| Owner | every command above, every decision, the secrets, branch protection, enabling/disabling workflows |
| Claude Code (on request, read-only) | prepare the commands, re-run the M05 read-only diagnostics on a downloaded copy, compare reports |

## 7. Remaining owner gates

| Gate | Content | M05 input |
|---|---|---|
| OG-1 | PIT adoption (`QUANT_PIT_PATH`, pit-session-v1, the opt-in versions) | `REAL_DATA_DIAGNOSTICS.md` §3: no opt-in version is stored on the published database; memory-v3 would change the class of 964 of 25,067 outcomes |
| OG-2 | Outcome v2 promotion | not computable on the published database (0 v2 rows) |
| OG-3 | Commit strategy and TD-35 Stage 2 adoption (B-1, B-2, B-3, B-6), QB-007, concurrency | this plan; triggers/concurrency unchanged (P7 static test) |
| OG-4 | TD-35 Stage 3–4 report and canonical versioning (incl. the attribution identity key, O-M04-5) | F-R1 orphans |
| OG-5 | Broker, capture and market data | untouched; P8 changed no order path |
| OG-6 | Re-basing | untouched |
| OG-7 | Policy decisions (thresholds, cash, workflow dedup, licensing) | QB-253 duplicate drafts (O-M05-4) |
