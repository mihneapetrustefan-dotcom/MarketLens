# M10A — Checkpoint

**Resume:** `Resume Mission 10A from CHECKPOINT.md under exactly the same rules.` Part B only after gate G1, with
`Resume Mission 10A Part B from CHECKPOINT.md under exactly the same rules.`

| Item | Value |
|---|---|
| Branch | `quanonic-m10a-research-framework` (from `origin/main` `f7fae48`; tracks `origin/main`) |
| Status | **Part A close-out (A12) in progress**: CI parity on the merged tree, records, scan, one local commit. Nothing pushed |
| Helpers (outside the repository) | `$env:USERPROFILE\Documents\marketlens\_m10a_helpers\` (`ci_parity_m10a.py`, `baseline_m10a.py`, `precommit_scan_m10a.py`, `redact_user_paths.py`); CI-parity workspaces in `_m10a_ci_parity\`; preflight snapshot in `_snapshots\M10A_preflight_20261213T093046Z\` |

| Step | State | Evidence / notes |
|---|---|---|
| A0 preflight, snapshot, branch, carried rows | DONE (VERIFIED) | `BASELINE_HASHES.md` §1; carried rows `babd5b4` |
| A0 baseline CI parity | DONE (TESTED) | 7,476 tests, 1 non-ok = the known capture-lock test, 155 skipped; collisions 0. `evidence/A0_BASELINE_CI_PARITY.md` |
| A1 research-store-v2 migration and seal | DONE (TESTED) | `schema_v2.py`, `holdout.py`, `writer.migrate_v2`; `test_m10a_schema_v2` 17 |
| A2 security master v2 and cost design | DONE (TESTED, FIXTURE) | `security_master.py`, `sec_listing.py`, `SECURITY_MASTER_V2_DESIGN.md`; `test_m10a_security_master` 21; Q-M10A-3 |
| A3 bars, actions, returns v2 | DONE (TESTED, FIXTURE) | `test_m10a_bars_returns` 15 |
| A4 universe-v2 | DONE (TESTED, FIXTURE) | `test_m10a_universe_v2` 5; Q-M10A-5 |
| A5 events, subtypes, clock | DONE (TESTED, FIXTURE) | in `test_m10a_event_study` |
| A6 event-study-v2 | DONE (TESTED, FIXTURE) | `EVENT_STUDY_V2_SPEC.md`; `test_m10a_event_study` 20 |
| A7 backtest-v2 and costs | DONE (TESTED, FIXTURE) | IBKR Tiered read 2026-12-13; `test_m10a_backtest_v2` 14; Q-M10A-1, -2, -12, -13 |
| A8 pre-registration, unseal, stage gate | DONE (TESTED) | `M10B_STAGE_B_PREREG.md` (DRAFT); `test_m10a_prereg_gate` 11, `test_m10a_engines_dry_run` 3; Q-M10A-9, -10, -11 |
| A9 backfill v2 and runbook | DONE (TESTED, FIXTURE) | `backfill_v2.py`; `test_m10a_backfill_v2` 5; `RUNBOOK_RESEARCH_BACKFILL.md` (this folder); Q-M10A-14 |
| A10 research-data-quality-v2 | DONE (TESTED, FIXTURE) | `quality_v2.py`; `test_m10a_quality_v2` 2 |
| A11 "Research (local)" owner-view section and guards | DONE (TESTED) | `owner_section.py`, `research_owner_view.py`, owner view section 8; `test_m10a_owner_section` 3, `test_m10a_research_guards` 10 |
| A12 close-out | IN PROGRESS | see `COMMIT_RECORD.md` |
| Part B | NOT STARTED | waits for gate G1 and the exact Part B resume phrase |
