# M08 — Part A report: post-launch hardening (engineering)

**Status: Part A COMPLETE.** One local commit on `quanonic-m08-hardening` (parent `origin/main` `a7a5cc7`):
`M08 Part A: post-launch hardening (engineering)`; this report is part of it, and the commit hash is in
`COMMIT_RECORD.md` (written after the commit, so not part of it). **Not pushed, not merged, nothing dispatched, nothing
deployed.** Next: owner gate **G1** (the `pipeline.yml` run of 2026-12-06, reviewed by the owner and the architect).

Evidence tags: VERIFIED (checked against the source of truth), TESTED (a test ran here), REPORTED (from the owner or
an earlier record), FIXTURE (synthetic data only), NOT VERIFIED, OWNER DECISION.

## 1. Read this first

1. **HIGH (O-M08-1): protected D20 content is on the live public dashboard.** At `a7a5cc7`, the audit of
   `docs/index.html` (counts and locations only) found **4 NEVER-class hits** in three classes:
   - protected experiment rows;
   - a protected-window impact row;
   - the protected predictor's coverage row.

   They were first published on 2026-08-31 and 2026-09-20 (from git metadata). The dashboard generator never applied
   protection rule v2: the base `src/dashboard.py` has 0 references to it (VERIFIED). A second pass found 14 more
   collectors reading rule-constrained tables without the rule. Rows *linked* to the protected study (for example
   signals from a protected model) carry no marker, so whether they are on the live page is **NOT VERIFIED**.

   The generator is fixed and TESTED (FIXTURE). The live page changes only when a workflow regenerates it after the
   merge. **Owner decisions:**
   - how to clean the live page (recommended: run *Rebuild Dashboard* once right after the merge);
   - whether to rewrite git history (recommended: no);
   - whether the D20 study now counts as *potentially seen* (for the architect).
2. **O-M08-10 blocks Part B's database diagnostics.** No "M05/M06 denylist harness" module exists. M08 built
   `src/safety/denylist_reader.py` from the M05/M06 pieces. Until the owner accepts it as the harness, Part B will not
   open `_m08_realdata`.
3. **Nothing here is evidence of predictive or trading value.** Every model is EXPERIMENTAL; the page now says so.

## 2. What was done (file by file, summary level; full list: `CHANGE_MANIFEST.md`)

