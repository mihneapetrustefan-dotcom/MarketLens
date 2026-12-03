# TD-20 T2 — canonical event identity lineage schema — 2026-11-04

**Status: COMPLETE.** Additive schema implemented, 51 new tests passing, full suite green
(**5,701 tests, OK**). **No production database was touched, no canonical id remapped, no
alias created, no observation re-linked.** T3 and T4 not started.

---

## 1. Scope and authorization

| | |
|---|---|
| Authorized | **T2 only** — additive canonical event alias/lineage schema |
| Approved design | **Design D** — fingerprint-anchored identity, unknown-time guard, explicit lineage |
| Approved direction | Tier-1 historical recovery, subject to the documented evidence conditions |
| **Not** authorized | T3, T4, any later stage; production migration; production deployment |

References: `CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md`,
`CORPUS_V2_PROVENANCE_VERIFICATION_2026_11_04.md`,
`CLEAN_ROWS_FEATURE_ATTRITION_DIAGNOSTIC_2026_11_04.md`.

T2 establishes **data structures only**. Nothing reads them yet.

---

## 2. Inspection findings that changed the design

Two findings came out of Part 1 and both changed what was built. Neither was in the
approved design, because neither was known when it was written.

### 2.1 Lifecycle metadata **cannot** live on `canonical_events`

The design said canonical lifecycle should be *"consistent with the existing `events`
lifecycle pattern"*. `events` carries `supersedes_event_id`, `version` and `status` as
inline columns, so mirroring that on `canonical_events` via the project's standard
`PRAGMA table_info`-guarded `ALTER TABLE ADD COLUMN` idiom was the obvious move.

**It would have been a silent data-loss bug.** `fuse_events.persist()` writes:

```python
INSERT OR REPLACE INTO canonical_events (… 17 named columns …) VALUES (?,?,…)
```

`REPLACE` is `DELETE` + `INSERT`, so **any column it does not name reverts to its
default**. Measured directly:

```
before re-fusion: ('ce-1', 'earnings', 'fp-1', 'superseded', 'ce-0')
after  re-fusion: ('ce-1', 'earnings', 'fp-1', 'active',     None)
lifecycle LOST by the next fusion run: True
```

Lifecycle written today would be gone after the next Wednesday refresh, with no error
and no log line. **So lifecycle lives in `canonical_event_identity`, keyed by
`canonical_event_id` and written separately** — re-fusing an event cannot erase what we
recorded about its identity. Kept as a regression test
(`PersistCannotEraseLineage`), because the next person will have the same obvious idea.

### 2.2 `PRIMARY KEY` cannot hold an expression

The duplicate-edge guard needs `COALESCE(new_canonical_event_id, '')`, because SQLite
treats each `NULL` in a composite key as distinct, so `(t, old, NULL)` could repeat.
SQLite rejects expressions in `PRIMARY KEY` and `UNIQUE` constraints:

```
expressions prohibited in PRIMARY KEY and UNIQUE constraints
```

A **unique expression index** (`ux_cea_edge`) does the job and closes the NULL hole.
Verified both ways, and the no-successor duplicate case is tested.

---

## 3. Decision: `cross_version_event_map` is **not** reused

**Decision: create a dedicated operational ledger. `cross_version_event_map` stays as
it is.**

It was considered seriously — its fields do look right (`relation`, `old_event_ids_json`,
`new_event_ids_json`, `fingerprint`, `note`), it is populated (1,054 rows), and the
provenance report showed it already handled a real id transition correctly. The brief
warned specifically against reusing it because the name and fields look similar, and on
inspection that warning holds. Three reasons:

1. **Wrong grain.** Its row is *"two corpus versions being compared"* —
   `old_corpus_version` and `new_corpus_version` are `NOT NULL`. An operational merge at
   runtime has no corpus-version pair, so every row would need a synthetic one.
2. **Not resolvable by index.** The id sets are JSON arrays. Answering *"what did this id
   become?"* means a full scan plus JSON parsing on every row. T4's resolver needs an
   index seek, in both directions.
