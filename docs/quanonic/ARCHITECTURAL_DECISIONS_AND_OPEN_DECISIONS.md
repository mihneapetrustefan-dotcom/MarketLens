# Architectural decisions and open decisions

> Consolidated decision record. Part A lists decisions already made (with their source). Part B lists
> every decision that still requires the owner. **Nothing in Part B is decided by this document.**
> Each open decision records context, options, technical consequences, risk, status and whether owner
> approval is required (it always is).

## Part A — decisions made

| ID | Decision | Source |
|---|---|---|
| A1 | Database lives in a GitHub Release asset, not in git | `migrate_db_to_release.yml` (retired), register TD-21 |
| A2 | Research pipeline: one download, one upload, stages `continue-on-error` and idempotent | `pipeline.yml` header |
| A3 | Point-in-time correctness is structural; new methods are versioned beside legacy, never overwriting | `src/pointintime/view.py`, quant engine report |
| A4 | Never impute; unresolvable values are excluded with a reason | project-wide; `pit_study.py`, `dataset.py` |
| A5 | Mandatory baselines; a model is deployable only if it beats all baselines with an adequate sample | `src/modeling/engine.py`, `ModelEvaluation.is_deployable` |
| A6 | Promotion only by a named human with a reason; no automatic promotion | `src/modeling/promotion.py` |
| A7 | Real money structurally impossible in this phase (three layers) | `src/execution/safety.py` |
| A8 | Capture in a dedicated local database; capture cannot submit orders | `src/capture/schema.py`, `src/capture/stack.py` |
| A9 | Protected D20 test is single-use, locked in a git-tracked hash-chained ledger | `src/research/protected_ledger.py` |
| A10 | Archives are durable (pushed) before a database without their rows becomes current | register 2026-11-12 |
| A11 | A stage replaces only rows it owns; consumers fail closed on upstream errors | register 2026-11-12 |
| A12 | Feature inputs follow the same availability rule as the research database | register 2026-11-12 |
| A13 | TD-35 Stage 0 owner decisions **D1–D10** recorded as approved (decision clock = actual `predicted_at`; evidence-based timing; **retain `report_set` identity — no production switch to `fingerprint`**; never verified history for bounded reconstruction; freeze `fusion_timeline` as a diagnostic; immutable report versions; no `stored_at` for now; preserve first-seen timestamps; isolated V5 replay approved in principle; durable for official history) | `docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md` |
| A14 | Content-addressed publication with CAS pointer (Scope B) chosen over a single concurrency group and over check-before-upload | register 2026-11-10 twelfth entry |
| A15 | Legacy `legacy_unattributed` fusion bootstrap permanently retired (B-5) | B-4/B-5 report |
| A16 | Walk-forward is the default validation (local); single split kept as `--validation single` | quant engine report |

## Part B — open owner decisions

### B-PIT. Adoption of the point-in-time pipeline
* **Context:** PIT labels, outcomes `v2` and walk-forward exist locally; scheduled default still
  trains on look-ahead-biased `v1` labels.
* **Options:** (1) enable `QUANT_PIT_PATH` after commit/merge and run in parallel; (2) keep legacy
  and run PIT only in isolated research; (3) defer.
* **Consequences:** enabling adds steps 6b/8b/11b; measured performance will fall because part of the
  legacy score was leakage; dashboards keep `v1` until promoted.
* **Risk:** without adoption, all scheduled model evidence remains invalid; with adoption, the
  first GitHub run of these steps is unverified (parsed only).
* **Status:** OPEN. **Owner approval required.**

### B-LABEL. Production label definition
* **Context:** under `pit-session-v1`, `d1` spans 2 sessions and excludes every regular-hours and
  close-margin event; how many real events that removes is unmeasured.
* **Options:** `d1`; `d5`; another window; accept or revisit regular-hours exclusion (would need a
  new, versioned definition).
* **Consequences:** determines training target, coverage and comparability; changing it later is a
  new version.
* **Risk:** low coverage (d1) versus slower feedback (d5).
* **Status:** OPEN. **Owner approval required.**

### B-OUT. Outcome method `v2` adoption
* **Context:** `v2` writes rows only (`--no-aggregates`); aggregates and dashboards use `v1`; stored
  `v1` rows may be mis-measured.
* **Options:** (1) re-measure stored subjects under `v2` (new rows, `v1` kept); (2) accept `v1`
  history and use `v2` going forward; (3) promote `v2` to aggregates/dashboards.
* **Consequences:** comparability, attribution and memory inputs change.
* **Risk:** continuing `v1` keeps cross-horizon error and wrong reference dates in downstream stages.
* **Status:** OPEN. **Owner approval required.**

### B-REBASE. Re-basing split-affected instruments
* **Context:** a recorded basis break now stops the instrument's main series from advancing.
* **Options:** re-fetch and re-base the instrument history (rewrite of price history); leave frozen;
  exclude instruments.
