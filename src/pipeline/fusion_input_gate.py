"""
src/pipeline/fusion_input_gate.py
-----------------------------------
TD-35 Stage 2 scope C: the FAIL-CLOSED input gate `fuse_events` runs
before it loads a single report or writes anything canonical.

SEQUENCE (`check_fusion_input`)
  0. Ledger presence is inspected BEFORE initialization: exactly one of
     `pipeline_runs` / `pipeline_run_staging` present is an inconsistent
     ledger and is rejected (initializing would otherwise hide it).
  1. Additive schema initialization (`CREATE ... IF NOT EXISTS`); columns
     checked.
  2. Reconciliation of `populate_events` runs: the shared
     `run_ledger.reconcile_runs` with --apply; with a dry run the READ-ONLY
     `run_ledger.preview_reconciliation` (same rule, nothing written).
  3. Selection (`UPSTREAM SELECTION RULE` below) of the latest populate run
     whose T1 COMMITTED -- identified by its `pipeline_run_staging` row.
  4. Its state must be confirmed / reconciled_confirmed / durable.
  5-6. Its staging row and manifest are validated (recipes, structure,
     canonical form, counts), then the committed tables are re-read and
     the digest recomputed with the SAME versioned recipe
     (`run_ledger.verify_committed`).
     MANIFEST v2 (TD-35 Stage 2 manifest-v2): only `populate-manifest-v2`
     is consumable. A v1 staging row is refused (`manifest_v1_incomplete`):
     v1 never attributed retained reports. v2 verification covers the
     WHOLE `events` table -- produced AND retained reports, each by id,
     fingerprint and report-content-v1 hash -- so a missing, extra,
     duplicated or changed report rejects, and categories must agree with
     the lifecycle (produced <-> this run's 'creates' links; retained and
     deleted entries carry retention KEEP / DELETE verdicts).
  7. Only if every check passes is the input admitted.
  8. After `fuse_events` loads the reports (same transaction, before any
     fusion work), `check_loaded` requires every loaded report to be
     attributed with the same fingerprint and hash, and the full set when
     no --limit is given. Unattributed eligible reports cannot pass.

Steps 3-7 are meant to run inside the caller's open transaction, the same
transaction in which the caller then loads reports and writes its output,
so the snapshot verified is the snapshot consumed.

UPSTREAM SELECTION RULE
  Order is never decided by a timestamp alone, and ambiguity rejects:
  * latest RECORDED populate run   = max `pipeline_runs.rowid`
  * latest COMMITTED populate run  = max `pipeline_run_staging.rowid`
    (a staging row is inserted inside T1 under SQLite's write lock, so
    staging rowids follow commit order)
  Each must ALSO be the unique maximum by `started_at`. Equal
  `started_at`, or rowid order disagreeing with `started_at` order (for
  example after a VACUUM renumbered rowids, or two overlapping runs),
  rejects as ambiguous. Then the latest recorded run must BE the latest
  committed run: a newer attempt that failed, is still started, or never
  committed blocks fusion until a later populate run succeeds.

LEGACY BOOTSTRAP -- RETIRED (TD-35 Stage 2 B-5, 2026-11-11)
  Scope C first allowed a one-time `legacy_unattributed` consumption when
  no populate_events run had ever been recorded in the database. That
  condition is read from rows INSIDE the database, so a restored or
  replaced database that lacks the run tables looked "never run" and would
  re-open unattributed fusion even though the external publication ledger
  records its history. The exception is therefore removed from the adopted
  code, permanently: a database with no populate_events run -- tables
  missing, empty, or wiped -- is REJECTED (`no_populate_run`). There is no
  flag, environment variable or workflow input that restores it, and
  `AdmittedInput` cannot be built in bootstrap form. The first Stage 2
  pipeline run populates and confirms a v2 run before fusion consumes
  anything; a standalone fusion without one is refused. The consumption
  table's CHECK still describes the historical bootstrap row form, for
  compatibility with any table created earlier; nothing writes it.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.data_access.pipeline_consumption_schema import initialize_consumption_schema
from src.data_access.pipeline_runs_schema import CONFIRMED_STATES, initialize_pipeline_runs_schema
from src.events.content_hash import REPORT_CONTENT_RECIPE, report_content_hash
from src.pipeline import run_ledger

UPSTREAM_STAGE = "populate_events"
CONSUMER_STAGE = "fuse_events"
FUSION_INPUT_RECIPE = "fusion-input-v1"
LEDGER_TABLES = ("pipeline_runs", "pipeline_run_staging")

_RUN_COLUMNS = {"run_id", "stage", "state", "started_at", "confirmed_at", "durable_at",
                "durable_verified_by_run", "code_commit", "input_digest", "attempt", "note"}
_STAGING_COLUMNS = {"run_id", "manifest_recipe", "digest_recipe", "output_digest", "manifest_json",
                    "expected_report_count", "deleted_count", "link_count"}
_CONSUMPTION_COLUMNS = {"consumption_id", "consumer_stage", "consumed_stage", "consumed_run_id",
                        "consumed_state", "consumed_digest", "bootstrap", "consumed_at", "input_recipe",
                        "input_report_digest", "input_report_count", "unattributed_report_count",
                        "code_commit"}


class FusionInputRejected(Exception):
    """The gate refused the input. `reason` is a short code; str() is the diagnostic."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


