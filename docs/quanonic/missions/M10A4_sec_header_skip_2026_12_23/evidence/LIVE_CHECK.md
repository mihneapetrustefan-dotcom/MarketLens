# M10A4 step 5: live check

Evidence tag: VERIFIED (live SEC EDGAR, 2026-12-23, code `717c2e3`). SEC only, into the new sample store
`_research_store\sample\m10a4_live.db`. The main store was not opened. Market-wide, 2016Q1 (18,235 accessions),
`--sec-concurrency 4`.

**No 5xx occurred, so `sec-header-skip-v1` was not exercised live.** Its evidence is the offline tests only.

| Run | Cap | Requests | HTTP 2xx | 5xx | 403 / 429 | Seconds | Requests/s | Skipped / recovered / missing | End |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `live_1` | 1,000 | 1,000 | 1,000 | 0 | 0 / 0 | 130.8 | 7.6 | 0 / 0 / 0 | exit 4, request cap reached |
| `live_2` (`--resume`) | 500 | 500 | 500 | 0 | 0 / 0 | 69.2 | 7.2 | 0 / 0 / 0 | exit 4, request cap reached |
| **Total** | **1,500** | **1,500** | **1,500** | **0** | **0 / 0** | | | | |

What it shows:

- The changed step runs against real EDGAR at the same rate as in M10A3 (7.63 requests/s there).
- The resume asked for none of the 998 filings already stored: 1,497 filings stored in total, each with its items.
- The new counts and checkpoints are written as designed.

What it does not show: a skip, a retry round, the outage check, or the amendments phase. A market-wide quarter has about
18,000 filings, so its originals phase does not end within 1,500 requests.

Logs and the request ledger stay outside the repository (`_m10a4_helpers\`). No e-mail-shaped text in the logs.
