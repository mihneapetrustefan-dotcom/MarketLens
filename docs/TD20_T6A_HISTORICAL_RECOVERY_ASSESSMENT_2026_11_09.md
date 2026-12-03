# TD-20 T6A — historical recovery assessment and dry run — 2026-11-09

**Status: COMPLETE. Read-only assessment only — no database was created, nothing was
imported, and no source database or archive was modified.** Every baseline figure was
recalculated independently and reproduces. **1,129 of 1,166** orphaned canonical events
are eligible for recovery with their original ids hash-verified; 37 are deferred,
unresolved or blocked. **T6B was not started and requires your separate approval.**

---

## 1. Executive summary

| Classification | Count | Meaning |
|---|---:|---|
| **`ELIGIBLE_T1`** | **1,025** | Complete snapshot membership; legacy id re-derives exactly |
| **`ELIGIBLE_T2`** | **104** | Membership from the preserved `fusion_decisions` export, source articles located in the real archive, extraction reproduced, legacy id re-derives |
| `DEFERRED_WEAK_CORROBORATION` | 10 | Sep-11-only, membership not independently corroborated |
| `UNRESOLVED_PARTIAL_MEMBERSHIP` | 20 | Membership recorded but incomplete — id does not re-derive |
| `UNRESOLVED_NO_IDENTITY_EVIDENCE` | 4 | No membership evidence anywhere |
| `BLOCKED_MISSING_SOURCE` | 3 | One required report not locatable in any known article |
| **TOTAL** | **1,166** | **Reconciles exactly to the candidate universe** |

**Eligible total: 1,129 canonical events**, carrying **1,670** membership rows over
**1,511** distinct report ids, referenced by **1,129** observations, **1,129** event
studies and **415** signals.

### 1.1 What is newly established by T6A

1. **The real archive is clean and complete.** 35 of 35 files read, **0 malformed
   lines**, **0 records without an id**, **0 divergent duplicates**, **0 unreadable
   files**. T5's synthetic fixtures are now backed by the real corpus.
2. **Tier-2 is demonstrated, not assumed.** 169 of 172 required reports were located in
   real archived articles, **all 169 reproduced by the actual extraction path**, and
   every one of the 104 eligible candidates re-derives its exact historical id.
3. **Observation identity is confirmed on all 1,303 rows** — restoring a proven original
   canonical id restores the original `observation_id` with no rewrite.
4. **16,027 archived articles have no entity links** — a real limitation, now measured.
   None of them is needed by a Tier-2 candidate.

### 1.2 A correction to my own working

My first Tier-2 pass reported **104 `BLOCKED_EXTRACTION_NOT_REPRODUCED`**. That was
**wrong, and an artefact of my code**: I guarded the extractor call with
`hasattr(extractor, "extract")`, `EventExtractor` has no such method, so the check
silently became a no-op returning zero reproductions. The real API is
`extract_from_article(article, entity_ids=…, source_tier=…)` behind an
`is_potentially_relevant` pre-filter. Re-run against the real path, **169 of 172 reports
reproduce** and those 104 candidates are eligible. The discarded figure appears nowhere
in the manifest.

---

## 2. Source file identities and hashes

**The brief's filenames differ from the preserved files.** Resolved through the T1
report rather than guessed, and verified by hash before any read:

| Brief's name | Actual preserved file | Size | SHA-256 | Expected | Match |
|---|---|---:|---|---|---|
| `marketlens-corpus-v2-snapshot-2026-11-04.db` | `marketlens-corpus-v2-snapshot-2026-10-04-preserved-2026-11-04.db` | 205,807,616 | `95179ed1…4228` | `95179ed1…4228` | **✅** |
| `marketlens-local-snapshot-2026-11-04.db` | `marketlens-local-snapshot-2026-09-11-preserved-2026-11-04.db` | 195,997,696 | `0b14ab83…9f5a` | `0b14ab83…9f5a` | **✅** |
| `marketlens-db-latest-run19-41799034857-2026-11-04.db` | *(exact match)* | 311,365,632 | `f514c2b0…755d` | `f514c2b0…755d` | **✅** |
| `fusion_decisions` JSONL | `fusion_decisions-run19-41799034857-2026-11-04.jsonl` | 544,688 | `86c74d01…c806` | `86c74d01…c806` | **✅** |

