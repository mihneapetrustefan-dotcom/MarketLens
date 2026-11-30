# Findings J1

Domain J part 1: portfolio, risk, backtest, paper sessions, trading loop (signal -> target -> risk approval -> order intent -> hand-off).
Audited: WORKING TREE of branch `fix-historical-retention` (read-only). No code was executed, no tests run, no protected path opened.
Work was interrupted once by an API limit and resumed; this file is written incrementally.

## Files read

- docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md (full)
- .github/workflows/run_trading_loop.yml (full), .github/workflows/run_paper_session.yml (full); `git diff` of evaluate_portfolio_risk.yml and run_trading_loop.yml (DB download/publish steps only changed)
- scripts/run_trading_loop.py (full, 1-461)
- src/trading/stack.py (full, 1-224)
- src/trading/loop.py (full, 1-1522)
- src/trading/repository.py 150-254 (cycle open/claim/reclaim/save), method index
- src/trading/targets.py (full, 1-370)
- src/execution/intake.py (full, 1-313)
- src/portfolio/service.py (full, 1-462)
- src/domain/portfolio_models.py 198-223, 870-970 (RiskDecisionState, RiskDecision, OrderIntent)
- src/domain/trading_loop_models.py 452-527 (PositionDelta)

## Mandatory check coverage

(filled in as sub-areas complete; see final table at end of file)

## Chain trace (trading loop path; partial, extended below)

