# QUANONIC — TD-35 Stage 2: final implementation plan and owner decisions — 2026-11-10

**Status: PLANNING ONLY. No implementation is authorized or performed.** This plan builds on:
- `docs/QUANONIC_TD35_TRANSACTION_AVAILABILITY_DESIGN_REVIEW_2026_11_10.md` (the "review");
- the owner decisions (`…_OWNER_DECISIONS_…`), the roadmap, the Stage 1 report, the design, and
  the register.

The technical identity remains MarketLens: all paths, modules and workflows keep their names.

**Labels:**
- **[fact]**: established from code or config, with file:line.
- **[ext]**: external platform behaviour, documented by the vendor and not verified in this
  repository.
- **[assumption]**: not proven.
- **[rec]**: a recommendation.
- **[decision]**: a proposed owner decision.

---

## 1. Executive summary

**Stage 2 core (scope A), proposed for approval as one bounded task.** It implements the review's
**Option A** for `populate_events`:
- T0 is a separately committed run start.
- T1 is **one** atomic stage transaction. It holds the retention deletions, reports and their
  child rows (with stale children reconciled), article links (first-seen preserved), and a staged
  expected-output manifest with digest.
- T2 is a separate post-commit confirmation that re-verifies the digest.
- **Crash reconciliation** never backdates.
- **Durable** means a later run verifies the output from the downloaded `db-latest`.

Additive schema only. The repository's default behaviour is unchanged, and `fuse_events` is
untouched.

**Recommended owner decisions:**
- **Q1, publication (scope B, a separate task).** Plain check-before-upload can't be made safe,
  because `--clobber` is delete-then-upload and no conditional upload is evidenced. Recommend:
  - **immutable, content-addressed database assets**;
  - a **compare-and-swap publication pointer held in a dedicated git branch**, a git-tracked
    append-only ledger. A push is rejected if the branch moved [ext].

  Until B ships, "durable" is honestly **revocable**, and Stage 2 records it that way.
- **Q2, downstream (scope C, a separate small task).** `fuse_events` must refuse input that
  cannot be attributed to a **confirmed** `populate_events` run (fail closed). It records the
  consumed run id. It is enforced inside the stage through its exit code; no workflow change is
  needed.
- **Q3, include both defects in scope A.** Reconcile stale child rows, and preserve
  `article_event_links.created_at`. Both only on the opt-in path.

## 2. Q1–Q3 decision proposals

### Q1 — durable `db-latest` publication

**Facts:**

| Fact | Evidence |
|---|---|
| ~20 workflows read and write the single asset `db-latest/marketlens.db` | the `release upload db-latest` grep over `.github/workflows/*.yml`; `pipeline.yml:314–315` comment "twenty workflows write this one asset" |
| Two concurrency groups. `daily.yml` → `marketlens-daily-pipeline` (`daily.yml:29–50`); `pipeline.yml` (`:74–78`) and 17 others → `marketlens-data-write` (18 writers in that group; 20 writers in total); `migrate_db_to_release.yml` → none (manual, `workflow_dispatch`, `:26`) | workflow grep |
| `--clobber` is delete-then-upload | `pipeline.yml:314–315`, `daily.yml:135` (comments) |
| Within one group, a newer pending run **cancels** the older pending one. The `daily` group was split out for exactly this reason: "the daily pipeline did not run at all for almost 20 hours" during a 2h38m price capture | `daily.yml:31–40`; [ext] GitHub Actions allows one running and one pending run per group |
| Cross-group overlap = last-writer-wins, documented as an accepted risk | `daily.yml:42–48` |
| The workflows can push to git (`permissions: contents: write`), and `pipeline.yml` already commits and pushes | `pipeline.yml:71–72, 337–345` (`git push \|\| true`, i.e. failure is swallowed today) |
| The project already runs a **git-tracked, append-only, hash-chained** ledger | `src/research/protected_ledger.py` (D20) |

**Options evaluated:**

