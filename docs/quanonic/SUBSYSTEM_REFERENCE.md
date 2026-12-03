# Subsystem reference

> Canonical catalogue of every package under `src/`. Each entry states purpose, main modules,
> inputs/outputs, interfaces, database tables, important tests, known limitations and whether the
> code is **connected to a scheduled production path**.
> "Scheduled" means invoked by a step of `pipeline.yml` or `daily.yml` (see
> [DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md](DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md)).
> Test counts come from a static replica of unittest discovery (6,639 tests, 2026-11-17).
> Module purposes are quoted/condensed from the modules' own docstrings. [VERIFIED unless marked]

**Connection legend:** **SCHEDULED** = runs on GitHub on a schedule · **SCHEDULED (local change)** =
scheduled, but the current behaviour exists only in uncommitted code · **OPT-IN** = scheduled step
gated off · **MANUAL** = only by `workflow_dispatch` or a local command · **SHADOW** = computes what
it *would* do, writes nothing that acts · **RESEARCH-ONLY** = isolated artifacts · **UNWIRED** = not
called by any entry point.

---

## Foundation

### `src/domain` — domain model (31 files)
* **Purpose:** frozen dataclasses and `str` enums for every phase (`*_models.py`), including the
  method-version constants (`OUTCOME_METHOD_VERSION = "v1"`, `OUTCOME_METHOD_VERSION_PIT = "v2"`, …).
* **Interfaces:** imported by almost every package. No I/O.
* **Tests:** `tests/domain/test_models.py` (26) plus per-package model tests.
* **Connection:** SCHEDULED (indirectly, everywhere).

### `src/data_access` — schemas and repositories (45 files)
* **Purpose:** `initialize_*_schema(conn)` functions (idempotent `CREATE TABLE IF NOT EXISTS`,
  additive `ADD COLUMN`) and repositories, e.g. `event_repository.py`, `signal_repository.py`,
  `article_archive.py`.
* **Outputs:** 226 distinct tables across schema modules (see the
  [schema catalog](DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md)).
* **Tests:** `tests/data_access/` (145): `test_schema`, `test_repositories`,
  `test_canonical_identity_schema`, `test_event_hydration_order`, `test_model_evaluations_nullability`,
  `test_article_archive`.
* **Limitations:** `model_schema.py` contains one non-additive table rebuild (drops NOT NULL on
  `model_evaluations.beats_all_baselines`); the foundation imports some higher packages.
* **Connection:** SCHEDULED.

### `src/providers` — registry adapters (2 files)
* **Purpose:** normalise the legacy registries (`company_registry.py`, `sector_registry.py`,
  `sources.py`, `source_credibility.py`) into Phase 1 canonical tables (`companies`, `exchanges`,
  `instruments`, `securities`, `sectors`, `news_sources`).
* **Interfaces:** `providers/base.py`, `providers/registry_adapter.py`; used by
  `scripts/migrate_registries_to_canonical.py` and `src/entities/index_builder.py`.
* **Tests:** `tests/providers/test_registry_adapter.py` (23).
* **Connection:** MANUAL (`migrate_phase1.yml` / `monthly_backfill.yml`); read by scheduled entity resolution.

### `src/pointintime` — structural look-ahead protection (1 file)
* **Purpose:** `view.py` — "structural protection against look-ahead bias": an as-of view that
  refuses rows not known at the cutoff.
* **Tests:** `tests/pointintime/test_view.py` (34).
* **Connection:** SCHEDULED (used by `impact` and `features`).

---

## Ingestion and entities

### Legacy top-level modules — news intelligence (45 files directly under `src/`)
* **Purpose:** the original news pipeline driven by `run_daily.py`: `rss_collector.py`,
  `finnhub_news_collector.py`, `alpha_vantage_news_collector.py`, `google_news_sources.py`,
  `news_cleaner.py`, `duplicate_detector.py`, `company_detector.py`, `ticker_detector.py`,
  `sector_detector.py`, `sentiment_engine.py` (+ `sentiment_lexicon.py`, English and Romanian),
  `impact_engine.py`, `event_detector.py`, `confidence_engine.py`, `recommendation_engine.py`,
  `recommendation_log.py`, `upgrade_downgrade_tracker.py`, `backtest_engine.py`, `market_data.py`
  (yfinance), `risk_score.py`, `fred_connector.py`, `economic_calendar.py`, `source_credibility.py`,
  `dashboard.py` (6,622 lines; renders `docs/index.html`), `email_notifier.py`, `news_database.py`.