| Hop | file:line | tables read | tables written | gate checked |
|---|---|---|---|---|
| CLI entry | scripts/run_trading_loop.py:178-205, 420 | - | (DB opened, default `data/marketlens.db`, :70, :346) | `--dry-run` default True (:386-389) |
| stack build | src/trading/stack.py:93-208 | price_candle_cache (:131-134), execution tables via `restore` (:186) | execution schema DDL (:110); brokers/accounts/capabilities only if persist (:197-200) | IBKRConfig.from_environment (:121); `--mock` forces MockIBKRTransport (:123-125); env PAPER hard-coded on Broker/Account (:172,:178) |
| session/cycle claim | loop.py:296-325; repository.py:152-220 | trading sessions, trading_cycles | session row, audit, trading_cycles insert/claim | claim atomic UPDATE (repository.py:186-193) |
| mode / kill switch | loop.py:431-439 | trading mode store | - | `modes.apply_to_safety` + `resolve().may_trade`; failure -> Block |
| broker/account read | loop.py:442-481 | broker (gateway) | account state (:472) | connection_state().can_submit re-read each cycle (:461-467) |
| observe: poll/fills/positions/reconcile/PnL/outcomes | loop.py:854-1063 | broker, baseline, fills | actuals (:921, :980), reconciliation (:973), baseline (:982), trade_outcomes (:1053) | reconciliation mismatch -> Block (:1009); PnL disagreement -> Block (:1037) |
| market data | loop.py:509-526 | price_candle_cache / operational quotes | - | age only recorded |
| signals | loop.py:540-544, 1411-1427 | signals via SignalRepository.signals_as_of | - | none (all signals considered) |
| health verdict | loop.py:552-580 | trading_cycles last finished | - | BLOCKED -> return before sizing (:624) |
| eligibility | loop.py:584-620 | model governance (modeling.selection.candidates) | signal eligibility (:603) | EligibilityGate |
| sizing + risk | loop.py:632-701 -> service.py:337-390 | portfolio tables, prices, constraints | snapshot, proposal, risk decision, intents (service.py:449-462; persist=True even on dry run, loop.py:650) | RiskEngine.evaluate; `decision.is_approved` (APPROVED or REDUCED) else return (:695-701) |
| intents built | service.py:409-445 | - | (persisted above) | `require_approval`; intents only from `decision.approved_changes`; `valid_until` never set |
| targets/deltas | loop.py:704-731; targets.py:255-370 | broker positions, open orders, own working orders | targets, actuals, deltas (:708-720) | side_disagreement, below_minimum, not-reconciled -> rejected (not in `quantities`) |
| intake (risk -> execution) | loop.py:738-770; intake.py:152-301 | - | - | `decision.is_approved`; per-intent `require_approval(decision)` (checks the decision, not the intent's membership) |
| submission | loop.py:774-846 | - | orders via ExecutionService.submit (hand-off to Phase 14 orchestrator / IBKR adapter: other auditor) | any Block -> no submit (:790-796); pre-submission stop (:804-814); dry run stop (:816-824); `may_submit and broker_usable` (:825-830) |
| persist | loop.py:1067-1102 | - | orders (`service.persist_all`), lineage, audit, validation | none |

## Dry-run write inventory (trading loop; other scripts appended below)

`--dry-run` in `run_trading_loop.py` means "no submission", NOT "no writes". Every write below happens with the default `--dry-run` against `--db` (default `data/marketlens.db`, scripts/run_trading_loop.py:70,346):

| script | write path | file:line |
|---|---|---|
| run_trading_loop.py | execution schema DDL | src/trading/stack.py:110 |
| run_trading_loop.py | trading-loop schema DDL, portfolio schema DDL | src/trading/loop.py:205-206 |
| run_trading_loop.py | session row + `session_opened` audit | loop.py:244-247 |
| run_trading_loop.py | reclaim_stale / open_cycle / claim (commits) | loop.py:316-318; repository.py:165-219 |
| run_trading_loop.py | account state | loop.py:472 |
| run_trading_loop.py | actuals (unreconciled + reconciled) | loop.py:921, 980 |
| run_trading_loop.py | reconciliation record | loop.py:973 |
| run_trading_loop.py | reconciliation baseline | loop.py:982-989 |
| run_trading_loop.py | trade_outcomes | loop.py:1053 |
| run_trading_loop.py | signal eligibility | loop.py:603 |
| run_trading_loop.py | portfolio snapshot, proposal, risk decision, order intents (`persist=True`) | loop.py:650; service.py:449-462 |
| run_trading_loop.py | targets, actuals, deltas | loop.py:708-720 |
| run_trading_loop.py | orders (`persist_all`), lineage, `cycle_completed` audit, paper validation | loop.py:1081-1102 |
| run_trading_loop.py | readiness audit, cycle row + stages | loop.py:1309-1312, 365; repository.py:228-252 |
| run_trading_loop.py | `--accept-broker-positions` writes a baseline regardless of dry run | run_trading_loop.py:207-212; loop.py:1340-1362 |
| run_trading_loop.py | `--set-mode`, `--kill-switch`, `--review` write regardless of dry run | run_trading_loop.py:422-438 |

## J1-01 | Intake falls back to the full TARGET quantity for any approved intent whose delta was dropped, re-ordering positions already held or pending
- domain: J
- source_refs: src/execution/intake.py; src/trading/targets.py; src/trading/loop.py; src/portfolio/service.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/intake.py:223-243; src/trading/targets.py:337-368; src/trading/loop.py:704-755; src/portfolio/service.py:427-444
- quote: `quantity = quantities.get(intent.instrument_id)` / `if quantity is None:` / `    quantity = intent.target_quantity`
- failure_scenario: Cycle N submits BUY 100 of A (target 100, held 0); order is working at the broker. Cycle N+1 (new anchor -> new decision_id -> new intent_id) gets an approved decision with intents for A (target 100, weight_delta > 0 because held is still 0) and a new instrument B (target 50). compute_deltas: A outstanding = 100 - 0 - 100(pending) = 0 -> `is_noop` -> `continue` (targets.py:344-345), so A is absent from `quantities`; B gets 50. `deltas.quantities` is non-empty, so the loop calls intake with ALL `evaluation.intents` (loop.py:740-745). Intake finds no quantity for A and uses `intent.target_quantity` = 100 -> a second BUY 100 A with a fresh idempotency key. Result: 200 held against a risk-approved target of 100. The same fallback fires for every delta dropped as `side_disagreement`, `below_broker_minimum`, `position_not_reconciled` or venue quantity-rule rejection (e.g. A held 100, target 99.87 -> delta rejected -> BUY 99.87 A), which defeats exactly the guards targets.py documents. Real money is unaffected (paper/IBKR paper only); a PAPER order is sized without the pending/delta gate.
- severity: S0 (order created that bypasses the pending-suppression/delta gate and exceeds the risk-approved target; venue is paper-only, real-money refusal layers unaffected)
- root_cause_hint: `quantities` documents "only actionable deltas", but intake treats "absent" as "use the intent's target" instead of "do not trade". The loop passes the unfiltered intent list.
- depends_on / downstream_effects: duplicate exposure; reconciliation and outcomes attribute the extra fill; Phase 14 validation may reject fractional quantities (QUANTITY_INCREMENT) but not whole-share targets. Downstream duplicate check in the orchestrator not verified here (other auditor).
- owner_gate: none for the fix; OWNER DECISION on whether paper-venue defects are rated S0.
- proposed_fix: when `quantities` is supplied, treat a missing instrument as rejected (`reason="no_actionable_delta"`), or have the loop pass only intents whose instrument is in `deltas.quantities`. Keep the target_quantity fallback only for callers that pass `quantities=None` explicitly, and audit those callers.
- closure_criterion: no request is produced for an instrument absent from a non-None `quantities`; test proves it.
- required_tests: hermetic test of `intake.from_decision` with an approved decision, two intents, `quantities={B: 50}` -> exactly one request (B). Loop-level test with the mock transport (temp DB): working order for A plus a new signal for B -> cycle N+1 submits only B.

## J1-02 | Approval binding: intake checks the decision's state, not that the intent belongs to it; no expiry, account, strategy or single-use binding
- domain: J
- source_refs: src/execution/intake.py; src/domain/portfolio_models.py; src/portfolio/service.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/intake.py:200-209, 223-230, 255-257, 285-297; src/domain/portfolio_models.py:899-901, 965-970; src/portfolio/service.py:431-444
- quote: `OrderIntent.require_approval(decision)` / `decision_id = intent.decision_id or decision.decision_id` / `expires_at=intent.valid_until`
- failure_scenario: Any caller passing intents from decision X together with an APPROVED decision Y gets requests stamped `risk_approved=True`, because `require_approval` only checks `decision.is_approved` and intake never checks `intent.decision_id == decision.decision_id` or that the intent's instrument/side/quantity is in `decision.approved_changes`. In the loop the two come from the same evaluation, so the current loop caller is not exploitable this way; the binding is by convention. `valid_until` is never set by `build_intents` (service.py:432-444), so `expires_at=None`: no approval age/expiry. No account or strategy is bound into the decision. Single use rests on deterministic idempotency keys (decision_id from as_of), not on consumption of the approval.
- severity: S2 (defence-in-depth gap; not exploitable from the loop as written)
- root_cause_hint: approval modelled as a property of a decision object, not a binding on (decision_id, instrument, side, max quantity, expiry).
- depends_on / downstream_effects: J1-01 is the concrete case where quantity is not bound to the approval.
- owner_gate: none
- proposed_fix: in `from_decision`, reject intents whose `decision_id` differs from the decision's or whose instrument/side is not in `approved_changes`; cap quantity at the approved change's |target - current|; set `valid_until` in `build_intents` and reject expired intents at intake.
- closure_criterion: mismatched decision/intent pair raises; expired intent rejected; tests cover each.
- required_tests: synthetic RiskDecision/OrderIntent objects only; no DB.

## J1-03 | Trading-loop `--dry-run` writes extensively, defaults to the protected production DB, and burns the cycle anchor
- domain: J
- source_refs: scripts/run_trading_loop.py; src/trading/loop.py; src/trading/repository.py; src/trading/stack.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_trading_loop.py:39, 70, 186-191, 346, 386-389, 416-420; src/trading/loop.py:296-318, 650, 708-720, 1081-1102, 365; src/trading/repository.py:165-193
- quote: `DEFAULT_DB = os.path.join(REPO_ROOT, "data", "marketlens.db")` / `persist=not args.dry_run,` / `persist=True)`
- failure_scenario: (a) `python scripts/run_trading_loop.py --cycles 1` (dry run by default, no `--db`) writes schema DDL, sessions, cycles, risk decisions, intents, targets, deltas, reconciliation, baselines, trade_outcomes, lineage and audit rows into `data/marketlens.db`, a protected file. `persist=not dry_run` only gates three broker/account rows in stack.py:197-200. (b) A dry-run cycle at anchor A is saved as COMPLETED/BLOCKED; a `--no-dry-run` run in the same `cycle_seconds` window then fails `claim` (status no longer `claimed`) and returns ABANDONED "this run changed nothing" (loop.py:318-325). (c) A dry run's clean reconciliation writes a baseline (loop.py:982) that later real cycles use as the expected book. The docstring (":39 Orders are validated and not sent") is accurate; the risk is operator expectation, plus the default DB path.
- severity: S2
- root_cause_hint: dry run is a submission switch only; no read-only or temporary-DB mode exists; the default `--db` points at production.
- depends_on / downstream_effects: the GitHub workflow discards the runner DB unless persist && !dry_run (run_trading_loop.yml:152), so CI is not affected; local runs are.
- owner_gate: OWNER DECISION: should dry run be write-free, or write to a separate DB?
- proposed_fix: require an explicit `--db` (no production default), or run dry-run cycles against an in-memory copy; exclude dry-run cycles from the claim table or key them separately.
- closure_criterion: a dry run leaves the target DB byte-identical (test against a temp DB), or the behaviour is documented and the default DB removed.
- required_tests: temp-DB test: dry-run cycle, then real cycle at the same anchor -> the real cycle is claimed; dry run leaves no rows (or rows in a separate namespace).

## J1-04 | Workflow inputs are interpolated into an `eval`'d shell string (script injection by a dispatcher)
- domain: J
- source_refs: .github/workflows/run_trading_loop.yml; .github/workflows/run_paper_session.yml
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/run_trading_loop.yml:119-140; .github/workflows/run_paper_session.yml:123-142
- quote: `ARGS="$ARGS --session '${{ inputs.session }}'"` / `eval python scripts/run_trading_loop.py $ARGS`
- failure_scenario: A `session`, `name` or `cycles` input containing `'; <command>; '` is expanded by Actions into the script text before bash runs, then `eval`'d, executing arbitrary commands with `contents: write` and `GH_TOKEN`. Only users with write access can dispatch, so the exposure is limited to insiders or compromised tokens.
- severity: S2
- root_cause_hint: `${{ }}` expansion inside `run:` plus `eval`.
- depends_on / downstream_effects: the same pattern is likely in other dispatch workflows (other domains).
- owner_gate: none (workflow change needs an owner commit; no workflow was run)
- proposed_fix: pass inputs through `env:` and quote them as `"$SESSION"`; build an argv array; drop `eval`; validate numeric inputs.
- closure_criterion: no `${{ inputs.* }}` inside `run:` scripts of these workflows.
- required_tests: static lint (e.g. actionlint or a text scan) in CI.

## J1-05 | Workflows cannot reach a real broker; paper-session/trading-loop workflows are dispatch-only, mock transport forced
- domain: J
- source_refs: .github/workflows/run_trading_loop.yml; scripts/run_trading_loop.py; src/trading/stack.py
- status: IMPLEMENTED-OPT-IN
- evidence_label: CONFIRMED (code)
- evidence: run_trading_loop.yml:31-80 (only workflow_dispatch; `schedule` commented), 95, 120 (`--mock` unconditional); stack.py:113-125
- quote: `ARGS="--mock --cycles ${{ inputs.cycles }}"`
- failure_scenario: none found. `--mock` is hard-coded, so the transport is MockIBKRTransport; `allow_paper_orders` only enables mock submission. Publication happens only when persist && !dry_run. `--integrity` and `audit_live_safety.py --untracked` run every time (write behaviour of audit_live_safety not examined: other auditor).
- severity: S3 (informational)
- root_cause_hint: n/a
- depends_on / downstream_effects: removing `--mock` locally connects to a real Client Portal gateway (other auditor).
- owner_gate: enabling `schedule` is an OWNER DECISION (documented in the workflow).
- proposed_fix: none required
- closure_criterion: n/a
- required_tests: static check that the workflow keeps `--mock` and has no `schedule`.

## J1-06 | Paper-account guard gap: the loop registers the broker and account as PAPER by assertion, never by asking the gateway
- domain: J
- source_refs: src/trading/stack.py; docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md §7
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (code) + CONFIRMED (doc)
- evidence: src/trading/stack.py:165-179
- quote: `environment=ExecutionEnvironment.PAPER,` (Broker and BrokerAccount)
- failure_scenario: without `--mock`, if the locally running Client Portal gateway holds a LIVE session, the stack still labels it PAPER; the safety layers refuse LIVE only when the declared environment is LIVE. Real-money refusal then depends on the IBKR adapter/config (other auditor) and on `IBKR_PAPER_ORDERING_ENABLED` not being set.
- severity: S0 if exploitable (needs owner-run local gateway logged into a live account plus `--allow-paper-orders --no-dry-run`); recorded as an open owner decision.
- root_cause_hint: environment is a declaration, not an observation.
- depends_on / downstream_effects: hand-off to the IBKR adapter (other auditor).
- owner_gate: OWNER DECISION options (a)/(b)/(c) in the boundaries doc §7.
- proposed_fix: at build time, call the read-only `accounts()` and refuse unless the account is a paper account.
- closure_criterion: owner decision recorded; guard implemented and tested with a fake transport reporting a live account.
- required_tests: fake transport reporting a non-paper account -> `may_submit` False and cycle blocked.

## J1-07 | No account-level mutual exclusion between sessions in the CLI path
- domain: J
- source_refs: src/trading/loop.py; scripts/run_trading_loop.py
- status: PLAUSIBLE-DEFECT
- evidence_label: INFERENCE
- evidence: src/trading/loop.py:328-335; scripts/run_trading_loop.py:193-203 (no lease acquired; `lease_owner` default "")
- quote: `if holder and holder != self.config.lease_owner:`
- failure_scenario: two CLI processes with different `--session` ids on the same account each claim their own cycle (claims are per session). With no lease held, neither is blocked. Both read broker open orders; between one submission and the other's read, both can order the same target -> double exposure. Suppression depends on broker open-order visibility timing.
- severity: S2
- root_cause_hint: lease enforced only when a session runner holds one; the CLI never takes one.
- depends_on / downstream_effects: J1-01 amplifies it.
- owner_gate: none
- proposed_fix: the CLI acquires the account lease (src/trading/leases.py) before a non-dry-run cycle and refuses if held.
- closure_criterion: two concurrent non-dry-run CLI cycles on one account -> one blocked with RUNNER_NOT_OWNER.
- required_tests: temp DB, mock transport, two TradingLoop objects with different session ids.

## J1-08 | Kill switch / mode read at cycle start only; not re-checked immediately before submission
- domain: J
- source_refs: src/trading/loop.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the read points; INFERENCE for the window
- evidence: src/trading/loop.py:431-439, 552-556, 774-846
- quote: `self.modes.apply_to_safety(self.stack.safety, now)`
- failure_scenario: an operator runs `--kill-switch on` from another process while a cycle is between the health verdict (:552) and submission (:833). The loop's in-memory ExecutionSafety was set at stage 1 and is not refreshed, so the orders in that cycle are still submitted. The durable switch stops the next cycle. The window is seconds long.
- severity: S3
- root_cause_hint: durable state is copied into memory once per cycle.
- depends_on / downstream_effects: none
- owner_gate: none
- proposed_fix: re-resolve `modes.kill_switch()` immediately before the submit loop and before each `submit`.
- closure_criterion: a test that flips the durable switch between risk and submission sees zero submissions.
- required_tests: temp DB, mock transport, monkeypatched stage hook.

## J1-09 | Health inputs `risk_known` and `database_ok` are hard-coded True
- domain: J
- source_refs: src/trading/loop.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/trading/loop.py:561, 575
- quote: `risk_known=True,` / `database_ok=True,`
- failure_scenario: the health report always shows risk and database as known/ok, whatever their state. Risk is in fact enforced later (intake raises on non-approval), so this is a reporting gap, not a bypass.
- severity: S3
- root_cause_hint: placeholders
- depends_on / downstream_effects: readiness and health pages overstate certainty.
- owner_gate: none
- proposed_fix: derive from a constraint-set load and a DB integrity probe, or report "not assessed".
- closure_criterion: values derived or labelled not assessed.
- required_tests: unit test of assess_health inputs.

### Files read (sub-area 2: risk engine, sizing, backtest, paper)
- src/portfolio/risk_engine.py 125-673; src/portfolio/sizing.py 60-281; src/portfolio/constraints.py (grep of defaults 49-163)
- src/domain/portfolio_models.py 801-815; src/domain/signal_models.py 87-95, 356-366; src/signals/strategy.py:258
- src/execution/orchestrator.py 320-340 (idempotency key)
- src/backtest/execution.py 1-305; src/backtest/calendar.py 20-55, 222-268; src/backtest/engine.py 400-600
- src/paper/session.py 160-245, 285-716; src/paper/executor.py 280-292 (grep); src/paper/controls.py 205-242 (grep)
- scripts/run_paper_session.py 263-443; scripts/run_backtest.py 245-262; scripts/evaluate_portfolio_risk.py 245-296
- src/data_access/paper_repository.py 84-136, 255-285 (grep)
- tests (source only, not run): tests/trading/test_loop_lifecycle.py 300-360; tests/portfolio/test_sizing.py 115-135; tests/execution/test_phase17_intake.py (grep)

## Dry-run write inventory (continued)

| script | write path | file:line |
|---|---|---|
| run_paper_session.py | portfolio + paper schema DDL | scripts/run_paper_session.py:264-265 |
| run_paper_session.py | new paper account row (even with `--dry-run`) | scripts/run_paper_session.py:279-282 |
| run_paper_session.py | new paper session row (even with `--dry-run`) | scripts/run_paper_session.py:288-297 |
| run_paper_session.py | ticks, checkpoints: gated by `not args.dry_run` | scripts/run_paper_session.py:327-328, 379-391 |
| run_paper_session.py | `--export` writes a file at a caller-supplied path | scripts/run_paper_session.py:428-432 |
| run_paper_session.py | prints "(dry run - nothing was written)" after the writes above | scripts/run_paper_session.py:435-436 |
| run_backtest.py | portfolio + backtest schema DDL (even with `--dry-run`) | scripts/run_backtest.py:248-250 |
| run_backtest.py | result save gated by `not args.dry_run` | scripts/run_backtest.py:332-334 |
| evaluate_portfolio_risk.py | portfolio schema DDL | scripts/evaluate_portfolio_risk.py:245-246 |
| evaluate_portfolio_risk.py | `--create` saves a portfolio row even with `--dry-run` | scripts/evaluate_portfolio_risk.py:249-257 |
| evaluate_portfolio_risk.py | evaluation persisted only if not dry run (`persist=not args.dry_run`) | scripts/evaluate_portfolio_risk.py:275 |
| all four CLIs | default `--db` is `data/marketlens.db` (protected) | run_paper_session.py:72,221; run_backtest.py:62,218; evaluate_portfolio_risk.py:64,214; run_trading_loop.py:70,346 |

## J1-10 | SHORT signals are sized with a POSITIVE target weight: risk projects them as longs; backtest and paper BUY on short signals
- domain: J
- source_refs: src/portfolio/sizing.py; src/portfolio/risk_engine.py; src/portfolio/service.py; src/backtest/engine.py; src/paper/session.py; src/trading/targets.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/portfolio/sizing.py:194-205, 147-158, 254-275; src/portfolio/risk_engine.py:159-172, 469-476; src/portfolio/service.py:427-437; src/backtest/engine.py:462-467, 541-560; src/paper/session.py:520-526, 620-630; src/signals/strategy.py:258
- quote: `target_weight=target,` (always positive) / `return -quantity if direction == SignalDirection.SHORT else quantity` / `target_quantity = (target_weight * equity) / price`
- failure_scenario: The strategy emits SHORT when the predicted value is negative (strategy.py:258), and SHORT counts as actionable (signal_models.py:364-366). FixedFraction/VolatilityTarget sizing set `target_weight=+w` for every direction; only `target_quantity` is negated. (1) Risk engine: `_project` replaces the instrument's weight with `+w` (risk_engine.py:162-168), so gross, net, sector and position limits are judged as if the short were a long; `is_increase` and the side come from `target_weight - current_weight` (portfolio_models.py:801-809; service.py:436), so the intent side is "buy". (2) Backtest: `_target_quantity` uses `target_weight` when present (engine.py:554-560), which gives a positive quantity and a BUY. Every SHORT signal in a backtest is traded as a LONG, so short-signal P&L is inverted. (3) Paper session: identical formula (session.py:620-630), so it also BUYs. (4) Trading loop: the target quantity is negative, so a flat book gives `side_disagreement` and no order. A held long above the target weight gives declared "sell" = implied "sell" and a SELL of |target| + held, reversing into a short that risk had projected as a +w long.
- severity: S1 (backtest/paper research results inverted for short signals; loop reversal judged on the wrong exposure sign)
- root_cause_hint: direction is carried only on quantity; weight is unsigned at the sizing boundary, but every consumer treats weight as signed.
- depends_on / downstream_effects: any stored backtest or paper result that included SHORT signals is suspect (not verifiable against data: protected DB). The existing test asserts only a negative quantity (tests/portfolio/test_sizing.py:121-125).
- owner_gate: OWNER DECISION on re-labelling historical backtest/paper results (append-only; never rewrite).
- proposed_fix: set `target_weight = -w` for SHORT in both sizing strategies (and in the trimmed change); bump the sizing version (`fixed_fraction v2`) so old proposals stay attributable.
- closure_criterion: SHORT signal -> negative target_weight and negative quantity; risk projects a negative weight; backtest and paper SELL (or reject with SHORTING_DISABLED).
- required_tests: synthetic sizing test asserting the sign of `target_weight`; synthetic backtest on a temp DB with one SHORT signal -> no BUY order; risk-engine test where a short moves net exposure the other way.

## J1-11 | Concentration, volatility and drawdown are measured on the PRE-trade book, not the projected one
- domain: J
- source_refs: src/portfolio/risk_engine.py; src/portfolio/service.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/portfolio/risk_engine.py:570-616; src/portfolio/service.py:361-362, 380-383
- quote: `self._check(decision, hhi_constraint, metrics.concentration.hhi)`
- failure_scenario: `metrics` come from `compute_metrics(snapshot)` on the current holdings; the proposal is never folded in. An empty book proposing five 20% positions is checked against HHI 0 (empty), so the concentration limit can never stop a proposal from a flat book; the same applies to volatility. Weight caps still apply (projection-based). In v1 HHI, volatility and drawdown are SOFT (constraints.py:124-144), so the effect is a missed REQUIRES_REVIEW, not an unblocked hard limit.
- severity: S2
- root_cause_hint: measured risk is computed once per snapshot and reused for the proposal.
- depends_on / downstream_effects: docs present "concentration HHI <= 0.25" as a limit (boundaries doc §2), which holds only for the current book.
- owner_gate: none
- proposed_fix: compute HHI (and optionally volatility) on `projection.weights` as well, and check the projected value.
- closure_criterion: projected HHI > cap -> REQUIRES_REVIEW from a flat book.
- required_tests: synthetic EvaluationInputs, no DB.

## J1-12 | Skipped measured-risk scopes never downgrade a HARD constraint to INSUFFICIENT_DATA (latent)
- domain: J
- source_refs: src/portfolio/risk_engine.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code); INFERENCE for impact (v1 makes them SOFT)
- evidence: src/portfolio/risk_engine.py:592-616, 238-240
- quote: `decision.skipped_scopes["drawdown"] = ("no stored equity history for this portfolio yet")` / `return any("could not be evaluated" in reason`
- failure_scenario: a constraint set declaring DRAWDOWN or PORTFOLIO_VOLATILITY as HARD (v2 or custom) still approves when the metric cannot be measured, because the skip text lacks the "could not be evaluated" marker that `_hard_scope_skipped` searches for. This contradicts `_check`'s own rule (risk_engine.py:209-213). It fails open on a substring match.
- severity: S2
- root_cause_hint: severity decided by a substring of a message.
- depends_on / downstream_effects: none today with v1.
- owner_gate: none
- proposed_fix: route these through `_check(observed=None)` or record a structured `hard_skipped` flag.
- closure_criterion: HARD drawdown with no equity history -> INSUFFICIENT_DATA.
- required_tests: synthetic ConstraintSet with HARD drawdown and an empty curve.

