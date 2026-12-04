# Operations and runbooks

> Practical procedures. **Every runbook states its class:**
> **READ-ONLY** (changes nothing anywhere) · **LOCAL-WRITE** (writes local files only) ·
> **REMOTE-WRITE** (writes to GitHub or another remote) · **PRODUCTION-AFFECTING** (changes what
> scheduled workflows read or publish). Anything REMOTE-WRITE or PRODUCTION-AFFECTING requires the
> owner's explicit instruction. Commands are taken from current CLIs; `<copy.db>` is a disposable
> copy, never a protected file. Paths use `<project>`.

## R1. Run an authorized local script — LOCAL-WRITE (on a copy only)

> M02 (implemented locally, not deployed): `--db` is now **required** by every script (no default);
> a path named like a protected file (`.../data/marketlens.db`, `.../data/capture/...`,
> `.../research/protected_tests/...`, `.../docs/recovery/...`, `*MarketLensRecovery*`) is refused with
> exit 2 unless `--allow-protected-db` is passed; a dry run opens the file `mode=ro` and works on an
> in-memory copy, so it writes nothing. See R12.

1. Make a disposable database copy **that is not protected** (e.g. a synthetic fixture or a
   database you created). Do **not** copy `data/marketlens.db` or the corpus for this purpose.
2. Dry run first (default): `.\.venv\Scripts\python.exe scripts\<stage>.py --db <copy.db>`.
3. Only then `--apply`. Scripts that hit providers (`cache_price_candles.py`) use network and quota;
   `--dry-run` exists for that script.
4. Record what ran and its output in the relevant report or the register (append-only).

## R2. Check pipeline state — READ-ONLY (remote read)

* GitHub Actions run list and logs: the Actions tab, or `gh run list` / `gh run view --log` with an
  authenticated GitHub CLI. Reading logs needs a credential (TD-24, resolved 2026-11-02 with a token
  in the user environment). [REPORTED]
* The research pipeline's final "Report what actually ran" step lists stage outcomes; a partial run
  must not be read as green.
* Local repository state: `git --no-optional-locks status --porcelain`, `git --no-optional-locks log -1`.

## R3. Inspect logs — READ-ONLY

| Log | Location |
|---|---|
| Workflow logs | GitHub Actions (remote) |
| Capture | `data/capture/logs/capture.log`, `supervisor.log`, `child-stderr.log`; `data/capture/supervisor.json` |
| Capture status | `scripts\capture_status.py --json` (exit 0 OK, 1 attention, 2 not running, 3 manual attention, 4 safety) — reads the capture store |
| Capture history | `scripts\capture_report.py [--acceptance] [--json]` |
| Daily pipeline | `run_daily.py` stdout in the workflow log; `_safe_stage` warnings mark degraded stages |

When diagnosing capture, do not trust `supervisor.json` `state` alone; check
`capture_instances.auth_state` and the latest bar. [REPORTED: project memory]

## R4. Database download, status and publication

| Operation | Command | Class |
|---|---|---|
| Show the published pointer | `python scripts\db_publication.py status --repo <owner>/MarketLens` | READ-ONLY (remote read; local protocol only after bootstrap) |
| Download the published DB to a new file | `python scripts\db_publication.py download --repo <owner>/MarketLens --db <new-file.db> --state <state.json>` | LOCAL-WRITE (remote read) |
| Publish | `db_publication.py publish …` | **REMOTE-WRITE, PRODUCTION-AFFECTING** — workflows only |
| Bootstrap the ledger | `bootstrap_db_publication.yml` | **REMOTE-WRITE, PRODUCTION-AFFECTING** — operator, once, after B-1/B-2, per B-3 |

Exit codes: 0 success, 2 usage, 3 refused (fail closed), 4 compare-and-swap rejected (not
published), 1 unexpected. There is no flag that skips verification or forces a push. The committed
workflows still use the legacy `gh release download/upload --clobber`; the protocol above is local
code until adopted ([DEPLOYMENT_AND_RELEASE_GOVERNANCE.md](DEPLOYMENT_AND_RELEASE_GOVERNANCE.md)).
A downloaded production database contains protected D20 data; treat it as protected.

## R5. Archive integrity — READ-ONLY

* Archives: `data/archives/articles_YYYY-MM.jsonl.gz`, git-tracked. Integrity of a file:
  `git --no-optional-locks status -- data/archives` (no change expected) and
  `python -c "import glob,gzip; print({p: sum(1 for _ in gzip.open(p,'rt',encoding='utf-8')) for p in sorted(glob.glob('data/archives/*.jsonl.gz'))})"`
  (decompresses in memory and prints line counts; writes nothing; the glob is expanded by Python,
  so it works in PowerShell too).
