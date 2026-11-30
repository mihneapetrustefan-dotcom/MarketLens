"""
src/pipeline/run_ledger.py
-------------------------------------------
TD-35 Stage 2 (Scope A): commit-confirmed availability for a stage run.

    T0  start_run            separate committed transaction: state='started'
    T1  <stage writes> + stage_output(...)   ONE transaction, ONE commit
    T2  confirm_run          separate transaction AFTER T1's commit returned:
                             re-read, recompute, confirm or orphan

    reconcile_runs           before a new run: settle runs left 'started'
    verify_prior_durability  OPT-IN ONLY (see its docstring)

Nothing here writes `confirmed_at` or `durable_at` inside a stage's output
transaction; both functions that write them refuse to run while a
transaction is open.

RECIPES (versioned; changing one requires a new version string)
---------------------------------------------------------------
`populate-manifest-v1` -- canonical JSON (sort_keys, separators
(",", ":"), ensure_ascii=False, UTF-8) of
    {"recipe": "populate-manifest-v1",
     "produced": sorted [[report_id, report-content-v1 hash]],
     "deleted":  sorted [report_id],
     "links":    sorted [[article_id, report_id, relation]]}
built from the stage's EXPECTED outputs (in memory, before writing).

`populate-output-digest-v1` -- "populate-output-digest-v1:sha256:" +
SHA-256 of canonical JSON of
    {"recipe": "populate-output-digest-v1",
     "manifest_recipe": "populate-manifest-v1",
     "produced": sorted [[report_id, report-content-v1 hash RE-READ FROM THE
                          TABLES via EventRepository.get, or null if absent]],
     "deleted":  sorted [[report_id, present-in-any-report-table (bool)]],
     "links":    sorted [[article_id, report_id, relation, link-row-exists (bool)]]}
computed from ROWS READ BACK FROM THE DATABASE -- inside T1 (the staged
digest, reading the transaction's own rows) and again in T2 / later
verification (from committed rows). A match means the committed tables
still hold exactly the expected outputs.

SCOPE OF "OUTPUT" UNDER v1: the manifest names what THIS run produced and
deleted. Rows retention deliberately KEPT (e.g. reports of archived
sources) were produced by earlier runs and are not in a v1 manifest --
which left them unattributed to any run (TD-35 Stage 2 scope C report).
v1 functions are kept unchanged so already-staged v1 runs still verify
(T2, reconciliation, durability) exactly as before.

`populate-manifest-v2` (TD-35 Stage 2 manifest-v2; what populate_events
now stages) -- canonical JSON of
    {"recipe": "populate-manifest-v2",
     "content_recipe": "report-content-v1",
     "eligible_table": "events",
     "produced": [[report_id, fingerprint|null, report-content-v1 hash]],
     "retained": [[report_id, fingerprint|null, report-content-v1 hash,
                   retention keep-verdict]],
     "deleted":  [[report_id, retention delete-verdict]],
     "links":    [[article_id, report_id, relation]]}
every list sorted by its first element (links: whole entry). It
describes the COMPLETE report state of `events` AFTER the run's T1
writes and retention deletions, built INSIDE T1:
  produced  = reports this run wrote (expected values, from memory);
  retained  = every OTHER `events` row present after T1 -- each must
              carry this run's retention decision with a KEEP verdict
              (values read from the T1 snapshot: this run did not write
              them, so their current state IS their expected state);
  deleted   = every row retention decided to DELETE (must be absent).
INCLUSION RULE: produced ∪ retained == the set of `event_id` in
`events` == the row set `fuse_events.load_reports` selects (without
--limit). A row with no usable id, an unreadable row, a present row
with no retention decision, a retained row that vanished, or a row
still present despite a delete verdict fails T1 (never omitted).
`fingerprint` is stored identity that fusion consumes but
report-content-v1 deliberately excludes, so v2 records it next to the
content hash; no new identity scheme is introduced.

`populate-output-digest-v2` -- "populate-output-digest-v2:sha256:" +
SHA-256 of canonical JSON of
    {"recipe": "populate-output-digest-v2",
     "manifest_recipe": "populate-manifest-v2",
     "manifest_sha256": SHA-256 of the canonical manifest JSON,
     "eligible": sorted [[report_id, fingerprint, hash|null]] for EVERY
                 identifiable row of `events`, RE-READ from the tables,
     "unidentifiable": count of `events` rows with no usable id,
     "deleted": sorted [[report_id, present-in-any-report-table]],
     "links":   sorted [[article_id, report_id, relation, exists]]}
It covers the WHOLE eligible set, so a report added, removed or changed
after T1 -- produced or retained -- fails verification.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from src.data_access.event_repository import EventRepository
from src.data_access.pipeline_runs_schema import CONFIRMED_STATES
from src.events.content_hash import REPORT_CONTENT_RECIPE, report_content_hash
from src.events import retention

MANIFEST_RECIPE = "populate-manifest-v1"
DIGEST_RECIPE = "populate-output-digest-v1"
MANIFEST_RECIPE_V2 = "populate-manifest-v2"
DIGEST_RECIPE_V2 = "populate-output-digest-v2"
INPUT_DIGEST_RECIPE = "populate-input-v1"
REPORT_TABLES = ("events", "event_participants", "event_evidence", "event_instruments",
                 "event_sectors", "article_event_links")
#: The table whose rows fusion consumes (`fuse_events.load_reports`).
ELIGIBLE_TABLE = "events"
MANIFEST_V2_KEYS = frozenset({"recipe", "content_recipe", "eligible_table", "produced", "retained",
                              "deleted", "links"})
#: The verdicts `retention.plan_event_report_retention` can give an event report.
REPORT_KEEP_VERDICTS = frozenset({retention.KEEP_ARCHIVED_SOURCE, retention.KEEP_OUT_OF_SCAN_SCOPE,
                                  retention.KEEP_UNRESOLVED, retention.KEEP_TERMINAL_HISTORY})
REPORT_DELETE_VERDICTS = frozenset({retention.DELETE_NO_PROVENANCE, retention.DELETE_ARTICLE_GONE,
                                    retention.DELETE_ID_SCHEME_REMNANT})


class LedgerError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _canonical(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _require_no_transaction(conn: sqlite3.Connection, what: str) -> None:
    if conn.in_transaction:
        raise LedgerError(f"{what} must run in its own transaction, but one is open")


def _begin_own_transaction(conn: sqlite3.Connection, what: str) -> None:
    """
    Open a NEW explicit transaction for a verification-and-settle step.
    Refuses if one is already open (so it can never join T1). Reading inside
    one transaction gives the verification a single consistent snapshot and
    avoids taking and releasing a file lock for every SELECT (measured: ~9x
    slower T2 at 1,500 reports in autocommit reads on Windows).
    """
    _require_no_transaction(conn, what)
    conn.execute("BEGIN")


def current_code_commit() -> str:
    """The commit being run, when the runner says so (GitHub sets GITHUB_SHA); '' otherwise."""
    return os.environ.get("GITHUB_SHA", "")


def input_digest(articles: Iterable[Dict[str, Any]]) -> str:
    """Digest of the articles the stage read (`populate-input-v1`)."""
    rows = sorted([str(a.get("article_id")), a.get("title") or "", a.get("summary") or "",
                   a.get("source_name") or "",
                   a["published_at"].isoformat() if isinstance(a.get("published_at"), datetime)
                   else (a.get("published_at") or ""),
                   a.get("collected_at") or ""] for a in articles)
    body = _canonical({"recipe": INPUT_DIGEST_RECIPE, "articles": rows})
    return f"{INPUT_DIGEST_RECIPE}:sha256:{hashlib.sha256(body.encode('utf-8')).hexdigest()}"


def _attempt(conn: sqlite3.Connection, stage: str) -> int:
    """1 + runs of this stage since its last run whose outputs were confirmed."""
    rows = conn.execute("SELECT state FROM pipeline_runs WHERE stage = ? ORDER BY started_at DESC, run_id DESC",
                        (stage,)).fetchall()
    count = 0
    for (state,) in rows:
        if state in CONFIRMED_STATES:
            break
        count += 1
    return count + 1


# ----------------------------------------------------------------- T0

def start_run(conn: sqlite3.Connection, stage: str, input_digest_value: Optional[str] = None) -> str:
    """T0: insert the run in state 'started' and COMMIT, before any output is written."""
    _require_no_transaction(conn, "T0")
    started_at = _now()
    code_commit = current_code_commit()
    attempt = _attempt(conn, stage)
    nonce = uuid.uuid4().hex
    run_id = "run-" + hashlib.sha256(
        f"{stage}|{started_at}|{code_commit}|{attempt}|{nonce}".encode("utf-8")).hexdigest()[:24]
    conn.execute("INSERT INTO pipeline_runs (run_id, stage, state, started_at, code_commit, input_digest, attempt) "
                 "VALUES (?, ?, 'started', ?, ?, ?, ?)",
                 (run_id, stage, started_at, code_commit, input_digest_value, attempt))
    conn.commit()
    return run_id


# ----------------------------------------------------------------- manifest and digest

def build_manifest(produced: Sequence, deleted_ids: Iterable[str],
                   links: Iterable[Tuple[str, str, str]]) -> Dict[str, Any]:
    """`populate-manifest-v1` from the EXPECTED outputs (StructuredEvents, ids, link keys)."""
    return {
        "recipe": MANIFEST_RECIPE,
        "content_recipe": REPORT_CONTENT_RECIPE,
        "produced": sorted([e.event_id, report_content_hash(e)] for e in produced),
        "deleted": sorted(set(deleted_ids)),
        "links": sorted([a, r, rel] for a, r, rel in set(tuple(l) for l in links)),
    }


def _present_anywhere(conn: sqlite3.Connection, report_id: str) -> bool:
    for table in REPORT_TABLES:
        if conn.execute(f"SELECT 1 FROM {table} WHERE event_id = ? LIMIT 1", (report_id,)).fetchone():
            return True
    return False


def read_back(conn: sqlite3.Connection, manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Re-read every manifest item from the tables (no in-memory values used)."""
    repo = EventRepository(conn)
    produced = []
    for report_id, _expected in manifest["produced"]:
        stored = repo.get(report_id)
        produced.append([report_id, report_content_hash(stored) if stored is not None else None])
    deleted = [[rid, _present_anywhere(conn, rid)] for rid in manifest["deleted"]]
    links = [[a, r, rel, conn.execute(
        "SELECT 1 FROM article_event_links WHERE article_id = ? AND event_id = ? AND relation = ?",
        (a, r, rel)).fetchone() is not None] for a, r, rel in manifest["links"]]
    return {"recipe": DIGEST_RECIPE, "manifest_recipe": manifest["recipe"],
            "produced": sorted(produced), "deleted": sorted(deleted), "links": sorted(links)}


