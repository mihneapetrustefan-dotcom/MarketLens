# QUANONIC — TD-35 Stage 2: Final Adoption Readiness Review

**Date:** 2026-11-11
**Type:** final read-only adoption-readiness assessment
**Branch:** `fix-historical-retention` (preserved)
**Only repository write:** this report.

Evidence labels:

| Label | Meaning |
|---|---|
| **[CODE]** | static inspection of the current files |
| **[RERUN]** | tests re-executed in this review |
| **[REPORTED]** | results recorded by an earlier implementation task, not re-executed |
| **[LOCAL-GIT]** | demonstrated on local bare git repositories |
| **[EXT]** | external platform behaviour; **[NOT VERIFIED]** unless stated |

This review grants no authorization to merge, deploy, bootstrap or resume anything.

---

## 1. Executive verdict

**CONDITIONALLY READY — SPECIFIC BLOCKERS REMAIN. All remaining blockers are external prerequisites; no
material technical defect was found.**

| Dimension | Status |
|---|---|
| 1. Local code readiness | **Ready.** Scopes A, B and C plus the B-4/B-5 remediation form one consistent fail-closed protocol. B-4 and B-5 are confirmed closed in the current code [CODE]. No new defect was found. |
| 2. Local test evidence | **Strong.** The six focused suites re-ran green in this review (243 OK) [RERUN]. The last full suite was 6,395 OK (skipped=1) [REPORTED]; the code has not changed since that run. |
| 3. External GitHub prerequisites | **Not met:** B-1 (ledger branch protection) and B-2 (runner verification). Local git compare-and-swap (CAS) demonstrations **do not** prove GitHub Actions behaviour. |
| 4. Operational bootstrap readiness | **Not exercised.** B-3 (controlled adoption sequence) is prepared as a runbook (§15) but never executed. |
| 5. Production adoption | **Not performed.** |

**Residual risks the owner may accept without blocking:**
- L-1 and L-2 (theoretical hash-coverage caveats, no demonstrated violation);
- L-3 (false-negative publish reports);
- L-4 and L-5;
- L-7 (historical durable rows without ledger evidence — a check is added to the runbook);
- B-6 (asset retention): an owner decision with a deadline, not a merge blocker.

## 2. Initial and final repository state