## J1-13 | Risk engine has no cash/funding check; leverage cap 1.5 allows margin-sized targets for a cash account
- domain: J
- source_refs: src/portfolio/risk_engine.py; src/portfolio/constraints.py; src/trading/loop.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for absence; INFERENCE for impact
- evidence: src/portfolio/risk_engine.py:547-566; src/portfolio/constraints.py:99-116; src/trading/loop.py:639-641
- quote: `self._check(decision, leverage_constraint, projection.gross, snapshot.leverage)`
- failure_scenario: no stage compares buy notional with available cash. With gross/leverage caps at 1.50 and a position cap of 0.20, seven 20% targets (1.4 gross) are approved. The loop passes `account.cash` only as an equity input (0.0 when unknown, loop.py:639-641). Funding is left to the broker (paper) or to simulator cash checks (backtest execution.py:243-264). Correlation is report-only by design (risk_engine.py:618-624). Stale prices for HELD positions -> INSUFFICIENT_DATA (risk_engine.py:333-340); the engine does not check staleness for NEW instruments (sizing only requires a price).
- severity: S2
- root_cause_hint: Phase 11 limits are weight-based only.
- depends_on / downstream_effects: J1-01 increases unfunded exposure.
- owner_gate: OWNER DECISION: is leverage > 1 intended for paper?
- proposed_fix: add a hard cash/buying-power constraint when cash is known; reject increases when cash is unknown.
- closure_criterion: proposal exceeding cash -> REDUCED or REJECTED.
- required_tests: synthetic snapshot with cash < notional.

