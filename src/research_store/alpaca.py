"""
src/research_store/alpaca.py
----------------------------
Alpaca connectors for the research store (M09, A3; D7). Endpoints and parameters as
documented on docs.alpaca.markets (read 2026-12-08, re-read 2026-12-09; URLs in
docs/quanonic/research/RESEARCH_STORE_DESIGN.md section 6):

* news:   GET https://data.alpaca.markets/v1beta1/news
          symbols, start, end, limit (max 50), sort, include_content, page_token
          -> {"news": [...], "next_page_token": ...}
* bars:   GET https://data.alpaca.markets/v2/stocks/bars
          symbols, timeframe=1Day, start, end, limit (max 10000), adjustment=raw, feed,
          asof, sort, page_token -> {"bars": {SYM: [{t,o,h,l,c,v,n,vw}]}, "next_page_token"}
* assets: GET https://paper-api.alpaca.markets/v2/assets (asset_class=us_equity; no
          status filter = all, inactive included) -> [asset, ...]
* corporate actions: GET https://data.alpaca.markets/v1/corporate-actions
          symbols, types, start, end, limit (max 1000), sort, page_token
          -> {"corporate_actions": {"forward_splits": [...], ...}, "next_page_token"}

D7: headlines only. The request always sends `include_content=false`, and the parser
keeps only id, headline, summary, author, url, symbols, created_at, updated_at and
source: a `content` or `images` field is dropped even if a response carries one.

Keys come from `_secrets/alpaca.env` (paper account); headers are built only in the
header factory and never logged. Every call goes through the shared Alpaca limiter
(150 requests/minute) and a hard budget. Part A makes no Alpaca call.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from typing import Dict, Iterable, Iterator, List, Optional

from src.research_store import local_secrets
from src.research_store.http import VendorHttp
from src.research_store.price_source import CorporateAction, ListedAsset, PriceSource, RawDailyBar
from src.research_store.rate_limit import RequestBudget, alpaca_limiter
from src.research_store.timeutil import NEW_YORK, now_utc, parse_vendor_time, vendor_time_to_store

DATA_BASE = "https://data.alpaca.markets"
PAPER_TRADING_BASE = "https://paper-api.alpaca.markets"
NEWS_PATH = "/v1beta1/news"
BARS_PATH = "/v2/stocks/bars"
ASSETS_PATH = "/v2/assets"
ACTIONS_PATH = "/v1/corporate-actions"

NEWS_PAGE_LIMIT = 50
BARS_PAGE_LIMIT = 10000
ACTIONS_PAGE_LIMIT = 1000
DEFAULT_FEED = "sip"
ALLOWED_FEEDS = ("sip", "iex")
ACTION_TYPES = ("forward_split", "reverse_split", "unit_split", "cash_dividend", "stock_dividend",
                "name_change")
#: response key -> stored action type
ACTION_KEYS = {"forward_splits": "forward_split", "reverse_splits": "reverse_split",
               "unit_splits": "unit_split", "cash_dividends": "cash_dividend",
               "stock_dividends": "stock_dividend", "name_changes": "name_change"}
NEWS_FIELDS = ("id", "headline", "summary", "author", "url", "symbols", "created_at", "updated_at", "source")


class AlpacaFormatError(ValueError):
    """A recorded or fetched Alpaca payload is not in the documented format."""


def _day(value) -> str:
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def parse_news_item(item: dict) -> dict:
    """D7 fields only. Missing required fields raise (never imputed)."""
    for key in ("id", "headline", "created_at", "updated_at"):
        if item.get(key) in (None, ""):
            raise AlpacaFormatError(f"news item without {key}")
    kept = {k: item.get(k) for k in NEWS_FIELDS}
    kept["id"] = str(kept["id"])
    kept["symbols"] = [str(s) for s in (kept.get("symbols") or [])]
    kept["created_at"] = vendor_time_to_store(kept["created_at"])
    kept["updated_at"] = vendor_time_to_store(kept["updated_at"])
    return kept


def bar_session_date(t_value: str) -> str:
    """A daily bar's `t` (RFC 3339) -> its US/Eastern trading date."""
    return parse_vendor_time(t_value).astimezone(NEW_YORK).date().isoformat()


