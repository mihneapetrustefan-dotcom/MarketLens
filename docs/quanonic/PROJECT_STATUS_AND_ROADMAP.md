# Project status and roadmap

> An honest picture of the platform on 2026-11-17. Classifications are exact:
> **Implemented and tested** (code present; tests passed in the last recorded full run — REPORTED,
> not re-run on this laptop) · **Implemented but not deployed** · **Experimental** · **Partially
> implemented** · **Not audited** · **Blocked by owner decision** · **Blocked by external prerequisite**.
> No dates are promised.

## 1. Status by capability

| Capability | Classification | Evidence / note |
|---|---|---|
| Daily news collection, legacy scoring, dashboard | Implemented and tested; deployed | `daily.yml`; root tests |
| Entity resolution, event extraction, fusion | Implemented and tested; deployed (committed versions) | stages 1–3 |
| Fusion input gate, run ledger, manifest v2 | Implemented but not deployed | TD-35 Stage 2, local |
| Content-addressed DB publication + CAS ledger | Implemented but not deployed; **blocked by external prerequisite** (B-1, B-2, B-3) | TD-35 Scope B |
| Price cache with vintage protection (`price-basis-v1`) | Implemented but not deployed | 2026-11-13 |
| Legacy event studies and labels | Implemented and tested; deployed — **known look-ahead bias** | L1–L6 |
| `pit-session-v1` / `pit-study-v1` labels (step 6b) | Implemented but not deployed; **blocked by owner decision** (`QUANT_PIT_PATH`) | |
| Feature availability rule (`pit-availability-v1`) | Implemented but not deployed | 2026-11-12 |
| Walk-forward training and `eval-contract-v1` | Implemented but not deployed | 2026-11-13 |
| Model promotion | Implemented and tested; **never used** — no `ACTIVE` model | |
| Predictions | Experimental (scheduled with `--experimental`) | |
| Signals | Implemented and tested; deployed on experimental predictions — decision support only | |
| Outcomes `v1` | Implemented and tested; deployed — may be mis-measured | |
| Outcomes `v2` (step 11b) | Implemented but not deployed; blocked by owner decision | |
| Attribution, memory | Implemented and tested; deployed; not audited | |
| Experiment lab, autoresearch, challengers | Experimental; scheduled only as drafts/questions; not audited | |
| Real-data predictive baseline | **Blocked by owner decision** (authorized source) | `run_pit_baseline.py` |
| Portfolio and risk engine | Implemented and tested (unit level); **not audited**; manual only | |
| Backtest | Implemented and tested; **not audited**; not evidence of a strategy | |
| Paper sessions, trading loop | Implemented and tested; **not audited**; GitHub runs use `--mock` | |
| IBKR adapter and paper-account guard | Partially implemented (guard gap); **not audited**; blocked by owner decision (B-GUARD) | |
| Real-money execution | Deliberately not implemented — refused by design | |
| Intraday capture | Implemented and tested; operationally immature (0/20 qualifying sessions); blocked by owner decisions (market data, capture reactivation) | |
| Adaptive decision layer | Experimental / shadow; all flags off | |
| Canonical identity stability (`fingerprint`) | Implemented; production switch not taken (decision D3: retain `report_set`) | TD-20 T4 |
| Historical recovery (TD-20 T6B–T9) | Implemented; research-only artifacts on the source machine | |
| Safe local test execution | **Blocked by owner decision** (remediated sandbox) | testing page |
| Commit of the 190 local changes | **Blocked by owner decision** | |

## 2. Open technical debt (selection; full list in the register)

| TD | Topic | Status |
|---|---|---|
| TD-09 | six unused feature tables | OPEN |
| TD-18 | event confidence weights an unknowable dimension | OPEN |
| TD-19 | `db-latest` concurrency split | OPEN (addressed by Scope B locally) |
| TD-20 | canonical id over a mutable set | partially addressed (T2–T9) |
| TD-21 | backup = one mutable asset | OPEN, HIGH (addressed by Scope B locally) |
| TD-22 | monitoring does not alert; integrity audits run nowhere | OPEN |
| TD-23 | dashboard non-strict JSON, NaN volatility | OPEN |
| TD-25 | SPY minute HTTP 403 | OPEN |
| TD-26/27 | clean-rows attrition; unresolved observation references | addressed in T7 / T3; production via TD-20 |
| TD-29/30 | stamp-based availability; two d1 definitions | remediated locally (scheduled path opt-in) |
| TD-31, TD-32, TD-34 | constant features; fused state has no PIT value; feature cache key | OPEN |
| TD-33 | verifier calendar ends 2026-12-31 | OPEN |
| TD-35 | news collected after cutoff; platform availability; Stage 2 blockers B-1/B-2/B-3/B-6 | OPEN |
| TD-36 | `events.ingestion_time` NULL historically | repaired for new data; backfill OPEN |

## 3. Roadmap (ordered by dependency, not by date)

### Immediate priorities
1. **Make the work durable:** owner-approved commit strategy for the uncommitted work on review
   branches (B-COMMIT), with a line-ending review.
2. **Safe verification:** approve and implement the remediated test sandbox, or rely on CI on a
   branch, so the 6,639-test evidence is re-established in a safe environment (B-TEST).
3. **Decide the PIT path** (B-PIT, B-LABEL) and the outcome method (B-OUT).

### Research validation
4. Authorize a non-protected real-data source and run `pit-baseline-v1` (B-BASELINE) — the first
   evidence that could show or refute predictive value.
5. Measure the coverage cost of `d1` regular-hours exclusion on real data.
6. Re-measure or accept stored `v1` outcomes; then decide on promoting `v2` to aggregates.
7. Address TD-35 (news collected after cutoff) before any claim based on news/sentiment features.

### Engineering reliability
8. TD-35 Stage 2 adoption: B-1 → B-2 → merge → B-3 bootstrap → observe; decide B-6.
9. Fix the reported execution-CLI defects (approval binding, durable kill switch, `--dry-run` writes).
10. Make integrity audits run and alert (TD-22); duplicate workflow names cleaned up by owner decision.
11. Replace tests that read the real ledger or local databases with fixture-based equivalents.

### Data infrastructure
12. TD-35 Stages 3–4 (immutable report versions, canonical versioning, freeze `fusion_timeline`).
13. Re-base split-affected instruments (B-REBASE); resolve TD-25 (SPY minute data).
14. Asset retention policy (B-6); backup independence (TD-21).

### Risk and execution validation
15. Audit portfolio, risk engine, backtest, paper sessions, trading loop and the IBKR adapter.
16. Decide the paper-account guard (B-GUARD) and the market-data plan (B-MDATA); then capture maturity
    (20 qualifying real-time sessions).

### Product maturity
17. Only after a model passes the gate on real point-in-time data: human promotion, monitored
    signals, paper validation. Real-money execution remains out of scope.
