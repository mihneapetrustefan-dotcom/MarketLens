# M05 — P5 shadow rehearsal: pre-remediation code vs M04 code on real data

**Status: DONE (2026-12-01).** Counts and ids only. Full outputs stay outside the
repository in `_m05_realdata\<ts>\reports\`.

## 1. Stage classification (static, `pipeline.yml` at `50e0517` and at `f224abc`)

Classes (brief §8.2): **R** network-free and rehearsable · **N** needs the network · **P** execution / trading /
publication / capture, never run · **D** D20- or protected-touching, never run. Gated opt-in stages are listed as
**G** (never run: they execute only when `QUANT_PIT_PATH` is enabled, which §3.9 forbids).

| Step (`pipeline.yml`) | Script | Class | Evidence |
|---|---|---|---|
| Download database | `db_publication.py download` (new) / `gh release download … marketlens.db` (old) | P | publication protocol; Phase 1 obtained the copy instead |
| Verify durability | `db_publication.py verify-durability` | P | TD-35 ledger (not bootstrapped) |
| 1 Backfill article entities | `backfill_article_entities.py --apply` | R | no network import; local entity resolution |
| 2 Populate events | `populate_events.py --apply` (+ `--archive-dir data/archives` in new) | R | archives are git-tracked under `data/` and may not be exported (§3.7): both sides get an EMPTY archive directory beside their copy (old code's default location; passed explicitly to new code) |
| 3 Fuse events | `fuse_events.py --apply` | R | local |
| 4 Cache price candles | `cache_price_candles.py --include-unstudied` | N | Polygon API (`POLYGON_API_KEY`) |
| 5 Build event studies | `build_event_studies.py --apply` (+ `--incremental` in new) | D | computes `DEFAULT_WINDOWS` = d1, d3, d5, d10, **d20** (`src/domain/impact_models.py:93-97`) and writes the d20 window |
| 6 Build research observations | `build_research_observations.py --apply` | D | writes `{window}.*` labels for every study window, i.e. `d20.*` labels (`src/research/revisions.py:46` stage-6 label pattern) |
| 6b PIT labels | `build_pit_labels.py` | G | `vars.QUANT_PIT_PATH == 'enabled'` |
| 7 Compute features | `compute_features.py --apply` (+ `--archive-dir` in new) | **D — executed in error (incident I-2)** | computes and writes the protected predictor: `src/features/library.py:379` builds `market.return_{1,5,20,60}d` in a loop. The first classification (R) relied on a literal search that could not see the generated name |
| 8 Train models | `train_models.py --apply` | **D — executed in error (I-2)** | reads every numeric `research_features` row, `market.return_60d` included, as a model input (`src/modeling/dataset.py:268-284`) |
| 8b Train on PIT labels | `train_models.py --label-version pit-session-v1` | G | gated |
| 9 Predict | `predict.py --apply --experimental` | **D — executed in error (I-2)** | scores with the model's feature list, which includes the protected predictor |
| 10 Generate signals | `generate_signals.py --apply` | R | signals only (no order, sizing or routing import) |
| 11 Measure outcomes | `measure_outcomes.py --apply --predictions` | R | cached prices; `DEFAULT_HORIZONS` 15m…10d (no 20d) |
| 11b Outcomes v2 | `measure_outcomes.py --method-version v2` | G | gated |
| 12 Attribute errors | `attribute_errors.py --apply` | R | reads outcomes |
| 13 Build trading memory | `build_memory.py --apply` | R | reads outcomes/attributions |
| 14 Propose experiments | `run_experiment.py --propose --apply` | D | writes drafts into the `experiments` registry that holds `exp-d20-reversal-anchor-v2-protected`; family accounting counts every experiment of a family (`src/experiments/engine.py:709`) |
| 15 Research questions | `run_research.py --questions --apply` | D | reads `experiment_results` of every experiment (`src/autoresearch/observations.py:325`, `hypotheses.py:298`) |
| 16 Rebuild dashboard | `build_dashboard.py` | P | renders the published GitHub Pages file (`docs/index.html`) |
| Data-health / monitoring reports | read-only | — | run in Phase 2 (P4) under the §3.4 exclusions, not here |
| Publish / commit dashboard / alert | `db_publication.py publish`, `git push`, SMTP | P | publication and network |

**Rehearsed (R): 1, 2, 3, 10, 11, 12, 13**, plus **7, 8, 9, which were run before the misclassification was found
(incident I-2)**. All ran in pipeline order, each stage pair back-to-back (old, then new), under §3.6. Their results
are reported (§2) because they exist and the next stages consumed them, but no protected value is compared: the
comparison excludes `market.return_60d` rows in SQL, never reads protected-named columns and strips protected JSON
keys. Stages 10–13 read no `research_features`. No rehearsed script exposes a clock parameter (`build_memory.py --as-of` switches to a read-only report,
so it is not passed); the clock difference is bounded by running each pair back-to-back.

**Old code and the database path.** Every rehearsed old script (`f224abc`) accepts `--db` and uses
`DEFAULT_DB = <repo>/data/marketlens.db` only as the argparse default; the shadow runs pass `--db` explicitly. The
code copies contain no `data/` directory, so a stray default open would fail instead of creating a file; the runner
checks after the runs that no `data/` directory appeared in either code copy.

**Gating.** The new workflow's QB-001 gating (3←2, 8←7, 9←7, 10←9, 11←10) is applied on the new side; stages that are
not rehearsed (5, 6) count as "not failed", so 7–11 run on both sides on the already-published observations. The 7←6
gate itself therefore cannot be rehearsed here.

## 2. Setup and per-stage results

| Item | Value |
|---|---|
| Workspace | `_m05_realdata\20261201T115216Z\` (outside the repository) |
| Code | `code_old` = `git archive f224abc5689ae8b99680c19d16064ca80726d767`; `code_new` = `git archive 50e051799244167a8d252235284aa7da6ef469db` (no `data/`, `research/`, `docs/`) |
| Databases | `shadow_old.db`, `shadow_new.db`: copies of the pristine asset (SHA-256 `483b63d7…3c6e`, verified equal before the runs); each with an EMPTY `archives\` directory beside it |
| Interpreter / cwd | the repository's `.venv` Python; cwd = the code copy (never the repository) |
| Environment (§3.6) | every `*_API_KEY`, `*_TOKEN`, `*_SECRET`, `*_KEY`, `*_PASSWORD`, `IBKR_*`, `SMTP_*`, `GITHUB_*`, `GH_*`, `MARKETLENS_*`, `QUANT_*`, `PYTHON*` and provider-named variable removed; `HTTP(S)_PROXY`/`ALL_PROXY` (both cases) = `http://127.0.0.1:9`, `NO_PROXY` empty |
| Runner | stdlib `shadow.py` (`python -I`, outside the repository, deleted at the end); one log per stage and side in `reports\shadow_logs\` |

| Stage | Old: exit / seconds | New: exit / seconds | Stage summary (both sides unless stated) |
|---|---|---|---|
| 1 Backfill entities | 0 / 0.8 | 0 / 1.0 | 10,730 articles scanned, 99 new link rows; new also writes 3,971 link-provenance rows (QB-037) |
| 2 Populate events | 0 / 2.8 | 0 / 1.0 | 135 event reports; **93 events deleted "source article missing from live and archive"** (empty archive, §5 SD-1); new also records one TD-35 Stage 2 run (staged → confirmed) and keeps 133 first-seen contents (`report-content-v1`) |
| 3 Fuse events | 0 / 0.6 | 0 / 0.9 | 110 canonical events, 18 review cases, 78 stale canonical rows removed; new keeps 132 `decided_at` (`fusion-decision-eq-v1`), 1 changed, 2 new |
| 7 Compute features (D, I-2) | 0 / 28.5 | 0 / 32.9 | feature values written on both sides (the stage's total is not reported: it includes the protected predictor); new records the changed values as revisions (QB-191) |
| 8 Train models (D, I-2) † | 0 / 0.7 | 0 / 7.9 | **old: single chronological split, "insufficient data to fit — model will abstain on every prediction", 199 test-set predictions, all abstentions; new: walk-forward (5 of 5 valid folds), final ridge model on 1,249 rows, does not beat the baselines** |
| 9 Predict (D, I-2) † | 0 / 0.4 | 0 / 0.7 | old: 19 scored, 19 abstained; new: 13 scored, 1 abstained, 1,305 observations skipped as inside the training window (QB-235) |
| 10 Generate signals | 0 / 1.0 | 0 / 1.0 | 625 candidates, **0 created, 625 skipped as duplicates of stored signals**, 0 active; new sets aside 4,629 predictions of older retrains of the same specification (QB-113) |
| 11 Measure outcomes | 0 / 36.4 | 0 / 36.9 | old: 0 measurements (only abstentions to measure); new: **84** (12 non-abstention predictions × 7 horizons); cohorts 3,769 → 3,790 |
| 12 Attribute errors | 0 / 1.4 | 0 / 1.6 | new: attributions on the 84 new outcomes |
| 13 Build memory | 0 / 18.7 | 0 / 16.2 | integrity counts all 0 on both sides; knowable experiences 16,431 (old) / 16,467 (new) |

† **Derived from the protected predictor (review F1).** The scheduled training stage uses every numeric feature,
`market.return_60d` included (`src/modeling/dataset.py:268-284`), so the stage-8 models and everything downstream of
them (stage-9 predictions, the +84 outcomes, attributions, experiences) are derived from a protected predictor. The
same is true of every model the deployed pipeline has trained (the published database's 5,241 predictions). These
rows are reported as counts only; no value of the predictor is shown or compared. Whether such derived rows count as
protected is an owner question (O-M05-10).

No stage failed on either side, so no QB-001 skip occurred. No `data/` directory appeared in either code copy. Every
stage exited 0 with the network black-holed; none of them needs the network (stage 4 is excluded).

## 3. Comparison (`compare.py` + `colstats.py`, stdlib, read-only, §3.4 exclusions in SQL)

92 tables compared, keyed by primary key (rowid where none). Excluded whole: `autoresearch_protected_windows`. In
every other table the protected rows are excluded by the shared rule (windows, horizon days, `market.return_60d`,
d20/d60 labels and models, protected experiments). No protected-named column exists. JSON values are stripped of
protected keys before hashing. **46 tables are identical on all three databases.**

Evidence class: the comparison helpers are stdlib scripts outside the repository, deleted at the end as §3.3
requires (their SHA-256 are recorded in `CHECKPOINT.md`); their exclusion logic mirrors
`src/safety/protected_content.py`, which is TESTED on a synthetic fixture. The statements about what the helpers
excluded are therefore REPORTED, not independently re-runnable after the mission (review F4).

### 3.1 Tables that differ (rows: pristine / old / new; pairs: removed, added, changed)

| Table | Rows P / O / N | P→old (rm, add, chg) | P→new (rm, add, chg) | old vs new (only old, only new, chg) | Changed columns (names only) |
|---|---|---|---|---|---|
| `events` | 226 / 135 / 135 | 93, 2, 133 | 93, 2, 133 | 0, 0, 135 | old: `created_at`, `detection_time` (133); new: `ingestion_time` (133, NULL → value) |
| `article_event_links` | 226 / 135 / 135 | 93, 2, 133 | 93, 2, **0** | 0, 0, 135 | old: `created_at` (133) |
| `event_evidence` | 226 / 135 / 135 | 93, 2, 0 | 93, 2, 0 | 0, 0, 0 | — |
| `event_participants` | 274 / 161 / 161 | 115, 2, 0 | 115, 2, 0 | 0, 0, 0 | — |
| `canonical_events` | 185 / 110 / 110 | 78, 3, 0 | 78, 3, 0 | 0, 0, 0 | — |
| `canonical_event_reports` | 226 / 135 / 135 | 94, 3, 0 | 94, 3, 0 | 0, 0, 0 | — |
| `canonical_event_participants` | 231 / 136 / 136 | 98, 3, 0 | 98, 3, 0 | 0, 0, 0 | — |
| `fusion_decisions` | 1,738 / 1,740 / 1,740 | 0, 2, 133 | 0, 2, **1** | 0, 0, 135 | old: `decided_at` (133) + `canonical_event_id` (1); new: the 1 changed decision (`canonical_event_id`, `decided_at`) |
| `fusion_review_cases` | 26 / 18 / 18 | 8, 0, 18 | 8, 0, **0** | 0, 0, 18 | old: `created_at` (18) |
| `fusion_timeline` | 291 / 173 / 173 | 121, 3, 170 | 121, 3, 170 | 0, 0, 173 | `occurred_at` on both sides |
| `article_entities` | 50,599 / 50,698 / 50,698 | 0, 99, 0 | 0, 99, 0 | 0, 0, 0 | — |
| `research_features` (protected predictor excluded) | 39,765 / 39,765 / 39,765 | 0, 0, 5,481 | 0, 0, 31,234 | 0, 0, 31,234 | old: `value_json` (5,481: news/sentiment/event features); new: `calculation` (31,234) and `value_json` (17,574) |
| `trained_models` | 23 / 24 / 24 | 0, 1, 0 | 0, 1, 0 | 1, 1, 0 | — |
| `model_evaluations` | 23 / 24 / 24 | 0, 1, 0 | 0, 1, 0 | 1, 1, 0 | — |
| `model_baseline_comparisons` | 46 / 48 / 54 | 0, 2, 0 | 0, 8, 0 | 2, 8, 0 | — |
| `predictions` | 5,241 / 5,459 / 5,254 | 0, 218, 0 | 0, 13, 0 | 218, 13, 0 | — |
| `outcome_measurements` | 25,067 / 25,067 / 25,151 | 0, 0, 0 | 0, 84, 0 | 0, 84, 0 | — |
| `outcome_aggregates` | 3,769 / 3,769 / 3,790 | 0, 0, 3,769 | 0, 21, 3,769 | 0, 21, 3,769 | both: `computed_at` (3,769); new also the statistics of up to 149 cohorts |
| `error_attributions` | 28,428 / 28,428 / 28,521 | 0, 0, 0 | 0, 93, 0 | 0, 93, 0 | — |
| `attribution_evidence` | 68,295 / 68,295 / 68,492 | 0, 0, 0 | 0, 197, 0 | 0, 197, 0 | — |
| `attribution_review_queue` | 885 / 885 / 889 | 0, 0, 0 | 0, 4, 0 | 0, 4, 0 | — |
| `trading_experiences` | 25,067 / 25,067 / 25,151 | 0, 0, **25,067** | 0, 84, **0** | 0, 84, 25,067 | old: `created_at` (25,067) |
| `memory_patterns` | 803 / 803 / 813 | 0, 0, 803 | 0, 10, 803 | 0, 10, 803 | both: `created_at` (803); new also the statistics of 77 patterns, `notes_json` (187) |
| `memory_pattern_evidence` | 133,227 / 133,227 / 133,515 | 0, 0, 0 | 0, 288, 0 | 0, 288, 0 | — |
| `signals` | 592 / 592 / 592 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | — (new adds 2 columns) |

New tables on the new side only (rows): `article_entity_link_provenance` 3,971 · `research_feature_revisions` 31,234
· `walk_forward_runs` 1 · `walk_forward_folds` 5 · `walk_forward_assignments` 4,786 · `walk_forward_predictions`
7,460 · `attribution_subject_basis` 84 · `canonical_event_identity` 110 · `canonical_event_corroboration` 110 ·
`pipeline_runs` 1 · `pipeline_run_staging` 1 · `pipeline_run_consumption` 1. Created empty: `signal_provenance`,
`signal_status_transitions`, `canonical_event_aliases`, `canonical_event_transitions`,
`fusion_contradiction_resolutions`, `error_attribution_revisions`, `outcome_measurement_revisions`,
`research_label_revisions`, `trading_experience_revisions`. New columns: `outcome_measurements` +12, `signals` +2,
`predictions` +2, `trained_models` +1, `model_evaluations` +1.

### 3.2 Signals and predictions

| | Pristine | Old | New |
|---|---|---|---|
| Signals by status (identity version) | expired 41, superseded 11, suppressed 540 (identity column absent) | identical | identical, read as `signal-identity-v1` |
| Signals added | — | 0 | 0 (so "0 without a provenance row" is **vacuous**: the provenance path was not exercised) |
| Predictions | 5,241 | 5,459 (+218, all abstentions) | 5,254 (+13) |

## 4. History preservation on real data (the M03 append-only guarantees)

| Pre-existing rows | Old code | New code |
|---|---|---|
| deleted | the 93-event cascade (events, links, evidence, participants; 78 canonical events and their reports/participants; 8 review cases; 121 timeline entries) | **the same cascade, row for row** (old vs new: 0 only-old, 0 only-new) |
| overwritten | `trading_experiences.created_at` 25,067 · `events.created_at`/`detection_time` 133 · `article_event_links.created_at` 133 · `fusion_decisions.decided_at` 133 · `fusion_review_cases.created_at` 18 · `research_features.value_json` 5,481 (no prior value kept) · rebuilt: `fusion_timeline.occurred_at` 170, `memory_patterns` 803, `outcome_aggregates` 3,769 | **none of these history columns** (0 experiences, 0 links, 0 review cases changed; `decided_at` only on the 1 decision whose canonical event changed; events only gain `ingestion_time` where it was NULL) · `research_features` 31,234 changed **with every prior value kept in `research_feature_revisions` (31,234 rows)** · rebuilt as before: `fusion_timeline` 170, `memory_patterns` 803, `outcome_aggregates` 3,769 |

**Verdict (VERIFIED on a real copy):** the M03 guarantees hold on real data for experiences (QB-123), review cases
(QB-045), feature values (QB-191) and the event/link/fusion timestamps, and no stored signal was replaced on either
side. They do NOT cover `fusion_timeline` (frozen, D5) or `memory_patterns` and `outcome_aggregates`: those are
derived snapshots that both codes rebuild on every run.

## 5. Differences and dispositions

| # | Difference | Cause (evidence) | Disposition |
|---|---|---|---|
| SD-1 | 93 events and their cascade deleted on both sides | rehearsal artifact: archives live in `data/archives/` and may not be exported (§3.7); both codes treat a source article missing from the live table AND the archive as gone (identical stage-2 log line on both sides). In CI the archives are present | expected effect of the rehearsal setup; not a code difference (old vs new identical) |
| SD-2 | Old overwrites 5 history columns; new does not | QB-123 (experiences), QB-045 (review cases), TD-35 Stage 1 / `fusion-decision-eq-v1` / `report-content-v1` timestamp preservation (pre-M02 work preserved in `3ef3be8`, QB-215; the new stage logs name the rules) | expected effect (intended) |
| SD-3 | New fills `events.ingestion_time` on 133 events | `platform_collection_time(article)` (`src/events/extractor.py:444`): the article's own collection time, written where the column was NULL (226/226 NULL on the published database, `REAL_DATA_DIAGNOSTICS.md` F-R2) | expected effect (TD-36 collection timestamp) |
| SD-4 | Features: new changes `calculation` on 31,234 rows and the value on 17,574 (13,551 numerically different, 3,989 → NULL, 34 NULL → value) | broken down below (review F6) | price part: expected effect (QB-218); news/sentiment and event parts: mixed, partly the rehearsal artifact; **owner question O-M05-5** (scale ≫ the "co-timed observations" O-M04-9 described; v1 values change in place) |
| SD-5 | Old cannot fit a model (abstains on everything); new fits a walk-forward model (no edge over the baselines) | single-split vs walk-forward training and the one-population scoring rule (QB-231…QB-235, pre-M02 work preserved in `3ef3be8`). It is **consistent with** `REAL_DATA_DIAGNOSTICS.md` F-R4 but does not explain it: the 5 monitored models were trained in July–August on other data, and their abstention reasons were not read (hypothesis, NOT VERIFIED; review F5) | expected effect; the first release turns abstentions into scored EXPERIMENTAL predictions (O-M05-2); derived from the protected predictor (†) |
| SD-6 | New: +13 predictions, +84 outcomes, +93 attributions, +84 experiences, +10 patterns, +21 cohorts | downstream of SD-5 | expected effect |
| SD-7 | New tables and columns | M02–M04 additive schema (`VERSIONING_DECISIONS.md` of M03 and M04) | expected effect |
| SD-8 | `fusion_timeline.occurred_at` (170), `memory_patterns` (803), `outcome_aggregates.computed_at` (3,769) rewritten on both sides | pre-existing rebuild behaviour, identical in both codes (only the clock differs between the sides) | finding, not a regression; `fusion_timeline` is frozen (D5): owner question O-M05-6 |
| SD-9 | 0 signals created on both sides | all 625 candidates duplicate a stored signal | the signal-identity-v2, provenance and status-transition paths are **not exercised on real data** (limitation) |

**SD-4 breakdown (pristine → new; protected predictor excluded; review F6).**

| Feature group | Numerically different | → / from NULL | Cause | Archive-dependent? |
|---|---|---|---|---|
| price-derived (`market.*` except the protected one, `liquidity.*`, `volatility.*`, `technical.rsi_14`) — 11 features | **11,661** (1,009–1,135 per feature) | 0 | QB-218 `pit-availability-v1`: only candles whose close was published by the cutoff | no: pure code effect |
| `news.*`, `sentiment.*` — 4 features | 1,257 | 3,707 | how each code reads articles that the empty archive no longer supplies (the old side also changed 4,964 of these values); a code part cannot be separated without the archives | yes (SD-1) |
| `event.*` — 6 features | 633 | 316 | `prior-events-v1` (the event itself excluded from its history, QB-218), QB-249 (the three context-keyed features), and the 93 deleted events (the old side changed 517 `event.*` values) | partly (SD-1) |
| **Total** | **13,551** | **4,023** (3,989 + 34) | | |

**Unexplained differences: none.** No defect was found in the stage code that needs a fix in M05. (The review
found two gaps in M05's own exclusion rule; see §7.)

## 6. What this rehearsal does NOT prove

- the network stages (4 price cache; the `daily.yml` collection), the alerts (SMTP), the GitHub runners, `gh`,
  `GITHUB_TOKEN` permissions;
- publication: download/verify-durability/publish, the ledger (not bootstrapped), the dashboard commit;
- the schedules, concurrency between workflows, time limits, real-time behaviour;
- stages 5, 6, 14, 15 and 16 and the gated 6b/8b/11b (never run), and the 7←6 gate;
- the archive-aware paths of stages 2 and 7 (no archives in the rehearsal);
- signal creation, provenance and status transitions on real data (SD-9);
- anything about predictive or trading value.

## 7. Independent review follow-up (2026-12-01)

The review (F2, F3) found two gaps in M05's own exclusion rule, not in the stage code. First, `signals` carries no
model link, so a signal derived from a d20/d60 model with an ordinary horizon was kept. It is now linked through
`signal_contributions` and `signal_provenance`. Second, per-model `outcome_aggregates` cohorts were not filtered;
they now are. A third fix scopes the `evaluation_id` link to the `model_*` tables (TESTED: 3 new tests). The
comparison was re-run with the corrected rule (`reports\shadow_comparison_rerun.json`): **all 92 tables give the
same counts as the first run, and so do the signal and prediction summaries.** On these copies the corrected rule
excludes no additional row. That does not prove the published database holds no d20/d60 model (NOT VERIFIED; only
the protected rows' absence from the compared sets is shown).
