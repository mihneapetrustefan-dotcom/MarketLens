"""
src/research_store/symbols.py
-----------------------------
M10A2 WP2: `symbol-validity-v1`, a pure rule deciding whether a raw trading symbol read from an SEC
cover (`dei:TradingSymbol`) may form a ticker link. Design: docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md §3.

Accepted (the normal US listed forms): 1 to 5 ASCII letters, optionally ONE class suffix of 1 or 2
letters after a `.` or a `-` (`BRK.B`, `BF-B`, `GOOGL`). Case and surrounding whitespace are
normalized; the canonical internal form is upper case with `.` as the class separator (`BF-B` ->
`BF.B`, as the vendor writes it).

Rejected, each with a recorded reason, and kept only as evidence (never a link):
  `empty`               nothing after normalization;
  `placeholder`         N/A, NA, NONE, NIL, `-`, `--`, a dash, TBD, `*`;
  `non-ascii`           any non-ASCII character, including U+FFFD (the replacement character);
  `non-printable`       a control character;
  `contains-space`      a space left after normalization (`PG 20`, `ACAH WS`);
  `too-long`            longer than the rule allows (5 letters + a 2-letter suffix);
  `unclassifiable`      anything else (digits as in note symbols `PG20`, punctuation, two suffixes).

Whether a line is a common stock is decided by the class title (`class-key-v3`), never by the symbol.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional, Tuple

RULE_VERSION = "symbol-validity-v1"
MAX_BASE_LETTERS = 5
MAX_SUFFIX_LETTERS = 2
MAX_LENGTH = MAX_BASE_LETTERS + 1 + MAX_SUFFIX_LETTERS

_PLACEHOLDERS = {"N/A", "NA", "N.A.", "NONE", "NIL", "NULL", "-", "--", "---", "TBD", "*", "**", "***"}
_DASHES = "‐‑‒–—―−"
_VALID = re.compile(r"\A([A-Z]{1,%d})(?:[.\-]([A-Z]{1,%d}))?\Z" % (MAX_BASE_LETTERS, MAX_SUFFIX_LETTERS))

REASONS = ("empty", "placeholder", "non-ascii", "non-printable", "contains-space", "too-long", "unclassifiable")


def check_symbol(raw: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """(canonical symbol, None) when `raw` may form a link, else (None, reason). Pure; never raises."""
    if raw is None:
        return None, "empty"
    text = str(raw)
    if any(unicodedata.category(ch) == "Cc" and ch not in "\t\n\r" for ch in text):
        return None, "non-printable"
    text = text.strip()
    if not text:
        return None, "empty"
    if text.upper() in _PLACEHOLDERS or all(ch in "-*" + _DASHES for ch in text):
        return None, "placeholder"
    if any(ord(ch) > 127 for ch in text):
        return None, "non-ascii"
    if any(ch in "\t\n\r" for ch in text):
        return None, "non-printable"
    text = text.upper()
    if " " in text:
        return None, "contains-space"
    if len(text) > MAX_LENGTH:
        return None, "too-long"
    match = _VALID.match(text)
    if not match:
        return None, "unclassifiable"
    base, suffix = match.group(1), match.group(2)
    return (f"{base}.{suffix}" if suffix else base), None


def canonical_symbol(raw: Optional[str]) -> Optional[str]:
    """The canonical form, or None when the rule rejects the symbol."""
    return check_symbol(raw)[0]


__all__ = ["RULE_VERSION", "REASONS", "check_symbol", "canonical_symbol", "MAX_LENGTH"]