Full values:

```
95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228  corpus_v2 snapshot
0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a  Sep-11 snapshot
f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d  run #19 production
86c74d01f67fa11ed2a26f034c7cb4f568b0cfbcc6faf12a47abddfee3c2c806  fusion_decisions export
```

**All four re-hashed after the assessment and unchanged** (§11). Every connection was
opened `file:…?mode=ro`; **no `-wal`/`-shm` sidecar exists** in the backup directory or
in `data/`. No database copy was made — the preserved files were read in place, as
instructed, given 11 GB free on a volume at 92 %.

Article archive: **35 files**, 24,532,677 bytes, each hashed before and after the scan
(per-file digests are in the manifest).

---

## 3. Candidate population and tier reconciliation

Recalculated from the preserved evidence, not carried over:

| Measure | T6A | Earlier baseline | Agrees |
|---|---:|---:|---|
| Live canonical events (production) | 137 | 137 | ✅ |
| Research observations | 1,303 | 1,303 | ✅ |
| **Dangling distinct event ids** | **1,166** | 1,166 | ✅ |
| Dangling `event_studies` refs | 1,166 | 1,166 | ✅ |
| Dangling `signals` refs | 421 | 421 | ✅ |
| corpus_v2 canonical events | 1,056 | 1,056 | ✅ |
| Sep-11 canonical events | 581 | 581 | ✅ |
| Snapshot union ∩ dangling | **1,035** | 1,035 | ✅ |
| **Snapshot ids NOT referenced by production** | **33** | 33 | ✅ |
| Source split — v2-only / sep-only / both | **454 / 12 / 569** | 454 / 12 / 569 | ✅ |
| Shared ids: identical membership | **569 / 569** | 569/569 | ✅ |
| Shared ids: identical fingerprint | **569 / 569** | 569/569 | ✅ |
| Tier 1 / 2 / 3 / 4 | **1,035 / 107 / 20 / 4** | 1,035 / 107 / 20 / 4 | ✅ |

Tier computation reconciles: 1,035 + 107 + 20 + 4 = **1,166**, with **0** Tier-1 hash
mismatches. **The 33 unreferenced snapshot ids are excluded** and listed explicitly in
the manifest.

---

## 4. Snapshot / production disagreements

| | |
|---|---|
| Referenced snapshot ids also present in `fusion_decisions` | **1,026** |
| Memberships that **disagree** | **100** |
| Of those, **snapshot** membership re-derives the id | **100 / 100** |
| Of those, **production** membership re-derives the id | **0 / 100** |

The established precedence rule is confirmed on fresh computation: **where the two
disagree, the preserved snapshot membership is authoritative.** Production
`fusion_decisions` is keyed `decision_id_for(report_id)` and written `INSERT OR REPLACE`,
so a deleted or regrouped report overwrote its row — production holds *fewer* reports and
never any extra.

Each of the 100 carries, in the manifest, `membership_disagreement: true` and the
resolution string *"snapshot membership preferred: it re-derives the id, production
fusion_decisions does not"*, alongside both memberships in full. Example:

```json
"canonical_event_id": "ce-0467e91754355e7b",
"classification": "ELIGIBLE_T1",
"snapshot_source": "both",
"membership_disagreement": true,
"legacy_id_rederives": true
```
*(snapshot membership 2 reports; `fusion_decisions` 1)*

---

## 5. Tier-1 eligibility

All five acceptance rules were applied per candidate:

| Rule | Result |
|---|---|
| 1. Id referenced by production research data | all 1,035 — the universe **is** the referenced dangling set |
| 2. Complete report membership in a preserved snapshot | all 1,035 |
| 3. Legacy `canonical_id_for(report_ids)` reproduces the exact id | **1,035 / 1,035** |
| 4. Membership and source provenance recorded | in the manifest, per candidate |
| 5. No unresolved identity or membership conflict | 100 disagreements resolved by the stated rule; **0** left open |

**Both snapshots are required**: 454 ids exist only in corpus_v2, 12 only in Sep-11.

### 5.1 The ten weakly corroborated Sep-11-only cases

Of the 12 Sep-11-only ids, **2** have membership that the preserved production
`fusion_decisions` export independently re-derives; the other **10** do not.

