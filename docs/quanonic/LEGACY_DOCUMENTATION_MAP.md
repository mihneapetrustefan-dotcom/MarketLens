# Legacy documentation map

> Inventory of every file under `docs/` outside this suite (150 files, generated from the filesystem
> and git on 2026-11-17). **No legacy document was deleted, moved or edited.** The new suite
> summarises and cross-references; the original reports remain the evidence and must be cited, not
> replaced.

## How to read the statuses

| Status | Meaning |
|---|---|
| **Canonical and current** | Describes the current state; still authoritative for its scope |
| **Historical but important** | Accurate record of its date; later work may extend it; still cited |
| **Superseded** | A plan or design overtaken by a later implementation/review document (named below) |
| **Partially outdated** | Phase 17-era snapshot (2026-09) whose structure is still useful but whose facts predate later phases |
| **Still unresolved** | Records an open problem or decision |
| **Generated** | Rebuilt by the pipeline (`docs/index.html`, `docs/signals.html`) |

**Git state matters:** 62 reports exist **only locally (untracked)** and are not on GitHub; the
technical debt register is modified locally. Losing the working tree would lose them.

## Key reading order for current knowledge

1. [`TECHNICAL_DEBT_REGISTER.md`](../TECHNICAL_DEBT_REGISTER.md) — append-only log (latest entries from 2026-11-10 onward).
2. [`QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md`](../QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md) — current methodology (local).
3. [`QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md`](../QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md) — whole-system audit and ten fixes.
4. [`QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md`](../QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md) — publication protocol and B-1…B-6.
5. [`QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md`](../QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md) — D1–D10.
6. [`D20_PROTECTED_TEST_RUNBOOK.md`](../D20_PROTECTED_TEST_RUNBOOK.md) — protected test procedure (do not execute without the owner).
7. TD-20 series `TD20_*` — identity and historical recovery programme (T1–T9).

## Supersession notes

| Superseded document | Superseded by |
|---|---|
| `QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md`, `QUANONIC_TD35_REVISED_IMPLEMENTATION_ROADMAP_2026_11_10.md`, `QUANONIC_TD35_TRANSACTION_AVAILABILITY_DESIGN_REVIEW_2026_11_10.md`, `QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md` | the Stage 2 implementation reports (Core, Scope B, Scope C, manifest v2, B-4/B-5) and the final adoption readiness review |
| `HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md` | the commit, PR, merge and production-verification reports of the same series |
| `TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md` | `TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md`, `TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md` |
| `GH_LOGS_TOKEN_ENV_CHECK_2026_11_02.md`, `GITHUB_ACTIONS_LOGS_ACCESS_REPORT_2026_11_02.md`, `GITHUB_ACTIONS_LOGS_ACCESS_VERIFICATION_2026_11_02.md` | `GITHUB_ACTIONS_AUTHENTICATED_LOG_VERIFICATION_2026_11_02.md` (TD-24 resolved) |

## Known contradictions between legacy documents and current code

| Document | Statement | Current code |
|---|---|---|
| `MASTER_ARCHITECTURE.md`, `DATA_LINEAGE_MAP.md` (Phase 17) | pipeline/table landscape as of 2026-09 | later phases added TD-20 lineage, TD-35 run ledger, PIT tables, walk-forward tables, adaptive tables (see the schema catalog) |
| `README.md` (repository root, Romanian) | describes setup and phases up to 17 | does not describe Phases 18–25.9 or the Quanonic missions |
| `daily.yml` vs `archive_articles.yml`; `migrate_phase1.yml` vs `monthly_backfill.yml` | distinct filenames | identical display names; `monthly_backfill.yml` is byte-identical to `migrate_phase1.yml` |
| Phase 25 / execution reports | describe IBKR paper readiness | capture shows 0 qualifying real-time sessions; paper-account guard gap remains (decision B-GUARD) |
| Handover summaries ("27 workflows") | 27 workflow files | 26 committed + 1 untracked (`bootstrap_db_publication.yml`) |

## Inventory
| Category | Files |
|---|---|
| Architecture and audits (Phase 17) | 10 |
| Architecture and audits (current) | 1 |
| Data, provenance and recovery | 7 |
| Execution, trading and capture | 28 |
| Generated pages / evidence | 3 |
| Historical phase reports | 15 |
| Pipeline and CI | 17 |
| Quantitative research / modeling | 38 |
| TD-20 | 13 |
| TD-29/TD-30 | 2 |
| TD-35/TD-36 | 15 |
| Technical debt | 1 |

