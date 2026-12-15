"""
src/research_store/owner_section.py
-----------------------------------
M10A A11 (E13): the "Research (local)" section of the LOCAL owner view, `research-owner-section-v1`.

`scripts/research_owner_view.py` builds it from a research store and the local reports folder and
writes ONE JSON file (`research_owner_section.json`) to the owner-view folder (outside every git
working tree). `scripts/build_owner_dashboard.py` renders it when that file is present; the owner
view never opens the store, and the public dashboard never reads the file (guard tests:
tests/safety/test_m10a_research_guards.py).

Counts, states and labels only: the backfill status (checkpoint scopes per source and state, run
events), the store's row counts, headline quality counts, and the latest Stage B gate verdict
(type -> PASS / FAIL, the kill-rule flag and the run label; no statistic, no return).
"""

from __future__ import annotations

import glob
import json
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional

SECTION_VERSION = "research-owner-section-v1"
FILE_NAME = "research_owner_section.json"
MAX_CELL = 80


def _cell_ok(value) -> bool:
    if value is None or isinstance(value, (bool, int, float)):
        return True
    return isinstance(value, str) and len(value) <= MAX_CELL and "\n" not in value and "<" not in value


def _rows(pairs) -> List[list]:
    return [[str(k)[:MAX_CELL], v] for k, v in pairs]


def latest_gate_verdict(reports_dir: Optional[str]) -> Dict:
    """The latest `stage-gate-e11-v1_*.json` in the reports folder: types PASS/FAIL and the kill-rule flag."""
    if not reports_dir:
        return {"available": False}
    files = sorted(glob.glob(os.path.join(reports_dir, "stage-gate-e11-v1_*.json")))
    if not files:
        return {"available": False}
    try:
        with open(files[-1], encoding="utf-8") as handle:
            verdict = json.load(handle)
        types = [[t, "PASS" if v.get("pass") else "FAIL"] for t, v in sorted(verdict.get("types", {}).items())]
        return {"available": True, "label": str(verdict.get("label", ""))[:MAX_CELL],
                "file": os.path.basename(files[-1])[:MAX_CELL], "types": types,
                "kill_rule_applies": bool(verdict.get("kill_rule_applies"))}
    except (OSError, ValueError, AttributeError):
        return {"available": False, "note": "the latest verdict file is unreadable"}


def build_section(reader, *, reports_dir: Optional[str] = None, now: Optional[datetime] = None) -> Dict:
    """Counts only, from a `ResearchStoreReaderV2` (or a v1 reader for an un-migrated store)."""
    now = now or datetime.now(timezone.utc)
    backfill = []
    for source, states in sorted(reader.checkpoint_states().items()):
        backfill.append([source[:MAX_CELL], int(states.get("done", 0)),
                         int(sum(v for k, v in states.items() if k != "done"))])
    tables = sorted(reader.counts().items())
    quality: List[list] = []
    if hasattr(reader, "counts_v2"):
        tables += sorted(reader.counts_v2().items())
        quality = _rows([("bar-validation mismatches", reader.scalar("bar_mismatches")),
                         ("bar validations", reader.scalar("bar_validations")),
                         ("listing events", reader.scalar("listing_events")),
                         ("cover facts", reader.scalar("cover_facts")),
                         ("subtype documents", reader.scalar("subtype_documents")),
                         ("variants registered", reader.total_variants()),
                         ("holdout unseal rows", reader.unseal_count())])
    section = {"version": SECTION_VERSION, "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
               "label": "LOCAL RESEARCH (counts only; never published)",
               "backfill": backfill, "runs": _rows(sorted(reader.run_events().items())),
               "tables": _rows(tables), "quality": quality, "gate": latest_gate_verdict(reports_dir)}
    problems = validate(section)
    if problems:
        raise ValueError("research owner section: " + "; ".join(problems))
    return section


def validate(section) -> List[str]:
    """The same structural rule the owner view applies before it renders the file."""
    problems = []
    if not isinstance(section, dict) or section.get("version") != SECTION_VERSION:
        return ["not a research-owner-section-v1 document"]
    for key in ("backfill", "runs", "tables", "quality"):
        rows = section.get(key)
        if not isinstance(rows, list) or not all(isinstance(r, list) and all(_cell_ok(c) for c in r) for r in rows):
            problems.append(f"{key}: rows of short plain cells only")
    gate = section.get("gate")
    if not isinstance(gate, dict) or not all(_cell_ok(v) for k, v in gate.items() if k != "types"):
        problems.append("gate: plain values only")
    elif not all(isinstance(r, list) and all(_cell_ok(c) for c in r) for r in gate.get("types", [])):
        problems.append("gate.types: rows of short plain cells only")
    return problems


def write_section(section: Dict, out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, FILE_NAME)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(section, handle, indent=1, sort_keys=True)
    os.replace(tmp, path)
    return path


__all__ = ["build_section", "validate", "write_section", "latest_gate_verdict", "SECTION_VERSION", "FILE_NAME"]
