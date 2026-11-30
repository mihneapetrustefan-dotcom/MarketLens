# QUANONIC — Mission 02: Safety Perimeter (WP-1) — report

Date: 2026-11-18/19. Repository: MarketLens (brand Quanonic). Branch `fix-historical-retention`, HEAD
`f224abc5689ae8b99680c19d16064ca80726d767`, unchanged. **Everything below is implemented locally,
uncommitted and not deployed.** Nothing was committed, pushed, dispatched or published, and no broker,
gateway, network or real database was used.

## 1. Mission status

**COMPLETE WITH GAPS.** All 39 WP-1 items, QB-254 and the owner-requested loss limit (G11) were worked,
41 rows in all: **33 CLOSED, 8 PARTIAL, 0 DEFERRED** (`CLOSURE_MATRIX.md`). Every PARTIAL is named in §4
and §10.

## 2. Integrity, HEAD versus local refs, snapshot

| Check | Pre-flight | Post-flight |
|---|---|---|
| HEAD / branch | f224abc / fix-historical-retention | identical |
| Local branches (6, `backup-before-redact` untouched) | listed in `CHECKPOINT.md` | identical |
| Stash / staged | 0 / 0 | 0 / 0 |
| `git status --porcelain` | 193 | 303 = the same 193 + 98 tracked files M02 modified + 12 new untracked entries |
| Baseline-hashed files (241) | `baseline_hashes.txt` | 181 byte-identical; the 60 changed are all in `CHANGE_MANIFEST.md`; none missing |
| Protected-file metadata | `data/marketlens.db` 195997696 B 2026-09-11T08:21:56Z; `data/marketlens_corpus_v2.db` 205807616 B 2026-10-04T16:55:40Z; ledger 633 B 2026-09-14T09:08:36Z; `docs/recovery/` 1124132 B and 5307 B | identical |
| `docs/TECHNICAL_DEBT_REGISTER.md` original 263,807-byte prefix | SHA-256 recorded | identical (one entry appended; 266,026 B now) |
| M01 deliverables | — | unchanged |
| Workflows | 27 in the working tree, 26 at HEAD | unchanged counts |

**HEAD versus the local remote-tracking refs** (offline; the refs may be stale, since no fetch was allowed):
- `origin/fix-historical-retention` equals HEAD (0/0).
- The local `origin/main` (ref file dated 2026-11-17) is 53 commits ahead of HEAD, and HEAD is its ancestor.
- Those commits are one merge of this branch (PR 3) and 52 automation commits. Outside `data/`, which was
  not inspected, they change only `docs/index.html`.
- So, as of that ref, GitHub's `main` runs the same code as HEAD. Anything pushed later cannot be known here.

