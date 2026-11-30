# QUANONIC — TD-35 technical design: platform availability and the canonical-event timeline — 2026-11-10

**Status: DESIGN ONLY.** No code, schema, data, workflow or artifact was changed. Everything
below needs owner approval before implementation.

---

## 1. Executive design summary

The goal is that, for any historical decision time **T**, Quanonic can reconstruct exactly what
the platform **could use** at T, down to the version of each canonical event.

**Why today's system can't.** The pipeline records four clocks unevenly:
- **Public** time is recorded everywhere.
- **Collection** time is recorded for articles, and since TD-36 for new reports.
- **Processing** time is recorded, but overwritten on every run.
- **Usability** time is not recorded at all.

Every scheduled run (`.github/workflows/pipeline.yml`) recomputes everything from scratch:
- `populate_events.py --apply` re-extracts all articles;
- `fuse_events.py --apply` re-fuses all reports in a fresh `FusionEngine`;
- both write with `INSERT OR REPLACE`.

Each run therefore **erases** the previous processing times and the previous canonical state.
The existing `fusion_timeline` / `FusionEngine.state_as_of` mechanism is persisted with keys
that collapse and overwrite its entries, so it cannot answer "what did we believe at T".

**Recommendation: Option B′, incremental append-only history beside the existing tables.**
1. **Stop the erasure (no schema change).** Preserve first-seen processing times on re-runs, and
   remove the `stored_at` fallback in the canonical-article migration.
2. **Add a stage-run ledger, `pipeline_runs`.** Each stage records start, completion
   (commit), code commit and outcome. This is the evidence for the **processing** and
   **usability** clocks.
3. **Add append-only side tables.**
   - `report_availability`: when a report was first committed and by which run.
   - `canonical_event_versions`: an immutable content snapshot per canonical event, written only
     when its content hash changes, with `available_at` = completion of the fusion run that
     produced it.
4. **Reuse what already works.**
   - The TD-20 `canonical_event_transitions` / `canonical_event_aliases` for identity lineage.
   - The existing article clocks.
   - `InformationSnapshot`'s `as_of ≤ cutoff` validation.
   - `src/research/temporal.py`'s clock-agnostic joins.

   The current-state tables stay as they are, so no existing reader breaks.
5. **Formalize an availability contract.** Each object becomes available only at the
   **commit of the run that produced it**, and never before every input it depends on. Missing
   evidence is **unavailable**, never "available at publication".
6. **Experiments carry an explicit cutoff basis**, either `public` or `platform`. A label is
   valid only if validated against the same decision time.
7. **History is classified, not invented.** A future, separately approved V5 artifact may
   *replay* the platform timeline from surviving evidence. It would be labelled a **simulated
   replay**, never observed history.

---

## 2. Verified current-state architecture

Branch `fix-historical-retention`, HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, 0 stashes,
82 uncommitted paths. The TD-36 changes were verified present:
- `extractor.py:50, 53, 380`;
- `populate_events.py:279, 308, 437`;
- SHA-256 `bdb1d15f…`, `b379d576…`, `a0ffaf93…`, identical to the TD-36 delivery.

### 2.1 Pipeline (pipeline.yml, in order)

```
collect → [legacy articles; canonical news_articles via migration]
 → backfill_article_entities → populate_events (re-extract ALL) → fuse_events (re-fuse ALL, fresh engine)
 → cache_price_candles → build_event_studies → build_research_observations → compute_features
 → train_models → predict → generate_signals → measure_outcomes → …
```

### 2.2 Clocks that exist today

