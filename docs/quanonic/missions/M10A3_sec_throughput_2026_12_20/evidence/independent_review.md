# M10A3 Part B: independent review (prompt §8.6, step 2)

Evidence tags as in CLAUDE.md. Date: 2026-12-20. No live request was made for this review or its fixes.

## How the review was done

* **Reviewer.** A separate read-only agent with a fresh context (no part in writing the code), given the branch
  diff `origin/main..63e7fde`, the design note `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`, the Part A report
  and the Part B evidence. It stayed within the §2.2 search scope and changed nothing. It ran the M10A3 module here:
  32 passed, 38 subtests passed (184 s) (TESTED, reviewer's run on `63e7fde`).
* **Brief.** Look for correctness defects against prompt §4.2 (same content, checkpoints never lie, single writer,
  rate, errors as strict as today with the same messages, Ctrl+C, N = 1 unchanged), for thread-safety and resource
  risks, and for claims in the evidence that go beyond what was measured.
* **Verification.** Every finding was checked against the code before any change (below: "Verified"). Each
  confirmed defect or risk was fixed with a test; the test was then run against the pre-fix code (`63e7fde`, a
  scratch copy from `git archive`, with the new test module) to show that it catches the defect.

## Findings

| ID | Class | Finding (short) | Verified | Action |
|---|---|---|---|---|
| R1 | DEFECT | A stop can be reported as `FAILED: unexpected RuntimeError` (exit 1) instead of its own message (exit 5) | Yes, by tracing the code | **Fixed**, test |
| R2 | RISK | One URL always refused (403) retries to "HTTP 403 persisted after 5 back-offs" instead of serial's "3 consecutive HTTP 403 refusals" | Yes | **Fixed**, test |
| R3 | RISK | The subtype step can hold 4·N whole documents waiting for the writer (memory) | Yes (the bound; the size is NOT VERIFIED) | **Mitigated**: 2·N for that step, test |
| R4 | QUESTION | `--to 2026-11-30` in the runbook's 8-K command, where the earlier commands have none | Yes | No change: the owner's decision of 2026-12-17; see below |
| R5 | NIT | `writer.unit()` changes the N = 1 failure path; a `stopped` 8-K checkpoint can count rows of the unit rolled back by the error | Yes | Counts **fixed**, test; the failure-path change is intended (documented) |
| R6 | NIT | Design note: "same exit-code class" for two simultaneous errors (false); the writer "never blocks in a socket call" (false for a symbol-only `--sample` lookup) | Yes | **Fixed** (design note §3, §6) |
| R7 | NIT | The defensive inline fetches in `cover_v2.py` and `sec_listing.py` are unreachable and their comments are wrong; the one in `subtypes.py` is reachable only with a recurring accession | Yes | Comments **fixed**; code kept (defensive) |
| R8 | NIT | Thread-leak checks in the tests compare thread names (the pool reuses them); `close()` does not join | Yes | Tests **fixed** (thread objects); `close()` kept, see below |
| R9 | NIT | A Ctrl+C inside the budget charge (or between `gate.start()` and the `try`) leaks an in-flight slot | Yes | The charge **fixed** (any exception gives the slot back), test; the one-instruction gap recorded |
| R10 | NIT | A start recorded for a budget refusal; a limiter grant taken again after a wait; a microsecond window edge | Yes | No change: each one is stricter than needed, never looser |
| R11 | NIT | `mock_edgar.py` docstring says the server keeps header names only; it also keeps the User-Agent values (the tests' fake contact) | Yes | Docstring **fixed** |
| E1 | EVIDENCE | `B_EQUALITY.md` "all 27 tables" counts 21 empty tables and two listing tables written with N = 1 in both stores; the cover step's submissions-first made 0 live requests | Yes | `B_EQUALITY.md` **qualified** |
| E2 | EVIDENCE | `B_INTERRUPT.md` "exactly as a console Ctrl+C" overstates: the interrupt was `_thread.interrupt_main()` | Yes | `B_INTERRUPT.md` **qualified**; console delivery NOT VERIFIED live |
| E3 | EVIDENCE | "N = 1 reproduces today's behaviour exactly" (Part A report) holds for the paths replayed and tested, not for a failure inside a unit (R5) | Yes | Recorded here; the Part A report (the G1 record) is not edited |
| E4 | EVIDENCE | `B_RATE.md` arithmetic and the stop-rule evaluation | Re-checked by the reviewer | Consistent; no change |

## Details of the fixes

### R1 (DEFECT): the run's stop could be reported as an unexpected error

* **Cause.** `ParallelVendorHttp._stop` aborted the gate, and only then did the exception travel up to the worker's
  `ParallelFetcher._work`, which recorded it as the run's first error (`_primary`). In that window, another worker
  holding a unit EARLIER in input order could see the abort and mark its slot aborted. The writer, waiting on that
  earlier slot, found no recorded error and raised `RuntimeError("the SEC fetch pool was stopped")`: the CLI printed
  `FAILED: unexpected RuntimeError …` and exited 1.
* **Effect if not fixed.** A 403, 429-persistence or network stop at N > 1 could end with exit 1 instead of exit 5,
  so the owner card's exit-5 procedure would not apply. No wrong data: the units before the stop were written whole
  and the run stopped.
* **Fix** (`src/research_store/sec_parallel.py`). `FetchGate.abort(reason)` records the first stop under the gate's
  lock BEFORE the abort becomes visible to any thread (`abort_reason`). `ParallelVendorHttp._stop` and
  `ParallelFetcher._work` pass their exception; `_result` reports, for an aborted slot, the recorded error, else the
  gate's `abort_reason`. The generic `RuntimeError` is left only for an abort with no stop at all (a Ctrl+C drain,
  where the writer raises the `KeyboardInterrupt` itself).
* **Test.** `TestReviewFixes.test_r1_the_stop_is_reported_even_when_an_earlier_unit_was_aborted_first`: unit 0
  waits until the gate is aborted; unit 1 meets three 403s, and its stop is held for 0.5 s after the abort (the
  window made wide). Expected: `VendorStop("sec-edgar: 3 consecutive HTTP 403 refusals")`, which is also the gate's
  `abort_reason`.

### R2 (RISK): one refused URL did not stop like serial

* **Cause.** The shared 403 count (completion order, all workers) is reset by any answer that started after the
  latest refusal. If one URL is always refused while other URLs answer, the shared count never reaches 3: the call
  retried until "HTTP 403 persisted after 5 back-offs" (6 requests and about 62 s of global pauses). Serial retries
  the same URL with nothing in between, so it stops after 3 requests with "3 consecutive HTTP 403 refusals". Both
  exit 5, but the message and the request count differed (prompt §4.2: the same message).
* **Fix.** Each call also counts its OWN consecutive 403s and stops at the same threshold (3), with the serial
  message. This never stops earlier than serial: during one call's retries serial makes no other request, so a
  call's 3 refusals in a row are 3 consecutive refusals in serial too. The shared rule is unchanged.
* **Test.** `test_r2_one_refused_url_stops_after_three_refusals_like_serial`: a URL-keyed transport (one URL always
  403, slow; others 200, fast), 3 workers, the other two fetching other URLs meanwhile. Expected: the serial message
  and exactly as many requests to the refused URL as `VendorHttp` makes (3), and the gate aborted.

### R3 (RISK): documents waiting for the writer

* **Cause.** The fetcher runs up to 4·N fetches ahead of the writer. For the subtype step each fetched result is a
  whole document (a primary document, or the complete submission text file when the index has no primary document
  name), held until the writer classifies it. Their size on the main store was not measured (NOT VERIFIED).
* **Mitigation.** `ParallelFetcher.ordered(…, lookahead_per_worker=k)` sets a smaller look-ahead for one call (never
  more than the pool's); the subtype step asks for `DOCUMENT_LOOKAHEAD_PER_WORKER = 2`: at most 8 documents ahead at
  N = 4 (was 16), 12 at N = 6 (was 24). The 8-K and cover steps keep 4·N (headers and parsed rows are small). The
  serial fetcher accepts and ignores the argument. Classification stays in the writer thread (moving it would
  change more code than the risk calls for).
* **Tests.** `test_r3_a_document_step_keeps_at_most_2n_documents_ahead` (at N = 3 a slow writer never has more
  than 6 fetched results waiting with the document look-ahead, and more than 6 with the default) and
  `test_r3_the_subtype_step_asks_for_the_document_look_ahead`. The subtype equality tests (N = 1 vs 3 and 6, fresh
  and resumed) and the cap/interrupt tests run unchanged.

### R4 (QUESTION): `--to 2026-11-30` in the 8-K command

* **Facts.** The runbook's section-5 command (`--source sec --from 2016-01-01 --to 2026-11-30 --sec-concurrency 4`)
  carries `--to 2026-11-30` since Part A; the section-2 command of the same runbook and the M09/M10A runbooks have no
  `--to`. For the `sec` source the default end is today's date, and the step is quarter-granular
  (`quarters_between`): on any run before 2027-01-01 both forms select the same 44 quarters (2016Q1 to 2026Q4), so
  nothing fetched changes (prompt §4.3). After that date the option keeps the range at 2026Q4.
* **Why no change.** `--to 2026-11-30` is the owner's decision of 2026-12-17 for the first backfill session (owner
  card 2) and matches the E9 last day of the v2/v3 sources. Recorded for the architect; no decision is taken here.

### R5 (NIT): counts of a rolled-back unit

* `writer.unit()` (Part A) makes a unit all-or-nothing in both modes, which changes the N = 1 FAILURE path on
  purpose (a unit is no longer half-written; Part A, debt register). The 14 replayed N = 1 scenarios contain no write
  failure inside a unit, so the replay does not cover this path (E3).
* The 8-K step added a unit's counts while writing it; after an error inside the unit, the rows were rolled back but
  the `stopped` checkpoint still counted them. **Fix** (`src/research_store/sec_edgar.py`): the unit's counts are
  added to the step's counts only after the unit is written. Only the 8-K step writes a `stopped` checkpoint (the
  other steps write none on an error). **Test** `test_r5_a_unit_rolled_back_by_an_error_is_not_counted_in_the_stopped_checkpoint`
  (N = 1 and N = 3: a write failure in the third unit; the `stopped` counts equal the rows stored).

