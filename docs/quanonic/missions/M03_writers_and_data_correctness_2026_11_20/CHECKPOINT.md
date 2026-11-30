# M03 — Writers and data correctness: checkpoint log

Mission directory: `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/`.
Resume rule: a resumed session reads this file, `CHANGE_MANIFEST.md` and the current diff, then continues from the
first step not marked DONE. It never redoes a completed step, never re-takes the snapshot, and never repeats a
commit step that already succeeded (check `git branch --list` and `git log -1` first).

## Pre-flight (2026-11-20)

| Check | Value | Same as M02 post-flight? |
|---|---|---|
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` | yes |
| Current branch | `fix-historical-retention` (tracks `origin/fix-historical-retention`) | yes |
| Local branches | 6, same tips (`backup-before-redact` 7cd520f untouched) | yes |
| Stash / staged | 0 / 0 | yes |
| `git status --porcelain` entries | 303 | yes |
| Files hashed (`-uall`, protected paths excluded) | 366 → [`baseline_hashes.txt`](baseline_hashes.txt) | yes: 365 byte-identical to M02 `postflight_hashes.txt`; the 366th is `postflight_hashes.txt` itself, which cannot record its own hash |
| Workflows | 27 in the working tree, 26 at HEAD | yes |

Protected-file metadata (content never read): `data/marketlens.db` 195997696 B, 2026-09-11T08:21:56Z;
`data/marketlens_corpus_v2.db` 205807616 B, 2026-10-04T16:55:40Z; `research/protected_tests/ledger.jsonl` 633 B,
2026-09-14T09:08:36Z; `docs/recovery/` 1124132 B (2026-11-09T18:16:38Z) and 5307 B (2026-11-10T10:51:40Z). Unchanged.

### Preservation snapshot

`%USERPROFILE%\Documents\marketlens\_snapshots\pre_M03_2026_11_20\` (outside the repository): 366 files under
`files/` (relative paths preserved), `MANIFEST.sha256` (366 entries, verified 366/366), `tracked_changes.patch`
(`git diff HEAD --binary`, `data/`, `research/`, `docs/recovery/` and database files excluded; 160 tracked files,
912,193 bytes). The `pre_M02_2026_11_18` snapshot was not touched and re-verified 241/241.

## Progress

| Step | Status | Notes |
|---|---|---|
| Pre-flight + snapshot | DONE | above |
| Phase 0 regression baseline | DONE | run 1: 214 modules, 5,928 tests, 7 F / 36 E / 1 skip. Triage in `REGRESSION_REPORT.md` §3: 5 (a) causes fixed (`gateway.py`, `td29_td30_verifier.py`, `test_workflow_safety.py`, `tests.yml` comment, `mock_transport.py`), 5 (b) causes with tests updated (`test_v4_baseline.py`, `test_build_event_studies.py`, `test_cache_price_candles.py`, `test_td35_manifest_v2.py`, `test_fail_safe_and_boundary.py`), 29 (c) ids recorded. New `tests/safety/test_m03_regression_fixes.py`. Re-runs 2–4: no (a) remains. |
| Phase 0 A3 check | DONE | `data/archives/` tracked: 35 files (24,532,677 B) at HEAD and on local `origin/main`; CI uses full `actions/checkout@v4` (no sparse/LFS) → directory present → `compute_features.py --archive-dir data/archives` finds it. **Not blocking.** Residual: refusal if a future change untracks it. |
| Writer inventory (pre) | DONE | scratch `writers_pre.json`: 334 sites (143 INSERT OR REPLACE over 135 tables, 47 IGNORE, 70 INSERT, 27 DELETE, 47 UPDATE) |
| Phase 1 WP-2 | DONE (code) | all 21 items implemented; `tests/safety/test_m03_writers.py`, `test_table_owners.py`. Run 5 failures (archive tests, WRITABLE contract, FakeEngine, fusion fixture, memory v1/v2 coexistence, td35 default-save) fixed; confirmed by the Phase 4 final run. |
| Phase 2 WP-3 | DONE (code) | all 23 items implemented + QB-254 verified; `tests/safety/test_m03_data_correctness.py` 48/48 OK and the legacy news modules 63/63 OK in a disposable copy (2026-11-29, run 6). A stray backspace byte in `source_credibility.py` (generated `\b`) was found and fixed; every changed file scanned for control bytes: 0. |
| Phase 3 data-health report | DONE | `scripts/data_health_report.py` (read-only: guard `apply=False` → `mode=ro` + `PRAGMA query_only`), `tests/safety/test_data_health_report.py`; with `test_m03_writers.py` 57/57 OK in a copy (run 7). Owner map regenerated (215 owned, 16 shared, 13 artifact writers); memory and feature-v2 writes made literal SQL so the static test sees them; owner/memory/feature modules OK (run 8). |
| Phase 4 static checks | DONE | ALL PASS after the review fixes (`STATIC_CHECKS.md`, regenerated 2026-11-29) |
| Phase 4 final regression | DONE | run 1 (6,045 tests: 1 M03 regression fixed, (b) updates), run 2 (6,048: only the 29 (c) ids), run 3 after the review fixes (6,065: the 29 (c) ids + 2 run-ledger fixture cases, (b), fixture fixed, run 13: 226 OK). No (a) remains (`REGRESSION_REPORT.md` §4) |
| Phase 4 independent review | DONE | 17 findings, dispositions in `00_MISSION_REPORT.md` §8; fixes TESTED (runs 11–12) |
| Phase 4 post-flight | DONE | register entry appended 2026-11-30 (prefix 266,026 B identical); results in `COMMIT_RECORD.md` §3; `postflight_hashes.txt` written last, before staging |
| Phase 4 local commit | see `COMMIT_RECORD.md` | a resumed session checks `git branch --list quanonic-local-m01-m03` and `git log -1` first and never repeats a step that succeeded |
