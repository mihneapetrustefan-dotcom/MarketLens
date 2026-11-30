# System architecture

> Canonical page for: package structure, boundaries, interfaces, control flow, failure handling,
> fail-closed rules, versioning contracts and major architectural decisions.
> Stage-by-stage data movement is in [DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md](DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md);
> per-package detail is in [SUBSYSTEM_REFERENCE.md](SUBSYSTEM_REFERENCE.md).

## 1. High-level architecture

MarketLens is a **batch architecture over a single SQLite database per environment**. There is no
server process, no message bus and no HTTP API. Every stage is a Python script in `scripts/` that
opens the database file, reads what earlier stages wrote, and writes its own tables. Library code
lives in `src/`. GitHub Actions sequences the stages; locally, the same scripts run by hand.
[VERIFIED: `scripts/`, `.github/workflows/pipeline.yml`, `src/execution/service.py` docstring
"WHY THIS IS NOT AN HTTP API"]

```mermaid
flowchart LR
  subgraph Sources
    RSS[RSS feeds<br/>src/sources.py]
    API[Finnhub / Alpha Vantage / FRED]
    POLY[Polygon.io candles]
    IBKR[IBKR Client Portal<br/>local only]
  end
  subgraph GitHub_Actions
    DAILY[daily.yml<br/>run_daily.py]
    PIPE[pipeline.yml<br/>16 stages]
    CI[tests.yml]
  end
  subgraph Store
    DB[(marketlens.db<br/>SQLite)]
    REL[[Release db-latest<br/>content-addressed assets]]
    LEDGER[[branch db-publication-ledger<br/>CAS pointer, local code only]]
    ARCH[(data/archives/*.jsonl.gz<br/>git-tracked)]
  end
  subgraph Local_Windows
    CAP[capture_supervisor / run_capture]
    CAPDB[(data/capture/intraday_capture.db)]
    RESEARCH[isolated research artifacts<br/>T6B, T7, baselines]
  end
  RSS --> DAILY
  API --> DAILY
  DAILY --> DB
  POLY --> PIPE
  DB <--> PIPE
  DB --> REL
  REL --> DB
  REL -.pointer.- LEDGER
  DAILY --> ARCH
  IBKR --> CAP --> CAPDB
  DB -.copied, read-only.-> RESEARCH
  CI -.tests only.-> CI
```

## 2. Package map and responsibilities

The library is organised by pipeline phase. "Phase N" names come from the original build plan and
are still used in docstrings and reports.

| Layer | Packages under `src/` | Owns | Phase |
|---|---|---|---|
| Foundation | `data_access`, `domain`, `providers` | Schemas, repositories, dataclasses, registry adapters | 0–1 |
| Ingestion | top-level legacy modules, `news` | Articles, cleaning, dedup, legacy scoring | 0–2 |
| Entities | `entities` | Tiered entity resolution, aliases, relationships | 3 |
| Events | `events` | Extraction, taxonomy, fingerprints, identity, retention, content hashes | 4 |
| Fusion | `fusion` | Blocking, scoring, corroboration, canonical events | 5 |
| Impact | `impact`, `marketdata`, `pointintime` | Price cache rules, event studies, point-in-time labels | 6 |
| Research | `research` | Observations, temporal joins, intraday datasets, protected ledger, TD-29/30 artifact | 7 |
| Features | `features` | Feature registry and library | 8 |
| Modeling | `modeling` | Algorithms, datasets, walk-forward, evaluation, inference, selection, promotion | 9 |
| Signals | `signals` | Strategies, validator, signal engine, signal evaluation | 10 |
| Portfolio & risk | `portfolio` | Valuation, exposure, sizing, constraints, risk engine | 11 |
| Backtest | `backtest` | Historical replay, simulated execution, performance | 12 |
| Paper | `paper` | Paper sessions, clock, freshness, controls | 13 |
| Execution | `execution`, `execution/adapters`, `execution/adapters/ibkr` | Broker-neutral gateway, order state machine, safety, IBKR adapter | 14–16 |
| Outcomes | `outcomes` | Outcome measurement `v1`/`v2`, aggregates | 19 |
| Attribution | `attribution` | Error detectors and review queue | 20 |
| Memory | `memory` | Experiences and patterns | 21 |
| Experiments | `experiments` | Experiment lab, evaluators, templates | 22 |
| Autoresearch | `autoresearch` | Observations → questions → hypotheses → queue (governed) | 23 |
| Challengers | `challengers` | Challenger registry, fair comparison, human review | 24 |
| Trading loop | `trading` | Paper-trading loop, session runner, mode and kill switch | 25–25.9E |
| Market data / capture | `marketdata`, `capture` | Operational quotes, bars, intraday capture store | 25.7–25.9H |
| Adaptive (shadow) | `adaptive` | Universe, market-data governor, allocation, thesis, horizon intelligence | 25.9I |
| Pipeline integrity | `pipeline` | Run ledger, fusion input gate, database publication (TD-35) | TD-35 |

