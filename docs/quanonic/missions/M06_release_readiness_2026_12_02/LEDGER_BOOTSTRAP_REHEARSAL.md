# M06 — Ledger bootstrap: first-run analysis, procedure and rehearsal (E)

## 1. What the new pipeline does on its first run after a merge if the ledger is NOT bootstrapped (static)

| Question | Answer | Evidence |
|---|---|---|
| Is the ledger bootstrapped? | **No.** `git ls-remote origin` (2026-12-01) lists no `refs/heads/db-publication-ledger` | CHECKPOINT pre-flight / E |
| What is the first step of a database workflow? | `python3 scripts/db_publication.py download --repo … --db "$ML_DB" --state …` — in **24** workflows (19 of them also publish) | `pipeline.yml:147-155`, `daily.yml:82-90`, … |
| Does the download fail closed? | **Yes.** `resolve()` → `GitLedger.fetch()` → no remote head → `PublicationError("ledger_missing", "branch db-publication-ledger does not exist on origin; no fallback to the legacy db-latest/marketlens.db")` → exit 3 | `src/pipeline/db_publication.py:584-593`, `scripts/db_publication.py:123-126` |
| Does any fallback to the legacy asset exist? | **No.** The only reader of `db-latest/marketlens.db` is the operator-only `bootstrap_db_publication.yml` (dispatch with `confirm=BOOTSTRAP`) | `bootstrap_db_publication.yml:64-70`; the download step has no `continue-on-error` |
| What runs after the failed download? | `pipeline.yml`: the data stages are skipped (default `success()` condition); "Publish database" needs `steps.verify_durability.outcome == 'success'` (skipped) → not run; the dashboard commit needs a published database → not run; "Report what actually ran" (`always()`) and the failure alert (`failure()`) run. `daily.yml`: publish has no `always()` → skipped; alert runs | `pipeline.yml:433-458, 470, 553`; `daily.yml:170-205` |
| What does publication do? | nothing (never reached) | — |
| **Verdict** | **Release BLOCKER for a working release, no data risk**: every database workflow stops at its first step, writes nothing and publishes nothing until the ledger exists. Recorded in `RELEASE_AND_ROLLBACK_PLAN.md` §2.1 | REHEARSED below (step 1) |

## 2. The owner's bootstrap procedure (owner runs; the project's own tooling)

Tooling: `scripts/db_publication.py bootstrap` (refuses without `--confirm BOOTSTRAP`, BEFORE any git or network call;
refuses a wrong `--expected-sha256`; refuses if the branch exists) and the workflow `bootstrap_db_publication.yml`
(operator dispatch). No new tooling was needed. Exact commands: `RELEASE_AND_ROLLBACK_PLAN.md` §3, steps 4–9:

1. Pause `daily.yml` and `pipeline.yml` (Actions UI).
2. Back up the published asset by HTTPS and record its SHA-256 (M06 recorded
   `483b63d79fc8d79f627925e22679f95ad665179772b5ae14768c3f0c14c83c6e`; the owner re-measures it on the day).
3. Merge the PR (the bootstrap workflow is dispatchable only from the default branch).
4. Protect the branch name `db-publication-ledger` against force pushes and deletion with a ruleset, before it
   exists (TD-35 B-1; `bootstrap_db_publication.yml` asks for this before the dispatch).
5. Dispatch the bootstrap with `confirm = BOOTSTRAP` and `expected_sha256` = step 2 (variant A), or run the CLI
   locally with `gh` before the merge (variant B).
6. Verify: `BOOTSTRAPPED marketlens-<sha>.db at ledger <commit>`, one commit on the branch, `status` = 1 entry.
7. Optional: unique indexes as the second publication (plan step 10).
8. First run by manual dispatch, watched; then re-enable the schedules.

Rollback: before step 4, nothing changed; after it, see the plan §5.2 (revert the merge; the legacy asset is never
touched by the bootstrap or any publication; a digest is never republished).

## 3. Rehearsal (VERIFIED, 2026-12-01, disposable local repositories, no network)

