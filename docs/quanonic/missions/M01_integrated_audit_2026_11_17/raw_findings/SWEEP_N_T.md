# Findings N+T

Auditor: M01 read-only sweep, Domain N (previously claimed fixes) + static test classification.
Repo HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, branch `fix-historical-retention`. No tests, scripts or
project modules were executed or imported. Helper: `...\scratchpad\m01\tmp_nt\scan_tests.py` (stdlib AST
scan of test source only, run with `python -I`; deleted at the end).

## Files read
- docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md (§A-§K, full)
- docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md (full)
- scripts/archive_old_articles.py:137-360
- scripts/reduce_database_size.py (grep: prunes only `raw_articles`)
- .github/workflows/daily.yml:84-179; archive_articles.yml (grep of step order)
- .github/workflows/pipeline.yml (step outline, grep)
- `git diff HEAD -- scripts/compute_features.py` (full diff)
- src/marketdata/candle_availability.py (grep of API, 67-157)
- tests/scripts/test_pipeline_fail_closed.py (grep 1-145)
- AST test-name listing of all claimed-fix test files (see table)
- src/outcomes/measurement.py:192-341; src/outcomes/pipeline.py:176-230, 492-721; scripts/fuse_events.py:440-499; diffs of build_research_observations.py, src/signals/engine.py, scripts/run_execution.py
- scripts/train_models.py:238-293, 586-655 (+grep); src/modeling/dataset.py:25-284; src/modeling/walk_forward.py (grep); src/modeling/inference.py:233-312
- src/pipeline/db_publication.py:369-432 (+grep); src/data_access/event_repository.py (grep ORDER BY); src/impact/pit_study.py:515-569; scripts/cache_price_candles.py, scripts/build_pit_labels.py, scripts/run_pit_baseline.py, scripts/measure_outcomes.py (grep)
- .github/workflows/tests.yml (full), verify_phases.yml:1-60; .gitignore (grep)
- the 17 flagged test modules (grep + line ranges cited); about 20 hermetic modules (line ranges cited); scripts/adaptive_*.py (grep of defaults); scripts/audit_research_integrity.py (grep); src/research/protected_ledger.py (grep of defaults)
- Outside the repo (read-only): Quanonic_Migration_Handover_2026-11-17/test_safety_review/README.md, flagged_tests_v2.json, analysis/suite_model.json (parsed with python -I json only)

## Commit state (applies to every row below) — VERIFIED (git)
Every implementation file of C1-C10 and of the PIT transformation is either modified-uncommitted
(` M`) or untracked (`??`) relative to HEAD f224abc. `git diff --stat HEAD` shows non-empty diffs for
archive_old_articles.py (+164/-17), daily.yml, archive_articles.yml, compute_features.py (+81/-3),
src/outcomes/measurement.py, src/outcomes/pipeline.py (+385/-96), fuse_events.py (+191/-10),
build_research_observations.py (+25/-3), pipeline.yml (+90/-44), train_models.py (+324/-4),
src/signals/engine.py, run_execution.py (+15/-1), event_repository.py (+58/-8), cache_price_candles.py,
measure_outcomes.py, predict.py, generate_signals.py, modeling/engine.py, modeling/inference.py,
outcome_schema.py, price_cache_schema.py, signal_repository.py, calendar.py, strategy.py, validator.py,
outcome_models.py. Untracked: src/pipeline/ (whole dir incl. db_publication.py), scripts/db_publication.py,
scripts/build_pit_labels.py, scripts/run_pit_baseline.py, src/impact/pit_study.py, src/impact/session_labels.py,
src/marketdata/candle_availability.py, src/marketdata/price_basis.py, src/modeling/{dataset,evaluation,walk_forward}.py,
src/outcomes/measurement_v2.py, src/data_access/{pit_schema,walk_forward_schema}.py and every new test file.
`git log -1 -- <file>` for each tracked file predates both reports. => **Committed at HEAD: NO for all.
Deployed: NO for all** (nothing uncommitted is deployed). 193 porcelain entries (excl. data/, protected).

## Claimed fixes table
(work in progress — rows appended as verified)

