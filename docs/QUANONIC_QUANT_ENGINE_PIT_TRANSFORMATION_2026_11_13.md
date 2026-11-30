# Quanonic: quant engine point-in-time transformation

**Date:** 2026-11-13 to 2026-11-17 &nbsp;·&nbsp; **Repository:** MarketLens, branch `fix-historical-retention`, HEAD `f224abc` (unchanged) &nbsp;·&nbsp; **State:** local and uncommitted

Evidence labels: **[CODE]** read in source · **[REPRO]** reproduced on the previous code by a test · **[TEST]** covered by a passing test · **[FIXTURE]** measured on synthetic data only · **[NOT VERIFIED]**.

---

## 1. Summary

The scheduled quantitative pipeline now has a complete, versioned, opt-in point-in-time path beside the legacy one:

- **labels:** `pit-session-v1`, the existing research definition;
- **study:** `pit-study-v1`;
- **outcomes:** method `v2`;
- **training:** walk-forward validation under one evaluation contract, now the default.

Nothing legacy was rewritten:

- `research_labels`, every `v1` outcome row, event studies and protected definitions are untouched;
- the point-in-time steps in `pipeline.yml` run only when the repository variable `QUANT_PIT_PATH` is `enabled`.

**Predictive value is not demonstrated.** No authorized real dataset could be used: see §9. All model-quality numbers in this report come from synthetic fixtures with a known answer:

- the pipeline rejects a market with no relationship;
- it detects a planted one.

That shows the methodology works. It says nothing about any real market.

---

## 2. Confirmed defects and corrections

Each defect below has a test that shows the old behaviour and the corrected one.

### 2.1 Labels and event studies (legacy stages 5–6)

**Root cause.** `EventStudyEngine` treats a daily bar as known from its **start stamp**. A US day bar is stamped at New York midnight and carries that day's close. [CODE] [REPRO]

| # | Defect | Shown by |
|---|---|---|
| L1 | `price_before` is the event day's own close for any event between midnight and the published close | `test_legacy_takes_the_event_days_own_close_for_an_intraday_event` |
| L2 | Pre-event volatility includes the event session (above 5% on a flat series with a 50% event-day move) | `test_legacy_baselines_contain_the_event_session` |
| L3 | Pre-event volume baseline includes the event session | same test |
| L4 | `dN` ends one session later for a pre-market event than for an after-close one: two horizons under one name | `test_legacy_dN_ends_one_session_later_for_a_pre_market_event` |
| L5 | A bar fetched before its close (a partial-session snapshot, never overwritten) is used as an official close | `test_a_bar_fetched_before_its_close_is_not_an_official_close` |
| L6 | "Post volatility" is taken over every later bar, so the value changes as the cache grows | [CODE] |

**Correction.** New module `src/impact/pit_study.py` with stage `scripts/build_pit_labels.py`.

- It resolves every label through the **existing** `resolve_session_label` (`pit-session-v1`), once per window: d1, d3, d5 and d10. d20 is never produced.
- It uses only final bars, under `pit-availability-v1`.
- `price-basis-v1` stops prices from two split vintages being combined.
- Each label is classified as `resolved`, `pending` or `excluded`, and every exclusion carries a named reason.
- Pre-event baselines use only sessions published before the cutoff.
- The reaction-session volume is stored as an outcome, with the time it became knowable.
- Every row records:
  - `sessions_after_reaction` (N) and `sessions_in_interval` (N+1);
  - its base and outcome sessions, and their availability times;
  - `resolved_at`;
  - an inputs digest.

Results:

- A resolved label is **immutable**. A recomputation that differs goes to `pit_label_revisions`, and the stored row stays. [TEST]
- Unknown venues (BVB) and crypto are excluded with a reason. [TEST]
- Intraday and close-margin cutoffs are excluded: no realized start price exists for them. Pre-market, after-close, weekend and holiday cutoffs resolve. [TEST]

**What `d1` means under `pit-session-v1`.** It runs from the close before the reaction session to the close one session after it, so `sessions_in_interval = 2`. This is the existing definition, which the protected D20 design also uses. I did not change it. Both counts are stored on every row so the name cannot be misread.

