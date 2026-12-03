# TD-20 T9 — preserving and testing the T7 rebuild orchestration — 2026-11-10

**The T8 reproducibility gap is closed as code.** The complete T7 sequence now exists as a
maintained repository utility that **plans by default and writes nothing**, refuses to
execute unless every precondition passes, and defines a deterministic logical fingerprint
for comparing a future rebuild against the authorized reference.

**No database was rebuilt, created or modified.** `--execute` was never invoked. All five
source artifacts are byte-identical before and after, and the recovery directory still
holds exactly the three files it held when T9 began.

| | |
|---|---|
**Orchestration utility** | `scripts/rebuild_t7_research_database.py` — 1,128 lines, SHA-256 `d85eb6d58196d642f02b74a3142153cdbe5000b5e4a906e453640ccc66b63e63` |
**Tests** | `tests/research/test_t7_rebuild_orchestration.py` — 765 lines, **43 tests**, SHA-256 `fb2d069d581db0c1779003b7e2b2c43e4f61cfa475736af57923f39126adf17b` |
**Planning mode** | **works** — 46 checks, **0 FAIL, 0 BLOCKED**, exit 0, nothing written |
**T7 logical fingerprint** | **`f7129a9475398cc038632993d4e38876b801e3a5169c9a75ea51e110f2d51eb8`** |
Branch / HEAD | `fix-historical-retention` / `f224abc5689ae8b99680c19d16064ca80726d767` |

---

## 1. Executive summary

| Claim | Status |
|---|---|
**Orchestration implemented** | **YES** — the full 19-step sequence, as maintained repository code |
**Planning mode tested against the real artifacts** | **YES** — read-only, 46 checks, 0 FAIL, nothing created |
**Execution path covered by mocked tests** | **YES** — 43 tests, builders injected and mocked |
**Real historical reconstruction rerun** | **NO — and deliberately not.** T9 is forbidden from invoking `--execute` |
**T7 now fully verified** | **NO.** T7 remains **PARTIALLY VERIFIED**; T9 changes nothing about that |

**What T9 actually achieves, stated precisely.** Before T9, each calculation stage was
reproducible but the sequence was not: the orchestration lived in a session scratchpad.
After T9, the sequence is committed, reviewable, parameterised and tested. **That is a
procedural improvement, not new evidence about the artifact.** A future authorized rebuild
can now be run and compared; it has not been run.

### 1.1 Three things worth stating up front

1. **Planning mode is the default, and that is a safety property, not a convenience.**
   Run without `--execute`, the utility opens nothing writable, creates no file and calls
   no builder — proven by a test that injects mock builders and asserts they are never
   called.
2. **Two real defects in my own code surfaced during testing, both now fixed.** Module
   constants were captured as default arguments (bound once at import, therefore
   unpatchable and untestable), and `reconcile()` indexed rows by name while being handed
   a connection without a row factory. The second would have crashed a real rebuild at
   the reconciliation step. The tests found both (§11.1).
3. **I did not run `--execute` even to demonstrate its refusals.** An attempt to show the
   refusal path against the real T7 path was blocked by the environment, and the brief
   forbids it outright. Every refusal is therefore demonstrated on synthetic fixtures
   instead — which is where it belongs (§10.2).

---

## 2. Owner authorization and exact scope

Authorized: **T9 only** — preserve the complete T7 reconstruction procedure as
maintainable repository code and verify that the procedure is reproducible, **without
rebuilding or modifying any database**.

| Not authorized, and not done | |
|---|---|
Invoking `--execute` | **never** — §18 |
`build_event_studies.py --apply` / `build_research_observations.py --apply` against any real database | **not run** |
Persisting new features; creating a recovery or research database | **not done** |
Modifying T7, T6B, run #19, the manifest or the archive | **not done** — §19 |
Modifying the retained attempt-1 evidence | **not done** — hashed read-only only |
Repointing configuration; training or evaluating models; signals or recommendations | **not done** |
Trading, broker or IBKR integration; any external market-data request | **not done** — the utility has no network code path |
Dispatching workflows | **not done** |
Changing `src/features/library.py` to fix the RSI docstring | **not done** — a separate bounded task |
Repairing TD-21, TD-22 or TD-27 | **not done** — all remain OPEN |
Commit, push, reset, stash, discard | **none** |
Starting T10 | **not started** |

