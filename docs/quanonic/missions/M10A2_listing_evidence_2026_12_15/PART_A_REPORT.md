# M10A2 — Part A report (Gate G1)

**Status:** Part A complete; **stopped at Gate G1**. Nothing pushed, nothing deployed, no workflow touched, no vendor
request (SEC 0, Alpaca 0). Branch `quanonic-m10a2-listing-evidence`, local commits only (`COMMIT_RECORD.md`).
Everything below is **implemented** and **TESTED offline on synthetic fixtures** (FIXTURE); none of it is
**VERIFIED** on live data until Part B. Evidence tags: VERIFIED / TESTED / REPORTED / FIXTURE / NOT VERIFIED /
OWNER DECISION.

## 1. What was built (version ids)

| WP | What | Version ids | Modules |
|---|---|---|---|
| WP1 | Per-class cover facts aligned by XBRL context (instance, then inline primary document; DTD/entity refused); cover states; exchange display names; target selection with the first cover of every CIK; submissions for cover CIKs L2 did not fetch | `dei-cover-v2`, `cover-selection-v2` | `cover_v2.py`, `backfill_v3.py` |
| WP2 | Symbol validity with named reasons; canonical `BASE.SUFFIX` | `symbol-validity-v1` | `symbols.py` |
| WP3 | Class key and kind from one fact's own title (point in time); par/nominal wording removed | `class-key-v2` | `class_key.py` |
| WP4 | One segment per listed common class; renames and exchange changes are runs; closures only by (a) absent from a complete cover inside coverage or (b) 8-K 2.01/3.01 with no later cover in 120 covered days; Form 25 + 10 days dates, never causes; `closure_unconfirmed_sealed`; strict versions / static final rows | `security-master-v3` | `security_master_v3.py` |
| WP5 | Coverage map per CIK (cover tagging from 2019-06-15, L1 quarters done, every 10-K/10-Q in the window fetched and informative); gaps recorded `coverage_gap:<reason>`, never close | `cessation-coverage-v1` | `coverage.py` |
| Store | Seven additive append-only tables; reader with the evidence seal; seal date parsing hardened (all encodings) | `research-store-v3`, `evidence-seal-v1`, `seal-date-ny-max-v1` | `schema_v3.py`, `reader_v3.py`, `writer.py`, `holdout.py`, `table_owners.py` |
| WP6 | One series per (segment, symbol run), 90-day lead, rename overlap, `asof` = a cover date showing the symbol; bars outside the window never stored | `bars-window-v2` (scope `bars-v3-segment`) | `bars_v3.py` |
| WP7 | 8 failing checks with the first failing session (sticky, point in time), enforced by the universe; families labelled primary/secondary; strict from 2019-07-01 | `bar-validation-v2`, `universe-v3` | `bars_v3.py`, `universe_v3.py` |
| WP8 | Option (b) counts and request/session estimate; read-only; option (b) not implemented | `option-b-counts-v1` | `option_b_counts.py`, `research_data_quality.py --report option-b` |
| WP9 | Evidence tables (members per month by family, first non-empty strict month, segments per issuer, closures, gaps, sealed closures, validation failures by reason) | `research-evidence-v3` | `evidence_v3.py`, `--report v3` |
| WP10 | Pre-registration DRAFT updated (no hash); Stage B gate (300-event volatility minimum, short-sign paper variant flagged not tradeable, conservative trial count); engines read v3 only; v3 runbook; subtype targets of universe-v3 members | `stage-gate-e11-v2`, `short-sign-paper-v1`, `subtype-scope-v3` | `stage_gate.py`, `engine_runner.py`, `backfill_v3.py`, prereg draft, `RUNBOOK_RESEARCH_BACKFILL_V3.md` |

Every old → new mapping, with the treatment of old outputs (kept, labelled, refused by the new engines; superseded CLI
steps refused before any request), is in `CHANGE_MANIFEST.md`. Design: `docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md`.

## 2. Tests and CI parity (run here)

