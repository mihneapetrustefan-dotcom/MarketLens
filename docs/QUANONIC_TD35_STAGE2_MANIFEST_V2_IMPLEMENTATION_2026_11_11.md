# QUANONIC — TD-35 Stage 2: `populate-manifest-v2` with retained-report provenance

**Date:** 2026-11-11
**Type:** bounded local implementation and verification
**Branch:** `fix-historical-retention` (preserved)
**Status:** implemented in local, uncommitted code; demonstrated only in disposable SQLite test
databases; **not deployed, not adopted in production, not merged, not committed.**

Labels used throughout:
- **[IMPL]** — implementation completed;
- **[TEST]** — tests passed;
- **[DEMO]** — behaviour demonstrated only in disposable test databases;
- **[NOT VERIFIED]** — behaviour not verified;
- **[NOT DONE]** — deployment or production adoption not performed.

---

## 1. Executive summary and precise scope

**Problem.**
- The Scope C fusion input gate verified a populate run's `populate-manifest-v1` digest.
- v1 listed only the reports that run *produced* and *deleted*.
- `fuse_events` consumes **every** row of `events`. That includes reports retention keeps from earlier
  runs, for example reports whose source article was archived.
- Those retained reports were fused with **no digest covering them**. Scope C could only count them as
  unattributed.

**Result** — what this task did:
- **[IMPL]** Defined and implemented `populate-manifest-v2` and `populate-output-digest-v2`. The manifest
  is built and staged **inside the existing T1**. It records the complete post-T1 report state of
  `events`:
  - **produced** reports: id, fingerprint, content hash;
  - **retained** reports: id, fingerprint, content hash, retention KEEP verdict;
  - **deleted** reports: id, retention DELETE verdict;
  - this run's `creates` links.
- **[IMPL]** The digest re-reads the **whole** `events` table, so any missing, extra, changed or
  unreadable report fails verification.
- **[IMPL]** The fusion gate now:
  - consumes only v2 (v1 is rejected as `manifest_v1_incomplete`);
  - validates categories against the lifecycle;
  - after loading the reports, checks that every loaded report is attributed by the verified manifest
    with an identical fingerprint and hash.

  Unattributed eligible reports can no longer pass.
- **[TEST]** 43 new focused tests pass. Together with the updated Stage 2 Core, Scope C and
  retention suites: 165 tests OK. Full suite: **6,317 OK (skipped=1), exit 0**.
- **Found while testing (§9, §10).** The first full-suite run failed 4 end-to-end tests in
  `tests/scripts/test_event_retention.py`:
  - their hand-written `events` fixture used `category='corporate_action'` and
    `extraction_tier='deterministic'`;
  - neither value has ever existed in `EventCategory` / `ExtractionTier`, so the rows could not be
    hydrated, and the committed `fuse_events` already crashed on them (exit 1, `ValueError`);
  - v2 correctly refuses to attribute such a row (T1 fails closed).

  The fixture was corrected to valid enum values. No assertion was changed, and a v2 test pins the
  refusal.
- **[DEMO]** The pre-v2 code fused each of three gap scenarios with exit 0 (§11). The new code rejects
  each with exit 3, and the canonical tables stay unchanged.
- **[NOT DONE]** No deployment, migration, backfill, workflow change or production adoption.

**In scope:**
- the v2 recipes;
- their T1 construction;
- v2 verification (T2, reconciliation, durability, gate);
- the gate's v2 validation and post-load attribution check;
- tests, the register entry and this report.

**Out of scope, untouched:**
- Stage 3 and later;
- Scope B (publication protection);
- workflows;
- migrations and backfills;
- V5 replay;
- broker and trading code;
- `fusion_timeline`;
- the identity and fingerprint schemes.

## 2. Initial branch, HEAD, working tree and safeguards

**Checked before editing [FACT]:**

| Check | Result |
|---|---|
| Branch | `fix-historical-retention` |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Stashes | 0 |
| Uncommitted paths (`git status --porcelain`) | 100 |
| `docs/TECHNICAL_DEBT_REGISTER.md` | 4,885 lines, sha256 `931a2b51992bb8c19905a9c6c66bd93728d9f0654cb1adb7058a8ed4005e3d31` |
| `src/pipeline/run_ledger.py` | sha256 `62d9b1329c38c997…` (Scope C state) |
| `src/pipeline/fusion_input_gate.py` | sha256 `d67bfc923ce96e33…` |
| `scripts/populate_events.py` | sha256 `72e1a5514a3ba6a3…` |
| `scripts/fuse_events.py` | sha256 `5566a2d8f0214b95…` |
| `src/events/retention.py` | sha256 `e3da1153114ff52b…` (not edited) |

**Pre-edit copies.** Pre-edit copies of every file this task could touch were saved outside the
repository, in the session scratchpad (`v2_before/`). They are used for the before/after evidence in §11.

**Read before editing:**
- the Stage 2 Core implementation (`run_ledger.py`, `populate_events.py` T0/T1/T2);
- the Scope C gate (`fusion_input_gate.py`, `fuse_events.py`);
- the consumption schema;
- retention (`src/events/retention.py`);
- the content-hash recipe (`src/events/content_hash.py`);
- `EventRepository.get` and `_hydrate`;
- the fusion engine's use of report fields;
- the Stage 2 and Scope C tests;
- the Scope C register entry.

