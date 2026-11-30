# TD-20 T4 — stable canonical identity and retention protection — 2026-11-04

**Status: COMPLETE, with one decision deliberately left to the owner.** Design D's
identity scheme is implemented, tested and wired into the pipeline **behind an explicit
flag that defaults to the legacy scheme**, because switching the default would remap the
137 live canonical ids on the next scheduled run — a production migration T4 is not
authorized to perform. **No operational database, preserved snapshot, pipeline, workflow
or trading integration was modified or run.**

---

## 1. Executive summary and outcome

| | |
|---|---|
| Stable identity generation | **implemented** — anchored on the occurrence fingerprint |
| Unknown-time guard | **implemented and unrepresentable to bypass** |
| Transition / alias recording | **implemented** — merge, split, supersession, identity_correction, rename |
| Retention protection | **implemented** — identity evidence is a checked invariant |
| Pipeline default | **unchanged (legacy)** — the switch is an owner decision (§7) |
| New tests | **62**, all passing |
| Existing at-risk suites | **228 passing** (fuse_events, retention, event repo, T2, T3) |
| Operational data touched | **none** — hashes in §11 |

### 1.1 The defect, and the property that fixes it

`canonical_id_for(report_ids)` keys identity on the **set of reports**, so attaching one
more report changes the id — and four durable consumers store that id as a persistent
key. The measured result was 1,166 of 1,303 observations, 1,166 of 1,303 event studies
and 421 of 545 signals pointing at a canonical event that no longer exists.

The replacement anchors on the occurrence. Demonstrated directly:

```
report_ids=["r1"]              fingerprint="evt-abc"  ->  ce-0b0bee4c406b734c
report_ids=["r1","r2"]         fingerprint="evt-abc"  ->  ce-0b0bee4c406b734c
report_ids=["r1","r2","r3"]    fingerprint="evt-abc"  ->  ce-0b0bee4c406b734c
```

Under the legacy scheme those three produce three different ids. That contrast is
asserted by test, so the fix is measured against the defect rather than merely stated.

### 1.2 Two findings that changed what was built

**A retention protection I designed could not work, and I removed it.** I first added
archive-awareness to `plan_canonical_retention`, mirroring PR #3. It cannot resolve
anything: once a report has left `events`, `delete_event_reports` has also removed its
`article_event_links` and `event_evidence` rows, and `report_id_for` is a one-way hash,
so the source article is unrecoverable from the database. It is also **unnecessary** —
since PR #3 a report whose article is archived is *kept*, so it never leaves `events`
for archival reasons and that branch is not the path archived articles take. Shipping it
would have been a mechanism that looks like a safeguard and resolves nothing. Removed,
with the reasoning left in the code where the next reader will look.

**`json.dumps(default=str)` made evidence validation dead code.** My first
`record_transition` accepted any evidence because `default=str` stringifies anything —
so `<object object at 0x000001D4>` would have landed in the evidence column,
indistinguishable later from a fact. A test caught it. Evidence is now serialised
strictly, with datetimes the only coercion, and unknown types refuse the transition.

---

## 2. Files changed, and why

| File | Change | Why |
|---|---|---|
| `src/events/identity.py` | **new, 556 lines** | Identity derivation, the guard, registration, transition/alias recording, read-only lineage helpers |
| `tests/events/test_canonical_identity_t4.py` | **new, 773 lines, 62 tests** | Every T4 behaviour, including the pre-T4 regression guards |
| `src/events/retention.py` | **+128 / −…** | `KEEP_IDENTITY_EVIDENCE`, `IDENTITY_EVIDENCE_TABLES`, `CANONICAL_CASCADE_TABLES`, the import-time invariant, `protected_ids` |
| `scripts/fuse_events.py` | **+80 / −…** | Scheme selection (legacy default), identity registration, evidence-based rename recording, `protected_ids` wiring |

T2 and T3 files were **not touched** by T4 — verified in §9.3.

---

## 3. Identity generation: before and after

### 3.1 Before

