# Findings K+M

Auditor: M01 domain K (data architecture/schema/migrations/repositories/transactions) + domain M (documentation alignment).
Mode: read-only static; working tree on branch `fix-historical-retention` (HEAD f224abc, 193 porcelain entries at start excluding protected paths). Nothing executed from the project; no test run; no DB opened.
Helper scripts (stdlib, `python -I`, text-only, protected paths skipped): `tmp_km/scan.py` (regex SQL-pattern inventory), `tmp_km/ddl.py` (CREATE TABLE body extraction + drift check). Plus `tmp_km/writers.py` and `tmp_km/assemble.py` (assembled this file). All deleted at the end.

## Files read
- src/data_access/model_schema.py:1-266 (full)
- docs/quanonic/DOCUMENTATION_MISSION_REPORT_2026_11_17.md:60-159
- docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:1-98, grep of 636-663
- Text-scan (no full read) of every .py under src/, scripts/, tests/, root for: CREATE TABLE, REFERENCES/FOREIGN KEY, PRAGMA foreign_keys/journal_mode, busy_timeout/timeout=, BEGIN, DROP TABLE, ALTER TABLE, DELETE FROM, INSERT OR REPLACE/IGNORE, ON CONFLICT, CREATE UNIQUE INDEX.
- src/outcomes/pipeline.py:440-569
- src/impact/pit_study.py:470-569
- src/modeling/inference.py:255-279, 410-482; src/modeling/engine.py:308-314 (grep context)
- scripts/generate_signals.py:115-193; src/signals/strategy.py:145-190 (grep context)
- src/data_access/signal_repository.py:90-224
- src/data_access/research_schema.py:1-92
- scripts/compute_features.py:340-419
- scripts/build_research_observations.py:255-374
- scripts/train_models.py:285-356, 520-554, 715-759
- scripts/fuse_events.py:200-260, 360-529
- scripts/cache_price_candles.py:296-400
- scripts/build_anchor_v2_labels.py:1-60
- scripts/audit_research_integrity.py:76-90, 228-262, 278-290, 448-470
- src/data_access/event_repository.py:160-294
- src/data_access/execution_repository.py:255-330; src/data_access/execution_schema.py:270-280
- src/execution/adapters/ibkr/mapper.py:255-299
- src/data_access/portfolio_repository.py:240-262, 360-380; src/portfolio/risk_engine.py:125-130; src/portfolio/service.py:420-436
- src/autoresearch/governance.py:140-165, 255-290; src/data_access/autoresearch_schema.py:21-30, 279-284
- src/data_access/schema.py:50-84; canonical_identity_schema.py:262-330; pipeline_consumption_schema.py:40-50; pipeline_runs_schema.py:66-76
- src/pipeline/fusion_input_gate.py:265-301 (grep context)
- scripts/migrate_news_to_canonical.py:38-52
- docs/TECHNICAL_DEBT_REGISTER.md:2018-2040 (+ grep of TD-02/09/10/27 headings)
- docs/quanonic/OPERATIONS_AND_RUNBOOKS.md:1-115; PROJECT_STATUS_AND_ROADMAP.md:1-95; SIGNALS_OUTCOMES_AND_ATTRIBUTION.md:50-62 (+grep); SYSTEM_ARCHITECTURE.md:210-230; DEVELOPER_SETUP_AND_ENVIRONMENT.md / TESTING_AND_QUALITY_ASSURANCE.md / quanonic README.md (grep only)
- README.md:1-32, 96-110 + heading grep
- .github/workflows: pipeline.yml / daily.yml / tests.yml (grep of run/cron/trigger lines); `git show HEAD:` of all 26 committed workflows (grep for --clobber and cron only)
- tests (grep only, not run): test_protected_ledger.py, test_research_integrity_25_9d.py, test_model_evaluations_nullability.py, test_canonical_identity_schema.py, test_build_pit_labels.py, test_signal_output_consistency.py, test_price_basis.py, test_outcome_method_v2.py, test_leakage.py
- Helper `tmp_km/writers.py`: text map of INSERT/UPDATE/DELETE target tables per file (src/, scripts/).

## Mandatory check coverage
| Check | Items | Result |
|---|---|---|
| K: catalogue vs code (>=20 tables incl. critical) | KM-01, KM-02, KM-03 | counts reproduce; 40+ tables' keys sampled; one drift |
| K: 9 FK declarations / PRAGMA foreign_keys per connection | KM-04 | 7 clauses; no production connection enables FKs |
| K: missing FKs vs orphan checks (TD-27) | KM-05 | checker unscheduled, non-gating |
| K: unique indexes / natural keys / OR REPLACE-IGNORE inventory | inventory, KM-08, KM-12, KM-14, KM-15, KM-28b | table above |
| K: non-additive migrations | inventory, KM-07, KM-28e | 1 forward rebuild; rollback helper; artifact/recovery DELETEs |
| K: schema drift between modules | KM-03 | event_evidence only |
| K: transaction boundaries / partial failure | Transaction notes, KM-07, KM-28f | stages internally atomic; publish after partial run |
| K: concurrency (WAL, busy_timeout, writers) | KM-06 | WAL only in capture |
| K: repository vs raw-SQL contracts | KM-16, KM-09 | multi-writer tables listed |
| K: research-correctness of rewrites | KM-08, KM-09, KM-10, KM-11 | |
| K: protected-path defaults / dry-run writes | KM-13 | S0 |
| M: contradiction #1 workflows 26+1 | KM-18 | confirmed |
| M: #2 --clobber committed | KM-19 | confirmed |
| M: #3 duplicate names / identical files | KM-20 | confirmed |
| M: #4 DECISION_STUMP | KM-21 | confirmed |
| M: #6 model_evaluations rebuild | KM-07 | doc accurate |
| M: #7 9 REFERENCES / 2 PRAGMA | KM-04 | doc wrong (7 / 0 production) |
| M: #9 CI reads ledger | KM-22 | confirmed (count not re-done) |
| M: #10 README stops at Phase 17 | KM-23, KM-24 | confirmed + wrong claims + unsafe steps |
| M: #14 artifacts not transferred | KM-26 | protected |
| M: #5, #8, #11, #12, #13, #15 | not in K/M scope | see Not verifiable |
| M: opt-in/unimplemented shown as active | KM-17, KM-21, KM-27 | |
| M: unsafe runbooks | KM-24, KM-25 | root README unsafe; quanonic runbooks safe with S3 gap |

## INSERT OR REPLACE / OR IGNORE inventory
Source: text scan, tests excluded. 136 `INSERT OR REPLACE` sites and 44 `INSERT OR IGNORE` sites (code lines, not docstrings). Effect: OR REPLACE = on a conflict with ANY PK/UNIQUE constraint SQLite deletes the existing row(s) and inserts the new one (new rowid; unsupplied columns revert to defaults; a NOT NULL violation is replaced by the column default when one exists). OR IGNORE = the conflicting row is silently skipped; SQLite applies the IGNORE algorithm to UNIQUE, PRIMARY KEY, NOT NULL and CHECK violations (not to FOREIGN KEY), so invalid rows can also vanish without error.
Per-site effect analysis for the critical tables is in the KM items; the rest are classified "replace = last-writer-wins on PK" (Effect A) or "ignore = first-writer-wins, later differing content silently discarded" (Effect B).

