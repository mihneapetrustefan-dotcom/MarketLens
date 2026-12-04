# M08 — Post-launch hardening: checkpoint log

Mission directory: `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/` (the brief's `missions/M08/`, named
after the M07/M07b convention `M<nn>_<slug>_<date>`).

Resume phrases (brief, top):

- `Resume Mission 08 from CHECKPOINT.md under exactly the same rules.` (interrupted work in either part)
- `Resume Mission 08 Part B from CHECKPOINT.md under exactly the same rules.` (only after the owner passes gate G1)

Resume rule: read this file and the git state first (`git --no-optional-locks status`, `git log -1`); never repeat a
commit; never push without the owner's typed `APPROVE M08 PUSH` (Part B, B10).

## Current state

| Item | Value |
|---|---|
| Part | **A complete**; Part B not started (it starts only on the owner's exact phrase, after G1) |
| Last completed step | **A10 — Part A complete.** One local commit `M08 Part A: post-launch hardening (engineering)` (hash in `COMMIT_RECORD.md`, written after the commit). Not pushed |
| Next step | Part A complete. Waiting for owner gate G1 (pipeline.yml run of 2026-12-06 reviewed by the owner and the architect). |
| Open blockers | **B-1 `gh` missing** (see below); owner question **O-M08-10** (is `denylist-reader-v1` the harness?) blocks Part B's diagnostics on `_m08_realdata` |

## Blockers

### B-1 — `gh` (GitHub CLI) is not installed (2026-12-04)

`gh` is not on this machine, so the read-only `gh run view --log`, `gh api` GET and (Part B) `gh release download` and
`gh pr create` cannot run. No token-based workaround was attempted (brief, "Tooling availability"). Unauthenticated
read-only GitHub requests were used where they need no token (public repository web contents, `git ls-remote`, the
public REST API without a token); the job-log endpoint needs authentication and returned **403**.

**Owner, to unblock (exact steps):**

1. Open **PowerShell** and run:

   ```powershell
   winget install --id GitHub.cli
   ```

   Expected: `Successfully installed`. Close PowerShell and open a new one (so `gh` is on the PATH).
2. Run:

   ```powershell
   gh auth login
   ```

   Answer the prompts: **GitHub.com** → **HTTPS** → **Login with a web browser**. Copy the one-time code shown, press
   Enter, paste the code in the browser page that opens and approve.
3. Check:

   ```powershell
   gh auth status
   ```

   Expected: `Logged in to github.com account <owner>` (your GitHub user name, the `<owner>` in
   `github.com/<owner>/MarketLens`).

Steps that need `gh`: A4.1 (read the numpy version from the latest green `tests.yml` log; done instead from the owner's
saved CI log and a fresh CI-parity install, recorded as REPORTED, see `DEPENDENCY_AUDIT.md`), A6 (done with
unauthenticated reads), and Part B (B1 run list and logs, B1.4 release download, B10 PR). Part B cannot start without it.

## A0 — Preflight and branch start (2026-12-04)

| Check | Value | As expected? |
|---|---|---|
| Branch before | `quanonic-local-m01-m03` | yes (brief §0) |
| Uncommitted before | ` M` M07b `COMMIT_RECORD.md` (+26 lines, an append); `??` the 3 `docs/QUANT_MODELS_V4_*` and `docs/recovery/` (never read; untracked since before M07) | yes (only the expected append) |
| Snapshot | `C:\Users\mihne\Documents\marketlens\_snapshots\M08_preflight_20261204T172014Z\docs\quanonic\missions\M07b_ci_parity_fix_2026_12_03\COMMIT_RECORD.md`, SHA-256 `837faab345b07128a218249219a5497330b5e6708b5bcd041167ee46bf2788ea`, copy = source | yes |
| `git fetch origin` | `origin/main` = `a7a5cc75bdcb68909c1ccb563af3fd35efad1c2a` ("Actualizare automata 2026-12-04 10:41 UTC"), after the PR #4 merge `353222a` and the production dashboard commits | yes |
| Branch | `git switch -c quanonic-m08-hardening origin/main`: git carried the append (no stash needed). Note: creating a branch from a remote-tracking branch sets its upstream to `origin/main` automatically (git's default `branch.autoSetupMerge`); nothing is pushed, and B10's `git push -u origin quanonic-m08-hardening` sets the upstream to the M08 branch | yes |
| Carried append | working-tree SHA-256 `837faab3…88ea` = snapshot | yes |
| Remote | `origin` = `https://github.com/mihneapetrustefan-dotcom/MarketLens.git` (fetch, push) | yes |
| Repository `user.email` | noreply: **yes** (`…@users.noreply.github.com`) | yes |
| Protected metadata | `BASELINE_HASHES.md` §2 (existence, size, mtime only) | — |

### A0.8 — M08 test baseline (CI parity, brief §2.9)

Workspace `C:\Users\mihne\Documents\marketlens\_m08_ci_parity\baseline_20261204T172448Z\` (outside the repository):
data-free copy of HEAD `a7a5cc7` + the carried append (1,043 files; 55 filtered out by path), disposable `git init`
(no remote), fresh venv from `requirements.txt` with Python 3.12, `PYTHONPATH=src`, `MARKETLENS_TEST_HERMETIC=1`,
network black-holed (dead proxies), `python -m unittest discover -s tests -t . -v`, then
`python src/check_registry_collisions.py`. Pre-run problems: none.

| | M08 baseline |
|---|---|
| Tests run | **7,013** |
| Result | `FAILED (failures=1, skipped=155)` |
| Non-ok | `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` (`AssertionError: False is not true` at the re-acquire after `kill()`) |
| Classification | **environment, pre-existing** (Windows venv launcher: `kill()` ends the launcher while the child interpreter still holds the lock). Recorded since M03 (M03/M04/M05/M06 regression reports, M07b `CI_PARITY_RUN.md` §3: passes on GitHub's Linux runner). No capture file is touched by M08 |
| Registry-collision step | exit 0 |
| Duration | 1,319 s |

Evidence: TESTED (this run).

## Progress

| Step | Status | Evidence / notes |
|---|---|---|
| A0 | DONE | above |
| A1 | DONE | `SECURITY_GUIDANCE_CHECK.md`; owner question O-M08-2 |
| A2 | DONE | `tests/safety/test_m08_pages_guard.py` (5 tests, OK in the dev copy) |
| A3 | DONE | `elig-v2`, `version-comparison-v4`; `VERSIONING_DECISIONS.md`; `tests/safety/test_m08_versions.py` (11 tests OK) |
| A4 | DONE | `numpy==2.5.5` pinned; `DEPENDENCY_AUDIT.md`; `tests/safety/test_m08_dependency_pins.py` (3 OK); M07b import guard re-run OK |
| A5 | DONE | `--check` (read-only, bounded sample) and guarded, all-or-nothing `--apply` / `--rollback` in `scripts/migrate_unique_indexes.py` + `src/data_access/unique_index_migrations.py`; `RUNBOOK_UNIQUE_INDEXES.md`; `tests/safety/test_m08_unique_index_tooling.py` (synthetic rehearsal) + M04/M06 suites OK; owner question O-M08-4 |
| A6 | DONE (A6.7 `POST_MERGE_WATCH.md` written after A8) | 56 `uses:` lines moved to Node-24 SHAs (checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2), nothing else changed; `docs/quanonic/ci/ACTIONS_PINS.md`; `tests/safety/test_m08_actions_manifest.py`; actionlint 1.7.12: only the pre-existing `pipeline.yml:75:19` finding |
| A7 | DONE | `src/email_notifier.py` (port-chosen STARTTLS/SSL with a verifying context, 15 s timeout, redaction, `last_error`); `scripts/alert_selftest.py`; `.github/workflows/alert-selftest.yml` (manual, read-only, group `alert-selftest`, 5 min); `test_email_setup.py` prints redacted; `RUNBOOK_ALERTS_GMAIL.md`; `tests/safety/test_m08_alerts.py` + `tests/test_email_notifier.py` 37 OK; with M04/M05/TD35/workflow-safety/manifest: 149 run, 148 OK + 1 error (runbook not yet written), fixed and re-run OK; TD35 INVENTORY and M05 FROZEN_TRIGGERS classify the new workflow; no Telegram code |
| A8 | DONE | `scripts/run_health_summary.py` (allowlist, validated values, NEVER-pattern filter per line, protected paths refused, page used only if regenerated in the run, always exit 0); one step `Run health summary (public-safe, report-only)` (`if: always()`, `continue-on-error: true`, env `STEPS_JSON`/`JOB_STATUS`/`EVENT_SCHEDULE`, no secret) before the final failure alert in `daily.yml` and `pipeline.yml`; `tests/safety/test_m08_run_health_summary.py` 14 OK; all 22 workflow-reading test modules 486 run OK; actionlint: only the pre-existing finding; owner questions O-M08-5 (per-run counts are log-only) and O-M08-6 (M04 report Markdown in the public summary) |
| A9.1–A9.4 | DONE | Manifest; scanner; sanitiser (now also decodes JSON-encoded strings); verdicts; staleness; compact JSON (size: O-M08-8). **A9.4.1 part 2:** 14 more collectors read rule-v2-constrained tables without the predicate. Fixed: 57 exact replacements in `src/dashboard.py` (`_keep`, `_keep_pattern`, `_not_protected_challenger`). Tests: planted-link tests, a structural guard and JSON-string tests. A mutation of the predicates fails them. Dashboard and exposure set: 357 tests OK. The published-page audit still shows the same 4 NEVER hits; linked rows are NOT VERIFIED there (O-M08-1 addendum, O-M08-9). |
| A9.5 | DONE | `scripts/build_owner_dashboard.py` (output guard, sections 1–6, sanitise + final NEVER scan, exit 0/2/3); `src/safety/denylist_reader.py` (path guard, `mode=ro`, `query_only`, authorizer, protected-table pre-check, rule v2); `docs/quanonic/RESEARCH_PROGRESS.md` (M09–M13 not defined; for the architect). Tests: `tests/safety/test_m08_owner_view.py`, 19 tests, synthetic only; owner-view + exposure modules 52 OK; mutations of the reader predicate and the output guard fail 7 tests. O-M08-10 asks whether the reader is the §2.1 harness. |
| A10 | DONE | First full CI-parity run (`_m08_ci_parity/a10`, fresh venv, 918 s): 7,162 tests, `FAILED (failures=4, skipped=155)`: the known capture-lock environment failure, plus three §52 leakage guards (outcomes, attribution, memory) flagging `scripts/build_owner_dashboard.py`, which named those tables in its row counts. Fix: the owner view no longer names them; guards unchanged; O-M08-11. Targeted re-run of the 4 modules: 143 OK. **Second full run (761 s): 7,162 tests, `FAILED (failures=1, skipped=155)`**, the only failure being the pre-existing environment failure; skipped set identical to A0 by name; registry-collision exit 0. Delta: +149 tests, all in the 10 new `test_m08_*` modules. Register entry appended (old file a byte-identical prefix). Pre-commit hygiene scan of the 83 paths: no secret, no personal data; one docstring example address on a real mail domain in `src/email_notifier.py` replaced by `alerts@example.com` (§2.4); the alert, notifier, run-summary and import-guard modules re-run: 60 OK. `CHANGE_MANIFEST.md`, `POSTFLIGHT_HASHES.md` (interim), `PART_A_REPORT.md`, `00_MISSION_REPORT.md` written; noreply check; one local commit (explicit paths). Not pushed. |
