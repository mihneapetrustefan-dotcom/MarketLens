# Findings B+C

Auditor: M01 Domain B (news ingestion, archive, provenance) + Domain C (entities, events, repository, credibility).
Mode: read-only static audit of the WORKING TREE. No tests, scripts or project code were run. No protected path was opened.
Status: COMPLETE. Items BC-01..BC-28. Domain C files read are listed in the HTML comment before BC-12 and in the addendum before BC-19.

## Files read
- run_daily.py (1-404, full)
- src/pipeline_core.py (full), src/news_database.py (full), src/duplicate_detector.py (full), src/news_cleaner.py (full)
- src/rss_collector.py (20-186), src/sources.py (full), src/models.py (1-70)
- src/finnhub_news_collector.py (20-138), src/alpha_vantage_news_collector.py (25-139)
- scripts/migrate_news_to_canonical.py (full), src/data_access/news_schema.py (full), src/data_access/news_repository.py (full)
- scripts/archive_old_articles.py (40-407 + HEAD diff), scripts/reduce_database_size.py (full)
- .github/workflows/daily.yml (full); archive_articles.yml, populate_events.yml, backfill_article_entities.yml, monthly_backfill.yml (grep of run/cron lines)
- tests/scripts/test_archive_durability.py (test names only), tests/scripts/test_migrate_news_to_canonical.py (test names only)
- docs/TECHNICAL_DEBT_REGISTER.md (heading index only)

## Mandatory check coverage
(B) production ingestion path vs src/news -> BC-01
(B) article lifecycle before/after archiving -> BC-02, BC-03, BC-09
(B) duplicate links reset after group winner archived -> BC-04
(B) cross-source coverage stored as duplicates -> BC-05
(B) group size frozen at first sight -> BC-06
(B) canonical URL, content hash, source identity -> BC-07, BC-08, BC-10
(B) retry, dedupe, idempotency -> BC-06, BC-08, BC-11
(B) timestamp provenance / Q3 / TD-36 -> BC-27, BC-14, BC-02(b)
(B) provider licensing documentation -> BC-28
(B) C1 archive durability fix -> BC-02
(B) Google News backfill / source identity (new) -> BC-19
(C) EventRepository.save INSERT OR REPLACE -> BC-12
(C) populate_events.py --apply timestamp rewriting vs D6/D8 -> BC-26, BC-13, BC-12
(C) NULL events.ingestion_time consumers (TD-36) -> BC-14
(C) report versions D6 / Q1 hash recipe -> BC-12, BC-13, BC-26
(C) source credibility / TD-18 10% weight -> BC-22, BC-23
(C) entity resolution (ticker, ambiguity, case, aliases, ids) -> BC-20, BC-21, BC-15
(C) event extraction (type, date, event vs publication time, look-ahead) -> BC-16, BC-17, BC-14
(C) N+1 query in populate -> BC-18
(C) _hydrate ordering fix (verify only) -> BC-24
(C) retention on partial archive read (new) -> BC-25
All mandatory checks covered.

## BC-01 | Production ingestion path is legacy run_daily -> `articles`; `src/news/*` never runs in production
- domain: B
- source_refs: .github/workflows/daily.yml; run_daily.py; src/pipeline_core.py; src/news_database.py; scripts/migrate_news_to_canonical.py; TD-02, TD-02b, TD-08
- status: ABSENT/NOT-IMPLEMENTED (canonical ingestion not wired)
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/daily.yml (steps "Run daily pipeline" -> `python run_daily.py`; "Sync canonical news table" -> `python scripts/migrate_news_to_canonical.py`); run_daily.py:137-176; src/pipeline_core.py:26-41; src/news_database.py:139-179
- quote: `processed = process_articles(raw_articles)` / `newly_stored = db.save_articles(processed)`
- failure_scenario: Path is: daily.yml (3 crons) -> run_daily.py -> RSSCollector(13 feeds in src/sources.py) + FinnhubNewsCollector + AlphaVantageNewsCollector -> NewsCleaner -> DuplicateDetector -> detectors/sentiment/impact -> NewsDatabase.save_articles -> table `articles` (INSERT OR IGNORE by url). `news_articles` is filled only by a whole-table copy (migrate_news_to_canonical.py, INSERT OR REPLACE). `src/news/*` (ingestion/normalizer/dedup/providers, raw_articles, ingestion_checkpoints, upsert versioning) is referenced only by scripts/verify_phases.py and src/impact/polygon_connector.py (RateLimiter). Consequence: no raw payload is kept (raw_articles empty), no provider id, no fingerprint/content_fingerprint, no version/updated_at history, and canonical rows carry provider='legacy'.
- severity: S3
- root_cause_hint: Phase 2 pipeline built but never repointed; TD-02 resolved by copy rather than by switching writers.
- depends_on / downstream_effects: BC-04, BC-05, BC-07, BC-10 all stem from the copy-based canonical table.
- owner_gate: OWNER DECISION (whether to wire src/news or retire it); none of D1-D10 conflict.
- proposed_fix: decide one writer; if src/news is wired, persist raw payloads and use upsert() (version-preserving) rather than bulk INSERT OR REPLACE.
- closure_criterion: a scheduled workflow writes news_articles through NewsRepository.upsert with provider/raw_id populated, or src/news is formally retired in docs.
- required_tests: hermetic temp-db test that the daily entry point writes news_articles with provider != 'legacy' and raw_id set.

## BC-02 | C1 archive durability fix (verified hand-off) — present in working tree, uncommitted
- domain: B
- source_refs: scripts/archive_old_articles.py; tests/scripts/test_archive_durability.py; daily.yml; QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12 §C1
- status: IMPLEMENTED-TESTED-STATIC (tests not run here; test file is UNTRACKED and the script change is uncommitted -> not deployed)
- evidence_label: CONFIRMED (code)
- evidence: scripts/archive_old_articles.py:141-228 (read-to-end, idempotent skip, temp+fsync+read-back+os.replace), :302-337 (only verified ids deleted, chunked 500, single transaction with rollback); daily.yml "Commit and push article archives (BEFORE the database is published)" precedes "Publish database"; tests/scripts/test_archive_durability.py:89-255 (TestVerifiedHandOff, TestFailuresNeverLoseRows, TestDeletion, TestDeletionFailure, TestWorkflowsPushArchivesBeforePublishing)
- quote: `os.replace(temporary, archive_path)` / `verified_ids.extend(record[id_column] for record in records)`
- failure_scenario: none found for the stated guarantees. Residual notes: (a) git status shows `?? tests/scripts/test_archive_durability.py` and ` M scripts/archive_old_articles.py` -> nothing is deployed until committed; (b) archive month key and cutoff use `published_at` first (TIMESTAMP_CANDIDATES line 91), not the collection clock, so a row with missing/unparsable published_at is never archived (stays live forever; safe but unbounded) and a backdated provider date (Finnhub days_back=7) archives on publication age, not collection age; (c) `_remove_stale_temporaries` deletes any `*.tmp` in the archive dir, including files not created by this script.
- severity: S3 (residuals)
- root_cause_hint: n/a
- depends_on / downstream_effects: BC-03 (sync-before-archive ordering), BC-09
- owner_gate: commit/deploy is the owner's.
- proposed_fix: commit with tests; optionally restrict temp cleanup to `articles_*.jsonl.gz.tmp`.
- closure_criterion: committed on main and running in daily.yml.
- required_tests: existing file covers it; add test that a non-archiver `*.tmp` file is not removed.

