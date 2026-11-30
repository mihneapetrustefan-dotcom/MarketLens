# M03 — Default vs versioned decisions (brief §7.0)

> Status of everything below: **implemented locally, committed only locally, not deployed.** No workflow was
> changed to select a new version; nothing here runs on GitHub until it is committed, pushed and scheduled.

## The rule applied

| Class | Meaning | Applied to |
|---|---|---|
| **Default** | Replaces current behaviour. Prevents corruption, loss or misrecording **going forward** without changing the value of research outputs already stored. | history-preserving writes, refusals with a named reason, fetch outcomes, vintage/partial-bar/benchmark price fixes, deterministic tie-breaks, the calendar coverage fix |
| **Default (additive provenance)** | New columns or tables that only record more information. | provider/publisher/channel, link first-seen provenance, fetch-outcome tables, cluster membership, revision logs |
| **New version, opt-in** | Changes *which* events, links, groups, labels, studies, observations, features, attributes or outcomes enter research populations, or their values. v2 coexists with v1 (separate table or version-keyed rows); readers select a version explicitly; v1 rows are never overwritten. Promotion = OG-1 / owner decision. | the version strings in the registry below |

No v1 row, label, outcome, canonical identity, fingerprint or recipe was rewritten (D3). `fusion_timeline` was not
touched (D5). No D6 report versions were implemented (OG-4). `QUANT_PIT_PATH` was not enabled; Outcome v2 was not
promoted; no price was re-based.

## Version registry introduced by M03

| Version string | Item | What changes | Storage beside v1 | How it is selected | Default |
|---|---|---|---|---|---|
| `corroboration-v2` | QB-046 | corroboration/state with **resolved** contradictions filtered out | `canonical_event_corroboration` (keyed by canonical id + derivation version) | readers must query it explicitly; v1 `canonical_events.state` unchanged | computed and stored each fuse run; **no reader switched** |
| `denial-markers-v2` | QB-047 | word boundaries, negation window (`NEGATION_WINDOW=3`), object required, no forced merge | in-memory comparison only | `fuse_events.py --denial-markers denial-markers-v2` (refused with `--apply`: it would rewrite v1 canonical rows) | v1 |
| `research-labels-own-source-v1` | QB-192 | stage 6 deletes only the label names it writes | — (writer rule) | always | **Default** (prevents loss of foreign labels) |
| `attribution-v2` | QB-120 | subjects attributed on a non-settled outcome are re-diagnosed, with a revision row; one primary per (subject, horizon, method) | rows keyed by `method_version = attribution-v2` | `attribute_errors.py --method-version attribution-v2` | v1 (scheduled run unchanged) |
| `memory-v2` | QB-123 | identity includes outcome and attribution versions; an "unknown" primary from a non-settled outcome is INCOMPLETE | `trading_experiences_v2` | `build_memory.py --memory-version memory-v2` | v1 |
| `cluster-v1` (news) | QB-020, QB-021, QB-027 | cross-source groups: distinct-source size, deterministic id, cross-run linking to stored rows, source = publisher when recorded; cross-source members are not `duplicate_of` | `article_cluster_members` (legacy store), `article_clusters` (canonical) | `DuplicateDetector(grouping="cluster-v1")`, `process_articles(detector=…, stored=…)`, `migrate_news_to_canonical.py --duplicate-rule cluster-v1` | legacy |
| `url-normalization-v2` | QB-023 | scheme/host case, http→https, `www.`/`m.`/`amp.`, default port, trailing slash, AMP suffix/param, sorted query | rows stored under the v2 spelling | `NewsCleaner(url_normalization="url-normalization-v2")` | v1 |
| `taxonomy-v2` | QB-034 | whole-phrase matching for event types, negations and attributes | library (`classify_v2`, `extract_attributes_v2`) | caller passes v2 explicitly | v1 (pipeline wiring = OG-1) |
| `resolver-context-v2` | QB-038 | context aliases must match as whole tokens | resolution results only | `EntityResolver(context_matching="resolver-context-v2")` | v1 |
| `roles-title-position-v1` | QB-033 | PRIMARY = first title mention; no title mention = UNKNOWN | library (`title_mention_roles`) | explicit caller | v1 SQL row order unchanged |
| `entity-links-v2` | QB-037 | PIT link universe: only links first produced at or before the cutoff; unprovenanced legacy links excluded | `article_entity_link_provenance` (additive, default) | `links_known_at(conn, cutoff)` | v1 readers unchanged |
| `source-tiers-v2` | QB-039 | publisher-first, normalised spelling | `SOURCE_TIERS_V2` | `get_source_tier_v2` | **v1 table frozen** (D8 first-seen clocks via QB-031) |
| `valuation-v2` | QB-067 | valuation reads the latest bar whose **close was knowable** (`close_available_at`) | enters the backtest fingerprint only when not v1 (like M02 `sizing_version`) | `BacktestConfiguration(valuation_version="valuation-v2")`, `PriceRepository(…, valuation_version=…)` | v1; every v1 fingerprint unchanged (tested) |
| `research-sources-v1` | QB-070 | studies read only the split-adjusted research source (`polygon`) | — (reader rule) | `build_event_studies.py --price-sources research-sources-v1` | `all-sources` |
| `feature-inputs-v2` | QB-092 | bar finality (fetched before close = not used) + price-basis guard | `research_features_inputs_v2` (ON CONFLICT DO NOTHING) | `compute_features.py --feature-inputs feature-inputs-v2` | v1 |

