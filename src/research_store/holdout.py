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


#: The New York (US/Eastern) zone of the seal dates; loaded lazily so importing the seal stays cheap.
_NEW_YORK = None
SEAL_DATE_RULE = "seal-date-ny-max-v1"


def _new_york():
    global _NEW_YORK
    if _NEW_YORK is None:
        from zoneinfo import ZoneInfo
        _NEW_YORK = ZoneInfo("America/New_York")
    return _NEW_YORK


def _ny_max(written: date, moment: datetime) -> date:
    """`seal-date-ny-max-v1` (M10A2): the LATER of the date as written and the New York date of the moment, so
    a time zone can never move a holdout moment back into development (fail closed)."""
    return max(written, moment.astimezone(_new_york()).date())


def _d(value) -> date:
    """
    The seal date of `value` (M10A2 hardening, never weaker than the M10A rule):
    * a `date` is used as is; a naive `datetime` by its own date (as before);
    * a time-zone-aware `datetime`, and text with a time carrying `Z` or an offset, by the later of the date as
      written and its New York date (`2025-11-30T23:30:00-10:00` is 2025-12-01 in New York: holdout);
    * text with a time must parse completely (`2025-11-30Tjunk` is refused); a time without a zone keeps its
      written date;
    * every other form is refused: compact `20251130`, SEC `20251201160512` acceptance stamps, week dates,
      epoch numbers (int, float, bool or digit text).
    """
    if isinstance(value, bool) or isinstance(value, (int, float)):
        raise SealedReadError(f"{SEAL_VERSION}: an epoch number is not a date (write YYYY-MM-DD)")
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            return value.date()
        return _ny_max(value.date(), value)
    if isinstance(value, date):
        return value
    text = str(value)
    if not _CANONICAL.match(text):
        raise SealedReadError(f"{SEAL_VERSION}: a date must be written YYYY-MM-DD")
    written = date.fromisoformat(text[:10])
    if len(text) == 10:
        return written
    stamp = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        moment = datetime.fromisoformat(stamp)
    except ValueError:
        raise SealedReadError(f"{SEAL_VERSION}: a date-time must be ISO 8601 (YYYY-MM-DDTHH:MM:SS[Z|+HH:MM])") from None
    if moment.tzinfo is None or moment.utcoffset() is None:
        return written
    return _ny_max(written, moment)


def seal_date(value) -> date:
    """The public form of `_d`: the seal date of a date, a date-time or store text (refuses other forms)."""
    return _d(value)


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
    Text dates must be canonical (`_d`); the start is checked too, so a malformed start fails closed. A range whose
    start seals AFTER its end is refused (M10A2 review F5: `2026-11-30T23:00:00-10:00`..`2026-11-30` was admitted
    although its start is a post-window moment).
    """
    lo = _d(start) if start is not None else None
    hi = _d(end) if end is not None else date.max
    if lo is not None and lo > hi:
        raise SealedReadError(f"{SEAL_VERSION}: {what}: the range starts after it ends (sealed dates)")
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


__all__ = ["SEAL_VERSION", "SEAL_DATE_RULE", "seal_date", "DEV_START", "DEV_END", "HOLDOUT_START", "HOLDOUT_END", "M10_LAST_DATE",
           "SealedReadError", "UnsealToken", "guard_range", "guard_rows", "intersects_holdout", "period_of",
           "horizon_allowed", "HORIZON_RULE"]