Package sizes (files under `src/`): adaptive 36, data_access 45, domain 31, execution 29,
trading 17, modeling 14, autoresearch 12, marketdata 11, legacy top-level modules 45.
[VERIFIED: file inventory 2026-11-17]

## 3. Dependency structure

The graph below is **computed from the `src.*` import statements** of every module (parse-only,
2026-11-17). `domain` and `data_access` are imported by almost every package and are omitted for
readability; the number on an edge is the count of import statements. [VERIFIED]

```mermaid
flowchart TD
  entities --> providers
  impact --> marketdata
  impact --> pointintime
  impact --> news
  features --> impact
  features --> marketdata
  features --> pointintime
  research --> features
  research --> impact
  research --> marketdata
  modeling --> impact
  modeling --> marketdata
  outcomes --> impact
  outcomes --> marketdata
  attribution --> outcomes
  experiments --> autoresearch
  experiments --> modeling
  autoresearch --> experiments
  challengers --> autoresearch
  challengers --> experiments
  challengers --> modeling
  backtest --> portfolio
  backtest --> modeling
  paper --> backtest
  paper --> portfolio
  execution --> backtest
  execution --> paper
  marketdata --> execution
  trading --> execution
  trading --> marketdata
  trading --> portfolio
  trading --> backtest
  trading --> modeling
  trading --> research
  capture --> marketdata
  capture --> execution
  capture --> features
  capture --> research
  capture --> trading
  pipeline --> events
  fusion
  signals
  memory
  adaptive
```

Observations from the real graph (not from intent):

* `signals`, `memory`, `fusion` and `adaptive` import only `domain`/`data_access`. They communicate
  with other stages **through database tables**, not through Python calls.
* `modeling` does not import `features` or `research`; training reads their tables.
* `experiments` ↔ `autoresearch` import each other (a cycle at package level).
* `data_access` imports `backtest`, `events`, `execution` and `paper` (schema helpers), and
  `domain` imports `events` — the foundation layer is not strictly at the bottom.

Two import conventions coexist (TD-10, accepted): the
quantitative packages import as `from src.x import …`; the legacy news pipeline imports top-level
modules (`from sources import …`) and therefore runs with `PYTHONPATH=src` (see `tests.yml` and
`run_daily.py`). [VERIFIED: `run_daily.py` imports, `.github/workflows/tests.yml`;
REPORTED: `docs/TECHNICAL_DEBT_REGISTER.md` TD-10]

## 4. Interfaces

| Interface | Convention | Example |
|---|---|---|
| Stage CLI | `--db PATH` (default `data/marketlens.db`), **dry run by default**, `--apply` to write | `scripts/fuse_events.py --apply` |
| Library API | Plain functions/classes taking an open `sqlite3.Connection` | `src/outcomes/api.py`, `src/memory/api.py` |
| Schema init | `initialize_*_schema(conn)`: `CREATE TABLE IF NOT EXISTS`, additive `ALTER TABLE ADD COLUMN` | `src/data_access/outcome_schema.py` |
| Domain objects | Frozen dataclasses and `str` enums in `src/domain/*_models.py` | `src/domain/signal_models.py` |
| Broker boundary | `ExecutionGateway` abstract interface; adapters: paper, disabled, IBKR | `src/execution/gateway.py` |
| Publication | `scripts/db_publication.py {download, verify-durability, publish, status, bootstrap}` | used by every database workflow |

