# M10A — Part A report (gate G1: architect review)

**Status: Part A complete. Waiting for gate G1.**

What exists:
- one local commit, `0bdcd9f`, on `quanonic-m10a-research-framework`;
- it follows the carried M09 rows `babd5b4`, which sit on `origin/main` `f7fae48`.

What does not:
- nothing is pushed, merged, dispatched or deployed;
- no vendor (SEC or Alpaca) request was made in Part A;
- no protected path was opened.

Every result here comes from synthetic fixtures (FIXTURE) and is **not evidence of real-market value**. In the terms
of CLAUDE.md:

| Classification | What |
|---|---|
| **Implemented** | every module and script below |
| **Experimental / opt-in** | everything here is research code, run only by the owner |
| **Deployed** | nothing |
| **Not audited** | the whole change set; no independent review has run yet. The mission has none in Part A; a review is advisable before the push |

## 1. What Part A built

| Task | Result | Evidence |
|---|---|---|
| A1 research-store-v2 | 17 additive tables. The migration is idempotent and marks the M09 bars `bars-v1-unscoped`. The holdout seal `holdout-seal-m10-v1` is enforced in the v1 and v2 readers | TESTED |
| A2 security master v2 | Point-in-time listing intervals from SEC listing forms, with:<br>• the start cluster, corroborated delistings and exchange moves;<br>• class keys;<br>• link confidence, in the order sec-tagged > vendor-asof > name-match > unresolved;<br>• the modes strict and static-reference. | TESTED, FIXTURE; Q-M10A-3, Q-M10A-5 |
| A3 bars, actions, returns v2 | As-of daily bars per security, validated with `bar-validation-v1`; actions v2 covering all 16 vendor types; `return-convention-v1` and `delisting-return-v1` | TESTED, FIXTURE |
| A4 universe-v2 | Membership at T uses only data knowable at T−1. Members and per-reason counts are stored per session (O-M09-17). It includes the §1.2 liquidity filter | TESTED, FIXTURE |
| A5 events | The five M10 types and the subtype rules (5.02, 1.01, 2.01; fields only, never text). The decision clock and the entry variants A, B and C. Confounding items are flagged | TESTED, FIXTURE |
| A6 event-study-v2 | Covers:<br>• CAAR against SPY;<br>• returns net of costs (`event-net-cost-v1`) and under 2× slippage;<br>• per-year same-sign shares;<br>• Holm;<br>• the volatility walk-forward against the naive baseline. | TESTED, FIXTURE |
| A7 backtest-v2 | A portfolio engine with:<br>• IBKR Tiered costs, read 2026-12-13;<br>• slippage 0.1% and the 2× stress;<br>• the liquidity and participation caps;<br>• capital rules (USD 10,000, 4 positions, 25% cap, 1% risk sized by volatility);<br>• the loss limits (2% a day, 5% a week, 15% a month, a −30% full stop), every trigger logged;<br>• the wide volatility stop and the safety exits;<br>• the benchmarks: zero, SPY buy-and-hold and the random-entry placebo (1,000 draws, matched per month). | TESTED, FIXTURE |
| A8 pre-registration and seal | `M10B_STAGE_B_PREREG.md` (DRAFT; no data seen; its hash is recorded only when M10B starts). `prereg.check_run` covers the sample, development and holdout run kinds. The one-time unseal tool. The stage gate applies E11 and the E12 kill rule | TESTED |
| A9 backfill v2 | Six sources with plan, resume, checkpoints and the cumulative E14 sample caps. A v2 end after 2026-11-30 is refused. The runbook covers battery sessions | TESTED, FIXTURE |
| A10 research-data-quality-v2 | Counts and rates only:<br>• survivorship by delisting year;<br>• link confidence and unresolved links;<br>• bar mismatches;<br>• missing delisting returns with their reasons;<br>• subtype coverage;<br>• development events by type, year and variant;<br>• the holdout as one count. | TESTED, FIXTURE |
| A11 "Research (local)" | A counts-only JSON section, rendered by the local owner view without opening the store. The public dashboard never reads it | TESTED |

## 2. Tests that ran here

