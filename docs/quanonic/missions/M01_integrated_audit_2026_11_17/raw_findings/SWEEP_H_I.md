# Findings H+I

Auditor: M01 Domain H (predictions, signals) + Domain I (outcomes, attribution, memory, experiments,
challengers, autoresearch, adaptive). Working tree audited at HEAD f224abc (branch
fix-historical-retention) plus ~190 uncommitted modifications. Nothing was executed; no test was run.
All statuses are static (code + test SOURCE read). (Written incrementally; sweep resumed after an
interruption on 2026-11-18.)

## Files read

- docs/quanonic/SIGNALS_OUTCOMES_AND_ATTRIBUTION.md (full), docs/quanonic/EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md (full)
- docs/TECHNICAL_DEBT_REGISTER.md (headings; lines 355-381 TD-16; 5215-5316 latest two entries)
- src/signals/strategy.py (1-456), src/signals/validator.py (1-246), src/signals/engine.py (1-280)
- src/data_access/signal_repository.py (1-338), src/data_access/signal_schema.py (55-160)
- scripts/generate_signals.py (1-352), scripts/predict.py (1-211)
- src/modeling/inference.py (1-481), src/modeling/engine.py (280-345)
- src/portfolio/constraints.py (145-160), src/trading/loop.py (655-675, 1275-1300)
- scripts/measure_outcomes.py (1-224); src/outcomes/pipeline.py (1-720); src/outcomes/measurement.py (97-191, 384-395); src/outcomes/measurement_v2.py (205-236, 426-485 + outline)
- src/attribution/pipeline.py (1-160, 315-345, 398-548); src/attribution/engine.py (268-300); src/data_access/attribution_schema.py (86-93); scripts/attribute_errors.py (60-160); src/dashboard.py (284-360, 405-416)
- src/memory/experience.py (15-50, 88-135, 161-182, 208-410); src/memory/patterns.py (404-426); src/memory/retrieval.py (295-330); src/domain/memory_models.py (337-345, 354-379, 510-515)
- src/experiments/engine.py (96-148, 160-300, 336-356, 425-460); src/domain/experiment_models.py (439-464)
- src/challengers/evaluation.py (73-104, 352-412 + outline); src/domain/challenger_models.py (715-735); src/domain/autoresearch_models.py (670-710 grep)
- src/autoresearch/governance.py (69-135, 173-208, 260-292); scripts/run_research.py (flags)
- src/modeling/promotion.py (1-60, 160-197 + outline); src/adaptive/flags.py (1-120); scripts/adaptive_allocation.py (160-215)
- scripts/evaluate_signals.py (1-40, 88-135); .github/workflows/pipeline.yml (255-345)
- greps (no protected paths): tests/signals, tests/outcomes, write statements in src/memory|experiments|challengers|autoresearch|adaptive, imports of execution modules

## Mandatory check coverage

See the final table near the end of this file ("Mandatory check coverage (final)").

## HI-01 | One current prediction per specification and horizon
- domain: H
- source_refs: 2026-11-13 report "Signals" fixes; TD register 2026-11-12 "predictions from every historical model are averaged per row"
- status: RESOLVED-SINCE-REPORT
- evidence_label: CONFIRMED (code)
- evidence: src/signals/strategy.py:145-193; scripts/generate_signals.py:155-175
- quote: `wanted = f"d{int(horizon_days)}." if horizon_days else None` / `if rank(prediction) > rank(newest[key]):`
- failure_scenario: n/a for the main path (newest trained model per model_qualified_id kept; ties by predicted_at then prediction_id). Residual fail-open edges recorded separately as HI-12.
- severity: S1 (original defect); residual S2 (HI-12)
- root_cause_hint: every pipeline run adds a refit prediction per observation.
- depends_on / downstream_effects: agreement (classify_agreement counts distinct specs), confidence, expected_return.
- owner_gate: none
- proposed_fix: none for the main path.
- closure_criterion: test proving refits collapse to one per spec and other-horizon models are excluded (see test coverage note at end of H section).
- required_tests: synthetic predictions list with 3 refits of one spec + 1 other-horizon model; assert kept == newest only, counts == {superseded_refit:2, other_horizon:1}.

