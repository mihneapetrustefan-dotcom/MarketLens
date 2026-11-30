# 05 — Acceptance criteria (end-to-end definition of done)

> **PROPOSAL — NOT APPROVED.** This is a draft written by the M01 audit for the owner to accept, amend or
> reject. Nothing here is in force, and no criterion below is claimed to be met today.
>
> Rules this proposal follows:
> - Every criterion is **verifiable**: it says what evidence closes it (a test, a static check, a
>   workflow log, a query on a *disposable* database, or a signed owner record).
> - There is **no profitability, return, Sharpe or alpha target**. Research criteria are about
>   correctness, provenance and honest comparison with baselines, never about the result.
> - Approved decisions D1–D10 are constraints. A criterion that would need a different decision is
>   marked `OWNER-GATED` with its decision id from [`04_OWNER_DECISION_REGISTER.md`](04_OWNER_DECISION_REGISTER.md).
> - "Hermetic test" means: it creates its own temporary directory or in-memory SQLite database, it never
>   resolves `data/`, `research/protected_tests/` or any `*.db` in the repository, and it needs no
>   network, broker or gateway.
> - Related backlog items are listed by id from [`01_MASTER_BACKLOG.md`](01_MASTER_BACKLOG.md).

Evidence kinds used below: **T** hermetic test that passes in an approved verification environment
([`07_VERIFICATION_CONSTRAINTS.md`](07_VERIFICATION_CONSTRAINTS.md)); **S** static check (script or
review over source); **W** a GitHub Actions run log; **Q** a read-only query on a disposable copy;
**O** owner record (a dated, signed decision).

## AC-1 Pipeline and orchestration

