# QUANONIC — TD-35 Stage 2: B-4 Atomic Durability Evidence and B-5 Permanent Legacy Bootstrap Closure

**Date:** 2026-11-11
**Branch:** `fix-historical-retention` (preserved)
**Status:** implemented in local, uncommitted code; tested and demonstrated only with disposable local
fixtures (temporary SQLite files, local bare git repositories, a directory standing in for the release).
**GitHub behaviour not verified. Not deployed, adopted, merged, committed or pushed.**

| Label | Meaning |
|---|---|
| **[IMPL]** | implementation completed |
| **[TEST]** | automated test passed |
| **[DEMO]** | demonstrated only in disposable local fixtures |
| **[NOT VERIFIED]** | GitHub or production behaviour |
| **[NOT DONE]** | deployment and adoption |

---

## 1. Executive summary and exact scope

The two integrated blockers from `docs/QUANONIC_TD35_STAGE2_INTEGRATED_PRE_ADOPTION_REVIEW_2026_11_11.md`
are resolved in local code.

### B-4 — durability evidence [IMPL] [TEST]

A database with a **new** `durable` transition can no longer be published without its `verified_run`
evidence in the same compare-and-swap (CAS) publication, and a failed verification step is never
followed by publication. Three independent safeguards provide this:

1. **Evidence before state** (`verify_durability`). The Stage 2 rule now runs inside a transaction that
   `verify_durability` holds. The database change is committed only **after** every queued ledger event
   has been admitted and saved to the state file. Any earlier failure rolls the database back.
2. **Publish-time evidence check** (`publish` → `_check_durability_evidence`), before any upload or push.
   It refuses:
   - a `durable` row created during this job without matching evidence;
   - a pending `verified_run` without its committed `durable` row.
3. **Workflow guard** (`pipeline.yml`). The publish step, still `always()` so that unrelated stage
   failures keep their committed work, now also requires `steps.verify_durability.outcome == 'success'`.
   `populate_events.yml` already skips publish after any failed step.

### B-5 — legacy bootstrap retired [IMPL] [TEST]

The `legacy_unattributed` fusion exception is removed from the adopted code, permanently:
- A database with no `populate_events` run — tables missing, empty, wiped or restored — is rejected with
  `no_populate_run`.
- `AdmittedInput` cannot be constructed in bootstrap form.
- There is no CLI flag, environment variable or workflow input that restores it.
- Fusion gains **no** dependency on GitHub or on the publication ledger.

### Evidence

- **New tests.** 23 new tests in `tests/scripts/test_td35_b4_b5_remediation.py` [TEST].
- **The B-4 tests detect the old defect.** Run against the **pre-fix** `db_publication.py`, five of the
  eleven B-4 failure-injection tests fail [DEMO] (§5).
- **Focused suites:** **243 OK**, exit 0 (Stage 2 Core, Scope C, manifest-v2, Scope B, retention, B-4/B-5).
- **Full suite:** **6,395 OK (skipped=1)**, exit 0 (previously 6,372; +23 = the new suite).

**Unchanged:**
- ledger format, hashing and validation;
- asset naming;
- the CAS push;
- reader resolution;
- `run_ledger.py`;
- schemas;
- `fusion_timeline`, fingerprints and identity.

**Still open:** the external prerequisites B-1, B-2, B-3 and B-6 (§15).

## 2. Initial branch, HEAD and working tree [FACT]

| Check | Value |
|---|---|
| Branch | `fix-historical-retention` |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Stashes | 0 |
| Uncommitted paths | 132 (96 untracked), matching the integrated-review baseline |
| Register | 5,083 lines, sha256 `f377b56116dfe6746c584089be5e9f1c80a3e7babd8c5a0328eac23f3a794f1b` |

Pre-edit copies of every file this task could touch are in the session scratchpad (`b4b5_before/`).

## 3. B-4 root cause and full execution trace

**Pre-fix `verify_durability`** (`db_publication.py`, before this task):