## HI-02 | P(up) - 0.5 is used for direction only; classifier-only candidates can never pass (strength None)
- domain: H
- source_refs: mandatory check "P(up)-0.5 as signal strength"
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/signals/strategy.py:129-142, 381-397; src/signals/validator.py:157-164
- quote: `returns = [c for c in usable if c.probability_up is None]` / `strength = normalize_strength(combined, scale)` / `if normalized_strength is None: reasons.append(SuppressionReason.BELOW_STRENGTH_THRESHOLD)`
- failure_scenario: a candidate whose only usable contributions are logistic (probability_up set) gets combined=None -> strength None; direction is LONG/SHORT from mean(P(up)-0.5) -> validator always appends BELOW_STRENGTH_THRESHOLD. A classifier-only specification (e.g. walk-forward challenger `logistic_l2`) can never yield an ACTIVE signal, regardless of P(up). In mixed ridge+logistic sets, direction comes from the ridge mean only (line 396); the classifier votes only via agreement. P(up)-0.5 is never used as strength.
- severity: S2
- root_cause_hint: strength is defined only for return forecasts; no strength mapping exists for probabilistic views.
- depends_on / downstream_effects: HI-05 (confidence for mixed sets comes only from the classifier's confidence).
- owner_gate: OWNER DECISION — whether classifier views may form signals and with which strength mapping.
- proposed_fix: either document that classifier-only signals are always suppressed (and add a distinct suppression reason such as `no_return_forecast`) or define a versioned strength for probabilistic views (new strategy version).
- closure_criterion: explicit, tested behaviour for classifier-only candidates with a named reason.
- required_tests: candidate with one logistic contribution P(up)=0.9 -> assert status and suppression reason; mixed ridge(-0.02)+logistic(0.9) -> assert documented direction.

## HI-03 | Probabilities excluded from expected return
- domain: H
- source_refs: 2026-11-13 report (S2 "0.55 and +0.01 averaged into 28 %")
- status: RESOLVED-SINCE-REPORT
- evidence_label: CONFIRMED (code)
- evidence: src/signals/strategy.py:376-386
- quote: `#: ONLY RETURN FORECASTS ENTER THE EXPECTED RETURN.`
- failure_scenario: n/a. Side gap: `Signal.probability_up` is copied from `candidate.probability_up` (validator.py:220), but MLDirectionalStrategy never sets probability_up on the candidate (strategy.py:426-455) -> the signals.probability_up column is always NULL even when a classifier contributed (contribution rows do carry it). S3.
- severity: S3 (residual)
- root_cause_hint: candidate-level field never populated.
- depends_on / downstream_effects: any consumer reading signals.probability_up.
- owner_gate: none
- proposed_fix: populate candidate.probability_up (e.g. mean P(up) of classifier contributions) or drop the column from the signal contract.
- closure_criterion: field populated or removed, with a test.
- required_tests: logistic contribution -> stored signal row has non-NULL probability_up (temp DB).

## HI-04 | signal_id and identity hash use different version fields; strategy configuration version is lost
- domain: H
- source_refs: TD register 2026-11-12 "signal_id and the identity hash use different version fields (latent)"; 2026-11-13 "a different claim can no longer overwrite a stored signal id"
- status: CONFIRMED-DEFECT (overwrite half RESOLVED-SINCE-REPORT; mismatch itself remains)
- evidence_label: CONFIRMED (code)
- evidence: src/signals/strategy.py:322-330; src/signals/validator.py:100-105, 231; src/signals/engine.py:108-113, 173-189; src/data_access/signal_repository.py:118-160
- quote: `raw = (f"{self.strategy_id}|{self.version}|{self.definition.configuration_version}"` / `signal.provenance.configuration_version = config.version` / `p.configuration_version or "v1", signal.instrument_id,`
- failure_scenario: (a) The strategy's configuration_version (e.g. a changed strength_scale) feeds candidate_id -> signal_id, but the validator overwrites provenance.configuration_version with the VALIDATOR config version, which feeds the identity hash. If STRATEGY.configuration_version moves v1->v2 while ValidationConfig stays "v1", the identity hash is unchanged -> find_by_identity returns the old signal -> the new configuration's claim for an already-seen cutoff is silently counted as a duplicate and never stored. (b) If only the validator version changes, signal_id is unchanged but the identity differs -> history_conflict -> not written (counted duplicates_skipped/history_conflicts). (c) The strategy's own configuration_version is not stored on any signal row (the column holds the validator version), so stored signals cannot be traced to the strategy parameters that produced them. INSERT OR REPLACE history loss (save, line 162) is now guarded by SignalHistoryConflict (lines 125-160): RESOLVED for overwrite.
- severity: S2
- root_cause_hint: one provenance field reused for two different version concepts.
- depends_on / downstream_effects: signal_outcomes/evaluate_signals, attribution and memory that group by configuration_version.
- owner_gate: none (new field = additive schema change; owner approves schema changes)
- proposed_fix: add `validation_config_version` as a separate additive column; keep provenance.configuration_version = strategy configuration; derive signal_id and identity from the same tuple (new identity version beside the old; never rewrite stored hashes).
- closure_criterion: signal_id and identity derived from identical inputs; both versions stored; test for (a) and (b).
- required_tests: temp DB; generate with strategy cfg v1, then cfg v2 same cutoff -> assert second claim is stored (not a duplicate); validator v2 same cutoff -> assert behaviour documented.

## HI-05 | Confidence ceiling vs downstream 0.40 floor: a single-specification regression signal can never be sized
- domain: H
- source_refs: mandatory check; src/trading/loop.py comment "all four eligible signals carry confidence 0.30"
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code); production value REPORTED (code comment)
- evidence: src/signals/strategy.py:110-126, 196-229, 387-400; src/modeling/engine.py:311-329; src/signals/validator.py:72; src/portfolio/constraints.py:149-157; src/trading/loop.py:655-668
- quote: `base = 0.5 if model_confidence is None else ...` / `if len(distinct_specifications) < 2: return AgreementState.INSUFFICIENT_EVIDENCE` / `min_value=0.40,`
- failure_scenario: Ridge (regression) predictions carry confidence=None (engine.py only sets confidence for LOGISTIC_REGRESSION) -> base 0.5. predict.py scores with ONE selected model per label -> one specification -> INSUFFICIENT_EVIDENCE factor 0.6. Ceiling = 0.5 x quality x 0.6 x sample: high 0.30, medium 0.24, low 0.15; small-sample halves again. Generation floor 0.25 passes only "high"-quality, non-small-sample signals (0.30); the HARD portfolio floor 0.40 rejects every one of them. Only >=2 agreeing distinct specs (0.50) or a classifier contribution (base = classifier confidence) can exceed 0.40 — and classifier-only candidates are always suppressed (HI-02). Units: for regression models confidence carries no model information at all (constant 0.5 placeholder x data-quality x agreement).
- severity: S2
- root_cause_hint: confidence formula and floors versioned independently; no reconciliation.
- depends_on / downstream_effects: portfolio sizing, trading loop, paper sessions (no signal can add exposure).
- owner_gate: OWNER DECISION (thresholds / confidence definition); do not tune on outcomes.
- proposed_fix: document the reachable confidence set per model family; decide whether regression models need an uncertainty source (e.g. walk-forward residual dispersion) as a new strategy version.
- closure_criterion: a table of reachable confidence values per (family, #specs, quality) in docs plus a test asserting the ceiling.
- required_tests: compute_confidence(None,'high',INSUFFICIENT_EVIDENCE) == 0.30; medium -> 0.24 < 0.25.

## HI-06 | Stale-at-birth suppression
- domain: H
- source_refs: 2026-11-13 report (S4)
- status: RESOLVED-SINCE-REPORT
- evidence_label: CONFIRMED (code)
- evidence: src/signals/validator.py:198-209, 226-228
- quote: `if (valid_from + timedelta(days=config.validity_days) <= moment`
- failure_scenario: n/a (validity 5 d from cutoff < freshness 7 d is now handled).
- severity: S2 (original)
- root_cause_hint: validity and freshness windows differ.
- depends_on / downstream_effects: superseding (a suppressed signal does not supersede).
- owner_gate: none
- proposed_fix: none
- closure_criterion: test present (see test note).
- required_tests: cutoff = now - 6 d -> STALE_PREDICTION, not ACTIVE.

## HI-07 | --allow-small-sample keeps the caveat and the confidence halving
- domain: H
- source_refs: TD 2026-11-12 "--allow-small-sample removes the caveat"; 2026-11-13 fix
- status: RESOLVED-SINCE-REPORT
- evidence_label: CONFIRMED (code)
- evidence: scripts/generate_signals.py:297-307; src/signals/validator.py:88-91, 192-196; src/signals/strategy.py:418-419
- quote: `suppress_on_small_sample=not args.allow_small_sample,`
- failure_scenario: n/a. Note: the flag is per trained model with ANY small_sample=1 evaluation (generate_signals.py:89-94), and the validator detects it by substring "small-sample" in caveats (validator.py:193-194) — a fragile text coupling (S3).
- severity: S3 (residual)
- root_cause_hint: suppression keyed on caveat text instead of a structured flag.
- depends_on / downstream_effects: HI-05 (halved confidence).
- owner_gate: none
- proposed_fix: carry a structured `small_sample_evidence` flag in candidate metadata.
- closure_criterion: validator reads a structured flag; test.
- required_tests: context.small_sample_evidence=True with suppress off -> ACTIVE possible, caveat present, confidence halved.

## HI-08 | Save and supersede in one transaction
- domain: H
- source_refs: TD 2026-11-12 "save and supersede are separate commits"
- status: RESOLVED-SINCE-REPORT
- evidence_label: CONFIRMED (code)
- evidence: src/signals/engine.py:211-226; src/data_access/signal_repository.py:137-160, 284-293
- quote: `self.repository.save(signal, commit=False)` / `conn.commit()` / `except Exception: conn.rollback()`
- failure_scenario: n/a. Note: `expire_stale` (engine.py:278-280) commits separately after the batch; acceptable.
- severity: S2 (original)
- root_cause_hint: —
- depends_on / downstream_effects: —
- owner_gate: none
- proposed_fix: none
- closure_criterion: test present (see test note).
- required_tests: monkeypatched supersede raising -> no new signal row persisted.

## HI-09 | SignalEngine late-signal fix (C7) — verified; equal-cutoff gap remains
- domain: H
- source_refs: 2026-11-12 report §C7
- status: RESOLVED-SINCE-REPORT (C7) + PLAUSIBLE-DEFECT (equal cutoff)
- evidence_label: CONFIRMED (code)
- evidence: src/signals/engine.py:115-160, 205-231
- quote: `AND source_information_cutoff < ?` / `AND source_information_cutoff > ?`
- failure_scenario: C7 verified: a signal older than an ACTIVE one is stored and immediately superseded by it. Gap: both lookups are strict and keyed on strategy_id only (not version). Two ACTIVE signals of the same strategy and instrument with the SAME cutoff (e.g. strategy_version v1 and v2, or two observations of one instrument sharing a cutoff — distinct observations/events at the same timestamp) are neither older nor newer -> both stay ACTIVE, possibly in opposite directions. Comparison is also lexical on ISO strings; mixed offsets (+00:00 vs Z or other offsets) would mis-order.
- severity: S2
- root_cause_hint: strict inequality; no tie rule.
- depends_on / downstream_effects: portfolio sees two live views.
- owner_gate: none
- proposed_fix: define a tie rule (e.g. same cutoff -> later created supersedes earlier, recorded) and normalise cutoffs to UTC before comparison.
- closure_criterion: invariant test "at most one ACTIVE per (strategy_id, instrument_id)".
- required_tests: two non-suppressed candidates, same instrument, same cutoff, different observation -> assert one ACTIVE.

## HI-10 | Experimental predictions are not marked as such when persisted; signals consume them without a flag
- domain: H
- source_refs: scripts/predict.py docstring "Everything produced is marked experimental"
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/predict.py:98-102, 161-168, 201; src/modeling/inference.py:120-128, 445-481; scripts/generate_signals.py:124-132
- quote: `help="... Everything produced is marked experimental."` / `INSERT OR REPLACE INTO predictions (prediction_id, trained_model_id, ...` (no experimental column) / `FROM predictions p ORDER BY p.information_cutoff DESC`
- failure_scenario: `--experimental` sets only `ScoringReport.is_experimental` (printed). save_predictions writes no flag; the predictions schema has no such column (grep of model_schema.py for "experimental": no hit). generate_signals reads every prediction with no model-status filter, so a signal built from an unpromoted model is indistinguishable in `signals` from one built from an ACTIVE model, unless a consumer re-joins trained_models.status at read time (status can change later, so the decision-time state is lost).
- severity: S2
- root_cause_hint: experimental status lives only in a transient report.
- depends_on / downstream_effects: signals, dashboard, outcomes, attribution, memory.
- owner_gate: none (additive column needs owner approval of schema change)
- proposed_fix: record model status/selection policy at prediction time (additive column) and propagate to signal provenance.
- closure_criterion: stored prediction and signal rows carry decision-time model status; test.
- required_tests: temp DB; score with EXPERIMENTAL policy -> stored row flagged; signal provenance flagged.

## HI-11 | signals_as_of returns current lifecycle status and later backfills
- domain: H
- source_refs: new
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code); impact INFERENCE
- evidence: src/data_access/signal_repository.py:284-338
- quote: `WHERE source_information_cutoff IS NOT NULL AND source_information_cutoff <= ?`
- failure_scenario: "What the system believed at a past moment" ignores created_at and returns the CURRENT status (supersede/expire mutate status in place, lines 284-308). A replay at T includes signals generated after T by a backfill and shows them SUPERSEDED/EXPIRED although they were ACTIVE at T. Any backtest/replay using it is not a faithful as-of reconstruction.
- severity: S3 (S1 if a backtest consumes it — not verified)
- root_cause_hint: no status history table.
- depends_on / downstream_effects: replay/backtest consumers (not traced in this sweep).
- owner_gate: none
- proposed_fix: add created_at <= moment option and a status-transition log; derive as-of status from it.
- closure_criterion: as-of query returns status at T.
- required_tests: signal created, superseded later -> signals_as_of(before supersession) shows ACTIVE.

