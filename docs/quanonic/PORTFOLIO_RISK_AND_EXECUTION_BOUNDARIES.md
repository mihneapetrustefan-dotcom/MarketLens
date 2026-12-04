# Portfolio, risk and execution boundaries

> Canonical page for: portfolio construction, the risk engine, backtesting, paper sessions,
> execution intent, broker adapters, IBKR integration, order authorization, kill switches, the
> approval lifecycle and execution verification.
> **Audit status:** portfolio, risk engine, backtest, IBKR adapter and its paper-account guard,
> trading loop and paper sessions were **not audited** in the November 2026 transformations.
> Existence of a module is not validation. [REPORTED: 2026-11-12 and 2026-11-13 reports]
> No IBKR connection or operation was made to write this page.

## 1. The chain from signal to order

```mermaid
flowchart LR
  SIG[signals] --> SZ[sizing<br/>src/portfolio/sizing.py]
  SZ --> PROP[allocation proposal]
  PROP --> RE{risk engine<br/>src/portfolio/risk_engine.py}
  RE -- approved --> INT[order intent<br/>src/execution/intake.py]
  RE -- rejected --> STOP1[risk_violations]
  INT --> VAL{pre-trade validation<br/>src/execution/validation.py}
  VAL --> SAFE{ExecutionSafety<br/>kill switch, LIVE refused}
  SAFE --> GW[ExecutionGateway]
  GW --> PAPER[paper adapter<br/>simulated fills]
  GW --> DIS[disabled adapter<br/>refuses]
  GW --> GUARD[submission guard<br/>reads only, writes raise]
  GW --> IBKR[IBKR adapter<br/>paper only, behind gates]
```

No scheduled workflow invokes any part of this chain. All entry points are manual CLIs or
`workflow_dispatch` workflows. [VERIFIED]

## 2. Portfolio and risk (Phase 11)

| Module | Responsibility (from docstrings) |
|---|---|
| `src/portfolio/valuation.py` | point-in-time pricing read exclusively from cached candles |
| `src/portfolio/exposure.py` | gross (absolute) and net (signed) exposure by instrument, sector, asset class, currency |
| `src/portfolio/sizing.py` | signals → proposed allocations; "confidence is a gate, not a multiplier" |
| `src/portfolio/constraints.py` | versioned risk-limit sets (`DEFAULT_CONSTRAINT_VERSION = "v1"`) |
| `src/portfolio/risk_engine.py` | decides whether a proposal may become exposure (`RISK_ENGINE_VERSION = "v1"`) |
| `src/portfolio/analytics.py` | risk measurement of the past |
| `src/portfolio/service.py` | entry point: assemble state, measure, size, ask the risk engine |

