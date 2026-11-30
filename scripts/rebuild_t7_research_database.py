#!/usr/bin/env python
"""
scripts/rebuild_t7_research_database.py
--------------------------------------------------
TD-20 T9: the preserved, maintained orchestration for the T7 research
rebuild (docs/TD20_T7_RESEARCH_REBUILD_2026_11_09.md).

    python scripts/rebuild_t7_research_database.py                  # plan only
    python scripts/rebuild_t7_research_database.py --fingerprint    # + logical hash
    python scripts/rebuild_t7_research_database.py --json
    python scripts/rebuild_t7_research_database.py --execute --out <new path>

WHY THIS FILE EXISTS
--------------------
T8 verified the T7 artifact and found one substantive reproducibility
limitation: the three calculation builders are maintained repository
code, but the ORCHESTRATION that sequenced them -- copying T6B,
importing reference data from the read-only run #19 snapshot, supplying
the article archive explicitly, and finalizing atomically -- lived only
in a session scratchpad. Each stage was reproducible; the sequence was
not. This module closes that gap.

It is a sequencer, not a second implementation. Event studies,
observations, features and labels are produced by the existing
repository code and nothing here recomputes them. Changing research
methodology is explicitly NOT this module's job.

PLANNING MODE IS THE DEFAULT, AND THAT IS A SAFETY PROPERTY
-----------------------------------------------------------
Run without `--execute` this module opens nothing writable, creates no
file and calls no builder. It verifies every precondition and prints
the plan. A real rebuild requires `--execute` AND a unique `--out`
path, and every precondition must pass first -- the writable handle is
opened only after the last check succeeds.

T9 itself never invoked `--execute`. The execution path is covered by
tests with mocked builders (tests/research/test_t7_rebuild_orchestration.py),
which is a weaker claim than an end-to-end rerun and is reported as
such.

LOGICAL VS BYTE REPRODUCIBILITY
-------------------------------
A rerun cannot be byte-identical: run ids, `started_at`,
`observation_created_at` and `event_studies.computed_at` are minted at
build time and legitimately differ. So equivalence is defined on a
LOGICAL FINGERPRINT over the stable research outputs, with the volatile
columns listed explicitly in `VOLATILE_COLUMNS` and excluded by name --
never by whatever happens to make two runs agree.

A rebuild is logically equivalent only when the logical fingerprint
matches the authorized reference. That is a different and weaker claim
than the file hash matching, and the two are reported separately.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

UTC = timezone.utc
PASS, FAIL, BLOCKED = "PASS", "FAIL", "BLOCKED"

RECOVERY_DIR = r"C:\Users\GeorgetaS\Documents\MarketLensRecovery"
BACKUP_DIR = r"C:\Users\GeorgetaS\Documents\MarketLensBackups"

#: The authorized reference configuration: what T7 was built from, and
#: what a future rebuild must start from to be comparable at all.
REFERENCE = {
    "t6b": {
        "path": os.path.join(RECOVERY_DIR, "marketlens_recovered_v3_2026-11-09.db"),
        "sha256": "4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6",
        "size": 7_503_872,
        "recovery_run_id": "rec-6960bf0c10144da3",
        "recovery_run_status": "complete",
    },
    "run19": {
        "path": os.path.join(
            BACKUP_DIR, "marketlens-db-latest-run19-41799034857-2026-11-04.db"),
        "sha256": "f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d",
        "size": 311_365_632,
    },
    "manifest": {
        "path": os.path.join(REPO_ROOT, "docs", "recovery",
                             "TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json"),
        "sha256": "819a78c0b7fd8a85b7a2f7872f4461a4e0904b44dcff7ae737864547dce99426",
    },
    #: The T7 artifact itself: the reference a rebuild is compared to,
    #: and a path that must never be overwritten.
    "t7_reference": {
        "path": os.path.join(RECOVERY_DIR, "marketlens_research_v3_2026-11-09.db"),
        "sha256": "00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45",
        "size": 92_160_000,
        "t7_run_id": "t7-5df4f67b606ed8bd",
    },
    #: Retained evidence of T7's first, unfinalized attempt. Never
    #: reused, finalized, renamed or deleted.
    "attempt1_evidence": {
        "path": os.path.join(RECOVERY_DIR,
                             "marketlens_research_v3_2026-11-09.building.db"),
        "sha256": "d237b2fab708b074b4e38c071b2a83b540873f1f9de5bffaad3669ba6b4f3203",
    },
    "archive_dir": os.path.join(REPO_ROOT, "data", "archives"),
    "archive_file_count": 35,
}

#: Reference and market data imported from the run #19 snapshot, in this
#: order. `exchanges` is NOT optional: `instruments` declares a FOREIGN
#: KEY to it, so omitting it would leave PRAGMA foreign_key_check
#: reporting a clean result about a reference that does not exist.
#: Row counts are the T7 reference; they are CHECKED against the source,
#: never assumed.
IMPORT_TABLES: Tuple[Tuple[str, int], ...] = (
    ("sectors", 16),
    ("exchanges", 3),
    ("companies", 389),
    ("securities", 389),
    ("instruments", 389),
    ("price_candle_cache", 162_341),
    ("articles", 12_534),
    ("article_entities", 48_921),
)

#: Candle split inside `price_candle_cache`, checked not assumed.
EXPECTED_CANDLES = {"1d": 72_896, "1m": 89_445}

#: T6B tables that must survive a rebuild untouched.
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

#: The output counts a rebuild must reconcile to.
EXPECTED_OUTPUT = {
    "canonical_events": 1129, "canonical_event_reports": 1670,
    "canonical_event_identity": 1129, "events": 1511,
    "event_studies": 1129, "studies_usable": 1095, "studies_unusable": 34,
    "event_study_returns": 12622, "event_study_volume": 1080,
    "event_study_volatility": 1095,
    "research_observations": 1129, "observations_invalid": 34,
    "research_features": 37125, "features_phase6": 10029,
    "features_phase8": 27096, "research_labels": 20714,
    "shared_reports": 159, "outward_pointers": 48, "recovery_quarantine": 0,
}

#: Columns minted at build time. A rerun legitimately differs here, so
#: the logical fingerprint excludes them BY NAME. Nothing is excluded
#: because it happened to differ.
VOLATILE_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "event_studies": ("computed_at",),
    "research_observations": ("observation_created_at",),
    "t7_run": ("t7_run_id", "started_at", "completed_at", "status", "counts_json"),
    "t7_derivation_provenance": ("t7_run_id",),
    "recovery_provenance": ("recovery_run_id", "recovered_at"),
}

#: Tables the logical fingerprint covers, in a fixed order.
FINGERPRINT_TABLES = (
    "canonical_events", "canonical_event_reports", "canonical_event_identity",
    "events", "event_studies", "event_study_returns", "event_study_volume",
    "event_study_volatility", "research_observations", "research_features",
    "research_labels", "t7_input_provenance", "t7_derivation_provenance",
)

#: Minimum free space for a rebuild: the measured T7 size plus the
#: temporary copy plus headroom.
BUILD_RESERVE_BYTES = 300 * 1024 * 1024

BENCHMARK_ID = "benchmark-spy"
FEATURE_SOURCE_PHASE8 = "phase8_feature_engine"


# ======================================================================
# Helpers -- read-only by construction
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
    """The only way this module opens an EXISTING database."""
    conn = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def sidecars_for(path: str) -> List[str]:
    return [path + s for s in ("-wal", "-shm") if os.path.exists(path + s)]


def archive_files(directory: str) -> List[str]:
    if not os.path.isdir(directory):
        return []
    return sorted(f for f in os.listdir(directory) if f.endswith(".jsonl.gz"))


def manifest_archive_digests(manifest_path: str) -> Dict[str, str]:
    """The per-file archive digests T6A recorded, which T7 built against."""
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    return manifest["authoritative_sources"]["article_archive"]["sha256_by_file"]


def table_content_hash(conn: sqlite3.Connection, table: str,
                       exclude: Sequence[str] = ()) -> Tuple[Optional[int],
                                                             Optional[str]]:
    """
    Deterministic content hash: the included column names, then every
    row's repr, SORTED, so physical row order cannot change the result.
    """
    present = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?",
        (table,)).fetchone()[0]
    if not present:
        return None, None
    columns = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)]
    kept = [c for c in columns if c not in set(exclude)]
    if not kept:
        return 0, hashlib.sha256(b"").hexdigest()
    rows = conn.execute("SELECT %s FROM %s" % (
        ", ".join('"%s"' % c for c in kept), table)).fetchall()
    digest = hashlib.sha256()
    digest.update(("|".join(kept) + "\n").encode())
    for line in sorted(repr(tuple(r)) for r in rows):
        digest.update(line.encode())
        digest.update(b"\n")
    return len(rows), digest.hexdigest()


def logical_fingerprint(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    A deterministic fingerprint of the STABLE research output.

    Order-independent (rows are sorted before hashing) and
    volatile-column-free (excluded by name from VOLATILE_COLUMNS, listed
    in the result so the exclusion is auditable rather than implicit).
    """
    per_table: Dict[str, Dict[str, Any]] = {}
    roll = hashlib.sha256()
    for table in FINGERPRINT_TABLES:
        excluded = VOLATILE_COLUMNS.get(table, ())
        rows, digest = table_content_hash(conn, table, exclude=excluded)
        per_table[table] = {"rows": rows, "hash": digest,
                            "excluded_columns": list(excluded)}
        roll.update(("%s|%s|%s\n" % (table, rows, digest)).encode())
    return {
        "logical_fingerprint": roll.hexdigest(),
        "tables": per_table,
        "volatile_columns_excluded": {k: list(v) for k, v in VOLATILE_COLUMNS.items()},
        "note": ("Covers canonical identity, membership, event reports, event "
                 "studies and their child rows, observations, features, labels and "
                 "both provenance tables. Excludes only the build-time columns named "
                 "in volatile_columns_excluded."),
    }


