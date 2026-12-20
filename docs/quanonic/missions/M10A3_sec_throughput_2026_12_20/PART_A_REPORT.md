# M10A3 Part A report: `sec-fetch-parallel-v1` (offline)

**Date:** 2026-12-20. **Branch:** `quanonic-m10a3-sec-throughput` (local commits only; not pushed).
**Status:** `sec-fetch-parallel-v1` is **implemented** and **experimental/opt-in** (`--sec-concurrency`, default 1 =
the serial path, unchanged). **Not deployed** (nothing pushed or scheduled; the research store is local only).
**Not audited** (the independent review is in Part B). Live EDGAR behaviour is **NOT VERIFIED** until Part B.

## 0. Summary

1. The serial SEC path is latency-bound (about 2.8/s live, REPORTED), not cap-bound; connection reuse was already
   present (WP1).
2. `--sec-concurrency N` (2–6) keeps up to N requests in flight behind one gate per run: a smooth schedule of one
   start every 1/8 s, an exact window of at most 8 starts per rolling second, the process-global limiter, global
   back-off pauses, a global 403 count. Workers fetch; one writer thread writes in the serial order.
3. Stored data, counts, checkpoints, messages and exit codes are identical to the serial path in every offline test;
   N = 1 reproduces the pre-mission code exactly (14 of 14 replayed scenarios, 360 requests).
4. Mock throughput (ESTIMATE): with serial-like latency 2.78/s at N = 1, 7.37/s at N = 4. Recommendation for G1:
   keep the code default at 1 and put `--sec-concurrency 4` in the owner's commands (Q-M10A3-1), confirmed by Part B.
5. A pre-existing partial-unit edge on Ctrl+C was found and fixed (`writer.unit()`); a pacing defect found by the
   throughput estimate was fixed before any commit; CI parity found that three M10A3 Ctrl+C tests depended on the
   test order (an earlier test leaks a SIGINT handler): fixed in the test helper, `1e1d6e4`.

## 1. WP1: the serial path

`evidence/WP1_DIAGNOSIS.md` (VERIFIED by reading the code). One `requests.Session` per client with keep-alive (TLS
only when a connection opens; nothing to add); the process-global sliding-window limiter (8 per rolling second) never
binds at 2.8/s; back-off 2, 4, 8, 16, 32 s; parsing and writing in the main thread; commits at checkpoints. Found: a
Ctrl+C between the writes of one unit could leave half of it stored and marked done on resume (fixed).

## 2. The design (WP2, WP3)

`docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`. In short:

* `FetchGate`: in-flight bound N; schedule of one start per 1/8 s (30 ms early tolerance so the Windows timer
  overshoot does not lower the rate); exact cap of 8 starts in any 1.0 s (high-resolution clock); the shared
  `sec_limiter` as backstop; global pauses; abort. Every wait is a poll of at most 0.2 s.
* `ParallelVendorHttp`: the `VendorHttp` thresholds and messages; a shared 403 count in completion order, reset only by
  an answer to a request started after the latest refusal; any stop aborts the gate.
* `ParallelFetcher.ordered`: the step hands it `(unit, needs_fetch)` in the serial order; workers fetch at most 4·N
  units ahead; results come back in input order; a unit's error is raised in its turn. `call()` runs single requests
  (`master.idx`) on a worker too.
* `SerialFetcher` (N = 1): inline, lazy, the same request sequence; no gate, no thread.
* The three steps (`sec`, `sec-cover-v2` with its submissions-first, `sec-subtype-docs`) were split into a pure fetch
  function and the unchanged consumer loop; every unit is written inside `writer.unit()` (a savepoint).
* CLI: `--sec-concurrency N`; N > 1 refused for other sources and outside 1–6 (exit 2); a `--plan` line; N > 1 adds
  `sec_transport`/`sec_concurrency` to the run parameters and `sec_concurrency` to the final line; clients are closed
  at the end of the run.
* Ctrl+C with N > 1: raised within one poll; in-flight requests get at most 5 s; **bound about 6 s** (tested under 8 s
  with a request hanging 25 s). N = 1 unchanged.

Files: `CHANGE_MANIFEST.md`. No stored fact, fact version, table, schema or workflow change.

## 3. Invariants (§4.2) and how each is proven

