# M10A2 — Class-aware listing evidence, security-master-v3, bar validation: mission report

Mission M10A2 (2026-12-15 to 2026-12-16). Branch `quanonic-m10a2-listing-evidence`, one pull request into `main`;
**the PR is never merged by the agent**. Evidence tags: VERIFIED, TESTED, REPORTED, FIXTURE, NOT VERIFIED,
OWNER DECISION. Records in this folder: Part A `PART_A_REPORT.md`; the G1 decisions `OWNER_QUESTIONS.md` and
`MISSION_PROMPT_G1_ADDENDUM.md`; Part B evidence `evidence/B_*.md` and `evidence/independent_review.md`; changes and
every old → new version mapping `CHANGE_MANIFEST.md`; protected-path metadata `BASELINE_HASHES.md` /
`POSTFLIGHT_HASHES.md`. Paths are written as `$env:USERPROFILE`.

## 1. Summary in five lines

1. **Implemented, not deployed:** class-aware listing evidence (`dei-cover-v2`, `class-key-v3`), one segment per
   listed common class (`security-master-v3` with `rule-b-chronological-v1`), segment-scoped bars, `bar-validation-v2`
   and `universe-v3`; owner-run research tooling only, no workflow changed, the production pipeline reads no research data.
2. **All 10 regression cases pass on the live sample** (U+FFFD: fixtures only); the M10A logic on a byte copy of the
   same store reproduces every M10A defect, including 12,297 symbol-sessions with bars of more than one issuer (now 0).
3. **Defects found and fixed with tests:** G1-6 (a position whose bars ended stayed open uncounted), two live-run
   defects, and the independent review's F1–F3 defects (a later cover erased a knowable closure; one class split by
   wording; an acquirer taken out at its target's merger price, seen on the sample) plus F4/F5/F7–F9.
4. **Budget:** SEC 4,956 of 15,000 requests, Alpaca 1,019 of 3,000; no backfill of any kind ran (G1-10); every engine
   output of the sample is `SAMPLE: NOT EVIDENCE` and stays local.
5. **For the owner:** approve the push (`APPROVE M10A2 PUSH`) and decide one history question (§10, item 1);
   option (b) and fetching every 10-Q stay owner options.

## 2. What was built (version ids; old → new in `CHANGE_MANIFEST.md`)

