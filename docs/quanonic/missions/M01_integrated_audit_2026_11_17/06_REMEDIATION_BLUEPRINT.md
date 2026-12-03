# 06 — Remediation blueprint

> Mission M01 plan for the implementation missions that follow. **No code was changed by M01.** Every file, function
> and line reference below comes from the static audit (see the evidence column of
> [`01_MASTER_BACKLOG.md`](01_MASTER_BACKLOG.md)) and must be re-read by the implementing session before editing.
> Constraints for every package:
> - **Additive and versioned.** A change of meaning is a new version beside the old one. No historical label, outcome,
>   canonical identity or fingerprint is rewritten. No `DROP`, no in-place rebuild, no `UPDATE` of settled history.
> - **Hermetic tests only.** Every new test builds its own `tempfile.TemporaryDirectory()` or `:memory:` database. It must
>   never resolve `data/`, `research/protected_tests/`, `data/capture/` or any `*.db` in the repository. It uses fake
>   brokers and transports only and needs no network. WP-1 adds a shared guard that makes this mechanically enforced
>   (§WP-1 step 1).
> - **D1–D10 are constraints.** Any fix touching their scope is marked owner-gated and is in an `OG-*` package.
> - **Verification status.** Test execution is not authorized on this laptop today (B-TEST). Each package therefore says
>   which verification is possible now (static only) and what it needs after B-TEST.

## Overview

| Package | Name | Items | Severity mix | Depends on | Estimated size (one Claude Code session each) |
|---|---|---|---|---|---|
| **WP-1** | Safety perimeter: execution gates, protected-data boundaries, CI | 39 | 10 S0 · 1 S1 · 20 S2 · 8 S3 | none (B-TEST, D-NEW-CI-LEDGER for verification/one step) | large: ~25 files, ~60 new tests; split into 1a/1b if the session runs long |
| **WP-2** | Append-only and idempotent writers | 21 | 4 S1 · 17 S2 | WP-1 (connection helper) | medium-large: ~15 files, additive tables, ~35 tests |
| **WP-3** | Data, identity and price-input correctness | 24 | 8 S1 · 15 S2 · 1 S3 | WP-1 | medium-large: ~18 files, new rule-set versions, ~40 tests |
| **WP-4** | Model, signal and outcome correctness, research guards | 26 | 8 S1 · 11 S2 · 7 S3 | WP-2, WP-3 | medium-large: ~20 files, ~40 tests |
| **WP-5** | Orchestration, observability, integrity and documentation | 28 | 1 S1 · 9 S2 · 18 S3 | WP-1 (CI part) | medium: workflows + docs + 2 scripts, ~15 tests |
| OG-1 | PIT adoption | 15 | S1-heavy | B-PIT, B-LABEL; WP-2 (QB-192), WP-5 (QB-002) | small code, large review |
| OG-2 | Outcome v2 promotion | 3 | S1 | B-OUT; WP-4 | small |
| OG-3 | Commit strategy and TD-35 Stage 2 adoption | 11 | S2 | B-COMMIT, B-TD35, D-TD35-AUTH; WP-1, WP-5 | process-heavy |
| OG-4 | TD-35 Stage 3–4: report and canonical versioning | 9 | S1/S2 | D3, D5, D6, Q1–Q3, D-NEW-IDENTITY-PRUNE, D-NEW-NEWS-PATH; OG-3 | large (design approved separately) |
| OG-5 | Broker, capture and market data | 2 (+ WP-1 code) | S2/S3 | B-GUARD, B-MDATA, B-CAPTURE; WP-1 | small code, owner operations |
| OG-6 | Re-basing | 1 | S2 | B-REBASE; WP-3 | medium |
| OG-7 | Policy decisions (thresholds, cash, workflow dedup, licensing) | 6 | S2/S3 | the D-NEW-* decisions | small |

---

## WP-1 — Safety perimeter (all S0 items)

