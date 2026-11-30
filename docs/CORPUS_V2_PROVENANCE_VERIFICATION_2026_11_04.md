# `corpus_v2` provenance verification — 2026-11-04

**Scope:** strictly read-only. Can `data/marketlens_corpus_v2.db` be trusted as the
historical source for recovering the 1,035 Tier-1 orphaned observations? **No recovery
was started, no database written, no recovery or pipeline script executed.** See §11.

---

## 1. Executive verdict

### **PARTIALLY VERIFIED — and sufficient for Tier-1 recovery**

The verdict is split because the evidence genuinely splits. Treating it as one
undifferentiated "verified" would overstate it; treating it as "unverifiable" would
ignore four independent corroborating lines and a reproduced cryptographic manifest.

| Link in the chain | Verdict | Basis |
|---|---|---|
| `corpus_v2` internal consistency | **PROVEN** | 1,056/1,056 memberships re-derive their own ids; frozen manifest recomputes exactly |
| `corpus_v2` ← Sep-11 `data/marketlens.db` | **PROVEN** | the recorded source manifest hash **recomputes exactly** from the Sep-11 file |
| Sep-11 file ← production | **PARTIAL CORROBORATION** | four independent lines agree; **no production run record names the file** |
| *Which* production run produced the Sep-11 file | **UNVERIFIABLE** | no such record exists anywhere |

### 1.1 Why "sufficient" despite the unverifiable link

**The Tier-1 acceptance test does not depend on file provenance at all.** Recovery only
restores a canonical id when:

1. production's own durable rows **already reference that id**, and
2. the snapshot's report membership **hashes to that exact id** under
   `canonical_id_for`.

Both are verifiable without trusting any file's history. A content-addressed id that
re-derives from its membership *is* the proof — and an unrelated database could not
contain SHA-1-derived ids that production's observation table already references.
Measured: **1,035 of 1,035 Tier-1 ids re-derive from the snapshot membership.**

**So the provenance gap does not weaken the Tier-1 case.** It constrains what may be
imported — ids production already references, nothing else — which §8.2 states as a
hard rule.

### 1.2 The finding that changes a prior conclusion

**The snapshots are more authoritative than production's own `fusion_decisions`.** On
the 100 ids where the two disagree, the snapshot membership re-derives the id
**100 of 100**; production's re-derives **0 of 100**. In every case production holds
*fewer* reports and never any extra. Production's lineage table has been **partially
overwritten** by later runs; the snapshots preserve the complete original membership.

This reverses the natural assumption that the production database is the reference. For
membership, it is not.

---

## 2. Why and when `corpus_v2` was created

From `docs/PHASE_25_9I_F7_ARCHITECTURE.md` and the corpus's own records:

| | |
|---|---|
| Phase | 25.9I-F.7, historical corpus recovery |
| Recovery run id | **`rec-a8472b411f4b4073`** |
| Pipeline version | `f7.recovery.v1` |
| Code commit | **`3dbfde7db4d560d20ca0b39be3c5dab401390d75`** |
| Started → completed | **2026-10-01T17:30:22Z → 17:33:22Z** (3m 0s) |
| Frozen at | 2026-10-01T17:38:26Z |
| Status | `complete`, `errors_json` = `[]` |
| Range covered | 2026-07-01T22:25:59Z → 2026-08-30T21:09:11Z |
| Processed through | 2026-08-30T21:09:11Z |

**Cause it was built to fix** (architecture doc §C): entity resolution was given a
publication floor via `--since`, so articles published before it never reached the
entity stage. The funnel is unambiguous — of 48,392 articles, entity resolution passed
only 23,504, a **51.43 %** drop, while *fusion, canonicalisation and the observation
builder lost nothing at all* (825 → 825 → 825 → 825). Of the 17,789 pre-cutoff
articles, **0** were entity-resolved, though **15,518** had populated
`companies_mentioned`.

`corpus_v2` is therefore **a replay of the existing stages without the publication
floor** — recorded in its own note: *"recovered corpus; entity resolution replayed
without a publication floor"*. It is not a second pipeline and not a hand-built
artefact.

---

## 3. The source and lineage chain

