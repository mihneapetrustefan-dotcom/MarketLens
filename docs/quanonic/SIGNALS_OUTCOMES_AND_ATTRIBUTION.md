# Signals, outcomes and attribution

> Canonical page for: the prediction-to-signal lifecycle, signal validation thresholds, supersession,
> expected returns versus probabilities, outcome methods `v1` and `v2`, revisions, horizon alignment,
> benchmark-relative outcomes, error attribution and historical immutability.

## 1. Prediction → signal lifecycle

```mermaid
flowchart LR
  P[predictions<br/>predict.py --experimental] --> CP[current_predictions<br/>one per model spec and horizon]
  CP --> ST[MLDirectionalStrategy<br/>src/signals/strategy.py]
  ST --> C[SignalCandidate]
  C --> V{SignalValidator<br/>src/signals/validator.py}
  V -- passes --> A[signal ACTIVE]
  V -- fails --> S[signal SUPPRESSED / REJECTED<br/>with reasons in signal_suppressions]
  A --> E[EXPIRED after valid_until]
  A --> SU[SUPERSEDED by a newer signal<br/>same strategy + instrument]
```

Signal kinds: `directional`, `event_driven`, `volatility`, `risk_warning` (never an entry signal).
Directions: `long`, `short`, `neutral`, `no_signal`. Statuses: `pending`, `active`, `expired`,
`superseded`, `rejected`, `suppressed`. [VERIFIED: `src/domain/signal_models.py`]

### 1.1 Which predictions count (fixed 2026-11-13, local)

* `current_predictions` keeps **one prediction per model specification**, from the most recently
  trained model, for the strategy's horizon; refits are counted as `superseded_refit`, other horizons
  as `other_horizon`. Before, every historical refit was averaged as an equal current opinion (S1).
* `directional_view`: a classifier's direction is read from **P(up) − 0.5**; only **return**
  forecasts enter the expected return. **Probabilities are never treated as returns** (S2: before,
  0.55 and +0.01 averaged into a 28 % "expected return").

### 1.2 Validation thresholds

`SignalValidator` config (versioned, `src/signals/validator.py`) [VERIFIED]:

| Threshold | Default | Suppression reason |
|---|---|---|
| `min_confidence` | 0.25 | `low_confidence` |
| `min_strength` | 0.10 | `below_strength_threshold` |
| `max_prediction_age_days` | 7.0 | `stale_prediction` / data quality |
| Model abstained / unsupported instrument / poor data | — | `model_abstained`, `unsupported_instrument`, `poor_data_quality` |
| Conflicting models | — | `model_conflict` |
| Small evidence sample | — | `small_sample_evidence` |

Other reasons in the enum: `model_not_active`, `insufficient_features`, `expired_event`.
`generate_signals.py` exposes `--min-confidence`, `--min-strength` and `--allow-small-sample`.
Since 2026-11-13 (local) `--allow-small-sample` lifts only the suppression; it keeps the caveat and
the confidence halving (S3). Signals born already past `valid_until` are suppressed as stale (S4).
The Wednesday research run exists because predictions expire after 7 days. [VERIFIED: `pipeline.yml` header]

### 1.3 Identity, supersession and atomicity

* One active signal per strategy and instrument; a late-arriving signal is recorded as superseded
  (2026-11-12 fix).
* A stored `signal_id` is never overwritten by a different claim → `SignalHistoryConflict` (S5).
* Save and supersede happen in **one transaction** with rollback (S6).
[REPORTED; TESTED: `tests/signals/test_supersession_order.py`, `test_signal_output_consistency.py`]

### 1.4 What a signal is not

A signal is decision support produced from **experimental** predictions of an un-promoted model. It
does not create orders. Portfolio sizing treats confidence as "a gate, not a multiplier" and the
default risk constraint set requires 0.40 confidence before a signal may add exposure
(`src/portfolio/constraints.py`). See [PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md](PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md).

## 2. Outcomes

Stage 11 `measure_outcomes.py --apply --predictions` measures what happened after every prediction
and signal. Default horizons: `15m`, `1h`, `4h`, `1d`, `3d`, `5d`, `10d`
(`DEFAULT_HORIZONS`, `src/domain/outcome_models.py`). Outcomes are reported as distributions, not
win/loss (`src/outcomes/analytics.py`). [VERIFIED]

### 2.1 Method `v1` versus `v2`