| Object | Field | Set by / when | Survives re-runs? | Historical trust |
|---|---|---|---|---|
| legacy `articles` | `published_at` | feed | yes | public only |
| | `collected_at` | `NewsArticle` construction, `datetime.now(UTC)` (`src/models.py:48`) | yes: `url UNIQUE` + `INSERT OR IGNORE` keeps the **first** collection | verified (54,497 archive rows, 0 missing) |
| | `stored_at` | insert, `datetime.now(UTC)` (`news_database.py:121`) | yes | verified; always 0.2 s – 22 min after `collected_at` |
| canonical `news_articles` | `ingested_at` | `migrate_news_to_canonical.py:169` = **`collected_at or stored_at`** | yes; `upsert` preserves the first value (`news_repository.py:147–148`) | mixed basis, unrecorded (see §3) |
| | `updated_at`, `version`, `processing_status` | upsert on a content change; status default `'ingested'` | — | `processing_status` is constant (1 distinct value) |
| `raw_articles` | `fetched_at` | provider fetch | — | **empty** in production (0 rows) |
| archive `*.jsonl.gz` | all legacy fields verbatim | `archive_old_articles.py` (append mode) | duplicates possible; readers use first-wins | verified |
| `events` (reports) | `publication_time` | article `published_at` | yes | public |
| | `ingestion_time` | TD-36: collection time, **new extractions only** | rewritten on re-run (`INSERT OR REPLACE`) | NULL for all historical rows |
| | `detection_time` = `created_at` | `datetime.now` per extraction (`extractor.py:302, 345`) | **NO: overwritten every run** | equals the last run's time, not first extraction |
| `canonical_events` | `first_reported_at`, `last_updated_at` | min / max report publication (`fusion/engine.py:108, 197`) | rewritten | public |
| `fusion_decisions` | `decided_at` | engine `now()`; `decision_id` derived from `report_id` | **NO: overwritten every run** | equals the last run's time |
| `fusion_timeline` | `occurred_at` | engine `now()` during the run | **NO**: key = hash(id\|type\|report_id) + `INSERT OR REPLACE`; `state_change` entries without a report collapse to one row | lossy (Sep-11 snapshot: 1,140 rows, run #19: 207, V4: 0) |
| `canonical_event_identity` | `first_seen_at`, `updated_at` | TD-20 T2/T4 | yes (side table) | recovery-time only in V4 |
| `canonical_event_transitions` / `aliases` | `recorded_at`, states, evidence | TD-20 T2 | append-only by design | sound; 0 rows in V4 |
| `research_observations` | `information_cutoff` | = `event_studies.market_visibility_latest` = **publication time** (`pointintime/view.py:329`) | rebuilt | public |
| `research_features` | `as_of` | = cutoff | rebuilt | public |

### 2.3 Two more facts that shape the design

- **Fusion order.** `fuse_events.load_reports` orders by `publication_time DESC`
  (`fuse_events.py:141`), so the engine processes **newest first**. A canonical event's internal
  history is therefore not its arrival history even within a single run.
- **Identity drift.** Under the default `report_set` identity scheme, a canonical id is a hash of
  its report set. **Any new report changes the id**. TD-20 T4's `fingerprint` scheme fixes this
  but awaits an owner decision.

---

## 3. Article temporal-provenance contract

| Field | Semantics | Owner (sets it) | Immutable | NULL allowed | TZ / precision | Historical trust | Invalid / missing |
|---|---|---|---|---|---|---|---|
| `published_at` | outlet's publication time | collector (parsed from the feed) | yes | yes, if the feed lacks it | aware UTC ISO-8601; seconds or better | trusted as **public** time only | NULL; never substituted |
| `collected_at` (legacy) / `ingested_at` (canonical) | **platform collection**: when Quanonic first held the item | collector at fetch (`NewsArticle`); the migration copies it | **yes**: first value wins (url-unique ignore; upsert preserve) | yes, meaning unknown | aware UTC, µs | verified where present | NULL means unknown; **never** filled from `stored_at` or `published_at` |
| `stored_at` | first **persistence** of the row (insert time) | `NewsDatabase._article_to_row` | yes | no (NOT NULL in legacy) | aware UTC, µs | verified | a NULL would be a defect; flag it |
| `raw_articles.fetched_at` | raw payload fetch | provider connector | yes | no | aware UTC | not used in production (0 rows) | — |
| **proposed `pipeline_runs.completed_at`** of the collection run | **platform usability** of the article: the run's commit | run ledger | yes | no for new runs | aware UTC, µs | none historically | absent run evidence means usability is *bounded by `stored_at`*, see §5 |

**Why no new article column is required.** `stored_at` plus the collection run's commit already
give usability evidence, and `collected_at` / `ingested_at` already give collection. The minimal
article-side changes are:

1. **The canonical migration must not blend clocks.** Today it sets
   `ingested_at = collected_at or stored_at`. Change it to `collected_at` only, so a missing value
   stays NULL. The migration may separately carry `stored_at` into a canonical `stored_at` /
   usability field, but never into `ingested_at`.

   This needs a canonical column, `news_articles.stored_at`, which is **optional**: owner
   decision D7. Without it, usability for canonical-only rows comes from the run ledger.
2. **Collectors must set `collected_at` once, at fetch**, and the field must stay out of every
   update path. That already holds; the implementation adds a test.
3. **Ingestion retries** re-fetch the same URL. The legacy `INSERT OR IGNORE` keeps the first
   collection, and canonical `upsert` keeps the first `ingested_at`. That is correct and is
   asserted by test.
4. **Duplicates and syndication.** Each URL is its own article with its own clocks.
   `duplicate_group_id` never changes a clock, and the *availability* of a duplicate group is the
   earliest available member, computed and not stored.
5. **Archive.** It must keep every clock verbatim (it does), the first-wins rule on duplicate
   lines stays, and archived and live copies are reconciled by `article_id` with the live row
   authoritative (already the T5 rule). Archive selection by `published_at` age is unaffected.
6. **Processing timestamps per article** (e.g. "entities linked", "sentiment scored") are
   **not** added as columns. They are evidenced by the stage run that processed the article
   (`pipeline_runs`), because the pipeline processes in batches.

---

## 4. Canonical-event temporal-history design

### 4.1 Evaluation of the existing mechanisms

| Mechanism | Can it give the state at T? | Verdict |
|---|---|---|
| `canonical_events` / `_participants` / `_reports` | no: current state only, rewritten every run | keep as the **current-state cache** |
| `fusion_decisions` | no: one row per report, overwritten each run | keep as current; first-decision time moves to `report_availability` / versions |
| `fusion_timeline` + `state_as_of` | **not safely**: in-run clock only, key collapse, `INSERT OR REPLACE` overwrite, partial state (membership, corroboration, lifecycle; no type, participants, attributes or confidence), and newest-first processing order | **do not extend**. Freeze it as a diagnostic, or stop writing it (D5) |
| `fusion_contradictions`, `event_corrections` | `detected_at` exists but is overwritten / 0 rows | contradictions and corrections are captured **inside** versions |
| TD-20 `canonical_event_identity` / `_transitions` / `_aliases` | identity lineage only, but sound: append-only, reasons required, reversible, merge/split/rename typed | **reuse unchanged** for every identity change |

Repairing `fusion_timeline` would mean changing its key semantics, adding run linkage, extending
it to full state and adding validity intervals. That is a new history mechanism with the old
table's name, and old rows that mean something else. A new, narrowly scoped append-only table is
safer and does not duplicate anything that works today.

### 4.2 Proposed structures (additive; side tables, because `INSERT OR REPLACE` resets columns — a lesson from TD-20)

```
pipeline_runs                         -- one row per stage execution
  run_id TEXT PK                      -- deterministic: stage|started_at|code_commit
  stage TEXT                          -- collect|entities|extract|fuse|studies|observations|features|train|predict
  started_at TEXT NOT NULL            -- aware UTC
  completed_at TEXT                   -- set at COMMIT; NULL = not completed => outputs unavailable
  status TEXT                         -- running|completed|failed
  code_commit TEXT, input_digest TEXT, output_digest TEXT, parent_run_id TEXT, note TEXT

report_availability                   -- first commit of each report id (never rewritten)
  report_id TEXT PK
  first_run_id TEXT NOT NULL REFERENCES pipeline_runs
  first_available_at TEXT NOT NULL    -- = pipeline_runs.completed_at of first_run_id
  source_article_id TEXT, source_collected_at TEXT, content_hash TEXT
  -- later re-extractions with a different content_hash append to report_versions (optional, D6)

canonical_event_versions              -- immutable snapshots, append-only
  canonical_event_id TEXT NOT NULL
  version_no INTEGER NOT NULL         -- 1,2,3… per canonical_event_id
  run_id TEXT NOT NULL REFERENCES pipeline_runs
  available_at TEXT NOT NULL          -- = completed_at of run_id
  content_hash TEXT NOT NULL          -- sha256 of the canonical state JSON below
  state_json TEXT NOT NULL            -- type, category, subtype, attributes, event_time,
                                      -- participants[+resolution conf], report_ids[sorted],
                                      -- first_reported_at, lifecycle, corroboration,
                                      -- independent_source_count, quality_confidence,
                                      -- contradictions[], corrections[], fusion decisions summary
  supersedes_version_no INTEGER
  PRIMARY KEY (canonical_event_id, version_no)
  UNIQUE (canonical_event_id, content_hash, run_id)
```

**Writing rules:**
- `fuse_events` computes each canonical event's `content_hash` after fusing.
- A new version is appended **only if** the hash differs from that event's latest version.
- Its `available_at` is filled at commit.
- Old versions are never updated or deleted, apart from an explicit, owner-approved retention
  policy that records a transition.

**Identity changes.** Whenever a run produces a different canonical id for what lineage shows is
the same occurrence, `fuse_events` writes a `canonical_event_transitions` row
(`rename` / `merge` / `split` / `supersession`) and the matching `canonical_event_aliases` edges.
- "The same occurrence" means overlapping report sets, or an identical fingerprint under T4.
- This is exactly what T2 built, and nothing duplicates it.
- Under `report_set` ids, every membership growth is a `rename`. The cost is noted in D3.

### 4.3 How each change is captured

| Change | Captured as |
|---|---|
| initial extraction | `report_availability` row (first run) |
| report attached | a new `canonical_event_versions` row (`report_ids` grows) |
| fusion decision | the version's state, plus `fusion_decisions` as the current cache |
| classification change | a new version (`event_type` / category / subtype in `state_json`) |
| participant / entity-resolution change | a new version (participants in `state_json`) |
| confidence / corroboration update | a new version |
| correction / contradiction | a new version with entries in `state_json.corrections` / `.contradictions` |
| identity change | transition + aliases (T2) |
| retention / archival | reports and versions are **never** deleted by retention. Retention may delete current-state rows only on positive evidence (TD-20 policy). Archived source articles keep `report_availability.source_*` |

### 4.4 Point-in-time query

```
event_state_at(id, T):
  ids   = alias_closure_backward(id, as_of=T)   -- only transitions with recorded_at <= T and state='applied' at T
  v     = latest version over ids with available_at <= T   (ties: highest version_no)
  return v.state_json  or  UNAVAILABLE
```

**Guarantees:**
- A report attached later appears only in a version whose `available_at` is later.
- A later fusion decision only creates a later version.
- Earlier versions are immutable.
- Ordering is by `(available_at, run_id, version_no)`, so it is total and reproducible.

---

## 5. Availability contract

`avail(x)` is the earliest instant at which downstream consumers could have used `x`. **Missing
evidence makes `avail(x)` undefined, and `x` is then unavailable at every T.**

| Object | Rule | Evidence required |
|---|---|---|
| article | `avail = completed_at(collection run)`. For historical rows with no run record: **upper-bound-unknown** — see below | `stored_at` known, and either a run record or the bounded-historical rule |
| article collected, not yet processed | *usable as an article* for article-level features at `avail(article)`; **not** usable as an event | — |
| article processed, not persisted | **unavailable**: nothing exists until the commit | — |
| report (extracted event) | `avail = report_availability.first_available_at` = the extraction run's commit, and must be ≥ `avail(source article)`, else inconsistent | run record |
| report extracted, not fused | usable as a report, **not** as a canonical event | — |
| canonical-event version | `avail = completed_at(fusion run)` ≥ max `avail(member reports)` | run record |
| fused, not yet published to research | a version is "published" when its run completes. Research stages consume only versions with `available_at ≤ T_decision` | — |
| event updated by later reports | a new version with a later `available_at`; earlier versions unaffected | — |
| **feature f from inputs I₁…Iₙ** | `avail(f) = max(avail(I₁)…avail(Iₙ)) + L_f`, where `L_f` is the feature's declared **computation latency** (D2). A live system additionally requires `completed_at(feature run) ≤ T_decision`. A retrospective computation time **never** counts as availability | all inputs available; `L_f` declared |

**Fail-closed rules:**
1. A NULL, unparsable or naive clock means unavailable.
2. **Inconsistency means excluded from platform experiments and flagged.** That covers
   `collected_at < published_at − ε`, `avail(report) < avail(source article)`, and a version
   whose `available_at` is earlier than one of its reports.
   - ε is a declared clock-skew tolerance (D2).
   - The flag is reported, never repaired by guessing.
3. **Ambiguous evidence** (e.g. two runs claim the first commit) resolves to the **later**
   candidate.
4. **Publication time is never a fallback** for any platform clock.
5. **The historical-rows rule.** For rows that predate `pipeline_runs`, `stored_at` proves
   persistence *started*, but not the commit. A historical replay may use `stored_at + Δ`, where
   Δ is a declared, conservative commit bound (D4).
   - The value is labelled `reconstructed_bounded`, never `verified`.
   - If the owner declines a Δ, those rows are unavailable for platform experiments.

---

## 6. Point-in-time observation and model contract

Each observation carries, without overloading `information_cutoff`:

| Field | Meaning |
|---|---|
| `information_cutoff` (existing) + `cutoff_basis='public'` | public-information research cutoff, as today (`market_visibility_latest`) |
| **`decision_time`** + `decision_basis ∈ {public, platform}` | when the model is deemed to act. For platform experiments, the earliest T at which `event_state_at(event, T)` exists (event-triggered), or a scheduled clock (D1) |
| per-feature `as_of` | its own `avail(f)`; must be ≤ `decision_time` (`InformationSnapshot.validate` already enforces `as_of ≤ cutoff`; the platform basis passes `decision_time` as the cutoff) |
| `outcome_interval_start`, `outcome_interval_end`, `outcome_available_at` | the label window and when the outcome itself became knowable |

**The model contract:**
- Training and evaluation select features **by the experiment's basis**.
- A platform experiment may read only `as_of ≤ decision_time` computed with platform clocks.
- `result_digest` includes the basis, so public and platform results can never be confused or
  pooled.

**What happens to `pit-session-v1`.** Today the label anchors on the **public** cutoff C: base is
the last close published before C, R0 is the first session not yet closed at C, and R1 is the
outcome. Moving the decision to platform time T_d breaks that anchoring. T_d is a median
**385 h** after C for eligible V4 rows (TD-35).
- **The window would describe the past.** The C-anchored window would end long before T_d in most
  cases, so "predicting" it at T_d is predicting a return that is already known. That is a
  look-ahead artefact that would look like skill.
- **The fix is to re-resolve the label at T_d.** Any platform experiment must apply the same
  semantics at T_d: base close published ≤ T_d, R0 opens after T_d. It must be validated with the
  same independent checks, and versioned as a *distinct* label (e.g.
  `pit-session-v1@platform`), not rewritten in place.
- **The population changes.** Most event reactions are over by T_d, so a T_d-anchored label
  measures post-collection drift, a different economic question. The owner must accept that
  framing before any such experiment. **No label is defined or changed here.**

**A required gate.** An experiment refuses to run unless, for every row,
`label.base_available_at ≤ decision_time < label.R0.opens_at` and
`label.cutoff_basis == decision_basis`.

---

## 7. Historical recovery strategy

| Class | What | Counts / evidence |
|---|---|---|
| **Verified platform timestamps** | article `collected_at` / `stored_at` (live and archive); Sep-11 snapshot `events.created_at` (the 2026-08-28T11:33Z extraction batch); production `fusion_decisions.decided_at` (proves processing **by** that time, not first processing) | 54,497 archive + 12,534 live articles; 846 Sep-11 reports; 1,511 V4 decisions (2026-09-03 → 10-31) |
| **Reconstructable with traceable evidence** | `events.ingestion_time` for historical reports (source article via `article_event_links` → its `collected_at`); first processing of a canonical event (min of matching Sep-11 extraction and `decided_at`); run #19 `news_articles.ingested_at` (63,165 rows; **basis unrecorded**: `collected_at` or `stored_at` fallback, so it's usable only where the legacy `collected_at` corroborates it) | 1,111 / 1,129 observations' source articles located |
| **Public only** | `published_at`, `publication_time`, `first_reported_at`, `information_cutoff`, all V4 features and labels | everything in T7 / V4 |
| **Unknown / irrecoverable** | 18 source articles (15 eligible) with no locatable record; any activity before 2026-08-04T11:58Z (none is plausible: first commit 11:05Z); extraction between 08-04 and 08-28 (no record); **the true historical content of canonical events** (fresh re-fusion every run, newest-first, lossy timeline); commit times of historical runs | — |

**Strategy:**
- **Nothing is invented.** T6B, T7, V4, run #19 and the preserved snapshots stay immutable.
- **A future isolated artifact, `marketlens_research_platform_replay_v5_<date>.db`**, is built by
  a separately approved task.
  - It replays extraction and fusion **in platform-availability order** (collection time, then
    the documented Δ), not in publication order. It produces `report_availability` and
    `canonical_event_versions` as a **`simulated_replay`**.
  - Every value carries one of the four provenance classes above.
  - Rows needing an unknown clock are excluded with a reason.
  - Its decision times start no earlier than 2026-08-04 for articles and 2026-08-28 for events,
    unless the owner accepts replayed extraction as a stand-in for the missing batch history (D4).
- **Observed history begins at Phase 2 deployment.** From then on, `pipeline_runs` and versions
  record real history, with no replay needed.

---

## 8. Architecture options and recommendation

| Criterion | **A. Minimal extension** (repair `fusion_timeline`, preserve first-seen times, add run ids as columns, extend `state_as_of`) | **B. Explicit append-only temporal history** (full event-sourced log for every object, with replay as the read model) | **B′. Recommended: incremental append-only side tables** (`pipeline_runs`, `report_availability`, `canonical_event_versions`, plus T2 lineage; current tables unchanged) |
|---|---|---|---|
| Correctness | weak: column semantics change in place; `INSERT OR REPLACE` resets columns; the timeline stays partial | strong | strong for the stated queries |
| Historical reproducibility | only from deployment, with a fragile derivation | full | full from deployment; replay labelled |
| Migration risk | **high**: redefines an existing table's meaning; old rows ambiguous | high: rewrites every writer and reader | **low**: additive, side tables, no reader changes |
| Storage | small | large (every field change) | small. Versions only on a hash change: ~1–3 versions × ~2 KB × events per run (MBs per year at current scale) |
| Query complexity | medium (fold over timeline entries) | high (replay) | **low**: one indexed "latest version ≤ T" plus alias closure |
| Pipeline compatibility | medium | low | **high**: existing stages keep their current-state outputs |
| Ability to explain a historical decision | partial | full | full. A decision references `(run_id, canonical_event_id, version_no)` and every feature's `as_of` |

B′ gives B's guarantees exactly where they're needed: articles already carry immutable clocks,
and reports and canonical events gain immutable first-availability and versions. It costs a
fraction of B and reuses T2's identity lineage. A is rejected because it would redefine
`fusion_timeline` in place.

### Component interaction

```
           ┌──────────── pipeline_runs (start, COMMIT=completed_at, code, digests) ────────────┐
collect ──▶ articles / news_articles (published, collected/ingested, stored; first-wins)       │
   │                                                                                           │
extract ──▶ events (current) ──▶ report_availability (first commit, source collected_at)      │
   │                                                                                           │
fuse ─────▶ canonical_events (current cache) ──▶ canonical_event_versions (append on Δhash) ◀──┘
   │                         └──▶ canonical_event_transitions / aliases (T2, identity changes)
research ─▶ observations(decision_time, basis) ─▶ features(as_of = max inputs + L_f) ─▶ labels(validated @ basis)
read API ─▶ event_state_at(id,T) · article_available_at(id) · feature_available_at(f)
```

---

## 9. Migration and implementation sequence (each step needs separate approval)

| Phase | Work | Schema | Risk |
|---|---|---|---|
| 0 | Owner decisions D1–D9 (§12) | — | — |
| 1 | **Stop clock erasure.** `populate_events` keeps the existing `created_at` / `detection_time` for an unchanged report id; `fuse_events` keeps the first `decided_at` per report; the canonical migration gets no `stored_at` fallback. Tests first | none | low, behaviour-only. Re-runs change fewer bytes |
| 2 | `pipeline_runs` ledger; each stage opens and closes a run in the same transaction as its writes | additive table | low |
| 3 | `report_availability` written by `populate_events` (first commit only) | additive | low |
| 4 | `canonical_event_versions` written by `fuse_events` (append on a hash change) + T2 transitions/aliases on identity changes | additive | medium: identity-change detection under `report_set` |
| 5 | Read API (`event_state_at`, `article_available_at`, `feature_available_at`) and `InformationSnapshot` `decision_basis`; observation fields as side table | additive | low |
| 6 | Experiment gate (basis in digest; label-at-decision validation) | none | low |
| 7 | *(Separate task)* V5 platform-replay research artifact | new isolated DB | medium |
| 8 | *(Separate task)* `fusion_timeline` freeze or stop-write (D5) | none | low |

Production adopts each phase only after its tests pass in isolated SQLite fixtures, as TD-36
did. Nothing is backfilled into production history. History starts at deployment, and the past
is served by the replay artifact.

---

## 10. Acceptance criteria and test strategy

All tests use disposable SQLite fixtures and the real CLIs, asserting the persisted values.

1. An article published before T but collected after T is **excluded** at T.
2. An article collected before T whose processing run completes after T is excluded **as an
   event input** at T.
3. A feature's `as_of` is never earlier than its latest required input (+ `L_f`). Planting an
   input with a later `avail` moves `as_of` accordingly.
4. A report attached at run k does not appear in `event_state_at(id, T)` for T before run k's
   commit.
5. A later fusion decision (a re-classification) creates version n+1; version n is byte-identical
   before and after.
6. A missing `collected_at` stays NULL through collection, migration, archive, extraction and
   replay. No code path fills it from `stored_at` or `published_at` (asserted on the migration
   specifically).
7. A canonical id change under `report_set` produces a `rename` transition plus an alias.
   `event_state_at(old_id, T)` and `(new_id, T)` resolve correctly either side of the change.
8. A historical query run twice returns byte-identical state, and equals the version captured at
   that run.
9. Public and platform experiments on the same data produce different digests, and mixing bases
   is refused.
10. Changing `decision_basis` without a label validated at that basis is refused. With
    `base_available_at > decision_time`, the experiment is refused.

**Additional tests:**
11. Re-running `populate_events` / `fuse_events` unchanged writes no new versions and preserves
    every first-seen time.
12. `INSERT OR REPLACE` of a current-state row never alters a side table.
13. Ingestion retry of the same URL keeps the first `collected_at`.
14. Archive and live copies of one article reconcile, with the live copy authoritative and the
    clocks preserved.
15. Inconsistent clocks (`collected_at < published_at − ε`; a report earlier than its article)
    are flagged and excluded from platform experiments.
16. A run without `completed_at` (crash) exposes none of its outputs.
17. Version ordering is total under equal `available_at` (`run_id`, `version_no`).
18. Retention never deletes versions or `report_availability`.
19. The protected D20 window and ledger are untouched by every new writer. Static check: no new
    writer reads `market.return_60d` or d5/d20 labels.
20. Merge and split transitions resolve through aliases with no cycles (the existing T2 checks
    are reused).

---

## 11. Risks and trade-offs

- **`report_set` identity churn.** Without T4's `fingerprint` scheme, every new report renames the
  canonical id. B′ handles it through T2 aliases, but alias chains grow. Adopting T4 (an existing
  pending decision) would cut this sharply.
- **Re-fusion from scratch** can re-shape a whole cluster in one run. Versions capture the result
  faithfully, but explaining *why* needs `fusion_decisions` per version. That is included in
  `state_json` as a summary.
- **Computation-latency budget `L_f`** is a modelling assumption for retrospective research.
  Choose it too small and research overstates realizability.
- **Historical Δ (commit bound)** is an assumption by definition. It's labelled
  `reconstructed_bounded` and may be refused (D4).
- **Platform experiments shrink the sample drastically.** TD-35: 0 / 884 V4 observations are
  platform-realizable at their public cutoff. Event-triggered decision times after 2026-08-28
  are rare in the current corpus.
- **Storage** is small at current scale. It grows with reprocessing churn, not with time alone.

## 12. Unresolved owner decisions

| ID | Decision |
|---|---|
| D1 | Decision clock for platform experiments: event-triggered (first version available) or scheduled (e.g. each pipeline completion)? |
| D2 | Per-feature computation latency `L_f`, and clock-skew tolerance ε |
| D3 | Adopt the T4 `fingerprint` identity scheme before Phase 4, or live with `report_set` renames? |
| D4 | Historical commit bound Δ for `reconstructed_bounded` rows, or treat them as unavailable? Accept replayed extraction for 08-04 → 08-28? |
| D5 | `fusion_timeline`: freeze, stop writing, or keep as diagnostic? |
| D6 | Version reports too (`report_versions`) when extraction code changes, or only record first availability? |
| D7 | Add `news_articles.stored_at` (carry the persistence clock into canonical), or rely on the run ledger? |
| D8 | Approve the Phase 1 behaviour changes to production writers (first-seen preservation) |
| D9 | Approve a future V5 platform-replay artifact and its "simulated replay" framing |

**Proposed workstream identifiers.** These are for owner approval, **not** registered as
confirmed debt:
- **TD-37:** platform-availability ledger and contract (Phases 1–3, 5).
- **TD-38:** canonical-event versioning with T2 lineage (Phase 4, 8).
- **TD-39:** platform-replay research artifact and label-at-decision validation (Phases 6–7).

**Confirmed findings from this inspection** (recorded under the TD-35 addendum, no new ids):
- re-runs overwrite `events.detection_time` / `created_at` and `fusion_decisions.decided_at`;
- the `fusion_timeline` persistence is lossy;
- fusion processes newest-first;
- the canonical migration blends `stored_at` into `ingested_at`.

---

## 13. Files

**Inspected (read-only):**

| Area | Files |
|---|---|
| Reports | `docs/QUANT_MODELS_TD35_PLATFORM_AVAILABILITY_AUDIT_2026_11_10.md`, `docs/QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md`, `docs/QUANT_MODELS_TD29_TD30_REMEDIATION_2026_11_10.md`, `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md`, `docs/TECHNICAL_DEBT_REGISTER.md` |
| Articles | `src/models.py`, `src/news_database.py`, `src/data_access/news_schema.py`, `src/data_access/news_repository.py`, `src/domain/models.py`, `scripts/migrate_news_to_canonical.py`, `scripts/archive_old_articles.py`, `src/data_access/article_archive.py`, `src/duplicate_detector.py`, `src/google_news_sources.py`, collectors |
| Events | `src/events/extractor.py`, `scripts/populate_events.py`, `src/data_access/event_repository.py`, `src/domain/event_models.py`, `src/events/fingerprint.py` |
| Fusion and identity | `src/fusion/engine.py`, `src/domain/fusion_models.py`, `scripts/fuse_events.py`, `src/data_access/fusion_schema.py`, `src/data_access/canonical_identity_schema.py` |
| Research and point-in-time | `scripts/build_research_observations.py`, `src/domain/research_models.py`, `src/research/temporal.py`, `src/pointintime/view.py`, `src/impact/engine.py`, `src/impact/session_labels.py` |
| Pipeline | `.github/workflows/pipeline.yml` |

**Snapshots** (counts and min/max via `mode=ro` only): the run #19, Sep-11 and V4 databases.

**Changed:**
- **Created:** this report.
- **Modified:** `docs/TECHNICAL_DEBT_REGISTER.md` (append only).

## 14. Confirmation

No source code, schema, data, migration, backfill, artifact, feature, model, workflow,
configuration, broker, protected-D20 or ledger change occurred. Databases were opened read-only
for counts. No rebrand, branch, commit, push, reset, stash, discard or overwrite. **No
implementation has begun.**