@dataclass
class AdmittedInput:
    bootstrap: bool
    consumed_run_id: Optional[str]
    consumed_state: str
    consumed_digest: Optional[str]
    verified_at: str
    produced_ids: frozenset = field(default_factory=frozenset)
    reconciliation: Dict[str, int] = field(default_factory=dict)
    previewed: bool = False      # dry run: state is what reconciliation WOULD record
    retained_ids: frozenset = field(default_factory=frozenset)
    #: every report the verified v2 manifest attributes: id -> (fingerprint, content hash)
    attributed: Dict[str, Tuple[Optional[str], str]] = field(default_factory=dict)
    manifest_recipe: Optional[str] = None

    def __post_init__(self):
        # B-5: the legacy unattributed form is retired; it cannot even be constructed.
        if self.bootstrap or not self.consumed_run_id or not self.consumed_digest:
            raise run_ledger.LedgerError("legacy_unattributed admission is retired (TD-35 B-5): fusion input "
                                         "must be attributed to a confirmed populate_events run")

    def describe(self) -> str:
        return (f"admis: rularea {self.consumed_run_id} ({self.consumed_state}"
                f"{', dupa reconcilierea care ar urma la --apply' if self.previewed else ''}), "
                f"{self.manifest_recipe}: {len(self.produced_ids):,} produse + {len(self.retained_ids):,} "
                f"pastrate = {len(self.attributed):,} atribuite, digest {self.consumed_digest}")


# ---------------------------------------------------------------- helpers

def _reject(reason: str, detail: str):
    raise FusionInputRejected(reason, detail)


def _in_memory(conn: sqlite3.Connection) -> bool:
    """True when the main database of `conn` has no file (an in-memory copy)."""
    for _, name, path in conn.execute("PRAGMA database_list"):
        if name == "main":
            return not path
    return False


def _tables(conn: sqlite3.Connection) -> set:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _parse_time(value: Any, what: str) -> datetime:
    if not isinstance(value, str) or not value:
        _reject("missing_timestamp", f"{what} is unavailable")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        _reject("corrupt_timestamp", f"{what} is not an ISO-8601 time")
    if parsed.tzinfo is None:
        _reject("corrupt_timestamp", f"{what} has no timezone")
    return parsed


def _unique_top(rows: List[dict], key) -> dict:
    """The row with the maximal key; ambiguity (a tie) rejects."""
    top = max(rows, key=key)
    if sum(1 for r in rows if key(r) == key(top)) > 1:
        _reject("ambiguous_order", "two populate runs share the latest started_at")
    return top


_HASH_PREFIX = f"{REPORT_CONTENT_RECIPE}:sha256:"
_HEX = set("0123456789abcdef")


def _is_id(value: Any) -> bool:
    return isinstance(value, str) and value != ""


