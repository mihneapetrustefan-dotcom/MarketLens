# QUANONIC — TD-35 Stage 2 Scope C: Fail-Closed Fusion Input Gating — 2026-11-11

Programme: Quanonic (technical identifiers, paths and modules remain MarketLens).
Task: implement Scope C of `docs/QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md`, on top of `docs/QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md`.
Branch `fix-historical-retention`, HEAD `f224abc5689ae8b99680c19d16064ca80726d767`. Nothing committed, pushed, merged or deployed.

Labels: **[FACT]** observed in code or output in this task; **[TEST]** established by a test run in §7; **[ASSUMPTION]** not proven here; **[RECOMMENDATION]** owner decision needed.

---

## 1. Executive summary and completion status

`scripts/fuse_events.py` now runs a fail-closed input gate on every invocation: dry run and `--apply`, pipeline and standalone, with no flag to skip it. The gate runs before a single report is loaded. Input is admitted only when:

- the latest `populate_events` run is also the latest run whose T1 committed (identified by its `pipeline_run_staging` row);
- that run is `confirmed`, `reconciled_confirmed` or `durable`;
- its manifest and staging row are well formed;
- its staged `populate-output-digest-v1` digest, recomputed from the **current** report tables, matches.

The one exception is a one-time `legacy_unattributed` bootstrap, allowed only while no `populate_events` run has ever been recorded. A rejection exits **3**, loads nothing, and writes nothing canonical. A successful `--apply` records the exact consumed run in a new table, `pipeline_run_consumption`, in the same transaction as the fusion output.

| Completion condition | Status |
|---|---|
| Gate runs before all canonical persistence | **Met** [TEST] — in a rejection, `load_reports`, `FusionEngine.process_batch` and `persist` are never called; on success the call order is `admit → load_reports → persist` |
| Valid confirmed upstream input permits fusion | **Met** [TEST] — confirmed, reconciled_confirmed and durable |
| Invalid or unconfirmed input is rejected | **Met** [TEST] — 20 rejection tests, all with canonical state unchanged |
| Consumption attribution recorded accurately | **Met** [TEST] — run id, state, staged digest, time, bootstrap flag, input digest |
| One-time bootstrap tested; cannot bypass later runs | **Met** [TEST] |
| Existing fusion behaviour compatible apart from the gate | **Met** [TEST] — gated output equals the pre-gate path row for row, `fusion_timeline` included |
| Focused tests and full suite pass | **Met** [TEST] — 36 focused tests OK; full suite 6,274 OK (skipped=1) |
| Register appended; report created | **Done** (§12) |

**Unresolved dependency (documented, not worked around):** the Stage 2 Core manifest covers only what the consumed run produced and deleted. Reports that retention deliberately **keeps** (for example reports whose source article was archived) are not in any staged digest. The gate therefore cannot verify them. It admits them as fusion input, as fusion always has, and counts them openly in `unattributed_report_count` instead of verifying them. Closing this needs a new populate manifest version that also covers retained rows, which is a Scope A (populate) change outside Scope C (§13).

---

## 2. Exact upstream run-selection rule

[FACT] Implemented in `src/pipeline/fusion_input_gate.py:211–295` (`admit`); rule text at `:29–41`.

1. **Latest recorded run** = the `populate_events` row with the greatest `pipeline_runs.rowid`. It must **also** be the unique maximum by `started_at`: two runs sharing the latest `started_at`, or rowid order disagreeing with `started_at` order, rejects as `ambiguous_order`.
2. **Latest committed run** = the staged `populate_events` run with the greatest `pipeline_run_staging.rowid`. Staging rows are inserted inside T1, under SQLite's write lock, so their rowids follow commit order. It too must be the unique maximum by `started_at` among committed runs, or the gate rejects with `ambiguous_order`.
3. The latest recorded run **must be** the latest committed run. Otherwise the gate rejects with `latest_run_not_committed`: a newer attempt that failed, is still `started`, or never committed blocks fusion, and the gate never falls back to an older run.

