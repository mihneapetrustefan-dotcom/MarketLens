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
