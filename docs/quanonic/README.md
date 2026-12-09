# Quanonic documentation

> **Quanonic** is the product brand; **MarketLens** is the technical identity (repository, Python
> packages, database names) and is never renamed.
> This folder is the canonical knowledge system of the project. It describes the **real
> implementation** as of **2026-11-17**: branch `fix-historical-retention`, HEAD
> `f224abc5689ae8b99680c19d16064ca80726d767`, plus 190 uncommitted working-tree entries that GitHub
> does not have. It was written without opening any protected database or the D20 ledger.

## Current status in one paragraph

Quanonic collects news, extracts and fuses events, measures price reactions, trains simple
interpretable models against mandatory baselines, and turns their predictions into validated
signals. It runs on GitHub Actions on the **committed** code, which still uses look-ahead-biased
legacy labels and a mutable database asset. A complete point-in-time methodology, a fail-closed
publication protocol and ten defect fixes exist **only as uncommitted local code**. **No model has
been promoted, no real-market predictive edge has been demonstrated, and real-money execution is
refused by design.** The full test suite is not safe to run on the current development machine
because protected data is present; a guarded runner is designed but not executed. Many decisions
await the owner. → [PROJECT_STATUS_AND_ROADMAP.md](PROJECT_STATUS_AND_ROADMAP.md)

## Recommended reading order

| # | Document | Audience | Purpose |
|---|---|---|---|
| 1 | [PRODUCT_AND_SYSTEM_OVERVIEW.md](PRODUCT_AND_SYSTEM_OVERVIEW.md) | everyone | what Quanonic is and is not; research vs signals vs execution |
| 2 | [SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md](SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md) | everyone, before touching anything | protected artifacts, D20, approval rules |
| 3 | [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) | engineers | packages, boundaries, fail-closed controls, versioning contracts |
| 4 | [DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md](DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md) | engineers, operators | lifecycle, every stage, all 27 workflows |
| 5 | [QUANTITATIVE_RESEARCH_ARCHITECTURE.md](QUANTITATIVE_RESEARCH_ARCHITECTURE.md) | researchers | the method end to end |
| 6 | [POINT_IN_TIME_METHODOLOGY.md](POINT_IN_TIME_METHODOLOGY.md) | researchers | every temporal-correctness contract; what is still biased |
| 7 | [MODELING_AND_EVALUATION.md](MODELING_AND_EVALUATION.md) | researchers | models, walk-forward, evaluation contract, promotion |
| 8 | [SIGNALS_OUTCOMES_AND_ATTRIBUTION.md](SIGNALS_OUTCOMES_AND_ATTRIBUTION.md) | researchers | signals, outcome `v1`/`v2`, attribution, memory |
| 9 | [EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md](EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md) | researchers | experiments, autoresearch governance, challengers |
| 10 | [PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md](PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md) | engineers | portfolio, risk, backtest, paper, broker boundary |
| 11 | [SUBSYSTEM_REFERENCE.md](SUBSYSTEM_REFERENCE.md) | engineers | catalogue of all 28 packages |
| 12 | [DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md](DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md) | engineers | databases, 227 table declarations, keys, immutability |
| 13 | [DATA_PROVENANCE_AND_SOURCE_CATALOG.md](DATA_PROVENANCE_AND_SOURCE_CATALOG.md) | researchers, engineers | providers, timestamps, corporate actions, calendars |
| 14 | [DEVELOPER_SETUP_AND_ENVIRONMENT.md](DEVELOPER_SETUP_AND_ENVIRONMENT.md) | new developers | environment, venv, conventions, commands |
| 15 | [CONFIGURATION_AND_INTEGRATIONS.md](CONFIGURATION_AND_INTEGRATIONS.md) | engineers, operators | every variable (names only) and its risk class |
| 16 | [TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md) | engineers | test architecture and the current test-safety status |
| 17 | [OPERATIONS_AND_RUNBOOKS.md](OPERATIONS_AND_RUNBOOKS.md) | operators | classified runbooks |
| 18 | [DEPLOYMENT_AND_RELEASE_GOVERNANCE.md](DEPLOYMENT_AND_RELEASE_GOVERNANCE.md) | owner, operators | GitHub Actions, publication, TD-35 prerequisites |
| 19 | [PROJECT_STATUS_AND_ROADMAP.md](PROJECT_STATUS_AND_ROADMAP.md) | owner | maturity classification and roadmap |
| 20 | [ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md](ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md) | owner | decisions made and decisions pending |
| 21 | [GLOSSARY.md](GLOSSARY.md) | everyone | terminology |
| 22 | [TRACEABILITY_MATRIX.md](TRACEABILITY_MATRIX.md) | reviewers | subsystem → files → tests → docs → reports → limitations |
| 23 | [LEGACY_DOCUMENTATION_MAP.md](LEGACY_DOCUMENTATION_MAP.md) | everyone | the 150 legacy files, categorised and statused |
| — | [DOCUMENTATION_MISSION_REPORT_2026_11_17.md](DOCUMENTATION_MISSION_REPORT_2026_11_17.md) | owner, reviewers | how this suite was built and validated |

Root-level project instructions for Claude Code: [`../../CLAUDE.md`](../../CLAUDE.md).

## Documentation map

