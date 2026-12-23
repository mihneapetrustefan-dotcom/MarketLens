"""
src/research_store/http.py
--------------------------
The HTTP layer shared by the research connectors (M09, A2.3, A3).

* Every request goes through the vendor's shared `RateLimiter` and a hard
  `RequestBudget` (charged BEFORE the request).
* 429 and 403 back off exponentially; `max_consecutive_refusals` consecutive 403s
  (or 429s after every back-off) raise `VendorStop`, which the orchestrator records as
  a resumable stop. 5xx and network errors retry with back-off, then stop. A persistent
  5xx raises `ServerErrorStop` (a `VendorStop`): a per-document fetcher may catch ONLY
  that one, count the document as failed and go on (M10A Part B, `server-error-skip-v1`);
  403/429 refusals and network errors are never caught that way. A call may allow fewer
  5xx back-offs (`attempts_5xx`), e.g. a rendered page that has a fallback document.
* Nothing here logs a header, a URL query value or a body: `stats` holds counts by
  status class only. The transport is injectable; tests use recorded fixtures and the
  real transport (`RequestsTransport`) is used only by an owner-run command.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from src.research_store.rate_limit import BudgetExceeded, RateLimiter, RequestBudget, backoff_delays


@dataclass
class HttpResponse:
    status: int
    body: bytes = b""
    headers: Dict[str, str] = field(default_factory=dict)

    def json(self):
        import json
        return json.loads(self.body.decode("utf-8"))

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


class TransportError(RuntimeError):
    """A network-level failure (no HTTP status)."""


class VendorStop(RuntimeError):
    """The run must stop (repeated refusals, persistent errors). Resumable from checkpoints."""

    def __init__(self, vendor: str, reason: str):
        super().__init__(f"{vendor}: {reason}")
        self.vendor = vendor
        self.reason = reason


class ServerErrorStop(VendorStop):
    """A 5xx status persisted after the allowed back-offs (one URL). Resumable like `VendorStop`."""

    def __init__(self, vendor: str, reason: str, status: int):
        super().__init__(vendor, reason)
        self.status = status


#: `server-error-skip-v1`: a per-document fetcher skips a document whose fetch ended in `ServerErrorStop`
#: (no fact is written, so a later run retries it) and stops after this many such documents in a row.
MAX_CONSECUTIVE_SERVER_FAILURES = 3


class ServerFailureCounter:
    """Consecutive per-document 5xx failures; `failed()` re-raises the stop once the limit is reached."""

    def __init__(self, limit: int = MAX_CONSECUTIVE_SERVER_FAILURES):
        self.limit, self.consecutive = limit, 0

    def ok(self) -> None:
        self.consecutive = 0

    def failed(self, stop: "ServerErrorStop") -> None:
        self.consecutive += 1
        if self.consecutive >= self.limit:
            raise ServerErrorStop(stop.vendor, f"{self.consecutive} documents in a row failed with HTTP "
                                               f"{stop.status} (an outage?)", stop.status) from None


class RequestsTransport:
    """The real transport (`requests`, pinned). Used only by owner-run live commands."""

    def __init__(self, timeout: float = 60.0):
        import requests  # imported lazily: tests never need it
        self._session = requests.Session()
        self._timeout = timeout

    def get(self, url: str, headers: dict, params: Optional[dict] = None) -> HttpResponse:
        try:
            resp = self._session.get(url, headers=headers, params=params, timeout=self._timeout)
        except Exception as exc:  # the exception text may hold the URL; keep only the class name
            raise TransportError(type(exc).__name__) from None
        return HttpResponse(resp.status_code, resp.content, {k.lower(): v for k, v in resp.headers.items()})


class VendorHttp:
    """Rate-limited, budgeted GETs for one vendor."""

    def __init__(self, vendor: str, *, transport, limiter: RateLimiter, budget: RequestBudget,
                 headers_factory: Callable[[], dict], max_consecutive_refusals: int = 3,
                 sleep: Callable[[float], None] = time.sleep, attempts: int = 5):
        self.vendor = vendor
        self.transport = transport
        self.limiter = limiter
        self.budget = budget
        self._headers_factory = headers_factory
        self.max_consecutive_refusals = max_consecutive_refusals
        self._sleep = sleep
        self._delays = backoff_delays(attempts=attempts)
        self.stats: Dict[str, int] = {}
        self._consecutive_403 = 0
        self._carried_403: Dict[str, int] = {}      # refusals of a URL given up after a 5xx, for its next call

    def _count(self, key: str) -> None:
        self.stats[key] = self.stats.get(key, 0) + 1

    def _delay(self, attempt: int, retry_after: Optional[str]) -> float:
        """The back-off after failure number `attempt` (from 0), or a longer `Retry-After` (at most 300 s)."""
        delay = self._delays[min(attempt, len(self._delays) - 1)]
        if retry_after and retry_after.isdigit():
            delay = max(delay, min(float(retry_after), 300.0))
        return delay

    def get(self, url: str, params: Optional[dict] = None, *, ok_statuses=(200,),
            attempts_5xx: Optional[int] = None, local_5xx: bool = False) -> HttpResponse:
        """GET with limits. Returns the response for an `ok_statuses` or 404 status. `attempts_5xx` caps the
        back-offs after a 5xx for this call (default: all of them).

        `local_5xx` (M10A4, `sec-header-skip-v1`) is for a caller that skips this URL after `ServerErrorStop` and
        asks for it again later: a back-off after a 5xx delays only the caller (the same thing here; not in
        `ParallelVendorHttp`); a `Retry-After` on the last 5xx is waited out before giving up; and this URL's 403s
        are carried to its next call, so 3 refusals of one URL stop the run as they do within one call."""
        limit_5xx = len(self._delays) if attempts_5xx is None else max(0, min(attempts_5xx, len(self._delays)))
        attempt = 0
        own_refusals = self._carried_403.pop(url, 0)
        while True:
            self.budget.charge()  # raises BudgetExceeded before any request over the cap
            self.limiter.acquire()
            try:
                resp = self.transport.get(url, self._headers_factory(), params)
            except TransportError as exc:
                self._count("network-error")
                if attempt >= len(self._delays):
                    raise VendorStop(self.vendor, f"network errors persisted ({exc})") from None
                self._sleep(self._delays[attempt])
                attempt += 1
                continue
            status = resp.status
            self._count(f"{status // 100}xx" if status not in (403, 404, 429) else str(status))
            if status in ok_statuses or status == 404:
                self._consecutive_403 = 0
                return resp
            if status == 403:
                self._consecutive_403 += 1
                own_refusals += 1                   # above the shared count only when carried from an earlier call
                refusals = max(self._consecutive_403, own_refusals)
                if refusals >= self.max_consecutive_refusals:
                    raise VendorStop(self.vendor, f"{refusals} consecutive HTTP 403 refusals")
            elif status == 429 or status >= 500:
                pass
            else:
                raise VendorStop(self.vendor, f"unexpected HTTP status {status}")
            retry_after = resp.headers.get("retry-after")
            if status >= 500 and attempt >= limit_5xx:
                if local_5xx:
                    if own_refusals:
                        self._carried_403[url] = own_refusals
                    if retry_after:
                        self._sleep(self._delay(attempt, retry_after))
                raise ServerErrorStop(self.vendor, f"HTTP {status} persisted after {attempt} back-offs", status)
            if attempt >= len(self._delays):
                raise VendorStop(self.vendor, f"HTTP {status} persisted after {attempt} back-offs")
            self._sleep(self._delay(attempt, retry_after))
            attempt += 1


__all__ = ["HttpResponse", "TransportError", "VendorStop", "ServerErrorStop", "ServerFailureCounter",
           "MAX_CONSECUTIVE_SERVER_FAILURES", "RequestsTransport", "VendorHttp", "BudgetExceeded"]
