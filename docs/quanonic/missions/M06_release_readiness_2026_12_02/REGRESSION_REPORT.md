# M06 — Regression report

Every count below comes from a run that **actually happened on this laptop on 2026-12-01/02 (UTC)**, in a
disposable copy, with the command and environment stated. Nothing here is historical.

## 1. Procedure (M05 `REGRESSION_REPORT.md` §1, unchanged)

**Copy.** `…\marketlens\_m06_verify\<UTC timestamp>\`, built fresh for each run and deleted after it: `src/`,
`scripts/`, `tests/`, `.github/`, `config/`, `deploy/`, the root `*.py`, `README.md`, `requirements.txt` and the single
file `docs/PHASE_25_9B_PREREGISTRATION.md`. Never copied: `__pycache__`, `*.pyc`, `*.db`, `*.sqlite*`, `*.ledger`,
`*.jsonl`, any other `docs/` content, `data/`, `research/`, `.git/`, `.venv/`, and the 5 pinned files. Source: the
working tree.

**Pre-run checks (abort on any finding).** Top level equals the allowed set; `docs/` holds only the one file; no
database, ledger or `*.jsonl`; every copied text file outside `tests/adaptive/` (and not one of the 20
protected-touching modules or a `*t7*`/`*t8*`/`*_v4_*` name) scanned for absolute `C:\Users` paths and the repository
path; **new in M06: a completeness check** — every `tests/**/test_*.py` outside `tests/adaptive/` must be either in the
run list or one of the 20 excluded modules, every planned module must exist, and no protected module may be planned.
Its first use aborted run `phase0` before anything ran: the runner's own list had flattened
`tests/execution/ibkr/` (3 modules). Corrected; the re-run is the baseline below.

**Environment.** `<repo>\.venv\Scripts\python.exe`; cwd = the copy; `PYTHONPATH=<copy>;<copy>\src`,
`PYTHONDONTWRITEBYTECODE=1`, `PYTHONIOENCODING=utf-8`, `MARKETLENS_TEST_HERMETIC=1`; every other `IBKR_*`,
`MARKETLENS_*`, `QUANT_*`, `PYTHON*`, `SMTP_*`, `GITHUB_*`, `GH_*` and `*_API_KEY`/`*_TOKEN`/`*_SECRET` variable removed;
no opt-in flag.

**Command.** One process per top-level package, modules named explicitly (never discovery):
`<repo>\.venv\Scripts\python.exe -m unittest -v tests.<package>.<module> [...]`. Runner: `regress.py` (stdlib,
`python -I`, outside the repository, deleted at the end; SHA-256 in `CHECKPOINT.md`).

**Module list.** M05's 225 modules (M04 §2's 219 + 3 M04 + 3 M05; the 20 protected-touching modules and the 5 pinned
files excluded), plus in the final run the five new M06 modules (`tests/safety/test_m06_feature_policy.py`,
`test_m06_protection_v2.py`, `test_m06_proposal_dedup.py`, `test_m06_missing_refs.py`, `test_m06_unique_indexes.py`).

## 2. Classes

(a) regression caused by M06 → fixed before going on; (b) an older test updated to a new, safe contract;
(c) environmental (needs `.git`, the Windows launcher, Application Control).

## 3. Phase 0 — baseline (before any M06 edit)

Run `phase0`, copy `20261201T225416Z` (769 files), working tree = HEAD `d15421e` (+ M05's `COMMIT_RECORD.md`, not in
the copy): **225 modules, 6,195 tests, 2 skips** — identical to M05's `final2`.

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
| safety | 17 | 411 | OK (skipped=1) |
| scripts | 31 | 594 | FAILED (errors=23) |
| signals | 7 | 153 | OK |
| trading | 8 | 242 | OK |

Triage: (c) only — the 23 sub-tests of `test_td35_scope_b_publication.test_schedules_and_concurrency_groups_are_unchanged`
(`git show HEAD:` without `.git`; the property is checked statically, `STATIC_CHECKS.md` S5, and by
`test_m05_action_pinning.py`) and `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused`
(Windows venv launcher, intermittent since M03). The 2 skips are the live-network test (`_root`) and
`TestDocumentedCounts` (needs `docs/quanonic/`). No pandas Application Control error. **No (a), no (b).**

## 4. Intermediate runs (targeted, working tree)

| Run | Scope | Result |
|---|---|---|
| `m06a`, `m06a2` | `test_m06_feature_policy` | first: 1 error (the test's temporary DB still open: `predict.py` did not close its connection on the new refusal path — fixed in the script); then 15 OK |
| `m06b`, `m06b2` | `test_m06_protection_v2`, `test_m05_protected_content`, `test_m06_feature_policy`, `test_data_health_report`, `test_m04_models_signals` | first: 103 tests, 1 failure (a wrong expectation in the new test: the audit groups by snapshot fields); then 17 OK |
| `m06c`, `m06c2` | experiments, data_access, autoresearch packages + `test_m06_proposal_dedup`, `test_table_owners` | first: 376 tests, 1 failure → class (b): `tests/experiments/test_engine_and_safety.py` `WRITABLE` gains `experiment_proposal_log`; then experiments 83 OK |
| `m06d` | `test_m06_missing_refs` | 11 OK (after the fixture stopped inserting a NULL `event_id` into a NOT NULL column) |
| `m06f`, `m06f2` | `test_m06_unique_indexes` | first: 3 failures (the training fixture had no `signals` table, so one index was `absent_table`); then 9 OK |
| `m06review` (copy `20261202T101844Z`) | after the review fixes: experiments, modeling, trading packages + the 5 M06 modules, `test_m05_protected_content`, `test_data_health_report`, `test_m05_model_selection_pin`, `tests/scripts/test_train_models`, `test_train_walk_forward`, `test_run_pit_baseline` — 30 modules | 756 tests, all OK |

## 5. Final regression

Two full runs, same procedure as §1; module list = Phase 0's 225 + the 5 new M06 modules = **230**:

| Run | Copy | Code | Modules | Tests | Skips | Result |
|---|---|---|---|---|---|---|
| `final` | `20261201T234320Z` (775 files) | before the independent review | 230 | 6,256 | 2 | only (c) |
| **`final2`** | `20261202T102432Z` (775 files) | **final code (after the review fixes)** | **230** | **6,261** | **2** | **only (c)** |

Both copies passed the pre-run checks (`[]`, completeness check included) and were deleted after the run. Per package
(`final2`):

| Package | Modules | Tests (Phase 0 → final) | Result |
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
| experiments | 3 | 83 → 83 | OK (one class-(b) assertion change, §4) |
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
| safety | 17 → 22 | 411 → 477 (+19 feature policy, +17 protection v2, +10 proposal de-dup, +11 missing refs, +9 unique indexes) | OK (skipped=1) |
| scripts | 31 | 594 → 594 | FAILED (errors=23) |
| signals | 7 | 153 → 153 | OK |
| trading | 8 | 242 → 242 | OK |

### 5.1 Triage

| Test(s) | Class | Disposition |
|---|---|---|
| 23 sub-tests of `test_schedules_and_concurrency_groups_are_unchanged` | (c) `.git` absent | identical to Phase 0; the property holds statically (`STATIC_CHECKS.md` S5: the workflows are byte-identical to HEAD) and in `test_m05_action_pinning.py` (PASS) |
| `test_second_supervisor_is_refused` | (c) Windows launcher | identical to Phase 0; no capture file changed |
| 2 skips | — | identical to Phase 0 |

**Class (b) contract changes (2, both in §4):** `tests/safety/test_m05_protected_content.py` (the two report-version
assertions: `data-health-v3`, `version-comparison-v3` — rule v2) and `tests/experiments/test_engine_and_safety.py`
(`WRITABLE` gains the append-only `experiment_proposal_log`). No other existing test was modified; no assertion was
loosened.

**Verdict: no (a) regression, no unexplained failure.** No pandas Application Control error occurred in any M06 run
(O-M04-1).