| id | Criterion | Evidence |
|---|---|---|
| AC-1.1 | Every scheduled stage either succeeds or makes the job fail visibly; no step swallows a failure of a write or publish (`|| true`, unchecked `continue-on-error`) unless the step is documented as best-effort *and* its failure is reported in the job summary | S over `.github/workflows/*.yml`; W |
| AC-1.2 | A stage whose upstream failed does not run on partial input (training, signal generation and publication each have an explicit `if:` on their inputs' success) | S; T for the scripts' own fail-closed exits |
| AC-1.3 | The set of workflows on the default branch equals the set the documentation describes; no two workflows share a display name; no byte-identical duplicate workflow exists | S |
| AC-1.4 | Every script invoked by a workflow exists, accepts the flags passed, and receives an explicit `--db` | S |
| AC-1.5 | Two scheduled workflows cannot write the published database concurrently (one concurrency group, or the TD-35 CAS publication, is in force for every writer) | S; W |
| AC-1.6 | Re-running any stage on the same input produces the same rows (idempotency), proven per stage | T |

## AC-2 Provenance and point-in-time correctness

| id | Criterion | Evidence |
|---|---|---|
| AC-2.1 | Every feature value used for training or scoring is computable from data whose availability (`pit-availability-v1` or its successor) is at or before the decision cutoff; a value whose availability cannot be established is absent, with a named exclusion reason | T (fixture with an intraday event on a day whose bar moves strongly) |
| AC-2.2 | Labels, outcomes and future prices are never read by feature, dataset or scoring code paths | S (import/call graph); T |
| AC-2.3 | First-seen timestamps of unchanged content are never overwritten on re-execution (D8); changed content produces a new version with later availability (D6) | T |
| AC-2.4 | No writer uses `INSERT OR REPLACE` / `DELETE`+`INSERT` on a table that holds history (events, fusion decisions, signals, outcomes, labels, revisions), unless the table is documented as current-state only and its history lives in an append-only companion | S inventory; T |
| AC-2.5 | Every methodology change is a new named version beside the old one; stored rows of the old version are byte-identical after the new version is introduced | T; Q |
| AC-2.6 | Unknown timestamps stay unknown (no `COALESCE` with a later clock, no publication-time substitution) | S; T |
| AC-2.7 | Canonical identity changes (TD-20 transitions/aliases) never orphan or duplicate downstream studies, observations, labels or outcomes; an integrity audit reports zero unexplained orphans | T; Q |
| AC-2.8 | `OWNER-GATED (B-PIT, B-LABEL)`: the scheduled path trains and evaluates on point-in-time labels, or the dashboard states that the scheduled model evidence uses the legacy, look-ahead-biased labels | O; W |

## AC-3 Models and evaluation

| id | Criterion | Evidence |
|---|---|---|
| AC-3.1 | Every declared model type can be trained, persisted, loaded and used for prediction with identical outputs before and after persistence; undeclared or untrainable types are rejected at configuration time | T per type |
| AC-3.2 | Evaluation uses time-ordered folds with an embargo/purge that guarantees no training label ends after the first test cutoff | T |
| AC-3.3 | Baselines and the model are scored on exactly the same rows; a baseline that is meaningless for the task type (e.g. majority class for regression) is not reported | T |
| AC-3.4 | Training and scoring share one feature function and one availability rule (parity test on the same fixture) | T |
| AC-3.5 | No model is promoted automatically; promotion records a named human, a reason and the evaluation it relied on | T; S |
| AC-3.6 | Schema migrations of model tables are additive; existing evaluation rows are byte-identical after migration | T |
| AC-3.7 | Every reported metric names its label version, validation method, sample size and baseline set | S over report/dashboard code |

## AC-4 Signals and outcomes

| id | Criterion | Evidence |
|---|---|---|
| AC-4.1 | At most one active signal per (strategy, instrument, horizon); supersession and save happen in one transaction | T across arrival orders |
| AC-4.2 | Signal identity is stable and derived from the same version fields as its id; re-generation never erases a stored signal | T |
| AC-4.3 | Thresholds are consistent: any confidence floor downstream is reachable by the signal generator's ceiling (units checked) | T; S |
| AC-4.4 | A signal that is stale at birth is either suppressed or stored with an explicit stale flag that consumers honour | T |
| AC-4.5 | Outcomes are measured from the subject's own cutoff and only for the subject's own horizon; `PENDING` until the data passes the horizon | T |
| AC-4.6 | Re-scoring never overwrites a stored outcome in place; it writes a new method version or a revision row | T |
| AC-4.7 | Every consumer of outcomes (aggregates, attribution, memory, dashboards, challengers) filters or groups by method version | S; T |
| AC-4.8 | `OWNER-GATED (B-OUT)`: the method version that aggregates and dashboards display is an owner decision on record | O |

## AC-5 Portfolio and risk

| id | Criterion | Evidence |
|---|---|---|
| AC-5.1 | No order intent can be created without an approved risk decision bound to the same instrument, side, quantity, limit price, account, strategy and an expiry; an approval is single-use | T (negative tests for each field) |
| AC-5.2 | Sizing never produces a position from a missing, zero, negative or stale price; it fails closed | T |
| AC-5.3 | The kill switch state is durable (survives a process restart) and is checked immediately before every broker submission | T |
| AC-5.4 | Risk limits (exposure, concentration, drawdown) are evaluated on the post-trade portfolio, with the broker as authority for positions | T with a fake broker |

## AC-6 Backtest and paper sessions

| id | Criterion | Evidence |
|---|---|---|
| AC-6.1 | A backtest never fills at a price that was not knowable at the decision time (no same-bar close fills for decisions taken at that close) | T |
| AC-6.2 | Costs, slippage and corporate actions are explicit inputs with documented defaults; a backtest without them is labelled "frictionless diagnostic" | T; S |
| AC-6.3 | Backtest outputs are stored with the code version, data snapshot identity and parameters needed to reproduce them | T |
| AC-6.4 | A paper session can be reconstructed after a crash from durable state (order ledger, broker reports) without double submission | T with a fake broker |

## AC-7 Execution safeguards

| id | Criterion | Evidence |
|---|---|---|
| AC-7.1 | Real-money orders are structurally impossible in this phase: every broker submission path passes the same fail-closed gate set; a test enumerates every call site of the submission API and proves each is gated | S (call-site inventory); T |
| AC-7.2 | Gate inputs parse strictly (case, whitespace, "false"/"0" strings) and an unparseable value refuses | T |
| AC-7.3 | `--dry-run` performs no write to any database, file or broker; a test asserts byte-identical state after a dry run | T |
| AC-7.4 | Order idempotency: a retried submission after a timeout cannot create a second broker order (client order id reused and checked) | T with a fake broker |
| AC-7.5 | A cancel is final only when the broker reports it cancelled; partial fills are tracked to completion | T |
| AC-7.6 | `OWNER-GATED (B-GUARD)`: the account type of every gateway session used by capture or execution is verified from the broker and recorded; the chosen option (a/b/c) is on record | O; T |

## AC-8 UI and dashboard

| id | Criterion | Evidence |
|---|---|---|
| AC-8.1 | The dashboard publishes strict JSON (no NaN/Infinity) and shows absent values as absent | T |
| AC-8.2 | Every displayed model or signal metric shows its label version, outcome method version and sample size, and the "no demonstrated edge" status while it is true | S; T |
| AC-8.3 | A failed dashboard publish fails the step visibly | S; W |

## AC-9 Operations, observability and runbooks

| id | Criterion | Evidence |
|---|---|---|
| AC-9.1 | Every scheduled job's failure produces an alert or a visible job failure (TD-22) | W |
| AC-9.2 | The integrity audits (referential integrity, orphan counts, PIT invariants) run on a schedule against the published database and fail on regressions | W |
| AC-9.3 | Every runbook names its preconditions, the exact commands with `--db` pointing at a disposable copy, its rollback and the owner decision it needs; no runbook instructs enabling live orders or running the unrestricted test suite on a machine holding protected data | S |
| AC-9.4 | Backup and restore of the published database is tested from the retained content-addressed assets (TD-21, B-6) | W; O |

## AC-10 Security and protected data

| id | Criterion | Evidence |
|---|---|---|
| AC-10.1 | No test, workflow or script resolves a protected path by default; protected paths are reachable only by an explicit, named argument | S; T |
| AC-10.2 | CI never reads `research/protected_tests/ledger.jsonl` or any protected database | S over workflows and test source; W |
| AC-10.3 | Workflows use least-privilege `permissions:` and pinned actions | S |
| AC-10.4 | No secret, account identifier or personal data appears in repository files, logs or artifacts (scanner over the tree and over the workflow logs) | S; W |

## AC-11 Release readiness

| id | Criterion | Evidence |
|---|---|---|
| AC-11.1 | All work is committed on reviewed branches; the uncommitted change set is zero on the development machine | S (`git status`) ; O (B-COMMIT) |
| AC-11.2 | The full hermetic test suite has passed in an owner-approved verification environment, with the command, count and skips recorded | T |
| AC-11.3 | TD-35 prerequisites B-1, B-2, B-3 and B-6 are closed with evidence before the Stage 2 publication workflows are merged | O; W |
| AC-11.4 | The documentation states, for every subsystem, whether it is implemented, opt-in, deployed (committed and scheduled) or not audited, and matches the code | S |
| AC-11.5 | No S0 or S1 backlog item is open without an owner-recorded acceptance of the risk | O |
