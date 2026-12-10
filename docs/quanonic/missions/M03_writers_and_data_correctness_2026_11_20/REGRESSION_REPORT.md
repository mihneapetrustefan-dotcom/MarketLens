# M03 — Regression report

Every count below comes from a run that **actually happened on this laptop**, in a disposable copy, with the
command and environment stated. Nothing here is historical.

## 1. Procedure (identical for every run)

**Copy.** `C:\Users\<user>\Documents\marketlens\_m03_verify\<UTC timestamp>\`, built fresh for each run and deleted
after it (`_m03_verify` itself removed when empty; verified absent after every run). It contains only `src/`,
`scripts/`, `tests/`, `.github/`, the root `*.py` files, `README.md` and `requirements.txt` (735–736 files;
`__pycache__`, `*.pyc`, `*.db`, `*.sqlite*`, `*.ledger` skipped). No `*.jsonl` exists anywhere under `tests/`
(listed: none), so none was copied.

**Excluded pinned-path files (5).** Drive-letter paths of another machine's profile, plus their only importer:
`scripts/audit_t7_research_database.py`, `scripts/rebuild_t7_research_database.py`,
`tests/research/test_t7_research_rebuild.py`, `tests/research/test_t8_independent_verification.py`,
`tests/research/test_t7_rebuild_orchestration.py`. None is imported by a run module (static grep).

**Pre-run checks (abort on any finding; none found in any run).** The top level is listed and compared with the
allowed set; no `data/`, top-level `research/`, `docs/`, `.git/`, `.venv/` or `deploy/`; no database, ledger or
`*.jsonl` file; every copied text file is scanned for an absolute drive-letter path
(`[A-Z]:\ ... Users|Documents|Windows|ProgramData`) and for the original repository path. Result: `problems: []`.

**Environment.** Interpreter `<repo>\.venv\Scripts\python.exe`; working directory = the copy;
`PYTHONPATH=<copy>;<copy>\src`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONIOENCODING=utf-8`,
`MARKETLENS_TEST_HERMETIC=1`; every other `IBKR_*`, `MARKETLENS_*`, `QUANT_*` and `PYTHON*` variable removed from
the child environment (none printed); no opt-in flag.

**Command.** One process per top-level test package, modules named explicitly (never discovery):

    <repo>\.venv\Scripts\python.exe -m unittest -v tests.<package>.<module> [tests.<package>.<module> ...]

The runner is a stdlib script outside the repository (`regress.py`, run with `python -I`, deleted at the end).

## 2. Module list (static)

`tests/**/test_*.py`: **234** modules. Excluded: the **20** protected-touching modules, derived from source:
- the 17 carrying M02's opt-in guard `protected_tests_allowed()` (14 in `tests/adaptive/`: `test_corpus_recovery`,
  `test_dynamic_universe`, `test_event_boundary`, `test_f6b_frozen_experiment`, `test_f6c_calibration`,
  `test_f6d_feature_information`, `test_freshness_and_legacy`, `test_market_data_boundary`,
  `test_recovery_boundary`, `test_research_discipline`, `test_research_snapshot_integrity`, `test_sample_adequacy`,
  `test_signal_boundary`, `test_thesis_boundary`; and the 3 T7/T8 modules `tests/research/test_t7_rebuild_orchestration`,
  `test_t7_research_rebuild`, `test_t8_independent_verification`);
- the 3 B-category ledger modules M02 moved to the synthetic ledger (`tests/research/test_canonical_reference_integrity`,
  `test_protected_ledger`, `test_research_integrity_25_9d`).

Cross-check: the 14 + 3 B = M01 `07_VERIFICATION_CONSTRAINTS.md` §1.1 (17); + 3 T7/T8 = M02 `CHECKPOINT.md` G2. The
guard's own test, `tests/safety/test_protected_paths.py`, also imports the guard but touches no protected data; it
is **run** (as in M02).

**Run list: 214 modules** (234 − 20), by package:

- `tests/adaptive` (11): test_adaptive_contracts, test_allocation_boundary, test_capital_allocation, test_data_attention, test_event_reassessment, test_event_safety, test_flags_and_governor, test_market_data_billing, test_position_thesis, test_signal_availability, test_universe_persistence
- `tests/attribution` (3): test_api_and_dashboard, test_detectors, test_engine_and_leakage
- `tests/autoresearch` (3): test_boundary_and_safety, test_pipeline_position, test_research_loop
- `tests/backtest` (10): test_accounting, test_adversarial, test_backtest_models, test_calendar, test_engine, test_execution, test_guards, test_performance, test_repository, test_robustness
- `tests/capture` (4): test_audit_25_9h, test_capture_25_9g, test_capture_failures_25_9g, test_supervisor_25_9g
- `tests/challengers` (2): test_boundary_and_adversarial, test_challenger_lifecycle
- `tests/data_access` (6): test_article_archive, test_canonical_identity_schema, test_event_hydration_order, test_model_evaluations_nullability, test_repositories, test_schema
- `tests/domain` (1): test_models
- `tests/entities` (3): test_entity_repository, test_relationships, test_resolver
- `tests/events` (5): test_canonical_identity_t4, test_collection_timestamp_td36, test_event_repository, test_extractor, test_td35_stage1_timestamp_preservation
- `tests/execution` (10): test_gateway_conformance, test_ibkr_adversarial, test_venue_session, test_adversarial, test_orchestration, test_phase16_governance, test_phase16_live_safety, test_phase17_intake, test_safety_and_boundary, test_validation_and_recovery
- `tests/experiments` (3): test_engine_and_safety, test_experiment_models, test_pipeline_position
- `tests/features` (2): test_features, test_intraday_features_25_9f
- `tests/fusion` (2): test_blocking_determinism, test_fusion_engine
- `tests/impact` (6): test_anchoring, test_impact_engine, test_label_readiness, test_pit_study, test_polygon_connector, test_session_labels
- `tests/marketdata` (5): test_bars, test_candle_availability, test_price_basis, test_quotes_and_freshness, test_separation_and_safety
- `tests/memory` (2): test_experience, test_patterns_and_leakage
- `tests/modeling` (8): test_edge_diagnostic, test_first_baseline, test_inference, test_model_quality_gate, test_modeling, test_research_harness, test_v4_baseline, test_walk_forward
- `tests/news` (4): test_deduplication, test_ingestion, test_news_repository, test_normalizer
- `tests/outcomes` (6): test_dashboard_outcomes, test_leakage, test_measurement, test_measurement_correctness, test_outcome_method_v2, test_pipeline
- `tests/paper` (8): test_adversarial, test_clock_and_freshness, test_comparison, test_controls_and_reconciliation, test_executor, test_paper_models, test_recovery_and_persistence, test_session
- `tests/pointintime` (1): test_view
- `tests/portfolio` (9): test_analytics, test_constraints, test_edge_cases, test_exposure, test_portfolio_models, test_risk_engine, test_service, test_sizing, test_valuation
- `tests/providers` (1): test_registry_adapter
- `tests/research` (2): test_research_dataset, test_td29_td30_remediation
- `tests/safety` (6): test_execution_perimeter, test_loss_limit, test_portfolio_and_capture, test_protected_paths, test_stage_scripts_db, test_workflow_safety
- `tests/scripts` (31): test_archive_aware_scanning, test_archive_durability, test_backfill_article_entities, test_build_event_studies, test_build_pit_labels, test_build_research_observations, test_cache_price_candles, test_cache_price_candles_coverage, test_cache_refresh_horizon, test_compute_features, test_compute_features_archive, test_event_retention, test_feature_point_in_time, test_fuse_events, test_migrate_news_to_canonical, test_migrate_registries_to_canonical, test_pipeline_fail_closed, test_populate_events, test_publication_hardening, test_run_execution_risk_verdict, test_run_ibkr_risk_verdict, test_run_pit_baseline, test_td35_b4_b5_remediation, test_td35_manifest_v2, test_td35_scope_b_publication, test_td35_scope_c_fusion_gate, test_td35_stage2_run_ledger, test_train_models, test_train_walk_forward, test_training_label_purge, test_validate_d20_reversal
- `tests/signals` (7): test_confidence_semantics, test_signal_engine, test_signal_evaluation, test_signal_models, test_signal_output_consistency, test_strategy_and_validation, test_supersession_order
- `tests/` (45): test_alpha_vantage_news_collector, test_api_collector, test_backtest_engine, test_check_registry_collisions, test_company_detector, test_confidence_engine, test_daily_summary, test_dashboard, test_dashboard_canonical_corpus, test_dashboard_challengers, test_dashboard_experiments, test_dashboard_model_status, test_dashboard_prices, test_dashboard_research, test_dashboard_signal_labels, test_dashboard_trading_loop, test_duplicate_detector, test_economic_calendar, test_email_notifier, test_event_detector, test_event_fusion, test_finnhub_news_collector, test_fred_connector, test_google_news_sources, test_impact_engine, test_market_data, test_market_instruments, test_news_cleaner, test_news_database, test_pipeline_core, test_portfolio_history, test_portfolio_simulator, test_recommendation_engine, test_recommendation_log, test_risk_score, test_rss_collector, test_sector_aggregator, test_sector_detector, test_sentiment_engine, test_source_credibility, test_ticker_detector, test_time_decay, test_time_horizon_classifier, test_upgrade_downgrade_tracker, test_web_scraper
- `tests/trading` (8): test_audit_25_5, test_end_to_end_paper, test_execution_readiness_25_9e, test_fail_safe_and_boundary, test_health_contract, test_loop_lifecycle, test_paper_validation, test_session_runner
## 3. Phase 0 — run 1 (baseline, before any M03 edit; 2026-11-20 06:46–07:04 UTC)