def run_specific_metadata(conn: sqlite3.Connection) -> Dict[str, Any]:
    """The values a rerun is EXPECTED to change, reported separately."""
    out: Dict[str, Any] = {}
    row = conn.execute("SELECT * FROM t7_run").fetchone()
    if row is not None:
        out["t7_run"] = {k: row[k] for k in row.keys()}
    for table, columns in (("event_studies", ("computed_at",)),
                           ("research_observations", ("observation_created_at",))):
        for column in columns:
            lo, hi, distinct = conn.execute(
                "SELECT MIN(%s), MAX(%s), COUNT(DISTINCT %s) FROM %s"
                % (column, column, column, table)).fetchone()
            out["%s.%s" % (table, column)] = {"min": lo, "max": hi,
                                              "distinct": distinct}
    return out


# ======================================================================
# Preflight
# ======================================================================

class Plan:
    """Preflight result. `ok` gates every write this module can perform."""

    def __init__(self):
        self.checks: List[Dict[str, Any]] = []

    def add(self, label: str, verdict: str, observed=None, expected=None,
            detail: Optional[str] = None) -> str:
        self.checks.append({"check": label, "verdict": verdict,
                            "observed": observed, "expected": expected,
                            "detail": detail})
        return verdict

    def expect(self, label: str, observed, expected, detail=None) -> str:
        return self.add(label, PASS if observed == expected else FAIL,
                        observed, expected, detail)

    @property
    def failures(self) -> List[Dict[str, Any]]:
        return [c for c in self.checks if c["verdict"] == FAIL]

    @property
    def blocked(self) -> List[Dict[str, Any]]:
        return [c for c in self.checks if c["verdict"] == BLOCKED]

    @property
    def ok(self) -> bool:
        return not self.failures and not self.blocked


def protected_directories() -> List[str]:
    return [os.path.join(REPO_ROOT, "data"),
            REFERENCE["archive_dir"],
            BACKUP_DIR]


