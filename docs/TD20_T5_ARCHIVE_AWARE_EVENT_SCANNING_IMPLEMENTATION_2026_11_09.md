# TD-20 T5 — archive-aware event source scanning — 2026-11-09

**Status: COMPLETE.** Event extraction can now read archived articles as well as active
ones, deterministically, with per-record provenance, explicit conflict handling and a
fail-closed completeness rule. **Opt-in; the default is the pre-T5 active-table-only
scan, so the scheduled production run is unchanged.** No operational database, original
archive, preserved backup, historical event, observation, study, signal, feature or model
was modified or run. **T6 is not authorized and was not begun.**

---

## 1. Executive summary and outcome

| | |
|---|---|
| Archive-aware scan | **implemented** — `load_articles_from_sources` |
| Activation | **opt-in**: `--include-archived`, default **off** |
| Determinism | **yes** — sorted filenames + stated merge order; asserted by test |
| Provenance | **per record**: `active`, `archive`, `active+archive` |
| Conflict policy | **explicit and reported**; no resolution by file order |
| Entity links | from **`article_entities`** — authoritative and intact; nothing invented |
| Completeness | an unreadable archive file **fails the scan by default** |
| New tests | **41**, all passing |
| Existing populate/archive/T2–T4 suites | **290 passing** |
| Operational data touched | **none** — §14 |

### 1.1 The one finding that made T5 possible

The brief warned not to assume archived JSON carries entity links. **It does not** — and
the authoritative source survives archiving anyway, which is what makes T5 work without
inventing data.

`scripts/archive_old_articles.py` writes `record = dict(row)` over the **`articles`** row
and then runs exactly one deletion:

```python
conn.execute(f"DELETE FROM articles WHERE {id_column} IN ({placeholders})", ids_to_delete)
```

`article_entities` is **never touched**. Measured on the preserved run #19 snapshot:

| | |
|---|---|
| `articles` (live) | **12,534** |
| distinct ids in `article_entities` | **43,130** |
| entity id sets whose article is already archived | **39,500** |

So entity relationships for archived articles are available from the live table, and no
relationship is ever read from archive JSON (it is not there) or inferred from article
text. An archived article with **no** entity rows is classified and excluded, never
guessed at.

---

## 2. Archive format and path conventions, as discovered in code

Established by reading the writer and the existing reader, not from filenames.

| Property | Value | Source |
|---|---|---|
| Location | `<dir of db>/archives/` | `archive_dir_for(db_path)`, `archive_old_articles.py:64` |
| Filename | `articles_YYYY-MM.jsonl.gz` | writer line 178; `ARCHIVE_GLOB` in the reader |
| Container | **gzip**, text mode, UTF-8 | `gzip.open(path, "at", encoding="utf-8")` |
| Layout | **JSONL** — one JSON object per line | `f.write(json.dumps(record) + "\n")` |
| Record | **`dict(row)` — the whole `articles` row**, all 16 columns | writer line 165 |
| Key | **`article_id`** | writer's `id_column` preference `("article_id","id","rowid")`; `articles` PK |
| Timestamp | kept in **original string form** | writer line 166, deliberately |
| Write mode | **append** | writer line 178 |
| Entity links | **absent** | writer never reads or writes `article_entities` |

**Append mode means intra-file duplicates are expected, not exceptional.** The writer's
own comment records an incident in which a missing `id_column` meant the delete never
ran, so articles were re-archived every run — *"ajungand la 7 copii ale aceluiasi
articol; 18.986 de linii in arhiva iunie 2026 pentru doar 3.105 articole reale."* The
duplicate policy in §6 is built for that reality.

**Path resolution reuses the repository's existing rule.** T5 invents no mechanism:
`--archive-dir` overrides, otherwise `ArticleArchive.for_database(db)` →
`archive_dir_for(db_path)`. No absolute path is hardcoded and no test touches the real
archive directory (asserted in §11).

### 2.1 The existing reader, reused