* **Outputs:** tables `articles`, `recommendations`, `portfolio_snapshots`; files `docs/index.html`,
  `data/archives/*.jsonl.gz`.
* **Tests:** 45 root test modules (699 tests), all with mocked network access.
* **Limitations:** lexicon heuristics, not validated predictors; `api_collector.py` and
  `web_scraper.py` are "DEPRECATED, KEPT" (TD-08). `src/event_fusion.py` is the legacy fusion used by
  the dashboard, distinct from `src/fusion/`.
* **Connection:** SCHEDULED (`daily.yml`).

### `src/news` — Phase 2 ingestion pipeline (4 files)
* **Purpose:** provider abstraction → normalisation → multi-level deduplication → storage
  (`news_articles`, `raw_articles`, `ingestion_checkpoints`).
* **Tests:** `tests/news/` (107).
* **Limitations:** the 2026-11-12 audit reports that `src/news/*` ingestion **never runs in
  production**; `news_articles` is filled by `scripts/migrate_news_to_canonical.py` from `articles`
  (TD-02). [REPORTED] `src/impact` imports one helper from it.
* **Connection:** UNWIRED as an ingestion path; the canonical table is SCHEDULED via the daily sync.

### `src/entities` — entity resolution (4 files)
* **Purpose:** tiered resolution "TEXT → NORMALIZE → IDENTIFIER → EXACT ALIAS → FUZZY → CONTEXT →
  RESULT" (`resolver.py`), alias index (`alias_index.py`, `index_builder.py`), relationship graph
  and identity history (`relationships.py`).
* **Outputs:** `article_entities`, `entity_*` tables.
* **Entry point:** `scripts/backfill_article_entities.py` (stage 1).
* **Tests:** `tests/entities/` (84).
* **Limitations:** not re-audited in the 2026-11-12 transformation ("entity resolution" listed as not audited). [REPORTED]
* **Connection:** SCHEDULED.

---

## Events and fusion

### `src/events` — extraction, identity, retention (6 files)
* **Purpose:** `extractor.py` (tiered extraction), `taxonomy.py` (Category → Type → Subtype),
  `fingerprint.py` (new vs known event), `identity.py` (stable canonical identity, TD-20 T4;
  schemes `report_set` and `fingerprint`), `retention.py` (which derived rows a rebuild may delete),
  `content_hash.py` (`report-content-v1`, `fusion-decision-eq-v1`).
* **Outputs:** `events`, `event_evidence`, `event_instruments`, `event_participants`,
  `event_sectors`, `article_event_links`, `event_corrections` (via `data_access/event_repository.py`).
* **Entry point:** `scripts/populate_events.py` (stage 2; archive-aware scanning, TD-20 T5).
* **Tests:** `tests/events/` (193) and `tests/scripts/test_populate_events.py`,
  `test_event_retention.py`, `test_archive_aware_scanning.py`.
* **Limitations:** stable identity implemented but the production switch is "NOT taken" (owner);
  `events.ingestion_time` historical NULLs (TD-36, backfill not authorised). [REPORTED]
* **Connection:** SCHEDULED (local changes: run ledger, manifest v2, collection timestamps).

### `src/fusion` — event fusion (5 files)
* **Purpose:** report → candidate generation (`blocking.py`) → scoring and same/different decision
  (`scoring.py`, biased against false merges) → corroboration, source independence, contradictions
  (`corroboration.py`) → canonical events (`engine.py`).
* **Outputs:** `canonical_events`, `canonical_event_reports`, `canonical_event_participants`,
  `fusion_decisions`, `fusion_contradictions`, `fusion_review_cases`, `fusion_timeline`.
* **Entry point:** `scripts/fuse_events.py` (stage 3) behind `src/pipeline/fusion_input_gate.py`.
* **Tests:** `tests/fusion/` (47), `tests/scripts/test_fuse_events.py`, `test_td35_scope_c_fusion_gate.py`.
* **Limitations:** `clustering.py` is "BUILT, NOT WIRED" (TD-07); `fusion_contradictions` duplicates
  every run; review cases reset; `fusion_timeline` restamps (owner decision D5). [REPORTED]
* **Connection:** SCHEDULED (local change: input gate).

### `src/pipeline` — pipeline integrity, TD-35 Stage 2 (4 files)
* **Purpose:** `run_ledger.py` (T0/T1/T2 commit-confirmed availability, manifests and digests),
  `fusion_input_gate.py` (fail-closed fusion input), `db_publication.py` (content-addressed
  publication, CAS ledger).
* **Outputs:** `pipeline_runs`, `pipeline_run_staging`, `pipeline_run_consumption`; release assets
  and ledger commits (remote, when adopted).