```mermaid
flowchart TD
  R[README] --> O[Product overview]
  R --> G[Security & governance]
  O --> A[System architecture]
  A --> DF[Data flow & pipelines]
  A --> SUB[Subsystem reference]
  A --> SC[Schema catalog]
  SC --> PROV[Provenance & sources]
  DF --> QR[Quant research architecture]
  QR --> PIT[Point-in-time methodology]
  QR --> MOD[Modeling & evaluation]
  QR --> SIG[Signals, outcomes, attribution]
  QR --> EXP[Experiments & autoresearch]
  SIG --> EXE[Portfolio, risk, execution]
  G --> CFG[Configuration]
  G --> TST[Testing & QA]
  DF --> OPS[Operations & runbooks]
  DF --> DEP[Deployment & release]
  DEP --> ST[Status & roadmap]
  ST --> DEC[Decisions]
  R --> GL[Glossary]
  R --> TR[Traceability matrix]
  R --> LEG[Legacy map]
```

## Important legacy reports

The originals remain the evidence; this suite cites them. Most important:
[`TECHNICAL_DEBT_REGISTER.md`](../TECHNICAL_DEBT_REGISTER.md),
[`QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md`](../QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md),
[`QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md`](../QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md),
[`QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md`](../QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md),
[`QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md`](../QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md),
[`D20_PROTECTED_TEST_RUNBOOK.md`](../D20_PROTECTED_TEST_RUNBOOK.md). Full list:
[LEGACY_DOCUMENTATION_MAP.md](LEGACY_DOCUMENTATION_MAP.md).

## Key restrictions and governance rules

1. Never open, query, parse or modify `data/marketlens.db`, `data/marketlens_corpus_v2.db`, the
   D20 ledger `research/protected_tests/ledger.jsonl`, or the T6B, T7, V4 and run #19 artifacts.
2. Never run the unrestricted test suite on a machine holding protected data.
3. Never commit, push, merge, rebase, reset, stash, check out, switch branches, discard or clean
   without the owner's explicit instruction. Preserve all uncommitted work.
4. No deployment, publication, workflow run or dispatch; never enable `QUANT_PIT_PATH` on your own.
5. No broker connection, orders, or paper/live sessions; never set `MARKETLENS_ALLOW_REAL_ORDERS`,
   `IBKR_PAPER_ORDERING_ENABLED` or `IBKR_ENVIRONMENT=live`.
6. No secrets or personal identifiers in any output or file.
7. Never rewrite historical labels, outcomes, canonical identities or fingerprints; version new methods.
8. Never claim predictive value or a passing test without current evidence.

## Evidence classification

Used throughout the suite:

| Tag | Meaning |
|---|---|
| **VERIFIED** | directly confirmed in current source or configuration (2026-11-17) |
| **TESTED** | covered by an identified test that passed in the last recorded full run (6,639 OK, skipped = 1, source laptop, 2026-11-17 — itself REPORTED; not re-run on the current laptop) |
| **REPORTED** | present in a historical report or handover, not independently rechecked |
| **FIXTURE** | observed only on synthetic data |
| **NOT VERIFIED** | insufficient evidence |
| **OWNER DECISION** | requires the owner's explicit decision |

Pages state the tag where the distinction matters; untagged statements about code are VERIFIED
against source.

## Mission M04 (2026-11-30 / 12-01)

Models, signals, orchestration and CI — implemented and tested in disposable copies, committed locally (never
pushed), **not deployed**: [`missions/M04_models_signals_orchestration_2026_11_30/`](missions/M04_models_signals_orchestration_2026_11_30/00_MISSION_REPORT.md).
Corrections to earlier pages: [M04_DOCUMENTATION_CORRECTIONS.md](M04_DOCUMENTATION_CORRECTIONS.md).

## Mission M05 (2026-12-01)

First contact with real data, read-only: the published database was downloaded and verified, diagnosed by the four
vetted reports, and used for a shadow rehearsal of the pre-remediation code against the M04 code. Also: GitHub
Actions pinned to commit SHAs, trading-loop and promotion model selection pinned to one label definition, and a
[release and rollback plan](RELEASE_AND_ROLLBACK_PLAN.md) (a plan only). Everything is implemented locally and
committed only locally: **not deployed**. Mission record:
[`missions/M05_real_data_and_release_preparation_2026_12_01/`](missions/M05_real_data_and_release_preparation_2026_12_01/).

## Mission M06 (2026-12-02)

Release readiness: the protected predictor leaves every newly trained model (`feature-policy-v2`), protection rule
v2 for every report, proposal de-duplication, a read-only diagnosis of the missing canonical references, the ledger
bootstrap rehearsed on disposable repositories, the unique-index migration rehearsed on a real copy, an
archive-aware shadow rehearsal, and an updated [release and rollback plan](RELEASE_AND_ROLLBACK_PLAN.md). Implemented
locally; the branch is pushed only if the M06 push preconditions held; **not merged, not deployed**. Mission record:
[`missions/M06_release_readiness_2026_12_02/`](missions/M06_release_readiness_2026_12_02/).

## Mission M09 (2026-12-08)

Data expansion: a local research store that is never published, SEC EDGAR and Alpaca connectors built against
documented fixtures, the `universe-v1` rule, and an encrypted production-database publication (`db-publication-v2`).
Part A is implemented and tested locally; **not deployed**. Design:
[research/RESEARCH_STORE_DESIGN.md](research/RESEARCH_STORE_DESIGN.md). Mission record:
[`missions/M09_data_expansion_2026_12_08/`](missions/M09_data_expansion_2026_12_08/).

## Maintaining this suite

* Each topic has one canonical page; other pages link to it rather than repeating it.
* When code changes meaning, update the canonical page and the [traceability matrix](TRACEABILITY_MATRIX.md).
* Append findings to the technical debt register; never rewrite historical reports.
* Keep paths generic (`<project>`, `<old-profile>`); never add personal data or secret values.
