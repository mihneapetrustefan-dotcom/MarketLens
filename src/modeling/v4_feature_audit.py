"""
src/modeling/v4_feature_audit.py
-------------------------------------
Point-in-time re-performance of the COPIED (not recomputed) features the
V4 corrected baseline may use.

V4's independent verifier covers the 15 recomputed candle features. The
copied event, news and sentiment features were never re-checked after
T7. This module re-performs each value from its inputs, using its own
code -- it does not import src.features, scripts/compute_features or
src.data_access.article_archive -- and compares it with the stored V4
value.

Inputs, all read-only:
* V4 (`mode=ro`): canonical_events, canonical_event_participants,
  companies, securities, instruments, events, canonical_event_reports,
  article_entities, articles.
* `data/archives/*.jsonl.gz`, after checking every file's SHA-256
  against the digests the T6A manifest recorded (the archive T7 was
  built from). A digest mismatch fails the audit.

Rules re-implemented from the WRITTEN definitions (library.py
docstrings; article_archive.py's documented first-wins duplicate rule):
* an item is known at cutoff C iff its publication timestamp <= C;
* event.count_Nd = known canonical events of the instrument (primary
  participant) with first_reported_at >= C - N days;
* event.novelty_365d = 1 / (1 + same-type known events in 365 days);
* news.article_count_7d = known linked articles with published_at >= C-7d;
* news.source_diversity_7d = distinct sources / that count;
* sentiment.mean_7d / dispersion_7d = mean / sample stdev of the
  articles' stored sentiment scores (None, never 0, when absent);
* event.event_type = the canonical type, which must equal the type of
  the earliest report published at the cutoff.

ALSO MEASURED: `collected_at` -- when MarketLens actually stored each
archived article. Availability here is by PUBLICATION time; the share
of window articles collected after the cutoff (backfill) is reported,
because it bears on whether a live system could have computed the same
value at the time.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

UTC = timezone.utc
AUDITED_FEATURES = ("event.count_7d", "event.count_30d", "event.novelty_365d", "event.event_type",
                    "news.article_count_7d", "news.source_diversity_7d",
                    "sentiment.mean_7d", "sentiment.dispersion_7d")


def _dt(text: Optional[str]) -> Optional[datetime]:
    if not text or not isinstance(text, str):
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _score(blob) -> Optional[float]:
    if not blob or not isinstance(blob, str):
        return None
    try:
        parsed = json.loads(blob)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    s = parsed.get("score")
    if isinstance(s, bool) or not isinstance(s, (int, float)):
        return None
    return float(s)


def verify_archive(archive_dir: str, manifest_path: str) -> Dict[str, Any]:
    with open(manifest_path, encoding="utf-8") as handle:
        recorded = json.load(handle)["authoritative_sources"]["article_archive"]["sha256_by_file"]
    present = sorted(n for n in os.listdir(archive_dir) if n.startswith("articles_") and n.endswith(".jsonl.gz"))
    mismatched = [n for n in recorded if n not in present or _sha(os.path.join(archive_dir, n)) != recorded[n]]
    unrecorded = [n for n in present if n not in recorded]
    return {"files_recorded": len(recorded), "files_present": len(present),
            "mismatched_or_missing": mismatched, "unrecorded": unrecorded,
            "ok": not mismatched and not unrecorded}


def read_archive(archive_dir: str, wanted: set) -> Dict[str, Dict[str, Any]]:
    """First record wins, files in name order, lines in file order."""
    found: Dict[str, Dict[str, Any]] = {}
    for name in sorted(n for n in os.listdir(archive_dir) if n.startswith("articles_") and n.endswith(".jsonl.gz")):
        with gzip.open(os.path.join(archive_dir, name), "rt", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict):
                    continue
                aid = record.get("article_id")
                if not isinstance(aid, str) or aid not in wanted or aid in found:
                    continue
                found[aid] = {"published_at": _dt(record.get("published_at")),
                              "source": record.get("source") if isinstance(record.get("source"), str) else None,
                              "score": _score(record.get("sentiment")),
                              "collected_at": _dt(record.get("collected_at"))}
    return found


def _close(a, b, tol=1e-6) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(a)), abs(float(b)))


def audit(conn: sqlite3.Connection, archive_dir: str, manifest_path: str,
          observation_ids: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Re-perform every audited copied feature for the given observations (default: all)."""
    archive_check = verify_archive(archive_dir, manifest_path)
    result: Dict[str, Any] = {"archive": archive_check, "features": {}}
    if not archive_check["ok"]:
        result["ok"] = False
        return result

    obs = conn.execute("SELECT observation_id, event_id, instrument_id, information_cutoff "
                       "FROM research_observations ORDER BY observation_id").fetchall()
    if observation_ids is not None:
        keep = set(observation_ids)
        obs = [o for o in obs if o[0] in keep]

    # Entity event histories (primary participant), as the feature engine saw them.
    events_by_inst: Dict[str, List[Tuple[datetime, str]]] = {}
    for iid, ts, etype in conn.execute("""
            SELECT i.instrument_id, ce.first_reported_at, ce.event_type
            FROM canonical_events ce
            JOIN canonical_event_participants cep ON cep.canonical_event_id = ce.canonical_event_id
                 AND cep.role = 'primary'
            JOIN companies co ON co.company_id = cep.entity_id
            JOIN securities s ON s.company_id = co.company_id
            JOIN instruments i ON i.security_id = s.security_id
            WHERE ce.first_reported_at IS NOT NULL"""):
        events_by_inst.setdefault(iid, []).append((_dt(ts), etype))

    # Articles linked to each instrument: live rows (any entity_type) + archived (company links).
    live_ids = {r[0] for r in conn.execute("SELECT article_id FROM articles")}
    live_by_inst: Dict[str, List[Dict[str, Any]]] = {}
    for iid, pub, src, blob in conn.execute("""
            SELECT i.instrument_id, a.published_at, a.source, a.sentiment
            FROM articles a JOIN article_entities ae ON ae.article_id = a.article_id
            JOIN companies co ON co.company_id = ae.entity_id
            JOIN securities s ON s.company_id = co.company_id
            JOIN instruments i ON i.security_id = s.security_id
            WHERE a.published_at IS NOT NULL"""):
        moment = _dt(pub)
        if moment is not None:
            live_by_inst.setdefault(iid, []).append({"published_at": moment, "source": src,
                                                     "score": _score(blob), "collected_at": None})
    linked: Dict[str, set] = {}
    for iid, aid in conn.execute("""
            SELECT DISTINCT i.instrument_id, ae.article_id FROM article_entities ae
            JOIN companies co ON co.company_id = ae.entity_id
            JOIN securities s ON s.company_id = co.company_id
            JOIN instruments i ON i.security_id = s.security_id
            WHERE ae.entity_type = 'company'"""):
        if aid not in live_ids:
            linked.setdefault(iid, set()).add(aid)
    archived = read_archive(archive_dir, set().union(*linked.values()) if linked else set())

    stored: Dict[Tuple[str, str], Any] = {}
    marks = ",".join("?" for _ in AUDITED_FEATURES)
    for oid, name, value in conn.execute(
            f"SELECT observation_id, qualified_name, value_json FROM research_features "
            f"WHERE qualified_name IN ({marks})", AUDITED_FEATURES):
        stored[(oid, name)] = json.loads(value) if value is not None else None

    # Earliest-report type check, from the events table.
    first_report_type = {}
    for oid, ce_type, ev_type, pub, cut in conn.execute("""
            SELECT o.observation_id, ce.event_type, e.event_type, e.publication_time, o.information_cutoff
            FROM research_observations o
            JOIN canonical_events ce ON ce.canonical_event_id = o.event_id
            JOIN canonical_event_reports r ON r.canonical_event_id = o.event_id
            JOIN events e ON e.event_id = r.report_id"""):
        if pub == cut:
            first_report_type.setdefault(oid, set()).add((ce_type, ev_type))

    per = {name: {"rows": 0, "match": 0, "mismatch": 0, "examples": []} for name in AUDITED_FEATURES}
    window_articles, collected_after = 0, 0
    collected_unknown = 0
    for oid, eid, iid, cut in obs:
        cutoff = _dt(cut)
        known_events = [(t, k) for t, k in events_by_inst.get(iid, []) if t <= cutoff]
        own_type = stored.get((oid, "event.event_type"))
        expected = {
            "event.count_7d": sum(1 for t, _ in known_events if t >= cutoff - timedelta(days=7)),
            "event.count_30d": sum(1 for t, _ in known_events if t >= cutoff - timedelta(days=30)),
            "event.novelty_365d": (round(1.0 / (1.0 + sum(1 for t, k in known_events
                                                          if k == own_type and t >= cutoff - timedelta(days=365))), 6)
                                   if own_type else None),
        }
        types = first_report_type.get(oid, set())
        expected["event.event_type"] = (own_type if types and all(c == e == own_type for c, e in types)
                                        else "__type_not_point_in_time__")

        articles = [a for a in live_by_inst.get(iid, []) if a["published_at"] <= cutoff]
        for aid in sorted(linked.get(iid, ())):
            record = archived.get(aid)
            if record and record["published_at"] is not None and record["published_at"] <= cutoff:
                articles.append(record)
        recent = [a for a in articles if a["published_at"] >= cutoff - timedelta(days=7)]
        window_articles += len(recent)
        for a in recent:
            if a["collected_at"] is None:
                collected_unknown += 1
            elif a["collected_at"] > cutoff:
                collected_after += 1
        scores = [a["score"] for a in recent if a["score"] is not None]
        expected["news.article_count_7d"] = len(recent)
        sources = {a["source"] for a in recent if a["source"]}
        expected["news.source_diversity_7d"] = round(len(sources) / len(recent), 6) if recent else None
        expected["sentiment.mean_7d"] = round(sum(scores) / len(scores), 6) if scores else None
        if len(scores) >= 2:
            mean = sum(scores) / len(scores)
            expected["sentiment.dispersion_7d"] = round(math.sqrt(sum((s - mean) ** 2 for s in scores)
                                                                  / (len(scores) - 1)), 6)
        else:
            expected["sentiment.dispersion_7d"] = None

        for name in AUDITED_FEATURES:
            if (oid, name) not in stored:
                continue
            entry = per[name]
            entry["rows"] += 1
            if _close(stored[(oid, name)], expected[name]):
                entry["match"] += 1
            else:
                entry["mismatch"] += 1
                if len(entry["examples"]) < 5:
                    entry["examples"].append([oid, stored[(oid, name)], expected[name]])

    result["features"] = per
    result["window_articles"] = window_articles
    result["window_articles_collected_after_cutoff"] = collected_after
    result["window_articles_collection_time_unknown"] = collected_unknown
    result["ok"] = all(v["mismatch"] == 0 for v in per.values())
    return result
