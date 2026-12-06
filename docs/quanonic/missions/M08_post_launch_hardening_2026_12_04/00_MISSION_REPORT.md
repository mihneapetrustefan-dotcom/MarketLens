# M08 — Post-launch hardening: mission report

**Status: Part A COMPLETE; Part B COMPLETE up to the push.** Branch `quanonic-m08-hardening`, three local commits above
`origin/main`:

1. `aba1fa4`, Part A;
2. `60f1009`, the B7 merge of `origin/main`;
3. `f6b689b`, the Part B work.

The B9 review fixes are in the working tree, **not committed** (commit C needs the owner's instruction). Nothing is
**pushed, merged, dispatched or deployed**. The push waits for the owner to type exactly
`APPROVE M08 PUSH`. The pull request is never merged by the agent.

Evidence tags: VERIFIED (checked against the source of truth), TESTED (a test ran here), REPORTED (from the owner or an
earlier record), FIXTURE (synthetic data only), NOT VERIFIED, OWNER DECISION.

| Part | Status | Record |
|---|---|---|
| A — engineering hardening (A0–A10) | COMPLETE, committed locally (`aba1fa4`) | `PART_A_REPORT.md`, `CHANGE_MANIFEST.md`, `POSTFLIGHT_HASHES.md` (interim) |
| B — owner decisions P1–P21, real-data diagnostics, merge of `origin/main`, review, push and pull request | COMPLETE up to B10's push (commits `60f1009`, `f6b689b`; B9 fixes uncommitted) | this report, `CHANGE_MANIFEST.md` (Part B table), `CHECKPOINT.md`, `COMMIT_RECORD.md`, `evidence/` |

## 1. Read this first

1. **Nothing is live yet.** The fixes for the public page change it only when a workflow regenerates it after the
   merge. Until then the live `docs/index.html` still carries the exposed rows of the protected study (O-M08-1).
   The first post-merge step is the owner's *Rebuild Dashboard (All Phases)* run (P2), then the exposure audit on the
   live page (§9, item 1).
2. **The D20 study is treated as potentially seen since 2026-08-31** (P4,
   `docs/quanonic/methodology/D20_BLINDNESS_STATUS.md`). No confirmatory claim may rest on it; a confirmatory test
   needs a new sealed holdout (M10 in `RESEARCH_PROGRESS.md`). The protections stay in force.
3. **Signals are generated from a model whose verdict is FAILED** (informational, owner addendum §2.9; not a code
   change and not an owner question). Nothing in this mission is evidence of predictive or trading value. Every
   model is EXPERIMENTAL.
4. **Three new owner questions, none blocking:** O-M08-13 (Polygon coverage), O-M08-14 (`evaluate_signals.py` scores on
   the protected d20 label) and O-M08-15 (feature-revision churn). See §8.

## 2. Part B: what was done, by owner decision

| Decision | What Part B did | Evidence |
|---|---|---|
| P1 | The harness acceptance test failed `denylist-reader-v1` on one check. M08 built `denylist-reader-v2` (tightening only), and the owner accepted it (O-M08-12 (a), 2026-12-06). All diagnostics ran through it | `evidence/HARNESS_ACCEPTANCE.md`; TESTED (real copy, read-only) |
| P2, P3 | Live-page cleaning is the owner's post-merge step 1; history is not rewritten | PR checklist (§9) |
| **P4** | `D20_BLINDNESS_STATUS.md`: the study is *potentially seen since 2026-08-31*. It records the counts and locations of the exposure (no value was printed) and what follows: no confirmatory claim, a new sealed holdout, protections unchanged, no history rewrite. A register entry is appended | VERIFIED (counts from the A9.3 audit and git metadata); OWNER DECISION |
| P5 | Protection rule v2 kept as is for public aggregates | no change |
| P6, P8–P11 | `public-view-v1` (`src/dashboard.py`). The public payload is a projection of the owner payload: 14 owner-only sections and 9 owner-only fields are **absent** (not emptied) and listed in `meta.public_view.unpublished`. Details: <ul><li>persons are shown as roles (`owner`, `architect`, `agent`);</li><li>trading and capital views are intercepted;</li><li>the page shows a public notice and "not published" notes;</li><li>`docs/signals.html` keeps aggregates only and withholds protected-window evaluations.</li></ul>The moved content is in the local owner view (`scripts/build_owner_dashboard.py`, section 7, 15 sections) | TESTED (FIXTURE: 21 public-view tests; 321 dashboard-related tests; browser check of 18 views on five pages, 0 JavaScript errors). TESTED (real copy, B6/B8: 0 NEVER hits, no owner-only section or field on the public page) |
| P7 | `tests/_owner_view_criterion.py`: a structural read-only criterion. It allows only `DenylistReader`, no other opener, no apply mode, no SQL write and no import of a stage write path. The three §52 leakage guards became functions over a scripts folder. Only the owner view passes the criterion. Planted violations fail the guards | TESTED (FIXTURE; 174 tests); independent review §7 |
| P12 | `pipeline.yml`: the two `cat … >> "$GITHUB_STEP_SUMMARY"` lines deleted; nothing else in any workflow | VERIFIED (diff) |
| P13 | Re-measured, deferred: §4 | TESTED (real copy) |
| P14, P15 | Deferred to M09: §5 | — |
| P16 | Done by the owner (user setting) | REPORTED |
| P17 | Unique indexes after two green `pipeline.yml` runs: PR checklist item 4 | — |
| P18, P19 | `RESEARCH_PROGRESS.md` roadmap M09–M13. `POST_MERGE_WATCH.md` §5 covers the ledger-push failure mode after the checkout v7 credential change, and its recovery | — |
| **P20** | Polygon `SPY` 403: diagnosed and fixed in code. See §3 | VERIFIED (log, database), TESTED (FIXTURE) |
| **P21** | `stage-output-filter-v1` (`src/safety/stage_output.py`) wraps `main()` of 19 stage scripts and `evaluate_signals.py`. It filters protected lines from **printed output only** | TESTED (FIXTURE); independent review §7 |

Database diagnostics (all through `denylist-reader-v2` on a read-only copy of the published asset; SHA-256 unchanged
after every script; 0 denied operations; no stage was run; details in `evidence/DIAGNOSTICS_B2_B4_P20_B6_B8.md`):

| Item | Result | Tag |
|---|---|---|
| B2 signals | <ul><li>629 duplicates by design (idempotent regeneration);</li><li>the first new-code run created 0 = 628 duplicates + 1 abstention;</li><li>0 of the run day's signals excluded by rule v2.</li></ul> | VERIFIED |
| B3 feature revisions | Stages 6 and 7 flip the `source` of one `event.*` feature every run (189 of 189 rows), about 380 revision rows a run. The value never changes. Not fixed: O-M08-15 | VERIFIED |
| B4 stage 3 deletions | 0 (produced 133, retained 100, deleted 0) | VERIFIED |
| B6 owner view on the real copy | 0 NEVER hits, 0 withheld, 0 denied reads, all 15 moved sections shown | TESTED |
| B8 public page from the real copy | 0 NEVER hits (also with the audit script), no owner-only section or field | TESTED |

## 3. P20 — Polygon `SPY` minute data (`evidence/POLYGON_DIAGNOSIS.md`)

- **Root cause (VERIFIED in code and database).** The benchmark requested `SPY` minute bars around every anchor,
  including the display-only "now" anchor. The vendor's Basic plan does not serve the current day, so every full run
  got exactly one 403. The database holds exactly one `forbidden` fetch: the current-day window around the run's start.
  This last point (Basic plan, current day not served) is REPORTED from the vendor documentation; the plan itself was
  not checked.
- **Coverage (VERIFIED).** `SPY` minute bars cover 99 days, 2026-07-06 → 2026-12-05. No US trading day lacks them. The
  9 days with other instruments' bars but none for `SPY` are weekends or US Labor Day.
- **Fix (TESTED, FIXTURE).** Benchmark minute bars only around event anchors; daily bars cover every anchor. The
  misleading "of which skipped" message is corrected.
- **No API call, no key read, no vendor, plan or secret change.**
- Whether the 403 disappears is NOT VERIFIED until the first full run on the merged code (`POST_MERGE_WATCH.md`).
  O-M08-13 is expected to need no action.

## 4. P13 — page weight (deferred)

The public page built locally from the real copy with the new generator is **423,313 bytes** (gzip 85,758). It was
800,412 at `a7a5cc7`. Template 271,498; data 151,815. Largest data keys: `experiments` 74,085, `universe` 33,889,
`memory` 13,250. The 350 KB target is **not met**: the separate data files stay needed, deferred by P13 (they need a
workflow change). TESTED (real copy).

## 5. P14, P15 — deferred to M09 (owner decisions)

- **P14** (O-M08-3): a `constraints.txt` for the transitive dependencies, applied to every workflow install step.
  Nothing done in M08. Only `numpy==2.5.5` is pinned (Part A).
- **P15** (O-M08-5): per-stage counts as JSON. Nothing done in M08; the counts stay in the step logs.

## 6. Test evidence (this machine; data-free CI-parity copy unless stated)

| Run | Command | Result |
|---|---|---|
| Part B code, before the merge (2026-12-06) | the `tests.yml` command in the data-free copy (`unittest discover -s tests -t .`), then the registry-collision check | **7,214 tests, `OK (skipped=155)`**, 1,502 s; collision check exit 0 |
| Merged tree + Part B code (B7, 2026-12-06) | the same | **7,215 tests, `FAILED (failures=1, skipped=155)`**; collision check exit 0. The failure is `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused`, the timing-dependent Windows capture-lock test (A10 baseline). It passed in the previous run |
| B9 review fixes (working tree after commit B, 2026-12-06) | the affected modules (public view, Part B, owner view, the three §52 guards, dashboard exposure) | **247 tests, `OK`** |
| B9 review fixes, full suite (2026-12-06) | the `tests.yml` command in the data-free copy, then the registry-collision check | **7,233 tests, `FAILED (failures=1, skipped=155)`**, 1,407 s; collision check exit 0. +18 tests (the B9 fixes). The one failure is the same Windows capture-lock test |
| B9 mutation checks | each fix undone in the copy, its test run | 7 of 7 tests fail on their mutation |
| Real copy, read-only (B6, B8, diagnostics; owner view again after B9) | helpers outside the repository, through `denylist-reader-v2` | as in §2; after B9 the owner view is unchanged (0 withheld, 0 denied reads) |

The unrestricted suite was never run on this machine's protected files. Commit B (`f6b689b`) is the same code as the
B7 run. The last full run covers commit B plus the uncommitted B9 fixes. Nothing ran on GitHub in this mission.

## 7. Independent review (B9)

One fresh read-only reviewer read commit B (`60f1009..f6b689b`). It ran no tests and no scripts, and opened no
protected path. The addendum's four checks:

| Check | Result |
|---|---|
| P12 is the only workflow change | **PASS**: only `pipeline.yml`, the two `cat` lines |
| P7 does not weaken the guards for other scripts | **PASS**: the guards are line-for-line moves; the exemption needs the exact script name *and* the criterion |
| P21 changes output only | **PASS**: 18 scripts change only the `__main__` block; return values, exit codes, arguments and writes are untouched |
| No vendor, key or plan change | **PASS**: no connector, dependency, configuration or environment change; P20 only reduces requests |

Findings, verified in the code and fixed in the working tree after commit B (**not committed**). Details are in the
register's third 2026-12-06 entry and in `CHANGE_MANIFEST.md` B-20…B-26.

| # | Severity | Finding | Outcome |
|---|---|---|---|
| F1 | **MEDIUM** | `meta.daily_summary` (written by `daily.yml`'s `run_daily.py`) named the companies whose rating changed: per-company ratings, owner-only under P8 | **Fixed**: the sentences are removed, counts and sector kept; fail closed |
| F2 | LOW | The owner view's collectors skipped the reader's protected-table pre-check | **Fixed** (`_PreCheckedConnection`). On SQLite 3.49.1 the authorizer already refuses the case (VERIFIED, synthetic) |
| F3 | LOW | The P7 criterion was text-only and could be bypassed | **Fixed**: checks on the parsed source plus an import allowlist; 12 planted bypasses fail |
| F4 | LOW | Tracebacks and `SystemExit("text")` messages escaped the P21 filter | **Fixed**: filtered hook and message exit; exit codes unchanged |
| F5 | LOW (PLAUSIBLE) | A deferred write error was swallowed (exit 0 instead of 1) | **Fixed**: raised again |
| F6 | LOW | `docs/signals.html` counts did not apply protection rule v2 | **Fixed** |
| F7 | LOW | The unpublished review queue showed as 0 pending | **Fixed** |
| F8 | LOW | One collector's non-database error aborted the owner view; empty sections showed a bare heading | **Fixed** |
| F9 | INFO | Two empty-table rows spanned the wrong column count | **Fixed** |
| F10 | INFO | Remaining weak spots in the tests | Partly addressed (F1 alias and P21 exits now tested); rest recorded |
| F11 | INFO | Scripts in the workflows that P21 does not wrap, and the uploaded report artifacts | Recorded; NOT VERIFIED whether they carry protected identifiers. M09 candidate |
| F12 | INFO | `render_page` does not itself refuse an unprojected payload | Recorded; every writer of `docs/index.html` goes through the projection. Deferred to M09 |

Evidence:

- each fix's test fails when that fix is undone (7 mutation checks, data-free copy);
- the owner view rebuilt from the real copy is unchanged (0 withheld, 0 denied reads, copy SHA-256 unchanged);
- test runs: §6.

## 8. Owner questions (details: `OWNER_QUESTIONS.md`)

| # | Priority | Question | Recommendation |
|---|---|---|---|
| O-M08-12 | — | `denylist-reader-v2` as the harness | **DECIDED (a)**, 2026-12-06 |
| O-M08-13 | MEDIUM, not blocking | What if `SPY` minute bars stay missing after the P20 fix? | Decide after the first full run on the merged code; expected to need no action |
| O-M08-14 | MEDIUM, not blocking | `evaluate_signals.py` scores signals on the protected d20 label | (a), in M09: stop scoring protected horizons in a new evaluation version (no rewrite). Until then, do not dispatch `evaluate_signals.yml` |
| O-M08-15 | MEDIUM, not blocking | Stages 6 and 7 flip one feature's `source` every run | (a), in M09: one writer owns `source`; existing revision rows stay |

Earlier questions O-M08-1…11 are answered by P1–P21, except where §4 and §5 defer them.

## 9. Owner's post-merge checklist (the pull request body, in this order)

1. Run *Rebuild Dashboard (All Phases)*, then the exposure audit on the live page (P2).
2. Create the Gmail account and app password and set the five secrets, then run *alert-selftest*
   (`RUNBOOK_ALERTS_GMAIL.md`).
3. Watch the first `daily.yml` and `pipeline.yml` runs (`POST_MERGE_WATCH.md`).
4. Apply the unique indexes only after two green `pipeline.yml` runs on the merged code (P17,
   `RUNBOOK_UNIQUE_INDEXES.md`).

## 10. What remains unverified

| Item | Why | Where it gets verified |
|---|---|---|
| The live page is clean | it changes only when regenerated after the merge | checklist item 1 |
| The P20 fix removes the 403 | no API call in M08 | first full `pipeline.yml` run (`POST_MERGE_WATCH.md`) |
| The P21 filter on GitHub's logs; the P12 summary | only a real run shows them | the same run |
| The Node-24 pins, the A8 summary, the ledger push after checkout v7 | GitHub runners only | `POST_MERGE_WATCH.md` |
| Alert e-mails arrive | needs the owner's account and secrets | checklist item 2 |
| Rows only *linked* to the protected study on the old live page | they carry no marker | treated as visible (P4) |
| The cause of the 12,469 value changes on the first new-code run (B3) | not checked row by row | NOT VERIFIED; O-M08-15 context |
| A vendor notice of a timestamp change dated 2026-12-07 | not read in detail | NOT VERIFIED (`POLYGON_DIAGNOSIS.md`) |

## 11. Clean-up and state

- The database copy and the helpers are outside the repository (`_m08_realdata`, `_m08_helpers`, `_owner_view`,
  `_m08_ci_parity`). They are deleted at the end of the mission, after the owner's push decision.
- The untracked `docs/QUANT_MODELS_V4_*` (3 files) and `docs/recovery/` (2 files) were never opened or staged.
- No protected file was opened, and no stage, workflow, broker connection or API call was run.
