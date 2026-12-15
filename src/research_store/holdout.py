"""
src/research_store/holdout.py
-----------------------------
M10A (E9): the sealed holdout and the M10 data window, blocked IN CODE.

* Development period: 2016-01-01 .. 2025-11-30 (US/Eastern dates).
* Sealed holdout:     2025-12-01 .. 2026-11-30. Every reader path that returns prices,
  returns or outcomes for a date in the holdout REFUSES unless the caller presents an
  unseal token for the EXACT pre-registration hash AND the store holds the one matching
  row in `rs_unseal_log` (written only by `scripts/research_unseal_holdout.py`).
* After 2026-11-30:   not used in M10. The M10 engines refuse it.

The dates are constants here, not rows in a store: a store without the seal row is still
sealed (fail closed). `rs_holdout_seal` only RECORDS the seal in each store.

A development event whose horizon would cross into the holdout is excluded (rule
`holdout-horizon-v1`: never truncated, never allowed to read a holdout price).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

SEAL_VERSION = "holdout-seal-m10-v1"
DEV_START = date(2016, 1, 1)
DEV_END = date(2025, 11, 30)
HOLDOUT_START = date(2025, 12, 1)
HOLDOUT_END = date(2026, 11, 30)
M10_LAST_DATE = HOLDOUT_END
HORIZON_RULE = "holdout-horizon-v1"


class SealedReadError(RuntimeError):
    """A read of sealed holdout (or post-window) data was refused. The message names the rule only."""


#: A date given as text must be the canonical `YYYY-MM-DD` (optionally followed by a time after `T` or a
#: space). Readers compare these strings with stored `YYYY-MM-DD` text in SQL, so a form that
#: `date.fromisoformat` also accepts (`20251130`, `2025-W48-7`) would pass the seal check here and then
#: select a different range there. Any other form is refused (M10A B3 review, finding F1).
_CANONICAL = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ].*)?\Z", re.S)


def _d(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value)
    if not _CANONICAL.match(text):
        raise SealedReadError(f"{SEAL_VERSION}: a date must be written YYYY-MM-DD")
    return date.fromisoformat(text[:10])


def period_of(day) -> str:
    """`development`, `holdout`, `pre-window` or `post-window` for a US/Eastern date."""
    d = _d(day)
    if d < DEV_START:
        return "pre-window"
    if d <= DEV_END:
        return "development"
    if d <= HOLDOUT_END:
        return "holdout"
    return "post-window"


def intersects_holdout(start, end) -> bool:
    """True if the closed date range [start, end] (None = unbounded) touches the holdout."""
    lo = _d(start) if start is not None else date.min
    hi = _d(end) if end is not None else date.max
    return lo <= HOLDOUT_END and hi >= HOLDOUT_START


@dataclass(frozen=True)
class UnsealToken:
    """What a caller presents to read the holdout: the pre-registration hash it was unsealed for."""
    prereg_sha256: str

    def __post_init__(self):
        text = (self.prereg_sha256 or "").lower()
        if len(text) != 64 or any(c not in "0123456789abcdef" for c in text):
            raise SealedReadError("an unseal token needs a 64-hex pre-registration hash")


def guard_range(start, end, *, unsealed: bool, what: str = "prices") -> None:
    """
    Refuse a read of `what` over [start, end] that touches the holdout without a valid
    unseal, or that reaches past the M10 window. `unsealed` must come from the reader's
    check of `rs_unseal_log` for the exact hash (never from the caller's word alone).
    Text dates must be canonical (`_d`); the start is checked too, so a malformed start fails closed.
    """
    if start is not None:
        _d(start)
    hi = _d(end) if end is not None else date.max
    if hi > M10_LAST_DATE:
        raise SealedReadError(f"{SEAL_VERSION}: {what} after {M10_LAST_DATE.isoformat()} are not used in M10")
    if intersects_holdout(start, end) and not unsealed:
        raise SealedReadError(f"{SEAL_VERSION}: {what} in the sealed holdout "
                              f"{HOLDOUT_START.isoformat()}..{HOLDOUT_END.isoformat()} need a valid unseal")


def guard_rows(rows, *, unsealed: bool, what: str = "prices", key: str = "session_date") -> list:
    """
    Row-level check after a read (defence in depth beside `guard_range`): refuse if any returned row is
    dated in the sealed holdout without a valid unseal, or after the M10 window. Returns the rows.
    """
    rows = list(rows)
    for row in rows:
        period = period_of(row[key])
        if period == "post-window":
            raise SealedReadError(f"{SEAL_VERSION}: {what} after {M10_LAST_DATE.isoformat()} are not used in M10")
        if period == "holdout" and not unsealed:
            raise SealedReadError(f"{SEAL_VERSION}: {what} in the sealed holdout "
                                  f"{HOLDOUT_START.isoformat()}..{HOLDOUT_END.isoformat()} need a valid unseal")
    return rows


def horizon_allowed(entry_session, exit_session, *, unsealed: bool) -> Optional[str]:
    """None if a development event's [entry, exit] window may be read; else the exclusion reason."""
    if period_of(entry_session) == "development" and period_of(exit_session) != "development":
        return f"{HORIZON_RULE}:horizon-crosses-holdout"
    if (period_of(entry_session) == "holdout" or period_of(exit_session) == "holdout") and not unsealed:
        return f"{HORIZON_RULE}:sealed"
    if _d(exit_session) > M10_LAST_DATE:
        return f"{HORIZON_RULE}:post-window"
    return None


__all__ = ["SEAL_VERSION", "DEV_START", "DEV_END", "HOLDOUT_START", "HOLDOUT_END", "M10_LAST_DATE",
           "SealedReadError", "UnsealToken", "guard_range", "guard_rows", "intersects_holdout", "period_of",
           "horizon_allowed", "HORIZON_RULE"]