**Safeguards applied:**
- no branch switch;
- no commit, push, reset, stash or discard;
- no production, historical, recovery, D20, T6B, T7, V4 or run #19 database opened;
- disposable SQLite files in temporary directories only;
- no workflow run or changed;
- no network.

## 3. Root cause of the v1 retained-report gap

**1. What v1 recorded.** The v1 manifest was built from the run's *expected outputs*:
- `produced`: the StructuredEvents it wrote;
- `deleted`: the ids retention deleted;
- `links`: its links.

`run_ledger.py`'s docstring stated the boundary explicitly: rows retention KEPT "were produced by
earlier runs and are not this run's output".

**2. What fusion reads.** Fusion's input query is different:
- `fuse_events.load_reports` runs `SELECT event_id FROM events ORDER BY publication_time DESC, event_id`
  with no filter, then `EventRepository.get` per row.
- So fusion consumes `produced ∪ every row retention kept`.
- Since the TD-20/PR #3 retention repair, the kept rows are a large, deliberate population: archived
  sources, out-of-scan rows, unresolved rows, terminal history.

**3. The mismatch.**
- The verified set (v1 `produced`) was a strict subset of the consumed set.
- Scope C admitted the run on the subset's digest and only counted the rest
  (`unattributed_report_count`).
- A retained report could therefore be changed, added or removed after populate and still be fused.
- **[DEMO]** Three such cases were fused by the pre-v2 code with exit 0 (§11).

**4. A second, smaller gap: the fingerprint.**
- Fusion reads the report's stored `fingerprint` (`src/fusion/engine.py:111`, `blocking.py:155`), and
  `persist()` writes it to canonical rows.
- `report-content-v1` deliberately excludes it as identity, not content.
- So even a v1 *produced* report's fingerprint was unverified.

## 4. v2 manifest structure and versioned recipes

Both recipes are documented in the module docstring of `src/pipeline/run_ledger.py`. All JSON is
canonical: `sort_keys`, separators `(",", ":")`, `ensure_ascii=False`, UTF-8.

**`populate-manifest-v2`:**

```json
{"recipe": "populate-manifest-v2",
 "content_recipe": "report-content-v1",
 "eligible_table": "events",
 "produced": [[report_id, fingerprint|null, "report-content-v1:sha256:<64 hex>"], ...],
 "retained": [[report_id, fingerprint|null, "report-content-v1:sha256:<64 hex>", keep_verdict], ...],
 "deleted":  [[report_id, delete_verdict], ...],
 "links":    [[article_id, report_id, "creates"], ...]}
```

**Ordering:**
- `produced`, `retained` and `deleted` are each sorted by `report_id`; ids are unique, so the order is
  total.
- `links` are sorted as whole entries.

**What each field reuses:**
- **Identity:** `report_id`, the existing deterministic id (`sha1(article_id|event_type)`), unchanged.
- **Content:** `report-content-v1`, unchanged.
- **Fingerprint:** the stored `events.fingerprint` (`compute_event_fingerprint`), unchanged.

  It is recorded because fusion consumes it. **No new identity scheme was introduced.**
- **KEEP verdicts:** `keep_archived_source`, `keep_out_of_scan_scope`, `keep_unresolved`,
  `keep_terminal_history`.
- **DELETE verdicts:** `delete_no_provenance`, `delete_article_gone`, `delete_id_scheme_remnant`.

  These are exactly the verdicts `plan_event_report_retention` can produce for event reports, imported
  from `src/events/retention.py` as `REPORT_KEEP_VERDICTS` / `REPORT_DELETE_VERDICTS`.

**`populate-output-digest-v2`.** The digest string is `"populate-output-digest-v2:sha256:" + sha256(canonical JSON of)`:

```json
{"recipe": "populate-output-digest-v2",
 "manifest_recipe": "populate-manifest-v2",
 "manifest_sha256": "<sha256 of the canonical manifest JSON>",
 "eligible": [[report_id, fingerprint, content_hash|null], ...],   // EVERY identifiable events row, re-read
 "unidentifiable": <count of events rows with NULL/empty/non-text event_id>,
 "deleted": [[report_id, present_in_any_report_table], ...],
 "links":   [[article_id, report_id, relation, link_row_exists], ...]}
```

**Properties:**
- `manifest_sha256` binds the categories and verdicts into the digest. A consistently relabelled
  manifest is therefore detected even when it is well formed (§7).
- **Determinism:**
  - the same logical database state gives the same manifest and digest, whatever the row insertion
    order;
  - `fusion-input-v1` and the run id are not part of either;
  - **[TEST]** `test_same_logical_state_gives_the_same_manifest_regardless_of_row_order`,
    `test_multiple_retained_reports_are_ordered_and_digested_deterministically`.

**`populate-output-digest-v1` semantics are preserved unchanged.** The v1 functions are unedited:
`build_manifest`, `read_back`, `digest_of`, `manifest_problems`. They still verify every
already-staged v1 run.

**Staging row (`pipeline_run_staging`, schema unchanged):**
- `manifest_recipe = 'populate-manifest-v2'`;
- `digest_recipe = 'populate-output-digest-v2'`;
- `expected_report_count`, `deleted_count` and `link_count` keep their meaning (produced, deleted,
  links).

The retained count is not given a column; it is in `manifest_json`.

## 5. Report inclusion and category semantics

**Inclusion rule (the eligible set):**

> produced ∪ retained == { `event_id` of every row in `events` after T1 }
> == the row set `fuse_events.load_reports(conn, None)` selects.

