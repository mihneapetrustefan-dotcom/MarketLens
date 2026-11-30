# Modeling and evaluation

> Canonical page for: model families, tasks, preprocessing, training, walk-forward folds
> (`walk-forward-v1`), the evaluation contract (`eval-contract-v1`), baselines, calibration,
> uncertainty, paired comparisons, selection, qualification, promotion and the experimental
> prediction boundary.

> **No real-market predictive edge has been demonstrated.** No model has ever been promoted to
> `ACTIVE`. Every quality number for the corrected methodology comes from synthetic fixtures.
> [VERIFIED: `docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md` §1, §6, §9]

## 1. Model families and tasks

All models are **pure Python with zero external ML dependencies** (`src/modeling/algorithms.py`).

| `ModelFamily` (`src/domain/model_models.py`) | Fitter | Notes |
|---|---|---|
| `baseline_constant` | `fit_constant_baseline` | the zero / constant baseline |
| `baseline_historical_mean` | `fit_historical_mean_baseline` | training mean |
| `baseline_majority_class` | `fit_majority_class_baseline` | classification only |
| `baseline_random` | `fit_random_baseline` | |
| `linear_regression` | `fit_ridge` with `alpha = 0` | |
| `ridge_regression` | `fit_ridge` | scheduled spec `ridge_a1`; challengers `ridge_a10`, `ridge_a100` |
| `logistic_regression` | `fit_logistic` | the only probabilistic family (`PROBABILISTIC_FAMILIES`); spec `logistic_l2` |
| `decision_stump` | **no fitter registered** | declared in the enum; `fit()` raises "unsupported model family" |

Prediction tasks (`PredictionTask`): `direction` (classification), `magnitude`, `volatility`,
`abnormal_return` (regression), `ranking`. Model statuses: `draft`, `trained`, `evaluated`,
`active`, `degraded`, `retired`. [VERIFIED]

## 2. Training data

* **Rows** carry their own temporal facts: decision cutoff, features available at it, label
  resolution time (`src/modeling/dataset.py`).
* **Label versions:** `v1` (legacy `research_labels`, default) or `pit-session-v1`
  (`pit_event_labels`, opt-in). Label names follow `dN.abnormal_return` / `dN.raw_return`.