`src/data_access/article_archive.py` (PR #3) already provided exactly the guarantees T5
needs: files sorted by name — chronological, because the names carry `YYYY-MM` — so
duplicate resolution is deterministic rather than filesystem-dependent; malformed lines,
missing ids and duplicates counted in `ArchiveStats`; unreadable files recorded and
abandoned at the point of failure without raising.

T5 added **one** method, `records()`, because `fetch()` reduces a record to the four
fields *features* consume (`article_id`, `published_at`, `source`, `sentiment_score`) and
the extractor needs `title` and `summary`. Exposing the full row was preferable to a
second reduction that would have to be kept in step with the first. Nothing existing
changed shape — asserted by test.

---

## 3. Active-article loading before T5

`load_articles_with_entities` (`scripts/populate_events.py:269`):

```sql
SELECT a.article_id, a.title, a.summary, a.source, a.published_at
FROM articles a
WHERE a.article_id IN (SELECT DISTINCT article_id FROM article_entities)
  [AND a.published_at >= :since]
ORDER BY a.published_at DESC
[LIMIT :limit]
```

then one `article_entities` query per article, skipping any article with no company
entity. Returns dicts of `article_id`, `title`, `summary`, `source_name`,
`published_at` (parsed), `ingested_at`, `_entity_ids`.

**`FROM articles` is the whole defect.** On the production snapshot that query returns
**3,630** articles, and **none** of the 1,512 report ids the Tier-2 candidates need is
among them. The archive was consulted for the *retention* decision (PR #3) and never as a
*scan source*.

---

## 4. Files changed, and why

| File | Change | Why |
|---|---|---|
| `scripts/populate_events.py` | **+353** | `ScanReport`, `load_articles_from_sources`, `_entity_ids_for`, the conflict policy, three CLI flags |
| `src/data_access/article_archive.py` | **+22** | `records()` — full-row accessor; the existing API is unchanged |
| `tests/scripts/test_archive_aware_scanning.py` | **new, 599 lines, 41 tests** | Every behaviour below, on disposable fixtures |

Nothing else was touched. No T2 schema, no T3 audit behaviour, no T4 identity or
retention behaviour, no workflow, no gate. Scope was kept to a source-loading
abstraction rather than a refactor of the article or event architecture.

---

## 5. Architecture and activation

```
load_articles_from_sources(conn, *, limit, since, archive=None,
                           require_complete_archive=True)
    -> (List[Dict], ScanReport)
```

| `archive` | Behaviour |
|---|---|
| **`None` (default)** | active table only — **byte-for-byte the pre-T5 path** |
| an `ArticleArchive` | active table **+** archive, merged under §6 |

### 5.1 Activation mechanism and its default

| Flag | Default | Effect |
|---|---|---|
| `--include-archived` | **off** | When off, `archive` stays `None` and the pre-T5 code path runs |
| `--archive-dir PATH` | unset | Overrides the resolved sibling `archives/` directory |
| `--allow-incomplete-archive` | **off** | When off, an unreadable archive file fails the scan |

**The scheduled production run passes none of these, so its behaviour is unchanged.** No
workflow file, schedule or deployment configuration was modified. Three tests assert the
defaults, including one that drives `main()`'s parser directly — a regression there would
alter an unattended run.

### 5.2 Determinism

- Active rows keep the existing `published_at DESC` order.
- Archive files are read in **sorted filename order**, which is chronological.
- The merged list is **active rows first, then archived-only ids sorted by
  `article_id`**.

So two scans over the same inputs return the same list in the same order regardless of
filesystem enumeration. Asserted by test on ids *and* provenance.

### 5.3 Provenance

Every returned record carries `_source`:

| Value | Meaning |
|---|---|
| `active` | live `articles` row only |
| `archive` | archive only — the newly reachable population |
| `active+archive` | present in both; the live row is what extraction receives |

---

## 6. Duplicate and conflict policy

The key is **`article_id`** — the `articles` primary key and the writer's own id column.
No new identifier was invented.

Comparison is on the **extraction projection**, `("title", "summary", "source",
"published_at")` — what the extractor actually reads. A difference outside it
(`stored_at`, say) is not a conflict worth reporting; a difference inside it is. For the
cross-source comparison `published_at` is compared **through `parse_ts`**, because the
live row holds a parsed datetime and the archive holds the raw string, and comparing those
directly would report a conflict on formatting alone.

| Case | Resolution | Reported as |
|---|---|---|
| Identical record twice **inside** the archive | first wins (sorted file order) | `archive_duplicates_identical` |
| **Divergent** records inside the archive | first wins (sorted file order) | `archive_duplicates_conflicting` + a `conflicts` entry |
| Identical in **active and archive** | one input; `_source = active+archive` | `cross_source_identical` |
| **Divergent** in active and archive | **the active table wins** | `cross_source_conflicting` + a `conflicts` entry |

**Why the active table wins, and why that is not arbitrary.** It is the live
authoritative row; the archive is a snapshot of what that row was when archived. This is
a *stated precedence rule*, not whichever file the filesystem listed first — which is
precisely what the brief forbids. It is also the conservative choice: the active row is
what extraction receives today, so a conflict cannot change the result of a scan that
would otherwise have succeeded.

**No evidence is discarded unrecorded.** Every divergence appends an entry carrying the
`article_id`, the `kind` and the `resolution`, so the losing record is always traceable,
and the first ten are printed by the CLI. Nothing is resolved silently, and nothing is
dropped without a count.

---

## 7. Entity-relationship sourcing and limitations

**Source: the `article_entities` table, filtered `entity_type = 'company'`** — the same
filter the pre-T5 loader uses, so the meaning of an entity link is unchanged.

Fetched in **batched `IN` clauses of 500** for archived candidates only (active rows
already carry theirs), because the archived population is tens of thousands of rows and
the pre-T5 per-article query is already the slow part of this script. A 1,100-article
test guards the chunking against an off-by-one.

| Limitation | Handling |
|---|---|
| Archived article with **no** company entity rows | **classified** in `missing_entity_links`, **excluded** from extraction |
| Only non-company entities (e.g. `sector`) | same — classified and excluded |
| Entity links in archive JSON | **do not exist**; never read, never inferred |

Nothing is inferred from article text at this stage, and no entity relationship is
created. If a Tier-2 candidate's entity links were ever deleted, T5 reports the
limitation rather than reconstructing it — that remains outside T5's authority.

---

## 8. Parsing errors and completeness semantics

The brief required a documented split between recoverable warnings and scan failures.

### 8.1 Recoverable — counted, visible, scan continues

| Condition | Counter | Record |
|---|---|---|
| Malformed JSON line | `malformed_lines` | skipped |
| Line that is valid JSON but not an object | `malformed_lines` | skipped |
| Missing / non-string `article_id` | `records_without_id` | skipped |
| Duplicate (identical) | `archive_duplicates_identical` | first kept |
| Duplicate (divergent) | `archive_duplicates_conflicting` | first kept, conflict logged |
| No usable `title` **and** no usable `summary` | `missing_required_fields` | excluded |
| No company entity rows | `missing_entity_links` | excluded |

Each is a **per-record** loss: bounded, counted, and the file was still read to the end,
so `complete` stays `True`.

### 8.2 Failure — an unreadable file is data loss, not absence

A truncated gzip member, wrong magic bytes, or non-UTF-8 bytes means an **unknown number**
of records was lost. That sets `report.complete = False` and raises
`IncompleteArchiveScan` **by default**.

**Failing closed is deliberate.** This read path exists to feed a faithful
reconstruction; a silently partial scan would let T6 re-derive from inputs it believes
are whole. `--allow-incomplete-archive` / `require_complete_archive=False` overrides,
and then `report.summary()` carries `SCANARE INCOMPLETA` so the partial read stays
visible in the output.

### 8.3 Absence is not loss

A **missing** or **empty** archive directory reports `archive_available=False` with zero
archived rows, `complete=True`, and does **not** fail. "There were no archived articles"
and "we could not tell" are different facts and are reported differently.

**A damaged scan never reports complete success** — asserted directly.

---

## 9. Controlled fixture results

A disposable tree with the five required cases plus two archive files and a divergent
in-archive duplicate. Nothing was written outside the tempdir, and no canonical event was
created.

```
ARCHIVE FIXTURE
  articles_2026-06.jsonl.gz    497 bytes  816fbe83f18377b2
  articles_2026-07.jsonl.gz    500 bytes  df155dcc3eca9613

A. DEFAULT SCAN (archive=None) — pre-T5 behaviour
  returned: 3 -> ['a-active', 'a-conflict', 'a-same']
  archive_available=False  complete=True
  every row provenance 'active': True

B. ARCHIVE-AWARE SCAN
  returned: 5
    a-active     source=active         title='Active only'          entities=['AAPL']
    a-arch       source=archive        title='Archived only'        entities=['MSFT']
    a-conflict   source=active+archive title='LIVE title'           entities=['AMZN']
    a-dup        source=archive        title='First copy'           entities=['TSLA']
    a-same       source=active+archive title='Same in both'         entities=['GOOG']

  report: activ 3, arhiva 5, utilizabile 5, 1 identice in ambele surse,
          1 CONFLICTE intre surse, 1 duplicate divergente, 1 fara entitati
  archive files seen/read     : 2/2
  archived-only made available: True
  identical duplicate counted once: True
  cross-source identical      : 1
  cross-source CONFLICTING    : 1
  archive-internal divergent  : 1
  missing entity links        : ['a-noent']
  conflicts reported:
    {'article_id': 'a-dup', 'kind': 'archive_vs_archive',
     'resolution': 'first archive record wins (sorted file order)'}
    {'article_id': 'a-conflict', 'kind': 'active_vs_archive',
     'resolution': 'active table wins (live authoritative row)'}
  conflict resolved to the LIVE row: 'LIVE title' (source=active+archive)

C. DETERMINISM — two scans agree
  same ids in same order: True

D. ARCHIVE FILES UNALTERED
  articles_2026-06.jsonl.gz  byte-identical: True
  articles_2026-07.jsonl.gz  byte-identical: True
  no new files: True
  ALL ARCHIVE FILES UNALTERED: True
```

Every §8 requirement of the brief is demonstrated: expected unique records; the
archived-only article made available; the identical duplicate not double-counted; the
conflicting duplicate reported; the entity-relationship limitation reported; and the
source archive unaltered.

---

## 10. Test results

### 10.1 Focused

```bash
PYTHONPATH=src python -m unittest tests.scripts.test_archive_aware_scanning
```

**`Ran 41 tests in 26.509s — OK`**

| Group | Tests | Brief's requirement |
|---|---|---|
| `DefaultBehaviourIsUnchanged` | 4 | (1)(14) pre-T5 path, CLI defaults, `limit`/`since` |
| `ArchiveAwareMode` | 5 | (2)(3) both sources, field preservation, path convention |
| `EntityRelationships` | 6 | (4)(10) table-sourced, classified absences, batching |
| `DuplicatesAndConflicts` | 7 | (5)(6)(7) identical, conflicting, multi-file order, repeat scans |
| `ArchiveAbsenceAndDamage` | 8 | (8)(9) missing/empty dir, malformed JSON, broken gzip, no silent success |
| `ProvenanceAndIntegrity` | 6 | (11)(12)(15) `_source` on every row, byte-equality, no DB write |
| `CompatibilityWithEarlierStages` | 5 | (13)(14) T4 defaults, T4 retention, reader API intact |

### 10.2 Existing populate, archive and earlier-stage suites

```bash
PYTHONPATH=src python -m unittest tests.scripts.test_populate_events \
  tests.data_access.test_article_archive tests.scripts.test_compute_features_archive \
  tests.scripts.test_event_retention tests.scripts.test_fuse_events \
  tests.events.test_canonical_identity_t4 \
  tests.data_access.test_canonical_identity_schema \
  tests.research.test_canonical_reference_integrity
```

**`Ran 290 tests in 78.335s — OK`**

### 10.3 Full regression, exactly as CI runs it

```bash
PYTHONPATH=src python -m unittest discover -s tests -t .
```

### 10.4 Full-suite result

Recorded verbatim from the process:

```
T5 suite start: 19:50:01
Ran 5846 tests in 784.321s
OK (skipped=1)

[exited with code 0]
```

| | |
|---|---|
| Started | **19:50:01** local |
| Ended | **~20:03:05** local |
| Duration | **784.321 s** (13 m 04 s) |
| **Tests** | **5,846** = 5,805 after T4 **+ 41** new |
| **Failures** | **0** |
| **Errors** | **0** |
| **Skipped** | **1** (optional dependencies installed locally; CI reports 154) |
| **Exit code** | **0** |

Programme arithmetic: 5,650 (CI baseline) → 5,701 (T2, +51) → 5,743 (T3, +42) →
5,805 (T4, +62) → **5,846 (T5, +41)**. Every step accounted for.

### 10.5 Timing note — the earlier slowdown has partly resolved

The T3 and T4 runs took 1197 s, 1216 s and 1243 s. This one took **784 s** with 41 *more*
tests and no test removed. That is a **~36 % drop with no change that could explain it**,
and it corroborates the conclusion in the T3 report: the slowdown was **environmental**,
not caused by any of these stages. The most likely cause named there — on-access
scanning of the 713 MB of database copies written during T1 — is consistent with a
transient that has since settled.

Durations here are still not comparable to CI, and nothing in T5 scales with the suite:
the archive is read in **one** streaming pass regardless of how many articles are wanted,
and entity links are fetched in batched queries rather than per article.

---

## 11. Archive-file integrity verification

| Check | Result |
|---|---|
| Fixture files hashed before and after scanning | **byte-identical** (§9 D) |
| Repeated scans | still byte-identical |
| New files created in the archive directory | **none** |
| Archive opened | **read mode only** (`gzip.open(path, "rt")`) |
| Append / rewrite / recompress / rename / move / delete | **none** |
| Extracted records written back | **never** |
| Real production archive | **untouched** — 35 files, none modified; directory mtime still 2026-11-01 |
| Tests depending on the real archive directory | **none** — every test builds its own `tempfile` directory |

No developer-specific absolute path appears in the implementation or the tests.

---

## 12. Compatibility with T2, T3 and T4

| Stage | Status | Evidence |
|---|---|---|
| **T2** schema | untouched | `canonical_identity_schema.py` 340 lines, its tests 663 — unchanged; 51 tests pass |
| **T3** audit | untouched | `audit_research_integrity.py` 981 lines, its tests 598 — unchanged; tests pass |
| **T4** identity default | **still `report_set`** | asserted in `CompatibilityWithEarlierStages` |
| **T4** retention invariant | still holds | cascade ∩ identity-evidence tables = ∅, asserted |
| `ArticleArchive` pre-T5 API | intact | `fetch` still returns the reduced feature shape; `records` is additive |

T5 generated no canonical event, created no alias or transition, and did not run
`fuse_events.py` or `populate_events.py` against any production database.

---

## 13. Limitations and risks

1. **The scan has never been run against the real archive.** It is exercised only on
   synthetic fixtures, by instruction. The production archive is 35 files / 55,525
   records, where `missing_entity_links` and conflict counts are unknown until T6 runs it
   deliberately.
2. **Reading an archived article proves nothing about historical identity.** T5 supplies
   inputs; whether a re-derived report reconstructs the *right* canonical event is T6's
   question, answered with T3's evidence and T4's hash verification.
3. **The 107 Tier-2 candidates were not reconstructed** and their archived articles were
   not even enumerated against the real archive.
4. **`missing_entity_links` is reported, not solved.** If a candidate's entity rows were
   deleted, T5 cannot recover them, and inferring them from text is forbidden.
5. **Active-wins is a policy choice.** It suits a live authoritative table; if a future
   case needs the archived version preferred, that is a new decision, not a code gap.
6. **Memory.** The scan holds one dict per distinct archived article. At 55,525 records
   that is acceptable; a far larger archive would want streaming extraction instead.
7. **No `--limit` / `--since` filtering is applied to archived records.** Both act on the
   active query only, so `--include-archived --limit 10` returns 10 active rows **plus
   every usable archived article**. Documented here rather than silently assumed; a
   deliberate T6 run should not rely on `--limit` to bound the archived population.
8. **The writer's duplicate incident is mitigated, not cured.** T5 counts and reports
   divergent copies; it does not de-duplicate the archive files, which would mean writing
   to them.
9. **TD-22 unchanged** — nothing runs the audit automatically.
10. **TD-27 unchanged** — `PRAGMA foreign_keys` still not enabled anywhere.

---

## 14. Confirmation: nothing operational was modified or run

| | Status |
|---|---|
| Operational / production database modified | **No.** Every test used a `tempfile` database. |
| `data/marketlens.db` | `0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a` — **unchanged** |
| `data/marketlens_corpus_v2.db` | `95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228` — **unchanged** |
| **Original archive `data/archives/`** | **unchanged** — 35 files, none modified, directory mtime 2026-11-01 |
| Preserved T1 backups | **unchanged** — not opened by T5 at all |
| `populate_events.py` run against production | **No** |
| `fuse_events.py` run | **No** |
| Historical canonical events generated or persisted | **No** |
| The 107 Tier-2 events reconstructed | **No** |
| Canonical identity backfilled | **No** |
| Aliases or transitions created for historical references | **No** |
| Canonical event ids remapped | **No** |
| Observations, event studies or signals re-linked | **No** |
| Features, labels, datasets or models rebuilt | **No** |
| `--identity-scheme fingerprint` activated | **No** — still `report_set` |
| Model, risk or trading gates | **No** — untouched |
| Paper or live trading | **No** |
| GitHub Actions dispatched, rerun, or schedules changed | **No** |
| Committed / pushed / reset / stashed / discarded | **No** |
| Reports, backups or evidence deleted or overwritten | **No** |
| T6 / T7 / T8 | **Not started** |

---

## 15. Acceptance criteria

| Criterion | Verdict | Evidence |
|---|---|---|
| Reads eligible articles from the active table | **PASS** | §5; `DefaultBehaviourIsUnchanged` matches the pre-T5 loader field by field |
| Reads archived articles using the actual format and path conventions | **PASS** | §2; `archive_dir_for` reused; `records()` reads the real JSONL shape |
| Archived records reach extraction without changing its meaning | **PASS** | same dict shape, same `entity_type='company'` filter, same `parse_ts` |
| Required fields and entity relationships preserved | **PASS** | §7; `test_required_fields_are_preserved`, 1,100-article batching test |
| Duplicates not silently doubled or arbitrarily replaced | **PASS** | §6; four cases, each counted and tested |
| Deterministic, independent of filesystem order | **PASS** | §5.2; sorted filenames; repeat-scan test on ids and provenance |
| Source provenance observable | **PASS** | §5.3; `_source` on every record, asserted non-empty |
| Exercisable on disposable databases and temp archives | **PASS** | §9, §11; every test self-contained |
| Default preserves existing production scan behaviour | **PASS** | §5.1; three default assertions incl. the parser |
| Activation mechanism and default documented | **PASS** | §5.1 |
| Read-only archive access | **PASS** | §11; byte-equality before/after, read mode only |
| Archive path resolution uses existing conventions | **PASS** | §2; `archive_dir_for` / `--archive-dir` |
| No hardcoded developer path; tests independent of the real archive | **PASS** | §11 |
| Explicit, tested duplicate and conflict policy | **PASS** | §6 |
| Parsing failure modes handled deliberately | **PASS** | §8; all ten listed conditions tested |
| Malformed data never reported as complete success | **PASS** | §8.2; `test_an_incomplete_scan_never_reports_complete_success` |
| Errors and skipped records counted and visible | **PASS** | `ScanReport`, 18 fields, printed by the CLI |
| Entity links from the authoritative source, not invented | **PASS** | §1.1, §7 |
| Missing entity relationships classified and reported | **PASS** | §7; `missing_entity_links` |
| T4 identity decisions still in force | **PASS** | §12; `report_set` default asserted |
| No historical recovery performed | **PASS** | §14 |
| T2/T3/T4 work preserved | **PASS** | §12 |
| Covered by tests | **PASS** | 41 focused + 290 existing |
| Report and append-only backlog update | **PASS** | this file; register appended |

---

*Prepared 2026-11-09. T5 of the TD-20 recovery programme, on branch `fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, with T2, T3 and T4 uncommitted and preserved. Source-reading capability only — no historical event was reconstructed, no operational database or archive was modified, and T6 remains unauthorized.*