Per the default treatment, the 10 are **`DEFERRED_WEAK_CORROBORATION`** and **excluded
from the eligible set**, each with the recorded reason *"present only in the Sep-11
snapshot and its membership is not independently corroborated by the preserved
production fusion_decisions export."* No corroboration was invented. The 2 corroborated
cases pass every other Tier-1 condition and are `ELIGIBLE_T1`.

**So `ELIGIBLE_T1` = 1,035 − 10 = 1,025.**

---

## 6. Tier-2 eligibility — demonstrated from real archived evidence

All eight acceptance rules were applied.

| Step | Result |
|---|---|
| Intended id and membership established | 107 candidates, **172** distinct required report ids |
| Report ids located in real article records | **169 of 172**; 3 not locatable in any known article |
| Article identity and required fields verified | all 168 source articles present with usable text |
| Entity relationships present | **168 / 168** — none fell into the 16,027 without entity links |
| **Extraction path reproduces the membership** | **169 of 172 reports reproduced** by `extract_from_article`, run in memory |
| Legacy `canonical_id_for` recomputed | exact equality required |
| Source articles, archive files, report ids recorded | in the manifest |
| Eligibility refused on any gap | **3 refused** |

**`ELIGIBLE_T2` = 104. `BLOCKED_MISSING_SOURCE` = 3.**

The inversion searched **67,031** known article ids × **51** event types (7.7 s) against
the required report ids; `report_id_for` is a one-way hash, so locating a report means
finding an `(article_id, event_type)` pair that reproduces it exactly.

The three blocked candidates each need exactly one report that no known article can
produce, e.g.:

```json
"canonical_event_id": "ce-3180d4f783c2f8f0",
"classification": "BLOCKED_MISSING_SOURCE",
"reports_not_locatable": ["evt-2f0503677c26ce7b"],
"exclusion_or_deferral_reason": "1 of 1 report(s) not locatable in any known article"
```

**The survival of source articles was not equated with proof of canonical identity**, and
**no fingerprint-based id was substituted** — every Tier-2 verdict rests on the legacy
formula reproducing the exact historical id.

---

## 7. Deferred, unresolved and blocked candidates

| Classification | Count | Treatment |
|---|---:|---|
| `DEFERRED_WEAK_CORROBORATION` | 10 | separate flagged set; **not** eligible; reason recorded per id |
| `UNRESOLVED_PARTIAL_MEMBERSHIP` (Tier 3) | **20** | **do not import**; membership incomplete, id does not re-derive |
| `UNRESOLVED_NO_IDENTITY_EVIDENCE` (Tier 4) | **4** | **do not import**; no membership evidence in any source |
| `BLOCKED_MISSING_SOURCE` | 3 | one required report unlocatable |

All 20 Tier-3 and all 4 Tier-4 cases remain unresolved, as required. The 4 Tier-4
entries carry `null` for both memberships — **absent, not fabricated** — which the
manifest validation confirms is exactly 4 entries.

---

## 8. Real archive scan results

Run through the T5 scan path, read-only, against `data/archives` with the preserved
run #19 snapshot supplying entity links. **`--allow-incomplete-archive` was not used**,
and did not need to be.

| Metric | Value |
|---|---:|
| Archive files discovered | **35** |
| Files read successfully | **35** |
| Files unreadable | **0** |
| **Scan complete** | **True** |
| Records scanned (lines) | 74,169 |
| Unique archived article ids | **54,497** |
| Duplicate records (identical) | **19,672** |
| Duplicate records (**divergent**) | **0** |
| Cross-source identical | 0 |
| Cross-source conflicting | **0** |
| Malformed JSON lines | **0** |
| Records without an article id | **0** |
| Missing required fields | **0** |
| **Archived articles without recoverable entity links** | **16,027** |
| Active rows with entities | 3,630 |
| **Total usable extraction inputs** | **42,100** (3,630 active + 38,470 archived) |
| Scan duration | 3.7 s |
| **Tier-2 required reports found** | **169 of 172** |
| **Tier-2 required reports missing or ambiguous** | **3** (missing; none ambiguous) |

**Two independent corroborations.** The 19,672 identical duplicates match the retention
repair's `duplicate_records` counter from run #19 exactly, and 54,497 − 38,470 = 16,027
reconciles the entity-link gap precisely.