## J1-14 | Paper session ignores working orders when sizing: a resting order is re-ordered on the next tick
- domain: J
- source_refs: src/paper/session.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the formula; INFERENCE for reachability
- evidence: src/paper/session.py:520-530, 555-562, 620-630, 455-478
- quote: `held = current.quantity if current else 0.0` / `return finite_or_none(target - held)`
- failure_scenario: tick T places a market BUY that cannot fill yet (no bar after order_time, or the instrument is not tradeable under freshness), so it rests. At tick T+1 a resting fill is tried first (:331); if it still cannot fill, `_target_quantity` again returns target - held (pending is not subtracted). The idempotency key includes the tick moment (:555-557), so it differs and a second order goes in for the same delta. Both fill once bars arrive, doubling the position. DAY TIF expiry (`expire_stale_orders`, :326) narrows the window but does not remove it (several ticks on the same day).
- severity: S2 (simulated paper only, no broker)
- root_cause_hint: the trading loop's `combined_pending` logic was never back-ported to Phase 13.
- depends_on / downstream_effects: paper/backtest comparison metrics.
- owner_gate: none
- proposed_fix: subtract the signed remainder of working orders per instrument before ordering.
- closure_criterion: two ticks with an unfillable resting order -> one order in total.
- required_tests: temp DB fixture with synthetic bars; FixedClock.

