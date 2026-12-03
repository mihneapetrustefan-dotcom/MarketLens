# TD-20 T7 — research rebuild on an isolated T6B derivative — 2026-11-09

**Status: COMPLETE.** The research layer was rebuilt for all **1,129** recovered canonical
events into one new isolated database. **60 build checks, 0 failed.** The T6B recovery
base is byte-identical, every one of its 25 tables unchanged by row count *and* content
hash. No production database, workflow, model, signal or trading system was touched.
**T8 has not started.**

| | |
|---|---|
| **T7 database** | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_research_v3_2026-11-09.db` |
| **Size** | **92,160,000 bytes (87.89 MB)** |
| **SHA-256** | **`00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45`** |
| T7 run | `t7-5df4f67b606ed8bd`, status **`complete`** |
| Duration | 184.5 s (2026-11-09T19:05:21.063Z → 19:08:24.005Z) |
| Code commit | `f224abc5689ae8b99680c19d16064ca80726d767` |

---

## 1. Executive summary and outcome

| Output | Count |
|---|---:|
| **Event studies** | **1,129** (1,095 usable, 34 unusable) |
| **Research observations** | **1,129** (1,095 high, 34 invalid) |
| **Research features** | **37,125** (10,029 phase-6 carry-over + 27,096 phase-8 engine) |
| **Research labels** | **20,714** across 9 outcome windows |
| Event-study child rows | 12,622 returns + 1,080 volume + 1,095 volatility |
| Observations with ≥1 label | **1,080** |
| **Observations with all 22 non-peer features present** | **1,079** |
| Quarantine inherited from T6B | **0** |

**The headline result.** The diagnostic that started this programme measured
`_clean_rows(TRAIN)` = **0** complete-case rows — the model could not be fitted at all,
because 835 of 835 training observations were orphaned from `canonical_events` and five
`event.*` features were 0.00 % covered. On this derivative **1,079 of 1,129 observations
carry a value for every one of the 22 available features**, and the five `event.*`
features are at **100.0 %**. The chain from archived article → recovered canonical event →
observation → feature is closed end to end.

**Three things worth stating up front.**

1. **Instrument resolution reproduces production exactly.** All 1,129 recovered events
   resolve to exactly one primary instrument, giving 1,129 `(event, instrument)` pairs —
   **identical to the 1,129 pairs production's own observations used, with 0 extra and 0
   missing**, and every observation id reproducing the established formula.
2. **A real coverage gap exists and is reported, not filled.** 34 studies are
   `unusable` / `insufficient_history` across **8 instruments** — 7 with no cached
   candles at all (`bmwyy`, `coin`, `matic`, `sng`, `tlv`, `digi`, `brd`) and one
   (`para`) with only 60 daily bars. Their observations are **kept and marked invalid**
   with `insufficient_price_data`, carry **zero** labels, and **no return value was
   invented** (§13).
3. **One of my own look-ahead checks was too loose and failed the first attempt.** It
   matched the substring `relative_volume` inside the trailing-window feature
   `liquidity.relative_volume_20d`. That is a false positive, not a leak; the check was
   made precise rather than deleted, and the first attempt's temporary file is retained
   as failure evidence (§4.1, §10.1).

---

## 2. Owner authorization and exact scope

Authorized: **T7 only** — rebuilding the research layer on an isolated derivative of the
T6B recovered database, producing a new, independently identifiable research database.

| Not authorized, and not done | |
|---|---|
| Modifying the T6B recovered database | **not done** — byte-identical, verified 5 times |
| Modifying any production database, preserved snapshot or archive | **not done** |
| Repointing production configuration to T7 / updating `db-latest` / uploading | **not done** |
| Rebuilding production signals; new trade recommendations | **not done** |
| Training or promoting models; challengers; autonomous research | **not done** |
| Paper or live trading; IBKR; any broker or market-data API | **not done** — no network call of any kind |
| Running production pipelines; dispatching GitHub Actions; changing schedules | **not done** |
| Changing the T4 identity default; creating new historical canonical ids | **not done** — still `report_set`, 1,129 ids unchanged |
| Repairing the 37 excluded historical candidates | **not done** |
| Starting T8 | **not started** |
| Commit, push, reset, stash, discard | **none** — branch `fix-historical-retention`, HEAD `f224abc`, T2–T5 uncommitted and preserved |

---

## 3. T6B input — path, size, hash and verification

| | |
|---|---|
Path | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_recovered_v3_2026-11-09.db` |
Size | **7,503,872 bytes** — matches |
SHA-256 | **`4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6`** — matches |
Recovery run | `rec-6960bf0c10144da3`, status **`complete`** — confirmed |
Access | **byte copy once; the source was never opened writable** |

Required counts confirmed before anything was written:

| Item | Expected | Found |
|---|---:|---:|
Eligible canonical events | 1,129 | **1,129** |
Tier-1 / Tier-2 | 1,025 / 104 | **1,025 / 104** |
Membership edges | 1,670 | **1,670** |
Distinct event reports | 1,511 | **1,511** |
Canonical identity rows | 1,129 | **1,129** |
Identity basis | `report_set` | **`report_set` ×1,129** |
Recovery quarantine rows | 0 | **0** |
Reports with two canonical owners | 159 | **159** |
Out-of-set `fusion_decisions` pointers | 48 | **48** |

Also verified before use: the T6A manifest (`819a78c0…9426`) and the preserved run #19
snapshot (`f514c2b0…755d`). A mismatch on any of these would have stopped the run before
a byte was written.

Working tree at start: branch `fix-historical-retention`, HEAD
`f224abc5689ae8b99680c19d16064ca80726d767`, 47 modified/untracked paths.

---

## 4. T7 output — path, size and hash

