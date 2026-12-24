"""
M10A3 WP4: `sec-fetch-parallel-v1` (src/research_store/sec_parallel.py) and `--sec-concurrency`, offline.

Every response comes from a synthetic local mock EDGAR (`mock_edgar`, loopback only, injected latency and faults)
or from the fake transport of the M09 tests; the secrets are the tests' fake placeholders; the stores are synthetic
files in temporary folders. Mission prompt §6 WP4 tests:

  (a) equality: serial (N=1) vs parallel (N=3, 6): identical canonical rows (and checkpoints) for each step;
  (b) resume after random interrupts: the final store equals an uninterrupted run; no unit is ever half-written;
  (c) rate: never more than 8 starts in any rolling second and never more than 6 in flight, retries included;
  (d) errors: 403 x3 stops every worker (exit 5, same message), 429 pauses every worker, the 5xx outage rule,
      unexpected statuses, connection resets and timeouts: the same messages and exit codes as serial;
  (e) Ctrl+C: stops within the bound, exit 130, resumable;
  (f) N=1 reproduces the serial request sequence and starts no thread;
  (g) refusals: the flag outside its three steps or range; the existing seal/guard/refusal tests run unchanged.
"""

import _thread
import io
import json
import os
import random
import shutil
import signal
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts import research_backfill as cli
from src.research_store import location, sec_parallel, store_digest
from src.research_store.cover_v2 import ingest_cover_facts_v2
from src.research_store.http import HttpResponse, ServerErrorStop, TransportError, VendorHttp, VendorStop
from src.research_store.rate_limit import BudgetExceeded, RateLimiter, RequestBudget
from src.research_store.reader import ResearchStoreReader
from src.research_store.sec_edgar import SecEdgarClient, ingest_quarter, parse_master_index, quarter_index_path
from src.research_store.subtypes import ingest_subtype_documents
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import FAKE_CONTACT, FakeTransport, TempDir, fake_sec_contact, ok_text
from tests.research_store.m10a3_worlds import (FETCHED, cover_store_world, cover_targets_world, eight_k_world,
                                               seed_cover_store, subtype_world)
from tests.research_store.mock_edgar import Fault, MockEdgar, MockEdgarTransport, max_in_window

QUARTERS = [(2019, 3), (2019, 4)]
FROM, TO = "2019-07-01", "2019-12-31"
UA = f"Quanonic research {FAKE_CONTACT}"


def fast_sleep(_seconds):            # back-offs in tests: the pause logic runs, the minutes do not
    time.sleep(0.005)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        workspace = self.tmp.join("workspace")                    # empty: no _secrets in it
        os.makedirs(workspace)
        patcher = mock.patch.dict(os.environ, {location.WORKSPACE_ENV: workspace})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.threads_before = set(threading.enumerate())     # thread objects: pool names are reused (review R8)

    def store(self, name):
        return self.tmp.join("stores", name, "research.db")

    def client(self, server, n, *, budget=None, sleep=fast_sleep, fast=False, timeout=2.0):
        limiter = RateLimiter(1000, 1.0) if fast else RateLimiter(8, 1.0)
        client = SecEdgarClient(transport=MockEdgarTransport(server, timeout=timeout),
                                budget=budget or RequestBudget("sec", None), contact=fake_sec_contact(),
                                limiter=limiter, sleep=sleep, concurrency=n)
        if fast and n > 1:                          # equality tests: no pacing (the rate tests keep it)
            client.http.gate.min_interval = 0.0
            client.http.gate.max_per_second = 100000
        self.addCleanup(client.close)
        return client

    @staticmethod
    def digests(path):
        with ResearchStoreReader(path) as reader:
            return store_digest.table_digests(reader)

    @staticmethod
    def checkpoints(path):
        with ResearchStoreReader(path) as reader:
            return store_digest.checkpoint_sequence(reader)

    def run_cli(self, argv, transport, *, sleep=fast_sleep, limiter=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv, transport=transport, sec_contact=fake_sec_contact(), sleep=sleep,
                            sec_limiter=limiter or RateLimiter(8, 1.0))
        return code, out.getvalue(), err.getvalue()

    @staticmethod
    def records(out):
        return [json.loads(line) for line in out.splitlines() if line.startswith("{")]

    def sec_argv(self, store, n, *extra):
        ciks = ",".join(f"CIK:{int(c)}" for c in eight_k_world(QUARTERS)["ciks"])
        return ["--source", "sec", "--from", FROM, "--to", TO, "--sample", ciks, "--store", store,
                "--sec-concurrency", str(n), *extra]


# ============================================================================ the gate, the HTTP layer, the fetcher
class ScriptedTransport:
    """Thread-safe: answers from a shared script (statuses or exceptions), then 200."""

    def __init__(self, script, delay=0.0):
        self.script = list(script)
        self.delay = delay
        self.lock = threading.Lock()
        self.calls = 0

    def get(self, url, headers, params=None):
        with self.lock:
            self.calls += 1
            item = self.script.pop(0) if self.script else 200
        if self.delay:
            time.sleep(self.delay)
        if isinstance(item, Exception):
            raise item
        status, retry_after = item if isinstance(item, tuple) else (item, None)
        return HttpResponse(status, b"x", {"retry-after": retry_after} if retry_after else {})


def _serial_http(transport, budget=None, slept=None):
    return VendorHttp("sec-edgar", transport=transport, limiter=RateLimiter(1000, 1.0),
                      budget=budget or RequestBudget("sec", None), headers_factory=lambda: {"User-Agent": "t"},
                      sleep=(slept.append if slept is not None else lambda s: None))


def _parallel_http(transport, n=3, budget=None, slept=None, min_interval=0.0, limiter=None):
    gate = sec_parallel.FetchGate(concurrency=n, limiter=limiter or RateLimiter(1000, 1.0),
                                  sleep=(slept.append if slept is not None else lambda s: None),
                                  min_interval=min_interval, record_starts=True)
    return sec_parallel.ParallelVendorHttp("sec-edgar", gate=gate, transport=transport,
                                           limiter=gate._limiter, budget=budget or RequestBudget("sec", None),
                                           headers_factory=lambda: {"User-Agent": "t"})


