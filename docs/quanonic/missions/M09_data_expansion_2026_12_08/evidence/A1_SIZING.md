# Full-backfill sizing (B3; this replaces the A1.6 estimate)

**Version:** `research-sizing-v2` (`src/research_store/sizing.py`; arithmetic TESTED in
`tests/research_store/test_m09_sizing.py`). The Part A version of this file used assumed volumes
(`research-sizing-v1`). It is replaced as the owner addendum (B3) asks; the old text is in the git history at
`f462a73`.

**Rates:** MEASURED on the live sample of 2026-12-09 (`B1_LIVE_SAMPLE.md`, `B2_VERDICTS.md`). A measured rate is
VERIFIED for the window it was measured on. Using it for 2016–2026 is an extrapolation, NOT VERIFIED until the
backfill runs. Byte sizes per row stay assumptions.

**SEC path:** A2.1 (`master.idx` + one header per accession), unchanged by the O-M09-5 rule (4.85× < 5×, see
`B1_LIVE_SAMPLE.md`). The runbook runs it first and unfiltered: no universe exists yet to filter by.

## Measured inputs

| Input | v1 assumption (Part A) | v2 measured | Source |
|---|---|---|---|
| SEC 8-K + 8-K/A accessions a year | 65,000 | **69,500** | 18,235 / 18,528 / 15,341 accessions in 2016Q1 / 2021Q1 / 2026Q3 (mean 17,368 a quarter) |
| Bar and action symbols | 8,000 | **6,681** | asset master of 2026-12-09, NYSE / Nasdaq / NYSE American, inactive included: `common_stock` 3,690 + `uncertain` 2,991 (`FULL_RUN_TYPES`) |
| Headlines a day | 1,500 | **1,516** | 10,610 headlines, 2026-11-09 … 15, all symbols |
| First day with headlines | (every day from 2016) | **2026-04-29** | no item in any window 2015 … 2026-04-28 |
| Corporate actions a year | 15,000 | **15,500** | 793 actions / 31 symbols / 11 years = 2.33 a symbol-year × 6,681 |
| Universe rows a session | 4,000 members | **33,603 rows** | `write_membership` stores every evaluated security (B2) |
| SEC rate | 8/s | 8/s | no 403 or 429 in 339 requests |
| Alpaca rate | 150/min | 150/min | no 403 or 429 in 318 requests |

## `research_backfill.py --plan` (2016-01-01 … 2026-12-09, run 2026-12-09)

```
PLAN research-sizing-v2 2016-01-01 .. 2026-12-09 (full universe); volumes are MEASURED rates (M09 Part B live sample, 2026-12-09); the full-history totals are extrapolations, NOT VERIFIED until the backfill runs
  sec             requests    764,544   time  26 h 32 min   rows      764,500   storage 1.1 GB
  alpaca-bars     requests      1,852   time       12 min   rows   18,519,732   storage 4.9 GB
  alpaca-news     requests      7,490   time       49 min   rows      374,452   storage 510.7 MB
  alpaca-actions  requests        176   time        1 min   rows      170,500   storage 63.4 MB
  universe        requests          0   time        0 min   rows   93,147,516   storage 20.3 GB
  total storage 26.9 GB; required free 53.8 GB; free on the store drive 805.7 GB: ENOUGH
  no request was made; no store was opened
```

The plan counts whole years, so headlines run to 2026-12-31: 247 days. The real backfill to 2026-12-09 spans 225 days,
about 341,000 headlines and 6,800 requests.

## Requests the orchestrator will actually make (arithmetic on the orchestrator's batching, NOT VERIFIED)

`research_backfill.py` asks for 100 symbols per request (`SYMBOLS_PER_REQUEST`) and one window per year. The plan
counts pages of bars, so it gives a lower bound for bars and actions:

| Source | Plan (pages) | With 100-symbol batches | Time at 150/min |
|---|---|---|---|
| Bars | 1,852 | 67 batches × 11 years × ≤ 3 pages ≈ 2,200 | about 15 min |
| Actions | 176 | 67 batches × 11 years × 1 page ≈ 740 | about 5 min |

## Totals for the runbook

| Source | Requests | Time | Storage |
|---|---|---|---|
| SEC 8-K/8-K/A, 2016 onward | about 764,500 | **at least 26.5 h** at the 8/s cap. Per-request latency was not recorded in the sample (NOT VERIFIED), so it can be longer | 1.1 GB |
| SEC symbology | one per filing CIK (about 10,000 distinct filers in three quarters; more over 11 years) | 21 min per 10,000 CIKs | small |
| Asset master | 1 | under 1 min | small |
| Bars | about 2,200 | about 15 min | 4.9 GB |
| Corporate actions | about 740 | about 5 min | 63 MB |
| Headlines (from 2026-04-29 only) | about 6,800 | about 46 min | 0.5 GB |
| **Store total (no universe)** | | **about 28 h, spread over several sessions** | **about 6.6 GB** |
| Universe, if built for every session (no runbook step) | 0 | local | 20.3 GB (O-M09-17) |

## Free disk (VERIFIED, metadata only, 2026-12-09)

`sizing.check_free_disk` (`shutil.disk_usage` on the drive that holds `$env:USERPROFILE\Documents\marketlens\_research_store\`):

| Item | Value |
|---|---|
| Required (all sources including a daily universe, × 2.0 margin) | 53.8 GB |
| Free on the store drive | 805.7 GB |
| Enough | **yes** |

The USB backup needs about 7 GB without the universe, or 27 GB with it.
