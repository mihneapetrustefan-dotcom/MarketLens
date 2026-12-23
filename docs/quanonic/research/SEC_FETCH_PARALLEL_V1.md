# `sec-fetch-parallel-v1`: parallel SEC fetching under the 8/s cap (design note)

Mission M10A3 (2026-12-20). Code: `src/research_store/sec_parallel.py`; option `--sec-concurrency N` of
`scripts/research_backfill.py`; tests `tests/research_store/test_m10a3_sec_parallel.py`.

**Status.** Implemented and tested offline on a synthetic mock EDGAR (Part A), then measured on live EDGAR into
new sample stores only (Part B: `evidence/B_RATE.md`, `B_EQUALITY.md`, `B_INTERRUPT.md`). **Experimental/opt-in**:
G1 decided option A (`OWNER_QUESTIONS.md` Q-M10A3-1): the code default stays `--sec-concurrency 1` (the serial
path, unchanged) and the owner's commands pass `--sec-concurrency 4`; the owner confirms N at the push approval.
**Not deployed**: the research store is local only and nothing is scheduled. Part B's independent review changed
four behaviours (marked "review R…" below; `evidence/independent_review.md`). Mission M10A4 (2026-12-23) added the
rule of section 8 for the 8-K step (`sec-header-skip-v1`); sections 3 and 6 name what it changed.

## 1. Why

The serial SEC path makes one request at a time and waits for each response. The rate limiter (8 starts per
rolling second) never binds: the run is latency-bound, at about 2.8 requests per second on the main store
(REPORTED, M10A2 owner session). The remaining SEC steps (the M09 `sec` 8-K step, `sec-cover-v2`,
`sec-subtype-docs`) would take several owner sessions at that rate. Keeping a few requests in flight brings the
rate close to the cap without changing what is fetched or stored.

## 2. The serial path today (WP1, VERIFIED by reading the code)

| Question | Answer |
|---|---|
| Transport | `http.RequestsTransport`: ONE `requests.Session` per client, `timeout=60`; exceptions become `TransportError(<class name>)` (no URL in the text). |
| Connection reuse | Yes: the Session's urllib3 pool keeps connections alive, so TLS is set up only when a connection is (re)opened, not per request. Whether EDGAR keeps them open is NOT VERIFIED (Part B can count new connections). Nothing to add in WP2. |
| Rate limiter | `rate_limit.sec_limiter()`: one process-global sliding-window log, 8 starts per rolling 1 s. A process limit: two SEC processes would get 8/s each (hence the owner rule: one SEC process at a time). |
| Retries | `http.VendorHttp.get`: the budget is charged, then the limiter, then the request. 429 and 5xx back off 2, 4, 8, 16, 32 s (`Retry-After` honoured up to 300 s); 3 consecutive 403 stop (`VendorStop`); other statuses stop ("unexpected HTTP status"); network errors retry then stop. A persistent 5xx raises `ServerErrorStop`, which per-document steps may skip (`server-error-skip-v1`, 3 documents in a row stop). |
| Parsing and writing | In the main thread, right after each response, through the one `ResearchStoreWriter` connection. |
| Commits | Only at checkpoints (8-K: every 200 accessions and at the end of a quarter; cover v2 and subtypes: every 200 filings and at the end; submissions: per CIK) and at the end of the run. |

One pre-existing edge was found and fixed (appended to the technical debt register): a Ctrl+C between the writes
of one unit (the `rs_filings_8k` row and its `rs_filing_items`; a cover filing and its class rows) could leave
the first part, committed by the run's end; a resume treats the unit as done (`has_filing`) and never completes it.
Every unit is now written inside `ResearchStoreWriter.unit()` (a savepoint: all of it or none of it), in both
modes. This changes the N=1 failure path on purpose (a unit is no longer half-written); the 8-K step's counts take
in a unit only once it is written, so a `stopped` checkpoint never counts the rows of a unit rolled back by the
error (review R5).

## 3. Design

```
 writer thread (main)                         worker threads (N, daemon, "sec-fetch-1..N")
 ---------------------                         ----------------------------------------------
 units in the serial order  --(unit, need)-->  queue --> fetch(unit): request(s) + parse, NO store access
 (needs-fetch decided here,                              every request: FetchGate.start() ... finish()
  at most 4*N fetches ahead;
  2*N for subtype documents,
  16*N for 8-K headers)
 results taken back IN INPUT ORDER  <--slot--  value | error | aborted
 write unit (savepoint), count, checkpoint
```

