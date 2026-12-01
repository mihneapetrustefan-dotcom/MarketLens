# M03 — Commit record (Section 10.5)

> Local preservation commit only: **never pushed, not deployed.** Written BEFORE staging; §5–§7 were appended
> after the commit (this file is therefore the one file modified after the commit — the record of a commit
> cannot be inside it).

## 1. Plan

* New branch `quanonic-local-m01-m03` with `git switch -c` from the current HEAD (`fix-historical-retention` at
  `f224abc5689ae8b99680c19d16064ca80726d767`); the working tree carries over unchanged. Checked before: no branch
  of that name exists (`git branch --list`).
* Staging only with `git --literal-pathspecs add -- <explicit paths>` of the list below (batched by `xargs`, never
  `-A` / `.`). One `git commit`, no `--no-verify`, no push, no remote or upstream change, `core.autocrlf` untouched.

## 2. File list (420 files, 9,236,382 bytes)

Built from `git status --porcelain -uall`. Included: all mission work (code, tests, workflows), `docs/` and
`docs/quanonic/` (with the M01, M02 and M03 mission directories), `CLAUDE.md`, `README.md`, and the files of the
earlier documented missions already present in the M02 post-flight baseline (365 of the 366 pre-M03 hashes were
byte-identical to M02's post-flight). Sizes are at list time; `COMMIT_RECORD.md` and `postflight_hashes.txt` were
completed after it (their final hashes: the former in `postflight_hashes.txt`, the latter cannot record itself).

### `.github/` — 26 files, 127,450 bytes

| status | path | bytes |
|---|---|---|
| `_M` | `.github/workflows/archive_articles.yml` | 8,137 |
| `_M` | `.github/workflows/backfill_article_entities.yml` | 5,058 |
| `??` | `.github/workflows/bootstrap_db_publication.yml` | 3,035 |
| `_M` | `.github/workflows/build_event_studies.yml` | 3,506 |
| `_M` | `.github/workflows/build_research_observations.yml` | 4,050 |
| `_M` | `.github/workflows/cache_price_candles.yml` | 4,257 |
| `_M` | `.github/workflows/compute_features.yml` | 3,914 |
| `_M` | `.github/workflows/daily.yml` | 8,777 |
| `_M` | `.github/workflows/evaluate_portfolio_risk.yml` | 3,445 |
| `_M` | `.github/workflows/evaluate_signals.yml` | 3,552 |
| `_M` | `.github/workflows/fuse_events.yml` | 4,060 |
| `_M` | `.github/workflows/generate_signals.yml` | 4,840 |
| `_M` | `.github/workflows/migrate_db_to_release.yml` | 1,609 |
| `_M` | `.github/workflows/migrate_phase1.yml` | 1,995 |
| `_M` | `.github/workflows/monthly_backfill.yml` | 1,995 |
| `_M` | `.github/workflows/pipeline.yml` | 22,446 |
| `_M` | `.github/workflows/populate_events.yml` | 5,389 |
| `_M` | `.github/workflows/predict.yml` | 5,511 |
| `_M` | `.github/workflows/rebuild_dashboard.yml` | 2,340 |
| `_M` | `.github/workflows/reduce_db_size.yml` | 2,176 |
| `_M` | `.github/workflows/run_backtest.yml` | 4,626 |
| `_M` | `.github/workflows/run_paper_session.yml` | 7,333 |
| `_M` | `.github/workflows/run_trading_loop.yml` | 7,745 |
| `_M` | `.github/workflows/tests.yml` | 1,870 |
| `_M` | `.github/workflows/train_models.yml` | 4,147 |
| `_M` | `.github/workflows/verify_phases.yml` | 1,637 |

### `(repository root)` — 4 files, 58,870 bytes

| status | path | bytes |
|---|---|---|
| `??` | `CLAUDE.md` | 3,070 |
| `_M` | `README.md` | 32,272 |
| `_M` | `run_daily.py` | 19,956 |
| `_M` | `run_weekly_backfill.py` | 3,572 |

### `deploy/` — 1 files, 8,843 bytes

| status | path | bytes |
|---|---|---|
| `_M` | `deploy/windows/capture_task.ps1` | 8,843 |

### `docs/ (historical mission reports and the register)` — 58 files, 1,838,540 bytes

| status | path | bytes |
|---|---|---|
| `??` | `docs/CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md` | 42,307 |
| `??` | `docs/CLEAN_ROWS_FEATURE_ATTRITION_DIAGNOSTIC_2026_11_04.md` | 26,160 |
| `??` | `docs/CORPUS_V2_PROVENANCE_VERIFICATION_2026_11_04.md` | 25,420 |
| `??` | `docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md` | 15,310 |
| `??` | `docs/GH_LOGS_TOKEN_ENV_CHECK_2026_11_02.md` | 5,207 |
| `??` | `docs/GITHUB_ACTIONS_AUTHENTICATED_LOG_VERIFICATION_2026_11_02.md` | 18,941 |
| `??` | `docs/GITHUB_ACTIONS_LOGS_ACCESS_REPORT_2026_11_02.md` | 23,055 |
| `??` | `docs/GITHUB_ACTIONS_LOGS_ACCESS_VERIFICATION_2026_11_02.md` | 9,842 |
| `??` | `docs/HISTORICAL_RETENTION_BRANCH_ALIGNMENT_2026_11_01.md` | 12,811 |
| `??` | `docs/HISTORICAL_RETENTION_COMMIT_REPORT_2026_11_01.md` | 15,973 |
| `??` | `docs/HISTORICAL_RETENTION_POST_MERGE_VERIFICATION_2026_11_01.md` | 37,039 |
| `??` | `docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md` | 17,216 |
| `??` | `docs/HISTORICAL_RETENTION_PUSH_PR_REPORT_2026_11_01.md` | 20,599 |
| `??` | `docs/MARKETLENS_ARCHITECTURE_COMPLETENESS_AUDIT_2026_11_02.md` | 53,808 |
| `??` | `docs/PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md` | 25,639 |
| `??` | `docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` | 28,761 |
| `??` | `docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md` | 21,950 |
| `??` | `docs/POST_MERGE_NULLABLE_FIX_CI_REPORT_2026_10_31.md` | 24,658 |
| `??` | `docs/POST_RETENTION_REPAIR_PRODUCTION_VERIFICATION_2026_11_04.md` | 25,334 |
| `??` | `docs/POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md` | 38,475 |
| `??` | `docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md` | 24,488 |
| `??` | `docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md` | 27,898 |
| `??` | `docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md` | 24,662 |
| `??` | `docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md` | 12,768 |
| `??` | `docs/QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md` | 35,526 |
| `??` | `docs/QUANONIC_TD35_REVISED_IMPLEMENTATION_ROADMAP_2026_11_10.md` | 33,624 |
| `??` | `docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md` | 13,843 |
| `??` | `docs/QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md` | 29,706 |
| `??` | `docs/QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md` | 28,546 |
| `??` | `docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md` | 35,118 |
| `??` | `docs/QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md` | 22,039 |
| `??` | `docs/QUANONIC_TD35_STAGE2_INTEGRATED_PRE_ADOPTION_REVIEW_2026_11_11.md` | 42,732 |
| `??` | `docs/QUANONIC_TD35_STAGE2_MANIFEST_V2_IMPLEMENTATION_2026_11_11.md` | 42,407 |
| `??` | `docs/QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md` | 47,852 |
| `??` | `docs/QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md` | 27,739 |
| `??` | `docs/QUANONIC_TD35_TRANSACTION_AVAILABILITY_DESIGN_REVIEW_2026_11_10.md` | 22,638 |
| `??` | `docs/QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md` | 14,050 |
| `??` | `docs/QUANT_MODELS_FIRST_BASELINE_2026_11_10.md` | 22,873 |
| `??` | `docs/QUANT_MODELS_FIRST_BASELINE_2026_11_10_results.json` | 110,540 |
| `??` | `docs/QUANT_MODELS_TD29_TD30_REMEDIATION_2026_11_10.md` | 22,871 |
| `??` | `docs/QUANT_MODELS_TD35_PLATFORM_AVAILABILITY_AUDIT_2026_11_10.md` | 20,547 |
| `??` | `docs/TD20_HANDOFF_2026_11_10.md` | 12,220 |
| `??` | `docs/TD20_STAGE0_EVIDENCE_PRESERVATION_REPORT_2026_11_04.md` | 12,888 |
| `??` | `docs/TD20_T2_CANONICAL_EVENT_LINEAGE_SCHEMA_IMPLEMENTATION_2026_11_04.md` | 20,353 |
| `??` | `docs/TD20_T3_CANONICAL_EVENT_REFERENTIAL_INTEGRITY_AUDIT_2026_11_04.md` | 24,436 |
| `??` | `docs/TD20_T4_STABLE_CANONICAL_IDENTITY_RETENTION_IMPLEMENTATION_2026_11_04.md` | 24,825 |
| `??` | `docs/TD20_T5_ARCHIVE_AWARE_EVENT_SCANNING_IMPLEMENTATION_2026_11_09.md` | 26,002 |
| `??` | `docs/TD20_T6A_HISTORICAL_RECOVERY_ASSESSMENT_2026_11_09.md` | 25,075 |
| `??` | `docs/TD20_T6B_ISOLATED_HISTORICAL_RECOVERY_DATABASE_2026_11_09.md` | 39,593 |
| `??` | `docs/TD20_T7_RESEARCH_REBUILD_2026_11_09.md` | 46,869 |
| `??` | `docs/TD20_T8_INDEPENDENT_VERIFICATION_2026_11_09.md` | 48,935 |
| `??` | `docs/TD20_T9_REPRODUCIBLE_T7_ORCHESTRATION_2026_11_10.md` | 35,060 |
| `_M` | `docs/TECHNICAL_DEBT_REGISTER.md` | 269,067 |
| `??` | `docs/TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md` | 13,690 |
| `??` | `docs/TRAIN_MODELS_PERSISTENCE_COMMIT_REPORT_2026_10_31.md` | 12,981 |
| `??` | `docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md` | 25,828 |
| `??` | `docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md` | 23,748 |
| `??` | `docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md` | 25,998 |

### `docs/quanonic/` — 25 files, 317,381 bytes

| status | path | bytes |
|---|---|---|
| `??` | `docs/quanonic/ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md` | 10,067 |
| `??` | `docs/quanonic/CONFIGURATION_AND_INTEGRATIONS.md` | 7,119 |
| `??` | `docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md` | 35,179 |
| `??` | `docs/quanonic/DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md` | 15,626 |
| `??` | `docs/quanonic/DATA_PROVENANCE_AND_SOURCE_CATALOG.md` | 10,796 |
| `??` | `docs/quanonic/DEPLOYMENT_AND_RELEASE_GOVERNANCE.md` | 7,686 |
| `??` | `docs/quanonic/DEVELOPER_SETUP_AND_ENVIRONMENT.md` | 5,019 |
| `??` | `docs/quanonic/DOCUMENTATION_MISSION_REPORT_2026_11_17.md` | 14,297 |
| `??` | `docs/quanonic/EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md` | 7,657 |
| `??` | `docs/quanonic/GLOSSARY.md` | 6,524 |
| `??` | `docs/quanonic/LEGACY_DOCUMENTATION_MAP.md` | 25,931 |
| `??` | `docs/quanonic/MODELING_AND_EVALUATION.md` | 10,402 |
| `??` | `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | 15,302 |
| `??` | `docs/quanonic/POINT_IN_TIME_METHODOLOGY.md` | 15,879 |
| `??` | `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` | 15,349 |
| `??` | `docs/quanonic/PRODUCT_AND_SYSTEM_OVERVIEW.md` | 9,372 |
| `??` | `docs/quanonic/PROJECT_STATUS_AND_ROADMAP.md` | 6,716 |
| `??` | `docs/quanonic/QUANTITATIVE_RESEARCH_ARCHITECTURE.md` | 7,708 |
| `??` | `docs/quanonic/README.md` | 8,619 |
| `??` | `docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md` | 12,088 |
| `??` | `docs/quanonic/SIGNALS_OUTCOMES_AND_ATTRIBUTION.md` | 10,775 |
| `??` | `docs/quanonic/SUBSYSTEM_REFERENCE.md` | 21,318 |
| `??` | `docs/quanonic/SYSTEM_ARCHITECTURE.md` | 16,125 |
| `??` | `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | 12,570 |
| `??` | `docs/quanonic/TRACEABILITY_MATRIX.md` | 9,257 |

### `docs/quanonic/missions/M01_integrated_audit_2026_11_17/` — 22 files, 1,539,156 bytes

| status | path | bytes |
|---|---|---|
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/00_MISSION_REPORT.md` | 15,437 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/01_MASTER_BACKLOG.csv` | 341,782 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/01_MASTER_BACKLOG.md` | 466,149 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/02_CURRENT_STATE_MATRIX.md` | 7,743 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/03_ROOT_CAUSES_AND_DEPENDENCIES.md` | 15,225 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/04_OWNER_DECISION_REGISTER.md` | 16,088 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/05_ACCEPTANCE_CRITERIA_PROPOSAL.md` | 11,894 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/06_REMEDIATION_BLUEPRINT.md` | 30,152 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/07_VERIFICATION_CONSTRAINTS.md` | 8,381 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/CHECKPOINT.md` | 6,260 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/baseline_hashes.txt` | 24,784 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/postflight_hashes.txt` | 24,784 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_A_L.md` | 53,473 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_B_C.md` | 59,583 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_DOCS.md` | 59,613 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_D_E.md` | 54,251 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_F_G.md` | 55,137 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_H_I.md` | 59,149 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_J1.md` | 53,786 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_J2.md` | 61,238 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_K_M.md` | 69,048 |
| `??` | `docs/quanonic/missions/M01_integrated_audit_2026_11_17/raw_findings/SWEEP_N_T.md` | 45,199 |

### `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/` — 8 files, 145,320 bytes

| status | path | bytes |
|---|---|---|
| `??` | `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md` | 17,207 |
| `??` | `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/CHANGE_MANIFEST.md` | 18,503 |
| `??` | `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/CHECKPOINT.md` | 10,747 |
| `??` | `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/CLOSURE_MATRIX.md` | 15,013 |
| `??` | `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/OWNER_DECISIONS_TOUCHED.md` | 9,558 |
| `??` | `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/STATIC_CHECKS.md` | 4,978 |
| `??` | `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/baseline_hashes.txt` | 28,099 |
| `??` | `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/postflight_hashes.txt` | 41,215 |

### `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/` — 11 files, 156,005 bytes

| status | path | bytes |
|---|---|---|
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md` | 12,254 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/CHANGE_MANIFEST.md` | 17,236 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/CHECKPOINT.md` | 5,033 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/CLOSURE_MATRIX.md` | 17,896 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/COMMIT_RECORD.md` | 0 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/OWNER_DECISIONS_TOUCHED.md` | 7,199 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/REGRESSION_REPORT.md` | 23,028 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/STATIC_CHECKS.md` | 18,539 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/VERSIONING_DECISIONS.md` | 13,605 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/baseline_hashes.txt` | 41,215 |
| `??` | `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/postflight_hashes.txt` | 0 |

### `scripts/` — 69 files, 1,390,488 bytes

| status | path | bytes |
|---|---|---|
| `_M` | `scripts/adaptive_allocation.py` | 13,784 |
| `_M` | `scripts/adaptive_event_reassessment.py` | 25,162 |
| `_M` | `scripts/adaptive_market_data.py` | 14,591 |
| `_M` | `scripts/adaptive_thesis.py` | 12,109 |
| `_M` | `scripts/adaptive_universe.py` | 9,191 |
| `_M` | `scripts/archive_old_articles.py` | 18,876 |
| `_M` | `scripts/attribute_errors.py` | 9,740 |
| `_M` | `scripts/audit_historical_corpus.py` | 11,045 |
| `_M` | `scripts/audit_intraday_data.py` | 12,636 |
| `??` | `scripts/audit_protected_ledger.py` | 3,464 |
| `_M` | `scripts/audit_research_integrity.py` | 45,809 |
| `??` | `scripts/audit_t7_research_database.py` | 102,215 |
| `_M` | `scripts/audit_trading_readiness.py` | 19,219 |
| `_M` | `scripts/backfill_article_entities.py` | 9,371 |
| `_M` | `scripts/build_dashboard.py` | 3,041 |
| `_M` | `scripts/build_event_studies.py` | 14,137 |
| `_M` | `scripts/build_memory.py` | 11,560 |
| `??` | `scripts/build_pit_labels.py` | 7,648 |
| `_M` | `scripts/build_research_observations.py` | 21,709 |
| `??` | `scripts/build_td29_td30_research_database.py` | 3,497 |
| `_M` | `scripts/cache_price_candles.py` | 36,884 |
| `_M` | `scripts/capture_report.py` | 10,493 |
| `_M` | `scripts/capture_status.py` | 18,499 |
| `_M` | `scripts/capture_supervisor.py` | 12,324 |
| `_M` | `scripts/check_d20_readiness.py` | 6,724 |
| `_M` | `scripts/check_gateway_account.py` | 4,340 |
| `_M` | `scripts/compute_features.py` | 32,384 |
| `??` | `scripts/data_health_report.py` | 26,642 |
| `??` | `scripts/db_publication.py` | 7,317 |
| `_M` | `scripts/evaluate_portfolio_risk.py` | 13,618 |
| `_M` | `scripts/evaluate_signals.py` | 17,812 |
| `_M` | `scripts/freeze_research_handoff.py` | 14,797 |
| `_M` | `scripts/fuse_events.py` | 31,457 |
| `_M` | `scripts/generate_signals.py` | 15,856 |
| `_M` | `scripts/measure_outcomes.py` | 9,959 |
| `_M` | `scripts/migrate_news_to_canonical.py` | 24,074 |
| `_M` | `scripts/migrate_registries_to_canonical.py` | 5,135 |
| `??` | `scripts/migrate_unique_indexes.py` | 2,628 |
| `_M` | `scripts/populate_events.py` | 35,950 |
| `_M` | `scripts/predict.py` | 9,091 |
| `_M` | `scripts/promote_model.py` | 7,064 |
| `??` | `scripts/rebuild_t7_research_database.py` | 56,800 |
| `_M` | `scripts/recover_historical_corpus.py` | 42,437 |
| `_M` | `scripts/reduce_database_size.py` | 11,304 |
| `_M` | `scripts/research_edge_diagnostic.py` | 11,245 |
| `_M` | `scripts/research_f6b.py` | 50,971 |
| `_M` | `scripts/research_f6c.py` | 59,515 |
| `_M` | `scripts/research_f6d.py` | 54,471 |
| `_M` | `scripts/research_model_quality.py` | 14,795 |
| `_M` | `scripts/research_multi_horizon.py` | 17,793 |
| `_M` | `scripts/run_backtest.py` | 15,727 |
| `_M` | `scripts/run_capture.py` | 11,370 |
| `_M` | `scripts/run_challenger.py` | 16,864 |
| `_M` | `scripts/run_execution.py` | 35,958 |
| `_M` | `scripts/run_experiment.py` | 17,832 |
| `??` | `scripts/run_first_baseline.py` | 6,024 |
| `_M` | `scripts/run_ibkr.py` | 36,469 |
| `_M` | `scripts/run_market_data.py` | 11,013 |
| `_M` | `scripts/run_operations.py` | 35,800 |
| `_M` | `scripts/run_paper_session.py` | 20,749 |
| `??` | `scripts/run_pit_baseline.py` | 21,173 |
| `_M` | `scripts/run_research.py` | 16,196 |
| `_M` | `scripts/run_session.py` | 9,832 |
| `_M` | `scripts/run_trading_loop.py` | 22,379 |
| `??` | `scripts/run_v4_baseline.py` | 7,534 |
| `_M` | `scripts/signal_horizon_status.py` | 14,542 |
| `_M` | `scripts/train_models.py` | 38,081 |
| `_M` | `scripts/validate_market_data_billing.py` | 19,570 |
| `??` | `scripts/verify_td29_td30_research_database.py` | 2,192 |

### `src/` — 113 files, 2,038,069 bytes

| status | path | bytes |
|---|---|---|
| `_M` | `src/alpha_vantage_news_collector.py` | 6,852 |
| `_M` | `src/attribution/pipeline.py` | 33,479 |
| `_M` | `src/autoresearch/audit.py` | 4,893 |
| `_M` | `src/autoresearch/governance.py` | 17,014 |
| `_M` | `src/backtest/calendar.py` | 12,910 |
| `_M` | `src/backtest/engine.py` | 33,311 |
| `_M` | `src/capture/runner.py` | 46,767 |
| `_M` | `src/capture/stack.py` | 2,278 |
| `_M` | `src/challengers/workflow.py` | 22,012 |
| `_M` | `src/data_access/article_archive.py` | 14,920 |
| `??` | `src/data_access/canonical_identity_schema.py` | 16,273 |
| `??` | `src/data_access/connection.py` | 4,088 |
| `_M` | `src/data_access/entity_repository.py` | 13,203 |
| `_M` | `src/data_access/event_repository.py` | 23,618 |
| `_M` | `src/data_access/execution_repository.py` | 34,872 |
| `??` | `src/data_access/execution_safety_schema.py` | 3,396 |
| `_M` | `src/data_access/fusion_schema.py` | 7,030 |
| `??` | `src/data_access/governance_history.py` | 2,861 |
| `_M` | `src/data_access/outcome_schema.py` | 12,085 |
| `_M` | `src/data_access/paper_repository.py` | 39,053 |
| `??` | `src/data_access/pipeline_consumption_schema.py` | 3,095 |
| `??` | `src/data_access/pipeline_runs_schema.py` | 4,235 |
| `??` | `src/data_access/pit_schema.py` | 8,788 |
| `_M` | `src/data_access/portfolio_repository.py` | 22,315 |
| `_M` | `src/data_access/price_cache_schema.py` | 7,058 |
| `_M` | `src/data_access/signal_repository.py` | 20,625 |
| `??` | `src/data_access/table_owners.py` | 19,933 |
| `??` | `src/data_access/unique_index_migrations.py` | 6,127 |
| `??` | `src/data_access/walk_forward_schema.py` | 6,990 |
| `_M` | `src/domain/attribution_models.py` | 14,671 |
| `_M` | `src/domain/backtest_models.py` | 32,032 |
| `_M` | `src/domain/memory_models.py` | 24,815 |
| `_M` | `src/domain/news_models.py` | 9,762 |
| `_M` | `src/domain/outcome_models.py` | 23,774 |
| `_M` | `src/domain/paper_models.py` | 32,596 |
| `_M` | `src/domain/portfolio_models.py` | 37,821 |
| `_M` | `src/duplicate_detector.py` | 21,351 |
| `??` | `src/entities/link_provenance.py` | 5,874 |
| `_M` | `src/entities/resolver.py` | 17,483 |
| `??` | `src/events/content_hash.py` | 8,880 |
| `_M` | `src/events/extractor.py` | 23,124 |
| `??` | `src/events/identity.py` | 23,129 |
| `_M` | `src/events/retention.py` | 27,377 |
| `_M` | `src/execution/adapters/ibkr/config.py` | 11,504 |
| `_M` | `src/execution/adapters/ibkr/gateway.py` | 51,209 |
| `_M` | `src/execution/adapters/ibkr/mapper.py` | 20,327 |
| `_M` | `src/execution/adapters/ibkr/mock_transport.py` | 23,643 |
| `??` | `src/execution/adapters/ibkr/pacing.py` | 4,248 |
| `??` | `src/execution/adapters/ibkr/paper_verification.py` | 4,871 |
| `_M` | `src/execution/adapters/ibkr/transport.py` | 22,151 |
| `_M` | `src/execution/adapters/submission_guard.py` | 7,134 |
| `??` | `src/execution/approval_binding.py` | 12,797 |
| `_M` | `src/execution/intake.py` | 15,777 |
| `??` | `src/execution/loss_limit.py` | 14,305 |
| `_M` | `src/execution/orchestrator.py` | 44,159 |
| `??` | `src/execution/order_guards.py` | 5,516 |
| `_M` | `src/execution/reconciliation.py` | 20,417 |
| `??` | `src/execution/safety_factory.py` | 5,585 |
| `_M` | `src/execution/service.py` | 20,984 |
| `_M` | `src/execution/validation.py` | 15,831 |
| `_M` | `src/finnhub_news_collector.py` | 6,872 |
| `_M` | `src/fusion/blocking.py` | 7,251 |
| `_M` | `src/fusion/corroboration.py` | 15,954 |
| `_M` | `src/fusion/engine.py` | 21,907 |
| `??` | `src/fusion/resolutions.py` | 7,844 |
| `??` | `src/impact/pit_study.py` | 31,776 |
| `_M` | `src/impact/polygon_connector.py` | 13,409 |
| `??` | `src/impact/session_labels.py` | 9,443 |
| `_M` | `src/marketdata/calendar.py` | 7,766 |
| `??` | `src/marketdata/candle_availability.py` | 6,435 |
| `??` | `src/marketdata/price_basis.py` | 9,717 |
| `_M` | `src/memory/experience.py` | 25,372 |
| `??` | `src/modeling/dataset.py` | 13,438 |
| `_M` | `src/modeling/engine.py` | 24,204 |
| `??` | `src/modeling/evaluation.py` | 15,584 |
| `??` | `src/modeling/first_baseline.py` | 43,362 |
| `_M` | `src/modeling/inference.py` | 23,103 |
| `??` | `src/modeling/v4_baseline.py` | 18,648 |
| `??` | `src/modeling/v4_feature_audit.py` | 12,801 |
| `??` | `src/modeling/walk_forward.py` | 36,047 |
| `_M` | `src/models.py` | 3,751 |
| `??` | `src/news/fetch_outcomes.py` | 4,887 |
| `_M` | `src/news_cleaner.py` | 11,310 |
| `_M` | `src/news_database.py` | 19,042 |
| `_M` | `src/outcomes/measurement.py` | 19,497 |
| `??` | `src/outcomes/measurement_v2.py` | 24,622 |
| `_M` | `src/outcomes/pipeline.py` | 35,517 |
| `_M` | `src/paper/session.py` | 35,781 |
| `??` | `src/pipeline/__init__.py` | 0 |
| `??` | `src/pipeline/db_publication.py` | 46,552 |
| `??` | `src/pipeline/fusion_input_gate.py` | 25,718 |
| `??` | `src/pipeline/run_ledger.py` | 30,064 |
| `_M` | `src/pipeline_core.py` | 2,003 |
| `_M` | `src/portfolio/risk_engine.py` | 34,051 |
| `_M` | `src/portfolio/service.py` | 21,607 |
| `_M` | `src/portfolio/sizing.py` | 13,486 |
| `_M` | `src/portfolio/valuation.py` | 15,368 |
| `_M` | `src/research/protected_ledger.py` | 6,472 |
| `??` | `src/research/revisions.py` | 9,741 |
| `??` | `src/research/td29_td30_remediation.py` | 30,455 |
| `??` | `src/research/td29_td30_verifier.py` | 29,441 |
| `_M` | `src/rss_collector.py` | 10,897 |
| `??` | `src/safety/__init__.py` | 210 |
| `??` | `src/safety/protected_paths.py` | 12,131 |
| `_M` | `src/signals/engine.py` | 12,738 |
| `_M` | `src/signals/strategy.py` | 21,164 |
| `_M` | `src/signals/validator.py` | 11,561 |
| `_M` | `src/source_credibility.py` | 9,291 |
| `_M` | `src/trading/accounts.py` | 14,567 |
| `_M` | `src/trading/loop.py` | 80,307 |
| `_M` | `src/trading/outcomes.py` | 18,083 |
| `??` | `src/trading/scenarios.py` | 11,919 |
| `_M` | `src/trading/stack.py` | 11,675 |

### `tests/` — 83 files, 1,616,260 bytes

| status | path | bytes |
|---|---|---|
| `_M` | `tests/__init__.py` | 672 |
| `_M` | `tests/adaptive/test_corpus_recovery.py` | 33,020 |
| `_M` | `tests/adaptive/test_dynamic_universe.py` | 31,879 |
| `_M` | `tests/adaptive/test_event_boundary.py` | 25,393 |
| `_M` | `tests/adaptive/test_f6b_frozen_experiment.py` | 35,538 |
| `_M` | `tests/adaptive/test_f6c_calibration.py` | 40,575 |
| `_M` | `tests/adaptive/test_f6d_feature_information.py` | 37,949 |
| `_M` | `tests/adaptive/test_freshness_and_legacy.py` | 16,086 |
| `_M` | `tests/adaptive/test_market_data_boundary.py` | 19,811 |
| `_M` | `tests/adaptive/test_recovery_boundary.py` | 19,674 |
| `_M` | `tests/adaptive/test_research_discipline.py` | 16,824 |
| `_M` | `tests/adaptive/test_research_snapshot_integrity.py` | 29,104 |
| `_M` | `tests/adaptive/test_sample_adequacy.py` | 10,249 |
| `_M` | `tests/adaptive/test_signal_boundary.py` | 21,367 |
| `_M` | `tests/adaptive/test_thesis_boundary.py` | 16,243 |
| `_M` | `tests/attribution/test_engine_and_leakage.py` | 29,620 |
| `??` | `tests/data_access/test_canonical_identity_schema.py` | 30,015 |
| `??` | `tests/data_access/test_event_hydration_order.py` | 5,117 |
| `??` | `tests/events/test_canonical_identity_t4.py` | 35,775 |
| `??` | `tests/events/test_collection_timestamp_td36.py` | 13,669 |
| `??` | `tests/events/test_td35_stage1_timestamp_preservation.py` | 18,692 |
| `_M` | `tests/execution/test_phase17_intake.py` | 11,218 |
| `??` | `tests/impact/pit_fixture.py` | 7,030 |
| `??` | `tests/impact/test_pit_study.py` | 16,287 |
| `??` | `tests/impact/test_session_labels.py` | 9,799 |
| `??` | `tests/marketdata/test_candle_availability.py` | 6,805 |
| `??` | `tests/marketdata/test_price_basis.py` | 9,441 |
| `_M` | `tests/memory/test_patterns_and_leakage.py` | 36,958 |
| `??` | `tests/modeling/test_first_baseline.py` | 28,097 |
| `??` | `tests/modeling/test_v4_baseline.py` | 23,449 |
| `??` | `tests/modeling/test_walk_forward.py` | 21,423 |
| `_M` | `tests/outcomes/test_leakage.py` | 18,337 |
| `??` | `tests/outcomes/test_measurement_correctness.py` | 9,196 |
| `??` | `tests/outcomes/test_outcome_method_v2.py` | 27,022 |
| `_M` | `tests/outcomes/test_pipeline.py` | 27,282 |
| `_M` | `tests/portfolio/test_sizing.py` | 11,310 |
| `??` | `tests/research/synthetic_ledger.py` | 2,024 |
| `??` | `tests/research/test_canonical_reference_integrity.py` | 25,788 |
| `_M` | `tests/research/test_protected_ledger.py` | 9,419 |
| `_M` | `tests/research/test_research_integrity_25_9d.py` | 31,065 |
| `??` | `tests/research/test_t7_rebuild_orchestration.py` | 35,499 |
| `??` | `tests/research/test_t7_research_rebuild.py` | 26,224 |
| `??` | `tests/research/test_t8_independent_verification.py` | 28,511 |
| `??` | `tests/research/test_td29_td30_remediation.py` | 20,457 |
| `??` | `tests/safety/__init__.py` | 0 |
| `??` | `tests/safety/test_data_health_report.py` | 14,566 |
| `??` | `tests/safety/test_execution_perimeter.py` | 39,055 |
| `??` | `tests/safety/test_loss_limit.py` | 9,384 |
| `??` | `tests/safety/test_m03_data_correctness.py` | 52,498 |
| `??` | `tests/safety/test_m03_regression_fixes.py` | 6,242 |
| `??` | `tests/safety/test_m03_writers.py` | 50,411 |
| `??` | `tests/safety/test_portfolio_and_capture.py` | 18,196 |
| `??` | `tests/safety/test_protected_paths.py` | 16,353 |
| `??` | `tests/safety/test_stage_scripts_db.py` | 12,894 |
| `??` | `tests/safety/test_table_owners.py` | 7,692 |
| `??` | `tests/safety/test_workflow_safety.py` | 6,354 |
| `??` | `tests/scripts/test_archive_aware_scanning.py` | 26,143 |
| `??` | `tests/scripts/test_archive_durability.py` | 12,596 |
| `_M` | `tests/scripts/test_build_event_studies.py` | 7,822 |
| `??` | `tests/scripts/test_build_pit_labels.py` | 9,760 |
| `_M` | `tests/scripts/test_cache_price_candles.py` | 12,339 |
| `_M` | `tests/scripts/test_compute_features.py` | 11,288 |
| `_M` | `tests/scripts/test_compute_features_archive.py` | 19,523 |
| `_M` | `tests/scripts/test_event_retention.py` | 43,351 |
| `??` | `tests/scripts/test_feature_point_in_time.py` | 8,974 |
| `_M` | `tests/scripts/test_fuse_events.py` | 7,015 |
| `??` | `tests/scripts/test_pipeline_fail_closed.py` | 6,908 |
| `??` | `tests/scripts/test_publication_hardening.py` | 11,345 |
| `??` | `tests/scripts/test_run_execution_risk_verdict.py` | 3,946 |
| `??` | `tests/scripts/test_run_pit_baseline.py` | 12,341 |
| `??` | `tests/scripts/test_td35_b4_b5_remediation.py` | 24,311 |
| `??` | `tests/scripts/test_td35_manifest_v2.py` | 31,819 |
| `??` | `tests/scripts/test_td35_scope_b_publication.py` | 43,318 |
| `??` | `tests/scripts/test_td35_scope_c_fusion_gate.py` | 28,292 |
| `??` | `tests/scripts/test_td35_stage2_run_ledger.py` | 29,961 |
| `_M` | `tests/scripts/test_train_models.py` | 20,374 |
| `??` | `tests/scripts/test_train_walk_forward.py` | 19,542 |
| `??` | `tests/scripts/test_training_label_purge.py` | 4,919 |
| `??` | `tests/signals/test_signal_output_consistency.py` | 16,269 |
| `??` | `tests/signals/test_supersession_order.py` | 3,472 |
| `_M` | `tests/test_news_database.py` | 10,054 |
| `_M` | `tests/trading/helpers.py` | 4,282 |
| `_M` | `tests/trading/test_fail_safe_and_boundary.py` | 22,738 |

### Excluded

| status | path | reason |
|---|---|---|
| `??` | `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md` | V4 protected result (SECURITY_GOVERNANCE table) - not opened, not staged |
| `??` | `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json` | V4 protected result (SECURITY_GOVERNANCE table) - not opened, not staged |
| `??` | `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json` | V4 protected result (SECURITY_GOVERNANCE table) - not opened, not staged |
| `??` | `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` | docs/recovery/ |
| `??` | `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json` | docs/recovery/ |

Not in `git status` at all (ignored or clean): `data/` (incl. both protected databases, `data/capture/`,
`data/archives/`), `research/` (incl. `protected_tests/`), `.venv/`, every `*.db` / `*.sqlite*`, logs. No
listed file is over 5 MB (largest: `docs/quanonic/missions/M01_integrated_audit_2026_11_17/01_MASTER_BACKLOG.md`,
466,149 B). No `.env*`, `*.jsonl` or capture/log file is listed. The three `docs/QUANT_MODELS_V4_*` files are
excluded on the conservative reading of Section 3.1 (they are named under the protected V4 result in
`docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md`); they were not scanned or staged and are not in
`postflight_hashes.txt`; the 10.4 byte-identity check hashed them once (unchanged), as the pre-flight had (see
`00_MISSION_REPORT.md` §2).

## 3. Pre-stage checks

* **Secrets** (private keys, AWS/GitHub/Slack/`sk-` tokens, bearer tokens, literal key/token/password
  assignments and `.env`-style lines other than placeholders) over all 420 listed files: **none**.
* **IBKR account-identifier pattern**: only the documented synthetic placeholders — `src/execution/adapters/ibkr/config.py` (1), `src/execution/adapters/ibkr/mock_transport.py` (1), `tests/safety/test_execution_perimeter.py` (5); nothing else (values never printed).
* The two TRACKED historical reports that contain account identifiers (M02 finding) are unchanged, so they are
  not in `git status` and are **not staged**.
* **Static checks** (10.1): ALL PASS (`STATIC_CHECKS.md`). **Final regression** (10.2): no (a) regression
  (`REGRESSION_REPORT.md` §4). **Independent review** (10.3): 17 findings dispositioned (`00_MISSION_REPORT.md` §8).

**Post-flight (10.4), 2026-11-30, before any staging:**

| Check | Result |
|---|---|
| HEAD / branch | `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention` — unchanged |
| Branch tips | `backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7 — unchanged |
| Stash / staged | 0 / 0 |
| Baseline files not in the manifest | all byte-identical (366 baseline files present; every changed one is described in `CHANGE_MANIFEST.md`) |
| M01 / M02 deliverables | 30 files, all byte-identical to the baseline |
| Register | `docs/TECHNICAL_DEBT_REGISTER.md`: original 266,026-byte prefix byte-identical (SHA-256 `21cb00d2…`), one entry appended |
| Protected metadata (size, mtime only) | `data/marketlens.db` 195,997,696 B 2026-09-11T08:21:56Z; `data/marketlens_corpus_v2.db` 205,807,616 B 2026-10-04T16:55:40Z; `research/protected_tests/ledger.jsonl` 633 B 2026-09-14T09:08:36Z; `docs/recovery/` 1,124,132 B and 5,307 B — unchanged |
| Snapshots | `pre_M02_2026_11_18` 241/241 OK; `pre_M03_2026_11_20` 366/366 OK |
| Disposable copies | `_m03_verify` absent (every copy deleted after its run) |
| Temporary helpers | deleted after `postflight_hashes.txt` was written (the last helper output), before staging |


## 5. Staging and line endings (2026-11-30)

* `git switch -c quanonic-local-m01-m03` from `f224abc` (the branch did not exist; working tree carried over).
* `git --literal-pathspecs add -- <paths>` over the 420 listed paths (via `xargs`); the staged set was compared with
  the list: **identical, 420 entries** (191 tracked files modified, 229 new). Git printed only its usual `core.autocrlf`
  notices ("LF will be replaced by CRLF the next time Git touches it"); `core.autocrlf` was not changed.
* `git diff --cached --numstat`, each tracked file compared with its HEAD line count: **no file with whole-file
  churn** (none deletes ≥ 80 % of its HEAD lines). The highest ratios are genuine content changes made by earlier
  missions, confirmed by identical counts under `--ignore-cr-at-eol`:

  | File | added / deleted (plain) | added / deleted (`--ignore-cr-at-eol`) | HEAD lines |
  |---|---|---|---|
  | `.github/workflows/migrate_db_to_release.yml` | 23 / 71 | 23 / 71 | 89 |
  | `tests/trading/helpers.py` | 7 / 147 | 7 / 147 | 236 |

  Staged total: 420 files, 100,342 insertions, 1,940 deletions. No line-ending restoration was needed.
* No active git hook (`.git/hooks` holds samples only); no `--no-verify`.

## 6. Commit

| Field | Value |
|---|---|
| Commit | `3ef3be88acdf1a4ea6b285e2d9b24bfbe19068f5` |
| Parent | `f224abc5689ae8b99680c19d16064ca80726d767` (`fix-historical-retention`) |
| Branch | `quanonic-local-m01-m03` (local only) |
| Subject | `Quanonic local preservation: M01 audit, M02 safety perimeter, M03 writers and data correctness (not deployed)` |
| Body | the three mission directories; "Local only, not pushed, not deployed."; Co-Authored-By trailer |
| Files | 420 |

## 7. Post-commit checks (read-only, 2026-11-30)

| Check | Result |
|---|---|
| Commit and parent | `3ef3be8` → parent `f224abc` |
| Other branches | `backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7 — **unchanged** |
| Upstream of the new branch | **none** (`@{u}` unresolved); remote configuration unchanged; nothing pushed or fetched |
| `git status --porcelain -uall` | only the 5 intentionally excluded files (3 `docs/QUANT_MODELS_V4_*`, 2 `docs/recovery/*.json`) — then this file, once §5–§7 were appended |
| Stash | 0 |
| Protected metadata (size, mtime only) | unchanged: `data/marketlens.db` 195,997,696 B 2026-09-11T08:21:56Z; `data/marketlens_corpus_v2.db` 205,807,616 B 2026-10-04T16:55:40Z; `research/protected_tests/ledger.jsonl` 633 B 2026-09-14T09:08:36Z; `docs/recovery/` 1,124,132 B, 5,307 B |

**After this commit this file is the only modified tracked file** (it records the commit, so it cannot be inside
it). `CHANGE_MANIFEST.md`'s rows for `COMMIT_RECORD.md` and `postflight_hashes.txt` show their state when the
manifest was generated; the committed `postflight_hashes.txt` holds the final pre-commit hash of every other listed
file. Nothing was pushed, merged or deployed.
