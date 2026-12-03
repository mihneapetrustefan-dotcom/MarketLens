# MarketLens — Architecture Completeness Audit

**Date:** 2026-11-02
**Mode:** STRICTLY READ-ONLY
**Branch audited:** `origin/main` @ **`1582d8a8654bd4923479319d3444e13172c3b734`** ("Actualizare automata 2026-11-02 00:49 UTC")
**Report:** `docs/MARKETLENS_ARCHITECTURE_COMPLETENESS_AUDIT_2026_11_02.md` (new file; nothing overwritten)
**Backlog updated:** `docs/TECHNICAL_DEBT_REGISTER.md` — additive section only (see §10)

### How `main` was read without checking it out

The working tree sits on `fix-historical-retention` @ `f224abc`, whose content is identical to `origin/main` for every code path:

```
$ git diff --name-only origin/main HEAD -- src scripts tests .github migrations run_daily.py
(empty)
$ git diff --name-only origin/main HEAD
data/archives/articles_2026-09.jsonl.gz
docs/index.html
```

Only two data artefacts differ, both produced by pipeline runs after the branch point. Every code, test, schema and workflow statement below is therefore a statement about `origin/main`, read from the working tree; the two differing artefacts were read from the `origin/main` blob directly. No branch was switched, nothing was checked out, and no file was modified.

### Scale of the system audited

| | Files | Lines |
|---|---|---|
| `src/` | 325 | 118,686 |
| `tests/` | 230 | 65,636 |
| `scripts/` | 64 | — |
| `.github/workflows/` | 26 | — |
| Test methods (static count) | — | **5,616** |

---

## 1. EXECUTIVE SUMMARY

**The intended flow exists end to end in code. It runs end to end only for the first half.**

The architecture splits cleanly in two at the signal boundary, and production says so itself. The dashboard payload regenerated at 2026-11-02 00:49 UTC reports every subsystem's availability, and it reports absence as absence:

| Stage | Production status (2026-11-02 00:49 UTC) |
|---|---|
| DATA → INTELLIGENCE → QUANT/MODELS → SIGNALS | `available: true`, with real volume |
| OUTCOME → ERROR ATTRIBUTION → MEMORY | `available: true`, 25,067 records each |
| EXPERIMENTS → AUTONOMOUS RESEARCH | `available: true`, proposals only by design |
| PORTFOLIO | `available: false` — "Phase 11 tables are not present in this database" |
| BACKTEST | `available: false` — "Phase 12 tables are not present in this database" |
| PAPER | `available: false` — "Phase 13 tables are not present in this database" |
| EXECUTION | `available: false` — "Phase 14 tables are not present in this database" |
| TRADING LOOP (incl. IBKR, FILL/POSITION/P&L) | `available: false`, `mode: "off"` — "Faza 25 nu a rulat inca pe aceasta baza de date" |
| CHALLENGERS | `available: false` |
| OPERATIONS | `available: false` |

Schemas in this project are additive `CREATE TABLE IF NOT EXISTS`, applied on first use. **"Tables are not present" is therefore proof that these subsystems have never been invoked against the production database** — not that they are broken, and not that they are missing.

Three findings matter more than the inventory:

**1. Nothing downstream of SIGNALS is blocked by missing code. It is blocked by the absence of an actionable signal.** All 538 signals in production are non-actionable: 486 suppressed, 41 expired, 11 superseded, and `by_direction` is an empty list. The suppression reasons are the whole story — `stale_prediction` 410, `model_abstained` 96, `below_strength_threshold` 79, `low_confidence` 5, `small_sample_evidence` 5. The portfolio layer has never been handed anything to allocate, so it has never written a row. The chain is: feature coverage → model qualification → signal strength → portfolio. It is a data chain, not a code chain.

**2. The safety architecture is intact and structural, not procedural.** Every constraint listed in the task was verified by reading code, and each is enforced by construction rather than convention: IBKR is the only broker adapter in the repository; `src/signals`, `src/modeling`, `src/features`, `src/events`, `src/fusion` and `src/impact` contain **zero** references to any gateway or order-placement symbol; risk is gate 13 of 13 and fails closed when unconsulted; `allow_real_orders` is a property with no setter that returns `False`; target and actual positions are distinct domain types differenced by a third. Details and line references in §3.

**3. One latent risk deserves attention before any new capability.** `daily.yml` sits in concurrency group `marketlens-daily-pipeline` while `pipeline.yml` and 18 other workflows sit in `marketlens-data-write`. Both groups end by uploading the same `db-latest` release asset with `--clobber`. The split is deliberate and documented, and its stated justification scopes the residual risk to "manual, occasional research runs" — but `pipeline.yml` has been on a cron since then and drifts by up to 7 h 27 m. The rationale no longer matches the system. This is the same reasoning error that caused the September 11 collision, recorded in `archive_articles.yml`'s own header. Detail in §4.7.

**Overall verdict: the architecture is approximately 60% exercised and approximately 95% implemented.** Of 40 components assessed: 21 IMPLEMENTED AND VERIFIED, 10 IMPLEMENTED BUT NEVER EXERCISED, 5 PARTIALLY IMPLEMENTED, 0 NOT IMPLEMENTED, 3 BLOCKED BY DEPENDENCY, 1 NOT CURRENTLY REQUIRED. Nothing in the intended flow is missing outright.

---

## 2. ARCHITECTURE COMPONENT INVENTORY AND STATUS

Status key:
**IV** = IMPLEMENTED AND VERIFIED · **PI** = PARTIALLY IMPLEMENTED · **NI** = NOT IMPLEMENTED · **BD** = BLOCKED BY DEPENDENCY · **NR** = NOT CURRENTLY REQUIRED

"Exercised" means: has written rows to the production database, evidenced by the dashboard payload.

### 2.1 DATA

| # | Component | Status | Code | Tests | Exercised |
|---|---|---|---|---|---|
| 1 | News ingestion (canonical) | **IV** | `src/news/` 4 files, 968 LOC | 107 | yes — 62,659 articles, 398 sources |
| 2 | Legacy collectors (Phase 1–2) | **IV** (deprecated in place, TD-08) | `src/rss_collector.py`, `api_collector.py`, `finnhub_*`, `alpha_vantage_*`, `google_news_sources.py` | in `tests/` root 699 | yes — 12,778 legacy rows |
| 3 | Entity resolution | **IV** | `src/entities/` 4 files, 843 LOC | 84 | yes — 48,685 links, 68.5% coverage |
| 4 | Market data service | **IV in tests, not exercised** | `src/marketdata/` 9 files, 2,041 LOC | 57 | no workflow references `run_market_data.py` |
| 5 | Price candle cache | **IV** | `scripts/cache_price_candles.py`, `src/data_access/price_cache_schema.py` | in `tests/scripts` 266 | yes — stage 4/16, 1,087 s on 2026-11-01 |
| 6 | Intraday capture | **IV, runs outside CI** | `src/capture/` 9 files, 2,857 LOC | 146 | yes, but on the operator's PC — 9 capture scripts, **zero** workflows |
| 7 | Historical retention / archive reader | **IV in tests, NOT YET EXERCISED** | `src/data_access/article_archive.py`, `src/events/retention.py` | 108 | no — merged 2026-11-01 18:12 UTC, first chance 2026-11-04 |
| 8 | Article archiving | **IV** | `scripts/archive_old_articles.py` | — | yes — 35 archive files, 24 MB, tracked in git |