```python
# scripts/fuse_events.py
def canonical_id_for(report_ids):
    joined = "|".join(sorted(report_ids))
    return f"ce-{hashlib.sha1(joined.encode('utf-8')).hexdigest()[:16]}"
```

Keyed on mutable set membership. The module's own docstring stated the consequence:
*"if a later run attaches an additional report to a group, the group's id changes."*

### 3.2 After

`src/events/identity.py` offers two schemes and one entry point,
`assign_identity(report_ids, fingerprint, event_time, scheme)`:

| Scheme | Id | Basis recorded |
|---|---|---|
| `report_set` (legacy, **default**) | `ce-<sha1(sorted report ids)>[:16]` | `report_set` |
| `fingerprint` (Design D) | `ce-<sha1(fingerprint)>[:16]` | `fingerprint` |
| …with unknown `event_time` | `ce-unresolved-<sha1(sorted report ids)>[:16]` | `unresolved` |
| …with no fingerprint | `ce-unresolved-…` | `unresolved` (`unresolved_other`) |

The legacy formula is **reproduced byte-for-byte** and asserted equal to
`fuse_events.canonical_id_for` by test, so no existing id can be silently reformulated.

The fingerprint id deliberately carries the same `ce-` prefix and width as a legacy id,
following Design D §5. The basis belongs in `canonical_event_identity.identity_basis`,
which T2 added for exactly this purpose; encoding it in the id too would put one fact in
two places and invite them to disagree.

### 3.3 Immutability

`register_identity` is idempotent and **never overwrites**. Re-registering the same
assignment returns `REGISTERED_UNCHANGED`; registering a different basis, fingerprint or
resolution state for an established id raises `IdentityConflict`. A change of mind is a
**transition to a new id**, not an edit of the old row.

---

## 4. Unknown-time handling

`compute_event_fingerprint` buckets time, and `_time_bucket(None)` returns the literal
string `"unknown"` — so every unknown-time event sharing a type and entity set collapses
into one bucket. Measured across three corpora (1,774 canonical events): a 0.34–0.38 %
collision rate, and **every colliding event an `earnings` row with a NULL `event_time`**.

T4's behaviour:

| Input | Result |
|---|---|
| `event_time` known, fingerprint present | `fingerprint` basis, `resolved` |
| **`event_time` unknown** | **`unresolved` basis, `unresolved_unknown_time`, id prefixed `ce-unresolved-`** |
| `event_time` known, no fingerprint | `unresolved` basis, `unresolved_other` |

Four properties, each tested:

1. **No placeholder bucket is ever substituted.** `event_time` is only tested for
   presence; it is never parsed into a bucket in this module, so there is no code path by
   which a missing time becomes a usable one.
2. **Two unknown-time events with the same fingerprint do not collapse.** Their ids come
   from their report sets, so the collision class cannot form.
3. **The unresolved id is stable across runs**, so re-runs stay idempotent.
4. **It carries a stated reason**, written into `unresolved_reason`.

Defence in depth: T2's schema `CHECK` already makes
`identity_basis='fingerprint'` with `event_time_known=0` **unrepresentable**, so even a
caller bypassing `assign_identity` cannot store a fingerprint-anchored unknown-time
identity.

**The legacy scheme is deliberately not guarded.** A `report_set` id never claimed
occurrence identity, so there is nothing to protect; refusing unknown-time events there
would break existing behaviour for no gain. Tested.

---

## 5. Transition and alias semantics

### 5.1 Shapes — lineage is not assumed one-to-one

| Type | Shape | Enforced |
|---|---|---|
| `merge` | **2+ predecessors → 1 successor** | yes |
| `split` | **1 predecessor → 2+ successors** | yes |
| `rename`, `identity_correction`, `supersession` | 1 → 1 | yes |
| `supersession` only | 1 → **0** (retirement) | yes |

A merge writes one edge per predecessor sharing a successor; a split one per successor
sharing a predecessor. Both round-trip through `predecessors_of` / `successors_of`, and
both shapes coexist in one database without interfering — tested.

A retirement records a predecessor with **no** successor. Only a supersession may do it,
because inventing a successor to fill the column is exactly the "guessed event" the
safeguards forbid.