Why not a timestamp alone [FACT]:
- `started_at` can tie.
- Overlapping runs can commit in a different order from the one they started in.
- The production database is VACUUMed by `scripts/archive_old_articles.py` and `scripts/reduce_database_size.py`, and SQLite documents that VACUUM may renumber the rowids of tables without an `INTEGER PRIMARY KEY`.

Requiring the two independent orders to agree turns every one of these cases into a rejection instead of a guess.

[TEST] `test_ambiguous_ordering_is_rejected` covers equal `started_at`, and insertion order disagreeing with `started_at`.

---

## 3. Fail-closed gate behaviour

Sequence (`fusion_input_gate.prepare_ledger` `:185–208`, then `admit`), wired in `scripts/fuse_events.py:407–439`:

| Step | What happens | Rejection reason codes |
|---|---|---|
| 0 | Ledger presence is checked **before** initialization: if exactly one of `pipeline_runs` / `pipeline_run_staging` exists, initializing would hide the gap, so the gate rejects | `ledger_inconsistent` |
| 1 | Additive `CREATE … IF NOT EXISTS` of the ledger and consumption tables; required columns checked | `ledger_corrupt` |
| 2 | Reconciliation. With `--apply`, the shared `run_ledger.reconcile_runs("populate_events")`. In a dry run, the new **read-only** `run_ledger.preview_reconciliation`, which applies the same `_settle` rule and writes nothing | — |
| — | `BEGIN`: steps 3–7, the report load, the fusion and (with `--apply`) the output **share one transaction** | — |
| 3 | Selection (§2); dangling staging rows rejected | `ambiguous_order`, `no_committed_output`, `latest_run_not_committed`, `ledger_inconsistent` |
| 4 | State ∈ {confirmed, reconciled_confirmed, durable}. Timestamps parsed as timezone-aware ISO-8601. `confirmed_at ≥ started_at`. A durable run needs a verifier and `durable_at ≥ confirmed_at` | `upstream_started`, `upstream_failed`, `upstream_orphaned`, `upstream_superseded_unconfirmed`, `upstream_durability_revoked`, `missing_timestamp`, `corrupt_timestamp`, `ledger_inconsistent` |
| 5–6 | Staging row and manifest validated: recipe names, digest format, JSON, exact key set, entry shapes, no duplicates, no report both produced and deleted, counts equal to the staging row, canonical form. Then `run_ledger.verify_committed` re-reads the six report tables and recomputes the digest with the same `populate-output-digest-v1` recipe | `unknown_recipe`, `corrupt_manifest`, `digest_mismatch` |
| 7 | Admitted; `fuse_events` prints `Poarta intrare fuziune: …` and proceeds | — |

**On rejection** (`fuse_events.py:429–438`) [FACT]:
- the open transaction is rolled back and the connection closed;
- the script prints `REFUZ INTRARE FUZIUNE (<reason>): <detail>` and a line saying nothing canonical was written;
- it exits **3**.

Diagnostics name run ids, states and at most three problem descriptions. They print no report content and touch no protected data.

`run_ledger.LedgerError` and `sqlite3.Error` raised inside the gate are treated the same way, so a damaged ledger also fails closed.

**Workflow compatibility** [FACT, static; no workflow changed or run]:
- `pipeline.yml` step `3/16 Fuse events` (`:155–158`) is still `continue-on-error: true`. Its outcome becomes `failure` on exit 3. The final step counts `failure` outcomes (`:376–386`), so a run with a rejected fusion ends with exit 1 after the `if: always()` upload. Later stages run on the last committed canonical state, which the rejection preserved, and the summary row shows step 3 as failed.
- `fuse_events.yml` runs the dry run and then `--apply` in one `run:` block (`:82–94`). GitHub's default `bash -e` stops at a rejected dry run, so `--apply` and the upload step (no `if: always()`, `:96–99`) do not run.

[TEST] `TestWorkflowCompatibility` pins the step-3 text and the failure counting; `test_rejection_is_a_nonzero_process_exit` runs `scripts/fuse_events.py` as a real subprocess and gets exit code 3.

