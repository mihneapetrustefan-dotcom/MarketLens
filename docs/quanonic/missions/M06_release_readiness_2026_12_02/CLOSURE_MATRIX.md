# M06 — Closure matrix

Status vocabulary: **implemented locally** (in the M06 commit; the branch is pushed only if §11.6 held — see
`COMMIT_RECORD.md`), **not merged, not deployed**. Evidence tags: VERIFIED / TESTED / REPORTED / FIXTURE /
NOT VERIFIED / OWNER DECISION.

| Item | Brief | Outcome | Evidence | Remaining |
|---|---|---|---|---|
| Pre-flight | §4 | DONE: HEAD `d15421e`, branch, other branches, stash 0, staged 0, expected status, protected metadata, 28 workflows, remote (no M06 branch on `origin`), push config unset, baseline, snapshot, mission dir | VERIFIED (`CHECKPOINT.md`) | — |
| Phase 0 | §5 | DONE: 225 modules, 6,195 tests, 2 skips; only (c) | TESTED (`REGRESSION_REPORT.md` §3) | — |
| A predictor separation | §6.A, O-M05-10c | DONE: `feature-policy-v2` in both dataset builders (SQL + name list) under an explicit flag set only by `train_models.py` (frozen research recipes unchanged); policy on new rows; scoring excludes the predictor in SQL; `predict.py` refuses legacy models. **PARTIAL in the loop:** never deployable, but still eligible as EXPERIMENTAL in an experimental session (gate unchanged) | TESTED (19 tests); S1/S2 static | DEFERRED: the loop part (O-M06-12); owner: O-M06-6, O-M06-8, O-M06-13 (identity, D3) |
| B protection rule v2 | §6.B, O-M05-11b | DONE: anchor-v2 labels (derived from `label_readiness.py`), JSON-parsed experiment definitions, `exclude_derived` (off; O-M05-10a); v1 selectable; 4 reports bumped | TESTED (17 tests + M05's 13 under v2); on real data 0 report differences (VERIFIED) | owner: O-M06-10 |
| C proposal de-dup | §6.C, O-M05-4a | DONE: one draft per comparison per batch; existing non-protected comparison → no draft, counted, logged append-only; an existing `experiment_id` is never rewritten; protected experiment never loaded; no row updated or deleted | TESTED (10 tests); S4 static; stage 14 never run | owner: O-M06-7 |
| D missing-ref diagnosis | §6.D, O-M05-1b | DONE: read-only script, 4 categories, counts + ≤ 10 ids, rows excluded by rule v2 counted only; no repair | TESTED (11 tests) | repair = OG-4 (O-M06-5); a count against protected TIME windows DEFERRED (protected table) |
| E ledger bootstrap | §7.E, O-M05-9 | DONE: first run without ledger = fail closed (blocker, no data risk); owner procedure with the existing tooling; rehearsal 32/32 on disposable repos | REPORTED (static, line evidence) + VERIFIED (rehearsal) | executed by the owner (plan §3); O-M06-2, O-M06-3; GitHub side NOT VERIFIED |
| F unique indexes | §7.F, O-M05-3b | DONE: static analysis; writers on indexed synthetic copies; owner step in the plan; no workflow | TESTED (9 tests); S6 static | owner step 10 (O-M06-4) |
| G real data | §8.1 | DONE: fresh download (= M05's asset), D + 4 reports under v2, pristine unchanged after each; repeated as G2 under the final (post-review) code: identical | VERIFIED (`REAL_DATA_FOLLOWUP.md`) | — |
| H archive rehearsal | §8.2, O-M05-8b | DONE: stages 1, 2, 3, 10–13 with/without the committed archives; the 93 deletions remain with this branch's archives; history preservation holds | VERIFIED (`ARCHIVE_REHEARSAL.md`) | CI's archives NOT VERIFIED (O-M06-1) |
| I index rehearsal | §8.3 | DONE: ready → created → exists → exists (idempotent) on a real copy | VERIFIED (`UNIQUE_INDEX_REHEARSAL.md`) | duplicate INSERT on the real copy not attempted (§3.4) |
| Cleanup (Phase 3) | §8.4 | DONE: every database copy, the archives and the disposable repos deleted; reports kept | VERIFIED (`CHECKPOINT.md`) | — |
| Phase 4 release plan | §9 | DONE: numbered owner checklist (backup, SMTP, bootstrap and its position, indexes, PR in the web UI, triggers, first run, rollback), durations, stop-and-ask conditions | REPORTED | owner decision to release |
| Docs | §13 | DONE: MODELING, EXPERIMENTS, DEPLOYMENT, OPERATIONS, TESTING, README, register entry (prefix byte-identical) | VERIFIED (REG) | — |
| Static checks | §11.1 | DONE: 29/29 on the final tree | VERIFIED (`STATIC_CHECKS.md`) | — |
| Final regression | §11.2 | DONE: `final2` (final code) 230 modules, 6,261 tests, 2 skips, only (c); no (a) | TESTED (`REGRESSION_REPORT.md` §5) | — |
| Independent review | §11.3 | DONE: 10 findings — fixed F2, F4–F10; F1 DEFERRED (O-M06-12); F3 owner question (O-M06-13) | REPORTED (`CHECKPOINT.md`) | O-M06-12, O-M06-13 |
| Post-flight, commit, push | §11.4–§11.6 | see `CHECKPOINT.md` and `COMMIT_RECORD.md` | VERIFIED | — |
| Predictive / trading value | — | **no evidence of any** (M05: no model beats its baselines; nothing in M06 measures it) | — | — |
