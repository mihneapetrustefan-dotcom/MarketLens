"""
src/impact/polygon_connector.py
------------------------------------
Licensed market data connector: Polygon.io (rebranded "Massive" as of
October 2025 — same API, same keys, new company name).

WHY THIS EXISTS: the Phase 6 audit flagged yfinance as an unofficial,
unsupported scraping library — acceptable for a dashboard, a real risk
for event studies whose correctness the whole quant layer depends on.
This connector is the recommended replacement path: a licensed
provider, with genuinely split/dividend-adjusted daily bars, on a free
tier that fits this project's batch (cron-scheduled, not live-trading)
usage pattern.

FREE TIER, VERIFIED AUGUST 2026: 5 requests/minute, end-of-day +
15-minute-delayed data, no credit card required. Sign up at
massive.com (Polygon.io's new home — the old domain redirects there).

WHAT THIS PRODUCES: `Candle` objects from src/impact/engine.py directly
— this connector's whole job is being a second source for the SAME
canonical shape the engine already consumes, so switching from
yfinance to this (or running both side by side) requires no change to
any calculation code.

RATE LIMITING: the free tier's 5/minute cap is enforced client-side via
the same RateLimiter already built for Phase 2's news providers
(src/news/providers.py) — reused rather than reimplemented, so there
is exactly one rate-limiting pattern in the codebase.
"""

import os
import json
import logging
from datetime import datetime, timezone, date
from urllib.request import urlopen
from urllib.parse import urlencode
from typing import Any, Dict, List, Optional

from src.impact.engine import Candle
from src.news.providers import RateLimiter

logger = logging.getLogger("marketlens.impact.polygon_connector")


class FetchResult:
    """
    M03 (WP-3, QB-061): a fetch WITH its outcome. `ok=False` (403, 429, 5xx,
    network error, unexpected status) must never be recorded as coverage;
    `ok=True` with no candles is a genuine empty answer.
    """

    __slots__ = ("ok", "candles", "reason", "http_status", "detail")

    def __init__(self, ok: bool, candles: list, reason: str, http_status: Optional[int] = None,
                 detail: str = ""):
        self.ok, self.candles, self.reason = ok, candles, reason
        self.http_status, self.detail = http_status, detail

    def __repr__(self) -> str:
        return f"FetchResult(ok={self.ok}, n={len(self.candles)}, reason={self.reason!r})"
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)

_BASE_URL = "https://api.polygon.io"


def normalize_ticker_for_polygon(ticker: str, asset_class: str) -> Optional[str]:
    """
    Convert a MarketLens instrument ticker into the exact symbol
    Polygon's aggregates endpoint expects.

    Mirrors market_data.py's normalize_ticker_for_yfinance — same
    reasoning, different provider convention:

    - stocks: bare ticker, unchanged.
    - crypto: Polygon requires the "X:" prefix plus a quote currency,
      e.g. "BTC" -> "X:BTCUSD". A bare "BTC" is not a valid Polygon
      ticker at all (unlike yfinance, which at least resolves it,
      sometimes to the wrong instrument) — get_daily_candles would
      simply return an empty result.
    - bvb: returns None. Polygon's coverage is US/global-listed
      equities; Bucharest Exchange tickers are not covered on the free
      tier as of this writing. Same honest gap as yfinance's BVB
      exclusion — callers must skip rather than guess.

    Args:
        ticker: bare ticker as stored in `instruments.ticker`.
        asset_class: instruments.asset_class value — "stocks", "etf",
            "forex", "crypto", or "bvb".

    Returns:
        The symbol to query Polygon with, or None if this asset class
        is not reliably queryable at all.
    """
    if asset_class == "crypto":
        return f"X:{ticker}USD"
    if asset_class == "bvb":
        return None
    return ticker