## J1-15 | Paper `--pause`, `--stop` and `--emergency-stop` are not durable
- domain: J
- source_refs: scripts/run_paper_session.py; src/paper/session.py; src/data_access/paper_repository.py
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_paper_session.py:327-328, 351-362, 365-391; src/paper/session.py:666-712; src/data_access/paper_repository.py:255-285 (save_tick saves the session, not the account); src/domain/paper_models.py:503-505
- quote: `self.account.status = PaperAccountStatus.EMERGENCY_STOP` / `if not args.status and session.accepts_ticks:`
- failure_scenario: (a) `run_paper_session.py --session S --pause`: the session status becomes PAUSED in memory, `accepts_ticks` is False, so no tick runs and `save_tick`/`save_session` is never called after the change (the only save_session, at :328, runs before the control action). The next invocation loads RUNNING and trades. `--stop` behaves the same way. (b) `--emergency-stop`: only the ACCOUNT status changes; the session stays RUNNING, so one tick runs and is blocked in memory, but `save_tick` persists the session and never the account. The next invocation loads the account as ACTIVE (`get_account`) and orders resume, although the CLI printed "EMERGENCY STOP engaged — no new orders will be created."
- severity: S2 (simulated paper session; Phase 13 cannot reach a broker)
- root_cause_hint: control actions change in-memory objects; persistence is tied to ticks.
- depends_on / downstream_effects: a scheduled paper session (if the owner enables cron) would ignore stops.
- owner_gate: none
- proposed_fix: persist session and account (and the control action) right after each control command, whether or not ticks run; restore account status on load.
- closure_criterion: stop/pause/emergency-stop survives a new process.
- required_tests: temp DB: apply the control, then build a fresh runner -> status preserved, no orders created.