**Objective.** No order and no protected-data access can happen through a default, a forgotten flag, a self-declared
label or a CI run. Every dangerous path needs an explicit, verified argument and fails closed.

**Items.** S0: QB-137, QB-155, QB-156, QB-157, QB-159, QB-194, QB-202, QB-013, QB-210, QB-216. Others: QB-009, QB-138,
QB-140, QB-141, QB-142, QB-143, QB-144, QB-146, QB-147, QB-150, QB-158, QB-160, QB-161, QB-162, QB-163, QB-164, QB-165,
QB-166, QB-167, QB-168, QB-169, QB-170, QB-171, QB-172, QB-173, QB-175, QB-176, QB-177, QB-180.

**Design, in implementation order.**

1. **Protected-path guard (new module `src/safety/protected_paths.py`).** Provide `resolve_db(path, *, apply: bool, allow_protected: bool=False)`:
   - Refuse with exit 2 when `path` is missing, or when it resolves (with `os.path.realpath`, case-folded on Windows) to `data/marketlens.db`, `data/marketlens_corpus_v2.db`, anything under `research/protected_tests/` or `data/capture/`, unless `allow_protected=True` is passed by an explicitly named owner command.
   - When `apply` is false, return a read-only URI connection (`file:{path}?mode=ro`).
   - Add a test-only environment flag (e.g. `MARKETLENS_TEST_HERMETIC=1`, set in `tests/__init__.py` and in `tests.yml`) under which any attempt to resolve a protected path raises.
   - Fixes QB-194 and is the base for QB-157 and QB-216.
2. **Pipeline scripts (36 scripts with `DEFAULT_DB`).** Remove the default, so `--db` becomes required (exit 2 with a message), and route every connection through `resolve_db`. Move schema DDL behind `--apply`: `fuse_events.py:409-412` and `src/pipeline/fusion_input_gate.py:265-284` currently create tables and commit before the dry-run check. `run_daily.py` and `run_weekly_backfill.py` take a `--db` argument instead of the hard-coded `DB_PATH` (`run_daily.py:74`); the workflows pass it explicitly. (QB-194)
3. **Durable gates on every order path.** Create one factory in a new module, `src/execution/safety_factory.py::build_execution_safety(conn, actor)`:
   - It loads `TradingModeStore` (`src/trading/mode.py`), requires the mode to resolve to PAPER, applies the durable kill switch, and fails closed when the store is unreadable.
   - `scripts/run_ibkr.py:160`, `scripts/run_execution.py:151` and `scripts/run_operations.py:140` use it instead of `ExecutionSafety(actor=...)`.
   - `run_execution.py --kill-switch` writes through `TradingModeStore`.
   - The loop re-reads the kill switch immediately before each submit (QB-140).
   - (QB-155, QB-140)
4. **Approval binding at the execution boundary.** Add a `bind_approval(decision, request, now)` function used by both CLIs (`risk_verdict_for` in `run_ibkr.py:321-385` and `run_execution.py:296-356`) and by `src/execution/intake.py::from_decision`. It requires all of:
   - an approved change for the same instrument **and side**;
   - quantity ≤ |approved target − current|;
   - limit price within the configured band;
   - the same account and portfolio/strategy;
   - `now − decision.as_of ≤ max_age`;
   - a decision not yet consumed. Consumption is a new additive table `risk_decision_consumption(decision_id, instrument_id, intent_id, consumed_at)` with a UNIQUE key on (decision_id, instrument_id).

   Also:
   - `build_request` sets `decision_id` on the `IntentRequest`, so it is recorded on the order (QB-156).
   - Intake never falls back to `target_quantity` when a `quantities` map is supplied: a missing instrument is rejected with `no_actionable_delta` (QB-137).
   - Intent expiry is enforced in `PreTradeValidator` (QB-172).
   - (QB-156, QB-137, QB-138, QB-172)