**Snapshot.** The pre-M02 snapshot is in `%USERPROFILE%\Documents\marketlens\_snapshots\pre_M02_2026_11_18\`:
- 241 files, plus `MANIFEST.sha256`;
- `tracked_changes.patch` (62 tracked files, protected paths excluded).

It verified 241/241 at creation and again in the post-flight.

## 3. S0 items: what now prevents the failure

| Item | What prevents it now | Verification |
|---|---|---|
| QB-013 | `verify_phases.yml` has no test step after the database download | static |
| QB-137 | When a delta map is given, intake never sizes from the target (`no_actionable_delta`), and `bind_approval` caps the size | Option B |
| QB-155 | Every order path builds `DurableExecutionSafety`. It requires mode PAPER, the durable kill switch off, the loss limit not tripped and the store readable, and it is re-read on every check and again right before the venue | Option B |
| QB-156 | `bind_approval` checks side, quantity, portfolio, the verified account, strategy (when recorded), age ≤ 15 min on the wall clock, the 2% band on a verified quote, and single use (`risk_decision_consumption`) | Option B |
| QB-157 | `--dry-run` with any write command is an argparse error; dry runs use a `mode=ro` connection, no repository and no DDL | Option B |
| QB-159 (PARTIAL) | Paper status is verified from the broker's own answer on connect and before every submit | Option B (mock). **Mapping UNVERIFIED against live IBKR** |
| QB-194 (PARTIAL) | One protected-path guard; `--db` required everywhere; stage dry runs `mode=ro`; workflows explicit | Option B + static. Residuals in §4 |
| QB-202 | CI runs with the hermetic flag and least privilege, and removes the ledger from its workspace; tests use a synthetic ledger; the real checks are owner-run | Option B (guard) + static |
| QB-210 | The README points to the safe runbook, and every example names `--db` | static + Option B (entry points) |
| QB-216 | Protected tests need the explicit owner opt-in; the hermetic flag wins | Option B (invariant) |

## 4. The remaining WP-1 items

S0 items: 8 CLOSED, 2 PARTIAL. The other 31 rows: 25 CLOSED, 6 PARTIAL, 0 DEFERRED.

Every non-closed item, with its reason:

| Item | Why it is PARTIAL |
|---|---|
| QB-159 | The IBKR paper-verification field mapping is UNVERIFIED against live IBKR. |
| QB-194 | `build_anchor_v2_labels.py` (D20, frozen) keeps only its own name check. The CLIs whose contract is `--dry-run` still write when that flag is omitted. |
| QB-143 | Volatility and drawdown are not projected: no estimator exists. |
| QB-163 | The two account ids are still in two tracked historical reports, which a mission may not edit (owner decision). |
| QB-168 | The mock broker id is not renamed. The refusal is now hard and survives a rewritten broker row. |
| QB-175 | Code half only; the separate capture session is B-GUARD. |
| QB-176 | No fake-clock capture test was in the authorised modules. |
| G11 | Equity is not reconstructed from fill history. The baseline is taken at the first `--apply` check. `run_execution.py` has the gate only, and the `src/paper/` simulator is not gated. |

## 5. Tests

**Written: six new modules, 147 test methods.**

| Module | Tests |
|---|---|
| `tests/safety/test_protected_paths.py` | 30 |
| `test_stage_scripts_db.py` | 14 |
| `test_execution_perimeter.py` | 51 |
| `test_portfolio_and_capture.py` | 24 |
| `test_loss_limit.py` | 15 |
| `test_workflow_safety.py` | 8 |

Updated:
- `tests/execution/test_phase17_intake.py`, `tests/portfolio/test_sizing.py`;
- in `tests/scripts/`: `test_fuse_events.py`, `test_td35_scope_c_fusion_gate.py`, `test_compute_features.py`,
  `test_compute_features_archive.py`, `test_feature_point_in_time.py`;
- `tests/trading/helpers.py` (re-export);
- the 20 protected-touching modules (guards and synthetic ledger). These were **not run**.

**Option B: the owner-authorised restricted copy-run.**

The copy was `%USERPROFILE%\Documents\marketlens\_m02_verify\<UTC timestamp>\`, rebuilt for each run and
deleted afterwards. Before each run it was checked by listing:
- top level only `src/`, `scripts/`, `tests/`, root `*.py` and `requirements.txt` (707 files);
- no `data/`, top-level `research/`, `docs/`, `.git/`, `.venv/`, `*.db`, `*.sqlite*` or `*.jsonl`;
- no absolute drive-letter path and no reference to the repository path.

Five files with pinned drive-letter paths of another machine's profile were left out. No run module imports
them, and the protected T7/T8 tests are not run anyway.

Command, with the copy as working directory:

    <repo>\.venv\Scripts\python.exe -m unittest -v tests.safety.test_protected_paths tests.safety.test_stage_scripts_db tests.safety.test_execution_perimeter tests.safety.test_portfolio_and_capture tests.safety.test_loss_limit tests.safety.test_workflow_safety tests.execution.test_phase17_intake tests.portfolio.test_sizing tests.scripts.test_fuse_events tests.scripts.test_td35_scope_c_fusion_gate tests.scripts.test_compute_features tests.scripts.test_compute_features_archive tests.scripts.test_feature_point_in_time

Environment:
- `MARKETLENS_TEST_HERMETIC=1`;
- `PYTHONPATH=<copy>;<copy>\src` and `PYTHONDONTWRITEBYTECODE=1`;
- every `IBKR_*`, `MARKETLENS_*`, `QUANT_*` and `PYTHON*` variable removed from the child process (none
  was printed);
- no opt-in flag.

| Run | Ran | Passed | Errors | Skipped | Notes |
|---|---|---|---|---|---|
| 1 | 271 | 248 | 15 | 8 | Two causes. The copy builder dropped `src/research` and `tests/research` (fixed in the builder). A **real defect**: `src/trading/scenarios.py` lacked `import random`. Also one test-helper bug. All fixed in the repository. |
| 2 | 271 | 261 | 2 | 8 | — |
| 3 (final, after the review fixes) | **283** | **273** | **2** | **8** | — |

In the final run:
- The 2 errors are `FileNotFoundError` for `.github/workflows`, which is absent from the copy by rule. They are
  `test_td35_scope_c_fusion_gate.TestWorkflowCompatibility.test_pipeline_step_3_…` and `.test_no_workflow_passes_a_gate_bypass`.
  Both assertions were checked statically against the real workflow text and hold.
- The 8 skips are `tests.safety.test_workflow_safety`, which skips without `.github/` and `README.md`. Its
  checks hold statically (`STATIC_CHECKS.md` F and G).

## 6. Static checks

`STATIC_CHECKS.md`: **all 24 checks pass.** They cover:
- every modified or new Python file parses;
- all 27 workflows parse;
- every `submit_order`/`place_order` call is in the orchestrator's guarded `_submit`, in the adapter layer, or
  in the `src/paper/` simulator; the readiness audit's mock trap is documented;
- every order-capable module uses `build_execution_safety`, and both CLIs and intake use `bind_approval`;
- no argparse default resolves to a protected path (the T7 audit's pinned paths are refused without the flag);
- no `sqlite3.connect(args.db…)` remains in the 32 stage/CLI scripts;
- no dispatch input or `eval` in any `run:` block;
- every workflow script call names its database;
- `tests.yml` has least privilege and the hermetic flag;
- `verify_phases.yml` runs no tests;
- no `from tests` import in `src/` or `scripts/`;
- no account identifier beyond the pre-existing synthetic mock placeholders.

## 7. Independent review

One fresh read-only reviewer was given Section 3 verbatim, the item ids and their closure criteria, and the
change manifest. It was interrupted once by the usage limit and resumed. It found **no S0 or S1 issue**. It
also confirmed that the manifest is complete, the register prefix is intact, and the M01 deliverables are
unchanged.

Every finding was re-verified before acting:

| # | Severity | Finding | Disposition |
|---|---|---|---|
| 1 | S2 | `run_ibkr.py --as-of` could backdate a submission's clock (age, expiry, loss-limit window, lease) | **Fixed**: `--as-of` with `--submit` is an argparse error; both CLIs measure binding, lease and consumption on the wall clock. Tested. |
| 2 | S2 | The loop's mock-history refusal was soft (restore and resolution still ran), and `save_broker` erased the marker | **Fixed**: `MockHistoryRefused` stops the real stack before anything is restored or saved; detection also keys on mock order ids; schema errors raise. Tested. |
| 3 | S2 | QB-163 overstated: the ids are still in two tracked historical reports; `run_trading_loop.py` printed account ids unmasked | Prints **masked**. Historical reports: owner decision, and the item is now **PARTIAL**. |
| 4 | S2 | A capture task registered from HEAD's script would exit 2 against the working tree | Checked read-only: **no MarketLens scheduled task is registered here**. Documented for the owner. |
| 5 | S2 | Sizing v2 was the default, but backtest/paper identities were unchanged and recorded v1 | **Fixed**: `sizing_version` is a config field and part of the fingerprint when not v1; v1 identities are unchanged; stored sessions load as v1; the engine records and uses it. Tested. |
| 6 | S3 | The `run_operations.py` comment overstated the gates; `src/paper/` misdescribed in the static checks | **Fixed** (wording). The simulator not being gated is a documented residual. |
| 7 | S3 | An UNKNOWN order hid a measurable loss breach; an equal flip passed | **Fixed**. Tested. |
| 8 | S3 | P&L agreement: "not comparable" opts the whole account out while a baseline position exists | Kept, as the QB-150 fix requires. Documented as a narrowed check; owner question 10. |
| 9 | S3 | Intake: unbounded size for held lines with a caller delta; tautological account; no consumption in the loop | Documented residual (loop only). |
| 10 | S3 | `--accept-broker-positions` did nothing under the default dry run | **Fixed**: it now needs `--no-dry-run`. Tested. |
| 11 | S3 | `orchestrator.dry_run` skips the pre-submit guards | Documented; owner question 11. |
| 12 | S3 | QB-167: a double miss still gives FAILED (no quiet period) | Documented (A7). |
| 13 | S3 | Unguarded writers and the README dry-run wording | **Fixed**: guard added to three scripts, README wording corrected, the stale `--assume-risk-approved` example replaced. `build_anchor_v2_labels.py` left as is (D20, frozen). |
| 14 | S3 | `--allow-protected-db` admitted every category | **Fixed**: it now admits the canonical databases only; the historical builders name `recovery`, the capture scripts name `capture`. Tested. |
| 15 | S3 | A pacing-file `OSError` escaped as UNKNOWN | **Fixed**: it now refuses as not sent. Tested. A corrupt file resets the budget (residual). |
| 16 | S3 | Whole-file line-ending churn in `src/capture/runner.py` | **Fixed**: one stray CR and one bare LF removed, and the diff is now the intended 14/4 lines. `README.md` was also re-normalised to its original CRLF. |
| 17 | S3 | The venue duplicate guard matches the exact quantity only; the loop has no venue guard | Documented. |

## 8. Changes an operator will notice

The full table is `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` R12. In summary:
- `--db` is required by every script, and protected paths need `--allow-protected-db`.
- Dry runs are read-only.
- `--dry-run` is exclusive with write commands.
- On a real gateway, `--allow-paper-orders` needs `IBKR_PAPER_ORDERING_ENABLED` too.
- `--as-of` cannot be combined with `--submit`.
- `compute_features.py` requires `--archive-dir`.
- `--ledger` is required by the integrity and D20-readiness scripts.
- Real-ledger checks are owner-run (`scripts/audit_protected_ledger.py`).
- `--release-loss-limit` is a new command.
- A real stack and publication refuse a database with mock history.

New additive tables, created only on `--apply` paths: `risk_decision_consumption`,
`broker_session_verifications`, `loss_limit_snapshots`, `loss_limit_events`.

New environment variables: `MARKETLENS_TEST_HERMETIC` and `MARKETLENS_ALLOW_PROTECTED_TESTS` (tests only),
and `IBKR_CAPTURE_PORT`.

Documentation updated:
- `PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` §11;
- `OPERATIONS_AND_RUNBOOKS.md` R1 and R12;
- `TESTING_AND_QUALITY_ASSURANCE.md` §4 and §8;
- `SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md` §10;
- `README.md`;
- the register entry of 2026-11-19.

## 9. Owner questions and defaults

`OWNER_DECISIONS_TOUCHED.md` holds:
- the 12 Section 6 defaults, as implemented, with where each is configured;
- 10 further choices to confirm (A1–A10);
- 11 new questions.

Main questions:
- the IBKR paper-verification mapping;
- account and strategy on risk decisions;
- the capture-port designation;
- mock persistence in CI;
- `data/archives` in CI;
- account ids in the historical reports;
- the P&L agreement scope;
- dry-run previews of the pre-submit guards.

## 10. Limitations and what remains unverified

- **Not verifiable without live IBKR:** the paper-verification mapping (`isPaper`, exactly one account, the
  `DU` prefix), the executions `order_ref` field, IBKR's confirmation message ids, its realized-P&L fee
  convention, and "real order ids are numeric". No IBKR call was possible.
- **Option B ran only the M02-created or -modified test modules.** Unmodified modules that exercise changed code
  were **not run**, so any regression there is unknown:
  - `tests/trading/*`;
  - `tests/execution/*` other than intake;
  - `tests/portfolio/test_risk_engine.py`;
  - `tests/backtest/*`, `tests/paper/*`, `tests/capture/*`;
  - the TD-35 publication tests.

  The 20 protected-touching modules were not run, by rule.
- **Workflows:** the changes take effect only when committed, and no workflow ran. `compute_features` in CI now
  needs `data/archives` to exist in the checkout.
- **Capture skew (QB-176)** has no behavioural test.

## 11. Files

`CHANGE_MANIFEST.md` lists all 177 files with their pre-state and their old and new hashes:

| Pre-state | Files |
|---|---|
| Tracked files modified before M02 | 39 |
| Clean at HEAD | 98 |
| Untracked before M02 | 21 |
| New | 19 |

Mission files are in this directory:
- `00_MISSION_REPORT.md`, `CLOSURE_MATRIX.md`, `CHANGE_MANIFEST.md`;
- `STATIC_CHECKS.md`, `OWNER_DECISIONS_TOUCHED.md`, `CHECKPOINT.md`;
- `baseline_hashes.txt`, `postflight_hashes.txt`.

The temporary helper scripts were deleted at the end. All were stdlib only, plus PyYAML from `.venv` for
workflow text; all lived outside the repository and ran with `python -I`:
- integrity: `hash_status.py`, `snapshot.py`, `postflight.py`, `manifest.py`;
- inventories: `inv_scripts.py`, `scan_workflows.py`;
- text-edit scripts:
  - G1: `edit_ledger_tests.py`, `guard_adaptive_tests.py`, `guard_manual_sites.py`, `guard_t7_tests.py`;
  - G2: `g2_*.py`;
  - G4–G9: `g4_*`, `g6_*`, `g7_*`, `g8_*`, `g9_*`;
  - CLIs and loop stack: `run_ibkr_edit.py`, `run_execution_edit.py`, `stack_edit.py`;
  - workflows: `wf_transform.py`, `wf_fixup.py`;
  - QB-180, docs and register: `qb180.py`, `readme_edit.py`, `docs_edit.py`, `register_append.py`;
  - review fixes: `review_fixes1.py`, `review_fix5.py`, `review_fixes2.py`, `matrix_update.py`;
- verification: `static_checks.py`, `option_b.py`.

The run logs and copies were deleted as well.
