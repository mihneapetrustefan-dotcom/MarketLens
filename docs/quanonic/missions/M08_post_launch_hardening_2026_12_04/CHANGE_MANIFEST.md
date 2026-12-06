# M08 — Change manifest (Part A)

One local commit on `quanonic-m08-hardening`, parent `a7a5cc7` (`origin/main`): `M08 Part A: post-launch hardening (engineering)`. **Explicit path list below; nothing else is staged.** Line endings are each file's own (CRLF files stay CRLF). Not pushed.

83 paths: 48 modified, 35 new.

| # | Path | +/− | Step | Change | Why |
|---|---|---|---|---|---|
| P-1 | `.github/workflows/archive_articles.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-2 | `.github/workflows/backfill_article_entities.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-3 | `.github/workflows/bootstrap_db_publication.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-4 | `.github/workflows/build_event_studies.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-5 | `.github/workflows/build_research_observations.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-6 | `.github/workflows/cache_price_candles.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-7 | `.github/workflows/compute_features.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-8 | `.github/workflows/daily.yml` | +14/−2 | A6, A8 | pins as above; one step *Run health summary (public-safe, report-only)* before the failure alert | D-M08-10, D-M08-9 |
| P-9 | `.github/workflows/evaluate_portfolio_risk.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-10 | `.github/workflows/evaluate_signals.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-11 | `.github/workflows/fuse_events.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-12 | `.github/workflows/generate_signals.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-13 | `.github/workflows/migrate_phase1.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-14 | `.github/workflows/monthly_backfill.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-15 | `.github/workflows/pipeline.yml` | +15/−3 | A6, A8 | pins as above; the same summary step | D-M08-10, D-M08-9 |
| P-16 | `.github/workflows/populate_events.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-17 | `.github/workflows/predict.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-18 | `.github/workflows/rebuild_dashboard.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-19 | `.github/workflows/reduce_db_size.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-20 | `.github/workflows/run_backtest.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-21 | `.github/workflows/run_paper_session.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-22 | `.github/workflows/run_trading_loop.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-23 | `.github/workflows/test_email.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-24 | `.github/workflows/tests.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-25 | `.github/workflows/train_models.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-26 | `.github/workflows/verify_phases.yml` | +2/−2 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-27 | `.github/workflows/version_comparison.yml` | +3/−3 | A6 | `uses:` SHA upgrades only (Node-24: checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2 where used); no trigger, schedule, concurrency or permission change | D-M08-10, §2.6 |
| P-28 | `docs/TECHNICAL_DEBT_REGISTER.md` | +66/−0 | A10 | the M08 Part A entry, appended (prefix byte-identical) | append-only |
| P-29 | `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | +12/−0 | A3–A9 | appended §R18 (M08 versions, runbooks, owner view) | docs |
| P-30 | `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` | +10/−0 | A3 | appended: the gate is versioned `elig-v2` | O-M07-3 |
| P-31 | `docs/quanonic/missions/M07b_ci_parity_fix_2026_12_03/COMMIT_RECORD.md` | +26/−0 | A0 | the carried M07b push-result append, committed as found | brief A0 / A10.4 |
| P-32 | `requirements.txt` | +12/−0 | A4 | `numpy==2.5.5` with a dated comment | O-M07b-1 (approved in the M08 brief) |
| P-33 | `scripts/migrate_unique_indexes.py` | +175/−25 | A5 | `--check` (read-only, bounded) and guarded all-or-nothing `--apply` / `--rollback` | O-M06-4, D-M08-11 |
| P-34 | `scripts/version_comparison_report.py` | +4/−1 | A3 | `version-comparison-v4` (v3 + `model_identity`) | O-M07-4 |
| P-35 | `src/dashboard.py` | +445/−191 | A9.4 | rule-v2 predicate in every collector query on a constrained table (`_keep`, `_keep_pattern`, `_not_protected_challenger`); sanitiser; verdict labels; staleness; `terminal-data-v2` meta; compact JSON | D-M08-4/5 |
| P-36 | `src/data_access/trading_loop_schema.py` | +6/−0 | A3 | nullable `gate_version` column on `signal_eligibility` | O-M07-3 |
| P-37 | `src/data_access/unique_index_migrations.py` | +149/−11 | A5 | the readiness check and the guarded migration | D-M08-11 |
| P-38 | `src/domain/trading_loop_models.py` | +24/−1 | A3 | `ELIGIBILITY_GATE_VERSION = elig-v2`; `elig-v1` kept for provenance | O-M07-3 |
| P-39 | `src/email_notifier.py` | +83/−7 | A7 | port-chosen STARTTLS/SSL with a verifying context, 15 s timeout, redaction, `last_error` | D-M08-6 |
| P-40 | `src/trading/eligibility.py` | +12/−3 | A3 | records the gate version on each decision | O-M07-3 |
| P-41 | `src/trading/repository.py` | +7/−4 | A3 | writes the gate version | O-M07-3 |
| P-42 | `test_email_setup.py` | +2/−2 | A7 | prints the redacted transport description only | §2.4 |
| P-43 | `tests/safety/test_m05_action_pinning.py` | +12/−5 | A6, A7 | expected pins moved to the Node-24 SHAs; `alert-selftest.yml` trigger frozen | D-M08-10 |
| P-44 | `tests/safety/test_m05_protected_content.py` | +1/−1 | A3 | expects `version-comparison-v4` | O-M07-4 |
| P-45 | `tests/safety/test_m06_protection_v2.py` | +1/−1 | A3 | expects `version-comparison-v4` | O-M07-4 |
| P-46 | `tests/safety/test_m06_unique_indexes.py` | +20/−4 | A5 | `--apply` calls carry the new confirmation, digest and backup | D-M08-11 |
| P-47 | `tests/safety/test_m07_loop_protected_gate.py` | +2/−1 | A3 | expects `elig-v2` | O-M07-3 |
| P-48 | `tests/scripts/test_td35_scope_b_publication.py` | +3/−0 | A7 | INVENTORY classifies `alert-selftest.yml` (`none`) | TD35 |
| P-49 | `.github/workflows/alert-selftest.yml` | new, 47 lines | A7 | manual (`workflow_dispatch`) e-mail self-test; `contents: read`; own concurrency group; 5 min; pinned actions | D-M08-6/8 |
| P-50 | `docs/quanonic/RESEARCH_PROGRESS.md` | new, 21 lines | A9.5 | M09–M13 table, all *not defined* (for the architect) | A9.5 |
| P-51 | `docs/quanonic/ci/ACTIONS_PINS.md` | new, 52 lines | A6 | the pin manifest (action, SHA, tag, release, inputs) | D-M08-10 |
| P-52 | `docs/quanonic/dashboard/EXPOSURE_MANIFEST.md` | new, 166 lines | A9.1/A9.2 | inventory, sizes, PUBLIC-SAFE / OWNER-ONLY / NEVER classification, enforcement | D-M08-4/5 |
| P-53 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/00_MISSION_REPORT.md` | new, 14 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-54 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/BASELINE_HASHES.md` | new, 45 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-55 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/CHANGE_MANIFEST.md` | new, 101 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-56 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/CHECKPOINT.md` | new, 110 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-57 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/DEPENDENCY_AUDIT.md` | new, 45 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-58 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/OWNER_QUESTIONS.md` | new, 337 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-59 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/PART_A_REPORT.md` | new, 169 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-60 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/POSTFLIGHT_HASHES.md` | new, 201 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-61 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/POST_MERGE_WATCH.md` | new, 59 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-62 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/RUNBOOK_ALERTS_GMAIL.md` | new, 106 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-63 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/RUNBOOK_UNIQUE_INDEXES.md` | new, 163 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-64 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/SECURITY_GUIDANCE_CHECK.md` | new, 72 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-65 | `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/VERSIONING_DECISIONS.md` | new, 21 lines | A0–A10 | M08 mission record | brief §2.10 / A10 |
| P-66 | `scripts/alert_selftest.py` | new, 129 lines | A7 | the self-test sender (`--dry-run` never connects) | D-M08-6 |
| P-67 | `scripts/build_owner_dashboard.py` | new, 498 lines | A9.5 | the local owner view (output guard, 6 sections, fail closed) | D-M08-4 |
| P-68 | `scripts/public_exposure_audit.py` | new, 178 lines | A9.3 | counts-and-locations scanner of generated public files; `--sizes` | D-M08-5 |
| P-69 | `scripts/run_health_summary.py` | new, 414 lines | A8 | the public-safe run summary (always exit 0) | D-M08-9 |
| P-70 | `src/safety/denylist_reader.py` | new, 106 lines | A9.5 | read-only reader: guard, `mode=ro`, authorizer, rule v2 | D-M08-2; O-M08-10 |
| P-71 | `src/safety/public_exposure.py` | new, 247 lines | A9.3/A9.4 | NEVER patterns from the protection rule; scanner; sanitiser (incl. JSON-encoded strings) | D-M08-4/5 |
| P-72 | `tests/safety/fixtures/m08_dashboard_payload_pre_m08.json` | new, 238 lines | A9.4.5 | synthetic payload, pre-M08 format | A9.4.5 |
| P-73 | `tests/safety/fixtures/m08_dashboard_payload_terminal_data_v2.json` | new, 250 lines | A9.4.5 | synthetic payload, terminal-data-v2 | A9.4.5 |
| P-74 | `tests/safety/test_m08_actions_manifest.py` | new, 79 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-75 | `tests/safety/test_m08_alerts.py` | new, 343 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-76 | `tests/safety/test_m08_dashboard_exposure.py` | new, 595 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-77 | `tests/safety/test_m08_dependency_pins.py` | new, 61 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-78 | `tests/safety/test_m08_exposure_audit_script.py` | new, 138 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-79 | `tests/safety/test_m08_owner_view.py` | new, 264 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-80 | `tests/safety/test_m08_pages_guard.py` | new, 69 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-81 | `tests/safety/test_m08_run_health_summary.py` | new, 360 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-82 | `tests/safety/test_m08_unique_index_tooling.py` | new, 372 lines | A2–A9 | new M08 test module (synthetic data only) | tests |
| P-83 | `tests/safety/test_m08_versions.py` | new, 148 lines | A2–A9 | new M08 test module (synthetic data only) | tests |

