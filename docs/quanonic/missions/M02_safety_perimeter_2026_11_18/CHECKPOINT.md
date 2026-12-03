# M02 — Safety Perimeter (WP-1): checkpoint log

Mission directory: `docs/quanonic/missions/M02_safety_perimeter_2026_11_18/`.
Resume rule: a resumed session reads this file, `CHANGE_MANIFEST.md` and the current diff, then continues from the
first group not marked DONE. Completed groups are not redone. The pre-M02 snapshot is never re-taken.

## Pre-flight (2026-11-18)

| Check | Value | Same as M01 post-flight? |
|---|---|---|
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` | yes |
| Current branch | `fix-historical-retention` (tracks `origin/fix-historical-retention`) | yes |
| Local branches | 6, same tips as M01 (`backup-before-redact` 7cd520f untouched) | yes |
| Stash / staged | 0 / 0 | yes |
| `git status --porcelain` entries | 193 (the M01 directory sits inside the already-untracked `docs/quanonic/`) | yes |
| Files hashed (`-uall`, protected paths excluded) | 241 = the 219 M01 entries (all byte-identical) + 22 M01 deliverables → [`baseline_hashes.txt`](baseline_hashes.txt) | yes |
| Workflows | 27 in the working tree, 26 at HEAD | yes |

Protected-file metadata (content never read): `data/marketlens.db` 195997696 B, 2026-09-11T08:21:56Z;
`data/marketlens_corpus_v2.db` 205807616 B, 2026-10-04T16:55:40Z; `research/protected_tests/ledger.jsonl` 633 B,
2026-09-14T09:08:36Z. `docs/recovery/` (metadata only): 1124132 B and 5307 B, unchanged.

### HEAD versus the local remote-tracking refs (offline; no fetch allowed)

| Ref (local copy) | Tip | HEAD ancestor of ref? | Ref ancestor of HEAD? | HEAD..ref | ref..HEAD |
|---|---|---|---|---|---|
| `origin/fix-historical-retention` | f224abc | yes | yes | 0 | 0 |
| `origin/main` | 85489e3 (2026-11-17 03:57 UTC) | yes | no | 53 | 0 |

The 53 commits on the local `origin/main` are 1 merge of PR 3 (this branch), 4 "Pipeline run" and 48 "Actualizare
automata" commits. Outside `data/` (excluded, not inspected) they change only `docs/index.html`; there is **no**
difference in `src/`, `scripts/`, `tests/`, `.github/` or root `*.py`. Conclusion, valid only as of the last update of
these local refs (ref file mtime 2026-11-17; `FETCH_HEAD` 2026-11-04): the code GitHub's `main` runs equals the code at
HEAD. Anything pushed to GitHub after that update cannot be known here (NOT VERIFIED).

### Preservation snapshot

`%USERPROFILE%\Documents\marketlens\_snapshots\pre_M02_2026_11_18\` (outside the repository):
241 files under `files/` with relative paths preserved, `MANIFEST.sha256` (241 entries, 0 mismatches on verification),
`tracked_changes.patch` (`git diff HEAD --binary`, protected paths, `docs/recovery/` and database files excluded;
62 tracked files, 583,655 bytes).

## Progress

| Step | Status | Notes |
|---|---|---|
| Pre-flight + snapshot | DONE | above |
| G1 protected-path guard, hermetic flag | DONE (static) | New: `src/safety/__init__.py`, `src/safety/protected_paths.py`, `tests/safety/__init__.py`, `tests/safety/test_protected_paths.py`, `tests/research/synthetic_ledger.py`, `scripts/audit_protected_ledger.py`. Modified: `tests/__init__.py` (forces hermetic flag), `src/research/protected_ledger.py` (call-time default + hermetic guard), `src/research/td29_td30_verifier.py`, `src/research/td29_td30_remediation.py` (hermetic guard), `scripts/audit_research_integrity.py` (`--ledger`/`--db` no default), `scripts/check_d20_readiness.py` (`--ledger` required, read-only `resolve_db`), the 14 adaptive + 3 research protected modules (opt-in guard / synthetic ledger). Items: QB-216, QB-202 (test side). Not changed on purpose: `scripts/validate_d20_reversal.py` (the protected D20 runner; owner question). Next: G2. |
| G2 explicit `--db`, read-only dry runs | DONE (static) except workflows (moved to G10) and the execution CLIs (done with G3–G5) | `resolve_db(..., scratch=True)` added (dry run = file opened `mode=ro`, copied to memory). 20 stage scripts + `build_dashboard` via `add_db_arguments`/`resolve_db`; `run_daily.py`, `run_weekly_backfill.py` (`--db`); `archive_old_articles.py`, `reduce_database_size.py`, `migrate_registries_to_canonical.py` (required positional); `db_publication.py` (`--db` required except `status`); capture family (`run_capture`, `capture_supervisor`, `capture_status`, `capture_report`, `deploy/windows/capture_task.ps1`); 15 research/adaptive scripts (`guard_path`); `recover_historical_corpus`, `build/verify_td29_td30_research_database` (personal default paths removed), `run_v4_baseline`, `run_first_baseline`; `audit_t7_research_database`, `rebuild_t7_research_database` (pinned paths kept, refused without `--allow-protected-db`); `fuse_events.py` + `src/pipeline/fusion_input_gate.py` (no DDL on a file in a dry run); `compute_features.py --archive-dir` (QB-254). Tests: new `tests/safety/test_stage_scripts_db.py`; updated `test_fuse_events.py`, `test_td35_scope_c_fusion_gate.py`, `test_compute_features.py`, `test_compute_features_archive.py`, `test_feature_point_in_time.py`, `test_research_discipline.py`, `test_event_boundary.py`, `test_market_data_boundary.py`; opt-in guard extended to `test_t7_research_rebuild.py`, `test_t8_independent_verification.py`, `test_t7_rebuild_orchestration.py` (3 more protected-touching modules found). Items: QB-194 (scripts), QB-254, QB-210 (entry points). Next: G3. |
| G3 durable gates | DONE (static) | New `src/execution/safety_factory.py` (`DurableExecutionSafety`, `build_execution_safety`), `src/execution/order_guards.py`; orchestrator `pre_submit_guards`; used by `run_ibkr.py`, `run_execution.py` (durable `--kill-switch`), `run_operations.py`, `src/trading/stack.py`. Items QB-155, QB-140. |
| G4 approval binding, intake | DONE (static) | New `src/execution/approval_binding.py`, `src/data_access/execution_safety_schema.py` (`risk_decision_consumption` etc.); `intake.from_decision` calls `bind_approval` (QB-137/138); `validation.py` expiry check 14 + `orchestrator.py` passes `expires_at` (QB-172); `portfolio/service.py` sets `valid_until`; both CLIs bind + consume (QB-156). `tests/execution/test_phase17_intake.py` fixtures updated. |
| G5 dry-run isolation | DONE (static) for `run_ibkr`/`run_execution`/`run_operations`; loop/paper/backtest/risk CLIs next | argparse exclusivity, `mode=ro`, no repository, no DDL. |
| G6 IBKR paper verification | DONE (static) | New `src/execution/adapters/ibkr/paper_verification.py` (UNVERIFIED mapping); `gateway.py` verify on connect + before every submit, explicit account, confirmation allow-list; `transport.py` `session_account_info`, post-send `possibly_sent`; `mock_transport.py`; `config.py` strict numbers, masked `describe()`; QB-160 env ceiling in `run_ibkr.py`/`stack.py`. Remaining: `check_gateway_account.py` ids (G10). |
| G7 order lifecycle | DONE (static) except QB-168 publication refusal | `service.py` cancel (QB-158), `reconciliation.py` + gateway executions search (QB-167), `execution_repository.py` restore (QB-169), lease + venue duplicate guard (QB-170), ledger rebuild (QB-171), mock-history refusal on real stacks (QB-168 PARTIAL: broker id kept `ibkr`). |
| G8 portfolio / paper arithmetic | DONE (static) | `sizing.py` v2 signed SHORT weights, v1 kept (QB-142); `risk_engine.py` projected HHI (QB-143 PARTIAL: volatility/drawdown stay measured) + `hard_skipped_scopes` on `RiskDecision` (QB-144); `paper/session.py` nets working orders (QB-146); `run_paper_session.py` durable controls (QB-147); `trading/outcomes.py` like-for-like P&L (QB-150); `trading/loop.py` + `accounts.py` derived health inputs (QB-141). `tests/portfolio/test_sizing.py` version assertion updated. G5: `run_trading_loop.py`, `run_paper_session.py`, `run_backtest.py`, `evaluate_portfolio_risk.py`, `run_session.py`, `run_market_data.py` (`--db` required, dry run on read-only in-memory copy); `--release-loss-limit` added to the loop CLI. |
| G9 capture read-only hardening | DONE (static) | `submission_guard.py` request allow-list + resolver re-wrap (QB-161); `config.py` `IBKR_CAPTURE_PORT` + `order_port_conflict`, `capture/stack.py`, gateway refusal (QB-175 code half); `mapper.py` field 6509 + gateway classification + `is_fresh` (QB-173); `capture/runner.py` symmetric skew (QB-176); new `ibkr/pacing.py` shared budget in `transport.py` (QB-177; unsubscribe not done). |
| G10 CI, workflows, docs | DONE (static) | 24 workflows (per `CHANGE_MANIFEST.md`): `--db data/marketlens.db --allow-protected-db` appended to every stage call (prefixes kept), inputs via `env:` + arrays, `eval` removed (QB-009, AC-1.4); `tests.yml` permissions + hermetic env + ledger removed from workspace (QB-202); `verify_phases.yml` test step removed (QB-013); `db_publication.py publish` refuses mock history (QB-168); `check_gateway_account.py` ids removed/masked (QB-163); `src/trading/scenarios.py` + `tests/trading/helpers.py` re-export + `audit_trading_readiness.py` (QB-180); README safe-run section + `--db` on 34 examples (QB-210); 4 `docs/quanonic` docs updated; register entry appended (prefix 263,807 B identical). Loss-limit baselines now recorded at the first --apply check (stack/run_ibkr build-time recording removed). |
| G11 loss limit | DONE (PARTIAL item) | `src/execution/loss_limit.py`, wired as durable gate + pre-submit guard in `run_ibkr.py`, `stack.py`, gate only in `run_execution.py`; `--release-loss-limit` in `run_trading_loop.py`; `tests/safety/test_loss_limit.py` (15). Residuals in `CLOSURE_MATRIX.md`. |
| Tests written | DONE | `tests/safety/` 6 modules, 147 test methods (after the review fixes) |
| Static checks | DONE | `STATIC_CHECKS.md` 24 PASS, 0 FAIL (after `run_v4_baseline.py --manifest` made required) |
| Option B run | DONE (3 runs) | run 1: 15 errors (copy builder dropped `src/research`/`tests/research`; `scenarios.py` missing `import random`; a test-helper bug) -> fixed; run 2: 271 tests, 2 errors, 8 skips; run 3 (final, after the review fixes): 283 ran, 273 passed, 2 errors (TD-35 workflow-text tests need `.github/`, absent from the copy by rule; both assertions hold statically), 8 skips (workflow-text module, by design). Every copy deleted; `_m02_verify` removed. |
| Independent review | DONE | 17 findings, no S0/S1; fixed 1, 2, 3 (masking), 5, 6, 7, 10, 13, 14, 15, 16; documented/owner 4, 8, 9, 11, 12, 17 (`00_MISSION_REPORT.md` §7) |
| Post-flight | DONE | HEAD, branch, 6 branches, stash 0, staged 0 unchanged; 181/241 baseline files byte-identical, the 60 changed all in `CHANGE_MANIFEST.md`; protected metadata unchanged; register prefix identical; snapshot 241/241; M01 deliverables unchanged; temp scripts deleted. [`postflight_hashes.txt`](postflight_hashes.txt) regenerated after the mission documents were final. |
| Mission | COMPLETE WITH GAPS | 41 rows: 33 CLOSED, 8 PARTIAL, 0 DEFERRED. Nothing committed, pushed or deployed. |
