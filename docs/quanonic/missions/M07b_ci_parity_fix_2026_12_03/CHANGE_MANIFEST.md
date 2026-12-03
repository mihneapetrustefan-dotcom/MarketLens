# M07b — Change manifest

One commit (**C**) on `quanonic-local-m01-m03`, parent `0c120cd…`. Explicit path list below; nothing else changes.
Line endings are each file's own (`requirements.txt` CRLF in the working tree; the others LF).

| # | Path | +/− | Change | Why |
|---|---|---|---|---|
| C-1 | `requirements.txt` | +12/−0 (append) | `PyYAML==6.0.3` with a dated comment in the file's style (pinned, appended after the last block) | Fix 1: CI installs exactly this file; 4 test modules import `yaml` at module level (+1 through them). 6.0.3 is the version in the development `.venv` (`pip show pyyaml`) |
| C-2 | `scripts/signal_horizon_status.py` | +13/−3 | `add_db_arguments(parser, required=False, …)`; `parser.error(…--db…)` (exit 2) unless `--scenario`; `guard_path` whenever `--db` is given | Fix 2, **remedy (a)** — reason below |
| C-3 | `tests/safety/test_m07b_requirements_cover_imports.py` | new | the import-coverage guard (5 tests) and the scenario-mode tests (4 tests) | §5.4 recurrence guard; §6 remedy (a) tests |
| C-4 | `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | +36/−0 (append) | §14: the CI-parity run as a required step before any push to a branch with an open PR | §7.5 |
| C-5 | `docs/TECHNICAL_DEBT_REGISTER.md` | +20/−0 (append) | the M07b entry (prefix byte-identical) | §7.5 |
| C-6 | `docs/quanonic/missions/M07_pre_merge_finalisation_2026_12_02/COMMIT_RECORD.md` | +45/−0 | committed **as found** (the M07 push result section) | brief §8.1 |
| C-7 | `docs/quanonic/missions/M07b_ci_parity_fix_2026_12_03/*` | new | the M07b deliverables | brief §9 |

**Not changed:** `tests/adaptive/test_signal_boundary.py` — with remedy (a) its failing test
`test_the_scenarios_run_without_a_database` passes **unchanged** (it already ran scenario mode without `--db`), so the
one owner-approved exception was not needed for an edit (the file was only read: lines 440–480 around the one test, and its
import and module-level helper lines). No workflow, no other script, no other test, no guard module.

## Fix 2: why remedy (a)

Evidence (static trace, `CHECKPOINT.md`): in `scripts/signal_horizon_status.py`, `main()` with `--scenario` calls
`scenarios(now)` and returns **before** `_open(args.db)`, the only place the script connects to SQLite.
`scenarios()` builds in-memory fixtures with `HorizonIntelligence`/`HorizonPolicy`
(`src/adaptive/horizon_intelligence.py`) and `TargetEstimator`/`ExpectedReturnEstimate`/`target_answer_for_request`
(`src/adaptive/target_estimation.py`); neither module contains `sqlite3` or any connection call, and their imports are
`src.adaptive.horizon_inventory` (only `is_protected` / `PROTECTED_HORIZONS` used) and domain dataclasses. Every
`sqlite3` use in the other imported modules (`horizon_inventory`, `model_inventory`, `signal_availability`) is inside
a function that takes a `conn` and runs only in the database modes; no module opens a connection at import.

Runtime proof (TESTED, `test_m07b_requirements_cover_imports.py`): scenario mode exits 0 with `sqlite3.connect`,
the script's `_open`, `resolve_db` and any `open_readonly` patched to raise; every other mode without `--db` still
exits 2 naming `--db`; a protected `--db` (a synthetic file at `<tmp>/data/marketlens.db`) is refused (exit 2,
unchanged file) with `--scenario` and with `--horizons`. The M02 tests of `tests/safety/test_stage_scripts_db.py`
(missing `--db` → exit 2; no protected default; protected path refused) pass unchanged. Same pattern as the existing
`scripts/audit_research_integrity.py` (`required=False`, "required unless --negative-controls").

## Import guard design (§5.4)

`ast` only (no module imported). Files: `src/`, `scripts/`, `tests/`, root `*.py`; never parsed: names matching
`t7`, `t8`, `v4_`, and `first_baseline.py`; the protected-touching test modules are parsed for import names only.
Classification: standard library (`sys.stdlib_module_names`), first-party (root modules and packages, and the modules
and packages directly under `src/` and `scripts/`), third-party (the rest). Mappings, documented in the module:
`yaml` → `PyYAML`; `numpy` is provided by the listed `pandas` (a hard dependency of `pandas==3.0.5`; pinning numpy
itself is owner question O-M07b-1); optional allow-list for imports always guarded by `try/except ImportError`:
empty today (`requests`, the only guarded third-party import, is listed anyway).

## Owner question

| Id | Question |
|---|---|
| O-M07b-1 | `numpy` is imported directly (4 files) but not pinned: it is installed as a hard dependency of `pandas==3.0.5`, and a fresh install resolved `numpy` 2.5.5 while the development `.venv` has 2.5.2. Pin `numpy` explicitly in `requirements.txt` (the file's own reproducibility rule), or keep it transitive (the guard documents the mapping)? |