def digest_of(read: Dict[str, Any]) -> str:
    return f"{DIGEST_RECIPE}:sha256:{hashlib.sha256(_canonical(read).encode('utf-8')).hexdigest()}"


def manifest_problems(manifest: Dict[str, Any], read: Dict[str, Any]) -> List[str]:
    """Every way the re-read tables differ from the expected outputs. Empty = exact match."""
    problems = []
    expected = {rid: h for rid, h in manifest["produced"]}
    for rid, actual in read["produced"]:
        if actual is None:
            problems.append(f"produced report missing: {rid}")
        elif actual != expected.get(rid):
            problems.append(f"produced report content differs: {rid}")
    if {rid for rid, _ in read["produced"]} != set(expected):
        problems.append("produced report id set differs from the manifest")
    problems += [f"deleted report still present: {rid}" for rid, present in read["deleted"] if present]
    problems += [f"link missing: {a}|{r}|{rel}" for a, r, rel, exists in read["links"] if not exists]
    return problems


# ----------------------------------------------------------------- manifest v2 (complete eligible set)

def _by_id(entries: Iterable[list]) -> List[list]:
    """Deterministic order for id-keyed entries (ids are unique; key avoids comparing null fingerprints)."""
    return sorted(entries, key=lambda e: e[0])


def _usable_id(value: Any) -> bool:
    return isinstance(value, str) and value != ""


