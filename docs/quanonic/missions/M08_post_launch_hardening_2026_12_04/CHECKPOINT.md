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
| Part | **B in progress** (G1 passed; owner addendum of 2026-12-06, decisions P1–P21) |
| Last completed step | B10: branch pushed (`28db770`), PR 5 opened against `main` (not merged) |
| Next step | Owner: review and merge PR 6 when ready, then check the live `docs/signals.html`. Remaining post-merge checklist items 2–4 (alerts, first `daily.yml` / `pipeline.yml` runs, unique indexes after two green pipeline runs). Next mission: commit this file and `COMMIT_RECORD.md` first (owner instruction); delete `_owner_view` and `_m08_helpers` after the post-merge checks |
| Open blockers | None for the diagnostics: **O-M08-12 decided (a)** on 2026-12-06 (`denylist-reader-v2` accepted). the push needs `APPROVE M08 PUSH` |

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
| Snapshot | `C:\Users\<user>\Documents\marketlens\_snapshots\M08_preflight_20261204T172014Z\docs\quanonic\missions\M07b_ci_parity_fix_2026_12_03\COMMIT_RECORD.md`, SHA-256 `837faab345b07128a218249219a5497330b5e6708b5bcd041167ee46bf2788ea`, copy = source | yes |
| `git fetch origin` | `origin/main` = `a7a5cc75bdcb68909c1ccb563af3fd35efad1c2a` ("Actualizare automata 2026-12-04 10:41 UTC"), after the PR #4 merge `353222a` and the production dashboard commits | yes |
| Branch | `git switch -c quanonic-m08-hardening origin/main`: git carried the append (no stash needed). Note: creating a branch from a remote-tracking branch sets its upstream to `origin/main` automatically (git's default `branch.autoSetupMerge`); nothing is pushed, and B10's `git push -u origin quanonic-m08-hardening` sets the upstream to the M08 branch | yes |
| Carried append | working-tree SHA-256 `837faab3…88ea` = snapshot | yes |
| Remote | `origin` = `https://github.com/mihneapetrustefan-dotcom/MarketLens.git` (fetch, push) | yes |
| Repository `user.email` | noreply: **yes** (`…@users.noreply.github.com`) | yes |
| Protected metadata | `BASELINE_HASHES.md` §2 (existence, size, mtime only) | — |

### A0.8 — M08 test baseline (CI parity, brief §2.9)

Workspace `C:\Users\<user>\Documents\marketlens\_m08_ci_parity\baseline_20261204T172448Z\` (outside the repository):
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

## Part B (started 2026-12-06, owner addendum: G1 passed, decisions P1–P21)

Note: this session had the addendum, the mission files and `CLAUDE.md`, but not the original brief's Part B text.
Where the addendum says "as written", the step follows what the mission files record about it (`PART_A_REPORT.md`,
`OWNER_QUESTIONS.md`, this file) and the M06/M07 real-data practice. Where anything was unclear, the stricter reading
was applied.

| Step | Status | Evidence / notes |
|---|---|---|
| B0 | DONE | HEAD `aba1fa4` (Part A commit), branch `quanonic-m08-hardening`; stash 0, staged 0; untracked set as at A10 (+ `COMMIT_RECORD.md`); the 9 protected paths' existence, size and mtime are identical to `BASELINE_HASHES.md` §2 (VERIFIED, metadata only); `gh auth status`: authenticated (metadata only; no token printed) |
| B1 | DONE (evidence collected) | `gh run list --created >=2026-12-03`: 36 runs, including run **47634219165** (scheduled `pipeline.yml`, 2026-12-06) and the first new-code `pipeline.yml` run 47183532210 (dispatch, 2026-12-03). Logs of 47183532210, 47634219165, 47597484572 (daily) and 47182155435 (bootstrap) saved under `_m08_realdata/20261206T*/reports/B1/` (outside the repository). Ledger head `ba30f052…` (GET) → asset `marketlens-18535b42….db` downloaded with `gh release download`, SHA-256 = pointer (VERIFIED), set read-only |
| §2.1.3 harness | **FAILED on v1, then PASSED on v2; diagnostics STOPPED** | `evidence/HARNESS_ACCEPTANCE.md`. v1 did not deny identifier-form protected column names (`…_60d`, `market_return_60d`); 0 such columns exist in the copy. `denylist-reader-v2` (tightening only) + 2 tests; 61 tests OK in the dev copy. Owner question O-M08-12 |
| B2 | DONE | Duplicates by design; first-run 0 = 628 duplicates + 1 abstention; 0 run-day signals excluded by rule v2 (VERIFIED, `evidence/DIAGNOSTICS_B2_B4_P20_B6_B8.md`). Informational: signals come from a model whose verdict is FAILED |
| B3 | DONE (finding) | Churn: stages 6 and 7 flip one `event.*` feature's `source` every run (189 of 189 rows). The rest is about 45 price-derived value changes. First run: 18,646 calculation-only re-stamps. Not fixed (stage changes limited to P20/P21): O-M08-15 |
| B4 | DONE | 0 deletions: manifest produced 133, retained 100, deleted 0; `events` 233 (VERIFIED) |
| P4 | DONE | `docs/quanonic/methodology/D20_BLINDNESS_STATUS.md`; register entry |
| P6, P8, P9, P10, P11 | DONE (local) | `public-view-v1`. `tests/safety/test_m08_public_view.py` 21 OK; 279→321 dashboard-related tests OK (dev copy) |
| P7 | DONE (local) | `tests/_owner_view_criterion.py`. The three guards are functions; planted violations fail them. 174 tests OK across the guards, the owner view and Part B (dev copy) |
| P12 | DONE (local) | two lines deleted; stale comment recorded (finding 8) |
| P13 | MEASURED (report only) | Local public page from the real copy: 423,313 bytes (gzip 85,758), was 800,412; target 350 KB not met |
| P18, P19 | DONE | `RESEARCH_PROGRESS.md`; `POST_MERGE_WATCH.md` §5 |
| P20 | DONE | Root cause confirmed in the database (the only 403 is the current-day 'now' request); no trading day lacks `SPY` minute bars; O-M08-13 expected to need no action |
| P21 | DONE (local) | `src/safety/stage_output.py`, 19 stage scripts plus `evaluate_signals.py` |
| New finding | RECORDED | `evaluate_signals.py` scores on d20 (O-M08-14); public page now aggregates only |
| Browser check (P6–P11 frontend) | DONE (TESTED, synthetic) | Built-in browser, pages served from `127.0.0.1` outside the repository. 18 views per page: `pre_m08`, `terminal_data_v2`, `public_view_v1` fixtures, and full and public pages built by the real collectors from the synthetic exposure database. **0 JavaScript errors** on all five. The public pages show the notice and the "not published" notes; the trading views are intercepted. A hand-planted payload (sections `available` without their aggregates) threw errors with and without the projection, so the errors come from that payload, not from Part B |
| CI-parity full suite (Part B code) | DONE (TESTED) | Data-free copy, the `tests.yml` command, 2026-12-06: **7,214 tests, `OK (skipped=155)`**, 1,502 s; registry-collision check exit 0. Against Part A's A10 run (7,162; `FAILED (failures=1, skipped=155)`): +52 tests, from the new and extended M08 modules; same skip count. The Windows capture-lock test that failed in A10 passed in this run (environment-dependent; REPORTED in M07b as passing on Linux) |
| B6 | DONE (TESTED, real copy) | Owner view built from the real copy outside every git tree: 0 NEVER hits, 0 withheld, 0 denied reads, all 15 moved sections shown |
| B8 | DONE (TESTED, real copy) | Public page built locally with the new generator, outside the repository: 0 NEVER hits (audit script too), no OWNER-ONLY section or field |
| B7 | DONE | Merge commit A `60f1009` (tree = prediction `fb58dc5`; only `main`'s 3 paths; 0 conflicts). Merged-tree suite: 7,215 tests, 1 environmental failure (A10 baseline), 155 skipped. `COMMIT_RECORD.md` |
| Commit B | DONE | `f6b689b` on `quanonic-m08-hardening`, 52 paths, owner instruction "Yes, commit B". Branch 3 ahead of `origin/main`. Not pushed. `COMMIT_RECORD.md` |
| B9 | DONE | Independent read-only review of `60f1009..f6b689b`: the four addendum checks PASS. 12 findings (1 MEDIUM: F1, the daily summary named rating-changed companies). F1–F9 fixed in the working tree, each with a test that fails when its fix is undone (7 mutation checks); F10–F12 recorded (M09). Register third 2026-12-06 entry; `CHANGE_MANIFEST.md` B-20…B-26. Tests: 247 affected OK; full suite 7,233, 1 environmental failure (capture lock), 155 skipped; collision check exit 0. Owner view rebuilt from the real copy: unchanged |
| B11 | DONE (draft, uncommitted) | `00_MISSION_REPORT.md` covers P4, P13–P15, P20, P21, B9 and the FAILED-model note |
| Commit C | DONE | `d79dc23`, 14 paths, owner instruction "Yes, commit C". Branch 4 ahead of `origin/main`. Not pushed. `COMMIT_RECORD.md` |
| B10 pre-push | DONE | Scan clean except the 4 local-path lines, fixed by commit D `28db770` (owner option (b)). `origin/main` unchanged (`ca66eba`), fast-forward, 0 conflicts. Branch 5 ahead. Push waits for `APPROVE M08 PUSH` |
| B10 | DONE | `APPROVE M08 PUSH` typed by the owner. Pushed `quanonic-m08-hardening` = `28db770` (new remote branch). PR 5 → `main`, mergeable, `Tests` running. Not merged. `COMMIT_RECORD.md` |
| Clean-up | DONE (owner instruction, 2026-12-06) | Deleted outside the repository: `_m08_ci_parity` (test copies and environments) and `_m08_realdata` (the read-only copy of the published database asset, the ledger copy, reports). Kept until M08 is merged and the post-merge checks are done: `_owner_view`, `_m08_helpers`. `CHECKPOINT.md` and `COMMIT_RECORD.md` stay uncommitted until the next mission |
| Post-merge check | DONE (TESTED, read-only, owner instruction) | `origin/main` `f205f06` (merge `fb5a081` + rebuild). `docs/index.html`: 0 NEVER-class hits, all 23 owner-only paths absent, notice visible, 423,557 bytes (P13 target not met). Finding: `docs/signals.html` still the 2026-09-04 page with the P6 per-signal table. Copies deleted |
| Signals page | DONE (owner option (b), "Yes, go ahead") | Commit E `8dff2c3` on `quanonic-m08-hardening` (2 files: `docs/signals.html`, register entry), pushed; PR 6 → `main`, mergeable, `Tests` running. Not merged. The live page changes only after the owner merges. `COMMIT_RECORD.md` |
| PR 6 CI fix | DONE (owner approval, three conditions met) | `main` failed one published-page test since the rebuild. Commit F `f15efa0` updates that test for the public view (+ register entry). Full CI-parity suite on `main` + both commits: 7,233 tests, only the known Windows capture-lock failure, 155 skipped. Pushed `8dff2c3..f15efa0`; PR 6 has 3 files; `Tests` running. Not merged. `COMMIT_RECORD.md` |
