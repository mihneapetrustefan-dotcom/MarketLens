# Findings D+E

Auditor: M01 read-only sweep, Domain D (fusion, canonical identity) and Domain E (market data, price basis, availability).
Working tree audited (branch fix-historical-retention, ~190 uncommitted modifications). No tests, scripts or project code were executed. Statuses ending in -STATIC mean code and matching test source were read, not run.

## Files read
- scripts/fuse_events.py:1-545 (full)
- src/fusion/engine.py:1-419 (full)
- src/fusion/corroboration.py:1-277 (full)
- src/fusion/blocking.py:1-164 (full)
- src/fusion/scoring.py:230-256 (best_match)
- src/data_access/fusion_schema.py:1-163 (full)
- src/events/retention.py:60-194, 405-580
- src/events/identity.py:1-557 (full)
- src/events/content_hash.py:55-94, grep of 191-204
- docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:20-154
- docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md:1-30, 70-95
- docs/quanonic/ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md (grep only)
- tests/scripts/test_fuse_events.py (test index)

Domain E additions: scripts/cache_price_candles.py:1-607 (full); src/marketdata/candle_availability.py:1-158 (full); src/marketdata/price_basis.py:1-218 (full); src/marketdata/calendar.py:1-207 (full); src/impact/polygon_connector.py:123-152, 204-230 (+grep); scripts/build_event_studies.py:1-271 (full); scripts/build_research_observations.py:1-75, 120-182; scripts/compute_features.py:228-243, 420-440 (+grep 119-201, 479); src/outcomes/pipeline.py:610-625; src/outcomes/measurement.py:100-161; src/portfolio/valuation.py:100-165; src/backtest/calendar.py:115-140, 180-250; src/marketdata/prices.py:165-195; src/marketdata/intraday.py:1-40, 470-524; src/capture/runner.py:830-858; src/impact/session_labels.py:140-175; src/modeling/dataset.py:55-80; scripts/build_anchor_v2_labels.py:1-30 (+grep); src/fusion/blocking.py; .github/workflows/pipeline.yml (grep of script invocations only); docs/TECHNICAL_DEBT_REGISTER.md:882-912 (TD-25), 2332-2360 (TD-20 T4), grep of headings; tests/marketdata/test_candle_availability.py, tests/marketdata/test_price_basis.py, tests/backtest/test_calendar.py (test name index only); tests/scripts/test_pipeline_fail_closed.py:25-86; tests/scripts/test_td35_scope_c_fusion_gate.py (test index).
Helper scripts: none were written or run (tmp_de folder never created).

## Mandatory check coverage
| Check | Item(s) | Status |
|---|---|---|
| fusion_contradictions duplicated every run | DE-01 | CONFIRMED-DEFECT |
| review cases reset | DE-02 | CONFIRMED-DEFECT |
| fusion_timeline restamping (D5) | DE-05 | CONFIRMED-DEFECT, fix BLOCKED by D5 until Stage 4 |
| resolved contradictions still force `contradicted` | DE-03 | CONFIRMED-DEFECT |
| substring denial markers (false positives) | DE-04 | CONFIRMED-DEFECT |
| canonical id change orphaning/duplicating studies & observations (TD-20, D3) | DE-06, DE-12, DE-13 | CONFIRMED-DEFECT / PLAUSIBLE (opt-in) |
| Q2 unchanged decision | DE-08 | PLAUSIBLE-DEFECT / BLOCKED-BY-DECISION |
| re-run / backfill, `--apply` twice | DE-11, DE-07 | CONFIRMED-DEFECT / PLAUSIBLE |
| referential integrity | DE-16 | CONFIRMED-DEFECT |
| N+1 loops | DE-15 | CONFIRMED-DEFECT (S3) |
| C4 fail-closed (code + test) | DE-09 | IMPLEMENTED-TESTED-STATIC |
| Scope C fusion input gate | DE-10 | IMPLEMENTED-TESTED-STATIC |
| fused attributes as features (PIT) | DE-14 | IMPLEMENTED-OPT-IN |
| price-basis-v1 / price_candle_vintages | DE-17, DE-27 | IMPLEMENTED-TESTED-STATIC / BLOCKED-BY-DECISION |
| mixed basis through INSERT OR IGNORE (split after first fetch) | DE-18, DE-21, DE-28 | CONFIRMED-DEFECT / PLAUSIBLE |
| SPY / benchmark basis (TD-25 403) | DE-19, DE-26 | CONFIRMED-DEFECT / PLAUSIBLE |
| pit-availability-v1 (close +15, volume 20:00 ET +15, unsupported venues) | DE-22 | IMPLEMENTED-TESTED-STATIC |
| intraday vs final candles | DE-20 | PLAUSIBLE-DEFECT |
| timezone / DST / holidays / half-days | DE-23 | IMPLEMENTED-TESTED-STATIC with S3 gap |
| every consumer: availability / basis; bypasses | Candle consumer table, DE-24, DE-25 | CONFIRMED-DEFECT (legacy bypass), PLAUSIBLE (valuation) |

## Candle consumer table
Columns: consumer -> reading function (path:line) -> applies pit-availability-v1? -> applies price-basis-v1 guard? -> scheduled in pipeline.yml? (grep of `run:` lines only; deployment status not verified)