| Status | Files |
|---|---|
| Canonical and current | 6 |
| Generated (rebuilt by pipeline) | 2 |
| Historical but important | 115 |
| Partially outdated | 13 |
| Still unresolved | 5 |
| Superseded | 9 |

| Git state | Files |
|---|---|
| **local only (untracked)** | 62 |
| tracked | 87 |
| tracked, modified locally | 1 |

### Architecture and audits (Phase 17)

| Document | Status | Git |
|---|---|---|
| [`API_AUDIT.md`](../API_AUDIT.md) | Partially outdated | tracked |
| [`COMPLETE_SYSTEM_AUDIT.md`](../COMPLETE_SYSTEM_AUDIT.md) | Partially outdated | tracked |
| [`DATABASE_AUDIT.md`](../DATABASE_AUDIT.md) | Partially outdated | tracked |
| [`DATA_LINEAGE_MAP.md`](../DATA_LINEAGE_MAP.md) | Partially outdated | tracked |
| [`MARKETLENS_ARCHITECTURE_COMPLETENESS_AUDIT_2026_11_02.md`](../MARKETLENS_ARCHITECTURE_COMPLETENESS_AUDIT_2026_11_02.md) | Partially outdated | **local only (untracked)** |
| [`MASTER_ARCHITECTURE.md`](../MASTER_ARCHITECTURE.md) | Partially outdated | tracked |
| [`PHASE_17_5_REAUDIT.md`](../PHASE_17_5_REAUDIT.md) | Partially outdated | tracked |
| [`PRODUCTION_READINESS.md`](../PRODUCTION_READINESS.md) | Partially outdated | tracked |
| [`SECURITY_AUDIT.md`](../SECURITY_AUDIT.md) | Partially outdated | tracked |
| [`TEST_COVERAGE_AUDIT.md`](../TEST_COVERAGE_AUDIT.md) | Partially outdated | tracked |

### Architecture and audits (current)

| Document | Status | Git |
|---|---|---|
| [`QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md`](../QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md) | Canonical and current | **local only (untracked)** |

### Data, provenance and recovery

| Document | Status | Git |
|---|---|---|
| [`CORPUS_V2_PROVENANCE_VERIFICATION_2026_11_04.md`](../CORPUS_V2_PROVENANCE_VERIFICATION_2026_11_04.md) | Historical but important | **local only (untracked)** |
| [`DB_LATEST_BACKUP_REPORT_2026_10_31.md`](../DB_LATEST_BACKUP_REPORT_2026_10_31.md) | Historical but important | **local only (untracked)** |
| [`HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md`](../HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md) | Historical but important | tracked |
| [`HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md`](../HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md) | Historical but important | tracked |
| [`PHASE_25_9I_F7_ARCHITECTURE.md`](../PHASE_25_9I_F7_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_F7_REPORT.md`](../PHASE_25_9I_F7_REPORT.md) | Historical but important | tracked |
| [`POST_RETENTION_REPAIR_PRODUCTION_VERIFICATION_2026_11_04.md`](../POST_RETENTION_REPAIR_PRODUCTION_VERIFICATION_2026_11_04.md) | Historical but important | **local only (untracked)** |

### Execution, trading and capture

| Document | Status | Git |
|---|---|---|
| [`EXECUTION_SAFETY_AUDIT.md`](../EXECUTION_SAFETY_AUDIT.md) | Partially outdated | tracked |
| [`HANDOFF_POST_PHASE_25_5.md`](../HANDOFF_POST_PHASE_25_5.md) | Partially outdated | tracked |
| [`PHASE_15_IBKR_ARCHITECTURE.md`](../PHASE_15_IBKR_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_15_IBKR_RUNBOOK.md`](../PHASE_15_IBKR_RUNBOOK.md) | Historical but important | tracked |
| [`PHASE_16_IBKR_PRODUCTION_READINESS.md`](../PHASE_16_IBKR_PRODUCTION_READINESS.md) | Historical but important | tracked |
| [`PHASE_16_OPERATIONS_RUNBOOK.md`](../PHASE_16_OPERATIONS_RUNBOOK.md) | Historical but important | tracked |
| [`PHASE_25_5_AUDIT_REPORT.md`](../PHASE_25_5_AUDIT_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_7_MARKET_DATA.md`](../PHASE_25_7_MARKET_DATA.md) | Historical but important | tracked |
| [`PHASE_25_8_SESSION_RUNNER.md`](../PHASE_25_8_SESSION_RUNNER.md) | Historical but important | tracked |
| [`PHASE_25_9E_FINAL_REPORT.md`](../PHASE_25_9E_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9G_FINAL_REPORT.md`](../PHASE_25_9G_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9H_REPORT.md`](../PHASE_25_9H_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_A_ARCHITECTURE.md`](../PHASE_25_9I_A_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_B_ARCHITECTURE.md`](../PHASE_25_9I_B_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_B_REPORT.md`](../PHASE_25_9I_B_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_C_ARCHITECTURE.md`](../PHASE_25_9I_C_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_C_REPORT.md`](../PHASE_25_9I_C_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_D_ARCHITECTURE.md`](../PHASE_25_9I_D_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_D_REPORT.md`](../PHASE_25_9I_D_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_E_ARCHITECTURE.md`](../PHASE_25_9I_E_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_E_REPORT.md`](../PHASE_25_9I_E_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_F5_ARCHITECTURE.md`](../PHASE_25_9I_F5_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_F5_REPORT.md`](../PHASE_25_9I_F5_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_F_ARCHITECTURE.md`](../PHASE_25_9I_F_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_F_REPORT.md`](../PHASE_25_9I_F_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_FINAL_REPORT.md`](../PHASE_25_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_PAPER_TRADING.md`](../PHASE_25_PAPER_TRADING.md) | Historical but important | tracked |
| [`execution-architecture.md`](../execution-architecture.md) | Partially outdated | tracked |