```
data/marketlens.db                       ← Sep-11 local file, 581 canonical events
  │  measured read-only as:
  ├─ canonical_corpus_v1    content_hash 99777b59…  581 events / 846 report links
  └─ research_snapshot_v1   content_hash 1d001056…  581 observations
         │
         │  recovery run rec-a8472b411f4b4073
         │  commit 3dbfde7d…, 2026-10-01 17:30→17:33Z, status complete
         ▼
data/marketlens_corpus_v2.db             ← 1,056 canonical events
  ├─ canonical_corpus_v2    content_hash 4247f543…  1,056 events / 1,541 report links
  ├─ research_snapshot_v2   content_hash 4ccab384…  1,056 observations
  ├─ recovery_provenance    3,653 rows (per-record information/processing time)
  └─ cross_version_event_map 1,054 rows (v1 → v2 correspondence)
```

`recovery_runs.source_snapshot_id = research_snapshot_v1`, whose
`corpus_version_id = canonical_corpus_v1`, whose **`storage_location =
data\marketlens.db`**. The chain is **explicitly recorded, not inferred.**

---

## 4. Hashes, timestamps and manifests — recomputed, not accepted

The recovery script states the guarantee it intends:

> *"Its manifest hashes are measured from it and recorded in the NEW file, which is a
> stronger guarantee than an entry inside the protected artifact would have been: anyone
> can recompute the hash against the untouched original and compare."*

So I did, using the project's own `corpus_manifest`, `snapshot_manifest` and
`manifest_hash` (`src/adaptive/corpus_versioning.py`,
`src/domain/corpus_recovery_models.py` — pure functions over read-only connections).

| # | Test | Recorded | Recomputed | Verdict |
|---|---|---|---|---|
| 1 | `canonical_corpus_v1` vs **the Sep-11 file** | `99777b5971b088a9012fd22e8da0f7228ddeac09b30d93bc8349c31b00a2ca9d` | **identical** | **MATCH** |
| 2 | `research_snapshot_v1` vs **the Sep-11 file** | `1d0010564b85abeaceb93d56a5b14ba72e71eac874f30c69661ff7ada116c2f7` | **identical** | **MATCH** |
| 3 | `canonical_corpus_v2` vs `corpus_v2` itself | `4247f543904204c9d60f86b9ab6858e3bd3bd9fcc635e5950c5b60e148cb2ddb` | **identical** | **MATCH** |
| 4 | `research_snapshot_v2` vs `corpus_v2` itself | `4ccab384d37a9eb249ce2bd61b44692c77a0df3dc7121dc79c3ed6940e66b0bc` | **identical** | **MATCH** |

**All four match.**

### 4.1 What these hashes are, and are not

These are **content manifests over records**, not file digests. `corpus_manifest` covers
each canonical event's **id, fingerprint, `first_reported_at` and `event_type`**, plus
the report-link count, sorted by id and rendered as canonical JSON. It deliberately
**excludes** `last_updated_at` and every processing timestamp, so a replay of the same
build produces the same manifest.

That distinction matters for the instruction *"do not treat matching hashes alone as
proof of common production lineage"*:

- The file digests differ entirely (Sep-11 file = `0b14ab83…`, nothing like
  `99777b59…`), so **this is not a file-hash coincidence argument.**
- Test 1 proves that the 581 canonical **event identities and fingerprints** recorded as
  the recovery's input are **exactly those in the Sep-11 file today**. That is a
  statement about records, which is the right granularity.
- It still does **not** prove the Sep-11 file came from production. §6 addresses that
  separately, from independent evidence.

### 4.2 Tests 3 and 4 answer the Oct-4 mtime question

The corpus was frozen 2026-10-01T17:38:26Z, but the file's mtime is **2026-10-04
19:55:38**. Since the frozen manifest **still recomputes exactly**, the corpus identity
was not altered after freezing. Every recorded count also equals the actual count today:

| Table | Recorded | Actual |
|---|---|---|
| `articles` | 48,392 | 48,392 |
| `canonical_events` | 1,056 | 1,056 |
| event reports (`events`) | 1,541 | 1,541 |
| `research_observations` | 1,056 | 1,056 |
| `research_features` | 34,397 | 34,397 |
| `research_labels` | 16,116 | 16,116 |