## BC-03 | Archiving proceeds even when the canonical sync failed (continue-on-error) -> rows leave `articles` before reaching `news_articles`
- domain: B
- source_refs: .github/workflows/daily.yml; scripts/migrate_news_to_canonical.py:263-329; .github/workflows/archive_articles.yml
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: daily.yml step "Sync canonical news table (TD-02)" has `continue-on-error: true`, next step "Archive old articles" is unconditional; scripts/migrate_news_to_canonical.py:263-281 (orphaned_link_ids only considers article_entities), :303-322 (recovery restricted to `wanted` = orphaned entity links); :332-346 (verify compares only rows still live in `articles`)
- quote: `continue-on-error: true` / `wanted = orphaned_link_ids(conn)`
- failure_scenario: Day N: sync step raises (e.g. schema/lock error) -> step marked success-with-error -> archive moves rows whose published_at is >60 days old out of `articles`. Rows ingested late with an old published_at (or any backlog) that had not yet been synced, and that have NO article_entities link, are never copied to news_articles: next day's sync reads only live `articles`; recover_from_archives only recovers ids referenced by article_entities; verify() only checks live rows, so it reports VERIFIED. The canonical table silently lacks these articles. archive_articles.yml (crons commented out, workflow_dispatch) runs run_daily + archive with no sync at all — documented cause of 503 orphaned links (script docstring 268-273).
- severity: S2
- root_cause_hint: recovery keyed to entity links instead of "archived but not canonical".
- depends_on / downstream_effects: news_articles completeness, event extraction coverage (populate_events reads news + archive).
- owner_gate: none (workflow change needs owner approval to deploy).
- proposed_fix: make archive step conditional on sync success, or have recover_from_archives recover every archived id absent from news_articles; make verify() include archive ids.
- closure_criterion: after a simulated failed sync + archive, the next sync restores all archived-but-missing rows.
- required_tests: temp db + temp archives dir: insert old article without entity links, skip sync, archive, run migrate -> row present in news_articles.

## BC-04 | Daily canonical sync rewrites `duplicate_of` when a group winner has been archived
- domain: B
- source_refs: scripts/migrate_news_to_canonical.py:123-146, 149-209, 212-260; src/data_access/news_repository.py:155-202
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: scripts/migrate_news_to_canonical.py:136-146 (winners computed from live `articles` only), :155-166 (duplicate_of assigned from that winner), :224 + :247 (every live row rewritten each run); news_repository.py:155-163, 197-201 (INSERT OR REPLACE)
- quote: `FROM articles WHERE duplicate_group_id IS NOT NULL AND duplicate_group_size > 1` / `INSERT OR REPLACE INTO news_articles`
- failure_scenario: group G = {A (published day 0), B (day 0 + 2h), C (day 1)}. Day 0 sync: A canonical, B,C duplicate_of=A. Day ~60: A's published_at crosses the 60-day cutoff before B/C (archive keys on published_at) -> A archived and deleted from `articles`. Next sync: winners for G = B; B rewritten with duplicate_of=NULL, match_level NONE; C rewritten duplicate_of=B. news_articles still holds A (never deleted) also with duplicate_of NULL -> group now has two "originals"; B's prior duplicate status is destroyed with no version bump. Even when all members are archived on the same day this is avoided only by coincidence of identical published_at ordering. Violates the CLAUDE.md rule "never rewrite canonical identities" for derived duplicate links and makes `query()`/`count()` (which filter `duplicate_of IS NULL`) non-reproducible over time.
- severity: S2
- root_cause_hint: derived state recomputed from a shrinking table; bulk INSERT OR REPLACE instead of upsert.
- depends_on / downstream_effects: BC-05; any consumer filtering duplicate_of IS NULL (news_repository.query/count/count_by_source).
- owner_gate: none (relates to D6/D8 first-seen preservation in spirit).
- proposed_fix: compute winners once and persist; on sync, never change duplicate_of of an existing news_articles row (INSERT OR IGNORE for existing ids, or read existing duplicate_of first); include archived members when choosing winners.
- closure_criterion: re-running sync after archiving the winner leaves every existing row's duplicate_of byte-identical.
- required_tests: temp db: 3-member group, sync, delete winner from `articles`, sync again -> assert all duplicate_of unchanged.

## BC-05 | Cross-source corroboration is stored as duplication (`duplicate_of`, level TITLE_SOURCE_TIME)
- domain: B
- source_refs: src/duplicate_detector.py:244-313; scripts/migrate_news_to_canonical.py:155-166; src/data_access/news_repository.py:277-278, 320-321, 331; TD register line ~5235
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: src/duplicate_detector.py:279-285 (groups are built ONLY across different sources: same-source pairs skipped); migrate_news_to_canonical.py:159-166 (every non-winner member of such a group gets duplicate_of + TITLE_SOURCE_TIME, comment claims "matched on normalised title and source within a time window")
- quote: `if articles[i].get("source") == articles[j].get("source"): continue` / `match_level = DuplicateMatchLevel.TITLE_SOURCE_TIME`
- failure_scenario: Reuters-via-CNBC and MarketWatch both report "Fed raises rates" -> legacy groups them as independent corroboration (size 2). Migration marks the MarketWatch row duplicate_of=CNBC row. NewsRepository.query()/count()/count_by_source() default to `duplicate_of IS NULL`, so the independent second source disappears from canonical counts and per-source counts; the match level label is factually wrong (legacy never applied a time window, and the pair is by construction different-source).
- severity: S2
- root_cause_hint: legacy "group" semantics (corroboration) mapped onto canonical "duplicate" semantics.
- depends_on / downstream_effects: BC-04; per-source statistics; any corroboration count derived from news_articles.
- owner_gate: none
- proposed_fix: store legacy group as a corroboration/cluster id (new column or link table, versioned), leave duplicate_of NULL for cross-source members.
- closure_criterion: no migrated row has duplicate_of pointing to a row with a different source_name unless an exact-URL/content match exists.
- required_tests: temp db: two-source legacy group -> both rows have duplicate_of NULL and share a cluster id.