| Step | Code (pre-fix line) | Effect |
|---|---|---|
| 1 | `read_state`, hash check, `_base_ledger` | — |
| 2 | external survival check (reads) | pending revocations in memory |
| 3 | `run_ledger.verify_prior_durability(conn, …)` (`:718`) | **its own transaction: `durable` / `durability_revoked` / `orphaned` COMMITTED to SQLite** |
| 4 | `SELECT output_digest, durable_at …` (`:721`) | may raise (SQLite) |
| 5 | build pending `verified_run` / revocation | — |
| 6 | trial admission of every pending event (`:735–738`) | may raise: clock skew ("recorded before its predecessor"), malformed |
| 7 | `write_state` with the pending events (`:740`) | may raise: disk, permissions |
| 8 | return; CLI prints; exit 0 | — |

**The failure windows.** Any exception in steps 4–7, or a process kill after step 3, leaves the database
**committed** with the new state and the evidence **not saved**.
- The CLI exits non-zero (3, or 1 for an unexpected error), and the step outcome is `failure`.
- In `pipeline.yml` the following stage steps are skipped (`success()` default), but the publish step
  was `if: always()`. It would therefore publish the database: `durable` in SQLite, with no
  `verified_run` in the Git ledger.

**Additional windows found while tracing,** beyond the review's description:
- **Revocation in the opposite direction.** If the Stage 2 rule marked a ledger-verified run
  `durability_revoked` (step 3) and step 6 or 7 failed, the database would be published as revoked while
  the Git ledger still showed an active verification. That is a stale **positive** claim in the
  external ledger.
- **The verify step had no protection beyond the CLI exit.** Run outside a workflow — locally, or by a
  future workflow — `publish` accepted any database.

## 4. The B-4 correction and why it closes every window

| Safeguard | Where | Closes | Why it is needed |
|---|---|---|---|
| **(1) Evidence before state** | `verify_durability` | steps 4–7 | the database is no longer changed until its evidence is saved |
| **(2) Publish-time evidence check** | `publish` | everything (1) cannot: a kill after the commit, a commit that "succeeded" while raising, any database modified outside `verify_durability` | it checks the database actually being published, whatever its history |
| **(3) Workflow guard** | `pipeline.yml` | the explicit requirement that a failed verification step is never followed by publication | (2) only catches inconsistent durable evidence, and a failed step may be inconsistent in ways (2) does not model (e.g. an `orphaned` marking without its revocation event). (3) removes publication after any verification failure |

**(1) Evidence before state** [IMPL]:
- `verify_durability` now opens the transaction itself (`run_ledger._begin_own_transaction`, the
  existing helper).
- It runs `run_ledger._verify_durability`, **the unchanged body** of `verify_prior_durability`. The same
  rule and the same SQL are used, and `run_ledger.py` is not edited.
- It reads `durable_at` and the staged digest inside the transaction, then builds the pending events.
- It **admits every event** against the ledger and **writes the state file**, and only then commits.
- **Any exception before the commit** → `rollback`: the database is byte-identical to the downloaded
  asset, and the state is unchanged.
- **A commit that raises** → the just-saved events are **withdrawn** (the previous state is rewritten),
  then the error is re-raised.
- **A kill after the commit** leaves both the durable row and its saved event; they are published
  together or not at all.

**(2) Publish-time evidence check** [IMPL]. `_check_durability_evidence` runs in `publish` immediately
after the base-ledger check and **before** `ensure_asset` and `git push`. It opens the database
**read-only** (`mode=ro`) and requires:
- every run with `state='durable'` whose `durable_at` is **at or after** this job's `downloaded_at` (a
  new transition, or an unparsable time) to have evidence: a pending `verified_run`, or one already in
  the ledger, with the same run, the same staged digest and `verified_at == durable_at`. Otherwise
  **`durability_evidence_missing`**;
- every pending `verified_run` to match a `durable` row exactly. Otherwise
  **`durability_evidence_mismatch`**.

Both refusals exit 3, with nothing uploaded and nothing pushed.

**Clock skew.** A previous job's `durable_at` that reads as "after" our download because of skew still
passes, because its evidence is already in the ledger. The check fails closed, never open.

**(3) Workflow guard** [IMPL], `pipeline.yml` only:
- The verify step gets `id: verify_durability`.
- The publish condition becomes `always() && steps.verify_durability.outcome == 'success'`.
- The run summary gains a "Verify durability" row.
- The general policy is unchanged: an **unrelated** stage failure still publishes, because the stages
  are `continue-on-error`.