### Generated pages / evidence

| Document | Status | Git |
|---|---|---|
| [`evidence/IBKR_MARKET_DATA_BILLING_561227.md`](../evidence/IBKR_MARKET_DATA_BILLING_561227.md) | Historical but important | tracked |
| [`index.html`](../index.html) | Generated (rebuilt by pipeline) | tracked |
| [`signals.html`](../signals.html) | Generated (rebuilt by pipeline) | tracked |

### Historical phase reports

| Document | Status | Git |
|---|---|---|
| [`PHASE_18_FINAL_REPORT.md`](../PHASE_18_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_19_FINAL_REPORT.md`](../PHASE_19_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_19_OUTCOME_INTELLIGENCE.md`](../PHASE_19_OUTCOME_INTELLIGENCE.md) | Historical but important | tracked |
| [`PHASE_20_ERROR_ATTRIBUTION.md`](../PHASE_20_ERROR_ATTRIBUTION.md) | Historical but important | tracked |
| [`PHASE_20_FINAL_REPORT.md`](../PHASE_20_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_21_FINAL_REPORT.md`](../PHASE_21_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_21_TRADING_MEMORY.md`](../PHASE_21_TRADING_MEMORY.md) | Historical but important | tracked |
| [`PHASE_22_EXPERIMENT_ENGINE.md`](../PHASE_22_EXPERIMENT_ENGINE.md) | Historical but important | tracked |
| [`PHASE_22_FINAL_REPORT.md`](../PHASE_22_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_23_5_FINAL_AUDIT.md`](../PHASE_23_5_FINAL_AUDIT.md) | Historical but important | tracked |
| [`PHASE_23_AUTONOMOUS_RESEARCH.md`](../PHASE_23_AUTONOMOUS_RESEARCH.md) | Historical but important | tracked |
| [`PHASE_23_FINAL_REPORT.md`](../PHASE_23_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_24_CHALLENGERS.md`](../PHASE_24_CHALLENGERS.md) | Historical but important | tracked |
| [`PHASE_24_FINAL_REPORT.md`](../PHASE_24_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9F_FINAL_REPORT.md`](../PHASE_25_9F_FINAL_REPORT.md) | Historical but important | tracked |

### Pipeline and CI

| Document | Status | Git |
|---|---|---|
| [`AUTOMATION_AUDIT_2026_09_11.md`](../AUTOMATION_AUDIT_2026_09_11.md) | Historical but important | tracked |
| [`GH_LOGS_TOKEN_ENV_CHECK_2026_11_02.md`](../GH_LOGS_TOKEN_ENV_CHECK_2026_11_02.md) | Superseded | **local only (untracked)** |
| [`GITHUB_ACTIONS_AUTHENTICATED_LOG_VERIFICATION_2026_11_02.md`](../GITHUB_ACTIONS_AUTHENTICATED_LOG_VERIFICATION_2026_11_02.md) | Historical but important | **local only (untracked)** |
| [`GITHUB_ACTIONS_LOGS_ACCESS_REPORT_2026_11_02.md`](../GITHUB_ACTIONS_LOGS_ACCESS_REPORT_2026_11_02.md) | Superseded | **local only (untracked)** |
| [`GITHUB_ACTIONS_LOGS_ACCESS_VERIFICATION_2026_11_02.md`](../GITHUB_ACTIONS_LOGS_ACCESS_VERIFICATION_2026_11_02.md) | Superseded | **local only (untracked)** |
| [`HISTORICAL_RETENTION_BRANCH_ALIGNMENT_2026_11_01.md`](../HISTORICAL_RETENTION_BRANCH_ALIGNMENT_2026_11_01.md) | Historical but important | **local only (untracked)** |
| [`HISTORICAL_RETENTION_COMMIT_REPORT_2026_11_01.md`](../HISTORICAL_RETENTION_COMMIT_REPORT_2026_11_01.md) | Historical but important | **local only (untracked)** |
| [`HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md`](../HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md) | Historical but important | tracked |
| [`HISTORICAL_RETENTION_POST_MERGE_VERIFICATION_2026_11_01.md`](../HISTORICAL_RETENTION_POST_MERGE_VERIFICATION_2026_11_01.md) | Historical but important | **local only (untracked)** |
| [`HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md`](../HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md) | Superseded | **local only (untracked)** |
| [`HISTORICAL_RETENTION_PUSH_PR_REPORT_2026_11_01.md`](../HISTORICAL_RETENTION_PUSH_PR_REPORT_2026_11_01.md) | Historical but important | **local only (untracked)** |
| [`PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md`](../PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md) | Historical but important | **local only (untracked)** |
| [`PIPELINE_SAFETY_AUDIT_2026_10_31.md`](../PIPELINE_SAFETY_AUDIT_2026_10_31.md) | Historical but important | **local only (untracked)** |
| [`POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md`](../POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md) | Historical but important | **local only (untracked)** |
| [`POST_MERGE_NULLABLE_FIX_CI_REPORT_2026_10_31.md`](../POST_MERGE_NULLABLE_FIX_CI_REPORT_2026_10_31.md) | Historical but important | **local only (untracked)** |
| [`POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md`](../POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md) | Historical but important | **local only (untracked)** |
| [`PR_1_PRE_MERGE_REVIEW_2026_10_31.md`](../PR_1_PRE_MERGE_REVIEW_2026_10_31.md) | Historical but important | **local only (untracked)** |

### Quantitative research / modeling

| Document | Status | Git |
|---|---|---|
| [`CLEAN_ROWS_FEATURE_ATTRITION_DIAGNOSTIC_2026_11_04.md`](../CLEAN_ROWS_FEATURE_ATTRITION_DIAGNOSTIC_2026_11_04.md) | Historical but important | **local only (untracked)** |
| [`D20_PROTECTED_TEST_RUNBOOK.md`](../D20_PROTECTED_TEST_RUNBOOK.md) | Canonical and current | tracked |
| [`MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md`](../MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md) | Still unresolved | tracked |
| [`PHASE_25_9A_FINAL_REPORT.md`](../PHASE_25_9A_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9A_PREREGISTRATION.md`](../PHASE_25_9A_PREREGISTRATION.md) | Historical but important | tracked |
| [`PHASE_25_9B_FINAL_REPORT.md`](../PHASE_25_9B_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9B_PREREGISTRATION.md`](../PHASE_25_9B_PREREGISTRATION.md) | Historical but important | tracked |
| [`PHASE_25_9C_FINAL_REPORT.md`](../PHASE_25_9C_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9D_FINAL_REPORT.md`](../PHASE_25_9D_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6B_ARCHITECTURE.md`](../PHASE_25_9I_F6B_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6B_HANDOFF.json`](../PHASE_25_9I_F6B_HANDOFF.json) | Historical but important | tracked |
| [`PHASE_25_9I_F6B_PREREGISTRATION.md`](../PHASE_25_9I_F6B_PREREGISTRATION.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6B_REPORT.md`](../PHASE_25_9I_F6B_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6B_RESULTS.json`](../PHASE_25_9I_F6B_RESULTS.json) | Historical but important | tracked |
| [`PHASE_25_9I_F6C_ARCHITECTURE.md`](../PHASE_25_9I_F6C_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6C_PREREGISTRATION.md`](../PHASE_25_9I_F6C_PREREGISTRATION.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6C_REPORT.md`](../PHASE_25_9I_F6C_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6C_RESULTS.json`](../PHASE_25_9I_F6C_RESULTS.json) | Historical but important | tracked |
| [`PHASE_25_9I_F6D_ARCHITECTURE.md`](../PHASE_25_9I_F6D_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6D_PREREGISTRATION.md`](../PHASE_25_9I_F6D_PREREGISTRATION.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6D_REPORT.md`](../PHASE_25_9I_F6D_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6D_RESULTS.json`](../PHASE_25_9I_F6D_RESULTS.json) | Historical but important | tracked |
| [`PHASE_25_9I_F6_ARCHITECTURE.md`](../PHASE_25_9I_F6_ARCHITECTURE.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6_PREREGISTRATION.md`](../PHASE_25_9I_F6_PREREGISTRATION.md) | Historical but important | tracked |
| [`PHASE_25_9I_F6_REPORT.md`](../PHASE_25_9I_F6_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9_FINAL_REPORT.md`](../PHASE_25_9_FINAL_REPORT.md) | Historical but important | tracked |
| [`PHASE_25_9_PREREGISTRATION.md`](../PHASE_25_9_PREREGISTRATION.md) | Historical but important | tracked |
| [`QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md`](../QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md) | Canonical and current | **local only (untracked)** |
| [`QUANT_MODELS_FIRST_BASELINE_2026_11_10.md`](../QUANT_MODELS_FIRST_BASELINE_2026_11_10.md) | Historical but important | **local only (untracked)** |
| [`QUANT_MODELS_FIRST_BASELINE_2026_11_10_results.json`](../QUANT_MODELS_FIRST_BASELINE_2026_11_10_results.json) | Historical but important | **local only (untracked)** |
| [`QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md`](../QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md) | Historical but important | **local only (untracked)** |
| [`QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json`](../QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json) | Historical but important | **local only (untracked)** |
| [`QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json`](../QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json) | Historical but important | **local only (untracked)** |
| [`TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md`](../TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md) | Superseded | **local only (untracked)** |
| [`TRAIN_MODELS_PERSISTENCE_COMMIT_REPORT_2026_10_31.md`](../TRAIN_MODELS_PERSISTENCE_COMMIT_REPORT_2026_10_31.md) | Historical but important | **local only (untracked)** |
| [`TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md`](../TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md) | Historical but important | **local only (untracked)** |
| [`TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md`](../TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md) | Historical but important | **local only (untracked)** |
| [`TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md`](../TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md) | Historical but important | **local only (untracked)** |

