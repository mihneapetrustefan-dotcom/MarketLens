"""
src/safety/public_exposure.py
------------------------------
M08 (A9, owner decisions D-M08-4 / D-M08-5): what may never appear in a file
GitHub Pages serves publicly, in ONE place, used by

  * `scripts/public_exposure_audit.py`   -- counts and locations in generated
                                             public files (never values);
  * `src/dashboard.py`                    -- `sanitize_public_payload()` as the
                                             last step before the page is written
                                             (defence in depth behind the SQL
                                             exclusion of each collector);
  * `scripts/build_owner_dashboard.py`    -- the same NEVER classes are refused
                                             in the local owner view.

NEVER-class content (EXPOSURE_MANIFEST.md): anything that names or derives from
the protected D20 study -- its predictor(s), d20/d60 labels and windows, the
anchor-v2 labels, protected experiments -- and secrets, account identifiers,
e-mail addresses and absolute local paths. The protected identifiers are taken
from `src/safety/protected_content.py` (the M05/M06 protection rule), never
re-typed here.

Nothing here opens a database or a network connection.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from src.safety import protected_content as pc

EXPOSURE_RULE_VERSION = "public-exposure-v1"
WITHHELD = "[withheld: protected content]"


def _alternation(values) -> str:
    return "|".join(re.escape(v) for v in sorted(set(values), key=len, reverse=True))


def build_patterns() -> List[Tuple[str, str, "re.Pattern[str]"]]:
    """(name, class, regex). Class NEVER = protected/secret/account; INFO = rule internals."""
    predictors = list(pc.PROTECTED_PREDICTORS)
    bare = sorted({p.split(".", 1)[-1] for p in predictors})                 # e.g. return_60d
    prefixes = [p.rstrip(".") for p in pc.EXCLUDED_LABEL_PREFIXES]            # d20, d60
    markers = list(pc.PROTECTED_EXPERIMENT_MARKERS)                           # d20, protected
    return [
        ("protected_predictor", "NEVER",
         re.compile(r"(?<![A-Za-z0-9_])(?:%s)(?![A-Za-z0-9_])" % _alternation(predictors + bare))),
        ("protected_label_name", "NEVER",
         re.compile(r"(?<![A-Za-z0-9_])(?:%s)\.[A-Za-z0-9_]+" % _alternation(prefixes))),
        ("anchor_v2_label", "NEVER",
         re.compile(r"(?:%s)|[A-Za-z0-9_]+\.[A-Za-z0-9_]+%s(?![A-Za-z0-9_-])"
                    % (_alternation(pc.ANCHOR_LABEL_NAMES), re.escape(pc.ANCHOR_LABEL_SUFFIX)))),
        ("protected_experiment_id", "NEVER",
         re.compile(r"exp-[A-Za-z0-9_.-]*(?:%s)[A-Za-z0-9_.-]*" % _alternation(markers), re.I)),
        ("email_address", "NEVER",
         re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
        ("ibkr_account_id", "NEVER", re.compile(r"(?<![A-Za-z0-9])(?:DU|DF|U)\d{6,8}(?![A-Za-z0-9])")),
        ("token_like_secret", "NEVER",
         re.compile(r"(?:ghp_|gho_|ghs_|ghu_|github_pat_|sk-ant-|sk-proj-|xox[bp]-)[A-Za-z0-9_-]{12,}"
                    r"|(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])")),
        ("absolute_user_path", "NEVER", re.compile(r"[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}", re.I)),
        ("protection_rule_internals", "INFO",
         re.compile(r"protected-content-exclusion-v\d|exclude_derived|EXCLUDED_WINDOWS|PROTECTED_PREDICTORS")),
    ]


PATTERNS = build_patterns()
NEVER_PATTERNS = [(name, rx) for name, cls, rx in PATTERNS if cls == "NEVER"]


def never_hits(text: str) -> List[str]:
    """Names of the NEVER patterns found in `text` (no values)."""
    return [name for name, rx in NEVER_PATTERNS if rx.search(text)]


def protected_window_value(key: Optional[str], value: Any) -> bool:
    """A protected window / horizon VALUE: a string equal to an excluded window
    (d20, 20d, 60d, d60), or 20/60 under a key that names a horizon or window."""
    if isinstance(value, str) and value.strip().lower() in pc.EXCLUDED_WINDOWS:
        return True
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value in pc.EXCLUDED_HORIZON_DAYS:
        k = (key or "").lower()
        return any(marker in k for marker in pc.JSON_HORIZON_KEY_MARKERS)
    return False


#: JSON-encoded strings (e.g. `memory_patterns.conditions_json`, `*_json` columns)
#: are decoded and inspected as structures, so `{"horizon": "d20"}` is seen as a
#: protected window under a horizon key and not only as text. Bounded: at most
#: this many characters and this many nested decodes; anything else stays text.
EMBEDDED_JSON_MAX_CHARS = 1_000_000
EMBEDDED_JSON_MAX_DEPTH = 3


def embedded_json(value: Any, depth: int = 0) -> Any:
    """The decoded structure of a string that holds a JSON object or array, else None."""
    if depth >= EMBEDDED_JSON_MAX_DEPTH or not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) < 2 or len(text) > EMBEDDED_JSON_MAX_CHARS:
        return None
    if not ((text[0] == "{" and text[-1] == "}") or (text[0] == "[" and text[-1] == "]")):
        return None
    try:
        decoded = json.loads(text)
    except ValueError:
        return None
    return decoded if isinstance(decoded, (dict, list)) else None


# ---------------------------------------------------------------------------
# Scanning (counts and locations only)
# ---------------------------------------------------------------------------

#: The dashboard embeds its data as `var D = <json>;` on one line.
DATA_LINE = re.compile(r"^\s*var D = (\{.*\});\s*$")


def _walk(node: Any, path: str, key: Optional[str], out: Dict[Tuple[str, str, str], int],
          depth: int = 0) -> None:
    def hit(name: str, cls: str, where: str, n: int = 1) -> None:
        out[(where, name, cls)] = out.get((where, name, cls), 0) + n

    if isinstance(node, dict):
        for k, v in node.items():
            child = f"{path}.{k}" if path else str(k)
            for name, cls, rx in PATTERNS:
                if rx.search(str(k)):
                    hit(name, cls, child + " (key)")
            if str(k).lower() in pc.EXCLUDED_WINDOWS:
                hit("protected_window_key", "NEVER", child + " (key)")
            _walk(v, child, str(k), out, depth)
    elif isinstance(node, list):
        for v in node:
            _walk(v, path + "[*]", key, out, depth)
    else:
        if protected_window_value(key, node):
            hit("protected_window_value", "NEVER", path)
        decoded = embedded_json(node, depth)
        if decoded is not None:
            # Inspected as a structure; its strings and keys are matched there.
            _walk(decoded, path + " (json)", key, out, depth + 1)
        elif isinstance(node, str):
            for name, cls, rx in PATTERNS:
                n = len(rx.findall(node))
                if n:
                    hit(name, cls, path, n)


def scan_payload(data: Any, root: str = "D") -> Dict[Tuple[str, str, str], int]:
    out: Dict[Tuple[str, str, str], int] = {}
    _walk(data, root, None, out)
    return out


def scan_text(text: str) -> Dict[Tuple[str, str, str], int]:
    """(location, pattern, class) -> count for one file's text. Values are never kept."""
    out: Dict[Tuple[str, str, str], int] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        match = DATA_LINE.match(line)
        if match:
            try:
                data = json.loads(match.group(1))
            except ValueError:
                out[(f"line {number} (data)", "unparseable_embedded_data", "NEVER")] = 1
                continue
            for k, n in scan_payload(data).items():
                out[k] = out.get(k, 0) + n
            continue
        for name, cls, rx in PATTERNS:
            n = len(rx.findall(line))
            if n:
                key = (f"line {number} (template)", name, cls)
                out[key] = out.get(key, 0) + n
    return out


