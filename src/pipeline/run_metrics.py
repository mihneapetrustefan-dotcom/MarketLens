"""
src/pipeline/run_metrics.py
---------------------------
M09 A9.4 (P15), `run-metrics-v1`: per-stage COUNTS of one workflow run, for the public-safe
run health summary (`scripts/run_health_summary.py`).

A stage that finished its write calls `write_stage_counts(stage, counts)`. The file is
`$RUNNER_TEMP/run-metrics/<stage>.json`. `RUNNER_TEMP` is set by GitHub on every runner, so no
workflow change is needed. It is unset on a developer machine, where nothing is written. It is
also ignored under the hermetic test flag (a test passes its folder explicitly).

COUNTS ONLY. Each stage may record only the names in `STAGE_COUNTS`, and only non-negative
integers. There is no free text, no identifier, no path and no value of any feature, label,
price or prediction. A metrics problem never changes a stage's outcome: the writer never
raises. An invalid call writes nothing and prints one line to stderr. An I/O error writes
nothing.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from typing import Dict, Mapping, Optional, Tuple

METRICS_VERSION = "run-metrics-v1"
SUBDIR = "run-metrics"
MAX_BYTES = 64 * 1024
MAX_COUNT = 10 ** 12

#: Stage step id (as in the workflows and the summary) -> the counts it may record.
STAGE_COUNTS: Dict[str, Tuple[str, ...]] = {
    "s02": ("events_deleted", "events_preserved"),
    "s07": ("feature_revisions",),
    "s09": ("predictions_written",),
    "s10": ("signal_candidates", "signals_created", "signal_duplicates", "signals_suppressed"),
}


class MetricsError(ValueError):
    """An invalid metrics call (unknown stage or name, or a value that is not a count)."""


def _is_count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_COUNT


def validate(stage: str, counts: Mapping[str, object]) -> Dict[str, int]:
    allowed = STAGE_COUNTS.get(stage)
    if allowed is None:
        raise MetricsError("unknown stage")
    if not isinstance(counts, Mapping) or set(counts) != set(allowed):
        raise MetricsError(f"stage {stage} records exactly: {', '.join(allowed)}")
    bad = sorted(name for name, value in counts.items() if not _is_count(value))
    if bad:
        raise MetricsError(f"not a count: {', '.join(bad)}")
    return {name: int(counts[name]) for name in allowed}


def metrics_dir(env: Optional[Mapping[str, str]] = None) -> Optional[str]:
    base = ((os.environ if env is None else env).get("RUNNER_TEMP") or "").strip()
    return os.path.join(base, SUBDIR) if base else None


def write_stage_counts(stage: str, counts: Mapping[str, object], *, directory: Optional[str] = None,
                       env: Optional[Mapping[str, str]] = None,
                       now: Optional[datetime] = None) -> Optional[str]:
    """Write `<dir>/<stage>.json` atomically. Returns the path, or None. Never raises."""
    try:
        clean = validate(stage, counts)
    except MetricsError as exc:
        print(f"run-metrics: nothing written ({exc})", file=sys.stderr)
        return None
    if directory is None and env is None:
        from src.safety.protected_paths import hermetic
        if hermetic():          # a test run never writes to the runner's own temp folder implicitly
            return None
    directory = directory or metrics_dir(env)
    if not directory:
        return None
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {"version": METRICS_VERSION, "stage": stage, "counts": clean, "written_at": stamp}
    path = os.path.join(directory, f"{stage}.json")
    temporary = path + ".tmp"
    try:
        os.makedirs(directory, exist_ok=True)
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, sort_keys=True)
        os.replace(temporary, path)
        return path
    except OSError:
        try:
            os.remove(temporary)
        except OSError:
            pass
        return None


def read_stage_counts(directory: Optional[str], stage: str) -> Tuple[Optional[Dict[str, int]], str]:
    """(counts, note) from `<directory>/run-metrics/<stage>.json`; counts is None unless fully valid."""
    if not directory:
        return None, "no --from-dir"
    path = os.path.join(directory, SUBDIR, f"{stage}.json")
    try:
        if not os.path.isfile(path):
            return None, "no run-metrics file in this run"
        if os.path.getsize(path) > MAX_BYTES:
            return None, "run-metrics file too large"
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError, UnicodeDecodeError):
        return None, "run-metrics file unreadable"
    if not isinstance(payload, dict) or payload.get("version") != METRICS_VERSION or payload.get("stage") != stage:
        return None, "run-metrics file not in the expected format"
    try:
        return validate(stage, payload.get("counts")), "read"
    except MetricsError:
        return None, "run-metrics file not in the expected format"


__all__ = ["METRICS_VERSION", "STAGE_COUNTS", "MetricsError", "validate", "metrics_dir", "write_stage_counts",
           "read_stage_counts"]