**Nothing is missing or added.** The three-day gap is consistent with the file being
opened or copied, not modified. *Stated as a limitation, not a certainty:* SQLite can
touch a file's mtime without changing content, and no independent record of what
happened on Oct 4 exists.

### 4.3 Timing discipline verified

`recovery_provenance`, 3,653 rows across `canonical_event` (1,056), `event_report`
(1,541) and `research_observation` (1,056):

| Check | Result |
|---|---|
| `information_time >= recovered_at` (look-ahead) | **0 of 3,653** |
| information-time span | 2026-07-02 → 2026-08-30 |
| `recovered_at` | 2026-10-01T17:33:19Z |

Every record's information time precedes the recovery instant. The architecture doc's
*"information time is not processing time"* discipline holds in the data.

---

## 5. Cross-database comparison

Three databases: `corpus_v2` (Oct 4), the Sep-11 local file, and the Nov 4 production
snapshot (`f514c2b0…`, run #19 `41799034857`).

### 5.1 Canonical id overlap

| Measure | Value |
|---|---|
| `corpus_v2` canonical events | 1,056 |
| Sep-11 canonical events | 581 |
| Production canonical events (live) | 137 |
| Production **dangling** ids | 1,166 |
| Sep-11 ⊆ `corpus_v2`? | **No — 569 of 581 shared, 12 only in Sep-11** |
| `corpus_v2` ∩ production dangling | **1,023 of 1,056 (96.9 %)** |
| Sep-11 ∩ production dangling | **581 of 581 (100.0 %)** |
| `corpus_v2` ∩ production **live** | **0** — as expected; live events post-date the corpus |
| In a snapshot but never referenced by production | **33** |

### 5.2 Membership and fingerprint agreement

| Check | Result |
|---|---|
| Ids in both snapshots with **identical report membership** | **569 of 569** |
| Ids in both snapshots with **identical fingerprint** | **569 of 569** |
| `corpus_v2` membership re-derives its own id | **1,056 of 1,056** |
| Sep-11 membership re-derives its own id | **581 of 581** |
| Snapshot ids also in production `fusion_decisions` | 1,026 |
| …with identical membership | **926 — 100 disagree (§5.4)** |

Zero disagreement between the two snapshots, on either membership or fingerprint.

### 5.3 Observation id agreement

`observation_id = 'obs-' + sha1(event_id|instrument_id)[:16]`:

| Database | Rows | Deviations |
|---|---|---|
| `corpus_v2` | 1,056 | **0** |
| Sep-11 | 581 | **0** |
| Production | 1,303 | **0** |

| Overlap | Result |
|---|---|
| `corpus_v2` observation ids present in production | **1,023 of 1,056** |
| Sep-11 observation ids present in production | **581 of 581** |

A shared observation id means the same `(event, instrument)` pair was **independently
derived** in both databases.

### 5.4 The 100 membership disagreements — resolved

| | |
|---|---|
| Shared ids (snapshots ∩ production `fusion_decisions`) | 1,026 |
| Disagreeing | **100** |
| Of those, **snapshot** membership re-derives the id | **100 of 100** |
| Of those, **production** membership re-derives the id | **0 of 100** |

Four examples, all the same shape:

| Id | Snapshot | Production |
|---|---|---|
| `ce-0467e91754355e7b` | n=2 → **matches** | n=1 → `ce-899c827a…` |
| `ce-0c3124953006e4c0` | n=3 → **matches** | n=1 → `ce-7183870d…` |
| `ce-0ec1bce9b16bcfbb` | n=5 → **matches** | n=3 → `ce-b36e8bfd…` |
| `ce-0ee2983595f24cfd` | n=2 → **matches** | n=1 → `ce-54cdbb43…` |

Production holds **fewer** reports in every case and **never any extra**. Cause:
`fusion_decisions` is keyed `decision_id_for(report_id)` and written `INSERT OR
REPLACE`, so when a report was deleted or regrouped its row was overwritten.
**Production's lineage is degraded; the snapshots are intact.** These are exactly the
120 "membership unproven" cases the design report classified as Tier 2 — the snapshots
resolve them.

---

## 6. Evidence for and against common production lineage

### 6.1 Supporting

1. **Production's own durable rows reference snapshot ids.** **1,035 of 1,303**
   production observations (79.4 %) carry an `event_id` that exists **only** in the
   snapshots. Canonical ids are SHA-1 over sorted report-id sets; an unrelated database
   could not contain ids production's observation table already references.
2. **Every Sep-11 id is referenced by production.** 581 of 581 appear in production's
   dangling set — production *remembers* exactly those events.
3. **Identity derivations agree across all three databases.** Observation ids: 0
   deviations in 2,940 rows. Canonical ids re-derive from membership: 1,056/1,056 and
   581/581.
4. **Fingerprints agree on every shared id** (569/569) — independent of the id itself.
5. **The recorded source manifest recomputes exactly** from the Sep-11 file (§4, test 1).
6. **`event_studies` corroborates independently.** All 12 Sep-11-only ids have a
   production `event_studies` row and a `research_observations` row — a second
   production table naming them.
7. **The architecture doc's own claim is confirmed.** §R asserts *"Snapshot v1's manifest
   hashes are identical before and after this phase"*; test 2 reproduces that hash from
   the file today.

### 6.2 Contradicting or limiting

1. **No production run record binds the Sep-11 file to a named pipeline run.** No
   workflow run id, release asset hash or ingestion manifest ties it to production. Its
   identity as `canonical_corpus_v1` is recorded **inside `corpus_v2`**, written by the
   recovery run — i.e. by the artefact whose provenance is in question. **This is the
   core gap and it cannot be closed with available evidence.**
2. **Sep-11 is not a subset of `corpus_v2`** (12 ids absent). Explained in §7, but it
   means neither file alone is complete.
3. **100 membership disagreements with production** (§5.4). Resolved in the snapshots'
   favour, but a real difference.
4. **33 snapshot ids are referenced by production nowhere.** Harmless if excluded;
   dangerous if imported wholesale.
5. **The Oct-4 mtime is unexplained** beyond "content unchanged" (§4.2).
6. **`corpus_v2` contains 48,392 articles vs production's 12,534.** Consistent with
   archiving having pruned production, but not independently verified.

### 6.3 Classification, as required

| Class | What falls in it |
|---|---|
| **Proven production lineage** | **Nothing.** No record binds any file to a named production run. |
| **Proven internal consistency** | `corpus_v2` (manifest + 1,056/1,056 self-derivation); Sep-11 (581/581); the `corpus_v2` ← Sep-11 link (manifest recomputation) |
| **Partial corroboration** | Sep-11 ← production, via seven independent lines (§6.1) |
| **Unverifiable** | Which production run produced the Sep-11 file; what touched the file on 2026-10-04; whether its 48,392 articles were production-ingested |

---

## 7. Tier-1 recovery implications

### 7.1 Coverage and source

| | Events / observations |
|---|---|
| Tier-1 ids total | **1,035** |
| From `corpus_v2` only | **454** |
| From Sep-11 only | **12** |
| In **both** (cross-corroborated) | **569** |
| **Membership re-derives the id** | **1,035 of 1,035** |

**Every Tier-1 id is self-proving.** 569 are additionally corroborated by two
independent files agreeing on membership *and* fingerprint.

### 7.2 The 12 Sep-11-only ids — fully explained

The design report flagged these as needing independent corroboration. They are the
`cross_version_event_map`'s renamed set:

| Check | Result |
|---|---|
| Mapped by `cross_version_event_map` to a `corpus_v2` id | **12 of 12**, all `relation='same'` |
| Mapped target exists in `corpus_v2` | **12 of 12** |
| Membership re-derives the Sep-11 id | **12 of 12** |
| Production `research_observations` row exists | **12 of 12** |
| Production `event_studies` row exists | **12 of 12** |
| **Membership independently corroborated by production `fusion_decisions`** | **2 of 12** |

So: **the same occurrences are present in `corpus_v2` under different ids**, because
re-fusion with un-floored entity resolution regrouped them. `relation='same'` with a
changed id is precisely an alias record.

**Honest classification:** their **identity** is corroborated by production (two
independent production tables reference them) and their **membership** is self-proving
by hash — but membership is independently corroborated for only **2 of 12**. The other
**10 rest on a single source**. That is **partial corroboration**, not proof, and they
should be imported as a separately-flagged subset, or deferred.

### 7.3 Consequences for the recovery design

1. **Snapshot membership must take precedence over production `fusion_decisions`** where
   they disagree — 100/0 on hash re-derivation. A plan that preferred production would
   import degraded memberships.
2. **Both snapshots are required.** 454 ids exist only in `corpus_v2`, 12 only in
   Sep-11. Neither alone reaches 1,035.
3. **The 33 unreferenced ids must be excluded.** They would create canonical events no
   observation points to.
4. **Import only ids production already references, and only when the membership hashes
   to that id.** This single rule makes the provenance gap non-binding.
5. **The 10 weakly-corroborated ids should be flagged**, so a later review can revisit
   them without re-deriving everything.

---

## 8. Does Design D remain recommended?

### **Yes — and this investigation strengthens it on three independent grounds.**

### 8.1 Strengthened

1. **The alias/lineage primitive already exists, populated and working.**
   `cross_version_event_map` (1,054 rows: 579 `same`, 474 `new`, 1 `changed`) is exactly
   the old→new mapping Design D specifies, and it already handled a real id transition —
   the 12 renames. All **581 of 581** v1 ids are accounted for (579 `same` + 2 in the
   `changed` entry). Design D's component C is not speculative.
2. **The fingerprint anchor is empirically validated under the hardest available stress
   test.** `compare_corpora` matched events across a **full re-fusion with different
   entity resolution** and matched **579 of 581** occurrences by fingerprint alone, with
   **569/569 fingerprint agreement** on shared ids. That is direct evidence that the
   fingerprint survives exactly the change that breaks membership-keyed ids.
3. **The collision class was detected and *not* merged — by existing code.** The single
   `relation='changed'` entry **is** the fingerprint collision:

   | | |
   |---|---|
   | fingerprint | `evt-217cb3b7f22021166e6b` |
   | old ids | `ce-11ff40cb67dfee4d`, `ce-1c80ea982958cfa7` |
   | new ids | `ce-11ff40cb67dfee4d`, `ce-1c80ea982958cfa7` |
   | both | `earnings`, **`event_time` = NULL** |

   `compare_corpora` refused to force a 1:1 correspondence and recorded both sides as
   `changed`. Its docstring states the principle: *"the event is reported as NEW or
   REMOVED rather than forced into a correspondence"*. **The project has already
   implemented the behaviour Design D's unknown-time guard formalises, and it behaved
   correctly on real data.**

### 8.2 The collision risk, re-measured

| Corpus | Events | Colliding fingerprints | Events involved | Rate |
|---|---|---|---|---|
| Sep-11 v1 | 581 | **1** | 2 | 0.34 % |
| `corpus_v2` | 1,056 | **2** | 4 | 0.38 % |
| Production | 137 | 0 | 0 | 0.00 % |

**Every colliding event, in every corpus, is `earnings` with `event_time` NULL.** Three
independent corpora, one mechanism, zero exceptions. `_time_bucket(None)` returns the
literal `"unknown"`, collapsing all unknown-time events of a type and entity set into
one bucket.

**Design D's guard — never assign fingerprint-anchored identity when `event_time` is
unknown — closes 100 % of observed collisions**, and the observation now rests on 1,774
canonical events across three corpora rather than one sample.

### 8.3 Unchanged caveats

- The 0.38 % rate remains an **estimate from the observed corpora, not a bound**.
- Fingerprint stability still depends on entity resolution and the 3-day bucket; a
  genuine `event_time` crossing a boundary changes it. The alias table makes that
  **recorded** rather than silent — which is the point.
- Design D's **one-off remap of the 137 live ids** is unchanged, and
  `cross_version_event_map` demonstrates the mechanism works.

### 8.4 One addition to the recommendation

**Reuse `cross_version_event_map` rather than creating a new alias table**, or state
explicitly why a new one is needed. It already carries `relation`, old/new id sets,
`fingerprint` and a `note`, and already encodes `same` / `new` / `changed`. Design D
§7.2 proposed `canonical_event_aliases`; this table may make that redundant. **A
decision, not a change** — nothing was modified.

---

## 9. Limitations

1. **No production run record binds the Sep-11 file to a named pipeline run**, and none
   can be constructed from available evidence. This is the central limitation; §1.1
   explains why it does not block Tier-1 recovery.
2. **`canonical_corpus_v1`'s identity is recorded inside `corpus_v2`** — by the recovery
   run itself. Test 1 proves the *record matches the file*; it cannot prove the record
   was made in good faith. The corroboration in §6.1 is what addresses that, and it is
   circumstantial by nature.
3. **The Oct-4 mtime is unexplained.** Content is provably unchanged; what touched the
   file is unknown.
4. **The 10 weakly-corroborated Sep-11-only ids** rest on one source for membership.
5. **Manifests cover identity, not values.** `corpus_manifest` covers event ids,
   fingerprints, `first_reported_at` and `event_type`; `snapshot_manifest` covers
   observation identity, instrument, cluster, cutoff and quality — **never a label
   value**, by design. So **feature and label *values* in `corpus_v2` are not
   hash-protected** and were not verified here.
6. **Article-level provenance was not verified.** `corpus_v2`'s 48,392 articles were not
   traced to production ingestion records.
7. **The 33 unreferenced ids were not individually examined.**
8. **Collision rates are sample estimates** over 1,774 events, not bounds.
9. **`compare_corpora` was not re-run**; the existing `cross_version_event_map` rows were
   read as data.

---

## 10. Next decision required

**Decision 7 of `CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md` §9.2 —
"import from `corpus_v2`?" — can now be made on evidence.**

The recommendation is **yes, for Tier-1, under four conditions**:

1. **Import only ids production already references** — excludes the 33.
2. **Accept an id only when the snapshot membership hashes to it** — satisfied by
   1,035/1,035.
3. **Prefer snapshot membership over production `fusion_decisions`** where they
   disagree — 100/0 on re-derivation.
4. **Flag the 10 weakly-corroborated Sep-11-only ids** as a separate subset for review,
   or defer them (costing 10 of 1,035, leaving 1,025 fully corroborated).

**Also now decidable:** whether `cross_version_event_map` replaces the proposed
`canonical_event_aliases` table (§8.4).

**Still awaiting approval, unchanged:** Design D itself (§9.1), and tasks T2–T8. **No
recovery was started and none should begin before that decision.**

---

## 11. What was and was not executed

### 11.1 Executed — read-only

- Read `docs/PHASE_25_9I_F7_ARCHITECTURE.md` (sections A–R),
  `scripts/recover_historical_corpus.py`, `src/adaptive/corpus_versioning.py`,
  `src/domain/corpus_recovery_models.py`, `src/events/fingerprint.py`,
  `scripts/fuse_events.py`, `scripts/populate_events.py`,
  `scripts/build_research_observations.py`.
- Opened three databases with `file:…?mode=ro`: `corpus_v2`, the Sep-11 file, the Nov 4
  production copy.
- Called `corpus_manifest`, `snapshot_manifest` and `manifest_hash` — **pure functions**
  over read-only connections — to recompute four recorded hashes. This is the
  verification the recovery script says anyone can perform; it is not execution of the
  recovery.
- Computed SHA-1 digests in memory to re-derive canonical and observation ids.
- Queried provenance tables, overlaps, memberships, fingerprints and collisions.

### 11.2 Not executed

- **No recovery, fusion, population, feature-computation or training script was run.**
- **No historical recovery was started.** No id altered, no observation re-linked, no
  event re-derived.
- **No database was written.** No `INSERT`/`UPDATE`/`DELETE`/`CREATE`; no `-wal`/`-shm`
  side-car exists beside any database.
- **No source or backup was modified, moved, overwritten or deleted.**
- **No code, schema, migration or test was created or changed.**
  `git diff -- src scripts tests .github` is empty; the only modified tracked file is
  `docs/TECHNICAL_DEBT_REGISTER.md` (appended).
- **No workflow dispatched, no pipeline run.**
- **No credential used or exposed.**
- **Matching hashes were not treated as proof of production lineage** — §4.1 and §6
  separate the claims explicitly.
- **No missing provenance was invented.** Every gap is named in §6.2 and §9.

---

*Prepared 2026-11-04. Subject: `data/marketlens_corpus_v2.db` (file SHA-256 `95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228`), recovery run `rec-a8472b411f4b4073`, commit `3dbfde7db4d560d20ca0b39be3c5dab401390d75`. Compared against `data/marketlens.db` (`0b14ab83…`) and the run #19 production snapshot (`f514c2b0…`). Evidence only — no recovery performed.*
