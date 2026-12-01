# Mission M04 — Models, signals, orchestration and CI (2026-11-30 / 12-01)

> Quanonic is the product; MarketLens is the repository. Evidence tags: VERIFIED / TESTED / REPORTED / FIXTURE /
> NOT VERIFIED / OWNER DECISION. **Implemented** = in the working tree and the local commit; **deployed** =
> committed AND running on GitHub. **Nothing from this mission is deployed.**

## 1. Status

**Implemented and TESTED in disposable copies; committed locally (second local commit on
`quanonic-local-m01-m03`, never pushed); NOT deployed.** WP-4 (26 items), WP-5 (28 items), Phase 3 (A1,
data-health in the pipeline, QB-189 remainder) and Phase 4 (P1 version comparison, P2 signal provenance) are done;
the parts that need an owner decision, a network or a protected artifact are DEFERRED with their reason
([`CLOSURE_MATRIX.md`](CLOSURE_MATRIX.md)).

## 2. Integrity

* Protected data: never opened, read, queried, hashed, copied or staged (`data/*.db`, `research/protected_tests/`,
  `data/capture/`, D20, T6B/T7/V4/run #19, `docs/QUANT_MODELS_V4_*`, `docs/recovery/`). Metadata only (pre-flight
  and post-flight, [`CHECKPOINT.md`](CHECKPOINT.md), `postflight_hashes.txt`). [VERIFIED]
* Self-reported incidents I-1…I-7 ([`CHECKPOINT.md`](CHECKPOINT.md)): two searches refused by the permission
  classifier before running; one search that returned five lines of a pinned T7 script (DDL column names, not
  used); file-name-only search hits on pinned/protected modules by me (I-3) and by the reviewer (I-5, I-6);
  and the register's working-tree line endings normalised by an edit helper, restored to HEAD's exact bytes
  (I-7). Nothing protected was opened, copied or used.
* No network, no GitHub API, no workflow run, no broker, no deployment; no trading gate or secret set. [VERIFIED]
* Git: read-only commands only, plus the one authorised `git add -- <paths>` and one `git commit`
  ([`COMMIT_RECORD.md`](COMMIT_RECORD.md)).

## 3. Regression baseline (Phase 0)

219 modules, 6,057 tests, 1 skip; failures only environmental (c): the 23 `git show HEAD:` sub-tests and 12
`pandas` DLL loads blocked by Windows Application Control (new on this laptop; O-M04-1). No (a), no (b).
[TESTED] Details: [`REGRESSION_REPORT.md`](REGRESSION_REPORT.md) §3.

## 4. WP-4 — models, signals, outcomes

`evaluation-contract-v2` is the default for NEW training/evaluation runs (QB-077/083/088/089/091/093/094/101);
label-version selection and PIT model identity (QB-095/096); prediction status columns (QB-111);
`signal-identity-v2` with legacy duplicate recognition and same-cutoff configuration variants recorded but never
active (QB-105); signal status log and status-as-of (QB-112); fail-closed prediction selection (QB-113);
attribution readers pinned to one outcome version (QB-121, identity key DEFERRED); `memory-v3` as-of band
(QB-122, new opt-in version);
code version with dirty marker in every lineage record and cache key (QB-126/127); challenger origin window
(QB-129); overlap window counting (QB-130); missing bound refused (QB-131, D20 mirroring DEFERRED); later-state and
unclassified fields refused (QB-132); rebuild refuses inside a transaction (QB-190); metadata-keyed feature cache
for the three context-reading features (QB-249; stored values of co-timed observations are corrected in place by
stage 7, O-M04-9); RSI text (QB-255); duplicate-comparison audit (QB-253, real-database run = owner). [TESTED: 44 tests in
`tests/safety/test_m04_models_signals.py`] Versioning: [`VERSIONING_DECISIONS.md`](VERSIONING_DECISIONS.md).

## 5. WP-5 — orchestration, CI, documentation

Pipeline: stage gating with dependency skips named (QB-001), opt-in stages in the verdict (QB-002), dashboard
commit without `|| true` (QB-003), failure e-mails in `pipeline.yml` and `daily.yml` (QB-015), read-only
data-health and model-monitoring steps (QB-188/187, QB-097), incremental event studies (QB-078 partial).
All workflows: timeouts and Python before the first call (QB-010; **SHA pinning DEFERRED — needs network,
OG-3**), permissions (QB-011), requirements (QB-014), archive only after a successful sync (QB-018). Code:
QB-036, QB-057 (partial), QB-058, QB-203, QB-240, QB-248, QB-256. Documentation: QB-187, 208, 209, 213, 243, 251,
252 and the register's by-reference notes QB-244/245/246. [TESTED: `tests/safety/test_m04_orchestration.py`]

## 6. Phase 3 and Phase 4

* **A1.** The CI working copy is `$RUNNER_TEMP/marketlens-ci/marketlens_ci.db` (`$ML_DB`, set once per job via
  `GITHUB_ENV`); no workflow run block names `data/marketlens.db` or passes `--allow-protected-db`; archives stay in
  `data/archives` (explicit `--archive-dir`). Triggers, schedules and concurrency groups unchanged. [TESTED +
  VERIFIED statically against HEAD]
* **Data-health** report-only step with summary and artifact; unique-index readiness only. **QB-189**: the last
  three entry points open through `open_pipeline_db` (foreign keys stay OFF there, unchanged).
