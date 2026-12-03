# QUANT & MODELS — TD-35 platform-availability audit — 2026-11-10

## 1. Executive conclusion

**The audit completed. Under strict platform-availability semantics, none of the 884 eligible
V4 observations could have been produced by the platform at its own cutoff.**

Every research observation's cutoff is the **public publication time** of its event's first
report (`market_visibility_time`, "publication time only"). It is never the time the platform
collected or processed that information.

1. **News and sentiment.** Only **13.1 %** of the article–observation relationships inside the
   eligible observations' 7-day feature windows were collected by the platform by the cutoff:
   2,892 of 22,131. For all 1,129 observations the figure is **21.8 %** (7,134 of 32,697).
   - **738 of 884** eligible observations (83.5 %) had **no** platform-collected article in
     their window at all.
   - Under strict semantics, `source_diversity_7d` and `sentiment.mean_7d` exist for only 146
     observations, and `sentiment.dispersion_7d` for 137.
   - The original value is reproduced from platform-collected inputs for **0** observations
     (article count), 2 (diversity), 8 (mean sentiment) and 3 (dispersion).
2. **Each observation's own event.** It was **never** available to the platform at its cutoff.
   - The event's source article was collected after the cutoff in **869** eligible
     observations. The median lag is **385 hours (16 days)**; only **10** were collected within
     one hour.
   - The other **15** have no locatable source article, so their collection time is unknown.
   - Every canonical event's earliest surviving processing record (extraction batch or fusion
     decision) **postdates its observation's cutoff**: 1,129 of 1,129.
3. **Platform start.**
   - The platform's earliest surviving collection is **2026-08-04T11:58Z**.
   - The repository's first commit is the same day, at 11:05Z.
   - The first event extraction and fusion ran as a single batch on **2026-08-28T11:33Z**.
   - **513 of 884** eligible observations have cutoffs from before the platform existed.
4. **Event features.**
   - `event.event_type` is platform-available for **0** observations.
   - Counting only canonical events the platform had processed by the cutoff,
     `event.count_7d` is 0 for 881 of 884 observations, and the original value is reproduced
     for **0**.
5. **Root cause of the missing ingestion time.** It is now traced in code:
   `src/events/extractor.py:338` reads `article.get("ingested_at")`, but the legacy `articles`
   rows carry `collected_at`. Every one of 1,511 reports therefore has `ingestion_time = NULL`.

**What this means.** The research dataset is a **retrospective reconstruction**: public
information, reassembled after the fact. The point-in-time guarantees established so far
(TD-29, TD-30, the V4 audit) hold **for public availability**. They do **not** establish that
the platform could have computed any observation in real time. Market-price features passing
TD-29 does not change that. The model results reported so far must be read as tests of public
information, not of a deployable platform signal.

---

## 2. Source integrity and scope

| | Before | After |
|---|---|---|
| Branch / HEAD | `fix-historical-retention` / `f224abc5689ae8b99680c19d16064ca80726d767` | unchanged; 0 stashes; 78 uncommitted paths before and after (only this report and the register append added) |
| **V4** `marketlens_research_pit_v4_2026-11-10.db` | `d5e485a62b4692edcfab2c66bcc0d66f1956de570020b6e9dc55206c8958f99a` | **identical** |
| T7 | `00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45` | identical |
| T6B | `4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6` | identical |
| T7 attempt-1 | `d237b2fab708b074b4e38c071b2a83b540873f1f9de5bffaad3669ba6b4f3203` | identical |
| Sep-11 local snapshot (read for processing history) | `0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a` | identical |
| corpus-v2 snapshot (read for processing history) | `95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228` | identical |
| run #19 snapshot (read for processing history) | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` | identical |
| Article archive `data/archives` (35 files) | digests = T6A manifest (verified in the V4 baseline run today) | read-only |

All databases were opened `mode=ro`, and no SQLite sidecars were created. No network access. No
protected-D20 data was read: the feature query selects only the seven news, sentiment and
event names, never `market.return_60d`, and V4 holds no d5/d20 labels. The ledger is untouched.

