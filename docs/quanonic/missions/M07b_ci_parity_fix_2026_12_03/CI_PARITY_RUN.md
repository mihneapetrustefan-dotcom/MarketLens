# M07b — CI-parity run (brief §3.4, §7.2)

A run of the suite **exactly as `.github/workflows/tests.yml` runs it**, on this laptop, 2026-12-03, in
`_m07b_ci\20261203T175208Z\` (outside the repository). Logs kept in `_m07b_ci\20261203T175208Z\logs\`; the copy and the
virtual environment were deleted afterwards. Evidence: TESTED (this run) and VERIFIED (comparison with the GitHub log
the owner saved as `job-logs.txt`, outside the repository).

## 1. Setup

| Item | Value |
|---|---|
| Python | **3.12.10** (`py -3.12`, the system 3.12; CI: `actions/setup-python` `python-version: '3.12'`, i.e. the latest 3.12 patch on `ubuntu-latest` — the patch level may differ) |
| Environment | a FRESH `venv` in the workspace; `python -m pip install -r requirements.txt` from the copy root (exit 0; network to PyPI only, during the install). Nothing else installed (`tests.yml` installs nothing else). The development `.venv` was not touched |
| Installed (`pip freeze`, 26 packages) | the 4 pinned requirements (`feedparser==6.0.14`, `pandas==3.0.5`, `yfinance==1.7.0`, `requests==2.34.2`) + **`PyYAML==6.0.3`** + their dependencies (e.g. `numpy==2.5.5`, `python-dateutil`, `tzdata`, `lxml`, `curl_cffi`, `protobuf`, …). Note: the development `.venv` has `numpy` 2.5.2; a fresh install resolves 2.5.5 (numpy is not pinned: O-M07b-1) |
| Copy | 898 files of the working tree: `src/`, `scripts/`, `tests/` (all, `tests/adaptive/` included), `.github/`, `config/`, `deploy/`, root `*.py`, `README.md`, `requirements.txt`, `docs/quanonic/`, `docs/PHASE_25_9B_PREREGISTRATION.md`. Never copied: `data/`, `research/`, `docs/recovery/`, the V4 files, the 5 pinned T7/T8 files, `.git/`, `.venv/`, databases, `*.jsonl`, `*.ledger`, `__pycache__` |
| Pre-run checks | top level = the allowed set; `docs/` = the two allowed entries; no database, ledger, JSONL; absolute-path / repository-path scan of all 898 text files: **0 problems**; 5 matches classified as the owner-acknowledged local user path inside M03–M05 mission documents (documentation text, O-M06-11; not code, not read by any test) |
| Git | `git init` in the copy + one commit (`-c user.name/user.email` placeholders, `core.autocrlf=false`), **no remote** (`git remote` empty), no network — so the `git show HEAD:` sub-tests run as on CI |
| Environment of the run | `MARKETLENS_TEST_HERMETIC=1` (the `tests.yml` job env), `PYTHONPATH=src`; removed: every `IBKR_*`, `MARKETLENS_*` (then the hermetic flag set), `QUANT_*`, `GITHUB_*`, `GH_*`, `SMTP_*`, `PYTHON*` and `*_KEY`/`*_TOKEN`/`*_SECRET`/`*_PASSWORD` variable; `HTTP(S)_PROXY`/`ALL_PROXY` = `http://127.0.0.1:9` (during the tests only); `PYTHONIOENCODING=utf-8` (Linux runners default to UTF-8; recorded difference) |
| Commands (cwd = copy root) | `python -m unittest discover -s tests -t . -v`, then `python src/check_registry_collisions.py` — the two `tests.yml` run steps |

## 2. Result

| | GitHub (PR run, `0c120cd`) | CI-parity run (working tree with the M07b fixes) |
|---|---|---|
| Tests run | 7,048 | **7,013** |
| Result | `FAILED (failures=1, errors=5, skipped=203)` | `FAILED (failures=2, errors=2, skipped=220)` |
| Registry-collision step | (not reached: the step before failed) | **exit 0** |
| Duration | 291 s | 1,688 s (Windows) |

**The six CI problems are fixed:** the 5 `tests/scripts` modules import and pass (`test_archive_durability` 12,
`test_pipeline_fail_closed` 4, `test_td35_b4_b5_remediation` 20, `test_td35_scope_b_publication` 55,
`test_publication_hardening` 12 — all `ok`; 0 `No module named 'yaml'`), and
`tests.adaptive.test_signal_boundary.TestDiagnosticIsReadOnly.test_the_scenarios_run_without_a_database` is `ok`. The
`git show HEAD:` sub-tests (`test_schedules_and_concurrency_groups_are_unchanged`) pass thanks to the disposable git
repository. The 9 new M07b tests pass.

## 3. Every non-ok item, classified

| Test | Local | GitHub (same files) | Failure line (only) | Classification |
|---|---|---|---|---|
| `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` | FAIL | passed (CI's summary counts exactly 1 failure, the scenario test) | `AssertionError: False is not true` | **environment (Windows venv launcher)**, known since M03; passes on Linux |
| `tests.adaptive.test_f6b_frozen_experiment.TestProtectedHorizonSealed.test_the_handoff_excludes_it` | ERROR | ok | `FileNotFoundError: … docs\PHASE_25_9I_F6B_HANDOFF.json` | **copy scope**: the brief's copy holds only `docs/quanonic/` and `docs/PHASE_25_9B_PREREGISTRATION.md`; GitHub's checkout has the whole `docs/` |
| `tests.adaptive.test_f6b_frozen_experiment.TestQualificationGate.test_the_handoff_names_the_canonical_gate` | ERROR | ok | same | copy scope |
| `tests.adaptive.test_research_discipline.TestPreRegistrationHonoured.test_the_preregistration_exists` | FAIL | ok | `AssertionError: False is not true` | copy scope (a research document outside the copy; not read further, brief §3.4) |

None of the three copy-scope items is in a file M07b changed, and all three passed on GitHub in the failing run itself,
so they cannot fail there now. **No item would also fail on GitHub: the push is not blocked.**

## 4. Counts reconciled with the GitHub log (test by test, names and statuses only)

* Present on GitHub, absent here: the 3 pinned T7/T8 modules (144 tests; never copied, brief §3.4) and the 5
  `_FailedTest` placeholders of the import errors.
* Present here, absent on GitHub: the 103 tests of the 5 modules that now import, and the 9 new M07b tests.
* Status changes: 15 tests of `test_m04_orchestration` / `test_m04_provenance_and_versions` that GitHub SKIPPED
  (they skip when `yaml` is missing) now run and pass — they will run on GitHub too; about 60 tests of
  `test_f6b_frozen_experiment`, `test_f6c_calibration`, `test_f6d_feature_information`,
  `test_research_snapshot_integrity` pass on GitHub but SKIP here (their research files under `docs/` are outside the
  copy scope) — this and the T7/T8 exclusion explain the higher local skip count (220 vs 203).

## 5. What this run does NOT prove

* The result on GitHub's Linux runner itself: the PR's `tests.yml` re-runs automatically on the push; it was not
  observed here (no `gh`, no API).
* The 3 pinned T7/T8 modules and the research files under `docs/` (not in the copy), nor the Linux-only behaviour of
  the launcher test.
* Any predictive or trading value.
