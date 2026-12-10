# B5: sync, verification and independent review (2026-12-09)

Evidence tags: VERIFIED, TESTED, REPORTED, FIXTURE, NOT VERIFIED, OWNER DECISION. Helpers and logs are outside the
repository, in `$env:USERPROFILE\Documents\marketlens\_m09_helpers\partB\` and `_m09_ci_parity\`.

## 1. Commits (VERIFIED)

| Commit | What | Checks before it |
|---|---|---|
| `ec4f6b0` | Part B (49 files, parent `f462a73`) | explicit path list (49 paths; the 5 untracked protected files never staged); staged scan: 2 hits on a first draft (a protected predictor name as a literal in the new test), removed by taking the names from the script; then 49 files, 1,696 added lines, **0 hits**; noreply PASS |
| `e319523` | `git merge --no-ff origin/main` (B5.1) | `git fetch origin`: `origin/main` `dd62954`, the same as at B0. Its 7 commits since the branch base change only `docs/index.html` and `data/archives/articles_2026-10.jsonl.gz`; no path overlaps the branch, so **no conflict**. Ahead 4, behind 0 |
| `d7f1f1e` | the review fixes and record corrections (15 files, §5) | 15 files, 240 added lines, **0 hits**; noreply PASS |

## 2. Checks on the merged tree (B5.2)

| Check | Result |
|---|---|
| CI parity, run 1: `e319523` (merged tree `312a70bf`) | **Ran 7,473 tests in 1,709 s: FAILED (failures=1, skipped=155)**. The one non-ok is `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused`, the known Windows capture-lock test (§2.8). Registry collisions exit 0 (389 companies; the known non-blocking shared-ticker warning). +19 against Part A run 2 (7,454), all in 7 M09 modules: `test_m09_version_comparison_public` +9, `test_m09_universe` +3, `test_m09_sizing` +2, `test_m09_db_encryption` +2, `test_m09_alpaca` +1, `test_m09_backfill_cli` +1, `test_m09_reduce_step` +1 (from the two logs, VERIFIED). Superseded by run 2 for the commit |
| **CI parity, run 2: `d7f1f1e` (merged tree `2ef9cbdf` = the commit's own tree; the evidence)** | **Ran 7,476 tests in 1,819 s: FAILED (failures=1, skipped=155)**: the same single non-ok, the known Windows capture-lock test. Registry collisions exit 0. +3 against run 1, exactly the three new tests (`test_m09_alpaca`, `test_m09_universe`, `test_m09_version_comparison_public`, +1 each; VERIFIED from the two logs). `origin/main` read with `git ls-remote` after the run: still `dd62954` |
| `actionlint` 1.7.12 | only the pre-existing `pipeline.yml:75:19` (`string should not be empty`), as in M08 and Part A. No workflow changed after `e319523` |
| Pages build-risk check | `tests.safety.test_m08_pages_guard` 5 OK (rerun on the final records: `COMMIT_RECORD.md`) |
| Exposure audit | the public page built from an **empty synthetic database** through `build_payload` → `render_page` (the stage-16 path), written outside the repository, then `scripts/public_exposure_audit.py --root <that folder>`: **0 NEVER-class hits**, 1 INFO (`D.meta.protection.rule`, the rule's name). No database other than the in-memory synthetic one was opened |

CI parity is the §2.8 procedure: `git merge-tree --write-tree origin/main <head>`; a data-free raw-blob copy of that
tree outside the repository (50 tree entries filtered: `data/`, `research/`, `docs/recovery`, V4 names, database and
ledger files, the pinned T7/T8 files); a fresh Python 3.12.10 venv from `requirements.txt` with `-c constraints.txt`;
`PYTHONPATH=src python -m unittest discover -s tests -t . -v`, then `python src/check_registry_collisions.py`.

## 3. Secret and real-data scan of the whole range (B5.3, VERIFIED)

`origin/main..HEAD` at `e319523`: 143 files, 13,512 added lines, **14 hits, all false positives**:

| Hits | Classification |
|---|---|
| 11 | the same 11 as Part A (`evidence/A11_PRECOMMIT_SCAN.md`): 7 redacted `<user>` paths, the prompt's protected-data rule naming identifiers, SEC's public webmaster address in a recorded index header, a synthetic test value |
| 3 | M08 `COMMIT_RECORD.md` lines 73, 98, 112: the public `noreply` attribution address of the commit trailers (domain and local part checked by class; value not printed) |

The user-name check found 0. **Noreply PASS** on the author and committer of every commit in the range (`387026f`,
`f462a73`, `ec4f6b0`, `e319523`) and of `d7f1f1e`.

## 4. Independent read-only review (B5.4)

A fresh reviewer with no edit role read the diff `dd62954..e319523`, the mission prompt and the records, opened nothing
protected and ran only read-only git commands. **Verdict: APPROVE WITH FINDINGS. Nothing blocking.**

| Check | Result |
|---|---|
| 1. No guard weakened | PASS. `test_m05_action_pinning.py` unchanged; `src/safety/` gains only `public_report.py`; every changed test is equal or stricter |
| 2. Workflow changes = §2.6 items 1–3 + addendum items 4–6 | PASS. 44 key lines, 28 install lines, 24 install moves, 20 comment lines, 2 reduce-step skips; 0 changed `on:`, `concurrency`, `permissions`, `uses:`, `schedule`, `if:`, `with:` or `runs-on` lines |
| 3. Publish can never upload plaintext | PASS. Research-store refusal and key resolution come before any state read or upload; the only upload is the verified ciphertext; a missing dependency or any exception stops before the upload |
| 4. The store can never be published or committed | PASS, with a note (§5) |
| 5. Production ingests no M09 data | PASS. Outside `src/research_store/` only the publication refusal and the two research scripts import it; no workflow names them |
| 6. No secret, e-mail, user path or licensed content | PASS |
| 7. Every claim has evidence | 3 should-fix findings and small record errors (§5); the B1 totals, the O-M09-5 ratio, the D6 arithmetic, the universe counts and the whole `--plan` output were recomputed and agree |
| 8. Part B code | no blocking bug; 5 notes (§5) |

## 5. Findings and what was done

Each finding was checked here before it was acted on.

| # | Finding | Checked here | Done |
|---|---|---|---|
| 7a (should-fix) | the D6 figure 99.82% left RAD out without a reason | CONFIRMED. RAD from the store through the reader: 1,970 listed sessions to its Form 25-NSE of 2023-10-31, 1,885 with a bar, 85 missing | `B2_VERDICTS.md` §1: RAD row; **99.20% over 10 names**; verdict unchanged. `OWNER_QUESTIONS.md` O-M09-13, `CHECKPOINT.md` corrected; debt register appended (C-50, C-51) |
| 7b (should-fix) | the records say `universe-v1` never mixes two companies' bars under a reused ticker | CONFIRMED by code: the vendor intervals carry no dates (`vendor-asset-master-current`), so a sole vendor holder owns every bar of its symbol, and the asset master lacks most delisted companies | the claim corrected in `B2_VERDICTS.md` §3, `OWNER_QUESTIONS.md` O-M09-15 (now also blocking M10 use of the universe), `RESEARCH_STORE_DESIGN.md` §2.2, the `universe.py` docstring and the debt register. **No code guard:** a guard changes the universe rule, so it is a new universe version and an owner decision (O-M09-15). In the 8 sample sessions the 19 members are each one company across 2016–2026 (renames only: PCLN → BKNG, FB → META), so the sample shows no such case |
| 7c (should-fix) | the `sec-current-ticker-v1` CIK link (added after G1) sits under the O-M09-1 OWNER DECISION label | CONFIRMED | `RESEARCH_STORE_DESIGN.md` §2.3 marks it pending; new owner question **O-M09-18** with options and a recommendation |
| 7d | 776+7+3+4 = 790, not 793; caps cited as §2.4; CHECKPOINT still said B5 next | CONFIRMED: 793 stored rows = 790 distinct actions + 3 repeated records | corrected |
| 8a | the version-comparison public view refuses itself when a window-reuse count is 20 or 60 | CONFIRMED: `public-exposure-v1` treats 20 or 60 under a key naming a window or horizon as protected | keys renamed; new test with 20 and 60 (C-46, TESTED) |
| 8b | `public_report.code()` admits short lowercase free text; its docstring says free text can never pass | CONFIRMED | docstring corrected (use only on code columns); recorded. No behaviour change: tightening `CODE` would change every public report and needs its own tests |
| 8c | the news checkpoint scope carries no window version, so a window done before `news-window-v2` would be skipped | CONFIRMED | the scope names the rule; new test (C-47, TESTED) |
| 8d | the CIK link matches any symbol of the security, not only its current ticker | CONFIRMED | current ticker only; new test that fails on the previous code (C-48, TESTED) |
| 8e | an 8-K confirms a registrant, not common stock; a full-day halt reported as zero volume excludes a name for up to 60 sessions | CONFIRMED (docstring claim and logic) | docstring corrected; O-M09-18; debt register |
| 4 (note) | `.gitignore` has no `*.db` or SQLite sidecar rule for a renamed store copy inside the working tree | CONFIRMED | recorded in the debt register. Low risk: the store path guard refuses any store inside a git working tree, and publication refuses a store |

Tests after the fixes (targeted, this machine): `tests/research_store/` 117 OK; the M09 safety set with
`test_m04_provenance_and_versions` 69 OK. The full result is CI parity run 2 (§2).

## 6. D15 (O-M08-13): post-merge owner check

The full `pipeline.yml` run of 2026-12-13 has not happened (today is 2026-12-09), so the check stays a post-merge
owner step. Read-only, with `gh run list` and `gh run view --log` (nothing dispatched): the latest scheduled run
(2026-12-09 14:30 UTC, success) has **no HTTP 403** in its log; its 5 lines containing "403" are timestamps and a digest.

## 7. Not done

- B4, the optional real-data cross-check: not performed (it needs a §2.1(c) copy of the production database, and no
  Part B verdict depends on it). NOT VERIFIED.
- Nothing pushed; no pull request. The push waits for exactly `APPROVE M09 PUSH`.
