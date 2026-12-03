# 07 — Verification constraints

> Mission M01, static read-only audit. **No test was run.** Every count in this file comes from reading test *source*
> (AST and text, without importing project code). This file classifies the tests and lists options for the owner. It
> does **not** design or build a test runner: that work (C1–C4) is frozen by the owner.

## 1. Static classification of the existing suite

| Measure | Value | Evidence |
|---|---|---|
| Test modules | 228 | static AST count (N+tests sweep); identical, per module, to the earlier review model |
| Test methods | 6,639 | same; no new test files since the earlier model |
| Modules that touch protected data, the ledger, IBKR or capture | **17** | read from source, lines below |
| Test ids flagged | **219** = A 144 (protected DB) + B 61 (D20 ledger) + C 3 (IBKR transport) + D 11 (capture DB, conditional) | earlier `flagged_tests_v2.json`, re-confirmed class by class in source |
| Hermetic modules spot-checked | 19+ | text scan for protected literals, `data` joins, default paths and subprocess calls, then targeted reads |
| Misclassified "hermetic" tests found | **0** | — |

### 1.1 The 17 protected-touching modules

| Module | Flagged / total | How it touches protected data | Guard | Cat. |
|---|---|---|---|---|
| `tests/adaptive/test_corpus_recovery.py` | 36 / 71 | opens `data/marketlens.db` and `data/marketlens_corpus_v2.db` read-only (`:32-33, 58`) | `skipUnless(os.path.exists)` | A |
| `tests/adaptive/test_dynamic_universe.py` | 1 / 45 | real corpus path (`:598-608`) | skipUnless | A |
| `tests/adaptive/test_event_boundary.py` | 7 / 37 | `RESEARCH_DB`; subprocess `adaptive_event_reassessment.py --real` with the protected default `--db` | skipUnless | A |
| `tests/adaptive/test_f6b_frozen_experiment.py` | 23 / 59 | corpus_v2 + production snapshot | skipUnless | A |
| `tests/adaptive/test_f6c_calibration.py` | 16 / 71 | corpus_v2 + production | skipUnless | A |
| `tests/adaptive/test_f6d_feature_information.py` | 8 / 63 | corpus_v2 + production | skipUnless | A |
| `tests/adaptive/test_freshness_and_legacy.py` | 1 / 22 | `getmtime` of the capture DB around a subprocess | `if exists` (metadata only) | D |
| `tests/adaptive/test_market_data_boundary.py` | 13 / 37 | reads the capture DB; `validate_market_data_billing.py --execute` (IBKR transport) | partial | C/D |
| `tests/adaptive/test_recovery_boundary.py` | 2 / 30 | `prepare_target(SOURCE_DB, SOURCE_DB)` with the **real path and no guard** (`:262-265`) | **none** at `:262` | A |
| `tests/adaptive/test_research_discipline.py` | 5 / 33 | `RESEARCH_DB` | skipUnless | A |
| `tests/adaptive/test_research_snapshot_integrity.py` | 23 / 55 | production + corpus_v2 | skipUnless | A |
| `tests/adaptive/test_sample_adequacy.py` | 8 / 24 | `RESEARCH_DB` | skipUnless | A |
| `tests/adaptive/test_signal_boundary.py` | 14 / 40 | `RESEARCH_DB` | skipUnless | A |
| `tests/adaptive/test_thesis_boundary.py` | 1 / 25 | production + capture DB read-only | `if not exists: continue` | A/D |
| `tests/research/test_canonical_reference_integrity.py` | 13 / 42 | default `ledger_path` = the real ledger | **none** | B |
| `tests/research/test_protected_ledger.py` | 13 / 13 | setUp/tearDown read the real ledger; `TestTheRealLedger` | **none** | B |
| `tests/research/test_research_integrity_25_9d.py` | 35 / 39 | `LedgerSafeCase` reads the real ledger (`DEFAULT_LEDGER`, `src/research/protected_ledger.py:39`) | **none** | B |

**Guard semantics (QB-216, S0).** Every protected-database guard is "skip if the file is **absent**". On a machine that
holds the protected files, as this laptop does, the full suite therefore opens them. `CLAUDE.md` already forbids running
the unrestricted suite here. WP-1 turns these guards into an explicit opt-in flag.

## 2. The ledger tests and CI (QB-202, S0)

