# Testing and quality assurance

> Canonical page for: the test framework, discovery, categories, fixtures, subprocess and network-mocked
> tests, database-dependent tests, protected-data restrictions, execution conventions, the historical
> full-suite result and the **current guarded-testing status**.

## 1. Current status — read first

| Fact | Status |
|---|---|
| Last full-suite result | **6,639 tests, OK, skipped = 1** — on the **source laptop**, 2026-11-17, `python -m unittest discover -s tests -t .`, 19 m 59 s [REPORTED] |
| Tests run on the current laptop | **none** |
| Protected data present on the current laptop | yes: `data/marketlens.db`, `data/marketlens_corpus_v2.db`, `data/capture/`, and the git-tracked D20 ledger |
| Is the unrestricted full suite safe to run here? | **No.** 219 test IDs reach protected databases, the real D20 ledger, the capture store or the IBKR gateway port |
| Guarded runner v1 (in-process guard + 205 exclusions) | **Rejected**: misses 14 ledger-reading tests; guard bypassable; children unguarded |
| Guarded sandbox runner v2 | designed and statically reviewed; **never executed** |
| v2 pre-flight | **3 checks failed** (git access to the ledger history in a copied `.git`; git/write control; post-run verification scope) |
| Remediation of those 3 checks | **not implemented** |

**The safe testing strategy is unresolved** until an explicitly authorized and verified runner
exists. No figure below describes a completed run on this laptop. The 6,420-test guarded run is a
**plan**, not a result. The review artifacts (v1/v2 runner, exclusion list, analysis tools) are kept
outside the repository in the migration handover's `test_safety_review` folder.

## 2. Framework and discovery

* Framework: standard library `unittest`; no pytest configuration, no `conftest.py`, no
  `load_tests` hooks. Every test directory is a package (`__init__.py`).
* Discovery: `python -m unittest discover -s tests -t .` from the repository root. `-t .` matters:
  without it `tests/scripts/` would shadow the real `scripts/` package (`tests.yml` comment). CI also
  sets `PYTHONPATH=src` for the legacy modules.
* Size (static replica of discovery, 2026-11-17): **228 modules, 6,639 test instances, 6,639 unique
  IDs, no duplicates**; 6,605 `def test…` methods plus 51 inherited instances from one 17-test
  conformance mixin run for three gateway adapters in `tests/execution/ibkr/test_gateway_conformance.py`.

| Test package | Tests | Test package | Tests |
|---|---|---|---|
| (root, legacy modules) | 699 | `marketdata` | 94 |
| `adaptive` | 1,124 | `memory` | 92 |
| `attribution` | 134 | `modeling` | 262 |
| `autoresearch` | 132 | `news` | 107 |
| `backtest` | 300 | `outcomes` | 179 |
| `capture` | 146 | `paper` | 314 |
| `challengers` | 90 | `pointintime` | 34 |
| `data_access` | 145 | `portfolio` | 273 |
| `domain` | 26 | `providers` | 23 |
| `entities` | 84 | `research` | 326 |
| `events` | 193 | `scripts` | 594 |
| `execution` | 460 | `signals` | 153 |
| `experiments` | 83 | `trading` | 242 |
| `features` | 120 | **total** | **6,639** |
| `fusion` | 47 | | |
| `impact` | 163 | | |

## 3. Test categories and fixtures

| Category | Mechanism | Examples |
|---|---|---|
| Unit / in-memory | `sqlite3.connect(":memory:")`, dataclass fixtures | most packages |
| Temporary-file integration | `tempfile.mkdtemp()`, disposable SQLite files, `--db <tmp>` through real CLIs | `tests/scripts/test_td35_*`, `test_populate_events.py` |
| Synthetic market fixtures | seeded generators with known answers | `tests/impact/pit_fixture.py`, `tests/adaptive/market_fixture.py` |
| Subprocess | 55 kept tests start children: `sys.executable` scripts in scenario mode or with a temp `--db`, fake capture children, local `git` on temp bare repositories, one read-only `git show HEAD:<workflow>` | `tests/adaptive/test_*_boundary.py`, `tests/capture/`, `tests/scripts/test_td35_scope_b_publication.py` |
| Network-mocked | `unittest.mock.patch` of `urlopen`, `requests`, SMTP; injected fake transports and `gh` runners | root collector tests, `tests/impact/test_polygon_connector.py`, `tests/execution/ibkr/` |
| Unconditional skip | 1 live RSS test (`TestRSSCollectorLive`, `@unittest.skip`) | `tests/test_rss_collector.py` |