## HI-12 | current_predictions horizon filter fails open on unknown label/spec
- domain: H
- source_refs: new
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/signals/strategy.py:177-185; scripts/generate_signals.py:97-105
- quote: `if wanted and label and not label.startswith(wanted):` / `kept.append(prediction)  # cannot be shown to duplicate anything`
- failure_scenario: a prediction whose trained_models row is missing or has NULL label_name passes the horizon filter (label ""), and a prediction with empty model_qualified_id is always kept; both then enter the expected-return mean. Contradicts the project's fail-closed rule. The label prefix also does not distinguish label_version (legacy vs pit-session-v1) — `d5.` models of both label versions are mixed as one specification only if their qualified ids collide; otherwise both vote as distinct specs and can lift agreement (HI-05).
- severity: S2
- root_cause_hint: fail-open default for missing metadata.
- depends_on / downstream_effects: HI-05 agreement factor.
- owner_gate: none
- proposed_fix: exclude with a named reason (`unknown_horizon`, `unknown_specification`) and count it.
- closure_criterion: tests for both edges.
- required_tests: prediction with unknown trained_model_id -> excluded with reason.

### Test-source note for Domain H (tests were NOT run)
Test SOURCE exists for HI-01, HI-03, HI-06, HI-07, HI-08: `tests/signals/test_signal_output_consistency.py`
(test names read: `test_only_the_most_recently_trained_refit_of_a_specification_speaks`,
`test_a_probability_never_enters_the_expected_return`, `test_classifiers_alone_give_a_direction_but_claim_no_return`,
`test_allowing_small_samples_keeps_the_caveat_and_the_confidence_penalty`,
`test_a_signal_whose_validity_is_already_over_is_not_issued`, `test_a_stored_signal_is_never_replaced_by_a_different_claim`,
`test_a_failed_supersession_leaves_no_second_active_signal`, `test_load_contexts_keeps_one_prediction_per_specification`)
and for HI-09 (C7): `tests/signals/test_supersession_order.py`. These items therefore also qualify as
IMPLEMENTED-TESTED-STATIC for the fixed behaviour. No test source found for the residual gaps HI-02 (classifier-only
"claims no return" is tested, "never ACTIVE" is not), HI-04 (a)/(c), HI-05, HI-09 equal-cutoff, HI-10, HI-11, HI-12
(INFERENCE from test names; test bodies not read in full).

## HI-13 | Outcome method v1 remains the scheduled default; v2 opt-in and gated
- domain: I
- source_refs: 2026-11-13 report; docs SIGNALS_OUTCOMES §2.1
- status: IMPLEMENTED-OPT-IN
- evidence_label: CONFIRMED (code)
- evidence: src/domain/outcome_models.py:69, 89; scripts/measure_outcomes.py:93-98; .github/workflows/pipeline.yml:261-274
- quote: `OUTCOME_METHOD_VERSION = "v1"` / `if: vars.QUANT_PIT_PATH == 'enabled'` / `--method-version v2 --no-aggregates`
- failure_scenario: every scheduled consumer (aggregates, attribution step 12, memory step 13, dashboard) reads v1, whose errors are HI-14. v2 is implemented, not deployed (uncommitted; gated by a repo variable).
- severity: S1 (research correctness of everything downstream while v1 is the default)
- root_cause_hint: owner decision pending.
- depends_on / downstream_effects: HI-14, HI-17, HI-18, HI-19, memory, experiments, autoresearch.
- owner_gate: OWNER DECISION — adopt outcome v2 for aggregates/attribution/memory; enable QUANT_PIT_PATH.
- proposed_fix: none without owner decision.
- closure_criterion: owner decision recorded; consumers pinned to an explicit method version.
- required_tests: tests/outcomes/test_outcome_method_v2.py exists (source); add consumer-level tests per HI-19.