## BC-06 | Legacy duplicate groups: per-run scope, random ids, size frozen at first sight, transitive same-source inflation
- domain: B
- source_refs: src/duplicate_detector.py:244-313, 315-346; src/news_database.py:139-179
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: duplicate_detector.py:276-304 (union over one batch only; `group_id = str(uuid.uuid4())`; `size = len(member_indices)`); news_database.py:157-169 (INSERT OR IGNORE: the first stored copy wins forever)
- quote: `group_id = str(uuid.uuid4())` / `size = len(member_indices)` / `INSERT OR IGNORE INTO articles`
- failure_scenario: (1) Story first seen at 13:00 by source X only -> stored size=1. At 16:30, source Y reports it; batch contains X again (feed still lists it) + Y -> new uuid group, size 2, but X's row is IGNORED (already stored, size 1, old group id); Y's row stored with a group id no other stored row shares. Corroboration is never accumulated across runs. (2) Transitive chain: A(src1)~B(src2)~C(src1) -> one group, size 3, though only 2 distinct sources: docstring 250-259 says same-source articles are never grouped but DSU transitivity groups them; size counts articles, not distinct sources -> inflated "independent sources" count used by ConfidenceEngine.
- severity: S2 (S1 if duplicate_group_size feeds research features; not established in this sweep)
- root_cause_hint: batch-local clustering with non-deterministic ids; immutable first insert.
- depends_on / downstream_effects: BC-04/05 winners are computed per frozen uuid group; legacy confidence/recommendations.
- owner_gate: none
- proposed_fix: count distinct sources per component; cluster against stored recent rows; deterministic group id; record cluster membership in a separate append-only table rather than freezing on the article row.
- closure_criterion: group size == number of distinct sources; a later corroborating article links to the earlier stored row's group.
- required_tests: synthetic 3-article chain (src1,src2,src1) -> size 2; two runs (X then X+Y) -> X and Y share a group.

## BC-07 | URL-less articles collide on `url=''` and are silently dropped forever after the first
- domain: B
- source_refs: src/rss_collector.py:88-95, 152-158; src/news_cleaner.py:102-126, 128-141; src/duplicate_detector.py:176-190; src/news_database.py:82-101, 157-169
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: rss_collector.py:91 (`url=getattr(entry, "link", "").strip()`), :156 (skip only if no title AND no url); news_cleaner.py:113-114 (`if not url: return ""`), is_valid checks only title; news_database.py:85 (`url TEXT UNIQUE NOT NULL`), :158 INSERT OR IGNORE
- quote: `url                   TEXT UNIQUE NOT NULL,` / `if not article.title and not article.url:`
- failure_scenario: an RSS entry with a valid title but no `link` passes collection, cleaning and dedup (dedup explicitly exempts empty URLs, 176-178), reaches save_articles with url='' -> the first such row ever is stored; every later URL-less article (any source, any day) hits UNIQUE('') and is IGNORED with no log of the reason (counted as "already known"). Silent data loss; frequency in production UNVERIFIED (protected DB not opened).
- severity: S2
- root_cause_hint: empty string used as identity key.
- depends_on / downstream_effects: coverage of sources that omit links (e.g. some press-release feeds).
- owner_gate: none
- proposed_fix: reject URL-less articles explicitly with a named reason (fail closed) or key them on a content hash; never store ''.
- closure_criterion: two URL-less articles with different titles -> both either stored distinctly or both rejected with a logged reason.
- required_tests: :memory: NewsDatabase, save two articles with url='' -> assert behaviour + log reason.

## BC-08 | Canonical URL is weak and source identity conflates provider with publisher
- domain: B
- source_refs: src/news_cleaner.py:46-49, 102-126; src/finnhub_news_collector.py:115-124; src/alpha_vantage_news_collector.py:127-136; scripts/migrate_news_to_canonical.py:72-75, 110-120, 178-187
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: news_cleaner.py:115-126 (only tracking params and fragment removed; scheme/host case, `www.`, trailing slash, http vs https, AMP and Google-News/redirect URLs untouched); finnhub :120 `"source": item.get("source", "Finnhub")`; alpha vantage :132 same pattern; migrate :180 `provider=LEGACY_PROVIDER`
- quote: `return urlunsplit((parts.scheme, parts.netloc, parts.path, clean_query, ""))` / `"source": item.get("source", "Finnhub"),`
- failure_scenario: (1) `http://feeds.marketwatch.com/...` vs `https://www.marketwatch.com/.../` for the same story are stored as two rows (UNIQUE is case/scheme sensitive), then grouped as cross-source corroboration if the source strings differ. (2) Finnhub and Alpha Vantage store the upstream publisher name (e.g. "Yahoo", "MarketWatch") as `source`; the provider that delivered it is never recorded, so an aggregator copy of a MarketWatch story and the RSS "MarketWatch Top Stories" row count as two independent sources in DuplicateDetector (different source strings), inflating corroboration; migration then stamps provider='legacy' for all. No content hash is computed in the legacy path (fingerprint/content_fingerprint NULL in migration, :196-197).
- severity: S2
- root_cause_hint: minimal URL normalization; provider provenance not modelled in legacy schema.
- depends_on / downstream_effects: BC-06 inflation; canonical provenance.
- owner_gate: none (Q1 hash recipe is about event report hashes, not this).
- proposed_fix: add provider column on ingest; normalize scheme/host/trailing slash; compute a content hash at ingest; map publisher names to canonical source ids.
- closure_criterion: same article via two URL spellings dedups; provider recorded per row.
- required_tests: cleaner unit tests for scheme/host/slash variants; collector tests asserting provider field.

## BC-09 | Legacy `NewsDatabase.archive_old_articles` overwrites a corrupt archive with only the new batch
- domain: B
- source_refs: src/news_database.py:224-285; tests/test_news_database.py:167-207
- status: PLAUSIBLE-DEFECT (method has no production caller found; reachable API)
- evidence_label: CONFIRMED (code)
- evidence: src/news_database.py:261-278
- quote: `existing = []` (on JSONDecodeError) / `with open(archive_path, "w", ...)` / `DELETE FROM articles WHERE collected_at < ?`
- failure_scenario: archive JSON file truncated by an interrupted earlier write -> json.load raises -> `existing = []` -> file rewritten (non-atomic "w") containing ONLY the new batch -> every previously archived article in that file is destroyed, and the DB rows are deleted too. The write is also non-atomic: a crash during json.dump leaves a truncated file (rows survive that crash because the DELETE runs after, but the prior archive content is lost). Grep found callers only in tests/test_news_database.py; production uses scripts/archive_old_articles.py.
- severity: S2 (latent)
- root_cause_hint: "never block archival" prioritized over preserving history.
- depends_on / downstream_effects: none in production today.
- owner_gate: none
- proposed_fix: remove or deprecate the method, or apply the same verified hand-off as scripts/archive_old_articles.py (fail closed on unreadable archive).
- closure_criterion: unreadable archive -> no write, no delete.
- required_tests: temp dir with corrupt archive file -> archive_old_articles raises/returns 0, file bytes unchanged, rows still present.

## BC-10 | Raw provider payloads are not retained; `reduce_database_size.py` would delete any after 14 days without archive
- domain: B
- source_refs: scripts/reduce_database_size.py:88-109, 141; daily.yml "Keep database size under control"; src/news/ingestion.py:111-113
- status: PLAUSIBLE-DEFECT (latent: raw_articles is documented as empty in production)
- evidence_label: CONFIRMED (code) for the delete; CONFIRMED (doc) for emptiness (QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md:83)
- evidence: scripts/reduce_database_size.py:102-105
- quote: `conn.execute("DELETE FROM raw_articles WHERE fetched_at < ?", (cutoff,))`
- failure_scenario: if src/news ingestion is ever wired (BC-01), every raw payload older than 14 days is hard-deleted on each daily run with no archive, contradicting the stated purpose "preserve the original provider response for reproducibility" and the TD-35 provenance design (raw fetched_at is the collection clock). Today: no raw payload is ever retained, so collected_at cannot be re-derived from provider data.
- severity: S2
- root_cause_hint: size safety-net written for git 100MB limit (now 2GB release asset).
- depends_on / downstream_effects: BC-01; Q3 timestamp provenance.
- owner_gate: OWNER DECISION on raw retention.
- proposed_fix: archive raw rows (same verified hand-off) before pruning, or drop the prune step.
- closure_criterion: no DELETE on raw_articles without verified archive.
- required_tests: temp db with old raw rows -> pruning archives them first.

