# QUANONIC — TD-35 Stage 2 transaction and availability design review — 2026-11-10

**Status: analysis and design only. Nothing is implemented.** No application code, schema,
database, workflow or production state was modified.

**Labels:**
- **[fact]**: established from code, with file:line.
- **[demo]**: observed on a disposable in-memory SQLite database during this review.
- **[assumption]**: not proven.
- **[rec]**: a proposal requiring owner approval.

---

## 1. Executive summary

- **What `populate_events` does today [fact].** It computes all of its output **in memory
  first**, then writes in **many small transactions**:
  - one for retention deletions;
  - then **two per report**: `EventRepository.save` commits the report and its child rows, and
    `link_article` commits the article link separately.

  The consequences: a failure halfway leaves the database holding a **mix of this run's and the
  previous run's** reports. A single report can even be split (row saved, link not). The workflow
  then **publishes that state anyway** (`if: always()` upload).
- **Two pre-existing defects in the same write path [fact, demo].**
  - `save` never removes stale child rows. A participant the extraction no longer reports
    survives forever.
  - `link_article` overwrites the link's `created_at` on every run, a first-seen erasure that
    Stage 1 did not cover.
- **The durability model is weaker than D10 assumes [fact].** `daily.yml` and `pipeline.yml`
  write the same `db-latest` asset under **different** concurrency groups, a documented and
  accepted risk. A run that was confirmed and later verified durable can still be **erased** by a
  concurrent upload of an older copy.
- **[rec] Option A.** Make `populate_events` produce **one stage-level output transaction** (T1)
  covering the retention deletions, every report, every link, and a run-staging row. Do it through
  an **opt-in deferred-commit mode** of `EventRepository`, leaving the default behaviour unchanged.
  This mirrors what `fuse_events` already does (a single commit at `fuse_events.py:354`).
  - T0 (run start) and T2 (post-commit confirmation) are separate transactions.
  - Option B (per-report confirmation) is rejected. It needs a manifest, run attribution per unit
    and a schema now; it still leaves mixed-run state visible to the next stage; and it buys a
    resumability this stage does not need.
- **[rec]** D10 needs one more owner decision: how "durable" survives the accepted cross-group
  lost-update risk (§9).

## 2. Confirmed current transaction behaviour

**Connection and isolation [fact].**
- `sqlite3.connect(args.db)` (`scripts/populate_events.py:525`) uses Python's default
  `isolation_level=""`: an implicit `BEGIN` before the first DML, and the transaction ends at
  `commit()` / `close()`.
- No `PRAGMA journal_mode` is set in this path, so SQLite's default rollback journal applies. WAL
  is set only in `scripts/run_capture.py:118`, which is unrelated.
- `EventRepository.__init__` sets `row_factory` only (`src/data_access/event_repository.py:28–30`).

**Every write in the stage, in order [fact]:**

| # | Lines | Writes | Commit / caller |
|---|---|---|---|
| 1 | `populate_events.py:526–528` | `initialize_news_schema`, `initialize_event_schema` (DDL, `IF NOT EXISTS`) | `conn.commit()` :528 |
| 2 | `:531–591` (load and extract) | **no writes**: reads only; `reports` built **in memory** | — |
| 3 | `:614–622` | refuse (size) / dry-run exit | `conn.close()`, no write |
| 4 | `:640–651` | `plan_event_report_retention(...)`, read-only planning | — |
| 5 | `:667–669` | `delete_event_reports(conn, stale)` → `DELETE` from `events`, `event_participants`, `event_evidence`, …, and `article_event_links` (`src/events/retention.py:527–539`); **the helper does not commit** | `conn.commit()` :669, one transaction for all deletions |
| 6 | `:677–679` per report | `repo.get` (read); `repo.save(event)` → `INSERT OR REPLACE events`, `INSERT OR REPLACE event_participants`/`event_evidence`, `INSERT OR IGNORE event_instruments`/`event_sectors` | **`self._conn.commit()` inside `save`** (`event_repository.py:202`) |
| 7 | `:680–684` per report | `repo.link_article(...)` → `INSERT OR REPLACE article_event_links` with `created_at = now` | **`self._conn.commit()` inside `link_article`** (`event_repository.py:204–210`) |
| 8 | `:690` | `conn.close()` | — |

