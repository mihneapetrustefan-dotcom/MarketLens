# Findings F+G

Auditor: M01 read-only sweep, Domains F (labels, event studies) and G (features, datasets, training, evaluation, model types, inference). Working tree audited (HEAD f224abc plus ~190 uncommitted entries). No project code, test, script or workflow was run. No protected file was opened. Tests named below were READ, not run.

## Files read

- docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md (1-400)
- docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md (113-242)
- docs/TECHNICAL_DEBT_REGISTER.md (targeted: 243-260, 355-400, 1083-1110, 5255-5316)
- .github/workflows/pipeline.yml (176-260)
- scripts/build_event_studies.py (1-271, full)
- src/impact/engine.py (1-690, full)
- src/domain/impact_models.py (64-98)
- scripts/cache_price_candles.py (196-238, 500-600)
- scripts/build_research_observations.py (1-378, full)
- src/data_access/impact_schema.py, src/data_access/research_schema.py (keys only)
- src/pointintime/view.py (160-178)
- src/impact/pit_study.py (140-592), src/impact/session_labels.py (header and resolver, filtered read), scripts/build_pit_labels.py (full)
- src/data_access/pit_schema.py (DDL keys), src/data_access/model_schema.py (70-200), src/data_access/walk_forward_schema.py (DDL/DML lines)
- src/modeling/dataset.py (full), src/modeling/walk_forward.py (86-682), src/modeling/algorithms.py (36-100, 239-331), src/modeling/engine.py (44-72, 252-518), src/modeling/inference.py (163-445), src/modeling/selection.py (340-405 plus grep), src/modeling/promotion.py (160-200 plus grep), src/modeling/evaluation.py (261-335 plus grep)
- src/domain/model_models.py (61-90, 130-131, 197-198, ModelEvaluation gate lines)
- scripts/train_models.py (112-130, 131-293, 389-556, 594-758), scripts/predict.py (grep), scripts/compute_features.py (150-300, 440-520)
- src/features/engine.py (grep known_*), src/signals/strategy.py (145-190)
- tests: names only (def test_ lines) of tests/impact/test_pit_study.py, test_session_labels.py, tests/scripts/test_build_pit_labels.py, test_train_walk_forward.py, test_training_label_purge.py, tests/modeling/test_walk_forward.py, test_model_quality_gate.py, test_modeling.py (370-380), tests/signals/test_signal_output_consistency.py, tests/data_access/test_model_evaluations_nullability.py
- No helper script was written (tmp_fg not created).

## Mandatory check coverage

| Check | Item(s) |
|---|---|
| Legacy price_before = event-day close | FG-01 |
| Event session inside pre-event baselines | FG-02, FG-05 |
| dN covers N+1 sessions / two lengths | FG-03 |
| Partial-session closes (L5) | FG-10 (pit fixed); FG-23 (feature stage not fixed) |
| Volatility drift (L6) | FG-06 |
| pit-session-v1 / pit-study-v1 path, d20 never, statuses, reasons, regular hours excluded | FG-10 |
| pit_label_revisions immutability (UPDATE/DELETE/REPLACE) | FG-11, FG-12, FG-13 |
| Full rebuild of every event study each run | FG-08 |
| N+1 query loops | FG-08 |
| research_labels vs pit consumers | FG-14 |
| pit-features-v1 training/scoring parity | FG-15 |
| compute_features PIT fix | FG-16 (verified), FG-23 (remaining gap) |
| Walk-forward default but scheduled label v1 | FG-14, FG-17 |
| Fold construction, EMBARGO_DAYS, exclusions | FG-17 |
| Purge (C6) | FG-07, FG-18 |
| Baseline population parity | FG-19 |
| Regression baselines | FG-19 |
| `unjudged` semantics | FG-20 |
| decision-stump | FG-21, parity table |
| Train/persist/load/predict parity per model type | parity table, FG-24, FG-25 |
| model_evaluations migration rebuild | FG-22 |
| Promotion criteria / `--experimental` selection | FG-26, FG-27 |
| Calibration and drift with no scheduled caller | FG-28 |
| Cost-aware diagnostic labelling | FG-29 |
| Model quality gate (TD-16) | FG-20, FG-26 |
| `_clean_rows` (TD-26) | FG-30 |
| Averaging predictions across historical models | FG-31 |
| Extra: model identity aliasing legacy vs PIT | FG-27 |
| Extra: effective sample overstated in single split | FG-19 |
| Extra: minute windows fall back to daily bars | FG-04 |
| Extra: stale child rows | FG-09 |
| Extra: deployed feature set differs from evaluated ones | FG-32 |
| Extra: seeds / determinism | FG-17, FG-25 |
| Extra: target encoding / normalisation leakage | FG-17 (no target encoding in scheduled path; normalisation training-only) |

## Model type parity table

Evidence: src/domain/model_models.py:61-76; src/modeling/algorithms.py:100-102 (fit_ridge standardize=True default), 239-331; scripts/train_models.py:294-346, 367-388; src/modeling/inference.py:163-230; src/modeling/engine.py:291-334; src/modeling/walk_forward.py:149-174, 387-420.

| Type | Trainable? | Persisted? | Loadable? | Predict path | Tests (READ, not run) |
|---|---|---|---|---|---|
| RIDGE_REGRESSION (ridge_a1, scheduled default) | yes; training-row standardisation | yes (stage 8/8b, single split) | yes | predict_one linear with stored means/stds | test_walk_forward.py:166, test_modeling.py:343 |
| LOGISTIC_REGRESSION (logistic_l2, `--family logistic`) | yes | yes | yes | sigmoid; engine.predict sets class/probabilities; threshold 0.5 | test_walk_forward.py:217, 330 |
| LINEAR_REGRESSION | yes via fit_ridge alpha=0 | no scheduled caller | in principle | linear; stored parameters say "ridge_regression" (FG-24) | none found |
| BASELINE_CONSTANT | yes | baseline in engine.evaluate only | n/a | constant | none found by name |
| BASELINE_HISTORICAL_MEAN | yes | baseline only | n/a | constant | test_modeling.py:161 |
| BASELINE_MAJORITY_CLASS | yes | baseline only (DIRECTION; research first_baseline/v4) | n/a | class indicator | test_modeling.py:155 |
| BASELINE_RANDOM | yes | no caller | n/a | re-seeded per row: constant output (FG-25) | none found |
| DECISION_STUMP | no (no FITTERS entry; fit raises ValueError) | no | no | none | test_modeling.py:375-377 asserts the raise |
| walk-forward baselines zero, train_mean, train_median, base_rate, coin, majority_class | yes (fit_and_predict) | walk_forward_* tables and `wf:` comparisons only | n/a | constants | test_walk_forward.py:192, 377 |

