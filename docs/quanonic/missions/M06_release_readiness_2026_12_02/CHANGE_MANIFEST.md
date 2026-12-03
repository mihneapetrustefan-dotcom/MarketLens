# M06 — Change manifest

Every file M06 changed or created, with the reason. Status of all: **implemented locally** (committed in the M06
commit; the branch is pushed only if the §11.6 preconditions held — `COMMIT_RECORD.md`); **not merged, not deployed**.
Line counts are `git diff --numstat` against HEAD `d15421e` after the review fixes (line endings kept in each file's
original working-tree form: files present at `f224abc` are CRLF, files created by M03–M05 are LF, as proven by the M05
post-flight hashes).

## Code

| # | File | +/− | Item | Change |
|---|---|---|---|---|
| 1 | `src/safety/protected_content.py` | +199 / −21 | A, B | `PROTECTED_PREDICTORS` (one definition); rule v2 (anchor-v2 labels, experiment definition JSON parsed with `json_tree` — case-insensitive, array horizons via the container path, a bare `anchor-v2` (review F5) — `label_version`, experiment links, `exclude_derived`); v1 selectable and unchanged; invalid options refused |
| 2 | `src/modeling/dataset.py` | +43 / −3 | A | `TRAINING_FEATURE_POLICY`, `TRAINING_POLICY_NOTE`, `protected_predictors_in`; `load_rows(..., exclude_protected_predictors=False)`: with the flag, the protected predictors are excluded in its SQL and from the name list and the policy is recorded; without it (the frozen research callers) nothing changes (review F2) |
| 3 | `scripts/train_models.py` | +23 / −6 | A | `load_dataset(..., exclude_protected_predictors=False)` likewise; `main()` passes the flag on both paths (walk-forward and single split); policy note on every new model; policy in the walk-forward `versions`; printed |
| 4 | `src/modeling/selection.py` | +45 / −0 | A | `REASON_PROTECTED_PREDICTOR_MODEL`, `ProtectedPredictorModel(NoUsableModel)`, `protected_predictors_in`, `protected_predictor_models` (reads feature NAMES only; an unreadable list counts as protected) |
| 5 | `src/modeling/inference.py` | +14 / −5 | A | `load_model` refuses a model whose stored feature list holds a protected predictor; `build_matrix` excludes the protected predictors in its SQL (review F6) |
| 6 | `scripts/predict.py` | +12 / −1 | A | "REFUSED - PROTECTED PREDICTOR", count, reason, exit 1, connection closed |
| 7 | `src/trading/loop.py` | +16 / −2 | A | `_model_governance`: such a model is never DEPLOYABLE (statuses untouched); refusals named; the eligibility stage shows the count (display only). **Not a refusal in experimental sessions:** the unchanged eligibility gate still admits non-deployable models' signals as EXPERIMENTAL when a session allows them (review F1; DEFERRED, O-M06-12). No order, broker, risk, sizing or gate code touched |
| 8 | `scripts/data_health_report.py` | +4 / −1 | B | `data-health-v3` (rule v2 = the default of `exclusion_predicate`) |
| 9 | `scripts/version_comparison_report.py` | +3 / −1 | B | `version-comparison-v3` |
| 10 | `scripts/model_monitoring_report.py` | +20 / −8 | B | `model-monitoring-v2`: rule v2 ANDed into every SQL read, on top of its own v1 exclusions; records the rule |
| 11 | `scripts/audit_duplicate_comparisons.py` | +17 / −2 | B | `duplicate-comparisons-v2`: M05 filter AND rule v2; version and rule in the output |
| 12 | `src/experiments/templates.py` | +133 / −1 | C | `ProposalBatch`, `existing_comparisons` (rule v2 in SQL), `_merge`, `propose_batch` (also never re-creates an existing `experiment_id`: existence check only, review F10), `record_proposal_batch` (INSERT only), `propose_all` delegates; the old body kept as `_propose_candidates` |
| 13 | `scripts/run_experiment.py` | +11 / −2 | C | `--propose` uses the batch; prints new / merged / deduplicated; appends the log with `--apply` |
| 14 | `src/data_access/experiment_schema.py` | +18 / −0 | C | `experiment_proposal_log` (CREATE TABLE IF NOT EXISTS, additive) |
| 15 | `src/data_access/table_owners.py` | +1 / −0 | C | owner of `experiment_proposal_log` = `src/experiments/templates.py` |
| 16 | `scripts/diagnose_missing_canonical_refs.py` | new, 250 lines | D | read-only diagnosis (M02 guard, `mode=ro`, `query_only`, rule v2); rows the rule excludes are only counted (`excluded_by_protection_rule_rows`, review F9) |

