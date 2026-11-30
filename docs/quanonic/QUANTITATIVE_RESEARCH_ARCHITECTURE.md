# Quantitative research architecture

> Canonical overview of the full research method, from event study to performance monitoring. It
> explains how the stages fit together and links to the page that owns each detail:
> temporal rules → [POINT_IN_TIME_METHODOLOGY.md](POINT_IN_TIME_METHODOLOGY.md);
> models → [MODELING_AND_EVALUATION.md](MODELING_AND_EVALUATION.md);
> signals/outcomes → [SIGNALS_OUTCOMES_AND_ATTRIBUTION.md](SIGNALS_OUTCOMES_AND_ATTRIBUTION.md);
> experiments → [EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md](EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md).

## 1. The research question

Does information about a corporate or market **event**, as known at the moment it became public,
contain information about the instrument's subsequent **abnormal return** relative to the market?
Every component exists to answer that question without fooling itself: point-in-time correctness,
never imputing, mandatory baselines, versioned methods and pre-registration.

## 2. Objects and how they relate

```mermaid
flowchart LR
  EV[canonical event<br/>what happened, when public] --> OBS[observation<br/>event × instrument, at a cutoff]
  OBS --> F[features<br/>known at the cutoff]
  OBS --> L[labels<br/>what happened after]
  F --> M[model<br/>trained on resolved labels]
  L --> M
  M --> PR[prediction<br/>model output for a new observation]
  PR --> SG[signal<br/>validated, bounded claim]
  PR --> OUT[outcome<br/>realised result of a prediction/signal]
  SG --> OUT
  OUT --> AT[attribution<br/>why it was wrong]
  AT --> MEM[memory / experiments]
```

* A **feature** may only use the information set at the cutoff; a **label** and an **outcome** are
  measurements after the cutoff and may only evaluate. Labels are the training target of a model;
  outcomes measure what happened to a specific prediction or signal. Definitions: [GLOSSARY.md](GLOSSARY.md).

## 3. Event-study methodology

* **Legacy (scheduled) engine** `src/impact/engine.py` (Phase 6): event → market visibility time
  (`market_visibility_latest`, the conservative latest plausible publication moment) → declared
  windows (`DEFAULT_WINDOWS` in `src/domain/impact_models.py`: `pre_60m`, `pre_30m`, `pre_5m`,
  `intraday_5m/15m/30m/60m`, `d1`, `d3`, `d5`, `d10`, `d20`) → returns, volatility, volume.
  Expected return is **market-adjusted** (`expected_return_market_adjusted`: benchmark return, beta 1);
  abnormal = raw − expected (`src/impact/calculations.py`). Minimum baseline observations: 20.
  This engine has the look-ahead defects L1–L6.
* **Point-in-time study** `pit-study-v1` (opt-in): the same abnormal-return formula, but bases,
  baselines and outcomes chosen under `pit-session-v1`, `pit-availability-v1`, finality and
  `price-basis-v1`; windows d1, d3, d5, d10 only.

## 4. Observation construction

`scripts/build_research_observations.py` (Phase 7) reframes each event study into an
**InformationSnapshot** (pre-event features, all with `as_of <= information_cutoff`) and an
**OutcomeSet** (post-event labels), with a leakage gate. The cutoff is Phase 6's
`market_visibility_latest`. Contemporaneous event attributes (event type, category, Phase 5
source counts and quality) are the stated exception (spec §27). Observation id:
`obs-<sha1(event_id|instrument_id)[:16]>`. Since 2026-11-12 (local) the stage deletes only its own
rows. Cohorts and the dataset builder live in `src/research/builder.py`; safe as-of joins in
`src/research/temporal.py`. [VERIFIED]

## 5. Feature engineering

