# TD-20 T3 — canonical event referential integrity audits — 2026-11-04

**Status: COMPLETE.** Three read-only anti-join checks added to the existing research
integrity audit, 42 new tests, 17 of 17 negative controls passing, full suite green
(**5,743 tests, OK**). **No production or backup database was modified, no identifier
changed, no alias resolved.** T4 not started.

---

## 1. Scope and authorization

| | |
|---|---|
| Authorized | **T3 only** — additive, read-only referential-integrity checks |
| Prior state | T1 (evidence preservation) and T2 (lineage schema) complete; Design D approved |
| **Not** authorized | T4, stable identity generation, alias creation, recovery, production migration |

T3 makes dangling canonical-event references **visible and measurable**. It resolves
nothing.

---

## 2. Existing audit findings (Part 1)

`scripts/audit_research_integrity.py` (500 lines before T3) already had a sound
structure, and T3 reuses all of it rather than adding a parallel mechanism:

| Property | How T3 uses it |
|---|---|
| `open_copy()` — opens `mode=ro`, copies into memory, checks the copy | unchanged; the new checks run on the same copy |
| Checks grouped into `subsystems` / `phase_25_9d` dicts | new `canonical_references` group alongside |
| `findings` list drives `clean` and the exit code | **deliberately not joined by default** — §4.3 |
| Negative controls: *"A CHECK THAT NEVER FIRES PROVES NOTHING"* | 7 new controls added in the same style |
| `_table_exists` / `_columns` / `_scalar` helpers | reused for absent-table handling |
| Text output in a fixed 3-column layout | new section printed in the same layout |

**What was missing, and why it mattered:** the audit had exactly **one** orphan check
(`phase_25_9d.cache_hits_without_a_source`) and **no reference to `canonical_event` or
`event_id` anywhere**. Meanwhile `canonical_event_id` is stored as a durable key by
three tables and declared as a `FOREIGN KEY` by none — the fusion and research schemas
contain **zero** `FOREIGN KEY` clauses (TD-27). Nothing in the system could detect a
dangling reference, which is why 2,753 of them accumulated unnoticed and why three
weeks of investigation missed the cause: the signal was one `LEFT JOIN` away and nobody
had written the join.

**Existing behaviour preserved.** The one existing test module for the audit,
`tests/research/test_research_integrity_25_9d.py` (643 lines, 39 tests), asserts that
every negative control passes, that `len(outcomes) >= 10`, that `audit()` returns a dict
containing `phase_25_9d`, and that the audited file is byte-identical afterwards. All
four still hold; the control count rose from 10 to 17.

---

## 3. Check design (Part 2)

Added to `scripts/audit_research_integrity.py`:

```python
CANONICAL_REFERENCES = (
    ("research_observations", "event_id"),
    ("event_studies",         "event_id"),
    ("signals",               "event_id"),
)
DANGLING_SAMPLE_SIZE = 5
```

### 3.1 The anti-join

```sql
-- dangling rows
SELECT COUNT(*) FROM <table> r
LEFT JOIN canonical_events c ON c.canonical_event_id = r.<column>
WHERE r.<column> IS NOT NULL AND c.canonical_event_id IS NULL

-- dangling distinct ids, deterministically ordered
SELECT DISTINCT r.<column> FROM <table> r
LEFT JOIN canonical_events c ON c.canonical_event_id = r.<column>
WHERE r.<column> IS NOT NULL AND c.canonical_event_id IS NULL
ORDER BY r.<column>
```

### 3.2 Reported per relationship

`total_rows`, `null_references`, `non_null_references`, `matched_rows`,
`dangling_rows`, `dangling_distinct_ids`, `dangling_percent_of_non_null`,
`dangling_percent_of_total`, `dangling_sample`, and a `classification` block.

### 3.3 NULL is separated, not conflated

