# TD-20 T6B — isolated historical recovery database — 2026-11-09

**Status: COMPLETE.** The reconstructed database exists at the approved isolated path,
holds **exactly the 1,129 approved canonical events** with their **original ids**, and
**0 candidates were quarantined**. All four preserved sources and all 35 archive files
are byte-identical after the build. No production database, workflow, observation, study,
signal, feature, label or model was touched. **T7 and T8 have not started.**

| | |
|---|---|
| **Final database** | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_recovered_v3_2026-11-09.db` |
| **Size** | **7,503,872 bytes (7.16 MB)** |
| **SHA-256** | **`4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6`** |
| Recovery run | `rec-6960bf0c10144da3`, status **`complete`** |
| Duration | 49.4 s (2026-11-09T18:40:24.983Z → 18:41:09.481Z) |
| Code commit | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Quarantined | **0** |

---

## 1. Executive summary

The build ran once, end to end, and passed every acceptance check on the first pass.

| Check | Result |
|---|---|
| Canonical events imported | **1,129** (1,025 Tier-1 + 104 Tier-2) |
| Original ids preserved and re-verified by the legacy formula | **1,129 / 1,129** |
| Membership edges | **1,670**, every one matching the manifest |
| Event report records | **1,511**, every one with evidence |
| Identity registry rows, all `report_set`, active, resolved | **1,129** |
| Aliases / transitions created | **0 / 0** — a recovered id *is* the original id |
| Quarantined candidates | **0** |
| Observations / studies / signals / features / labels written | **0** — those tables do not exist in the file |
| `PRAGMA integrity_check` | **ok** |
| Source hashes after the build | **4 / 4 unchanged**; 35 / 35 archive files unchanged |

Three findings are worth stating up front because they change what the artifact may be
claimed to prove.

1. **Tier-2 re-derivation is corroborated, not merely asserted.** For the 159 of 168
   Tier-2 reports that also survive in a preserved snapshot, the re-derived extraction
   output is **identical to the preserved copy on all seven identity fields**
   (`event_type`, `category`, `subtype`, `title`, `event_time`, `publication_time`,
   `fingerprint`) — **159 / 159**. The remaining 9 exist in no snapshot and rest on
   extraction alone.
2. **The two preserved snapshots are not byte-identical, so some payload fields have no
   independently verified historical value.** Of the 846 reports present in both, **846
   differ** — always and only in `detection_time`, `confidence_json`, `confidence_score`
   and `created_at`. Of the 569 Tier-1 canonical rows present in both, **569 differ** —
   in `quality_confidence`, sometimes `attributes_json`. corpus_v2 was chosen as donor
   and those fields are recorded as **preserved from the chosen snapshot but not
   independently verified** (§9).
3. **159 report ids belong to two recovered canonical events each.** That is the TD-20
   identity instability itself, recovered as history rather than flattened (§6.4). It is
   not a membership conflict and was not treated as one.

---

## 2. Owner authorization and exact scope

Authorized: **T6B only** — creation of one new, isolated reconstructed SQLite database
containing the 1,129 eligible historical canonical events established by T6A.

T6A is treated as the binding recovery specification. **Eligibility was not recalculated
under different assumptions and no classification was altered.** The manifest's census
was read, asserted against T6A's published figures, and used as given:

| Classification | Manifest | Imported |
|---|---:|---:|
| `ELIGIBLE_T1` | 1,025 | **1,025** |
| `ELIGIBLE_T2` | 104 | **104** |
| `DEFERRED_WEAK_CORROBORATION` | 10 | 0 |
| `UNRESOLVED_PARTIAL_MEMBERSHIP` | 20 | 0 |
| `UNRESOLVED_NO_IDENTITY_EVIDENCE` | 4 | 0 |
| `BLOCKED_MISSING_SOURCE` | 3 | 0 |
| **TOTAL** | **1,166** | **1,129 imported, 37 excluded** |

Also excluded and asserted absent: the **33 snapshot ids production does not reference**.
No deferred, unresolved or blocked candidate was promoted, and none was substituted for
another.

Not done, as instructed: no production or `db-latest` replacement, no upload, no config
change, no re-linking of observations / studies / signals, no pipeline job, no workflow
dispatch, no deployment, no commit or push, no `--identity-scheme fingerprint`.

---

## 3. Source filenames, hashes and read-only verification

The brief's names were resolved to the actual preserved files through the T1 and T6A
reports and **verified by hash before any file was opened**:

| Role | Actual preserved file | SHA-256 | Before | After |
|---|---|---|---|---|
| corpus_v2 snapshot | `marketlens-corpus-v2-snapshot-2026-10-04-preserved-2026-11-04.db` | `95179ed1…4228` | **MATCH** | **UNCHANGED** |
| Sep-11 snapshot | `marketlens-local-snapshot-2026-09-11-preserved-2026-11-04.db` | `0b14ab83…9f5a` | **MATCH** | **UNCHANGED** |
| run #19 production | `marketlens-db-latest-run19-41799034857-2026-11-04.db` | `f514c2b0…755d` | **MATCH** | **UNCHANGED** |
| `fusion_decisions` export | `fusion_decisions-run19-41799034857-2026-11-04.jsonl` | `86c74d01…c806` | **MATCH** | **UNCHANGED** |
| T6A manifest | `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` | `819a78c0…9426` | **MATCH** | **UNCHANGED** |

```
95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228  corpus_v2 snapshot
0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a  Sep-11 snapshot
f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d  run #19 production
86c74d01f67fa11ed2a26f034c7cb4f568b0cfbcc6faf12a47abddfee3c2c806  fusion_decisions export
819a78c0b7fd8a85b7a2f7872f4461a4e0904b44dcff7ae737864547dce99426  T6A candidate manifest
```

The manifest hash was checked **first**; a mismatch would have stopped the run before any
database was created.

**All 35 archive files** were additionally verified against the per-file digests T6A
recorded in the manifest — **35 / 35 match** before the build and **0 changed** after.

| Read-only discipline | Status |
|---|---|
| Every input opened `file:…?mode=ro` | yes — corpus_v2, Sep-11, run #19 |
| `fusion_decisions` export and archive read as files | yes, read mode only |
| Input opened writable, migrated, or schema-initialized | **never** |
| `INSERT`/`UPDATE`/`DELETE`/`REPLACE`/`CREATE`/`ALTER`/`DROP` against an input | **none** |
| `-wal` / `-shm` sidecar beside any source | **0**, checked in both `MarketLensBackups` and `data/` after the build |
| Copy of a large preserved database made on C: | **none** — read in place |
| Archive file appended, rewritten, recompressed, renamed, moved or deleted | **none** |

---

## 4. Destination path and pre-flight

| Pre-flight check | Result |
|---|---|
| Parent directory outside the original db dir, archive dir and T1 backup dir | **yes** (asserted against all three) |
| Parent directory existed beforehand | **no** — `MarketLensRecovery` was created by this run |
| Final output already exists | **no** — a refusal condition, checked first |
| Temporary build file already exists | **no** — also a refusal condition |
| Free space | **10.58 GB**, against a 25 MB reserve → OK |

Built as `marketlens_recovered_v3_2026-11-09.building.db` in the destination directory,
never under the final name. **The destination directory now contains exactly one file** —
the finalized database. No temporary file, no sidecar, no extra copy.

### 4.1 Finalization sequence, as executed

1. Build and populate the temporary database. Journal mode `delete`, so no WAL was ever
   created; `PRAGMA wal_checkpoint(TRUNCATE)` was issued anyway and the absence of
   `-wal`/`-shm` asserted after close.
2. `PRAGMA integrity_check` → **ok**; `PRAGMA foreign_key_check` → **0 rows**.
3. Close every connection — the build handle and all three read-only inputs.
4. **Reopen read-only and re-run the reconciliation**: counts, id set equality,
   1,129 / 1,129 re-derivations, 1,129 `report_set` identity rows, integrity → **PASS**.
5. SHA-256 of the temporary file: `14bdba87bf0f72c8afb3f6c7fddfd4a5ab777cba204b57a52bee22e5ef17a09d`.
6. Confirm the final destination still does not exist.
7. `os.rename` to the final name — atomic, same volume. Hash unchanged by the rename.
8. Mark the recovery run `complete` inside the finalized file (§12).

**One sequencing disclosure.** Step 8 writes to the finalized file, so it changes its
hash. The brief requires both that a SHA-256 be computed at finalization *and* that the
run be marked `complete` only after all validations succeed; those two cannot both hold
of the same bytes. Both values are therefore published, and **the authoritative hash of
the artifact as it now stands is the post-update one**:

| | SHA-256 |
|---|---|
| At the atomic rename, before the status update | `14bdba87bf0f72c8afb3f6c7fddfd4a5ab777cba204b57a52bee22e5ef17a09d` |
| **Final artifact, as it stands** | **`4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6`** |

Size is identical at both points (7,503,872 bytes); only the single `recovery_runs` row
changed. The post-update hash was re-measured independently afterwards by a separate
process and matches.

**Had any check failed**, the temporary file would have been kept as failure evidence,
the final name never created, and the run recorded with status `running` rather than
`complete`. That branch was written and is in the build script; it was not taken.

---

## 5. Import architecture and schema

Schema created with the project's own initializers, in order, **in the new database
only**:

| Initializer | Tables |
|---|---|
| `initialize_event_schema` | `events`, `event_participants`, `event_evidence`, `article_event_links`, `event_instruments`, `event_sectors`, `event_corrections` |
| `initialize_fusion_schema` | `canonical_events`, `canonical_event_participants`, `canonical_event_reports`, `fusion_decisions`, `fusion_contradictions`, `fusion_timeline`, `fusion_review_cases` — and, because it chains T2, `canonical_event_identity`, `canonical_event_transitions`, `canonical_event_aliases` |
| `initialize_recovery_schema` | `corpus_versions`, `research_snapshots`, `recovery_runs`, `recovery_provenance`, `cross_version_event_map` |

**Three additive tables were created, and only in this file.** They exist because §9 of
the brief requires recording, per record, whether each payload field is directly
preserved, re-derived, or not independently verified — which cannot be satisfied without
somewhere to store it:

| Table | Rows | Why it is required |
|---|---:|---|
| `recovery_candidate_provenance` | **1,129** | per-candidate tier, classification, canonical payload source, membership source, both memberships, disagreement flag and resolution, id re-verification, shared-report cross-links, production reference counts, per-field provenance, provenance confidence |
| `recovery_record_provenance` | **1,511** | per-report payload source, source article, archive provenance, entity provenance, extraction-reproduced flag, cross-check result, per-field provenance |
| `recovery_quarantine` | **0** | the failure ledger; empty is the required outcome, and an empty table is evidence that it was checked |

No unrelated table was created and the full production database was **not** copied.
`fusion_timeline`, `fusion_contradictions`, `fusion_review_cases`, `corpus_versions`,
`research_snapshots`, `cross_version_event_map`, `event_instruments`, `event_sectors` and
`event_corrections` exist as empty shells created by the initializers — they are not in
the approved import list and nothing was written to them.

Import ran in the approved order: event reports → canonical events → participants →
membership → identity registry → preserved `fusion_decisions` → recovery run and
provenance.

### 5.1 Every table and row count in the finalized file

| Table | Rows |
|---|---:|
| `events` | **1,511** |
| `event_participants` | 1,642 |
| `event_evidence` | **1,511** |
| `article_event_links` | 1,511 |
| `event_instruments` / `event_sectors` / `event_corrections` | 0 / 0 / 0 |
| `canonical_events` | **1,129** |
| `canonical_event_participants` | 1,249 |
| `canonical_event_reports` | **1,670** |
| `canonical_event_identity` | **1,129** |
| `canonical_event_transitions` / `canonical_event_aliases` | **0 / 0** |
| `fusion_decisions` | 1,511 |
| `fusion_contradictions` / `fusion_timeline` / `fusion_review_cases` | 0 / 0 / 0 |
| `recovery_runs` | 1 |
| `recovery_provenance` | 2,640 |
| `recovery_candidate_provenance` | 1,129 |
| `recovery_record_provenance` | 1,511 |
| `recovery_quarantine` | **0** |
| `corpus_versions` / `research_snapshots` / `cross_version_event_map` | 0 / 0 / 0 |
| **TOTAL** | **18,144 rows across 26 tables** |

---

## 6. Tier-1 import counts and provenance

| | |
|---|---:|
Candidates | **1,025**
Canonical rows written | **1,025**
Quarantined | **0**
Donor: `corpus_v2` | **1,023**
Donor: Sep-11 snapshot | **2** (`ce-6bbbfcaf443fb400`, `ce-8c3c69d97103e113`)
Member reports | 1,500 distinct
Legacy id re-derived from the stored membership | **1,025 / 1,025**

The two Sep-11 donors are exactly the two Sep-11-only candidates T6A found independently
corroborated; their canonical rows exist in no other preserved source.

All five Tier-1 rules were applied per candidate:

1. **Only ids production references and classified `ELIGIBLE_T1`** — the universe is the
   referenced dangling set, and the 33 unreferenced snapshot ids were asserted absent.
2. **Complete snapshot membership required** — and independently re-measured against the
   snapshots' own `canonical_event_reports`: **corpus_v2 agrees on 1,023 / 1,023,
   Sep-11 on 571 / 571, 0 disagreements** with the manifest.
3. **Legacy `canonical_id_for(report_ids)` recomputed** for every candidate before insert.
4. **Exact equality required** with the historical id; a mismatch quarantines rather than
   writes. 0 mismatches.
5. **Snapshot membership preferred over production** where they disagree, per T6A's
   100/0 evidence. **99 of the eligible candidates carry a recorded disagreement** (the
   100th of T6A's 100 belongs to an excluded deferred candidate), each storing both
   memberships and the resolution string in `recovery_candidate_provenance`.

**Original ids were copied, never minted.** Nothing recomputed an id from a new scheme.

### 6.4 The 159 reports owned by two recovered canonical events

**This is the TD-20 instability recovered as history, not a conflict.** 159 report ids
belong to two recovered canonical events each (owners per report: 1,352 × one,
159 × two, none with three); **192 candidates are involved** — 98 Tier-1 and 94 Tier-2.

The mechanism is exact and visible in the data. Example:

```
report evt-693157f617a58256
  ce-8c3c69d97103e113  (Sep-11 snapshot)  membership [evt-693157f617a58256]
  ce-eb56cb2da1fedf26  (corpus_v2)        membership [evt-693157f617a58256,
                                                      evt-910343b033dfb3f6]
