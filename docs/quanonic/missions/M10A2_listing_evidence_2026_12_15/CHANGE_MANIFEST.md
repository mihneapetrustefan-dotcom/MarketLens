# M10A2 — Change manifest

Every file the mission changes, by work package, with the version ids it introduces and every old→new version
mapping (prompt §2.5, version discipline). Tags: TESTED (unit tests ran here), FIXTURE (synthetic or hand-trimmed
public SEC snippets only), NOT VERIFIED (no live evidence yet).

## A0 — records

| File | Change |
|---|---|
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/CHECKPOINT.md`, `COMMIT_RECORD.md` | the M10A post-push records (content of local commit `9eecbb0`) and post-merge rows (PR #8 merged, `a0b676e`); commit `b614ff1` |
| `docs/quanonic/missions/M10A2_listing_evidence_2026_12_15/` | this mission folder |

## WP1–WP5 — listing evidence (TESTED, FIXTURE)

| File | Change |
|---|---|
| `src/research_store/symbols.py` (new) | `symbol-validity-v1` |
| `src/research_store/class_key.py` (new) | `class-key-v2` (per-fact, point in time; par wording removed; kinds) |
| `src/research_store/cover_v2.py` (new) | `dei-cover-v2` (context alignment; instance then inline primary document; DTD/entity refused; exchange display names) |
| `src/research_store/schema_v3.py` (new) | `research-store-v3`: 7 additive append-only tables; no v1/v2 table changed |
| `src/research_store/reader_v3.py` (new) | `ResearchStoreReaderV3`, `AsOfViewV3`, `evidence-seal-v1`; v3 bars, universe and month counts |
| `src/research_store/writer.py` | `migrate_v3` + one literal-INSERT writer per v3 table |
| `src/data_access/table_owners.py` | the 7 v3 tables owned by `src/research_store/writer.py` |
| `src/research_store/holdout.py` | `seal-date-ny-max-v1`: the seal's date parsing hardened (same seal id, strictly stronger: refuses more, never admits more) |
| `src/research_store/coverage.py` (new) | `cessation-coverage-v1` |
| `src/research_store/security_master_v3.py` (new) | `security-master-v3` (segments, rules a/b, `coverage_gap`, `closure_unconfirmed_sealed`, families) |
| `tests/research_store/test_m10a2_listing_evidence.py`, `tests/research_store/fixtures_m10a2/` (new) | 37 tests; 10 synthetic cover fixtures (13.8 KB) |

## WP6–WP7 — bars and universe (TESTED)

| File | Change |
|---|---|
| `src/research_store/bars_v3.py` (new) | `bars-window-v2` windows and fetch; `bar-validation-v2` checks |
| `src/research_store/universe_v3.py` (new) | `universe-v3` (validation enforced; families labelled; strict from 2019-07-01; superseded rows refused) |
| `src/research_store/backfill_v3.py` (new) | the v3 sources, `subtype-scope-v3`, `plan_v3`; validation refused without corporate actions v2 |
| `scripts/research_backfill.py` | v3 sources; M10A2 cumulative sample caps (SEC 15,000, Alpaca 3,000); superseded v2 steps refused before any request; v3 plan table; §4.3 steps unchanged |
| `src/research_store/engine_runner.py`, `src/research_store/event_study_v2.py`, `src/research_store/events_m10.py`, `src/research_store/returns_v2.py`, `scripts/research_engines.py` | the engines read v3 only (`require_v3_build`, `bars-v3-segment`, universe-v3, `multi-class-ambiguous`); `short-sign-paper-v1`; `trial_basis` recorded |
| `tests/research_store/test_m10a2_backfill_v3.py`, `test_m10a2_bars_universe.py`, `_v3_helpers.py` (new) | v3 pipeline end to end, windows, every validation check, universe reasons, symbol reuse, reports |
| `tests/research_store/test_m10a_{backfill_v2,event_study,backtest_v2,review_fixes,engines_dry_run}.py` | moved to v3 fixtures; the superseded v2 steps now asserted refused |

## WP8–WP9 — counts and evidence (TESTED)

| File | Change |
|---|---|
| `src/research_store/option_b_counts.py` (new) | `option-b-counts-v1` (read-only; option (b) not implemented) |
| `src/research_store/evidence_v3.py` (new) | `research-evidence-v3` (WP9 tables and the WP7 failure counts) |
| `scripts/research_data_quality.py` | `--report v3` and `--report option-b` (read-only; report files only) |

## WP10 — decisions, pre-registration draft, runbook

| File | Change |
|---|---|
| `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` | the DRAFT updated with Q-M10A-5 (provisional), -9, -11, -16 ("owner-approved 2026-12-15"), Q-M10A-1/2/4/8/10/12/13, the v3 inputs and the open Q-M10A-7 conflict; **hash not computed or recorded** |
| `src/research_store/stage_gate.py`, `scripts/research_stage_gate.py` | `stage-gate-e11-v2` |
| `src/research_store/owner_section.py`, `scripts/research_owner_view.py` | inputs changed: the latest v2 gate verdict (v1 marked superseded), `PASS (paper only)`, v3 table counts; file structure and `research-owner-section-v1` unchanged |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/RUNBOOK_RESEARCH_BACKFILL.md` | one dated pointer line (Q-M10A-14) |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/RUNBOOK_RESEARCH_BACKFILL.md` | one dated pointer line to the v3 runbook |
| `docs/quanonic/missions/M10A2_listing_evidence_2026_12_15/RUNBOOK_RESEARCH_BACKFILL_V3.md` (new) | the battery-session v3 runbook |
| `docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md` (new), `RESEARCH_STORE_DESIGN.md` (§9 appended) | design |
| `tests/research_store/test_m10a_prereg_gate.py`, `test_m10a_owner_section.py` | v2 gate and owner-section tests |

Q-M10A-1 and Q-M10A-2 keep the fees as they are, so `ibkr-tiered-v1` is unchanged (no cost-model bump). Q-M10A-4,
-8, -10, -12, -13 and -17 keep existing behaviour (recorded in the pre-registration draft §12; Q-M10A-17 needs no
change). Q-M10A-7 conflicts with the class-aware rules: see `OWNER_QUESTIONS.md`.

## Part A close — synthetic end-to-end run (TESTED, FIXTURE)

| File | Change |
|---|---|
| `tests/research_store/m10a2_synthetic_world.py`, `tests/research_store/test_m10a2_synthetic_e2e.py` (new) | the §7 item 2 synthetic run, M10A logic beside M10A2 logic on the same raw facts; 11 tests |
| `docs/quanonic/missions/M10A2_listing_evidence_2026_12_15/evidence/A_SYNTHETIC_BEFORE_AFTER.md` (new) | its before/after tables |
| `src/research_store/security_master_v3.py` | a cover lists a class only with a valid symbol or a known exchange (`no-valid-symbol-or-exchange`) |
| `src/research_store/cover_v2.py`, `src/research_store/backfill_v3.py` | `cover-selection-v2`; `submissions-for-covers` (the L2 ingest for target CIKs without an L2 row; same rows, table and scope) |
| `src/research_store/bars_v3.py`, `src/research_store/reader_v3.py` | `asof` = a cover date that showed the run's symbol; `close_by_symbol_v3` reads inside series windows (equivalent to the former `asof_date >= session` while `asof` was the window end) |

These four were found by the synthetic run and fixed before any `security-master-v3` / `bars-window-v2` output existed
in any store (temporary test stores only), so their ids are unchanged; `cover-selection-v2` is a new id because
`cover-selection-v1` targets were fetched in the M10A sample stores.

## Part B — G1 addendum and live-sample defects (TESTED; live sample: counts in CHECKPOINT.md)

| File | Change |
|---|---|
| `src/research_store/universe_v3.py` | G1 item 3: `SURVIVORSHIP_LABEL`, `survivorship_label(family, month)` (secondary-family months before 2019-07-01) |
| `src/research_store/evidence_v3.py` | G1 item 3: the label on every such month of the v3 evidence report, and a summary line |
| `src/research_store/engine_runner.py` | G1 item 3: every engine output states its family, family label and period (`family_fields`) |
| `src/research_store/stage_gate.py` | G1 item 3: `check_inputs` refuses inputs without family or period, mixed families, every static-reference input (with the label before 2019-07); G1-6: refuses backtests under other exit rules than `exit-rules-v2` |
| `scripts/research_stage_gate.py` | calls `check_inputs` before evaluating; a refusal writes nothing (exit 2) |
| `src/research_store/backtest_v2.py` | G1-6: `exit-rules-v2` with `backtest-bars-ended-v1`; `BarData.has_bar_after`; `bars_ended_exits` counted in the result and the metrics |
| `src/research_store/reader_v3.py`, `src/research_store/backfill_v3.py` | live-sample defect: `subtype-scope-v3` reads "built" from the universe build's `done` checkpoints (`universe_v3_days_done`), not from count rows (a built strict session before any knowable segment has none) |
| `scripts/research_backfill.py` | live-sample defect: a v3 `"step": "scope"` record is no longer added to the run totals (the cover run reported its targets twice; reporting only) |
| `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` | still a DRAFT, no hash: G1 decisions (Q-M10A-7 superseded by Q-M10A2-1; option (c) planned for M10B; the survivorship label; gate inputs); exits `exit-rules-v2` |
| `tests/research_store/test_m10a2_g1_addendum.py` (new) | the label, the gate refusals, the evidence-report label, G1-7 (no daily v2 bar reaches an engine path), G1-6 (bars ended in an open segment) |
| `tests/research_store/test_m10a2_backfill_v3.py` | a built session without candidates is not a missing session; the run totals count the targets once |
| `tests/research_store/test_m10a_prereg_gate.py`, `tests/research_store/test_m10a_engines_dry_run.py` | inputs state family, period and exit rules |

## Part B — independent review fixes (§8.5; TESTED; findings in `evidence/independent_review.md`)

| File | Change |
|---|---|
| `src/research_store/security_master_v3.py` | F1: `rule-b-chronological-v1` (rule (b) decided in filing order; a late relisting cover opens a new segment); `RULES` gains `closure`; `build_rules`, `require_current_build`, `SupersededBuild`; F6 recorded in the docstring (descriptive fields) |
| `src/research_store/class_key.py` | F2 and Q-M10A2-6: `class-key-v3` (designator order, `shares of`, `of beneficial interest`, dangling `of`, exchange dash suffix, bare `par`, `class X shares`) |
| `src/research_store/returns_v2.py` | F3: `action-subject-v1` (`subject_actions`, `ACTION_RULE`); F7: the default scope is `bars-v3-segment` only, `LEGACY_BAR_SCOPES` must be named; `window_return` / `daily_returns` take `scopes` |
| `src/research_store/event_study_v2.py` | F3: actions through `subject_actions`; the output states `actions` |
| `src/research_store/backtest_v2.py` | F3: `BarData.effects` through `subject_actions`; the spec states `actions`; F8: `exit-rules-v3` (bars ended before the run's last session -> `backtest-bars-ended-v1`, counted; `net_return_missing_exits_adverse`) |
| `src/research_store/stage_gate.py`, `scripts/research_stage_gate.py` | F3/F8: `check_inputs` refuses outputs without `action-subject-v1` or under `exit-rules-v1`/`-v2`; F9: `evaluate(study, backtests, label=)` runs `check_inputs` itself |
| `src/research_store/reader_v3.py` | F4: development-only evidence and master reads without an unseal; `bar_series_v3` counts development sessions; static reads refuse a build past development |
| `src/research_store/holdout.py` | F5: `guard_range` refuses a range whose start seals after its end |
| `src/research_store/universe_v3.py`, `src/research_store/engine_runner.py`, `scripts/research_engines.py`, `scripts/research_backfill.py`, `src/research_store/evidence_v3.py` | superseded master builds refused (universe builder, engines, the build-consuming backfill steps); the evidence report states `build_rules` |
| `src/research_store/backfill_v3.py` | `subtype-scope-v3`: the strict range starts at 2019-07-01 at the earliest (the runbook's default range was refused) |
| `src/research_store/symbols.py` | docstring: `class-key-v3` |
| `docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md`, `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` | the new ids (the pre-registration is still a DRAFT, no hash) |
| `tests/research_store/test_m10a2_review_fixes.py` (new) | F1, F2, F3, F4, F5, F8, F9, superseded builds (17 tests) |
| `tests/research_store/test_m10a_bars_returns.py`, `test_m10a_prereg_gate.py`, `test_m10a2_g1_addendum.py`, `test_m10a2_listing_evidence.py`, `test_m10a2_bars_universe.py`, `test_m10a2_backfill_v3.py`, `test_m10a_engines_dry_run.py`, `_v3_helpers.py` | the new ids; v3-scope test bars; synthetic master rows carry the current rules |

## Version mapping (old → new)

| Old id | New id | Old outputs |
|---|---|---|
| `dei-cover-v1` (`rs_sec_cover_facts`) | `dei-cover-v2` (`rs_sec_cover_facts_v2`) | kept, unread by v3; `--steps cover` refused |
| `cover-selection-v1` (targets of the v1 cover step) | `cover-selection-v2` (+ the first 10-K/10-Q from 2019-06-15 of every CIK; used by `sec-cover-v2`) | the v1 rule stays as it was for the superseded v1 step |
| `class-key-v1` | `class-key-v2` | inside v2 master rows; kept |
| `security-master-v2` | `security-master-v3` | kept; `security-master-build` refused; `sm2-` builds refused by the engines and universe-v3 |
| `bars-v2-asof` | `bars-v3-segment` (`bars-window-v2`) | kept; `alpaca-bars-v2` daily refused (minute pairs allowed); engine `Prices` reads v3 only |
| `bar-validation-v1` | `bar-validation-v2` | kept; not read by universe-v3 |
| `universe-v2` | `universe-v3` | kept; `universe-v2-build` refused; the engines read universe-v3 only |
| `subtype-scope-v2` | `subtype-scope-v3` (reads universe-v3; adds `multi-class-ambiguous`) | documents already fetched stay valid (`subtype-rules-v1` unchanged) |
| `stage-gate-e11-v1` | `stage-gate-e11-v2` | local verdict files keep their label; the owner view marks a v1 verdict superseded |
| (engine runner) | `short-sign-paper-v1` | new rule id; a short-sign primary backtest registers a new variant key (`long_short` in its spec) |
| `holdout-seal-m10-v1` date parsing | `seal-date-ny-max-v1` (same seal id) | strictly stronger: every date it admits was admitted before |
| `returns_v2.require_v2_scope` | allows `bars-v2-asof` and `bars-v3-segment` (v1 still refused) | widened only to the new scope |
| `exit-rules-v1` | `exit-rules-v2` (adds `backtest-bars-ended-v1`, G1-6) | backtests under `exit-rules-v1` (M10A sample store; the M10A2 sample's first run) are superseded: `stage_gate.check_inputs` refuses them; a re-run registers a new variant key (`exits` is in the spec) |
| `subtype-scope-v3` readiness check | same id | no change of targets for any built session; the check refused instead of proceeding; no `subtype-scope-v3` output existed in any store when it was fixed (the live step had refused before writing) |
| `class-key-v2` | `class-key-v3` (review F2, Q-M10A2-6) | `security-master-v3` builds record their rules (`evidence.rules`); builds made with `class-key-v2` (the M10A2 sample builds of 2026-12-16 13:48Z) are superseded and refused by bars, validation, universe-v3 and the engines (`require_current_build`) |
| `security-master-v3` rule (b) after the last listing cover of the whole evidence | `rule-b-chronological-v1` (`RULES["closure"]`, review F1) | the same builds: superseded and refused; new builds made on the sample |
| (action matching: subject OR other symbol, no window) | `action-subject-v1` (review F3) | event-study and backtest outputs without it are refused by `stage_gate.check_inputs`; the backtest spec states it (new variant keys); the event-study variant spec is unchanged (review F10: the output states it, the gate checks it) |
| `exit-rules-v2` | `exit-rules-v3` (review F8) | the two `exit-rules-v2` sample backtests (`…141439Z`, and `…143049Z` made after `backtest-bars-ended-v1` was widened under the same id, local only) are superseded and refused by the gate |
| `returns_v2.require_v2_scope` default (`bars-v2-asof` and `bars-v3-segment`) | default `bars-v3-segment` only; `LEGACY_BAR_SCOPES` named explicitly (review F7) | no engine output read v2 bars (G1-7 test) |
| `seal-date-ny-max-v1` ranges | same id: an inverted range is refused (review F5) | the earlier claim "every date it admits was admitted before" was false for an inverted range; now it holds |
| `evidence-seal-v1` inherited reads | same id: development-only without an unseal (review F4) | earlier engine outputs counted holdout 8-Ks in `event_counts` (counts only; no holdout event was attached or measured) |
| `stage-gate-e11-v2` entry point | same id: `evaluate` checks its inputs itself (review F9) | no verdict of a valid input changes |
| `subtype-scope-v3` strict range | same id: clamped to 2019-07-01 | no target changes (no strict member before) |
