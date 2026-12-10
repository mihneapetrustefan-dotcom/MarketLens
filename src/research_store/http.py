"""
src/research_store/http.py
--------------------------
The HTTP layer shared by the research connectors (M09, A2.3, A3).

* Every request goes through the vendor's shared `RateLimiter` and a hard
  `RequestBudget` (charged BEFORE the request).
* 429 and 403 back off exponentially; `max_consecutive_refusals` consecutive 403s
  (or 429s after every back-off) raise `VendorStop`, which the orchestrator records as
  a resumable stop. 5xx and network errors retry with back-off, then stop.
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

    def _count(self, key: str) -> None:
        self.stats[key] = self.stats.get(key, 0) + 1

    def get(self, url: str, params: Optional[dict] = None, *, ok_statuses=(200,)) -> HttpResponse:
        """GET with limits. Returns the response for an `ok_statuses` or 404 status."""
        attempt = 0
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
                if self._consecutive_403 >= self.max_consecutive_refusals:
                    raise VendorStop(self.vendor, f"{self._consecutive_403} consecutive HTTP 403 refusals")
            elif status == 429 or status >= 500:
                pass
            else:
                raise VendorStop(self.vendor, f"unexpected HTTP status {status}")
            if attempt >= len(self._delays):
                raise VendorStop(self.vendor, f"HTTP {status} persisted after {attempt} back-offs")
            retry_after = resp.headers.get("retry-after")
            delay = self._delays[attempt]
            if retry_after and retry_after.isdigit():
                delay = max(delay, min(float(retry_after), 300.0))
            self._sleep(delay)
            attempt += 1


__all__ = ["HttpResponse", "TransportError", "VendorStop", "RequestsTransport", "VendorHttp", "BudgetExceeded"]