## BC-11 | Collectors have no retry/backoff/rate limiting; source outages are silent; Alpha Vantage multi-ticker query semantics unverified
- domain: B
- source_refs: src/rss_collector.py:127-165; src/finnhub_news_collector.py:62-138; src/alpha_vantage_news_collector.py:62-110; run_daily.py:144-164
- status: CONFIRMED-DEFECT (no retry / no outage record); PLAUSIBLE-DEFECT (AV semantics)
- evidence_label: CONFIRMED (code); AV/Finnhub API semantics UNVERIFIED (external docs, no network allowed)
- evidence: rss_collector.py:162-163 (broad except -> []); finnhub :91-95 (one call per ticker, no throttle, any error -> []); alpha_vantage :92-95 (`tickers_param = ",".join(tickers)` in ONE call, limit=50), :120-123 (time_published parsed and labelled UTC)
- quote: `tickers_param = ",".join(tickers)` / `.replace(tzinfo=timezone.utc)`
- failure_scenario: (1) a transient DNS/HTTP error drops a whole source for that run with only a log line; run fails only if ALL sources return zero (run_daily.py:162). No per-source coverage/outage record exists, so later research cannot distinguish "no news" from "source down". (2) Finnhub free tier is rate-limited per minute; one request per stock ticker with no throttling -> later tickers fail silently (UNVERIFIED limit). (3) Alpha Vantage NEWS_SENTIMENT with a comma list is documented by the provider as articles mentioning ALL listed tickers (UNVERIFIED here) -> near-zero results; and `time_published` timezone is assumed UTC without documentation in repo (UNVERIFIED) -> published_at could be shifted by the US/Eastern offset.
- severity: S2
- root_cause_hint: "never raise" resilience without provenance of failures.
- depends_on / downstream_effects: coverage gaps; published_at correctness for AV rows.
- owner_gate: none
- proposed_fix: bounded retry with backoff; record per-source fetch outcome (ok/error/count) per run; confirm AV semantics and timezone in a provider catalog entry; throttle Finnhub.
- closure_criterion: run log/table records every source's outcome; AV/Finnhub assumptions documented with citation.
- required_tests: mocked fetch raising once then succeeding -> article collected; mocked failure -> outcome row recorded.

<!-- Files read (Domain C, part 1): src/events/extractor.py (full); src/events/taxonomy.py (rules, 150-158, 194, 202); scripts/populate_events.py (99-113, 120-761); src/events/content_hash.py (full); src/data_access/event_repository.py (full); src/domain/event_models.py (27-35, 111-112, 210-262); src/pointintime/view.py (291-344); src/impact/engine.py (105-130); scripts/cache_price_candles.py (157-226); scripts/fuse_events.py (240-262); docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md (24-33); docs/TECHNICAL_DEBT_REGISTER.md (4347-4437) -->

## BC-12 | `EventRepository.save` INSERT OR REPLACE: what each re-save destroys
- domain: C
- source_refs: src/data_access/event_repository.py:156-220, 222-247, 249-271; scripts/populate_events.py:704-732; .github/workflows/pipeline.yml:151 (`populate_events.py --apply`); TD-36; D6, D8
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: event_repository.py:180-197 (whole-row REPLACE of `events` incl. status, version, supersedes_event_id, created_at, updated_at, ingestion_time); :199-201 (commit=False deletes ALL event_participants/event_evidence/event_instruments/event_sectors rows of the event); :203-218 (commit=True path never removes stale children); src/events/content_hash.py:38-40 (ingestion_time, version, supersedes_event_id, updated_at excluded from the equality hash), :179-187 (changed content inherits nothing)
- quote: `INSERT OR REPLACE INTO events (` / `DELETE FROM {table} WHERE event_id = ?`
- failure_scenario: (1) CHANGED content (outlet edits summary; credibility tier change alters `source_quality`; different participant set): the previous content, created_at and detection_time are overwritten; no prior version survives. D6 requires immutable versions keyed by (report identity, content hash); `report_versions` does not exist (grep: only a docstring in content_hash.py). (2) Every re-save resets status to DETECTED, version to 1, supersedes_event_id/updated_at to None: any supersede()/update_status() result would be erased (no production caller found: latent). (3) In production deferred mode, evidence attached by `add_evidence()` and instrument/sector rows from other stages are deleted every run (no production caller found: latent). (4) `ingestion_time` is overwritten even for UNCHANGED content (excluded from the hash): a historical NULL silently becomes non-NULL on the next run (TD-36 deployment note: owner decision).
- severity: S2
- root_cause_hint: row-replace persistence with no version table; hash excludes provenance fields that are nonetheless rewritten.
- depends_on / downstream_effects: BC-13, BC-14; fuse_events consumes `events`; research observations keyed on report/canonical ids (TD-20/TD-27).
- owner_gate: D6 (required, not implemented), D8 (honoured only for unchanged content), Q1 (recipe), TD-36 backfill authorization.
- proposed_fix: implement D6 append-only `report_versions`; make `events` writes never touch status/version/ingestion_time unless a versioned change is recorded; reconcile only children owned by the extraction.
- closure_criterion: changed re-extraction leaves earlier content + clocks retrievable; unchanged re-extraction writes zero bytes.
- required_tests: temp db: save, change summary, save -> two versions with distinct first-seen; add_evidence then populate re-save -> extra evidence preserved or explicitly owned.

## BC-13 | D8 first-seen preservation in populate_events (report-content-v1)
- domain: C
- source_refs: scripts/populate_events.py:701-743; src/events/content_hash.py:24-70, 124-187; tests/events/test_td35_stage1_timestamp_preservation.py (name only)
- status: IMPLEMENTED-TESTED-STATIC (uncommitted, not deployed; tests not run here)
- evidence_label: CONFIRMED (code)
- evidence: populate_events.py:717; content_hash.py:162-187
- quote: `if report_content_hash(existing) != report_content_hash(candidate): return FIRST_SEEN_CHANGED`
- failure_scenario: residual (PLAUSIBLE): the recipe hashes `confidence` components (source_quality from the credibility tier map; entity_resolution_confidence) and participant ROLES. A tier-table change, or a change in the order the live loader returns entity ids (BC-15), marks every affected report "changed" and resets first-seen clocks with no version (BC-12). Naive datetimes raise ValueError inside T1 -> whole stage rolls back; EventEvidence/StructuredEvent __post_init__ also reject non-UTC offsets (event_models.py:27-35, 111-112, 226-229) and populate calls extract_from_article outside any per-article try (populate_events.py:580), so one malformed legacy published_at aborts the whole stage (fail-closed, but total).
- severity: S2
- root_cause_hint: content definition includes derived scoring inputs that can change without the claim changing.
- depends_on / downstream_effects: BC-12, BC-15, BC-22.
- owner_gate: Q1 (open), D6, D8
- proposed_fix: owner to decide whether confidence components belong to the claim (Q1); per-article exclusion with a named reason for naive/non-UTC timestamps.
- closure_criterion: Q1 recorded; tier-table change behaves per Q1 with a version row if "changed".
- required_tests: temp db: save, change tier map, re-run -> expected first-seen behaviour; article with naive published_at -> excluded with reason, others written.

