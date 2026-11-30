# M01 — DOCS reconciliation sweep

Auditor: read-only document sweep, 2026-11-17/18. Nothing in the repository was modified, no project
code or tests were run, and no protected artefact was opened. Account identifiers, personal names,
amounts tied to a person and Windows user-profile paths found in the sources are omitted or written as [REDACTED].
Evidence tags: every statement below is **REPORTED** (taken from the cited document) unless tagged otherwise.
Test counts quoted from documents are historical (REPORTED); no test ran in this sweep.

## Files read

| File | Lines read |
|---|---|
| `docs/TECHNICAL_DEBT_REGISTER.md` (5,316 lines) | 1–5316 (all, in 12 chunks); plus a heading grep `^### TD-` and an id-occurrence count |
| `docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md` | 1–376 (all) |
| `docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md` | 1–424 (all). No later Quant Engine report exists in `docs/` (only this file matches `2026_11_1[3-9]`) |
| `docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md` | 1–163 (all) |
| `docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md` | 1–20, 200–229 |
| `docs/QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md` | 1–25 (+ grep hits 169, 279, 322, 328) |
| `docs/QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md` | 1–20 (+ grep hit 150) |
| `docs/QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md` | 1–25, 520–530 (+ grep hits 57, 470, 742) |
| `docs/QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md` | 270–280 (+ grep hits 5–7, 15, 21, 43, 241, 383–395) |
| `docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md` | 1–60, 400–445, 505–537 |
| `docs/QUANONIC_TD35_STAGE2_INTEGRATED_PRE_ADOPTION_REVIEW_2026_11_11.md` | 30–58, 425–494 |
| `docs/QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md` | 1–12, 30–45 (+ grep hits 94–141, 312–340) |
| `docs/QUANONIC_TD35_STAGE2_MANIFEST_V2_IMPLEMENTATION_2026_11_11.md` | status/authorization grep hits only (6–14, 59, 394–395, 640–709) |
| `docs/QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md` | 453–475 (+ grep hits 3–4, 51, 103, 372–387) |
| `docs/QUANONIC_TD35_REVISED_IMPLEMENTATION_ROADMAP_2026_11_10.md` | status/approval grep hits only (3–6, 27, 209–415, 496–502); content also summarised in register L4498–4559 |
| `docs/QUANONIC_TD35_TRANSACTION_AVAILABILITY_DESIGN_REVIEW_2026_11_10.md` | status grep hits only (3, 10, 42, 180–293); content summarised in register L4666–4717 |
| `docs/QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md` | 10–20, 185–200 |
| `docs/TD20_HANDOFF_2026_11_10.md` | 50–62 (grep), 104–135, 169–187 |
| Other `TD20_*.md`, `QUANT_MODELS_*.md` | **not read beyond the register's summaries of them** (register entries L1587–3913 and L3917–4361 cover each one); treated as documentation only, no referenced artefact opened |
| `docs/quanonic/ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md` | 1–141 (all) |
| `docs/quanonic/DOCUMENTATION_MISSION_REPORT_2026_11_17.md` | 1–173 (all) |
| Handover `QUANONIC_MASTER_HANDOVER.md` (outside repo) | 1–232 (all) |
| Handover `QUANONIC_REPOSITORY_STATE.md` | 1–60, 269–300, 399–426 |
| Handover `QUANONIC_QUANT_ENGINE_HANDOVER.md` | 133–165 (+ heading list) |
| Handover `QUANONIC_NEXT_SESSION_PROMPT.md` | 1–69 (all) |
| Handover `QUANONIC_ENVIRONMENT_HANDOVER.md` | 1–30, 91–119 (the variable/credential sections §4–§5 deliberately not read) |
| Handover memory `ibkr-funding-pending.md`, `capture-task-running.md`, `corpus-v2-local-only.md`, `ibkr-market-data-billing.md` | all (CONFIDENTIAL: only technical options and decisions extracted below) |

**Absent from the repository:** none of the five handover documents (`QUANONIC_MASTER_HANDOVER.md`,
`QUANONIC_REPOSITORY_STATE.md`, `QUANONIC_QUANT_ENGINE_HANDOVER.md`, `QUANONIC_NEXT_SESSION_PROMPT.md`,
`QUANONIC_ENVIRONMENT_HANDOVER.md`) exists in the repository root or in `docs/` (VERIFIED by `ls`). They exist only in
the Desktop handover folder. The only in-repo handoff is `docs/TD20_HANDOFF_2026_11_10.md`.

**Not found:** the master handover has **no §5.14**. Its sections are 1–10, and §5 "Methodology" has five unnumbered
subsections (Features, Labels, Outcomes, Models, Signals). No handover file contains the string "5.14" (VERIFIED by grep).
See the "Handover §5.14 rows" section.

## TD inventory

Register line numbers refer to `docs/TECHNICAL_DEBT_REGISTER.md`. "open/closed" is the register's own latest
statement. Domains: A pipeline/workflows, B news/archive, C entities/events, D fusion/identity, E market data,
F labels/studies, G features/models, H signals, I outcomes/attribution/adaptive, J portfolio/risk/execution/IBKR/capture,
K schema/migrations, L publication/CI, M docs, N claimed fixes.

