"""
src/execution/adapters/ibkr/pacing.py
---------------------------------------------
One request budget per gateway, shared by every process on the host
(Mission M02, G9; backlog QB-177).

WHY
-------
The Client Portal transport paced itself with an in-memory deque, one
per process. Capture, the loop and an operator CLI talking to the same
gateway each spent the full 50/minute, and IBKR's pacing errors then hit
whichever request came next -- possibly an order-status query during
UNKNOWN resolution.

HOW
-------
A small JSON file of request timestamps per `host:port`, in the system
temporary directory (outside the repository), guarded by an exclusive
lock file. `acquire()` prunes stamps older than 60 s and refuses, without
sending, when the shared budget is exhausted. A lock that cannot be taken
within `LOCK_TIMEOUT_SECONDS` refuses too (fail closed); a lock older
than `STALE_LOCK_SECONDS` is presumed abandoned by a crashed process.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from typing import Optional

LOCK_TIMEOUT_SECONDS = 2.0
STALE_LOCK_SECONDS = 10.0
WINDOW_SECONDS = 60.0


class PacingRefused(Exception):
    """The shared budget is exhausted or could not be checked; nothing was sent."""


class SharedPacingBudget:
    def __init__(self, host: str, port: int, per_minute: int,
                 directory: Optional[str] = None):
        safe_host = re.sub(r"[^A-Za-z0-9_.-]", "_", str(host or "localhost"))
        base = directory or tempfile.gettempdir()
        self.path = os.path.join(base, f"marketlens-ibkr-pacing-{safe_host}-{int(port)}.json")
        self.lock_path = self.path + ".lock"
        self.per_minute = int(per_minute)

    @contextmanager
    def _locked(self):
        deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
        handle = None
        while handle is None:
            try:
                handle = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.lock_path) > STALE_LOCK_SECONDS:
                        os.remove(self.lock_path)
                        continue
                except OSError:
                    pass
                if time.monotonic() > deadline:
                    raise PacingRefused("the shared pacing lock could not be taken; "
                                        "the request was not sent")
                time.sleep(0.01)
        try:
            yield
        finally:
            os.close(handle)
            try:
                os.remove(self.lock_path)
            except OSError:
                pass

    def _read(self) -> list:
        try:
            with open(self.path, encoding="utf-8") as stream:
                data = json.load(stream)
            return [float(x) for x in data] if isinstance(data, list) else []
        except (OSError, ValueError, TypeError):
            return []

    def acquire(self, now_epoch: Optional[float] = None) -> int:
        """Spend one request of the shared budget; returns the count in the window."""
        now = time.time() if now_epoch is None else float(now_epoch)
        try:
            return self._acquire(now)
        except OSError as error:
            # M02 (review finding 15): a budget that cannot be read or written
            # refuses, and the request is not sent.
            raise PacingRefused(f"the shared pacing budget could not be updated "
                                f"({type(error).__name__}); the request was not sent")

    def _acquire(self, now: float) -> int:
        with self._locked():
            stamps = [s for s in self._read() if s > now - WINDOW_SECONDS]
            if len(stamps) >= self.per_minute:
                raise PacingRefused(f"the shared budget of {self.per_minute}/min for this "
                                    f"gateway is exhausted; the request was not sent")
            stamps.append(now)
            temp = self.path + ".tmp"
            with open(temp, "w", encoding="utf-8") as stream:
                json.dump(stamps, stream)
            os.replace(temp, self.path)
            return len(stamps)
