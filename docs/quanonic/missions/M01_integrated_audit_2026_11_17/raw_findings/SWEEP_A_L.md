# Findings A+L

Auditor: M01 Domain A (architecture, pipeline orchestration, workflows) + Domain L (TD-35 publication, release, CI governance).
Mode: read-only. No tests, scripts, workflows or project modules were executed or imported. Working tree audited; HEAD compared via `git --no-optional-locks show HEAD:<path>` for non-protected workflow files only.

## Files read
- .github/workflows/pipeline.yml 1-439 (full)
- .github/workflows/daily.yml 1-178 (full)
- .github/workflows/archive_articles.yml 1-171 (full)
- .github/workflows/populate_events.yml 1-107 (full)
- .github/workflows/bootstrap_db_publication.yml 1-79 (full)
- .github/workflows/tests.yml 1-30 (full)
- .github/workflows/test_email.yml 1-29 (full)
- .github/workflows/migrate_db_to_release.yml 1-41 (full)
- .github/workflows/monthly_backfill.yml 1-47 (full; byte-identical to migrate_phase1.yml per pre-flight hash)
- .github/workflows/run_paper_session.yml 1-165 (non-comment lines)
- .github/workflows/run_trading_loop.yml 1-168 (non-comment lines + 1-30, 75-95)
- .github/workflows/backfill_article_entities.yml, build_event_studies.yml, build_research_observations.yml, cache_price_candles.yml, compute_features.yml, evaluate_portfolio_risk.yml, evaluate_signals.yml, fuse_events.yml (non-comment lines, full length)
- HEAD versions of all 26 committed workflows: grep only for `--clobber`, `|| true`, `gh release` (line numbers quoted below are HEAD line numbers)
- scripts/db_publication.py 1-107 (full)
- src/pipeline/db_publication.py 1-883 (full)
- src/__init__.py (empty), src/pipeline/__init__.py (empty), src/pipeline/run_ledger.py 90-103 (imports only)

## Mandatory check coverage
See the section "Mandatory check coverage (final)" near the end of this file (every mandatory check maps to AL-01..AL-26).

---

## AL-01 | Pipeline stage graph: failed upstream stages do not gate downstream stages (except 7 -> 8/8b)
- domain: A
- source_refs: new; 12Nov §C10 (pipeline orchestration)
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/pipeline.yml:143-347, 205-228, 243-264
- quote: `- name: '9/16 Predict ...'` / `continue-on-error: true` / `run: python scripts/predict.py --apply --experimental` (no `if:` on s07/s08)
- failure_scenario: Every stage is `continue-on-error: true` with the implicit `if: success()`; only stage 8/8b test `steps.s07.outcome == 'success'`. If stage 7 (compute features) fails part-way, stage 8 is skipped (correct) but stage 9 still scores current observations against the feature table the comment at 212-214 calls untrustworthy, stage 10 turns those predictions into signals, stage 11 measures them, and the whole DB is then published (351-366). Same pattern: stage 2 populate fails -> 3 fuse runs on the previous event set; stage 5/6 fail -> 6b/7 run on stale studies/observations. Whether the partial table is actually inconsistent depends on each script's transaction boundaries (not verified per script).
- severity: S1 (predictions/signals derived from a feature stage the pipeline itself treats as failed)
- root_cause_hint: dependency gating was added only for the training edge; no generic "upstream succeeded" condition.
- depends_on / downstream_effects: AL-02 (publication after partial run), AL-03 (summary exit semantics)
- owner_gate: none (pipeline design); no D1-D10 conflict
- proposed_fix: add `if: steps.s07.outcome == 'success'` (or `!= 'failure'`) to s09; propagate to s10 (`steps.s09.outcome == 'success'`), s11 on s10; gate s03 on s02, s06 on s05, s07 on s06; mark skipped-by-dependency distinctly in the summary.
- closure_criterion: every stage that consumes the output of stage N has an `if:` that is false when stage N's outcome is `failure`; a static YAML check (test parsing pipeline.yml) asserts the dependency table.
- required_tests: hermetic YAML-parse test (stdlib/yaml on the workflow text) asserting the `if:` conditions of s03, s06, s07, s09, s10, s11 reference their upstream outcome.

## AL-02 | Opt-in stages 6b/8b/11b failures are not counted in the run verdict
- domain: A
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/pipeline.yml:401-403, 413-423
- quote: `for o in "${{ steps.s01.outcome }}" ... "${{ steps.s16.outcome }}"; do` (s06b, s08b, s11b absent)
- failure_scenario: With `vars.QUANT_PIT_PATH == 'enabled'`, if 6b (PIT labels) or 11b (outcome method v2) fails while all legacy stages succeed and publish succeeds, `FAILED=0` and the job exits 0 (green). The failure is only visible in the summary table row. A silent failure of the corrected methodology path is exactly what the opt-in is meant to evaluate.
- severity: S2
- root_cause_hint: loop list predates the opt-in stages.
- depends_on / downstream_effects: AL-10 (opt-in gate)
- owner_gate: QUANT_PIT_PATH enablement is an owner decision (CLAUDE.md); fix itself needs none
- proposed_fix: include s06b, s08b, s11b in the FAILED loop (skipped outcomes already ignored).
- closure_criterion: pipeline.yml loop lists all 19 stage ids; YAML-parse test checks the set of ids in the loop equals the set of `id: s*` steps.
- required_tests: static workflow-parse test as above.

## AL-03 | `|| true` in the dashboard commit swallows rebase and push failures
- domain: A
- source_refs: 12Nov §F (`|| true` row); TD register `|| true`
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/pipeline.yml:368-377 (HEAD: pipeline.yml:342-345 same pattern)
- quote: `git pull --rebase origin main || true` / `git push || true`
- failure_scenario: If `git pull --rebase` conflicts on docs/index.html (daily.yml commits `docs/` three times a day), the rebase is left in progress, `git push` then fails (or pushes nothing), both swallowed; the step is green and the Report step does not show this step's outcome. The published DB and the committed dashboard silently diverge until a later run. `git add docs/index.html || true` also hides a missing file (dashboard stage 16 failure already counted separately). Only docs/index.html is staged; any other file build_dashboard.py writes is not committed by this workflow (not verified which files it writes).
- severity: S3 (dashboard staleness, no data loss)
- root_cause_hint: best-effort commit pattern inherited from pre-TD-35 workflow.
- depends_on / downstream_effects: none on DB integrity (publish precedes it)
- owner_gate: none
- proposed_fix: give the step an `id`, drop `|| true` on pull/push (use the daily.yml rebase-or-abort pattern restricted to regenerated files), add its outcome to the Report table.
- closure_criterion: no `|| true` on `git pull`/`git push` in pipeline.yml; Report table includes the dashboard-commit outcome.
- required_tests: static workflow-parse test forbidding `|| true` after `git push`/`git pull` in workflows.

