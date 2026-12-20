"""
M10A3 WP4: a local mock EDGAR for the `sec-fetch-parallel-v1` tests. Everything is synthetic: a threaded HTTP
server on 127.0.0.1 (an ephemeral port, loopback only) serves invented documents in the documented EDGAR layouts,
with injected latency (jittered) and injected faults (403, 429 with Retry-After, 5xx, connection resets, hangs that
end in a client timeout). The client side is the REAL `RequestsTransport` (one per thread), so sockets,
keep-alive, timeouts and the exception mapping are the production ones; only the host is rewritten:

    https://www.sec.gov/<path>   ->  http://127.0.0.1:<port>/<path>
    https://data.sec.gov/<path>  ->  http://127.0.0.1:<port>/<path>

(the two hosts' paths never collide: /Archives, /files on www; /submissions on data). The server records every
request (arrival and end time, path, status) and the largest number in flight, so the tests can check the rate and
concurrency invariants on the receiving side. No external network, no secret: the User-Agent the client sends
carries the tests' fake contact only; the server keeps the User-Agent values it saw (to assert the header is
unchanged) and no other header value.
"""

from __future__ import annotations

import random
import socket
import struct
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Dict, List, Optional, Tuple, Union

from src.research_store.http import RequestsTransport

Body = Union[bytes, str]


class Fault:
    """An injected response for one request of a path (consumed in order)."""

    def __init__(self, kind: str, status: int = 0, retry_after: Optional[str] = None, seconds: float = 0.0):
        self.kind, self.status, self.retry_after, self.seconds = kind, status, retry_after, seconds

    @staticmethod
    def status_(status: int, retry_after: Optional[str] = None) -> "Fault":
        return Fault("status", status=status, retry_after=retry_after)

    @staticmethod
    def reset() -> "Fault":
        return Fault("reset")

    @staticmethod
    def hang(seconds: float) -> "Fault":
        return Fault("hang", seconds=seconds)


