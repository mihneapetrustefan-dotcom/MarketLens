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

## Part B, commit C — B9 review fixes and B11 mission report (VERIFIED, 2026-12-06)

| Item | Value |
|---|---|
| Instruction | Owner, in the session: "Yes, commit C" |
| Commit | `d79dc23c8d6678202c8ae201002606020f0e1026` (parent `f6b689b`, commit B); tree `1025da8681f37076b8b7292003c16acf8025c02b` |
| Content | exactly the 14 modified paths (`git add --pathspec-from-file`, never `-A`); the staged set equal to the list. 749 insertions, 36 deletions. No `.github/` path |
| Checks before it | added lines scanned: 0 protected-identifier (NEVER) hits, 0 secret or personal-data matches. Tests on the same code: affected modules 247 OK; full CI-parity suite 7,233 tests, `FAILED (failures=1, skipped=155)` (the Windows capture-lock test), collision check exit 0; 7 of 7 mutation checks fail |
| Not in the commit | the 5 untracked files that are never staged. This record and the `CHECKPOINT.md` update are written after the commit and stay uncommitted |
| After it | branch 4 commits ahead of `origin/main`. **Nothing pushed**; nothing merged into `main`, dispatched or deployed. Hooks ran normally: no `--no-verify`, no `--amend` |

## B10 pre-push summary and commit D — local user paths (VERIFIED, 2026-12-06)

| Item | Value |
|---|---|
| Pre-push scan | Range `origin/main..HEAD` (then 4 commits): 4 messages, 10,856 added lines, every path. 0 real secrets or tokens; emails only `example.*` test domains and the Co-Authored-By `noreply@anthropic.com`; 0 hits for the owner's private identity; protected names only as guard-test strings and documentation (the same names are on `main` in the code's own definitions); no data, database, ledger, archive or binary file in the net diff (the 2 `data/archives` files come only from the merge and equal `origin/main`). Author and committer of every commit: the GitHub noreply address |
| Finding | 4 lines added by Part A (`CHECKPOINT.md` ×2, `RUNBOOK_UNIQUE_INDEXES.md` ×2) carried this machine's absolute user path. `main` already holds 7 such lines in 5 files (M03–M05 records) |
| Owner decision | Option (b): replace them in a new commit before the push; the Part A history keeps the old lines (no rewrite) |
| Commit D | `28db770551fcd34235e4ebae2b66211f073c7da7` (parent `d79dc23`); tree `222d9f0133820cd951f273805ee28e4553112e6e`. 2 files, 4 lines: the records get `<user>`, the runbook's PowerShell lines `$env:USERPROFILE`. Staged from the committed blobs, so `CHECKPOINT.md`'s uncommitted record lines are not in it |
| After it | the branch adds no local user path beyond `main`'s 7 (VERIFIED with `git grep`). `git fetch origin`: `origin/main` still `ca66eba`; the branch is 0 behind, 5 ahead, a fast-forward (`git merge-tree`: 0 conflicts). Nothing pushed |

## B10 — push and pull request (VERIFIED, 2026-12-06)

| Item | Value |
|---|---|
| Instruction | The owner typed exactly `APPROVE M08 PUSH` in the session |
| Before | `git fetch origin`: `origin/main` still `ca66eba`; branch 0 behind, 5 ahead; all 5 commits with noreply author and committer; the remote branch did not exist |
| Push | `git push origin refs/heads/quanonic-m08-hardening:refs/heads/quanonic-m08-hardening` (only this branch; no force, no `-u`; `backup-before-redact` not touched). Result: new branch. Remote head `28db770551fcd34235e4ebae2b66211f073c7da7` = local HEAD. No GH007 rejection |
| Workflows triggered by the push | none (`tests.yml` runs on `push` to `main` only) |
| Pull request | `mihneapetrustefan-dotcom/MarketLens` PR 5, `quanonic-m08-hardening` → `main`, open, not draft; GitHub: mergeable, clean. Body: the owner's four-item post-merge checklist in order (P2 rebuild + exposure audit; Gmail and secrets + alert-selftest; first `daily.yml` / `pipeline.yml` runs; unique indexes after two green `pipeline.yml` runs, P17). Body scanned before posting: 0 NEVER hits |
| Workflows triggered by the PR | `Tests` (`pull_request`, read-only permissions) on `28db770`, started 2026-12-06 18:24 UTC; result not recorded here |
| Not done | the PR is **not merged** and auto-merge is not enabled (the agent never merges). Nothing dispatched or deployed. These records (`COMMIT_RECORD.md`, `CHECKPOINT.md`) after commit C are uncommitted and not in the push |

