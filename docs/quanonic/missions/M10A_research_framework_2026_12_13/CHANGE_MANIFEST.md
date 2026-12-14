# M10A — Change manifest (Part A)

Every path the Part A commit adds or changes, and why. **Implemented and TESTED on synthetic fixtures only**:
- not run on real data;
- no vendor call made in Part A;
- not pushed, not deployed.

Synthetic-fixture success is not evidence of real-market value.

**Nothing else changes.** The commit makes:
- no workflow change (§2.5);
- no new dependency: `requirements.txt` and `constraints.txt` are unchanged, and every new module uses the
  standard library only;
- no change to a production stage. The production pipeline does not import `src/research_store`, and the M09 guard
  still enforces this.

The 5 protected untracked files were never staged:
- `docs/QUANT_MODELS_V4_*` (3 files);
- `docs/recovery/` (2 files).

## 1. Research store v2 (`src/research_store/`, new modules)

| Path | Task | What |
|---|---|---|
| `holdout.py` | A1, E9 | The seal (`holdout-seal-m10-v1`) has three parts:<br>• the development and holdout periods;<br>• `guard_range`, which refuses holdout dates without a valid unseal;<br>• `UnsealToken` and the `holdout-horizon-v1` exclusion. |
| `schema_v2.py` | A1 | The DDL for the 17 additive `research-store-v2` tables. |
| `reader_v2.py` | A1–A10 | `ResearchStoreReaderV2` and `as_of_v2(T)`:<br>• every path that returns prices is sealed;<br>• it also gives the counts the quality report and the owner section use. |
| `sec_listing.py` | A2 | SEC listing evidence:<br>• quarter indexes;<br>• submissions;<br>• cover facts;<br>• `sec-filed-date-eod-v1`. |
| `security_master.py` | A2 | `security-master-v2` with its rules:<br>• `start-cluster-v1`, `delisting-corroborated-v1`, `exchange-move-v1`;<br>• `class-key-v1`, `link-confidence-v1`;<br>• the modes `strict` and `static-reference`. |
| `bars_v2.py` | A3 | As-of daily bars keyed by security and `bar-validation-v1`. |
| `actions_v2.py` | A3 | Corporate actions v2: all 16 vendor action types. |
| `returns_v2.py` | A3 | `return-convention-v1` and `delisting-return-v1`. |
| `universe_v2.py` | A4 | `universe-v2`:<br>• members plus counts per exclusion reason per session (O-M09-17);<br>• the §1.2 liquidity filter. |
| `event_clock.py` | A5 | `exchange-calendar-v1`, `decision-time-v1` and `entry-variants-v1`. |
| `events_m10.py` | A5 | The five M10 event types. Other material items on the same filing are flagged as confounds. |
| `subtypes.py` | A5, E6 | `subtype-rules-v1` for items 5.02, 1.01 and 2.01. Only extracted fields are stored, never document text. |
| `stats_v2.py` | A6, E10 | Standard library only:<br>• t-tests and quantiles;<br>• the issuer-clustered mean;<br>• effect size;<br>• Holm;<br>• Sharpe and deflated Sharpe;<br>• per-year means and the same-sign share. |
| `event_study_v2.py` | A6 | `event-study-v2`:<br>• CAAR against SPY;<br>• net of costs (`event-net-cost-v1`);<br>• the volatility walk-forward against the naive baseline. |
| `costs.py` | A7 | `ibkr-tiered-v1`: IBKR Tiered pricing, read on 2026-12-13. Also `slippage-v1` and the 2× stress. |
| `backtest_v2.py` | A7 | `backtest-v2`, a portfolio engine with:<br>• `capital-rules-draft-v1` and `exit-rules-v1`;<br>• the loss limits;<br>• the benchmarks: zero, SPY and the random-entry placebo. |
| `prereg.py` | A8 | `check_run`, which covers the sample, development and holdout run kinds, and the variant registry. |
| `stage_gate.py` | A8, E11–E12 | `stage-gate-e11-v1` and the E12 kill rule. |
| `backfill_v2.py` | A9 | The six v2 backfill sources, with plans, checkpoints and the end-of-period refusals. |
| `engine_runner.py` | A6–A8 | Loads events from the sealed store and runs the event study and the backtest for the scripts. |
| `quality_v2.py` | A10 | `research-data-quality-v2`, counts and rates only; the holdout shows one count. |
| `owner_section.py` | A11 | `research-owner-section-v1`, the counts-only "Research (local)" section. |

## 2. Changed existing modules