| id | claim | impl file:line | wired where | test file::test names | committed at HEAD? | status | evidence_label | notes |
|---|---|---|---|---|---|---|---|---|
| C1 | archive durability: verified atomic hand-off, idempotent, chunked delete in one txn; archives pushed before DB publish | scripts/archive_old_articles.py:141-161 (_read_archive to end), 174-228 (append_verified: copy verbatim, new gzip member, fsync 218, read-back 219-223, os.replace 224), 302-314 (damaged month stays live), 124/326-337 (DELETE_CHUNK=500, one txn, rollback) | default: daily.yml:115-147 (archive -> push archives with `set -e` default bash, no `-X ours`) -> 149-158 publish; archive_articles.yml:108-151 same order | tests/scripts/test_archive_durability.py (12): TestVerifiedHandOff×5, TestFailuresNeverLoseRows×4 (crash while replacing, failed read-back, damaged month, unserializable row), TestDeletion::test_rows_are_deleted_in_bounded_chunks, TestDeletionFailure×1, TestWorkflowsPushArchivesBeforePublishing×1 | NO (uncommitted) | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | `-X ours` remains only in the later docs/ report step (daily.yml:170-177), as claimed. reduce_database_size.py prunes only raw_articles (not articles). Workflow order not run on GitHub. |
| C2 | compute_features PIT candles (pit-availability-v1) + event-history self-exclusion | scripts/compute_features.py (diff hunks): `candles_known_at` (close_known/volume_known, volume withheld as None), `prior_events` (`publication_time < cutoff`), main loop passes `known` and `prior_events(...)` to FeatureContext; INPUT_RULES recorded in `calculation`; availability per candle via candle_availability.availability(instrument,"1d",stamp) (venue_for: us_and_intl-*, benchmark-spy, crypto-*, else unresolved) | default: pipeline.yml step s07 `compute_features.py --apply` | tests/scripts/test_feature_point_in_time.py (9): TestCandlesKnownAt×4, TestPriorEvents::test_history_excludes_the_event_being_described, TestScheduledStageHasNoLookAhead×4 (return_1d excludes event-day close, volume, event history, input rules recorded); tests/marketdata/test_candle_availability.py (24) | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | Non-US/crypto venues get no candle features (documented consequence, OWNER DECISION §F.3). |
| C3 | outcome measurement: per-subject bars, intraday horizon must elapse, "no candle yet" = PENDING, per-instrument clock (10-day stale bound) | src/outcomes/pipeline.py:599-611,635 (bar_cache per subject), 646-647 + 192-204 (series_as_of per instrument/interval), 207-227 (suspect_reference_gaps read-only); src/outcomes/measurement.py:222-229 (two clocks), 241-260 (no reference -> PENDING until cutoff+1 session bound), 309-334 (intraday must elapse; session ends inside window -> INSUFFICIENT_DATA) | default: pipeline.yml s11 `measure_outcomes.py --apply --predictions` -> outcomes.pipeline.run | tests/outcomes/test_measurement_correctness.py (13): TestEachSubjectIsMeasuredFromItsOwnCutoff×4 (older subject own reference bar; audit counts), TestIntradayHorizonMustElapse×4, TestPerInstrumentClock×3, TestSeriesClock×2; tests/outcomes/test_pipeline.py (modified fixtures) | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | Stored v1 rows not rewritten; re-measurement = OWNER DECISION (§F.2). |
| C4 | fusion fails closed on engine errors (dry run and --apply, exit 1) | scripts/fuse_events.py:465-481 (rollback, close, return 1 before any canonical write) | default: pipeline.yml s03 `fuse_events.py --apply` (continue-on-error; later stages proceed on the previous canonical state) | tests/scripts/test_pipeline_fail_closed.py::TestFusionFailsClosedOnReportErrors (3): test_report_error_writes_nothing_and_exits_nonzero, test_dry_run_reports_the_failure_too, test_clean_batch_still_persists | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | Exit 1 marks s03 failed; nothing downstream gates on s03.outcome (by design). |
| C5 | stage 6 deletes only own-source rows (+ same-named); training only if stage 7 succeeded | scripts/build_research_observations.py (diff): FEATURE_SOURCE="phase6_event_study"; DELETE ... AND source=?; DELETE same qualified_name IN (...) | default: pipeline.yml s06; s08 `if: steps.plan.outputs.train == 'true' && steps.s07.outcome == 'success'` (outcome, not conclusion, so continue-on-error failure is detected) | tests/scripts/test_pipeline_fail_closed.py: TestStageSixKeepsOtherStagesFeatures×2, TestTrainingRequiresTheFeatureStage::test_training_is_skipped_when_the_feature_stage_failed (asserts the exact `if:` string of s08, test file:135-140) | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | Workflow test is a text assertion on the YAML, not a GitHub run. |
| C6 | training-label purge (measured_at before first test cutoff; dN fallback bound; else drop) | scripts/train_models.py:238-255 (label_end_times), 258-263 (bound N*7/5+4 days), 266-291 (purge_label_overlap), 635-650 (applied after split) | **only in `--validation single` path** (train_models.py:597-601 routes the default `walk-forward` away before line 623). Default stage 8 now uses walk_forward.py:283-293 (resolved_at >= test_start purged; embargo 1 day) with legacy resolved_at = measured_at + 1 day (dataset.py:76-78, 226-227) | tests/scripts/test_training_label_purge.py (7) incl. test_the_training_script_applies_the_purge_after_the_split; walk-forward: tests/modeling/test_walk_forward.py::TestTemporalRules×7, tests/scripts/test_train_walk_forward.py::TestLegacyDataset::test_a_legacy_label_resolves_a_day_after_its_end_stamp | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | C6 code path is superseded by walk-forward-v1 as the scheduled default (2026-11-13); equivalent rule exists there. Report §D row "Training-label purge -> train_models.py (stage 8)" is stale for the default path. |
| C7 | one active signal per strategy/instrument; late arrival stored superseded, pointing at newer | src/signals/engine.py (diff): `_find_newer_active` (status ACTIVE, same instrument+strategy, source_information_cutoff > own), save+supersede in one transaction with rollback, `stale_on_arrival` counter (engine.py:77, 228) | default: pipeline.yml s10 `generate_signals.py --apply` | tests/signals/test_supersession_order.py::TestOutOfOrderArrival (4) (inherits EngineTestCase from tests/signals/test_signal_engine.py) | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | Cutoff comparison is an SQL text comparison of ISO strings; correct only while all stored cutoffs share one ISO/UTC format (INFERENCE, not a confirmed defect). |
| C8 | run_execution.py risk_verdict_for refuses an approved decision that approved no change | scripts/run_execution.py:296 (`if not covered: return None, ...` then `if instrument_id not in covered`) | manual CLI (paper execution); run_execution.py is not called by pipeline.yml (run_paper_session/run_trading_loop workflows not audited here) | tests/scripts/test_run_execution_risk_verdict.py (4): TestExecutionCliRiskVerdict×3, TestBothClisApplyOneRule::test_the_two_copies_agree_on_every_case | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | run_ibkr.py:321 copy unchanged, as claimed. |
| C9 | `_hydrate` orders evidence, participants, instruments, sectors by key | src/data_access/event_repository.py:301-329 (ORDER BY entity_id, role / article_id / instrument_id / sector_id) | default: every reader of EventRepository (fusion stage s03 etc.) | tests/data_access/test_event_hydration_order.py::TestHydrationOrder (4) | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | |
| C10 | publication push-outcome classification (contains, push_refused exit 3, lost response accepted, durability run selection) | src/pipeline/db_publication.py:369-377 (contains via merge-base --is-ancestor), 379-424 (push), 98 (exit codes), 701+ (verify_durability) | default: every workflow publish step `python3 scripts/db_publication.py publish` (daily.yml:158, archive_articles.yml:151, pipeline.yml:366) and pipeline.yml:139 verify-durability | tests/scripts/test_publication_hardening.py (12): TestPushOutcomeFromTheRemote×4, TestRemoteRefusalIsNotALostRace×4 (real server-side hook on a local bare repo), TestDurabilityRunSelection×4 | NO (src/pipeline/ and scripts/db_publication.py are **untracked**) | PLAUSIBLE-DEFECT (narrow; see NT-03) | CONFIRMED (code) for implementation; INFERENCE for the edge case | Otherwise implemented as claimed. |
| Q1 | pit-availability-v1 (candle availability rule) | src/marketdata/candle_availability.py:67 (version), 97-149 (venue_for, availability), 152-157 (close_known/volume_known) | default via compute_features (s07); also pit_study, measurement_v2 (opt-in) | tests/marketdata/test_candle_availability.py (24): TestUSEquityDailyClose×6, TestDaylightSaving×5, TestCalendarEdges×4, TestCryptoAndMinute×4, TestUnresolvable×5 | NO (untracked) | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | |
| Q2 | pit-session-v1 label definition reused unchanged; d20 never produced | src/impact/session_labels.py:63 (LABEL_DEFINITION) | opt-in (6b, 8b) | tests/impact/test_session_labels.py (20); tests/impact/test_pit_study.py::TestDefinitionIdentity::test_the_label_definition_is_the_existing_one, TestSessionCount::test_d20_is_not_a_scheduled_window | NO (untracked) | IMPLEMENTED-OPT-IN | CONFIRMED (code) | "Unchanged" relative to the protected D20 design is not verifiable (protected). |
| Q3 | pit-study-v1 + build_pit_labels stage; resolved label immutable, differences to pit_label_revisions | src/impact/pit_study.py:87 (version), 238-272 (pre-event baseline + guard), 334-405 (window resolution + basis guard), 519-558 (persist: resolved kept, revision INSERT OR IGNORE 542-551); scripts/build_pit_labels.py:54 (DEFAULT_DB = data/marketlens.db), 76-97 (guard), 125-128; src/data_access/pit_schema.py:64,121,152 | **opt-in**: pipeline.yml:199-203 s06b `if: vars.QUANT_PIT_PATH == 'enabled'` | tests/impact/test_pit_study.py (26): TestBasePrice×6, TestSessionCount×3, TestPreEventBaseline×5, TestFailClosed×4, TestResolution×6, TestCutoffCategory×1, TestDefinitionIdentity×1; tests/scripts/test_build_pit_labels.py (10) incl. test_a_resolved_label_is_never_rewritten_when_prices_change, test_a_dry_run_writes_nothing_and_creates_no_table | NO (untracked) | IMPLEMENTED-OPT-IN | CONFIRMED (code) | pit_event_baselines is INSERT OR REPLACE on every run (pit_study.py:532, 556) with no revision log: NT-05. |
| Q4 | price-basis-v1 / price_candle_vintages: break kept aside, not recorded as coverage, benchmark checked; read guard + audit | scripts/cache_price_candles.py:96-130 (benchmark check), 301 (check_vintage), 359-375 (store_vintage -> price_candle_vintages), 398-423 (refresh_daily returns basis_break); src/marketdata/price_basis.py:56; src/data_access/price_cache_schema.py:109 | **write side DEFAULT** (pipeline.yml s04 when prices=true; cache_price_candles.yml:83); read guard only on opt-in paths (build_pit_labels.py:76; outcomes/pipeline.py:620 under v2) | tests/marketdata/test_price_basis.py (13): TestGuard×7, TestCacheDoesNotMixBases×6 (incl. test_the_break_is_not_recorded_as_coverage, test_the_benchmark_is_checked_too) | NO | IMPLEMENTED-TESTED-STATIC (write) / IMPLEMENTED-OPT-IN (read guard) | CONFIRMED (code) | Default legacy stages do not read the guard; on a break the main series stops advancing (documented; re-basing = OWNER DECISION). |
| Q5 | pit-features-v1 / all-numeric-v1 feature policies shared by training and scoring | src/modeling/dataset.py:57-58, 108-124 (pit_exclusion_reason), 183-186, 243-249 (applied only for the PIT label version) | pit-features-v1 **opt-in** (8b); default stage 8 = all-numeric-v1 | tests/scripts/test_train_walk_forward.py::TestPointInTimeTraining×7 (incl. test_the_point_in_time_dataset_admits_only_provably_known_features, test_a_point_in_time_model_is_served_the_features_it_was_trained_on, test_the_default_label_version_stays_legacy) | NO (untracked) | IMPLEMENTED-OPT-IN | CONFIRMED (code) | Default path keeps legacy phase-6 statistics and final fused state: NT-01. |
| Q6 | Outcome method v2 + outcome_measurement_revisions; settled rows immutable; additive columns | src/outcomes/measurement_v2.py (240-284 guard use); src/outcomes/pipeline.py:617-698 (v2 routing), 492-561 (save: settled never replaced, numbered revisions); src/data_access/outcome_schema.py:230; scripts/measure_outcomes.py:93 (--method-version, default v1), 99 (--no-aggregates) | v2 **opt-in**: pipeline.yml:270-274 s11b. Settled-row immutability in save() applies to the DEFAULT v1 path (s11) too | tests/outcomes/test_outcome_method_v2.py (32): TestReferenceAndHorizon×5, TestPendingAndInsufficient×5, TestBenchmarkLeg×2, TestForecastHorizon×7, TestModelAttribution×3, TestImmutability×5, TestReproducibility×3, TestSchema×2; tests/outcomes/test_leakage.py (premise changed) | NO | IMPLEMENTED-OPT-IN (v2) / IMPLEMENTED-TESTED-STATIC (immutability) | CONFIRMED (code) | Promoting v2 to aggregates = OWNER DECISION. |
| Q7 | walk-forward-v1 as the scheduled default; no fold -> unjudged model | src/modeling/walk_forward.py:86, 283-293 (purge, embargo), 348-373 (verify_fold), 468+ (run), 665-675 (final fit on resolved rows); scripts/train_models.py:452-555 (run_walk_forward), 570 (`--validation` default walk-forward), 597-601; src/data_access/walk_forward_schema.py:44-97 | **DEFAULT** (pipeline.yml s08 `train_models.py --apply`) and 8b | tests/modeling/test_walk_forward.py (37); tests/scripts/test_train_walk_forward.py (19) incl. TestWalkForwardIsTheScheduledDefault×7, TestInsufficientDataIsNeverAQualifiedModel×1; tests/scripts/test_train_models.py (premise -> `--validation single`) | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) | A default behaviour change of the scheduled stage, uncommitted, never run on real data or GitHub. |
| Q8 | eval-contract-v1 | src/modeling/evaluation.py:52 (+ module) | via walk-forward (default) | tests/modeling/test_walk_forward.py::TestMetrics×5, TestHonestVerdicts×6, TestUsefulness×2, TestOnePopulation×3 | NO (untracked) | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code: constant + call sites; formulas not re-derived) | |
| Q9 | M2-M5: one scoring population; regression baselines mean/zero; predict skips in-sample rows; shared PIT policy | src/modeling/engine.py (diff +36); src/modeling/inference.py:233-293 (`candidates` skips cutoffs in [train_start, train_end]; models without train_end still scored and counted no_train_end); scripts/predict.py:175-178 | default (s08, s09) | tests/scripts/test_train_walk_forward.py::TestAModelNeverPredictsItsOwnTrainingRows×2; tests/modeling/test_inference.py and test_model_quality_gate.py (not re-read) | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code) for inference; REPORTED for engine.evaluate | Models with no recorded train_end still score in-sample rows (documented fallback). |
| Q10 | pit-baseline-v1 isolated research baseline | scripts/run_pit_baseline.py:80 (version), 361-370 (`--source`, `--out`, `--source-authorized` required; no default DB) | manual only; no workflow references it | tests/scripts/test_run_pit_baseline.py (16): TestKnownAnswers×3, TestIsolation×6 (incl. test_the_protected_predictor_and_d20_never_exist_in_the_artifact), TestRefusals×4, TestWindowExclusionAndReproducibility×2, TestCommandLine×1 | NO (untracked) | IMPLEMENTED-OPT-IN | CONFIRMED (code) | Never run on real data (by design). |
| Q11 | Signals S1-S6 | src/signals/strategy.py:129 (directional_view), 145 (current_predictions); src/signals/validator.py:91, 193-201, 228; src/data_access/signal_repository.py:44, 125-158; src/signals/engine.py (history_conflict check, one transaction); scripts/generate_signals.py:306 | default (s10) | tests/signals/test_signal_output_consistency.py (20): TestCurrentPredictions×5, TestProbabilitiesAreNotReturns×4, TestSmallSampleCaveat×3, TestBornExpired×2, TestSignalHistory×3, TestSaveAndSupersedeAreOneTransaction×2, TestGenerationScriptSelection×1 | NO | IMPLEMENTED-TESTED-STATIC | CONFIRMED (code locations); test bodies judged by name | |
| Q12 | Opt-in steps 6b/8b/11b gated on `vars.QUANT_PIT_PATH == 'enabled'` | .github/workflows/pipeline.yml:199-203 (6b), 224-228 (8b; also needs s07 and s06b success), 270-274 (11b) | opt-in; all continue-on-error | the specific workflow-parsing test for these gates was not identified (NOT VERIFIED) | NO | IMPLEMENTED-OPT-IN | CONFIRMED (code) | Never run on GitHub (REPORTED). Variable state on GitHub not checked (no network). |
| Q13 | NYSE holiday table cached per year | src/marketdata/calendar.py (diff +22/-3) | default | not identified | NO | IMPLEMENTED-TESTED-STATIC | REPORTED | Not re-read. |

