"""
src/events/content_hash.py
-------------------------------------------
Versioned content-equality recipes for TD-35 Stage 1 (Q1, Q2).

WHY THIS EXISTS
---------------
Every scheduled pipeline run re-extracts every article and re-fuses
every report, and both writers use INSERT OR REPLACE. That overwrote
`events.created_at` / `detection_time` and `fusion_decisions.decided_at`
on every run, erasing when anything was FIRST seen. Owner decision D8
requires that re-executions preserve first-seen evidence **for
unchanged content** -- which needs an explicit, versioned definition of
"unchanged". This module is that definition. Nothing else.

IDENTITY IS NOT CONTENT
-----------------------
`compute_event_fingerprint` (event type + entities + time bucket) is an
IDENTITY key: two different wordings of one acquisition share it.
`report_id` is an identity key too (article_id + event_type). Neither
can tell whether the CONTENT of a report changed. This module never
uses either for equality.

Q1 -- RECIPE `report-content-v1`
-------------------------------
Hash = "report-content-v1:sha256:" + sha256(UTF-8(canonical JSON)).

Contributing fields (the report's CLAIM):
  event_type, category, subtype, status, extraction_tier,
  title, description, event_time, publication_time,
  geography, attributes,
  participants  [entity_id, role, entity_type, resolution_confidence],
  instrument_ids, sector_ids,
  evidence      [article_id, source_id, source_name, published_at,
                 excerpt, is_syndicated],
  confidence    {component_name: value} for every weighted component.

Excluded (identity or provenance, not content):
  event_id, fingerprint, version, supersedes_event_id,
  detection_time, created_at, updated_at, ingestion_time.

Normalisation:
  - strings: Unicode NFC; otherwise byte-exact (no trimming).
  - enums: their `.value`.
  - datetimes: aware -> UTC ISO-8601 with microseconds
    ("2026-08-04T11:58:44.000000+00:00"); naive is REFUSED (ValueError),
    because the domain model never holds one and guessing a zone would
    make two different moments hash alike.
  - floats: round(x, 6), then -0.0 -> 0.0; NaN/inf REFUSED.
    ints and bools kept as JSON ints/bools.
  - None and a missing optional field both serialise as JSON null;
    absent lists as [].
  - lists whose order carries no meaning (participants, evidence,
    instruments, sectors) are SORTED; dict keys are sorted.
  - JSON: sort_keys, separators (",", ":"), ensure_ascii=False.

Q2 -- RECIPE `fusion-decision-eq-v1`
-----------------------------------
Two persisted fusion decisions for the same `decision_id` are EQUAL iff
all of these are equal after normalisation:
  canonical_event_id (the persisted, id_map-mapped id), state, method,
  candidate_count, score (round(x, 6); None only equals None), reason
  (exact string, NFC).
`reason` is included deliberately: it is built deterministically from
the decision's content (`src/fusion/scoring.py`), contains no run ids,
and a changed rationale is a changed decision. Including it can only
make the rule MORE conservative (more "changed"), never less.
`decided_at` and `decision_id` are excluded: the first is the clock
being preserved, the second the key being compared under.
"""

from __future__ import annotations

import hashlib
import json
import math
import unicodedata
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional, Tuple

REPORT_CONTENT_RECIPE = "report-content-v1"
FUSION_DECISION_RECIPE = "fusion-decision-eq-v1"
FLOAT_DECIMALS = 6

#: Outcomes of a first-seen comparison, reported by the writers.
FIRST_SEEN_NEW = "new"
FIRST_SEEN_UNCHANGED = "unchanged"
FIRST_SEEN_CHANGED = "changed"


