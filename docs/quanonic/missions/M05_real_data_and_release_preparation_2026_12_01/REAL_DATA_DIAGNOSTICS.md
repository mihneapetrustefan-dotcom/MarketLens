# M05 — P4 real-data diagnostics (read-only)

Counts and ids only. No article text, title, URL, individual price or personal data is reproduced here; the full
report outputs stay outside the repository in `_m05_realdata\20261201T115216Z\reports\`. Nothing here is evidence
of trading performance.

## 1. Asset provenance

### 1.1 How CI obtains the published database (static)

| Question | Deployed workflows (`origin/main` as last fetched locally, `85489e3`, 2026-11-17) | M04 code (`50e0517`, not deployed) |
|---|---|---|
| Release | `db-latest` | `db-latest` (container only) |
| Asset | `marketlens.db`, one mutable asset (`gh release upload --clobber`) | immutable `marketlens-<sha256>.db`, chosen by the last `publication` entry of `ledger/db-publications.jsonl` on branch `db-publication-ledger` |
| Compression / splitting | none | none |
| Verification | none beyond a successful download (`ls -la data/marketlens.db`); retried 5× | the whole ledger hash chain is validated and the file's SHA-256 must equal the pointer (`src/pipeline/db_publication.py` `resolve`, `_download_verified`) |
| State | operational | the ledger is **not bootstrapped** (B-3 open; no local ref `refs/db-publication/*` or `refs/remotes/origin/db-publication-ledger`; `DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md` "not yet bootstrapped") |

The M04 verification function cannot run without the ledger, and reading the ledger branch would need a `git fetch`
of this repository or a `gh api` read, both forbidden (§3.5). The currently published database is therefore the
legacy asset `db-latest/marketlens.db`, obtained exactly as the deployed workflows obtain it (an HTTPS GET of the
release asset; `gh` is not installed on this laptop). There is no checksum asset to compare against.

### 1.2 Download and verification (VERIFIED, 2026-12-01)

| Field | Value |
|---|---|
| Release tag / asset | `db-latest` / `marketlens.db` (repository `<owner>/MarketLens`, public) |
| Mechanism | `curl.exe -sS -L --fail --proto =https` HTTPS GET of the release asset (no token; none needed) |
| Download time (UTC) | 2026-12-01T11:55:41Z → 11:56:03Z |
| Server metadata | `Last-Modified: Tue, 01 Dec 2026 09:58:42 GMT`, `ETag "0x8DF4F91AE56E3A4"`, `Content-Length 319500288` — identical in a header request before and after the download (no concurrent `--clobber` upload during the transfer) |
| HTTP status / bytes received | 200 / 319,500,288 (= `Content-Length`) |
| File header | `SQLite format 3\0` (first 16 bytes; no SQL run) |
| **SHA-256** | `483b63d79fc8d79f627925e22679f95ad665179772b5ae14768c3f0c14c83c6e` |
| Size | 319,500,288 B |
| Pristine copy | `_m05_realdata\20261201T115216Z\pristine\published_copy.db`, read-only file attribute, mtime 2026-12-01T11:56:03.227Z; the download was MOVED there (no second copy) |
| Guard proof | `src.safety.protected_paths.protected_category(<that path>)` → `None` (`is_protected` False), run from the `50e0517` code copy against the path string only; control string `…\data\marketlens.db` → `canonical_db`. No `--allow-protected-db` was ever passed |
| Disk check | free 874.9 GB ≥ 4 × 0.32 GB + 5 GB |

**Verification verdict.** Integrity is verified to the level the deployed CI verifies (a complete download), plus
length = `Content-Length`, an unchanged ETag across the transfer and a valid SQLite header. A ledger digest check (the
M04 protocol) is impossible until the ledger is bootstrapped; no checksum asset exists. Every report below opened
the file read-only and its SHA-256 and mtime were re-checked after each run (§2–§5 "pristine unchanged").

## 2. Data health (`data_health_report.py`, `data-health-v2`, 2.2 s, exit 0, pristine unchanged)

Report code: `git archive 50e0517` + the six M05 exclusion files (manifest #1–#6). 73 tables/views present; no
section errored. Every number below already EXCLUDES the protected D20 study in the SQL
(`protected-content-exclusion-v1`).

### 2.1 Orphans (QB-188)

| Relation | Child rows | NULL | Dangling rows | Dangling ids |
|---|---|---|---|---|
| observation → canonical_event | 1,358 | 0 | **1,173** | 1,173 |
| event_study → canonical_event | 1,358 | 0 | **1,173** | 1,173 |
| signal → canonical_event | 592 | 0 | **428** | 428 |
| signal → observation | 592 | 0 | 0 | 0 |
| prediction → trained_model | 5,241 | 0 | 0 | 0 |
| prediction → observation | 5,241 | 0 | 0 | 0 |
| evaluation → trained_model | 23 | 0 | 0 | 0 |
| baseline_comparison → evaluation | 46 | 0 | 0 | 0 |
| signal_contribution → prediction | 592 | 0 | 0 | 0 |
| feature → observation | 39,765 | 0 | 0 | 0 |
| label → observation | 22,853 | 0 | 0 | 0 |
| outcome → prediction | 21,973 | 0 | 0 | 0 |
| outcome → signal | 3,094 | 0 | 0 | 0 |
| canonical_report → event | 226 | 0 | 0 | 0 |
| pit_label → observation | absent (`pit_event_labels` never created: QUANT_PIT_PATH never enabled) | | | |
| order_intent / risk_violation → risk_decision | absent (`order_intents`, `risk_violations` not in the published database) | | | |

FK violations: the report measures dangling references per relation (above); the published database's own
`PRAGMA foreign_key_check` was not run (it would be ad-hoc SQL, §3.4).

### 2.2 Other sections

| Section | Result |
|---|---|
| Daily price coverage | 352 instruments with daily bars; **0** with a gap > 5 calendar days; 7 studied instruments (in `event_studies` and in `research_observations`) have no daily bars |
| Open price vintages | 1 open (instrument/interval pair); the SPY benchmark is not open |
| Failed / forbidden fetches | `price_fetch_outcomes` and `news_fetch_outcomes` **absent** (M03 tables; M03 is not deployed) |
| `events.ingestion_time` | **226 of 226** events NULL |
| Duplicate contradiction groups (QB-044) | 0 groups (`fusion_contradictions` has 0 rows); dedup view absent |
| Fusion review cases | 26, all open; `fusion_contradiction_resolutions` absent |
| PENDING outcome backlog | **0** pending; by status: available 16,431, insufficient_data 8,636 |
| UNKNOWN attributions | 10,018 unknown; on settled outcomes only (available 1,382, insufficient_data 8,636); 0 on non-settled |
| Mock execution rows | `brokers` absent (no execution tables in the published database) |
| Articles | legacy `articles` 10,730 from 12 sources; canonical `news_articles` 67,967 from 398 sources; `article_ingest_refusals` absent |

### 2.3 Unique-index readiness (QB-193 / QB-241; readiness only, nothing applied)

| Index | Table | State | Duplicate groups / rows |
|---|---|---|---|
| `uq_signals_identity_hash` | `signals` | **ready** | 0 / 0 |
| `uq_predictions_current_model_observation` | `predictions` | **ready** (the `superseded_at` column is absent, so the partial predicate is not applied and every row counts) | 0 / 0 |

Both keys are free of duplicates on the non-protected rows. Whether to apply the migration is the owner's (O-M03-4;
question O-M05-3).

## 3. Opt-in versions versus v1 (`version_comparison_report.py`, `version-comparison-v2`, 3.6 s, exit 0, pristine unchanged)

Evidence for future OG-1 decisions only; nothing is recommended.

| Version | Stored beside v1 on the published database? | Change versus v1 |
|---|---|---|
| Outcome method v2 | no (0 v2 rows; 25,067 v1 rows, 16,431 `available`) | not computable here: needs `measure_outcomes.py --method-version v2` on a copy |
| attribution-v2 | no (25,067 v1 primaries) | not computable here |
| memory-v2 | not stored (`build_memory.py --memory-version memory-v2` never ran) | not computable here |
| **memory-v3 "unexpected" band** (as-of expanding band vs the v1 cohort band) | computed from v1 outcomes by the report | of **25,067** outcomes: **964 change class**, 14,952 same, 9,151 undecided in either (6.1 % of the 15,916 decided) |
| corroboration-v2 | `canonical_event_corroboration` absent | not computable here |
| pit-session-v1 labels | `pit_event_labels` absent | not computable here |
| feature-inputs-v2 | not stored | not computable here |
| signal-identity-v2 | `identity_version` column absent: all 592 signals are v1 | none stored |
| evaluation-contract-v2 | column absent: all 23 evaluations are v1 | none stored |
| window-overlap-v1 vs exact-key-v1 | `autoresearch_window_usage` has 0 non-protected rows | 0 windows |
| Library-only (10): denial-markers-v2, cluster-v1, url-normalization-v2, taxonomy-v2, resolver-context-v2, roles-title-position-v1, entity-links-v2, source-tiers-v2, valuation-v2, research-sources-v1 | — | not computable here (each needs its stage re-run under the version on a copy; the reasons are in the report) |

## 4. Model monitoring (`model_monitoring_report.py`, `model-monitoring-v1`, 1.7 s, exit 0, pristine unchanged)

The 5 most recently trained scoring models that have predictions after their training window (`MAX_MODELS = 5`),
d20/d60 models and `market.return_60d` excluded:

| Model | Label | Status | Train window (UTC) | Training observations | Scored after training (non-abstention) | Resolved | Flag |
|---|---|---|---|---|---|---|---|
| `tm-8a9fe81be75641c4` | d5.abnormal_return (v1) | evaluated | 2026-07-06 → 2026-08-17 | 919 | 0 | 0 | < `MIN_EFFECTIVE_SAMPLE` (30) |
| `tm-b91cd0cfdfc94bdd` | d5.abnormal_return (v1) | evaluated | 2026-07-06 → 2026-08-16 | 908 | 0 | 0 | < 30 |
| `tm-aa4dae018ae24ad3` | d5.abnormal_return (v1) | evaluated | 2026-07-06 → 2026-08-16 | 908 | 0 | 0 | < 30 |
| `tm-afc88d03e4044c96` | d5.abnormal_return (v1) | evaluated | 2026-07-06 → 2026-08-16 | 896 | 0 | 0 | < 30 |
| `tm-0d2e9cd15a7b4b38` | d5.abnormal_return (v1) | evaluated | 2026-07-06 → 2026-08-16 | 896 | 0 | 0 | < 30 |

**Every model is flagged: calibration and drift cannot be measured** (no feature-drift values, no after-training
accuracy, Brier or ECE). The report selects a model only if a prediction dated after its training window EXISTS
(`_models`), and then counts only non-abstention predictions (`monitor_model`); a count of 0 therefore means that every
post-training prediction of these 5 models is an abstention (deduced from the code paths and the output; the
abstention reasons were not read). No model is promoted (all `evaluated`).

## 5. Duplicate comparisons (QB-253, `audit_duplicate_comparisons.py`, 1.0 s, exit 0, pristine unchanged)

**Cause (VERIFIED on the real copy): 18 redundant experiments = 10 groups (8 × 3 + 2 × 2 = 28 experiments).** Every
group is `signal_all` vs `signal_strength_threshold` on `directional_accuracy`; **none of the 28 was ever run**
(cause "same comparison, not all run", 0 distinct results). Each group is ONE stage-14 proposal batch: its members
were created within the same second, on 10 distinct dates (2026-09-09 → 2026-11-29, roughly weekly), and are named
"response to recurring `prediction_error`" (10), "`signal_error`" (8) and "`magnitude_error`" (10). The
recurring-error template proposes one draft per recurring error type, and the three types map to the SAME comparison
(same evaluators, parameters and dataset snapshot within a batch), so they share one `comparison_fingerprint`;
successive batches differ in their dataset snapshot and therefore form separate groups. Because none was run, no
comparison was double-counted in any result; the drafts inflate the experiment count only. The protected experiment
is excluded in the SQL (`PROTECTED_EXPERIMENT_SQL`, now also by name). Remedy options are the owner's (O-M05-4).

## 6. Findings (stated with evidence; not trading performance)

| # | Finding | Evidence | Disposition |
|---|---|---|---|
| F-R1 | 86 % of research observations and event studies (1,173 of 1,358) and 72 % of signals (428 of 592) reference a canonical event that is not in `canonical_events` | §2.1 orphans | owner question O-M05-1 (retention / canonical-identity history; consistent with TD-20, not diagnosed further without ad-hoc SQL) |
| F-R2 | `events.ingestion_time` is NULL for all 226 events | §2.2 | expected while M03 (TD-36 collection timestamp) is not deployed; re-check after release |
| F-R3 | The M03/M04 tables (`price_fetch_outcomes`, `news_fetch_outcomes`, `signal_provenance`, `signal_status_transitions`, `event_study_inputs`, …) and columns (`identity_version`, `evaluation_contract_version`, `superseded_at`) are absent | §2.2, §3 | expected: nothing from M02–M04 is deployed; they are created additively by the new code (see `SHADOW_COMPARISON.md`) |
| F-R4 | The 5 monitored d5 models have no non-abstention prediction after their training window; among THESE 5 (the report selects at most 5 models that have post-training predictions, `scripts/model_monitoring_report.py:102-112`, not all 23), the newest training window ends 2026-08-17 | §4 | owner question O-M05-2; the cause was not diagnosed (no ad-hoc SQL). The shadow rehearsal's "insufficient data to fit" for the old training code is consistent with it but is a hypothesis, NOT VERIFIED for these July–August models (review F5) |
| F-R5 | 18 duplicate comparisons come from one template proposing one identical draft per recurring error type | §5 | QB-253 cause closed; remedy O-M05-4 |
| F-R6 | 0 pending outcomes: every outcome is settled (65.5 % available, 34.5 % insufficient_data) | §2.2 | informational |

## 7. Re-run after the independent review (2026-12-01)

The review found two gaps in the exclusion rule: signals derived from a d20/d60 model through
`signal_contributions`/`signal_provenance`, and per-model `outcome_aggregates` cohorts. It also found that the
`evaluation_id` link reached `signal_evaluations`. All three are fixed in `src/safety/protected_content.py` (TESTED).
The four reports were re-run on the same pristine copy with the corrected rule (outputs `reports\<name>_rerun\`):
**every number is identical to §2–§5** (timestamps and version labels aside), and the pristine SHA-256 and mtime
were unchanged after each run. On this copy the gap therefore affected no reported number.

**Scope note (review F1, F9).** Every model the scheduled pipeline trains uses every numeric feature,
`market.return_60d` included; the d5 models of §4 and their predictions are therefore derived from the protected
predictor, as they are on GitHub today. They are reported here as counts and ids only, as M04's monitoring report
already treats them. Whether such derived rows, and the `d5.*.anchor-v2` labels that the protected study's readiness
check ties to that predictor (`src/impact/label_readiness.py:77-79`), must also be excluded is the owner's question
(O-M05-10, O-M05-11). §3.4 names neither.