Summary Part 1: 23 claims checked (C1-C10, Q1-Q13). 15 IMPLEMENTED-TESTED-STATIC (C1-C9, Q1, Q7, Q8, Q9, Q11, Q13; plus the default halves of Q4 and Q6), 5 IMPLEMENTED-OPT-IN (Q2, Q3, Q5, Q10, Q12; plus the opt-in halves of Q4 and Q6), 1 PLAUSIBLE-DEFECT (C10 edge case, NT-03), 0 confirmed regressions of a claimed fix, 0 ABSENT. Q13 rests on REPORTED evidence only. None is committed at HEAD and none is deployed.

## NT-01 | Default scheduled training still learns from look-ahead inputs (legacy labels + all-numeric-v1)
- domain: N
- source_refs: 2026-11-12 §C2/§D ("look-ahead removed"); 2026-11-13 §2.1 L1-L3, §2.4 (pit-features-v1), §7, §8 owner decision 1
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/dataset.py:183-186, 219-228, 243-249; scripts/train_models.py:576-577 (default label version v1); .github/workflows/pipeline.yml:210-217 (s08 with no `--label-version`)
- quote: `if pit:` / `reason = pit_exclusion_reason(...)` (exclusions only for the PIT label version)
- failure_scenario: The scheduled stage 8 runs with label version v1 and feature policy all-numeric-v1. It admits `volatility.pre_volatility` and `liquidity.baseline_*_volume` (the 11-13 report itself says these include the event session, L2/L3), final fused-state features (TD-32) and phase-8 rows computed before the availability rule. It trains on legacy labels whose `price_before` can be the event-day close (L1). The C2 fix removed the leak from phase-8 candle features only. The default model, its walk-forward verdict, the predictions and the signals therefore still rest on leaked information.
- severity: S1
- root_cause_hint: The PIT path was added beside the legacy one as opt-in (CLAUDE.md versioning rule). Adoption is gated on QUANT_PIT_PATH.
- depends_on / downstream_effects: s09 predict, s10 signals, s11 outcomes, attribution and memory all consume the default model.
- owner_gate: OWNER DECISION: adopt the PIT path (set QUANT_PIT_PATH) and/or make the default stage refuse the legacy phase-6 and final-state features.
- proposed_fix: (options only) apply `pit_exclusion_reason` to the legacy label version as a new policy version; or switch the default to pit-session-v1 after a real-data baseline.
- closure_criterion: the default stage 8 dataset report shows a PIT feature policy, or the owner records acceptance of the legacy default.
- required_tests: dataset policy test for the default label version, asserting no phase-6/final-state feature in the design matrix.

