# M06 — Commit and push record

**Authorised by the brief (§10, §11.5, §11.6):** one fourth LOCAL commit on the current branch
`quanonic-local-m01-m03`, then **one** `git push origin quanonic-local-m01-m03` with no other argument, only if every
§11.6 precondition holds. No branch created or switched; no fetch, pull, merge, rebase, reset, restore, stash, clean,
tag, cherry-pick, `--amend`, worktree, config or remote change; no `-u`, `--force`, `--tags`, `--follow-tags`,
`--mirror`, `--all`, `--no-verify`; `backup-before-redact` and every other branch untouched. Nothing is merged,
dispatched or deployed.

| Field | Value |
|---|---|
| Branch | `quanonic-local-m01-m03` (no upstream) |
| Expected parent | `d15421eadc6ebf9b93e184c79ee71ff17fdabf3b` |
| Message (subject) | `Quanonic local preservation: M06 release readiness (predictor separation, protection v2, ledger and index preparation; not deployed)` |
| Body | states "pushed only as a branch; not merged, not deployed" |
| Staging | `git --literal-pathspecs add -- <path> …` of the reviewed paths in [`CHANGE_MANIFEST.md`](CHANGE_MANIFEST.md) and this mission directory (never `-A` or `.`) |
| Included as found | M05's `COMMIT_RECORD.md` working-tree modification (its post-commit result append; SHA-256 `5079c8b0…` = baseline) |
| Never staged | the three `docs/QUANT_MODELS_V4_*` files and `docs/recovery/` (protected, untracked), anything under `data/`, `research/`, `.env*`, `.venv/`, any database, `*.jsonl`, logs, anything over 5 MB, anything from `_m06_realdata` or `_m06_verify` |

## Pre-commit checks (run before `git commit`)

1. §11.1–§11.4 hold (`STATIC_CHECKS.md`, `REGRESSION_REPORT.md`, the review row and the post-flight in `CHECKPOINT.md`).
2. The staged list equals the planned list (`git diff --cached --name-only`).
3. No staged path matches `data/`, `research/`, `docs/recovery/`, `QUANT_MODELS_V4`, `.env`, `.venv`, `*.db`,
   `*.sqlite*`, `*.jsonl`, `*.log`, `_m06_realdata`, `_m06_verify`; no staged file over 5 MB.
4. Secret and account scans on the staged content.
5. `git diff --cached --numstat`: no binary entry; every documentation change +N/−0 except the rewritten release plan;
   no line-ending churn.

## Push preconditions (§11.6), checked immediately before the push

1. The commit holds and HEAD is that commit on `quanonic-local-m01-m03`.
2. `origin` is the owner's `MarketLens` repository (the one the release asset came from).
3. `git ls-remote origin refs/heads/quanonic-local-m01-m03` returns nothing (or an ancestor of HEAD; never force).
4. `push.followTags` is not `true`; no `remote.origin.push` refspec.
5. The whole range `f224abc..HEAD` scanned (secrets, account-shaped identifiers, real-data content, signed URLs); the
   local Windows user path counted (information).
6. No workflow other than test-only ones triggers on a push of this branch.
7. No `--no-verify`; a failing pre-push hook stops the push.

## Result

(appended after the commit and the push, in the working tree only: like M04's and M05's records, this file cannot
contain its own commit id)

### Commit (VERIFIED, 2026-12-02)

