# M08 — Commit record

This file records the commits it describes, so it is written after them and is **not part of them**. It stays
uncommitted until the next M08 commit (Part B), exactly as M07b's record was carried into M08.

## Part A commit (2026-12-05, local only)

| Item | Value |
|---|---|
| Commit | `aba1fa4a935f3a35b3a497b06a4f0d4b3e1f84b9` |
| Parent | `a7a5cc75bdcb68909c1ccb563af3fd35efad1c2a` (`origin/main`, fetched at A0) |
| Branch | `quanonic-m08-hardening` (1 commit ahead of `origin/main`) |
| Message | `M08 Part A: post-launch hardening (engineering)`, with the `Co-Authored-By` trailer |
| Content | 83 files, +7,370 / −313: 48 modified, 35 new. The explicit path list is `CHANGE_MANIFEST.md` (staged set = that list, VERIFIED) |
| Blob check | All 82 blob ids recorded in `POSTFLIGHT_HASHES.md` §2 equal the staged blobs (VERIFIED, 0 mismatches) |
| Noreply check | `user.email`, author and committer: `…@users.noreply.github.com` (VERIFIED before and after the commit) |
| Protected paths | Not staged (0). Metadata identical to `BASELINE_HASHES.md` §2 after the commit (VERIFIED) |
| Left untracked, as found | the 3 `docs/QUANT_MODELS_V4_*` files and `docs/recovery/` (content never opened) |
| Line endings | the 10 CRLF working files are still CRLF |
| Security Guidance plugin | its log (metadata only) shows `Commit review: … no API credentials and no Claude apps gateway sign-in` for this commit. No review ran, so nothing was sent (consistent with `SECURITY_GUIDANCE_CHECK.md`) |
| Push | **None.** The branch's upstream is still `origin/main` (git's default when a branch is created from a remote-tracking branch, A0). Nothing was pushed, merged, dispatched or deployed |

Hooks ran normally: no `--no-verify`, no `--amend`, no signing override.

## Next

Part A stops at owner gate G1. Part B starts only after the owner types exactly:
`Resume Mission 08 Part B from CHECKPOINT.md under exactly the same rules.`

---

## Part B, commit A — merge of `origin/main` (B7; VERIFIED, 2026-12-06)

| Item | Value |
|---|---|
| Instruction | Owner, in the session: "Yes, merge" |
| Procedure (as M07) | `git fetch origin` (already current: `origin/main` = `ca66eba`). The prediction with `git merge-tree --write-tree HEAD origin/main` gave tree `fb58dc5`, 0 conflicts. Then `git merge --no-ff --no-commit origin/main`, and `git commit -F <message file outside the repository>`. No `--no-verify` |
| Commit | `60f100969c26086b7d417a71068e313ca91cd9ba` |
| Parents | `aba1fa4` (Part A) and `ca66eba25eecf69668a808883286cc865792f34d` (`origin/main`, pipeline run 2026-12-06 09:52 UTC plus daily commits; 13 commits since `a7a5cc7`) |
| Tree | `fb58dc51e97e9f98c02843802b2d6b5ae387a798`, equal to the prediction |
| Content | exactly `main`'s 3 paths: `docs/index.html`, `data/archives/articles_2026-09.jsonl.gz` and `articles_2026-10.jsonl.gz`, each equal to `origin/main`. Every other path equals `aba1fa4`. No conflict, so the rule that `docs/index.html` conflicts take `origin/main` was not needed. The archives were written by git and never opened |
| Not in the commit | the uncommitted Part B work: 54 working-tree entries, identical before and after; no stash |
| Checks before it | the 3 staged paths equal `origin/main`; everything else equals HEAD; no unmerged path. Full CI-parity suite on the merged tree plus Part B work, in the data-free copy: **7,215 tests, `FAILED (failures=1, skipped=155)`**; registry-collision check exit 0. The one failure is the Windows capture-lock test `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused`. It is the A10 baseline failure, timing-dependent on Windows: it passed in this session's previous full run and on GitHub's Linux runner (REPORTED, M07b) |
| After it | `MERGE_HEAD` gone; branch 2 commits ahead of `origin/main`, 0 behind. **Nothing pushed**; no other branch touched; nothing dispatched or deployed |

## Part B, commit B — the Part B work (VERIFIED, 2026-12-06)

| Item | Value |
|---|---|
| Instruction | Owner, in the session: "Yes, commit B" |
| Commit | `f6b689b` (parent `60f1009`, commit A); tree `94e32847ce5a020e5b5d11139fefc33e29012b25` |
| Content | exactly the 52 listed paths (`git add --pathspec-from-file`, never `-A`); the staged set equal to the list. 2,736 insertions, 151 deletions |
| Workflow change | `.github/workflows/pipeline.yml`: the two P12 step-summary lines deleted, nothing else. No `uses:`, permission, secret or trigger change |
| Checks before it | added lines scanned for secrets and personal data: 0 hits. Four added lines matched protected-identifier patterns: three are test literals that exercise the guards (as in Part A's committed tests), and one documentation line in `OWNER_QUESTIONS.md` (O-M08-14) was reworded so that it no longer spells the protected label name. Tests: the CI-parity full suite on the same code (see `CHECKPOINT.md`, B7) |
| Not in the commit | the 5 untracked files that are never staged (`docs/QUANT_MODELS_V4_*`, 3 files; `docs/recovery/`, 2 files). This record and the `CHECKPOINT.md` update are written after the commit and stay uncommitted, as in Part A |
| After it | branch 3 commits ahead of `origin/main`. **Nothing pushed**; nothing merged into `main`, dispatched or deployed. Hooks ran normally: no `--no-verify`, no `--amend` |