`r.<column> IS NOT NULL` is explicit in both queries, and NULLs get their own counter.
This is not theoretical: **`signals.event_id` is nullable** while
`research_observations.event_id` and `event_studies.event_id` are `NOT NULL`. A NULL
means *"no event was claimed"*, which is a different fact from *"an event was claimed
and is gone"*. Conflating them would inflate every report and send an investigator
hunting an event that never existed.

The percentage is taken **of non-NULL references**, so adding NULLs cannot dilute it —
one orphan out of one real reference is 100 %, however many NULLs sit beside it. Tested.

### 3.4 Determinism

`ORDER BY <column>` then `[:5]`, so two runs over one database print the same sample and
a report is reproducible. Tested explicitly, including the cap.

### 3.5 Graceful degradation

| Situation | Behaviour |
|---|---|
| Referencing table absent | `table_present: False` + a note; counted in `relationships_skipped` |
| Column absent | `column_present: False` + a note |
| **`canonical_events` absent** | **its own state**, not 2,753 orphans — calling every reference dangling would blame the data for a missing table |
| Tables present but empty | assessed, reads zero, empty sample |
| Wholly empty database | does not raise; all three skipped |
| T2 tables absent (pre-T2 database) | lineage classification reads zero, does not raise |

---

## 4. Classification and reporting (Part 3)

### 4.1 The four states, kept distinct

| State | Source | Reads on production today |
|---|---|---|
| `with_recorded_lineage_transition` | `canonical_event_aliases` (T2) | **0** — T2's tables are empty by design |
| `with_explicitly_unresolved_identity` | `canonical_event_identity.resolution_state <> 'resolved'` | **0** — not backfilled, by design |
| `recovery_candidates_in_snapshots` | `--snapshot` paths, read-only | **1,035** (observations/studies), 397 (signals) |
| `no_evidence_found` | the remainder | **131** / 131 / 24 |

The classes are deliberately **not mutually exclusive** except `no_evidence_found`: an id
may both appear in a snapshot and carry a lineage transition, and collapsing that would
lose information.

### 4.2 A snapshot match is a candidate, never a recovery

Three safeguards, each tested:

1. **A match does not reduce `dangling_rows`.** The reference is still broken; recovery
   is T6 and is not authorized.
2. **The field is named `recovery_candidates_in_snapshots`**, and the CLI help says
   *"a RECOVERY CANDIDATE — not recovered, and not recoverable"*.
3. **Not assessed is not zero.** With no `--snapshot`, the count is `None` and prints
   `NOT ASSESSED (no --snapshot given)`. *"We did not look"* and *"we looked and found
   none"* must not print the same way. An **unreadable** snapshot is likewise reported
   in `snapshots_unreadable` rather than silently treated as empty — an unreadable
   snapshot is not evidence that an id is unrecoverable.

**`no_evidence_found` is narrower than "irrecoverable".** It means *no snapshot match,
no lineage transition, no unresolved-identity record*. It does **not** consult
`fusion_decisions`, where the provenance report found membership for 1,153 of the 1,166
ids. So the 131 observations in this bucket include the **107 Tier-2** ids that *are*
reconstructable from `fusion_decisions`. The audit reports what it checked; it does not
pronounce on recoverability.

### 4.3 Current integrity vs historical recoverability vs future resolution

The three are separated by construction:

- **Current referential integrity** — `dangling_rows`, `matched_rows`, percentages.
  What is broken now.
- **Historical recoverability** — the snapshot classification. Opt-in, labelled as
  candidates, and absent unless snapshots are supplied.
- **Future alias resolution capability** — the lineage/identity classification. Reads
  zero today and is tested with rows present, so T4 inherits a working check rather
  than an untested one.

### 4.4 A clean verdict cannot hide the orphans

This was the sharpest design question. The brief requires both *"existing audit
behaviour is preserved"* and *"do not make a clean audit result depend on silently
ignoring known historical orphans"*.

Promoting 2,753 known orphans to `findings` by default would turn the command
permanently red and change the exit code every existing caller relies on — before T6
can possibly fix them. Instead:

1. Dangling references are **not findings by default**, so the exit-code contract is
   unchanged.
2. They are **always reported** in their own section, in both text and JSON.
3. **The summary line names them**, so `CLEAN` can never be read as "no orphans":

```
RESEARCH INTEGRITY: CLEAN  [+2753 DANGLING canonical reference(s) across 3
relationship(s) -- reported, not gated; pass --fail-on-dangling-references to gate]
```

4. **`--fail-on-dangling-references`** promotes them to findings on demand — which is
   what T8 will want once recovery has brought the count down to the explicitly
   unresolved remainder.

Nothing is silently ignored, and nothing existing changed.

---

## 5. Before / after audit output

### 5.1 Before T3

The audit printed the `experiments`, `autoresearch`, `challengers` and `phase_25_9d`
groups, the boundary count and the two ledger lines, then
`RESEARCH INTEGRITY: …`. **No canonical-event reference was mentioned anywhere**, and no
check in the file referenced `canonical_event` or `event_id`.

### 5.2 After T3, against the preserved run #19 production snapshot

```bash
PYTHONPATH=src python scripts/audit_research_integrity.py \
  --db  ".../marketlens-db-latest-run19-41799034857-2026-11-04.db" \
  --snapshot ".../marketlens-corpus-v2-snapshot-2026-10-04-preserved-2026-11-04.db" \
  --snapshot ".../marketlens-local-snapshot-2026-09-11-preserved-2026-11-04.db"
```

```
canonical     canonical_events_present                                True
canonical     canonical_event_count                                   137
canonical     research_observations.event_id total_rows               1303
canonical     research_observations.event_id matched_rows             137
canonical     research_observations.event_id null_references          0
canonical     research_observations.event_id dangling_rows            1166 (89.49% of non-null)
canonical     research_observations.event_id dangling_distinct_ids    1166
canonical     research_observations.event_id dangling_sample          ce-00e28035f85a9550, ce-0106919b99c6c1eb, ce-0110957b5242d979, ce-0176d950a5ee9886, ce-01a8ea71d8c2a5ad
canonical     research_observations.event_id with_lineage_transition  0
canonical     research_observations.event_id explicitly_unresolved    0
canonical     research_observations.event_id recovery_candidates_in_snapshots 1035
canonical     research_observations.event_id no_evidence_found        131
canonical     event_studies.event_id total_rows                       1303
canonical     event_studies.event_id matched_rows                     137
canonical     event_studies.event_id dangling_rows                    1166 (89.49% of non-null)
canonical     event_studies.event_id dangling_distinct_ids            1166
canonical     event_studies.event_id recovery_candidates_in_snapshots 1035
canonical     event_studies.event_id no_evidence_found                131
canonical     signals.event_id total_rows                             545
canonical     signals.event_id matched_rows                           124
canonical     signals.event_id null_references                        0
canonical     signals.event_id dangling_rows                          421 (77.25% of non-null)
canonical     signals.event_id dangling_distinct_ids                  421
canonical     signals.event_id recovery_candidates_in_snapshots       397
canonical     signals.event_id no_evidence_found                      24
RESEARCH INTEGRITY: 1 FINDING(S)  [+2753 DANGLING canonical reference(s) across 3 relationship(s) -- reported, not gated; pass --fail-on-dangling-references to gate]
```

**The single finding is pre-existing and not from T3:** `experiments.duplicate_comparisons: 18`,
from the existing `experiments` subsystem check. With `--fail-on-dangling-references`
it would be 4 findings.

---

## 6. Baseline comparison against 2026-11-04

| Relationship | Rows (baseline) | Rows (audit) | Dangling (baseline) | Dangling (audit) | Match |
|---|---:|---:|---:|---:|---|
| `research_observations.event_id` | 1,303 | **1,303** | 1,166 | **1,166** | ✅ |
| `event_studies.event_id` | 1,303 | **1,303** | 1,166 | **1,166** | ✅ |
| `signals.event_id` | 545 | **545** | 421 | **421** | ✅ |
| `canonical_events` | 137 | **137** | — | — | ✅ |