**Never staged** (untracked before M08, protected or excluded by the brief; left exactly as found, content never opened):

- `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md`
- `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json`
- `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json`
- `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json`
- `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json`

**Not committed in Part A:** `COMMIT_RECORD.md` of this mission is written after the commit (it records the commit) and is carried into Part B, as M07b's record was carried into M08.

---

# Part B — working-tree changes (2026-12-06; not committed)

Uncommitted on `quanonic-m08-hardening` above `aba1fa4`. Line endings are kept as found: the CRLF working copies
were edited byte-wise. Counts are `git diff --numstat HEAD` at the time of writing. The paths are listed for the
commit step that needs owner instruction. The protected and excluded untracked files listed above stay unstaged
and unopened.

| # | Path | +/− | Decision | Change |
|---|---|---|---|---|
| B-1 | `.github/workflows/pipeline.yml` | +0/−2 | P12 | the two `cat … >> "$GITHUB_STEP_SUMMARY"` lines only |
| B-2 | `src/dashboard.py` | +232/−16 | P6, P8–P11 | `public_projection` (`public-view-v1`); `build_full_payload`, with `build_payload` now its projection; template: notice, normalisation shim, "not published" notes, trading-view intercept |
| B-3 | `src/safety/denylist_reader.py` | +26/−2 | P1 | `denylist-reader-v2` (tightening only) |
| B-4 | `src/safety/stage_output.py` | new | P21 | printed-output filter |
| B-5 | 19 stage scripts (`scripts/{backfill_article_entities, populate_events, fuse_events, build_event_studies, build_research_observations, compute_features, train_models, predict, generate_signals, measure_outcomes, attribute_errors, build_memory, run_experiment, run_research, build_dashboard, build_pit_labels, data_health_report, model_monitoring_report}.py` and `cache_price_candles.py`) | +3/−1 each | P21 | `main()` runs under `public_stage_output()` |
| B-6 | `scripts/cache_price_candles.py` | +20/−5 in all | P20 | benchmark minute anchors = event anchors; the skip-count message; P21 wrapper |
| B-7 | `scripts/evaluate_signals.py` | +22/−35 | P6, P5, P21 | public page: aggregates only, no protected-window evaluation; notice; P21 wrapper. Scoring unchanged (O-M08-14) |
| B-8 | `scripts/build_owner_dashboard.py` | +106/−5 | P6–P8, P10, P11 | section 7, the moved sections, through the reader; counts of the outcome, attribution and memory tables |
| B-9 | `tests/outcomes/test_leakage.py`, `tests/attribution/test_engine_and_leakage.py`, `tests/memory/test_patterns_and_leakage.py` | +27/−17, +19/−12, +25/−16 | P7 | each guard moved into a function over a scripts folder; the owner view is allowed under `tests/_owner_view_criterion.py` |
| B-10 | `tests/test_dashboard.py`, `tests/test_dashboard_{challengers, experiments, research, trading_loop}.py`, `tests/safety/test_m08_dashboard_exposure.py` | small | P6, P8, P10 | read moved fields from `build_full_payload`; assert their absence from the public page; sidebar guard accepts listed and normalised keys only |
| B-11 | `tests/safety/test_m08_owner_view.py` | +71 | P1, P6–P11 | reader v2 tests; section 7; a stopped read or write withholds only its own section |
| B-12 | `tests/safety/test_m08_part_b.py`, `tests/safety/test_m08_public_view.py`, `tests/_owner_view_criterion.py`, `tests/_public_view_helpers.py`, `tests/safety/fixtures/m08_dashboard_payload_public_view_v1.json` | new | P6–P12, P20, P21 | new tests and fixture (synthetic) |
| B-13 | `docs/quanonic/methodology/D20_BLINDNESS_STATUS.md` | new | P4 | blindness status |
| B-14 | `docs/quanonic/RESEARCH_PROGRESS.md` | +6/−8 | P18 | roadmap M09–M13 |
| B-15 | `docs/quanonic/dashboard/EXPOSURE_MANIFEST.md` | +72 (append) | P6–P11 | Part B section |
| B-16 | `docs/TECHNICAL_DEBT_REGISTER.md` | +75 (append) | — | Part B entry |
| B-17 | this mission's `CHECKPOINT.md`, `OWNER_QUESTIONS.md` (decision table, O-M08-12 to O-M08-14), `POST_MERGE_WATCH.md` (row 6, §5, P19), `CHANGE_MANIFEST.md`, `evidence/HARNESS_ACCEPTANCE.md`, `evidence/POLYGON_DIAGNOSIS.md` | — | — | mission records |
| B-18 | `scripts/build_owner_dashboard.py` (again), `tests/safety/test_m08_owner_view.py` (again) | small | B6 | records (a dict per company) render as one table; one test |
| B-19 | `evidence/DIAGNOSTICS_B2_B4_P20_B6_B8.md`; appends to `OWNER_QUESTIONS.md` (O-M08-12 decided, O-M08-13 update, O-M08-15), `evidence/HARNESS_ACCEPTANCE.md`, `evidence/POLYGON_DIAGNOSIS.md`, the register | — | after O-M08-12 (a) | diagnostic records |