Most scripts default to `data/marketlens.db`; several research tools default to the corpus database
or to absolute recovery paths. **Always pass `--db` explicitly** to a disposable copy when running
scripts locally — see [SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md](SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md).

## 5. Data ownership

Each table has exactly one writing stage; consumers read. The architectural rule recorded on
2026-11-12 is "a stage replaces only rows it owns". [REPORTED: register entry 2026-11-12]

| Data | Owner (writer) | Main readers |
|---|---|---|
| `articles` (legacy), `news_articles` | `run_daily.py` / `src/news_database.py`; `migrate_news_to_canonical.py` | entity backfill, events |
| `article_entities` | `backfill_article_entities.py` | `populate_events.py` |
| `events` + report child tables | `populate_events.py` | `fuse_events.py` |
| `canonical_events`, `fusion_*` | `fuse_events.py` | studies, features, adaptive readers |
| `price_candle_cache`, `price_candle_vintages` | `cache_price_candles.py` | studies, features, outcomes, portfolio valuation |
| `event_studies*` | `build_event_studies.py` | observations |
| `research_observations/labels` | `build_research_observations.py` | features, training |
| `research_features` | `compute_features.py` | training, inference |
| `pit_event_labels/baselines` | `build_pit_labels.py` (opt-in) | training with `--label-version pit-session-v1` |
| `trained_models`, `model_evaluations`, `walk_forward_*` | `train_models.py` | selection, inference |
| `predictions` | `predict.py` | signals, outcomes |
| `signals`, `signal_contributions` | `generate_signals.py` | outcomes, portfolio |
| `outcome_measurements`, revisions, aggregates | `measure_outcomes.py` | attribution, memory |
| `pipeline_runs`, `pipeline_run_staging`, `pipeline_run_consumption` | `populate_events.py`, `fuse_events.py` (local code) | publication durability |

The full catalogue is in [DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md](DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md).

## 6. Control flow

* **Scheduled research run** (`pipeline.yml`): download the published database once → verify
  durability → 16 stages in dependency order on the same local file → publish once → commit the
  dashboard. Each stage is `continue-on-error`; scripts are idempotent and additive, so the next run
  continues from partial progress. [VERIFIED: `.github/workflows/pipeline.yml` header and steps]
* **Daily news run** (`daily.yml`): download → `run_daily.py` → sync `news_articles` → archive old
  articles → size guard → push archives → publish → commit report.
* **Local tools** follow the same dry-run/`--apply` convention and must target copies.

## 7. Failure handling and fail-closed behaviour

"Fail closed" means: a check that cannot be shown to pass counts as failed. It is implemented at
these points (all VERIFIED in source; deployment status in brackets):

| Control | Where | Behaviour | Deployed? |
|---|---|---|---|
| Fusion input gate | `src/pipeline/fusion_input_gate.py` | Fusion refuses input not attributable to a confirmed `populate_events` run (`populate-manifest-v2`); exit 3, nothing written | No (local) |
| Run ledger | `src/pipeline/run_ledger.py` | T0 start, T1 single transaction, T2 confirmation, reconciliation never backdates | No (local) |
| Publication CAS | `src/pipeline/db_publication.py` | Content-addressed assets; non-fast-forward pointer push rejected (exit 4); readers verify SHA-256 | No (local) |
| Fusion engine errors | `scripts/fuse_events.py` | Writes nothing and exits 1 if any report failed in the engine | No (local) |
| Point-in-time exclusions | `src/impact/pit_study.py`, `src/modeling/dataset.py` | Unresolvable labels/features are `excluded` with a named reason, never imputed | No (local, opt-in) |
| Model selection | `src/modeling/selection.py` | Only `ACTIVE` models score by default; otherwise `NO_VALIDATED_MODEL_AVAILABLE` | Yes |
| In-sample refusal | `src/modeling/inference.py` | `predict.py` skips observations inside the model's training window | No (local) |
| Signal validator | `src/signals/validator.py` | Candidates below thresholds are suppressed with a reason | Yes (thresholds) |
| Real-money refusal | `src/execution/safety.py` | `allow_real_orders` is permanently `False`; `assert_not_real_money` raises | Yes |
| Capture ordering | `src/capture/stack.py` | Capture gateway built with ordering forced off (`capture_only`) | Local only |