---

## FG-01 | Legacy stage 5: price_before is the event-day close for intraday/pre-market events without minute bars (L1)
- domain: F
- source_refs: 13 Nov report §2.1 L1; 12 Nov §F Labels row
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/impact/engine.py:214-219, 128-130, 253-271; src/pointintime/view.py:160-177 (known = stamp <= as_of); scripts/build_event_studies.py:96-121, 234-245
- quote: `baseline = self._candle_at_or_before(view.known(), anchor)` / `before = baseline`
- failure_scenario: Event first reported 10:00 NY on day D; the D daily bar is stamped 00:00 NY (<= anchor) so it is "known"; if no 1m bar exists before the anchor, price_before = D close (published 16:00, after the reaction). Every dN raw/abnormal return then omits the reaction. When minute bars ARE cached (cache_price_candles caches ±65 min per event day) the baseline is the last minute bar instead, so price_before has two different bases depending on minute coverage.
- severity: S1
- root_cause_hint: availability by start stamp instead of pit-availability-v1; merged daily+minute series.
- depends_on / downstream_effects: research_labels (stage 6) -> scheduled training stage 8 (v1 labels, default) -> predict -> signals.
- owner_gate: PIT adoption decision (QUANT_PIT_PATH, 13 Nov §8 decision 1)
- proposed_fix: keep legacy unchanged (versioning rule); retire it as training source once pit-session-v1 is adopted; mark research_labels v1 as contaminated in metadata.
- closure_criterion: scheduled training no longer reads research_labels v1, or legacy labels carry a recorded contamination flag.
- required_tests: synthetic 2-instrument cache with and without minute bars; assert legacy price_before basis differs (reproduction exists: test_legacy_takes_the_event_days_own_close_for_an_intraday_event, per report, not re-verified here).

## FG-02 | Legacy pre-event volatility and volume baselines include the event session AND mix minute with daily bars (L2, L3, extended)
- domain: F
- source_refs: 13 Nov §2.1 L2/L3
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/impact/engine.py:300-322 (volume), 324-338 (volatility), 340-347; scripts/build_event_studies.py:107-121 (merged daily+1m series passed as `candles`)
- quote: `baseline_volumes = [c.volume for c in view.known() if c.volume is not None]` / `pre_returns = self._series_returns(known)`
- failure_scenario: (a) the event-day daily bar (stamp <= anchor) is in `known`, so its close and full-day volume enter the "pre-event" baseline. (b) NEW: `known` also contains every cached 1m bar from earlier events' days and from this event's pre-anchor minutes, so the volume mean averages one-minute volumes with full-day volumes and pre-volatility is computed over a series alternating daily and minute returns. `event_volume` is `_candle_at_or_after(candles, anchor)`, which is a 1m bar when minute coverage exists and a full-day bar otherwise. relative_volume / volume_zscore are therefore not comparable across observations.
- severity: S1 (these values become features liquidity.baseline_*, volatility.pre_volatility and labels *.relative_volume / *.volume_zscore in stage 6)
- root_cause_hint: one merged series used for both price lookup and baseline statistics; no granularity filter.
- depends_on / downstream_effects: FG-05 (features as_of = cutoff claimed clean), stage-8 v1 training.
- owner_gate: PIT adoption decision
- proposed_fix: legacy stays frozen; pit-study-v1 must use daily-only final bars (verify in FG-10); exclude phase-6 statistics from all model feature sets.
- closure_criterion: no scheduled model consumes liquidity.baseline_* / volatility.pre_volatility from source phase6_event_study.
- required_tests: synthetic series with minute bars of volume 1 and daily bars of volume 1e6; assert legacy baseline mean is between the two (reproduces), pit baseline uses daily only.

## FG-03 | Legacy dN windows cover N+1 sessions and have two lengths depending on event timing (L4)
- domain: F
- source_refs: 13 Nov §2.1 L4; 12 Nov §F
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/impact/engine.py:136-165 (future = sessions >= anchor; end = future[N]); src/domain/impact_models.py:93-97 (d1 = 0..1, ..., d20 = 0..20); engine.py:270-271 (after = candle at or after end)
- quote: `future = [s for s in sessions if s >= anchor]` / `EventWindow("d1", ..., 0, 1)`
- failure_scenario: After-close event on D: base = D close, end = future[1] = D+2 -> d1 spans sessions D+1 and D+2 (N+1 = 2). Pre-market event on D: base = D close (post-reaction, FG-01), end = D+2 -> relative to the reaction session D the window ends 2 sessions later, while for the after-close event (reaction D+1) it ends 1 session later. Same label name, two horizons.
- severity: S1
- root_cause_hint: offset 0 counted as the first future session plus inclusive end.
- depends_on / downstream_effects: research_labels.dN.*; C6 purge uses measured_at of these windows (FG-07).
- owner_gate: PIT adoption decision; production label choice (13 Nov §8 decision 2)
- proposed_fix: none to legacy; pit rows store sessions_after_reaction and sessions_in_interval (verify FG-10).
- closure_criterion: legacy labels not used for training/evaluation.
- required_tests: report names test_legacy_dN_ends_one_session_later_for_a_pre_market_event (not re-verified).