def _report_entry(report_id: str, event) -> list:
    """[report_id, stored fingerprint|null, report-content-v1 hash]."""
    return [report_id, event.fingerprint if event.fingerprint is not None else None, report_content_hash(event)]


def build_manifest_v2(conn: sqlite3.Connection, produced: Sequence, decisions: Dict[str, str],
                      links: Iterable[Tuple[str, str, str]]) -> Dict[str, Any]:
    """
    `populate-manifest-v2`, built INSIDE T1 after the run's writes and
    retention deletions (see the module docstring for the inclusion rule).
    `decisions` maps every report id retention judged -> its verdict.
    Raises LedgerError (the caller rolls T1 back) on anything it cannot
    account for; nothing is ever omitted.
    """
    if not conn.in_transaction:
        raise LedgerError("build_manifest_v2 must run inside the stage's output transaction")
    produced_entries = [_report_entry(e.event_id, e) for e in produced]
    produced_ids = {e[0] for e in produced_entries}
    if len(produced_ids) != len(produced_entries) or not all(_usable_id(i) for i in produced_ids):
        raise LedgerError("produced reports have duplicate or unusable ids")
    if produced_ids & set(decisions):
        raise LedgerError("a produced report also carries a retention decision")
    present_rows = [r[0] for r in conn.execute(f"SELECT event_id FROM {ELIGIBLE_TABLE}")]
    if not all(_usable_id(i) for i in present_rows):
        raise LedgerError(f"{sum(1 for i in present_rows if not _usable_id(i))} {ELIGIBLE_TABLE} row(s) "
                          f"have no usable report id")
    present = set(present_rows)
    missing_produced = produced_ids - present
    if missing_produced:
        raise LedgerError(f"produced report not present after T1 writes: {sorted(missing_produced)[:3]}")
    repo = EventRepository(conn)
    retained, deleted = [], []
    for report_id in sorted(present - produced_ids):
        verdict = decisions.get(report_id)
        if verdict is None:
            raise LedgerError(f"eligible report {report_id} has no retention decision from this run")
        if verdict not in REPORT_KEEP_VERDICTS:
            raise LedgerError(f"report {report_id} is still present although retention decided {verdict!r}")
        try:
            stored = repo.get(report_id)
            entry = _report_entry(report_id, stored) + [verdict]
        except Exception as exc:                       # noqa: BLE001 -- unreadable is a failure, not an omission
            raise LedgerError(f"retained report {report_id} cannot be read or hashed: {exc}") from exc
        retained.append(entry)
    for report_id, verdict in decisions.items():
        if verdict in REPORT_DELETE_VERDICTS:
            deleted.append([report_id, verdict])
        elif verdict in REPORT_KEEP_VERDICTS:
            if report_id not in present:
                raise LedgerError(f"retained report {report_id} is no longer present")
        else:
            raise LedgerError(f"report {report_id} has an unknown retention verdict {verdict!r}")
    return {
        "recipe": MANIFEST_RECIPE_V2,
        "content_recipe": REPORT_CONTENT_RECIPE,
        "eligible_table": ELIGIBLE_TABLE,
        "produced": _by_id(produced_entries),
        "retained": _by_id(retained),
        "deleted": _by_id(deleted),
        "links": sorted([a, r, rel] for a, r, rel in set(tuple(l) for l in links)),
    }