## J1-16 | Paper/backtest/risk `--dry-run` still writes schema and account/session/portfolio rows, while printing "nothing was written"
- domain: J
- source_refs: scripts/run_paper_session.py; scripts/run_backtest.py; scripts/evaluate_portfolio_risk.py; .github/workflows/run_paper_session.yml
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_paper_session.py:263-297, 435-436; scripts/run_backtest.py:248-250, 337; scripts/evaluate_portfolio_risk.py:245-257, 295-296; .github/workflows/run_paper_session.yml:72-76
- quote: `repository.save_account(account)` (no dry-run guard) / `print("\n(dry run - nothing was written)")`
- failure_scenario: `run_paper_session.py --dry-run --session new` on the default DB creates `paper_accounts` and `paper_sessions` rows plus DDL in `data/marketlens.db`, then says nothing was written. The workflow input describes dry run as "Doar afiseaza, nu scrie nimic" (only shows, writes nothing). CI discards the runner DB unless persist && !dry_run, so only local runs are affected.
- severity: S3 (misleading message; small idempotent writes); S2 when it hits the protected DB through the default path
- root_cause_hint: setup writes run before the dry-run checks.
- depends_on / downstream_effects: J1-03 (same pattern, larger).
- owner_gate: none
- proposed_fix: guard setup writes with `not dry_run`, or open the DB read-only (`file:...?mode=ro`) under dry run; drop the production default `--db`.
- closure_criterion: a dry run leaves the DB file byte-identical.
- required_tests: temp DB hash before and after a dry run.

## J1-17 | Backtest order timing: fills strictly after the decision; SAME_BAR_CLOSE is opt-in and warned
- domain: J
- source_refs: src/backtest/execution.py; src/backtest/calendar.py; src/backtest/engine.py
- status: IMPLEMENTED-OPT-IN
- evidence_label: CONFIRMED (code)
- evidence: src/backtest/execution.py:118-139, 211-213; src/backtest/calendar.py:222-247; src/backtest/engine.py:461, 497-500, 568-574
- quote: `return self.calendar.next_bars_after(order.instrument_id, moment, ...)` / `self.guard.check_fill_after_order(`
- failure_scenario: none for the default timings. The decision is at the day's latest bar stamp, the order at anchor + `signal_to_order_seconds`, and fills only on bars strictly after it, with guards raising otherwise. SAME_BAR_CLOSE fills at the decision bar and carries a SAME_BAR_EXECUTION warning. Residual risk: anchors are bar timestamps. If daily bars are stamped at session START (00:00 UTC), the decision anchor carries that day's close before it happened: valuation is marked about 20h early, though fills still come after the close used. The timestamp convention lives in the data (protected), see Not verifiable.
- severity: S3
- root_cause_hint: n/a
- depends_on / downstream_effects: J1-10 matters more for backtest correctness.
- owner_gate: none
- proposed_fix: assert the bar timestamp convention (session close) at calendar load.
- closure_criterion: convention documented and asserted.
- required_tests: synthetic calendar with known stamps; fill must be later than order time.

## J1-18 | Backtest costs, corporate actions, survivorship, benchmark: modelled and disclosed as warnings
- domain: J
- source_refs: src/backtest/engine.py; src/backtest/execution.py
- status: IMPLEMENTED-OPT-IN
- evidence_label: CONFIRMED (code)
- evidence: src/backtest/execution.py:236-284 (slippage against the trade, commission, cash cap, partials); src/backtest/engine.py:576-598 (ZERO_COSTS, NO_BENCHMARK, SURVIVORSHIP_RISK, RETROACTIVE_ADJUSTMENT warnings), 197-226 (implicit universe), 227-238 (benchmark close at or before anchor)
- quote: `"the universe was derived from instruments that have signals today"`
- failure_scenario: no point-in-time universe, adjusted prices (splits/dividends embedded, no cash dividends), no borrow cost (shorting disabled by default). These are disclosed, not fixed. The volatility passed to the executor is always None (engine.py:509), so volatility-scaled slippage silently degrades. Exits for expired signals skip risk approval by design (reductions only, engine.py:455-477).
- severity: S3
- root_cause_hint: data limitations.
- depends_on / downstream_effects: backtest results are not evidence (the docs say so too).
- owner_gate: none
- proposed_fix: pass instrument volatility into ExecutionContext, or warn when the slippage model needs it.
- closure_criterion: warning or wiring present.
- required_tests: synthetic run with volatility slippage asserting a non-default slippage.
- addendum (sub-area 3): src/backtest/accounting.py:1-60, 119-125: single `base_currency` ledger with average-cost accounting; costs go to cash at each fill; no FX conversion and no corporate-action events (adjusted series only). Mixed-currency universes would sum unlike units in the backtest ledger (INFERENCE; the risk engine refuses multi-currency only for HELD snapshots, risk_engine.py:342-349).

### Files read (sub-area 3: mode, safety, execution CLI hand-off, loop P&L, TD register)
- src/trading/mode.py 58-71, 116-165, 205-224, 294-315; src/domain/trading_loop_models.py 127-139, 203-204
- src/execution/safety.py 14-64 (grep), 136-148, 205-240, 272-289 (grep)
- scripts/run_execution.py 150-162, 296-395, 550-560, 600-638
- src/trading/outcomes.py 100-199; src/backtest/accounting.py 1-60 + grep; src/paper/reconciliation.py 1-40
- docs/TECHNICAL_DEBT_REGISTER.md (grep only: TD-01 :14, TD-03 :108, TD-04 :123, :5236 execution CLI note)
- Protected-file integrity (metadata only, PowerShell Get-Item): data/marketlens.db 195997696 B, mtime 2026-09-11 08:21:56 UTC; data/marketlens_corpus_v2.db 205807616 B, 2026-10-04 16:55:40 UTC; research/protected_tests/ledger.jsonl 633 B, 2026-09-14 09:08:36 UTC. Contents not opened.