| Consumer | Function / read | Availability rule | Basis check | In pipeline.yml |
|---|---|---|---|---|
| Event studies (Phase 6 legacy labels + pre-event baseline stats) | scripts/build_event_studies.py:96-121 `load_candles` (all 1d+1m rows), engine.build_study 234-245 | NO | NO (merges 1m and 1d, ignores fetched_at/source) | yes (line 179) |
| Research observations (Phase 7) | scripts/build_research_observations.py:128-132 (1d timestamps for window ends); features from event_studies (phase-6 stats) | NO (stats include event session — dataset.py REASON_PHASE6) | NO | yes (line 184) |
| Features (Phase 8) | scripts/compute_features.py:158 read, 185-201 `close_known`/`volume_known` | YES | NO | yes (line 208) |
| PIT labels pit-session-v1 | scripts/build_pit_labels.py:76-97 + src/impact/session_labels.py:149-156 `_bars_by_session` | YES (resolved-only bars, R0 by published close) | YES (guard from build_pit_labels) | yes (line 203) |
| PIT study / baseline | src/impact/pit_study.py:238-287, 334-410 | YES | YES (crossing / crossing_any, daily only) | via run_pit_baseline / pit stages (not verified) |
| Outcomes v1 (default) | src/outcomes/measurement.py:100-161 (reference = first bar stamp >= cutoff) | NO (stamp-based; conservative for daily bars) | NO (`_adjustment_factor` is always 1.0 since close == adjusted_close) | yes (line 264) |
| Outcomes v2 (opt-in) | src/outcomes/measurement_v2.py:161-176, 240-416; pipeline.py:618-620 | YES (imports candle_availability) | YES (guard only if pit) | yes (line 274, --method-version v2) |
| Anchor-v2 labels | scripts/build_anchor_v2_labels.py:62-66 | NO | NO | not found in workflows |
| TD-29/30 remediation | src/research/td29_td30_remediation.py:208-248 | YES | not seen (no guard import) | not verified |
| Portfolio valuation | src/portfolio/valuation.py:150-165 `prices_as_of` (stamp <= as_of) | NO (stamp-based; see DE-25) | NO | via evaluate_portfolio_risk (not verified) |
| Backtests | src/backtest/calendar.py:126-140, 183-250 | NO (stamp-based; fills strictly after stamp) | NO | run_backtest.yml (not verified) |
| Research close quote | src/marketdata/prices.py:174-178 | NO (latest by stamp; labelled RESEARCH, never tradeable per doc) | NO | n/a |
| Trading/paper freshness | src/trading/pricing.py, src/paper/freshness.py:169-191 | not audited in depth (research prices declared non-tradeable) | NO | n/a |
| First baseline (legacy model) | src/modeling/first_baseline.py:405-406 | NO | NO | not verified |
| Label readiness | src/impact/label_readiness.py:128, 345 (timestamps only) | n/a (reporting) | n/a | not verified |
| Intraday research view | src/marketdata/intraday.py:233-234 | closed-bar rule per docstring (not verified) | NO (mixed sources possible, DE-28) | n/a |
| Signals | scripts/generate_signals.py, src/signals/engine.py — no direct candle reads found by grep | n/a | n/a | yes |
| Dashboard | src/dashboard.py (7 reads) | display only | NO | yes |

## DE-01 | fusion_contradictions gains a fresh duplicate set on every run
- domain: D
- source_refs: src/fusion/corroboration.py; scripts/fuse_events.py; src/data_access/fusion_schema.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/fusion/corroboration.py:133-134, 161-162; scripts/fuse_events.py:335-341; src/data_access/fusion_schema.py:107-116
- quote: `contradiction_id=f"con-{uuid.uuid4().hex[:16]}",` / `INSERT OR REPLACE INTO fusion_contradictions (contradiction_id, ...`
- failure_scenario: FusionEngine starts from empty state each run and mints contradiction ids with uuid4. persist() writes them with INSERT OR REPLACE keyed on that uuid, so the REPLACE never matches. Canonical rows whose id is unchanged between runs (the normal case under report_set when membership is stable) are not pruned, so their old contradiction rows stay and a new identical set is appended. After N scheduled runs a canonical event with k contradictions has N*k rows. Any consumer counting contradictions (dashboards, quality metrics, review queues) is inflated with run count.
- severity: S2
- root_cause_hint: Stable-id remapping was applied to decisions, timeline and review cases but not to contradictions.
- depends_on / downstream_effects: DE-03 (contradictions feed corroboration state); DE-06 (retention keeps registered rows, so their contradictions are never cascaded either).
- owner_gate: none (D5 covers fusion_timeline only). Fix must not delete existing rows without an owner decision (precision requirement 7/8).
- proposed_fix: Derive contradiction_id deterministically from (persisted canonical_event_id, contradiction_type, field_name, report_id_a, report_id_b); for existing duplicates, add a versioned de-dup view rather than deleting rows.
- closure_criterion: Running persist() twice over the same synthetic input leaves COUNT(*) of fusion_contradictions unchanged.
- required_tests: temp-dir SQLite; two reports with conflicting attribute; run fuse persist twice; assert row count stable and ids identical.

## DE-02 | Review cases have `resolved` reset to 0 on every run
- domain: D
- source_refs: scripts/fuse_events.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/fuse_events.py:355-362
- quote: `stable_review = f"rev-{hashlib.sha1(f'{r.report_id}|{r.reason.value}'...` / `INSERT OR REPLACE INTO fusion_review_cases (... resolved) VALUES (?,?,?,?,?,?,?)` / `..., _iso(r.created_at), 0))`
- failure_scenario: A human marks review case rev-X resolved=1. The next scheduled fuse_events --apply regenerates the same case (same report_id|reason), INSERT OR REPLACE deletes the row and reinserts it with resolved=0 and a new created_at (engine _now()). Human review work is silently erased every run; created_at never reflects first detection. canonical_event_id is also rewritten, moving the case between groups.
- severity: S2
- root_cause_hint: INSERT OR REPLACE used for a table that holds human-owned state.
- depends_on / downstream_effects: any review workflow; D8 (first-seen preservation) also violated for created_at.
- owner_gate: D8 (preserve first-seen evidence for unchanged content) — current behaviour conflicts with D8 for review cases.
- proposed_fix: INSERT ... ON CONFLICT(review_id) DO UPDATE that never touches resolved/created_at; or INSERT OR IGNORE plus separate update of canonical_event_id recorded as history.
- closure_criterion: resolved=1 and original created_at survive a re-run.
- required_tests: synthetic temp DB; create review case; set resolved=1; rerun persist; assert resolved==1 and created_at unchanged.

## DE-03 | Contradictions (including resolved ones) force CONTRADICTED/RETRACTED; resolution is never persisted or loaded
- domain: D
- source_refs: src/fusion/corroboration.py; src/fusion/engine.py; src/data_access/fusion_schema.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/fusion/corroboration.py:191-197, 252; src/fusion/engine.py:201-206, 223-244; src/data_access/fusion_schema.py:107-116
- quote: `if any(c.contradiction_type == ContradictionType.RETRACTION for c in contradictions):` / `return CorroborationState.RETRACTED` / (only compute_quality_confidence filters `not c.resolved`)
- failure_scenario: determine_corroboration_state ignores `c.resolved`; only quality_confidence respects it. A denial later resolved (e.g. a "denies" report that was a false positive) still sets corroboration_state=contradicted and lifecycle DENIED. In addition fusion_contradictions has no `resolved` column and the engine rebuilds contradictions from scratch every run, so a resolution can never be recorded or survive; the state is a pure function of substring matches (see DE-04).
- severity: S1 (corroboration_state / lifecycle_state / has_contradictions are canonical attributes consumed downstream)
- root_cause_hint: resolution concept modelled in the domain class but not in persistence or state derivation.
- depends_on / downstream_effects: DE-04; any feature or signal reading corroboration_state or lifecycle_state.
- owner_gate: none; a semantics change would need a new versioned state recipe (research-correctness rule).
- proposed_fix: filter `not c.resolved` in determine_corroboration_state; persist resolution in an append-only table keyed by a deterministic contradiction id; version the derivation.
- closure_criterion: a resolved denial no longer yields CONTRADICTED; resolution survives re-run.
- required_tests: pure-function test of determine_corroboration_state with resolved=True denial; persistence round-trip in temp DB.