The two agree by construction. Both read the whole `events` table with no filter. `--limit` only takes a
prefix of the same ordered selection, and the post-load check requires the loaded rows to be a subset of
the attributed set. **[TEST]** `test_inclusion_rule_matches_the_fusion_report_selection_query` pins the
fusion query text and the absence of any `WHERE` in `load_reports`.

| Category | Meaning | Values come from | T1 requirement |
|---|---|---|---|
| produced | written by THIS run (INSERT OR REPLACE), with its `creates` link | the expected in-memory StructuredEvent; then read back and required to match exactly | present after T1 |
| retained | any other `events` row present after T1 | read from T1's own snapshot. This run did not write it, so its current state *is* its expected state; the point is to pin it for later verification | must carry THIS run's retention decision with a KEEP verdict |
| deleted | retention decided DELETE | the plan's verdict | absent from all six report tables after T1 |

**T1 fails closed (raises `LedgerError`, rolls back, exit 1, run stays `started` and is later reconciled
`failed`) on:**
- an `events` row with no usable id (NULL, empty or non-text);
- a retained row that cannot be hydrated or hashed;
- a present row with no retention decision from this run. Example: a row inserted after the plan was
  made, since the plan is computed just before T1;
- a present row whose decision was DELETE;
- a KEEP-decided row that is no longer present;
- an unknown verdict;
- a produced report that also carries a retention decision;
- duplicate produced ids.

Nothing is omitted. **[TEST]**:
- `test_report_row_without_usable_identity_fails_t1_instead_of_being_omitted`;
- `test_unreadable_retained_report_fails_t1_instead_of_being_omitted`;
- `test_present_report_without_a_retention_decision_fails_t1`;
- `test_builder_rejects_duplicate_and_conflicting_inputs`.

**A retained report is never labelled produced:**
- it is not written by the run;
- it has no link in this run's manifest;
- the gate checks that `links` correspond one to one with `produced`.

**[TEST]** `test_retained_report_is_included_with_identity_hash_and_keep_verdict_not_as_produced`.

## 6. Relation to the T1 boundary

The T0 / T1 / T2 lifecycle is unchanged. Within T1, in `scripts/populate_events.py`:

1. **New: T1 is opened explicitly** (`run_ledger._begin_own_transaction(conn, "T1")`, the existing
   helper; it refuses if a transaction is already open).
   - Previously T1 started implicitly at the first DML statement.
   - A run that wrote and deleted nothing never opened a transaction, so `stage_output` raised: "must
     run inside the stage's output transaction". **[DEMO]** The pre-v2 copy fails exactly this way on a
     `--since 2099-01-01` run (exit 1, `EROARE T1`).
   - v2 makes such retained-only runs normal: for example, all sources archived or nothing scanned.
   - Making T1 explicit is therefore narrowly necessary. It is still one transaction with one commit,
     and the first-seen reads now share T1's snapshot.
2. Retention deletions, report writes, child rows and links happen as before (unchanged).
3. **`build_manifest_v2`** runs inside T1, after step 2, reading T1's own uncommitted state. So the
   manifest describes the after-retention, after-write state, never a mixture.
4. `stage_output` dispatches on the manifest's recipe:
   - it re-reads the whole eligible set (`read_back_v2`) and requires an exact match
     (`manifest_problems_v2`);
   - it computes the v2 digest and inserts the staging row.
5. `conn.commit()` — the only commit of stage output (unchanged).

Then T2 (`confirm_run`, its own transaction) verifies with the same recipe, now over the whole eligible
set.

**What a failed or incomplete T1 leaves:**
- no staging row;
- the previous output fully intact;
- a run that reconciliation marks `failed`.

It can never be accepted. **[TEST]** `assert_t1_fails_closed` asserts:
- identical report tables (repr-sorted);
- an identical staging table;
- the run still `started`.

No second transaction window was introduced.

**One semantic strengthening, deliberate.** Because v2 verification covers the whole eligible set, T2,
reconciliation and durability verification now also detect a report **added or changed after T1**, not
only changes to produced rows. **[TEST]**:
- `test_report_added_between_t1_and_t2_orphans_the_run`: an `orphaned` run, with a note naming the
  unattributed report;
- `test_durability_verification_uses_the_complete_set`: a changed retained report causes
  `durability_revoked`.

The states, their transitions and the opt-in durability rule are unchanged.

## 7. How the fusion input gate verifies complete attribution

The selection, state, timestamp, reconciliation and ordering rules are **unchanged**:
- latest recorded run equals latest committed run;
- rowid order is cross-checked against `started_at`;
- confirmed-family states;
- confirmation timestamps.

Changes, in `src/pipeline/fusion_input_gate.py`:

**1. `_validate_manifest` (v2 only).**
- A staging row with `populate-manifest-v1` rejects as **`manifest_v1_incomplete`**.
- Any other unknown recipe rejects as `unknown_recipe`, unchanged.
- The digest must have the v2 prefix and 64 lowercase hex characters.
- The manifest must have exactly the v2 keys, and recipe, content recipe and eligible table must match.
- **Entry shapes:**
  - id: a non-empty string;
  - fingerprint: a string or null;
  - content hash: the exact `report-content-v1:sha256:<64 hex>` form.

  A missing or malformed id or hash causes **`corrupt_manifest`**.