| Run | Command | Result |
|---|---|---|
| CI parity on the merged tree (§2.7) | `PYTHONPATH=src python -m unittest discover -s tests -t . -v`, fresh Python 3.12.10 venv from `requirements.txt` + `constraints.txt`, data-free copy of `merge-tree(origin/main f7fae48, add243d)` | **Run 1** (base `f7fae48`): 7,602 tests, FAILED (failures=1, skipped=155). **Run 2** (re-verification after `origin/main` moved to `12c2f79`): the same. The only non-ok in both is the known Windows capture-lock test; 126/126 M10A tests `ok` (TESTED; `evidence/A12_CI_PARITY.md`) |
| Registry-collision check | as in `tests.yml` | exit 0 in both runs (TESTED) |
| Targeted, hermetic, on the working tree | `tests/research_store` (discover) | 233 OK |
| Targeted, hermetic, on the working tree | the M10A, M09, M08 (owner view, Part B) guards, `test_table_owners` and the three §52 leakage guards | 215 OK |

New tests: **126** in 12 modules (`CHANGE_MANIFEST.md` §4). Baseline before M10A: 7,476 tests, the same single
non-ok (`evidence/A0_BASELINE_CI_PARITY.md`).

## 3. Guards (none weakened)

- **M09 research-store guard:** extended. It now covers four new owner-run scripts, each with its reason, and five new
  workflow needles.
- **New `test_m10a_research_guards`:**
  - the public dashboard and every workflow never name the section or the store;
  - the owner view still meets P7 and never names the store;
  - a section file that is not plain counts is withheld;
  - only the unseal script unseals and only the engine script records the hash;
  - every v2 price path calls `guard_range`;
  - only the reader and the writer open a research database;
  - the v2 engines never read v1 bars.
- **`table_owners`:** the 17 tables have one writer.
- **Unchanged:** the P7 owner-view criterion, `public-view-v1`, the §52 leakage guards and the `db-publication-v2`
  rules.
- **No workflow file changed.**

## 4. The security-master cost design and the request estimate

The master is built from public SEC files (8 requests a second, declared User-Agent), in three steps
(`SECURITY_MASTER_V2_DESIGN.md` §6; estimates, NOT VERIFIED until the Part B sample measures them):

| Step | Requests | Time at 8/s |
|---|---:|---:|
| L1 quarter indexes 1996Q1–2026Q4 | 124 | < 1 min + download |
| L2 submissions of the CIKs with a listing event | ≈18,000–26,000 | 0.6–0.9 h |
| L3 cover pages (`dei` exchange and ticker) | ≈58,000 | ≈2.0 h |
| **Security master total** | **≈76,000–84,000** (below the 250,000 threshold) | **≈2.6–2.9 h** |

The build itself makes no request.

**The other v2 steps** (`--plan`):

| Step | Requests | Time |
|---|---:|---:|
| bars v2 | ≈12,000 | ≈1 h 20 min |
| actions v2 | ≈528 | ≈3 min |
| subtype documents | ≈165,000 | ≈5 h 43 min |
| universe-v2 | 0 | CPU, NOT VERIFIED |

**Totals for all v2 steps:** about **257,650 requests**, **≈9 h 54 min**, which is **2 battery sessions** of 6.5 h. The
SEC 8-K step, if not already done with the M09 code, adds ≈764,500 requests (≥26.5 h, about 5 sessions).

## 5. Owner questions (new; `OWNER_QUESTIONS.md`, each with a recommendation)

Q-M10A-1 to Q-M10A-14. Three need an answer before a later step:
- **Q-M10A-3:** verify the CERT\*, Form 25 and R1 evidence on the Part B sample, before the full listing run.
- **Q-M10A-5:** the universe mode before 2019. Decide after the sample.
- **Q-M10A-11:** how a direction hypothesis picks its direction. Decide before the M10B pre-registration is recorded.

## 6. What comes next (not started)

1. **Gate G1:** architect review of this report and of commit `0bdcd9f`.
2. **Part B**, only after the exact Part B resume phrase. It covers:
   - the E14 sample calls only (SEC ≤ 1,000 and Alpaca ≤ 500 requests, cumulative);
   - the engines on the sample store only, on development dates only, every output labelled `SAMPLE: NOT EVIDENCE`.
3. **After the merge:**
   - the owner runs the **full backfill** in daytime battery sessions (`RUNBOOK_RESEARCH_BACKFILL.md`);
   - then the USB backup.
   M10A does not run it.
4. **M10B** runs the pre-registered Stage B study on the full store. That is a later mission, and the holdout stays
   sealed until its single unseal.