def preflight(out_path: Optional[str], *, reference=None,
              import_tables=None, reserve=None) -> Plan:
    """
    Every precondition a real rebuild must satisfy. Opens nothing
    writable and creates nothing.

    The reference constants are resolved HERE rather than captured as
    default arguments: a default is bound once at import, which would
    make the configuration unpatchable and therefore untestable.
    """
    reference = REFERENCE if reference is None else reference
    import_tables = IMPORT_TABLES if import_tables is None else import_tables
    reserve = BUILD_RESERVE_BYTES if reserve is None else reserve
    plan = Plan()

    # --- 1-3. source artifacts, by hash and size -----------------------
    for key in ("t6b", "run19", "manifest", "t7_reference", "attempt1_evidence"):
        spec = reference[key]
        path = spec["path"]
        if not os.path.isfile(path):
            plan.add("%s present" % key, BLOCKED, path, "an existing file")
            continue
        plan.expect("%s sha256" % key, file_digest(path), spec["sha256"])
        if "size" in spec:
            plan.expect("%s size" % key, os.path.getsize(path), spec["size"])
        plan.expect("%s has no -wal/-shm sidecar" % key, len(sidecars_for(path)), 0)

    # --- 4. the 35 archive files, against the manifest's own digests ----
    archive_dir = reference["archive_dir"]
    files = archive_files(archive_dir)
    plan.expect("archive file count", len(files), reference["archive_file_count"])
    manifest_path = reference["manifest"]["path"]
    if os.path.isfile(manifest_path) and files:
        recorded = manifest_archive_digests(manifest_path)
        plan.expect("archive files recorded in the manifest", len(recorded),
                    reference["archive_file_count"])
        changed = [name for name, digest in sorted(recorded.items())
                   if not os.path.isfile(os.path.join(archive_dir, name))
                   or file_digest(os.path.join(archive_dir, name)) != digest]
        plan.expect("archive files whose digest differs from the manifest",
                    changed, [])
        plan.expect("archive files present but not in the manifest",
                    sorted(set(files) - set(recorded)), [])
    else:
        plan.add("archive digests verified", BLOCKED, archive_dir,
                 "manifest and archive both present")

    # --- 5. baseline counts and recovery run status, read-only ---------
    t6b_path = reference["t6b"]["path"]
    if os.path.isfile(t6b_path):
        conn = open_read_only(t6b_path)
        try:
            for table in ("canonical_events", "canonical_event_reports",
                          "canonical_event_identity", "events",
                          "recovery_quarantine"):
                plan.expect("T6B %s" % table,
                            conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0],
                            EXPECTED_OUTPUT[table])
            run = conn.execute(
                "SELECT recovery_run_id, status FROM recovery_runs").fetchall()
            plan.expect("T6B recovery_runs rows", len(run), 1)
            if run:
                plan.expect("T6B recovery run id", run[0]["recovery_run_id"],
                            reference["t6b"]["recovery_run_id"])
                plan.expect("T6B recovery run status", run[0]["status"],
                            reference["t6b"]["recovery_run_status"])
            plan.expect("T6B identity rows not using report_set", conn.execute(
                "SELECT COUNT(*) FROM canonical_event_identity "
                "WHERE identity_basis <> 'report_set'").fetchone()[0], 0)
            owners: Dict[str, set] = defaultdict(set)
            for canonical, report in conn.execute(
                    "SELECT canonical_event_id, report_id FROM canonical_event_reports"):
                owners[report].add(canonical)
            plan.expect("T6B reports with two canonical owners",
                        len([r for r, v in owners.items() if len(v) > 1]),
                        EXPECTED_OUTPUT["shared_reports"])
        finally:
            conn.close()
    else:
        plan.add("T6B baseline counts", BLOCKED, None, "T6B present")

    # --- source tables exist in run #19 with the recorded row counts ----
    run19_path = reference["run19"]["path"]
    if os.path.isfile(run19_path):
        conn = open_read_only(run19_path)
        try:
            for table, expected_rows in import_tables:
                present = conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?",
                    (table,)).fetchone()[0]
                if not present:
                    plan.add("run19 has table %s" % table, FAIL, "absent", "present")
                    continue
                plan.expect("run19 %s rows" % table,
                            conn.execute("SELECT COUNT(*) FROM %s" % table
                                         ).fetchone()[0], expected_rows)
            candles = dict(conn.execute(
                "SELECT interval, COUNT(*) FROM price_candle_cache GROUP BY interval"))
            plan.expect("run19 candle split", candles, EXPECTED_CANDLES)
        finally:
            conn.close()
    else:
        plan.add("run19 source tables", BLOCKED, None, "run #19 present")

    # --- 6-7. destination and disk ------------------------------------
    if out_path is None:
        plan.add("output path supplied", BLOCKED, None,
                 "--out is required for --execute")
    else:
        temp_path = temp_path_for(out_path)
        out_dir = os.path.dirname(os.path.abspath(out_path))
        plan.expect("final output does not already exist",
                    os.path.exists(out_path), False, detail=out_path)
        plan.expect("temporary output does not already exist",
                    os.path.exists(temp_path), False, detail=temp_path)
        reserved = {os.path.normcase(os.path.abspath(reference[k]["path"]))
                    for k in ("t6b", "run19", "manifest", "t7_reference",
                              "attempt1_evidence")}
        plan.expect("output path is not a source or reference artifact",
                    os.path.normcase(os.path.abspath(out_path)) in reserved, False)
        plan.expect("temporary path is not a source or reference artifact",
                    os.path.normcase(os.path.abspath(temp_path)) in reserved, False)
        protected = [d for d in protected_directories()
                     if os.path.normcase(os.path.abspath(out_dir))
                     == os.path.normcase(os.path.abspath(d))]
        plan.expect("output directory is not a protected directory", protected, [],
                    detail="protected: %s" % protected_directories())
        if os.path.isdir(out_dir):
            free = shutil.disk_usage(out_dir).free
            plan.add("free space exceeds the build reserve",
                     PASS if free > reserve else FAIL,
                     "%.2f GB" % (free / 1024 ** 3),
                     "> %.0f MB" % (reserve / 1024 ** 2))
        else:
            plan.add("output directory exists", BLOCKED, out_dir, "an existing dir")

    # --- the builders this module sequences ---------------------------
    for name in ("build_event_studies.py", "build_research_observations.py",
                 "compute_features.py"):
        plan.expect("builder present: %s" % name,
                    os.path.isfile(os.path.join(REPO_ROOT, "scripts", name)), True)
    plan.add("no network, broker or market-data access", PASS,
             "this module makes no network call of any kind",
             "prices read only from the imported price_candle_cache")
    return plan