def _is_content_hash(value: Any) -> bool:
    return (isinstance(value, str) and value.startswith(_HASH_PREFIX)
            and len(value) == len(_HASH_PREFIX) + 64 and set(value[len(_HASH_PREFIX):]) <= _HEX)


def _is_report_entry(entry: Any, size: int) -> bool:
    """[report_id, fingerprint|null, content hash, (verdict)] with every field well-formed."""
    return (isinstance(entry, list) and len(entry) == size and _is_id(entry[0])
            and (entry[1] is None or isinstance(entry[1], str)) and _is_content_hash(entry[2]))


def _validate_manifest(staging: Dict[str, Any]) -> Dict[str, Any]:
    """
    A consumable manifest is `populate-manifest-v2`, complete and well
    formed. A v1 staging row is refused with its own reason: v1 never
    attributed retained reports, so it cannot vouch for the whole input.
    """
    if staging["manifest_recipe"] == run_ledger.MANIFEST_RECIPE:
        _reject("manifest_v1_incomplete",
                f"the latest committed populate run staged {run_ledger.MANIFEST_RECIPE}, which does not "
                f"attribute retained reports; fusion requires {run_ledger.MANIFEST_RECIPE_V2} "
                f"(a new populate_events run stages it)")
    if staging["manifest_recipe"] != run_ledger.MANIFEST_RECIPE_V2:
        _reject("unknown_recipe", f"manifest recipe {staging['manifest_recipe']!r}")
    if staging["digest_recipe"] != run_ledger.DIGEST_RECIPE_V2:
        _reject("unknown_recipe", f"digest recipe {staging['digest_recipe']!r}")
    digest = staging["output_digest"]
    prefix = f"{run_ledger.DIGEST_RECIPE_V2}:sha256:"
    if not isinstance(digest, str) or not digest.startswith(prefix) or len(digest) != len(prefix) + 64 \
            or not set(digest[len(prefix):]) <= _HEX:
        _reject("corrupt_manifest", "staged output digest is malformed")
    try:
        manifest = json.loads(staging["manifest_json"])
    except (TypeError, ValueError):
        _reject("corrupt_manifest", "manifest_json is not valid JSON")
    if not isinstance(manifest, dict) or set(manifest) != run_ledger.MANIFEST_V2_KEYS:
        _reject("corrupt_manifest", "manifest keys are incomplete or unexpected for "
                                    f"{run_ledger.MANIFEST_RECIPE_V2}")
    if manifest["recipe"] != run_ledger.MANIFEST_RECIPE_V2 or manifest["content_recipe"] != REPORT_CONTENT_RECIPE \
            or manifest["eligible_table"] != run_ledger.ELIGIBLE_TABLE:
        _reject("corrupt_manifest", "manifest recipe fields do not match the staging row")
    produced, retained = manifest["produced"], manifest["retained"]
    deleted, links = manifest["deleted"], manifest["links"]
    if not (isinstance(produced, list) and all(_is_report_entry(p, 3) for p in produced)):
        _reject("corrupt_manifest", "produced entries are malformed (missing or invalid id or hash)")
    if not (isinstance(retained, list) and all(_is_report_entry(r, 4) for r in retained)):
        _reject("corrupt_manifest", "retained entries are malformed (missing or invalid id or hash)")
    if not all(r[3] in run_ledger.REPORT_KEEP_VERDICTS for r in retained):
        _reject("category_mismatch", "a retained entry does not carry a retention KEEP verdict")
    if not (isinstance(deleted, list) and all(isinstance(d, list) and len(d) == 2 and _is_id(d[0])
                                              for d in deleted)):
        _reject("corrupt_manifest", "deleted entries are malformed")
    if not all(d[1] in run_ledger.REPORT_DELETE_VERDICTS for d in deleted):
        _reject("category_mismatch", "a deleted entry does not carry a retention DELETE verdict")
    if not (isinstance(links, list) and all(isinstance(l, list) and len(l) == 3
                                            and all(_is_id(x) for x in l) for l in links)):
        _reject("corrupt_manifest", "link entries are malformed")
    ids = [p[0] for p in produced] + [r[0] for r in retained] + [d[0] for d in deleted]
    if len(set(ids)) != len(ids) or len({tuple(l) for l in links}) != len(links):
        _reject("corrupt_manifest", "manifest contains duplicate or conflicting entries "
                                    "(a report in two categories, or listed twice)")
    for name, entries in (("produced", produced), ("retained", retained), ("deleted", deleted)):
        if [e[0] for e in entries] != sorted(e[0] for e in entries):
            _reject("corrupt_manifest", f"{name} entries are not in canonical order")
    if links != sorted(links):
        _reject("corrupt_manifest", "link entries are not in canonical order")
    # Category vs lifecycle: a PRODUCED report is one this run wrote, with
    # its own 'creates' link; a RETAINED report was not written by this run
    # and so has no link in this run's manifest.
    produced_ids = {p[0] for p in produced}
    linked = [l[1] for l in links]
    if any(l[2] != "creates" for l in links) or sorted(linked) != sorted(produced_ids) \
            or len(set(linked)) != len(linked):
        _reject("category_mismatch", "produced reports and this run's 'creates' links do not correspond "
                                     "one to one (a retained report labelled produced, or the reverse)")
    if (len(produced), len(deleted), len(links)) != (staging["expected_report_count"], staging["deleted_count"],
                                                     staging["link_count"]):
        _reject("corrupt_manifest", "manifest counts differ from the staging row")
    if staging["manifest_json"] != run_ledger._canonical(manifest):
        _reject("corrupt_manifest", "manifest_json is not in canonical form")
    return manifest