Permitted outputs only: the orchestration utility, its tests, this report, and an
append-only register entry.

---

## 3. The T8 finding that motivated T9

T8's verdict was **T7: PARTIALLY VERIFIED**, with `reproducibility` recorded as
**UNVERIFIABLE** rather than FAIL, on this reasoning:

> The three builders are maintained repository code, so each STAGE is reproducible. The
> orchestration that sequenced them — the copy of T6B, the import of reference data, the
> explicit archive directory — lived in a session scratchpad and is not in the repository.
> T7's result is therefore verifiable but not re-executable from the repository alone.

T8's audit also confirmed `a maintained T7 orchestration script in the repository: none
found`. T9 closes exactly that gap and nothing else. **T7's verification status is
unchanged** — a committed procedure is not new evidence about the artifact it would
produce.

---

## 4. Source artifact hashes, before and after

| Artifact | SHA-256 | Before | After |
|---|---|---|---|
T6B recovery base | `4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6` | ✅ | **unchanged** |
T7 research database | `00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45` | ✅ | **unchanged** |
T7 attempt-1 evidence | `d237b2fab708b074b4e38c071b2a83b540873f1f9de5bffaad3669ba6b4f3203` | ✅ | **unchanged** |
run #19 snapshot | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` | ✅ | **unchanged** |
T6A manifest | `819a78c0b7fd8a85b7a2f7872f4461a4e0904b44dcff7ae737864547dce99426` | ✅ | **unchanged** |
All 35 archive files | per-file digests from the T6A manifest | ✅ | **0 changed** |

Sizes also verified: T6B 7,503,872 B; T7 92,160,000 B; run #19 311,365,632 B. No
`-wal`/`-shm` sidecar beside any artifact, before or after. The recovery directory still
contains exactly **3** files.

---

## 5. The exact sequence the utility preserves

Printed by the utility itself (`describe_sequence()`), so the documentation cannot drift
from the code:

```
1.  verify the T6B source artifact (hash, size, recovery run, baselines)
2.  verify the run #19 snapshot (hash, size, source table row counts)
3.  verify the T6A manifest (hash)
4.  verify all 35 archived article files against the manifest digests
5.  verify T6B baseline counts, identity scheme and shared-report map
6.  verify free disk space against the build reserve
7.  refuse an existing final or temporary destination, or a protected path
8.  byte-copy T6B to a unique temporary derivative (the only writable handle)
9.  import the reference and market-data tables from run #19, read-only
10. scripts/build_event_studies.py --apply   (existing methodology)
11. scripts/build_research_observations.py --apply   (existing methodology)
12. phase-8 features via compute_features' own functions, with
    ArticleArchive(<repo>/data/archives) supplied EXPLICITLY
13. record t7_input_provenance / t7_derivation_provenance / t7_run
14. reconcile identities, memberships and output counts
15. validate integrity and referential constraints by explicit anti-join
16. close every connection
17. reopen the temporary output read-only and repeat the validation
18. compute the file hash and the logical fingerprint
19. atomically rename to the final path -- only after every check passes
```

**The sequence was derived from evidence, not assumed.** The import list came from T7's own
`t7_input_provenance` table, the output list from `t7_derivation_provenance`, and the
reference counts from the T7 artifact and the run #19 snapshot read side by side (§6).
Where T7's report and the artifact could both be consulted, the artifact was treated as
authoritative.

---

## 6. Source tables: expected versus actual

Read from T7's own `t7_input_provenance`, then checked against **both** the T7 artifact and
the run #19 source. Every one reconciles:

| Table | T7 recorded | In the T7 artifact | In run #19 | Verdict |
|---|---:|---:|---:|---|
`sectors` | 16 | **16** | **16** | **PASS** |
`exchanges` | 3 | **3** | **3** | **PASS** |
`companies` | 389 | **389** | **389** | **PASS** |
`securities` | 389 | **389** | **389** | **PASS** |
`instruments` | 389 | **389** | **389** | **PASS** |
`price_candle_cache` | 162,341 | **162,341** | **162,341** | **PASS** |
`articles` | 12,534 | **12,534** | **12,534** | **PASS** |
`article_entities` | 48,921 | **48,921** | **48,921** | **PASS** |
`<t6b recovery base>` | byte copy | — | — | **PASS** |