class TestGateAndHttp(unittest.TestCase):
    def test_concurrency_bounds(self):
        for good in range(1, 7):
            self.assertEqual(sec_parallel.check_concurrency(good), good)
        for bad in (0, 7, -1, True, "3", 2.0):
            with self.subTest(bad), self.assertRaises(ValueError):
                sec_parallel.check_concurrency(bad)
        self.assertEqual(sec_parallel.PARALLEL_SOURCES, ("sec", "sec-cover-v2", "sec-subtype-docs"))
        self.assertEqual(sec_parallel.TRANSPORT_ID, "sec-fetch-parallel-v1")

    def test_the_same_messages_stats_and_delays_as_serial(self):
        scripts = {
            "403 x3": ([403, 403, 403], None),
            "429 then 200": ([(429, "7"), 200], None),
            "403 twice then 200": ([403, 403, 200], None),
            "503 persists": ([503] * 6, None),
            "503 one back-off": ([503, 503], 1),
            "418": ([418], None),
            "429 persists": ([429] * 6, None),
            "network errors persist": ([TransportError("ConnectionError")] * 6, None),
            "network error then 200": ([TransportError("ReadTimeout"), 200], None),
        }
        for name, (script, attempts_5xx) in scripts.items():
            with self.subTest(name):
                outcomes = []
                for make in (_serial_http, _parallel_http):
                    slept = []
                    http = make(ScriptedTransport(script), slept=slept)
                    try:
                        resp = http.get("https://www.sec.gov/x", attempts_5xx=attempts_5xx)
                        outcome = ("ok", resp.status)
                    except VendorStop as exc:
                        outcome = (type(exc).__name__, str(exc))
                    outcomes.append((outcome, dict(http.stats), slept))
                self.assertEqual(outcomes[0], outcomes[1])

    def test_budget_is_charged_before_the_request(self):
        transport = ScriptedTransport([])
        http = _parallel_http(transport, budget=RequestBudget("sec", 2))
        http.get("https://www.sec.gov/a")
        http.get("https://www.sec.gov/b")
        with self.assertRaises(BudgetExceeded):
            http.get("https://www.sec.gov/c")
        self.assertEqual(transport.calls, 2)
        self.assertEqual(http.gate._in_flight, 0)

    def test_refusals_are_global_and_an_answer_in_flight_does_not_hide_them(self):
        # three workers: two refusals arrive while a third request (started BEFORE them) is still in flight and
        # then answers 200; that answer must not reset the count, so the next refusal stops the run (serial: the
        # same three refusals in a row stop it)
        http = _parallel_http(ScriptedTransport([]))
        seq_early = http.gate.start()
        http.gate.finish()
        for _ in range(2):
            self.assertLess(http._refused(), 3)
        http._answered(seq_early)                  # an answer to the request started before the refusals
        self.assertEqual(http._consecutive_403, 2)
        seq_late = http.gate.start()
        http.gate.finish()
        http._answered(seq_late)                   # started after the latest refusal: resets, as in serial
        self.assertEqual(http._consecutive_403, 0)

    def test_concurrent_refusals_stop_with_the_serial_message(self):
        http = _parallel_http(ScriptedTransport([403] * 50, delay=0.01), n=6)
        errors, aborted = [], []

        def worker():
            try:
                http.get("https://www.sec.gov/x")
            except VendorStop as exc:
                errors.append(str(exc))
            except BaseException as exc:          # the gate's internal abort, after the stop
                aborted.append(type(exc).__name__)

        threads = [threading.Thread(target=worker) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertTrue(errors)
        self.assertEqual(set(errors), {"sec-edgar: 3 consecutive HTTP 403 refusals"})   # the serial text only
        self.assertEqual(set(aborted) - {"_Aborted"}, set())
        self.assertTrue(http.gate.aborted)                                            # nothing new starts

    def test_rate_and_in_flight_under_load(self):
        gate = sec_parallel.FetchGate(concurrency=6, limiter=RateLimiter(8, 1.0), record_starts=True)
        rng = random.Random(3)
        busy, peak, lock = [0], [0], threading.Lock()

        def worker():
            for _ in range(4):
                gate.start()
                with lock:
                    busy[0] += 1
                    peak[0] = max(peak[0], busy[0])
                time.sleep(rng.uniform(0.05, 0.4))
                with lock:
                    busy[0] -= 1
                gate.finish()

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(len(gate.starts), 32)
        self.assertLessEqual(max_in_window(gate.starts, 1.0), 8)
        gaps = [b - a for a, b in zip(gate.starts, gate.starts[1:])]
        self.assertGreaterEqual(min(gaps), sec_parallel.MIN_START_INTERVAL - sec_parallel.PACING_TOLERANCE - 2e-3)
        mean = (gate.starts[-1] - gate.starts[0]) / (len(gate.starts) - 1)
        self.assertGreaterEqual(mean, sec_parallel.MIN_START_INTERVAL - 1e-3)            # smooth, on average 8/s
        self.assertLessEqual(peak[0], 6)
        self.assertLessEqual(gate.max_in_flight, 6)

    def test_a_backoff_pauses_every_worker(self):
        gate = sec_parallel.FetchGate(concurrency=4, limiter=RateLimiter(1000, 1.0), min_interval=0.0,
                                      record_starts=True)
        started = threading.Event()

        def pauser():
            started.set()
            gate.backoff(0.6)                     # a real (abortable) wait

        t = threading.Thread(target=pauser)
        t.start()
        started.wait(2)
        time.sleep(0.05)
        begin = time.monotonic()
        gate.start()
        gate.finish()
        waited = time.monotonic() - begin
        t.join(5)
        self.assertGreaterEqual(waited, 0.45)     # the start waited for the pause of another worker

    def test_abort_wakes_a_pause_and_refuses_new_starts(self):
        gate = sec_parallel.FetchGate(concurrency=2, limiter=RateLimiter(1000, 1.0), min_interval=0.0)
        outcome = []

        def pauser():
            try:
                gate.backoff(60.0)
            except BaseException as exc:          # the internal abort signal
                outcome.append(type(exc).__name__)

        t = threading.Thread(target=pauser)
        t.start()
        time.sleep(0.1)
        begin = time.monotonic()
        gate.abort()
        t.join(5)
        self.assertLess(time.monotonic() - begin, 1.0)
        self.assertEqual(outcome, ["_Aborted"])
        with self.assertRaises(BaseException):
            gate.start()

    def test_ordered_fetcher_keeps_the_input_order_and_the_prefix(self):
        gate = sec_parallel.FetchGate(concurrency=4, limiter=RateLimiter(1000, 1.0), min_interval=0.0)
        pool = sec_parallel.ParallelFetcher(gate, lookahead=6)
        self.addCleanup(pool.close)
        rng = random.Random(5)
        delays = {i: rng.uniform(0.0, 0.05) for i in range(40)}
        dispatched, consumed, live, peak, lock = [], [], [0], [0], threading.Lock()

        def fetch(i):
            with lock:
                live[0] += 1
                peak[0] = max(peak[0], live[0])
            time.sleep(delays[i])
            with lock:
                live[0] -= 1
            if i == 25:
                raise ValueError("unit 25 is broken")
            return i * 10

        def units():
            for i in range(40):
                dispatched.append(i)
                yield i, i % 7 != 0                # every 7th unit needs no fetch

        with self.assertRaises(ValueError):
            with pool.ordered(units(), fetch) as fetched:
                for unit, value in fetched:
                    consumed.append(unit)
                    self.assertEqual(value, None if unit % 7 == 0 else unit * 10)
        self.assertEqual(consumed, list(range(25)))                 # the serial prefix, nothing after the error
        self.assertLessEqual(peak[0], 4)
        self.assertLessEqual(len(dispatched) - len(consumed), 6 + 6)  # at most `lookahead` fetches ahead

    def test_an_input_error_is_raised_in_its_turn(self):
        gate = sec_parallel.FetchGate(concurrency=2, limiter=RateLimiter(1000, 1.0), min_interval=0.0)
        pool = sec_parallel.ParallelFetcher(gate)
        self.addCleanup(pool.close)

        def units():
            yield 1, True
            yield 2, True
            raise KeyError("the input broke after unit 2")

        consumed = []
        with self.assertRaises(KeyError):
            with pool.ordered(units(), lambda i: i) as fetched:
                for unit, value in fetched:
                    consumed.append((unit, value))
        self.assertEqual(consumed, [(1, 1), (2, 2)])

    def test_a_single_call_runs_on_a_worker_and_raises_its_error_in_the_writer(self):
        gate = sec_parallel.FetchGate(concurrency=2, limiter=RateLimiter(1000, 1.0), min_interval=0.0)
        pool = sec_parallel.ParallelFetcher(gate, drain_seconds=1.0)
        self.addCleanup(pool.close)
        self.assertTrue(pool.call(lambda: threading.current_thread().name).startswith("sec-fetch-"))
        here = threading.current_thread().name
        self.assertEqual(sec_parallel.SERIAL_FETCHER.call(lambda: threading.current_thread().name), here)

        def broken():
            raise KeyError("the master index broke")

        with self.assertRaises(KeyError):
            pool.call(broken)
        self.assertTrue(gate.aborted)                 # a stop: nothing new starts

    def test_ctrl_c_while_the_writer_waits_for_a_call_is_bounded(self):
        gate = sec_parallel.FetchGate(concurrency=2, limiter=RateLimiter(1000, 1.0), min_interval=0.0)
        pool = sec_parallel.ParallelFetcher(gate, drain_seconds=1.0)
        self.addCleanup(pool.close)
        begin = time.monotonic()
        with self.assertRaises(KeyboardInterrupt):
            with Interrupter(0.3):
                pool.call(lambda: time.sleep(20))        # a request that would hang far past the bound
        self.assertLess(time.monotonic() - begin, 0.3 + sec_parallel.POLL_SECONDS + 1.0 + 1.0)
        self.assertTrue(gate.aborted)

    def test_the_serial_fetcher_fetches_inline_just_before_the_writer(self):
        events = []

        def units():
            for i in range(3):
                events.append(("dispatch", i))
                yield i, True

        def fetch(i):
            events.append(("fetch", i))
            return i

        with sec_parallel.SERIAL_FETCHER.ordered(units(), fetch) as fetched:
            for unit, _value in fetched:
                events.append(("write", unit))
        self.assertEqual(events, [(kind, i) for i in range(3) for kind in ("dispatch", "fetch", "write")])

    def test_the_writer_unit_is_all_or_nothing(self):
        tmp = TempDir()
        self.addCleanup(tmp.cleanup)
        workspace = tmp.join("ws")
        os.makedirs(workspace)
        with mock.patch.dict(os.environ, {location.WORKSPACE_ENV: workspace}):
            path = tmp.join("s", "research.db")
            with ResearchStoreWriter(path) as writer:
                with self.assertRaises(KeyboardInterrupt):
                    with writer.unit():
                        writer.add_filing_8k(accession="0002000001-19-000001", cik="0002000001", form="8-K",
                                             filed_date="2019-07-05", acceptance_datetime="2019-07-05T11:30:00Z",
                                             fetched_at=FETCHED)
                        raise KeyboardInterrupt        # Ctrl+C in the middle of a unit
                self.assertFalse(writer.has_filing("0002000001-19-000001"))
                with writer.unit():
                    writer.add_filing_8k(accession="0002000001-19-000002", cik="0002000001", form="8-K",
                                         filed_date="2019-07-06", acceptance_datetime="2019-07-06T11:30:00Z",
                                         fetched_at=FETCHED)
                writer.commit()
            with ResearchStoreReader(path) as reader:
                self.assertEqual(reader.counts()["rs_filings_8k"], 1)


# ============================================================================ (a) equality
class TestEquality(Case):
    def run_8k(self, n, latency=(0.05, 0.4)):
        world = eight_k_world(QUARTERS)
        slow = world["slow_paths"]
        path = self.store(f"8k_n{n}")
        with MockEdgar(world["routes"], latency=latency, latency_for=lambda p: 0.6 if p in slow else None) as server:
            client = self.client(server, n)
            with ResearchStoreWriter(path) as writer:
                for year, quarter in QUARTERS:
                    ingest_quarter(client, writer, year=year, quarter=quarter, run_id=f"n{n}", fetched_at=FETCHED)
            client.close()
            agents = set(server.user_agents)
        return path, agents

    def test_a_8k_step_serial_and_parallel_store_the_same_rows(self):
        base, agents = self.run_8k(1)
        self.assertEqual(agents, {UA})                                   # the User-Agent is unchanged
        for n in (3, 6):
            with self.subTest(n=n):
                path, agents = self.run_8k(n)
                self.assertEqual(agents, {UA})
                self.assertEqual(self.digests(path), self.digests(base))
                self.assertEqual(self.checkpoints(path), self.checkpoints(base))
        with ResearchStoreReader(base) as reader:
            links = {r[0] for r in reader.conn.execute(
                "SELECT amendment_link FROM rs_filings_8k WHERE form = '8-K/A'")}
            counts = reader.counts()
        self.assertEqual(links, {"linked:same-cik-same-period-v1"})     # the slow originals were written first
        self.assertGreater(counts["rs_filing_items"], counts["rs_filings_8k"])

    def run_cover(self, n):
        world = cover_targets_world()
        path = self.store(f"cover_n{n}")
        with MockEdgar(world["routes"], latency=(0.01, 0.08)) as server:
            for inst_path, times in world["faults_503"].items():
                server.fail(inst_path, *[Fault.status_(503)] * times)
            client = self.client(server, n, fast=True)
            with ResearchStoreWriter(path) as writer:
                counts = ingest_cover_facts_v2(client, writer, targets=world["targets"], run_id=f"n{n}",
                                               fetched_at=FETCHED)
        return path, counts

    def test_a_cover_step_serial_and_parallel_store_the_same_rows(self):
        base, counts = self.run_cover(1)
        self.assertEqual((counts["instance_404"] > 0, counts["instance_refused"] > 0, counts["instance_5xx"] > 0,
                          counts["no_primary_document"], counts["ixbrl-primary"] > 0), (True, True, True, 1, True))
        for n in (3, 6):
            with self.subTest(n=n):
                path, other = self.run_cover(n)
                self.assertEqual(other, counts)
                self.assertEqual(self.digests(path), self.digests(base))
                self.assertEqual(self.checkpoints(path), self.checkpoints(base))

    def run_cover_store(self, n):
        from src.research_store import backfill_v3
        world = cover_store_world()
        path = self.store(f"coverstore_n{n}")
        with ResearchStoreWriter(path) as writer:
            seed_cover_store(writer, world)
        records = []
        with MockEdgar(world["routes"], latency=(0.01, 0.08)) as server:
            client = self.client(server, n, fast=True)
            with ResearchStoreWriter(path) as writer:
                counts = backfill_v3.cover_v2(client, writer, end="2025-11-30", run_id=f"n{n}", emit=records.append)
        return path, counts, records

    def test_a_cover_v2_with_submissions_first_serial_and_parallel_store_the_same_rows(self):
        base, counts, records = self.run_cover_store(1)
        self.assertEqual(counts["submissions_requests"], 2)              # two CIKs without L2 rows
        self.assertTrue(any(r.get("step") == "submissions-for-covers" for r in records))
        for n in (3, 6):
            with self.subTest(n=n):
                path, other, _ = self.run_cover_store(n)
                self.assertEqual(other, counts)
                self.assertEqual(self.digests(path), self.digests(base))
                self.assertEqual(self.checkpoints(path), self.checkpoints(base))

    def run_subtypes(self, n, prestored=False):
        world = subtype_world()
        path = self.store(f"sub_n{n}_{int(prestored)}")
        with MockEdgar(world["routes"], latency=(0.01, 0.08)) as server:
            client = self.client(server, n, fast=True)
            with ResearchStoreWriter(path) as writer:
                if prestored:                                   # a resumed run: some targets are stored already
                    ingest_subtype_documents(self.client(server, 1, fast=True), writer,
                                             targets=world["targets"][::4], run_id="pre", fetched_at=FETCHED)
                counts = ingest_subtype_documents(client, writer, targets=world["targets"], run_id=f"n{n}",
                                                  fetched_at=FETCHED)
            requests = len(server.log)
        return path, counts, requests

    def test_a_subtype_step_serial_and_parallel_store_the_same_rows(self):
        for prestored in (False, True):
            base, counts, requests = self.run_subtypes(1, prestored)
            self.assertEqual(counts["missing"] > 0, True)
            for n in (3, 6):
                with self.subTest(n=n, prestored=prestored):
                    path, other, other_requests = self.run_subtypes(n, prestored)
                    self.assertEqual(other, counts)
                    self.assertEqual(other_requests, requests)          # one request per filing, as serial
                    self.assertEqual(self.digests(path), self.digests(base))
                    self.assertEqual(self.checkpoints(path), self.checkpoints(base))


# ============================================================================ (b) resume, (e) Ctrl+C
class Interrupter:
    """Ctrl+C for the CLI under test: `_thread.interrupt_main()` (Python's SIGINT handler raises KeyboardInterrupt
    in the main thread), only while the CLI call is running. Python's default SIGINT handler is installed for the
    scope, as in a real CLI run: an earlier test in the same process may have left its own handler (e.g. the capture
    supervisor's, which only sets a stop flag), and `interrupt_main` calls whatever handler is installed."""

    def __init__(self, after):
        self.after, self.lock, self.running, self.fired_at = after, threading.Lock(), False, None
        self.timer = threading.Timer(after, self._fire)

    def _fire(self):
        with self.lock:
            if self.running:
                self.fired_at = time.monotonic()
                _thread.interrupt_main()

    def __enter__(self):
        self.previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.running = True
        self.timer.start()
        return self

    def __exit__(self, *exc):
        with self.lock:
            self.running = False
        self.timer.cancel()
        signal.signal(signal.SIGINT, self.previous)
        return False


class TestResumeAndInterrupt(Case):
    def check_units_whole(self, path, world):
        with ResearchStoreReader(path) as reader:
            stored = dict(reader.conn.execute(
                "SELECT f.accession, (SELECT COUNT(*) FROM rs_filing_items i WHERE i.accession = f.accession) "
                "FROM rs_filings_8k f GROUP BY f.accession").fetchall())
            latest = store_digest.latest_checkpoints(reader)
        for accession, items in stored.items():                    # never an 8-K without all its items
            self.assertEqual(items, world["expected_items"][accession], accession)
        for (source, scope), state in latest.items():              # a done quarter holds every 8-K of it
            if source == "sec-edgar" and state == "done":
                year, quarter = scope.split(":")[1].split("Q")
                prefix = f"-{int(year) % 100:02d}-"
                expected = {a for a in world["expected_items"] if prefix in a
                            and (int(a.split("-")[2]) // 1000) == QUARTERS.index((int(year), int(quarter)))}
                self.assertTrue(expected <= set(stored), scope)

    def serial_reference(self, world):
        path = self.store("reference")
        with MockEdgar(world["routes"], latency=(0.0, 0.01)) as server:
            code, _out, err = self.run_cli(self.sec_argv(path, 1), MockEdgarTransport(server))
        self.assertEqual(code, 0, err)
        return path

    def test_b_resume_after_random_stops_equals_an_uninterrupted_run(self):
        world = eight_k_world(QUARTERS)
        reference = self.serial_reference(world)
        path = self.store("interrupted")
        rng = random.Random(20261220)
        outcomes = []
        with MockEdgar(world["routes"], latency=(0.01, 0.06)) as server:
            for attempt in range(40):
                transport = MockEdgarTransport(server)
                if attempt % 2 == 0:
                    argv = self.sec_argv(path, 3, "--resume", "--max-requests", str(rng.randint(4, 10)))
                    code, _out, err = self.run_cli(argv, transport)
                else:
                    try:
                        with Interrupter(rng.uniform(0.3, 1.5)):
                            code, _out, err = self.run_cli(self.sec_argv(path, 3, "--resume"), transport)
                    except KeyboardInterrupt:          # fired as the CLI returned: the store is consistent anyway
                        code = "late"
                outcomes.append(code)
                self.check_units_whole(path, world)
                if code == 0:
                    break
        self.assertEqual(outcomes[-1], 0, outcomes)
        self.assertIn(cli.EXIT_BUDGET, outcomes)
        self.assertIn(cli.EXIT_INTERRUPTED, outcomes)
        self.assertEqual(self.digests(path), self.digests(reference))

    def test_b_a_resume_may_change_the_concurrency(self):
        world = eight_k_world(QUARTERS)
        reference = self.serial_reference(world)
        path = self.store("switch")
        with MockEdgar(world["routes"], latency=(0.0, 0.02)) as server:
            for argv, expected in ((self.sec_argv(path, 4, "--max-requests", "12"), cli.EXIT_BUDGET),
                                   (self.sec_argv(path, 1, "--resume", "--max-requests", "8"), cli.EXIT_BUDGET),
                                   (self.sec_argv(path, 6, "--resume"), cli.EXIT_OK)):
                code, _out, err = self.run_cli(argv, MockEdgarTransport(server))
                self.assertEqual(code, expected, err)
                self.check_units_whole(path, world)
        self.assertEqual(self.digests(path), self.digests(reference))

    def test_e_ctrl_c_stops_within_the_bound_and_resumes(self):
        world = eight_k_world(QUARTERS)
        reference = self.serial_reference(world)
        path = self.store("ctrlc")
        first_headers = [p for p in world["routes"] if p.endswith(".hdr.sgml")]
        with MockEdgar(world["routes"], latency=(0.05, 0.4)) as server:
            for hdr in first_headers:                  # a request that would hang far past the bound
                server.fail(hdr, Fault.hang(25.0))
                break
            transport = MockEdgarTransport(server, timeout=30.0)
            with Interrupter(1.5) as interrupter:
                code, out, err = self.run_cli(self.sec_argv(path, 3), transport)
            returned = time.monotonic()
        self.assertEqual(code, cli.EXIT_INTERRUPTED)
        self.assertIsNotNone(interrupter.fired_at)
        self.assertLess(returned - interrupter.fired_at, sec_parallel.DRAIN_SECONDS + 3.0)    # bounded
        self.assertEqual(err.strip(), "STOPPED: interrupted (resumable: run again with --resume)")
        self.assertEqual(self.records(out)[-1]["run"], "stopped")
        self.check_units_whole(path, world)
        with MockEdgar(world["routes"], latency=(0.0, 0.02)) as server:
            code, _out, err = self.run_cli(self.sec_argv(path, 3, "--resume"), MockEdgarTransport(server))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.digests(path), self.digests(reference))
        time.sleep(0.3)
        leftover = [t.name for t in threading.enumerate() if t.name.startswith("sec-fetch-") and t.is_alive()
                    and t not in self.threads_before]
        self.assertLessEqual(len(leftover), 1)     # at most the worker still blocked in the hanging request


# ============================================================================ (c) rate, (d) errors
class TestRateAndErrors(Case):
    def test_c_rate_and_concurrency_on_the_mock_including_retries(self):
        world = eight_k_world([(2019, 3), (2019, 4), (2020, 1)], ciks=8, per_cik=3)
        headers = sorted(p for p in world["routes"] if p.endswith(".hdr.sgml"))
        with MockEdgar(world["routes"], latency=(0.05, 0.4)) as server:
            server.fail(headers[3], Fault.status_(429, "1"))
            server.fail(headers[9], Fault.status_(503), Fault.status_(503))
            server.fail(headers[15], Fault.reset())
            server.fail(headers[21], Fault.status_(429))
            client = self.client(server, 6)
            client.http.gate.starts = []                         # record the client-side starts
            path = self.store("rate")
            with ResearchStoreWriter(path) as writer:
                for year, quarter in [(2019, 3), (2019, 4), (2020, 1)]:
                    ingest_quarter(client, writer, year=year, quarter=quarter, run_id="rate", fetched_at=FETCHED)
            starts = list(client.http.gate.starts)
            self.assertGreater(len(server.log), 90)
            self.assertLessEqual(max_in_window(starts, 1.0), 8)           # the client's own starts, exact
            self.assertLessEqual(server.max_in_window(1.0, tolerance=0.05), 8)   # as the server saw them
            self.assertLessEqual(server.max_in_flight, 6)
            self.assertEqual(len(starts), len(server.log))                # retries passed the same gate
            self.assertEqual(client.http.gate.pauses, 3)                  # the two 429s and the reset
            self.assertEqual(client.http.gate.local_waits, 2)             # M10A4: a header's 503s pause its worker only

    def compare_cli(self, routes, faults=None, rule=None, n=3, argv_extra=()):
        """The same fault world through N=1 and N=n: (code, stderr, final record) of each."""
        out = {}
        for workers in (1, n):
            path = self.store(f"err_{workers}_{random.random()}")
            with MockEdgar(routes, latency=(0.01, 0.05)) as server:
                for p, fs in (faults or {}).items():
                    server.fail(p, *fs)
                if rule:
                    server.fault_rule(rule)
                code, stdout, err = self.run_cli(self.sec_argv(path, workers, *argv_extra),
                                                 MockEdgarTransport(server, timeout=0.5))
                time.sleep(0.4)
                seen_after = len(server.log)
                time.sleep(0.4)
                self.assertEqual(len(server.log), seen_after)      # every worker stopped: no request after the end
            out[workers] = (code, err.strip(), self.records(stdout)[-1], path)
        return out

    def test_d_three_refusals_stop_every_worker_with_the_serial_message(self):
        world = eight_k_world(QUARTERS)
        rule = lambda path, number: Fault.status_(403) if path.endswith(".hdr.sgml") and number >= 6 else None
        out = self.compare_cli(world["routes"], rule=rule)
        for workers, (code, err, final, _path) in out.items():
            self.assertEqual(code, cli.EXIT_VENDOR)
            self.assertEqual(err, "STOPPED: sec-edgar: 3 consecutive HTTP 403 refusals "
                                  "(resumable: run again with --resume)")
            self.assertEqual(final["run"], "stopped")
            self.assertLessEqual(final["http_403"], 3 + 2 * workers)
        self.assertEqual(out[1][1], out[3][1])

    def test_d_unexpected_status_and_persistent_network_errors_fail_closed_alike(self):
        world = eight_k_world(QUARTERS)
        target = sorted(p for p in world["routes"] if p.endswith(".hdr.sgml"))[2]
        for faults, expected in (({target: [Fault.status_(418)]}, "unexpected HTTP status 418"),
                                 ({target: [Fault.reset()] * 6}, "network errors persisted (ConnectionError)"),
                                 ({target: [Fault.hang(1.5)] * 6}, "network errors persisted (ReadTimeout)")):
            with self.subTest(expected):
                out = self.compare_cli(world["routes"], faults=faults)
                self.assertEqual(out[1][0], cli.EXIT_VENDOR)
                self.assertEqual(out[1][:2], out[3][:2])
                self.assertIn(expected, out[3][1])

    def test_d_transient_resets_timeouts_and_429_end_in_the_same_store(self):
        world = eight_k_world(QUARTERS)
        headers = sorted(p for p in world["routes"] if p.endswith(".hdr.sgml"))
        faults = {headers[1]: [Fault.reset()], headers[4]: [Fault.hang(1.0)], headers[7]: [Fault.status_(429, "2")],
                  headers[10]: [Fault.status_(503), Fault.status_(502)]}
        out = self.compare_cli(world["routes"], faults=faults)
        self.assertEqual((out[1][0], out[3][0]), (0, 0))
        self.assertEqual(self.digests(out[3][3]), self.digests(out[1][3]))
        self.assertEqual(out[1][2]["http_network-error"], out[3][2]["http_network-error"])

    def test_d_a_429_pauses_every_worker_for_the_serial_delay(self):
        world = subtype_world(n=12)
        first_doc = sorted(p for p in world["routes"])[0]
        with MockEdgar(world["routes"], latency=(0.01, 0.03)) as server:
            server.fail(first_doc, Fault.status_(429, "1"))
            client = self.client(server, 3, sleep=None)           # real, abortable waits
            path = self.store("pause")
            with ResearchStoreWriter(path) as writer:
                ingest_subtype_documents(client, writer, targets=world["targets"], run_id="p", fetched_at=FETCHED)
            log = list(server.log)
        refused = next(e for e in log if e["status"] == 429)
        # the back-off is max(2 s, Retry-After 1 s) = 2 s; nothing may ARRIVE in it (a request already sent may end)
        arrivals = [e["arrived"] for e in log if refused["ended"] + 0.05 < e["arrived"] < refused["ended"] + 1.95]
        self.assertEqual(arrivals, [])
        self.assertTrue(any(e["arrived"] >= refused["ended"] + 1.95 for e in log))

    def test_d_the_5xx_outage_rule_stops_at_the_same_document(self):
        world = subtype_world(n=12)
        docs = []
        for t in world["targets"]:
            p = f"/Archives/edgar/data/{int(t['cik'])}/{t['accession'].replace('-', '')}/{t['primary_document']}" \
                if t["primary_document"] else None
            if p in world["routes"] and p not in docs:
                docs.append(p)
        outage = docs[4:7]                                        # three documents in a row
        results = {}
        for n in (1, 3):
            with MockEdgar(world["routes"], latency=(0.01, 0.03)) as server:
                for p in outage:
                    server.fail(p, *[Fault.status_(503)] * 6)
                client = self.client(server, n, fast=True)
                path = self.store(f"outage_{n}")
                with ResearchStoreWriter(path) as writer:
                    with self.assertRaises(ServerErrorStop) as caught:
                        ingest_subtype_documents(client, writer, targets=world["targets"], run_id="o",
                                                 fetched_at=FETCHED)
                    writer.commit()
            results[n] = (str(caught.exception), self.digests(path))
        self.assertEqual(results[1][0], "sec-edgar: 3 documents in a row failed with HTTP 503 (an outage?)")
        self.assertEqual(results[1], results[3])                  # same message, same rows written before it


# ============================================================================ (f) N=1, (g) CLI rules
class TestSerialAndCli(Case):
    def fake_world_transport(self, world):
        transport = FakeTransport()
        for path, body in world["routes"].items():
            transport.add(path, ok_text(body) if isinstance(body, str) else HttpResponse(body[0], b""))
        return transport

    def test_f_n1_requests_exactly_the_serial_sequence_and_starts_no_thread(self):
        world = eight_k_world(QUARTERS)
        transport = self.fake_world_transport(world)
        path = self.store("n1")
        started, here, real_start = [], threading.current_thread(), threading.Thread.start

        def spy(thread, *args, **kwargs):          # threads started by this run (not by earlier tests' leftovers)
            if threading.current_thread() is here:
                started.append(thread.name)
            return real_start(thread, *args, **kwargs)

        with mock.patch.object(threading.Thread, "start", spy):
            code, out, err = self.run_cli(self.sec_argv(path, 1), transport)
        self.assertEqual(code, 0, err)
        self.assertEqual(started, [])                # N=1: no worker, no gate thread
        expected = []
        stored = set()
        for year, quarter in QUARTERS:                # the serial algorithm (prompt §4.2): index, then headers
            expected.append(quarter_index_path(year, quarter))
            entries = parse_master_index(world["routes"][quarter_index_path(year, quarter)])
            groups = {}
            for e in entries:
                groups.setdefault(e.accession, []).append(e)
            for accession, group in sorted(groups.items(), key=lambda kv: (kv[1][0].form != "8-K",
                                                                          kv[1][0].date_filed, kv[0])):
                if accession not in stored:
                    expected.append(f"/Archives/edgar/data/{int(group[0].cik)}/{accession.replace('-', '')}/"
                                    f"{accession}.hdr.sgml")
                    stored.add(accession)
        self.assertEqual([c["path"] for c in transport.calls], expected)
        self.assertNotIn("sec_concurrency", self.records(out)[-1])
        with ResearchStoreReader(path) as reader:
            params = json.loads(reader.conn.execute(
                "SELECT parameters FROM rs_ingestion_runs WHERE event = 'started'").fetchone()[0])
        self.assertEqual(sorted(params), ["from", "max_requests", "resume", "resumed_windows", "sample_size", "to"])
        self.assertNotIn(FAKE_CONTACT, out + err)

    def test_f_n1_cover_and_subtype_sequences_are_the_serial_ones(self):
        world = subtype_world()
        transport = self.fake_world_transport(world)
        client = SecEdgarClient(transport=transport, budget=RequestBudget("sec", None), contact=fake_sec_contact(),
                                limiter=RateLimiter(1000, 1.0), sleep=lambda s: None)
        with ResearchStoreWriter(self.store("n1sub")) as writer:
            ingest_subtype_documents(client, writer, targets=world["targets"], run_id="n1", fetched_at=FETCHED)
        expected, last = [], None
        for t in world["targets"]:                    # one request per filing, where the serial loop made it
            if t["accession"] != last:
                name = t["primary_document"] or f"{t['accession']}.txt"
                expected.append(f"/Archives/edgar/data/{int(t['cik'])}/" +
                                (f"{t['accession'].replace('-', '')}/{name}" if t["primary_document"] else name))
                last = t["accession"]
        self.assertEqual([c["path"] for c in transport.calls], expected)
        cover = cover_targets_world()
        transport = self.fake_world_transport(cover)
        client = SecEdgarClient(transport=transport, budget=RequestBudget("sec", None), contact=fake_sec_contact(),
                                limiter=RateLimiter(1000, 1.0), sleep=lambda s: None)
        with ResearchStoreWriter(self.store("n1cov")) as writer:
            ingest_cover_facts_v2(client, writer, targets=cover["targets"], run_id="n1", fetched_at=FETCHED)
        expected = []
        for t in cover["targets"]:                    # the instance, then the primary document when needed
            if not t["primary_document"]:
                continue
            base = f"/Archives/edgar/data/{int(t['cik'])}/{t['accession'].replace('-', '')}/"
            inst = base + t["primary_document"].replace(".htm", "_htm.xml")
            expected.append(inst)
            body = cover["routes"].get(inst)
            if body is None or "DOCTYPE" in body or "ENTITY" in body:
                expected.append(base + t["primary_document"])
        self.assertEqual([c["path"] for c in transport.calls], expected)

    def test_g_the_flag_is_refused_outside_its_steps_and_range(self):
        store = self.store("refusals")
        for argv, needle in ((["--source", "sec-listing-forms", "--sec-concurrency", "3"], "applies only to"),
                             (["--source", "alpaca-actions-v2", "--sec-concurrency", "2"], "applies only to"),
                             (["--source", "sec-symbology", "--sec-concurrency", "4"], "applies only to"),
                             (["--source", "universe-v3-build", "--sec-concurrency", "6"], "applies only to"),
                             (["--source", "sec", "--sec-concurrency", "7"], "between 1 and 6"),
                             (["--source", "sec", "--sec-concurrency", "0"], "between 1 and 6")):
            with self.subTest(argv):
                code, _out, err = self.run_cli(argv + ["--store", store], mock.Mock())
                self.assertEqual(code, cli.EXIT_USAGE)
                self.assertIn(needle, err)
        self.assertFalse(os.path.exists(store))
        # the existing refusals are unchanged with the flag (version discipline, E9)
        for argv, needle in ((["--source", "security-master-build", "--sec-concurrency", "1"], "superseded"),
                             (["--source", "sec-cover-v2", "--to", "2026-12-31", "--sec-concurrency", "3"],
                              "nothing after 2026-11-30")):
            with self.subTest(argv):
                code, _out, err = self.run_cli(argv + ["--store", store], mock.Mock())
                self.assertEqual(code, cli.EXIT_USAGE)
                self.assertIn(needle, err)

    def test_g_plan_names_the_transport_and_makes_no_call(self):
        transport = mock.Mock()
        for n, needle in ((1, "SEC transport: serial (--sec-concurrency 1, the default)"),
                          (4, "SEC transport: sec-fetch-parallel-v1 (--sec-concurrency 4)")):
            with self.subTest(n=n):
                code, out, _err = self.run_cli(["--plan", "--store", self.store("plan"), "--sec-concurrency",
                                                str(n)], transport)
                self.assertEqual(code, 0)
                self.assertIn(needle, out)
        transport.get.assert_not_called()

    def test_g_a_parallel_run_records_its_transport_and_leaves_no_worker(self):
        world = eight_k_world(QUARTERS)
        path = self.store("records")
        with MockEdgar(world["routes"], latency=(0.01, 0.05)) as server:
            code, out, err = self.run_cli(self.sec_argv(path, 4), MockEdgarTransport(server))
            agents = set(server.user_agents)
        self.assertEqual(code, 0, err)
        self.assertEqual(agents, {UA})
        final = self.records(out)[-1]
        self.assertEqual((final["run"], final["sec_concurrency"]), ("finished", 4))
        self.assertEqual(final["requests_used"], sum(v for k, v in final.items() if k.startswith("http_")))
        self.assertNotIn(FAKE_CONTACT, out + err)
        with ResearchStoreReader(path) as reader:
            params = json.loads(reader.conn.execute(
                "SELECT parameters FROM rs_ingestion_runs WHERE event = 'started'").fetchone()[0])
        self.assertEqual((params["sec_transport"], params["sec_concurrency"]), ("sec-fetch-parallel-v1", 4))
        time.sleep(0.5)
        self.assertEqual([t.name for t in threading.enumerate() if t.name.startswith("sec-fetch-")
                          and t not in self.threads_before], [])


# ============================================================================ the independent review (Part B)
class UrlTransport:
    """Thread-safe: one URL is refused (403) every time, slowly; every other URL answers 200, fast."""

    def __init__(self, refused, refused_delay=0.05, ok_delay=0.01):
        self.refused, self.refused_delay, self.ok_delay = refused, refused_delay, ok_delay
        self.lock = threading.Lock()
        self.calls = {}

    def get(self, url, headers, params=None):
        with self.lock:
            self.calls[url] = self.calls.get(url, 0) + 1
        if url == self.refused:
            time.sleep(self.refused_delay)
            return HttpResponse(403, b"x", {})
        time.sleep(self.ok_delay)
        return HttpResponse(200, b"x", {})


class TestReviewFixes(Case):
    """The defects and risks the independent review of Part B found (evidence/independent_review.md)."""

    def test_r1_the_stop_is_reported_even_when_an_earlier_unit_was_aborted_first(self):
        # unit 0 waits in the gate while unit 1 meets three 403s; the stop is slow to reach the pool (as when its
        # worker loses the CPU between the abort and the raise): the writer must still get the 403 stop (exit 5),
        # never a generic error (exit 1)
        http = _parallel_http(ScriptedTransport([403, 403, 403]), n=2)
        pool = sec_parallel.ParallelFetcher(http.gate, drain_seconds=1.0)
        self.addCleanup(pool.close)
        aborted = threading.Event()
        real_stop = http._stop

        def slow_stop(stop):
            out = real_stop(stop)          # the gate is aborted here
            aborted.set()
            time.sleep(0.5)                # the stop has not reached the pool yet
            return out

        http._stop = slow_stop

        def fetch(unit):
            if unit == 0:
                aborted.wait(5)
                return http.get("https://www.sec.gov/zero")       # refused by the aborted gate
            return http.get("https://www.sec.gov/one")

        with self.assertRaises(VendorStop) as ctx:
            with pool.ordered([(0, True), (1, True)], fetch) as run:
                for _ in run:
                    pass
        self.assertEqual(str(ctx.exception), "sec-edgar: 3 consecutive HTTP 403 refusals")
        self.assertIs(http.gate.abort_reason, ctx.exception)

    def test_r2_one_refused_url_stops_after_three_refusals_like_serial(self):
        refused = "https://www.sec.gov/refused"
        serial_transport = UrlTransport(refused)
        with self.assertRaises(VendorStop) as serial:
            _serial_http(serial_transport).get(refused)
        transport = UrlTransport(refused)
        http = _parallel_http(transport, n=3)
        outcome = {}

        def refused_worker():
            try:
                http.get(refused)
            except VendorStop as exc:
                outcome["stop"] = str(exc)

        def other_worker(k):               # other URLs answer 200 meanwhile (each answer resets the shared count)
            for i in range(300):
                try:
                    http.get(f"https://www.sec.gov/ok-{k}-{i}")
                except BaseException:      # the run's stop: nothing new starts
                    return

        threads = [threading.Thread(target=refused_worker)] + \
            [threading.Thread(target=other_worker, args=(k,)) for k in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
        self.assertEqual(outcome.get("stop"), str(serial.exception))
        self.assertEqual(outcome["stop"], "sec-edgar: 3 consecutive HTTP 403 refusals")
        self.assertEqual(transport.calls[refused], serial_transport.calls[refused])       # 3, as serial
        self.assertTrue(http.gate.aborted)

    def test_r3_a_document_step_keeps_at_most_2n_documents_ahead(self):
        gate = sec_parallel.FetchGate(concurrency=3, limiter=RateLimiter(1000, 1.0), min_interval=0.0)
        lock = threading.Lock()

        def peak_ahead(**kwargs):
            pool = sec_parallel.ParallelFetcher(gate)
            self.addCleanup(pool.close)
            state = {"ahead": 0, "peak": 0}

            def fetch(unit):
                with lock:
                    state["ahead"] += 1
                    state["peak"] = max(state["peak"], state["ahead"])
                return unit

            with pool.ordered(((u, True) for u in range(40)), fetch, **kwargs) as run:
                for _unit, _value in run:
                    time.sleep(0.01)       # a slow writer: the fetches run ahead as far as allowed
                    with lock:
                        state["ahead"] -= 1
            return state["peak"]

        self.assertLessEqual(peak_ahead(lookahead_per_worker=sec_parallel.DOCUMENT_LOOKAHEAD_PER_WORKER), 6)
        self.assertGreater(peak_ahead(), 6)                              # the default look-ahead is 4 x N = 12
        serial = sec_parallel.SERIAL_FETCHER.ordered([(1, True)], lambda u: u, lookahead_per_worker=2)
        self.assertEqual(list(serial), [(1, 1)])

    def test_r3_the_subtype_step_asks_for_the_document_look_ahead(self):
        seen = []
        real = sec_parallel.ParallelFetcher.ordered

        def spy(pool, units, fetch, **kwargs):
            seen.append(kwargs.get("lookahead_per_worker"))
            return real(pool, units, fetch, **kwargs)

        world = subtype_world()
        with mock.patch.object(sec_parallel.ParallelFetcher, "ordered", spy):
            with MockEdgar(world["routes"], latency=(0.0, 0.01)) as server:
                client = self.client(server, 3, fast=True)
                with ResearchStoreWriter(self.store("sub_r3")) as writer:
                    ingest_subtype_documents(client, writer, targets=world["targets"], run_id="r3",
                                             fetched_at=FETCHED)
        self.assertEqual(seen, [sec_parallel.DOCUMENT_LOOKAHEAD_PER_WORKER])

    def test_r5_a_unit_rolled_back_by_an_error_is_not_counted_in_the_stopped_checkpoint(self):
        from src.research_store import writer as writer_module
        world = eight_k_world(QUARTERS[:1])
        real_items = writer_module.ResearchStoreWriter.add_filing_items
        calls = [0]

        def failing_items(self_, **kwargs):
            calls[0] += 1
            if calls[0] == 3:                  # the third unit fails after its 8-K rows were added
                raise RuntimeError("disk full")
            return real_items(self_, **kwargs)

        for n in (1, 3):
            with self.subTest(n=n):
                calls[0] = 0
                store = self.store(f"8k_r5_n{n}")
                with MockEdgar(world["routes"], latency=(0.0, 0.01)) as server:
                    client = self.client(server, n, fast=True)
                    with mock.patch.object(writer_module.ResearchStoreWriter, "add_filing_items", failing_items):
                        with ResearchStoreWriter(store) as writer:
                            with self.assertRaises(RuntimeError):
                                ingest_quarter(client, writer, year=QUARTERS[0][0], quarter=QUARTERS[0][1],
                                               run_id="r5", fetched_at=FETCHED)
                with ResearchStoreReader(store) as reader:
                    stored = reader.counts()
                    stopped = [json.loads(r[0]) for r in reader.conn.execute(
                        "SELECT counts FROM rs_ingestion_checkpoints WHERE state = 'stopped'")]
                self.assertEqual(len(stopped), 1)
                self.assertEqual(stopped[0]["filings_written"], stored["rs_filings_8k"])
                self.assertEqual(stopped[0]["items_written"], stored["rs_filing_items"])

    def test_r9_a_ctrl_c_during_the_budget_charge_gives_the_slot_back(self):
        budget = mock.Mock()
        budget.charge.side_effect = KeyboardInterrupt
        http = _parallel_http(ScriptedTransport([]), n=2, budget=budget)
        with self.assertRaises(KeyboardInterrupt):
            http.get("https://www.sec.gov/x")
        self.assertEqual(http.gate._in_flight, 0)


if __name__ == "__main__":
    unittest.main()