def parse_bars_page(payload: dict) -> Iterator[RawDailyBar]:
    bars = payload.get("bars")
    if bars is None:
        return
    if not isinstance(bars, dict):
        raise AlpacaFormatError("bars is not keyed by symbol")
    for symbol, rows in bars.items():
        for row in rows or []:
            try:
                yield RawDailyBar(symbol=symbol, session_date=bar_session_date(row["t"]), open=float(row["o"]),
                                  high=float(row["h"]), low=float(row["l"]), close=float(row["c"]),
                                  volume=float(row["v"]), trade_count=row.get("n"),
                                  vwap=float(row["vw"]) if row.get("vw") is not None else None)
            except (KeyError, TypeError, ValueError):
                raise AlpacaFormatError("bar without t/o/h/l/c/v") from None


def parse_actions_page(payload: dict) -> Iterator[CorporateAction]:
    groups = payload.get("corporate_actions") or {}
    if not isinstance(groups, dict):
        raise AlpacaFormatError("corporate_actions is not an object of arrays")
    for key, rows in groups.items():
        kind = ACTION_KEYS.get(key)
        if kind is None:
            continue
        for row in rows or []:
            if kind == "name_change":
                symbol = row.get("new_symbol") or row.get("symbol")
                ex_date = row.get("process_date") or row.get("ex_date")
            else:
                symbol, ex_date = row.get("symbol"), row.get("ex_date")
            if not symbol or not ex_date:
                raise AlpacaFormatError(f"{key} entry without symbol or ex_date")
            yield CorporateAction(
                action_type=kind, symbol=symbol, ex_date=ex_date, record_date=row.get("record_date"),
                payable_date=row.get("payable_date"), process_date=row.get("process_date"),
                old_rate=_num(row.get("old_rate")), new_rate=_num(row.get("new_rate")),
                cash_amount=_num(row.get("rate")) if kind == "cash_dividend" else None,
                vendor_action_id=str(row["id"]) if row.get("id") is not None else
                (f"{row.get('old_symbol')}->{row.get('new_symbol')}" if kind == "name_change" else None))


def _num(value) -> Optional[float]:
    if value in (None, ""):
        return None
    return float(value)


def parse_asset(row: dict) -> ListedAsset:
    if not row.get("id") or not row.get("symbol"):
        raise AlpacaFormatError("asset without id or symbol")
    return ListedAsset(vendor_id=str(row["id"]), symbol=row["symbol"], name=row.get("name"),
                       exchange=row.get("exchange"), asset_class=row.get("class"), status=row.get("status"),
                       tradable=row.get("tradable"), attributes=tuple(row.get("attributes") or ()))


_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
#: What a date-only news window means (`news_window_end`). It is part of the news checkpoint scope,
#: so a window marked done under an earlier meaning is fetched again (M09 B5 review).
NEWS_WINDOW_RULE = "news-window-v2"


def news_window_start(value) -> str:
    """A date-only start -> that day's 00:00:00Z (RFC 3339 values pass through unchanged)."""
    text = _day(value)
    return f"{text}T00:00:00Z" if _DATE_ONLY.match(text) else text


def news_window_end(value) -> str:
    """
    A date-only end -> the NEXT day's 00:00:00Z, so the window covers the whole named day
    (`news-window-v2`). An item stamped exactly at that instant can appear in two adjacent
    windows; the writer stores it once (same fact hash). RFC 3339 values pass through.
    """
    text = _day(value)
    if not _DATE_ONLY.match(text):
        return text
    return f"{(date.fromisoformat(text) + timedelta(days=1)).isoformat()}T00:00:00Z"