## HI-14 | Known v1 errors: reference offset for pre-market/intraday claims, unbounded gaps, cross-horizon and cross-target scoring
- domain: I
- source_refs: 2026-11-13 report (O1, reference rule); TD register 2026-11-12 "forecast error computed against every horizon"
- status: CONFIRMED-DEFECT (frozen in v1 by design; fixed only in v2)
- evidence_label: CONFIRMED (code)
- evidence: src/outcomes/measurement.py:144-161, 164-189, 384-392; src/outcomes/pipeline.py:700-718
- quote: `if bar["timestamp"] >= cutoff and bar.get("close"):` / `outcome.error = outcome.simple_return - expected_return`
- failure_scenario: (1) Reference: first DAILY bar stamped at/after the cutoff. Daily bars are session-stamped (the v2 code notes the reference session's bar "is stamped at midnight, hours before an intraday claim", pipeline.py:662-663), so a claim at 08:00 or 14:00 on session D takes D+1's close: the D reaction after the cutoff is never measured; for a pre-market claim the whole first session is skipped. (2) Gaps: no bound between cutoff and reference bar; a gap of weeks still yields AVAILABLE (only audited read-only by `suspect_reference_gaps`, pipeline.py:207-227). (3) Cross-horizon: the same expected_return (a 5-session forecast) is subtracted from the realized return on EVERY horizon 15m..10d (pipeline passes `expected_return` for every window, line 712). (4) Cross-target: the forecast is a d5 ABNORMAL return; v1 scores it against a RAW simple return (no benchmark leg in v1).
- severity: S1
- root_cause_hint: v1 frozen; the meaning change was correctly versioned as v2.
- depends_on / downstream_effects: outcome_aggregates, attribution (magnitude/prediction errors), memory patterns, experiment proposals, autoresearch questions, dashboard.
- owner_gate: OWNER DECISION — v2 adoption; whether to re-measure stored v1 rows under v2.
- proposed_fix: adopt v2 for consumers; label every v1-derived figure as such meanwhile.
- closure_criterion: consumers default to v2 or explicitly label v1 output.
- required_tests: synthetic intraday cutoff 14:00 on D with daily bars stamped 00:00 -> v1 reference == D+1 (documents the error); v2 reference == D close.

## HI-15 | --rescore never overwrites settled rows, in every method version; revisions table
- domain: I
- source_refs: TD register 2026-11-12 "--rescore overwrites in place"; 2026-11-13 fix
- status: RESOLVED-SINCE-REPORT
- evidence_label: CONFIRMED (code)
- evidence: src/outcomes/pipeline.py:492-561, 591-597; src/data_access/outcome_schema.py:230-254
- quote: `if stored is not None and stored[0] in SETTLED_STATUSES:` / `INSERT INTO outcome_measurement_revisions VALUES`
- failure_scenario: n/a for overwrite — `save` is shared by v1 and v2, so the rule applies to both. PENDING rows are still replaced in place (documented, intended). Residual defect: HI-16.
- severity: S1 (original)
- root_cause_hint: —
- depends_on / downstream_effects: HI-16
- owner_gate: none
- proposed_fix: —
- closure_criterion: test source tests/outcomes/test_outcome_method_v2.py (file present; body not read).
- required_tests: settled row + rescore with different simple_return -> original unchanged, revision 1 appended.

## HI-16 | Rescore "agreement" test ignores abnormal_return, error, MFE/MAE and inputs_digest
- domain: I
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/outcomes/pipeline.py:526-535
- quote: `agrees = (stored[0] == outcome.status.value and _same(stored[1], outcome.simple_return)` / `and stored[2] == _iso(outcome.reference_at) and stored[3] == _iso(outcome.end_at))`
- failure_scenario: under v2, a corrected SPY (benchmark) bar changes abnormal_return and the forecast error but not the subject's simple_return/reference_at/end_at -> the recomputation counts as "confirmed" and is discarded; no revision row; the stored abnormal return stays wrong without trace. Same for a changed forecast (error) or excursions (MFE/MAE). inputs_digest is read (stored[4]) but not compared.
- severity: S2
- root_cause_hint: agreement predicate predates the v2 columns.
- depends_on / downstream_effects: v2 abnormal-return figures; attribution on v2.
- owner_gate: none
- proposed_fix: include inputs_digest (and abnormal_return, error) in the agreement predicate.
- closure_criterion: a recomputation differing only in the benchmark leg produces a revision.
- required_tests: temp DB; settled v2 row; change benchmark close only; rescore -> revisions == 1.

## HI-17 | Model attribution in outcomes (formerly unordered contributions) — fixed; residual tie-key edge and live status
- domain: I
- source_refs: TD 2026-11-12 "unordered contributions decide the attributed model"; O5
- status: RESOLVED-SINCE-REPORT (+ residual PLAUSIBLE-DEFECT S3)
- evidence_label: CONFIRMED (code)
- evidence: src/outcomes/pipeline.py:113-135, 243-244, 282-299, 321
- quote: `tuple(-ord(ch) for ch in (model.get("trained_at") or "")),`
- failure_scenario: ordering is now deterministic (ORDER BY + min with explicit key). Residual: "newest first" negates character codes, so a missing trained_at yields the empty tuple, which sorts BEFORE every real timestamp -> a model with unknown training time is treated as newest; a shorter timestamp prefix also sorts as "newer". `model_status` is read LIVE (docstring 243-244, line 321), not at decision time: after a later promotion, past outcomes are labelled "active" (ties to HI-10).
- severity: S3
- root_cause_hint: string-negation trick; no decision-time status.
- depends_on / downstream_effects: per-model outcome cohorts; dashboard model quality table.
- owner_gate: none
- proposed_fix: parse trained_at with explicit None-last; snapshot model status at decision time.
- closure_criterion: tests for missing trained_at and promotion-after-the-fact.
- required_tests: two contributions, one with trained_at NULL -> the dated model is chosen.

## HI-18 | Scheduled attribution freezes PENDING outcomes as UNKNOWN forever; recompute leaves two primaries
- domain: I
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/attribution/pipeline.py:77-97, 315-323, 460-467; src/attribution/engine.py:278-291; scripts/attribute_errors.py:74-76; .github/workflows/pipeline.yml:285-288; src/data_access/attribution_schema.py:90-91
- quote: `PENDING rows are loaded too.` / `if outcome.get("status") != "available": return ([build(ErrorType.UNKNOWN, ...` / `if key in already: report.skipped_existing += 1`
- failure_scenario: day 0: outcome (signal S, 5d) is PENDING; step 12 (`attribute_errors.py --apply`, no --recompute) writes an UNKNOWN/INSUFFICIENT_EVIDENCE primary row. Day 7: the outcome becomes AVAILABLE, but (S, 5d) is in `existing_identities` for attribution method v1 -> skipped. The scheduled run never diagnoses it; every outcome first seen while pending (the engine comment cites 2,199) stays UNKNOWN. With --recompute, INSERT OR REPLACE is keyed by error_type, so the old UNKNOWN primary is NOT replaced when the new primary has another error_type -> two primary rows for one subject/horizon, double-counted by the dashboard primary-role queries (src/dashboard.py:422-476).
- severity: S1 (attribution, memory and autoresearch inputs systematically incomplete)
- root_cause_hint: idempotency keyed on subject presence, not on the outcome's settled state; PK includes error_type.
- depends_on / downstream_effects: memory (experiences join attribution), autoresearch observations, experiment proposals, dashboard.
- owner_gate: none
- proposed_fix: skip only subjects whose stored attribution was made on a settled outcome; on recompute replace the subject's rows for that method in one transaction (or version the change).
- closure_criterion: a pending-then-available outcome is diagnosed on the next scheduled run; at most one primary per (subject, horizon, method).
- required_tests: temp DB: pending outcome -> run; mark available -> run without recompute -> primary != UNKNOWN; recompute -> exactly one primary row.

## HI-19 | Attribution identity omits outcome_method_version; dashboard pools versions and subject kinds
- domain: I
- source_refs: mandatory check "consumers distinguish method versions"
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/data_access/attribution_schema.py:86-91; src/attribution/pipeline.py:315-323; src/dashboard.py:288-360, 375-379
- quote: `PRIMARY KEY (subject_kind, subject_id, horizon, method_version, error_type)` / `SELECT status, COUNT(*) FROM outcome_measurements GROUP BY status` / `SELECT method_version FROM outcome_measurements LIMIT 1`
- failure_scenario: (a) `attribute_errors.py --outcome-version v2` under the same attribution method skips every subject already attributed on v1 (existing_identities ignores outcome version), or with --recompute overwrites the v1-based diagnosis in place; outcome_method_version is only a stored column. (b) Dashboard outcome section counts status and hit/miss over ALL method versions AND both subject kinds (signals and predictions pooled, contrary to measure_outcomes "never pooled"); the decay join `m.horizon = a.horizon` ignores method_version; the displayed "method_version" is an arbitrary first row. Once step 11b (v2) runs, every subject/horizon is counted twice. Attribution analytics and memory filter by attribution/outcome version (pipeline.py:91-93, analytics.py:159) — those are correct for their own version.
- severity: S1 once v2 runs; S2 today
- root_cause_hint: version added to the measurement key but not propagated to consumer keys/filters.
- depends_on / downstream_effects: HI-13 adoption decision.
- owner_gate: OWNER DECISION (which outcome version consumers show); the filters need none.
- proposed_fix: add outcome_method_version to attribution identity (new attribution method version, additive); filter dashboard queries by explicit outcome version and subject_kind.
- closure_criterion: tests with v1+v2 rows show unchanged dashboard counts.
- required_tests: temp DB with identical v1 and v2 rows -> dashboard totals equal single-version totals.

## HI-20 | Stages 12-15 run on failed upstream stages (continue-on-error chain)
- domain: I
- source_refs: architectural decision "a consumer of an upstream stage fails closed on that stage's reported errors" (TD 2026-11-12)
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the workflow; consumer behaviour INFERENCE
- evidence: .github/workflows/pipeline.yml:261-264, 285-288, 299-302, 314-317, 339-342
- quote: `continue-on-error: true` (steps 11-15)
- failure_scenario: if step 11 fails, step 12 attributes yesterday's outcomes, 13 builds memory and 14/15 mine it, with no marker that inputs are stale. No upstream-status check was found in attribute_errors.py/build_memory.py in this sweep (not exhaustively searched).
- severity: S2
- root_cause_hint: workflow-level fault isolation without consumer-level gating.
- depends_on / downstream_effects: memory, experiments, autoresearch.
- owner_gate: none (workflow edits need owner approval; no workflow may be run)
- proposed_fix: record stage status; stages 12-15 refuse when the upstream stage failed.
- closure_criterion: consumer refuses with a named reason when upstream status is failed.
- required_tests: unit test with a failed-upstream marker in a temp DB.

## HI-21 | Memory "unexpected" class uses whole-history cohort bands (point-in-time leak)
- domain: I
- source_refs: mandatory check "memory provenance"; docs §4 "Retrieval can answer as of a past date"
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/memory/experience.py:208-229, 370-382, 312-316; src/domain/memory_models.py:354-379; src/memory/retrieval.py:295-315
- quote: `SELECT subject_kind, horizon, p10_return, p90_return, sample_size FROM outcome_aggregates WHERE method_version = ? AND cohort_kind='overall'` / `unexpected = not (low <= outcome["simple_return"] <= high)`
- failure_scenario: the p10/p90 band comes from today's `outcome_aggregates`, computed over the entire record including outcomes whose windows closed after a given experience's `available_at`. `experience_class` (e.g. UNEXPECTED_WIN) is stored on the experience. `memory_as_of(T)` filters experiences by available_at <= T and recomputes patterns, but each experience's stored class still embeds the post-T distribution; class_counts at T are therefore not what was knowable at T. The same applies to attribution conclusions consumed by memory (attribution uses whole-history cohorts, attribution/pipeline.py:456).
- severity: S1 (point-in-time rule violated in an as-of API)
- root_cause_hint: reuse of a global aggregate for a per-moment judgement.
- depends_on / downstream_effects: memory patterns, autoresearch observations/questions, experiment proposals.
- owner_gate: none
- proposed_fix: compute the band from experiences with available_at strictly before the subject's available_at (expanding window), as a new memory version beside v1.
- closure_criterion: as-of retrieval invariant: adding later outcomes never changes any class visible at T.
- required_tests: temp DB: build memory, add later extreme outcomes, rebuild -> classes of earlier experiences unchanged.

## HI-22 | Memory identity omits outcome method version; rows rewritten, not appended
- domain: I
- source_refs: mandatory check "memory dedupe and append-only behaviour"
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/domain/memory_models.py:337-345; src/memory/experience.py:279-287, 395-416; src/memory/patterns.py:404-426; scripts/build_memory.py:71, 148
- quote: `def experience_id_for(subject_kind, subject_id, horizon, memory_version)` / `INSERT OR REPLACE INTO trading_experiences` / `DELETE FROM memory_patterns WHERE memory_version = ?`
- failure_scenario: (a) `build_memory.py --outcome-version v2 --apply` under the same memory version produces the same experience_ids as v1 and REPLACES the v1 experiences (outcome_method_version is only a column); a later default run flips them back. (b) Every scheduled run (no --since) rewrites all experiences and deletes/re-inserts all patterns of the memory version: when attribution or model status changes, past experiences change in place with no history — "append-oriented in spirit" (experience.py:402-406) is not append-only; as-of answers are not reproducible over time unless a `memory_snapshots` row was written (manual `--snapshot`). (c) Interaction with HI-18: an outcome first attributed while PENDING keeps primary_error 'unknown'; because `primary_error` is non-empty, the experience passes the completeness check (experience.py:318-325) and is classed VALIDATED/EXPERIMENTAL instead of INCOMPLETE.
- severity: S2
- root_cause_hint: natural key lacks the outcome version; replace-on-rebuild.
- depends_on / downstream_effects: HI-18, HI-19; autoresearch observations.
- owner_gate: none (key change = new memory version)
- proposed_fix: include outcome and attribution versions in experience_id (new memory version); treat 'unknown' primary from a non-settled outcome as incomplete; snapshot per run.
- closure_criterion: v1 and v2 experiences coexist; rebuild history auditable.
- required_tests: temp DB with v1 and v2 outcomes for one subject -> two experiences after two builds.

## HI-23 | Memory is downstream-only (no write to models/thresholds) — static claim
- domain: I
- source_refs: docs §4; pipeline.yml comment step 13
- status: IMPLEMENTED-TESTED-STATIC
- evidence_label: CONFIRMED (code) for the table list; test source named in docstrings
- evidence: src/memory/experience.py:15-19; src/memory/patterns.py:421-462; tests/memory/test_patterns_and_leakage.py (file present)
- quote: `Writes trading_experiences, memory_patterns, memory_pattern_evidence, memory_snapshots — and nothing else, ever.`
- failure_scenario: n/a (writes observed in this sweep are limited to those tables; full grep of src/memory for INSERT/UPDATE/DELETE showed only memory tables).
- severity: —
- root_cause_hint: —
- depends_on / downstream_effects: —
- owner_gate: none
- proposed_fix: —
- closure_criterion: keep the source-parsing test.
- required_tests: existing.

## HI-24 | Experiment reproducibility and lineage (seed, fingerprint, data cutoff, cohort digest)
- domain: I
- source_refs: mandatory check; Phase 25.9D notes in code
- status: IMPLEMENTED-TESTED-STATIC
- evidence_label: CONFIRMED (code); test source tests/research/test_research_integrity_25_9d.py, tests/experiments/test_engine_and_safety.py (grep hits / names only)
- evidence: src/experiments/engine.py:96-130, 160-215, 218-283, 338-356, 365-455; src/domain/experiment_models.py:439-457
- quote: `seed=seed if seed is not None else experiment.protocol.random_seed,` / `return "cd-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]`
- failure_scenario: n/a for the mechanism (chronological split by available_at, purge/embargo from WalkForwardSplitter, seed, definition fingerprint, data_cutoff bound, digest of rows read). Data-lineage caveat: the cohort is `trading_experiences`, so every experiment inherits v1 outcome errors (HI-14), the memory class leak (HI-21) and frozen-UNKNOWN attributions (HI-18). Defects: HI-25, HI-26.
- severity: —
- root_cause_hint: —
- depends_on / downstream_effects: HI-14, HI-18, HI-21
- owner_gate: none
- proposed_fix: —
- closure_criterion: —
- required_tests: existing.

## HI-25 | code_version records the HEAD commit and ignores the dirty working tree
- domain: I
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/experiments/engine.py:132-140; src/challengers/registry.py:55-60; src/autoresearch/candidates.py:61-66; src/modeling/promotion.py:83-97 (same pattern for promotion records)
- quote: `out = subprocess.run(["git", "rev-parse", "--short", "HEAD"],`
- failure_scenario: the repository holds ~190 uncommitted modifications on top of f224abc. An experiment, challenger, candidate or promotion recorded now is stamped `f224abc`, i.e. attributed to code that did not produce it. Reproducing from the recorded version gives different results; lineage is false, not merely incomplete.
- severity: S2
- root_cause_hint: no dirty-tree detection.
- depends_on / downstream_effects: experiment results, challenger reviews, model_promotions audit.
- owner_gate: none
- proposed_fix: append a dirty marker plus a digest of the tracked-file changes (or refuse research runs on a dirty tree unless explicitly allowed and recorded).
- closure_criterion: a dirty tree is visible in every lineage record.
- required_tests: temp git repo with an uncommitted change -> code_version carries a dirty marker.

## HI-26 | Experiment cache key excludes code version
- domain: I
- source_refs: new
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code); challenger cache by INFERENCE (comment at evaluation.py:236-237)
- evidence: src/experiments/engine.py:429-454; src/domain/experiment_models.py:447-456; src/challengers/evaluation.py:225-240
- quote: `WHERE r.fingerprint = ? AND r.seed = ? AND r.status = 'completed' AND r.cache_hit = 0 AND r.cohort_digest = ?`
- failure_scenario: an evaluator or metric bug is fixed in code; re-running the same experiment (same definition, seed, rows) returns the pre-fix stored result as a cache hit ("Nothing was recomputed") unless the cache is disabled or method_version bumped.
- severity: S2
- root_cause_hint: fingerprint covers definition and method_version, not code.
- depends_on / downstream_effects: HI-25 (code_version itself unreliable).
- owner_gate: none
- proposed_fix: include a reliable code/evaluator version in the cache key.
- closure_criterion: a changed evaluator version forces recomputation.
- required_tests: temp DB; run; change evaluator version; rerun -> cache_hit False.