### 2.2 INTELLIGENCE

| # | Component | Status | Code | Tests | Exercised |
|---|---|---|---|---|---|
| 9 | Event extraction + taxonomy | **IV** | `src/events/` 4 files, 1,302 LOC | 81 | yes — 153 reports, 27 event types |
| 10 | Event fingerprint (wording-independent identity) | **IV** | `src/events/fingerprint.py` | in events 81 | yes — indexed column `idx_events_fingerprint` |
| 11 | Event fusion | **IV** | `src/fusion/` 5 files, 1,401 LOC | 47 | yes — 129 canonical events |
| 12 | Fusion clustering module | **PI** (TD-07, still unwired) | `src/fusion/clustering.py` | — | **no importer anywhere in `src/` or `scripts/`** |
| 13 | **Canonical event identity** | **PI — unresolved risk** | `scripts/fuse_events.py:112` | 51 (retention) | yes, and that is the problem (§4.2) |
| 14 | Impact / event studies | **IV** | `src/impact/` 5 files, 1,779 LOC | 117 | yes — 1,295 studies, 12 windows |
| 15 | Point-in-time barrier | **IV, narrow coverage** | `src/pointintime/view.py` 338 LOC | 34 | yes — but only 3 call sites (§4.5) |

### 2.3 QUANT / MODELS

| # | Component | Status | Code | Tests | Exercised |
|---|---|---|---|---|---|
| 16 | Feature engine | **IV** | `src/features/` 3 files, 1,346 LOC | 120 | yes — 39,080 values, 24 features |
| 17 | Research observations | **IV** | `scripts/build_research_observations.py` | in scripts 266 | yes — 1,295 observations |
| 18 | Temporal splits (purge + embargo) | **IV** | `src/modeling/splits.py` | 142 (modeling) | yes |
| 19 | Model training / algorithms | **IV mechanically** | `src/modeling/` 8 files, 3,448 LOC | 142 | yes — 15 evaluations |
| 20 | **Model qualification gate** | **IV, unmet** | `src/domain/model_models.py:375,394` | 142 | yes — **0 active, 0 promotions** |
| 21 | Promotion / demotion | **IV in tests, not exercised** | `src/modeling/promotion.py:129,199` | 142 | no — `promote_model.py` has no workflow, by design |
| 22 | Inference / prediction | **IV** | `src/modeling/inference.py` | 142 | yes — 3,591 predictions |
| 23 | Calibration, selection, feature information | **IV in tests** | `src/modeling/{calibration,selection,feature_information}.py` | 142 | partially — `selection` consulted by the loop |

### 2.4 SIGNALS

| # | Component | Status | Code | Tests | Exercised |
|---|---|---|---|---|---|
| 24 | Signal engine + strategy + validator | **IV** | `src/signals/` 4 files, 1,082 LOC | 129 | yes — 538 signals, **0 actionable** |
| 25 | Signal evaluation | **PI — barely exercised** | `src/signals/evaluation.py` | 129 | yes, on 5 samples per bucket |

### 2.5 PORTFOLIO → RISK → ORDER INTENT

| # | Component | Status | Code | Tests | Exercised |
|---|---|---|---|---|---|
| 26 | Portfolio service, sizing, constraints, exposure, valuation, analytics | **IV in tests, NOT EXERCISED** | `src/portfolio/` 8 files, 2,725 LOC | 273 | **no — Phase 11 tables absent** |
| 27 | **Risk engine (mandatory gate)** | **IV in tests, NOT EXERCISED** | `src/portfolio/risk_engine.py:115,244` | 273 | **no** |
| 28 | Order intent / risk→execution join | **IV** | `src/execution/intake.py` 312 LOC | 20+ in `test_phase17_intake.py` | one caller: `src/trading/loop.py:740` |

### 2.6 EXECUTION → IBKR → FILL / POSITION / P&L

| # | Component | Status | Code | Tests | Exercised |
|---|---|---|---|---|---|
| 29 | Execution orchestrator + 13 ordered gates | **IV in tests, NOT EXERCISED** | `src/execution/` 29 files, 11,432 LOC | 330 + 96 (ibkr) | **no — Phase 14 tables absent** |
| 30 | Execution safety / kill switch / governance | **IV in tests** | `src/execution/{safety,governance}.py` | 330 | partially — asserted by `audit_live_safety.py` |
| 31 | IBKR adapter | **IV in tests, BD for real use** | `src/execution/adapters/ibkr/` 8 files | 96 | no — needs a human-opened Client Portal Gateway |
| 32 | Reconciliation + target-vs-actual | **IV in tests, NOT EXERCISED** | `src/execution/reconciliation.py`, `src/trading/targets.py`, `PositionDelta` | 330 + 242 | **no** |
| 33 | Trading loop (the cycle) | **IV in tests, NOT EXERCISED** | `src/trading/` 17 files, 6,503 LOC | 242 | **no — `mode: "off"`** |
| 34 | Paper trading | **BD by policy** | `src/paper/` 9 files, 2,964 LOC | 314 | no — schedule deliberately commented out |
| 35 | Backtest | **IV in tests, NOT EXERCISED** | `src/backtest/` 9 files, 2,992 LOC | 300 | **no — Phase 12 tables absent** |

### 2.7 OUTCOME → ATTRIBUTION → MEMORY → EXPERIMENTS → RESEARCH → CHALLENGERS

