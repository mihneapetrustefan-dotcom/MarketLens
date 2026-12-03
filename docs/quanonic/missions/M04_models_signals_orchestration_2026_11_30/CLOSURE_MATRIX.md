# M04 — Closure matrix

Status: **DONE** = implemented and tested in disposable copies; **PARTIAL** = the decision-independent part done,
the rest named; **DEFERRED (reason)** = not done, with why. Nothing here is **deployed** (local commit only).
Tests: `M` = `tests/safety/test_m04_models_signals.py`, `O` = `test_m04_orchestration.py`,
`P` = `test_m04_provenance_and_versions.py`, `(b)` = an older test updated to the new contract.

## WP-4 — models, signals, outcomes

| Item | Status | Class | Change | Tests |
|---|---|---|---|---|
| QB-077 | DONE | contract v2 | purge on label availability (`legacy_label_resolution`) | M `TestLabelAvailabilityPurge`; (b) `test_label_end_times_reads_measured_at` |
| QB-083 | DONE | contract v2 | PIT cutoff mismatch excluded with a named reason | M `TestPitCutoffMismatch` |
| QB-088 | DONE | contract v2 | intraday first test cutoff purges an unknown label | M `TestLabelAvailabilityPurge` |
| QB-089 | DONE | contract v2 | clusters counted on answered rows | M `TestAnsweredClusters` |
| QB-091 | DONE | contract v2 | untrainable family refused at configuration | M `TestFamiliesAndBaselines` |
| QB-093 | DONE | contract v2 | `LINEAR_REGRESSION` records its family | M |
| QB-094 | DONE | contract v2 | per-row seeded random baseline | M |
| QB-095 | PARTIAL | default | selection/scoring (`predict.py`) and promotion's incumbent retirement by label version. **`src/trading/loop.py` and `scripts/promote_model.py` still call `candidates()` without a label version (execution-adjacent / owner tool): DEFERRED, O-M04-10** | M `TestSelectionByLabelVersion` |
| QB-096 | DONE | default (identity) | PIT model identity `pit-v1` | M |
| QB-101 | DONE | contract v2 | deployed vs fold columns noted | M `TestDeployedColumns` |
| QB-105 | DONE | default (`signal-identity-v2`) | one tuple; validation config kept; v1 duplicates recognised; same-cutoff variants recorded, never active (saved superseded) | M `TestSignalIdentity`; P `test_a_signal_that_is_never_live_…`; (b) 3 signal tests |
| QB-111 | DONE | default (additive) | prediction status and policy recorded | M `TestPredictionStatus` |
| QB-112 | DONE | default (additive) | status log + status-as-of | M `TestSignalStatusAsOf` |
| QB-113 | DONE | default | unknown horizon/specification excluded, counted | M; (b) `test_load_contexts_keeps_one_prediction_per_specification` |
| QB-121 | PARTIAL | default (readers) | dashboard, `analytics` and `api` pinned to the newest outcome version by default (`None` pools explicitly); subject kinds apart. **Identity key change DEFERRED (non-additive primary-key change; O-M04-5)** | M `TestAttributionOutcomeVersion` |
| QB-122 | DONE | opt-in, new version `memory-v3` | as-of expanding band; incremental = full; memory-v2 unchanged | M `TestExpandingBands` |
| QB-126 | DONE | default | code version with dirty marker, shared helper | M `TestCodeVersion` |
| QB-127 | DONE | default | caches keyed on the executing code version | M `TestCacheKeyedOnCodeVersion` |
| QB-129 | DONE | default | challenger refused on its origin's window; unknown origin disclosed | M `TestChallengerOriginWindow` |
| QB-130 | DONE | default (`window-overlap-v1`) | overlap counting | M `TestGovernance` |
| QB-131 | PARTIAL | default | missing bound refused when protected windows exist. **D20 window mirroring DEFERRED (dates only in the protected ledger; O-M04-7)** | M `TestGovernance` |
| QB-132 | DONE | default | later-state and unclassified fields refused | M `TestGovernance` |
| QB-190 | DONE | default | rebuild refuses inside an open transaction | M `TestRebuildInsideATransaction`; (b) 2 nullability tests |
| QB-249 | DONE | default (misrecording fix; O-M04-9) | the three metadata-reading features cache-keyed on their context; definitions unchanged; stored values corrected by stage 7 with revisions | M `TestFeatureCacheContext` |
| QB-253 | DONE (code) | report-only | read-only audit by `comparison_fingerprint`; **cause on the real database = owner's run (O-M04-2)** | M `TestDuplicateComparisonAudit` |
| QB-255 | DONE | documentation | RSI text corrected; computation unchanged | M `TestRsiKnownAnswer` |