5. **`--dry-run` is read-only.** In both CLIs, `--dry-run` is mutually exclusive with `--submit`, `--reconcile`, `--resolve-unknown` and `--kill-switch` (an argparse error). It builds `ExecutionService` with no repository on a read-only connection and skips `initialize_execution_schema`. The same applies to the loop, paper, backtest and risk CLIs, whose dry runs currently write rows (merged in QB-194). (QB-157)
6. **Paper-account verification (execution side; decision-independent).** In `IBKRGateway.connect()` and before every `submit_order` (`gateway.py:604-650`):
   - Query the session's accounts. Require the target account to be reported by the server as paper **and** to match the paper prefix. Refuse on mismatch, an unknown answer or several candidate accounts.
   - Persist the verification (account id masked, method, time) in an additive `broker_session_verifications` table.
   - The CLI flag no longer overrides `IBKR_PAPER_ORDERING_ENABLED`: both are required (QB-160).
   - Confirmation replies are allow-listed by message id, and anything else is rejected (QB-165).
   - Without `IBKR_ACCOUNT_ID`, the real transport registers no account (QB-162).
   - (QB-159, QB-160, QB-162, QB-165)
7. **Order lifecycle correctness.**
   - A cancel stays `CANCEL_REQUESTED` until the venue confirms it (QB-158).
   - Any failure after the request was sent maps to UNKNOWN (QB-164).
   - Unknown-order resolution searches executions by client order id before declaring FAILED (QB-167).
   - Restore loads every non-terminal order and every idempotency key, regardless of the 10,000 limit (QB-169).
   - A venue open-order duplicate check plus a single-writer lease cover both the CLIs and the loop (QB-170).
   - `run_execution.py` rebuilds its ledger from `execution_fills` or refuses `--submit` (QB-171).
   - Mock history uses broker id `ibkr-mock` and publication refuses a DB containing it (QB-168).
8. **Portfolio arithmetic.** These are new versions; old proposals stay attributable.
   - SHORT signals get `target_weight = -w` in both sizing strategies, as `fixed_fraction v2` (QB-142).
   - Concentration, volatility and drawdown are evaluated on the projected book (QB-143).
   - Skipped hard scopes produce `INSUFFICIENT_DATA` (QB-144).
   - Paper sizing nets out working orders (QB-146).
   - Paper control commands are persisted (QB-147).
   - P&L agreement compares like with like (QB-150).
   - Health inputs report "not assessed" instead of a hard-coded True (QB-141).
9. **Capture read-only hardening (code only; capture stays off).**
   - `ReadOnlyTransport.request()` allow-list, and the resolver is re-wrapped (QB-161).
   - The order path refuses the capture port (QB-175, code half).
   - The gateway quote honours the delayed/realtime marker, requesting field 6509 (QB-173).
   - Symmetric skew bound (QB-176).
   - Shared pacing bucket per gateway (QB-177).
10. **CI and documentation safety.**
    - `tests.yml`: add `permissions: contents: read`. Ledger tests get a synthetic temp ledger, per decision D-NEW-CI-LEDGER, option (a) prepared. `DEFAULT_LEDGER` resolution raises under the hermetic flag (QB-202).
    - `verify_phases.yml`: no unittest step after downloading the DB (QB-013, D-NEW-VERIFY-PHASES).
    - Workflow inputs pass through `env:` and are never `eval`'d (QB-009).
    - Protected-DB test guards become an explicit opt-in flag instead of "file exists" (QB-216).
    - The README "local run" section is replaced by the safe runbook (QB-210).
    - Account identifiers are removed from `scripts/check_gateway_account.py` and masked in prints (QB-163). Git history is D-NEW-HISTORY.
    - Test scenario builders move from `tests/` to `src/` (QB-180).
    - IBKR numeric configuration errors raise (QB-166).

**Schema changes (all additive, new tables only).** `risk_decision_consumption`, `broker_session_verifications`.
Rollback means ignoring the new tables (no reader depends on them before the code that writes them). Both are created
behind `--apply`.