class PolygonConnector:
    """Fetches split/dividend-adjusted daily bars from Polygon.io (Massive) and returns them as Candles."""

    def __init__(self, api_key: Optional[str] = None, min_interval_seconds: float = 12.5):
        """
        Args:
            api_key: Polygon/Massive API key. Defaults to the
                POLYGON_API_KEY environment variable — never hardcode a
                real key.
            min_interval_seconds: client-side pacing between requests.
                Default 12.5s comfortably respects the free tier's
                5-calls-per-minute limit (12s would be the exact bound;
                the small margin absorbs clock jitter).
        """
        self.api_key = api_key if api_key is not None else os.environ.get("POLYGON_API_KEY")
        self._rate_limiter = RateLimiter(min_interval_seconds=min_interval_seconds)

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def fetch_daily_bars_raw(self, ticker: str, from_date: date, to_date: date) -> Any:
        """
        Perform the actual HTTP GET against Polygon's aggregates
        endpoint, requesting SPLIT/DIVIDEND-ADJUSTED bars explicitly
        (`adjusted=true`) — this is the single parameter that fixes the
        Phase 6 audit's corporate-actions concern; omitting it would
        silently return raw, unadjusted prices.

        Isolated as its own method, same pattern as every other
        network call in this project, so tests can mock it with no
        real request.
        """
        self._rate_limiter.wait()
        params = urlencode({"adjusted": "true", "sort": "asc", "limit": 5000, "apiKey": self.api_key})
        url = (f"{_BASE_URL}/v2/aggs/ticker/{ticker}/range/1/day/"
               f"{from_date.isoformat()}/{to_date.isoformat()}?{params}")
        with urlopen(url, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))

    # ---------------- M03 (WP-3, QB-061): fetches WITH an outcome ----------------

    def _result(self, fetch, ticker: str, kind: str) -> "FetchResult":
        if not self.is_configured():
            return FetchResult(False, [], "not_configured")
        try:
            data = fetch()
        except Exception as exc:  # noqa: BLE001 -- reported as a FAILED fetch, never as data
            status = getattr(exc, "code", None) or getattr(exc, "status", None)
            reason = "forbidden" if status == 403 else ("rate_limited" if status == 429 else "error")
            logger.error("Polygon %s fetch failed for '%s': %s", kind, ticker, exc)
            return FetchResult(False, [], reason, status if isinstance(status, int) else None, str(exc)[:300])
        if not isinstance(data, dict) or data.get("status") not in ("OK", "DELAYED"):
            status = data.get("status") if isinstance(data, dict) else type(data).__name__
            logger.warning("Polygon returned an unexpected status for '%s' (%s): %s", ticker, kind, status)
            return FetchResult(False, [], "unexpected_status", None, str(status)[:300])
        candles = [c for c in (self._bar_to_candle(bar) for bar in data.get("results") or []) if c]
        return FetchResult(True, candles, "ok" if candles else "ok_empty")

    def fetch_daily_result(self, ticker: str, from_date: date, to_date: date) -> "FetchResult":
        """Daily bars WITH the fetch outcome: a 403/429/5xx/network error is `ok=False`."""
        return self._result(lambda: self.fetch_daily_bars_raw(ticker, from_date, to_date), ticker, "daily")

    def fetch_minute_result(self, ticker: str, from_moment: datetime, to_moment: datetime) -> "FetchResult":
        """Minute bars WITH the fetch outcome (QB-061: the TD-25 SPY 403 is a failure, not coverage)."""
        return self._result(lambda: self.fetch_minute_bars_raw(ticker, from_moment, to_moment), ticker, "minute")

    def get_daily_candles(self, ticker: str, from_date: date, to_date: date) -> List[Candle]:
        """
        Fetch and convert daily bars into Candles, ready for the Phase
        6 EventStudyEngine.

        Returns an EMPTY list on any failure — missing configuration,
        network error, or an unexpected response shape — never raises
        and never fabricates a bar. An empty result upstream becomes an
        INSUFFICIENT_HISTORY data-quality issue on the study, which is
        the correct, visible failure mode (spec §26).
        """
        if not self.is_configured():
            return []
        try:
            data = self.fetch_daily_bars_raw(ticker, from_date, to_date)
        except Exception as exc:  # noqa: BLE001 — one bad ticker must not break a batch
            logger.error("Polygon fetch failed for '%s': %s", ticker, exc)
            return []

        if not isinstance(data, dict) or data.get("status") not in ("OK", "DELAYED"):
            logger.warning("Polygon returned an unexpected status for '%s': %s",
                            ticker, data.get("status") if isinstance(data, dict) else type(data))
            return []

        candles = []
        for bar in data.get("results") or []:
            candle = self._bar_to_candle(bar)
            if candle:
                candles.append(candle)
        return candles

    def _bar_to_candle(self, bar: Dict[str, Any]) -> Optional[Candle]:
        """
        Convert one Polygon aggregate bar into a Candle.

        Polygon's `c` (close) field IS the adjusted close when
        `adjusted=true` was requested — so it is deliberately mapped
        onto BOTH Candle.close and Candle.adjusted_close. Setting
        adjusted_close explicitly (rather than leaving it None) is what
        makes Candle.uses_adjusted report True and Candle.price prefer
        it, matching this connector's whole purpose.
        """
        timestamp_ms = bar.get("t")
        if timestamp_ms is None:
            return None
        try:
            timestamp = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
        except (ValueError, OSError, OverflowError):
            return None

        close = bar.get("c")
        return Candle(
            timestamp=timestamp,
            open_=bar.get("o"),
            high=bar.get("h"),
            low=bar.get("l"),
            close=close,
            volume=bar.get("v"),
            adjusted_close=close,   # 'c' is already split/dividend-adjusted when adjusted=true
        )

    def fetch_minute_bars_raw(self, ticker: str, from_moment: datetime, to_moment: datetime) -> Any:
        """
        Same as fetch_daily_bars_raw but at 1-minute granularity.

        Polygon's aggregates endpoint takes the same shape for any
        timespan — only the URL segment changes from 'day' to 'minute'.
        The free Basic plan includes minute-level history (roughly two
        years at the time this was written), which is what makes this
        connector able to replace a cache built against yfinance's
        60-day intraday limit.
        """
        self._rate_limiter.wait()
        params = urlencode({"adjusted": "true", "sort": "asc", "limit": 5000, "apiKey": self.api_key})
        from_ms = int(from_moment.timestamp() * 1000)
        to_ms = int(to_moment.timestamp() * 1000)
        url = (f"{_BASE_URL}/v2/aggs/ticker/{ticker}/range/1/minute/"
               f"{from_ms}/{to_ms}?{params}")
        with urlopen(url, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))

    def get_minute_candles(self, ticker: str, from_moment: datetime, to_moment: datetime) -> List[Candle]:
        """
        Fetch and convert minute bars into Candles.

        Same failure contract as get_daily_candles: never raises,
        returns an empty list on any problem, which becomes a visible
        data-quality issue upstream rather than a fabricated bar.
        """
        if not self.is_configured():
            return []
        try:
            data = self.fetch_minute_bars_raw(ticker, from_moment, to_moment)
        except Exception as exc:  # noqa: BLE001 — one bad ticker must not break a batch
            logger.error("Polygon minute fetch failed for '%s': %s", ticker, exc)
            return []

        if not isinstance(data, dict) or data.get("status") not in ("OK", "DELAYED"):
            logger.warning("Polygon returned an unexpected status for '%s' (minute): %s",
                            ticker, data.get("status") if isinstance(data, dict) else type(data))
            return []

        candles = []
        for bar in data.get("results") or []:
            candle = self._bar_to_candle(bar)
            if candle:
                candles.append(candle)
        return candles

    def get_daily_candles_batch(self, tickers: List[str], from_date: date, to_date: date) -> Dict[str, List[Candle]]:
        """
        Fetch candles for several tickers. Sequential, rate-limited —
        the free tier has no batch/multi-symbol endpoint, so this is
        genuinely N requests, paced by the same limiter as every
        individual call.
        """
        result = {}
        for ticker in tickers:
            result[ticker] = self.get_daily_candles(ticker, from_date, to_date)
        return result