## DE-04 | Substring denial/cancellation/retraction markers produce false positives that force state and force merges
- domain: D
- source_refs: src/fusion/corroboration.py; src/fusion/engine.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/fusion/corroboration.py:52-58, 86-104; src/fusion/engine.py:288-303
- quote: `_RETRACTION_MARKERS = ["retracts", "retracted", "withdraws the report", "correction:", ...]` / `if any(marker in text for marker in _RETRACTION_MARKERS):`
- failure_scenario: Plain `in` substring over lowercased title+description+first excerpt, no word boundaries, no negation, no subject check. Concrete false positives:
  - "Market correction: Nasdaq falls 10%" -> RETRACTION (corroboration RETRACTED, lifecycle RETRACTED).
  - "Company retracted its guidance" / "retracted full-year outlook" -> RETRACTION.
  - "A spokesperson declined to confirm the talks" (standard rumour boilerplate that SUPPORTS the report) -> DIRECT_DENIAL.
  - "FDA denied approval for drug X" (the event itself is a regulatory denial) -> DIRECT_DENIAL of the regulatory event.
  - "Flights cancelled due to storm", "abandoned mine", "investor walks away with 30% gain", "scrapped tariffs" -> CANCELLATION.
  - "did not deny the report" / "never denied" -> DIRECT_DENIAL (negation inverts meaning).
  - "undenied", "re-cancelled" etc. also match (no word boundary).
  In engine.py:297 a detected denial also forces a MERGE on a merely POSSIBLE/NEEDS_REVIEW score, so a false positive both mislabels and wrongly fuses groups (changing report_set ids, see DE-06).
- severity: S1
- root_cause_hint: lexicon matching without tokenisation, negation or target scoping.
- depends_on / downstream_effects: DE-03; canonical identity churn (DE-06).
- owner_gate: none; changing detection is a new versioned recipe.
- proposed_fix: word-boundary regex, negation window, require subject/target match to the canonical event, drop "correction:" (or require it at string start of a newswire correction notice), and stop using denial detection to force merges on marginal scores.
- closure_criterion: the listed strings classify as None (or as the correct event) in a synthetic test.
- required_tests: table-driven unit test of detect_denial over the strings above (synthetic EventReport objects only).

## DE-05 | fusion_timeline: occurred_at restamped every run AND stable key collapses distinct entries
- domain: D
- source_refs: scripts/fuse_events.py; src/fusion/engine.py; D5
- status: CONFIRMED-DEFECT (restamp is known and frozen under D5; key collision is a separate loss not documented in D5)
- evidence_label: CONFIRMED (code), CONFIRMED (doc) for D5
- evidence: scripts/fuse_events.py:343-353; src/fusion/engine.py:72-84, 159-163, 174-183, 212-215, 239-244; docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:28, 100-103
- quote: `stable_entry = f"tl-{hashlib.sha1(f'{id_map.get(t.canonical_event_id)}|{t.entry_type.value}|{t.report_id}'...` / `occurred_at=self._now(),`
- failure_scenario: (a) occurred_at is the run's wall clock, so every run overwrites all timeline timestamps; state_as_of() reconstruction from persisted rows is meaningless. (b) The key (canonical id, entry_type, report_id) is NOT unique per entry: one merged report can emit two STATE_CHANGE entries (corroboration change at engine.py:212-215 and lifecycle change at 239-244), several ATTRIBUTE_CHANGE entries (one per new attribute, 179-183), and several CONTRADICTION entries (159-163). All collapse to one row; the last write wins within the same run. E.g. a denial report produces corroboration single_source->contradicted and lifecycle reported->denied; only the lifecycle row survives.
- severity: S2
- root_cause_hint: deterministic-key retrofit chose a non-unique tuple.
- depends_on / downstream_effects: any audit trail reliance on fusion_timeline.
- owner_gate: D5 — "freeze and retain as diagnostic; the lossy mechanism is not extended; writes stop at Stage 4"; owner-decisions §5.4 states Stage 1 must not change fusion_timeline behaviour. A fix is therefore BLOCKED until Stage 4; the item is recorded so Stage 4 does not inherit the collision. Conflict: none with D1-D10 as long as nothing is changed now.
- proposed_fix: at Stage 4, append-only versioned canonical history replaces the table; do not patch the current writer.
- closure_criterion: Stage 4 design explicitly addresses entry uniqueness and first-seen time; existing rows untouched.
- required_tests: (Stage 4) synthetic denial merge producing two STATE_CHANGE entries; assert both persisted.

## DE-06 | Identity registration makes every written id "protected": superseded report_set rows are never pruned and reports end up in two canonical events
- domain: D
- source_refs: scripts/fuse_events.py; src/events/identity.py; src/events/retention.py; D3
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/fuse_events.py:227-231, 262-271, 282-294; src/events/identity.py:282-322, 539-556; src/events/retention.py:468-486, 520-522
- quote: `protected_ids=identity.ids_with_lineage(conn))` / `identity.register_identity(conn, assignments[...], note="written by fuse_events")` / `if canonical_id in protected: ... KEEP_IDENTITY_EVIDENCE`
- failure_scenario: Under the default report_set scheme (D3), run 1 writes ce-A for reports {r1,r2} and registers ce-A in canonical_event_identity. Run 2: new report r3 joins the group, new id ce-B = hash{r1,r2,r3}. Retention would classify ce-A as DELETE_RECOMPUTED, but ce-A is in ids_with_lineage (it was registered), so it is KEPT. No transition is recorded (the rename branch only fires when legacy_id != cid, which never happens under report_set). Result: canonical_events now holds ce-A AND ce-B, canonical_event_reports links r1,r2 to both, both have status 'active' identity, and no alias connects them. Every membership change adds another live duplicate. Downstream consumers that iterate canonical_events (research observations, event studies, signals — to be confirmed in DE consumer sweep) see the same occurrence multiple times: duplicate observations, overlapping labels, inflated sample counts. The design intent (KEEP history + transition) is only half implemented: history is kept but not marked superseded and not linked.
- severity: S1
- root_cause_hint: T4 "register every id" plus "protect every registered id" without a supersession/merge transition for report_set membership changes.
- depends_on / downstream_effects: research_observations / event_studies / signals keyed on canonical id (consumer sweep below); TD-20.
- owner_gate: D3 (retain report_set; lineage via TD-20 transitions/aliases). A fix that records a `merge`/`supersession` transition for report_set membership changes is consistent with D3; any identity migration is not.
- proposed_fix: when a produced id's report set strictly contains (or overlaps) a kept registered id's report set, record a supersession/merge transition (old->new) and set identity status 'superseded'; consumers read only active ids or resolve via aliases.
- closure_criterion: after a synthetic membership change, exactly one active canonical id exists for the group and the old id resolves via canonical_event_aliases.
- required_tests: temp DB; run persist with {r1,r2}, then {r1,r2,r3}; assert one active identity, one transition, no report linked to two active canonical events.

