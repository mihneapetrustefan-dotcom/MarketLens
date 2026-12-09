# B0–B1: preflight and the live sample (2026-12-09)

Part B ran under the owner addendum of gate G1 (Part A accepted, commit `f462a73`). Every figure here comes from a run
on 2026-12-09 on the owner's laptop. The helper scripts and raw public SEC files stay outside the repository in
`$env:USERPROFILE\Documents\marketlens\_m09_helpers\partB\`. The sample store is
`$env:USERPROFILE\Documents\marketlens\_research_store\sample\research_sample.db`, written only through
`src/research_store/writer.py` and read only through `reader.py`. No headline, key, contact address or account
identifier appears in this file.

## B0: preflight (VERIFIED)

| Check | Result |
|---|---|
| Branch / HEAD | `quanonic-m09-data-expansion` / `f462a73` |
| Uncommitted work at start | exactly the Part A records (`CHECKPOINT.md`, `COMMIT_RECORD.md` C-30, untracked `PART_A_REPORT.md`) plus the owner's pre-existing untracked files; blob check against `f462a73`: no other change |
| `_secrets\alpaca.env` | exists, 112 B (metadata only; never opened) |
| `_secrets\sec_contact.env` | exists, 55 B (metadata only; never opened) |
| `_secrets\eodhd.env` | absent: EODHD not used (B2 below; no `APPROVE EODHD`) |
| `DB_ENCRYPTION_KEY` | not present, not needed for Part B |
| Protected files (size, mtime) | 15 entries, identical to the Part A postflight |
| `git fetch origin` | updated only `db-publication-ledger`. `origin/main` = `dd62954`: 1 bot commit after Part A's `8ba69b9` ("Pipeline run 2026-12-09 14:32 UTC", `docs/index.html` only). The branch is 2 ahead, 7 behind; no merge in B0 |

## The sample (B1.1)

32 SEC entries (symbol:CIK, CIK names checked against the submissions JSON) and 31 Alpaca symbols, chosen to exercise
every hard case:

| Group | Names |
|---|---|
| Active large and mid caps (15) | AAPL, MSFT, JPM, XOM, JNJ, PG, KO, WMT, HD, NVDA, CAT, ORLY, POOL, DECK, TXRH |
| Delisted, acquired (4) | CELG, TWX, XLNX, ATVI |
| Delisted, bankrupt (3) | SHLD (Sears Holdings), JCP, WIN |
| Delisted, taken private (2) | TWTR, CTXS |
| Renamed (2) | META (FB), BKNG (PCLN) |
| Ticker reuse (2) | S: Sprint (CIK 101830) until 2020, SentinelOne (CIK 1583708) from 2021 |
| Reverse splits (2) | RAD, GE |
| Controls (2) | SPY (ETF, files no 8-K), TSM (foreign private issuer, files no 8-K) |

## Request ledger (B1.2): every request, every status class

Caps: SEC 2,000, Alpaca 1,500 (mission prompt B1, request budget). SEC ran at ≤ 8 requests/s with the declared User-Agent (loaded at run time
from `sec_contact.env`); Alpaca ran at ≤ 150 requests/min with the **paper** keys.

| Vendor | Run | Requests | 2xx | 403 | 404 | 429 | 5xx | network |
|---|---|---|---|---|---|---|---|---|
| SEC | path B: submissions JSON, 32 main + 20 older `files` pages | 52 | 52 | 0 | 0 | 0 | 0 | 0 |
| SEC | path A (`research_backfill.py --source sec`): 2016Q1 / 2021Q1 / 2026Q3 | 108 + 95 + 49 = 252 | 252 | 0 | 0 | 0 | 0 | 0 |
| SEC | market-wide `master.idx` counts (3 quarters) | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| SEC | `--source sec-symbology` | 32 | 32 | 0 | 0 | 0 | 0 | 0 |
| **SEC total** | | **339 of 2,000** | 339 | 0 | 0 | 0 | 0 | 0 |
| Alpaca | `--source alpaca-assets` | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| Alpaca | `--source alpaca-bars`, 2016–2026 | 11 | 11 | 0 | 0 | 0 | 0 | 0 |
| Alpaca | `asof` probe (S, SHLD, FB) | 7 | 7 | 0 | 0 | 0 | 0 | 0 |
| Alpaca | `--source alpaca-actions`, 2016–2026 | 11 | 11 | 0 | 0 | 0 | 0 | 0 |
| Alpaca | news: 2016-03 (1), 2026-11 (14), depth probes (7 + 6), 2026Q3 (43), market-wide rate week (213), month-end re-fetch (4) | 288 | 288 | 0 | 0 | 0 | 0 | 0 |
| **Alpaca total** | | **318 of 1,500** | 318 | 0 | 0 | 0 | 0 | 0 |

The backfill runs report the status classes in their final line (`http_2xx`, `http_403`, …; added in B1, TESTED in
`tests/research_store/test_m09_backfill_cli.py`). No stop condition fired: no 403, no 429, no cap reached.

## O-M09-5: the two SEC paths on the same CIKs and quarters (B1.3)

Path A = A2.1 (`master.idx` per quarter + one `.hdr.sgml` per accession). Path B = per-CIK submissions JSON
(`data.sec.gov/submissions/CIK##########.json`) plus the older `files` pages a quarter needs.

