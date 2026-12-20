"""
src/research_store/store_digest.py
----------------------------------
M10A3 (§4.2 "same content"): canonical row digests of a research store, read through `ResearchStoreReader`
(read-only, guarded, marker-checked), to prove that two runs stored the same facts (`canonical-rows-v1`).

* Compared: every `rs_` table that holds facts (it has a `fact_hash` column), row by row, in a canonical order
  (each row as sorted-key JSON; the rows sorted). Excluded columns, documented: `id` (insertion order), `run_id`
  and `fetched_at` (when and by which run a fact was fetched, not what it says).
* Bookkeeping, compared apart: the checkpoints (`checkpoint_sequence`: source, scope, state, cursor and counts in
  write order, without the time and run id; `latest_checkpoints`: the latest state of every scope).
* Never compared: `rs_ingestion_runs` (run ids, times, `requests_used`, the HTTP counters), store metadata.

Output is counts and SHA-256 digests only: no row content leaves this module.
"""

from __future__ import annotations

import hashlib
import json
from typing import Dict, List, Tuple

VERSION = "canonical-rows-v1"
EXCLUDED_COLUMNS = ("id", "run_id", "fetched_at")


def fact_tables(reader) -> List[str]:
    names = [r[0] for r in reader.conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'rs\\_%' ESCAPE '\\' ORDER BY name")]
    return [n for n in names if "fact_hash" in _columns(reader, n)]


def _columns(reader, table: str) -> List[str]:
    return [r[1] for r in reader.conn.execute(f"PRAGMA table_info({table})")]


def canonical_rows(reader, table: str) -> List[str]:
    """The rows of one fact table as sorted-key JSON lines, sorted (the excluded columns left out)."""
    if table not in fact_tables(reader):
        raise ValueError("not a fact table of this store")
    columns = [c for c in _columns(reader, table) if c not in EXCLUDED_COLUMNS]
    select = ", ".join(columns)
    lines = [json.dumps(dict(zip(columns, tuple(row))), sort_keys=True, separators=(",", ":"), default=str)
             for row in reader.conn.execute(f"SELECT {select} FROM {table}")]
    return sorted(lines)


def table_digests(reader) -> Dict[str, Dict[str, object]]:
    """{table: {"rows": n, "sha256": digest}} for every fact table."""
    out = {}
    for table in fact_tables(reader):
        lines = canonical_rows(reader, table)
        out[table] = {"rows": len(lines), "sha256": hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()}
    return out


def checkpoint_sequence(reader) -> List[Tuple[str, str, str, object, str]]:
    """Every checkpoint in write order: (source, scope_key, state, cursor, counts JSON), no time or run id."""
    return [(r[0], r[1], r[2], r[3], r[4]) for r in reader.conn.execute(
        "SELECT source, scope_key, state, cursor, counts FROM rs_ingestion_checkpoints ORDER BY id")]


def latest_checkpoints(reader) -> Dict[Tuple[str, str], str]:
    """{(source, scope_key): state of its latest checkpoint}."""
    return {(r[0], r[1]): r[2] for r in reader.conn.execute(
        "SELECT c.source, c.scope_key, c.state FROM rs_ingestion_checkpoints c JOIN ("
        "SELECT source, scope_key, MAX(id) AS id FROM rs_ingestion_checkpoints GROUP BY source, scope_key"
        ") last ON last.id = c.id")}


def digest_of(path) -> Dict[str, Dict[str, object]]:
    """`table_digests` of the store at `path`, opened read-only through `ResearchStoreReader`."""
    from src.research_store.reader import ResearchStoreReader
    with ResearchStoreReader(path) as reader:
        return table_digests(reader)


__all__ = ["VERSION", "EXCLUDED_COLUMNS", "fact_tables", "canonical_rows", "table_digests", "checkpoint_sequence",
           "latest_checkpoints", "digest_of"]