**Backward compatibility.**
- CLIs that relied on the default `--db` now fail with a clear message. This is intended, and the runbook gives the new command.
- `fixed_fraction v1` proposals stay readable.
- Old orders without `decision_id` stay valid history.

**Hermetic tests to add (examples, each with temp dirs and fake transports).**
- Every script refuses a missing `--db`, and refuses a path named like `data/marketlens.db` inside a temp dir.
- `--dry-run` leaves a synthetic DB byte-identical: compare SHA-256 before and after, for every CLI.
- Kill switch set in `TradingModeStore`, then `run_ibkr.py --submit` against a fake transport: no `place_order` call.
- Approval binding: one negative test each for side, quantity, account, strategy, age, reuse, and a missing decision id.
- The intake scenario from QB-137 (working order covers A, B actionable): exactly one order for B.
- A fake gateway reports a live account: submission refused and recorded; several accounts: refused.
- Confirmation reply with an unknown message id: rejected.
- Cancel acknowledged but not confirmed: state is `CANCEL_REQUESTED`.
- A post-send connection reset: UNKNOWN, never resubmitted.
- SHORT signal: negative target weight and a SELL intent.
- Static test: every call site of `place_order` in `src/` and `scripts/` passes through `build_execution_safety` and `bind_approval` (AST scan).
- Hermetic flag set: resolving any protected path raises.

**Documentation to update.** `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` (gate set, binding, paper
verification), `OPERATIONS_AND_RUNBOOKS.md` (new `--db` requirement), `TESTING_AND_QUALITY_ASSURANCE.md` (hermetic
flag), the root README (safe run section), and an append-only register entry.

**Risks.**
- Operator scripts outside the repository that call the CLIs without `--db` will break, by design.
- The account-type field returned by the IBKR session must be confirmed against a fake fixture built from IBKR's documented response shape, because no live call is allowed.
- CI changes only take effect once committed (OG-3).

**Verification possible now.** Static only: AST call-site scan, grep that no script keeps `DEFAULT_DB`, and review.
Runtime: after B-TEST.

---

## WP-2 — Append-only and idempotent writers (RC-01)

**Objective.** Re-running any stage on the same input produces the same rows, and no writer destroys history
(AC-1.6, AC-2.4).

**Items.** QB-024, QB-025, QB-030 (child-row reconciliation only; the D6 report versions are OG-4), QB-042, QB-044,
QB-045, QB-046, QB-054, QB-079, QB-082, QB-118, QB-120, QB-123, QB-189, QB-191, QB-192, QB-193, QB-195, QB-196,
QB-197, QB-241.

**Design.**
1. **Shared connection helper (new module)** `src/data_access/connection.py::open_pipeline_db(path, *, apply)`:
   - Built on WP-1's `resolve_db`, with `busy_timeout`, explicit transactions, and `PRAGMA foreign_keys=ON` for new connections.
   - The FK pragma becomes report-only for existing tables: run `foreign_key_check` and log, never fail on legacy rows.
   - (QB-189)
2. **Fusion.**
   - Make `contradiction_id` deterministic, from (canonical_event_id, type, field, report_a, report_b), written with `INSERT … ON CONFLICT DO NOTHING`. Existing duplicates stay; add a `fusion_contradictions_dedup_v1` view (QB-044).
   - Review cases use `ON CONFLICT(review_id) DO UPDATE` and never touch `resolved` or `created_at` (QB-045).
   - Resolutions go in a new append-only table `fusion_contradiction_resolutions`. `determine_corroboration_state` filters resolved contradictions, as a **new derivation version** `corroboration-v2`, with v1 outputs kept (QB-046).
   - `fusion_timeline` is **not** touched (D5).
   - A re-run snapshot test covers QB-054.
3. **Research tables.**
   - Stage 6 deletes only the label names it writes, and logs differing recomputations to a new `research_label_revisions` table (QB-192).
   - Child rows of a rewritten study are deleted in the same transaction (QB-079).
   - `pit_event_baselines` gets an immutable-once-final rule plus a `pit_event_baseline_revisions` table (QB-082).
   - `research_features`: add a new versioned table `research_features_v2` keyed by (observation, name, feature_version), with no rewrite of the old one; or log revisions first if the owner prefers the smaller step (QB-191).