**214 modules, 5,928 tests ran: 7 failures, 36 errors (2 of them tearDown follow-ons), 1 skip.**

| Package | Ran | Result |
|---|---|---|
| (root) | 699 | OK (1 skip) |
| adaptive | 512 | 2 errors |
| attribution 134, autoresearch 132, backtest 300, challengers 90, data_access 145, domain 26, entities 84, events 193, experiments 83, features 120, fusion 47, marketdata 94, memory 92, news 107, outcomes 179, paper 314, pointintime 34, portfolio 273, providers 23, signals | — | OK |
| capture | 146 | 1 failure, 2 errors |
| execution | 460 | 2 failures |
| impact | 163 | 1 failure |
| modeling | 262 | 4 errors |
| research | 85 | 1 failure |
| safety | 142 | 2 failures |
| scripts | 594 | 28 errors |
| trading | 242 | 4 failures |

The 1 skip is `tests.test_rss_collector.TestRSSCollectorLive.test_live_collection_returns_articles`, a live-network
test that is skipped unless enabled manually ("enable manually when you have internet access"). It made no network
call.

### 3.1 Triage (Section 5.4) — every failure and error

**(a) M02 regressions — fixed in the repository (5 causes, 9 test ids):**

| Test(s) | Cause (M02 code) | Fix |
|---|---|---|
| `tests.execution.test_phase16_live_safety` `…rate_limit_is_distinguishable…`, `…authentication_loss_rejects…` | M02 G6 verifies the paper account before every submit; a TRANSPORT failure of that query (pacing, lost authentication) was reported as `ACCOUNT_DISABLED`, hiding a retryable `RATE_LIMITED` / `BROKER_DISCONNECTED` | `gateway.py`: the verification remembers an `IBKRError`; `submit_order` refuses with that error's own reject code and "the order was not sent". Still refused before the venue (strictness test below). |
| `tests.research.test_td29_td30_remediation` `test_verifier_imports_nothing_it_verifies` | M02 G1 imported `src.safety.protected_paths` into the independent TD-29/30 verifier, whose rule is "imports nothing from `src`" | `td29_td30_verifier.py`: a standard-library mirror of the classification and of `hermetic_guard`; a parity test asserts it classifies 36 sample paths exactly like the shared guard |
| `tests.safety.test_workflow_safety` `test_every_stage_call_names_its_database` | M02's own test read a folded `run: >` block line by line, missing the `--db` of `bootstrap_db_publication.yml` (the workflow is correct) | the test folds `>` scalars as YAML does |
| `tests.safety.test_workflow_safety` `test_no_workflow_opts_in_to_protected_tests` | M02's `tests.yml` comment NAMED the opt-in variable that its own test forbids anywhere | comment reworded (the test is kept as strict) |
| `tests.trading.test_execution_readiness_25_9e` (2), `tests.trading.test_audit_25_5` (1) | M02 QB-150 compares realized P&L **net of our fees**; the mock broker reported a constant `realizedpnl = 0` while charging commission, so every fill looked like a disagreement and the loop BLOCKED | `mock_transport.py` books commissions as realized, the convention the M02 guard implements. The guard itself is unchanged. The real IBKR convention stays UNVERIFIED (owner question O-M03-1). |

