# Findings J2

Domain J part 2: execution CLIs, order lifecycle, broker adapters, IBKR adapter and gateway handling, real-order gates, market-data capture (code level only). Working tree audited (branch fix-historical-retention). Tests were NOT run. No project code executed. Account identifiers redacted as [REDACTED].

Working-tree vs HEAD in this domain: only `scripts/run_execution.py` (risk_verdict_for empty-coverage fix, lines 336-353) and the two workflows `run_trading_loop.yml` / `run_paper_session.yml` (DB download/publish replaced by `scripts/db_publication.py`) are modified. All of `src/execution`, `src/capture`, `src/trading`, `src/paper`, `scripts/run_ibkr.py` are identical to HEAD.

## Files read
(full unless a range is given)
- scripts/run_execution.py (1-638); git diff vs HEAD
- scripts/run_ibkr.py (1-639)
- scripts/check_gateway_account.py (1-111)
- src/execution/safety.py (1-325)
- src/execution/service.py (1-443)
- src/execution/orchestrator.py (1-909)
- src/execution/adapters/submission_guard.py (1-159)
- src/execution/adapters/ibkr/config.py (1-240)
- src/execution/adapters/ibkr/gateway.py (1-942)
- src/execution/adapters/ibkr/transport.py (1-514)
- src/trading/mode.py (1-315)
- src/trading/stack.py (1-224)
- src/capture/stack.py, src/capture/host.py, src/capture/__init__.py
- src/data_access/execution_repository.py (outline via grep of def/commit/INSERT)
- .github/workflows/run_trading_loop.yml, run_paper_session.yml (diff only so far)

Additional files read (targeted ranges): src/trading/loop.py:420-579,780-909; src/execution/reconciliation.py:323-392; src/execution/adapters/ibkr/mapper.py:144-164,400-450 (+grep cOID); src/execution/adapters/ibkr/errors.py (grep 404/INVALID_CONTRACT); src/execution/policy.py:68-104; src/execution/validation.py:288-305; src/execution/intake.py (grep); src/execution/adapters/paper_gateway.py:406-446; src/data_access/execution_repository.py:220-239,439-452,561-592; src/data_access/execution_schema.py (grep UNIQUE); src/domain/trading_loop_models.py:139-205; src/domain/broker_models.py (grep is_real_money); src/capture/runner.py:440-560,680-809 (+grep); src/capture/quality.py:375-404; src/marketdata/quotes.py (grep 6509); scripts/validate_market_data_billing.py:1-60,100-145; scripts/audit_trading_readiness.py:245-300,340-375; scripts/run_operations.py:1-40 (+grep); scripts/run_trading_loop.py, scripts/run_capture.py, scripts/capture_supervisor.py, deploy/windows/capture_task.ps1, both workflows (grep); docs/TECHNICAL_DEBT_REGISTER.md (grep TD-01/TD-04/IBKR/gateway; lines 123-140, 5236-5241); owner note ibkr-funding-pending.md (identifiers redacted on read; technical options only); tests/ (grep of test names only; nothing executed).

## Mandatory check coverage
| Mandatory check | Item(s) |
|---|---|
| Kill switch in-memory only | J2-01 (CLIs); durable path in loop J2-29 |
| Approval binding (instrument, side, qty, price, age, account, strategy, single use) | J2-02, J2-20 |
| `--dry-run` side effects, every write path | J2-03 + Dry-run write inventory |
| Fresh ledger per process; double submission across processes | J2-19, J2-18, J2-17, J2-15 |
| Cancel finalised on acknowledgement | J2-05 |
| Duplicates, idempotency, client order ids, retry after timeout | J2-30, J2-11, J2-17, J2-18 |
| Partial fills, crash recovery | J2-31, J2-30, J2-14 |
| Paper vs live separation; read-only vs order-capable sessions | J2-06, J2-23, J2-15 |
| Paper-account guard (prefix / server flag / port) | J2-06: none on the order path; prefix only printed; CP port does not distinguish |
| LIVE session blocking read-only capture (options a/b/c) | J2-22 (BLOCKED-BY-DECISION) |
| Real-order gates fail closed; every path to place_order | Gate and call-site inventories; J2-01, J2-03, J2-06, J2-07, J2-08, J2-12, J2-13, J2-29 |
| Broker as authority for fills | J2-31, J2-14 |
| Capture pacing / rate limits | J2-25 |
| Capture reconnect, session boundaries | J2-33 |
| Capture timestamp quality, clock drift | J2-24, J2-21 |
| Capture retention of data/capture/ (code only) | J2-26 |
| Capture account / session type | J2-22, J2-23 |
| IBKR market-data billing | J2-27 |
| Other new findings | J2-09, J2-10, J2-16, J2-28 |

## Gate inventory
| Gate | Defined | Checked on the order path | Fail-closed? | Evidence |
|---|---|---|---|---|
| `ExecutionSafety.allow_real_orders` | src/execution/safety.py:138-147 (hard False) | Not used as a gate; reported (safety.py:314, run_execution.py:218) and in a tautological check (validate_market_data_billing.py:111) | Yes (constant) | CONFIRMED (code) |
| `assert_not_real_money` / `check(LIVE)` | safety.py:155-167, 216-219 | service.py:298; orchestrator.py:311; validator via apply_to | Yes, but on a self-declared label (J2-06) | CONFIRMED (code) |
| `MARKETLENS_ALLOW_REAL_ORDERS` | safety.py:64,149-153 | Never grants; notice only | Yes | CONFIRMED (code); tests/execution/test_safety_and_boundary.py:65-75 |
| `IBKR_ENABLED` | ibkr/config.py:49,216 (`_flag`, default False) | gateway.py:210, 613; config.can_submit_orders:169; forced True by `--mock` (run_ibkr.py:98-102, trading/stack.py:113-115) and capture (capture/stack.py:32) | Yes ("false"/blank/unknown -> False) | CONFIRMED (code) |
| `IBKR_PAPER_ORDERING_ENABLED` | config.py:58,228 | gateway.py:619; trading/stack.py:88-90; run_ibkr.py:425 | Parses fail-closed but is overridden upward by `--allow-paper-orders` (J2-07) | CONFIRMED (code) |
| `IBKR_ENVIRONMENT` | config.py:50,206-212 | config.__post_init__:127-135; gateway ctor:161-165 | Yes (only "paper"; blank -> paper label) | CONFIRMED (code) |
| `MARKETLENS_TRADING_MODE` | trading/mode.py:71,127-134 | Loop only (loop.py:432-439,552-556); not run_ibkr/run_execution/run_operations (J2-01) | Yes where checked (restrict-only) | CONFIRMED (code) |
| Stored TradingMode row | trading/mode.py:116-161; trading_loop_models.py:148-176 | Loop only (J2-01) | Yes (absent/blank/unknown/live -> OFF) | CONFIRMED (code); tests/trading/test_loop_lifecycle.py:127-141 |
| Durable kill switch | trading/mode.py:163-177,247-315 | Loop only (loop.py:432, 552) | Absent row = inactive (mode OFF carries fail-closed) | CONFIRMED (code) |
| In-memory kill switch | safety.py:85-88,171-199 | safety.check:221-224 | Default False in every new process (J2-01) | CONFIRMED (code) |
| Caller permission PAPER_EXECUTION | service.py:83-107,145-149,299 | submit/cancel/modify/resolve_unknown/kill switch | Yes (read-only default); granted by `--allow-paper(-orders)` | CONFIRMED (code) |
| Risk approval `risk_approved` | orchestrator.py:114; validation.py:292-303 | validator | None -> refused; True weakly bound (J2-02); expiry unenforced (J2-20) | CONFIRMED (code) |
| Pre-submission / capture-only guard | submission_guard.py:46-151 | trading/stack.py:88-89,141-146; loop.py:804-814; capture/stack.py:45 | Yes for named methods; gaps J2-08 | CONFIRMED (code) |
| Connection can_submit | gateway.py:630-634; loop.py:461-467 | submit_order | Yes | CONFIRMED (code) |
| Paper-account verification | none on the order path | printed only: run_ibkr.py:244-253, check_gateway_account.py:83-85; enforced only in validate_market_data_billing.py:132-141 (accounts[0]) | ABSENT (J2-06) | CONFIRMED (code) |
| Write-ahead + unique idempotency index | orchestrator.py:554-578; execution_schema.py:213-215 | every ExecutionService.submit | Yes (store failure -> not sent) | CONFIRMED (code) |

