# Data flow and pipeline architecture

> Canonical page for: the data lifecycle, every scheduled stage, the 27 workflows, triggers,
> failure conditions, publication/durability boundaries and the opt-in point-in-time path.
> Table definitions: [DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md](DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md).
> Methodology of each research stage: [QUANTITATIVE_RESEARCH_ARCHITECTURE.md](QUANTITATIVE_RESEARCH_ARCHITECTURE.md).

## 0. Two versions of every workflow — read this first

The 27 workflow files in the working tree are **not** what GitHub runs. [VERIFIED 2026-11-17]

| | Committed at `HEAD` (`f224abc`) — what GitHub runs | Local working tree (uncommitted) |
|---|---|---|
| Workflow files | 26 | 27 (adds untracked `bootstrap_db_publication.yml`); 24 files modified |
| Database transfer | `gh release download db-latest …` / `gh release upload … --clobber` (one mutable asset) | `scripts/db_publication.py download/publish` (content-addressed asset + compare-and-swap pointer) |
| Durability check | none | `db_publication.py verify-durability` before any stage |
| Point-in-time steps 6b / 8b / 11b | absent | present, gated on `vars.QUANT_PIT_PATH == 'enabled'` (not set) |
| Training validation | single split | walk-forward default |

Everything below describes the **local** version unless marked `[HEAD]`. Adopting it requires the
TD-35 prerequisites in [DEPLOYMENT_AND_RELEASE_GOVERNANCE.md](DEPLOYMENT_AND_RELEASE_GOVERNANCE.md).

## 1. The data lifecycle

```mermaid
flowchart TD
  A[News & filings<br/>RSS, Finnhub, Alpha Vantage, Google News RSS] --> B[articles / news_articles]
  B --> C[article_entities<br/>backfill_article_entities.py]
  C --> D[events + evidence<br/>populate_events.py]
  D --> E[canonical_events, fusion_*<br/>fuse_events.py]
  P[Polygon candles] --> F[price_candle_cache<br/>cache_price_candles.py]
  E --> G[event_studies*<br/>build_event_studies.py  LEGACY ANCHOR]
  F --> G
  G --> H[research_observations / research_labels<br/>build_research_observations.py]
  E --> PIT[pit_event_labels / baselines<br/>build_pit_labels.py  OPT-IN]
  F --> PIT
  H --> I[research_features<br/>compute_features.py  pit-availability-v1]
  I --> J[trained_models, model_evaluations, walk_forward_*<br/>train_models.py]
  PIT -.label-version pit-session-v1.-> J
  J --> K[predictions<br/>predict.py --experimental]
  K --> L[signals<br/>generate_signals.py]
  K --> M[outcome_measurements v1<br/>measure_outcomes.py]
  L --> M
  M -.method v2 opt-in.-> M2[outcome_measurements v2 + revisions]
  M --> N[error_attributions<br/>attribute_errors.py]
  N --> O[trading_experiences, memory_patterns<br/>build_memory.py]
  O --> Q[experiment drafts<br/>run_experiment.py --propose]
  O --> R[autoresearch questions<br/>run_research.py --questions]
  L -.manual.-> S[portfolio / risk / backtest / paper / execution]
```

Dashed arrows are opt-in or manual. Nothing in the scheduled path reaches portfolio, risk,
backtest, paper or execution. [VERIFIED: `pipeline.yml` has no such step]

## 2. Scheduled default research pipeline — `pipeline.yml`

Triggers: `cron '0 2 * * 0'` (Sunday, full run including the price cache, ~2h30m) and
`cron '0 2 * * 3'` (Wednesday, refresh without the price cache, ~7 min), plus `workflow_dispatch`
with inputs `include_price_cache` and `train`. Concurrency group `marketlens-data-write`, not
cancelled in progress; `timeout-minutes: 240`; `permissions: contents: write`. Secrets used:
`GITHUB_TOKEN`, `POLYGON_API_KEY`; variable: `QUANT_PIT_PATH`. [VERIFIED]

