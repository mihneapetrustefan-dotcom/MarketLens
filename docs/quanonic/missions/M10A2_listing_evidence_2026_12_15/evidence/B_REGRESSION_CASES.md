# M10A2 Part B — regression cases on the live sample (§8.3)

One verdict per case, verified from the evidence in the M10A2 sample store (`m10a2_sample.db`, strict build
`sm3-strict-20261216T134845Z`; the static-reference build gives the same segments), never hard-coded into a rule or
a test that runs on real data. Evidence tags: **VERIFIED** (live sample, read back through the store's readers),
**FIXTURE** (synthetic tests only), **NOT VERIFIED**. Counts, dates and regression tickers only; the before column is
the M10A logic on the byte copy (see `B_BEFORE_AFTER.md`).

| # | Case (§8.3) | Verdict | After (M10A2) | Before (M10A) |
|---|---|---|---|---|
| 1 | JPM: one NYSE common segment; preferred/depositary and notes are evidence only | **PASS** (VERIFIED) | 1 segment (`common`), NYSE, symbol JPM, open; the sample's other 12(b) classes (88 preferred/depositary, 1,066 notes/debt, 5 warrant/right, 12 other rows) stay evidence, never segments | 9 securities (8 of them closed) |
| 2 | XOM: NYSE | **PASS** (VERIFIED) | 1 segment, NYSE, XOM | 1 `uncertain` security, no exchange, unresolved link, 0 member-days |
| 3 | AAPL: Nasdaq | **PASS** (VERIFIED) | 1 segment, NASDAQ, AAPL; status `closure_unconfirmed_sealed` (see note A) | NYSE |
| 4 | MSFT: Nasdaq | **PASS** (VERIFIED) | 1 segment, NASDAQ, MSFT, open | NYSE |
| 5 | META (FB→META, 2022): one Class A segment; rename, not cessation; no par-wording split; Class B never a member | **PASS** (VERIFIED) | 1 segment (`class-a-common`), NASDAQ, symbol runs FB → META, open; strict member-days 1,596 to 2025-11-28 with one class key; Class B never a member (see note B for the run date) | `listed_from` 2026-10-29 (a look-ahead), no exchange, 0 member-days |
| 6 | Sprint `S` (CIK 101830) and SentinelOne `S` (CIK 1583708): separate links; Sprint ends around 2020; SentinelOne starts 2021; neither carries the other's bars | **PASS** (VERIFIED) | two segments of two CIKs; Sprint closed 2020-04-11 (rule (b), Form 25 + 10), last member day 2020-04-01; SentinelOne's first member day 2021-09-14; 0 symbol-sessions carry bars of more than one issuer, 0 bars after a segment's end (see note C) | Sprint `uncertain`, unresolved link; 12,297 symbol-sessions of the sample carried bars of several issuers |
| 7 | Alphabet GOOGL/GOOG: two segments, Nasdaq | **PASS** (VERIFIED) | 2 segments (`class-a-common` GOOGL, `class-c-common` GOOG), NASDAQ, both members | 1 security (GOOGL only), `listed_from` 2025-05-14 |
| 8 | Berkshire BRK.A/BRK.B: NYSE; dotted symbols pass validity | **PASS** (VERIFIED) | 2 segments (`class-a-common` BRK.A, `class-b-common` BRK.B), NYSE, both members (`symbol-validity-v1` accepts the dotted symbols) | 1 `uncertain` security, unresolved link, 0 member-days |
| 9 | Delisted names: closures by rule (a)/(b), dated against Form 25 + 10 days; report the date differences | **PASS** (VERIFIED; differences reported, two explained with proof in notes D and E) | table below: 8 closures, all rule (b); 6 dated by Form 25 + 10 (0 days difference), 2 later (RAD +88, JCP +247 days) | Form 25 could close a security (not class-aware); e.g. JCP 2020-05-30 (two securities), CELG two securities |
| 10 | Junk symbols (`*`, U+FFFD): rejected with reason; zero links | **PASS** for `*` (VERIFIED); U+FFFD **FIXTURE** only | `*` appears in 2 cover facts (JCP, 10-Q of 2020-07-21): rejected `placeholder`, kept as the note `symbol-invalid:placeholder`, 0 links; 0 junk links in either family. U+FFFD does not occur in the sample's 1,358 cover symbol facts; it is covered by the synthetic tests (`test_m10a2_listing_evidence`, `test_m10a2_synthetic_e2e`: `symbol-invalid:non-ascii`, evidence only) | a `*` link (JCP) in both modes and an `unclassifiable` link in static-reference |

## Delisted names: closure date against Form 25 + 10 days (case 9, and G1-6)

| Name | Rule | Dating | Closure (`listed_to`) | Form 25 / 25-NSE filed (sample index) | Form 25 + 10 | Difference |
|---|---|---|---|---|---|---:|
| CELG | (b) `item-201-301-no-cover` | `form25-plus-10` | 2019-11-30 | 2019-11-20, 2019-12-02 | 2019-11-30 | 0 days |
| S (Sprint) | (b) | `form25-plus-10` | 2020-04-11 | 2020-04-01 | 2020-04-11 | 0 days |
| XLNX | (b) | `form25-plus-10` | 2022-02-24 | 2022-02-14 | 2022-02-24 | 0 days |
| CTXS | (b) | `form25-plus-10` | 2022-10-10 | 2022-09-30 | 2022-10-10 | 0 days |
| TWTR | (b) | `form25-plus-10` | 2022-11-07 | 2022-10-28 | 2022-11-07 | 0 days |
| ATVI | (b) | `form25-plus-10` | 2023-10-23 | 2023-10-13 | 2023-10-23 | 0 days |
| RAD (Rite Aid) | (b) | `item-8k-filed-date` | 2024-02-06 | 2023-10-31 | 2023-11-10 | **+88 days** (note D) |
| JCP | (b) | `item-8k-filed-date` | 2021-02-01 | 2020-05-20 | 2020-05-30 | **+247 days** (note E) |
| SHLD | — | — | no segment | 2018-11-15 | — | delisted before tagged covers (Q-M10A2-3, accepted) |
| TWX | — | — | no segment | 2018-06-15, 2018-06-25 | — | delisted before tagged covers (Q-M10A2-3) |
| WIN | — | — | no segment | 2019-04-02 | — | delisted before tagged covers (Q-M10A2-3) |

Rule (a) (`absent-from-cover`) closed nothing on the sample: no complete later cover omitted a listed class.

## Notes (proof for the evidence limitations)

* **A. AAPL `closure_unconfirmed_sealed`.** The only closure signal after AAPL's last listing cover is a Form 25 filed
  2025-11-14 under a filer agent's accession prefix (not the issuer's), inside the 120-day confirmation window that ends after the evidence cutoff
  (2025-11-30). A Form 25 in the index does not name its class, and AAPL's covers list notes too (104 of its 116 class rows in the sample are notes). By design
  (`security-master-v3`, SEAL) the segment stays listed and a member; the status says only that the evidence cannot be
  confirmed without reading sealed evidence. The same holds for WMT (an 8-K item 3.01 of 2025-11-20; item 3.01 also
  reports a transfer of listing).
