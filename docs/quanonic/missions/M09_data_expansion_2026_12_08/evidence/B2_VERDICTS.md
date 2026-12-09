# B2: what the live sample shows (D6 verdict, survivorship, news, quality, universe)

Sample, request ledger and SEC comparison: `B1_LIVE_SAMPLE.md`. Everything below was measured on 2026-12-09 from the
sample store, through the repository's reader only, or from the vendor responses of the B1 runs. EODHD was **not**
used: no `eodhd.env`, no `APPROVE EODHD`.

## 1. D6: bar coverage of delisted names (VERIFIED)

Reference = the last listed session before the SEC Form 25 (delisting) filing date of each issuer. Only sessions on or
before the reference count as "listed". Feed `sip`, `adjustment=raw`, no `asof` parameter (the vendor default: the
current day).

| Symbol | Listed sessions 2016 → reference | Covered by a bar | Missing | Bars after the reference |
|---|---|---|---|---|
| CELG | 978 | 978 | 0 | 1 |
| TWX | 617 | 617 | 0 | 0 |
| XLNX | 1,540 | 1,540 | 0 | 0 |
| ATVI | 1,958 | 1,958 | 0 | 1 |
| SHLD (Sears Holdings) | 724 | 724 | 0 | 2,025 (another security, see §3) |
| JCP | 1,102 | 1,101 | 1 | 0 |
| WIN | 816 | 797 | 19 (the last 19 before the Form 25) | 0 |
| TWTR | 1,718 | 1,718 | 0 | 0 |
| CTXS | 1,698 | 1,698 | 0 | 0 |
| RAD (Rite Aid) | 1,970 | 1,885 | 85: 75 from 2019-01-02 to 2019-04-18, and the 10 after its last bar of 2023-10-16 and before the Form 25 (2023-10-17 → 2023-10-30) | 0 |
| **Total** | **13,121** | **13,016** | 105 | |

RAD's reference is its Form 25-NSE of 2023-10-31 (the public submissions JSON fetched in B1; the 2018 Form 25-NSE of the
same CIK concerns another listing, since the common stock traded until 2023-10-16). As for the other bankruptcy
suspensions, the last session before the Form 25 is an upper bound. *B5 correction (independent review): the first
version of this table left RAD out without a reason and gave 99.82% over 9 names.*

Coverage **99.20%** over the 10 delisted or reorganised names, above the D6 threshold (95%). By the D6 rule, **EODHD is not recommended for bars.** The 15 active
names and the two controls have a bar on all 2,749 sessions 2016-01-04 … 2026-12-08, every bar from feed `sip`, none on
a non-session day.

**Symbol continuity across renames:** `META` and `BKNG` each have a bar on all 2,749 sessions, including the years
before the FB → META (2022) and PCLN → BKNG (2018) renames. The vendor maps the current symbol to the same entity.

Two gaps in the sample's other series:

- **RAD:** 75 sessions without a bar from 2019-01-02 (in the D6 table above). The quality report counts them as
  missing sessions (never imputed). The cause is NOT VERIFIED (registered as a debt item).
- **S:** 123 sessions without a bar in the first half of 2021, between Sprint's last trade and SentinelOne's first.
  The two are different companies spliced under one symbol (§3).

The D6 rule covers bar coverage only. It does not cover the security master, where the sample shows the larger gap
(§2). That gap is owner question O-M09-13 and is not a D6 outcome.

## 2. Survivorship in the vendor asset master (VERIFIED)

`--source alpaca-assets` (1 request) returned 33,603 assets, 19,130 of them inactive.

| Finding | Measure |
|---|---|
| Delisted or reorganised sample names **absent** from the asset master | 8 of 10: TWX, ATVI, JCP, WIN, TWTR, CTXS, RAD and Sears' SHLD. Only CELG and XLNX are present (inactive, `NASDAQ`) |
| `SHLD` in the asset master | two records, both the **Global X Defense Tech ETF** (ticker reused) |
| Inactive common stocks by current exchange label | OTC 10,503; NASDAQ 396; NYSE 18; AMEX 8 |
| Active common stocks by exchange label | NASDAQ 3,181; OTC 421; NYSE 79; AMEX 8; TXSE 1 |
| `uncertain` type (no keyword in the vendor name) on NYSE/Nasdaq/NYSE American | 2,099 active, 892 inactive |

Two consequences for `universe-v1` in `static-reference` mode (O-M09-1):

1. A name absent from the asset master is never evaluated (no row, no reason). In the sample's universe, the
   now-delisted share of member-days is 10.5% in 2016–2019, and only CELG and XLNX make it up (§6). TWX, ATVI, TWTR and
   CTXS qualified on those dates by price and volume but cannot appear.
2. The exchange label is today's. A delisted name mostly carries `OTC` (10,503 of 10,925 inactive common stocks), so
   even when present it is excluded as `exchange-not-allowed` on dates when it was listed.

