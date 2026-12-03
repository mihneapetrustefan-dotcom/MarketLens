# M06 — Release readiness: mission report

**Status: COMPLETE WITH GAPS** — every item A–I and Phase 4 is done; the gaps are recorded, not hidden: the
trading-loop part of A is partial (DEFERRED, O-M06-12), the model identity is unchanged by design (D3, O-M06-13), and
everything on GitHub's side is NOT VERIFIED. Everything is **implemented locally**; the branch
`quanonic-local-m01-m03` is pushed to `origin` only if the §11.6 preconditions held (`COMMIT_RECORD.md`); **not merged,
not dispatched, not deployed.** Nothing in M01–M06 is evidence of predictive or trading value.

## 1. Integrity

* HEAD and branch unchanged until the M06 commit; the six other branches unchanged; stash 0; protected metadata
  identical to pre-flight (5 items, size + mtime only); M01–M05 deliverables untouched except M05's `COMMIT_RECORD.md`,
  committed as found; the register is append-only (HEAD's 276,972 B are a byte-identical prefix, LF kept).
* Real data: two HTTPS downloads of the same asset (G and, after the review fixes, G2; SHA-256 `483b63d7…3c6e` both
  times, identical to M05's); read-only pristine copies, three working copies; **all deleted**, with the extracted
  archives and every disposable git repository; the reports kept in `_m06_realdata\20261201T231844Z\reports\`
  (outside the repository).
* Network: the asset GETs with header requests, `git ls-remote origin` (branch, `main`, ledger), and the one push
  (§8). No fetch, no `gh`, no API call, no dispatch, no package installation.
* Incidents: none against §3. Process notes (PN-1 the `*_v4_*` pattern does not cover `v4_baseline.py` /
  `first_baseline.py`, code only; PN-2 the reviewer's disclosed reads; PN-3 a mis-encoded checkpoint, repaired) are in
  `CHECKPOINT.md`.

## 2. Regression

Phase 0: 225 modules, 6,195 tests, 2 skips, only (c). Final (`final2`, after the review fixes): **230 modules,
6,261 tests, 2 skips, only (c)** (the 23 git sub-tests, the Windows launcher case); no (a); two class-(b) contract
updates (report versions; the experiments write-allowlist). `REGRESSION_REPORT.md`.

## 3. A–D (code)

| Item | What changed | Tests |
|---|---|---|
| A `feature-policy-v2` | every model trained by `train_models.py` excludes `market.return_60d` (in the SQL of both dataset builders and from the name list, so folds and the final model never see it; an explicit flag only `train_models.py` sets, so the frozen research scripts keep their recipes); policy recorded on new rows and in the walk-forward versions; scoring excludes it in SQL; `predict.py` refuses a legacy model (named reason, count, exit 1). **Loop: never deployable, but still eligible as EXPERIMENTAL in an experimental session** (the eligibility gate is unchanged — item A forbids gate changes; DEFERRED, O-M06-12). Model identity unchanged (D3, O-M06-13) | 19 |
| B rule v2 | anchor-v2 labels (derived from `label_readiness.py`), experiments whose definition JSON names protected content (case-insensitive, array horizons, bare `anchor-v2`), `label_version anchor-v2`, links; `exclude_derived` (off, O-M05-10a); v1 unchanged; the four reports bumped | 17 |
| C proposal de-dup | one draft per comparison per batch; an existing non-protected comparison creates no draft (counted, logged append-only); an existing `experiment_id` is never rewritten; the protected experiment is never loaded; no row changed | 10 |
| D diagnosis | read-only script: four categories, counts + ≤ 10 ids; rows excluded by rule v2 counted only | 11 |

## 4. E — ledger bootstrap

* **First run without the ledger: BLOCKER for a working release, no data risk** — every database workflow (24) fails
  closed at its download step (`ledger_missing`, exit 3); nothing written or published; no fallback.
* Procedure with the project's own tooling; order: pause → backup → merge → protect the ledger branch → bootstrap
  (verified SHA-256) → verify → indexes → watched first run → re-enable.
* Rehearsal on disposable local repositories: **32/32**.

## 5. F and I — unique indexes

Static: one transaction per index, duplicates re-counted inside, refuse = rollback, never deletes; no workflow runs it.
Synthetic: writers work on indexed copies; idempotent; `DROP INDEX` rollback. Real copy: `ready` (0 duplicate groups
over all rows) → `created` → `exists` → `exists`. Owner step 10.

## 6. G and H — real data

* Missing references: 1,173 / 1,173 / 428 distinct ids; **1,153 / 1,153 / 418 are canonical ids still named by a fusion
  decision** (by the code reading, ids pruned by fusion re-runs — REPORTED), 20 / 20 / 10 untraced; no legacy id, no
  alias/identity entry.
* Rule v2 changes **no** count of the four reports on the published database (G and G2).
* **The 93 deletions do NOT disappear** with this branch's archives; CI's archives on `main` differ and were not
  checked (O-M06-1).
* **History preservation holds** with and without the archives.

## 7. Static checks and independent review

Static: **29/29 PASS** on the final tree. Review (one fresh read-only subagent): 10 findings — F2, F4–F10 fixed (with
tests where code changed), F1 DEFERRED (O-M06-12), F3 an owner question (O-M06-13); `CHECKPOINT.md`.

## 8. Commit and push

`COMMIT_RECORD.md`: commit id, push outcome, remote SHA, workflows triggered by the push (none: the only `push`
trigger is `tests.yml` on `main`), the scan of `f224abc..HEAD` and the local user-path count.

## 9. Owner's next steps (`RELEASE_AND_ROLLBACK_PLAN.md` §3)

1. Confirm the pushed branch SHA. 2. Decide to release (read §2 and O-M06-1…13). 3. Check the SMTP secrets.
4. Pause `daily.yml` and `pipeline.yml`. 5. Back up the published asset (HTTPS) and record its SHA-256. 6. Open the PR
in the web UI, let `tests.yml` run, resolve conflicts, merge. 7. Protect `db-publication-ledger` with a ruleset.
8. Dispatch the bootstrap with that SHA-256 (or the local variant before the merge). 9. Verify it. 10. Optionally
apply the unique indexes as the second publication. 11. Run `pipeline.yml` once by hand and watch it. 12. Re-enable
the schedules. 13. Optional read-only follow-up.

## 10. Open questions and what remains unverified

O-M06-1…13 (`OWNER_DECISIONS_TOUCHED.md`). NOT VERIFIED: anything on GitHub runners (bootstrap, release upload, CAS
push, branch rules, schedules, concurrency), CI's archives, stages 4–9 and 14–16 on real data, the PR's mergeability
against today's `main`, a duplicate INSERT on the real copy, why the published asset was not re-uploaded for 24 h.
**No evidence of any predictive or trading value.**