## Per-item classification and justification

### Phase 1 — WP-2

| Item | Change | Class | Justification |
|---|---|---|---|
| QB-024 | legacy `NewsDatabase.archive_old_articles` raises and points to the script | Default | prevents destruction of an archive; no caller in production |
| QB-025 | `reduce_database_size.py` archives `raw_articles` with the verified hand-off before any delete; no implicit archive location (explicit `--archive-dir`, its own directory) | Default | Q-M03-3; prevents loss (review: a default beside the database lost payloads on a CI runner) |
| QB-030 | `EventRepository.save(commit=True)` reconciles owned child rows in the same transaction; added evidence kept | Default | prevents stale children; D6 versions are OG-4 (DEFERRED) |
| QB-042 | retention keeps every report while any archive file is unreadable | Default | fail closed; prevents loss |
| QB-044 | deterministic `contradiction_id`, `ON CONFLICT DO NOTHING`, view `fusion_contradictions_dedup_v1` | Default | stops duplication going forward; legacy rows never deleted; the view is read-only |
| QB-045 | review cases upserted without touching `resolved` or `created_at` | Default | history-preserving write |
| QB-046 | append-only `fusion_contradiction_resolutions`; `corroboration-v2` stored beside v1 | Default (table) + **opt-in version** (state) | the resolution log only records; filtering resolved contradictions changes canonical state → v2 beside v1 |
| QB-054 | double-run snapshot test over every fusion table except `fusion_timeline` | Default | test only |
| QB-079 | study child rows reconciled in the same transaction | Default | prevents stale rows |
| QB-082 | a final `pit_event_baselines` row is kept whole; every distinct recomputation to `pit_event_baseline_revisions` once | Default | history-preserving write; the stored row stays internally consistent (review) |
| QB-118 | outcome agreement predicate includes `inputs_digest`, `abnormal_return`, `error` | Default | a changed recomputation becomes a recorded revision instead of passing as "agreeing" (misrecording) |
| QB-120 | `attribution-v2` re-diagnosis of non-settled outcomes (opt-in); replace-on-change with a revision row and at most one primary, for every method version (default) | **Opt-in version** + Default (write rule) | re-diagnosis changes attribution values → v2; the write rule only stops a recompute from leaving two primaries and logs what it replaces (review finding 7: stated explicitly here, v1 diagnoses themselves are unchanged) |
| QB-123 | `memory-v2` in its own table; rebuild changes logged to `trading_experience_revisions` | **Opt-in version** (v2) + Default (revision log) | identity change = new version |
| QB-189 | `open_pipeline_db` over M02 `resolve_db` (busy_timeout, FK pragma on new connections, report-only FK check) | Default | M02 dry-run semantics unchanged (tested) |
| QB-191 | `research_feature_revisions` (Q-M03-2); key unchanged | Default | additive history |
| QB-192 | `research-labels-own-source-v1` delete scope + `research_label_revisions` | Default | prevents loss of foreign labels; v1 label values unchanged |
| QB-193 | explicit supersession; additive UNIQUE index on current `predictions(trained_model_id, observation_id)` behind `--apply`; the outcome pipeline changes its subjects only after that migration | Default (owner-gated) | refuses on duplicates, never deletes; which predictions are measured changes only through the owner's explicit migration (review finding 6: it used to change by default) |
| QB-195 | `execution_fills`: `ON CONFLICT(fill_id) DO UPDATE` commission fields only; deterministic fallback `fill_id` | Default | an idempotency conflict never deletes; applies to new fills only |
| QB-196 | governance/audit sites append-only with `governance_revisions`; protected window never downgraded | Default | history-preserving; guard strictly stronger |
| QB-197 | `table_owners.py` + static owner test | Default | static |
| QB-241 | additive UNIQUE index on `signals.signal_identity_hash` behind `--apply` | Default | refuses on duplicates, never deletes |

