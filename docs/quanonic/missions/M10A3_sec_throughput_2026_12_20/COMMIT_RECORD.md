# M10A3: commit record

Branch `quanonic-m10a3-sec-throughput`, created at A0 from `origin/main` `0a9bc7e` with `git switch -c`. It carried the 3 uncommitted M10A2 record files.
The branch tracks `origin/main`, as `git switch -c ... origin/main` sets by default. Every push is explicit (`git push -u origin quanonic-m10a3-sec-throughput`, only after `APPROVE M10A3 PUSH`).

Before every commit:
- the noreply check: the repository-level `user.email`, then the new commit's author and committer, all checked by pattern and never printed;
- no `GIT_AUTHOR_*` or `GIT_COMMITTER_*` variable set;
- the pre-commit exposure scan (`_m10a_helpers\precommit_scan_m10a.py --cached`);
- the return/price pattern check (`_m10a3_helpers\return_price_check_m10a3.py --cached`; matches are classified by hand).

Messages come from files outside the repository. Commit objects are checked for 0 CR bytes.

| # | Commit | Message | Files | Pre-commit scan | Return/price check | Noreply (config / author / committer) |
|---|---|---|---|---|---|---|
| 1 | `23f8ad8` | `M10A2: post-push records` | 3 (the M10A2 `CHECKPOINT.md`, `COMMIT_RECORD.md`, `evidence/B_PRE_PUSH_SUMMARY.md`) | 65 added lines, 0 hits | 65 added lines, 0 matches | PASS / PASS / PASS; 0 CR bytes in the commit object and its diff |