3. **Not auditable in the required sense.** It records no reason, no evidence, no actor
   and no revert state. Design D requires every transition to carry why it happened and
   be reversible.

And a fourth, decisive reason: **overwriting its meaning would damage the F.7 lineage
record.** `CORPUS_V2_PROVENANCE_VERIFICATION_2026_11_04.md` shows that table is
load-bearing evidence for Tier-1 recovery — it is what explains all 12 Sep-11-only ids.
Repurposing it to save one table would compromise the evidence the recovery depends on.

**`event_corrections` was also considered and rejected:** it is keyed on
`events.event_id` (a **report**), and its grain is one field's old/new value. An identity
transition is neither report-level nor field-level. It stays for what it is.

**No duplicate mechanism is introduced:** `cross_version_event_map` remains the
historical corpus-comparison record; the new tables are the operational ledger. Their
grains do not overlap.

---

## 4. Schema design

Three new tables in `src/data_access/canonical_identity_schema.py`
(`SCHEMA_VERSION = "25.9I-TD20.T2"`).

### 4.1 `canonical_event_identity` — lifecycle, one row per id ever issued

| Column | Purpose |
|---|---|
| `canonical_event_id` **PK** | the id |
| `identity_basis` | `fingerprint` \| `report_set` \| `unresolved` — how it was derived |
| `fingerprint` | the Design-D anchor |
| `resolution_state` | `resolved` \| `unresolved_unknown_time` \| `unresolved_other` |
| `unresolved_reason` | why it is unresolved; required when it is |
| `event_time_known` | 0/1 — the guard's input |
| `status` | `active` \| `superseded` \| `merged` \| `split` \| `retired` — mirrors `events.status` |
| `supersedes_canonical_event_id` | mirrors `events.supersedes_event_id` |
| `version` | mirrors `events.version` |
| `first_seen_at`, `updated_at`, `code_commit`, `note` | traceability |

`report_set` exists so every id issued **before** Design D can be described honestly
rather than back-labelled as fingerprint-anchored.

### 4.2 `canonical_event_transitions` — the header, one row per transition

`transition_id` **PK**, `transition_type`, `state`, `reason` (**required, non-empty**),
`evidence_json`, `fingerprint`, `recorded_at`, `recorded_by`, `code_commit`,
`source_context`, `reverted_at`, `reverted_by`, `revert_reason`.

Types: **`merge`, `split`, `supersession`, `identity_correction`, `rename`.**
States: `proposed`, `applied`, `reverted`.

`rename` is kept distinct from `identity_correction` on evidence: F.7 produced **12**
events that are the *same occurrence* (identical fingerprint) under a different id.
Calling that a correction would assert the first id was wrong, which it was not.

### 4.3 `canonical_event_aliases` — the lineage edges

One row per `(old → new)` pair, grouped by `transition_id`:

```
merge   N rows, distinct old, same new,     one transition
split   N rows, same old,     distinct new, one transition
```

**No JSON arrays, no one-to-one assumption.** Both directions are indexed, so forward
and reverse resolution are index seeks. `new_canonical_event_id` is **nullable on
purpose**: a retirement or an explicitly unresolved outcome has a predecessor and no
successor, and recording that is honest — forcing a successor would mean inventing one.

### 4.4 The invariants, enforced in the schema

CHECK constraints are used more here than elsewhere in the data-access layer, which
validates JSON in Python and declares one CHECK repo-wide. **The departure is deliberate
and narrow:** these tables encode the safeguards Design D rests on, and an invariant
enforced only by its caller is one a future caller will break. Every CHECK rejects a
state that is *meaningless*, never one that is merely unusual.

| Invariant | Rejects |
|---|---|
| **The unknown-time guard** | `identity_basis='fingerprint'` with `event_time_known=0` |
| Unresolved means unresolved | `resolution_state`/`identity_basis` disagreeing |
| Unresolved is a stated position | unresolved with an empty `unresolved_reason` |
| Unknown-time state means it | `unresolved_unknown_time` with `event_time_known=1` |
| No silent transitions | empty `reason` |
| A revert is auditable | `state='reverted'` without `reverted_at` or `revert_reason` |
| No self-reference | `supersedes` = self; `new` = `old` |
| No duplicate edges | the same `(transition, old, new)` twice, **including `NULL` new** |
| Vocabularies | any value outside the declared tuples |
| Sane version | `version < 1` |