**Exact reproduction of all seven figures**, by an independent implementation inside the
audit rather than the ad-hoc scratch queries that produced the baseline.

**Independent corroboration of the Tier-1 count:** `recovery_candidates_in_snapshots`
= **1,035**, which is the Tier-1 figure from
`CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md` §7.1, reached here by a
different route (set intersection against two snapshots, inside the audit) than the
original (per-event hash re-derivation in a scratch script). And `no_evidence_found` =
**131** = the design report's 107 + 20 + 4 Tier-2/3/4 ids exactly.

**These figures are a historical baseline, not an expectation.** The checks compute from
whatever database they are given; nothing hard-codes 1,166 or 137.

---

## 7. Test commands and results

### 7.1 New targeted tests

```bash
PYTHONPATH=src python -m unittest tests.research.test_canonical_reference_integrity
```

**`Ran 42 tests in 11.973s — OK`**

| Group | Tests | Covers |
|---|---|---|
| `ValidReferences` | 4 | all references resolve → zero dangling; all three assessed |
| `DanglingReferences` | 4 | each relationship sees its own orphan and does not implicate the others |
| `NullReferences` | 3 | NULL counted as NULL; percentages undiluted; both reported separately |
| `EmptyAndMissingTables` | 4 | empty tables, absent tables, absent `canonical_events`, empty database |
| `DistinctCountsAndSamples` | 4 | rows ≠ distinct ids; sample sorted, deterministic, capped |
| `Classification` | 8 | not-assessed vs zero, candidate not recovery, per-snapshot attribution, unreadable snapshot, lineage + unresolved rows, pre-T2 database |
| `ReadOnlyBehaviour` | 4 | audited file byte-identical; seeded rows unchanged; no lineage row created; snapshot unmodified |
| `ReportIntegration` | 9 | new section present, old keys preserved, flag off/on, notice text, JSON round-trip, printer branches |
| `NegativeControlsStillPass` | 2 | all controls pass; the 7 canonical controls exist |

### 7.2 Negative controls

```bash
PYTHONPATH=src python scripts/audit_research_integrity.py --negative-controls
```

**`negative controls: 17/17 passed`** (10 before T3). The seven added:

```
PASS detects a dangling research_observations.event_id
PASS detects a dangling event_studies.event_id
PASS detects a dangling signals.event_id
PASS counts a NULL reference as NULL, not as dangling
PASS valid canonical references read zero dangling
PASS a snapshot match is a recovery candidate, still dangling
PASS no snapshot given reports not-assessed, not zero
```

Each per-relationship control asserts that the other two stay at zero — a single orphan
must locate itself, not light up all three.

### 7.3 Existing audit tests, alongside the new ones

```bash
PYTHONPATH=src python -m unittest tests.research.test_canonical_reference_integrity \
                                  tests.research.test_research_integrity_25_9d
```

**`Ran 81 tests in 27.925s — OK`** (42 new + 39 existing).

### 7.4 Full regression, exactly as CI runs it — run twice

```bash
PYTHONPATH=src python -m unittest discover -s tests -t .
```

| Run | Started (local) | Ended (local) | Duration | Tests | Failures | Errors | Skipped | Exit |
|---|---|---|---|---:|---:|---:|---:|---:|
| 1 | — | — | **1197.184 s** | **5,743** | **0** | **0** | **1** | **0** |
| 2 | **14:43:17** | **~15:03:59** | **1215.707 s** | **5,743** | **0** | **0** | **1** | **0** |

```
Ran 5743 tests in 1197.184s
OK (skipped=1)

Ran 5743 tests in 1215.707s
OK (skipped=1)
```

| | |
|---|---|
| Tests | **5,743** = 5,701 after T2 **+ 42** new |
| Failures / errors | **0 / 0** in both runs |
| Skips | **1** (optional dependencies are installed locally; CI reports 154) |
| Exit code | **0** in both runs |

