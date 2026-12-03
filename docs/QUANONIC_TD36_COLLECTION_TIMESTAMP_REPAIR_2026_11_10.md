# QUANONIC — TD-36 collection-timestamp repair — 2026-11-10

## Summary

**TD-36 is repaired in code. New event extraction now persists the platform's collection time in
`events.ingestion_time`.**

The defect had two parts, and both are fixed:
- The extractor read only `article["ingested_at"]`.
- Its only production caller, `scripts/populate_events.py`, hard-coded `"ingested_at": None` and
  never passed the legacy `collected_at`.

The fix touches 2 source files and adds 1 test file (22 tests). Against the pre-fix code, 12 of
those 22 fail; against the fix, all 22 pass. The exact persisted values were verified in
disposable SQLite files. The full suite passes.

**Historical data is NOT repaired.** Every existing `events.ingestion_time` in V4, T7, T6B and the
snapshots is still NULL, and no database was opened for writing. This task did not authorize a
backfill.

## 1. Branch and HEAD

| | Before | After |
|---|---|---|
| Branch | `fix-historical-retention` | `fix-historical-retention` |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Stashes | 0 | 0 |
| Uncommitted paths | 79 | 82 (+ the new test file, + this report; `src/events/extractor.py` becomes modified) |

`scripts/populate_events.py` already carried uncommitted TD-20 T5 changes. They are preserved
intact: the diff against the pre-edit copy is exactly the four hunks in §3. Nothing was
committed, pushed, reset, stashed or discarded, and no branch was created.

## 2. Root cause and verified timestamp semantics

| Field | Defined by | Meaning (verified) |
|---|---|---|
| `published_at` | source feed, parsed by the collector | when the outlet published (public) |
| `collected_at` | `NewsArticle.collected_at = datetime.now(UTC)` at construction, `src/models.py:48` ("when WE collected it"); `finnhub_news_collector.py:123`, `alpha_vantage_news_collector.py:135` | when the **platform fetched** the article |
| `stored_at` | `datetime.now(UTC)` at insert, `src/news_database.py:121` | when the row was **persisted**. A different clock: always 0.2 s – 22 min later in 54,497 archive rows |
| `ingested_at` (canonical `news_articles`) | `src/domain/models.py:165` ("when WE first saw it") | the platform's first-held time, canonical schema |
| `events.ingestion_time` | `StructuredEvent.ingestion_time`, `src/domain/event_models.py:210` ("when we first held the article") | **the event-level copy of the platform collection time** |
| `events.detection_time` / `created_at` | `datetime.now(UTC)` at extraction, `src/events/extractor.py:302, 345` | when extraction ran |

**The contract therefore supports `collected_at` → `ingestion_time`.** Legacy `collected_at` and
canonical `ingested_at` are the same clock ("when we first held the article") under two schema
names. Mapping one to the other is not a substitution. `stored_at` and `published_at` are
different clocks and are **never** used.

**Root cause.**
1. `src/events/extractor.py:338` passed `article.get("ingested_at")` straight through.
2. `scripts/populate_events.py` built every article dict with `"ingested_at": None` and selected no
   collection field: the live loader, committed at HEAD, and the T5 archive loader, which copied
   the pattern.