**(b) Intended M02 contract changes — test updated to assert the new safe contract (5 causes, 8 test ids):**

| Test(s) | M02 contract | Update |
|---|---|---|
| `tests.modeling.test_v4_baseline.TestRunnerGates` (4) | `run_v4_baseline.py --manifest` required (no default under `docs/recovery/`); `--source-t7` required unless `--skip-verifier` | disposable paths passed; the audit and verifier that would read them are mocked |
| `tests.scripts.test_build_event_studies` `test_dry_run_writes_nothing` (+1 tearDown follow-on) | dry runs are read-only and create no schema in the file | asserts the file is byte-identical (stronger), table absent or empty |
| `tests.scripts.test_cache_price_candles` `test_dry_run_makes_no_network_call_and_writes_nothing` (+1 tearDown follow-on) | same | same |
| `tests.scripts.test_td35_manifest_v2` `test_record_consumption_refuses_an_unattributed_report` | a dry run on a database FILE no longer creates the fusion ledger tables | the apply-path check prepares the ledger with `apply=True` on its disposable database |
| `tests.trading.test_fail_safe_and_boundary` `test_a_cycle_moves_only_the_tables_it_owns` | the M02 loss limit records `loss_limit_snapshots` at the first check | allow-list extended by exactly `loss_limit_snapshots`, `loss_limit_events` (src/execution/loss_limit.py) |

**(c) Environmental — recorded, not fixed (29 test ids):**

| Test(s) | Reason | Static substitute |
|---|---|---|
| `tests.scripts.test_td35_scope_b_publication` `test_schedules_and_concurrency_groups_are_unchanged` (23 sub-tests) | runs `git show HEAD:` and the copy has no `.git` by rule (git found no repository above the copy, so nothing outside it was read) | the same assertion checked here read-only (`git show HEAD:` + PyYAML on text): `concurrency` and `on` identical to HEAD for all 25 workflows present at HEAD except `migrate_db_to_release.yml`, which the test classifies `retired` (not checked) and whose change pre-dates M02 |
| `tests.adaptive.test_allocation_boundary`, `tests.adaptive.test_universe_persistence` (`…dry_run_by_default…`), `tests.capture.test_capture_25_9g` `test_committed_universe_is_valid_and_bounded` | need `config/*.json` (tracked universe definitions), outside the authorised copy scope | — |
| `tests.capture.test_capture_25_9g` `test_no_credential_handling_anywhere_in_capture` | needs `deploy/windows/capture_task.ps1`, excluded by rule | — |
| `tests.impact.test_label_readiness` `test_everything_present_is_ready` | needs `docs/PHASE_25_9B_PREREGISTRATION.md`, excluded by rule | — |
| `tests.capture.test_supervisor_25_9g` `test_second_supervisor_is_refused` | Windows venv launcher: `.venv\Scripts\python.exe` spawns a child interpreter; `kill()` ends the launcher and the child keeps the lock up to 30 s. The refusal assertion itself passes; only the re-acquire after kill fails. The lock code is unchanged since HEAD. | — |

**No comparison copy was needed:** every case was decided from the code and the M02 manifest.

### 3.2 Phase 0 re-runs (after the fixes)