## Post-merge check and commit E — the public signals page (VERIFIED, 2026-12-06)

| Item | Value |
|---|---|
| PR 5 | Merged by the owner (`fb5a081`); *Rebuild Dashboard (All Phases)* run 47686439806 pushed `f205f06` to `main` |
| Post-merge check | Read-only, owner instruction. Copies of `origin/main`'s `docs/index.html` and `docs/signals.html` outside the repository, audited with `scripts/public_exposure_audit.py`, then deleted. `index.html`: 0 NEVER-class hits, all 23 owner-only paths absent, notice visible, 423,557 bytes (350 KB target not met). Finding: `signals.html` still the 2026-09-04 page with the P6 per-signal table |
| Owner decision | Option (b): replace the live page with one that has no per-signal table and runs no d20 scoring |
| Commit E | `8dff2c3edbb3e4fbe7d00353f39a5d38a15e2741` (parent `28db770`); tree `a3c38da8291a71924c983aaf567876496bdceb85`. 2 files: `docs/signals.html` (static withdrawn page, no figures; 1,968 bytes) and the register entry. Owner instruction "Yes, go ahead". Pre-push scan: 0 hits in 45 added lines; the message's only email is the Co-Authored-By `noreply@anthropic.com`; noreply author |
| Push | `git push origin quanonic-m08-hardening:quanonic-m08-hardening`: `28db770..8dff2c3`, fast-forward of the existing remote branch; no force |
| Pull request | PR 6, `quanonic-m08-hardening` → `main`, open, not draft. GitHub: mergeable; 2 files. `git merge-tree` with `origin/main`: clean; `docs/index.html` stays `main`'s rebuilt page |
| Workflows triggered by the PR | `Tests` (`pull_request`) on `8dff2c3`, run 47687784557, pending when recorded |
| Not done | PR 6 **not merged** (the agent never merges); auto-merge off. Nothing dispatched or deployed. These records stay uncommitted (owner instruction) |

## PR 6 CI failure and commit F — the published-page test (VERIFIED, 2026-12-06)

| Item | Value |
|---|---|
| CI failure | PR 6 `Tests` run 47687784557 on `8dff2c3`: 7,380 tests, 1 failure, 187 skipped. `test_m08_dashboard_exposure` `test_the_published_page_if_present_has_a_known_format` required the 14 owner-only sections, which the rebuilt public page on `main` leaves out by design. Reproduced on a data-free copy of `main` alone: `main` fails since `f205f06`, which no `Tests` run had covered |
| Owner instruction | "Approved: apply the test fix as a second commit on PR #6, with the register entry", with three conditions (full CI-parity suite; noreply check and pre-push scan; normal push, PR files and check status) |
| Commit F | `f15efa02d3d3d0eb73b599e432ab7648f69fe6af` (parent `8dff2c3`); tree `cdc4e550e5781e8a1a8b577f711e9f3e7bab3a03`. 2 files: the one test (+11 −1) and the register entry. Author and committer noreply |
| Condition 1: full suite | Data-free copy of `git merge-tree origin/main HEAD` (`f205f06` + `8dff2c3` + `f15efa0`), tree `508409b8ed7bd3adf915a1e25f63bc8c248bcff4`: 1,089 files written raw, 50 filtered (no `data/`, `research/`, `docs/recovery/`, V4 documents or database/ledger files). Fresh Python 3.12.10 environment from `requirements.txt` (`numpy` 2.5.5). The exact `tests.yml` commands, `MARKETLENS_TEST_HERMETIC=1`, network blocked: **7,233 tests, `FAILED (failures=1, skipped=155)`**, 1,553 s. The only non-ok result is the known Windows capture-lock test (`test_supervisor_25_9g` `test_second_supervisor_is_refused`). The fixed test passes. Registry-collision check exit 0. The 147 tests fewer than on Linux are exactly the 3 pinned T7/T8 test files the copy leaves out. TESTED |
| Condition 2 | Both commits: noreply author and committer. Pre-push scan (81 added lines, both messages): 1 hit, a false positive (four ordinary words in a register sentence fit the app-password shape); the only message email is `noreply@anthropic.com` |
| Condition 3: push | `8dff2c3..f15efa0`, fast-forward, no force; `origin/main` still `f205f06`. PR 6: 2 commits, 3 files (`docs/TECHNICAL_DEBT_REGISTER.md` +57, `docs/signals.html` +13 −245, the test +11 −1); GitHub: mergeable. `Tests` run 47692073332 pending when recorded |
| Not done | PR 6 **not merged**; auto-merge off; nothing dispatched or deployed. PR 6's description still covers only the first commit. These records stay uncommitted |
