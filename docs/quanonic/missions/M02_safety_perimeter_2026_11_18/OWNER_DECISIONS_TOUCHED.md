# M02 — Owner decisions touched

Every provisional default from the M02 brief (Section 6) as implemented, where it lives and how to change
it, followed by the new owner questions found while implementing. Status of everything below:
**implemented locally, uncommitted, not deployed.**

## 1. Defaults applied (M02 Section 6)

| Topic | Default implemented | Where it is configured | How to change it |
|---|---|---|---|
| D-NEW-CI-LEDGER | option (a): tests use a synthetic temporary ledger; `DEFAULT_LEDGER` is refused under `MARKETLENS_TEST_HERMETIC=1`; real-ledger checks only in the owner-run `scripts/audit_protected_ledger.py --ledger <path>` (outside unittest discovery); `tests.yml` removes `research/protected_tests/` from the CI workspace before tests | `tests/research/synthetic_ledger.py`; `src/research/protected_ledger.py::_resolve`; `.github/workflows/tests.yml` | choose another option, then edit those three places |
| D-NEW-VERIFY-PHASES | the unittest step after the database download is removed; `scripts/verify_phases.py` is kept | `.github/workflows/verify_phases.yml` | restore a test step only *before* the download, guarded by a check that `data/marketlens.db` is absent |
| QB-155 CLI policy | the CLIs keep `--submit`, only through the durable gate set (mode PAPER, kill switch off, loss limit not tripped, store readable) | `src/execution/safety_factory.py` (used by `run_ibkr.py`, `run_execution.py`, `run_operations.py`, `src/trading/stack.py`) | to remove CLI submission instead, delete `--submit` from both CLIs |
| QB-156 maximum decision age | 15 minutes | `src/execution/approval_binding.py::MAX_DECISION_AGE` (also `INTENT_VALIDITY`) | edit the constant (code review); deliberately no environment variable |
| QB-156 single use | yes: `risk_decision_consumption`, UNIQUE (decision_id, instrument_id), consumed before the venue is contacted | `ApprovalConsumptionStore`; `DEFAULT_APPROVAL_POLICY.single_use` | set `single_use=False` in a policy object (not recommended) |
| QB-156 limit-price band | 2% around a verified, non-delayed reference price; a limit order without one is refused | `approval_binding.py::LIMIT_PRICE_BAND` | edit the constant |
| QB-160 gate semantics | for a real gateway `IBKR_PAPER_ORDERING_ENABLED` AND `--allow-paper-orders` are both required (environment = ceiling); the **mock** transport needs only the flag (no venue is reachable) | `scripts/run_ibkr.py::build`, `src/trading/stack.py::build_stack` | to require the environment for the mock too, drop the `and args.mock` / `and mock` condition |
| QB-142 sizing | `fixed_fraction` and `volatility_target` **v2** are the defaults for new proposals (SHORT = negative weight); v1 unchanged and selectable (`version="v1"`); no historical result relabelled | `src/portfolio/sizing.py` | pass `version="v1"`; relabelling history remains an owner decision |
| QB-163 identifiers | removed from the current tree (`scripts/check_gateway_account.py`); masked in `describe()`, CLI prints and `broker_session_verifications`; **Git history untouched** | `paper_verification.py::mask_account` | D-NEW-HISTORY stays open |
| G11 daily loss limit | 2% of start-of-day paper equity (UTC day) | `src/execution/loss_limit.py::DAILY_LOSS_LIMIT` | edit the constant |
| G11 weekly loss limit | 5% of start-of-week paper equity (UTC week from Monday 00:00) | `loss_limit.py::WEEKLY_LOSS_LIMIT` | edit the constant |
| G11 release | manual only, recorded, with a reason: `python scripts/run_trading_loop.py --db <copy> --release-loss-limit --reason "..."`; never automatic | `loss_limit.py::release`, `release_all` | — |

Out of scope and untouched, as instructed: the cash/funding policy (QB-145, D-NEW-CASH-POLICY), the
capture account policy (QB-174, B-GUARD), billing ceilings (QB-179), and OG-1…OG-7.

## 2. Further defaults this mission had to choose (please confirm)