## BC-14 | NULL `events.ingestion_time` (TD-36): consumers tolerate it; none uses collection time as an availability bound
- domain: C
- source_refs: src/events/extractor.py:42-81, 380; scripts/populate_events.py:276-318, 436-447, 499-506; src/pointintime/view.py:291-344; src/impact/engine.py:115-124; scripts/cache_price_candles.py:204-226; scripts/build_event_studies.py:130-139; TD-35, TD-36
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (code)
- evidence: view.py:328-341 (ingestion_time used only when publication_time is absent); event_models.py:260-261 (publication_time mandatory, so that branch never runs for stored events); cache_price_candles.py:225 (`market_visibility_time(event_time, publication_time)` without ingestion); populate_events.py:499-506 (production scans active table only)
- quote: `if publication_time: return TimeUncertainty.precise(publication_time, basis="publication time only")`
- failure_scenario: every consumer handles NULL without error. But event-study anchors and cutoffs are publication-time based: a Finnhub item published 6 days before collection (days_back=7, finnhub_news_collector.py:87-89) is treated as available at publication (TD-35 look-ahead for platform-realism). Population is mixed: live re-extracted reports get ingestion_time once TD-36 code deploys; reports whose article is archived are never re-extracted in production and keep NULL forever; naive/missing collected_at stays NULL by design.
- severity: S1
- root_cause_hint: Q3 timestamp semantics open; availability = publication.
- depends_on / downstream_effects: research observations, features (TD-35).
- owner_gate: Q3 (open), TD-36 backfill not authorized, D2/D4.
- proposed_fix: after Q3, carry platform availability = max(publication_time, ingestion_time) into canonical events and cutoffs; exclude NULL-ingestion reports from strict platform-basis experiments with a named reason.
- closure_criterion: one documented availability field used by every cutoff; NULL count reported per run.
- required_tests: synthetic report with publication < ingestion -> availability = ingestion; NULL -> excluded with reason in strict mode.

## BC-15 | PRIMARY participant decided by SQL row order (entity_id), not by the article; drives the event-study instrument
- domain: C
- source_refs: scripts/populate_events.py:299-303 (live), :268-272 (archive); src/events/extractor.py:247-272; scripts/fuse_events.py:256-261; scripts/cache_price_candles.py:157-175; src/data_access/news_schema.py:85-90
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code) for ordering; INFERENCE that SQLite returns PK-index (entity_id ascending) order for the unordered live query
- evidence: populate_events.py:299-302 (no ORDER BY); :271 `ORDER BY article_id, entity_id`; extractor.py:268-269; cache_price_candles.py:170-171 (`cep.role = 'primary'` picks the priced instrument)
- quote: `role=ParticipationRole.PRIMARY if index == 0 else ParticipationRole.SECONDARY,`
- failure_scenario: "TSMC wins contract from Apple" resolved to {cmp-apple, cmp-tsmc}: PRIMARY = whichever id sorts first (Apple), so the canonical event's primary instrument, event-study returns and outcome labels are Apple's. The extractor docstring claims headline order, but article_entities stores no mention order. When fusion merges reports whose first entity differs, the canonical event gets several 'primary' rows (fuse_events.py:256-261 copies roles) and resolve_event_instruments returns one row per primary -> the same event studied on several instruments.
- severity: S1
- root_cause_hint: entity link table discards mention position; role heuristic depends on it.
- depends_on / downstream_effects: event studies, research observations, signals; BC-13 (roles hashed).
- owner_gate: none (a role-rule change is a new extraction version).
- proposed_fix: store mention position (versioned link table) and choose PRIMARY from title position; until then mark multi-entity roles UNKNOWN and exclude them from single-instrument studies with a named reason.
- closure_criterion: role derived from text position; one primary per canonical event or explicit multi-primary handling.
- required_tests: synthetic "B acquires A" with ids sorted A<B -> PRIMARY is B; two-report fusion with different primaries -> deterministic handling.

## BC-16 | Event type and attribute rules use raw substring matching; taxonomy docstring promises whole phrases
- domain: C
- source_refs: src/events/extractor.py:147-177, 181-226; src/events/taxonomy.py:150-155, 194, 202
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: extractor.py:165-168 (`any(neg in lowered ...)`, `if phrase in lowered`); taxonomy.py:152-153 ("matched case-insensitively as whole phrases"); taxonomy.py:194 LITIGATION "sues"; :202 LISTING_CHANGE "lists on"; extractor.py:199-212 ("beat", "miss", "below", "raise", "cut")
- quote: `if phrase in lowered:` / `elif "cut" in lowered or "lowers" in lowered:`
- failure_scenario: (1) "Acme issues bonds to fund plant" contains "issues" ⊃ "sues" -> extra LITIGATION report. (2) "specialists on Wall Street" ⊃ "lists on" -> LISTING_CHANGE. (3) GUIDANCE text "reaffirms guidance, chief executive says" — "executive" ⊃ "cut" -> subtype guidance_cut. (4) "upbeat" ⊃ "beat" -> earnings_beat; "commission"/"dismissed" ⊃ "miss" -> earnings_miss. (5) Negations are substrings over title+summary too. Misclassified type/subtype flows into fingerprints, canonical events and features.
- severity: S1
- root_cause_hint: substring test instead of word-boundary matching.
- depends_on / downstream_effects: canonical event mix, fingerprint identity (TD-20), features by type/subtype.
- owner_gate: classification change = new extraction version beside v1 (CLAUDE.md); owner approval.
- proposed_fix: word-boundary regex in a new rule-set version; keep v1 outputs; scope attribute rules to the matched sentence.
- closure_criterion: the examples classify correctly under v2; v1 rows untouched.
- required_tests: unit tests of classify()/extract_attributes() with the synthetic strings above.

## BC-17 | Event time vs publication time: no event-time extraction; no look-ahead introduced by extraction
- domain: C
- source_refs: src/events/extractor.py:281-299, 344-387; scripts/populate_events.py:306-317, 436-447; scripts/cache_price_candles.py:210-215
- status: ABSENT/NOT-IMPLEMENTED
- evidence_label: CONFIRMED (code)
- evidence: extractor.py:346 `event_time = article.get("event_time")` (no loader supplies it); :297 temporal_certainty 1.0/0.5; :344 detection_time = now
- quote: `event_time = article.get("event_time")`
- failure_scenario: every report has event_time NULL and temporal_certainty=0.5 (a constant confidence component, cf. TD-18). No text date is parsed, so extraction adds no look-ahead. Retrospective articles ("results announced last month") are anchored at publication, so a stale event is studied as new information.
- severity: S2
- root_cause_hint: Tier 2 rules only.
- depends_on / downstream_effects: BC-14; TD-18.
- owner_gate: none
- proposed_fix: flag retrospective language and exclude from event studies with a named reason before attempting date extraction.
- closure_criterion: retrospective exclusions counted per run.
- required_tests: synthetic retrospective headline -> excluded with reason.