**Zero divergent duplicates is a substantive finding.** The writer's own comment records
an incident producing *"7 copii ale aceluiasi articol"*; those copies are **byte-identical
content**, not conflicting versions, so the T5 conflict machinery finds nothing to resolve
on the real corpus. **Zero cross-source conflicts** likewise shows that archiving's delete
now works — no article is in both the active table and the archive.

**The archive was not modified**: all 35 per-file digests are identical before and after,
and no new file was created.

---

## 9. Observation identity verification

Verified independently across **every** production observation, not only the candidates:

```
observation_id = "obs-" + sha1(event_id|instrument_id)[:16]
→ 1303 / 1303 match, 0 differ
```

So restoring a proven original canonical id restores the original `observation_id`
**identically**, and a recovery needs no write to `research_observations` at all.
Nothing in T6A rewrote — or proposes to rewrite — `observation_id`, labels, cutoff
timestamps, instrument ids, cluster identifiers or historical feature values. Rebuilding
studies and features remains T7's.

---

## 10. Provenance limitations — carried forward unchanged

| Claim | Status | Unchanged |
|---|---|---|
| corpus_v2 internal consistency | **PROVEN** | ✅ |
| corpus_v2 derived from the Sep-11 snapshot | **PROVEN** | ✅ |
| Sep-11 snapshot → production | **PARTIAL CORROBORATION** | ✅ |
| The exact production run that produced the Sep-11 file | **UNVERIFIABLE** | ✅ |

**T6A upgrades none of these.** A manifest hash proves the recorded content matches the
snapshot; it does **not** prove an unrecorded historical production lineage. Every
snapshot-sourced manifest entry carries this qualification verbatim in
`provenance_confidence`.

**Also unchanged:** feature and label *values* in corpus_v2 are **not** covered by the
snapshot manifests (which deliberately exclude outcome values), so they are not
hash-protected and T6A asserts nothing about them.

---

## 11. Commands, checks and results

| # | Check | Command / method | Result |
|---|---|---|---|
| 1 | Source hashes **before** reading | `sha256sum` on 4 preserved files | **4/4 match** |
| 2 | Source hashes **after** the assessment | same | **4/4 unchanged** |
| 3 | Candidate universe and tiers | `t6a_universe.py` (read-only) | 1,166; 1,035/107/20/4; **reconciles** |
| 4 | Real archive scan | `t6a_archive.py` via the T5 path | 35/35, complete, 3.7 s |
| 5 | Tier-2 location + extraction | `t6a_tier2b.py` | 169/172 located, 169/172 reproduced |
| 6 | Classification + manifest | `t6a_manifest.py` | 1,166 entries, reconciles |
| 7 | Historical id re-derivation, eligible | legacy `canonical_id_for` | **1,129 / 1,129 exact** |
| 8 | Snapshot-over-production precedence | 100 disagreements | **snapshot 100 / production 0** |
| 9 | The 10 weak cases excluded | manifest census | **`DEFERRED_WEAK_CORROBORATION` = 10** |
| 10 | The 33 unreferenced ids excluded | manifest field | **33 listed, none a candidate** |
| 11 | Tier-3 and Tier-4 remain unresolved | manifest census | **20 + 4** |
| 12 | Fingerprint scheme not activated | `inspect.signature(fuse.persist)` | **`report_set`** |
| 13 | No source database opened writable | sidecar check | **0 in backups, 0 in `data/`** |
| 14 | Archive files unmodified | 35 digests before/after | **identical**; 0 modified today |
| 15 | Manifest valid, ordered, reconciling | JSON load + order assertion | **valid, sorted, 1,166** |

All exit codes 0. No test was added: no T6A validation defect was found in existing
tooling — the one defect found was in my own throwaway script (§1.2), not in the
repository.

**Durations:** universe recalculation ~40 s; archive scan 3.7 s; inversion 7.7 s;
extraction reproduction < 0.1 s; manifest generation ~15 s.

---

## 12. T6B implementation plan (not executed)

### 12.1 Sources and output