```

In the Sep-11 snapshot the report stood alone as its own canonical event; by corpus_v2 it
had been grouped with a second report, which changed the id. **Both ids are hash-verified
and both are referenced by production research data**, so dropping either would delete a
proven historical identity and silently omit an approved candidate. Both were imported.
`canonical_event_reports` permits it — its primary key is
`(canonical_event_id, report_id)` — and every affected candidate records its
counterpart in `shares_reports_with_json`.

---

## 7. Tier-2 import counts and extraction evidence

| Step | Result |
|---|---|
| Candidates | **104** |
| Required report ids | **168** |
| Archive scan (T5 path, `require_complete_archive=True`) | **35 / 35 files, complete** |
| Report ids located in real article records | **168 / 168** |
| Inversion search | 67,031 article ids × 51 event types, 18.7 s |
| Reports reproduced by `extract_from_article` | **168 / 168**, 0.1 s |
| Entity relationships | `article_entities` from the preserved run #19 snapshot; **0 source articles lacked usable links** |
| Legacy id recomputed and required equal | **104 / 104 exact** |
| Canonical rows written | **104** |
| Quarantined | **0** |

The real extraction interface was used — `extract_from_article(article,
entity_ids=…, source_tier=…)` behind the `is_potentially_relevant` pre-filter, with
`report_id_for` and `compute_event_fingerprint` applied exactly as `populate_events.py`
applies them. **No mock, alternate or stand-in extraction function was used**, no
fingerprint-derived id was substituted, no entity relationship was inferred from article
text, and **`--allow-incomplete-archive` was not used**.

The archive scan reproduced T6A's figures exactly: 0 malformed lines, 0 records without
an id, **16,027 archived articles without recoverable entity links**, **42,100 usable
extraction inputs**.

### 7.1 Where the Tier-2 canonical payload comes from, and what that does not prove

A Tier-2 canonical event exists in **no** preserved snapshot — that is what makes it
Tier-2. Its membership is known and hash-verified, but its row payload is not preserved
anywhere. Rather than invent values for the schema's `NOT NULL` fusion fields, the
payload was **re-derived through the project's own fusion code**:

for each candidate, a **fresh `FusionEngine`** was given exactly that candidate's
re-derived member reports, in the same `publication_time DESC, event_id` order
`fuse_events.load_reports` uses, and the result was accepted only if it produced
**exactly one** canonical event whose membership matched and whose legacy id equalled the
historical id. All 104 passed; any other outcome quarantines.

**What this does and does not establish.** `event_type`, `category`, `subtype`, `title`,
`geography`, `event_time`, `first_reported_at`, `last_updated_at`, `total_report_count`,
`independent_source_count` and `fingerprint` follow deterministically from reports that
were themselves verified against preserved copies on 159 of 168. `lifecycle_state`,
`corroboration_state`, `quality_confidence`, `has_contradictions` and `attributes_json`
are **re-derived values, not independently verified historical ones** — every Tier-2 row
says so in `payload_field_provenance_json`. A further dependence is recorded: fusion
grouping is order-sensitive, and while the ingestion order was reproduced, the original
run saw the whole corpus rather than one group at a time.

### 7.2 The independent corroboration of the re-derived reports

159 of the 168 Tier-2 reports also survive in a preserved snapshot. Comparing the
re-derived extraction output against the preserved row on `event_type`, `category`,
`subtype`, `title`, `event_time`, `publication_time` and `fingerprint`:

**159 identical, 0 differing, 9 with no preserved copy to compare.**

The 9 with no preserved copy (`evt-2654ac586a72a987`, `evt-44e7569b247c76be`,
`evt-5b0b2747a6cd566f`, `evt-7efa10bab0416c20`, `evt-8245509ab8def4d8`,
`evt-afc540ab03c7703e`, `evt-b1251aacd5ba75a6`, `evt-b609b98ffdd3f3d9`,
`evt-b737fa53fb998d2f`) rest on extraction alone and are marked accordingly.

---

## 8. Identity registry verification

| | |
|---|---:|
`canonical_event_identity` rows | **1,129**
Created by `register_identity` | **1,129** (`created`); 0 unchanged, 0 conflicts
`identity_basis = 'report_set'` | **1,129 / 1,129**
`resolution_state = 'resolved'`, `status = 'active'` | **1,129 / 1,129**
Identity id set equals the canonical id set | **yes**
Aliases created | **0**
Transitions created | **0**

Each id was re-derived through `identity.assign_identity(report_ids=…,
scheme=SCHEME_REPORT_SET)` and **required to equal the stored historical id** before
registration; registration then went through `register_identity`, not ad hoc SQL, so the
schema's CHECK constraints and the immutability guard both applied. `register_identity`
raises `IdentityConflict` rather than overwriting, so a second run cannot alter an
established identity.

**No alias and no transition was created**, deliberately: a recovered id *is* the
original id, so there is no rename to record. The 137 live production identities were
**not** backfilled, and `--identity-scheme fingerprint` was **not** activated — the
production default remains `report_set`.

---

## 9. Observation identity cross-check — read-only

```
observation_id = "obs-" + sha1(event_id|instrument_id)[:16]
```

| | |
|---|---:|
Production observations referencing a recovered canonical id | **1,129** |
Identity matches | **1,129 / 1,129** |
Observation ids rewritten | **0** |
Observation rows inserted into the recovered database | **0** |
`research_observations` table in the recovered database | **does not exist** |

The comparison was made against the preserved run #19 production snapshot opened
`mode=ro`. A mismatch on any row was a stop condition. Event studies and signals were
likewise neither imported nor re-linked; `event_studies` and `signals` do not exist in
the file.

### 9.1 Payload provenance classification, as stored

Every record carries its classification. In summary:

| Field group | Classification |
|---|---|
Canonical ids, memberships, report ids | **directly preserved**, and re-verified by the legacy hash |
Tier-1 canonical rows (1,025) and 1,502 report rows | **directly preserved** from a named snapshot (`corpus_v2` 1,023 / 1,502; Sep-11 2 / 0) |
9 report rows | **re-derived** through the verified extraction path; no preserved copy exists |
104 Tier-2 canonical rows | **re-derived** through extraction + in-memory fusion |
`confidence_score`, `confidence_json`, `detection_time`, `created_at` on reports | preserved from the chosen snapshot, **not independently verified** — the two snapshots disagree on **846 / 846** shared reports in exactly these fields |
`quality_confidence`, `attributes_json`, `lifecycle_state`, `corroboration_state` on canonical rows | preserved or re-derived as above, **not independently verified** — the two snapshots disagree on **569 / 569** shared canonical rows |
Historical feature and label values | **not imported at all** |

No field was invented and no missing value was converted into a plausible one.

**One rule is worth stating explicitly** because it governs 157 reports. A report that
belongs to a Tier-1 candidate is stored with its **preserved** snapshot body, even when a
Tier-2 candidate also claims it — direct preservation outranks re-derivation, and it
keeps each Tier-1 subgraph internally consistent with the canonical row that was fused
from exactly those bodies. Tier-2 **eligibility** still rested on extraction reproducing
every member report, and the Tier-2 canonical payload was fused from the **re-derived**
bodies uniformly. So for those 157 reports the stored body and the fusion input can
differ — confined entirely to the four processing fields above, with all seven identity
fields verified identical.

### 9.2 Provenance qualifications, carried forward unchanged

| Claim | Status | Upgraded? |
|---|---|---|
corpus_v2 internal consistency | **PROVEN** | no |
corpus_v2 derived from the Sep-11 snapshot | **PROVEN** | no |
Sep-11 snapshot → production | **PARTIAL CORROBORATION** | no |
The exact production run that produced the Sep-11 file | **UNVERIFIABLE** | no |

The snapshot manifests protect event **identity** fields, not all payload values, and
deliberately exclude outcome values. Nothing here claims that every field copied from a
snapshot has independently verified historical provenance; §9.1 says per field which do
not. Every snapshot-sourced candidate stores T6A's qualification verbatim in
`provenance_confidence`.

---

## 10. Full reconciliation

Measured on the temporary database before finalization, re-measured on the reopened
read-only temporary database, and re-measured a third time on the finalized file by a
separate process. **All three agree.**

| Table / check | Expected | Actual | Verdict |
|---|---:|---:|---|
`canonical_events` | 1,129 | **1,129** | **PASS** |
`canonical_event_reports` | 1,670 | **1,670** | **PASS** |
`canonical_event_identity` | 1,129 | **1,129** | **PASS** |
`events` report records | 1,511 | **1,511** | **PASS** |
Distinct report ids | 1,511 | **1,511** | **PASS** |
Quarantined candidates | 0 | **0** | **PASS** |
Legacy id re-derivations | 1,129 / 1,129 | **1,129 / 1,129** | **PASS** |
Identity basis `report_set` | 1,129 | **1,129** | **PASS** |
Identity resolved + active | 1,129 | **1,129** | **PASS** |
Aliases / transitions | 0 / 0 | **0 / 0** | **PASS** |
Observations written | 0 | **0** | **PASS** |
Event studies written | 0 | **0** | **PASS** |
Signals written | 0 | **0** | **PASS** |
Features / labels written | 0 | **0** | **PASS** |

| Additional validation | Result |
|---|---|
All 1,129 ids match the T6A manifest exactly | **yes** — set equality, both directions |
Ids present that the manifest does not approve | **0** |
Excluded candidates (37) present | **0** |
Unreferenced snapshot ids (33) present | **0** |
All 1,670 membership edges match the manifest | **1,670 matching, 0 extraneous** |
Every imported id has recorded source provenance | **1,129 / 1,129** |
Observation / event study / signal imported | **none — the tables do not exist** |
`PRAGMA integrity_check` | **ok** |
`PRAGMA foreign_key_check` | **0 rows** |
Duplicate primary keys | **none** — every key is a declared PRIMARY KEY and no insert was rejected |
Dangling `canonical_event_reports.report_id` → `events` | **0** |
Dangling `canonical_event_reports.canonical_event_id` → `canonical_events` | **0** |
Dangling `canonical_event_participants` | **0** |
Dangling `event_participants` / `event_evidence` | **0 / 0** |
Reports with no evidence row | **0** |
Dangling `canonical_event_identity` | **0** |
Unexpected tables or rows outside approved scope | **none** (§5.1) |
SHA-256 computed and recorded | **yes** (§4.1, §13) |

### 10.1 The 48 preserved `fusion_decisions` pointers that leave the recovered set

1,511 `fusion_decisions` rows were imported **verbatim** from the preserved production
export — one per imported report, 1,511 / 1,511 covered. **48 of them carry a
`canonical_event_id` that is not in the recovered database**, across 23 distinct targets.
Every one is accounted for:

| Target's T6A classification | Rows |
|---|---:|
`UNRESOLVED_PARTIAL_MEMBERSHIP` | 43 |
`BLOCKED_MISSING_SOURCE` | 4 |
`DEFERRED_WEAK_CORROBORATION` | 1 |
Not a T6A candidate at all | **0** |
Of those 23 targets, still live in production run #19 | **0** |

These are production's own decision rows for reports whose *production-side* grouping was
itself an unrecoverable candidate, correctly **not** imported. The pointer was preserved
rather than rewritten, because rewriting preserved production evidence to make a report
look clean would be exactly the falsification this programme exists to prevent. **All 48
of those reports are themselves recovered here.** This is disclosed rather than counted
as a dangling internal reference: `fusion_decisions` is imported preserved evidence, not
a structural edge of the recovered graph.

---

## 11. Quarantine

| | |
|---|---:|
`recovery_quarantine` rows | **0** |
Candidates quarantined | **0** |
Candidates silently skipped | **0** — the only paths are import or quarantine |
Candidates substituted | **0** |

Every one of the eleven stop conditions was implemented as an explicit check that
quarantines rather than continues: historical id hash mismatch, missing membership,
duplicate canonical ids, conflicting membership, missing required report, Tier-2
extraction failure, missing entity evidence, identity registry conflict, schema
incompatibility, candidate count mismatch, observation identity mismatch. Any
quarantined candidate, any failed count, a non-`ok` integrity check, or a non-empty
`foreign_key_check` would have blocked the rename and kept the temporary file as
evidence. **None fired.**

---

## 12. Integrity and recovery-run auditability

`PRAGMA integrity_check` → **ok**, three times: on the build handle, on the reopened
read-only temporary file, and on the finalized file from a separate process.
`PRAGMA foreign_key_check` → **0 rows**.

`recovery_runs` holds exactly one row, written through the project's own
`record_recovery_run` / `RecoveryRun` model:

| Field | Value |
|---|---|
`recovery_run_id` | `rec-6960bf0c10144da3` |
`pipeline_version` | `td20.t6b.v1` |
`code_commit` | `f224abc5689ae8b99680c19d16064ca80726d767` |
`started_at` | 2026-11-09T18:40:24.983257+00:00 |
`completed_at` | 2026-11-09T18:41:09.481116+00:00 |
`status` | **`complete`** |
Information-time range | 2026-07-06 → 2026-09-01 |
`counts_json` | `canonical_events 1129, canonical_event_reports 1670, canonical_event_identity 1129, event_reports 1511, eligible_t1 1025, eligible_t2 104, quarantined 0` |
`note` | TD-20 T6B isolated historical recovery; manifest `819a78c0…` |

The row was written **`running` first and updated to `complete` last**, so an interrupted
run would be identifiable rather than mistaken for a finished one; `RecoveryRun.mark_complete`
independently refuses to report `complete` with a short range or recorded errors.
`record_recovery_run` uses `INSERT OR REPLACE` on the run id, so a repeated attempt
cannot produce a second record of the same run. `recovery_provenance` holds **2,640 rows**
— 1,129 `canonical_event` and 1,511 `event_report` — each carrying its historical
information time with the recovery instant stored separately, never substituted for it.

---

## 13. Final database file size and SHA-256

| | |
|---|---|
**Path** | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_recovered_v3_2026-11-09.db` |
**Size** | **7,503,872 bytes (7.16 MB)** |
**SHA-256** | **`4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6`** |
SHA-256 at the atomic rename (pre status update) | `14bdba87bf0f72c8afb3f6c7fddfd4a5ab777cba204b57a52bee22e5ef17a09d` |
Page size / journal mode | 4,096 / `delete` (no WAL ever created) |
Files in the destination directory | **1** — no temp file, no sidecar, no extra copy |