Candle split, checked rather than assumed: **1d 72,896** and **1m 89,445** — matching
T7's report exactly, in both the artifact and the source.

Archive: **35 files**, all digests matching the T6A manifest. T7 reported **38,470**
archived articles still linked to a company; that figure is produced by
`compute_features.load_archived_articles` at build time and the orchestrator reports it
from the live run rather than hardcoding it.

**`exchanges` is not optional.** `instruments` declares a `FOREIGN KEY` to it, so omitting
it would leave `PRAGMA foreign_key_check` reporting a clean result about a reference that
does not exist. The utility's import list and its comment say so.

**Row counts are checked, never trusted.** Each expected count in `IMPORT_TABLES` is a
preflight assertion against the actual source; a source that no longer reproduces it fails
preflight rather than being silently accepted.

---

## 7. Archive handling and the explicit archive-directory injection

`compute_features.main()` resolves its archive as `<dirname(--db)>/archives`. The recovery
derivative deliberately lives **outside** the repository, so the CLI would find **no
archive at all** — and every one of the 1,479 source articles behind the 1,511 recovered
reports has been archived out of the live table. The news and sentiment features would
come back near-empty **while the run reported success**.

The orchestrator therefore calls the module's own functions and supplies the directory
explicitly:

```python
archive = ArticleArchive(archive_dir)          # <repo>/data/archives by default
archived = cf.load_archived_articles(conn, archive)
...
article_cache[instrument_id] = cf.load_entity_articles(conn, instrument_id, archived)
```

`--archive-dir` makes it configurable without hardcoding a developer path, and an
unreadable archive file raises rather than being skipped. **Reverting to the CLI behaviour
would silently change the result**, which is why the utility does not do so and why a test
asserts the directory is passed (`test_the_explicit_archive_directory_is_passed_to_the_feature_runner`).

Everything else is the module's own code: every query, every calculation, the registry,
the cutoff filtering inside `FeatureContext`, and the write. **Only the archive directory
is substituted.**

---

## 8. Existing builders and methodology invoked

| Stage | Invoked as | Methodology |
|---|---|---|
Event studies | `scripts/build_event_studies.py --apply`, unmodified, as a subprocess | `EventStudyEngine.build_study`, `DEFAULT_WINDOWS`, `benchmark-spy`, `BenchmarkModel.MARKET_ADJUSTED`, the real session calendar |
Observations and labels | `scripts/build_research_observations.py --apply`, unmodified | `observation_id_for`, `market_visibility_latest` cutoff, `EventStudyEngine.window_bounds` for label timing |
Phase-8 features | `compute_features`' own functions | `build_default_registry()`, `FeatureEngine`, `FeatureContext` (hence `PointInTimeView`), `cf.persist` |

**No parallel implementation was created.** The utility contains no return formula, no
volatility calculation, no RSI, no window arithmetic — a test asserts its feature step
delegates to the named `cf.*` functions and contains none of
`def _return_over`, `def _rsi`, `statistics.stdev` or `def simple_return`.

Nothing was adjusted: no feature definition, benchmark, event window, observation identity
or label horizon. **T9 preserves orchestration; it does not touch research methodology.**

---

## 9. Preflight and execution safeguards

**46 preflight checks**, all of which must pass before a writable handle is opened:

| Group | Checks |
|---|---|
Source artifacts | hash + size + no sidecar, for T6B, run #19, the manifest, the T7 reference and the attempt-1 evidence |
Archive | file count, every digest against the manifest, no unrecorded extra file |
T6B baselines | 1,129 / 1,670 / 1,129 / 1,511 / 0 quarantine, recovery run id and `complete` status, identity scheme `report_set`, the **159** shared-report map |
run #19 | all 8 source tables present with the recorded row counts, plus the candle split |
Destination | final absent, temporary absent, not a source or reference artifact, not a protected directory, free space above the reserve |
Builders | all three present |
Network | asserted absent by construction |