- **`.github/workflows/tests.yml`** (committed) runs `PYTHONPATH=src python -m unittest discover -s tests -t . -v` on every
  `push` to `main` and every `pull_request` (`tests.yml:6-9, 27-28`; VERIFIED by the M01 main agent).
- `research/protected_tests/ledger.jsonl` is **git-tracked** (`git ls-files`, VERIFIED). The runner's checkout therefore contains it.
- The B-category tests read it at `DEFAULT_LEDGER` with no skip.
- **Conclusion: CI on GitHub touches the protected ledger.** CONFIRMED (code).
- Whether past runs printed ledger content into logs cannot be checked without network access (NOT VERIFIED).

The ledger test count needs reconciling between the two sweeps:

| Source | Count | What it counts |
|---|---|---|
| Earlier static model + N+tests sweep | **61** test ids, classes confirmed in source: `test_protected_ledger` 13, `test_research_integrity_25_9d` 35, `test_canonical_reference_integrity` 13 | every test whose setUp, tearDown or body resolves the real ledger |
| A+L sweep, independent count | **48** | tests whose bodies read the real ledger directly |

The difference is most likely the per-test counting of class-level setUp/tearDown reads. This explanation is
INFERENCE: neither count was executed. Use **61** as the conservative figure.

The data side of CI:
- On CI, `data/*.db` and `data/capture/` are gitignored, so the A and D tests skip there.
- **Exception:** `verify_phases.yml` (manual dispatch) first downloads the production database to `data/marketlens.db`
  (`verify_phases.yml:27`) and then runs `unittest discover -s . -p "test_*.py"` (`:38`).
- The A tests then open the production database. This is **QB-013, S0** (VERIFIED by the M01 main agent).

## 3. Which tests are hermetic

All the other 211 modules are hermetic by static reading: they create temporary directories or in-memory SQLite,
always pass `--db` or `--source` to subprocesses, and use fake transports. That is 6,420 test ids, or 6,639 − 219.

Static classification cannot exclude everything. A code path under test might open a default path at import time without
a literal that a text scan finds. WP-1's hermetic flag (`MARKETLENS_TEST_HERMETIC=1`, raising on any protected-path
resolution) would turn this residual risk into a loud failure.

**Weak tests noted.** `tests/scripts/test_training_label_purge.py:86-92` asserts the order of source text
(`inspect.getsource`), not behaviour.

## 4. Minimum conditions to verify newly written hermetic tests (options for the owner)

None of these is chosen here (decision **B-TEST** in [`04`](04_OWNER_DECISION_REGISTER.md)).

| Option | What it is | Protected data exposure | What it verifies | Prerequisites | Owner action |
|---|---|---|---|---|---|
| **V1** Static only (today) | AST/text checks with no project import: call-site scans, `--db` defaults, workflow parsing as text | none | structure, not behaviour | none | none |
| **V2** Separate machine or fresh runner | a machine that never held `data/*.db`, `data/capture/` or `research/protected_tests/`, with `research/protected_tests/` removed after checkout, because the ledger is git-tracked | none if the removal is checked first | the hermetic subset, including new tests | a machine or runner; the B-category tests need the synthetic ledger fixture from WP-1 (D-NEW-CI-LEDGER) or must be excluded | provide the machine; approve the command family |
| **V3** Disposable copy on this laptop | a copy of the working tree that excludes `data/`, `research/protected_tests/` and `.git/` (the ledger object lives in `.git`), running an explicit list of hermetic modules | low, but the originals stay on the same disk | named modules only | WP-1 hermetic flag strongly recommended first | approve the copy procedure and module list |
| **V4** Owner-run | the owner runs a named module list and reports the command, count and skips | owner's responsibility | named modules | none | run and report |
| **V5** CI after commit | GitHub CI after the WP-1 CI change is merged | none once QB-202 is fixed; **today CI reads the ledger** | full hermetic suite | OG-3 (commit) and the QB-202 fix first | merge |

**Constraints common to all options.**
1. Never run the 17 protected-touching modules anywhere protected files exist, unless the owner explicitly authorizes it.
2. The B tests need a synthetic ledger or a skip.
3. Report only tests that actually ran: command, count and skips (`CLAUDE.md`).
4. Until one option is approved, every implementation mission can only reach "implemented, statically checked, not run".