def temp_path_for(out_path: str) -> str:
    """A unique temporary name beside the final one."""
    root, ext = os.path.splitext(out_path)
    return "%s.building%s" % (root, ext or ".db")


# ======================================================================
# Execution -- gated on --execute AND a clean preflight
# ======================================================================

def _run_builder(script: str, args: List[str]) -> Tuple[int, str, float]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=REPO_ROOT)
    started = time.time()
    proc = subprocess.run([sys.executable, os.path.join(REPO_ROOT, "scripts", script)]
                          + args, cwd=REPO_ROOT, env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), \
        time.time() - started


def import_reference_data(out_conn: sqlite3.Connection, run19_path: str,
                          import_tables=None) -> Dict[str, Dict[str, Any]]:
    """
    Copy the reference and market-data tables from the READ-ONLY run #19
    snapshot into the derivative, with their indexes.
    """
    import_tables = IMPORT_TABLES if import_tables is None else import_tables
    source = open_read_only(run19_path)
    provenance: Dict[str, Dict[str, Any]] = {}
    try:
        for table, _expected in import_tables:
            ddl = source.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                (table,)).fetchone()
            if ddl is None:
                raise RuntimeError("run #19 has no table %s" % table)
            out_conn.execute(ddl["sql"])
            columns = [r[1] for r in source.execute("PRAGMA table_info(%s)" % table)]
            rows = source.execute("SELECT %s FROM %s" % (
                ", ".join('"%s"' % c for c in columns), table)).fetchall()
            out_conn.executemany(
                "INSERT INTO %s (%s) VALUES (%s)" % (
                    table, ", ".join('"%s"' % c for c in columns),
                    ",".join("?" * len(columns))),
                [tuple(r) for r in rows])
            provenance[table] = {"rows": len(rows), "columns": columns}
        for index in source.execute("SELECT sql, tbl_name FROM sqlite_master "
                                    "WHERE type='index' AND sql IS NOT NULL"):
            if index["tbl_name"] in {t for t, _ in import_tables}:
                try:
                    out_conn.execute(index["sql"])
                except sqlite3.OperationalError:
                    pass
        out_conn.commit()
    finally:
        source.close()
    return provenance


def compute_phase8_features(db_path: str, archive_dir: str) -> Dict[str, Any]:
    """
    Phase-8 features, through `compute_features`' OWN functions.

    THE ARCHIVE SUBSTITUTION, AND WHY IT IS NOT OPTIONAL.
    `compute_features.main()` resolves its archive as
    `<dirname(--db)>/archives`. The recovery derivative deliberately
    lives outside the repository, so running the CLI would find NO
    archive -- and every source article behind the 1,511 recovered
    reports has been archived out of the live table, so the news and
    sentiment features would come back near-empty while reporting
    success. Reverting to the CLI here would silently change the result.

    So the archive directory is passed EXPLICITLY and everything else --
    every query, every calculation, the registry, the cutoff filtering
    inside FeatureContext, and the write -- is the module's own code.
    """
    from src.data_access.article_archive import ArticleArchive
    from src.data_access.research_schema import initialize_research_schema
    from src.features.engine import FeatureContext, FeatureEngine
    from src.features.library import build_default_registry
    import scripts.compute_features as cf

    conn = sqlite3.connect(db_path)
    try:
        initialize_research_schema(conn)
        rows = conn.execute("""
            SELECT ro.observation_id, ro.instrument_id, ro.information_cutoff,
                   ro.event_type, ce.quality_confidence, ce.independent_source_count
            FROM research_observations ro
            LEFT JOIN canonical_events ce
              ON ce.canonical_event_id = ro.event_id
            WHERE ro.information_cutoff IS NOT NULL
            ORDER BY ro.information_cutoff DESC
        """).fetchall()
        registry = build_default_registry()
        engine = FeatureEngine(registry)
        feature_ids = sorted(registry._definitions.keys())

        archive = ArticleArchive(archive_dir)
        archived = cf.load_archived_articles(conn, archive)
        if archive.stats.files_unreadable:
            raise RuntimeError("unreadable archive files: %s"
                               % archive.stats.files_unreadable)

        candles: Dict[str, Any] = {}
        events: Dict[str, Any] = {}
        articles: Dict[str, Any] = {}
        computed, nulls = Counter(), Counter()
        per_observation = []
        for observation_id, instrument_id, cutoff_text, event_type, conf, sources in rows:
            cutoff = datetime.fromisoformat(cutoff_text)
            if instrument_id not in candles:
                candles[instrument_id] = cf.load_candles(conn, instrument_id)
                events[instrument_id] = cf.load_entity_events(conn, instrument_id)
                articles[instrument_id] = cf.load_entity_articles(
                    conn, instrument_id, archived)
            context = FeatureContext(
                cutoff=cutoff, instrument_id=instrument_id,
                candles=candles[instrument_id], events=events[instrument_id],
                articles=articles[instrument_id], peer_candles={},
                metadata={"event_type": event_type, "event_confidence": conf,
                          "independent_source_count": sources})
            values = {}
            for feature_id in registry.resolution_order(feature_ids):
                value = engine.compute_one(feature_id, context)
                if value is None:
                    continue
                values[feature_id] = value
                context.resolved[feature_id] = value.value
                (nulls if value.value is None else computed)[feature_id] += 1
            per_observation.append((observation_id, values))

        written = 0
        for observation_id, values in per_observation:
            written += cf.persist(conn, observation_id, values)
        conn.commit()
    finally:
        conn.close()
    return {
        "observations": len(rows), "registry_features": len(feature_ids),
        "written": written, "with_value": sum(computed.values()),
        "null": sum(nulls.values()), "failures": engine.computation_failures,
        "archive_dir": archive_dir, "archive_files": len(archive.files()),
        "archived_linked": len(archived),
        "peer_features_skipped": list(cf.PEER_FEATURE_IDS),
    }


