# M10A — Checkpoint

**Resume:** `Resume Mission 10A from CHECKPOINT.md under exactly the same rules.` Part B only after gate G1, with
`Resume Mission 10A Part B from CHECKPOINT.md under exactly the same rules.`

| Item | Value |
|---|---|
| Branch | `quanonic-m10a-research-framework` (from `origin/main` `f7fae48`; tracks `origin/main`) |
| Status | **M10A complete and merged: PR #8 merged by the owner on 2026-12-15 (merge commit `a0b676e`). These post-merge records are committed by M10A2 A0** |
| Commits in PR #8 | `babd5b4`, `0bdcd9f` (Part A), `edb7edf` (Part B), `4884de6` (merge of `origin/main` `689c998`), `e3b680e` (review fixes), `dc7fd8c` (records) |
| Next step | the owner's checklist in **"After the push"** below; nothing is left for Claude in M10A |
| Helpers (outside the repository) | `$env:USERPROFILE\Documents\marketlens\_m10a_helpers\` (`ci_parity_m10a.py`, `baseline_m10a.py`, `precommit_scan_m10a.py`, `redact_user_paths.py`); CI-parity workspaces in `_m10a_ci_parity\`; preflight snapshot in `_snapshots\M10A_preflight_20261213T093046Z\` |

| Step | State | Evidence / notes |
|---|---|---|
| A0 preflight, snapshot, branch, carried rows | DONE (VERIFIED) | `BASELINE_HASHES.md` §1; carried rows `babd5b4` |
| A0 baseline CI parity | DONE (TESTED) | 7,476 tests, 1 non-ok = the known capture-lock test, 155 skipped; collisions 0. `evidence/A0_BASELINE_CI_PARITY.md` |
| A1 research-store-v2 migration and seal | DONE (TESTED) | `schema_v2.py`, `holdout.py`, `writer.migrate_v2`; `test_m10a_schema_v2` 17 |
| A2 security master v2 and cost design | DONE (TESTED, FIXTURE) | `security_master.py`, `sec_listing.py`, `SECURITY_MASTER_V2_DESIGN.md`; `test_m10a_security_master` 21; Q-M10A-3 |
| A3 bars, actions, returns v2 | DONE (TESTED, FIXTURE) | `test_m10a_bars_returns` 15 |
| A4 universe-v2 | DONE (TESTED, FIXTURE) | `test_m10a_universe_v2` 5; Q-M10A-5 |
| A5 events, subtypes, clock | DONE (TESTED, FIXTURE) | in `test_m10a_event_study` |
| A6 event-study-v2 | DONE (TESTED, FIXTURE) | `EVENT_STUDY_V2_SPEC.md`; `test_m10a_event_study` 20 |
| A7 backtest-v2 and costs | DONE (TESTED, FIXTURE) | IBKR Tiered read 2026-12-13; `test_m10a_backtest_v2` 14; Q-M10A-1, -2, -12, -13 |
| A8 pre-registration, unseal, stage gate | DONE (TESTED) | `M10B_STAGE_B_PREREG.md` (DRAFT); `test_m10a_prereg_gate` 11, `test_m10a_engines_dry_run` 3; Q-M10A-9, -10, -11 |
| A9 backfill v2 and runbook | DONE (TESTED, FIXTURE) | `backfill_v2.py`; `test_m10a_backfill_v2` 5; `RUNBOOK_RESEARCH_BACKFILL.md` (this folder); Q-M10A-14 |
| A10 research-data-quality-v2 | DONE (TESTED, FIXTURE) | `quality_v2.py`; `test_m10a_quality_v2` 2 |
| A11 "Research (local)" owner-view section and guards | DONE (TESTED) | `owner_section.py`, `research_owner_view.py`, owner view section 8; `test_m10a_owner_section` 3, `test_m10a_research_guards` 10 |
| A12 close-out | DONE (TESTED, VERIFIED) | CI parity runs 1 and 2: 7,602 tests, the known non-ok only, 155 skipped, collisions 0, 126/126 M10A ok (`evidence/A12_CI_PARITY.md`); scan: 2 false positives (`evidence/A12_PRECOMMIT_SCAN.md`); `POSTFLIGHT_HASHES.md`; commit `0bdcd9f` (`COMMIT_RECORD.md`); `PART_A_REPORT.md` |
| GATE G1 | PASSED (OWNER DECISION) | owner addendum 2026-12-13: Part A accepted; (2) subtype documents restricted to universe-v2 members on the decision date, run after universe-v2-build, new `--plan` estimate, runbook order, tests; (3) Q-M10A-3 verified on the sample, Q-M10A-5 and Q-M10A-11 stay open with recommendations and sample evidence in the mission report; (4) a scanned zip of the mission folder in `$env:USERPROFILE\Documents\marketlens\` before asking for `APPROVE M10A PUSH` |
| B0 re-entry | DONE (VERIFIED) | branch and `0bdcd9f` present; secret files exist (metadata only); protected metadata 15/15 identical to the Part A postflight (`_m10a_helpers\reentry_partB.json`); `git fetch origin`: `origin/main` still `12c2f79` (ahead 2, behind 1) |
| G1 addendum item 2 (subtype scope) | DONE (TESTED), uncommitted | `subtype-scope-v2` in `backfill_v2.py` (`subtype_scope`; decision session = `events_m10.decision_session`, as the engines attach; holdout filings counted, fetched after the unseal; refused when the universe of the build is missing for a development decision session); CLI prints the exact count (`"step": "scope"`, with `v1_targets`) before any request; `SOURCES_V2` and the plan order put universe-v2-build before sec-subtype-docs. `--plan`: **≈53,300** requests strict (range 43,600–63,000; static-reference ≈82,400; holdout ≈8,300 after the unseal) **vs ≈165,000** before G1; v2 steps 2–7 total ≈145,950 requests, ≈6 h 01 min (was 257,650, ≈9 h 54 min). Runbook steps 6/7 swapped and totals updated. Tests: `test_m10a_subtype_scope` (9, new), `test_m10a_backfill_v2` (CLI order case added) |
| Part A bug found in Part B: universe-v2 fact hash | FIXED (TESTED), uncommitted | `add_universe_v2_member` / `add_universe_v2_count` left `build_id` out of the fact hash, so a universe built again under a newer master build was dropped as a duplicate and reads by build came back incomplete (shown against the Part A writer: second build insert = False). The hash now covers the build id (no real store holds such rows). `reader_v2.universe_v2_counts` takes an optional build id. Test in `test_m10a_subtype_scope` |
| Part A bug found in Part B: one 5xx document stopped a step for ever | FIXED (TESTED), uncommitted | live: the `R1.htm` of one filing answered HTTP 504 on every attempt (2 runs, 12 requests) and every resume retried it first. `server-error-skip-v1`: `http.ServerErrorStop` (a `VendorStop`, only for persistent 5xx), per-call `attempts_5xx`; R1 gets one 5xx back-off then the primary document; a document still failing is counted (`failed_5xx`), gets no fact (retried by a later run), and 3 in a row stop the run; 403/429/network stops unchanged. Applied to covers (`sec_listing.py`) and subtype documents (`subtypes.py`). Tests: `test_m10a_server_errors` (8, new) |
| Tests run in Part B (hermetic, baseline venv) | TESTED | `discover -s tests/research_store`: **250 OK**; `test_m10a_research_guards` + `test_m09_research_store_guards`: 23 OK. Full CI parity NOT yet run on the Part B changes |
| B1 live sample | IN PROGRESS | store `_research_store\sample\research_sample_m10a.db` (a byte copy of the M09 sample, migrated with `--migrate`); M09 sample untouched (size 236,290,048 B, mtime 2026-12-09T18:02:02Z, before and after). Sample list `_m10a_helpers\partB\sample_m10a.txt` (the 32 SEC entries of M09). **SEC requests used: 452 of 1,000** (L2 submissions 147; L1 indexes 2016Q1–2026Q4 44; L3 covers 21 + 6 + 234 = 261), all 2xx except 14 × HTTP 504 on the one R1 page above; no 403, no 429. **Alpaca: 0 of 500.** Logs (counts only): `_m10a_helpers\partB\b1_*.log` |
| B1: strict master build on the sample | DONE (no request) | build `sm2-strict-20261213T185343Z`: 32 securities, 59 segments, links sec-tagged 27 + unresolved 5, 96 uncorroborated delistings. Listing per security: `_m10a_helpers\partB\b2_master_strict1.txt` |
| **Finding F-B1 (Q-M10A-3 evidence)** | RECORDED (Q-M10A-15, debt register, runbook HOLD) | on real filings the `security-master-v2` listing rules mistake **note/debt listings** (8-A12B + CERTNYS, 25-NSE, 15-12B of note series) for the common stock: false delistings (JPM several segments; PG gap 2022-08-26..2023-05-02; XOM closed 2026-07-12 by an 8-K 3.01; Sprint extra segments), wrong exchange from note listings (AAPL, MSFT, BKNG shown NYSE), XOM typed `uncertain` with an `unresolved` link, JCP linked to the symbol `*`, META split into two classes. The acquisitions close where expected under the +10-day rule (CELG 2019-11-30, ATVI 2023-10-23, TWTR 2022-11-07, XLNX 2022-02-24, CTXS 2022-10-10) |

## Part B progress after the resume (2026-12-14)

| Step | State | Evidence / notes |
|---|---|---|
| Re-entry | DONE (VERIFIED) | working tree as at the pause; `git fetch origin`: `origin/main` moved to `689c998` (6 bot commits: `data/archives/articles_2026-10.jsonl.gz`, `docs/index.html` only); ahead 2, behind 7 |
| F-B1 diagnosis and records | DONE | XOM: every R1 cover row has no class title (43/43); PG: no exchange before 2024-08 and a note symbol paired with the common title; META: par-value wording splits the class key; JCP `*`: the cover after delisting. Q-M10A-15 (options, recommendation), the post-G1 status table (Q-M10A-6 = OWNER DECISION) in `OWNER_QUESTIONS.md`; debt register; runbook HOLD on the cover step, the builds and later steps |
| B1 Alpaca | DONE | **112 of 500**: bars strict 23 + 7 (one HTTP 400 on the symbol `*`), static-reference 7 + 5 (one HTTP 400 on `JPM-PC`), actions 57 (18 months, 48,649 actions), minute 11 + 2 (SHLD probe). Logs `_m10a_helpers\partB\b1_alp_*.log` |
| Part A bug: cessation read from sealed bars | FIXED (TESTED), uncommitted | `security_master._cessation_knowable`: the 5 sessions must end by `sessions_until` (default 2025-11-30); `test_cessation_needs_visible_sessions` (fails on the Part A code). Builds `sm2-strict-20261214T154916Z`, `sm2-static-reference-20261214T154918Z` (strict 1.5 s, static 16.6 s) |
| F-B2, F-B3 | RECORDED | reused `S` (Sprint link returned SentinelOne's bars through the wrong open segment); validation not enforced and `covers-asof` failing for acquisitions; `bars_v2.py` docstring corrected |
| B2 | IN PROGRESS | universe-v2 2016-01-01..2025-11-30: strict 95 s, static 111 s; seal 122 refusals / 0 allowed; subtype documents 17 requests (scope 17 of 56 filings, v1 49), precision 14/17 by re-reading (17 more SEC requests, helper `b2_subtype_reread.py`); **SEC 486 of 1,000**; event-study-v2 sample 3.2 s (33 events, 2021-Q1); backtests running |

## Part B: exact next step

1. Finish the dry run: backtest-v2 long-only and `--long-short` on the sample event study (outputs in
   `_research_store\reports\`), then `research_stage_gate.py --event-study ES.json --backtests BT.json`; record timings.
2. B2.7: `--plan` (strict) and the measured rates; evidence file `evidence/B1_B2_SAMPLE.md`; Q-M10A-15 addendum for F-B2/F-B3.
3. Tests (research_store discover), local Part B commit (noreply check), `git merge origin/main`, CI parity on the
   merged tree, Pages check, actionlint, scan, independent review, records, zip, pre-push summary.

## B3 progress (2026-12-14)

| Step | State | Evidence / notes |
|---|---|---|
| Part B commit | DONE | `edb7edf` (22 files; scan 0 hits; noreply yes/yes) |
| Merge `origin/main` | DONE | `4884de6` (parents `edb7edf`, `689c998`), no conflict; `origin/main` still `689c998` at the last check |
| CI parity run 1 (tree `5533136`) | DONE (TESTED) | 7,620 ran; only the known capture-lock non-ok; 155 skipped; collisions exit 0 |
| actionlint, Pages guard, full-range scan, noreply, protected metadata | DONE | `evidence/B3_CHECKS_AND_REVIEW.md` §3 |
| Independent review | DONE | no blocking breach; F1–F6, F8–F11 fixed with tests (`test_m10a_review_fixes.py` 17, prereg 2, server errors 1); F7 and the `class_key` look-ahead joined Q-M10A-15; Q-M10A-16, -17 added |
| Tests after the fixes | DONE (TESTED) | research_store 271 OK; guard and Pages modules 45 OK; the 17 new tests fail or error on the pre-fix code |
| Sample dry run on the fixed engines | DONE | all exit 0; `evidence/B3_CHECKS_AND_REVIEW.md` §7 |

## B3: exact next step

1. DONE: staged (23 paths), scan 0 hits, candidate `9cb9ba5`, CI parity run 2: 7,640 ran, only the known
   capture-lock non-ok, collisions exit 0.
2. DONE: the B3 commit `e3b680e` (candidate + 5 records, 0 blob mismatches, noreply yes/yes) and the records commit
   (`COMMIT_RECORD.md`, this file, one reworded evidence line).
3. DONE: the zip `$env:USERPROFILE\Documents\marketlens\M10A_research_framework_2026_12_13.zip` (15 entries,
   73,988 B, SHA-256 `b8286ebd4916e8afdbcce39810573045b8bc22215907ac5cbad8eef81765dc1b`; the folder as at `dc7fd8c`).
4. DONE: the pre-push summary; the owner's exact `APPROVE M10A PUSH`; the push and PR #8 (not merged).

## After the push (2026-12-14)

- **Push.** `git push -u origin quanonic-m10a-research-framework`: a new remote branch at `dc7fd8c` (VERIFIED with
  `git ls-remote`). `origin/main` was still `689c998` immediately before and after the push. Only this branch was
  pushed; no force; nothing pushed to `main`.
- **PR.** #8, "Quanonic M10A: point-in-time security master, universe-v2, event-study and backtest engines, sealed
  holdout", base `main`. It is open and GitHub reports it mergeable; Claude does not merge it. The PR body was scanned
  first: no user name, local path or e-mail address.
- **CI on the PR.** The repository's `tests.yml` check `test` started on its own from the `pull_request` event; it
  was **pending** when this was written. Its result is NOT VERIFIED here. No workflow was dispatched, re-run or
  cancelled.
- **This update** is a local records commit after the push. It is not in PR #8 and is pushed only on the owner's
  instruction, or carried into M10B (as M09's post-merge rows were carried into M10A).

**The owner's checklist** (the PR body):
1. Merge PR #8 (owner).
2. Run the backfill v2 steps in daytime sessions (`RUNBOOK_RESEARCH_BACKFILL.md`), then the USB backup. Until
   Q-M10A-15 is decided, the hold stays: only the 8-K step, the listing forms with `--steps index,submissions`, and
   the corporate-actions step.
3. Send the data-quality report v2 to the architect.
4. The architect plans M10B; the pre-registration hash is recorded at its start (`record-prereg
   --confirm-m10b-start`). Q-M10A-5, Q-M10A-11 and Q-M10A-16 are decided before that.

## After the merge (2026-12-15)

PR #8 was merged by the owner (merge commit `a0b676e`). The owner's checklist above continues outside this mission;
the listing-evidence repair (Q-M10A-15) is Mission M10A2, recorded in
`docs/quanonic/missions/M10A2_listing_evidence_2026_12_15/`. The runbook hold stays until M10A2 is merged.