- The dashboard commit already requires `steps.publish.outcome == 'success'`, so a skipped publish
  commits no dashboard. The summary then reports "BAZA NU A FOST PUBLICATA (publish: skipped)" and
  exits 1.
- `populate_events.yml` needs no change: its publish has no `if:` (default `success()`), so it is
  skipped after any failed step.

**Not claimed:** atomicity between SQLite and Git. The guarantee is ordering, plus a check of the
artefact being published, plus a workflow condition.

## 5. Failure-injection evidence for B-4

All tests are in `TestB4FailureInjection` and `TestB4WorkflowGuard` [TEST]. Every failure case asserts
that **no published database can claim new durability without its ledger event**:
- the remote ledger head is unchanged and no asset was uploaded; or
- the database is byte-identical to the downloaded asset, so there is "nothing to publish".

| # | Required case | Test | Result |
|---|---|---|---|
| 1 | ledger event admission failure | `test_1_ledger_event_admission_failure_rolls_the_durable_state_back`: real clock-skew rejection (`run_ledger._now` returns a 2000 timestamp) | raises; run still `confirmed`; database byte-identical; state unchanged; publish = `unchanged` |
| 2 | failure saving the pending state | `test_2_failure_saving_the_pending_state_rolls_the_durable_state_back` (`write_state` → `OSError`) | same |
| 3 | SQLite failure during durability persistence | `test_3a_…inside_the_durability_transaction` (the durable UPDATE executed, then `OperationalError`); `test_3b_…at_commit_withdraws_the_saved_evidence` (the connection's `commit` raises) | same; in 3b the saved evidence is withdrawn |
| 4 | exception after the durable commit, before the step completes | `test_4_exception_after_the_durable_commit_is_caught_at_publish` (commit succeeds, then `KeyboardInterrupt`) | the database **is** durable and the evidence was withdrawn; `publish` → **`durability_evidence_missing`**; ledger head unchanged; **no asset uploaded** |
| 5 | verification fails while the database holds a durable transition | `test_5_failed_verify_step_leaves_a_durable_database_that_cannot_be_published`: the pre-fix behaviour (direct `verify_prior_durability`), then CLI `publish` | CLI exit **3** `REFUSED (durability_evidence_missing)`; nothing published. CLI `verify-durability` with an injected admission failure exits non-zero |
| — | pending evidence without a committed durable row | `test_pending_event_without_its_committed_durable_row_cannot_be_recorded` | **`durability_evidence_mismatch`**; nothing published |
| 6 | pipeline publish skipped after a failed verification | `test_6_pipeline_publication_is_skipped_after_a_failed_verification` (static); `test_every_workflow_that_verifies_durability_guards_its_publication` | exact condition; verify step not `continue-on-error`; stages still `continue-on-error`; dashboard gated on publish success; `populate_events.yml` publish has the default `success()` |
| 7 | success publishes the durable state and its event together | `test_7_success_publishes_the_durable_state_and_its_ledger_event_together` | the ledger `verified_run.verified_at == durable_at`; the **published asset's bytes** contain the run `durable` at that time |
| 8 | CAS rejection | `test_8_cas_rejection_publishes_neither_the_durable_state_nor_the_event` | pointer = the winner; ledger has no verification; the current database (downloaded) holds the run as `confirmed` |
| 9 | a fresh job retries safely | `test_9_a_fresh_job_retries_the_verification_safely` | after a CAS loss a new job downloads the current pointer (run `confirmed`), verifies and publishes; exactly one `verified_run`, by the retrying job |
| — | regression: earlier durable runs with evidence still publish | `test_preexisting_durable_runs_with_ledger_evidence_still_publish` | `published` |

**[DEMO] The tests detect the defect.** `TestB4FailureInjection` was run against the **pre-fix**
`db_publication.py`, loaded from the backup outside the repository (scratchpad `b4_old_detection.py`,
log `b4_old_detection.log`). It ran 11 tests:

| Outcome on the pre-fix code | Tests | Why |
|---|---|---|
| **5 fail** | 1, 2, 4, 5, and "pending without a durable row" | the old code committed `durable` before saving evidence and had no publish check. In test 5 the old CLI actually printed `PUBLISHED …` for a durable database with no ledger event |
| 6 pass | 3a, 3b | those failures were already rolled back by `run_ledger`'s own transaction; they are now pinned |
| | 7, 8, 9, pre-existing durable | normal behaviour, which the fix must preserve |

## 6. B-5 root cause and execution trace

**Pre-fix `fusion_input_gate.admit`** (`:302–312`). When `SELECT … FROM pipeline_runs WHERE stage =
'populate_events'` returned **no rows**, admission depended on two in-database checks:
- no staging rows (otherwise `ledger_inconsistent`);
- no consumption row with a `consumed_run_id` (otherwise `bootstrap_unavailable`).

Otherwise it returned `AdmittedInput(bootstrap=True, consumed_state='legacy_unattributed')`, and
`check_loaded` skipped attribution entirely.

**How a restore re-opened it.**
- Before admission, `prepare_ledger` creates the ledger and consumption tables if they are missing.
- A database restored or replaced **without** `pipeline_runs`, `pipeline_run_staging` and
  `pipeline_run_consumption` therefore had empty tables at that point, so both checks passed.
- Every report was then fused unattributed, even though the external publication ledger records that
  publication history exists.
- Scope B prevents lost updates, but a **compliant** writer can still publish such a database (a
  restore, or a tool that drops tables).

## 7. The retirement mechanism

`src/pipeline/fusion_input_gate.py` [IMPL]:
- **`admit`.** When no `populate_events` run exists, it **rejects** with `no_populate_run`. The detail
  says that `legacy_unattributed` fusion is retired and that populate must run first. The
  `ledger_inconsistent` check for orphan staging rows is kept. No other branch admits without a
  confirmed run.
- **`AdmittedInput.__post_init__`.** It raises `LedgerError` if `bootstrap` is true **or** if
  `consumed_run_id` or `consumed_digest` is missing, so the legacy form cannot be built by any caller.
- **`check_loaded` and `record_consumption`.** The bootstrap branches are removed. Every loaded report
  must be attributed, and `bootstrap` is always written as 0.
- **Docstring.** The "LEGACY BOOTSTRAP" section now documents the retirement and its reason.

**Also changed and kept:**
- **`scripts/fuse_events.py`:** docstring only. Its arguments are unchanged: `--db`, `--limit`,
  `--max-db-mb`, `--apply`, `--identity-scheme`. Neither file reads the environment.
- **Kept, deliberately:** `pipeline_run_consumption`'s CHECK still describes the historical bootstrap row
  form (the schema is unchanged). This is compatible with any table created earlier, and nothing writes
  that form.
- **No new dependency:** fusion does not read GitHub or the publication ledger. Retiring the exception
  in code is sufficient, because the decision no longer depends on any database row.

**Operational consequence.**
- The first Stage 2 pipeline run must populate and confirm a v2 run before fusion; `pipeline.yml` already
  runs populate (step 2) before fuse (step 3).
- A standalone `fuse_events.yml` dispatched on a database without an eligible v2 run is rejected
  (exit 3).
- [NOT VERIFIED] The production database very likely has no run tables yet, because Stage 2 was never
  deployed. So, after adoption, the first fusion must come from `pipeline.yml`.

## 8. Proof that a restored database cannot re-open legacy consumption

**Why it holds:**
- The decision no longer depends on database content beyond "is there a confirmed v2 populate run".
- Every database without one is rejected, so no deletion, restore or republication can create
  eligibility.

**Tests** [TEST]:

| Case | Test |
|---|---|
| no run tables at all | `test_1_database_without_run_tables_is_rejected` |
| empty run tables | `test_2_database_with_empty_run_tables_is_rejected` |
| runs of other stages only | `test_3_database_with_runs_of_other_stages_only_is_rejected` |
| a full normal cycle, then all three Stage 2 tables dropped | `test_6_restored_database_without_the_stage2_tables_is_rejected` |
| repeated publication **through the Scope B protocol** on a local bare repository | `test_7_repeated_publication_of_a_restored_database_never_restores_eligibility` |

In the repeated-publication test, a restored database lacking the run tables is published, then three
rounds each download the current pointer, run `fuse_events --apply` and publish the result. Every round
gives exit 3 `no_populate_run`, with nothing loaded or processed, including after a rejected fusion has
added empty ledger tables.

## 9. Updated tests and changed premises

| Test (`tests/scripts/test_td35_scope_c_fusion_gate.py::TestBootstrap`) | Old premise | New premise |
|---|---|---|
| `test_no_populate_run_ever_recorded_allows_the_legacy_bootstrap` → `…_is_rejected_bootstrap_retired` | admitted, 3 unattributed | rejected `no_populate_run`, no consumption row |
| `test_bootstrap_is_unavailable_once_any_populate_run_is_recorded` → `test_failed_run_after_legacy_reports_is_rejected` | the bootstrap was used once first | the first fusion is rejected; after a failed run still `no_committed_output` (assertion kept) |
| `test_bootstrap_cannot_return_after_an_attributed_consumption` → `test_wiped_ledger_after_an_attributed_consumption_is_rejected` | reason `bootstrap_unavailable` | reason `no_populate_run` (the general rule now covers it) |
| `test_bootstrap_dry_run_writes_no_attribution` → `test_dry_run_without_a_populate_run_is_rejected_and_writes_nothing` | dry run admitted, exit 0 | rejected, exit 3, nothing written |
| `test_bootstrap_never_bypasses_a_started_or_orphaned_run` | rejected | unchanged |

**Why the premise changed.** These tests encoded the Scope C owner decision that the bootstrap be
"removable", disabled once a run exists. B-5 showed that "once a run exists" is read from rows a
restored database can lack. So the adopted code retires it entirely, as this task's policy requires.

No other test file was changed: Stage 2 Core, manifest-v2, Scope B and retention are untouched. A module
comment in the test file records the superseded premise.

## 10. Focused and full-suite results

All commands were run from the repository root on the user's Windows PC, with bytecode writing
disabled (`PYTHONDONTWRITEBYTECODE=1 python -B`), against disposable fixtures.

| # | Command | Result |
|---|---|---|
| 1 | `python -m unittest tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_manifest_v2 tests.scripts.test_td35_scope_b_publication` (after the code changes, before any test edit) | Ran 134 in 391.0 s — **FAILED (failures=4)**: exactly the four bootstrap-premise tests of §9. The Scope B suite, including every durability test, passed **unchanged** under the new ordering |
| 2 | `python -m unittest tests.scripts.test_td35_scope_c_fusion_gate.TestBootstrap` (after §9) | Ran 5 — OK |
| 3 | `python -m unittest tests.scripts.test_td35_b4_b5_remediation` | **Ran 23 tests in 174.405s — OK**, exit 0 |
| 4 | `b4_old_detection.py`: `TestB4FailureInjection` against the pre-fix `db_publication.py` | Ran 11 — **5 fail on the old code**, as expected (§5) |
| 5 | **Focused:** `python -m unittest tests.scripts.test_td35_stage2_run_ledger tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_manifest_v2 tests.scripts.test_td35_scope_b_publication tests.scripts.test_event_retention tests.scripts.test_td35_b4_b5_remediation` | **Ran 243 tests in 546.579s — OK**, exit 0 (35 + 36 + 43 + 55 + 51 + 23) |
| 6 | **Full suite:** `python -m unittest discover -s tests -t .` | **Ran 6395 tests in 2727.068s — OK (skipped=1)**, exit 0 (wall time 45 min 39 s) |

**Full-suite baseline.** The previous full run, after Scope B, was 6,372 OK (skipped=1). +23 is exactly
the new suite, and the single skip is the pre-existing one.

**Disclosed operational note.** A first attempt to start row 6 was launched with a shell `&` and then
stopped (my own process, PID 20076) before completion, so that it could run as a tracked background
task. Its partial output was discarded, and row 6 is the complete run.

**Regression requirements:**

| Requirement | Evidence |
|---|---|
| verified durability still possible | test 7; Scope B durability tests |
| CAS records the correct events | test 7; Scope B suite |
| rejected CAS publishes no new durable state | test 8; `test_rejected_publication_records_no_verification` |
| v1 verifiable but not consumable | `test_v1_runs_still_verify_with_the_v1_recipe`; `test_4_a_v1_run_is_rejected_for_consumption` |
| v2 manifest checks intact | manifest-v2 suite, 43, unchanged |
| fusion output and `fusion_timeline` unchanged | twin-database tests, unchanged and passing |
| publication requires CAS | Scope B static and CAS tests, unchanged |
| no workflow bypasses the B-4 guard | `test_every_workflow_that_verifies_durability_guards_its_publication` |
| the bootstrap cannot re-open | §8 |

## 11. Valid durability and publication still work

All [TEST]:
- `test_7`: verify, then publish, gives `verified_run` and `publication`, with the published bytes
  durable.
- `test_9`: a fresh retry after a CAS loss.
- `test_preexisting_durable_runs_with_ledger_evidence_still_publish`.
- The Scope B suite, unchanged and passing, including:
  - `test_later_verified_download_establishes_durability_and_records_it`;
  - `test_missing_previously_verified_run_is_revoked_in_the_git_ledger` (events-only commit);
  - `test_changed_output_of_a_ledger_verified_run_is_revoked_in_both_places`;
  - `test_rejected_publication_records_no_verification`.
- Valid v2 fusion: `test_8_a_valid_confirmed_v2_run_is_admitted`, plus the Scope C and manifest-v2
  suites.

## 12. Rejected operations leave canonical state unchanged

Each item is [TEST]:
- **B-5 rejections** use `GateFixture.assert_rejected`. It asserts exit 3; that `load_reports`,
  `process_batch` and `persist` were not called; and that all canonical and fusion tables hash
  identically before and after. `test_9_a_rejected_gate_loads_nothing_and_writes_no_canonical_state`
  additionally compares every canonical table with its state before the "restore".
- **B-4 rejections** leave the remote ledger head unchanged and upload nothing; the asset directory
  listing is identical.
- **The gate** may still create the empty Stage 2 ledger tables (`prepare_ledger`), as it always has.
  These are ledger schema, not canonical state.

## 13. Scope B pointer and CAS rules unchanged

- **Diff of `src/pipeline/db_publication.py` against its pre-task copy.** The changed hunks are only:
  - the one-line call in `publish` (`601a602`);
  - `verify_durability` (`678…`);
  - the new `_check_durability_evidence` (`777…`).

  Ledger format, `parse_ledger`, hashing, `GitLedger` (fetch, commit, push), the asset stores,
  `download`, `ensure_asset` and `bootstrap` are byte-identical.
- **Unchanged files:**
  - `scripts/db_publication.py` (`502871d3…`);
  - `tests/scripts/test_td35_scope_b_publication.py` (`38d7f047…`), which passes unchanged;
  - `run_ledger.py` (`77daa348…`).
- **Workflows.** Only `pipeline.yml` changed: 9 diff lines (the `id`, the condition with its comment,
  one summary row). No other workflow, schedule or concurrency group changed.

## 14. Files changed and justification

| File | Change | Diff lines vs pre-task | sha256 before → after |
|---|---|---|---|
| `src/pipeline/db_publication.py` | B-4 (1) evidence-before-state `verify_durability`; (2) `_check_durability_evidence` + its call in `publish`. The previous single-line joined statements are rewritten as normal blocks (resolves review L-6) | 112 | `daeff986…` → `2123fa5a…` (824 lines) |
| `.github/workflows/pipeline.yml` | B-4 (3): `id: verify_durability`; publish `if: always() && steps.verify_durability.outcome == 'success'`; a summary row. CRLF preserved | 9 | `2e70905f…` → `51fe224d…` |
| `src/pipeline/fusion_input_gate.py` | B-5 retirement: `admit` rejection, `AdmittedInput.__post_init__`, bootstrap branches removed, docstring | 56 | `62c511fa…` → `0407ab4b…` (440 lines) |
| `scripts/fuse_events.py` | B-5 docstring only | 7 | `b6cea7ba…` → `05910288…` |
| `tests/scripts/test_td35_scope_c_fusion_gate.py` | `TestBootstrap` premises (§9) | 39 | `ce74189b…` → `a8fb0b33…` |
| `tests/scripts/test_td35_b4_b5_remediation.py` | **new**, 23 tests | — | `7178da96…` (463 lines) |
| `docs/TECHNICAL_DEBT_REGISTER.md` | append-only entry + one-line correction | — | §16 |
| this report | **new** | — | — |

## 15. Remaining limitations and external prerequisites

**Remaining limitations:**
- **No distributed transaction.** SQLite and Git are still two systems. The guarantee is that a database
  with **new** durability cannot be **published** without its evidence.
- **A killed job** can leave a local database that is durable and whose evidence was withdrawn (test 4).
  It cannot be published, and the job is lost; a fresh job re-verifies.
- **The publish-time check** classifies "new" by `durable_at ≥ downloaded_at`. A durable row with an
  **earlier** `durable_at`, but no evidence, that was created *in this job* would need a backdated
  clock. The Stage 2 rule always uses "now", so this is accepted.
- **Durable rows from before adoption.** A `durable` row without ledger evidence that predates this
  job's download (for example from the manual `--assert-published-download` path, which no workflow
  passes) is **not** blocked from republication (review L-7, unchanged).
