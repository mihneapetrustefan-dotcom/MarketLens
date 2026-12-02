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
