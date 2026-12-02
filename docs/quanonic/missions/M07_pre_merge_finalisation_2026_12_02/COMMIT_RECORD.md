# M07 — Commit and push record

**Authorised by the brief (§3.8, §7.5, §10, §11.5, §11.6):** on the current branch `quanonic-local-m01-m03`, one
merge commit **A** (the merge of `origin/main`), one work commit **B**, then **one** fast-forward
`git push origin quanonic-local-m01-m03` with no other argument, only if every §11.6 precondition holds. No branch
created or switched; no fetch other than Phase 1's, no pull, rebase, reset, restore, stash, clean, tag, cherry-pick,
`--amend`, worktree, config or remote change; no `-u`, `--force`, `--tags`, `--follow-tags`, `--mirror`, `--all`,
`--no-verify`; `backup-before-redact`, local `main` and every other branch untouched. Nothing is merged into `main`,
dispatched or deployed.

## Commit A — merge of `origin/main` (VERIFIED, 2026-12-02)

| Field | Value |
|---|---|
| Identity check (§3.9) | noreply: yes |
| Command | `git merge --no-ff --no-commit origin/main` (0 conflicts), then `git commit -F <message file outside the repository>` |
| Commit | **`03ccc383a8b5f8db7a9e2b9453a4ec1082849772`** |
| Parents | `d14de76ea1a77bc95dc0a71c3fa6f6f9cae71090` (this branch) + `cc5bbcf150805db86d92dc3bf28958913a6e8377` (`origin/main`) |
| Tree | `4781f1749f361f5cc2a99a861af645b06d78e0f4` = the `git merge-tree` prediction of Phase 1 |
| Message | `Merge origin/main into quanonic-local-m01-m03 (M07 pre-merge integration; not deployed)`; body: the `origin/main` SHA, the pointer to `MERGE_RESOLUTION.md`, the merged-tree regression, "Nothing is merged into main, dispatched or deployed" |
| Content | exactly `main`'s 5 paths (`docs/index.html`, 4 `data/archives/` files) on top of `d14de76`; nothing else (`MERGE_RESOLUTION.md`) |
| Checks before it | `pre_commit_a.py` 11/11; trigger equality; pinning; secret/account scan; full regression on the merged tree (230 modules, 6,261 tests, only environmental failures) |
| After it | `MERGE_HEAD` gone; the working tree kept M06's `COMMIT_RECORD.md` modification and the untracked files; other branches unchanged; `origin` branch still `d14de76` |

## Commit B — the M07 work (procedure; result appended below)

| Field | Value |
|---|---|
| Expected parent | `03ccc383a8b5f8db7a9e2b9453a4ec1082849772` (commit A) |
| Message (subject) | `Quanonic local preservation: M07 pre-merge finalisation (main integrated, loop gap closed, model identity fp2; not deployed)` |
| Staging | `git --literal-pathspecs add -- <path> …` of exactly the paths in [`CHANGE_MANIFEST.md`](CHANGE_MANIFEST.md) (B-1 … B-16), never `-A` or `.` |
| Included as found | M06's `COMMIT_RECORD.md` working-tree modification (the owner push sections; SHA-256 `b97c9c9a…` = M07 baseline) |
| Never staged | the three `docs/QUANT_MODELS_V4_*` files and `docs/recovery/` (protected, untracked), anything under `data/` or `research/`, `.env*`, `.venv/`, any database, `*.jsonl`, logs, anything over 5 MB, anything from `_m07_realdata`, `_m07_verify` or `_m07_helpers` |

Pre-commit checks: §11.1–§11.4 hold (`STATIC_CHECKS.md`, `REGRESSION_REPORT.md`, the review and the post-flight in
`CHECKPOINT.md`); staged list = planned list; no staged path matches `data/`, `research/`, `docs/recovery/`,
`QUANT_MODELS_V4`, `.env`, `.venv`, `*.db`, `*.sqlite*`, `*.jsonl`, `*.log`, `_m07_`; no file over 5 MB; secret,
account and e-mail scans of the staged content; `git diff --cached --numstat` = manifest (no binary entry, no
line-ending churn); identity check (noreply).

## Push preconditions (§11.6), checked immediately before the push

1. Commits A and B hold; HEAD = B on `quanonic-local-m01-m03`.
2. `git ls-remote origin refs/heads/quanonic-local-m01-m03` = `d14de76…`, an ancestor of HEAD (fast-forward).
3. No tag or extra refspec: `push.followTags` not `true`, no `remote.origin.push`; the command names one branch.
4. Every commit not yet on any remote (`git log HEAD --not --remotes`): no secret, account identifier or real-data
   content; author and committer e-mails noreply or bot addresses (counts only).
5. No workflow other than test-only ones triggers on a push of this branch (re-checked on the merged tree).
6. No `--no-verify`; a failing pre-push hook stops the push.

## Result

(appended after commit B and the push, in the working tree only: like M04–M06's records, this file cannot contain
its own commit id)