**On the size.** T6A estimated **≈3 MB** for the canonical rows alone and budgeted 25 MB.
The actual 7.16 MB is larger because the artifact also holds all 1,511 full event report
rows with their participants, evidence and article links, the preserved
`fusion_decisions` rows, and 5,280 provenance rows — all of which the approved import
list requires. It is well inside the 25 MB reserve, and the 350 MB full-corpus
alternative was not taken.

---

## 14. Source hash integrity after the build

| | Status |
|---|---|
corpus_v2 snapshot | **UNCHANGED** |
Sep-11 snapshot | **UNCHANGED** |
run #19 production snapshot | **UNCHANGED** |
`fusion_decisions` JSONL export | **UNCHANGED** |
T6A candidate manifest | **UNCHANGED** (`819a78c0…9426`) |
35 archive files | **0 changed** |
`-wal` / `-shm` sidecars in `MarketLensBackups` or `data/` | **0** |

The preserved reports and manifests from T1–T6A were not modified, and no backup or
archive was deleted.

---

## 15. Confirmation: no production database or workflow was touched

| | Status |
|---|---|
`data/marketlens.db` replaced or modified | **No** |
`db-latest` release asset replaced | **No** |
Recovered database uploaded to GitHub | **No** |
Production database paths or application configuration changed | **No** |
Production observations, studies or signals re-linked | **No** |
`populate_events.py` / `fuse_events.py` / a recovery pipeline executed | **No** — only `load_articles_from_sources`, `extract_from_article` and `FusionEngine` in memory, plus the schema initializers against the new file |
Features, labels, datasets, models or predictions rebuilt | **No** |
Production pipeline job run | **No** |
GitHub Actions dispatched, rerun or rescheduled | **No** |
Anything deployed | **No** |
T4 identity default switched | **No** — still `report_set` |
137 live production identities backfilled | **No** |
Committed, pushed, reset, stashed or discarded | **No** |
T2 / T3 / T4 / T5 / T6A work altered | **No** |
Any report, manifest, backup or archive overwritten | **No** |

