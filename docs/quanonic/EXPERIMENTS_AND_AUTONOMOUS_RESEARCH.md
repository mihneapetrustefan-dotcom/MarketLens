# Experiments and autonomous research

> Canonical page for: the experiment lifecycle, proposals and hypotheses, experimental datasets,
> challenger models, comparisons, promotion rules, negative-result retention, the adaptive research
> foundations and the limits of what is automated.

> **What runs automatically:** only *drafting* experiment proposals (`run_experiment.py --propose`)
> and *observing and triaging* research questions (`run_research.py --questions`). Nothing on the
> schedule runs an experiment, trains a challenger, changes a threshold or promotes a model.
> [VERIFIED: `pipeline.yml` steps 14 and 15]

## 1. Experiment lab (Phase 22)

Source `src/experiments/` (`engine.py`, `evaluators.py`, `templates.py`, `api.py`); CLI
`scripts/run_experiment.py`.

```mermaid
flowchart LR
  T[template / memory pattern / attribution] --> H[hypothesis<br/>hypothesis_families]
  H --> D[frozen definition<br/>experiments: draft → planned]
  D --> SNAP[dataset snapshot]
  SNAP --> SPLIT[chronological split]
  SPLIT --> EV[evaluate baseline arm vs candidate arm<br/>registered evaluators only]
  EV --> ROB[robustness]
  ROB --> DEC{decision}
  DEC --> PASS[passed]
  DEC --> REJ[rejected]
  DEC --> INC[inconclusive]
```

* Statuses: `draft`, `planned`, `queued`, `running`, `completed`, `failed`, `cancelled`,
  `inconclusive`, `passed`, `rejected`. Experiment types: feature, model, signal, strategy, regime,
  label, portfolio, execution, risk (`src/domain/experiment_models.py`).
* **Security by registry:** arms are selected from a registry of evaluators, "a registry, not a code
  path" (`src/experiments/evaluators.py`) — an experiment cannot inject code.
* **Negative results are kept.** Rejected and inconclusive experiments remain in `experiments` /
  `experiment_results` with their artifacts.
* Method version `EXPERIMENT_METHOD_VERSION = "v1"`.
* Tests: `tests/experiments/` (83), including `test_engine_and_safety.py` (asserts no evaluator
  reaches for `os.system`).

## 2. Governed research loop — "autoresearch" (Phase 23)

Source `src/autoresearch/` (12 modules); CLI `scripts/run_research.py` (`--observe`, `--questions`,
…). The loop is: **observations** (detectors over existing tables, `observations.py`) →
**questions** (`questions.py`) → **hypotheses** that can be shown wrong (`hypotheses.py`) →
**prioritisation** and stopping (`prioritization.py`) → **queue with a budget** (`queue.py`) → one
bounded **cycle** (`cycle.py`) → **candidates** (`candidates.py`) → **conclusions**, with every action
in `autoresearch_audit` and a controlled tool surface (`tools.py`).

It is **not** an autonomous trader or model builder. The scheduled pipeline only runs the
observe/triage step. Running cycles is manual. The candidates registry states "the line it does not
cross": a candidate is not a model and not a promotion. [VERIFIED: module docstrings, `pipeline.yml`]

## 3. Challengers (Phase 24)

Source `src/challengers/`; CLI `scripts/run_challenger.py` (manual). A research candidate becomes a
versioned **challenger** that is frozen while evaluated, is compared fairly against a versioned
baseline (`evaluation.py`), and leaves the system only through **human review** (`workflow.py`:
"the human review that is the only way out of the system"). Tables `challengers`,
`challenger_runs`, `challenger_results`, `challenger_queue`, `challenger_reviews`,
`challenger_audit`. Method version `CHALLENGER_METHOD_VERSION = "v1"`.

Within `walk-forward-v1`, `ridge_a10`, `ridge_a100` and `logistic_l2` are pre-declared challengers to
`ridge_a1`, with a Bonferroni-adjusted bar ([MODELING_AND_EVALUATION.md](MODELING_AND_EVALUATION.md)).