| Invariant | Proof (offline) | Tag |
|---|---|---|
| Same content | (a) N = 1 vs N = 3 and N = 6: identical canonical rows (`store_digest`, `canonical-rows-v1`) and identical checkpoint sequences, for the 8-K step (latency 50–400 ms; an original made slow so a completion-order writer would store its amendment first), cover v2 with given targets (every fallback, a 503 instance), cover v2 from the store (submissions first) and subtype documents (fresh and resumed). | TESTED |
| N = 1 is today's path | (f) the exact request sequence for 8-K, cover v2 and subtypes; no thread started; the run parameters and final line unchanged. Replay through the pre-mission code: 14 of 14 scenarios identical (requests, exit codes, stderr, records, counts, rows, checkpoints) — `evidence/WP2_N1_EQUALS_PREMISSION.md`. | TESTED |
| Checkpoints never lie | (b) up to 40 runs with random request caps and Ctrl+C interrupts at random times, each resumed: after every stop each stored 8-K has all its items and every quarter marked `done` holds all its 8-Ks; the final store equals an uninterrupted serial run. A resume may change N (4 → 1 → 6) and gives the same store. `writer.unit()` atomicity unit test. | TESTED |
| Single writer | the fetch functions have no store access; the SQLite connection stays in the main thread; the writer consumes results in input order. | VERIFIED (code) + TESTED (equality) |
| Rate | (c) the gate's start times never exceed 8 in any 1.0 s (exact) and the server never sees more than 8 arrivals in any 0.95 s window nor more than 6 in flight, with 429, 5xx and reset retries; every retry passed the gate; unit test of 32 starts from 8 threads (mean gap at least 1/8 s). | TESTED (mock) |
| Errors at least as strict | (d) CLI N = 1 vs N = 3, identical exit code and stderr: 3 × 403 (exit 5, and no request after the stop), 418, persistent resets and timeouts; transient faults end in the same store; a 429 pauses every worker for the serial delay; the 5xx outage rule stops at the same document with the same rows. Unit test: identical messages, stats and back-off delays to `VendorHttp` for 9 scripted sequences; concurrent 403s give only the serial message. | TESTED |
| Ctrl+C | (e) exit 130, `STOPPED: interrupted (resumable: run again with --resume)`, `"run": "stopped"`, under 8 s with a 25 s hanging request, resume equals serial; a Ctrl+C while the writer waits for `call()` returns within the drain. | TESTED |
| Seal, guards, refusals | (g) the superseded-step and E9 refusals unchanged with the option; the existing seal, guard and refusal tests pass unchanged (§4). | TESTED |

**§4.2 equality statement.** For the same inputs, the set of stored rows in every raw-fact table is identical between
the serial path and `sec-fetch-parallel-v1` (N = 3, 6; and N = 4 → 1 → 6 across resumes), compared through the store's
reader in a canonical order. Excluded from the comparison, by design: `id`, `run_id` and `fetched_at` of each row, the
run records (`rs_ingestion_runs`: run ids, timestamps, parameters), `requests_used` and the `http_*` counters. Proven on
synthetic data only (FIXTURE): Part B checks it on a live sample, and the main-store run is the full test.

## 4. Tests run here

| Command | Result |
|---|---|
| `MARKETLENS_TEST_HERMETIC=1 PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/research_store tests/safety/test_table_owners.py tests/safety/test_m09_research_store_guards.py tests/safety/test_m10a_research_guards.py tests/safety/test_m07b_requirements_cover_imports.py tests/safety/test_m09_render_page_guard.py` (final Part A code, = commit `c1d755c`) | **454 passed, 761 subtests passed**, 0 failed, 0 skipped (388 s) |
| of which `tests/research_store/test_m10a3_sec_parallel.py` | 32 tests (WP4 (a)–(g) and the unit tests) |
| `... -m pytest -q -p no:cacheprovider tests/research_store/test_m10a3_sec_parallel.py` after the test fix (`1e1d6e4`) | 32 passed, 38 subtests passed (183 s) |
| the same module through `unittest` after installing a SIGINT handler that only returns (the full-suite condition; scratch script) | 32 ran, 0 failures, 0 errors, 0 skipped; the earlier handler restored afterwards |
| N = 1 replay vs the pre-mission code (`_m10a3_helpers\n1_replay_m10a3.py`) | 14 of 14 identical, 360 requests |
| CI parity on `c1d755c` (merged tree `72f62d2`) | 7,777 ran, `FAILED (failures=4, skipped=155)`: the accepted non-ok plus three M10A3 Ctrl+C tests (cause and fix below); registry collisions exit 0 (`evidence/A_CI_PARITY.md`) |
| CI parity on `1e1d6e4` (the Part A code head; merged tree `412f1c5`) | **7,777 ran, `FAILED (failures=1, skipped=155)`: only the accepted non-ok** (`tests.capture.test_supervisor_25_9g…test_second_supervisor_is_refused`); registry collisions exit 0; 2,040 s. 7,777 = A0's 7,745 + 32 new tests; skips unchanged |
| A0 baseline (before any M10A3 code) | 7,745 ran, 1 accepted non-ok, 155 skipped, registry collisions exit 0 (`evidence/A0_BASELINE.md`) |

