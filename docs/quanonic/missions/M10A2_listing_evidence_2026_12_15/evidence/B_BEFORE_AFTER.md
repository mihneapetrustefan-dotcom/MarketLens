# M10A2 Part B — before/after on the live sample (§8.4)

Evidence tags: **VERIFIED** (live sample, 2026-12-16; read back through the stores' own readers), counts and regression
tickers only. The stores and every per-row output stay local (`_research_store\sample\`, never committed).

* **After** = M10A2 logic on `m10a2_sample.db`: `security-master-v3` (`sm3-strict-20261216T134845Z`,
  `sm3-static-reference-20261216T134847Z`), `bars-v3-segment`, `bar-validation-v2`, `universe-v3`.
* **Before** = M10A logic on a byte copy of the same store taken after the live evidence steps
  (`m10a2_sample_before.db`): `dei-cover-v1` (262 SEC requests), `security-master-v2` (`sm2-strict-20261216T141449Z`,
  `sm2-static-reference-20261216T141450Z`), `bars-v2-asof`, `bar-validation-v1`, `universe-v2`. The M10A steps the
  CLI now refuses ran only on the copy, through a helper outside the repository; the M10A static build also needs
  the M09 `alpaca-assets` and `sec-symbology` rows, fetched on the copy only.
* Sample: the 32 M10A Part B entries + GOOGL and BRK.B = 34 CIKs (the regression set of §8.3).
* Before, static-reference: a rebuild gives new `bars-v2-asof` scope keys; 85 of 564 v2 targets of the final build were
  not re-fetched (the cap of the helper run), but every one of their (security, symbol) pairs already had bars
  stored under an earlier as-of date, which `universe-v2` reads (by security, latest per session): the before
  universe is complete in bars. 10 v2 series were refused by the vendor (HTTP 4xx).

## 1. Summary (development period 2016-01-01 .. 2025-11-30)

| Measure | M10A logic (before) | M10A2 logic (after) |
|---|---:|---:|
| first non-empty month (strict) | 2019-10 | 2019-07 |
| member-days (strict) | 23682 | 38522 |
| securities / segments (strict) | 45 | 31 |
| issuers with a security (strict) | 32 | 29 |
| issuers with 1 / 2 / 3+ securities (strict) | 26 / 5 / 1 | 27 / 2 / 0 |
| symbol links (strict) | 34 | 32 |
| junk-symbol links (strict) | 1 {'placeholder': 1} | 0 |
| first non-empty month (static-reference) | 2016-03 | 2016-03 |
| member-days (static-reference) | 27665 | 63200 |
| securities / segments (static-reference) | 45 | 31 |
| issuers with a security (static-reference) | 32 | 29 |
| issuers with 1 / 2 / 3+ securities (static-reference) | 26 / 5 / 1 | 27 / 2 / 0 |
| symbol links (static-reference) | 191 | 32 |
| junk-symbol links (static-reference) | 2 {'placeholder': 1, 'unclassifiable': 1} | 0 |
| daily bar rows (both families, to 2025-11-30) | 289340 | 111317 |
| bar series | 265 | 64 |
| symbol-sessions whose bars are assigned to more than one issuer | 12297 | 0 |
| bars after the security's / segment's end | 7264 | 0 |

## 2. Bar validation

Before: `bar-validation-v1` outcomes per stored `bars-v2-asof` series check. After: `bar-validation-v2`, one outcome per segment (sticky from its first failing session; the universe reads failures at or before T-1).

| Measure | Before (v1) | After (v2, strict = static) |
|---|---:|---:|
| outcomes | {'mismatch': 311, 'ok': 1892} | {'fail': 3, 'pass': 28} |
| failures by first reason | — (v1 has no reasons) | {'low-session-coverage': 1, 'unexplained-discontinuity': 2} |

## 3. Regression issuers: securities, exchange, links

| Issuer | before: securities | before: exchange | before: links | after: segments | after: class keys | after: exchange | after: symbol runs | after: status |
|---|---:|---|---|---:|---|---|---|---|
| AAPL | 1 | NYSE | AAPL | 1 | common | NASDAQ | AAPL | closure_unconfirmed_sealed |
| ATVI | 1 | NASDAQ | ATVI | 1 | common | NASDAQ | ATVI | closed |
| Alphabet (GOOGL/GOOG) | 1 | NASDAQ | GOOGL | 2 | class-a-common, class-c-common | NASDAQ | GOOGL; GOOG | open |
| Berkshire (BRK.A/BRK.B) | 1 | NYSE | (unresolved) | 2 | class-a-common, class-b-common | NYSE | BRK.A; BRK.B | open |
| CELG | 2 | None | (unresolved) | 1 | common | NASDAQ | CELG | closed |
| CTXS | 1 | NASDAQ | CTXS | 1 | common | NASDAQ | CTXS | closed |
| JCP | 2 | NYSE | *, JCP | 1 | common-of | NYSE | JCP | closed |
| JPM | 9 | NYSE, None | JPM | 1 | common | NYSE | JPM | open |
| META | 1 | None | FB, META | 1 | class-a-common | NASDAQ | FB → META | open |
| MSFT | 1 | NYSE | MSFT | 1 | common | NASDAQ | MSFT | open |
| RAD (Rite Aid) | 1 | NYSE | RAD | 1 | common | NYSE | RAD | closed |
| S (SentinelOne) | 1 | NYSE | S | 1 | class-a-common | NYSE | S | open |
| S (Sprint) | 2 | None | (unresolved) | 1 | common | NYSE | S | closed |
| SHLD | 1 | None | (unresolved) | 0 | — | — | — | — |
| TWTR | 1 | NYSE | TWTR | 1 | common | NYSE | TWTR | closed |
| TWX | 2 | None | (unresolved) | 0 | — | — | — | — |
| WIN | 1 | None | (unresolved) | 0 | — | — | — | — |
| XLNX | 1 | NASDAQ | XLNX | 1 | common | NASDAQ | XLNX | closed |
| XOM | 1 | None | (unresolved) | 1 | common | NYSE | XOM | open |

## 4. Members per month (member-days, both families)

Static-reference months before 2019-07 carry the label **survivorship-biased: descriptive only, never a gate input**. The strict family starts on 2019-07-01 in M10A2 (it had no start boundary in M10A).

| Month | strict before | strict after | static before | static after | static label |
|---|---:|---:|---:|---:|---:|
| 2016-01 | 0 | 0 | 0 | 0 | label |
| 2016-02 | 0 | 0 | 0 | 0 | label |
| 2016-03 | 0 | 0 | 11 | 308 | label |
| 2016-04 | 0 | 0 | 21 | 588 | label |
| 2016-05 | 0 | 0 | 19 | 588 | label |
| 2016-06 | 0 | 0 | 2 | 616 | label |
| 2016-07 | 0 | 0 | 0 | 566 | label |
| 2016-08 | 0 | 0 | 0 | 667 | label |
| 2016-09 | 0 | 0 | 0 | 609 | label |
| 2016-10 | 0 | 0 | 0 | 609 | label |
| 2016-11 | 0 | 0 | 0 | 609 | label |
| 2016-12 | 0 | 0 | 0 | 609 | label |
| 2017-01 | 0 | 0 | 8 | 580 | label |
| 2017-02 | 0 | 0 | 19 | 551 | label |
| 2017-03 | 0 | 0 | 23 | 667 | label |
| 2017-04 | 0 | 0 | 19 | 551 | label |
| 2017-05 | 0 | 0 | 22 | 626 | label |
| 2017-06 | 0 | 0 | 22 | 617 | label |
| 2017-07 | 0 | 0 | 20 | 569 | label |
| 2017-08 | 0 | 0 | 23 | 652 | label |
| 2017-09 | 0 | 0 | 20 | 560 | label |
| 2017-10 | 0 | 0 | 22 | 616 | label |
| 2017-11 | 0 | 0 | 21 | 588 | label |
| 2017-12 | 0 | 0 | 20 | 560 | label |
| 2018-01 | 0 | 0 | 21 | 588 | label |
| 2018-02 | 0 | 0 | 19 | 532 | label |
| 2018-03 | 0 | 0 | 26 | 585 | label |
| 2018-04 | 0 | 0 | 42 | 585 | label |
| 2018-05 | 0 | 0 | 45 | 616 | label |
| 2018-06 | 0 | 0 | 48 | 588 | label |
| 2018-07 | 0 | 0 | 63 | 588 | label |
| 2018-08 | 0 | 0 | 69 | 644 | label |
| 2018-09 | 0 | 0 | 46 | 532 | label |
| 2018-10 | 0 | 0 | 46 | 644 | label |
| 2018-11 | 0 | 0 | 42 | 588 | label |
| 2018-12 | 0 | 0 | 38 | 532 | label |
| 2019-01 | 0 | 0 | 30 | 588 | label |
| 2019-02 | 0 | 0 | 19 | 532 | label |
| 2019-03 | 0 | 0 | 21 | 588 | label |
| 2019-04 | 0 | 0 | 21 | 588 | label |
| 2019-05 | 0 | 0 | 22 | 616 | label |
| 2019-06 | 0 | 0 | 20 | 560 | label |
| 2019-07 | 0 | 20 | 22 | 637 |  |
| 2019-08 | 0 | 429 | 22 | 638 |  |
| 2019-09 | 0 | 476 | 30 | 580 |  |
| 2019-10 | 151 | 565 | 197 | 667 |  |
| 2019-11 | 238 | 515 | 288 | 575 |  |
| 2019-12 | 252 | 525 | 315 | 588 |  |
| 2020-01 | 271 | 513 | 326 | 576 |  |
| 2020-02 | 247 | 476 | 285 | 525 |  |
| 2020-03 | 292 | 594 | 347 | 603 |  |
| 2020-04 | 273 | 547 | 351 | 547 |  |
| 2020-05 | 260 | 520 | 340 | 520 |  |
| 2020-06 | 303 | 572 | 398 | 572 |  |
| 2020-07 | 308 | 572 | 418 | 572 |  |
| 2020-08 | 294 | 546 | 399 | 546 |  |
| 2020-09 | 294 | 546 | 399 | 546 |  |
| 2020-10 | 308 | 572 | 418 | 572 |  |
| 2020-11 | 280 | 520 | 380 | 520 |  |
| 2020-12 | 308 | 572 | 418 | 572 |  |
| 2021-01 | 266 | 494 | 361 | 494 |  |
| 2021-02 | 266 | 494 | 361 | 494 |  |
| 2021-03 | 322 | 598 | 437 | 598 |  |
| 2021-04 | 294 | 546 | 399 | 546 |  |
| 2021-05 | 298 | 520 | 380 | 520 |  |
| 2021-06 | 317 | 572 | 405 | 572 |  |
| 2021-07 | 294 | 546 | 379 | 546 |  |
| 2021-08 | 329 | 572 | 418 | 572 |  |
| 2021-09 | 315 | 559 | 399 | 561 |  |
| 2021-10 | 315 | 567 | 399 | 567 |  |
| 2021-11 | 322 | 567 | 406 | 567 |  |
| 2021-12 | 352 | 594 | 440 | 594 |  |
| 2022-01 | 320 | 540 | 395 | 540 |  |
| 2022-02 | 308 | 504 | 357 | 504 |  |
| 2022-03 | 368 | 598 | 414 | 598 |  |
| 2022-04 | 320 | 520 | 360 | 520 |  |
| 2022-05 | 335 | 546 | 377 | 546 |  |
| 2022-06 | 338 | 546 | 380 | 546 |  |
| 2022-07 | 340 | 520 | 380 | 520 |  |
| 2022-08 | 391 | 598 | 437 | 598 |  |
| 2022-09 | 357 | 546 | 399 | 546 |  |
| 2022-10 | 343 | 524 | 366 | 524 |  |
| 2022-11 | 336 | 504 | 357 | 504 |  |
| 2022-12 | 318 | 504 | 339 | 504 |  |
| 2023-01 | 300 | 480 | 320 | 480 |  |
| 2023-02 | 285 | 456 | 304 | 456 |  |
| 2023-03 | 345 | 552 | 368 | 552 |  |
| 2023-04 | 285 | 456 | 304 | 456 |  |
| 2023-05 | 330 | 528 | 352 | 528 |  |
| 2023-06 | 315 | 485 | 336 | 485 |  |
| 2023-07 | 300 | 460 | 320 | 460 |  |
| 2023-08 | 345 | 529 | 368 | 529 |  |
| 2023-09 | 300 | 460 | 320 | 460 |  |
| 2023-10 | 333 | 495 | 344 | 495 |  |
| 2023-11 | 315 | 462 | 315 | 462 |  |
| 2023-12 | 316 | 440 | 316 | 440 |  |
| 2024-01 | 336 | 462 | 336 | 462 |  |
| 2024-02 | 320 | 440 | 320 | 440 |  |
| 2024-03 | 320 | 440 | 320 | 440 |  |
| 2024-04 | 352 | 484 | 352 | 484 |  |
| 2024-05 | 352 | 484 | 352 | 484 |  |
| 2024-06 | 304 | 418 | 304 | 418 |  |
| 2024-07 | 352 | 484 | 352 | 484 |  |
| 2024-08 | 352 | 484 | 352 | 484 |  |
| 2024-09 | 330 | 440 | 330 | 440 |  |
| 2024-10 | 391 | 506 | 391 | 506 |  |
| 2024-11 | 340 | 440 | 340 | 440 |  |
| 2024-12 | 357 | 462 | 357 | 462 |  |
| 2025-01 | 340 | 440 | 340 | 440 |  |
| 2025-02 | 323 | 418 | 323 | 418 |  |
| 2025-03 | 357 | 462 | 357 | 462 |  |
| 2025-04 | 357 | 462 | 357 | 462 |  |
| 2025-05 | 357 | 462 | 357 | 462 |  |
| 2025-06 | 340 | 440 | 340 | 440 |  |
| 2025-07 | 378 | 484 | 378 | 484 |  |
| 2025-08 | 378 | 462 | 378 | 462 |  |
| 2025-09 | 378 | 462 | 378 | 462 |  |
| 2025-10 | 414 | 506 | 414 | 506 |  |
| 2025-11 | 342 | 418 | 342 | 418 |  |

## 5. WP8 — option (b) counts: sample and full-market ESTIMATE

**Sample (VERIFIED, `option-b-counts-v1`, strict build, read-only, no request):** Form 25: 5, 25-NSE: 69,
8-A12B: 66 filings in 2016–2025 (140 in all; 135 on the 29 issuers with a common-stock segment); amendments:
8-A12B/A 4. Option (b) on the sample: 140 requests (1 per filing with a known primary document), one 6.5-hour
battery session.

**Full market (ESTIMATE, labelled; the filing counts are VERIFIED from the 40 SEC quarterly `master.idx` files
2016Q1–2025Q4, 40 requests, nothing stored):** filed 2016-01-01..2025-11-30 by 8,975 CIKs:

| Form | Filings |
|---|---:|
| 25 | 1,123 |
| 25-NSE | 17,716 |
| 8-A12B | 11,833 |
| amendments (25/A, 25-NSE/A, 8-A12B/A) | 12 / 206 / 995 |
| **originals in all** | **30,672** |

| Option (b) ESTIMATE (originals only) | SEC requests | Hours at 8/s | Sessions (6.5 h) | Hours at 2.38/s (measured cover rate) | Sessions |
|---|---:|---:|---:|---:|---:|
| 1 request per filing (primary document known from L2) | 30,672 | 1.1 | 1 | 3.6 | 1 |
| 2 requests per filing (index page first) | 61,344 | 2.1 | 1 | 7.2 | 2 |

Option (b) stays NOT implemented; the owner decides it after the full L1+L2 counts (Q-M10A2-5, confirmed 2026-12-16).

## After the independent review (2026-12-16)

Regenerated from the rebuilt sample (`B_LIVE_RUNS.md`, last section) with the same helper. Every after-column value
above is unchanged except: daily bar rows 112,663 and bar series 66 in the store (the two series of JCP's re-keyed
segment added; the superseded builds' series stay stored and unread), and JCP's class key `common` (was `common-of`,
review F2 / Q-M10A2-6). Symbol-sessions with bars of more than one issuer: still 0; bars after a security's end: still 0.