## HI-27 | Challenger lifecycle and human gate
- domain: I
- source_refs: mandatory check; docs §3
- status: IMPLEMENTED-TESTED-STATIC
- evidence_label: CONFIRMED (code); tests/challengers/test_challenger_lifecycle.py, tests/challengers/test_boundary_and_adversarial.py (present; bodies not read)
- evidence: src/challengers/workflow.py:366-395, 479-495; src/challengers/evaluation.py:166-180
- quote: `Phase 24 cannot promote challenger %s, or any challenger, to production`
- failure_scenario: n/a — `promote_to_production` exists only to refuse; a changed fingerprint for a stored challenger is refused; writes are challenger_* tables only.
- severity: —
- root_cause_hint: —
- depends_on / downstream_effects: HI-28
- owner_gate: none
- proposed_fix: —
- closure_criterion: —
- required_tests: existing.

## HI-28 | Challenger contamination: evaluated on the trailing holdout of the same record; reuse barely counted; text asserts "never selected on it"
- domain: I
- source_refs: mandatory check "can a challenger see post-cutoff data or the evaluation set?"
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the logic; overlap with the originating experiment's window INFERENCE
- evidence: src/challengers/evaluation.py:73-92, 262-270, 352-412; src/experiments/engine.py:218-236; src/domain/autoresearch_models.py:676-706; src/domain/challenger_models.py:724-735
- quote: `train, test = experiment_engine.chronological_split(rows, plan.holdout_fraction)` / `if window_reuse_count >= 3: found.append("test_set_reuse")` / `"... the challenger was never fitted or selected on it"`
- failure_scenario: post-cutoff data is bounded by `dataset_cutoff` on available_at — OK. Evaluation set: a candidate comes from an experiment that split the same `trading_experiences` chronologically; the challenger again takes the trailing holdout of the same record. If the record has grown little, the challenger is evaluated on (most of) the window its candidate was selected on. The reuse ledger matches identical day-keys only (HI-29) and only >= 3 uses raise `test_set_reuse`; the limitation text unconditionally states it was "never fitted or selected on it". A contaminated comparison can pass to human review without a serious warning.
- severity: S1
- root_cause_hint: one short record, one trailing holdout; exact-match, thresholded reuse check.
- depends_on / downstream_effects: HI-29; challenger reviews.
- owner_gate: OWNER DECISION — reserve a protected final window (HI-30).
- proposed_fix: require the challenger test window to start after the originating experiment's test window (stored on the candidate) or refuse; make the limitation text conditional.
- closure_criterion: a challenger refuses overlap with its candidate's selection window.
- required_tests: temp DB; experiment window W; challenger at same cutoff -> refused or flagged.