| | |
|---|---|
| Inputs, all `mode=ro` | the four preserved files in §2, by hash |
| Article source | `data/archives` (35 files) + active `articles`, via the T5 scan |
| **Proposed output path** | **`C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_recovered_v3_2026-11-XX.db`** |
| Why there | **outside** every original database path, every archive path, and the T1 backup directory — so no source or preserved file shares a directory with the output |
| Pre-flight | refuse to run if the output path exists; never overwrite |

### 12.2 Disk space estimate (no database created)

| Option | Basis | Estimate |
|---|---|---|
| **Minimal (recommended)** | 1,129 canonical events × 2,600 B measured (`ESTIMATED_BYTES_PER_CANONICAL`) + 1,670 membership rows + identity/lineage rows + SQLite overhead | **≈ 3 MB; budget 25 MB** |
| Full-corpus rebuild | if T6B follows `recover_historical_corpus.py` and imports articles, entities, studies and observations (corpus_v2 is 205.8 MB) | **≈ 350 MB** |

Free space now: **11 GB** on a volume at 92 %. Either option fits; the minimal option is
recommended precisely because it writes only what recovery requires.

### 12.3 Tables to initialize

`canonical_events`, `canonical_event_participants`, `canonical_event_reports`,
`fusion_decisions` (via `initialize_fusion_schema`, which also creates T2's
`canonical_event_identity`, `canonical_event_transitions`, `canonical_event_aliases`),
plus `events` and its children via `initialize_event_schema` for the Tier-2 reports.

### 12.4 Import order

1. Event reports (`events` + evidence/links) for the 1,511 distinct report ids — Tier-1
   from the snapshots, Tier-2 re-derived via the T5 scan.
2. `canonical_events` rows for the 1,129 eligible ids, **with their original ids**.
3. `canonical_event_participants` and `canonical_event_reports` memberships.
4. `canonical_event_identity` rows, `identity_basis = 'report_set'`.
5. Nothing else. No observation, study, signal, feature or label row.

### 12.5 How original ids are preserved

Ids are **copied, never recomputed from a new scheme**, and each is re-verified by the
legacy formula at insert time. **A row whose recomputed id does not equal its stored id
is rejected into a quarantine table, not written.** `--identity-scheme fingerprint` stays
off; the 137 live ids are not touched.

### 12.6 Tier-2 derivation and validation in T6B

Re-derive reports from archived articles via the T5 scan with
`require_complete_archive=True`; accept a canonical event only when every member report
is produced by `extract_from_article` **and** the legacy formula reproduces the exact
historical id. Any shortfall → quarantine, not import.

### 12.7 Identity registry without changing history

`register_identity` is idempotent and raises `IdentityConflict` rather than overwriting,
so a second run cannot alter an established identity. **No alias or transition is
created**: a recovered id is the *original* id, so there is no transition to record.

### 12.8 Observation cross-check

For each imported id, recompute `obs-sha1(event_id|instrument_id)` and confirm it equals
the `observation_id` already in production (verified 1,303/1,303 in §9) — a **read-only
assertion against production**, never a write.

### 12.9 Why production cannot be modified

Production and both snapshots are opened `mode=ro`; the only writable handle is the new
file. The precedent is already in the repository —
`recover_historical_corpus.py`: *"RECOVERED HISTORY CREATES A NEW DATASET VERSION. IT
DOES NOT REWRITE THE PAST EXPERIMENT."*

### 12.10 Discarding an interrupted recovery

Delete the output file. Nothing else changes, because nothing else was opened writable.
T6B should write a `recovery_runs` row first and mark it `complete` last, so an
interrupted run is identifiable rather than mistaken for a finished one.

### 12.11 Expected counts and reconciliation

| Table | Expected |
|---|---:|
| `canonical_events` | **1,129** |
| `canonical_event_reports` | **1,670** |
| `canonical_event_identity` | **1,129** (all `report_set`) |
| `events` (reports) | **1,511** |
| Quarantined | **0** expected; any row is a stop condition |
| Observations/studies/signals written | **0** |

Dangling references, were production ever re-pointed at this corpus (a **later**, separate
decision): 1,166 → **37**.

### 12.12 Rollback and acceptance

Rollback: delete the output file. Acceptance: all 1,129 ids present with original ids;
1,129/1,129 legacy re-derivations pass; 0 quarantined; observation ids unchanged; source
hashes unchanged after the run; 0 writes to production.