| Option | Prevents a lost update? | Cost / risk |
|---|---|---|
| Check-before-upload (compare asset digest, then `--clobber`) | **No**: time-of-check / time-of-use. Another writer can upload between the check and the delete+upload | — |
| One concurrency group for all writers | **Yes**, among grouped writers | Pending-run replacement **cancels** queued runs. That's the measured 20-hour daily skip (`daily.yml:31–40`): it trades a lost update for lost runs. Rejected in-repo for good reason |
| Verify-after-upload (re-download and compare the digest) | No. It *detects* that our upload was replaced, after the fact | cheap; detection only |
| **Immutable content-addressed assets + a git-ref compare-and-swap pointer (recommended)** | **Yes**, among compliant writers. Data is never destroyed, and the pointer update is atomic | changes every reader and writer (~20 workflows, local tooling); asset retention policy needed |

**[rec] The recommended mechanism (scope B).**
1. **Publish content without overwriting.** Upload the database as a new asset named by its
   SHA-256 (e.g. `marketlens-<sha256>.db`). Since the name is new, no `--clobber` is needed, and
   no existing asset is ever deleted by publication.
2. **Point with compare-and-swap.** A dedicated branch (e.g. `db-publication-ledger`) holds an
   append-only, hash-chained JSONL (the D20 ledger pattern). Each entry has
   `{parent_sha256, new_sha256, workflow, run_id, published_at}`. A writer appends an entry whose
   `parent_sha256` equals the digest it **downloaded**, and pushes **without rebase or force**.
   - [ext] Git rejects a non-fast-forward push. If another writer published first, the push
     fails, the writer must not retry blindly, and its job ends failed with outputs unpublished.
3. **Readers resolve the pointer.** A reader downloads the asset named by the ledger head and
   verifies its SHA-256. If no ledger head exists, or the digest mismatches, it fails closed.
4. **Durable = in the ledger.** A run is durable when a **later** job's verified download
   contains its confirmed T2. That job appends a `verified_runs` entry to the ledger.
   - Database-asset durability: immutable content.
   - Audit-ledger durability: git history.

   The two are distinct and both recorded.
5. **Retention.** Keep the last K assets plus every asset referenced by a verified entry. K is an
   owner decision. Assets are ~300 MB each: V4 is 133 MB, run #19 311 MB.

**Why not a lighter guard:**
- Stopping the clobber race needs a write that succeeds only if nothing changed. GitHub releases,
  as used here, offer no evidenced conditional write.
- Git refs do [ext], and the repo already pushes from workflows.

**Interim, until B ships [decision]:**
- Stage 2 core records `durable` with the verifying run and time.
- Any later download that no longer contains a previously durable run must record
  `durability_revoked`, from the run's surviving reference in the ledger file if one exists;
  otherwise it is undetectable inside the database.
- Official history is **explicitly labelled revocable** until scope B is implemented.

**[decision] Q1:** approve scope B as a separate task, with the mechanism above.

### Q2 — `fuse_events` consumption

**Facts:**
- `fuse_events` reads all `events` rows (`fuse_events.py:135–142`).
- The pipeline runs it next regardless of the outcome of `populate_events`
  (`continue-on-error`, `pipeline.yml:147–158`).
- `fuse_events.yml` can also run it standalone (group `marketlens-data-write`).

**The key consequence of Option A [fact-by-design].** A failed `populate_events` rolls back,
so the report tables then hold **exactly** the last T1-committed run's output. Consuming them is
safe if, and only if, that last committing run is confirmed.

**[rec] Rule (fail closed).** At its own start (inside its T0), `fuse_events`:
1. Runs the shared reconciliation.
2. Finds the **latest populate run whose T1 committed** (a staging row exists).
3. Requires that run's state to be in {`confirmed`, `reconciled_confirmed`, `durable`}, and the
   current report-table digest to equal that run's staged digest.
4. Otherwise it exits non-zero **without writing**, so canonical state stays at the last good
   fusion. With `continue-on-error`, later stages proceed on that consistent state.

It records `consumed_run_id`, the consumed state and the digest in its **own** `pipeline_runs`
row.

**The transition (bootstrap) [decision].** Before any Stage-2 `populate_events` run exists, there
is nothing to attribute.
- **Proposed:** allow exactly the case "no populate run recorded at all", recorded as
  `consumed_run_id = NULL, consumed_state = 'legacy_unattributed'`.
- Never allow an unconfirmed or orphaned **recorded** run.

