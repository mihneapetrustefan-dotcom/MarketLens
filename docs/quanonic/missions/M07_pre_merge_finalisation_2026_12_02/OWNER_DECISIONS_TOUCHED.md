# M07 — Owner decisions applied, constants introduced, new owner questions

## 1. Decisions applied (M07 brief §10, all approved by the owner: "da la toate")

| Id | Decision | Applied as | Status |
|---|---|---|---|
| Scope | Phases 1–5 as written | this mission | DONE (see `00_MISSION_REPORT.md`) |
| Fetch | one read-only `git fetch origin main` | Phase 1 | DONE once (`origin/main` = `cc5bbcf`; no tag auto-followed) |
| Merge | a local merge of `origin/main`, resolved under §7.2, as merge commit A | Phase 2 | DONE: 0 conflicts, commit A `03ccc38` |
| O-M06-1 | answered by H2 | `ARCHIVE_REHEARSAL_MAIN.md` | **ANSWERED: with `main`'s archives the first stage-2 run deletes 0 events** (95 kept; 95 deleted without archives) |
| O-M06-2 | bootstrap variant A (Actions dispatch after the merge) | release plan §2.2, step 8 | recorded |
| O-M06-3 | accept that the ledger never republishes an old digest | release plan §5.2 item 4 | recorded |
| O-M06-4 | unique indexes later, after a few successful runs | release plan §2.6, step 10 "deferred by owner" | recorded |
| O-M06-5 | keep the dangling references as they are | release plan §2.7, OG-4 | recorded |
| O-M06-6 | the protected set is exactly `market.return_60d` | `PROTECTED_PREDICTORS` unchanged | recorded (no change) |
| O-M06-7 | a merged draft keeps the first trigger's family | `src/experiments/templates._merge` unchanged | recorded (no change) |
| O-M06-8 | accept that stage 9 exits 1 when only legacy models exist | release plan §2.5, §4 item 6 | recorded |
| O-M06-9 | (answered by the merge) | `MAIN_INTEGRATION_ANALYSIS.md` §3 | the PR should be conflict-free while `main` moves only by its bots' paths |
| O-M06-10 | keep the stricter v2 JSON parsing | `src/safety/protected_content.py` unchanged | recorded (no change) |
| O-M06-11 | the owner has acknowledged the user-path occurrences | release plan §2.7 | recorded; M07 adds none (`COMMIT_RECORD.md`) |
| O-M06-12 | close the trading-loop gap (4A) | `src/trading/eligibility.py`, `src/trading/loop.py`, `src/domain/trading_loop_models.py` | DONE (TESTED) |
| O-M06-13 | a new model identity version for policy-v2 models (4B); **supersedes D3 for model identities only** | `src/modeling/dataset.py`, `scripts/train_models.py`, `scripts/version_comparison_report.py` | DONE (TESTED) |
| PN-1 | the extended search exclusions (§3.2) | `sgrep.sh`, the regression runner's scan, the static checker | DONE (tested on a dummy directory; one slip recorded in `CHECKPOINT.md`, I-1) |
| Commits | merge commit A and work commit B on this branch | Phases 2, 5 | see `COMMIT_RECORD.md` |
| Push | one fast-forward push of the branch (§11.6) | Phase 5 | see `COMMIT_RECORD.md` |

## 2. Constants and names introduced (owner-configurable; changing one is a versioned methodology change)

| Name | Value | Where |
|---|---|---|
| `EligibilityCode.MODEL_PROTECTED_PREDICTOR` | `"model_protected_predictor"` (the named, counted refusal) | `src/domain/trading_loop_models.py` |
| `EligibilityContext.protected_predictor_models` | set of trained model ids (default empty) | `src/trading/eligibility.py` |
| `EligibilityContext.protected_predictor_check_failed` | `False`; `True` when the check could not be read: every signal carrying a model is refused (fail closed) | `src/trading/eligibility.py` |
| `models_of(signal)` | every trained model id of a signal's contributions (abstaining included); the refusal uses it, not the heaviest-contribution `model_of` | `src/trading/eligibility.py` |
| `TradingLoop.protected_predictor_model_ids` / `protected_predictor_check_failed` | every trained model whose stored feature list holds a protected predictor or cannot be read (any label); read FIRST in `_model_governance`, on its own; unreadable → the flag, a named block, no refused ids needed | `src/trading/loop.py` (`_model_governance`) |
| `FEATURE_POLICY_IDENTITY_SUFFIX` / `policy_identity_version()` | `"-fp2"` / appends it (idempotent; refuses an empty version) | `src/modeling/dataset.py` |
| `POLICY_MODEL_IDENTITY_VERSION` | `{"v1": "v1-fp2", "pit-session-v1": "pit-v1-fp2"}` | `scripts/train_models.py` |
| `POLICY_FEATURE_SET_VERSION` | `"v1-fp2"` | `scripts/train_models.py` |
| `MODEL_IDENTITY_VERSION` | unchanged `{"v1": "v1", "pit-session-v1": "pit-v1"}` — now the frozen record of the pre-policy identities | `scripts/train_models.py` |
| Walk-forward versions | + `model_identity_version`, `feature_set_version` | `scripts/train_models.py` |
| Version-comparison section | `model_identity` (additive; report version `version-comparison-v3` unchanged) | `scripts/version_comparison_report.py` |

Unchanged on purpose: `EligibilityPolicy` and its version `elig-v1` (no threshold or policy field changed; the
refusal is part of the model-governance check), `LOOP_METHOD_VERSION`, every report version.

## 3. New owner questions

| Id | Question | Context |
|---|---|---|
| O-M07-1 | `migrate_db_to_release.yml`: the branch's retired dispatch input (description "Retired…", `required: false`) differs from `main`'s ("MIGRATE", required). Triggers, schedule and concurrency are equal. Keep the branch's text (M07's reading), or restore `main`'s two input lines? | `MERGE_RESOLUTION.md` §2 |
| O-M07-2 | `main`'s bots keep rewriting `data/archives/` (the 2026-09 file grew 22-fold since `f224abc`). H2 is valid for `cc5bbcf`'s archives; accept the step-11 stop condition as the release-day check, or ask for a re-run of H2 just before the release? | `ARCHIVE_REHEARSAL_MAIN.md` §5 |
| O-M07-3 | The loop gate's refusal did not bump `EligibilityPolicy.version` (`elig-v1`) or `LOOP_METHOD_VERSION`: the new code is distinguishable on every eligibility row, and no existing row is reinterpreted. Accept, or version the gate (a new policy version beside `elig-v1`)? The independent review (F4) favours a new version under the CLAUDE.md rule "a change of meaning is a new version"; M07 left it to the owner because the brief says no other gate condition changes | `src/trading/eligibility.py` |
| O-M07-4 | The version-comparison report gained an additive section without a report-version bump (no existing field changed). Accept, or bump to `version-comparison-v4`? | `scripts/version_comparison_report.py` |