## BC-18 | N+1 entity query in populate_events live loader
- domain: C
- source_refs: scripts/populate_events.py:276-318 vs :252-273
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: populate_events.py:298-302 (one SELECT per article); archive path batches 500 ids (:264-272)
- quote: `entity_rows = conn.execute("SELECT entity_id FROM article_entities WHERE article_id = ? AND entity_type = 'company'",`
- failure_scenario: tens of thousands of live articles -> tens of thousands of round trips per scheduled run, plus the `IN (SELECT DISTINCT ...)` subquery. Performance; also the source of the unordered entity list (BC-15).
- severity: S3
- root_cause_hint: legacy loader not refactored when the batched helper was added.
- depends_on / downstream_effects: BC-15
- owner_gate: none
- proposed_fix: reuse `_entity_ids_for` for live rows.
- closure_criterion: one query per 500 ids; same order as archive path.
- required_tests: temp db -> live vs batched loader outputs identical.

<!-- Files read (addendum): run_weekly_backfill.py (1-120); src/google_news_sources.py (full); scripts/backfill_article_entities.py (full); src/entities/resolver.py (full, plus line lookups 169, 198, 252, 267, 288); src/entities/alias_index.py (39-56, 133-135); src/entities/index_builder.py (26-121); src/source_credibility.py (full); src/domain/event_models.py (131-162); src/events/retention.py (268-420, 527-579); src/data_access/article_archive.py (236-315); docs/TECHNICAL_DEBT_REGISTER.md (400-448 TD-18); docs/quanonic/DATA_PROVENANCE_AND_SOURCE_CATALOG.md (81-95); git show HEAD: scripts/populate_events.py and src/data_access/event_repository.py (grep only); tests/data_access/test_event_hydration_order.py (test names) -->

## BC-19 | Google News backfill (the majority of the corpus) records the SEARCH QUERY as the source; no workflow runs it
- domain: B
- source_refs: src/google_news_sources.py:64-78; run_weekly_backfill.py (run_backfill, main); src/duplicate_detector.py:194-242, 279-285; src/source_credibility.py:69-83 (comment: "83% of this corpus arrives as 'Google News: <Company>'")
- status: CONFIRMED-DEFECT (source identity); ABSENT/NOT-IMPLEMENTED (no workflow references run_weekly_backfill.py: grep of .github/ found none)
- evidence_label: CONFIRMED (code); 83% share is REPORTED (code comment, not re-measured)
- evidence: google_news_sources.py:75 `"name": f"Google News: {entity}"`; RSSCollector stores that as article.source (rss_collector.py:88-95)
- quote: `"name": f"Google News: {entity}",`
- failure_scenario: (1) Reuters and CNBC stories about Apple, both returned by the "Apple" query, share source "Google News: Apple": DuplicateDetector never groups them as corroboration (same-source pairs skipped) and, if their titles are >=0.75 Jaccard, collapse_same_source_near_duplicates DROPS one — distinct publishers lost. (2) The SAME publisher's two related stories returned by the "Apple" and "Microsoft" queries are "different sources" -> counted as independent corroboration. (3) The publisher is never recorded, so credibility is capped at aggregator (BC-22) and provider/publisher provenance is unrecoverable. (4) `when:60d` returns items up to 60 days old: collected_at far after published_at (TD-35). The query uses an undocumented Google feature (module docstring) — licensing/terms not reviewed (BC-28).
- severity: S2
- root_cause_hint: feed name doubles as source identity.
- depends_on / downstream_effects: BC-06, BC-08, BC-22; corroboration counts; TD-35.
- owner_gate: OWNER DECISION whether the backfill remains a sanctioned source.
- proposed_fix: store channel ("google_news_search", query) separately from publisher (from the RSS `<source>` element); dedupe/group on publisher.
- closure_criterion: new rows carry publisher + channel; grouping uses publisher.
- required_tests: synthetic feed with two publishers under one query -> both kept, grouped as 2 sources.

## BC-20 | `article_entities` links carry no provenance and are built with today's registry; wrong links are never retracted
- domain: C
- source_refs: scripts/backfill_article_entities.py (resolve_articles, main: INSERT OR IGNORE over the whole table, ORDER BY published_at DESC, no --since in pipeline.yml:146); src/data_access/news_schema.py:84-91; src/entities/index_builder.py:48-121
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code); research impact INFERENCE
- evidence: news_schema.py:84-91 (columns article_id, entity_type, entity_id only: no created_at, resolver version, method, confidence); backfill: `build_index_from_registries(COMPANY_REGISTRY, ...)` at run time, `INSERT OR IGNORE INTO article_entities`
- quote: `"INSERT OR IGNORE INTO article_entities (article_id, entity_type, entity_id) VALUES (?, ?, ?)"`
- failure_scenario: company X is added to COMPANY_REGISTRY in October; the next pipeline run links July articles to X; populate_events then creates July-dated reports (publication_time July) for X. Research cutoffs on publication time treat X's July events as available in July although the platform could only produce them in October (look-ahead in the entity universe / survivorship: the registry is today's list of interesting companies). A resolver bug fixed later leaves the old wrong links forever (append-only, no retraction). resolution_confidence is not stored, so events get a constant entity_resolution_confidence 0.5 (TD-18).
- severity: S1
- root_cause_hint: link table designed as a set, not as versioned evidence.
- depends_on / downstream_effects: BC-15, BC-23, populate_events, features.
- owner_gate: none (schema change = new versioned table).
- proposed_fix: versioned link table with created_at, resolver/registry version, method, confidence; PIT consumers use links created <= cutoff.
- closure_criterion: every link has created_at + resolver version; a PIT query excludes links created after the cutoff.
- required_tests: temp db: registry v1 run, add company, v2 run -> new links stamped v2/later time; PIT filter excludes them.

## BC-21 | Entity resolver: substring context disambiguation, weak "financial context" gate, name-derived entity ids
- domain: C
- source_refs: src/entities/resolver.py:169, 198-215, 252-253, 262-291; src/entities/alias_index.py:39-56; src/entities/index_builder.py:33-46, 75-80; src/providers/registry_adapter.py (_slugify, not read); tests/entities/test_resolver.py (exists, not read)
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: resolver.py:288 `normalized_alias in context_normalized` (substring over the space-joined normalized context); :267 `len(tokens & _FINANCIAL_CONTEXT_TERMS) >= 2`; :169 bare unique ticker -> RESOLVED 0.95 with no context check; index_builder.py:75-76 `company_id = _slugify(entry["canonical_name"])`
- quote: `if entity_id in ids and len(normalized_alias) >= 4 and normalized_alias in context_normalized:`
- failure_scenario: (1) Ticker shared by two entities, context "...artificial intelligence spending..." — alias "intel" is a substring of "intelligence" -> Intel chosen as HIGH_CONFIDENCE 0.75 by context. (2) Ambiguity-prone "Apple"/"Shell"/"Target" is accepted whenever any two of 30 generic words ("market", "billion") appear — nearly every finance article — so the ambiguity guard is close to inert for this corpus. (3) Entity id = slug of canonical_name: correcting a canonical name in the registry mints a new entity id and orphans every historical link/event participant for the old id. Case handling: lowercase never treated as ticker (:252-253), correct. Inputs are the legacy detectors' JSON (BC-20), so detector errors propagate.
- severity: S2
- root_cause_hint: string containment instead of token matching; identity derived from a mutable display field.
- depends_on / downstream_effects: BC-15, BC-20, event participants.
- owner_gate: identity change needs a versioned migration (CLAUDE.md: never rewrite canonical identities).
- proposed_fix: token-boundary matching for context; stricter, entity-specific context terms; stable registry ids independent of names.
- closure_criterion: the three scenarios resolve as AMBIGUOUS / unchanged id.
- required_tests: resolver unit tests with the synthetic contexts; registry rename keeps entity id.