4. **Outcomes, attribution and memory.**
   - The outcome "agrees" predicate includes `inputs_digest`, `abnormal_return` and `error` (`src/outcomes/pipeline.py:531`) (QB-118).
   - Attribution re-diagnoses a subject whose stored attribution was made on a non-settled outcome, and replaces that method's rows in one transaction, with a revision row (QB-120).
   - Memory identity includes the outcome and attribution versions as a new memory version (QB-123).
5. **Execution and governance stores.**
   - `execution_fills` uses `ON CONFLICT(fill_id) DO UPDATE` for commission fields only, and the fallback fill id becomes deterministic (QB-195).
   - Governance `INSERT OR REPLACE` sites become append-only with revision rows (QB-196).
   - `signals.signal_identity_hash` gets an additive UNIQUE index, after a duplicate audit **on a disposable copy** (QB-241).
   - `predictions` gets a UNIQUE (trained_model_id, observation_id) index with explicit supersession (QB-193).
6. **Archive and retention.**
   - The legacy `NewsDatabase.archive_old_articles` is deprecated (it raises, pointing to the script) (QB-024).
   - Raw payloads are archived before any prune (QB-025).
   - Retention keeps every report while any archive file is unreadable (QB-042).
   - A static owner-module test enforces one writer per table (QB-197).
   - Child-row reconciliation is applied in `EventRepository.save(commit=True)` too (QB-030, partial).

**Migration plan.** New tables and indexes only. Each `CREATE UNIQUE INDEX` is preceded by a duplicate-count query run by
the migration itself; if duplicates exist it refuses and reports, and never deletes. Version strings:
`corroboration-v2`, `research-labels-own-source-v1`, `memory-v2`, `attribution-v2`.

**Rollback.** The new tables are ignored by older code. The versions are opt-in for readers until promoted.

**Tests.** A double-run equality test per stage (snapshot every table except `fusion_timeline`); a test that a
resolution persists across runs; that labels of another source survive stage 6; that a NaN-free revision row is written
on a changed recomputation; that PENDING then settled triggers re-attribution; that the duplicate-audit refusal works.

**Documentation.** `DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md` (new tables, owner module per table),
`SIGNALS_OUTCOMES_AND_ATTRIBUTION.md`, and a register entry.

**Risks.** A UNIQUE index on a populated production table can only be created after the owner runs the audit on a
disposable copy. The fusion `corroboration-v2` changes canonical attributes for new rows, so it is versioned.

**Verification now.** Static only.

---

## WP-3 — Data, identity and price-input correctness

**Objective.** Inputs are correct before they reach labels and features: entities, event types, denials, dedup groups and
prices (RC-07, RC-08, RC-10).

**Items.** QB-019, QB-020, QB-021, QB-022, QB-023, QB-026, QB-027, QB-033, QB-034, QB-037, QB-038, QB-039, QB-047,
QB-050, QB-060, QB-061, QB-062, QB-063, QB-067, QB-068, QB-070, QB-092, QB-250, QB-254.

**Design.**
1. **News.**
   - The canonical sync never changes `duplicate_of` of an existing `news_articles` row (QB-019).
   - Cross-source groups move to a new append-only `article_clusters` link table (`cluster-v1`), and `duplicate_of` is left NULL for cross-source members (QB-020, QB-021).
   - URL-less articles are refused with a named reason (QB-022).
   - Provider and publisher become separate columns, and Google News stores the `<source>` publisher (QB-023, QB-027).
   - Per-source fetch outcomes are recorded per run, with bounded retry (QB-026).