| | |
|---|---|
**Path** | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_research_v3_2026-11-09.db` |
**Size** | **92,160,000 bytes (87.89 MB)** |
**SHA-256** | **`00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45`** |
SHA-256 at the atomic rename, before the run row was marked complete | `219721b2389aff818bbccf5f2686544da3d3bec93d352ab07a86689152b931ab` |
Page size / journal mode | 4,096 / `delete` (no WAL created) |
Tables | 44 |

The same sequencing disclosure as T6B applies: a SHA-256 is computed at finalization and
the run is then marked `complete` *inside* the finalized file, which necessarily changes
its bytes. Both values are published; **the authoritative hash of the artifact as it
stands is the post-update one**. Size is identical at both points — only the single
`t7_run` row changed.

### 4.1 Build and finalization sequence, as executed

1. Pre-flight (§3): hashes, counts, run status, destination, free space (10.26 GB against
   a 300 MB reserve), and confirmation that the destination is not the production
   database directory, the T1 backup directory or the archive directory.
2. Refuse if the final output exists; refuse if the temporary build file exists.
3. **Byte-copy T6B into the temporary file**, then assert the copy is byte-identical to
   T6B *and* that T6B itself is unchanged.
4. Copy reference and market data from the run #19 snapshot, opened `mode=ro` (§5).
5. `scripts/build_event_studies.py --apply` — unmodified (§7).
6. `scripts/build_research_observations.py --apply` — unmodified (§6, §9).
7. Features through `compute_features`' own functions (§8).
8. T6B immutability, reconciliation, point-in-time validation (§10, §11, §14).
9. `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, close every connection, assert
   no `-wal`/`-shm` sidecar.
10. **Reopen read-only and re-run the reconciliation** — all 25 T6B table fingerprints,
    the 1,670 edges, integrity, and the label/cutoff anti-join.
11. SHA-256; confirm the final path still absent; `os.rename`; recompute the hash.

**Attempt 1 and the retained failure evidence.** The first attempt completed every
calculation and then **correctly refused to finalize** because one check failed — my own
over-strict outcome-name test (§10.1). Per the brief, its temporary file was retained as
failure evidence and **not reused or overwritten**:

| File | Size | Status |
|---|---:|---|
`marketlens_research_v3_2026-11-09.building.db` | 92,160,000 B | **attempt 1, retained failure evidence** |
`marketlens_research_v3_2026-11-09.building.attempt2.db` | — | attempt 2, renamed to the final name |
`marketlens_research_v3_2026-11-09.db` | 92,160,000 B | **the finalized artifact** |

Attempt 2 used its own unique temporary name rather than deleting attempt 1's file. The
retained file holds the same research content; it is safe to delete once reviewed, and
§19 gives the command. The destination directory therefore currently holds **three**
files: the T6B base, the retained failure evidence, and the finalized T7 database.

---

## 5. Source tables and data dependencies

The three research builders read **every** input from the same database they write to, so
the derivative had to be made self-contained. T6B holds events and identity but no
market data, instruments or articles, so those were copied from the hash-verified
preserved run #19 snapshot, opened `mode=ro`:

| Table | Rows | Why it is required |
|---|---:|---|
`sectors` | 16 | company classification |
`exchanges` | 3 | **`instruments` declares a FOREIGN KEY to it** — omitting it would make `PRAGMA foreign_key_check` meaningless rather than clean |
`companies` | 389 | primary-participant → company |
`securities` | 389 | company → security |
`instruments` | 389 | security → instrument; supplies `entity.ticker`, `asset_class`, `exchange_id` |
`price_candle_cache` | **162,341** | the only price source; no network call is permitted |
`articles` | 12,534 | live article rows for news/sentiment features |
`article_entities` | 48,921 | article → company links; the archive key |

Plus the article archive at `<repo>/data/archives` — **35 of 35 files read, read-only**,
supplying **38,470** archived articles still linked to a company. All 35 per-file digests
were verified against T6A's record before and after.

**Coverage of the price cache against the recovered events:**

| | |
|---|---|
Daily candles | **72,896** rows, 2025-10-29 → **2026-10-31** |
Minute candles | 89,445 rows, 2026-07-06 → 2026-10-30 |
Recovered event information range | **2026-07-06T07:00:00Z → 2026-09-01T21:31:04Z** |
Verdict | daily coverage **fully spans** the event window and extends ~2 months past the last event, which is what the d20 outcome windows need |
Instruments needed | **299**; with daily candles **292**; **7 with none** |
Benchmark `benchmark-spy` | **present** |
Active article range | 2026-09-05 → 2026-11-04 (so **every** source article behind the 1,511 reports is archived, not live — hence the archive is essential) |

**No external market data was fetched.** No provider, broker, IBKR, Polygon, Yahoo or
HTTP call occurs anywhere in this stage; `build_event_studies.py` reads
`price_candle_cache` exclusively by design, and T7 added no new source.

Every input table is recorded in the new `t7_input_provenance` table with its source
artifact, source SHA-256, access mode, row count, column list, coverage and
classification.

---

## 6. Research observations

Built by **`scripts/build_research_observations.py`, unmodified**, in 5.0 s.

| | |
|---|---:|
Candidates (event studies) | 1,129 |
**Observations generated** | **1,129** |
Quality `high` | **1,095** |
Quality `invalid` (kept, marked) | **34** |
Explicitly excluded from the population | **0** |
Failed validation | **0** |
Duplicate observation identities | **0** |
Distinct `(event_id, instrument_id)` pairs | **1,129** = the row count |