- **Duplicates and conflicts:** an id listed twice, or in two categories, causes `corrupt_manifest`.
- **Ordering:** a category not in canonical order causes `corrupt_manifest`.
- **Category vs lifecycle** causes **`category_mismatch`** when:
  - a retained entry lacks a KEEP verdict;
  - a deleted entry lacks a DELETE verdict;
  - links do not correspond one to one with produced reports via `creates`. For example, a retained
    report relabelled produced, or a produced report left without its link.
- Counts vs the staging columns, and the canonical form, are checked as before.
- A manifest relabelled consistently (produced → retained, with its link removed) is well formed. It is
  rejected by the digest, because the digest binds `manifest_sha256`.

**2. `run_ledger.verify_committed` → v2 path.** It re-reads all of `events`. Any problem rejects as
**`digest_mismatch`**, with the problem named in the detail:
- a manifest report missing from `events` (the detail names its category);
- an `events` row not in the manifest ("unattributed");
- content or fingerprint differs;
- an unreadable row;
- a row with no usable id;
- a deleted row present again;
- a link missing;
- the recomputed digest differs from the staged one (stale or forged digest).

**3. `check_loaded` (new step 8).** It is called by `fuse_events` right after `load_reports`, in the
same transaction and before any fusion work. It requires:
- each loaded report to be in the verified manifest with an equal fingerprint and hash
  (**`unattributed_report`** / **`loaded_report_mismatch`**);
- no report to be loaded twice;
- without `--limit`, the loaded set to equal the whole attributed set.

A rejection exits **3** with the existing message, rolls back, and writes nothing. This is defence in
depth: the snapshot verified in step 2 is the snapshot loaded, and step 3 proves it for the actual
in-memory objects fusion will use.

**4. `record_consumption`.**
- For an attributed consumption it now **raises** on any unattributed loaded report, instead of
  counting it.
- `unattributed_report_count` is therefore always 0 for a v2 consumption, and equals the input count
  only for the bootstrap.
- It still writes `consumed_run_id`, `consumed_state` and `consumed_digest` (the staged v2 digest, which
  binds the verified manifest), in the same transaction as the output.

**Exit-code contract unchanged:**
- 3 — rejection;
- 0 — success;
- 2 — size refusal;
- a raised exception on persistence failure (rollback, no consumption row).

## 8. Legacy v1 and bootstrap compatibility

**v1 staging rows (already-existing ledgers):**
- They still verify with the v1 recipe for T2, reconciliation and durability. **[TEST]**
  `test_v1_runs_still_verify_with_the_v1_recipe`.
- They are **never consumable**. **[TEST]** `test_v1_manifest_cannot_be_consumed`, covering both apply
  and dry run, with no bootstrap and no consumption row.
- A v1 manifest relabelled as v2 (staging recipes, the manifest's own recipe and the digest prefix all
  changed) is rejected (`corrupt_manifest`, missing v2 keys). v1-shaped entries inside a v2 manifest are
  rejected too. **[TEST]**:
  - `test_v1_manifest_relabelled_as_v2_is_rejected`;
  - `test_v1_shaped_entries_inside_a_v2_manifest_are_rejected`.

**Transition, the narrowest fail-closed behaviour.**
- A database whose latest committed populate run is v1 blocks fusion until the next `populate_events`
  run stages v2. **[TEST]** `test_a_v2_run_after_a_v1_run_restores_fusion`.
- No ledger row is rewritten, upgraded or backfilled, and no database is migrated.
- In the scheduled pipeline, populate (step 2) always runs immediately before fusion (step 3). The block
  can therefore only affect a standalone `fuse_events.yml` dispatch made before the first post-merge
  populate run. **[NOT VERIFIED]** I did not check whether the production `db-latest` has any ledger
  rows, since production data is out of bounds. Stage 2 Core and Scope C are not deployed, so it most
  likely has none, in which case the first deployed populate run stages v2 directly.

**`legacy_unattributed` bootstrap — semantics unchanged, not broadened.**
- It is available only while no `populate_events` run, no staging row and no earlier attributed
  consumption exists.
- Once any run is recorded — v1, v2, failed or started — it is gone. A v1-only ledger gets
  `manifest_v1_incomplete`, never the bootstrap. **[TEST]**:
  - `test_legacy_bootstrap_cannot_bypass_v2_once_a_populate_run_exists`;
  - `test_v1_manifest_cannot_be_consumed`;
  - the unchanged Scope C `TestBootstrap` suite.

## 9. Files changed and why

