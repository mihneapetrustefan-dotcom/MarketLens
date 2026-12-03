# QUANONIC — TD-35 Stage 1: timestamp preservation — 2026-11-10

## 1. Executive summary and status

**Stage 1 is complete in local code, and tested. It is not deployed, committed or run on any real
database.** Re-runs of `populate_events` and `fuse_events` no longer overwrite first-seen evidence
for **unchanged** content (owner decision D8):
- report `created_at` and `detection_time` are kept when the report's content is unchanged under
  the versioned recipe `report-content-v1`;
- `fusion_decisions.decided_at` is kept when the decision is unchanged under
  `fusion-decision-eq-v1`;
- changed content or a changed decision gets the current run's clock and never inherits the old
  one.

The canonical article migration no longer blends `stored_at` into `ingested_at` (Q3).
`fusion_timeline` behaviour is **unchanged** (D5). The identity scheme is unchanged: `report_set`
(D3). No schema change.

**Tests:**
- 28 new, all pass.
- The same 28 run against the pre-Stage-1 writers: **10 fail**, so the tests detect the erasure.
- Relevant suites: 1,919 tests, OK.
- Full suite: **6,203 tests, OK (skipped=1)**.

Section labels used below: **[fact]** means implemented or observed in code, **[test]** means
established by a test, and **[rec]** means a recommendation.

## 2. Q1–Q3: decisions, recipes and code evidence

All three recipes live in `src/events/content_hash.py` (new), and its docstring is the normative
text.

### Q1 — `report-content-v1` (report content equality)

**[fact]** Identity and content are kept separate. `report_id` (article + type) and
`compute_event_fingerprint` (type + entities + time bucket) are **identity** keys and are never
used for equality. **[test]** Two wordings of the same acquisition share a fingerprint but have
different content hashes.

**The recipe:**
- **Hash:** `report-content-v1:sha256:` + SHA-256 of the UTF-8 canonical JSON.
- **Contributing fields:**
  - event_type, category, subtype, status, extraction_tier;
  - title, description, event_time, publication_time;
  - geography, attributes;
  - participants (`entity_id`, `role`, `entity_type`, `resolution_confidence`);
  - instrument_ids, sector_ids;
  - evidence (`article_id`, `source_id`, `source_name`, `published_at`, `excerpt`,
    `is_syndicated`);
  - every weighted confidence component.
- **Excluded** (identity or provenance): event_id, fingerprint, version, supersedes_event_id,
  detection_time, created_at, updated_at, ingestion_time.
- **Normalisation:**
  - strings: NFC, otherwise exact;
  - enums: `.value`;
  - datetimes: aware → UTC ISO-8601 with microseconds. A naive datetime is **refused**
    (`ValueError`);
  - floats: `round(x, 6)`, with −0.0 → 0.0; NaN and ±inf refused;
  - ints and bools kept as JSON ints and bools;
  - None and a missing optional field → `null`; a missing list → `[]`;
  - participants and evidence are **sorted**, because their order carries no meaning;
  - dict keys sorted;
  - JSON `sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=False`.

**[test]**
- Hash stability: two extractions with different uuids and clocks; a `repository.save` → `get`
  round trip; participant order; NFC versus NFD; a +03:00 versus a UTC representation of the
  same instant.
- Hash change, for each of ten meaningful mutations: title, description, publication_time,
  event_time, attributes, participant role, a participant removed, evidence excerpt, a
  confidence component, instrument_ids.
- Rounding: a 1e-9 difference → same hash; a 1e-5 difference → different.

### Q2 — `fusion-decision-eq-v1` (fusion decision equality)

**The rule.** Two persisted decisions under the same `decision_id` are equal iff all of these are
equal:
- `canonical_event_id` (the **persisted**, `id_map`-mapped id);
- `state`, `method`, `candidate_count`;
- `score`, rounded to 6 dp (None equals only None);
- `reason` (exact string, NFC).

The proposed tuple `(canonical_event_id, state, method, candidate_count)` was **extended** with
score and reason.

**[fact]** `reason` is built deterministically from decision content in
`src/fusion/scoring.py:186–226`: type, shared entities, time gap and score, with no run ids.
Including it can only make the rule more conservative (more decisions count as "changed"), never
less. `decided_at` and `decision_id` are excluded, being the preserved clock and the key.

**[test]** Each of the six fields is significant. A score change of 4e-13 is equal; 1e-6 is
different. None ≠ 0.0. The recipe id is part of the key.

### Q3 — canonical `news_articles.ingested_at` = the platform collection clock