### 2.2 Price data and corporate actions (P1, confirmed)

**Root cause.** Polygon `adjusted=true` closes are adjusted as of the fetch date, and `INSERT OR IGNORE` never overwrites a stored bar. [CODE] [TEST]

- After a split, an incremental fetch added new-basis bars next to old-basis ones.
- `check_vintage` detected this and wrote the verdict to `price_cache_vintage_checks`, but the bars were still inserted.
- No stage that computes a return read that table.
- The benchmark (SPY) had no vintage check at all.

**Correction.**

- On a basis break, `scripts/cache_price_candles.py` (via `refresh_daily`) keeps the fetched bars whole in the new table `price_candle_vintages`. The main series is not touched and is not extended.
- The request is **not** recorded as coverage.
- The benchmark is checked the same way.
- `src/marketdata/price_basis.py` gives the read-side guard and a read-only `audit()`:
  - recorded breaks;
  - mixed sources;
  - *suspected* splits, which it reports but never acts on.
- No adjustment factor is inferred and no stored price is changed. Re-basing an affected instrument is an owner decision.

### 2.3 Outcome engine

| # | Defect | Correction |
|---|---|---|
| O1 | One forecast was scored against **every** horizon: a 5-day forecast also got an error on 15m, 1d and 10d [REPRO] | `v2` scores a forecast only on the row of its own horizon and target, read from the model's label |
| O2 | `v1` reference = first bar **stamped** at or after the cutoff, which skips the claim's own session for any pre-market or intraday cutoff [REPRO] | `v2` reference = first official close **published** at or after the cutoff |
| O3 | A daily horizon was "the next N bars in the cache", so one missing bar moved the window [REPRO] | `v2` uses exactly N calendar sessions; a missing bar is PENDING or INSUFFICIENT_DATA and is never substituted |
| O4 | Excursions included the reference bar's own high and low [CODE] | `v2` uses sessions after the reference only |
| O5 | Model attribution depended on unordered SQL rows ("last non-active row wins") [CODE] | `attribute_model`: weakest status, then newest trained, then id; abstentions are never attributed [TEST] |
| O6 | A probabilistic prediction's direction came from the sign of P(up), so every classifier read as "long", and P(up) was stored as an expected return [CODE] | Direction comes from the predicted class (or 0.5); a probability is never a return [TEST] |
| O7 | `--rescore` overwrote settled measurements in place [CODE] | A settled row is never replaced. A differing recomputation is appended, numbered, to `outcome_measurement_revisions` with its reason and what the original said [TEST] |
| O8 | No benchmark leg on outcome rows | `v2` adds a benchmark return and an abnormal return over exactly the same two sessions [TEST] |

More on method `v2`:

- **Forecast alignment.** For a model trained on `pit-session-v1`, the realized value is computed over the label's own sessions, so the forecast is compared with the quantity it was trained on. Otherwise the row states that the window differs.
- **Decision timing.** Every row records when the claim was made relative to the window: `before_window`, `during_window` or `after_window`.
- **Reproducibility.** Every row carries an `inputs_digest`.
- **Schema.** The new columns are added with `ADD COLUMN`. Existing rows are not rewritten and read `measurement_origin = 'original'`.
- **States.** The five states are distinguishable: original, new methodology, recomputed, pending and insufficient. [TEST]

### 2.4 Training and evaluation

| # | Defect | Correction |
|---|---|---|
| M1 | Scheduled training used one 70/30 split; the walk-forward splitter was never called. Its month grid yields no fold on months of irregular events, and one day-count purge cannot fit `dN` in sessions | `src/modeling/walk_forward.py` is now the default in `train_models.py` (see below) |
| M2 | Baselines were scored on all test rows and the model only on the rows it answered [CODE] | `engine.evaluate` scores everything on the model's answered rows and records the count; walk-forward has one population per fold [TEST] |
| M3 | Majority-class baseline scored by MAE against a return (an "error" of about 1, which any model beats) [CODE] | Regression baselines are the training mean and zero (`mandatory_baselines(task)`); classification keeps the majority class |
| M4 | `predict.py` scored observations inside the model's own training window, so in-sample fit became signals and "outcomes" [CODE] | `inference.candidates` skips them and reports `skipped_in_sample` [TEST] |
| M5 | Training-serving skew: nothing guaranteed scoring used the training feature policy | `dataset.pit_exclusion_reason` and `pit_baseline_features` are shared by training and scoring [TEST] |