# ---------------------------------------------------------------- phase 1: before the read transaction

def prepare_ledger(conn: sqlite3.Connection, *, apply: bool) -> Dict[str, Any]:
    """
    Steps 0-2. Runs with NO transaction open. With apply=True it may commit
    ledger settlements (reconciliation); it never touches report, canonical
    or fusion tables. Returns the effective states of unsettled runs.
    """
    run_ledger._require_no_transaction(conn, "fusion input gate")
    present = _tables(conn) & set(LEDGER_TABLES)
    if len(present) == 1:
        _reject("ledger_inconsistent", f"only {sorted(present)[0]} exists")
    if apply or _in_memory(conn):
        # M02 (QB-194): DDL and commit only with apply, or on the in-memory
        # copy a dry run of scripts/fuse_events.py works on (the file itself
        # was opened read-only). A dry run on a database file runs no DDL.
        initialize_pipeline_runs_schema(conn)
        initialize_consumption_schema(conn)
        conn.commit()
    else:
        absent = {"pipeline_runs", "pipeline_run_staging", "pipeline_run_consumption"} - _tables(conn)
        if absent:
            _reject("ledger_absent", f"dry run on a database file: {sorted(absent)} absent, and a dry "
                                     f"run does not create them")
    for table, required in (("pipeline_runs", _RUN_COLUMNS), ("pipeline_run_staging", _STAGING_COLUMNS),
                            ("pipeline_run_consumption", _CONSUMPTION_COLUMNS)):
        missing = required - _columns(conn, table)
        if missing:
            _reject("ledger_corrupt", f"{table} lacks columns {sorted(missing)}")
    if apply:
        settled = run_ledger.reconcile_runs(conn, UPSTREAM_STAGE)
        return {"settled": settled, "preview": {}}
    return {"settled": {}, "preview": run_ledger.preview_reconciliation(conn, UPSTREAM_STAGE)}


# ---------------------------------------------------------------- phase 2: inside the read transaction