| Run | Command / scope | Result | Tag |
|---|---|---|---|
| A0 baseline (head `b614ff1`, data-free copy) | `tests.yml` command + registry collisions | 7,640 ran, 1 accepted non-ok (`test_second_supervisor_is_refused`), 155 skipped; collisions exit 0 (`evidence/A0_BASELINE.md`) | TESTED |
| Research suites (working tree, hermetic) | `MARKETLENS_TEST_HERMETIC=1 PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/research_store/ tests/safety/test_table_owners.py tests/safety/test_m09_research_store_guards.py tests/safety/test_m10a_research_guards.py` | 367 passed, 690 subtests passed (200 s) | TESTED |
| Listing-evidence module after the last unit test | `… tests/research_store/test_m10a2_listing_evidence.py` | 39 passed | TESTED |
| Synthetic end-to-end run (§7 item 2) | `… tests/research_store/test_m10a2_synthetic_e2e.py` | 11 passed (9.8 s) | TESTED, FIXTURE |
| **Full suite on the branch = CI parity on the merged tree** (`origin/main` `7b5bef5` + `543a3e6`, merged tree `62c0740`, data-free copy, fresh venv from `requirements.txt` + `constraints.txt`; one run, because the unrestricted suite may not run in this checkout) | `tests.yml` command (`python -m unittest discover`) + registry collisions | **7,707 ran in 1,968 s; 1 non-ok, the accepted `test_second_supervisor_is_refused`; 155 skipped; collisions exit 0** (`evidence/A_CI_PARITY.md`) | TESTED |

New test modules: `test_m10a2_listing_evidence.py` (39), `test_m10a2_bars_universe.py` (10), `test_m10a2_backfill_v3.py`
(6), `test_m10a2_synthetic_e2e.py` (11); the M10A engine and backfill tests now run on v3 fixtures and assert that the
superseded v2 steps are refused.

## 3. Synthetic end-to-end run: before/after (§7 item 2)

`tests/research_store/m10a2_synthetic_world.py` builds two stores with the same raw facts: twelve invented issuers, one
for each §8.3 pattern (multi-class cover, interleaved notes and preferred, junk symbols, par wording, rename, symbol
reuse, coverage gap, sealed closure, delisted closures (a) and (b)). It runs the M10A logic on one store and the M10A2
logic on the other. Full tables: `evidence/A_SYNTHETIC_BEFORE_AFTER.md`. Summary (FIXTURE):

| Measure | M10A logic | M10A2 logic |
|---|---:|---:|
| Strict members on 2019-12-18 / 2020-06-17 / 2022-12-14 / 2025-10-15 | 2 / 2 / 4 / 5 | 13 / 11 / 12 / 11 |
| Segments (14 listed common classes) | 13, several false (JPM cut in two, META split by par wording, GOOGL/GOOG none, BRK one `uncertain`) | 14 |
| Exchange of the AAPL-like and MSFT-like issuers | NYSE (from a notes CERTNYS) | NASDAQ |
| XOM-like: R1 rows without a class title | 18 of 18 → `uncertain`, never a member | member, NYSE |
| Closures | — | Sprint-like rule (b) at Form 25 + 10; JCP-like rule (a) at Form 25 + 10; sealed case `closure_unconfirmed_sealed` (excluded by its bars); coverage gap stays open |

The run found four defects in the first M10A2 version; all are fixed and tested. No v3 output existed in any store, so
the ids are unchanged except `cover-selection-v2`:
1. a post-delisting cover line with `*` / `*` kept the class listed; a cover now lists a class only with a valid symbol
   or a known exchange;
2. `cover-selection-v1` gave no cover to a CIK whose listing forms all came after its covers and that filed no 10-K
   after 2019-06-15; `cover-selection-v2` adds the first 10-K/10-Q from 2019-06-15 of every CIK;
3. issuers without an L2 (submissions) row got no cover; `sec-cover-v2` now fetches their submissions first with the L2
   function;
4. a series asked the vendor as of a day its symbol no longer mapped (a rename, an unclosed delisting), which would have
   dropped the whole history; `asof` is now a cover date that showed the symbol.

The synthetic M10A baseline reproduces F-B1 but not F-B2 (Sprint/SentinelOne bars) or the junk links, which came from
details of real covers; the v3 guards against both are tested directly (symbol-reuse and symbol-validity tests).

## 4. Backfill compatibility (§4.3)