### R6–R11 (NITs)

* **R6.** Design note §6 now says that with two simultaneous errors the message and exit code are those of the one
  reported (they can differ between two such runs); §3 names the one inline socket call at N > 1 (a symbol-only
  `--sample` ticker lookup, once, before the step; the owner's commands use no `--sample`). The note also records
  R1, R2, R3 and R5 and the G1 decision.
* **R7.** The comments now say the inline fetch is defensive and why it is not reached (a stored cover filing and a
  CIK's `done` checkpoint never turn back); a repeat within the look-ahead costs one extra request instead (design
  note §6).
* **R8.** The two thread-leak checks compare thread objects. `close()` still does not join the workers: they are
  daemon threads, and a join could wait for a hanging request up to its 60 s timeout, breaking the stated Ctrl+C
  bound; the drain already waits up to 5 s for requests in flight.
* **R9.** The budget charge now gives the slot back on any exception (`BaseException`), so a Ctrl+C there no longer
  leaks it (test `test_r9_a_ctrl_c_during_the_budget_charge_gives_the_slot_back`). Left: the single instruction
  between `gate.start()` returning and the `try`; only the main thread can receive a Ctrl+C, it makes a request
  there only for a symbol-only `--sample` lookup, and the run is ending anyway (exit 130).
* **R10.** No change (each case makes the gate stricter).
* **R11.** Docstring corrected: the mock keeps the User-Agent values it saw (the tests' fake contact) to assert the
  header is unchanged, and no other header value.

## Tests after the fixes (run here, 2026-12-20)

| Command (run here, 2026-12-20) | Code | Result |
|---|---|---|
| `MARKETLENS_TEST_HERMETIC=1 PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/research_store tests/safety/test_table_owners.py tests/safety/test_m09_research_store_guards.py tests/safety/test_m10a_research_guards.py tests/safety/test_m07b_requirements_cover_imports.py tests/safety/test_m09_render_page_guard.py` | the review-fix code (the working tree of `a15c3dc` before two comment-only edits in `cover_v2.py` and `sec_listing.py`) | **460 passed, 763 subtests passed**, 0 failed, 0 skipped (433 s) |
| The M10A3 module through `unittest` after installing a flag-only SIGINT handler (the full-suite order that CI parity run 1 exposed) | `a15c3dc` | 38 ran, 0 failures, 0 errors (190 s); the leaked handler restored afterwards |
| `pytest … test_m10a3_sec_parallel.py -k TestReviewFixes` | the review-fix code (before the comment-only edits) | 6 passed, 2 subtests passed (9 s) |
| The same 6 tests against the pre-fix code (`63e7fde`, a `git archive` copy with the new test module) | `63e7fde` | **all 6 fail**, each on its defect (R1 `RuntimeError`; R2 the wrong message; R3 no document look-ahead; R5 counts 3 ≠ 2 at N = 1 and N = 3; R9 one slot leaked) |
| N = 1 replay of the 14 synthetic scenarios through the pre-mission code (`origin/main`) and the review-fix code (`n1_replay_m10a3.py`) | the review-fix code | **14 of 14 identical** (requests, exit codes, stderr, records, counts, rows, checkpoints) |
| CI parity (`ci_parity_m10a.py`: the merged tree `97ce413` of `origin/main` `0a9bc7e` and `a15c3dc`, data-free copy, fresh venv, the `tests.yml` command, registry collisions) | `a15c3dc` | **7,783 ran, 1 non-ok: the accepted `test_second_supervisor_is_refused`; 155 skipped; registry collisions exit 0** (2,265 s; `evidence/B_CI_PARITY.md`) |

## Why there is no new live run

The fixes change only paths that the Part B live runs did not take, or bookkeeping: the stop race (R1) and the
per-call 403 count (R2) act only on a stop or a 403 (none in Part B); the document look-ahead (R3) applies to the
subtype step, which Part B did not run live; the count change (R5) acts only on a write failure inside a unit; R9
only on an exception in the budget charge. On the success path of the 8-K and cover steps the code does the same
thing as in the Part B runs (the default look-ahead and every request path are unchanged), so the measured rate
and the live equality stand. The budget left (648 of 5,000) is kept unused.
