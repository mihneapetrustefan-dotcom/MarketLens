# M07 — Regression report

Every count below comes from a run that **actually happened on this laptop on 2026-12-02 (UTC)**, in a disposable
copy, with the command and environment stated. Nothing here is historical.

## 1. Procedure (M06 `REGRESSION_REPORT.md` §1, unchanged except the scan exclusion)

**Copy.** `…\marketlens\_m07_verify\<UTC timestamp>\`, built fresh from the working tree for each run and deleted
after it: `src/`, `scripts/`, `tests/`, `.github/`, `config/`, `deploy/`, the root `*.py`, `README.md`,
`requirements.txt` and the single file `docs/PHASE_25_9B_PREREGISTRATION.md`. Never copied: `__pycache__`, `*.pyc`,
`*.db`, `*.sqlite*`, `*.ledger`, `*.jsonl`, any other `docs/` content, `data/`, `research/`, `.git/`, `.venv/`, and the
5 pinned files.

**Pre-run checks (abort on any finding).** Top level equals the allowed set; `docs/` holds only the one file; no
database, ledger or `*.jsonl`; every copied text file outside `tests/adaptive/` scanned for absolute `C:\Users`
paths and the repository path — **new in M07 (PN-1): the scan skips `*t7*`, `*t8*`, `*v4_*` and `first_baseline.py`**
(the exclusion was tested before use: it matches `v4_baseline.py`, `v4_feature_audit.py`, `first_baseline.py`);
completeness check (every `tests/**/test_*.py` outside `tests/adaptive/` is run or is one of the 20 excluded
modules; no protected module planned).

**Environment.** `<repo>\.venv\Scripts\python.exe`; cwd = the copy; `PYTHONPATH=<copy>;<copy>\src`,
`PYTHONDONTWRITEBYTECODE=1`, `PYTHONIOENCODING=utf-8`, `MARKETLENS_TEST_HERMETIC=1`; every other `IBKR_*`,
`MARKETLENS_*`, `QUANT_*`, `PYTHON*`, `SMTP_*`, `GITHUB_*`, `GH_*` and `*_API_KEY`/`*_TOKEN`/`*_SECRET` variable removed;
no opt-in flag.

**Command.** One process per top-level package, modules named explicitly (never discovery):
`<repo>\.venv\Scripts\python.exe -m unittest -v tests.<package>.<module> [...]`. Runner: `regress.py` (stdlib,
`python -I`, outside the repository; its text was recovered from the M06 runner and adapted; deleted at the end).

## 2. Classes

(a) regression caused by M07 → fixed before going on; (b) an older test updated to a new, safe contract;
(c) environmental (needs `.git`, the Windows launcher, Application Control).

## 3. Runs

| Run | Copy | Tree | Modules | Tests | Skips | Result |
|---|---|---|---|---|---|---|
| `phase0` | `20261202T120958Z` (775 files) | HEAD `d14de76` (Phase 0 baseline) | 230 | 6,261 | 2 | only (c) — = M06 `final2` |
| `merged` | `20261202T123354Z` (775 files) | the merged index before commit A (= commit A's code) | 230 | 6,261 | 2 | only (c), failures identical to `phase0` |
| `m07a` | `20261202T130213Z` (targeted) | Phase 4 code: trading + modeling packages, the 2 new modules, 9 related safety/scripts modules (27 modules) | 27 | 718 | 0 | 1 failure in a new test's own source check (§4) |
| `m07a2` | `20261202T130558Z` (targeted) | the 2 new modules after the fix | 2 | 27 | 0 | OK |
| `final` | `20261202T130843Z` (777 files) | Phase 4 code before the independent review | 232 | 6,288 | 2 | only (c), failures identical to `phase0` |
| `m07r` | `20261202T191143Z` (targeted) | after the review fixes: trading package + `test_m07_loop_protected_gate`, `test_m06_feature_policy`, `test_m05_model_selection_pin`, `test_m04_orchestration`, `test_execution_perimeter` | 13 | 387 | 1 | OK |
| **`final2`** | `20261202T191355Z` (777 files) | **final code (commit B content, after the review fixes)** | **232** | **6,295** | **2** | **only (c)**, failures identical to `phase0` |

All copies passed the pre-run checks (`[]`, completeness check included) and were deleted after their run.

Per package (`final2`; Phase 0 → final): every package has the same test count and result as Phase 0 except
**safety: 22 → 24 modules, 477 → 511 tests** (+34: `test_m07_loop_protected_gate` 20, `test_m07_model_identity_fp2`
14), OK (skipped=1). `capture` FAILED
(failures=1) and `scripts` FAILED (errors=23) exactly as in Phase 0.

## 4. Triage

| Test(s) | Class | Disposition |
|---|---|---|
| 23 sub-tests of `tests.scripts.test_td35_scope_b_publication…test_schedules_and_concurrency_groups_are_unchanged` | (c) `.git` absent in the copy | identical in every full run; the property holds statically (`STATIC_CHECKS.md` W1, W2) |
| `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` | (c) Windows venv launcher | identical in every full run; no capture file changed |
| 2 skips | — | the live-network test (`_root`), `TestDocumentedCounts` (needs `docs/quanonic/`) — identical |
| `m07a`: `test_m07_model_identity_fp2…test_the_single_split_path_uses_the_same_identity` | defect in the NEW test | its source check `'version="v1",'` also matched `dataset_version="v1",` (not an identity); fixed with a word-boundary regex plus a positive count of the policy identity; `m07a2` OK |

**Class (b) contract change (1):** `tests/safety/test_m04_models_signals.py`
`test_pit_models_get_their_own_identity_version` — a NEW model now carries the `-fp2` identity (owner decision
O-M06-13); the test still asserts that the pre-policy map is unchanged and that legacy and point-in-time identities
differ (one assertion added, none removed). Every existing eligibility test (`tests/trading/test_loop_lifecycle.py`)
passes unchanged. No other existing test was modified; no assertion was loosened.

**Verdict: no (a) regression, no unexplained failure.** No pandas Application Control error occurred in any M07 run.