## BC-22 | Source credibility: static exact-name table; module claims it is not wired, but it is 20% of event confidence
- domain: C
- source_refs: src/source_credibility.py:19-24, 32-57, 81-116; scripts/populate_events.py:583-588; src/events/extractor.py:95-108, 293; src/domain/event_models.py:131-137
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: source_credibility.py:19-24 ("NOT wired into ConfidenceEngine ... doesn't change any recommendation") vs populate_events.py:587 `source_tier=get_source_tier(article.get("source_name"))` and event_models.py:134 `"source_quality": 0.20`
- quote: `exact = SOURCE_TIERS.get(source_name)` / `"source_quality": 0.20,`
- failure_scenario: computed by exact string lookup on 21 names + one prefix rule. Finnhub/Alpha Vantage rows carry publisher strings ("Yahoo", "Reuters" variants, BC-08) that miss the table unless spelled exactly -> "unclassified" 0.4; Google News rows (majority) -> aggregator 0.6 regardless of real publisher (BC-19). Any edit to SOURCE_TIERS changes report-content-v1 hashes and resets first-seen (BC-13). Documentation misstates its role.
- severity: S3
- root_cause_hint: transparency helper repurposed as a scoring input without updating its contract.
- depends_on / downstream_effects: BC-13, BC-23.
- owner_gate: TD-18 decision.
- proposed_fix: correct the docstring; version the tier table; map publishers via news_sources ids.
- closure_criterion: docstring matches usage; tier table version recorded per report.
- required_tests: get_source_tier for provider publisher variants.

## BC-23 | TD-18: constant confidence components; `min_confidence=0.3` can never reject an event
- domain: C
- source_refs: src/domain/event_models.py:131-142; src/events/extractor.py:169-171, 276-299, 364-366; scripts/populate_events.py:491-492, 580-588; TD-18 (register 400-421)
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (code); arithmetic INFERENCE from code
- evidence: weights 0.35/0.25/0.20/0.10/0.10; extraction_certainty >= 0.5 (extractor.py:171); entity_resolution_confidence = 0.5 when no confidences passed (:288; populate passes none); source_quality >= 0.4; temporal 0.5 (event_time never set); corroboration 0.0
- quote: `corroboration=0.0,   # Phase 5's job; honestly zero until then`
- failure_scenario: minimum score = 0.35*0.5 + 0.25*0.5 + 0.20*0.4 + 0.10*0.5 + 0 = 0.43 > 0.30, so the min-confidence gate is inert; scores live in ~0.43-0.56 (TD-18 measured 0.45-0.56), the HIGH band (>=0.7) is unreachable, and 10% of weight is structurally zero. Confidence bands shown or used downstream are misleading.
- severity: S2
- root_cause_hint: components that cannot vary at extraction time.
- depends_on / downstream_effects: BC-17, BC-20, BC-22.
- owner_gate: TD-18 (owner decision: "Not decided here — it changes every event confidence").
- proposed_fix: per TD-18 options, as a new confidence version beside v1.
- closure_criterion: decision recorded; gate either removed or reachable.
- required_tests: unit test asserting the minimum achievable score vs the threshold.

## BC-24 | `_hydrate` child-row ordering fix (12 Nov) — verify only
- domain: C
- source_refs: src/data_access/event_repository.py:301-351; tests/data_access/test_event_hydration_order.py:59-87
- status: IMPLEMENTED-TESTED-STATIC (test file UNTRACKED, repository change uncommitted: not deployed; tests not run)
- evidence_label: CONFIRMED (code)
- evidence: event_repository.py:316-317 `ORDER BY entity_id, role`, :322-323 `ORDER BY article_id`, :326 and :329 ORDER BY instrument_id / sector_id; HEAD version has no ORDER BY in _hydrate (git show HEAD grep)
- quote: `"SELECT * FROM event_participants WHERE event_id = ? " "ORDER BY entity_id, role"`
- failure_scenario: none for the fix. Note: ordering is deterministic but alphabetical, so "first PRIMARY participant" consumers inherit the BC-15 problem.
- severity: S3
- root_cause_hint: n/a
- depends_on / downstream_effects: BC-15
- owner_gate: commit/deploy.
- proposed_fix: commit with its test.
- closure_criterion: on main and scheduled.
- required_tests: existing file (4 tests by name).

## BC-25 | Report retention deletes when an archive file is only partially readable (fail-open)
- domain: C
- source_refs: scripts/populate_events.py:668-678; src/events/retention.py:378-401; src/data_access/article_archive.py:236-258, 284-305
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: article_archive.py:249-255 (unreadable file: rest abandoned, recorded only in stats.files_unreadable); :301-305 `contains()` -> False for ids not read; retention.py:395-401 (not live and `archive_contains` False -> DELETE_ARTICLE_GONE); populate_events.py:668-678 builds the plan without checking archive.stats.files_unreadable (the completeness refusal at :475-480 applies only to the opt-in --include-archived scan)
- quote: `plan.decisions.append(RetentionDecision(event_id, DELETE_ARTICLE_GONE, f"article {article_id} is in neither the live table nor the archive"))`
- failure_scenario: articles_2026-07.jsonl.gz has a corrupt gzip member midway (or a truncated copy on the runner). Reports for July articles whose records lie after the damage are not live and "not archived" -> deleted with their children and article_event_links in T1 -> canonical ids change on re-fusion and research_observations/event_studies dangle: the TD-20 loss chain via a different trigger.
- severity: S2 (S1 downstream for research)
- root_cause_hint: absence-of-evidence treated as evidence when the evidence source is known to be incomplete.
- depends_on / downstream_effects: TD-20, TD-27, fuse_events.
- owner_gate: none
- proposed_fix: if archive.stats.files_unreadable is non-empty (or no archive files exist while archived months are expected), downgrade every DELETE_ARTICLE_GONE to KEEP_UNRESOLVED and fail loudly.
- closure_criterion: with a damaged archive, the plan deletes nothing.
- required_tests: temp db + temp archive with truncated gzip member -> zero deletions, warning emitted.

