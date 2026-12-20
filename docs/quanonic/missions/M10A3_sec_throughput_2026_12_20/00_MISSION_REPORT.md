# M10A3 mission report: parallel SEC fetching under the 8/s cap (`sec-fetch-parallel-v1`)

**Date:** 2026-12-20. **Branch:** `quanonic-m10a3-sec-throughput` (local commits; push only after `APPROVE M10A3 PUSH`).
**Status:** `sec-fetch-parallel-v1` is **implemented** and **experimental/opt-in** (`--sec-concurrency N`; the code
default stays 1 = the unchanged serial path). **Not deployed** (not pushed, nothing scheduled; the research store is
local only). **Audited** by one independent read-only review (§6); not otherwise audited.

## 1. Summary

1. `--sec-concurrency N` (1–6) keeps up to N SEC requests in flight under one global cap (≤ 8 starts in any rolling
   second, ≤ 6 in flight), with one store writer, global back-offs and the serial path's messages and exit codes.
2. Stored data is identical to the serial path: offline at N = 3 and 6, and live on a 34-issuer sample at N = 4
   (the three 8-K tables over 8 quarters and the cover facts v2), also after a mid-run Ctrl+C and `--resume`.
3. Live market-wide 8-K rate: N = 1 about 3.1 requests/s, **N = 4 7.63 requests/s (2.5×)**; no 403, no 429; the G1
   stop rule is not met → **recommended N = 4** (the owner confirms it in the push approval).
4. Projected remaining SEC backfill (ESTIMATE): ≈ 33–34 h (≈ 5 sessions) at N = 4 instead of ≈ 75–81 h (≈ 12) serially.
5. Full suite (CI parity): only the accepted non-ok. Independent review: 1 defect and 2 risks fixed with tests; evidence wording qualified.

## 2. What was built

* `src/research_store/sec_parallel.py` (new): `FetchGate` (in-flight bound; a smooth schedule of one start per 1/8 s
  with a 30 ms early tolerance; an exact window of at most 8 starts per 1.0 s; the process-global limiter; global
  pauses; abort), `ParallelVendorHttp` (the `VendorHttp` rules for several threads: budget before the request, the 403
  count shared and reset only by an answer to a request started after the latest refusal, 429/5xx back-offs as global
  pauses, any stop is recorded first and then aborts the gate; a single call also stops at its own third 403 in a
  row), `ParallelFetcher` (workers fetch up to 4·N units ahead, 2·N for subtype documents; results are handed to the
  single writer in input order; `call()` for single requests; drain of at most 5 s on a stop), `SerialFetcher` (N = 1:
  inline, the same request sequence, no thread), `ThreadLocalTransport` (one keep-alive session per worker).
* `src/research_store/{sec_edgar,cover_v2,subtypes,sec_listing}.py`: each step split into a pure fetch function and
  the unchanged consumer loop; every unit written inside `ResearchStoreWriter.unit()` (new savepoint in `writer.py`).
* `scripts/research_backfill.py`: `--sec-concurrency` (refused outside 1–6 and for other sources, exit 2); a `--plan`
  line; N > 1 recorded in the run parameters and the final line; clients closed at the end of a run.
* `src/research_store/store_digest.py` (new, `canonical-rows-v1`): canonical row digests for the equality proofs.
* Tests: `tests/research_store/test_m10a3_sec_parallel.py` (38 tests: 32 from Part A, 6 for the review fixes) with a local mock EDGAR
  (`mock_edgar.py`) and synthetic worlds (`m10a3_worlds.py`); `m10a3_mock_throughput.py` (the ESTIMATE, not collected).
* Docs: `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`; the v3 runbook section 5 (commands with
  `--sec-concurrency 4`) and pointers in the M09 and M10A runbooks; the technical debt register (appended).
* Fixed on the way (pre-existing): a Ctrl+C between the writes of one unit could leave half a unit stored and treated
  as done on resume (now a savepoint per unit, both modes).