| Requirement | Result |
|---|---|
Original canonical event ids preserved | **1,129 / 1,129**, and no research row references an unapproved id |
Original instrument ids and historical cutoff semantics preserved | cutoff is `event_studies.market_visibility_latest`, `cutoff_basis = "market_visibility_latest"` on every row |
Observation id formula `obs-sha1(event_id\|instrument_id)[:16]` | **1,129 / 1,129 match** |
**Compared against the historical reference in run #19** | **1,129 observation ids have a run #19 counterpart, and all 1,129 agree exactly on `(event_id, instrument_id)`** |
Observations we built that run #19 did not have | **0** |
Historical source observation modified | **no** — run #19 opened `mode=ro` |
Fabricated instruments, event times or cutoffs | **none**; 0 observations have a null cutoff |
Exclusions recorded with reasons | `insufficient_price_data` × 34 |

Tier split: **T1 1,025 observations** (995 high), **T2 104 observations** (100 high).

T6A's 1,303/1,303 and T6B's 1,129/1,129 identity verifications were used as independent
cross-checks only. **No historical feature or label value was copied** — every feature
and label here was recomputed from verified local inputs.

`event_time` is null on every observation, as in production: Phase 4 does not extract an
event time, so visibility resolves through `first_reported_at`. That is the existing
methodology, not a gap introduced here.

---

## 7. Event studies and coverage

Built by **`scripts/build_event_studies.py`, unmodified**, in 136.1 s.

| | |
|---|---:|
Events with a resolvable primary instrument | **1,129 / 1,129** |
**Studies generated** | **1,129** |
Usable (`high`) | **1,095 (97.0 %)** |
**Unusable** | **34 (3.0 %)** |
Returns / volume / volatility child rows | 12,622 / 1,080 / 1,095 |
Benchmark | `benchmark-spy`, `BenchmarkModel.MARKET_ADJUSTED` |
Windows | the project's `DEFAULT_WINDOWS` — 3 pre-event, 4 intraday, 5 trading-day |

Nothing was substituted: the benchmark, event date (`first_reported_at` via
`anchor_for_event`), window set, return calculation and session calendar are the
repository's own. The daily/minute session-timestamp separation the script's docstring
warns about is preserved because the script was run unmodified.

### 7.1 The 34 unusable studies, named

Every one is `insufficient_history` — the 20-day baseline cannot be formed:

| Instrument | Ticker | Exchange | Events | Daily bars | Any bars |
|---|---|---|---:|---:|---:|
`us_and_intl-para` | PARA | US_AND_INTL | 11 | 60 | 157 |
`us_and_intl-bmwyy` | BMWYY | US_AND_INTL | 7 | **0** | **0** |
`crypto-coin` | COIN | CRYPTO | 7 | **0** | **0** |
`crypto-matic` | MATIC | CRYPTO | 4 | **0** | **0** |
`bvb-sng` | SNG | BVB | 2 | **0** | **0** |
`bvb-tlv` | TLV | BVB | 1 | **0** | **0** |
`bvb-digi` | DIGI | BVB | 1 | **0** | **0** |
`bvb-brd` | BRD | BVB | 1 | **0** | **0** |

By exchange: **US_AND_INTL 1,069 studies (18 unusable), CRYPTO 55 (11), BVB 5 (5)** — the
cache simply has no history for the Bucharest listings, the two crypto pairs or the BMW
ADR, and `para` has too little.

Each is marked `unusable` with its exact missing input rather than being dropped, and
nothing was fetched to close the gap.

---

## 8. Features and coverage

Two sources write to `research_features`, as the existing design intends:

| Source | Rows | What it is |
|---|---:|---|
`phase6_event_study` | **10,029** | contemporaneous event/entity attributes and pre-event baselines, carried over by the observation builder |
`phase8_feature_engine` | **27,096** | computed here by `FeatureEngine` over `build_default_registry()` |
| **Total** | **37,125** | |

Phase-8: **24 features in the registry**, 2 deliberately skipped, **27,096 values
produced — 24,381 with a value, 2,715 null, 0 computation failures**, in 30.8 s.

| Feature | With a value / 1,129 | Coverage |
|---|---:|---|
`event.confidence` | 1,129 | **100.0 %** |
`event.count_30d` | 1,129 | **100.0 %** |
`event.count_7d` | 1,129 | **100.0 %** |
`event.days_since_last` | 1,129 | **100.0 %** |
`event.independent_source_count` | 1,129 | **100.0 %** |
`event.novelty_365d` | 1,129 | **100.0 %** |
`news.article_count_7d` | 1,129 | **100.0 %** |
`news.source_diversity_7d` | 1,129 | **100.0 %** |
`sentiment.mean_7d` | 1,129 | **100.0 %** |
`sentiment.dispersion_7d` | 1,118 | 99.0 % |
`market.drawdown_60d` | 1,096 | 97.1 % |
`market.return_1d` | 1,096 | 97.1 % |
`market.return_5d` | 1,096 | 97.1 % |
`volatility.realized_5d` | 1,096 | 97.1 % |
`market.return_20d` | 1,090 | 96.5 % |
`market.distance_from_ma20` | 1,090 | 96.5 % |
`liquidity.relative_volume_20d` | 1,090 | 96.5 % |
`liquidity.volume_zscore_20d` | 1,090 | 96.5 % |
`technical.rsi_14` | 1,090 | 96.5 % |
`volatility.realized_20d` | 1,090 | 96.5 % |
`market.return_60d` | 1,089 | 96.5 % |
`volatility.percentile_20d` | 1,089 | 96.5 % |
`peer.relative_return_5d` | **0** | **0.0 % — unavailable** |
`peer.dispersion_5d` | **0** | **0.0 % — unavailable** |

Phase-6 carry-over features: `event.event_type`, `event.category`,
`event.quality_confidence`, `entity.ticker`, `entity.asset_class`, `entity.exchange_id`,
`liquidity.baseline_mean_volume`, `liquidity.baseline_std_volume`,
`volatility.pre_volatility`.

