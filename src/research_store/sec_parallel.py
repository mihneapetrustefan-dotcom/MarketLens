"""
src/research_store/sec_parallel.py
----------------------------------
M10A3: `sec-fetch-parallel-v1`, bounded-concurrency SEC fetching under ONE global rate cap.

The serial path (M09-M10A2, `--sec-concurrency 1`, the default) makes one request at a time and waits for each
response; it is latency-bound (~2.8 requests/second measured on the main store, well under the 8/s cap). This
module lets a step keep up to N requests in flight (N = 2..6) while everything that is stored stays the same:

* **One gate per run** (`FetchGate`). A request starts only when (1) no back-off pause is running, (2) fewer than
  N requests are in flight, (3) its slot on a smooth schedule of one start every 1/8 s has come, (4) fewer than 8
  requests started in the last second (the gate's own exact window, high-resolution clock), and (5) the
  process-global SEC limiter (`rate_limit.sec_limiter`, the sliding window of the serial path) grants it. Retries
  and back-off re-sends pass the same gate.
* **Global pauses.** A 403, 429, 5xx or network-error back-off pauses EVERY worker for the same delays as the
  serial path (2, 4, 8, 16, 32 s; `Retry-After` honoured up to 300 s). One exception (M10A4, `sec-header-skip-v1`):
  a call made with `local_5xx` waits after a 5xx without `Retry-After` in its own worker only, holding no slot.
* **Global error state** (`ParallelVendorHttp`). The same thresholds and the same messages as `http.VendorHttp`.
  "3 consecutive HTTP 403 refusals" is counted over all workers in completion order; an answer resets the count
  only when its request started after the latest refusal arrived (so a response already in flight cannot hide a
  refusal: at least as strict as serial). Any stop aborts every worker: nothing new starts.
* **One writer.** Workers only fetch and parse (no store access: the SQLite connection stays in the main thread).
  `ParallelFetcher.ordered` hands the results to the step in the SAME order as the serial loop, so the step writes,
  counts and checkpoints exactly as before. On a stop, only the units before the first unfinished one are
  written (the serial prefix); fetched results after it are discarded and fetched again on `--resume`.
* **Ctrl+C.** The main thread waits in short polls (0.2 s), so the interrupt is raised at once; dispatching stops,
  in-flight requests get at most `DRAIN_SECONDS` (5 s) to finish, their results are discarded, and the run ends as
  before: `STOPPED: interrupted (resumable: run again with --resume)`, exit 130 (bounded: well under 30 s).

`--sec-concurrency 1` never creates a gate, a worker or a thread: the serial path runs unchanged (`SerialFetcher`
calls the fetch inline, in the serial order, right before the step writes the unit).
"""

from __future__ import annotations

import collections
import itertools
import queue
import threading
import time
from typing import Callable, Iterable, Optional, Tuple

from src.research_store.http import ServerErrorStop, TransportError, VendorHttp, VendorStop
from src.research_store.rate_limit import BudgetExceeded, RateLimiter, RequestBudget, SEC_MAX_PER_SECOND

TRANSPORT_ID = "sec-fetch-parallel-v1"
SERIAL_TRANSPORT = "serial"
MIN_CONCURRENCY, MAX_CONCURRENCY = 1, 6
#: smooth starts: one every 1/8 s on a theoretical schedule (the sliding window alone would allow a burst of 8)
MIN_START_INTERVAL = 1.0 / SEC_MAX_PER_SECOND
#: a start may come this much before its scheduled time, so the OS timer's overshoot (~15 ms on Windows) does not
#: accumulate into a lower rate; the cap itself is the exact window below, never this schedule
PACING_TOLERANCE = 0.03
#: the gate's own exact cap: at most SEC_MAX_PER_SECOND starts in any rolling WINDOW_SECONDS (high-resolution clock)
WINDOW_SECONDS = 1.0
#: units fetched ahead of the writer, per worker (bounds memory and the requests discarded on a stop)
LOOKAHEAD_PER_WORKER = 4
DOCUMENT_LOOKAHEAD_PER_WORKER = 2     # steps that hand whole documents to the writer (review R3)
#: 8-K headers (small parsed objects): enough for the other workers to stay busy at the full rate while one header
#: goes through its short back-off (M10A4: 2 + 4 s and three answers), because results are handed over in order
HEADER_LOOKAHEAD_PER_WORKER = 16
#: after a stop or Ctrl+C, the longest wait for requests already in flight (their results are discarded)
DRAIN_SECONDS = 5.0
#: every wait in the main thread is a poll of this length, so Ctrl+C is raised at once (also on Windows)
POLL_SECONDS = 0.2
#: the steps that accept --sec-concurrency above 1 (prompt §3, D3); sec-listing-forms is finished on main
PARALLEL_SOURCES = ("sec", "sec-cover-v2", "sec-subtype-docs")