**[fact]** The code review found every producer and consumer:

| Location | Before | After |
|---|---|---|
| `src/news/normalizer.py:181` (canonical ingestion) | `ingested_at = raw.fetched_at` (collection) | unchanged: already correct |
| `src/data_access/news_repository.py:116–148` (`upsert`) | preserves the first `ingested_at` | unchanged |
| `scripts/migrate_news_to_canonical.py:169` | `_parse_iso(collected_at) or _parse_iso(stored_at)`; a naive value was **assumed UTC**; a non-UTC offset **crashed** the migration (`_require_utc`) | `platform_collection_time({"collected_at": …})`, the TD-36 helper: aware → UTC; missing, invalid or naive → **NULL**; `stored_at` and `published_at` are never substituted |
| `src/domain/news_models.py:129` (docstring) | "when WE first stored it" | "when the PLATFORM first collected (fetched) it — the collection clock … never `stored_at` or `published_at`. None = unknown" |

**No blocker.** The migration rewrites only **live** legacy rows, using `bulk_write`
(`INSERT OR REPLACE`). Archived-out canonical rows are never re-migrated, so their existing values
stay untouched. Prior read-only evidence (the TD-35 audit) found **0** live rows with NULL
`collected_at` (12,534 run #19 rows) and 0 in the 54,497 archive rows. **No database was accessed
for this task.**

**[test]**
- A valid value is carried exactly.
- +03:00 → UTC.
- NULL with `stored_at` set → NULL.
- `published_at` is never used.
- `"not-a-time"`, `""` and naive values → NULL.
- The docstring states the collection meaning.

## 3. Files changed and why

| File | Status before | Change |
|---|---|---|
| `src/events/content_hash.py` | — | **new**: the Q1 and Q2 recipes; `preserve_report_first_seen`; `fusion_decisions_equal` |
| `scripts/populate_events.py` | already modified (TD-20 T5, TD-36); preserved | +12 lines: the import, and before each `repo.save` a call to `preserve_report_first_seen(repo.get(id), event)`, plus a summary print. `INSERT OR REPLACE`, ids and retention unchanged |
| `scripts/fuse_events.py` | already modified (TD-20 T4); preserved | +37 lines: the import; in `persist`, read the stored decision, compare with `fusion_decisions_equal`, keep the stored `decided_at` if equal; summary print. The `fusion_timeline` write loop is **not touched** |
| `scripts/migrate_news_to_canonical.py` | clean at HEAD | +9 lines (Q3) |
| `src/domain/news_models.py` | clean at HEAD | docstring only (Q3) |
| `tests/events/test_td35_stage1_timestamp_preservation.py` | — | **new**, 28 tests |
| `docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md` | — | this report |
| `docs/TECHNICAL_DEBT_REGISTER.md` | — | append only |

**Unchanged:**
- `src/data_access/event_repository.py` (byte-identical to HEAD).
- The extractor, fusion engine, identity, retention, schemas and workflows.

**Interim semantics (Stage 1), documented in code [fact]:**
- An unchanged report keeps its first-seen `created_at` and `detection_time`.
- A **changed** report takes fresh clocks, so both describe the first extraction of the *current*
  content.
- The earlier content's history is not kept until Stage 3 (`report_versions`).

## 4. Tests: exact commands and results

All commands use `PYTHONIOENCODING=utf-8 PYTHONPATH=src` from the repository root.

| Command | Result |
|---|---|
| `python -m unittest tests.events.test_td35_stage1_timestamp_preservation` | **Ran 28, OK** |
| the same file against the **pre-Stage-1** `populate_events`, `fuse_events`, migration and `news_models` (scratch copy outside the repo, deleted after) | **Ran 28, FAILED (failures=9, errors=1)**. The 10 are every persistence case: report first-seen ×2, fusion first-seen ×3, migration ×4 (one an *error*: the old code crashed on +03:00), and the docstring. The 18 that pass are the recipe unit tests and the two "unchanged behaviour" guards |
| `python -m unittest discover -s tests/events -t .` | **Ran 193, OK** |
| `python -m unittest discover -s tests/scripts -t .` | **Ran 307, OK** |
| `python -m unittest discover -s tests/fusion -t .` | **Ran 47, OK** |
| `python -m unittest discover -s tests/news -t .` | **Ran 107, OK** (the `ERROR:` log lines are expected output of simulated-outage tests) |
| `python -m unittest discover -s tests/data_access -t .` | **Ran 141, OK** |
| `python -m unittest discover -s tests/adaptive -t .` | **Ran 1,124, OK** (covers `corpus_funnel`, a reader of these clocks) |
| **Full suite** `python -m unittest discover -s tests -t .` | **Ran 6,203 tests in 906.5 s, OK (skipped=1)**, exit 0, 0 failures, 0 errors (6,175 before + **28**) |

**What the persistence tests establish [test].** They use disposable SQLite files and the real
CLIs:
- An unchanged `populate_events` re-run keeps `created_at` and `detection_time` byte-identical.
- A same-id reworded article gets **later** clocks, while its unchanged sibling keeps its own.
- Ids, types, fingerprints and titles are identical across re-runs.
- An unchanged `fuse_events` re-run keeps every `decided_at`.
- A tampered stored state → that decision gets a **later** `decided_at`, and all others are
  preserved.
- A score +0.01 → changed; a score +1e-10 → preserved.
- **`fusion_timeline` still rewrites `occurred_at` on every run**, proving D5 was respected.

These tests show local behaviour on fixtures. They do **not** prove production behaviour.

## 5. Database access

**No database was accessed or modified.** That covers T6B, T7, V4, run #19, the snapshots,
production `db-latest`, and the archive. Tests created and deleted their own temporary SQLite
files only. No protected-D20 data was read.

## 6. `fusion_timeline`

**Not changed.** The write loop in `scripts/fuse_events.py` (stable key + `INSERT OR REPLACE`,
`occurred_at` from the engine) is byte-identical in behaviour.
`TestFusionFirstSeen.test_fusion_timeline_behaviour_is_unchanged` asserts that `occurred_at` is
still rewritten on a re-run. Freezing it is reserved for Stage 4 (D5).

## 7. Limitations, unresolved items and debt

1. **Changed content loses the earlier first-seen** [fact; Stage 3 resolves]. Until
   `report_versions` exists, a content change resets both clocks. The id's original first
   sighting is not retained.
2. **Deleted-then-recreated reports.** If retention deletes a report and a later run recreates it,
   it gets a new first-seen. That is correct, since nothing remains to preserve. It is documented,
   not hidden.
3. **Not historical repair.** Every historical `created_at` / `detection_time` / `decided_at`
   already overwritten stays as it is. Stage 1 only stops *future* erasure.
4. **`populate_events` commits per report, not in one transaction** [fact, newly confirmed].
   `EventRepository.save` and `link_article` each call `commit()`
   (`src/data_access/event_repository.py:202` in `save`, `:210` in `link_article`). The roadmap's
   Stage 2 assumed a single output transaction (T1) at `populate_events.py:668`. **Stage 2 must
   either wrap the save loop in one transaction or define per-report confirmation.** This must be
   resolved before Stage 2.
5. **Pre-existing bug, now fixed in the migration.** A non-UTC `collected_at` crashed
   `migrate_news_to_canonical.py` (`ValueError` from `_require_utc`). It's fixed as a side effect
   of Q3, and recorded here.
6. **Diagnostic reading changes.** `src/adaptive/corpus_funnel.processing_times` reports min/max
   of `detection_time` and `decided_at`. After deployment it would show first-processing spread
   instead of "the last rebuild instant". No test depends on this (`tests/adaptive` 1,124 OK).
7. **Deployment effect** [rec].
   - Once merged, the next scheduled runs start preserving times; existing values remain as
     last written.
   - The migration change affects only live rows with a NULL or invalid `collected_at`, measured
     at 0.
   - Deploying requires separate approval (Stage 8 / D8 approval covers the requirement, not the
     deployment).
8. **TD-37, TD-38 and TD-39 remain proposed identifiers.** No new TD id is created. The findings
   above are recorded under the TD-35 Stage 1 entry.

## 8. Branch, HEAD and preservation evidence

| | Before | After |
|---|---|---|
| Branch | `fix-historical-retention` | `fix-historical-retention` |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` | unchanged |
| Stashes | 0 | 0 |
| Uncommitted paths | 85 | 90: + `src/events/content_hash.py`, + the test file, + this report (new), and `scripts/migrate_news_to_canonical.py` and `src/domain/news_models.py` (newly modified). `populate_events.py` and `fuse_events.py` were already modified |

Pre-edit copies of the five touched files were saved outside the repository (the scratchpad), and
the deltas measured against them. The earlier uncommitted TD-20 / TD-36 changes in
`populate_events.py` and `fuse_events.py` are intact. Nothing was committed, pushed, reset,
stashed or discarded. No branch was created, no workflow was run, no broker was touched, no
rebrand. **Stage 2 has not begun.**