## Tests

| # | File | +/− | Change |
|---|---|---|---|
| 17 | `tests/safety/test_m06_feature_policy.py` | new, 359 lines | A (19 tests, incl. the PIT label path, the frozen research recipes, the flag in `train_models.main`, scoring's SQL) |
| 18 | `tests/safety/test_m06_protection_v2.py` | new, 278 lines | B (17 tests; fixture with array horizons, a bare `anchor-v2`, upper case) |
| 19 | `tests/safety/test_m06_proposal_dedup.py` | new, 224 lines | C (10 tests, incl. an existing id never rewritten) |
| 20 | `tests/safety/test_m06_missing_refs.py` | new, 234 lines | D (11 tests) |
| 21 | `tests/safety/test_m06_unique_indexes.py` | new, 172 lines | F (9 tests) |
| 22 | `tests/safety/test_m05_protected_content.py` | +2 / −2 | class (b): the two report-version assertions → v3 |
| 23 | `tests/experiments/test_engine_and_safety.py` | +2 / −1 | class (b): `WRITABLE` gains `experiment_proposal_log` |

## Documentation

| # | File | +/− | Change |
|---|---|---|---|
| 24 | `docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` | +134 / −104 | rewritten (Phase 4); review F4/F7 applied (ledger-branch protection before the bootstrap, step references, variant B wording, cwd); the M05 version stays in `d15421e` |
| 25 | `docs/quanonic/MODELING_AND_EVALUATION.md` | +34 / −0 | §10 (A; the flag, the loop limit, identity unchanged) |
| 26 | `docs/quanonic/EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md` | +24 / −0 | §9 (C) |
| 27 | `docs/quanonic/DEPLOYMENT_AND_RELEASE_GOVERNANCE.md` | +17 / −0 | §12 (E, F) |
| 28 | `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | +17 / −0 | R17 (D, E, F) |
| 29 | `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | +10 / −0 | §12 |
| 30 | `docs/quanonic/README.md` | +9 / −0 | "Mission M06" section |
| 31 | `docs/TECHNICAL_DEBT_REGISTER.md` | +37 / −0 | one dated entry; HEAD's blob (276,972 B) is a byte-identical prefix; LF kept |
| 32 | `docs/quanonic/missions/M05_…/COMMIT_RECORD.md` | +12 / −0 | M05's post-commit result append, **committed as found** (SHA-256 `5079c8b0…` = baseline) |
| 33 | `docs/quanonic/missions/M06_release_readiness_2026_12_02/` | new | the 14 deliverables (`postflight_hashes.txt` written at the post-flight) |

## Workflows

**None changed.** No `on:` trigger, schedule, concurrency group or pinned `uses:` SHA was touched; neither A nor F
required a workflow edit (A acts inside the training/prediction code; F is an owner step that no workflow runs).

## Not changed on purpose

`src/trading/eligibility.py` (item A forbids gate changes: review F1 is DEFERRED, O-M06-12); the model specification
and fingerprint (D3: review F3 is owner question O-M06-13); the frozen research scripts (`research_f6b/f6c/f6d`,
`research_model_quality`, `research_multi_horizon`, `run_pit_baseline`), which keep their recipes because the
exclusion is an explicit flag (review F2).

## Never staged

The 3 `docs/QUANT_MODELS_V4_*` files and `docs/recovery/` (protected, untracked), anything under `data/` or
`research/`, `.env*`, `.venv/`, any database, `*.jsonl`, logs, anything from `_m06_realdata` or `_m06_verify`.
