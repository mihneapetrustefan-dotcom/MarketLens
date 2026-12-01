# M04 — Change manifest

Every file changed or added by M04 (read-only `git status` / `git diff --numstat HEAD`, protected paths excluded). `M` modified, `??` new. Base HEAD `3ef3be8`. The V4 and recovery files are untracked, excluded and never staged. The M03 `COMMIT_RECORD.md` was modified before M04 and is committed as it stands.

| File | Status | + | − | Phase | Purpose |
|---|---|---|---|---|---|
| `.github/workflows/archive_articles.yml` | M | 38 | 10 | Phase 2/3 | QB-010/018 (sync before archive), A1 |
| `.github/workflows/backfill_article_entities.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/bootstrap_db_publication.yml` | M | 12 | 0 | Phase 2 | QB-010/014 (Python set up, requirements) |
| `.github/workflows/build_event_studies.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/build_research_observations.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/cache_price_candles.yml` | M | 19 | 8 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/compute_features.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/daily.yml` | M | 46 | 11 | Phase 2/3 | QB-010/014/015/018, A1 |
| `.github/workflows/evaluate_portfolio_risk.yml` | M | 21 | 6 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/evaluate_signals.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/fuse_events.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/generate_signals.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/migrate_db_to_release.yml` | M | 1 | 0 | Phase 2 | QB-010 timeout |
| `.github/workflows/migrate_phase1.yml` | M | 22 | 7 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/monthly_backfill.yml` | M | 22 | 7 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/pipeline.yml` | M | 160 | 42 | Phase 2/3 | QB-001/002/003/015/078/097/188, A1, Python before first call |
| `.github/workflows/populate_events.yml` | M | 21 | 10 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/predict.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/rebuild_dashboard.yml` | M | 21 | 6 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/reduce_db_size.yml` | M | 22 | 7 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/run_backtest.yml` | M | 18 | 7 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/run_paper_session.yml` | M | 19 | 8 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/run_trading_loop.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/test_email.yml` | M | 9 | 0 | Phase 2 | QB-010/011/014 |
| `.github/workflows/tests.yml` | M | 2 | 0 | Phase 2 | QB-010 timeout |
| `.github/workflows/train_models.yml` | M | 20 | 9 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/verify_phases.yml` | M | 17 | 6 | Phase 2/3 | QB-010/014 hygiene, A1 working copy |
| `.github/workflows/version_comparison.yml` | ?? | 57 | 0 | Phase 4 | P1 manual read-only workflow (NEW) |
| `README.md` | M | 32 | 649 | Phase 2 | QB-209 root README replaced by a pointer |
| `docs/TECHNICAL_DEBT_REGISTER.md` | M | 64 | 0 | Docs | appended dated entry + QB-244/245/246 by-reference notes |
| `docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md` | M | 38 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md` | M | 39 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/DEPLOYMENT_AND_RELEASE_GOVERNANCE.md` | M | 17 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md` | M | 22 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/M04_DOCUMENTATION_CORRECTIONS.md` | ?? | 77 | 0 | Docs | QB-187/208/209/213/243/251/252 correction notes (NEW) |
| `docs/quanonic/MODELING_AND_EVALUATION.md` | M | 44 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | M | 29 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` | M | 17 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/README.md` | M | 6 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/SIGNALS_OUTCOMES_AND_ATTRIBUTION.md` | M | 38 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | M | 15 | 0 | Docs | M04 section appended / pointer |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/COMMIT_RECORD.md` | M | 45 | 0 | pre-M04 | modified before M04 (committed as it stands) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/00_MISSION_REPORT.md` | ?? | 132 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/CHECKPOINT.md` | ?? | 65 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/CLOSURE_MATRIX.md` | ?? | 80 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/COMMIT_RECORD.md` | ?? | 30 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/OWNER_DECISIONS_TOUCHED.md` | ?? | 60 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/REGRESSION_REPORT.md` | ?? | 223 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/STATIC_CHECKS.md` | ?? | 105 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/VERSIONING_DECISIONS.md` | ?? | 49 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/baseline_hashes.txt` | ?? | 1 | 0 | Deliverable | M04 mission deliverable (NEW) |
| `run_daily.py` | M | 9 | 2 | Phase 3 | QB-189 open_pipeline_db adoption (FK OFF unchanged) |
| `run_weekly_backfill.py` | M | 6 | 3 | Phase 3 | QB-189 open_pipeline_db adoption (FK OFF unchanged) |
| `scripts/audit_duplicate_comparisons.py` | ?? | 196 | 0 | Phase 1 | QB-253 read-only audit (NEW) |
| `scripts/build_event_studies.py` | M | 85 | 9 | Phase 2 | QB-078 incremental studies |
| `scripts/cache_price_candles.py` | M | 15 | 7 | Phase 2 | QB-240 true insert counts |
| `scripts/explain_signal.py` | ?? | 52 | 0 | Phase 4 | P2 read-only CLI (NEW) |
| `scripts/fuse_events.py` | M | 35 | 5 | Phase 2 | QB-057 batching, QB-058 fail closed |
| `scripts/generate_signals.py` | M | 9 | 2 | Phase 1 | QB-113 counts (fix of an (a) failure) |
| `scripts/migrate_registries_to_canonical.py` | M | 19 | 4 | Phase 3 | QB-189 open_pipeline_db adoption (FK OFF unchanged) |
| `scripts/model_monitoring_report.py` | ?? | 272 | 0 | Phase 2 | QB-097 read-only report (NEW) |
| `scripts/notify_workflow_failure.py` | ?? | 116 | 0 | Phase 2 | QB-015 alert (NEW) |
| `scripts/populate_events.py` | M | 33 | 5 | Phase 2 | QB-036 batched lookup, QB-256 archive bounds |
| `scripts/predict.py` | M | 6 | 1 | Phase 1 | QB-095 --label-version |
| `scripts/train_models.py` | M | 62 | 14 | Phase 1 | QB-088/089/096/101, contract v2 persisted |
| `scripts/version_comparison_report.py` | ?? | 328 | 0 | Phase 4 | P1 read-only report (NEW) |
| `src/attribution/analytics.py` | M | 42 | 3 | Phase 1 | QB-121 outcome-version pinning |
| `src/attribution/api.py` | M | 8 | 1 | Phase 1 | QB-121 outcome-version pinning |
| `src/autoresearch/candidates.py` | M | 3 | 7 | Phase 1 | QB-126 shared code version |
| `src/autoresearch/governance.py` | M | 77 | 8 | Phase 1 | QB-129/130/131/132; pure count_window_uses |
| `src/challengers/evaluation.py` | M | 32 | 4 | Phase 1 | QB-126/127/129 |
| `src/challengers/registry.py` | M | 3 | 7 | Phase 1 | QB-126 shared code version |
| `src/dashboard.py` | M | 72 | 25 | Phase 1/2 | QB-121 pinning, QB-248 strict JSON |
| `src/data_access/event_repository.py` | M | 56 | 1 | Phase 2 | QB-057 batching, QB-058 fail closed |
| `src/data_access/impact_schema.py` | M | 14 | 0 | Phase 2 | QB-078 incremental studies |
| `src/data_access/model_schema.py` | M | 20 | 0 | Phase 1 | QB-190, additive contract/status columns |
| `src/data_access/signal_repository.py` | M | 85 | 8 | Phase 1/4 | QB-105/112 identity, status log; P2 provenance |
| `src/data_access/signal_schema.py` | M | 55 | 0 | Phase 1/4 | QB-105/112 identity, status log; P2 provenance |
| `src/data_access/table_owners.py` | M | 3 | 0 | Phase 1/2/4 | owners of the three new tables |
| `src/domain/memory_models.py` | M | 11 | 1 | Phase 1 | QB-122 memory-v3 version (review F2) |
| `src/domain/model_models.py` | M | 30 | 0 | Phase 1 | QB-091/111, contract versions |
| `src/domain/signal_models.py` | M | 67 | 0 | Phase 1 | QB-105 signal-identity-v2 |
| `src/experiments/engine.py` | M | 17 | 12 | Phase 1 | QB-126/127 |
| `src/features/engine.py` | M | 30 | 3 | Phase 1 | QB-249 cache key, v2 ids; QB-255 RSI text |
| `src/features/library.py` | M | 14 | 6 | Phase 1 | QB-249 cache key, v2 ids; QB-255 RSI text |
| `src/memory/experience.py` | M | 86 | 11 | Phase 1 | QB-122 memory-v3 as-of band; horizon exclusion for reports |
| `src/modeling/algorithms.py` | M | 24 | 7 | Phase 1 | contract v2: QB-077/083/088/089/093/094 |
| `src/modeling/dataset.py` | M | 38 | 5 | Phase 1 | contract v2: QB-077/083/088/089/093/094 |
| `src/modeling/engine.py` | M | 14 | 0 | Phase 1 | contract v2: QB-077/083/088/089/093/094 |
| `src/modeling/inference.py` | M | 19 | 4 | Phase 1 | QB-095/111 |
| `src/modeling/promotion.py` | M | 8 | 8 | Phase 1 | QB-095/126 |
| `src/modeling/selection.py` | M | 20 | 6 | Phase 1 | QB-095/111 |
| `src/news_database.py` | M | 7 | 2 | Phase 3 | QB-189 open_pipeline_db adoption (FK OFF unchanged) |
| `src/pipeline/db_publication.py` | M | 33 | 1 | Phase 2 | QB-203 ledger identity |
| `src/research/code_version.py` | ?? | 94 | 0 | Phase 1 | QB-126 code version helper (NEW) |
| `src/signals/engine.py` | M | 57 | 10 | Phase 1 | QB-105 legacy duplicates, configuration variants |
| `src/signals/provenance.py` | ?? | 209 | 0 | Phase 4 | P2 signal provenance (NEW) |
| `src/signals/strategy.py` | M | 8 | 3 | Phase 1 | QB-113 fail closed |
| `src/signals/validator.py` | M | 10 | 1 | Phase 1 | QB-105 signal-identity-v2 |
| `tests/attribution/test_engine_and_leakage.py` | M | 2 | 1 | Tests (b) | older test updated to the new contract |
| `tests/data_access/test_model_evaluations_nullability.py` | M | 13 | 4 | Tests (b) | older test updated to the new contract |
| `tests/memory/test_patterns_and_leakage.py` | M | 6 | 0 | Tests (b) | older test updated to the new contract |
| `tests/outcomes/test_leakage.py` | M | 4 | 1 | Tests (b) | older test updated to the new contract |
| `tests/safety/test_m04_models_signals.py` | ?? | 965 | 0 | Tests | new hermetic M04 tests (NEW) |
| `tests/safety/test_m04_orchestration.py` | ?? | 695 | 0 | Tests | new hermetic M04 tests (NEW) |
| `tests/safety/test_m04_provenance_and_versions.py` | ?? | 284 | 0 | Tests | new hermetic M04 tests (NEW) |
| `tests/safety/test_workflow_safety.py` | M | 3 | 1 | Tests (b) | older test updated to the new contract |
| `tests/scripts/test_cache_price_candles.py` | M | 3 | 1 | Tests (b) | older test updated to the new contract |
| `tests/scripts/test_td35_scope_b_publication.py` | M | 7 | 2 | Tests (b) | older test updated to the new contract |
| `tests/scripts/test_training_label_purge.py` | M | 5 | 1 | Tests (b) | older test updated to the new contract |
| `tests/signals/test_signal_output_consistency.py` | M | 27 | 9 | Tests (b) | older test updated to the new contract |
| `tests/signals/test_strategy_and_validation.py` | M | 5 | 1 | Tests (b) | older test updated to the new contract |

**112 files** (21 new), +6483 / −1091 lines (this manifest itself excluded).
