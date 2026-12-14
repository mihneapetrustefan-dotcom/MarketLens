# M10A — Commit record

Every commit of the mission, its author and committer check, and how it was verified. Nothing is pushed until the
owner types exactly `APPROVE M10A PUSH`.

| # | Commit | Message | Files | Noreply (author / committer) | Notes |
|---|---|---|---:|---|---|
| 1 | `babd5b4` | `M09 records: post-merge rows (carried into M10A)` | 2 | both `…@users.noreply.github.com` (VERIFIED) | E15; parent `f7fae48` (`origin/main`) |
| 2 | `0bdcd9f` | `M10A Part A: security master v2, universe-v2, event-study-v2, backtest-v2, prereg and seal` | 62 | both `…@users.noreply.github.com` (VERIFIED after the commit) | parent `babd5b4`; tree `9c64f3b30e8b7f5f44b6a8d5a0a89a9f396bbc68`; Co-Authored-By trailer |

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
