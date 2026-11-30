# M03 — Change manifest

> Every file M03 created or edited: its state before M03 (from `baseline_hashes.txt` and HEAD), the SHA-256
> before and after (first 12 hex digits; full values in `baseline_hashes.txt` / `postflight_hashes.txt`), its
> line-ending style before→after, and what changed. Generated from the working tree, then reviewed.
> `core.autocrlf=true`: a file clean at HEAD is stored LF in its blob and checked out CRLF, so its EOL
> column shows the blob style and the working style; M03's edit scripts preserved each file's existing style.
> Status: implemented locally, not deployed.

Pre-state counts: modified before M03: 29, untracked before M03: 15, clean at HEAD: 31, new in M03: 26 — total 101.

| Path | State before M03 | SHA-256 before | SHA-256 after | EOL | Change |
|---|---|---|---|---|---|
| `.github/workflows/tests.yml` | modified before M03 | `e54ce4ebb155` | `8e47a77268d5` | LF→LF | Phase 0 (a): the comment no longer spells the protected-test opt-in variable name (the M02 workflow-text guard flagged it) |
| `docs/TECHNICAL_DEBT_REGISTER.md` | modified before M03 | `21cb00d232ae` | `2325ade29e0e` | CRLF→CRLF | one dated M03 entry appended at the end (LF like its tail); the original 266,026-byte prefix is byte-identical |
| `docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md` | untracked before M03 | `0f3cb7f98a35` | `7dec3c7423c8` | LF→LF | documentation update (implemented locally, not deployed) |
| `docs/quanonic/DATA_PROVENANCE_AND_SOURCE_CATALOG.md` | untracked before M03 | `daa09277e966` | `cf0a5b390447` | LF→LF | documentation update (implemented locally, not deployed) |
| `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | untracked before M03 | `840884fb3243` | `7ee4642f5c6e` | LF→LF | documentation update (implemented locally, not deployed) |
| `docs/quanonic/POINT_IN_TIME_METHODOLOGY.md` | untracked before M03 | `ecffa6a962a1` | `d110a39fee2b` | LF→LF | documentation update (implemented locally, not deployed) |
| `docs/quanonic/SIGNALS_OUTCOMES_AND_ATTRIBUTION.md` | untracked before M03 | `c549065dbfec` | `2abe56301faa` | LF→LF | documentation update (implemented locally, not deployed) |
| `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | untracked before M03 | `413f8a3da33d` | `96d1a0c0b5af` | LF→LF | documentation update (implemented locally, not deployed) |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md` | new in M03 | `—` | `406e8cb96a1d` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/CHANGE_MANIFEST.md` | new in M03 | `—` | `cf1f46c90a19` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/CHECKPOINT.md` | new in M03 | `—` | `01e09f4fab47` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/CLOSURE_MATRIX.md` | new in M03 | `—` | `b6cdba22920d` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/COMMIT_RECORD.md` | new in M03 | `—` | `52377658e80b` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/OWNER_DECISIONS_TOUCHED.md` | new in M03 | `—` | `dca696a0db9a` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/REGRESSION_REPORT.md` | new in M03 | `—` | `e8ac7b403dc2` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/STATIC_CHECKS.md` | new in M03 | `—` | `010e312d9068` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/VERSIONING_DECISIONS.md` | new in M03 | `—` | `35cdd0eda69a` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/baseline_hashes.txt` | new in M03 | `—` | `989e3ef89371` | —→LF | M03 deliverable |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/postflight_hashes.txt` | new in M03 | `—` | `e3b0c44298fc` | —→- | M03 deliverable |
| `run_daily.py` | modified before M03 | `6de5b00deab4` | `dd769b96fbfe` | CRLF→CRLF | QB-026: aggregates the collectors' per-source fetch outcomes into `news_fetch_outcomes`; warns on failed sources |
| `scripts/backfill_article_entities.py` | modified before M03 | `6617e738ead7` | `b63f809ce2ef` | CRLF→CRLF | QB-037: records first-seen link provenance (resolver version, registry digest, method) for every link written |
| `scripts/build_event_studies.py` | modified before M03 | `21151082b2a3` | `e9f613653a11` | CRLF→CRLF | QB-079 child rows reconciled in one transaction; QB-070 `--price-sources`; QB-189 `open_pipeline_db` |
| `scripts/build_research_observations.py` | modified before M03 | `720c6c878b04` | `cdb93ffd4d58` | CRLF→CRLF | QB-192 deletes only its own label names + label revisions; QB-191 feature revisions; QB-189 |
| `scripts/cache_price_candles.py` | modified before M03 | `6afa5be0379b` | `4bcc44b3df53` | CRLF→CRLF | QB-060 vintage check on every overlapping fetch, overlap anchored at / widened to a stored session; QB-061 fetch outcomes, failures never coverage; QB-062 partial bars dropped; QB-063 minute refusal under an open vintage; QB-068 benchmark plan + split evidence; QB-189 |
| `scripts/compute_features.py` | modified before M03 | `89541c797721` | `091e789f7ed9` | CRLF→CRLF | QB-191 feature revisions; QB-092 `--feature-inputs feature-inputs-v2` → `research_features_inputs_v2` (literal SQL for the owner scan); QB-189 |
| `scripts/data_health_report.py` | new in M03 | `—` | `642e495fb0c5` | —→LF | NEW (Phase 3): read-only data-health report |
| `scripts/fuse_events.py` | modified before M03 | `5915307feaec` | `930b61537d45` | CRLF→CRLF | QB-044 deterministic contradiction ids; QB-045 review-case upsert; QB-046 corroboration-v2 + resolutions; QB-047 `--denial-markers` (refused with --apply); QB-189; prune removes the pruned row's corroboration state |
| `scripts/migrate_news_to_canonical.py` | modified before M03 | `e4ac543397ad` | `eea614b15757` | CRLF→CRLF | QB-019 existing duplicate_of preserved; QB-020/021 `--duplicate-rule cluster-v1` + `article_clusters`; QB-189 |
| `scripts/migrate_unique_indexes.py` | new in M03 | `—` | `8585b1360aeb` | —→LF | NEW (QB-193/QB-241): additive UNIQUE indexes, only with --apply, refusal (exit 3) on duplicates |
| `scripts/populate_events.py` | modified before M03 | `ac9852a5419a` | `bfc0d76672c6` | CRLF→CRLF | QB-042: retention suspended while an archive file is unreadable; retention reads --archive-dir like the scan |
| `scripts/reduce_database_size.py` | modified before M03 | `a80d43a31e55` | `83060cfe37e6` | CRLF→CRLF | QB-025: raw payloads archived with the verified hand-off before any delete; explicit --archive-dir only (own directory, protected refused) |
| `src/alpha_vantage_news_collector.py` | clean at HEAD | `881bd4daae15` | `943d17b4ddbb` | blob LF (checkout CRLF)→CRLF | QB-026 bounded retry + outcomes; QB-023 provider/publisher/channel |
| `src/attribution/pipeline.py` | clean at HEAD | `c07894e839c3` | `af4026715517` | blob LF (checkout CRLF)→CRLF | QB-120 `attribution-v2` re-diagnosis, `error_attribution_revisions`, `attribution_subject_basis`, one primary per key |
| `src/autoresearch/audit.py` | clean at HEAD | `87ced4e8cd8e` | `4017f72bde23` | blob LF (checkout CRLF)→CRLF | QB-196: `autoresearch_audit` append-only |
| `src/autoresearch/governance.py` | clean at HEAD | `bf33502bf70d` | `3a6b0b538de4` | blob LF (checkout CRLF)→CRLF | QB-196: protected windows never downgraded (`WindowDowngradeRefused`), upgrades recorded in `governance_revisions` |
| `src/backtest/calendar.py` | clean at HEAD | `f7b51b6d7dc4` | `a3a60a70e673` | blob LF (checkout CRLF)→CRLF | QB-067: `bar_known_at_or_before` (valuation-v2) |
| `src/backtest/engine.py` | modified before M03 | `866f1abaa13c` | `4bf00a61819d` | CRLF→CRLF | QB-067: `_valuation_bar` selects the valuation version |
| `src/challengers/workflow.py` | clean at HEAD | `fe15e708de49` | `b5fceaec46e2` | blob LF (checkout CRLF)→CRLF | QB-196: `challenger_audit` append-only |
| `src/data_access/article_archive.py` | modified before M03 | `ee8844623e2d` | `1fe12e7cde74` | LF→LF | QB-042: `incomplete_reasons` (damaged month, missing directory) |
| `src/data_access/connection.py` | new in M03 | `—` | `34ba585da578` | —→LF | NEW (QB-189): `open_pipeline_db`, `transaction`, `foreign_key_report` over M02 `resolve_db` |
| `src/data_access/entity_repository.py` | clean at HEAD | `8ceae44096e1` | `f81e23ddfc38` | blob LF (checkout CRLF)→CRLF | QB-196: `entity_identity_changes` append-only |
| `src/data_access/event_repository.py` | modified before M03 | `464ef8d38fec` | `f9e38c0fef3e` | CRLF→CRLF | QB-030: `save(commit=True)` reconciles owned child rows; added evidence kept |
| `src/data_access/execution_repository.py` | modified before M03 | `770075ae5adb` | `a022e0c4e2b1` | CRLF→CRLF | QB-195: `execution_fills` ON CONFLICT(fill_id) DO UPDATE commission only; no delete on idempotency conflict |
| `src/data_access/governance_history.py` | new in M03 | `—` | `5729fe9821e1` | —→LF | NEW (QB-196): `governance_revisions` + `record_revision` |
| `src/data_access/paper_repository.py` | modified before M03 | `d8a18d9d94d7` | `5c62de4851a2` | CRLF→CRLF | QB-196: `paper_control_actions` one append-only policy |
| `src/data_access/pit_schema.py` | untracked before M03 | `0ba2c113b020` | `e8434fe9a407` | LF→LF | QB-082: `pit_event_baseline_revisions` schema |
| `src/data_access/portfolio_repository.py` | clean at HEAD | `c9ae92ad08c1` | `161e57877009` | blob LF (checkout CRLF)→CRLF | QB-196: a re-evaluated risk decision keeps the earlier one in a revision row |
| `src/data_access/price_cache_schema.py` | modified before M03 | `c0e7f489ee81` | `865f6bfa2155` | CRLF→CRLF | QB-061: `price_fetch_outcomes` table |
| `src/data_access/signal_repository.py` | modified before M03 | `1c6b0054f8ae` | `ab7d5011454f` | CRLF→CRLF | QB-241: signals no longer written with INSERT OR REPLACE |
| `src/data_access/table_owners.py` | new in M03 | `—` | `77e60761b0a3` | —→LF | NEW (QB-197): declared owner per production table (generated, reviewed) |
| `src/data_access/unique_index_migrations.py` | new in M03 | `—` | `9b6796efa4ef` | —→LF | NEW (QB-193/QB-241): duplicate counts, plan (read-only), apply |
| `src/domain/attribution_models.py` | clean at HEAD | `4999db04472c` | `f6d1ddeb1187` | blob LF (checkout CRLF)→CRLF | QB-120: `ATTRIBUTION_METHOD_VERSION_V2` |
| `src/domain/backtest_models.py` | modified before M03 | `6b08098198a5` | `71cb58b1600c` | CRLF→CRLF | QB-067: `valuation_version` (fingerprint only when not v1) |
| `src/domain/memory_models.py` | clean at HEAD | `32a9219a3ae0` | `601e6e53e33d` | blob LF (checkout CRLF)→CRLF | QB-123: memory-v2 identity includes outcome + attribution versions; v1 ids unchanged |
| `src/duplicate_detector.py` | clean at HEAD | `24136e79c8d2` | `494f3609bd94` | blob LF (checkout CRLF)→CRLF | QB-021/QB-027: opt-in `cluster-v1` grouping (distinct-source size, deterministic id, stored rows, publisher identity); legacy unchanged |
| `src/entities/link_provenance.py` | new in M03 | `—` | `62b518c8b582` | —→LF | NEW (QB-037/QB-033): link provenance, `links_known_at` (entity-links-v2), `title_mention_roles` (roles-title-position-v1) |
| `src/entities/resolver.py` | clean at HEAD | `04ad08e9e598` | `23cf9474cece` | blob LF (checkout CRLF)→CRLF | QB-038: `resolver-context-v2` (opt-in) |
| `src/events/extractor.py` | modified before M03 | `bdb1d15f04e7` | `7dea540c0d0a` | CRLF→CRLF | QB-034: `classify_v2`, `extract_attributes_v2` (taxonomy-v2, opt-in) |
| `src/events/retention.py` | modified before M03 | `e3da1153114f` | `5860f6040427` | LF→LF | QB-042: `archive_incomplete` suspends deletions |
| `src/execution/adapters/ibkr/gateway.py` | modified before M03 | `28806b1c2461` | `228dfbd6da51` | CRLF→CRLF | Phase 0 (a): a transport error during paper verification refuses the order with that error's reject code (guard at least as strict) |
| `src/execution/adapters/ibkr/mapper.py` | modified before M03 | `50df96b9ffe0` | `8c8f9b2fb82a` | CRLF→CRLF | QB-195: deterministic `fallback_fill_id` |
| `src/execution/adapters/ibkr/mock_transport.py` | modified before M03 | `a342aafa6bfe` | `8aef5651d5bd` | CRLF→CRLF | Phase 0: mock realized P&L net of commission (O-M03-1) |
| `src/finnhub_news_collector.py` | clean at HEAD | `20b0c659c283` | `2d009baa7c68` | blob LF (checkout CRLF)→CRLF | QB-026 bounded retry + outcomes; QB-023 provider/publisher/channel |
| `src/fusion/blocking.py` | clean at HEAD | `90d80221ac16` | `4b3202959079` | blob LF (checkout CRLF)→CRLF | QB-050: tie-break on sorted report ids, never the uuid4 engine id |
| `src/fusion/corroboration.py` | clean at HEAD | `edd6046a2766` | `aabea4f0e722` | blob LF (checkout CRLF)→CRLF | QB-047: `denial-markers-v2` (opt-in); v1 named and unchanged |
| `src/fusion/engine.py` | clean at HEAD | `fdae4e1fbd64` | `fcf69477d39e` | blob LF (checkout CRLF)→CRLF | QB-047: `denial_markers_version` (v2: no forced merge) |
| `src/fusion/resolutions.py` | new in M03 | `—` | `be7bac08ac32` | —→LF | NEW (QB-044/QB-046): resolutions log, dedup view, corroboration-v2 state |
| `src/impact/pit_study.py` | untracked before M03 | `767516feb61a` | `bb6c42b77ac9` | LF→LF | QB-082: a final baseline row kept whole; each distinct recomputation logged once |
| `src/impact/polygon_connector.py` | clean at HEAD | `733119ad3daa` | `16bbd34647ac` | blob LF (checkout CRLF)→CRLF | QB-061: `FetchResult` with ok/reason/status |
| `src/memory/experience.py` | clean at HEAD | `1a32f033ee4d` | `fc3bc7dea901` | blob LF (checkout CRLF)→CRLF | QB-123: rebuild revisions; memory-v2 rows in `trading_experiences_v2` (literal SQL) |
| `src/modeling/inference.py` | modified before M03 | `93439c09ad33` | `208b804b8cab` | CRLF→CRLF | QB-193: explicit supersession; a stored prediction is never rewritten |
| `src/models.py` | clean at HEAD | `4d36d8830f93` | `b4f92ee2783c` | blob LF (checkout CRLF)→CRLF | QB-023/QB-027: `provider`, `publisher`, `channel` on NewsArticle |
| `src/news/fetch_outcomes.py` | new in M03 | `—` | `be989e1559b6` | —→LF | NEW (QB-026): `with_retry`, `FetchOutcomes`, `persist_outcomes` |
| `src/news_cleaner.py` | clean at HEAD | `e3d1da3daa63` | `f66147c2e67d` | blob LF (checkout CRLF)→CRLF | QB-023: opt-in `url-normalization-v2`; v1 unchanged |
| `src/news_database.py` | clean at HEAD | `07e063f87beb` | `6a835aa8fe29` | blob LF (checkout CRLF)→CRLF | QB-024 legacy archiver raises; QB-022 URL-less refusal; QB-023/027 provenance columns; QB-021 cluster-member helpers |
| `src/outcomes/pipeline.py` | modified before M03 | `fd5bed29ace5` | `c2b984451867` | LF→LF | QB-118 agreement predicate; QB-193 superseded predictions excluded only after the migration (pending ones still measured) |
| `src/pipeline_core.py` | clean at HEAD | `d3ecf548b48c` | `35289347e6de` | blob LF (checkout CRLF)→CRLF | QB-021/QB-023: optional cleaner/detector/stored (legacy chain by default) |
| `src/portfolio/service.py` | modified before M03 | `2eb46aed544c` | `a9e993c7b387` | CRLF→CRLF | QB-067: `valuation_version` passed to the price repository (review fix) |
| `src/portfolio/valuation.py` | clean at HEAD | `56d3ddaf5f21` | `9ef10ed3653f` | blob LF (checkout CRLF)→CRLF | QB-067: `valuation_version`, `_prices_known_as_of` |
| `src/research/revisions.py` | new in M03 | `—` | `44cc135d5625` | —→LF | NEW (QB-191/QB-192): feature and label revision logs |
| `src/research/td29_td30_verifier.py` | untracked before M03 | `2664ba783c66` | `5838f32dc8cf` | LF→LF | Phase 0 (a): ledger guard parity (os-only mirror, hermetic refusal); QB-250 calendar through 2028 |
| `src/rss_collector.py` | clean at HEAD | `c5bf5be8aeac` | `c8c8b89ac87e` | blob LF (checkout CRLF)→CRLF | QB-026 bounded retry + outcomes (bozo feed = failure); QB-027 Google News publisher + channel |
| `src/source_credibility.py` | clean at HEAD | `a2feb7765bf6` | `52dfd99ac38d` | blob LF (checkout CRLF)→CRLF | QB-039: docstring corrected; v1 table named and frozen; opt-in `source-tiers-v2` |
| `tests/attribution/test_engine_and_leakage.py` | clean at HEAD | `bec64e385a3e` | `650260de8132` | blob LF (checkout CRLF)→CRLF | (b) WRITABLE contract extended for the new revision tables; upsert token fix; read-only report exemption |
| `tests/marketdata/test_price_basis.py` | untracked before M03 | `4ae359551cc9` | `2126a58cb0b6` | LF→LF | (b) fixture `now` after the day's extended-hours volume is final (QB-062) |
| `tests/memory/test_patterns_and_leakage.py` | clean at HEAD | `91dac529cb55` | `55de7ef8c416` | blob LF (checkout CRLF)→CRLF | (b) WRITABLE contract extended for the new memory tables |
| `tests/modeling/test_v4_baseline.py` | untracked before M03 | `a56f94cfc005` | `883eaf0ed5d3` | LF→LF | Phase 0 (b): asserts M02's required-`--db` contract |
| `tests/outcomes/test_leakage.py` | modified before M03 | `da19416fd569` | `6c3ef8ef4b68` | CRLF→CRLF | (b) narrow exemption for the read-only data-health report (opens read-only + query_only) |
| `tests/research/test_td29_td30_remediation.py` | untracked before M03 | `e6cf9c906a2d` | `4dce7b0dd823` | LF→LF | QB-250: outside-table date 2029-01-02; agreement loop to TABLE_END |
| `tests/safety/test_data_health_report.py` | new in M03 | `—` | `d77475bd8c20` | —→LF | NEW (Phase 3) |
| `tests/safety/test_m03_data_correctness.py` | new in M03 | `—` | `a163901b1f04` | —→LF | NEW (WP-3 known-answer tests) |
| `tests/safety/test_m03_regression_fixes.py` | new in M03 | `—` | `1550952480c1` | —→LF | NEW (Phase 0 fixes) |
| `tests/safety/test_m03_writers.py` | new in M03 | `—` | `431fc15931dc` | —→LF | NEW (WP-2) |
| `tests/safety/test_table_owners.py` | new in M03 | `—` | `1c0a1d935859` | —→LF | NEW (QB-197) |
| `tests/safety/test_workflow_safety.py` | untracked before M03 | `0e61938aad86` | `9ac802351d29` | LF→LF | Phase 0 (a): folded `>` scalars handled by the workflow-text parser |
| `tests/scripts/test_build_event_studies.py` | clean at HEAD | `bbd8526a75c1` | `0f9fe0d5ffe8` | blob LF (checkout CRLF)→CRLF | Phase 0 (b): dry runs read-only (M02 contract) |
| `tests/scripts/test_cache_price_candles.py` | clean at HEAD | `cd9586c3b983` | `cc4b26940af8` | blob LF (checkout CRLF)→CRLF | Phase 0 (b): byte-identical dry runs; (b) connector double returns FetchResult (QB-061) |
| `tests/scripts/test_td35_manifest_v2.py` | untracked before M03 | `2440c53d8ef9` | `6386b23c524c` | LF→LF | Phase 0 (b): `apply=True` where the test writes; (b) archive completeness mocked with its contents (QB-042) |
| `tests/scripts/test_td35_stage2_run_ledger.py` | untracked before M03 | `55001add2fec` | `177eb8d05e27` | LF→LF | (b) default-save expectation updated to the M03 writer; fixture gets an empty archive directory (QB-042) |
| `tests/test_news_database.py` | clean at HEAD | `67d91557245a` | `9328157eae18` | blob LF (checkout CRLF)→CRLF | (b) legacy archiver now raises; URL-less refusal |
| `tests/trading/test_fail_safe_and_boundary.py` | clean at HEAD | `6aeea9a3296b` | `aea099dbd690` | blob LF (checkout CRLF)→CRLF | Phase 0 (b): loss-limit tables in the fixture |