How the walk-forward path works:

- **Folds.** Expanding-window folds are built from the observations, and a boundary never splits rows that share a cutoff.
- **Exclusions, each recorded per row with its reason:**
  - the label was not yet known at the test boundary (`resolved_at`, exact);
  - the row falls inside the embargo;
  - the row shares an event, report or article with a test row;
  - the row is missing a selected feature.
- **Independent check.** `verify_fold` re-derives every rule on its own.
- **Training-only fitting.** Feature selection, standardisation, baseline constants and regime thresholds are fitted on training rows only. A test showing that wrecking the test block leaves the parameters unchanged passes.
- **Minimum sizes.** A fold below the minimums is skipped with its reason.
- **What gets persisted.** The deployed model is fitted on every resolved row. Its evaluation is the pooled out-of-sample record, persisted as comparisons the model must win:
  - pooled loss;
  - the lower bound of its clustered improvement over zero;
  - beating every baseline in a majority of folds;
  - at least 3 valid folds.

  The existing `beats_all_baselines` and `is_deployable` gate therefore enforces all four.
- **No folds means no verdict.** A run with no valid fold stores an *unjudged* model (`beats_all_baselines` NULL), never a qualified one. [TEST]

The point-in-time feature policy `pit-features-v1` excludes:

- the legacy phase-6 statistics, replaced by `*_pit`;
- final fused-state features (TD-32);
- feature-store rows computed before the availability rule was applied;
- any feature whose `as_of` is after the cutoff.

Exclusions are counted by reason.

The `--label-version pit-session-v1` option is opt-in; the default `v1` reads the legacy labels as before. The single split stays available as `--validation single`.

### 2.5 Evaluation contract (`eval-contract-v1`, `src/modeling/evaluation.py`)

Regression and classification are evaluated separately:

| Task | Metrics | Baselines |
|---|---|---|
| Regression | MAE, RMSE, bias, out-of-sample R² against the training mean, error quantiles, sign agreement | zero, training mean, training median |
| Classification | Brier score, log loss, ROC-AUC (only with at least 10 per class), precision, recall, balanced accuracy, calibration table and ECE | base rate, coin, majority class |

Uncertainty and usefulness:

- **Intervals** come from a seeded cluster bootstrap, and none is reported below 20 clusters.
- **Model comparisons** use the paired loss difference on identical rows. The bar is Bonferroni-adjusted for the number of challengers.
- **Directional usefulness** reports, per event:
  - gross and net return, with 20 bp cost plus 10 bp slippage;
  - hit rate, drawdown and turnover;
  - results on a reachable interval (entered at the reaction open) where one exists;
  - results by training-fold volatility tercile.

  It is labelled as a diagnostic, not a backtest.

### 2.6 Signals

| # | Defect | Correction |
|---|---|---|
| S1 | Predictions from every historical refit were averaged as equal current opinions [REPRO] | `current_predictions`: one prediction per specification, from the most recently trained model, for the strategy's horizon [TEST] |
| S2 | A probability was averaged with returns into "expected return" (0.55 and +0.01 gave 28%), and a classifier's sign always read "up" [REPRO] | `directional_view`; only return forecasts enter the expected return [TEST] |
| S3 | `--allow-small-sample` cleared the caveat and undid the confidence halving [CODE] | It now lifts the suppression only (`suppress_on_small_sample`) [TEST] |
| S4 | A signal could be born already past `valid_until` (freshness limit 7 days, validity 5) [TEST] | Suppressed as stale [TEST] |
| S5 | `INSERT OR REPLACE` on `signal_id` could replace a stored signal with a different claim (id and identity hash come from different version fields) [TEST] | Refused (`SignalHistoryConflict`); the engine keeps the stored signal and counts the conflict [TEST] |
| S6 | Save and supersede were separate commits [CODE] | One transaction with rollback; a simulated failure leaves exactly one active signal [TEST] |