### Per quarter

| Quarter | Accessions A / B | In both | Form equal | Items equal | Acceptance equal (B read as UTC) | Acceptance equal (B read as US Eastern) | Requests A | Pages B |
|---|---|---|---|---|---|---|---|---|
| 2016Q1 | 107 / 107 | 107 | 107 | 107 | 107 | 0 | 108 | 15 |
| 2021Q1 | 94 / 94 | 94 | 94 | 94 | 94 | 0 | 95 | 5 |
| 2026Q3 | 48 / 48 | 48 | 48 | 48 | 48 | 0 | 49 | 0 |
| **Total** | 249 / 249 | 249 | 249 | 249 | 249 | 0 | **252** | 20 (+ 32 main) = **52** |

Agreement is complete (VERIFIED): the same 249 accessions, forms, item codes and acceptance datetimes. The
submissions JSON's `acceptanceDateTime` is true UTC (it never matches when read as US Eastern), which a future
`sec-submissions-v1` parser must respect.

### Per CIK (header requests of path A per quarter; path B: 1 main + older pages)

| CIK | Name (SEC) | A 2016Q1 | A 2021Q1 | A 2026Q3 | B main | B pages (16Q1/21Q1/26Q3) |
|---|---|---|---|---|---|---|
| 0000320193 | Apple Inc. | 4 | 4 | 2 | 1 | 0/0/0 |
| 0000789019 | MICROSOFT CORP | 2 | 4 | 2 | 1 | 1/0/0 |
| 0000019617 | JPMORGAN CHASE & CO | 11 | 10 | 4 | 1 | 1/2/0 |
| 0000034088 | EXXON MOBIL CORP | 5 | 4 | 1 | 1 | 1/0/0 |
| 0000200406 | JOHNSON & JOHNSON | 5 | 1 | 4 | 1 | 1/0/0 |
| 0000080424 | PROCTER & GAMBLE Co | 5 | 7 | 4 | 1 | 1/1/0 |
| 0000021344 | COCA COLA CO | 3 | 6 | 2 | 1 | 1/0/0 |
| 0000104169 | Walmart Inc. | 3 | 7 | 1 | 1 | 1/1/0 |
| 0000354950 | HOME DEPOT, INC. | 4 | 4 | 3 | 1 | 1/0/0 |
| 0001045810 | NVIDIA CORP | 3 | 2 | 4 | 1 | 1/0/0 |
| 0000018230 | CATERPILLAR INC | 6 | 4 | 2 | 1 | 1/0/0 |
| 0000898173 | O REILLY AUTOMOTIVE INC | 5 | 4 | 5 | 1 | 1/0/0 |
| 0000945841 | POOL CORP | 2 | 4 | 4 | 1 | 0/0/0 |
| 0000910521 | DECKERS OUTDOOR CORP | 1 | 2 | 3 | 1 | 1/0/0 |
| 0001289460 | Texas Roadhouse, Inc. | 2 | 3 | 1 | 1 | 0/0/0 |
| 0000816284 | CELGENE CORP /DE/ | 7 | 0 | 0 | 1 | 0/0/0 |
| 0001105705 | WARNER MEDIA, LLC | 3 | 0 | 0 | 1 | 0/0/0 |
| 0000743988 | XILINX INC | 2 | 3 | 0 | 1 | 0/0/0 |
| 0000718877 | Activision Blizzard, Inc. | 5 | 1 | 0 | 1 | 0/0/0 |
| 0001310067 | SEARS HOLDINGS CORP | 4 | 0 | 0 | 1 | 0/0/0 |
| 0001166126 | Old COPPER Company, Inc. (J. C. Penney) | 4 | 1 | 0 | 1 | 0/0/0 |
| 0001282266 | WINDSTREAM HOLDINGS, INC. | 4 | 0 | 0 | 1 | 0/0/0 |
| 0001418091 | TWITTER, INC. | 3 | 5 | 0 | 1 | 0/0/0 |
| 0000877890 | CITRIX SYSTEMS INC | 2 | 5 | 0 | 1 | 1/0/0 |
| 0001326801 | Meta Platforms, Inc. | 1 | 1 | 1 | 1 | 1/1/0 |
| 0001075531 | Booking Holdings Inc. | 2 | 5 | 1 | 1 | 0/0/0 |
| 0000101830 | SPRINT LLC | 2 | 0 | 0 | 1 | 0/0/0 |
| 0001583708 | SentinelOne, Inc. | 0 | 0 | 1 | 1 | 0/0/0 |
| 0000084129 | NEW RITE AID, LLC | 3 | 2 | 0 | 1 | 0/0/0 |
| 0000040545 | GENERAL ELECTRIC CO | 4 | 5 | 3 | 1 | 1/0/0 |
| 0000884394 | SPDR S&P 500 ETF TRUST | 0 | 0 | 0 | 1 | 0/0/0 |
| 0001046179 | TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD | 0 | 0 | 0 | 1 | 0/0/0 |