Workflow-level failure handling: pipeline stages are `continue-on-error`; the final summary step
reports which stages failed so "a partial run does not look green". [VERIFIED: `pipeline.yml`]

## 8. Versioning contracts

A change of meaning is a new version, never an overwrite. The identifiers below are exact.

| Identifier | Meaning | Defined in |
|---|---|---|
| `v1` (labels) | Legacy event-study labels in `research_labels` | `src/modeling/dataset.py` (`LEGACY_LABEL_VERSION`) |
| `anchor-v1`, `anchor-v2` | Legacy price-anchor methods (Phase 25.9B) | `src/impact/anchoring.py`, `src/impact/label_readiness.py` |
| `pit-availability-v1` | When a candle's close/volume became knowable | `src/marketdata/candle_availability.py` |
| `pit-session-v1` | Session-exact label definition | `src/impact/session_labels.py` (`LABEL_DEFINITION`) |
| `pit-study-v1` | Point-in-time event study | `src/impact/pit_study.py` |
| `price-basis-v1` | Split-adjustment vintage rule | `src/marketdata/price_basis.py` |
| `pit-features-v1` / `all-numeric-v1` | Training/scoring feature policy (PIT / legacy) | `src/modeling/dataset.py` |
| `walk-forward-v1` | Expanding walk-forward validation | `src/modeling/walk_forward.py` |
| `eval-contract-v1` | Evaluation metrics, baselines, intervals | `src/modeling/evaluation.py` |
| outcome `v1` / `v2` | Outcome methodology (default / point-in-time) | `src/domain/outcome_models.py` |
| `pit-baseline-v1` | Isolated research baseline artifact | `scripts/run_pit_baseline.py` |
| `report-content-v1`, `fusion-decision-eq-v1` | Content-equality recipes | `src/events/content_hash.py` |
| `populate-manifest-v1/-v2`, `populate-output-digest-v1/-v2`, `populate-input-v1` | Run-ledger manifests and digests | `src/pipeline/run_ledger.py` |
| `fusion-input-v1` | Digest of reports a fusion run consumed | `src/pipeline/fusion_input_gate.py` |
| `db-publication-ledger-v1` | Publication ledger entry schema | `src/pipeline/db_publication.py` |
| `td35-stage2-v1`, `td35-stage2-scope-c-v1` | Pipeline-run schema versions | `src/data_access/pipeline_runs_schema.py`, `pipeline_consumption_schema.py` |
| `td29-td30-remediation-v1`, `td29-td30-verifier-v1` | Isolated research artifact builder/verifier | `src/research/td29_td30_*.py` |
| `report_set`, `fingerprint` | Canonical identity schemes | `src/events/identity.py` |

## 9. Major architectural decisions (made)

| Decision | Rationale (short) | Source |
|---|---|---|
| One SQLite database, published as a GitHub Release asset, not in git | Size limit; atomic download/upload per run | `migrate_db_to_release.yml` (retired stub), register TD-21 |
| One download / one upload per research run | 11 chained workflows would multiply race windows | `pipeline.yml` header |
| Stages are idempotent and additive; `continue-on-error` | Partial progress is safe; a failed stage does not discard others | `pipeline.yml` |
| Pure-Python models, zero external ML dependencies | Auditability, determinism | `src/modeling/algorithms.py` |
| Point-in-time correctness as a structural rule, versioned beside legacy | Never rewrite history; compare methods side by side | `src/pointintime/view.py`, quant engine report |
| Promotion only by a named human with a reason | No automatic production exposure | `src/modeling/promotion.py` |
| Real money structurally impossible in this phase | Three independent layers | `src/execution/safety.py` |
| Capture in a dedicated local database | Production DB is CI-owned; capture is local, IBKR-session bound | `src/capture/schema.py` |
| Content-addressed publication with CAS pointer | `--clobber` lost updates between concurrency groups | TD-35 Scope B report |

Open decisions are recorded in [ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md](ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md).