| Step | Script and arguments | Writes (main tables) | Condition | Failure handling |
|---|---|---|---|---|
| Download | `db_publication.py download` `[HEAD: gh release download]` | local `data/marketlens.db` | always | job fails closed if pointer/asset/digest invalid |
| Durability | `db_publication.py verify-durability` | ledger `verified_run` event (in publish CAS) | always | publish is skipped unless this succeeds |
| 1 | `backfill_article_entities.py --apply` | `article_entities` | always | `continue-on-error` |
| 2 | `populate_events.py --apply` | `events`, `event_evidence`, `event_instruments`, `event_participants`, `event_sectors`, `article_event_links`, `pipeline_runs`, `pipeline_run_staging` | always | idem; T1 single transaction |
| 3 | `fuse_events.py --apply` | `canonical_events`, `canonical_event_reports`, `canonical_event_participants`, `fusion_*`, `pipeline_run_consumption` | always | gate rejection → exit 3, nothing canonical written |
| 4 | `cache_price_candles.py --include-unstudied` | `price_candle_cache`, `price_cache_requests`, `price_cache_vintage_checks`, `price_candle_vintages` | Sunday or `include_price_cache=true` | Polygon errors logged; TD-25 SPY minute 403 |
| 5 | `build_event_studies.py --apply` | `event_studies`, `event_study_returns`, `event_study_volatility`, `event_study_volume` | always | legacy anchor (look-ahead, see PIT page) |
| 6 | `build_research_observations.py --apply` | `research_observations`, `research_labels` | always | deletes only its own rows |
| 6b | `build_pit_labels.py --apply` | `pit_event_labels`, `pit_event_baselines`, `pit_label_revisions` | `vars.QUANT_PIT_PATH == 'enabled'` | **opt-in, not enabled** |
| 7 | `compute_features.py --apply` | `research_features` | always | `pit-availability-v1` applied (local code) |
| 8 | `train_models.py --apply` | `trained_models`, `model_evaluations`, `model_baseline_comparisons`, `walk_forward_*` | `train=true` and step 7 succeeded | walk-forward default (local) `[HEAD: single split]` |
| 8b | `train_models.py --apply --label-version pit-session-v1` | as step 8 | `QUANT_PIT_PATH` + step 7 + step 6b succeeded | **opt-in, not enabled** |
| 9 | `predict.py --apply --experimental` | `predictions` | always | `--experimental`: no ACTIVE model exists |
| 10 | `generate_signals.py --apply` | `signals`, `signal_contributions`, `signal_suppressions` | always | validator suppresses with reasons |
| 11 | `measure_outcomes.py --apply --predictions` | `outcome_measurements` (`v1`), `outcome_aggregates` | always | |
| 11b | `measure_outcomes.py --apply --predictions --method-version v2 --no-aggregates` | `outcome_measurements` (`v2`), `outcome_measurement_revisions` | `QUANT_PIT_PATH` | **opt-in, not enabled**; no aggregates |
| 12 | `attribute_errors.py --apply` | `error_attributions`, `attribution_evidence`, `attribution_review_queue` | always | |
| 13 | `build_memory.py --apply` | `trading_experiences`, `memory_patterns`, `memory_pattern_evidence`, `memory_snapshots` | always | |
| 14 | `run_experiment.py --propose --apply` | `experiments` (drafts only — "nothing is run") | always | |
| 15 | `run_research.py --questions --apply` | `autoresearch_observations`, `autoresearch_questions` | always | no experiments run |
| 16 | `build_dashboard.py` | `docs/index.html` (file) | always | |
| Publish | `db_publication.py publish` `[HEAD: gh release upload --clobber]` | release asset + ledger commit | `always() && verify_durability succeeded` | stale writer: exit 4, not published |
| Dashboard commit | git commit/push of `docs/` | repository | only after a successful publish | |
| Report | summary of stage outcomes | job log | always | partial runs do not look green |

## 3. Daily news pipeline — `daily.yml`

Triggers: `cron '0 13 * * *'`, `'30 16 * * *'`, `'15 21 * * *'` (UTC) and `workflow_dispatch`.
Concurrency group `marketlens-daily-pipeline` (different from the research group — see TD-19).
Secrets: `ALPHA_VANTAGE_API_KEY`, `FINNHUB_API_KEY`, `FRED_API_KEY`, `SMTP_*`, `ALERT_EMAIL_TO`,
`GITHUB_TOKEN`. [VERIFIED]