2. **Entities and events.**
   - Mention position goes into a versioned link table. PRIMARY is chosen from the title position; until then multi-entity roles are UNKNOWN and excluded from single-instrument studies with a named reason (QB-033).
   - Event rules use word-boundary regexes, as rule set `taxonomy-v2` beside v1 (QB-034).
   - Entity links record `created_at`, resolver and registry version (QB-037).
   - Resolver context uses token boundaries (QB-038).
   - Credibility gets a versioned tier table and a docstring fix (QB-039).
3. **Fusion text and determinism.**
   - Denial and retraction markers use word boundaries and a negation window, and denial detection no longer forces merges, as `denial-markers-v2` (QB-047).
   - Ties are broken on sorted report ids (QB-050).
4. **Prices.**
   - `check_vintage` runs whenever the fetched range overlaps stored sessions, and an open vintage is honoured on every path (QB-060).
   - The connector returns a failure status, and coverage is recorded only on success, which fixes the SPY 403 silent coverage (QB-061).
   - The daily fetch is capped at the last session whose `close_available_at` ≤ now (QB-062).
   - Minute fetches are refused while a daily vintage is open (QB-063).
   - Valuation and the backtest clock use `close_available_at` (QB-067).
   - The benchmark uses `plan_daily_fetch` (QB-068).
   - Consumers filter by source (QB-070).
   - A new feature input rule version adds bar finality and the basis guard (QB-092).
   - Verifier holidays come from `src/marketdata/calendar.py`, with a coverage test (QB-250, before 2027-01-01).
   - `--archive-dir` is explicit in `compute_features.py` (QB-254).

**Versioning.** `cluster-v1`, `taxonomy-v2`, `denial-markers-v2`, `entity-links-v2`, `feature-inputs-v2`. All v1 rows are
kept. Downstream consumers pick a version explicitly; defaults change only through OG-1.

**Tests.** Known-answer tests: "issues" is not litigation; "market correction:" is not a retraction; a multi-entity title
picks the correct PRIMARY; a failed fetch is not coverage; a partial-day bar is excluded; a split during a
non-incremental fetch opens a vintage; a URL-less article is refused; Google News publisher extraction works.

**Documentation.** `DATA_PROVENANCE_AND_SOURCE_CATALOG.md`, `POINT_IN_TIME_METHODOLOGY.md` (feature inputs v2), and a
register entry.

**Risks.** New versions shrink coverage, by design. Event-type v2 changes study membership only when OG-1 promotes it.

**Verification now.** Static only.

---

## WP-4 — Model, signal and outcome correctness; research guards

**Objective.** Evaluation and selection cannot be contaminated or mislabelled, and every downstream identity carries its
versions (RC-09, RC-13).

**Items.** QB-077, QB-083, QB-088, QB-089, QB-091, QB-093, QB-094, QB-095, QB-096, QB-101, QB-105, QB-111, QB-112,
QB-113, QB-121, QB-122, QB-126, QB-127, QB-129, QB-130, QB-131, QB-132, QB-190, QB-249, QB-253, QB-255.

**Design.**
1. **Training.**
   - Purge on the label's availability time, the close publication (QB-077, QB-088).
   - Exclude PIT rows whose stored cutoff differs from the observation cutoff, with a named reason (QB-083).
   - `cluster_count` is computed from the answered rows (QB-089).
   - `DECISION_STUMP` is rejected at configuration time until a fitter exists (QB-091).
   - `fit_ridge` receives the family (QB-093).
   - `BASELINE_RANDOM` draws are seeded per row (QB-094).
   - The deployed columns are persisted and differences flagged (QB-101).
   - The `model_evaluations` migration raises inside an open transaction instead of committing silently (QB-190).
2. **Model identity and selection.**
   - The PIT specification gets its own model id/version (QB-096).
   - `--experimental` selection and promotion filter on (label_name, label_version); `predict.py` takes `--label-version` (QB-095).
   - Prediction rows record model status (QB-111).
3. **Signals.**
   - A separate `validation_config_version` column; `signal_id` and the identity hash derive from one tuple, as a new identity version (QB-105).
   - As-of status comes from a transition log (QB-112).
   - Unknown horizon or specification is excluded with a counted reason (QB-113).