**The guard is the one that matters most.** `_time_bucket(None)` returns the literal
`"unknown"`, collapsing every unknown-time event of one type and entity set into a single
bucket. Measured across three corpora (1,774 canonical events): collision rate
0.34–0.38 %, and **every colliding event is an `earnings` row with a NULL `event_time`**.
The schema now makes a fingerprint-anchored identity with unknown time **unrepresentable**
— so a missing event cannot be replaced with a guessed one by accident.

A `FOREIGN KEY` from edges to transitions is declared — which TD-27 asks for, and which
no other fusion/research table has. **Caveat, tested and documented:** it enforces only
under `PRAGMA foreign_keys = ON`, and that pragma is a **no-op inside a transaction**, so
a caller who sets it mid-transaction will wrongly believe it took effect.

---

## 5. Migration behaviour

**Initialization *is* the migration.** All three tables are new, so
`CREATE TABLE IF NOT EXISTS` covers the empty database and the existing-canonical-events
database identically. **No `ALTER TABLE` on any existing table**, by the §2.1 finding.

| Property | Status |
|---|---|
| Additive | ✅ three new tables; no existing table altered |
| Idempotent | ✅ every statement `IF NOT EXISTS`; `sqlite_master` byte-identical after re-runs |
| Safe on an empty database | ✅ tested |
| Safe with existing canonical events | ✅ tested, full-row equality |
| Deletes or rewrites canonical rows | ❌ none |
| Remaps any id | ❌ none |
| Creates an alias automatically | ❌ none — all three tables are empty after migration |
| Merges on fingerprint automatically | ❌ none |
| Any consumer resolving aliases | ❌ none |

Wiring: `initialize_canonical_identity_schema(conn)` is called at the end of
`initialize_fusion_schema`, so every existing caller gets the tables with no second step.
`migrate_canonical_identity_schema` is exposed as an alias of the initializer, so callers
that talk about migrating read naturally and a future non-additive step has an obvious
home.

---

## 6. Test results and exact commands

### 6.1 Targeted

```bash
python -m unittest tests.data_access.test_canonical_identity_schema -v
```

**`Ran 51 tests in 0.086s — OK`**

| Group | Tests | Covers |
|---|---|---|
| `FreshInitialization` | 5 | tables, all 9 indexes, `fusion_schema` wiring, version |
| `Idempotency` | 3 | repeat runs; `sqlite_master` identical; rows preserved |
| `MigrationOverExistingCanonicalEvents` | 7 | pre-T2 fixture guard, full-row equality, columns unaltered, no auto-alias |
| `PersistCannotEraseLineage` | 1 | the §2.1 regression |
| `UnknownTimeGuard` | 11 | the guard, unresolved states, legacy basis, enum rejection |
| `MergeAndSplitLineage` | 6 | merge, split, both-direction resolution, no-successor, evidence |
| `InvalidTransitionRejection` | 11 | duplicates incl. the NULL hole, self-alias, empty reason, FK |
| `RevertAndRollback` | 7 | revert audit trail, rollback scope, idempotency, re-apply |

### 6.2 Directly affected modules

```bash
python -m unittest tests.data_access.test_repositories tests.scripts.test_fuse_events \
  tests.scripts.test_event_retention tests.scripts.test_build_event_studies \
  tests.scripts.test_build_research_observations tests.scripts.test_compute_features
```

**`Ran 124 tests — OK`** (with `tests.data_access.test_schema` in the same invocation it
reports one loader error; see §6.4 — pre-existing, path-related, not a failure).

### 6.3 Full regression, exactly as CI runs it

```bash
PYTHONPATH=src python -m unittest discover -s tests -t .
```