---

## 4. Legacy bootstrap behaviour and removal condition

Allowed only when **all** of these hold (`admit`, the `if not runs:` branch):
- no `pipeline_runs` row with `stage='populate_events'` exists;
- no `pipeline_run_staging` row exists (otherwise `ledger_inconsistent`);
- no earlier `pipeline_run_consumption` row has a non-NULL `consumed_run_id` (otherwise `bootstrap_unavailable`). This stops a wiped ledger from re-enabling the bootstrap after attributed consumption has happened.

The record written is `consumed_run_id = NULL`, `consumed_state = 'legacy_unattributed'`, `consumed_digest = NULL`, `bootstrap = 1`. The `fusion-input-v1` digest of every loaded report is still captured (`input_report_digest`), with `unattributed_report_count = input_report_count`.

**Removal condition:** the bootstrap becomes unavailable as soon as any `populate_events` run is recorded, in **any** state. A failed, started, orphaned or superseded run is never bypassed by it.

[TEST]
- `test_no_populate_run_ever_recorded_allows_the_legacy_bootstrap`
- `test_bootstrap_is_unavailable_once_any_populate_run_is_recorded` (bootstrap used once, then a failed populate run, then rejected)
- `test_bootstrap_never_bypasses_a_started_or_orphaned_run` (started / orphaned / superseded_unconfirmed / failed)
- `test_bootstrap_cannot_return_after_an_attributed_consumption`
- `test_bootstrap_dry_run_writes_no_attribution`

[FACT] Expected production path once merged: in `pipeline.yml`, populate (step 2) runs before fusion (step 3), so the first gated fusion will normally consume an attributed run. The bootstrap is reached only if `fuse_events.yml` runs on its own before any Stage 2 populate run has been recorded.

---

## 5. Consumption attribution schema and lifecycle

New module `src/data_access/pipeline_consumption_schema.py` (`td35-stage2-scope-c-v1`) adds one table. No existing table is altered and no run state is added or redefined.

| Column | Meaning |
|---|---|
| `consumption_id` PK | the fusion invocation id: `fuse-` + 24 hex of SHA-256(stage, verification time, consumed run, uuid4) |
| `consumer_stage` / `consumed_stage` | `fuse_events` / `populate_events` |
| `consumed_run_id` | the exact upstream run (REFERENCES `pipeline_runs`); NULL only for the bootstrap |
| `consumed_state` | its state at consumption, or `legacy_unattributed` |
| `consumed_digest` | the verified staged `populate-output-digest-v1` digest |
| `bootstrap` | 0 or 1 |
| `consumed_at` | the time the gate verified the input (UTC, microseconds) |
| `input_recipe`, `input_report_digest`, `input_report_count` | `fusion-input-v1` digest over the reports fusion actually loaded |
| `unattributed_report_count` | loaded reports **not** in the consumed run's manifest (retained rows, §13) |
| `code_commit` | `GITHUB_SHA` or `''` |

A CHECK constraint enforces the two legal forms: attributed (run id, confirmed-family state and digest all present) or bootstrap (all NULL / `legacy_unattributed`).

**Lifecycle** [FACT]: the row is inserted by `fusion_input_gate.record_consumption` inside the transaction that `persist()` commits (`fuse_events.py:482–499`), so it exists if and only if the fusion output committed. Dry runs and rejected invocations write no row.

**Why not a `pipeline_runs` row for `fuse_events`:** fusion has no T0/T2 lifecycle and no staged digest of its own. A `pipeline_runs` row would have to be either:
- `started`, which would be false, and which reconciliation would later turn into `failed`; or
- `confirmed`, with no evidence that its own output was verified.

Both would misrepresent the Stage 2 Core run-state contract, so the invocation is recorded in a dedicated table. Giving fusion its own T0/T1/T2 lifecycle remains possible later, as separate work.