| Run | Modules | Ran | Result |
|---|---|---|---|
| 2 (2026-11-20) | the 15 affected modules + new `tests.safety.test_m03_regression_fixes` | 437 | 2 failures, 27 errors = exactly the 29 (c) ids above; every (a)/(b) passes |
| 3 | `tests/trading`, `tests/execution` (top level), `tests/paper`, `tests/safety`, `tests.capture.test_capture_25_9g` | 1,082 | only the 2 (c) capture errors |
| 4 | all of `tests/execution` (incl. `ibkr/`), `tests/backtest`, `tests/portfolio` | 1,033 | OK |

New test module: `tests/safety/test_m03_regression_fixes.py` (8 tests). It covers rate-limited and
lost-authentication verification (refused before the venue, real reject code), a non-paper answer (still
`ACCOUNT_DISABLED`), a healthy session (still submits), mirror/guard parity on 36 paths, the hermetic refusal
(raises before opening), a synthetic ledger (still read), and "imports nothing from `src`".

**Phase 0 verdict: no (a) regression remains.** Phases 1–2 started after run 4.

## 4. Phase 4 — final regression (Section 10.2)

Same procedure, the same module list **plus the five M03 modules** (`tests/safety/test_m03_regression_fixes.py`,
`test_m03_writers.py`, `test_m03_data_correctness.py`, `test_table_owners.py`, `test_data_health_report.py`):
**219 modules** (234 + 5 new = 239 found, minus the 20 protected-touching modules). Command per package as in §1.

### 4.1 Final run 1 (2026-11-29, copy `_m03_verify61129T160217Z`, 750 files, `problems: []`, copy deleted)

**219 modules, 6,045 tests, 1 skip.** 23 packages OK; failures/errors in 7 packages:

| Test | Class | Cause | Disposition |
|---|---|---|---|
| `tests.scripts.test_td35_scope_b_publication` `test_schedules_and_concurrency_groups_are_unchanged` (23 sub-tests) | (c) | no `.git` in the copy (as Phase 0) | recorded; the triggers and concurrency of all 25 changed workflows were checked equal to HEAD statically |
| `tests.adaptive.test_allocation_boundary` / `test_universe_persistence` `…dry_run_by_default…` (2), `tests.capture.test_capture_25_9g` `test_committed_universe_is_valid_and_bounded` | (c) | `config/*.json` outside the copy scope (as Phase 0) | recorded |
| `tests.capture.test_capture_25_9g` `test_no_credential_handling_anywhere_in_capture` | (c) | `deploy/` excluded (as Phase 0) | recorded |
| `tests.impact.test_label_readiness` `test_everything_present_is_ready` | (c) | `docs/` excluded (as Phase 0) | recorded |
| `tests.marketdata.test_price_basis` `test_the_benchmark_is_checked_too` | **M03 regression** | QB-068 moved the benchmark to the incremental plan; the plan measured its overlap from the recorded coverage end, which can lie past the last bar actually returned, so a split restatement compared no stored session and 2 new-basis bars were stored beside the old basis (fail-open). The same latent gap existed for instruments. | **fixed in code**: `plan_daily_fetch` anchors the overlap at the last stored session (`scripts/cache_price_candles.py`); new test `test_the_overlap_reaches_stored_bars_when_coverage_runs_past_the_data` |
| `tests.scripts.test_cache_price_candles` `test_second_call_with_same_anchors_is_fully_cached` | (b) M03 contract | the cache now asks the connector for a fetch WITH its outcome (`fetch_daily_result`); a bare `MagicMock` returned a mock for it | test double returns `FetchResult(True, [], "ok_empty")` (the new contract) |
| `tests.attribution.test_engine_and_leakage` `test_every_write_targets_an_attribution_table` | test bug (M03) | M03's own upsert normalisation rewrote `DO UPDATE SET` to a token that still contained `UPDATE`, so the parser read `_set` as a table | normalised to `ON_CONFLICT_UPSERT_SET` (also in `tests/memory/test_patterns_and_leakage.py`); the check is unchanged otherwise |
| `tests.attribution.test_engine_and_leakage` `test_no_earlier_pipeline_script_reads_the_attribution_tables`, `tests.outcomes.test_leakage` `test_no_earlier_pipeline_script_reads_the_outcome_tables` | (b) M03 contract | the new read-only `scripts/data_health_report.py` reads `error_attributions` / `outcome_measurements` to report them; it feeds no stage | a narrow, named exemption for that one file, **only** while it opens the database with `open_pipeline_db(args.db, apply=False…)` and `PRAGMA query_only = ON` and contains no `apply=True`; any other script reading those tables still fails |