**`Ran 5701 tests in 474.460s — OK (skipped=1)`**

**5,701 = the 5,650 CI baseline + the 51 new tests.** Zero failures, zero errors. The
skip count differs from CI's 154 because optional dependencies (`pandas`, `feedparser`)
are installed locally.

```bash
PYTHONPATH=src python src/check_registry_collisions.py
```

**`OK — 389 companii verificate, fără coliziuni blocante.`** (exit 0)

### 6.4 Two pre-existing local-environment notes, neither a code failure

- `tests/data_access/test_schema.py:19` does a bare
  `from recommendation_log import RecommendationLog`, which needs `src/` on `sys.path`.
  It fails when that module is addressed directly without `PYTHONPATH=src`, and passes
  under CI's invocation. **Unrelated to T2** — that file does not import
  `fusion_schema`, and it passes in §6.3.
- `check_registry_collisions.py` raised `UnicodeEncodeError` on `ă` under the Windows
  **cp1252 console**, not in the check itself. With `PYTHONIOENCODING=utf-8` it exits 0,
  as above. Pre-existing and environmental.

---

## 7. Existing ID preservation evidence

### 7.1 By test

`MigrationOverExistingCanonicalEvents` builds a genuinely pre-T2 database (fusion schema,
then the T2 tables dropped — with a guard test asserting they really are absent,
otherwise the migration test would prove nothing), seeds three canonical events plus a
report link, and asserts after migration:

| Assertion | Result |
|---|---|
| `SELECT * FROM canonical_events` identical before/after | ✅ full-row equality, not row counts |
| `SELECT * FROM canonical_event_reports` identical | ✅ |
| `PRAGMA table_info(canonical_events)` column list identical | ✅ |
| All three new tables empty | ✅ no auto-alias, no auto-merge |
| Idempotent over existing events | ✅ |

### 7.2 By scope

The 137 production canonical ids were **not touched, read for modification, or
remapped**. T2 ran against in-memory test databases only. The production database and
both snapshots are byte-identical to before this task:

| File | SHA-256 | State |
|---|---|---|
| `data/marketlens_corpus_v2.db` | `95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228` | unchanged |
| `data/marketlens.db` | `0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a` | unchanged |

No `-wal` or `-shm` side-car exists beside any database, so none was opened writable.

---

## 8. Rollback procedure

**Tested, not merely described.** `rollback_canonical_identity_schema(conn)` executes:

```sql
DROP TABLE IF EXISTS canonical_event_aliases;        -- child first
DROP TABLE IF EXISTS canonical_event_transitions;
DROP TABLE IF EXISTS canonical_event_identity;
```

Child-first ordering keeps the declared foreign key satisfied even with
`PRAGMA foreign_keys = ON`.

| Property | Tested |
|---|---|
| Removes exactly the three T2 tables | ✅ |
| Leaves `canonical_events`, `canonical_event_reports`, `fusion_decisions` intact | ✅ |
| `canonical_events` rows unchanged across rollback | ✅ full-row equality |
| Idempotent | ✅ |
| Schema re-appliable afterwards | ✅ |
| `ROLLBACK_STATEMENTS` names no other table | ✅ asserted against a forbidden list |

**At the end of T2 these tables hold no data**, so rollback is lossless by construction.
To also undo the wiring, revert the 11 added lines in `src/data_access/fusion_schema.py`.

---

## 9. Files changed

| File | Change |
|---|---|
| `src/data_access/canonical_identity_schema.py` | **new**, 340 lines — the three tables, vocabularies, rollback |
| `tests/data_access/test_canonical_identity_schema.py` | **new**, 663 lines, 51 tests |
| `src/data_access/fusion_schema.py` | **+11 lines** — one import, one call, with a comment |
| `docs/TD20_T2_…_2026_11_04.md` | **new** — this report |
| `docs/TECHNICAL_DEBT_REGISTER.md` | appended |

`git diff --stat` on code: **`src/data_access/fusion_schema.py | 11 +`** — one file, 11
insertions, 0 deletions. No schema, migration, workflow or other test file was modified.