# Part B — B9 review fixes (2026-12-06; working tree after commit B `f6b689b`; not committed)

| # | Path | Finding | Change |
|---|---|---|---|
| B-20 | `src/dashboard.py` | F1, F7, F9 | `public_daily_summary` and its use in `public_projection`; the unpublished review count; two `emptyRow` column counts |
| B-21 | `scripts/evaluate_signals.py` | F6 | rule v2 in the three `docs/signals.html` queries; the withheld note |
| B-22 | `src/safety/stage_output.py` | F4, F5 | filtered `sys.excepthook` and message exit; deferred write errors raised |
| B-23 | `scripts/build_owner_dashboard.py` | F2, F8 | `_PreCheckedConnection`; per-section handling of any collector failure; no bare heading |
| B-24 | `tests/_owner_view_criterion.py` | F3 | checks on the parsed source: import allowlist, opener and loader calls, apply keyword, by-path loads |
| B-25 | `tests/safety/test_m08_public_view.py`, `tests/safety/test_m08_part_b.py`, `tests/safety/test_m08_owner_view.py` | all | tests for each fix, including 12 planted P7 bypasses |
| B-26 | `00_MISSION_REPORT.md` (B11), `CHECKPOINT.md`, `COMMIT_RECORD.md`, this table, `docs/TECHNICAL_DEBT_REGISTER.md` and `docs/quanonic/dashboard/EXPOSURE_MANIFEST.md` (appended) | — | records |