Workspace `_m06_realdata\20261201T231844Z\ledger_rehearsal\` (deleted afterwards): `origin.git` = `git init --bare`
standing in for `origin`; `work` = `git clone` of it (the operator's checkout; its only remote is the local bare
path); `store\` = a local directory standing in for the release (`--store dir:`, the project's own test seam
`LocalDirStore`, which refuses overwrites); `asset\synthetic_asset.db` = a 5-row synthetic SQLite file (SHA-256
`225f7b93…`); `store\marketlens.db` = a copy standing in for the legacy asset. The project's CLI ran from the code copy
(`code_new`) with `--git-dir <work> --remote origin`, tokens removed and proxies black-holed. Driver:
`ledger_rehearsal.py` (stdlib, outside the repository; SHA-256 in `CHECKPOINT.md`). Log:
`reports\ledger_rehearsal_log.json`.

| # | Step (command = `db_publication.py …`) | Exit | Result |
|---|---|---|---|
| 1 | `download` with no ledger branch | 3 | `REFUSED (ledger_missing): branch db-publication-ledger does not exist on origin; no fallback to the legacy db-latest/marketlens.db`; no file produced |
| 2 | `bootstrap` without `--confirm` | 2 | `REFUSED (usage): bootstrap requires --confirm BOOTSTRAP` |
| 3 | `bootstrap --confirm BOOTSTRAP` with a wrong digest | 3 | `REFUSED (digest_mismatch)`; no branch created |
| 4 | `bootstrap --confirm BOOTSTRAP --expected-sha256 <sha>` | 0 | `BOOTSTRAPPED marketlens-225f7b93….db at ledger 849adc5…`; the branch exists; the asset is stored under its content address with that digest; **the legacy stand-in is byte-identical** |
| 5 | a second `bootstrap` | 3 | `REFUSED (bootstrap_unavailable): branch db-publication-ledger already exists` |
| 6 | `status` | 0 | pointer = bootstrap digest, 1 entry |
| 7 | `download` (resolve + `_download_verified`) | 0 | `DOWNLOADED verified …`; the file's SHA-256 = the pointer |
| 8 | `download` after one byte of the stored asset was flipped | 3 | `REFUSED (digest_mismatch): asset … has SHA-256 d9c30e72…, expected 225f7b93…`; no file produced; asset restored |
| 9 | `publish` of a modified database (state from step 7) | 0 | `PUBLISHED marketlens-4bb35dd1….db parent 225f7b93…` — **the chain is extended** |
| 10 | `status` | 0 | pointer = `4bb35dd1…`, 2 entries |
| 11 | two writers download the same pointer; A publishes | 0 | `PUBLISHED marketlens-9d661d33….db parent 4bb35dd1…` |
| 12 | writer B publishes from the stale state | 4 | `NOT PUBLISHED - COMPARE-AND-SWAP REJECTED (cas_rejected)` |
| 13 | republish the bootstrap content (a content rollback) | 3 | `REFUSED (ledger_corrupt): entry 3 republishes an already published digest (conflict)` |
| 14 | the legacy stand-in after every publication | — | byte-identical |
| 15 | a commit altering entry 1 (`size_bytes`), pushed as a fast-forward (no force) to the stand-in; its tree holds exactly `ledger/db-publications.jsonl` | 0 | pushed |
| 16 | `status` / `download` on the altered ledger | 3 / 3 | `REFUSED (ledger_corrupt): entry 1 entry_hash does not match its content` — **a broken chain is refused** |

**32/32 checks passed** (the 16 steps above with their assertions). Runs 1 and 2 of the rehearsal were discarded:
the driver's own altered-ledger commit (step 15) was built with Windows text-mode stdin, which put a `\r` into the
tree entry name, so the ledger file was "absent" and the refusal was `ledger_missing` — the right outcome for the
wrong reason. The driver now writes binary stdin and asserts the tree content (the same Windows pitfall the
project's `GitLedger.git` documents). Their logs are kept as `*_DISCARDED_log.json`.

## 4. What the rehearsal does NOT prove

* The GitHub side: `gh` on the runner, the release upload (`GhReleaseStore`), `GITHUB_TOKEN` push permission to the
  ledger branch, branch rules (TD-35 B-2). The bootstrap workflow itself was not run.
* Variant B (local bootstrap with `gh`) against GitHub.
* Durability verification (`verify-durability`) on the real database: the synthetic asset has no populate runs.
* Timing and concurrency between real workflows (the CAS rejection is proven only between two local writers).
