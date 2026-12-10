# M05 — Regression report

Every count below comes from a run that **actually happened on this laptop on 2026-12-01**, in a disposable copy,
with the command and environment stated. Nothing here is historical.

## 1. Procedure (identical to M04 `REGRESSION_REPORT.md` §1)

**Copy.** `C:\Users\<user>\Documents\marketlens\_m05_verify\<UTC timestamp>\`, built fresh for each run and deleted
after it: `src/`, `scripts/`, `tests/`, `.github/`, `config/`, `deploy/`, the root `*.py`, `README.md`,
`requirements.txt` and the single file `docs/PHASE_25_9B_PREREGISTRATION.md`. Never copied: `__pycache__`, `*.pyc`,
`*.db`, `*.sqlite*`, `*.ledger`, `*.jsonl`, any other `docs/` content, `data/`, `research/`, `.git/`, `.venv/`, and the
5 pinned files (`scripts/audit_t7_research_database.py`, `scripts/rebuild_t7_research_database.py`,
`tests/research/test_t7_research_rebuild.py`, `tests/research/test_t8_independent_verification.py`,
`tests/research/test_t7_rebuild_orchestration.py`). Source: the working tree, except run `phase0b`, whose source is
`git archive 50e0517` (§3).

**Pre-run checks (abort on any finding).** Top level equals the allowed set; `docs/` holds only the one file; no
database, ledger or `*.jsonl`; every copied text file scanned for absolute `C:\Users` paths and the repository path
(the 20 protected-touching modules are never opened by the scan). Result of every run: `problems: []`.

**Environment.** `<repo>\.venv\Scripts\python.exe`; cwd = the copy; `PYTHONPATH=<copy>;<copy>\src`,
`PYTHONDONTWRITEBYTECODE=1`, `PYTHONIOENCODING=utf-8`, `MARKETLENS_TEST_HERMETIC=1`; every other `IBKR_*`,
`MARKETLENS_*`, `QUANT_*` and `PYTHON*` variable removed; no opt-in flag.

**Command.** One process per top-level package, modules named explicitly (never discovery):
`<repo>\.venv\Scripts\python.exe -m unittest -v tests.<package>.<module> [...]`. Runner: `regress.py` (stdlib,
`python -I`, in the session scratch directory outside the repository, deleted at the end).

**Module list.** M04 §2's 222 modules (the 20 protected-touching modules and the 5 pinned files excluded), plus in
the final run the three new M05 modules: `tests/safety/test_m05_protected_content.py`,
`test_m05_model_selection_pin.py`, `test_m05_action_pinning.py`. No existing test module was changed by M05.

## 2. Classes

(a) regression caused by M05 → fixed before going on; (b) an older test updated to a new, safe contract;
(c) environmental (needs `.git`, the Windows launcher, Application Control).

## 3. Phase 0 — baseline (before any M05 edit)

| Run | Copy | Source | Modules | Tests | Result |
|---|---|---|---|---|---|
| `phase0` | `20261201T112053Z` (765 files) | working tree = HEAD `50e0517` (+ M04's `COMMIT_RECORD.md`, not in the copy) | 221 | 6,127 | see below |
| `phase0b` | `20261201T114048Z` (765 files) | `git archive 50e0517` | 31 (`scripts`) | 594 | FAILED (errors=23) |

`phase0`'s module list had dropped `tests/scripts/test_td35_scope_c_fusion_gate.py` (a transcription slip in the
runner; it is in M04's list). The whole `scripts` package was therefore re-run as `phase0b` from an export of HEAD,
so the baseline stays pre-change. **Phase 0 = `phase0` without `scripts` + `phase0b`: 222 modules, 6,163 tests,
2 skips** — identical to M04's final regression.

| Package | Modules | Tests | Result |
|---|---|---|---|
| _root | 45 | 697 | OK (skipped=1) |
| adaptive | 11 | 512 | OK |
| attribution | 3 | 134 | OK |
| autoresearch | 3 | 132 | OK |
| backtest | 10 | 300 | OK |
| capture | 4 | 146 | FAILED (failures=1) |
| challengers | 2 | 90 | OK |
| data_access | 6 | 145 | OK |
| domain | 1 | 26 | OK |
| entities | 3 | 84 | OK |
| events | 5 | 193 | OK |
| execution | 10 | 460 | OK |
| experiments | 3 | 83 | OK |
| features | 2 | 120 | OK |
| fusion | 2 | 47 | OK |
| impact | 6 | 163 | OK |
| marketdata | 5 | 94 | OK |
| memory | 2 | 92 | OK |
| modeling | 8 | 262 | OK |
| news | 4 | 107 | OK |
| outcomes | 6 | 179 | OK |
| paper | 8 | 314 | OK |
| pointintime | 1 | 34 | OK |
| portfolio | 9 | 273 | OK |
| providers | 1 | 23 | OK |
| research | 2 | 85 | OK |
| safety | 14 | 379 | OK (skipped=1) |
| scripts (`phase0b`) | 31 | 594 | FAILED (errors=23) |
| signals | 7 | 153 | OK |
| trading | 8 | 242 | OK |

### 3.1 Triage

| Test(s) | Class | Cause | Disposition |
|---|---|---|---|
| `test_td35_scope_b_publication` `test_schedules_and_concurrency_groups_are_unchanged` (23 sub-tests) | (c) | `git show HEAD:` in a copy without `.git` | the property is checked statically (`STATIC_CHECKS.md` N2) and, from M05 on, also by `test_m05_action_pinning.py` without `.git` |
| `tests.capture.test_supervisor_25_9g` `test_second_supervisor_is_refused` | (c) | Windows venv launcher (M03/M04, intermittent); no capture file changed | recorded |
| skip `_root` (1) | — | live network test, pre-existing | — |
| skip `safety` (1) | — | `TestDocumentedCounts` needs `docs/quanonic/` (outside the copy) | checked statically (`STATIC_CHECKS.md` M04-1) |

The 12 pandas Application Control errors (O-M04-1) did **not** occur. **Phase 0 verdict: no (a), no (b).** Phase 1
started after it.

## 4. Intermediate runs

| Run | Scope | Result |
|---|---|---|
| `m05fix1` (copy `20261201T113040Z`) | safety (+ new P4 module), memory, data_access, outcomes, attribution — 32 modules | 940 tests, all OK (safety: skipped=1) |
| `m05p8` (copy `20261201T113751Z`) | trading, modeling, `test_m05_model_selection_pin`, `test_dashboard_trading_loop` — 18 modules | 532 tests, all OK |

| `m05review` (copy `20261201T123117Z`) | after the review fixes: trading + `test_m05_protected_content`, `test_m05_model_selection_pin`, `test_m05_action_pinning`, `test_data_health_report`, `test_experience`, `test_schema` — 14 modules | 320 tests, all OK |

## 5. Final regression

Two full runs, same procedure as §1, module list = Phase 0's 222 + the three new M05 modules = **225**:

| Run | Copy | Code | Modules | Tests | Skips | Result |
|---|---|---|---|---|---|---|
| `final` | `20261201T121430Z` (769 files) | before the review fixes | 225 | 6,191 | 2 | only (c) |
| **`final2`** | `20261201T123712Z` (769 files) | **final code (after the review fixes)** | **225** | **6,195** | **2** | **only (c)** |

`final2` per package:

| Package | Modules | Tests (Phase 0 → final2) | Result |
|---|---|---|---|
| _root | 45 | 697 → 697 | OK (skipped=1) |
| adaptive | 11 | 512 → 512 | OK |
| attribution | 3 | 134 → 134 | OK |
| autoresearch | 3 | 132 → 132 | OK |
| backtest | 10 | 300 → 300 | OK |
| capture | 4 | 146 → 146 | FAILED (failures=1) |
| challengers | 2 | 90 → 90 | OK |
| data_access | 6 | 145 → 145 | OK |
| domain | 1 | 26 → 26 | OK |
| entities | 3 | 84 → 84 | OK |
| events | 5 | 193 → 193 | OK |
| execution | 10 | 460 → 460 | OK |
| experiments | 3 | 83 → 83 | OK |
| features | 2 | 120 → 120 | OK |
| fusion | 2 | 47 → 47 | OK |
| impact | 6 | 163 → 163 | OK |
| marketdata | 5 | 94 → 94 | OK |
| memory | 2 | 92 → 92 | OK |
| modeling | 8 | 262 → 262 | OK |
| news | 4 | 107 → 107 | OK |
| outcomes | 6 | 179 → 179 | OK |
| paper | 8 | 314 → 314 | OK |
| pointintime | 1 | 34 → 34 | OK |
| portfolio | 9 | 273 → 273 | OK |
| providers | 1 | 23 → 23 | OK |
| research | 2 | 85 → 85 | OK |
| safety | 14 → 17 | 379 → 411 (+13 protected content, +14 model-selection pin, +5 action pinning) | OK (skipped=1) |
| scripts | 31 | 594 → 594 | FAILED (errors=23) |
| signals | 7 | 153 → 153 | OK |
| trading | 8 | 242 → 242 | OK |

### 5.1 Triage

| Test(s) | Class | Disposition |
|---|---|---|
| 23 sub-tests of `test_schedules_and_concurrency_groups_are_unchanged` | (c) `.git` absent | identical to Phase 0; the property holds statically (`STATIC_CHECKS.md` N2) and in `test_m05_action_pinning.py` (PASS) |
| `test_second_supervisor_is_refused` | (c) Windows launcher | identical to Phase 0; no capture file changed |
| 2 skips | — | identical to Phase 0 |

**Verdict: no (a) regression, no (b) contract change (no existing test was modified), no unexplained failure.**
No pandas Application Control error occurred in any M05 run (O-M04-1).
