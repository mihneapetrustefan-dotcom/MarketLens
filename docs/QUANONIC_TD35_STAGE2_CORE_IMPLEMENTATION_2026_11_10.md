# QUANONIC — TD-35 Stage 2 Core Implementation (Scope A) — 2026-11-10

Programme: Quanonic (technical identifiers, paths and modules remain MarketLens).
Task: implement Scope A of `docs/QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md`.
Branch `fix-historical-retention`, HEAD `f224abc5689ae8b99680c19d16064ca80726d767`. Nothing committed, pushed, merged or deployed.

Labels used: **[FACT]** observed in code or output in this task; **[TEST]** established by a test run recorded in §7 or §8; **[ASSUMPTION]** not proven here; **[RECOMMENDATION]** owner decision needed.

---

## 1. Executive summary and completion status

| Scope A item | Status |
|---|---|
| 1. Additive `pipeline_runs` / `pipeline_run_staging` schemas | **Done** [FACT][TEST] |
| 2. T0 / T1 / T2 for `populate_events` | **Done** [TEST] |
| 3. Opt-in deferred-commit mode in `EventRepository` | **Done**; default mode unchanged and pinned by tests [TEST] |
| 4. Atomic report persistence **and** retention deletion | **Done** — both in one T1 transaction with one commit [TEST] |
| 5. Deterministic manifest (`populate-manifest-v1`) and digest (`populate-output-digest-v1` over `report-content-v1`) | **Done** [TEST] |
| 6. Post-commit confirmation (T2) and crash reconciliation | **Done** [TEST] |
| 7. Next-run durability verification and revocation, labelled revocable | **Implemented but NOT active** — opt-in flag only; production marks nothing durable. **Stopped for an owner decision** (§6) |
| 8. Stale child-row reconciliation | **Done** on the opt-in path [TEST] |
| 9. Preservation of `article_event_links.created_at` | **Done** on the opt-in path [TEST] |
| 10. Focused tests, full suite, benchmarks at 1,500 / 15,000 | **Done** — 35 focused tests OK; full suite 6,238 OK (skipped=1); all three benchmark limits passed (§7, §8) |

Constraint A (commit-confirmed availability) is satisfied **for run-local confirmation**: outputs become visible only through one commit, `confirmed_at` is written only after that commit returned, and an interrupted run is reconciled without backdating. **Durability (D10) is not satisfied in production** and is not claimed: `populate_events` cannot itself establish that the file it opened is the freshly downloaded published `db-latest`, and establishing it requires a workflow change that is outside Scope A. The component is implemented behind `--assert-published-download`, which no workflow passes.

**Performance acceptance: passed at both sizes** [TEST, §8]. At 15,000 reports T1 took 13.0–28.9 s (limit 60 s). Total stage time was 34.9–55.1 s against 309.7–580.8 s for the old per-report-commit code. Peak journal on a re-run was 1.10× the size of the affected report tables (limit 2×). Peak memory rose from about 65–70 MB to about 93 MB at 15,000 reports.

---

## 2. Implemented T0 / T1 / T2 design

`scripts/populate_events.py --apply`, after the unchanged dry-run, projection and refusal checks:

1. **Ledger schema** — `initialize_pipeline_runs_schema(conn)`; `conn.commit()` (`scripts/populate_events.py:639–640`). Additive only.
2. **Reconciliation** — `run_ledger.reconcile_runs(conn, "populate_events")` settles any run of this stage left `started` (§5) (`:641`).
3. **T0** — `run_ledger.start_run(...)` inserts `state='started'` with `started_at`, `code_commit` (`GITHUB_SHA` or `''`), `input_digest` (`populate-input-v1`) and `attempt`, and **commits before any output is written** (`:644`; `src/pipeline/run_ledger.py:126–139`). It refuses to run if a transaction is open.
4. *(opt-in only)* `verify_prior_durability` when `--assert-published-download` is passed (`:647`; §6).
5. Retention planning — unchanged and read-only.
6. **T1** — one transaction (`:704–727`; the `try` opens at `:708`):
   - `delete_event_reports(conn, stale)` (no intermediate commit any more);
   - for each report: Stage 1 first-seen preservation, `repo.save(event, commit=False)`, `repo.link_article(..., commit=False)`;
   - `build_manifest(reports, stale, links)` from the **expected** outputs;
   - `stage_output(conn, run_id, manifest)` re-reads the transaction's own rows, requires an exact manifest match (else raises → rollback), and inserts the `pipeline_run_staging` row with the digest;
   - `conn.commit()` at `:721` — **the only commit of stage output**.
   - Any exception → `conn.rollback()`, connection closed, exit code 1; the run stays `started` until the next run's reconciliation marks it `failed`.
   - `confirmed_at` is never written in T1: the staging table has no such column, and `confirm_run`, `reconcile_runs` and `verify_prior_durability` refuse to run while a transaction is open (`run_ledger.py:79–93`).
