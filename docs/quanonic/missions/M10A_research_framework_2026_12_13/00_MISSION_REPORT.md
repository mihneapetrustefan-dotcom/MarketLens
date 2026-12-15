# M10A — Research framework: mission report

Mission 10A (2026-12-13 to 2026-12-14). Branch `quanonic-m10a-research-framework`, one pull request into `main`;
**the PR is never merged by the agent**. Evidence tags: VERIFIED, TESTED, REPORTED, FIXTURE, NOT VERIFIED,
OWNER DECISION. Records in this folder; the live-sample evidence is `evidence/B1_B2_SAMPLE.md` (every number there is
**SAMPLE: NOT EVIDENCE**). Paths are written as `$env:USERPROFILE`.

## 1. Read this first

* **Implemented, not deployed.** Everything in M10A is local research tooling. Nothing is deployed: no workflow runs
  any of it, no workflow file changed, and the production pipeline reads no research data. It becomes "deployed"
  only in the sense of being merged; it still runs only when the owner runs it.
* **The live sample found that the security master's listing evidence is not ready for the full backfill**
  (findings F-B1 to F-B4, owner question **Q-M10A-15**). The runbook now has a **HOLD**: until Q-M10A-15 is
  resolved, run only the 8-K step, the listing forms with `--steps index,submissions` and `alpaca-actions-v2` (raw
  facts that a corrected rule version reuses). The cover step, the master builds, the v2 bars, universe-v2 and the
  subtype documents wait.
* Three Part A bugs were found on the live sample and fixed with tests (universe-v2 fact hash; one 5xx document
  stopping a step for ever; trading cessation read from sealed bars).
* **The independent review (B3.3) found no blocking breach** but several should-fix defects in Part A code: two
  seal gaps (non-canonical dates; unsealed actions and universe inputs), the holdout choosing its own trade
  direction, a hidden option binding the pre-registration hash to any file, and a backtest that ignored corporate
  actions and a missing exit bar. They are fixed with 17 + 3 new tests before the push (§6); one finding (F7) joins
  Q-M10A-15.
* No result of any engine is reported. The end-to-end dry run on the sample proves the pipeline runs, labels its
  outputs and respects the seal; it says nothing about any edge.

## 2. What was done (components and versions)

| Component | Version labels | State |
|---|---|---|
| Research store v2 (17 additive tables, migration) | `research-store-v2` | implemented, TESTED |
| Holdout seal and one-time unseal | `holdout-seal-m10-v1` (development 2016-01-01..2025-11-30, holdout 2025-12-01..2026-11-30, nothing after) | implemented, TESTED; demonstrated on the sample (122 refusals, 0 allowed) |
| Security master (point in time) | `security-master-v2`: `listing-forms-v1`, `listing-effective-v1`, `start-cluster-v1`, `delisting-corroborated-v1` (Part B fix), `exchange-move-v1`, `class-key-v1`, `link-confidence-v1`, `dei-cover-v1`, `security-type-rules-v1`; modes strict and static-reference | implemented, TESTED (FIXTURE); **fails on the live sample (Q-M10A-15)** |
| Bars, actions, returns v2 | `alpaca-bars-v2` (`bars-v2-asof`), `bar-validation-v1`, `alpaca-actions-v2` (`action-knowable-v2`), `return-convention-v1`, `delisting-return-v1` | implemented, TESTED; live sample run |
| Universe v2 | `universe-v2` (T uses data as of T−1 close; exchange, common stock, link confidence, prior close ≥ $5, ≥50 bars in 60 sessions, median dollar volume ≥ $5M) | implemented, TESTED; built on the sample (strict 95 s, static 111 s over 2,492 sessions) |
| Events, subtypes, clock | `event-types-m10-v1`, `decision-time-v1` (acceptance + 2 min), `subtype-rules-v1`, **`subtype-scope-v2`** (G1 addendum) | implemented, TESTED; subtype precision 14/17 on the sample |
| Event study | `event-study-v2`, `event-study-v2-spec-v1`, `entry-variants-v1`, `naive-abs-move-v1`, `event-net-cost-v1` | implemented, TESTED; sample dry run |
| Backtest | `backtest-v2`, `ibkr-tiered-v1`, `slippage-v1` (0.1%, 2× stress), `capital-rules-draft-v1`, `exit-rules-v1`, `random-entry-placebo-v1` (1,000 draws) | implemented, TESTED; sample dry run (long-only and long/short) |
| Pre-registration and stage gate | `prereg-m10b-v1` (`M10B_STAGE_B_PREREG.md`, DRAFT; hash `prereg-hash-v1` recorded at M10B start with `record-prereg --confirm-m10b-start`), `stage-gate-e11-v1` (E11, E12) | implemented, TESTED; sample dry run |
| Backfill v2 CLI, plan, runbook | `research-sizing-v2`; sources sec-listing-forms, security-master-build, alpaca-bars-v2, alpaca-actions-v2, universe-v2-build, sec-subtype-docs; **`server-error-skip-v1`** (Part B) | implemented, TESTED; live sample run |
| Data quality v2, owner view | `research-data-quality-v2`, `research-owner-section-v1` | implemented, TESTED (FIXTURE) |