# ---------------------------------------------------------------------------
# Sanitising (the dashboard payload, before it is written)
# ---------------------------------------------------------------------------

def _row_is_never(row: Any, key: Optional[str] = None, depth: int = 0) -> bool:
    """True when a value (a row, a dict, a scalar, or a JSON-encoded string
    holding a structure) holds NEVER-class content anywhere."""
    if isinstance(row, dict):
        for k, v in row.items():
            if never_hits(str(k)) or str(k).lower() in pc.EXCLUDED_WINDOWS:
                return True
            if _row_is_never(v, str(k), depth):
                return True
        return False
    if isinstance(row, (list, tuple)):
        return any(_row_is_never(v, key, depth) for v in row)
    if protected_window_value(key, row):
        return True
    if not isinstance(row, str):
        return False
    if never_hits(row):
        return True
    decoded = embedded_json(row, depth)
    return decoded is not None and _row_is_never(decoded, key, depth + 1)


def _clean(node: Any, key: Optional[str], counter: List[int]) -> Any:
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if never_hits(str(k)) or str(k).lower() in pc.EXCLUDED_WINDOWS:
                counter[0] += 1
                continue
            out[k] = _clean(v, str(k), counter)
        return out
    if isinstance(node, (list, tuple)):
        kept = []
        for item in node:
            if _row_is_never(item, key):
                counter[0] += 1                       # a whole row (or element) naming protected content
                continue
            kept.append(_clean(item, key, counter))
        return kept
    if _row_is_never(node, key):
        counter[0] += 1
        return WITHHELD if isinstance(node, str) else None
    return node


def sanitize_public_payload(data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, int]]:
    """Return (clean copy, withheld count per top-level key). Rows (list/tuple
    elements) that hold NEVER-class content are dropped whole; a NEVER-class
    scalar outside a row is replaced by WITHHELD (strings) or None."""
    clean: Dict[str, Any] = {}
    withheld: Dict[str, int] = {}
    for top, value in data.items():
        counter = [0]
        cleaned = _clean(value, top, counter)
        # A top-level list whose scalar elements were withheld comes back filtered.
        clean[top] = cleaned
        if counter[0]:
            withheld[top] = counter[0]
    return clean, withheld


def payload_is_clean(data: Any) -> bool:
    return not any(cls == "NEVER" for (_where, _name, cls) in scan_payload(data))