### 5.2 Reason and evidence are both required

The schema already refuses an empty reason. `record_transition` additionally requires
**non-empty evidence**, serialised strictly (§1.2). A transition whose justification
cannot be inspected later is the silent identity change TD-20 exists to prevent.

Each transition stores `reason`, `evidence_json`, `recorded_at`, `recorded_by`,
`code_commit`, `source_context` and its `state`.

### 5.3 Idempotent and auditable

`transition_id_for(type, predecessors, successors)` is a deterministic hash of the type
and both **sorted** id sets, so argument order is irrelevant and recording the same
transition twice writes nothing new (`created=False`, `edges_written=0`). Edges use
`INSERT OR IGNORE` against T2's unique index, which is what makes the whole operation
safe to rerun.

### 5.4 Conflicting aliases are refused

A one-to-one transition may not give a predecessor a **second, different** successor — a
resolver asked "what did this become?" would have two answers and no way to choose.
`AliasConflict` is raised, and the existing alias is left intact. A **split** legitimately
gives one predecessor several successors but records them as a single transition, so it
does not trip this rule. A **reverted** transition no longer blocks a new alias. All
tested.

### 5.5 Where a rename is recorded in the pipeline — and the evidence rule

`fuse_events.persist` records a `rename` **only** when, in that run, the fingerprint
scheme gives an occurrence a different id from the one its own report set would produce
**and that legacy row is actually present**. Both ids are then derivable from the same
membership right there — that is observed evidence, not an inference about history.

**No alias is ever created for a dangling reference whose membership cannot be
re-derived**, which is the brief's prohibition and also why
`test_no_rename_is_recorded_without_the_legacy_row` exists. Under the default scheme no
transition is recorded at all.

---

## 6. Retention: before and after

### 6.1 `delete_canonical_events` — the invariant made explicit

**Before:** the cascade listed six tables inline. Identity evidence survived because it
was not named — the same accident that preserved `fusion_decisions`, which later turned
out to hold the lineage for 1,153 of 1,166 orphaned ids.

**After:** the cascade is the named constant `CANONICAL_CASCADE_TABLES`, the protected
set is `IDENTITY_EVIDENCE_TABLES` (the three T2 tables **plus `fusion_decisions`**), and
an **import-time assertion** fails loudly if the two ever intersect. Protection by stated
invariant rather than by lucky omission.

### 6.2 `plan_canonical_retention` — one narrow, demonstrated change

The function used to open by asserting canonical events are a *derived view* keyed on
report membership, so pruning a re-grouped row is correct. **That premise is what Design
D overturns**, and the measured cost of keeping it was 1,166 orphaned observations: the
"view" outlives its derivation because four consumers store the id.

A row whose identity is **registered** is now kept as `KEEP_IDENTITY_EVIDENCE`.

| | Before | After |
|---|---|---|
| Re-grouped row, no identity registered | `DELETE_RECOMPUTED` | **`DELETE_RECOMPUTED`** (unchanged) |
| Re-grouped row, identity registered | `DELETE_RECOMPUTED` | **`KEEP_IDENTITY_EVIDENCE`** |
| No `canonical_event_reports` at all | `DELETE_NO_PROVENANCE` | **`DELETE_NO_PROVENANCE`** (unchanged) |
| Reports not loaded this run | `KEEP_OUT_OF_SCAN_SCOPE` | unchanged |
| All reports left `events` | `DELETE_DANGLING_REPORTS` | unchanged (§1.2) |

**Provenance keeps precedence.** The identity check runs *after* the no-provenance
check, so a registered identity cannot become a way to immortalise a row with no report
links — the same ordering principle the terminal-status check already follows. Tested.

### 6.3 Archived sources