[TEST] `test_confirmed_run_with_matching_digest_permits_fusion_and_is_recorded`, `test_later_populate_run_replaces_the_consumed_attribution`, `test_consumption_record_exists_only_with_committed_output`.

---

## 6. Files changed and justification

| File | Change | sha256 (after) | Justification |
|---|---|---|---|
| `src/pipeline/fusion_input_gate.py` | new, 331 lines | `d67bfc923ce96e33…` | The gate, selection rule, manifest validation and attribution |
| `src/data_access/pipeline_consumption_schema.py` | new, 63 lines | `a86895aad0540c20…` | The minimal additive attribution table |
| `scripts/fuse_events.py` | modified: `main()` only (57 diff lines vs the pre-Scope-C copy, sha `975376273f46…`) plus a docstring paragraph; **`persist()` unchanged** | `5566a2d8f0214b95…` | Enforce the gate in the script itself; one transaction for verify, load and write; record consumption |
| `src/pipeline/run_ledger.py` | additive: new read-only `preview_reconciliation` (`:299–309`); `reconcile_runs` and `_settle` unchanged | `62d9b1329c38c997…` (Core: `5ab3d59228e9694e…`) | Dry-run gating without writing settlements |
| `tests/scripts/test_td35_scope_c_fusion_gate.py` | new, 543 lines, 36 tests | `dc832504975a00d7…` | Focused tests |
| `tests/scripts/test_td35_stage2_run_ledger.py` | one Scope A boundary test rewritten | `2da91f13bea405a4…` | `test_fuse_events_untouched_by_stage2` asserted that `fuse_events` had no ledger code, a premise that Scope C's authorization supersedes. It is now `test_fuse_events_uses_only_the_scope_c_gate`, which requires the gate and forbids durability marking or any bypass flag |
| this report; `docs/TECHNICAL_DEBT_REGISTER.md` | new / append only | §12 | Deliverables |

Unchanged since Stage 2 Core [FACT, sha256]:
- `scripts/populate_events.py`: `72e1a5514a3ba6a3…`
- `src/data_access/event_repository.py`: `327a301083cdb9a4…`
- `src/data_access/pipeline_runs_schema.py`: `4a3db6d1d8cd57ad…`

Pre-edit copies of `fuse_events.py` and `run_ledger.py`, and the old-code detection harness (`scopec_old_detection.py`, sha `668ba3cdfc946d4f…`), are in the session scratchpad.

---

## 7. Tests, exact commands and results

Python 3.12.10, SQLite 3.49.1, `PYTHONIOENCODING=utf-8 PYTHONPATH=src`, repository root.

| Command | Result |
|---|---|
| `python -m unittest tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_stage2_run_ledger` | **Ran 71 tests in 80.023s — OK** (36 Scope C + 35 Stage 2 Core) |
| Existing modules that drive `fuse_events`, after wiring: `tests.adaptive.test_recovery_boundary`, `tests.data_access.test_canonical_identity_schema`, `tests.events.test_canonical_identity_t4`, `tests.events.test_collection_timestamp_td36`, `tests.events.test_td35_stage1_timestamp_preservation`, `tests.scripts.test_archive_aware_scanning`, `tests.scripts.test_event_retention`, `tests.scripts.test_td35_stage2_run_ledger`, `tests.test_event_fusion` | Ran 337 tests — **1 failure**, the superseded Scope A boundary test (§6), then rewritten; all pass in the runs below |
| `python -m unittest tests.scripts.test_fuse_events` | **Ran 14 tests in 5.731s — OK** |
| `python -m unittest discover -s tests/events -t .` | **Ran 193 tests in 25.312s — OK** |
| `python -m unittest discover -s tests/scripts -t .` | **Ran 378 tests in 455.719s — OK** (342 before + 36 new) |
| `python -m unittest discover -s tests/fusion -t .` | **Ran 47 tests in 0.083s — OK** |
| `python -m unittest discover -s tests/data_access -t .` | **Ran 141 tests in 8.632s — OK** |
| `python -m unittest discover -s tests/news -t .` | **Ran 107 tests in 0.265s — OK** |
| `python -m unittest discover -s tests/adaptive -t .` | **Ran 1124 tests in 173.896s — OK** |
| `python -m unittest tests.test_event_fusion` | **Ran 17 tests in 0.009s — OK** |
| **Full suite** `python -m unittest discover -s tests -t .` | **Ran 6274 tests in 1244.440s — OK (skipped=1)**, exit 0 |

