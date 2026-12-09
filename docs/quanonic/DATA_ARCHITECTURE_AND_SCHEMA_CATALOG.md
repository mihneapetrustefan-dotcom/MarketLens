# Data architecture and schema catalog

> Canonical page for: database boundaries, the table catalogue, ownership, keys and identities,
> schema versioning, retention, local versus GitHub-hosted data, archives, recovery, publication and
> immutability rules.
> **Built exclusively from source code** (`CREATE TABLE` statements in `src/` and `scripts/`),
> schema modules and reports. No database was opened to write this page.

## 1. Database boundaries

| Store | Location | Holds | Hosted | Access rule |
|---|---|---|---|---|
| Production database | `data/marketlens.db` (local copy); release `db-latest` on GitHub | Every pipeline table (§5, "main") | GitHub Release asset; never in git since the migration | Local copy is a **protected snapshot of 2026-09-11** that holds the protected D20 labels/predictors — never open it |
| Research corpus v2 | `data/marketlens_corpus_v2.db` | `canonical_corpus_v2`, `research_snapshot_v2`, F.6B–D frozen research executions | Local only (gitignored) | **Protected/historical** — never open |
| Capture store | `data/capture/intraday_capture.db` (+ logs, supervisor state) | Intraday ticks, quotes, sessions | Local only | Owned by capture; not uploaded |
| Article archives | `data/archives/articles_YYYY-MM.jsonl.gz` (35 files) | Archived `articles` rows | **Git-tracked** | Append-only by `archive_old_articles.py` |
| Protected D20 ledger | `research/protected_tests/ledger.jsonl` | Single-use protected-test record (hash-chained JSONL) | **Git-tracked** | Never open, never modify |
| Isolated research artifacts | T6B, T7 (outside the repository, on the source machine); TD-29/30 artifact; `pit-baseline-v1` outputs | Recovery and research databases | Local only | Protected (T6B, T7, V4, run #19); new artifacts only by authorized builders |
| Publication ledger | branch `db-publication-ledger`, `ledger/db-publications.jsonl` | Hash-chained publication pointer | GitHub (when adopted) | Local code only; not yet bootstrapped |

All gitignore rules: `.gitignore` excludes `data/*.db`, `data/capture/`, `.venv/`, caches.
[VERIFIED: `git status --ignored` 2026-11-17]

## 2. Schema conventions

* **Idempotent creation.** Every schema module exposes `initialize_*_schema(conn)` using
  `CREATE TABLE IF NOT EXISTS` and `CREATE INDEX IF NOT EXISTS`. Stages call it at start, so a fresh
  database becomes complete by running the pipeline. [VERIFIED]
* **Additive migration.** New columns are added with `ALTER TABLE … ADD COLUMN` after checking
  `PRAGMA table_info` (10 such statements under `src/data_access/`). Rows are not rewritten. The
  12 columns added to `outcome_measurements` for method `v2` follow this rule.
* **Known exception.** `src/data_access/model_schema.py` rebuilds `model_evaluations` through a
  temporary table to drop the `NOT NULL` on `beats_all_baselines` (nullable verdict = "unjudged").
  [VERIFIED; REPORTED: `docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md`]
* **Schema version constants** exist for newer modules: `25.9I-B.1` … `25.9I-F.1` (adaptive),
  `25.9I-TD20.T2` (canonical identity), `td35-stage2-v1`, `td35-stage2-scope-c-v1`, `f7.v1`
  (corpus versioning). Older modules carry no version constant.
* **Method versions live in rows, not in schemas.** E.g. `outcome_measurements` is keyed by
  `(subject_kind, subject_id, horizon, method_version)`; a new method adds rows, never replaces them.

## 3. Keys and identities

| Identity | Formula / key | Source | Note |
|---|---|---|---|
| Canonical event (legacy, `report_set`) | `ce-<sha1("|".join(sorted(report_ids)))>` | `src/events/identity.py` (`report_set_identity`) | Changes when a report joins → TD-20 orphaning (1,166 of 1,303 observations at the time) |
| Canonical event (stable, `fingerprint`) | `event_type | sorted(entity ids) | 3-day time bucket` (unknown-time guard) | `src/events/identity.py` | Implemented (T4); **production switch not taken** — owner |
| Observation | `obs-<sha1(f"{event_id}|{instrument_id}")[:16]>` | `scripts/build_research_observations.py` | Re-running rewrites, not duplicates |
| Outcome measurement | PK `(subject_kind, subject_id, horizon, method_version)` | `src/data_access/outcome_schema.py` | Revisions: PK adds `revision` |
| Signal | `signal_id` + identity hash | `src/data_access/signal_repository.py` (`compute_identity_hash`) | A stored id is never overwritten by a different claim (S5) |
| Database asset | `marketlens-<sha256>.db` | `src/pipeline/db_publication.py` | Content-addressed, immutable |
| Run ledger | `pipeline_runs` row per populate/fuse run, manifest + digest | `src/pipeline/run_ledger.py` | `populate-manifest-v2`, `populate-output-digest-v2` |

Canonical-identity lineage tables (`canonical_event_identity`, `canonical_event_aliases`,
`canonical_event_transitions`) record merges, splits and renames (TD-20 T2); "nothing reads them"
yet. [REPORTED: register 2026-11-04]

## 4. Retention, archives and recovery

* **Live table shrink.** `archive_old_articles.py --keep-days 60` moves old `articles` rows into
  monthly gzip JSONL archives; the 2026-11-12 fix makes the hand-off verified, idempotent and atomic,
  and pushes archives before the database is published. `reduce_database_size.py` (raw articles) is
  no longer called by `daily.yml` (M09 A9.7: without `--archive-dir` the M03 guard pruned nothing, so
  the step is now an explicit skip; `reduce_db_size.yml` still runs it on dispatch).
  [VERIFIED: `daily.yml`; REPORTED: 2026-11-12 report]
* **Archive-aware event scanning.** `populate_events.py` reads archives so history is not lost when
  rows leave the live table (TD-20 T5).
* **Derived-row retention.** `src/events/retention.py` decides which derived event rows a rebuild may
  delete and which it must keep (historical retention repair, PR #3, verified in production
  2026-11-04). [REPORTED]
* **Historical recovery.** Corpus v2 (`scripts/recover_historical_corpus.py`,
  `freeze_research_handoff.py`) and the TD-20 programme (T6A assessment → T6B isolated recovery
  database → T7 rebuild → T8 independent verification → T9 preserved orchestration) recovered 1,129
  of 1,166 historical canonical events with original ids, in **isolated** databases. [REPORTED]
* **Backups.** The legacy model is one mutable release asset (TD-21, escalated to HIGH). The local
  Scope B design keeps every content-addressed asset; retention K is undecided (B-6).

## 5. Immutable and append-only records

| Record | Rule | Enforced by |
|---|---|---|
| `docs/TECHNICAL_DEBT_REGISTER.md` | Append-only | Process (and prefix-hash checks in reports) |
| `research/protected_tests/ledger.jsonl` | Append-only, hash-chained; single-use | `src/research/protected_ledger.py` (`verify`, `require_openable`) |
| Publication ledger | Append-only, hash-chained, no backdating; non-fast-forward rejected | `src/pipeline/db_publication.py` |
| Resolved PIT labels | Immutable; differences → `pit_label_revisions` | `src/impact/pit_study.py` |
| Settled outcomes | Never overwritten; differences → `outcome_measurement_revisions` | `src/outcomes/pipeline.py` |
| Retired models | Kept forever with parameters and predictions | `src/modeling/promotion.py` |
| Signals | Superseded, never deleted; rejected/suppressed kept with reason | `src/domain/signal_models.py` |
| Capture universe | Versioned file, byte-pinned by a test | `config/capture_universe_v1.json`, `.gitattributes` |

## 6. Table catalogue (generated from source, 2026-11-17)

227 table declarations in 44 source files (225 distinct names; `canonical_event_reports` and
`event_evidence` are also re-declared inside the isolated `pit-baseline-v1` artifact). Primary keys
are as declared; "—" means the table relies on `rowid` or a `UNIQUE` constraint. Column counts are
approximate (lines declaring a typed column).

The owning **writer stage** of the pipeline tables is listed in
[SYSTEM_ARCHITECTURE.md §5](SYSTEM_ARCHITECTURE.md#5-data-ownership) and
[DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md §2](DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md#2-scheduled-default-research-pipeline--pipelineyml).

### Main database tables and other stores

#### 25.9I-D shadow allocation

Source: `src/data_access/adaptive_allocation_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `adaptive_allocation_lines` | `plan_id, instrument_id` | 20 |
| `adaptive_allocation_plans` | `plan_id` | 24 |

#### 25.9I-F event reassessment

Source: `src/data_access/adaptive_event_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `adaptive_event_reassessment_requests` | `request_id` | 11 |
| `adaptive_event_thesis_links` | `canonical_event_id, thesis_id, event_revision_key` | 10 |
| `adaptive_position_event_assessments` | `assessment_id` | 44 |

#### 25.9I-C adaptive market data

Source: `src/data_access/adaptive_market_data_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `adaptive_market_data_entitlements` | `provider, exchange, billing_period` | 14 |
| `adaptive_market_data_exchange_usage` | `provider, billing_period, exchange` | 15 |
| `adaptive_market_data_requests` | `request_id` | 24 |
| `adaptive_market_data_state_transitions` | `transition_id` | 17 |

#### 25.9I-E shadow thesis

Source: `src/data_access/adaptive_thesis_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `adaptive_exit_recommendations` | `recommendation_id` | 17 |
| `adaptive_position_theses` | `thesis_id` | 33 |
| `adaptive_thesis_revisions` | `revision_id` | 21 |

#### 25.9I-B adaptive universe

Source: `src/data_access/adaptive_universe_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `adaptive_admission_decisions` | `decision_id` | 15 |
| `adaptive_expiry_events` | `snapshot_id, instrument_id, at` | 4 |
| `adaptive_parent_universe_versions` | `version` | 8 |
| `adaptive_session_members` | `snapshot_id, instrument_id` | 7 |
| `adaptive_session_snapshots` | `snapshot_id` | 18 |

#### Phase 20 attribution

Source: `src/data_access/attribution_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `attribution_evidence` | `evidence_id` | 13 |
| `attribution_review_queue` | `review_id` | 11 |
| `error_attributions` | `subject_kind, subject_id, horizon, method_version, error_type` | 26 |

#### Phase 23 autoresearch

Source: `src/data_access/autoresearch_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `autoresearch_audit` | `audit_id` | 12 |
| `autoresearch_candidates` | `candidate_id, method_version` | 16 |
| `autoresearch_conclusions` | `conclusion_id, method_version` | 20 |
| `autoresearch_cycles` | `cycle_id` | 17 |
| `autoresearch_family_state` | `family_id` | 12 |
| `autoresearch_hypotheses` | `hypothesis_id, method_version` | 23 |
| `autoresearch_observations` | `observation_id, method_version` | 11 |
| `autoresearch_protected_windows` | `window_id` | 7 |
| `autoresearch_questions` | `question_id, method_version` | 16 |
| `autoresearch_queue` | `queue_id` | 12 |
| `autoresearch_window_usage` | `usage_id` | 7 |

#### Phase 12 backtest

Source: `src/data_access/backtest_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `backtest_attribution` | `run_id, dimension, bucket_key` | 9 |
| `backtest_drawdowns` | `run_id, peak_at, trough_at` | 9 |
| `backtest_equity` | `run_id, timestamp` | 10 |
| `backtest_errors` | `run_id, seq` | 7 |
| `backtest_metrics` | `run_id, metric` | 4 |
| `backtest_risk_events` | `run_id, seq` | 7 |
| `backtest_runs` | `run_id` | 32 |
| `backtest_trades` | `trade_id` | 21 |
| `backtest_warnings` | `run_id, code` | 4 |
| `backtests` | `backtest_id` | 5 |
| `simulated_fills` | `fill_id` | 14 |
| `simulated_orders` | `order_id` | 15 |

#### TD-20 canonical identity lineage

Source: `src/data_access/canonical_identity_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `canonical_event_aliases` | — | 5 |
| `canonical_event_identity` | `canonical_event_id` | 13 |
| `canonical_event_transitions` | `transition_id` | 13 |

#### Phase 24 challengers

Source: `src/data_access/challenger_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `challenger_audit` | `audit_id` | 10 |
| `challenger_queue` | `queue_id` | 11 |
| `challenger_results` | `run_id` | 29 |
| `challenger_reviews` | `review_id` | 9 |
| `challenger_runs` | `run_id` | 20 |
| `challengers` | `challenger_id, version` | 33 |

#### Phase 3 entities

Source: `src/data_access/entity_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `entity_aliases` | `entity_id, normalized_alias, alias_type` | 8 |
| `entity_identifiers` | `identifier_type, value, entity_id` | 6 |
| `entity_identity_changes` | `entity_id, change_type, effective_at` | 8 |
| `entity_mentions` | `article_id, entity_id, mention_text` | 8 |
| `entity_relationships` | `from_entity_id, to_entity_id, relationship_type, source` | 9 |
| `entity_sector_classifications` | `entity_id, source` | 6 |

#### Phase 4 events

Source: `src/data_access/event_repository.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `article_event_links` | `article_id, event_id, relation` | 4 |
| `event_corrections` | `correction_id` | 8 |
| `event_evidence` | `event_id, article_id` | 7 |
| `event_instruments` | `event_id, instrument_id` | 2 |
| `event_participants` | `event_id, entity_id, role` | 5 |
| `event_sectors` | `event_id, sector_id` | 2 |
| `events` | `event_id` | 21 |

#### Phase 14-15 execution

Source: `src/data_access/execution_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `broker_accounts` | `account_id` | 11 |
| `broker_capability` | `broker_id` | 6 |
| `broker_connection` | `broker_id, at` | 6 |
| `broker_health` | `broker_id, at` | 6 |
| `broker_instrument_mapping` | `broker_id, canonical_instrument_id` | 16 |
| `brokers` | `broker_id` | 8 |
| `execution_audit` | `audit_id` | 9 |
| `execution_controls` | `control_key` | 5 |
| `execution_errors` | `error_id` | 10 |
| `execution_events` | `event_id` | 15 |
| `execution_fills` | `fill_id` | 22 |
| `execution_orders` | `order_id` | 43 |
| `order_state_history` | `order_id, sequence` | 8 |
| `reconciliation_records` | `reconciliation_id` | 13 |

#### Phase 22 experiments

Source: `src/data_access/experiment_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `experiment_artifacts` | `artifact_id` | 10 |
| `experiment_results` | `run_id` | 25 |
| `experiment_runs` | `run_id` | 17 |
| `experiments` | `experiment_id` | 44 |
| `hypothesis_families` | `family_id` | 6 |

#### Phase 5 fusion

Source: `src/data_access/fusion_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `canonical_event_participants` | `canonical_event_id, entity_id, role` | 5 |
| `canonical_event_reports` | `canonical_event_id, report_id` | 2 |
| `canonical_events` | `canonical_event_id` | 17 |
| `fusion_contradictions` | `contradiction_id` | 6 |
| `fusion_decisions` | `decision_id` | 9 |
| `fusion_review_cases` | `review_id` | 7 |
| `fusion_timeline` | `entry_id` | 8 |

#### Phase 16 execution governance

Source: `src/data_access/governance_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `environment_comparisons` | `comparison_id` | 7 |
| `execution_alerts` | `alert_id` | 10 |
| `execution_journal` | `entry_id` | 7 |
| `execution_metrics` | `session_id, at` | 3 |
| `limit_breaches` | `breach_id` | 10 |
| `missed_trades` | `missed_id` | 16 |
| `promotion_requests` | `request_id` | 13 |
| `readiness_assessments` | `assessment_id` | 6 |
| `session_day_state` | `session_id, day` | 10 |
| `session_events` | `session_id, sequence` | 9 |
| `system_health_readings` | `session_id, at, capability` | 7 |
| `trade_outcomes` | `outcome_id` | 55 |
| `trading_sessions` | `session_id` | 25 |

#### Phase 6 event studies (legacy)

Source: `src/data_access/impact_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `event_studies` | `study_id` | 21 |
| `event_study_returns` | `study_id, window_name` | 13 |
| `event_study_volatility` | `study_id, window_name` | 7 |
| `event_study_volume` | `study_id, window_name` | 9 |

#### Phase 25.7 operational market data

Source: `src/data_access/market_data_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `market_data_bars` | `instrument_id, bar_start` | 14 |
| `market_data_cycles` | `cycle_id` | 16 |
| `market_data_state` | `instrument_id` | 16 |

#### Phase 21 memory

Source: `src/data_access/memory_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `memory_pattern_evidence` | `pattern_id, memory_version, experience_id` | 4 |
| `memory_patterns` | `pattern_id, memory_version` | 29 |
| `memory_snapshots` | `snapshot_id` | 11 |
| `trading_experiences` | `subject_kind, subject_id, horizon, memory_version` | 41 |

#### Model promotion

Source: `src/data_access/model_promotion_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `model_promotions` | `promotion_id` | 19 |

#### Phase 9 models

Source: `src/data_access/model_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `model_baseline_comparisons` | `evaluation_id, baseline_name, metric_name` | 5 |
| `model_evaluations` | `evaluation_id` | 13 |
| `predictions` | `prediction_id` | 16 |
| `trained_models` | `trained_model_id` | 22 |

#### Phase 2 news

Source: `src/data_access/news_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `article_entities` | `article_id, entity_type, entity_id` | 3 |
| `ingestion_checkpoints` | `checkpoint_id` | 9 |
| `news_articles` | `article_id` | 27 |
| `raw_articles` | `raw_id` | 5 |

#### Phase 19 outcomes

Source: `src/data_access/outcome_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `outcome_aggregates` | `aggregate_id` | 35 |
| `outcome_measurement_revisions` | `subject_kind, subject_id, horizon, method_version, revision` | 22 |
| `outcome_measurements` | `subject_kind, subject_id, horizon, method_version` | 44 |

#### Phase 13 paper

Source: `src/data_access/paper_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `paper_accounts` | `account_id` | 9 |
| `paper_alerts` | `alert_id` | 8 |
| `paper_checkpoints` | `checkpoint_id` | 11 |
| `paper_control_actions` | `action_id` | 8 |
| `paper_events` | `session_id, sequence` | 10 |
| `paper_fills` | `fill_id` | 21 |
| `paper_health` | `session_id, at, component` | 7 |
| `paper_latency` | `session_id, at, stage` | 4 |
| `paper_orders` | `order_id` | 30 |
| `paper_positions` | `session_id, instrument_id` | 7 |
| `paper_reconciliations` | `session_id, at` | 8 |
| `paper_sessions` | `session_id` | 20 |
| `paper_snapshots` | `snapshot_id` | 19 |

#### TD-35 fusion consumption (local)

Source: `src/data_access/pipeline_consumption_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `pipeline_run_consumption` | `consumption_id` | 13 |

#### TD-35 run ledger (local)

Source: `src/data_access/pipeline_runs_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `pipeline_run_staging` | `run_id` | 8 |
| `pipeline_runs` | `run_id` | 11 |

#### Point-in-time labels (opt-in)

Source: `src/data_access/pit_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `pit_event_baselines` | `observation_id, study_version` | 23 |
| `pit_event_labels` | `observation_id, label_definition, window_name` | 35 |
| `pit_label_revisions` | `observation_id, label_definition, window_name, recomputed_digest` | 10 |

#### Phase 11 portfolio and risk

Source: `src/data_access/portfolio_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `allocation_changes` | `proposal_id, instrument_id` | 8 |
| `allocation_proposals` | `proposal_id` | 7 |
| `order_intents` | `intent_id` | 11 |
| `portfolio_state_snapshots` | `snapshot_id` | 19 |
| `portfolios` | `portfolio_id` | 7 |
| `positions` | `position_id` | 12 |
| `risk_constraint_sets` | `version` | 5 |
| `risk_constraints` | `constraint_set_version, constraint_id` | 9 |
| `risk_decisions` | `decision_id` | 18 |
| `risk_violations` | `decision_id, constraint_id, scope, applies_to` | 10 |

#### Price cache

Source: `src/data_access/price_cache_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `price_cache_requests` | `instrument_id, interval, range_start, range_end` | 6 |
| `price_cache_vintage_checks` | `instrument_id, interval, checked_at` | 8 |
| `price_candle_cache` | `instrument_id, interval, timestamp` | 11 |
| `price_candle_vintages` | `instrument_id, interval, timestamp, vintage_id` | 12 |

#### Phase 7-8 research

Source: `src/data_access/research_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `research_features` | `observation_id, qualified_name` | 9 |
| `research_labels` | `observation_id, name` | 7 |
| `research_observations` | `observation_id` | 19 |

#### Phase 1 canonical reference data

Source: `src/data_access/schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `companies` | `company_id` | 4 |
| `exchanges` | `exchange_id` | 4 |
| `instruments` | `instrument_id` | 5 |
| `news_sources` | `source_id` | 5 |
| `sectors` | `sector_id` | 2 |
| `securities` | `security_id` | 4 |

#### Phase 10 signal evaluation

Source: `src/data_access/signal_outcome_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `signal_evaluations` | `evaluation_id` | 17 |
| `signal_outcomes` | `signal_id, horizon` | 19 |

#### Phase 10 signals

Source: `src/data_access/signal_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `signal_contributions` | `signal_id, prediction_id` | 11 |
| `signal_strategies` | `strategy_id, version` | 9 |
| `signal_suppressions` | `signal_id, reason` | 2 |
| `signals` | `signal_id` | 40 |

#### Phase 25 trading loop

Source: `src/data_access/trading_loop_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `loop_account_states` | `cycle_id, broker_id, account_id, method_version` | 21 |
| `paper_loop_sessions` | `session_id` | 21 |
| `paper_validation_reviews` | `review_id` | 8 |
| `paper_validations` | `validation_id` | 30 |
| `position_actuals` | `cycle_id, instrument_id, method_version` | 12 |
| `position_deltas` | `cycle_id, instrument_id, method_version` | 10 |
| `position_targets` | `cycle_id, instrument_id, method_version` | 11 |
| `reconciliation_baselines` | `baseline_id` | 11 |
| `session_runner_leases` | `scope` | 7 |
| `signal_eligibility` | `cycle_id, signal_id, method_version` | 12 |
| `trade_lineage` | `lineage_id` | 19 |
| `trading_cycle_stages` | `cycle_id, stage` | 9 |
| `trading_cycles` | `cycle_id` | 25 |
| `trading_loop_audit` | `audit_id` | 9 |
| `trading_mode` | `singleton` | 8 |
| `trading_mode_history` | `entry_id` | 8 |

#### walk-forward-v1 persistence

Source: `src/data_access/walk_forward_schema.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `walk_forward_assignments` | `run_id, fold, observation_id` | 5 |
| `walk_forward_folds` | `run_id, fold` | 17 |
| `walk_forward_predictions` | `run_id, fold, observation_id, model_name` | 9 |
| `walk_forward_runs` | `run_id` | 15 |

#### Legacy news store

Source: `src/news_database.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `articles` | `article_id` | 16 |

#### Legacy portfolio simulator

Source: `src/portfolio_history.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `portfolio_snapshots` | `id` | 6 |

#### Legacy recommendations

Source: `src/recommendation_log.py` · Database: `marketlens.db` (production / CI)

| Table | Primary key | Columns |
|---|---|---|
| `recommendations` | `id` | 9 |

#### Intraday capture

Source: `src/capture/schema.py` · Database: `data/capture/intraday_capture.db` (local)

| Table | Primary key | Columns |
|---|---|---|
| `capture_archive_log` | `instrument_id, bar_start` | 6 |
| `capture_events` | `event_id` | 6 |
| `capture_instances` | `instance_id` | 17 |
| `capture_mappings` | `instrument_id` | 7 |
| `capture_quote_samples` | `session_id, tick_at, instrument_id` | 14 |
| `capture_session_members` | `session_id, instrument_id` | 6 |
| `capture_sessions` | `session_id` | 13 |
| `capture_ticks` | `session_id, tick_at` | 13 |
| `capture_universe_versions` | `version` | 4 |
| `intraday_feature_values` | `instrument_id, cutoff, feature_id, feature_version` | 7 |

#### Frozen research executions (F.6B-D)

Source: `scripts/research_f6b.py` · Database: `marketlens_corpus_v2.db` (protected research corpus)

| Table | Primary key | Columns |
|---|---|---|
| `research_candidate_results` | `execution_id, cell_id` | 19 |
| `research_executions` | `execution_id` | 16 |

#### Corpus and snapshot registry (F.7)

Source: `src/adaptive/corpus_versioning.py` · Database: `marketlens_corpus_v2.db` (protected research corpus)

| Table | Primary key | Columns |
|---|---|---|
| `corpus_versions` | `version_id` | 13 |
| `cross_version_event_map` | `mapping_id` | 8 |
| `recovery_provenance` | `record_type, record_id, recovery_run_id` | 7 |
| `recovery_runs` | `recovery_run_id` | 13 |
| `research_snapshots` | `snapshot_id` | 19 |

#### T7 rebuild provenance

Source: `scripts/rebuild_t7_research_database.py` · Database: isolated research artifact (new file per build)

| Table | Primary key | Columns |
|---|---|---|
| `t7_derivation_provenance` | `output_table, row_scope` | 6 |
| `t7_input_provenance` | `table_name` | 4 |
| `t7_run` | `t7_run_id` | 4 |

#### pit-baseline-v1 isolated artifact

Source: `scripts/run_pit_baseline.py` · Database: isolated research artifact (new file per build)

| Table | Primary key | Columns |
|---|---|---|
| `baseline_run` | `key` | 1 |
| `canonical_event_reports` | `canonical_event_id, report_id` | 1 |
| `event_evidence` | — | 1 |

#### TD-29/30 isolated artifact

Source: `src/research/td29_td30_remediation.py` · Database: isolated research artifact (new file per build)

| Table | Primary key | Columns |
|---|---|---|
| `pit_candle_availability` | `instrument_id, interval, timestamp` | 3 |
| `remediation_feature_provenance` | `observation_id, qualified_name` | 3 |
| `remediation_label_provenance` | `observation_id, label_definition, window_name` | 8 |
| `remediation_run` | `key` | 1 |
| `remediation_source_inventory` | `item` | 1 |
| `remediation_table_status` | `table_name` | 1 |

## 7. Relationships (principal joins)

```mermaid
erDiagram
  articles ||--o{ article_entities : "article_id"
  articles ||--o{ article_event_links : "article_id"
  events ||--o{ article_event_links : "event_id"
  events ||--o{ event_evidence : "event_id"
  canonical_events ||--o{ canonical_event_reports : "canonical_event_id"
  events ||--o{ canonical_event_reports : "report (event) id"
  canonical_events ||--o{ event_studies : "event_id"
  event_studies ||--o{ research_observations : "event + instrument"
  research_observations ||--o{ research_features : "observation_id"
  research_observations ||--o{ research_labels : "observation_id"
  research_observations ||--o{ pit_event_labels : "observation (opt-in)"
  trained_models ||--o{ model_evaluations : "trained_model_id"
  trained_models ||--o{ predictions : "model id"
  predictions ||--o{ signal_contributions : "prediction"
  signals ||--o{ signal_contributions : "signal_id"
  signals ||--o{ outcome_measurements : "subject"
  predictions ||--o{ outcome_measurements : "subject"
  outcome_measurements ||--o{ error_attributions : "subject"
```

Join columns are named as in the schema modules; the diagram shows principal relationships, not
enforced foreign keys: only 9 `REFERENCES` clauses exist across all schema code, and `PRAGMA foreign_keys = ON` appears in 2 places. [VERIFIED] TD-27 records that nothing
checked whether `research_observations.event_id` still resolves; T3 added the measurement
(`canonical_reference_integrity` in `scripts/audit_research_integrity.py`). [REPORTED]

## 8. M03 additions: new tables, views, indexes and owners (2026-11-20/29)

**Status: implemented locally, committed only locally, not deployed.** Verification: hermetic test modules run in a disposable copy (`TESTED`) and static checks; results in [`docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md`](missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md). Nothing here ran against a real or protected database, a broker or the network, and no workflow selects a new version.

Every table below is **additive**: created with `CREATE TABLE IF NOT EXISTS` on its owner's write path (a dry
run is `mode=ro` or an in-memory copy, M02), never dropped, never backfilled. The declared writer of every
production table is in `src/data_access/table_owners.py`, enforced statically by `tests/safety/test_table_owners.py`
(one owner per table; shared tables name each writer and why; isolated artifact builders listed explicitly).

| Table / view / index | Owner (writer) | Kind | Purpose | Item |
|---|---|---|---|---|
| `fusion_contradiction_resolutions` (+ `idx_fcr_contradiction`) | `src/fusion/resolutions.py` | append-only | who resolved which contradiction, when | QB-046 |
| `canonical_event_corroboration` | `src/fusion/resolutions.py` (shared with `scripts/fuse_events.py`, which deletes the state of a row it prunes) | versioned state | `corroboration-v2` beside the v1 `canonical_events` state | QB-046 |
| view `fusion_contradictions_dedup_v1` | `src/fusion/resolutions.py` | read-only view | one row per legacy duplicate group | QB-044 |
| `research_feature_revisions` | `src/research/revisions.py` | append-only | every recomputation that changes a stored feature value (old/new value, digests, time, run) | QB-191 |
| `research_label_revisions` | `src/research/revisions.py` | append-only | changed / removed stage-6 labels | QB-192 |
| `pit_event_baseline_revisions` | `src/impact/pit_study.py` (schema `src/data_access/pit_schema.py`) | append-only | changes to final baseline outcome fields | QB-082 |
| `error_attribution_revisions`, `attribution_subject_basis` | `src/attribution/pipeline.py` | append-only / basis | re-diagnosis history; the outcome status each attribution was made on | QB-120 |
| `trading_experience_revisions` | `src/memory/experience.py` | append-only | previous experience row before a changed rebuild | QB-123 |
| `trading_experiences_v2` (+ unique `idx_experience_v2_id`) | `src/memory/experience.py` | versioned table | `memory-v2` experiences, keyed also by outcome and attribution versions | QB-123 |
| `governance_revisions` | `src/data_access/governance_history.py` | append-only | previous governance/audit declarations (e.g. a window upgrade) | QB-196 |
| unique `uq_signals_identity_hash` | `scripts/migrate_unique_indexes.py` via `src/data_access/unique_index_migrations.py` | index, `--apply` only | one signal per identity hash | QB-241 |
| unique partial `uq_predictions_current_model_observation` + columns `predictions.superseded_by`, `superseded_at` | as above; supersession written by `src/modeling/inference.py` | index + additive columns, `--apply` only | one current prediction per (model, observation) | QB-193 |
| `article_ingest_refusals` | `src/news_database.py` | append-only | articles refused with a named reason (`missing_url`) | QB-022 |
| columns `articles.provider`, `publisher`, `channel` | `src/news_database.py` | additive provenance | who delivered, who published, through which channel (NULL = unknown for legacy rows) | QB-023, QB-027 |
| `article_cluster_members` | `src/news_database.py` | append-only | `cluster-v1` cross-run group membership (legacy store) | QB-021 |
| `news_fetch_outcomes` | `src/news/fetch_outcomes.py` | append-only | per-run, per-source fetch outcome | QB-026 |
| `article_clusters` (+ `idx_article_clusters_article`) | `scripts/migrate_news_to_canonical.py` | append-only | cross-source group membership (canonical store) | QB-020 |
| `article_entity_link_provenance` | `src/entities/link_provenance.py` | first-seen provenance | when, by which resolver/registry and method a link was first produced | QB-037 |
| `price_fetch_outcomes` | `scripts/cache_price_candles.py` (schema `src/data_access/price_cache_schema.py`) | append-only | every price fetch attempt and its outcome | QB-061 |
| `research_features_inputs_v2` | `scripts/compute_features.py` | versioned table | `feature-inputs-v2` values (never over v1) | QB-092 |

Additional append-only / immutable rules (extends §5):

| Record | Rule | Enforced by |
|---|---|---|
| Fusion contradictions | deterministic id, `ON CONFLICT DO NOTHING`; legacy duplicates kept | `scripts/fuse_events.py` |
| Fusion review cases | `resolved` and `created_at` never reset | `scripts/fuse_events.py` |
| Final PIT baselines | outcome fields immutable; differences → `pit_event_baseline_revisions` | `src/impact/pit_study.py` |
| Research features / stage-6 labels | changes logged; foreign labels never deleted | `src/research/revisions.py` |
| Execution fills | conflict updates commission fields only; never deleted | `src/data_access/execution_repository.py` |
| Audit / governance tables | append-only; a protected autoresearch window is never downgraded | `src/autoresearch/*`, `src/challengers/workflow.py`, `src/data_access/governance_history.py` |
| `news_articles.duplicate_of` | an existing value is never rewritten | `scripts/migrate_news_to_canonical.py` |
| Raw payloads | archived (verified) before any prune | `scripts/reduce_database_size.py` |

Not changed: `fusion_timeline` (D5), canonical identities, fingerprints and recipes (D3), the `source-tiers-v1`
table. Still `INSERT OR REPLACE` (with revision rows where noted): `risk_decisions`, `risk_violations`,
`order_intents` (revisions kept, owner question O-M03-2), `trade_outcomes`, and the tables listed in
`docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/STATIC_CHECKS.md`.

## 9. M04 additions and corrections (2026-11-30 / 12-01)

**Status of everything below: implemented and TESTED in disposable copies; committed locally on `quanonic-local-m01-m03` (second local commit, never pushed); NOT deployed.** A workflow change takes effect only after an owner-authorized push.

**New tables and columns** (all additive; NULL on rows written before M04):

| Object | Owner (writer) | Kind | Purpose | Item | Deployed? |
|---|---|---|---|---|---|
| `signal_status_transitions` | `src/data_access/signal_repository.py` | append-only | every signal status change, for status-as-of | QB-112 | No |
| `signal_provenance` | `src/signals/provenance.py` | append-only | lineage of each new signal, same transaction | P2 | No |
| `event_study_inputs` | `scripts/build_event_studies.py` | provenance | inputs digest of each study (`event-study-inputs-v1`) | QB-078 | No |
| `trained_models.evaluation_contract_version`, `model_evaluations.evaluation_contract_version` | `scripts/train_models.py` | additive column | NULL = `evaluation-contract-v1` | WP-4 | No |
| `predictions.model_status`, `predictions.selection_policy` | `src/modeling/inference.py` | additive column | status and policy at prediction time | QB-111 | No |
| `signals.validation_config_version`, `signals.identity_version` | `src/data_access/signal_repository.py` | additive column | `signal-identity-v2` | QB-105 | No |

**§5 with a "Deployed?" column (QB-208).** "Deployed" means committed AND running on GitHub. The local commits of
M01–M04 are not pushed, so nothing introduced by them is deployed. The table in §5 is not edited; this one
supersedes its "Enforced by" reading:

| Record (§5 and the M03 extension) | Enforced by | Introduced | Deployed? |
|---|---|---|---|
| Technical debt register append-only | process; prefix-hash checks in mission reports | before M01 | process only (not code) |
| Protected D20 ledger | `src/research/protected_ledger.py` | before M01 | NOT VERIFIED offline (code on local `main`; GitHub not checked) |
| Publication ledger | `src/pipeline/db_publication.py` | TD-35 (local) | **No** — not bootstrapped; workflows on GitHub still use the committed flow |
| Resolved PIT labels immutable | `src/impact/pit_study.py` | 2026-11-13 (local) | **No** (opt-in path, `QUANT_PIT_PATH` not enabled) |
| Settled outcomes never overwritten | `src/outcomes/pipeline.py` | 2026-11-13 (local) | **No** |
| Retired models kept | `src/modeling/promotion.py` | before M01 | NOT VERIFIED offline |
| Signals superseded, never deleted | `src/domain/signal_models.py`, repository | before M01 | NOT VERIFIED offline |
| Capture universe byte-pinned | `config/capture_universe_v1.json`, `.gitattributes` | before M01 | NOT VERIFIED offline |
| Every M03 rule (fusion contradictions, review cases, PIT baselines, revisions, fills, governance, `duplicate_of`, raw payloads) | see §8 | M03 (local commit) | **No** |
| Every M04 rule above | see this section | M04 (local commit) | **No** |

**Corrections** (the earlier text is not edited; details in
[M04_DOCUMENTATION_CORRECTIONS.md](M04_DOCUMENTATION_CORRECTIONS.md)): §2's "10 such statements" — the code has 9
executable `ALTER TABLE … ADD COLUMN` sites under `src/data_access/` (7 before M04, 2 added by M04) (QB-213); the
schema declares 7 executable `REFERENCES` clauses, not 9 (QB-187); the "six unused feature tables" of TD-09 are
listed with their current writers (QB-251).