Working tree unchanged apart from the authorized outputs: branch `fix-historical-retention`,
HEAD still `f224abc5689ae8b99680c19d16064ca80726d767`, with T2–T5 uncommitted and
preserved. The only writable handle in the whole run was the new file.

---

## 16. Remaining limitations and risks

1. **37 candidates remain unrecovered** — 10 deferred for weak corroboration, 20 with
   incomplete membership, 4 with no identity evidence, 3 whose source report is in no
   known article. None was promoted to close the gap.
2. **The Sep-11 → production provenance gap is unclosable** with available evidence and
   remains PARTIAL CORROBORATION; the exact production run remains UNVERIFIABLE.
3. **Some payload fields have no independently verified historical value** (§9.1) — the
   two preserved snapshots disagree on 846 / 846 shared report rows and 569 / 569 shared
   canonical rows, in confidence and processing-time fields. corpus_v2 was chosen as
   donor; that choice is recorded, not hidden.
4. **Tier-2 canonical payloads are re-derived**, and their fusion-only fields are
   re-derived values. Fusion grouping is order-sensitive; the ingestion order was
   reproduced but the original run saw the whole corpus.
5. **9 Tier-2 reports have no preserved copy** and rest on extraction alone.
6. **159 reports belong to two recovered canonical events** (§6.4). Any consumer of this
   file must expect a report to appear under two canonical ids — that is the recovered
   history, and a consumer that assumes one owner per report will be wrong.