## NT-02 | C6 purge is unreachable on the scheduled default path (superseded, not regressed)
- domain: N
- source_refs: 2026-11-12 §C6, §D ("Training-label purge -> train_models.py (stage 8)")
- status: IMPLEMENTED-TESTED-STATIC (documentation stale)
- evidence_label: CONFIRMED (code)
- evidence: scripts/train_models.py:570, 597-601, 635-650; src/modeling/walk_forward.py:283-293
- quote: `if args.validation == "walk-forward": return run_walk_forward(conn, args)`
- failure_scenario: None for correctness: walk-forward applies a stricter exact-resolution purge. The 11-12 report's wiring claim for C6 is stale. Anyone verifying C6 on stage 8 output finds no "Eliminate din antrenare" line.
- severity: S3
- root_cause_hint: The 11-13 mission changed the default after the 11-12 report.
- depends_on / downstream_effects: none
- owner_gate: none
- proposed_fix: record in the TD register (append-only) that C6 applies to `--validation single` only.
- closure_criterion: register entry exists.
- required_tests: existing test_training_label_purge + test_walk_forward TestTemporalRules.

## NT-03 | Publication retry can report a landed push as a lost CAS race (exit 4)
- domain: N
- source_refs: 2026-11-12 §C10
- status: PLAUSIBLE-DEFECT
- evidence_label: INFERENCE (code read; git behaviour reasoned, not executed)
- evidence: src/pipeline/db_publication.py:402-424
- quote: `if head == parent: raise PublicationError("push_refused", ...)` / `raise CasRejected("cas_rejected", ...)`
- failure_scenario: Attempt 1's push lands but its response is lost (transport error, so the loop continues). Before attempt 2, another writer pushes a commit on top of ours. Attempt 2 re-pushes `commit`, which is now an ancestor of the remote head, and git rejects it as non-fast-forward. The rejection branch then runs: head != parent, so CasRejected (exit 4) is raised without checking `self.contains(commit)`. The publication happened, but the job fails and reports "not published", and no state file is written for the dashboard commit or the durability check. The lost-response path at 418-420 only consults `contains` when every attempt failed by transport.
- severity: S2 (narrow race; fails loud, not silent)
- root_cause_hint: The rejection branch does not check `contains(commit)` before classifying the rejection.
- depends_on / downstream_effects: pipeline.yml:370 dashboard commit skipped; next-run verify-durability.
- owner_gate: none (code change), but no commit or deploy without the owner.
- proposed_fix: in the rejection branch, if `self.contains(commit)` return (accepted) before the head==parent / CAS classification.
- closure_criterion: a local bare-repo test where attempt 1 lands with a lost response, a second writer builds on it, attempt 2 is rejected, and the result is "published".
- required_tests: add to tests/scripts/test_publication_hardening.py::TestPushOutcomeFromTheRemote.