For N reports that is **1 + 1 + 2N commits**. The V4 corpus has 1,511 reports, so about 3,000.

**Run attribution [fact].**
- No written row carries a run id.
- The caller does know the complete **expected** output set before writing anything: `reports`
  (created `:558`, filled by the loop from `:563`), `current_ids` (`:624`), and `stale` (`:651`).
- After the fact, the database cannot tell which rows a given run wrote. `INSERT OR REPLACE`
  rewrites rows with identical ids each run.

**Downstream consumption [fact].**
- `fuse_events` reads every `events` row (`load_reports`, `fuse_events.py:135–142`) and runs as
  the next workflow step regardless of the outcome of `populate_events`, because each step is
  `continue-on-error: true` (`pipeline.yml:147–158`).
- It therefore consumes whatever `populate_events` committed, including partial results.

**Publication [fact].**
- The step "Upload updated database to release" runs `if: always()` **after all 16 stages**
  (`pipeline.yml:310–334`), with `gh release upload db-latest … --clobber` and three attempts.
- **Any committed partial state is published.**
- `daily.yml` writes the same asset under group `marketlens-daily-pipeline`
  (`daily.yml:29–50`). `pipeline.yml` and ~15 other workflows use `marketlens-data-write`
  (`pipeline.yml:74–78`). The overlap is documented as an accepted risk: "the last to finish
  overwrites the other's result".

**Contrast [fact].** `fuse_events` writes the whole persist phase in **one** transaction. Its only
commit is `fuse_events.py:354`. `retention.delete_canonical_events` and
`identity.register_identity` do not commit.

## 3. Failure and partial-run scenarios (current code)

| Scenario | Result today [fact unless marked] |
|---|---|
| Exception during extraction (`:531–591`) | nothing written; previous state intact |
| Crash after the retention commit (:669), before any save | stale reports deleted, **no** replacements written. Retained reports are from the previous run. Published |
| Crash after k of N saves | k reports from this run plus N−k **from the previous run**. Undetectable afterwards: no run id |
| Crash between `save` and `link_article` of one report | the report row exists **without** its `article_event_links` row. The link created by the previous run survives only because the previous run wrote it; for a **new** report there is no link at all |
| Retry (re-run) | idempotent for current state: deterministic ids plus `INSERT OR REPLACE`. Stage 1 preserves first-seen for unchanged content. A retry heals a partial run, but nothing records that the earlier run was partial |
| Next stage (`fuse_events`) after a partial run | fuses a mixed-run report set; its own output is consistent with that mixed input |
| Job ends (success or failure) | DB uploaded `if: always()`; partial state becomes the published `db-latest` |
| Runner lost / upload fails 3× | no upload; the whole run is lost; `db-latest` keeps the previous file |
| Concurrent `daily.yml` and `pipeline.yml` | the last upload wins; the other job's entire output disappears from `db-latest` |

**Additional defects in this path:**
- **[fact] Stale child rows.** `save` upserts children and never deletes ones no longer produced
  (`event_repository.py:186–201`).
  - **[demo]** Saving report `evt-fixed` with participants {nvidia, company-y}, then re-saving it
    with {nvidia}, leaves {company-y, nvidia} stored.
  - `report_content_hash(stored) != report_content_hash(fresh)`, and it stays unequal on the
    next run.
  - Consequences: the current state is wrong, and under Stage 1 such a report is "changed"
    forever, so its first-seen is never preserved. That is fail-safe, but the current state is
    still wrong.
- **[fact] The link first-seen is erased every run.** `link_article` writes
  `created_at = link.created_at or datetime.now(UTC)` with `INSERT OR REPLACE`
  (`event_repository.py:206–209`). `populate_events` never sets `link.created_at`
  (`:680–684`). Stage 1 did not cover this table.

## 4. Option A — one stage-level output transaction