* **B. META rename date.** The symbol run changes on 2023-02-02, the first fetched cover showing META
  (`cover-selection-v2` did not select the 2022 10-Qs); the ticker changed in June 2022. Membership is continuous
  (one class key, `bar-validation-v2` pass), so the date only affects the symbol attribute. Fetching every 10-Q (G1-9)
  would date it from the first 10-Q after the change.
* **C. SentinelOne `bar-validation-v2` fail.** First failing session 2023-06-02, `unexplained-discontinuity`: that
  session's close ratio lies in the split-like band (between 0.6 and 0.7) with no split action — the documented known
  limit of `bar-validation-v2` (a genuine move with a split-like ratio fails closed and is counted). The failure is
  sticky, so the segment is not a member after 2023-06-02 (433 strict member-days before). Not a bar-assignment error:
  the series holds only SentinelOne's window.
* **D. RAD (+88 days): a coverage gap.** Signals after the last listing cover: 8-K item 3.01 (2023-10-04), Form 25
  (2023-10-31), 8-K item 2.01 (2024-02-06). The first 8-K's 120-day window held a periodic report whose cover was not
  fetched (`coverage_gap:periodic-cover-not-fetched`), so rule (b) could not confirm it; the Form 25 alone never closes
  (`form25-unconfirmed`); the 2024-02-06 8-K closed it, and the Form 25 lies outside its [-30, +120]-day dating window.
  With that cover fetched, the 2023-10-04 8-K would close it dated by the Form 25 (0 days difference). Its last bar is
  2023-10-16; G1-6 shows how the backtest treats the interval.
* **E. JCP (+247 days): the issuer's own cover, then a coverage gap.** JCP's 10-Q filed 2020-07-21 — two months after
  the NYSE Form 25 — still lists "Common Stock of 50 cents par value" on NYSE, with the symbol `*` (rejected,
  `placeholder`). A cover listing the class keeps the segment open (class-aware rule, Q-M10A2-1 option (a)); Form 25 is
  dating evidence only. The next signal (8-K item 2.01, 2020-12-08) fell in a coverage gap; the 2021-02-01 8-K
  closed it. The late date changes no membership: JCP is never a strict member (prior close below $5, then
  `low-session-coverage` from 2020-07-01), and its 311 static-reference member-days all lie between 2016-03-16 and
  2017-08-10 (labelled survivorship-biased months). A separate finding: its class key is `common-of` (see the technical debt register,
  M10A2 Part B): the par-wording pattern removes "50 cents par value" but leaves "of". It is the only such key in the
  sample's 1,419 class rows and caused no split.

## Re-verification after the independent review (2026-12-16)

All 10 cases were re-read from the rebuilt sample (strict build `sm3-strict-20261216T212417Z`, static-reference
`sm3-static-reference-20261216T212420Z`; `class-key-v3`, `rule-b-chronological-v1`): **10 PASS, the same verdicts and
the same evidence** (segments, keys, symbols, exchanges, intervals, closures and their dates, links, member-days),
VERIFIED, with one change: JCP's key is now `common` (case 9's JCP row and note E; the "separate finding" above is
fixed by `class-key-v3`). Notes D (RAD) and E (JCP) are unchanged; RAD now records one more `coverage_gap` note, from
an earlier 8-K (2020-05-15) whose 120-day window holds an unfetched 10-Q (it stays open there, as it did).
U+FFFD remains FIXTURE only.