| # | Choice made | Why | Alternative |
|---|---|---|---|
| A1 | CI keeps the working copy at `data/marketlens.db` and every workflow passes `--db data/marketlens.db --allow-protected-db` explicitly | relocating the CI working copy would touch download, archives, dashboard and publication in every workflow | move the CI copy to a non-protected path (e.g. `$RUNNER_TEMP`) and drop the flag from workflows |
| A2 | Dry runs of stage scripts open the file `mode=ro` and copy it into memory (`resolve_db(..., scratch=True)`), so the script's own dry-run logic, including DDL, runs against memory | keeps every existing dry-run report working; the file cannot change | strict read-only connections (DDL then fails closed on databases missing tables) |
| A3 | `compute_features.py --archive-dir` is required and must exist; CI passes `data/archives` | QB-254 fail-closed | if `data/archives` is absent in a CI checkout, stage 7 now **fails** until archives are committed; decide whether an explicit `--no-archive` is wanted |
| A4 | Loss-limit baselines are recorded at the **first --apply check** of each UTC day/week; current equity is the broker-reported account equity | the brief's "persisted fill and position history" reconstruction needs a pricing model not present | reconstruct equity from persisted fills and marks; record baselines from a scheduled job |
| A5 | After a loss-limit trip **no** order passes, reductions included (the existing kill-switch rule); when the loss is merely unmeasurable, reductions pass this gate | consistent with Phase 14/25 kill-switch semantics | allow risk-reducing exits after a trip |
| A6 | IBKR confirmation allow-list is **empty**: every venue-side question refuses the order | no message id could be verified against IBKR | name the ids that may be confirmed (`IBKRGateway(confirmable_message_ids=...)`) |
| A7 | Unknown-order resolution searches 7 days of executions by client order id before FAILED; no quiet-period rule | the backlog's quiet period needs an owner value | add a quiet period before FAILED |
| A8 | The mock broker id stays `ibkr` (QB-168 PARTIAL); instead real stacks and `db_publication.py publish` refuse a database whose broker record says mock and which holds orders | renaming ripples through the loop and its tests | rename the mock broker to `ibkr-mock` |
| A9 | `scripts/validate_d20_reversal.py` (the protected D20 runner) is unchanged: its implicit default ledger is the protected record by design | 3.1/3.9 freeze on the protected test procedure | require an explicit `--ledger` there too |
| A10 | `audit_t7_research_database.py` / `rebuild_t7_research_database.py` keep their pinned historical paths (another machine's profile) but refuse them without `--allow-protected-db`; the F6B/C/D research functions keep library defaults to the corpus (CLI explicit) | pinned, reproducible historical procedures | remove the pinned paths and require arguments |

## 3. New owner questions

1. **IBKR paper-verification mapping (QB-159).** The check requires `/iserver/accounts` to return exactly one
   account, `isPaper: true` and a `DU`-prefixed id. This mapping is **UNVERIFIED against live IBKR**; until it
   is confirmed against a real paper session, a real gateway that answers differently refuses every order.
2. **Account and strategy on risk decisions (QB-156).** `risk_decisions` records neither. The binding uses
   the broker-verified session account and the portfolio. Should decisions record the account and strategy
   (an additive column or provenance key)?
3. **Capture port designation (QB-175).** `IBKR_CAPTURE_PORT` exists now; without it the order path is not
   blocked on any port. Should orders be refused until a separate capture port is designated (B-GUARD)?
4. **Mock persistence in CI.** `run_trading_loop.yml` with `persist=true, dry_run=false` now fails at
   publication (mock history is never published). Keep that, or forbid persist for mock runs in the workflow?
5. **`compute_features` archives in CI** (A3).
6. **Snapshot unsubscription (QB-177 second half)** is not implemented; is it wanted?
7. **Git history** of the removed account identifiers: D-NEW-HISTORY remains open (unchanged).
8. **Historical reports with account identifiers (review finding 3).** The two paper account ids removed from
   `scripts/check_gateway_account.py` also appear in two tracked historical reports
   (`docs/AUTOMATION_AUDIT_2026_09_11.md`, `docs/PHASE_25_9H_REPORT.md`). Historical reports may not be edited by a
   mission; redaction there is an owner decision (with D-NEW-HISTORY).
9. **Locally scheduled jobs (review finding 4).** No MarketLens scheduled task is registered on this laptop (checked
   read-only on 2026-11-19). If one is registered later from HEAD's `deploy/windows/capture_task.ps1`, it would
   start the working-tree supervisor without `--db` and exit 2: re-register it from the working-tree script. The
   same applies to any local scheduler calling `run_daily.py` without `--db`.
10. **P&L agreement scope (review finding 8).** While the account holds positions our fills do not explain, the
    loop now reports the P&L comparison as "not comparable" for the whole account instead of blocking; position
    reconciliation still blocks on such positions. Confirm, or ask for a per-instrument comparison (needs
    per-position broker P&L).
11. **`orchestrator.dry_run` and the pre-submit guards (review finding 11).** A dry-run report can say "would
    submit" for an order the loss-limit, duplicate or durable guard would refuse at submission. The guards were
    left out of dry runs because one of them can record a trip; a side-effect-free preview is possible.