## FG-04 | Legacy minute ("intraday_Nm") windows silently fall back to the next daily bar
- domain: F
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/impact/engine.py:147-149, 269-271, 132-134; scripts/build_research_observations.py:209-221 (labels written with measured_at = anchor + N min)
- quote: `after = self._candle_at_or_after(candles, end)` (no maximum distance)
- failure_scenario: Instrument with no 1m bars for the event day (`--skip-minute`, uncovered ticker, Polygon gap, after-hours event outside minute coverage). intraday_5m end = anchor+5m; first candle at or after is the NEXT daily bar (stamped 00:00 next day, priced at that day's close). The stored `intraday_5m.raw_return` is a ~1-day return, and stage 6 writes it as a label with measured_at = anchor+5 min, i.e. claiming availability ~1 day early.
- severity: S1 (mislabelled label; wrong measured_at defeats label-end purge for any consumer of intraday labels)
- root_cause_hint: no staleness bound on `_candle_at_or_after`; no granularity check.
- depends_on / downstream_effects: research_labels intraday_*; dashboards/impact speed classification (engine.py:480-483).
- owner_gate: none
- proposed_fix: in a new version, require the after-bar to be a 1m bar within a tolerance of `end`; otherwise MISSING_CANDLES.
- closure_criterion: synthetic test where no minute bars exist yields no intraday label.
- required_tests: hermetic in-memory cache with daily bars only; assert intraday_5m not produced.

## FG-05 | Stage 6 stamps legacy baseline statistics as point-in-time features (as_of = cutoff)
- domain: F (feeds G)
- source_refs: 13 Nov §2.4 pit-features-v1 ("legacy phase-6 statistics, replaced by *_pit")
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/build_research_observations.py:34-39 (docstring claim), 170-177 (as_of = cutoff), 191-202
- quote: `computed by Phase 6 EXCLUSIVELY from the pre-event baseline window, so legitimately known at the cutoff; as_of is set to the cutoff itself.`
- failure_scenario: liquidity.baseline_mean_volume / baseline_std_volume / volatility.pre_volatility contain the event session (FG-02) yet pass every as_of <= cutoff leakage gate because as_of is assigned, not derived. Any feature set that includes them (legacy v1 training default) trains on reaction-day information.
- severity: S1
- root_cause_hint: as_of assigned from the cutoff rather than from the latest input bar's availability.
- depends_on / downstream_effects: stage-8 default training (see Domain G parity items).
- owner_gate: PIT adoption decision
- proposed_fix: exclude source phase6_event_study statistics from every feature policy (pit-features-v1 claims this; verify in Domain G).
- closure_criterion: dataset builder for the scheduled default refuses these names.
- required_tests: synthetic observation with a 50% event-day move; assert feature not in training matrix under the scheduled default.

## FG-06 | Legacy labels are deleted and rewritten every run; L6 post-volatility drift; volatility labels never produced
- domain: F
- source_refs: 13 Nov §2.1 L6; CLAUDE.md "never rewrite historical labels"
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/build_research_observations.py:305-312 (DELETE then INSERT research_labels), 236-243, 135-141; src/impact/engine.py:329-338 (post_candles = every later bar), scripts/build_event_studies.py:127-184 (INSERT OR REPLACE, computed_at restamped)
- quote: `conn.execute("DELETE FROM research_labels WHERE observation_id = ?", ...)`
- failure_scenario: (a) every run recomputes all labels from the current cache; a split re-basing, a fused publication time change or cache growth silently changes historical label values, and nothing records the prior value. (b) post_volatility uses every bar after the anchor, so event_study_volatility.volatility_change_pct changes as the cache grows (L6). (c) NEW: the volatility row is stored under window_name "overall", which is not in DEFAULT_WINDOWS, so `window_end` returns None and no `*.volatility_change_pct` label is ever written, contrary to the docstring (lines 41-44). L6 therefore affects stage-5 tables, impact score and dimensions (engine.py:502-507, 589-592), not research_labels.
- severity: S2 (rewrite of labels; reproducibility). Documentation mismatch S3.
- root_cause_hint: idempotent-rebuild design predates the immutability rule.
- depends_on / downstream_effects: any evaluation that reads research_labels is non-reproducible across runs.
- owner_gate: PIT adoption decision
- proposed_fix: freeze legacy (version as v1, stop rewriting) or retire; correct docstring in a later documented change.
- closure_criterion: two consecutive runs over a grown cache leave stored legacy labels byte-identical, or legacy labels are no longer produced.
- required_tests: temp DB, build twice with an appended bar; compare labels.

## FG-07 | research_labels.measured_at for dN is the session START stamp, ~16 h before the close is published (C6 purge too permissive)
- domain: F (feeds G purge)
- source_refs: 12 Nov §C6
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/build_research_observations.py:135-141, 213-218; src/impact/engine.py:154-165 (end = daily stamp, 00:00 NY)
- quote: `_, end = engine.window_bounds(anchor, window, session_timestamps=daily_timestamps)`
- failure_scenario: d5 label ending on session S has measured_at = S 00:00 NY; the price used is S close (16:00 NY). C6 keeps a training row when measured_at < first test cutoff. A test row with cutoff S 10:00 NY keeps a training label whose value depends on the S close, published after the test cutoff: a same-day overlap of up to one session. Also intraday labels (FG-04).
- severity: S1 (small but systematic; affects the legacy single-split path)
- root_cause_hint: measured_at derived from bar stamp, not from pit-availability-v1 close publication time.
- depends_on / downstream_effects: scripts/train_models.py C6 purge (verify in Domain G).
- owner_gate: PIT adoption decision
- proposed_fix: purge on availability time (close publication) or use pit labels' resolved_at.
- closure_criterion: purge test with test cutoff intraday on the label's end session drops the training row.
- required_tests: synthetic purge test, intraday test cutoff on end session.

## FG-08 | Every event study and research observation is fully rebuilt each run, with N+1 query loops
- domain: F
- source_refs: mission check "full rebuild"/"N+1"
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/build_event_studies.py:207-263 (all events studied, all held in memory, one SELECT per event at 224-226); scripts/build_research_observations.py:335-347 (all studies), 152-243 (up to 8 queries per observation: canonical_events, instruments, volume, volatility, study_id, returns, volume, volatility)
- quote: `for canonical_event_id, instrument_id, _ticker, _asset_class in event_instruments:` / `row = conn.execute("SELECT first_reported_at ...")`
- failure_scenario: run time and memory grow linearly with the whole corpus every pipeline run; with continue-on-error a timeout leaves stage 6 reading half-updated studies (stage 5 commits once at the end, so partial is less likely; stage 6 also commits once). Each run also restamps computed_at and observation_created_at, so audit timestamps say nothing about when values were first produced.
- severity: S3 (performance), S2 for restamping provenance
- root_cause_hint: no incremental watermark.
- depends_on / downstream_effects: pipeline wall-clock; publication size.
- owner_gate: none
- proposed_fix: incremental build keyed on inputs digest (as pit-study-v1 does with inputs_digest), batched lookups.
- closure_criterion: query count per run O(instruments) on a synthetic 1,000-event fixture.
- required_tests: sqlite3 trace callback counting statements on a temp DB.

## FG-09 | Stale child rows survive an event-study rewrite
- domain: F
- source_refs: new
- status: PLAUSIBLE-DEFECT
- evidence_label: INFERENCE
- evidence: scripts/build_event_studies.py:127-184 (INSERT OR REPLACE per child key only); src/data_access/impact_schema.py:71-113 (PK (study_id, window_name), no REFERENCES/cascade found); scripts/build_research_observations.py:209-212 (reads returns by study_id regardless of quality)
- quote: `INSERT OR REPLACE INTO event_study_returns (... ) VALUES (...)`
- failure_scenario: a study that had returns becomes UNUSABLE on a later run (e.g. fusion changes first_reported_at so visibility is INCONSISTENT, or history shrinks after a basis-break exclusion): the parent is replaced, returns dict is empty, old child rows remain, and stage 6 still writes their labels (the observation is marked INVALID, so a consumer that does not filter quality uses stale labels).
- severity: S2
- root_cause_hint: no delete of child rows before rewrite.
- depends_on / downstream_effects: research_labels consumers that do not filter on quality_level.
- owner_gate: none
- proposed_fix: delete child rows for the study id within the same transaction before inserting.
- closure_criterion: synthetic two-run test where the second run is unusable leaves no child rows.
- required_tests: temp DB two-run test.

## FG-10 | pit-session-v1 / pit-study-v1 path: windows d1,d3,d5,d10 only; resolved/pending/excluded with named reasons; regular-hours and close-margin cutoffs excluded
- domain: F
- source_refs: 13 Nov §2.1, §3
- status: IMPLEMENTED-OPT-IN
- evidence_label: CONFIRMED (code)
- evidence: src/impact/pit_study.py:91 (SCHEDULED_WINDOWS, no d20), 103-109, 160-195 (final = availability resolved AND fetched after close publication), 238-297 (baseline from sessions whose close was published before the cutoff; consecutive-session returns; volume only when volume_known), 333-419, 452-475; src/impact/session_labels.py (header semantics; EXCLUDE_DURING_SESSION when `r0.opens_at <= cutoff`); scripts/build_pit_labels.py (whole file: reads research_observations + price_candle_cache, writes only pit_* tables, exposes no window argument); .github/workflows/pipeline.yml:199-203 (6b gated on vars.QUANT_PIT_PATH)
- quote: `SCHEDULED_WINDOWS = (("d1", 1), ("d3", 3), ("d5", 5), ("d10", 10))` / `if r0.opens_at <= cutoff: return label.exclude(EXCLUDE_DURING_SESSION)`
- failure_scenario: none found in the core semantics. d1 spans base close -> R1 close (sessions_in_interval = 2), stored on every row. Never run on GitHub or on real data (13 Nov §8).
- severity: n/a (status item)
- root_cause_hint: n/a
- depends_on / downstream_effects: 8b training (FG-20), outcome v2.
- owner_gate: PIT adoption decision (enable QUANT_PIT_PATH); production label choice
- proposed_fix: none for semantics; see FG-11..FG-13 for integrity gaps.
- closure_criterion: owner enables the path and a GitHub run of 6b/8b/11b is recorded.
- required_tests: present (READ, not run): tests/impact/test_pit_study.py (incl. test_d20_is_not_a_scheduled_window, test_an_intraday_event_gets_no_label_instead_of_a_future_close, test_pre_event_volatility_and_volume_exclude_the_event_session, test_a_bar_fetched_before_its_close_is_not_an_official_close), tests/impact/test_session_labels.py (test_intraday_event_is_excluded, test_inside_the_close_dissemination_margin_is_excluded), tests/scripts/test_build_pit_labels.py.

## FG-11 | Resolved-label immutability and pit_label_revisions are enforced in Python only; no UPDATE/DELETE path found
- domain: F
- source_refs: 13 Nov §2.1 "A resolved label is immutable"
- status: IMPLEMENTED-OPT-IN
- evidence_label: CONFIRMED (code)
- evidence: src/impact/pit_study.py:519-558; src/data_access/pit_schema.py:64-163 (PKs only, no trigger); grep of src/ and scripts/ for writers of pit_event_labels / pit_label_revisions / pit_event_baselines: only pit_study.py:530, 532, 543.
- quote: `if previous is not None and previous[0] == STATUS_RESOLVED:` / `INSERT OR REPLACE INTO pit_event_labels`
- failure_scenario: no UPDATE/DELETE statement exists against these tables. Latent: (a) rows are written with INSERT OR REPLACE guarded only by a SELECT in the same function, so any second writer overwrites a resolved row; (b) no trigger refuses UPDATE/DELETE of resolved rows or of revisions; (c) revision PK includes the recomputed digest, so an A->B->A->B oscillation logs only the first B.
- severity: S3 (latent)
- root_cause_hint: immutability not expressed in schema.
- depends_on / downstream_effects: label reproducibility.
- owner_gate: none
- proposed_fix: additive BEFORE UPDATE/DELETE triggers for status='resolved' rows and for pit_label_revisions.
- closure_criterion: synthetic test that a direct UPDATE of a resolved row raises.
- required_tests: in-memory trigger test; Python path covered by tests/scripts/test_build_pit_labels.py:158 test_a_resolved_label_is_never_rewritten_when_prices_change (READ, not run).

## FG-12 | pit_event_baselines (source of *_pit training features and the reaction-volume outcome) is rewritten every run without revision
- domain: F (feeds G)
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/impact/pit_study.py:532-533, 555-556 (unconditional INSERT OR REPLACE), 505-516; src/modeling/dataset.py:127-140; src/impact/pit_study.py:398-405 (volatility_change_pct frozen inside the resolved label row)
- quote: `conn.execute(baseline_sql, baseline_row(study, stamp))`
- failure_scenario: a late-backfilled bar, a new basis-break record or a moved cutoff changes the pre-event baseline; the stored baseline (training features *_pit and outcomes relative_volume / volume_zscore / reaction_volume) is replaced silently, while the resolved label keeps volatility_change_pct computed from the old pre_volatility. Runs are not reproducible and stored label and baseline disagree; the baseline digest is stored but never compared.
- severity: S2
- root_cause_hint: immutability applied to label rows only.
- depends_on / downstream_effects: walk-forward dataset_digest drifts run to run.
- owner_gate: none
- proposed_fix: keep outcome fields of the baseline row immutable once final (revision log like labels); log digest changes of feature fields.
- closure_criterion: two runs with a changed pre-cutoff bar leave a revision record and the original outcome values.
- required_tests: temp DB two-run test.

## FG-13 | A resolved pit label stays tied to its original cutoff but training joins it to the observation's CURRENT cutoff and features
- domain: F/G
- source_refs: new; 12 Nov §F Identity row (canonical-id churn)
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the join; INFERENCE for frequency
- evidence: src/impact/pit_study.py:536-558 and 408-413 (cutoff is in the digest; differing recomputation keeps the old row); src/data_access/pit_schema.py:117 (PK without cutoff); src/modeling/dataset.py:208-216, 264-276 (joined by observation_id only; Row.cutoff from research_observations; pit_event_labels.cutoff never compared); scripts/build_research_observations.py:122-125, 149-150
- quote: `labels[observation_id] = (float(value), _parse(resolved_at), session, reachable)`
- failure_scenario: fusion re-run moves canonical_events.first_reported_at; observation_id is unchanged, stage 6 writes a new information_cutoff, stage 7 computes features at it, the pit label keeps the old cutoff. If the new cutoff is later than the label's outcome session, features such as market.return_5d at the new cutoff contain the label's realized move (look-ahead); if earlier, the label's base close is after the feature cutoff. verify_fold cannot see it because it only uses resolved_at and the new cutoff.
- severity: S1
- root_cause_hint: label identity omits the cutoff; no consistency check at load.
- depends_on / downstream_effects: FG-20, outcome v2 alignment.
- owner_gate: none for the guard
- proposed_fix: in load_rows exclude, with a named reason, any pit row whose stored cutoff differs from information_cutoff.
- closure_criterion: synthetic test with a moved cutoff yields an excluded row with that reason.
- required_tests: temp DB: build pit labels, move information_cutoff, rebuild, load_rows.

## FG-14 | Consumers: scheduled training reads research_labels (legacy) by default; pit labels only via opt-in 8b
- domain: F
- source_refs: mission check
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/pipeline.yml:210-217 (stage 8, no --label-version), 224-228 (8b); scripts/train_models.py:576-578 (default v1); src/modeling/dataset.py:219-228 (v1 -> research_labels), 201-216 (pit -> pit_event_labels), 243-251 (feature policy applied only when pit); scripts/train_models.py:131-203, 238-256 (single path -> research_labels)
- quote: `default=training_dataset.LEGACY_LABEL_VERSION`
- failure_scenario: until QUANT_PIT_PATH is enabled every scheduled model is trained/evaluated on research_labels (FG-01..FG-07) with all-numeric-v1 features, which admit the contaminated phase-6 statistics (FG-05) and final fused-state features (TD-32). Walk-forward rigour is applied to contaminated inputs, so its verdicts look stronger than they are. Other research_labels readers (dashboard, experiments, research scripts) were not enumerated here.
- severity: S1
- root_cause_hint: PIT path opt-in by design.
- depends_on / downstream_effects: stage 9 predictions, signals, outcomes.
- owner_gate: PIT adoption decision (13 Nov §8.1)
- proposed_fix: owner decision; meanwhile persist a "legacy labels, known look-ahead" note on every v1 evaluation.
- closure_criterion: stage 8 trains on pit-session-v1, or v1 evaluations carry the note.
- required_tests: tests/scripts/test_train_walk_forward.py:347 test_the_default_label_version_stays_legacy documents the default (READ, not run).

## FG-15 | pit-features-v1 training/scoring parity
- domain: G
- source_refs: 13 Nov §2.4 M5
- status: IMPLEMENTED-TESTED-STATIC (with gaps below)
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/dataset.py:108-124 (one policy function), 127-140, 243-256; src/modeling/inference.py:323-351 (same function, same *_pit source), 352-363
- quote: `if point_in_time and training_dataset.pit_exclusion_reason(name, source, calculation, None, None) is not None:`
- failure_scenario: same function and same baseline source in both paths. Differences: (a) at scoring the policy is called with as_of=None/cutoff=None and the as_of rule is applied separately, dropping the WHOLE row as leaky instead of the single feature (stricter, so fail-closed); (b) a feature with NULL as_of is admitted in both paths (dataset.py:121-123), so the as_of rule is fail-open for rows with no as_of (any non-phase8 source); (c) the pit path is selected by `label_version` string only.
- severity: S3 (b is S2 if any source writes NULL as_of)
- root_cause_hint: missing as_of treated as known.
- depends_on / downstream_effects: FG-13.
- owner_gate: PIT adoption decision
- proposed_fix: treat NULL as_of as unknown and exclude with a named reason in both paths.
- closure_criterion: synthetic feature with NULL as_of is excluded in training and scoring.
- required_tests: tests/scripts/test_train_walk_forward.py:298 and :357 exist (READ, not run); add a NULL-as_of case.

## FG-16 | compute_features.py PIT fix (C2) verified
- domain: G
- source_refs: 12 Nov §C2
- status: IMPLEMENTED-TESTED-STATIC
- evidence_label: CONFIRMED (code)
- evidence: scripts/compute_features.py:184-205 (candles_known_at: close_known / volume_known, unresolved availability never known), 209-221 (prior_events strictly before cutoff), 224-226 and 394-401 (calculation tag carries pit-availability-v1), 474-487; src/features/engine.py:75-92 (articles/events filtered through PointInTimeView)
- quote: `if not close_known(when, cutoff): held_back += 1; continue`
- failure_scenario: none for the stated fix. See FG-23 for the remaining finality/basis gap.
- severity: n/a
- root_cause_hint: n/a
- depends_on / downstream_effects: dataset.py REASON_UNTAGGED relies on the calculation tag.
- owner_gate: none
- proposed_fix: none
- closure_criterion: n/a
- required_tests: tests/scripts/test_feature_point_in_time.py, tests/scripts/test_compute_features.py (exist; READ names only, not run).

## FG-17 | Walk-forward folds, embargo, exclusions, training-only preprocessing, determinism
- domain: G
- source_refs: 13 Nov §2.4; 12 Nov §F
- status: IMPLEMENTED-TESTED-STATIC
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/walk_forward.py:99-117 (config, seed 20261113), 201-228 (expanding folds, never split a shared cutoff), 277-345 (unresolved/embargo/shared-information/missing exclusions, each recorded), 348-380 (independent verify_fold, run raises on any violation at 495-497), 231-248 (feature selection from training rows), 500-513 (regime terciles from training rows), algorithms.py:100-150 (standardisation inside fit); scripts/train_models.py:562, 128, 480-482 (EMBARGO_DAYS 6.0 passed into the walk-forward config)
- quote: `if row.resolved_at is None or row.resolved_at >= plan.test_start: reason = REASON_UNRESOLVED`
- failure_scenario: no defect found in fold logic. Notes: embargo is calendar days on cutoffs (6 d) on top of the exact resolution purge; folds are by row count, so fold length in time varies; no target encoding exists in the scheduled path (categoricals are dropped, dataset.py:240-242); bootstrap seeds are derived deterministically (walk_forward.py:435-438).
- severity: n/a
- root_cause_hint: n/a
- depends_on / downstream_effects: inputs contaminated under v1 (FG-14).
- owner_gate: PIT adoption decision
- proposed_fix: none
- closure_criterion: n/a
- required_tests: tests/modeling/test_walk_forward.py:50-183 (folds, purge, embargo, shared report, verifier, training-only standardisation and selection) (READ, not run).

## FG-18 | C6 purge in the single-split path uses raw measured_at (no +1 day), unlike walk-forward
- domain: G
- source_refs: 12 Nov §C6
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/train_models.py:238-256, 266-292 (end < first_test with raw measured_at), 636-640; contrast src/modeling/dataset.py:76-78, 227 (LEGACY_RESOLUTION_ALLOWANCE = 1 day)
- quote: `if end is not None and end < first_test: kept.append(index)`
- failure_scenario: see FG-07: a training label ending on session S (measured_at S 00:00 NY, value uses S close) is kept when the first test cutoff is S 10:00 NY. Applies to `--validation single` only (non-default since 13 Nov). Also the single path has no shared-report/article purge.
- severity: S1 (non-default path) 
- root_cause_hint: two purge implementations with different resolution rules.
- depends_on / downstream_effects: historical model_evaluations rows produced by the single split.
- owner_gate: none
- proposed_fix: use dataset.load_rows resolution times in the single path, or retire it.
- closure_criterion: purge test with an intraday first test cutoff on the label end session.
- required_tests: extend tests/scripts/test_training_label_purge.py.

## FG-19 | Baseline population parity and regression baselines (M2, M3); single split overstates the effective sample
- domain: G
- source_refs: 12 Nov §F Modelling; 13 Nov §2.4 M2/M3
- status: CONFIRMED-DEFECT (the effective-sample count; M2 population parity and M3 regression baselines themselves are RESOLVED-SINCE-REPORT in code)
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/engine.py:46-66 (regression baselines historical mean + constant zero), 371-388 (all scored on the model's answered rows), 352-358 and 445-451 (cluster_count passed in, not recomputed); scripts/train_models.py:650-651, 699-702 (cluster_count = clusters of ALL test rows); src/domain/model_models.py ModelEvaluation.effective_sample_size/small_sample/is_deployable (cluster_count or sample_size; small_sample < 30 blocks); walk-forward: walk_forward.py:515-527 one population per fold
- quote: `evaluation.sample_size = len(answered)` / `cluster_count=test_clusters`
- failure_scenario: single split, model abstains on rows with a missing feature: sample_size becomes the answered count, but cluster_count stays the cluster count of all test rows. If the answered rows come from 12 instruments while the test set spans 79, effective_sample_size = 79, small_sample False, and is_deployable can be True on 12 effective clusters. Walk-forward counts clusters on the scored rows (walk_forward.py:556) and is not affected.
- severity: S1 (gate can pass on an overstated sample; single path only)
- root_cause_hint: M2 changed the population without recomputing cluster_count.
- depends_on / downstream_effects: TD-16 gate on single-split models.
- owner_gate: none
- proposed_fix: recompute cluster_count from the answered rows in engine.evaluate (needs cluster ids passed in).
- closure_criterion: synthetic test with abstentions concentrated in clusters yields small_sample True.
- required_tests: walk-forward parity tests exist (test_walk_forward.py:192, 206, 377); no test of engine.evaluate's answered-row population was located by name.

## FG-20 | `unjudged` semantics and the TD-16 quality gate
- domain: G
- source_refs: TD-16; 13 Nov §2.4 "No folds means no verdict"
- status: IMPLEMENTED-TESTED-STATIC
- evidence_label: CONFIRMED (code)
- evidence: scripts/train_models.py:409-418 (no valid fold -> no comparisons, beats_all None), 325-332 (three-state persistence); src/domain/model_models.py ModelEvaluation.beats_all_baselines (None when no comparisons), is_deployable (None/False/True; small_sample blocks); src/modeling/selection.py:350-405; src/modeling/promotion.py:164-172 (refuses when not may_be_promoted)
- quote: `return all(results) if results else None`
- failure_scenario: gate is correct as written. Residual: an unjudged or NOT-qualified model is still persisted with status EVALUATED and is selectable under EXPERIMENTAL (FG-26). For the walk-forward path, if a lower-bound comparison has no interval its gate is skipped (train_models.py:425-431) but the 30-cluster small_sample rule then blocks deployment, since intervals exist from 20 clusters.
- severity: n/a
- root_cause_hint: n/a
- depends_on / downstream_effects: FG-26.
- owner_gate: none
- proposed_fix: none
- closure_criterion: n/a
- required_tests: tests/modeling/test_model_quality_gate.py:190 test_a_model_with_no_evaluation_is_unjudged_not_eligible, :314 test_an_unjudged_model_cannot_be_promoted; tests/scripts/test_train_walk_forward.py:151 (READ, not run).

## FG-21 | DECISION_STUMP declared but untrainable
- domain: G
- source_refs: mission check
- status: ABSENT/NOT-IMPLEMENTED
- evidence_label: CONFIRMED (code)
- evidence: src/domain/model_models.py:76; src/modeling/algorithms.py:314-330 (no FITTERS entry; fit raises ValueError)
- quote: `DECISION_STUMP = "decision_stump"`
- failure_scenario: any configuration, experiment template or challenger naming decision_stump fails at fit time; a persisted row with this family would load (ModelFamily accepts it) and predict_one would fall through to the linear path and abstain. Fail-closed.
- severity: S3
- root_cause_hint: enum ahead of implementation.
- depends_on / downstream_effects: none scheduled.
- owner_gate: OWNER DECISION (implement or remove from the enum as a new version)
- proposed_fix: owner decision.
- closure_criterion: enum and FITTERS agree.
- required_tests: tests/modeling/test_modeling.py:375-377 asserts the raise (READ, not run).

## FG-22 | model_evaluations migration rebuilds the table (not additive)
- domain: G
- source_refs: mission check; TD register run #19 nullable fix
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the rebuild; INFERENCE for data loss
- evidence: src/data_access/model_schema.py:70-86 (new DDL, no REFERENCES), 106-178 (DROP TABLE + RENAME, copy of SHARED columns only), 205-222 (called from initialize_model_schema on every run); committed at HEAD (8c5ab63), not modified in the working tree
- quote: `shared = [name for name in (...) if name in columns]` / `conn.execute("DROP TABLE model_evaluations")`
- failure_scenario: runs once per database (only while the column is NOT NULL). It preserves row count and verifies it, but any column the old table had that the new DDL lacks, any FOREIGN KEY clause, trigger or extra index on the old table is dropped silently. Rows written before the fix keep beats_all_baselines = 0 where the true state was "no comparison" (not recoverable; documented).
- severity: S3
- root_cause_hint: SQLite cannot drop NOT NULL in place.
- depends_on / downstream_effects: model_baseline_comparisons joins.
- owner_gate: none
- proposed_fix: before the rebuild, refuse if the old table has columns, triggers or FKs not in the new DDL.
- closure_criterion: test with an extra column on the old table makes the migration refuse.
- required_tests: tests/data_access/test_model_evaluations_nullability.py:211 test_every_column_of_every_row_is_preserved covers shared columns only (READ, not run).

## FG-23 | Feature stage applies availability but not bar finality (L5) or the price-basis guard
- domain: G
- source_refs: 13 Nov §2.1 L5, §2.2
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/compute_features.py:154-165 (load_candles reads no fetched_at), 184-205; grep: PriceBasisGuard / price_basis not referenced in scripts/compute_features.py or src/features/ (only pit_study, measurement_v2, outcomes/pipeline, build_pit_labels, run_pit_baseline)
- quote: `"SELECT timestamp, close, adjusted_close, volume FROM price_candle_cache "`
- failure_scenario: a daily bar fetched at 12:00 on day D (partial session, never overwritten by INSERT OR IGNORE) is "known" for any cutoff after D's close publication, so market.return_1d / volatility.realized_20d use a noon price as the official close; a pre-fix mixed-basis series yields a fabricated split return in return/volatility features. pit-features-v1 admits these because they carry the availability tag. Same values at scoring, so no skew, but wrong inputs in both.
- severity: S2
- root_cause_hint: finality and basis rules implemented only in the label/outcome paths.
- depends_on / downstream_effects: all models; regime terciles.
- owner_gate: none
- proposed_fix: new feature input rule version (e.g. inputs pit-availability-v1 + finality + price-basis-v1) beside the current tag.
- closure_criterion: synthetic bar with fetched_at before close is not used by the feature stage.
- required_tests: hermetic temp DB with a partial bar and a basis break.

## FG-24 | LINEAR_REGRESSION parameters are stored as family "ridge_regression"
- domain: G
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/algorithms.py:320 (LINEAR_REGRESSION -> fit_ridge alpha=0), 117, 142, 146 (fit_ridge always writes RIDGE_REGRESSION.value)
- quote: `ModelFamily.LINEAR_REGRESSION: lambda X, Y, **kw: fit_ridge(X, Y, alpha=kw.pop("alpha", 0.0), **kw)`
- failure_scenario: a linear model persisted to trained_models has family linear_regression while parameters_json.family is ridge_regression; any audit or dispatcher keyed on parameters.family misreports it. No scheduled caller today.
- severity: S3
- root_cause_hint: family hard-coded in the fitter.
- depends_on / downstream_effects: none scheduled
- owner_gate: none
- proposed_fix: pass the family into fit_ridge.
- closure_criterion: fit(LINEAR_REGRESSION) returns family linear_regression.
- required_tests: unit test on fit().

## FG-25 | BASELINE_RANDOM is a constant, not a random baseline
- domain: G
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/algorithms.py:89-93, 256-258
- quote: `generator = random.Random(parameters.get("seed", 42))` (inside predict_one, per row)
- failure_scenario: every row re-seeds with 42 and takes the first draw, so all predictions are identical (1.0 if base_rate exceeds that first draw, else 0.0). Any comparison against "random guessing" would compare against a constant. No caller uses it today (grep).
- severity: S3 (latent)
- root_cause_hint: generator created per call.
- depends_on / downstream_effects: none scheduled
- owner_gate: none
- proposed_fix: derive the per-row draw from seed + row index / observation id.
- closure_criterion: predictions vary across rows deterministically.
- required_tests: unit test on predict_batch.

## FG-26 | `--experimental` selection takes the newest trained model regardless of verdict or label version
- domain: G
- source_refs: TD-16; pipeline.yml stage 9 comment
- status: CONFIRMED-DEFECT (label-version handling; the experimental policy itself is by design)
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/selection.py:340-347 (candidates filtered by label_name only), 403-405 (`return pool[0]`); scripts/predict.py:84, 108 (label d5.abnormal_return, EXPERIMENTAL); .github/workflows/pipeline.yml:243-246; src/modeling/promotion.py:176-189 (incumbent retirement by label_name only)
- quote: `# EXPERIMENTAL: newest evaluated model ... return pool[0]`
- failure_scenario: pool[0] is the newest by trained_at with no filter on verdict, degeneracy or label_version (docstring says "newest evaluated"; status is EVALUATED for every persisted model, so it holds formally). When 8b succeeds, stage 9 scores with the pit model; when 8b fails or is disabled, the legacy model; when 8 fails but an older pit model is newest, that one. The model definition behind the experimental signals flips between label versions run to run without any field recording the switch beyond trained_model_id. Promoting a pit model retires the legacy ACTIVE model of the same label name and vice versa.
- severity: S2
- root_cause_hint: label_version is not part of selection or promotion scope.
- depends_on / downstream_effects: signals, outcomes, attribution; FG-27.
- owner_gate: PIT adoption decision
- proposed_fix: select/promote by (label_name, label_version); predict.py takes --label-version.
- closure_criterion: with a newer pit model present, `predict --label-version v1` scores the v1 model.
- required_tests: tests/modeling/test_model_quality_gate.py:269 test_experimental_policy_returns_the_newest_evaluated_model and :290 test_a_label_mismatch_is_not_rescued_by_the_gate exist (READ, not run); add a label-version case.

## FG-27 | Legacy and point-in-time models share one model identity (qualified_id)
- domain: G
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/domain/model_models.py:130-131 (`qualified_id = model_id:version`); scripts/train_models.py:367-388 (same model_id "ridge_abnormal_return"/"logistic_direction", version "v1" for both label versions; only feature_set_id differs); src/modeling/engine.py:313-315 (predictions carry the spec qualified_id); src/signals/strategy.py:177-190 (grouped by model_qualified_id)
- quote: `return f"{self.model_id}:{self.version}"`
- failure_scenario: a v1 (legacy-label) model and a pit-session-v1 model both appear as ridge_abnormal_return:v1. Signal generation keeps one prediction per qualified_id (newest trained), so the two definitions are treated as refits of one specification; any aggregate keyed on qualified_id (outcomes, attribution, dashboards) mixes leaked-label and PIT models. CLAUDE.md: a change of meaning is a new version.
- severity: S2
- root_cause_hint: label_version/feature_set not in the identity.
- depends_on / downstream_effects: FG-26, outcome v2 attribution.
- owner_gate: none (identity versioning is additive)
- proposed_fix: give the pit specification its own model_id or version (e.g. version "pit-v1"); never rewrite existing rows.
- closure_criterion: the two specifications have different qualified_ids.
- required_tests: synthetic train of both versions; assert distinct qualified_ids and no cross-version supersession in current_predictions.

## FG-28 | Calibration and drift monitoring have no scheduled caller
- domain: G
- source_refs: mission check
- status: ABSENT/NOT-IMPLEMENTED
- evidence_label: CONFIRMED (code)
- evidence: grep of src/, scripts/, .github/: src/modeling/calibration.py imported only by scripts/research_f6c.py (no workflow references it); ModelingEngine.detect_drift (src/modeling/engine.py:483-518) referenced only in tests/modeling/test_modeling.py (the paper detect_drift in src/paper/comparison.py:210 is a different function, called by run_paper_session.py); engine.evaluate computes compute_calibration only in the single split (engine.py:420-422); walk-forward classification metrics include a calibration table/ECE (evaluation.py:143-205)
- quote: n/a
- failure_scenario: a deployed or experimental model is never checked for feature drift or calibration decay after training; the only automatic check is retraining every run.
- severity: S2
- root_cause_hint: monitoring built, never wired.
- depends_on / downstream_effects: model quality between promotions.
- owner_gate: OWNER DECISION (whether to schedule monitoring; no workflow change by auditors)
- proposed_fix: owner decision.
- closure_criterion: a scheduled step writes drift/calibration records for the selected model.
- required_tests: hermetic test of the wired step on synthetic predictions.

## FG-29 | Cost-aware usefulness is labelled a diagnostic, not a backtest
- domain: G
- source_refs: 13 Nov §2.5
- status: IMPLEMENTED-TESTED-STATIC
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/evaluation.py:280-335 (docstring "THIS IS NOT A BACKTEST", `assumptions` key); src/modeling/walk_forward.py:625-650 (label_interval note: starts at the prior close, untradeable); stored only in walk_forward_runs.summary_json (walk_forward_schema.py:129), no other reader found
- quote: `"assumptions": "one round trip per event; equal weight; no sizing, capital or borrow model"`
- failure_scenario: minor: the persisted dict carries backtest-like keys (max_drawdown_of_cumulative_net, total_net) but no explicit "diagnostic_not_backtest" field; a future dashboard reader could present it as performance. Overlapping events are summed as if sequential.
- severity: S3
- root_cause_hint: label lives in the docstring, not the data.
- depends_on / downstream_effects: none today.
- owner_gate: none
- proposed_fix: add an explicit `kind: "diagnostic, not a backtest"` field in a new contract version.
- closure_criterion: persisted summary carries the field.
- required_tests: tests/modeling/test_walk_forward.py:300 test_costs_are_charged_once_per_traded_event, :309 test_noise_leaves_nothing_after_costs (READ, not run).

## FG-30 | `_clean_rows` (TD-26): complete-case over the union of features
- domain: G
- source_refs: TD-26 (register lines 1083-1110, 3235, 3627)
- status: RESOLVED-SINCE-REPORT (scheduled default; the non-default single split keeps the old behaviour)
- evidence_label: CONFIRMED (code)
- evidence: src/modeling/algorithms.py:36-54 (unchanged complete-case, no per-column report); walk-forward default first selects columns with >= 60% training coverage (walk_forward.py:231-248) and records per-fold dropped features and missing-feature exclusions (prepare_fold 316-327); fit_final does the same (657-680); single split passes every numeric feature to engine.train (train_models.py:689-704)
- quote: `if label is None or any(v is None for v in row): continue`
- failure_scenario: `--validation single` can still empty the fit set because of one sparse column and does not say which; the scheduled default no longer does (columns below coverage are dropped by name and reported).
- severity: S3 (non-default path)
- root_cause_hint: no feature selection in the single path.
- depends_on / downstream_effects: FG-18, FG-19 (single path).
- owner_gate: none
- proposed_fix: retire the single split or reuse select_features there.
- closure_criterion: single split reports dropped columns.
- required_tests: tests/modeling/test_walk_forward.py:174, 206 (READ, not run).

## FG-31 | Averaging predictions across historical models (12 Nov §F Signals)
- domain: G
- source_refs: 12 Nov §F Signals row; 13 Nov §2.6 S1
- status: RESOLVED-SINCE-REPORT (subject to FG-27)
- evidence_label: CONFIRMED (code)
- evidence: src/signals/strategy.py:145-190 (one prediction per model_qualified_id, newest trained, deterministic tie-break, horizon filter); scripts/generate_signals.py:166 (caller); src/modeling/inference.py scores with one selected model per run
- quote: `only the prediction of the MOST RECENTLY TRAINED model is kept`
- failure_scenario: averaging is gone. Predictions with an empty model_qualified_id are all kept (strategy.py:183-185) and would still be pooled; and because of FG-27 a legacy and a PIT model collapse into one key.
- severity: n/a (residual in FG-27)
- root_cause_hint: n/a
- depends_on / downstream_effects: FG-27
- owner_gate: none
- proposed_fix: see FG-27.
- closure_criterion: n/a
- required_tests: tests/signals/test_signal_output_consistency.py:59, 66, 78 (READ, not run).

## FG-32 | The deployed model's feature set is selected on all rows and is never itself evaluated out of sample
- domain: G
- source_refs: new
- status: PLAUSIBLE-DEFECT
- evidence_label: INFERENCE
- evidence: src/modeling/walk_forward.py:657-680 (fit_final reselects columns on all resolved rows); 316-318 (each fold selects its own columns); scripts/train_models.py:516-532 (deployed model's evaluation = pooled fold record)
- quote: `columns, dropped = select_features(rows, usable, feature_names, config.min_feature_coverage)`
- failure_scenario: the walk-forward evaluates the selection PROCEDURE; the deployed column set can differ from every fold's (e.g. a feature whose coverage rose in recent data). The gate then certifies a model whose exact specification has no out-of-sample record. Standard practice, but the persisted evaluation does not record the difference.
- severity: S3
- root_cause_hint: procedure-level evaluation, model-level claim.
- depends_on / downstream_effects: promotion decisions.
- owner_gate: none
- proposed_fix: persist the deployed columns beside each fold's columns and flag when they differ.
- closure_criterion: evaluation notes list the column-set difference.
- required_tests: synthetic dataset with late-arriving coverage.

## Not verifiable

- Any real-data behaviour: counts of legacy-leak events, pit exclusions, minute-bar coverage, how often cutoffs move (FG-13), whether NULL as_of rows exist (FG-15), whether model_evaluations ever had extra columns (FG-22): all need the protected databases. PROTECTED/INACCESSIBLE.
- D20 labels, `market.return_60d`, the protected experiment and the ledger: not opened. Legacy stage 5 still computes a d20 window (src/domain/impact_models.py:97) into event_study_returns; its consumers in the protected design were not examined. PROTECTED/INACCESSIBLE.
- Test results: no test was run (Section 3.3); every test cited above was located by name only. Report test counts (173 new, 6,639 full suite) are REPORTED, historical.
- GitHub execution of stages 6b/8b/11b and whether QUANT_PIT_PATH is set: not checked (no network). BLOCKED-BY-DECISION.
- Exhaustive list of research_labels readers outside training (dashboard, experiments, research_* scripts, autoresearch): not enumerated.
- src/modeling/calibration.py internals, feature_information.py, first_baseline.py, v4_baseline.py, src/research/*, src/outcomes/measurement_v2.py: not read beyond greps.
- Process note: one grep fallback listed test names under .venv/ (package tests, no project or protected data) because a command substitution came back empty; nothing else outside the allowed paths was read.

