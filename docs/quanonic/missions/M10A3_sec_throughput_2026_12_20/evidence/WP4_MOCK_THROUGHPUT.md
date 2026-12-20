# M10A3 WP4: mock throughput of `sec-fetch-parallel-v1` (ESTIMATE)

Evidence tag: **ESTIMATE / FIXTURE** (ran here, 2026-12-20). The mock's latency is invented; these numbers show the
shape (latency-bound vs cap-bound), **not** the live EDGAR rate, which only Part B measures.

**Command:** `python -m tests.research_store.m10a3_mock_throughput` (repository root, `PYTHONPATH=src`,
`MARKETLENS_TEST_HERMETIC=1`). The M09 8-K step for 3 synthetic quarters (16 CIKs, 209 requests: 3 `master.idx` and
206 headers) against the local mock EDGAR (loopback), with the real `RequestsTransport` per thread, the production
limiter (8 starts per rolling second) and the real back-off sleep. Two latency profiles, uniform:

* `prompt`: 50–400 ms (mission prompt §6 WP4);
* `serial-like`: 200–500 ms (mean 350 ms). At N = 1 it gives 2.78/s, the rate measured live on the serial path
  (~2.8/s, REPORTED in the prompt §1), so it is the closer stand-in for EDGAR.

## Result (final code)

| Profile | N | Requests | Seconds | Requests/s | Max in flight (server) | Max per rolling second (server) |
|---|---|---:|---:|---:|---:|---:|
| prompt | 1 | 209 | 49.27 | 4.24 | 1 | 8 |
| prompt | 2 | 209 | 30.76 | 6.79 | 2 | 8 |
| prompt | 3 | 209 | 27.73 | 7.54 | 3 | 8 |
| prompt | 4 | 209 | 27.56 | 7.58 | 4 | 8 |
| prompt | 6 | 209 | 27.34 | 7.64 | 4 | 8 |
| serial-like | 1 | 209 | 75.06 | 2.78 | 1 | 4 |
| serial-like | 2 | 209 | 40.27 | 5.19 | 2 | 7 |
| serial-like | 3 | 209 | 30.50 | 6.85 | 3 | 8 |
| serial-like | 4 | 209 | 28.38 | 7.37 | 4 | 8 |
| serial-like | 6 | 209 | 28.41 | 7.36 | 5 | 8 |

"Max per rolling second (server)": the most request arrivals within any 0.95 s window (a 50 ms allowance for the
15.6 ms Windows clock and loopback scheduling). The gate's own start times are checked exactly by the tests (never more
than 8 in any 1.0 s window).

**Reading.** At the cap 209 requests take 26.1 s; at N ≥ 3–4 the runs take 27.3–28.4 s. Most of the gap is the
quarter boundary: the step finishes a quarter's headers before it asks for the next `master.idx`, about 0.4–0.5 s per
boundary here. A real quarter holds about 17,400 requests (about 36 min at 8/s), so live that pause is negligible.
With serial-like latency N = 3 is still latency-bound (3 / 0.35 s ≈ 8.6/s minus the parsing and writing time);
N = 4 is the first value at the cap; N = 6 is no faster.

## The first estimate found a pacing defect (fixed before any commit)

The first run of this estimate (same command, 137 requests) stopped at about 6.65/s for every N ≥ 3. The cause was
the gate's smoothing: each start waited for 1/8 s after the previous actual start, and every wait overshot by about
15 ms (the Windows timer and the 15.6 ms monotonic clock), so starts came every ~140 ms (7.5/s at most, measured on
the gate alone). The gate now paces on a theoretical schedule (one slot every 1/8 s; a start may come up to 30 ms
early, so the overshoot does not pile up) and enforces the cap with its own exact window on the high-resolution clock
(at most 8 starts in any 1.0 s), with the process-global limiter kept as a backstop. Gate alone after the fix: 7.95/s,
at most 8 in any 1.0 s window, smallest gap 98 ms.

| Profile (first run, old pacing) | N = 1 | N = 2 | N = 3 | N = 4 | N = 6 |
|---|---:|---:|---:|---:|---:|
| prompt | 4.23 | 6.10 | 6.66 | 6.64 | 6.65 |
| serial-like | 2.77 | 4.93 | 6.20 | 6.65 | 6.61 |

## Projection for the remaining SEC backfill (ESTIMATE, NOT VERIFIED)

Requests from the prompt §1: 8-K ≈ 764,544; `sec-cover-v2` ≈ 67,800; `sec-subtype-docs` ≈ 53,300 (total ≈ 885,644).
Sessions of 6.5 h:

| Rate | Hours | Sessions |
|---|---:|---:|
| 2.8/s (serial, measured live) | ≈ 88 | ≈ 13.5 |
| 7.37/s (mock serial-like, N = 4) | ≈ 33 | ≈ 5.1 |
| 5–8/s (the range until Part B measures) | ≈ 31–49 | ≈ 4.7–7.6 |