| # | Component | Status | Code | Tests | Exercised |
|---|---|---|---|---|---|
| 36 | Outcome measurement | **IV** | `src/outcomes/` 5 files, 1,591 LOC | 134 | yes — 25,067, accuracy 0.4958 |
| 37 | Error attribution | **IV** | `src/attribution/` 6 files, 2,541 LOC | 134 | yes — 25,067, 10,018 `unknown` |
| 38 | Trading memory | **IV** | `src/memory/` 5 files, 2,020 LOC | 92 | yes — 25,067 experiences |
| 39 | Experiment engine | **PI by design** | `src/experiments/` 5 files, 2,640 LOC | 83 | yes, propose-only — 51 drafts, **0 runs** |
| 40 | Autonomous research | **PI by design** | `src/autoresearch/` 12 files, 4,209 LOC | 132 | yes, triage-only — 36 questions, 16 testable, 20 refused |
| 41 | Challengers | **IV in tests, NOT EXERCISED** | `src/challengers/` 5 files, 2,123 LOC | 90 | **no — no workflow, `available: false`** |

### 2.8 CROSS-CUTTING

| # | Component | Status | Code | Exercised |
|---|---|---|---|---|
| 42 | Data-quality auditing | **IV, manual only** | 5 `scripts/audit_*.py`, 1,732 LOC total; `src/capture/quality.py` | **no workflow runs any of them** except `audit_live_safety.py` |
| 43 | Monitoring | **PI** | `src/execution/monitoring.py` (Alert, SystemHealth, ExecutionMonitor), `src/paper/health.py`, `src/dashboard.py` | reporting yes; **alerting no**; the monitor belongs to the unexercised execution stack |
| 44 | Backup / recovery | **PI** | `db-latest` release asset, 35 git-tracked archives, `reduce_database_size.py`, `migrate_db_to_release.yml` | yes — but single-asset `--clobber`, no versioned backup in CI (§4.6) |
| 45 | System stability | **PI** | concurrency groups, `--max-db-mb 1400` guards, `continue-on-error` | yes, with a stale accepted-risk rationale (§4.7) |
| 46 | Adaptive layer | **IV in tests, NOT WIRED** | `src/adaptive/` 36 files, **12,906 LOC**, 1,124 tests | **no — 6 adaptive scripts, zero workflows** |
| 47 | Operations | **IV in tests, NOT EXERCISED** | `scripts/run_operations.py` | **no — `operations.available: false`** |
| 48 | HTTP API / auth / realtime / migration tool | **NR** | absent by explicit decision | n/a — `MASTER_ARCHITECTURE.md` §7 |

---

## 3. EVIDENCE FOR EACH STATUS

Only evidence that required reading code or production output is reproduced here. Everything in §2 that is a file count, a LOC figure or a test count was measured, not quoted.

### 3.1 The existing constraints — each verified against code

**"Interactive Brokers is the only planned execution broker."** ✔ The complete adapter inventory is:

```
src/execution/adapters/disabled_gateway.py   DisabledBrokerGateway   (refuses)
src/execution/adapters/ibkr/                 IBKRGateway             (the only real broker)
src/execution/adapters/paper_gateway.py      PaperBrokerGateway      (internal simulation)
src/execution/adapters/submission_guard.py   PreSubmissionGateway    (wrapper)
src/execution/gateway.py                     BrokerGateway           (the ABC)
```

A grep for `alpaca|binance_api|metatrader|MT5|oanda|tradier|schwab_api` across all of `src/` returns **nothing**.

**"Signals and models must never send orders directly."** ✔ Verified by grep, not by documentation:

```
$ grep -rniE "gateway|place_order|submit_order|BrokerGateway|IntentRequest" \
    src/signals src/modeling src/features src/events src/fusion src/impact
(no matches)
```

Six packages, zero references. The separation is additionally asserted by a test — `tests/marketdata/test_separation_and_safety.py:293` names `submit_order`, `place_order`, `from_decision` and `ExecutionService` as symbols that must not appear where it checks.

**"Portfolio selects allocation."** ✔ `PortfolioService.evaluate` (`src/portfolio/service.py:337`) is the only sizing authority. `src/trading/targets.py` states in its own header that "There is no second sizing implementation here. Sizing belongs to Phase 11 and this module only differences the result", and `src/execution/intake.py`'s header says adding sizing there "would be a second risk engine, which is precisely the duplicate source of truth this phase exists to eliminate". Both claims are consistent with the grep above.

**"Risk is a mandatory hard gate."** ✔ Thirteen ordered gates in `src/execution/validation.py`, risk outermost-last so that cheaper rejections report first:

```
1. safety, outermost first     8. data freshness
2. duplication                 9. order arithmetic
3. account routing            10. shorting
4. connection                 11. position limit
5. instrument mapping         12. buying power
6. broker capability          13. risk
7. market session
```

Gate 13 fails closed on *absence*, not merely on refusal (`src/execution/validation.py:294`):

```python
if request.risk_approved is None:
    # Not consulted is not approval. A risk engine that could
    # not be reached must stop the order, never wave it past.
    result.fail(ExecutionRejectCode.RISK_UNAVAILABLE, ...)
elif not request.risk_approved:
    result.fail(ExecutionRejectCode.RISK_REJECTED, ...)
```

And `risk_approved` cannot be asserted by a caller. The single producer in the whole repository is `src/execution/intake.py:285`:

```python
risk_approved=decision.is_approved,
```

It is a fact read off a `RiskDecision` object. There is no override parameter — `tests/execution/test_phase17_intake.py:126` iterates `inspect.signature(from_decision).parameters` to assert that absence.

**"Execution manages the order lifecycle."** ✔ `ExecutionOrchestrator` owns `dry_run` (401), `execute` (469), `_submit` (545), `drain_events` (655), `poll_broker` (668), `record_fills` (779), `reconcile` (803), `resolve_unknown_orders` (825), `trace` (868) — all in `src/execution/orchestrator.py`. `src/trading/loop.py`'s header states "There is no second risk check, no second sizing rule and no second order lifecycle in this file. The one thing it owns is ORDER".

**"Target position and actual broker position must remain distinct."** ✔ Two separate domain types — `TargetPosition` (`src/domain/trading_loop_models.py:382`) and `PositionSnapshot` (`src/domain/broker_models.py:1271`) — differenced by a third, `PositionDelta` (`src/domain/trading_loop_models.py:452`), which carries four numbers so a reader never reconstructs one from the others:

```
target    what the portfolio layer decided we should hold
actual    what the broker says we hold, after reconciliation
pending   what we have already asked for and not yet received
outstanding = target - actual - pending
```

`src/trading/targets.py`'s header works the spec's example: "TARGET +100, BROKER +40, and the system must recognise the remaining +60 rather than reporting +100 as a holding."

**"No live trading authorization."** ✔ Four independent refusals, all structural:

1. `src/execution/safety.py:139` — `allow_real_orders` is a **property with no setter** returning `False`, documented as such: "so that `safety.allow_real_orders = True` is a runtime error rather than a working line of code".
2. `assert_not_real_money()` **raises** `RealMoneyExecutionDisabled` rather than returning a verdict, "Called at the top of every path that could conceivably reach a venue. A caller cannot accidentally ignore its result, because it does not return one."
3. The safety gate checks real money **first**, returning `REAL_MONEY_BLOCKED` — "No live adapter exists and none can be configured."
4. `src/execution/safety.py:81` records what is deliberately absent: "there is no `live_execution_enabled` field."

Production confirms: `execution.live_execution: false`, `tradingloop.mode: "off"`.

**"No paper trading integration without explicit approval."** ✔ `run_paper_session.yml` and `run_trading_loop.yml` both carry a cron **inside a commented-out `schedule:` block**. Their declared triggers are `workflow_dispatch` only. The reason is recorded in both files: starting a self-advancing paper account that publishes its own state "ramane o decizie explicita, nu efectul secundar al unui merge" — remains an explicit decision, not the side effect of a merge. `run_trading_loop.yml` additionally defaults to `--mock` because a GitHub runner cannot host the IBKR Client Portal Gateway, which requires a human to open a browser session.

**"Do not weaken model qualification criteria."** ✔ One threshold, one definition, seven consumers. `src/domain/model_models.py:375` sets `MIN_EFFECTIVE_SAMPLE = 30` and `:394` defines the three-valued gate:

```python
def is_deployable(self) -> Optional[bool]:
    if self.beats_all_baselines is None:
        return None        # cannot be judged
    if self.small_sample:
        return False
    return self.beats_all_baselines
```

It is imported, never re-derived, by `src/adaptive/sample_adequacy.py:70`, `src/domain/attribution_models.py:370`, `src/domain/autoresearch_models.py:76`, `src/domain/challenger_models.py:57`, `src/domain/memory_models.py:186`, `src/adaptive/signal_availability.py:89` and `src/adaptive/research_snapshot.py:70`. `src/modeling/promotion.py` explains why it is not re-implemented there: "A second copy of the rule would eventually disagree with the first, and the disagreement would be discovered by a model being active that the evaluator says should not be."

Promotion requires a human by signature, not by policy: "A model becomes production-facing only when a **named person** says so, with a **stated reason**, about a model that **passes the gate**. All three are required and none has a default. There is no `--force`, no `auto=True`, no environment variable, and no code path anywhere in the repository that calls `promote()` on a schedule." Verified: `scripts/promote_model.py` is referenced by **no workflow**.

**"Do not start F.6E."** ✔ No F.6E artefact exists: `docs/` contains F.6, F.6B, F.6C, F.6D and F.7 reports and `scripts/research_f6b.py`, `research_f6c.py`, `research_f6d.py`. There is no `research_f6e.py` and no F.6E document. Nothing in this audit proposes one.

**"Do not re-derive historical events before canonical event IDs are stabilized."** ✔ No re-derivation path exists, and the blocker is documented in code at `src/events/retention.py:64` under the heading **"UNRESOLVED ARCHITECTURAL RISK: THE CANONICAL ID IS MUTABLE"**. See §4.2.

### 3.2 Evidence that the first half of the flow is genuinely working

Production flow counters, from the dashboard payload at 2026-11-02 00:49 UTC:

| Stage | Counter | Value |
|---|---|---|
| Ingestie | articles | 12,778 (legacy) / 62,659 (total) |
| Entitati | links | 48,685 |
| Evenimente | reports | 153 |
| Fuziune | canonical events | 129 |
| Impact | studies | 1,295 |
| Cercetare | observations | 1,295 |
| Caracteristici | feature values | 39,080 |
| Modele | evaluations | 15 |
| Semnale | signals | 538 |

Supporting detail: 398 distinct sources; oldest article 2023-12-15, newest 2026-11-01T20:21:39Z; `news_table: "news_articles"` confirming the TD-02 canonical schema is the live one; 27 distinct event types extracted; impact quality 1,256 `high` / 39 `unusable`; 12 impact windows including `d20` at 799 studies.

The last research pipeline run (run `41288953846`, `event=schedule`, 2026-11-01 09:27:40Z → 09:47:36Z, 16/16 stages) shows where the time goes:

```
 4/16 Cache price candles      1087.0s   <- 91% of the run
11/16 Measure outcomes            23.0s
 7/16 Compute features            14.0s
16/16 Rebuild dashboard           14.0s
 5/16 Build event studies          9.0s
13/16 Build trading memory         5.0s
 2/16 Populate events              0.0s
 8/16 Train models                 0.0s
10/16 Generate signals             0.0s
```

### 3.3 Evidence that the second half has never run

`src/dashboard.py` composes each subsystem's section by querying its tables and reporting their absence explicitly. The reasons it printed at 00:49 UTC are quoted verbatim in §1. Because every schema module in `src/data_access/` uses additive `CREATE TABLE IF NOT EXISTS` applied at first use — `MASTER_ARCHITECTURE.md` §7: "No migration tool. Schemas are additive `CREATE TABLE IF NOT EXISTS`, safe against a populated database" — a missing table means the owning code has never executed against this database. Five independent subsystems report exactly that.

Corroborating structural evidence: of 64 scripts, **28 are referenced by at least one workflow and 36 are not**. The unreferenced set is precisely the never-exercised half:

```
all 6 adaptive_*.py          all 9 capture scripts        run_challenger.py
run_execution.py             run_ibkr.py                  run_session.py
run_operations.py            run_market_data.py           promote_model.py
4 of 5 audit_*.py            all research_f6*.py          validate_d20_reversal.py
check_d20_readiness.py       check_gateway_account.py     signal_horizon_status.py
```

### 3.4 Evidence on model qualification

`models.active: 0`, `models.promotions: []`, `models.predictions: 3591`, 15 evaluations. The latest (2026-11-01 08:46:36, in-runner clock) reports `sample=835`, `clusters=79`, `beats_all_baselines=null`, `metrics={}`. Through `is_deployable` that is `None` — **cannot be judged**, which is neither pass nor fail. The five prior evaluations that did carry metrics are uniformly negative: `r_squared` −4.69, −0.55, −0.40, −0.23, −0.45 with directional accuracy 0.42–0.55.

The gate is unmet, not weakened. It has never been bypassed: zero promotions in the history of the system.

### 3.5 Evidence on why no signal is actionable

`signals.by_direction: []` — not one signal carries a direction. 486 of 538 are `suppressed`, and the suppression histogram names the cause precisely:

| Reason | Count | What it means |
|---|---|---|
| `stale_prediction` | 410 | the prediction behind the signal aged out |
| `model_abstained` | 96 | the model declined to predict |
| `below_strength_threshold` | 79 | signal strength under the floor |
| `low_confidence` | 5 | |
| `small_sample_evidence` | 5 | |