## HI-29 | Window-use ledger keys exact day strings; overlapping windows count as fresh
- domain: I
- source_refs: docs §4 defence 3 (data snooping)
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/autoresearch/governance.py:260-292
- quote: `return "%s..%s" % ((starts_at or "")[:10], (ends_at or "")[:10])` / `WHERE window_key = ?`
- failure_scenario: holdouts 2026-09-01..2026-10-01 and 2026-09-02..2026-10-02 share ~97 % of rows but have different keys, so each shows 0 prior uses. On a record that grows daily the trailing holdout shifts every run; the snooping count and the >= 3 warning practically never accumulate.
- severity: S2
- root_cause_hint: identity instead of overlap.
- depends_on / downstream_effects: HI-28; autoresearch conclusions; experiments.
- owner_gate: none
- proposed_fix: count uses by interval overlap, as a new governance method version.
- closure_criterion: overlapping windows increment each other's counts.
- required_tests: two overlapping windows -> window_use_count >= 1.

## HI-30 | Protected-window check fails open on missing bounds; no window declared by default; D20 protection not mirrored
- domain: I
- source_refs: docs §4 defence 2
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/autoresearch/governance.py:173-207; scripts/run_research.py:312, 338
- quote: `if not starts_at or not ends_at: return`
- failure_scenario: a period with an empty start or end is allowed without any overlap check — contrary to the fail-closed handling a few lines below for unparsable bounds. Protected windows exist only if someone ran `run_research.py --protect` (the only `declare_window` caller); the D20 protected ledger (`src/research/protected_ledger.py`, not audited) is not linked to `autoresearch_protected_windows`. Whether production has declared windows: PROTECTED/INACCESSIBLE.
- severity: S2
- root_cause_hint: early return; governance tables populated manually.
- depends_on / downstream_effects: HI-28.
- owner_gate: OWNER DECISION — which windows to protect.
- proposed_fix: fail closed on missing bounds; seed protected windows from an owner-reviewed versioned config.
- closure_criterion: missing bound -> ProtectedWindowRefused.
- required_tests: declared window + assert_window_allowed(starts_at=None, ends_at=...) -> raises.

