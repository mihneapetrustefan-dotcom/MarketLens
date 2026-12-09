"""
Shared test helpers for the M09 research-store tests. Everything is synthetic: stores
live in temporary folders, transports replay recorded-format payloads, and the secret
values are fake placeholders created by the tests themselves.
"""

import json
import os
import shutil
import tempfile
import urllib.parse

from src.research_store import local_secrets
from src.research_store.http import HttpResponse
from src.research_store.rate_limit import RateLimiter

FAKE_CONTACT = "research-desk@example.org"
FAKE_KEY_ID = "fake-key-id-for-tests"
FAKE_SECRET = "fake-secret-for-tests"


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def fake_limiter(max_requests=1000, per_seconds=1.0, clock=None):
    clock = clock or FakeClock()
    return RateLimiter(max_requests, per_seconds, clock=clock.clock, sleep=clock.sleep)


class FakeTransport:
    """
    Replays responses by URL path (FIFO per path; the last one repeats). Records each
    call's path, params and HEADER NAMES (values are kept apart, for leak assertions only).
    """

    def __init__(self, routes=None):
        self.routes = {k: list(v) for k, v in (routes or {}).items()}
        self.calls = []
        self.header_values = []

    def add(self, path, *responses):
        self.routes.setdefault(path, []).extend(responses)

    def get(self, url, headers, params=None):
        path = urllib.parse.urlparse(url).path
        self.calls.append({"path": path, "params": dict(params or {}), "header_names": sorted(headers)})
        self.header_values.append(dict(headers))
        queue = self.routes.get(path)
        if not queue:
            return HttpResponse(404, b"")
        response = queue.pop(0) if len(queue) > 1 else queue[0]
        if callable(response):
            return response(url, headers, params)
        return response


def ok_json(payload, status=200, headers=None):
    return HttpResponse(status, json.dumps(payload).encode("utf-8"), headers or {})


def ok_text(text, status=200):
    return HttpResponse(status, text.encode("utf-8"), {})


def fake_sec_contact():
    return local_secrets.Secret(FAKE_CONTACT)


def fake_alpaca_keys():
    return {"ALPACA_API_KEY_ID": local_secrets.Secret(FAKE_KEY_ID),
            "ALPACA_API_SECRET_KEY": local_secrets.Secret(FAKE_SECRET)}


class TempDir:
    def __init__(self):
        self.path = tempfile.mkdtemp(prefix="m09_rs_")

    def join(self, *parts):
        return os.path.join(self.path, *parts)

    def cleanup(self):
        shutil.rmtree(self.path, ignore_errors=True)