### TD-20

| Document | Status | Git |
|---|---|---|
| [`CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md`](../CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md) | Still unresolved | **local only (untracked)** |
| [`TD20_HANDOFF_2026_11_10.md`](../TD20_HANDOFF_2026_11_10.md) | Historical but important | **local only (untracked)** |
| [`TD20_STAGE0_EVIDENCE_PRESERVATION_REPORT_2026_11_04.md`](../TD20_STAGE0_EVIDENCE_PRESERVATION_REPORT_2026_11_04.md) | Historical but important | **local only (untracked)** |
| [`TD20_T2_CANONICAL_EVENT_LINEAGE_SCHEMA_IMPLEMENTATION_2026_11_04.md`](../TD20_T2_CANONICAL_EVENT_LINEAGE_SCHEMA_IMPLEMENTATION_2026_11_04.md) | Historical but important | **local only (untracked)** |
| [`TD20_T3_CANONICAL_EVENT_REFERENTIAL_INTEGRITY_AUDIT_2026_11_04.md`](../TD20_T3_CANONICAL_EVENT_REFERENTIAL_INTEGRITY_AUDIT_2026_11_04.md) | Historical but important | **local only (untracked)** |
| [`TD20_T4_STABLE_CANONICAL_IDENTITY_RETENTION_IMPLEMENTATION_2026_11_04.md`](../TD20_T4_STABLE_CANONICAL_IDENTITY_RETENTION_IMPLEMENTATION_2026_11_04.md) | Historical but important | **local only (untracked)** |
| [`TD20_T5_ARCHIVE_AWARE_EVENT_SCANNING_IMPLEMENTATION_2026_11_09.md`](../TD20_T5_ARCHIVE_AWARE_EVENT_SCANNING_IMPLEMENTATION_2026_11_09.md) | Historical but important | **local only (untracked)** |
| [`TD20_T6A_HISTORICAL_RECOVERY_ASSESSMENT_2026_11_09.md`](../TD20_T6A_HISTORICAL_RECOVERY_ASSESSMENT_2026_11_09.md) | Historical but important | **local only (untracked)** |
| [`TD20_T6B_ISOLATED_HISTORICAL_RECOVERY_DATABASE_2026_11_09.md`](../TD20_T6B_ISOLATED_HISTORICAL_RECOVERY_DATABASE_2026_11_09.md) | Historical but important | **local only (untracked)** |
| [`TD20_T7_RESEARCH_REBUILD_2026_11_09.md`](../TD20_T7_RESEARCH_REBUILD_2026_11_09.md) | Historical but important | **local only (untracked)** |
| [`TD20_T8_INDEPENDENT_VERIFICATION_2026_11_09.md`](../TD20_T8_INDEPENDENT_VERIFICATION_2026_11_09.md) | Historical but important | **local only (untracked)** |
| [`TD20_T9_REPRODUCIBLE_T7_ORCHESTRATION_2026_11_10.md`](../TD20_T9_REPRODUCIBLE_T7_ORCHESTRATION_2026_11_10.md) | Historical but important | **local only (untracked)** |
| [`recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json`](../recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json) | Historical but important | **local only (untracked)** |