* **Tests:** `tests/scripts/test_td35_*` (stage2 run ledger, scope B, scope C, manifest v2, B-4/B-5),
  `test_publication_hardening.py`.
* **Connection:** **not deployed** — local, uncommitted; requires TD-35 B-1/B-2/B-3.

---

## Prices, impact and research

### `src/marketdata` — price rules and operational market data (11 files)
* **Purpose (research side):** `calendar.py` (US equity session calendar, holiday table cached per
  year), `candle_availability.py` (`pit-availability-v1`), `price_basis.py` (`price-basis-v1`).
  **(Operational side, Phase 25.7):** `quotes.py` (batched IBKR quotes), `bars.py` (one-minute bars),
  `service.py`, `repository.py` (`market_data_state` upserted), `universe.py`, `prices.py`,
  `intraday.py` (research view of minute bars).
* **Tests:** `tests/marketdata/` (94): `test_candle_availability`, `test_price_basis`, `test_bars`,
  `test_quotes_and_freshness`, `test_separation_and_safety`.
* **Connection:** research rules SCHEDULED via stages 4, 7 and the opt-in stage 6b; operational
  quote service MANUAL (`scripts/run_market_data.py`).

### `src/impact` — event studies and labels (7 files)
* **Purpose:** `engine.py` legacy Phase 6 event study (windows `pre_60m`…`d20`); `calculations.py`;
  `anchoring.py` (`anchor-v1`, `anchor-v2`); `label_readiness.py` (anchor-v2 readiness for D20);
  `session_labels.py` (`pit-session-v1`); `pit_study.py` (`pit-study-v1`); `polygon_connector.py`
  (licensed Polygon.io connector).
* **Outputs:** `event_studies*` (legacy), `pit_event_labels`, `pit_event_baselines`, `pit_label_revisions`.
* **Entry points:** `scripts/build_event_studies.py` (stage 5), `scripts/build_pit_labels.py` (6b),
  `scripts/cache_price_candles.py` (uses the connector).
* **Tests:** `tests/impact/` (163): `test_pit_study` (26), `test_session_labels`, `test_anchoring`,
  `test_impact_engine`, `test_polygon_connector`, `test_label_readiness`.
* **Limitations:** the legacy engine is look-ahead biased (six defects L1–L6); see
  [POINT_IN_TIME_METHODOLOGY.md](POINT_IN_TIME_METHODOLOGY.md).
* **Connection:** legacy SCHEDULED; PIT OPT-IN.

### `src/research` — observations and research artifacts (7 files)
* **Purpose:** `builder.py` (cohorts, dataset builder, research-run registry), `temporal.py` (safe
  temporal joins), `intraday_context.py`, `intraday_dataset.py` (Phase 25.9F intraday labels),
  `protected_ledger.py` (single-use protected-test ledger), `td29_td30_remediation.py` and
  `td29_td30_verifier.py` (isolated PIT research artifact).
* **Outputs:** `research_observations`, `research_labels`, `research_features` (via scripts);
  isolated artifacts outside the production DB.
* **Tests:** `tests/research/` (326) — includes tests that read the real protected ledger; see
  [TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md).
* **Connection:** builder SCHEDULED (stage 6); remediation and ledger RESEARCH-ONLY.

### `src/features` — feature engine (3 files)
* **Purpose:** `engine.py` (registry, dependency graph, computation), `library.py` (21 feature
  definitions), `intraday.py` (Phase 25.9F intraday features).
* **Outputs:** `research_features` (via `scripts/compute_features.py`, stage 7).
* **Tests:** `tests/features/` (120), `tests/scripts/test_compute_features.py`,
  `test_feature_point_in_time.py`, `test_compute_features_archive.py`.
* **Limitations:** `FeatureEngine` cache key omits context (TD-34); two event features constant in T7 (TD-31). [REPORTED]
* **Connection:** SCHEDULED (local change: `pit-availability-v1`).

---

## Modeling, signals and outcomes

### `src/modeling` — models and evaluation (14 files)
* **Purpose:** `algorithms.py` (pure-Python baselines, ridge, logistic), `dataset.py`
  (`pit-features-v1`), `splits.py` (purge/embargo single split), `walk_forward.py`
  (`walk-forward-v1`), `evaluation.py` (`eval-contract-v1`), `engine.py`, `inference.py`,
  `selection.py`, `promotion.py`, `calibration.py`, `feature_information.py`, `first_baseline.py`,
  `v4_baseline.py`, `v4_feature_audit.py`.