def _norm(value: Any) -> Any:
    """Recursive, deterministic normalisation (see the module docstring)."""
    if value is None:
        return None
    if isinstance(value, Enum):
        return _norm(value.value)
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise ValueError("non-finite float in hashed content")
        rounded = round(value, FLOAT_DECIMALS)
        return 0.0 if rounded == 0 else rounded
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("naive datetime in hashed content")
        return value.astimezone(timezone.utc).isoformat(timespec="microseconds")
    if isinstance(value, dict):
        return {str(k): _norm(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_norm(v) for v in value]
    raise TypeError(f"unhashable content type {type(value).__name__}")


def _sorted_rows(rows):
    return sorted(rows, key=lambda r: json.dumps(r, sort_keys=True, ensure_ascii=False))


def report_content_payload(event) -> Dict[str, Any]:
    """The `report-content-v1` payload of a StructuredEvent."""
    confidence = event.confidence
    components = {name: getattr(confidence, name) for name in sorted(type(confidence).WEIGHTS)}
    geography = event.geography.__dict__ if getattr(event, "geography", None) else None
    payload = {
        "recipe": REPORT_CONTENT_RECIPE,
        "event_type": event.event_type,
        "category": event.category,
        "subtype": event.subtype,
        "status": event.status,
        "extraction_tier": event.extraction_tier,
        "title": event.title,
        "description": event.description,
        "event_time": event.event_time,
        "publication_time": event.publication_time,
        "geography": geography,
        "attributes": event.attributes or {},
        "participants": [[p.entity_id, p.role, p.entity_type, p.resolution_confidence]
                         for p in (event.participants or [])],
        "instrument_ids": sorted(event.instrument_ids or []),
        "sector_ids": sorted(event.sector_ids or []),
        "evidence": [[e.article_id, e.source_id, e.source_name, e.published_at, e.excerpt,
                      bool(e.is_syndicated)] for e in (event.evidence or [])],
        "confidence": components,
    }
    normalised = _norm(payload)
    normalised["participants"] = _sorted_rows(normalised["participants"])
    normalised["evidence"] = _sorted_rows(normalised["evidence"])
    return normalised


def report_content_hash(event) -> str:
    payload = report_content_payload(event)
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return f"{REPORT_CONTENT_RECIPE}:sha256:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"


def preserve_report_first_seen(existing, candidate) -> str:
    """
    Apply D8 to one report about to be re-saved.

    `existing` is the stored StructuredEvent for the same report id (or
    None); `candidate` is the fresh extraction. If the content is
    UNCHANGED under `report-content-v1`, the candidate inherits the
    stored first-seen `created_at` and `detection_time`. If it CHANGED,
    nothing is inherited: both clocks describe the first extraction of
    the CURRENT content (Stage 1 interim semantics; Stage 3's
    report_versions will keep the earlier content's history). Returns
    "new", "unchanged" or "changed".

    A stored row whose timestamps are missing is not "unchanged" in the
    sense that matters -- there is nothing to preserve -- so the fresh
    clocks stand (nothing is fabricated).
    """
    if existing is None:
        return FIRST_SEEN_NEW
    if report_content_hash(existing) != report_content_hash(candidate):
        return FIRST_SEEN_CHANGED
    if existing.created_at is not None:
        candidate.created_at = existing.created_at
    if existing.detection_time is not None:
        candidate.detection_time = existing.detection_time
    return FIRST_SEEN_UNCHANGED


def fusion_decision_key(canonical_event_id: Optional[str], state: Optional[str], method: Optional[str],
                        candidate_count: Optional[int], score: Optional[float],
                        reason: Optional[str]) -> Tuple:
    """The `fusion-decision-eq-v1` comparison key."""
    return (FUSION_DECISION_RECIPE,
            _norm(canonical_event_id), _norm(state), _norm(method),
            int(candidate_count) if candidate_count is not None else None,
            _norm(float(score)) if score is not None else None,
            _norm(reason))


def fusion_decisions_equal(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """Equality of two decision records (dicts with the six compared fields)."""
    fields = ("canonical_event_id", "state", "method", "candidate_count", "score", "reason")
    return fusion_decision_key(*(a.get(f) for f in fields)) == fusion_decision_key(*(b.get(f) for f in fields))