## 4. Database-dependent and protected-data tests

Some tests deliberately inspect real local artifacts. They were gated with
`skipUnless(os.path.exists(…))`, so **the moment the protected files were present, they ran**.
*(M02, implemented locally: they now need the explicit owner opt-in; see §8.)*
The static audit (parse-only, 2026-11-17) classified **219 test IDs in 17 modules** that must be
excluded from any run on a machine holding protected data:

| Category | Tests | What they do |
|---|---|---|
| Protected databases | 144 | open `data/marketlens.db` / `marketlens_corpus_v2.db` read-only, launch scripts against them, or pass their real path to `run()`/`invalidate()`/`prepare_target()` (the F.6B/C/D `run(V2_DB)` refusal tests would open the corpus **writable** if the refusal failed) |
| D20 ledger | 61 | read, parse or verify the real `research/protected_tests/ledger.jsonl` — 47 via `setUp`/`tearDown` byte checks, 13 in `test_canonical_reference_integrity.py` through `audit.audit()`/`negative_controls()` defaulting to the real ledger, 1 via `L.status()` |
| IBKR gateway | 3 | `validate_market_data_billing.py --execute` calls the gateway at `https://localhost:5000` before its ceiling check |
| Capture store (conditional) | 11 | read or stat `data/capture/intraday_capture.db` |

Additionally, **32 tests are gated on the T6B/T7/run #19 artifacts**, whose hard-coded paths point to
the source machine's profile; on this laptop they **skip**. Expected skips in a correctly guarded run:
32 + 1 (live RSS) = 33.

Note for CI: GitHub runners have no local databases, so the DB-gated tests skip there. The ledger is
git-tracked, so the 61 ledger-reading tests do read it in CI (read-only).

## 5. Test execution conventions

1. Never run the unrestricted suite on a machine that holds protected data.
2. Report test results only for runs that actually happened, with environment, command, count,
   skips and duration; label historical results as REPORTED.
3. A changed test premise must keep its assertions (precedent: `test_leakage.py` allowing the
   revisions table; `test_train_models.py` naming `--validation single`).
4. New tests use temporary directories or in-memory databases, pass `--db` explicitly, mock the
   network, and never reference protected paths.
5. Do not add tests that read the real ledger or real databases; the existing ones are a known
   problem to resolve (see the roadmap).

## 6. Quality assurance beyond tests

| Mechanism | Purpose | Run |
|---|---|---|
| `scripts/verify_phases.py` (`verify_phases.yml`) | Phases 0–5 wired together | manual |
| `scripts/audit_research_integrity.py` | research record trustworthiness, leakage, ledger state, canonical reference integrity | manual (TD-22: audits run nowhere) |
| `scripts/audit_live_safety.py` | 16 real-money questions | in `run_trading_loop.yml` |
| `scripts/audit_trading_readiness.py`, `audit_intraday_data.py`, `audit_historical_corpus.py`, `audit_t7_research_database.py` | readiness and artifact audits | manual |
| `src/check_registry_collisions.py` | registry consistency | CI (`tests.yml`) |
| Technical debt register | append-only log of defects and decisions | every mission |

## 7. Path to a safe local test run (open)

1. Owner approves a remediated sandbox design (no copied git history containing the ledger; exact git
   allowlist; protected control files; full before/after repository verification).
2. Static pre-flight passes all checks.
3. Guard self-test passes in the sandbox.
4. Guarded run; results reported as run.
5. Post-run verification proves the real repository and protected files are unchanged.

Until then, the only current evidence is the source laptop's historical run (REPORTED).

## 8. Hermetic and opt-in flags (M02, 2026-11-18/19)

**Status: implemented locally, uncommitted, not deployed.** Verification: static checks and the owner-authorised restricted copy-run of the M02 test modules only (Option B); results in [`docs/quanonic/missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md`](missions/M02_safety_perimeter_2026_11_18/00_MISSION_REPORT.md). Nothing here has run against IBKR, a gateway or a real database.

