# M07b — Commit and push record

**Authorised by the brief (§3.6, §8):** one `git --literal-pathspecs add -- <paths>`, one commit **C** on
`quanonic-local-m01-m03` (parent `0c120cd…`), then **one** `git push origin quanonic-local-m01-m03` (fast-forward).
No branch created or switched; no merge, rebase, reset, restore, stash, clean, tag, `--amend`, `-u`, `--force`,
`--tags`, `--no-verify`, config change or history rewrite; `backup-before-redact` and local `main` untouched.

| Field | Value |
|---|---|
| Message (subject) | `Quanonic M07b: CI parity (PyYAML requirement, signal_horizon_status scenario test, import-coverage guard)` |
| Expected parent | `0c120cdcbf68eeb6bc2ec3e02b01d4e6e55b0511` |
| Staged paths | exactly `CHANGE_MANIFEST.md` C-1 … C-7, including the M07 `COMMIT_RECORD.md` working-tree modification as found |
| Never staged | the 3 `docs/QUANT_MODELS_V4_*` and the 2 `docs/recovery/` files, `data/`, `research/`, databases, logs, anything from `_m07b_ci`, `_m07b_verify`, `_m07b_helpers` |

## Push preconditions (§8.2)

1. `git ls-remote origin refs/heads/quanonic-local-m01-m03` = `0c120cd…`, an ancestor of HEAD (fast-forward).
2. No tag or extra refspec (`push.followTags`, `remote.origin.push` unset; one branch named).
3. Commits not on any remote: no secret, account identifier or real-data content; author and committer noreply
   (counts only).
4. Triggered workflows: with the pull request open, this push triggers `tests.yml` (`pull_request` synchronize; test
   only, `permissions: contents: read`, no secret) — acceptable per the brief; no other workflow has a `push`,
   `pull_request`, `pull_request_target` or `workflow_run` trigger (checked statically).

## Result

(appended after the commit and the push, in the working tree only)

### Commit C (VERIFIED, 2026-12-03)

| Field | Value |
|---|---|
| Identity check | noreply: yes |
| Commit | **`b29bf209842855000409870045add150044fe20c`** |
| Parent | `0c120cdcbf68eeb6bc2ec3e02b01d4e6e55b0511` (as expected) |
| Files | 11 (+651 / −3: the 3 deletions are the replaced `add_db_arguments` / `guard_path` lines of `signal_horizon_status.py`) |
| Pre-commit checks | staged = planned (11 = 11, `git --literal-pathspecs add` only); no protected, data, database, log or `_m07b_*` path; no binary; no unstaged change left; static checks 16/16 |

### Push preconditions (checked immediately before the push)

| # | Precondition | Result |
|---|---|---|
| 1 | `git ls-remote origin refs/heads/quanonic-local-m01-m03` = `0c120cd…`, an ancestor of HEAD | HOLDS (fast-forward) |
| 2 | no tag or extra refspec | HOLDS (`push.followTags`, `remote.origin.push` unset; no hook) |
| 3 | scan of the commits not on any remote (`b29bf20` only) | HOLDS: author and committer noreply; 651 added lines, 0 secret / account / e-mail / real-data-line hits; no protected path |
| 4 | triggered workflows | `tests.yml` only (`pull_request` synchronize on the open PR; `contents: read`, no secret); no other workflow reacts to push or pull requests |

### Push (2026-12-03): PUSHED (VERIFIED)

`git push origin quanonic-local-m01-m03`, once, no other argument (environment only: `GIT_TERMINAL_PROMPT=0`,
`GCM_INTERACTIVE=never`): exit 0, `0c120cd..b29bf20`. Afterwards (read-only): remote SHA = local HEAD `b29bf20…`; no
upstream; every other branch unchanged; stash 0. The pull request's `tests.yml` re-runs on GitHub automatically; its
result was not observed here.
