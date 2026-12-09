# M09 — Checkpoint

**Resume:** `Resume Mission 09 from CHECKPOINT.md under exactly the same rules.` Part B only after G1, with
`Resume Mission 09 Part B from CHECKPOINT.md under exactly the same rules.`

| Item | Value |
|---|---|
| Branch | `quanonic-m09-data-expansion` (from `origin/main` `3887c45`; tracks `origin/main`, see `COMMIT_RECORD.md`) |
| Status | Part A close-out (A11): the one local commit |
| Helpers (outside the repository) | `$env:USERPROFILE\Documents\marketlens\_m09_helpers\` (`ci_parity_m09.py`, `baseline_m09.py`); CI-parity workspaces in `_m09_ci_parity\` |
| Next step | see the last row below |

| Step | State | Evidence / notes |
|---|---|---|
| A0.1–A0.2 preflight | DONE (VERIFIED) | Branch `quanonic-m08-hardening` `f15efa0`; only the 2 M08 records modified + the 5 never-staged protected files; noreply check passes |
| A0.3 snapshot | DONE (VERIFIED) | `_snapshots\M09_preflight_20261208T132954Z\`, SHA-256 equal |
| A0.4 fetch | DONE | `origin/main` `3887c45` |
| A0.5 branch | DONE | `git switch -c` accepted without a stash |
| A0.6 carried rows | DONE | `387026f` (2 files), noreply |
| A0.7 mission folder | DONE (uncommitted) | `MISSION_PROMPT.md` (no local user path in the prompt), `BASELINE_HASHES.md`, records |
| A0.8 baseline CI parity | DONE (VERIFIED) | 7,233 tests, 1 non-ok = the known Windows capture-lock test, 155 skipped; registry collisions 0. `evidence/A0_BASELINE_CI_PARITY.md` |
| A1 research store | IN PROGRESS (uncommitted) | `src/research_store/` (schema, location, timeutil, writer, reader, local_secrets, rate_limit, http); tests `tests/research_store/` |
| A2 SEC connector | IN PROGRESS (uncommitted) | `sec_items.py`, `sec_edgar.py`, `sec_current.py`; fixture tests |
| A3 Alpaca connectors | IN PROGRESS (uncommitted) | `alpaca.py`, `alpaca_stream.py`, `price_source.py`; fixture tests; docs read 2026-12-08 |
| A4 universe | IN PROGRESS (uncommitted) | `universe.py` (`universe-v1`); synthetic cases |
| A1 guards, owners, ignore, sizing | DONE (uncommitted, TESTED) | `tests/safety/test_m09_research_store_guards.py` (13 OK); `table_owners.py` declares the 14 `rs_*` tables (owner tests 19 OK); `.gitignore` M09 block (git check-ignore VERIFIED); `sizing.py` + `evidence/A1_SIZING.md` (5 OK; 17.4 GB est., 814.6 GB free) |
| A8 encrypted publication | DONE except records (uncommitted) | `db_encryption.py` (+ `dependency_missing` refusal); v2 publication; the 8 adapted tests pass (26 targeted OK); new `tests/scripts/test_m09_db_encryption.py` (33 OK before the dependency/wiring tests were added); `cryptography==51.0.1` pinned; `DB_ENCRYPTION_KEY` env on 44 steps in 25 workflows (§2.6 item 1 only); `run_health_summary.py` accepts `.db.enc` (+1 test, 15 OK); M08 `RUNBOOK_UNIQUE_INDEXES.md` passes `--key-file`; `RUNBOOK_DB_ENCRYPTION_KEY.md`; `PROPOSAL_PLAINTEXT_ASSET_DELETION.md`; OWNER_QUESTIONS O-M09-1..7 (**O-M09-2 blocks the merge**: downloads run before `pip install`) |
| A8 test run | DONE (TESTED) | `test_m09_db_encryption` + the 3 publication modules: 127 OK (631 s) |
| A1–A4 status | DONE (uncommitted, TESTED) | the IN PROGRESS rows above are complete: `tests/research_store/` 108 OK with A5–A6 |
| A5 backfill CLI | DONE (uncommitted, TESTED) | `scripts/research_backfill.py` (plan/status/sources, resume, caps, exit codes); `RUNBOOK_RESEARCH_BACKFILL.md`; `test_m09_backfill_cli.py` 15 OK |
| A6 data quality | DONE (uncommitted, TESTED) | `src/research_store/quality.py` (`research-data-quality-v1`, counts and rates only); `scripts/research_data_quality.py`; `test_m09_quality.py` 17 OK; writer bar-revision line reformatted (no behaviour change) |
| A7 design doc | DONE (uncommitted) | `docs/quanonic/research/RESEARCH_STORE_DESIGN.md`; README section "Mission M09" |
| A9.1 O-M08-14 | DONE (uncommitted, TESTED) | `signal-eval-v2` (default; new `signal_outcomes_v2` / `signal_evaluations_v2`; v1 refused unless the protected opt-in); `test_m09_signal_eval_v2.py` with 4 related modules: 89 OK; dashboard still reads v1 (O-M09-8) |
| A9.2 O-M08-15 | DONE (uncommitted, TESTED) | `feature-source-owner-v1`: stage 7 owns `event.independent_source_count`, stage 6 no longer writes or deletes it; `test_m09_feature_source_owner.py` with 3 related modules: 81 OK |
| A9.3 P14 | DONE (uncommitted, TESTED) | `constraints.txt` (25 pins; certifi and tzdata unpinned with the reason); 28 install lines `-c constraints.txt` (§2.6 item 2); `test_m09_constraints.py` with 4 related modules: 68 OK |
| A9.4 P15 | DONE (uncommitted, TESTED) | `run-metrics-v1` (`src/pipeline/run_metrics.py`; stages 2, 7, 9, 10); no workflow change (`$RUNNER_TEMP`); `test_m09_run_metrics.py` with 4 related modules: 85 OK |
| A9.5 O-M08-6(c), F11 | DONE (uncommitted, TESTED) | `public-report-v1` (`src/safety/public_report.py`); data-health and model-monitoring files counts-only by default, `--owner-detail` refused on a runner (O-M09-11); 18 unwrapped workflow scripts now print through `stage-output-filter-v1` (registry-check output byte-identical); `test_m09_public_safe_reports.py` 17 OK; 3 existing tests now request `--owner-detail` for full-detail answers |
| A9.6 F12 | DONE (uncommitted, TESTED) | `render_page` refuses an unprojected payload (`UnprojectedPayload`); `test_m09_render_page_guard.py` 7 OK; 3 template-compatibility tests use the unchecked fill for the 2 historic formats and assert the refusal (62 OK) |
| A9.7 reduce step | DONE (uncommitted, TESTED) | `daily.yml` step is an explicit, logged skip (§2.6 item 3); script and M03 guard unchanged; `test_m09_reduce_step.py` 4 OK; `archive_articles.yml` unchanged (O-M09-9) |
| A9.8 user paths | DONE (uncommitted, VERIFIED) | 7 occurrences in 5 M03–M05 records (none marked append-only) replaced with `<user>`; 0 left in the searched folders |
| A10 legacy health | DONE (uncommitted, VERIFIED) | `LEGACY_HEALTH.md` from the 10 most recent `daily.yml` run logs (read-only) and code reading; owner decisions L1–L6 listed, not taken; no code change (D13) |
| A11.1 CI parity | DONE (VERIFIED) | run 2, the evidence for the commit: merged tree `7a686a3` (`origin/main` `8ba69b9` + snapshot `b5f675d` of the staged index): **7,454 tests, 1 non-ok = the known Windows capture-lock test, 155 skipped**; registry collisions exit 0; +221 tests against A0, all accounted for by module; Pages guard 5 OK. Run 1 (`3887c45` + `17ae90f`) gave the same result; it was repeated because `main` moved by 6 bot commits (2 non-Part-A files). `evidence/A11_CI_PARITY.md` |
| A11.2 records | DONE | `CHANGE_MANIFEST.md` (C-01..C-31), `POSTFLIGHT_HASHES.md`, this file |
| A11.3 scan, noreply | DONE (VERIFIED) | 11 hits in the change set, all false positives; user-name check 0; noreply PASS. `evidence/A11_PRECOMMIT_SCAN.md`; the staged-set rerun is in `COMMIT_RECORD.md` |
| Next | A11.4 the one local commit, A11.5 `PART_A_REPORT.md`, then G1 | |