**Shape.** T0 is committed first, separately. T1 is **one** transaction containing:
- the retention deletions;
- every report save, with its children;
- every article link;
- one run-staging row (expected ids plus output digest, Stage 2's table).

T1 ends in a single `commit()`. T2 is a separate confirmation afterwards.

| Concern | Assessment |
|---|---|
| Size and duration | ~1,511 reports × (1 event + ~1–3 participants + 1 evidence + 1 link) ≈ 6–9 k rows, plus deletions. Extraction is already done before T1, so T1 is pure DML: seconds. [assumption: no measurement on the runner; to verify in the implementation task] |
| Locking and concurrency | single process on a private runner copy of the file; the next workflow step starts only after this one exits. The write lock is held by the only writer. The rollback journal stays bounded by the pages touched (MBs) |
| Memory | unchanged: the `reports` list is already fully in memory (`:558–591`); one transaction adds no Python memory |
| Failure / rollback | any exception before the commit rolls back **everything**, deletions included. On reopen, SQLite's rollback journal restores the pre-T1 state, so there is no mixed-run state |
| Repository commits | `save` (`:202`) and `link_article` (`:210`) commit internally. **Removing those commits outright is unsafe.** Other callers rely on them: `add_evidence`, `supersede` (`:231` calls `save`), tests, `verify_phases`. [rec] Add an **opt-in** deferred-commit mode (a `commit: bool = True` parameter, or a `deferred_commit()` context on the repository) used only by `populate_events`. Default behaviour unchanged |
| Contract compatibility | preserved for every existing caller (the default path is unchanged) |
| Atomicity across reports and links | yes: both in T1 |
| Retries | a failed T1 leaves nothing, and a retry redoes the stage under a new run id. Stage 1 first-seen preservation still applies, since the content is compared against the last **committed** state |
| Run attribution | all outputs of the run are exactly the rows written in T1. The staging row records the expected id set and digest, verifiable after the fact |
| Clean T1? | yes: one commit equals the output transaction |

## 5. Option B — per-report units with explicit confirmation

| Concern | Assessment |
|---|---|
| Output unit | one report: the `events` row, its child rows, its evidence and **its link**. Today the link is a separate commit, so even B needs the save and link combined per report |
| Association with a run | needs a per-unit record `(run_id, report_id, digest)`, i.e. a **schema change now** (a side table), written in each unit's transaction |
| Partial completion | requires a **stage manifest** (the expected report ids plus deletions) written at T1 start, and completion = every manifest unit has a committed record |
| Failure / retry | the retry must reconcile old-run units against the new manifest. The deletions phase needs its own unit and record |
| T1 definition | no single commit is "the" output transaction. T1 must be redefined as "manifest complete", which is a derived state, not a commit |
| T2 | must verify the whole manifest. Until then the stage is incomplete, **but its units are already visible** to `fuse_events` |
| Downstream | to avoid consuming partial output, `fuse_events` would have to be gated on T2. That changes current behaviour (today it always runs) |
| What it buys | resumability (only remaining units on retry). This stage doesn't need it: extraction is deterministic and in memory, and a full re-run is cheap |

## 6. Side-by-side comparison

| # | Invariant | Option A (stage-level T1) | Option B (per-report units) |
|---|---|---|---|
| 1 | Atomicity / partial failure | **atomic**: all or nothing | not atomic; partial runs are visible |
| 2 | T0/T1/T2 correctness | T1 is a real commit; T2 separate; clean | T1 is a derived "manifest complete" state; more room for error |
| 3 | D10 run-local versus durable | confirmed ⇔ T2 present; an unconfirmed run has **no** outputs in the DB | units can be published while the stage is unconfirmed; needs gating everywhere |
| 4 | Retry / idempotency | full redo; idempotent; first-seen preserved (Stage 1) | idempotent per unit, plus manifest reconciliation |
| 5 | Crash recovery | between T0 and T1: nothing to recover. Between T1 and T2: reconcile through the staging digest | reconcile unit records against the manifest; deletions separately |
| 6 | SQLite locking | one short write transaction; single writer | many tiny transactions; ~2N fsyncs |
| 7 | `db-latest` publication / race | publication never contains a half stage. The cross-group race remains (§9) | publication may contain a half stage, and the race remains |
| 8 | Auditability / attribution | the run's rows equal the T1 contents, plus the staging digest | per-unit records; more granular, more machinery |
| 9 | Operational complexity | low | high |
| 10 | Future `pipeline_runs` / `report_availability` | `report_availability` and `report_versions` rows simply go into T1 | every new table needs per-unit handling |
| 11 | Testability | simple: inject a failure mid-T1 and assert nothing persists | combinatorial partial states |
| 12 | Risk to existing behaviour | low with the opt-in mode; default repository behaviour unchanged | needs a schema and downstream gating now |

**No third option is needed.**

## 7. Recommended architecture [rec: proposal requiring owner approval]

**Option A**, as specified below.

1. **T0** (own transaction, committed before any output work): insert
   `pipeline_runs(run_id, stage='populate_events', state='started', started_at, code_commit, input_digest)`.
2. **T1** (one transaction, one `commit()`), containing:
   - the retention deletions (`delete_event_reports`, already non-committing);
   - every `repo.save` and `repo.link_article` in **deferred-commit mode**;
   - the run-staging row: the expected `report_id` set, the deleted id set, and a digest over the
     persisted output rows.
3. **T2** (own transaction, after `commit()` returned): set `state='confirmed'` and `confirmed_at`,
   re-verifying the digest against the committed rows.
4. **Partial and failed runs.**
   - An exception in T1 rolls back, and the run stays `started`; a later reconciliation marks it
     `failed`, because there are no staged rows.
   - A crash after T1 and before T2: reconciliation recomputes the digest. If it matches,
     `reconciled_confirmed` at the **reconciliation time**; otherwise `orphaned`.
   - Nothing is backdated.
5. **Evidence of "complete":** a T2 (or reconciled) confirmation whose digest matches the staged
   digest **and** whose committed rows cover exactly the staged expected id set.
6. **Evidence of "durable":** a **subsequent** run's first step (before any stage writes) finds
   the run `confirmed` in the downloaded `db-latest`, with a matching digest, and marks it
   `durable` at that download time.
7. **Fold in, in the same implementation task:**
   - reconcile child rows inside `save` when deferred-commit mode is on: delete the report's
     child rows not in the fresh set, inside T1;
   - extend Stage 1 first-seen preservation to `article_event_links.created_at`. Its natural key
     is `(article_id, event_id, relation)`, so "unchanged" is trivially the key itself.

   Both are subject to owner approval.

**Trade-offs that remain:**
- No partial progress survives a failure. That's acceptable, because the stage is a cheap,
  deterministic full rebuild.
- The run-staging digest adds one computation pass per run.
- The durability model still depends on the cross-group race decision (§9).

## 8. T0/T1/T2 under the recommendation

| Step | Transaction | Visible to | Meaning |
|---|---|---|---|
| T0 | separate, first | — | the run exists; produces no availability |
| T1 | single stage transaction | the same process after commit; the next step of the same job | outputs committed **locally**; **not yet confirmed** |
| T2 | separate, after T1's `commit()` returns | the same job | **run-local confirmed** (D10: may feed later stages of this job) |
| next-run verification | first action of a later job, after download | official history | **durable** (D10), at the verification time |

Under the **current** workflow, the next step (`fuse_events`) runs regardless.
- **[rec]** In Stage 2, record which input run `fuse_events` consumed, and the state of that run
  when it read it.
- Whether to *gate* `fuse_events` on T2 is an owner decision (Q2). It changes today's
  `continue-on-error` behaviour.

## 9. D10 and `db-latest` implications

- **[fact]** Upload happens `if: always()` at the end of the job. With Option A, a failed stage
  publishes **nothing** of itself (it rolled back) and leaves an unconfirmed T0 row. That is
  consistent with D10: no partial output is represented as complete.
- **[fact]** `--clobber` is delete-then-upload with retries (`pipeline.yml:310–334`). A failed
  upload loses the run entirely. It is never verified, so never durable: fail-closed.
- **[fact] Durability is revocable today.** `daily.yml` (group `marketlens-daily-pipeline`) and
  `pipeline.yml` and the others (group `marketlens-data-write`) can overlap. The last uploader
  replaces the asset with its own copy, which may predate another job's confirmed run.
  - That run's rows, **including its `pipeline_runs` record**, then vanish from `db-latest`, even
    after a later run marked them durable.
  - The database cannot remember a run it no longer contains.
- **[rec] Owner decision Q1**, one of three:
  - (a) **Optimistic concurrency on upload.** Record the asset digest or `updated_at` at download;
    before `--clobber`, re-check; on mismatch, refuse and fail loudly instead of overwriting.
  - (b) A single shared concurrency group. Rejected in `daily.yml` for queueing reasons that
    would need re-examination.
  - (c) Accept revocability, and define "durable" as "verified at time t, re-verified on every
    subsequent download", with revocation recorded in an **external** append-only run ledger
    (e.g. a git-tracked file like the D20 ledger).

  (a) is the smallest change that makes durability monotonic.

## 10. Required future implementation boundaries (a separately authorized task)

**In scope:**
- `src/data_access/event_repository.py`: an opt-in deferred-commit mode for `save` and
  `link_article`; child-row reconciliation in that mode. The default path must stay
  byte-identical.
- `scripts/populate_events.py`: T0/T1/T2 around the existing write phase, with the deletions
  moved inside T1.
- Stage 2's `pipeline_runs` and staging schema (additive).
- Tests:
  - inject a failure at every point in T1, and assert that nothing persists and that the
    previous state is intact;
  - a crash between T1 and T2 leads to reconciliation;
  - retry;
  - stale-child removal;
  - link first-seen preserved;
  - default-mode callers unchanged;
  - full suite.

**Out of scope:**
- `fuse_events` gating;
- the workflow upload guard (needs the Q1 decision and a workflow change);
- `fusion_timeline` (Stage 4);
- report versions (Stage 3);
- any database, production run or deployment.

**Stop conditions:**
- an existing test depends on per-call commits;
- the deferred-commit mode would change the default path;
- T1 duration on a corpus-sized fixture is unexpectedly large.

## 11. Open questions and risks

- **Q1:** how to make durability monotonic under the cross-group race (§9).
- **Q2:** should `fuse_events` (and later stages) refuse input from an unconfirmed
  `populate_events` run, or run as today and record the input state?
- **Q3:** approve folding the stale-child reconciliation and the link first-seen preservation
  into the Stage 2 implementation, or split them into separate tasks?
- **Risk.** [assumption] T1 duration and journal size on the real runner are unmeasured. A
  corpus-sized disposable fixture benchmark is required in the implementation task.
- **Risk.** Deferred-commit mode is a second code path in the repository. Tests must pin both
  paths.

## 12. Technical debt findings (evidence-based)

Recorded in the register under TD-35. Identifiers are left for owner assignment; TD-37 to TD-39
remain reserved proposals.
1. **Non-atomic `populate_events` output** [fact]. Writes span 2N + 1 commits; a partial run
   leaves mixed-run, unattributable state that `fuse_events` consumes and the workflow publishes.
2. **Stale child rows on re-save** [fact + demo]. `EventRepository.save` never deletes child rows
   no longer produced. The current state is wrong, and Stage 1 preservation is defeated for those
   reports.
3. **`article_event_links.created_at` overwritten every run** [fact]. A first-seen erasure not
   covered by Stage 1.
4. **Revocable durability** [fact]. A cross-group `db-latest` lost update can erase a confirmed
   or durable run. It is a documented accepted risk, newly material under D10.

## 13. Branch, HEAD and preservation

- **Branch / HEAD:** `fix-historical-retention` / `f224abc5689ae8b99680c19d16064ca80726d767`,
  before and after.
- **Stashes:** 0.
- **Uncommitted paths:** 90 before; 91 after (this report).
- **Source files read, with hashes unchanged:**
  - `scripts/populate_events.py` `6ab33179…`
  - `src/data_access/event_repository.py` `a8263934…`
  - `src/events/retention.py` `e3da1153…`
- Nothing committed, pushed, reset, stashed or discarded.

## 14. Confirmation

**No application code, test, schema, migration, database, workflow or production state was
modified.** The only executable work was one read-only demonstration on an **in-memory**,
disposable SQLite database (§3), created and discarded in-process. No protected-D20 data, no
`fusion_timeline` change, no branding change. **Stage 2 has not begun.**