class MockEdgar:
    """`routes`: path -> body (200), or (status, body). A path without a route answers 404."""

    def __init__(self, routes: Dict[str, Union[Body, Tuple[int, Body]]], *, latency: Tuple[float, float] = (0.05, 0.4),
                 seed: int = 7, latency_for: Optional[Callable[[str], Optional[float]]] = None):
        self.routes = dict(routes)
        self.latency = latency
        self.latency_for = latency_for
        self._rng = random.Random(seed)
        self._lock = threading.Lock()
        self._faults: Dict[str, List[Fault]] = {}
        self._fault_rule: Optional[Callable[[str, int], Optional[Fault]]] = None
        self._hits: Dict[str, int] = {}
        self.log: List[dict] = []
        self.in_flight = 0
        self.max_in_flight = 0
        self.header_names: set = set()
        self.user_agents: set = set()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"          # keep-alive, as EDGAR

            def log_message(self, *args):          # quiet
                return None

            def do_GET(self):
                owner._serve(self)

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            block_on_close = False                 # idle keep-alive connections must not block the shutdown
            allow_reuse_address = True

            def handle_error(self, request, client_address):   # a reset or a closed socket is expected here
                return None

        self._server = Server(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name="mock-edgar", daemon=True)

    # -------------------------------------------------------------- lifecycle
    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()
        return False

    # -------------------------------------------------------------- faults
    def fail(self, path: str, *faults: Fault) -> None:
        with self._lock:
            self._faults.setdefault(path, []).extend(faults)

    def fault_rule(self, rule: Callable[[str, int], Optional[Fault]]) -> None:
        """`rule(path, n)` (n = the request number on the server, from 1) may return a fault for any request."""
        with self._lock:
            self._fault_rule = rule

    def local_url(self, url: str) -> str:
        parts = urllib.parse.urlsplit(url)
        if parts.netloc not in ("www.sec.gov", "data.sec.gov"):
            raise AssertionError("the mock serves www.sec.gov and data.sec.gov only")
        return urllib.parse.urlunsplit(("http", f"127.0.0.1:{self.port}", parts.path, parts.query, ""))

    # -------------------------------------------------------------- serving
    def _serve(self, handler: BaseHTTPRequestHandler) -> None:
        path = urllib.parse.urlsplit(handler.path).path
        arrived = time.monotonic()
        with self._lock:
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
            number = len(self.log) + 1
            entry = {"n": number, "path": path, "arrived": arrived, "ended": None, "status": None}
            self.log.append(entry)
            self._hits[path] = self._hits.get(path, 0) + 1
            fault = self._faults[path].pop(0) if self._faults.get(path) else None
            if fault is None and self._fault_rule is not None:
                fault = self._fault_rule(path, number)
            self.header_names.update(k.lower() for k in handler.headers.keys())
            self.user_agents.add(handler.headers.get("User-Agent", ""))
            fixed = self.latency_for(path) if self.latency_for else None
            delay = fixed if fixed is not None else self._rng.uniform(*self.latency)
        try:
            if fault is not None and fault.kind == "hang":
                time.sleep(fault.seconds)
            else:
                time.sleep(delay)
            if fault is not None and fault.kind == "reset":
                entry["status"] = "reset"
                sock = handler.connection
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                handler.close_connection = True
                sock.close()
                return
            if fault is not None and fault.kind == "status":
                self._send(handler, fault.status, b"", fault.retry_after)
                entry["status"] = fault.status
                return
            if fault is not None and fault.kind == "hang":
                entry["status"] = "hang"
                handler.close_connection = True
                return
            route = self.routes.get(path)
            if route is None:
                status, body = 404, b""
            elif isinstance(route, tuple):
                status, body = route
            else:
                status, body = 200, route
            self._send(handler, status, body.encode("utf-8") if isinstance(body, str) else body)
            entry["status"] = status
        except OSError:
            entry["status"] = entry["status"] or "client-gone"
        finally:
            with self._lock:
                self.in_flight -= 1
                entry["ended"] = time.monotonic()

    @staticmethod
    def _send(handler, status: int, body: bytes, retry_after: Optional[str] = None) -> None:
        handler.send_response(status)
        handler.send_header("Content-Type", "text/plain; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        if retry_after is not None:
            handler.send_header("Retry-After", retry_after)
        handler.end_headers()
        handler.wfile.write(body)

    # -------------------------------------------------------------- what the server saw
    def paths(self) -> List[str]:
        with self._lock:
            return [e["path"] for e in self.log]

    def hits(self, path: str) -> int:
        with self._lock:
            return self._hits.get(path, 0)

    def max_in_window(self, window: float = 1.0, tolerance: float = 0.0) -> int:
        """The largest number of request arrivals within any window of `window - tolerance` seconds."""
        with self._lock:
            times = sorted(e["arrived"] for e in self.log)
        best, left = 0, 0
        span = window - tolerance
        for right in range(len(times)):
            while times[right] - times[left] >= span:
                left += 1
            best = max(best, right - left + 1)
        return best


class MockEdgarTransport:
    """The production `RequestsTransport`, one per thread (environment proxies ignored: loopback only)."""

    def __init__(self, server: MockEdgar, timeout: float = 2.0):
        self.server = server
        self.timeout = timeout
        self._local = threading.local()
        self._lock = threading.Lock()
        self.urls: List[str] = []

    def get(self, url: str, headers: dict, params: Optional[dict] = None):
        transport = getattr(self._local, "transport", None)
        if transport is None:
            transport = RequestsTransport(timeout=self.timeout)
            transport._session.trust_env = False            # never a proxy: the mock is on loopback
            self._local.transport = transport
        with self._lock:
            self.urls.append(urllib.parse.urlsplit(url).path)
        return transport.get(self.server.local_url(url), headers, params)


def max_in_window(times: List[float], window: float = 1.0) -> int:
    """The largest number of start times within any half-open window of `window` seconds (the limiter's rule)."""
    items = sorted(times)
    best, left = 0, 0
    for right in range(len(items)):
        while items[right] - items[left] >= window:
            left += 1
        best = max(best, right - left + 1)
    return best


__all__ = ["Fault", "MockEdgar", "MockEdgarTransport", "max_in_window"]
