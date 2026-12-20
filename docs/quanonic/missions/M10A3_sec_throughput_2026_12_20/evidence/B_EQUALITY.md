# M10A3 Part B (B1): equality on real EDGAR data, serial vs `sec-fetch-parallel-v1`

Evidence tag: **VERIFIED** on a live sample, 2026-12-20 (14:53–15:09 UTC), read through the stores' own reader
(`canonical-rows-v1`, `src/research_store/store_digest.py`). Counts and digests only.

**Result: PASS.** All 27 fact tables are identical between the two stores; all 167 checkpoint scopes end `done` in
both. Scope (independent review, `independent_review.md`): 21 of the 27 tables are empty in both stores, and the two
listing tables (`rs_sec_filing_index`, `rs_listing_events`) were written with N = 1 in both stores (the step refuses
N > 1), so their equality is a serial-vs-serial check. The live evidence for `sec-fetch-parallel-v1` itself is the
three 8-K tables (`rs_filings_8k`, `rs_filing_items`, `rs_earnings_events`) and `rs_sec_cover_facts_v2`; the cover
step's submissions-first made 0 live requests here (the listing step had fetched every submission already).

## Stores and runs

Stores: two new sample stores under `<user>\Documents\marketlens\_research_store\sample\`, created by these runs:
`m10a3_serial.db` (every SEC step with N = 1) and `m10a3_parallel.db` (the 8-K and cover steps with N = 4). Sample: the
34 CIKs of the M10A2 sample list (`SYMBOL:CIK` entries, read-only; no ticker lookup was needed). One SEC-calling process
at a time; each run capped with `--max-requests`. Run records from `rs_ingestion_runs` (durations: end − start, whole
seconds).

| Run | Store | Step | N | Cap | Outcome (exit) | Requests | HTTP | Duration |
|---|---|---|---:|---:|---|---:|---|---:|
| B1.1 | serial | `sec` 8-K, `--from 2019-07-01 --to 2021-06-30` | 1 | 900 | finished (0) | 813 | 813 × 2xx | 116 s |
| B1.2 | parallel | the same | 4 | 900 | stopped by a simulated Ctrl+C at 40 s (130) | 265 | 265 × 2xx | 39 s |
| B1.2r | parallel | the same, `--resume` | 4 | 900 | finished (0) | 552 | 552 × 2xx | 77 s |
| B1.3s | serial | `sec-listing-forms --steps index,submissions` | 1 | 200 | cap reached (4) | 200 | 200 × 2xx | 205 s |
| B1.3s2 | serial | the same, `--resume` | 1 | 200 | finished (0) | 147 | 147 × 2xx | 28 s |
| B1.3p | parallel | the same (one run) | 1 | 300 | finished (0) | 275 | 275 × 2xx | 216 s |
| B1.4s | serial | `sec-cover-v2` | 1 | 300 | finished (0) | 240 | 238 × 2xx, 2 × 404 | 48 s |
| B1.4p | parallel | `sec-cover-v2` | 4 | 300 | finished (0) | 240 | 238 × 2xx, 2 × 404 | 42 s |

The 8-K window cost 813 requests serially (8 quarterly indexes and 805 headers) and 817 in parallel (265 + 552): the 4
extra are the third quarter's index fetched again on `--resume` and 3 header fetches the stop discarded (the bound is
4·N = 16). `sec-listing-forms` (the cover prerequisite; serial in both stores, the step refuses N > 1) fetched all 124
quarterly indexes since 1996 plus the submissions: 275 requests in one run; in the serial store the 200 cap stopped it
during the submissions of a large filer, and the resume fetched the remaining submissions again from the last finished
CIK (347 in all). The cover step had the same 238 targets both ways: 236 XBRL instances, 1 inline primary document, 2
instances answering 404 (fallback), 1 refused by the DTD/entity guard, 1 without cover tags, 1,426 class rows, 180
unaligned rows: the same counts in both final lines.

## Canonical rows per table (serial = parallel)

Compared: every `rs_` table with a `fact_hash` column, each row as sorted-key JSON without `id`, `run_id` and
`fetched_at`, the rows sorted; SHA-256 of the lines. The digest is the same in both stores, so it is shown once.

| Table | Rows (serial) | Rows (parallel) | SHA-256 (both) | Result |
|---|---:|---:|---|---|
| `rs_filings_8k` | 805 | 805 | `cd1af702fafd42822c7f6a7911fdea84295aad25bfa4ab4a545e8d0fc23c97b7` | PASS |
| `rs_filing_items` | 1,668 | 1,668 | `8dc0ae86b895eaebeed350af0f638ce9d9ca8be424f2354eb494aeee3c531247` | PASS |
| `rs_earnings_events` | 216 | 216 | `33e51e97f8ea110d0bbc2be3dbaa9372100dc035b38b1f01c3c788f8c1000458` | PASS |
| `rs_sec_filing_index` | 4,783 | 4,783 | `e274016e871bc45332b3b5b2341d7cd3ca6df56e8409521177417a7e02f5b248` | PASS |
| `rs_listing_events` | 914 | 914 | `0b9b64de441b1b1571f27ab26b0d49bca28f0bbc85751c006d0b59b68ec91938` | PASS |
| `rs_sec_cover_facts_v2` | 1,732 | 1,732 | `75a3046fc8648a245ac9f90780a871ffc394026f5b16c1f66f85fb4559057ed8` | PASS |

The other 21 fact tables are empty in both stores (digest of the empty input), PASS: `rs_bar_validation_v2`,
`rs_bars_daily`, `rs_bars_daily_v2`, `rs_bars_daily_v3`, `rs_bars_minute`, `rs_corporate_actions`,
`rs_corporate_actions_v2`, `rs_filing_documents`, `rs_listing_attributes_v3`, `rs_news_headlines`,
`rs_sec_cover_facts`, `rs_securities`, `rs_security_master_v2`, `rs_security_master_v3`, `rs_symbol_history`,
`rs_ticker_intervals_v2`, `rs_universe_membership`, `rs_universe_v2_counts`, `rs_universe_v2_members`,
`rs_universe_v3_counts`, `rs_universe_v3_members`.

Checkpoints: 167 scopes in each store (8 quarters of the 8-K step, the listing index and submission scopes, the cover
scope); the latest state of every scope is `done` in both; 0 differences.

## What this shows and what it does not

* Shown (VERIFIED, live): for these 34 issuers, 8 quarters of the 8-K step and the cover step (its target fetches;
  not its submissions-first, which had nothing to fetch), N = 4 stored exactly the rows N = 1 stored, including after a stop and a resume (`B_INTERRUPT.md`); the final lines printed the same counts; no 403 or 429; the 8-K and cover runs saw no 5xx.
* Not shown: every quarter and every issuer (a sample-level equality does not prove the full backfill; the main-store
  run is the full test); `sec-subtype-docs` live (offline only, prompt §8.3 did not include it); behaviour under 5xx
  bursts at N = 4 on this sample (none happened here; offline test (d) covers it, and `B_RATE.md` has a live 502 stop).
