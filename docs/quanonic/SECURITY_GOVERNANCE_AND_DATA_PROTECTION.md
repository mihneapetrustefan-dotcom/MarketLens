# Security, governance and data protection

> Canonical, permanent statement of: protected research data, D20 restrictions, historical artifact
> restrictions, access boundaries, immutable evidence, secrets and API keys, fail-closed rules, git
> and release integrity, human approval requirements, auditability and research provenance.
> **No protected database or ledger was opened to write this page.** Every statement about protected
> artifacts comes from source declarations and reports.

## 1. Protected artifacts — never open, query, parse, copy into fixtures or modify

| Artifact | What it is | Where | Why protected |
|---|---|---|---|
| **D20 protected test** `exp-d20-reversal-anchor-v2-protected` | The single, frozen protected-window test of the D20 reversal hypothesis (Phase 25.9B) | `scripts/validate_d20_reversal.py`, `scripts/check_d20_readiness.py`, `docs/D20_PROTECTED_TEST_RUNBOOK.md` | A protected evaluation is valid only if opened once, on data never used for research |
| **D20 predictor** `market.return_60d` | The registered predictor (60-day return) | referenced by `validate_d20_reversal.py` and research tools; **never computed** by `run_pit_baseline.py` | Part of the frozen hypothesis |
| **D20 labels and window** | d20 labels (anchor-v2) and the protected date window | inside the production snapshot; window recorded in the ledger | d20 is never produced by `pit-study-v1`; the window may only be read from the ledger |
| **D20 ledger** | `research/protected_tests/ledger.jsonl` — single-use, hash-chained record | git-tracked | Reading it can reveal the window; writing it consumes the test |
| **Production snapshot** | `data/marketlens.db` (local copy of 2026-09-11) | gitignored | Holds the protected D20 labels and predictors |
| **Corpus v2** | `data/marketlens_corpus_v2.db` (recovered research corpus, F.6B–D executions) | gitignored | Protected/historical; frozen research record |
| **T6B** | Isolated historical recovery database (TD-20) | `<old-profile>\Documents\MarketLensRecovery\…` on the source machine; **not transferred** | Historical recovery evidence |
| **T7** | Rebuilt research database (TD-20 T7) and its first-attempt evidence | same folder, **not transferred** | Reference artifact; T9 must never overwrite it |
| **V4** | Corrected V4 baseline dataset/artifacts | `docs/QUANT_MODELS_V4_*` reports; artifacts in the recovery area | Protected research result |
| **Run #19** | The preserved `db-latest` backup from workflow run 19 (2026-11-04) | `<old-profile>\Documents\MarketLensBackups\…`, **not transferred** | Pre-repair evidence |
| Other historical / recovery databases | Any database under the recovery or backup folders | outside the repository | Same rule |

Hard-coded references to the recovery and backup folders exist in source (e.g.
`scripts/rebuild_t7_research_database.py`, `tests/research/test_t7_research_rebuild.py`). On this
laptop those paths do not exist, so the dependent tests skip. [VERIFIED 2026-11-17]

### Rules (absolute)

1. Never open, query, parse or hash a protected database or the ledger as part of normal work.
   Metadata (size, modification time) only, when verifying migrations.
2. Never use protected data as a test fixture.
3. Never open any source database writable; research tools copy prices/identities into **new**
   isolated artifacts and verify the source hash afterwards (`run_pit_baseline.py`).
4. Never compute d20 labels or `market.return_60d` outside the protected test.
5. Never run `validate_d20_reversal.py` against real data without the owner's explicit authorization —
   opening the test consumes it (`OPENING` is written to the ledger **before** any statistic).
6. When running scripts locally, always pass `--db` explicitly to a disposable copy: many scripts
   default to `data/marketlens.db` or to the corpus.

## 2. How the D20 lock works

