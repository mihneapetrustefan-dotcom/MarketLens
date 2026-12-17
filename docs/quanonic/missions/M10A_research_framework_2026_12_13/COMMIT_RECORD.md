# M10A — Commit record

Every commit of the mission, its author and committer check, and how it was verified. Nothing is pushed until the
owner types exactly `APPROVE M10A PUSH`.

| # | Commit | Message | Files | Noreply (author / committer) | Notes |
|---|---|---|---:|---|---|
| 1 | `babd5b4` | `M09 records: post-merge rows (carried into M10A)` | 2 | both `…@users.noreply.github.com` (VERIFIED) | E15; parent `f7fae48` (`origin/main`) |
| 2 | `0bdcd9f` | `M10A Part A: security master v2, universe-v2, event-study-v2, backtest-v2, prereg and seal` | 62 | both `…@users.noreply.github.com` (VERIFIED after the commit) | parent `babd5b4`; tree `9c64f3b30e8b7f5f44b6a8d5a0a89a9f396bbc68`; Co-Authored-By trailer |
| 3 | `edb7edf` | `M10A Part B: G1 addendum (subtype-scope-v2), live-sample fixes, sample verifications` | 22 | both noreply (VERIFIED) | parent `0bdcd9f`; pre-commit scan `--cached` 0 hits; Co-Authored-By trailer |
| 4 | `4884de6` | `Merge origin/main into quanonic-m10a-research-framework (M10A B3.1)` | — | both noreply (VERIFIED) | parents `edb7edf`, `689c998`; no conflict; tree `5533136f` = CI-parity run 1 |
| 5 | `e3b680e` | `M10A B3: independent review fixes (seal, holdout direction, prereg binding, backtest actions and exits) and records` | 25 | both noreply (VERIFIED after the commit) | parent `4884de6`; = candidate `9cb9ba5` (CI-parity run 2) plus 5 records; Co-Authored-By trailer |
| 6 | `dc7fd8c` | `M10A records: B3 commit checks` | 3 | both noreply (VERIFIED after the commit) | parent `e3b680e`; mission records only; scan `--cached` 0 hits (exit 0, reviewed before the commit); **pushed** (the PR #8 head) |
| 7 | `9eecbb0` | `M10A records: push and PR #8` | 2 | both noreply (VERIFIED) | parent `dc7fd8c`; local only, never pushed; its content is carried into `main` by the M10A2 commit `M10A: post-merge mission records` (see "After the merge") |

## Commit 2 checks (2026-12-13, VERIFIED)

- **Index before the commit.** It equalled the CI-parity candidate `add243d` plus exactly 3 added records:
  `POSTFLIGHT_HASHES.md`, `evidence/A12_CI_PARITY.md` and `evidence/A12_PRECOMMIT_SCAN.md`
  (`git diff-index --cached add243d`).
- **The 5 protected untracked files were not staged.** No other path was left unstaged.
- **Pre-commit scan, range 2 (`--cached`).** 62 files and 10,382 added lines. It found the same 2 false positives
  as range 1 (`evidence/A12_PRECOMMIT_SCAN.md`) and nothing else. The noreply check passed for author and committer.
- **Blob check after the commit.** All 59 blob ids in `POSTFLIGHT_HASHES.md` §3 equal
  `git rev-parse 0bdcd9f:<path>`: 0 mismatches. `git diff add243d 0bdcd9f` lists only the 3 added records.
- **Not pushed.** `git ls-remote --heads origin quanonic-m10a-research-framework` returns nothing. The branch is
  2 commits ahead of `origin/main` and 1 behind it; the 1 is the bot commit `12c2f79`, which Part A does not merge.
- **Records written after commit 2.** `CHECKPOINT.md`, this file and `PART_A_REPORT.md` are uncommitted.
  They are carried into Part B.

## Commit 5 checks (B3, 2026-12-14)

- **Candidate.** The 23 staged paths (`git diff --cached`; the 5 protected untracked files not staged) were written
  to the candidate `9cb9ba5` (tree `f9e25eb`) without moving the branch; CI-parity run 2 ran on that tree
  (`evidence/B3_CHECKS_AND_REVIEW.md` §8).
- **Pre-commit scan, `--cached`, before the candidate.** 23 files, 1,343 added lines, 0 hits; noreply PASS.
- **After the run.** Five records state the results: `00_MISSION_REPORT.md`, `evidence/B3_CHECKS_AND_REVIEW.md`,
  `POSTFLIGHT_HASHES.md`, `CHECKPOINT.md` and this file. The commit must equal the candidate plus exactly those five
  (`git diff --name-only 9cb9ba5 <commit>`); the result is recorded in the next records commit.

## Commit 5 checks after the commit (VERIFIED)

- `git diff --name-only 9cb9ba5 e3b680e` lists exactly the 5 records; all 35 blob ids of `POSTFLIGHT_HASHES.md` §B.3
  equal `git rev-parse e3b680e:<path>` (0 mismatches). Author and committer `…@users.noreply.github.com`.
- **A process slip, recorded.** The second pre-commit scan (`--cached`, 25 files, 1,436 added lines) reported one hit,
  `never:absolute_user_path` in `evidence/B3_CHECKS_AND_REVIEW.md` line 107, and the commit command ran before the hit
  was reviewed (the scan's exit status was hidden by a pipe). The hit is a false positive: the line described the
  CI-parity notes with the bare prefix `C:\` + `Users\`, with no user name (checked: the local user name does not
  occur in it). Commit 6 rewords the line, so the pushed range carries no such line in its final state; commit
  `e3b680e` is local and keeps it in its history.
- Branch: 5 commits ahead of `origin/main` `689c998`, 0 behind; nothing pushed.

## The push (2026-12-14, after the owner's exact `APPROVE M10A PUSH`)

- Before: `git ls-remote` showed `origin/main` at `689c998` and no remote M10A branch. Full-range scan
  `origin/main..HEAD` (73 files): only the two known false positives in `MISSION_PROMPT.md:147`; noreply 6 of 6
  commits (author and committer).
- `git push -u origin quanonic-m10a-research-framework`: exit 0, new branch at `dc7fd8c`. After: `origin/main`
  still `689c998`.
- `gh pr create`: PR #8 against `main`, open, mergeable. Not merged.

## After the merge (2026-12-15, recorded in M10A2 A0)

- PR #8 was **merged by the owner** on 2026-12-15 at 19:19:38 UTC: merge commit
  `a0b676ef62f2159dcda8e1b2d9d242512127f603`, parents `70ae89c` (`main`) and `dc7fd8c` (the PR head) (VERIFIED with
  `gh pr view 8` and `git log`).
- `9eecbb0` (the post-push records) was not in the PR. In M10A2 A0 the owner chose option (a): on the new branch
  `quanonic-m10a2-listing-evidence` (from `origin/main` `a0b676e`), `CHECKPOINT.md` and this file were written with
  their `9eecbb0` content (`git show`, no cherry-pick), these post-merge rows were added, and the result was
  committed as `M10A: post-merge mission records`. The local branch `quanonic-m10a-research-framework` still holds
  `9eecbb0`; it is not deleted.
