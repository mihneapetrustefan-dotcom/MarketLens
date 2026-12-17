# Research store design (`research-store-v1`, Mission 09)

**Status:** implemented and TESTED on synthetic stores (M09 Part A). Exercised live on a 31-symbol sample in M09 Part B
(2026-12-09, `missions/M09_data_expansion_2026_12_08/evidence/B1_LIVE_SAMPLE.md` and `B2_VERDICTS.md`). It is **not
deployed** and has no scheduled run. The full backfill is owner-run after the merge (D1,
`missions/M09_data_expansion_2026_12_08/RUNBOOK_RESEARCH_BACKFILL.md`). Live vendor behaviour beyond the sample is
NOT VERIFIED.

The **production pipeline does not read this store** (A7). Mission M10 is its first consumer.

## 1. What it is

The research store is a local SQLite file, **outside the repository**:

| File | Purpose |
|---|---|
| `$env:USERPROFILE\Documents\marketlens\_research_store\research.db` | the full store (2016 onward, D4) |
| `$env:USERPROFILE\Documents\marketlens\_research_store\sample\research_sample.db` | the Part B samples |
| `$env:USERPROFILE\Documents\marketlens\_research_store\reports\` | the local data-quality reports (A6) |

It is backed up to the owner's USB drive (D2). It is **never published, never committed** and never copied into the
repository.

The code lives in `src/research_store/`. Two owner-run scripts use it: `scripts/research_backfill.py` (A5) and
`scripts/research_data_quality.py` (A6). No workflow runs either one.

### 1.1 Tables

All tables are **append-only**: triggers refuse `UPDATE` and `DELETE`. Fact rows are idempotent: each has a `fact_hash`
(UNIQUE) over its canonical fields, and is written with `INSERT OR IGNORE`. A changed vendor value is a **new row** beside
the old one, never an overwrite.

| Table | Content | `knowable_at` |
|---|---|---|
| `rs_store_meta` | the marker `quanonic-research-store` and the schema version | n/a |
| `rs_vendor_lags` | documented vendor publication lags (`vendor-lag-v1`) | n/a |
| `rs_securities` | asset master: CIK, symbol, name, security type and its basis, exchange, status, listing and delisting dates | fetch time (reference data, §2.3) |
| `rs_symbol_history` | symbol ↔ security key ↔ CIK ↔ vendor id, valid from/to | fetch time (reference data, §2.3) |
| `rs_bars_daily` | **raw** daily OHLCV per vendor and feed (`adjustment = 'raw'` is enforced), with a `vintage` | session close + vendor lag |
| `rs_corporate_actions` | splits and cash dividends: ex/record/pay dates, ratio or amount | 09:30 ET on the ex-date (`ex-date-open-v1`) |
| `rs_filings_8k` | 8-K and 8-K/A: accession, CIK, form, filed date, acceptance datetime, amended accession | the acceptance datetime (enforced by a CHECK) |
| `rs_filing_items` | item code → event type (`sec-8k-item-map-v1`; unknown codes stored as `unmapped`) | the acceptance datetime |
| `rs_earnings_events` | item 2.02 events (`earnings-from-8k-item-2.02-v1`), with pre-open / intraday / post-close / non-session-day timing in US/Eastern | the acceptance datetime |
| `rs_news_headlines` | Benzinga headline, summary, symbols, created/updated times, author, URL, id (D7) | `max(created_at, updated_at)` (O-M09-6) |
| `rs_universe_membership` | per date and security: member or not, the reason, the inputs used, the rule version | the cutoff the rule used (T−1 session) |
| `rs_ingestion_runs`, `rs_ingestion_checkpoints` | run events and per-window checkpoints (resume) | bookkeeping |
| `rs_data_quality` | scalar results of `research-data-quality-v1` | bookkeeping |

Every fact row carries `source`, `fetched_at` and `knowable_at`, all in UTC `YYYY-MM-DDTHH:MM:SSZ` (CHECK-enforced).

### 1.2 Who may write and read it

- **Writes** go only through `src/research_store/writer.py` (`ResearchStoreWriter`). The `rs_*` tables are declared
  in `src/data_access/table_owners.py` with that module as the owner.
- **Reads** go only through `src/research_store/reader.py` (`ResearchStoreReader`). It opens the file **read-only**
  (`mode=ro`) and checks the marker before any query.
- **Where a store may live** (`location.guard_store_path`): never inside a git working tree, never on a protected path,
  and always a `.db` file name. Both the writer and the reader refuse anything else.

## 2. Point-in-time rules

### 2.1 The `as_of(T)` contract

`ResearchStoreReader.as_of(T)` returns a view in which **every query returns only rows with `knowable_at <= T`**. This
holds for securities, symbol history, raw bars, corporate actions, filings, items, earnings events, headlines and
universe membership. When several versions of the same fact are knowable, the view returns the latest one: max
`knowable_at`, then insertion order. Tests plant future rows and check that none comes back (TESTED,
`tests/research_store/test_m09_store.py`).

### 2.2 Rules by source

| Source | Event time | `knowable_at` | Note |
|---|---|---|---|
| SEC EDGAR | the acceptance datetime | the acceptance datetime | an 8-K/A keeps its own time; it never back-dates the original (`same-cik-same-period-v1` link) |
| Daily bars | the session | session close + `vendor-lag-v1` lag (Alpaca: 1 hour, conservative, NOT VERIFIED) | a **revision** (new values for a stored session) is knowable no earlier than its `fetched_at` |
| Corporate actions | the ex-date | 09:30 ET on the ex-date | announcement dates are not available from the vendor; ex-date open is conservative for split adjustment |
| News | `created_at` | `max(created_at, updated_at)` | the stored text is the version as of `updated_at`; dating it at `created_at` would be a look-ahead (O-M09-6, OWNER DECISION: keep) |
| Universe | date T | uses only data knowable at the close of session T−1 plus the bar lag | names that later delisted stay in for the dates they qualified, **if the asset master still lists them** (§2.3) |

Three rules added in Part B, from the live sample:

- **Zero-volume bars are not trades** (`zero-volume-not-a-trade`). After trading stops, the vendor returns
  carry-forward bars (volume 0, the previous close). `universe-v1` ignores them as a price, a prior close or a window
  bar (TESTED).
- **News windows** (`news-window-v2`). A date-only `end` is exclusive at the vendor, so the connector sends the next
  day's midnight UTC; a date-only `start` becomes that day's midnight UTC (TESTED). Before the fix, every month window
  lost its last day.
- **Symbol mapping (`asof`).** The bars connector sends no `asof`, so the vendor maps the symbol as of the current day.
  For a reused ticker the series can splice two companies (measured for `S` and `SHLD`). `universe-v1` excludes a
  symbol only when two vendor securities hold it (`ambiguous-symbol`). The vendor's symbol intervals carry no dates and
  the asset master lacks most delisted companies, so when one current security holds a reused ticker, the earlier
  company's bars are attributed to it (NOT guarded in `universe-v1`; B5 correction after the independent review).
  Research code must not use the series of a reused ticker. Per-security `asof` requests and a universe guard are owner
  question O-M09-15.

### 2.3 The one named relaxation: static reference data (O-M09-1, OWNER DECISION: `static-reference`)

Security type, listing exchange and symbol intervals come from reference files fetched **today**. A strict reading would
know nothing about them before the fetch date, so the past universe would be empty. `universe-v1` therefore has two modes:

- `static-reference`, the default: these attributes are treated as time-invariant.
- `strict`: only reference rows knowable at the cutoff are used.

At gate G1 the owner chose `static-reference`. Every membership row records its mode (`inputs.classification_mode`).
`ResearchStoreReader.static_reference()` is the only read that ignores `knowable_at`, and it is documented as reference
data, not point-in-time.

**The bounds of the relaxation.** The owner's G1 decision covers the first three attributes below. The fourth was added
in Part B, after G1 (C-34), and is **pending owner question O-M09-18** (B5 correction after the independent review). The
relaxation covers these four attributes and nothing else:

1. the security type and its basis (`security-type-rules-v1`);
2. the listing exchange;
3. the symbol ↔ security intervals;
4. *(pending O-M09-18)* the CIK link of an **active** security by its exact **current** ticker in SEC symbology
   (`sec-current-ticker-v1`), and only when one CIK holds that ticker. An older symbol of the same security is never
   used, and an inactive security is never linked this way, because a ticker may since have been reused. An SEC 8-K
   confirms a registrant, not common stock (O-M09-18).

Those attributes may only **exclude** a security or **link** it to a CIK. They never supply a price, a volume, a date
or an event:

- prices, volumes, corporate actions, SEC filings and headlines stay strictly point-in-time (§2.1, §2.2);
- the SEC confirmation of an `uncertain` type uses only 8-Ks accepted before the cutoff;
- SEC symbology rows are never a second holder of a symbol, so they never make a vendor symbol ambiguous.

**What the relaxation costs: survivorship** (measured in Part B, `B2_VERDICTS.md` §2, owner question O-M09-13):

- the vendor asset master misses most delisted names: 8 of the sample's 10 delisted or reorganised names. A missing
  name is never evaluated;
- today's exchange label of a delisted name is mostly `OTC` (10,503 of 10,925 inactive common stocks), so it is excluded
  as `exchange-not-allowed` even on dates when it was listed.

`universe-v1` in this mode is therefore **survivorship-biased**. Every research result that uses it must say so,
until a point-in-time listing history replaces the static attributes (a new rule version, never a rewrite of v1).

### 2.4 Adjusted prices are derived on read, never stored

`AsOfView.adjusted_bars(symbol, mode="split"|"all")` adjusts raw bars **with the corporate actions knowable at the
view's cutoff**. A split announced after T therefore never adjusts a bar read as of T. An action that cannot be applied
(a split without positive rates, a dividend without a previous close or not below it) is listed in `issues`. It is
**never imputed**. No adjusted price is ever written to the store.

### 2.5 No imputation

Missing sessions, unmapped items, uncertain security types and unresolved amendments are **stored or reported with a
named reason**. They are never filled in:

- items: `unmapped`;
- security types: `uncertain` / `security-type-rules-v1:no-type-keyword`, excluded from the universe;
- amendments: `unresolved:no-original-in-store`.

The data-quality report (§4) counts them.

## 3. Licensing and publication boundary (D2, D3, D7)

| Decision | What it means for the store |
|---|---|
| **D2:** local research store, never published | It sits outside the repository. `.gitignore` lists `_research_store/`, `research.db`, `research_sample.db` and `_m09_realdata/`. The location guard refuses any path inside a git working tree. `db_publication.py` refuses any path under `_research_store` **and** any file that carries the marker, whatever its name (TESTED, `tests/safety/test_m09_research_store_guards.py`). |
| **D3:** the repository is public; the published production database is encrypted | The research store is **not** the production database and is not published at all, encrypted or not. Encryption (`db-publication-v2`) protects the production asset only. |
| **D7:** Benzinga headlines only, no article body | `rs_news_headlines` has **no column** for an article body. The connector requests `include_content=false`. Logs carry counts only: never a headline, a summary, a key or the SEC contact e-mail (TESTED). |

The guards also check that:

- the public dashboard and the owner-view builders never import or name the store;
- no workflow names the store or the vendor keys;
- only three modules import `src.research_store`: `src/pipeline/db_publication.py` (for the refusal only) and the two
  owner-run scripts.

A new importer fails `test_m09_research_store_guards` until it is added to the test's allow-list **deliberately**,
with a reason, in a reviewed change.

The secrets (`alpaca.env`, `sec_contact.env`) are read at runtime from
`$env:USERPROFILE\Documents\marketlens\_secrets\`. They are never logged. A missing secret names the **variable** only.

## 4. Data quality (`research-data-quality-v1`)

`scripts/research_data_quality.py` writes a Markdown and a JSON report to `_research_store\reports\`, and the scalar
results to `rs_data_quality`. The report holds **counts and rates only**. It covers:

- coverage per source and year;
- the delisted share of the universe per year;
- missing sessions and gaps;
- duplicates and revisions;
- point-in-time violations (expected 0; exit code 3 if any);
- raw jumps without a recorded split (ratio ≥ 1.8);
- symbol-mapping failures;
- the 8-K item distribution per year;
- headline coverage per symbol;
- the delay from SEC acceptance to the first Benzinga headline for item 2.02 events (`sec-benzinga-match-v1`, window
  −24 h / +72 h).

It never leaves the owner's machine. What the owner sends the architect is listed in the backfill runbook.

## 5. How M10 will read it

M10 is the first consumer. The rules it must follow:

1. **Open the store only through `ResearchStoreReader`**, and do every research read through `as_of(T)`, with T the
   decision cutoff. Use `static_reference()` only for the attributes named in §2.3, and only in the mode the owner
   chose under O-M09-1.
2. **Universe:** `as_of(T).universe(date, "universe-v1")`. The rule version is part of the query. A changed rule is a
   new version (`universe-v2`) beside v1, never a rewrite.
3. **Prices:** `as_of(T).adjusted_bars(symbol, mode=...)` for features, and raw bars for labels. Labels and outcomes
   only evaluate (CLAUDE.md, point-in-time always). An outcome window must start after the feature cutoff.
4. **Events:** `as_of(T).earnings_events()` and `filing_items()`; headlines via `as_of(T).headlines(...)`.
5. **New code that imports the store** is research code, outside the production stages. It is added to the guard
   test's allow-list in a reviewed change. A production stage never imports it: the production pipeline does not ingest
   M09 data (§2.5 of the M09 prompt).
6. **Never write** from M10 analysis code. Derived datasets go to their own versioned outputs. Only the writer may write
   the `rs_*` tables, and only for ingestion.
7. **Mandatory baselines** apply to any model built on this data. Synthetic-fixture success is not evidence of
   real-market value.

## 6. Vendor documentation read

| Page | Used for | Read |
|---|---|---|
| https://docs.alpaca.markets/reference/stockbars | bars parameters: `asof` (default: the current day; `-` skips mapping), `feed` (`iex`, `otc`, `sip`, `boats`; default `sip`), `limit` ≤ 10,000 over all symbols, `adjustment` (`raw` … `all`) | 2026-12-09 (Part B); `alpaca.py` cites a first reading on 2026-12-08 |
| https://docs.alpaca.markets/docs/historical-stock-data-1 | historical stock data, feeds | 2026-12-09 |
| https://docs.alpaca.markets/docs/about-market-data-api | plans: Basic has history "since 2016" and a 15-minute delay; 200 historical calls a minute (the store's limiter uses 150) | 2026-12-09 |
| https://docs.alpaca.markets/reference/news-3 | news parameters: `limit` ≤ 50, `include_content`, `page_token`, `sort`. History depth is not stated; measured: from 2026-04-29 (O-M09-14) | 2026-12-09 |
| https://docs.alpaca.markets/reference/corporateactions-1 | corporate-action types (spin-offs and mergers included, not requested by v1: O-M09-16), `limit` ≤ 1,000 | 2026-12-09 |
| https://docs.alpaca.markets/reference/get-v2-assets-1 | asset master: all statuses by default (active and inactive) | 2026-12-09 |

The two documentation pages conflict on whether historical SIP data needs a subscription. On the account used, SIP
daily bars from 2016 were returned (VERIFIED, Part B). SEC EDGAR endpoints (`master.idx`, `.hdr.sgml`, submissions
JSON) are listed in `sec_edgar.py` (8 requests a second, declared User-Agent).

## 7. Open questions that touch the store

- O-M09-1: universe classification mode. OWNER DECISION at G1: `static-reference` (§2.3).
- O-M09-5: the SEC backfill path. Measured in Part B: 4.85×, below the 5× rule, so A2.1 stays (`B1_LIVE_SAMPLE.md`).
- O-M09-6: the news `knowable_at` rule. OWNER DECISION at G1: keep `max(created_at, updated_at)`.
- O-M09-12: SEC submissions for incremental updates (M10).
- O-M09-13: survivorship in the security master (§2.3).
- O-M09-14: news history from 2026-04-29 only (D7 not achievable from this source).
- O-M09-15: per-security `asof` requests for reused tickers, and a universe guard against attributing an earlier
  company's bars to a ticker's current holder.
- O-M09-16: spin-offs and mergers in the corporate actions.
- O-M09-17: how universe membership is stored (every evaluated security per session today).
- O-M09-18: the `sec-current-ticker-v1` CIK link (added after G1) and what SEC confirmation proves.

See `missions/M09_data_expansion_2026_12_08/OWNER_QUESTIONS.md`.

## 8. `research-store-v2` (Mission M10A, 2026-12-13; implemented, not deployed, not run on real data)

M10A adds 17 tables **beside** the v1 tables (additive, idempotent migration `writer.migrate_v2()`; no v1 row is
changed). Same rules as v1: one writer, content-hashed facts with `INSERT OR IGNORE`, `knowable_at` on every fact,
as-of reads (`reader_v2.ResearchStoreReaderV2.as_of_v2(T)`), local only, never published.

| Area | Tables | Rule versions |
|---|---|---|
| Listing evidence (SEC) | `rs_sec_filing_index`, `rs_listing_events`, `rs_sec_cover_facts` | `start-cluster-v1`, `delisting-corroborated-v1`, `exchange-move-v1` |
| Security master and links | `rs_security_master_v2`, `rs_ticker_intervals_v2` | `security-master-v2`, `class-key-v1`, `link-confidence-v1` (sec-tagged > vendor-asof > name-match > unresolved) |
| Prices and actions | `rs_bars_daily_v2`, `rs_bars_minute`, `rs_bar_validation`, `rs_corporate_actions_v2`, `rs_bars_scope_marks` | `bar-validation-v1`, `return-convention-v1`, `delisting-return-v1`; v1 bars are marked `bars-v1-unscoped` and never read by a v2 engine |
| Events | `rs_filing_documents` | `subtype-rules-v1`, `decision-time-v1`, `entry-variants-v1`, `exchange-calendar-v1` |
| Universe | `rs_universe_v2_members`, `rs_universe_v2_counts` | `universe-v2` (modes `strict` and `static-reference`) |
| Seal and pre-registration | `rs_holdout_seal`, `rs_unseal_log`, `rs_prereg_registry`, `rs_variant_registry` | `holdout-seal-m10-v1`, `holdout-horizon-v1`, `prereg-m10b-v1` |

**The holdout seal (E9).** Development 2016-01-01..2025-11-30; holdout 2025-12-01..2026-11-30; nothing after
2026-11-30 is used. Every v2 reader path that returns prices or outcomes calls `holdout.guard_range` and refuses a
holdout date unless the run context carries a valid unseal: one `rs_unseal_log` row for the exact pre-registration
hash, written only by `scripts/research_unseal_holdout.py` (one unseal per hash). The v1 reader is sealed as well.
Since the M10A B3 review: text dates must be canonical `YYYY-MM-DD` (another form is refused, because SQL compares
the text); the bar and minute paths check every returned row again (`holdout.guard_rows`); corporate actions v2 are
returned only up to the readable period (by effective date); universe inputs (prior close, dollar volume) are
sealed by date in v1 and v2. The v1 bar paths used by the M09 tools still return bars after 2026-11-30 (never
read by an M10 engine, which refuses v1 bars); recorded in the technical debt register.
Data-quality reports show the holdout as **one count** with no outcome (`research-data-quality-v2`).

**Engines.** `event-study-v2` (`EVENT_STUDY_V2_SPEC.md`) and `backtest-v2` (IBKR Tiered costs `ibkr-tiered-v1`,
`slippage-v1` and the 2x stress, `capital-rules-draft-v1`, `exit-rules-v1`) read only through the sealed v2 reader;
`prereg.check_run` refuses a sample run on the full store, a development run without the recorded pre-registration
hash, and a holdout run without the unseal. The Stage B gate (`stage-gate-e11-v1`) applies E11 and the E12 kill rule.

**Local owner view.** `scripts/research_owner_view.py` writes the counts-only `research-owner-section-v1` JSON next to
the owner view; `scripts/build_owner_dashboard.py` renders it as "Research (local)" without opening the store. The
public dashboard never reads it (`tests/safety/test_m10a_research_guards.py`).

Operation: `missions/M10A_research_framework_2026_12_13/RUNBOOK_RESEARCH_BACKFILL.md`. Request estimates and the
security-master cost design: `SECURITY_MASTER_V2_DESIGN.md`.

## 9. `research-store-v3` (Mission M10A2, 2026-12-15; implemented, not deployed, not run on real data)

An additive migration beside v1 and v2 (`schema_v3.py`, run on open by the writer): seven append-only tables for the
class-aware listing evidence — per-class cover facts (`dei-cover-v2`), `security-master-v3` segments and their symbol
and exchange histories, `bars-window-v2` series (scope `bars-v3-segment`), `bar-validation-v2`, and `universe-v3`
members and counts by family (strict = primary, static-reference = secondary). No v1 or v2 table changes; the raw facts
of the steps allowed on `main` meanwhile (the 8-K step, listing forms `index,submissions`, `alpaca-actions-v2`) are
read, never rewritten.

**Superseded (outputs kept, refused by the v3 engines):** `dei-cover-v1`, `security-master-v2`, `bars-v2-asof`,
`bar-validation-v1`, `universe-v2`, `subtype-scope-v2`; the backfill CLI refuses their steps before any request.
**Seals:** `evidence-seal-v1` (the master reads SEC evidence knowable by 2025-11-30 only, unless unsealed) and the
hardened holdout date parsing `seal-date-ny-max-v1`. **Engines:** the event study and backtest read
`bars-v3-segment` bars and universe-v3 only (`engine_runner.require_v3_build`); the Stage B gate is
`stage-gate-e11-v2`. **Reports:** `research-evidence-v3` and `option-b-counts-v1`
(`scripts/research_data_quality.py --report v3|option-b`; read-only, counts only).

Design: `SECURITY_MASTER_V3_DESIGN.md`. Operation: `missions/M10A2_listing_evidence_2026_12_15/RUNBOOK_RESEARCH_BACKFILL_V3.md`.
