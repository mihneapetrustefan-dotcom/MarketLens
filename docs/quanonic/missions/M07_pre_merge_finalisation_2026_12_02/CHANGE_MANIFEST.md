# M07 — Change manifest

Every repository path M07 changes, with the reason. Two commits: **A** (the merge of `origin/main`; only `main`'s own
paths) and **B** (M07's work, the explicit path list below). Numstat is against merge commit A (`03ccc38`).
Line endings are each file's own (CRLF in the working tree for files at `f224abc` that were CRLF; LF for the others;
the blobs are LF in both cases): no line-ending churn.

## Merge commit A (Phase 2) — `main`'s paths, taken as `main` committed them

| # | Path | Change | Why |
|---|---|---|---|
| A-1 | `docs/index.html` | `main`'s version (1 line) | generated dashboard (`main`'s daily bot) |
| A-2 | `data/archives/articles_2025-12.jsonl.gz` | `main`'s blob | production archive (never opened by M07) |
| A-3 | `data/archives/articles_2026-01.jsonl.gz` | `main`'s blob | same |
| A-4 | `data/archives/articles_2026-09.jsonl.gz` | `main`'s blob | same |
| A-5 | `data/archives/articles_2026-10.jsonl.gz` | added (`main`'s blob) | same |

## Commit B (Phases 3–5)

| # | Path | +/− | Change | Why |
|---|---|---|---|---|
| B-1 | `src/domain/trading_loop_models.py` | +3/−0 | `EligibilityCode.MODEL_PROTECTED_PREDICTOR` | 4A (O-M06-12): the named refusal |
| B-2 | `src/trading/eligibility.py` | +39/−0 | `models_of()` (every model of a signal, review F1); `EligibilityContext.protected_predictor_models` (default empty) and `protected_predictor_check_failed` (review F3); refusal inside the model-governance step, **before** the experimental test, when ANY contribution is a refused model or the check failed | 4A |
| B-3 | `src/trading/loop.py` | +35/−4 | `_model_governance` reads the refused set FIRST and on its own (review F3), keeps `protected_predictor_model_ids` (all refused models, any label) and `protected_predictor_check_failed` (unreadable → named block, fail closed); the eligibility stage passes both to the gate; the M06 in-try read of the set moved up; one M06 comment reworded | 4A |
| B-4 | `src/modeling/dataset.py` | +18/−0 | `FEATURE_POLICY_IDENTITY_SUFFIX = "-fp2"`, `policy_identity_version()` | 4B (O-M06-13) |
| B-5 | `scripts/train_models.py` | +25/−9 | `POLICY_MODEL_IDENTITY_VERSION`, `POLICY_FEATURE_SET_VERSION`; `specification_for` and both single-split specifications use them; walk-forward versions record `model_identity_version` and `feature_set_version` (the spec is built before the run) | 4B |
| B-6 | `scripts/version_comparison_report.py` | +27/−0 | additive section `model_identity` (trained models by identity version; rule v2 + d20/d60 label exclusion in the SQL) | 4B: the report treats the two as distinct |
| B-7 | `tests/safety/test_m07_loop_protected_gate.py` | new (342 lines) | 4A hermetic tests, incl. several contributions, the fail-closed paths and whole loop cycles on the mock venue | 4A |
| B-8 | `tests/safety/test_m07_model_identity_fp2.py` | new (254 lines) | 4B hermetic tests | 4B |
| B-9 | `tests/safety/test_m04_models_signals.py` | +6/−3 | class (b): the M04 identity test expects the `-fp2` identity for new models; it still checks the unchanged pre-policy map and that legacy ≠ point-in-time identities | 4B |
| B-10 | `docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` | rewritten (+88/−80) | §11.7 and 4C: integrated `main`, H2 answer and stop condition, decisions O-M06-2…13, cadence, proven / not proven | brief §11.7, §9.C |
| B-11 | `docs/quanonic/MODELING_AND_EVALUATION.md` | +31/−0 (append) | §11: "D3 superseded for model identities only, owner decision O-M06-13" | 4B |
| B-12 | `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` | +26/−0 (append) | §14: the gate refusal | 4A |
| B-13 | `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | +18/−0 (append) | §13: M07 tests, search exclusions (PN-1), regression | brief §13 |
| B-14 | `docs/TECHNICAL_DEBT_REGISTER.md` | +35/−0 (append) | the M07 entry (prefix byte-identical) | brief §13 |
| B-15 | `docs/quanonic/missions/M06_release_readiness_2026_12_02/COMMIT_RECORD.md` | +93/−0 | committed **as found** (the owner push sections; baseline SHA-256 `b97c9c9a…`) | brief §3.13 |
| B-16 | `docs/quanonic/missions/M07_pre_merge_finalisation_2026_12_02/*` | new | the M07 deliverables | brief §13 |

**Not changed (checked):** no workflow, no order/sizing/risk/broker/IBKR/portfolio/paper/execution/capture file, no
schema file, no M01–M06 deliverable other than B-15, no `data/` path (besides commit A's archives), nothing under
`research/`. The M06 test `test_m06_feature_policy.py` still says in a comment that the loop part is DEFERRED
(O-M06-12); the test itself still passes and is left unchanged (superseded by B-7).