| td_id | title | first_entry_line | latest_status (line) | severity as stated | area | code files named | open/closed | notes |
|---|---|---|---|---|---|---|---|---|
| TD-01 | Risk decisions could not reach execution | 14 | FIXED (14); Phase 25 addendum 33 | CRITICAL (section 12) | J, N | `src/execution/orchestrator.py`, `src/execution/intake.py`, `scripts/run_*.py`, `src/trading/loop.py` | closed | Addendum L33: the fix had no caller for eight phases; first caller `src/trading/loop.py` |
| TD-02 | Two competing article schemas | 46 | MIGRATED (46) | HIGH (44) | B, K | `scripts/migrate_news_to_canonical.py`, `daily.yml`, `archive_old_articles.py` | closed | Retention divergence by design (L81–85): `articles` pruned, `news_articles` not |
| TD-02b | Readers on the legacy table | 87 | PARTIALLY FIXED (Phase 18) (87) | HIGH | B | `dashboard.py`, `news_database.py`, `archive_old_articles.py`, `backfill_article_entities.py`, `compute_features.py`, `populate_events.py`, `run_daily.py` | open (partial) | TD-17 L386: seven readers corrected to six (`impact_engine.py` not a reader) |
| TD-03 | Two trade-idea tables presented as one thing | 108 | RESOLVED (Phase 18) (108) | HIGH | H | tables `recommendations`, `signals` | closed | — |
| TD-04 | Two order lifecycles | 123 | STILL ACCEPTED, RE-SCOPED (Phase 25) (123); re-verified unchanged 437 | HIGH | J | `src/paper/executor.py`, `src/execution/orchestrator.py`, `src/trading/loop.py` | accepted | — |
| TD-05 | The Phase 4–12 pipeline is manual | 166 | FIXED (166) | HIGH | A | `.github/workflows/pipeline.yml` | closed | Counts superseded L177 |
| TD-06 | Scripts reimplement library modules | 211 | HALF WITHDRAWN (Phase 18) (211; TD-17 L388) | MEDIUM | C | `scripts/build_research_observations.py`, `src/research/builder.py`, `scripts/backfill_article_entities.py`, `src/data_access/entity_repository.py` | open (entity half) | Builder half withdrawn L393 |
| TD-07 | `src/fusion/clustering.py` not used by fusion engine | 225 | REVIEWED, DOCUMENTED (Phase 18) (225); re-verified 435 | MEDIUM | D | `src/fusion/clustering.py`, `src/fusion/engine.py` | documented (not OPEN) | Still no importer (L435) |
| TD-08 | Legacy Phase 2 collectors superseded | 234 | DEPRECATED IN PLACE (Phase 18) (234) | MEDIUM | B | `src/api_collector.py`, `src/web_scraper.py` | deprecated (not OPEN) | — |
| TD-09 | Six genuinely unused feature tables | 243 | OPEN (243); re-verified 437 | MEDIUM | K | (tables) `event_instruments`, `event_sectors`, `fusion_contradictions`, `event_corrections`, `ingestion_checkpoints`, `allocation_changes`, `allocation_proposals` | open | Title says six, lists seven; TD-17 L395 removes `fusion_contradictions` (has a producer) |
| TD-10 | Two import conventions | 257 | ACCEPTED (257); re-verified 437 | MEDIUM | L | (PYTHONPATH=src convention) | accepted | — |
| TD-11 | Stale git worktree | 293 | FIXED (Phase 18) (293) | LOW | L | — | closed | Appears after TD-15 in the file |
| TD-12 | `requirements.txt` unpinned | 301 | FIXED (301), commit f1c0868 | LOW | L | `requirements.txt` | closed | — |
| TD-13 | CI Python 3.11 vs dev 3.12 | 316 | FIXED (Phase 18) (316) | LOW | L | all workflows; `backtest_engine.fetch_prices` (yfinance unverified) | closed | — |
| TD-14 | 13 tests need pandas/feedparser | 327 | FIXED (prior) (327) | LOW | L | test seed helpers | closed | — |
| TD-15 | `archive_old_articles.py` ignores its db argument when writing | 272 | FIXED (Phase 18) (272) | LOW | B | `scripts/archive_old_articles.py` | closed | Out of numeric order (before TD-11) |
| TD-16 | Inference had no model quality gate | 355 | FIXED (355) | not stated (Phase 18 additions) | G | `src/modeling/inference.py`, `selection.py`, `promotion.py`, `scripts/promote_model.py` | closed | — |
| TD-17 | Phase 17 miscounts, corrected | 382 | correction entry (no status) | not stated | M | `impact_engine.py`, `src/research/builder.py` | n/a (correction) | Amends TD-02b, TD-06, TD-09 by reference |
| TD-18 | Event confidence spends 10% of its weight on a dimension it cannot know | 400 | OPEN (400); re-verified 437 | not stated | C | `events.confidence_json` (extractor) | open | Owner decision: drop corroboration or recompute after fusion (L419–422) |
| TD-19 | `db-latest` concurrency split protects a job it was not reasoned about | 449 | OPEN · HIGH (449); "unrealised today, not fixed" 1126 | HIGH | A, L | `daily.yml`, `pipeline.yml`, `archive_articles.yml`; no-concurrency `tests.yml`, `verify_phases.yml`, `test_email.yml`, `migrate_db_to_release.yml` | open | Operator decision (L479–484). Stage 2 Scope B (local, not deployed) targets the lost-update half; register never updates TD-19 by reference after L1126 |
| TD-20 | Canonical event id content-addressed over a mutable set | 492 | OPEN; "residual OPEN" (3625); T1–T9 done, T10 not started (3904) | HIGH · architectural | D | `scripts/fuse_events.py:112`, `src/events/retention.py:64`, `build_research_observations.py:117`, `build_event_studies.py:90`, `src/fusion/engine.py:98`, `src/events/identity.py`, `src/data_access/canonical_identity_schema.py`, `scripts/populate_events.py`, `src/data_access/article_archive.py`, `scripts/audit_t7_research_database.py`, `scripts/rebuild_t7_research_database.py` | open | Updated by reference at 1132, 1246, 1369, 1419, 1597, 1731, 1846, 1931, 2159, 2332, 2538, 2813, 2986, 3261; fingerprint switch still an owner decision (2370, 2791) |
| TD-21 | Backup and recovery is one mutable release asset | 520 | ESCALATED HIGH (1495); REDUCED NOT CLOSED (1647); OPEN (3617) | MEDIUM → HIGH | L | `db-latest` asset, `migrate_db_to_release.yml`, `reduce_database_size.py` | open | Backups on the same physical volume (L1656) |
| TD-22 | Monitoring reports; nothing alerts; audits run nowhere | 541 | OPEN (3619); "limiting factor" (2224) | MEDIUM | A, L | `src/execution/monitoring.py`, `scripts/audit_research_integrity.py`, `audit_trading_readiness.py`, `audit_intraday_data.py`, `audit_historical_corpus.py`, `check_d20_readiness.py` | open | — |
| TD-23 | Dashboard publishes non-strict JSON, swallows NaN volatility | 568 | OPEN · LOW (568); "status unchanged" (972) | LOW | L | `src/dashboard.py:2650` | open | — |
| TD-24 | No API credential; Actions logs unreadable | 636 | RESOLVED 2026-11-02 (851); "remains RESOLVED" (1140) | HIGH · blocks verification | L | (environment) | closed | Intermediate notes 735, 795 |
| TD-25 | SPY minute data HTTP 403 from Polygon every full run | 882 | OPEN · MEDIUM; "not exercised" (1136) | MEDIUM | E | `src/impact/polygon_connector.py`, `scripts/cache_price_candles.py` | open | No register update after the Sunday 2026-11-08 run it anticipated (status unknown since 2026-11-04) |
| TD-26 | `_clean_rows` empties the fit set, never says which column | 1083 | CAUSE PROVEN (1172), downgraded to "visible face of TD-20" (1231); "ORIGINAL DEFECT MEASURABLY CLOSED" (3235); "CLOSED on the evidence, for the artifact … not production" (3627) | HIGH | G | `src/modeling/algorithms.py`, `scripts/train_models.py` | closed for recovered artefact only; production not closed | Corrections 1–2 (L1194, L1204) |
| TD-27 | Nothing checks whether `research_observations.event_id` resolves | 1265 | ESCALATED (1513); partially addressed (2018); SUBSTANTIALLY ADDRESSED (2113); OPEN (3622) | HIGH · cheap | K, F | `scripts/audit_research_integrity.py`, `src/data_access/schema.py`, `pipeline.yml` stage 7 | open | No FK enforced; `PRAGMA foreign_keys` not enabled anywhere (2027, 2500) |
| TD-28 | Recovery procedure exists and is unused | 1534 | OPEN · MEDIUM · documentation (1534); "unchanged" (1687) | MEDIUM | M, D | `scripts/recover_historical_corpus.py` | open | No later update |
| TD-29 | Daily candles "known" from date stamp but priced at close | 3942 | REMEDIATED IN ISOLATED ARTIFACT; production code paths still OPEN · HIGH (4092) | HIGH | E, G | `price_candle_cache`, `FeatureContext.known_candles()`, `src/marketdata/candle_availability.py`, `compute_features.load_candles`, `build_event_studies`/`EventStudyEngine` (`view.known()`, `_compute_gap`, `compute_market_regime`), `window_bounds` | open | 2026-11-12 entry (5171) fixes `compute_features.py` locally and 2026-11-13 adds opt-in `pit-study-v1`, but neither updates TD-29 by reference |
| TD-30 | `anchor-v1` d1 label holds two definitions in one column | 3974 | RESOLVED FOR d1 IN ISOLATED ARTIFACT; OPEN for other windows and production · HIGH (4118) | HIGH | F | `src/impact/anchoring.py`, `src/impact/session_labels.py` | open | Production still `anchor-v1` (4149); 13-Nov opt-in path not linked to TD-30 by reference |
| TD-31 | Two event features constant in T7 | 3995 | OPEN · MEDIUM; "unchanged and OPEN" (4199, 4255) | MEDIUM | G | (features `event.days_since_last`, `event.independent_source_count`) | open | 12-Nov report C2 says the scheduled stage now excludes the event from its own history (fixing `days_since_last` = 0); register never updates TD-31 |
| TD-32 | Fused canonical-event attributes have no point-in-time value | 4005 | OPEN · MEDIUM (4199, 4255) | MEDIUM | D, G | `canonical_events`, `canonical_event_transitions` | open | 13-Nov `pit-features-v1` excludes final fused-state features (doc L145) — mitigation, not register-linked |
| TD-33 | Verifier NYSE calendar table ends 2026-12-31 | 4151 | OPEN · LOW · maintenance (4151) | LOW | E | `src/research/td29_td30_verifier.py` | open | Deadline effectively 2027-01-01 |
| TD-34 | `FeatureEngine` cache key omits context metadata (`event.novelty_365d`) | 4226 | OPEN · MEDIUM (4226) | MEDIUM | G | `src/features/engine.py` `_cache_key` | open | Fix is owner decision; no later update |
| TD-35 | News collected after cutoff → no observation platform-realistic; Stage 0–2 programme | 4241 | CONFIRMED AND WIDENED, OPEN · HIGH (4300); "stays OPEN · HIGH" (4443, 4503, 4614) | MEDIUM → HIGH | C, L, A | `build_research_observations.py:144`, `pointintime/view.py:329`, `src/events/content_hash.py`, `src/data_access/pipeline_runs_schema.py`, `src/pipeline/run_ledger.py`, `src/pipeline/fusion_input_gate.py`, `src/pipeline/db_publication.py`, `scripts/db_publication.py`, `src/data_access/event_repository.py`, `scripts/populate_events.py`, `scripts/fuse_events.py`, `scripts/migrate_news_to_canonical.py` | open | Label covers both a disclosure and the Stage 0–2 publication programme (doc-mission C#12). Stage 2 B-1/B-2/B-3/B-6 open (5136) |
| TD-36 | `events.ingestion_time` never populated | 4347 | REPAIRED FOR NEW EXTRACTION; OPEN for data (backfill not authorized) · MEDIUM (4369) | MEDIUM | C | `src/events/extractor.py:338`, `scripts/populate_events.py` | open (data) | Deployment consequence is an owner decision (4411) |
| TD-37 | Availability ledger and contract | 4482 | **PROPOSAL ONLY** — "Proposed workstream identifiers. These are for owner approval, **not** confirmed debt" (4481); "remain proposed identifiers only" (4606); "TD-37/38/39 not created" (4774, 4830) | — | L | — | not registered | Also design §12 L467 and owner-decisions §7 L151 ("not registered as debt") |
| TD-38 | Canonical-event versioning with T2 lineage | 4483 | **PROPOSAL ONLY** (same lines) | — | D | — | not registered | — |
| TD-39 | Platform-replay V5 artefact and label-at-decision validation | 4484 | **PROPOSAL ONLY** (same lines) | — | F, G | — | not registered | — |

**Totals:** 37 registered ids (TD-01…TD-36 plus TD-02b) and 3 proposals (TD-37/38/39). Of the 37: 12 closed
(TD-01, 02, 03, 05, 11, 12, 13, 14, 15, 16, 24, plus TD-17 as a correction-only entry), 4 not open but not fixed
(TD-04 and TD-10 accepted, TD-07 documented, TD-08 deprecated), 21 open or partially open (TD-02b, 06, 09, 18–23, 25–36;
TD-26 counted open for production).

## Untitled register findings

Defects, limitations and "not debt" items in the register with no TD id of their own.

| # | Finding | Register lines | Kind | Status as stated |
|---|---|---|---|---|
| U1 | "Not debt" (Phase 17): `events` vs `canonical_events` not a duplicate; MT5 negative mentions; `--assume-risk-approved` operator override; broker abstraction with one broker | 334–348 | not debt | keep, do not "fix" |
| U2 | "Not new debt" (2026-11-02): ten subsystems never ran in production (blocked by no actionable signal); experiment engine proposes, never runs; research lab refuses questions; adaptive layer unwired (deliberate); `archive_articles.yml` schedule disabled (do not re-enable); paper/trading-loop schedules commented out (operator approval); PIT barrier at three call sites; entity coverage 68.5%; 0 active models, gate intact | 589–625 | not debt | keep |
| U3 | Historical pipeline failures #11–#16: stage 8 `TypeError int(None)` at `scripts/train_models.py:242` | 916–968 | historical defect | fixed by PR #2 |
| U4 | Cluster-count mislabelling: `train_cluster_count` persisted as the **test** cluster count; note pairs train rows with test clusters (`scripts/train_models.py:336-337, 384`; `src/modeling/engine.py:259, 267-269`); confirmed 8 times | 957–963, 1116–1120, 1298–1327 | defect | never given a TD id; never recorded as fixed |
| U5 | Run #18 blanket sweep destroyed 6 event reports + 5 canonical events | 983–991 | historical defect | addressed by retention repair (PR #3) |
| U6 | Scope correction: "zero dangling references" in the post-retention report was overbroad | 1287–1294 | doc correction | recorded |
| U7 | "Not new debt" (2026-11-04): three missingness mechanisms; no feature definition missing; upstream filters correct; local `data/marketlens.db` is the 2026-09-11 state, not production | 1331–1351 | not debt | — |
| U8 | Fingerprint unknown-time bucket (`_time_bucket(None)` = "unknown") collides `earnings` events with NULL `event_time` (0.34–0.38%) | 1399–1405, 1867–1873 | defect class | guarded in T2 schema / T4 code; "a sample, not a bound" (2493) |
| U9 | `fusion_decisions` outside the `delete_canonical_events` cascade, survived by accident | 1463–1469, 1683–1685 | invariant gap | made explicit in T4 (2404–2417); "protected by name only" (2498) |
| U10 | `populate_events.load_articles_with_entities` reads `FROM articles` only (archive never a scan source) | 1433–1439 | defect | T5 fix is opt-in, default off (2553) |
| U11 | Production `fusion_decisions` degraded by `INSERT OR REPLACE` keyed on `decision_id_for(report_id)`; snapshots outrank production (100/100) | 1794–1815 | defect | rule applied in T6A/T6B; writer unchanged |
| U12 | Manifests protect identity, not values; corpus_v2 feature/label values not hash-protected | 1883–1895 | limitation | permanent |
| U13 | `fuse_events.persist()` `INSERT OR REPLACE` resets unnamed columns on every run | 1963–1978 | latent defect | worked around with a side table; regression test kept |
| U14 | Pre-existing env notes: bare `from recommendation_log import` at `tests/data_access/test_schema.py:19`; `check_registry_collisions.py` UnicodeEncodeError on cp1252 console | 2055–2060 | environment | open |
| U15 | `PRAGMA foreign_keys` is a no-op inside a transaction | 2027–2032 | pitfall | under TD-27 |
| U16 | T3 `no_evidence_found` is narrower than "irrecoverable" | 2187–2192 | limitation | carried to T4 |
| U17 | Pre-existing audit finding `experiments.duplicate_comparisons: 18` | 2231–2234 | defect | **not investigated** anywhere since |
| U18 | Test-suite runtime tripled (474 s to ~1,206 s), probably environmental | 2251–2271, 2702–2710 | environment | not verified |
| U19 | T4 limitations 1–10 (switch not taken, no resolver wired, 137 live ids unregistered, 3-day-bucket instability, AliasConflict 1:1 only, chains not compacted) | 2481–2503 | limitations | open |
| U20 | T5 `--limit`/`--since` bound only the ACTIVE query, not archived rows | 2729–2733 | latent defect | recorded, not fixed |
| U21 | Archive writer duplicate incident (append mode) | 2600–2604, 2739–2741 | defect | mitigated, not cured (12-Nov C1 rewrote the archiver) |
| U22 | 159 reports belong to two recovered canonical events | 3070–3093 | data property | permanent |
| U23 | The two preserved snapshots are not byte-identical (846/846 reports, 569/569 canonical rows differ in confidence/processing fields) | 3049–3066 | limitation | permanent |
| U24 | 34 unusable studies on 8 instruments without candles; 15 high-quality observations without outcomes; peer features unavailable (`entity_relationships` absent) | 3320–3354 | coverage gap | needs market-data acquisition |
| U25 | `compute_features.main()` resolves the archive as `<dirname(--db)>/archives`; with a DB outside the repo it yields near-null news features while reporting success | 3396–3404, 3780–3792 | latent defect | worked around in T9 utility; CLI unchanged |
| U26 | Event clustering is by instrument only (same-day macro events across companies not clustered) | 3503–3505 | limitation | open |
| U27 | `technical.rsi_14` documented as Wilder's RSI, implemented unsmoothed (`src/features/library.py`) | 3578–3590, 3847 | doc/code mismatch | open; separate task |
| U28 | T9 own-code defects (default-argument constants; `reconcile()` row-factory crash) | 3822–3836 | defect | fixed in T9 utility |
| U29 | T9 execution path never run end to end (mocked only) | 3853–3856 | limitation | owner decision |
| U30 | TD-35 design inspection: re-runs overwrite `events.detection_time`/`created_at` and `fusion_decisions.decided_at`; `fusion_timeline` lossy; `load_reports` newest-first; `migrate_news_to_canonical.py:169` blends `stored_at` into `ingested_at` | 4463–4479 | defects ("no new ids") | items 1 and 4 fixed by Stage 1 locally; item 2 frozen by D5 |
| U31 | A failed upload drops a run's outputs while in-run stages/dashboard may reflect them; canonical `ingested_at` meaning inconsistent (`news_models.py:129`, `normalizer.py:181`, migration) | 4547–4552 | defects | partly Stage 1 (Q3) |
| U32 | Stage 1 findings: per-report commits (`event_repository.py:202, 210`); migration crashed on non-UTC `collected_at`; `corpus_funnel.processing_times` meaning changes | 4642–4650 | defects | 2nd fixed; 1st drove Stage 2 |
| U33 | Stage 2 review F1 non-atomic `populate_events` output; F2 stale child rows on re-save (`event_repository.py:186-201`); F3 `article_event_links.created_at` overwritten (`:204-210`); F4 durability revocable across concurrency groups | 4690–4706 | defects ("identifiers left for owner assignment") | fixed on local/opt-in path by Stage 2 core and Scope B; not deployed |
| U34 | `pipeline.yml:343-345` swallows dashboard push failures (`git push` with `|| true`) | 4749 | defect | still open per 12-Nov §F |
| U35 | Scope C unresolved: retained reports not digest-verified; failed populate blocks fusion (deliberate) | 4867–4876 | gap | first closed by manifest v2 (4887) |
| U36 | Manifest v2 fixed a latent defect (a run writing/deleting nothing failed T1) and corrected an invalid fixture in `tests/scripts/test_event_retention.py` | 4918–4919, 4954–4959 | defect | fixed locally |
| U37 | Manifest v2 limitations: integrity not authenticity; cost scales with the whole `events` table; **unverified production assumptions** (every row hydratable; nothing writes `events` between populate and fusion) | 4967–4975 | limitation | must be checked read-only on a copy before adoption |
| U38 | Scope B: asset retention K unchosen (about 1,000 assets/release in 8–11 months); `gh` on runner and `GITHUB_TOKEN` branch push unverified | 5062–5073 | gap | = B-6, B-2 |
| U39 | B-4 (durable committed before ledger event) and B-5 (bootstrap reopens on a restored DB) | 5091–5120 | defects | RESOLVED in local code |
| U40 | L-1 to L-7 low findings (L-6 resolved incidentally; L-1, L-3, L-4 fixed by 12-Nov C9/C10) | 5142, 5195–5199 | low | L-2, L-5, L-7 open |
| U41 | 2026-11-12 entry: ten fixes and about 30 unresolved defects "for the owner to number or merge"; none has a TD id | 5155–5258 | defects | see "12 Nov report" |
| U42 | 2026-11-13 entry supersedes, without deleting, the 12-Nov items for labels, baselines, walk-forward, outcome horizon/attribution, `--rescore`, signal averaging, split basis | 5260–5316 | claimed fixes | local, opt-in, uncommitted |

## 12 Nov report

Source: `docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md` (register mirror L5155–5258). All fixes are local and
uncommitted (doc L4–5). Full suite 6,466 OK (skipped=1) is REPORTED (L294).

### C1–C10 (claimed fixes)

| Id | Claim | Files | Tests named | Doc lines |
|---|---|---|---|---|
| C1 | Archived articles could be permanently lost; now verified, idempotent, atomic hand-off; archives pushed before DB publication; conflict fails the step | `scripts/archive_old_articles.py`, `.github/workflows/daily.yml`, `archive_articles.yml` | `tests.scripts.test_archive_durability` (12) | 96–111, 273–275 |
| C2 | Look-ahead in scheduled feature stage removed (`pit-availability-v1`); event history excludes the event itself (fixes `event.days_since_last` = 0, novelty capped at 0.5); non-verified venues now get no candle features | `scripts/compute_features.py` | `tests.scripts.test_feature_point_in_time` (9); fixture change in `tests/scripts/test_compute_features.py` | 113–132, 280–282 |
| C3 | Outcome measurement: per-subject cutoff; intraday horizon must elapse; "no candle yet" = PENDING; per-instrument clock; `v1` rows not rewritten, `suspect_reference_gaps()` read-only | `src/outcomes/measurement.py`, `src/outcomes/pipeline.py` | `discover -s tests/outcomes` (13 new; 147 OK); premise change `tests/outcomes/test_pipeline.py` | 134–149, 276–277 |
| C4 | Fusion fails closed (exit 1) on any engine error | `scripts/fuse_events.py` | `test_pipeline_fail_closed` (3 of 6) | 151–153, 279 |
| C5 | Stage 6 deletes only its own feature rows; training only if stage 7 succeeded | `scripts/build_research_observations.py`, `.github/workflows/pipeline.yml` | `test_pipeline_fail_closed`, `test_build_research_observations` (3) | 155–157 |
| C6 | Training label purge (label end before first test cutoff); `EMBARGO_DAYS` unchanged | `scripts/train_models.py` | `test_training_label_purge` (7) | 159–163 |
| C7 | One active signal per strategy and instrument (late arrival stored superseded) | `src/signals/engine.py` | supersession order (4) | 165–167 |
| C8 | Risk verdict hole in `run_execution.py` (approved decision with no approved change authorised anything); `run_ibkr.py` not modified | `scripts/run_execution.py` | `test_run_execution_risk_verdict`, `test_run_ibkr_risk_verdict` (4) | 169–172 |
| C9 | Explicit `ORDER BY` in `EventRepository._hydrate` (closes L-1) | `src/data_access/event_repository.py` | `tests.data_access.test_event_hydration_order` (4) | 174–177 |
| C10 | Publication protocol: accepted-then-overtaken push counts; lost response accepted; `push_refused` exit 3; durability uses gate's run-selection rule (closes L-3, L-4) | `src/pipeline/db_publication.py` | `tests.scripts.test_publication_hardening` (12) | 179–189 |

### §F unresolved defects, one row per defect (doc L226–245; register L5220–5239)

| # | Area | Defect | Evidence | Later status (13-Nov report) |
|---|---|---|---|---|
| F1 | Labels | Legacy stages 5–6: `price_before` can be the event day's close | [AUDIT] | opt-in `pit-study-v1` (L1); legacy unchanged |
| F2 | Labels | Pre-event volatility and volume baselines include the event day | [AUDIT] | opt-in (L2–L3) |
| F3 | Labels | A `dN` window covers N+1 sessions | [AUDIT] | opt-in (L4) |
| F4 | Modelling | Baselines scored on all rows, model only on answered rows | [AUDIT] | fixed M2 |
| F5 | Modelling | Majority-class baseline meaningless for regression | [AUDIT] | fixed M3 |
| F6 | Modelling | Scheduled training uses one 70/30 split; walk-forward unused | [AUDIT] | M1: walk-forward now default |
| F7 | Prices | A split after first fetch leaves a mixed-basis series (`INSERT OR IGNORE`) | [AUDIT], plausible | P1 (`price-basis-v1`); re-basing owner decision |
| F8 | Identity | A canonical id change orphans or duplicates studies and observations | [AUDIT]; partly TD-20 | still open (13-Nov L373) |
| F9 | Signals | Predictions from every historical model averaged per row, not per model | [AUDIT] | S1 |
| F10 | Signals | `signal_id` and identity hash use different version fields; `INSERT OR REPLACE` can erase history | [AUDIT], latent | S5 |
| F11 | Signals | Signals can be born stale | [AUDIT] | S4 |
| F12 | Signals | Confidence ceiling may sit below the downstream floor | [AUDIT] | **not addressed** in 13-Nov report |
| F13 | Signals | `--allow-small-sample` removes the caveat it claims to keep | [AUDIT] | S3 |
| F14 | Signals | Save and supersede are separate commits | [AUDIT] | S6 |
| F15 | Outcomes | Forecast error computed against every horizon | [AUDIT] | O1 (`v2`, opt-in) |
| F16 | Outcomes | Model attribution reads contributions unordered | [AUDIT] | O5 |
| F17 | Outcomes | `--rescore` overwrites in place | [AUDIT] | O7 |
| F18 | Outcomes | Stored `v1` rows may be mis-measured | [CODE] | owner decision |
| F19 | Fusion | `fusion_contradictions` gains a copy each run | [AUDIT] | open (13-Nov L373) |
| F20 | Fusion | Review cases reset each run | [AUDIT] | open |
| F21 | Fusion | `fusion_timeline` keeps one entry per triple and restamps | [AUDIT] | frozen by D5 (owner) |
| F22 | Fusion | Resolved contradictions still force a contradicted state | [AUDIT], plausible | open |
| F23 | Fusion | Denial markers match bare substrings | [AUDIT], plausible | open (omitted from register mirror L5231–5233) |
| F24 | News | Daily canonical sync resets duplicate links once the group winner is archived | [AUDIT] | open |
| F25 | News | Cross-source coverage stored as "duplicates" | [AUDIT] | open |
| F26 | Execution CLI | Kill switch in-memory only | [AUDIT] | open |
| F27 | Execution CLI | Risk approval not bound to side, quantity, age or single use | [AUDIT] | open (C8 closed one hole only) |
| F28 | Execution CLI | A fresh ledger per process | [AUDIT] | open |
| F29 | Execution CLI | Cancel finalised on acknowledgement | [AUDIT] | open |
| F30 | Execution CLI | `--dry-run` still writes | [AUDIT] | open |
| F31 | Pipeline | Dashboard commit swallows a failed push | [AUDIT] | open (= U34) |
| F32 | Performance | N+1 query loops in populate, fuse and event-study stages | [AUDIT] | open for legacy stages |
| F33 | Performance | Stage 6 rebuilds every study each run | [AUDIT] | open |

Also from §A (L32–45): finding 12 (kill switch / unbound approval) "partly" fixed; capability table (L49–67): canonical news ingestion never run in production; calibration and drift monitoring have no scheduled caller.

**Not examined at all (L247–250):** `src/portfolio`, `src/backtest`, the risk engine, signal evaluation, the IBKR adapter and whether it verifies a paper account, the trading loop, paper sessions, market-data capture, attribution, memory, experiments, autonomous research, challengers, promotion, the adaptive layer, entity resolution, event extraction, source credibility.

**Owner decisions (L252–258):** 1 adopt `pit-session-v1` and the availability rule in scheduled event-study stages; 2 re-measure stored outcomes under a new method or accept `v1`; 3 accept reduced feature coverage for venues without a verified close-time rule, or add rules; 4 asset retention (TD-35 B-6). External prerequisites B-1, B-2, B-3 and the unverified archive-push step (L260–262).

## Quant Engine 13 Nov claims

Source: `docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md` (dated 2026-11-13 to 2026-11-17, local and uncommitted, L3); register mirror L5260–5316. 173 new tests; full suite 6,639 OK (skipped=1) REPORTED (L293). Predictive value **not demonstrated** (L23); all model-quality figures are FIXTURE (L335–343).

| Contract / change | Claim | Files | Tests named | Default vs opt-in | Open items it lists |
|---|---|---|---|---|---|
| `pit-availability-v1` | Reused: only final bars used by the PIT study (L50); scheduled features already use it since 12-Nov C2 | `src/marketdata/candle_availability.py` | — | in use in `compute_features.py` (local) | venues without rule get no features |
| `pit-session-v1` | Existing label definition reused unchanged for d1, d3, d5, d10; d20 never produced; d1 spans 2 sessions (L51, L69) | `src/impact/session_labels.py` | — | opt-in (`--label-version pit-session-v1`, L151) | production label choice (L364) |
| `pit-study-v1` | Fixes legacy L1–L6 (event-day close base, baselines include event, two dN lengths, partial bar as close, post-volatility drifts) (L36–67) | `src/impact/pit_study.py`, `scripts/build_pit_labels.py`, `src/data_access/pit_schema.py` | `tests/impact/test_pit_study.py` (26), `tests/scripts/test_build_pit_labels.py` (10), named tests L42–46 | opt-in step 6b | legacy stages unchanged |
| `price-basis-v1` | Split-vintage bars kept in `price_candle_vintages`; SPY checked; read guard and audit (L71–89) | `scripts/cache_price_candles.py`, `src/marketdata/price_basis.py`, `src/data_access/price_cache_schema.py` | `tests/marketdata/test_price_basis.py` (13) | **default** (the cache stage changes behaviour on merge) | re-basing owner decision; broken series stop advancing (L365) |
| outcome method `v2` | O1–O8 (own horizon only, published-close reference, exactly N sessions, excursions after reference, deterministic attribution, probability never a return, no in-place rescore, benchmark leg) (L91–110) | `src/outcomes/measurement_v2.py`, `src/outcomes/pipeline.py`, `scripts/measure_outcomes.py`, `src/data_access/outcome_schema.py`, `src/domain/outcome_models.py` | `tests/outcomes/test_outcome_method_v2.py` (32) | opt-in step 11b; `v1` default; aggregates stay `v1` | promote `v2` (L366) |
| `walk-forward-v1` | M1: walk-forward is now the default in `train_models.py`; exact purges, embargo, shared-report purge, `verify_fold`, minimum sizes; no folds = unjudged (L112–140) | `src/modeling/walk_forward.py`, `src/data_access/walk_forward_schema.py`, `scripts/train_models.py` | `tests/modeling/test_walk_forward.py` (37), `tests/scripts/test_train_walk_forward.py` (19) | **default** (single split via `--validation single`) | trains on legacy labels by default (handover §6 L159) |
| M2–M5 | Same-row baselines; regression baselines zero/mean; `predict.py` skips in-sample rows; shared PIT feature policy (L116–120) | `src/modeling/engine.py`, `src/modeling/inference.py`, `src/modeling/dataset.py`, `scripts/predict.py` | `tests.modeling.test_inference`, `test_model_quality_gate` (57 combined) | default | — |
| `pit-features-v1` | Excludes legacy phase-6 stats, final fused-state features (TD-32), pre-rule feature rows, post-cutoff `as_of` (L142–149) | `src/modeling/dataset.py` | — | applies with PIT training | — |
| `eval-contract-v1` | Separate regression/classification metrics, seeded cluster bootstrap, Bonferroni paired comparisons, cost-aware diagnostic (not a backtest) (L153–172) | `src/modeling/evaluation.py` | (within walk-forward suites) | default with walk-forward | — |
| `pit-baseline-v1` | Isolated research baseline tool, refuses without authorization and stated protected window (L384–404) | `scripts/run_pit_baseline.py` | `tests/scripts/test_run_pit_baseline.py` (16) | manual only | needs authorized real-data source |
| Signals S1–S6 | One prediction per specification; classifier direction; small-sample caveat kept; born-expired suppressed; `SignalHistoryConflict`; one transaction (L174–183) | `src/signals/engine.py`, `strategy.py`, `validator.py`, `src/data_access/signal_repository.py`, `scripts/generate_signals.py` | `tests/signals/test_signal_output_consistency.py` (20) | **default** | — |
| Performance | NYSE holiday table cached per year, label build 3.0x faster (L185–187, L311–312) | `src/marketdata/calendar.py` | `discover -s tests/marketdata` | default | FIXTURE timing |
| Workflow | Steps 6b, 8b, 11b gated on `vars.QUANT_PIT_PATH == 'enabled'`; parse-checked only (L212–218) | `.github/workflows/pipeline.yml` | workflow-parsing tests (296) | opt-in | never run on GitHub |

**Owner decisions (L361–366):** enable `QUANT_PIT_PATH`; choose production label; re-base split-affected instruments; promote outcome `v2`. **Not done (L368–374):** PIT training never run on real data; D20 window could not be used; portfolio/backtest/risk/execution not inspected; `fusion_contradictions` duplication and canonical-id churn remain. **Deployment prerequisites (L376–380):** TD-35 B-1, B-2, B-3; a GitHub run of the opt-in steps; a real-data baseline.

## Handover §5.14 rows

**§5.14 does not exist** in `QUANONIC_MASTER_HANDOVER.md` (sections 1–10; §5 "Methodology" L115–147 has only the
subsections Features, Labels, Outcomes, Models, Signals). No handover file contains "5.14" (VERIFIED, grep). The
closest equivalents, the open-item tables, are extracted below. Status: **NOT FOUND — the coordinator's reference may
point to a different version of the handover.**

### Master handover §8 "Technical debt and unresolved issues" (L197–212), every row

| # | Area | Issue | Source cited |
|---|---|---|---|
| H8.1 | Publication (TD-35) | B-1 branch protection absent; B-2 runner behaviour unverified; B-3 adoption sequence never executed; B-6 retention decision (90 days or 600 assets) | final adoption readiness |
| H8.2 | Labels | Default path still legacy; d1 under `pit-session-v1` excludes regular-hours events | quant report §8 |
| H8.3 | Outcomes | Stored `v1` rows may be mis-measured; `suspect_reference_gaps()` counts them read-only | 12-Nov report |
| H8.4 | Prices | Split-vintage-break instruments stop advancing until re-based | quant report §2.2 |
| H8.5 | Fusion | `fusion_contradictions` duplicates; review cases reset; `fusion_timeline` restamps (D5) | 12-Nov report |
| H8.6 | Identity | Canonical-id change orphans/duplicates studies and observations (partly TD-20) | 12-Nov report |
| H8.7 | News | Duplicate links reset after archiving; `src/news/*` unused in production | 12-Nov report |
| H8.8 | Execution CLI | Kill switch in memory; approval not bound; `--dry-run` writes | 12-Nov report [REPORTED] |
| H8.9 | Not audited | portfolio, backtest, risk engine, IBKR adapter and paper-account guard, trading loop, paper sessions, entity resolution, event extraction | both reports |
| H8.10 | Capture | 0 of 20 qualifying REALTIME sessions; capture task Disabled | project memory, schtasks |

The table omits open register items TD-19, TD-21, TD-22, TD-25, TD-27, TD-28, TD-31–TD-34 and TD-36 (see conflicts).

### Master handover §9 "Owner decisions still required" (L214–223)

1 enable `QUANT_PIT_PATH` and choose the production label; 2 re-measure or accept `v1` outcomes, promote `v2`;
3 re-base split-affected instruments; 4 TD-35 B-1/B-2/B-3/B-6; 5 paper-account guard options (a)/(b)/(c);
6 authorize a non-protected real-data baseline source; 7 realtime market-data plan and capture re-enablement;
8 commit strategy and fate of local-only `backup-before-redact`.

### Other handover open items

- §6 (L149–160): scheduled default path still writes legacy labels; default training reads `--label-version v1`, so walk-forward evidence is on look-ahead-biased targets; no proven model, `predict.py --experimental`.
- §10 priorities (L225–231): commit the work safely; real-data baseline; label decision then controlled `QUANT_PIT_PATH` run; TD-35 B-1–B-3; audit portfolio/risk/backtest/execution.
- Quant handover §6 (L149–155) decisions 1–5 (same as quant report plus baseline authorization); §7 (L157–165) prerequisites B-1, B-2, B-3, B-6, first GitHub run of 6b/8b/11b, committing.
- Repository state (L30–46): `backup-before-redact` is local-only with 4 commits on no remote, not inspected, never push without owner review; all recent work is uncommitted (190 porcelain entries, 61 modified, 133 untracked files); `main` 330 behind; git object store holds leftover temp objects, not removed (L399–419); `core.autocrlf` not set on the source laptop (L421–426).
- Next-session prompt (L1–69): verification first; expected counts above; expect 6,639 tests if the venv is rebuilt with approval; never enable `QUANT_PIT_PATH`.
- Environment (L91–106): capture task Disabled on the source laptop; never run capture on both laptops; requires the gateway and a daily login.

## Decisions

### TD-35 Stage 0 approved decisions D1–D10 (`QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md` L24–33; register L4569–4580)

| Id | Approved constraint |
|---|---|
| D1 (L24) | Scheduled decision clock: the actual `predictions.predicted_at`; event availability does not imply a decision |
| D2 (L25) | Evidence-based timing only; measured stage duration only where evidence survives; the 5-minute skew tolerance only flags; missing or inconsistent evidence fails closed |
| D3 (L26) | Retain `report_set`; no production switch to `fingerprint`; record `identity_basis`; lineage via TD-20 tables; identity migration needs separate design and approval |
| D4 (L27) | Bounded reconstruction is never verified history; sensitivity-only, never pooled, never a live-realizability claim |
| D5 (L28) | Freeze `fusion_timeline` as a diagnostic; never delete; writes stop at Stage 4 |
| D6 (L29) | Immutable report versions keyed (report id, content hash); hash recipe finalized and versioned before Stage 3 |
| D7 (L30) | No canonical `news_articles.stored_at` for now |
| D8 (L31) | Preserve first-seen evidence for unchanged content, as a requirement; "does not authorize Stage 1 code or deployment" |
| D9 (L32) | V5 replay approved in principle after Stages 2–6, separately; all outputs `simulated_replay`; T6B/T7/V4/run #19 immutable |
| D10 (L33) | Durable availability for official history; requires a subsequent run's verification; never backdate |

Frozen with them: constraints A (commit-confirmed availability), B (immutable report versions), C (actual decision
time) (L37–59) and precision requirements 1–8 (L63–73). Note: the design doc's §12 (L453–465) lists D1–D9 as *questions*
with different wording; D10 was added by the roadmap (register L4543).

### TD-35 open questions Q1–Q6 (owner decisions doc L111–141)

Q1 content-equality recipe timing for Stage 1 (option a: finalize recipe first, recommended; option b: interim
comparison) and the semantics of a changed re-extraction; Q2 what makes a fusion decision "unchanged"; Q3 freeze canonical
`ingested_at` = collection time (code inconsistent; recommended collection); Q4 historical sentiment recomputation is
unevidenced; Q5 durability lags one run; Q6 historical features are unavailable on the strict basis. Stage 1 code
implements answers to Q1(a), Q2 and Q3 (register L4618–4632) without a recorded approval; the 2026-11-17 decision record
still lists Q1–Q6 as open (ARCH L137–139).

Separate, colliding numbering: Stage 2 review questions Q1 (make durability monotonic), Q2 (gate `fuse_events` on T2),
Q3 (fold child-row reconciliation in) (register L4708–4713); the Stage 2 plan maps Q1 to Scope B and Q2 to Scope C
(L4752–4761) and asks for four approvals (L4751–4762).

### 13 open B-* decisions (`docs/quanonic/ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md`)

The document and the mission report claim **13** (mission report L33, L134), but only **12** B-* sections exist:
B-PIT (L31), B-LABEL (L42), B-OUT (L52), B-REBASE (L61), B-BASELINE (L69), B-TD35 (L77), B-GUARD (L83),
B-MDATA (L93), B-CAPTURE (L102), B-COMMIT (L109), B-BRANCH (L118), B-TEST (L125). All OPEN, owner approval required.
"Other open items" (L133–140): TD-36 historical backfill, TD-35 Stages 3–4, Stage 0 Q1–Q6, TD-33 calendar. The
13th may be the "others" row of the mission report's table (L115). Part A lists 16 "made" decisions A1–A16 (L10–27).

### TD-35 Stage 2 blockers B-1…B-6 (pre-adoption review L433–441; register L5136–5140)

| Id | Status |
|---|---|
| B-1 branch protection on `db-publication-ledger` | OPEN (external, owner) |
| B-2 GitHub-runner verification | OPEN (external) |
| B-3 strict adoption order | OPEN (runbook prepared, never executed; readiness L32) |
| B-4 durable committed before ledger evidence | RESOLVED in local code (register L5091) |
| B-5 bootstrap reopens on restored DB | RESOLVED in local code (register L5110) |
| B-6 asset retention before 1,000-asset limit | OPEN owner decision; deadline 90 days after adoption or 600 assets (readiness L419) |

### TD-20 / D5 dependencies and TD-20 decisions

- Design D and the Tier-1 direction approved with T2 (register L1925); each of T2, T3, T4, T5, T6A, T6B, T7, T8, T9 was approved "only" individually (L1925, L2107, L2326, L2533, L2807, L2980, L3229, L3524, L3697).
- Open: when and under what supervision to run `--identity-scheme fingerprint` (L2370, L2791) — and D3 now forbids a production switch to `fingerprint` (owner decisions L26), so this TD-20 decision is constrained by D3; T10+ not started (L3904); whether to run a real `--execute` rebuild (L3906–3909); whether to connect recovered data to production (L3214–3217, L3682–3684); deleting the retained attempt-1 file (TD20 handoff L111); retention of older backup generations (L1667–1670); TD-20 options (a)/(b)/(c) for the event-feature gap (L1256–1261).
- D5 freezes `fusion_timeline` until Stage 4, which depends on TD-20 lineage tables (D3, roadmap Stage 4 "D3, D5"); 12-Nov F21 and handover H8.5 defer to D5.

### 12-Nov owner decisions 1–4 (doc L252–258)

1 adopt `pit-session-v1` and the availability rule in scheduled event-study stages; 2 re-measure stored outcomes or accept `v1`; 3 accept or extend reduced venue coverage; 4 asset retention (B-6).

### Other owner decisions found

- 13-Nov report L361–366: enable `QUANT_PIT_PATH`; production label; re-base; promote outcome `v2` (+ real-data source, §9).
- TD-18 (L419–422) recompute event confidence; TD-19 (L479–484) concurrency strategy; TD-25 (L909–912) Polygon plan / benchmark; TD-26 (L1108–1114) instrument then decide; TD-29 (L3968), TD-30 (L3991), TD-34 (L4238) fixes and new artefacts; TD-36 (L4356, L4411) cutoff use and deployment consequence; TD-27 enabling `PRAGMA foreign_keys` (L2027–2029, L2306).
- T3: switching on `--fail-on-dangling-references` is a T8 obligation (L2216–2220), not yet done.
- Stage 2 core: durability activation (core doc L322; register L4808–4812).
- Final adoption readiness owner decisions 1–6 (L509–516): B-1 and B-2; sign off B-4/B-5; accept L-1/L-2/L-3/L-5; approve runbook incl. L-7 check; decide B-6; inventory out-of-repository tools.
- Pre-adoption review follow-ups 1–5 (L457–471) and unwritten register recommendations (L473–475).
- Master handover §9 items 1–8 (above); TD20 handoff L106–111.

## TD-35 authorization conflict

**1. Architectural approval (recorded).** Stage 0 recorded D1–D10, constraints A–C and precision 1–8 as approved
(owner decisions L20–73, §7 L147–148; register L4563–4583). The same documents say explicitly: "This document does not
authorize Stage 1 or any other implementation stage" (L3–4); Stage 1 "NOT authorized; awaits separate explicit approval,
and Q1–Q3 should be answered with it" (L149); "Stages 2–8, V5 NOT authorized" (L150); D8 "does **not** authorize Stage 1
code or deployment" (L31); register L4565 "Stage 1 is NOT authorized".

**2. Local implementation (performed, authorization not recorded).**
- Stage 1 was implemented the same day (register L4612–4662; Stage 1 doc L5–7). The Stage 1 doc cites only D8 as its basis and itself says D8 "covers the requirement, not the deployment" (L211–212); no implementation approval is quoted anywhere.
- The Stage 2 plan (L3) says "PLANNING ONLY. No implementation is authorized or performed" and requests approval of scopes A, B, C and benchmarks (L334–340; register L4751–4762). No document records that approval.
- Stage 2 core (register L4771, "completed 2026-11-11"), Scope C (L4827), manifest v2 (L4887), Scope B (L4985, modifying 24 workflows and adding one) and B-4/B-5 (L5085) were all implemented. Only the Scope B report asserts "Scope B is now authorized" (Scope B doc L526), with no source; the B-4/B-5 report refers to "the Scope C owner decision that the bootstrap be removable" (L275–276), also unrecorded.
- The 12-Nov mission further changed Stage 2 code (`db_publication.py`, C10) and two DB workflows (C1).
- The 2026-11-17 decision record lists "Content-addressed publication with CAS pointer (Scope B) chosen" (A14, citing the plan's *recommendation*) and "legacy bootstrap permanently retired (B-5)" (A15, citing an implementation report) under **decisions made**, although the plan and the pre-adoption review (L457–461) presented both as decisions awaiting owner approval.
- Classification: OWNER DECISION / NOT VERIFIED — approvals may have been given in chat sessions that were not written down; the documents do not show them.

**3. Deployment authorization (none).** Every report says not deployed, not merged, not committed (Stage 1 L5; Scope B L7;
manifest v2 L7; B-4/B-5 L7). The final adoption readiness review "grants no authorization to merge, deploy, bootstrap or
resume anything" (L18); the pre-adoption review "is not permission to merge or deploy" (L56). Committed workflows still
use `--clobber` (doc-mission C#2). Stage 2 is **implemented locally, not deployed**; merging it before the B-3
bootstrap would make every DB workflow fail closed (`ledger_missing`, register L5059–5060).

## IBKR funding / capture options

Source: handover memory `ibkr-funding-pending.md` (CONFIDENTIAL; account ids, usernames, amounts and ticket details
omitted) and ARCH B-GUARD (L83–91), B-MDATA (L93–100), B-CAPTURE (L102–107).

**Open decision: how capture should behave when the gateway session holds a live account rather than a paper account.**
Options offered and deferred by the owner ("re-offer these, do not pick one for them"):
- **(a)** record and flag the account per session, never refuse; hard-refuse only in the trading layer (the earlier session's recommendation, because capture is read-only and refusing loses a session's data);
- **(b)** capture refuses to run on a non-paper account;
- **(c)** guard only the execution/config layer, leaving capture with no record of which account its data came from.

Context: `src/execution/adapters/ibkr/config.py` refuses `IBKR_ENVIRONMENT=live`, but that is only an environment
declaration; nothing asks IBKR which account the session actually holds; a read-only `accounts()` transport call exists
(to be re-verified). The paper account receives DELAYED data, so 0 of the 20 required qualifying REALTIME sessions exist.
Only one of the live/paper logins may hold a market-data session at a time. Realtime through the Client Portal API is
not provided by the free streaming quotes; IBKR described a capped per-exchange snapshot billing route that makes the
paid bundles optional; a per-request vs per-instrument counting ambiguity (31x downside) is modelled as unknown; the
bounded validation harness `scripts/validate_market_data_billing.py` has never been executed (ARCH L94–96).
Capture history (memory `capture-task-running.md`): 35 days with zero bars (2026-09-25 to 2026-10-30) from gateway
auth failures and a supervisor latch defect in `scripts/run_capture.py` (`supervisor_gone()`), fixed 2026-10-30 as
uncommitted work at the time; `capture_status.py` computed but ignored `supervisor.age_seconds`. Task Disabled on the
source laptop (environment handover L95). Memory `corpus-v2-local-only.md`: tests that touch the corpus use
`skipUnless` and pass vacuously when it is absent.

## Document conflicts

| # | Topic | Doc 1 (date, line) | Doc 2 (date, line) | More recent |
|---|---|---|---|---|
| X1 | Walk-forward "opt-in" vs "default" | Register 2026-11-13 heading "local, uncommitted, opt-in" (L5260); quant report "opt-in point-in-time path" (L11) | Register L5280 and quant report L16, L116: walk-forward is the **scheduled default**; price-basis and signal fixes are also default; handover §6 L159 says default training uses legacy labels | same day; ARCH A16 (2026-11-17) qualifies "default (local)" |
| X2 | TD-31 status | Register TD-31 OPEN (L3995; "unchanged and OPEN" L4199, L4255) | 12-Nov report C2 (L122–124) and register L5172: event history now excludes the event itself in the scheduled stage | 12-Nov; TD-31 never updated by reference |
| X3 | TD-29 / TD-30 production status | Register L4113, L4146–4149 (2026-11-10): production paths open | 12-Nov fixes `compute_features.py`; 13-Nov adds opt-in `pit-study-v1`; neither updates TD-29/TD-30 by reference; 12-Nov §A row 10 calls the label look-ahead "not in the register" although TD-30 L4146–4149 recorded it | 12/13-Nov |
| X4 | Foreign-key count | Register L1526 (2026-11-04): 4 FK declarations repository-wide; L3622 (2026-11-09): 4 of 44 tables in the T7 DB | Doc-mission report C#7 (2026-11-17): 9 `REFERENCES` clauses in source | 2026-11-17 (different measure; T2 added one) |
| X5 | Number of open owner decisions | Doc-mission report L33, L134: 13 open B-* decisions | ARCH doc (2026-11-17): 12 B-* sections | same date |
| X6 | Q1–Q3 identifiers | Stage 0 Q1–Q6 (2026-11-10, owner decisions L111–141) | Stage 2 review Q1–Q3 and plan Q1/Q2 (2026-11-10, register L4708–4761) use the same labels for different questions | same date |
| X7 | Status of Stage 0 Q1–Q3 | ARCH L137–139 (2026-11-17): Q1–Q6 open | Register L4618–4632 (2026-11-10): Stage 1 code implements Q1(a), Q2, Q3 | ARCH more recent, but contradicts the implemented code state |
| X8 | Stage 1/2 authorization | Owner decisions L3–4, L149–150; Stage 2 plan L3 (2026-11-10): not authorized | Scope B doc L526 (2026-11-11): "Scope B is now authorized"; ARCH A14/A15 list Scope B and B-5 as decisions made | 2026-11-11/17 claims lack a source |
| X9 | Technical readiness | Final adoption readiness (2026-11-11, L24): "no material technical defect was found" | 12-Nov C9/C10 fixed L-1, L-3, L-4 in hydration and `db_publication.py` | 12-Nov (low findings, but code changed after "ready") |
| X10 | CLAUDE.md presence | Environment handover (2026-11-17, L108): no `CLAUDE.md` in the project | Doc-mission report (2026-11-17, L10): `CLAUDE.md` created; it exists now (VERIFIED, repo root) | doc-mission (later the same day) |
| X11 | `core.autocrlf` | Repository-state handover (2026-11-17, L421–426): not set (source laptop) | ARCH B-COMMIT L114 and doc-mission L112: `core.autocrlf=true` on this machine | same date, different machines — line-ending risk for B-COMMIT |
| X12 | Publication protocol in the pipeline | Master handover §3 (2026-11-17, L64–85, tagged VERIFIED): pipeline downloads/verifies/publishes via `scripts/db_publication.py` | Doc-mission C#2 (2026-11-17): committed workflows still use `--clobber`; protocol exists only locally; master §6 L151 says not committed | equal; §3 reads as deployed |
| X13 | Workflow counts | Register TD-05 "19 of 23" (L168), TD-13 "all 24" (L318), Stage 2 plan "20 write db-latest" (L4744), Scope B "23 operational" (L5031) | Master handover L56 and doc-mission C#1 (2026-11-17): 27 = 26 committed + 1 untracked | 2026-11-17 |
| X14 | TD-26 headline | Register L3235 "THE ORIGINAL DEFECT IS MEASURABLY CLOSED" | Register L3627 and TD20 handoff L117: closed for the recovered artefact only, not production | consistent detail; headline overstated |
| X15 | TD-35 meaning | Register L4241 (disclosure: news collected after cutoff) | Register L4438–5316 (Stage 0–2 publication programme under the same id); doc-mission C#12 | — |
| X16 | Capture task state | Memory `capture-task-running.md` (2026-09-21): runs as a scheduled task | Master handover §8 L212 / environment L95 (2026-11-17): Disabled | 2026-11-17 |
| X17 | Handover debt completeness | Register: TD-19, 21, 22, 25, 27, 28, 31–34, 36 open | Master handover §8 (L197–212) lists none of them | handover (omission) |
| X18 | TD-20 fingerprint decision | Register L2370, L2791 (2026-11-04/09): owner to decide when to run `fingerprint` | Owner decisions D3 (2026-11-10, L26): no production switch to `fingerprint` for the initial stages | D3 (later); register never reconciles |
| X19 | 12-Nov §F vs register mirror | 12-Nov §F L241 includes "denial markers match bare substrings" and §F L237 "confidence ceiling below floor" | Register mirror L5228–5233 omits the denial-marker item | register (same date) |
| X20 | TD-25 follow-up | Register L1136–1139: next Sunday run (2026-11-08) will exercise it | No later entry; status unknown | — |

## Areas never audited

Consolidated from 12-Nov §F L247–250 and capability table L49–67; register L5241–5243 and L5312; quant report L372;
doc-mission L70–74 and §G; master handover §8 L211 and §10 L231; TD-22.

- **Never audited behaviourally:** `src/portfolio`, `src/backtest`, risk engine, signal evaluation, IBKR adapter and its paper-account guard, trading loop, paper sessions, market-data capture, attribution, memory, experiments, autonomous research (autoresearch), challengers, promotion, adaptive layer (`src/adaptive`, about 13k lines, dormant), entity resolution, event extraction, source credibility.
- **Execution invariants** (models do not submit orders; risk is a hard gate; order intent separate; broker authority for fills) not verified end to end (12-Nov §H L321–324).
- **Calibration and drift monitoring:** code exists, no scheduled caller (12-Nov L59).
- **Never run in production:** ten subsystems (register L593–601), `src/news/*` canonical ingestion, the experiment engine runs.
- **GitHub-side, never verified:** runner behaviour (B-2), branch protection (B-1), the archive-push-before-publish step, opt-in steps 6b/8b/11b, repository settings and rulesets (doc-mission L71).
- **Real-data predictive value:** untested; all results FIXTURE (quant report L23, §9).
- **Production effect of the 12-Nov defects:** how many production rows the look-ahead, outcome and archive defects affected is unknown (12-Nov L305–306).
- **Uninvestigated findings:** `experiments.duplicate_comparisons: 18` (register L2231–2234); TD-25 since 2026-11-04; manifest v2 production assumptions (L4972–4974).
- **Provider licensing and redistribution terms:** not established (doc-mission L72, §G 5).
- **This sweep did not read in full:** the TD20 T2–T9 reports and the QUANT_MODELS reports (summarised from the register only); the roadmap, design, transaction review and manifest v2 reports beyond their status sections.