The Phase 0 supervisor timing case (`test_second_supervisor_is_refused`) passed in this run. **No M02 (a)
regression appeared.** After the fixes the affected modules were re-run (run 10: 7 modules, 214 tests, OK).

### 4.2 Final run 2 (2026-11-29, after the run-1 fixes; copy deleted, `problems: []`)

**219 modules, 6,048 tests.** Failures/errors: exactly the 29 Phase 0 (c) ids (23 `test_td35_scope_b_publication`
sub-tests without `.git`; 2 adaptive and 1 capture needing `config/`; 1 capture needing `deploy/`; 1 impact needing
`docs/`; the Windows-launcher supervisor timing case, which failed again in this run). **No (a) or (b) failure.**

### 4.3 Independent review (Section 10.3) and the re-runs after its fixes

The review subagent (read-only, Section 3 verbatim) reported 17 findings; each was re-verified against the code
(disposition in `00_MISSION_REPORT.md` §8). The code fixes changed two older fixtures, both (b) intended contract
changes:

| Test | Why it changed | Update |
|---|---|---|
| `tests.marketdata.test_price_basis` `test_a_refetch_is_idempotent`, `test_a_consistent_incremental_fetch_extends_the_series` | a day bar is now final only once its extended-hours volume is (QB-062 review fix); the fixture used midnight UTC — before that moment — as "now" | fixture "now" = the same moment + 12 h (`FINAL`) |
| `tests.scripts.test_td35_manifest_v2` (3 failures, 1 error) | a missing archive directory now suspends retention deletions (QB-042 review fix); the test mocked the archive's contents but not its completeness | `incomplete_reasons` mocked together with `contains` |

Run 11 (the modules the review fixes touch: 5 safety, 5 scripts, the two news modules and all of `tests/outcomes`,
`impact`, `marketdata`, `data_access`, `portfolio`, `backtest`): 1,500 tests; failures = the two fixtures above + the
known (c) `test_everything_present_is_ready`. Run 12 (the two updated modules): 56 tests, OK.

### 4.4 Final run 3 (2026-11-29, after the review fixes — the final regression; copy deleted, `problems: []`)

**219 modules, 6,065 tests.** Failures/errors: the 29 Phase 0 (c) ids (as in run 2, including the supervisor timing
case) **plus 2**:

| Test | Class | Cause | Disposition |
|---|---|---|---|
| `tests.scripts.test_td35_stage2_run_ledger` `TestT1Atomicity.test_failure_after_retention_deletion`, `TestEndToEndPersistence.test_retention_still_removes_obsolete_links` | (b) M03 contract (review fix QB-042) | the fixture database lives in a temp folder with no `archives/` beside it; a missing archive directory now suspends every "article gone" deletion, so the expected deletion did not happen | the shared `Fixture.setUp` creates an empty `archives/` directory (genuine "nothing archived yet") |

No production code changed after run 3 — only that fixture. Run 13 (2026-11-30: `test_td35_stage2_run_ledger`,
`test_td35_manifest_v2`, `test_event_retention`, `test_archive_aware_scanning`, `test_pipeline_fail_closed`,
`tests.events.test_td35_stage1_timestamp_preservation`, `test_collection_timestamp_td36`): 226 tests, **OK**.

**Final verdict (Section 10.2): every failure is classified; no (a) regression remains.** The only remaining
failures are the 29 environmental (c) ids of Phase 0, which cannot run in a copy without `.git`, `config/`,
`deploy/` and `docs/` (and one Windows launcher timing case).
