# M05 — Change manifest

Every file this mission created or modified in the repository (status against HEAD `50e0517`). Nothing under
`data/`, `research/`, `docs/recovery/`, the V4 files or `_m05_realdata` is ever listed: those are never staged.
Implemented locally, committed only locally, **not deployed**. Every edit preserved the file's line endings (byte
checks in `STATIC_CHECKS.md`; incident M04 I-7 not repeated).

## Code and tests

| # | File | Status | Item | What changed |
|---|---|---|---|---|
| 1 | `src/safety/protected_content.py` | new | P4 (§3.4) | one column-driven rule set that builds the SQL predicate excluding the protected D20 study (windows, horizon days, `market.return_60d`, d20/d60 labels, rows derived from d20/d60 models, protected experiments by id or name, protected tables); after the review: signals linked through `signal_contributions`/`signal_provenance`, per-model `outcome_aggregates` cohorts, `evaluation_id` link scoped to `model_*` tables (F2, F3) |
| 2 | `scripts/data_health_report.py` | modified | P4 | `data-health-v2`: the exclusion is ANDed into the orphan, pending-outcome, unknown-attribution and unique-index-readiness SQL; the report records `protected_exclusion` |
| 3 | `src/data_access/unique_index_migrations.py` | modified | P4 | `duplicate_count(..., *, extra_where="")`: keyword-only, the default is unchanged (the migration never passes it) |
| 4 | `scripts/version_comparison_report.py` | modified | P4 | `version-comparison-v2`: the exclusion applies to outcomes, attribution, memory, signal identity, evaluation contract, window reuse and the unexpectedness loader |
| 5 | `src/memory/experience.py` | modified | P4 | `load_outcomes(..., exclude_sql=None)`: optional and additive; `None` keeps the query exactly as before |
| 6 | `scripts/audit_duplicate_comparisons.py` | modified | P4 | `PROTECTED_EXPERIMENT_SQL` also excludes an experiment whose NAME contains "protected" |
| 7 | `tests/safety/test_m05_protected_content.py` | new | P4 | 13 hermetic tests on a synthetic database built with the project's schema initialisers (11 + 2 for review F2/F3) |
| 8 | `src/modeling/selection.py` | modified | P8 | `SELECTION_LABEL_NAME` / `SELECTION_LABEL_VERSION` (constants only; `candidates()` unchanged) |
| 9 | `src/trading/loop.py` | modified | P8 | `_model_governance` only: candidates by (label, version); fail closed with a message when only other definitions exist, or when the pin is empty (review F8) |
| 10 | `scripts/promote_model.py` | modified | P8 | `--label` / `--label-version` default to the pinned pair; an empty value is refused (review F8); promoting another definition is refused (exit 2); demotion unchanged |
| 11 | `tests/safety/test_m05_model_selection_pin.py` | new | P8 | 14 hermetic and static tests (12 + 2 for review F8) |
| 12 | `.github/workflows/*.yml` (27 files: every workflow except `migrate_db_to_release.yml`, which has no `uses:`) | modified | P7 | only the 56 `uses:` lines: `owner/action@<40-hex SHA> # <tag>` |
| 13 | `tests/safety/test_m05_action_pinning.py` | new | P7 | 5 static tests: pins, tag comments, the 56-reference count, trigger/concurrency fingerprints frozen from HEAD |

## Documentation

| # | File | Status | What changed |
|---|---|---|---|
| 14 | `docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` | new | P6 plan (authorises nothing) |
| 15 | `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | appended | R16 (read-only real-data diagnostics), M05 command-line changes |
| 16 | `docs/quanonic/DEPLOYMENT_AND_RELEASE_GOVERNANCE.md` | appended | §11 M05 |
| 17 | `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` | appended | §13 P8 |
| 18 | `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | appended | §11 M05 regression |
| 19 | `docs/quanonic/README.md` | section inserted before "Maintaining this suite" | "Mission M05" |
| 20 | `docs/TECHNICAL_DEBT_REGISTER.md` | appended (+40 / −0) | dated M05 entry; HEAD's blob (273,533 B, SHA-256 `7f45b7c7…`) is a byte-identical prefix |
| 21 | `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/COMMIT_RECORD.md` | modified **by M04** (post-commit result), committed as found | not edited by M05 (SHA-256 `a14dc183…` = pre-flight baseline) |
| 22 | `docs/quanonic/missions/M05_real_data_and_release_preparation_2026_12_01/*` | new | `00_MISSION_REPORT.md`, `REAL_DATA_DIAGNOSTICS.md`, `SHADOW_COMPARISON.md`, `REGRESSION_REPORT.md`, `CLOSURE_MATRIX.md`, `CHANGE_MANIFEST.md`, `STATIC_CHECKS.md`, `OWNER_DECISIONS_TOUCHED.md`, `COMMIT_RECORD.md`, `CHECKPOINT.md`, `baseline_hashes.txt`, `postflight_hashes.txt` |

## Outside the repository (never staged; listed for completeness)

`C:\Users\<user>\Documents\marketlens\_m05_realdata\20261201T115216Z\` (reports kept for the owner; database copies
and code copies deleted at post-flight), `C:\Users\<user>\Documents\marketlens\_m05_verify\` (regression copies,
deleted after each run; logs), `C:\Users\<user>\Documents\marketlens\_snapshots\pre_M05_2026_12_01\` (pre-flight
preservation), the stdlib helpers in the session scratch directory (deleted at the end).
