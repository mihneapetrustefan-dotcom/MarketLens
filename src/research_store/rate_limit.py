"""
src/research_store/rate_limit.py
--------------------------------
Process-global request limiters and hard request budgets (M09, A2.3, A3.1, B1).

`RateLimiter` is a sliding-window log: it guarantees that no window of `per_seconds`
ever holds more than `max_requests` requests. That is stricter than a token bucket
(a bucket of capacity C admits C + rate x window). One limiter per vendor is shared by
every caller in the process (`shared_limiter`), so two clients cannot together exceed
the rate.

* SEC EDGAR: 8 requests per second (D8; SEC's published ceiling is 10).
* Alpaca market data: 150 requests per minute (A3.1; the Basic plan allows 200).

`RequestBudget` is a hard cap: `charge()` raises `BudgetExceeded` BEFORE a request
that would pass the cap, so the request is never made.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Callable, Dict, Optional

SEC_LIMITER = "sec-edgar"
SEC_MAX_PER_SECOND = 8
ALPACA_LIMITER = "alpaca-data"
ALPACA_MAX_PER_MINUTE = 150


class BudgetExceeded(RuntimeError):
    """A hard request budget would be exceeded; the request was not made."""


class RateLimiter:
    def __init__(self, max_requests: int, per_seconds: float, *, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        if max_requests < 1 or per_seconds <= 0:
            raise ValueError("a limiter needs max_requests >= 1 and per_seconds > 0")
        self.max_requests = int(max_requests)
        self.per_seconds = float(per_seconds)
        self._clock = clock
        self._sleep = sleep
        self._stamps = deque()
        self._lock = threading.Lock()
        self.waited_seconds = 0.0
        self.granted = 0

    def acquire(self) -> None:
        """Block until one more request fits in the window, then record it."""
        while True:
            with self._lock:
                now = self._clock()
                while self._stamps and now - self._stamps[0] >= self.per_seconds:
                    self._stamps.popleft()
                if len(self._stamps) < self.max_requests:
                    self._stamps.append(now)
                    self.granted += 1
                    return
                wait = self.per_seconds - (now - self._stamps[0])
            wait = max(wait, 0.001)
            self.waited_seconds += wait
            self._sleep(wait)

    def max_in_any_window(self, stamps=None) -> int:
        """For tests: the largest number of recorded requests within any window."""
        items = sorted(stamps if stamps is not None else self._stamps)
        best, left = 0, 0
        for right in range(len(items)):
            while items[right] - items[left] >= self.per_seconds:
                left += 1
            best = max(best, right - left + 1)
        return best


_SHARED: Dict[str, RateLimiter] = {}
_SHARED_LOCK = threading.Lock()


def shared_limiter(name: str, max_requests: int, per_seconds: float) -> RateLimiter:
    """The process-global limiter for `name`; a second caller with other limits is refused."""
    with _SHARED_LOCK:
        limiter = _SHARED.get(name)
        if limiter is None:
            limiter = RateLimiter(max_requests, per_seconds)
            _SHARED[name] = limiter
        elif (limiter.max_requests, limiter.per_seconds) != (int(max_requests), float(per_seconds)):
            raise ValueError("a shared limiter already exists with different limits")
        return limiter


def sec_limiter() -> RateLimiter:
    return shared_limiter(SEC_LIMITER, SEC_MAX_PER_SECOND, 1.0)


def alpaca_limiter() -> RateLimiter:
    return shared_limiter(ALPACA_LIMITER, ALPACA_MAX_PER_MINUTE, 60.0)


class RequestBudget:
    """A hard cap on requests for one source (None = no cap)."""

    def __init__(self, name: str, cap: Optional[int]):
        self.name = name
        self.cap = cap
        self.used = 0
        self._lock = threading.Lock()

    def charge(self, n: int = 1) -> None:
        with self._lock:
            if self.cap is not None and self.used + n > self.cap:
                raise BudgetExceeded(f"request budget for {self.name} reached ({self.used}/{self.cap})")
            self.used += n

    @property
    def remaining(self) -> Optional[int]:
        return None if self.cap is None else self.cap - self.used


def backoff_delays(*, base: float = 2.0, factor: float = 2.0, ceiling: float = 120.0, attempts: int = 5):
    """Exponential back-off delays: 2, 4, 8, 16, 32 s by default (capped)."""
    return [min(ceiling, base * factor ** i) for i in range(attempts)]