1. Download database (`db_publication.py download`).
2. `run_daily.py`: RSS collection (`src/rss_collector.py`, feeds in `src/sources.py`), optional
   Finnhub/Alpha Vantage collectors, processing (`src/pipeline_core.py`: cleaner → duplicate detector
   → company/ticker/sector detection → sentiment → impact → event detection), persistence
   (`src/news_database.py`, table `articles`), confidence and recommendation engines, upgrade/downgrade
   tracking, email alert, legacy backtest of logged recommendations, yfinance market data, risk score,
   macro instruments, FRED indicators, economic calendar, source credibility, dashboard
   (`docs/index.html`). Secondary stages are wrapped in `_safe_stage` and degrade to fallbacks.
3. `migrate_news_to_canonical.py` (sync `news_articles`, TD-02) — `continue-on-error`.
4. `archive_old_articles.py --keep-days 60` → `data/archives/articles_YYYY-MM.jsonl.gz`.
5. Since M09 (A9.7) an explicit, logged skip. The former `reduce_database_size.py --keep-days 14` call had no
   `--archive-dir`, so the M03 guard (QB-025) pruned nothing and the step only ran `VACUUM`; no row changes
   either way. The script and its guard are unchanged and still run from `reduce_db_size.yml` on dispatch.
6. Commit and push the archives **before** the database is published (2026-11-12 fix).
7. Publish the database; then commit the report.

Weekly historical backfill (`run_weekly_backfill.py`, Google News RSS) is a local entry point; no
workflow in the repository invokes it. [VERIFIED: grep of `.github/workflows/`]

## 4. Workflow catalogue (all 27 files)

| File | Display name | Trigger | Concurrency group | Scripts | Notes |
|---|---|---|---|---|---|
| `pipeline.yml` | Research Pipeline (all stages, automatic) | cron Sun/Wed 02:00 UTC + dispatch | `marketlens-data-write` | 18 stage scripts + `db_publication.py` | §2 |
| `daily.yml` | MarketLens Daily Pipeline | cron 13:00, 16:30, 21:15 UTC + dispatch | `marketlens-daily-pipeline` | `run_daily.py`, archive, migrate, reduce, publication | §3 |
| `archive_articles.yml` | MarketLens Daily Pipeline (**same name**) | dispatch only | `marketlens-data-write` | same as daily | Stale duplicate of `daily.yml`; schedule disabled 2026-09-11 after collisions |
| `tests.yml` | Tests | push to `main`, pull_request | — | `unittest discover -s tests -t .`, `check_registry_collisions.py` | CI on Python 3.12 |
| `test_email.yml` | Test Email Setup | dispatch | — | `test_email_setup.py` (root) | SMTP secrets |
| `backfill_article_entities.yml` | Backfill Article Entities (Phase 3) | dispatch | `marketlens-data-write` | `backfill_article_entities.py` | |
| `populate_events.yml` | Populate Events (Phase 4) | dispatch | `marketlens-data-write` | `populate_events.py` | runs `verify-durability` (local) |
| `fuse_events.yml` | Fuse Events (Phase 5) | dispatch | `marketlens-data-write` | `fuse_events.py` | |
| `cache_price_candles.yml` | Cache Price Candles (Phase 6, step 1) | dispatch | `marketlens-data-write` | `cache_price_candles.py` | `POLYGON_API_KEY` |
| `build_event_studies.yml` | Build Event Studies (Phase 6, step 2) | dispatch | `marketlens-data-write` | `build_event_studies.py` | |
| `build_research_observations.yml` | Build Research Observations (Phase 7) | dispatch | `marketlens-data-write` | `build_research_observations.py` | |
| `compute_features.yml` | Compute Features (Phase 8) | dispatch | `marketlens-data-write` | `compute_features.py` | |
| `train_models.yml` | Train Models (Phase 9) | dispatch | `marketlens-data-write` | `train_models.py` | |
| `predict.yml` | Predict (Phase 9b - inference) | dispatch | `marketlens-data-write` | `predict.py` | |
| `generate_signals.yml` | Generate Signals (Phase 10) | dispatch | `marketlens-data-write` | `generate_signals.py` | |
| `evaluate_signals.yml` | Evaluate Signals (Phase 10) | dispatch | `marketlens-data-write` | `evaluate_signals.py` | |
| `evaluate_portfolio_risk.yml` | Evaluate Portfolio Risk (Phase 11) | dispatch | `marketlens-data-write` | `evaluate_portfolio_risk.py` | `contents: read` |
| `run_backtest.yml` | Run Backtest (Phase 12) | dispatch | `marketlens-data-write` | `run_backtest.py` | `contents: read` |
| `run_paper_session.yml` | Run Paper Session (Phase 13) | dispatch | `marketlens-data-write` | `run_paper_session.py` | |
| `run_trading_loop.yml` | Run Trading Loop (Phase 25, IBKR PAPER) | dispatch | `marketlens-data-write` | `audit_live_safety.py`, `run_trading_loop.py` | see execution page |
| `rebuild_dashboard.yml` | Rebuild Dashboard (All Phases) | dispatch | `marketlens-data-write` | `build_dashboard.py` | |
| `verify_phases.yml` | Verify Phases 0-5 | dispatch | — | `verify_phases.py` | `contents: read` (narrowed by Scope B) |
| `migrate_phase1.yml` | Phase 1 - Migrate Registries to Canonical Tables | dispatch | `marketlens-data-write` | `migrate_registries_to_canonical.py` | |
| `monthly_backfill.yml` | Phase 1 - Migrate Registries to Canonical Tables (**same name**) | dispatch | `marketlens-data-write` | `migrate_registries_to_canonical.py` | **byte-identical copy of `migrate_phase1.yml`** — its filename does not describe its content |
| `reduce_db_size.yml` | EMERGENCY - Reduce Database Size | dispatch | `marketlens-data-write` | `reduce_database_size.py` | |
| `migrate_db_to_release.yml` | MIGRATE - Move Database Out Of Git (run once) | dispatch | — | none | **Retired stub**: prints a refusal (Scope B) |
| `bootstrap_db_publication.yml` | BOOTSTRAP - Database publication ledger (operator, run once) | dispatch | `marketlens-db-publication-bootstrap` | `db_publication.py bootstrap` | **untracked**, never run; B-3 |

