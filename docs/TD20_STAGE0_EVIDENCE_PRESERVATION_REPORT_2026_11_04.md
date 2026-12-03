# TD-20 Stage 0 — historical recovery evidence preservation — 2026-11-04

**Scope:** Stage 0 only, from
`docs/CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md` §7.1. Additive copying
and export. **No original file was modified or moved. No database was written. Nothing
was deleted or overwritten. Stages 1–7 were not begun.**

---

## 1. Result

| | |
|---|---|
| **Status** | **COMPLETE — all five required operations succeeded** |
| Files preserved | 3 databases + 2 export files, all new |
| Byte-for-byte verification | **3 of 3 identical** (hash **and** `cmp`) |
| Originals modified | **none** — hashes *and* nanosecond mtimes unchanged |
| Existing backups overwritten | **none** — all 3 prior files untouched |
| `fusion_decisions` rows exported | **1,676 of 1,676** |
| Failed checks | **none** |
| **Caveat that matters** | **same physical volume — see §7.1. This is not yet a disaster-recovery backup.** |

The evidence protecting **88.8 %** of the orphaned research record is now duplicated
outside the repository working tree, and the run #19 production database — previously
held only in a session temp directory that is routinely cleaned — is preserved.

---

## 2. Source files

Hashes computed **before** any copy was made.

| # | Source path | Size (bytes) | SHA-256 | mtime |
|---|---|---|---|---|
| 1 | `data/marketlens_corpus_v2.db` | 205,807,616 | `95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228` | 2026-10-04 19:55:38.606761900 +0300 |
| 2 | `data/marketlens.db` | 195,997,696 | `0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a` | 2026-09-11 11:21:54.585329900 +0300 |
| 3 | run #19 production copy (session scratchpad) | 311,365,632 | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` | 2026-11-04 12:23 |

Both local sources were located exactly where the design report said, with the sizes and
dates it recorded. **Neither was ambiguous or missing; no substitution was made.**

---

## 3. Destination files

Date-stamped names; **none existed beforehand** (pre-flight asserted non-existence and
`cp -n` was used, so an overwrite was impossible by two independent means).