* `MARKETLENS_TEST_HERMETIC=1` is forced by `tests/__init__.py` (unless the owner opted in) and set by
  `tests.yml`. While it is set, `src/safety/protected_paths.py` raises `ProtectedPathError` (exit 2) on any
  resolution of a protected path, whatever `--allow-protected-db` says; subprocesses inherit it.
* `MARKETLENS_ALLOW_PROTECTED_TESTS=1` is the owner-only opt-in. A protected-touching test runs only when
  it is set **and** the hermetic flag is not `1` (`protected_tests_allowed()`); the hermetic flag wins.
* **Invariant:** without the opt-in, a full discovery of `tests/` cannot resolve a protected path: the
  guard raises for every code path that goes through it, and every direct open in the protected modules
  is behind `protected_tests_allowed()`, which is false whether or not `tests/__init__.py` ran.
* The 17 modules of §4 now use the opt-in; three more found during M02 (`tests/research/test_t7_research_rebuild.py`,
  `test_t8_independent_verification.py`, `test_t7_rebuild_orchestration.py`, gated on T6B/T7/run #19
  artifacts) use it too. The ledger tests use a synthetic temporary ledger
  (`tests/research/synthetic_ledger.py`; decision D-NEW-CI-LEDGER option (a)); the real-ledger checks
  moved to the owner-run `scripts/audit_protected_ledger.py`.
* New hermetic test modules: `tests/safety/` (guard, stage scripts, execution perimeter, loss limit).
* Running the full suite on a machine holding protected files is still forbidden by `CLAUDE.md`; the
  flags make an accidental run fail loudly instead of reading protected data.

## 9. Regression procedure (M03, 2026-11-20/29)

**Status: implemented locally, committed only locally, not deployed.** The procedure below is how Mission M03
ran every regression; its runs are recorded in
[`docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/REGRESSION_REPORT.md`](missions/M03_writers_and_data_correctness_2026_11_20/REGRESSION_REPORT.md).
It never runs the unrestricted suite on a machine holding protected files (`CLAUDE.md`).

1. **Module list, static.** Every `tests/**/test_*.py` minus the 20 protected-touching modules (the 17 of §4
   carrying `protected_tests_allowed()` plus the 3 T7/T8 modules found by M02), derived from the guard markers
   in source and cross-checked against the M02 documents.
