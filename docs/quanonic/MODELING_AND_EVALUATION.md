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

## 9. M04 changes (2026-11-30 / 12-01)

**Status of everything below: implemented and TESTED in disposable copies; committed locally on `quanonic-local-m01-m03` (second local commit, never pushed); NOT deployed.** A workflow change takes effect only after an owner-authorized push. Details: [`missions/M04_models_signals_orchestration_2026_11_30/`](missions/M04_models_signals_orchestration_2026_11_30/).

**`evaluation-contract-v2` — the default for NEW training and evaluation runs** (stricter accounting; no stored
model, evaluation, prediction or signal is rewritten). Every new `trained_models` / `model_evaluations` row records
`evaluation_contract_version`; NULL means `evaluation-contract-v1` (every row written before M04).

| Item | Change |
|---|---|
| QB-077, QB-088 | Training rows are purged on label AVAILABILITY: `legacy_label_resolution` = max(`measured_at` + 1 day, the end session's published close). A label still unknown at an intraday first test cutoff is purged. Shared by the split and walk-forward paths. For US day bars stamped at New York midnight the +1 day already falls after the close, so the close bound is a safety floor that does not bind today; the change is that the split path no longer uses the raw `measured_at` (the walk-forward path already added one day). |
| QB-083 | A resolved point-in-time label whose stored cutoff differs from the observation's current cutoff is excluded with the reason `pit label cutoff differs from the observation's information_cutoff`. |
| QB-089 | Clusters are counted on the rows the model ANSWERED (abstentions excluded). |
| QB-091 | `decision_stump` (no fitter) is refused at configuration time (`UNTRAINABLE_FAMILIES`). |
| QB-093 | `LINEAR_REGRESSION` records its own family (was stored as `ridge_regression`). |
| QB-094 | The random baseline draws per row from the seed and position (`per_row`); stored parameters without it keep the old single draw. |
| QB-101 | Walk-forward evaluations note every valid fold whose feature columns differ from the deployed model's. |

Other changes (default unless stated):

* **QB-095.** Selection and scoring are pinned to one label DEFINITION: `candidates/select(..., label_version)`,
  `scripts/predict.py --label-version` (default `v1`). Promotion retires only the incumbent of the same label name
  AND version.
* **QB-096.** A point-in-time model gets its own identity version (`pit-v1`), so legacy and PIT models never share a
  `model_qualified_id`. Legacy stays `v1`; stored models are never renamed.
* **QB-111.** Each new prediction records the model status and the selection policy at prediction time
  (`predictions.model_status`, `selection_policy`; NULL before M04).
* **QB-190.** The one-off `model_evaluations` rebuild refuses inside an open transaction instead of committing the
  caller's pending work.
* **QB-126.** Promotion records record the code version with a dirty-tree marker (`<sha>+dirty.<12 hex>`).
* **QB-097.** `scripts/model_monitoring_report.py` (READ-ONLY): feature drift and post-training performance of the
  models that score (Brier/ECE for probabilistic ones); report-only step in `pipeline.yml`.
* **Features.** QB-249: for the three features that read the observation's own event metadata
  (`event.confidence`, `event.independent_source_count`, `event.novelty_365d`) the cache key includes a digest of
  that metadata; every other feature keeps the instrument-and-cutoff key. Their definitions are unchanged (still
  `v1`). **Effect on stored values (OWNER DECISION O-M04-9):** stage 7 recomputes every observation, so where two
  observations of one instrument at one cutoff had different event metadata, the value the cache had served from
  the other observation is replaced by the correct one on the next run; the previous value is kept in
  `research_feature_revisions` (M03, QB-191). No other feature value changes. QB-255: the RSI docstring and formula text now say
  "simple-average (Cutler)"; the computation is unchanged (`v1`); a Wilder RSI would be a new version.

Deferred: none of the modelling items. Not changed: the label definitions, `QUANT_PIT_PATH` (not enabled), the
quality gate.

## 10. M06: `feature-policy-v2` — the protected predictor leaves scheduled models (2026-12-02)

**Methodology change approved by the owner (O-M05-10c); part of the OG-1 trail. Implemented locally, TESTED on
synthetic data, not deployed.**

* **What changes.** M05 found that every scheduled model used every numeric feature, including
  `market.return_60d`, the predictor of the protected D20 study (`src/modeling/dataset.py`, the feature loop). From
  M06 on, every NEW model trained by `scripts/train_models.py` — walk-forward folds, the final model and the
  single-split path — excludes `PROTECTED_PREDICTORS = ("market.return_60d",)` (one definition,
  `src/safety/protected_content.py`, re-exported by `src/modeling/dataset.py`). The exclusion is in the SQL that
  reads `research_features` (`load_rows` and `train_models.load_dataset`), so the values are never read into a
  dataset, plus a second filter on the feature-name list. It is an explicit flag (`exclude_protected_predictors=True`)
  that only `scripts/train_models.py` passes (both paths): the frozen research scripts sharing these builders
  (`research_f6b/f6c/f6d`, `research_model_quality`, `research_multi_horizon`, `run_pit_baseline`) keep their recorded
  recipes (M06 review F2). Scoring (`inference.build_matrix`) excludes them in its SQL as well.
* **What is recorded.** `TRAINING_FEATURE_POLICY = "feature-policy-v2"`: in the dataset report
  (`training_feature_policy`, `protected_predictors_excluded`), in the walk-forward run's `versions`, and as
  `TRAINING_POLICY_NOTE` in `trained_models.training_notes_json` of every new model; the stored feature list
  (`feature_names_json`) of a new model never contains the predictor. The label-version feature policy
  (`all-numeric-v1` / `pit-features-v1`) is unchanged and still recorded.
* **Legacy models are refused.** `scripts/predict.py` (through `src/modeling/inference.load_model`) raises
  `ProtectedPredictorModel` (a `NoUsableModel`) for a model whose stored feature list contains a protected predictor:
  "REFUSED - PROTECTED PREDICTOR", "models refused (protected predictor): 1", the named reason
  `REASON_PROTECTED_PREDICTOR_MODEL`, exit 1, nothing written. The trading loop's model gate (`_model_governance`)
  never marks such a model deployable and names the count and reason on the eligibility stage. **Limit:** the loop's eligibility gate (unchanged by M06) still treats a non-deployable model as EXPERIMENTAL, so in a trading-loop session that allows experimental models its signals remain eligible (DEFERRED, O-M06-12). Practical effect on
  the published database: nil — its five monitored models abstain on everything (M05 §4); stage 8 trains a new
  model on every scheduled run.
* **Identity unchanged (D3).** The model specification (feature-set id/version, fingerprint, qualified id
  `ridge_abnormal_return:v1`) is the same before and after the policy; the policy is recorded in the training notes,
  the dataset report and the walk-forward versions only (owner question O-M06-13).
* **What does not change.** Stage 7 still computes the feature (the protected study's data is unchanged); existing
  models and their rows are never modified; `market.drawdown_60d` and the other features are unchanged (O-M06-6).
* Tests: `tests/safety/test_m06_feature_policy.py`. Record: [`missions/M06_release_readiness_2026_12_02/`](missions/M06_release_readiness_2026_12_02/).

## 11. M07: a model identity of its own for `feature-policy-v2` models (2026-12-02)

**D3 superseded for model identities only, owner decision O-M06-13.** D3 still holds for events, reports and
research identities; for models, the previous section's "Identity unchanged (D3)" applies only to models trained
before M07.

* **What changed.** Every model `scripts/train_models.py` trains (walk-forward and single split) follows
  `feature-policy-v2` (§10) and now gets its own identity: the model identity version and the feature-set version
  carry the suffix `-fp2` (`FEATURE_POLICY_IDENTITY_SUFFIX` and `policy_identity_version()` in
  `src/modeling/dataset.py`; `POLICY_MODEL_IDENTITY_VERSION` / `POLICY_FEATURE_SET_VERSION` in
  `scripts/train_models.py`). Legacy label: `ridge_abnormal_return:v1` → **`ridge_abnormal_return:v1-fp2`**;
  point-in-time label: `…:pit-v1` → **`…:pit-v1-fp2`**; feature-set version `v1` → **`v1-fp2`**. The fingerprint
  (which includes the feature-set version) and the `qualified_id` (`model_id:version`) therefore differ from every
  pre-policy model.
* **What does not change.** Stored models keep their identities and are never renamed or rewritten
  (`MODEL_IDENTITY_VERSION` stays as the frozen record of the pre-policy identities); the feature-set ids, the
  dataset version, the hyperparameters and the label definitions are unchanged.
* **Provenance.** `trained_models.model_version`, `feature_set_version` and `model_qualified_id`, every prediction's
  `feature_set_version` / `model_qualified_id`, and the walk-forward run's recorded versions
  (`model_identity_version`, `feature_set_version`, beside `training_feature_policy`) carry the new identity.
* **Consumers.** Selection stays by label definition (`SELECTION_LABEL_NAME` / `SELECTION_LABEL_VERSION`), so both
  kinds are candidates and are never confused (distinct qualified ids; newest first); promotion retires the active
  model of the same label definition, so promoting an `-fp2` model retires a pre-policy incumbent; the
  model-monitoring report lists them under their own qualified ids; the version-comparison report has a new
  additive section `model_identity` (trained models by identity version, `pre-policy` vs `feature-policy-v2`; report
  version unchanged because no existing section changed).
* Tests: `tests/safety/test_m07_model_identity_fp2.py`; one class-(b) update in
  `tests/safety/test_m04_models_signals.py` (the M04 identity test now expects the `-fp2` identity for new models and
  still checks that the pre-policy map is unchanged and that legacy and point-in-time identities differ). Record:
  [`missions/M07_pre_merge_finalisation_2026_12_02/`](missions/M07_pre_merge_finalisation_2026_12_02/).