**Raw-fact tables read by M10A2 code** (never written by it except as noted): `rs_sec_filing_index` and
`rs_listing_events` (L1 index + L2 submissions), `rs_filings_8k` and `rs_filing_items` (the 8-K step),
`rs_corporate_actions_v2` (`alpaca-actions-v2`), and the `sec-listing-index` checkpoints (quarters done, for coverage).

**Confirmed unchanged** against `origin/main` (`git diff origin/main...HEAD`, VERIFIED): `schema.py`, `schema_v2.py`,
`sec_listing.py`, `sec_edgar.py`, `sec_items.py`, `actions_v2.py`, `alpaca.py`, `sec_current.py`: no change. In
`writer.py` the raw-fact writers (`add_filing_index_row`, `add_listing_event`, `add_filing_8k`, `add_filing_items`,
`add_corporate_action_v2`) are unchanged; the writer gains `migrate_v3` (new tables only; it runs on open, so a store
opened by the merged code gets the seven empty v3 tables, nothing else) and the v3 writers. In the CLI, the allowed
steps keep their code paths and arguments: `--source sec`, `--source sec-listing-forms --steps index,submissions`
(the default `--steps` is now `index,submissions`; `cover` is refused as superseded) and `alpaca-actions-v2`.

**One new writer of existing raw-fact rows:** `sec-cover-v2` calls the L2 function `sec_listing.ingest_submissions`
(since 1996-01-01, the same rows, table, meaning and checkpoint scope as the L2 step) for target CIKs that L2 did not
fetch. It adds rows of the existing kind for more CIKs; it never rewrites a row. Raw facts fetched on `main` while
M10A2 is in progress stay valid and are reused as they are.

## 5. Owner decisions applied (§3)

| Decision | Applied |
|---|---|
| Q-M10A-15 | §6 implemented; WP8 counting tool built; option (b) not implemented |
| Q-M10A-5 (provisional) | strict = primary from 2019-07; static-reference = labelled secondary; not option (d); pre-registration draft |
| Q-M10A-11 | direction from the development sign, two-sided; short-sign types on the long/short paper variant, flagged not tradeable with real money (`short-sign-paper-v1`) |
| Q-M10A-16 | conservative trial count across every pre-registration hash (`trial_basis`, gate criterion) |
| Q-M10A-9 | 300-event minimum for volatility hypotheses |
| Q-M10A-1, 2, 4, 8, 10, 12, 13, 14, 17 | applied as recorded (no fee change, so `ibkr-tiered-v1` unchanged; the M09 runbook pointer line; prereg draft §12) |
| **Q-M10A-7** | **conflict with the class-aware rules: the class-aware rule is implemented; raised below (Q-M10A2-1)** |

The pre-registration draft records Q-M10A-5 (provisional), -9, -11, -16 as "owner-approved 2026-12-15"; **its hash was
not computed or recorded**.

## 6. Open questions for G1 (`OWNER_QUESTIONS.md`, each with a recommendation)

| # | Question | Recommendation |
|---|---|---|
| **Q-M10A2-1** | Q-M10A-7 ("one security per class title sharing the issuer's listing interval") against the class-aware rule (each listed common class its own segment and interval) | keep the class-aware rule (implemented) |
| Q-M10A2-2 | Events of issuers with several member classes (GOOGL/GOOG, BRK.A/BRK.B) | until decided: excluded as `multi-class-ambiguous` (implemented); for M10B: one event on the most liquid member class on T−1 |
| Q-M10A2-3 | Issuers delisted before mid-2019 have no tagged cover, so no segment in either family | accept for M10B (primary starts 2019-07); label the secondary family's 2016–2019 months; revisit with the WP8 counts |
| Q-M10A2-4 | `closure_unconfirmed_sealed` stays listed (flagged), never closed from sealed evidence | confirm the conservative rule |
| Q-M10A2-5 | A Form 25 alone never closes; rule (a) at the next complete cover closes, dated by it | confirm; decide option (b) after the full L1 + L2 counts |

Recorded limitations (debt register): rule (b) is often a coverage gap because `cover-selection-v2` does not fetch every
10-Q (fail closed; fetching every 10-Q from 2019-06-15 would add roughly 100,000 requests, NOT VERIFIED, an owner
option); a split-like move with no split action fails validation (counted); vendor-anomaly checks fail a series from
its first bar; the owner-view section keeps its id with changed inputs.

## 7. Part B plan (after `APPROVE M10A2 PART B`)