## Broker call-site inventory
| Call site | Reached from | Gates on the path |
|---|---|---|
| ibkr/transport.py:491-497 `place_order` | gateway.py:649 only | gateway: IBKR_ENABLED, can_submit_orders, connection, conid; orchestrator._submit write-ahead; validator (safety.check incl. in-memory kill switch, risk_approved, mapping, capability, session, buying power); service.submit (assert_not_real_money, PAPER_EXECUTION). service.submit callers: scripts/run_ibkr.py:436 (adds only config.can_submit_orders; NO trading mode, durable kill switch, paper-account check; ignores --dry-run); src/trading/loop.py:834 (adds mode, durable kill switch, blocks, pre-submission/dry-run stop, may_submit); scripts/run_execution.py:392 (in-process paper gateway; same omissions) |
| transport.py:499-504 `reply(confirmed=True)` | gateway.py:713 | only after a place_order response; auto-confirms (J2-12) |
| transport.py:506-509 `cancel_order` | gateway.py:731 <- service.py:312 | PAPER_EXECUTION only; no kill switch/enabled/ordering check; no production caller found (J2-05) |
| transport.py:289 public `request()` | any holder of the transport | not wrapped by ReadOnlyTransport (J2-08); internal POSTs: auth/status, ssodh/init, tickle, secdef/search |
| `modify_order` | service.py:338 | PAPER_EXECUTION; IBKR capability False (gateway.py:588) -> refused before call |
| paper_gateway.py:270, 294 | run_execution.py | in-process simulator, no network |
| src/paper/executor.py:672, src/paper/session.py:580 | Phase 13 paper sessions (TD-04) | no broker reachable |
| scripts/audit_trading_readiness.py:365 | negative control on mock loop wrapped by PreSubmissionGateway (271-273) | expected to raise; mock transport |
| mock_transport place_order | `--mock` only (run_ibkr.py:110-112, trading/stack.py:123-125, run_operations.py:107, capture/stack.py:35-37) | explicit flag; test helpers imported only by audit_trading_readiness.py (mock, J2-28) |
No path reaches `transport.place_order` without IBKR_ENABLED + can_submit_orders + ExecutionSafety.check + PAPER_EXECUTION. Paths that reach it without trading mode, the durable kill switch and any paper-account verification: `run_ibkr.py --submit`, including under `--dry-run` (J2-01, J2-03, J2-06). run_operations.py connects to the real gateway but has no submit call (grep).

## Dry-run write inventory
`--dry-run` in run_ibkr.py / run_execution.py suppresses only `persist_all()` and broker/account/capability/mapping metadata saves.
| Write | Where | Under --dry-run? |
|---|---|---|
| Execution schema DDL | run_ibkr.py:579, run_execution.py:563 | YES, always |
| execution_orders + order_state_history (write-ahead) | service.py:137-141 <- orchestrator.py:560-562 | YES with --submit |
| orders, history, fills, events, errors, audit (commit at execution_repository.py:239) | service.py:301-302,411-423 | YES with --submit |
| reconciliation_records | service.py:360-361; execution_repository.py:363-376 | YES with --reconcile |
| brokers, broker_accounts, broker_capability, broker_instrument_mapping | run_ibkr.py:179-184,292-295; run_execution.py:157-164 | no |
| Full book flush incl. in-flight->UNKNOWN and resolve-unknown state | persist_all (run_ibkr.py:631-632, run_execution.py:630-631) | no (those state changes are lost) |
| Broker network | connect(): POST ssodh/init, POST auth/status; snapshot in build_request; account/positions in `_prepare`; `--submit`: POST orders + POST reply (venue write); reconcile/resolve: reads | YES, all |
| Files | none found (stdout only) | n/a |
Loop dry run (trading/loop.py:816-824) stops before service.submit; cycle/account-state persistence is the other auditor's scope.

## J2-01 | Durable kill switch and trading mode are not consulted by run_ibkr.py / run_execution.py / run_operations.py (order path bypasses two gates)
- domain: J
- source_refs: §C8 / §F Execution CLI row of docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md ("kill switch in-memory")
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/safety.py:85-88,171-199 (SafetySwitches.emergency_stop in-memory, default False); src/trading/mode.py:8-17,294-315 (durable switch, applied only via apply_to_safety); grep: apply_to_safety is called only at src/trading/loop.py:432; scripts/run_ibkr.py:160-163, scripts/run_execution.py:151-153, scripts/run_operations.py:140 construct a fresh `ExecutionSafety(actor=...)` and never read `TradingModeStore`; scripts/run_execution.py:604-609 (`--kill-switch on` acts on the in-process object only and nothing persists it)
- quote: `safety = ExecutionSafety(actor=args.actor)` (run_ibkr.py:160)
- failure_scenario: Operator activates the durable kill switch (TradingModeStore.activate_kill_switch, trading_mode.kill_switch=1) or leaves trading mode OFF (the fail-closed default). Then `python scripts/run_ibkr.py --submit --allow-paper-orders --decision-id <approved decision covering X> --instrument X` with IBKR_ENABLED=true: SafetySwitches.emergency_stop is False in the new process, TradingModeStore is never resolved, `ExecutionSafety.check` permits, gateway.submit_order -> transport.place_order reaches the venue. Separately, `run_execution.py --kill-switch on` prints "Emergency stop ACTIVE" but the next process starts with the switch released.
- severity: S0
- root_cause_hint: Durable state (Phase 25 TradingModeStore) was wired only into the trading loop; the Phase 14/15 CLIs still build their own unpersisted ExecutionSafety (TD-06: stack assembly duplicated in scripts).
- depends_on / downstream_effects: J2-06 (no paper-account verification) makes this a potential real-money path; J2-02.
- owner_gate: OWNER DECISION on whether CLIs may submit at all while trading mode is OFF.
- proposed_fix: Make ExecutionSafety construction go through one factory that loads TradingModeStore (mode must resolve PAPER, kill switch applied) and fail closed when the store is unreadable; route `--kill-switch` in run_execution.py to TradingModeStore; or remove `--submit` from both CLIs and leave the loop as the only order path.
- closure_criterion: every constructor of ExecutionSafety used on an order-capable path reads durable mode+kill switch; a test proves a CLI submit is refused when trading_mode.kill_switch=1 or mode OFF/absent.
- required_tests: temp-dir SQLite DB with trading_mode row kill_switch=1; run_ibkr/run_execution main() with MockIBKRTransport / paper gateway; assert zero place_order calls on the fake transport and a refusal reason naming the kill switch; same with no trading_mode row (mode OFF).

