# Mission M05 — First contact with real data (read-only), shadow rehearsal, release preparation, action and model-selection pinning

**Date:** 2026-12-01. **Branch:** `quanonic-local-m01-m03` (base HEAD `50e0517`). **Status:** see `COMMIT_RECORD.md`;
everything is implemented locally, committed only locally, **not deployed**. Nothing here is evidence of predictive
or trading value.

## 1. What was done

| Phase | Result | Record |
|---|---|---|
| Pre-flight | HEAD, branches, stash/staged, status, workflows (28/28) and protected metadata identical to M04's post-commit state; baseline and snapshot taken | `CHECKPOINT.md` |
| 0 Regression baseline | 222 modules, 6,163 tests, 2 skips; only class (c) (23 git sub-tests, Windows launcher case) | `REGRESSION_REPORT.md` §3 |
| §7 prerequisite | the four reports checked statically: `data_health_report.py` counted D20 rows; two reports had gaps → `src/safety/protected_content.py` (SQL exclusion of the protected study) + 13 tests | `CHANGE_MANIFEST.md` #1–#7 |
| 1 Real-data copy | legacy asset `db-latest/marketlens.db` (the deployed mechanism; the TD-35 ledger is not bootstrapped), 319,500,288 B, SHA-256 `483b63d7…3c6e`, downloaded by HTTPS GET 2026-12-01T11:55:41Z; length = `Content-Length`, ETag unchanged across the transfer, SQLite header; registered read-only as `published_copy.db` (guard: not protected) | `REAL_DATA_DIAGNOSTICS.md` §1 |
| 2 P4 diagnostics | four reports, exit 0, pristine byte-identical after each; re-run after the review with identical numbers | `REAL_DATA_DIAGNOSTICS.md` §2–§7 |
| 3 P5 shadow | `f224abc` vs `50e0517` on two copies; stages 1, 2, 3, 10–13 (and 7–9 in error, I-2) exit 0 on both sides; 92 tables compared; no unexplained difference | `SHADOW_COMPARISON.md` |
| 4 P7 | 56 `uses:` pinned to SHAs (3 actions); triggers/concurrency unchanged | `CLOSURE_MATRIX.md` |
| 4 P8 | loop + promotion CLI select only `d5.abnormal_return` / `v1`; fail closed | `CLOSURE_MATRIX.md` |
| 4 P6 | `docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` (a plan only) | — |
| 5 | static checks, final regression, independent review, post-flight, local commit | `STATIC_CHECKS.md`, `REGRESSION_REPORT.md`, `COMMIT_RECORD.md` |

## 2. Headline numbers (counts only; the protected D20 study excluded in SQL)

* **Data health:** 1,173 of 1,358 observations/event studies and 428 of 592 signals reference a missing canonical
  event; 226/226 events lack `ingestion_time`; both unique keys ready (0 duplicates); 0 pending outcomes; 26 open
  review cases; the M02–M04 tables are absent (not deployed).
* **Versions:** no opt-in version is stored on the published database; memory-v3 would reclassify 964 of 25,067
  outcomes.
* **Model monitoring:** the 5 monitored d5 models have 0 non-abstention predictions after training: all flagged
  below `MIN_EFFECTIVE_SAMPLE`.
* **QB-253:** 18 redundant never-run drafts = 10 proposal batches × one template proposing the same comparison per
  recurring error type.
* **Shadow:** the M03 history guarantees hold on real data (old code overwrites 25,067 experience timestamps and 133
  event/link/decision timestamps; new code none). QB-218 changes 17,574 stored v1 feature values in place (prior
  values kept). The new training stage fits a walk-forward model where the old one abstains. No signal was created
  on either side (all duplicates).

## 3. Incidents (self-reported, `CHECKPOINT.md`)

I-1 one search from the repository root (two named files matched); **I-2 stages 7–9, which compute or use
`market.return_60d`, were rehearsed before that was noticed** (one coverage line displayed in the session, logs
redacted, nothing in the repository); I-3 two header requests around the download; I-4 the reviewer's three minor
slips. No protected file was opened; protected metadata is unchanged.

## 4. Independent review

One read-only subagent (Section 3 verbatim). 10 findings, no Section 3 violation in the code. Fixed: F2 and F3
(exclusion gaps in M05's own rule, 2 tests), F8 (empty pin, 2 tests), F1, F4, F5, F6, F7 (documents). Owner
questions: F9 → O-M05-11, F10 → O-M05-12. Reports and comparison re-run with the corrected rule: identical.

## 5. Owner questions

O-M05-1 … O-M05-12 in `OWNER_DECISIONS_TOUCHED.md` §3 (missing canonical events; first-release predictions; unique
indexes; QB-253 remedy; QB-218 in-place change; snapshot tables / D5; rehearsal of protected-touching stages;
archives in rehearsals; ledger bootstrap; model-derived rows; anchor-v2 d5 labels; header requests).

## 6. Limits — what remains unverified

GitHub runners, `gh`, `GITHUB_TOKEN`, the CAS push, publication, the ledger bootstrap, schedules, concurrency, alerts,
the network stages, stages 5, 6, 14, 15, 16 and the gated 6b/8b/11b, the archive-aware paths, signal creation and
provenance on real data, whether the published database holds d20/d60 models (NOT VERIFIED), and any trading
performance. The pristine asset's integrity is verified to the deployed CI's level (complete download) plus length,
ETag and header, not by a ledger digest.