### INSERT OR REPLACE (Effect A unless noted)
| file:line | table | note |
|---|---|---|
| src/adaptive/corpus_versioning.py:405,430,455,489 | corpus_versions, research_snapshots, recovery_runs, recovery_provenance | registry rows overwritten on re-registration |
| src/adaptive/request_ledger.py:503 | adaptive_market_data_exchange_usage | |
| src/attribution/pipeline.py:343,382,421 | error_attributions, attribution_evidence, attribution_review_queue | |
| src/autoresearch/audit.py:57 | autoresearch_audit | audit table via REPLACE (KM-15) |
| src/autoresearch/candidates.py:140; cycle.py:431,774; governance.py:156,275; hypotheses.py:353; observations.py:561; prioritization.py:272; questions.py:292; queue.py:73 | autoresearch_* | governance.py:275 `autoresearch_window_usage` id includes a timestamp -> effectively append; governance.py:156 protected_windows -> KM-15 |
| src/capture/runner.py:774 | capture_ticks | capture store (protected DB, code only) |
| src/challengers/evaluation.py:568,586; registry.py:314; workflow.py:78,122 | challenger_runs, challenger_results, challengers, challenger_audit, challenger_queue | challenger_audit via REPLACE |
| src/data_access/backtest_repository.py:77-295 (12 sites) | backtests, backtest_runs, simulated_orders, simulated_fills, backtest_trades, backtest_equity, backtest_metrics, backtest_attribution, backtest_drawdowns, backtest_warnings, backtest_errors, backtest_risk_events | |
| src/data_access/entity_repository.py:54,85,115,163,190,219 | entity_aliases, entity_identifiers, entity_mentions, entity_relationships, entity_identity_changes, entity_sector_classifications | identity_changes is a history table written with REPLACE |
| src/data_access/event_repository.py:181,205,210,244,252,281 | events, event_participants, event_evidence(x2), article_event_links, event_corrections | events: re-extraction overwrites |
| src/data_access/execution_repository.py:103,133,174,185,196,316,600 | brokers, broker_accounts, broker_capability, broker_health, broker_instrument_mapping, execution_fills, execution_controls | execution_fills -> KM-14 |
| src/data_access/governance_repository.py:153,333,365,461,550,562,615 | readiness_assessments, session_day_state, trade_outcomes, missed_trades, system_health_readings, execution_metrics, environment_comparisons | |
| src/data_access/news_repository.py:72,156,339 | raw_articles, news_articles, ingestion_checkpoints | |
| src/data_access/paper_repository.py:86-439 (11 sites) | paper_accounts, paper_control_actions, paper_sessions, paper_orders, paper_fills, paper_snapshots, paper_latency, paper_health, paper_reconciliations, paper_alerts, paper_checkpoints | |
| src/data_access/portfolio_repository.py:66,94,158,203,215,258,279,377 | portfolios, positions, portfolio_state_snapshots, allocation_proposals, allocation_changes, risk_decisions, risk_violations, order_intents | risk_decisions / order_intents -> KM-15 |
| src/data_access/repositories.py:32,54,76,111,133,183 | exchanges, sectors, companies, securities, instruments, news_sources | parents of the only enforced-by-declaration FKs (schema.py) |
| src/data_access/signal_repository.py:78,163,197,210 | signal_strategies, signals, signal_contributions, signal_suppressions | signals guarded by SignalHistoryConflict (working tree only, KM-17) |
| src/data_access/walk_forward_schema.py:129 | walk_forward_runs | |
| src/experiments/api.py:220; engine.py:901,957,975 | experiment_artifacts, experiments, experiment_runs, experiment_results | |
| src/impact/pit_study.py:530,532 | pit_event_labels, pit_event_baselines | labels guarded, baselines not -> KM-11 |
| src/marketdata/repository.py:135 | market_data_cycles | |
| src/memory/api.py:301; experience.py:415; patterns.py:428,461 | memory_snapshots, trading_experiences, memory_patterns, memory_pattern_evidence | |
| src/modeling/inference.py:462 | predictions | uuid ids: REPLACE never fires -> KM-12 |
| src/outcomes/pipeline.py:520 | outcome_measurements | guarded by a pre-read in the working tree only -> KM-10, KM-17 |
| src/portfolio/constraints.py:184,193 | risk_constraint_sets, risk_constraints | |
| scripts/build_anchor_v2_labels.py:138 | research_labels | D20-adjacent label builder (code only; protected labels not opened) |
| scripts/build_event_studies.py:128,153,169,179 | event_studies, event_study_returns/_volume/_volatility | |
| scripts/build_research_observations.py:262 | research_observations | deterministic obs id; row rewritten each run |
| scripts/cache_price_candles.py:323,335 | price_cache_vintage_checks, price_cache_requests | |
| scripts/compute_features.py:394 | research_features | DELETE own source + REPLACE -> KM-08 |
| scripts/evaluate_signals.py:100,121 | signal_outcomes, signal_evaluations | |
| scripts/fuse_events.py:240,258,323,337,349,358 | canonical_events, canonical_event_participants, fusion_decisions, fusion_contradictions, fusion_timeline, fusion_review_cases | derived view; column lists match the DDL (17 cols canonical_events); inside one explicit transaction |
| scripts/rebuild_t7_research_database.py:890,899,910,920 | t7_* provenance | isolated artifact builder (protected artifact; code only) |
| scripts/research_f6b.py:926; research_f6c.py:1058; research_f6d.py:931 | research_candidate_results | frozen research executions |
| scripts/train_models.py:297,316,341 | trained_models, model_evaluations, model_baseline_comparisons | uuid trained_model_id; comparisons deleted+rewritten per evaluation_id |
| scripts/validate_d20_reversal.py:225 | experiments | D20 script (code only) |

### INSERT OR IGNORE (Effect B unless noted)
| file:line | table | note |
|---|---|---|
| src/news_database.py:158 | articles | legacy store; dedup by unique key |
| src/adaptive/allocation_repository.py:44,70; event_thesis_repository.py:84,142,171; repository.py:63,92,117,137,166; request_ledger.py:476; thesis_repository.py:48,88,122 | adaptive_* | content-derived ids by design (docstring event_thesis_repository.py:28-29) -> idempotent, acceptable |
| src/capture/runner.py:833,850 | capture_quote_samples, capture_archive_log | |
| src/capture/universe.py:186,193,196,199 | exchanges, companies, securities, instruments | reference rows: first writer wins |
| src/data_access/event_repository.py:214,217 | event_instruments, event_sectors | |
| src/data_access/execution_repository.py:305,332,345,355,366 | order_state_history, execution_events, execution_errors, execution_audit, reconciliation_records | |
| src/data_access/governance_repository.py:217,496 | session_events, execution_journal | |
| src/data_access/news_repository.py:230 | article_entities | |
| src/data_access/paper_repository.py:375,420 | paper_events, paper_control_actions | paper_control_actions written BOTH with REPLACE (:138) and IGNORE (:420) |
| src/events/identity.py:507 | canonical_event_aliases | |
| src/experiments/templates.py:89 | hypothesis_families | |
| src/impact/pit_study.py:543 | pit_label_revisions | |
| src/marketdata/intraday.py:507 | price_candle_cache | |
| src/marketdata/repository.py:108 | market_data_bars | |
| src/trading/repository.py:166 | trading_cycles | |
| scripts/backfill_article_entities.py:211 | article_entities | |
| scripts/cache_price_candles.py:375,391 | price_candle_vintages, price_candle_cache | first-writer-wins by design; returned counts overstate writes (KM-28a) |
| scripts/fuse_events.py:264 | canonical_event_reports | |
| scripts/run_pit_baseline.py:155 | canonical_event_reports | isolated artifact |

## FK and PRAGMA inventory
REFERENCES / FOREIGN KEY clauses in executable DDL (src/, scripts/, root): **7**, not 9.
| # | file:line | child -> parent |
|---|---|---|
| 1 | src/data_access/schema.py:58 | companies.sector_id -> sectors(sector_id) |
| 2 | src/data_access/schema.py:68 | securities.company_id -> companies(company_id) |
| 3 | src/data_access/schema.py:79 | instruments.security_id -> securities(security_id) |
| 4 | src/data_access/schema.py:80 | instruments.exchange_id -> exchanges(exchange_id) |
| 5 | src/data_access/canonical_identity_schema.py:273-274 | canonical_event_aliases.transition_id -> canonical_event_transitions(transition_id) |
| 6 | src/data_access/pipeline_consumption_schema.py:46 | pipeline_run_consumption.consumed_run_id -> pipeline_runs(run_id) |
| 7 | src/data_access/pipeline_runs_schema.py:73 | pipeline_run_staging.run_id (PK) -> pipeline_runs(run_id) |
Other textual "REFERENCES" hits are comments/docstrings (autoresearch_schema.py:17, backtest_schema.py:36, experiment_schema.py:12,19, fusion_schema.py:81, memory_schema.py:22, paper_schema.py:33).