| Area | Version ids | Modules |
|---|---|---|
| Per-class cover facts and target selection | `dei-cover-v2`, `cover-selection-v2` | `cover_v2.py`, `backfill_v3.py` |
| Symbol validity | `symbol-validity-v1` | `symbols.py` |
| Class key and kind | `class-key-v3` (Part A `class-key-v2`, replaced after the review, F2) | `class_key.py` |
| Segments and closures | `security-master-v3`, `rule-b-chronological-v1` (review F1); builds record their rules, older builds refused | `security_master_v3.py` |
| Coverage | `cessation-coverage-v1` | `coverage.py` |
| Store, readers, seals | `research-store-v3`, `evidence-seal-v1` (development-only reads, review F4), `seal-date-ny-max-v1` (inverted ranges refused, F5) | `schema_v3.py`, `reader_v3.py`, `writer.py`, `holdout.py`, `table_owners.py` |
| Bars | `bars-window-v2` (scope `bars-v3-segment`; the return default is that scope only, F7) | `bars_v3.py`, `returns_v2.py` |
| Bar validation, universe | `bar-validation-v2`, `universe-v3` (strict from 2019-07-01; the secondary family's earlier months labelled survivorship-biased, G1 item 3) | `bars_v3.py`, `universe_v3.py` |
| Engines | `action-subject-v1` (F3), `exit-rules-v3` with `backtest-bars-ended-v1` (G1-6, F8), `short-sign-paper-v1` | `event_study_v2.py`, `backtest_v2.py`, `engine_runner.py` |
| Gate | `stage-gate-e11-v2` (refuses static-reference inputs, superseded exits and outputs without `action-subject-v1`; checks its inputs itself, F9) | `stage_gate.py` |
| Subtype targets, reports | `subtype-scope-v3`, `research-evidence-v3`, `option-b-counts-v1` | `backfill_v3.py`, `evidence_v3.py`, `option_b_counts.py` |

Superseded and refused (outputs kept): `dei-cover-v1`, `class-key-v1`/`-v2`, `security-master-v2`, `bars-v2-asof`
(daily; minute pairs allowed), `bar-validation-v1`, `universe-v2`, `subtype-scope-v2`, `stage-gate-e11-v1`,
`exit-rules-v1`/`-v2`. Design: `docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md`; runbook:
`RUNBOOK_RESEARCH_BACKFILL_V3.md`. The pre-registration stays a DRAFT with no hash.

## 3. Regression-set results (`evidence/B_REGRESSION_CASES.md`)

| # | Case | Verdict |
|---|---|---|
| 1 | JPM: one NYSE common segment; preferred/depositary and notes are evidence only | PASS (VERIFIED) |
| 2 | XOM: NYSE | PASS (VERIFIED) |
| 3 | AAPL: Nasdaq | PASS (VERIFIED) |
| 4 | MSFT: Nasdaq | PASS (VERIFIED) |
| 5 | META: one Class A segment through the FB → META rename; Class B never a member | PASS (VERIFIED) |
| 6 | Sprint `S` / SentinelOne `S`: separate links, neither carries the other's bars | PASS (VERIFIED) |
| 7 | Alphabet GOOGL / GOOG: two segments, Nasdaq | PASS (VERIFIED) |
| 8 | Berkshire BRK.A / BRK.B: NYSE; dotted symbols pass validity | PASS (VERIFIED) |
| 9 | Delisted names: closures by rule (a)/(b) against Form 25 + 10 days | PASS (VERIFIED): 8 closures, all rule (b); 6 dated exactly; RAD +88 and JCP +247 days, explained (coverage gaps) |
| 10 | Junk symbols | PASS for `*` (VERIFIED); U+FFFD FIXTURE only (absent from the sample) |

Re-verified after the review fixes: the same verdicts and evidence; JCP's key is now `common`.

## 4. Before/after sample tables (`evidence/B_BEFORE_AFTER.md`, counts)

| Measure (development period) | M10A logic | M10A2 logic |
|---|---:|---:|
| first non-empty strict month | 2019-10 | 2019-07 |
| strict member-days | 23,682 | 38,522 |
| securities / segments (strict) | 45 | 31 |
| issuers with 1 / 2 / 3+ securities (strict) | 26 / 5 / 1 | 27 / 2 / 0 |
| junk-symbol links (static-reference) | 2 | 0 |
| symbol-sessions with bars of more than one issuer | 12,297 | 0 |
| bars after a security's end | 7,264 | 0 |

Closure mix (G1-6): 8 closures by rule (b), 0 by rule (a), 2 `closure_unconfirmed_sealed`; 10 segments of 9 issuers
carry a `coverage_gap` note, none closed by it (`evidence/B_G1_6_G1_9.md`).

## 5. Tests: suites and CI parity (run here)

| Run | Result | Tag |
|---|---|---|
| Research + safety suites, final working tree (`MARKETLENS_TEST_HERMETIC=1 PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/research_store tests/safety/test_table_owners.py tests/safety/test_m09_research_store_guards.py tests/safety/test_m10a_research_guards.py`) | 406 passed, 708 subtests passed (238 s) | TESTED |
| `tests/research_store/test_m10a2_review_fixes.py` | 17 passed, 18 subtests | TESTED |
| **CI parity, final head `758435c`** (data-free copy of `origin/main` `0c1ef12` merged with the branch; fresh venv from `requirements.txt` + `constraints.txt`; the `tests.yml` command + registry collisions) | **7,745 ran in 1,445 s; 1 non-ok, the accepted `test_second_supervisor_is_refused`; 155 skipped; registry collisions exit 0** (merged tree `ed25d48`) | TESTED |

The only accepted non-ok is the Windows capture-lock test
`tests.capture.test_supervisor_25_9g…test_second_supervisor_is_refused`. Earlier parity runs are historical: A0
7,640 ran; Part A 7,707; Part B sync `02597cf` 7,727 (each: that one non-ok, 155 skipped, collisions exit 0). The
unrestricted suite was never run in this checkout (protected files present).

## 6. Independent review (`evidence/independent_review.md`)

A separate read-only agent reviewed `origin/main..02597cf`. **G1-7 CONFIRMED** with code paths and a test: no daily
`bars-v2-asof` series reaches an engine path; only the minute pairs use v2 scope. Findings: **F1** rule (b) decided
after the last cover overall (fixed: `rule-b-chronological-v1`); **F2** class keys split by wording (fixed:
`class-key-v3`, also Q-M10A2-6); **F3** actions matched by other symbol (fixed: `action-subject-v1`; VERIFIED on the
sample: a WMT long exited at an acquisition price); **F4** inherited unsealed reads (fixed); **F5** inverted seal
ranges (fixed); **F6** descriptive fields of strict open rows are final-state (recorded); **F7** widened scope
default (fixed); **F8** shorts and end-of-run bars-ended positions (fixed: `exit-rules-v3`); **F9** gate bypass
(fixed); **F10** variant keys without universe/bar versions (decision recorded); and one PLAUSIBLE, unproven
bar-validation limitation (recorded). Also checked correct: seal encodings, point-in-time closures, the symbol-reuse
barrier, refusal of superseded steps, §4.3 files unchanged, the safety perimeter, no secrets.

## 7. Verified vs. unverified

* **VERIFIED on the live sample (34 CIKs):** the regression cases, the before/after counts, the closure mix, the G1-6
  probe, the F3 effect, development-only reads (2,003 filings read, was 2,014).
* **TESTED on synthetic fixtures:** every rule and refusal above, including the review fixes.
* **NOT VERIFIED:** anything at full-market scale. Sample-level evidence does not prove full-market behaviour: the
  rates of coverage gaps, rule (a) closures (0 on the sample), false closures from `rule-b-chronological-v1` (0 on
  the sample; an 8-K 2.01/3.01 with no periodic filing in 120 days), bar-validation failure rates, CPU time of the
  full build, and real-market value of any hypothesis (no engine result is evidence).

## 8. Option (b) counts and estimate (WP8; the decision is the owner's)

Market-wide originals 2016–2025 from the SEC quarterly indexes (40 requests, nothing stored): Form 25 1,123,
25-NSE 17,716, 8-A12B 11,833: **30,672 originals**. ESTIMATE to fetch them: 30,672 requests (one per filing; about
1.1 h at 8/s, one session) or 61,344 (index page first; about 2.1 h). Option (b) is NOT implemented; the owner decides
it after the full L1+L2 counts (Q-M10A2-5). Owner option from G1-9: fetching every 10-Q cover from 2019-06-15 costs
about 113,400–123,700 SEC requests (one session at 8/s, three at the measured 2.38/s); not done.

## 9. Backfill instructions after the merge (G1-10; runnable only after the merge)

No backfill of any kind ran in this mission. The owner's order:

1. Finish the steps already allowed on `main`, on the main store, one at a time: SEC 8-K `--source sec --from
   2016-01-01`; listing forms `--source sec-listing-forms --steps index,submissions`; `alpaca-actions-v2`.
2. Then the v3 steps in the order of `RUNBOOK_RESEARCH_BACKFILL_V3.md` §2: `sec-cover-v2`,
   `security-master-v3-build`, `alpaca-bars-v3`, `bar-validation-v2`, `universe-v3-build`, `sec-subtype-docs`, then
   the reports (`--report v3`, `--report option-b`) and the owner view.
3. **The SEC rate limit is shared:** never run two SEC-calling processes at the same time (two backfill steps, or a
   backfill step and any other SEC tool); never two processes writing the same store.
4. The runbook's §3 lists the steps the code now refuses (superseded); the M09 `alpaca-bars` step is never run.

## 10. Open questions and carried items

1. **OWNER DECISION before the push — sample figures in local history.** Commit `5c369f5` (local, not pushed) put
   four sample-probe return percentages into `CHECKPOINT.md` (the G1-6 row); §8.4 allows counts and tickers only.
   They are removed from the final tree (commit `2ac7509`) but remain in that commit's history, and a push would
   publish them with the branch. Options: (a) push as is (four `SAMPLE: NOT EVIDENCE` probe sensitivities, no price,
   no secret, stay in the PR history); (b) the owner instructs a history rewrite, for example a new branch from
   `origin/main` holding the same final tree, so the figures are never published (rebase, reset and branch switches
   need the owner's explicit instruction under §2.7 and CLAUDE.md). Recommendation: (b), because it keeps §8.4
   intact at no cost to the content; (a) is acceptable if the owner judges the figures harmless.
2. Decided at G1 (2026-12-16): Q-M10A2-1 (a), Q-M10A2-2 (exclusion now; option (c) planned for M10B, not
   implemented), Q-M10A2-3 (accepted, label enforced), Q-M10A2-4 and -5 (confirmed). Q-M10A2-6 is resolved by the
   review fix (`class-key-v3`); no decision needed.
3. Owner options: option (b) (§8); fetching every 10-Q (§8).
4. Carried: **O-M10A2-1** (a production instrument with a split-related price-base break, from the 2026-12-13
   pipeline run) is **untouched**, as the prompt requires. The debt register lists the recorded limitations (F6, F10,
   the PLAUSIBLE bar-validation item, SentinelOne's split-like move, late-dated closures by coverage gaps, META's
   rename dated on the first fetched cover).
5. The scanner's two known hits in `MISSION_PROMPT.md` line 50 (the verbatim §2.1 list names the protected predictor
   and experiment id; a name, no value; the merged M10A prompt on `main` has the same two).