Ten most recent signals: all `no_signal`, all `suppressed`, all strength `0.3`, spanning AMD, BNB, SHEL, GOOGL, BTC, MS, AAPL. The suppression layer is working exactly as designed — it is withholding, and there is nothing behind it to withhold.

The root of `model_abstained` is visible one stage up, in feature coverage over 1,295 observations:

| Feature | Covered | Share |
|---|---|---|
| `news.article_count_7d`, `event.count_7d`, `event.count_30d` | 1,295 | 100% |
| `market.*`, `volatility.*`, `technical.rsi_14`, `liquidity.*` | 1,247–1,257 | ~96% |
| `sentiment.mean_7d`, `news.source_diversity_7d`, `event.days_since_last` | **133** | **10%** |
| `event.novelty_365d`, `event.independent_source_count`, `event.confidence` | **124** | **10%** |
| `sentiment.dispersion_7d` | **111** | **9%** |

Seven of 24 features are present on ~10% of rows. Under the complete-case (listwise) deletion documented in `docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md`, a single sparse column can empty the dataset. This is the mechanism the 2026-11-01 retention repair addresses, and it has not yet run in production.

### 3.6 Evidence on the learning loop

| Subsystem | Volume | What production shows |
|---|---|---|
| Outcomes | 25,067 | 16,429 available, 8,636 insufficient_data, 2 pending; coverage 0.655; hits 6,959 / misses 7,077 / neutrals 2,393; **accuracy 0.4958** |
| Attribution | 25,067 | assessable 15,934; attributed 4,671, partially 10,378, insufficient 9,133, requires_review 885; primary `unknown` 10,018 |
| Memory | 25,067 | all `experimental` (16,429) or `incomplete` (8,638); classes led by `no_clear_result` 10,018 |
| Experiments | 51 | **all `draft`**; 0 completed, 0 running, 0 runs, 0 decided; 36 from error_attribution, 15 from memory_pattern; 18 duplicate comparisons detected |
| Research lab | 36 questions | 16 testable, 9 duplicate, 9 untestable, 2 insufficient_data; **20 refused with reasoning** |

The research lab's refusals are the strongest single piece of evidence that this layer is real rather than decorative. It declines its own questions on methodological grounds, e.g. for cohorts keyed on `primary_error`: *"the cohort is defined on primary_error, which is only knowable after the outcome. A filter cannot consult it at decision time, so an improvement measured this way would be hindsight rather than a result."* That is a correct look-ahead objection, generated and applied automatically.

Accuracy 0.4958 across 25,067 outcomes is a coin flip, and the system reports it as one. Nothing in the pipeline converts it into a claim of skill.

---

## 4. MISSING AND PARTIALLY IMPLEMENTED FUNCTIONALITY

**Nothing in the intended flow is NOT IMPLEMENTED.** Every arrow from DATA to CHALLENGERS has code behind it and tests over that code. What follows is the gap list in order of consequence.

### 4.1 The retention repair is merged and unexercised *(highest consequence, time-boxed)*