**The five `event.*` features that were 0.00 % covered in the original diagnostic are at
100.0 % here.** The news and sentiment features are at 99–100 % **because the archive was
read**: every source article behind the 1,511 reports has been archived out of the live
table, so without the T5 archive path these would have been near-zero, exactly the
collapse the November audit measured.

**Both peer features are recorded as attempted-and-null, not omitted** — 2,258 rows
(1,129 × 2) with `value_json = 'null'`. `entity_relationships` exists in no verified
source, and substituting "everything in the sector" is forbidden by the feature library's
own guidance. An absent row and a null row mean different things, and the difference is
preserved.

**1,079 of 1,129 observations carry a value for all 22 non-peer features** — the
complete-case population a design matrix would retain.

### 8.1 The one deviation, stated plainly

`compute_features.main()` resolves the archive as `<dirname(--db)>/archives`. The
derivative lives outside the repository, and the brief forbids copying or moving the
original archive — so running the script as a CLI would have found no archive and
silently produced near-null news and sentiment features.

Instead, **the module's own functions were called directly** —
`load_archived_articles`, `load_candles`, `load_entity_events`, `load_entity_articles`,
`persist`, `build_default_registry`, `FeatureEngine`, `FeatureContext` — with
`ArticleArchive(<repo>/data/archives)` supplied explicitly. Every SQL query, every
calculation, every write and the cutoff filtering inside `FeatureContext` are the
project's own code, unchanged; the archive **directory** is the only substitution. No
repository file was modified.

---

## 9. Labels and coverage

Produced by the observation builder from the event-study output, using the existing
formula and `EventStudyEngine.window_bounds()` for every measurement time.

| | |
|---|---:|
**Label rows** | **20,714** |
Observations with ≥1 label | **1,080 / 1,129 (95.7 %)** |
Observations with **no** label | **49** |
Label versions | the builder's `v1`, recorded per row |

| Window | Labels | | Window | Labels |
|---|---:|---|---|---:|
`intraday_5m` | 4,320 | | `d1` | 2,158 |
`intraday_15m` | 2,160 | | `d3` | 2,150 |
`intraday_30m` | 2,160 | | `d5` | 2,118 |
`intraday_60m` | 2,160 | | `d10` | 1,946 |
| | | | `d20` | **1,542** |

Label measurement range: **2026-07-06T07:05:00Z → 2026-10-01T04:00:00Z** — the latest
measurement is a month past the last event cutoff (2026-09-01), which is why the daily
cache extending to 2026-10-31 matters and why `d20` has the thinnest coverage.

| Requirement | Result |
|---|---|
Existing label formula used | yes — `{window}.raw_return`, `.abnormal_return`, `.relative_volume`, `.volume_zscore`, `.volatility_change_pct` |
Horizon and information time recorded | `window_name` and `measured_at` on every row |
Event cutoff and point-in-time boundary respected | **every label `measured_at > information_cutoff`; anti-join returns 0** |
Established benchmark methodology | `benchmark-spy`, market-adjusted; **no benchmark substituted** |
Future data used before its availability timestamp | **none** |
Label inferred from event confidence or extraction score | **never** |
Unavailable returns or labels imputed | **never** — an unavailable outcome has no row |

### 9.1 The 49 observations with no label — both reasons, measured

- **34** are the `invalid` observations from §7.1. They have **zero** label rows, by
  design: no price history can produce no outcome.
- **15** are `high`-quality observations whose **post-event** windows had no usable
  prices. Measured precisely: all three **pre-event** windows (`pre_60m`, `pre_30m`,
  `pre_5m`) carry a filled return, and **all four intraday post-event windows are null**,
  with the five trading-day windows not produced at all. Pre-event windows end at the
  event, so `measured_at <= cutoff` and they are **correctly never labels** — they are
  information, not outcome. These 15 are a genuine outcome-coverage gap, not a dropped
  row, and they remain in the population marked `high` with their features intact.

This is a coverage gap reported as such. No horizon was weakened and no quality criterion
was relaxed to raise the count.

---

## 10. Point-in-time and look-ahead validation

Every check below is an explicit SQL anti-join against the finalized artifact, not a
reliance on `PRAGMA foreign_key_check`.

| Check | Result |
|---|---:|
Features dated **after** their observation's cutoff (non-contemporaneous) | **0** |
Labels measured **at or before** their cutoff | **0** |
Labels not strictly after their own cutoff (anti-join) | **0** |
Label names reachable as feature names | **0** |
`outcome` namespace used as a feature namespace | **0** |
Observations flagged `LEAKAGE_DETECTED` | **0** |
Features with no `as_of` and not contemporaneous | **0** |
Observations with a null `information_cutoff` | **0** |
Dangling `research_features.observation_id` | **0** |
Dangling `research_labels.observation_id` | **0** |
Dangling `event_studies.event_id` | **0** |
`event_study_returns` with no parent study | **0** |

Observation cutoff range **2026-07-06T07:00:00Z → 2026-09-01T21:31:04Z**; label
measurement range **2026-07-06T07:05:00Z → 2026-10-01T04:00:00Z**. Every label is
strictly later than its own observation's cutoff.

Leakage prevention is by **reuse, not reimplementation**: the cutoff comes from
`research_observations.information_cutoff`, itself Phase 6's `market_visibility_latest`,
and filtering happens inside `FeatureContext` through Phase 6's `PointInTimeView`. T7
added no second implementation of "what was knowable when".

The derivative does physically contain candles to 2026-10-31 and articles to 2026-11-04 —
later than every event. That is the same arrangement production has, and it is the
cutoff filter, not the absence of later rows, that enforces point-in-time. The checks
above are what verify it empirically.

### 10.1 The check that failed, and why it was wrong