---

## 13. Confirmation: no writes to sources

| | Status |
|---|---|
| Reconstructed database created | **No — T6A created none** |
| Historical events imported anywhere | **No** |
| Production or preserved database modified | **No** — 4/4 hashes unchanged after |
| Source archive modified | **No** — 35/35 digests unchanged, 0 files modified today |
| Identity, alias or transition records inserted/updated | **No** |
| Observations, studies or signals re-linked | **No** |
| `populate_events.py` / `fuse_events.py` / recovery pipeline run | **No** — only `load_articles_from_sources` and `extract_from_article`, in memory, read-only |
| Features, labels, datasets or models rebuilt | **No** |
| T4 identity default switched | **No** — still `report_set` |
| Workflows or GitHub Actions run | **No** |
| Writable SQLite sidecars created | **None** |
| Database copies made on C: | **None** — preserved files read in place |
| Existing report or manifest overwritten | **No** — the manifest path was asserted absent first |
| Committed / pushed / reset / stashed | **No** |
| T6B | **Not started** |

The only files created are this report, the manifest, and throwaway scripts in the
session scratchpad outside the repository.

---

## 14. Acceptance criteria

| Criterion | Verdict | Evidence |
|---|---|---|
| Preserved source hashes verified before use | **PASS** | §2 — 4/4, names resolved via the T1 report |
| Source hashes unchanged after inspection | **PASS** | §11 #2 |
| Candidate universe recalculated independently | **PASS** | §3 — every figure reproduces |
| Tier counts reconcile to the universe | **PASS** | 1,035+107+20+4 = 1,166 |
| Historical id re-derivation for all eligible | **PASS** | 1,129 / 1,129 exact |
| Snapshot-over-production precedence applied and documented | **PASS** | §4 — 100/0, per-candidate in the manifest |
| 10 weak cases excluded from the eligible set | **PASS** | §5.1 |
| 33 unreferenced snapshot ids excluded | **PASS** | §3, listed in the manifest |
| 20 Tier-3 and 4 Tier-4 remain unresolved | **PASS** | §7 |
| Tier-2 eligibility independently demonstrated | **PASS** | §6 — located, entities, extraction, hash |
| Real archive scan reported in full | **PASS** | §8 — all ten required metrics |
| `--allow-incomplete-archive` not used to manufacture success | **PASS** | §8 — scan genuinely complete |
| Deterministic manifest, every candidate classified once | **PASS** | §15 — 1,166 entries, sorted, reconciling |
| No invented or guessed values | **PASS** | Tier-4 entries carry `null`, exactly 4 |
| Observation identity verified | **PASS** | §9 — 1,303/1,303 |
| Provenance limitations preserved | **PASS** | §10 — none upgraded |
| Fingerprint scheme not activated | **PASS** | §11 #12 |
| No source database opened writable | **PASS** | §11 #13 |
| No production or backup data modified | **PASS** | §13 |
| T6B plan prepared, not executed | **PASS** | §12 |
| Report and manifest created without overwriting | **PASS** | both paths asserted absent |
| **Reconstructed database created** | **NOT DONE — by design** | T6B, requires your approval |

---

## 15. Deliverables

| | |
|---|---|
| Report | `docs/TD20_T6A_HISTORICAL_RECOVERY_ASSESSMENT_2026_11_09.md` |
| Manifest | `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` |
| Manifest size / entries | 1,124,132 bytes / **1,166** |
| Manifest SHA-256 | `819a78c0b7fd8a85b7a2f7872f4461a4e0904b44dcff7ae737864547dce99426` |
| Ordering | sorted by `canonical_event_id`, asserted deterministic |

Each entry carries: canonical id, tier, classification, exclusion/deferral reason,
production references (observations / studies / signals), snapshot source, snapshot
membership, `fusion_decisions` membership, disagreement flag and resolution, derived
report ids, derived source article ids, unlocatable reports, reports not reproduced,
legacy-id re-derivation result, entity completeness, and provenance confidence.

---

*Prepared 2026-11-09. T6A of the TD-20 recovery programme, on branch `fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, with T2–T5 uncommitted and preserved. Read-only assessment and dry run only — no reconstructed database was created, nothing was imported, and T6B requires separate explicit approval.*