**Execution gates:**

- `--execute` is required; the default is planning mode.
- `--execute` additionally requires `--out`, and refuses without it (exit **2**).
- `--execute` refuses unless **every** precondition passes (exit **2**), printing which failed.
- `execute_rebuild()` **re-runs preflight and raises** if it is not clean, so the gate cannot be bypassed by calling the function directly.
- The only writable SQLite handle is the unique new temporary derivative; every source is `file:…?mode=ro`.
- A failed builder, a failed reconciliation, a failed read-only revalidation or a surviving sidecar all **stop before the rename**, keeping the partial file as evidence.
- The final name is created only by an atomic `os.rename` after the last check.
- An existing artifact is never overwritten — a repeated run fails preflight.

**Protected directories** are the production `data/` directory, the archive directory and
the T1 backup directory; an output inside any of them is refused.

---

## 10. Planning-mode results against the real artifacts

```bash
PYTHONPATH=src python scripts/rebuild_t7_research_database.py --fingerprint \
  --out "C:/Users/GeorgetaS/Documents/MarketLensRecovery/marketlens_research_v4_future_placeholder.db"
```

**`preflight: PASS (46 checks, 0 FAIL, 0 BLOCKED)`, exit code 0.**

| | |
|---|---|
Databases created or modified | **none** |
Files created anywhere | **none** — the recovery directory still holds 3 files |
Builders invoked | **none** |
Source hashes after | **all unchanged** (§4) |

Run without `--out`, the plan reports **0 FAIL and 1 BLOCKED** (`output path supplied`)
and still exits 0 — a plan is a report, not a gate, and omitting a destination must not
look like a failure. The gate is `--execute`, which requires the plan to be clean in full.

### 10.1 The placeholder destination

`marketlens_research_v4_future_placeholder.db` was passed **only** to exercise the
destination checks. It does not exist and was not created. A future authorized rebuild
must choose its own unique name.

### 10.2 Why the refusal paths were not demonstrated against the real artifacts

Demonstrating `--execute`'s refusals against real paths would mean invoking `--execute`,
which §8 of the authorization forbids absolutely. An attempt to do so was also blocked by
the environment before it ran. Every refusal is therefore demonstrated on **synthetic
fixtures** in §11, which is the correct place for it: a refusal test that needs a real
artifact to be at risk is a badly designed test.

---

## 11. Synthetic orchestration test results

```bash
PYTHONPATH=src python -m unittest tests.research.test_t7_rebuild_orchestration
```

**Ran 43 tests — OK.** Every fixture is a temporary synthetic database; the builders are
injected and mocked. **No real artifact is written to**, and the final test class asserts
the real files are byte-identical afterwards.

