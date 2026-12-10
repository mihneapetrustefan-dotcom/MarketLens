# M04 — Regression report

Every count below comes from a run that **actually happened on this laptop**, in a disposable copy, with the
command and environment stated. Nothing here is historical.

## 1. Procedure (identical for every run)

**Copy.** `C:\Users\<user>\Documents\marketlens\_m04_verify\<UTC timestamp>\`, built fresh for each run and
deleted after it. It contains `src/`, `scripts/`, `tests/`, `.github/`, the root `*.py`, `README.md`,
`requirements.txt` **plus (owner decision P3)** `config/` (2 tracked universe definitions), `deploy/` (1 tracked
scheduler script) and the single file `docs/PHASE_25_9B_PREREGISTRATION.md` — each listed and checked before
copying (`CHECKPOINT.md`). `__pycache__`, `*.pyc`, `*.db`, `*.sqlite*`, `*.ledger` and `*.jsonl` are never copied;
no other `docs/` content, no `data/`, `research/`, `.git/` or `.venv/`.

**Excluded pinned-path files (5), as in M03:** `scripts/audit_t7_research_database.py`,
`scripts/rebuild_t7_research_database.py`, `tests/research/test_t7_research_rebuild.py`,
`tests/research/test_t8_independent_verification.py`, `tests/research/test_t7_rebuild_orchestration.py`.

**Pre-run checks (abort on any finding).** Top level compared with the allowed set; `docs/` must hold only the one
authorised file; no database, ledger or `*.jsonl`; every copied text file (`.py .yml .json .md .txt .ps1 …`) scanned
for absolute drive-letter paths and the original repository path. Result of every run: `problems: []`.

**Environment.** `<repo>\.venv\Scripts\python.exe`; cwd = the copy; `PYTHONPATH=<copy>;<copy>\src`,
`PYTHONDONTWRITEBYTECODE=1`, `PYTHONIOENCODING=utf-8`, `MARKETLENS_TEST_HERMETIC=1`; every other `IBKR_*`,
`MARKETLENS_*`, `QUANT_*` and `PYTHON*` variable removed; no opt-in flag.

**Command.** One process per top-level test package, modules named explicitly (never discovery):

    <repo>\.venv\Scripts\python.exe -m unittest -v tests.<package>.<module> [...]

Runner: a stdlib script outside the repository (`regress.py`, `python -I`, deleted at the end).

## 2. Module lists (static)

`tests/**/test_*.py`: **239** modules. Excluded: the **20** protected-touching modules (the 17 carrying M02's
`protected_tests_allowed()` guard plus the 3 T7/T8 modules found by M02; derived from the guard markers in source
and identical to M03's list):

- `tests/adaptive/test_corpus_recovery.py`
- `tests/adaptive/test_dynamic_universe.py`
- `tests/adaptive/test_event_boundary.py`
- `tests/adaptive/test_f6b_frozen_experiment.py`
- `tests/adaptive/test_f6c_calibration.py`
- `tests/adaptive/test_f6d_feature_information.py`
- `tests/adaptive/test_freshness_and_legacy.py`
- `tests/adaptive/test_market_data_boundary.py`
- `tests/adaptive/test_recovery_boundary.py`
- `tests/adaptive/test_research_discipline.py`
- `tests/adaptive/test_research_snapshot_integrity.py`
- `tests/adaptive/test_sample_adequacy.py`
- `tests/adaptive/test_signal_boundary.py`
- `tests/adaptive/test_thesis_boundary.py`
- `tests/research/test_canonical_reference_integrity.py`
- `tests/research/test_protected_ledger.py`
- `tests/research/test_research_integrity_25_9d.py`
- `tests/research/test_t7_rebuild_orchestration.py`
- `tests/research/test_t7_research_rebuild.py`
- `tests/research/test_t8_independent_verification.py`

**Run list: 219 modules** (the M03 modules included):

- **adaptive** (11): test_adaptive_contracts, test_allocation_boundary, test_capital_allocation, test_data_attention, test_event_reassessment, test_event_safety, test_flags_and_governor, test_market_data_billing, test_position_thesis, test_signal_availability, test_universe_persistence
- **attribution** (3): test_api_and_dashboard, test_detectors, test_engine_and_leakage
- **autoresearch** (3): test_boundary_and_safety, test_pipeline_position, test_research_loop
- **backtest** (10): test_accounting, test_adversarial, test_backtest_models, test_calendar, test_engine, test_execution, test_guards, test_performance, test_repository, test_robustness
- **capture** (4): test_audit_25_9h, test_capture_25_9g, test_capture_failures_25_9g, test_supervisor_25_9g
- **challengers** (2): test_boundary_and_adversarial, test_challenger_lifecycle
- **data_access** (6): test_article_archive, test_canonical_identity_schema, test_event_hydration_order, test_model_evaluations_nullability, test_repositories, test_schema
- **domain** (1): test_models
- **entities** (3): test_entity_repository, test_relationships, test_resolver
- **events** (5): test_canonical_identity_t4, test_collection_timestamp_td36, test_event_repository, test_extractor, test_td35_stage1_timestamp_preservation
- **execution** (10): test_gateway_conformance, test_ibkr_adversarial, test_venue_session, test_adversarial, test_orchestration, test_phase16_governance, test_phase16_live_safety, test_phase17_intake, test_safety_and_boundary, test_validation_and_recovery
- **experiments** (3): test_engine_and_safety, test_experiment_models, test_pipeline_position
- **features** (2): test_features, test_intraday_features_25_9f
- **fusion** (2): test_blocking_determinism, test_fusion_engine
- **impact** (6): test_anchoring, test_impact_engine, test_label_readiness, test_pit_study, test_polygon_connector, test_session_labels
- **marketdata** (5): test_bars, test_candle_availability, test_price_basis, test_quotes_and_freshness, test_separation_and_safety
- **memory** (2): test_experience, test_patterns_and_leakage
- **modeling** (8): test_edge_diagnostic, test_first_baseline, test_inference, test_model_quality_gate, test_modeling, test_research_harness, test_v4_baseline, test_walk_forward
- **news** (4): test_deduplication, test_ingestion, test_news_repository, test_normalizer
- **outcomes** (6): test_dashboard_outcomes, test_leakage, test_measurement, test_measurement_correctness, test_outcome_method_v2, test_pipeline
- **paper** (8): test_adversarial, test_clock_and_freshness, test_comparison, test_controls_and_reconciliation, test_executor, test_paper_models, test_recovery_and_persistence, test_session
- **pointintime** (1): test_view
- **portfolio** (9): test_analytics, test_constraints, test_edge_cases, test_exposure, test_portfolio_models, test_risk_engine, test_service, test_sizing, test_valuation
- **providers** (1): test_registry_adapter
- **research** (2): test_research_dataset, test_td29_td30_remediation
- **safety** (11): test_data_health_report, test_execution_perimeter, test_loss_limit, test_m03_data_correctness, test_m03_regression_fixes, test_m03_writers, test_portfolio_and_capture, test_protected_paths, test_stage_scripts_db, test_table_owners, test_workflow_safety
- **scripts** (31): test_archive_aware_scanning, test_archive_durability, test_backfill_article_entities, test_build_event_studies, test_build_pit_labels, test_build_research_observations, test_cache_price_candles, test_cache_price_candles_coverage, test_cache_refresh_horizon, test_compute_features, test_compute_features_archive, test_event_retention, test_feature_point_in_time, test_fuse_events, test_migrate_news_to_canonical, test_migrate_registries_to_canonical, test_pipeline_fail_closed, test_populate_events, test_publication_hardening, test_run_execution_risk_verdict, test_run_ibkr_risk_verdict, test_run_pit_baseline, test_td35_b4_b5_remediation, test_td35_manifest_v2, test_td35_scope_b_publication, test_td35_scope_c_fusion_gate, test_td35_stage2_run_ledger, test_train_models, test_train_walk_forward, test_training_label_purge, test_validate_d20_reversal
- **signals** (7): test_confidence_semantics, test_signal_engine, test_signal_evaluation, test_signal_models, test_signal_output_consistency, test_strategy_and_validation, test_supersession_order
- **(root)** (45): test_alpha_vantage_news_collector, test_api_collector, test_backtest_engine, test_check_registry_collisions, test_company_detector, test_confidence_engine, test_daily_summary, test_dashboard, test_dashboard_canonical_corpus, test_dashboard_challengers, test_dashboard_experiments, test_dashboard_model_status, test_dashboard_prices, test_dashboard_research, test_dashboard_signal_labels, test_dashboard_trading_loop, test_duplicate_detector, test_economic_calendar, test_email_notifier, test_event_detector, test_event_fusion, test_finnhub_news_collector, test_fred_connector, test_google_news_sources, test_impact_engine, test_market_data, test_market_instruments, test_news_cleaner, test_news_database, test_pipeline_core, test_portfolio_history, test_portfolio_simulator, test_recommendation_engine, test_recommendation_log, test_risk_score, test_rss_collector, test_sector_aggregator, test_sector_detector, test_sentiment_engine, test_source_credibility, test_ticker_detector, test_time_decay, test_time_horizon_classifier, test_upgrade_downgrade_tracker, test_web_scraper
- **trading** (8): test_audit_25_5, test_end_to_end_paper, test_execution_readiness_25_9e, test_fail_safe_and_boundary, test_health_contract, test_loop_lifecycle, test_paper_validation, test_session_runner

## 3. Phase 0 — baseline (2026-11-30, before any M04 edit; copy `20261130T180646Z`, 754 files, deleted)

**219 modules, 6,057 tests, 1 skip.**

| Package | Modules | Tests | Result |
|---|---|---|---|
| _root | 45 | 689 | FAILED (errors=12, skipped=1) |
| adaptive | 11 | 512 | OK |
| attribution | 3 | 134 | OK |
| autoresearch | 3 | 132 | OK |
| backtest | 10 | 300 | OK |
| capture | 4 | 146 | OK |
| challengers | 2 | 90 | OK |
| data_access | 6 | 145 | OK |
| domain | 1 | 26 | OK |
| entities | 3 | 84 | OK |
| events | 5 | 193 | OK |
| execution | 10 | 460 | OK |
| experiments | 3 | 83 | OK |
| features | 2 | 120 | OK |
| fusion | 2 | 47 | OK |
| impact | 6 | 163 | OK |
| marketdata | 5 | 94 | OK |
| memory | 2 | 92 | OK |
| modeling | 8 | 262 | OK |
| news | 4 | 107 | OK |
| outcomes | 6 | 179 | OK |
| paper | 8 | 314 | OK |
| pointintime | 1 | 34 | OK |
| portfolio | 9 | 273 | OK |
| providers | 1 | 23 | OK |
| research | 2 | 85 | OK |
| safety | 11 | 281 | OK |
| scripts | 31 | 594 | FAILED (errors=23) |
| signals | 7 | 153 | OK |
| trading | 8 | 242 | OK |

### 3.1 Triage (Section 5.4)

| Test(s) | Class | Cause | Disposition |
|---|---|---|---|
| `tests.scripts.test_td35_scope_b_publication` `test_schedules_and_concurrency_groups_are_unchanged` (23 sub-tests) | (c) | runs `git show HEAD:`; the copy has no `.git` by rule | recorded (expected); the same property is checked statically against HEAD in Phase 5 |
| `tests.test_backtest_engine` (7), `tests.test_market_data` (4), `tests.test_risk_score` (module import) — 12 errors | (c) **new, environmental** | `ImportError: DLL load failed while importing properties: An Application Control policy has blocked this file` — Windows Application Control on this laptop now blocks a compiled extension of `pandas` in `.venv` (`pandas/_libs/properties`). Every one of the 12 imports `pandas`; all passed in M03's runs (2026-11-29), so the machine policy changed, not the code | recorded; not fixable within the boundaries (no package installation, no security-setting change). Owner question O-M04-1 |

**Expected outcome check.** With `config/`, `deploy/` and the preregistration doc present, the 5 M03 (c) ids that
needed them now PASS (2 adaptive dry-run CLIs, 2 capture tests, `test_everything_present_is_ready`), and the
Windows-launcher timing case passed in this run. Remaining environmental: the 23 git sub-tests and the 12 pandas
DLL errors — the latter are the "other failure" the brief asks to explain (above).

**Phase 0 verdict: no (a) regression and no (b) contract change.** Phases 1–4 started after this run.

## 4. Final regression (2026-12-01, after every code change and the review fixes; copy `20261201T000736Z`, 765 files, pre-run problems `[]`, deleted)

**222 modules, 6,163 tests, 2 skips.** Same procedure and environment as §1. The run list is the
219 Phase 0 modules plus the three new M04 modules (`tests/safety/test_m04_models_signals.py`,
`test_m04_orchestration.py`, `test_m04_provenance_and_versions.py`); the 20 protected and 5 pinned files stay
excluded.

| Package | Modules | Tests (Phase 0 → final) | Result |
|---|---|---|---|
| _root | 45 | 689 → 697 | OK (skipped=1) |
| adaptive | 11 | 512 → 512 | OK |
| attribution | 3 | 134 → 134 | OK |
| autoresearch | 3 | 132 → 132 | OK |
| backtest | 10 | 300 → 300 | OK |
| capture | 4 | 146 → 146 | FAILED (failures=1) |
| challengers | 2 | 90 → 90 | OK |
| data_access | 6 | 145 → 145 | OK |
| domain | 1 | 26 → 26 | OK |
| entities | 3 | 84 → 84 | OK |
| events | 5 | 193 → 193 | OK |
| execution | 10 | 460 → 460 | OK |
| experiments | 3 | 83 → 83 | OK |
| features | 2 | 120 → 120 | OK |
| fusion | 2 | 47 → 47 | OK |
| impact | 6 | 163 → 163 | OK |
| marketdata | 5 | 94 → 94 | OK |
| memory | 2 | 92 → 92 | OK |
| modeling | 8 | 262 → 262 | OK |
| news | 4 | 107 → 107 | OK |
| outcomes | 6 | 179 → 179 | OK |
| paper | 8 | 314 → 314 | OK |
| pointintime | 1 | 34 → 34 | OK |
| portfolio | 9 | 273 → 273 | OK |
| providers | 1 | 23 → 23 | OK |
| research | 2 | 85 → 85 | OK |
| safety | 14 | 281 → 379 | OK (skipped=1) |
| scripts | 31 | 594 → 594 | FAILED (errors=23) |
| signals | 7 | 153 → 153 | OK |
| trading | 8 | 242 → 242 | OK |

### 4.1 Triage of the final run

| Test(s) | Class | Cause | Disposition |
|---|---|---|---|
| `test_td35_scope_b_publication` `test_schedules_and_concurrency_groups_are_unchanged` (23 sub-tests) | (c) | `git show HEAD:` in a copy without `.git` (identical to Phase 0) | the property is verified statically against HEAD: every workflow's `on:` and `concurrency` equal HEAD (`STATIC_CHECKS.md` B) |
| `tests.capture.test_supervisor_25_9g` `test_second_supervisor_is_refused` | (c) | Windows venv launcher: `kill()` ends the launcher while the child interpreter still holds the lock (M03 `REGRESSION_REPORT.md`, same case; passed in Phase 0, intermittent). No capture file changed in M04 | recorded |
| skip `_root` (1) | — | pre-existing skip, as in Phase 0 | — |
| skip `safety` (1) | — | `TestDocumentedCounts` needs `docs/quanonic/`, which is outside the copy scope | its property is checked statically (`STATIC_CHECKS.md` M04-1, PASS) |

The 12 `pandas` DLL errors of Phase 0 (Windows Application Control) did not recur in any M04 run after Phase 0;
O-M04-1 stays open because the block was observed once.

**Verdict: no (a) regression, no unexplained failure.** Every (b) contract change made during M04 is listed in §5.

## 5. Intermediate runs and (b) contract changes

| Run | Scope | Result |
|---|---|---|
| p1run1–p1run3 | WP-4 affected packages + new module | (a) `generate_signals.py` counts KeyError → fixed; QB-105 same-cutoff side effect → fixed; 8 (b) updates below |
| p2run1 | WP-5 / Phase 3 affected packages (1,837 tests) | only the 23 git sub-tests (c) |
| final_run (pre-final) | full, 6,156 tests | 3 leakage guards flagged the new read-only version report → it now meets M03's read-only criterion and the guards admit it only under that criterion; capture case (c); 23 git (c) |
| fix_run1, fix_run2 | leakage fix; review fixes (1,275 tests) | green except the (c) cases |
| final_run2 (§4) | full, 6,163 tests | §4.1 |

(b) — older tests updated to the new, safe contract (each assertion now proves the M04 contract; none weakened):

| Test | Old assertion | New assertion | Item |
|---|---|---|---|
| `test_model_evaluations_nullability` `test_an_uncommitted_write_does_not_break_the_migration` | the rebuild commits the caller's pending row | the rebuild refuses; after rollback it migrates | QB-190 |
| `test_model_evaluations_nullability` `test_only_the_one_constraint_changes` | column set unchanged | exactly one additive nullable column added, none lost | WP-4 |
| `test_training_label_purge` `test_label_end_times_reads_measured_at` | raw `measured_at` | knowable time (+1 day allowance) | QB-088 |
| `test_strategy_and_validation` `test_signal_records_the_validation_config_version` | validator overwrites `configuration_version` | validation version in its own field; strategy version kept | QB-105 |
| `test_signal_output_consistency` `test_a_stored_signal_is_never_replaced_by_a_different_claim` | a new validation version is a history conflict | it is a distinct claim, recorded never active; the stored signal untouched | QB-105 |
| `test_signal_output_consistency` `test_the_repository_itself_refuses_the_overwrite` | same id by construction | forced collision still refused (guard unchanged) | QB-105 |
| `test_signal_output_consistency` `test_load_contexts_keeps_one_prediction_per_specification` | two count keys | plus the two fail-closed keys | QB-113 |
| `test_cache_price_candles` `test_store_candles_is_idempotent` | second store reports 1 | reports 0 rows inserted | QB-240 |
| `test_workflow_safety` `test_every_stage_call_names_its_database` | positional `data/marketlens.db` | positional `"$ML_DB"` | A1 |
| `test_td35_scope_b_publication` download→verify order | `["Set up Python", "Install dependencies"]` between | `["Install dependencies"]` (Python set up before the download) | QB-010 |
| `test_td35_scope_b_publication` `INVENTORY` / permissions | 27 workflows | + `version_comparison.yml` as `report`, held to `contents: read` | P1 |
| `test_leakage`, `test_engine_and_leakage`, `test_patterns_and_leakage` (no earlier script reads outcome/attribution/memory tables) | only `data_health_report.py` admitted (two of three) | `version_comparison_report.py` admitted under the identical read-only criterion | P1 |
