# Research store design (`research-store-v1`, Mission 09)

**Status:** implemented and TESTED on synthetic stores (M09 Part A). It is **not deployed** and has no scheduled run.
The full backfill is owner-run after the merge (D1, `missions/M09_data_expansion_2026_12_08/RUNBOOK_RESEARCH_BACKFILL.md`).
Live vendor behaviour is NOT VERIFIED until the Part B samples.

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
| News | `created_at` | `max(created_at, updated_at)` | the stored text is the version as of `updated_at`; dating it at `created_at` would be a look-ahead (O-M09-6) |
| Universe | date T | uses only data knowable at the close of session T−1 plus the bar lag | names that later delisted stay in for the dates they qualified |

### 2.3 The one named relaxation: static reference data

Security type, listing exchange and symbol intervals come from reference files fetched **today**. A strict reading would
know nothing about them before the fetch date, so the past universe would be empty. `universe-v1` therefore has two modes:

- `static-reference`, the default: these attributes are treated as time-invariant.
- `strict`: only reference rows knowable at the cutoff are used.

Prices, volumes and SEC filings are always strictly point-in-time. The mode is stored in each membership row's inputs.
The owner decides the mode (**O-M09-1**, OWNER DECISION pending). `ResearchStoreReader.static_reference()` is the only
read that ignores `knowable_at`, and it is documented as reference data, not point-in-time.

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

## 6. Open questions that touch the store

- O-M09-1: universe classification mode (blocks M10 use of the universe).
- O-M09-5: the SEC backfill path (decided in B3 after the Part B measurements).
- O-M09-6: the news `knowable_at` rule (information; already conservative).

See `missions/M09_data_expansion_2026_12_08/OWNER_QUESTIONS.md`.