* **Outputs:** `trained_models`, `model_evaluations`, `model_baseline_comparisons`, `predictions`,
  `walk_forward_*`, `model_promotions`.
* **Entry points:** `train_models.py` (8), `predict.py` (9), `promote_model.py` (human only).
* **Tests:** `tests/modeling/` (262), `tests/scripts/test_train_models.py`, `test_train_walk_forward.py`, `test_training_label_purge.py`.
* **Limitations:** no model ever promoted; no real-data evaluation under the corrected method.
* **Connection:** SCHEDULED (local change: walk-forward default, in-sample refusal).

### `src/signals` — signal generation (4 files)
* **Purpose:** `strategy.py` (`MLDirectionalStrategy`, `current_predictions`, `directional_view`),
  `validator.py` (thresholds), `engine.py` (identity, supersession, single transaction),
  `evaluation.py` (scores signals against outcomes).
* **Outputs:** `signals`, `signal_contributions`, `signal_suppressions`, `signal_strategies`,
  `signal_outcomes`, `signal_evaluations`.
* **Entry points:** `generate_signals.py` (stage 10), `evaluate_signals.py` (manual).
* **Tests:** `tests/signals/` (153).
* **Connection:** SCHEDULED (generation); evaluation MANUAL.

### `src/outcomes` — outcome measurement (6 files)
* **Purpose:** `measurement.py` (method `v1`, default), `measurement_v2.py` (method `v2`,
  point-in-time), `pipeline.py` (batch over signals and predictions), `analytics.py`
  (distributions), `api.py` (query surface).
* **Outputs:** `outcome_measurements`, `outcome_measurement_revisions`, `outcome_aggregates`.
* **Entry point:** `measure_outcomes.py` (stage 11; 11b opt-in).
* **Tests:** `tests/outcomes/` (179) incl. `test_outcome_method_v2` (32), `test_leakage`, `test_measurement_correctness`.
* **Connection:** `v1` SCHEDULED; `v2` OPT-IN.

### `src/attribution` — error attribution (6 files)
* **Purpose:** one deterministic detector per error type (`detectors.py`), ranking (`engine.py`),
  batch pipeline and review queue (`pipeline.py`), analytics, API.
* **Outputs:** `error_attributions`, `attribution_evidence`, `attribution_review_queue`.
* **Entry point:** `attribute_errors.py` (stage 12). **Tests:** `tests/attribution/` (134).
* **Connection:** SCHEDULED.

### `src/memory` — trading memory (5 files)
* **Purpose:** outcome + attribution + decision-time context → structured experience
  (`experience.py`); deterministic pattern extraction, "transparent aggregation, not learning"
  (`patterns.py`); as-of retrieval (`retrieval.py`).
* **Outputs:** `trading_experiences`, `memory_patterns`, `memory_pattern_evidence`, `memory_snapshots`.
* **Entry point:** `build_memory.py` (stage 13). **Tests:** `tests/memory/` (92).
* **Connection:** SCHEDULED.

---

## Research governance