### 2.7 Performance

The NYSE holiday table was rebuilt on every `session()` call, which was three quarters of the label stage's time. It is now cached per year, and the public functions hand out copies. [TEST]

---

## 3. New methodology versions and schema

| Identifier | Meaning |
|---|---|
| `pit-session-v1` | Label definition (existing, reused unchanged) |
| `pit-study-v1` | Point-in-time study: windows, baselines, guards |
| `price-basis-v1` | Split-vintage rule |
| outcome method `v2` | Point-in-time outcomes (opt-in; `v1` stays the default) |
| `walk-forward-v1`, `eval-contract-v1` | Validation and evaluation |
| `pit-features-v1` | Point-in-time feature policy |
| `pit-baseline-v1` | Isolated research baseline |

**New tables** (all `CREATE TABLE IF NOT EXISTS`):

- `pit_event_labels`, `pit_event_baselines`, `pit_label_revisions`;
- `price_candle_vintages`;
- `outcome_measurement_revisions`;
- `walk_forward_runs`, `walk_forward_folds`, `walk_forward_assignments`, `walk_forward_predictions`.

**Additive columns:** 12 on `outcome_measurements`. No table is dropped, no row is rewritten, and no identity, fingerprint or protected definition is touched.

**Opt-in workflow steps** in `.github/workflows/pipeline.yml` (CRLF preserved), gated on `vars.QUANT_PIT_PATH == 'enabled'`:

- 6b: build point-in-time labels;
- 8b: train on point-in-time labels;
- 11b: outcome method `v2`, without aggregates.

The steps were checked by parsing only. They have not been run on GitHub.

---

## 4. Files

- **Modified tracked files (19):**
  - `.github/workflows/pipeline.yml`;
  - scripts: `cache_price_candles.py`, `generate_signals.py`, `measure_outcomes.py`, `predict.py`, `train_models.py`;
  - `src/data_access/`: `outcome_schema.py`, `price_cache_schema.py`, `signal_repository.py`;
  - `src/domain/outcome_models.py`, `src/marketdata/calendar.py`;
  - `src/modeling/`: `engine.py`, `inference.py`;
  - `src/outcomes/pipeline.py`;
  - `src/signals/`: `engine.py`, `strategy.py`, `validator.py`;
  - tests: `tests/outcomes/test_leakage.py`, `tests/scripts/test_train_models.py`.

  Several of these already carried earlier uncommitted changes, which are preserved.
- **New source files (10):**
  - scripts: `build_pit_labels.py`, `run_pit_baseline.py`;
  - `src/data_access/`: `pit_schema.py`, `walk_forward_schema.py`;
  - `src/impact/pit_study.py`, `src/marketdata/price_basis.py`;
  - `src/modeling/`: `dataset.py`, `evaluation.py`, `walk_forward.py`;
  - `src/outcomes/measurement_v2.py`.
- **New test files (9, including the fixture module):**
  - `tests/impact/`: `pit_fixture.py`, `test_pit_study.py`;
  - `tests/marketdata/test_price_basis.py`;
  - `tests/outcomes/test_outcome_method_v2.py`;
  - `tests/modeling/test_walk_forward.py`;
  - `tests/scripts/`: `test_build_pit_labels.py`, `test_train_walk_forward.py`, `test_run_pit_baseline.py`;
  - `tests/signals/test_signal_output_consistency.py`.
- **Changed test premises (assertions kept):**
  - `test_leakage.py` allows the new outcome revisions table;
  - `test_train_models.py` now names `--validation single`, because walk-forward became the default.

---

## 5. Test evidence

All commands were run from the repository root on disposable fixtures (temporary files, in-memory
SQLite). No production, research or protected database was opened.

**New tests: 173**