Attempt 1 failed one check: *"outcome-shaped feature names"*, which flagged **2** names.
The two were `liquidity.relative_volume_20d` and `liquidity.volume_zscore_20d`, matched
by the substrings `relative_volume` and `volume_zscore`.

**They are not leaks.** Both are trailing-window features —
`volume[t] / mean(volume[t-20..t-1])` and `(volume[t] − mean(baseline)) / stdev(baseline)` —
and on all **1,129** rows each, `as_of == information_cutoff` exactly, with **0** rows
dated after the cutoff. There were **zero** exact name collisions with labels; the labels
are `{window}.relative_volume` and `{window}.volume_zscore`, different qualified names in
a different namespace.

The loose substring test was replaced with a stricter pair, not deleted: the set of
outcome-resembling names must **equal a declared two-name whitelist** (so a genuinely new
outcome-shaped feature would fail the build), and **no row of those features may carry an
`as_of` after its cutoff**. Both pass. A third check was added for the `outcome`
namespace. The first attempt's temporary file is retained as failure evidence (§4.1).

---

## 11. Provenance and payload limitations

T6B's field-level provenance is **carried over unmodified** — `recovery_candidate_provenance`
(1,129) and `recovery_record_provenance` (1,511) are byte-identical by content hash.
T7 adds its own records in three new tables, created only in the derivative:

| Table | Rows | Contents |
|---|---:|---|
`t7_input_provenance` | 9 | per input table: source artifact, source SHA-256, access mode, rows, columns, coverage, classification |
`t7_derivation_provenance` | 7 | per output table/scope: derived-from, method, method version, information-time basis, cutoff basis, availability, classification |
`t7_run` | 1 | run id, start/finish, status, commit, source T6B hash, manifest hash, counts |

Classifications used:

| Output | Classification |
|---|---|
T6B tables (events, canonical, identity, provenance) | **`directly_preserved`** |
`sectors`, `exchanges`, `companies`, `securities`, `instruments`, `articles`, `article_entities`, `price_candle_cache` | **`directly_preserved`** from the hash-verified run #19 snapshot |
`event_studies` + children | **`derived_from_market_data`** |
`research_observations` | **`rederived`** — a reframing of Phase 6 output |
`research_features` (`phase6_event_study`) | **`rederived`** |
`research_features` (`phase8_feature_engine`) | **`derived_from_market_data`** |
`research_labels` | **`derived_from_market_data`** |
`peer.*` | **`unavailable`** |

**Limitations carried forward and not upgraded:**

| Claim | Status |
|---|---|
corpus_v2 internal consistency | **PROVEN** |
corpus_v2 derived from the Sep-11 snapshot | **PROVEN** |
Sep-11 snapshot → production | **PARTIAL CORROBORATION** |
The exact production run that produced the Sep-11 file | **UNVERIFIABLE** |
Snapshot-derived identity fields and memberships | hash-verified |
Report processing fields (`confidence_score`, `confidence_json`, `detection_time`, `created_at`) | differ between the two snapshots — **not independently verified** |
Canonical payload fields (`quality_confidence`, `attributes_json`) | differ between the two snapshots — **not independently verified** |
corpus_v2 as donor for those fields | recorded, **not independently verified** |
Tier-2 canonical payloads | **re-derived** via the project's FusionEngine |
9 Tier-2 reports with no preserved snapshot copy | extraction alone |
Fusion grouping is order-sensitive | stated |
Historical feature and label values in corpus_v2 | **not hash-protected — and not used here at all** |

**One addition worth being explicit about.** The market prices in `price_candle_cache`
were fetched from a provider historically; they are preserved verbatim from a
hash-verified snapshot, but they cannot be independently re-verified from within this
project. Every study, label and price-derived feature therefore rests on
`directly_preserved` but **not independently re-verifiable** market data. That is
recorded in `t7_input_provenance`, and it is a stronger caveat than "derived from market
data" alone conveys.

Nothing re-derived or unverified is presented as an independently verified historical
value, and no missing datum was turned into a plausible number.

---

## 12. The 159 shared report ids

T6B established that 159 report ids belong to **two** recovered canonical event ids each —
recovered historical lineage, not duplication to clean up.

| | |
|---|---:|
Reports with two canonical owners, before T7 | **159** |
Reports with two canonical owners, in the finalized T7 database | **159** |
Membership edge set identical to T6B's 1,670 | **yes**, set equality both directions |
`canonical_event_reports` content hash | **unchanged** |
Canonical id set | **unchanged** |

No query in this stage forced one owner per report, deduplicated reports globally, merged
the shared relationships, or rewrote a membership. Both owners of a shared report receive
their **own** event study and their **own** observation, with distinct observation ids,
because the pipeline keys on `(event_id, instrument_id)` — and both events in such a pair
share the same instrument, so the distinctness comes from the canonical id.

Four regression tests cover this explicitly (§15): both owners get an observation, the
edge set is unchanged by a rebuild, the shared report still has two owners afterwards, and
`canonical_events` is not rewritten.

**The 48 preserved out-of-set `fusion_decisions` pointers are unchanged** (count and
content hash). They were not rewritten and no canonical event was manufactured to satisfy
them.

---

## 13. Missing data and unavailable calculations

| Gap | Count | How it is represented |
|---|---:|---|
Instruments with no cached candles | **7 of 299** | their studies are `unusable` / `insufficient_history` |
Instrument with too little history (`para`, 60 daily bars) | 1 | same |
Event studies unusable | **34** | `quality_level='unusable'`, issue recorded |
Observations invalid | **34** | kept, `insufficient_price_data` exclusion, **0 labels** |
Observations with no outcome despite high quality | **15** | post-event windows null; features intact (§9.1) |
Peer features | **2,258 rows** | `value_json='null'` — attempted and unavailable, **not omitted** |
Null phase-8 feature values | 2,715 | null, never imputed |
Return values invented where no price existed | **0** | verified by test |