**Scope.**
- **Population.** The 884 observations eligible in the V4 corrected baseline, reproduced with
  `src.modeling.v4_baseline.load`. All 1,129 V4 observations are reported alongside for
  reference.
- **Article selection.** Identical to `src/modeling/v4_feature_audit.py`: live rows by any
  entity link, archived rows by company link, archive first-wins over name-sorted files.
- **Window.** `published_at ∈ [cutoff − 7 d, cutoff]`.
- **Reference values.** The original published-time feature values were used as stored. They
  were re-confirmed (1,129 / 1,129 for every feature) and left **unchanged**. Strict values
  existed only in memory.

## 3. What each timestamp means: established in code

| Stage | Field | Set by | Meaning | Verdict |
|---|---|---|---|---|
| Publication | `articles.published_at` | the source feed, parsed by the collector | when the outlet published | **public** availability only |
| Collection | `articles.collected_at` | `NewsArticle.collected_at = datetime.now(UTC)` at construction (`src/models.py:48`); `finnhub_news_collector.py:123`; `alpha_vantage_news_collector.py:135` | when **the platform** fetched the article | **platform** availability (collection) |
| Storage | `articles.stored_at` | `datetime.now(UTC)` at insert (`src/news_database.py:121`) | when the row entered the database the pipeline reads | platform availability (persistence). Data: always 0.2 s – 22 min after `collected_at`, never before (54,497 archive rows), so every classification below is identical under either field |
| Backfill path | — | `src/google_news_sources.py` (Google News `when:60d` search) | collects articles up to ~60 days old | explains collection ≫ publication |
| Archival | archive `collected_at`/`stored_at` | copied verbatim by `scripts/archive_old_articles.py` | unchanged from collection | preserved |
| Event extraction | `events.publication_time` | `article["published_at"]` (`src/events/extractor.py:303`) | public | public only |
| | `events.ingestion_time` | `article.get("ingested_at")` (`extractor.py:338`) | **always NULL**: legacy rows have no `ingested_at` | **defect**: platform time never propagated |
| | `events.detection_time` / `created_at` | `datetime.now(UTC)` at extraction (`extractor.py:302, 345`) | when extraction ran | **processing** time, but in V4 these are rebuild and recovery runs (2026-10-01, 2026-11-09), i.e. retrospective |
| Fusion | `canonical_events.first_reported_at` | min report `publication_time` (`src/fusion/engine.py:108, 197–198`) | public | public only |
| | `fusion_decisions.decided_at` | production fusion runs (copied from the run #19 export) | when fusion decided | **processing** time (production) |
| Observation | `research_observations.information_cutoff` | `market_visibility_latest` (`scripts/build_research_observations.py:144`) = publication time (`src/pointintime/view.py:329`, "publication time only") | when the **market** could know | **public** by design |

**Earliest defensible platform timestamps, per stage:**
- **Collection:** `collected_at`, with `stored_at` +seconds.
- **Extraction:** `events.created_at` in the 2026-09-11 snapshot. That is the only surviving
  extraction record that is not a rebuild.
- **Fusion:** `fusion_decisions.decided_at`.
- **Observation creation:** none. It is retrospective by construction (T7 / V4, November 2026).

## 4. Article-level availability

| Category (article–observation relationships, ±7 days of cutoff) | Eligible 884: n | % | Unique articles | All 1,129: n | % |
|---|---:|---:|---:|---:|---:|
| published ≤ cutoff **and collected ≤ cutoff** (platform-available) | 2,892 | 6.7 % | 2,062 | 7,134 | 11.5 % |
| published ≤ cutoff, **collected > cutoff** (public only) | 19,239 | 44.6 % | 12,879 | 25,563 | 41.3 % |
| published > cutoff (not yet public; correctly outside the feature window) | 21,046 | 48.7 % | 13,897 | 29,236 | 47.2 % |
| missing / invalid timestamp | 0 | 0 % | 0 | 0 | 0 % |
| **total inspected** | **43,177** | | | **61,933** | |

**Inside the feature window** (published ≤ cutoff), the platform had collected **2,892 of 22,131
(13.1 %)** for the eligible population, and 7,134 of 32,697 (21.8 %) for all 1,129. The V4
figure of 25,563 is reproduced exactly.

- **Observations affected.** Every one of the 884 has at least one late article in its window,
  and **738** have *only* late articles. For all 1,129: 1,129 and 877.
- **Lag** (`collected_at − published_at`) for late window articles, eligible population:

  | min | p10 | p50 | p90 | max |
  |---:|---:|---:|---:|---:|
  | 0.1 h | 95 h | **361 h** | 889 h | 1,153 h |

- **By week (eligible; platform-collected / late):**

  | Week | Collected / late |
  |---|---|
  | 07-06 | 0 / 605 |
  | 07-13 | 0 / 1,915 |
  | 07-20 | 0 / 2,776 |
  | 07-27 | 0 / 4,650 |
  | 08-03 | 868 / 3,625 |
  | 08-10 | 632 / 2,280 |
  | 08-17 | 797 / 3,344 |
  | 08-24 | 436 / 28 |
  | 08-31 | 159 / 16 |

  Before 2026-08-04 the platform held **nothing**.
- **By event type (eligible; collected / late):**

  | Type | Collected / late | Late share |
  |---|---|---:|
  | acquisition | 539 / 4,971 | 90 % |
  | earnings | 320 / 4,449 | 93 % |
  | litigation | 479 / 3,748 | 89 % |
  | partnership | 562 / 1,126 | 67 % |
  | product_launch | 227 / 1,012 | 82 % |
  | layoffs | 200 / 942 | 82 % |
  | guidance | 16 / 465 | 97 % |
  | dividend | 12 / 395 | 97 % |

- **By source (all 1,129).** General live feeds were mostly collected in time:

  | Source | Collected / late |
  |---|---|
  | Yahoo Finance | 825 / 163 |
  | CoinDesk | 662 / 52 |
  | CoinTelegraph | 518 / 51 |

  Per-company **Google News** backfill searches were mostly late, e.g. ASML 15 / 390,
  BlackRock 57 / 375, General Motors 86 / 247. The backfill path is the main source of the gap.

## 5. Feature- and observation-level impact (eligible 884)

| Feature | Existing coverage | Strict platform coverage | Original reproduced from cutoff-available inputs | Affected | Unknown | Reason |
|---|---:|---:|---:|---:|---:|---|
| news.article_count_7d | 884 | 884 *(a count; 738 would be **0**)* | **0** | 884 | 0 | the observation's own source article, and most others, were collected after the cutoff |
| news.source_diversity_7d | 884 | **146** | 2 | 882 | 0 | no platform article in the window → undefined (738) |
| sentiment.mean_7d | 884 | **146** | 8 | 876 | 0 | same |
| sentiment.dispersion_7d | 884 | **137** | 3 | 881 | 0 | needs ≥ 2 platform-collected scored articles |

All 1,129 observations: strict diversity and mean 252, dispersion 234; reproduced 3 / 12 / 15.
Every article in every window has valid `published_at` and `collected_at`, so nothing here is
"unknown". The gap is **confirmed**.

## 6. Canonical-event lineage and availability

**Trace** (source fields in parentheses):
1. **Article collection** (`collected_at`). Earliest anywhere: **2026-08-04T11:58:44Z** (archive,
   Sep-11 snapshot and corpus v2 all agree).
2. **Archival** (archive `collected_at` / `stored_at` unchanged; 54,497 records, 0 missing
   either field).
3. **Extraction** (`events.created_at`). Sep-11 snapshot: 846 events, all created
   **2026-08-28T11:33:37–38Z** in one batch, for publications 07-30 → 08-27. Corpus v2: 1,541
   created 2026-10-01. V4: 2026-10-01 → 11-09 (rebuild / T6B recovery).
4. **Population.** Same timestamps. `ingestion_time` is NULL for **1,511 / 1,511** V4 reports,
   and for every report in all three snapshots.
5. **Fusion** (`decided_at`). Sep-11: 2026-08-28T11:41Z. V4 / run #19: 2026-09-03 → 2026-10-31.
   `canonical_event_identity.first_seen_at` = T6B recovery, 2026-11-09.
6. **Observation and features.** Built retrospectively in T7 / V4. No real-time creation
   record exists.

| Canonical events (1,129) | Count |
|---|---:|
| with a defensible platform-**processing** timestamp (a Sep-11 extraction from the same source article, or a production fusion decision) | **1,129** |
| … of which that earliest processing is **at or before** the observation's cutoff | **0** |
| with only a public publication timestamp | 0 |
| with missing or ambiguous platform evidence | 0 for processing. For **collection**, 18 events (15 eligible) have no locatable source article, because the corpus-v2 links point to ids absent from both the archive and the live table |

Earliest processing across all events: 2026-08-28T11:33Z; latest 2026-10-31T10:54Z.

**Each observation's own event (eligible 884):**

| Source article collected | Event processed |
|---|---|
| ≤ cutoff: **0** | ≤ cutoff: **0** |
| > cutoff: 869 | > cutoff: **884** |
| unknown: 15 | |

Lag from cutoff to the collection of the own source article:

| min | p10 | p25 | p50 | p75 | p90 | max |
|---:|---:|---:|---:|---:|---:|---:|
| 0.1 h | 56 h | 135 h | **385 h** | 625 h | 913 h | 1,153 h |

Collected within 1 h: 10; within 24 h: 53; within 7 days: 271.

**Event features (eligible 884)**, with the strict basis being canonical events processed by
the cutoff:

| Feature | Existing | Strict value 0 / undefined | Original reproduced | Note |
|---|---:|---:|---:|---|
| event.count_7d | 884 | 0 for **881** | 0 | inference-only basis ("source article collected by cutoff"): 0 for 831, reproduced 0 |
| event.count_30d | 884 | 0 for **877** | 0 | inference basis: 0 for 765, reproduced 0 |
| event.event_type | 884 | **unavailable for 884** | 0 | the own event was not processed, and in 869 cases its article was not even collected |

**Did fusion or classification use reports collected after the cutoff? Yes, confirmed.**
- For 1,111 of 1,129 observations, the event's own report was built from an article collected
  after the cutoff. The remaining 18 are unknown.
- All fusion decisions postdate every cutoff.
- 228 events also absorbed reports **published** after the cutoff (TD-32).
- `event_type` itself equals the earliest report's type (1,210 / 1,210, V4 baseline), so the
  *classification rule* used only the first report. But that report reached the platform after
  the cutoff.

## 7. Confirmed facts versus unknowns

**Confirmed (source field plus code):**
- `collected_at` and `stored_at` are platform times.
- 13.1 % (eligible) and 21.8 % (all) of window relationships were platform-collected by the
  cutoff.
- No observation's own event was collected (869) or processed (884) by its cutoff.
- The earliest collection is 2026-08-04T11:58Z; the earliest extraction and fusion is
  2026-08-28.
- `ingestion_time` is NULL because of the field-name mismatch at `extractor.py:338`.

**Confirmed public availability only:** every news, sentiment and event value in V4, all
re-performed by `published_at` / `first_reported_at`.

**Retrospective reconstruction:** the canonical events (corpus-v2 rebuild of 2026-10-01; T6B
recovery of 2026-11-09), the observations and all features.

**Unknown, and cannot be established from existing artifacts:**
- The collection time of 18 source articles (15 eligible).
- Whether any collection or processing happened **before** the earliest surviving records and
  was later deleted.

  The repository's first commit (2026-08-04T11:05Z) bounds the platform's existence from
  below. The first automated pipeline commit is 2026-08-26. This makes earlier activity very
  unlikely, but it is an **inference, not proof**.
- Whether the 2026-08-28 extraction batch would have produced the same canonical events as V4.
  Sep-11 → production lineage is PARTIAL CORROBORATION (T6A).
- Whether the platform could have extracted an event *instantly* on collection. No pipeline
  latency is recorded. The "source collected by cutoff" figures are therefore an upper bound,
  not a demonstrated availability.

**Not affected by this audit:** the TD-29 candle features and the `pit-session-v1` labels.
Their prices are provider history with publication-safe availability; their *platform* fetch
times (`price_candle_cache.fetched_at`) were not in scope. An observation is **not**
platform-realistic merely because its price features pass TD-29.

## 8. Queries, fields and code used

The scripts were throwaway scratchpad code, not saved in the repository as the brief requires;
the logic is reproduced here.

```sql
-- population: src.modeling.v4_baseline.load(conn) on V4 (mode=ro) -> 884 eligible
-- linked live articles (any entity link)
SELECT i.instrument_id, a.article_id, a.published_at, a.collected_at, a.stored_at, a.source, a.sentiment
FROM articles a JOIN article_entities ae ON ae.article_id = a.article_id
JOIN companies co ON co.company_id = ae.entity_id JOIN securities s ON s.company_id = co.company_id
JOIN instruments i ON i.security_id = s.security_id;
-- linked archived articles (company link, not in the live table)
SELECT DISTINCT i.instrument_id, ae.article_id FROM article_entities ae
JOIN companies co ON co.company_id = ae.entity_id JOIN securities s ON s.company_id = co.company_id
JOIN instruments i ON i.security_id = s.security_id WHERE ae.entity_type = 'company';
-- then: data/archives/articles_*.jsonl.gz, name-sorted, first record per article_id wins;
--       fields published_at, collected_at, stored_at, source, sentiment.score
-- own-event source articles
SELECT o.observation_id, l.article_id FROM research_observations o
JOIN canonical_event_reports r ON r.canonical_event_id = o.event_id
JOIN article_event_links l ON l.event_id = r.report_id;
-- processing evidence
SELECT canonical_event_id, decided_at FROM fusion_decisions;                                -- V4
SELECT l.article_id, e.created_at FROM article_event_links l JOIN events e USING (event_id); -- Sep-11 snapshot
SELECT COUNT(*), SUM(ingestion_time IS NOT NULL), MIN(created_at), MAX(created_at) FROM events;  -- V4 + snapshots
-- event histories (as compute_features.load_entity_events)
SELECT i.instrument_id, ce.canonical_event_id, ce.first_reported_at, ce.event_type FROM canonical_events ce
JOIN canonical_event_participants cep ON cep.canonical_event_id = ce.canonical_event_id AND cep.role='primary'
JOIN companies co ON co.company_id = cep.entity_id JOIN securities s ON s.company_id = co.company_id
JOIN instruments i ON i.security_id = s.security_id;
-- stored feature values: only the seven audited names (never market.return_60d)
SELECT observation_id, qualified_name, value_json FROM research_features
WHERE qualified_name IN ('news.article_count_7d','news.source_diversity_7d','sentiment.mean_7d',
  'sentiment.dispersion_7d','event.count_7d','event.count_30d','event.event_type');
```

**Classification rules:**
- *Platform-collected:* `collected_at ≤ cutoff`. `stored_at` gives identical results.
- *Public only:* `published_at ≤ cutoff < collected_at`.
- *Strict feature value:* the library definition (count; distinct sources ÷ count; mean;
  sample stdev, all to 6 dp) over platform-collected window articles only.
- *Event processed by cutoff:* min(Sep-11 extraction `created_at` of an event from the same
  source article, V4 `decided_at`) ≤ cutoff.

Repository history: `git log --reverse` (first commit), `git log --grep "Actualizare automata"`
(first automated pipeline run).

## 9. V4 hash

Before: `d5e485a62b4692edcfab2c66bcc0d66f1956de570020b6e9dc55206c8958f99a`.
After: `d5e485a62b4692edcfab2c66bcc0d66f1956de570020b6e9dc55206c8958f99a`. **Identical.**

## 10. Files changed

**Created**
- `docs/QUANT_MODELS_TD35_PLATFORM_AVAILABILITY_AUDIT_2026_11_10.md` (this report)

**Modified**
- `docs/TECHNICAL_DEBT_REGISTER.md` (append-only TD-35 addendum, prefix hash proven)

**Nothing else changed:**
- No code changed or added to the repository.
- No database written; no schema change; no feature persisted.
- No model trained, no metric computed.
- No production workflow, broker, network or protected-D20 artifact touched.
- No rebrand.
- No branch, commit, push, reset, stash, discard or overwrite.
- All source data byte-identical (§2).
- No remediation, and TD-34 not repaired.