| File | Tests |
|---|---|
| `tests/impact/test_pit_study.py` | 26 |
| `tests/marketdata/test_price_basis.py` | 13 |
| `tests/scripts/test_build_pit_labels.py` | 10 |
| `tests/outcomes/test_outcome_method_v2.py` | 32 |
| `tests/modeling/test_walk_forward.py` | 37 |
| `tests/scripts/test_train_walk_forward.py` | 19 |
| `tests/signals/test_signal_output_consistency.py` | 20 |
| `tests/scripts/test_run_pit_baseline.py` | 16 |

**Focused runs during the work (final state):**

| Command (`python -m unittest ...`) | Result |
|---|---|
| `tests.impact.test_pit_study` | Ran 26: OK |
| `tests.marketdata.test_price_basis tests.scripts.test_build_pit_labels` | Ran 23: OK |
| `tests.scripts.test_cache_refresh_horizon tests.scripts.test_cache_price_candles tests.scripts.test_cache_price_candles_coverage` | Ran 34: OK |
| `discover -s tests/outcomes` | Ran 179: OK. The first run failed 1 (`test_leakage` writable-table list), fixed by allowing the new revisions table |
| `tests.outcomes.test_outcome_method_v2` | first run: 2 failures, both test-setup errors; then Ran 32: OK |
| `discover -s tests/attribution`; `discover -s tests/memory` | Ran 134: OK; Ran 92: OK |
| `tests.modeling.test_walk_forward` | Ran 34: OK, plus 3 ablation tests: OK |
| `tests.modeling.test_inference tests.modeling.test_model_quality_gate` | first run: 1 failure (in-sample rule too broad, narrowed to the training window); then Ran 57: OK |
| `modeling (modeling, harness, first_baseline, v4, edge) + test_train_models + label purge` | Ran 205: OK |
| `tests.scripts.test_train_walk_forward` | first run: 2 failures (fixture too small); then Ran 19: OK |
| `discover -s tests/signals` | Ran 153: OK |
| Workflow-parsing tests (leakage, fail-closed, autoresearch, experiments, attribution, memory, quality gate, TD-35 B-4/B-5, Scope B, Scope C) | Ran 296: OK |
| `tests.scripts.test_run_pit_baseline` | Ran 16: OK |
| `discover -s tests/marketdata` | OK |

**Full suite:** `python -m unittest discover -s tests -t .`

- Ran 6,639 tests in 1178.402s: OK (skipped=1), exit code 0 (wall time 19m59.724s)
- The previous full run (2026-11-12) was 6,466 OK (skipped=1).

**Not run or not verified:**
- no GitHub Actions run;
- no real-data predictive evaluation (§9);
- no portfolio, backtest or execution tests beyond the full suite.

---

## 6. Measurements

### Engineering [FIXTURE]

Synthetic market, Windows PC, best of 3 runs, no memory or SQL tracing.

| Measure | Value |
|---|---|
| Point-in-time label build, 600 observations, holiday table **not** cached | 11.21 s |
| Same, cached | 3.71 s (**3.0× faster**) |
| Point-in-time study per observation | 6.18 ms |
| Legacy event study per observation | 5.98 ms |

Earlier, a 312-observation build went from 21.1 s to 2.8 s. That was a single run and was not repeated under the same conditions.

Benchmark on 1,800 observations across 150 instruments, run under memory and SQL tracing (so absolute times are inflated):

| Measure | Value |
|---|---|
| SQL statements, point-in-time label build | 304 (about 2 per instrument; no N+1) |
| Outcomes `v1`, 5,400 measurements | 3.4 s, 1.09 SQL statements per subject |
| Outcomes `v2`, 5,400 measurements | 16.5 s, 1.17 SQL statements per subject |
| Walk-forward, ridge only | 2.0 s |
| Walk-forward, 4 models + 6 baselines + bootstrap | 18.3 s |
| Single ridge fit | 0.04 s |
| Isolated baseline, 2 labels | 583 s total, 49 MB peak, 21.9 MB artifact |
| Reproducibility: two builds of the same source | identical run ids, summaries **and artifact sha256** |

`v2` measures the same 5,400 outcomes but scores 1,800 forecasts instead of 5,400. The difference is the cross-horizon error rows that `v1` produced and `v2` no longer does.