Most NYSE common stocks are `uncertain` (the vendor name carries no "Common Stock" keyword), so they enter only through
SEC confirmation. Part B fixed two defects that would have excluded them (CHANGE_MANIFEST, B2):

- SEC symbology rows counted as a second holder of every SEC-listed ticker;
- a full bars run fetched `common_stock` only, so a confirmed `uncertain` name had no bars (`FULL_RUN_TYPES`).

## 3. Ticker reuse and the `asof` parameter (VERIFIED, 7 requests)

The vendor documents `asof` as the date that identifies the entity behind a symbol across renames. The default is
the current day; the special value `-` skips the mapping. The documentation says nothing about delisted or reused
symbols (`docs.alpaca.markets/reference/stockbars`, read 2026-12-09).

| Request | Bars | Zero-volume | First → last | What it is |
|---|---|---|---|---|
| `S`, `asof=2019-06-28` | 1,068 | 0 | 2016-01-04 → 2020-03-31 | Sprint only |
| `S`, `asof=2026-12-08` | 1,367 | 0 | 2021-06-30 → 2026-12-08 | SentinelOne only |
| `S`, `asof=-` (mapping skipped) | 2,749 | 314 | 2016-01-04 → 2026-12-08 | Sprint and SentinelOne spliced, with carry-forward fills between |
| `S`, no `asof` (the sample bars run) | 2,626 | — | 2016-01-04 → 2026-12-08 | also spliced: Sprint 2016–2020, SentinelOne from 2021, 123 sessions of 2021 missing |
| `SHLD`, `asof=2017-06-30` | 1,455 | 612 | 2016-01-04 → 2021-10-12 | Sears Holdings, last trade 2021-10-08 |
| `SHLD`, `asof=-` | 2,749 | 1,094 | 2016-01-04 → 2026-12-08 | Sears, then the ETF from 2023 |
| `FB`, `asof=2021-06-30` | 2,749 | 0 | 2016-01-04 → 2026-12-08 | Meta through its rename to META |
| `FB`, `asof=-` | 1,986 | 0 | 2016-01-04 → 2026-12-08 | Meta to 2022-06, then another security using `FB` from 2025 |

The sample bars run sent no `asof`, so the vendor used the current day. The stored series for `S` and `SHLD` still mix
two companies. In the sample `universe-v1` does not use them: two vendor securities hold `S`, so it is
`ambiguous-symbol` (2026-12-08) or `uncertain-security-type`, and both `SHLD` records are the ETF. A research reader
must not use those series. Per-security `asof` is owner question O-M09-15.

**This protection is not general (B5 correction, independent review).** `ambiguous-symbol` needs two vendor
securities holding the symbol. The vendor's symbol intervals carry no dates (`vendor-asset-master-current`), and the
asset master lacks 8 of the 10 delisted sample names (§2). When a ticker's earlier company is absent and one current
security holds it, a bars request without `asof` can return the earlier company's bars under that symbol (measured
for `S`), and `universe-v1` attributes them to the current holder, which can then be a member on dates before it
existed. Not guarded in `universe-v1`; O-M09-15 now covers the universe as well as bar-based features.

**Zero-volume bars.** After trading stops the vendor returns carry-forward bars (volume 0, the previous close).
`universe-v1` now ignores them (`zero-volume-not-a-trade`, Part B fix, TESTED); before the fix they kept a delisted
name eligible for up to the stale-price limit.

## 4. Corporate actions (VERIFIED, 11 requests)

793 stored action rows for the 31 symbols, 2016–2026: 790 distinct actions (776 cash dividends, 7 forward splits,
3 reverse splits, 4 name changes) and 3 repeated records of actions already stored (the reader's `as_of` view keeps
each action once). The
name changes are METV and META (2022), RADCQ (2023) and XOM (2026-07-02). The XOM record is consistent with the SEC
finding in §6: CIK 34088 lists no ticker today. The quality report finds no other duplicate.

- **Spin-offs and mergers are not requested.** `alpaca.ACTION_TYPES` asks for splits, dividends and name changes only
  (A3 scope). For example, GE's 2023 and 2024 spin-offs are not in the store. Whether the vendor returns them is NOT
  VERIFIED. Owner question O-M09-16.
- **The PCLN → BKNG rename (2018) is absent** from the actions returned for `BKNG`. The FB → META rename is present.
  Renames therefore cannot rely on the actions feed alone.

## 5. News: depth and rate (VERIFIED)

