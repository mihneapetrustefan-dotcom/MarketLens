# M10A2 §8.5 — independent read-only review (findings and fixes)

**Reviewer:** a separate agent with a fresh context that had not seen the implementation reasoning; read-only (no git
write, no repository write, no network, no protected path, no store or data file opened). Its probes ran in a
temporary folder outside the repository on synthetic stores made by the test helpers. Scope: `origin/main..HEAD` of
`quanonic-m10a2-listing-evidence` at `02597cf`, against `MISSION_PROMPT.md`, `MISSION_PROMPT_G1_ADDENDUM.md`,
`CHANGE_MANIFEST.md` and the module docstrings. Date: 2026-12-16.

Tests the reviewer ran (hermetic, one module at a time, all passed; REPORTED): `test_m10a2_g1_addendum` 19,
`test_m10a2_listing_evidence` 39, `test_m10a2_bars_universe` 10, `test_m10a2_backfill_v3` 7, `test_m10a2_synthetic_e2e`
11, `test_m10a_backtest_v2` 14, `test_m10a_engines_dry_run` 3, `test_m10a_prereg_gate` 14 (+31 subtests).

## G1-7 verdict (required)

**CONFIRMED: no daily `bars-v2-asof` series (`rs_bars_daily_v2`) can reach any engine path.** Daily prices reach the
engines only through:

* `event_study_v2.Prices.bars` → `AsOfViewV3.security_bars_v3` → `daily_bars_v3`, which reads `rs_bars_daily_v3`
  only (its `scope` column is constrained to `bars-v3-segment` in `schema_v3.py`) and re-checks with
  `require_v2_scope(allowed=("bars-v3-segment",))`;
* `Prices.price_of` → `close_by_symbol_v3` (`rs_bars_daily_v3` only);
* `Prices.minutes` → `AsOfViewV2.minute_bars` (`rs_bars_minute`): the only v2-scope price path, the minute pairs.

Their consumers: `event_study_v2.measure_event` and `_estimation`; `backtest_v2.BarData` (`price_of`,
`Backtest._entry_price`, `spy_buy_and_hold`, the placebo); `engine_runner` (`load_events`, `backtest`,
`_universe_by_month`, through universe-v3 rows); `universe_v3.UniverseBuilderV3.build_day` and `validate_build`
(through `daily_bars_v3`). `stage_gate` reads only JSON files.

Proof (TESTED): `tests/research_store/test_m10a2_g1_addendum.py::TestNoDailyV2BarsReachAnEngine::
test_the_engine_chain_never_reads_v1_or_v2_daily_bars` plants v2 bars priced 9e3 for the security and SPY, runs the
event study, the backtest with the placebo and the gate with every v1/v2 daily read patched to fail: zero calls, no
fill at 9e3. The reviewer's caveat (F7, the widened default of `require_v2_scope`) is fixed below: the default is
`bars-v3-segment` only again.

## Findings and what was done