**Not committed.** The changes sit in the working tree on branch
`fix-historical-retention` (HEAD `f224abc`). Committing was not requested, and T2's
authorization covers implementation, not any production deployment.

---

## 10. Confirmation: nothing out of scope was done

| Out-of-scope item | Status |
|---|---|
| Replace `canonical_id_for(report_ids)` | **not touched** |
| Change the fingerprint identity formula | **not touched** |
| Remap any of the 137 production canonical ids | **none remapped** |
| Insert alias or lineage records for historical events | **none inserted — all three tables empty** |
| Re-derive historical events | **not done** |
| Re-link the 1,166 orphaned observations | **not done** |
| Modify `research_observations`, `event_studies`, `signals` | **not touched** |
| Change feature computation or `_clean_rows` | **not touched** |
| Change model qualification gates or thresholds | **not touched** |
| Execute the production pipeline | **not run** |
| Dispatch or rerun GitHub Actions | **none** |
| Modify any production database or backup | **none — hashes in §7.2 prove it** |
| Begin T3, T4 or any later stage | **not started** |

**No consumer resolves aliases.** The only production code change is 11 lines that create
empty tables.

---

## 11. Acceptance criteria

| # | Criterion | Evidence |
|---|---|---|
| 1 | Schema in the appropriate path | `src/data_access/canonical_identity_schema.py`, wired into `initialize_fusion_schema` |
| 2 | Existing ids and records unchanged | §7 — full-row equality; production hashes unchanged |
| 3 | Fresh init and migration idempotent | §6.1 — `sqlite_master` byte-identical after re-runs |
| 4 | Merge/split lineage without loss | §4.3, §6.1 — both shapes round-trip; both directions indexed |
| 5 | Unknown-time events stay unresolved | §4.4 — enforced by CHECK; 11 guard tests |
| 6 | Tests demonstrate the invariants | 51 new tests; 5,701 total, OK |
| 7 | Rollback documented and tested | §8 — 6 rollback tests |
| 8 | No historical recovery or production change | §10, §7.2 |

**All eight met.**

---

## 12. Remaining work and dependencies

| Task | Status | Depends on |
|---|---|---|
| T1 preserve evidence | **done** 2026-11-04 (same-volume caveat stands — TD-21) |
| **T2 lineage schema** | **done — this report** | |
| T3 referential-integrity audit checks | not started | T2 tables exist ✅ |
| T4 stable identity in `fuse_events` + retention | not started | T2 ✅; **owner approval** |
| T5 archive-aware scan path | not started | tier 2 only |
| T6 historical reconstruction into a new file | not started | T4, T5 |
| T7 rebuild studies and features in that file | not started | T6 |
| T8 independent verification | not started | T7 |

**What T3 and T4 will need from T2, and what is deliberately absent:**

- **No writer API exists yet.** T2 is tables and constraints; there is no
  `record_transition()` helper. T4 should add one, so the CHECK constraints are a backstop
  rather than the only validation.
- **No resolver exists yet.** The indexes for it are in place; the resolution semantics —
  particularly chained transitions, and what a resolver should return for a `reverted`
  transition — are a T4 decision.
- **The backfill of `canonical_event_identity` for the 137 live ids is not done**, by
  design: it would be an identity assertion, which T2 is not authorized to make. Each
  would land as `identity_basis='report_set'`.
- **`PRAGMA foreign_keys = ON` is not enabled anywhere.** The FK is declared and tested,
  but enforcement is the caller's; turning it on globally would change behaviour for
  every other table and belongs with TD-27, not T2.
- **The evidence conditions from the provenance report still bind T6**: import only ids
  production references; accept only hash-re-deriving memberships; prefer snapshot
  membership over production `fusion_decisions`; flag the 10 weakly-corroborated ids.

**Stopping here. T3 and T4 await explicit owner approval.**

---

*Prepared 2026-11-04. T2 of the TD-20 recovery programme, on branch `fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`. Schema and tests only — no production database, canonical id or observation was modified.*