| Measure | Value |
|---|---|
| Earliest headline the source returns (any window from 2015) | **2026-04-29T02:31:18Z**. Every yearly window 2015–2025, and 2016-03, returned 0 items |
| Market-wide rate, 2026-11-09 … 2026-11-15 (213 pages) | 10,610 headlines, all with symbols: **1,516 a day** on average; weekdays 1,842–2,134, weekend 368–465 |
| The 31 sample symbols, per month | 2016-03: 0 · 2026-07: 803 · 2026-08: 614 · 2026-09: 627 · 2026-11: 666 |
| Per sample symbol, 2026 (quality report) | 22 of 31 symbols have headlines (minimum 3, median 84.5, maximum 369). The 9 without: CELG, TWX, XLNX, ATVI, JCP, TWTR, CTXS, SHLD and SPY. RAD (6) and WIN (3) have 2026 headlines although those companies were delisted years earlier and no security in the vendor asset master holds those symbols today. Headlines are tagged by symbol; which issuer they concern is NOT VERIFIED (the same symbol hazard as §3) |

**D7 cannot be met from this source on this plan.** A headline backfill from 2016 returns nothing before 2026-04-29.
The cause (plan limit or source depth) is NOT VERIFIED. Owner question O-M09-14.

**Window fix (`news-window-v2`, TESTED).** A date-only `end` is exclusive at the vendor, so every month window lost its
last day. `news_pages` now sends the next day's midnight UTC. The 4 month-end days of the sample (32, 25, 39 and 29
items) were re-fetched.

## 6. The local quality report on the sample (`research-data-quality-v1`, re-run after the universe step)

`_research_store\reports\research-data-quality-v1_2026-12-09T180159Z.md` (local only, counts only):

| Check | Value |
|---|---|
| Point-in-time violations (filings, items, earnings, headlines, bars before listing/after delisting/before close, actions before ex-date open) | **0** (72,649 bars and 793 actions checked) |
| Series with missing sessions / missing sessions | 2 (S, RAD) / 198 |
| Raw jumps with a split / without | 10 / 5 (ratio threshold 1.8) |
| Duplicates: bars revised, filings, items, headlines edited | 0 |
| Corporate actions repeated | 3 |
| Bar symbols without symbol history (absent from the asset master) | 7 |
| Earnings CIKs without a symbol | 11 of 29 (delisted CIKs list no ticker) |
| Delisted share of member-days | 2016: 0.105 · 2018: 0.105 · 2019: 0.105 · 2021: 0.056 · 2022–2026: 0 |

**SEC acceptance → first Benzinga headline (item 2.02, window −24 h / +72 h).** 73 events: 21 without a symbol, 34
without a headline in the window (news history starts 2026-04-29), 18 matched. Median −514 minutes; 83% of matched
headlines came before the acceptance. The metric is dominated by earnings previews ("X to report…"), not result
headlines, so it does not measure the vendor's delay. Registered as a debt item: the matcher needs a results filter
before it is used.

## 7. `universe-v1` on the sample (static-reference, O-M09-1)

8 sessions, 33,603 evaluated securities per session, **268,824 membership rows written** to the sample store.

| Session | Members (all) | Sample members |
|---|---|---|
| 2016-06-01, 2018-03-01, 2019-06-03, 2019-11-21 | 19 | AAPL BKNG CAT CELG DECK GE HD JNJ JPM KO META MSFT NVDA ORLY PG POOL TXRH WMT XLNX |
| 2021-03-01 | 18 | the same without CELG (`no-bars` after its delisting) |
| 2022-06-01, 2023-10-16, 2026-12-08 | 17 | the same without XLNX |

(Only the sample's 31 symbols have bars, so every other security is `no-bars` or excluded earlier. The totals count
the sample.)

Exclusions of sample names, each with a named reason:

| Name | Reason | Why (VERIFIED) |
|---|---|---|
| XOM | `uncertain-security-type` | the vendor names it "ExxonMobil Holdings Corporation". SEC CIK 34088 lists no ticker today, so `sec-current-ticker-v1` finds no link and SEC confirmation fails (fail closed) |
| TSM | `uncertain-security-type` | linked to CIK 1046179, a foreign private issuer that files no 8-K: correctly unconfirmed |
| S | `uncertain-security-type`, then `ambiguous-symbol` (2026-12-08) | two vendor securities hold `S` |
| SHLD, SPY | `excluded-type:etf_etn_fund` | both `SHLD` records are the ETF |
| TWX, ATVI, JCP, WIN, TWTR, CTXS, RAD | (no row) | absent from the asset master (§2) |

Reasons over all 33,603 securities on 2016-06-01:

| Reason | Count |
|---|---|
| `exchange-not-allowed` | 10,926 |
| `excluded-type:etf_etn_fund` | 7,357 |
| `uncertain-security-type` | 6,268 |
| `no-bars` | 3,679 |
| `excluded-type:adr` | 2,356 |
| `excluded-type:unit` | 955 |
| `excluded-type:preferred` | 931 |
| `excluded-type:warrant` | 563 |
| `excluded-type:right` | 283 |
| `excluded-type:debt` | 266 |
| `member` | 19 |

**Storage.** `write_membership` stores every evaluated security, member or not: 33,603 rows a session. A daily build
over 2016–2026 would be about 93 million rows (`A1_SIZING.md`). No runbook step builds the universe. How membership is
stored is owner question O-M09-17.
