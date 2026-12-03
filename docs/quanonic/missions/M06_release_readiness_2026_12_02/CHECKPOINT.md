# M06 — Release readiness: checkpoint log

Mission directory: `docs/quanonic/missions/M06_release_readiness_2026_12_02/`.
Resume rule (brief §12): a resumed session reads this file, `CHANGE_MANIFEST.md` and the current diff first; it
re-checks the pristine copy's SHA-256 against the value recorded below before any real-data step (re-download if it
differs); before the commit or the push it runs `git log -1`, `git status` and
`git ls-remote origin refs/heads/quanonic-local-m01-m03`, and never repeats a completed commit or push.

## Pre-flight (2026-12-02, 22:51 UTC on 2026-12-01)

| Check | Value | Same as M05 post-commit? |
|---|---|---|
| HEAD | `d15421eadc6ebf9b93e184c79ee71ff17fdabf3b` | yes |
| Current branch | `quanonic-local-m01-m03` (no upstream) | yes |
| Other branches | `backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7 | yes |
| Stash / staged | 0 / 0 | yes |
| `git status --porcelain -uall` | ` M` M05 `COMMIT_RECORD.md` (post-commit result append); `??` the 3 `docs/QUANT_MODELS_V4_*` and the 2 `docs/recovery/*.json` | yes (as expected by the brief) |
| Workflows | 28 | yes |
| Free space on C: | 885,341,024,256 B (needs ≥ 6.4 GB) | — |

**Remote (read-only).** `git remote -v`: `origin` = `https://github.com/<owner>/MarketLens.git` (the owner's own repository; the account name is not repeated here, as in M05)
(fetch and push; no credentials in the URL). `git ls-remote origin refs/heads/quanonic-local-m01-m03`: **empty**
(exit 0): the ref does not exist on the remote. `push.followTags`, `push.default`, `remote.origin.push`: all unset.

Protected metadata (size, mtime via `Get-Item`; content never read): `data/marketlens.db` 195,997,696 B
2026-09-11T08:21:56Z; `data/marketlens_corpus_v2.db` 205,807,616 B 2026-10-04T16:55:40Z;
`research/protected_tests/ledger.jsonl` 633 B 2026-09-14T09:08:36Z; `docs/recovery/` 1,124,132 B
(2026-11-09T18:16:38Z) and 5,307 B (2026-11-10T10:51:40Z). Identical to M05 pre-flight and post-flight.

**Baseline.** [`baseline_hashes.txt`](baseline_hashes.txt): the one non-protected modified file (M05
`COMMIT_RECORD.md`, 3,356 B, SHA-256 `5079c8b0…`). Every other file's baseline is its HEAD blob (`d15421e`).

**Preservation.** `..\_snapshots\pre_M06_2026_12_02\` holds only the modified `COMMIT_RECORD.md` under `files/` with
`MANIFEST.sha256` (1/1). Older snapshots untouched.

## Progress

| Step | Status | Notes |
|---|---|---|
| Pre-flight + baseline + preservation + mission dir | DONE | above |
| Phase 0 regression baseline | DONE | run `phase0` (copy `20261201T225416Z`, 769 files, working tree = HEAD `d15421e`; pre-run problems `[]` after the runner's completeness check caught its own module-path slip for `tests/execution/ibkr/` in a first attempt that aborted before running anything): **225 modules, 6,195 tests, 2 skips** = M05 `final2`. Failures only (c): 23 git sub-tests of `test_schedules_and_concurrency_groups_are_unchanged`, `test_second_supervisor_is_refused` (launcher). No (a), no (b); no pandas Application Control error |
| A code (feature-policy-v2) | DONE | manifest #1–#7 (#1 shared with B); targeted run `m06a2` (new module, 15 tests) OK |
| B code (protection rule v2) | DONE | manifest #1, #8–#11; targeted runs `m06b` (5 safety modules, 103 tests: one expectation in the new test corrected — the audit groups by snapshot fields only) and `m06b2` (17 tests) OK |
| C code (proposal de-duplication) | DONE | manifest #12–#15; runs `m06c` (experiments, data_access, autoresearch, new module, table owners: 376 tests; one (b): the experiments write-allowlist test gains `experiment_proposal_log`) and `m06c2` (experiments 83) OK |
| D code (missing-reference diagnosis) | DONE | manifest #16, #20; run `m06d` (11 tests) OK |
| E static (first run without the ledger) | DONE | BLOCKER for a working release, no data risk: every database workflow's first step `db_publication.py download` fails closed (`ledger_missing`, exit 3), nothing written or published, no fallback (`LEDGER_BOOTSTRAP_REHEARSAL.md` §1). `git ls-remote origin`: `db-publication-ledger` absent; remote `main` = `1f2525ce…` (the stale local `origin/main` is `85489e3`; not fetched — forbidden) |
| E rehearsal | DONE | workspace `_m06_realdata\20261201T231844Z\`; code copy `code_new` = `git archive d15421e` + 22 overlaid M06 files (hashes in `code_new.overlay.json`); disposable bare origin + clone + `--store dir:` under `ledger_rehearsal\`; **32/32 steps pass** (run 3). Runs 1–2 discarded: the driver's own altered-ledger commit had a `\r` in its tree entry name (Windows text-mode stdin), so the broken-chain step was refused for the wrong reason (`ledger_missing`); fixed with binary stdin + a tree-content check; logs kept as `*_DISCARDED_log.json` |
| F static + synthetic | DONE | `migrate_unique_indexes.py --apply`: one `BEGIN IMMEDIATE` transaction per index, marker columns added (additive), duplicates re-counted INSIDE the transaction, refuse = rollback (nothing created or deleted), exit 3 on refusal; plan mode read-only. New module `test_m06_unique_indexes.py` (run `m06f2`, 9 tests) OK: writers on indexed synthetic copies, idempotence, DROP INDEX rollback, no workflow applies it |
| Phase 3 download + pristine | DONE | HTTPS GET (`curl.exe -sS -L --fail --proto =https`, no token) of `db-latest/marketlens.db`, 2026-12-01T23:23:46Z → 23:24:08Z, status 200, 319,500,288 B; header requests before/after: `ETag "0x8DF4F91AE56E3A4"`, `Last-Modified Tue, 01 Dec 2026 09:58:42 GMT`, `Content-Length 319500288` (unchanged, and identical to M05's); SQLite header OK; **SHA-256 `483b63d79fc8d79f627925e22679f95ad665179772b5ae14768c3f0c14c83c6e`** (= M05's: the published asset has not changed since M05); moved to `pristine\published_copy.db`, read-only attribute; guard `protected_category` → `None` (code copy, path string only) |
| G (diagnosis + four reports, rule v2) | DONE | 5 runs from `code_new` on the pristine copy (read-only), all exit 0, pristine SHA-256 + mtime unchanged after each; outputs in `reports\G\`. Missing refs: 1,173 / 1,173 / 428 distinct ids (observation / event study / signal), **1,153 / 1,153 / 418 = (b) canonical id still named by a `fusion_decisions` row**, 20 / 20 / 10 = (d) canonical scheme, no trace; 0 (a), 0 (c) (alias/identity tables empty); 0 rows excluded by the protection rule. Rule v2 vs M05 (v1) report outputs: **0 differing leaves** in all four reports (only version/timestamp/rule labels) |
| H (archive-aware shadow) | DONE | archives = `git archive d15421e -- data/archives` (35 `articles_YYYY-MM.jsonl.gz`, 24.5 MB, all under `data/archives/`, no database, no protected-pattern name; read only by stage 2); copies `H\A\shadow_A.db` (archives) and `H\B\shadow_B.db` (empty archive dir), SHA = pristine; stages 1, 2, 3, 10, 11, 12, 13 only, 14/14 exit 0, network black-holed, no `data/` in the code copy; `compare_h.py` (rule v2 via the code copy's rule module): **the same 93 events are deleted with and without the archives** (stage-2 log A: 35/35 files, 54,497 archived articles read; the 93 sources were published 2026-09-03 → 2026-10-02; this branch's archives end at `articles_2026-09` and that blob differs from the last-fetched `main`); history preservation = M05 §4 new-code column; A vs B differ only in run-time clocks/ids |
| I (unique-index rehearsal) | DONE | third copy `I\index_copy.db` (SHA = pristine); `migrate_unique_indexes.py` from `code_new`: plan → both `ready` (0 duplicate groups over ALL rows) → `--apply` → both `created` (exit 0) → plan → both `exists` → `--apply` again → both `exists` (exit 0, idempotent); `data_health_report.py` on the indexed copy: both `exists`, 0 errors. A duplicate INSERT was NOT attempted on the real copy (§3.4: no ad-hoc SQL); refusal TESTED on synthetic copies (`test_m06_unique_indexes.py`, M03 `TestUniqueIndexes`) |
| Phase 3 cleanup | DONE | deleted: `pristine\published_copy.db` (319,500,288 B), `H\A\shadow_A.db` (323,207,168 B), `H\B\shadow_B.db` (323,207,168 B), `I\index_copy.db` (319,778,816 B), the extracted archives (`H\A\archives_root`), the empty archive dir and every disposable ledger repository + synthetic asset (`ledger_rehearsal\`); 0 `*.db*`, `*.sqlite*` or `*.jsonl.gz` remain under `_m06_realdata`; reports kept (38 files); `code_new` kept until post-flight |
| Line endings | DONE | every edited file restored to its original working-tree form (files at `f224abc`: CRLF; M03–M05-created: LF, proven by the M05 post-flight hashes); `git diff --numstat` identical before/after |
| Phase 4 release plan + docs | DONE | `RELEASE_AND_ROLLBACK_PLAN.md` rewritten (numbered owner checklist, 13 steps); appends to MODELING (§10), EXPERIMENTS (§9), DEPLOYMENT (§12), OPERATIONS (R17), TESTING (§12), README; register +34/−0 (HEAD blob 276,972 B = byte-identical prefix, LF) |
| Phase 5 static checks | DONE | 29/29 PASS (`STATIC_CHECKS.md`); first run: 3 FAIL resolved — N3 (an M06 comment contained "gate": reworded), N4b/S8 (every match classified: asset SHA-256, synthetic rehearsal messages, code-emitted strings/identifiers; 0 unexplained). The `origin` URL in this file now reads `<owner>` |
| Phase 5 final regression | DONE | `final` (before the review, copy `20261201T234320Z`): 230 modules, 6,256 tests; **`final2` (final code, copy `20261202T102432Z`): 230 modules, 6,261 tests, 2 skips**; only (c) in both (the 23 git sub-tests, the launcher case); no (a); 2 class-(b) contract updates (`REGRESSION_REPORT.md` §5) |
| Phase 5 static checks (final) | DONE | 29/29 PASS on the final tree (after the review fixes; helpers' exclusion widened to `*v4_*`, `first_baseline*`); intermediate failures resolved: I2 (M06's own row quoted two placeholder values: now described), N4b (git commit ids from the overlay manifest: classified) |
| Phase 5 independent review | DONE | one fresh read-only subagent (§3 verbatim; stopped once by an API rate limit, resumed with its context). 10 findings: F1 HIGH (the loop marks a protected-predictor model non-deployable, but the unchanged eligibility gate still admits its signals as EXPERIMENTAL in an experimental session) -> DEFERRED, owner question O-M06-12 (item A forbids gate changes), every claim of a loop refusal corrected; F2 MEDIUM (the shared dataset builders changed the frozen research recipes of research_f6b/f6c/f6d, research_model_quality, research_multi_horizon, run_pit_baseline) -> FIXED: explicit flag `exclude_protected_predictors`, set only by train_models.py, tests for both; F3 MEDIUM (post-policy models keep the pre-policy identity/fingerprint) -> owner question O-M06-13 (D3); F4 LOW (stage 9 also refused when a legacy model is ACTIVE) -> plan, runbook; F5 LOW (rule v2 JSON: array horizons, bare anchor-v2, case) -> FIXED + tests; F6 LOW (scoring read the predictor's values) -> FIXED (SQL exclusion in build_matrix) + test; F7 LOW (plan step references, variant B wording, ledger-branch protection order, relative path) -> FIXED (protection now step 7, before the bootstrap, step 8); F8 LOW (mojibake in this file, manifest ranges, helper hashes, S1 wording, PIT-path test) -> FIXED (helper hashes recorded at the end); F9 LOW (a code reading stated as fact; 'protected window' naming) -> FIXED (REPORTED wording; field renamed `excluded_by_protection_rule_rows`; time-window count DEFERRED: protected table); F10 LOW (an existing experiment id could be rewritten by INSERT OR REPLACE) -> FIXED (existence check, logged as deduplicated) + test. Targeted run `m06review` (experiments, modeling, trading + 11 modules: 756 tests) OK |
| Push preview scan (§11.6.5, range `f224abc..d15421e`) | DONE (preview) | 0 secrets/tokens/keys/signed URLs; account-shaped strings = synthetic placeholders only (an all-zero `DU…` default in the IBKR config, the documented `MOCK_ACCOUNT` of the mock transport, test fixtures; values not repeated here); "data" URLs = source endpoint templates (`finnhub`/`alphavantage` collectors, elided MarketWatch feed URLs in M01 docs) and synthetic test URLs; long strings shared with report outputs = code-emitted; local user path: 7 occurrences in 5 M03–M05 docs; commit author identity = that of `f224abc` (already public on `origin`); no active git hook |
| G2 (re-run after the review fixes) | DONE | rule v2 and the D script changed after G (review F5, F9), so G was repeated under the final code: fresh HTTPS GET 2026-12-02T10:24:53Z → 10:25:15Z, header requests before/after unchanged (`ETag "0x8DF4F91AE56E3A4"`, `Last-Modified 2026-12-01 09:58:42 GMT`), **SHA-256 `483b63d7…3c6e` again**; pristine read-only, guard `None`; `code_new` rebuilt (`git archive d15421e` + 23 overlaid files; the first overlay manifest kept as `reports\code_new_run1.overlay.json`); D + 4 reports exit 0, pristine unchanged after each; **G2 = G** (only the renamed D field, 0 in both) and the 4 reports = M05 (0 differing leaves). Copy deleted (319,500,288 B); 0 database/archive files under `_m06_realdata`. Observation: the published asset has not been re-uploaded since 2026-12-01 09:58 UTC although `daily.yml` is scheduled 3×/day (cause NOT VERIFIED; not investigated: no GitHub API) |
| Phase 5 post-flight | DONE | HEAD `d15421e` and branch unchanged; the 6 other branch tips unchanged; stash 0, staged 0; protected metadata identical to pre-flight (5 items, size + mtime); the 5 protected untracked files unchanged and never staged; every other change is in `CHANGE_MANIFEST.md` or this mission directory; M05 `COMMIT_RECORD.md` = baseline `5079c8b0…`; no M01–M05 deliverable modified; register prefix identical (HEAD blob 276,972 B); **every database copy deleted** (G pristine, H `shadow_A.db`/`shadow_B.db`, I `index_copy.db`, G2 pristine), the extracted archives and the disposable ledger repositories deleted; `code_new` deleted; `_m06_verify` deleted (its regression logs moved to `_m06_realdata\…\reports\regression_logs\`); `_m06_realdata` holds only `reports\`; the stdlib helpers below are deleted after the push (the push scan needs one); `postflight_hashes.txt` written |

**Helpers (stdlib, `python -I`, outside the repository; SHA-256):**

  * `append_docs.py` `ff4e48c1d6f28cf2a29818b9d3a43f311e8620dff3c385661e43e90a02891884`
  * `append_register.py` `30c11ee0216848110027961f6199d86151d2b985e800e6f1aa412c1be4f64dd1`
  * `ckpt.py` `da56a3eca18e5c92b8119f8ad56e19da6964a38243fb7521698792b4a0b81a2b`
  * `compare_h.py` `bbc68e971ba85740794763cf8cdb765704af1a08d3193e67773def09a1d89314`
  * `diff_reports.py` `06457a1f74b5041d0c8215a57360e9a53de96e0d0e1bd00d1fcde923a82e4a8d`
  * `fix_cr.py` `efa71b8cfb1336a776f2fe6e6baf474eb31442ab7fccc2ae50d4cd4130520901`
  * `fix_regression_doc.py` `440c5cd762f95e5d99f0b3dda3b11c539e07ecff3696bbae4349ea0a8983b035`
  * `fix_review_code.py` `16dd5bcee4c1c200ec56c02cc4b368897d0086ebc23161c66423c90a187e6746`
  * `fix_review_docs.py` `e392d6dce97d4013c1ac6461df93755bd844a8a20a0b6e283621c0240a990298`
  * `fix_review_docs2.py` `cfc1635311f2d1f5cd4d2232fb4d9f7d04cb414302ba707a6e17b6ceecc000aa`
  * `fix_static_doc.py` `a51937a3c72aa2599e01ea4d21c32667d3043c49571f6f9bd5db70902aae0cee`
  * `ledger_rehearsal.py` `98ec0877cc0373a85eb37ecdb4c1aa6ebc31ca770ea3a75e7a9666b603ad1b48`
  * `mkcode.py` `186526c1f2ea6f499c25b4e1a8e6b449c9f05646560db80824a0c4e3db47bf3d`
  * `postflight.py` `893f52b8176405e73910fd76b962059f4634630851e5fc001f1545a5985d1aca`
  * `push_scan.py` `f9d3e8a80bc86749ec5f75e06377489fc8654573d5f039ec462e77f1001af3d9`
  * `regress.py` `1139251fd31119249de9792318979e97d24064356e2d7d357d4bd70132308891`
  * `run_g.py` `936bea92e10666735a576df57f4357cdf3f69aa88a0985500b773a844a920cd2`
  * `sgrep.sh` `7d7c4bb841d7d46d200ba45d3ccb459646d8092bba0d38e4f5e4d199a6413549`
  * `shadow_h.py` `d57b1e23183259df105437159bf0eee1689a51d6c6afbd5e230e2b00fc7c921a`
  * `static_m06.py` `de1f5593f352126a8bcb6e4e409f06e07e48be30bcf006a7f075e34c19336b72`
| Phase 5 commit and push | IN PROGRESS | pre-commit checks, the commit, the §11.6 preconditions and the push are recorded in `COMMIT_RECORD.md` (its result section is appended in the working tree after the commit, as in M04/M05) |

## Incidents

No incident against the protected-data, execution, network or git rules of §3 (protected files touched by
metadata only; no protected stage run; network limited to the permitted uses). Process notes:

(none yet)

**Process notes (not protected-data incidents).**
* PN-1 (M06, found by the review): the brief's search exclusion `*_v4_*` does not match `src/modeling/v4_baseline.py`,
  `src/modeling/v4_feature_audit.py` (V4-study CODE, not artifacts) or `src/modeling/first_baseline.py` (T7-study
  code). M06's own helpers read them as code only: the regression runner's absolute-path scan and the static
  checker's `REFERENCES` count (nothing printed from them); no search output of M06 showed their lines. The reviewer's
  Grep over `src/` printed 4 SQL text lines of the two v4 files, and it opened `first_baseline.py` (lines 1-30,
  355-392). Recommendation: widen the exclusion to `*v4_*` and name `first_baseline.py` explicitly.
* PN-2 (reviewer, disclosed): it read `scripts/research_f6d.py:205-235` and grepped the named research scripts (not on
  the forbidden list; their protected test modules never opened); a file listing showed the name
  `tests/scripts/test_validate_d20_reversal.py` (not opened); a Grep over `scripts/` showed 3 function-signature lines
  of `scripts/validate_d20_reversal.py`.
* PN-3: `CHECKPOINT.md` rows 42-59 were written double-encoded (the progress helper read stdin in the Windows code
  page); repaired byte-wise (14 lines) and the helper now decodes UTF-8.
