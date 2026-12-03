# Data provenance and source catalog

> Canonical page for: data providers, collection mechanisms, provenance, timestamp semantics, source
> credibility, prices, corporate actions, calendars, limitations and licensing notes.
> Provider statements are quoted from module docstrings with the date the module itself gives; no
> provider guarantee is added here. Configuration of credentials: [CONFIGURATION_AND_INTEGRATIONS.md](CONFIGURATION_AND_INTEGRATIONS.md).

## 1. Source catalogue

| Source | Data | Module | Credential (name only) | Used by | Status |
|---|---|---|---|---|---|
| RSS feeds | Headlines, summaries, links | `src/rss_collector.py`, feeds in `src/sources.py` (13 feeds: 7 stocks, 3 crypto, 3 BVB) | none | `run_daily.py` | SCHEDULED |
| Finnhub company news | Company news | `src/finnhub_news_collector.py` | `FINNHUB_API_KEY` | `run_daily.py` (no-op without key) | SCHEDULED, optional |
| Alpha Vantage `NEWS_SENTIMENT` | News with sentiment | `src/alpha_vantage_news_collector.py` | `ALPHA_VANTAGE_API_KEY` | `run_daily.py` (no-op without key) | SCHEDULED, optional |
| Google News RSS search | Historical backfill | `src/google_news_sources.py` | none | `run_weekly_backfill.py` | MANUAL (no workflow) |
| FRED | Macroeconomic indicators | `src/fred_connector.py` | `FRED_API_KEY` | dashboard | SCHEDULED, optional |
| yfinance | Dashboard prices, legacy risk score | `src/market_data.py` | none | dashboard | SCHEDULED; flagged by the Phase 6 audit as an unofficial scraping library |
| Polygon.io ("rebranded 'Massive' as of October 2025" per module) | Daily and minute aggregates, adjusted | `src/impact/polygon_connector.py`, `scripts/cache_price_candles.py` | `POLYGON_API_KEY` | price cache (stage 4) | SCHEDULED (Sunday) |
| IBKR Client Portal Web API | Account, contracts, snapshots, quotes | `src/execution/adapters/ibkr/transport.py`, `src/marketdata/quotes.py`, `src/capture/` | gateway login (no stored password) | capture, market-data service, IBKR CLI | LOCAL, currently not running |
| Federal Reserve calendar | FOMC meeting dates | `src/economic_calendar.py` (hard-coded table, "verified August 2026") | none | dashboard | SCHEDULED; manual maintenance |
| Curated registries | Companies, tickers, sectors, sources | `src/company_registry.py`, `ticker_registry.py`, `sector_registry.py`, `source_credibility.py` | none | detection, entity resolution, Phase 1 tables | SCHEDULED |

## 2. Collection mechanisms and provenance

* **News** enters through `run_daily.py` into the legacy `articles` table, then is synced into the
  canonical `news_articles` (`scripts/migrate_news_to_canonical.py`, TD-02). Archived rows move to
  `data/archives/*.jsonl.gz` and remain readable by `populate_events.py`.
* **Events** carry their supporting articles in `event_evidence`/`article_event_links`; canonical
  events carry report membership in `canonical_event_reports` and fusion decisions in
  `fusion_decisions`. Provenance of a fused claim is therefore traceable back to article rows.
* **Prices** carry `source`, `fetched_at` and the request in `price_cache_requests`; vintage checks
  in `price_cache_vintage_checks`; new-basis bars after a break in `price_candle_vintages`.
* **Research artifacts** carry provenance tables: `remediation_source_inventory`,
  `remediation_feature_provenance`, `remediation_label_provenance` (TD-29/30 artifact);
  `t7_input_provenance`, `t7_derivation_provenance` (T7); `recovery_provenance`,
  `corpus_versions`, `research_snapshots` (corpus v2); `baseline_run` (`pit-baseline-v1`).
* **Every `v2` outcome row and every PIT label carries an `inputs_digest`.** [REPORTED: quant engine report]

## 3. Timestamp semantics

| Timestamp | Meaning | Caveat |
|---|---|---|
| Article publication time | As reported by the source | Source-dependent precision |
| Collection / ingestion time | When MarketLens collected the article | **TD-35 (disclosure): 78 % of the news behind the news/sentiment features was collected after the observation cutoff; no V4 observation is platform-realistic at its cutoff.** **TD-36: `events.ingestion_time` was never populated** — repaired for new extraction in local code; historical NULLs remain (backfill not authorised). [REPORTED] |
| Event time / cutoff | Information cutoff C used by labels and features | Unknown-time events are guarded in identity (`src/events/identity.py`) |
| Candle stamp | Polygon `t` = **start** of the aggregate window; US day bar = New York midnight | Not the time the values were known — see `pit-availability-v1` |
| Candle availability | close: scheduled close (16:00 ET / 13:00 early close) + 15 min; volume: 20:00 ET + 15 min; crypto: stamp + 24 h; minute bar: stamp + 1 min | `src/marketdata/candle_availability.py`; unresolvable → `None` = never known |
| `fetched_at` | When the cache fetched the bar | A bar fetched before its session's close is a partial snapshot, not an official close |
| `resolved_at` | When a PIT label became resolvable | Used to purge training rows at fold boundaries |

Full rules: [POINT_IN_TIME_METHODOLOGY.md](POINT_IN_TIME_METHODOLOGY.md).

## 4. Source credibility