| Step | Files | What changed | Evidence |
|---|---|---|---|
| A0 | branch; `BASELINE_HASHES.md`; M07b `COMMIT_RECORD.md` (carried, committed as found) | baseline run: 7,013 tests, `FAILED (failures=1, skipped=155)`; the one failure is the pre-existing Windows capture-lock environment failure | TESTED (A0) |
| A1 | `SECURITY_GUIDANCE_CHECK.md` | the Security Guidance plugin: its reviewers would read files and call the API only with a credential or gateway CLI; inactive today | VERIFIED (code, log); O-M08-2 |
| A2 | `tests/safety/test_m08_pages_guard.py` | Pages build-risk guard for `docs/` | TESTED |
| A3 | `src/domain/trading_loop_models.py`, `src/trading/eligibility.py`, `src/trading/repository.py`, `src/data_access/trading_loop_schema.py`, `scripts/version_comparison_report.py`, 3 test expectations, 2 docs, `VERSIONING_DECISIONS.md` | the gate is versioned `elig-v2` (recorded per decision in a new nullable `gate_version` column; `elig-v1` kept for provenance); `version-comparison-v4` | TESTED; O-M07-3/4 |
| A4 | `requirements.txt`, `DEPENDENCY_AUDIT.md`, `tests/safety/test_m08_dependency_pins.py` | `numpy==2.5.5` | TESTED; the CI-resolved version is REPORTED (owner's saved log), not read with `gh` (B-1) |
| A5 | `scripts/migrate_unique_indexes.py`, `src/data_access/unique_index_migrations.py`, `RUNBOOK_UNIQUE_INDEXES.md`, tests | read-only `--check`; guarded all-or-nothing `--apply` / `--rollback` (confirmation, digest, verified backup) | TESTED (FIXTURE rehearsal); not run on real data (D-M08-11); O-M08-4 |
| A6 | 27 workflows, `docs/quanonic/ci/ACTIONS_PINS.md`, `tests/safety/test_m08_actions_manifest.py`, `test_m05_action_pinning.py`, `POST_MERGE_WATCH.md` | 56 `uses:` lines moved to the Node-24 releases (checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2); nothing else in those files | TESTED; static diff VERIFIED (only `uses:` lines and the A8 step); proof on GitHub only after the merge |
| A7 | `src/email_notifier.py`, `scripts/alert_selftest.py`, `.github/workflows/alert-selftest.yml` (new, manual), `test_email_setup.py`, `RUNBOOK_ALERTS_GMAIL.md`, `tests/safety/test_m08_alerts.py`, TD35 inventory | Gmail SMTP with STARTTLS/SSL chosen by port and a verifying TLS context; 15 s timeout; redacted errors; a manual self-test | TESTED (FIXTURE); the real send needs the owner's account and secrets |
| A8 | `scripts/run_health_summary.py`; one step in `daily.yml` and `pipeline.yml`; `tests/safety/test_m08_run_health_summary.py` | a public-safe run health summary (report-only, never fails the run) | TESTED; on GitHub only after the merge; O-M08-5/6 |
| A9.1–A9.4 | `docs/quanonic/dashboard/EXPOSURE_MANIFEST.md`, `scripts/public_exposure_audit.py`, `src/safety/public_exposure.py`, `src/dashboard.py`, `tests/safety/test_m08_dashboard_exposure.py`, `test_m08_exposure_audit_script.py`, 2 synthetic payload fixtures | inventory and classification; counts-only audit; NEVER removed from all output (rule-v2 predicate in every constrained collector query, with a structural guard; sanitiser, including JSON-encoded strings); verdict labels from the stored evaluation; staleness indicator; both data formats render; compact JSON | TESTED (FIXTURE; mutation checks fail the tests); the size target is not met (O-M08-8) |
| A9.5 | `scripts/build_owner_dashboard.py`, `src/safety/denylist_reader.py`, `docs/quanonic/RESEARCH_PROGRESS.md`, `tests/safety/test_m08_owner_view.py` | the local owner view (refuses any git working tree; 6 sections; fail closed; no outcome, attribution or memory figures, see A10); M09–M13 left *not defined* for the architect | TESTED (FIXTURE); real build is B6; O-M08-10 |
| A10 | `docs/TECHNICAL_DEBT_REGISTER.md` (appended), `CHANGE_MANIFEST.md`, `POSTFLIGHT_HASHES.md`, `CHECKPOINT.md`, this report, `00_MISSION_REPORT.md` | close-out | — |

## 3. Test evidence (this machine, this mission)

**Full CI-parity run (A10).** Method:

- a fresh Python 3.12 venv from `requirements.txt` only;
- a data-free copy with a disposable git repository;
- `PYTHONPATH=src`, `MARKETLENS_TEST_HERMETIC=1`, network black-holed;
- `python -m unittest discover -s tests -t . -v`, then `python src/check_registry_collisions.py`.

| | A0 baseline | A10 |
|---|---|---|
| Tests run | 7,013 | **7,162** (+149) |
| Result | `FAILED (failures=1, skipped=155)` | `FAILED (failures=1, skipped=155)` |
| Non-ok | `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` | the same test, nothing else |
| Skipped set | 155 | the same 155 tests (name-by-name comparison) |
| Registry-collision step | exit 0 | exit 0 |
| Duration | 1,319 s | 761 s |

**Deltas against A0.** All +149 tests come from the 10 new `tests/safety/test_m08_*` modules:

| Module | Tests |
|---|---|
| `test_m08_dashboard_exposure` | 33 |
| `test_m08_unique_index_tooling` | 27 |
| `test_m08_alerts` | 25 |
| `test_m08_owner_view` | 19 |
| `test_m08_run_health_summary` | 14 |
| `test_m08_versions` | 11 |
| `test_m08_exposure_audit_script` | 7 |
| `test_m08_actions_manifest` | 5 |
| `test_m08_pages_guard` | 5 |
| `test_m08_dependency_pins` | 3 |

No existing module changed its test count. The edited existing tests (pins, version strings, `elig-v2`, the TD35
inventory, the unique-index calls) pass.

**The one failure** is the pre-existing environment failure recorded since M03: on Windows the venv launcher's
`kill()` ends the launcher while the child interpreter still holds the capture lock. It passes on GitHub's Linux
runner (REPORTED, M07b `CI_PARITY_RUN.md` §3). M08 touches no capture file. Every other test passes.

**First A10 run, fixed before the commit.** The first full run (918 s) ended `FAILED (failures=4, skipped=155)`.
Besides the environment failure, three §52 leakage guards failed:

- `tests.outcomes.test_leakage`;
- `tests.attribution.test_engine_and_leakage`;
- `tests.memory.test_patterns_and_leakage`.

They allow no script outside its own stage to name the outcome, error-attribution or memory tables, and the new owner
view named three of them in its row counts. **The guards were not changed.** The owner view no longer counts those
tables (O-M08-11). A targeted re-run of the four affected modules gave 143 OK, then the full run above was repeated.

**Targeted runs during the mission** (all TESTED here; module lists in `CHECKPOINT.md`):

- dashboard and exposure set: 357 tests OK;
- owner view and exposure: 52 OK;
- alerts: 37 OK;
- run health summary: 14 OK;
- the 22 workflow-reading modules: 486 OK;
- after the A10 fix, the three leakage-guard modules and the owner view: 143 OK;
- after the pre-commit hygiene scan replaced one docstring example address in `src/email_notifier.py` with
  `alerts@example.com` (§2.4), the alert, notifier, run-summary and import-guard modules: 60 OK.

**Mutation checks** (in the disposable copy; restored afterwards):

- rule-v2 predicates set to `1=1` → 10 failures;
- one predicate removed → the structural guard fails;
- the owner-view reader predicate and the output guard disabled → 7 failures.

**Static checks (VERIFIED):**

- **Line endings:** 10 CRLF files are still CRLF; no file has mixed endings. The mission's `BASELINE_HASHES.md`
  metadata rows were normalised to LF.
- **Protected paths:** existence, size and mtime are identical to A0 for all 9. No protected path is staged.
- **Workflows:** only `uses:` lines (56 out, 56 in), the A8 step, and the new `alert-selftest.yml` changed. No
  trigger, schedule, concurrency or permission line changed. The M05 trigger fingerprints pass.
- **actionlint 1.7.12:** only the pre-existing `pipeline.yml:75:19` finding.
- **Register:** append-only (the old file is a byte-identical prefix).
- **Hygiene scan of the 83 commit paths:** no secret and no personal data in any added line. The only
  address-shaped strings are reserved test domains, detection patterns and pre-existing workflow lines.
  `CHECKPOINT.md` and `RUNBOOK_UNIQUE_INDEXES.md` contain local Windows paths under the owner's user folder, as
  5 files on `main` already do. The Part B pre-push hygiene scan (§2.8) reviews them.
- **Pages:** `docs/index.html` is unchanged. Only `docs/quanonic/*.md` changed; `.nojekyll` means no build.

## 4. What remains unverified, and why

| Item | Why it cannot be verified in Part A | Where it gets verified |
|---|---|---|
| The Node-24 action pins run on GitHub; checkout v7's separate credential file still lets the ledger/archive/dashboard pushes authenticate | only a real run on GitHub's runners proves it | `POST_MERGE_WATCH.md` rows 1–6, D1–D2, P3 |
| The A8 summary renders on GitHub and stays public-safe | same | watch rows 7–8 |
| The numpy version of the last green `tests.yml` run on `main` | `gh` is not installed (blocker B-1); the log endpoint needs a token | Part B, or the owner installs `gh` |
| The alert e-mails arrive | needs the owner's dedicated Gmail account, app password and the five secrets | `RUNBOOK_ALERTS_GMAIL.md`, then *alert-selftest* |
| The live page holds no linked protected rows | they carry no marker; only the real database can show them | after O-M08-10 (Part B), or simply after regeneration (O-M08-1) |
| The owner view on real data | Part A uses synthetic fixtures only (brief) | B6 |
| The unique-index migration on real data | owner-run later (D-M08-11) | `RUNBOOK_UNIQUE_INDEXES.md`, O-M08-4 |
| The ≤350 KB page weight | needs separate data files, which two workflows would not commit | O-M08-8 |

## 5. Owner questions (details and recommendations: `OWNER_QUESTIONS.md`)

| # | Priority | Question | Recommendation |
|---|---|---|---|
| O-M08-1 | **HIGH** | Live page, git history and the D20 study's blindness, after the public exposure | Rebuild the page right after the merge; leave history; the architect treats D20 as *potentially seen* from 2026-08-31 |
| O-M08-2 | MEDIUM | Security Guidance plugin reviewers could send protected files to the API once a credential exists (b): turn off only its LLM reviews in the user settings (`ENABLE_CODE_SECURITY_REVIEW=0`); keep the pattern warnings |
| O-M08-3 | LOW | Pin the other transitive dependencies with a constraints file? | (b): a `constraints.txt` from a green CI-parity venv; needs a `tests.yml` change |
| O-M08-4 | MEDIUM | Running release step 10 (unique indexes) | after both post-merge runs are green, owner-run with the runbook |
| O-M08-5 | LOW | Per-run counts exist only in step logs | (b): counts-only JSON under `$RUNNER_TEMP`, in a later mission that touches those stages |
| O-M08-6 | MEDIUM | The M04 report steps append full Markdown to the public run summary | (b) drop the two `cat` lines now (a workflow change), plus (c) public-safe report Markdown later |
| O-M08-7 | MEDIUM | Public elements classified OWNER-ONLY (not removed in M08) | per element: move rows 1–3 to the owner view; row 4 is your call; roles instead of names (5); exclude the empty trading sections (6); check the vendors' terms (7) |
| O-M08-8 | LOW | Page weight: separate data files need a workflow change | (b), after O-M08-7 |
| O-M08-9 | LOW | Pooled aggregates follow rule v2 as it is | keep rule v2; the architect confirms with O-M08-1 item 3 |
| O-M08-10 | MEDIUM (blocks Part B diagnostics) | Is `denylist-reader-v1` the M05/M06 harness? | accept it |
| O-M08-11 | LOW | Should the owner view be allowed past the §52 leakage guards, to show outcome, attribution and memory figures? | not now; decide together with O-M08-7 rows 2–3 |

Also for the architect: `docs/quanonic/RESEARCH_PROGRESS.md` lists M09–M13 as *not defined*; the roadmap is not M08's
to invent.

## 6. Gate G1

Part A is complete and committed locally (not pushed). Part B starts only after the owner types exactly:
`Resume Mission 08 Part B from CHECKPOINT.md under exactly the same rules.`
