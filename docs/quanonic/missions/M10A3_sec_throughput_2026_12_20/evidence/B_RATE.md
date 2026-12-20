# M10A3 Part B (B2): the live rate on real EDGAR, N = 1 and N = 4

Evidence tag: rates **VERIFIED** (measured here, 2026-12-20, 15:09–15:28 UTC, from the runs' own records in
`rs_ingestion_runs`, read through the store's reader, cross-checked with the harness clock); projections **ESTIMATE**.
Counts, rates and durations only.

**Result.** Market-wide 8-K headers: **N = 1 about 3.1 requests/s, N = 4 7.63 requests/s (2.5×)**, no 403, no 429,
no 5xx at N = 4. The G1 stop rule (addendum 3) is **not met** by any condition → **recommended N = 4** (the owner
confirms it in the push approval).

## Runs (store `m10a3_rate.db`, new, under `_research_store\sample\`; `--source sec --from 2023-01-01 --to 2023-03-31`, no sample: every 8-K of 2023Q1)

| Run | N | Cap | Outcome (exit) | Requests | HTTP | Duration (run record) | Harness wall | Rows written |
|---|---:|---:|---|---:|---|---:|---:|---:|
| B2.1 | 1 | 600 | stopped (5): `sec-edgar: HTTP 502 persisted after 5 back-offs` | 598 | 592 × 2xx, 6 × 5xx | 257 s | 260 s | 604 |
| B2.2 | 4 | 1,000 | stopped (5): the same message, at once | 22 | 16 × 2xx, 6 × 5xx | 69 s | 70 s | 0 |
| (the owner-card wait: 600 s, then resume) | | | | | | | | |
| B2.2b | 4 | 1,000 | cap reached (4) | 1,000 | 1,000 × 2xx | 131 s | 132 s | 1,013 |
| B2.3 | 3 | — | not run: no 429 at N = 4 | 0 | | | | |

Rows exceed requests because a header names every co-registrant of a filing (one request, one row per filer CIK).
The 5xx: one filing header (the first not yet stored, in index order) answered HTTP 502 six times in B2.1 (the request
and its 5 back-offs of 2, 4, 8, 16 and 32 s), ending the run with the outage stop; B2.2 resumed at the same header and
stopped the same way (its other 15 responses were look-ahead fetches discarded by the stop, plus the quarter index).
After the 600 s wait of the owner card's 5xx procedure the header answered 200 and B2.2b ran to its cap. Same message
and exit code at N = 1 and N = 4 (prompt §4.2 "errors at least as strict").

## Rates

| Measure | N = 1 (B2.1) | N = 4 (B2.2b) |
|---|---:|---:|
| Whole run: `requests_used` ÷ (end − start) | 598 ÷ 257 s = **2.33/s** (includes the 62 s of back-off at the end) | 1,000 ÷ 131 s = **7.63/s** |
| Without the back-off tail: the 592 requests up to the failing header ÷ the 191 s from the start to the last row written | **3.10/s** | — (no back-off) |
| Rows span (first to last row written) | 604 rows in 188 s | 1,013 rows in 127 s |
| Mean time per request | ≈ 0.32 s (latency-bound) | ≈ 0.13 s (the 8/s cap binds) |

Speed-up for market-wide 8-K headers: 7.63 ÷ 3.10 = **2.5×**. N = 4 reached 95 % of the cap including the quarter index
at the start (about 3 s).

The serial rate depends on the documents: the sample's large issuers (B1.1, 2019–2021) were served at 7.01/s with
N = 1 and 7.17/s with N = 4 (each quarter starts with its index alone), so there N = 4 adds little; market-wide 2023
headers (B2) take about 0.32 s each, close to the 2.8/s REPORTED for the main store, and there N = 4 is 2.5× faster.
The main-store backfill is market-wide, so B2 is the rate that applies. Cover documents on the sample: 5.00/s at N = 1,
5.71/s at N = 4 (B1.4; parsing in the single writer thread bounds N = 4).

## The G1 stop rule (addendum 3)

| Condition | Measured | Met? |
|---|---|---|
| live rate at N = 4 below 5 requests/s | 7.63/s (B2.2b); 7.17/s and 6.79/s on the sample (B1.2r, B1.2) | no |
| any 403 | none in any Part B run (4,352 requests) | no |
| any 429 at N = 4 | none (2,079 requests at N = 4) | no |
| 5xx share at N = 4 clearly above the serial run's | rate store: N = 1 6/598 = 1.0 %; N = 4 6/1,022 = 0.59 %. All Part B runs: N = 1 6/2,273 = 0.26 %; N = 4 6/2,079 = 0.29 %. Both sets of 6 are the same header's attempts | no |

No condition is met → **recommend N = 4** in the pre-push summary.

## Projected time for the remaining main-store steps (ESTIMATE, at the measured rates; 6.5-hour sessions)

| Step | Requests | N = 1 | N = 4 | Basis |
|---|---:|---|---|---|
| `sec` 8-K | ≈ 764,544 | 68 h 30 min ≈ 10.5 sessions | **27 h 50 min ≈ 4.3 sessions** | B2: 3.10/s and 7.63/s |
| `sec-cover-v2` | ≈ 67,800 | 3 h 46 min (at 5.00/s) to 7 h 55 min (at the 2.38/s REPORTED in M10A2) | 3 h 18 min (5.71/s) | B1.4 on the sample (writer-bound at N = 4) |
| `sec-subtype-docs` | ≈ 53,300 | 2 h 58 min (5.00/s) to 4 h 47 min (3.10/s) | 1 h 56 min (7.63/s) to 2 h 36 min (5.71/s) | not measured live: between the cover and 8-K rates |
| **Total** | **≈ 885,644** | **≈ 75–81 h ≈ 11.6–12.5 sessions** | **≈ 33–34 h ≈ 5.1–5.2 sessions** | |

Not included: the CPU-only steps, restarts, outage stops and waits (one 502 stop cost 62 s of back-off plus a 600 s
wait here), and the time of day (latency varies). One SEC-calling process at a time stays essential: the cap is per
process.

## Budget

| Item | Requests |
|---|---:|
| B1 (equality and interrupt: 8-K, listing prerequisites, covers) | 2,732 |
| B2 (rate) | 1,620 |
| **Total SEC** | **4,352 of 5,000** (no cap reached except the per-run caps set on purpose; no Alpaca, no other vendor) |

Per-run ledger outside the repository (`<user>\Documents\marketlens\_m10a3_helpers\partB\budget_m10a3.json`); every
run's log was checked for e-mail-shaped text: 0 found in all 11 runs.