| | `v1` (`src/outcomes/measurement.py`) | `v2` (`src/outcomes/measurement_v2.py`) |
|---|---|---|
| Version constant | `OUTCOME_METHOD_VERSION = "v1"` | `OUTCOME_METHOD_VERSION_PIT = "v2"` |
| Status | **scheduled default**; aggregates and dashboards use it | **opt-in** step 11b with `--no-aggregates`; not deployed |
| Reference | first bar stamped at/after cutoff | first official close published at/after cutoff |
| Horizon | next N bars in the cache | exactly N sessions; `PENDING` / `INSUFFICIENT_DATA` |
| Forecast scoring | against every horizon (O1) | own horizon and target only; PIT models on the label interval |
| Benchmark | none | SPY leg over the same sessions → abnormal return |
| Excursions | include reference bar | after reference only |
| Rescoring | overwrote settled rows (O7) | revisions table, numbered, with reason |
| Row origin | existing rows read as `measurement_origin = 'original'` | `measurement_origin` constants `original` / `recomputed` (`src/domain/outcome_models.py`); together with method version and status, five states are distinguishable: original, new methodology, recomputed, pending, insufficient [REPORTED] |

Full temporal semantics: [POINT_IN_TIME_METHODOLOGY.md §9](POINT_IN_TIME_METHODOLOGY.md#9-outcome-method-v2--point-in-time-outcomes).

### 2.2 Historical immutability

* `outcome_measurements` primary key `(subject_kind, subject_id, horizon, method_version)` — `v1` and
  `v2` rows coexist; `v2` never reads or rewrites a `v1` row.
* `--rescore` never replaces a settled row; differences are appended to
  `outcome_measurement_revisions` (PK adds `revision`).
* Stored `v1` rows may be mis-measured (older subjects measured from the wrong date; cross-horizon
  error). `suspect_reference_gaps()` (`src/outcomes/pipeline.py`) counts them **read-only**.
  Re-measurement under `v2` and promotion of `v2` to aggregates are **OWNER DECISIONS**.

### 2.3 Model attribution in outcomes

`attribute_model` picks the attributed model deterministically: weakest status, then newest
trained, then id; abstentions are never attributed (O5; previously "last non-active row wins" from
unordered SQL). Direction for probabilistic predictions comes from the predicted class (O6).
[REPORTED; TESTED: `tests/outcomes/test_outcome_method_v2.py`]

## 3. Error attribution (Phase 20)

Stage 12 `attribute_errors.py --apply` runs one deterministic detector per error type
(`src/attribution/detectors.py`) — "each cites numbers or stays silent" — ranks findings
(`engine.py`), persists them and queues them for human review (`pipeline.py`, idempotent).

Error types (`src/domain/attribution_models.py`): `prediction_error`, `magnitude_error`,
`horizon_mismatch`, `signal_error`, `timing_error`, `sizing_error`, `risk_error`,
`execution_error`, `regime_error`, `data_error`, `portfolio_error`, plus `no_error`,
`expected_loss`, `unknown`. Confidence levels: `high`, `medium`, `low`, `insufficient_evidence`.
Tables: `error_attributions`, `attribution_evidence`, `attribution_review_queue`.

**Leakage caution.** An attribution such as `primary_error` is knowable only after the outcome. The
autoresearch governance refuses to use such fields as filters (see
[EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md](EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md#4-governance-defences)).

## 4. Memory (Phase 21)

Stage 13 `build_memory.py --apply` turns outcome + attribution + decision-time context
(`ctx-v1`) into `trading_experiences` and deterministic `memory_patterns` — "transparent
aggregation, not learning" (`src/memory/patterns.py`). Retrieval can answer as of a past date.

## 5. Signal evaluation

`scripts/evaluate_signals.py` (manual, `evaluate_signals.yml`) scores stored signals against realized
outcomes into `signal_outcomes` (PK `(signal_id, horizon)`) and `signal_evaluations`, and renders
`docs/signals.html`. It is not part of the scheduled pipeline. [VERIFIED]

## 6. M03 changes to outcomes, attribution, memory and execution records (2026-11-20/29)

**Status: implemented locally, committed only locally, not deployed.** Verification: hermetic test modules run in a disposable copy (`TESTED`) and static checks; results in [`docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md`](missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md). Nothing here ran against a real or protected database, a broker or the network, and no workflow selects a new version.

* **Outcome agreement (QB-118, default).** A recomputation "agrees" with the stored outcome only if
  `inputs_digest`, `abnormal_return` and `error` agree too; a benchmark-only change now produces a revision
  instead of passing silently.
* **Attribution (QB-120, opt-in `attribution-v2`).** `scripts/attribute_errors.py --method-version
  attribution-v2` re-diagnoses subjects whose attribution was made on a non-settled outcome (`pending`), writing
  the previous rows and evidence to `error_attribution_revisions` before replacing them; at most one primary per
  (subject, horizon, method). The scheduled run still uses v1.
* **Memory (QB-123, opt-in `memory-v2`).** Identity includes the outcome and attribution method versions, so v1
  and v2 experiences coexist (`trading_experiences_v2`); an "unknown" primary from a non-settled outcome is
  INCOMPLETE. A v1 rebuild that changes a stored experience logs the previous row to
  `trading_experience_revisions`.
* **Predictions (QB-193).** A new prediction for a (model, observation) pair marks the current one superseded
  (`superseded_by`, `superseded_at`) once `scripts/migrate_unique_indexes.py --apply` has added those columns and
  the partial UNIQUE index; a stored prediction is never rewritten. Only after that migration does the outcome
  pipeline stop measuring superseded predictions (one that already has a pending outcome is still measured);
  before it, every prediction is measured as before (versioning rule).
* **Signals (QB-241).** Optional UNIQUE index on `signal_identity_hash` (same migration, `--apply` only; refuses
  and deletes nothing when duplicates exist).
* **Execution fills (QB-195).** A re-saved fill updates only its commission fields; a fill without an execution id
  gets a deterministic fallback id, so two partial fills are both stored; an idempotency conflict never deletes.
* **Risk decisions (QB-196, partial).** A re-evaluation keeps the earlier decision in a revision row; the tables
  still use `INSERT OR REPLACE` (owner question O-M03-2).
* **Data-health report.** `scripts/data_health_report.py` shows the PENDING outcome backlog by method version and
  UNKNOWN attributions on non-settled outcomes (OPERATIONS_AND_RUNBOOKS R13).

## 7. M04 changes (2026-11-30 / 12-01)

**Status of everything below: implemented and TESTED in disposable copies; committed locally on `quanonic-local-m01-m03` (second local commit, never pushed); NOT deployed.** A workflow change takes effect only after an owner-authorized push.

* **QB-105 — `signal-identity-v2` (default for new signals).** One tuple (strategy id and version, strategy
  configuration version, validation configuration version, instrument, cutoff) derives both the identity hash and
  `signal_id`. The validator no longer overwrites `configuration_version`; it records
  `validation_config_version` (new column), and `identity_version` is stored. A claim already recorded under v1 is
  recognised as a duplicate (no population change). A different configuration's claim for a cutoff that already
  has a live signal is RECORDED but never active (`configuration_variants`), so a configuration change never puts
  two live views side by side; such a signal (and one that is out of date on arrival) is saved SUPERSEDED from the
  start, so its log and provenance never show it active. The guard "a stored signal id is never overwritten by a
  different claim" is unchanged. **Population effect (owner-triggered):** after an owner bumps a strategy or
  validation configuration version, regeneration records a variant for every already-signalled cutoff (never
  active); outcome measurement, attribution and memory read signals of every status, so those variants enter them.
* **QB-112.** `signal_status_transitions` (append-only) logs every status change; `signals_as_of(moment)` returns the
  status the signal HAD at that moment (`known_at_moment=True` also excludes signals created after it). Signals
  saved before M04 have no log and keep their stored status.
* **QB-113.** A prediction from an unknown model (no label) or without a specification is excluded and counted
  (`unknown_horizon`, `unknown_specification`) instead of passing through.
* **QB-121.** The attribution page and the `analytics`/`api` readers are pinned to ONE outcome method version by
  default (the newest, stated on the page; `outcome_method_version=None` pools explicitly) and report subject kinds
  separately. Changing the attribution identity key to include the outcome
  version is DEFERRED (non-additive primary-key change).
* **QB-122 — new opt-in version `memory-v3`.** `memory-v2` plus an as-of "unexpected" rule: each outcome is judged
  against the outcomes available STRICTLY BEFORE it (expanding band, 10th–90th percentile); an incremental build
  classifies exactly like a full one. `build_memory.py --memory-version memory-v3`; rows sit beside `memory-v2`
  in `trading_experiences_v2` (version-keyed). `v1` and `memory-v2` are unchanged.
* **P2 — signal provenance.** `signal_provenance` (append-only) is written in the SAME transaction as each new
  signal: one signal-level row and one row per contributing prediction (model, label definition, evaluation
  contract, model status and selection policy at prediction time). `scripts/explain_signal.py --db <copy> --explain
  <signal_id> [--json]` (READ-ONLY) prints it; a signal from before M04 reads "provenance not recorded (pre-M04)".
* **P1 — version comparison.** `scripts/version_comparison_report.py --db <copy> --out <dir>` (in-memory copy) and
  the manual workflow `version_comparison.yml` compare outcome v1/v2, attribution v1/v2, memory v1/v2/v3,
  corroboration v1/v2, labels v1/pit-session-v1 (d1, d5), feature inputs v1/v2, signal identity, evaluation
  contract, window counting and the memory "unexpected" rule. Nothing is promoted.
* **Unchanged (owner decisions):** the scheduled attribution stays `v1` (QB-120); Outcome v2 is not promoted.