**Store:** a new sample store `$env:USERPROFILE\Documents\marketlens\_research_store\sample\m10a2_sample.db` through the
CLI (`--store`, `--sample-store`). The store tooling has no read-only copy of the M10A sample's raw facts, so per §8.1
everything is fetched within budget; the M09 and M10A sample stores are not opened.
**Sample:** the 32 M10A entries (31 CIKs; `S` twice) + `GOOGL:1652044` + `BRK.B:1067983`: 33 CIKs.

| Batch | Step (exact CLI, `--store <m10a2_sample.db>`, `--sample <list>`) | SEC (estimate) | Alpaca (estimate) |
|---|---|---:|---:|
| B1.1 | `--source sec-listing-forms --steps index,submissions --from 2016-01-01 --to 2025-11-30` | 40 indexes + ≈60–150 submissions | — |
| B1.2 | `--source sec --from 2016-01-01 --to 2025-11-30` (8-K items; `--max-requests` set to the §8.2 budget left) | 40 indexes + ≈4,000 headers (M09: ≈100 per quarter for 32 CIKs) | — |
| B1.3 | `--source alpaca-actions-v2 --from 2016-01-01 --to 2025-11-30` | — | ≈120–480 |
| B1.4 | `--source sec-cover-v2` | ≈280 (≈250 targets + inline fallbacks) | — |
| B2.1 | `security-master-v3-build` (strict, then `--mode static-reference`), `alpaca-bars-v3` (both families), `bar-validation-v2`, `universe-v3-build` (2019-07-01..2025-11-30 strict; 2016-01-01.. static) | — | ≈100 (one series per segment run + SPY, per family) |
| B2.2 | `sec-subtype-docs` (`subtype-scope-v3`; exact count printed first) | ≈600–1,000 | — |
| B2.3 | Before tables: the M10A logic on a byte copy of the store (`m10a2_sample_before.db`, so the v3 store holds no superseded output) through a mission helper calling the superseded library functions (`dei-cover-v1` R1 pages, `security-master-v2`, `bars-v2-asof`, `universe-v2`), as the synthetic run does; the CLI keeps refusing those steps | ≈300 (R1 pages + fallbacks) | ≈45 |
| B2.4 | `research_data_quality.py --report v3` (both families) and `--report option-b` (sample counts + extrapolated full-market estimate, labelled ESTIMATE) | 0 | 0 |
| **Total** | | **≈5,500–6,000 of 15,000** | **≈300–650 of 3,000** |

All request numbers in this table are estimates (NOT VERIFIED) from the M09/M10A sample measurements; each step prints its exact target count before its first request.

Each batch is resumable, checkpointed, and the cumulative usage is read from the store before the next one. Caps in
code: the v3 steps stop at the §8.2 totals minus everything any step already used on the store; the v2 steps
(listing forms, `alpaca-actions-v2`) also keep M10A's cumulative E14 caps on a sample store (SEC 1,000, Alpaca 500),
which the estimates fit; the M09 `sec` step has a per-run cap only, so it gets `--max-requests` = the §8.2 budget left.
If a cap stops a step, the run stops cleanly, the checkpoint records it and the gap is documented (no cap is raised). Then: before/after tables for §8.4
(members per month by family, first non-empty strict month, segments per issuer, exchange per regression issuer, junk
links, cross-issuer bars, validation failures by reason); a pass/fail per §8.3 case in `evidence/`, verified from the
evidence, never hard-coded; delisted names with their Form 25 + 10 date differences. Then §8.5: `git fetch` (merge
`origin/main` and redo CI parity if it moved), an independent read-only review agent, the full-range scan, the
pre-push summary and `00_MISSION_REPORT.md`, and a stop for `APPROVE M10A2 PUSH`.

## 8. Records

Commits: `COMMIT_RECORD.md`. Checkpoint: `CHECKPOINT.md`. Changes: `CHANGE_MANIFEST.md`. Questions:
`OWNER_QUESTIONS.md`. Runbook: `RUNBOOK_RESEARCH_BACKFILL_V3.md` (the held steps run only after M10A2 is merged).
Debt register: the 2026-12-15 M10A2 Part A entry.

**Part A complete. Send PART_A_REPORT.md and the mission folder zip to the architect.**
