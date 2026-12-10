"""
src/research_store/alpaca_stream.py
-----------------------------------
Alpaca real-time news WebSocket client SKELETON (M09, A3.4). DESIGN ONLY: tested on
recorded frames; never connected, never scheduled in M09, and no WebSocket library is
added. A later mission supplies a `connection` object with `send(text)` and `recv()`.

Protocol (docs.alpaca.markets "Real-time News", read 2026-12-08):

* URL `wss://stream.data.alpaca.markets/v1beta1/news`;
* server: `[{"T":"success","msg":"connected"}]`;
* client: `{"action":"auth","key":...,"secret":...}` within 10 s;
* server: `[{"T":"success","msg":"authenticated"}]`;
* client: `{"action":"subscribe","news":["*"]}` (or symbols);
* server: `[{"T":"subscription","news":[...]}]`, then news frames `{"T":"n", ...}`;
* errors: `{"T":"error","code":...,"msg":...}` (e.g. 406 connection limit exceeded).

News frames are reduced to the D7 fields (`alpaca.parse_news_item`); `content` is dropped.
The auth message holds the keys: it is passed straight to `connection.send` and never
logged, returned or stored.
"""

from __future__ import annotations

import json
from typing import Iterable, List, Optional

from src.research_store import local_secrets
from src.research_store.alpaca import parse_news_item

STREAM_URL = "wss://stream.data.alpaca.markets/v1beta1/news"


class StreamError(RuntimeError):
    """A protocol or server error (the message carries the code, never a key)."""


def subscribe_message(symbols: Optional[Iterable[str]] = None) -> str:
    return json.dumps({"action": "subscribe", "news": list(symbols) if symbols else ["*"]})


def parse_frames(text: str) -> List[dict]:
    payload = json.loads(text)
    if isinstance(payload, dict):
        payload = [payload]
    if not isinstance(payload, list):
        raise StreamError("frame is not a JSON array")
    return payload


class NewsStreamClient:
    """connected -> authenticated -> subscribed -> news. One connection per account."""

    def __init__(self, connection, keys: dict, symbols: Optional[List[str]] = None):
        for name in local_secrets.ALPACA_KEYS:
            if not isinstance(keys.get(name), local_secrets.Secret) or not keys[name]:
                raise local_secrets.MissingSecretError(f"missing {name}")
        self._connection = connection
        self._keys = keys
        self._symbols = symbols
        self.state = "new"

    def _send_auth(self) -> None:
        self._connection.send(json.dumps({"action": "auth",
                                          "key": self._keys["ALPACA_API_KEY_ID"].reveal(),
                                          "secret": self._keys["ALPACA_API_SECRET_KEY"].reveal()}))

    def handle(self, text: str) -> List[dict]:
        """Process one received frame; returns the D7 news items it carried."""
        news = []
        for message in parse_frames(text):
            kind = message.get("T")
            if kind == "error":
                self.state = "error"
                raise StreamError(f"stream error code {message.get('code')}")
            if kind == "success" and message.get("msg") == "connected" and self.state == "new":
                self._send_auth()
                self.state = "authenticating"
            elif kind == "success" and message.get("msg") == "authenticated" and self.state == "authenticating":
                self._connection.send(subscribe_message(self._symbols))
                self.state = "subscribing"
            elif kind == "subscription" and self.state == "subscribing":
                self.state = "subscribed"
            elif kind == "n":
                if self.state != "subscribed":
                    raise StreamError("news frame before subscription")
                news.append(parse_news_item(message))
        return news

    def run(self, max_frames: int) -> List[dict]:
        """Read up to `max_frames` frames (bounded: there is no unbounded loop here)."""
        collected = []
        for _ in range(max_frames):
            collected.extend(self.handle(self._connection.recv()))
        return collected