`src/research/protected_ledger.py` keeps the lock in a git-tracked file rather than the database
("WHY THE LOCK CANNOT LIVE IN THE DATABASE"): entries are hash-chained (`entry_hash`,
`previous_hash`); `verify()` detects edits; `register`, `status`, `require_openable` and `append`
enforce: an unregistered test cannot be opened; a changed specification fingerprint cannot open the
registered test; states `REGISTERED` → `OPENING` → `CONSUMED`. `validate_d20_reversal.open_once`
writes `OPENING` before computing anything, so a crash after that point leaves the test consumed.
`MARKETLENS_PROTECTED_LEDGER` is read by `scripts/validate_d20_reversal.py` as an override of the
ledger path (tests use temporary ledgers instead). The protected test id constant
`PROTECTED_TEST_ID = "exp-d20-reversal-anchor-v2-protected"` is in
`src/research/td29_td30_remediation.py`. [VERIFIED]

Consequence for testing: several test modules read the real ledger
([TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md)).

## 3. Access boundaries

| Boundary | Rule | Enforced by |
|---|---|---|
| Research ↔ protected windows | autoresearch may not touch protected windows | `autoresearch_protected_windows`, `src/autoresearch/governance.py` |
| Research ↔ production DB | research builds isolated artifacts from read-only copies | `run_pit_baseline.py`, TD-20 T6B/T7/T9 tooling |
| Capture ↔ production DB | capture writes only its own store; `run_capture.py` refuses `marketlens.db` (`FORBIDDEN_STORES`) | `scripts/run_capture.py` |
| Pipeline ↔ broker | no scheduled step reaches portfolio, execution or IBKR | `pipeline.yml` |
| Execution ↔ real money | permanently refused | [PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md](PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md) |

## 4. Secrets and API keys

