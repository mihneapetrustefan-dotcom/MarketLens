# M10A3 WP2/WP4 (f): `--sec-concurrency 1` reproduces the pre-mission serial path

Evidence tag: **TESTED** (ran here, 2026-12-20, on the final Part A code). Synthetic data only (FIXTURE).

## Method

The same 14 scenarios were replayed through two code trees and every observable output was compared:

* **pre-mission:** `git archive origin/main` (`0a9bc7e`) of `src/research_store`, `src/marketdata`, `src/safety`,
  `scripts/research_backfill.py` and the test helpers, extracted to a scratch folder (other `src` packages resolve
  from the working tree, where `git diff origin/main` over them is empty); the replay confirmed that `sec_edgar`,
  `subtypes`, `cover_v2` and `sec_listing` were loaded from the pre-mission tree, which has no `sec_parallel`;
* **N=1:** the working tree with all M10A3 changes, default `--sec-concurrency` (1).

Inputs: the synthetic worlds of `tests/research_store/m10a3_worlds.py` served by the tests' `FakeTransport` (no
network), the tests' fake contact, temporary stores. Compared per scenario: the exact request sequence (path, query,
header names), exit code, stderr, the JSON records (without run ids and timings), the step counts, the canonical rows
of every fact table (`store_digest`, `canonical-rows-v1`) and the checkpoint sequence.

Helper (outside the repository): `<user>\Documents\marketlens\_m10a3_helpers\n1_replay_m10a3.py`
(`run <tree> <out.json>`, then `compare <a.json> <b.json>`).

## Result: 14 of 14 identical (360 requests)

| Scenario | Requests | Exit code | Message | Fact rows | Identical |
|---|---:|---|---|---:|---|
| S1 `sec` 8-K, 2 quarters (co-registrant, same- and cross-quarter amendments, 404 header, form mismatch, 10-Q rows) | 35 | 0 | — | 78 | yes |
| S2 `sec`, 403 x3 on one header | 27 | 5 | `STOPPED: sec-edgar: 3 consecutive HTTP 403 refusals (resumable: run again with --resume)` | 54 | yes |
| S3 `sec`, 503 persists | 30 | 5 | `STOPPED: sec-edgar: HTTP 503 persisted after 5 back-offs (resumable: …)` | 54 | yes |
| S4 `sec`, 418 | 25 | 5 | `STOPPED: sec-edgar: unexpected HTTP status 418 (resumable: …)` | 54 | yes |
| S5 `sec`, network errors persist | 30 | 5 | `STOPPED: sec-edgar: network errors persisted (ConnectionError) (resumable: …)` | 54 | yes |
| S6 `sec`, one 429 with `Retry-After` | 36 | 0 | — | 78 | yes |
| S7 `sec`, `--max-requests 9`, then `--resume` | 36 | 4, then 0 | `STOPPED: request cap reached (resumable: …)` | 78 | yes |
| S8 cover v2, given targets (instance; instance 404, refused DTD instance, instance 503 past its one back-off → primary document; both missing; no primary document) | 26 | — | — | 40 | yes |
| S9 cover v2 from the store (submissions first for issuers without L2 rows) | 31 | — | — | 87 | yes |
| S10 L2 submissions | 6 | — | — | 24 | yes |
| S11 subtype documents (multi-item filings, 404, complete-submission text file) | 14 | — | — | 18 | yes |
| S12 subtype documents, some targets stored already | 11 | — | — | 18 | yes |
| S13 subtype documents, 5xx skips (`server-error-skip-v1`) | 29 | — | — | 14 | yes |
| S14 subtype documents, 5xx outage (3 documents in a row) | 24 | — | `ServerErrorStop: sec-edgar: 3 documents in a row failed with HTTP 503 (an outage?)` | 7 | yes |

A regression was caught on the way and fixed before any commit: in the first refactor a subtype document answering
404 (fetch result `None`) was taken for "not fetched ahead" and requested a second time. The test
`test_f_n1_cover_and_subtype_sequences_are_the_serial_ones` failed on it; the fetched value is now wrapped, and this
replay (S11, which contains a 404 document) confirms one request per filing, as before.