Report-level archive protection (PR #3) is **untouched and still asserted by test**: an
event whose article is archived is kept, so it never leaves `events` and its canonical
row is never orphaned one level up. Nothing about the archive gates identity
registration — an archived-source event can be given an identity like any other, also
tested.

The archive check I considered adding at canonical level was removed as unimplementable
and unnecessary (§1.2).

---

## 7. Database and migration safety — the decision left open

**The brief says to stop before an irreversible choice that cannot be resolved from the
approved design and existing evidence. This is that point.**

Switching `fuse_events` to the fingerprint scheme would, on the next run, write new ids
for all 137 live canonical events. Those 137 are the **only** ids that the 1,303
observations currently resolve against. Remapping them would:

- orphan the 137 observations that still match, taking dangling references from 1,166 to
  1,303;
- constitute a data migration against the operational database, which T4 explicitly must
  not perform;
- do so during a **scheduled** Sunday/Wednesday pipeline run, unattended.

The alias table makes it *recoverable*, not *free* — and re-linking observations is T6.

**So the switch is implemented and gated, not taken:**

```
--identity-scheme {report_set,fingerprint}      default: report_set
```

| Property | Status |
|---|---|
| Default | **`report_set`** — existing behaviour, bit for bit |
| `persist()` default | `SCHEME_REPORT_SET`, asserted by test |
| Production run behaviour | **unchanged** |
| What *is* new by default | identity **registration** for ids the run writes anyway — additive, idempotent, no id changed |
| `protected_ids` wiring | reads zero until registration has run, so the retention change is inert on a database that has never run T4 |

No bootstrap or backfill of the 137 live ids was performed: that would be an identity
assertion about existing data, which is T6's to make with T3's evidence in hand. Every
migration-shaped behaviour here was exercised **only** against `:memory:` and `tempfile`
databases.

**Owner decision required before T5/T6:** when, and under what supervision, to run with
`--identity-scheme fingerprint`. The recommendation is **not** during a scheduled run,
and **not** before T6 is ready to re-link, because between the switch and the re-link the
dangling count rises.

---

## 8. Tests executed and results

### 8.1 New T4 tests

```bash
PYTHONPATH=src python -m unittest tests.events.test_canonical_identity_t4
```

**`Ran 62 tests in 10.923s — OK`**

| Group | Tests | Covers (brief's numbering) |
|---|---|---|
| `StableIdentityGeneration` | 8 | (1) stable ids, legacy contrast, order independence, byte-identical legacy formula |
| `UnknownTimeStaysUnresolved` | 8 | (2) the guard, no placeholder bucket, no collapse, stated reason |
| `IdentityRegistration` | 6 | (4) idempotent registration, conflict refused not overwritten |
| `TransitionRecording` | 17 | (5)(6)(7) merge, split, shapes, reason+evidence, idempotency, alias conflicts |
| `RetentionProtectsIdentityEvidence` | 6 | (8)(9) archived sources, evidence survives deletion, provenance precedence |
| `PreT4BehaviourPreserved` | 3 | (11) pre-T4 retention plan reproduced exactly |
| `LegacyDefaultIsKept` | 2 | the default is legacy, in both `persist` and the CLI |
| `FuseEventsIntegration` | 12 | (3)(10)(12) end-to-end both schemes, rerun safety, evidence-based rename |

### 8.2 Existing at-risk suites, plus T2 and T3

```bash
PYTHONPATH=src python -m unittest tests.scripts.test_fuse_events \
  tests.scripts.test_event_retention tests.events.test_event_repository \
  tests.data_access.test_canonical_identity_schema \
  tests.research.test_canonical_reference_integrity \
  tests.research.test_research_integrity_25_9d
```

**`Ran 228 tests in 127.619s — OK`**

### 8.3 Full regression, exactly as CI runs it

```bash
PYTHONPATH=src python -m unittest discover -s tests -t .
```

### 8.4 Full-suite result

Recorded verbatim from the process, not inferred:

```
T4 suite start: 15:25:49
Ran 5805 tests in 1242.987s
OK (skipped=1)

[exited with code 0]
```

| | |
|---|---|
| Started | **15:25:49** local |
| Ended | **~15:46:32** local |
| Duration | **1242.987 s** (20 m 43 s) |
| **Tests** | **5,805** = 5,743 after T3 **+ 62** new |
| **Failures** | **0** |
| **Errors** | **0** |
| **Skipped** | **1** (optional dependencies installed locally; CI reports 154) |
| **Exit code** | **0** |

Test-count arithmetic across the programme: 5,650 (CI baseline) → 5,701 (T2, +51) →
5,743 (T3, +42) → **5,805 (T4, +62)**. Every step accounted for.

### 8.5 A note on timing

The T3 report established that this machine is currently **3.2–3.9× slower** than when
the 474 s baseline was taken, measured on modules that T3 and T4 do not touch. Suite
durations here are therefore not comparable to CI and should not be read as a
performance signal. Nothing in T4 scales with the suite: identity derivation is two SHA-1
hashes, and `ids_with_lineage` is two indexed scans of tables that are empty today.

---

## 9. Regression and compatibility findings

### 9.1 Existing behaviour preserved

| Property | Evidence |
|---|---|
| Legacy id formula unchanged | `test_the_legacy_formula_is_byte_for_byte_the_old_one` compares against `fuse_events.canonical_id_for` |
| `persist` default scheme | `test_persist_defaults_to_the_legacy_scheme` |
| CLI default scheme | `test_the_cli_defaults_to_the_legacy_scheme` |
| Pre-T4 retention plan | `test_without_protected_ids_a_regrouped_row_is_still_deleted` |
| Empty identity table is inert | `test_an_empty_identity_table_changes_nothing` — identical decisions and delete list |
| `KEEP_OUT_OF_SCAN_SCOPE` precedence | `test_out_of_scan_scope_still_wins_over_deletion` |
| PR #3 archive protection | `test_an_archived_source_report_is_still_kept` |
| `persist` rerun safety | `test_persist_is_safe_to_rerun` — 3 runs, 1 row, 0 transitions |
| Existing fuse/retention suites | 228 tests passing (§8.2) |

### 9.2 T3 audit compatibility

T3's audit reads `canonical_event_aliases` and `canonical_event_identity` to classify
dangling references. T4 is the first writer of those tables, and T3's classification
tests already exercise them with rows present. Both T3 modules pass in §8.2, so the
checks and the writer agree.

### 9.3 T2 and T3 work preserved

| | Before T4 | After T4 |
|---|---|---|
| `src/data_access/canonical_identity_schema.py` | 340 | **340** |
| `tests/data_access/test_canonical_identity_schema.py` | 663 | **663** |
| `scripts/audit_research_integrity.py` | 981 | **981** |
| `tests/research/test_canonical_reference_integrity.py` | 598 | **598** |
| HEAD | `f224abc` | **`f224abc`** |
| Branch | `fix-historical-retention` | **`fix-historical-retention`** |

Nothing reset, stashed, committed, pushed or discarded.

---

## 10. Limitations and unresolved risks

1. **The scheme switch has not been taken** (§7). The code is ready; the migration
   decision is the owner's, and the dangling count **rises** between the switch and T6's
   re-link.
2. **No resolver is wired into any consumer.** `successors_of` / `predecessors_of` are
   read-only helpers for audit and tests. What a resolver should return for a chained or
   reverted transition is a T5+ design question.
3. **The 137 live ids are not registered.** No backfill was run; that is an identity
   assertion about existing data and belongs to T6.
4. **Fingerprint stability is not absolute.** It depends on entity resolution and on the
   3-day bucket: a genuine `event_time` crossing a bucket boundary changes the
   fingerprint, hence the id. The alias table makes that **recorded** rather than silent,
   which is the mitigation, not a cure.
5. **The 0.38 % collision estimate is a sample, not a bound** (1,774 canonical events
   across three corpora). The guard closes every observed case; an unobserved one cannot
   be ruled out.
6. **`AliasConflict` is scoped to one-to-one transition kinds.** A pathological sequence
   of splits could still produce ambiguous forward resolution; detecting that needs the
   resolution semantics of item 2.
7. **Alias chains are not compacted.** A → B → C resolves in two hops and nothing
   shortens it. Fine at today's scale; a resolver decision later.
8. **`fusion_decisions` protection is by name only.** It is in
   `IDENTITY_EVIDENCE_TABLES` and absent from the cascade, but no other module is
   prevented from deleting it.
9. **`PRAGMA foreign_keys` is still not enabled** — unchanged, still a TD-27 decision.
10. **Nothing runs the audit automatically** — TD-22 unchanged.

---

## 11. Confirmation: nothing operational was modified or run

| | Status |
|---|---|
| Operational / production database modified | **No.** All tests used `:memory:` or `tempfile`. |
| `data/marketlens.db` | `0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a` — **unchanged** |
| `data/marketlens_corpus_v2.db` | `95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228` — **unchanged** |
| Preserved T1 snapshot (corpus_v2) | `95179ed1…` — **unchanged** |
| Preserved T1 snapshot (Sep-11) | `0b14ab83…` — **unchanged** |
| Preserved T1 export (`fusion_decisions` JSONL) | `86c74d01f67fa11ed2a26f034c7cb4f568b0cfbcc6faf12a47abddfee3c2c806` — **unchanged** |
| Database side-cars (`-wal` / `-shm`) | **none**, so nothing was opened writable |
| Production pipeline run | **No** |
| GitHub Actions dispatched or rerun | **No** |
| Paper or live trading | **No** — not enabled, not touched |
| Model / risk / data-quality gates | **No** — untouched |
| Historical events reconstructed | **No** |
| Historical dangling references repaired | **No** |
| Observations / studies / signals re-linked | **No** |
| Aliases created for historical references | **No** — only on evidence observed in-run (§5.5) |
| Committed / pushed / reset / stashed | **No** |
| Reports, backups or evidence deleted or overwritten | **No** |
| T5–T8 | **Not started** |

---

## 12. Acceptance criteria

| Criterion | Verdict | Evidence |
|---|---|---|
| Stable identity implemented and tested | **PASS** | §3; `StableIdentityGeneration` (8 tests); adding reports does not change the id |
| Unknown-time cases cannot silently get a fingerprint identity | **PASS** | §4; 8 tests; plus T2's schema `CHECK` making it unrepresentable |
| Identity immutable once established | **PASS** | `register_identity` raises `IdentityConflict`; never overwrites |
| Transitions use T2's mechanism with reason and evidence | **PASS** | §5.2; both required; evidence serialised strictly |
| Merge and split lineage preserved, not assumed 1:1 | **PASS** | §5.1; shapes enforced; both round-trip |
| Registration and transitions idempotent and auditable | **PASS** | §5.3; deterministic ids; rerun writes nothing |
| No silent overwrite of identity or alias | **PASS** | `IdentityConflict`, `AliasConflict`, `INSERT OR IGNORE` |
| Archived sources remain eligible for identity operations | **PASS** | §6.3; 2 tests |
| Retention does not delete identity evidence | **PASS** | §6.1; import-time assertion + `test_identity_evidence_survives_a_canonical_delete` |
| Retention changes not broadened beyond T4 | **PASS** | §6.2; one new verdict; unimplementable archive check removed (§1.2) |
| Existing archival/retention semantics preserved | **PASS** | §9.1; `PreT4BehaviourPreserved` (3 tests) |
| No operational database modified | **PASS** | §11 hashes |
| No one-off migration against the real database | **PASS** | §7; default unchanged; no backfill |
| Bootstrap behaviour tested on disposable databases, safe to rerun | **PASS** | §8.1 `FuseEventsIntegration`; `tempfile` only |
| T2 and T3 work intact | **PASS** | §9.3 |
| Tests provide evidence for implemented behaviour | **PASS** | 62 new + 228 existing |
| Report and append-only backlog update present | **PASS** | this file; register appended |
| **Scheme switched on in production** | **BLOCKED — by design** | §7; owner decision, not T4's to take |

---

*Prepared 2026-11-04. T4 of the TD-20 recovery programme, on branch `fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, with T2 and T3 uncommitted and preserved. Implementation and tests only — no operational database, canonical id, observation, pipeline or workflow was modified or run.*