class AlpacaClient:
    def __init__(self, *, transport, budget: RequestBudget, keys: Optional[Dict] = None, secrets_dir=None,
                 limiter=None, sleep=None, data_base: str = DATA_BASE, trading_base: str = PAPER_TRADING_BASE,
                 max_consecutive_refusals: int = 3):
        keys = keys if keys is not None else local_secrets.load_alpaca(secrets_dir)
        for name in local_secrets.ALPACA_KEYS:
            if not isinstance(keys.get(name), local_secrets.Secret) or not keys[name]:
                raise local_secrets.MissingSecretError(f"missing {name}")
        key_id, secret = keys["ALPACA_API_KEY_ID"], keys["ALPACA_API_SECRET_KEY"]

        def headers():
            return {"APCA-API-KEY-ID": key_id.reveal(), "APCA-API-SECRET-KEY": secret.reveal(),
                    "Accept": "application/json"}

        kwargs = {"sleep": sleep} if sleep else {}
        self.http = VendorHttp("alpaca", transport=transport, limiter=limiter or alpaca_limiter(), budget=budget,
                               headers_factory=headers, max_consecutive_refusals=max_consecutive_refusals,
                               **kwargs)
        self.data_base = data_base
        self.trading_base = trading_base

    def _json(self, url: str, params: dict):
        resp = self.http.get(url, params)
        if resp.status == 404:
            return None
        return resp.json()

    # ------------------------------------------------------------------ news
    def news_pages(self, *, symbols: Optional[List[str]], start: str, end: str,
                   page_token: Optional[str] = None) -> Iterator[tuple]:
        """
        Yields (items, next_page_token) per page, oldest first. A date-only `end` means the
        whole of that day (`news_window_end`): the endpoint reads a bare date as midnight at
        the START of the day, which lost every window's last day (measured in M09 B1).
        """
        start, end = news_window_start(start), news_window_end(end)
        while True:
            params = {"start": start, "end": end, "limit": str(NEWS_PAGE_LIMIT), "sort": "asc",
                      "include_content": "false"}
            if symbols:
                params["symbols"] = ",".join(symbols)
            if page_token:
                params["page_token"] = page_token
            payload = self._json(self.data_base + NEWS_PATH, params) or {}
            if "news" not in payload:
                raise AlpacaFormatError("news response without news")
            items = [parse_news_item(i) for i in payload.get("news") or []]
            page_token = payload.get("next_page_token")
            yield items, page_token
            if not page_token:
                return

    # ------------------------------------------------------------------ bars
    def bars_pages(self, *, symbols: List[str], start: str, end: str, feed: str = DEFAULT_FEED,
                   asof: Optional[str] = None, page_token: Optional[str] = None) -> Iterator[tuple]:
        if feed not in ALLOWED_FEEDS:
            raise ValueError("feed must be sip or iex")
        while True:
            params = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": start, "end": end,
                      "limit": str(BARS_PAGE_LIMIT), "adjustment": "raw", "feed": feed, "sort": "asc"}
            if asof:
                params["asof"] = asof
            if page_token:
                params["page_token"] = page_token
            payload = self._json(self.data_base + BARS_PATH, params) or {}
            bars = list(parse_bars_page(payload))
            page_token = payload.get("next_page_token")
            yield bars, page_token
            if not page_token:
                return

    # ------------------------------------------------------------------ assets
    def assets(self) -> List[ListedAsset]:
        payload = self._json(self.trading_base + ASSETS_PATH, {"asset_class": "us_equity"})
        if payload is None:
            return []
        if not isinstance(payload, list):
            raise AlpacaFormatError("assets response is not a list")
        return [parse_asset(row) for row in payload]

    # ------------------------------------------------------------------ corporate actions
    def action_pages(self, *, symbols: List[str], start: str, end: str,
                     types: Iterable[str] = ACTION_TYPES, page_token: Optional[str] = None) -> Iterator[tuple]:
        while True:
            params = {"symbols": ",".join(symbols), "types": ",".join(types), "start": start, "end": end,
                      "limit": str(ACTIONS_PAGE_LIMIT), "sort": "asc"}
            if page_token:
                params["page_token"] = page_token
            payload = self._json(self.data_base + ACTIONS_PATH, params) or {}
            actions = list(parse_actions_page(payload))
            page_token = payload.get("next_page_token")
            yield actions, page_token
            if not page_token:
                return