## J1-19 | Hand-off: execution CLI risk approval binds only decision -> instrument (side, quantity, age, single use, account unbound); kill switch in-memory
- domain: J (hand-off into the execution CLI; the detailed CLI audit belongs to the other auditor)
- source_refs: scripts/run_execution.py; docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md §C8 (REPORTED); docs/TECHNICAL_DEBT_REGISTER.md:5236
- status: CONFIRMED-DEFECT (still open; only the empty-coverage hole is RESOLVED-SINCE-REPORT)
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_execution.py:326-355, 358-385, 603-608
- quote: `if instrument_id not in covered:` / `side=CanonicalOrderSide(args.side), quantity=args.quantity,`
- failure_scenario: `--decision-id <any APPROVED decision covering A> --instrument A --side sell --quantity <any> --submit` passes the risk verdict. Side and quantity come from CLI flags and are never compared with the approved change. `decision.as_of` is printed but never compared with `now`. The same decision authorises any number of submissions under different `--intent-id` values, and account and strategy are free flags. `--kill-switch on` calls `service.activate_kill_switch` (in-memory ExecutionSafety), and the switch is lost when the process exits. The venue is whatever the CLI registers (other auditor). Real money is still refused by ExecutionSafety.check (safety.py:216-219).
- severity: S0 under the mission rule if the registered venue can submit (orders whose side/quantity risk never approved); S2 if the venue is only simulated. The final rating depends on the other auditor's adapter finding.
- root_cause_hint: instrument-only coverage check; no consumption record.
- depends_on / downstream_effects: J1-02 (the same binding is missing in intake).
- owner_gate: none for the fix
- proposed_fix: bind side, |quantity| <= approved delta, max age, account and single use (record each consumed decision_id+instrument).
- closure_criterion: tests/scripts/test_run_execution_risk_verdict.py extended for side, quantity, age and reuse.
- required_tests: synthetic decisions in a temp DB; disabled/paper gateway only.

## J1-20 | Loop P&L agreement compares account-wide broker P&L with our-fills-only local P&L at an absolute $0.01 tolerance, ignoring fees and FX
- domain: J
- source_refs: src/trading/outcomes.py; src/trading/loop.py
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the comparison; INFERENCE for broker semantics
- evidence: src/trading/outcomes.py:109-121, 154-195; src/trading/loop.py:1015-1039
- quote: `if abs(broker.value - local.value) > tolerance:` (tolerance 0.01)
- failure_scenario: the local side covers only fills in `orchestrator.fills`, is computed gross of fees (fees are kept separately, :156) and sums across currencies. The broker side is the account snapshot's realized/unrealized P&L for the whole account, including positions adopted via `--accept-broker-positions` and commissions. Any adopted position, commission or FX difference above one cent gives `agreement is False`, which records a RECONCILIATION_UNRESOLVED block on every cycle, and the loop stops trading. This fails closed (no unsafe order), but the loop stays blocked for good and the block stops meaning anything.
- severity: S2 (liveness/integrity, fail-closed)
- root_cause_hint: unlike quantities compared; absolute tolerance.
- depends_on / downstream_effects: health/readiness pages.
- owner_gate: none
- proposed_fix: compare like with like (per instrument, net of fees, single currency), with a relative tolerance that knows the baseline.
- closure_criterion: a clean mock round trip with commission and an accepted baseline position does not block.
- required_tests: mock transport with commissions and a pre-existing position.

## J1-21 | Real-money gates and TradingMode fail closed; the environment is a brake only
- domain: J
- source_refs: src/execution/safety.py; src/trading/mode.py; src/domain/trading_loop_models.py
- status: IMPLEMENTED-TESTED-STATIC (tests: tests/execution/test_phase16_live_safety.py; tests/trading/test_fail_safe_and_boundary.py and test_health_contract.py reference the mode/kill switch; not run)
- evidence_label: CONFIRMED (code)
- evidence: src/execution/safety.py:136-148, 207-219; src/trading/mode.py:116-161, 221-224; src/domain/trading_loop_models.py:127-139
- quote: `return False` (allow_real_orders) / `if raw_env and raw_env != TradingMode.PAPER.value:` -> OFF
- failure_scenario: none found. `allow_real_orders` is a property with no setter that returns False, and `check` refuses real-money environments first. The mode resolves to OFF when no row is stored, when the env value is anything other than `paper`, and when the kill switch is set; LIVE cannot be stored. No other route was found in this domain. Residual: the environment label is asserted, not observed (J1-06).
- severity: S3 (informational)
- root_cause_hint: n/a
- depends_on / downstream_effects: J1-06, J1-08
- owner_gate: none
- proposed_fix: none
- closure_criterion: n/a
- required_tests: the existing ones (re-run in the hermetic sandbox once the owner unfreezes it).

## J1-22 | Recovery: idempotency restore, in-flight orders marked UNKNOWN, cycle claims; partial fills tracked via remaining quantity
- domain: J
- source_refs: src/trading/stack.py; src/trading/repository.py; src/trading/targets.py
- status: IMPLEMENTED-TESTED-STATIC (tests/trading/test_loop_lifecycle.py `test_running_the_same_anchor_twice_creates_no_second_order` (:410) and `test_pending_quantities_ignores_terminal_orders` (:356); test_fail_safe_and_boundary.py references in-flight/UNKNOWN; not run)
- evidence_label: CONFIRMED (code)
- evidence: src/trading/stack.py:186-195; src/trading/repository.py:174-220; src/trading/targets.py:157-215
- quote: `orchestrator.mark_in_flight_unknown(` / `remaining = requested - filled`
- failure_scenario: same-anchor re-runs are safe. Gaps: across anchors the idempotency keys change (decision_id includes as_of, risk_engine.py:125-129; the key includes intent_id, orchestrator.py:327-332), so duplicate suppression across cycles rests entirely on the pending/delta logic, which J1-01 bypasses. `reclaim_stale` releases a claim while the original worker may still be running (repository.py:195-220), so two workers can run the same cycle, protected only by each process's own idempotency index (INFERENCE, S2).
- severity: S2 (for the reclaim race); otherwise informational
- root_cause_hint: claim timeout without a fencing token
- depends_on / downstream_effects: J1-01, J1-07
- owner_gate: none
- proposed_fix: a fencing token checked at save_cycle/submit; an account lease.
- closure_criterion: a stale worker cannot submit after reclaim.
- required_tests: temp DB, two loop objects, forced clock.