## HI-31 | Leakage guard allows unknown fields; `quality` and `model_status` classed as decision-time
- domain: I
- source_refs: docs §4 defence 1
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/autoresearch/governance.py:69-75, 104-123; src/memory/experience.py:318-340; src/outcomes/pipeline.py:321
- quote: `Unknown field names are NOT treated as leaking.` / DECISION_TIME_FIELDS contains `"model_status"`, `"quality"`
- failure_scenario: experience `quality` is INCOMPLETE when the outcome is not available or lacks attribution — decided after the outcome; filtering quality='validated' silently drops subjects whose outcome was insufficient/invalid (selection on post-outcome measurability). `model_status` is the LIVE status (HI-17): filtering on 'active' selects by a later promotion. Unknown fields pass by design (reported separately) — fail-open against the project's fail-closed rule.
- severity: S2
- root_cause_hint: classification by field name, not by availability time.
- depends_on / downstream_effects: autoresearch hypotheses/cohorts; experiments.
- owner_gate: none
- proposed_fix: reclassify or snapshot `quality`/`model_status` at decision time; refuse unclassified fields.
- closure_criterion: tests for both fields and an unknown field.
- required_tests: assert_decision_time({"quality": "validated"}) -> raises after reclassification.

## HI-32 | Autoresearch, experiments and challengers cannot change production config, models, thresholds, risk or execution (no S0 path)
- domain: I
- source_refs: mandatory checks (autoresearch uncontrolled changes; S0 search)
- status: IMPLEMENTED-TESTED-STATIC
- evidence_label: CONFIRMED (code); tests/autoresearch/test_boundary_and_safety.py, tests/experiments/test_engine_and_safety.py, tests/challengers/test_boundary_and_adversarial.py (present; bodies not read)
- evidence: line grep of INSERT/UPDATE/DELETE in src/experiments, src/challengers, src/autoresearch -> only experiments/experiment_*/hypothesis_families, challenger_*, autoresearch_* tables; src/autoresearch/candidates.py:14-15, 176-190; no import of src.execution/trading/paper/portfolio/capture/providers in these packages nor in src/adaptive, src/memory, src/attribution; only subprocess use is `git rev-parse`; scheduled steps are only `run_experiment.py --propose --apply` and `run_research.py --questions --apply` (pipeline.yml:317, 342)
- quote: `There is no promote() here. There is no function that writes trained_models, signal_strategies, risk_limits, or any capital`
- failure_scenario: none found. (Multi-line SQL with the verb on another line could escape a line grep — INFERENCE that none exists.)
- severity: —
- root_cause_hint: —
- depends_on / downstream_effects: —
- owner_gate: none
- proposed_fix: —
- closure_criterion: keep the source-parsing safety tests.
- required_tests: existing.

## HI-33 | Model promotion governance
- domain: I
- source_refs: TD-16; mandatory check "who/what promotes, human gate?"
- status: IMPLEMENTED-TESTED-STATIC (+ residual PLAUSIBLE-DEFECT S3)
- evidence_label: CONFIRMED (code); tests/modeling/test_model_quality_gate.py (present)
- evidence: src/modeling/promotion.py:1-40, 129-197, 199-227; no workflow calls promote_model.py (grep of .github/workflows)
- quote: `WHERE status = ? AND label_name = ? AND trained_model_id != ?`
- failure_scenario: promotion requires approver + reason + passing gate; incumbent retired in the same transaction; no scheduled path. Residual: (a) the "human" is a free-text argument — any script can pass a name; the gate is procedural, not authenticated. (b) Incumbents are retired by label_name only, not label_version: promoting a `pit-session-v1` d5 model retires a legacy-label d5 champion and vice versa.
- severity: S3
- root_cause_hint: label identity = name only.
- depends_on / downstream_effects: inference selection; signals.
- owner_gate: OWNER DECISION (authenticated approver?; one champion per label version?)
- proposed_fix: key champion uniqueness on (label_name, label_version).
- closure_criterion: tests for cross-version promotion.
- required_tests: temp DB: active legacy d5 + promote pit d5 -> policy explicit.