The earlier cache "speedup 0.4" figure from that run is invalid: one side ran under tracemalloc and SQL tracing. It is replaced by the fair measurement above.

### Model quality [FIXTURE only — not evidence about any market]

| Synthetic market | Result |
|---|---|
| No relationship (1,800 events, 5 valid folds) | No model qualified. d1: ridge MAE 0.013296 vs zero 0.013222, out-of-sample R² −0.0056. d5: ridge 0.023081 vs zero 0.022693 |
| Planted relationship (β = 1.5) | Ridge qualified: improvement over zero has a clustered lower bound above 0, R² > 0.05, net mean per event above 50 bp |
| No relationship, with cost | Net mean below 40 bp (test bound) |

A test fails if the pipeline cannot tell these two markets apart.

---

## 7. Historical results versus the new methodology

Historical scheduled-model results (single split, legacy labels) are not comparable with the new results, and I have not put them side by side:

- their labels contain the event-day close (L1–L4);
- their baselines were scored on a different population (M2);
- their regression baseline was invalid (M3).

They remain in `model_evaluations`, unchanged.

---

## 8. Remaining limitations and owner decisions

**Owner decisions:**

1. **Adopt the point-in-time path.** Set `QUANT_PIT_PATH=enabled`. Expect measured performance to fall: part of the legacy score came from leaked information.
2. **Choose the production label.** `d1` excludes every regular-hours and close-margin event by definition. On the production corpus, how many events that removes is unmeasured.
3. **Re-base instruments with a recorded basis break.** Their main series stops advancing until then.
4. **Promote outcome method `v2`** for aggregates and dashboards. It currently writes rows only.

**Not done:**

- training on point-in-time labels has never run on real data;
- the D20 protected window could not be used for exclusion, because reading the ledger is prohibited, so the baseline tool requires the window to be stated;
- portfolio, backtest, risk and execution were not inspected in this mission;
- `fusion_contradictions` duplication and canonical-id churn remain (see the 2026-11-12 entry);
- financial usefulness is a per-event diagnostic, not a backtest.

**Deployment prerequisites:**

- TD-35 B-1, B-2 and B-3 (unchanged);
- a GitHub run of the three opt-in steps;
- a real-data baseline (§9).

---

## 9. Why no real-data baseline was produced

The only local databases are:

- `data/marketlens.db`: the production snapshot, which holds the protected D20 labels and predictors;
- `data/marketlens_corpus_v2.db`: the recovered research corpus.

Both fall under the protected or historical restriction. The D20 window itself can only be read from the protected ledger, and that is also prohibited. I therefore opened neither database.

`scripts/run_pit_baseline.py` is ready for an authorized source. It:

- refuses to run without an authorization statement;
- requires either a stated protected window or an explicit attestation that there is none;
- copies prices and observation identities only, and never labels or feature values;
- never computes `market.return_60d` or any d20 label;
- never overwrites anything;
- verifies the source hash after the build.

```
python scripts/run_pit_baseline.py --source <authorized.db> --out research/baselines/pit_baseline_<date>.db --source-authorized "<who/why>" --exclude-window <START> <END>
```

---

## 10. Repository integrity

Checked at completion:

| Check | Result |
|---|---|
| Branch | `fix-historical-retention` (preserved) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` (preserved; no commit) |
| Stashes | 0 |
| Uncommitted paths | 155 at the start of this mission, 190 now |
| Pre-existing modifications | all still present; the status diff shows only additions |
| Technical debt register | append-only: 5,258 to 5,316 lines; prefix byte-identical **verified**; sha256 `48cf7cbdb9accd58c240d9a20d9916a9460d2abdea1dacbd4b86b41913c4e8d5` |
| Commit, push, merge, reset, stash, discard, branch switch | none |
| Workflow run or dispatch, remote write, deployment, publication | none |
| Protected data (D20 ledger, labels or predictors, T6B, T7, V4, run #19, historical or recovery databases, `data/*.db`) | not opened |
| Broker connection, orders, paper or live session, risk or execution permissions | none; no execution code modified |
