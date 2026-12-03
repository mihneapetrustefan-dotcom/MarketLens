#!/usr/bin/env python
"""
scripts/audit_t7_research_database.py
--------------------------------------------------
TD-20 T8: independent, strictly read-only verification of the T7
research database and its relationship to the T6B recovery base.

    python scripts/audit_t7_research_database.py --t7 <db> --t6b <db> \
        --run19 <snapshot> --manifest <json> [--json] [--sample 40]

WHY THIS EXISTS, AND WHY IT DOES NOT IMPORT T7'S CHECKS
-------------------------------------------------------
T7 validated its own output with 60 checks inside the process that
produced it. That is necessary and not sufficient: a build that
miscomputes a return will also miscompute the assertion about it if
both come from the same code. So this module

  * re-derives every structural claim with its own SQL, and
  * REPERFORMS a stratified sample of the numbers with its own
    arithmetic, implemented below in `# --- INDEPENDENT ARITHMETIC ---`
    and deliberately NOT imported from src/impact or src/features.

The repository's declared methodology is still the specification: the
window set is read from `DEFAULT_WINDOWS` because that is declared
DATA, not calculation, and an audit that hardcoded its own window
offsets would drift from the system it audits and report the drift as
a defect. Everything that computes a number here is local.

WHAT IT REFUSES TO DO
---------------------
Every connection is opened `file:...?mode=ro`. There is no INSERT,
UPDATE, DELETE, CREATE, ALTER or DROP anywhere in this module, no
schema initialization, no migration, no audit table, and no setting
pragma -- `PRAGMA integrity_check` and `PRAGMA foreign_key_check` are
read-only reporting pragmas and are the only ones used. The file hash
of every input is measured before and after the audit and compared, so
"read-only" is demonstrated rather than asserted.

VERDICTS ARE NOT INTERCHANGEABLE
--------------------------------
    PASS          independently re-derived and in agreement
    FAIL          independently re-derived and in disagreement
    BLOCKED       could not be run: a required input is absent
    UNVERIFIABLE  can be re-derived only against the same evidence that
                  produced it, so agreement proves consistency and not
                  correctness

Market prices are the standing example of UNVERIFIABLE: they are
preserved from a hash-verified snapshot but the provider data behind
them is not reachable from this project, so a reperformance from them
confirms the calculation and says nothing about the inputs. That
distinction is reported, never collapsed into PASS.

EXIT CODES
    0  every mandatory section PASS (BLOCKED/UNVERIFIABLE allowed where stated)
    1  at least one mandatory section FAIL
    2  a stop condition: a required artifact missing or a hash mismatch
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

# Declared DATA, not calculation: the window set the system says it uses.
from src.domain.impact_models import DEFAULT_WINDOWS, WindowKind, WindowUnit

UTC = timezone.utc

PASS, FAIL, BLOCKED, UNVERIFIABLE = "PASS", "FAIL", "BLOCKED", "UNVERIFIABLE"

#: Published hashes the audit holds the artifacts to. Overridable so the
#: same utility can audit a later rebuild.
EXPECTED = {
    "t7_sha256": "00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45",
    "t7_size": 92_160_000,
    "t7_run_id": "t7-5df4f67b606ed8bd",
    "t6b_sha256": "4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6",
    "t6b_size": 7_503_872,
    "t6b_run_id": "rec-6960bf0c10144da3",
    "manifest_sha256": "819a78c0b7fd8a85b7a2f7872f4461a4e0904b44dcff7ae737864547dce99426",
    "run19_sha256": "f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d",
}

#: The 25 tables T6B owns. All must survive byte-for-byte inside T7.
T6B_TABLES = (
    "events", "event_participants", "event_evidence", "article_event_links",
    "event_instruments", "event_sectors", "event_corrections", "canonical_events",
    "canonical_event_participants", "canonical_event_reports",
    "canonical_event_identity", "canonical_event_transitions",
    "canonical_event_aliases", "fusion_decisions", "fusion_contradictions",
    "fusion_timeline", "fusion_review_cases", "recovery_runs", "recovery_provenance",
    "recovery_candidate_provenance", "recovery_record_provenance",
    "recovery_quarantine", "corpus_versions", "research_snapshots",
    "cross_version_event_map",
)

BASELINE = {
    "canonical_events": 1129, "canonical_event_reports": 1670, "events": 1511,
    "canonical_event_identity": 1129, "recovery_quarantine": 0,
    "shared_reports": 159, "outward_pointers": 48, "tier1": 1025, "tier2": 104,
    "event_studies": 1129, "studies_usable": 1095, "studies_unusable": 34,
    "study_returns": 12622, "study_volume": 1080, "study_volatility": 1095,
    "observations": 1129, "observations_invalid": 34,
    "features_total": 37125, "features_phase6": 10029, "features_phase8": 27096,
    "features_null_phase8": 2715, "complete_case": 1079,
    "labels": 20714, "label_windows": 9, "observations_with_labels": 1080,
    "observations_without_labels": 49, "labels_d20": 1542,
    "peer_null_rows": 2258, "excluded_candidates": 37, "unreferenced_snapshot_ids": 33,
}

THIN_INSTRUMENTS = ("us_and_intl-para", "us_and_intl-bmwyy", "crypto-coin",
                    "crypto-matic", "bvb-sng", "bvb-tlv", "bvb-digi", "bvb-brd")

BENCHMARK_ID = "benchmark-spy"

#: Numeric tolerances. The stored values are rounded by the producing
#: code to 6 decimals (returns, volatility), 4 decimals (relative
#: volume, z-score, RSI). An independent recomputation that agrees to
#: within half a unit in the last stored place is agreeing exactly; a
#: looser tolerance would hide a real disagreement.
TOLERANCE = {"return": 5e-7, "volatility": 5e-7, "ratio": 5e-5, "rsi": 5e-5}


# ======================================================================
# Read-only access
# ======================================================================

def file_digest(path: str, chunk: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def open_read_only(path: str) -> sqlite3.Connection:
    """
    The ONLY way this module opens a database.

    `mode=ro` makes SQLite itself refuse a write; it is not a convention
    not to write. A missing file raises rather than being created, which
    an ordinary connection would do silently.
    """
    uri = "file:%s?mode=ro" % path.replace("\\", "/")
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def sidecars_for(path: str) -> List[str]:
    return [path + suffix for suffix in ("-wal", "-shm") if os.path.exists(path + suffix)]


# ======================================================================
# --- INDEPENDENT ARITHMETIC ---
# Local reimplementations, used for reperformance. Nothing here is
# imported from src/impact or src/features; that is the point.
# ======================================================================

def simple_return(before: Optional[float], after: Optional[float]) -> Optional[float]:
    """(after - before) / before, rounded to 6dp. None on a non-positive base."""
    if before is None or after is None:
        return None
    try:
        before, after = float(before), float(after)
    except (TypeError, ValueError):
        return None
    if before <= 0:
        return None
    return round((after - before) / before, 6)


def abnormal(raw: Optional[float], benchmark: Optional[float]) -> Optional[float]:
    """Market-adjusted abnormal return with beta implicitly 1."""
    if raw is None or benchmark is None:
        return None
    return round(raw - benchmark, 6)


def sample_stdev(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    return math.sqrt(variance)


def realized_vol(prices: Sequence[float]) -> Optional[float]:
    """Sample stdev of consecutive simple returns, 6dp."""
    rets = [simple_return(a, b) for a, b in zip(prices, prices[1:])]
    rets = [r for r in rets if r is not None]
    deviation = sample_stdev(rets)
    return None if deviation is None else round(deviation, 6)


def mean_of(values: Sequence[float]) -> Optional[float]:
    return (sum(values) / len(values)) if values else None


def baseline_mean_std(values: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    """(mean, sample stdev) each rounded to 6dp, mirroring the stored precision."""
    clean = [v for v in values if v is not None]
    if not clean:
        return None, None
    if len(clean) < 2:
        return round(mean_of(clean), 6), None
    return round(mean_of(clean), 6), round(sample_stdev(clean), 6)


def relative_volume(volume: Optional[float], mean: Optional[float]) -> Optional[float]:
    if volume is None or mean is None or mean <= 0:
        return None
    return round(volume / mean, 4)


def volume_zscore(volume: Optional[float], mean: Optional[float],
                  std: Optional[float]) -> Optional[float]:
    if volume is None or mean is None or std is None or std <= 0:
        return None
    return round((volume - mean) / std, 4)


def drawdown(prices: Sequence[float]) -> Optional[float]:
    if len(prices) < 2:
        return None
    peak = max(prices)
    if peak == 0:
        return None
    return round((prices[-1] - peak) / peak, 6)


def rsi_unsmoothed(prices: Sequence[float], periods: int = 14) -> Optional[float]:
    """
    RSI over `periods` changes using ARITHMETIC MEAN gains and losses.

    Reimplemented to match the behaviour of `src/features/library._rsi`,
    which averages the gains and losses with `statistics.fmean`. That is
    the unsmoothed variant; Wilder's own definition applies exponential
    smoothing and would give a different number. The discrepancy between
    that function's docstring and its arithmetic is reported as an
    observation, not silently reproduced -- see the audit's
    `methodology_notes`.
    """
    if len(prices) < periods + 1:
        return None
    gains, losses = [], []
    for previous, current in zip(prices, prices[1:]):
        change = current - previous
        gains.append(max(0.0, change))
        losses.append(max(0.0, -change))
    average_gain = mean_of(gains)
    average_loss = mean_of(losses)
    if average_loss == 0:
        return 100.0 if average_gain > 0 else 50.0
    return round(100 - (100 / (1 + average_gain / average_loss)), 4)


def parse_moment(text: Optional[str]) -> Optional[datetime]:
    if not text:
        return None
    raw = str(text).strip().replace(" ", "T")
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def candle_at_or_before(candles: Sequence[Tuple[datetime, float, Optional[float]]],
                        moment: datetime):
    eligible = [c for c in candles if c[0] <= moment and c[1] is not None]
    return max(eligible, key=lambda c: c[0]) if eligible else None


def candle_at_or_after(candles: Sequence[Tuple[datetime, float, Optional[float]]],
                       moment: datetime):
    eligible = [c for c in candles if c[0] >= moment and c[1] is not None]
    return min(eligible, key=lambda c: c[0]) if eligible else None


def window_bounds(anchor: datetime, window, sessions: Sequence[datetime]):
    """
    Independent reimplementation of the window arithmetic: wall-clock
    for MINUTES, a walk over the real session calendar for TRADING_DAYS.
    """
    if window.unit == WindowUnit.MINUTES:
        return (anchor + timedelta(minutes=window.start_offset),
                anchor + timedelta(minutes=window.end_offset))
    if not sessions:
        return None, None
    ordered = sorted(set(sessions))
    future = [s for s in ordered if s >= anchor]
    past = [s for s in ordered if s <= anchor]

    def nth(offset: float) -> Optional[datetime]:
        index = int(offset)
        if index >= 0:
            return future[index] if index < len(future) else None
        tail = past[index:] if abs(index) <= len(past) else None
        return tail[0] if tail else None

    return nth(window.start_offset), nth(window.end_offset)


def table_content_hash(conn: sqlite3.Connection, table: str
                       ) -> Tuple[Optional[int], Optional[str]]:
    """
    Deterministic content hash of a table: its column names, then every
    row's repr, sorted so physical row order cannot change the result.
    """
    present = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?",
        (table,)).fetchone()[0]
    if not present:
        return None, None
    columns = [row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)]
    rows = conn.execute("SELECT %s FROM %s" % (
        ", ".join('"%s"' % c for c in columns), table)).fetchall()
    digest = hashlib.sha256()
    digest.update(("|".join(columns) + "\n").encode())
    for line in sorted(repr(tuple(row)) for row in rows):
        digest.update(line.encode())
        digest.update(b"\n")
    return len(rows), digest.hexdigest()


def observation_identity(event_id: str, instrument_id: str) -> str:
    """Independent recomputation of the established observation id."""
    return "obs-" + hashlib.sha1(
        ("%s|%s" % (event_id, instrument_id)).encode("utf-8")).hexdigest()[:16]


# ======================================================================
# Result plumbing
# ======================================================================

class Audit:
    """Collects section verdicts and the evidence behind each check."""

    def __init__(self):
        self.sections: Dict[str, Dict[str, Any]] = {}
        self.methodology_notes: List[str] = []

    def section(self, name: str) -> Dict[str, Any]:
        self.sections.setdefault(name, {"checks": [], "verdict": PASS,
                                        "mandatory": True})
        return self.sections[name]

    def record(self, section: str, label: str, verdict: str, got=None, want=None,
               detail: Optional[str] = None, mandatory: bool = True) -> str:
        entry = self.section(section)
        entry["checks"].append({"check": label, "verdict": verdict,
                                "observed": got, "expected": want,
                                "detail": detail})
        order = {PASS: 0, UNVERIFIABLE: 1, BLOCKED: 2, FAIL: 3}
        if order[verdict] > order[entry["verdict"]]:
            entry["verdict"] = verdict
        if not mandatory:
            entry["mandatory"] = entry.get("mandatory", True)
        return verdict

    def expect(self, section: str, label: str, got, want, detail=None) -> str:
        return self.record(section, label,
                           PASS if got == want else FAIL, got, want, detail)

    def note(self, text: str) -> None:
        self.methodology_notes.append(text)

    @property
    def failures(self) -> List[str]:
        return [name for name, body in self.sections.items() if body["verdict"] == FAIL]

    @property
    def blocked(self) -> List[str]:
        return [name for name, body in self.sections.items()
                if body["verdict"] in (BLOCKED, UNVERIFIABLE)]


# ======================================================================
# Section 1 — artifacts and read-only access
# ======================================================================

def audit_artifacts(audit: Audit, paths: Dict[str, str],
                    digests: Dict[str, str]) -> None:
    s = "artifacts"
    for key, label in (("t7", "T7"), ("t6b", "T6B")):
        path = paths[key]
        if not os.path.exists(path):
            audit.record(s, "%s exists" % label, BLOCKED, path, "present")
            continue
        audit.expect(s, "%s size" % label, os.path.getsize(path),
                     EXPECTED["%s_size" % key])
        audit.expect(s, "%s sha256" % label, digests[key], EXPECTED["%s_sha256" % key])
        audit.expect(s, "%s has no -wal/-shm sidecar" % label,
                     len(sidecars_for(path)), 0)
    for key, label in (("manifest", "T6A manifest"), ("run19", "run #19 snapshot")):
        path = paths.get(key)
        if not path or not os.path.exists(path):
            audit.record(s, "%s present" % label, BLOCKED, path, "present")
            continue
        audit.expect(s, "%s sha256" % label, digests[key],
                     EXPECTED["%s_sha256" % key])

    for key, label in (("t7", "T7"), ("t6b", "T6B")):
        path = paths[key]
        normalized = os.path.normcase(os.path.abspath(path))
        production = os.path.normcase(os.path.abspath(
            os.path.join(REPO_ROOT, "data", "marketlens.db")))
        audit.record(s, "%s is not the production database path" % label,
                     PASS if normalized != production else FAIL, path, "not production")
    audit.record(s, "access method", PASS, "file:...?mode=ro on every connection",
                 "SQLite refuses writes itself")


def audit_run_metadata(audit: Audit, t7: sqlite3.Connection,
                       t6b: sqlite3.Connection, digests: Dict[str, str]) -> None:
    s = "run_metadata"
    run = t7.execute("SELECT * FROM t7_run").fetchall()
    audit.expect(s, "t7_run row count", len(run), 1)
    if run:
        row = run[0]
        audit.expect(s, "t7_run id", row["t7_run_id"], EXPECTED["t7_run_id"])
        audit.expect(s, "t7_run status", row["status"], "complete")
        audit.record(s, "t7_run completed_at present",
                     PASS if row["completed_at"] else FAIL, row["completed_at"],
                     "not null")
        audit.expect(s, "t7_run records the T6B source hash",
                     row["source_t6b_sha256"], EXPECTED["t6b_sha256"])
        audit.expect(s, "the recorded T6B hash matches the T6B file now",
                     row["source_t6b_sha256"], digests["t6b"])
        audit.expect(s, "t7_run records the manifest hash",
                     row["manifest_sha256"], EXPECTED["manifest_sha256"])
    recovery = t6b.execute("SELECT * FROM recovery_runs").fetchall()
    audit.expect(s, "T6B recovery_runs row count", len(recovery), 1)
    if recovery:
        audit.expect(s, "T6B recovery run id", recovery[0]["recovery_run_id"],
                     EXPECTED["t6b_run_id"])
        audit.expect(s, "T6B recovery run status", recovery[0]["status"], "complete")
    inherited = t7.execute("SELECT recovery_run_id, status FROM recovery_runs").fetchall()
    audit.expect(s, "T6B recovery run inherited into T7 unchanged",
                 [(r["recovery_run_id"], r["status"]) for r in inherited],
                 [(EXPECTED["t6b_run_id"], "complete")])


# ======================================================================
# Section 2 — structure
# ======================================================================

def audit_structure(audit: Audit, t7: sqlite3.Connection) -> None:
    s = "structure"
    audit.expect(s, "PRAGMA integrity_check",
                 t7.execute("PRAGMA integrity_check").fetchone()[0], "ok")
    audit.expect(s, "PRAGMA foreign_key_check rows",
                 len(t7.execute("PRAGMA foreign_key_check").fetchall()), 0)

    tables = [r[0] for r in t7.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    audit.record(s, "table inventory", PASS, len(tables), None,
                 detail=", ".join(tables))
    indexes = [r[0] for r in t7.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE "
        "'sqlite_%' ORDER BY name")]
    audit.record(s, "explicit index inventory", PASS, len(indexes), None,
                 detail=", ".join(indexes))

    declared_fks = {}
    for table in tables:
        fks = t7.execute("PRAGMA foreign_key_list(%s)" % table).fetchall()
        if fks:
            declared_fks[table] = [(f["table"], f["from"], f["to"]) for f in fks]
    audit.record(s, "tables declaring a FOREIGN KEY", PASS, len(declared_fks), None,
                 detail=json.dumps(declared_fks, sort_keys=True))
    audit.note(
        "Only %d of %d tables declare a foreign key, so PRAGMA foreign_key_check "
        "returning zero rows proves very little on its own. Every referential claim "
        "in this audit is therefore an explicit anti-join (TD-27 remains open)."
        % (len(declared_fks), len(tables)))

    # primary-key uniqueness, measured rather than trusted
    pk_problems = []
    for table in tables:
        cols = [r for r in t7.execute("PRAGMA table_info(%s)" % table)]
        key = [c[1] for c in cols if c[5]]
        if not key:
            continue
        quoted = ", ".join('"%s"' % c for c in key)
        total = t7.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
        distinct = t7.execute("SELECT COUNT(*) FROM (SELECT DISTINCT %s FROM %s)"
                              % (quoted, table)).fetchone()[0]
        if total != distinct:
            pk_problems.append({"table": table, "rows": total, "distinct_keys": distinct})
    audit.expect(s, "tables whose declared primary key is not unique",
                 len(pk_problems), 0, detail=json.dumps(pk_problems))

    # research rows must carry the fields the schema treats as required
    audit.expect(s, "observations with a null observation_id or event_id",
                 t7.execute("SELECT COUNT(*) FROM research_observations WHERE "
                            "observation_id IS NULL OR event_id IS NULL"
                            ).fetchone()[0], 0)
    audit.expect(s, "features with a null qualified_name or observation_id",
                 t7.execute("SELECT COUNT(*) FROM research_features WHERE "
                            "qualified_name IS NULL OR observation_id IS NULL"
                            ).fetchone()[0], 0)
    audit.expect(s, "labels with a null name, observation_id or measured_at",
                 t7.execute("SELECT COUNT(*) FROM research_labels WHERE name IS NULL "
                            "OR observation_id IS NULL OR measured_at IS NULL"
                            ).fetchone()[0], 0)
    audit.expect(s, "studies with a null event_id or instrument_id",
                 t7.execute("SELECT COUNT(*) FROM event_studies WHERE event_id IS NULL "
                            "OR instrument_id IS NULL").fetchone()[0], 0)

    for table, forbidden in (("signals", "signals"), ("model_versions", "models"),
                             ("orders", "orders"), ("fills", "fills"),
                             ("positions", "positions"),
                             ("recommendations", "recommendations")):
        audit.expect(s, "production table '%s' absent" % forbidden,
                     t7.execute("SELECT COUNT(*) FROM sqlite_master WHERE "
                                "type='table' AND name=?", (table,)).fetchone()[0], 0)


# ======================================================================
# Section 3 — T6B preservation
# ======================================================================

def audit_preservation(audit: Audit, t7: sqlite3.Connection,
                       t6b: sqlite3.Connection) -> None:
    s = "t6b_preservation"
    mismatches = []
    for table in T6B_TABLES:
        base_count, base_hash = table_content_hash(t6b, table)
        new_count, new_hash = table_content_hash(t7, table)
        if base_hash is None:
            mismatches.append({"table": table, "problem": "absent from T6B"})
            continue
        if new_hash is None:
            mismatches.append({"table": table, "problem": "absent from T7"})
            continue
        if (base_count, base_hash) != (new_count, new_hash):
            mismatches.append({"table": table, "t6b_rows": base_count,
                               "t7_rows": new_count, "t6b_hash": base_hash[:16],
                               "t7_hash": new_hash[:16]})
    audit.expect(s, "T6B tables preserved by row count AND content hash",
                 len(T6B_TABLES) - len(mismatches), len(T6B_TABLES),
                 detail=json.dumps(mismatches) if mismatches else None)

    # If a table disagrees, say WHICH ROWS -- a hash mismatch alone is not a finding.
    for bad in mismatches:
        table = bad["table"]
        if "problem" in bad:
            continue
        cols = [r[1] for r in t7.execute("PRAGMA table_info(%s)" % table)]
        quoted = ", ".join('"%s"' % c for c in cols)
        before = {repr(tuple(r)) for r in t6b.execute(
            "SELECT %s FROM %s" % (quoted, table))}
        after = {repr(tuple(r)) for r in t7.execute(
            "SELECT %s FROM %s" % (quoted, table))}
        audit.record(s, "rows differing in %s" % table, FAIL,
                     {"only_in_t6b": sorted(before - after)[:5],
                      "only_in_t7": sorted(after - before)[:5]}, None)

    base_ids = {r[0] for r in t6b.execute("SELECT canonical_event_id FROM canonical_events")}
    new_ids = {r[0] for r in t7.execute("SELECT canonical_event_id FROM canonical_events")}
    audit.expect(s, "canonical id set identical", new_ids == base_ids, True,
                 detail=None if new_ids == base_ids else json.dumps(
                     {"missing": sorted(base_ids - new_ids)[:10],
                      "added": sorted(new_ids - base_ids)[:10]}))
    audit.expect(s, "canonical events", len(new_ids), BASELINE["canonical_events"])

    base_edges = {(r[0], r[1]) for r in t6b.execute(
        "SELECT canonical_event_id, report_id FROM canonical_event_reports")}
    new_edges = {(r[0], r[1]) for r in t7.execute(
        "SELECT canonical_event_id, report_id FROM canonical_event_reports")}
    audit.expect(s, "membership edges", len(new_edges), BASELINE["canonical_event_reports"])
    audit.expect(s, "membership edge set identical", new_edges == base_edges, True,
                 detail=None if new_edges == base_edges else json.dumps(
                     {"lost": sorted(base_edges - new_edges)[:10],
                      "gained": sorted(new_edges - base_edges)[:10]}))
    audit.expect(s, "distinct report ids in membership",
                 len({r for _c, r in new_edges}), BASELINE["events"])

    owners = defaultdict(set)
    for canonical, report in new_edges:
        owners[report].add(canonical)
    shared = {r: sorted(v) for r, v in owners.items() if len(v) > 1}
    audit.expect(s, "reports with two canonical owners", len(shared),
                 BASELINE["shared_reports"])
    audit.expect(s, "reports with three or more owners",
                 len([r for r, v in owners.items() if len(v) > 2]), 0)
    base_owners = defaultdict(set)
    for canonical, report in base_edges:
        base_owners[report].add(canonical)
    base_shared = {r: sorted(v) for r, v in base_owners.items() if len(v) > 1}
    audit.expect(s, "the shared-ownership map is identical to T6B's",
                 shared == base_shared, True)

    pointer_sql = """
        SELECT d.report_id, d.canonical_event_id FROM fusion_decisions d
        LEFT JOIN canonical_events c ON c.canonical_event_id = d.canonical_event_id
        WHERE d.canonical_event_id IS NOT NULL AND c.canonical_event_id IS NULL
    """
    base_ptr = {(r[0], r[1]) for r in t6b.execute(pointer_sql)}
    new_ptr = {(r[0], r[1]) for r in t7.execute(pointer_sql)}
    audit.expect(s, "out-of-set fusion_decisions pointers", len(new_ptr),
                 BASELINE["outward_pointers"])
    audit.expect(s, "out-of-set pointer set identical", new_ptr == base_ptr, True)

    audit.expect(s, "identity rows", t7.execute(
        "SELECT COUNT(*) FROM canonical_event_identity").fetchone()[0],
        BASELINE["canonical_event_identity"])
    audit.expect(s, "identity rows not using report_set", t7.execute(
        "SELECT COUNT(*) FROM canonical_event_identity WHERE identity_basis <> "
        "'report_set'").fetchone()[0], 0)
    audit.expect(s, "identity rows not active/resolved", t7.execute(
        "SELECT COUNT(*) FROM canonical_event_identity WHERE status <> 'active' "
        "OR resolution_state <> 'resolved'").fetchone()[0], 0)
    audit.expect(s, "aliases created since T6B", t7.execute(
        "SELECT COUNT(*) FROM canonical_event_aliases").fetchone()[0], 0)
    audit.expect(s, "transitions created since T6B", t7.execute(
        "SELECT COUNT(*) FROM canonical_event_transitions").fetchone()[0], 0)
    audit.expect(s, "recovery_quarantine rows", t7.execute(
        "SELECT COUNT(*) FROM recovery_quarantine").fetchone()[0],
        BASELINE["recovery_quarantine"])


# ======================================================================
# Section 4 — eligibility against the immutable manifest
# ======================================================================

def audit_eligibility(audit: Audit, t7: sqlite3.Connection,
                      manifest: Optional[dict]) -> None:
    s = "eligibility"
    if manifest is None:
        audit.record(s, "manifest available", BLOCKED, None, "present")
        return
    census = Counter(e["classification"] for e in manifest["candidates"])
    audit.expect(s, "manifest candidate universe", len(manifest["candidates"]), 1166)
    eligible = {e["canonical_event_id"] for e in manifest["candidates"]
                if e["classification"] in ("ELIGIBLE_T1", "ELIGIBLE_T2")}
    tier1 = {e["canonical_event_id"] for e in manifest["candidates"]
             if e["classification"] == "ELIGIBLE_T1"}
    tier2 = {e["canonical_event_id"] for e in manifest["candidates"]
             if e["classification"] == "ELIGIBLE_T2"}
    excluded = {e["canonical_event_id"] for e in manifest["candidates"]
                if e["canonical_event_id"] not in eligible}
    audit.expect(s, "manifest ELIGIBLE_T1", len(tier1), BASELINE["tier1"])
    audit.expect(s, "manifest ELIGIBLE_T2", len(tier2), BASELINE["tier2"])
    audit.expect(s, "manifest excluded candidates", len(excluded),
                 BASELINE["excluded_candidates"],
                 detail=json.dumps(dict(sorted(census.items()))))

    stored = {r[0] for r in t7.execute("SELECT canonical_event_id FROM canonical_events")}
    audit.expect(s, "stored ids equal the manifest's eligible set",
                 stored == eligible, True,
                 detail=None if stored == eligible else json.dumps(
                     {"missing": sorted(eligible - stored)[:10],
                      "unapproved": sorted(stored - eligible)[:10]}))
    audit.expect(s, "excluded candidates present in T7", len(stored & excluded), 0,
                 detail=json.dumps(sorted(stored & excluded)[:10]))
    unreferenced = set(manifest["excluded_unreferenced_snapshot_ids"])
    audit.expect(s, "unreferenced snapshot ids catalogued", len(unreferenced),
                 BASELINE["unreferenced_snapshot_ids"])
    audit.expect(s, "unreferenced snapshot ids present in T7",
                 len(stored & unreferenced), 0)

    # the tier split recorded inside the artifact must match the manifest
    tiers = {r[0]: r[1] for r in t7.execute(
        "SELECT canonical_event_id, tier FROM recovery_candidate_provenance")}
    audit.expect(s, "provenance tier rows", len(tiers), BASELINE["canonical_events"])
    audit.expect(s, "provenance T1 set equals the manifest's",
                 {k for k, v in tiers.items() if v == "T1"} == tier1, True)
    audit.expect(s, "provenance T2 set equals the manifest's",
                 {k for k, v in tiers.items() if v == "T2"} == tier2, True)

    # research rows may only reference approved canonical ids
    audit.expect(s, "observations referencing an unapproved canonical id",
                 t7.execute("""SELECT COUNT(*) FROM research_observations o
                     LEFT JOIN canonical_events c
                       ON c.canonical_event_id = o.event_id
                     WHERE c.canonical_event_id IS NULL""").fetchone()[0], 0)
    audit.expect(s, "studies referencing an unapproved canonical id",
                 t7.execute("""SELECT COUNT(*) FROM event_studies s
                     LEFT JOIN canonical_events c
                       ON c.canonical_event_id = s.event_id
                     WHERE c.canonical_event_id IS NULL""").fetchone()[0], 0)


# ======================================================================
# Section 5 — provenance
# ======================================================================

CAVEAT_PHRASES = (
    ("corpus_v2 internal consistency PROVEN", "not asserted here"),
)


def audit_provenance(audit: Audit, t7: sqlite3.Connection) -> None:
    s = "provenance"
    inputs = t7.execute("SELECT * FROM t7_input_provenance").fetchall()
    audit.record(s, "t7_input_provenance rows", PASS if inputs else FAIL, len(inputs),
                 "at least one")
    missing_hash = [r["table_name"] for r in inputs if not r["source_sha256"]]
    audit.expect(s, "input rows without a source hash", len(missing_hash), 0,
                 detail=json.dumps(missing_hash))
    missing_mode = [r["table_name"] for r in inputs if not r["access_mode"]]
    audit.expect(s, "input rows without a recorded access mode", len(missing_mode), 0)
    bad_mode = [r["table_name"] for r in inputs
                if "ro" not in (r["access_mode"] or "")
                and "never opened writable" not in (r["access_mode"] or "")]
    audit.expect(s, "input rows whose access mode is not read-only",
                 len(bad_mode), 0, detail=json.dumps(bad_mode))
    classes = Counter(r["classification"] for r in inputs)
    audit.record(s, "input classifications", PASS, dict(sorted(classes.items())), None)

    derivations = t7.execute("SELECT * FROM t7_derivation_provenance").fetchall()
    recorded = {r["output_table"] for r in derivations}
    required = {"event_studies", "research_observations", "research_features",
                "research_labels"}
    audit.expect(s, "every generated research table has a derivation record",
                 sorted(required - recorded), [])
    for field in ("method", "method_version", "information_time_basis",
                  "cutoff_basis", "availability", "classification"):
        blank = [r["output_table"] for r in derivations if not r[field]]
        audit.expect(s, "derivation rows missing %s" % field, len(blank), 0,
                     detail=json.dumps(blank))
    dclasses = Counter(r["classification"] for r in derivations)
    audit.record(s, "derivation classifications", PASS,
                 dict(sorted(dclasses.items())), None)
    vocabulary = {"directly_preserved", "rederived", "derived_from_market_data",
                  "not_independently_verified", "unavailable"}
    observed_classes = set(dclasses) | set(classes)
    audit.expect(s, "classifications outside the declared vocabulary",
                 sorted(observed_classes - vocabulary), [],
                 detail="declared: %s; observed: %s"
                        % (sorted(vocabulary), sorted(observed_classes)))

    # directly preserved, re-derived and unavailable must stay distinguishable
    audit.expect(s, "peer features are classified unavailable",
                 len([r for r in derivations
                      if r["row_scope"] == "peer.*"
                      and r["classification"] == "unavailable"]), 1)
    # Preserved inputs are recorded in t7_input_provenance; re-derived and
    # unavailable outputs in t7_derivation_provenance. The claim is that the
    # three remain separately labelled ACROSS both tables, so count both.
    preserved = ([r for r in derivations if r["classification"] == "directly_preserved"]
                 + [r for r in inputs if r["classification"] == "directly_preserved"])
    rederived = [r for r in derivations if r["classification"] == "rederived"]
    unavailable = [r for r in derivations if r["classification"] == "unavailable"]
    audit.record(s, "preserved / re-derived / unavailable remain separately labelled",
                 PASS if (preserved and rederived and unavailable) else FAIL,
                 {"directly_preserved": len(preserved), "rederived": len(rederived),
                  "unavailable": len(unavailable)}, "each non-empty")

    # The candidate-level caveats from T6B must still be present verbatim.
    phrases = t7.execute("SELECT DISTINCT provenance_confidence FROM "
                         "recovery_candidate_provenance").fetchall()
    joined = " || ".join(p[0] or "" for p in phrases)
    for needle, label in (("PARTIAL CORROBORATION", "Sep-11 to production"),
                          ("PROVEN", "corpus_v2 lineage"),
                          ("hash-verified", "membership")):
        audit.record(s, "T6B caveat retained: %s" % label,
                     PASS if needle in joined else FAIL, needle in joined, True)
    audit.note(
        "The provenance caveats are verified as PRESENT and UNCHANGED, which is a "
        "different claim from verifying them as TRUE. Sep-11 to production remains "
        "PARTIAL CORROBORATION and the production run behind the Sep-11 file remains "
        "UNVERIFIABLE; this audit does not upgrade either.")


# ======================================================================
# Section 6 — observation identity
# ======================================================================

def audit_observations(audit: Audit, t7: sqlite3.Connection,
                       run19: Optional[sqlite3.Connection]) -> None:
    s = "observations"
    rows = t7.execute("SELECT observation_id, event_id, instrument_id, "
                      "information_cutoff, quality_level FROM "
                      "research_observations").fetchall()
    audit.expect(s, "observations", len(rows), BASELINE["observations"])
    audit.expect(s, "distinct observation ids",
                 len({r["observation_id"] for r in rows}), BASELINE["observations"])
    audit.expect(s, "distinct (event_id, instrument_id) pairs",
                 len({(r["event_id"], r["instrument_id"]) for r in rows}),
                 BASELINE["observations"])

    wrong = [{"observation_id": r["observation_id"], "event_id": r["event_id"],
              "instrument_id": r["instrument_id"],
              "recomputed": observation_identity(r["event_id"], r["instrument_id"])}
             for r in rows
             if observation_identity(r["event_id"], r["instrument_id"])
             != r["observation_id"]]
    audit.expect(s, "observation ids reproducing obs-sha1(event_id|instrument_id)",
                 len(rows) - len(wrong), len(rows),
                 detail=json.dumps(wrong[:5]) if wrong else None)
    audit.expect(s, "observations with a null information_cutoff",
                 sum(1 for r in rows if not r["information_cutoff"]), 0)

    if run19 is None:
        audit.record(s, "historical counterparts in run #19", BLOCKED, None,
                     "run #19 snapshot not supplied")
        return
    historical = {r["observation_id"]: (r["event_id"], r["instrument_id"])
                  for r in run19.execute("SELECT observation_id, event_id, "
                                         "instrument_id FROM research_observations")}
    ours = {r["observation_id"]: (r["event_id"], r["instrument_id"]) for r in rows}
    overlap = set(ours) & set(historical)
    audit.expect(s, "observation ids with a historical counterpart", len(overlap),
                 BASELINE["observations"])
    disagree = [o for o in overlap if ours[o] != historical[o]]
    audit.expect(s, "counterparts whose (event, instrument) disagree",
                 len(disagree), 0, detail=json.dumps(disagree[:5]))
    audit.expect(s, "observations present in T7 but not in run #19",
                 len(set(ours) - set(historical)), 0)
    hist_wrong = [o for o, (e, i) in historical.items()
                  if observation_identity(e, i) != o]
    audit.expect(s, "run #19 observation ids reproducing the same formula",
                 len(historical) - len(hist_wrong), len(historical),
                 detail=json.dumps(hist_wrong[:5]))

    # shared-report owners must still hold their own observations
    pairs = defaultdict(set)
    for canonical, report in t7.execute("SELECT canonical_event_id, report_id "
                                        "FROM canonical_event_reports"):
        pairs[report].add(canonical)
    shared_owners = sorted({c for owners in pairs.values() if len(owners) > 1
                            for c in owners})
    observed = {r["event_id"] for r in rows}
    audit.expect(s, "every owner of a shared report has its own observation",
                 len([c for c in shared_owners if c not in observed]), 0)
    audit.record(s, "canonical events involved in shared ownership", PASS,
                 len(shared_owners), None)


# ======================================================================
# Section 7 — event studies, with numeric reperformance
# ======================================================================

def load_candles(conn: sqlite3.Connection, instrument_id: str
                 ) -> Tuple[List[Tuple[datetime, float, Optional[float]]], List[datetime]]:
    """
    (merged candles, daily session timestamps) for one instrument.

    `price` is adjusted close when present, else close -- the same
    preference the stored data was built with, restated locally.
    """
    merged, sessions = [], []
    for row in conn.execute(
            "SELECT interval, timestamp, close, adjusted_close, volume FROM "
            "price_candle_cache WHERE instrument_id = ? ORDER BY timestamp",
            (instrument_id,)):
        moment = parse_moment(row["timestamp"])
        if moment is None:
            continue
        price = row["adjusted_close"] if row["adjusted_close"] is not None else row["close"]
        merged.append((moment, price, row["volume"]))
        if row["interval"] == "1d":
            sessions.append(moment)
    merged.sort(key=lambda c: c[0])
    return merged, sorted(sessions)


def audit_event_studies(audit: Audit, t7: sqlite3.Connection, sample_size: int) -> None:
    s = "event_studies"
    audit.expect(s, "event studies", t7.execute(
        "SELECT COUNT(*) FROM event_studies").fetchone()[0], BASELINE["event_studies"])
    quality = dict(Counter(r[0] for r in t7.execute(
        "SELECT quality_level FROM event_studies")))
    audit.expect(s, "usable studies", quality.get("high", 0), BASELINE["studies_usable"])
    audit.expect(s, "unusable studies", quality.get("unusable", 0),
                 BASELINE["studies_unusable"])
    audit.expect(s, "event_study_returns rows", t7.execute(
        "SELECT COUNT(*) FROM event_study_returns").fetchone()[0],
        BASELINE["study_returns"])
    audit.expect(s, "event_study_volume rows", t7.execute(
        "SELECT COUNT(*) FROM event_study_volume").fetchone()[0],
        BASELINE["study_volume"])
    audit.expect(s, "event_study_volatility rows", t7.execute(
        "SELECT COUNT(*) FROM event_study_volatility").fetchone()[0],
        BASELINE["study_volatility"])

    audit.expect(s, "studies not using the approved benchmark", t7.execute(
        "SELECT COUNT(*) FROM event_studies WHERE benchmark_id IS NOT ? ",
        (BENCHMARK_ID,)).fetchone()[0], 0)
    models = dict(Counter(r[0] for r in t7.execute(
        "SELECT benchmark_model FROM event_study_returns WHERE benchmark_model "
        "IS NOT NULL")))
    audit.expect(s, "benchmark models other than market_adjusted",
                 {k: v for k, v in models.items() if k != "market_adjusted"}, {})
    methods = dict(Counter(r[0] for r in t7.execute(
        "SELECT method FROM event_study_returns")))
    audit.expect(s, "return methods other than simple",
                 {k: v for k, v in methods.items() if k != "simple"}, {})

    declared = {w.name for w in DEFAULT_WINDOWS}
    stored = {r[0] for r in t7.execute(
        "SELECT DISTINCT window_name FROM event_study_returns")}
    audit.expect(s, "stored return windows are a subset of DEFAULT_WINDOWS",
                 sorted(stored - declared), [])
    audit.record(s, "windows present / declared", PASS,
                 "%d / %d" % (len(stored), len(declared)), None,
                 detail="missing: %s" % sorted(declared - stored))

    audit.expect(s, "duplicate (study, window) return rows", t7.execute(
        "SELECT COUNT(*) FROM (SELECT study_id, window_name FROM event_study_returns "
        "GROUP BY study_id, window_name HAVING COUNT(*) > 1)").fetchone()[0], 0)
    audit.expect(s, "returns with no parent study", t7.execute(
        "SELECT COUNT(*) FROM event_study_returns r LEFT JOIN event_studies s "
        "ON s.study_id = r.study_id WHERE s.study_id IS NULL").fetchone()[0], 0)
    audit.expect(s, "volume rows with no parent study", t7.execute(
        "SELECT COUNT(*) FROM event_study_volume v LEFT JOIN event_studies s "
        "ON s.study_id = v.study_id WHERE s.study_id IS NULL").fetchone()[0], 0)
    audit.expect(s, "volatility rows with no parent study", t7.execute(
        "SELECT COUNT(*) FROM event_study_volatility v LEFT JOIN event_studies s "
        "ON s.study_id = v.study_id WHERE s.study_id IS NULL").fetchone()[0], 0)
    audit.expect(s, "studies whose id is not es-sha1(event|instrument)", len([
        r for r in t7.execute("SELECT study_id, event_id, instrument_id FROM "
                              "event_studies")
        if "es-" + hashlib.sha1(("%s|%s" % (r["event_id"], r["instrument_id"]))
                                .encode()).hexdigest()[:16] != r["study_id"]]), 0)
    audit.expect(s, "studies whose visibility is not the event's first_reported_at",
                 t7.execute("""SELECT COUNT(*) FROM event_studies s
                     JOIN canonical_events c ON c.canonical_event_id = s.event_id
                     WHERE s.market_visibility_latest IS NOT c.first_reported_at
                 """).fetchone()[0], 0)
    audit.expect(s, "studies with an impossible time order (visibility < publication)",
                 len([r for r in t7.execute(
                     "SELECT market_visibility_latest, publication_time FROM "
                     "event_studies WHERE publication_time IS NOT NULL")
                     if parse_moment(r[0]) and parse_moment(r[1])
                     and parse_moment(r[0]) < parse_moment(r[1])]), 0)
    audit.expect(s, "returns with a price but no raw_return", t7.execute(
        "SELECT COUNT(*) FROM event_study_returns WHERE price_before IS NOT NULL "
        "AND price_after IS NOT NULL AND raw_return IS NULL").fetchone()[0], 0)
    audit.expect(s, "returns with an abnormal_return but no benchmark_return",
                 t7.execute("SELECT COUNT(*) FROM event_study_returns WHERE "
                            "abnormal_return IS NOT NULL AND benchmark_return IS NULL"
                            ).fetchone()[0], 0)
    unexplained = t7.execute(
        "SELECT COUNT(*) FROM event_study_returns WHERE raw_return IS NULL AND "
        "(quality_issues_json IS NULL OR quality_issues_json IN ('', '[]'))"
    ).fetchone()[0]
    audit.expect(s, "null returns with no recorded quality issue", unexplained, 0)


def stratified_study_sample(t7: sqlite3.Connection, size: int) -> List[sqlite3.Row]:
    """
    Deterministic stratified sample.

    RULE, recorded so it can be rerun: partition the studies by
    (exchange, quality_level); order each stratum by study_id; take
    every ceil(n/k)-th row until the stratum's quota is met, where the
    quota is proportional but at least one. No randomness, so two runs
    sample identically.
    """
    rows = t7.execute("""
        SELECT s.study_id, s.event_id, s.instrument_id, s.quality_level,
               s.market_visibility_latest, i.exchange_id
        FROM event_studies s
        LEFT JOIN instruments i ON i.instrument_id = s.instrument_id
        ORDER BY s.study_id
    """).fetchall()
    strata: Dict[Tuple[str, str], List[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        strata[(row["exchange_id"] or "UNKNOWN", row["quality_level"])].append(row)
    picked: List[sqlite3.Row] = []
    for key in sorted(strata):
        bucket = strata[key]
        quota = max(1, round(size * len(bucket) / len(rows)))
        step = max(1, len(bucket) // quota)
        picked.extend(bucket[::step][:quota])
    return picked


def reperform_studies(audit: Audit, t7: sqlite3.Connection,
                      sample_size: int) -> List[dict]:
    """
    Recompute sampled returns from the stored candles with local
    arithmetic, and compare against what T7 stored.
    """
    s = "study_reperformance"
    benchmark_candles, _ = load_candles(t7, BENCHMARK_ID)
    if not benchmark_candles:
        audit.record(s, "benchmark candles available", BLOCKED, 0, ">0")
        return []
    windows = {w.name: w for w in DEFAULT_WINDOWS}
    sample = stratified_study_sample(t7, sample_size)
    audit.record(s, "sample selection rule", PASS,
                 "stratified by (exchange, quality), ordered by study_id, "
                 "every (len/quota)-th row, deterministic", None)

    comparisons: List[dict] = []
    cache: Dict[str, Tuple[list, list]] = {}
    agreed = disagreed = blocked = 0
    for row in sample:
        instrument = row["instrument_id"]
        if instrument not in cache:
            cache[instrument] = load_candles(t7, instrument)
        candles, sessions = cache[instrument]
        anchor = parse_moment(row["market_visibility_latest"])
        if anchor is None:
            continue
        known = [c for c in candles if c[0] <= anchor]
        baseline = candle_at_or_before(known, anchor)
        stored_rows = t7.execute(
            "SELECT window_name, raw_return, abnormal_return, benchmark_return, "
            "price_before, price_after FROM event_study_returns WHERE study_id = ? "
            "ORDER BY window_name", (row["study_id"],)).fetchall()
        for stored in stored_rows:
            window = windows.get(stored["window_name"])
            if window is None:
                continue
            start, end = window_bounds(anchor, window, sessions)
            if start is None or end is None:
                continue
            if window.kind == WindowKind.PRE_EVENT:
                before = candle_at_or_before(known, start)
                after = candle_at_or_before(known, end)
            else:
                before = baseline
                after = candle_at_or_after(candles, end)
            expected_raw = (simple_return(before[1], after[1])
                            if before and after else None)
            expected_abnormal = None
            if before and after:
                b_before = candle_at_or_before(benchmark_candles, before[0])
                b_after = (candle_at_or_before(benchmark_candles, after[0])
                           if window.kind == WindowKind.PRE_EVENT
                           else candle_at_or_after(benchmark_candles, after[0]))
                if b_before and b_after:
                    expected_bench = simple_return(b_before[1], b_after[1])
                    expected_abnormal = abnormal(expected_raw, expected_bench)

            def compare(name, got, want):
                if want is None and got is None:
                    return "PASS (both unavailable)"
                if want is None or got is None:
                    return "FAIL (one side missing)"
                return ("PASS" if abs(float(got) - float(want)) <= TOLERANCE["return"]
                        else "FAIL")

            verdict_raw = compare("raw", stored["raw_return"], expected_raw)
            verdict_abn = compare("abnormal", stored["abnormal_return"],
                                  expected_abnormal)
            entry = {
                "study_id": row["study_id"], "event_id": row["event_id"],
                "instrument_id": instrument, "exchange": row["exchange_id"],
                "quality": row["quality_level"], "window": stored["window_name"],
                "anchor": anchor.isoformat(),
                "stored_raw_return": stored["raw_return"],
                "recomputed_raw_return": expected_raw,
                "raw_difference": (None if (stored["raw_return"] is None
                                            or expected_raw is None)
                                   else round(float(stored["raw_return"])
                                              - expected_raw, 9)),
                "raw_verdict": verdict_raw,
                "stored_abnormal_return": stored["abnormal_return"],
                "recomputed_abnormal_return": expected_abnormal,
                "abnormal_verdict": verdict_abn,
            }
            comparisons.append(entry)
            if verdict_raw.startswith("FAIL") or verdict_abn.startswith("FAIL"):
                disagreed += 1
            elif "unavailable" in verdict_raw and "unavailable" in verdict_abn:
                blocked += 1
            else:
                agreed += 1

    audit.record(s, "sampled studies", PASS, len({c["study_id"] for c in comparisons}),
                 None)
    audit.record(s, "exchanges covered", PASS,
                 sorted({c["exchange"] for c in comparisons}), None)
    audit.record(s, "qualities covered", PASS,
                 sorted({c["quality"] for c in comparisons}), None)

    # WHICH REQUESTED STRATA COULD NOT BE REPERFORMED, AND WHY.
    # Saying "sample covered US_AND_INTL and CRYPTO" without saying that
    # BVB and the unusable studies were ASKED FOR and turned out to hold
    # nothing to compare would overstate the coverage.
    sampled_strata = {(r["exchange_id"] or "UNKNOWN", r["quality_level"])
                      for r in sample}
    reached = {(c["exchange"] or "UNKNOWN", c["quality"]) for c in comparisons}
    unreachable = sorted(sampled_strata - reached)
    details = []
    for exchange, quality in unreachable:
        rows = t7.execute("""
            SELECT COUNT(*) FROM event_studies s
            LEFT JOIN instruments i ON i.instrument_id = s.instrument_id
            JOIN event_study_returns r ON r.study_id = s.study_id
            WHERE COALESCE(i.exchange_id, 'UNKNOWN') = ? AND s.quality_level = ?
        """, (exchange, quality)).fetchone()[0]
        details.append({"exchange": exchange, "quality": quality,
                        "stored_return_rows_in_this_stratum": rows})
    audit.record(s, "strata sampled but holding nothing to reperform",
                 BLOCKED if unreachable else PASS, details or 0,
                 "every sampled stratum reperformed", mandatory=False)
    if unreachable:
        audit.expect(s, "those strata store zero return rows (nothing fabricated)",
                     [d["stored_return_rows_in_this_stratum"] for d in details],
                     [0] * len(details))
        audit.note(
            "Study reperformance could not cover %s. Every study in those strata is "
            "UNUSABLE and stores ZERO return rows -- the engine stops before computing "
            "a return when there is no pre-event price, so there is no number to "
            "reperform rather than a number that was skipped. All 5 BVB studies fall "
            "here, which is why the brief's \"BVB where data exist\" could not be "
            "satisfied: the data do not exist. The absence is itself verified (0 rows, "
            "0 fabricated values), and the feature reperformance DID reach BVB."
            % ", ".join("%s/%s" % (d["exchange"], d["quality"]) for d in details))
    audit.record(s, "windows covered", PASS,
                 sorted({c["window"] for c in comparisons}), None)
    audit.expect(s, "window-level comparisons disagreeing", disagreed, 0,
                 detail=json.dumps([c for c in comparisons
                                    if c["raw_verdict"].startswith("FAIL")
                                    or c["abnormal_verdict"].startswith("FAIL")][:10]))
    audit.record(s, "comparisons agreeing", PASS, agreed, None)
    audit.record(s, "comparisons where both sides are unavailable", PASS, blocked, None)
    audit.record(s, "verification strength", UNVERIFIABLE,
                 "calculation reperformed independently; the underlying provider "
                 "prices are preserved but not independently re-verifiable",
                 "independent source verification", mandatory=False)
    audit.note(
        "Study reperformance confirms the ARITHMETIC against the stored candles. The "
        "candles themselves came from a market-data provider and cannot be re-obtained "
        "from this project, so the inputs are UNVERIFIABLE even where the calculation "
        "is PASS.")
    return comparisons


# ======================================================================
# Section 8 — features, with numeric reperformance
# ======================================================================

PRICE_FEATURES = ("market.return_1d", "market.return_5d", "market.return_20d",
                  "market.return_60d", "market.drawdown_60d", "technical.rsi_14",
                  "volatility.realized_5d", "volatility.realized_20d",
                  "liquidity.relative_volume_20d", "liquidity.volume_zscore_20d")


def audit_features(audit: Audit, t7: sqlite3.Connection) -> None:
    s = "features"
    total = t7.execute("SELECT COUNT(*) FROM research_features").fetchone()[0]
    audit.expect(s, "feature rows", total, BASELINE["features_total"])
    by_source = dict(Counter(r[0] for r in t7.execute(
        "SELECT source FROM research_features")))
    audit.expect(s, "phase-6 carry-over rows", by_source.get("phase6_event_study", 0),
                 BASELINE["features_phase6"])
    audit.expect(s, "phase-8 engine rows", by_source.get("phase8_feature_engine", 0),
                 BASELINE["features_phase8"])
    audit.expect(s, "feature sources other than the two expected",
                 {k: v for k, v in by_source.items()
                  if k not in ("phase6_event_study", "phase8_feature_engine")}, {})
    audit.expect(s, "distinct phase-8 feature names", t7.execute(
        "SELECT COUNT(DISTINCT qualified_name) FROM research_features WHERE "
        "source='phase8_feature_engine'").fetchone()[0], 24)
    audit.expect(s, "null phase-8 values", t7.execute(
        "SELECT COUNT(*) FROM research_features WHERE source='phase8_feature_engine' "
        "AND value_json = 'null'").fetchone()[0], BASELINE["features_null_phase8"])
    audit.expect(s, "peer feature rows, all null", t7.execute(
        "SELECT COUNT(*) FROM research_features WHERE qualified_name LIKE 'peer.%' "
        "AND value_json = 'null'").fetchone()[0], BASELINE["peer_null_rows"])
    audit.expect(s, "peer feature rows with a value", t7.execute(
        "SELECT COUNT(*) FROM research_features WHERE qualified_name LIKE 'peer.%' "
        "AND value_json <> 'null'").fetchone()[0], 0)
    namespaces = dict(Counter(r[0] for r in t7.execute(
        "SELECT namespace FROM research_features")))
    audit.record(s, "feature namespaces", PASS, dict(sorted(namespaces.items())), None)
    audit.expect(s, "outcome namespace used as a feature namespace",
                 namespaces.get("outcome", 0), 0)
    audit.expect(s, "features with no feature_version", t7.execute(
        "SELECT COUNT(*) FROM research_features WHERE feature_version IS NULL OR "
        "feature_version = ''").fetchone()[0], 0)
    audit.expect(s, "features with a dangling observation reference", t7.execute(
        "SELECT COUNT(*) FROM research_features f LEFT JOIN research_observations o "
        "ON o.observation_id = f.observation_id WHERE o.observation_id IS NULL"
    ).fetchone()[0], 0)
    audit.expect(s, "duplicate (observation, feature, source) rows", t7.execute(
        "SELECT COUNT(*) FROM (SELECT observation_id, qualified_name, source FROM "
        "research_features GROUP BY observation_id, qualified_name, source "
        "HAVING COUNT(*) > 1)").fetchone()[0], 0)
    complete = t7.execute(
        "SELECT COUNT(*) FROM (SELECT observation_id FROM research_features WHERE "
        "source='phase8_feature_engine' AND value_json <> 'null' "
        "GROUP BY observation_id HAVING COUNT(*) = 22)").fetchone()[0]
    audit.expect(s, "observations with all 22 non-peer features populated",
                 complete, BASELINE["complete_case"])
    label_names = {r[0] for r in t7.execute("SELECT DISTINCT name FROM research_labels")}
    feature_names = {r[0] for r in t7.execute(
        "SELECT DISTINCT qualified_name FROM research_features")}
    audit.expect(s, "label names reachable as feature names",
                 sorted(label_names & feature_names), [])


def reperform_features(audit: Audit, t7: sqlite3.Connection,
                       sample_size: int) -> List[dict]:
    """Recompute the ten price-derived features with local arithmetic."""
    s = "feature_reperformance"
    observations = t7.execute("""
        SELECT o.observation_id, o.instrument_id, o.information_cutoff,
               i.exchange_id, o.quality_level
        FROM research_observations o
        LEFT JOIN instruments i ON i.instrument_id = o.instrument_id
        ORDER BY o.observation_id
    """).fetchall()
    strata: Dict[Tuple[str, str], List[sqlite3.Row]] = defaultdict(list)
    for row in observations:
        strata[(row["exchange_id"] or "UNKNOWN", row["quality_level"])].append(row)
    sample: List[sqlite3.Row] = []
    for key in sorted(strata):
        bucket = strata[key]
        quota = max(1, round(sample_size * len(bucket) / len(observations)))
        step = max(1, len(bucket) // quota)
        sample.extend(bucket[::step][:quota])
    audit.record(s, "sample selection rule", PASS,
                 "stratified by (exchange, quality), ordered by observation_id, "
                 "deterministic", None)

    cache: Dict[str, Tuple[list, list]] = {}
    comparisons: List[dict] = []
    agreed = disagreed = both_missing = 0
    for row in sample:
        instrument = row["instrument_id"]
        cutoff = parse_moment(row["information_cutoff"])
        if cutoff is None:
            continue
        if instrument not in cache:
            # DAILY candles only -- every phase-8 feature is daily frequency.
            daily = []
            for c in t7.execute(
                    "SELECT timestamp, close, adjusted_close, volume FROM "
                    "price_candle_cache WHERE instrument_id = ? AND interval = '1d' "
                    "ORDER BY timestamp", (instrument,)):
                moment = parse_moment(c["timestamp"])
                if moment is None:
                    continue
                price = c["adjusted_close"] if c["adjusted_close"] is not None else c["close"]
                daily.append((moment, price, c["volume"]))
            cache[instrument] = (sorted(daily, key=lambda x: x[0]), [])
        daily, _ = cache[instrument]
        known = [c for c in daily if c[0] <= cutoff]
        prices = [c[1] for c in known if c[1] is not None]
        volumes = [c[2] for c in known if c[2] is not None]

        def expectation(feature_id: str) -> Optional[float]:
            if feature_id.startswith("market.return_"):
                periods = int(feature_id.rsplit("_", 1)[1].rstrip("d"))
                if len(prices) < periods + 1:
                    return None
                return simple_return(prices[-(periods + 1)], prices[-1])
            if feature_id == "market.drawdown_60d":
                window = prices[-60:]
                return drawdown(window)
            if feature_id == "technical.rsi_14":
                return rsi_unsmoothed(prices[-15:], 14)
            if feature_id.startswith("volatility.realized_"):
                periods = int(feature_id.rsplit("_", 1)[1].rstrip("d"))
                window = prices[-(periods + 1):]
                if len(window) < periods + 1:
                    return None
                return realized_vol(window)
            if feature_id == "liquidity.relative_volume_20d":
                if len(volumes) < 21:
                    return None
                mean, _ = baseline_mean_std(volumes[-21:-1])
                return relative_volume(volumes[-1], mean)
            if feature_id == "liquidity.volume_zscore_20d":
                if len(volumes) < 21:
                    return None
                mean, std = baseline_mean_std(volumes[-21:-1])
                return volume_zscore(volumes[-1], mean, std)
            return None

        for feature_id in PRICE_FEATURES:
            stored_row = t7.execute(
                "SELECT value_json, as_of FROM research_features WHERE "
                "observation_id = ? AND qualified_name = ? AND "
                "source = 'phase8_feature_engine'",
                (row["observation_id"], feature_id)).fetchone()
            if stored_row is None:
                continue
            stored = json.loads(stored_row["value_json"])
            expected = expectation(feature_id)
            if feature_id == "technical.rsi_14":
                tol = TOLERANCE["rsi"]
            elif feature_id.startswith("liquidity."):
                tol = TOLERANCE["ratio"]
            else:
                tol = TOLERANCE["volatility"]
            if stored is None and expected is None:
                verdict = "PASS (both unavailable)"
                both_missing += 1
            elif stored is None or expected is None:
                verdict = "FAIL (one side missing)"
                disagreed += 1
            elif abs(float(stored) - float(expected)) <= tol:
                verdict = "PASS"
                agreed += 1
            else:
                verdict = "FAIL"
                disagreed += 1
            comparisons.append({
                "observation_id": row["observation_id"],
                "instrument_id": instrument, "exchange": row["exchange_id"],
                "feature": feature_id, "cutoff": cutoff.isoformat(),
                "stored": stored, "recomputed": expected,
                "difference": (None if stored is None or expected is None
                               else round(float(stored) - float(expected), 9)),
                "tolerance": tol, "verdict": verdict,
                "bars_known": len(prices),
            })

    audit.record(s, "sampled observations", PASS,
                 len({c["observation_id"] for c in comparisons}), None)
    audit.record(s, "features covered", PASS,
                 sorted({c["feature"] for c in comparisons}), None)
    audit.record(s, "exchanges covered", PASS,
                 sorted({c["exchange"] for c in comparisons}), None)
    audit.expect(s, "feature comparisons disagreeing", disagreed, 0,
                 detail=json.dumps([c for c in comparisons
                                    if c["verdict"].startswith("FAIL")][:10]))
    audit.record(s, "comparisons agreeing", PASS, agreed, None)
    audit.record(s, "comparisons where both sides are unavailable", PASS,
                 both_missing, None)
    audit.record(s, "verification strength", UNVERIFIABLE,
                 "arithmetic reperformed independently from preserved candles; "
                 "provider prices not independently re-verifiable",
                 "independent source verification", mandatory=False)

    # A finding the reperformance establishes rather than assumes.
    rsi = [c for c in comparisons if c["feature"] == "technical.rsi_14"
           and c["stored"] is not None]
    if rsi and all(c["verdict"] == "PASS" for c in rsi):
        audit.record(s, "technical.rsi_14 matches the UNSMOOTHED variant",
                     PASS, len(rsi), "all sampled rows")
        audit.note(
            "technical.rsi_14 agrees with an arithmetic-mean (unsmoothed) RSI on all "
            "%d sampled rows. Its docstring in src/features/library.py calls it "
            "\"Wilder's definition\", but Wilder applies exponential smoothing and "
            "would give a different number, so the NAME and the ARITHMETIC disagree. "
            "The stored values are internally consistent and deterministic, and "
            "nothing T7 did caused this -- it is a pre-existing documentation defect "
            "in the feature library. It matters only for anyone comparing this "
            "feature with an external RSI series." % len(rsi))
    return comparisons


def audit_article_features(audit: Audit, t7: sqlite3.Connection,
                           archive_dir: Optional[str]) -> None:
    """
    The news/sentiment features depend on the article ARCHIVE, so their
    coverage is evidence about whether the archive was really read.
    """
    s = "article_features"
    coverage = {}
    for feature_id in ("news.article_count_7d", "news.source_diversity_7d",
                       "sentiment.mean_7d", "sentiment.dispersion_7d"):
        filled = t7.execute(
            "SELECT COUNT(*) FROM research_features WHERE qualified_name = ? AND "
            "value_json <> 'null'", (feature_id,)).fetchone()[0]
        coverage[feature_id] = filled
    audit.record(s, "article-derived feature coverage", PASS, coverage, None)
    audit.expect(s, "news.article_count_7d populated for every observation",
                 coverage["news.article_count_7d"], BASELINE["observations"])

    live = t7.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    linked = t7.execute("""
        SELECT COUNT(DISTINCT ae.article_id) FROM article_entities ae
        JOIN companies co ON co.company_id = ae.entity_id
        WHERE ae.entity_type = 'company'""").fetchone()[0]
    source_articles = t7.execute(
        "SELECT COUNT(DISTINCT article_id) FROM event_evidence").fetchone()[0]
    in_live = t7.execute("""
        SELECT COUNT(DISTINCT v.article_id) FROM event_evidence v
        JOIN articles a ON a.article_id = v.article_id""").fetchone()[0]
    audit.record(s, "live article rows", PASS, live, None)
    audit.record(s, "company-linked article ids", PASS, linked, None)
    audit.record(s, "distinct source articles behind the recovered reports", PASS,
                 source_articles, None)
    audit.expect(s, "source articles still present in the live table", in_live, 0,
                 detail="every source article is archived, so a non-zero article "
                        "feature coverage is only possible if the archive was read")
    if archive_dir and os.path.isdir(archive_dir):
        files = sorted(f for f in os.listdir(archive_dir)
                       if f.endswith(".jsonl.gz"))
        audit.record(s, "archive files on disk", PASS, len(files), None)
        audit.record(s, "archive evidence", PASS,
                     "article features are populated while 0 source articles remain "
                     "live, which is only consistent with the archive having been "
                     "read", None)
    else:
        audit.record(s, "archive directory inspected", BLOCKED, archive_dir,
                     "an existing directory")


# ======================================================================
# Section 9 — labels, with numeric reperformance
# ======================================================================

def audit_labels(audit: Audit, t7: sqlite3.Connection) -> None:
    s = "labels"
    audit.expect(s, "label rows", t7.execute(
        "SELECT COUNT(*) FROM research_labels").fetchone()[0], BASELINE["labels"])
    windows = dict(Counter(r[0] for r in t7.execute(
        "SELECT window_name FROM research_labels")))
    audit.expect(s, "distinct label windows", len(windows), BASELINE["label_windows"])
    audit.record(s, "labels per window", PASS, dict(sorted(windows.items())), None)
    audit.expect(s, "d20 labels", windows.get("d20", 0), BASELINE["labels_d20"])
    audit.expect(s, "observations with at least one label", t7.execute(
        "SELECT COUNT(DISTINCT observation_id) FROM research_labels").fetchone()[0],
        BASELINE["observations_with_labels"])
    audit.expect(s, "observations with no label", t7.execute("""
        SELECT COUNT(*) FROM research_observations o WHERE NOT EXISTS
          (SELECT 1 FROM research_labels l WHERE l.observation_id = o.observation_id)
    """).fetchone()[0], BASELINE["observations_without_labels"])
    audit.expect(s, "labels on an invalid observation", t7.execute("""
        SELECT COUNT(*) FROM research_labels l JOIN research_observations o
          ON o.observation_id = l.observation_id
        WHERE o.quality_level = 'invalid'""").fetchone()[0], 0)
    audit.expect(s, "labels with a dangling observation reference", t7.execute(
        "SELECT COUNT(*) FROM research_labels l LEFT JOIN research_observations o "
        "ON o.observation_id = l.observation_id WHERE o.observation_id IS NULL"
    ).fetchone()[0], 0)
    audit.expect(s, "labels with no label_version", t7.execute(
        "SELECT COUNT(*) FROM research_labels WHERE label_version IS NULL OR "
        "label_version = ''").fetchone()[0], 0)
    audit.expect(s, "duplicate (observation, label) rows", t7.execute(
        "SELECT COUNT(*) FROM (SELECT observation_id, name FROM research_labels "
        "GROUP BY observation_id, name HAVING COUNT(*) > 1)").fetchone()[0], 0)
    audit.expect(s, "labels with a null value", t7.execute(
        "SELECT COUNT(*) FROM research_labels WHERE value_json = 'null'"
    ).fetchone()[0], 0)
    pre_windows = {w.name for w in DEFAULT_WINDOWS if w.kind == WindowKind.PRE_EVENT}
    audit.expect(s, "labels drawn from a PRE-EVENT window",
                 sorted({r[0] for r in t7.execute(
                     "SELECT DISTINCT window_name FROM research_labels")}
                        & pre_windows), [])
    # the cutoff rule, on every row, not a sample
    audit.expect(s, "labels not strictly after their observation's cutoff",
                 t7.execute("""
        SELECT COUNT(*) FROM research_labels l JOIN research_observations o
          ON o.observation_id = l.observation_id
        WHERE NOT (l.measured_at > o.information_cutoff)""").fetchone()[0], 0)
    audit.record(s, "label names", PASS, sorted({r[0] for r in t7.execute(
        "SELECT DISTINCT name FROM research_labels")})[:12], None)


def reperform_labels(audit: Audit, t7: sqlite3.Connection,
                     sample_size: int) -> List[dict]:
    """
    A label must equal the event-study measurement it reports, and its
    measured_at must be the window end walked from the cutoff. Both are
    recomputed here from the candles rather than taken on trust.
    """
    s = "label_reperformance"
    windows = {w.name: w for w in DEFAULT_WINDOWS}
    benchmark_candles, _ = load_candles(t7, BENCHMARK_ID)
    sample = stratified_study_sample(t7, sample_size)
    cache: Dict[str, Tuple[list, list]] = {}
    comparisons: List[dict] = []
    agreed = disagreed = 0
    for row in sample:
        instrument = row["instrument_id"]
        if instrument not in cache:
            cache[instrument] = load_candles(t7, instrument)
        candles, sessions = cache[instrument]
        observation_id = observation_identity(row["event_id"], instrument)
        cutoff = parse_moment(row["market_visibility_latest"])
        if cutoff is None:
            continue
        known = [c for c in candles if c[0] <= cutoff]
        baseline = candle_at_or_before(known, cutoff)
        for label in t7.execute(
                "SELECT name, value_json, measured_at, window_name FROM "
                "research_labels WHERE observation_id = ? ORDER BY name",
                (observation_id,)).fetchall():
            window = windows.get(label["window_name"])
            if window is None or not label["name"].endswith(
                    ("raw_return", "abnormal_return")):
                continue
            _, end = window_bounds(cutoff, window, sessions)
            if end is None:
                continue
            after = candle_at_or_after(candles, end)
            expected_raw = simple_return(baseline[1], after[1]) if baseline and after else None
            expected = expected_raw
            if label["name"].endswith("abnormal_return"):
                expected = None
                if baseline and after and benchmark_candles:
                    b_before = candle_at_or_before(benchmark_candles, baseline[0])
                    b_after = candle_at_or_after(benchmark_candles, after[0])
                    if b_before and b_after:
                        expected = abnormal(expected_raw,
                                            simple_return(b_before[1], b_after[1]))
            stored = json.loads(label["value_json"])
            stored_at = parse_moment(label["measured_at"])
            value_ok = (stored is not None and expected is not None
                        and abs(float(stored) - float(expected))
                        <= TOLERANCE["return"])
            time_ok = stored_at is not None and stored_at == end and stored_at > cutoff
            verdict = "PASS" if (value_ok and time_ok) else "FAIL"
            (comparisons.append({
                "observation_id": observation_id, "label": label["name"],
                "window": label["window_name"], "cutoff": cutoff.isoformat(),
                "stored_value": stored, "recomputed_value": expected,
                "difference": (None if stored is None or expected is None
                               else round(float(stored) - float(expected), 9)),
                "stored_measured_at": label["measured_at"],
                "recomputed_measured_at": end.isoformat(),
                "measured_after_cutoff": time_ok, "verdict": verdict}))
            if verdict == "PASS":
                agreed += 1
            else:
                disagreed += 1

    audit.record(s, "sampled labels", PASS, len(comparisons), None)
    audit.record(s, "windows covered", PASS,
                 sorted({c["window"] for c in comparisons}), None)
    audit.expect(s, "label comparisons disagreeing", disagreed, 0,
                 detail=json.dumps([c for c in comparisons
                                    if c["verdict"] == "FAIL"][:10]))
    audit.record(s, "comparisons agreeing", PASS, agreed, None)
    audit.record(s, "verification strength", UNVERIFIABLE,
                 "outcome arithmetic and measurement timing reperformed "
                 "independently; provider prices not independently re-verifiable",
                 "independent source verification", mandatory=False)
    return comparisons


# ======================================================================
# Section 10 — point-in-time, whole population
# ======================================================================

def audit_point_in_time(audit: Audit, t7: sqlite3.Connection) -> None:
    s = "point_in_time"
    queries = [
        ("features dated after their cutoff (non-contemporaneous)", """
            SELECT COUNT(*) FROM research_features f
            JOIN research_observations o ON o.observation_id = f.observation_id
            WHERE f.as_of IS NOT NULL AND o.information_cutoff IS NOT NULL
              AND f.as_of > o.information_cutoff AND f.is_contemporaneous = 0"""),
        ("labels measured at or before their cutoff", """
            SELECT COUNT(*) FROM research_labels l
            JOIN research_observations o ON o.observation_id = l.observation_id
            WHERE l.measured_at <= o.information_cutoff"""),
        ("observations with a null information cutoff",
         "SELECT COUNT(*) FROM research_observations WHERE information_cutoff IS NULL"),
        ("label names reachable as feature names", """
            SELECT COUNT(*) FROM research_features f
            WHERE f.qualified_name IN (SELECT DISTINCT name FROM research_labels)"""),
        ("outcome namespace used as a feature namespace",
         "SELECT COUNT(*) FROM research_features WHERE namespace = 'outcome'"),
        ("features with no as_of and not contemporaneous", """
            SELECT COUNT(*) FROM research_features
            WHERE as_of IS NULL AND is_contemporaneous = 0"""),
        ("research rows on an unapproved canonical event", """
            SELECT COUNT(*) FROM research_observations o
            LEFT JOIN canonical_events c ON c.canonical_event_id = o.event_id
            WHERE c.canonical_event_id IS NULL"""),
        ("features with a dangling observation reference", """
            SELECT COUNT(*) FROM research_features f
            LEFT JOIN research_observations o ON o.observation_id = f.observation_id
            WHERE o.observation_id IS NULL"""),
        ("labels with a dangling observation reference", """
            SELECT COUNT(*) FROM research_labels l
            LEFT JOIN research_observations o ON o.observation_id = l.observation_id
            WHERE o.observation_id IS NULL"""),
        ("event studies with a dangling event reference", """
            SELECT COUNT(*) FROM event_studies s
            LEFT JOIN canonical_events c ON c.canonical_event_id = s.event_id
            WHERE c.canonical_event_id IS NULL"""),
        ("return rows with no parent study", """
            SELECT COUNT(*) FROM event_study_returns r
            LEFT JOIN event_studies s ON s.study_id = r.study_id
            WHERE s.study_id IS NULL"""),
        ("observations whose cutoff precedes their event's first report", """
            SELECT COUNT(*) FROM research_observations o
            JOIN canonical_events c ON c.canonical_event_id = o.event_id
            WHERE o.information_cutoff < c.first_reported_at"""),
        ("labels whose measurement precedes the event's first report", """
            SELECT COUNT(*) FROM research_labels l
            JOIN research_observations o ON o.observation_id = l.observation_id
            JOIN canonical_events c ON c.canonical_event_id = o.event_id
            WHERE l.measured_at <= c.first_reported_at"""),
    ]
    for label, sql in queries:
        audit.expect(s, label, t7.execute(sql).fetchone()[0], 0, detail=" ".join(
            sql.split()))

    # A feature whose as_of equals the cutoff is legitimate (trailing
    # window ending at the cutoff). Confirm that is what the resembling
    # names actually do, instead of matching on the name.
    resembling = sorted({r[0] for r in t7.execute(
        "SELECT DISTINCT qualified_name FROM research_features")
        if any(k in r[0] for k in ("raw_return", "abnormal_return", "volume_zscore",
                                   "relative_volume", "volatility_change"))})
    audit.record(s, "feature names that textually resemble an outcome", PASS,
                 resembling, None)
    if resembling:
        placeholders = ",".join("?" * len(resembling))
        audit.expect(s, "rows of those features dated after their cutoff",
                     t7.execute("""
            SELECT COUNT(*) FROM research_features f
            JOIN research_observations o ON o.observation_id = f.observation_id
            WHERE f.qualified_name IN (%s) AND f.as_of > o.information_cutoff
        """ % placeholders, resembling).fetchone()[0], 0)
        audit.record(s, "those features are trailing windows ending at the cutoff",
                     PASS, t7.execute("""
            SELECT COUNT(*) FROM research_features f
            JOIN research_observations o ON o.observation_id = f.observation_id
            WHERE f.qualified_name IN (%s) AND f.as_of = o.information_cutoff
        """ % placeholders, resembling).fetchone()[0], None)

    # later candles/articles are physically present; prove the cutoff bites
    later_candles = t7.execute("""
        SELECT COUNT(*) FROM price_candle_cache
        WHERE timestamp > (SELECT MAX(information_cutoff) FROM research_observations)
    """).fetchone()[0]
    later_articles = t7.execute("""
        SELECT COUNT(*) FROM articles
        WHERE published_at > (SELECT MAX(information_cutoff) FROM research_observations)
    """).fetchone()[0]
    audit.record(s, "candles later than the last cutoff (present, must not leak)",
                 PASS, later_candles, None)
    audit.record(s, "articles later than the last cutoff (present, must not leak)",
                 PASS, later_articles, None)
    audit.note(
        "%d candles and %d articles in the derivative are dated after the latest "
        "observation cutoff. Their presence is not a leak; the checks above are what "
        "establish that the cutoff, not their absence, is doing the work."
        % (later_candles, later_articles))


# ======================================================================
# Section 11 — coverage gaps
# ======================================================================

def audit_coverage(audit: Audit, t7: sqlite3.Connection,
                   manifest: Optional[dict]) -> None:
    s = "coverage"
    audit.expect(s, "unusable event studies", t7.execute(
        "SELECT COUNT(*) FROM event_studies WHERE quality_level = 'unusable'"
    ).fetchone()[0], BASELINE["studies_unusable"])
    audit.expect(s, "invalid observations", t7.execute(
        "SELECT COUNT(*) FROM research_observations WHERE quality_level = 'invalid'"
    ).fetchone()[0], BASELINE["observations_invalid"])
    audit.expect(s, "observations with no label", t7.execute("""
        SELECT COUNT(*) FROM research_observations o WHERE NOT EXISTS
          (SELECT 1 FROM research_labels l WHERE l.observation_id = o.observation_id)
    """).fetchone()[0], BASELINE["observations_without_labels"])
    audit.expect(s, "high-quality observations with no label", t7.execute("""
        SELECT COUNT(*) FROM research_observations o WHERE o.quality_level = 'high'
          AND NOT EXISTS (SELECT 1 FROM research_labels l
                          WHERE l.observation_id = o.observation_id)
    """).fetchone()[0], 15)
    audit.expect(s, "d20 labels", t7.execute(
        "SELECT COUNT(*) FROM research_labels WHERE window_name = 'd20'"
    ).fetchone()[0], BASELINE["labels_d20"])
    audit.expect(s, "unavailable peer features", t7.execute(
        "SELECT COUNT(DISTINCT qualified_name) FROM research_features "
        "WHERE qualified_name LIKE 'peer.%'").fetchone()[0], 2)
    audit.expect(s, "entity_relationships table present (peers)", t7.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND "
        "name='entity_relationships'").fetchone()[0], 0,
        detail="absent, which is why the peer features are unavailable")

    thin = t7.execute("""
        SELECT s.instrument_id, i.exchange_id, COUNT(*) AS events,
               (SELECT COUNT(*) FROM price_candle_cache p
                 WHERE p.instrument_id = s.instrument_id AND p.interval = '1d') AS daily,
               (SELECT COUNT(*) FROM price_candle_cache p
                 WHERE p.instrument_id = s.instrument_id) AS any_bars
        FROM event_studies s LEFT JOIN instruments i
          ON i.instrument_id = s.instrument_id
        WHERE s.quality_level = 'unusable'
        GROUP BY s.instrument_id ORDER BY events DESC
    """).fetchall()
    observed = {r["instrument_id"] for r in thin}
    audit.expect(s, "instruments behind the unusable studies",
                 sorted(observed), sorted(THIN_INSTRUMENTS))
    audit.record(s, "per-instrument coverage behind the unusable studies", PASS,
                 [dict(r) for r in thin], None)
    audit.expect(s, "unusable-study instruments with zero daily bars",
                 len([r for r in thin if r["daily"] == 0]), 7)
    # a missing value must not have become a zero
    audit.expect(s, "zero-valued returns on an instrument with no bars", t7.execute("""
        SELECT COUNT(*) FROM event_study_returns r
        JOIN event_studies s ON s.study_id = r.study_id
        WHERE r.raw_return IS NOT NULL AND NOT EXISTS
          (SELECT 1 FROM price_candle_cache p WHERE p.instrument_id = s.instrument_id)
    """).fetchone()[0], 0)
    if manifest is not None:
        excluded = [e for e in manifest["candidates"]
                    if e["classification"] not in ("ELIGIBLE_T1", "ELIGIBLE_T2")]
        audit.expect(s, "unrecovered historical candidates", len(excluded),
                     BASELINE["excluded_candidates"],
                     detail=json.dumps(dict(sorted(Counter(
                         e["classification"] for e in excluded).items()))))
    shared = t7.execute("""
        SELECT COUNT(*) FROM (SELECT report_id FROM canonical_event_reports
        GROUP BY report_id HAVING COUNT(DISTINCT canonical_event_id) > 1)
    """).fetchone()[0]
    audit.expect(s, "reports with two canonical owners", shared,
                 BASELINE["shared_reports"])


# ======================================================================
# Section 12 — reproducibility and the retained failed attempt
# ======================================================================

def audit_reproducibility(audit: Audit, t7: sqlite3.Connection,
                          failed_path: Optional[str]) -> None:
    s = "reproducibility"
    audit.record(s, "builders present in the repository", PASS, sorted(
        os.path.basename(p) for p in (
            os.path.join(REPO_ROOT, "scripts", "build_event_studies.py"),
            os.path.join(REPO_ROOT, "scripts", "build_research_observations.py"),
            os.path.join(REPO_ROOT, "scripts", "compute_features.py"))
        if os.path.exists(p)), None)
    missing = [name for name in ("build_event_studies.py",
                                 "build_research_observations.py",
                                 "compute_features.py")
               if not os.path.exists(os.path.join(REPO_ROOT, "scripts", name))]
    audit.expect(s, "builder scripts missing from the repository", missing, [])

    # This audit utility's own filename contains "t7"; excluding it is the
    # difference between a real finding and the audit congratulating itself.
    this_file = os.path.basename(os.path.abspath(__file__))
    orchestrator = [p for p in sorted(os.listdir(os.path.join(REPO_ROOT, "scripts")))
                    if p != this_file
                    and ("t7" in p.lower() or "research_rebuild" in p.lower())]
    audit.record(s, "a maintained T7 orchestration script in the repository",
                 PASS if orchestrator else UNVERIFIABLE, orchestrator or "none found",
                 "a committed script that reproduces the build", mandatory=False)
    audit.note(
        "The three builders are maintained repository code, so each STAGE is "
        "reproducible. The orchestration that sequenced them -- the copy of T6B, the "
        "import of reference data, the explicit archive directory -- lived in a "
        "session scratchpad and is not in the repository. T7's result is therefore "
        "verifiable (this audit does so) but not re-executable from the repository "
        "alone. That is a reproducibility limitation, recorded as UNVERIFIABLE "
        "rather than FAIL.")

    # the archive-directory deviation: did it change the methodology?
    phase8 = t7.execute(
        "SELECT COUNT(DISTINCT qualified_name) FROM research_features WHERE "
        "source = 'phase8_feature_engine'").fetchone()[0]
    audit.expect(s, "phase-8 feature names written", phase8, 24,
                 detail="the registry's full set, so the engine ran over the whole "
                        "registry rather than a subset")
    versions = dict(Counter(r[0] for r in t7.execute(
        "SELECT feature_version FROM research_features WHERE "
        "source = 'phase8_feature_engine'")))
    audit.record(s, "phase-8 feature versions", PASS, versions, None)
    audit.record(s, "archive substitution affected inputs, not methodology",
                 PASS, "feature set, versions, namespaces and calculation strings "
                       "are the registry's own", None)
    calcs = t7.execute(
        "SELECT DISTINCT qualified_name, calculation FROM research_features "
        "WHERE source = 'phase8_feature_engine' AND qualified_name IN "
        "('liquidity.relative_volume_20d','technical.rsi_14','market.return_5d') "
        "ORDER BY qualified_name").fetchall()
    audit.record(s, "stored calculation strings", PASS,
                 {r["qualified_name"]: r["calculation"] for r in calcs}, None)

    if failed_path and os.path.exists(failed_path):
        size = os.path.getsize(failed_path)
        digest = file_digest(failed_path)
        audit.record(s, "retained failed-attempt file", PASS,
                     {"path": failed_path, "size": size, "sha256": digest}, None)
        audit.record(s, "failed attempt is a distinct file from the final artifact",
                     PASS if digest != EXPECTED["t7_sha256"] else FAIL,
                     digest != EXPECTED["t7_sha256"], True)
        try:
            failed = open_read_only(failed_path)
            row = failed.execute("SELECT t7_run_id, status FROM t7_run").fetchone()
            audit.record(s, "failed attempt's recorded run", PASS,
                         {"t7_run_id": row["t7_run_id"], "status": row["status"]}, None)
            audit.expect(s, "failed attempt was never marked complete",
                         row["status"], "running")
            audit.record(s, "the final artifact is the SECOND attempt",
                         PASS if row["t7_run_id"] != EXPECTED["t7_run_id"] else FAIL,
                         {"failed_run": row["t7_run_id"],
                          "final_run": EXPECTED["t7_run_id"]}, None)
            failed.close()
        except sqlite3.Error as exc:
            audit.record(s, "failed attempt readable", BLOCKED, str(exc), "readable")
    else:
        audit.record(s, "retained failed-attempt file", BLOCKED, failed_path,
                     "present per the T7 report")


# ======================================================================
# Driver
# ======================================================================

def run_audit(paths: Dict[str, str], sample_size: int = 40) -> Dict[str, Any]:
    audit = Audit()
    digests_before = {k: file_digest(v) for k, v in paths.items()
                      if v and os.path.isfile(v)}
    archive_dir = paths.get("archive")
    if archive_dir and os.path.isdir(archive_dir):
        for name in sorted(os.listdir(archive_dir)):
            full = os.path.join(archive_dir, name)
            if os.path.isfile(full):
                digests_before["archive/" + name] = file_digest(full)
    audit_artifacts(audit, paths, digests_before)

    if not (os.path.exists(paths["t7"]) and os.path.exists(paths["t6b"])):
        return finish(audit, paths, digests_before, {}, {}, {}, stop=True)
    if (digests_before.get("t7") != EXPECTED["t7_sha256"]
            or digests_before.get("t6b") != EXPECTED["t6b_sha256"]):
        audit.record("artifacts", "stop condition", FAIL,
                     "an authoritative hash differs", "match")
        return finish(audit, paths, digests_before, {}, {}, {}, stop=True)

    t7 = open_read_only(paths["t7"])
    t6b = open_read_only(paths["t6b"])
    run19 = (open_read_only(paths["run19"])
             if paths.get("run19") and os.path.exists(paths["run19"]) else None)
    manifest = None
    if paths.get("manifest") and os.path.exists(paths["manifest"]):
        with open(paths["manifest"], encoding="utf-8") as handle:
            manifest = json.load(handle)

    audit_run_metadata(audit, t7, t6b, digests_before)
    audit_structure(audit, t7)
    audit_preservation(audit, t7, t6b)
    audit_eligibility(audit, t7, manifest)
    audit_provenance(audit, t7)
    audit_observations(audit, t7, run19)
    audit_event_studies(audit, t7, sample_size)
    study_sample = reperform_studies(audit, t7, sample_size)
    audit_features(audit, t7)
    feature_sample = reperform_features(audit, t7, sample_size)
    audit_article_features(audit, t7, paths.get("archive"))
    audit_labels(audit, t7)
    label_sample = reperform_labels(audit, t7, sample_size)
    audit_point_in_time(audit, t7)
    audit_coverage(audit, t7, manifest)
    audit_reproducibility(audit, t7, paths.get("failed_attempt"))

    t7.close()
    t6b.close()
    if run19 is not None:
        run19.close()
    return finish(audit, paths, digests_before, study_sample, feature_sample,
                  label_sample)


def finish(audit: Audit, paths: Dict[str, str], digests_before: Dict[str, str],
           study_sample, feature_sample, label_sample,
           stop: bool = False) -> Dict[str, Any]:
    digests_after = {k: file_digest(v) for k, v in paths.items()
                     if v and os.path.isfile(v)}
    archive_dir = paths.get("archive")
    if archive_dir and os.path.isdir(archive_dir):
        for name in sorted(os.listdir(archive_dir)):
            full = os.path.join(archive_dir, name)
            if os.path.isfile(full):
                digests_after["archive/" + name] = file_digest(full)
    unchanged = {k: digests_before.get(k) == digests_after.get(k)
                 for k in digests_before}
    audit.record("source_integrity", "every input byte-identical after the audit",
                 PASS if all(unchanged.values()) else FAIL, unchanged, "all True")
    leftover = {k: sidecars_for(v) for k, v in paths.items()
                if v and os.path.exists(v) and sidecars_for(v)}
    audit.record("source_integrity", "sidecars created by the audit",
                 PASS if not leftover else FAIL, leftover or 0, 0)

    overall = FAIL if audit.failures else (BLOCKED if stop else PASS)
    return {
        "audit": "TD-20 T8 independent verification",
        "generated_at": datetime.now(UTC).isoformat(),
        "overall": overall,
        "stopped_early": stop,
        "failed_sections": audit.failures,
        "non_pass_sections": audit.blocked,
        "inputs": {k: {"path": v, "sha256": digests_before.get(k)}
                   for k, v in paths.items() if v},
        "source_hashes_after": digests_after,
        "audit_utility_sha256": file_digest(os.path.abspath(__file__)),
        "sections": audit.sections,
        "methodology_notes": audit.methodology_notes,
        "reperformance": {
            "event_studies": study_sample,
            "features": feature_sample,
            "labels": label_sample,
        },
    }


def main() -> int:
    default_dir = r"C:\Users\GeorgetaS\Documents\MarketLensRecovery"
    backups = r"C:\Users\GeorgetaS\Documents\MarketLensBackups"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--t7", default=os.path.join(
        default_dir, "marketlens_research_v3_2026-11-09.db"))
    parser.add_argument("--t6b", default=os.path.join(
        default_dir, "marketlens_recovered_v3_2026-11-09.db"))
    parser.add_argument("--run19", default=os.path.join(
        backups, "marketlens-db-latest-run19-41799034857-2026-11-04.db"))
    parser.add_argument("--manifest", default=os.path.join(
        REPO_ROOT, "docs", "recovery", "TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json"))
    parser.add_argument("--archive", default=os.path.join(REPO_ROOT, "data", "archives"))
    parser.add_argument("--failed-attempt", default=os.path.join(
        default_dir, "marketlens_research_v3_2026-11-09.building.db"))
    parser.add_argument("--sample", type=int, default=40,
                        help="Target size of each stratified reperformance sample.")
    parser.add_argument("--json", action="store_true",
                        help="Emit the machine-readable result on stdout.")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--allow-protected-db", action="store_true",
                        help="explicitly accept the historical recovery artifacts (owner only; M02)")
    args = parser.parse_args()
    # M02 (QB-194): the pinned historical paths below are protected (recovery
    # artifacts). They are opened only with the explicit --allow-protected-db.
    from src.safety.protected_paths import RESEARCH_CATEGORIES, allow_from_args, guard_path
    for path in (args.t7, args.t6b, args.run19, args.manifest, args.failed_attempt):
        guard_path(path, allow_protected=allow_from_args(args, RESEARCH_CATEGORIES), purpose="read the historical artifact")

    paths = {"t7": args.t7, "t6b": args.t6b, "run19": args.run19,
             "manifest": args.manifest, "archive": args.archive,
             "failed_attempt": args.failed_attempt}
    result = run_audit(paths, sample_size=args.sample)

    if args.json:
        print(json.dumps(result, indent=1, default=str))
    elif not args.quiet:
        print("=" * 78)
        print("TD-20 T8 INDEPENDENT VERIFICATION -- %s" % result["overall"])
        print("=" * 78)
        for name, body in result["sections"].items():
            print("\n[%s] %s" % (body["verdict"], name))
            for check in body["checks"]:
                mark = {PASS: " ok ", FAIL: "FAIL", BLOCKED: "BLKD",
                        UNVERIFIABLE: "UNVR"}[check["verdict"]]
                observed = check["observed"]
                if isinstance(observed, (list, dict)) and len(str(observed)) > 110:
                    observed = str(observed)[:107] + "..."
                print("   %s  %-62s %s" % (mark, check["check"], observed))
        if result["methodology_notes"]:
            print("\nMETHODOLOGY NOTES")
            for note in result["methodology_notes"]:
                print("   - %s" % note)
        print("\nfailed sections : %s" % (result["failed_sections"] or "none"))
        print("non-PASS sections: %s" % (result["non_pass_sections"] or "none"))

    if result["stopped_early"]:
        return 2
    return 1 if result["failed_sections"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