**Placement.** It can be enforced inside the stage (exit code); **no workflow change is
required**. It touches `fuse_events.py`, which Stage 2 core does not, so it is proposed as
**scope C, a separate approval**. It's small, and can be approved alongside A.

### Q3 — additional persistence defects: include both in scope A [rec]

1. **Stale child rows** (review finding 2; `event_repository.py:186–201`).
   - In deferred-commit mode, `save` first runs, for that `event_id`, `DELETE FROM`
     `event_participants`, `event_evidence`, `event_instruments` and `event_sectors`, then
     inserts the fresh set. All inside T1.
   - **Safe:** no production code calls `add_evidence`, `supersede` or `save_correction` [fact:
     grep]. `populate_events` is the only production writer of these tables [fact: grep; the
     recovery and rebuild scripts write isolated databases only].
   - The default `save` path is unchanged.
2. **Link first-seen** (review finding 3; `event_repository.py:204–210`).
   - In deferred mode, `link_article` uses `INSERT … ON CONFLICT(article_id, event_id, relation)
     DO NOTHING`.
   - The link's natural key **is** its whole content, so "unchanged" = key exists, and the
     original `created_at` is kept.
   - A link whose report is no longer produced is removed by retention, as today.

**Tests for Q3:**
- participant removal persists as removal;
- evidence, instrument and sector removal likewise;
- an unchanged re-run keeps the link's `created_at`;
- a removed link (retention) still disappears;
- default-mode `save` and `link_article` behaviour is byte-identical (pinned by tests);
- Stage 1 first-seen now **holds** for a report whose participant was removed and then stays
  stable (it was defeated before).

## 3. Evidence for the material implementation claims

| Claim | Evidence |
|---|---|
| Outputs are computed in memory before any write | `populate_events.py:558–591` |
| The retention helper doesn't commit; the caller does, at `:669` | `retention.py:527–539`; `populate_events.py:667–669` |
| `save` and `link_article` commit internally | `event_repository.py:202`, `:210` |
| Default isolation is an implicit BEGIN; no WAL in this path | `populate_events.py:525`; WAL only in `run_capture.py:118` |
| `fuse_events` already uses one transaction | `fuse_events.py:354` |
| Python's sqlite3 legacy mode (`isolation_level=""`) opens an implicit transaction before DML, and `commit()` ends it | [ext] Python 3.12 `sqlite3` docs. Behaviour to be pinned by test |
| Report content recipe available for the digest | `src/events/content_hash.py` (`report-content-v1`) |

## 4. Final T0/T1/T2 design (scope A)

```
T0  BEGIN; INSERT pipeline_runs(run_id, stage='populate_events', state='started', started_at,
          code_commit, input_digest, attempt); COMMIT;
    -- run_id = "pr-" + sha256(stage|started_at|code_commit|attempt)[:16]

    reconcile_runs(stage='populate_events')      -- see §6; separate small transactions
    verify_prior_durability()                    -- §6; first DB action after the job's download

T1  BEGIN;
      delete_event_reports(stale)                -- unchanged helper
      for report in reports (in memory):
          preserve_report_first_seen(...)        -- Stage 1, unchanged
          repo.save(report, commit=False)        -- + stale-child reconciliation (Q3.1)
          repo.link_article(link, commit=False)  -- + ON CONFLICT DO NOTHING (Q3.2)
      INSERT pipeline_run_staging(run_id, manifest_json, output_digest, digest_recipe,
                                  expected_report_count, deleted_count);
    COMMIT;                                      -- the ONLY commit of the stage outputs

T2  BEGIN; recompute output_digest from committed rows;
      IF equal to staged digest AND committed ids == manifest ids:
          UPDATE pipeline_runs SET state='confirmed', confirmed_at=now() WHERE run_id=? AND state='started';
      ELSE UPDATE … state='orphaned', note=<mismatch detail>;
    COMMIT;
```

**The manifest (`populate-manifest-v1`)** has three sorted lists:
- `produced`: `[report_id, report_content_hash]` for every report in `reports`;
- `deleted`: report ids from `plan.to_delete`;
- `links`: `[article_id, report_id, relation]`.

**The digest (`populate-output-digest-v1`).** SHA-256 over canonical JSON of what is **read back
from the committed tables** for the manifest's ids:
- each produced report's `report-content-v1` hash, recomputed from `EventRepository.get`;
- the presence of each link row;
- the **absence** of each deleted id in every report table.

