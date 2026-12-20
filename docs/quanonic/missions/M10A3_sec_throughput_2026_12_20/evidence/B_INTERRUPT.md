# M10A3 Part B (B1.2): a Ctrl+C stop in the middle of a live parallel run, then `--resume`

Evidence tag: **VERIFIED** on a live sample, 2026-12-20 (14:55–14:58 UTC), read through the store's own reader. Counts
and durations only.

**Result: PASS.** The parallel run stopped within 0.2 s of the simulated Ctrl+C with exit 130 and the serial message;
every unit it had stored was whole; the resume finished the window; the final rows equal the uninterrupted serial run.

## How the stop was sent

The harness (`<user>\Documents\marketlens\_m10a3_helpers\partB\partB_interrupt.py`, outside the repository) ran the
CLI's `main()` in a child process with `--source sec --from 2019-07-01 --to 2021-06-30 --sample @<the 34 CIKs> --store
m10a3_parallel.db --sec-concurrency 4 --max-requests 900`, Python's default SIGINT handler installed, and a timer that
called `_thread.interrupt_main()` after 40 s: Python's simulated SIGINT, which raises `KeyboardInterrupt` in the main
thread as the default handler does for a console Ctrl+C. The console's own delivery of the signal (a key press in a
PowerShell window) was not exercised live (independent review: NOT VERIFIED; the code path after the
`KeyboardInterrupt` is the same).

## The stop (B1.2)

| Item | Value |
|---|---|
| Exit code | 130 |
| stderr | `STOPPED: interrupted (resumable: run again with --resume)` (the serial message) |
| Final line | `"run": "stopped"`, `"sec_concurrency": 4`, `requests_used` 265, all 2xx |
| Time from the signal to the return of `main()` | 0.17 s (harness clock; the bound with N > 1 is about 6 s) |
| Run record | `stopped`, duration 39 s |
| Where it stopped | in the third of the 8 quarters: 2 quarter scopes `done`, 1 `in-progress` |
| Stored at the stop | 259 8-Ks, 557 items, 83 earnings events |
| Whole units | for each of the 259 accessions, its rows in `rs_filings_8k`, `rs_filing_items` and `rs_earnings_events` equal the serial store's rows for that accession: **0 partial or different** |

## The resume (B1.2r)

`--resume` with the same arguments (N = 4, cap 900): finished, exit 0, 552 requests (all 2xx), 77 s. Requests over the
two runs: 817, against 813 for the uninterrupted serial run: the third quarter's index fetched again and 3 header
fetches discarded by the stop (bound 4·N = 16).

## Final rows

After the resume the parallel store's 8-K tables equal the serial store's (`B_EQUALITY.md`): `rs_filings_8k` 805 rows,
`rs_filing_items` 1,668, `rs_earnings_events` 216, the same SHA-256 digests; the 8 quarter scopes `done` in both.

Not shown live: a Ctrl+C during a 5xx back-off or while a request hangs (offline test (e) covers a request hanging
25 s: exit 130 under 8 s); a Ctrl+C with N = 1 (unchanged code; the serial path can wait for the request in progress,
up to its 60 s timeout, a recorded pre-existing limit).
