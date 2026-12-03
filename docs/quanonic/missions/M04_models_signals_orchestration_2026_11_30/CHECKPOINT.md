# M04 — Models, signals, orchestration and CI: checkpoint log

Mission directory: `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/`.
Resume rule: a resumed session reads this file, `CHANGE_MANIFEST.md` and the current diff, then continues from the
first step not marked DONE. It never redoes a completed step and never repeats a commit step that succeeded (check
`git log -1` and `git status` first).

## Pre-flight (2026-11-30)

| Check | Value | Same as M03 post-commit? |
|---|---|---|
| HEAD | `3ef3be88acdf1a4ea6b285e2d9b24bfbe19068f5` | yes |
| Current branch | `quanonic-local-m01-m03` (no upstream) | yes |
| Other branches | `backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7 | yes |
| Stash / staged | 0 / 0 | yes |
| `git status --porcelain -uall` | ` M` M03 `COMMIT_RECORD.md`; `??` the 3 `docs/QUANT_MODELS_V4_*` and the 2 `docs/recovery/*.json` | yes |
| Workflows | 27 in the working tree, 27 at HEAD | yes |

Protected metadata (size, mtime via `Get-Item`; content never read): `data/marketlens.db` 195,997,696 B
2026-09-11T08:21:56Z; `data/marketlens_corpus_v2.db` 205,807,616 B 2026-10-04T16:55:40Z;
`research/protected_tests/ledger.jsonl` 633 B 2026-09-14T09:08:36Z; `docs/recovery/` 1,124,132 B
(2026-11-09T18:16:38Z) and 5,307 B (2026-11-10T10:51:40Z). Unchanged.

**Baseline.** [`baseline_hashes.txt`](baseline_hashes.txt): the one non-protected modified file (M03
`COMMIT_RECORD.md`, SHA-256 `c635fbe1…`); the V4 and recovery files are not hashed. Every other file's baseline is
its HEAD blob (`3ef3be8`).

**Preservation.** `..\_snapshots\pre_M04_2026_11_30\` holds only the modified `COMMIT_RECORD.md` under `files/`
with `MANIFEST.sha256` (verified 1/1). The older snapshots were not touched.

**Test-copy scope additions (owner decision P3), listed before copying:** `config/capture_universe_v1.json`
(8,265 B, tracked), `config/parent_universe_v1.json` (86,218 B, tracked) — instrument-universe definitions, not
captured data; `deploy/windows/capture_task.ps1` (8,843 B, tracked) — a scheduler script with no secret (M03 scan);
`docs/PHASE_25_9B_PREREGISTRATION.md` (3,345 B, tracked). None is a database, ledger, capture data, secret, `.env`,
recovery or V4 file.

## Progress

| Step | Status | Notes |
|---|---|---|
| Pre-flight + baseline + preservation | DONE | above |
| Phase 0 regression baseline | DONE | 219 modules, 6,057 tests, 1 skip; failures = the 23 git sub-tests + 12 pandas-DLL errors (Windows Application Control, new, (c)); no (a), no (b) (`REGRESSION_REPORT.md` §3) |
| Phase 1 WP-4 | DONE | 26 items coded (QB-121 identity key and QB-131 D20 mirroring DEFERRED); `tests/safety/test_m04_models_signals.py` 44 tests; targeted copies p1run1-3 green after triage. (a) found and fixed: `generate_signals.py` counts dict lacked the QB-113 keys (KeyError); QB-105 side effect (same-cutoff second ACTIVE signal) closed by `configuration_variants` (recorded, never active). (b) updated: `test_an_uncommitted_write_does_not_break_the_migration`, `test_only_the_one_constraint_changes`, `test_label_end_times_reads_measured_at`, `test_signal_records_the_validation_config_version`, `test_a_stored_signal_is_never_replaced_by_a_different_claim`, `test_the_repository_itself_refuses_the_overwrite`, `test_store_candles_is_idempotent`, `test_load_contexts_keeps_one_prediction_per_specification`. Table owner added: `signal_status_transitions`. |
| Phase 2 WP-5 | DONE | 28 items (QB-010 pinning, QB-057 engine scans, QB-078 observations DEFERRED/partial); `tests/safety/test_m04_orchestration.py`; p2run1: 1,837 tests, only the 23 git sub-tests (c). (b) updated: M02 positional check (`"$ML_DB"`), TD-35 download→verify order, `test_store_candles_is_idempotent` |
| Phase 3 A1 / data-health / QB-189 | DONE | 27 workflows rewritten (no `data/marketlens.db`, no `--allow-protected-db` in any run block); data-health + monitoring report-only steps; QB-189 entry points on `open_pipeline_db` (FK OFF unchanged) |
| Phase 4 P1 / P2 | DONE | `version_comparison_report.py` + `version_comparison.yml`; `signal_provenance` + `explain_signal.py`; `tests/safety/test_m04_provenance_and_versions.py`; (b) TD-35 inventory classifies the new workflow `report` |
| Documentation + register | DONE | living docs §M04 sections, `M04_DOCUMENTATION_CORRECTIONS.md`, root README pointer (QB-209), register entry appended: the file is HEAD's blob (268,244 B, SHA-256 `00310c53…`, byte-identical) followed by the M04 entry (+64 lines, −0); see I-7 |
| Phase 5 independent review | DONE | 18 findings (F1–F18), no Section 3 violation; fixed: F1 (no relabel; O-M04-9), F2 (`memory-v3`), F3, F4, F5, F6, F7, F8, F9, F11, F12, F13, F17; documented: F10, F14, F15 (PARTIAL, O-M04-10), F16 (deliverables), F18 (O-M04-11). Pre-final full run: 222 modules, 6,156 tests — only the 3 leakage guards (fixed: the version report now meets M03's read-only criterion), the capture launcher case (c) and the 23 git sub-tests (c). Targeted runs fix_run1/2 green |
| Phase 5 static checks | DONE | ALL PASS (one reviewed exception, M1: QB-105 identity columns set once on a new row) |
| Phase 5 final regression | DONE | final_run2 (copy `20261201T000736Z`, deleted): 222 modules, 6,163 tests, 2 skips; only (c): 23 git sub-tests, capture launcher case (`REGRESSION_REPORT.md` §4) |
| Phase 5 independent review | DONE | see the review row above and `00_MISSION_REPORT.md` §8 |
| Phase 5 post-flight | DONE | protected metadata (Get-Item) identical to pre-flight: `data/marketlens.db` 195,997,696 B 2026-09-11T08:21:56Z; `data/marketlens_corpus_v2.db` 205,807,616 B 2026-10-04T16:55:40Z; ledger 633 B 2026-09-14T09:08:36Z; `docs/recovery/` 1,124,132 B / 5,307 B unchanged; `postflight_hashes.txt` written; scratch helpers deleted after the commit |
| Phase 5 local commit | pending | |

## Incidents (self-reported)

| # | When | What | Effect |
|---|---|---|---|
| I-1 | Phase 2, 2026-11-30 | A content search (`Grep` for `row_count` over `scripts/*.py`) did not exclude the pinned T7 scripts and returned 5 matching lines of `scripts/rebuild_t7_research_database.py` (DDL column names of its own tables). | The file was not opened, copied, hashed or used; nothing derived from it. Every later search of `scripts/` excludes `*t7*` and `*_v4_*`. |
| I-3 | Phase 1, 2026-11-30 | Three recursive searches over `tests/` (file-name hits only: `load_rows`, `pit_event_labels`, `cache_hit`) did not exclude the pinned T7 test modules (`tests/research/test_t7_*`, `test_t8_*`). | No line of them matched or was displayed; none was opened. Later searches exclude them. |
| I-4 | Phase 2, 2026-12-01 | A `grep -rn ... tests` piped through `grep -v t7/t8/adaptive` (file names only) was refused by the session's permission classifier before running (the recursive scan itself did not exclude the protected and pinned modules). | Nothing was read. Repeated with the `Grep` tool and an excluding glob. |
| I-5 | Phase 5 review, 2026-12-01 (reviewer subagent, self-reported) | One `Grep` from the repository root whose exclusion glob did not take effect scanned file contents across the tree, including `research/protected_tests/`; it returned FILE NAMES only (among them a `docs/QUANT_MODELS_V4_*` file, the two pinned T7 scripts, a pinned T7 test and TD-20 T6B/T7/T8 documents). | No content shown; none of those files was opened, copied or used. |
| I-6 | Phase 5 review, 2026-12-01 (reviewer subagent, self-reported) | One `Grep` over `tests/` excluded only `test_t7*`/`test_t8*` and so also scanned `tests/adaptive/` (protected-touching modules); its single match was in `tests/scripts/`. | Nothing from `tests/adaptive/` was shown or opened. |
| I-7 | Phase 5, 2026-12-01 | The text-edit helper re-saved `docs/TECHNICAL_DEBT_REGISTER.md` (mixed line endings in the working tree: 823 CRLF lines) with CRLF everywhere while correcting the M04 entry, so the working-tree bytes of the earlier text changed (content unchanged). | Restored: the working-tree file is now HEAD's blob byte for byte (268,244 B, SHA-256 `00310c53…`) followed by the M04 entry. Git stores the register LF-normalised (`core.autocrlf=true`), so the committed history of the earlier text is identical either way; the earlier working-tree-only CRLFs (an artifact of an earlier tool) are not reproduced. |
| I-2 | Phase 1, 2026-11-30 | A recursive `grep -rn QB-190 docs` was refused by the session's permission classifier before running (it did not exclude the `docs/QUANT_MODELS_V4_*` files). | Nothing was read. Repeated only on `docs/quanonic/`. |
