"""
src/news/fetch_outcomes.py
------------------------------
Bounded retry and per-source fetch outcomes for the news collectors
(Mission M03, WP-3, QB-026).

WHY
---
Every collector caught any error and returned an empty list, so a DNS blip
dropped a whole source for a run with only a log line, and nothing recorded
whether "no news" meant "the source was down". Now:

* `with_retry` retries a fetch a BOUNDED number of times with exponential
  backoff (`RETRY_ATTEMPTS`, `RETRY_BASE_DELAY_SECONDS`, `RETRY_MAX_DELAY_SECONDS`,
  all owner-configurable). The sleep function is injectable, so tests use a
  fake fetcher and no real wait or network.
* `FetchOutcomes` collects one record per source per run: outcome
  (`ok` | `empty` | `error`), article count, attempts and the error text.
* `persist_outcomes` appends them to `news_fetch_outcomes` (additive table,
  created on the write path only). `scripts/data_health_report.py` reports it.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, List, Optional, Tuple

#: Owner-configurable: total attempts per fetch (1 = no retry).
RETRY_ATTEMPTS = 3
#: Owner-configurable: first backoff; doubled each retry, capped below.
RETRY_BASE_DELAY_SECONDS = 2.0
RETRY_MAX_DELAY_SECONDS = 30.0


def with_retry(fetch: Callable[[], Any], *, attempts: int = RETRY_ATTEMPTS,
               base_delay: float = RETRY_BASE_DELAY_SECONDS, max_delay: float = RETRY_MAX_DELAY_SECONDS,
               sleep: Callable[[float], None] = time.sleep) -> Tuple[Any, int, Optional[BaseException]]:
    """
    `(result, attempts_used, last_error)`. Never raises for an ordinary
    exception: after the last failed attempt `result` is None and
    `last_error` holds the error. KeyboardInterrupt/SystemExit propagate.
    """
    attempts = max(1, int(attempts))
    last_error: Optional[BaseException] = None
    for attempt in range(1, attempts + 1):
        try:
            return fetch(), attempt, None
        except Exception as exc:                       # noqa: BLE001 -- recorded, not swallowed silently
            last_error = exc
            if not retryable(exc):
                return None, attempt, exc              # a 4xx (other than 429) will not heal by waiting
            if attempt < attempts:
                sleep(min(max_delay, base_delay * (2 ** (attempt - 1))))
    return None, attempts, last_error


def retryable(exc: BaseException) -> bool:
    """A client error (HTTP 4xx except 429) is not retried: it spends quota and cannot succeed."""
    status = getattr(exc, "code", None) or getattr(exc, "status", None)
    return not (isinstance(status, int) and 400 <= status < 500 and status != 429)


@dataclass
class FetchOutcome:
    source: str
    provider: str
    outcome: str                 # ok | empty | error
    articles: int = 0
    attempts: int = 1
    error: str = ""
    at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class FetchOutcomes:
    """One record per source per run."""

    def __init__(self) -> None:
        self.records: List[FetchOutcome] = []

    def record(self, source: str, provider: str, articles: int, attempts: int = 1,
               error: Optional[BaseException] = None) -> FetchOutcome:
        if error is not None:
            outcome = FetchOutcome(source, provider, "error", 0, attempts,
                                   f"{type(error).__name__}: {str(error)[:300]}")
        else:
            outcome = FetchOutcome(source, provider, "ok" if articles else "empty", articles, attempts)
        self.records.append(outcome)
        return outcome

    def failed(self) -> List[FetchOutcome]:
        return [r for r in self.records if r.outcome == "error"]


def initialize_fetch_outcome_schema(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS news_fetch_outcomes (
            run_id    TEXT NOT NULL,
            source    TEXT NOT NULL,
            provider  TEXT NOT NULL,
            outcome   TEXT NOT NULL,
            articles  INTEGER NOT NULL DEFAULT 0,
            attempts  INTEGER NOT NULL DEFAULT 1,
            error     TEXT NOT NULL DEFAULT '',
            fetched_at TEXT NOT NULL,
            PRIMARY KEY (run_id, provider, source)
        )
    """)


def persist_outcomes(conn: sqlite3.Connection, outcomes: FetchOutcomes, run_id: str) -> int:
    """Append this run's outcomes (append-only; a repeated run id is ignored). Commits."""
    initialize_fetch_outcome_schema(conn)
    for r in outcomes.records:
        conn.execute("INSERT OR IGNORE INTO news_fetch_outcomes VALUES (?,?,?,?,?,?,?,?)",
                     (run_id, r.source, r.provider, r.outcome, r.articles, r.attempts, r.error, r.at))
    conn.commit()
    return len(outcomes.records)