7. **48 preserved `fusion_decisions` rows point outside the recovered set** (§10.1), by
   design.
8. **16,027 archived articles still have no entity links.** Not needed by any eligible
   candidate, but a standing limitation of the archive.
9. **The artifact is not connected to anything.** It restores no feature, trains no
   model, and changes no production reference. Were production ever re-pointed at this
   corpus — a separate, later decision — dangling references would fall 1,166 → **37**.
10. **Same-volume storage (TD-21).** The recovery database sits on the same physical
    volume as the originals and the T1 backups, now at ~10.6 GB free. It is isolated by
    directory, not by device.
11. **TD-22 unchanged** — nothing runs the integrity audit automatically.
    **TD-27 unchanged** — `PRAGMA foreign_keys` is still not enabled; the referential
    checks in §10 are explicit anti-joins, and `foreign_key_check` returns 0 rows only
    because the schemas declare no foreign keys.
12. **The build script lives in the session scratchpad**, outside the repository, so it is
    not a maintained artifact. Reproducing the build would mean rewriting it from this
    report. The *verification* of the result needs only the file and the published hash.

---

## 17. T6B acceptance criteria

| Criterion | Verdict | Evidence |
|---|---|---|
Manifest hash verified before any database creation | **PASS** | §3 — checked first, `819a78c0…9426` |
Source hashes verified before opening | **PASS** | §3 — 4 / 4, names resolved via T1/T6A |
Inputs opened read-only; no sidecars | **PASS** | §3 — 0 sidecars after the build |
Source hashes unchanged after the build | **PASS** | §14 — 4 / 4 plus 35 / 35 archive files |
Destination outside all source directories; refuse if present | **PASS** | §4 |
Atomic build via a uniquely named temporary file | **PASS** | §4.1 |
Final filename never identifies a partial build | **PASS** | §4.1 — renamed only after every check |
Project schema initializers used, no incompatible definitions | **PASS** | §5 |
Approved import order followed | **PASS** | §5 |
`ELIGIBLE_T1` 1,025 imported | **PASS** | §6 |
`ELIGIBLE_T2` 104 imported | **PASS** | §7 |
Deferred / unresolved / blocked not imported | **PASS** | §10 — 0 present |
33 unreferenced snapshot ids not imported | **PASS** | §10 — 0 present |
1,166 classification reconciles as in T6A | **PASS** | §2 |
No candidate promoted or substituted | **PASS** | §11 |
Snapshot membership preferred over production, both preserved | **PASS** | §6 — 99 recorded with resolution |
10 weakly corroborated Sep-11-only cases excluded | **PASS** | §2 |
Original ids copied, never substituted | **PASS** | §6, §8 |
Tier-2 reproduced through the real extraction path | **PASS** | §7 — 168 / 168, `extract_from_article` |
`--allow-incomplete-archive` not used | **PASS** | §7 — scan genuinely complete |
No fingerprint-derived id substituted | **PASS** | §8 |
Entity relationships from `article_entities`, not inferred | **PASS** | §7 |
Identity registry via `register_identity`, 1,129 `report_set` | **PASS** | §8 |
No alias or transition for a recovered id | **PASS** | §8 — 0 / 0 |
137 live identities not backfilled; default still `report_set` | **PASS** | §8, §15 |
Report and payload provenance recorded per record | **PASS** | §5, §9.1 |
Provenance conclusions not upgraded | **PASS** | §9.2 |
Observation identity cross-checked read-only, nothing written | **PASS** | §9 — 1,129 / 1,129, 0 written |
No observation / study / signal / feature / label written | **PASS** | §10 — tables absent |
Quarantine empty | **PASS** | §11 — 0 |
Recovery run auditable, `complete` only after validation | **PASS** | §12 |
Full reconciliation before finalization | **PASS** | §10 — all three measurements agree |
`PRAGMA integrity_check` = ok | **PASS** | §12 |
No duplicate keys or dangling internal references | **PASS** | §10 |
Final SHA-256 computed and recorded | **PASS** | §13 — both values published |
No production reconnection | **PASS** | §15 |
Report created without overwriting; register appended | **PASS** | §18 |
Branch and working tree intact; nothing committed | **PASS** | §15 |

**No criterion is FAIL. No criterion is BLOCKED.**

---

## 18. T7 and T8 have not started

**T7 — rebuilding event studies, observations, features and labels — has not started.**
**T8 — independent verification — has not started.** Neither is authorized by this
approval.

Nothing was reconnected to production: no observation, study or signal was re-linked, no
feature or label was rebuilt, no model was touched, and the recovered database is
referenced by no configuration. Connecting recovered data to production remains a later,
separately approved decision.

| Deliverable | Path |
|---|---|
Recovery database | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_recovered_v3_2026-11-09.db` |
This report | `docs/TD20_T6B_ISOLATED_HISTORICAL_RECOVERY_DATABASE_2026_11_09.md` |
T6A manifest, preserved and unmodified | `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` (`819a78c0…9426`) |
Register | `docs/TECHNICAL_DEBT_REGISTER.md`, appended |

**Rollback is one step: delete the recovery database.** Nothing else was opened writable.

---

*Prepared 2026-11-09. T6B of the TD-20 recovery programme, on branch
`fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, with
T2–T5 uncommitted and preserved. One new isolated database was created; no production
database, preserved snapshot, archive, observation, study, signal, feature, label, model
or workflow was modified.*