## DE-07 | Nondeterministic candidate tie-break on uuid4 engine ids
- domain: D
- source_refs: src/fusion/blocking.py; src/fusion/engine.py; src/fusion/scoring.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the tie-break; INFERENCE for reachability frequency
- evidence: src/fusion/blocking.py:152-158; src/fusion/engine.py:98, 288-319; src/fusion/scoring.py:246-249
- quote: `return (-hits, (event.fingerprint or "") if event else "", event_id)` / `canonical_event_id=f"cev-{uuid.uuid4().hex[:16]}",`
- failure_scenario: The last tie-breaker is the engine-minted uuid4 id, which differs every run. Two canonical events with equal hit counts and equal fingerprint arise when report B scores POSSIBLE/NEEDS_REVIEW against E1 and is deliberately spun off as E2 (engine.py:305-319) with the same type/entities/3-day bucket. A later-processed report C that is SAME_EVENT with both is attached to whichever ranks first; best_match returns the first SAME_EVENT. Grouping then differs run to run, report_set ids churn, and each churn adds a protected duplicate (DE-06). tests/fusion/test_blocking_determinism.py exists (not read in detail yet) — determinism test likely covers fingerprint tiebreak but cannot cover uuid ties.
- severity: S2
- root_cause_hint: last-resort key is a random id.
- depends_on / downstream_effects: DE-06; Q2 decided_at churn (DE-08).
- owner_gate: none.
- proposed_fix: tie-break on a content-derived key (sorted report ids of the candidate or first report id).
- closure_criterion: identical input in two processes with different PYTHONHASHSEED and uuid streams yields identical groupings.
- required_tests: synthetic three-report scenario with equal fingerprints; run engine twice with patched uuid; assert same grouping.

## DE-08 | Q2 "unchanged decision" recipe is defeated by batch-order effects; changed decisions overwrite history
- domain: D
- source_refs: src/events/content_hash.py; scripts/fuse_events.py; docs Stage 1 report; owner decisions Q2/D8
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for recipe and overwrite; INFERENCE for churn rate
- evidence: src/events/content_hash.py:57-69, 201-204; scripts/fuse_events.py:152, 301-330; docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:121-123
- quote: `fields = ("canonical_event_id", "state", "method", "candidate_count", "score", "reason")` / `SELECT event_id FROM events ORDER BY publication_time DESC, event_id`
- failure_scenario: Implemented recipe fusion-decision-eq-v1 extends the owner's proposed Q2 tuple with score and reason (documented in Stage 1 report; Q2 itself is listed as an open question in the owner-decisions doc and no record of owner approval of the extension was found). Reports are fused NEWEST FIRST, so every new report enters the blocking index before older reports are re-decided; older reports' candidate_count, score/reason and the report_set canonical_event_id change whenever a newer report lands in their block or group. Every such change is "changed", so decided_at is replaced by the current run time via INSERT OR REPLACE and the earlier decided_at (and earlier decision) is lost — the D8 preservation applies only to groups untouched by new data, and no history of decision versions is kept (precision requirement 7: temporal history additive). Additionally, newest-first ordering means an old report's grouping depends on reports published later (canonical state is a current view, not point-in-time).
- severity: S1 (decided_at is a candidate availability clock for platform-basis experiments)
- root_cause_hint: equality defined on outputs that depend on global batch state; destructive upsert.
- depends_on / downstream_effects: TD-35 Stage 3/4 availability; DE-06; DE-07.
- owner_gate: Q2 (open / extension not evidenced as approved), D8, D3. BLOCKED-BY-DECISION for the definition; the overwrite-loses-history part is a defect independent of Q2.
- proposed_fix: owner to confirm Q2; append decision versions (decision_id, version) instead of replacing; process in chronological order for PIT-faithful decisions or record ordering explicitly.
- closure_criterion: owner decision recorded; changed decisions append a version row; first decided_at retrievable.
- required_tests: synthetic temp DB; fuse {r_old}; then add newer r_new in same block; assert r_old's original decided_at is still retrievable.

## DE-09 | C4 fail-closed on engine errors
- domain: D
- source_refs: scripts/fuse_events.py; src/fusion/engine.py; docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md §C4
- status: IMPLEMENTED-TESTED-STATIC (tests/scripts/test_pipeline_fail_closed.py:38-75 TestFusionFailsClosedOnReportErrors: injected process_report error -> exit 1, canonical snapshot unchanged, consumption count unchanged; dry-run also exits 1; tests/scripts/test_td35_scope_c_fusion_gate.py:536 asserts the pipeline step counts a nonzero fusion exit as failure). Tests not run.
- evidence_label: CONFIRMED (code)
- evidence: scripts/fuse_events.py:465-481, 520-529; src/fusion/engine.py:331-338
- quote: `if stats.errors:` / `conn.rollback()` / `return 1`
- failure_scenario: none found. Residual: persist() exceptions are caught at 525-529 with rollback + re-raise (fail closed).
- severity: S3 (residual only)
- root_cause_hint: n/a
- depends_on / downstream_effects: pipeline.yml step handling.
- owner_gate: none
- proposed_fix: n/a
- closure_criterion: a test injecting a process_report exception asserts exit 1 and zero canonical writes.
- required_tests: as above, temp DB.

## DE-10 | Scope C fusion input gate (TD-35 Stage 2)
- domain: D
- source_refs: src/pipeline/fusion_input_gate.py; scripts/fuse_events.py; docs/QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md (not re-read)
- status: IMPLEMENTED-TESTED-STATIC (tests/scripts/test_td35_scope_c_fusion_gate.py, ~30 tests incl. no-populate-run, digest mismatch, ambiguous order, dry-run rejection, same-transaction, no workflow bypass; tests/scripts/test_td35_manifest_v2.py). Tests not run.
- evidence_label: CONFIRMED (code)
- evidence: scripts/fuse_events.py:424-455; src/pipeline/fusion_input_gate.py:291-408
- quote: `_reject("no_populate_run", ...` / `if not limited and seen != set(admitted.attributed):`
- failure_scenario: none found. Residual: (a) under `--limit` the completeness check is skipped by design (line 406); retention keeps out-of-scope rows (KEEP_OUT_OF_SCAN_SCOPE), acceptable; (b) the gate verifies INPUT only and does not protect against output-side defects DE-01/02/05/06.
- severity: S3
- root_cause_hint: n/a
- depends_on / downstream_effects: none
- owner_gate: D10 / constraint A satisfied as designed.
- proposed_fix: none.
- closure_criterion: n/a
- required_tests: existing.