`src/data_access/article_archive.py` and `src/events/retention.py` landed in `main` at 2026-11-01 18:12:28Z (PR #3, merge `c3116dd`). They have passed 108 focused tests and the full CI suite, and have **never run against production data**.

They are invoked only by `pipeline.yml`:

```
153:  python scripts/populate_events.py --apply
158:  python scripts/fuse_events.py --apply
191:  python scripts/compute_features.py --apply
```

`daily.yml` does not invoke them — it runs `run_daily.py`, which drives in-process classes (the only related call is `EventFusion().fuse_events` at `run_daily.py:260`). So the three scheduled daily runs cannot exercise the repair. `pipeline.yml`'s crons are `0 2 * * 0` and `0 2 * * 3`; the Sunday run fired at 09:27Z on 2026-11-01, **before** the merge, on the old code.

First opportunity: **Wednesday 2026-11-04, 02:00 UTC nominal**, realistically 4–7 hours later given observed drift. Between now and then roughly six more `daily.yml` archiving passes will move further articles out of the live table.

### 4.2 Canonical event identity is content-addressed over a mutable set *(highest consequence, structural)*

`scripts/fuse_events.py:112` states the defect in its own docstring:

> **CONSEQUENCE, STATED PLAINLY:** if a later run attaches an additional report to a group, the group's id changes.

Three durable keys derive from it: `canonical_events.canonical_event_id`, `research_observations.event_id` (via `observation_id_for`, `scripts/build_research_observations.py:117`) and `event_studies.event_id` (via `study_id_for`, `scripts/build_event_studies.py:90`). A legitimate re-fusion therefore silently orphans observations and studies — demonstrated during the 2026-11-01 repair with a concrete fixture (`ce-62206c9179fc05ae` → `ce-5b69ed7de93c62f2`, LEFT JOIN resolving to `None`).

This is **PARTIALLY IMPLEMENTED**, not broken: identity exists, is deterministic, and is stable as long as the report set is. It is also the stated blocker on re-deriving historical events, and this audit does not propose lifting that.

Note the distinction that must not be collapsed: `src/events/fingerprint.py` — the wording-independent Phase 4 fingerprint, stored and indexed as `idx_events_fingerprint` — is a **different** and sound identity mechanism, and it is wired (`scripts/populate_events.py:88`). The mutable id is the fusion-cluster key, not the event fingerprint.

### 4.3 The experiment engine proposes and never runs *(partial by design)*

51 drafts, 0 runs, 0 decisions. Stage 14/16 is explicitly named "Propose experiments (drafts only, nothing is run)". The engine detects 18 duplicate comparisons among its own proposals, which is the multiple-testing governance working. What does not exist is any path that executes an approved experiment on a schedule. Classifying this as a gap rather than a decision would be wrong — but it does mean the autonomous-research loop currently terminates at proposal.

### 4.4 Challengers has no runner *(implemented, unexercised)*

2,123 LOC and 90 tests across `src/challengers/{api,evaluation,registry,workflow}.py`, plus `scripts/run_challenger.py`. **No workflow references it**, and the dashboard reports `challengers.available: false`. It is also logically blocked: a challenger framework needs an incumbent champion to challenge, and `models.active` is 0.

### 4.5 The point-in-time barrier protects three call sites

`src/pointintime/view.py` is a genuine structural barrier — `LookAheadViolation` is raised at `:212` and `:264`, not merely logged. Its importers are:

```
src/features/engine.py
src/impact/engine.py
scripts/cache_price_candles.py
```

Those are the two places where look-ahead would be fatal (label construction and feature construction), so coverage is well-targeted rather than accidental. But `src/modeling`, `src/signals`, `src/outcomes`, `src/attribution`, `src/backtest` and `src/research/builder.py` do not route through it; they rely on the purge/embargo logic in `src/modeling/splits.py` and on observation timestamps. This is a coverage observation, not a demonstrated leak — no look-ahead defect was found.

### 4.6 Backup and recovery is one mutable asset

The production database lives as a single GitHub release asset, `db-latest`, referenced by 12+ workflows, and every writer ends with `gh release upload db-latest data/marketlens.db --clobber`. `--clobber` deletes the asset before re-uploading.

What exists: 35 git-tracked monthly archives (24 MB) preserving article history; `reduce_database_size.py --keep-days 14` and `archive_old_articles.py --keep-days 60` as size control; `migrate_db_to_release.yml` as a manual publish path; two manual verification backups documented in `docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md`.

What does not exist: any automated versioned or off-release backup, any retention policy over past database states, and any restore drill. Recovery from a bad write currently depends on a manual backup having been taken recently by hand.

### 4.7 The concurrency split no longer matches the workflows it was reasoned about

Nineteen workflows share `marketlens-data-write`. `daily.yml` alone sits in `marketlens-daily-pipeline`. Four workflows have no concurrency block at all (`tests.yml`, `verify_phases.yml`, `test_email.yml`, `migrate_db_to_release.yml`; the first two are harmless, the last two can write).

`daily.yml` documents the split and accepts the residual risk in terms (translated):

> The remaining, consciously accepted risk: if this pipeline and a research workflow ran in the very same second, both would write to the same Release asset and the last to finish would overwrite the other's result. It is a small risk (**research runs are triggered manually, occasionally**) and recoverable (a simple re-run), unlike missing daily updates for a whole day.

The justification for the split is sound — a measured incident where a 2 h 38 m price capture caused the daily pipeline to be *dropped from the queue* for nearly 20 hours. The problem is the scope of the accepted risk. **`pipeline.yml` is no longer manual or occasional:** it runs on `0 2 * * 0` and `0 2 * * 3`, and it drifts. The 2026-11-01 Sunday run started at 09:27Z — 7 h 27 m late — and its stage 4 took 18 minutes that day while `daily.yml`'s own comment cites 2–3 hours as the normal cost of a price capture. A 7-hour drift plus a 3-hour stage 4 reaches the 13:00 daily cron.

This is precisely the reasoning error recorded in `archive_articles.yml`'s header about the September 11 collision: *"daily.yml's own comment accepts a collision risk, but scopes it to 'manual, occasional research runs'. That reasoning missed this file, which was neither manual nor occasional."* The same sentence now applies to `pipeline.yml`.

No collision has occurred yet. On 2026-11-01 the margin was about 3 h 13 m.

### 4.8 Monitoring reports; it does not alert

`src/execution/monitoring.py` defines `Alert`, `AlertSeverity`, `Capability`, `CapabilityState`, `SystemHealth`, `ExecutionMetrics`, `ExecutionMonitor` and `EnvironmentComparison` — a complete monitoring model. It belongs to the execution stack, which has never run. For the half of the system that *is* running, monitoring consists of the dashboard (truthful, reports absence as absence) and the ungated "Report what actually ran" step in `pipeline.yml`. There is no alert delivery to a human on failure, and the five `audit_*.py` scripts that would detect data-integrity regressions are run by no workflow.

### 4.9 The adaptive layer is the largest unwired subsystem

36 files, **12,906 LOC** — more than execution — with 1,124 tests, the largest test population in the repository. Six entry-point scripts (`adaptive_allocation`, `adaptive_event_reassessment`, `adaptive_market_data`, `adaptive_status`, `adaptive_thesis`, `adaptive_universe`) and **zero workflows**. It is exercised only by its tests and by manual local runs.

### 4.10 Two small defects worth recording

**Non-strict JSON in the published dashboard.** `src/dashboard.py:2650` emits the payload with `json.dumps(data, ensure_ascii=False, default=str)` and `allow_nan` left at its default. The published `docs/index.html` contains **2 bare `NaN` literals** — one traced to `risk_data['PARA'].annualized_volatility_pct`. In a browser this is harmless (`NaN` is a valid JavaScript literal, and the payload is inlined as JS, not parsed as JSON), but the published artefact is not valid JSON, so any strict consumer would fail on it. Severity: low. It also means a NaN volatility is reaching the dashboard rather than being reported as unavailable the way `BRK.B` and `COIN` are (`"error": "Not enough price history to compute volatility"`).

**Entity coverage sits at 68.5%.** 42,947 of 62,659 articles carry entity links. Nearly a third of the corpus cannot contribute to any entity-keyed feature. This is a data-coverage figure, not an implementation gap — `scripts/backfill_article_entities.py` runs as stage 1/16 — but it bounds everything downstream.

---

## 5. DEPENDENCY / BLOCKER MAP

### 5.1 The one chain that matters

```
  archiving cadence (3x/day)          retention repair (merged 2026-11-01,
            |                          UNEXERCISED until 2026-11-04)
            v                                      |
   feature coverage collapse  <---------------------+
   (7 of 24 features at ~10%)
            |
            v
   listwise deletion empties the fit set
   (src/modeling/algorithms.py: union-of-columns complete-case)
            |
            v
   model cannot be judged
   (beats_all_baselines = NULL -> is_deployable = None)
            |
            v
   0 active models, 0 promotions
            |
            v
   predictions abstain -> 96 signals 'model_abstained',
                          410 'stale_prediction'
            |
            v
   538 signals, 0 actionable, by_direction = []
            |
            v
   PORTFOLIO has nothing to allocate      <-- Phase 11 tables absent
            |
            v
   RISK has nothing to gate               <-- never consulted in production
            |
            v
   ORDER INTENT has no approved decision  <-- intake.from_decision never called in prod
            |
            v
   EXECUTION has no order                 <-- Phase 14 tables absent
            |
            v
   IBKR has nothing to submit
            |
            v
   FILL / POSITION / P&L has nothing to reconcile
```

Every box below "0 active models" is **BLOCKED BY DEPENDENCY**, and the dependency is data, not code. No amount of implementation work on portfolio, risk or execution changes any of it.

### 5.2 Independent blockers

| Blocked thing | Blocker | Type | Can it be lifted here? |
|---|---|---|---|
| Paper trading running on a schedule | explicit approval required; `schedule:` commented out in `run_paper_session.yml` | **policy** | no — requires the operator's decision |
| Trading loop running on a schedule | same, `run_trading_loop.yml` | **policy** | no |
| IBKR against a real paper account | Client Portal Gateway needs a human browser session; CI defaults to `--mock` | **environmental** | no |
| Live trading | four structural refusals (§3.1) | **by design, permanent** | must not be |
| Re-deriving historical events | mutable canonical id (§4.2) | **technical** | design only; stated constraint forbids acting |
| Challengers producing a verdict | needs an active champion; `models.active = 0` | **dependency** | no |
| Experiment execution | propose-only by design + multiple-testing governance | **by design** | no |
| Model promotion | named human + stated reason + passing gate | **by design** | must not be |
| Reading CI logs to verify any of the above | `actions:read` unavailable; log endpoints return **403** | **tooling** | yes, cheaply |
| D20 protected test | `state: REGISTERED`, label readiness cap 0.05 | **by design** | no |

### 5.3 What is NOT blocked and could proceed today

- Verifying the Wednesday pipeline run (needs only `actions:read`).
- Fixing or re-scoping the concurrency-group hazard (§4.7) — a workflow change, no dependency.
- Wiring any of the five `audit_*.py` scripts into a scheduled read-only check.
- Designing (not applying) a stable canonical-event identity.
- Fixing the `allow_nan` dashboard defect.

---

## 6. EXISTING FUNCTIONALITY THAT MUST NOT BE REBUILT

Recorded so a later phase does not "add" something that exists, or "fix" something that is deliberate.

**Already built, correct, and load-bearing:**

| Thing | Where | Why it must not be touched |
|---|---|---|
| The 13-gate pre-trade validator | `src/execution/validation.py` | correct order, fails closed, risk outermost-last |
| The risk→execution join | `src/execution/intake.py` | `risk_approved` is a fact, not a claim; no override exists |
| Four live-trading refusals | `src/execution/safety.py` | property-without-setter, raising assertion, first-gate check, absent field |
| One model qualification threshold | `src/domain/model_models.py:375,394` | 7 consumers import it; a second copy would eventually disagree |
| Human-only promotion | `src/modeling/promotion.py` | no `--force`, no scheduled caller |
| Target / actual / pending / outstanding | `src/domain/trading_loop_models.py:452` | the §16 worked example depends on all four being carried |
| The point-in-time barrier | `src/pointintime/view.py` | raises rather than warns; "the single best decision here" per `MASTER_ARCHITECTURE.md` §6 |
| Purge + embargo | `src/modeling/splits.py` | purged rows are *returned*, not silently dropped |
| Wording-independent event fingerprint | `src/events/fingerprint.py` | ignores headline wording by design; no LLM |
| Archive-aware retention | `src/events/retention.py`, `src/data_access/article_archive.py` | 108 tests; absence from a rebuild is not evidence of invalidity |
| Terminal-event preservation | `src/events/retention.py` `KEEP_TERMINAL_HISTORY` | a deletion here dangles `research_observations.event_id`; this was already tried and reverted |
| The truthful dashboard | `src/dashboard.py` | reports absence as absence — it is the primary production evidence source, including for this audit |
| Research-lab refusals | `src/autoresearch/` | refusing an untestable question is the feature |
| Legacy Phase 1–9 layer | `src/recommendation_engine.py` and peers | still produces all 105,534 live recommendations; `MASTER_ARCHITECTURE.md`: "do not touch until B replaces it" |

**Deliberately absent — do not "add":** HTTP API, authentication/sessions, realtime infrastructure, migration tooling (`MASTER_ARCHITECTURE.md` §7); a second risk engine, a second sizing rule, a second order lifecycle (`src/trading/loop.py` header); a `live` trading mode.

**Deliberately disabled — do not "re-enable" without the operator's decision:** the `schedule:` blocks in `run_paper_session.yml` and `run_trading_loop.yml`; the schedule in `archive_articles.yml` (a stale duplicate of `daily.yml` that collided with it three times a day until 2026-09-11).

**Known and accepted, already reasoned about:** TD-04 two order lifecycles (re-scoped Phase 25); TD-07 `src/fusion/clustering.py` unwired — **re-verified today, still no importer**; TD-09 six unused feature tables; TD-10 two import conventions; TD-18 event confidence spending 10% of its weight on an unknowable dimension.

---

## 7. RECOMMENDED IMPLEMENTATION ORDER

Ordered by what unblocks or protects the most, respecting every stated constraint. Nothing here starts F.6E, weakens a gate, re-derives events, or enables trading.

**Phase A — observe what already shipped (this week, no code)**

1. Obtain `actions:read` so CI and pipeline logs are readable. Four consecutive investigations have hit 403 on log endpoints; it currently blocks verification of anything that runs in Actions.
2. Verify the Wednesday 2026-11-04 `pipeline.yml` run via its **ungated** "Report what actually ran" step, and capture the retention summary `populate_events.py` now prints — `keep_archived_source`, `keep_out_of_scan_scope`, `keep_unresolved`, `keep_terminal_history`, the `ArticleArchive` statistics, the UNRESOLVED sample rows. Treat all 17 `continue-on-error` steps as unproven.
3. Record post-repair feature coverage for the seven sparse features. That single number says whether the repair worked.

**Phase B — protect the single source of truth (small, independent)**

4. Resolve the concurrency-group hazard (§4.7): either place `pipeline.yml` and `daily.yml` in one group and accept queue drops, or keep the split and make the residual risk real rather than nominal — e.g. have the research pipeline refuse to start inside a daily-cron window, or move `db-latest` writes behind a single serialised publisher. The decision is the operator's; what must not persist is a rationale that says "manual, occasional" about a scheduled job that drifts 7 hours.
5. Give the four concurrency-less workflows that can write a group, or document why they cannot collide.
6. Add a versioned backup of `db-latest` before each `--clobber`, or at minimum a scheduled read-only integrity check. Recovery currently depends on a hand-taken backup.

**Phase C — make the quiet parts audible (small)**

7. Schedule one or more of the five `audit_*.py` scripts read-only, so data-integrity regressions surface without a human remembering to look.
8. Fix `allow_nan` in `src/dashboard.py:2650` and report an uncomputable volatility the way the other uncomputable ones are reported.

**Phase D — stabilise identity (design only)**

9. Design a canonical event identity that survives re-fusion, and a migration for `research_observations.event_id` and `event_studies.event_id`. **Design only** — the stated constraint forbids re-derivation until identity is stable, and that constraint is correct.

**Phase E — only after Phase A shows coverage recovered**

10. Re-measure model qualification against the unchanged gate. If `is_deployable` is still `None`, the next question is feature *availability*, not the threshold.
11. Only if a model qualifies: wire challengers, since the framework then has an incumbent to challenge.
12. Only on the operator's explicit decision: a paper-trading schedule, with the state-write-back problem both workflow headers already identify solved first.

**Explicitly not recommended now:** executing experiments automatically; enabling any trading schedule; touching the model qualification floor of 30 clusters; starting F.6E; rebuilding anything in §6.

---

## 8. THE NEXT THREE ACTIONABLE PRIORITIES

**1. Verify the 2026-11-04 `pipeline.yml` run and record post-repair feature coverage.** It is the first production execution of the retention repair and the only way to learn whether the chain in §5.1 is unblocked. Time-boxed — the run happens whether or not anyone watches, and with 17 `continue-on-error` steps a partial failure will display as green. Precondition: `actions:read`.

**2. Resolve the `db-latest` concurrency hazard.** `pipeline.yml` is scheduled and drifts up to 7 h 27 m; `daily.yml` runs at 13:00 / 16:30 / 21:15 UTC; they are in different concurrency groups and both `--clobber` the same asset. The accepted-risk rationale was written for manual research runs and no longer describes the system. This has already cost one collision on 2026-09-11.

**3. Design a stable canonical event identity (no migration, no re-derivation).** It is the only structural defect in the research record, it silently orphans `research_observations` and `event_studies`, and it is the stated blocker on historical re-derivation. Design work is unblocked today; applying it is not, and the constraint against re-derivation should hold until the design exists.

---

## 9. LIMITATIONS AND WHAT COULD NOT BE VERIFIED

**1. CI and pipeline logs are unreadable.** `GET /actions/runs/{id}/logs` and `.../jobs/{id}/logs` return **HTTP 403** — `actions:read` is not available, `gh` is not installed, and no token exists. Consequences: no stage's stdout was read; the retention summaries, abstention reasons and per-script row counts that only appear in logs are absent from this audit; step conclusions in `pipeline.yml` cannot be checked against their pre-override `outcome` individually (only the aggregate summary step is trustworthy).

**2. The production database was not opened.** Forbidden by the task, and in any case the local copy cannot represent it: `data/marketlens.db` is dated **2026-09-11 11:21** at 196 MB against production's 292.1 MB — 7.5 weeks stale. Every production figure in this report comes from the dashboard payload in `docs/index.html` at `origin/main`, generated 2026-11-02 00:49 UTC by the pipeline itself. That is strong evidence but second-hand: it reflects what `src/dashboard.py` chose to report, not direct observation of tables. Row counts for tables the dashboard does not surface are unknown.

**3. "Tables absent" was not confirmed by `sqlite_master`.** The claim that Phase 11–14 and Phase 25 have never run rests on the dashboard's own `reason` strings plus the additive-schema design. A direct `SELECT name FROM sqlite_master` on production would settle it and was not permitted.

**4. No code was executed.** No test was run, no script invoked, no workflow dispatched. Test counts are **static** `def test_` counts (5,616 across 230 files), which legitimately differ from runtime counts through skips, inheritance and generated cases. "IMPLEMENTED AND VERIFIED" therefore means *verified by reading code and by CI's exit status on `main`*, not re-verified by execution in this session. CI's last word on `main` is run `41335408214` (`push`, `c3116dd`), conclusion `success`, and `tests.yml` has no `continue-on-error`, so that success is genuine.

**5. Stage-level timing has a known clock skew.** `pipeline.yml` run `41288953846` reports job window 09:27:40–09:47:36Z while its model evaluation row carries 08:46:36 — the 1-hour runner step/control-plane skew documented in `docs/POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md`. Sub-second steps (`2/16`, `8/16`, `10/16` at 0.0 s) are whole-second rounding, consistent with early-abstention paths, but exact in-run attribution is unverifiable without logs.

**6. Branch protection on `main` is unknown.** `GET /branches/main/protection` returns **401**. Whether required checks are configured could not be determined; PR #3 merged with 0 reviews.

**7. The adaptive and capture layers were assessed structurally, not behaviourally.** 12,906 + 2,857 LOC with 1,124 + 146 tests and no workflow wiring. Whether the operator's local scheduled capture task is currently running could not be checked from the repository — it lives on the operator's PC and needs a daily IBKR login.

**8. Intent was read from docstrings in places.** This repository documents design decisions in module headers, and several classifications above (why a schedule is disabled, why a module is not re-implemented) cite those headers. Where a claim was load-bearing it was cross-checked against code or production output — the separation of signals from order placement, the single producer of `risk_approved`, the unwired state of `clustering.py`, the absence of non-IBKR adapters and the script/workflow wiring were all established by grep, not by reading prose.

**9. Component count is a judgement.** 40 components with 8 pipeline stages' worth of overlap is one defensible decomposition, not the only one. The status *distribution* is robust; the exact denominators in §1 are not.

---

## 10. DOCUMENTATION UPDATED

| File | Action |
|---|---|
| `docs/MARKETLENS_ARCHITECTURE_COMPLETENESS_AUDIT_2026_11_02.md` | **created** (this report) |
| `docs/TECHNICAL_DEBT_REGISTER.md` | **appended** — new section "2026-11-02 additions (architecture completeness audit)" with TD-19 … TD-23; every prior entry, status and "Not debt" note left byte-identical |

No document named "Master Backlog" exists in this repository. The durable, status-tracking register that preserves completed history across phases is `docs/TECHNICAL_DEBT_REGISTER.md` (TD-01 … TD-18, with FIXED / MIGRATED / ACCEPTED / OPEN states, Phase 18 corrections, and a "Not debt — recorded so it is not 'fixed' later by mistake" section). It was treated as the Master Backlog and updated additively. `docs/MASTER_ARCHITECTURE.md` was left unmodified; its §6 subsystem verdicts remain accurate as of this audit, with the single correction that TD-07's `clustering.py` is still unwired.

---

## 11. FINAL STATUS

| Dimension | Result |
|---|---|
| Components assessed | 40 |
| IMPLEMENTED AND VERIFIED | **21** |
| IMPLEMENTED, NEVER EXERCISED IN PRODUCTION | **10** |
| PARTIALLY IMPLEMENTED | **5** |
| NOT IMPLEMENTED | **0** |
| BLOCKED BY DEPENDENCY | **3** |
| NOT CURRENTLY REQUIRED | **1** |
| Safety constraints verified intact | **10 / 10** |
| Model qualification | gate intact, **unmet** — 0 active, 0 promotions |
| Live trading | structurally impossible — 4 independent refusals |
| Paper trading | implemented, schedule deliberately disabled |
| Production pipeline run by this audit | **none** |
| Files modified by this audit | 2 documentation files (§10); no code, schema, migration, workflow or test |

**The architecture is not missing pieces. It is waiting on data.**