| Id | Area | Severity | Status | Finding (code at `02597cf`) | Fix (TESTED unless stated) |
|---|---|---|---|---|---|
| F1 | point in time | defect | CONFIRMED (probe; code) | `security_master_v3.build_cik` ran rule (b) only after every cover, on signals after the LAST listing cover of the whole evidence: a listing cover filed more than 120 days after an 8-K 3.01 erased a closure already knowable at the end of the window (look-ahead toward survivors) | `rule-b-chronological-v1`: rule (b) decided in filing order before each later cover; a late relisting cover opens a new segment (`relisting-cover-upper-bound`). Version discipline: `RULES["closure"]`; older builds refused. `TestRuleBChronological` (4). Sample (VERIFIED): no closure, date or membership changes; 8 more segments record a `coverage_gap` (windows between covers holding an unfetched 10-Q; they stay open) |
| F2 | point in time | defect | CONFIRMED (probe) | `class-key-v2` gave one class several keys by wording (`Class A Common Stock` / `Common Stock, Class A`, `Shares of Common Stock`, `Common Shares of Beneficial Interest`, `Common Stock - NYSE`, `$.01 par`); a switch closed the segment by rule (a) and opened another (`listed_from=None`, overlapping in static-reference); `Class A Shares` was kind `other` | `class-key-v3` (also Q-M10A2-6, the dangling `of`); builds made with `class-key-v2` superseded and refused. `TestClassKeyV3` (3, 18 subtests). Sample (VERIFIED): 1 segment re-keyed (JCP `common-of` → `common`), no count changes |
| F3 | symbol barrier / returns | defect (in M10A code, on every v3 engine path) | CONFIRMED (probe; **live sample**) | `reader_v2.corporate_actions_v2` returns the actions of a symbol as subject OR `other_symbol`, and the return code applied them as if the holder were the subject: an acquirer held across its target's cash merger was taken out at the target's consideration; actions were not scoped to the symbol's window (symbol reuse). On the sample, the one `delisting-return-v1` exit of the backtest was a WMT long (entered 2024-11-19) closed on 2024-12-03 at the cash consideration of a merger in which WMT was the acquirer | `action-subject-v1` (`returns_v2.subject_actions`): subject only, inside the symbol's bars window (+10 days for a consideration paid after the last bar); `other_symbol` only prices a consideration. Applied in the event study and the backtest; both outputs state it; the gate refuses outputs without it. `TestActionsMatchTheirSubject` (2). Sample re-run (VERIFIED): 0 consideration exits; that trade exits on its horizon |
| F4 | seal | limitation | CONFIRMED (probe) | `AsOfViewV3` inherited unsealed `filing_index`, `listing_events`, `item_filings`, `filing_documents`; master reads, `bar_series_v3` and the static reads were not capped: the engines read 8-Ks at cutoff = now, so holdout 8-Ks entered `event_counts` (dropped before attaching; counts only) | development-only reads without an unseal (rows knowable by 2025-11-30T23:59:59Z), `bar_series_v3` development sessions only, static reads refuse a build past development (`evidence-seal-v1`, strictly stronger). `TestDevelopmentOnlyReads` (2). Sample re-run (VERIFIED): 2,003 filings read (was 2,014), attached events unchanged |
| F5 | seal | nit | CONFIRMED (probe) | `guard_range('2026-11-30T23:00:00-10:00', '2026-11-30')` refused before `seal-date-ny-max-v1`, admitted after (no row could leak: the SQL range is empty and `guard_rows` checks every row); the manifest claim "strictly stronger" was false for inverted ranges | `guard_range` refuses a range whose start seals after its end. `TestSealRanges` (1) |
| F6 | point in time | nit | CONFIRMED (code) | the strict `open` row (knowable at the opening cover) stores the build's final `evidence` (listings, notes, signals) and the latest `company_name` | **recorded, not changed**: descriptive fields, never read by a point-in-time decision (universe-v3 and the engines read intervals, symbol and exchange runs only); the evidence report reads the notes from the final rows. Documented in the module docstring; debt register |
| F7 | G1-7 | limitation | CONFIRMED (code) | the widened default of `returns_v2.require_v2_scope` let `bars-v2-asof` through `window_return` and `daily_returns`; only `Prices.bars` still enforced v3 | default back to `bars-v3-segment` only; `LEGACY_BAR_SCOPES` must be named. `test_v2_asof_bars_need_the_legacy_scopes_named` |
| F8 | G1-6 | limitation | CONFIRMED (code) | (1) a SHORT whose bars ended closes at its last close and the -100% sensitivity covered longs only; (2) a position whose bars ended with its planned exit after the run end closed `end-of-window`, uncounted | `exit-rules-v3`: (2) closed by `backtest-bars-ended-v1`, counted, when the security has no bar on the run's last session; (1) `net_return_missing_exits_adverse` (a long worth nothing, a short bought back at twice its last close). The gate refuses `exit-rules-v1`/`-v2` backtests. `TestExitRulesV3` (3) |
| F9 | G1 item 3 | nit | CONFIRMED (code) | `check_inputs` ran only in the script; a direct caller of `evaluate` could bypass it | `evaluate(study, backtests, label=)` runs `check_inputs` itself. `TestGateChecksItsInputs` (1) |
| F10 | version discipline | nit | PLAUSIBLE (code) | the event-study variant spec does not carry the universe or bar version: v3 runs register the same variant keys as M10A v2 runs, with no manifest row | **decision recorded** (`CHANGE_MANIFEST.md`): variant keys unchanged; the output states `actions`, family and period, and the gate refuses any output without them (every M10A output); registries are per store |
| — | not proven | limitation | PLAUSIBLE | `bar-validation-v2` checks `cross-series-mismatch` and `boundary-discontinuity` at a rename boundary placed by the later rename cover | **recorded** in the debt register (not proven; the overlap check uses both runs' own bars) |

Superseded builds: `security_master_v3.require_current_build` refuses a build whose recorded rules differ from the
current ones; it is called by universe-v3, the engines (`require_v3_build(build, reader)`) and the build-consuming
backfill steps (`_with_build_v3`); the v3 evidence report states `build_rules`. `TestSupersededBuilds` (1).

## Checked and found correct by the reviewer (REPORTED)

The price seal on `daily_bars_v3`, `security_bars_v3`, `close_by_symbol_v3`, `universe_v3` and the month counts:
refused `2025-12-01`, `20251201`, `20251130`, `…T23:30:00-10:00`, `2025-12-01T03:00:00Z`/`+00:00`,
`2025-12-01T00:00:00`, epoch numbers and digit text, `20251201160512`, ISO week dates, `True`, `2025-11-30Z`, a
leading space, a trailing newline, `T24:00`, a `None` start; admitted only development dates. `guard_rows` checks
every row; the `sealed_*` reads and `cover_facts_v2` refuse a cutoff past development. Closures, segments, symbol and
exchange runs knowable at their evidence; `closure_unconfirmed_sealed` uses development evidence only. The
symbol-reuse barrier on bars (per segment and window; `close_by_symbol_v3` None when ambiguous). The superseded steps
refused before any request; `sm3-` builds required; the gate refuses `exit-rules-v1` and outputs without family or
period. §4.3: `schema_v2`, `sec_listing`, `backfill_v2`, `actions_v2`, `sec_edgar`, `reader_v2`, `bars_v2` unchanged,
`writer.py` additive only. No `.github` change, no order or IBKR code, no protected variable set, no secret, e-mail
address or user path in the added lines; report scripts refuse an output folder inside the working tree.

Not checked by the reviewer: the live-sample evidence (data off limits to it), `cover_v2` alignment beyond its tests,
real vendor `asof` behaviour, the full test suite.

## After the fixes (run here, 2026-12-16)

The sample derivations and engines were re-run under the fixes (`B_LIVE_RUNS.md`, last section; Alpaca 2 requests,
SEC 0); the 10 regression cases re-verified PASS (`B_REGRESSION_CASES.md`, last section); G1-6 and G1-9 re-measured
(`B_G1_6_G1_9.md`, last section). Tests: `tests/research_store/test_m10a2_review_fixes.py` (17 tests, 18 subtests),
plus the updated modules listed in `CHANGE_MANIFEST.md`; the suite results are in `00_MISSION_REPORT.md` §5.