## DE-11 | Idempotency of `fuse_events.py --apply` run twice
- domain: D
- source_refs: scripts/fuse_events.py; tests/scripts/test_fuse_events.py
- status: CONFIRMED-DEFECT (partial idempotency; existing test too narrow)
- evidence_label: CONFIRMED (code)
- evidence: tests/scripts/test_fuse_events.py:142-147; scripts/fuse_events.py:335-362
- quote: `self.assertEqual(self._count("canonical_events"), first)` (only table checked)
- failure_scenario: Second identical run: canonical_events, reports, participants, decisions (decided_at preserved if unchanged) and identity rows are stable. NOT stable: fusion_contradictions grows (DE-01); fusion_timeline.occurred_at restamped (DE-05); fusion_review_cases.created_at restamped and resolved reset (DE-02). The only rerun test uses a fixture without contradictions or reviews and checks only COUNT(canonical_events).
- severity: S2
- root_cause_hint: idempotency asserted on one table.
- depends_on / downstream_effects: DE-01, DE-02, DE-05.
- owner_gate: D5 for timeline only.
- proposed_fix: rerun test snapshotting every fusion table (timeline excluded under D5) and asserting equality.
- closure_criterion: snapshot equality with a contradiction-bearing fixture.
- required_tests: synthetic denial + attribute-conflict fixture in a temp dir; two --apply runs; compare table dumps.

## DE-12 | Canonical id changes: downstream tables keyed on canonical id, and what happens on change
- domain: D
- source_refs: scripts/build_event_studies.py; scripts/cache_price_candles.py; scripts/build_research_observations.py; scripts/compute_features.py; scripts/generate_signals.py; src/events/retention.py docstring; TD-20, TD-27
- status: CONFIRMED-DEFECT (consequence of DE-06 under D3 report_set; dangling-reference half REPORTED as mitigated by T4 retention)
- evidence_label: CONFIRMED (code) for keys and fan-out; REPORTED for historical counts
- evidence: scripts/cache_price_candles.py:157-175; scripts/build_event_studies.py:90-93, 207, 222-246; scripts/build_research_observations.py:120-123, 151-154; scripts/compute_features.py:424-431; scripts/generate_signals.py:208; src/events/retention.py:76-94
- quote: `study_id_for(event_id, instrument_id)` / `observation_id_for(event_id, instrument_id)` / `FROM canonical_events ce JOIN canonical_event_participants cep ...`
- failure_scenario: Keyed on canonical id: event_studies.event_id (+study_id hash) and its returns/volume/volatility children, research_observations.event_id (+observation_id hash), signals (generate_signals.py:208), compute_features LEFT JOIN, fusion_decisions/timeline/contradictions/review_cases. On a membership change under report_set: (1) before T4 registration the old row was pruned and references dangled (REPORTED: 1,166 observations, TD-20/TD-27). (2) Now (DE-06) the old row is kept and active, so resolve_event_instruments (all canonical_events, no status filter) returns BOTH ids; build_event_studies writes one study per id; build_research_observations creates two observations for one occurrence and instrument. The modelling dataset gets duplicated samples (inflated n; leakage across CV folds when copies split). No alias links them.
- severity: S1
- root_cause_hint: DE-06; dependent tables keyed on a membership-derived id.
- depends_on / downstream_effects: DE-06; modelling datasets; signals.
- owner_gate: D3 (report_set retained; lineage via TD-20 transitions/aliases). Rekeying dependent tables is an identity migration needing separate approval.
- proposed_fix: record supersession transitions (DE-06); make resolve_event_instruments and dataset builders select only active, non-superseded identities; add audit "one active canonical id per report".
- closure_criterion: synthetic membership change yields one study and one observation per occurrence.
- required_tests: temp DB: fuse {r1,r2}; build studies/observations; add r3; refuse; rebuild; assert one observation per (occurrence, instrument).

## DE-13 | Fingerprint scheme (opt-in) silently merges engine groups sharing a fingerprint
- domain: D
- source_refs: scripts/fuse_events.py; src/events/identity.py; src/fusion/engine.py
- status: PLAUSIBLE-DEFECT (path is IMPLEMENTED-OPT-IN; not the production default under D3)
- evidence_label: CONFIRMED (code) for overwrite mechanics; INFERENCE for frequency
- evidence: scripts/fuse_events.py:201-211, 236-265; src/events/identity.py:263-269; src/fusion/engine.py:305-319
- quote: `id_map = {engine_id: assignment.canonical_event_id ...}` / `INSERT OR REPLACE INTO canonical_events (`
- failure_scenario: With --identity-scheme fingerprint, two engine events the engine deliberately kept SEPARATE (POSSIBLE_SAME / NEEDS_REVIEW spin-off) but sharing type/entities/3-day bucket get one id. The second INSERT OR REPLACE overwrites the first's attributes and states; reports and participants union. The review case says "a separate event was created rather than merging" while the persisted data merged them.
- severity: S2 (opt-in)
- root_cause_hint: id derivation collapses distinctions the engine made.
- depends_on / downstream_effects: any future identity migration.
- owner_gate: D3 — input to the separate migration design.
- proposed_fix: detect id_map collisions (two engine ids -> one cid) and fail closed or record an explicit merge transition.
- closure_criterion: collision detected in a synthetic test.
- required_tests: synthetic two-group same-fingerprint fixture with scheme=fingerprint.

## DE-14 | Fusion output is a current-state view; fused attributes used as "contemporaneous" features
- domain: D
- source_refs: scripts/fuse_events.py; scripts/build_research_observations.py; scripts/compute_features.py; src/modeling/dataset.py; TD-32
- status: IMPLEMENTED-OPT-IN (exclusion only under pit-features-v1); legacy path still admits them
- evidence_label: CONFIRMED (code), CONFIRMED (doc) TD-32
- evidence: scripts/fuse_events.py:152; src/fusion/engine.py:196-206; scripts/build_research_observations.py:27-33, 151-154, 181-182; scripts/compute_features.py:424-431; src/modeling/dataset.py:64, 72, 117
- quote: `add_feature("quality_confidence", FeatureNamespace.EVENT, fusion_conf, contemporaneous=True)` / `REASON_FINAL_STATE = "final fused state: may include reports published after the cutoff (TD-32)"`
- failure_scenario: quality_confidence / independent_source_count are computed over every report fused at run time, including reports published after the cutoff and later (substring) contradictions, yet stored with as_of = cutoff. dataset.py excludes them only under PIT_FEATURE_POLICY; LEGACY_FEATURE_POLICY ("all-numeric-v1") admits them.
- severity: S1 (legacy policy)
- root_cause_hint: canonical events have no versioned history (Stage 4 pending).
- depends_on / downstream_effects: legacy models/baselines.
- owner_gate: D5/Stage 4; TD-32 open.
- proposed_fix: make PIT policy the default for new experiments; label legacy results.
- closure_criterion: no experiment can select the legacy policy without an explicit label.
- required_tests: dataset builder test asserting FINAL_STATE_FEATURES excluded by default.

