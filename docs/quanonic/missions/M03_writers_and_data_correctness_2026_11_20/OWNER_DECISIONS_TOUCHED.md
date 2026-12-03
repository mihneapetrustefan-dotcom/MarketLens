# M03 — Owner decisions touched

> Implemented locally, committed only locally, not deployed. Nothing below was decided on the owner's behalf:
> decisions given in the brief (§8) were applied; everything else is a named, configurable constant or an open
> question listed here.

## 1. Decisions given for this mission (brief §8) and how they were applied

| Decision | Applied as | Where |
|---|---|---|
| Q-M03-1: Phase 0 regression, Phase 3 data-health report and A3 check included | done | `REGRESSION_REPORT.md`, `scripts/data_health_report.py`, `CHECKPOINT.md` (A3: not blocking) |
| Q-M03-2 (QB-191): revision log; `research_features` key unchanged | `research_feature_revisions` (append-only: old value, new value, digests, time, run); the key is unchanged | `src/research/revisions.py`, `scripts/compute_features.py`, `scripts/build_research_observations.py` |
| Q-M03-3 (QB-025): archive before prune | `raw_articles` rows are archived with the verified hand-off of `scripts/archive_old_articles.py` (`append_verified`); nothing is deleted when the archive cannot be verified or no archive directory is available | `scripts/reduce_database_size.py` |
| Q-M03-4: M02 A1–A10 accepted; A1 fixed in M04 | no workflow changed for A1 | — |
| Q-M03-5: local preservation commit on a new branch, never pushed | see `COMMIT_RECORD.md` | — |

## 2. Named configurable constants introduced (owner may change; defaults are proposals, not decisions)

| Constant | Default | Location | Meaning |
|---|---|---|---|
| `BUSY_TIMEOUT_MS` | 30 000 | `src/data_access/connection.py` | how long a stage waits for a lock |
| `FOREIGN_KEY_REPORT_LIMIT` | 50 | `src/data_access/connection.py` | FK-check rows printed (report only) |
| `RETRY_ATTEMPTS` | 3 | `src/news/fetch_outcomes.py` | total attempts per news fetch |
| `RETRY_BASE_DELAY_SECONDS` / `RETRY_MAX_DELAY_SECONDS` | 2.0 / 30.0 | `src/news/fetch_outcomes.py` | exponential backoff, capped |
| `NEGATION_WINDOW` | 3 words | `src/fusion/corroboration.py` | `denial-markers-v2` look-back |
| `BENCHMARK_SPLIT_EVIDENCE` | 0.20 | `scripts/cache_price_candles.py` | change needed before a benchmark vintage opens (instruments keep `VINTAGE_TOLERANCE` = 0.005, unchanged) |
| `KNOWN_CLOSE_LOOKBACK` | 5 bars | `src/portfolio/valuation.py` | `valuation-v2` bars inspected per instrument |
| `RAW_ARCHIVE_PATTERN` | `raw_articles_{month}.jsonl.gz` | `scripts/reduce_database_size.py` | raw payload archive file name |
| `CLUSTER_LOOKBACK_HOURS` | 48 | `src/duplicate_detector.py` | stored rows offered to `cluster-v1` |
| `URL_V2_HOST_PREFIXES` / `URL_V2_EXTRA_PARAMS` | `www.`, `m.`, `amp.` / `src`, `smid`, `amp`, `guccounter`, `guce_referrer`, `guce_referrer_sig` | `src/news_cleaner.py` | `url-normalization-v2` |
| `SOURCE_TIERS_V2` | table in code | `src/source_credibility.py` | `source-tiers-v2` publisher tiers (owner review needed before any promotion) |
| `PRICE_SOURCE_RULES["research-sources-v1"]` | `("polygon",)` | `scripts/build_event_studies.py` | the research price source |
| `PRICE_GAP_CALENDAR_DAYS` / `SAMPLE_SIZE` / `MARKDOWN_SOURCE_ROWS` | 5 / 5 / 40 | `scripts/data_health_report.py` | report presentation only; no threshold fails a run |

## 3. New owner questions