class AlpacaPriceSource(PriceSource):
    """`PriceSource` over `AlpacaClient` (the first implementation, A3.6)."""

    name = "alpaca"

    def __init__(self, client: AlpacaClient, feed: str = DEFAULT_FEED, asof: Optional[str] = None):
        if feed not in ALLOWED_FEEDS:
            raise ValueError("feed must be sip or iex")
        self.client = client
        self.feed = feed
        self.asof = asof

    def daily_bars(self, symbols, start, end):
        for bars, _token in self.client.bars_pages(symbols=list(symbols), start=_day(start), end=_day(end),
                                                   feed=self.feed, asof=self.asof):
            yield from bars

    def corporate_actions(self, symbols, start, end):
        for actions, _token in self.client.action_pages(symbols=list(symbols), start=_day(start), end=_day(end)):
            yield from actions

    def assets(self, include_inactive: bool = True):
        rows = self.client.assets()
        return rows if include_inactive else [a for a in rows if a.status == "active"]


# ---------------------------------------------------------------------------- ingestion
def _scope(prefix: str, symbols: Optional[List[str]], start: str, end: str) -> str:
    key = ",".join(sorted(symbols)) if symbols else "*"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{digest}:{start}:{end}"


def ingest_news(client: AlpacaClient, writer, *, symbols: Optional[List[str]], start: str, end: str,
                run_id: str) -> dict:
    # The scope names the window rule: a checkpoint written before `news-window-v2` (scope
    # "alpaca-news:...") lost the last day of its window, so it never skips or resumes a v2 window.
    # Re-fetched items are stored once (same fact hash).
    scope = _scope(f"alpaca-news-{NEWS_WINDOW_RULE}", symbols, start, end)
    counts = {"pages": 0, "items": 0, "inserted": 0, "duplicate": 0}
    latest = writer.latest_checkpoint("alpaca-news", scope)
    if latest and latest["state"] == "done":
        return {"skipped": "window already done", **counts}
    token = latest["cursor"] if latest and latest["state"] in ("in-progress", "stopped") else None
    try:
        for items, next_token in client.news_pages(symbols=symbols, start=start, end=end, page_token=token):
            counts["pages"] += 1
            stamp = now_utc()
            for item in items:
                counts["items"] += 1
                inserted = writer.add_headline(
                    benzinga_id=item["id"], headline=item["headline"], summary=item.get("summary"),
                    author=item.get("author"), url=item.get("url"), symbols=item["symbols"],
                    created_at=item["created_at"], updated_at=item["updated_at"], news_source=item.get("source"),
                    fetched_at=stamp, run_id=run_id)
                counts["inserted" if inserted else "duplicate"] += 1
            writer.checkpoint(source="alpaca-news", scope_key=scope, state="in-progress", run_id=run_id,
                              cursor=next_token, counts=counts)
    except Exception:
        writer.checkpoint(source="alpaca-news", scope_key=scope, state="stopped", run_id=run_id,
                          cursor=(writer.latest_checkpoint("alpaca-news", scope) or {}).get("cursor"),
                          counts=counts)
        raise
    writer.checkpoint(source="alpaca-news", scope_key=scope, state="done", run_id=run_id, counts=counts)
    return counts


def ingest_bars(source: PriceSource, writer, *, symbols: List[str], start: str, end: str, run_id: str) -> dict:
    scope = _scope(f"{source.name}-bars-{source.feed}", symbols, start, end)
    counts = {"bars": 0, "inserted": 0, "duplicate": 0}
    latest = writer.latest_checkpoint(f"{source.name}-bars", scope)
    if latest and latest["state"] == "done":
        return {"skipped": "window already done", **counts}
    vintage = now_utc()[:10]
    try:
        batch = []
        for bar in source.daily_bars(symbols, start, end):
            batch.append(bar.as_row())
            if len(batch) >= 5000:
                result = writer.add_bars(source=source.name, feed=source.feed, bars=batch, fetched_at=now_utc(),
                                         vintage=vintage, run_id=run_id)
                counts["bars"] += len(batch)
                counts["inserted"] += result["inserted"]
                counts["duplicate"] += result["duplicate"]
                batch = []
        if batch:
            result = writer.add_bars(source=source.name, feed=source.feed, bars=batch, fetched_at=now_utc(),
                                     vintage=vintage, run_id=run_id)
            counts["bars"] += len(batch)
            counts["inserted"] += result["inserted"]
            counts["duplicate"] += result["duplicate"]
    except Exception:
        writer.checkpoint(source=f"{source.name}-bars", scope_key=scope, state="stopped", run_id=run_id,
                          counts=counts)
        raise
    writer.checkpoint(source=f"{source.name}-bars", scope_key=scope, state="done", run_id=run_id, counts=counts)
    return counts