| Field | Value |
|---|---|
| Commit | `d14de76ea1a77bc95dc0a71c3fa6f6f9cae71090` |
| Parent | `d15421eadc6ebf9b93e184c79ee71ff17fdabf3b` (as expected) |
| Branch after the commit | `quanonic-local-m01-m03` at `d14de76` (no upstream) |
| Files | 46 changed (+3,307 / −160; the deletions are the rewritten release plan's 104 lines and the replaced code/test lines listed in `CHANGE_MANIFEST.md`) |
| Pre-commit checks | staged list = planned list (46 = 46); no protected, database, log, `.env`, `.venv`, `_m06_realdata` or `_m06_verify` path; no file over 5 MB; no binary entry; every documentation change +N/−0 except the release plan; no workflow file; 0 added lines matching a secret or account pattern; numstat = manifest (no line-ending churn); post-flight and static checks passed before staging |
| Post-commit | `git status`: only the 3 `docs/QUANT_MODELS_V4_*` and 2 `docs/recovery/` files untracked (never staged); stash 0; other branches unchanged (`backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7) |
| Hooks | none active; `--no-verify` not used |

### Push preconditions (§11.6), checked immediately before the push

| # | Precondition | Result |
|---|---|---|
| 1 | the commit holds; HEAD = it on `quanonic-local-m01-m03` | HOLDS (`d14de76…`) |
| 2 | `origin` is the owner's `MarketLens` repository, the one the release asset came from | HOLDS (`https://github.com/<owner>/MarketLens.git`, fetch and push; no credentials in the URL) |
| 3 | `git ls-remote origin refs/heads/quanonic-local-m01-m03` returns nothing | HOLDS (empty) |
| 4 | `push.followTags` not `true`; no `remote.origin.push` refspec | HOLDS (both unset; `push.default` unset; the command names one explicit branch) |
| 5 | scan of everything published, `f224abc..HEAD` (4 commits `3ef3be8`, `50e0517`, `d15421e`, `d14de76`; 503 files) | HOLDS: 0 private keys, tokens, cloud keys, literal secret assignments, bearer headers, signed URLs; no protected path. Account-shaped strings: 3 files, **synthetic placeholders only** (an all-zero `DU…` default in the IBKR config, the documented `MOCK_ACCOUNT` of the mock transport, test fixtures of `test_execution_perimeter.py`). "Data-site" URLs: 6 files, **not data** (the Finnhub/Alpha Vantage request templates in the collectors, MarketWatch feed URLs elided with `...` in the M01 audit, synthetic test URLs in `test_m03_data_correctness.py`). Long strings shared with the real-data report outputs: 5 files, **code-emitted** (the training note `src/modeling/engine.py:281` quoted in older reports; the evaluator names of `src/experiments/evaluators.py`). The M06 commit adds none of these |
| 5b | local Windows user path (information, history cannot be rewritten) | **7 occurrences in 5 published files**, all from M03–M05: M03 `REGRESSION_REPORT.md` 1, M04 `REGRESSION_REPORT.md` 1, M05 `CHANGE_MANIFEST.md` 3, M05 `CHECKPOINT.md` 1, M05 `REGRESSION_REPORT.md` 1. The M06 commit adds 0 |
| 5c | commit author identity | the same as `f224abc`, which is already public on `origin` (`fix-historical-retention`): nothing new is disclosed |
| 6 | workflows triggered by a push of this branch | **none**: the only `push` trigger is `tests.yml` with `branches: [main]` (`pull_request` fires only when a PR is opened). No other workflow has `push`, `workflow_run` or `create` |
| 7 | hooks | no active hook, no `core.hooksPath`; `--no-verify` not used |

### Push (2026-12-02): NOT PUSHED — authentication required

`git push origin quanonic-local-m01-m03` was run **once**, with no other argument (environment only:
`GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=never`, so that a missing credential fails instead of opening a prompt; no
configuration changed). Result: exit 128, "could not read Username for 'https://github.com': terminal prompts
disabled" — this laptop has no stored GitHub credential for the repository. As §11.6 requires, the push was **not
retried by any other method and no credential was entered**.

After the attempt (read-only): `git ls-remote origin refs/heads/quanonic-local-m01-m03` is still empty (nothing
reached `origin`); no upstream is configured; every local branch is unchanged; `git status` as expected; stash 0.

**Owner runs** (PowerShell, in the repository folder; Git Credential Manager will ask you to sign in to GitHub in the
browser; never add `-u`, `--force`, `--tags` or `--no-verify`):

```powershell
git push origin quanonic-local-m01-m03
```

Then verify (owner runs): `git ls-remote origin refs/heads/quanonic-local-m01-m03` must print
`d14de76ea1a77bc95dc0a71c3fa6f6f9cae71090`. That push triggers **no workflow** (precondition 6). Nothing is merged,
dispatched or deployed by it.

### Cleanup after the commit

The stdlib helpers (their SHA-256 are in `CHECKPOINT.md`) were deleted after the push attempt; `_m06_realdata`
holds only `reports\`.

### Owner push attempt (2026-12-02): REJECTED by GitHub — nothing published

The owner ran `git push origin quanonic-local-m01-m03` from the repository (browser sign-in). The pack was uploaded,
then GitHub refused the ref update: `remote: error: GH007: Your push would publish a private email address` /
`! [remote rejected] quanonic-local-m01-m03 -> quanonic-local-m01-m03 (push declined due to email privacy
restrictions)`. Verified read-only afterwards: `git ls-remote origin refs/heads/quanonic-local-m01-m03` is empty (no
branch on `origin`, so no workflow ran); no remote-tracking ref or upstream was created locally; every branch, the
stash (0) and `git status` are unchanged.

Cause: the author and committer email of the four commits to be published (`3ef3be8`, `50e0517`, `d15421e`,
`d14de76`) is not a GitHub no-reply address, and the account's email-privacy protection blocks command-line pushes
that would publish it. The same email is on `f224abc`, which `origin` accepted earlier, so the protection was
presumably enabled since (NOT VERIFIED). Precondition 5c of this record ("nothing new is disclosed") did not foresee
this server-side check. The email itself is not recorded anywhere in the repository.

Options (owner decision; none taken by M06):
1. GitHub → Settings → Emails: make the email public or untick "Block command line pushes that expose my email",
   then run the same push again. The email becomes visible in the public history of these four commits.
2. Rewrite the four local commits with the GitHub no-reply address as author and committer, then push. This is a
   history rewrite (forbidden to M06 by §3.8), changes all four commit ids that M04–M06 records cite, and needs an
   explicit new owner decision.
3. Keep the branch local (the commit stays preserved on this laptop only).

### Owner push, second attempt (2026-12-02): PUSHED (VERIFIED)

After a change on the owner's side, the owner ran `git push origin quanonic-local-m01-m03` again (no other argument):
`* [new branch] quanonic-local-m01-m03 -> quanonic-local-m01-m03`. Verified read-only afterwards:

| Check | Result |
|---|---|
| `git ls-remote origin refs/heads/quanonic-local-m01-m03` | `d14de76ea1a77bc95dc0a71c3fa6f6f9cae71090` = local HEAD |
| Upstream | none configured (no `-u`) |
| Local branches | unchanged (`backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7, `quanonic-local-m01-m03` d14de76); the push added the remote-tracking ref `origin/quanonic-local-m01-m03` |
| `git status` / stash | only this file modified (this record) and the 5 protected untracked files; stash 0 |
| Workflows triggered by the push | expected **none** (the only `push` trigger is `tests.yml`, `branches: [main]`); GitHub itself was not queried |
| Merged, dispatched, deployed | nothing |

The branch is now public in the repository; nothing is merged into `main`. The next owner steps are in
`docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` §3 (from step 2).
