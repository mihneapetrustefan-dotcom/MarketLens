# Security master v2 — design, endpoints and request counts (M10A A2)

Status: **implemented, not run on real data** (Part A is offline; no SEC or Alpaca call was made).
Code: `src/research_store/sec_listing.py`, `src/research_store/security_master.py`; reader
paths in `src/research_store/reader_v2.py`. Tests: `tests/research_store/test_m10a_security_master.py`.
Rule labels below are stored on every derived row.

## 1. Why

`universe-v1` (M09) linked a CIK to a symbol through the SEC *current* ticker file
(`sec-current-ticker-v1`). A company delisted before the fetch has no current ticker, and a
reused ticker points to its *current* owner, so the M09 universe was survivorship-biased for
any date in the past. `security-master-v2` reconstructs, from SEC filings, **when each class
of each issuer was listed, on which exchange, under which symbol**, with the time each fact
became knowable.

## 2. Evidence (SEC, public, no key)

| Phase | Endpoint | Gives | Knowable at |
|---|---|---|---|
| L1 `sec-listing-index` | `https://www.sec.gov/Archives/edgar/full-index/{YYYY}/QTR{n}/master.idx` | every 8-A12B, CERT\*, 25-NSE, 25, 15-12B/15-12G/15-15D (and /A) since 1996, and 10-K/10-Q since 2019-06-15; conformed company name at filing time | end of the filing date, US/Eastern (`sec-filed-date-eod-v1`, conservative) |
| L2 `sec-listing-submissions` | `https://data.sec.gov/submissions/CIK##########.json` (+ `submissions/CIK##########-submissions-NNN.json` pages only when they can hold filings since 1996) | exact `acceptanceDateTime` (true UTC, measured in M09), `primaryDocument`, `fileNumber` | the acceptance (`sec-acceptance`) |
| L3 `sec-cover` | `https://www.sec.gov/Archives/edgar/data/{cik}/{accession-no-dashes}/R1.htm`, fallback the inline-XBRL primary document | dei `Security12bTitle`, `TradingSymbol`, `SecurityExchangeName`, per class (`dei-cover-v1`) | the filing's knowable time (L2 acceptance, else filed-date EOD) |
| reused (M09) | `rs_filings_8k` + `rs_filing_items` item 3.01 | delisting notices (bankruptcy, non-compliance) | the 8-K acceptance |

The reader keeps, per accession, the earliest-knowable version (L2 exact acceptance beats the
L1 end-of-day row; both are true). The quality report counts rows whose acceptance is after
the filed-date end of day (expected: 0).

Form roles (`listing-forms-v1`): 8-A12B = listing start; CERT\* = exchange certification
(CERTNYS→NYSE, CERTNAS→NASDAQ, CERTAMX→AMEX, CERTARCA/CERTPAC→ARCA, CERTBATS→BATS; others →
OTHER); 25-NSE = delisting filed by the exchange (exchange named by its filer name,
`exchange-filer-name-v1`); 25 = the issuer's voluntary delisting; 15-\* = registration
termination. Amendments (`/A`) are stored and never open or close a segment.
Effective dates (`listing-effective-v1`): filing date, except Form 25/25-NSE = filing date + 10 days.

**NOT VERIFIED** (checked on the Part B sample, owner question Q-M10A-3): the CERT\* form-type
list and their exchange mapping; the Form 25 10-day effectiveness rule (17 CFR 240.12d2-2(d));
that `R1.htm` is the cover page for 10-K/10-Q since 2019; the dei `SecurityExchangeName` value list.

## 3. Rules

* **Segments** are half-open `[listed_from, listed_to)`; `None` = unknown start before the
  evidence window / still listed.
* `start-cluster-v1`: an 8-A12B and a CERT\* within 30 days are one start; knowable when the last member is.
* `delisting-corroborated-v1`: a Form 25/25-NSE closes a segment on its effective date only if
  corroborated by a 15-\* filed within [−30, +120] days, an 8-K item 3.01 within [−90, +10] days,
  or **trading cessation** (no v2 bar in the 5 sessions from the effective date, bars present
  before; available after the bars-v2 step, then the master is rebuilt — no request). The close
  is knowable at the earliest corroboration. Uncorroborated Form 25s (typically notes or
  preferred classes) close nothing and are counted.