`PRAGMA foreign_keys` in non-test code: only src/data_access/model_schema.py:137 (read), :140 (`=OFF`), :184 (`=ON`, restores the caller's prior state, only if it was ON). canonical_identity_schema.py:321 is a comment. **No connection factory in src/ or scripts/ sets `PRAGMA foreign_keys=ON`.** Tests set it at tests/data_access/test_canonical_identity_schema.py:571 and tests/data_access/test_model_evaluations_nullability.py:337.
`PRAGMA journal_mode=WAL`: only scripts/run_capture.py:118 (capture store). Pipeline DB uses default rollback journal.
`BEGIN` explicit: src/data_access/model_schema.py:142 (BEGIN IMMEDIATE), src/pipeline/run_ledger.py:149, scripts/fuse_events.py:428.

## Non-additive migration inventory
| file:line | operation | note |
|---|---|---|
| src/data_access/model_schema.py:106-185 | DROP TABLE model_evaluations + rebuild + RENAME | documented exception; guarded by row-count check and scoped foreign_key_check; idempotent |
| src/data_access/canonical_identity_schema.py:321-325 | DROP TABLE IF EXISTS x3 | rollback helper, not a forward migration |
| ALTER TABLE ADD COLUMN (additive) | capture/schema.py:221, autoresearch_schema.py:61, experiment_schema.py:65,72, challenger_schema.py:70, outcome_schema.py:221, trading_loop_schema.py:74, recommendation_log.py:117 | 7 statement sites under src/data_access (6) + capture + recommendation_log; doc says "10 such statements under src/data_access/" |

## Transaction-boundary notes
- Connection factories: there is **no shared connection factory**. 75 source files open SQLite directly; every pipeline stage does `sqlite3.connect(args.db)` (e.g. scripts/fuse_events.py:409, compute_features.py:422, build_research_observations.py:332, train_models.py:594, cache_price_candles.py:457, populate_events.py:537, predict.py:115, generate_signals.py:262, measure_outcomes.py:113) with Python's default 5 s busy timeout, default (legacy implicit-BEGIN) isolation, rollback journal, foreign_keys OFF. Only scripts/run_capture.py:110-119 sets `timeout=30`, `journal_mode=WAL`, `busy_timeout=30000` (capture store); capture_report.py:136 / capture_status.py:98 open read-only with timeout=10.
- Commit boundaries per pipeline stage (text scan, lines read where cited):
  - fuse_events.py: explicit `BEGIN` at :428; gate admission, report load, consumption record and persist() share ONE transaction; commit only in persist() :364; every refusal path rolls back (:433-434, :450, :475-476, :526-527). Atomic. Read 200-260, 360-529.
  - build_research_observations.py: all observations persisted then one `conn.commit()` at :370 (single implicit transaction; a crash mid-loop rolls back everything). Read 255-374.
  - compute_features.py: single commit at :551 (not read in full).
  - train_models.py: walk-forward path persist()+persist_walk_forward() then commit :546-550; single-split path persist()+persist_predictions() where `save_predictions` itself commits (src/modeling/inference.py:480) -> model, evaluation and predictions commit together. Read 285-356, 520-554, 715-759.
  - outcomes `save()` (src/outcomes/pipeline.py:492-561): all rows + revisions then one commit :560.
  - pit_study.persist (src/impact/pit_study.py:519-558): no commit; caller (build_pit_labels.py:174) commits.
  - signal_repository.save(commit=True) commits per signal (src/data_access/signal_repository.py:213-214) unless the caller passes commit=False.
  - cache_price_candles.py: four commit points (:135, :152, :531, :569) -> per-instrument commits (partial runs persist partially, by design for a cache).
  - populate_events.py: :540, :640, :732 ("the only commit of stage output") with rollback :734.
  - archive_old_articles.py: DELETE in chunks then commit :333 / rollback :335.
  - model_schema._relax_beats_all_baselines: `conn.commit()` at :138 commits WHATEVER the caller had pending before opening `BEGIN IMMEDIATE` (side effect on caller transaction; only on a database that still needs the migration).

## Schema catalogue reproduction
`tmp_km/ddl.py` reproduces the catalogue headline exactly: 227 CREATE TABLE declarations, 225 distinct names, 44 files. Multi-declared: `canonical_event_reports` (fusion_schema.py:83 and scripts/run_pit_baseline.py:151, same columns) and `event_evidence` (event_repository.py:86 has 7 columns; scripts/run_pit_baseline.py:158 has 2 columns and no PK/UNIQUE). Only declaration without PK or UNIQUE: run_pit_baseline.py:158 `event_evidence`.


## KM-01 | Schema catalogue headline reproduces exactly (227 declarations / 225 names / 44 files)
- domain: K
- source_refs: docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:88-98; src/data_access/*_schema.py; scripts/run_pit_baseline.py:151-158
- status: RESOLVED-SINCE-REPORT (doc claim holds against the working tree; nothing to fix)
- evidence_label: CONFIRMED (code)
- evidence: tmp_km/ddl.py over src/, scripts/, root *.py
- quote: "227 table declarations in 44 source files (225 distinct names; ..."
- failure_scenario: none; the headline matches.
- severity: S3
- root_cause_hint: n/a
- depends_on / downstream_effects: KM-02, KM-03
- owner_gate: none
- proposed_fix: none
- closure_criterion: n/a
- required_tests: optional static test regenerating the counts from source text (AST of string literals) and diffing the doc.

## KM-02 | Catalogue vs code sample (>=20 tables incl. critical): keys match; catalogue hides that version columns are not in the keys
- domain: K
- source_refs: DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md §6; src/data_access/research_schema.py:41-91; pit_schema.py:64-163; outcome_schema.py:71-254; model_schema.py:70-253; signal_schema.py:46-149; fusion_schema.py:49-153; price_cache_schema.py:47-122; portfolio_schema.py:55-253; event_repository.py:51-140; news_schema.py:41-85; canonical_identity_schema.py:262-282; schema.py:52-82
- status: RESOLVED-SINCE-REPORT (no PK mismatch in the sample; doc gap recorded as S3)
- evidence_label: CONFIRMED (code)
- evidence: sampled PKs (grep of the schema modules): research_observations(observation_id); research_features(observation_id, qualified_name); research_labels(observation_id, name); pit_event_labels(observation_id, label_definition, window_name); pit_event_baselines(observation_id, study_version); pit_label_revisions(+recomputed_digest); outcome_measurements(subject_kind, subject_id, horizon, method_version); outcome_measurement_revisions(+revision); trained_models(trained_model_id); model_evaluations(evaluation_id); model_baseline_comparisons(evaluation_id, baseline_name, metric_name); predictions(prediction_id); signals(signal_id) with signal_identity_hash NOT NULL, indexed, NOT unique; signal_contributions(signal_id, prediction_id); signal_suppressions(signal_id, reason); canonical_events(canonical_event_id); canonical_event_participants(cid, entity_id, role); canonical_event_reports(cid, report_id); fusion_decisions/contradictions/timeline/review_cases (single text id); price_candle_cache(instrument_id, interval, timestamp); price_candle_vintages(+vintage_id); price_cache_requests(instrument_id, interval, range_start, range_end); events(event_id); event_evidence(event_id, article_id); article_event_links(article_id, event_id, relation); positions(position_id); risk_decisions(decision_id); risk_violations(decision_id, constraint_id, scope, applies_to); order_intents(intent_id); news_articles(article_id); raw_articles(raw_id); companies/securities/instruments (FKs; instruments UNIQUE(exchange_id, ticker)). Column counts were not compared row by row (the catalogue calls them approximate).
- quote: research_schema.py:76 `PRIMARY KEY (observation_id, qualified_name)`; :89 `PRIMARY KEY (observation_id, name)`
- failure_scenario: a reader of the catalogue can assume `feature_version` / `label_version` let versions coexist; they cannot (KM-08, KM-09).
- severity: S3
- root_cause_hint: catalogue generated from PK text only
- depends_on / downstream_effects: KM-08, KM-09
- owner_gate: none
- proposed_fix: add a "version in key?" column for versioned tables.
- closure_criterion: catalogue states, per versioned table, whether the version participates in the key.
- required_tests: none (doc).

## KM-03 | Schema drift: `event_evidence` declared twice with different shapes
- domain: K
- source_refs: src/data_access/event_repository.py:86-95; scripts/run_pit_baseline.py:151-160
- status: IMPLEMENTED-OPT-IN (the 2-column copy exists only in the isolated pit-baseline-v1 artifact builder; disclosed in catalogue §6)
- evidence_label: CONFIRMED (code)
- evidence: ddl.py: event_repository.py:86 has 7 columns + PK(event_id, article_id); run_pit_baseline.py:158 has 2 columns and no PK/UNIQUE (the only declaration in the tree without any key). `canonical_event_reports` re-declaration is column-identical.
- quote: ddl.py "event_evidence DRIFT ... - ['excerpt','is_syndicated','published_at','source_id','source_name']"
- failure_scenario: EventRepository code run against a pit-baseline-v1 artifact gets a no-op CREATE IF NOT EXISTS, then fails on the missing columns; duplicate (event_id, article_id) rows are possible in the artifact.
- severity: S3
- root_cause_hint: artifact builder re-declares a subset instead of reusing the schema module
- depends_on / downstream_effects: none for the production DB
- owner_gate: none
- proposed_fix: rename the artifact table or reuse the canonical DDL; add PK(event_id, article_id).
- closure_criterion: one DDL per table name, or the copy is renamed.
- required_tests: temp-dir test building a pit-baseline artifact from a synthetic source and asserting table_info matches or the name differs.

## KM-04 | FK inventory: 7 executable REFERENCES clauses (docs say 9); no production connection enables `PRAGMA foreign_keys`
- domain: K (count is also an M issue)
- source_refs: src/data_access/schema.py:58,68,79,80; canonical_identity_schema.py:273-274; pipeline_consumption_schema.py:46; pipeline_runs_schema.py:73; model_schema.py:133-184; DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:661; DOCUMENTATION_MISSION_REPORT_2026_11_17.md:86,138; TECHNICAL_DEBT_REGISTER.md:2018-2036
- status: CONFIRMED-DEFECT (doc count and "2 places" wrong; enforcement absence = open TD-27)
- evidence_label: CONFIRMED (code)
- evidence: case-insensitive scan of src/, scripts/, root *.py: 7 REFERENCES in SQL; all other hits are prose (autoresearch_schema.py:17, backtest_schema.py:36, experiment_schema.py:12,19, fusion_schema.py:81, memory_schema.py:22, paper_schema.py:33). Non-test `PRAGMA foreign_keys=ON` occurs once, model_schema.py:184, and only restores a caller that already had it on; canonical_identity_schema.py:321 is a comment. Tests enable it: tests/data_access/test_canonical_identity_schema.py:571, tests/data_access/test_model_evaluations_nullability.py:337.
- quote: catalogue :661 "only 9 `REFERENCES` clauses exist across all schema code, and `PRAGMA foreign_keys = ON` appears in 2 places. [VERIFIED]"
- failure_scenario: an `instruments` row with unknown `security_id`, a `pipeline_run_consumption` row with unknown `consumed_run_id`, or a `canonical_event_aliases` row with unknown `transition_id` is accepted on every production connection; the TD-35 gate tables' FKs are decorative while the doc implies partial enforcement.
- severity: S3 (doc); the enforcement gap is S2 and tracked as TD-27
- root_cause_hint: the count probably included prose hits; tagged VERIFIED without separating comments
- depends_on / downstream_effects: KM-05, KM-06
- owner_gate: OWNER DECISION for enabling FKs (TD-27); none for the doc correction
- proposed_fix: doc: "7 REFERENCES clauses in 4 files; no production connection sets foreign_keys=ON (model_schema.py only restores the caller's state)".
- closure_criterion: doc numbers equal a reproducible AST count of SQL literals.
- required_tests: static AST test counting REFERENCES inside SQL string literals; if adopted, hermetic test that an orphan consumed_run_id is rejected.

## KM-05 | Parent/child relations without FK; orphan checker exists but is unscheduled and non-gating (TD-27)
- domain: K
- source_refs: scripts/audit_research_integrity.py:234-262, 448-466; TECHNICAL_DEBT_REGISTER.md:1265, 1513, 2018-2036; .github/workflows/*.yml
- status: CONFIRMED-DEFECT (open TD-27, re-verified)
- evidence_label: CONFIRMED (code)
- evidence: no FK on research_observations.event_id, event_studies.event_id, signals.event_id/observation_id -> canonical_events/research_observations; predictions.trained_model_id/observation_id; model_evaluations.trained_model_id; model_baseline_comparisons.evaluation_id; signal_contributions.prediction_id; research_features/research_labels/pit_event_labels.observation_id; outcome_measurements.subject_id; canonical_event_reports.report_id -> events (fusion_schema.py:81 comment); order_intents.decision_id, risk_violations.decision_id -> risk_decisions. The checker covers only 3 canonical consumers, gates only with `--fail-on-dangling-references`, and no workflow calls it (grep "audit_research_integrity" in .github/workflows -> 0 hits).
- quote: audit_research_integrity.py:240-242 "declared as a FOREIGN KEY by none: the fusion and research schemas contain zero FOREIGN KEY clauses (TD-27)."
- failure_scenario: fuse_events retention (fuse_events.py:227-231) prunes canonical rows; observations/studies/signals keep pointing at them (REPORTED 1,166/1,166/421 on 2026-11-04); the pipeline publishes with no orphan check; all other relations listed have no checker at all.
- severity: S2
- root_cause_hint: no FK + no enforcement + checker not wired
- depends_on / downstream_effects: KM-04; TD-20
- owner_gate: OWNER DECISION (TD-27; gate publication on orphans?)
- proposed_fix: extend the checker to all relations; run it read-only before publish (report-only first).
- closure_criterion: every relation above has an enforced FK or a scheduled orphan check with a recorded threshold.
- required_tests: synthetic temp DB with one orphan per relation -> each reported; clean DB -> zero.

## KM-06 | No WAL / busy_timeout / shared connection factory for the pipeline database
- domain: K
- source_refs: scan of sqlite3.connect (75 non-test files); scripts/run_capture.py:110-119
- status: PLAUSIBLE-DEFECT
- evidence_label: INFERENCE (code confirmed; runtime contention not observed)
- evidence: only run_capture.py sets WAL + busy_timeout; every stage uses `sqlite3.connect(args.db)` with default 5 s timeout, rollback journal, legacy implicit transactions; no retry on `database is locked`.
- quote: run_capture.py:118-119 `PRAGMA journal_mode=WAL` / `PRAGMA busy_timeout=30000`
- failure_scenario: locally, a dashboard build or a reader that holds a lock >5 s while a stage writes aborts the stage with `database is locked`. On GitHub each runner has its own copy, so the real race is at publication (last publisher wins) — publication domain.
- severity: S2
- root_cause_hint: no shared connection helper
- depends_on / downstream_effects: publication protocol (B-TD35)
- owner_gate: none for a helper
- proposed_fix: one `open_pipeline_db(path)` helper (timeout, isolation, optional FK pragma) used by all stages.
- closure_criterion: static test forbids bare sqlite3.connect in stage scripts.
- required_tests: AST test; temp-dir two-connection lock test.

## KM-07 | `model_evaluations` table rebuild: the one non-additive forward migration (contradiction #6) — guarded, but commits the caller's pending work
- domain: K
- source_refs: src/data_access/model_schema.py:88-185, 218-221; DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:29-34; DOCUMENTATION_MISSION_REPORT_2026_11_17.md:85; tests/data_access/test_model_evaluations_nullability.py
- status: IMPLEMENTED-TESTED-STATIC (test source exists: tests/data_access/test_model_evaluations_nullability.py, incl. FK-state restore at :337-348; tests not run here)
- evidence_label: CONFIRMED (code)
- evidence: model_schema.py:136-185 — reads FK state, `conn.commit()` (:138), FK OFF, `BEGIN IMMEDIATE`, drop/recreate temp, copy shared columns, row-count equality check, `DROP TABLE model_evaluations`, RENAME, recreate indexes, scoped `foreign_key_check`, COMMIT/ROLLBACK, restore FK. Committed in HEAD (file unmodified). Doc describes it as the "known exception" — accurate.
- quote: :138 `conn.commit()` ; :165 `conn.execute("DROP TABLE model_evaluations")`
- failure_scenario: (a) a caller that has uncommitted writes and then calls `initialize_model_schema` on a pre-migration DB gets those writes committed outside its own transaction boundary (partial commit of a multi-step write). In the current callers the schema init runs at start, so this is latent. (b) The rebuild drops any trigger or view defined on model_evaluations (no `CREATE VIEW`/`CREATE TRIGGER` exists anywhere in src/ or scripts/), so currently safe.
- severity: S3
- root_cause_hint: PRAGMA foreign_keys cannot change inside a transaction, so the code forces one closed
- depends_on / downstream_effects: none
- owner_gate: none
- proposed_fix: refuse (raise) when `conn.in_transaction` instead of committing silently.
- closure_criterion: migration raises on an open caller transaction; test covers it.
- required_tests: temp DB with old NOT NULL schema + an uncommitted insert in another table -> initialize_model_schema raises and the insert is not committed.

## KM-08 | `research_features` has no version in its key; compute_features deletes and rewrites an observation's features every run with no revision trail
- domain: K
- source_refs: src/data_access/research_schema.py:65-78; scripts/compute_features.py:384-406; scripts/build_research_observations.py:277-303; CLAUDE.md "a change of meaning is a new version beside the old one"
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the write pattern; INFERENCE for value drift
- evidence: PK (observation_id, qualified_name); `feature_version` is a plain column. compute_features.persist: `DELETE ... WHERE observation_id=? AND source=?` then `INSERT OR REPLACE` per feature; the REPLACE also deletes a same-named row written by another source (contradicting its own docstring "Phase 7's rows ... left untouched" when names overlap). Four writers: build_research_observations.py, compute_features.py, run_pit_baseline.py (artifact), td29_td30_remediation.py (artifact).
- quote: compute_features.py:385-388 "Replace this script's rows for one observation. Phase 7's rows in the same table are matched by source and left untouched."
- failure_scenario: a feature value already used by a stored prediction (predictions carry only `feature_set_version`) is recomputed on a later run from inputs that changed after the fact (archived/backfilled articles, TD-35 "news collected after cutoff"); the old value is deleted, nothing records it, and replaying the prediction from stored features no longer reproduces it. A feature v2 under the same qualified_name cannot coexist with v1.
- severity: S1
- root_cause_hint: version not in key; features treated as a re-derivable view
- depends_on / downstream_effects: predictions reproducibility, KM-12, TD-34 (feature cache key)
- owner_gate: OWNER DECISION if features are to become immutable/versioned (schema change)
- proposed_fix: add `feature_version` to the key (new table beside the old, per the versioning rule) or log differing recomputations to a `research_feature_revisions` table, mirroring pit_label_revisions.
- closure_criterion: a recomputation that changes a stored feature value leaves the original value retrievable.
- required_tests: temp DB: compute features, alter a synthetic input, recompute -> original value still retrievable (revision row or versioned row).

## KM-09 | build_research_observations deletes ALL `research_labels` of an observation, including labels written by other stages
- domain: K
- source_refs: scripts/build_research_observations.py:277-312 (read); scripts/build_anchor_v2_labels.py:1-27, 138; src/research/td29_td30_remediation.py:365
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: features were fixed to delete only this stage's own rows (:277-294, uncommitted working-tree change), but labels still use `DELETE FROM research_labels WHERE observation_id = ?` (:305) followed by re-insert of this stage's labels only. build_anchor_v2_labels.py writes extra labels (`{window}.raw_return.anchor-v2`, `.abnormal_return.anchor-v2`, label_version v2) into the same table "BESIDE the v1 labels".
- quote: :305 `conn.execute("DELETE FROM research_labels WHERE observation_id = ?", (obs.observation_id,))`
- failure_scenario: on any database (a working copy; anchor-v2 refuses data/marketlens.db) where anchor-v2 labels were built, the next `build_research_observations.py --apply` (pipeline stage, pipeline.yml:184) silently deletes every anchor-v2 label of every observation it rebuilds; v1 labels are also rewritten in place from the current event_studies with no revision record (CLAUDE.md: never rewrite historical labels). Exit code 0, nothing reported.
- severity: S1
- root_cause_hint: the 2026-11 "own rows only" fix was applied to features but not labels
- depends_on / downstream_effects: anchor-v2 / D20 research reproducibility (protected labels themselves were not inspected)
- owner_gate: none for restricting the delete; OWNER DECISION for label immutability/versioning
- proposed_fix: delete only labels whose names this stage writes (same pattern as :291-294), and log differing recomputations of an existing label to a revisions table.
- closure_criterion: a foreign label (different name) survives a stage-7 re-run; a changed v1 recomputation is recorded, not silently replaced.
- required_tests: temp DB with one observation, one stage-7 label and one `d1.raw_return.anchor-v2` label -> run persist() -> anchor-v2 row still present.

## KM-10 | Outcome "settled is immutable" guard compares only 4 fields; differences in abnormal/benchmark return, error, MFE/MAE are dropped silently
- domain: K
- source_refs: src/outcomes/pipeline.py:492-561 (read); src/data_access/outcome_schema.py:230-254; tests/outcomes/test_outcome_method_v2.py, tests/outcomes/test_leakage.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: `agrees` = status, simple_return, reference_at, end_at (:531-532). If those match the recomputation is counted "confirmed" and nothing is written — even if abnormal_return, benchmark_return, error, expected_return, mfe/mae, data_as_of or inputs_digest differ. The revisions table stores abnormal_return, error and inputs_digest (:549-552), i.e. the design treats them as meaningful.
- quote: :531-532 `agrees = (stored[0] == outcome.status.value and _same(stored[1], outcome.simple_return) and stored[2] == ... and stored[3] == ...)`
- failure_scenario: SPY candles are revised (vintage) or the benchmark rule changes inside the same method_version; `--rescore` recomputes abnormal_return 0.012 vs stored 0.004 with identical simple_return; the run reports "confirmed", no revision row, and attribution/aggregates keep the old abnormal number with no trace that it disagrees.
- severity: S2
- root_cause_hint: agreement predicate narrower than the measured record
- depends_on / downstream_effects: outcome aggregates, attribution (v2 uses abnormal returns)
- owner_gate: none
- proposed_fix: compare inputs_digest (and abnormal_return, benchmark_return, error) in the agreement predicate.
- closure_criterion: any differing measured field produces a revision row.
- required_tests: temp DB: settled row, recompute with only abnormal_return changed -> one revision row, original row unchanged.
- note: this guard is working-tree only (HEAD has 0 occurrences of SETTLED_STATUSES; see KM-17): the DEPLOYED code still overwrites settled rows outright.

## KM-11 | `pit_event_baselines` overwritten unconditionally while the resolved labels they explain are kept
- domain: K
- source_refs: src/impact/pit_study.py:519-558 (read; file untracked); src/data_access/pit_schema.py:121-163; tests/scripts/test_build_pit_labels.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code); impact INFERENCE
- evidence: labels: a stored RESOLVED row is never replaced, differences -> pit_label_revisions (:540-553). Baselines: `INSERT OR REPLACE INTO pit_event_baselines` every run (:556), PK (observation_id, study_version) — the pre-event volatility/volume/relative-volume inputs and their digest are replaced with this run's computation and `computed_at`.
- quote: :524 "Pending and excluded rows are replaced. No commit here." / :556 `conn.execute(baseline_sql, baseline_row(study, stamp))`
- failure_scenario: a late-arriving or revised pre-cutoff bar changes the baseline; the kept resolved label now sits beside a baseline row (and digest) that was not the one in force when the label resolved; the earlier baseline values are lost. Also `counts["revisions"]` increments even when INSERT OR IGNORE drops a duplicate revision (:543-551) — over-reporting.
- severity: S2
- root_cause_hint: immutability applied to labels only
- depends_on / downstream_effects: pit-session-v1 features (opt-in path, QUANT_PIT_PATH; not deployed)
- owner_gate: B-PIT (path is opt-in)
- proposed_fix: keep baselines immutable once any label of the observation resolved; log differences.
- closure_criterion: re-running with changed inputs leaves the original baseline row and records the difference.
- required_tests: synthetic temp DB: resolve, perturb a pre-cutoff bar, re-run -> baseline unchanged + revision recorded.

## KM-12 | `predictions` has no natural-key UNIQUE; `--rescore` creates duplicates; INSERT OR REPLACE there is effectively a plain INSERT
- domain: K
- source_refs: src/modeling/engine.py:311; src/modeling/inference.py:261-275, 445-481; scripts/generate_signals.py:124-173; src/signals/strategy.py:145-190; src/outcomes/pipeline.py:360-364
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for duplicates; INFERENCE for outcome double counting
- evidence: prediction_id = `pr-<uuid4[:16]>`, so REPLACE never conflicts; `candidates(rescore=True)` drops the NOT EXISTS guard, so a second prediction per (trained_model_id, observation_id) is inserted. Signal generation de-duplicates at read time (current_predictions keeps the newest per model_qualified_id). The prediction-outcome query (outcomes/pipeline.py:360-364) has no such de-duplication.
- quote: engine.py:311 `prediction_id=f"pr-{uuid.uuid4().hex[:16]}"`
- failure_scenario: after `predict.py --rescore`, each rescored observation carries 2+ predictions from the same model; `measure_outcomes.py --predictions` measures each, so per-model accuracy aggregates weight rescored observations twice.
- severity: S2
- root_cause_hint: random id + no UNIQUE(trained_model_id, observation_id)
- depends_on / downstream_effects: outcome aggregates, attribution
- owner_gate: none
- proposed_fix: deterministic id or UNIQUE index on (trained_model_id, observation_id) with explicit supersession; or de-duplicate in the outcome subject query.
- closure_criterion: one current prediction per (model, observation) in every consumer.
- required_tests: temp DB: predict, rescore, measure -> one outcome per (model, observation).

## KM-13 | Pipeline scripts default `--db` to the protected `data/marketlens.db`, and "dry run" is not read-only
- domain: K (safety of data access)
- source_refs: scripts/fuse_events.py:85, 379, 409-412; src/pipeline/fusion_input_gate.py:265-284; scripts/train_models.py:114, 558; run_daily.py:74; run_weekly_backfill.py:35; 36 scripts with DEFAULT_DB = data/marketlens.db (grep); DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:13 (local copy is a protected 2026-09-11 snapshot)
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code) for the write path; INFERENCE that the snapshot lacks the TD-35 tables (not openable)
- evidence: fuse_events.py opens `args.db` (default protected path) read-write, runs initialize_event_schema/initialize_fusion_schema and `conn.commit()` (:410-412) BEFORE the dry-run check; prepare_ledger(apply=False) still runs initialize_pipeline_runs_schema / initialize_consumption_schema and `conn.commit()` (fusion_input_gate.py:275-277). Python's sqlite3 runs DDL in autocommit, so `CREATE TABLE IF NOT EXISTS` in any stage's dry run persists when the table is missing. train_models dry run calls initialize_model_schema, which can rebuild model_evaluations (KM-07) and commit.
- quote: fuse_events.py:409-412 `conn = sqlite3.connect(args.db)` / `initialize_event_schema(conn)` / `initialize_fusion_schema(conn)` / `conn.commit()`
- failure_scenario: an operator follows "dry run first" (OPERATIONS_AND_RUNBOOKS.md R1 step 2) but forgets `--db`: `python scripts\fuse_events.py` adds pipeline_runs / pipeline_run_staging / pipeline_run_consumption (local TD-35 tables, absent from a 2026-09-11 snapshot) to the protected database and commits — protected data modified, mtime changed, by a "dry run".
- severity: S0
- root_cause_hint: fail-open default path; schema creation is not gated on --apply
- depends_on / downstream_effects: KM-21 (README instructs `python run_daily.py`)
- owner_gate: none for the guard
- proposed_fix: no default DB (require --db) or refuse paths resolving to protected files; open read-only (`mode=ro`) in dry runs and skip schema DDL unless --apply.
- closure_criterion: every stage refuses the protected paths and performs zero writes without --apply.
- required_tests: temp dir: copy of a synthetic DB, run each stage's main() without --apply -> file bytes unchanged; pass a path named like data/marketlens.db inside a temp dir -> refused.

## KM-14 | `execution_fills`: INSERT OR REPLACE over a UNIQUE idempotency index, and a fallback fill_id shared by all fills of an order
- domain: K
- source_refs: src/data_access/execution_repository.py:314-328; src/data_access/execution_schema.py:274-277; src/execution/adapters/ibkr/mapper.py:261-299
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code); trigger frequency UNVERIFIED (depends on IBKR payloads)
- evidence: `INSERT OR REPLACE INTO execution_fills` with `CREATE UNIQUE INDEX idx_execution_fills_idem ON execution_fills (idempotency_key) WHERE idempotency_key != ''`. REPLACE resolves a conflict on ANY unique index by deleting the existing row, so a second fill with another fill_id but the same idempotency key deletes the first instead of being rejected. mapper.py:283 `fill_id=execution_id or f"ibkr-fill-{orderId}"`: without an execution id, every partial fill of one order gets the same fill_id, so each REPLACE erases the previous partial fill — the exact loss the docstring (:266-271) says must not happen.
- quote: mapper.py:283 `fill_id=execution_id or f"ibkr-fill-{payload.get('orderId', '')}",`
- failure_scenario: an IBKR execution report missing `execution_id`/`execid` for an order filled as 2 x 50 stores one 50-share fill; reconciliation against the broker shows a 50-share discrepancy and the first fill's raw payload is gone.
- severity: S2 (paper/execution path only; not deployed for real money; subsystem not audited)
- root_cause_hint: REPLACE used for "commission arrives later" updates; idempotency enforced by index but overridden by REPLACE
- depends_on / downstream_effects: paper reconciliation, attribution of execution costs
- owner_gate: B-GUARD / execution audit (owner)
- proposed_fix: ON CONFLICT(fill_id) DO UPDATE for the commission fields only; reject (or IGNORE + log) idempotency-key conflicts; derive a fallback fill_id from (orderId, trade time, size, price, sequence).
- closure_criterion: two partial fills without execution ids are both stored; an idempotency conflict never deletes a row.
- required_tests: in-memory DB: save two fills without execution_id for one order -> 2 rows; save a fill with an existing idempotency key and a new fill_id -> refused, original intact.

## KM-15 | Other INSERT OR REPLACE sites that overwrite governance/history records
- domain: K
- source_refs: src/autoresearch/governance.py:140-161 (read), 266-282 (read); src/portfolio/risk_engine.py:125-129; src/portfolio/service.py:430-433; src/data_access/portfolio_repository.py:254-287, 371-380; src/data_access/entity_repository.py:190; src/data_access/paper_repository.py:138 and :420
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code); impact INFERENCE
- evidence: (a) `declare_window`: window_id = digest(label, starts, ends) — policy not in the id — and `INSERT OR REPLACE`: re-declaring a `protected` window as `monitored` silently downgrades the data-snooping guard with no history. (b) risk decision_id = sha1(engine_version|constraint_set|portfolio|as_of|proposal) — inputs (snapshot, prices, signals) not in the id; save_decision REPLACEs and deletes/rewrites risk_violations: re-evaluating the same anchor (historical replay) overwrites the earlier decision; order intents derive from decision_id, so they are replaced too. (c) `entity_identity_changes` (a history table) is written with REPLACE. (d) `paper_control_actions` is written with REPLACE (:138) and IGNORE (:420) — two conflict policies for one audit table. (e) `autoresearch_audit` and `challenger_audit` audit tables use REPLACE. `autoresearch_window_usage` is safe (usage_id includes a timestamp).
- quote: governance.py:152-153 `window_id = "win-" + _digest({"label": label, "starts": starts_at, "ends": ends_at})[:16]`
- failure_scenario: (a) a researcher calls declare_window(label="holdout-2026Q3", same dates, policy="monitored"); the protected window becomes evaluable and the original declaration (reason, created_at) is gone.
- severity: S2 for (a) and (b); S3 for (c)-(e)
- root_cause_hint: REPLACE used as an upsert on records meant to be append-only
- depends_on / downstream_effects: autoresearch governance (§22-23), risk audit trail
- owner_gate: none (code), subsystems "not audited"
- proposed_fix: append-only inserts (plain INSERT / ON CONFLICT DO NOTHING) with explicit revision rows; refuse policy downgrade of a protected window.
- closure_criterion: no audit/history/governance table is written with INSERT OR REPLACE.
- required_tests: in-memory DB: declare protected then monitored -> refused or both recorded; evaluate the same risk anchor twice with different prices -> both decisions retrievable.

## KM-16 | Data-access contracts: tables written by several modules with different conflict policies
- domain: K
- source_refs: tmp_km/writers.py output; files cited
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: research_features: build_research_observations.py (DELETE+INSERT), compute_features.py (DELETE+REPLACE), run_pit_baseline.py and td29_td30_remediation.py (artifacts). research_labels: build_research_observations.py (DELETE all + INSERT), build_anchor_v2_labels.py (REPLACE), td29_td30_remediation.py (DELETE all, artifact). price_candle_cache: cache_price_candles.py (IGNORE), src/marketdata/intraday.py:507 (IGNORE), run_pit_baseline.py (INSERT, artifact). companies/securities/instruments: repositories.py (REPLACE) vs capture/universe.py (IGNORE). experiments: engine.py (REPLACE+UPDATE) and validate_d20_reversal.py (REPLACE). predictions: one shared writer (inference.save_predictions) — good. signals: only SignalRepository — good. canonical_events / fusion_*: only fuse_events.py raw SQL (no repository). No repository exists for models/predictions (inference.py:455-458 says so). audit_research_integrity.py writes only to in-memory copies (verified :76-88).
- quote: inference.py:455-456 "Strictly this belongs in `data_access`, which has a schema module for models but no repository."
- failure_scenario: KM-09 is the concrete instance (two writers, incompatible delete scopes). Reference data: the capture universe keeps the first company/instrument row (IGNORE) while the repository overwrites it (REPLACE) — the same instrument_id can carry different attributes in the two stores.
- severity: S2
- root_cause_hint: scripts write raw SQL; ownership per table not enforced
- depends_on / downstream_effects: KM-08, KM-09
- owner_gate: none
- proposed_fix: one owning module per table (declared in SYSTEM_ARCHITECTURE §5) and a static test that only the owner writes it.
- closure_criterion: static writer map has one owner per production table (artifacts excluded explicitly).
- required_tests: AST/text test asserting the writer set per table.

## KM-17 | Catalogue §5 "Immutable and append-only records" presents working-tree-only guards as enforced, without deployment status
- domain: M
- source_refs: DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:75-86; SIGNALS_OUTCOMES_AND_ATTRIBUTION.md:53-58, 86, 95-96; git HEAD vs working tree
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code) + CONFIRMED (doc)
- evidence: `git show HEAD:` grep counts: src/outcomes/pipeline.py SETTLED_STATUSES HEAD=0 / WT=2 (` M`); src/data_access/outcome_schema.py outcome_measurement_revisions HEAD=0 / WT=1; src/data_access/signal_repository.py SignalHistoryConflict HEAD=0 / WT=3; src/impact/pit_study.py is untracked (`??`); scripts/build_research_observations.py "Replace ONLY this stage" HEAD=0; scripts/cache_price_candles.py price_candle_vintages HEAD=0. The §5 table lists "Settled outcomes — Never overwritten", "Resolved PIT labels — Immutable", "Signals — ..." with "Enforced by" columns and no deployed/not-deployed marker. SIGNALS §1.3 states the S5 conflict rule as a fact, tagged REPORTED/TESTED, with no "local" note.
- quote: catalogue :82 "| Settled outcomes | Never overwritten; differences → `outcome_measurement_revisions` | `src/outcomes/pipeline.py` |"
- failure_scenario: a reader concludes that the scheduled (committed) pipeline cannot overwrite settled outcomes; in fact the deployed code (HEAD) still writes outcome_measurements with plain INSERT OR REPLACE for every row, and the revisions table does not exist in the deployed schema.
- severity: S2
- root_cause_hint: the doc describes the working tree; CLAUDE.md requires implemented vs deployed to be distinguished
- depends_on / downstream_effects: KM-10, B-COMMIT
- owner_gate: none for the doc
- proposed_fix: add a "Deployed?" column to §5 (as SYSTEM_ARCHITECTURE §7 already does) and mark these rows "No (local, uncommitted)".
- closure_criterion: every enforcement claim in §5 and SIGNALS §1.3 carries deployment status.
- required_tests: doc lint: each row of the §5 table has a Deployed column value.

## KM-18 | Contradiction #1 re-verified: 26 committed + 1 untracked workflow
- domain: M
- source_refs: `git ls-tree --name-only HEAD .github/workflows/` = 26; `ls .github/workflows` = 27; status `?? .github/workflows/bootstrap_db_publication.yml`
- status: CONFIRMED-DEFECT (still true; documented)
- evidence_label: CONFIRMED (code)
- evidence: counts above; 24 committed workflows also carry uncommitted modifications.
- quote: mission report :80 "\"27 workflows\" = 26 committed + 1 untracked"
- failure_scenario: docs that say "27 workflows" describe a state GitHub does not have.
- severity: S3
- root_cause_hint: uncommitted work (B-COMMIT)
- depends_on / downstream_effects: KM-19
- owner_gate: OWNER DECISION B-COMMIT
- proposed_fix: state "26 deployed + 1 local" wherever 27 appears.
- closure_criterion: workflow counts in docs equal `git ls-tree HEAD` or are qualified.
- required_tests: none.

## KM-19 | Contradiction #2 re-verified: committed workflows still publish with `gh release upload --clobber`; working tree removed it
- domain: M (deployment boundary; K for lost-update risk)
- source_refs: `git show HEAD:.github/workflows/<f>` for all 26 files; worktree pipeline.yml:362, daily.yml:154, train_models.yml:86 (comments only); OPERATIONS_AND_RUNBOOKS.md:51-53, 102
- status: CONFIRMED-DEFECT (open; adoption blocked by B-1/B-2/B-3)
- evidence_label: CONFIRMED (code)
- evidence: 24 of 26 committed workflows contain `--clobber` (1-5 occurrences each); in the working tree `--clobber` appears only in comments (e.g. pipeline.yml:362) and the publish step uses `scripts/db_publication.py publish` (pipeline.yml:366, daily.yml:158). OPERATIONS R4 states this correctly.
- quote: pipeline.yml:362 "# --clobber), verifies it, then moves the pointer with a NON-FORCE push"
- failure_scenario: deployed behaviour = last-writer-wins replacement of the single `db-latest` asset (TD-19/TD-21): two workflows overlapping lose one run's writes.
- severity: S2
- root_cause_hint: protocol local only
- depends_on / downstream_effects: KM-06
- owner_gate: B-TD35 (B-1, B-2, B-3)
- proposed_fix: owner-gated adoption.
- closure_criterion: `git show HEAD:` has no `--clobber` in publish steps.
- required_tests: static workflow test (exists locally? not verified) asserting no `--clobber`.

## KM-20 | Contradiction #3 re-verified: duplicate display names; byte-identical workflows
- domain: M
- source_refs: .github/workflows/archive_articles.yml:1; daily.yml:1; monthly_backfill.yml; migrate_phase1.yml
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: `name: MarketLens Daily Pipeline` in both archive_articles.yml and daily.yml (archive_articles' crons are commented out, :54-56); `Phase 1 - Migrate Registries to Canonical Tables` in both migrate_phase1.yml and monthly_backfill.yml; `cmp` identical in the working tree and identical blob ids in HEAD.
- quote: archive_articles.yml:1 / daily.yml:1 `name: MarketLens Daily Pipeline`
- failure_scenario: an operator dispatching or reading "MarketLens Daily Pipeline" in the Actions UI can pick the wrong workflow; "monthly_backfill" does not backfill anything.
- severity: S3
- root_cause_hint: copied files
- depends_on / downstream_effects: none
- owner_gate: OWNER DECISION (roadmap item 10)
- proposed_fix: rename/remove duplicates.
- closure_criterion: unique `name:` per workflow; no identical blobs.
- required_tests: static test: unique workflow names.

## KM-21 | Contradiction #4 re-verified: `ModelFamily.DECISION_STUMP` declared, no fitter
- domain: M
- source_refs: src/domain/model_models.py:76; src/modeling/algorithms.py:330
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: DECISION_STUMP appears only in model_models.py:76 under src/; algorithms.py has no stump branch and ends in `raise ValueError(f"unsupported model family: {family}")` (:330).
- quote: model_models.py:76 `DECISION_STUMP = "decision_stump"`
- failure_scenario: a model spec using the family fails at fit time.
- severity: S3
- root_cause_hint: enum ahead of implementation
- depends_on / downstream_effects: none
- owner_gate: none
- proposed_fix: remove the member or implement; document as not implemented.
- closure_criterion: every ModelFamily member has a fitter or is marked unavailable.
- required_tests: unit test iterating ModelFamily -> fit on a tiny synthetic matrix or explicit NotImplemented.

## KM-22 | Contradiction #9 re-verified: CI runs the unrestricted suite and tests read the real git-tracked ledger
- domain: M (governance)
- source_refs: .github/workflows/tests.yml:6-9, 28; tests/research/test_protected_ledger.py:8, 26, 177; tests/research/test_research_integrity_25_9d.py:50, 617; src/research/protected_ledger.py:39-41
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code); the "61 tests" count REPORTED (not recounted)
- evidence: tests.yml runs `PYTHONPATH=src python -m unittest discover -s tests -t . -v` on push/pull_request to main; test_protected_ledger.py binds `REAL_LEDGER = L.DEFAULT_LEDGER` (= research/protected_tests/ledger.jsonl); test_research_integrity_25_9d.py:50 opens `L.DEFAULT_LEDGER` in binary mode. (Ledger content was not opened by this audit.)
- quote: test_research_integrity_25_9d.py:50 `with open(L.DEFAULT_LEDGER, "rb") as handle:`
- failure_scenario: every push to main reads (and hashes) the protected ledger on a GitHub runner, contrary to "never open/hash"; a test defect in a writing path would modify the protected record in CI.
- severity: S1
- root_cause_hint: tests use real paths instead of fixtures
- depends_on / downstream_effects: B-TEST, roadmap item 11
- owner_gate: OWNER DECISION (B-TEST)
- proposed_fix: replace with temp-dir fixtures; mark real-ledger checks as owner-run only.
- closure_criterion: no test references DEFAULT_LEDGER or the real path.
- required_tests: static test forbidding `DEFAULT_LEDGER` / `protected_tests` paths in tests/.

## KM-23 | Contradiction #10 re-verified, plus concrete wrong claims in the root README
- domain: M
- source_refs: README.md:1-31, 96-109, 517-621; .github/workflows/ (listing); daily.yml:21-23; tests.yml:6-9; run_daily.py:74
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (doc) + CONFIRMED (code)
- evidence: README sections stop at "Faza 17" (:517); wrong today: (1) `daily.yml` "runs every day at 07:00 UTC" (:16-18) — actual crons 13:00, 16:30, 21:15 UTC; (2) `.github/workflows/weekly_backfill.yml` (:19) does not exist; (3) `data/marketlens.db` "updated and saved automatically ... in this very repository" (:26-28) — the DB is gitignored and published as a release asset; the local copy is a protected snapshot; (4) tests.yml runs "at every change" (:23-25) — only push/PR to main; (5) BUY/SELL/HOLD daily report "fără intervenție manuală" — the research pipeline/predictions are experimental; (6) no mention of phases 18-25, TD-35, the PIT path or protected data in the Romanian body (only the inserted pointer line :3).
- quote: README.md:16-17 "rulează în fiecare zi la 07:00 UTC"
- failure_scenario: a newcomer follows the README as the operating truth (see KM-24).
- severity: S2
- root_cause_hint: README not maintained after Phase 17
- depends_on / downstream_effects: KM-24
- owner_gate: none (doc edit by owner instruction)
- proposed_fix: replace the body with a short pointer to docs/quanonic and a corrected "how it runs" section.
- closure_criterion: every workflow/file named in README exists and every schedule matches the crons.
- required_tests: doc lint: backticked paths in README exist.

## KM-24 | Root README "local run" section instructs unsafe steps
- domain: M
- source_refs: README.md:96-109; run_daily.py:74; run_weekly_backfill.py:35; CLAUDE.md (protected data; "Do not run the unrestricted test suite on a machine holding these files"); TESTING_AND_QUALITY_ASSURANCE.md:13
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (doc) + CONFIRMED (code)
- evidence: README tells the reader to run `python run_daily.py`, `python run_weekly_backfill.py` (both hard-code `data/marketlens.db` and have no argparse/--db option) and the full suite `PYTHONPATH=src python -m pytest tests/ -q` (the project uses unittest; TESTING doc says the full suite is NOT safe here, 144 tests touch protected databases).
- quote: README.md:101-108 "python run_daily.py" ... "PYTHONPATH=src python -m pytest tests/ -q"
- failure_scenario: on the owner's laptop (which holds the protected snapshot), following the README writes news/recommendations into the protected `data/marketlens.db` and runs tests that open protected databases.
- severity: S0
- root_cause_hint: stale README predates protected-data governance
- depends_on / downstream_effects: KM-13
- owner_gate: none for a warning; content change by owner instruction
- proposed_fix: remove the section or replace with the R1 runbook (copy DB, `--db`, no full suite).
- closure_criterion: no doc instructs a command that touches a protected path or runs the unrestricted suite.
- required_tests: doc lint: forbid `run_daily.py` / `unittest discover` / `pytest tests` in runbook sections without a protected-data warning.

## KM-25 | docs/quanonic runbooks: no unsafe step found; one fail-open gap
- domain: M
- source_refs: docs/quanonic/OPERATIONS_AND_RUNBOOKS.md:1-115 (read in full); DEVELOPER_SETUP_AND_ENVIRONMENT.md:62, 84; README.md (quanonic):94-101
- status: RESOLVED-SINCE-REPORT (runbooks are safe as written) with an S3 gap
- evidence_label: CONFIRMED (doc)
- evidence: R1 requires a non-protected copy and `--db`; R4 marks publish/bootstrap REMOTE-WRITE workflows-only; R6 metadata only; R11 forbids the unrestricted suite, QUANT_PIT_PATH, real-order variables, dispatch. DEVELOPER_SETUP:84 labels the full suite "NOT safe". Gap: R1 says "Dry run first (default)" implying dry runs are harmless; KM-13 shows dry runs write schema and the default target is the protected DB. R3 lists `capture_status.py` / `capture_report.py`, which read the capture store (protected in this mission's boundary) — classed READ-ONLY, acceptable for the owner only.
- quote: R1 step 2 "Dry run first (default): ... scripts\<stage>.py --db <copy.db>"
- failure_scenario: see KM-13 (dry run without --db).
- severity: S3
- root_cause_hint: doc trusts the CLI's dry-run label
- depends_on / downstream_effects: KM-13
- owner_gate: none
- proposed_fix: add "a dry run still writes schema; never omit --db".
- closure_criterion: R1 states the dry-run write behaviour until KM-13 is fixed.
- required_tests: none.

## KM-26 | Contradiction #14 (T6B/T7/run #19 artifacts not on this laptop; hard-coded source-profile paths)
- domain: M
- source_refs: DOCUMENTATION_MISSION_REPORT_2026_11_17.md:93; scripts/run_v4_baseline.py (DEFAULT_DB = r"C... absolute path, grep)
- status: PROTECTED/INACCESSIBLE
- evidence_label: REPORTED (+ CONFIRMED (code) that at least scripts/run_v4_baseline.py hard-codes an absolute DEFAULT_DB)
- evidence: artifacts are protected; their presence was not checked (not needed for K/M and forbidden to open). The absolute default path exists in code (value not reproduced: it contains a user-profile path).
- quote: n/a
- failure_scenario: scripts fail or, worse, write to an unexpected absolute path on another machine.
- severity: S3
- root_cause_hint: machine-specific defaults
- depends_on / downstream_effects: none
- owner_gate: OWNER DECISION (artifact transfer)
- proposed_fix: require explicit paths.
- closure_criterion: no absolute user-profile defaults in scripts/.
- required_tests: static grep test for drive-letter defaults.

## KM-27 | Catalogue additive-migration count ("10 such statements under src/data_access/") does not match code
- domain: M
- source_refs: DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:29-31; src/data_access/autoresearch_schema.py:61; experiment_schema.py:65, 72; challenger_schema.py:70; outcome_schema.py:221; trading_loop_schema.py:74
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: 6 `ALTER TABLE ... ADD COLUMN` statement sites under src/data_access (some loop over several columns, e.g. outcome_schema.py:221 adds 12); 2 more outside (src/capture/schema.py:221, src/recommendation_log.py:117). No count of 10 is reproducible by sites; by executed columns it is larger.
- quote: catalogue :29-30 "(10 such statements under `src/data_access/`)"
- failure_scenario: minor; a verifier cannot reproduce the number.
- severity: S3
- root_cause_hint: unspecified counting unit
- depends_on / downstream_effects: none
- owner_gate: none
- proposed_fix: list the sites.
- closure_criterion: number reproducible by a stated grep.
- required_tests: none.

## KM-28 | Smaller K items (one line each)
- domain: K
- source_refs / status / severity as listed
- evidence_label: CONFIRMED (code)
- items:
  - (a) cache_price_candles.store_candles / store_vintage return `len(rows)`, not rows inserted; with INSERT OR IGNORE the reported counts overstate writes (scripts/cache_price_candles.py:356-395). PLAUSIBLE-DEFECT, S3.
  - (b) `signals.signal_identity_hash` is NOT NULL and indexed but not UNIQUE (src/data_access/signal_schema.py:67, 143); idempotency relies on the application check `find_by_identity` (signal_repository.py:111-116) — TOCTOU only with two writers. PLAUSIBLE-DEFECT, S3.
  - (c) EventRepository.save(commit=True) does not reconcile child rows (stale participants/evidence survive a re-save) while commit=False does (src/data_access/event_repository.py:165-220); production populate uses commit=False (scripts/populate_events.py:718-723), so latent. PLAUSIBLE-DEFECT, S3.
  - (d) price_candle_cache INSERT OR IGNORE: a provider correction within VINTAGE_TOLERANCE is silently discarded (first-writer-wins), by design of price-basis-v1 (cache_price_candles.py:301-329, 383-395). IMPLEMENTED-TESTED-STATIC (tests/marketdata/test_price_basis.py), S3.
  - (e) canonical_identity_schema ROLLBACK_STATEMENTS = three DROP TABLE (canonical_identity_schema.py:318-325) — a documented rollback helper, not a forward migration; tested in tests/data_access/test_canonical_identity_schema.py. IMPLEMENTED-TESTED-STATIC, S3.
  - (f) Workflow-level partial failure: pipeline stages are `continue-on-error` and the DB is still published (SYSTEM_ARCHITECTURE.md:226-227, VERIFIED there); each stage is internally atomic (see Transaction-boundary notes) but a published DB can mix new upstream and stale downstream tables. PLAUSIBLE-DEFECT, S2 (pipeline.yml has 21 `continue-on-error` lines; publish step not traced further — pipeline domain).

## Not verifiable
- Any database content (row counts, actual orphan counts, whether the local 2026-09-11 snapshot lacks the TD-35 tables, whether anchor-v2 or D20 labels exist in any DB): PROTECTED/INACCESSIBLE by rule; KM-09/KM-13 impact is INFERENCE.
- Runtime behaviour: no test, script or workflow was run; every "IMPLEMENTED-TESTED-STATIC" means test source exists, not that it passes. The 6,639-test result is REPORTED (source laptop).
- The "61 tests read the ledger" count (KM-22) was not recounted; only representative test files were inspected; ledger content never opened.
- GitHub state: whether workflows actually ran, concurrency groups at runtime, release assets, branch protection (no network).
- IBKR payload behaviour (whether execution_id can be absent) for KM-14.
- Contradictions #5 (import graph), #8 (src/news not wired), #11 (memory note vs task), #12 (TD-35 label), #13 (test_email.yml permissions), #15 (.git/index bytes) — outside K/M or require artifacts/host state not examined here.
- T6B, T7, V4, run #19 artifacts and recovery databases (KM-26): PROTECTED/INACCESSIBLE.
- Column-by-column comparison of all 227 declarations against the catalogue's approximate column counts (only PKs and selected column lists were compared).