def admit(conn: sqlite3.Connection, prepared: Dict[str, Any]) -> AdmittedInput:
    """Steps 3-7. Must run inside the caller's open transaction. Raises FusionInputRejected."""
    if not conn.in_transaction:
        raise run_ledger.LedgerError("admit must run inside the consumer's transaction")
    preview = prepared.get("preview", {})
    verified_at = run_ledger._now()

    all_run_ids = {r[0] for r in conn.execute("SELECT run_id FROM pipeline_runs")}
    staged = [dict(zip(("rowid", "run_id", "manifest_recipe", "digest_recipe", "output_digest", "manifest_json",
                        "expected_report_count", "deleted_count", "link_count"), r))
              for r in conn.execute("SELECT rowid, run_id, manifest_recipe, digest_recipe, output_digest, "
                                    "manifest_json, expected_report_count, deleted_count, link_count "
                                    "FROM pipeline_run_staging")]
    dangling = [s["run_id"] for s in staged if s["run_id"] not in all_run_ids]
    if dangling:
        _reject("ledger_inconsistent", f"{len(dangling)} staging row(s) reference no recorded run")

    runs = [dict(zip(("rowid", "run_id", "state", "started_at", "confirmed_at", "durable_at",
                      "durable_verified_by_run", "attempt"), r))
            for r in conn.execute("SELECT rowid, run_id, state, started_at, confirmed_at, durable_at, "
                                  "durable_verified_by_run, attempt FROM pipeline_runs WHERE stage = ?",
                                  (UPSTREAM_STAGE,))]

    # ---- no populate run at all: REJECTED (the legacy bootstrap is retired, B-5)
    if not runs:
        if staged:
            _reject("ledger_inconsistent", "staging rows exist but no populate_events run is recorded")
        _reject("no_populate_run", "no populate_events run is recorded in this database (run tables missing, "
                                   "empty or wiped). Unattributed (legacy_unattributed) fusion is retired: run "
                                   "populate_events first so a confirmed populate-manifest-v2 run exists")

    for run in runs:
        run["effective_state"] = preview.get(run["run_id"], run["state"])
        run["started"] = _parse_time(run["started_at"], f"started_at of run {run['run_id']}")

    # ---- step 3: deterministic selection, ambiguity rejects
    latest_recorded = max(runs, key=lambda r: r["rowid"])
    if _unique_top(runs, key=lambda r: r["started"]) is not latest_recorded:
        _reject("ambiguous_order", "insertion order and started_at order disagree on the latest populate run")
    by_id = {r["run_id"]: r for r in runs}
    committed = [s for s in staged if s["run_id"] in by_id]
    if not committed:
        _reject("no_committed_output", f"no populate_events run has committed output; the latest run "
                                       f"{latest_recorded['run_id']} is {latest_recorded['effective_state']}")
    latest_staging = max(committed, key=lambda s: s["rowid"])
    committed_runs = [by_id[s["run_id"]] for s in committed]
    if _unique_top(committed_runs, key=lambda r: r["started"])["run_id"] != latest_staging["run_id"]:
        _reject("ambiguous_order", "commit order and started_at order disagree on the latest committed run")
    run = by_id[latest_staging["run_id"]]
    if run is not latest_recorded:
        _reject("latest_run_not_committed",
                f"the latest populate_events run {latest_recorded['run_id']} is "
                f"{latest_recorded['effective_state']} and committed no output; "
                f"refusing to fall back to {run['run_id']}")

    # ---- step 4: state
    state = run["effective_state"]
    if state not in CONFIRMED_STATES:
        _reject(f"upstream_{state}", f"run {run['run_id']} is {state}")
    previewed = state != run["state"]       # dry run only: reconciliation WOULD settle it this way
    if not previewed:
        confirmed = _parse_time(run["confirmed_at"], f"confirmed_at of run {run['run_id']}")
        if confirmed < run["started"]:
            _reject("ledger_inconsistent", f"run {run['run_id']} was confirmed before it started")
    if state == "durable":
        durable = _parse_time(run["durable_at"], f"durable_at of run {run['run_id']}")
        if not run["durable_verified_by_run"] or durable < confirmed:
            _reject("ledger_inconsistent", f"durable run {run['run_id']} lacks consistent verification")

    # ---- steps 5-6: staging, manifest, digest against the CURRENT tables
    manifest = _validate_manifest(latest_staging)
    ok, problem = run_ledger.verify_committed(conn, run["run_id"])
    if not ok:
        _reject("digest_mismatch", f"run {run['run_id']}: {problem}")

    attributed = {e[0]: (e[1], e[2]) for e in manifest["produced"] + manifest["retained"]}
    return AdmittedInput(bootstrap=False, consumed_run_id=run["run_id"], consumed_state=state,
                         consumed_digest=latest_staging["output_digest"], verified_at=verified_at,
                         produced_ids=frozenset(p[0] for p in manifest["produced"]),
                         reconciliation=prepared.get("settled", {}), previewed=previewed,
                         retained_ids=frozenset(r[0] for r in manifest["retained"]),
                         attributed=attributed, manifest_recipe=manifest["recipe"])


