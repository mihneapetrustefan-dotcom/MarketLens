# M04 — Owner decisions touched, named constants and open questions

## 1. Section 8 decisions applied

| Decision | How it was applied |
|---|---|
| Scope: everything in one mission | Phases 0–5 in one mission; the deferred parts are listed in `CLOSURE_MATRIX.md` |
| A1: CI working copy out of `data/` | `$RUNNER_TEMP/marketlens-ci/marketlens_ci.db` (`$ML_DB`, set once per job via `GITHUB_ENV`); `--allow-protected-db` gone from every workflow (static test) |
| O-M03-8: data-health report-only | `pipeline.yml` step `data_health`, `continue-on-error`, summary + artifact; never counted in the verdict |
| O-M03-4: readiness only | the report shows unique-index readiness; no workflow applies the migration (static test) |
| QB-120: scheduled attribution stays v1 | unchanged; readers pinned to one outcome version only (QB-121) |
| V4 files excluded and protected | never hashed, read, copied, scanned or staged |
| O-M03-5: raw pruning unwired | `reduce_database_size.py` gets no `--archive-dir` in any workflow (static test) |
| O-M03-2: no change | `INSERT OR REPLACE` risk tables untouched |
| Commit: second local commit, never pushed | see `COMMIT_RECORD.md` |

## 2. Named constants introduced (each is the owner's to change)

| Constant | Value | Where | Why this value |
|---|---|---|---|
| `TIMEOUT_DEFAULT` | 120 min | every data workflow job | well above a single stage, far below GitHub's 360-min default |
| `TIMEOUTS["cache_price_candles.yml"]` | 240 min | `cache_price_candles.yml` | the workflow documents 2–3 h |
| `pipeline.yml` timeout | 240 min (existing) | unchanged | — |
| `TIMEOUTS["tests.yml"]` | 60 min | `tests.yml` | hermetic suite ≈ 20 min |
| `TIMEOUTS` small jobs | 15 min | `test_email.yml`, `migrate_db_to_release.yml` | single short step |
| `version_comparison.yml` timeout | 60 min | new workflow | one read-only report |
| artifact `retention-days` | 30 | report artifacts | reports are reproducible from the database |
| `EVALUATION_CONTRACT_VERSION` | `evaluation-contract-v2` | `src/domain/model_models.py` | — |
| `MODEL_IDENTITY_VERSION` | `{"v1": "v1", "pit-session-v1": "pit-v1"}` | `scripts/train_models.py` | legacy identity unchanged |
| `EXPANDING_BAND_QUANTILES` | (0.10, 0.90) | `src/memory/experience.py` (`memory-v3` only) | the v1 band's percentiles |
| `MEMORY_METHOD_VERSION_V3` | `memory-v3` | `src/domain/memory_models.py` | the as-of band as its own version (review F2) |
| `CODE_PATHS` | `src`, `scripts`, root `*.py`, `requirements.txt` (protected paths excluded) | `src/research/code_version.py` | the dirty digest covers code only (review F6) |
| `STUDY_CODE_PATHS` | `src/impact`, `src/domain`, `src/marketdata`, `impact_schema.py`, the two scripts | `scripts/build_event_studies.py` | what a study is a function of (review F7) |
| `CONTEXT_KEYED_FEATURES` | the three metadata-reading event features | `src/features/engine.py` | the only features that read their own context |
| `WINDOW_USE_METHOD` | `window-overlap-v1` | `src/autoresearch/governance.py` | stricter; `exact-key-v1` selectable |
| `LATER_STATE_FIELDS` | `model_status`, `quality` | `src/autoresearch/governance.py` | both describe a state after the decision |
| `UNTRAINABLE_FAMILIES` | `decision_stump` | `src/domain/model_models.py` | no fitter exists |
| `STUDY_INPUTS_RECIPE` | `event-study-inputs-v1` | `scripts/build_event_studies.py` | — |
| `MAX_MODELS`, `MIN_SAMPLE` | 5, 30 (`MIN_EFFECTIVE_SAMPLE`) | `scripts/model_monitoring_report.py` | recent scoring models; the project's effective-sample floor |
| `LABEL_WINDOWS`, `EXCLUDED_WINDOWS`, `EXCLUDED_FEATURES` | d1, d5 / d20, 20d, 60d, d60 / `market.return_60d` | `scripts/version_comparison_report.py` | D20 is protected |
| `EXCLUDED_FEATURES`, `EXCLUDED_LABEL_PREFIXES` | `market.return_60d` / `d20.`, `d60.` | `scripts/model_monitoring_report.py` | D20 is protected (review F4) |
| `PROTECTED_EXPERIMENT_SQL` | ids/names containing `d20` or `protected` | `scripts/audit_duplicate_comparisons.py` | the protected D20 experiment is never read (review F4) |
| `PROVENANCE_VERSION` | `signal-provenance-v1` | `src/signals/provenance.py` | — |
| batch size | 500 ids | populate, fusion, studies, reports | SQLite parameter limit with margin |

## 3. Open questions for the owner (not decided here)

| Id | Question | Context |
|---|---|---|
| O-M04-1 | Allow the project's pandas DLLs under Windows Application Control on this machine, or keep the 12 affected root tests as environmental? | Phase 0 and final regression, class (c) |
| O-M04-2 | Run `scripts/audit_duplicate_comparisons.py` on a disposable copy of the real database to record the cause of the 18 duplicate comparisons (QB-253)? | M04 has only tested it on synthetic data |
| O-M04-3 | Enable foreign-key enforcement on the news and registry connections (QB-187)? | kept OFF: their writers use `INSERT OR REPLACE` on parent rows |
| O-M04-4 | Keep `--incremental` in pipeline stage 5 after the first runs? | identical values (tested); removing the flag restores a full rebuild |
| O-M04-5 | Change the attribution identity key to include the outcome version (QB-121 remainder)? | non-additive primary-key change; DEFERRED |
| O-M04-6 | Pin actions to commit SHAs (QB-010 remainder)? | needs network; OG-3 |
| O-M04-7 | How to mirror the protected D20 window in `autoresearch_protected_windows` (QB-131 remainder)? | its dates live only in the protected ledger |
| O-M04-8 | Configure the SMTP secrets for failure alerts (QB-015) if not already set? | alerts log "not configured" otherwise |
| O-M04-9 | Keep QB-249 as an in-place correction (stage 7 replaces values the cache had served from another observation; previous values in `research_feature_revisions`), or require the corrected values in a separate version beside v1? | review F1; affects only co-timed observations of one instrument |
| O-M04-10 | Pin `src/trading/loop.py` and `scripts/promote_model.py` model selection to a label version (QB-095 remainder)? | execution-adjacent; not changed |
| O-M04-11 | Accept that stage-11 measurement of earlier signals waits for a successful 5→6→7→9→10 chain (QB-001 gating, as specified)? | review F18 |
