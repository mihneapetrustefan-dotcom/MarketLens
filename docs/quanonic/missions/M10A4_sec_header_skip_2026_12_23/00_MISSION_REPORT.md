# M10A4 mission report: a stuck SEC filing header no longer stops the 8-K backfill (`sec-header-skip-v1`)

**Date:** 2026-12-23. **Branch:** `quanonic-m10a4-sec-header-skip` (local commits; push only after `APPROVE M10A4 PUSH`).
**Status:** **implemented** and tested offline. **Not deployed:** not pushed, nothing scheduled, the research store is local
only. **Not exercised live:** SEC answered no 5xx during the live check. Audited by one independent read-only review.

## 1. Summary

1. A filing header that keeps answering 5xx is skipped after two short back-offs, listed in the checkpoint, and asked for
   again at the end of its phase and on every resume. The other workers go on meanwhile.
2. A quarter is `done` only when nothing is missing. If filings are still missing after up to about 15 minutes of
   retries, the run stops with exit 5 and `sec-edgar: HTTP 504 persisted for 2 filing(s) at the end of 2016Q1`.
3. The stored rows are those of a run without errors, amendment links included. Shown offline by this mission's tests and
   by the reviewer's own random experiments; no difference was found.
4. Three filings in a row that fail still stop the run, after one more try with the full back-off. The 403 rules are as
   strict as before.
5. The owner's helper script (`backfill_auto.py`) already recognises both new messages as temporary errors, and still ends
   on a 403. It needs no change.

## 2. The architect's reading of the code (§1): confirmed

All three points hold on `main`: a `ServerErrorStop` from one header ended the run; each of its five back-offs was a global
pause; an exception from a fetch stops every worker, so a skipped header has to come back as a value.

One thing was not in the prompt and matters for §3.1: the step orders the filings by the form in the **index**, but the
link is made by the form in the **header**. A filing indexed as `8-K` whose header says `8-K/A` is linked during the
originals phase, so "originals first" does not protect it. The rule added for it: while a filing of a company is missing,
the later filings of that company are fetched but written only after it.

## 3. What changed

| Where | What |
|---|---|
| `src/research_store/sec_edgar.py` | two phases with retry rounds, the per-company order, the outage check, the missing list, the refusals |
| `src/research_store/http.py`, `sec_parallel.py` | an opt-in back-off of one worker; 403s of a URL carried to its next try; headers fetched up to 16 x N ahead (was 4 x N) |
| `scripts/research_backfill.py` | the three counts in the final line of a stopped run; refusals end with exit 2 |
| tests | `test_m10a4_header_skip.py` (28 tests); one assertion of the M10A3 module |
| documents | design note section 8, a paragraph in the runbook, the debt register |

No schema, table, fact version or workflow change. `CHANGE_MANIFEST.md` has the details.

**Chosen values (§3.2 and §3.3 asked for a proposal):** 2 back-offs for a header (2 s, 4 s); retry rounds after 0, 30, 60, 120
and 240 s; 15 minutes a quarter by the clock.

## 4. Results

| Check | Result |
|---|---|
| Research subset, final code | 488 passed, 887 subtests, 0 failed |
| N = 1 replay against the code of `origin/main` | 13 of 14 scenarios identical (without the three new counts, all 0); the 14th is the stuck header, which now recovers |
| Deliberately broken copies | 21 of 21 caught by the tests |
| Reviewer's random experiments | 471 runs on the first version, 923 on the final one: rows always equal to the run without errors |
| Live check (2016Q1, market-wide, N = 4) | 1,500 requests, all 2xx; 7.6 and 7.2 requests/s; 0 skipped, 0 recovered |
| CI parity on the final code | 7,811 ran, 155 skipped, **2 failed**: the accepted Windows test, and one test outside this branch's code that is **not on the accepted list** (section 4.1) |

### 4.1 The second failure in the full suite

`test_older_superseded_run_does_not_block_a_confirmed_latest_run` (the fusion gate) failed once: its two runs got exactly the
same start time. It loads no code of this branch, and passed in all 154 repetitions afterwards. Very likely cause: the coarse
Windows clock; the failure was not reproduced with a real clock. The prompt accepts only the known Windows test, so accepting
this one is an owner decision (Q-M10A4-4). Details: `evidence/CI_PARITY.md`.

Evidence: `evidence/OFFLINE_TESTS.md`, `LIVE_CHECK.md`, `independent_review.md`, `CI_PARITY.md`.

## 5. Independent review

No blocker; 11 findings. Eight were fixed or corrected. The most important ones: a statement to the owner about the outage
message was wrong; a quarter could be closed when SEC's index stopped listing a missing filing; the retry time had no real
limit. Three existed before this mission and are recorded, not changed.

## 6. What is still unverified

* The rule on live EDGAR: a skip, a retry round and the outage check have only been seen on the synthetic server.
* Whether the 5xx answers come singly or in bursts. The new counts will show it on the owner's next runs.
* The end of a market-wide quarter and its amendments phase live: 2016Q1 alone has 18,235 filings.
* The final code on live EDGAR: the live check ran on `717c2e3`, before the review fixes, and its request budget is used up.

## 7. Open questions

Q-M10A4-1: `sec-cover-v2` and `sec-subtype-docs` say `done` while documents are missing (recommendation: a small mission before
their first market-wide run). Q-M10A4-3: confirm the chosen values. Q-M10A4-4: accept the second failure of the full suite, or repeat the suite.
Q-M10A4-2 (the helper script) is closed.
See `OWNER_QUESTIONS.md`.

## 8. Safety

No protected file and no main research store was opened. Live calls went only to the new sample store `m10a4_live.db`. The SEC
contact file was checked by metadata only. Protected-path metadata is unchanged (`POSTFLIGHT_HASHES.md`). One file search
ran without the exclusions of §2.2; it printed three file names, none excluded (`CHECKPOINT.md`, process note).