* Fixed after the independent review (Part B, §6): a stop reported as an unexpected error (exit 1 instead of 5) in a
  thread race; one always-refused URL not stopping like serial; the subtype look-ahead halved (memory); the 8-K
  `stopped` counts of a rolled-back unit; a slot leak on a Ctrl+C in the budget charge.

No stored fact, fact version, table, schema or workflow changes; nothing under `.github/`.

## 3. Invariants and their proofs

| Invariant | Offline (TESTED, FIXTURE data) | Live (VERIFIED, sample) |
|---|---|---|
| Same content | N = 1 vs 3 vs 6: identical canonical rows and checkpoints for the 8-K, cover (both entry points) and subtype steps, with jittered latency and a slow original before its amendment | 34 issuers: 8-K 2019Q3–2021Q2 and `sec-cover-v2`, N = 1 vs N = 4: the 8-K tables and the cover facts v2 identical (all 27 fact tables identical; 21 are empty and the 2 listing tables were written serially in both stores), 167 scopes `done` (`evidence/B_EQUALITY.md`) |
| N = 1 unchanged | exact request sequences, no thread, unchanged parameters and final line; replay through the pre-mission code 14/14 identical | B1.1 ran the serial path (813 requests, the same counts as N = 4) |
| Checkpoints never lie | random caps and Ctrl+C at random times, resumed (also changing N): whole units after every stop, final store = serial | Ctrl+C 40 s into the N = 4 run: 259 stored 8-Ks all whole, resume → equal to serial (`evidence/B_INTERRUPT.md`) |
| Single writer | fetch functions have no store access; the connection stays in the main thread | (by construction) |
| Rate | gate starts ≤ 8 per 1.0 s; server ≤ 8 per 0.95 s and ≤ 6 in flight, with retries | N = 4 at 7.63/s, no 429 (`evidence/B_RATE.md`) |
| Errors at least as strict | 403 ×3 (shared, and one always-refused URL), 418, persistent resets/timeouts, transient faults, 429 pause, 5xx outage: identical exit codes, messages, rows; a stop is never reported as an unexpected error | the same `HTTP 502 persisted after 5 back-offs` stop at N = 1 and N = 4 on one header |
| Ctrl+C | exit 130 under 8 s with a 25 s hanging request | exit 130 in 0.17 s, the serial message (a simulated SIGINT, `_thread.interrupt_main()`; the console key press was not exercised) |

## 4. Rates, the recommended N and the projection

| Run (live, 2026-12-20) | N | Requests/s | Notes |
|---|---:|---:|---|
| 8-K, 34 large issuers, 2019–2021 (B1.1 / B1.2r) | 1 / 4 | 7.01 / 7.17 | fast documents: serial already near the cap; each quarter starts with its index alone |
| `sec-cover-v2`, the same issuers (B1.4) | 1 / 4 | 5.00 / 5.71 | parsing in the single writer bounds N = 4 |
| 8-K market-wide, 2023Q1 (B2.1 / B2.2b) | 1 / 4 | 3.10 (2.33 with the 62 s back-off) / **7.63** | the main-store case; 2.5× |