## J1-23 | Reconciliation authority: the broker is authoritative for positions; our record is the floor for pending; a mismatch blocks trading
- domain: J
- source_refs: src/trading/loop.py; src/trading/targets.py; src/paper/reconciliation.py
- status: IMPLEMENTED-OPT-IN (operator acceptance path `--accept-broker-positions`)
- evidence_label: CONFIRMED (code)
- evidence: src/trading/loop.py:940-1012, 1314-1362; src/trading/targets.py:182-215, 315-321; src/paper/reconciliation.py:1-40
- quote: `internal_positions=expected, internal_cash=None)`
- failure_scenario: the expected book is the last baseline plus our fills. Any mismatch blocks unless `resolve_unknown_orders` resolves it, and unreconciled actuals are non-authoritative and do not trade. Cash is not reconciled (`internal_cash=None`). A clean reconciliation during a dry run writes a baseline (J1-03). `--accept-broker-positions` adopts the broker book with an actor and a reason but has no dry-run guard. Phase 13 reconciliation is internal only (ledger vs fills; no broker exists).
- severity: S3
- root_cause_hint: n/a
- depends_on / downstream_effects: J1-20
- owner_gate: OWNER DECISION on cash reconciliation.
- proposed_fix: add a local cash projection; require an explicit `--no-dry-run` for acceptance.
- closure_criterion: a cash mismatch is detected in a mock test.
- required_tests: mock transport reporting different cash.

## J1-24 | Legacy `src/backtest_engine.py` and `src/portfolio_simulator.py` (used by `run_daily.py`) not examined
- domain: J
- source_refs: run_daily.py:57,60; docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md §3
- status: ABSENT/NOT-IMPLEMENTED (as an audit: not read in this sweep)
- evidence_label: CONFIRMED (code) for the importer; UNVERIFIED for behaviour
- evidence: run_daily.py:57, 60
- quote: `from backtest_engine import BacktestEngine`
- failure_scenario: a second, simpler backtest/simulation path feeds the legacy daily run; its cost and timing assumptions are unknown.
- severity: S3
- root_cause_hint: legacy duplicate (TD-04 family)
- depends_on / downstream_effects: dashboard numbers from the legacy path
- owner_gate: OWNER DECISION: retire or audit
- proposed_fix: audit or retire
- closure_criterion: audited or removed
- required_tests: n/a

## J1-25 | TD-01 (risk decisions could not reach execution) is marked FIXED: confirmed for the loop, with the binding gaps above
- domain: J
- source_refs: docs/TECHNICAL_DEBT_REGISTER.md:14; src/trading/loop.py:738-762; src/execution/intake.py:200-209
- status: RESOLVED-SINCE-REPORT (wiring); the binding defects stay open as J1-01, J1-02 and J1-19
- evidence_label: CONFIRMED (code) + CONFIRMED (doc)
- evidence: src/trading/loop.py:689-701, 738-762
- quote: `if not decision.is_approved:` ... `return context`
- failure_scenario: no path in the loop builds an IntentRequest without an approved RiskDecision object: the risk stage returns on non-approval and intake raises RiskNotApproved. Risk IS a hard gate on request creation in the loop. It is not a hard gate on side and quantity (J1-01, J1-10), nor in the CLI (J1-19).
- severity: S3 (informational)
- root_cause_hint: n/a
- depends_on / downstream_effects: J1-01, J1-02, J1-19
- owner_gate: none
- proposed_fix: see J1-01/J1-02
- closure_criterion: see J1-01/J1-02
- required_tests: see J1-01/J1-02

## Mandatory check coverage (final)

| Check | Items |
|---|---|
| Full chain trace with file:line and tables | Chain trace table (top) + J1-25 |
| Target sizing (units, max position, cash, leverage, shorts, rounding, NaN prices) | J1-10 (shorts), J1-13 (cash/leverage), J1-01 (quantity fallback); rounding floors via the venue mapping (targets.py:337-368); NaN/zero prices -> None (sizing.py:151-157, intake.py:245-253) |
| Risk engine rules (limits, exposure, concentration, drawdown, stale prices, correlation) | J1-11, J1-12, J1-13 (correlation report-only; stale held prices -> INSUFFICIENT_DATA) |
| Risk as a HARD gate | J1-25 (loop: yes for request creation), J1-19 (CLI: instrument only), J1-01 |
| Kill switch in-memory / where checked | J1-08 (loop: durable, read once per cycle), J1-19 (CLI: in-memory), J1-15 (paper: not durable), J1-21 |
| Approval binding | J1-02, J1-19, J1-01 |
| `--dry-run` side effects (every write path) | Dry-run inventory tables; J1-03, J1-16 |
| Duplicate intents / idempotency on re-run | J1-01, J1-07, J1-14, J1-22 |
| Partial fills and recovery | J1-22; backtest partials execution.py:215-291 (J1-18) |
| Paper vs live separation (TradingMode, env brake) | J1-21, J1-06, J1-05 |
| Real-order gates fail closed | J1-21; J1-06 (BLOCKED-BY-DECISION) |
| Position/PnL accounting (fees, FX, corporate actions, splits) | J1-18 + addendum, J1-20 |
| Reconciliation and fill authority | J1-23, J1-20 |
| Backtest costs, slippage, timing, corporate actions, survivorship, benchmark | J1-17, J1-18, J1-10 |
| Paper session lifecycle | J1-14, J1-15, J1-16 |
| Scheduled workflows / broker reachability | J1-05, J1-04 |
| Legacy paths | J1-24 |

## Not verifiable

- Whether stored backtest/paper results contain SHORT signals (impact of J1-10): needs `data/marketlens.db` (PROTECTED/INACCESSIBLE).
- The daily-bar timestamp convention in `price_candle_cache` (J1-17): depends on data, which is protected.
- Whether the orchestrator/IBKR adapter adds a duplicate-working-order or position-limit check that would stop J1-01 downstream (src/execution/limits.py and validation.py were read only through the duplicate-key grep): other auditor's scope.
- Which venue `scripts/run_execution.py` registers, which decides J1-19's final severity: other auditor's scope.
- IBKR semantics of account realized/unrealized P&L (J1-20): needs a broker connection, which is forbidden.
- Write behaviour in CI of `audit_live_safety.py --untracked` and `run_trading_loop.py --integrity`: not read.
- No test was executed (owner freeze C1-C4); every IMPLEMENTED-TESTED-STATIC status rests on test source existing, not on a run.
- Not read: src/paper/executor.py fill logic beyond the idempotency key, src/paper/freshness.py, controls.py beyond the gate, src/backtest/guards.py, performance.py, robustness.py, attribution.py, src/trading/eligibility.py, session_runner.py, leases.py, validation.py, readiness.py, pricing.py, accounts.py, src/portfolio/valuation.py, exposure.py, analytics.py, and the legacy modules (J1-24).
- No helper scripts were written; the `tmp_j1` folder was never created, so there was nothing to delete.