### `src/experiments` — experiment lab (5 files)
* **Purpose:** frozen definition → dataset snapshot → chronological split → evaluate → robustness →
  decide (`engine.py`); registered arms and baselines (`evaluators.py`, "a registry, not a code
  path"); templates from memory/errors (`templates.py`).
* **Outputs:** `experiments`, `experiment_runs`, `experiment_results`, `experiment_artifacts`, `hypothesis_families`.
* **Entry point:** `run_experiment.py` (stage 14 runs `--propose` only). **Tests:** `tests/experiments/` (83).
* **Connection:** SCHEDULED for drafts only; execution MANUAL.

### `src/autoresearch` — governed research loop (12 files)
* **Purpose:** observations → questions → hypotheses → prioritisation → queue with budget → one
  bounded cycle (`cycle.py`); governance defences (`governance.py`); audit trail; controlled tool
  surface (`tools.py`); protected windows.
* **Outputs:** `autoresearch_*` tables (observations, questions, hypotheses, queue, cycles,
  candidates, conclusions, audit, protected windows, window usage, family state).
* **Entry point:** `run_research.py` (stage 15 runs `--questions` only). **Tests:** `tests/autoresearch/` (132).
* **Limitations:** the scheduled path observes and triages only; it does not run experiments or
  promote anything. Not an autonomous trading or modeling system.
* **Connection:** SCHEDULED (questions only).

### `src/challengers` — challenger models (5 files)
* **Purpose:** candidate → versioned challenger (frozen while evaluated) → fair comparison against a
  versioned baseline → human review "the only way out of the system".
* **Outputs:** `challengers`, `challenger_runs`, `challenger_results`, `challenger_queue`,
  `challenger_reviews`, `challenger_audit`.
* **Entry point:** `run_challenger.py`. **Tests:** `tests/challengers/` (90).
* **Connection:** MANUAL.

---

## Portfolio, simulation and execution

> None of these are on a scheduled path. None has been audited end-to-end in the November 2026
> missions. See [PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md](PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md).

| Package | Purpose (docstrings) | Main tables | Entry point | Tests | Connection |
|---|---|---|---|---|---|
| `src/portfolio` (8) | valuation from cached candles, exposure, sizing ("confidence is a gate, not a multiplier"), versioned constraints, risk engine, service | `portfolios`, `positions`, `allocation_*`, `risk_*`, `order_intents`, `portfolio_state_snapshots` | `evaluate_portfolio_risk.py` | 273 | MANUAL |
| `src/backtest` (9) | historical replay, simulated execution (`exec-sim-v1`), accounting, guards against look-ahead, performance, robustness | `backtest*`, `simulated_orders`, `simulated_fills` | `run_backtest.py` | 300 | MANUAL |
| `src/paper` (9) | paper session runner, controllable clock, data freshness, controls (emergency stop, circuit breakers), reconciliation | `paper_*` (13 tables) | `run_paper_session.py` | 314 | MANUAL |
| `src/execution` (29 incl. adapters) | broker-neutral gateway, order state machine, validation, policy/idempotency, reconciliation, safety and kill switch, governance (levels, promotion gates), limits, monitoring; adapters: paper, disabled, submission guard, IBKR | `broker*`, `execution_*`, `order_state_history`, `reconciliation_records`, governance tables | `run_execution.py`, `run_ibkr.py`, `run_operations.py` | 460 | MANUAL |
| `src/trading` (17) | paper-trading loop, session runner, durable mode and kill switch, leases (one operator per account), readiness, eligibility, targets → order intents, outcomes | `trading_*`, `paper_loop_sessions`, `position_*`, `trade_lineage`, `session_runner_leases` | `run_trading_loop.py`, `run_session.py` | 242 | MANUAL |

---

## Local data capture and adaptive layer

### `src/capture` — intraday capture (9 files)
* **Purpose:** dedicated capture store (`schema.py`), runner (one process, one universe, every
  regular session), versioned universe, quality and maturity grading, acceptance audit, host
  keep-awake, gateway assembly with ordering forced off (`stack.py`).
* **Outputs:** `data/capture/intraday_capture.db` tables `capture_*`, `intraday_feature_values`.
* **Entry points:** `capture_supervisor.py`, `run_capture.py`, `capture_status.py`,
  `capture_report.py`, `deploy/windows/capture_task.ps1`. **Tests:** `tests/capture/` (146).
* **Limitations:** 0 of 20 qualifying real-time sessions; requires an IBKR gateway login; task not
  registered on this laptop. [REPORTED]
* **Connection:** LOCAL / MANUAL.

### `src/adaptive` — adaptive decision layer (36 files)
* **Purpose:** Phase 25.9I-A…F.7 — feature flags (all off), cost governor, market-data attention,
  billing and entitlement, dynamic universe and admission, shadow capital allocator, position
  thesis and dynamic exit (shadow), event reassessment, horizon/model/signal inventories, sample
  adequacy, research snapshot and corpus versioning.
* **Outputs:** `adaptive_*` tables; corpus/snapshot registry tables (`corpus_versions`,
  `research_snapshots`, `recovery_runs`, …) in the corpus database.
* **Entry points:** `scripts/adaptive_*.py` (shadow/read-only), `signal_horizon_status.py`,
  `research_f6b/f6c/f6d.py`, `recover_historical_corpus.py`, `freeze_research_handoff.py`.
* **Tests:** `tests/adaptive/` (1,124) — **12 modules read the protected databases and 2 more read
  the capture database when those files are present** (see the test-safety section of
  [TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md)).
* **Limitations:** every flag is OFF and "off is the only state this phase has" (`flags.py`);
  "IT PROPOSES. IT DOES NOT DECIDE, AND IT CANNOT TRADE" (`allocator.py`).
* **Connection:** SHADOW / RESEARCH-ONLY.

---

## Coverage statement

All 28 directories listed in the mission plus the legacy top-level modules are covered above. No
package is described as operational unless a scheduled workflow step invokes it. The traceability
mapping (package → files → tests → docs → reports → limitations) is in
[TRACEABILITY_MATRIX.md](TRACEABILITY_MATRIX.md).
