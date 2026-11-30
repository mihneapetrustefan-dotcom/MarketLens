# Glossary

> Terms as used in code and documentation. Where a term has a code definition, the source is given.

| Term | Definition | Source / see |
|---|---|---|
| **Article** | One collected news item (legacy `articles`; canonical `news_articles`). | `src/news_database.py`, `src/data_access/news_schema.py` |
| **Event** | A typed occurrence extracted from one article (a *report*), with category → type → subtype, entities and evidence. | `src/events/extractor.py`, `src/events/taxonomy.py` |
| **Report** | An extracted event before fusion; many reports can describe one occurrence. | `events` table |
| **Fusion** | Deciding which reports describe the same occurrence and merging them into a canonical event, biased against false merges, with corroboration and contradiction tracking. | `src/fusion/` |
| **Canonical event** | The fused representation of one real-world occurrence. | `canonical_events` |
| **Canonical identity** | The id of a canonical event. Scheme `report_set` (hash of member reports; changes when membership changes — TD-20) or `fingerprint` (event type, entities, 3-day time bucket; stable). Production retains `report_set` (decision D3). | `src/events/identity.py` |
| **Event study** | Measurement of an instrument's returns, volatility and volume around an event over declared windows. | `src/impact/engine.py`, `pit_study.py` |
| **Observation** | One (event, instrument) research row at an information cutoff, split into features and labels; id `obs-<sha1(event|instrument)[:16]>`. | `scripts/build_research_observations.py` |
| **Cutoff / decision cutoff** | The moment of information an observation or decision may use. | `src/pointintime/view.py` |
| **Point-in-time (PIT)** | Using only information knowable at the cutoff; enforced structurally and by versioned rules. | [POINT_IN_TIME_METHODOLOGY.md](POINT_IN_TIME_METHODOLOGY.md) |
| **Availability** | The moment a value became knowable (not its timestamp). For candles: `pit-availability-v1`. | `src/marketdata/candle_availability.py` |
| **Feature** | A value known at the cutoff, used as model input (21 library definitions). | `src/features/library.py` |
| **Label** | The post-cutoff target a model is trained on (`dN.abnormal_return`, `dN.raw_return`) under a label version (`v1`, `pit-session-v1`). | `research_labels`, `pit_event_labels` |
| **Reaction session (R0)** | First NYSE session not yet closed at the cutoff; `dN` ends at the close of the N-th session after R0. | `src/impact/session_labels.py` |
| **Resolved label / `resolved_at`** | A label whose outcome session has been observed; `resolved_at` is when it became resolvable (used to purge training rows). Resolved labels are immutable. | `src/impact/pit_study.py` |
| **Benchmark** | SPY leg over the same sessions; abnormal = raw − benchmark (beta 1). | `src/impact/calculations.py` |
| **Baseline** | A fixed naive predictor a model must beat (zero, training mean/median; base rate, coin, majority class). | `src/modeling/evaluation.py`, `walk_forward.py` |
| **Model specification** | A named model configuration (`ridge_a1`, `ridge_a10`, `ridge_a100`, `logistic_l2`). | `src/modeling/walk_forward.py` |
| **Walk-forward** | Expanding-window validation where each fold trains only on rows before its test block (`walk-forward-v1`). | `src/modeling/walk_forward.py` |
| **Purging** | Removing training rows whose label information overlaps the test period (label unresolved at the boundary; shared event/report/article). | `walk_forward.py`, `splits.py` |
| **Embargo** | A time gap after the training period within which rows are excluded (`embargo_days`). | same |
| **Evaluation contract** | Task-appropriate metrics, valid baselines, clustered uncertainty (`eval-contract-v1`). | `src/modeling/evaluation.py` |
| **Deployable / unjudged** | `is_deployable`: True only if all baselines are beaten with adequate sample; None = cannot be judged. | `src/domain/model_models.py` |
| **Challenger** | A versioned alternative model/strategy compared fairly against a baseline and released only by human review. | `src/challengers/` |
| **Prediction** | A model's output for an observation (`predictions`); currently experimental. | `src/modeling/inference.py` |
| **Strategy** | A rule that turns current predictions into signal candidates (`MLDirectionalStrategy`). | `src/signals/strategy.py` |
| **Signal** | A validated, bounded, explainable claim (direction, strength, confidence, validity) — decision support, not an order. | `src/signals/` |
| **Outcome** | The measured result after a prediction or signal, per horizon and method version (`v1`, `v2`). | `src/outcomes/` |
| **Resolved outcome** | An outcome whose horizon has fully elapsed and been measured; `v2` distinguishes pending and insufficient data. | `measurement_v2.py` |
| **Attribution** | Deterministic classification of why an outcome deviated (error types). | `src/attribution/` |
| **Memory / experience / pattern** | Structured outcome + attribution + context; deterministic aggregates. | `src/memory/` |
| **Experiment** | A frozen hypothesis test with a chronological split and registered arms. | `src/experiments/` |
| **Research artifact** | An isolated database or result file built from a read-only source (T6B, T7, TD-29/30 artifact, `pit-baseline-v1`). | [SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md](SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md) |
| **Protected experiment** | The single-use D20 test `exp-d20-reversal-anchor-v2-protected`, locked by the protected ledger. | `src/research/protected_ledger.py` |
| **Publication ledger** | Hash-chained JSONL on branch `db-publication-ledger` whose last `publication` entry is the database pointer (`db-publication-ledger-v1`). | `src/pipeline/db_publication.py` |
| **Compare-and-swap (CAS)** | Publishing by a non-force push onto the ledger commit seen at download; a stale writer is rejected. | same |
| **Durability** | A run's output is official only once a later job verifies it in the published database. | `src/pipeline/run_ledger.py` |
| **Fail closed** | A check that cannot be shown to pass counts as failed. | [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md#7-failure-handling-and-fail-closed-behaviour) |
| **Shadow** | Computes what it would do without acting (adaptive layer). | `src/adaptive/` |
| **Legacy path** | The scheduled default research path on `v1` labels and outcomes. | [POINT_IN_TIME_METHODOLOGY.md §10](POINT_IN_TIME_METHODOLOGY.md#10-what-remains-look-ahead-biased-on-the-legacy-path) |