`src/source_credibility.py` is, in its own words, a "TRANSPARENT CLASSIFICATION of source TYPE …
not a 'fake news detector'". It is informational only and **not wired into `ConfidenceEngine` or
`RecommendationEngine`**. Fusion's independent-source counting (`src/fusion/corroboration.py`) is the
mechanism that affects canonical-event confidence. TD-18 (open) records that event confidence spends
10 % of its weight on a dimension it cannot know. [VERIFIED/REPORTED]

## 5. Prices and corporate actions

* Polygon daily bars are requested with `adjusted=true`; both `close` and `adjusted_close` hold the
  close adjusted for splits known **on the day of the fetch**. There is no unadjusted series.
* Rows are written with `INSERT OR IGNORE` and never overwritten, so a later split creates a
  mixed-basis series. `price-basis-v1` (`src/marketdata/price_basis.py`) treats a recorded
  `consistent = 0` vintage check as a **basis break**; prices across a break are never combined; a
  leg with unknown `fetched_at` is treated as crossing (fail closed). Suspected breaks are reported,
  never acted on. **No price is adjusted; re-basing is an owner decision.** [VERIFIED]
* SPY is the benchmark leg and is vintage-checked in local code (it was not before 2026-11-13).
* TD-25: SPY minute data returns HTTP 403 from Polygon on every full pipeline run (open). [REPORTED]

## 6. Market calendars

* `src/marketdata/calendar.py` — US equity (NYSE) session calendar with early closes, holiday table
  cached per year (2026-11-13 performance fix).
* `src/backtest/calendar.py` — sessions derived from data (`cal-derived-v1`).
* `src/research/td29_td30_verifier.py` — independent explicit NYSE table ending **2026-12-31**
  (TD-33, maintenance needed before 2027). [REPORTED]

## 7. Limitations and licensing notes

| Topic | Fact | Evidence |
|---|---|---|
| Polygon free tier | "5 requests/minute, end-of-day + 15-minute-delayed data" — as stated in the module docstring, "verified August 2026" | REPORTED (docstring); not re-checked |
| IBKR market data | Paper account receives delayed data; real-time via the API needs paid snapshot access; per-exchange caps described by IBKR support | REPORTED (`docs/evidence/`, project memory); account details intentionally omitted |
| yfinance | Unofficial; acceptable for display, not for event studies | REPORTED (Phase 6 audit in docstring) |
| BVB | Registries recognise BVB instruments; no candles and no verified close-time rule → excluded from PIT labels | VERIFIED |
| Crypto | Studied on the legacy path; excluded from `pit-session-v1` | VERIFIED |
| Redistribution | No licence review of redistributing provider data (e.g. on the public dashboard) is recorded | NOT VERIFIED |

## 8. M03 provenance changes (2026-11-20/29)

**Status: implemented locally, committed only locally, not deployed.** Verification: hermetic test modules run in a disposable copy (`TESTED`) and static checks; results in [`docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md`](missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md). Nothing here ran against a real or protected database, a broker or the network, and no workflow selects a new version.

**Default (record more, change no stored value):**

* Every news article now carries `provider` (who delivered it: `rss`, `google_news`, `finnhub`,
  `alpha_vantage`), `publisher` (who wrote it — for Google News the item's `<source>` element, not the search
  query) and `channel` (`rss:<feed>`, `google_news_search:<query>`, `finnhub:company-news:<ticker>`, …). Legacy
  rows keep NULL (unknown, never guessed). QB-023, QB-027.
* Each collector retries a failed fetch a bounded number of times (`RETRY_ATTEMPTS=3`, backoff 2 s doubling, cap
  30 s) and records one outcome per source per run (`ok` / `empty` / `error`, attempts, error text) in
  `news_fetch_outcomes`. A feedparser "bozo" feed with no entries counts as a failure, not as "no news". QB-026.
* An article without a URL is refused with the reason `missing_url` and recorded in `article_ingest_refusals`
  (it used to be stored once as `url=''` and every later one vanished). QB-022.
* Entity links written by `scripts/backfill_article_entities.py` record when they were first produced, the
  resolver version and a digest of the registry used (`article_entity_link_provenance`). QB-037.
* Price fetches return their outcome: a 403 / 429 / 5xx / network failure is recorded in `price_fetch_outcomes`
  and is **not** coverage (it is retried next run). A daily bar whose official close and extended-hours volume were not yet
  knowable at fetch time is not stored. The vintage (split-basis) check runs on every fetch that overlaps stored sessions; minute
  fetches are refused while a daily vintage is open; the SPY benchmark uses the incremental plan and opens a
  vintage only on split-sized evidence (`BENCHMARK_SPLIT_EVIDENCE=0.20`). QB-060–QB-063, QB-068.

**Opt-in versions (legacy default unchanged):** `url-normalization-v2` (one URL per story across spellings),
`cluster-v1` (cross-source groups counted by distinct publisher, linked across runs), `source-tiers-v2`
(publisher-first tiers; **`source-tiers-v1` is frozen** because editing it would reset D8 first-seen clocks through
the report-content hash, QB-031), `research-sources-v1` (studies read only the split-adjusted `polygon`
source; operational IBKR minute bars never enter a study). See `VERSIONING_DECISIONS.md` in the M03 mission
directory. The credibility module's docstring now states correctly that the tier IS wired into event confidence
(20 % of `source_quality`), QB-039.