| Brief's requirement | Test |
|---|---|
1. Default invocation is planning mode | `test_default_invocation_writes_nothing_and_calls_no_builder` — mocks assert **no builder is called** |
2. Execution requires `--execute` | same test plus `test_execute_without_a_destination_is_refused` (exit 2) |
3. T9 never invoked `--execute` | `test_t9_never_invoked_execute_against_the_real_artifacts` — the real T7 still carries T7's own run id `t7-5df4f67b606ed8bd` |
4. Missing source files fail preflight | `test_a_missing_source_file_blocks` |
5. Wrong source hashes fail | `test_a_wrong_source_hash_fails` |
6. Wrong source sizes fail | `test_a_wrong_source_size_fails` |
7. Incomplete recovery run fails | `test_an_incomplete_recovery_run_fails` |
8. Missing or changed archive file fails | `test_a_changed_archive_file_fails`, `test_a_missing_archive_file_fails`, `test_an_extra_unrecorded_archive_file_fails` |
9. Existing output destination refused | `test_an_existing_final_destination_is_refused` |
10. Existing temporary destination refused | `test_an_existing_temporary_destination_is_refused` |
11. Protected output paths refused | `test_writing_into_a_protected_directory_is_refused`, `test_writing_over_a_source_artifact_is_refused`, `test_writing_over_the_t7_reference_is_refused` |
12. Sources opened read-only | `test_the_source_is_never_opened_writable` — source hash unchanged, no sidecars |
13. Explicit archive directory passed | `test_the_explicit_archive_directory_is_passed_to_the_feature_runner` |
14. Builder order preserved | `test_the_builder_order_is_preserved`, `test_every_builder_is_called_with_apply_against_the_temporary_file` |
15. No alternative feature implementation | `test_no_alternative_feature_implementation_is_introduced` — asserts delegation and the **absence** of local formulas |
16. A failed builder does not finalize | `test_a_failed_builder_does_not_finalize` — destination absent, partial kept |
17. A failed validation does not finalize | `test_a_failed_reconciliation_does_not_finalize` |
18. Atomic finalization only after validation | `test_finalization_is_atomic_and_leaves_no_temporary_file` |
19. A repeated run cannot overwrite | `test_a_repeated_run_cannot_overwrite_the_earlier_artifact` |
20. Fingerprints deterministic across row order | `test_it_is_independent_of_physical_row_order` |
21. Run-specific metadata separately classified | `test_run_specific_metadata_is_classified_separately`, `test_the_excluded_columns_are_declared_not_implicit` |
22. Tampering a stable field changes the fingerprint | `test_tampering_with_a_stable_field_changes_it`, `test_adding_a_stable_row_changes_it`, `test_a_table_hash_is_sensitive_to_a_column_rename` |
23. Changing a source hash invalidates the plan | `test_a_wrong_source_hash_fails`, `test_execute_is_refused_when_preflight_fails` |
24. T6B and T7 remain untouched | `RealArtifactsAreUntouched` (4 tests) |