| File | Change | Diff lines | sha256 before → after |
|---|---|---|---|
| `src/pipeline/run_ledger.py` | v2 recipes documented. Added `MANIFEST_RECIPE_V2`, `DIGEST_RECIPE_V2`, `ELIGIBLE_TABLE`, `MANIFEST_V2_KEYS`, `REPORT_KEEP/DELETE_VERDICTS`, `build_manifest_v2`, `read_back_v2`, `digest_of_v2`, `manifest_problems_v2`. `stage_output` and `verify_committed` dispatch on the recipe, and `verify_committed` now returns `(False, reason)` for unparsable or malformed staged manifests instead of raising. v1 functions untouched. | 238 | `62d9b132…` → `77daa348…` (597 lines) |
| `src/pipeline/fusion_input_gate.py` | Docstring step 8. `_validate_manifest` rewritten for v2 (v1 → `manifest_v1_incomplete`; `category_mismatch`). `AdmittedInput` gains `retained_ids`, `attributed`, `manifest_recipe`, and `describe()` shows the counts. New `check_loaded`. `record_consumption` refuses unattributed reports. | 151 | `d67bfc92…` → `62c511fa…` (436 lines) |
| `scripts/populate_events.py` | Explicit T1 `BEGIN` (§6). `build_manifest(...)` replaced by `build_manifest_v2(conn, reports, plan decisions, links)` inside T1. | 13 | `72e1a551…` → `35b2c13a…` (761 lines) |
| `scripts/fuse_events.py` | `check_loaded` call after `load_reports`, with the same exit-3 refusal. `persist()` and `load_reports()` untouched. | 12 | `5566a2d8…` → `b6cea7ba…` (525 lines) |
| `tests/scripts/test_td35_manifest_v2.py` | **New**: 43 focused tests | — | `2440c53d…` (610 lines) |
| `tests/scripts/test_event_retention.py` (**tracked**) | Fixture `insert_event` corrected from invalid enum values (`corporate_action`, `deterministic`) to valid ones (`corporate`, `deterministic_rule`), with an explanatory comment. No assertion changed. | 9 + / 2 − | `85b62541…` (= HEAD) → `5cacd3e5…` |
| `tests/scripts/test_td35_scope_c_fusion_gate.py` | 3 tests updated where v2 legitimately supersedes v1 (see below) | 16 | `dc832504…` → `ce74189b…` |
| `tests/scripts/test_td35_stage2_run_ledger.py` | 2 tests updated for the v2 recipe and entry shape (see below) | 11 | `2da91f13…` → `cec3638b…` |
| `docs/TECHNICAL_DEBT_REGISTER.md` | append-only entry | — | §15 |
| this report | new | — | — |

**Not edited:**
- `src/events/retention.py`;
- `src/events/content_hash.py`;
- `src/events/fingerprint.py`;
- `src/data_access/event_repository.py` (`327a3010…`);
- `src/data_access/pipeline_runs_schema.py` (`4a3db6d1…`);
- `src/data_access/pipeline_consumption_schema.py` (`a86895aa…`);
- `src/data_access/fusion_schema.py` (`06803f5b…`, its pre-existing uncommitted change preserved);
- every file under `.github/`.

**Changed test premises.** No assertion was weakened; each change follows from the v2 contract:
1. **`test_identical_inputs_give_identical_manifest_and_digest`** (Stage 2). It expected
   `("populate-manifest-v1", "populate-output-digest-v1")`. Populate now stages v2, so the expected
   recipes are v2. Determinism is still asserted.
2. **`test_manifest_is_sorted_canonical_json`** (Stage 2). It unpacked v1's `[id, hash]` pairs. v2
   entries are `[id, fingerprint, hash]`, so the test now asserts order for all three categories and the
   hash at index 2.
3. **`test_later_populate_run_replaces_the_consumed_attribution`** (Scope C). It asserted
   fused = produced. Under v2 the attributed and fused set is produced ∪ retained (a re-run keeps the
   earlier report as `keep_unresolved`), so the assertion is now fused = produced ∪ retained. This is
   stricter, not weaker.
4. **`test_limited_fusion_counts_reports_outside_the_manifest`**, renamed
   **`test_report_outside_the_manifest_is_now_rejected_not_counted`** (Scope C). Its premise — a report
   no run attributed is fused and counted (4, 1) — is exactly the gap this task closes. It now asserts
   rejection: exit 3, nothing loaded or written, and the detail names the unattributed report.
5. **`test_digest_altered_in_the_ledger_is_rejected`** (Scope C). It forged a well-formed **v1**-prefixed
   digest, which is now a malformed digest (`corrupt_manifest`) rather than a mismatch. It now forges a
   well-formed v2 digest and still expects `digest_mismatch`.
6. **`tests/scripts/test_event_retention.py` fixture** (tracked; not a TD-35 file).
   - **Symptom.** Four `TestPopulateEventsEndToEnd` tests failed in the first full-suite run: archived
     survives rebuild, `--limit`/`--since` windows, repeated runs stable.
   - **Cause.** Their seeded "retained" rows used `category='corporate_action'` and
     `extraction_tier='deterministic'`, which are not values of `EventCategory`
     (`src/events/taxonomy.py`, a single commit) or `ExtractionTier`
     (`src/domain/event_models.py`). `EventRepository.get` raises on them.
   - **Evidence the rows were never valid reports.** **[DEMO]** The committed-HEAD `fuse_events` dry
     run exits 1 with `ValueError: 'corporate_action' is not a valid EventCategory` on such a row (script
     `v2_invalid_category_fusion.py` in the session scratchpad).
   - **Why v2 now fails them.** v2 must hash every retained row and must not omit an unreadable one, so
     populate T1 now fails closed on them. That is the required behaviour.
   - **Change.** The tests are about retention *decisions*. They now seed valid rows, and their
     assertions are unchanged.
   - **The old fixture shape stays covered.** `test_retained_report_with_an_invalid_category_fails_t1`
     asserts the old shape is refused, with T1 rolled back.

## 10. Focused and full-suite test results

All commands were run from the repository root on the user's Windows PC, against disposable
temporary SQLite files only.