## NT-04 | Every claimed fix is uncommitted; workflows depend on untracked files
- domain: N
- source_refs: both reports ("local and uncommitted"); CLAUDE.md "deployed" definition
- status: CONFIRMED-DEFECT (integrity/process, not code)
- evidence_label: CONFIRMED (code) via `git status --porcelain`, `git diff --stat HEAD`
- evidence: modified workflows daily.yml:74,158; archive_articles.yml:81,151; pipeline.yml:123,139,366 call `scripts/db_publication.py`, which (with `src/pipeline/`) is untracked (`??`)
- quote: `run: python3 scripts/db_publication.py publish --repo ...`
- failure_scenario: A partial commit or PR that includes the modified workflows (or scripts importing new untracked modules: compute_features -> candle_availability, train_models -> modeling/dataset, walk_forward, outcomes/pipeline -> measurement_v2, price_basis) without the untracked files breaks every scheduled workflow at import or at the download step. The opposite partial commit leaves the fixes undeployed. The GitHub main branch today runs none of C1-C10 or the PIT work.
- severity: S2
- root_cause_hint: Multi-mission work accumulated in one working tree (193 entries).
- depends_on / downstream_effects: all items above; TD-35 B-1..B-3 prerequisites.
- owner_gate: OWNER DECISION: commit scope and sequence.
- proposed_fix: (options) a dependency-closed commit set; or a pre-commit static import check that every imported `src.`/`scripts.` module is tracked.
- closure_criterion: `git status` shows the dependency closure of each workflow tracked at one commit.
- required_tests: static import-closure check (AST) over workflow-invoked scripts.

## NT-05 | PIT pre-event baselines are rewritten on every run without a revision log
- domain: N
- source_refs: 2026-11-13 §2.1 ("A resolved label is immutable"), §2.4 (`*_pit` features)
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the behaviour; INFERENCE for the impact
- evidence: src/impact/pit_study.py:532-533, 556; src/modeling/dataset.py:127-140, 253-256
- quote: `baseline_sql = (f"INSERT OR REPLACE INTO pit_event_baselines ...` / `conn.execute(baseline_sql, baseline_row(study, stamp))`
- failure_scenario: The labels are protected by the immutability and revision rule, but the `*_pit` baseline features fed to PIT training are replaced unconditionally on each 6b run. For example, a later vintage or a re-fetch changes a pre-event bar. A walk-forward run then cannot be reproduced from the stored state, and no record shows the earlier value.
- severity: S3
- root_cause_hint: The immutability rule was applied to labels only.
- depends_on / downstream_effects: walk_forward run digests (Q7) for PIT runs.
- owner_gate: none
- proposed_fix: treat eligible baselines like resolved labels (keep and log the difference), or include the baseline inputs digest in the walk-forward dataset digest.
- closure_criterion: a test where a price change after the first build leaves the stored baseline unchanged or logged.
- required_tests: tests/scripts/test_build_pit_labels.py addition.