| # | Destination (in `C:\Users\GeorgetaS\Documents\MarketLensBackups\`) | Size (bytes) | SHA-256 |
|---|---|---|---|
| 1 | `marketlens-corpus-v2-snapshot-2026-10-04-preserved-2026-11-04.db` | 205,807,616 | `95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228` |
| 2 | `marketlens-local-snapshot-2026-09-11-preserved-2026-11-04.db` | 195,997,696 | `0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a` |
| 3 | `marketlens-db-latest-run19-41799034857-2026-11-04.db` | 311,365,632 | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` |
| 4 | `fusion_decisions-run19-41799034857-2026-11-04.jsonl` | 544,688 | `86c74d01f67fa11ed2a26f034c7cb4f568b0cfbcc6faf12a47abddfee3c2c806` |
| 5 | `fusion_decisions-run19-41799034857-2026-11-04.csv` | 303,471 | `f99a90bc6ebde6c5cfaa59c337999692dd220c0b7c89049d4e807b0af2fc515a` |

The filename of #3 embeds the run id so provenance survives the filename alone.

---

## 4. Byte-equality verification

Three independent checks, all passing:

| Check | corpus_v2 | Sep-11 | run #19 |
|---|---|---|---|
| Size equal | ✅ 205,807,616 | ✅ 195,997,696 | ✅ 311,365,632 |
| SHA-256 equal | ✅ `95179ed1…` | ✅ `0b14ab83…` | ✅ `f514c2b0…` |
| `cmp` byte-for-byte | ✅ **IDENTICAL** | ✅ **IDENTICAL** | ✅ **IDENTICAL** |

### 4.1 Originals re-verified *after* copying

| Source | SHA-256 after | Match | mtime after | Match |
|---|---|---|---|---|
| `data/marketlens_corpus_v2.db` | `95179ed1…` | ✅ | 2026-10-04 19:55:38.606761900 | ✅ |
| `data/marketlens.db` | `0b14ab83…` | ✅ | 2026-09-11 11:21:54.585329900 | ✅ |
| run #19 production copy | `f514c2b0…` | ✅ | — | ✅ |

Unchanged content **and** unchanged modification time to the nanosecond. The reads did
not touch the files.

### 4.2 The copies are usable evidence, not just matching bytes

Each copy was opened **read-only** and checked:

| Copy | `PRAGMA quick_check` | `canonical_events` | `fusion_decisions` |
|---|---|---|---|
| corpus_v2 | **ok** | **1,056** | 1,541 |
| Sep-11 | **ok** | **581** | 846 |
| run #19 | **ok** | **137** | **1,676** |

Row counts match the design report exactly. Byte equality proves fidelity; this proves
fitness.

---

## 5. Production database provenance

| | |
|---|---|
| Pipeline | `pipeline.yml` run **#19** |
| Run ID | **`41799034857`** |
| Commit | `9c94289efe9d68f934dc195c6acebc1de88b56b4` |
| Trigger / attempt | `schedule`, attempt 1 |
| Run window | 2026-11-04T08:22:45Z → 08:25:12Z |
| Origin | GitHub release `db-latest`, asset `marketlens.db`, asset id `708795053`, `updated_at` **2026-11-04T08:25:05Z** — inside the run window |
| **Expected SHA-256** | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` |
| **Observed SHA-256** | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` |
| **Verdict** | **MATCH — provenance verified before the export was allowed to proceed** |

The export script asserts the hash and **aborts** on mismatch, so the export cannot have
been taken from any other database.

### 5.1 It was not already safely preserved

The backup directory's newest pre-existing file was
`marketlens-db-latest-after-sunday-2026-11-01.db` (310,513,664 bytes, Nov 1) — the
**Nov 1** state, which predates the retention repair's first production run. Run #19's
database existed only as the session-scratchpad copy retrieved earlier today, in a
temp directory subject to routine cleanup. **It is now preserved.**

---

## 6. `fusion_decisions` export

The table matters because it is the **only production-side record of the lost event
lineage**, and it survives only because `delete_canonical_events` omits it from its
six-table cascade — an accident, not a design (TD-20).

| | |
|---|---|
| Source database | run #19 copy, SHA-256 `f514c2b0…` (asserted before export) |
| Opened | `file:…?mode=ro` — read-only URI |
| **Rows exported** | **1,676 — matches the expected 1,676 exactly** |
| Columns | **9** |
| Ordering | `ORDER BY decision_id` (deterministic, so the export is reproducible) |
| Authoritative format | **JSONL** |
| Convenience format | CSV (header row + 1,676 data rows) |
| Source hash after export | `f514c2b0…` — **unchanged** |

### 6.1 Columns

| Column | Declared type |
|---|---|
| `decision_id` | TEXT |
| `report_id` | TEXT |
| `canonical_event_id` | TEXT |
| `state` | TEXT |
| `score` | REAL |
| `method` | TEXT |
| `reason` | TEXT |
| `candidate_count` | INTEGER |
| `decided_at` | TEXT |

### 6.2 Content characteristics

| | |
|---|---|
| Distinct `decision_id` | **1,676** (1:1 with rows, as `decision_id_for(report_id)` implies) |
| Distinct `report_id` | **1,676** |
| Distinct `canonical_event_id` | **1,290** |
| **NULLs, any column** | **0** |

Because no column contains a NULL, the CSV is **fully faithful** here as well. JSONL is
still designated authoritative: it preserves SQL NULL structurally, so a future
re-export cannot silently conflate NULL with the empty string.

### 6.3 Export integrity

| Check | Result |
|---|---|
| JSONL round-trip vs. the query result, field by field | **identical** |
| JSONL line count | 1,676 |
| Destination pre-existence | asserted absent; export would have aborted |

### 6.4 Fitness check — the export carries the lineage on its own

Re-derived **from the export file alone**, with no database access for the grouping:

| Measurement | From the export | Design report |
|---|---|---|
| Canonical groups reconstructed | 1,290 | 1,290 |
| Dangling ids with lineage present | **1,153** of 1,166 | 1,153 |
| Of those, membership **hash-proven** | **1,033** | 1,033 |
| Control — live events re-derive | **137 of 137** | 137/137 |

**The lineage survives independently of the database.** If every copy of the production
database were lost, this 544 KB file would still carry the recoverable identity for
1,153 canonical events, 1,033 of them cryptographically proven.

---

## 7. Failed checks, caveats and limitations

### 7.1 The same-volume caveat — stated prominently, as instructed

Source and destination both resolve to filesystem **`C:`**:

```
C:   124G   115G used   9.0G avail   93%   /c
```

**This is a copy, not an independent disaster-recovery backup.** It protects against
accidental deletion, an in-place overwrite by a pipeline run, and session-temp cleanup.
It does **not** protect against drive failure, controller failure, filesystem
corruption, ransomware, or loss of the machine — the exact scenarios TD-21 is about.

**TD-21 is therefore reduced, not closed.** To close it, at least the two local
snapshots (402 MB) and the 544 KB export must reach a **different physical device or
off-machine location**. That copy is outside this task's scope and was not performed.

### 7.2 Disk pressure

The volume is at **93 %** with **9.0 GB** free, having absorbed 713 MB of copies. Six
database files totalling ~1.6 GB now sit in the backup directory. Retention of the three
older `db-latest` backups is worth a decision — **not taken here**, as this task
forbids deletion.

### 7.3 Provenance limitation carried forward

`marketlens_corpus_v2.db` is a **prior phase's recovery artefact**
(`scripts/recover_historical_corpus.py`), not a direct pipeline output. Its internal
consistency is proven (1,056/1,056 memberships re-derive their ids), but **that it
descends from the same production lineage is not proven**. Preservation does not resolve
this; it must be confirmed against `docs/PHASE_25_9I_F7_ARCHITECTURE.md` before any
import decision (design report §9.2, decision 7).

### 7.4 No failures

No file was missing, ambiguous, or failed verification. No part of the task was skipped
or substituted. Every hash comparison, `cmp` run, row count and round-trip check
passed on the first attempt.

---

## 8. Explicit statement: no original data was modified

- **No original file was modified, moved, renamed or deleted.** Both local sources
  retain their original content hash **and** their original nanosecond mtime (§4.1).
- **No existing backup was overwritten.** The three pre-existing files
  (`…2026-10-31.db`, `…after-manual-run-2026-10-31.db`,
  `…after-sunday-2026-11-01.db`) are untouched with their original timestamps. All five
  new files are new names; non-existence was asserted before writing and `cp -n` was
  used.
- **No database was written.** All databases were opened `file:…?mode=ro`. No
  `INSERT`/`UPDATE`/`DELETE`/`CREATE` was issued, and no `-wal` or `-shm` side-car
  exists beside any database.
- **No code, schema, migration, workflow or test was changed.**
  `git diff -- src scripts tests .github` is empty; the only modified tracked file is
  `docs/TECHNICAL_DEBT_REGISTER.md` (appended).
- **No pipeline was run and no workflow dispatched.**
- **No event was re-derived, no observation re-linked, no identifier altered.**
- **No credential or token was used, printed or persisted.** The release metadata read
  earlier was anonymous against a public repository.
- **Stages 1–7 were not begun.** No schema change, no identity implementation, no
  historical recovery.

---

## 9. Preserved evidence inventory

| Evidence | Protects | Location |
|---|---|---|
| corpus_v2 snapshot (1,056 canonical events, 1,541 reports + membership) | **tier 1 — 1,023 of 1,035 orphaned observations** | backup dir + original |
| Sep-11 snapshot (581 canonical events, 846 reports + membership) | tier 1 — the remaining 12, plus corroboration | backup dir + original |
| run #19 production DB | the audited baseline; `event_studies`, labels, observations | backup dir + scratchpad |
| `fusion_decisions` JSONL/CSV (1,676 rows) | **tier 2 — 107 observations; 1,153 ids of lineage** | backup dir |

**Stage 0's objective is met: no further pipeline run can destroy the evidence the
proposed recovery depends on** — subject to the single-volume caveat in §7.1.

---

## 10. Recommended next action — not performed

**Copy the two snapshots (402 MB) and the `fusion_decisions` export (544 KB) to a
different physical device or off-machine location.** That is what actually closes
TD-21; everything done here is same-volume.

Then, separately: **the architecture decision in
`CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md` §9.1** (adopt Design D?).
Tasks T2–T8 remain unstarted and each needs its own approval. **Stopping here.**

---

*Prepared 2026-11-04. Stage 0 of the TD-20 recovery programme. Production evidence: `db-latest` asset SHA-256 `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d`, from `pipeline.yml` run #19 (`41799034857`) on commit `9c94289efe9d68f934dc195c6acebc1de88b56b4`. Additive preservation only — no implementation, no recovery.*