The unrestricted suite was not run in this checkout (CLAUDE.md: protected files are present); the full suite runs in
the data-free CI-parity copy. Tests are listed in `evidence/WP4_TESTS.md`.

Found and fixed during Part A (before any commit): a subtype document answering 404 was requested twice by the first
refactor (caught by test (f)); the gate's pacing lost ~15 ms per start on Windows (caught by the throughput estimate);
the mock world's filing dates overflowed the quarter with four filings per issuer (test helper only). Found by CI parity, after the
code commit: three Ctrl+C tests failed in the full `unittest` run only — `tests/capture/test_capture_failures_25_9g.py`
calls `run_capture.main` in-process and leaves its flag-only SIGINT handler installed (pre-existing; recorded in the
debt register), so `_thread.interrupt_main` raised nothing; the test helper now installs the default handler for its
scope (`1e1d6e4`, test-only).

## 5. Mock throughput (ESTIMATE)

`evidence/WP4_MOCK_THROUGHPUT.md`. 209 requests (3 quarters), real transport per thread, production limiter:

| Latency | N = 1 | N = 2 | N = 3 | N = 4 | N = 6 |
|---|---:|---:|---:|---:|---:|
| 50–400 ms (prompt) | 4.24/s | 6.79/s | 7.54/s | 7.58/s | 7.64/s |
| 200–500 ms (serial-like: N = 1 matches the live 2.8/s) | 2.78/s | 5.19/s | 6.85/s | 7.37/s | 7.36/s |

The rest of the gap to 8/s is mostly the quarter boundary (about 0.5 s per quarter here; negligible on a real quarter
of about 17,400 requests). Projection for the remaining SEC backfill (≈ 885,644 requests): about 88 h (≈ 13.5
sessions) serial; about 31–49 h (≈ 5–8 sessions) at 5–8/s, about 33 h (≈ 5 sessions) at the mock's 7.37/s.
**ESTIMATE; Part B measures the live rate.**

## 6. Open question for G1

**Q-M10A3-1, the default of `--sec-concurrency`** (`OWNER_QUESTIONS.md`): recommended **option A**: the code default
stays 1 and the owner's commands (runbook, owner card) carry `--sec-concurrency 4`; N = 4 is the first value at the cap
with serial-like latency, N = 6 is no faster. Confirmed (or lowered) by the Part B rate measurement and by the owner in
the push approval. Carried, untouched: O-M10A2-1.

## 7. Owner card draft (WP5; NOT applied: the card is updated in Part B §8.5, outside the repository)

`SESIUNEA_1_BACKFILL.md` (Romanian, outside the repository), after `APPROVE M10A3 PUSH` and the push, with the N the
owner confirms (written `N` here; recommended 4):

1. **Top**, a new first line: `> **Valabil numai după ce PR-ul M10A3 este îmbinat (merged).**`
2. **D8** (step (d)): the command becomes
   `& $py scripts\research_backfill.py --source sec --from 2016-01-01 --to 2026-11-30 --sec-concurrency N`.
3. **R2** (resume of step (d)): `... --to 2026-11-30 --sec-concurrency N --resume`.
4. **Part F** item for step (d): `... --to 2026-11-30 --sec-concurrency N --resume`.
5. **The session table (line 42), row (d)**: both cells at the Part B measured rate instead of the theoretical 8/s —
   the session-1 share (now "≈5 h × 8 pe secundă ≈ 144.000, aproximativ 19 %"; at 7/s it would read ≈ 126,000,
   about 16 %) and the total (now "26 h 32 min în total, la 8 cereri pe secundă, adică ≈5 sesiuni"; at 7/s ≈ 30 h
   20 min, about 5–6 sessions).