## NT-06 | CI on GitHub reads the protected D20 ledger on every push to main and every PR
- domain: N (test/CI)
- source_refs: CLAUDE.md protected data; docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md:16 (ledger "git-tracked"); docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:17; M01 AC-10.2
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code) + CONFIRMED (doc)
- evidence: .github/workflows/tests.yml:6-9 (on push main, pull_request) and :28 (`PYTHONPATH=src python -m unittest discover -s tests -t . -v`; committed at HEAD, last commit cf3d046); tests/research/test_protected_ledger.py:26-40 (setUp/tearDown open REAL_LEDGER = L.DEFAULT_LEDGER, no skip) and 175-181 (L.status on the real ledger); tests/research/test_research_integrity_25_9d.py:49-60 (LedgerSafeCase reads the real ledger bytes) and 617 (audit.ledger_state(L.DEFAULT_LEDGER)); tests/research/test_canonical_reference_integrity.py:493-512, 579-585 (audit.audit / negative_controls with no ledger_path; scripts/audit_research_integrity.py:560-561 and 747 default to L.DEFAULT_LEDGER and verify it)
- quote: `with open(REAL_LEDGER, "rb") as handle:` / `ledger_path: str = L.DEFAULT_LEDGER`
- failure_scenario: The checkout contains the git-tracked ledger. On every push and PR, the 61 ledger tests open, read, parse and hash-chain-verify research/protected_tests/ledger.jsonl on the GitHub runner, with `-v` output in the run logs. A failure message (for example the status dict at test_protected_ledger.py:179-181) can print registration fields. The reads do not consume the test, but they break the "never open" rule. A second path: verify_phases.yml (workflow_dispatch only; modified and uncommitted at :38) downloads the real production DB to data/marketlens.db and then runs `unittest discover -s . -p "test_*.py"`. The 144 protected-DB tests then stop skipping, because their guards are `os.path.exists`, and they read the production snapshot on the runner.
- severity: S0
- root_cause_hint: The ledger and DB guards are existence-based skips, and the CI suite is unrestricted.
- depends_on / downstream_effects: every test-verification plan; AC-10.2.
- owner_gate: OWNER DECISION (a CI change; auditors make no workflow edits).
- proposed_fix: (options) exclude the 17 modules or 219 IDs in CI; skip the ledger tests unless an explicit opt-in env var is set; point DEFAULT_LEDGER at a fixture under CI; remove the suite step from verify_phases.yml.
- closure_criterion: a static check shows that no CI-invoked test reaches L.DEFAULT_LEDGER or data/*.db, and the owner has changed and committed tests.yml and verify_phases.yml.
- required_tests: a static AST test over tests/ asserting no default-ledger call outside an opt-in guard.

## NT-07 | Protected-DB guards are "skip if absent", so the full suite reads protected DBs on any machine that holds them
- domain: N (test)
- status: CONFIRMED-DEFECT (a process hazard; documented in CLAUDE.md)
- evidence_label: CONFIRMED (code)
- evidence: tests/adaptive/test_corpus_recovery.py:32-33, 53-58 (`skipUnless(os.path.exists(SOURCE_DB))`, then `sqlite3.connect(f"file:{SOURCE_DB}?mode=ro")`); tests/adaptive/test_recovery_boundary.py:262-265 (`prepare_target(SOURCE_DB, SOURCE_DB)`, no guard); tests/adaptive/test_thesis_boundary.py:258-264 (opens data/marketlens.db and the capture DB when present, no skip decorator)
- failure_scenario: The protected files are present on this laptop (metadata only: data/marketlens.db 195,997,696 B, mtime 2026-09-11T08:21:56Z; marketlens_corpus_v2.db 205,807,616 B, 2026-10-04T16:55:40Z; ledger 633 B, 2026-09-14T09:08:36Z). Here, `unittest discover -s tests -t .` opens both DBs read-only (144 tests) and the ledger (61 tests). test_recovery_boundary passes the real path to code that could open it writable before it raises.
- severity: S0
- owner_gate: OWNER DECISION
- proposed_fix: (options) invert the guards to an explicit opt-in (env flag) instead of file existence.
- closure_criterion: a full-suite static model shows 0 protected touches without the opt-in flag.
- required_tests: the same static check as NT-06.

## Protected-touching test modules
Re-verified from test source, not from the earlier JSON alone. "flagged / total" = flagged IDs / static tests in the module. Categories: A protected DB, B D20 ledger, C IBKR gateway, D capture DB (conditional).

| module | flagged / total | how it touches | file:line | guard/skip | category |
|---|---|---|---|---|---|
| tests/adaptive/test_corpus_recovery.py | 36 / 71 | opens data/marketlens.db and data/marketlens_corpus_v2.db `mode=ro` | :32-33, 58, 149, 160, 225, 308, 380 | class/method skipUnless(os.path.exists) :53, 147, 158, 220, 303 | A |
| tests/adaptive/test_dynamic_universe.py | 1 / 45 | real_corpus_path -> data/marketlens.db `mode=ro` | :598-608; market_fixture.py:179-181 | skipUnless(has_real_corpus) | A |
| tests/adaptive/test_event_boundary.py | 7 / 37 | RESEARCH_DB = data/marketlens.db `mode=ro` (TestRealCorpus); subprocess `adaptive_event_reassessment.py --real` (default --db data/marketlens.db: script :75, 413, 425) | :43, 392-442, 471-480 | skipUnless(exists) :392, :471 | A |
| tests/adaptive/test_f6b_frozen_experiment.py | 23 / 59 | corpus_v2 `mode=ro`; production snapshot | :35-36, 77, 98, 277, 295, 350, 648-650 | skipUnless(exists) | A |
| tests/adaptive/test_f6c_calibration.py | 16 / 71 | corpus_v2 and production `mode=ro` | :43-44, 529, 543, 743-745 | skipUnless(exists) | A |
| tests/adaptive/test_f6d_feature_information.py | 8 / 63 | corpus_v2 and production `mode=ro` | :40-41, 338, 651-653 | skipUnless(exists) | A |
| tests/adaptive/test_freshness_and_legacy.py | 1 / 22 | getmtime of data/capture/intraday_capture.db around a subprocess of adaptive_status.py (which opens no DB) | :194-202 | `if os.path.exists` (no skip) | D (metadata only) |
| tests/adaptive/test_market_data_boundary.py | 13 / 37 | reads the capture DB; subprocess adaptive_market_data.py (default --db = capture DB, script :47, 203); `validate_market_data_billing.py --execute` (IBKR transport per the earlier review; not re-read) | :34, 88, 293, 315-332 | class skipUnless(CAPTURE_DB) :88, :293 | D×10, C×3 (TestDiagnosticIsReadOnly) |
| tests/adaptive/test_recovery_boundary.py | 2 / 30 | prepare_target(SOURCE_DB, SOURCE_DB) with the real path; build_plan(SOURCE_DB) | :262-265 (no guard); :386-390 (skipTest if absent) | partial | A |
| tests/adaptive/test_research_discipline.py | 5 / 33 | RESEARCH_DB | :31, 230-274 | skipUnless(exists) | A |
| tests/adaptive/test_research_snapshot_integrity.py | 23 / 55 | production + corpus_v2 | :40-41, 107-465 | skipUnless(exists) | A |
| tests/adaptive/test_sample_adequacy.py | 8 / 24 | RESEARCH_DB | :27, 151 | class skipUnless | A |
| tests/adaptive/test_signal_boundary.py | 14 / 40 | RESEARCH_DB | :41, 154, 303, 413, 430 | skipUnless(exists) | A |
| tests/adaptive/test_thesis_boundary.py | 1 / 25 | opens data/marketlens.db and the capture DB `mode=ro` | :258-264 | `if not exists: continue` (no skip) | A (+D) |
| tests/research/test_canonical_reference_integrity.py | 13 / 42 | audit.audit / negative_controls with the default ledger_path (real ledger) | :493-512, 579-585 | **none** | B |
| tests/research/test_protected_ledger.py | 13 / 13 | setUp/tearDown read the real ledger; TestTheRealLedger calls L.status(real) | :26-40, 175-181 | **none** | B |
| tests/research/test_research_integrity_25_9d.py | 35 / 39 | LedgerSafeCase reads the real ledger; ledger_state(DEFAULT_LEDGER) | :49-60, classes 92-582, 617 | **none** | B |

Totals: 17 modules, 219 IDs = A 144 + B 61 + C 3 + D 11. These were tallied from flagged_tests_v2.json by module and category, with the classes and lines spot-read above. The JSON's own `flagged_ids_not_matched` list is empty. The C/D split of test_market_data_boundary comes from the JSON (REPORTED); only the class guard at :293 was confirmed.

## Ledger tests and CI
- The 61 ledger tests (count REPORTED from the JSON; classes CONFIRMED in source):
  - test_protected_ledger: TestLedgerIntegrity 7, TestOpenOnce 5, TestTheRealLedger 1.
  - test_research_integrity_25_9d: TestResearchCacheCases 9, TestProtectedWindows 8, TestComparisonsAreDistinctLooks 4, TestIntegrityCommand 4, TestReclaimRace 3, TestChallengerCacheContents 2, TestContentBoundary 2, TestTheRecordedCutoffIsABound 2, TestRetryIsNotNewEvidence 1.
  - test_canonical_reference_integrity: ReportIntegration 8, ReadOnlyBehaviour 3, NegativeControlsStillPass 2.
- They read the REAL path (src/research/protected_ledger.py:39 DEFAULT_LEDGER) with no skip. Most of them use a temporary ledger for the operation under test and read the real file only to assert that it is unchanged.
- CI: .github/workflows/tests.yml (committed, unchanged) runs on `push: main` and `pull_request` with `PYTHONPATH=src python -m unittest discover -s tests -t . -v`. The ledger is git-tracked (doc), so the runner's checkout contains it. **CI on GitHub touches the protected ledger: CONFIRMED (code + doc)** (NT-06).
- On CI, data/*.db and data/capture/ are gitignored (.gitignore:5, 13, 31), so the A and D tests skip there. The exception is verify_phases.yml (manual dispatch), which downloads the production DB first (NT-06).
- The only other workflow that runs unittest is verify_phases.yml:38. No workflow runs pytest.
- Not checked: whether past GitHub runs executed these tests (no network).

## Hermetic spot-checks
Method: a text scan of every non-flagged test file (scan_defaults.py) for protected literals, `"data"` joins, DEFAULT_DB/LEDGER names, subprocess calls and `main()` or `sys.argv` call sites, then a targeted line-range read of each hit. 19+ modules checked:

| module | finding |
|---|---|
| tests/adaptive/test_allocation_boundary.py:320-352 | subprocess adaptive_allocation.py with `--db` set to a temp fixture (the script's default would be data/marketlens.db, :61, :105): hermetic |
| tests/adaptive/test_universe_persistence.py:244-268 | same pattern, `--db` fixture: hermetic |
| tests/adaptive/test_event_boundary.py:453-467 (unflagged test) | `--scenario all --json` with no --db; the script opens a DB only in real_pass under `--real` (:425-426): hermetic |
| tests/capture/test_capture_failures_25_9g.py:276-292 | run_capture.main with a temp `--db`; "marketlens.db" is only a temp filename: hermetic |
| tests/data_access/test_article_archive.py:82-90 | path-string arithmetic only, no open: hermetic |
| tests/scripts/test_archive_aware_scanning.py:84-88, 182-196 | temp DB; main() with parse_args patched to raise before any open: hermetic |
| tests/scripts/test_archive_durability.py:49-53 | temp DB and archives: hermetic |
| tests/scripts/test_compute_features_archive.py:166-172 | sys.argv with a temp `--db`: hermetic |
| tests/scripts/test_event_retention.py:771-795, 895-912 | populate main with a temp `--db`: hermetic |
| tests/scripts/test_td35_scope_b_publication.py:195-199, 514-531 | temp `--db`, local `--store dir:`, local git; no gh, no network: hermetic |
| tests/scripts/test_train_walk_forward.py:30-44 | run() always injects `--db`: hermetic |
| tests/scripts/test_run_pit_baseline.py:212-224 | temp `--source` and `--out`: hermetic |
| tests/scripts/test_training_label_purge.py:86-92 | an inspect.getsource ordering check (weak: asserts text order, not behaviour): hermetic |
| tests/scripts/test_run_execution_risk_verdict.py | in-process function calls; no DB path, no broker: hermetic |
| tests/scripts/{test_build_pit_labels, test_pipeline_fail_closed, test_feature_point_in_time, test_train_models, test_fuse_events, test_cache_price_candles}.py | every argv construction includes `--db` (scan): hermetic |
| tests/research/test_td29_td30_remediation.py:140, 242 | temp ledger paths: hermetic |
| tests/impact/test_label_readiness.py:96-104 | passes a temp ledger to evaluate_readiness: hermetic |
| tests/scripts/test_validate_d20_reversal.py:133, 143 | in-memory SQLite; no open_once or ledger call: hermetic |

A grep for zero-argument default calls (L.status/verify/read, NewsDatabase(), negative_controls(), evaluate_readiness()) found defaults only inside the flagged modules. **Hermetic misclassifications found: 0.** Limitation: src modules that might open a default path at import time were not traced transitively (INFERENCE that there are none; the earlier model's `defaults` map lists only the ledger, corpus_v2 and capture functions).

## Test counts per package
Method: a static AST count, with no imports. A test is a `test*` method of a class deriving from unittest.TestCase directly, through an in-module base, or through an imported base. Inherited in-module methods are counted per subclass. Result: **228 modules, 6,639 tests**, identical per module to the earlier suite_model.json (0 modules only in the model, 0 only now, 0 per-module differences). **No new test files** since that model.

| package | modules | tests |
|---|---|---|
| (tests root) | 45 | 699 |
| adaptive | 25 | 1,124 |
| attribution | 3 | 134 |
| autoresearch | 3 | 132 |
| backtest | 10 | 300 |
| capture | 4 | 146 |
| challengers | 2 | 90 |
| data_access | 6 | 145 |
| domain | 1 | 26 |
| entities | 3 | 84 |
| events | 5 | 193 |
| execution | 10 | 460 |
| experiments | 3 | 83 |
| features | 2 | 120 |
| fusion | 2 | 47 |
| impact | 6 | 163 |
| marketdata | 5 | 94 |
| memory | 2 | 92 |
| modeling | 8 | 262 |
| news | 4 | 107 |
| outcomes | 6 | 179 |
| paper | 8 | 314 |
| pointintime | 1 | 34 |
| portfolio | 9 | 273 |
| providers | 1 | 23 |
| research | 8 | 326 |
| scripts | 31 | 594 |
| signals | 7 | 153 |
| trading | 8 | 242 |

The claimed-fix test counts re-derive statically and match the reports:
- 11-12 §G (total 71): archive_durability 12, feature_point_in_time 9, measurement_correctness 13, pipeline_fail_closed 6, training_label_purge 7, supersession_order 4, run_execution_risk_verdict 4, event_hydration_order 4, publication_hardening 12.
- 11-13 §5 (total 173): pit_study 26, price_basis 13, build_pit_labels 10, outcome_method_v2 32, walk_forward 37, train_walk_forward 19, signal_output_consistency 20, run_pit_baseline 16.

## Verification options
Options only. No runner is designed or built here (C1-C4 are frozen by the owner).
1. A separate machine or fresh runner holding no data/*.db, data/capture/ or research/protected_tests/. Note: because the ledger is git-tracked, a plain checkout still contains it, so the path must be removed or skipped there.
2. A disposable copy of the repository on this laptop that excludes data/, research/protected_tests/ and .git (.git holds the ledger object), running only an explicit list of hermetic modules, for example the 17 claimed-fix test modules above.
3. Owner-run: the owner runs a named module list and reports the command, count and skips.
4. Exclusion of the 219 IDs or the 17 modules, combined with option 1 or 2. The 61 B tests cannot pass without a ledger present, so they need a fixture ledger or a skip.
5. New hermetic tests run as single modules inside option 2's copy. This still executes project code, so it needs the owner's explicit go-ahead.

## Not verifiable
- Every test result: nothing was run (by instruction). All test statuses are static (the test source exists, and its assertions were judged from names and line ranges).
- GitHub behaviour: whether past tests.yml or verify_phases.yml runs exposed ledger content in logs, the value of QUANT_PIT_PATH, and whether the reordered archive/publish steps work on GitHub (no network).
- The C category (validate_market_data_billing.py transport) was not re-read beyond the test call site (REPORTED).
- Whether pit-session-v1 is unchanged relative to the protected D20 design, and D20 window exclusion: PROTECTED/INACCESSIBLE.
- How many production rows the fixes affect (outcomes, features, labels): PROTECTED/INACCESSIBLE.
- The Q13 holiday cache and the eval-contract metric formulas were not re-derived.

## Helper scripts and integrity
`...\scratchpad\m01\tmp_nt\scan_tests.py` (AST test listing and counts) and `scan_defaults.py` (text scan), with outputs hits.txt and per_mod.json. Both ran with `python -I` and are deleted at the end. Repository working tree: 193 porcelain entries (excluding data/ and protected paths) at the start and at the end. No repository file was modified.