* GitHub Actions secrets (names only): `POLYGON_API_KEY`, `FINNHUB_API_KEY`,
  `ALPHA_VANTAGE_API_KEY`, `FRED_API_KEY`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`,
  `SMTP_PASSWORD`, `ALERT_EMAIL_TO`, plus the automatic `GITHUB_TOKEN`. [VERIFIED: workflows]
* No `.env` file exists in the project; `.env.example` holds placeholders only. No `*.pem`, `*.key`,
  `*.p12`, `*.pfx` or token file is in the tree. [REPORTED: environment handover; `.env` absence VERIFIED]
* The IBKR gateway stores no password; login is interactive in a browser.
* Never print, log, commit or document a secret value; documentation lists names only.
* Full catalogue and risk classes: [CONFIGURATION_AND_INTEGRATIONS.md](CONFIGURATION_AND_INTEGRATIONS.md).

## 5. Fail-closed rules (governance view)

Fail-closed is a project-wide principle: a check that cannot be shown to pass counts as failed.
The implementation points are listed in [SYSTEM_ARCHITECTURE.md §7](SYSTEM_ARCHITECTURE.md#7-failure-handling-and-fail-closed-behaviour).
Governance rules that follow from it:

* Never weaken a TD-35 fail-closed gate to make a run pass.
* Never impute: missing data stays missing; unresolvable labels are excluded with a reason.
* Never enable `QUANT_PIT_PATH` automatically.
* Never claim a test passed unless it ran in the current environment; label historical results as such.

## 6. Git and release integrity

| Concern | Current state | Target (local TD-35 Stage 2) |
|---|---|---|
| Uncommitted work | 190 entries exist only in local working trees | owner-approved commit strategy (open decision) |
| Local-only branch | `backup-before-redact` (4 commits on no remote; pre-redaction history) | never push without owner review |
| Database asset | mutable `db-latest/marketlens.db` with `--clobber` | immutable content-addressed assets |
| Pointer integrity | none | hash-chained ledger on `db-publication-ledger` + CAS |
| Branch protection | none on the ledger branch | **B-1** (owner-configured ruleset) |
| Line endings | `.gitattributes` pins `config/capture_universe_v1.json` to LF; `pipeline.yml` stored CRLF | Git for Windows on this laptop sets `core.autocrlf=true` at system scope — review before committing |

Rules: no commit, push, merge, rebase, reset, stash, checkout, branch switch, discard or clean
without the owner's explicit instruction; no workflow run or dispatch; no change to GitHub
secrets, permissions or branch protection.

## 7. Human approval requirements

| Action | Approval | Mechanism |
|---|---|---|
| Promote a model to `ACTIVE` | named human + reason | `promote_model.py --approved-by --reason` |
| Open the D20 protected test | owner | ledger single-use |
| Enable the PIT path | owner | repository variable `QUANT_PIT_PATH` |
| Re-base split-affected prices; re-measure `v1` outcomes | owner | not implemented as automatic |
| Release a challenger | human review | `src/challengers/workflow.py` |
| Execution level promotion | four-eyes (different actors) | `src/execution/governance.py`, `promotion_requests` |
| Bootstrap the publication ledger; configure branch protection | owner/operator | B-1, B-2, B-3 |
| Paper orders to IBKR | explicit gate per run | `IBKR_PAPER_ORDERING_ENABLED`, `--allow-paper-orders` |
| Commit/push, deploy, run workflows | owner | process rule |

## 8. Auditability and research provenance

* Audit tables: `execution_audit`, `order_state_history`, `autoresearch_audit`, `challenger_audit`,
  `trading_loop_audit`, `trading_mode_history`, `paper_control_actions`, `model_promotions`.
* Provenance tables of isolated artifacts: `remediation_*`, `t7_*_provenance`,
  `recovery_provenance`, `baseline_run`, `corpus_versions`, `research_snapshots`.
* Run-level evidence: `pipeline_runs`, `pipeline_run_staging` (manifests + digests),
  `pipeline_run_consumption` (`fusion-input-v1` digest) — local code.
* Reports in `docs/` follow an evidence-label convention; the technical debt register is
  append-only and is the running audit log of the project.
* `research_executions` in the corpus record frozen experiment executions with code commit,
  pre-registration hash and snapshot hash (F.6B–D).

## 9. Personal data

Project documentation must not contain personal names, account identifiers, user-profile paths or
email addresses. Broker account identifiers and personal notes exist only in private project-memory
notes outside the repository and must never be copied into it. Paths in this suite use placeholders
such as `<project>` and `<old-profile>`.

## 10. M02 safety perimeter (2026-11-18/19)

**Status: implemented locally, uncommitted, not deployed.** Verification: static checks and the owner-authorised restricted copy-run of the M02 test modules only (Option B); results in [`docs/quanonic/missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md`](missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md). Nothing here has run against IBKR, a gateway or a real database.

* **One protected-path guard** (`src/safety/protected_paths.py`): the two databases, `data/capture/**`,
  `research/protected_tests/**`, `docs/recovery/**` and `*MarketLensRecovery*` / `*MarketLensBackups*`
  directories (with `-wal`/`-shm`/`-journal` side files), matched by path components after
  `realpath`, case-insensitively, anywhere in the path. No script keeps a default that resolves to one; a
  protected path is reachable only with the explicit `--allow-protected-db` (owner or CI) and never under
  `MARKETLENS_TEST_HERMETIC=1`. Dry runs open `mode=ro`.
* **CI** (`tests.yml`): `permissions: contents: read`, hermetic flag, the git-tracked ledger removed from
  the workspace before tests. `verify_phases.yml` runs no test after downloading the production database.
  Workflow dispatch inputs reach the shell only through `env:` (no `eval`).
* **Identifiers:** the real account ids were removed from `scripts/check_gateway_account.py` (current tree
  only; Git history is decision D-NEW-HISTORY), and account ids are masked in `IBKRConfig.describe()`,
  CLI prints and `broker_session_verifications`. Two hard-coded personal profile paths were removed from
  `build_td29_td30_research_database.py`, `verify_td29_td30_research_database.py` and
  `run_v4_baseline.py`; `audit_t7_research_database.py` and `rebuild_t7_research_database.py` keep their
  pinned historical paths (owner question) but refuse them without `--allow-protected-db`.