| # | Command | Result |
|---|---|---|
| 1 | `python -m unittest tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_stage2_run_ledger` (after implementation, before any test edits) | Ran 71 — **FAILED (failures=3, errors=2)**: exactly the five v1-premise tests in §9 items 1–5 |
| 2 | `python -m unittest tests.scripts.test_td35_manifest_v2 tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_stage2_run_ledger` (after updating those five; 41 new tests at that point) | **Ran 112 tests in 71.082s — OK**, exit 0 |
| 3 | Full suite, first run: `python -m unittest discover -s tests -t .` | **Ran 6315 tests in 951.798s — FAILED (failures=4, skipped=1)**, exit 1. The 4 failures were all in `tests.scripts.test_event_retention.TestPopulateEventsEndToEnd` (invalid-enum fixture, §9 item 6). No other failure. |
| 4 | `python -m unittest tests.scripts.test_event_retention tests.scripts.test_td35_manifest_v2` after the fixture correction | **Ran 94 tests in 65.887s — OK**, exit 0 |
| 5 | `python -m unittest tests.scripts.test_td35_manifest_v2` (final: 43 tests) | **Ran 43 tests in 49.842s — OK**, exit 0 |
| 6 | `python -m unittest tests.scripts.test_td35_manifest_v2 tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_stage2_run_ledger tests.scripts.test_event_retention` | **Ran 165 tests in 138.618s — OK**, exit 0 (43 + 36 + 35 + 51) |
| 7 | **Full suite, final:** `python -m unittest discover -s tests -t .` | **Ran 6317 tests in 980.066s — OK (skipped=1)**, exit 0 (wall time 16 min 31 s) |

The previous full run, at the end of Scope C, was 6,274 OK (skipped=1). The difference, +43, is exactly
the new suite. The single skip is the pre-existing one.

**Required test coverage.** Every case §6 of the task requires has a test. All are in
`tests/scripts/test_td35_manifest_v2.py` unless noted.

**Manifest construction:**

| Required case | Tests |
|---|---|
| new report classified as produced | `test_new_reports_are_produced_with_identity_fingerprint_hash_and_link` |
| retained report with identity and hash | `test_retained_report_is_included_with_identity_hash_and_keep_verdict_not_as_produced` |
| deleted report | `test_deleted_report_is_recorded_with_its_delete_verdict_and_is_absent` |
| deterministic ordering and digest with several retained reports | `test_multiple_retained_reports_are_ordered_and_digested_deterministically` |
| same logical state gives the same digest | `test_same_logical_state_gives_the_same_manifest_regardless_of_row_order` |
| changed retained content | `test_changed_retained_content_changes_the_verified_result`, `test_retained_fingerprint_change_is_detected` |
| missing or malformed identity or hash fails | `test_report_row_without_usable_identity_fails_t1_instead_of_being_omitted`, `test_unreadable_retained_report_fails_t1_instead_of_being_omitted`, `test_retained_report_with_an_invalid_category_fails_t1`, `test_present_report_without_a_retention_decision_fails_t1` |
| duplicate or conflicting entries | `test_builder_rejects_duplicate_and_conflicting_inputs`, `test_duplicate_and_conflicting_manifest_entries_are_rejected` (10 subcases) |
| also covered | `test_eligible_set_equals_the_whole_events_table` |

**Fusion gate:**

| Required case | Tests |
|---|---|
| valid v2 with produced and retained reports is accepted | `test_valid_v2_with_produced_and_retained_reports_is_accepted_and_fully_attributed` |
| missing retained report | `test_missing_retained_report_is_rejected` |
| extra manifest report | `test_extra_manifest_report_is_rejected` |
| changed retained content | `test_changed_retained_content_is_rejected`, `test_forged_retained_fingerprint_is_rejected` |
| eligible report absent from the manifest | `test_eligible_report_absent_from_the_manifest_is_rejected`, `test_eligible_row_without_identity_is_rejected`, `TestLoadedReportCheck` (5 tests) |
| v1 cannot pass as v2 | `test_v1_manifest_cannot_be_consumed`, `test_v1_manifest_relabelled_as_v2_is_rejected`, `test_v1_shaped_entries_inside_a_v2_manifest_are_rejected`, `test_a_v2_run_after_a_v1_run_restores_fusion` |
| stale or mismatched digest | `test_stale_or_mismatched_staging_digest_is_rejected` |
| rejected dry run persists nothing | `test_rejected_dry_run_persists_nothing`, plus the v1 dry-run case |
| rejected apply: exit 3, canonical tables unchanged | every rejection test (§11), plus the Scope C subprocess test |
| successful apply records the exact run and provenance | `test_successful_apply_records_the_exact_validated_run_and_manifest_digest` |
| bootstrap restricted | `test_legacy_bootstrap_cannot_bypass_v2_once_a_populate_run_exists`, plus the Scope C `TestBootstrap` suite (unchanged) |
| also covered | `test_manifest_entries_out_of_canonical_order_are_rejected` |

**Regression:**

| Required case | Tests |
|---|---|
| Stage 2 Core tests pass | Stage 2 Core suite (35 OK) |
| Scope C tests pass | Scope C suite (36 OK) |
| fusion output unchanged | `test_gated_fusion_with_retained_reports_equals_the_pre_gate_path_including_fusion_timeline`, Scope C twin test |
| `fusion_timeline` unchanged | the same twin tests |
| inclusion rule agrees with the fusion query | `test_inclusion_rule_matches_the_fusion_report_selection_query` |
| lifecycle | `TestLifecycleV2` (6 tests): single-T1 staging, retained-only run, T1–T2 insertion orphans the run, reconciliation, v1 verification, durability |

No test was made to pass by weakening an assertion or bypassing production validation. Every test
change is listed with its reason in §9.