## 4. Governance defences

`src/autoresearch/governance.py` implements four defences, as refusals where possible:

| # | Mistake guarded | Mechanism |
|---|---|---|
| 1 | **Decision-time leakage** | A cohort defined on a field that exists only after the outcome (e.g. attribution `primary_error`) cannot be a filter — raises |
| 2 | **Protected test regions** | `autoresearch_protected_windows`: data the researcher may not touch — raises |
| 3 | **Data snooping** | `autoresearch_window_usage` ledger counts how often each window was tested; numbers travel with conclusions |
| 4 | **Multiple testing** | hypotheses, variants and comparisons are counted (`autoresearch_family_state`) |

Plus the single-use **protected-test ledger** for the D20 hypothesis (`src/research/protected_ledger.py`,
`research/protected_tests/ledger.jsonl`): a protected evaluation can be opened once, an `OPENING`
entry is written before any statistic exists, and a changed specification cannot open the
registered test. See [SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md](SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md).

## 5. Pre-registered research (Phase 25.9 → 25.9I-F.6D)

| Study | Pre-registration | Harness | Data | Status |
|---|---|---|---|---|
| Phase 25.9 model quality | `docs/PHASE_25_9_PREREGISTRATION.md` | `scripts/research_model_quality.py` | production snapshot | REPORTED complete |
| 25.9A edge discovery | `docs/PHASE_25_9A_PREREGISTRATION.md` | `scripts/research_edge_diagnostic.py` | production snapshot | REPORTED |
| 25.9B D20 reversal (protected) | `docs/PHASE_25_9B_PREREGISTRATION.md` | `scripts/validate_d20_reversal.py`, `check_d20_readiness.py` | **protected** | Frozen; **not consumed** per the ledger (REPORTED; the ledger was not opened for this documentation) |
| 25.9I-F.6 multi-horizon | `docs/PHASE_25_9I_F6_PREREGISTRATION.md` | `scripts/research_multi_horizon.py` | production snapshot | REPORTED |
| 25.9I-F.6B frozen multi-horizon | `docs/PHASE_25_9I_F6B_PREREGISTRATION.md`, handoff JSON | `scripts/research_f6b.py` | corpus v2 (**protected**) | executed once; results `docs/PHASE_25_9I_F6B_RESULTS.json` |
| 25.9I-F.6C calibration | `docs/PHASE_25_9I_F6C_PREREGISTRATION.md` | `scripts/research_f6c.py` | corpus v2 | results JSON |
| 25.9I-F.6D feature information | `docs/PHASE_25_9I_F6D_PREREGISTRATION.md` | `scripts/research_f6d.py` | corpus v2 | results JSON |

The F.6x harnesses record `research_executions` in the corpus database and **refuse to run a
completed frozen experiment again** ("re-running it would not be independent evidence"). Their test
suites call `run()` against the real corpus path to prove the refusal — one reason those tests are
excluded from safe local runs ([TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md)).

## 6. Adaptive research foundations (Phase 25.9I)

`src/adaptive/` provides research infrastructure that is **shadow-only**: horizon and model
inventories built from evidence (`horizon_inventory.py`, `model_inventory.py`), sample adequacy
(`sample_adequacy.py`, `MIN_EFFECTIVE_SAMPLE`, `MIN_VALID_FOLDS`), research snapshots and frozen
handoffs (`research_snapshot.py`), corpus versioning and recovery lineage (`corpus_versioning.py`,
`corpus_funnel.py`). All adaptive flags are off (`src/adaptive/flags.py`).

## 7. Limitations