| Path | Why |
|---|---|
| `src/research_store/writer.py` | Additions only:<br>• `migrate_v2()` (additive, idempotent; it marks the M09 bars `bars-v1-unscoped`);<br>• the v2 `add_*` methods;<br>• `record_prereg`, `register_variant`, `record_unseal`. |
| `src/research_store/reader.py` | The v1 reader is sealed too: no holdout date without an unseal. |
| `src/research_store/quality.py` | The v1 jump check skips a bar without a close. Without this, a sealed read would compare against a missing value. |
| `src/data_access/table_owners.py` | Declares the 17 v2 tables, all owned by `src/research_store/writer.py` (one writer per table). |
| `scripts/research_backfill.py` | The six v2 sources, `--migrate`, `--mode`, `--build-id`, `--steps`, `--minute-pairs`, `--limit`, the cumulative E14 sample caps, and refusal of v2 ends after 2026-11-30. `alpaca-bars` is marked SUPERSEDED in the help. |
| `scripts/research_data_quality.py` | `--report v1/v2/both` and `--mode`. The default is still v1, so M09 behaviour is unchanged. |
| `scripts/build_owner_dashboard.py` | Section 8, "Research (local)":<br>• it reads only the `research_owner_section.json` file, never a store, and imports nothing new;<br>• a file that is not plain short cells is withheld.<br>The P7 criterion still holds (tested). |
| `tests/safety/test_m09_research_store_guards.py` | **Extended, not weakened.** It adds the four new scripts to `ALLOWED_IMPORTERS`, each with its reason, and adds five workflow needles. |

## 3. New scripts (owner-run only; no workflow names them, tested)

| Path | What |
|---|---|
| `scripts/research_unseal_holdout.py` | The one-time holdout unseal for the latest recorded pre-registration hash. It needs an explicit acknowledgement. |
| `scripts/research_engines.py` | `record-prereg`, `event-study` and `backtest`. Output goes only outside the git working tree. |
| `scripts/research_stage_gate.py` | The E11/E12 verdict from engine outputs. It never opens a store. |
| `scripts/research_owner_view.py` | Writes `research_owner_section.json` to the owner-view folder. |

## 4. Tests (126 new, in 12 modules; all TESTED here, see `evidence/A12_CI_PARITY.md`)

| Module | Tests |
|---|---:|
| `tests/research_store/test_m10a_schema_v2.py` | 17 |
| `tests/research_store/test_m10a_security_master.py` | 21 |
| `tests/research_store/test_m10a_bars_returns.py` | 15 |
| `tests/research_store/test_m10a_universe_v2.py` | 5 |
| `tests/research_store/test_m10a_event_study.py` | 20 |
| `tests/research_store/test_m10a_backtest_v2.py` | 14 |
| `tests/research_store/test_m10a_prereg_gate.py` | 11 |
| `tests/research_store/test_m10a_backfill_v2.py` | 5 |
| `tests/research_store/test_m10a_engines_dry_run.py` | 3 |
| `tests/research_store/test_m10a_quality_v2.py` | 2 |
| `tests/research_store/test_m10a_owner_section.py` | 3 |
| `tests/safety/test_m10a_research_guards.py` | 10 |

## 5. Documentation and records