def ingest_actions(source: PriceSource, writer, *, symbols: List[str], start: str, end: str,
                   run_id: str) -> dict:
    scope = _scope(f"{source.name}-actions", symbols, start, end)
    counts = {"actions": 0, "inserted": 0, "duplicate": 0, "name_changes": 0}
    latest = writer.latest_checkpoint(f"{source.name}-actions", scope)
    if latest and latest["state"] == "done":
        return {"skipped": "window already done", **counts}
    try:
        for action in source.corporate_actions(symbols, start, end):
            counts["actions"] += 1
            stamp = now_utc()
            if action.action_type == "name_change":
                counts["name_changes"] += 1
            inserted = writer.add_corporate_action(
                source=source.name, action_type=action.action_type, symbol=action.symbol, ex_date=action.ex_date,
                record_date=action.record_date, payable_date=action.payable_date,
                process_date=action.process_date, old_rate=action.old_rate, new_rate=action.new_rate,
                cash_amount=action.cash_amount, vendor_action_id=action.vendor_action_id, fetched_at=stamp,
                run_id=run_id)
            counts["inserted" if inserted else "duplicate"] += 1
    except Exception:
        writer.checkpoint(source=f"{source.name}-actions", scope_key=scope, state="stopped", run_id=run_id,
                          counts=counts)
        raise
    writer.checkpoint(source=f"{source.name}-actions", scope_key=scope, state="done", run_id=run_id,
                      counts=counts)
    return counts


def ingest_assets(source: PriceSource, writer, *, run_id: str) -> dict:
    """The asset master, inactive included. Knowable at fetch (current-state data)."""
    from src.research_store.universe import classify_alpaca_asset
    counts = {"assets": 0, "inserted": 0, "inactive": 0}
    stamp = now_utc()
    for asset in source.assets(include_inactive=True):
        counts["assets"] += 1
        if asset.status == "inactive":
            counts["inactive"] += 1
        security_type, basis = classify_alpaca_asset(asset)
        inserted = writer.add_security(
            source=source.name, security_key=f"{source.name}:{asset.vendor_id}", symbol=asset.symbol,
            name=asset.name, security_type=security_type, type_basis=basis, exchange=asset.exchange,
            status=asset.status, attributes={"class": asset.asset_class, "tradable": asset.tradable,
                                             "attributes": list(asset.attributes)},
            fetched_at=stamp, knowable_at=stamp, run_id=run_id)
        counts["inserted"] += inserted
        writer.add_symbol_interval(source=source.name, symbol=asset.symbol,
                                   security_key=f"{source.name}:{asset.vendor_id}", vendor_id=asset.vendor_id,
                                   basis="vendor-asset-master-current", fetched_at=stamp, knowable_at=stamp,
                                   run_id=run_id)
    writer.checkpoint(source=f"{source.name}-assets", scope_key="assets", state="done", run_id=run_id,
                      counts=counts)
    return counts


__all__ = ["AlpacaClient", "AlpacaPriceSource", "AlpacaFormatError", "parse_news_item", "parse_bars_page",
           "news_window_start", "news_window_end", "NEWS_WINDOW_RULE",
           "parse_actions_page", "parse_asset", "bar_session_date", "ingest_news", "ingest_bars",
           "ingest_actions", "ingest_assets"]
