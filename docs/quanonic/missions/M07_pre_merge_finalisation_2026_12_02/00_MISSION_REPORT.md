# M07 — Pre-merge finalisation: mission report

**Status: see §11** (written last). Everything is **implemented locally** on `quanonic-local-m01-m03`: merge commit A
(`03ccc38`, `main` integrated) and work commit B; the branch is pushed to `origin` only if the §11.6 preconditions
held (`COMMIT_RECORD.md`); **not merged into `main`, not dispatched, not deployed.** Nothing in M01–M07 is evidence
of predictive or trading value.

## 1. Integrity

* Pre-flight = M06 post-commit state (HEAD `d14de76`, `origin` branch `d14de76`, six other branches, stash 0, the
  expected status, noreply identity). Protected metadata (5 items, size + mtime) identical before and after.
* Network: header requests + one HTTPS GET of the published asset; `git ls-remote origin`; **one** `git fetch origin
  main`; the one push (§10 of this report). No `gh`, API call, dispatch, PR, package installation or vendor contact.
* Searches: one slip (I-1, `CHECKPOINT.md`): a `grep -r` over `src/` and `scripts/` without the file exclusions (no
  excluded content printed); two other unsafe globs were blocked by the tool before running. All later searches went
  through the tested wrapper.
* Real data: one download (`3536544d…`), read-only pristine copy, two working copies; **all deleted**, with the
  extracted archives; reports kept in `_m07_realdata\20261202T125410Z\reports\` (outside the repository).

## 2. Regression

Phase 0: 230 modules, 6,261 tests, 2 skips, only (c) (= M06 final). Merged tree (before commit A): identical. Final (after the review fixes):
**232 modules, 6,295 tests, 2 skips, only (c)**; no (a); one class-(b) update. `REGRESSION_REPORT.md`.

## 3. `main` since the merge base `f224abc`

100 commits (99 bot: 91 daily, 8 pipeline; 1 owner PR merge of `f224abc`), 2026-11-01 → 2026-12-02. Net paths: (a)
`docs/index.html`; (b) 4 archives (new `articles_2026-10`, a 22-fold larger `articles_2026-09`); (c) workflows 0; (d)
code 0; (e) docs 0; (f) protected 0. Schedules identical to this branch's; production runs land 5–15 h after their
crons and some are missing (cause NOT VERIFIED). `MAIN_INTEGRATION_ANALYSIS.md`.

## 4. Merge (commit A)

0 conflicts; `main`'s 5 paths taken, everything else this branch's; nothing to port, nothing deferred, no guard
touched; triggers/schedules/concurrency equal `main`'s for all 26 shared workflows (one retired workflow's
dispatch-input text differs: O-M07-1). Commit A **`03ccc383a8b5f8db7a9e2b9453a4ec1082849772`**.
`MERGE_RESOLUTION.md`.

## 5. G — production since M06

Asset re-uploaded 2026-12-02 11:40:59 GMT (`3536544d…`, 319,688,704 B). Only the article tables moved (canonical
67,967 → 68,139; legacy 10,730 → 10,694); missing references and model monitoring identical; no `pipeline.yml` run
since 2026-11-29. `REAL_DATA_FOLLOWUP.md`.

## 6. H2 — O-M06-1

**With `main`'s archives the first stage-2 run deletes 0 events** (the 95 candidates are kept: source archived);
without archives it deletes 95 (sources 2026-09-03 → 2026-10-02; M06's 93 among them). History preservation holds
both ways. `ARCHIVE_REHEARSAL_MAIN.md`.

## 7. Code

| Item | What changed | Tests |
|---|---|---|
| 4A (O-M06-12) | the eligibility gate refuses a signal ANY of whose model contributions is a protected-predictor model, in every session type, inside the governance step and before the experimental test, with the counted code `model_protected_predictor`; the loop reads the refused set first and on its own (any label) and fails closed if it cannot (cycle blocked, every model-carrying signal refused); no other gate condition, policy field, order, sizing or broker code | `test_m07_loop_protected_gate.py` (incl. whole loop cycles on the mock venue); all existing eligibility tests unchanged |
| 4B (O-M06-13) | new models carry `-fp2` (`ridge_abnormal_return:v1-fp2`, feature-set `v1-fp2`) on both training paths; walk-forward versions record it; old identities untouched; version-comparison section `model_identity` | `test_m07_model_identity_fp2.py`; 1 class-(b) update |
| 4C | O-M06-2…11 recorded (plan, `OWNER_DECISIONS_TOUCHED.md`) | — |

## 8. Static checks and review

See `STATIC_CHECKS.md` and the review row of `CHECKPOINT.md`.

## 9–11. Commit B, push, owner steps, open questions

See `COMMIT_RECORD.md`, `RELEASE_AND_ROLLBACK_PLAN.md` §3 and `OWNER_DECISIONS_TOUCHED.md` §3 (O-M07-1…4).