def check_concurrency(value: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not MIN_CONCURRENCY <= value <= MAX_CONCURRENCY:
        raise ValueError(f"--sec-concurrency must be between {MIN_CONCURRENCY} and {MAX_CONCURRENCY}")
    return value


def describe(concurrency: int) -> str:
    """The one-line transport note of `--plan`."""
    if concurrency == 1:
        return ("SEC transport: serial (--sec-concurrency 1, the default): one request at a time, at most 8 "
                "started per rolling second")
    return (f"SEC transport: {TRANSPORT_ID} (--sec-concurrency {concurrency}): at most {concurrency} requests in "
            f"flight, at most 8 started per rolling second, one store writer; accepted by "
            f"{', '.join(PARALLEL_SOURCES)}")


class _Aborted(BaseException):
    """Internal: the run is stopping, so nothing new may start. Never reaches the orchestrator: the consumer raises
    the stop that caused it instead. A BaseException, so no `except Exception` in a fetch function can swallow it."""


# ---------------------------------------------------------------------------- the gate
class FetchGate:
    """Every request start of one run passes here (workers and the main thread alike)."""

    def __init__(self, *, concurrency: int, limiter: RateLimiter, sleep: Optional[Callable[[float], None]] = None,
                 min_interval: float = MIN_START_INTERVAL, clock: Callable[[], float] = time.perf_counter,
                 record_starts: bool = False, max_per_second: int = SEC_MAX_PER_SECOND):
        self.concurrency = check_concurrency(concurrency)
        self.min_interval = float(min_interval)
        self.max_per_second = int(max_per_second)
        self._limiter = limiter
        self._sleep = sleep                    # injected by tests; None = an abortable wait
        self._clock = clock
        self._cond = threading.Condition()
        self._start_lock = threading.Lock()
        self._abort = threading.Event()
        self._abort_reason: Optional[BaseException] = None   # the first stop of the run (M10A3 review R1)
        self._in_flight = 0
        self._pausers = 0
        self._scheduled: Optional[float] = None      # the theoretical time of the next start (smooth pacing)
        self._window = collections.deque()           # start times of the last second (the exact cap)
        self._seq = 0
        self.max_in_flight = 0
        self.pauses = 0
        self.local_waits = 0
        self.starts = [] if record_starts else None

    @property
    def aborted(self) -> bool:
        return self._abort.is_set()

    @property
    def abort_reason(self) -> Optional[BaseException]:
        """The first stop given to `abort` (recorded before any thread can see the abort), or None."""
        with self._cond:
            return self._abort_reason

    def _check(self) -> None:
        if self._abort.is_set():
            raise _Aborted()

    def start(self) -> int:
        """Block until this request may start; returns its start number (1, 2, ...)."""
        with self._cond:
            while True:
                self._check()
                if self._pausers == 0 and self._in_flight < self.concurrency:
                    self._in_flight += 1
                    break
                self._cond.wait(POLL_SECONDS)
        try:
            return self._start_time()
        except BaseException:
            self.finish()
            raise

    def _start_time(self) -> int:
        while not self._start_lock.acquire(timeout=POLL_SECONDS):      # starts are decided one at a time
            self._check()
        try:
            while True:
                self._check()
                with self._cond:
                    if self._pausers:
                        self._cond.wait(POLL_SECONDS)
                        continue
                wait = self._wait(self._clock())
                if wait > 0:
                    self._abort.wait(min(wait, POLL_SECONDS))
                    continue
                self._limiter.acquire()             # the process-global sliding window (waits at most ~1 s)
                with self._cond:
                    if self._pausers:               # a pause began meanwhile: wait it out (the grant is spent)
                        continue
                    now = self._clock()
                    if self._wait(now) > 0:         # the limiter waited past a pause or the clock moved: re-check
                        continue
                    # the schedule advances by one interval per start; a late start resets it (no burst after idle)
                    self._scheduled = max(self._scheduled if self._scheduled is not None else now, now) \
                        + self.min_interval
                    self._window.append(now)
                    while len(self._window) > self.max_per_second:
                        self._window.popleft()
                    self._seq += 1
                    if self.starts is not None:
                        self.starts.append(now)
                    self.max_in_flight = max(self.max_in_flight, self._in_flight)
                    return self._seq
        finally:
            self._start_lock.release()

    def _wait(self, now: float) -> float:
        """Seconds until a start is allowed by the schedule and the exact window (0 or less: now)."""
        wait = 0.0
        if self._scheduled is not None:
            wait = self._scheduled - PACING_TOLERANCE - now
        if len(self._window) >= self.max_per_second:
            wait = max(wait, self._window[0] + WINDOW_SECONDS - now)
        return wait

    def finish(self) -> None:
        with self._cond:
            self._in_flight -= 1
            self._cond.notify_all()

    def current_seq(self) -> int:
        with self._cond:
            return self._seq

    def backoff(self, delay: float) -> None:
        """A back-off of the serial length that pauses EVERY worker (no request starts until it ends)."""
        with self._cond:
            self._pausers += 1
            self.pauses += 1
        try:
            self._delay(delay)
        finally:
            with self._cond:
                self._pausers -= 1
                self._cond.notify_all()
        self._check()

    def wait_locally(self, delay: float) -> None:
        """A back-off of the calling worker only: the others go on starting requests (M10A4, `sec-header-skip-v1`).
        The caller holds no slot here, and its next request passes `start()` like any other."""
        with self._cond:
            self.local_waits += 1
        self._delay(delay)
        self._check()

    def _delay(self, delay: float) -> None:
        """Wait `delay` seconds, or until the run is stopping."""
        if self._sleep is not None:
            self._sleep(delay)
            return
        deadline = self._clock() + delay
        while not self._abort.is_set():
            left = deadline - self._clock()
            if left <= 0:
                break
            self._abort.wait(min(left, POLL_SECONDS))

    def abort(self, reason: Optional[BaseException] = None) -> None:
        """Nothing new starts from now on. `reason`, the stop that caused it, is recorded first (only the first one
        is kept), so a worker that sees the abort can never be reported before the stop itself (review R1)."""
        with self._cond:
            if reason is not None and self._abort_reason is None:
                self._abort_reason = reason
        self._abort.set()
        with self._cond:
            self._cond.notify_all()


# ---------------------------------------------------------------------------- the HTTP layer
class ParallelVendorHttp(VendorHttp):
    """`VendorHttp` for several threads: the same retries, thresholds and messages; starts and back-offs go through
    the run's `FetchGate`; the counters are shared and locked."""

    def __init__(self, vendor: str, *, gate: FetchGate, transport, limiter: RateLimiter, budget: RequestBudget,
                 headers_factory: Callable[[], dict], max_consecutive_refusals: int = 3, attempts: int = 5):
        super().__init__(vendor, transport=transport, limiter=limiter, budget=budget,
                         headers_factory=headers_factory, max_consecutive_refusals=max_consecutive_refusals,
                         attempts=attempts)
        self.gate = gate
        self._lock = threading.Lock()
        self._refusal_mark = 0

    def _count(self, key: str) -> None:
        with self._lock:
            self.stats[key] = self.stats.get(key, 0) + 1

    def _refused(self) -> int:
        with self._lock:
            self._consecutive_403 += 1
            self._refusal_mark = self.gate.current_seq()
            return self._consecutive_403

    def _answered(self, seq: int) -> None:
        with self._lock:
            if seq > self._refusal_mark:          # started after the latest refusal arrived
                self._consecutive_403 = 0

    def _stop(self, stop: VendorStop) -> VendorStop:
        """A stop of the whole run: recorded as the run's stop, nothing new starts from now on (every worker), then
        the caller raises it."""
        self.gate.abort(stop)
        return stop

    def get(self, url: str, params: Optional[dict] = None, *, ok_statuses=(200,),
            attempts_5xx: Optional[int] = None, local_5xx: bool = False):
        limit_5xx = len(self._delays) if attempts_5xx is None else max(0, min(attempts_5xx, len(self._delays)))
        attempt = 0
        # this call's 403s in a row: the serial count when one URL is refused (review R2), with those carried from an
        # earlier `local_5xx` call of the same URL (M10A4)
        with self._lock:
            own_refusals = self._carried_403.pop(url, 0)
        while True:
            seq = self.gate.start()
            try:
                self.budget.charge()          # raises BudgetExceeded before any request over the cap
            except BaseException:             # BudgetExceeded, or a Ctrl+C here: the slot is given back (review R9)
                self.gate.finish()
                raise
            try:
                resp = self.transport.get(url, self._headers_factory(), params)
            except TransportError as exc:
                self.gate.finish()
                self._count("network-error")
                if attempt >= len(self._delays):
                    raise self._stop(VendorStop(self.vendor, f"network errors persisted ({exc})")) from None
                self.gate.backoff(self._delays[attempt])
                attempt += 1
                continue
            except BaseException:
                self.gate.finish()
                raise
            self.gate.finish()
            status = resp.status
            self._count(f"{status // 100}xx" if status not in (403, 404, 429) else str(status))
            if status in ok_statuses or status == 404:
                self._answered(seq)
                return resp
            if status == 403:
                own_refusals += 1
                # the shared count (refusals in completion order, all workers), or this call's own retries: serial
                # retries the same URL, so 3 refusals of one URL always stop it, whatever other URLs answer
                if self._refused() >= self.max_consecutive_refusals or own_refusals >= self.max_consecutive_refusals:
                    # the serial text (serial stops exactly at the threshold; a refusal already in flight may
                    # push the shared count past it, which changes nothing in the message or the exit code)
                    raise self._stop(VendorStop(self.vendor, f"{self.max_consecutive_refusals} consecutive HTTP "
                                                             f"403 refusals"))
            elif status == 429 or status >= 500:
                pass
            else:
                raise self._stop(VendorStop(self.vendor, f"unexpected HTTP status {status}"))
            retry_after = resp.headers.get("retry-after")
            if status >= 500 and attempt >= limit_5xx:
                if local_5xx:
                    if own_refusals:
                        with self._lock:
                            self._carried_403[url] = own_refusals
                    if retry_after:                    # the server asked for a pause: every worker takes it
                        self.gate.backoff(self._delay(attempt, retry_after))
                # a step may skip this document (`server-error-skip-v1`): not a stop of the run by itself
                raise ServerErrorStop(self.vendor, f"HTTP {status} persisted after {attempt} back-offs", status)
            if attempt >= len(self._delays):
                raise self._stop(VendorStop(self.vendor, f"HTTP {status} persisted after {attempt} back-offs"))
            if local_5xx and status >= 500 and not retry_after:
                self.gate.wait_locally(self._delay(attempt, None))
            else:
                self.gate.backoff(self._delay(attempt, retry_after))
            attempt += 1


class ThreadLocalTransport:
    """One transport per thread (so one keep-alive `requests.Session` per worker: a Session is not thread-safe)."""

    def __init__(self, factory: Callable[[], object]):
        self._factory = factory
        self._local = threading.local()

    def get(self, url: str, headers: dict, params: Optional[dict] = None):
        transport = getattr(self._local, "transport", None)
        if transport is None:
            transport = self._local.transport = self._factory()
        return transport.get(url, headers, params)


# ---------------------------------------------------------------------------- ordered hand-off to the writer
class _Slot:
    __slots__ = ("_done", "value", "error", "aborted")

    def __init__(self):
        self._done = threading.Event()
        self.value = None
        self.error: Optional[BaseException] = None
        self.aborted = False

    def set_value(self, value) -> None:
        self.value = value
        self._done.set()

    def set_error(self, error: BaseException) -> None:
        self.error = error
        self._done.set()

    def set_aborted(self) -> None:
        self.aborted = True
        self._done.set()

    def wait(self) -> None:
        while not self._done.wait(POLL_SECONDS):      # a short poll: Ctrl+C is raised at once
            pass


class _Run:
    """Iterable of (unit, fetched) in input order, and a context manager that ends the run on exit."""

    def __init__(self, generator):
        self._gen = generator

    def __iter__(self):
        return self._gen

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._gen.close()
        return False


class SerialFetcher:
    """`--sec-concurrency 1`: the fetch runs inline, unit by unit, exactly where the serial loop made it."""
    concurrency = 1
    transport_id = SERIAL_TRANSPORT

    def ordered(self, units: Iterable[Tuple[object, bool]], fetch: Callable[[object], object], *,
                lookahead_per_worker: Optional[int] = None) -> _Run:
        def run():
            for unit, need in units:
                yield unit, (fetch(unit) if need else None)
        return _Run(run())

    def call(self, fetch: Callable[[], object]):
        """One request outside a unit list (e.g. a quarter's master.idx): inline, as before."""
        return fetch()

    def close(self) -> None:
        return None


SERIAL_FETCHER = SerialFetcher()


class ParallelFetcher:
    """N worker threads that fetch units ahead of the single writer and hand them over in input order."""
    transport_id = TRANSPORT_ID

    def __init__(self, gate: FetchGate, *, lookahead: Optional[int] = None, drain_seconds: float = DRAIN_SECONDS):
        self.gate = gate
        self.concurrency = gate.concurrency
        self.lookahead = lookahead or LOOKAHEAD_PER_WORKER * self.concurrency
        self._lookahead_cap = lookahead               # given explicitly: also the cap of a per-call look-ahead
        self.drain_seconds = drain_seconds
        # (priority, number, fetch, unit, slot): a single `call` goes before the units queued ahead of the writer
        self._tasks: "queue.PriorityQueue" = queue.PriorityQueue()
        self._numbers = itertools.count()
        self._lock = threading.Lock()
        self._busy = 0
        self._primary: Optional[BaseException] = None
        self._threads = []
        self._closed = False

    def _ensure_started(self) -> None:
        if self._closed:
            raise RuntimeError("the SEC fetch pool of this run is closed")
        if not self._threads:
            for i in range(self.concurrency):
                thread = threading.Thread(target=self._work, name=f"sec-fetch-{i + 1}", daemon=True)
                thread.start()
                self._threads.append(thread)

    def _put(self, priority: int, fetch=None, unit=None, slot=None) -> None:
        self._tasks.put((priority, next(self._numbers), fetch, unit, slot))

    def _work(self) -> None:
        while True:
            _priority, _number, fetch, unit, slot = self._tasks.get()
            if slot is None:
                return
            with self._lock:
                self._busy += 1
            try:
                if self.gate.aborted:
                    slot.set_aborted()
                    continue
                try:
                    value = fetch(unit)
                except _Aborted:
                    slot.set_aborted()
                except BaseException as exc:          # raised by the writer in its turn (the serial prefix first)
                    with self._lock:
                        first = self._primary is None
                        if first:
                            self._primary = exc
                    self.gate.abort(exc)              # every worker stops: nothing new starts
                    if first:
                        slot.set_error(exc)
                    else:                             # a consequence of the first stop: the writer reports that one
                        slot.set_aborted()
                else:
                    slot.set_value(value)
            finally:
                with self._lock:
                    self._busy -= 1

    def _result(self, slot: _Slot):
        slot.wait()
        if slot.error is not None:
            raise slot.error
        if slot.aborted:
            # the stop that aborted the run: recorded by the gate before any worker could see the abort (a
            # `ParallelVendorHttp` stop), or by the worker that failed (review R1: never a generic error instead)
            primary = self._primary if self._primary is not None else self.gate.abort_reason
            raise primary if primary is not None else RuntimeError("the SEC fetch pool was stopped")
        return slot.value

    def call(self, fetch: Callable[[], object]):
        """One request outside a unit list (a quarter's master.idx, a repeated target), made by a worker while this
        (the writer) thread waits in short polls, so Ctrl+C stays prompt here too. Its error is raised here. Inside
        an `ordered` run it is the next task a worker takes (before the units queued ahead of the writer)."""
        self._ensure_started()
        slot = _Slot()
        self._put(0, lambda _unit: fetch(), None, slot)
        try:
            return self._result(slot)
        except BaseException:
            if not slot._done.is_set():        # interrupted while the worker is still on it
                self.abort_and_drain()
            raise

    def ordered(self, units: Iterable[Tuple[object, bool]], fetch: Callable[[object], object], *,
                lookahead_per_worker: Optional[int] = None) -> _Run:
        """`units` yields (unit, needs_fetch); it is read in the calling (writer) thread, at most `lookahead` fetches
        ahead of the writer (`lookahead_per_worker` x N for this call, never more than a look-ahead given to the
        pool itself). Yields (unit, fetched or None) in input order; a unit's fetch error is raised in its turn."""
        self._ensure_started()
        limit = self.lookahead if lookahead_per_worker is None else max(1, lookahead_per_worker * self.concurrency)
        if self._lookahead_cap is not None:
            limit = min(limit, self._lookahead_cap)
        return _Run(self._run(iter(units), fetch, limit))

    def _run(self, units, fetch, limit):
        pending = collections.deque()
        fetching = 0
        exhausted = False
        try:
            while True:
                while not exhausted and fetching < limit:
                    try:
                        unit, need = next(units)
                    except StopIteration:
                        exhausted = True
                        break
                    except Exception as exc:          # an input error is raised in its turn, after the units before it
                        slot = _Slot()
                        slot.set_error(exc)
                        pending.append((None, slot))
                        fetching += 1
                        exhausted = True
                        break
                    if need:
                        slot = _Slot()
                        self._put(1, fetch, unit, slot)
                        pending.append((unit, slot))
                        fetching += 1
                    else:
                        pending.append((unit, None))
                if not pending:
                    return
                unit, slot = pending[0]
                if slot is None:
                    pending.popleft()
                    yield unit, None
                    continue
                value = self._result(slot)             # may raise: the run stops here (the prefix is written)
                pending.popleft()
                fetching -= 1
                yield unit, value
        finally:
            if pending:
                self.abort_and_drain()

    def abort_and_drain(self) -> None:
        """Stop the run: nothing new starts, requests in flight get at most `drain_seconds`, the pool closes. Once
        only: a `call` interrupted inside an `ordered` run must not wait for the same requests twice."""
        if self._closed:
            return
        self.gate.abort()
        deadline = time.monotonic() + self.drain_seconds
        while time.monotonic() < deadline:
            with self._lock:
                if self._busy == 0:
                    break
            time.sleep(0.05)
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.gate.abort()
        for _ in self._threads:
            self._put(2)                        # after every queued task (each is answered as aborted)


def fetcher_of(client) -> object:
    """The client's fetcher (`SERIAL_FETCHER` for any client without one)."""
    return getattr(client, "fetcher", None) or SERIAL_FETCHER


__all__ = ["TRANSPORT_ID", "SERIAL_TRANSPORT", "MIN_CONCURRENCY", "MAX_CONCURRENCY", "MIN_START_INTERVAL",
           "PACING_TOLERANCE", "WINDOW_SECONDS", "LOOKAHEAD_PER_WORKER", "DOCUMENT_LOOKAHEAD_PER_WORKER",
           "HEADER_LOOKAHEAD_PER_WORKER", "DRAIN_SECONDS", "POLL_SECONDS", "PARALLEL_SOURCES", "check_concurrency",
           "describe", "FetchGate", "ParallelVendorHttp", "ThreadLocalTransport", "SerialFetcher", "SERIAL_FETCHER",
           "ParallelFetcher", "fetcher_of"]