**Recommended N = 4** (G1 addendum 3: no condition met — 7.63/s ≥ 5/s; no 403; no 429; 5xx share at N = 4 0.29 %
vs 0.26 % serial over all runs, the same header's attempts). The owner confirms the value in `APPROVE M10A3 PUSH`.

Projection (ESTIMATE, 6.5-hour sessions, at the measured rates): 8-K ≈ 764,544 requests: 27 h 50 min (≈ 4.3 sessions)
at N = 4 vs 68 h 30 min (≈ 10.5) serially; `sec-cover-v2` ≈ 67,800: about 3 h 18 min at N = 4; `sec-subtype-docs`
≈ 53,300: about 2–2.6 h at N = 4. Total ≈ 33–34 h (≈ 5 sessions) vs ≈ 75–81 h (≈ 12). Outage stops, waits and the
time of day are not included.

Budget: **4,352 of 5,000 SEC requests** (B1 2,732, B2 1,620); no Alpaca, no other vendor; one SEC process at a time.

## 5. Tests

Part B, after the review fixes:

| Command (run here, 2026-12-20) | Code | Result |
|---|---|---|
| `MARKETLENS_TEST_HERMETIC=1 PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/research_store tests/safety/test_table_owners.py tests/safety/test_m09_research_store_guards.py tests/safety/test_m10a_research_guards.py tests/safety/test_m07b_requirements_cover_imports.py tests/safety/test_m09_render_page_guard.py` | the review-fix code (the working tree of `a15c3dc` before two comment-only edits in `cover_v2.py` and `sec_listing.py`) | **460 passed, 763 subtests passed**, 0 failed, 0 skipped (433 s) |
| The M10A3 module through `unittest` after installing a flag-only SIGINT handler (the full-suite order that CI parity run 1 exposed) | `a15c3dc` | 38 ran, 0 failures, 0 errors (190 s); the leaked handler restored afterwards |
| `pytest … test_m10a3_sec_parallel.py -k TestReviewFixes` | the review-fix code (before the comment-only edits) | 6 passed, 2 subtests passed (9 s) |
| The same 6 tests against the pre-fix code (`63e7fde`, a `git archive` copy with the new test module) | `63e7fde` | **all 6 fail**, each on its defect (R1 `RuntimeError`; R2 the wrong message; R3 no document look-ahead; R5 counts 3 ≠ 2 at N = 1 and N = 3; R9 one slot leaked) |
| N = 1 replay of the 14 synthetic scenarios through the pre-mission code (`origin/main`) and the review-fix code (`n1_replay_m10a3.py`) | the review-fix code | **14 of 14 identical** (requests, exit codes, stderr, records, counts, rows, checkpoints) |
| CI parity (`ci_parity_m10a.py`: the merged tree `97ce413` of `origin/main` `0a9bc7e` and `a15c3dc`, data-free copy, fresh venv, the `tests.yml` command, registry collisions) | `a15c3dc` | **7,783 ran, 1 non-ok: the accepted `test_second_supervisor_is_refused`; 155 skipped; registry collisions exit 0** (2,265 s; `evidence/B_CI_PARITY.md`) |

Historical (Part A, `PART_A_REPORT.md` §5): the research subset on `c1d755c` 454 passed, 761 subtests; CI parity
run 2 on `1e1d6e4` (merged tree `412f1c5`) 7,777 ran, 1 non-ok (the accepted
`tests.capture.test_supervisor_25_9g…test_second_supervisor_is_refused`), 155 skipped, registry collisions exit 0.

The unrestricted suite was never run in the working checkout (protected files present): only in the data-free
CI-parity copy.

## 6. Independent review

One independent read-only review (a separate agent with a fresh context; it ran the M10A3 module: 32 passed).
Details, verification and tests: `evidence/independent_review.md`.

* **DEFECT R1, fixed:** in a thread race a vendor stop at N > 1 could be reported as `FAILED: unexpected
  RuntimeError` (exit 1) instead of its own message (exit 5), so the owner card's exit-5 procedure would not apply.
  The gate now records the first stop before the abort is visible.
* **RISK R2, fixed:** one URL refused every time retried to "HTTP 403 persisted after 5 back-offs" instead of
  serial's "3 consecutive HTTP 403 refusals"; each call now also counts its own 403s (never earlier than serial).
* **RISK R3, mitigated:** the subtype step keeps at most 2·N documents ahead of the writer (was 4·N); document
  sizes on the main store NOT VERIFIED.
* **Smaller fixes:** R5 (the 8-K `stopped` counts of a rolled-back unit), R9 (a slot leak on a Ctrl+C in the budget
  charge), R6/R7/R11 (design note, comments, docstring), R8 (test thread checks).
* **Evidence qualified:** the live equality covers the 8-K tables and the cover facts v2 (21 of the 27 tables are
  empty, 2 were written serially in both stores); the live Ctrl+C was a simulated SIGINT. The Part A claim "N = 1
  reproduces exactly" holds for the replayed and tested paths (the unit savepoint changes the N = 1 failure path on
  purpose).