- **B-5 operational effect:** standalone fusion before the first post-adoption populate run is rejected
  (§7).

**External prerequisites, still open and unchanged by this task:**

| ID | Prerequisite |
|---|---|
| B-1 | branch protection against force push and deletion of `db-publication-ledger` |
| B-2 | GitHub-runner verification: token branch push; `gh` listing, upload and download at scale |
| B-3 | the strict adoption order (pause, drain, merge, bootstrap, verify, resume) |
| B-6 | asset retention before the 1,000-asset limit |

Low findings L-1 to L-5 and L-7 remain as recorded in the review. L-6 is resolved incidentally.
**[NOT VERIFIED]** All GitHub behaviour.

## 16. Final branch, HEAD and working tree

Checked at completion [FACT]:

| Check | Value |
|---|---|
| Branch | `fix-historical-retention` (unchanged) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` (unchanged; no commit) |
| Stashes | 0 |
| Uncommitted paths | 132 → **134** |
| `.pyc` written into the repository | none |

**The +2 uncommitted paths:**
- `tests/scripts/test_td35_b4_b5_remediation.py` (new);
- this report.

These modified files were already counted as uncommitted, so they add no new paths:
- `src/pipeline/db_publication.py` and `src/pipeline/fusion_input_gate.py` (in the untracked
  `src/pipeline/`);
- `tests/scripts/test_td35_scope_c_fusion_gate.py` (untracked);
- `scripts/fuse_events.py` (modified);
- `.github/workflows/pipeline.yml` (modified);
- `docs/TECHNICAL_DEBT_REGISTER.md` (modified).

**Pre-existing work preserved:**
- Every edit was layered on the files as found.
- Files not listed in §14 are untouched; for example `run_ledger.py` `77daa348…`,
  `scripts/db_publication.py` `502871d3…`, `populate_events.yml` `95e9cb40…` and `fuse_events.yml`
  `8bfa6430…` are all unchanged.
- No earlier report was overwritten.

**Register `docs/TECHNICAL_DEBT_REGISTER.md`, append only:**
- 5,083 → 5,153 lines;
- sha256 `f377b561…` → `f2872ee993e18b46fcc3a21703858dce8cce41361feb7775ef593fd30ebf6813`;
- first 5,083 lines hash to `f377b56116dfe6746c584089be5e9f1c80a3e7babd8c5a0328eac23f3a794f1b` (the
  whole previous file);
- earlier checkpoints are unchanged: 4,983 → `8af23308…`; 4,885 → `931a2b51…`; 4,825 → `4582dcf7…`;
  4,769 → `87c3121e…`; 3,913 → `4bc4db51…`.

The appended text is the B-4/B-5 entry, followed by a one-line **correction**. The entry first said
"five" Scope C `TestBootstrap` premises were updated; four were, and one test is unchanged. The
correction is appended rather than edited, to keep the register append-only.

**Confirmations:**
- no commit, push, reset, stash, discard or branch switch;
- no remote write, branch creation or real release-asset operation;
- no workflow run or dispatch;
- no real publication-ledger bootstrap;
- no production, historical, recovery, D20, T6B, T7, V4 or run #19 database opened, and no D20 ledger
  data read;
- no change to trading, broker, IBKR or execution code, to `fusion_timeline`, to fingerprints or to
  identity;
- no Stage 3 or 4 work.