It deliberately reuses Stage 1's recipe, so Stage 3's `report_versions` key equals what Stage 2
already proves.

## 5. Schema and repository change inventory (scope A)

**Additive schema** (new module `src/data_access/pipeline_runs_schema.py`):

```
pipeline_runs (
  run_id TEXT PRIMARY KEY, stage TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('started','confirmed','reconciled_confirmed','durable',
                                       'durability_revoked','failed','orphaned','superseded_unconfirmed')),
  started_at TEXT NOT NULL, confirmed_at TEXT, durable_at TEXT, durable_verified_by_run TEXT,
  code_commit TEXT NOT NULL DEFAULT '', input_digest TEXT, attempt INTEGER NOT NULL DEFAULT 1,
  consumed_run_id TEXT, consumed_state TEXT,          -- used by scope C
  note TEXT NOT NULL DEFAULT '',
  CHECK ((state IN ('confirmed','reconciled_confirmed','durable')) = (confirmed_at IS NOT NULL)) )
pipeline_run_staging (
  run_id TEXT PRIMARY KEY REFERENCES pipeline_runs(run_id),
  digest_recipe TEXT NOT NULL, output_digest TEXT NOT NULL,
  manifest_json TEXT NOT NULL, expected_report_count INTEGER NOT NULL, deleted_count INTEGER NOT NULL )
```

- No change to `events` or any existing table.
- `confirmed_at` and `durable_at` are written **only** by T2, reconciliation and verification;
  never in T1 (tested).

**Repository (`src/data_access/event_repository.py`):**
- `save(event, *, commit: bool = True)` and `link_article(link, *, commit: bool = True)`.
- With `commit=False`:
  - no internal `commit()`;
  - `save` reconciles child rows;
  - `link_article` uses `ON CONFLICT DO NOTHING`.
- With `commit=True` (the default): **byte-identical to today**, enforced by tests.
- No other method changes.

**New modules:**
- `src/pipeline/run_ledger.py`: `start_run`, `stage_output`, `confirm_run`, `reconcile_runs`,
  `verify_prior_durability`, `compute_populate_digest`, plus the recipe constants.

**Changed callers:** `scripts/populate_events.py` only (T0/T1/T2 around the existing write phase;
deletions moved inside T1).

## 6. Failure, rollback, retry and reconciliation

| Event | Outcome |
|---|---|
| Exception before T0 commits | no run record; nothing written |
| Exception inside T1 (any point) | full rollback (deletions included). The run stays `started` without staging, and the next reconciliation sets it to `failed`. Report tables are byte-identical to before |
| Process killed inside T1 | SQLite's rollback journal restores on next open. Same as above |
| Killed after T1's COMMIT, before T2 | `started` + staging row. Reconciliation recomputes the digest: equal **and** no later T1 since → `reconciled_confirmed`, `confirmed_at = reconciliation time` (never earlier); otherwise `orphaned` |
| A later run's T1 committed before reconciliation | the older run can no longer be verified → `superseded_unconfirmed` (never available) |
| T2 digest mismatch | `orphaned`, with detail; no availability |
| Retry | new `run_id`, `attempt` + 1. A full redo. First-seen preservation compares against the last **committed** state, so a retry never moves first availability earlier |
| Durable verification | first DB action of a later job (inside its T0 phase, before T1): each run in {`confirmed`, `reconciled_confirmed`} whose digest still verifies → `durable`, `durable_at` = now, `durable_verified_by_run` = this run. A run that no longer verifies → `durability_revoked` |

**Fail-closed rule.** Only `confirmed`, `reconciled_confirmed` and `durable` are ever
"available". `durable` alone is official (D10).

## 7. Test and performance validation plan

**Tests** (disposable SQLite and the real CLI; each must fail on the pre-Stage-2 code):
1. Inject an exception after the deletions, after report k for several k, between a save and its
   link, and before and after the staging row. Each time, the tables are byte-identical to the
   pre-run state, and the run is `started` → `failed` after reconciliation.
2. A kill between T1 and T2 (simulated by skipping T2) → reconciliation → `reconciled_confirmed`
   with `confirmed_at` > the T1 time.
