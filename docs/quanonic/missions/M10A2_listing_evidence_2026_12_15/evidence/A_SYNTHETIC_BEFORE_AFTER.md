## Synthetic end-to-end run: M10A logic (before) and M10A2 logic (after)

FIXTURE: one synthetic store per logic, with the SAME raw facts (index, submissions, 8-K items, one corporate action) and the same fake SEC and vendor responses. Every issuer, ticker and price is invented. Strict family only (the primary family). Probe sessions: 2019-12-18, 2020-06-17, 2022-12-14, 2025-10-15.

### Per regression pattern

| Pattern (§8.3) | Before: dei-cover-v1 + security-master-v2 | After: dei-cover-v2 + security-master-v3 + bar-validation-v2 |
|---|---|---|
| JPM: notes and preferred interleaved; their Form 25/15/8-A are evidence only | 2 segment(s): primary 2016-03-01→2021-03-20 NYSE uncertain; primary 2021-05-20→2023-09-11 NYSE uncertain. Links: no link. R1 rows: 50, 20 with a symbol and no title | 1 segment(s): common:s1 …→open open; symbols JPMX. Exchange: NYSE. Validation: common:s1 pass |
| XOM: NYSE; R1 rows carry no class title; a notes 3.01 | 1 segment(s): primary 2019-06-20→2024-05-11 NYSE uncertain. Links: no link. R1 rows: 18, 18 with a symbol and no title | 1 segment(s): common:s1 …→open open; symbols XOMX. Exchange: NYSE. Validation: common:s1 pass |
| AAPL: Nasdaq; notes on NYSE (8-A12B + CERTNYS); a U+FFFD symbol | 1 segment(s): primary 2020-05-11→open NYSE common_stock. Links: AAPX 2020-02-20→open (sec-tagged) | 1 segment(s): common:s1 …→open open [symbol-invalid:non-ascii]; symbols AAPX. Exchange: NASDAQ. Validation: common:s1 pass |
| MSFT: Nasdaq; a notes CERTNYS | 1 segment(s): primary 2019-11-01→open NYSE common_stock. Links: MSFX 2019-11-05→open (sec-tagged) | 1 segment(s): common:s1 …→open open; symbols MSFX. Exchange: NASDAQ. Validation: common:s1 pass |
| META: FB->META rename; par wording changes; Class B (12(g)) never a member | 2 segment(s): class-a-common-stock …→open NASDAQ common_stock; class-a-common-stock-0-000006 …→open NASDAQ common_stock. Links: FBX 2021-02-20→2023-02-20 (sec-tagged), METX 2023-02-20→open (sec-tagged), FBX 2019-08-05→open (sec-tagged) | 1 segment(s): class-a-common:s1 …→open open; symbols FBX → METX. Exchange: NASDAQ. Validation: class-a-common:s1 pass |
| Sprint `S`: acquired 2020 (8-K 2.01, Form 25) | 1 segment(s): primary 2018-03-01→2020-04-02 NYSE common_stock. Links: S 2019-08-05→open (sec-tagged) | 1 segment(s): common:s1 …→2020-04-02 closed by item-201-301-no-cover (form25-plus-10) [form25-unconfirmed]; symbols S. Exchange: NYSE. Validation: common:s1 pass |
| SentinelOne `S`: listed 2021 (reuses Sprint's symbol) | 1 segment(s): primary 2021-06-28→open NYSE common_stock. Links: S 2021-09-05→open (sec-tagged) | 1 segment(s): class-a-common:s1 …→open open; symbols S. Exchange: NYSE. Validation: class-a-common:s1 pass |
| GOOGL/GOOG: two listed common classes, Nasdaq | 0 segment(s): none. Links: no link. R1 rows: 21, 7 with a symbol and no title | 2 segment(s): class-a-common:s1 …→open open; symbols GOOXL; class-c-common:s1 …→open open; symbols GOOX. Exchange: NASDAQ. Validation: class-a-common:s1 pass, class-c-common:s1 pass |
| BRK.A/BRK.B: two listed common classes, NYSE; notes; `BRK-B` spelling | 1 segment(s): primary 2019-03-11→open NYSE uncertain. Links: no link. R1 rows: 35, 14 with a symbol and no title | 2 segment(s): class-a-common:s1 …→open open; symbols BRKX.A; class-b-common:s1 …→open open; symbols BRKX.B. Exchange: NYSE. Validation: class-a-common:s1 pass, class-b-common:s1 pass |
| Delisted (JCP): 8-K 3.01, Form 25; the next cover shows `*` | 1 segment(s): primary …→2020-05-28 NYSE common_stock. Links: JCPX 2020-03-20→open (sec-tagged) | 1 segment(s): common-of:s1 …→2020-05-28 closed by absent-from-cover (form25-plus-10); symbols JCPX. Exchange: NYSE. Validation: common-of:s1 pass |
| Coverage gap: a 3.01 after the last fetched cover, an unfetched 10-Q in the 120 days | 1 segment(s): primary …→open NYSE common_stock. Links: GAPX 2019-08-05→open (sec-tagged) | 1 segment(s): common:s1 …→open open [coverage_gap:periodic-cover-not-fetched]; symbols GAPX. Exchange: NYSE. Validation: common:s1 pass |
| Sealed closure: acquired 2025-09 (Form 25, 8-K 2.01); the 120 days end after 2025-11-30 | 1 segment(s): primary …→open NASDAQ common_stock. Links: SLDX 2020-02-20→open (sec-tagged) | 1 segment(s): common:s1 …→open closure_unconfirmed_sealed [closure-window-past-cutoff]; symbols SLDX. Exchange: NASDAQ. Validation: common:s1 fail from 2025-10-27 (low-session-coverage) |

### Strict members on the probe sessions

| Issuer | 2019-12-18 before | 2019-12-18 after | 2020-06-17 before | 2020-06-17 after | 2022-12-14 before | 2022-12-14 after | 2025-10-15 before | 2025-10-15 after |
|---|---|---|---|---|---|---|---|---|
| SYN JPM-LIKE BANCORP | — | JPMX | — | JPMX | — | JPMX | — | JPMX |
| SYN XOM-LIKE OIL | — | XOMX | — | XOMX | — | XOMX | — | XOMX |
| SYN AAPL-LIKE DEVICES | — | AAPX | — | AAPX | AAPX | AAPX | AAPX | AAPX |
| SYN MSFT-LIKE SOFTWARE | — | MSFX | MSFX | MSFX | MSFX | MSFX | MSFX | MSFX |
| SYN META-LIKE PLATFORMS | — | FBX | — | FBX | — | FBX | METX | METX |
| SYN SPRINT-LIKE WIRELESS | S | S | — | — | — | — | — | — |
| SYN SENTINEL-LIKE SECURITY | — | — | — | — | S | S | S | S |
| SYN ALPHABET-LIKE | — | GOOX, GOOXL | — | GOOX, GOOXL | — | GOOX, GOOXL | — | GOOX, GOOXL |
| SYN BERKSHIRE-LIKE HOLDINGS | — | BRKX.A, BRKX.B | — | BRKX.A, BRKX.B | — | BRKX.A, BRKX.B | — | BRKX.A, BRKX.B |
| SYN JCP-LIKE STORES | — | JCPX | — | — | — | — | — | — |
| SYN GAP-LIKE INDUSTRIES | GAPX | GAPX | GAPX | GAPX | GAPX | GAPX | GAPX | GAPX |
| SYN SEALED-LIKE THERAPEUTICS | — | SLDX | — | SLDX | — | SLDX | — | — |
| **members** | 2 | 13 | 2 | 11 | 4 | 12 | 5 | 11 |

### Counts

| Measure | Before | After |
|---|---:|---:|
| Segments (12 issuers; 14 listed common classes) | 13 | 14 |
| Junk symbol links (`*`, U+FFFD) | 0 | 0 (symbol-validity-v1) |
| Cross-issuer bar series (a bar priced as another entity) | 0 | 0 |
| Vendor bar requests | 11 | 16 |
| bar-validation-v2 failures by first reason | n/a (v1 not enforced) | low-session-coverage 1 |

### universe-v3 counts by reason (after)

| Reason | 2019-12-18 | 2020-06-17 | 2022-12-14 | 2025-10-15 |
|---|---:|---:|---:|---:|
| member | 13 | 11 | 12 | 11 |
| no-prior-bar | 0 | 1 | 0 | 1 |
| not-listed | 0 | 1 | 2 | 2 |