## J2-02 | Risk approval at the CLI boundary binds only the instrument; not side, quantity, price, age, account, strategy, single use; decision_id not recorded on the order
- domain: J
- source_refs: §F Execution CLI row ("approval not bound to side/quantity/age/single use")
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_ibkr.py:321-385 and 388-411; scripts/run_execution.py:296-356 and 359-385; src/execution/orchestrator.py:111,520 (IntentRequest.decision_id copied to order) and 326-334 (idempotency key excludes decision_id)
- quote: `covered = {change.instrument_id for change in decision.approved_changes}` / `if instrument_id not in covered:` / `return True, ...`
- failure_scenario: Decision D approved months ago "buy 5 X". Operator runs `--submit --decision-id D --instrument X --side sell --quantity 1000 --intent-id a`, then again with `--intent-id b`, `--intent-id c`: each is a new idempotency key, each passes risk_verdict_for (only instrument membership and is_approved are checked), each reaches submit_order. No staleness check on decision.as_of, no check of approved side/target quantity/account/strategy, no consumption marker. `build_request` never sets `decision_id=` (it is absent from the IntentRequest call), so order.decision_id is None and `--trace` cannot show which decision authorised the order.
- severity: S0
- root_cause_hint: risk_verdict_for returns a bare boolean; the approved change object (side, target quantity, limits) is discarded instead of being compared with the request.
- depends_on / downstream_effects: J2-01, J2-06; audit trail (trace) incomplete.
- owner_gate: OWNER DECISION on maximum decision age and single-use semantics.
- proposed_fix: Bind the request to the matching approved change (instrument, side, quantity <= approved delta, limit price bounds, account, strategy/portfolio), reject decisions older than N minutes, record decision_id on the order, and mark a decision as consumed (unique index on decision_id+instrument in execution_orders).
- closure_criterion: tests prove refusal for side mismatch, quantity above the approved change, stale decision, wrong account/strategy, and second use; order rows carry decision_id.
- required_tests: synthetic PortfolioRepository decision in a temp DB; fake gateway counting submit calls; parametrised mismatches; assert decision_id persisted.

## J2-03 | `--dry-run` does not stop submission; run_ibkr.py `--dry-run --submit --allow-paper-orders` sends the order to IBKR and writes the DB
- domain: J
- source_refs: §F Execution CLI row ("--dry-run still writes")
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_ibkr.py:570-571 (help "write nothing to the database"), 421-436 (do_submit never reads args.dry_run), 579 (initialize_execution_schema unconditional), 631-632; scripts/run_execution.py:554-555, 563, 388-392, 630-631; src/execution/service.py:134-141 (_write_ahead wired whenever a repository exists), 301-302 (_persist after every submit), 360-361 (reconcile saves record); src/data_access/execution_repository.py:220-239 (save_execution commits), 363-376 (save_reconciliation commits)
- quote: `parser.add_argument("--dry-run", action="store_true", help="write nothing to the database")` / `result = stack["service"].submit(caller, build_request(stack, args, now))`
- failure_scenario: Operator believes `--dry-run` makes any invocation harmless and runs `run_ibkr.py --dry-run --submit --allow-paper-orders --decision-id D` with IBKR_ENABLED=true: the order is placed at the venue (transport.place_order, plus auto-confirmation replies), and execution_orders / order_state_history / events / errors / audit rows are committed via _write_ahead and _persist. `--dry-run --reconcile` commits reconciliation_records. Schema DDL runs on every invocation. In run_execution.py the same applies against the in-process paper venue (DB rows written).
- severity: S0 (run_ibkr: venue order under a flag named dry-run); S2 for run_execution (writes only)
- root_cause_hint: `--dry-run` only guards the bulk `persist_all()` and broker/account metadata saves; the service persists unconditionally because it is constructed with a repository.
- depends_on / downstream_effects: J2-01, J2-06.
- owner_gate: none (safety fix).
- proposed_fix: Make `--dry-run` mutually exclusive with `--submit`, `--reconcile`, `--resolve-unknown`, `--kill-switch` (argparse error), and construct ExecutionService with repository=None (or a read-only connection `file:...?mode=ro`) under `--dry-run`.
- closure_criterion: argparse refuses the combination; under --dry-run the DB file hash and mtime are unchanged and the fake transport records zero write calls.
- required_tests: temp DB copy; MockIBKRTransport; run main() with --dry-run and each command; assert no place_order/reply/cancel and byte-identical DB.

## J2-06 | No paper-account verification on the order path: "paper" is a self-declared label, the gateway session decides the real account
- domain: J
- source_refs: owner note ibkr-funding-pending.md (technical options only); TD register IBKR entries (to be cross-checked)
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/adapters/ibkr/config.py:106-108,127-135,161-170 (environment defaults to PAPER and can_submit_orders checks only flags and the label); src/execution/adapters/ibkr/gateway.py:605-649 (submit_order: enabled, can_submit_orders, connection state, conid; then `account_id = order.account_id or self._account()` and place_order -- no account-type check); scripts/run_ibkr.py:244-253 (DU-prefix test only PRINTS a warning in --account-info); scripts/check_gateway_account.py:83-85 (prefix classification, print only); src/trading/stack.py:165-179 (registers whatever IBKR_ACCOUNT_ID says as an ExecutionEnvironment.PAPER account)
- quote: `return (self.enabled and self.ordering_enabled and self.is_paper` / `and not self.environment.is_real_money)`
- failure_scenario: The Client Portal Gateway on localhost:5000 is logged into the LIVE (funded) username (Client Portal uses the same port for paper and live; the session, not the port, decides). IBKR_ENABLED=true, IBKR_ACCOUNT_ID=<live account [REDACTED]> (or unset, in which case _account() picks discovered[0]). `run_ibkr.py --submit --allow-paper-orders --decision-id D` -> config.environment==PAPER (default label), can_submit_orders True, ExecutionSafety.check(PAPER) permits, submit_order POSTs /iserver/account/<live>/orders and auto-confirms warnings (gateway.py:698-720). A real-money order is placed while every gate reports "paper". No code compares the account id against the DU prefix, the server-reported account type, or the session's paper flag before place_order.
- severity: S0
- root_cause_hint: Phase 15 enforced "paper" in the type system (ExecutionEnvironment) but never bound that label to an observed property of the venue session.
- depends_on / downstream_effects: magnifies J2-01, J2-02, J2-03, J2-13.
- owner_gate: OWNER DECISION on the authoritative paper test (server-reported flag from /portfolio/accounts or /iserver/accounts, plus DU prefix as a second check).
- proposed_fix: In IBKRGateway.connect()/submit_order, query the session's accounts, require the target account to be reported as paper by the server AND to match the paper prefix, and refuse (fail closed) on any mismatch, unknown answer or multiple accounts; persist the verified account id and refuse if it changes mid-process.
- closure_criterion: submit_order cannot reach transport.place_order unless a server-reported paper verification for exactly that account succeeded in the same session; tests cover live-looking id, missing flag, discovery failure.
- required_tests: MockIBKRTransport variants returning a non-paper account id / isPaper false / error; assert zero place_order calls and a specific reject code.