The two duplicate display names (`daily.yml`/`archive_articles.yml` and
`migrate_phase1.yml`/`monthly_backfill.yml`) are contradictions between filename and content; they
are recorded here and not "fixed" by this documentation mission.

## 5. Publication and durability boundaries

| Boundary | Committed `[HEAD]` | Local (TD-35 Stage 2) |
|---|---|---|
| Storage | Release `db-latest`, asset `marketlens.db`, overwritten with `--clobber` (delete-then-upload) | Immutable assets `marketlens-<sha256>.db` in release `db-latest`; never overwritten |
| Pointer | implicit (latest asset) | Last `publication` entry in `ledger/db-publications.jsonl` on branch `db-publication-ledger`, hash-chained (`db-publication-ledger-v1`) |
| Concurrency safety | concurrency groups only; two groups can race (TD-19) | git compare-and-swap: a stale writer is rejected (exit 4) |
| Reader verification | none | readers verify SHA-256; no fallback to the legacy asset |
| Durability | none | `verify-durability` records `verified_run` / `durability_revoked` in the ledger |
| Archives | pushed after DB upload `[HEAD]` | pushed **before** the DB is published |

Details, prerequisites and the adoption order: [DEPLOYMENT_AND_RELEASE_GOVERNANCE.md](DEPLOYMENT_AND_RELEASE_GOVERNANCE.md).

## 6. Experimental and opt-in stages

| Stage | How it is enabled | Default |
|---|---|---|
| 6b, 8b, 11b point-in-time path | repository variable `QUANT_PIT_PATH=enabled` | not set — **owner decision** |
| Training on PIT labels | `train_models.py --label-version pit-session-v1` | `v1` |
| Outcome method `v2` | `measure_outcomes.py --method-version v2` | `v1` |
| Single-split training | `train_models.py --validation single` | walk-forward (local) |
| Isolated real-data baseline | `scripts/run_pit_baseline.py` with `--source-authorized` and a protected window | never run on real data |
| Adaptive layer | `MARKETLENS_ADAPTIVE_*` flags | all off |

## 7. Local (non-GitHub) data flows