The previous full run, after Stage 2 Core, was 6,238 OK (skipped=1). The difference, +36, is exactly the new Scope C suite. No tracked test file was modified.

While the tests were being written, four failures turned out to be defects **in the tests**, not the gate, and were fixed in the test file:
- a `DELETE` was run before the ledger table existed;
- the snapshot treated an absent table differently from an empty one (`fuse_events` has always created its schema, even in a dry run);
- an assertion on the canonical title was wrong, because the title comes from another report in the group;
- subtests leaked a modified timestamp into each other.

The gate's behaviour was not changed to make any test pass.

**Mapping to the required tests** (`tests/scripts/test_td35_scope_c_fusion_gate.py`):

| # | Requirement | Test(s) |
|---|---|---|
| 1 | confirmed + matching digest permits | `TestAdmitted.test_confirmed_run_with_matching_digest_permits_fusion_and_is_recorded` |
| 2 | reconciled_confirmed permits | `test_reconciled_confirmed_run_permits_fusion_after_interrupted_t2` |
| 3 | durable permits | `test_durable_run_permits_fusion` |
| 4 | started that cannot be confirmed rejected after reconciliation | `TestRejected.test_started_run_that_cannot_be_confirmed_is_rejected_after_reconciliation` |
| 5 | failed rejected | `test_failed_run_is_rejected`, `test_interrupted_t1_failed_run_is_rejected_even_though_older_output_verifies` |
| 6 | orphaned rejected | `test_orphaned_run_is_rejected` |
| 7 | superseded_unconfirmed rejected | `test_superseded_unconfirmed_latest_run_is_rejected` (and `TestAdmitted.test_older_superseded_run_does_not_block_a_confirmed_latest_run`) |
| 8 | durability_revoked rejected | `test_durability_revoked_run_is_rejected` |
| 9 | tampered row → digest mismatch | `test_tampered_report_row_child_row_or_link_is_a_digest_mismatch` (report row, child row, link), `test_digest_altered_in_the_ledger_is_rejected` |
| 10 | missing staging for a recorded run | `test_missing_staging_record_for_the_latest_run_is_rejected`, `test_no_staging_record_for_any_recorded_run_is_rejected` |
| 11 | corrupt or incomplete manifest | `test_corrupt_or_incomplete_manifest_is_rejected` (7 variants); plus `test_inconsistent_or_corrupt_ledger_is_rejected`, `test_missing_or_corrupt_timestamps_are_rejected`, `test_confirmation_before_start_is_inconsistent`, `test_ambiguous_ordering_is_rejected` |
| 12 | no populate run → one-time bootstrap | `TestBootstrap.test_no_populate_run_ever_recorded_allows_the_legacy_bootstrap` |
| 13 | bootstrap rejected once any run recorded | `test_bootstrap_is_unavailable_once_any_populate_run_is_recorded`, `test_bootstrap_never_bypasses_a_started_or_orphaned_run`, `test_bootstrap_cannot_return_after_an_attributed_consumption` |
| 14 | later populate run replaces attribution | `test_later_populate_run_replaces_the_consumed_attribution` |
| 15 | interrupted upstream T1 reconciled before fusion | `test_reconciled_confirmed_run_permits_fusion_after_interrupted_t2` (T2 interrupted → admitted); `test_interrupted_t1_failed_run_is_rejected_even_though_older_output_verifies` (T1 interrupted → rejected) |
| 16 | rejection leaves canonical state identical | every rejection test, via `assert_rejected` (§8) |
| 17 | success records exact run id and digest | test 1 above |
| 18 | existing fusion and repository tests compatible | suites below; `TestOrdering.test_gate_changes_no_fusion_output_including_fusion_timeline` |
| 19 | no workflow changes | §12 (`git status -- .github` empty); `TestWorkflowCompatibility` |
| 20 | full suite passes | below |