## J2-05 | Cancel finalised on acknowledgement
- domain: J
- source_refs: §F Execution CLI row ("cancel finalised on acknowledgement")
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/service.py:305-319; src/execution/adapters/ibkr/gateway.py:722-759 (IBKR returns accepted=True with state CANCEL_REQUESTED, not CANCELLED)
- quote: `if ack.accepted:` / `self.orchestrator.machine.apply(order, ExecutionOrderState.CANCELLED, ... strict=False)`
- failure_scenario: Working limit order partially fills at the venue while the DELETE is in flight; IBKR answers the DELETE with a msg (accepted). ExecutionService.cancel sets CANCELLED (terminal, strict=False bypasses transition rules) although the venue state is "cancel requested" and fills may still arrive; later fills hit a terminal order and are routed to reconciliation or rejected, and portfolio state under-reports the position.
- severity: S3 (latent: grep finds no caller of ExecutionService.cancel in src/ or scripts/; becomes S2 once the dashboard/API or a CLI calls it). Note also that the cancel path checks only the PAPER_EXECUTION permission: no kill-switch, can_submit_orders or IBKR_ENABLED check before transport.cancel_order (gateway.py:722-733).
- root_cause_hint: ack.state is ignored; the service hard-codes CANCELLED.
- depends_on / downstream_effects: reconciliation noise; fill attribution.
- owner_gate: none
- proposed_fix: apply ack.state (CANCEL_REQUESTED) and let poll_events / reconciliation move to CANCELLED on venue confirmation.
- closure_criterion: test where the fake venue acks a cancel and then reports a fill; order ends PARTIALLY_FILLED/FILLED, never CANCELLED-then-filled.
- required_tests: fake gateway with delayed cancel confirmation and an interleaved execution.