Default constraint set `v1` includes position weight ≤ 0.20, concentration HHI ≤ 0.25 ("effective
breadth of at least 4"), and a minimum signal confidence of 0.40 before a signal may add exposure;
other limits cover sector and asset-class weight, gross/net exposure, leverage and position count.
CLI: `scripts/evaluate_portfolio_risk.py` (`evaluate_portfolio_risk.yml`, `contents: read`).
[VERIFIED: `src/portfolio/constraints.py`]

## 3. Backtesting (Phase 12)

`src/backtest/engine.py` replays history (`CODE_VERSION = "phase12-v1"`), with simulated execution
(`exec-sim-v1`), deterministic accounting, guards that raise on look-ahead (`guards.py`: "exceptions,
not warnings"), sessions derived from data (`cal-derived-v1`), performance and robustness checks.
CLI `scripts/run_backtest.py`. The README warns that synthetic-signal runs exercise the mechanism
and are "NOT evidence about a strategy". A backtest on stored signals inherits the legacy label bias
of the models that produced them. **Not validated.**

The legacy `src/backtest_engine.py` (used by `run_daily.py`) is a different, simpler check of
logged recommendations.

## 4. Paper sessions (Phase 13)

`src/paper/session.py` advances a paper session tick by tick (`CODE_VERSION = "phase13-v1"`) with
a controllable clock, data-freshness checks ("the most important module in this phase"), health
gates, controls (emergency stops, rate limits, circuit breakers), reconciliation and backtest
comparison. It is deliberately not a daemon. CLI `scripts/run_paper_session.py`. **Not validated
as a track record.**

## 5. Execution layer (Phases 14–16)

* **Gateway interface** `src/execution/gateway.py` — broker-neutral boundary.
* **Order state machine** `src/execution/states.py` — `created → validating → approved → submitting
  → submitted → acknowledged → working → partially_filled/filled/cancel_requested/cancelled …`,
  history in `order_state_history`.
* **Adapters** — `paper_gateway.py` (simulated), `disabled_gateway.py` ("a refusing adapter rather
  than no adapter"), `submission_guard.py` (Phase 25.9E: the real gateway for every read; `submit`,
  `cancel` and `modify` raise `BrokerSubmissionForbidden`), and `ibkr/` (config, contracts, errors,
  gateway, mapper, transport, `mock_transport.py`).
* **Environments** (`ExecutionEnvironment`): `simulation`, `paper`, `demo` (no adapter), `live`
  ("real money; permanently refused").
* **Governance (Phase 16)** `src/execution/governance.py`, `limits.py`, `session.py`,
  `monitoring.py`, `outcomes.py`: execution levels, promotion gates with **four-eyes** approval,
  readiness assessments, capital/loss/position limits, trading-session day state, journal and
  missed trades.
* **CLIs:** `scripts/run_execution.py` (Phase 14), `run_ibkr.py` (Phase 15),
  `run_operations.py` (Phase 16), `audit_live_safety.py` (16 questions about whether real money can
  move), `audit_trading_readiness.py` (25.9E).

## 6. Real-money refusal — three layers

From `src/execution/safety.py`:

1. `ExecutionEnvironment.LIVE` cannot be attached to an implemented broker or to any account — the
   domain types refuse construction.
2. `ExecutionSafety.allow_real_orders` is a read-only property that **always returns `False`**.
3. `ExecutionSafety.check` / `assert_not_real_money` refuse `LIVE` before anything else.

`MARKETLENS_ALLOW_REAL_ORDERS` is read **only so that setting it produces a loud refusal**; it does
not and cannot enable real orders. The IBKR configuration refuses `IBKR_ENVIRONMENT=live`
("Phase 15 is paper-first") and reports `live_execution: False`. The trading loop's `TradingMode`
has `off`, `paper`, `live`; only `paper` is permitted, and `off` is what every failure resolves to;
the environment variable `MARKETLENS_TRADING_MODE` may only **restrict**, never grant.
[VERIFIED: `src/execution/safety.py`, `src/execution/adapters/ibkr/config.py`,
`src/domain/trading_loop_models.py`, `src/trading/mode.py`]

Never set `MARKETLENS_ALLOW_REAL_ORDERS`, `IBKR_PAPER_ORDERING_ENABLED` or `IBKR_ENVIRONMENT=live`.

## 7. IBKR integration

* Transport: Client Portal Web API through a locally running gateway (`https://localhost:5000/v1/api`
  by default); requires a browser login by the owner. [VERIFIED: transport docstring]
* Gates before any paper order: `IBKR_ENABLED`, `IBKR_PAPER_ORDERING_ENABLED`, and per-run flags
  (`--allow-paper-orders` in the trading loop). Capture builds the gateway with ordering forced off.
* **Paper-account guard gap (open):** the configuration refuses `IBKR_ENVIRONMENT=live` as a
  *declaration*, but nothing asks IBKR which account the gateway session actually holds; a read-only
  `accounts()` call exists that could check it. Options (a) record and flag per session, (b) capture
  refuses non-paper accounts, (c) guard the execution layer only — an **OWNER DECISION**.
  [REPORTED: project memory; see the decision record]
* `scripts/check_gateway_account.py` reports which account the gateway holds and whether data is
  real-time (field 6509) — read-only, requires a running gateway.

## 8. The paper-trading loop (Phases 25–25.9E)

`src/trading/loop.py` runs one bounded cycle: mode → health → market data → signals → eligibility →
targets → order intents → (paper) execution → reconciliation; `session_runner.py` schedules cycles;
`leases.py` enforces one operator per broker account; `repository.py` claims cycles atomically.
`run_trading_loop.yml` runs it **with `--mock` by default** because GitHub runners have no Client
Portal gateway, and optionally `--allow-paper-orders`, `--experimental`, `--dry-run`/`--no-dry-run`
from dispatch inputs; it runs `audit_live_safety.py` too. [VERIFIED]

## 9. Kill switches and approval lifecycle

| Control | Scope | Durability |
|---|---|---|
| `ExecutionSafety` kill switch (`activate_kill_switch(reason)`) | execution service | in memory per process — the 2026-11-12 audit reports the execution CLI's kill switch is "in-memory only" |
| `TradingModeStore` durable mode / kill switch | trading loop | stored row with actor, reason and history; environment may only restrict |
| Paper controls | paper session | emergency stop, circuit breakers, rate limits |
| Submission guard | broker writes | structural; raises on every write |

Reported open defects in the execution CLI (2026-11-12, [REPORTED], not fixed except the risk-verdict
hole): risk approval not bound to side, quantity, age or single use; a fresh ledger per process;
cancel finalised on acknowledgement; `--dry-run` writes. *(M02: addressed locally, see §11.)* The risk-verdict hole (an approved decision
with no approved change authorised any instrument) was fixed in `scripts/run_execution.py` (it had
been fixed earlier in `run_ibkr.py`). [VERIFIED: tests `tests/scripts/test_run_execution_risk_verdict.py`,
`test_run_ibkr_risk_verdict.py` exist]

## 10. Execution verification status

| Claim | Status |
|---|---|
| Real money cannot move | Enforced in code (three layers) — VERIFIED by reading; TESTED historically (`tests/execution/test_phase16_live_safety.py`) |
| Paper orders reach IBKR paper correctly | NOT VERIFIED in this documentation; capture produced 0 qualifying real-time sessions |
| Reconciliation correctness | NOT VERIFIED (not audited) |
| Risk engine limits are sound | NOT VERIFIED (not audited) |
| Backtest/paper results are evidence | No — no validated strategy exists |

## 11. M02 safety perimeter (2026-11-18/19)

**Status: implemented locally, uncommitted, not deployed.** Verification: static checks and the owner-authorised restricted copy-run of the M02 test modules only (Option B); results in [`docs/quanonic/missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md`](missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md). Nothing here has run against IBKR, a gateway or a real database.

**One gate set on every order path.** `src/execution/safety_factory.py::build_execution_safety` builds a
`DurableExecutionSafety` for `scripts/run_ibkr.py`, `scripts/run_execution.py`, `scripts/run_operations.py`
and the loop (`src/trading/stack.py`). Every `check()` re-reads `TradingModeStore`: the mode must resolve to
PAPER, the durable kill switch must be off, the automatic loss limit must not have tripped, and an
unreadable store refuses. The orchestrator's `pre_submit_guards` (`src/execution/order_guards.py`) re-read
the same state immediately before `submit_order`. `run_execution.py --kill-switch` now writes through
`TradingModeStore` (activation needs no permission; release needs `--allow-paper`).

**Approval binding.** `src/execution/approval_binding.py::bind_approval`, used by both CLIs and by
`intake.from_decision`: same instrument and side as an approved change; quantity within
|target - current|; portfolio = the decision's; account = the decision's, else the broker-verified
session account; strategy when the decision records one; decision age <= 15 minutes; a limit price within
2% of a verified, non-delayed reference price; single use through the new table
`risk_decision_consumption` (UNIQUE decision_id, instrument_id), consumed before the venue is contacted.
`decision_id` is recorded on the order. Intake never falls back to the target quantity when a delta map is
supplied (`no_actionable_delta`), rejects an intent carrying another decision, and the validator refuses an
expired intent (`expires_at`; intents get `valid_until = as_of + 15 min`). Decisions do not record an
account or strategy today: an open owner question.

**`--dry-run` cannot reach a venue or a database.** In both execution CLIs it is an argparse error
together with `--submit`, `--reconcile`, `--resolve-unknown` (and `--kill-switch` in `run_execution.py`);
the connection is `mode=ro`, the service has no repository, and no DDL runs.

**IBKR paper verification** (`src/execution/adapters/ibkr/paper_verification.py`). On `connect()` and before
every `submit_order` the broker's own `/iserver/accounts` answer must report exactly one account, equal to
`IBKR_ACCOUNT_ID`, with `isPaper` exactly `true`, and the id must start with `DU`; anything else, an
unknown answer or an account change mid-process, refuses. **The field mapping is UNVERIFIED against live
IBKR.** Results are stored masked in `broker_session_verifications` on `--apply` paths. For a real gateway
`IBKR_PAPER_ORDERING_ENABLED` is a ceiling: it and `--allow-paper-orders` are both required (the mock alone
needs only the flag). Without `IBKR_ACCOUNT_ID` the real transport registers no account. Confirmation
questions are answered only for allow-listed message ids (empty by default: every question refuses).
Account ids are masked in `describe()` and every CLI print. Post-send failures (reset, abort, 5xx) are
UNKNOWN, never REJECTED.

**Lifecycle.** A cancel stays `CANCEL_REQUESTED` until the venue confirms; unknown-order resolution
searches the venue's executions by client order id before declaring FAILED and attaches the broker id;
restore loads every non-terminal order and every idempotency key regardless of the 10,000 limit; CLIs
take the same per-account lease as the loop runner and refuse when the venue already holds an equivalent
working order; `run_execution.py` rebuilds its paper ledger from persisted fills; a real stack and
publication refuse a database carrying mock execution history (the mock broker id itself is unchanged:
PARTIAL).

**Portfolio and paper arithmetic.** Sizing `v2` (default for new proposals; `v1` kept) gives SHORT
signals a negative target weight. Concentration (HHI) is checked on the stricter of the current and the
projected book; volatility and drawdown stay on measured values (no projected estimator: PARTIAL). Skipped
HARD scopes are a structured `hard_skipped_scopes` flag. Paper sizing nets working orders; pause, stop and
emergency stop persist the session and the account at once. Loop P&L agreement compares like with like
(net of fees, relative tolerance, "not comparable" when the account holds positions our fills do not
explain or currencies differ). Health inputs `risk_known` and `database_ok` are derived.

**Automatic loss limit (G11; owner-requested; paper only).** `src/execution/loss_limit.py`: loss =
start-of-period equity - current broker-reported equity. Daily limit 2% of start-of-day equity, weekly 5%
of start-of-week equity (UTC days; weeks from Monday), both provisional owner defaults. A breach appends to
`loss_limit_events` and activates the durable kill switch with reason `loss_limit_daily` /
`loss_limit_weekly`; every later order on every path is refused. Never cleared automatically: only
`python scripts/run_trading_loop.py --db <copy> --release-loss-limit --reason "..."` releases it (recorded).
Unmeasurable loss (no equity, no baseline, an UNKNOWN order) refuses exposure-increasing orders; after a
trip no order passes, reductions included (the existing kill-switch rule). Baselines are recorded at the
first `--apply` check of each UTC day/week, so a loss before that first check is not counted; equity is
not reconstructed from fill history (gap).

## 12. IBKR documentary notes (M04, 2026-11-30 / 12-01)

**Documented by IBKR, not yet verified on a live paper session.** No code changed; no gateway, account or session
was used. The sources were given by the owner and were not fetched in M04 (no network). [REPORTED]

* **QB-159 — telling a paper account from a live one.** IBKR documents an `isPaper` field in the brokerage
  accounts response (`/iserver/accounts`) and in the unsolicited account-update messages. A future paper-account
  guard could check it before any session; until verified on a live paper session it is not relied on.
  Sources: https://www.interactivebrokers.com/docs/web-api/v1/endpoints/accounts/receive-brokerage-accounts and
  https://www.interactivebrokers.com/docs/web-api/v1/ws/unsolicited-messages/account-updates
* **O-M03-1 — realized P&L.** IBKR documents realized P&L as NET of commissions. Any reconciliation that adds
  commissions to IBKR's realized figure would double-count them. Source:
  https://www.interactivebrokers.com/support/faq/content/profit-loss-calculated-86690221

Unchanged: no broker connection, no orders, no paper or live session; `MARKETLENS_ALLOW_REAL_ORDERS`,
`IBKR_PAPER_ORDERING_ENABLED` and `IBKR_ENVIRONMENT` were not touched.

## 13. Model selection pinned to one label definition (M05 P8, 2026-12-01)

Owner decision O-M04-10, QB-095 remainder. Implemented locally, **not deployed**.

| What | Before | After |
|---|---|---|
| Trading loop model gate (`TradingLoop._model_governance`, `src/trading/loop.py`) | judged **every** trained model, any label and any label version | judges only models of `SELECTION_LABEL_NAME` / `SELECTION_LABEL_VERSION` = `d5.abnormal_return` / `v1` (`src/modeling/selection.py`); a model of another label or version is never in the deployable map, so its signals read as not deployable |
| No model of that definition, but other models exist | n/a | **fails closed**: the existing "model gate unreadable" path blocks the cycle with the message "no trained model of the pinned label …; models of other label definitions are never used" |
| Empty registry | an answer, not a failure | unchanged |
| `scripts/promote_model.py` | `--label` default: every label | `--label` / `--label-version` default to the pinned pair; promoting a model of another definition is refused (exit 2); demotion of any model stays possible |

**Why that pair.** It is what the scheduled pipeline trains and scores: `pipeline.yml` stage 8 runs
`train_models.py` with no `--label`/`--label-version` (`DEFAULT_LABEL = "d5.abnormal_return"`, default label version
`LEGACY_LABEL_VERSION = "v1"`) and stage 9 runs `predict.py` with the same defaults (tested statically).

**No order path, gate or broker code changed.** The diff touches only the model-gate method, the promotion CLI and
one constant pair; a static test proves `_model_governance` is the only loop function that uses the pin and that it
calls no submit/order/broker/IBKR/transport/risk/sizing code (`tests/safety/test_m05_model_selection_pin.py`).
Nothing is promoted; real orders remain refused by the three layers of §6.

## 14. The eligibility gate refuses protected-predictor models in every session (M07 4A, 2026-12-02)

Owner decision **O-M06-12** closes the gap M06 left open (review F1): a model whose stored feature list contains a
protected predictor (`PROTECTED_PREDICTORS`, today exactly `market.return_60d`, O-M06-6) was never deployable, but
the gate treated a non-deployable model as EXPERIMENTAL, so in a session with `allow_experimental_models` its
signals stayed eligible.

| Before (M06) | After (M07) |
|---|---|
| `_model_governance` marks the model not deployable and names the count on the eligibility stage | unchanged, and it also hands the gate the ids of **every** trained model whose stored feature list holds a protected predictor or cannot be read (any label). This check runs **first and on its own**: if it cannot be read, the cycle is blocked (`MODEL_NOT_DEPLOYABLE`, named detail) and the gate is told to refuse every signal that carries a model (fail closed) |
| gate: not deployable → refused only when the session is not experimental (`MODEL_NOT_DEPLOYABLE`) | gate: a signal **any** of whose model contributions (abstaining ones included) is such a model is refused with the named code **`model_protected_predictor`** in **every** session type; the test runs inside the model-governance step **before** the experimental test, so `allow_experimental_models` cannot admit it |

* **Counted.** Every refusal is one `signal_eligibility` row with that code; `summarize()` counts it under `by_code`,
  and the eligibility stage's detail lists the codes seen.
* **Nothing else changed.** No other gate condition, no threshold, no policy field (`EligibilityPolicy` and its
  version `elig-v1` are unchanged; the refusal shares the governance step's check count, so `checks_performed` of
  every other verdict is unchanged); no order, sizing, risk, broker or IBKR code (static test). A
  `feature-policy-v2` model's signals behave exactly as before (tested verdict by verdict).
* Practical effect today: none — no model is ACTIVE, no trading session runs, and real orders remain refused by the
  three layers of §6.
* Tests: `tests/safety/test_m07_loop_protected_gate.py` (gate verdicts, several contributions, the fail-closed paths,
  and whole loop cycles on the mock venue in an experimental session: a protected model's signal is refused and no
  order is placed; a clean model's signal still trades experimentally); every existing eligibility test passes
  unchanged (`tests/trading/test_loop_lifecycle.py`). Record:
  [`missions/M07_pre_merge_finalisation_2026_12_02/`](missions/M07_pre_merge_finalisation_2026_12_02/).

### M08 — the gate is versioned `elig-v2` (O-M07-3; implemented locally, not deployed)

The M07 semantics above are now named **`elig-v2`** (`ELIGIBILITY_GATE_VERSION`, `src/domain/trading_loop_models.py`);
`elig-v1` stays defined for provenance only (the pre-M07 gate). `EligibilityPolicy.version` defaults to `elig-v2`.
Every new `signal_eligibility` row records the gate semantics that produced it in a new nullable column
`gate_version` (additive migration; rows written before M08 keep `NULL`, never back-filled). **No behaviour change:**
a protected-predictor model's signal is still refused in every session type, also under a policy object still labelled
`elig-v1`, and the gate still fails closed (`tests/safety/test_m08_versions.py`). Record:
[`missions/M08_post_launch_hardening_2026_12_04/`](missions/M08_post_launch_hardening_2026_12_04/).