2. **Disposable copy.** `..\_m03_verify\<UTC timestamp>\` outside the repository with only `src/`, `scripts/`,
   `tests/`, `.github/`, the root `*.py`, `README.md`, `requirements.txt`; never `data/`, `research/`, `docs/`,
   `.git/`, `.venv/`, `deploy/`, a database, ledger or `*.jsonl` (none exists under `tests/`). The 5 files
   with pinned drive-letter paths of another machine's profile are excluded. Before each run the copy is listed
   and scanned for forbidden paths, absolute drive-letter paths and the original repository path; any finding
   aborts. The copy is deleted after every run.
3. **Environment.** The repository's `.venv` interpreter; `PYTHONPATH=<copy>;<copy>\src`,
   `PYTHONDONTWRITEBYTECODE=1`, `MARKETLENS_TEST_HERMETIC=1`; every other `IBKR_*`, `MARKETLENS_*`, `QUANT_*`,
   `PYTHON*` variable removed; no opt-in flag.
4. **Run.** One `python -m unittest -v <explicit module names>` process per top-level test package — never
   discovery over the whole tree — with command, counts, skips, failures and errors recorded.
5. **Triage.** Every failure is (a) a regression of the mission's own or an earlier mission's change (fixed in
   code, never by weakening a guard), (b) an intended contract change (the test is updated to assert the new
   safe contract, recorded), or (c) environmental / pre-existing (recorded with its reason). The known (c) set is
   environmental by construction of the copy: tests that need `.git` (`git show HEAD:`), `config/*.json`,
   `deploy/` or `docs/` files outside the copy scope, and one Windows venv-launcher timing case.

New hermetic modules from M03: `tests/safety/test_m03_regression_fixes.py`, `test_m03_writers.py`,
`test_m03_data_correctness.py`, `test_table_owners.py` (static one-writer-per-table map) and
`test_data_health_report.py`.

## 10. M04 (2026-11-30 / 12-01)

**Status: TESTED in disposable copies; committed locally; not deployed.** Procedure as §9 (M03), copy scope
extended by owner decision P3 (`config/`, `deploy/`, `docs/PHASE_25_9B_PREREGISTRATION.md`).

* **Final regression** (2026-12-01): 222 modules, 6,163 tests, 2 skips. Failures only environmental
  (c): the 23 `git show HEAD:` sub-tests (verified statically instead) and the Windows venv-launcher supervisor
  case. No (a), no unexplained failure. Phase 0 baseline: 219 modules, 6,057 tests.
  Details: [`missions/M04_models_signals_orchestration_2026_11_30/REGRESSION_REPORT.md`](missions/M04_models_signals_orchestration_2026_11_30/REGRESSION_REPORT.md).
* **New hermetic modules:** `tests/safety/test_m04_models_signals.py` (WP-4), `test_m04_orchestration.py` (WP-5,
  Phase 3, workflow text checks, strict JSON, doc counts), `test_m04_provenance_and_versions.py` (P1, P2).
* **Static checks:** ALL PASS ([`STATIC_CHECKS.md`](missions/M04_models_signals_orchestration_2026_11_30/STATIC_CHECKS.md)).
* **Not covered here:** no workflow was run on GitHub; no real database was used (synthetic fixtures only);
  `TestDocumentedCounts` skips in a copy without `docs/` and is checked statically.

## 11. M05 (2026-12-01)

Runs on this laptop, in disposable copies, same procedure as §9/§10 (M04 `REGRESSION_REPORT.md` §1); details in
[`missions/M05_real_data_and_release_preparation_2026_12_01/REGRESSION_REPORT.md`](missions/M05_real_data_and_release_preparation_2026_12_01/REGRESSION_REPORT.md).

| Run | Modules | Tests | Skips | Failures |
|---|---|---|---|---|
| Phase 0 baseline (HEAD `50e0517`) | 222 | 6,163 | 2 | only class (c): 23 `git show HEAD:` sub-tests, the Windows launcher case |
| Final (`final2`, final code) | 225 | 6,195 | 2 | the same (c) cases |

New modules (all in `tests/safety/`): `test_m05_protected_content.py` (13: the SQL exclusion of the protected D20
study in the read-only reports, on a synthetic database built with the project's schema initialisers),
`test_m05_model_selection_pin.py` (14: P8 label-definition pin, fail-closed, CLI, static proof that no execution path
changed), `test_m05_action_pinning.py` (5: every `uses:` pinned to a SHA; `on:`/`concurrency` fingerprints frozen from
HEAD, so the schedule/concurrency property is now also checked **without `.git`**). No existing test was changed.

**Real data.** M05 is the first mission to run project code on a copy of the published database (read-only reports
and network-free shadow stages, outside the repository). Those runs are diagnostics, not tests: their results are
in `REAL_DATA_DIAGNOSTICS.md` and `SHADOW_COMPARISON.md`, and they prove nothing about trading performance.

## 12. M06 (2026-12-02)

* New hermetic modules (synthetic data only): `tests/safety/test_m06_feature_policy.py` (A),
  `test_m06_protection_v2.py` (B), `test_m06_proposal_dedup.py` (C), `test_m06_missing_refs.py` (D),
  `test_m06_unique_indexes.py` (F). Contract updates (class b): `test_m05_protected_content.py` (report versions
  v3) and `tests/experiments/test_engine_and_safety.py` (the experiments package may write `experiment_proposal_log`).
* The regression runner's completeness check (every `tests/**/test_*.py` outside `tests/adaptive/` is either run or
  explicitly excluded) caught its own module-path slip before running anything.
* Counts, procedure and triage: [`missions/M06_release_readiness_2026_12_02/REGRESSION_REPORT.md`](missions/M06_release_readiness_2026_12_02/REGRESSION_REPORT.md).

## 13. M07 (2026-12-02)

* New hermetic modules (synthetic data only): `tests/safety/test_m07_loop_protected_gate.py` (4A: the eligibility
  gate refuses protected-predictor models in every session type, before the experimental test) and
  `tests/safety/test_m07_model_identity_fp2.py` (4B: the `-fp2` model identity; old identities never rewritten;
  selection, promotion, monitoring and version comparison keep the two apart). Contract update (class b):
  `tests/safety/test_m04_models_signals.py` (new models carry the `-fp2` identity).
* **Search exclusions (M06 PN-1, M07 brief §3.2).** Every content or file-name search, the regression runner's
  absolute-path scan and the static checker exclude `*t7*`, `*t8*`, `*v4_*`, `*_v4_*`, the files
  `src/modeling/first_baseline.py`, `src/modeling/v4_baseline.py`, `src/modeling/v4_feature_audit.py`,
  `tests/adaptive/` with the 20 protected-touching modules, and every database file. The exclusions are tested on a
  harmless dummy directory before they are relied on; a search never starts at the repository root (a root path with
  a glob counts as one). Running the `test_v4_baseline` / `test_first_baseline` modules is unchanged (they are in the
  230/232-module list); only searching and scanning skip those names.
* Runs: Phase 0 and the merged tree 230 modules / 6,261 tests; final 232 modules / **6,295 tests**, 2 skips, only
  environmental failures (the 23 git sub-tests without `.git`, the Windows launcher case).
* Counts, procedure and triage: [`missions/M07_pre_merge_finalisation_2026_12_02/REGRESSION_REPORT.md`](missions/M07_pre_merge_finalisation_2026_12_02/REGRESSION_REPORT.md).

## 14. M07b: CI parity before any push to a pull request (2026-12-03)

**What went wrong.** The first pull-request run of `tests.yml` on GitHub failed (7,048 tests:
`FAILED (failures=1, errors=5, skipped=203)`) although every local regression of M01–M07 was clean. Two reasons:
the local runs used the development `.venv` (which had PyYAML, never listed in `requirements.txt`), and they excluded
the 20 protected-touching modules, one of which still ran `signal_horizon_status.py --scenario` without `--db`.

**Fixes.** `requirements.txt` pins `PyYAML==6.0.3`; `signal_horizon_status.py --scenario` (fixtures only, opens no
database) runs without `--db`, every other mode still requires it; `tests/safety/test_m07b_requirements_cover_imports.py`
fails whenever a third-party import (static `ast` scan of `src/`, `scripts/`, `tests/`, root `*.py`) is not installed
by `requirements.txt` (directly or as a documented hard dependency of a listed package; documented optional,
always-guarded imports excepted).

**Required step from now on — the CI-parity run.** Before any push to a branch that has an open pull request (and
before asking the owner to open one), run the suite exactly as `tests.yml` does, in addition to the hermetic
regression:

1. a disposable folder outside the repository holding a DATA-FREE copy: `src/`, `scripts/`, `tests/` (all of it,
   `tests/adaptive/` included), `.github/`, `config/`, `deploy/`, root `*.py`, `README.md`, `requirements.txt`,
   `docs/quanonic/`, `docs/PHASE_25_9B_PREREGISTRATION.md`; never `data/`, `research/`, `docs/recovery/`, the V4 files,
   the 5 pinned T7/T8 files, `.git/`, `.venv/`, any database, `*.jsonl` or `*.ledger`; pre-run checks (top level, no
   database/ledger/JSONL, absolute-path scan) abort on a finding;
2. a disposable `git init` + one commit in the copy (no remote) so the `git show HEAD:` sub-tests run as on CI;
3. a FRESH virtual environment with the CI Python minor version (3.12), `python -m pip install -r requirements.txt`
   and nothing else (never the development `.venv`); since M09 (P14) with `-c constraints.txt` added, as in every
   workflow;
4. from the copy root, the exact `tests.yml` commands with `MARKETLENS_TEST_HERMETIC=1`, `PYTHONPATH=src`, every
   secret/token/`IBKR_*`/`GITHUB_*`/`GH_*`/`QUANT_*` variable unset and the network black-holed:
   `python -m unittest discover -s tests -t . -v`, then `python src/check_registry_collisions.py`;
5. compare test by test with the last GitHub log when one exists, and classify every non-ok item: a failure that
   would also fail on GitHub blocks the push.

**Expected local-only differences (M07b run, Windows, Python 3.12.10):** the Windows launcher case
(`test_second_supervisor_is_refused`, passes on Linux), and the tests that read research files under `docs/` other
than the two copied (`docs/PHASE_25_9I_F6B_HANDOFF.json` and similar: 3 non-ok, about 60 more skipped) — they pass on
GitHub, whose checkout has the whole `docs/`. Record: [`missions/M07b_ci_parity_fix_2026_12_03/CI_PARITY_RUN.md`](missions/M07b_ci_parity_fix_2026_12_03/CI_PARITY_RUN.md).