def reconcile(conn: sqlite3.Connection, t6b_before: Dict[str, Tuple]) -> Plan:
    """Independent post-build reconciliation. Gates finalization."""
    # Works with any connection: several callers hand over a plain
    # sqlite3.connect(), whose rows are tuples rather than Row objects.
    conn.row_factory = sqlite3.Row
    plan = Plan()
    for table, expected in (
            ("canonical_events", EXPECTED_OUTPUT["canonical_events"]),
            ("canonical_event_reports", EXPECTED_OUTPUT["canonical_event_reports"]),
            ("canonical_event_identity", EXPECTED_OUTPUT["canonical_event_identity"]),
            ("events", EXPECTED_OUTPUT["events"]),
            ("event_studies", EXPECTED_OUTPUT["event_studies"]),
            ("event_study_returns", EXPECTED_OUTPUT["event_study_returns"]),
            ("event_study_volume", EXPECTED_OUTPUT["event_study_volume"]),
            ("event_study_volatility", EXPECTED_OUTPUT["event_study_volatility"]),
            ("research_observations", EXPECTED_OUTPUT["research_observations"]),
            ("research_features", EXPECTED_OUTPUT["research_features"]),
            ("research_labels", EXPECTED_OUTPUT["research_labels"]),
            ("recovery_quarantine", EXPECTED_OUTPUT["recovery_quarantine"])):
        plan.expect(table, conn.execute("SELECT COUNT(*) FROM %s" % table
                                        ).fetchone()[0], expected)

    changed = [t for t in T6B_TABLES
               if table_content_hash(conn, t) != t6b_before.get(t)]
    plan.expect("T6B tables altered by the rebuild", changed, [])

    owners: Dict[str, set] = defaultdict(set)
    for canonical, report in conn.execute(
            "SELECT canonical_event_id, report_id FROM canonical_event_reports"):
        owners[report].add(canonical)
    plan.expect("reports with two canonical owners",
                len([r for r, v in owners.items() if len(v) > 1]),
                EXPECTED_OUTPUT["shared_reports"])
    plan.expect("out-of-set fusion_decisions pointers", conn.execute("""
        SELECT COUNT(*) FROM fusion_decisions d
        LEFT JOIN canonical_events c ON c.canonical_event_id = d.canonical_event_id
        WHERE d.canonical_event_id IS NOT NULL AND c.canonical_event_id IS NULL
    """).fetchone()[0], EXPECTED_OUTPUT["outward_pointers"])
    plan.expect("identity rows not using report_set", conn.execute(
        "SELECT COUNT(*) FROM canonical_event_identity "
        "WHERE identity_basis <> 'report_set'").fetchone()[0], 0)

    for label, sql in (
            ("observation ids that are not obs-sha1(event|instrument)", None),
            ("features dated after their cutoff", """
                SELECT COUNT(*) FROM research_features f
                JOIN research_observations o ON o.observation_id = f.observation_id
                WHERE f.as_of > o.information_cutoff AND f.is_contemporaneous = 0"""),
            ("labels measured at or before their cutoff", """
                SELECT COUNT(*) FROM research_labels l
                JOIN research_observations o ON o.observation_id = l.observation_id
                WHERE l.measured_at <= o.information_cutoff"""),
            ("features with a dangling observation reference", """
                SELECT COUNT(*) FROM research_features f
                LEFT JOIN research_observations o
                  ON o.observation_id = f.observation_id
                WHERE o.observation_id IS NULL"""),
            ("labels with a dangling observation reference", """
                SELECT COUNT(*) FROM research_labels l
                LEFT JOIN research_observations o
                  ON o.observation_id = l.observation_id
                WHERE o.observation_id IS NULL"""),
            ("studies on an unapproved canonical event", """
                SELECT COUNT(*) FROM event_studies s
                LEFT JOIN canonical_events c ON c.canonical_event_id = s.event_id
                WHERE c.canonical_event_id IS NULL"""),
            ("returns with no parent study", """
                SELECT COUNT(*) FROM event_study_returns r
                LEFT JOIN event_studies s ON s.study_id = r.study_id
                WHERE s.study_id IS NULL""")):
        if sql is None:
            bad = [r["observation_id"] for r in conn.execute(
                "SELECT observation_id, event_id, instrument_id "
                "FROM research_observations")
                if "obs-" + hashlib.sha1(
                    ("%s|%s" % (r["event_id"], r["instrument_id"])).encode()
                ).hexdigest()[:16] != r["observation_id"]]
            plan.expect(label, len(bad), 0)
        else:
            plan.expect(label, conn.execute(sql).fetchone()[0], 0)

    plan.expect("PRAGMA integrity_check",
                conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
    plan.expect("PRAGMA foreign_key_check rows",
                len(conn.execute("PRAGMA foreign_key_check").fetchall()), 0)
    return plan


def execute_rebuild(out_path: str, *, reference=None,
                    archive_dir: Optional[str] = None,
                    builder=None, feature_runner=None) -> Dict[str, Any]:
    """
    The real rebuild. Callers must have a clean `preflight()` first; this
    re-runs it and refuses otherwise, so the gate cannot be bypassed by
    calling this directly.

    `builder` and `feature_runner` are injectable so the sequence can be
    tested without running a real build.
    """
    reference = REFERENCE if reference is None else reference
    builder = _run_builder if builder is None else builder
    feature_runner = (compute_phase8_features if feature_runner is None
                      else feature_runner)
    plan = preflight(out_path, reference=reference)
    if not plan.ok:
        raise RuntimeError("preflight failed; refusing to open a writable output: %s"
                           % [c["check"] for c in plan.failures + plan.blocked])

    archive_dir = archive_dir or reference["archive_dir"]
    temp_path = temp_path_for(out_path)
    started = datetime.now(UTC)
    result: Dict[str, Any] = {"out_path": out_path, "temp_path": temp_path,
                             "started_at": started.isoformat(), "stages": []}

    # 8. the derivative starts as a byte copy of the approved T6B source
    shutil.copy2(reference["t6b"]["path"], temp_path)
    if file_digest(temp_path) != reference["t6b"]["sha256"]:
        raise RuntimeError("the temporary copy does not match T6B")
    if file_digest(reference["t6b"]["path"]) != reference["t6b"]["sha256"]:
        raise RuntimeError("T6B changed while being copied")
    result["stages"].append({"stage": "copy_t6b", "verdict": PASS})

    baseline_conn = open_read_only(temp_path)
    t6b_before = {t: table_content_hash(baseline_conn, t) for t in T6B_TABLES}
    baseline_conn.close()

    # 9. reference and market data from the read-only run #19 snapshot
    out_conn = sqlite3.connect(temp_path)
    try:
        imported = import_reference_data(out_conn, reference["run19"]["path"])
    finally:
        out_conn.close()
    result["stages"].append({"stage": "import_reference_data", "verdict": PASS,
                             "tables": imported})

    # 10-11. the existing builders, in the order T7 used
    for script, label in (("build_event_studies.py", "event_studies"),
                          ("build_research_observations.py", "research_observations")):
        code, output, seconds = builder(script, ["--db", temp_path, "--apply"])
        result["stages"].append({"stage": label, "script": script,
                                 "exit_code": code, "seconds": round(seconds, 1),
                                 "verdict": PASS if code == 0 else FAIL,
                                 "tail": output.strip().splitlines()[-8:]})
        if code != 0:
            result["verdict"] = FAIL
            result["note"] = ("%s failed; the temporary file is kept as evidence and "
                              "the final name was never created" % script)
            return result

    # 12. phase-8 features, with the archive supplied explicitly
    feature_result = feature_runner(temp_path, archive_dir)
    result["stages"].append({"stage": "phase8_features", "verdict": PASS,
                             "detail": feature_result})

    # 13. provenance
    record_provenance(temp_path, imported, reference, started)
    result["stages"].append({"stage": "record_provenance", "verdict": PASS})

    # 14-15. reconcile and validate before any finalization
    check_conn = sqlite3.connect(temp_path)
    try:
        recon = reconcile(check_conn, t6b_before)
    finally:
        check_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        check_conn.commit()
        check_conn.close()
    result["reconciliation"] = recon.checks
    if not recon.ok:
        result["verdict"] = FAIL
        result["note"] = ("reconciliation failed; the temporary file is kept as "
                          "evidence and the final name was never created")
        return result

    # 16-17. reopen read-only and repeat the checks that matter
    verify = open_read_only(temp_path)
    try:
        reverify = reconcile(verify, t6b_before)
        fingerprint = logical_fingerprint(verify)
        variable = run_specific_metadata(verify)
    finally:
        verify.close()
    result["revalidation"] = reverify.checks
    result["logical_fingerprint"] = fingerprint
    result["run_specific_metadata"] = variable
    if not reverify.ok:
        result["verdict"] = FAIL
        result["note"] = "read-only revalidation failed; the final name was not created"
        return result
    for suffix in ("-wal", "-shm"):
        if os.path.exists(temp_path + suffix):
            result["verdict"] = FAIL
            result["note"] = "a %s sidecar survived; refusing to finalize" % suffix
            return result

    # 18-19. hash, confirm the destination is still free, rename atomically
    temp_sha = file_digest(temp_path)
    if os.path.exists(out_path):
        result["verdict"] = FAIL
        result["note"] = "the final destination appeared during the build"
        return result
    os.rename(temp_path, out_path)
    result.update({
        "verdict": PASS,
        "temp_sha256": temp_sha,
        "final_sha256": file_digest(out_path),
        "final_size": os.path.getsize(out_path),
        "completed_at": datetime.now(UTC).isoformat(),
        "sources_unchanged": {
            key: file_digest(reference[key]["path"]) == reference[key]["sha256"]
            for key in ("t6b", "run19", "manifest", "t7_reference",
                        "attempt1_evidence")
            if os.path.isfile(reference[key]["path"])},
    })
    return result


def record_provenance(db_path: str, imported: Dict[str, Dict[str, Any]],
                      reference: Dict[str, Any], started: datetime) -> str:
    """
    Write the input/derivation provenance tables, in the same shape T7
    produced, and return the new run id.
    """
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS t7_input_provenance (
                table_name TEXT PRIMARY KEY, source_artifact TEXT NOT NULL,
                source_sha256 TEXT NOT NULL, access_mode TEXT NOT NULL,
                row_count INTEGER NOT NULL, columns_json TEXT NOT NULL,
                coverage_json TEXT, classification TEXT NOT NULL, note TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS t7_derivation_provenance (
                output_table TEXT NOT NULL, row_scope TEXT NOT NULL,
                row_count INTEGER NOT NULL, derived_from TEXT NOT NULL,
                method TEXT NOT NULL, method_version TEXT NOT NULL,
                information_time_basis TEXT NOT NULL, cutoff_basis TEXT NOT NULL,
                availability TEXT NOT NULL, classification TEXT NOT NULL,
                note TEXT NOT NULL, t7_run_id TEXT NOT NULL,
                PRIMARY KEY (output_table, row_scope));
            CREATE TABLE IF NOT EXISTS t7_run (
                t7_run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL,
                completed_at TEXT, status TEXT NOT NULL, code_commit TEXT NOT NULL,
                source_t6b_sha256 TEXT NOT NULL, manifest_sha256 TEXT NOT NULL,
                counts_json TEXT NOT NULL DEFAULT '{}', note TEXT NOT NULL DEFAULT '');
        """)
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT,
                                capture_output=True, text=True).stdout.strip() \
            or "unknown"
        run_id = "t7-%s" % hashlib.sha1(
            (started.isoformat() + reference["t6b"]["sha256"]).encode()
        ).hexdigest()[:16]
        conn.execute("INSERT OR REPLACE INTO t7_run (t7_run_id, started_at, status, "
                     "code_commit, source_t6b_sha256, manifest_sha256, note) "
                     "VALUES (?,?,?,?,?,?,?)",
                     (run_id, started.isoformat(), "running", commit,
                      reference["t6b"]["sha256"], reference["manifest"]["sha256"],
                      "TD-20 research rebuild via "
                      "scripts/rebuild_t7_research_database.py"))
        for table, meta in sorted(imported.items()):
            conn.execute(
                "INSERT OR REPLACE INTO t7_input_provenance (table_name, "
                "source_artifact, source_sha256, access_mode, row_count, "
                "columns_json, coverage_json, classification, note) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (table, os.path.basename(reference["run19"]["path"]),
                 reference["run19"]["sha256"], "mode=ro", meta["rows"],
                 json.dumps(meta["columns"]), None, "directly_preserved",
                 "copied verbatim from the hash-verified preserved run #19 snapshot; "
                 "market prices were originally fetched from a provider and are not "
                 "independently re-verifiable here"))
        conn.execute(
            "INSERT OR REPLACE INTO t7_input_provenance (table_name, source_artifact, "
            "source_sha256, access_mode, row_count, columns_json, coverage_json, "
            "classification, note) VALUES (?,?,?,?,?,?,?,?,?)",
            ("<t6b recovery base>", os.path.basename(reference["t6b"]["path"]),
             reference["t6b"]["sha256"],
             "byte copy, source never opened writable",
             EXPECTED_OUTPUT["canonical_events"], "[]", None, "directly_preserved",
             "T6B's own field-level provenance tables are carried over unmodified"))
        for row in derivation_rows(conn, run_id):
            conn.execute(
                "INSERT OR REPLACE INTO t7_derivation_provenance (output_table, "
                "row_scope, row_count, derived_from, method, method_version, "
                "information_time_basis, cutoff_basis, availability, classification, "
                "note, t7_run_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", row)
        counts = {t: conn.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
                  for t in ("canonical_events", "event_studies",
                            "research_observations", "research_features",
                            "research_labels")}
        conn.execute("UPDATE t7_run SET counts_json = ?, status = ?, completed_at = ? "
                     "WHERE t7_run_id = ?",
                     (json.dumps(counts, sort_keys=True), "complete",
                      datetime.now(UTC).isoformat(), run_id))
        conn.commit()
    finally:
        conn.close()
    return run_id


def derivation_rows(conn: sqlite3.Connection, run_id: str) -> List[Tuple]:
    """The derivation provenance T7 recorded, with live counts."""
    def count(sql: str, *params) -> int:
        return conn.execute(sql, params).fetchone()[0]

    return [
        ("event_studies", "all", count("SELECT COUNT(*) FROM event_studies"),
         "canonical_events + price_candle_cache",
         "src/impact/engine.py EventStudyEngine.build_study via "
         "scripts/build_event_studies.py", "phase6",
         "canonical_events.first_reported_at", "market_visibility_latest",
         "built for every resolvable event; quality marks missing price coverage",
         "derived_from_market_data",
         "benchmark %s, BenchmarkModel.MARKET_ADJUSTED, DEFAULT_WINDOWS; no external "
         "market data was fetched" % BENCHMARK_ID, run_id),
        ("event_study_returns", "all",
         count("SELECT COUNT(*) FROM event_study_returns"),
         "event_studies + candles", "EventStudyEngine.build_study", "phase6",
         "window bounds from the session calendar", "market_visibility_latest",
         "per window; missing prices leave nulls with a quality issue recorded",
         "derived_from_market_data", "raw and abnormal returns", run_id),
        ("research_observations", "all",
         count("SELECT COUNT(*) FROM research_observations"), "event_studies",
         "scripts/build_research_observations.py", "v1",
         "event_studies.market_visibility_latest", "market_visibility_latest",
         "one per study, including UNUSABLE studies marked INVALID and kept",
         "rederived", "reframing of phase 6 output into the feature/label split",
         run_id),
        ("research_features", "source=phase6_event_study",
         count("SELECT COUNT(*) FROM research_features WHERE source = ?",
               "phase6_event_study"),
         "event_studies + instruments", "scripts/build_research_observations.py", "v1",
         "observation cutoff", "market_visibility_latest",
         "contemporaneous event/entity attributes and pre-event baselines only",
         "rederived", "carried over from phase 6, not recomputed", run_id),
        ("research_features", "source=phase8_feature_engine",
         count("SELECT COUNT(*) FROM research_features WHERE source = ?",
               FEATURE_SOURCE_PHASE8),
         "price_candle_cache + canonical_events + articles + archive",
         "src/features/engine.py FeatureEngine with build_default_registry()",
         "phase8", "observation cutoff", "market_visibility_latest",
         "point-in-time filtered inside FeatureContext; peer.* unavailable",
         "derived_from_market_data",
         "archive read read-only from the explicitly supplied directory; "
         "peer.relative_return_5d and peer.dispersion_5d are unavailable because "
         "entity_relationships does not exist", run_id),
        ("research_labels", "all", count("SELECT COUNT(*) FROM research_labels"),
         "event_study_returns/volume/volatility",
         "scripts/build_research_observations.py", "v1",
         "window end via EventStudyEngine.window_bounds", "market_visibility_latest",
         "only windows whose end is strictly after the cutoff",
         "derived_from_market_data", "outcomes only; never used as a feature", run_id),
        ("research_features", "peer.*", 0, "entity_relationships",
         "src/features/library.py", "phase8", "n/a", "n/a",
         "unavailable: entity_relationships does not exist in any verified source",
         "unavailable",
         "deliberately skipped rather than substituted with a sector proxy", run_id),
    ]


# ======================================================================
# CLI
# ======================================================================

def describe_sequence() -> List[str]:
    return [
        "1.  verify the T6B source artifact (hash, size, recovery run, baselines)",
        "2.  verify the run #19 snapshot (hash, size, source table row counts)",
        "3.  verify the T6A manifest (hash)",
        "4.  verify all %d archived article files against the manifest digests"
        % REFERENCE["archive_file_count"],
        "5.  verify T6B baseline counts, identity scheme and shared-report map",
        "6.  verify free disk space against the build reserve",
        "7.  refuse an existing final or temporary destination, or a protected path",
        "8.  byte-copy T6B to a unique temporary derivative (the only writable handle)",
        "9.  import the reference and market-data tables from run #19, read-only",
        "10. scripts/build_event_studies.py --apply   (existing methodology)",
        "11. scripts/build_research_observations.py --apply   (existing methodology)",
        "12. phase-8 features via compute_features' own functions, with "
        "ArticleArchive(<repo>/data/archives) supplied EXPLICITLY",
        "13. record t7_input_provenance / t7_derivation_provenance / t7_run",
        "14. reconcile identities, memberships and output counts",
        "15. validate integrity and referential constraints by explicit anti-join",
        "16. close every connection",
        "17. reopen the temporary output read-only and repeat the validation",
        "18. compute the file hash and the logical fingerprint",
        "19. atomically rename to the final path -- only after every check passes",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None,
                        help="Destination for a future authorized rebuild. Must be "
                             "unique; an existing file is refused.")
    parser.add_argument("--execute", action="store_true",
                        help="Actually rebuild. Without this the utility only plans "
                             "and opens nothing writable.")
    parser.add_argument("--fingerprint", action="store_true",
                        help="Also compute the logical fingerprint of the existing "
                             "T7 reference artifact, read-only.")
    parser.add_argument("--archive-dir", default=REFERENCE["archive_dir"])
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--allow-protected-db", action="store_true",
                        help="explicitly accept the historical recovery artifacts (owner only; M02)")
    args = parser.parse_args()
    # M02 (QB-194): the pinned historical paths in REFERENCE are protected
    # (recovery artifacts); planning hashes them, so it needs the explicit flag.
    from src.safety.protected_paths import RESEARCH_CATEGORIES, allow_from_args, guard_path
    for spec in REFERENCE.values():
        if isinstance(spec, dict) and spec.get("path"):
            guard_path(spec["path"], allow_protected=allow_from_args(args, RESEARCH_CATEGORIES),
                       purpose="read the historical artifact")
    if args.out:
        guard_path(args.out, allow_protected=allow_from_args(args, RESEARCH_CATEGORIES), purpose="write the rebuild output")

    reference = dict(REFERENCE)
    reference["archive_dir"] = args.archive_dir
    plan = preflight(args.out, reference=reference)
    report: Dict[str, Any] = {
        "mode": "execute" if args.execute else "plan",
        "generated_at": datetime.now(UTC).isoformat(),
        "sequence": describe_sequence(),
        "import_tables": [{"table": t, "expected_rows": n} for t, n in IMPORT_TABLES],
        "expected_output": EXPECTED_OUTPUT,
        "volatile_columns": {k: list(v) for k, v in VOLATILE_COLUMNS.items()},
        "preflight": plan.checks,
        "preflight_ok": plan.ok,
        "orchestrator_sha256": file_digest(os.path.abspath(__file__)),
    }

    if args.fingerprint:
        path = reference["t7_reference"]["path"]
        if os.path.isfile(path):
            conn = open_read_only(path)
            try:
                report["t7_reference_fingerprint"] = logical_fingerprint(conn)
                report["t7_reference_run_specific"] = run_specific_metadata(conn)
            finally:
                conn.close()
            report["t7_reference_file_sha256"] = file_digest(path)
        else:
            report["t7_reference_fingerprint"] = {"error": "T7 reference absent"}

    if args.execute:
        if args.out is None:
            print("REFUSED: --execute requires --out <unique new path>")
            return 2
        if not plan.ok:
            print("REFUSED: preflight did not pass; nothing was opened writable.")
            for check in plan.failures + plan.blocked:
                print("   %s %s: observed %r expected %r"
                      % (check["verdict"], check["check"], check["observed"],
                         check["expected"]))
            return 2
        report["execution"] = execute_rebuild(args.out, reference=reference,
                                              archive_dir=args.archive_dir)

    if args.json:
        print(json.dumps(report, indent=1, default=str))
    else:
        print("=" * 78)
        print("TD-20 T7 RESEARCH REBUILD -- %s MODE"
              % ("EXECUTE" if args.execute else "PLAN (nothing is written)"))
        print("=" * 78)
        print("\nPRESERVED SEQUENCE")
        for line in report["sequence"]:
            print("   %s" % line)
        print("\nPREFLIGHT")
        for check in plan.checks:
            mark = {PASS: " ok ", FAIL: "FAIL", BLOCKED: "BLKD"}[check["verdict"]]
            observed = check["observed"]
            if isinstance(observed, (dict, list)) and len(str(observed)) > 90:
                observed = str(observed)[:87] + "..."
            print("   %s  %-58s %s" % (mark, check["check"], observed))
        print("\npreflight: %s  (%d checks, %d FAIL, %d BLOCKED)"
              % ("PASS" if plan.ok else "NOT PASSED", len(plan.checks),
                 len(plan.failures), len(plan.blocked)))
        if "t7_reference_fingerprint" in report:
            fingerprint = report["t7_reference_fingerprint"]
            print("\nT7 REFERENCE LOGICAL FINGERPRINT")
            print("   file sha256    : %s" % report.get("t7_reference_file_sha256"))
            print("   logical        : %s" % fingerprint.get("logical_fingerprint"))
            for table, body in fingerprint.get("tables", {}).items():
                print("     %-28s rows=%-7s %s%s"
                      % (table, body["rows"], (body["hash"] or "")[:16],
                         ("  (excl %s)" % ",".join(body["excluded_columns"]))
                         if body["excluded_columns"] else ""))
        if not args.execute:
            print("\nNo database was created or modified. A real rebuild requires "
                  "--execute and a unique --out path.")

    if args.execute:
        return 0 if report["execution"].get("verdict") == PASS else 1
    # A PLAN is a report, not a gate. Omitting --out legitimately BLOCKS the
    # destination checks, and that must not look like a failure; the gate is
    # --execute, which requires plan.ok in full.
    return 0 if not plan.failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
