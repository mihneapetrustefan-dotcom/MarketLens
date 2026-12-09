# M05 — Real data, shadow rehearsal and release preparation: checkpoint log

Mission directory: `docs/quanonic/missions/M05_real_data_and_release_preparation_2026_12_01/`.
Resume rule (brief §12): a resumed session reads this file, `CHANGE_MANIFEST.md` and the current diff first; it
re-checks the pristine copy's SHA-256 against the value recorded below before any real-data step (re-download if
it differs; never reuse an unverified file); it runs `git log -1` and `git status` before any commit step; it never
repeats a completed step (download, a finished and compared shadow run, the commit).

## Pre-flight (2026-12-01)

| Check | Value | Same as M04 post-commit? |
|---|---|---|
| HEAD | `50e051799244167a8d252235284aa7da6ef469db` | yes |
| Current branch | `quanonic-local-m01-m03` (no upstream) | yes |
| Other branches | `backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7 | yes |
| Stash / staged | 0 / 0 | yes |
| `git status --porcelain -uall` | ` M` M04 `COMMIT_RECORD.md` (the post-commit result append); `??` the 3 `docs/QUANT_MODELS_V4_*` and the 2 `docs/recovery/*.json` | yes |
| Workflows | 28 in the working tree, 28 at HEAD | yes |
| `f224abc` full id (shadow "old" code) | `f224abc5689ae8b99680c19d16064ca80726d767` | — |
| Free space on C: | 875,778,187,264 B | — |

Protected metadata (size, mtime via `Get-Item`; content never read): `data/marketlens.db` 195,997,696 B
2026-09-11T08:21:56Z; `data/marketlens_corpus_v2.db` 205,807,616 B 2026-10-04T16:55:40Z;
`research/protected_tests/ledger.jsonl` 633 B 2026-09-14T09:08:36Z; `docs/recovery/` 1,124,132 B
(2026-11-09T18:16:38Z) and 5,307 B (2026-11-10T10:51:40Z). Identical to M04 pre-flight and post-flight.

**Baseline.** [`baseline_hashes.txt`](baseline_hashes.txt): the one non-protected modified file (M04
`COMMIT_RECORD.md`, 2,701 B, SHA-256 `a14dc183…`); the V4 and recovery files are not hashed. Every other file's
baseline is its HEAD blob (`50e0517`).

**Preservation.** `..\_snapshots\pre_M05_2026_12_01\` holds only the modified `COMMIT_RECORD.md` under `files/`
with `MANIFEST.sha256` (written and verified 1/1). Older snapshots untouched.

**Repository slug** (for the release download): read from `.git/config` by a stdlib helper that prints only
`owner/name` (no credentials in the URL).

## Progress

| Step | Status | Notes |
|---|---|---|
| Pre-flight + baseline + preservation + mission dir | DONE | above |
| Phase 0 regression baseline | DONE | 222 modules, 6,163 tests, 2 skips = run `phase0` (copy `20261201T112053Z`, working tree before any M05 edit: 191 modules / 5,569 tests outside `scripts`) + run `phase0b` (copy `20261201T114048Z` from `git archive 50e0517`: the 31 `scripts` modules, 594 tests). `phase0`'s module list had dropped `test_td35_scope_c_fusion_gate` (a transcription slip in the runner), hence `phase0b`. Failures: only (c) — 23 git sub-tests, capture launcher case. No (a), no (b); no pandas DLL error (O-M04-1 not observed) |
| P4 exclusion prerequisite (§7) | DONE | the four reports checked statically; `data_health_report.py` counted D20 rows (no exclusion), `version_comparison_report.py` and `audit_duplicate_comparisons.py` had gaps → manifest #1–#7; targeted run `m05fix1` (safety, memory, data_access, outcomes, attribution: 940 tests) green |
| Phase 1 obtain + verify the real-data copy | DONE | legacy asset `db-latest/marketlens.db`, 319,500,288 B, SHA-256 `483b63d79fc8d79f627925e22679f95ad665179772b5ae14768c3f0c14c83c6e`, downloaded 2026-12-01T11:55:41–11:56:03Z, ETag unchanged across the transfer; pristine copy registered read-only (`REAL_DATA_DIAGNOSTICS.md` §1) |
| Phase 2 report 1 data health | DONE | exit 0, pristine unchanged |
| Phase 2 report 2 version comparison | DONE | exit 0, pristine unchanged |
| Phase 2 report 3 model monitoring | DONE | exit 0, pristine unchanged |
| Phase 2 report 4 duplicate comparisons | DONE | exit 0, pristine unchanged; QB-253 cause found |
| P8 code (done early, independent of real data) | DONE | manifest #9–#12; targeted run `m05p8` (trading, modeling, new module, dashboard loop: 532 tests) green |
| Phase 3 setup | DONE | `shadow_old.db`, `shadow_new.db` copied from the pristine copy (SHA-256 equal), empty `archives\` beside each |
| Phase 3 stage pairs 1, 2, 3 | DONE | all exit 0 both sides |
| Phase 3 stage pairs 7, 8, 9 | DONE (executed in error, I-2) | exit 0 both sides; reclassified D |
| Phase 3 stage pairs 10, 11, 12, 13 | DONE | exit 0 both sides |
| Phase 3 comparison | DONE | `compare.py` (92 tables, 135 s) + `colstats.py`; no unexplained difference (`SHADOW_COMPARISON.md`) |
| Phase 4 P7 | DONE | 56 `uses:` pinned (3 actions, SHAs from `git ls-remote`, lightweight tags); triggers/concurrency fingerprints equal HEAD for all 28 workflows; diff touches only `uses:` lines; `tests/safety/test_m05_action_pinning.py` |
| Phase 4 P8 | DONE | `SELECTION_LABEL_NAME/VERSION` = `d5.abnormal_return`/`v1` |
| Phase 4 P6 | DONE | `docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` |
| Phase 5 static checks (first pass) | DONE | all PASS except N4b (one evaluator-name line, reviewed exception) |
| Phase 5 final regression | DONE | `final` (before the review fixes): 225 modules, 6,191 tests; **`final2` (final code): 225 modules, 6,195 tests, 2 skips**; only (c) in both |
| Phase 5 static checks (final) | DONE | ALL PASS except the reviewed exception N4b (`STATIC_CHECKS.md`) |
| Phase 5 post-flight | DONE | HEAD `50e0517` and branch unchanged; the 6 other branch tips unchanged; stash 0, staged 0; protected metadata identical to pre-flight (5 items); M04 `COMMIT_RECORD.md` SHA-256 = baseline `a14dc183…` (snapshot re-verified); no M01–M04 deliverable modified; register prefix identical (HEAD blob 273,533 B); **every database copy deleted** (`pristine\published_copy.db` 319,500,288 B, `shadow_new.db` 344,338,432 B, `shadow_old.db` 322,719,744 B; 0 database files remain under `_m05_realdata`); code copies (`code_old`, `code_new`, `code_reports`, `_m05_verify\code_50e0517`) deleted; every regression copy deleted after its run; reports kept (`_m05_realdata\20261201T115216Z\reports\`, 58 files); `postflight_hashes.txt` written |
| Phase 5 local commit | pending | |
| Phase 5 independent review | DONE | 10 findings (F1–F10), no Section 3 violation in the code; fixed F2, F3, F8 (code + 5 tests; run `m05review`: 320 tests green), F1, F4, F5, F6, F7 (documents); F9, F10 → owner questions O-M05-11, O-M05-12; reports and comparison re-run with the corrected rule: identical numbers |
| Phase 5 static checks / regression / review / post-flight / commit | pending | |

## Real-data workspace

| Item | Value |
|---|---|
| `_m05_realdata\<ts>` | `C:\Users\<user>\Documents\marketlens\_m05_realdata\20261201T115216Z\` |
| Code copies | `code_new` = `git archive 50e0517` (769 files); `code_old` = `git archive f224abc5689a…` (653 files); `code_reports` = `git archive 50e0517` + the six P4 exclusion files overlaid from the working tree (SHA-256 prefixes: `protected_content.py` f4a950f1de239893, `data_health_report.py` 4d303443a90c857a, `unique_index_migrations.py` 088435c1d184a003, `version_comparison_report.py` 4a7c576a192cac7d, `experience.py` 9b63b5b2b7eb409e, `audit_duplicate_comparisons.py` 433afb7829a6a2d8). No `data/`, `research/` or `docs/` in any copy |
| Database copies that exist | **none** (all three deleted at post-flight; a resumed session has nothing to re-verify and must not re-download) |
| Helpers (stdlib, `python -I`, session scratch directory; deleted after the commit) — SHA-256 prefixes | `regress.py` a335a8c4037d28d6, `shadow.py` 06c257f3e793010b, `reports.py` 6510d01d9c7b11c5, `compare.py` 2f24b9a91258858d, `colstats.py` 54a19ba451e036cf, `featdiff.py` 206b11da3d8a4c5a, `rerun_cmp.py` 1aa96d84a8f05ca0, `static.py` e378d6773459caf8, `pin.py` b1f159cdf1c316f0, `trig.py` 3d4e71a926d296c2, `remote_slug.py` 550d68d398ebe6f3, `dh_counts.py` 4f36dc55e6776a8d, `docapply.py` 11c520a1b0c03ce0, `regfix.py` d7b468819dbf9e1a |

## Incidents (self-reported)

| # | When | What | Effect |
|---|---|---|---|
| I-1 | Phase 4 prep (P8), 2026-12-01 | One `Grep` was given the repository ROOT as its path, with a glob naming two files (`scripts/train_models.py`, `src/modeling/dataset.py`), to read one constant. Brief §3.2 forbids any recursive search from the root: ripgrep walks the tree to apply the glob. | Only the two named files matched; the output showed two lines from them and nothing else. No protected file was opened, displayed, copied or used. Every later search names one of `src/`, `scripts/`, `tests/`, `.github/`, `docs/quanonic/` (or a single file) as its path. |

| I-2 | Phase 3, 2026-12-01 | **Stage misclassification.** The static classification called stage 7 network-free and not protected-touching, on the belief that `market.return_60d` is not a library feature. It is: `src/features/library.py:379` generates `market.return_{1,5,20,60}d` in a loop, so a literal search did not find it. Stages 7, 8 and 9 were rehearsed on both shadow copies. Stage 7 computes and writes the protected predictor; stage 8 (`src/modeling/dataset.py:268`, every numeric `research_features` row) and stage 9 use it as a model input. Stage 7's own output printed one coverage-count line for the predictor on each side, and that line was displayed once in this session's tool output when the log tails were read. | Nothing was written to any repository file. Stages 7, 8 and 9 are reclassified **D** (`SHADOW_COMPARISON.md` §1) and their results are reported as "executed in error", with no protected value compared: the comparison excludes `market.return_60d` rows in SQL, never reads protected-named columns and strips protected JSON keys. The two log lines were redacted in `reports\shadow_logs\s07_*.log` (a placeholder marks each); no other log mentions a protected name (count check). Stages 10–13 read no `research_features` (the `src/signals`, `src/attribution`, `src/memory` and `src/outcomes` code has no such reference; `src/outcomes/measurement.py:12`), so they stay **R**. Lesson: classify by what a stage reads and writes at run time, including dynamically built names, not by literal string search |

| I-3 | Phase 1, 2026-12-01 (raised by the review, F10) | Besides the one HTTPS GET of the release asset, two metadata-only header requests (`curl -I`) were made to the same asset URL, one before and one after the download, to read `Content-Length` and the ETag. §3.5 names "an HTTPS GET of the release asset". | No token, no body, nothing else contacted; the redirect `Location` (a signed URL) was never printed. Listed for owner confirmation (O-M05-12). |
| I-4 | Phase 5 review, 2026-12-01 (reviewer subagent, self-reported) | (1) `git log --oneline main..origin/main \| wc -l` and one failed `rev-parse` without pathspecs (only a count printed); (2) `git ls-remote` for six tags (the three tags plus their exact release tags) instead of three, in the permitted form; (3) read `src/modeling/first_baseline.py:340-389` (baseline code related to T7 whose name does not match `*t7*`; code only, no data). | Nothing protected was opened or displayed; no file written. |

Observation (not an incident): before the first search the exclusion glob `!{*t7*,*t8*,*_v4_*,adaptive/**,*.db}` was
tested on a harmless scratch directory (it excluded the planted `a_t7_x.py`, `test_t8_y.py`, `c_v4_z.py`,
`adaptive/inner.py`, `x.db`). A later search of `src/` with `adaptive/**` in the glob still listed `src/adaptive/`
files (ordinary source, not protected), so that form is not relied on: searches of `tests/` use
`**/adaptive/**` and name the protected modules explicitly.
