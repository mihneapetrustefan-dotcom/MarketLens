# Quanonic — product and system overview

> **Brand:** Quanonic · **Technical identity:** MarketLens (repository, Python packages, database names — never renamed)
> **Documentation date:** 2026-11-17 · **Code baseline:** branch `fix-historical-retention`, HEAD `f224abc`, plus 190 uncommitted working-tree entries
> Evidence tags are defined in [README.md](README.md#evidence-classification).

## 1. What Quanonic is

Quanonic is a **research and decision-support platform for listed instruments** that tries to turn
financial news into a measured, auditable claim about price impact. It is implemented as the
MarketLens Python code base: a set of batch stages that run on GitHub Actions over one SQLite
database, plus local tools for research, paper trading and intraday data capture. [VERIFIED:
`run_daily.py`, `.github/workflows/pipeline.yml`, `src/`]

It contains two generations of functionality that coexist:

| Generation | What it does | Entry point | Status |
|---|---|---|---|
| **News-intelligence pipeline** (legacy, "Phase 0–2") | Collects RSS/API news, scores sentiment and impact with lexicons, emits BUY/SELL-style *recommendations* per entity, renders a public HTML dashboard, sends email alerts | `run_daily.py` via `daily.yml` (3×/day) | Operational on GitHub (REPORTED); heuristic, not a validated predictor |
| **Quantitative research platform** ("Phase 3–25.9") | Entity resolution → events → fused canonical events → price cache → event studies → observations, features, labels → models → predictions → signals → outcomes → attribution, memory, experiments; plus portfolio, risk, backtest, paper and broker layers | `pipeline.yml` (Sun/Wed) and per-stage `scripts/*.py` | Running on GitHub on the **legacy label path**; the point-in-time corrections exist only in uncommitted local code |

The two share the same database (`articles` table and its successors), but **only the second is a
quantitative research system**. The legacy recommendations are lexicon heuristics and must not be
confused with model predictions. [VERIFIED: `src/recommendation_engine.py`, `src/sentiment_engine.py`]

## 2. What the platform is designed to accomplish

1. Collect news continuously, deduplicate it, and attach entities (companies, tickers, sectors).
2. Extract typed **events** from articles and **fuse** multiple reports of the same real-world event
   into **canonical events** with corroboration and contradiction tracking.
3. Measure what prices did around each event (**event studies**) without using information that was
   not available at the event's cutoff.
4. Build research **observations** (pre-event features + post-event labels), train simple
   interpretable models, and evaluate them against **mandatory baselines**.
5. Turn predictions into explainable **signals** only through a validator with explicit thresholds.
6. Measure **outcomes** of every prediction and signal, attribute errors, keep a structured
   **memory**, and propose **experiments** — without ever promoting a model automatically.
7. Provide portfolio, risk, backtest and paper-trading machinery, with a broker boundary that
   **cannot place real-money orders** by construction.

## 3. Intended users and workflows

| User | Workflow | Where |
|---|---|---|
| Owner / researcher | Reads dashboards and reports, approves methodology and model promotion, authorizes protected tests | `docs/`, `promote_model.py` (human-in-the-loop) |
| Engineer / Claude Code session | Extends stages, adds tests, writes reports, keeps the technical debt register | `src/`, `scripts/`, `tests/`, `docs/TECHNICAL_DEBT_REGISTER.md` |
| GitHub Actions | Runs the daily news pipeline and the twice-weekly research pipeline | `.github/workflows/` |
| Local Windows host | Intraday capture from the IBKR Client Portal Gateway (currently **disabled**) | `deploy/windows/capture_task.ps1`, `scripts/run_capture.py` |

## 4. Supported instruments and markets

[VERIFIED: `src/ticker_registry.py`, `src/marketdata/calendar.py`, `src/impact/session_labels.py`,
`config/capture_universe_v1.json`]

* **US equities and ETFs** — the only asset class with full point-in-time support
  (NYSE session calendar, close-availability rules, SPY benchmark leg).
* **Crypto** — collected and studied on the legacy path; **excluded** from `pit-session-v1` labels
  (no session to align with SPY).
* **BVB (Bucharest Stock Exchange)** — recognized by registries; excluded from point-in-time labels
  (no verified close-time rule, no candles).
* **FX, indices, commodities** — display-only macro instruments in the dashboard
  (`src/market_instruments.py`).
* **Capture universe** — 31 instruments (NASDAQ/NYSE/ARCA incl. SPY), versioned in
  `config/capture_universe_v1.json` and byte-pinned by a test.

## 5. Research versus decision support versus execution

These are deliberately separate layers. Confusing them is the most common way to misread the system.

| Layer | Produces | Can it trade? | Current reality |
|---|---|---|---|
| Research (studies, observations, features, labels) | Measurements | No | Running (legacy labels) |
| Modeling | Trained models + evaluations | No | Runs; **no model has ever been promoted** |
| Prediction | `predictions` rows | No | Scheduled with `predict.py --experimental` because no ACTIVE model exists |
| Signals | `signals` rows (long/short/neutral, strength, confidence, validity) | No | Generated from experimental predictions; decision-support only |
| Portfolio / risk | Proposals, risk decisions | No | Manual workflows; not audited end-to-end |
| Backtest / paper | Simulated fills | Simulated only | Manual; not validated |
| Execution (broker boundary) | Order intents → paper broker / IBKR paper | Paper only, behind explicit gates | Never connected in this documentation mission; live money refused in code |

See [SIGNALS_OUTCOMES_AND_ATTRIBUTION.md](SIGNALS_OUTCOMES_AND_ATTRIBUTION.md) and
[PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md](PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md).

## 6. Experimental versus operational functionality

| Operational on GitHub (REPORTED, scheduled) | Implemented locally, **not deployed** | Experimental / shadow / research-only |
|---|---|---|
| Daily news pipeline (`daily.yml`) | Point-in-time labels, outcomes `v2`, walk-forward default (2026-11-13) | Adaptive decision layer (`src/adaptive/`, all flags off) |
| Research pipeline stages 1–16 (`pipeline.yml`) on legacy labels | TD-35 Stage 2 publication protocol (content-addressed assets, CAS ledger) | Autonomous research loop (`src/autoresearch/`) — questions/proposals only on schedule |
| Database publication | Fusion input gate, run ledger, manifest v2 | Challengers, experiments (`run_experiment.py --propose` drafts only) |
| | Ten defect fixes of 2026-11-12 | Isolated baselines (`run_first_baseline.py`, `run_v4_baseline.py`, `run_pit_baseline.py`) |

Important: the scheduled GitHub workflows still run the **committed** code at the branch they are
dispatched from. The 190 uncommitted local changes — including every point-in-time correction —
are **not on GitHub**. [VERIFIED: `git status`; REPORTED: handover]

## 7. What the platform does not claim

* **No demonstrated predictive edge.** No model has demonstrated predictive value on real market
  data. All model-quality evidence for the point-in-time methodology is on synthetic fixtures.
  [VERIFIED: `docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md` §1, §5, §9]
* **No production model.** No model has status `ACTIVE`; promotion requires a named human, a reason
  and a passing gate (`src/modeling/promotion.py`).
* **No real-money trading.** `ExecutionSafety.allow_real_orders` is permanently `False`
  (`src/execution/safety.py`); `IBKR_ENVIRONMENT=live` is refused (`src/execution/adapters/ibkr/config.py`).
* **No validated paper track record.** Paper and IBKR-paper machinery exist; capture has 0 of 20
  qualifying real-time sessions. [REPORTED: project memory, handover]
* **No investment advice.** Signals and legacy recommendations are research outputs.

## 8. Current limitations (summary)

| Area | Limitation | Canonical page |
|---|---|---|
| Labels | Scheduled default path still uses legacy look-ahead-biased labels | [POINT_IN_TIME_METHODOLOGY.md](POINT_IN_TIME_METHODOLOGY.md) |
| Models | No real-data evaluation under the corrected methodology | [MODELING_AND_EVALUATION.md](MODELING_AND_EVALUATION.md) |
| Publication | TD-35 B-1, B-2, B-3, B-6 open | [DEPLOYMENT_AND_RELEASE_GOVERNANCE.md](DEPLOYMENT_AND_RELEASE_GOVERNANCE.md) |
| Identity | Canonical-id churn orphans studies/observations (TD-20, partly addressed) | [DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md](DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md) |
| Testing | Full suite unsafe to run on this laptop; guarded runner not yet approved | [TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md) |
| Execution | Portfolio, risk engine, backtest, IBKR adapter and trading loop not audited | [PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md](PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md) |
| Commits | 190 local changes uncommitted; one local-only branch | [ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md](ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md) |

The complete status classification is in [PROJECT_STATUS_AND_ROADMAP.md](PROJECT_STATUS_AND_ROADMAP.md).