`src/features/engine.py` (registry, dependency graph, computation) and `src/features/library.py`
(21 definitions with point-in-time transformations); stage 7 `compute_features.py` applies
`pit-availability-v1` (local) and excludes the event from its own history. Features declare a
temporal kind: `as_of_cutoff`, `trailing_window`, or `contemporaneous_event`
(`src/domain/feature_models.py`), and a missing-value policy (`missing`, `not_applicable`,
`insufficient_history`, `zero_is_semantic`) — never imputed. Intraday features (Phase 25.9F) live in
`src/features/intraday.py` and the capture store. Feature catalogue:
[MODELING_AND_EVALUATION.md §2](MODELING_AND_EVALUATION.md#2-training-data).

## 6. Labels and benchmarks

| Label family | Definition | Table | Use |
|---|---|---|---|
| `v1` | legacy event-study windows (`dN.abnormal_return`, `dN.raw_return`) | `research_labels` | scheduled default training |
| `anchor-v2` | Phase 25.9B anchor method | anchor-v2 label tables (beside v1) | protected D20 readiness |
| `pit-session-v1` | reaction-session-exact | `pit_event_labels` | opt-in training (`--label-version pit-session-v1`) |

Benchmark: **SPY**, as an index/ETF leg over the same sessions (`pit-session-v1`) or the same window
(legacy). Production label choice (d1 vs d5; regular-hours exclusion) is an **OWNER DECISION**.

## 7. Training, validation and evaluation

`train_models.py` trains `ridge_a1` (scheduled) with pre-declared challengers under
`walk-forward-v1` (default, local) or the single split (`--validation single`), and evaluates under
`eval-contract-v1` with mandatory baselines, cluster-bootstrap intervals and Bonferroni-adjusted
paired comparisons. Purging and embargo: exact label-resolution purge (`resolved_at`), embargo days,
shared-information purge. Details: [MODELING_AND_EVALUATION.md](MODELING_AND_EVALUATION.md).

## 8. Prediction and signal generation

`predict.py --experimental` scores current observations with the latest evaluated model (no model is
`ACTIVE`), refusing in-sample rows; `generate_signals.py` converts current predictions into validated
signals. Details: [SIGNALS_OUTCOMES_AND_ATTRIBUTION.md](SIGNALS_OUTCOMES_AND_ATTRIBUTION.md).

## 9. Outcome measurement and attribution

`measure_outcomes.py` measures each prediction and signal over `15m`…`10d` horizons under method
`v1` (default) or `v2` (opt-in); `attribute_errors.py` classifies errors; `build_memory.py` turns them
into experiences and patterns.

## 10. Experiments, challengers and pre-registration

Hypotheses become frozen experiments with chronological splits; challengers are compared fairly and
released only by human review; pre-registered studies refuse to re-run. Details:
[EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md](EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md).

## 11. Performance monitoring

| Mechanism | What it monitors | Where | Scheduled? |
|---|---|---|---|
| Model evaluations | out-of-sample metrics vs baselines, per fold | `model_evaluations`, `walk_forward_*` | yes (training) |
| Model statuses | `ACTIVE` → `DEGRADED` when evidence withdraws | `src/modeling/selection.py` | only with an active model (none) |
| Outcome analytics | distributions per horizon, model, signal | `src/outcomes/analytics.py`, `outcome_aggregates` | yes (`v1`) |
| Signal evaluation | signal outcomes and evaluations | `scripts/evaluate_signals.py` | manual |
| Research integrity audit | leakage, protected ledger, canonical reference integrity | `scripts/audit_research_integrity.py` | manual ("integrity audits run nowhere", TD-22) |
| Dashboard | public HTML view of research and legacy outputs | `scripts/build_dashboard.py`, `src/dashboard.py` | yes |

TD-22 (open): monitoring reports, but nothing alerts on research quality. [REPORTED]

## 12. What this architecture has and has not shown

* It has shown, on synthetic fixtures, that the corrected methodology rejects a no-signal market and
  detects a planted signal. [FIXTURE]
* It has **not** shown any predictive edge on real data. The legacy scheduled metrics are measured
  on look-ahead-biased labels and are not evidence. The real-data point-in-time baseline awaits an
  authorized source (**OWNER DECISION**).