## DE-15 | N+1 and quadratic loops in fusion
- domain: D
- source_refs: scripts/fuse_events.py; src/data_access/event_repository.py; src/fusion/engine.py; src/events/retention.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/fuse_events.py:152-161 (repo.get per id; event_repository.py:353-355 plus 3 hydration queries); scripts/fuse_events.py:302-311 (SELECT per decision); src/fusion/engine.py:89-90, 202, 262 (linear scans); src/events/retention.py:575-578
- quote: `for row in conn.execute(sql, params).fetchall(): event = repo.get(row["event_id"])`
- failure_scenario: ~5 queries per report plus O(reports x contradictions) scans on a full rebuild every run; acceptable at ~1.5k reports, degrades with corpus growth.
- severity: S3
- root_cause_hint: per-row hydration.
- depends_on / downstream_effects: pipeline duration.
- owner_gate: none
- proposed_fix: bulk hydrate; index contradictions by canonical id; batch SELECT stored decisions.
- closure_criterion: O(1) queries per table per run.
- required_tests: query-count test using sqlite3 trace callback on a synthetic DB.

## DE-16 | Referential integrity of fusion tables not enforced
- domain: D
- source_refs: src/data_access/fusion_schema.py; scripts/fuse_events.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/data_access/fusion_schema.py:70-141; scripts/fuse_events.py:304, 340, 352, 361
- quote: `canonical_event_id TEXT NOT NULL,` (no REFERENCES) / `id_map.get(c.canonical_event_id)`
- failure_scenario: No foreign keys (canonical_event_reports.report_id -> events; *.canonical_event_id -> canonical_events). persist() uses id_map.get(), so an unmapped engine id becomes NULL silently in fusion_decisions / fusion_review_cases (nullable) and an IntegrityError only for NOT NULL tables. Integrity is checked only by audit scripts after the fact.
- severity: S2
- root_cause_hint: SQLite FKs not declared; lenient dict access.
- depends_on / downstream_effects: TD-27.
- owner_gate: none (additive).
- proposed_fix: id_map[...] (KeyError = fail closed); integrity check inside the persist transaction.
- closure_criterion: persist fails closed on any unmapped id.
- required_tests: synthetic engine output with a dangling decision id.

## DE-17 | price-basis-v1 and price_candle_vintages on incremental daily fetches
- domain: E
- source_refs: scripts/cache_price_candles.py; src/marketdata/price_basis.py; docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md (not re-read)
- status: IMPLEMENTED-TESTED-STATIC (tests/marketdata/test_price_basis.py:49-156: no break, unknown fetch time fails closed, mixed sources reported, suspicion only, refetch idempotent, new basis kept aside, break not recorded as coverage, open vintage, benchmark checked). Tests not run.
- evidence_label: CONFIRMED (code)
- evidence: scripts/cache_price_candles.py:301-329, 356-380, 398-428; src/marketdata/price_basis.py:100-159
- quote: `if vintage is not None: return "basis_break", store_vintage(...)` / `if first is None or second is None: return found[0]`
- failure_scenario: none on the incremental path. Limits: DE-18 (non-incremental bypass), DE-21 (minute bars), DE-27 (no resolution path).
- severity: S3
- root_cause_hint: n/a
- depends_on / downstream_effects: guarded consumers in the table.
- owner_gate: rebasing history is an owner decision (price_basis.py:44-46).
- proposed_fix: none.
- closure_criterion: n/a
- required_tests: existing.

## DE-18 | Non-incremental daily fetch skips the vintage check AND ignores an open vintage, so bases mix through INSERT OR IGNORE
- domain: E
- source_refs: scripts/cache_price_candles.py; src/marketdata/price_basis.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/cache_price_candles.py:265-298, 383-395, 417-427, 521-530
- quote: `vintage = open_vintage(conn, instrument_id) if incremental else None` / `if through is None: return start, needed_end, False`
- failure_scenario: Instrument X has daily rows from Jan to Jun 2026, fetched 2026-05-01 (basis B1). A 2:1 split happens on 2026-06-15. Then an older event is added (for example by TD-20 T5 archive-aware scanning or a backfill), which moves d_start = min(anchors) - 250 days before every recorded range_start. covered_through() (WHERE range_start <= start) returns None, so plan_daily_fetch returns incremental=False. refresh_daily then runs NO check_vintage and ignores any open vintage. INSERT OR IGNORE adds every session not already stored on basis B2 beside the stored B1 rows, and record_request marks the whole range as covered. No inconsistent check is recorded, so PriceBasisGuard.crossing() returns None. Every return that spans the join is a fabricated move of about -50% or +100%, and it passes the price-basis-v1 guard. Only suspected_breaks() would report it.
- severity: S1
- root_cause_hint: the vintage logic is keyed on "incremental" rather than on "rows already stored".
- depends_on / downstream_effects: guarded consumers (PIT labels, outcomes v2, pit_study) silently accept the mixed series.
- owner_gate: none for the fix; repairing rows that are already mixed is a history rewrite (owner decision).
- proposed_fix: run check_vintage whenever the fetched range overlaps stored sessions, and honour an open vintage on every path.
- closure_criterion: a synthetic split plus an earlier anchor yields a recorded break and no B2 rows in price_candle_cache.
- required_tests: temp DB with a fake connector returning B1 then B2 bars, then an older anchor; assert the series stays on one basis.

