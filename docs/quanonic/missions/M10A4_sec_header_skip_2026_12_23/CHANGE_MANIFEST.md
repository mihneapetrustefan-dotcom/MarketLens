# M10A4: change manifest

This mission changes when a filing header is asked for, never what is stored.

## Version ids

| Id | Status | Meaning |
|---|---|---|
| `sec-header-skip-v1` | NEW | the 8-K step skips a header that keeps answering 5xx, lists it and asks again; the quarter stays open while a filing is missing |
| `server-error-skip-v1` | UNCHANGED | still the rule of `sec-cover`, `sec-cover-v2` and `sec-subtype-docs` |
| `sec-fetch-parallel-v1` | UNCHANGED id | the transport gains an opt-in back-off of one worker (`local_5xx`), used only by the 8-K headers; every other call behaves as before |
| fact versions and schemas | UNCHANGED | same stored rows as a run without errors (tests) |

No old → new version mapping: no stored output changes meaning.

## Files

| Path | Change | Reason |
|---|---|---|
| `src/research_store/sec_edgar.py` | MODIFIED | `ingest_quarter` works in two phases with retry rounds (`_QuarterIngest`); the per-company write order; the outage check; the 15-minute limit; the new counts and the missing list; `QuarterRefused`; `SecEdgarClient.wait` |
| `src/research_store/http.py` | MODIFIED | `get(local_5xx=True)`: a last `Retry-After` is waited out before giving up, and the URL's 403s are carried to its next call. Without the option nothing changes |
| `src/research_store/sec_parallel.py` | MODIFIED | the same option; `FetchGate.wait_locally`; `HEADER_LOOKAHEAD_PER_WORKER` = 16; a single `call` goes before the queued units; the drain after a stop runs once |
| `scripts/research_backfill.py` | MODIFIED | `QuarterRefused` becomes a refusal (exit 2); the three header counts of a stopped quarter reach the final line |
| `tests/research_store/test_m10a4_header_skip.py` | NEW | the §6.4 tests |
| `tests/research_store/test_m10a3_sec_parallel.py` | MODIFIED (one assertion) | two 503s of one header are now back-offs of one worker, not global pauses |
| `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md` | MODIFIED | section 8; the look-ahead and the back-off exception in sections 3 and 6 |
| `docs/quanonic/missions/M10A2_listing_evidence_2026_12_15/RUNBOOK_RESEARCH_BACKFILL_V3.md` | MODIFIED (one paragraph in section 5) | what the owner sees when a filing keeps answering 5xx |
| `docs/TECHNICAL_DEBT_REGISTER.md` | APPENDED | the 2026-12-23 M10A4 entry |
| this folder | NEW | mission records and evidence |

No schema, table, fact version or workflow change. Nothing under `.github/`.