## 11. Evidence: rejected gate cases leave canonical fusion tables unchanged

**What every gate rejection test asserts** (shared helper `GateFixture.assert_rejected`, reused by the
new suite):
- exit code **3**, with the message `REFUZ INTRARE FUZIUNE (<reason>)`;
- `load_reports`, `FusionEngine.process_batch` and `persist` **never called** (mocked and asserted);
- a byte-level hash of **every canonical and fusion table** identical before and after: rows sorted by
  `repr`, sha256 per table. The tables are `canonical_events`, `canonical_event_participants`,
  `canonical_event_reports`, `fusion_decisions`, `fusion_contradictions`, `fusion_timeline`,
  `fusion_review_cases`, `canonical_event_identity` and `pipeline_run_consumption`.

**Post-load rejections** (`TestLoadedReportCheck.assert_rejected_after_load`) assert:
- exit 3;
- `process_batch` and `persist` never called;
- identical table hashes;
- no consumption row.

**Dry-run rejection:** `test_rejected_dry_run_persists_nothing`, with the consumption table unchanged.

**[DEMO] Before / after.** The same scenarios were run against the pre-v2 copies of `run_ledger`, the
gate, `populate_events` and `fuse_events`. The script is in the session scratchpad
(`v2_old_detection.py`); disposable databases only.

| Scenario | pre-v2 code | v2 code |
|---|---|---|
| retained (archived-source) report's content tampered after populate | **exit 0**, canonical changed, consumption (2 loaded, 1 unattributed) | exit 3 `digest_mismatch` "retained report content differs"; tables unchanged (`test_changed_retained_content_is_rejected`) |
| retained report's fingerprint forged | **exit 0**, canonical changed, (2, 1) | exit 3 `digest_mismatch` "retained report fingerprint differs"; tables unchanged (`test_forged_retained_fingerprint_is_rejected`; ledger-level `test_retained_fingerprint_change_is_detected`) |
| report inserted into `events` after populate (no run produced it) | **exit 0**, canonical changed, (3, 2) | exit 3 `digest_mismatch` "eligible report not in the manifest (unattributed)" (`test_eligible_report_absent_from_the_manifest_is_rejected`) |

## 12. Evidence: valid fusion output and `fusion_timeline` semantics unchanged

**Twin-database comparison.**
- `test_gated_fusion_with_retained_reports_equals_the_pre_gate_path_including_fusion_timeline` (new)
  builds a database containing produced, retained and deleted categories, and copies it.
- One copy is fused through the gate (`fuse_events.main --apply`). The other is fused directly through
  the pre-gate path: `load_reports`, `FusionEngine.process_batch`, `persist`.
- All eight canonical and fusion tables are compared with time-of-run `*_at` columns masked. They are
  **identical**:
  - `fusion_timeline` is non-empty;
  - the retained report is in `canonical_event_reports`.
- The Scope C twin test (produced reports only) also still passes.

**Code untouched:**
- `persist()`, `load_reports()` and every `fusion_timeline` write path;
- the `fusion_timeline` schema (`src/data_access/fusion_schema.py` not edited).

The gate only adds checks before fusion and refuses; it never alters the input set or the output.
**[TEST]**

## 13. Performance and memory

**Environment.** The user's Windows 11 PC, Python 3.12, SQLite via the standard `sqlite3` module.
The harness lives in the session scratchpad (`v2bench/v2_bench.py`, `v2bench/v2_runner.py`).
- Synthetic disposable databases only.
- Each measured step runs in its own process.
- Old = the pre-v2 copies; new = the current code.

**Scenario** (N = 3,000 synthetic articles, 2 repeats, run with no other test load):
1. The first populate run produces 3,000 reports.
2. Half of the source articles are then removed from `articles` and reported as archived.
3. The **second** populate run, which is measured, produces 1,500 reports and retains 1,500
   (`keep_archived_source`).
4. Then the gate runs: `prepare_ledger` (dry run) + `admit`, plus `load_reports` and `check_loaded`.

| Measure | old (pre-v2), rep 0 / 1 | new (v2), rep 0 / 1 |
|---|---|---|
| second populate, total wall time | 4.75 s / 5.18 s | 6.59 s / 6.51 s |
| second populate, T1 | 2.13 s / 2.11 s | 2.99 s / 3.02 s |
| T2 result | confirmed / confirmed | confirmed / confirmed |
| gate `prepare_ledger` + `admit` | 0.49 s / 0.48 s | 1.03 s / 1.09 s |
| `check_loaded` (3,000 reports) | — | 0.34 s / 0.30 s |
| reports loaded by fusion / attributed by the verified manifest | 3,000 / **1,500** | 3,000 / **3,000** |
| peak working set, populate process | 41.5 MB / 41.5 MB | 45.8 MB / 45.8 MB |
| peak working set, gate process | 42.5 MB / 42.5 MB | 43.8 MB / 43.7 MB |

**Interpretation:**
- At this size, v2 adds about 1.4–1.8 s to the populate run (about 0.9 s in T1 and the rest in T2)
  and about 0.6 s plus 0.3 s to the gate.
- Memory grows by about 4 MB.
- The extra work is reading back and hashing the retained half in T1, T2 and the gate. It scales
  linearly with the size of the `events` table.
- The earlier Stage 2 Core benchmark measured 15,000 reports at 34.9–55.1 s total. v2 adds work
  proportional to the retained rows on top of that.