## BC-26 | `populate_events.py --apply` timestamp rewriting vs D6/D8 — deployed vs working tree
- domain: C
- source_refs: .github/workflows/pipeline.yml:151; scripts/populate_events.py:701-743 (working tree); git show HEAD:scripts/populate_events.py (lines ~317-318: `repo.save(event)`, `repo.link_article(...)`); src/data_access/event_repository.py:222-247; src/events/content_hash.py (UNTRACKED); D6, D8, TD-36
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: HEAD (committed) populate calls `repo.save(event)` (commit=True) with a fresh `detection_time = datetime.now(timezone.utc)` (extractor.py:344) and `link_article` INSERT OR REPLACE (event_repository.py:243-246, refreshes created_at); no content-hash comparison exists at HEAD (content_hash.py is untracked). Working tree: D8 preserved for unchanged content (BC-13), links keep created_at (ON CONFLICT DO NOTHING, :235-242), but changed content still overwrites first-seen and ingestion_time is rewritten (BC-12).
- quote: (HEAD) `repo.save(event)` / (tree) `first_seen[preserve_report_first_seen(repo.get(event.event_id), event)] += 1`
- failure_scenario: committed code that pipeline.yml runs overwrites events.created_at / detection_time and article_event_links.created_at on every scheduled run for every re-extracted report — first-seen evidence is destroyed each run (conflicts with D8). The working-tree fix is not deployed; even after deployment, any content change destroys the prior version's availability (conflicts with D6: "changed content creates a new version ... history is immutable") and the next run backfills ingestion_time into historical rows without an authorization record (TD-36 note).
- severity: S2
- root_cause_hint: D6 version store not built; D8 fix uncommitted.
- depends_on / downstream_effects: BC-12, BC-13, BC-14; fusion decided_at (Q2, out of this domain).
- owner_gate: D6, D8 (D8 explicitly "does not authorize Stage 1 code or deployment"), Q1, TD-36 backfill.
- proposed_fix: owner decides deployment of Stage 1; implement D6 versions before enabling the ingestion_time write on historical rows.
- closure_criterion: two consecutive scheduled runs leave created_at/detection_time/link created_at unchanged for unchanged reports, and changed reports produce a version row.
- required_tests: hermetic two-run test on a temp db copy (exists in tests/events/test_td35_stage1_timestamp_preservation.py by name; add a changed-content version test).

## BC-27 | Article timestamp provenance (collected_at / stored_at / ingested_at; Q3)
- domain: B
- source_refs: src/models.py:47-48, 54-70; src/finnhub_news_collector.py:108-123; src/alpha_vantage_news_collector.py:119-135; src/news_database.py:110-121; scripts/migrate_news_to_canonical.py:170-176; src/domain/news_models.py:127-132 (HEAD diff); src/events/extractor.py:50-81
- status: BLOCKED-BY-DECISION (Q3 open); code behaviour CONFIRMED
- evidence_label: CONFIRMED (code)
- evidence: collected_at = per-object `datetime.now(UTC)` at NewsArticle construction (models.py:48) i.e. parse time, not HTTP fetch time; Finnhub/AV set it per item after the response; stored_at = insert time (news_database.py:121); canonical ingested_at = collected_at only (migrate :176, no stored_at fallback); events.ingestion_time = ingested_at or collected_at (extractor.py:50)
- quote: `collected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))`
- failure_scenario: (1) collected_at is "first seen" only for the first INSERT: re-collection is IGNORED, which correctly preserves first-seen (D8 spirit). (2) collected_at is when the platform parsed the item, while the row only becomes usable at stored_at (seconds to 22 minutes later per TD-36 report) and durable only after publication (D10): which clock is "available" is exactly Q3. (3) Finnhub returns items up to 7 days old and Google News 60 days old, so published_at << collected_at for many rows; any cutoff on published_at is platform look-ahead (TD-35). (4) AV published_at timezone assumed UTC (BC-11, UNVERIFIED).
- severity: S1 (until Q3 resolved and applied to cutoffs)
- root_cause_hint: three clocks, no recorded semantics until TD-35/36.
- depends_on / downstream_effects: BC-14, BC-19, TD-35.
- owner_gate: Q3; D7 (no news_articles.stored_at for now); D10.
- proposed_fix: after Q3, record the chosen availability clock per article and use it in every cutoff; record per-run fetch time from the run ledger.
- closure_criterion: Q3 decided; one documented clock used by features/cutoffs.
- required_tests: synthetic article with published < collected < stored -> cutoff respects the decided clock.

## BC-28 | Provider licensing / terms documentation gaps
- domain: B
- source_refs: docs/quanonic/DATA_PROVENANCE_AND_SOURCE_CATALOG.md:81-90; src/sources.py:12-38; src/google_news_sources.py:24-30; src/finnhub_news_collector.py; src/alpha_vantage_news_collector.py; src/rss_collector.py:97-109
- status: ABSENT/NOT-IMPLEMENTED
- evidence_label: CONFIRMED (doc)
- evidence: provenance catalog §7 lists Polygon, IBKR, yfinance, BVB, crypto; redistribution "No licence review ... NOT VERIFIED"; no row for the 13 RSS publishers, Google News search RSS (self-described as undocumented), Finnhub or Alpha Vantage news terms; rss_collector.py:104-108 sends a spoofed browser User-Agent to bypass a source's bot block (Profit.ro)
- quote: `| Redistribution | No licence review of redistributing provider data (e.g. on the public dashboard) is recorded | NOT VERIFIED |`
- failure_scenario: article titles/summaries are stored, archived in git (data/archives) and shown on a public dashboard (docs/index.html) without a recorded licence basis; a deliberate UA spoof to defeat a publisher's bot block may breach that site's terms. Not a code defect; governance gap.
- severity: S3
- root_cause_hint: catalog covers market data, not news.
- depends_on / downstream_effects: BC-19
- owner_gate: OWNER DECISION (legal/terms review).
- proposed_fix: add a per-provider terms row (RSS publishers, Google News, Finnhub, AV) with source, date checked and allowed use; decide on the UA spoof.
- closure_criterion: every collector has a catalog row with evidence tag.
- required_tests: none (documentation); optional static test that every source in sources.py has a catalog entry.

## Not verifiable
- Production data facts (row counts, frequency of url='' rows, naive/non-UTC published_at, duplicate_of rewrites that already occurred, 83% Google News share, NULL ingestion_time counts): PROTECTED/INACCESSIBLE — data/marketlens.db and all databases were not opened.
- Whether archived months on the runner are complete/readable (BC-25 trigger): PROTECTED/INACCESSIBLE (data/archives content not opened).
- External API semantics: Alpha Vantage multi-ticker AND semantics and time_published timezone; Finnhub rate limits and URL redirect form; Google News `when:Nd` behaviour and terms: UNVERIFIED (no network allowed).
- Which workflows are actually scheduled/run on GitHub (deployment): NOT VERIFIED (no gh/API); statements are based on committed workflow files only.
- Test outcomes: no test was run (owner freeze C1-C4); IMPLEMENTED-TESTED-STATIC means test source exists only.
- SQLite row order for the unordered live entity query (BC-15) is INFERENCE from the PK index, not executed.
- src/providers/registry_adapter.py `_slugify`, src/news/* internals, src/events/identity.py and fingerprint.py, src/fusion/* were not read in full; findings touching them are limited to the cited call sites.
- Section 3 compliance: no repository file modified; no helper scripts were written (tmp_bc not created); git used read-only with --no-optional-locks.