### Phase 2 — WP-3

| Item | Change | Class | Justification |
|---|---|---|---|
| QB-019 | existing `news_articles.duplicate_of` never rewritten | Default | prevents history rewrite |
| QB-020 | `cluster-v1` duplicate rule (opt-in) + `article_clusters` membership (always) | Opt-in version + Default (additive) | which rows are duplicates changes the population |
| QB-021 | `cluster-v1` grouping | **Opt-in version** | group sizes feed corroboration counts |
| QB-022 | URL-less articles refused with `missing_url`, recorded in `article_ingest_refusals` | Default | prevents silent loss |
| QB-023 | provider/publisher/channel columns (always); `url-normalization-v2` (opt-in) | Default (additive) + opt-in version | URL identity decides which rows are stored |
| QB-026 | bounded retry with backoff; per-source outcomes in `news_fetch_outcomes` | Default | prevents silent loss; outcome rows are additive |
| QB-027 | Google News publisher + channel recorded (always); grouping by publisher inside `cluster-v1` | Default (additive) + opt-in (grouping) | |
| QB-033 | `roles-title-position-v1` | **Opt-in version** | changes primary participants |
| QB-034 | `taxonomy-v2` | **Opt-in version** | changes event types/attributes |
| QB-037 | link first-seen provenance (always, new links); `entity-links-v2` PIT rule (opt-in) | Default (additive) + opt-in | changes the link universe |
| QB-038 | `resolver-context-v2` | **Opt-in version** | changes which links exist |
| QB-039 | docstring corrected; `source-tiers-v2` added; v1 table unchanged | Opt-in version | editing v1 would reset D8 clocks (QB-031) |
| QB-047 | `denial-markers-v2` | **Opt-in version** | changes contradictions/state |
| QB-050 | candidate tie-break on sorted report ids, never on uuid4 | Default | deterministic tie-break (brief §7.0 example) |
| QB-060 | vintage check on every overlapping fetch; open vintage honoured on every path | Default | prevents mixed bases |
| QB-061 | failed/forbidden fetch never recorded as coverage; `price_fetch_outcomes` | Default | prevents misrecording |
| QB-062 | daily bars stored only once close and extended-hours volume are knowable | Default | prevents misrecording |
| QB-063 | minute fetches refused while a daily vintage is open | Default | prevents mixed bases |
| QB-067 | `valuation-v2` entering the fingerprint when not v1 | **Opt-in version** | changes valuations/backtest results |
| QB-068 | benchmark uses `plan_daily_fetch`; a vintage needs split-sized evidence (`BENCHMARK_SPLIT_EVIDENCE=0.20`) | Default | prevents a false permanent SPY freeze |
| QB-070 | `research-sources-v1` | **Opt-in version** | changes study inputs |
| QB-092 | `feature-inputs-v2` in `research_features_inputs_v2` | **Opt-in version** | changes feature values |
| QB-250 | verifier calendar extended through 2028 (`TABLE_END=2028-12-31`) | Default | coverage fix; verifier only |
| QB-254 | verified only (M02: `--archive-dir` required and must exist) | — | no change |

## What an operator will see change by default (no flag)

1. URL-less articles are refused and recorded instead of silently vanishing (`article_ingest_refusals`).
2. Each daily run records per-source fetch outcomes (`news_fetch_outcomes`); flaky sources are retried up to
   `RETRY_ATTEMPTS=3` with backoff (2 s, 4 s; cap 30 s), so a run can take longer when a source is down.
3. A failed or forbidden price fetch is no longer marked covered: it is retried on the next run and listed in
   `price_fetch_outcomes`; partial-session bars are dropped; minute fetches are refused while a daily vintage is
   open; SPY no longer opens a vintage on a sub-split revision.
4. Re-running fusion no longer duplicates contradictions or reopens resolved review cases.
5. Revision tables appear on the write paths that now log changed recomputations instead of overwriting.
6. `scripts/reduce_database_size.py` prunes `raw_articles` only with an explicit `--archive-dir` (its own directory,
   preserved before publication); the current workflows pass none, so they prune no raw payloads until M04.