3. A tampered row after T1 → `orphaned`.
4. Two runs: the first unconfirmed, then the second committed → the first becomes
   `superseded_unconfirmed`.
5. `confirmed_at` is never written in T1 (statement trace).
6. A retry → new `run_id`; first-seen preserved.
7. Q3.1: participant, evidence, instrument and sector removal is reflected; Stage 1 holds
   afterwards.
8. Q3.2: link `created_at` preserved; retention removal still works.
9. Default `save` / `link_article` byte-identical (pinned).
10. The manifest and digest are deterministic across two runs on identical inputs.
11. Durable verification: a simulated "next job" on a copied file → `durable`. On a file missing
    the run, or with a changed digest → not durable / revoked.
12. The full suite.

**Benchmark** (synthetic, corpus-sized fixtures only; no real database):
- N = 1,500 reports (V4 scale) and N = 15,000 (10× headroom).
- Measure: T1 wall time, rollback-journal peak size, peak RSS, and total stage time versus
  today's per-report-commit path on the same fixture.
- **Proposed acceptance [decision]:**
  - T1 ≤ 60 s at N = 15,000 on the dev machine;
  - total stage time no worse than today's;
  - journal ≤ 2× the touched table size.
- If not met, stop and report. Don't weaken atomicity.

## 8. Scope separation

| Scope | Content | Approval |
|---|---|---|
| **A — Stage 2 core** | §4–§7: the run ledger tables, the repository opt-in mode with Q3.1 and Q3.2, the `populate_events` T0/T1/T2, reconciliation, in-database durable verification and revocation recording, tests, benchmark | **this plan's request** |
| **B — publication protection (Q1)** | content-addressed assets, git-ref compare-and-swap ledger branch, reader verification, asset retention; changes every `db-latest` reader and writer workflow | separate task and approval |
| **C — downstream gating (Q2)** | `fuse_events` fail-closed consumption check and `consumed_run_id`; no workflow change | separate approval (small; may be approved with A) |
| **D — Stage 3** | `report_availability`, `report_versions`, `report_retirements`, in the same T1 later | not in scope |
| **E — Stage 4** | canonical-event versions; stop `fusion_timeline` writes (D5) | not in scope; `fusion_timeline` untouched |

## 9. Risks, assumptions and remaining owner decisions

- **[assumption]** T1 duration and journal size on the real runner are unmeasured. The §7
  benchmark gates this.
- **[ext]** Two platform behaviours are relied on: Python `sqlite3`'s implicit-transaction
  behaviour (tests pin it) and git's non-fast-forward rejection (scope B tests must demonstrate
  it on a scratch branch before adoption).
- **Risk.** Until B ships, durable history can be revoked by a cross-group lost update. The
  database cannot record the loss of rows it no longer contains, so revocation is only
  *partially* detectable inside the database.
- **Risk.** The deferred-commit mode is a second repository path; the tests pin both paths.
- **Risk.** Scope C's bootstrap exception (`legacy_unattributed`) must be removable. Proposed:
  disable it automatically once any populate run is recorded.

**Owner decisions requested [decision]:**
1. Approve **scope A** as specified, including Q3.1 and Q3.2.
2. **Q1:** approve **scope B** (content-addressed assets + git-ref compare-and-swap ledger) as a
   separate task; set the asset-retention K; accept "revocable" labelling until B ships.
3. **Q2:** approve **scope C** (`fuse_events` fail-closed) and its `legacy_unattributed`
   bootstrap rule.
4. Approve the §7 benchmark thresholds.

## 10. Branch, HEAD and preservation

- **Branch / HEAD:** `fix-historical-retention` / `f224abc5689ae8b99680c19d16064ca80726d767`,
  before and after.
- **Stashes:** 0.
- **Uncommitted paths:** 91 before; 92 after (this plan).
- Nothing committed, pushed, reset, stashed or discarded. Existing TD-20 / TD-36 / Stage 1
  changes are untouched.

## 11. Confirmation

**Nothing was implemented.** No source code, test, schema, migration, workflow, configuration or
database was accessed for writing or modified. No database was opened in this task, and no
pipeline was run. No protected-D20 data, no `fusion_timeline` change, no rebranding. **Stage 2
has not begun.**