Nothing was fetched, guessed, interpolated or carried over from an unverified historical
value to raise any of these counts. No data-quality gate was weakened.

---

## 14. Full reconciliation

Measured on the temporary database, re-measured on the reopened read-only temporary
database, and re-measured a third time on the finalized file. **All three agree.**

### 14.1 Against the approved baseline

| Measure | Expected | Actual | Verdict |
|---|---:|---:|---|
Eligible canonical events | 1,129 | **1,129** | **PASS** |
Tier-1 events | 1,025 | **1,025** | **PASS** |
Tier-2 events | 104 | **104** | **PASS** |
Membership edges | 1,670 | **1,670** | **PASS** |
Distinct report ids | 1,511 | **1,511** | **PASS** |
Observation identity reference checks | 1,129 | **1,129** | **PASS** |
T6B identity records retained | 1,129 | **1,129** | **PASS** |
Quarantine inherited from T6B | 0 | **0** | **PASS** |
Production writes | 0 | **0** | **PASS** |
T6B source modifications | 0 | **0** | **PASS** |

### 14.2 T6B immutability inside the derivative

| Check | Result |
|---|---|
T6B tables with unchanged row count **and** content hash | **25 of 25** |
All 1,670 approved membership edges intact | **yes** |
Canonical id set unchanged | **yes** |
159 shared report relationships intact | **yes** |
48 out-of-set fusion pointers unchanged | **yes** |
1,129 identity rows, `report_set`, active | **yes** |
Aliases / transitions | **0 / 0** |
`recovery_quarantine` | **0** |

### 14.3 Research output

| Output | Candidates | Generated | Excluded | Unavailable | Failed | Duplicates |
|---|---:|---:|---:|---:|---:|---:|
Event studies | 1,129 | **1,129** | 0 | 34 unusable | 0 | 0 |
Observations | 1,129 | **1,129** | 0 | 34 invalid | 0 | **0** |
Features (phase 8) | 1,129 × 24 | **27,096** | 2 peer features | 2,715 null | 0 | 0 |
Labels | 1,129 | **20,714** over 1,080 obs | 0 | 49 obs with none | 0 | 0 |

Time coverage: events 2026-07-06 → 2026-09-01; cutoffs identical; labels measured to
2026-10-01. Calculation versions: studies `phase6`, observations/labels `v1`, phase-8
features `phase8`, dataset version `v1`.

### 14.4 Integrity and structure

| Requirement | Result |
|---|---|
`PRAGMA integrity_check` | **ok** (three times) |
`PRAGMA foreign_key_check` | **0 rows** |
Duplicate primary keys | **none** |
Unexplained dangling research references | **none** (§10) |
Generated research rows missing provenance | **none** — every generated table has a derivation record |
Unapproved candidate or canonical id present | **0** |
Look-ahead violations | **0** |
Fabricated or silently imputed values | **0** |
Build checks | **60 run, 0 failed** |

---

## 15. Tests, commands, counts and durations

### 15.1 New focused tests

`tests/research/test_t7_research_rebuild.py` — **42 tests, new**. Purely synthetic
fixtures for the functional tests; the artifact checks are guarded by `skipUnless` so the
module passes on a machine that has neither recovery file. **No synthetic row was written
into any recovered artifact.**

```bash
PYTHONPATH=src python -m unittest tests.research.test_t7_research_rebuild -v
```

**Ran 42 tests in 11.476 s — OK.** On this machine the artifacts are present, so the
artifact classes ran rather than skipped.

