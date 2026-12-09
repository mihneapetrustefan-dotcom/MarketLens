# A1.6: size estimate for the full backfill (2016 onward) and the free-disk check

**Tool:** `src/research_store/sizing.py` (`research-sizing-v1`). The arithmetic is TESTED (`tests/research_store/test_m09_sizing.py`).
**Volumes:** every per-source volume below is an **assumption, NOT VERIFIED**. Part B measures the real rates on a
sample (D11), and the B3 full-backfill plan replaces these numbers.

## Estimate (default assumptions, 2016-01-01 to 2026-12-31, 2,772 sessions)

| Source | Assumption (NOT VERIFIED) | Requests | Time at the rate limit | Rows | Stored (×1.3 SQLite overhead) |
|---|---|---|---|---|---|
| SEC 8-K/8-K/A (`master.idx` + 1 header per accession, 8 req/s) | 65,000 accessions a year, unfiltered | 715,044 | 24 h 49 min | 715,000 | 1.0 GB |
| Alpaca daily bars (10,000 bars a page, 150 req/min) | 8,000 symbols incl. delisted | 2,218 | 14 min | 22,176,000 | 5.9 GB |
| Alpaca/Benzinga headlines (50 a page, 150 req/min) | 1,500 items a day, no article body (D7) | 120,450 | 13 h 23 min | 6,022,500 | 8.0 GB |
| Alpaca corporate actions (1,000 a page) | 15,000 actions a year | 176 | 1 min | 165,000 | 61.4 MB |
| `universe-v1` membership (computed, no requests) | 4,000 members a session | 0 | — | 11,088,000 | 2.4 GB |
| **Total** | | | | | **17.4 GB** |

The SEC request count falls in proportion to `sec_universe_share` when the index is filtered to the universe's CIKs.
O-M09-5 records the submissions-JSON alternative.

## Free disk (VERIFIED, metadata only, 2026-12-08)

`sizing.check_free_disk(location.default_store_dir(), required)`, i.e. `shutil.disk_usage` on the drive that holds
`$env:USERPROFILE\Documents\marketlens\_research_store\` (nearest existing parent; nothing created):

| Item | Value |
|---|---|
| Required free space (estimate × 2.0 margin, for a VACUUM or a backup copy) | 34.9 GB |
| Free on the store drive | 814.6 GB |
| Enough | **yes** |

The USB backup (`RUNBOOK_RESEARCH_BACKFILL.md`) needs about 17.4 GB on the USB drive by the same estimate.