* **Feature policies:** `all-numeric-v1` (legacy) or `pit-features-v1` (see
  [POINT_IN_TIME_METHODOLOGY.md §7](POINT_IN_TIME_METHODOLOGY.md#7-pit-features-v1--the-feature-policy-shared-by-training-and-scoring)).
* **Features:** 21 definitions in `src/features/library.py`, in families `market.*`
  (`return_1d/5d/20d`, `distance_from_ma20`, `drawdown_60d`), `volatility.*` (`realized_20d`,
  `percentile_20d`), `liquidity.*` (`relative_volume_20d`, `volume_zscore_20d`), `technical.rsi_14`,
  `event.*` (`confidence`, `count_30d`, `days_since_last`, `independent_source_count`,
  `novelty_365d`), `news.*` (`article_count_7d`, `source_diversity_7d`), `sentiment.*`
  (`mean_7d`, `dispersion_7d`), `peer.*` (`dispersion_5d`, `relative_return_5d`); plus the PIT
  baseline features `*_pit`. Known defects: TD-31 (two event features constant in T7), TD-34
  (`event.novelty_365d` wrong for co-timed events), TD-35 (news/sentiment features collected after
  the cutoff). [VERIFIED/REPORTED]
* **Preprocessing:** feature selection, standardisation, baseline constants and regime thresholds
  are fitted on training rows only; a test confirms wrecking the test block leaves parameters
  unchanged. [REPORTED/TESTED: `tests/modeling/test_walk_forward.py`]

## 3. Validation

### 3.1 `walk-forward-v1` (default since 2026-11-13, local)

Source `src/modeling/walk_forward.py`. Expanding-window folds built from the observations; a fold
boundary never splits rows sharing a cutoff. `WalkForwardConfig` defaults [VERIFIED]:

| Parameter | Default | Parameter | Default |
|---|---|---|---|
| `n_folds` | 5 | `min_train_clusters` | 10 |
| `initial_train_fraction` | 0.4 | `min_rows_per_feature` | 5.0 |
| `embargo_days` | 1.0 | `min_feature_coverage` | 0.6 |
| `min_train` | 60 | `min_valid_folds` | 3 |
| `min_test` | 20 | `seed` | 20261113 |
| `bootstrap` | 1000 | `cost_bps` / `slippage_bps` | 20.0 / 10.0 |

`MIN_EFFECTIVE_CLUSTERS = 30`. Per-row exclusion reasons: `label_unresolved`, `embargo`,
`shared_information`, `missing_features`. A fold below the minimums is skipped with its reason;
`verify_fold` independently re-checks every rule. Persisted in `walk_forward_runs`,
`walk_forward_folds`, `walk_forward_assignments`, `walk_forward_predictions`.

Model specifications: `ridge_a1` (scheduled), `ridge_a10`, `ridge_a100`, `logistic_l2`
(pre-declared challengers). Baselines: regression `zero`, `train_mean`, `train_median`;
classification `base_rate`, `coin`, `majority_class`.

### 3.2 Single split (legacy, `--validation single`)

`src/modeling/splits.py` with purging and `EMBARGO_DAYS = 6.0` (`scripts/train_models.py`); the
committed `[HEAD]` scheduled path still uses it. The 2026-11-12 fix purges training rows whose label
end is not before the first test cutoff.

## 4. `eval-contract-v1` — evaluation

Source `src/modeling/evaluation.py`. One population per comparison (baselines are scored on exactly
the rows the model answered — defect M2 fixed). [VERIFIED]

| Task | Metrics | Baselines |
|---|---|---|
| Regression | MAE, RMSE, bias, out-of-sample R² vs training mean, error quantiles, sign agreement | zero, training mean, training median |
| Classification | Brier, log loss (clip 1e-6), ROC-AUC (only with ≥ 10 per class), precision, recall, balanced accuracy, calibration table and ECE | base rate, coin, majority class |

* **Uncertainty:** seeded cluster bootstrap (`DEFAULT_BOOTSTRAP = 1000`); no interval below
  `MIN_CLUSTERS_FOR_INTERVAL = 20` clusters.
* **Paired comparisons:** loss difference on identical rows; the bar is **Bonferroni-adjusted** for
  the number of challengers.
* **Directional usefulness diagnostic:** per event gross and net return (20 bp cost + 10 bp
  slippage), hit rate, drawdown, turnover, reachable interval, volatility terciles — explicitly
  **a diagnostic, not a backtest**.
* **Legacy mandatory baselines** in `src/modeling/engine.py`: direction → historical mean + majority
  class; regression → historical mean + constant (the majority-class-vs-return MAE was invalid, M3).

## 5. Qualification, selection and promotion

```mermaid
stateDiagram-v2
  [*] --> trained
  trained --> evaluated: evaluation persisted
  evaluated --> active: promote_model.py --approved-by NAME --reason TEXT (gate must pass)
  active --> degraded: later evidence withdraws it
  active --> retired: replaced by a newly promoted model
  degraded --> retired
```

* **Qualification gate.** `ModelEvaluation.is_deployable` (`src/domain/model_models.py`): `None` if
  `beats_all_baselines` is NULL (unjudged), `False` if `small_sample`, else `beats_all_baselines`.
  Under walk-forward the persisted comparisons a model must win are: pooled loss, clustered lower
  bound of improvement above zero, beating every baseline in a majority of folds, and ≥ 3 valid
  folds. No valid fold → stored **unjudged**.
* **Selection.** `src/modeling/selection.py`: only `ACTIVE` models are production-facing; otherwise
  `NO_VALIDATED_MODEL_AVAILABLE`. It exists because on 2026-09-05 all four trained models failed
  their baselines yet the newest scored 422 of 549 predictions. [REPORTED in the module docstring]
* **Promotion.** `src/modeling/promotion.py`: requires a **named person**, a **stated reason** and a
  model that **passes the gate**; no `--force`, no environment variable, no scheduled caller.
  Promoting retires the previous champion in the same transaction; retired is never deleted.
  CLI: `scripts/promote_model.py` (`--approved-by`, `--reason`, `--apply`). **OWNER DECISION** for every use.

## 6. The experimental prediction boundary

* The scheduled stage is `predict.py --apply --experimental`: because no model is `ACTIVE`, the
  pipeline deliberately scores with an `EVALUATED` model and marks the predictions experimental
  ("belongs HERE, in the open" — `pipeline.yml` comment). [VERIFIED]
* `predict.py` refuses observations inside the model's own training window (M4, local) and reports
  `skipped_in_sample`.
* Predictions feed signals; see [SIGNALS_OUTCOMES_AND_ATTRIBUTION.md](SIGNALS_OUTCOMES_AND_ATTRIBUTION.md).

## 7. Research-only modeling tools

| Tool | Purpose | Status |
|---|---|---|
| `src/modeling/first_baseline.py`, `scripts/run_first_baseline.py` | First predictive baseline on the isolated T7 database | RESEARCH-ONLY; T7 is protected |
| `src/modeling/v4_baseline.py`, `v4_feature_audit.py`, `scripts/run_v4_baseline.py` | Corrected V4 baseline (`TARGET_VERSION = "pit-session-v1"`) | RESEARCH-ONLY; V4 is protected |
| `scripts/run_pit_baseline.py` (`pit-baseline-v1`) | Isolated baseline on an **authorized** source; refuses to start without `--source-authorized`, a stated protected window (`--exclude-window`) or `--no-protected-window`, and a new output; never copies labels or feature values; never computes `market.return_60d` or d20 | Ready; **never run on real data** — OWNER DECISION |
| `src/modeling/calibration.py` (F.6C) | Probability calibration and its metrics — "not a tool for turning a failed model into a passing one" | Research |
| `src/modeling/feature_information.py` (F.6D) | Does a feature carry stable information | Research |
| `scripts/research_model_quality.py`, `research_multi_horizon.py`, `research_f6b/f6c/f6d.py`, `research_edge_diagnostic.py` | Pre-registered research harnesses (Phase 25.9, 25.9I-F.6x) | Research; F.6x operate on the protected corpus |

## 8. Why synthetic success proves nothing about markets

The corrected pipeline was tested on two synthetic markets (quant engine report §6) [FIXTURE]:

| Synthetic market | Result |
|---|---|
| No relationship (1,800 events, 5 valid folds) | No model qualified. d1 ridge MAE 0.013296 vs zero 0.013222, out-of-sample R² −0.0056 |
| Planted relationship (β = 1.5) | Ridge qualified; clustered lower bound above 0, R² > 0.05 |

This shows the **methodology** can tell signal from noise **in data built to have a known answer**.
It says nothing about whether news-driven events in real markets are predictable. The real-data
baseline has not been run because the only local databases are protected and the D20 window can
only be read from the protected ledger. Historical scheduled results are not comparable (leaky
labels, different baseline population, invalid regression baseline). **No real-market predictive
edge has been demonstrated.**