4. **Outcome consumers.**
   - Attribution identity includes the outcome method version, and dashboards filter by version and subject kind (QB-121).
   - Memory bands use an expanding window, as `memory-v2` (QB-122).
5. **Research guards.**
   - `code_version` carries a dirty marker and digest (QB-126).
   - The experiment cache key includes code version (QB-127).
   - The challenger window must start after the originating test window (QB-129).
   - Window reuse is checked by interval overlap (QB-130).
   - The protected-window check fails closed on missing bounds (QB-131).
   - The leakage guard refuses unclassified fields (QB-132).
   - The duplicate-comparison audit runs on a disposable copy (QB-253).
6. **Features.**
   - The cache key includes a digest of the context fields each feature reads; bump the feature version (QB-249).
   - RSI gets a docstring fix or `rsi_14 v2` (QB-255).

**Tests.**
- Two contexts that differ only in event history give different novelty values.
- A challenger on an overlapping window is refused.
- An unclassified field is refused.
- Legacy and PIT models are selected separately.
- `cluster_count` equals the answered clusters.
- The single-split purge uses the published close.
- Version-aware attribution rows coexist for v1 and v2.

**Documentation.** `MODELING_AND_EVALUATION.md`, `EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md`, `SIGNALS_OUTCOMES_AND_ATTRIBUTION.md`.

**Risks.** New identity versions affect dashboards, so dashboard queries must name versions explicitly (AC-8.2).

**Verification now.** Static only.

---

## WP-5 — Orchestration, observability, integrity and documentation

**Objective.** A failure is visible and stops its dependants. Integrity checks run on a schedule. The documentation matches
the code and the deployed state.

**Items.** QB-001, QB-002, QB-003, QB-010, QB-011, QB-014, QB-015, QB-018, QB-036, QB-057, QB-058, QB-078, QB-097,
QB-187, QB-188, QB-203, QB-208, QB-209, QB-213, QB-240, QB-243, QB-244, QB-245, QB-246, QB-248, QB-251, QB-252, QB-256.

**Design.**
1. **`pipeline.yml`.**
   - Gate s09 on s07, s10 on s09, s11 on s10, s03 on s02, s06 on s05 and s07 on s06. Steps skipped by dependency are reported as such (QB-001).
   - Count s06b, s08b and s11b in the verdict (QB-002).
   - Give the dashboard step an id and drop `|| true` (QB-003).
   - Add an `if: failure()` alert with the existing email helper, with no secrets in the body (QB-015).
   - Add a read-only orphan/FK audit step before publish, report-only first (QB-188, QB-187).
   - Add a scheduled report-only calibration/drift job (QB-097).
   - Archiving is conditional on canonical sync success (QB-018).
2. **Hygiene.**
   - `timeout-minutes` per job, actions pinned to SHAs, `pip install -r requirements.txt` in every job that runs project code, and `permissions` blocks everywhere (QB-010, QB-011, QB-014).
   - Ledger entries record `GITHUB_WORKFLOW_REF` and `GITHUB_SHA` (QB-203).
3. **Code.**
   - Batched lookups in populate and fusion (QB-036, QB-057).
   - Incremental event-study build keyed on an inputs digest (QB-078).
   - `id_map[...]` lookups fail closed (QB-058).
   - True insert counts (QB-240).
   - Strict JSON in the dashboard (QB-248).
   - Archive-scan bounds (QB-256).
4. **Documentation.** These are new correction notes in `docs/quanonic/`; the historical reports are not edited.
   - Catalogue §5 gets a "Deployed?" column (QB-208).
   - The root README body is replaced with a pointer (QB-209).
   - Migration sites are listed (QB-213).
   - The decision count is corrected (QB-243).
   - Register by-reference notes, append-only, for QB-244, QB-245 and QB-246.
   - Unused tables are documented (QB-251).
   - A recovery runbook is added (QB-252).
   - The FK count is fixed (QB-187).