# ---------------------------------------------------------------- attribution

def fusion_input_digest(structured_events: Iterable) -> str:
    """`fusion-input-v1` over the reports the consumer ACTUALLY loaded."""
    rows = sorted([e.event_id, report_content_hash(e)] for e in structured_events)
    body = run_ledger._canonical({"recipe": FUSION_INPUT_RECIPE, "content_recipe": REPORT_CONTENT_RECIPE,
                                  "reports": rows})
    return f"{FUSION_INPUT_RECIPE}:sha256:{hashlib.sha256(body.encode('utf-8')).hexdigest()}"


def check_loaded(admitted: AdmittedInput, structured_events: List, *, limited: bool) -> None:
    """
    After the load, before ANY fusion work, in the same transaction:
    every loaded report must be attributed by the verified manifest with
    the same fingerprint and content hash, none may repeat, and -- unless
    the caller limited the load (--limit) -- the loaded set must be the
    whole attributed set. Raises FusionInputRejected.
    """
    seen = set()
    for event in structured_events:
        report_id = event.event_id
        if report_id in seen:
            _reject("loaded_report_mismatch", f"report {report_id} was loaded twice")
        seen.add(report_id)
        expected = admitted.attributed.get(report_id)
        if expected is None:
            _reject("unattributed_report", f"loaded report {report_id} is not in the verified manifest of run "
                                           f"{admitted.consumed_run_id}")
        fingerprint = event.fingerprint if event.fingerprint is not None else None
        if (fingerprint, report_content_hash(event)) != expected:
            _reject("loaded_report_mismatch", f"loaded report {report_id} differs from the verified manifest")
    if not limited and seen != set(admitted.attributed):
        _reject("loaded_report_mismatch", f"{len(set(admitted.attributed) - seen)} attributed report(s) were "
                                          f"not loaded")


def record_consumption(conn: sqlite3.Connection, admitted: AdmittedInput, structured_events: List) -> Dict:
    """
    Insert the consumption record INSIDE the consumer's output transaction
    (does not commit). It commits with -- and only with -- the output.
    For an attributed (v2) consumption every loaded report must be
    attributed: an unattributed one raises instead of being counted.
    """
    if not conn.in_transaction:
        raise run_ledger.LedgerError("record_consumption must run inside the consumer's output transaction")
    loaded_ids = [e.event_id for e in structured_events]
    unattributed = sum(1 for rid in loaded_ids if rid not in admitted.attributed)
    if unattributed:
        raise run_ledger.LedgerError(f"{unattributed} loaded report(s) are not attributed by the verified "
                                     f"manifest; refusing to record or write")
    record = {
        "consumption_id": "fuse-" + hashlib.sha256(
            f"{CONSUMER_STAGE}|{admitted.verified_at}|{admitted.consumed_run_id}|{uuid.uuid4().hex}"
            .encode("utf-8")).hexdigest()[:24],
        "consumer_stage": CONSUMER_STAGE, "consumed_stage": UPSTREAM_STAGE,
        "consumed_run_id": admitted.consumed_run_id, "consumed_state": admitted.consumed_state,
        "consumed_digest": admitted.consumed_digest, "bootstrap": 0,
        "consumed_at": admitted.verified_at, "input_recipe": FUSION_INPUT_RECIPE,
        "input_report_digest": fusion_input_digest(structured_events),
        "input_report_count": len(loaded_ids), "unattributed_report_count": unattributed,
        "code_commit": run_ledger.current_code_commit(),
    }
    columns = list(record)
    conn.execute(f"INSERT INTO pipeline_run_consumption ({', '.join(columns)}) "
                 f"VALUES ({', '.join('?' * len(columns))})", [record[c] for c in columns])
    return record
