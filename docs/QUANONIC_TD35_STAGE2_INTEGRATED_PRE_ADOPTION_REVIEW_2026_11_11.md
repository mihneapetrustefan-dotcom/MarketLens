# QUANONIC — TD-35 Stage 2: Integrated Pre-Adoption Review (Scopes A + B + C)

**Date:** 2026-11-11
**Type:** read-only integrated architecture, implementation and adoption-readiness review
**Branch:** `fix-historical-retention` (preserved)
**Only repository write:** this report.

Labels used throughout:

| Label | Meaning |
|---|---|
| **[CODE]** | read in current source |
| **[TEST]** | an existing test asserts it; this review re-ran it (§11) |
| **[RUN]** | observed by a disposable, non-mutating command in this review |
| **[EXT]** | external platform fact or assumption |
| **[NOT VERIFIED]** | — |

---

## 1. Executive summary and readiness verdict

**Verdict: CONDITIONALLY READY — SPECIFIC BLOCKERS REMAIN.**

**The protocol is internally consistent.**
- Scope A stages a complete `populate-manifest-v2` inside one T1 transaction.
- Scope C admits only a confirmed v2 run whose whole eligible set re-verifies, then fuses exactly that
  snapshot.
- Scope B identifies the exact database file and refuses stale publishers through a git
  non-fast-forward compare-and-swap (CAS).

I found no path that reports a false **publication** success, consumes an unconfirmed run, or fuses an
unattributed report under normal operation. The focused suites pass on this snapshot (§11).

**It is not ready to adopt as-is.** Three categories of issue remain:

1. **One integrated code defect (Medium, B-4).**
   - `verify_durability` commits `durable` into the database **before** it checks that the matching
     ledger event is admissible, and before it saves the pending event.
   - If anything fails in that window, `pipeline.yml`'s `if: always()` publish step publishes a database
     whose run is `durable` with **no `verified_run` in the Git ledger**.
   - That is a narrow but real "false durable without external evidence" path.
2. **One cross-scope design gap (Medium, B-5).** Scope C's one-time `legacy_unattributed` bootstrap is
   decided only from rows **inside the database**. Scope B stops lost updates, but a compliant writer can
   still publish a database that lacks the run tables (for example a restore). Fusion would then accept
   unattributed input again, and the gate never consults the Git ledger that still records the history.
3. **Adoption prerequisites that local tests cannot prove** (High, B-1 to B-3, B-6):
   - branch protection against force push and deletion;
   - behaviour on GitHub-hosted runners (`GITHUB_TOKEN` pushes to a new branch; `gh` asset listing,
     upload and download at scale);
   - a strict adoption order — the wrong order causes an outage or a lost update;
   - an owner retention decision before the 1,000-asset release limit.

**Local git CAS demonstrations do not prove behaviour on GitHub Actions runners.**

"Conditionally ready" means ready for an owner decision **after** B-4 and B-5 are resolved or explicitly
accepted and B-1 to B-3 are satisfied. **It is not permission to merge or deploy.**

## 2. Initial and final branch, HEAD and working tree