(Path A also makes one `master.idx` request per quarter; a B page can serve more than one quarter, so the 20 distinct
pages are counted once in the total.)

### Result and the rule

| Measure | Value |
|---|---|
| Requests, path A / path B | 252 / 52 |
| Ratio A / B | **4.85×** (sensitivity without the two controls that file no 8-K: 5.04×) |
| O-M09-5 threshold | ≥ 5× on the sample's CIKs and quarters |
| **Outcome by the rule** | **A2.1 stays the SEC path.** `sec-submissions-v1` was **not** implemented |
| Full history of the sample's 32 CIKs by path B | 106 requests (32 main + 74 older pages) |

The full-history comparison (path B is far cheaper for a fixed list of CIKs over 44 quarters, but it needs a CIK list
that already contains the delisted filers) is owner question **O-M09-12**.

### Market-wide 8-K volume (one `master.idx` per quarter, VERIFIED)

| Quarter | 8-K + 8-K/A rows | Distinct accessions | Distinct CIKs | 8-K / 8-K/A |
|---|---|---|---|---|
| 2016Q1 | 18,728 | 18,235 | 6,084 | 18,209 / 519 |
| 2021Q1 | 18,974 | 18,528 | 5,883 | 18,499 / 475 |
| 2026Q3 | 15,664 | 15,341 | 5,471 | 15,273 / 391 |

9,996 distinct CIKs filed an 8-K in at least one of the three quarters. Mean 17,368 accessions a quarter, so about
69,500 a year: the `research-sizing-v2` default (`A1_SIZING.md`).

### What the SEC sample wrote (path A)

| Quarter | Filings | Items | Earnings events (item 2.02) | Unmapped items | Header missing / unparseable / form mismatch |
|---|---|---|---|---|---|
| 2016Q1 | 107 | 206 | 33 | 0 | 0 / 0 / 0 |
| 2021Q1 | 94 | 198 | 22 | 0 | 0 / 0 / 0 |
| 2026Q3 | 48 | 104 | 18 | 0 | 0 / 0 / 0 |

`--source sec-symbology` (32 CIKs): 30 current tickers written, 0 missing CIKs. Delisted CIKs list no ticker; CIK
34088 (Exxon Mobil) lists none either (B2, universe).