## DE-19 | Failed or forbidden provider fetches are recorded as covered and never retried (includes TD-25 SPY 403)
- domain: E
- source_refs: src/impact/polygon_connector.py; scripts/cache_price_candles.py; TD-25
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code); REPORTED (TD-25 403s)
- evidence: src/impact/polygon_connector.py:136-145, 214-223; scripts/cache_price_candles.py:144-152, 239-262, 424-427, 563-569; docs/TECHNICAL_DEBT_REGISTER.md:882-912
- quote: `logger.error("Polygon minute fetch failed for '%s': %s", ticker, exc)` / `return []`, then `record_request(conn, BENCHMARK_INSTRUMENT_ID, "1m", m_start, m_end, n)`
- failure_scenario: The connector turns every failure (403, 429, 5xx, network error, unexpected status) into an empty list. The caller stores 0 rows and records the request. Once requested_at is past range_end, is_range_cached() is True for good. With the SPY minute 403 (TD-25), each event day's benchmark minute window is permanently recorded as "covered, empty". Intraday abnormal returns for those days stay unmeasurable, and fixing the entitlement later will not backfill them. Daily fetches behave the same way: a transient failure records [d_start, now] as covered, and later runs only fetch incrementally from `through - 10 days`, which leaves a permanent hole.
- severity: S1
- root_cause_hint: "empty" and "failed" cannot be told apart.
- depends_on / downstream_effects: event studies, intraday labels, outcomes.
- owner_gate: the TD-25 benchmark and entitlement decision is still open.
- proposed_fix: return a failure status from the connector; record coverage only on success.
- closure_criterion: a 403 leaves the range uncovered so it is retried.
- required_tests: fake connector raising HTTPError 403; assert no price_cache_requests row is written.

## DE-20 | A partial-day daily bar is stored as final and never replaced; it can also open a false basis break
- domain: E
- source_refs: scripts/cache_price_candles.py; src/marketdata/candle_availability.py; src/impact/polygon_connector.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the mechanics; INFERENCE that the provider tier returns an in-progress day aggregate
- evidence: scripts/cache_price_candles.py:290, 236, 313-318, 342-353, 390-394; src/impact/polygon_connector.py:142; src/marketdata/candle_availability.py:117-149
- quote: `needed_end = min(end, now)` / `VINTAGE_TOLERANCE = 0.005` / `INSERT OR IGNORE INTO price_candle_cache`
- failure_scenario: Scheduled runs happen during the US session (recent commits at 17:37 and 20:10 UTC). If Polygon returns today's aggregate (status DELAYED is accepted), the partial close and volume are stored with INSERT OR IGNORE and never overwritten. pit-availability-v1 works from the stamp only, not from fetched_at, so after 16:15 ET the partial bar counts as the official close and its volume as final. On the next incremental fetch, check_vintage compares the final close with the stored partial close. An intraday move above 0.5% records consistent=0 and opens a permanent vintage: the instrument (or SPY) series is frozen.
- severity: S1
- root_cause_hint: the fetch is not capped at the last completed session, and availability is not tied to fetch time.
- depends_on / downstream_effects: DE-26, DE-27.
- owner_gate: none.
- proposed_fix: cap the daily fetch at the last session whose close_available_at <= now; treat a bar with fetched_at < close_available_at as unavailable.
- closure_criterion: a synthetic same-day bar is neither stored nor treated as available.
- required_tests: fake connector returning a same-day bar at 15:00 ET.

## DE-21 | Minute bars have no basis check, and event studies merge them with daily bars
- domain: E
- source_refs: scripts/cache_price_candles.py; src/marketdata/price_basis.py; scripts/build_event_studies.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code); INFERENCE for how often it happens
- evidence: scripts/cache_price_candles.py:141-152, 557-569; src/marketdata/price_basis.py:108-125; scripts/build_event_studies.py:96-121
- quote: `n = store_candles(conn, instrument_id, "1m", candles)`
- failure_scenario: Minute bars are inserted without a vintage check, and no 1m check is ever recorded, so the guard cannot see a break at minute level. Minute bars fetched after a split (basis B2) end up beside a frozen B1 daily series (DE-27). build_event_studies merges both into one series, so a study can take price_before from a minute bar and price_after from a daily bar on another basis.
- severity: S1
- root_cause_hint: vintage handling exists for 1d only.
- depends_on / downstream_effects: legacy event studies, intraday windows.
- owner_gate: none.
- proposed_fix: refuse minute fetches while a daily vintage is open; record checks per interval.
- closure_criterion: a synthetic split produces no mixed-basis study.
- required_tests: fake connector with a split between the daily and the minute fetch.

## DE-22 | pit-availability-v1 rule
- domain: E
- source_refs: src/marketdata/candle_availability.py; src/marketdata/calendar.py
- status: IMPLEMENTED-TESTED-STATIC (tests/marketdata/test_candle_availability.py:24-147: close +15 min, not published exactly at the close, volume at 20:00 ET, DST in both directions, holidays and weekends unresolved, early closes, crypto, BVB unsupported, naive timestamps, unresolved never known). Tests not run.
- evidence_label: CONFIRMED (code)
- evidence: src/marketdata/candle_availability.py:67-75, 97-158
- quote: `return _unresolved(f"no verified close-time rule for venue of {instrument_id!r}")`
- failure_scenario: The rule matches the spec, and venues without a rule get nothing. Residuals: (a) availability depends on the stamp only, not on fetched_at (DE-20); (b) every instrument with the `us_and_intl-` prefix gets the NYSE calendar (INFERENCE: a non-US listing would get the wrong rule); (c) the crypto rule is unverified, as the docstring says; (d) volume uses 20:00 ET even on early-close days, which is conservative.
- severity: S3
- root_cause_hint: n/a
- depends_on / downstream_effects: DE-20.
- owner_gate: none.
- proposed_fix: add a fetched_at condition; take the venue from the exchange, not from the id prefix.
- closure_criterion: n/a
- required_tests: a bar fetched before its close is unresolved.

## DE-23 | Calendar: timezone, DST, holidays, half-days
- domain: E
- source_refs: src/marketdata/calendar.py
- status: IMPLEMENTED-TESTED-STATIC (tests/backtest/test_calendar.py; DST, holiday and early-close tests in tests/marketdata/test_candle_availability.py); the gap below is PLAUSIBLE-DEFECT S3
- evidence_label: CONFIRMED (code)
- evidence: src/marketdata/calendar.py:27-31, 95-148, 166-180
- quote: `It does not know unscheduled closures (a national day of mourning, a market-wide halt)`
- failure_scenario: Rule-based holidays (Juneteenth from 2022, the Saturday New Year rule, observed shifts) and 13:00 early closes read correctly, and zoneinfo handles DST. Unscheduled closures (for example 2025-01-09) are treated as sessions. session_labels.reaction_session() can then pick a closed day as R0, and the label is excluded instead of moving to the next session. TD-33 is separate and still open.
- severity: S3
- root_cause_hint: rules without an exception list.
- depends_on / downstream_effects: pit-session-v1 label coverage.
- owner_gate: none.
- proposed_fix: add a dated exception list.
- closure_criterion: 2025-01-09 is reported as closed.
- required_tests: unit tests for 2025-01-09 and 2018-12-05.