Part A details: `PART_A_REPORT.md`, `CHANGE_MANIFEST.md`. Part B changes: §5 and `CHANGE_MANIFEST.md` (Part B).

## 3. Live-sample verifications (Part B; SAMPLE: NOT EVIDENCE)

Requests used (E14, cumulative): **SEC 486 of 1,000**, **Alpaca 112 of 500**; no 403, no 429; 14 × HTTP 504 on one
page (fixed), 2 × HTTP 400 on invalid symbols produced by F-B1.

| B2 item | Result |
|---|---|
| 1. Survivorship vs universe-v1 | v2 keeps later-delisted names v1 lacks (ATVI, TWTR, RAD strict; CTXS, XLNX static-reference). Strict has **no member before mid-2019** (first dei covers); static-reference 1 a year in 2016–2018. Strict misses XLNX and CTXS entirely (F-B4) and JPM/PG partly (F-B1); META counted twice (class-key split) |
| 2. Reused tickers `S`, `SHLD` | the vendor `asof` separates Sprint/SentinelOne and Sears/the later `SHLD` (minute bars); **but** Sprint's daily series got SentinelOne's bars through F-B1's false open segment and passed validation (F-B2) |
| 3. Actions v2, delisting returns | splits, spin-offs, name changes and 2020+ mergers found; the vendor has almost no mergers or symbol changes before 2020-04 (CELG, TWX, PCLN→BKNG, Sprint absent). Delisting returns: 3 computed (cash mergers), 8 missing with a named reason, none imputed |
| 4. Subtype rules | scope 17 of 56 filings (v1: 49); precision **14 of 17** (5.02 11/13, 1.01 3/4); errors and candidate `subtype-rules-v2` listed |
| 5. Seal | 122 refusals of holdout or post-2026-11-30 reads, **0 allowed** |
| 6. Dry run | event-study-v2 3.2 s (33 events, 2021-Q1); backtest long-only ≈10 min 30 s, long/short 12 min 35 s (the 1,000-draw placebo dominates); stage gate 0.86 s; every output labelled `SAMPLE: NOT EVIDENCE`, kept in `_research_store\reports\`; no claim about results. Re-run on the fixed engines in B3: all steps exit 0, same structure (long-only 5 of 12 hypotheses with fills, long/short 210 fills), placebo 1,000 draws, 10 min 29 s and 10 min 31 s |
| 7. `--plan` and measured rates | plan 145,952 requests, 6 h 01 min at the assumed rates; at the measured rates about 19 h of requests plus universe CPU (≈8 h per 10,000 securities, NOT VERIFIED); the steps allowed now ≈1 h 30 min |
| Q-M10A-3 (G1 item 3) | **verified on the sample**: Form 25 + 10 days consistent; CERT\* / 8-A12B / Form 25 class attribution and the R1 multi-class parser fail (Q-M10A-15) |

## 4. Implemented, experimental, deployed, not audited

* **Implemented and TESTED:** every component in §2, on synthetic fixtures; the three Part B fixes and the B3 review
  fixes, with tests that fail or error on the code before each fix.
* **Experimental / opt-in:** all of M10A is owner-run research tooling; static-reference mode is a named relaxation.
* **Deployed:** nothing (no workflow, no schedule, no publication).
* **Not audited / NOT VERIFIED:** the full backfill (not run; on HOLD); CPU time of universe-v2 and of the placebo on
  the full store; market-wide rates of F-B1 to F-B4 (one 32-entry sample); IBKR fee assumptions recorded in Part A.

## 5. Tests: what they prove and what remains unverified

| Run | Ran | Result |
|---|---:|---|
| CI parity 1, merged tree `5533136` (before the review fixes) | 7,620 | 1 non-ok: the known Windows capture-lock test; 155 skipped; collisions exit 0 |
| **CI parity 2, tree `f9e25eb` (with the review fixes; the tree of the B3 commit apart from its records)** | **7,640** | **1 non-ok: the known Windows capture-lock test; 155 skipped; collisions exit 0** |
| `discover -s tests/research_store` after the fixes | 271 | OK |
| guard and Pages modules (4) after the fixes | 45 | OK |
| the 17 new review-fix tests on the code before the fixes (scratch copy) | 17 | 3 failures, 14 errors (as expected) |

Older results (Part A: 7,602 tests) are historical. Details: `evidence/B3_CHECKS_AND_REVIEW.md`.

What the tests prove: the seal refuses holdout reads without the unseal, including non-canonical dates, actions and
universe inputs; the prereg hash (of the committed file only) is required for development and holdout runs, and a
holdout run trades the development direction; point-in-time selection by `knowable_at`; the listing rules on synthetic evidence; the
universe rules; event timing; cost, sizing and loss-limit arithmetic; corporate actions in the backtest; late and
missing exits; the placebo drawing members of the drawn session; labels carried to the gate; no research data
reaches the production pipeline or the published page (guards). What they do not prove: that the rules are right on
real filings (the sample says several are not: Q-M10A-15), any market result, or full-store performance.

## 6. Independent review (B3.3)

An independent agent reviewed `origin/main..HEAD` read-only against the full B3.3 checklist (details, verdicts and
tests: `evidence/B3_CHECKS_AND_REVIEW.md`; the findings in `docs/TECHNICAL_DEBT_REGISTER.md`).

* **PASS:** no guard weakened and no workflow changed; research data stays local; the production pipeline reads no
  research data; cost and capital parameters match §1.2; no secret, e-mail address, user path or licensed content.
* **Fixed with tests (CONFIRMED by the reviewer):** F1 non-canonical dates passed the seal; F2 the holdout chose its
  own direction; F3 `--prereg-file` bound the hash to any file and the trial count restarted per hash; F4 the
  backtest ignored splits, dividends and mergers (SPY price-only); F5 a missing exit bar held a position to the end;
  F6 actions and universe inputs unsealed; F8 the −100% sensitivity missing; F9 placebo draws of non-members;
  F10 a 5xx cover recorded for ever as "no cover"; F11 the liquidity window.
* **Recorded, not fixed:** F7 (cessation corroborated by an unfetched gap) and the `class_key` look-ahead join
  Q-M10A-15, whose fix comes before any master build (HOLD); v1 bar paths return post-window bars to the M09 tools
  (no M10 engine reads v1 bars); a copy of the full store cannot be told from a sample store; no margin model for
  long/short; the GitHub handle in three records (Q-M10A-17).
* **Corrections of earlier claims** (reports not edited): `PART_A_REPORT.md` A1 "seal enforced in the v1 and v2
  readers" was incomplete until F1/F6; its "every v2 price path calls guard_range" was checked by name only (now
  behaviour-tested); `evidence/B1_B2_SAMPLE.md` §5.4 tags the subtype precision TESTED, but it is REPORTED (a manual
  judgement).
* **Changed in the draft pre-registration** (no hash recorded yet): section 9 (hash rule, `--confirm-m10b-start`,
  development direction on the holdout) and section 11 (trials under every hash; Q-M10A-16, for the architect).

## 7. Owner questions (details and options: `OWNER_QUESTIONS.md`)

**Decided:** Q-M10A-6 (OWNER DECISION, G1 addendum: subtype documents only for universe-v2 members on the decision
date). **New:** Q-M10A-15 (Part B), Q-M10A-16 and Q-M10A-17 (B3 review). **Must be decided before the M10B
pre-registration:** Q-M10A-5, Q-M10A-11 (G1 addendum item 3), Q-M10A-16, and Q-M10A-15 before the full cover step.

* **Q-M10A-15 (listing evidence).** Recommendation: option (a), class-aware rules as new versions from the evidence
  already fetched (`dei-cover-v2`, symbol validity, `class-key-v2`, `security-master-v3` closing the common stock only
  with cessation of its own symbol or an 8-K 2.01/3.01; dei covers open or confirm segments; bars from before the
  first link, one series per link and segment; `bar-validation-v2` enforced by universe-v2), re-verified on this
  sample; decide on fetching Form 25 / 8-A12B documents after the full L1 + L2 counts.
* **Q-M10A-5 (universe mode before 2019).** Sample evidence: strict has 0 members before mid-2019 (the dei era),
  static-reference 1 a year in 2016–2018, universe-v1 19; strict also misses companies listed before the evidence
  window (F-B4). Option (d), the 8-A12B documents, was not measured; the sample shows large issuers' 8-A12B filings
  are mostly note registrations (F-B1) and long-listed companies registered their common stock before the window,
  so (d) would not reliably give pre-2019 tickers. **Recommendation:** (c) — strict as the primary family with its
  effective development period stated in the pre-registration (from 2019-07), static-reference as a labelled
  secondary family — decided after the Q-M10A-15 fix is re-measured on the sample (static-reference's pre-2019
  coverage depends on fetching bars and validating links from the listing start, part of that fix). Not (d).
* **Q-M10A-11 (direction of a direction hypothesis).** Sample evidence (structural only): with the data-chosen sign,
  7 of the 12 sample direction hypotheses had a short sign, and a long-only backtest of those trades nothing
  (`short-not-allowed`); with 33 events the signs themselves are noise. **Recommendation:** keep (a), the
  data-chosen sign with the two-sided test (already counted as a variant under E10), and state in the
  pre-registration which backtest variant counts for E11 when the sign is short: long/short (paper) for short-sign
  types, or a short sign fails E11 under long-only capital rules. This refines the Part A table entry ("fix d in
  advance where theory gives one"): the sample gives no basis for a per-type sign, and fixing a sign by intuition
  is a choice made without data that the two-sided test already pays for. Since B3 the holdout always trades the
  development d (review F2). Owner decision; the engine supports either.
* **Q-M10A-16 (trial count).** Recommendation: confirm the conservative count under every hash (E10).
* **Q-M10A-17 (GitHub handle in records).** Recommendation: keep; it is the repository's public handle.

## 8. Next steps (the pull request checklist, in this order)

1. The owner reviews and merges the PR.
2. The owner runs the backfill v2 steps the runbook allows now, in daytime sessions (8-K step; listing forms
   `--steps index,submissions`; `alpaca-actions-v2`), then the USB backup. The held steps wait for Q-M10A-15.
3. The data-quality report v2 goes to the architect.
4. M10B is planned by the architect (including Q-M10A-5, -11 and -15); the pre-registration hash is recorded at its
   start.

## 9. Boundaries kept

No protected file opened (metadata 15/15 identical before and after); no broker connection, order or paper session;
no workflow dispatched or changed; no secret, e-mail or user path in a committed file (full-range scan: 2 known
false positives); research data, the sample store and engine outputs stay local and uncommitted; the event study and
the backtest ran only on the sample store and development dates; the M09 sample store unchanged.