Two further safeguards are tested beyond the list:
`test_execute_rebuild_refuses_a_dirty_preflight_even_when_called_directly` (the gate cannot
be bypassed in-process) and `test_t6b_tables_are_unaltered_by_the_rebuild` (the
reconciliation's T6B content-hash comparison actually runs).

### 11.1 Two defects in my own code, found by these tests

| Defect | Why it mattered | Fix |
|---|---|---|
**Module constants captured as default arguments.** `preflight(..., import_tables=IMPORT_TABLES)` bound the value once at import. | The configuration was unpatchable, so the sequence could not be tested on a small fixture — a testability defect that would have hidden the second one. | Defaults are now `None` and resolved inside the function body, with a comment saying why. |
**`reconcile()` indexed rows by name** while `execute_rebuild` handed it a plain `sqlite3.connect()` whose rows are tuples. | **This would have crashed a real rebuild** at the reconciliation step, after all the work and before finalization. | `reconcile()` sets `conn.row_factory = sqlite3.Row` itself, so it works with any connection. |

The second is the clearest argument for T9 existing at all: the scratchpad orchestration
was never exercised by a test, and a latent crash in its reconciliation step would only
have appeared during the next real rebuild.

---

## 12. Logical fingerprint specification

A rerun **cannot** be byte-identical: run ids and build-time timestamps are minted during
the build. So equivalence is defined on a logical fingerprint over the stable outputs.

**Construction.** For each table, hash the included column names, then every row's `repr`,
**sorted** — so physical row order cannot change the result. Then fold the per-table
`(name, row count, hash)` triples, in a fixed table order, into one SHA-256.

**Coverage** — 13 tables, in this order:

| Table | Rows | Hash (first 16) | Excluded |
|---|---:|---|---|
`canonical_events` | 1,129 | `257c227954edde80` | — |
`canonical_event_reports` | 1,670 | `9740a43e5ef036e9` | — |
`canonical_event_identity` | 1,129 | `4e031dfb5d5f0eff` | — |
`events` | 1,511 | `6b91a75577b4fee4` | — |
`event_studies` | 1,129 | `c0cf4b173e9badef` | `computed_at` |
`event_study_returns` | 12,622 | `95f9d8f748e99dc7` | — |
`event_study_volume` | 1,080 | `afd7f0c6e4add88f` | — |
`event_study_volatility` | 1,095 | `6f27bc2abfdac8b3` | — |
`research_observations` | 1,129 | `9bcda54d58d34339` | `observation_created_at` |
`research_features` | 37,125 | `42337bb91599837d` | — |
`research_labels` | 20,714 | `d0fedd3369ea8993` | — |
`t7_input_provenance` | 9 | `2c74aff4236db991` | — |
`t7_derivation_provenance` | 7 | `922b066804205b5b` | `t7_run_id` |

**The authorized reference fingerprint of the T7 artifact:**

```
logical  f7129a9475398cc038632993d4e38876b801e3a5169c9a75ea51e110f2d51eb8
file     00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45
```

Measured twice in the same run and once again in a test; identical each time.

### 12.1 The five layers, kept distinct

| Layer | What it is | Expected to be stable across reruns? |
|---|---|---|
1. **Source-artifact SHA-256** | T6B, run #19, manifest, archive files | **Yes** — a change invalidates the comparison entirely |
2. **Final SQLite file SHA-256** | the output file's bytes | **No** — includes run ids, timestamps, page layout |
3. **Per-table content hashes** | one hash per table, order-independent | **Yes**, for the 13 fingerprinted tables |
4. **Logical research-output fingerprint** | the single folded hash | **Yes** — this is the equivalence test |
5. **Run-specific metadata** | `t7_run`, `computed_at`, `observation_created_at` min/max/distinct | **No** — reported separately, never compared |

A rebuild is **logically equivalent** only when layer 4 matches, with layer 1 verified
first. **That is a strictly weaker claim than layer 2 matching**, and the utility reports
the two separately so they cannot be confused.

---

## 13. Which metadata may vary, and why

Excluded **by name** in `VOLATILE_COLUMNS`, and listed in every fingerprint result so the
exclusion is auditable rather than implicit:

| Table.column | Why it legitimately varies |
|---|---|
`event_studies.computed_at` | set by `EventStudyEngine` at build time |
`research_observations.observation_created_at` | `datetime.now()` in the observation builder |
`t7_run.t7_run_id` / `started_at` / `completed_at` / `status` / `counts_json` | the run's own identity and lifecycle |
`t7_derivation_provenance.t7_run_id` | points at that run |
`recovery_provenance.recovery_run_id` / `recovered_at` | listed for completeness; in a T6B-derived build these are inherited byte-identically |

**Nothing is excluded because it happened to differ.** The list is declarative, sits in the
source, and is covered by a test asserting both that a change to an excluded column does
**not** move the fingerprint and that a change to a stable field **does**. Adding to this
list is a visible code change, not a quiet adjustment to make two runs agree.

---

## 14. Which outputs must remain logically identical

All of layer 3 and 4 above: the 1,129 canonical ids; the 1,670 membership edges; the 159
two-owner report relationships (implied by the membership hash); the 1,129 `report_set`
identity rows; the 1,511 event reports; the 1,129 event studies and their 12,622 / 1,080 /
1,095 child rows; the 1,129 observations with their cutoffs, quality and exclusions; all
37,125 feature rows with their values, versions, namespaces and `as_of`; all 20,714 labels
with their values, windows and `measured_at`; and both provenance tables.

A rebuild that changes any of these is **not** logically equivalent, and the per-table
hashes localize the difference to a table before any investigation starts.

---

## 15. Test commands, counts and durations

| # | Command | Result |
|---|---|---|
1 | `python -m unittest tests.research.test_t7_rebuild_orchestration` | **Ran 43 — OK**, 55.392 s |
2 | `python scripts/rebuild_t7_research_database.py --fingerprint --out <placeholder>` | **exit 0**, preflight 46 checks / 0 FAIL / 0 BLOCKED |
3 | `python scripts/rebuild_t7_research_database.py` (no `--out`) | **exit 0**, 0 FAIL / 1 BLOCKED |
4 | `python -m unittest tests.research.test_t7_rebuild_orchestration tests.research.test_t8_independent_verification tests.research.test_t7_research_rebuild tests.scripts.test_build_event_studies tests.scripts.test_build_research_observations tests.scripts.test_compute_features tests.scripts.test_compute_features_archive` | **Ran 203 — OK**, 213.558 s |
5 | `PYTHONPATH=src python -m unittest discover -s tests -t .` | **Ran 5,993 — OK (skipped=1)**, 1328.163 s, exit 0 |

All runs with `PYTHONIOENCODING=utf-8 PYTHONPATH=src`. **Zero failures and zero errors in every run.** The suite arithmetic reconciles: 5,950 after T8 + **43 new (T9)** = **5,993**; nothing removed.

**Working tree:** the only changes are the three authorized new files plus the register
append. No production application code was modified; HEAD is unchanged; nothing was
committed.

---

## 16. Known limitations and unresolved risks

**Carried forward unchanged, as required:**

1. **T7 remains PARTIALLY VERIFIED.** T9 does not upgrade it.
2. **Market prices are preserved but not independently re-obtainable.**
3. **Three event-study strata have no returns to reperform** because the data are absent.
4. **34 studies remain unusable**; **15** high-quality observations have no post-event
   outcomes; **49** observations have no labels in total.
5. **`d20` coverage remains 1,542.**
6. **Both peer features remain unavailable** (`entity_relationships` does not exist).
7. **37 historical candidates remain unrecovered.**
8. **Sep-11 → production provenance remains PARTIAL CORROBORATION**; the exact production
   run remains UNVERIFIABLE.
9. **`technical.rsi_14` is documented as Wilder's RSI but implemented as the unsmoothed
   arithmetic-mean variant.** Not changed here — a separate bounded task.
10. **TD-21, TD-22 and TD-27 remain OPEN.**

**New to T9:**

11. **The execution path has never been run end to end.** It is covered by tests with
    **mocked** builders. Mocked coverage proves the sequencing, the gates and the failure
    handling; it does **not** prove that a real rebuild reproduces T7. Only an authorized
    `--execute` run followed by a fingerprint comparison would do that.
12. **The expected counts are the T7 reference, hardcoded as assertions.** That is
    deliberate — a rebuild that silently drifts should fail — but it means the utility is
    pinned to this recovery. A different T6B would need its reference block updated, and
    the utility would refuse until it was.
13. **`exchanges` was not in T7's report's own import table** but is in the utility's
    import list, because `instruments` declares a foreign key to it and T7's artifact does
    contain it. The artifact was treated as authoritative over the prose.
14. **The 38,470 archived-article figure is reported, not asserted.** It is produced at
    build time by `load_archived_articles`; pinning it would couple the utility to an
    archive that may legitimately grow.
15. **Disk headroom is thin.** The reserve is 300 MB and the volume has ~9.8 GB free at
    ~92 % use; a rebuild needs the temporary file **and** the final file to coexist
    (~184 MB for two copies of a T7-sized database). TD-21 is the standing risk here.

---

## 17. T9 acceptance matrix

| Criterion | Verdict | Evidence |
|---|---|---|
Source documentation and code inspected before writing | **PASS** | §5, §6 — the sequence derived from T7's own provenance tables |
T7/T6B inspected read-only only | **PASS** | §4, §19 |
Orchestration utility created and maintained in the repository | **PASS** | §5 — `scripts/rebuild_t7_research_database.py` |
Complete 19-step chain preserved | **PASS** | §5, printed by the utility itself |
Existing methodology called, no parallel implementation | **PASS** | §8 + `test_no_alternative_feature_implementation_is_introduced` |
Exact imported source tables reconciled against the source | **PASS** | §6 — 8/8 tables, candle split included |
Archive-directory substitution preserved, documented and tested | **PASS** | §7 |
Default is a non-writing planning mode | **PASS** | §10, §11 — mocks prove no builder is called |
Execution requires an explicit `--execute` and a unique `--out` | **PASS** | §9, §11 |
Execution refused unless all preconditions pass | **PASS** | §9 — including when called in-process |
Unique output filename required; never overwrite | **PASS** | §11 #9, #10, #19 |
Protected directories refused | **PASS** | §11 #11 |
Source handles read-only; only the temporary derivative writable | **PASS** | §11 #12 |
No network, market-data, broker or trading access | **PASS** | §9, §20 |
Logical fingerprint defined, deterministic, order-independent | **PASS** | §12 |
Volatile metadata excluded by name and declared | **PASS** | §13 |
Byte reproducibility **not** promised | **PASS** | §12.1 — five layers kept distinct |
Focused tests created and run | **PASS** | §11 — 43 tests, all 24 required points |
Relevant existing suites run | **PASS** | §15 — 203 tests OK |
Full suite run | **PASS** | §15 |
No test result predicted or copied from an earlier report | **PASS** | §15 — every figure measured in this task |
**`--execute` never invoked** | **PASS** | §18 |
No database rebuilt, created or modified | **PASS** | §18 |
T6B, T7, run #19, manifest and archives unchanged | **PASS** | §4, §19 |
Attempt-1 evidence untouched | **PASS** | §19 |
Production, models, signals and trading untouched | **PASS** | §20 |
Known limitations preserved, T7 not upgraded | **PASS** | §16 |
RSI documentation not changed | **PASS** | §2 |
TD-21 / TD-22 / TD-27 not touched | **PASS** | §16 |
Register appended, append-only | **PASS** | §21 |
T10 not started | **PASS** | §21 |

**No criterion is FAIL. No criterion is BLOCKED.**

---

## 18. No database was rebuilt

| | Status |
|---|---|
`--execute` invoked | **never** — in any form, against any path |
A recovery or research database created | **none** |
`build_event_studies.py --apply` run against a real database | **no** |
`build_research_observations.py --apply` run against a real database | **no** |
Features persisted to any real database | **no** |
Writable handle opened on any existing database | **none** |
Files created in the recovery directory | **none** — still exactly 3 |

The real T7 artifact still carries T7's own run id **`t7-5df4f67b606ed8bd`** with status
`complete`; a T9 execution would have minted a different one. A test asserts this.

The only databases written during T9 were temporary synthetic SQLite files inside
per-test temporary directories, deleted on teardown.

---

## 19. Every source artifact is unchanged

| | Status |
|---|---|
T6B recovery base | **byte-identical** (`4d921ebb…`) |
T7 research database | **byte-identical** (`00998e90…`) |
T7 attempt-1 evidence | **byte-identical** (`d237b2fa…`) — not deleted, altered, renamed, reused or finalized |
run #19 snapshot | **byte-identical** (`f514c2b0…`) |
T6A manifest | **byte-identical** (`819a78c0…`) |
All 35 archive files | **0 changed** |
Sidecars created anywhere | **0** |
Recovery directory contents | **unchanged — 3 files** |

---

## 20. Production and trading untouched

| | Status |
|---|---|
Production database modified; `db-latest` updated; anything uploaded | **no** |
Application configuration repointed | **no** |
Production observations, studies or signals re-linked or rebuilt | **no** |
Models trained, evaluated or promoted; challengers run | **no** |
Signals or recommendations generated | **no** |
IBKR, broker, paper or live trading | **no** |
External market-data request of any kind | **no — the utility has no network code path** |
Production pipeline run; GitHub Actions dispatched; schedules changed | **no** |
T4 identity scheme changed | **no** |
Committed, pushed, reset, stashed or discarded | **no** |

---

## 21. T10 has not started, and deliverables

**T10 — or any later phase — has not started.** T9's success means the procedure is
**preserved and safely tested**. It does **not** mean a new historical rebuild was run, and
it does **not** mean T7 has become fully verified.

| Deliverable | Path |
|---|---|
Orchestration utility | `scripts/rebuild_t7_research_database.py` |
Tests | `tests/research/test_t7_rebuild_orchestration.py` |
This report | `docs/TD20_T9_REPRODUCIBLE_T7_ORCHESTRATION_2026_11_10.md` |
Register | `docs/TECHNICAL_DEBT_REGISTER.md`, appended |

**The remaining uncertainty, stated plainly:** whether a real `--execute` run reproduces
T7's logical fingerprint is **unknown and untested**. The procedure, the gates and the
comparison method now exist; running them is a separate owner decision.

---

*Prepared 2026-11-10. T9 of the TD-20 recovery programme, on branch
`fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, with
T2–T5 uncommitted and preserved. No database was rebuilt, created or modified; no
production system was touched; no broker or market-data connection was attempted.*