## DE-24 | Legacy pipeline consumers bypass the availability and basis rules
- domain: E
- source_refs: scripts/build_event_studies.py; scripts/build_research_observations.py; src/outcomes/measurement.py; src/modeling/dataset.py; pipeline.yml
- status: CONFIRMED-DEFECT (the bypass exists; the mitigations are IMPLEMENTED-OPT-IN)
- evidence_label: CONFIRMED (code)
- evidence: scripts/build_event_studies.py:96-121, 234-245; scripts/build_research_observations.py:27-40; src/outcomes/measurement.py:100-161; src/modeling/dataset.py:62-75; pipeline.yml lines 179, 184, 264 (grep)
- quote: `REASON_PHASE6 = "legacy phase-6 statistic: includes the event session (replaced by *_pit)"`
- failure_scenario: build_event_studies reads every candle with no availability or basis check, and writes baseline statistics and labels. build_research_observations turns those statistics into features with as_of = cutoff. Outcomes v1, the pipeline default, has no basis check. These are excluded only when the PIT feature policy or the v2 method is chosen.
- severity: S1
- root_cause_hint: the PIT stack was added beside the legacy one, not in place of it.
- depends_on / downstream_effects: DE-18, DE-21.
- owner_gate: retiring legacy outputs is an owner decision (they stay beside v2 under the versioning rule).
- proposed_fix: tag legacy outputs as non-PIT and refuse them by default in new experiments.
- closure_criterion: the dataset builder refuses legacy items unless they are explicitly labelled.
- required_tests: a dataset test where the default policy excludes legacy features.

## DE-25 | Portfolio valuation and the backtest clock use the bar stamp, not availability
- domain: E
- source_refs: src/portfolio/valuation.py; src/backtest/calendar.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the stamp comparison; INFERENCE about callers using an intraday as_of
- evidence: src/portfolio/valuation.py:150-165; src/backtest/calendar.py:183-188, 240-250
- quote: `AND timestamp <= ?`
- failure_scenario: A US day bar is stamped at NY midnight, the start of the session. prices_as_of(14:00 UTC on day D) returns bar D, whose close is only known at 20:15 UTC, so it reads a future close. In backtests, fills happen strictly after the stamp, so they are not look-ahead, but crypto bars are valued roughly 20 hours before their close is known.
- severity: S2
- root_cause_hint: the TD-29 fix was applied to research consumers only.
- depends_on / downstream_effects: risk reports, backtest valuations.
- owner_gate: none.
- proposed_fix: filter on close_available_at <= as_of.
- closure_criterion: a valuation at an intraday time returns the previous session.
- required_tests: synthetic cache; prices_as_of at an intraday time.

## DE-26 | Benchmark (SPY) daily handling: full refetch each run, and one tolerance breach freezes the benchmark
- domain: E
- source_refs: scripts/cache_price_candles.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code); INFERENCE for frequency
- evidence: scripts/cache_price_candles.py:113-135
- quote: `if vintage is None and not check_vintage(conn, BENCHMARK_INSTRUMENT_ID, candles, now, now):`
- failure_scenario: d_end lies in the future, so the whole SPY range is refetched and compared on every run. A single session that differs by more than 0.5% (a partial bar, or a provider revision) opens a permanent SPY vintage. After that SPY is never extended, and every later abnormal return is unmeasurable for all instruments. (The benchmark vintage check itself is tested: test_price_basis.py:156.)
- severity: S2
- root_cause_hint: one shared series with a permanent freeze on the first failed check.
- depends_on / downstream_effects: DE-20, DE-27, TD-25.
- owner_gate: the TD-25 decision is still open.
- proposed_fix: use plan_daily_fetch for the benchmark; require split-sized evidence before opening a vintage.
- closure_criterion: a 1% revision does not freeze SPY.
- required_tests: fake connector revising one SPY close by 1%.

## DE-27 | A basis break has no resolution path
- domain: E
- source_refs: scripts/cache_price_candles.py; src/marketdata/price_basis.py
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (code)
- evidence: scripts/cache_price_candles.py:342-353, 532-537; src/marketdata/price_basis.py:44-46
- quote: `Resolving a break (re-basing an instrument's stored history) is a rewrite of price history and is an owner decision.`
- failure_scenario: Once a vintage is open, nothing closes it. The instrument's series is never extended again and its later labels are excluded. That is correct fail-closed behaviour, but with false positives (DE-20, DE-26) the loss has no limit.
- severity: S2
- root_cause_hint: there is no design for versioned re-basing.
- depends_on / downstream_effects: DE-20, DE-26.
- owner_gate: owner decision on re-basing (a new vintage series beside the old one).
- proposed_fix: a versioned per-vintage series that consumers select explicitly.
- closure_criterion: the owner decision is recorded.
- required_tests: after the decision.

## DE-28 | Operational IBKR minute bars are archived into price_candle_cache as research bars
- domain: E
- source_refs: src/marketdata/intraday.py; src/capture/runner.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the write; INFERENCE about the target database (the capture DB is protected)
- evidence: src/marketdata/intraday.py:423, 505-512; src/capture/runner.py:840-856
- quote: `INSERT OR IGNORE INTO price_candle_cache (...)` with `close, close, volume, source_label`
- failure_scenario: Raw IBKR minute bars are written with adjusted_close = close and source 'ibkr_operational_archive'. If they reach the research database, consumers that ignore `source` (build_event_studies, the COALESCE read in the intraday view) mix them with split-adjusted Polygon minute bars. price_basis.audit reports mixed sources for 1d only.
- severity: S2
- root_cause_hint: one table holds two provenances.
- depends_on / downstream_effects: DE-21.
- owner_gate: none.
- proposed_fix: filter by source in consumers; audit 1m sources as well.
- closure_criterion: event studies refuse windows that mix sources.
- required_tests: synthetic cache with both sources in one window.

## Not verifiable
- Whether the configured Polygon plan returns an in-progress daily aggregate (DE-20): no network access. NOT VERIFIED.
- Real-database effects (duplicate contradictions, KEEP_IDENTITY_EVIDENCE duplicates, open vintages, mixed-basis rows, SPY coverage holes): PROTECTED/INACCESSIBLE.
- Which database the capture runner archives into (DE-28): data/capture/ is protected. PROTECTED/INACCESSIBLE.
- Whether the risk and backtest workflows call valuation with an intraday as_of (DE-25): not read.
- Owner approval of the extended Q2 recipe (DE-08): no record found. OWNER DECISION.
- tests/fusion/test_blocking_determinism.py was not read, so whether it covers DE-07 is unknown.
- No tests were run; every -STATIC status rests on test source only.