Gate-before-persistence proof:
- `assert_rejected` mocks `fuse_events.load_reports`, `FusionEngine.process_batch` and `fuse_events.persist`, and asserts none was called.
- `test_gate_runs_before_loading_and_before_persistence` records the call order `["admit", "load_reports", "persist"]`.
- `test_verification_load_and_output_share_one_transaction` asserts a transaction is already open when reports are loaded.

**Old-code detection** [TEST, scratchpad harness]. The same scenarios against the pre-Scope-C `fuse_events.py`:

| Scenario | Old code |
|---|---|
| Tampered report row | exit 0, canonical state rewritten, no gate |
| Latest populate run failed in T1 | exit 0, canonical state rewritten |
| Unconfirmed run with changed output | exit 0, canonical state rewritten |

The new code rejects all three with exit 3 and unchanged canonical state.

---

## 8. Confirmation that rejected fusion leaves canonical state untouched

[TEST] Every rejection test passes through `assert_rejected`, which:
1. hashes, before and after, every row of `canonical_events`, `canonical_event_participants`, `canonical_event_reports`, `fusion_decisions`, `fusion_contradictions`, `fusion_timeline`, `fusion_review_cases`, `canonical_event_identity` and `pipeline_run_consumption`, and requires identical hashes;
2. requires that report loading, fusion and persistence were never invoked;
3. requires exit code 3.

The `TestRejected` fixture first completes a successful populate-and-fuse cycle, so a real committed canonical state exists to protect. `test_rejection_is_a_nonzero_process_exit` checks the same thing through a real subprocess.

What a rejection **may** change, and only in the ledger [FACT]: with `--apply`, step 2 reconciliation commits settlements of `populate_events` runs in `pipeline_runs`, for example `started` → `orphaned`. This is the shared Stage 2 Core mechanism the task requires. A dry run settles nothing.

---

## 9. Confirmation that `fusion_timeline` was not modified

[FACT]
- No change to the `fusion_timeline` schema (`src/data_access/fusion_schema.py` is not touched by this task) or to how `persist()` writes it; `persist()` is byte-for-byte the pre-Scope-C function.
- A rejected invocation writes no `fusion_timeline` row (§8).
- [TEST] `test_gate_changes_no_fusion_output_including_fusion_timeline` fuses the same fixture through the gate and through the pre-gate path (`load_reports` → `FusionEngine` → `persist`). All canonical and fusion tables, including a non-empty `fusion_timeline`, are row-for-row equal; only columns ending in `_at`, which record the time of the run, are excluded from the comparison.

---

## 10. Scope B, Stage 3 and Stage 4 untouched

- **Scope B — not implemented.** No content-addressed assets, no ledger branch, no `db-latest` reader/writer change, no workflow, concurrency or upload change. `git status --porcelain -- .github` is empty.
- **Stage 3 / Stage 4 — not started.** No report versions; no `fusion_timeline` change; no V5.
- Durability is still not activated: `fuse_events` never calls `verify_prior_durability` [TEST `test_fuse_events_uses_only_the_scope_c_gate`].
- No TD-37 / TD-38 / TD-39 created. No broker, paper-trading or live-trading change. No rebranding.

---

## 11. Database access and modification statement

- Only disposable SQLite files in temporary directories were opened, by the tests and the detection harness, and they were removed with their temporary directories.
- No production database, `db-latest` asset, T6B, T7, V4, run #19, historical snapshot, recovery database, protected D20 data or its ledger was opened.
- No workflow or pipeline was run; no network, broker or market-data access.
- **Activation note [FACT]:** if merged, the next `fuse_events` run in production would create `pipeline_run_consumption` and start enforcing the gate. A populate T1 failure, a tampered or changed report table, or an ambiguous ledger would then stop fusion (exit 3) until a later populate run succeeds. Nothing is merged.

