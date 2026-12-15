# M09 — Checkpoint

**Resume:** `Resume Mission 09 from CHECKPOINT.md under exactly the same rules.` Part B only after G1, with
`Resume Mission 09 Part B from CHECKPOINT.md under exactly the same rules.`

| Item | Value |
|---|---|
| Branch | `quanonic-m09-data-expansion` (from `origin/main` `3887c45`; tracks `origin/main`, see `COMMIT_RECORD.md`) |
| Status | Part A committed (`f462a73`). G1 passed (owner addendum, 2026-12-09). Part B committed (`ec4f6b0`), merged with `origin/main` (`e319523`), review fixes committed (`d7f1f1e`), CI parity run 2 passed (the known non-ok only), records committed. Owner typed `APPROVE M09 PUSH` (2026-12-10). **Branch pushed (`c46da3d`) and PR mihneapetrustefan-dotcom/MarketLens#7 opened into `main`; not merged (never merged by Claude).** Next: the owner's checklist in the PR body, item 1 before the merge |
| Helpers (outside the repository) | `$env:USERPROFILE\Documents\marketlens\_m09_helpers\` (`ci_parity_m09.py`, `baseline_m09.py`; Part B scripts and outputs in `partB\`); CI-parity workspaces in `_m09_ci_parity\`; sample store `_research_store\sample\` |
| Next step | see the last row below |

| Step | State | Evidence / notes |
|---|---|---|
| A0.1–A0.2 preflight | DONE (VERIFIED) | Branch `quanonic-m08-hardening` `f15efa0`; only the 2 M08 records modified + the 5 never-staged protected files; noreply check passes |
| A0.3 snapshot | DONE (VERIFIED) | `_snapshots\M09_preflight_20261208T132954Z\`, SHA-256 equal |
| A0.4 fetch | DONE | `origin/main` `3887c45` |
| A0.5 branch | DONE | `git switch -c` accepted without a stash |
| A0.6 carried rows | DONE | `387026f` (2 files), noreply |
| A0.7 mission folder | DONE (uncommitted) | `MISSION_PROMPT.md` (no local user path in the prompt), `BASELINE_HASHES.md`, records |
| A0.8 baseline CI parity | DONE (VERIFIED) | 7,233 tests, 1 non-ok = the known Windows capture-lock test, 155 skipped; registry collisions 0. `evidence/A0_BASELINE_CI_PARITY.md` |
| A1 research store | IN PROGRESS (uncommitted) | `src/research_store/` (schema, location, timeutil, writer, reader, local_secrets, rate_limit, http); tests `tests/research_store/` |
| A2 SEC connector | IN PROGRESS (uncommitted) | `sec_items.py`, `sec_edgar.py`, `sec_current.py`; fixture tests |
| A3 Alpaca connectors | IN PROGRESS (uncommitted) | `alpaca.py`, `alpaca_stream.py`, `price_source.py`; fixture tests; docs read 2026-12-08 |
| A4 universe | IN PROGRESS (uncommitted) | `universe.py` (`universe-v1`); synthetic cases |
| A1 guards, owners, ignore, sizing | DONE (uncommitted, TESTED) | `tests/safety/test_m09_research_store_guards.py` (13 OK); `table_owners.py` declares the 14 `rs_*` tables (owner tests 19 OK); `.gitignore` M09 block (git check-ignore VERIFIED); `sizing.py` + `evidence/A1_SIZING.md` (5 OK; 17.4 GB est., 814.6 GB free) |
| A8 encrypted publication | DONE except records (uncommitted) | `db_encryption.py` (+ `dependency_missing` refusal); v2 publication; the 8 adapted tests pass (26 targeted OK); new `tests/scripts/test_m09_db_encryption.py` (33 OK before the dependency/wiring tests were added); `cryptography==51.0.1` pinned; `DB_ENCRYPTION_KEY` env on 44 steps in 25 workflows (§2.6 item 1 only); `run_health_summary.py` accepts `.db.enc` (+1 test, 15 OK); M08 `RUNBOOK_UNIQUE_INDEXES.md` passes `--key-file`; `RUNBOOK_DB_ENCRYPTION_KEY.md`; `PROPOSAL_PLAINTEXT_ASSET_DELETION.md`; OWNER_QUESTIONS O-M09-1..7 (**O-M09-2 blocks the merge**: downloads run before `pip install`) |
| A8 test run | DONE (TESTED) | `test_m09_db_encryption` + the 3 publication modules: 127 OK (631 s) |
| A1–A4 status | DONE (uncommitted, TESTED) | the IN PROGRESS rows above are complete: `tests/research_store/` 108 OK with A5–A6 |
| A5 backfill CLI | DONE (uncommitted, TESTED) | `scripts/research_backfill.py` (plan/status/sources, resume, caps, exit codes); `RUNBOOK_RESEARCH_BACKFILL.md`; `test_m09_backfill_cli.py` 15 OK |
| A6 data quality | DONE (uncommitted, TESTED) | `src/research_store/quality.py` (`research-data-quality-v1`, counts and rates only); `scripts/research_data_quality.py`; `test_m09_quality.py` 17 OK; writer bar-revision line reformatted (no behaviour change) |
| A7 design doc | DONE (uncommitted) | `docs/quanonic/research/RESEARCH_STORE_DESIGN.md`; README section "Mission M09" |
| A9.1 O-M08-14 | DONE (uncommitted, TESTED) | `signal-eval-v2` (default; new `signal_outcomes_v2` / `signal_evaluations_v2`; v1 refused unless the protected opt-in); `test_m09_signal_eval_v2.py` with 4 related modules: 89 OK; dashboard still reads v1 (O-M09-8) |
| A9.2 O-M08-15 | DONE (uncommitted, TESTED) | `feature-source-owner-v1`: stage 7 owns `event.independent_source_count`, stage 6 no longer writes or deletes it; `test_m09_feature_source_owner.py` with 3 related modules: 81 OK |
| A9.3 P14 | DONE (uncommitted, TESTED) | `constraints.txt` (25 pins; certifi and tzdata unpinned with the reason); 28 install lines `-c constraints.txt` (§2.6 item 2); `test_m09_constraints.py` with 4 related modules: 68 OK |
| A9.4 P15 | DONE (uncommitted, TESTED) | `run-metrics-v1` (`src/pipeline/run_metrics.py`; stages 2, 7, 9, 10); no workflow change (`$RUNNER_TEMP`); `test_m09_run_metrics.py` with 4 related modules: 85 OK |
| A9.5 O-M08-6(c), F11 | DONE (uncommitted, TESTED) | `public-report-v1` (`src/safety/public_report.py`); data-health and model-monitoring files counts-only by default, `--owner-detail` refused on a runner (O-M09-11); 18 unwrapped workflow scripts now print through `stage-output-filter-v1` (registry-check output byte-identical); `test_m09_public_safe_reports.py` 17 OK; 3 existing tests now request `--owner-detail` for full-detail answers |
| A9.6 F12 | DONE (uncommitted, TESTED) | `render_page` refuses an unprojected payload (`UnprojectedPayload`); `test_m09_render_page_guard.py` 7 OK; 3 template-compatibility tests use the unchecked fill for the 2 historic formats and assert the refusal (62 OK) |
| A9.7 reduce step | DONE (uncommitted, TESTED) | `daily.yml` step is an explicit, logged skip (§2.6 item 3); script and M03 guard unchanged; `test_m09_reduce_step.py` 4 OK; `archive_articles.yml` unchanged (O-M09-9) |
| A9.8 user paths | DONE (uncommitted, VERIFIED) | 7 occurrences in 5 M03–M05 records (none marked append-only) replaced with `<user>`; 0 left in the searched folders |
| A10 legacy health | DONE (uncommitted, VERIFIED) | `LEGACY_HEALTH.md` from the 10 most recent `daily.yml` run logs (read-only) and code reading; owner decisions L1–L6 listed, not taken; no code change (D13) |
| A11.1 CI parity | DONE (VERIFIED) | run 2, the evidence for the commit: merged tree `7a686a3` (`origin/main` `8ba69b9` + snapshot `b5f675d` of the staged index): **7,454 tests, 1 non-ok = the known Windows capture-lock test, 155 skipped**; registry collisions exit 0; +221 tests against A0, all accounted for by module; Pages guard 5 OK. Run 1 (`3887c45` + `17ae90f`) gave the same result; it was repeated because `main` moved by 6 bot commits (2 non-Part-A files). `evidence/A11_CI_PARITY.md` |
| A11.2 records | DONE | `CHANGE_MANIFEST.md` (C-01..C-31), `POSTFLIGHT_HASHES.md`, this file |
| A11.3 scan, noreply | DONE (VERIFIED) | 11 hits in the change set, all false positives; user-name check 0; noreply PASS. `evidence/A11_PRECOMMIT_SCAN.md`; the staged-set rerun is in `COMMIT_RECORD.md` |
| A11.4 commit | DONE (VERIFIED) | `f462a73` `M09 Part A: research store, SEC/Alpaca connectors, universe, encrypted publication, M08 carry-overs` (138 files, parent `387026f`, noreply); postflight blob ids 137/137 equal; **not pushed**. `COMMIT_RECORD.md` |
| A11.5 report | DONE (uncommitted) | `PART_A_REPORT.md`; with this row, the G1 status and the `COMMIT_RECORD.md` Part A section it is uncommitted until the next commit (C-30) |
| A11.6 | DONE | nothing pushed; no pull request |
| G1 | WAITING (OWNER DECISION) | the owner creates `_secrets\alpaca.env` (Alpaca paper keys) and `_secrets\sec_contact.env` (on 2026-12-09 neither existed; metadata only) and reviews Part A |
| Next | Part B only after `Resume Mission 09 Part B from CHECKPOINT.md under exactly the same rules.` (B0 re-entry: the branch and commit `f462a73`, the two secret files by metadata only, the hashes) | |
| G1 (update) | PASSED (OWNER DECISION) | owner addendum 2026-12-09: Part A accepted (CI parity on `7a686a3`: 7,454 tests, the known Windows non-ok only); both secret files exist; decisions O-M09-1..11 and the §2.6 extension (items 4–6) recorded in `OWNER_QUESTIONS.md` (Part B) |
| B0 preflight | DONE (VERIFIED) | HEAD `f462a73`; only the Part A records uncommitted (C-30); `alpaca.env` 112 B, `sec_contact.env` 55 B (metadata only); protected metadata = Part A postflight (15 entries); `git fetch origin`: `origin/main` `dd62954` (1 bot commit after `8ba69b9`, `docs/index.html` only); no merge in B0. `evidence/B1_LIVE_SAMPLE.md` |
| B1 live sample | DONE (VERIFIED) | 32 SEC entries / 31 Alpaca symbols; SEC 339 of 2,000 requests, Alpaca 318 of 1,500, all 2xx (no 403, 429, 5xx or network error); status classes now in the run totals (C-32). O-M09-5: A2.1 252 vs submissions 52 requests = 4.85× < 5× → A2.1 kept; 249/249 agreement. `evidence/B1_LIVE_SAMPLE.md` |
| B2 verdicts | DONE (VERIFIED) | D6: 99.82% of the delisted names' listed sessions have a bar → EODHD not recommended for bars (no `APPROVE EODHD`, no `eodhd.env`); survivorship in the asset master (O-M09-13); `asof` splicing (O-M09-15); news from 2026-04-29 only (O-M09-14); actions scope (O-M09-16); quality report 0 PIT violations; universe on 8 sessions (268,824 rows, O-M09-17); fixes C-33, C-34. `evidence/B2_VERDICTS.md` |
| B3 sizing and plan | DONE (TESTED) | `research-sizing-v2` (measured defaults), `FULL_RUN_TYPES` fix (C-35), `--plan` run: about 28 h, about 6.6 GB without the universe, 805.7 GB free. `evidence/A1_SIZING.md` (replaced), runbook updated |
| B3a workflows and reports | DONE (TESTED) | O-M09-2 reorder in 24 jobs + `TestInstallBeforeDownload`; O-M09-7 comments (20 lines; the `daily.yml` concurrency-block comment kept, frozen fingerprint); O-M09-9 archive skip; O-M09-10 `version-comparison-public-v1` (9 new tests, 215 OK over 10 modules); workflow tests 69 OK; A8 set 243 OK (803 s); diff classifier merge base → working tree: items 1–6 only, 0 unexplained, 0 YAML problems (Part B alone: items 4–6) |
| B3 records | DONE | `CHANGE_MANIFEST.md` C-32..C-45, `OWNER_QUESTIONS.md` (G1 decisions, O-M09-12..17), `RESEARCH_STORE_DESIGN.md` (O-M09-1 relaxation, Part B rules, documentation read), `TECHNICAL_DEBT_REGISTER.md` (appended) |
| B4 optional cross-check | NOT DONE (optional, "only if useful") | not performed: it needs a §2.1(c) copy of the production database, and no Part B verdict depends on it. Agreement of the sample with the production events and price cache: NOT VERIFIED |
| B5 | DONE up to the push | see the B5 rows below |
| B5 commit | DONE (VERIFIED) | `ec4f6b0` `M09 Part B: live sample verdicts, measured sizing, G1 owner decisions` (49 files, parent `f462a73`); staged scan 0 hits after one fix (a test literal of a protected predictor name, now taken from the script); noreply PASS. `COMMIT_RECORD.md` |
| B5.1 merge | DONE (VERIFIED) | `git fetch origin`: `origin/main` `dd62954` (unchanged since B0). `git merge --no-ff origin/main`: `e319523`, no conflict (`origin/main` changed only `docs/index.html` and one article archive, no overlap with the branch); ahead 4, behind 0 |
| B5.2 checks | DONE on `e319523` (VERIFIED) | actionlint 1.7.12: only the pre-existing `pipeline.yml:75:19`; Pages guard 5 OK; exposure audit of a public page built outside the repository from an empty synthetic database: 0 NEVER-class hits; CI parity run 1 on `e319523`. `evidence/B5_VERIFICATION.md` |
| B5.3 scan | DONE (VERIFIED) | `origin/main..HEAD`: 143 files, 14 hits, all false positives (the 11 of Part A, 3 × the public noreply attribution address in the M08 commit record); noreply PASS on all 4 commits |
| B5.4 review | DONE: APPROVE WITH FINDINGS | fresh read-only reviewer; checks 1–6 PASS; 3 should-fix record findings and 5 code notes; dispositions in `evidence/B5_VERIFICATION.md`; fixes C-46..C-51 (3 code fixes TESTED, record corrections, new O-M09-18) |
| B5 fixes commit | DONE (VERIFIED) | `d7f1f1e` `M09 B5: independent review fixes and record corrections` (15 files, parent `e319523`); staged scan 0 hits; noreply PASS. `COMMIT_RECORD.md` |
| B5.2 CI parity run 2 | DONE (VERIFIED) | on `d7f1f1e` (its own tree `2ef9cbdf` = merged with `origin/main` `dd62954`): **7,476 tests, 1 non-ok = the known Windows capture-lock test, 155 skipped; registry collisions exit 0**; +3 = the three new tests. Run 1 on `e319523`: 7,473, the same non-ok. `evidence/B5_VERIFICATION.md` |
| B5.8 report and records | DONE | `00_MISSION_REPORT.md`, `evidence/B5_VERIFICATION.md`, `COMMIT_RECORD.md`, `POSTFLIGHT_HASHES.md` (Part B), this file; in the records commit (id in `COMMIT_RECORD.md`) |
| B5.5 pre-push summary | DONE | shown to the owner; the owner typed exactly `APPROVE M09 PUSH` (2026-12-10) |
| B5.6 push and PR | DONE | 2026-12-10 16:06 UTC: `git fetch` first showed `origin/main` moved `dd62954` -> `751b169` (6 automated run commits: `docs/index.html` and one article archive only; the branch touches neither; `git merge-tree` clean). The approved commits were pushed unchanged: `git push -u origin quanonic-m09-data-expansion` (remote head `c46da3d`); `gh pr create` opened mihneapetrustefan-dotcom/MarketLens#7, base `main`, state open, mergeable. Details in `COMMIT_RECORD.md` B5.6 |
| B5.7 PR checklist | DONE | in the PR body, items 0-6 in the B5.7 order (item 0 from the owner addendum) |
| Merge | OWNER | never by Claude; item 1 (`DB_ENCRYPTION_KEY` secret and USB backup) comes **before** it |
| D15 | POST-MERGE OWNER CHECK | the 2026-12-13 `pipeline.yml` run has not happened (today 2026-12-09). Read-only: the latest scheduled run (2026-12-09 14:30 UTC, success) has no HTTP 403 in its log |
