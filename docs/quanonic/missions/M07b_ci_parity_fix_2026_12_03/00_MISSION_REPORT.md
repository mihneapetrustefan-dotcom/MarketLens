# M07b — CI-parity fix for the open pull request: mission report

**Status: COMPLETE** (the push result is in `COMMIT_RECORD.md`). Implemented locally and pushed only as a branch;
**not merged, not dispatched, not deployed.** The pull request's `tests.yml` re-runs on GitHub automatically after
the push; its result was not observed by M07b (no `gh`, no API).

## 1. What failed on GitHub and why

The PR run of `tests.yml` (`0c120cd`, Python 3.12): 7,048 tests, `FAILED (failures=1, errors=5, skipped=203)`.
Cause: the local regression was not CI-identical — the development `.venv` had PyYAML, which `requirements.txt` never
listed (5 import errors), and the 20 protected-touching modules were never run locally, one of which called
`signal_horizon_status.py --scenario` without `--db` (exit 2 since M02).

## 2. Fix 1 — PyYAML (TESTED)

`requirements.txt` + `PyYAML==6.0.3` (the `.venv` version; appended in the file's pinned style). Recurrence guard
`tests/safety/test_m07b_requirements_cover_imports.py`: a static `ast` scan of every import in `src/`, `scripts/`,
`tests/` and root `*.py` (T7/T8/V4 names never parsed; protected-touching modules parsed for import names only); every
third-party module must map to a listed distribution (`yaml`→`PyYAML`; `numpy` via its listed provider `pandas`;
optional always-guarded imports allow-listed — none today). **Proof:** with HEAD's `requirements.txt` the guard FAILS
(`{'yaml': [...]} != {}`); with the fix it passes.

## 3. Fix 2 — remedy (a) (TESTED)

`--scenario` provably opens no database (static trace: it returns before the script's only `sqlite3` open and uses
two modules with no database access; runtime: passes with `sqlite3.connect`, `_open`, `resolve_db` patched to fail),
so `--db` is optional only there; every other mode still exits 2 without `--db`, and a protected `--db` is refused
with and without `--scenario`. `tests/adaptive/test_signal_boundary.py` needed **no edit** (its test passes
unchanged). The M02 tests of `test_stage_scripts_db.py` pass unchanged.

## 4. Verification

| Run | Result |
|---|---|
| Targeted (`.venv` copy) | new module 9 tests + `test_stage_scripts_db` OK; the 5 yaml modules 108 tests, only the 23 known git sub-tests (no `.git` in that copy) |
| **CI-parity** (fresh 3.12.10 venv from `requirements.txt`, exact `tests.yml` commands) | **7,013 tests, `FAILED (failures=2, errors=2, skipped=220)`**, registry check exit 0; all 6 CI problems fixed; the 4 non-ok items are the Windows launcher case and 3 copy-scope items that passed on GitHub — **none would fail on GitHub** (`CI_PARITY_RUN.md`) |
| Full local regression (M07 procedure + the new module) | **233 modules, 6,304 tests, 2 skips**, only the known environmental failures (launcher; 23 git sub-tests) |
| Static checks | see `CHECKPOINT.md` |

## 5. Commit C and push

See `COMMIT_RECORD.md`.

## 6. Open

O-M07b-1 (pin `numpy`?). Not verified: the GitHub re-run itself; the 3 pinned T7/T8 modules and the research files
under `docs/` in a local CI-parity run (outside the brief's copy scope); the M07 open questions O-M07-1…4 are
unchanged. No evidence of any predictive or trading value.