* **Consequences:** a rewrite of stored prices affects every dependent label/outcome; needs revisions.
* **Risk:** silent fabricated returns (if mixed) versus stale coverage (if frozen).
* **Status:** OPEN. **Owner approval required.**

### B-BASELINE. Real-data baseline authorization
* **Context:** `scripts/run_pit_baseline.py` requires an authorized, non-protected source and a stated
  protected window (or an explicit attestation that none exists); the only local databases are protected.
* **Options:** authorize a specific source and window; build a new non-protected dataset first; defer.
* **Consequences:** first possible evidence for or against predictive value.
* **Risk:** using a protected source would contaminate the protected test.
* **Status:** OPEN. **Owner approval required.**

### B-TD35. Publication prerequisites B-1, B-2, B-3, B-6
* **Context and consequences:** [DEPLOYMENT_AND_RELEASE_GOVERNANCE.md §4](DEPLOYMENT_AND_RELEASE_GOVERNANCE.md#4-open-prerequisites--none-is-complete).
* **Options:** B-1 ruleset choice; B-2 disposable-repo verification; B-3 adoption window; B-6 retention K.
* **Risk:** merging Stage 2 without B-1/B-2/B-3 makes workflows fail closed or allows truncation.
* **Status:** all OPEN. **Owner approval and owner action required.**

### B-GUARD. Paper-account guard for capture
* **Context:** `IBKR_ENVIRONMENT` is a declaration; nothing checks which account the gateway session
  actually holds. A read-only `accounts()` call exists.
* **Options:** (a) record and flag the account per session, never refuse; hard-refuse only in the
  trading layer; (b) capture refuses to run on a non-paper account; (c) guard only the
  execution/config layer, leaving capture without a record of the account.
* **Consequences:** (a) keeps data and provenance; (b) may lose a session's data; (c) loses provenance.
* **Risk:** a live session used for capture without being recorded.
* **Status:** OPEN (options offered earlier; owner deferred). **Owner approval required.**

### B-MDATA. Market-data plan
* **Context:** paper account receives delayed data; 0 qualifying real-time sessions of 20 needed;
  IBKR describes capped snapshot billing; a bounded validation harness exists
  (`scripts/validate_market_data_billing.py`), never executed.
* **Options:** bounded snapshot test; subscribe to bundles; alternative provider; defer.
* **Consequences:** cost; whether intraday research can mature.
* **Risk:** billing surprises if run without ceilings (the harness refuses without them).
* **Status:** OPEN. **Owner approval required.**

### B-CAPTURE. Capture reactivation
* **Context:** task disabled on the source laptop, not registered on this laptop; must never run on
  two machines at once; needs a daily gateway login.
* **Options:** register on this laptop (`capture_task.ps1 install`, then `start`); keep off.
* **Consequences:** local writes to the capture store; IBKR session usage.
* **Status:** OPEN. **Owner approval required.**

### B-COMMIT. Commit strategy for the 190 uncommitted entries (plus this documentation)
* **Context:** 61 modified + 133 untracked files exist only in local working trees; GitHub lacks them.
* **Options:** one reviewed branch per mission (TD-35 Stage 2; 2026-11-12 fixes; PIT transformation;
  documentation); a single consolidated branch; staged PRs.
* **Consequences:** durability of the work; CI exposure (CI reads the ledger, runs the full suite);
  line-ending review needed (`core.autocrlf=true` on this machine).
* **Risk:** loss of work while uncommitted; merging Stage 2 before B-1/B-2/B-3.
* **Status:** OPEN. **Owner approval required.**

### B-BRANCH. Fate of `backup-before-redact`
* **Context:** local-only branch, 4 commits on no remote; name suggests pre-redaction history; not
  inspected.
* **Options:** keep local; archive privately; delete after review; never push without review.
* **Risk:** pushing could publish redacted material.
* **Status:** OPEN. **Owner approval required.**

### B-TEST. Safe local test strategy
* **Context:** unrestricted suite unsafe here; v2 sandbox pre-flight failed 3 checks; remediation
  (filtered git history, exact git allowlist, protected control files, full before/after verification)
  proposed, not implemented.
* **Options:** approve remediation then run guarded; rely on CI only; move protected data off the
  development machine.
* **Status:** OPEN. **Owner approval required.**

### Other open items recorded in reports
* **TD-36 historical backfill** of `events.ingestion_time` — not authorised. OPEN.
* **TD-35 Stage 3–4** (report versions, canonical versioning, freezing `fusion_timeline` writes) —
  not started. OPEN.
* **Q1–Q6** implementation questions of TD-35 Stage 0 (content-equality recipe timing, fusion-decision
  equality, meaning of canonical `ingested_at`, sentiment recomputation evidence, one-run durability
  lag, historical features) — see `docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md` §6.
* **TD-33** — extend the verifier's NYSE table beyond 2026-12-31 before 2027. OPEN (maintenance).