## WP-5 — orchestration, observability, integrity, documentation

| Item | Status | Change | Tests |
|---|---|---|---|
| QB-001 | DONE | stage gating; skips by dependency named in the summary | O `TestPipelineOrchestration` |
| QB-002 | DONE | 6b/8b/11b in the verdict | O |
| QB-003 | DONE | dashboard commit id, no `\|\| true`, counted | O |
| QB-010 | PARTIAL | timeouts; Python before the first call. **Action SHA pinning: DEFERRED (needs network; OG-3; O-M04-6)** | O `TestWorkflowHygiene`; (b) TD-35 download→verify order |
| QB-011 | DONE | `permissions` on every workflow | O |
| QB-014 | DONE | requirements installed where project code runs | O |
| QB-015 | DONE | failure e-mail (pipeline, daily), identity fields only | O `TestFailureAlert` |
| QB-018 | DONE | archive only after a successful canonical sync (daily, archive_articles) | O |
| QB-036 | DONE | batched entity lookup, same order | O `TestPopulateEvents` |
| QB-057 | PARTIAL | batched report hydration (`get_many`) and decision lookup. **The fusion engine's in-memory linear scans are unchanged: output-defining code, rewrite needs an equivalence harness at real size (DEFERRED, not a boundary)** | O `TestFusion` |
| QB-058 | DONE | unmapped canonical reference fails closed before any write (timeline untouched, D5) | O `TestFusion` |
| QB-078 | PARTIAL | incremental event studies keyed on an inputs digest (byte-identical), batched anchors. **Research observations still fully rebuilt (DEFERRED: `observation_created_at` semantics)** | O `TestIncrementalEventStudies` |
| QB-097 | DONE | read-only monitoring report (probabilistic models at their own threshold; D20 excluded), report-only pipeline step | O `TestModelMonitoringReport` |
| QB-187 | DONE (docs) | FK count corrected (7); FK pragma status documented | O `TestDocumentedCounts` |
| QB-188 | DONE | orphan/FK audit as the report-only data-health step | O |
| QB-203 | DONE | ledger `workflow` names file, ref and commit; schema unchanged | O `TestLedgerIdentity` |
| QB-208 | DONE (docs) | "Deployed?" table (catalogue §9) | — |
| QB-209 | DONE (docs) | root README replaced by a pointer; old text in git history | M02 README test still passes |
| QB-213 | DONE (docs) | ADD COLUMN sites listed (9) | O `TestDocumentedCounts` |
| QB-240 | DONE | reported counts are rows inserted; stored `row_count` keeps "rows fetched" | O `TestPriceCacheCounts`; (b) `test_store_candles_is_idempotent` |
| QB-243 | DONE (docs) | decision count corrected (12) | O `TestDocumentedCounts` |
| QB-244 | DONE (register) | by-reference note | — |
| QB-245 | DONE (register) | by-reference note | — |
| QB-246 | DONE (register) | by-reference note | — |
| QB-248 | DONE | strict dashboard JSON | O `TestStrictDashboardJson` |
| QB-251 | DONE (docs) | TD-09 tables and writers documented | — |
| QB-252 | DONE (docs) | recovery runbook R15 | — |
| QB-256 | DONE | `--since`/`--limit` bound archived rows | O `TestPopulateEvents` |

## Phase 3 and Phase 4

| Item | Status | Change | Tests |
|---|---|---|---|
| A1 | DONE | CI working copy in `$RUNNER_TEMP/marketlens-ci/`; no `--allow-protected-db` in workflows; `--archive-dir data/archives` where needed | O `TestWorkflowHygiene`; (b) M02 positional check |
| Data-health in pipeline | DONE | report-only step with summary + artifact, unique-index readiness | O |
| QB-189 remainder | DONE | `run_daily.py`, `run_weekly_backfill.py`, `migrate_registries_to_canonical.py` on `open_pipeline_db` (FK OFF unchanged) | O `TestConnectionAdoption` |
| P1 | DONE | `scripts/version_comparison_report.py` (scratch copy) + `version_comparison.yml` (manual, read-only) | P `TestVersionComparisonReport`, `TestVersionComparisonWorkflow`; (b) TD-35 inventory |
| P2 | DONE | `signal_provenance` (same transaction, append-only), `explain_signal`, `scripts/explain_signal.py --explain` | P `TestSignalProvenance` |
