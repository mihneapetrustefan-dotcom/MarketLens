# M10A3 WP1: the serial SEC path (diagnosis)

Evidence tag: **VERIFIED by reading the code** at `origin/main` `0a9bc7e` (searches in `src/`, `scripts/`, `tests/` only).
Live behaviour of EDGAR (keep-alive, latency) is **NOT VERIFIED** here: Part B measures it.

## Where the SEC requests are made

| Step | Function (pre-mission) | Requests |
|---|---|---|
| `sec` (M09 8-K) | `sec_edgar.ingest_quarter` | one `master.idx` per quarter, then one SGML header per distinct 8-K/8-K/A accession not yet stored (originals first, then by filing date and accession) |
| `sec-cover-v2` | `backfill_v3.cover_v2` → `sec_listing.ingest_submissions` (targets without L2 rows), then `cover_v2.ingest_cover_facts_v2` | submissions JSON (+ extra pages) per issuer; per filing the XBRL instance (one 5xx back-off), else the inline primary document |
| `sec-subtype-docs` | `backfill_v3.subtype_documents_v3` → `subtypes.ingest_subtype_documents` | one document per filing (the primary document, else the complete submission text file) |
| `sec-listing-forms` | `backfill_v2.listing_forms` (finished on the main store; not re-run) | quarter indexes, submissions, R1 pages |

All of them go through one `SecEdgarClient` per run: `client._get` → `http.VendorHttp.get` → `RequestsTransport.get`.

## The questions of the prompt

| Question | Finding |
|---|---|
| Connection reuse | **Present.** `RequestsTransport` holds ONE `requests.Session` for the client's life; urllib3's pool keeps the connection alive between requests (HTTP/1.1 keep-alive). Nothing to add in WP2; the parallel path gives each worker thread its own Session (`ThreadLocalTransport`), since a Session is not thread-safe. |
| TLS per request | No: a TLS handshake happens only when the pool opens a new connection (first request, or after the server closes it). How often EDGAR closes connections is NOT VERIFIED (Part B can count new connections in the urllib3 debug log, without logging URLs). |
| Rate limiter | `rate_limit.sec_limiter()`: one process-global `RateLimiter(8, 1.0)`, a sliding-window log (a start is granted when fewer than 8 starts happened in the last 1.0 s). Charged per request, retries included. A per-process limit. |
| Back-off and retry | `VendorHttp.get`: budget charge → limiter → request. 403: count (3 consecutive → `VendorStop`), else back off; 429 and 5xx: back off 2, 4, 8, 16, 32 s (`Retry-After` up to 300 s); after the allowed 5xx back-offs `ServerErrorStop` (a step may skip the document: `server-error-skip-v1`, 3 documents in a row stop with "N documents in a row failed with HTTP S (an outage?)"); other statuses: "unexpected HTTP status S"; network errors (`TransportError`, class name only): back off, then "network errors persisted (X)". |
| Where parsing happens | In the main thread, right after each response (`parse_header`, `parse_cover_instance_v2`/inline, `classify`). |
| Where writing happens | In the main thread, one `ResearchStoreWriter` connection (`journal_mode=DELETE`), facts committed only at checkpoints and at the end of the run. |
| How checkpoints advance | 8-K: `in-progress` at the start of a quarter, every 200 written accessions, `done` at the end (`stopped` on an exception). Cover v2 and subtypes: every 200 filings, `done` at the end. Submissions: one `done` per CIK. A resumed run skips stored units (`has_filing`, `has_cover_facts_v2`, `has_filing_document`, done CIKs). |

## Why the serial path is slow

One request at a time, each waiting for its response: at ~0.35 s per request (latency plus parsing and writing) the
rate is ~2.8/s (REPORTED: 50,891 requests in about 5 hours for `sec-listing-forms` on the main store) and the limiter
never waits. The cap (8/s) can only be reached with several requests in flight.

## A pre-existing defect found (fixed in WP2)

Ctrl+C (or any `BaseException`) between the writes of one unit left the first writes in the open transaction, and the
run's end (`end_run`/`close`) committed them: an `rs_filings_8k` row without its items, or a cover filing without all
its class rows. A resume treats the unit as done and never completes it. Fixed with `ResearchStoreWriter.unit()` (a
savepoint), used by both modes; recorded in the technical debt register (2026-12-20).

Also noted (not changed): `ingest_quarter` declares `header_unparseable` but never increments it (a malformed header
raises and stops the run, exit 1: fail closed); the serial path's Ctrl+C can wait for the request in progress up to
its 60 s timeout.