### TD-29/TD-30

| Document | Status | Git |
|---|---|---|
| [`QUANT_MODELS_TD29_TD30_REMEDIATION_2026_11_10.md`](../QUANT_MODELS_TD29_TD30_REMEDIATION_2026_11_10.md) | Historical but important | **local only (untracked)** |
| [`recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json`](../recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json) | Historical but important | **local only (untracked)** |

### TD-35/TD-36

| Document | Status | Git |
|---|---|---|
| [`QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md`](../QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md) | Canonical and current | **local only (untracked)** |
| [`QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md`](../QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md) | Superseded | **local only (untracked)** |
| [`QUANONIC_TD35_REVISED_IMPLEMENTATION_ROADMAP_2026_11_10.md`](../QUANONIC_TD35_REVISED_IMPLEMENTATION_ROADMAP_2026_11_10.md) | Superseded | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md`](../QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md) | Historical but important | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md`](../QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md) | Historical but important | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md`](../QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md) | Historical but important | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md`](../QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md) | Canonical and current | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md`](../QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md) | Superseded | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE2_INTEGRATED_PRE_ADOPTION_REVIEW_2026_11_11.md`](../QUANONIC_TD35_STAGE2_INTEGRATED_PRE_ADOPTION_REVIEW_2026_11_11.md) | Still unresolved | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE2_MANIFEST_V2_IMPLEMENTATION_2026_11_11.md`](../QUANONIC_TD35_STAGE2_MANIFEST_V2_IMPLEMENTATION_2026_11_11.md) | Historical but important | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md`](../QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md) | Historical but important | **local only (untracked)** |
| [`QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md`](../QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md) | Historical but important | **local only (untracked)** |
| [`QUANONIC_TD35_TRANSACTION_AVAILABILITY_DESIGN_REVIEW_2026_11_10.md`](../QUANONIC_TD35_TRANSACTION_AVAILABILITY_DESIGN_REVIEW_2026_11_10.md) | Superseded | **local only (untracked)** |
| [`QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md`](../QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md) | Still unresolved | **local only (untracked)** |
| [`QUANT_MODELS_TD35_PLATFORM_AVAILABILITY_AUDIT_2026_11_10.md`](../QUANT_MODELS_TD35_PLATFORM_AVAILABILITY_AUDIT_2026_11_10.md) | Still unresolved | **local only (untracked)** |

### Technical debt

| Document | Status | Git |
|---|---|---|
| [`TECHNICAL_DEBT_REGISTER.md`](../TECHNICAL_DEBT_REGISTER.md) | Canonical and current | tracked, modified locally |