---

## 12. Branch, HEAD and uncommitted-change preservation evidence

Checked at completion (2026-11-11) [FACT]:

| Check | Result |
|---|---|
| Branch | `fix-historical-retention` (unchanged) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` (unchanged; no commit) |
| Stashes | 0 |
| Uncommitted paths | 97 after Stage 2 Core → **100**. The +3 are `src/data_access/pipeline_consumption_schema.py`, `tests/scripts/test_td35_scope_c_fusion_gate.py` and this report. `src/pipeline/fusion_input_gate.py` sits inside the already-untracked `src/pipeline/`; `scripts/fuse_events.py` and `src/pipeline/run_ledger.py` were already uncommitted. |
| Pre-existing work in `scripts/fuse_events.py` | Preserved: Scope C edits were layered on the pre-Scope-C file (sha256 `975376273f46…`), which contains the earlier Stage 1 `decided_at` preservation; `persist()` is untouched |
| `src/data_access/fusion_schema.py` | not edited by this task; its pre-existing uncommitted change (+11 lines, present at the start of the session) is preserved, sha256 `06803f5b782b3e72…` |
| Stage 2 Core report | not overwritten: `docs/QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md`, sha256 `9720dc8d40654355…` |
| Tracked test files modified | none |
| `.github/` | no changes (`git status --porcelain -- .github` empty) |
| Push / reset / stash / discard | none |

Register `docs/TECHNICAL_DEBT_REGISTER.md`, append only:
- before: 4,825 lines, sha256 `4582dcf710bcae98a01cb77d6840051a392144ae070541de481b962311aab133`;
- after: 4,885 lines, sha256 `931a2b51992bb8c19905a9c6c66bd93728d9f0654cb1adb7058a8ed4005e3d31`;
- first 4,825 lines hash to `4582dcf7…aab133` (the whole previous file);
- first 4,769 lines hash to `87c3121e…788696` and first 3,913 lines to `4bc4db51…533291` (earlier checkpoints, unchanged).

---

## 13. Remaining risks and recommendations

1. **[FACT] Retained reports are admitted but not digest-verified.** Reports kept by retention (archived source articles, out-of-scope rows) were produced by earlier runs and are outside the consumed run's manifest. They are fused as before and counted in `unattributed_report_count`; in production this number is expected to be non-zero.
   **[RECOMMENDATION]** Decide whether to add a `populate-manifest-v2` that also names and hashes retained rows. That is a Scope A change to `populate_events`, deliberately not made here. Once it exists, the gate can require `unattributed_report_count = 0`.
2. **[FACT] Wiping the ledger can bring back the bootstrap.** The bootstrap guard looks for earlier attributed consumption. A database that loses both its ledger and its consumption rows, for example through a `db-latest` lost update replacing it with an older file, looks like a never-run database. A database cannot record the disappearance of its own rows; Scope B publication protection is the fix.
3. **[FACT] A failed populate run blocks fusion even when the previous output is intact.** This is the fail-closed choice: the latest recorded run must be the latest committed run. Fusion resumes after the next successful populate run.
4. **[FACT] Overlapping populate runs are rejected, not resolved.** If two populate runs on one file overlap and commit out of start order, the gate rejects with `ambiguous_order`. Core reconciliation would also mark the later committer `superseded_unconfirmed` (its supersession rule orders by `started_at`). Both behaviours are conservative; the pipeline does not run populate concurrently on one file.
5. **[FACT] One read transaction spans verification, fusion and the write.** While fusion runs, another process cannot commit to the same file. That matches today's single-process pipeline.
6. **[FACT] Rowid renumbering after VACUUM is detected, not repaired.** If it ever reorders the ledger, the gate rejects with `ambiguous_order`. **[ASSUMPTION]** In practice SQLite's VACUUM keeps rowid order for these tables, but this is not guaranteed by its documentation, which is why the rule cross-checks.
7. **[RECOMMENDATION]** Scope B (publication protection) remains the prerequisite for any durability claim and for closing risk 2.