* **R4 (question for the architect, no change):** `--to 2026-11-30` in the 8-K command is the owner's decision of
  2026-12-17; before 2027-01-01 it selects the same quarters as the default end.
* Recorded, not changed: `close()` does not join the daemon workers; a one-instruction Ctrl+C gap after
  `gate.start()`; stricter-than-needed gate edges (debt register).

## 7. Verified vs. not verified

* VERIFIED (live, sample): equality for 34 issuers over 8 quarters of 8-Ks and their cover facts; one Ctrl+C stop and
  resume; the market-wide 8-K rate for one quarter at N = 1 and N = 4; identical outage behaviour on one 502 header.
* TESTED (offline, mock): every invariant of §3, all three steps, N = 1/3/6, faults, interrupts.
* NOT VERIFIED: every quarter and every issuer (a sample-level equality does not prove the whole backfill; the
  main-store run is the full test); `sec-subtype-docs` live (rate and document memory); `sec-fetch-parallel-v1` on the
  cover step's submissions-first live (0 requests were needed); behaviour under 429 or 5xx bursts at N = 4 live (none
  occurred); a console Ctrl+C key press; the rate at other times of day; the projection (ESTIMATE). The review fixes
  were tested offline only (they act on paths the live runs did not take; `evidence/independent_review.md`).

## 8. Owner card (outside the repository)

**Not changed yet.** Prompt §8.5: the card is updated only after `APPROVE M10A3 PUSH` and the push. It stays
outside the repository (`<user>\Documents\marketlens\_owner_cards\SESIUNEA_1_BACKFILL.md`, Romanian). Planned
edits, with N as approved (recommended 4):

* a top mark: `> **Valabil numai după ce PR-ul M10A3 este îmbinat (merged).**`;
* the 8-K command gets `--sec-concurrency 4` in step D8 (line 260), in the resume step R2 (line 309) and in Part F
  (line 411), and in the command cell of the overview table (line 42) so the card stays consistent;
* line 42's time: ≈ 27 h 50 min in total at the measured 7.6 requests/s (was 26 h 32 min at the theoretical 8/s),
  still ≈ 5 sessions; the session-1 share ≈ 5 h × 7.6/s ≈ 137,000 requests (≈ 18 %, was ≈ 144,000, 19 %);
* every PowerShell block parse-checked afterwards; the changed lines reported with the PR.

## 9. The owner's next steps after the merge

1. Update the checkout (`git pull --ff-only` on `main`) after the PR is merged.
2. Run the 8-K step with the approved N, exactly as the updated card and runbook section 5 say:
   `--source sec --from 2016-01-01 --to 2026-11-30 --sec-concurrency 4`, and keep `--sec-concurrency 4` on every
   `--resume`. One SEC-calling process at a time; the 403/5xx procedure of the card is unchanged.
3. Later, `sec-cover-v2` and `sec-subtype-docs` with the same option, in the runbook's order.

## 10. Open questions and carried items

* Q-M10A3-1 (default N): decided at G1 (option A); the final N (recommended 4) is confirmed in the push approval.
* Recorded, not changed: the capture test's leaked SIGINT handler (debt register); the serial Ctrl+C can wait up to
  the 60 s socket timeout; the per-process limiter (one SEC process at a time stays essential); the 8-K step has no
  skip rule for a persistently failing header (it stops, fail-closed, and resumes later — seen once here, cleared after
  10 minutes).
* R4 (independent review), for the architect: the 8-K command keeps `--to 2026-11-30` (the owner's decision of
  2026-12-17; before 2027-01-01 it selects the same quarters as the default end). No change made.
* O-M10A2-1: untouched.
