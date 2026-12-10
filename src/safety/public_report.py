"""
src/safety/public_report.py
---------------------------
M09 A9.5 (O-M08-6 option (c), M08 review finding F11), `public-report-v1`: the
report files that a workflow writes and uploads as a run artifact are PUBLIC in
this repository. Artifacts of a public repository can be downloaded by any
signed-in user, so these files carry COUNTS ONLY.

Used by `scripts/data_health_report.py` and `scripts/model_monitoring_report.py`.
Each script projects its full report onto a counts-only view and calls
`check_public_report()` before anything is written. A view that fails the
check is not written (fail closed).

What the check refuses:

  * a key in `DENIED_KEYS` (samples, examples, free error text, paths);
  * any string that is not short plain text (`SAFE_TEXT`). Slashes and
    backslashes are refused, so no absolute path can pass;
  * a NEVER-class hit of `public-exposure-v1` (protected identifiers, secrets,
    account ids, e-mail addresses, local user paths), on the structure and on
    the rendered Markdown;
  * a value that is not a number, a boolean, None, plain text, a list or a dict.

Categorical values read from a database (an outcome word, a status, a reason
code) go through `code()`: a value outside `CODE` becomes "(other)". `CODE`
admits short lowercase text (up to 40 characters, with spaces, dots and
parentheses), so `code()` keeps out long, mixed-case, path-like and NEVER-class
text, but not every free text: use it only on columns that hold codes
(M09 B5 review).

The full report stays available on a developer machine only, behind the
scripts' explicit `--owner-detail` flag, which `refuse_owner_detail_on_runner`
refuses on a GitHub runner.

Nothing here opens a database, a file or a network connection.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, List, Mapping, Optional

from src.safety import public_exposure as pe

PUBLIC_REPORT_VERSION = "public-report-v1"

#: Keys that never appear in a public report, at any depth.
DENIED_KEYS = frozenset({
    "sample", "samples", "example", "examples", "last_error", "error_text", "detail", "details",
    "database", "db", "path", "paths", "url", "urls", "train_window", "first_gap_after", "opened_at",
    "last_attempt", "last_failure", "range_start", "range_end", "feature_drift", "drifted_features",
    "instrument_id", "ticker", "subject_id", "observation_id", "trained_model_id", "mock_brokers_list",
})
#: Key spelling: section and field names, relation names such as `signal->observation`.
SAFE_KEY = re.compile(r"^[A-Za-z0-9_.()\- >|]{1,80}$")
#: Plain text: timestamps, version tags, code-defined table and column names, model ids.
SAFE_TEXT = re.compile(r"^[A-Za-z0-9_.:@+\-, ()>|]{0,120}$")
#: A categorical database value (outcome word, status, reason code, method version).
CODE = re.compile(r"^[a-z0-9_.()\- ]{1,40}$")
OTHER = "(other)"
MAX_DEPTH = 8


class NotPublicSafe(ValueError):
    """The view holds something a public report may not carry. The message names the place, never the value."""


def code(value: Any) -> str:
    """A categorical value from a database, or "(other)" when it is not a short lowercase code."""
    return value if isinstance(value, str) and CODE.match(value) and not pe.never_hits(value) else OTHER


def add_count(bucket: dict, key: Any, count: Any) -> None:
    """bucket[code(key)] += count (a count that is not a non-negative int is ignored)."""
    if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
        name = code(key)
        bucket[name] = bucket.get(name, 0) + count


def total(values: Iterable[Any]) -> int:
    return sum(v for v in values if isinstance(v, int) and not isinstance(v, bool))


def _walk(node: Any, where: str, depth: int, problems: List[str]) -> None:
    if depth > MAX_DEPTH:
        problems.append(f"{where}: nested too deeply")
        return
    if node is None or isinstance(node, bool):
        return
    if isinstance(node, (int, float)):
        return
    if isinstance(node, str):
        if not SAFE_TEXT.match(node):
            problems.append(f"{where}: text that is not plain short text")
        return
    if isinstance(node, Mapping):
        for key, value in node.items():
            if not isinstance(key, str) or not SAFE_KEY.match(key):
                problems.append(f"{where}: a key that is not a plain name")
                continue
            if key.lower() in DENIED_KEYS:
                problems.append(f"{where}.{key}: a key a public report never carries")
                continue
            _walk(value, f"{where}.{key}", depth + 1, problems)
        return
    if isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            _walk(value, f"{where}[{index}]", depth + 1, problems)
        return
    problems.append(f"{where}: a value of type {type(node).__name__}")


def public_report_problems(view: Any, markdown: Optional[str] = None) -> List[str]:
    """Every reason the view (and its Markdown) may not be published; empty when it may."""
    problems: List[str] = []
    _walk(view, "report", 0, problems)
    if not pe.payload_is_clean(view):
        problems.append("report: public-exposure NEVER-class content")
    if markdown is not None:
        hits = pe.never_hits(markdown)
        if hits:
            problems.append(f"markdown: public-exposure NEVER-class content ({', '.join(sorted(set(hits)))})")
        if "\\" in markdown or re.search(r"(?<![A-Za-z0-9])/[A-Za-z]", markdown):
            problems.append("markdown: a path")
    return problems


def check_public_report(view: Any, markdown: Optional[str] = None) -> None:
    problems = public_report_problems(view, markdown)
    if problems:
        raise NotPublicSafe("; ".join(problems[:10]))


def on_github_runner(env: Mapping[str, str]) -> bool:
    return (env.get("GITHUB_ACTIONS") or "").strip().lower() == "true"


def refuse_owner_detail_on_runner(env: Mapping[str, str]) -> Optional[str]:
    """The refusal message when `--owner-detail` is used on a GitHub runner, else None."""
    if on_github_runner(env):
        return ("refused: --owner-detail writes samples and free text and is for a developer machine only; "
                "on a GitHub runner the report is always the public counts-only view")
    return None


__all__ = ["PUBLIC_REPORT_VERSION", "DENIED_KEYS", "NotPublicSafe", "code", "add_count", "total",
           "public_report_problems", "check_public_report", "on_github_runner", "refuse_owner_detail_on_runner"]