* `exchange-move-v1`: a start on another exchange while listed closes the segment on the new
  start date and opens the next; a Form 25 within ±60 days of the move is consumed.
* Never-tagged issuers (listed before 1996): a corroborated delisting proves an earlier listing
  (`listed-before-evidence`, knowable only at the corroboration); a dei cover naming an allowed
  exchange opens `dei-cover-pre-evidence` from its own knowable time.
* `class-key-v1`: `primary`, unless the dei cover shows several common-stock classes on an
  allowed exchange; then one security per class title (`multi-class-shared-interval`, owner question).
* Security type: from the dei class title (`security-type-rules-v1` keywords); none →
  `uncertain` (excluded by universe-v2).

## 4. Ticker links and confidence (`link-confidence-v1`)

| Class | Source | Allowed by default |
|---|---|---|
| `sec-tagged` | dei `TradingSymbol` on the issuer's own filing; a run of one symbol ends at the next filing with another | yes |
| `vendor-asof` | a candidate symbol whose Alpaca bars fetched with `asof` = the last listed day fit the SEC segment (A3 checks) | yes |
| `name-match` | a unique vendor asset whose normalized name equals the SEC conformed name; unvalidated | **no** |
| `unresolved` | nothing | **no** |

Candidates for `vendor-asof` (`link_candidates`): the SEC current ticker of a still-listed
security (the M09 `sec-current-ticker-v1` data, now only a *candidate*), merger acquiree
symbols whose vendor effective date is within 10 days of a corroborated delisting, and unique
name matches. This replaces `sec-current-ticker-v1` as a link rule.

## 5. Modes

* **`strict`**: every master and link row is knowable when its evidence was (versioned rows:
  open, exchange known, type known, close). Only `sec-tagged` links. Before the dei cover era
  (2019) strict mode has no links, so the strict universe is nearly empty before 2019
  (owner question Q-M10A-5).
* **`static-reference`** (a named relaxation, as in M09 O-M09-1): the final state of each
  segment, knowable at build time, read only through `static_security_master` /
  `static_ticker_intervals` (labelled REFERENCE DATA, NOT POINT-IN-TIME). Vendor reference
  data (asset type/exchange, `vendor-asof` links) is allowed. Prices and filings still go
  through as-of reads; membership at T still needs the segment to cover T−1.

## 6. Request counts (estimates, Part A; to be replaced by measured counts in Part B)

SEC limit honoured: 8 requests/s (the SEC maximum is 10/s), declared User-Agent contact.

| Step | Requests | Basis of the estimate | Time at 8/s |
|---|---:|---|---:|
| L1 quarter indexes 1996Q1–2026Q4 | 124 | one per quarter (≈ 3 GB downloaded in total, NOT VERIFIED) | < 1 min + download |
| L2 submissions | ≈ 18,000–26,000 | ≈ 12,000–20,000 candidate CIKs × ≈ 1.3 pages (measured from L1 before L2 runs) | 0.6–0.9 h |
| L3 cover pages | ≈ 58,000 | ≈ 53,000 selected 10-K/10-Q (`cover-selection-v1`) + ≈ 10 % primary-document fallbacks | ≈ 2.0 h |
| **Security master total** | **≈ 76,000–84,000** | below the 250,000 owner threshold | **≈ 2.6–2.9 h** |
| (separate) E6 subtype documents | ≈ 165,000 | 8-Ks with items 5.02/1.01/2.01 2016–2026 of linked allowed-exchange issuers | ≈ 5.7 h |

The build itself (`security-master-build`) makes **no request**; it reads the store.
`--plan` prints these numbers from the store's actual counts once L1 has run.

## 7. Point-in-time tests (TESTED, synthetic)

Acquisition delisting (25-NSE + 15-12B), bankruptcy (8-K 3.01 + 25-NSE), voluntary Form 25,
exchange move, uncorroborated Form 25, trading cessation, never-tagged company (delisting
proof; dei cover), rename (two `sec-tagged` runs), reused ticker (two securities, disjoint
intervals), multi-class issuer, strict-mode versioned rows read as of three cutoffs with a
planted future delisting.