| Check | Initial (this review) | Final (this review) |
|---|---|---|
| Branch | `fix-historical-retention` | `fix-historical-retention` (unchanged) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` | `f224abc5689ae8b99680c19d16064ca80726d767` (unchanged) |
| Stashes | 0 | 0 |
| `git status --porcelain` entries | 131 (95 untracked) | 132: the 131 before, plus this report only |
| Register sha256 | `f377b56116dfe674…` (5,083 lines, unchanged since Scope B) | `f377b56116dfe674…` (unchanged) |

**Baseline.** The baseline matches the Scope B completion record: 131 paths, the same register digest,
and no file newer than the Scope B report.

**Pre-review hashes.** Before inspection I recorded the sha256 of 135 modified and untracked files,
outside the repository (session scratchpad `review/hashes_before.txt`). §17 compares them.

## 3. Sources and reports inspected

**Reports:**
- `docs/QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md`;
- `docs/QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md`;
- `docs/QUANONIC_TD35_STAGE2_MANIFEST_V2_IMPLEMENTATION_2026_11_11.md`;
- `docs/QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md`;
- `docs/QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md` (Q1–Q3, §8–§9);
- the owner-decision and roadmap documents referenced by it;
- the register's TD-35 entries: Core, Scope C, manifest-v2, Scope B (the last four entries).

**Source** [CODE], read in their current state:

| Area | Files |
|---|---|
| Stage 2 / Scope A | `src/pipeline/run_ledger.py`, `scripts/populate_events.py`, `src/data_access/pipeline_runs_schema.py`, `src/events/retention.py`, `src/events/content_hash.py` |
| Repository and models | `src/data_access/event_repository.py` (`save`, `get`, `_hydrate`, the schema with child-table primary keys), `src/domain/event_models.py` (`StructuredEvent`, `EventConfidence`), `src/domain/fusion_models.py` (`EventReport`) |
| Fusion | `src/fusion/engine.py`, `blocking.py`, `scoring.py`, `clustering.py`, `corroboration.py` |
| Scope C | `scripts/fuse_events.py`, `src/pipeline/fusion_input_gate.py`, `src/data_access/pipeline_consumption_schema.py`, `src/data_access/fusion_schema.py` |
| Scope B | `src/pipeline/db_publication.py`, `scripts/db_publication.py` |
| Workflows | all 27 files in `.github/workflows/` |
| Other database writers | `scripts/reduce_database_size.py`, `scripts/archive_old_articles.py`, `scripts/migrate_news_to_canonical.py`, `run_daily.py` |
| Tests | `test_td35_stage2_run_ledger.py`, `test_td35_scope_c_fusion_gate.py`, `test_td35_manifest_v2.py`, `test_td35_scope_b_publication.py`, `test_event_retention.py` |

**Not opened:** any production, D20, T6B, T7, V4, run #19, historical or recovery database; the D20
ledger module or its data; any remote.

## 4. Reconstructed end-to-end protocol

| # | Transition | Owner | Input assumption | Evidence written | Atomicity boundary | Failure result | Retryable | Stale or partial data consumable? | False confirmed / durable / published possible? |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Resolve the pointer | `db_publication.resolve` (`download`) | ledger branch exists on `origin` | — | read of one fetched commit | `ledger_missing` / `ledger_corrupt` / `no_publication`, exit 3 | yes (fresh job) | no: the whole chain is validated, no fallback [TEST] | no |
| 2–3 | Download and verify the asset | `_download_verified` | asset exists in release `db-latest` | state file (`ledger_commit`, `sha256`, `pointer_entry_hash`) | temp file + `os.replace`; destination untouched on failure | `asset_missing` / `digest_mismatch`, exit 3 | yes (3 transport attempts) | no [TEST] | no |
| 8* | Verify prior durability | `verify-durability` (pipeline, populate workflows) | file hash == downloaded hash | DB: `durable` (Stage 2); state: pending ledger events | DB transaction of `verify_prior_durability`; **the state file is written after it** | `db_changed_since_download` etc.; step fails | next job | — | **yes, narrow: B-4** |
| 4 | T0 + reconcile | `populate_events` → `run_ledger.reconcile_runs`, `start_run` | — | `pipeline_runs` started; settlements | each settlement its own transaction; T0 committed alone | exception → exit 1 | yes | no | no backdating (`confirmed_at = now`) [CODE] |
| 5–6 | T1 + manifest v2 | `populate_events` T1, `build_manifest_v2`, `stage_output` | retention plan computed just before T1 | report rows, links, staging row (manifest v2 + digest v2) | **one explicit transaction, one commit** (`populate_events.py:713…732`) | rollback; run stays `started`, later `failed` | yes | no: a mismatch or unaccountable row fails T1 [TEST] | no |
| 7 | T2 | `confirm_run` | T1 committed | `confirmed` + `confirmed_at = now`, or `orphaned` | own transaction | stays `started`, then reconciled | yes | — | no |
| 9 | Gate: prepare | `fusion_input_gate.prepare_ledger` | no open transaction | reconciliation (apply only) | per-settlement transactions | exit 3 | yes | — | no |
| 10a | Gate: admit | `admit` | inside `BEGIN` | — | the fusion transaction | exit 3, rollback | yes | no: latest committed v2 run; whole eligible set re-verified [TEST] | — |
| 10b | Load + `check_loaded` | `load_reports`, `check_loaded` | same transaction | — | same transaction | exit 3, rollback | yes | no [TEST] | — |
| 11 | Record consumption + persist | `record_consumption`, `persist` | same transaction | consumption row + canonical output | **single commit** (`fuse_events.py:363`) | exception → rollback, no consumption row [TEST] | yes | no | no |
| 12 | Publish | `db_publication.publish` | state from step 3 | asset `marketlens-<sha>.db`; one ledger commit (pending events + publication) | upload (idempotent, immutable) → non-force push of a commit whose parent is `state.ledger_commit` | CAS → exit 4; others exit 3. Asset stays unreferenced | **new job only** | — | no false success; false **failure** possible (L-3) |
| 13 | Readers resolve the new head | step 1 | — | — | — | — | — | — | — |

\* Step 8 runs **between** steps 3 and 4 in `pipeline.yml` and `populate_events.yml`. It verifies the
*previous* populate run.

## 5. Scope A findings

| # | Check | Result | Evidence |
|---|---|---|---|
| A1 | T0/T1/T2 have independent boundaries | **PASS** | T0 `start_run` commits alone. T1 is an explicit `_begin_own_transaction` at `populate_events.py:713`, with its only commit at `:732`. T2 is `confirm_run` → `_begin_own_transaction`. [CODE], [TEST] Stage 2 commit-counting tests |
| A2 | Retention, writes, children, links and staging all in T1 | **PASS** | `delete_event_reports`, `repo.save(commit=False)`, `link_article(commit=False)`, `build_manifest_v2` and `stage_output` all sit between `:713` and `:732`. [CODE] |
| A3 | Rollback leaves nothing accepted | **PASS** | No staging row means reconciliation gives `failed`. [TEST] `assert_t1_fails_closed` and Stage 2 injection tests |
| A4 | The manifest covers every report fusion can select | **PASS** | `ELIGIBLE_TABLE = events`; `load_reports` selects all `events` rows (no WHERE). [TEST] `test_inclusion_rule_matches_the_fusion_report_selection_query` |
| A5 | `produced ∪ retained` = the selection | **PASS** | built from `SELECT event_id FROM events` inside T1; unusable ids fail T1 [TEST] |
| A6 | Deleted reports checked absent | **PASS** | `_present_anywhere` over all six report tables [CODE] |
| A7 | Fingerprint + content-hash coverage vs the fields fusion reads | **PARTIAL** (L-1, L-2) | see the table below |
| A8 | T2, reconciliation and durability pick v1 vs v2 correctly | **PASS** | `verify_committed` dispatches on the manifest's own `recipe` [CODE], [TEST] `test_v1_runs_still_verify_with_the_v1_recipe` |
| A9 | v1 cannot be upgraded or consumed as v2 | **PASS** | the gate refuses `manifest_v1_incomplete`; relabelled v1 → `corrupt_manifest`; Scope B durability skips non-v2 runs [TEST] |
| A10 | No backdating | **PASS** | `confirmed_at`, `durable_at` and the ledger's `verified_at` are all "now"; the ledger rejects `verified_at ≠ recorded_at` and time going backwards [TEST] |
| A11 | Intervening writes cannot yield an inconsistent manifest | **PASS** | the plan is made before T1, but `build_manifest_v2` requires every present row to carry a plan decision and every kept row to still exist; otherwise T1 fails [TEST] |
| A12 | Retained-only and no-write runs | **PASS** | explicit `BEGIN` [TEST] `test_run_with_only_retained_reports_still_stages_inside_t1` |

**A7 — independent field-coverage enumeration.** I read every report attribute that the fusion engine,
blocking, scoring, clustering, corroboration, `load_reports` and `persist` access, directly or through
`EventReport` properties [CODE]. Each is compared with `report_content_payload`
(`content_hash.py:124–153`) and the v2 manifest's fingerprint.

| Field read by fusion | Where | Covered by |
|---|---|---|
| `event_type`, `category`, `subtype` | engine, blocking, clustering | content |
| `title`, `description` | scoring, corroboration | content |
| `event_time`, `publication_time` | engine, scoring, blocking | content |
| `participants` (entity_id, role, entity_type, resolution_confidence) → `all_entity_ids()`, `primary_entity_id()` | engine, blocking, clustering | content (sorted), **see L-1** |
| `instrument_ids`, `sector_ids` | engine | content (sorted) |
| `geography`, `attributes` | engine, scoring | content |
| `confidence.score()` | `corroboration.py:238, 273` | content: all five `WEIGHTS` components; `score()` uses exactly those |
| `extraction_tier` | `corroboration.py:274` | content |
| `evidence[0].source_name` → `source_category` | `fuse_events.py:162`, `fusion_models.py:475` | content (evidence **sorted**), **see L-1** |
| `evidence[0].excerpt` | `corroboration.py:88` | content (sorted), **see L-1** |
| `fingerprint` | `engine.py:111`, `blocking.py:155`, `persist` | **v2 manifest fingerprint** |
| `event_id` | everywhere | manifest identity |
| `version`, `supersedes_event_id`, `detection_time`, `created_at`, `updated_at`, `ingestion_time` | **not read** by fusion (grep: `engine.py:207` `version` is the *canonical* event's own counter; `created_at` uses are fusion's own objects) | n/a |
| `status` | not read by fusion | content anyway |
| `EventReport.lineage`, `language` | always `None` (`load_reports` omits lineage) | n/a |

**Result.** No field fusion reads is outside content plus fingerprint. Two **theoretical** gaps remain,
neither demonstrated as a violation:

**L-1 — order.**
- The content hash **sorts** evidence and participants, while fusion reads `evidence[0]` and the
  **first** PRIMARY participant.
- Hydration issues `SELECT * FROM event_evidence/event_participants WHERE event_id = ?` with **no
  `ORDER BY`**.
- [RUN] `EXPLAIN QUERY PLAN` on an in-memory schema shows both use the composite primary-key autoindex,
  so rows return in key order: evidence by `article_id`, participants by `(entity_id, role)`. That order
  is content-determined and consistent with the sorted hash.
- The guarantee therefore rests on the **query plan, not on an `ORDER BY`**, and no test pins it.
- Populate-produced reports carry one evidence row, so only multi-evidence or multi-primary *retained
  legacy* rows could ever be affected.

**L-2 — normalization.** Floats are rounded to 6 decimals and strings NFC-normalized before hashing,
while fusion consumes the raw values. So a change below 1e-6, or a change only in Unicode normalization,
is not detected.

## 6. Scope C findings

| # | Check | Result | Evidence |
|---|---|---|---|
| C1 | The gate runs before loading | **PASS** | `fuse_events.main` calls `prepare_ledger` and `admit` before `load_reports`. [TEST] `test_gate_runs_before_loading_and_before_persistence` |
| C2 | Latest committed run | **PASS** | max staging rowid, cross-checked against `started_at`; the latest recorded run must be the latest committed one [CODE], [TEST] |
| C3 | Ordering and ambiguity | **PASS** | ties or disagreements → `ambiguous_order`. VACUUM (daily) may renumber rowids; in that case the cross-check rejects rather than mis-selects [TEST] |
| C4 | v1 / malformed v2 rejected | **PASS** | [TEST] manifest-v2 suite: 10 conflict subcases, v1, relabelled v1, v1-shaped entries |
| C5 | Whole eligible set and digest recomputed | **PASS** | `verify_committed` → `read_back_v2` over all of `events` [TEST] |
| C6 | Loaded reports checked before fusion work | **PASS** | `check_loaded`: id, fingerprint, hash, duplicates, completeness [TEST] `TestLoadedReportCheck` |
| C7 | `--limit` cannot load an unattributed report | **PASS** | subset allowed, every member attributed [TEST] |
| C8 | Dry run and rejections persist nothing | **PASS** | [TEST] canonical/fusion table hashes identical; no consumption row |
| C9 | Consumption in the same transaction as the output | **PASS** | the consumption row is inserted, then `persist` commits once (`:363`). No hidden commit: `initialize_fusion_schema` (which commits) runs before the gate (`:409–411`); `identity.*` and `retention.delete_canonical_events` contain no commit [CODE] |
| C10 | Bootstrap cannot return through a failed or legacy run | **PASS within one database**, **PARTIAL across publications** (B-5) | any `pipeline_runs` row disables it [TEST]. A *published* database lacking all ledger tables re-enables it, and the gate does not consult the Git ledger |
| C11 | `fusion_timeline` unchanged | **PASS** | `persist` is untouched; twin-database tests [TEST] |
| C12 | Gate reconciliation cannot invalidate what it consumes | **PASS** | reconciliation only settles `started` runs. If it orphans the latest run, the gate then rejects it (`upstream_orphaned`), which is consistent [TEST] |

**Time-of-check / time-of-use boundaries.** All share one connection and one explicit `BEGIN` transaction
(`fuse_events.py`: `BEGIN` → `admit` → `load_reports` → `check_loaded` → `record_consumption` →
`persist` → commit).

| Boundary | Protection |
|---|---|
| ledger verification → report selection | same transaction. The database uses the **rollback journal** (no `journal_mode=WAL` anywhere except the separate capture store), so the deferred transaction's SHARED lock blocks other committers until it ends |
| selection → hydration | same transaction; `repo.get` runs on the same connection |
| hydration → post-load validation | `check_loaded` hashes the **in-memory objects fusion will use** |
| validation → persistence | same transaction, single commit |

In CI the database is a job-private file, so no concurrent writer exists within a job. **No TOCTOU gap
found.**

## 7. Scope B findings

| # | Check | Result | Evidence |
|---|---|---|---|
| S1 | Append-only; whole chain validated | **PASS (validation)** / **NOT VERIFIED (append-only on the remote)** | `parse_ledger` validates every entry on every read [TEST]. Append-only is enforced by the protocol, but a force push of a **truncated but valid** chain is undetectable by readers → **B-1** |
| S2 | Pointer = the latest publication entry, unambiguous | **PASS** | linear chain (`seq` + `prev_entry_hash`) [TEST] |
| S3 | A commit is based on exactly the observed ledger commit | **PASS** | `git.commit(state["ledger_commit"], …)`; `_base_ledger` re-checks the state against that commit [CODE], [TEST] |
| S4 | A non-force push is the only pointer write | **PASS** | no `+`, `-f` or `--force*`; no other writer [TEST] spy and static scan |
| S5 | No rebase, force or blind retry can rescue a stale writer | **PASS** | a rejection is never retried; transport retries re-send the identical commit [TEST] |
| S6 | A CAS rejection cannot mark the database published or make its asset current | **PASS** | the state is not updated; a reader gets the winner [TEST], [DEMO in the Scope B report] |
| S7 | Asset name = SHA-256 of the complete file | **PASS** | [TEST] |
| S8 | Existence, integrity and upload verification are independent | **PASS** locally / **NOT VERIFIED** on GitHub (B-2) | `ensure_asset`: exists → upload → download-verify [TEST]. `GhReleaseStore.exists` depends on `gh release view --json assets` returning **all** asset names, which is unverified at hundreds of assets. A miss fails closed (`upload_failed`), not falsely |
| S9 | No legacy fallback | **PASS** | [TEST] |
| S10 | Destination unchanged on failure | **PASS** | [TEST] |
| S11 | Competing bootstraps | **PASS** locally | two unrelated root commits; the second is rejected [TEST, with mocked `remote_head`]. On GitHub [EXT] the same git rule applies; NOT VERIFIED there |
| S12 | Verification and revocation never move the pointer | **PASS** | validation forbids it; events-only commits [TEST] |
| S13 | Publication vs durability kept distinct | **PASS** | separate entry types [TEST] |
| S14 | Invalid, duplicate, backdated or conflicting events rejected | **PASS** | [TEST] |
| S15 | Workflows cannot swallow CAS errors | **PASS** | no `continue-on-error` or `|| true` on publish; pipeline summary and dashboard gate [TEST] |

**CAS and durability: the code paths, traced line by line** in `src/pipeline/db_publication.py`.

| Case | Code path | Database durable state vs Git ledger |
|---|---|---|
| pending events, database **unchanged** | `publish`: `events_only` → one commit with the events, pointer unchanged | consistent; the events are recorded only if the CAS succeeds. Occurs for revocation-only pending events (the database is untouched) |
| pending events, database **changed** (the usual `verified_run` case: `durable` written) | asset upload → one commit with the events + publication | consistent: both become current together or not at all |
| CAS rejects | `CasRejected` before `write_state` | consistent: the durable marking lives only in the unpublished file; no ledger event |
| upload verified, **push fails** (transport ×3) | `push_failed`, exit 3 | consistent if the push truly failed. If it secretly succeeded, the publication and its events **are** current, but the job reports failure and the state file is stale. That is a false **negative** (L-3) |
| a later job retries verification | downloads the current pointer; the run is still `confirmed` there (the earlier marking was never published) → verified again → a new `verified_run` | consistent |
| a newer writer publishes between download and CAS | rejected (exit 4) | consistent |
| **exception after `verify_prior_durability` commits (`:718`) but before `write_state` (`:740`)** — e.g. pending-event admission (`:735`) fails on cross-runner clock skew, or an SQLite error on the follow-up `SELECT` | the `durable` row is committed in the file; no pending event is saved; the step fails. In `pipeline.yml` the following stage steps are skipped, but **publish has `if: always()` (`pipeline.yml:308`)** and publishes the file | **INCONSISTENT (B-4):** the database says `durable`, the ledger has no `verified_run`. Later revocation checks cover only ledger-verified runs, so a later loss of this run would go unrecorded externally. Not tested |

**Additional Scope B observations:**
- **L-3, false-negative reporting.**
  - `push` checks `remote head == our commit` afterwards (`:389`). If a later writer fast-forwards past
    us between our push and that check, a successful publication is reported as "NOT PUBLISHED"
    (exit 4).
  - A `[remote rejected]` from branch protection is labelled `cas_rejected`.
  - Neither yields a false success.
- **L-4, two selection rules.** Durability selects the "latest staged run" by `started_at DESC, run_id
  DESC` (`db_publication.py:710`, `run_ledger.py:576`), without the gate's rowid cross-check. With equal
  or skewed `started_at`, durability could verify a different run from the one the gate would consume.
- **L-6, cosmetic.** Two statements at `db_publication.py:701` and `:710` were joined into very long
  lines by a patch artefact (a conditional expression after `.fetchone()`). They are semantically
  correct (the condition is evaluated first) and covered by tests.

## 8. Cross-scope invariant matrix

| Invariant | Scope A | Scope B | Scope C | Integrated result |
|---|---|---|---|---|
| Complete report provenance | PASS (v2 covers all of `events`) | n/a (whole-file digest) | PASS (re-verifies the whole set + loaded objects) | **PARTIAL**: L-1 (order relies on the query plan), L-2 (normalization). To close: a test pinning hydration order, or `ORDER BY` in a future recipe/hydration change (owner decision; identity untouched) |
| Exact database version identified | n/a | PASS (pointer digest; state file) | PASS (run_id + staged digest) | **PARTIAL**: the run→asset link exists only through `verified_run`. A confirmed-but-unverified run is not tied to the asset it was first published in. To close: optionally record the parent asset digest with consumption or T0 |
| No stale publisher can advance the pointer | n/a | PASS locally / NOT VERIFIED remotely | n/a | **NOT VERIFIED**: depends on branch protection (B-1) and runner behaviour (B-2) |
| No unconfirmed run can be consumed | PASS | n/a | PASS | **PASS** |
| No unattributed report can be fused | PASS | — | PASS within a database | **PARTIAL**: B-5 (the bootstrap can reopen in a published database that lacks the run tables) |
| No false durable state | PASS (Stage 2 rule) | — | n/a | **PARTIAL**: B-4 (durable without a ledger record on one failure path); also the manual `--assert-published-download` path, which no workflow passes, marks durable with no ledger record |
| No false publication success | n/a | PASS | n/a | **PASS**. False *failures* are possible (L-3) |
| Rejected operations are non-destructive | PASS (T1 rollback) | PASS (unreferenced asset only) | PASS (nothing written; dry-run reconciliation is a preview) | **PASS**. Note: `--apply` gate reconciliation writes ledger settlements before a possible rejection, by design |
| Retry preserves lineage | PASS (reconciliation) | PASS (new job from the current pointer) | PASS | **PASS** |
| Legacy transition fails closed | PASS (v1 verifies, never consumed) | PASS (no ledger → refuse) | PASS (`manifest_v1_incomplete`) | **PASS**, at the cost of an outage if the order is wrong (B-3) |

## 9. Cross-scope failure scenarios

| # | Scenario | Expected | Implemented | Tested | Remaining risk | Operational response |
|---|---|---|---|---|---|---|
| 1 | T1 fails after deletions begin | full rollback | rollback; run `started` → `failed` | yes (Stage 2 injections; v2 `assert_t1_fails_closed`) | none found | re-run populate |
| 2 | T1 commits, T2 interrupted | reconcile later | `reconciled_confirmed` at reconciliation (`confirmed_at = now`) | yes | none | none needed |
| 3 | Report inserted after T1, before fusion | fusion refuses | `digest_mismatch` "unattributed"; T2 → `orphaned` if it lands before T2 | yes | none | find the writer; re-run populate |
| 4 | Retained report changes before fusion | refuse | `digest_mismatch` "retained report content differs" | yes | L-1/L-2 (theoretical) | re-run populate |
| 5 | Two publishers, same head | first wins, second refused | exit 0 / exit 4 | yes + local demo | remote behaviour B-1/B-2 | re-run the loser |
| 6 | Upload done, CAS lost | asset unreferenced, pointer unchanged | as expected | yes | storage only | none |
| 7 | Transport timeout after a push that succeeded | treat as published | identical re-push → "up to date" → success. If all 3 attempts fail: `push_failed` though published | no | false failure; state stale; dashboard not committed (L-3) | check `status`; no data loss |
| 8 | Missing or corrupt ledger | fail closed | exit 3 | yes | outage until repaired | restore the branch from history (needs protection, B-1) |
| 9 | Corrupt asset | fail closed, destination untouched | `digest_mismatch` | yes | none | investigate the release |
| 10 | Ledger-verified run missing later | record revocation externally | `durability_revoked`, events-only commit | yes | none | investigate the publisher |
| 11 | Verification queued, CAS lost | nothing recorded anywhere | as expected | yes | none (the next job re-verifies) | none |
| 12 | Ledger branch deleted / force-pushed | refuse / detect | deletion → `ledger_missing` (all jobs stop; bootstrap would become possible again). A force-pushed **valid truncation** is **accepted** | deletion: yes. Truncation: **no (undetectable)** | **B-1** | protect the branch; restore from history |
| 13 | Database still v1 at activation | refuse fusion until the next populate | `manifest_v1_incomplete` | yes | the production database most likely has no run tables, so the first populate stages v2 directly (NOT VERIFIED) | run populate first |
| 14 | A workflow starts during the merge/bootstrap transition | — | after merge, before bootstrap: `ledger_missing`, exit 3. A run started on the **old** definition that uploads to the legacy asset after the bootstrap snapshot: **lost update** (the new protocol never sees it) | static only | **B-3** | pause, drain in-flight runs, then bootstrap |
| 15 | A long writer overlaps daily and loses | loud failure, no overwrite | exit 4; its work is discarded (previously it silently overwrote daily's work) | yes (CAS) | operational: `cache_price_candles` (~2.5 h) or a manual research run started during the day can lose to `daily` (13:00, 16:30, 21:15 UTC) | schedule long jobs in the 15 h 45 m overnight gap; re-run losers |
| 16 | A local tool uses the old asset | not current | repository code has no release access outside the module [TEST]. Tools outside the repository: **NOT VERIFIED** | partial | out-of-repo uploads are ignored by readers, but are also **lost work** if someone relies on them | inventory owner-side tools |

## 10. Workflow and external reader/writer inventory

My independent re-inventory [CODE] matches the Scope B report:

| Group | Workflows |
|---|---|
| **19 writers** | `archive_articles`, `backfill_article_entities`, `build_event_studies`, `build_research_observations`, `cache_price_candles`, `compute_features`, `daily`, `evaluate_signals`, `fuse_events`, `generate_signals`, `migrate_phase1`, `monthly_backfill`, `pipeline`, `populate_events`, `predict`, `reduce_db_size`, `run_paper_session`, `run_trading_loop`, `train_models` |
| **4 readers** | `evaluate_portfolio_risk`, `rebuild_dashboard`, `run_backtest`, `verify_phases` |
| **1 retired** | `migrate_db_to_release` |
| **1 bootstrap** | `bootstrap_db_publication` |
| **2 unrelated** | `tests`, `test_email` |

**Checks:**

| # | Check | Result |
|---|---|---|
| 1–3 | every reader and writer resolves the ledger; writers publish via the shared CLI; no legacy asset use | **PASS** [TEST] static |
| 4 | no bypass of the CLI | **PASS** (no `gh release` in any workflow except the bootstrap's explicit legacy read) |
| 5 | schedules and concurrency preserved | **PASS**, compared with `HEAD` [TEST] |
| 6 | permissions minimal | **PASS** for the declared set. **Sufficiency NOT VERIFIED (B-2):** writers need `contents: write` to push a new branch and upload assets |
| 7 | no CAS failure swallowed | **PASS** |
| 8 | dashboard | **PASS** for `pipeline.yml`. `daily.yml` commits `docs/` only after publish succeeds (no `if: always()`). `rebuild_dashboard.yml` builds from the verified pointer |
| 9 | retired migration cannot write | **PASS** (`contents: read`, `exit 1`) |
| 10 | bootstrap guarded | **PASS**: `workflow_dispatch` only; `BOOTSTRAP` confirmation and digest passed through env; refuses if the branch exists |

**Other observations:**
- **Checkout credentials.** All workflows use `actions/checkout@v4` with default options (credentials
  persisted). The ledger `fetch`/`push` rely on that [CODE]; NOT VERIFIED on GitHub.
- **Pre-existing, unchanged by Scope B.** In `daily.yml` the database is published **before** the
  archive files (`data/archives/`) are committed to `main`. If that commit fails after a successful
  publication, the published database lacks articles whose only archive copy died with the runner.
  Retention could then classify their reports as `delete_article_gone`. This ordering predates TD-35;
  it is recorded here as an adjacent risk, not a Stage 2 finding.
- **Non-workflow scripts.** None performs release access [TEST] static scan. Recovery tooling points at
  protected local backups and was not opened.

## 11. Test evidence and limitations

**Run in this review [RUN]:**
- **Command:**
  `PYTHONDONTWRITEBYTECODE=1 python -B -m unittest tests.scripts.test_td35_stage2_run_ledger tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_manifest_v2 tests.scripts.test_td35_scope_b_publication tests.scripts.test_event_retention`
- **Safety.** Every case uses temporary directories outside the repository, local bare git repositories
  and a mocked release. Bytecode writing was disabled, so no `.pyc` was created in the repository; 0
  newer `.pyc` files were found afterwards.
- **Result:** **Ran 220 tests in 564.059s — OK**, exit 0. That is 35 Stage 2 Core, 36 Scope C,
  43 manifest-v2, 55 Scope B and 51 retention tests.

**Not re-run.** The full suite was not repeated: no code changed since its recorded runs. The recorded
results, which are **not a review run**, are:
- after manifest-v2: 6,317 OK (skipped=1);
- after Scope B: first 6,372 with 1 failure (a superseded boundary test, then updated), then 6,372 OK
  (skipped=1), exit 0.

**Additional disposable command [RUN].** `EXPLAIN QUERY PLAN` on an in-memory event schema (L-1).

**Limits of this evidence:**
- **The tests pass on this snapshot.** That shows each scope's contract and the local integration; it
  does not prove integrated correctness in production.
- **The following are not covered by any test:**
  - B-4 (no failure-injection test between the durable commit and the state write);
  - B-5 across publications;
  - L-1 hydration order;
  - L-3 false negatives (push timeout after success; a later fast-forward before the post-check;
    `[remote rejected]`);
  - a force-pushed truncation (scenario 12);
  - every GitHub-runner behaviour (§12).
- **Timing.** Scope B tests are slow on this Windows machine (≈0.3–3 s per git process), not because
  of protocol work.

## 12. External platform and security assumptions

| Assumption | Status | Consequence if false | Evidence needed |
|---|---|---|---|
| Git refuses a non-fast-forward, non-force push | [EXT] documented git behaviour; [RUN] local git 2.55.0 | the CAS fails | a scratch-repository test on GitHub |
| Branch protection forbids force push and deletion on `db-publication-ledger` | **not configured** (owner action) | a valid truncation is accepted silently; deletion stops all jobs and reopens the bootstrap | a ruleset applied and verified |
| `GITHUB_TOKEN` (`contents: write`) can create and push `db-publication-ledger` | **NOT VERIFIED** | every publication fails (and is reported as CAS-rejected, L-3) | a scratch dispatch |
| A ruleset that restricts pushes must still allow the workflow token | **NOT VERIFIED** | as above | ruleset design |
| `gh release view --json assets` lists all assets; `gh release download --pattern <name>` finds a 64-hex name among hundreds | **NOT VERIFIED** | `exists` misses → `upload_failed`; download misses → readers fail closed (availability, not integrity) | a scratch release with >100 assets |
| Upload without `--clobber` of a new name succeeds; behaviour for an existing name is undocumented | [EXT] partially (gh manual documents only `--clobber`) | handled: existence is checked first | — |
| 1,000 assets per release; each file < 2 GiB; no total size limit | [EXT] GitHub "About releases" | uploads fail at the limit, so publishing fails closed | — |
| An interrupted upload does not leave a blocking partial asset | **NOT VERIFIED** | that exact digest could never be published (its content changes next run anyway) | a scratch test |
| Runner clocks are close (ledger `recorded_at` must be non-decreasing across runners) | [EXT] hosted runners are NTP-synchronized; not verified | publication fails closed; can trigger **B-4** | — |
| No unauthorized but valid ledger rewrite | integrity, not authenticity: anyone with push access can append a well-formed entry | a malicious pointer move | access control on the branch (B-1); optionally signed commits (future) |
| No out-of-repository tool uses the legacy asset as current | **NOT VERIFIED** | lost work, not corruption | owner inventory |

**Local git CAS demonstrations — the Scope B demo and tests on a bare repository — do not prove behaviour
on GitHub Actions runners.**

## 13. Bootstrap and adoption sequence

This is a recommendation only; **no step was performed.**

1. **Prepare branch protection** for `db-publication-ledger`: no force push, no deletion, and the
   workflow token allowed to push. A ruleset can target the ref name before the branch exists [EXT, not
   verified for this repository].
2. **Verify the runner assumptions on a scratch repository** (B-2):
   - token push to a new branch;
   - `gh` listing, upload and download with content-addressed names;
   - a non-fast-forward rejection.
3. **Resolve or accept B-4 and B-5** by owner decision.
4. **Pause every database workflow.** Disable the scheduled `daily.yml` and `pipeline.yml` and refrain
   from manual dispatches. **Wait until no run is in progress or queued.** A run started on the old
   definition still uploads to the legacy asset.
5. **Merge.** Readers now fail closed (`ledger_missing`) until step 7. Workflows are disabled, so there
   is no visible outage.
6. **Download the legacy `db-latest/marketlens.db`** out of band, inspect it, and record its SHA-256.
   This must happen **after** the last legacy write (step 4).
7. **Dispatch `bootstrap_db_publication.yml`** with `BOOTSTRAP` and the digest. A dispatched workflow
   runs even while the others are disabled.
8. **Verify.** Run `db_publication.py status` (read-only), then **one** manual writer and **one** reader.
   Confirm a second publication whose parent is the bootstrap digest.
9. **Resume** the scheduled workflows.

**Wrong orders and their effect:**

| Wrong order | Effect |
|---|---|
| merge with workflows enabled, before bootstrap | every scheduled run fails (outage) |
| bootstrap before draining legacy writers | legacy uploads after the snapshot are silently lost |
| bootstrap from a stale local copy | a newer legacy state is lost |
| no branch protection | an undetectable rewrite is possible |
| re-enable before verifying token pushes | every publication fails |

## 14. Asset storage and retention

- **No deletion is implemented, and K is not chosen** (owner decision; unchanged by this review).
- **Growth:** about 3–4 publications a day, at 133–311 MB each.
- **The binding limit** is [EXT] 1,000 assets per release, reached in about 8–11 months.
- **Effect at the limit:** the publish step fails closed and stops all writers — an availability event,
  not data loss.
- **A future policy must keep:**
  - the current pointer's asset;
  - every asset referenced by `verified_run` or `durability_revoked`;
  - a grace period longer than the longest job.

  It must also record its deletions in the ledger.
- **Release rotation** (a new tag per period) is an alternative that needs a ledger schema change
  (`release_tag` is fixed to `db-latest` in v1).

## 15. Blockers and severity

| ID | Severity | Type | Blocker |
|---|---|---|---|
| **B-1** | High | external prerequisite | branch protection against force push and deletion of `db-publication-ledger` is absent; readers cannot detect a valid truncation |
| **B-2** | High | external verification | runner behaviour unverified: token branch push, `gh` asset listing, upload and download at scale |
| **B-3** | High | operational | adoption order (§13); the wrong order causes an outage or a silent lost update |
| **B-4** | Medium | **code defect** | `verify_durability` commits `durable` before the ledger event is admitted and saved; `pipeline.yml` publish `if: always()` can publish it without a `verified_run` (§7). Not tested |
| **B-5** | Medium | design gap | Scope C bootstrap can reopen in a published database lacking the run tables; the gate ignores the Git ledger |
| **B-6** | Medium | owner decision | retention or rotation before the 1,000-asset limit |

**Non-blocking:**

| ID | Severity | Finding |
|---|---|---|
| L-1 | Low | hydration order relies on the query plan |
| L-2 | Low | hash normalization |
| L-3 | Low | false-negative publish reporting and misleading "CAS" label |
| L-4 | Low | different run-selection rules (durability vs gate) |
| L-5 | Low / operational | long writers lose CAS to `daily` (scenario 15) |
| L-6 | Cosmetic | joined long lines in `db_publication.py` |
| L-7 | Low | manual `--assert-published-download` durability has no ledger record |

## 16. Recommended bounded follow-up tasks

These need **owner approval**. None is implemented here, and no TD ID is created.

1. **B-4 fix (small, Scope B).** Admit and persist the pending ledger event **before** marking `durable`,
   or skip publishing when the verify step failed. Add a failure-injection test.
2. **B-5 decision (small, Scope C).** Either retire the `legacy_unattributed` bootstrap after adoption,
   or require the gate to refuse the bootstrap when the publication ledger shows any earlier publication
   or verification.
3. **Scratch-repository verification (B-2).** A disposable GitHub repository with token push,
   `gh` upload, listing and download of more than 100 assets, and a rejection test. Owner-run, not
   production.
4. **Branch-protection ruleset (B-1)**, owner-configured, with a verification checklist.
5. **Optional hardening (L-1, L-3, L-4):**
   - pin the hydration order with a test, or add `ORDER BY` in a future recipe version;
   - post-push check by ancestry, not equality; distinguish `[remote rejected]` from CAS;
   - share one run-selection rule.

**Register recommendations** (owner approval required; **not written**, since the register is untouched
in this task):
- record B-4 and B-5 as findings against the Scope B / Scope C entries;
- note the pre-existing `daily.yml` publish-before-archive-commit ordering (§10).

## 17. No-production / no-remote / no-workflow confirmation

Verified at completion [RUN]:

| Statement | Status |
|---|---|
| Branch and HEAD unchanged | **confirmed**: `fix-historical-retention`, `f224abc5689ae8b99680c19d16064ca80726d767` |
| Every original tracked and untracked change preserved | **confirmed**: the sha256 of all 135 modified/untracked files are identical before and after; the only difference in `git status --porcelain` is this report |
| Only one new file | **confirmed**: this report |
| No source, test, workflow, schema, configuration or register change | **confirmed**: register `f377b561…` (5,083 lines) unchanged |
| No temporary file inside the repository | **confirmed**: no `.pyc` written (bytecode disabled); scratch files live in the session scratchpad only |
| No stash, commit, push, reset, discard or branch switch | **confirmed** (0 stashes) |
| No remote branch created, no remote write, no release asset uploaded, replaced or deleted, no network access | **confirmed**: tests used local bare repositories and a mocked release only |
| No GitHub Actions workflow run or dispatched | **confirmed** |
| No production, D20, T6B, T7, V4, run #19, historical or recovery database opened; D20 ledger data not read | **confirmed** |
| No live or paper trading, IBKR, broker or execution operation | **confirmed** |
| No implementation, fix, branch-protection change, bootstrap, merge, deployment or retention change | **confirmed** |