## J2-07 | One CLI flag opens two "independent" gates (`--allow-paper-orders` overrides IBKR_PAPER_ORDERING_ENABLED and grants PAPER_EXECUTION)
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_ibkr.py:105-106 (`overrides["ordering_enabled"] = True`), 195-200 (same flag appends PAPER_EXECUTION), 26-34 (docstring says IBKR_PAPER_ORDERING_ENABLED is "a separate flag, off by default"); src/trading/stack.py:118-119 and 211-224 (same pattern for the loop); src/execution/adapters/ibkr/config.py:197-231 (overrides applied after env)
- quote: `if args.allow_paper_orders:` / `overrides["ordering_enabled"] = True`
- failure_scenario: IBKR_PAPER_ORDERING_ENABLED unset (operator's environment-level "off"), operator passes `--allow-paper-orders`: the env gate is silently replaced and the caller permission is granted in the same step. Only IBKR_ENABLED remains as an env-level gate (and `--mock` forces it True, run_ibkr.py:98-102).
- severity: S2
- root_cause_hint: env value treated as a default rather than a ceiling.
- owner_gate: OWNER DECISION (env as ceiling vs flag as override).
- proposed_fix: require BOTH the env flag and the CLI flag (env may restrict, never be overridden upward), mirroring the MARKETLENS_TRADING_MODE rule in src/trading/mode.py:58-71.
- closure_criterion: test with env unset + flag set -> refused.
- required_tests: monkeypatched env in a hermetic test; fake transport.

## J2-08 | Capture read-only guard is incomplete: public `transport.request()` passes through; ContractResolver keeps the unwrapped transport
- domain: J
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the gap; INFERENCE for exploitability (no caller found by grep of `transport.request(` in src/ and scripts/)
- evidence: src/execution/adapters/submission_guard.py:92,118-128 (only place_order, cancel_order, reply wrapped; `__getattr__` delegates everything else); src/execution/adapters/ibkr/transport.py:289-349 (public `request(method, endpoint, payload)` can POST/DELETE any endpoint); src/execution/adapters/ibkr/gateway.py:177 (`ContractResolver(transport, ...)` captures the original transport before capture_only swaps `gateway.transport`, submission_guard.py:145-148)
- quote: `TRANSPORT_WRITE_METHODS = ("place_order", "cancel_order", "reply")`
- failure_scenario: Any future capture-side code calling `gateway.transport.request("POST", "/iserver/account/<id>/orders", ...)` or using `gateway.resolver.transport.place_order(...)` reaches the venue despite `capture_only`; the docstring claims "every path that reaches the venue ... meets a guard".
- severity: S2 (latent; would be S0 if any caller appears)
- root_cause_hint: deny-list wrapper instead of allow-list.
- proposed_fix: allow-list in ReadOnlyTransport (only GET plus the named POST read endpoints auth/status, tickle, secdef/search, ssodh/init) and refuse request() with any other method/endpoint; rewrap resolver.transport.
- closure_criterion: test that ReadOnlyTransport.request("POST", ".../orders") and resolver.transport.place_order both raise BrokerSubmissionForbidden.
- required_tests: fake inner transport recording calls.

## J2-09 | run_ibkr.py registers the MOCK account id on the real transport when IBKR_ACCOUNT_ID is unset
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_ibkr.py:146-158 (`account_id = config.account_id or MOCK_ACCOUNT` regardless of --mock); src/execution/adapters/ibkr/mock_transport.py:50
- failure_scenario: Real gateway, no IBKR_ACCOUNT_ID: orders, positions and reconciliation are addressed to the hard-coded mock account; IBKR refuses (fails closed by accident), but reconciliation/`--account-info` balances query a non-existent account and report misleading results. src/trading/stack.py:165 handles this correctly (empty string, no account registered).
- severity: S3
- proposed_fix: mirror trading/stack.py: no account when not mock; refuse --submit without an explicit verified account.
- closure_criterion / required_tests: unit test of build() with real transport class stubbed; account list empty.

## J2-10 | Real IBKR account identifiers committed in tracked source and printed to stdout
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/check_gateway_account.py:6-11 (docstring names two paper account ids: [REDACTED], [REDACTED]; file is tracked per `git ls-files`), 83-85 (prints every discovered account id); scripts/run_ibkr.py:211-213 (config.describe() prints account_id), 246-249 (prints discovered ids); src/execution/adapters/ibkr/config.py:172-195 (describe() "can be printed, logged and serialised into a dashboard payload without redaction" while containing account_id)
- failure_scenario: Account identifiers end up in git history, CI logs and dashboard payloads, contrary to CLAUDE.md reporting standards.
- severity: S3
- proposed_fix: remove ids from the docstring (history needs an owner decision), mask ids in describe()/prints (e.g. last 3 chars).
- owner_gate: OWNER DECISION on history rewrite (do not touch backup-before-redact).
- closure_criterion: grep for the account-id pattern in tracked files returns nothing; describe() masks.
- required_tests: describe() masking test.

## J2-11 | Ambiguous transport failures after the request was sent are classified as REJECTED, not UNKNOWN
- domain: J
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for classification; INFERENCE for venue behaviour
- evidence: src/execution/adapters/ibkr/transport.py:310-323 (only exception class names containing "Timeout" -> TIMEOUT; e.g. requests ConnectionError "Connection aborted"/RemoteDisconnected after the body was sent -> CONNECTION_ERROR), 336-347 (HTTP 5xx -> translated error); src/execution/adapters/ibkr/gateway.py:650-662 (non-TIMEOUT IBKRError -> accepted=False, order.state); src/execution/orchestrator.py:620-635 (not accepted -> REJECTED terminal)
- failure_scenario: POST /orders reaches the gateway, IBKR accepts, the connection is reset (or gateway returns 502/503 after forwarding). The order is recorded REJECTED; no reconciliation is triggered; the operator retries with a new intent id and the venue now holds two orders. Within the same intent the idempotency index returns the rejected order (no auto-resubmit).
- severity: S2
- proposed_fix: treat every post-send failure on place_order/reply (connection reset, 5xx, unparsable body) as UNKNOWN/timed_out; only pre-send failures (connection refused, local throttle) as REJECTED.
- closure_criterion: tests for reset-after-send and 502 producing UNKNOWN.
- required_tests: fake requests session raising ConnectionError after recording the call.

## J2-12 | IBKR order-confirmation questions are auto-confirmed without inspection
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/adapters/ibkr/gateway.py:698-720 (`self.transport.reply(reply_id, confirmed=True)` up to 3 times, message text not checked)
- failure_scenario: IBKR asks a precautionary question (price far from market, size limit, outside RTH, "this account is a live account"-style warnings); the adapter answers yes automatically, so venue-side safety prompts never stop an order. Combined with J2-06 this removes the last venue-side brake.
- severity: S2 (S0 in combination with J2-06)
- proposed_fix: allow-list the message ids that may be confirmed; refuse (REJECTED + record) anything else.
- closure_criterion: test where an unknown confirmation id results in no reply(confirmed=True).
- required_tests: MockIBKRTransport returning a question payload.

## J2-13 | Configuration parsing: invalid numeric env values silently fall back to defaults
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/adapters/ibkr/config.py:83-90, 219-227
- failure_scenario: IBKR_PORT="5001 " typo variants (e.g. "5OO1") silently become 5000, which may be a different gateway/session than intended; IBKR_MAX_REQUESTS_PER_MINUTE invalid -> 50. Boolean flags parse fail closed ("false"/unknown -> False, config.py:76-80) -- that part is correct.
- severity: S3
- proposed_fix: raise IBKRConfigurationError on an unparsable value.
- closure_criterion / required_tests: env with invalid port -> IBKRConfigurationError.

## J2-14 | Unknown-order resolution declares FAILED ("it cannot fill") when the lookup by client id simply misses
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/reconciliation.py:343-373 (`view is None` -> machine.force(FAILED)); src/execution/adapters/ibkr/gateway.py:769-804 (get_order: order_status(lookup_id) then fallback scan of `live_orders()` only); src/execution/adapters/ibkr/transport.py:479-489 (404 -> None); src/execution/adapters/ibkr/errors.py:105 (HTTP 404 -> INVALID_CONTRACT); gateway.py:876-890 (executions whose IBKR order id is not in `_broker_ids` are dropped)
- quote: `if view is None:` / `machine.force(order, ExecutionOrderState.FAILED, ...` / `"the broker has no record of it; it cannot fill"`
- failure_scenario: A submission times out, so the order has only a client order id. Resolution runs the next day (or after IBKR drops the order from /iserver/account/orders, which lists only recent orders). order_status(client id) is a 404 (the endpoint takes IBKR ids) -> None; the live-orders scan misses a filled/aged order -> FAILED (terminal, via force). The venue actually filled it; because the order has no broker_order_id, collect_fills drops its executions as "an order we have no record of", so the position is invisible to the book and the next cycle may buy again. A 404 for any other reason (gateway path/session problem) has the same effect.
- severity: S2 (paper); S0 if combined with a live session (J2-06)
- root_cause_hint: absence from a partial view is treated as proof of non-existence; FAILED is forced rather than left UNKNOWN.
- depends_on / downstream_effects: J2-11 (timeouts), J2-06.
- owner_gate: none
- proposed_fix: on a miss keep UNKNOWN and also search /iserver/account/trades (executions) by cOID/order_ref over several days; only mark FAILED after an affirmative reject/cancel from the venue or a configurable quiet period with no executions; attach the discovered IBKR order id so fills are attributed.
- closure_criterion: tests where the fake venue has a filled order absent from live_orders but present in executions -> resolution adopts FILLED with fills attributed.
- required_tests: MockIBKRTransport with timed-out submit, filled order present only in executions.

## J2-15 | Mock (CI) execution history is written into the canonical database under broker_id "ibkr"
- domain: J
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for wiring; INFERENCE for downstream effect
- evidence: .github/workflows/run_trading_loop.yml:108 (downloads data/marketlens.db), 119-140 (`ARGS="--mock ..."` always), 152-161 (publishes the DB when persist=true and dry_run=false); src/trading/stack.py:113-125,169-179 (mock uses broker_id "ibkr"; only the Broker.adapter string says mock); src/execution/service.py:134-141,301-302 (orders persisted on every submit); src/data_access/execution_repository.py:561-583 (restore loads every "ibkr" order, no transport/mock filter)
- quote: `ARGS="--mock --cycles ${{ inputs.cycles }}"`
- failure_scenario: A dispatched run with persist=true, dry_run=false, allow_paper_orders=true publishes mock orders/fills under broker "ibkr". A later local real run (run_ibkr.py or the loop) restores them as known IBKR orders: in-flight mock orders become UNKNOWN and resolve-unknown queries IBKR with mock ids (-> FAILED per J2-14); reconciliation reports phantom mismatches; dashboards mix mock and paper activity.
- severity: S2
- root_cause_hint: mock-ness is not a property of the persisted order.
- depends_on / downstream_effects: J2-14; dashboard/trading-readiness reports.
- owner_gate: OWNER DECISION (whether CI may persist mock execution at all).
- proposed_fix: separate broker_id (e.g. "ibkr-mock") or an `is_mock` column on execution_orders; refuse to publish a DB containing mock execution rows; restore filters by transport.
- closure_criterion: restore() for a real transport ignores mock rows; publication check fails on mock rows.
- required_tests: temp DB seeded with mock rows; build_stack(mock=False) with stub transport restores zero of them.

## J2-16 | Workflow shell injection via workflow_dispatch inputs (`eval` with interpolated input)
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/run_trading_loop.yml:119-140 (session input interpolated inside single quotes, then `eval python scripts/run_trading_loop.py $ARGS`); .github/workflows/run_paper_session.yml:142 (same eval pattern)
- quote: `eval python scripts/run_trading_loop.py $ARGS`
- failure_scenario: A dispatcher sets `session` to a value containing a single quote followed by a shell command; the command runs in a job holding GITHUB_TOKEN with release/ledger write (publish step). Requires repository write access to dispatch, so exposure is insider/compromised-token only.
- severity: S3
- root_cause_hint: `${{ inputs.* }}` expanded into shell source.
- owner_gate: none (no workflow may be run by the auditor).
- proposed_fix: pass inputs via `env:` and quote "$SESSION"; drop eval; build argv as a bash array.
- closure_criterion: no `${{ inputs.* }}` inside run scripts; static workflow lint clean.
- required_tests: static workflow lint (no execution).

## J2-17 | Restore loads only the newest 10,000 orders; older idempotency keys and old in-flight orders are lost
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/data_access/execution_repository.py:561-571 (`orders_for(..., limit=10_000)`), ~435 (`ORDER BY COALESCE(intent_at, '') DESC LIMIT ?`); src/execution/orchestrator.py:232-253 (index rebuilt only from loaded orders)
- failure_scenario: After 10,000 orders, a re-sent old intent is not recognised in memory; the DB unique index on idempotency_key (execution_schema.py:213-215) makes the write-ahead fail, so the order is REJECTED "not sent" (fail closed, but reported as an adapter error instead of a duplicate); an old in-flight order beyond the limit is never marked UNKNOWN.
- severity: S3
- root_cause_hint: one limit used for two purposes (display and recovery).
- owner_gate: none
- proposed_fix: restore all non-terminal orders unconditionally plus all idempotency keys (keys only), independent of the limit.
- closure_criterion / required_tests: temp DB with more than `limit` orders including an old in-flight one -> it is restored and marked UNKNOWN.

## J2-18 | Double submission across processes/DB copies; no venue-side duplicate check
- domain: J
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the same-file mechanism; INFERENCE for the multi-copy case
- evidence: src/execution/orchestrator.py:554-578 (write-ahead failure -> REJECTED, order not sent); src/execution/service.py:137-141; src/data_access/execution_schema.py:213-215 (UNIQUE idempotency_key); src/data_access/execution_repository.py:241-266 (upsert conflicts on order_id only, so an idempotency conflict raises); src/execution/orchestrator.py:326-334 (key includes intent_id/intent_version)
- failure_scenario: Same DB file, same intent: the second write-ahead raises IntegrityError and that order is not sent (correct). But run_ibkr.py (default intent id "ibkr-cli-1") and the loop use different intent ids for the same economic order, and a local DB vs the CI-published DB are separate files, so the same position change can be sent twice; nothing checks the venue's open orders for an equivalent working order before submitting, and the loop lease (src/trading/leases.py) is not taken by the CLIs.
- severity: S2
- root_cause_hint: idempotency is local-intent identity, not economic identity.
- owner_gate: none
- proposed_fix: before submit, compare against venue open orders (instrument/side/qty) and refuse duplicates; single-writer lease covering CLIs as well as the loop.
- closure_criterion: CLI submit refused while a loop lease is held or an equivalent working order exists at the venue.
- required_tests: temp DB, two orchestrators on one file, fake venue listing an equivalent working order.

## J2-19 | A fresh ledger and full capital per process in run_execution.py (paper venue forgets positions and cash)
- domain: J
- source_refs: §F Execution CLI row ("a fresh ledger per process")
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/run_execution.py:115-127 (`PortfolioLedger(args.capital, run_id="execution-cli")`, `set_market_context(available_cash=args.capital)` on every invocation), 183-187 (only WORKING orders restored into the venue book), 433-440 (reconcile compares that fresh ledger); src/execution/adapters/paper_gateway.py:406-435 (restore_orders restores working orders only, no positions, no cash)
- quote: `ledger = PortfolioLedger(args.capital, run_id="execution-cli")`
- failure_scenario: Run 1 buys 10 X and fills (`--submit --fill`). Run 2 starts with cash = capital and no position: buying-power checks allow spending the same capital again; a sell of X is validated against an empty position; `--reconcile` compares an empty internal book with an equally empty venue book and reports clean although persisted fills say 10 X are held. What is lost per process: cash, positions, realised P&L, and every terminal order's effect on the book.
- severity: S2
- root_cause_hint: TD-04 (two lifecycles); the CLI builds a Phase 13 executor without loading Phase 13 state.
- depends_on / downstream_effects: reconciliation results from this CLI are not evidence.
- owner_gate: none
- proposed_fix: rebuild the ledger from persisted execution_fills (or refuse --submit/--reconcile in this CLI and point to the loop).
- closure_criterion: second-process reconcile reports the position from the first process's fill.
- required_tests: temp DB; two sequential main() calls with --submit --fill then --reconcile.

## J2-20 | Intent expiry (`expires_at`) is carried but never enforced at the execution boundary
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/intake.py:285-297 (sets `expires_at=intent.valid_until`, `decision_id`); src/execution/orchestrator.py:102,523 (copied onto the order only); grep of `expires_at` in src/execution/validation.py, orchestrator.py, ibkr/mapper.py, states.py finds no comparison with `now`; src/execution/validation.py:292-303 (risk check is only `risk_approved is None / False`)
- quote: `expires_at=intent.valid_until))`
- failure_scenario: An intent produced by intake with valid_until T is submitted at T+1h (slow cycle, retry, or a replayed request): validation passes and the order goes to the venue; IBKR receives no GTD/expiry either.
- severity: S2
- root_cause_hint: expiry modelled as provenance rather than as a gate.
- owner_gate: none
- proposed_fix: PreTradeValidator fails `now > expires_at` with a STALE_DATA/INTENT_EXPIRED code; require expires_at for non-CLI requests.
- closure_criterion: test of an expired request rejected before submit_order.
- required_tests: fake gateway; IntentRequest with expires_at in the past.

## J2-21 | IBKRGateway.quote ignores IBKR's realtime/delayed marker: delayed data is reported AVAILABLE and "fresh enough to trade on"
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/execution/adapters/ibkr/mapper.py:417-450 (SNAPSHOT_FIELDS = 31,84,86,88; field 6509 not requested; broker_at = `_updated`); src/execution/adapters/ibkr/gateway.py:432-442 (AVAILABLE whenever last or mid exists), 127-134 (freshness by `_updated` age); contrast src/marketdata/quotes.py:46-61 (operational path reads 6509 and returns DELAYED)
- quote: `availability=(MarketDataAvailability.AVAILABLE` / `if raw["last"] is not None or raw["mid"] is not None`
- failure_scenario: Paper session receives delayed data (the owner note reports this was the case for weeks). `run_ibkr.py --quote` prints "fresh enough to trade on: True"; `build_request` uses the delayed mid as reference/decision price, so a limit policy prices off 15-minute-old data and slippage is measured against it; `_venue_session` (non-US instruments) treats it as an open session. Two classifiers disagree on the same payload.
- severity: S2
- root_cause_hint: Phase 25.7 moved availability classification to src/marketdata/quotes.py but the adapter's own quote() was not switched to it.
- owner_gate: none
- proposed_fix: request 6509 in SNAPSHOT_FIELDS and reuse src/marketdata/quotes.py classification inside IBKRGateway.quote.
- closure_criterion: a payload with 6509="D..." yields DELAYED / not tradeable from both paths.
- required_tests: mapper/gateway unit test with synthetic payloads.

## J2-22 | Capture records no account identity; whether a LIVE session may block or feed read-only capture is an open owner decision (options a/b/c)
- domain: J
- source_refs: owner note ibkr-funding-pending.md (technical content only; identifiers and personal data not reproduced); scripts/validate_market_data_billing.py:43-47 ("still-open question")
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (code) for current behaviour; REPORTED for venue behaviour
- evidence: grep of "account" in src/capture/*.py, scripts/run_capture.py, scripts/capture_supervisor.py: no account is read or stored (only docstring mentions); src/capture/stack.py:31-45 (capture talks to whatever session the gateway holds); src/execution/adapters/ibkr/gateway.py:231-235 (competing session -> AUTH_FAILED, no retry); src/capture/runner.py:537-560 (non-connected -> WAITING_FOR_AUTH and retry); scripts/check_gateway_account.py:83-85 (manual check only)
- quote: `if status.competing:` / `self._state = BrokerConnectionState.AUTH_FAILED`
- failure_scenario: (REPORTED) IBKR lets only one of the linked live/paper usernames hold a market-data session at a time. A browser Client Portal login as the live user makes the gateway session competing -> capture sits in WAITING_FOR_AUTH and loses the session's minutes (recorded only as auth state, not as "competing" or which account). Conversely, if the gateway itself is logged in as the live user, capture runs normally and nothing records that the data (and any billing) came from the live account.
- severity: S2
- root_cause_hint: account identity never enters the capture record.
- depends_on / downstream_effects: J2-06 (the execution side needs the guard regardless of the option chosen); J2-27 (billing attribution).
- owner_gate: OWNER DECISION among (a) record and flag the account per session, never refuse capture, hard-refuse in the trading layer; (b) capture refuses on a non-paper account; (c) guard execution/config only, capture keeps no account record. All three options include an execution-side guard, so J2-06 is not blocked by this decision.
- proposed_fix: independent of the option: store the session's account id (masked) and a paper/live classification per capture session, and record a distinct COMPETING_SESSION event.
- closure_criterion: owner decision recorded; capture_sessions carries account classification; test with a fake transport reporting competing=True emits COMPETING_SESSION.
- required_tests: tests/capture harness with fake transport returning a non-paper id / competing flag.

## J2-23 | No separation between read-only and order-capable broker sessions; the guard is per process object only
- domain: J
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for shared configuration; INFERENCE for operational overlap
- evidence: src/capture/stack.py:31-45 and src/trading/stack.py:121-125 and scripts/run_ibkr.py:108-112 all build ClientPortalTransport from the same IBKR_HOST/IBKR_PORT (config.py:214-220); src/execution/adapters/submission_guard.py:137-151 (guard wraps the in-process object only)
- failure_scenario: The capture task (Windows scheduled task, deploy/windows/capture_task.ps1:79-111, runs as the interactive user with that user's environment) and an order-capable CLI/loop share one authenticated gateway session. Nothing at the session level is read-only; any process on the host that sets IBKR_ENABLED and IBKR_PAPER_ORDERING_ENABLED (or passes --allow-paper-orders) can trade through the session that capture keeps alive with its keepalives (runner.py:452-486).
- severity: S2
- root_cause_hint: Client Portal has one session per gateway; separation would need a second gateway/user or read-only API permissions on the IBKR user.
- owner_gate: OWNER DECISION (separate read-only IBKR user / gateway instance for capture).
- proposed_fix: run capture against a gateway logged in as a user whose trading permissions are disabled at IBKR, on a different port; make the order path refuse that port.
- closure_criterion: documented separate session; config test that the order path refuses the capture port.
- required_tests: config unit tests only.

## J2-24 | Capture clock-skew detection is one-sided; "venue time" is the gateway's `_updated` cache stamp
- domain: J
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the one-sided check; INFERENCE that `_updated` is gateway cache time rather than exchange time
- evidence: src/capture/runner.py:756-772 (`if lag is not None and lag < -self.config.clock_skew_seconds` only); 143-145 (comment: venue ahead => local clock wrong); src/execution/adapters/ibkr/mapper.py:144-153,447 (broker_at from `_updated`, epoch ms or s heuristic `raw > 1e11`)
- quote: `if lag is not None and lag < -self.config.clock_skew_seconds:`
- failure_scenario: Local clock FAST by 5 minutes: lag looks like +300 s of latency, ticks are not labelled CLOCK_SKEW, freshness gates computed against local now classify every quote stale (trading path) while capture lifecycle boundaries (in-session, finalisation, feature cutoffs) shift by 5 minutes unlabelled. Exchange trade time is never captured, so "venue time" cannot distinguish a stale cache from a quiet instrument.
- severity: S2
- root_cause_hint: only the failure mode observed on 2026-09-21 (slow clock) was handled.
- owner_gate: none
- proposed_fix: symmetric bound on |lag| with a separate latency budget; record an NTP offset (w32tm) per session; label `_updated` as gateway time in schema docs.
- closure_criterion: test with a fake clock ahead of venue time -> CLOCK_SKEW label.
- required_tests: tests/capture harness with a fake clock and synthetic `_updated`.

## J2-25 | Request pacing is per process; capture, loop and CLIs on one gateway do not share a budget; snapshot subscriptions are never released
- domain: J
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for per-process budgets; INFERENCE for venue pacing effects
- evidence: src/execution/adapters/ibkr/transport.py:240,267-287 (in-memory deque per transport instance); src/capture/runner.py:204 (capture budget from the same per-process max_requests_per_minute); grep "unsubscribe" in src/execution, src/capture, src/marketdata: only gateway.py docstring mention, no call (src/adaptive/entitlement.py mentions it)
- failure_scenario: Capture at its budget plus a loop cycle plus an operator CLI exceed the intended 50/min against the same gateway; IBKR pacing errors (429) then hit capture ticks or, worse, an order-status query during UNKNOWN resolution. Market-data lines opened by /iserver/marketdata/snapshot accumulate (gateway line limit) across a long capture day.
- severity: S3
- root_cause_hint: budget is a property of the process, not the gateway.
- owner_gate: none
- proposed_fix: file-lock/DB-backed shared token bucket keyed by gateway host:port; periodic unsubscribe of conids no longer in the universe.
- closure_criterion: two transports in one test share one budget.
- required_tests: hermetic shared-budget unit test.

## J2-26 | Capture retention: bars pruned only after a research copy exists (correct); market_data_cycles pruned unconditionally after 30 days
- domain: J
- status: IMPLEMENTED-TESTED-STATIC (bar retention; test source tests/capture/test_capture_25_9g.py:622 calls prune_archived) with a residual PLAUSIBLE-DEFECT on cycles
- evidence_label: CONFIRMED (code)
- evidence: src/capture/quality.py:375-404; src/capture/runner.py:142,694; scripts/run_capture.py:55 (default DB data/capture/intraday_capture.db -- path only, not opened)
- quote: `DELETE FROM market_data_cycles WHERE started_at < ?`
- failure_scenario: Cycle-level audit evidence (request/health per cycle) older than 30 days is deleted with no archive copy, so a later quality dispute about an old session can only rely on capture_ticks.
- severity: S3
- owner_gate: OWNER DECISION on audit retention period.
- proposed_fix: archive cycles alongside bars or keep them for the research retention period.
- closure_criterion: cycles older than the window exist in an archive table before deletion.
- required_tests: temp capture DB with synthetic rows.

## J2-27 | Market-data billing exposure is controlled only in the validation tool; capture has no cost ceiling or account attribution
- domain: J
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for where ceilings exist; REPORTED for IBKR billing terms (owner note / ticket: per-snapshot charge capped per exchange per month)
- evidence: scripts/validate_market_data_billing.py:1-47 (explicit ceilings, paper-only check), 100-145 (checks only `accounts[0]`; `broker_writes_blocked = not ExecutionSafety().allow_real_orders` is a tautology since the property is hard-coded False, safety.py:138-147); src/capture/runner.py:709-713 (every tick sends snapshot requests, no cost accounting, no account record)
- failure_scenario: If the gateway is logged into the live user, every capture tick is a billable snapshot on that account with no ceiling and no record; the billing tool's paper check passes when the paper id is listed first even if a live id is also present.
- severity: S3
- owner_gate: OWNER DECISION (linked to J2-22).
- proposed_fix: check every discovered account; record account classification per capture session; replace the tautological check with a check that the transport is ReadOnlyTransport.
- closure_criterion: tests with a multi-account fake transport.
- required_tests: hermetic fake transport.

## J2-28 | Production script imports the tests package
- domain: J
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/audit_trading_readiness.py:249-275 (`from tests.trading.helpers import ...` inside `_scenario`, mock venue, in-memory connection via helpers.make_connection)
- failure_scenario: The readiness audit fails (ImportError) in any deployment that ships without tests/, and test-helper changes silently change an operational audit. No broker leak: the helpers build `build_stack(..., mock=True)` (tests/trading/helpers.py ~150).
- severity: S3
- proposed_fix: move the scenario builders into src/trading/ (or a dedicated fixtures module under src) and import them from both.
- closure_criterion: grep `from tests` in scripts/ and src/ returns nothing.
- required_tests: none beyond existing.

## J2-29 | Hard real-money refusals (label level) fail closed
- domain: J
- status: IMPLEMENTED-TESTED-STATIC (test sources: tests/execution/test_safety_and_boundary.py:65-75; tests/execution/test_phase16_live_safety.py; tests/trading/test_loop_lifecycle.py:127-141). Tests not run.
- evidence_label: CONFIRMED (code)
- evidence: src/execution/safety.py:138-167,216-219,280-297; src/execution/service.py:294-299; src/execution/orchestrator.py:308-311; src/domain/broker_models.py:116-117,756-797; src/execution/adapters/ibkr/config.py:127-135,206-212; src/execution/adapters/ibkr/gateway.py:161-165; src/trading/mode.py:116-161; src/domain/trading_loop_models.py:148-176
- quote: `return False` (allow_real_orders) / `if raw_env and raw_env != TradingMode.PAPER.value:`
- failure_scenario: none found for configuration values (case/whitespace normalised; "false"/unknown -> off; LIVE refused at write and read). Caveat: all checks act on self-declared labels; none verifies the venue session (J2-06).
- severity: n/a (control present); residual in J2-06
- root_cause_hint / depends_on: J2-06
- owner_gate: none
- proposed_fix: none beyond J2-06.
- closure_criterion: n/a
- required_tests: existing, plus J2-06 tests.

## J2-30 | Timeouts become UNKNOWN, never resubmitted; write-ahead before the venue call; restart marks in-flight UNKNOWN
- domain: J
- status: IMPLEMENTED-TESTED-STATIC (tests/execution/test_adversarial.py:161-171,242-278; tests/execution/ibkr/test_ibkr_adversarial.py:61,447-461; tests/execution/test_phase16_live_safety.py:468,518). Tests not run.
- evidence_label: CONFIRMED (code)
- evidence: src/execution/orchestrator.py:265-273,554-618; src/execution/adapters/ibkr/gateway.py:650-658,682-689; scripts/run_ibkr.py:168-177; src/trading/stack.py:186-195; src/execution/policy.py:96-104 (client order id derived from the idempotency key, sent as cOID, mapper.py:213)
- failure_scenario: residual gaps recorded separately: post-send non-timeout failures -> REJECTED (J2-11); resolution can force FAILED (J2-14); UNKNOWN marking not persisted under --dry-run.
- severity: n/a (control present)
- owner_gate: none
- proposed_fix / closure_criterion / required_tests: see J2-11, J2-14.

## J2-31 | Partial fills, over-fills, broker as authority for fills
- domain: J
- status: IMPLEMENTED-TESTED-STATIC (partial/half-fill tests located by grep in tests/trading/test_audit_25_5.py, tests/trading/test_end_to_end_paper.py, tests/execution/ibkr/test_ibkr_adversarial.py; not run)
- evidence_label: CONFIRMED (code)
- evidence: src/execution/orchestrator.py:668-777; src/execution/adapters/ibkr/gateway.py:859-900,933-942; src/execution/reconciliation.py:375-386
- failure_scenario: residual: executions for an order with no known IBKR order id are dropped with `continue` (gateway.py:884-890) instead of being reported, which is how J2-14 loses fills.
- severity: S3 (residual)
- owner_gate: none
- proposed_fix: emit dropped executions as reconciliation findings.
- closure_criterion: dropped executions appear in reconciliation output.
- required_tests: fake transport with an execution for an unmapped order id.

## J2-32 | Capture write guard on the named gateway/transport methods
- domain: J
- status: IMPLEMENTED-TESTED-STATIC (tests/capture/test_capture_25_9g.py:34,491; tests/trading/test_execution_readiness_25_9e.py:33,464; tests/adaptive/test_market_data_boundary.py:351). Tests not run.
- evidence_label: CONFIRMED (code)
- evidence: src/execution/adapters/submission_guard.py:46-151; src/capture/stack.py:31-45
- failure_scenario: residual gaps in J2-08.
- severity: n/a; residual S2 in J2-08
- owner_gate: none
- proposed_fix / closure_criterion / required_tests: see J2-08.

## J2-33 | Capture reconnect and session boundaries
- domain: J
- status: IMPLEMENTED-OPT-IN (runs only when the owner installs the Windows task/supervisor; tests located in tests/capture/test_capture_failures_25_9g.py e.g. :410, tests/capture/test_supervisor_25_9g.py; not run)
- evidence_label: CONFIRMED (code)
- evidence: src/capture/runner.py:452-560 (idle keepalive, heartbeat then connect, WAITING_FOR_AUTH once, retry), 488-533 (pre-open warm-up, active, closing by exchange-calendar window); src/execution/adapters/ibkr/gateway.py:202-254; deploy/windows/capture_task.ps1:79-111 (RunLevel Limited, interactive user, RestartCount 3, STOP file)
- failure_scenario: residual: every reconnect POSTs /iserver/auth/ssodh/init (transport.py:379-411, documented UNVERIFIED against the venue); whether that can take over a competing brokerage session is NOT VERIFIED; boundaries rely on the local clock (J2-24).
- severity: S3 (residual)
- owner_gate: none
- proposed_fix: record competing state distinctly (J2-22); verify ssodh/init semantics before relying on it.
- closure_criterion: documented, tested behaviour for a competing session.
- required_tests: tests/capture harness with competing=True.

## Not verifiable
- Live IBKR behaviour (paper vs live session on port 5000, `_updated` semantics, 404 for client ids, confirmation-question ids, ssodh/init competing behaviour, pacing limits, line limits, billing caps): no network or gateway permitted -- INFERENCE/REPORTED only.
- Whether any test passes: no tests were run (Section 3.3); IMPLEMENTED-TESTED-STATIC means matching test source exists.
- Contents of data/capture/ (intraday_capture.db, logs), data/marketlens.db and whether execution_orders already contains mock or real IBKR rows (J2-15, J2-17): PROTECTED/INACCESSIBLE.
- Whether the CI workflows were ever dispatched with persist=true and allow_paper_orders=true (no GitHub API) -- J2-15 impact unknown.
- Whether the owner's gateway is currently logged into a paper or live user, and which account capture sessions used: not recorded in code; data protected.
- src/execution/session.py, limits.py, governance.py, monitoring.py, outcomes.py, events.py, states.py, validation.py (beyond 288-305), contracts.py, mock_transport.py, src/paper/*, src/capture/audit.py, universe.py, features.py, src/marketdata/service.py, intraday.py, bars.py: not read line by line in this sweep (only greps); findings there, if any, are NOT VERIFIED.
- The loop's own pre-intent stages and loop persistence under dry run: other auditor's scope.
