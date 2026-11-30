# QUANONIC — TD-35 Stage 2 Scope B: immutable database publication and git-ref compare-and-swap

**Date:** 2026-11-11
**Branch:** `fix-historical-retention` (preserved)
**Status:** implemented in local, uncommitted code and workflow files. Tested and demonstrated only
against disposable local files, local bare git repositories and a mocked release.
**Not deployed, not merged, not committed, not pushed. No workflow was run, and no remote was written.**

Labels used throughout:
- **[IMPL]** implemented;
- **[TEST]** tested (passing automated test);
- **[DEMO]** demonstrated locally;
- **[EXT]** external platform fact, from official documentation, not tested remotely;
- **[NOT VERIFIED]**;
- **[NOT DONE]**.

---

## 1. Executive summary and implementation status

**The problem.**
- 20 workflows downloaded and re-uploaded one mutable release asset, `db-latest/marketlens.db`, with
  `gh release upload --clobber`.
- `--clobber` is delete-then-upload, and the workflows sit in two concurrency groups plus one with
  none.
- So a writer finishing second silently replaced a newer database with one built from a stale copy.
- With Stage 2 and Scope C that would also erase:
  - confirmed and reconciled populate runs;
  - manifest-v2 staging rows;
  - fusion consumption records.

**What now exists** — every item is **[IMPL]**:

| Element | Behaviour |
|---|---|
| Immutable, content-addressed assets | `marketlens-<sha256>.db` in the same release `db-latest`. Never overwritten, never deleted, never uploaded with `--clobber`. An existing asset of the same name is accepted only if its bytes hash to that digest. |
| Publication ledger | branch `db-publication-ledger`, file `ledger/db-publications.jsonl`, format `db-publication-ledger-v1`. Append-only and hash-chained, with three entry types: `publication`, `verified_run`, `durability_revoked`. The **pointer** is the latest `publication` entry. |
| Compare-and-swap (CAS) | a publisher creates one commit whose parent is **exactly** the ledger commit it downloaded at, and pushes it **without force**. Git rejects a non-fast-forward push, so a stale writer cannot move the pointer. No rebase, no retry with a new parent; exit code 4. |
| Readers | resolve the pointer, validate the whole chain, download exactly the referenced asset and verify its SHA-256. They fail closed on any defect, with **no fallback** to the legacy asset. |
| Durability | a populate run becomes `durable` only when a **later** job, from a verified download with no write since, re-verifies it (Stage 2 rule). That event is recorded in the Git ledger as `verified_run`, in the same CAS commit as that job's publication. Loss of a ledger-verified run is recorded as `durability_revoked` in the Git ledger, the surviving evidence. |
| Shared tooling | one module (`src/pipeline/db_publication.py`, stdlib-only for transport) and one CLI (`scripts/db_publication.py`). Every workflow calls them; no per-workflow shell logic remains. |
| Workflow migration | all 23 operational database workflows are migrated (19 writers, 4 readers). The historical `migrate_db_to_release.yml` is retired to a refusing stub. A new operator-only `bootstrap_db_publication.yml` initializes the ledger. Concurrency groups and schedules are unchanged. |

**Evidence:**
- **[TEST]** 55 new tests pass (`tests/scripts/test_td35_scope_b_publication.py`).
- **[TEST]** Full suite: **6,372 OK (skipped=1), exit 0** (previously 6,317; +55 = the new suite).
- **[DEMO]** Through the real CLI on a local bare repository:
  - two writers start from the same ledger head;
  - A publishes;
  - B's stale push is rejected twice (exit 4);
  - the pointer stays at A, and B's uploaded asset stays unreferenced;
  - a third writer that resolves afresh publishes with A as its parent (§14).

**Not done or not verified:**
- **[NOT DONE]** No production bootstrap: the branch does not exist remotely, no asset was uploaded and no
  workflow was run. Because readers fail closed without the ledger, **merging this before the operator
  bootstrap would stop every database workflow**. See the adoption order in §18.
- **[NOT VERIFIED]** Behaviour on GitHub's runners (`gh`, token permissions, push to the new branch). It
  rests on [EXT] documentation and on the local demonstration with git 2.55.0.

## 2. Initial and final branch, HEAD and working tree

**Initial state [FACT], checked before editing:**

| Check | Value |
|---|---|
| Branch | `fix-historical-retention` |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Stashes | 0 |
| Uncommitted paths | 103 |
| `.github/` | no changes (`git status --porcelain -- .github` empty) |
| Register | 4,983 lines, sha256 `8af233086c35af9b63bab25b7a361b8e15dc02db7a79ce1fea161e85578af385` |

Pre-edit copies of every workflow and of the register were saved to the session scratchpad
(`scopeb_before/`). The committed versions are also in `HEAD`.

**Final state [FACT]**, checked at completion:

| Check | Value |
|---|---|
| Branch | `fix-historical-retention` (unchanged) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` (unchanged; no commit) |
| Stashes | 0 |
| Uncommitted paths | 103 → **131** |

**The +28 uncommitted paths:**
- 24 modified workflows;
- the new `bootstrap_db_publication.yml`;
- `scripts/db_publication.py`;
- `tests/scripts/test_td35_scope_b_publication.py`;
- this report.

`src/pipeline/db_publication.py` sits inside the already-untracked `src/pipeline/`. The register and
`tests/scripts/test_td35_stage2_run_ledger.py` were already counted.

**Pre-existing work preserved.** Every edit was layered on the files as found, and no earlier report
was overwritten.

**Register `docs/TECHNICAL_DEBT_REGISTER.md`, append only:**
- 4,983 → 5,083 lines;
- sha256 `8af23308…` → `f377b56116dfe6746c584089be5e9f1c80a3e7babd8c5a0328eac23f3a794f1b`;
- first 4,983 lines hash to `8af233086c35af9b63bab25b7a361b8e15dc02db7a79ce1fea161e85578af385` (the
  whole previous file);
- earlier checkpoints are unchanged: 4,885 lines → `931a2b51…`; 4,825 → `4582dcf7…`;
  4,769 → `87c3121e…`; 3,913 → `4bc4db51…`.

## 3. Repository-wide reader/writer inventory

**Search.** The whole repository except `.git` and `.venv` was searched for:
- `db-latest` and `marketlens.db`;
- `gh release` (download, upload, create, view);
- `--clobber`;
- `releases/download`;
- `api.github.com`;
- upload and download helpers.

`docs/` was searched separately: 65 files, all documentation.

**The previous count still holds.** The plan's "~20 writers" was confirmed exactly:
- 18 writers in `marketlens-data-write`;
- `daily.yml` in `marketlens-daily-pipeline`;
- `migrate_db_to_release.yml` with no group;
- `pipeline.yml` (`marketlens-data-write`, already among the 18).

That makes 20 uploaders of the legacy asset, plus 4 read-only workflows.

**Workflows** (27 files, every one classified; **[TEST]** `test_every_workflow_is_classified` fails on
any unclassified new workflow):

| Workflow | Previous behaviour | New behaviour | R/W | Permissions (after) | Test / evidence |
|---|---|---|---|---|---|
| `archive_articles.yml` | 5× retried `gh release download db-latest --pattern marketlens.db`; `upload --clobber` | `db_publication.py download` → `publish` (CAS) | W | contents: write (unchanged) | static: `test_readers_and_writers_…`, `test_no_workflow_touches_the_legacy_mutable_asset` |
| `backfill_article_entities.yml` | same | same | W | write (unchanged) | static |
| `build_event_studies.yml` | same | same | W | write | static |
| `build_research_observations.yml` | same | same | W | write | static |
| `cache_price_candles.yml` | same | same | W | write | static |
| `compute_features.yml` | same | same | W | write | static |
| `daily.yml` (group `marketlens-daily-pipeline`) | download; 3× retried `upload --clobber`; comment accepting last-writer-wins | download → publish (CAS). Comment updated: a cross-group overlap is now a **rejection**, not an overwrite | W | write | static |
| `evaluate_portfolio_risk.yml` | download only | download only | R | contents: **read** (unchanged) | static |
| `evaluate_signals.yml` | download; `upload --clobber` | download → publish | W | write | static |
| `fuse_events.yml` | same | same | W | write | static |
| `generate_signals.yml` | same | same | W | write | static |
| `migrate_phase1.yml` | same | same | W | write | static |
| `monthly_backfill.yml` | same | same | W | write | static |
| `pipeline.yml` | download; `if: always()` 3× retried `upload --clobber`; dashboard commit `if: always()`; summary "the database was uploaded anyway" | download → **verify-durability** → stages → publish (`if: always()`, `id: publish`). Dashboard commit only if `steps.publish.outcome == 'success'`. The summary reports the publication outcome and exits 1 when not published | W | write | static: `test_durability_verification_runs_right_after_download…`, `test_pipeline_does_not_present_an_unpublished_database_as_current` |
| `populate_events.yml` | download; `upload --clobber` | download → **verify-durability** → … → publish | W | write | static |
| `predict.yml` | same as other writers | download → publish | W | write | static |
| `rebuild_dashboard.yml` | download only (commits `docs/index.html`) | download only | R | contents: write (unchanged; needed for the docs commit, **not** for the database) | static, listed exception |
| `reduce_db_size.yml` | download; upload `--clobber` (step "Upload the smaller database…") | download → publish | W | write | static |
| `run_backtest.yml` | download only | download only | R | read (unchanged) | static |
| `run_paper_session.yml` | download; `upload --clobber` | download → publish. **Only the two transport steps changed**; paper-session logic untouched | W | write | static; diff +15 −18 |
| `run_trading_loop.yml` | same | same; **only transport steps changed** | W | write | static; diff +15 −18 |
| `train_models.yml` | same | download → publish | W | write | static |
| `verify_phases.yml` | download only; **no `permissions` block** (repository default token) | download only; `permissions: contents: read` **added** (narrowing) | R | read | static |
| `migrate_db_to_release.yml` | one-time migration (already ran; its guard made it a no-op); `gh release create/upload --clobber`; no concurrency group | **retired**: a stub that refuses (`exit 1`) and points to the bootstrap | — | contents: **read** (narrowed) | `test_retired_migration_writes_nothing` |
| `bootstrap_db_publication.yml` (**new**) | — | operator-only one-time ledger initialization (§11). The **only** reader of the legacy asset, by explicit dispatch | W (once) | write | `test_bootstrap_workflow_is_operator_only_and_guarded` |
| `tests.yml`, `test_email.yml` | no database access | unchanged | — | unchanged | classified "none" |

**Non-workflow references, classified.** **[TEST]** `test_no_operational_code_outside_workflows_uses_release_assets`
scans `scripts/`, `src/`, `run_daily.py` and `run_weekly_backfill.py` for release commands and download
URLs (comments excluded):

| Reference | Classification | Action |
|---|---|---|
| ~50 `scripts/*.py`, `run_daily.py`, `run_weekly_backfill.py`, `src/news_database.py`, `src/data_access/schema.py` | default **local path** `data/marketlens.db`: they operate on whatever file the job downloaded. None downloads or uploads. | none (consumers of the verified local copy) |
| `scripts/audit_t7_research_database.py`, `build_td29_td30_research_database.py`, `rebuild_t7_research_database.py` | **recovery/research tooling** pointing at the protected local backup `marketlens-db-latest-run19-…db` | none; not opened (protected run #19) |
| `src/capture/schema.py` | docstring explaining why capture never uploads | none (documentation) |
| `scripts/populate_events.py --assert-published-download`, `src/pipeline/run_ledger.py` docstring | Stage 2 opt-in flag. Still passed by no workflow; the Scope B verification uses `verify_prior_durability` directly, behind the download-state check (§9) | none |
| `README.md`, `.gitignore`, `docs/**` (65 files) | documentation and ignore rule | none |
| `tests/**` | isolated fixtures (`marketlens.db` file names in temporary directories) | none |
| `data/marketlens_corpus_v2.db` | local research corpus, a binary match | not opened |
| `.venv/**` | third-party false positives | none |

**Every operational reader and writer is accounted for, and none is unconverted.** **[TEST]** `test_no_workflow_touches_the_legacy_mutable_asset`
shows that no workflow runs `gh release upload` or `gh release create`, passes `--clobber`, or runs
`gh release download`. The one exception is the bootstrap's explicit legacy read.

**Also confirmed:** no code outside the publication module touches the release. **[NOT VERIFIED]** Tools
outside this repository (for example the owner's local machine) cannot be inventoried from here. The
capture process, by its own docstring, never uploads.

## 4. Publication protocol and sequence

**Writer job:**

```
download          resolve pointer (fetch ledger branch, validate whole chain)  ->  download
                  marketlens-<sha>.db  ->  verify SHA-256  ->  atomic replace of data/marketlens.db
                  ->  state file $RUNNER_TEMP/db-publication-state.json
                      {ledger_commit, pointer_entry_hash, sha256, asset, downloaded_at, pending:[]}
[verify-durability]   (populate workflows, before any other write; §9)
... the job's own database work ...
publish           sha256(complete file)
                  == downloaded sha and nothing pending  ->  "NOTHING TO PUBLISH", exit 0, ledger untouched
                  else:
                    re-read the ledger AT state.ledger_commit, check it still matches the state
                    upload marketlens-<sha>.db (or accept an identical existing one)  ->  download it back,
                    verify SHA-256
                    entries = pending verification events + publication{parent = downloaded sha}
                    commit-tree <new ledger> -p <state.ledger_commit>   (plumbing; work tree untouched)
                    git push origin <commit>:refs/heads/db-publication-ledger      (NO force)
                    rejected -> CAS failure, exit 4, "NOT PUBLISHED ..."
                    accepted -> confirm the remote ref == our commit -> "PUBLISHED ..."
```

**Properties [IMPL]:**
- An upload alone never publishes: success is printed only after the push is accepted and the remote ref
  is confirmed.
- The parent digest is always the digest the job **downloaded and verified**, never a re-resolved one.
- The ledger is written only with git plumbing (`hash-object`, `mktree`, `commit-tree`), so the job's
  checkout of `main` is never touched.
- Git I/O is binary. On Windows, text-mode pipes had turned `\n` into `\r\n` in tree entries during the
  first local smoke test; this was found and fixed before any test was written.

## 5. Ledger format and hash-chain recipe

**`db-publication-ledger-v1`** is documented in the module docstring of `src/pipeline/db_publication.py`.

- **File.** `ledger/db-publications.jsonl` on branch `db-publication-ledger`. One entry per line; each
  line is the **canonical JSON** of the entry (`sort_keys`, separators `(",", ":")`,
  `ensure_ascii=False`, UTF-8), terminated by `\n`. Nothing else.
- **Common fields:**
  - `schema`;
  - `seq` (0, 1, 2, …, equal to the line index);
  - `type`;
  - `prev_entry_hash` (null only for seq 0);
  - `recorded_at` (UTC ISO-8601, non-decreasing);
  - `workflow`;
  - `workflow_run` (`GITHUB_RUN_ID.GITHUB_RUN_ATTEMPT`; publication refuses without an identity);
  - `entry_hash`.
- **Hash recipe.** `entry_hash = sha256_hex(canonical JSON of the entry without entry_hash)`.
  **[TEST]** `test_hashes_are_deterministic_and_documented` recomputes it independently.

**Entry types:**

| type | fields | rules |
|---|---|---|
| `publication` | `parent_sha256`, `new_sha256`, `asset`, `release_tag`, `size_bytes`, `bootstrap` | `asset == marketlens-<new_sha256>.db`; `release_tag == db-latest`. Seq 0 must be the bootstrap (`bootstrap: true`, parent null); later entries have `bootstrap: false` and parent = **the pointer at that point**. new ≠ parent; a digest is never published twice, so a rollback to old content is a conflict. |
| `verified_run` | `asset_sha256`, `stage`, `run_id`, `staged_digest`, `verified_at` | asset = the pointer at that point; stage `populate_events`; digest must be `populate-output-digest-v2`; `verified_at == recorded_at` (no backdating); one verification per run |
| `durability_revoked` | `asset_sha256`, `stage`, `run_id`, `staged_digest`, `reason`, `revokes_entry_hash` | must revoke an earlier `verified_run` of the same run and digest, at most once |

**The pointer** is the latest `publication` entry. The chain is linear (`seq` and `prev_entry_hash`), so
there is exactly one head; a fork or a duplicate is a validation error.

**Rejected, fail closed** (`ledger_corrupt`, `unsupported_version`, `ledger_missing`), each with a test in
`TestLedgerValidation`:
- invalid JSON;
- a non-canonical line;
- a missing trailing newline or an empty line;
- an unsupported schema;
- missing or unexpected fields;
- malformed hashes or digests;
- a wrong `seq` (ordering);
- an `entry_hash` that does not match the content (tampering);
- a broken `prev_entry_hash` link;
- duplicate entries;
- a republished digest;
- a duplicate verification;
- a revocation of nothing;
- an unexpected asset name;
- a parent that is not the pointer;
- a second bootstrap;
- a verification of a non-pointer asset, or one recorded before any publication;
- a v1 staged digest;
- a time going backwards;
- backdating;
- a naive timestamp.

An **empty** ledger is structurally valid but has no pointer, so readers refuse it (`no_publication`).

## 6. CAS algorithm and failure handling

- **Base.** The commit recorded at download (`state.ledger_commit`), never a re-fetched head.
- **Push.** `git push --porcelain origin <commit>:refs/heads/db-publication-ledger`. There is no `+`
  refspec, no `-f`/`--force`/`--force-with-lease`, and no `pull`/`rebase`.
- **Why it is a CAS.** [EXT] By default git refuses to update a remote ref unless the old value is an
  ancestor of the new one (`git push` documentation: non-fast-forward updates are rejected).
  **[DEMO]/[TEST]** shown on a local bare repository with git 2.55.0.
- **Rejection** (`!`/`[rejected]`/`non-fast-forward`/`fetch first`) → `CasRejected`, exit **4**, message
  `NOT PUBLISHED - COMPARE-AND-SWAP REJECTED`. The message names:
  - the stale parent digest;
  - the ledger commit it was based on;
  - the current pointer digest;
  - the unreferenced asset.

  The state file is **not** updated.
- **No retry after a rejection.** **[TEST]** `test_push_is_never_forced_and_rejection_is_not_retried`
  counts exactly one push. A transport failure without a rejection re-sends the **identical** push, up to
  three times. That can still only succeed as a fast-forward of the same parent, so it cannot turn a
  stale snapshot into a publication.
- **Retrying the whole job does not help a stale writer.** **[TEST]**
  `test_stale_writer_cannot_succeed_by_retrying`: re-running `publish` with the same state is rejected
  again. A legitimate retry is a new job: download the current pointer, redo the work, publish
  (**[TEST]** `test_fresh_resolve_publishes_with_the_new_parent`).
- **After a push.** The remote ref must equal our commit, or we raise `CasRejected`.
- **Workflows cannot swallow it.** No publish step has `continue-on-error` or `|| true` (**[TEST]**), so
  a CAS failure fails the job. `pipeline.yml` keeps `if: always()` on publish, as before. Its dashboard
  commit is now gated on publication success, and its summary exits 1 with "BAZA NU A FOST PUBLICATA"
  when publication did not succeed. Steps after publish in the other workflows have no `if: always()`, so
  they do not run after a failed publication.

## 7. Immutable asset behaviour

- **Name** = `marketlens-` + the SHA-256 of the complete file + `.db`. **[TEST]** The name corresponds to
  the exact file bytes.
- **Upload** goes through `gh release upload db-latest <file named marketlens-<sha>.db> --repo …`,
  **without** `--clobber`.
  - [EXT] `gh` documents `--clobber` as "Delete and re-upload existing assets of the same name".
  - The behaviour **without** `--clobber` for an existing name is **not documented**. So the publisher
    never relies on it: it checks existence itself (`gh release view --json assets`). If the name
    exists, it downloads and hashes it: identical bytes are accepted as already present, different bytes
    are `asset_conflict`.
  - **[TEST]** `test_existing_identical_asset_is_accepted_not_replaced` (the file is not even rewritten)
    and `test_same_name_with_different_bytes_is_rejected`.
- **Upload verification.** Every upload is downloaded back and hashed. **[TEST]**
  `test_upload_verification_detects_corrupt_or_incomplete_content`, with a truncating store.
- **Never delete or overwrite.** No code path calls a delete. The local store opens files with `O_EXCL`.
  **[TEST]** `test_gh_store_never_clobbers_and_downloads_the_exact_name`: a mocked `gh` runner confirms
  that no command carries `--clobber` and that downloads use the exact asset name.
- **A failed CAS leaves an unreferenced asset.** This is harmless and stays retrievable (**[TEST]**,
  **[DEMO]**).
- **The legacy asset** `db-latest/marketlens.db` is neither modified nor deleted. After bootstrap no
  workflow reads it.

## 8. Reader resolution and digest verification

**What `download` does:**
1. `ls-remote` the ledger branch. If it is absent, raise `ledger_missing` ("no fallback to the legacy
   db-latest/marketlens.db").
2. `fetch` it into a private ref, `refs/db-publication/db-publication-ledger`.
3. Read the file with `cat-file` (no filters). If it is absent, raise `ledger_missing`.
4. Validate the **whole chain** (§5).
5. Take the pointer.
6. Download exactly `pointer.asset` into a temporary file beside the destination.
7. Verify the SHA-256.
8. Atomically replace `data/marketlens.db`.

**On a digest mismatch or a missing asset,** the destination is left untouched and no temporary file
remains. **[TEST]** `test_tampered_download_fails_digest_verification_and_leaves_no_file` and
`test_missing_asset_fails_closed`.

**[TEST] Fail-closed cases:**
- missing branch, even when the legacy asset exists in the store;
- corrupt remote ledger;
- empty ledger;
- missing asset;
- tampered asset;
- CLI exit code 3.

**Three distinct things, kept distinct:**
- the release/tag `db-latest`, a container;
- the asset `marketlens-<sha>.db`, the content;
- the branch `db-publication-ledger`, the authority on which content is current.

## 9. Integration with Stage 2 T2 and durability verification

**No schema change.** `pipeline_runs`, `pipeline_run_staging`, `run_ledger.py` and `populate_events.py`
are not edited (hashes in §17). The existing opt-in `--assert-published-download` stays unused by
workflows.

**`db_publication.py verify-durability`** runs in `pipeline.yml` and `populate_events.yml` right after
download and dependency installation, before any other write (**[TEST]**). It does the following:

1. **Precondition.** The file must still hash to the downloaded pointer digest. Otherwise it raises
   `db_changed_since_download`, because "freshly downloaded, no write since" can no longer be asserted.
   This is the precondition `run_ledger.verify_prior_durability` documents, now established by evidence
   rather than by assertion. **[TEST]**
2. **External survival check.**
   - For every unrevoked `verified_run` in the Git ledger, the downloaded database must still contain
     that run's row and its staging row with the same `output_digest`.
   - If not, a `durability_revoked` event is queued, with reason "absent" or "digest differs". That
     includes a database that lacks the run tables entirely.
   - **The database cannot record the loss of rows it no longer has; the Git ledger can.** **[TEST]**
     `test_missing_previously_verified_run_is_revoked_in_the_git_ledger`: the revocation is recorded as
     an events-only commit, and the pointer does not move.
3. **Latest staged populate run.**
   - Eligible only if its manifest is `populate-manifest-v2`; v1 runs are never upgraded.
   - It is verified with the unchanged Stage 2 rule (`verify_prior_durability`, verifying identity
     `<workflow>:<run>`).
   - A **new** `durable` transition queues `verified_run`, with `verified_at` = the run's `durable_at` in
     the database. That time is now: it is ≥ the download time and > `confirmed_at`, never backdated
     (**[TEST]**).
   - An existing durable run that fails becomes `durability_revoked` in the database (Stage 2) and is
     queued as a ledger revocation if the ledger had verified it (**[TEST]**
     `test_changed_output_of_a_ledger_verified_run_is_revoked_in_both_places`).
4. **Recording.** Queued events are recorded by `publish` **in the same CAS commit** as the publication
   of the (now modified) database. If that CAS is rejected, neither the database's durable marking nor
   the ledger event becomes current. The two stay consistent, and the next verifier repeats the check.
   **[TEST]** `test_rejected_publication_records_no_verification`.

**[TEST] Upload alone never makes a run durable:**
- the bootstrapped asset still holds the run as `confirmed`;
- a tampered staged digest gives `orphaned`;
- databases with no runs, with started or failed runs, or with v1 manifest runs are not upgraded and not
  written.

**Two facts, both recorded, kept distinct:**
- **asset integrity** — the SHA-256 in the publication entry;
- **run durability** — the `verified_run` entry, plus `durable` in the database.

## 10. Workflow changes and permission review

**What changed:**
- Each migrated workflow had its download step and, for writers, its upload step replaced. They are
  identified by **content** (`gh release download/upload db-latest`), not by name.
- The replacements are one-line calls to the shared CLI with explanatory comments: +15/−27 typical.
- `pipeline.yml` and `populate_events.yml` gained `verify-durability`.
- `pipeline.yml` changed its dashboard-commit condition and run summary (§6).

**What did not change** (**[TEST]** `test_schedules_and_concurrency_groups_are_unchanged`, compared with
`HEAD`):
- schedules and triggers;
- concurrency groups;
- job structure;
- every non-transport step.

All workflows were checked to parse as YAML.

**Concurrency:**
- **Not** solved with one group: the plan rejects that (pending-run replacement; the measured 20-hour
  daily skip).
- The two groups stay. Cross-group overlap is now a safe CAS rejection.
- The new bootstrap workflow has its own group, `marketlens-db-publication-bootstrap`.

**Permissions (**[TEST]** `test_permissions_are_minimal`):**

| Role | Permission | Why |
|---|---|---|
| writers | `contents: write` (unchanged; nothing broader) | needed both for release asset upload and for pushing the ledger branch |
| readers | `contents: read`; `verify_phases.yml` narrowed from the repository default to `read` | fetch the ledger and download the asset |
| `rebuild_dashboard.yml` | keeps `write` | it commits `docs/index.html`, not for the database |
| `migrate_db_to_release.yml` | narrowed to `read` | retired |

No new secret is used: only `GITHUB_TOKEN`, as before.

**Not changed in the trading workflows.** In `run_paper_session.yml` and `run_trading_loop.yml` only the
database transport steps changed; no trading, broker or IBKR logic.

## 11. Bootstrap and initialization procedure

**Operator-controlled, one-time.** **[NOT DONE]** in production; demonstrated only locally.

**Prerequisites:**
1. Pause every database workflow (or merge during a quiet window). After merge, readers fail closed
   until the ledger exists.
2. Protect branch `db-publication-ledger` with a ruleset that prohibits force pushes and deletion. Such a
   rule is configurable in GitHub [EXT], but I have not checked it against this repository.

**Procedure:**
3. Download the legacy `db-latest/marketlens.db` out of band, inspect it, and compute its SHA-256.
4. Dispatch `bootstrap_db_publication.yml` with `confirm=BOOTSTRAP` and `expected_sha256=<digest>`.
   Inputs are passed through environment variables, not interpolated into shell. The workflow:
   - downloads the legacy asset — the only legacy read anywhere;
   - refuses unless the digest matches;
   - refuses if the branch already exists;
   - uploads `marketlens-<sha>.db` and verifies it;
   - creates the branch with the bootstrap entry by a non-force push.
5. Resume the workflows. The first writer's publication has the bootstrap digest as its parent.

**Safety of concurrent bootstraps.**
- Each bootstrap pushes an **unrelated root commit**, so the second push is not a fast-forward and is
  rejected.
- **[TEST]** `test_concurrent_bootstraps_cannot_both_succeed`: both are made to believe the branch is
  absent, and only the first publishes.
- **[TEST]** `test_bootstrap_refuses_an_existing_ledger_or_a_wrong_digest`.
- No production bootstrap state was invented, and no remote branch was created.

## 12. Asset-retention policy status

**[NOT DONE] by instruction:**
- no deletion or garbage collection;
- no cleanup job;
- **K is not chosen.**

All content-addressed assets are retained.

**Storage growth:**
- One asset per publication that changed the database. Writes run about 3× daily (`daily.yml`), the
  pipeline twice weekly, and other jobs manually.
- At 133–311 MB per asset (V4, run #19), that is roughly 1 GB per day of new release storage.
- [EXT] GitHub states "no limit on the total size of a release", each file "under 2 GiB", and "up to 1000
  release assets" per release.
- **So the asset-count limit is the binding constraint:** at ~3–4 publications a day, a single release
  reaches 1,000 assets in roughly 8–11 months.
- **[NOT VERIFIED]** How GitHub behaves at that limit. Expected: an upload fails, the publish step fails,
  and nothing is published — fail closed, but blocking.

A retention policy (or a release rotation) is therefore needed **before** that horizon. It is an owner
decision.

**Why automatic deletion is unsafe now.** An asset may still be needed by:
- the current pointer;
- any `publication` entry, for history and audit;
- any `verified_run` or `durability_revoked` entry, the evidence of durability;
- a job that downloaded it and has not finished.

Deleting by age or by count would break readers mid-run, or erase evidence.

**What a future policy must guarantee:**
- never delete the asset of the current pointer;
- never delete any asset referenced by a `verified_run` or `durability_revoked` entry;
- keep at least the last K publications;
- keep a grace period longer than the longest job;
- record each deletion as its own ledger event, so that history stays explainable.

## 13. Test commands and complete results

All commands were run from the repository root on the user's Windows PC. They used disposable
temporary directories, local bare git repositories, `LocalDirStore` and a mocked `gh` runner.

| # | Command | Result |
|---|---|---|
| 1 | YAML parse of all `.github/workflows/*.yml` (`yaml.safe_load`) | 27 files parse |
| 2 | `python -m unittest tests.scripts.test_td35_scope_b_publication` (first run) | Ran 55 in 583.7 s — **FAILED (failures=1, errors=1)**. A test indexing error, plus a **real defect**: `verify_durability` returned early for a database without run tables and skipped revoking ledger-verified runs. Fixed in the module; that database now revokes them. |
| 3 | `python -m unittest tests.scripts.test_td35_scope_b_publication.TestLedgerValidation tests.scripts.test_td35_scope_b_publication.TestWorkflowMigration` | Ran 26 in 10.4 s — OK |
| 4 | `python -m unittest tests.scripts.test_td35_scope_b_publication` | **Ran 55 tests in 575.342s — OK**, exit 0 |
| 5 | Full suite, first: `python -m unittest discover -s tests -t .` | Ran 6372 in 2295.9 s — **FAILED (failures=1, skipped=1)**, exit 1. The only failure was `tests.scripts.test_td35_stage2_run_ledger.TestScopeBoundaries.test_no_workflow_uses_the_new_mechanisms` (see below). |
| 6 | `python -m unittest tests.scripts.test_td35_stage2_run_ledger tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_manifest_v2 tests.scripts.test_event_retention` | **Ran 165 tests in 349.209s — OK**, exit 0 (Stage 2 Core 35, Scope C 36, manifest-v2 43, retention 51) |
| 7 | **Full suite, final:** `python -m unittest discover -s tests -t .` | **Ran 6372 tests in 2426.120s — OK (skipped=1)**, exit 0 (wall time 41 min 3 s) |

The previous full run, at the end of manifest-v2, was 6,317 OK (skipped=1). The difference, +55, is
exactly the new suite. The single skip is the pre-existing one.

**Changed test premise (one).** `test_no_workflow_uses_the_new_mechanisms` (Stage 2 Core) was written
when Scope A forbade any workflow change. It asserted that no workflow mentions
`db-publication-ledger`. Scope B is now authorized and the workflows legitimately mention it in
comments. The assertion now reads: any workflow that mentions the ledger does so through
`scripts/db_publication.py`. Its other two assertions are kept unchanged:
- no workflow passes `--assert-published-download`;
- no workflow hardcodes a `marketlens-<sha256>.db` digest.

No other test was changed. No assertion was weakened, and no validation was bypassed.

**Required test coverage** (all in `test_td35_scope_b_publication.py`):

**Ledger validation** — `TestLedgerValidation`, 16 tests:

| Required case | Tests |
|---|---|
| empty or bootstrap ledger | `test_empty_ledger_is_structurally_valid_but_has_no_pointer`, `test_missing_ledger_file_fails_closed` |
| publication and verification entries | `test_bootstrap_publication_and_verification_entries_are_valid` |
| deterministic hashes | `test_hashes_are_deterministic_and_documented` |
| verification does not move the pointer | `test_verification_entries_do_not_move_the_pointer` |
| broken chain | `test_broken_hash_chain_is_rejected` |
| tampering | `test_tampered_entry_is_rejected` |
| malformed or missing fields | `test_malformed_or_missing_fields_are_rejected` (7 subcases) |
| invalid JSON, non-canonical form, framing | `test_invalid_json_noncanonical_and_unterminated_lines_are_rejected` |
| unsupported version | `test_unsupported_version_is_rejected` |
| duplicates | `test_duplicate_entry_is_rejected` |
| conflicts | `test_conflicting_entries_are_rejected` |
| invalid asset name | `test_invalid_asset_name_is_rejected` |
| invalid pointer state | `test_invalid_pointer_states_are_rejected` (7 subcases) |
| backdating | `test_backdated_verification_is_rejected` |
| revocation | `test_revocation_after_verification_is_valid_and_keeps_the_pointer` |

**Assets** — `TestAssets`, 7 tests:
- name = SHA-256;
- an identical existing asset is accepted and not replaced;
- the same name with different bytes is rejected;
- upload verification;
- a missing asset;
- a tampered download;
- `gh` never clobbers and uses the exact name.

**Compare-and-swap** — `TestCompareAndSwap`, 9 tests:
- two writers from the same parent;
- a stale writer cannot succeed by retrying;
- no force and no retry after a rejection;
- a fresh resolve gets the new parent;
- an unchanged database publishes nothing;
- no state means no publication;
- a state that doesn't match its ledger commit is refused;
- concurrent bootstraps;
- bootstrap refusal.

**Readers** — `TestReaderResolution`, 5 tests:
- a missing branch, with no legacy fallback;
- a corrupt remote ledger;
- an empty ledger;
- CLI exit codes 3 and 4;
- identity required.

**Durability** — `TestDurability`, 8 tests:
- upload alone is not durability;
- a later verified download establishes and records durability, never backdated;
- a mismatched digest cannot;
- no runs, or started, failed or v1 runs, are never upgraded;
- a database changed after download is refused;
- a missing verified run is revoked in the Git ledger with the pointer unchanged;
- a changed verified run is revoked in both places;
- a rejected publication records no verification.

**Workflow migration** — `TestWorkflowMigration`, 10 tests:
- every workflow is classified;
- none touches the legacy asset;
- readers and writers resolve the pointer, and writers publish with CAS;
- permissions are minimal;
- schedules and concurrency are unchanged versus HEAD;
- verify-durability is placed right after download;
- the pipeline never presents an unpublished database as current;
- the bootstrap is guarded;
- the retired migration writes nothing;
- no operational code outside the workflows uses release assets.

**Regression:**
- the Stage 2 Core, Scope C, manifest-v2 and retention suites are green (row 6), and so is the full
  suite (row 7);
- `fusion_timeline`, fingerprint, identity and report-manifest code are untouched (§17 hashes).

## 14. Local two-writer concurrency demonstration

**[DEMO]** The script is `scopeb_two_writer_demo.py` in the session scratchpad. It drives the real CLI,
with transcript `scopeb_two_writer_demo.log`.

**Setup:** a disposable bare repository, writer repositories whose `origin` is that bare repository, a
local directory as the release, and git 2.55.0.windows.5.

| Step | Result |
|---|---|
| operator `bootstrap` | exit 0. Ledger head `735f1d4…`; asset `marketlens-75ba4773…db` |
| writer A `download`, writer B `download` | both exit 0, **both at ledger head `735f1d4…`** |
| A and B change their copies | A → `65bea439…`, B → `dbf0403f…` |
| A `publish` | **exit 0** `PUBLISHED marketlens-65bea439….db parent 75ba4773…` |
| B `publish` | **exit 4** `NOT PUBLISHED - COMPARE-AND-SWAP REJECTED … Parent 75ba4773… is no longer the head: current pointer 65bea439…` |
| B `publish` again, same stale state | **exit 4** again |
| remote ledger | 2 entries; pointer = A; B's digest appears in **no** entry |
| release directory | 3 assets: bootstrap, A, and **B's — uploaded but unreferenced** |
| reader `status` | pointer `65bea439…` (A) |
| writer C `download` (fresh) → change → `publish` | exit 0; **parent = A** (`65bea439…`) |
| ledger history | `bootstrap 75ba4773` → `publish 65bea439 (parent 75ba4773)` → `publish f492ef8d (parent 65bea439)` |

**Result: PASS** (exit codes 0, 4, 4, 0). The same scenario is pinned by `TestCompareAndSwap` (8 tests).

## 15. Evidence that a stale CAS cannot move the publication pointer

1. **Git.** The only write to the pointer is a non-force push of a commit whose parent is the downloaded
   ledger commit. After any other publication that commit is not an ancestor of the remote head, so git
   rejects the update. **[TEST]**, **[DEMO]**
2. **No alternative route.** Nothing else writes the ledger: no workflow step, no other module.
   **[TEST]** static scans confirm it. The push is never forced, and a rejection is never retried
   (**[TEST]** spy on the push command).
3. **The state file stays honest.** A rejected writer's state file is byte-identical afterwards, so it
   never claims publication. **[TEST]**
4. **Readers see only the pointer.** After the rejection, a reader resolves and downloads A's digest,
   never B's. **[TEST]**
5. **Validation backstops the push rule.** Even a hand-crafted ledger in which a publication's parent is
   not the pointer at that point fails validation (`ledger_corrupt`), so every reader refuses it.
   **[TEST]** `test_invalid_pointer_states_are_rejected`.
6. **Limit.** A writer with direct push rights could still **force-push** a rewritten but internally
   valid chain. Neither the protocol nor the readers can detect a consistent rewrite. Branch protection
   against force pushes and deletion is therefore a **production prerequisite** (§18). **[NOT VERIFIED]**
   for this repository.

## 16. Performance, storage and operational implications

**Measured locally**, on the user's Windows 11 PC, Python 3.12, a 311 MiB file, during a concurrent
full-suite run:

| Operation | Time |
|---|---|
| SHA-256 | 2.69 s (≈116 MiB/s) |
| local upload + download-verify | 5.88 s |
| each local git process | ≈0.3–3 s on this machine (antivirus/process start-up); the 55-test suite runs ~575 s mostly from git process overhead |

**[NOT VERIFIED]** GitHub-hosted runner timings were not measured.

**Per writer job:**
- **One extra download of the published asset** (upload verification), about one database size.
- One extra hash, two small git operations and one push.
- Upload is unchanged in size.

**Per reader:** one ledger fetch (a small single-file branch) plus a hash.

**Storage:** grows without bound (§12), plus a tiny ledger branch.

**Operational effects:**
- A lost race now **fails the later job**, instead of silently discarding the earlier job's work. Expect
  occasional exit-4 failures when the two concurrency groups overlap.
- The remedy is to re-run the failed job. No manual repair is needed, and nothing is corrupted.

## 17. Files changed and why

| File | Status | Lines | Why |
|---|---|---|---|
| `src/pipeline/db_publication.py` | **new** | 748 | protocol: ledger format, validation, hash chain, git plumbing and CAS, asset stores (gh / local), download, publish, bootstrap, durability integration |
| `scripts/db_publication.py` | **new** | 107 | the single CLI every workflow calls (`download`, `verify-durability`, `publish`, `status`, `bootstrap`), with exit codes 0/2/3/4/1 |
| `tests/scripts/test_td35_scope_b_publication.py` | **new** | 847 | 55 tests (§13) |
| `tests/scripts/test_td35_stage2_run_ledger.py` | modified | +7 / −2 | one superseded Scope A boundary assertion (§13) |
| `.github/workflows/bootstrap_db_publication.yml` | **new** | 79 | operator-only one-time ledger initialization |
| 23 operational workflows | modified | +7…+35 / −16…−57 each | download → verified pointer download; `upload --clobber` → CAS publish; `verify_phases` permissions narrowed; `pipeline`/`populate_events` verify-durability; `pipeline` dashboard gate and summary; `daily` comment |
| `.github/workflows/migrate_db_to_release.yml` | modified | +23 / −71 | retired to a refusing stub |
| `docs/TECHNICAL_DEBT_REGISTER.md` | appended | — | §19 |
| this report | **new** | — | — |

Exact per-workflow numstat (`git diff --numstat`):

| Workflow | + | − |
|---|---|---|
| `archive_articles.yml` | 15 | 27 |
| `backfill_article_entities.yml` | 15 | 27 |
| `build_event_studies.yml` | 15 | 27 |
| `build_research_observations.yml` | 15 | 27 |
| `cache_price_candles.yml` | 15 | 27 |
| `compute_features.yml` | 15 | 22 |
| `daily.yml` | 22 | 57 |
| `evaluate_portfolio_risk.yml` | 7 | 16 |
| `evaluate_signals.yml` | 15 | 18 |
| `fuse_events.yml` | 15 | 27 |
| `generate_signals.yml` | 15 | 18 |
| `migrate_db_to_release.yml` | 23 | 71 |
| `migrate_phase1.yml` | 15 | 27 |
| `monthly_backfill.yml` | 15 | 27 |
| `pipeline.yml` | 35 | 42 |
| `populate_events.yml` | 22 | 27 |
| `predict.yml` | 15 | 18 |
| `rebuild_dashboard.yml` | 7 | 16 |
| `reduce_db_size.yml` | 15 | 27 |
| `run_backtest.yml` | 7 | 16 |
| `run_paper_session.yml` | 15 | 18 |
| `run_trading_loop.yml` | 15 | 18 |
| `train_models.yml` | 15 | 18 |
| `verify_phases.yml` | 11 | 25 |

**Line endings.** `pipeline.yml` and `run_trading_loop.yml` were CRLF in the working tree and stay CRLF;
the others stay LF.

**Not edited** (sha256 unchanged):
- `src/pipeline/run_ledger.py` (`77daa348…`);
- `src/pipeline/fusion_input_gate.py` (`62c511fa…`);
- `scripts/populate_events.py` (`35b2c13a…`);
- `scripts/fuse_events.py` (`b6cea7ba…`);
- every schema module;
- `fusion_timeline`, fingerprint, identity and report-manifest code;
- trading, broker and IBKR code.

## 18. Remaining risks and production prerequisites

**Prerequisites, in order, all [NOT DONE]:**
1. Owner review of this change.
2. Protect `db-publication-ledger`: no force push, no deletion. Optionally restrict who may push. Note
   that `GITHUB_TOKEN` writers need push access.
3. Choose the adoption window and pause the database workflows.
4. Merge.
5. Run `bootstrap_db_publication.yml` once, with the operator-verified digest of the current legacy
   asset.
6. Resume the workflows, then watch the first publications and the first `verify-durability`.
7. Decide asset retention (K or rotation) **before** the 1,000-asset limit (§12).
8. Optionally, a later decision on removing the legacy asset. Not done, and not needed by any reader.

**Order matters.** Merging before step 5 makes every database workflow fail closed (`ledger_missing`).
That is intended — never a silent fallback — but it is an outage until bootstrap.

**Remaining risks:**
- **Force-push or branch deletion** by anyone with push rights could rewrite the pointer history
  consistently (§15.6). Mitigation: step 2.
- **Non-compliant writers** outside this repository (manual `gh release upload`) can add assets, but they
  cannot move the pointer without a ledger push. Someone with write access could still push a crafted but
  valid entry. Integrity, not authenticity, as with the in-database digests.
- **[NOT VERIFIED]** `gh` behaviour on the runner:
  - `release view --json assets --jq` output;
  - upload without `--clobber` of a new name;
  - `--pattern` with a 64-hex name.

  Reasoned from documentation and mocked in tests, not exercised remotely.
- **[NOT VERIFIED]** Pushing a new branch with `GITHUB_TOKEN` from `actions/checkout`'s persisted
  credentials. Expected to work with `contents: write`, which `pipeline.yml` already uses to push `main`.
- **Lost work.** A CAS-rejected job's work is lost — never silently overwritten, but lost until re-run.
  Long jobs (`cache_price_candles`, ~2.5 h) are the most exposed when they overlap a `daily` run.
- **Lost verification.** A durability verification inside a CAS-rejected job is not recorded. The next
  verifier repeats it.
- **Asset-count limit** (§12).
- **Ledger growth.** Validation cost grows linearly with the ledger: about 4 entries a day; negligible for
  years.

## 19. Confirmation: no remote written, no workflow run

| Statement | Status |
|---|---|
| No commit, push, reset, stash, discard, force push or branch switch | **confirmed**: HEAD `f224abc…` and branch unchanged, 0 stashes |
| No remote branch created; `db-publication-ledger` does not exist on `origin` | **confirmed**: every push in this task targeted local bare repositories in temporary directories |
| No release asset uploaded, replaced, deleted or modified | **confirmed**: the real `GhReleaseStore` was only ever driven by a mocked runner; all real uploads went to local directories |
| No GitHub Actions workflow run or dispatched | **confirmed** |
| No production, historical, recovery, D20, T6B, T7, V4 or run #19 database opened; D20 ledger data not read or reused | **confirmed**: the D20 ledger module was not opened either; the hash-chain code is independent |
| No production credentials or secrets used | **confirmed** |
| Trading, paper trading, IBKR, broker or execution code changed | **no**: only the database download/publish steps of two trading workflows changed |
| Stage 3/4, `fusion_timeline`, fingerprint or identity semantics changed | **no** |
| Asset retention K chosen, or deletion implemented | **no** (§12) |

**Network access, disclosed for completeness:**
- Two read-only HTTPS fetches of official documentation: the GitHub "About releases" page and the `gh
  release upload` manual.
- During the final state check, one read-only `git ls-remote origin`. It writes nothing; it listed no
  `db-publication-ledger` ref, and nothing in this report depends on it.

No other remote contact was made.
