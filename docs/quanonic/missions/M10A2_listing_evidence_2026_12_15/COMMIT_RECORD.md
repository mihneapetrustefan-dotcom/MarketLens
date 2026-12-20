# M10A2 — Commit record

Branch `quanonic-m10a2-listing-evidence`, created from `origin/main` `a0b676e` (the PR #8 merge) and tracking it.
Before every commit: the repository `user.email` is the GitHub noreply address, and the commit's author and committer
are both `…@users.noreply.github.com` (checked by pattern, never printed); a pre-commit scan of the staged change.

| # | Commit | Message | Files | Noreply | Notes |
|---|---|---|---:|---|---|
| 1 | `b614ff1` | `M10A: post-merge mission records` | 2 | both noreply (VERIFIED after the commit) | parent `a0b676e`; scan `--cached` 2 files, 0 hits (exit 0, reviewed before the commit); Co-Authored-By trailer |
| 2 | `543a3e6` | `M10A2 Part A: class-aware listing evidence, security-master-v3, universe-v3` | 64 | both noreply (VERIFIED after the commit) | parent `b614ff1`; all Part A code, tests, fixtures and docs; the 5 protected untracked files not staged (VERIFIED: 0 in the staged list); no CRLF in the 64 files; scan `--cached` 64 files, 6,607 added lines, exit 0, 2 hits, both in `MISSION_PROMPT.md` line 50 (the verbatim §2.1 list naming the protected predictor and experiment id; the committed M09 and M10A prompts on `main` name them the same way; a name, no value); noreply PASS; Co-Authored-By trailer |
| 3 | `1204a36` | `M10A2 Part A: Gate G1 records (Part A report, CI parity)` | 4 | both noreply (VERIFIED after the commit) | parent `543a3e6`; `PART_A_REPORT.md`, `CHECKPOINT.md`, `COMMIT_RECORD.md`, `evidence/A_CI_PARITY.md`; scan `--cached` 4 files, 187 added lines, exit 0, 0 hits; noreply PASS; Co-Authored-By trailer |
| 4 | `5c369f5` | `M10A2 Part B: G1 addendum, live-sample fixes, exit-rules-v2, evidence` | 23 | both noreply (VERIFIED after the commit) | parent `1204a36`; the G1-addendum code and tests, the two live-run fixes, `exit-rules-v2`, the Part B evidence; no CRLF; scan `--cached` 23 files, 1,143 added lines, exit 0, 0 hits; noreply PASS; Co-Authored-By trailer. **Record slip, found at close-out:** its `CHECKPOINT.md` G1-6 row carried four sample-probe return percentages (§8.4 allows counts and tickers only; the scanner does not look for them); removed from the tree in commit 6; the history question is in `00_MISSION_REPORT.md` §10 item 1 |
| 5 | `02597cf` | `Merge origin/main into quanonic-m10a2-listing-evidence (M10A2 Part B sync)` | 2 | both noreply (VERIFIED after the commit) | merge commit, parents `5c369f5` and `e260786`; brings the articles archive and `docs/index.html` only (no overlap with the branch); CI parity on it: 7,727 ran, 1 accepted non-ok, 155 skipped, collisions exit 0; the independent review's scope |
| 6 | `2ac7509` | `M10A2 Part B: independent review fixes, sample re-run, evidence` | 36 | both noreply (VERIFIED after the commit) | parent `02597cf`; review fixes F1–F5/F7–F9, superseded builds refused, the strict subtype range, `test_m10a2_review_fixes.py`, the review record, the post-review evidence sections, the record correction; no CRLF; scan `--cached` 36 files, 921 added lines, exit 0, 0 hits; a return/price pattern check on the added doc lines: 0 results (one match, the "-100% sensitivity" rule name); noreply PASS; Co-Authored-By trailer |
| 7 | `758435c` | `Merge origin/main into quanonic-m10a2-listing-evidence (M10A2 §8.5 sync)` | 2 | both noreply (VERIFIED after the commit) | merge commit, parents `2ac7509` and `0c1ef12`; brings the articles archive and `docs/index.html` only; **the CI-parity head** |

## Close-out checks (2026-12-16, before the records commit)

- `git fetch`: `origin/main` at `0c1ef12`, contained in `HEAD` `758435c` (0 behind).
- **Full-range scan `origin/main..HEAD`, commit by commit** (each commit's diff against its first parent, its message,
  its author and committer): 0 hits in every commit except `543a3e6`, which has the two known hits in
  `MISSION_PROMPT.md` line 50 (row 2); author and committer noreply in 7 of 7 commits; no e-mail address in any
  message other than the Co-Authored-By noreply address. Net diff `origin/main...HEAD`: 78 files, 8,804 added
  lines, the same two known hits. A return/price pattern check over every commit's added lines finds research
  results only in `5c369f5` (row 4); the other matches are par values and note coupons in fixture titles, the prompt's
  own text, and filing-share ratios of the G1-9 counts.
- Protected paths: 15 of 15 metadata entries identical to the baseline (`POSTFLIGHT_HASHES.md`).
- CI parity on `758435c`: 7,745 ran, 1 accepted non-ok (`test_second_supervisor_is_refused`), 155 skipped, registry
  collisions exit 0.
- The records commit that follows changes only this folder's records; its own row, and the rows for the push, stay
  uncommitted for M10B's A0 (§8.5 item 4).

## Clean PR branch (2026-12-17; UNCOMMITTED rows, for M10B's A0)

Owner decisions (2026-12-17): `00_MISSION_REPORT.md` §10 item 1, option (b), a clean branch so the four sample figures
of `5c369f5` are never published; then option 1, parent `0c1ef12` (the CI-parity base), because `origin/main` had moved
to `880bafc` (4 bot commits: articles archive and `docs/index.html`). Git operations approved for this step only:
`git commit-tree`, `git branch <new> <sha>`, `git switch <new>`.

| Item | Value |
|---|---|
| Old branch (local only, never pushed, not deleted) | `quanonic-m10a2-listing-evidence`, OLD = `5dc2172db6358c820030094827c75eef1aebf54d` |
| Tree T | `00ce2f9c838fdbbee7bc33bb0c32d0116c1bfb93` |
| New branch | `quanonic-m10a2-listing-evidence-pr`, NEW = `41e4400c028d4991737b399799066e00d9065d0b` = `git commit-tree T -p 0c1ef12 -F <message file outside the repository>` |
| Message | `Quanonic M10A2: class-aware listing evidence, security-master-v3, bar validation`; a 5-line summary; the single-commit line naming `b614ff1..5dc2172` and this file; the Co-Authored-By trailer |
| Reason | §8.4 record slip in `5c369f5` (four sample-probe return percentages in `CHECKPOINT.md`) |
| Pre-checks | status empty; `0c1ef12` is an ancestor of `origin/main` `880bafc`; `git diff --name-only 0c1ef12 origin/main` (2 paths) shares no path with `git diff --name-only 0c1ef12 OLD` (81 paths); `git diff --name-only 758435c OLD` lists only the 5 mission-folder records; repository `user.email` noreply; no `GIT_AUTHOR_*`/`GIT_COMMITTER_*` variables |
| (a) | `HEAD^{tree}` == T: PASS |
| (b) | `git diff OLD HEAD` empty: PASS |
| (c) | `git rev-list --count origin/main..HEAD` == 1: PASS |
| (d) | full-range scan of `origin/main..HEAD` (the one commit, against its parent; 81 files, 9,077 added lines): only the two known name-only hits in `MISSION_PROMPT.md` line 50; author and committer noreply; no e-mail address in the message other than the Co-Authored-By noreply; no user name: PASS |
| (e) | return/price pattern check on the added lines: 41 matches, 0 research results (par values and note coupons in fixture and test titles and one docstring 36, the prompt's own text 2, filing-share ratios 2, the `slippage-v1` cost constant 1); the four removed figures absent: PASS |
| (f) | `git status --porcelain` empty before these rows; the 5 protected untracked files ignored by the local exclude (5/5) and untracked; protected metadata 15 of 15 identical to the A0 baseline: PASS |
| Byte check | the commit object and the message file contain 0 CR bytes (`od`) |

## The push (2026-12-17, after the owner's exact `APPROVE M10A2 PUSH`; UNCOMMITTED rows, for M10B's A0)

- Before: `git ls-remote` showed `main` at `880bafc` and no remote M10A2 branch; HEAD = NEW `41e4400` on
  `quanonic-m10a2-listing-evidence-pr`; the PR body (`evidence/B_PRE_PUSH_SUMMARY.md` plus the Claude Code line) scanned:
  no exposure hit, no e-mail address, no user name or path.
- `git push -u origin quanonic-m10a2-listing-evidence-pr`: exit 0, new remote branch at `41e4400`; upstream set.
  After: the only remote M10A2 branch is this one (the old branch `quanonic-m10a2-listing-evidence` was not pushed);
  `main` still `880bafc`.
- `gh pr create`: **PR #9** against `main`, open, not a draft, mergeable (`CLEAN`), title `Quanonic M10A2: class-aware
  listing evidence, security-master-v3, bar validation`. **Not merged.**
- CI at creation: the `Tests` workflow (`pull_request` event, started by GitHub for the PR, not dispatched) in progress
  on `41e4400`; its result is read in M10B's A0.