Run 2 was executed as a single process, PID **22272**, started 2026-11-04 14:43:17 local
(12:43:17 UTC). No second suite process was started alongside it, and no code or test
was modified while it ran.

### 7.5 Runtime: the slowdown is environmental, not T3

The suite took **1197 s** and **1216 s**, against **474 s** for the same command after
T2. Two runs 18 s apart are **not variance**, so this needed settling rather than
hand-waving. Direct measurements:

```
negative_controls(): 2.9 s for 17 controls      (so my 2 extra calls cost ~6 s, not ~725 s)
tests.research.test_canonical_reference_integrity: 42 tests in 11.973 s standalone
```

42 tests that run in 12 s cannot account for +725 s. The decisive test was to re-time
modules **T3 does not touch**, against runtimes recorded earlier in the same session:

| Module set | Recorded earlier | Re-timed now | Factor | Touched by T3? |
|---|---:|---:|---:|---|
| `tests.data_access.test_canonical_identity_schema` (51 tests) | 0.086 s | **0.276 s** | **3.2×** | **No** |
| Six script/data-access modules (123 tests) | 36.669 s | **142.465 s** | **3.9×** | **No** |
| `tests.research.test_canonical_reference_integrity` (42 tests) | 11.973 s | 19.311 s | 1.6× | Yes (new) |
| Full suite | 474 s | ~1206 s | 2.5× | — |

**Code T3 never touches slowed by 3.2–3.9×, which is more than the suite average.** That
rules T3 out as the cause: a regression in the audit module cannot slow down
`test_fuse_events` or the T2 schema tests, neither of which imports it.

