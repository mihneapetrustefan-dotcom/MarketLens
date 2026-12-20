# M10A3: change manifest

Every change of this mission, with its reason. The fact versions stay the same (§2.4, §4.2): this mission changes how SEC responses are fetched, never what is stored.

## Version ids

| Id | Status | Meaning |
|---|---|---|
| `sec-fetch-parallel-v1` | NEW (Part A) | the SEC transport: bounded concurrency (`--sec-concurrency N`, 1–6) under one global rate cap (≤ 8 request starts in any rolling second, ≤ 6 in flight); single store writer; global 429/back-off pauses; global error state |
| fact versions (`MAP_VERSION` of the 8-K items, `dei-cover-v2`, `cover-selection-v2`, `subtype-scope-v3`, the subtype document rule version, `research-store-v2`/`-v3` schemas) | UNCHANGED | same stored content, proven by the equality tests (WP4) |

No old → new version mapping: no stored output changes meaning.

## Files

### Part A (WP2–WP5)

| Path | Change | Reason |
|---|---|---|
| `src/research_store/sec_parallel.py` | NEW | `sec-fetch-parallel-v1`: `FetchGate` (in-flight bound, smooth schedule, exact 8-per-second window, the process-global limiter, global pauses, abort), `ParallelVendorHttp` (the `VendorHttp` rules and messages for several threads; global 403 count; any stop aborts), `ParallelFetcher` (workers fetch ahead; results handed to the single writer in input order; `call()` for single requests), `SerialFetcher` (N=1: inline, unchanged order), `ThreadLocalTransport`, `check_concurrency`, `describe` |
| `src/research_store/sec_edgar.py` | MODIFIED | `SecEdgarClient(concurrency=1)`: N=1 builds the unchanged `VendorHttp`; N>1 the gate, `ParallelVendorHttp` and the pool; `close()`. `ingest_quarter`: `master.idx` through `fetcher.call`, headers through `fetcher.ordered` in the serial order, each accession written inside `writer.unit()` |
| `src/research_store/cover_v2.py` | MODIFIED | `fetch_cover_v2` (the instance, then the primary document: requests and parsing, no store access); `ingest_cover_facts_v2` consumes it in the serial order, same counts and 5xx rule, each filing inside `writer.unit()` |
| `src/research_store/subtypes.py` | MODIFIED | `fetch_subtype_document` (pure); `ingest_subtype_documents` mirrors the one-filing cache when dispatching; fetched values wrapped so a 404 is never fetched twice |
| `src/research_store/sec_listing.py` | MODIFIED | `fetch_submissions` (main JSON + extra pages, pure) and `_write_submissions` (the same writes and per-CIK checkpoint); `ingest_submissions` uses the fetcher (serves `sec-cover-v2`'s submissions-first; `sec-listing-forms` stays serial) |
| `src/research_store/writer.py` | MODIFIED | `ResearchStoreWriter.unit()`: a savepoint, so a unit is stored whole or not at all (fixes the pre-existing partial-unit edge, both modes) |
| `src/research_store/store_digest.py` | NEW | `canonical-rows-v1`: canonical rows and digests of every fact table and the checkpoint sequence, read through `ResearchStoreReader` (tests and Part B equality) |
| `scripts/research_backfill.py` | MODIFIED | `--sec-concurrency N` (default 1); range and source refusals (exit 2); the `--plan` transport line; N>1 only: `sec_transport`/`sec_concurrency` in the run parameters and `sec_concurrency` in the final line; clients closed at the end of a run |
| `tests/research_store/mock_edgar.py` | NEW | local mock EDGAR (loopback, latency, faults: status with `Retry-After`, reset, hang) and the real `RequestsTransport` per thread |
| `tests/research_store/m10a3_worlds.py` | NEW | synthetic EDGAR worlds for the 8-K, cover v2 and subtype steps (invented CIKs and documents; the M10A2 cover fixtures) |
| `tests/research_store/test_m10a3_sec_parallel.py` | NEW | WP4 tests (a)–(g); in `1e1d6e4` the Ctrl+C helper installs the default SIGINT handler for its scope (CI parity found the order dependence) |
| `tests/research_store/m10a3_mock_throughput.py` | NEW | the mock throughput ESTIMATE (not collected) |
| `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md` | NEW | the design note |
| `docs/quanonic/missions/M10A2_listing_evidence_2026_12_15/RUNBOOK_RESEARCH_BACKFILL_V3.md` | MODIFIED (additive) | pointer + section 5 (the option, its scope, the unchanged rules, expected sessions as a range) |
| `docs/quanonic/missions/M09_…/RUNBOOK_RESEARCH_BACKFILL.md`, `docs/quanonic/missions/M10A_…/RUNBOOK_RESEARCH_BACKFILL.md` | MODIFIED (one pointer line each) | point to the v3 runbook section 5 |
| `docs/TECHNICAL_DEBT_REGISTER.md` | APPENDED | the 2026-12-20 M10A3 Part A entry; in `1e1d6e4` the CI-parity finding (a capture test leaks its SIGINT handler) |
| this folder | NEW | mission records and evidence |

### Part B (G1 decisions, live evidence, independent review fixes)

| Path | Change | Reason |
|---|---|---|
| `src/research_store/sec_parallel.py` | MODIFIED | review R1: `FetchGate.abort(reason)` records the first stop before the abort is visible (`abort_reason`), and an aborted unit reports it; R2: each call also stops at its own third consecutive 403 (the serial message); R3: `ordered(…, lookahead_per_worker=k)` and `DOCUMENT_LOOKAHEAD_PER_WORKER = 2`; R9: any exception in the budget charge gives the in-flight slot back |
| `src/research_store/subtypes.py` | MODIFIED | review R3: the subtype step asks for the 2·N document look-ahead; R7: comment |
| `src/research_store/sec_edgar.py` | MODIFIED | review R5: a unit's counts join the step's counts only once the unit is written (the `stopped` checkpoint) |
| `src/research_store/cover_v2.py`, `src/research_store/sec_listing.py` | MODIFIED (comments only) | review R7: the defensive inline fetch is described correctly |
| `tests/research_store/test_m10a3_sec_parallel.py` | MODIFIED | `TestReviewFixes` (6 tests: R1, R2, R3 ×2, R5, R9); review R8: thread-leak checks compare thread objects |
| `tests/research_store/mock_edgar.py` | MODIFIED (docstring) | review R11 |
| `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md` | MODIFIED | status after Part B and G1; review R1, R2, R3, R5; R6 wording (§3, §6) |
| `docs/quanonic/missions/M10A2_listing_evidence_2026_12_15/RUNBOOK_RESEARCH_BACKFILL_V3.md` | MODIFIED (section 5) | G1 decision: the owner's three SEC commands with `--sec-concurrency 4` |
| `docs/TECHNICAL_DEBT_REGISTER.md` | APPENDED | the 2026-12-20 M10A3 Part B entry |
| this folder | NEW/MODIFIED | the G1 addendum (`MISSION_PROMPT.md`), `OWNER_QUESTIONS.md` (Q-M10A3-1 decided), `evidence/B_EQUALITY.md`, `B_INTERRUPT.md`, `B_RATE.md`, `independent_review.md`, `00_MISSION_REPORT.md`, `POSTFLIGHT_HASHES.md`, `evidence/B_PRE_PUSH_SUMMARY.md`, records |

No schema, table, fact version or workflow change. Nothing under `.github/`.