def read_back_v2(conn: sqlite3.Connection, manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Re-read the WHOLE eligible set, the deletions and the links from the tables."""
    repo = EventRepository(conn)
    eligible, unidentifiable = [], 0
    for (report_id,) in conn.execute(f"SELECT event_id FROM {ELIGIBLE_TABLE}").fetchall():
        if not _usable_id(report_id):
            unidentifiable += 1
            continue
        try:
            stored = repo.get(report_id)
            entry = _report_entry(report_id, stored) if stored is not None else [report_id, None, None]
        except Exception:                              # noqa: BLE001 -- recorded as unreadable, never skipped
            entry = [report_id, None, None]
        eligible.append(entry)
    deleted = [[rid, _present_anywhere(conn, rid)] for rid, _verdict in manifest["deleted"]]
    links = [[a, r, rel, conn.execute(
        "SELECT 1 FROM article_event_links WHERE article_id = ? AND event_id = ? AND relation = ?",
        (a, r, rel)).fetchone() is not None] for a, r, rel in manifest["links"]]
    return {"recipe": DIGEST_RECIPE_V2, "manifest_recipe": MANIFEST_RECIPE_V2,
            "manifest_sha256": hashlib.sha256(_canonical(manifest).encode("utf-8")).hexdigest(),
            "eligible": _by_id(eligible), "unidentifiable": unidentifiable,
            "deleted": sorted(deleted), "links": sorted(links)}


def digest_of_v2(read: Dict[str, Any]) -> str:
    return f"{DIGEST_RECIPE_V2}:sha256:{hashlib.sha256(_canonical(read).encode('utf-8')).hexdigest()}"


def manifest_problems_v2(manifest: Dict[str, Any], read: Dict[str, Any]) -> List[str]:
    """Every way the re-read eligible set differs from a v2 manifest. Empty = exact match."""
    problems = []
    if read["unidentifiable"]:
        problems.append(f"{read['unidentifiable']} eligible report row(s) have no usable report id")
    expected = {e[0]: ("produced", e[1], e[2]) for e in manifest["produced"]}
    if len(expected) != len(manifest["produced"]):
        problems.append("produced report listed twice in the manifest")
    for e in manifest["retained"]:
        if e[0] in expected:
            problems.append(f"report listed twice in the manifest: {e[0]}")
        expected[e[0]] = ("retained", e[1], e[2])
    actual = {e[0]: (e[1], e[2]) for e in read["eligible"]}
    problems += [f"manifest report missing from {ELIGIBLE_TABLE}: {rid} ({expected[rid][0]})"
                 for rid in sorted(set(expected) - set(actual))]
    problems += [f"eligible report not in the manifest (unattributed): {rid}"
                 for rid in sorted(set(actual) - set(expected))]
    for rid in sorted(set(expected) & set(actual)):
        category, fingerprint, content = expected[rid]
        actual_fingerprint, actual_content = actual[rid]
        if actual_content is None:
            problems.append(f"{category} report unreadable: {rid}")
        elif actual_content != content:
            problems.append(f"{category} report content differs: {rid}")
        elif actual_fingerprint != fingerprint:
            problems.append(f"{category} report fingerprint differs: {rid}")
    problems += [f"deleted report still present: {rid}" for rid, present in read["deleted"] if present]
    problems += [f"link missing: {a}|{r}|{rel}" for a, r, rel, exists in read["links"] if not exists]
    return problems


# ----------------------------------------------------------------- T1 (inside the stage transaction)

def stage_output(conn: sqlite3.Connection, run_id: str, manifest: Dict[str, Any]) -> str:
    """
    Inside T1: re-read the transaction's own writes, require an exact match
    with the manifest, and insert the staging row. Does NOT commit.
    Raises (so the caller rolls T1 back) if the writes do not match.
    A v2 manifest is verified against the WHOLE eligible set; v1 as before.
    """
    if not conn.in_transaction:
        raise LedgerError("stage_output must run inside the stage's output transaction")
    if manifest.get("recipe") == MANIFEST_RECIPE_V2:
        read = read_back_v2(conn, manifest)
        problems = manifest_problems_v2(manifest, read)
        recipes, digest_fn = (MANIFEST_RECIPE_V2, DIGEST_RECIPE_V2), digest_of_v2
    else:
        read = read_back(conn, manifest)
        problems = manifest_problems(manifest, read)
        recipes, digest_fn = (MANIFEST_RECIPE, DIGEST_RECIPE), digest_of
    if problems:
        raise LedgerError(f"T1 writes do not match the manifest: {problems[:3]}")
    digest = digest_fn(read)
    conn.execute("INSERT INTO pipeline_run_staging (run_id, manifest_recipe, digest_recipe, output_digest, "
                 "manifest_json, expected_report_count, deleted_count, link_count) VALUES (?,?,?,?,?,?,?,?)",
                 (run_id, *recipes, digest, _canonical(manifest),
                  len(manifest["produced"]), len(manifest["deleted"]), len(manifest["links"])))
    return digest


# ----------------------------------------------------------------- verification helpers

def _staging(conn: sqlite3.Connection, run_id: str):
    return conn.execute("SELECT output_digest, manifest_json FROM pipeline_run_staging WHERE run_id = ?",
                        (run_id,)).fetchone()


def verify_committed(conn: sqlite3.Connection, run_id: str) -> Tuple[bool, str]:
    """
    Recompute from committed rows; (True, '') only on an exact digest AND
    manifest match. Dispatches on the staged manifest's own recipe: a v1
    run verifies with the v1 recipes (unchanged), a v2 run against the
    whole eligible set. Anything else does not verify.
    """
    row = _staging(conn, run_id)
    if row is None:
        return False, "no staging row: T1 never committed"
    staged_digest, manifest_json = row[0], row[1]
    try:
        manifest = json.loads(manifest_json)
    except (TypeError, ValueError):
        return False, "staged manifest_json is not valid JSON"
    recipe = manifest.get("recipe") if isinstance(manifest, dict) else None
    try:
        if recipe == MANIFEST_RECIPE_V2:
            read = read_back_v2(conn, manifest)
            problems, recomputed = manifest_problems_v2(manifest, read), digest_of_v2(read)
        elif recipe == MANIFEST_RECIPE:
            read = read_back(conn, manifest)
            problems, recomputed = manifest_problems(manifest, read), digest_of(read)
        else:
            return False, f"unknown manifest recipe {recipe!r}"
    except (KeyError, TypeError, ValueError) as exc:
        return False, f"staged manifest is malformed: {type(exc).__name__}"
    if problems:
        return False, "; ".join(problems[:5])
    if recomputed != staged_digest:
        return False, "recomputed digest differs from the staged digest"
    return True, ""


# ----------------------------------------------------------------- T2

def confirm_run(conn: sqlite3.Connection, run_id: str) -> str:
    """
    T2: after T1's commit returned. Re-reads committed output, recomputes the
    digest, checks the manifest, then -- in a SEPARATE transaction -- marks the
    run 'confirmed' (confirmed_at = now) or 'orphaned'. Returns the new state.
    """
    _begin_own_transaction(conn, "T2")
    try:
        ok, problem = verify_committed(conn, run_id)
        if ok:
            updated = conn.execute("UPDATE pipeline_runs SET state = 'confirmed', confirmed_at = ? "
                                   "WHERE run_id = ? AND state = 'started'", (_now(), run_id)).rowcount
            state = "confirmed" if updated else "unchanged"
        else:
            conn.execute("UPDATE pipeline_runs SET state = 'orphaned', note = ? "
                         "WHERE run_id = ? AND state = 'started'", (f"T2: {problem}", run_id))
            state = "orphaned"
    except BaseException:
        conn.rollback()
        raise
    conn.commit()
    return state


# ----------------------------------------------------------------- reconciliation

def reconcile_runs(conn: sqlite3.Connection, stage: str) -> Dict[str, int]:
    """
    Settle every run of `stage` still 'started' (crash, kill, or exception).
    Conservative and never backdating:
      no staging row                          -> failed
      a later run of the stage staged output  -> superseded_unconfirmed
      committed output verifies exactly       -> reconciled_confirmed, confirmed_at = NOW
      otherwise                               -> orphaned
    Each settlement is its own small transaction.
    """
    _require_no_transaction(conn, "reconciliation")
    counts: Dict[str, int] = {}
    started = conn.execute("SELECT run_id, started_at FROM pipeline_runs WHERE stage = ? AND state = 'started' "
                           "ORDER BY started_at, run_id", (stage,)).fetchall()
    for run_id, started_at in started:
        _begin_own_transaction(conn, "reconciliation")
        try:
            state, note, confirmed_at = _settle(conn, stage, run_id, started_at)
            conn.execute("UPDATE pipeline_runs SET state = ?, note = ?, confirmed_at = ? "
                         "WHERE run_id = ? AND state = 'started'", (state, note, confirmed_at, run_id))
        except BaseException:
            conn.rollback()
            raise
        conn.commit()
        counts[state] = counts.get(state, 0) + 1
    return counts


def preview_reconciliation(conn: sqlite3.Connection, stage: str) -> Dict[str, str]:
    """
    READ-ONLY: the state `reconcile_runs` WOULD give each run of `stage`
    still 'started', computed with the same `_settle` rule, writing nothing.
    Added for TD-35 Stage 2 scope C (dry-run gating); `reconcile_runs` and
    the run-state contract are unchanged.
    """
    started = conn.execute("SELECT run_id, started_at FROM pipeline_runs WHERE stage = ? AND state = 'started' "
                           "ORDER BY started_at, run_id", (stage,)).fetchall()
    return {run_id: _settle(conn, stage, run_id, started_at)[0] for run_id, started_at in started}


def _settle(conn: sqlite3.Connection, stage: str, run_id: str, started_at: str):
    """Decide one 'started' run's settlement (reads only; the caller holds the transaction)."""
    if _staging(conn, run_id) is None:
        return "failed", "reconciliation: T1 never committed (no staging row)", None
    if conn.execute("SELECT 1 FROM pipeline_runs r JOIN pipeline_run_staging s ON s.run_id = r.run_id "
                    "WHERE r.stage = ? AND (r.started_at > ? OR (r.started_at = ? AND r.run_id > ?)) LIMIT 1",
                    (stage, started_at, started_at, run_id)).fetchone():
        return "superseded_unconfirmed", "reconciliation: a later run committed output first", None
    ok, problem = verify_committed(conn, run_id)
    if ok:
        return "reconciled_confirmed", "reconciliation: T1 committed, T2 missing; verified now", _now()
    return "orphaned", f"reconciliation: {problem}", None


# ----------------------------------------------------------------- durability (opt-in)

def verify_prior_durability(conn: sqlite3.Connection, stage: str, verifying_run_id: str) -> Dict[str, Any]:
    """
    D10 next-run verification -- OPT-IN ONLY.

    The caller must have ESTABLISHED that this database file is the
    published `db-latest`, freshly downloaded, with no write to the report
    tables since. This module cannot know that; `populate_events` exposes
    it only behind `--assert-published-download`, which no workflow passes
    (Scope A changes no workflow). Without that assertion, nothing is ever
    marked durable.

    Only the LATEST run of `stage` that staged output can be verified:
    older runs' outputs were legitimately replaced by later runs.
      confirmed / reconciled_confirmed + verifies -> durable (durable_at = now,
                                                     durable_verified_by_run = caller)
      confirmed / reconciled_confirmed + fails    -> orphaned (changed outside the protocol)
      durable + fails                             -> durability_revoked
    Durability recorded here is REVOCABLE: a later lost update of the
    published asset can remove this run's rows -- including this record --
    and a database cannot record the disappearance of its own missing rows.
    """
    _begin_own_transaction(conn, "durability verification")
    try:
        outcome = _verify_durability(conn, stage, verifying_run_id)
    except BaseException:
        conn.rollback()
        raise
    conn.commit()
    return outcome


def _verify_durability(conn: sqlite3.Connection, stage: str, verifying_run_id: str) -> Dict[str, Any]:
    """Body of verify_prior_durability; the caller holds the transaction."""
    row = conn.execute("SELECT r.run_id, r.state FROM pipeline_runs r JOIN pipeline_run_staging s "
                       "ON s.run_id = r.run_id WHERE r.stage = ? AND r.run_id <> ? "
                       "ORDER BY r.started_at DESC, r.run_id DESC LIMIT 1", (stage, verifying_run_id)).fetchone()
    if row is None:
        return {"verified": None, "result": "no prior staged run"}
    run_id, state = row
    if state not in ("confirmed", "reconciled_confirmed", "durable"):
        return {"verified": run_id, "result": f"not eligible (state {state})"}
    ok, problem = verify_committed(conn, run_id)
    if ok and state != "durable":
        conn.execute("UPDATE pipeline_runs SET state = 'durable', durable_at = ?, durable_verified_by_run = ? "
                     "WHERE run_id = ?", (_now(), verifying_run_id, run_id))
        result = "durable"
    elif ok:
        result = "durable (re-verified)"
    elif state == "durable":
        conn.execute("UPDATE pipeline_runs SET state = 'durability_revoked', note = ? WHERE run_id = ?",
                     (f"revoked by {verifying_run_id}: {problem}", run_id))
        result = "durability_revoked"
    else:
        conn.execute("UPDATE pipeline_runs SET state = 'orphaned', note = ? WHERE run_id = ?",
                     (f"verification by {verifying_run_id}: {problem}", run_id))
        result = "orphaned"
    return {"verified": run_id, "result": result}