| Path | What |
|---|---|
| `docs/quanonic/research/SECURITY_MASTER_V2_DESIGN.md` | The security-master design, its cost design and the request estimates. |
| `docs/quanonic/research/EVENT_STUDY_V2_SPEC.md` | The event-study-v2 specification. |
| `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` | The Stage B pre-registration. It is a DRAFT: no data has been seen, and its hash is recorded only when M10B starts. |
| `docs/quanonic/research/RESEARCH_STORE_DESIGN.md` | New section 8, `research-store-v2`, appended. Sections 1–7 are unchanged. |
| `docs/TECHNICAL_DEBT_REGISTER.md` | One appended M10A entry. Earlier entries are unchanged. |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/` | The mission records:<br>• `MISSION_PROMPT.md`;<br>• `RUNBOOK_RESEARCH_BACKFILL.md`, the M10A update of the M09 runbook (the M09 copy is unchanged, see Q-M10A-14);<br>• `OWNER_QUESTIONS.md`, `CHECKPOINT.md`, `CHANGE_MANIFEST.md`;<br>• `BASELINE_HASHES.md`, `POSTFLIGHT_HASHES.md`, `COMMIT_RECORD.md`;<br>• `evidence/`. |

## 6. Decisions taken inside the mission's rules (none decides an owner question)

- **The runbook update is a new file in the M10A folder.** The M09 runbook is an M09 record, and CLAUDE.md says
  historical reports are never edited. The CLI help points to the new file.
- **Commands that open nothing.** `research_data_quality.py` keeps v1 as its default report. The v2 report is chosen
  with `--report v2|both`.
- **The owner view reads a JSON file, not the store.** This keeps `scripts/build_owner_dashboard.py` within the P7
  criterion and outside the store-name guard.

## 7. Part B (2026-12-14): live-sample fixes, gate G1 addendum, B3 review fixes

Part B commits: `edb7edf` (live-sample fixes, the G1 addendum, the sample verifications), `4884de6` (merge of
`origin/main`, no conflict), and the B3 review-fix commit recorded in `COMMIT_RECORD.md`. No workflow file, no
`src/safety/` file and no production-pipeline file changed.

### 7.1 Code (`edb7edf`)

| Path | Change |
|---|---|
| `src/research_store/backfill_v2.py` | `subtype-scope-v2` (G1 addendum item 2: subtype documents only for universe-v2 members, allowed link confidence, on the event's decision date; after universe-v2-build); `subtype_estimate`; `--plan` by mode; the master build passes the development end to cessation |
| `src/research_store/security_master.py` | `delisting-corroborated-v1` fix: trading cessation needs its 5 sessions to end on or before the last development day (it read the absence of sealed holdout bars as a delisting) |
| `src/research_store/http.py`, `sec_edgar.py`, `sec_listing.py`, `subtypes.py` | `server-error-skip-v1`: one document that keeps answering 5xx is counted and retried by a later run; 3 failing documents in a row stop the run (an outage); 403/429/network errors unchanged |
| `src/research_store/events_m10.py` | `decision_session` shared by the events and the subtype scope |
| `src/research_store/reader_v2.py`, `writer.py` | universe-v2 counts by `build_id`; the universe-v2 fact hash includes `build_id` (two builds no longer collide) |
| `src/research_store/bars_v2.py` | module text corrected: validation is a finding for `sec-tagged` links, not read by universe-v2 (F-B3) |
| `scripts/research_backfill.py` | the scope line of `sec-subtype-docs`; `--plan` by `--mode` |

### 7.2 Code (B3 review fixes; details and finding numbers in `docs/TECHNICAL_DEBT_REGISTER.md`)

| Path | Change |
|---|---|
| `src/research_store/holdout.py` | canonical `YYYY-MM-DD` text dates only (F1); `guard_rows`, a row-level check after a read |
| `src/research_store/reader_v2.py`, `reader.py` | row-level checks on the bar paths; corporate actions v2 sealed by effective date; universe inputs sealed by date (F1, F6) |
| `src/research_store/event_study_v2.py`, `engine_runner.py` | the holdout trades the development direction (`--direction-from`; F2); trials counted under every hash (F3); the placebo pool per session with earnings and delisting exits (F9) |
| `src/research_store/prereg.py`, `scripts/research_engines.py`, `scripts/research_unseal_holdout.py` | `prereg-hash-v1`; no `--prereg-file`; `record-prereg --confirm-m10b-start`; refusal while the pre-registration has uncommitted changes; the sample-run refusal compares real paths (F3, F11) |
| `src/research_store/returns_v2.py`, `backtest_v2.py` | `holding_effect`; corporate actions applied to open positions, action-adjusted volatility, SPY total return (F4); late exits and kept liquidation (F5); the missing-exit sensitivity (F8); placebo draws per session (F9); liquidity over the 60 sessions before the entry (F11) |
| `src/research_store/sec_listing.py` | an R1 5xx is never recorded as "no cover" (F10) |

### 7.3 Tests

| Path | Tests |
|---|---|
| `tests/research_store/test_m10a_subtype_scope.py` (new) | 9 |
| `tests/research_store/test_m10a_server_errors.py` (new in Part B) | 9 (8 + 1 for F10) |
| `tests/research_store/test_m10a_security_master.py` | +1 (cessation needs visible sessions) |
| `tests/research_store/test_m10a_backfill_v2.py` | updated for the scope and plan |
| `tests/research_store/test_m10a_review_fixes.py` (new, B3) | 17 (F1–F6, F8, F9, F11) |
| `tests/research_store/test_m10a_prereg_gate.py`, `test_m10a_engines_dry_run.py` | +2 (F3); the tests patch the repository root instead of `--prereg-file` |

### 7.4 Documentation and records

| Path | What |
|---|---|
| `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` | still a DRAFT (no hash recorded): section 9 states `prereg-hash-v1`, `record-prereg --confirm-m10b-start`, the development direction on the holdout; section 11 counts trials under every hash (Q-M10A-16) |
| `docs/quanonic/research/RESEARCH_STORE_DESIGN.md` | the seal paragraph of section 8 extended (one paragraph added) |
| `docs/TECHNICAL_DEBT_REGISTER.md` | two appended Part B sections (sample findings; B3 review) |
| mission folder | `RUNBOOK_RESEARCH_BACKFILL.md` (HOLD and measured rates), `OWNER_QUESTIONS.md` (Q-M10A-15 to -17, status after G1), `PART_A_REPORT.md` (committed in Part B), `evidence/B1_B2_SAMPLE.md`, `evidence/B3_CHECKS_AND_REVIEW.md`, `00_MISSION_REPORT.md`, `CHECKPOINT.md`, `COMMIT_RECORD.md`, `POSTFLIGHT_HASHES.md` |
