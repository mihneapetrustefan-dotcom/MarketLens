# M10A2 Part B — live runs and budget (§8.1, §8.2)

**VERIFIED** 2026-12-16 from the stores' own run records (`rs_ingestion_runs`, read through the readers) and the
helper logs; counts only. Store: the new sample store `m10a2_sample` under `_research_store\sample\` (never the main
store); the before tables ran on a byte copy of it (`m10a2_sample_before.db`). The M09 and M10A sample stores were
not opened. Vendors: SEC EDGAR and Alpaca (paper keys, data endpoints) only; the contact header and keys were loaded
by the code at run time from the secrets folder and never printed. One SEC-calling process and one store writer at a
time throughout.

| Step | Source / helper | Store | SEC requests | Alpaca requests | Outcome |
|---|---|---|---:|---:|---|
| B1.1 | `sec-listing-forms --steps index,submissions` | sample | 150 | | finished; 34 CIKs, 817 index rows, 400 listing events, 1,346 submission rows |
| B1.2 | M09 `sec` 8-K items (`--from 2016-01-01`), 46 runs incl. one per quarter and two retry passes | sample | 3,772 | | all 40 quarters `done`; 13 runs stopped on persistent HTTP 502/504 after 5 back-offs and were resumed; 3,641 filings, 7,385 items, 1,079 earnings events; no 403/429 |
| B1.3 | `alpaca-actions-v2 --from 2016-01-01 --to 2025-11-30` | sample | | 399 | finished; 119 months, 334,045 actions |
| B1.4 | `sec-cover-v2` | sample | 240 | | finished; 238 targets, 236 XBRL instances, 1 inline primary, 2 × 404 (fallback), 1 no cover, 1 refused (DTD/entity guard) |
| B2.1 | `security-master-v3-build`, `bar-validation-v2`, `universe-v3-build` (both families) | sample | | | no request |
| B2.1 | `alpaca-bars-v3` (strict, static-reference) | sample | | 64 | finished; 33 + 31 series (2 shared) |
| B2.1 | `sec-subtype-docs --from 2019-07-01` (`subtype-scope-v3`, strict) | sample | 433 | | finished; 447 targets, 367 classified, 80 unclassified |
| B2.3 | M09 `alpaca-assets`, `sec-symbology` | before copy | 32 | 1 | finished |
| B2.3 | helper: `dei-cover-v1` | before copy | 262 | | finished; 259 filings |
| B2.3 | helper: `bars-v2-asof` (three capped runs) | before copy | | 553 | 10 series refused by the vendor (HTTP 4xx); see `B_BEFORE_AFTER.md` |
| G1-9 | helper: 10-Q/10-K counts from 27 quarterly indexes | none | 27 | | all 2xx; nothing stored |
| WP8 | helper: Form 25 / 25-NSE / 8-A12B counts from 40 quarterly indexes | none | 40 | | all 2xx; nothing stored |
| **Total** | | | **4,956 of 15,000** | **1,017 of 3,000** | no cap reached; no other vendor |

The M10A E14 cumulative caps on a sample store (SEC 1,000, Alpaca 500 for the v2 steps) were respected by the CLI on
the sample store; the helper runs on the copy had their own per-run caps. Engine runs (sample event study and
backtests, `SAMPLE: NOT EVIDENCE`) and the reports made no request.

Two defects of the live run were fixed with tests before the steps were repeated (see `CHECKPOINT.md`, B2.1):
`subtype-scope-v3` refused a built strict session without candidates, and the v3 CLI counted a scope record's
targets in the run totals.

## After the independent review (2026-12-16, §8.5)

The sample derivations were rebuilt under the review fixes (`class-key-v3`, `rule-b-chronological-v1`,
`action-subject-v1`, `exit-rules-v3`, development-only reads), one process at a time; the superseded builds
(`sm3-*-20261216T1348*`) stay in the store and are refused (VERIFIED: `require_current_build`).

| Step | Result | Requests |
|---|---|---:|
| `security-master-v3-build` strict / static-reference | builds `sm3-strict-20261216T212417Z` / `sm3-static-reference-20261216T212420Z`: 31 segments each (21 open, 8 closed by rule (b), 2 `closure_unconfirmed_sealed`), as before; the only segment change is JCP's key (`common-of` -> `common`); 10 segments carry a `coverage_gap` note (was 2, see `B_G1_6_G1_9.md`) | 0 |
| `alpaca-bars-v3` strict / static-reference | 1 new series each (JCP's re-keyed segment; 245 and 1,101 rows), 32 skipped as done; 0 other-symbol rows, 0 outside the window | Alpaca 2 |
| `bar-validation-v2` both families | 31 securities, 28 pass, 3 fail (as before) | 0 |
| `universe-v3-build` | strict 1,614 sessions, 38,522 member-days; static-reference 2,492 sessions, 63,200 member-days (both as before) | 0 |
| `sec-subtype-docs` (strict, 2019-07-01..2025-11-30) | 447 targets, all already stored | SEC 0 |
| reports, event study, backtest, gate | made no request (`SAMPLE: NOT EVIDENCE`, local only) | 0 |

**Budget, Part B final:** SEC 4,956 of 15,000; Alpaca 1,019 of 3,000 (§8.2 caps never reached).