The machine is globally ~3–4× slower than when the 474 s baseline was taken. The most
likely cause is this session's own file activity rather than anything in the repository:
a 311 MB download plus 713 MB of database copies written into
`C:\Users\GeorgetaS\Documents\MarketLensBackups\` during T1, on a volume at **93 %**
capacity, with on-access antivirus scanning newly written files. **Stated as the probable
cause, not a verified one** — I did not inspect antivirus activity or disk queue depth,
and doing so is outside T3.

**Nothing in T3 scales with the suite.** The three checks run once per `audit()` call,
are a handful of indexed counts, and only two test modules import the audit at all.
**CI timing should be read from CI, not from these numbers.**

**Correction to an earlier statement of mine:** mid-task I attributed the first 1197 s
run to "machine variability". Two consistent runs show it is a sustained degradation,
not variance. The conclusion that T3 is not responsible is unchanged, but it now rests
on the untouched-module measurements above rather than on an assumption about noise.

---

## 8. Files changed

| File | Change |
|---|---|
| `scripts/audit_research_integrity.py` | **+491 / −5** — the three checks, classification, two printers, two CLI flags, 7 controls |
| `tests/research/test_canonical_reference_integrity.py` | **new**, 598 lines, 42 tests |
| `docs/TD20_T3_…_2026_11_04.md` | **new** — this report |
| `docs/TECHNICAL_DEBT_REGISTER.md` | appended |

The 5 deleted lines are the `audit()` signature, its return dict, and three `main()`
lines, each replaced by a superset. **No existing check, control, helper or output line
was removed.**

### 8.1 T2 work preserved (Part 5)

The working tree was inspected before any change and verified after:

| | Before T3 | After T3 |
|---|---|---|
| `src/data_access/canonical_identity_schema.py` | 340 lines | **340 lines** |
| `tests/data_access/test_canonical_identity_schema.py` | 663 lines | **663 lines** |
| `initialize_canonical_identity_schema` references in `fusion_schema.py` | 2 | **2** |
| `src/data_access/fusion_schema.py` diff | +11 | **+11** |
| HEAD | `f224abc` | **`f224abc`** |
| Branch | `fix-historical-retention` | **`fix-historical-retention`** |

**Nothing was reset, stashed, overwritten or discarded, and nothing was committed or
pushed.** T3 changes are isolated to two files, both named above.

---

## 9. Read-only confirmation

| Constraint | Status |
|---|---|
| Checks are read-only | **Held.** `SELECT`/`COUNT` only; the audit already copies the database into memory |
| Never create, update or delete records | **Held.** No `INSERT`/`UPDATE`/`DELETE`/`CREATE` added |
| Never resolve or rewrite aliases | **Held.** The lineage tables are read for classification only |
| Never infer a replacement canonical event | **Held.** A snapshot match is a *candidate*, and `dangling_rows` is unchanged by it |
| Never change historical IDs | **Held.** No identifier written anywhere |
| Snapshots opened read-only | **Held.** `file:…?mode=ro`; tested byte-identical afterwards |
| Production / backup databases unmodified | **Held.** The audit ran against the *preserved backup copy*; `open_copy` opens `mode=ro` |
| `PRAGMA foreign_keys` not enabled globally | **Held.** Not touched — remains a TD-27 decision |
| No pipeline run, no workflow dispatched | **Held.** |
| Feature computation, `_clean_rows`, gates, thresholds | **Held.** Untouched |

Four independent read-only proofs are in the tests: the audited file is byte-identical
afterwards, seeded rows are unchanged, the three lineage tables still hold zero rows,
and a supplied snapshot is byte-identical too.

---

## 10. Acceptance criteria

| # | Criterion | Evidence |
|---|---|---|
| 1 | All three relationships audited | §5.2 — all three printed with full counts |
| 2 | NULL and dangling distinguished | §3.3; 3 dedicated tests; 1 negative control |
| 3 | Counts and examples deterministic | §3.4 — `ORDER BY` + cap; determinism tested |
| 4 | Historical orphans remain visible | §4.4 — own section **and** named in the summary line |
| 5 | All tests pass | **5,743 OK**, 0 failures, 0 errors |
| 6 | Existing audit behaviour preserved | §2 — all four existing assertions hold; controls 10 → 17; exit-code contract unchanged |
| 7 | No production data or identifiers modified | §9 |
| 8 | T2 changes intact | §8.1 |

**All eight met.**

---

## 11. Limitations and dependencies for T4

1. **`no_evidence_found` is not "irrecoverable".** It does not consult
   `fusion_decisions`, so the 131 observations in that bucket include the 107 Tier-2 ids
   that *are* reconstructable. Adding a `fusion_decisions` membership check would
   sharpen it; that was not in T3's scope.
2. **The lineage and unresolved-identity classifications read zero today**, because T2's
   tables are empty by design. They are tested with rows present, so they will work when
   T4 starts writing — but they have never run against real transition data.
3. **Snapshot classification is opt-in and matches by id only.** It does not verify that
   the snapshot's membership re-derives the id, which is the stronger test the provenance
   report used. An id match is the weakest form of corroboration, and is labelled a
   candidate accordingly.
4. **The checks do not detect the reverse direction** — a canonical event no observation
   references. That is not an integrity defect and was deliberately left out.
5. **Nothing runs the audit automatically.** TD-22 stands: no workflow invokes any audit
   script, so these checks will only report when someone runs them. Wiring the audit
   into CI is a separate decision, not T3.
6. **`--fail-on-dangling-references` is off by default** (§4.4). T8 should turn it on
   once recovery has reduced the count to the explicitly unresolved remainder; leaving it
   off forever would let a *new* orphan hide among the historical ones.
7. **T4 dependencies now satisfied by T3:** a measured baseline to verify against
   (1,166 / 1,166 / 421), a classification that distinguishes a recorded rename from a
   genuine absence, and a gate flag to turn on when the numbers should be zero.

**Stopping here. T4 awaits explicit owner approval.**

---

*Prepared 2026-11-04. T3 of the TD-20 recovery programme, on branch `fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, with T2 uncommitted and preserved. Audit executed against the preserved backup copy of run #19 (`41799034857`), SHA-256 `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d`, opened read-only. Checks and tests only — no production database, canonical id or observation was modified.*