| Check | Initial | Final |
|---|---|---|
| Branch | `fix-historical-retention` | `fix-historical-retention` (unchanged) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` | `f224abc5689ae8b99680c19d16064ca80726d767` (unchanged) |
| Stashes | 0 | 0 |
| `git status --porcelain` | 134 entries (98 untracked) | 135: the 134 before, plus this report only |
| Register | `f2872ee993e1…` (5,153 lines) | `f2872ee993e1…` (unchanged) |

**Baseline.** The baseline matches the B-4/B-5 completion record: 134 paths, the same register digest,
and the same hashes for every file that task changed. No file is newer than the B-4/B-5 report.

**Pre-review hashes.** The sha256 of all 138 modified and untracked files were recorded outside the
repository (scratchpad `final_review/hashes_before.txt`) for the §18 comparison.

## 3. What was inspected

**Reports:**

| Report | File |
|---|---|
| Stage 2 Core | `QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md` |
| Scope C | `QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md` |
| manifest-v2 | `QUANONIC_TD35_STAGE2_MANIFEST_V2_IMPLEMENTATION_2026_11_11.md` |
| Scope B | `QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md` |
| integrated review | `QUANONIC_TD35_STAGE2_INTEGRATED_PRE_ADOPTION_REVIEW_2026_11_11.md` |
| B-4/B-5 | `QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md` |
| plan | `QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md` |

The register's TD-35 entries were read too: Core, Scope C, manifest-v2, Scope B, and B-4/B-5 with its
appended correction.

**Modules** [CODE]:

| Area | Files |
|---|---|
| Publication and run ledger | `src/pipeline/db_publication.py` (re-inspected: `verify_durability` `:739–772`, `_check_durability_evidence` `:779–818`, `publish` `:595–631`), `src/pipeline/run_ledger.py`, `src/pipeline/fusion_input_gate.py` |
| Scripts | `scripts/db_publication.py`, `scripts/fuse_events.py`, `scripts/populate_events.py` |
| Schemas | `src/data_access/pipeline_runs_schema.py`, `src/data_access/pipeline_consumption_schema.py`, `src/data_access/event_repository.py` |
| Events | `src/events/content_hash.py`, `src/events/retention.py` |
| Other fusion callers | `src/event_fusion.py` (legacy, used by `run_daily.py`), `scripts/verify_phases.py`, `scripts/recover_historical_corpus.py` |

**Unchanged since the integrated review** (sha256 identical to that review's snapshot):
- `run_ledger.py` (`77daa348…`), `populate_events.py` (`35b2c13a…`), `retention.py` (`e3da1153…`),
  `event_repository.py` (`327a3010…`);
- `populate_events.yml`, `fuse_events.yml`, `daily.yml`;
- `src/fusion/*`, which has no working-tree change.

The Scope A and fusion findings of that review therefore still apply to identical code.

**Workflows:** all 27 files, re-classified from their current steps (§11).

**Tests:** the six focused modules, read and re-run (§12).

## 4. Reconstructed complete Stage 2 protocol

```
download  (db_publication)   resolve pointer: fetch db-publication-ledger, validate whole chain,
                             latest publication entry  ->  download marketlens-<sha>.db  ->  SHA-256
                             ->  atomic replace  ->  state{ledger_commit, sha256, downloaded_at, pending[]}
verify-durability            (pipeline, populate_events; right after download, before any write)
                             file hash == state.sha256 ; survival check of ledger-verified runs ;
                             BEGIN -> Stage 2 rule (_verify_durability) -> admit events -> SAVE state
                             -> COMMIT   (any earlier failure: ROLLBACK, state unchanged)
populate_events  T0          start_run committed alone (after reconcile_runs)
                 T1          ONE transaction: retention deletes, reports + children + links,
                             populate-manifest-v2 (whole events table) + digest-v2 staging, ONE commit
                 T2          confirm_run (own transaction): re-verify -> confirmed | orphaned
fuse_events      gate        prepare_ledger (reconcile with --apply / preview) ; BEGIN ;
                             admit: latest committed v2 run, confirmed-family, whole-set digest
                             (no populate run -> REJECT no_populate_run; legacy bootstrap retired)
                 load        load_reports ; check_loaded (id, fingerprint, hash, completeness)
                 output      record_consumption + persist, ONE commit
publish   (db_publication)   evidence check (B-4, read-only, before upload/push) ; ensure_asset
                             (exists? -> verify ; else upload -> verify) ; one ledger commit =
                             pending events + publication{parent = downloaded sha}, parent commit =
                             state.ledger_commit ; NON-FORCE push ; remote ref == our commit
                             rejection -> exit 4, NOT PUBLISHED ; pointer unchanged
readers                      resolve the new head (as download)
```

## 5. Scope A findings (re-confirmed on unchanged code)

**PASS** [CODE] (the integrated review's §5 tests ran again [RERUN]):
- T0, T1 and T2 are separate transactions.
- One T1 transaction: an explicit `BEGIN` at `populate_events.py:713`, the only commit at `:732`.
- Rollback leaves no accepted state.
- The v2 manifest covers all of `events` (= `load_reports`' selection); `produced ∪ retained` is that
  set.
- Deleted rows are checked absent in all six report tables.
- Fingerprint and content hash are bound per report.
- Retained rows carry KEEP verdicts.
- Recipe dispatch (v1 / v2) is correct.
- v1 is never consumable.
- No backdating.
- Intervening writes cause T1 to fail.
- Retained-only and no-write runs work.

**L-1 / L-2 reassessment — acceptable known limitations, no demonstrated violation:**

**L-1 (child-row order).**
- The content hash sorts evidence and participants; fusion reads `evidence[0]` and the first PRIMARY
  participant.
- Hydration has no `ORDER BY`. The integrated review's `EXPLAIN QUERY PLAN` showed composite-primary-key
  index searches, so rows return in key order, which is content-determined and consistent with the
  sorted hash.
- **A violation would need** a multi-evidence or multi-primary report **and** a query-plan change that
  reorders rows without changing content.
- **Populate-produced reports carry one evidence row.** Only legacy retained rows could be affected,
  and **no** such reordering is demonstrated.
- **Consequence if it ever occurs:** fusion inputs shift without digest detection (`source_category` or
  excerpt from another evidence row).
- **To close:** a test pinning hydration order, or `ORDER BY` in a future versioned change (owner
  decision; identity and recipes unchanged here).

**L-2 (normalization).**
- Floats are rounded to 6 decimals and strings NFC-normalized before hashing.
- Fusion consumes the raw values. Its scoring rounds confidence to 4 decimals (`EventConfidence.score`),
  so sub-1e-6 changes cannot change scores.
- NFC-only string changes are not a realistic tamper or regression vector.
- **Consequence:** negligible. **Accept.**

## 6. Scope C findings

**PASS** [CODE] [RERUN]. The ordering and transaction findings of the integrated review stand on
unchanged structure:
- the gate runs before loading;
- latest committed run, with ambiguity rejection;
- v1 and malformed v2 rejected;
- whole-set re-verification;
- `check_loaded` before fusion work;
- `--limit` is attributed;
- dry run and rejections write nothing canonical;
- consumption and output in one commit;
- `fusion_timeline` unchanged;
- one transaction from verification to persistence.

**Standalone fusion before the first post-adoption populate.** Every path that runs the canonical fusion
gate was re-inventoried [CODE]:

| Caller | Behaviour |
|---|---|
| `fuse_events.yml` (manual dispatch) | rejected `no_populate_run`, exit 3; publish is then skipped (default `success()`) |
| `pipeline.yml` step 3 | follows step 2 populate |
| `scripts/recover_historical_corpus.py` (local recovery tooling) | runs populate before `fuse_events --apply` |
| `scripts/verify_phases.py` | builds a `FusionEngine` **in memory** only (no `persist`, no commit) |
| `run_daily.py` "Event Fusion" | the legacy `src/event_fusion.py` article clustering. It does not read `events` and writes nothing canonical, so it is not a path around the gate |

All fail safely.

## 7. Scope B findings

**PASS locally** [CODE] [RERUN] [LOCAL-GIT]:
- `src/pipeline/db_publication.py` changed only in `verify_durability`, `_check_durability_evidence` and
  the one call in `publish`, compared with the Scope B version.
- `scripts/db_publication.py` is unchanged (`502871d3…`).

**Verified for each Scope B requirement:**
- immutable content-addressed names;
- whole-chain validation;
- a unique pointer;
- CAS based on exactly `state.ledger_commit`;
- non-force push only;
- stale publishers rejected;
- upload ≠ publication;
- exact-asset digest verification;
- no legacy fallback;
- asset integrity separate from run durability;
- B-4 events in the same CAS commit as the publication;
- B-5 independent of any database-local history;
- no swallowed CAS failure;
- the shared CLI used everywhere;
- the retired migration cannot write;
- minimal permissions;
- unchanged schedules and concurrency.

**NOT VERIFIED:** every behaviour of GitHub's remote and runners (B-2).

## 8. B-4 and B-5 revalidation

**B-4 — CLOSED in code** [CODE] [RERUN]:

| # | Check | Evidence |
|---|---|---|
| 1 | SQLite changes inside the intended transaction | `run_ledger._begin_own_transaction` (`:739`) → `_verify_durability` (`:740`), the unchanged Stage 2 body |
| 2 | events admitted and saved before the commit | trial admission, then `write_state` (`:762`), then `conn.commit()` (`:765`) |
| 3 | failure before commit → rollback, prior state kept | outer `except BaseException` → `rollback` (`:771`); `write_state` is not reached, or the state is unchanged. Tests 1, 2, 3a |
| 4 | commit error → no evidence without state | `write_state(previous_state)` (`:767`) withdraws the events; then rollback. Test 3b. If the withdrawal itself failed, `publish` raises `durability_evidence_mismatch` |
| 5 | interruption after commit → caught at publish | test 4 (`CommitThenFail`): `durability_evidence_missing`, nothing uploaded or pushed |
| 6 | check runs before upload and push | `publish:602` precedes `ensure_asset` (`:604`) and `git.push` (`:617`) |
| 7 | both directions checked | new durable rows (`durable_at ≥ downloaded_at`) need evidence (`:806–813`); pending `verified_run` needs a matching durable row (`:814–818`) |
| 8 | `pipeline.yml` refuses publication after a failed verify | publish `if: always() && steps.verify_durability.outcome == 'success'`; the verify step is not `continue-on-error` |
| 9 | unrelated stage failures still publish | stages `s01`–`s16` remain `continue-on-error`; `always()` kept |
| 10 | dashboard | `Commit the rebuilt dashboard` requires `steps.publish.outcome == 'success'` |
| 11 | `populate_events.yml` | publish has no `if:` (default `success()`), so it is skipped after a failed verify |
| 12 | CAS rejection | the pointer and the previous database stay current (test 8) |
| 13 | fresh job retry | test 9 |

**The tests exercise the current implementation.** `tests/scripts/test_td35_b4_b5_remediation.py`
imports `src.pipeline.db_publication` directly and re-ran green here. The pre-fix detection run (5 of 11
fail on the old copy) was a separate script outside the repository [REPORTED].

**Residual: historical durable rows without ledger evidence (L-7) — NOT fixed; partially contained:**
- **Inside a protocol job: contained.** A `durable` row created after the job's download, including by
  the manual `populate_events --assert-published-download` path (`populate_events.py:522, :646`, passed
  by no workflow), is refused at publish (`durability_evidence_missing`). That is the effect of the
  evidence check, though it was not designed for this path.
- **Not contained.** A `durable` row whose `durable_at` **predates** the job's download and has no
  ledger evidence is republished unchanged. Such rows could exist only if Stage 2 durability ran before
  adoption, through the manual flag or through local testing on the production database.
  - Stage 2 was never deployed, so the production database most likely has no run tables at all.
  - **[NOT VERIFIED]** That is an inference; production was not accessed.
- **Consequence if present:** a durable claim with no external evidence, which later revocation checks
  would not cover.
- **Evidence needed:** the operator's read-only inspection of the final legacy database during
  bootstrap (runbook step 6). It should check whether `pipeline_runs` exists and whether any row has
  `state='durable'`.

**B-5 — CLOSED in code** [CODE] [RERUN]:

| # | Check | Evidence |
|---|---|---|
| 1 | no admission path | `admit` rejects when no populate run exists (`fusion_input_gate.py:314–320`); the only `AdmittedInput` construction is the attributed one (`:367`) |
| 2–4 | missing, empty or no-populate run tables | tests B-5 1, 2, 3 |
| 5 | v1 auditable, not consumable | `verify_committed` v1 dispatch is unchanged; gate `manifest_v1_incomplete` (test 4) |
| 6 | unconfirmed runs | test 5 (`failed`, `orphaned`, `started`, `superseded_unconfirmed`) |
| 7 | restored database | test 6; repeated publication through local CAS (test 7) |
| 8 | no CLI, environment or workflow route | `fuse_events` arguments: `--db`, `--limit`, `--max-db-mb`, `--apply`, `--identity-scheme`. No `os.environ`/`getenv` in the gate or `fuse_events`. No `legacy_unattributed` in `fuse_events.yml`/`pipeline.yml`. Test 10 |
| 9 | `AdmittedInput` requires attribution | `__post_init__` (`:127`) raises without `consumed_run_id`/`consumed_digest`, or with `bootstrap` |
| 10 | valid v2 consumption works | test 8; Scope C and manifest-v2 suites |
| 11 | rejected before loading | `assert_rejected` asserts that `load_reports`/`process_batch`/`persist` were not called |
| 12 | schema compatibility | `pipeline_run_consumption`'s CHECK still accepts the legacy row form (`pipeline_consumption_schema.py:56–58`, unchanged `a86895aa…`). `record_consumption` always writes `bootstrap = 0` with a run and a digest |

## 9. Integrated invariant matrix

| Invariant | Result | Evidence | Remaining qualification |
|---|---|---|---|
| Complete report provenance | **PARTIAL** | v2 whole-set manifest + digest; gate re-verification; `check_loaded` [CODE] [RERUN] | L-1 (order relies on the query plan), L-2 (normalization). No violation demonstrated. Consequence: theoretical undetected input shift. To close: a hydration-order test or a future versioned `ORDER BY` |
| Exact database version identified | **PASS** | pointer digest + state file; run → staged digest; consumption → run [CODE] | the run → asset link exists only via `verified_run` (informational) |
| No stale publisher advances the pointer | **NOT VERIFIED** (remote) | **PASS** locally: CAS tests, two-writer demo [LOCAL-GIT] | needs B-1 (no force push, no deletion) and B-2 (runner push and rejection behaviour) |
| No unconfirmed run is consumed | **PASS** | gate state rule; tests [RERUN] | — |
| No unattributed report is fused | **PASS** | v2 whole set; `check_loaded`; B-5 retirement [RERUN] | — |
| No false durable state can be published | **PASS** for transitions made under the protocol | B-4 ordering + publish check + workflow guard [RERUN] | L-7: pre-adoption durable rows without evidence would be republished. Runbook step 6 checks for them |
| No false publication success | **PASS** | success only after the push is accepted and the remote ref is confirmed [RERUN] | L-3: false *failures* are possible (a push timeout after success; a later fast-forward before the post-check; `[remote rejected]` labelled CAS) |
| Rejected operations do not alter published state | **PASS** | CAS rejection leaves only an unreferenced asset; gate and B-4 rejections write nothing published [RERUN] | — |
| Retry preserves lineage | **PASS** | retry = a new job from the current pointer; tests [RERUN] | — |
| Legacy bootstrap cannot reopen | **PASS** | B-5 code and tests [RERUN] | — |
| T1 remains atomic | **PASS** | unchanged code; tests [RERUN] | — |
| Fusion and `fusion_timeline` preserved | **PASS** | `persist`, `src/fusion/*` unchanged; twin-database tests [RERUN] | — |
| All operational workflows use the protocol | **PASS** in the repository | fresh inventory (§11); static tests [RERUN] | **NOT VERIFIED** for tools outside the repository (owner inventory) |
| Bootstrap procedure is operationally safe | **NOT VERIFIED** | bootstrap code and guards tested [LOCAL-GIT]; runbook §15 | never executed on GitHub; depends on B-1, B-2, B-3 |

## 10. Remaining failure scenarios

Each scenario's behaviour was traced or tested in the integrated review and the B-4/B-5 task.

| Scenario | Current behaviour | Tested | Residual |
|---|---|---|---|
| T1 fails after deletions | full rollback | yes | — |
| T2 interrupted | reconciled later | yes | — |
| report inserted or changed before fusion | `digest_mismatch` | yes | L-1/L-2 |
| two publishers, same head | one wins, the other gets exit 4 | yes (local) | B-1/B-2 |
| transport timeout after a successful push | identical re-push succeeds; if all attempts fail, `push_failed` although published | no | L-3 false failure |
| missing or corrupt ledger | readers exit 3 | yes | outage until repaired |
| corrupt asset | `digest_mismatch`, destination untouched | yes | — |
| verification fails mid-way | rollback; publish skipped or refused | yes (B-4) | — |
| verified run lost later | `durability_revoked` in the Git ledger | yes | — |
| ledger branch deleted or force-pushed | deletion → all jobs exit 3; a **valid truncation is accepted** | deletion: yes | **B-1** |
| database still v1, or no runs, at activation | `manifest_v1_incomplete` / `no_populate_run` | yes | the first fusion must follow populate |
| workflow during the merge/bootstrap transition | fails closed (`ledger_missing`); an old-definition writer after the snapshot = lost update | static | **B-3** |
| long writer overlaps daily | exit 4, work discarded (not overwritten) | yes (CAS) | L-5: schedule long jobs in the 21:15 → 13:00 UTC gap |
| out-of-repository tool uses the legacy asset | ignored by readers | n/a | owner inventory |
| release reaches 1,000 assets | publish fails closed (expected) | no | **B-6** |

## 11. Repository-wide reader/writer inventory (re-derived from current files)

Classified by the steps each workflow actually runs [CODE], not by the prior report:

| Role | Count | Workflows | Notes |
|---|---|---|---|
| writer (download + publish) | **19** | `archive_articles`, `backfill_article_entities`, `build_event_studies`, `build_research_observations`, `cache_price_candles`, `compute_features`, `daily` (scheduled), `evaluate_signals`, `fuse_events`, `generate_signals`, `migrate_phase1`, `monthly_backfill`, `pipeline` (scheduled; verify + guarded publish), `populate_events` (verify + default-`success()` publish), `predict`, `reduce_db_size`, `run_paper_session`, `run_trading_loop`, `train_models` | all `contents: write`. `run_paper_session`/`run_trading_loop` publish only `if: inputs.persist == true && inputs.dry_run == false`, the condition their former upload steps had |
| reader (download only) | **4** | `evaluate_portfolio_risk`, `run_backtest`, `verify_phases` (`contents: read`); `rebuild_dashboard` (`contents: write` for its `docs/` commit) | — |
| bootstrap | 1 | `bootstrap_db_publication` | the only remaining `gh release` call, an explicit legacy read; `workflow_dispatch` only |
| retired | 1 | `migrate_db_to_release` | `contents: read`, refuses |
| unrelated | 2 | `tests`, `test_email` | — |

**Other observations:**
- **Schedules.** Only `daily.yml` and `pipeline.yml` are scheduled; every other workflow is dispatched.
- **Non-workflow code.** No release operation exists outside `db_publication.py`. Local scripts use the
  local path `data/marketlens.db`. Recovery tooling points at protected local backups (not opened).
  [RERUN] static scan test.

## 12. Test evidence and limitations

**Re-run in this review [RERUN]:**
- **Command:**
  `PYTHONDONTWRITEBYTECODE=1 python -B -m unittest -v tests.scripts.test_td35_stage2_run_ledger tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_td35_manifest_v2 tests.scripts.test_td35_scope_b_publication tests.scripts.test_event_retention tests.scripts.test_td35_b4_b5_remediation`
- **Fixtures.** Disposable temporary directories, local bare git repositories and a mocked release.
  Bytecode writing was disabled; 0 new `.pyc` files were found afterwards.
- **Result:** **Ran 243 tests in 430.518s — OK**, exit 0.

**Composition of the 243**, verified per module from the verbose log:

| Module | Tests |
|---|---|
| `test_td35_stage2_run_ledger` | 35 |
| `test_td35_scope_c_fusion_gate` | 36 |
| `test_td35_manifest_v2` | 43 |
| `test_td35_scope_b_publication` | 55 |
| `test_event_retention` | 51 |
| `test_td35_b4_b5_remediation` | 23 |

This matches the B-4/B-5 report's 243.

**Reported, not re-run [REPORTED]:**
- Full suite after B-4/B-5: **6,395 OK (skipped=1)**, exit 0.
- **Not repeated**, because every source, test and workflow file is byte-identical to that run (the 138
  hashes are unchanged).
- Earlier full runs, for the record: 6,317 (manifest-v2) and 6,372 (Scope B).

**Static code inspection [CODE].** §5–§8 and §11.

**Local git demonstrations [LOCAL-GIT]:**
- the Scope B two-writer CLI demonstration;
- the compare-and-swap (CAS) and bootstrap tests on bare repositories;
- the B-5 repeated-publication test.

**External behaviour, NOT VERIFIED [EXT]:**
- every GitHub runner, token, ruleset and release-asset behaviour (B-1, B-2);
- production database content (the L-7 check).

**Limits of the evidence:**
- Tests prove the local contract and integration on this snapshot, not GitHub behaviour.
- No test pins the hydration order (L-1).
- No test covers L-3 transport false negatives or a force-pushed truncation (which needs B-1).

## 13. External prerequisites

**B-1 — branch protection.** Hard blocker before merge. Proposed minimum ruleset (owner-configured; **not
configured here**):
- Target the ref `refs/heads/db-publication-ledger`. A ruleset can name a branch pattern before the
  branch exists [EXT].
- Enable **"Block force pushes"** (non-fast-forward) and **"Restrict deletions"**.
- **Do not** require pull requests, status checks, signed commits or linear-history merges. Each would
  stop the workflow token's direct pushes.
- **Optional: "unauthorized writes".** Restrict updates to the Actions bot, with the repository
  administrator as the bypass. **[NOT VERIFIED]** whether a `GITHUB_TOKEN` push satisfies a
  restricted-updates rule with that bypass; that must be part of B-2.
- **Effect without B-1:** a force-pushed **valid but truncated** ledger is accepted by readers (a silent
  rollback), and deleting the branch stops every job.

**B-2 — runner verification runbook.** Hard blocker before merge. Run on a **disposable** repository
with copies of `scripts/db_publication.py`, `src/pipeline/db_publication.py` and one minimal writer and
reader workflow. **Not performed.**

| # | Check | Pass criterion |
|---|---|---|
| 1 | dispatch the bootstrap with a small SQLite file and its sha256 | branch created by `GITHUB_TOKEN`; `status` shows the digest |
| 2 | reader workflow (`contents: read`) | fetches the ledger, downloads by exact name, verifies the digest |
| 3 | writer workflow | uploads `marketlens-<sha>.db` without `--clobber`; download-back verified; ledger pushed |
| 4 | asset listing at scale (≥150 small assets) | `gh release view --json assets` lists every name; `gh release download --pattern <64-hex name>` finds one |
| 5 | identical-name re-upload | the existing asset is accepted (exists → hash), never replaced |
| 6 | two concurrent writers from one head (two dispatches, ≥ the same time window) | one exit 0, the other exit 4; pointer = winner |
| 7 | apply the B-1 ruleset, then repeat 3 and 6 | token pushes still succeed; force push and deletion refused |
| 8 | tamper the asset; corrupt the ledger | readers exit 3; destination untouched |
| 9 | checkout defaults | the ledger fetch and push work with `actions/checkout@v4` persisted credentials and a shallow clone |

**B-3 — adoption order.** Hard blocker for bootstrap and resume. See §15.

**B-6 — asset retention.**
- No automated deletion exists, and **K is not selected**.
- The ~8–11-month horizon to [EXT] 1,000 assets per release is an **estimate** (about 3–4 publications a
  day).
- Automatic cleanup is unsafe until it preserves the pointer's asset, every asset referenced by a
  `publication`, `verified_run` or `durability_revoked` entry needed for audit, and assets in use by
  running jobs.
- **Recommended owner decision deadline:** within **90 days of adoption**, or before the release holds
  **600** content-addressed assets, whichever comes first. Monitoring from adoption (asset count per
  release) is recommended.

**Out-of-repository readers and tools.** The repository scan cannot prove that personal tools, notebooks
or other systems no longer read the legacy `db-latest/marketlens.db` or upload to it.
- **Owner-side action:** inventory them and stop any uploader before bootstrap.
- After bootstrap such a tool reads a **frozen** legacy asset, and its uploads are ignored by every
  reader.

## 14. Adoption decision table

| Item | Before merge? | Before bootstrap? | Before resuming workflows? | Owner / action | Class |
|---|---|---|---|---|---|
| B-1 branch protection | **yes** | yes | yes | owner configures the §13 ruleset, then verifies it (B-2 #7) | hard safety blocker |
| B-2 runner verification | **yes** | yes | yes | owner runs the §13 runbook on a disposable repository | hard safety blocker |
| B-3 controlled sequence | — | **yes** (steps 1–9) | **yes** (steps 10–13) | owner/operator follows §15 | hard operational blocker |
| B-4 / B-5 closure | closed in code; owner accepts this review | — | monitor the first verification (step 14) | owner sign-off | resolved |
| B-6 retention decision | no | no | no; **deadline** within 90 days or 600 assets | owner decides K or rotation | operational decision |
| L-1 / L-2 | no | no | no | owner accepts as residual; optional hardening task | acceptable residual |
| L-3 false-negative publish reports | no | no | no | operator: on exit 3/4 check `status` before re-running | acceptable residual |
| L-5 long jobs vs daily | no | no | advisable | schedule long manual writers in the 21:15 → 13:00 UTC gap | operational guidance |
| L-7 manual durability path and historical durable rows | no | **check** (step 6: no `durable` rows without evidence in the legacy database) | — | operator, read-only check | residual with a check |
| out-of-repository legacy users | no | **yes** (stop uploaders) | — | owner inventory | operational blocker |

## 15. Exact controlled adoption runbook

**Prepared only. No step was performed.**

1. **Configure** the B-1 ruleset on `db-publication-ledger`. Verify that a force push and a deletion are
   refused, and that the token can push (B-2 #7).
2. **Complete** the B-2 runbook on a disposable repository and record its results.
3. **Decide** the remaining residuals (§14) and sign off B-4/B-5.
4. **Pause** database workflows: disable `daily.yml` and `pipeline.yml` (the only scheduled ones) and
   freeze manual dispatches of all 19 writers.
5. **Drain:** wait until **no** run of any database workflow is queued or in progress. A run started on
   the **old** definition still uploads the legacy asset with `--clobber`. Stop out-of-repository
   uploaders.
6. **Inspect** the final legacy `db-latest/marketlens.db` after the last legacy write, read-only, out of
   band:
   - integrity (`PRAGMA integrity_check`);
   - whether `pipeline_runs` exists;
   - whether any row has `state='durable'` (L-7). If so, stop and decide.
7. **Calculate** its SHA-256 twice, independently (two tools or two machines), and record it.
8. **Merge** the reviewed implementation under change control. With workflows disabled, no run starts.
9. **Bootstrap:** dispatch `bootstrap_db_publication.yml` with `BOOTSTRAP` and the exact digest. A
   dispatched workflow runs while the others remain disabled. It refuses a wrong digest or an existing
   branch.
10. **Verify:** `db_publication.py status` (read-only) shows the bootstrap digest. Download the asset and
    re-check its SHA-256.
11. **Controlled runs:** one writer (e.g. `populate_events.yml`) and one reader (e.g. `run_backtest.yml`).
12. **Confirm** the writer's publication: exit 0, parent = the bootstrap digest, and a later reader
    downloads the new digest. Optionally run `pipeline.yml` manually once, to see `verify-durability`
    and fusion after populate.
13. **Resume:** re-enable `daily.yml` and `pipeline.yml`, and allow dispatches.
14. **Monitor:**
    - the first scheduled publications (exit codes 0/4);
    - the first `verified_run` in the ledger after a second pipeline run;
    - the asset count;
    - any exit-3 `no_populate_run` from a standalone fusion.

**Ordering errors that cause an outage or a lost update:**

| Error | Effect |
|---|---|
| merge (8) with workflows enabled, before bootstrap (9) | every scheduled run fails `ledger_missing`: an **outage** |
| bootstrap (9) before draining (5), or from a database read before the last legacy write (6) | later legacy uploads are invisible to the new protocol: a **lost update** |
| bootstrap with an unverified or stale digest | the wrong starting database: a lost update, or a refusal |
| resume (13) before verifying token pushes (1–2, 10–12) | every publication fails: an outage, misreported as CAS (L-3) |
| skipping B-1 | a force-pushed rewrite is undetectable |
| dispatching standalone `fuse_events.yml` before the first post-adoption populate | rejected (exit 3), as intended. Not an outage, but expected noise |
| leaving an external uploader running | its writes are lost |

## 16. Asset-retention implications

- **Growth:** about 3–4 assets a day at 133–311 MB each. Total release size has no limit [EXT]; the
  binding constraint is 1,000 assets per release [EXT] (~8–11 months, an estimate).
- **At the limit,** uploads fail, publishing fails closed and all writers stop. That is an availability
  event, not data loss.
- **A safe policy must preserve:**
  - the current pointer's asset;
  - every asset referenced by `verified_run` or `durability_revoked`;
  - the audit history the owner wants;
  - a grace period longer than the longest job;
  - a record of each deletion.
- **Release rotation** needs a ledger format change (`release_tag` is fixed in v1).
- **No K is chosen here.**

## 17. Residual risks and owner decisions

**Owner decisions:**
1. Configure B-1 and run B-2.
2. Sign off B-4/B-5 closure.
3. Accept L-1, L-2, L-3 and L-5 as residuals, or request the optional hardening task (hydration-order
   test or `ORDER BY` in a future version; an ancestry-based post-push check; a distinct
   `[remote rejected]` reason).
4. Approve the runbook (§15), including the L-7 check at step 6.
5. Decide B-6 by the deadline.
6. Inventory out-of-repository tools.

**Register.** No correction is needed beyond the one already appended. **Recommendation, not written
(the register is read-only in this task):** after adoption, record the outcome of B-1, B-2 and B-3 and the
B-6 decision as their own dated entries.

## 18. Final safeguards and no-production confirmation

Verified at completion [FACT]:

| Statement | Status |
|---|---|
| Branch and HEAD unchanged | **confirmed**: `fix-historical-retention`, `f224abc5689ae8b99680c19d16064ca80726d767` |
| All previous tracked and untracked files preserved | **confirmed**: the sha256 of all 138 modified/untracked files are identical before and after |
| Only one new report | **confirmed**: `git status --porcelain` differs from the start only by this file |
| No source, test, workflow, schema, configuration or register file modified | **confirmed**: register `f2872ee993e1…` (5,153 lines) unchanged |
| No temporary file in the repository | **confirmed**: bytecode disabled, 0 new `.pyc`; scratch files only in the session scratchpad |
| No remote operation or write; no workflow run; no bootstrap | **confirmed** |
| No production or protected (D20, T6B, T7, V4, run #19, historical, recovery) database accessed; no D20 ledger access | **confirmed** |
| No commit, push, reset, stash, discard, cleanup or branch switch | **confirmed** (0 stashes) |
| No trading, IBKR, broker or execution operation; no Stage 3/4 work; no recipe, identity or retention change | **confirmed** |