7. **T2** — `run_ledger.confirm_run(conn, run_id)` (`:736`; `run_ledger.py:245–266`), a separate transaction after T1's commit returned. It opens its own explicit `BEGIN` (refusing if any transaction is open), re-reads the committed rows, recomputes the digest, checks the manifest, then sets `state='confirmed', confirmed_at=now` or `state='orphaned'` with a note, and commits. Any exception rolls T2 back and leaves the run `started` [TEST] `test_t2_failure_rolls_back_and_leaves_the_run_started`. Reconciliation and durability verification use the same pattern: one explicit transaction per settlement.

   *Why an explicit `BEGIN` [FACT, measured]:* the first implementation verified with autocommit reads. Profiling one 1,500-report run showed `confirm_run` taking 14.2 s while the identical read-back inside T1 took 1.6 s, because each of ~12,000 SELECTs took and released its own file lock. Reading inside one transaction cut T2 to 1.57 s and the whole run from 20.8 s to 8.1 s (cProfile, same fixture). It also gives verification one consistent snapshot. The §8 benchmark was restarted after this change; the pre-fix ledger is kept as `stage2_before/run_ledger_pre_t2_fix.py` in the session scratchpad.

Old behaviour replaced: the pre-Stage-2 script committed the retention deletion separately (old `:668–669`) and then committed once per `save` and once per `link_article` (old `:679–680`, via the repository's per-call commits), so any failure mid-way left a partially applied run.

---

## 3. Schema and repository changes

### 3.1 `src/data_access/pipeline_runs_schema.py` (new)

`SCHEMA_VERSION = "td35-stage2-v1"`. `initialize_pipeline_runs_schema(conn)` is idempotent (`CREATE … IF NOT EXISTS`), additive, and does not commit. No existing table is altered.

`pipeline_runs`:

| Column | Notes |
|---|---|
| `run_id` TEXT PK | `run-` + 24 hex of SHA-256(`stage|started_at|code_commit|attempt|uuid4`) |
| `stage`, `state`, `started_at` | NOT NULL |
| `confirmed_at`, `durable_at`, `durable_verified_by_run` | nullable |
| `code_commit` TEXT DEFAULT `''`, `input_digest`, `attempt` INTEGER DEFAULT 1, `note` TEXT DEFAULT `''` | |

CHECK constraints (enforced by SQLite; [TEST] `TestBoundaries.test_schema_check_forbids_inconsistent_states`):
- `state` ∈ `started, confirmed, reconciled_confirmed, durable, durability_revoked, failed, orphaned, superseded_unconfirmed`;
- `confirmed`, `reconciled_confirmed`, `durable`, `durability_revoked` ⇒ `confirmed_at IS NOT NULL`;
- `started`, `failed`, `superseded_unconfirmed` ⇒ `confirmed_at IS NULL`;
- `durable` ⇒ `durable_at` and `durable_verified_by_run` NOT NULL.

`pipeline_run_staging` (written only inside T1): `run_id` PK → `pipeline_runs`, `manifest_recipe`, `digest_recipe`, `output_digest`, `manifest_json`, `expected_report_count`, `deleted_count`, `link_count`.

Indexes: `idx_pipeline_runs_stage (stage, started_at)`, `idx_pipeline_runs_state (state)`.

No `consumed_run_id` / `consumed_state` columns (Scope C) [TEST].

### 3.2 `src/data_access/event_repository.py` (modified; clean at HEAD before this task)

`git diff --stat`: 41 insertions, 4 deletions.

- `_CHILD_TABLES = ("event_participants", "event_evidence", "event_instruments", "event_sectors")` (`:154`).
- `save(self, event, *, commit: bool = True)` (`:156`). When `commit=False`, after the `events` upsert it deletes every child row of that `event_id` (`:199–201`) before re-inserting the current children, then returns **without committing**. Default path: statements and the final commit unchanged (`:219`).
- `link_article(self, link, *, commit: bool = True)` (`:222`). When `commit=False`: `INSERT … ON CONFLICT (article_id, event_id, relation) DO NOTHING` (`:235–238`), so the first `created_at` survives; no commit. Default path: the original `INSERT OR REPLACE` + commit.

The default (`commit=True`) behaviour is deliberately unchanged, including its known defects (stale children kept; `created_at` replaced), because other callers depend on it. Both are pinned by tests (`test_default_save_behaviour_is_unchanged`, `TestLinkFirstSeen.test_default_mode_behaviour_is_unchanged`).

---

## 4. Manifest and digest recipes

Defined in `src/pipeline/run_ledger.py:18–43`. Canonical JSON throughout: `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)`, UTF-8.

**`populate-manifest-v1`** — built from the stage's **expected** outputs in memory:
```
{"recipe": "populate-manifest-v1",
 "content_recipe": "report-content-v1",
 "produced": sorted [[report_id, report-content-v1 hash]],
 "deleted":  sorted unique [report_id],
 "links":    sorted unique [[article_id, report_id, relation]]}
```

**`populate-output-digest-v1`** — `"populate-output-digest-v1:sha256:" + SHA-256(canonical JSON of)`:
```
{"recipe": "populate-output-digest-v1",
 "manifest_recipe": "populate-manifest-v1",
 "produced": sorted [[report_id, report-content-v1 hash re-read via EventRepository.get, or null]],
 "deleted":  sorted [[report_id, present in any of the six report tables]],
 "links":    sorted [[article_id, report_id, relation, link row exists]]}
```
It is always computed from **rows read back from the database**: inside T1 (the staged digest) and again in T2, reconciliation and durability verification (from committed rows). Verification requires both an empty `manifest_problems` list and an equal digest.

**`populate-input-v1`** — SHA-256 of canonical JSON of the sorted `[article_id, title, summary, source_name, published_at, collected_at]` tuples the stage read. Recorded for provenance; not used for verification.

Scope of "output": the manifest names what this run produced and deleted. Rows retention deliberately kept (for example reports of archived sources) belong to earlier runs and are not in this run's manifest.

Determinism: two independent fixtures with identical inputs give byte-identical `manifest_json` and `output_digest` [TEST] `TestManifestDigest`.

---

## 5. Failure and reconciliation behaviour

| Situation | Result | Evidence |
|---|---|---|
| Exception anywhere in T1 (after retention deletion; at first save; after save k; between save and link; before staging; after staging, before commit) | Rollback; all six report tables byte-identical to before; run stays `started`, `confirmed_at` NULL, no staging row; next reconciliation → `failed` | [TEST] `TestT1Atomicity` (6 injection points) |
| T1 committed, process dies before T2 | Reconciliation verifies → `reconciled_confirmed` with `confirmed_at` = reconciliation time (never backdated) | [TEST] `test_interruption_between_t1_and_t2_is_reconciled_without_backdating` |
| Committed output changed before T2 | `orphaned`, note `T2: …` | [TEST] `test_tampered_output_is_orphaned_at_t2` |
| Committed output changed before reconciliation | `orphaned` | [TEST] `test_tampered_output_is_orphaned_at_reconciliation` |
| Unconfirmed run overtaken by a later committed T1 | `superseded_unconfirmed` (its outputs were legitimately replaced and can no longer be verified) | [TEST] `test_a_later_t1_supersedes_an_older_unconfirmed_run` |
| Retry after failure | New `run_id`; `attempt` 1 → 2 | [TEST] `test_retry_gets_a_new_run_identity` |
| T1 writes do not match the manifest | `stage_output` raises → rollback | by construction (`run_ledger.py:208–211`) |

Each reconciliation settlement is its own small transaction; the state transition is guarded by `WHERE state = 'started'`.

**Old code detection.** The same injections were run against the pre-Stage-2 `populate_events.py` (saved copy, sha256 `6ab33179ab653a7f…`) with a scratch harness (`old_code_detection.py` in the session scratchpad):

| Injection | Old code: partial state left? |
|---|---|
| Retention deletion committed, then failure at first save | **Yes** |
| After save 1 | **Yes** |
| After save 2 | **Yes** |
| Between save and link | **Yes** |
| Exception raised inside the deletion call, before its commit | No (the old code had not yet committed) |

So the new tests detect the old partial-commit behaviour at four of the five points; the fifth was already safe in the old code.

---

## 6. Durability verification behaviour and limitations

Implemented: `run_ledger.verify_prior_durability(conn, stage, verifying_run_id)` (`run_ledger.py:315–371`), called from `populate_events` **only** with `--assert-published-download`. It checks the latest run of the stage that staged output (older runs were legitimately replaced):

| Prior state | Verifies? | New state |
|---|---|---|
| `confirmed` / `reconciled_confirmed` | yes | `durable` (`durable_at` = now, `durable_verified_by_run` = verifier) |
| `confirmed` / `reconciled_confirmed` | no | `orphaned` |
| `durable` | yes | unchanged (re-verified) |
| `durable` | no | `durability_revoked` |

[TEST] `TestDurability`: nothing becomes durable without the flag; with it, the prior run becomes durable with `durable_at` later than `confirmed_at`; revocation and orphaning are recorded.

**Limitations (stated, not hidden):**
1. **Not active in production.** `populate_events` cannot know whether the file it opened is the freshly downloaded published asset with no intervening write. In `.github/workflows/pipeline.yml` the report tables are untouched between the download (`:118–136`) and step 2 (`:150–153`), but that is a property of today's workflow, not something the stage can verify. Establishing it requires a workflow change (Scope B territory), so the component is stopped here for an owner decision.
2. **Revocable, not monotonic.** The `db-latest` release asset is replaced with delete-then-upload `--clobber`, `if: always()`. 18 writer workflows share the concurrency group `marketlens-data-write`, `daily.yml` uses `marketlens-daily-pipeline`, and `migrate_db_to_release.yml` has none. A cross-group lost update can remove a run's rows **including its own `pipeline_runs` record**; a database cannot record the disappearance of its own missing rows. `durability_revoked` is therefore recorded only when the row survives and its outputs no longer verify. Durable status is labelled REVOCABLE in the code and the run output.
3. Run-local confirmation (`confirmed`, `reconciled_confirmed`) is usable only within the same job (D10). Nothing here backdates.

---

## 7. Test commands and exact results

All commands from the repository root, Python 3.12.10, SQLite 3.49.1, `PYTHONIOENCODING=utf-8 PYTHONPATH=src`.

| Command | Result |
|---|---|
| `python -m unittest tests.scripts.test_td35_stage2_run_ledger` (final code) | **Ran 35 tests in 33.378s — OK** |
| Existing related modules after the T0/T1/T2 wiring: `tests.scripts.test_populate_events`, `test_archive_aware_scanning`, `test_fuse_events`, `test_event_retention`, `tests.events.test_collection_timestamp_td36`, `test_td35_stage1_timestamp_preservation`, `test_event_repository`, `test_extractor` | **Ran 250 tests in 133.387s — OK** (before the T2 transaction change; all of them are included again in the runs below) |
| `python -m unittest discover -s tests/events -t .` | **Ran 193 tests in 15.962s — OK** |
| `python -m unittest discover -s tests/scripts -t .` | **Ran 342 tests in 221.761s — OK** |
| `python -m unittest discover -s tests/fusion -t .` | **Ran 47 tests in 0.026s — OK** |
| `python -m unittest discover -s tests/data_access -t .` | **Ran 141 tests in 2.892s — OK** |
| `python -m unittest discover -s tests/news -t .` | **Ran 107 tests in 0.075s — OK** (the `ERROR:marketlens.news…` lines in its output are expected log messages of simulated provider outages, not test errors) |
| `python -m unittest discover -s tests/adaptive -t .` | **Ran 1124 tests in 71.910s — OK** |
| **Full suite** `python -m unittest discover -s tests -t .` | **Ran 6238 tests in 1276.400s — OK (skipped=1)**, exit 0 |

The previous full run (before Stage 2) was 6,203 OK (skipped=1). The difference, +35, is exactly the new focused suite. No existing test was changed or removed.

Old-code detection (§5) was run with the scratchpad harness `old_code_detection.py` (sha256 `76854d32d1de7a38…`).

Focused suite `tests/scripts/test_td35_stage2_run_ledger.py` (35 tests): T1 atomicity (7), transaction boundaries (5), reconciliation (5), manifest/digest (2), child reconciliation (3), link first-seen (2), end-to-end persistence (4), durability (4), scope boundaries (3).

The boundary test wraps `sqlite3.connect` with a counting `Connection` subclass and asserts that exactly two commits follow T0: T1 (staging row present, 3 events, run still `started` with `confirmed_at` NULL) and T2 (run `confirmed`, `confirmed_at` set), and that T0 itself carried no output.

---

## 8. Performance benchmark results

Harness (session scratchpad, not in the repository): `bench/bench.py` (sha256 `cf8c1eaf6017903a…`) drives `bench/runner.py` (sha256 `214fdb3447e780fc…`). Each measured run is a separate Python process on its own fresh copy of a disposable synthetic fixture, so memory and caches do not carry over.

**Environment [FACT]:** Intel Core i5-8265U @ 1.60 GHz (4 cores / 8 threads), 7.8 GB RAM, WDC PC SN520 NVMe SSD, Windows 11 Home 10.0.26200, Python 3.12.10, SQLite 3.49.1, default rollback journal (no WAL), default synchronous setting.

**Fixtures:** N acquisition articles, each with one company entity (400 distinct entities), every one producing one report.
- *initial*: an empty report store; populate writes N reports.
- *rerun*: a store already populated by the old code, then 5% of articles retitled (changed content), 2% removed (retention deletes their reports) and 2% added; populate rewrites the whole set.

**Approaches:**
- *old*: the pre-Stage-2 `populate_events.py` (sha256 `6ab33179ab653a7f…`), committing the deletion, then each save and each link separately. It runs against the current repository's default `commit=True` path, which is statement-for-statement the pre-Stage-2 behaviour.
- *new*: the current `populate_events.py` (T0 / T1 / T2).

**Measurements:**
- *total*: wall time of `main()`.
- *write phase*: first write call to the return of the last write call (harness-instrumented). For the old code this is the window in which a partial run is visible to readers.
- *T1*: printed by the new script; from the start of the T1 block to the return of its single commit, including the first-seen reads and the in-transaction read-back.
- *peak journal*: largest size of `<db>-journal`, polled every 2 ms.
- *peak memory*: `PeakWorkingSetSize` from `GetProcessMemoryInfo` (psapi; psutil is not installed).
- *affected table size*: the six report tables copied into a fresh file and vacuumed (the SQLite build has no `dbstat`). This is a lower bound on their in-database size, so ratios against it are conservative.

Repeats: 3 at 1,500 reports, 2 at 15,000. Every run exited 0; every new run ended `T2: … -> confirmed`.

### 8.1 Results (min / median / max)

| N | Scenario | Approach | Total s | Write phase s | T1 s | Peak journal | Peak memory |
|---|---|---|---|---|---|---|---|
| 1,500 | initial | old | 71.63 / 81.99 / 89.27 | 69.16 / 79.19 / 86.31 | — | 86,696 B | 32.2 MB |
| 1,500 | initial | new | 5.66 / 6.48 / 7.21 | 0.78 / 0.79 / 0.96 | 2.26 / 2.27 / 2.62 | 71,184 B | 35.3 MB |
| 1,500 | rerun | old | 86.34 / 100.91 / 101.99 | 84.58 / 97.64 / 99.10 | — | 825,416 B | 33.0 MB |
| 1,500 | rerun | new | 7.07 / 8.77 / 9.19 | 2.39 / 2.40 / 2.85 | 3.80 / 4.45 / 4.65 | 2,451,256 B | 36.0 MB |
| 15,000 | initial | old | 309.72 / 445.28 / 580.83 | 296.77 / 423.77 / 550.78 | — | 111,320 B | 64.5 MB |
| 15,000 | initial | new | 34.91 / 38.49 / 42.07 | 4.89 / 5.29 / 5.70 | 13.02 / 13.98 / 14.95 | 71,184 B | 93.0 MB |
| 15,000 | rerun | old | 339.09 / 382.59 / 426.09 | 329.80 / 369.53 / 409.26 | — | 7,714,552 B | 69.7 MB |
| 15,000 | rerun | new | 47.61 / 51.34 / 55.07 | 18.40 / 19.23 / 20.05 | 28.85 / 28.88 / 28.90 | 23,803,456 B | 93.0 MB |

Affected report-table size before the re-run: 2,224,128 B at 1,500 reports and 21,680,128 B at 15,000.

### 8.2 Acceptance

| Criterion | Limit | Measured worst case | Result |
|---|---|---|---|
| T1 duration at 15,000 reports | ≤ 60 s | 28.90 s | **Pass** |
| Total stage time vs old | no worse | new max 55.07 s vs old min 309.72 s (15,000); 9.19 s vs 71.63 s (1,500) | **Pass** |
| Peak journal vs affected tables | ≤ 2× | 23,803,456 / 21,680,128 = **1.098×** (15,000 rerun); 1.102× (1,500 rerun) | **Pass** |

### 8.3 Observations

- [FACT] The old code's cost is dominated by about 2N durable commits; its timings also varied widely between repeats (309.7 to 580.8 s at 15,000), consistent with fsync latency variance. The new code makes one output commit plus the small T0 and T2 commits.
- [FACT] The single-transaction re-run journal holds the original copy of every page T1 rewrites, so it scales with the affected tables (about 1.1×). The old code's journal never held more than one call's pages.
- [FACT] Peak memory at 15,000 reports rose by about 28 MB (from 64.5–69.7 MB to 93.0 MB), from holding the manifest and read-back structures and the larger page cache of one long transaction. That is acceptable at this scale but grows linearly with N.
- [FACT] After the 15,000 re-run the report tables were 21,729,280 B (new) against 21,733,376 B (old), 4 KB smaller. This is consistent with the opt-in path deleting stale child rows; the cause was not separately investigated.
- [FACT] The first benchmark attempt exposed a T2 slowdown (autocommit read-back, §2 item 7). It was fixed, and the benchmark was rerun in full; only the post-fix runs are reported.

---

## 9. Changed files and rationale

| File | Status | sha256 (after) | Rationale |
|---|---|---|---|
| `src/data_access/pipeline_runs_schema.py` | new, 84 lines | `4a3db6d1d8cd57ad…` | Additive ledger schema |
| `src/pipeline/__init__.py` | new, empty | `e3b0c44298fc1c14…` | Package marker |
| `src/pipeline/run_ledger.py` | new, 371 lines | `5ab3d59228e9694e…` | T0/T2, manifest, digest, reconciliation, opt-in durability |
| `src/data_access/event_repository.py` | modified (was clean at HEAD), +41/−4 | `327a301083cdb9a4…` (before `a826393441aa7c62…`) | Opt-in `commit=False`; child reconciliation; link first-seen |
| `scripts/populate_events.py` | modified on top of earlier uncommitted T5/TD-36/Stage 1 changes; 83 changed lines vs the pre-Stage-2 copy | `72e1a5514a3ba6a3…` (before `6ab33179ab653a7f…`) | T0/T1/T2 wiring; `--assert-published-download` |
| `tests/scripts/test_td35_stage2_run_ledger.py` | new, 588 lines | `ffc496fdb2275f66…` | Focused tests |
| `docs/QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md` | new | — | This report |
| `docs/TECHNICAL_DEBT_REGISTER.md` | append only | §12 | Register entry |

Benchmark and detection harnesses were kept in the session scratchpad, not the repository: `bench/bench.py`, `bench/runner.py`, `old_code_detection.py`.

---

## 10. Explicit out-of-scope confirmation

- **Scope B — not implemented.** No content-addressed assets, no git-ref ledger branch, no `db-latest` reader or writer change, no workflow concurrency or upload change. `git status --porcelain -- .github` is empty [FACT]; no workflow references `assert-published-download`, `db-publication-ledger` or a content-addressed asset name [TEST].
- **Scope C — not implemented.** `scripts/fuse_events.py` unchanged by this task (sha256 `975376273f46f3d8…`, same as before Stage 2); no `consumed_run_id` / `consumed_state`; no fusion gate; no `legacy_unattributed` [TEST].
- **Stage 3 and Stage 4 — not started.** `fusion_timeline` untouched; no V5; no production adoption.
- No TD-37, TD-38 or TD-39 created.
- No broker, paper-trading or live-trading change. No rebranding.

---

## 11. Database access and modification statement

- Only disposable SQLite files in temporary directories and in-memory databases were opened, by the tests and the benchmark harness. They were deleted afterwards.
- No production database, `db-latest` asset, T6B, T7, V4, run #19, historical snapshot, recovery database, protected D20 data or its ledger was opened, read or modified.
- No workflow or pipeline was run; no network, broker or market-data access.
- **Activation note [FACT]:** because `populate_events --apply` now creates the two ledger tables, merging this change would add them to the production database on the next pipeline run. Nothing is merged; the behaviour is inactive.

---

## 12. Branch, HEAD and uncommitted preservation evidence

Checked at completion (2026-11-11) [FACT]:

| Check | Result |
|---|---|
| Branch | `fix-historical-retention` (unchanged) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` (unchanged; no commit made) |
| Stashes | 0 |
| Uncommitted paths (`git status --porcelain`) | 92 before Stage 2 → **97** after. The +5 are `src/data_access/event_repository.py` (newly modified), `src/data_access/pipeline_runs_schema.py`, `src/pipeline/`, `tests/scripts/test_td35_stage2_run_ledger.py` and this report. `scripts/populate_events.py` and the register were already modified. |
| Pre-existing work in `scripts/populate_events.py` | Preserved: Stage 2 edits were layered on the saved pre-edit copy (sha256 `6ab33179…`), which contains the earlier T5 / TD-36 / Stage 1 changes |
| Tracked test files modified | none (`git status --porcelain -- tests` shows only the new untracked file) |
| `.github/` | no changes |
| `scripts/fuse_events.py` | sha256 `975376273f46f3d81b088570eba6527584b87b2296db185033672dd92f0f6ca3`, unchanged |
| Push / reset / stash / discard | none performed |

Register `docs/TECHNICAL_DEBT_REGISTER.md`, append only:
- before: 4,769 lines, sha256 `87c3121efb1ffa97282ef894bf7cf9b79fb32fbb240948f33e6a13f786788696`;
- after: 4,825 lines, sha256 `4582dcf710bcae98a01cb77d6840051a392144ae070541de481b962311aab133`;
- first 4,769 lines of the new file hash to `87c3121e…788696`, identical to the whole previous file;
- first 3,913 lines hash to `4bc4db512cef19192bae0c6636f33dd608c3c059390d346f52ff1949c3533291`, unchanged.

Disposable benchmark fixture folders (`%TEMP%\td35bench_*`) were deleted after the results were extracted.

---

## 13. Outstanding issues and recommendations

1. **[RECOMMENDATION] Durability activation (owner decision).** Choose how a run establishes "this is the freshly downloaded published asset": for example a workflow step that records the downloaded asset's sha256 and passes it to `populate_events`, which re-hashes before opening. This changes a workflow and so belongs with Scope B, or a separately authorized step. Until then nothing is durable, which is the correct conservative state.
2. **[RECOMMENDATION] Scope B before relying on durability.** Even when activated, durability stays revocable until publication protection (content-addressed assets plus compare-and-swap) removes the cross-group lost-update risk.
3. **[FACT] Default repository defects remain** for other callers (stale children kept, link `created_at` replaced). Fixing them for all callers is a separate change.
4. **[FACT] Single long write transaction.** T1 holds the write lock for its whole duration (§8). In the current single-process pipeline this is harmless; a concurrent reader in another process could be blocked once SQLite takes the exclusive lock at commit or on cache spill.
5. **[FACT] Exit code on T1 failure** is now 1 with a printed error instead of an uncaught exception. Step 2 of `pipeline.yml` is `continue-on-error`, so the job behaviour is unchanged.
6. **[ASSUMPTION]** The synthetic benchmark fixtures (single-participant acquisition reports, 400 entities) approximate production report shape; production reports with more children would enlarge the journal proportionally.
7. Scope C (`fuse_events` fail-closed gating on confirmed runs) remains the next functional step once the owner authorizes it.
