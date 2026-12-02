# M06 — Owner decisions applied, constants introduced, new owner questions

## 1. Decisions applied (M06 brief §10, all approved by the owner)

| Id | Decision | Applied as | Status |
|---|---|---|---|
| O-M05-1 | (b) read-only diagnosis of missing references | D (`diagnose_missing_canonical_refs.py`), G | DONE: 98.3 % of the missing ids are canonical ids still named by a fusion decision (by the code reading, pruned by fusion re-runs — REPORTED; `REAL_DATA_FOLLOWUP.md` §3) |
| O-M05-2 | (a) accept EXPERIMENTAL predictions after release; no promotion | release plan §2.4 | recorded |
| O-M05-3 | (b) unique indexes on a copy, then an owner-run release step | F, I, plan §3 step 10 | DONE (rehearsed on a real copy) |
| O-M05-4 | (a) de-duplicate at proposal time | C | DONE (TESTED) |
| O-M05-5 | (a) accept QB-218's in-place correction, revisions kept | register entry | recorded as accepted |
| O-M05-6 | (a) keep the rebuilt snapshots | no change | recorded |
| O-M05-7 | (a) never rehearse protected-touching stages | §3.3, H (stages 1, 2, 3, 10–13 only) | applied |
| O-M05-8 | (b) archives read-only in the rehearsal | §3.5, H | applied (`git archive d15421e -- data/archives`) |
| O-M05-9 | bootstrap the ledger as part of the release; prepared and rehearsed here; executed by the owner | E, plan §3 steps 4–9 | DONE (rehearsed 32/32); not executed |
| O-M05-10 | (c) remove the protected predictor from new scheduled models; (a) derived rows stay ordinary in reports, strict exclusion available | A; B (`exclude_derived`, default off; no report sets it) | DONE (TESTED); the loop part is partial: never deployable, but still eligible as EXPERIMENTAL in an experimental session — DEFERRED (O-M06-12) |
| O-M05-11 | (b) protection rule v2 | B | DONE (TESTED; 0 effect on the published database's reports) |
| O-M05-12 | (a) header requests are part of the download | §3.4 | applied (2 header requests) |
| Commit | a fourth local commit on the same branch | Phase 5 | see `COMMIT_RECORD.md` |
| Push | one push of `quanonic-local-m01-m03` to `origin` under §11.6 | Phase 5 | see `COMMIT_RECORD.md` |

## 2. Constants introduced or changed (owner-configurable; changing one is a versioned methodology change)

| Constant | Value | Where |
|---|---|---|
| `PROTECTED_PREDICTORS` | `("market.return_60d",)` (also `EXCLUDED_FEATURES`) | `src/safety/protected_content.py` |
| `TRAINING_FEATURE_POLICY` | `"feature-policy-v2"` | `src/modeling/dataset.py` |
| `TRAINING_POLICY_NOTE` | `"training_feature_policy=feature-policy-v2; protected predictors never used as inputs: market.return_60d"` | `src/modeling/dataset.py` |
| `REASON_PROTECTED_PREDICTOR_MODEL` | the named refusal reason | `src/modeling/selection.py` |
| `PROTECTED_CONTENT_VERSION_V1` / `_V2` / `PROTECTED_CONTENT_VERSION` | `protected-content-exclusion-v1` / `-v2` / default = v2 | `src/safety/protected_content.py` |
| `ANCHOR_LABEL_NAMES` | `("d5.abnormal_return.anchor-v2", "d20.abnormal_return.anchor-v2")`, derived from `src/impact/label_readiness.py` (`METHOD_VERSION`, `WINDOWS`) | same |
| `ANCHOR_LABEL_SUFFIX` / `ANCHOR_CALCULATION` | `".anchor-v2"` / `"anchor-v2"` | same |
| `EXPERIMENT_JSON_COLUMNS` | `dataset_json`, `protocol_json`, `baseline_params_json`, `candidate_params_json` (the last two: stricter than the brief, O-M06-10) | same |
| `JSON_HORIZON_KEY_MARKERS` | `("horizon", "window")` with values 20/60 | same |
| `PROPOSAL_DEDUP_VERSION` | `"proposal-dedup-v1"` | `src/experiments/templates.py` |
| Report versions | `data-health-v3`, `version-comparison-v3`, `model-monitoring-v2`, `duplicate-comparisons-v2`, `missing-canonical-refs-v1` | the scripts |
| `MAX_SAMPLE_IDS` | 10 | `scripts/diagnose_missing_canonical_refs.py` |
| `CANONICAL_SCHEME` / `LEGACY_SCHEME` | `^(ce\|cev)-[0-9a-f]{16}$` / `^evt-[0-9a-f]{16}([0-9a-f]{4})?$` | same |

## 3. New owner questions

| Id | Question | Context |
|---|---|---|
| O-M06-1 | Before the first run: does `main`'s `data/archives` hold the sources of the 93 events (published 2026-09-03 → 2026-10-02)? If not, the new stage 2 deletes them (and their canonical cascade) as "source missing from live and archive". Accept, or hold the release? | `ARCHIVE_REHEARSAL.md` §3; plan §2.3, step 11 stop condition |
| O-M06-2 | Bootstrap variant: A (dispatch after the merge, schedules paused) or B (local `gh` before the merge)? | plan §3 step 7 |
| O-M06-3 | The ledger can never republish an earlier digest, so a data rollback inside the ledger needs a deliberately new file. Accept that, or define a procedure? | rehearsal step 13; plan §5.2 |
| O-M06-4 | Unique indexes: before the first run (step 10, needs `gh` on the owner's machine) or later? | `UNIQUE_INDEX_REHEARSAL.md` |
| O-M06-5 | OG-4: keep the 1,173 / 428 dangling references as they are, or plan a repair? The new code records `canonical_event_identity`, so future regroupings become traceable | `REAL_DATA_FOLLOWUP.md` §3 |
| O-M06-6 | Is the protected set exactly `market.return_60d`? `market.drawdown_60d` (also 60 sessions) stays an ordinary feature | `src/features/library.py:390` |
| O-M06-7 | A merged draft keeps the FIRST trigger's hypothesis family; confirm, or give merged drafts their own family (it changes the multiple-testing family counts) | `templates._merge` |
| O-M06-8 | When only pre-`feature-policy-v2` models exist, stage 9 exits 1 and stage 10 is skipped (visible, fail closed). Accept? | plan §2.5 |
| O-M06-9 | `main` moved to `1f2525ce…` since the last fetch; the PR may conflict (generated files). Resolve in the GitHub UI, or ask for a re-basing mission (OG-6)? | plan §1 |
| O-M06-10 | Rule v2 also parses the experiments' baseline/candidate parameter JSON (stricter than the brief). Keep? | `src/safety/protected_content.py` |
| O-M06-12 | Trading loop (review F1): a protected-predictor model is never deployable, but the eligibility gate (`src/trading/eligibility.py`, not changed by M06 because item A forbids gate changes) treats non-deployable models as EXPERIMENTAL; with `allow_experimental_models` (e.g. `run_trading_loop.yml` `experimental: true`, IBKR paper, dispatch only) their signals stay eligible. Authorise a stricter gate check (block before the experimental test), or accept? | `src/trading/eligibility.py:196, 273-278`; no model is ACTIVE today |
| O-M06-13 | Model identity (review F3): post-policy models keep the feature-set id/version, fingerprint and qualified id of pre-policy models (D3 freezes identities); the policy is recorded in training notes and walk-forward versions only. Give new models a new feature-set version beside the old one (a new owner decision superseding D3 for models), or accept? | `scripts/train_models.py` specification; `src/domain/model_models.py` fingerprint |
| O-M06-11 | The pushed branch is public: the number of occurrences of the local Windows user path in published files is reported in `COMMIT_RECORD.md` (history cannot be rewritten). Information only | §11.6.5 |