| Id | Question | Context | Blocking? |
|---|---|---|---|
| O-M03-1 | Does IBKR's `RealizedPnL` include commissions (net) or exclude them? | Phase 0 fixed the MOCK transport to report realized P&L net of commission so the loss-limit tests assert the safe contract; the real gateway convention was not verified (no broker access). | before any paper session relies on the loss limit |
| O-M03-2 | `risk_decisions` / `risk_violations` / `order_intents`: keep latest-row semantics with revision rows, or make them fully append-only keyed by evaluation? | QB-196 PARTIAL: a re-evaluation now leaves the earlier decision retrievable, but the three tables still use `INSERT OR REPLACE`. `trade_outcomes` (governance repository) is likewise unchanged. | no |
| O-M03-3 | Promote any of the opt-in versions? | `corroboration-v2`, `denial-markers-v2`, `attribution-v2`, `memory-v2`, `cluster-v1`, `url-normalization-v2`, `taxonomy-v2`, `resolver-context-v2`, `roles-title-position-v1`, `entity-links-v2`, `source-tiers-v2`, `valuation-v2`, `research-sources-v1`, `feature-inputs-v2` (`VERSIONING_DECISIONS.md`). Each is OG-1. | no |
| O-M03-4 | Run `scripts/migrate_unique_indexes.py --apply` on the CI working copy? | QB-193 / QB-241: the migration counts duplicates inside its transaction and refuses (exit 3) without deleting. `data_health_report.py` shows readiness first. M04 wiring. | no |
| O-M03-5 | Where are raw payloads archived, and how is that directory preserved before the database is published? | QB-025 (review finding): there is no default any more — without `--archive-dir` nothing is pruned; the article archive directory is refused (the T7 rebuild counts every `*.jsonl.gz` there). `reduce_db_size.yml` publishes without committing any archive, so the workflows must pass a preserved directory (M04). Today `raw_articles` is expected to be empty (M01 BC-01). | before raw ingestion is wired |
| O-M03-6 | Is the Google News backfill still a sanctioned source? | M01 owner gate on QB-027. Publisher and channel are now recorded per row. | no |
| O-M03-7 | Record the credibility-tier table version per report? | QB-039 PARTIAL: that field would enter the report content (D3/D6 hash recipe) → OG-4. | no |
| O-M03-8 | Gate publication on data-health findings (orphans, open vintages, failed fetches)? | TD-27 / QB-188: the report is report-only in M03; thresholds and wiring are M04. | no |
| O-M03-9 | Accept that switching an existing database to `url-normalization-v2` re-stores each still-listed story once under its new spelling? | QB-023 opt-in; the reason it is not the default. | before promotion |
| O-M03-10 | Wire `taxonomy-v2`, `resolver-context-v2`, `roles-title-position-v1`, `entity-links-v2` into `populate_events` / the backfill? | Library-only in M03 (OG-1). `memory-v2` patterns and API readers are not implemented. | no |
| O-M03-11 | Document the Alpha Vantage / Finnhub rate-limit assumptions with a citation | QB-026 PARTIAL: provider documentation cannot be fetched in this mission (no network). | no |
| O-M03-12 | Carry contradiction resolutions and review-case state across canonical identity transitions? | QB-045/QB-046 PARTIAL (review finding 2): under the default `report_set` identity scheme a new report changes the canonical id, so the deterministic contradiction id and review case change too and a resolution no longer applies. Identity work (D3 / OG-4). | no |
| O-M03-13 | Should the canonical-retention cascade keep `fusion_contradictions` / `fusion_review_cases` of pruned rows (or log them first)? | Pre-existing TD-20 T4 cascade (`CANONICAL_CASCADE_TABLES`) deletes them with the pruned canonical row, including resolved cases; now declared in `DYNAMIC_WRITERS`. | no |
| O-M03-14 | Adopt `open_pipeline_db` / `transaction()` in the remaining workflow scripts? | QB-189 PARTIAL: `migrate_registries_to_canonical.py`, `verify_phases.py` and others connect directly after the M02 path check. M04. | no |