**Limitations:**
- Two repeats on one machine, with synthetic data whose report rows are uniform.
- No measurement at production size: production data was not accessed. **[NOT VERIFIED]** for the
  production row count.
- The journal size was not re-measured. v2 writes nothing extra in T1 beyond a larger `manifest_json`.
- Timings are wall-clock on a desktop and include process start-up (the totals).

## 14. Remaining risks, limitations and follow-up

1. **Integrity, not authenticity.** The digest detects any change made outside the protocol. It does not
   detect a writer who rewrites the report tables **and** recomputes and rewrites the staging row
   consistently. This is unchanged from v1 and needs a key or an external anchor, which is out of
   scope.
2. **Coverage of what fusion reads.** I inspected `src/fusion/*` and `persist()`. The report fields they
   read are covered by `report-content-v1` plus the fingerprint:
   - event type and category, subtype, title, description;
   - times, participants, instruments, sectors, geography, attributes, confidence;
   - evidence including `source_name`, which drives `source_category`;
   - fingerprint.

   **[NOT VERIFIED]** This was not proven exhaustively. If future fusion code reads another stored field
   (for example `version` or `supersedes_event_id`), a new content or manifest recipe version will be
   needed.
3. **Production assumptions** — **[NOT VERIFIED]**, since no production data was accessed. Before
   adoption, the owner should check the following **read-only, on a copy**:
   - every production `events` row is hydratable and hashable. Otherwise populate T1 fails closed and
     the pipeline's populate step fails. Note that Scope C's `record_consumption` already hashed every
     loaded report, so such a row would already break `fuse_events --apply`.

     The test-fixture finding in §9 item 6 shows such rows are easy to create by hand-written SQL. Rows
     written through `EventRepository.save` are always valid. The committed `fuse_events` crashes on an
     invalid row, so a production database that fuses successfully today most likely has none. That is
     an inference, not a check;
   - no step between populate and fusion, or before a standalone fusion dispatch, writes `events`.
     Within `pipeline.yml`, step 3 immediately follows step 2.
4. **Cost scales with the whole `events` table** in T1, T2, reconciliation and the gate, not only with
   the produced reports (§13).
5. **The retention plan is computed just before T1** (unchanged Stage 2 placement). A concurrent writer
   between the plan and T1 now makes T1 fail closed instead of producing an inconsistent manifest. That
   is safe, but it is a new failure mode.
6. **Scope B is still absent.** A lost update of `db-latest` can replace the ledger, including v2 staging
   and consumption rows. Durability remains inactive and revocable.
7. **`--limit` fusion.** The loaded subset is fully attributed, but `persist()`'s limited-run semantics
   are unchanged.

**Follow-up requirements, not started:**
- the read-only production checks in item 3, before any adoption;
- an owner decision on adoption and merge;
- Scope B, before any durability claim.

## 15. Final branch, HEAD and working tree

Checked at completion (2026-11-11) [FACT]:

| Check | Result |
|---|---|
| Branch | `fix-historical-retention` (unchanged) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` (unchanged; no commit) |
| Stashes | 0 |
| Uncommitted paths (`git status --porcelain`) | 100 → **103** |
| `.github/` | no changes (`git status --porcelain -- .github` is empty) |
| Push / reset / stash / discard / branch switch | none |

**New paths:**
- `docs/QUANONIC_TD35_STAGE2_MANIFEST_V2_IMPLEMENTATION_2026_11_11.md` (this report);
- `tests/scripts/test_td35_manifest_v2.py`.

**Modified tracked path:** `tests/scripts/test_event_retention.py`, a fixture correction (§9 item 6).

**Edited files already counted before this task:**
- `src/pipeline/run_ledger.py` and `src/pipeline/fusion_input_gate.py`, inside the already-untracked
  `src/pipeline/`;
- `scripts/populate_events.py` and `scripts/fuse_events.py`, already modified;
- `tests/scripts/test_td35_scope_c_fusion_gate.py` and `tests/scripts/test_td35_stage2_run_ledger.py`,
  already untracked;
- `docs/TECHNICAL_DEBT_REGISTER.md`, already modified.

**Pre-existing work preserved:**
- Every edit was layered on the files as found; pre-edit copies are in the session scratchpad
  `v2_before/`.
- `src/data_access/fusion_schema.py` (`06803f5b…`), `event_repository.py` (`327a3010…`),
  `pipeline_runs_schema.py` (`4a3db6d1…`), `pipeline_consumption_schema.py` (`a86895aa…`) and
  `src/events/retention.py` (`e3da1153…`) are unchanged.
- Earlier reports were not overwritten.

**Register `docs/TECHNICAL_DEBT_REGISTER.md`, append only:**
- before: 4,885 lines, sha256 `931a2b51992bb8c19905a9c6c66bd93728d9f0654cb1adb7058a8ed4005e3d31`;
- after: 4,983 lines, sha256 `8af233086c35af9b63bab25b7a361b8e15dc02db7a79ce1fea161e85578af385`;
- first 4,885 lines hash to `931a2b51…5e3d31` (the whole previous file);
- earlier checkpoints are unchanged: 4,825 lines → `4582dcf7…aab133`; 4,769 → `87c3121e…788696`;
  3,913 → `4bc4db51…533291`.

**Not performed:**
- deployment, merge or production adoption;
- migration or backfill;
- workflow runs;
- Stage 3/4, Scope B, V5 or broker work.