6. **D9/D10 rate check** ("un număr de cel mult 8"): unchanged (the cap is unchanged).
7. Every PowerShell block parse-checked (parse only); the changed lines reported.

The card's 403/5xx procedure and exit-code table stay valid unchanged: the messages and exit codes are the same.

## 8. Part B plan (after `APPROVE M10A3 PART B`)

Budget: **SEC ≤ 5,000 requests** (a `--max-requests` cap on every run, and the running total kept by the harness); no
Alpaca; one SEC process at a time; new sample stores only under `<user>\Documents\marketlens\_research_store\sample\`. Request estimates come from
the M10A2 Part B sample runs on the same 34 CIKs (REPORTED, M10A2 `evidence/B_LIVE_RUNS.md`: the 8-K step used 3,772
requests for 40 quarters, ≈ 94 a quarter, and 13 of its 46 runs stopped on persistent HTTP 502/504 and were resumed;
`sec-listing-forms` 150; `sec-cover-v2` 240). A 5xx stop is resumed with `--resume` inside the same cap and counted
in the totals; each resume costs one `master.idx` plus at most 4·N discarded lookahead fetches.

| # | Run | Store | N | Cap (`--max-requests`) | Expected requests |
|---|---|---|---|---:|---:|
| B1.1 | `sec` 8-K, `--from 2019-07-01 --to 2021-06-30` (8 quarters), sample of 34 CIKs (`_m10a2_helpers\partB\sample_m10a2.txt`, read-only) | `m10a3_serial.db` | 1 | 900 | ≈ 755 |
| B1.2 | the same, with one Ctrl+C-equivalent stop about 40 s in (a harness timer raises `KeyboardInterrupt` in the CLI's main thread, the same path as Ctrl+C), then `--resume` to the end | `m10a3_parallel.db` | 4 | 900 per run | ≈ 775 (≤ 16 re-fetched) |
| B1.3 | `sec-listing-forms --steps index,submissions` for the same sample (the cover prerequisites; serial, the step refuses N > 1) | both stores | 1 | 200 each | ≈ 300 |
| B1.4 | `sec-cover-v2` for the same sample | serial / parallel | 1 / 4 | 300 each | ≈ 480 |
| B2.1 | `sec` 8-K market-wide, one quarter (2023Q1), first run | `m10a3_rate.db` | 1 | 600 | 600 |
| B2.2 | the same quarter, `--resume` | `m10a3_rate.db` | 4 | 1,000 | 1,000 |
| B2.3 | only if B2.2 sees any 429: the same with N = 3 | `m10a3_rate.db` | 3 | 600 | (0–600) |
| | **Total** | | | | **≈ 3,910 (≤ 4,510 with B2.3)** |

* **Equality (B1):** canonical rows and digests per table (`store_digest`), serial vs parallel, for the 8-K window
  and the cover facts → `evidence/B_EQUALITY.md` (PASS/FAIL). Any difference is a defect: fixed with a test, then
  re-run within the budget.
* **Interruption (B1.2):** the stop happens mid-run; after the resume the parallel store's 8-K rows equal the
  uninterrupted serial store's → `evidence/B_INTERRUPT.md`.
* **Rate (B2):** requests per second = `requests_used` ÷ (end − start of the run as recorded in `rs_ingestion_runs`,
  read through the store's reader), cross-checked with the harness clock; HTTP classes and back-offs from the final
  line; any 403/429 → `evidence/B_RATE.md` with the projected sessions for the remaining main-store steps (8-K
  ≈ 764,544; `sec-cover-v2` ≈ 67,800; `sec-subtype-docs` ≈ 53,300).
* Then CI parity (or §2.8), the independent review, the full-range scan, the pre-push summary, and the stop for
  `APPROVE M10A3 PUSH`; after the push, the owner card (§7).

## 9. Records

`CHECKPOINT.md`, `CHANGE_MANIFEST.md`, `BASELINE_HASHES.md`, `OWNER_QUESTIONS.md`, `COMMIT_RECORD.md`,
`MISSION_PROMPT.md`, `evidence/` (A0 baseline, WP1 diagnosis, N = 1 replay, WP4 tests, mock throughput, CI parity).
Records carry counts, rates and durations only. Process note: one search over `tests/` was not scoped to exclude
`tests/adaptive/` and the `*t7*`/`*v4_*` modules (§2.2); it listed file names only, and none of those files was opened.