* **P1.** `scripts/version_comparison_report.py` (in-memory copy; D20 excluded in the SQL) and the manual
  read-only `version_comparison.yml`. **P2.** Append-only `signal_provenance` written in the signal's transaction;
  `explain_signal()` and `scripts/explain_signal.py --explain`; pre-M04 signals read "provenance not recorded
  (pre-M04)". [TESTED: `tests/safety/test_m04_provenance_and_versions.py`]

## 7. Final regression, static checks, independent review

* **Final regression** (2026-12-01, after every code change and the review fixes): **222 modules, 6,163 tests,
  2 skips.** Failures only environmental (c): the 23 `git show HEAD:` sub-tests (property verified statically
  against HEAD) and the Windows venv-launcher supervisor case (M03's known case). **No (a), no unexplained
  failure.** One (a) found and fixed during Phase 1 (`generate_signals.py` counts); twelve (b) contract updates
  listed in [`REGRESSION_REPORT.md`](REGRESSION_REPORT.md) §5. [TESTED]
* **Static checks: ALL PASS** (17 checks + workflow comparison; one reviewed exception)
  — [`STATIC_CHECKS.md`](STATIC_CHECKS.md). [VERIFIED]
* **Independent review:** §8. **Post-flight:** protected metadata identical to pre-flight; changed-file hashes in
  `postflight_hashes.txt`. [VERIFIED]

## 8. Independent review

A read-only reviewer subagent (Section 3 passed verbatim; no edit, run, import or stage) reviewed every M04 change
against HEAD. **No Section 3 or CLAUDE.md violation; no M02/M03 guard weakened; triggers, schedules, concurrency,
`fusion_timeline`, identities and fingerprints untouched.** 18 findings, all addressed before the commit:

| # | Sev | Finding | Disposition |
|---|---|---|---|
| F1 | MED | QB-249 relabelled three features `v2` while stage 7 overwrites stored values in place; "v1 values stay" was false | FIXED: no relabel (definitions unchanged, `v1`); documented as an in-place correction with revisions; **O-M04-9** |
| F2 | MED | QB-122 changed `memory-v2`'s meaning without a new version | FIXED: new opt-in version `memory-v3`; memory-v2 unchanged |
| F3 | MED | monitoring scored logistic P(up) at the regression threshold and computed MAE on probabilities | FIXED: `decision_threshold` per family, no MAE for probabilistic models; logistic test |
| F4 | MED | monitoring and duplicate audit did not exclude D20 | FIXED: `market.return_60d`, d20/d60 labels and the protected experiment excluded in the SQL; tests |
| F5 | MED | version report filtered 20d/60d outcomes in Python | FIXED: `exclude_horizons` pushed into the SQL of both loaders; test |
| F6 | MED | dirty digest covered the whole tracked tree | FIXED: code paths only, protected paths excluded; test |
| F7 | LOW | incremental studies keyed on HEAD (every bot commit) | FIXED: keyed on the study code's committed trees (`code_version_of`); test |
| F8 | LOW-MED | analytics/api pooled outcome versions by default | FIXED: pinned to the newest by default, `None` pools explicitly; test |
| F9 | LOW | never-live signals were saved active, then superseded | FIXED: saved SUPERSEDED from the start (log and provenance); test |
| F10 | LOW | a configuration bump records variants that downstream stages read | DOCUMENTED (owner-triggered population effect) |
| F11 | LOW | alert name pattern refused the pipeline's comma | FIXED; test |
| F12 | LOW | context digest on every feature | FIXED: only the three metadata-reading features |
| F13 | LOW | QB-240 changed the stored `row_count` meaning | FIXED: stored count = rows fetched; reported count = rows inserted |
| F14 | LOW | the close bound never binds for NY-midnight stamps | DOCUMENTED (MODELING §9, register note) |
| F15 | LOW | trading loop / promote CLI not pinned to a label version | PARTIAL, **O-M04-10** |
| F16 | LOW | deliverables referenced before they existed | FIXED (all written before the commit) |
| F17 | LOW | a contribution without a prediction id collided with the signal-level row | FIXED; test |
| F18 | Info | gating postpones measurement of earlier signals | DOCUMENTED, **O-M04-11** |

The reviewer self-reported two search slips (file names only, nothing opened): `CHECKPOINT.md` I-5, I-6.

## 9. Commit record

[`COMMIT_RECORD.md`](COMMIT_RECORD.md).

## 10. Operator changes, new tables, questions

Operator commands: [OPERATIONS_AND_RUNBOOKS R14–R15](../../OPERATIONS_AND_RUNBOOKS.md). New tables:
`signal_status_transitions`, `signal_provenance`, `event_study_inputs`; new columns on `trained_models`,
`model_evaluations`, `predictions`, `signals` ([DATA_ARCHITECTURE §9](../../DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md)).
Owner questions O-M04-1…8: [`OWNER_DECISIONS_TOUCHED.md`](OWNER_DECISIONS_TOUCHED.md).

## 11. Limitations

* Synthetic-fixture success is not evidence about real markets; no real database was used.
* The 23 git sub-tests cannot run in a copy without `.git`; their property is checked statically against HEAD.
* Nothing was run on GitHub: the workflow changes are verified statically (parse, structure, triggers vs HEAD)
  and the scripts they call are tested hermetically; their first real run is the owner's.
* DEFERRED: action SHA pinning; the attribution identity key; D20 window mirroring; the fusion engine's in-memory
  scans; incremental research observations; the cause of the 18 duplicate comparisons on the real database.