| Brief's requirement | Covered by |
|---|---|
1. T6B source hash and size validation | `T6BArtifactIsUnchanged.test_sha256_matches_the_recorded_value`, `…test_size_matches…` |
2. T6B remains byte-identical | same, plus `SourceIsolation.test_building_a_derivative_leaves_the_source_byte_identical` |
3. T7 output is a distinct file | `T7ArtifactInvariants.test_t7_is_a_distinct_file_from_t6b` |
4. Creation refuses an existing destination | `…test_the_final_destination_exists_so_a_rebuild_would_be_refused` (the builder's refusal predicate), and the refusal itself ran in attempt 2 (§4.1) |
5. Original canonical ids unchanged | `…test_recovered_population_is_carried_over_intact`, `SharedReportOwnership.test_canonical_event_rows_are_not_rewritten` |
6. All 1,670 membership edges present | `…test_recovered_population_is_carried_over_intact`, `…test_membership_edges_are_unchanged_by_the_rebuild` |
7. The 159 shared relationships valid | `…test_the_159_shared_report_relationships_are_present` + 4 synthetic tests |
8. The 48 preserved pointers unchanged | `…test_the_48_out_of_set_fusion_pointers_are_unchanged` |
9. Observation ids match the formula | `ObservationIdentity` (3) + 2 artifact/synthetic tests |
10. No duplicate observation identities | `…test_observation_ids_are_unique`, `…test_one_observation_per_recovered_event_with_no_duplicates` |
11. Studies preserve methodology and windows | existing `tests/scripts/test_build_event_studies.py` (run unchanged, §15.2) + `MissingMarketDataIsReportedNotImputed` |
12. Features respect point-in-time | `PointInTimeDiscipline` (6), `…test_point_in_time_holds_on_the_real_artifact` |
13. Labels respect horizons and information times | `…test_every_label_is_measured_strictly_after_its_cutoff` (+ a non-vacuity test) |
14. Missing market data reported, not imputed | `MissingMarketDataIsReportedNotImputed` (3), `…test_unavailable_results_are_marked_not_filled_in`, `…test_peer_features_are_recorded_as_unavailable_not_omitted` |
15. Missing entity/event information not fabricated | `…test_no_return_value_is_invented`, `…test_observation_is_kept_marked_invalid_with_an_exclusion` |
16. No future outcome data used as a feature | `…test_no_label_name_is_reachable_as_a_feature`, `…test_outcome_namespace_is_never_a_feature_namespace`, `…test_labels_and_features_share_no_name` |
17. Repeated execution deterministic | `RebuildIsDeterministicAndIdempotent.test_a_second_rebuild_changes_no_identity_and_adds_no_row` (ids, counts and label content hash all stable) |
18. No source database or archive opened writable | `SourceIsolation` (3), `T6BArtifactIsUnchanged.test_no_sidecar_beside_it` |
19. No production workflow or pipeline run | asserted in the build (§18) and by `…test_no_production_research_table_leaked_in` |

### 15.2 Existing suites, run unchanged

```bash
PYTHONPATH=src python -m unittest tests.scripts.test_build_event_studies tests.scripts.test_build_research_observations tests.scripts.test_compute_features tests.scripts.test_compute_features_archive tests.research.test_research_dataset tests.research.test_research_integrity_25_9d tests.research.test_canonical_reference_integrity tests.research.test_protected_ledger
```

**Ran 202 tests in 62.766 s — OK.** No existing test was modified; no unrelated system
was refactored.

### 15.3 Full suite, as CI runs it

```bash
PYTHONPATH=src python -m unittest discover -s tests -t .
```

**Ran 5,888 tests in 824.992 s — OK (skipped=1)**, exit code 0, **0 failures, 0 errors**.

The arithmetic reconciles against the programme's own history: 5,650 before T2 → 5,701
(T2) → 5,743 (T3) → 5,805 (T4) → 5,846 (T5) → **5,888 (T7, +42)**. T6A and T6B added no
tests; T7's 42 are the only new ones, and nothing was removed.

### 15.4 Build durations

| Stage | Duration |
|---|---:|
Pre-flight, hashing and T6B fingerprinting | ~8 s |
Copy T6B + reference/market data | ~4 s |
`build_event_studies.py` | **136.1 s** |
`build_research_observations.py` | **5.0 s** |
Feature engine (1,129 observations × 24 features) | **30.8 s** |
Validation, provenance and finalization | ~10 s |
| **Total** | **184.5 s** |

---

## 16. Database integrity and referential checks

| | |
|---|---|
`PRAGMA integrity_check` | **ok** — on the build handle, on the reopened read-only temporary file, and on the finalized artifact |
`PRAGMA foreign_key_check` | **0 rows** (and `exchanges` was imported precisely so this is meaningful, §5) |
`-wal` / `-shm` sidecars anywhere | **0** — checked in the backup directory, `data/`, and the destination |
Explicit anti-joins | 12, all returning 0 (§10) |
Duplicate primary keys | none |
Tables | 44 |

---

## 17. T6B and every external source unchanged

| | Status |
|---|---|
T6B database byte-identical (`4d921ebb…`) | **yes** — verified before the copy, after the copy, after the input import, before the rename, and after finalization |
T6B size (7,503,872 B) | **unchanged** |
run #19 snapshot (`f514c2b0…`) | **byte-identical** |
T6A manifest (`819a78c0…`) | **byte-identical** |
35 archive files | **0 changed** |
Sidecars beside any source | **0** |
Preserved T1 snapshots and exports | **untouched** |
Any backup or archive deleted | **none** |

---

## 18. Production, models, signals, workflows and trading untouched

| | Status |
|---|---|
`data/marketlens.db` modified | **No** |
`db-latest` updated | **No** |
T7 database uploaded anywhere | **No** |
Application configuration repointed | **No** — T7 is referenced by nothing |
Production observations / studies / signals re-linked | **No** |
Production signals rebuilt; recommendations generated | **No** |
Models trained, promoted or evaluated; challengers run | **No** |
Paper or live trading; IBKR; any broker | **No** |
Any external market-data request (Polygon, Yahoo, other) | **No — zero network calls** |
Production pipeline run | **No** |
GitHub Actions dispatched, rerun or rescheduled | **No** |
T4 identity default changed | **No** — `report_set` |
New historical canonical identities created | **No** |
The 37 excluded candidates repaired | **No** |
Committed, pushed, reset, stashed, discarded | **No** |
T2–T5 uncommitted work preserved | **Yes** — HEAD still `f224abc`, branch `fix-historical-retention` |

The only writable database in the entire run was the temporary derivative.

---

## 19. Remaining technical and data limitations

1. **37 historical candidates remain unrecovered** and therefore absent from the research
   layer — 10 deferred, 20 incomplete membership, 4 no identity evidence, 3 unlocatable
   source. None was promoted.
2. **34 observations have no usable study** (8 instruments: 7 with no candles at all, 1
   with 60 daily bars). Closing this needs historical price history for BVB, two crypto
   pairs and a BMW ADR — a market-data acquisition decision, not a code gap.
3. **15 further observations have no outcome labels** because their post-event windows
   had no prices (§9.1).
4. **`d20` labels cover only 1,542 rows.** The daily cache ends 2026-10-31, so the
   longest horizon is the thinnest. A later horizon would need more history.
5. **Both peer features are unavailable** — `entity_relationships` exists in no verified
   source. The feature library's TODO (build peers from baseline return correlation)
   remains the stated path; no sector proxy was substituted.
6. **Market prices are preserved but not independently re-verifiable** (§11). Every
   study, label and price-derived feature inherits that caveat.
7. **Payload provenance caveats inherited from T6B stand unchanged** (§11): the two
   snapshots disagree on confidence and processing fields, Tier-2 canonical payloads are
   re-derived, 9 reports rest on extraction alone, and the Sep-11 → production link is
   partial corroboration only.
8. **Event clustering is by instrument.** `event_cluster_id = instrument_id` clusters
   same-company events but **not** same-day macro events across companies — the existing
   stated limitation, not introduced here. It matters for any later standard-error work.
9. **`event_time` is null everywhere**; visibility resolves through `first_reported_at`.
   Existing methodology.
10. **The derivative physically contains post-event candles and articles.** Point-in-time
    is enforced by cutoff filtering, verified empirically (§10), not by their absence.
11. **Attempt 1's temporary file is retained** in the destination directory (92,160,000 B,
    §4.1). It is safe to delete once reviewed:

```bash
rm "C:/Users/GeorgetaS/Documents/MarketLensRecovery/marketlens_research_v3_2026-11-09.building.db"
```

12. **The build script lives in the session scratchpad**, outside the repository, so it is
    not a maintained artifact. The new test module *is* in the repository and verifies the
    result independently.
13. **TD-21 unchanged** — the derivative is on the same physical volume as the originals
    and the T1 backups (~10.2 GB free), isolated by directory, not by device.
    **TD-22 unchanged** — nothing runs the integrity audit automatically.
    **TD-27 unchanged** — `PRAGMA foreign_keys` is still not enabled.

---

## 20. T7 acceptance criteria

| Criterion | Verdict | Evidence |
|---|---|---|
Approved documentation and code read before building | **PASS** | §5–§9 cite the actual builders, schemas and engines |
Existing methodology reused, nothing reinvented | **PASS** | two scripts run unmodified; features through the module's own functions (§8.1) |
T6B exists, hash and size verified | **PASS** | §3 |
T6B recovery run confirmed complete; counts confirmed | **PASS** | §3 |
Branch, HEAD and working tree recorded | **PASS** | §3 |
T6B never opened writable | **PASS** | §17 — byte-identical, 5 verifications |
Separate derivative built via a unique temporary file | **PASS** | §4.1 |
Refuse to overwrite an existing final or temporary file | **PASS** | §4.1 — exercised in attempt 2 |
Disk space verified | **PASS** | 10.26 GB against a 300 MB reserve |
Research population = the 1,129 approved events only | **PASS** | §14.1; 0 unapproved ids |
Excluded candidates and the 33 unreferenced ids absent | **PASS** | inherited from T6B, re-asserted |
No replacement event manufactured to reach a count | **PASS** | §14.3 |
`report_set` identity preserved; no new or rewritten ids | **PASS** | §14.2 |
Every output traceable to its original canonical event id | **PASS** | §6, §14.3 |
The 159 shared relationships preserved | **PASS** | §12 + 5 tests |
The 48 preserved pointers unchanged | **PASS** | §12 |
T6B provenance tables intact | **PASS** | §14.2 — content hashes unchanged |
Provenance classification preserved and extended | **PASS** | §11 — 3 new tables |
Observation id formula and historical agreement | **PASS** | §6 — 1,129/1,129 both ways |
Historical source observations unmodified | **PASS** | §17 |
Event studies use the existing engine and windows | **PASS** | §7 |
No substituted benchmark, date, window, return or price | **PASS** | §7, §9 |
No external market data fetched | **PASS** | §18 — zero network calls |
Features obey point-in-time | **PASS** | §10 — 0 violations across 12 anti-joins |
No outcome data reachable as a feature | **PASS** | §10 |
Labels respect horizon and information time | **PASS** | §9, §10 |
Missing inputs preserved as unavailable, gates not weakened | **PASS** | §13 |
Nothing imputed or fabricated | **PASS** | §13 + tests |
`PRAGMA integrity_check` = ok; referential checks by anti-join | **PASS** | §16 |
No duplicate primary keys or dangling research references | **PASS** | §14.4 |
Atomic finalization after all checks | **PASS** | §4.1 |
Final filename never identifies an incomplete build | **PASS** | §4.1 |
Failed build retained as evidence, not finalized | **PASS** | §4.1 — exactly what attempt 1 did |
Focused tests created and run; existing suites run | **PASS** | §15 — 42 new OK, 202 existing OK, full suite **5,888 OK** |
Synthetic data kept out of the artifact | **PASS** | §15.1 |
T6B and all external sources unchanged | **PASS** | §17 |
Production, models, signals, workflows, trading untouched | **PASS** | §18 |
Output disconnected from production | **PASS** | §18 |
Report and append-only register update complete | **PASS** | §21 |

**No criterion is FAIL. No criterion is BLOCKED.**

---

## 21. T8 has not started

**T8 — independent verification — has not started** and is not authorized by this
approval. Nothing in this stage certifies the result on T8's behalf: the 60 build checks
and 5,888 passing tests are T7's own validation, performed by the same process that
produced the artifact, which is precisely why an independent stage exists.

No recovered data was reconnected to production. The T7 database is referenced by no
application configuration and no scheduled workflow.

| Deliverable | Path |
|---|---|
Research database | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_research_v3_2026-11-09.db` |
T6B recovery base, unchanged | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_recovered_v3_2026-11-09.db` |
This report | `docs/TD20_T7_RESEARCH_REBUILD_2026_11_09.md` |
New tests | `tests/research/test_t7_research_rebuild.py` |
T6A manifest, preserved and unmodified | `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` |
Register | `docs/TECHNICAL_DEBT_REGISTER.md`, appended |

**Rollback is one step: delete the T7 database.** T6B and every source are byte-identical
without it.

---

*Prepared 2026-11-09. T7 of the TD-20 recovery programme, on branch
`fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, with
T2–T5 uncommitted and preserved. One new isolated research database was created; no
production database, preserved snapshot, archive, model, signal, workflow or trading
system was modified.*