* **`FetchGate`** (one per run). A request starts only when (1) no back-off pause is running, (2) fewer than N
  requests are in flight, (3) its slot on a smooth schedule of one start every 1/8 s has come (a start may come up to
  30 ms early, so the ~15 ms overshoot of the Windows timer does not pile up into a lower rate; after an idle spell the
  schedule restarts, so there is never a burst), (4) fewer than 8 requests started in the last second (the gate's own
  exact window, on the high-resolution clock: **the hard cap**), and (5) the process-global SEC limiter grants it (the
  serial path's window, kept as a process-wide backstop). Starts are decided one at a time under a lock. Retries and
  back-off re-sends pass the same gate. Every wait is a poll of at most 0.2 s.
* **Global pauses.** A back-off (403, 429, 5xx, network error) pauses EVERY worker for the serial delay; an
  in-flight request may still finish, but none starts. Exception: the short back-off of an 8-K header (section 8).
* **`ParallelVendorHttp`** (a `VendorHttp`): the same thresholds and messages. The 403 count is shared and counted
  in completion order; an answer resets it only if its request started after the latest refusal arrived (a
  response already in flight cannot hide a refusal), so the rule is at least as strict as serial. A single call
  also stops when its OWN consecutive 403s reach 3, whatever other URLs answer meanwhile: serial retries the same
  URL, so one URL that is always refused stops after 3 requests, with the serial message, in both modes
  (review R2). Any stop is recorded as the run's stop and then aborts the gate (in that order, review R1): nothing
  new starts anywhere, and a unit aborted by it reports that stop, never a generic error. The budget is charged after the gate grants the start, so a capped
  run makes exactly as many requests as the cap allows.
* **`ParallelFetcher.ordered`.** The steps hand it `(unit, needs_fetch)` in the serial order and get
  `(unit, fetched)` back in the same order. The step then writes, counts and checkpoints exactly as the serial loop
  did; the 8-K amendment link (which reads the 8-Ks already stored) sees the same store state. A unit's error is
  raised in its turn, after every unit before it was written. `call()` runs a single request (a quarter's
  `master.idx`) on a worker too, so the writer thread waits for SEC requests only in short polls. The subtype step
  asks for a shorter look-ahead (2 x N, `DOCUMENT_LOOKAHEAD_PER_WORKER`): its fetched results are whole documents
  waiting for the writer (review R3, memory).
* **`SerialFetcher`** (N=1). Calls the fetch inline, lazily, exactly where the serial loop made the request: the
  same request sequence (proven against the pre-mission code, §5), no gate, no thread.
* **Transport.** `ThreadLocalTransport`: one `RequestsTransport` (one keep-alive Session) per worker thread. The
  `User-Agent` and the other headers are unchanged.

### Ctrl+C (stated bound)

One Ctrl+C raises `KeyboardInterrupt` in the writer thread within one poll (0.2 s), because with N>1 the step's
requests run on the workers. One exception: a `--sample` entry given as a symbol without a CIK makes one ticker
lookup inline, before the step starts (as serial; the owner's commands use no `--sample`). Dispatching stops, requests in flight get at most 5 s (`DRAIN_SECONDS`) to finish, their
results are discarded, the units already written stay (each one whole), and the run ends as before:
`"run": "stopped"`, `STOPPED: interrupted (resumable: run again with --resume)`, exit 130. **Bound: about 6 s
after the Ctrl+C (tested: under 8 s with a request hanging 25 s).** The serial path (N=1) is unchanged: there the
interrupt can wait for the request in progress (up to its 60 s timeout).

### What is recorded

N>1 adds `sec_transport: "sec-fetch-parallel-v1"` and `sec_concurrency: N` to the run's `started` parameters and
`sec_concurrency` to the final JSON line. N=1 records exactly what it recorded before. No stored fact, fact
version, table or schema changes; `writer.unit()` is a savepoint only.

## 4. Scope and refusals

* N>1 is accepted only by `sec`, `sec-cover-v2` and `sec-subtype-docs`; any other source with N>1 is refused
  (exit 2, `--sec-concurrency above 1 (sec-fetch-parallel-v1) applies only to sec, sec-cover-v2,
  sec-subtype-docs`). `sec-listing-forms` keeps the serial path: it is finished on the main store and must not be
  re-run there (prompt D3). N outside 1-6: exit 2, `--sec-concurrency must be between 1 and 6`.
* `--plan` prints one line naming the transport and N.
* The superseded-step refusals, the E9 date check, the store guards and the holdout seal are unchanged (their
  existing tests run unchanged).

## 5. Invariants and their proofs (Part A, offline)

| Invariant (prompt §4.2) | Proof |
|---|---|
| Same content | (a) equality tests: N=1 vs N=3 and N=6 give identical canonical rows (`store_digest`, `canonical-rows-v1`: every `rs_` table with a `fact_hash`, rows as sorted-key JSON without `id`, `run_id`, `fetched_at`) and identical checkpoint sequences, for the 8-K step (latency 50-400 ms, a slow original before its same-quarter amendment), cover v2 (given targets with every fallback; and from the store with submissions first) and subtype documents (fresh and resumed). |
| N=1 is the old path | (f) the N=1 request sequence equals the serial algorithm; and 14 scenarios replayed through the pre-mission code (origin/main) and the new N=1 code give identical request sequences, exit codes, stderr, JSON records, counts, rows and checkpoints (`evidence/WP2_N1_EQUALS_PREMISSION.md`). |
| Checkpoints never lie | (b) random request caps and Ctrl+C interrupts, resumed until done: after every stop each stored 8-K has all its items and every quarter marked done holds all its 8-Ks; the final store equals an uninterrupted serial run. `writer.unit()` atomicity test. |
| Single writer | Workers never touch the store (fetch functions are pure: `fetch_cover_v2`, `fetch_subtype_document`, `fetch_submissions`, `filing_header`); SQLite stays in the main thread. |
| Rate | (c) on the mock with 429, 5xx and reset retries: the gate's own start times never exceed 8 in any rolling second (exact), the server never sees more than 8 arrivals within any 0.95 s window (a 50 ms allowance for the 15.6 ms Windows clock and loopback scheduling) nor more than 6 in flight; every retry passed the gate. Unit test: 32 starts from 8 threads, at most 8 in any second, gaps at least 1/8 s − 30 ms, mean gap at least 1/8 s. |
| Errors | (d) CLI N=1 vs N=3, identical exit code and stderr: 3 x 403 (exit 5; no request after the stop), 418 (unexpected status), persistent resets and timeouts; transient resets, timeouts, 429 and 5xx end in the same store; a 429 pauses every worker for the serial delay; the 5xx outage rule stops at the same document with the same rows. Unit test: the same messages, stats and back-off delays as `VendorHttp` for 9 scripted sequences. |
| Ctrl+C | (e) exit 130, the serial message, under 8 s with a 25 s hanging request, resume equals serial; unit test for a Ctrl+C while the writer waits for `call()`. |

## 6. Known limitations

* On a stop, the written prefix can be shorter than serial's (units fetched ahead are discarded): at most
  `4 x N` fetches (`2 x N` for subtype documents, `16 x N` for 8-K headers), made again on `--resume`. The request counters (`http_*`) can miss responses abandoned in
  flight; `requests_used` (the budget) counts every request started.
* If two different errors happen at once, which one is reported is not deterministic: both stop the run, and the
  message and exit code are those of the error reported (e.g. 5 for a vendor stop, 1 for an unexpected error), so
  they can differ between two such runs. A single error is reported exactly as serial reports it.
* A target repeated in a subtype or cover list can cost one extra request in parallel mode (the cache is
  decided at dispatch time). The selection functions do not produce repeats.
* Classification of subtype documents runs in the writer thread (measured 13-115 ms per synthetic document).
  Python threads share one interpreter lock, so very large documents could bound the rate below 8/s. Part B did
  not run the subtype step live (the approved plan did not include it): its live rate is NOT VERIFIED.
* The cap is per process: never run two SEC-calling processes at once (unchanged owner rule).

## 7. Versioning

`sec-fetch-parallel-v1` names the transport (how requests are made), not a fact version: the stored facts, their
hashes and every fact version stay the same (prompt D5: the data already in the main store stays valid; no
re-fetch). A change of the stored meaning would need a new fact version beside the old one.

## 8. `sec-header-skip-v1`: a filing header that keeps answering 5xx (M10A4)

**Status.** Implemented and tested offline (`tests/research_store/test_m10a4_header_skip.py`). Local only: nothing is
scheduled. It applies to the 8-K step (`--source sec`) at every `--sec-concurrency`, 1 included. Code:
`sec_edgar._QuarterIngest`; the constants are in `sec_edgar.py`.

**Why.** One header answering 502 or 504 through all five back-offs ended the whole run (four owner runs, 2026-12-21
and 2026-12-23), and each of its back-offs paused every worker.

| Step | Rule |
|---|---|
| One header | 2 back-offs (2 s, 4 s), so 3 requests. They delay only the worker that holds the header; every request still passes the gate and the budget. A 5xx with `Retry-After`, a 429, a 403 and a network error pause everyone, as before. |
| Still 5xx | The filing is skipped for now and listed as missing. The run goes on. |
| End of a phase | Up to 5 retry rounds over the missing filings, after waits of 0, 30, 60, 120 and 240 s. No wait starts that would take the quarter's retry rounds past 15 minutes, their requests and back-offs included; a round that has started is finished. Ctrl+C ends a wait at once. |
| Still missing | The run stops: `sec-edgar: HTTP 504 persisted for 2 filing(s) at the end of 2016Q1`, exit 5, resumable. The quarter is not `done` and the next one does not start. |
| Three in a row | Three filings in a row, in input order, that fail are an outage. The third is first tried once more with the full back-off (2 to 32 s, pausing everyone). If it answers, the count starts again; if not, the run stops with `3 documents in a row failed with HTTP 503 (an outage?)`, exit 5. A filing already stored breaks a row. |

**The stored rows are those of a run without errors.** An 8-K/A is linked by looking at the originals already stored
for its CIK and period, and `fact_hash` does not cover the link, so a wrong write order would stay in the store unseen.
Three rules keep the order:

1. *Two phases.* The filings indexed as `8-K` go first. No filing indexed as `8-K/A` is even requested until every
   original of the quarter is stored or answered (404, or a header of another form).
2. *One company, one order.* The phases go by the form in the index, the link by the form in the header, and the two
   can differ. So while a filing of a company is missing, the later filings of that company (and of any co-registrant)
   are fetched but held back, and written in input order once it answers. Links read only the rows of the same CIK, so
   nothing else depends on the order.
3. *One quarter after the other.* A quarter does not start while an earlier one lists a missing filing, also when a
   later `--from` is given (exit 2, with the reason). A quarter that lists missing filings is not closed by an index
   that does not contain them now, or by a `--sample` that leaves their companies out (exit 2).

**403 stays as strict.** The 403s of a header are carried from one try to the next, so three refusals of one URL stop
the run even when 5xx answers and other filings come in between.

**Records.** The quarter's counts and the final line carry `headers_skipped` (filings skipped at least once in this
run), `headers_recovered` (listed as missing, by this run or an earlier one, then answered) and `headers_missing`. A
checkpoint with missing filings also has `missing_accessions`, `skip_rule` and, when there are any, `filings_held`
(rule 2; they are fetched again on a resume). All of it is in the existing `counts` text: no schema change.

**Look-ahead.** Results are handed over in input order, so one header in back-off holds back the writer. The 8-K step
therefore fetches up to 16 x N headers ahead (4 x N before): the other workers stay busy through its 6 seconds. The
cost is at most 16 x N requests made again after a stop, besides those of the filings held back.

**`Retry-After`.** SEC is always given the pause it asks for (at most 300 s each time), also after the last try of a
header, so such answers can make a stop slow. With `Retry-After: 300` on every answer at N = 1, one stuck header stops
the run after about 30 minutes, and a real outage after 70 (25 before M10A4). The four stopped runs do not show whether
SEC sent this header.

**Without any 5xx** the N = 1 request sequence and the stored rows at every N are unchanged. At N > 1 the workers
finish the originals before the first amendment is requested (a pause of about one request a quarter).