Result: NULL for every report ever extracted (1,511 / 1,511 in V4, and every report in the Sep-11,
corpus-v2 and run #19 snapshots; TD-35 audit).

## 3. The change

**`src/events/extractor.py`** (clean at HEAD before; +43 / −1):
- A module constant, `_COLLECTION_TIME_FIELDS = ("ingested_at", "collected_at")`.
- A new function, `platform_collection_time(article)`:
  1. It takes the first field that is **present (not None)**, so a canonical article takes
     precedence over a legacy one.
  2. It accepts an aware `datetime` or an ISO-8601 string with an offset (`Z` included).
  3. It normalises with `astimezone(UTC)`.
  4. It returns **None** for a missing, invalid or **naive** value, because a naive time has no
     knowable zone. That matches the domain model's "rejected, never guessed" rule.
  5. An unreadable canonical `ingested_at` is **not** masked by `collected_at`.
- One line changed: `ingestion_time=platform_collection_time(article)` (was
  `article.get("ingested_at")`).

**`scripts/populate_events.py`** (on top of the preserved T5 changes):

```diff
-        SELECT a.article_id, a.title, a.summary, a.source, a.published_at
+        SELECT a.article_id, a.title, a.summary, a.source, a.published_at, a.collected_at
-    for article_id, title, summary, source, published_at in rows:
+    for article_id, title, summary, source, published_at, collected_at in rows:
             "ingested_at": None,
+            "collected_at": collected_at,                      # live rows (raw; extractor normalises)
             "ingested_at": None,
+            "collected_at": record.get("collected_at"),        # archived rows (verbatim record)
```

**Deliberately unchanged:**
- `published_at` / `publication_time` handling.
- `detection_time` / `created_at`.
- Event classification, attributes, confidence, the fingerprint (event type + entities +
  `publication_time` bucket), report ids (`article_id` + `event_type`), fusion, canonical
  identity.
- `market_visibility_time` and `information_cutoff`.
- Every schema: `events.ingestion_time` already existed, so no migration was needed.
- TD-34.

## 4. Before / after

| Input article | Before (persisted `events.ingestion_time`) | After |
|---|---|---|
| legacy row, `collected_at = 2026-08-04T11:58:44.546436+00:00` | NULL | `2026-08-04T11:58:44.546436+00:00` |
| legacy row, `collected_at = 2026-08-04T14:58:44+03:00` | NULL | `2026-08-04T11:58:44+00:00` |
| legacy row, `collected_at` NULL, `stored_at` set | NULL | **NULL** (stored_at not substituted) |
| legacy row, `collected_at = "not-a-timestamp"` | NULL | **NULL** |
| legacy row, naive `collected_at` | NULL | **NULL** |
| archived record with `collected_at` (`--include-archived`) | NULL | the record's `collected_at` |
| canonical dict with aware `ingested_at` | the value (already worked) | the value, normalised to UTC |
| canonical dict with non-UTC `ingested_at` | **`ValueError`** from `_require_utc`, which would have aborted extraction | normalised to UTC |

## 5. Tests

**New: `tests/events/test_collection_timestamp_td36.py` (22 tests).**

| # | Requirement | Test(s) |
|---|---|---|
| 1 | valid UTC propagated | `test_utc_string_is_propagated`, `test_valid_collected_at_is_persisted_exactly` |
| 2 | non-UTC normalised | `test_non_utc_offset_string_is_normalised_to_utc`, `test_non_utc_aware_datetime_is_normalised`, `test_non_utc_collected_at_is_persisted_as_utc`, `test_z_suffix_is_accepted` |
| 3 | missing stays NULL | `test_missing_is_none`, `test_missing_collected_at_stays_null_and_stored_at_is_not_used` |
| 4 | invalid not fabricated | `test_invalid_is_none_not_fabricated`, `test_invalid_collected_at_stays_null`, `test_naive_timestamp_has_no_knowable_zone`, `test_naive_collected_at_stays_null` |
| 5 | `published_at` unchanged | `test_four_clocks`, persistence tests (publication column), `test_published_at_is_never_substituted` |
| 6 | `stored_at` never substituted | `test_stored_at_is_never_substituted`, `test_missing_collected_at_stays_null_and_stored_at_is_not_used` |
| 7 | detection / created distinct | `test_four_clocks`, `test_valid_collected_at_is_persisted_exactly` |
| 8 | legacy extraction | `TestLegacyPersistence` (5) and `TestArchivedPersistence` |
| 9 | canonical extraction | `test_canonical_representation_is_persisted_exactly`, `test_canonical_ingested_at_takes_precedence`, `test_an_unreadable_canonical_value_is_not_masked_by_another_field` |
| 10 | extraction and fusion otherwise unchanged | `test_only_ingestion_differs_from_an_extraction_without_collection_time`; `TestFusionUnchanged` runs the real `populate_events` and `fuse_events` on two fixtures that differ only in `collected_at`. Every `events` column except `ingestion_time` is identical, and so are `canonical_events` (ids, type, `first_reported_at`, counts) and the membership |

**Proof that the tests detect the defect.** I made a scratch copy of the repository with the
**pre-fix** `extractor.py` and `populate_events.py` (outside the repo, since deleted). There, the
helper import was stubbed to the old `article.get("ingested_at")` behaviour. Result: **Ran 22,
FAILED (failures=12)**.
- The 12 failures are every propagation and persistence case: valid, non-UTC, Z suffix, archived,
  the four-clocks check, and the fusion comparison.
- The 10 that pass pre-fix are the "stays NULL / not substituted" guards, which the old
  always-NULL code satisfied trivially, plus the canonical `ingested_at` path, which already
  worked.

**Results on the fixed code:**

| Run | Result |
|---|---|
| `tests.events.test_collection_timestamp_td36` | **Ran 22, OK** |
| Existing focused suites (`tests.events.test_extractor`, `test_event_repository`, `tests.scripts.test_populate_events`, `test_archive_aware_scanning`, `test_fuse_events`, `test_event_retention`) | **Ran 200, OK** |
| `discover -s tests/events` | **Ran 165, OK** |
| `discover -s tests/scripts` | **Ran 307, OK** |
| `discover -s tests/fusion` | **Ran 47, OK** |
| `discover -s tests/pointintime` | **Ran 34, OK** |
| `discover -s tests/impact` | **Ran 137, OK** |
| **Full suite** (`PYTHONPATH=src python -m unittest discover -s tests -t .`) | **Ran 6,175 tests in 890.8 s, OK (skipped=1)**, exit 0, 0 failures, 0 errors. That is 6,153 before plus **22** |

No test was weakened, skipped or modified, apart from adding the new file.

## 6. Isolated SQLite persistence verification

Every persistence test creates a fresh database file in `tempfile.mkdtemp()`:
1. `NewsDatabase` builds the legacy `articles` table; `initialize_news_schema` and
   `initialize_event_schema` add the rest.
2. Rows are inserted into `articles` and `article_entities`.
3. The archived case adds an `archives/articles_2026-08.jsonl.gz` next to the database.
4. The **real CLI** runs: `populate_events.main()` with `--apply`, plus `--include-archived` for
   the archived case.
5. The test reads back
   `SELECT ev.article_id, e.ingestion_time, e.publication_time, e.detection_time, e.created_at
   FROM events e JOIN event_evidence ev …`.
6. It asserts the **stored strings**, e.g. `'2026-08-04T11:58:44.546436+00:00'`,
   `'2026-08-04T11:58:44+00:00'` for the +03:00 input, and NULL for the missing, invalid and
   naive cases.

The canonical case saves through `EventRepository.save` into an in-memory schema, reads the
column back, and round-trips through `EventRepository.get`. Every temporary directory is
removed.

## 7. Consumers reviewed

| Consumer | Uses `ingestion_time` how | Effect of the fix |
|---|---|---|
| `src/data_access/event_repository.py` (save / get) | ISO write / parse | now writes a value; schema unchanged |
| `src/domain/event_models.py` `__post_init__` | `_require_utc` | values are pre-normalised to UTC, so this can't raise |
| `src/events/fingerprint.py` | not used (`event_time or publication_time`) | **identity unchanged** |
| `src/fusion/*`, `scripts/fuse_events.py`, `src/events/identity.py`, `src/events/retention.py` | not used | **fusion and canonical ids unchanged** (proven by test) |
| `src/pointintime/view.py` `market_visibility_time` | used **only** when `publication_time` is absent | every extracted event has a publication time, so cutoffs are unchanged |
| `src/impact/engine.py` / `scripts/build_event_studies.py` | study-level `ingestion_time` parameter; `build_event_studies` passes `publication_time` only and never reads `events.ingestion_time` | unchanged |
| `scripts/verify_phases.py` | constructs its own events | unaffected |
| research features / labels / V4 baseline | do not read `events.ingestion_time` | unchanged |

No consumer depends on incompatible semantics, and no schema change or backfill was required.

## 8. Known limitations and what is not repaired

1. **Historical NULLs remain.** All 1,511 V4 reports, T7, T6B, the Sep-11, corpus-v2 and run #19
   snapshots, and production are unchanged. The values are recoverable in principle: archived
   records and live rows still carry `collected_at`. But a backfill or rebuild is a separate,
   unauthorized task.
2. **Deployment consequence.** `EventRepository.save` is `INSERT OR REPLACE` on deterministic
   report ids, and `.github/workflows/pipeline.yml:153` runs `populate_events.py --apply`. If this
   change is merged, the next production run will write collection times into every report it
   re-extracts. This is existing re-run behaviour; nothing was committed or deployed here, and
   it's the owner's decision.
3. The 18 TD-35 events whose source article is in neither the archive nor the live table will
   stay NULL even after any rebuild. Their collection time is genuinely unknown.
4. A naive `collected_at` becomes NULL. None exist in the 54,497 archive records (all written by
   `datetime.now(UTC).isoformat()`), but older or third-party rows could be naive.
5. **TD-35 is not addressed.** Observation cutoffs still use publication time
   (`market_visibility_time`). TD-36 only makes the platform clock *available*. Using it is a
   separate design decision.
6. TD-34 is untouched.

## 9. Files

**Modified**
- `src/events/extractor.py`
- `scripts/populate_events.py` (four hunks, on top of the preserved T5 changes)
- `docs/TECHNICAL_DEBT_REGISTER.md` (append only)

**Created**
- `tests/events/test_collection_timestamp_td36.py`
- `docs/QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md` (this report)

## 10. Untouched

- **Databases** (T6B, T7, V4, attempt-1, run #19, corpus-v2, Sep-11): not opened in this task;
  hashes in the register entry.
- **Article archive** (`data/archives`): not opened, apart from the disposable test archive.
- **Not changed:** production workflows, the protected D20 experiment and its ledger, research
  features, labels, models and results.
- **Not done:** no IBKR, broker, paper or live trading; no network access; no rebrand.