* **Intraday capture**: `deploy/windows/capture_task.ps1` → `scripts/capture_supervisor.py` →
  `scripts/run_capture.py` → `data/capture/intraday_capture.db`. Requires an authenticated IBKR
  Client Portal Gateway on `https://localhost:5000`. Scheduled task currently **not registered** on
  this laptop; last known state on the source laptop: Disabled. [VERIFIED/REPORTED]
* **Isolated research artifacts**: T6B, T7, TD-29/30 artifact, first/V4 baselines, corpus v2 —
  each built from a read-only source into a new file. See [SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md](SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md).

## 8. M04 changes to the pipeline and workflows (2026-11-30 / 12-01)

**Status of everything below: implemented and TESTED in disposable copies; committed locally on `quanonic-local-m01-m03` (second local commit, never pushed); NOT deployed.** A workflow change takes effect only after an owner-authorized push. Triggers, schedules and concurrency groups are unchanged in every workflow (static test).

**`pipeline.yml`.**

| Item | Change |
|---|---|
| QB-001 | A stage whose input stage did not succeed is skipped: 3←2, 6←5, 7←6, 9←7, 10←9, 11←10 (8←7 already), opt-in 6b←6 and 11b←10. The summary says `skipped (dependency N: outcome)`. |
| QB-002 | 6b, 8b and 11b count in the verdict. |
| QB-003 | The dashboard commit has an id (`commit_dashboard`), no `\|\| true`, and counts in the verdict. |
| QB-015 | `if: failure()` → `scripts/notify_workflow_failure.py`: one e-mail with the workflow file, run link and commit only. Also in `daily.yml`. |
| QB-188 / QB-187, O-M03-8, O-M03-4 | Report-only `scripts/data_health_report.py` step (orphans, unique-index READINESS — no migration is applied), summary + artifact. |
| QB-097 | Report-only `scripts/model_monitoring_report.py` step. |
| QB-078 | Stage 5 runs `--incremental`: a study whose inputs digest is unchanged is skipped (identical result, first `computed_at` kept). The digest includes the committed trees of the study code (`STUDY_CODE_PATHS`), so a dashboard or docs commit changes nothing; never skipped when that version is unknown. `build_event_studies.yml` (manual) still rebuilds everything. |

**All workflows.** QB-010: `timeout-minutes` on every job (240 cache prices/pipeline, 60 tests, 15 small, 120
others); Python is set up BEFORE the first `python3` call. QB-011: `permissions` everywhere (`test_email.yml` now
`contents: read`). QB-014: `pip install -r requirements.txt` wherever project code runs. Action pinning to SHAs is
DEFERRED (needs network; OG-3). QB-018: in `daily.yml` and `archive_articles.yml` the canonical sync (now also in
`archive_articles.yml`) must succeed before archiving; a skipped archive is stated in the summary.

**A1 (owner decision).** The CI working copy is `$RUNNER_TEMP/marketlens-ci/marketlens_ci.db` (`$ML_DB`, set once
per job through `GITHUB_ENV`); no workflow names `data/marketlens.db` or passes `--allow-protected-db`. Scripts that
default to an archive beside the database get `--archive-dir data/archives` (archives stay git-tracked);
`reduce_database_size.py` gets none (raw pruning stays unwired, O-M03-5).

**Effect of gating to know (OWNER awareness).** Stage 11 now needs stage 10 to succeed, which needs 9, 7, 6
and 5: a failure in any of them also postpones the measurement of EARLIER signals to the next successful run.

**New workflow.** `version_comparison.yml` (manual, `contents: read`, downloads, never publishes) — 28 workflows.

**Stage code.** QB-036: one batched entity lookup in `populate_events` (same id order). QB-256: `--since`/`--limit`
also bound archived rows. QB-057: fusion hydrates reports and reads stored decisions in batches. QB-058: a fusion
output naming an unmapped canonical id fails closed before any write (`fusion_timeline` untouched, D5). QB-240:
the counts the price cache REPORTS are rows actually inserted; the stored `row_count` of `price_cache_requests` and
`price_fetch_outcomes` keeps its meaning (rows fetched). QB-189: `run_daily.py`, `run_weekly_backfill.py` and
`migrate_registries_to_canonical.py` open through `open_pipeline_db` (foreign keys stay OFF there, unchanged).