## AL-04 | Committed (deployed) workflows still publish with `gh release upload --clobber`; safe method exists only locally
- domain: A/L
- source_refs: TD-19, TD-35 (scope B), 12Nov §F `--clobber`
- status: CONFIRMED-DEFECT (deployed state); local remediation IMPLEMENTED but uncommitted, NOT deployed
- evidence_label: CONFIRMED (code)
- evidence: HEAD:.github/workflows/daily.yml:154-155; HEAD:pipeline.yml:324-325; HEAD:archive_articles.yml:135; HEAD:{backfill_article_entities 116, build_event_studies 91, build_research_observations 99, cache_price_candles 106, compute_features 94, evaluate_signals 76, fuse_events 99, generate_signals 109, migrate_phase1 59, monthly_backfill 59, populate_events 112, predict 120, reduce_db_size 62, run_paper_session 161, run_trading_loop 164, train_models 93, migrate_db_to_release 64}; working tree: all writers call scripts/db_publication.py publish (no `--clobber` anywhere outside comments)
- quote: HEAD daily.yml `if gh release upload db-latest data/marketlens.db \` / `--repo "${{ github.repository }}" --clobber; then`
- failure_scenario: At HEAD (what GitHub runs), daily.yml is in concurrency group `marketlens-daily-pipeline`, every other writer in `marketlens-data-write`. A manual research run overlapping a daily run: both download the same `db-latest/marketlens.db`, both `--clobber` (delete-then-upload); the last finisher silently overwrites the other's work, and during the delete window a concurrent download gets 404 (incident documented in archive_articles.yml:22-32). Lost rows from the overwritten run are irreproducible when they are collected news.
- severity: S2
- root_cause_hint: mutable single asset + two concurrency groups (TD-19).
- depends_on / downstream_effects: AL-05 (deployment ordering of the fix), AL-12..AL-18 (new protocol)
- owner_gate: deployment authorization (TD-35 Stage 0 vs Stage 1/2, see AL-21); bootstrap prerequisites (B-items)
- proposed_fix: commit the scope-B workflows together with scripts/db_publication.py and src/pipeline/ after owner authorization and bootstrap (AL-05).
- closure_criterion: `git ls-tree HEAD` workflows contain no `release upload ... --clobber`; every committed writer calls `db_publication.py publish`.
- required_tests: static test over `.github/workflows/*.yml` asserting no `--clobber` and that every `contents: write` workflow touching data/marketlens.db uses db_publication.py.

## AL-05 | Working-tree workflows depend on UNTRACKED code and on a ledger branch that does not yet exist: partial commit or commit-before-bootstrap halts every DB workflow including daily news collection
- domain: A/L
- source_refs: TD-35 Stage 2 scope B doc; B-1..B-6
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (code) for dependencies; INFERENCE for the operational outcome
- evidence: git status: `?? scripts/db_publication.py`, `?? src/pipeline/`, `?? .github/workflows/bootstrap_db_publication.yml`; src/pipeline/db_publication.py:552-561 (resolve fails closed `ledger_missing`); daily.yml:66-74
- quote: `raise PublicationError("ledger_missing", f"branch {git.branch} does not exist on {git.remote}; "` / `f"no fallback to the legacy {RELEASE_TAG}/{LEGACY_ASSET}")`
- failure_scenario: (a) If the 24 modified workflows are committed without scripts/db_publication.py + src/pipeline/, every job fails at the download step (file not found). (b) If everything is committed before the operator runs bootstrap_db_publication.yml, every job fails closed with `ledger_missing` (exit 3). daily.yml then never reaches run_daily.py, so three news collections per day are lost permanently (news APIs are not replayable for all sources) until bootstrap. (c) Between the operator downloading/hashing the legacy asset and bootstrap, a HEAD-version `--clobber` writer could change the legacy asset; bootstrap then refuses (digest mismatch) — safe, but requires the documented "pause every database workflow" step. 27 local workflows vs 26 at HEAD: the only addition is bootstrap_db_publication.yml (verified with `git ls-tree`).
- severity: S2
- root_cause_hint: hard cut-over with no fallback (correct per fail-closed rule) requires an atomic, ordered deployment.
- depends_on / downstream_effects: AL-04, AL-17 (branch protection prerequisite)
- owner_gate: deployment authorization; bootstrap is an operator action; D-constraints: no fallback to legacy asset is intentional (do NOT propose a fallback)
- proposed_fix: owner-run runbook: (1) disable schedules, (2) protect `db-publication-ledger`, (3) commit workflows + scripts/db_publication.py + src/pipeline/ + tests in one commit, (4) dispatch bootstrap with the operator-verified digest, (5) `status` check, (6) re-enable schedules.
- closure_criterion: a single commit introduces all scope-B files; ledger branch exists with a valid seq-0 bootstrap entry before the first scheduled run after the commit.
- required_tests: static test that every path referenced by a workflow `run:` (scripts/*.py) is tracked (`git ls-files`) — hermetic, on the repo tree only.

## AL-06 | GitHub runner pushes to the ledger branch use the job token; protection of `db-publication-ledger` is a manual prerequisite that is not verifiable here
- domain: L
- source_refs: TD-35 B-1 (docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md:31, 310, 381-391: "a valid truncation is accepted"); bootstrap_db_publication.yml:24-27
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (code) for mechanism; UNVERIFIED for remote settings
- evidence: src/pipeline/db_publication.py:379-424 (non-force push), 552-561 (resolve validates internal chain only); bootstrap_db_publication.yml:24-27
- quote: `# pause every database workflow, protect branch db-publication-ledger` / `# against force pushes and deletion, then dispatch this once.`
- failure_scenario: CAS correctness relies on Git refusing non-fast-forward updates. The code never force-pushes, but any of the ~20 workflows holding `contents: write` (or any collaborator) can force-push or delete the branch if it is unprotected. `resolve()` validates only the internal hash chain, so a force-pushed, internally consistent alternative chain (or a truncated chain) is accepted as authoritative; deletion makes every workflow fail closed. Whether protection is configured cannot be checked offline.
- severity: S2
- root_cause_hint: authority lives in a mutable Git ref; integrity anchored only by repo settings.
- depends_on / downstream_effects: AL-05
- owner_gate: owner must configure branch protection (CLAUDE.md forbids the auditor changing branch protection)
- proposed_fix: owner configures rule (no force push, no deletion) before bootstrap; optionally record the last known ledger head in the publication state / dashboard so a chain rewrite (head not descendant of last known head) is detected.
- closure_criterion: owner-confirmed protection evidence recorded in the TD register; optional code check that a fetched head is a descendant of the previously recorded head.
- required_tests: hermetic temp bare-repo test: force-rewritten ledger with valid chain but non-descendant head is refused (only if the optional check is adopted).

## AL-07 | `monthly_backfill.yml` and `migrate_phase1.yml` are byte-identical duplicates (same display name, no schedule, no dependency install)
- domain: A
- source_refs: new (pre-flight hash VERIFIED)
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/monthly_backfill.yml:1-47 (= migrate_phase1.yml)
- quote: `name: Phase 1 - Migrate Registries to Canonical Tables` / `on:` / `  workflow_dispatch: {}`
- failure_scenario: Operationally: two entries with the same name in the Actions UI, two separate dispatch triggers for the same one-shot migration, neither scheduled — the file name "monthly_backfill" implies a monthly backfill that does not exist (no cron). Both share the `marketlens-data-write` group so they serialize; under scope B a second run either republishes ("unchanged" if idempotent) or loses CAS. Neither installs requirements.txt before `python scripts/migrate_registries_to_canonical.py` (lines 30-36): if that script imports any third-party package, the run fails before publish (import set not verified here).
- severity: S3
- root_cause_hint: copy of migrate_phase1 created under a misleading name.
- depends_on / downstream_effects: none
- owner_gate: none (removing a workflow file is an owner-approved change)
- proposed_fix: delete monthly_backfill.yml (or give it its intended monthly job) after owner approval; add `pip install -r requirements.txt` to the remaining one.
- closure_criterion: no two workflow files share a `name:`; static test enforces unique names.
- required_tests: static test asserting unique `name:` across `.github/workflows/*.yml`.

## AL-08 | `archive_articles.yml` carries the same display name as `daily.yml` and runs a stale subset of the daily job
- domain: A
- source_refs: TD-19 incident (archive_articles.yml:19-51)
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/archive_articles.yml:1, 52-64, 91-112; .github/workflows/daily.yml:1, 106-108
- quote: `name: MarketLens Daily Pipeline` (both files); archive_articles.yml has no `migrate_news_to_canonical.py` step
- failure_scenario: Schedule is disabled (only `workflow_dispatch`), so no automatic collision. A manual dispatch (indistinguishable by name in the Actions UI from daily.yml) runs run_daily.py + archive + reduce WITHOUT the TD-02 canonical sync that daily.yml runs before archiving (daily.yml:96-108), in a different concurrency group. Articles collected in that run that are later archived by it are not synced to `news_articles` in that run. Under scope B, overlap with daily.yml now yields a CAS rejection (work of one run discarded) instead of silent overwrite.
- severity: S3
- root_cause_hint: kept as a "dispatchable" copy instead of a dedicated archive-only workflow.
- depends_on / downstream_effects: AL-09
- owner_gate: none
- proposed_fix: rename (e.g. "Archive Articles (manual)") and reduce to archive + publish, or add the canonical-sync step; or delete after owner approval.
- closure_criterion: unique workflow names; the archive workflow contains no run_daily.py or contains the canonical sync before archiving.
- required_tests: static unique-name test (AL-07).

## AL-09 | Concurrency: two groups for writers; CAS converts silent overwrite into whole-run loss; single-pending-slot cancellation in `marketlens-data-write`
- domain: A/L
- source_refs: TD-19 (`db-latest`), daily.yml:29-57
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for configuration; REPORTED (daily.yml comment) for the pending-cancellation incident
- evidence: .github/workflows/daily.yml:29-57; pipeline.yml:74-78; src/pipeline/db_publication.py:650-658
- quote: daily.yml `group: marketlens-daily-pipeline`; pipeline.yml `group: marketlens-data-write`; publish: `No retry, rebase or force: start a new job from the current database.`
- failure_scenario: (1) A manual research run (data-write) overlapping a daily run: whichever publishes second gets exit 4 and all its work (e.g. a 2h30m Polygon price cache) is discarded; no automatic re-run. (2) The scheduled pipeline (Sun/Wed 02:00) shares `marketlens-data-write` with ~18 manual workflows; GitHub keeps one pending run per group and cancels older pending ones, so a scheduled pipeline queued behind a long manual run can be cancelled by a later manual dispatch (same mechanism daily.yml documents). Schedules themselves do not overlap (daily 13:00/16:30/21:15; pipeline 02:00, timeout 240 min → ends by 06:00).
- severity: S2
- root_cause_hint: optimistic concurrency without a work-preserving retry; group split chosen for liveness.
- depends_on / downstream_effects: AL-04, AL-12
- owner_gate: none for documenting; any retry policy must respect "no rebase/no retry with new parent" (scope B design) — a retry means a fresh job.
- proposed_fix: document expected exit-4 handling in the runbook; optionally a summary line telling the operator to re-dispatch; consider `concurrency` for scheduled pipeline in its own group.
- closure_criterion: runbook entry + Report step messaging; or measured absence of cancelled scheduled pipeline runs.
- required_tests: none code-level (operational).

## AL-10 | `QUANT_PIT_PATH` opt-in gates (6b, 8b, 11b)
- domain: A
- source_refs: CLAUDE.md (never enable QUANT_PIT_PATH), 12Nov §C10
- status: IMPLEMENTED-OPT-IN
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/pipeline.yml:186-228, 266-274
- quote: `if: vars.QUANT_PIT_PATH == 'enabled'`
- failure_scenario: n/a for the gate itself (fails off by default). Caveat: comment 219-223 states that when 8b runs, stage 9 scores with "the most recently trained model for the label", i.e. enabling the variable may change what the legacy predict/signal stages consume — "additive" is claimed but model selection in predict.py was not verified (see Not verifiable). 8b additionally requires 6b success; 11b has no dependency on 6b/8b.
- severity: S3 (observation)
- root_cause_hint: n/a
- depends_on / downstream_effects: AL-02
- owner_gate: OWNER DECISION to enable; auditor did not read or set the variable
- proposed_fix: none required; verify predict.py model selection by label version before enablement.
- closure_criterion: documented confirmation that s09 selects the legacy-label model when 8b ran.
- required_tests: hermetic temp-DB test of predict model selection with two label versions.

## AL-11 | Dispatch inputs interpolated directly into shell (`${{ inputs.* }}` with `eval`)
- domain: A
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/run_paper_session.yml:122-142; run_trading_loop.yml:283-305; evaluate_portfolio_risk.yml:70-79; populate_events.yml:252-267 (no eval, still inlined); backfill_article_entities.yml:77-93; fuse_events.yml:64-76; cache_price_candles.yml:68-83
- quote: `ARGS="$ARGS --session '${{ inputs.session }}'"` / `eval python scripts/run_trading_loop.py $ARGS`
- failure_scenario: A dispatch input containing `'; <command>; '` is expanded by Actions before the shell parses it and executed by `eval`, in a job holding a `contents: write` token (can push to main and to the ledger branch) — e.g. removing `--mock` or publishing an arbitrary file. Requires write access to dispatch, so exposure is limited to collaborators/compromised accounts.
- severity: S3
- root_cause_hint: GitHub expression interpolation in `run:` scripts.
- depends_on / downstream_effects: AL-06 (token can write ledger)
- owner_gate: none
- proposed_fix: pass inputs via `env:` and reference `"$VAR"`; build args as a bash array; remove `eval`; validate numeric inputs.
- closure_criterion: no `${{ inputs.` / `${{ github.event.inputs.` inside `run:` blocks; no `eval` in workflows.
- required_tests: static workflow scan test.

## AL-12 | Publication protocol core (content-addressed asset, SHA-256 verify, hash-chained ledger, CAS non-force push)
- domain: L
- source_refs: TD-35 Stage 2 scope B, D10
- status: IMPLEMENTED-TESTED-STATIC (tests not run; test sources: tests/scripts/test_td35_scope_b_publication.py, test_publication_hardening.py, test_td35_b4_b5_remediation.py, test_td35_stage2_run_ledger.py, test_archive_durability.py) — NOT deployed (untracked)
- evidence_label: CONFIRMED (code)
- evidence: src/pipeline/db_publication.py:200-298 (chain validation), 379-424 (push classification), 564-617 (verified download / ensure_asset), 629-666 (publish), scripts/db_publication.py:1-107
- quote: `result = self.git("push", "--porcelain", self.remote, f"{commit}:{self.ref}", check=False)` / `raise CasRejected("cas_rejected", ...)`
- failure_scenario: n/a (protocol verified by reading). Exit codes 0/2/3/4/1 are distinct; `push_refused` (head == parent) is distinguished from a lost race; transport failures re-send the identical push and finally consult the remote via `contains()`. Transport commands are stdlib-only (src/__init__.py and src/pipeline/__init__.py empty; run_ledger import deferred, line 736), which matters because download runs on the runner's system `python3` before setup-python.
- severity: n/a
- root_cause_hint: n/a
- depends_on / downstream_effects: AL-13..AL-16
- owner_gate: deployment authorization
- proposed_fix: none
- closure_criterion: tests executed in an approved sandbox (owner-frozen C1–C4, not done here)
- required_tests: existing sources listed above (not run).

## AL-13 | Unbounded growth of immutable release assets; no retention policy; GitHub per-release asset limits
- domain: L
- source_refs: TD-35 B-6 (readiness doc:40, 315, 412-421: ~8-11 months to 1,000 assets, owner deadline 90 days after adoption or 600 assets); D10; TD-21
- status: BLOCKED-BY-DECISION (B-6 owner decision open; defect is known and documented, not fixed)
- evidence_label: INFERENCE (GitHub platform limit not verifiable offline)
- evidence: src/pipeline/db_publication.py:7-12, 429-431, 599-617; daily.yml:19-24 (3 runs/day); pipeline.yml:52-55
- quote: `* a DATABASE ASSET marketlens-<sha256>.db -- immutable, content-addressed,` / `never overwritten or deleted;`
- failure_scenario: Every successful daily run with any change publishes a new ~139 MB asset (pipeline.yml:21 states 139 MB): ≥21 daily + 2 pipeline publications/week, plus CAS losers leave unreferenced assets. Nothing ever deletes. GitHub limits the number of assets per release (commonly documented as 1000) — at ~23+/week that is reached in under a year, after which `gh release upload` fails, `ensure_asset` raises `upload_failed`, and every writer fails closed (daily news collection still runs but its DB is never published). `GhReleaseStore.exists` relies on `gh release view --json assets` returning all asset names; truncation at large counts is not verified.
- severity: S2
- root_cause_hint: D10 durability ("never deleted") without a garbage-collection or archival design for unreferenced/superseded assets.
- depends_on / downstream_effects: AL-09 (CAS losers add orphans)
- owner_gate: BLOCKED-BY-DECISION for any deletion policy (must not conflict with D10; an owner-approved retention rule e.g. keep all ledger-referenced assets, prune unreferenced orphans after N days, or rotate release tags)
- proposed_fix: owner decision on retention; implement an operator-only, ledger-aware pruning of UNREFERENCED assets or per-period release tags recorded in the ledger (`release_tag` is currently pinned to `db-latest` by validation, line 232 — a rotation would be a new ledger schema version).
- closure_criterion: documented retention decision + monitoring of asset count in the Report step.
- required_tests: LocalDirStore-based test that pruning never removes an asset referenced by any ledger publication entry.

## AL-14 | Ledger timestamps must be non-decreasing across different runners' clocks
- domain: L
- source_refs: new
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for rule; INFERENCE for clock skew
- evidence: src/pipeline/db_publication.py:221-224, 136-137, 641-645, 782-783
- quote: `_require(recorded >= _parse_time(ledger.entries[-1]["recorded_at"], "previous recorded_at"),` / `"ledger_corrupt", f"entry {seq} is recorded before its predecessor")`
- failure_scenario: `recorded_at` comes from each runner's local clock (`now_utc()`), and `verified_run` entries reuse `durable_at` captured at job start. If runner A (clock ahead) publishes and runner B (clock slightly behind) publishes next with a now()/durable_at earlier than A's entry, `new_entry` raises `ledger_corrupt` inside `publish` AFTER the asset was uploaded (line 638 before 641-644): the job fails with a misleading "ledger corrupt" refusal (exit 3), not a CAS loss. Likelihood low (NTP-synced runners, but verified_run's durable_at may be minutes-hours older than the publish moment of a concurrent publisher between download and verify — download precedes verify so the base head is older; risk is skew only).
- severity: S3
- root_cause_hint: monotonicity enforced on wall-clock values from different hosts.
- depends_on / downstream_effects: AL-12
- owner_gate: none
- proposed_fix: on publish, if the new entry's time is earlier than the head's, fail with a distinct reason (`clock_skew`) before uploading, or clamp recorded_at to max(now, head) while keeping verified_at semantics (needs design: verified_at == recorded_at rule).
- closure_criterion: a test with a base ledger whose head is in the future yields a distinct, documented refusal before any upload.
- required_tests: LocalDirStore + temp bare git repo test with injected future head timestamp.

## AL-15 | Workflow hygiene: no `timeout-minutes` except pipeline.yml; actions pinned by tag; download runs on unpinned system python3
- domain: A
- source_refs: new
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: grep of `.github/workflows/*.yml` for `timeout-minutes` → only pipeline.yml:83; `uses: actions/checkout@v4`, `actions/setup-python@v5` in all workflows; daily.yml:66-79 (download with `python3` before setup-python)
- quote: `timeout-minutes: 240` (pipeline.yml only)
- failure_scenario: A hung network call in run_daily.py or a Polygon-bound cache_price_candles run occupies the runner for the default 360 min while holding its concurrency slot (data-write: blocks/cancels pending runs, AL-09). Tag-pinned actions can change under the workflow (supply-chain). System python3 version on `ubuntu-latest` changes with image updates (transport is stdlib-only, so impact is low).
- severity: S3
- root_cause_hint: defaults left in place.
- depends_on / downstream_effects: AL-09
- owner_gate: none
- proposed_fix: add `timeout-minutes` per job (daily ~45, research per measured duration); pin actions to commit SHAs; optionally move setup-python before download.
- closure_criterion: every job has `timeout-minutes`; static test enforces it.
- required_tests: static workflow scan.

## AL-16 | Secrets referenced (names only) and permission blocks
- domain: A/L
- source_refs: new
- status: CONFIRMED-DEFECT (for the missing permission blocks only; the secret inventory is informational)
- evidence_label: CONFIRMED (code)
- evidence: daily.yml:85-93; archive_articles.yml:92-100; pipeline.yml:162-163; cache_price_candles.yml:66-67; test_email.yml:23-28; tests.yml:1-30 (no `permissions:`); test_email.yml (no `permissions:`); evaluate_portfolio_risk.yml:41-42 (`contents: read`); migrate_db_to_release.yml:28-29 (`contents: read`)
- quote: tests.yml has `on: push ... pull_request:` and no `permissions:` key
- failure_scenario: Secret names: GITHUB_TOKEN, SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, ALERT_EMAIL_TO, FINNHUB_API_KEY, ALPHA_VANTAGE_API_KEY, FRED_API_KEY, POLYGON_API_KEY. No IBKR or order-permission secrets in any workflow; run_trading_loop.yml hardcodes `IBKR_ENVIRONMENT: paper` and `--mock`. tests.yml and test_email.yml inherit the repository default token permission (may be write-all depending on repo settings, not verifiable offline): the full test suite (arbitrary repo code, including PR code from the same repo) runs with that token. Read-only consumers (evaluate_portfolio_risk, migrate_db_to_release) correctly use `contents: read`; other read-only consumers (rebuild_dashboard, run_backtest, verify_phases) — see AL-19.
- severity: S3
- root_cause_hint: permissions not declared in CI workflows.
- depends_on / downstream_effects: AL-20 (CI and protected ledger)
- owner_gate: none
- proposed_fix: add `permissions: contents: read` to tests.yml and test_email.yml.
- closure_criterion: every workflow declares `permissions:`.
- required_tests: static workflow scan.

## AL-17 | daily.yml: archives pushed to main before publication; publication can then fail
- domain: A/L
- source_refs: TD-35 (archive durability), TD-21/22 (to confirm in register)
- status: IMPLEMENTED-TESTED-STATIC (ordering + idempotent append; test source tests/scripts/test_archive_durability.py; not run). Residual S3 below.
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/daily.yml:115-158; scripts/archive_old_articles.py:33-37, 174-228 (append_verified: identical records not re-appended); src/data_access/article_archive.py:57-69 (read side: first-wins, duplicates counted)
- quote: `# ... If this step fails the job stops` / `# here and the database is NOT published: the rows are still in the` / `# published database and the next run archives them again (the archiver is idempotent).`
- failure_scenario: Ordering is correct for durability (archive copy exists before the DB without the rows becomes current). But if `publish` then fails (CAS exit 4, `upload_failed`, ...), main already has the archive commit while the current DB still contains the rows; the next run archives the same rows again. Correctness depends on the archiver de-duplicating by article identity; if it appends blindly, archives accumulate duplicates. Also `git pull --rebase` failure stops the job before publish (fail closed, but the day's collected news in that run is not published and is lost from the DB until re-collected).
  VERIFIED: `append_verified` skips records already present with identical content, so a re-archive after a failed publish adds nothing. Residual: a row whose content changed between the two runs (e.g. sentiment recomputed, Q4) is appended as a second version, and readers resolve FIRST-WINS, i.e. the older version — stable, counted in `duplicate_records`, but not the latest content.
- severity: S3 (residual)
- root_cause_hint: two stores (git archive, release DB) without a joint commit; mitigated by idempotent append.
- depends_on / downstream_effects: AL-05; TD-35 Q4 (sentiment recomputation evidence)
- owner_gate: Q4 (open)
- proposed_fix: none required for durability; document first-wins semantics for re-archived changed rows alongside Q4.
- closure_criterion: Q4 answered; archive reader semantics documented.
- required_tests: temp-dir test: run the archiver twice over the same DB snapshot and assert no duplicate archived rows.

## Files read (continuation)
- .github/workflows/generate_signals.yml, predict.yml, rebuild_dashboard.yml, reduce_db_size.yml, run_backtest.yml, train_models.yml, verify_phases.yml (non-comment lines, full length); HEAD:verify_phases.yml (grep)
- src/research/protected_ledger.py 30-60 (DEFAULT_LEDGER) + grep of function signatures
- tests/research/test_protected_ledger.py 1-45, 170-185; tests/research/test_research_integrity_25_9d.py 44-60 (+ AST class/test count, text only); tests/adaptive/test_corpus_recovery.py 32-33, 53-60, 147-160; tests/adaptive/test_event_boundary.py 43, 392, 471; tests/adaptive/test_allocation_boundary.py 315-340
- scripts/archive_old_articles.py grep 13-37, 174-228; src/data_access/article_archive.py 55-72
- src/pipeline/fusion_input_gate.py 120-135, 300-330
- scripts/build_dashboard.py grep (DEFAULT_PAGE line 44); import lines of scripts/reduce_database_size.py, migrate_registries_to_canonical.py, evaluate_portfolio_risk.py
- requirements.txt (full); test_email_setup.py (grep)
- docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md 1-162 (full)
- docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md (grep B-1..B-6; 14-20, 261-272, 410-425)
- docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md 1-12, 205-214; QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md 1-12 + grep; QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md 1-12, 522-530; QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md (grep)
- docs/TECHNICAL_DEBT_REGISTER.md: grep only (TD-05/19/21/22/24 headings, TD-37/38/39, `--clobber`, `|| true`)
- `git ls-files research/protected_tests` (path names only, no content): `research/protected_tests/ledger.jsonl` is TRACKED.

## AL-18 | CI test suite (tests.yml) reads the protected ledger on every push to main and every pull request
- domain: L
- source_refs: 12Nov §F ("61 CI tests read the protected ledger"); CLAUDE.md protected data
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/tests.yml:6-9, 27-28; src/research/protected_ledger.py:39-41, 58; tests/research/test_protected_ledger.py:29-41, 175-182; tests/research/test_research_integrity_25_9d.py:49-60; `git ls-files` lists research/protected_tests/ledger.jsonl (tracked, so present in every CI checkout)
- quote: tests.yml `run: PYTHONPATH=src python -m unittest discover -s tests -t . -v`; test_protected_ledger.py `with open(REAL_LEDGER, "rb") as handle:` / `self.real_before = handle.read()`
- failure_scenario: tests.yml (ubuntu-latest; triggers `push: [main]` and every `pull_request`; no `permissions:`) runs the unrestricted suite. Static identification (AST count of test methods; tests not run): tests/research/test_protected_ledger.py 13 tests (12 via `LedgerCase` setUp/tearDown byte-reads of the real ledger, 1 `TestTheRealLedger` parsing it via `L.status()` default path); tests/research/test_research_integrity_25_9d.py 35 tests in `LedgerSafeCase` subclasses (setUp/tearDown byte-reads), incl. `TestIntegrityCommand` (4) calling `audit.ledger_state(L.DEFAULT_LEDGER)`. Total statically identified: 48. The figure 61 is REPORTED, not reproduced; the gap may be tests calling scripts whose default path is DEFAULT_LEDGER (validate_d20_reversal, audit_research_integrity), not traced to the end. Reads are byte comparisons/parses, but the project rule is that protected data is never opened by tests or CI, and a same-repo PR can change a test to print the ledger into CI logs.
- severity: S0 (mission definition: CI touching protected data). Mitigation: read-only intent and a tamper assertion in tearDown.
- root_cause_hint: integrity tests anchored to the real artifact, not a fixture; ledger tracked in the repo.
- depends_on / downstream_effects: AL-19, AL-16
- owner_gate: OWNER DECISION on whether real-ledger checks (D20 unconsumed) belong in CI. Do not weaken D20 protections. No D1-D10 conflict.
- proposed_fix: move real-ledger checks to an owner-run, explicitly named audit command; in tests, inject a synthetic temp ledger and make `DEFAULT_LEDGER` resolution fail closed under a test-only env flag set in tests.yml; add `permissions: contents: read`.
- closure_criterion: static scan: no test module opens `DEFAULT_LEDGER`/`research/protected_tests/`; CI guard raises on any open of that path.
- required_tests: hermetic guard test (temp dir, patched path resolver) asserting the suite never resolves the protected path.

## AL-19 | verify_phases.yml downloads the production database, then runs the unrestricted test suite on that runner
- domain: A/L
- source_refs: CLAUDE.md ("Do not run the unrestricted test suite on a machine holding these files"); new
- status: CONFIRMED-DEFECT (also deployed: same command at HEAD:verify_phases.yml:52)
- evidence_label: CONFIRMED (code)
- evidence: .github/workflows/verify_phases.yml:19-38; tests/adaptive/test_corpus_recovery.py:32-33, 53-58, 147-160; tests/adaptive/test_event_boundary.py:43, 392, 471
- quote: `run: PYTHONPATH=src python -m unittest discover -s . -p "test_*.py" -v` (after `db_publication.py download ... --db data/marketlens.db`); test_corpus_recovery.py `SOURCE_DB = os.path.join(ROOT, "data", "marketlens.db")` / `@unittest.skipUnless(os.path.exists(SOURCE_DB), "source corpus absent")`
- failure_scenario: Manual dispatch puts the current published production DB at data/marketlens.db, then runs every test discovered from the repo root (`-s .`, no `-t`). Tests that skip on a clean checkout (`skipUnless(os.path.exists(... data/marketlens.db))` in test_corpus_recovery.py and test_event_boundary.py) now open the production DB (read-only `mode=ro`) and print `-v` results to Actions logs. The real-ledger tests (AL-18) run too. There is no publish step and permissions are `contents: read`, so the release is not changed. The risks are protected data in logs and test results that depend on production state. Discovery from `.` also differs from tests.yml (`-s tests -t .`; see the shadowing comment at tests.yml:24-26).
- severity: S0 (mission definition: CI touching protected data). Mitigation: read-only connections, manual trigger only.
- root_cause_hint: a "verify on real data" workflow reuses the general suite.
- depends_on / downstream_effects: AL-18
- owner_gate: OWNER DECISION on whether any CI job may hold the production DB together with the test suite
- proposed_fix: drop the unittest step (keep scripts/verify_phases.py), or run tests before the download with a guard that fails if data/marketlens.db exists.
- closure_criterion: no workflow runs `unittest discover` after a database download step.
- required_tests: static workflow scan: no `unittest`/`pytest` step after a `db_publication.py download` step in the same job.

## AL-20 | Ledger provenance: `workflow` holds the display name (ambiguous for duplicated names) and no code commit is recorded
- domain: L
- source_refs: new (runner identity / provenance check)
- status: CONFIRMED-DEFECT
- evidence_label: CONFIRMED (code). That GITHUB_WORKFLOW equals the workflow `name:` is documented GitHub behaviour, not verified here.
- evidence: src/pipeline/db_publication.py:157-171, 301-309, 642-649; daily.yml:1; archive_articles.yml:1; monthly_backfill.yml:1 (= migrate_phase1.yml)
- quote: `wf = workflow or os.environ.get("GITHUB_WORKFLOW", "")`
- failure_scenario: daily.yml and archive_articles.yml publications are both recorded as "MarketLens Daily Pipeline"; monthly_backfill.yml and migrate_phase1.yml share one name too. The ledger cannot say which file or code version wrote a database (no `GITHUB_SHA`/`GITHUB_WORKFLOW_REF`). `workflow_run` allows lookup only through the GitHub API (TD-24 credentials).
- severity: S3
- root_cause_hint: identity limited to name + run id.
- depends_on / downstream_effects: AL-07, AL-08
- owner_gate: new fields mean a new schema version (`db-publication-ledger-v2`); existing entries are never rewritten
- proposed_fix: record `GITHUB_WORKFLOW_REF` and `GITHUB_SHA` in v2 entries; make workflow names unique now.
- closure_criterion: unique `name:` across workflows; v2 schema (if approved) carries the code commit per publication.
- required_tests: parse test accepting a mixed v1/v2 chain and rejecting v2 entries without commit fields.

## AL-21 | TD-35 authorization layers are conflated across reports: architecture approved, implementation exists locally, deployment not authorized
- domain: L
- source_refs: TD-35 Stage 0 §7; Stage 1 §1/§7; Scope B line 526; readiness doc line 18
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (doc)
- evidence: docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:3-5, 143-151; docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md:5-6, 210-211; docs/QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md:5-6, 526; docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md:18
- quote: Stage 0 §7 `| Stage 1 (writer changes) | **NOT authorized**; ...` / `| Stages 2–8, V5 | **NOT authorized** |`; Scope B doc: `Scope B is now authorized`
- failure_scenario: Three layers. (1) Architectural approval: D1-D10 approved, constraints frozen (Stage 0, CONFIRMED doc). (2) Local implementation: Stage 1, Stage 2 scopes A/B/C, manifest-v2 and B-4/B-5 exist as uncommitted code and workflows (CONFIRMED by git status). Stage 0 §7 says Stage 1 and Stages 2-8 are NOT authorized and was never superseded by a recorded owner decision; later reports state "Scope B is now authorized", so implementation authorization is REPORTED only. (3) Deployment: explicitly not authorized (readiness doc line 18, Stage 1 doc line 211), with hard blockers B-1..B-3 open. Reading the reports' "authorized/ready" wording as deployment approval would breach CLAUDE.md.
- severity: S2 (governance)
- root_cause_hint: authorization lives in task prompts/reports, not in an owner-decision record.
- depends_on / downstream_effects: AL-04, AL-05
- owner_gate: OWNER DECISION: record or deny implementation authorization per stage/scope; decide deployment separately after B-1..B-3
- proposed_fix: owner adds a NEW authorization record (Stage 0 is historical and stays unedited) listing D1-D10 approval, per-stage implementation authorizations with dates, and deployment status (none).
- closure_criterion: an owner authorization record exists that references each stage/scope and states deployment status.
- required_tests: none (governance).

## AL-22 | B-1, B-2, B-3, B-6 (TD-35 adoption blockers) still open
- domain: L
- source_refs: readiness doc lines 29-40, 282-315, 381-425
- status: BLOCKED-BY-DECISION
- evidence_label: CONFIRMED (doc); remote state UNVERIFIED
- evidence: docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md:31-32, 40, 381-421; bootstrap_db_publication.yml:24-27
- quote: `| 3. External GitHub prerequisites | **Not met:** B-1 (ledger branch protection) and B-2 (runner verification).`
- failure_scenario: B-1 (branch protection; without it a force-pushed valid truncation is accepted, AL-06): OPEN. B-2 (runner push/rejection behaviour verified on a disposable repo): OPEN; local bare-repo CAS demos do not prove GitHub behaviour, e.g. whether GITHUB_TOKEN can push the branch under rulesets. B-3 (adoption order, runbook §15): prepared, never executed (AL-05). B-6 (asset retention): owner decision with a deadline (AL-13). None can be closed from code, and no remote setting was checked (no network).
- severity: S2
- root_cause_hint: external prerequisites.
- depends_on / downstream_effects: AL-05, AL-06, AL-13
- owner_gate: B-1, B-2, B-3, B-6
- proposed_fix: owner runs the B-2 runbook on a disposable repo, applies B-1, executes B-3, chooses the B-6 retention rule.
- closure_criterion: evidence per blocker (log excerpts without secrets) appended to the TD register.
- required_tests: B-2 runbook (remote, owner-run).

## AL-23 | B-4 (durability evidence before state) and B-5 (legacy bootstrap retired): closure confirmed from code and test source
- domain: L
- source_refs: docs/QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md; readiness doc 221-272
- status: IMPLEMENTED-TESTED-STATIC (tests/scripts/test_td35_b4_b5_remediation.py: TestB4FailureInjection, TestB4WorkflowGuard, TestB5BootstrapRetired, TestB5V1Rejected, TestB5RepeatedPublication; not run). NOT deployed.
- evidence_label: CONFIRMED (code)
- evidence: src/pipeline/db_publication.py:736-810 (transaction held; evidence admitted and saved before `conn.commit()`; state withdrawn if the commit fails), 813-852 (publish-time check both ways), 636 (check before upload/push); pipeline.yml:357; src/pipeline/fusion_input_gate.py:120-130 (`AdmittedInput.__post_init__` refuses bootstrap/unattributed), 314-320 (`no_populate_run`)
- quote: `_check_durability_evidence(db_path, state, ledger)     # B-4: before any upload or push`; `if self.bootstrap or not self.consumed_run_id or not self.consumed_digest:`
- failure_scenario: none; both closures hold as described. Notes: (a) populate_events.yml:245-250 has no `id:`/guard on verify-durability, but a failure there stops the job before publish, so the effect is the same. (b) Because of B-5, stage 3 fuse_events exits 3 on any DB without a populate run, and pipeline.yml downstream stages still proceed (AL-01). (c) Readiness L-7 (pre-adoption durable rows without evidence would be republished) is a runbook check only, not code.
- severity: n/a
- root_cause_hint: n/a
- depends_on / downstream_effects: AL-01, AL-12
- owner_gate: deployment authorization
- proposed_fix: none
- closure_criterion: tests executed in an owner-approved sandbox.
- required_tests: existing test source (not run).

## AL-24 | Proposed TD-37 / TD-38 / TD-39 are not registered
- domain: L
- source_refs: Stage 0 §7; TD register
- status: ABSENT/NOT-IMPLEMENTED (as registered debt; proposals only)
- evidence_label: CONFIRMED (doc)
- evidence: docs/TECHNICAL_DEBT_REGISTER.md:4482-4484, 4554-4555, 4606, 4662, 4690-4691, 4774 (all "proposed"/"reserved"); highest registered heading is TD-36; docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:151
- quote: `TD-37, TD-38 and TD-39 remain proposed identifiers only.`
- failure_scenario: none; reports must not cite TD-37/38/39 as registered debt.
- severity: S3
- root_cause_hint: n/a
- depends_on / downstream_effects: none
- owner_gate: OWNER DECISION (registration)
- proposed_fix: none until the owner decides.
- closure_criterion: n/a
- required_tests: none.

## AL-25 | Workflows run project scripts without installing requirements.txt
- domain: A
- source_refs: new
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the missing install; UNVERIFIED for transitive third-party imports
- evidence: rebuild_dashboard.yml:42-48; reduce_db_size.yml:33-39; evaluate_portfolio_risk.yml:65-79; monthly_backfill.yml / migrate_phase1.yml:30-36; requirements.txt (feedparser, pandas, yfinance, requests)
- quote: rebuild_dashboard.yml `- name: Build comprehensive dashboard` / `run: python scripts/build_dashboard.py` (no install step)
- failure_scenario: reduce_database_size.py imports only stdlib (40-44), so it is fine. build_dashboard.py, migrate_registries_to_canonical.py and evaluate_portfolio_risk.py import project packages whose transitive imports were not traced. If any reaches pandas/requests/feedparser, the job fails with ImportError before publish: fail closed, no data harm.
- severity: S3
- root_cause_hint: inconsistent workflow templates.
- depends_on / downstream_effects: AL-07
- owner_gate: none
- proposed_fix: add `pip install -r requirements.txt` to every job that runs project code.
- closure_criterion: static scan: every job running `python scripts/` or `python run_*.py` has an install step (except the stdlib-only db_publication transport).
- required_tests: static workflow scan.

## AL-26 | No alerting when publication fails (TD-22)
- domain: A
- source_refs: TD-22 (monitoring reports; nothing alerts)
- status: PLAUSIBLE-DEFECT
- evidence_label: CONFIRMED (code) for the absence; INFERENCE for the impact
- evidence: .github/workflows/daily.yml:149-158 (no failure notification); pipeline.yml:379-439 (summary + exit 1 only)
- quote: daily.yml publish step has no `if: failure()` notification step
- failure_scenario: After adoption, a persistent exit 3 (e.g. `push_refused` because B-1 rules block the bot, or `upload_failed` at the B-6 asset limit) turns every daily run red, but nothing alerts. SMTP secrets exist but are only used for market alerts. News is collected on runners and discarded every run until someone looks.
- severity: S2
- root_cause_hint: TD-22.
- depends_on / downstream_effects: AL-13, AL-22
- owner_gate: none
- proposed_fix: add an `if: failure()` step that sends the existing email alert with the publication exit reason (no secrets in the body).
- closure_criterion: a failing publish produces a notification; a static test checks the step exists in daily.yml and pipeline.yml.
- required_tests: static workflow scan; unit test of the alert formatter on synthetic exit reasons.

## Mandatory check coverage (final)
Domain A
- Stage graph pipeline.yml (5, 6, 6b, 7, 8, 8b, 11/11b) and daily.yml: AL-01, AL-02, AL-10, AL-17, AL-23(b)
- Dependencies and failure propagation (`if:`, continue-on-error, exit codes): AL-01, AL-02, AL-12 (exit codes 0/1/2/3/4), AL-23(a)
- Every `|| true`: AL-03 (pipeline.yml:374, 376, 377). daily.yml:174 and archive_articles.yml:167 `git rebase --abort || true` are benign (they abort a failed rebase, and the merge/push that follows is not swallowed)
- 27 local vs 26 HEAD workflows (bootstrap only local): AL-05
- `--clobber` at HEAD vs local method: AL-04, AL-12
- archive_articles.yml / daily.yml same name: AL-08, AL-20
- monthly_backfill.yml == migrate_phase1.yml: AL-07
- Permissions, concurrency (TD-19), triggers/schedules: AL-09, AL-15, AL-16
- Secrets referenced (names): AL-16
- Opt-in gates vars.QUANT_PIT_PATH: AL-10, AL-02
- DB download/upload per workflow, race on the release asset: AL-04 (HEAD race), AL-09, AL-12
Domain L
- Publication protocol (CAS assets, checksums, ledger on `db-publication-ledger`, CAS race, recovery, D10): AL-06, AL-12, AL-13, AL-14, AL-23
- B-1/B-2/B-3/B-6: AL-22 (+AL-05, AL-06, AL-13); B-4/B-5 closure: AL-23
- CI tests reading the protected ledger; CI test command and runner: AL-18, AL-19
- Minimal permissions, runner identity, artifact retention, provenance: AL-16, AL-20 (no workflow uses `actions/upload-artifact`, so no artifact carries protected data; log retention not verifiable)
- Authorization conflict Stage 0 vs Stage 1/2: AL-21
- TD-37/38/39: AL-24
Other findings: AL-11 (input injection), AL-15 (timeouts/pinning), AL-25 (missing installs), AL-26 (no alerting)

D1-D10 conflict check: no proposed fix conflicts with D1-D10. AL-13 retention must keep every ledger-referenced asset (D10, B-6). AL-20's schema change must be a new version, never a rewrite. D10's wording names "the published `db-latest`"; scope B meets it in substance through the ledger pointer to a content-addressed asset in release `db-latest`, though the wording was never updated (S3, noted only).

## Not verifiable
- All remote GitHub state: protection/rulesets on `db-publication-ledger` (B-1), whether the branch exists on origin, default token permissions for workflows without `permissions:` (tests.yml, test_email.yml), runner push/rejection behaviour (B-2), release asset count and the 1,000-asset limit, completeness of `gh release view --json assets` at large counts, Actions log contents and retention. No network or gh CLI was allowed.
- Test outcomes: no test was run (Section 3.3). IMPLEMENTED-TESTED-STATIC items rest on test SOURCE only. Reported counts (6,395 OK; 243 OK; "61 CI tests") are REPORTED, not reproduced; the static count of real-ledger readers found here is 48.
- Whether predict.py (stage 9) switches to the PIT-label model when 8b runs (AL-10): model selection not traced.
- Per-script transaction boundaries on partial stage failure (size of the AL-01 impact).
- Transitive third-party imports of scripts run without `pip install` (AL-25).
- Protected artifacts (data/*.db, content of research/protected_tests/ledger.jsonl, D20/T6B/T7/V4/run #19): PROTECTED/INACCESSIBLE. Not opened; only the tracked path name of the ledger was listed.
- Helper scripts: none written to disk, so the tmp_al folder was never created. One inline `python -I` AST snippet (stdin, no file, text parse only) counted test methods in three test files.