* The experiment lab and challengers have never been used to promote anything; no promotion exists.
* Experiments evaluate on the database they are given; on the legacy label path that means
  look-ahead-biased targets ([POINT_IN_TIME_METHODOLOGY.md §10](POINT_IN_TIME_METHODOLOGY.md#10-what-remains-look-ahead-biased-on-the-legacy-path)).
* The autoresearch loop's question generation depends on memory patterns, which inherit the same
  label bias.
* None of this subsystem was re-audited in the November 2026 transformations (listed as "not
  audited": attribution, memory, experiments, autonomous research, challengers). [REPORTED: 2026-11-12 report]

## 8. M04 changes (2026-11-30 / 12-01)

**Status of everything below: implemented and TESTED in disposable copies; committed locally on `quanonic-local-m01-m03` (second local commit, never pushed); NOT deployed.** A workflow change takes effect only after an owner-authorized push.

* **QB-126 / QB-127 — code version.** `src/research/code_version.py` records `<sha>`, `<sha>+dirty.<12 hex>` (a
  digest of `git diff HEAD` over CODE only: `src/`, `scripts/`, the root `*.py`, `requirements.txt`; data, docs and
  the protected locations are excluded) or `""` (no git). Experiments, challengers, autoresearch candidates and promotions use
  it. A run records the code that EXECUTED it, and the experiment and challenger caches are keyed on it: a
  changed evaluator is never served from cache. A dirty tree whose diff could not be read never reuses anything.
* **QB-129.** A challenger is refused when its test window starts on or before the end of the window its
  originating experiment was selected on (from the autoresearch usage log); when that window was never recorded,
  the result carries the limitation instead.
* **QB-130.** Window reuse is counted by OVERLAP (`window-overlap-v1`, default); `exact-key-v1` (before M04)
  stays selectable with `method=`.
* **QB-131.** A period with a missing bound is refused when any protected window is declared (it used to pass).
  Mirroring the D20 window itself is DEFERRED: its dates live only in the protected ledger.
* **QB-132.** `model_status` and `quality` are classed as LATER STATE (refused like outcome fields); an
  unclassified field is now refused instead of allowed.
* **QB-253.** `scripts/audit_duplicate_comparisons.py --db <copy> [--out <dir>]` (READ-ONLY) groups experiments by
  exactly the integrity check's `comparison_fingerprint` and classifies each group (different wording / results
  differ / not all run). Running it on the real database is the owner's (OWNER DECISION).

## 9. M06: proposal de-duplication (2026-12-02)

**Owner decision O-M05-4a. Implemented locally, TESTED on synthetic data, not deployed; stage 14 itself was never
run by M06.** M05 traced the 18 redundant drafts (QB-253) to one template: three recurring error types resolve to
ONE comparison (same arms, dataset and metric), and every proposal batch proposed it again.

* `src/experiments/templates.propose_batch` (used by `run_experiment.py --propose`; `propose_all` returns its drafts)
  groups the batch's proposals by `Experiment.comparison_fingerprint`: one draft per comparison, its name, source
  reference and notes listing every trigger (`proposal-dedup-v1`).
* A comparison that already exists as a NON-PROTECTED experiment, in any status, creates no draft: it is counted
  ("deduplicated: N") and logged against the existing experiment. A different dataset snapshot (a longer record,
  a later data cutoff) is a different comparison and gets a new draft.
* The lookup excludes protected experiments in the SQL (protection rule v2); the protected experiment is never loaded.
* A draft whose deterministic `experiment_id` already exists is never written again (the engine stores with
  `INSERT OR REPLACE`): it is counted as deduplicated ("experiment_id already exists"), checked by existence only. A
  draft that rule v2 itself excludes from the lookup (e.g. one naming a 20- or 60-day horizon) is therefore not
  re-created either; a comparison that matches only a protected experiment does get its own (non-protected) draft
  once. Drafts and log rows are committed separately, not in one transaction (M06 review F10).
* `experiment_proposal_log` (new, additive, owner `src/experiments/templates.py`): APPEND-ONLY, one row per created
  draft and per deduplicated comparison, written only with `--apply`. No experiment row is ever updated or deleted;
  the 18 existing drafts stay as they are.
* Tests: `tests/safety/test_m06_proposal_dedup.py`; the experiments write-allowlist test gains the log table.
  Record: [`missions/M06_release_readiness_2026_12_02/`](missions/M06_release_readiness_2026_12_02/).