## HI-34 | Adaptive layer is shadow-only; flags are informational, not enforced
- domain: I
- source_refs: mandatory check (what it adapts, data, guard, risk/execution writes); docs §6
- status: IMPLEMENTED-TESTED-STATIC (+ residual CONFIRMED-DEFECT S3)
- evidence_label: CONFIRMED (code); tests/adaptive/test_allocation_boundary.py and other tests/adaptive/*_boundary.py (present)
- evidence: src/adaptive/flags.py:1-40, 43-60; scripts/adaptive_allocation.py:160-208; src/adaptive/event_reassessment.py:630-632; writes in src/adaptive limited to adaptive_* tables plus corpus_versions, cross_version_event_map, recovery_provenance, recovery_runs, research_snapshots; outside src/adaptive only data_access schemas and scripts/adaptive_status.py reference adaptive outputs; no workflow runs scripts/adaptive_*.py
- quote: `No flag can enable a broker write, place an order, or change an environment` / `"flag_smart_capital_allocation_enabled": adaptive_flags.resolve().smart_capital_allocation_enabled,`
- failure_scenario: no path writes risk/execution parameters or reaches a broker (no S0). Residual: `adaptive_allocation.py --persist` persists allocation plans while `smart_capital_allocation_enabled` is off (the flag is only reported); only event_reassessment checks flags. "All adaptive flags are off" does not mean the adaptive code paths are disabled.
- severity: S3
- root_cause_hint: flags defined before behaviour; scripts do not consult them.
- depends_on / downstream_effects: none today (no consumer of adaptive tables outside the layer).
- owner_gate: none
- proposed_fix: refuse `--persist` when the matching flag is off, or document flags as informational.
- closure_criterion: persisted plans require the flag; test.
- required_tests: no flag + --persist -> refusal (temp DB).

## HI-35 | evaluate_signals scores against legacy labels and replaces rows despite "never rewritten"
- domain: H
- source_refs: docs §5
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/evaluate_signals.py:1-40, 98-117; src/signals/evaluation.py:124-139; src/data_access/signal_outcome_schema.py:11, 49
- quote: `outcomes are written once per (signal, horizon) and never rewritten with a different result.` / `INSERT OR REPLACE INTO signal_outcomes (`
- failure_scenario: persist_outcome is an unconditional INSERT OR REPLACE on (signal_id, horizon), no method version; a re-run after a label change rewrites the stored result (caller-side skip not verified). Realized returns come from Phase 7 legacy labels, recorded by the 2026-11-13 report as look-ahead-biased (event-day close base). Manual workflow only.
- severity: S3
- root_cause_hint: second outcome implementation beside outcomes v1/v2.
- depends_on / downstream_effects: docs/signals.html.
- owner_gate: none
- proposed_fix: version signal_outcomes or retire it in favour of outcome_measurements.
- closure_criterion: no silent rewrite.
- required_tests: temp DB; persist twice with different label -> refused or versioned.

## HI-36 | C3 outcome fix (per-subject bar cache) — static verification
- domain: I
- source_refs: 2026-11-12 report §C3
- status: RESOLVED-SINCE-REPORT
- evidence_label: CONFIRMED (code); test source tests/outcomes/test_measurement_correctness.py (grep hit)
- evidence: src/outcomes/pipeline.py:604-611, 635, 700-707
- quote: `bar_cache: Dict[str, List[Dict[str, Any]]] = {}  # this subject only`
- failure_scenario: n/a — bars load from each subject's own cutoff. Rows stored before the fix remain (counted read-only by suspect_reference_gaps); re-measurement is an owner decision (HI-14).
- severity: S1 (original)
- root_cause_hint: —
- depends_on / downstream_effects: HI-14
- owner_gate: OWNER DECISION — re-measure historical v1 rows.
- proposed_fix: —
- closure_criterion: —
- required_tests: existing.

## Mandatory check coverage (final)

| Check | Item(s) | Headline status |
|---|---|---|
| H: one current prediction per spec and horizon | HI-01, HI-12 | RESOLVED / PLAUSIBLE residual |
| H: P(up) - 0.5 as signal strength | HI-02 | CONFIRMED-DEFECT |
| H: probabilities excluded from expected return | HI-03 | RESOLVED (+S3 residual) |
| H: signal_id vs identity hash; INSERT OR REPLACE history loss | HI-04 | CONFIRMED-DEFECT (overwrite resolved) |
| H: confidence ceiling vs downstream floor | HI-05 | CONFIRMED-DEFECT |
| H: stale-at-birth | HI-06 | RESOLVED |
| H: small-sample caveat | HI-07 | RESOLVED |
| H: save/supersede one transaction | HI-08 | RESOLVED |
| H: averaging every historical model | HI-01 | RESOLVED |
| H: C7 late-signal fix | HI-09 | RESOLVED (+ equal-cutoff PLAUSIBLE) |
| H: other | HI-10, HI-11, HI-35 | CONFIRMED / PLAUSIBLE |
| I: v1 default vs v2 opt-in | HI-13 | IMPLEMENTED-OPT-IN |
| I: known v1 errors | HI-14 | CONFIRMED-DEFECT |
| I: --rescore in every method version; revisions | HI-15, HI-16 | RESOLVED / CONFIRMED residual |
| I: consumers distinguish versions | HI-19, HI-22 | CONFIRMED-DEFECT |
| I: attribution query ordering | HI-17 | RESOLVED (+S3) |
| I: attribution (new) | HI-18, HI-20 | CONFIRMED / PLAUSIBLE |
| I: memory provenance, dedupe, append-only | HI-21, HI-22, HI-23 | CONFIRMED / TESTED-STATIC |
| I: experiment reproducibility and lineage | HI-24, HI-25, HI-26 | TESTED-STATIC / CONFIRMED / PLAUSIBLE |
| I: challenger lifecycle and contamination | HI-27, HI-28 | TESTED-STATIC / PLAUSIBLE |
| I: autoresearch guards | HI-29, HI-30, HI-31, HI-32 | CONFIRMED / PLAUSIBLE / PLAUSIBLE / TESTED-STATIC |
| I: promotion governance | HI-33 | TESTED-STATIC (+S3) |
| I: adaptive layer | HI-34 | TESTED-STATIC (+S3) |
| I: C3 static | HI-36 | RESOLVED |

Counts by headline status (36 items): CONFIRMED-DEFECT 12 (HI-02, 04, 05, 10, 14, 16, 18, 19, 21, 22, 25, 29);
PLAUSIBLE-DEFECT 8 (HI-11, 12, 20, 26, 28, 30, 31, 35); RESOLVED-SINCE-REPORT 9 (HI-01, 03, 06, 07, 08, 09, 15, 17, 36);
IMPLEMENTED-TESTED-STATIC 6 (HI-23, 24, 27, 32, 33, 34); IMPLEMENTED-OPT-IN 1 (HI-13).
Severity of the 20 open defects: S0 0; S1 4 (HI-14, 18, 21, 28; HI-19 becomes S1 once v2 runs); S2 14; S3 2.
Residuals inside resolved/tested items: HI-09 (S2 plausible), HI-03, 07, 17, 33, 34 (S3).

## Not verifiable

- Production figures (signals at confidence 0.30, number of frozen UNKNOWN attributions, declared protected windows, presence of v2 rows, whether several specifications predict one observation): require opening `data/marketlens.db` — PROTECTED/INACCESSIBLE. The 0.30 figure is REPORTED from a code comment (src/trading/loop.py:665).
- D20 protected ledger and `src/research/protected_ledger.py` against `research/protected_tests/` — PROTECTED/INACCESSIBLE (not opened; module not audited here).
- Whether any test passes: no test was run (Section 3.3). Test files are named from listings and grep hits; most bodies were not read.
- Deployed state: every H/I fix since 2026-11-12 is uncommitted local code — implemented, NOT deployed; GitHub state not checked (no network).
- Whether challenger and originating experiment windows actually coincide (HI-28) and whether any backtest consumes `signals_as_of` (HI-11): not traced.
- Multi-line SQL writes could escape the line grep used for HI-32/HI-34 (INFERENCE that none exists).
- No helper scripts were written; `tmp_hi` was never created, so nothing needed deleting.
