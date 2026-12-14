# M10A Part B — B1 live sample and B2 verifications

**Every number here comes from the Part B SAMPLE store: SAMPLE: NOT EVIDENCE of market-wide rates or of any return.**
No price, return, CAAR, p-value or backtest result is reported in this file (the dry run reports timing and
structure only). Store: `$env:USERPROFILE\Documents\marketlens\_research_store\sample\research_sample_m10a.db`
(a byte copy of the M09 sample, migrated to research-store-v2; never committed, never published). The M09 sample
was not changed: 236,290,048 B, mtime 2026-12-09T18:02:02Z before and after (VERIFIED, metadata only).
Helpers and logs (outside the repository): `$env:USERPROFILE\Documents\marketlens\_m10a_helpers\partB\`.
Sample list: the 32 `SYMBOL:CIK` entries of the M09 sample (31 CIKs; `S` twice: Sprint and SentinelOne).

## 1. E14 request accounting (cumulative; caps SEC 1,000, Alpaca 500)

| Vendor | Step | Requests | Status classes | Time |
|---|---|---:|---|---|
| SEC | L2 company submissions since 1996 | 147 | 147 × 2xx | 30.7 s |
| SEC | L1 quarter indexes 2016Q1–2026Q4 | 44 | 44 × 2xx | 50 s |
| SEC | L3 cover pages (243 targets, 28 CIKs), three runs | 21 + 6 + 234 = 261 | 2xx, 14 × HTTP 504 (one R1 page; fixed by `server-error-skip-v1`) | final run 1 min 56 s |
| SEC | subtype documents (`subtype-scope-v2`, 17 targets) | 17 | 17 × 2xx | 8.4 s |
| SEC | precision re-read of the same 17 documents (helper `b2_subtype_reread.py`, project SEC client, budget 20; not in the store's run records) | 17 | 17 × 2xx | — |
| **SEC total** | | **486 of 1,000** | no 403, no 429 | |
| Alpaca | bars v2 strict (30 targets), two runs | 23 + 7 = 30 | 29 × 2xx, 1 × HTTP 400 (symbol `*`) | 15.0 s + 5.4 s |
| Alpaca | bars v2 static-reference (new candidates), two runs | 7 + 5 = 12 | 11 × 2xx, 1 × HTTP 400 (symbol `JPM-PC`) | 14.8 s + — |
| Alpaca | corporate actions v2, 18 event months | 57 | 57 × 2xx | 65 s (18 runs) |
| Alpaca | minute bars, 11 + 2 (security, session) pairs | 11 + 2 = 13 | 13 × 2xx | 4.4 s + — |
| **Alpaca total** | | **112 of 500** | | |

Each HTTP 400 stopped its run cleanly (exit 5, resumable); the runs were resumed with the offending CIK left out of
the sample (JCP for `*`, JPM for `JPM-PC`). Both symbols come from finding F-B1 below.

## 2. B1 results (counts)

* SEC listing forms: 433 listing events, 3,436 submission rows, 838 index rows, 649 cover candidates; covers: 229
  filings, 1,524 cover rows (R1 1,518, inline XBRL 3, none 3), 1,428 with a trading symbol.
* Security master builds (no request): strict `sm2-strict-20261214T154916Z` (1.5 s): 31 CIKs, 32 securities, 60
  segments, links sec-tagged 27 + unresolved 5, 93 uncorroborated delistings, cessation evidence for 28 securities;
  static-reference `sm2-static-reference-20261214T154918Z` (16.6 s): links vendor-asof 25 + sec-tagged 10 +
  name-match 2 + unresolved 2 (by security), 237 link candidates. Earlier sample builds are superseded (the
  cessation fix in §4).
* Bars v2: 30 strict series and 12 more static-reference series; bar validation (`bar-validation-v1`): 21 ok, 9
  mismatch among the strict series (§5).
* Corporate actions v2: 48,649 actions in 18 months (3.2 pages a month; plan assumption 4).
* Minute bars: 4,116 + 443 bars.

## 3. Finding F-B1 (Q-M10A-3; recorded as Q-M10A-15)

On real filings the listing rules attribute every 8-A12B, CERT\*, Form 25 / 25-NSE and 15-\* of a CIK to its common
stock; large issuers file them mostly for notes and preferred shares. Sample listing forms (distinct accessions,
subject role): 8-A12B 144, CERT\* 60, 25-NSE 102, 25 30, 15-12B 36, 15-12G 13, 15-15D 18; about 11 of the 132
Form 25s are common-stock delistings. Consequences in the strict build: false ends (JPM 2021-06-11, PG 2022-08-26,
XOM 2026-07-12), exchanges taken from note listings (AAPL, MSFT, BKNG on NYSE), a false 2024 start for Sprint.
Cover parser (`dei-cover-v1`): XOM 43 of 43 rows without a class title (typed `uncertain`, never linked); PG no
exchange before 2024-08 and one note symbol (`PG20`) paired with the common title; 48 of 1,428 symbol rows lack a
title. Symbols `*` (JCP after delisting) and a replacement character (AAPL) became links; META's title wording
splits it into two securities (`class-key-v1`). The Form 25 + 10 days effective date is consistent for CELG,
ATVI, TWTR, XLNX and CTXS.

## 4. Fixed in Part B: cessation read from sealed bars (TESTED)

The master reads bars up to 2025-11-30 only, so a Form 25 dated in the holdout found "no bar in 5 sessions" and
was corroborated by "trading cessation" (sample: two false PG ends in 2026). `_cessation_knowable` now requires
the 5 sessions to end on or before `sessions_until` (default the last development day). Test
`test_cessation_needs_visible_sessions` fails on the Part A code (`'2026-03-12' is not None`) and passes now.

## 5. B2 verifications

### 5.1 Survivorship: universe-v2 against universe-v1 (M09)

Universe-v2 over 2016-01-01..2025-11-30 (2,492 sessions): strict 95 s, 29,006 member-days; static-reference
111 s, 31,616 member-days (CPU only; ≈1.2 ms per security and session). Members per year, strict: 2019 17,
2020 19, 2021 20, 2022 20, 2023 18, 2024 18, 2025 18, none before 2019; static-reference: 2016–2018 1 (META,
through its current-ticker candidate), then 18–22.

| Session | universe-v1 (current-asset based) | v2 strict | v2 static adds | only in v1 |
|---|---:|---:|---|---|
| 2016-06-01 | 19 | 0 | META | all others |
| 2019-11-21 | 19 | 17 (incl. ATVI, TWTR) | META | JPM, MSFT, PG, XLNX |
| 2021-03-01 | 18 | 19 (incl. ATVI, RAD, TWTR; FB twice) | CTXS, JPM, META, XLNX | PG |
| 2022-06-01 | 17 | 21 (incl. ATVI, RAD, TWTR, S; FB twice) | CTXS, META | PG |
| 2023-10-16 | 17 | 19 (incl. ATVI, S) | — | PG |

v2 keeps the later-delisted names that v1 lacks (ATVI, TWTR, RAD in strict; CTXS, XLNX in static-reference).
Strict reasons (recomputed read-only): before the first 10-K/10-Q cover with dei facts (mid-2019) every security is
`type-uncertain` or `exchange-unknown`; JPM and PG are cut by F-B1; MSFT on 2019-11-21 is
`insufficient-bar-history` because its bars start at its first link (finding F-B4b); **XLNX and CTXS are never strict
members (finding F-B4)**: both were listed before the evidence window and filed no 8-A12B in it, so their only
segment is `listed-before-evidence`, knowable only when the delisting is proven, and a dei cover opens a segment only
for a CIK with no segment at all. Static-reference has them on 397 and 613 sessions.

### 5.2 Reused tickers `S` and `SHLD`

* Vendor `asof` (minute bars, `asof` = the session): `S` on 2020-03-31 returned Sprint's full session (390 minutes);
  on 2021-06-30 SentinelOne's IPO day (216 minutes from 12:24 ET). `SHLD` on 2018-06-01: Sears Holdings (387
  minutes); on 2024-06-03: 56 minutes of a later instrument under the same ticker. The vendor distinguishes them.
* **Finding F-B2:** Sprint's strict link `S` is open-ended (the false 2024 segment of F-B1), so its daily series
  was requested as of 2026-11-30 and the vendor returned SentinelOne's bars from 2021-06-30 (1,361 bars stored
  under Sprint's security id); `bar-validation-v1` passed it (a segment with an unknown start skips the start check;
  nothing compares the first bar with the requested start). Sprint became a static-reference member on 391
  sessions from 2024-05 with SentinelOne's prices. SHLD is never requested (typed `uncertain`, link `unresolved`).
* The `SHLD` 2024-06-03 minute rows are a deliberate probe stored under the Sears security id (`--minute-pairs`
  takes pairs as given).

### 5.3 Corporate actions v2 and delisting returns

Non-dividend actions found for the sample: AAPL forward split 2020-08-31; NVDA forward splits 2021-07-20 and
2024-06-10; GE reverse split 2021-08-02 and spin-offs 2023-01-04, 2024-04-02; RAD reverse split 2019-04-22 and name
change to RADCQ 2023-10-17; FB→META name change 2022-06-09; cash mergers ATVI 2023-10-13, CTXS 2022-09-30, TWTR
2022-10-28; stock merger XLNX 2022-02-14. **Absent from the vendor:** CELG (2019-11), TWX (2018-06), Sprint
(2020-04), PCLN→BKNG (2018-02); before 2020-04 the sampled months hold almost no mergers or name changes.

Delisting returns (`delisting-return-v1`; basis only, values not reported), strict build, delistings in the
development period: computed 3 (ATVI, CTXS, TWTR: cash merger); missing with a reason 8: XLNX
`acquirer-price-unavailable` (AMD not in the sample), CELG `no-documented-consideration` (vendor gap), JCP and RAD
`no-documented-consideration` (bankruptcies), Sprint `no-last-bar` (F-B2), TWX `no-last-bar` (no link, F-B1), and
the false JPM and PG delistings (F-B1). Static-reference: the same counts. Nothing imputed.

### 5.4 Subtype rules (`subtype-rules-v1`) on the 17 in-scope documents

Scope (`subtype-scope-v2`, strict build): 56 8-K filings with 5.02/1.01/2.01 in the sample (2021-Q1, the M09 8-K
window), 2 amendments not fetched, 39 excluded (no universe-v2 member on the decision session), **17 kept** (13 ×
5.02, 4 × 1.01); `subtype-scope-v1` would have fetched 49.

| Accession | Name | Item | Subtype (rules) | Judgement (manual, from the 8-K text) |
|---|---|---|---|---|
| 0000018230-21-000106 | CAT | 5.02 | director-change (compensation, director) | correct: director elected |
| 0000104169-21-000027 | WMT | 5.02 | director-change (compensation, director) | correct: director appointed |
| 0000354950-21-000055 | HD | 5.02 | compensation-only | correct: new equity award form |
| 0000898173-21-000017 | ORLY | 5.02 | compensation-only | **wrong**: executive chairman / vice chairman appointments (board leadership) |
| 0000910521-21-000004 | DECK | 5.02 | director-change (compensation, director) | correct: director appointed |
| 0000945841-21-000041 | POOL | 5.02 | director-change (director) | correct: director retiring |
| 0000945841-21-000042 | POOL | 5.02 | cfo-departure (cfo-appointment, cfo-departure, director) | correct: CFO retiring, successor named |
| 0000950142-21-000936 | GE | 1.01 | other-agreement (none) | **wrong**: agreement to sell GECAS (an M&A disposition; the rules see only completed sales) |
| 0001045810-21-000034 | NVDA | 5.02 | compensation-only | correct: variable compensation plan |
| 0001075531-21-000006 | BKNG | 5.02 | compensation-only | correct: compensation decisions |
| 0001104659-21-025973 | RAD | 1.01 | credit-agreement | correct: receivables financing |
| 0001104659-21-033367 | BKNG | 1.01 | credit-agreement | correct: senior notes under an indenture |
| 0001104659-21-038692 | TXRH | 5.02 | ceo-appointment (ceo-appointment, compensation, director) | correct (the CEO's death is not detected as a departure) |
| 0001193125-21-001982 | AAPL | 5.02 | director-change (director) | correct: director appointed |
| 0001193125-21-048928 | TWTR | 5.02 | director-change (director) | correct: director stepping down |
| 0001193125-21-069550 | TWTR | 1.01 | credit-agreement | correct: convertible notes purchase agreement |
| 0001552781-21-000039 | KO | 5.02 | director-change (compensation, director) | **wrong**: executive incentive payment; "Named Executive Officers" matched the word "named" |

**Precision 14 of 17 (82%)**: 5.02 11 of 13, 1.01 3 of 4 (TESTED on 17 sample documents; judgement by the agent from
the text). Fields: `interim` false for all 5.02; `cash_per_share` none for all 1.01 (no merger agreement in the
sample); no 2.01 in scope. Section boundary: for 3 documents fetched as the complete submission the 5.02 section ran
into the exhibits (73,765 / 40,618 / 87,114 characters against 1,719 / 1,184 / 1,822 in the 8-K itself); the labels
were the same on the 8-K alone. Candidate rule changes (a new version, owner decision): read the 8-K document only;
exclude "named executive officer"; add board-leadership and disposition/merger-agreement rules; detect death as a
departure.

### 5.5 Holdout seal demonstration (refusal counts only)

For the 29 securities with v2 bars: `daily_bars_v2` on 2025-12-01..2026-11-30 refused 29, straddling
2025-11-01..2025-12-31 refused 29, `minute_bars` on 2026-03-02 refused 29, after 2026-11-30 refused 29;
`v1_bars_labelled` refused 3, `close_by_symbol` refused 3; **allowed 0**. The store holds 6,967 holdout bar rows
(a count only).

### 5.6 End-to-end dry run (development dates of the sample only; SAMPLE: NOT EVIDENCE)

event-study-v2 (`--run-kind sample --mode strict`, build `sm2-strict-20261214T154916Z`): 3.2 s; 141 filings,
114 events in the period, 33 attached (earnings 17, management 12, mna 4 by event; 132 rows = 33 × 4 horizons),
entries 2021-01-06..2021-03-29, exits up to 2021-04-12; 64 registered summaries (24 primary: direction and
volatility × 3 types present × 4 horizons; 40 exploratory). Output labelled `SAMPLE: NOT EVIDENCE` in
`_research_store\reports\`. Backtests and stage gate: §5.6b.

### 5.6b Backtests and stage gate (timing and structure only)

| Run | Time | Hypotheses | Structure |
|---|---|---:|---|
| backtest-v2 long-only (`capital-rules-draft-v1`, IBKR Tiered, 1,000 placebo draws) | ≈10 min 30 s | 12 (direction × 3 types × 4 horizons) | 7 hypotheses without a fill: their data-chosen direction is short (`short-not-allowed` 88 signals); `size-zero` 8, `max-positions` 1 |
| backtest-v2 `--long-short` (paper) | 12 min 35 s | 12 | 210 fills, all on 2021-01-05..2021-04-12; `size-zero` 16, `max-positions` 11 |
| stage gate (`stage-gate-e11-v1`) on each backtest file | 0.86 s each | 5 types | the label `SAMPLE: NOT EVIDENCE` carried into both verdicts; the E12 kill-rule text printed, as expected with 33 sample events (E11 needs at least 300 per type): **not a result** |

Benchmarks present in every backtest: zero, SPY buy-and-hold and the random-entry placebo (1,000 draws). Every output
is labelled `SAMPLE: NOT EVIDENCE` and stays in `_research_store\reports\` (outside the repository; not committed).
**Timing finding:** the placebo dominates the backtest time (about 50 s per hypothesis for 33 events and 1,000
draws). If it grows linearly with events × draws, a full-store run with thousands of events per type would take many
hours per hypothesis (NOT VERIFIED; to be measured and, if needed, optimised before M10B, without changing the rule).
**Q-M10A-11 evidence (structural):** under the data-chosen direction, a long-only backtest of a hypothesis whose
sign is short trades nothing (7 of the 12 sample hypotheses), so E11's backtest criteria can only be met by the
long/short (paper) variant for such types.

### 5.7 `--plan` and measured rates

`--plan --mode strict` (code estimates, SEC 8/s, Alpaca 150/min): 145,952 requests, 6 h 01 min, 1 daytime session;
sec-subtype-docs 53,300 (was 165,000). Measured on the sample (sequential, process start included):

| Step | Plan requests | Plan rate | Measured rate | Time at the measured rate |
|---|---:|---|---|---|
| sec-listing-forms L1 (quarter indexes) | ≈124 | 8/s | 0.9/s | ≈2 min |
| sec-listing-forms L2 (submissions) | ≈22,000 | 8/s | 4.8/s | ≈1 h 17 min |
| sec-listing-forms L3 (covers; on HOLD) | ≈58,000 | 8/s | 2.0/s | ≈8 h |
| alpaca-bars-v2 (on HOLD) | 12,000 | 2.5/s | ≈1.5/s | ≈2 h 13 min |
| alpaca-actions-v2 | 528 (4 pages a month) | 2.5/s | 3.2 pages a month, ≈0.9/s with one run per month | ≈418 requests, ≈8 min in one run |
| sec-subtype-docs (on HOLD) | 53,300 | 8/s | ≈2.0/s | ≈7 h 20 min |
| universe-v2-build (CPU, on HOLD) | 0 | — | ≈1.2 ms per security and session | ≈8 h per 10,000 securities (linear, NOT VERIFIED) |

At the measured rates the strict v2 steps take about 19 h of requests plus the universe CPU time (about 4 daytime
sessions of 6.5 h instead of 1); the steps allowed now (HOLD, Q-M10A-15) take about 1 h 30 min.