* Archive writes happen only in `archive_old_articles.py` (daily workflow); never edit an archive.

## R6. Research artifact preservation — READ-ONLY (metadata) / owner-controlled copies

* Verify presence and size of protected artifacts with metadata only (`Get-Item`), never by opening
  or hashing them as part of routine work. When an owner asks for hash comparison, the owner runs
  `Get-FileHash` themselves.
* Keep the TD-20 evidence (T6B, T7, run #19 backup) on the machine where it lives; it was not
  transferred to the current laptop. Any copy is an owner decision.
* The corpus v2 rebuild (`recover_historical_corpus.py --run` then `freeze_research_handoff.py --freeze`)
  writes `data/marketlens_corpus_v2.db` — **LOCAL-WRITE over a protected artifact; owner only.**

## R7. Environment reconstruction — LOCAL-WRITE

Follow [DEVELOPER_SETUP_AND_ENVIRONMENT.md §3](DEVELOPER_SETUP_AND_ENVIRONMENT.md#3-virtual-environment).
Do not copy `.venv` between machines. Installing packages contacts PyPI. Do not run the full test
suite afterwards on a machine with protected data ([TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md)).

## R8. Local recovery — LOCAL-WRITE

| Situation | Procedure |
|---|---|
| Working tree damaged | The working tree is the only copy of 190 uncommitted changes. Restore from the migration copy/backup, not from GitHub (GitHub lacks them). Do not re-clone and re-apply. |
| Need a fresh research database | Download the published DB into a **new** file (R4), or run the pipeline on a copy. |
| Stale-writer rejection (exit 4) | Nothing was published; the next run starts from the current pointer. Do not force. |
| Fusion gate rejection (exit 3) | Fusion wrote nothing; fix or re-run the populate stage so a confirmed v2 run exists. |

## R9. Safe shutdown — LOCAL-WRITE

1. Capture (if registered): `powershell -ExecutionPolicy Bypass -File deploy\windows\capture_task.ps1 status`
   (READ-ONLY), then `… stop` (writes a STOP file and stops the task). `remove` unregisters it.
   Never run capture on two machines at once (they compete for the IBKR session).
2. Close the IBKR gateway and any session runner.
3. Confirm no local process writes the databases; then close editors and Claude sessions.

## R10. Troubleshooting

| Symptom | Known cause | Reference |
|---|---|---|
| Database upload 404 / lost update | two workflows in different concurrency groups using `--clobber` | TD-19, Scope B |
| `data/marketlens.db` exceeds 100 MB | size limit | `reduce_db_size.yml` / `reduce_database_size.py` |
| SPY minute data HTTP 403 | Polygon tier | TD-25 |
| All signals suppressed `stale_prediction` | pipeline not run within 7 days | `pipeline.yml` header |
| Capture `WAITING_FOR_AUTH` / `auth_failed` | gateway not logged in | project memory, `capture_status.py` |
| Capture latched `MANUAL_ATTENTION` | supervisor ownership defect (fixed 2026-10-30, uncommitted) | `capture_supervisor.py --clear-attention` (LOCAL-WRITE) |
| Model trains but no predictions in production | no `ACTIVE` model; pipeline uses `--experimental` | [MODELING_AND_EVALUATION.md](MODELING_AND_EVALUATION.md) |
| Observations orphaned from canonical events | canonical-id churn | TD-20 / TD-27 |

## R11. Never do (any class)

Open or hash protected databases or the ledger · run the unrestricted test suite here · set
`MARKETLENS_ALLOW_REAL_ORDERS` / `IBKR_PAPER_ORDERING_ENABLED` / `IBKR_ENVIRONMENT=live` · enable
`QUANT_PIT_PATH` · dispatch workflows · commit or push without the owner · connect to a broker.

## R12. M02 command-line changes (2026-11-18/19)

**Status: implemented locally, uncommitted, not deployed.** Verification: static checks and the owner-authorised restricted copy-run of the M02 test modules only (Option B); results in [`docs/quanonic/missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md`](missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md). Nothing here has run against IBKR, a gateway or a real database.

| Command | Before | After (M02) |
|---|---|---|
| every stage script, `build_dashboard.py`, the execution/trading CLIs | `--db` defaulted to `data/marketlens.db` | `--db` required; protected paths need `--allow-protected-db` |
| `run_daily.py`, `run_weekly_backfill.py` | hard-coded `data/marketlens.db` | `--db` required |
| `archive_old_articles.py`, `reduce_database_size.py`, `migrate_registries_to_canonical.py` | optional positional DB | required positional DB (+ `--allow-protected-db`) |
| `db_publication.py` | `--db` defaulted | `--db` required except `status`; `publish` refuses a DB with mock execution history |
| `compute_features.py` | archive derived from `dirname(--db)/archives` | `--archive-dir` required and must exist |
| capture scripts | default `data/capture/intraday_capture.db` | `--db` required + `--allow-protected-db`; `deploy/windows/capture_task.ps1` passes both |
| `audit_research_integrity.py`, `check_d20_readiness.py` | `--ledger` defaulted to the real ledger | `--ledger` required |
| real-ledger checks | inside unittest | owner-run `scripts/audit_protected_ledger.py --ledger <path>` |
| `run_ibkr.py`, `run_execution.py` `--dry-run` | could submit and write | `mode=ro`, no repository, no DDL; exclusive with `--submit`/`--reconcile`/`--resolve-unknown` (`--kill-switch`) |
| `run_ibkr.py --allow-paper-orders` | opened the environment gate | real gateway: needs `IBKR_PAPER_ORDERING_ENABLED` too |
| `run_trading_loop.py` | dry-run cycles wrote rows | dry-run cycles on a read-only in-memory copy; new `--release-loss-limit --reason` |
| `run_paper_session.py`, `run_backtest.py`, `evaluate_portfolio_risk.py`, `run_session.py`, `run_market_data.py`, `run_operations.py` `--dry-run` | wrote rows | read-only in-memory copy |
| new env `IBKR_CAPTURE_PORT` | — | the port designated for capture; the order path refuses it |
| `run_ibkr.py --as-of` | could time a submission | refused together with `--submit` (age, expiry, loss limit and lease use the wall clock) |
| `run_trading_loop.py --accept-broker-positions` | wrote even under the default dry run | needs `--no-dry-run` |
| `--allow-protected-db` | — | admits the two canonical databases only; recovery artifacts need the historical builders (which name that category), the capture store needs a capture script, the ledger is never a database |
| a real loop stack on a database with mock execution history | adopted and resolved the mock orders | refused before anything is restored (`REFUSED`, exit 2) |

Workflows pass `--db data/marketlens.db --allow-protected-db` explicitly (the CI working copy), take every
dispatch input through `env:` into bash arrays (no `eval`), `tests.yml` runs with
`MARKETLENS_TEST_HERMETIC=1`, `permissions: contents: read` and removes `research/protected_tests/` from the
throwaway workspace first, and `verify_phases.yml` no longer runs any test after its database download.
`compute_features` in CI now needs `data/archives` to exist in the checkout (fails closed otherwise).

## R13. Data-health report — READ-ONLY (on a copy)

**Status: implemented locally, committed only locally, not deployed.** Verification: hermetic test modules run in a disposable copy (`TESTED`) and static checks; results in [`docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md`](missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md). Nothing here ran against a real or protected database, a broker or the network, and no workflow selects a new version.

`scripts/data_health_report.py` inspects one database and writes `data_health_<UTC>.json` and `.md` into
`--out`. It opens the database through the M02 guard read-only (`mode=ro` + `PRAGMA query_only`), never writes,
never creates a table, view or index, and reports a missing table as "absent". The database file is
byte-identical after a run (tested).

Safe usage (owner, local):

1. Copy the database you want to inspect to a disposable location **outside** `data/` (never the protected
   snapshot itself; the guard refuses protected names, and always under `MARKETLENS_TEST_HERMETIC=1`).
2. `python scripts/data_health_report.py --db <path of the copy> --out <report folder>`
3. Read the `.md`; the `.json` holds every number. Exit 0 = report written; 1 = a section could not be computed
   (still written, listed under "Errors"); 2 = refused by the guard or bad arguments.

It covers: orphans for every QB-188 relation, daily price gaps (> `PRICE_GAP_CALENDAR_DAYS`), studied instruments
without daily bars, open price vintages (SPY flagged), failed/forbidden price and news fetches, NULL
`events.ingestion_time`, duplicate contradiction groups, fusion review cases, the PENDING outcome backlog by
method version, UNKNOWN attributions on non-settled outcomes, mock execution rows, unique-index readiness
(QB-193/QB-241) and per-source article counts with URL-less refusals. No threshold fails the run in M03; wiring it
into a workflow and any gating are Mission M04 (owner question O-M03-8).

### M03 command-line changes

| Command | Change |
|---|---|
| `scripts/migrate_unique_indexes.py --db <copy> [--apply]` | NEW. Without `--apply`: read-only readiness report. With `--apply`: counts duplicates inside the migration, refuses (exit 3) and deletes nothing when any exist, else creates the additive UNIQUE indexes |
| `scripts/data_health_report.py --db <copy> --out <dir>` | NEW (R13) |
| `scripts/reduce_database_size.py <db> [--archive-dir <dir>]` | prunes `raw_articles` only with an explicit `--archive-dir` (its own directory, never the article archive; protected locations refused), archiving and verifying before any delete; without it nothing is pruned. The directory must be preserved before the database is published |
| `scripts/compute_features.py --feature-inputs feature-inputs-v2` | opt-in v2 values into `research_features_inputs_v2` |
| `scripts/build_event_studies.py --price-sources research-sources-v1` | opt-in research-source filter |
| `scripts/fuse_events.py --denial-markers denial-markers-v2` | opt-in comparison; refused with `--apply` |
| `scripts/migrate_news_to_canonical.py --duplicate-rule cluster-v1` | opt-in cross-source rule |
| `scripts/attribute_errors.py --method-version attribution-v2`, `scripts/build_memory.py --memory-version memory-v2` | opt-in versions |

Behaviour an operator will notice without any flag: URL-less articles are refused and recorded; news fetches are
retried (a down source makes the run slower) and every source's outcome is recorded; failed price fetches are no
longer marked covered (they are retried each run and listed in `price_fetch_outcomes`); partial-session bars are
not cached; fusion re-runs no longer duplicate contradictions or reopen resolved review cases; revision tables
appear as changed recomputations are logged.

## R14. M04 command-line changes (2026-11-30 / 12-01)

**Status of everything below: implemented and TESTED in disposable copies; committed locally on `quanonic-local-m01-m03` (second local commit, never pushed); NOT deployed.** A workflow change takes effect only after an owner-authorized push. All new tools are READ-ONLY and take a disposable copy.

| Command | What it does |
|---|---|
| `scripts/explain_signal.py --db <copy> --explain <signal_id> [--json]` | NEW. The signal's recorded provenance and lifecycle (P2) |
| `scripts/version_comparison_report.py --db <copy> --out <dir>` | NEW. Coexisting versions side by side (P1); in-memory copy |
| `scripts/model_monitoring_report.py --db <copy> --out <dir>` | NEW. Drift and post-training performance (QB-097) |
| `scripts/audit_duplicate_comparisons.py --db <copy> [--out <dir>]` | NEW. The duplicate-comparison groups (QB-253) |
| `scripts/predict.py --label-version {v1,pit-session-v1}` | NEW flag (default `v1`, QB-095) |
| `scripts/build_event_studies.py --incremental` | NEW flag (QB-078); the pipeline passes it |
| `scripts/notify_workflow_failure.py` | CI only (QB-015) |

**Reading a pipeline run summary.** `skipped (dependency N: failure)` = the stage did not run because its input
stage failed; a plain `skipped` on 4/8 (refresh run) or 6b/8b/11b (`QUANT_PIT_PATH` not enabled) is planned. The
data-health and model-monitoring reports are report-only: their failure never fails the run; their output is in the
summary and in the `pipeline-reports-<run id>` artifact.

## R15. Historical recovery procedure (TD-28, QB-252)

The established, safe pattern for rebuilding history is `scripts/recover_historical_corpus.py`
(`--source-db <copy> --target-db <new file> --plan | --validate-slice | --run [--json]`): the source is opened
`mode=ro` and never written; the recovered corpus is built in ITS OWN file by the existing stage scripts; the
source's manifest hashes are recorded in the new file; every recovered record keeps its historical information time
and the recovery instant separately. Recovered history creates a new dataset version; it never rewrites the past
experiment. Any recovery task follows this pattern (on copies only, never on `data/marketlens.db`, whose access
rules are unchanged) rather than writing into an existing database. [VERIFIED: docstring and CLI; not run in M04]

## R16. Read-only diagnostics on a copy of the published database (M05, 2026-12-01)

The procedure Mission M05 used, for an owner who wants to repeat it. READ-ONLY for the published state; LOCAL-WRITE
only in a folder **outside** the repository. Full record: [`missions/M05_real_data_and_release_preparation_2026_12_01/`](missions/M05_real_data_and_release_preparation_2026_12_01/).

1. Make a workspace outside the repository: `…\marketlens\_m05_realdata\<UTC timestamp>\` with `download\`,
   `pristine\`, `reports\`, `code_reports\`.
2. Export the code (never run it from the repository): `git archive --format=zip -o <workspace>\code.zip HEAD --
   src scripts tests .github config deploy requirements.txt README.md <root *.py>`; extract to `code_reports\`.
3. Download the asset the deployed workflows use (today the legacy `db-latest/marketlens.db`; after the TD-35
   bootstrap, the asset named by the ledger pointer) **as `published_copy.db`**, never as `marketlens.db` under a
   `data\` folder. Check the length against `Content-Length`, the ETag before and after, and record the SHA-256.
4. Prove the name is not protected: `protected_category(<path>)` → `None` (run from the code copy).
5. Move it to `pristine\`, set the read-only attribute, then run only the vetted read-only reports with cwd = the code
   copy: `data_health_report.py`, `version_comparison_report.py`, `model_monitoring_report.py`,
   `audit_duplicate_comparisons.py`, each `--db <pristine> --out <workspace>\reports\<name>`. Re-check SHA-256 and
   mtime after each.
6. Copy only counts into any document; never titles, URLs, prices of rows or personal data.
7. Delete every database copy at the end; keep the reports folder.

The reports exclude the protected D20 study in their SQL (`src/safety/protected_content.py`,
`protected-content-exclusion-v1`; M05). No ad-hoc SQL, no `sqlite3` shell on the copy.

**Release and rollback** are planned (not executed) in [`RELEASE_AND_ROLLBACK_PLAN.md`](RELEASE_AND_ROLLBACK_PLAN.md).

### M05 command-line changes (implemented locally, not deployed)

| Command | Change |
|---|---|
| `scripts/promote_model.py` | `--label` now defaults to `d5.abnormal_return` (was: every label) and a new `--label-version` defaults to `v1`; `--list` shows that one label definition; promoting a model of another definition is REFUSED (exit 2) unless both flags name it; demotion stays possible for any model (P8, O-M04-10) |
| `scripts/data_health_report.py` | report version `data-health-v2`: the protected D20 study is excluded in the SQL |
| `scripts/version_comparison_report.py` | `version-comparison-v2`: the same exclusion in every section |
| `scripts/audit_duplicate_comparisons.py` | also excludes an experiment whose NAME contains "protected" |

## R17. Release-readiness procedures (M06, 2026-12-02)

* **Missing canonical references** (read-only, a copy only):
  `python scripts/diagnose_missing_canonical_refs.py --db <copy> --out <dir>` — classifies every missing
  `canonical_events` id referenced by observations, event studies and signals ((c) alias/identity, (b) canonical id
  still named by a fusion decision, (a) legacy report id, (d) unclassifiable), counts and at most 10 ids per category,
  protection rule v2 in the SQL (rows it excludes are only counted); byte-identical file afterwards. Repairs nothing
  (OG-4).
* **Ledger bootstrap**: [`RELEASE_AND_ROLLBACK_PLAN.md`](RELEASE_AND_ROLLBACK_PLAN.md) §3 steps 4–9 (owner runs).
* **Unique indexes**: plan §3 step 10 (owner runs; `migrate_unique_indexes.py` is read-only without `--apply`).
* **Report versions** after M06: `data-health-v3`, `version-comparison-v3`, `model-monitoring-v2`,
  `duplicate-comparisons-v2` (all under `protected-content-exclusion-v2`).
* **Stage 14** prints "new drafts / merged in this batch / deduplicated" and appends to `experiment_proposal_log`.
* **Stage 9** may print "REFUSED - PROTECTED PREDICTOR" (exit 1) when only pre-`feature-policy-v2` models exist or a
  legacy model has status `active`.
  Record: [`missions/M06_release_readiness_2026_12_02/`](missions/M06_release_readiness_2026_12_02/).

## R18. Post-launch hardening (M08, 2026-12-04; implemented locally, not deployed)

* **Report and format versions** after M08 (additive; the M06 list above stays as history): `data-health-v3`,
  **`version-comparison-v4`** (v3 + the `model_identity` section, O-M07-4), `model-monitoring-v2`,
  `duplicate-comparisons-v2` (all under `protected-content-exclusion-v2`); trading-loop gate **`elig-v2`** (O-M07-3);
  dashboard payload **`terminal-data-v2`**; public-exposure rule **`public-exposure-v1`**.
* **Public-exposure audit** (counts and locations only, never values):
  `python scripts/public_exposure_audit.py` (the allowlisted generated files under `docs/`; exit 1 on any NEVER-class
  hit). `docs/recovery/` and `docs/QUANT_MODELS_V4_*` are refused even if named.
* Record: [`missions/M08_post_launch_hardening_2026_12_04/`](missions/M08_post_launch_hardening_2026_12_04/)
  (`VERSIONING_DECISIONS.md`).
