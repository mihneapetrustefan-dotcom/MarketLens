# M09 — Commit record

Every commit on `quanonic-m09-data-expansion`, with the instruction it rests on and the checks run before it.
Nothing here is pushed unless a section says so.

## A0.6 — the carried M08 rows (VERIFIED, 2026-12-08)

| Item | Value |
|---|---|
| Instruction | Mission prompt A0.6 (the M09 prompt is the owner's instruction for Part A's local commits) |
| Preflight | Branch `quanonic-m08-hardening` at `f15efa0`; uncommitted: exactly the M08 `CHECKPOINT.md` and `COMMIT_RECORD.md`, plus the 5 never-staged untracked protected files (3 `docs/QUANT_MODELS_V4_*`, 2 under `docs/recovery/`). Repository-level `user.email`: noreply check passes |
| Snapshot | `_snapshots\M09_preflight_20261208T132954Z\` (outside the repository), SHA-256 equal to the working copies |
| Fetch | `origin/main` = `3887c45c75f6b32948206de7257de24c53f2e7c8` |
| Branch | `git switch -c quanonic-m09-data-expansion origin/main`: accepted (both files had the same blob on `f15efa0` and `origin/main`, so no stash was needed). The new branch tracks `origin/main` (git's default for a start point that is a remote branch); the push will name the branch explicitly (`-u origin quanonic-m09-data-expansion`) |
| Carried rows | both files' SHA-256 unchanged after the switch |
| Commit | `387026fb86631ea3adbb7e66c698787bb0243f92` `M08 records: post-merge rows (carried into M09)`: 2 files (M08 `CHECKPOINT.md` +11 −2, `COMMIT_RECORD.md` +58). Author and committer noreply |
| Not done | nothing pushed |

## A11.4 — the Part A commit (VERIFIED, 2026-12-09)

| Item | Value |
|---|---|
| Instruction | Mission prompt A11.4 (one local commit); the owner's resume phrase on 2026-12-09 |
| Commit | `f462a73d997aae2b35620372f95275f910e5dd2f` `M09 Part A: research store, SEC/Alpaca connectors, universe, encrypted publication, M08 carry-overs`; tree `0168d70abd6ab0050a206de12050b056eaacdde4`; parent `387026f`; committed 2026-12-09 10:16 UTC. 138 files (58 added, 80 modified), +11,869 / −221 lines. Author and committer noreply |
| Staging | explicit paths only (`git add --pathspec-from-file`, 138 paths); the staged list equalled the planned list both ways; nothing unstaged; the 5 untracked protected files never staged (two code paths that only contain `_secrets` or `_research_store` in their names, `local_secrets.py` and `test_m09_research_store_guards.py`, are module files) |
| CI parity | run 2 on the merged tree `7a686a3` (`origin/main` `8ba69b9` + snapshot `b5f675d` of the staged index): 7,454 tests, the 1 accepted non-ok, 155 skipped; registry collisions exit 0 (`evidence/A11_CI_PARITY.md`). The commit differs from `b5f675d` only in the 3 records written after the run (`CHECKPOINT.md`, `POSTFLIGHT_HASHES.md`, `evidence/A11_CI_PARITY.md`; documentation) |
| Pages guard | `tests.safety.test_m08_pages_guard` 5 OK on the final records |
| Scan, range 2 (the staged set) | 137 files with added lines (the 138th, `tests/research_store/__init__.py`, is empty), 11,869 added lines, 11 hits: the same 11 false positives as range 1 (`evidence/A11_PRECOMMIT_SCAN.md`). One extra hit on an earlier draft (an A11 record quoting the generic user-path pattern) was removed by rewording before the commit |
| Noreply | the author and committer e-mails are GitHub noreply addresses: PASS (values not printed) |
| Hash record | `POSTFLIGHT_HASHES.md` §3: all 137 listed blob ids equal `git rev-parse f462a73:<path>` (VERIFIED, 0 differ) |
| `main` | moved from `3887c45` to `8ba69b9` before the commit: 6 bot commits changing only `data/archives/articles_2026-10.jsonl.gz` and `docs/index.html`. The remote-tracking ref was updated by a background fetch at 2026-12-09 09:51 UTC, not by a mission command. The branch is ahead 2 / behind 6 against `origin/main`; the merge is B5 |
| Not done | **nothing pushed** (`git ls-remote` shows no remote branch); no pull request |
| Uncommitted after the commit | this section, `PART_A_REPORT.md` and the G1 rows of `CHECKPOINT.md` (C-30). They record the commit id, so they go into the next commit |

## B5 — the Part B commit (VERIFIED, 2026-12-09)

| Item | Value |
|---|---|
| Instruction | Mission prompt B5 and §2.7 (local commits on the M09 branch); the owner's resume phrase and addendum of 2026-12-09 |
| Commit | `ec4f6b0f3836aa2e5294f783fe9b9a54504cb779` `M09 Part B: live sample verdicts, measured sizing, G1 owner decisions`; tree `ff07c466c23e9e625b594ea3a7e52ccbb001dae3`; parent `f462a73`; committed 2026-12-09 18:18 UTC. 49 files (4 added, 45 modified), +1,696 / −202 lines, including the Part A records written after `f462a73` (C-30). Author and committer noreply |
| Staging | explicit paths only (49, `git add --pathspec-from-file`); nothing else staged; the 5 untracked protected files never staged |
| Scan (the staged set) | first pass 2 hits: a protected predictor name written as a literal in the new O-M09-10 test. Fixed by taking the names from the script; second pass 49 files, 1,696 added lines, **0 hits** |
| Tests before it | targeted: `tests/research_store/` 115 OK; the M09 safety set 56 OK; the new test module 9 OK after the scan fix |
| Noreply | PASS (values not printed) |

## B5.1 — the merge of `origin/main` (VERIFIED, 2026-12-09)

| Item | Value |
|---|---|
| Instruction | Mission prompt B5.1 (`git fetch`, `git merge origin/main`, a merge commit) |
| Fetch | `origin/main` = `dd629540ead61a8e81708f6102c0c73ff8b2923c`, unchanged since B0 |
| Merge | `git merge --no-ff origin/main`: `e3195237bc745277d28f51ba532f26c33005acda` `Merge origin/main into quanonic-m09-data-expansion (M09 B5)`, parents `ec4f6b0` and `dd62954`; tree `312a70bf59077c9ed09aeadb271e9d9499b5f6d1`. It brought 2 files (`docs/index.html`, `data/archives/articles_2026-10.jsonl.gz`); neither is on the branch, so **no conflict**. Ahead 4, behind 0 |
| Noreply | PASS |

## B5.4 — the review-fix commit (VERIFIED, 2026-12-09)

| Item | Value |
|---|---|
| Instruction | Mission prompt B5.4 ("fix the confirmed findings with tests, then re-run step 2") |
| Commit | `d7f1f1ed8ba7b7bfdbe077557f1ca0b1772b6244` `M09 B5: independent review fixes and record corrections`; tree `2ef9cbdfad8fa05c36a066dd23b66c2b0396233a`; parent `e319523`; committed 2026-12-09 18:46 UTC. 15 files, +240 / −55 lines (C-46..C-51) |
| Staging | explicit paths only (15); the staged list equalled the modified files; the 5 untracked protected files never staged |
| Scan (the staged set) | 15 files, 240 added lines, **0 hits** |
| Tests before it | targeted: `tests/research_store/` 117 OK; the M09 safety set with `test_m04_provenance_and_versions` 69 OK; the new CIK-link test fails on the previous `universe.py` and passes on the fix |
| Noreply | PASS |
| Not done | nothing pushed; no pull request |