**Tests.** Workflow-parsing tests: s09 has an `if:` on s07; the verdict loop includes s06b, s08b and s11b; no `|| true`
on push; every job has `timeout-minutes`. A strict-JSON test for the dashboard. A static doc test that counts equal the code.

**Risks.** Gating may skip downstream stages more often, which is intended. Alerts need the existing email secret, set by the
owner.

**Verification now.** Static workflow parsing could run as a pure-text check without importing project code, but it
counts as test execution, so it stays under B-TEST.

---

## Owner-gated packages

| Package | After which approvals | Content | Key design notes |
|---|---|---|---|
| **OG-1 PIT adoption** | B-PIT, B-LABEL; WP-2 (QB-192), WP-5 (QB-002) | Enable `QUANT_PIT_PATH` and make 8b the evaluated path. Legacy stages 5–6 stay as the legacy version (QB-071…QB-076 stay documented as legacy). `evaluate_signals` scores against the model's label version (QB-114). PIT-features become the default only for PIT models (QB-056, QB-066, QB-084, QB-035). | No rewrite of `research_labels`. The first GitHub run is inspected by the owner. |
| **OG-2 Outcome v2** | B-OUT; WP-4 | Aggregates and dashboards display the chosen method version. Optionally re-measure stored subjects as new v2 rows (QB-115, QB-116, QB-232). | QB-120 fixed first (PENDING re-attribution). |
| **OG-3 Commit and Stage 2 adoption** | D-TD35-AUTH, B-COMMIT, B-TD35 (B-1, B-2, B-3, B-6) | Staged commits in dependency order, with the WP-1 CI fix first (QB-202) and a line-ending review. Then B-2 on a disposable repository, B-1, the B-3 window, and B-6 retention (QB-004, QB-007, QB-198, QB-200, QB-201, QB-204, QB-205, QB-207, QB-214, QB-215, QB-226). | A partial commit breaks every workflow (QB-215): the publication code and the workflows that call it go in one change. |
| **OG-4 Report and canonical versioning** | D6/Q1 (recipe), Q2, Q3, D3, D5, D-NEW-IDENTITY-PRUNE, D-NEW-NEWS-PATH; OG-3 | TD-35 Stage 3–4: `report_availability` and `report_versions` (QB-043, QB-030 remainder), the canonical `ingested_at` meaning (QB-028), the TD-36 backfill decision (QB-032), superseded report_set ids marked through TD-20 transitions (QB-049), the Q2 recipe (QB-051), and the `fusion_timeline` freeze and key collision (QB-048). Also TD-18 (QB-040) and the news path (QB-016). | Separate design approval required (Stage 0 §7). |
| **OG-5 Broker, capture and market data** | B-GUARD, B-MDATA, B-CAPTURE; WP-1 | The capture-side account policy (a/b/c) (QB-174), billing ceilings in capture (QB-179), and a bounded snapshot test. | The execution-side paper verification is already in WP-1. |
| **OG-6 Re-basing** | B-REBASE; WP-3 | A new price vintage per affected instrument, with dependent labels and outcomes recomputed as new versions or revisions (QB-069). | Never in place. |
| **OG-7 Policy decisions** | D-NEW-THRESHOLDS, D-NEW-CASH-POLICY, D-NEW-WORKFLOW-DEDUP, D-NEW-LICENSING | Confidence ceiling vs floor (QB-103, QB-106); cash constraint (QB-145); duplicate workflows (QB-005, QB-006); licensing (QB-029). | Each change is a new versioned policy. |

## What M01 did not plan

- **Profitability or alpha targets.** None are set: AC-1…AC-11 in [`05`](05_ACCEPTANCE_CRITERIA_PROPOSAL.md) are correctness criteria only.
- **The guarded test runner (C1–C4).** It is frozen by the owner and is not redesigned here; [`07`](07_VERIFICATION_CONSTRAINTS.md) lists options only.
