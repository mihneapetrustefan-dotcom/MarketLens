"""
src/entities/link_provenance.py
------------------------------------
First-seen provenance of article -> entity links (Mission M03, WP-3,
QB-037, QB-033).

WHY
---
`article_entities` stores only (article_id, entity_type, entity_id): no
creation time, no resolver or registry version. The backfill resolves the
WHOLE table with TODAY's registry, so a company added in October gets links
to July articles, and populate_events then creates July-dated reports for it
-- look-ahead in the entity universe.

WHAT THIS ADDS (additive provenance; the link table itself is unchanged)
-----------------------------------------------------------------------
* `article_entity_link_provenance`: one row per link, written with INSERT OR
  IGNORE so the FIRST time a link was produced is kept forever, with the
  resolver version, a digest of the registry that produced it and the method.
* `links_known_at(conn, cutoff)` -- the `entity-links-v2` point-in-time rule
  (opt-in): only links first produced at or before the cutoff. A legacy link
  with no provenance row is UNKNOWN and excluded under v2 (never assumed old).
* `title_mention_roles` -- the `roles-title-position-v1` rule (QB-033,
  opt-in): PRIMARY is the entity mentioned FIRST in the title (token
  boundaries); an entity not in the title is UNKNOWN; with several entities
  and no title mention all are UNKNOWN (a single-instrument study must
  exclude them with a named reason). v1 (SQL row order) is unchanged.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

#: Version of the resolver code + context rule that produced a link.
RESOLVER_VERSION = "entity-resolver-v1/resolver-context-v1"
ENTITY_LINKS_V2 = "entity-links-v2"
ROLES_TITLE_POSITION_V1 = "roles-title-position-v1"
ROLE_PRIMARY, ROLE_SECONDARY, ROLE_UNKNOWN = "primary", "secondary", "unknown"


def registry_digest(registry: Sequence[dict]) -> str:
    """A stable digest of the registry content a resolution used."""
    payload = json.dumps(sorted((json.dumps(e, sort_keys=True, default=str) for e in registry)))
    return "reg-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def initialize_link_provenance_schema(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS article_entity_link_provenance (
            article_id       TEXT NOT NULL,
            entity_type      TEXT NOT NULL,
            entity_id        TEXT NOT NULL,
            first_linked_at  TEXT NOT NULL,
            resolver_version TEXT NOT NULL,
            registry_version TEXT NOT NULL,
            method           TEXT NOT NULL,
            PRIMARY KEY (article_id, entity_type, entity_id)
        )
    """)


def record_links(conn: sqlite3.Connection, rows: Iterable[Tuple[str, str, str]], *,
                 registry_version: str, method: str,
                 resolver_version: str = RESOLVER_VERSION, at: Optional[str] = None) -> int:
    """Append first-seen provenance for (article_id, entity_type, entity_id) rows. No commit."""
    initialize_link_provenance_schema(conn)
    stamp = at or datetime.now(timezone.utc).isoformat()   # UTC, as links_known_at compares
    written = 0
    for article_id, entity_type, entity_id in rows:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO article_entity_link_provenance VALUES (?,?,?,?,?,?,?)",
            (article_id, entity_type, entity_id, stamp, resolver_version, registry_version, method))
        written += cursor.rowcount
    return written


def links_known_at(conn: sqlite3.Connection, cutoff: datetime) -> Set[Tuple[str, str]]:
    """`entity-links-v2`: (article_id, entity_id) first linked at or before `cutoff`."""
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                          "AND name='article_entity_link_provenance'").fetchone()
    if not exists:
        return set()
    return {(a, e) for a, e in conn.execute(
        "SELECT article_id, entity_id FROM article_entity_link_provenance WHERE first_linked_at <= ?",
        (_utc_iso(cutoff),))}


def _utc_iso(moment: datetime) -> str:
    """Stored stamps are UTC ISO strings; compare like with like (review finding)."""
    if moment.tzinfo is None:
        raise ValueError("links_known_at needs a timezone-aware cutoff")
    return moment.astimezone(timezone.utc).isoformat()


def _first_position(title: str, names: Iterable[str]) -> Optional[int]:
    lowered = (title or "").lower()
    best = None
    for name in names:
        name = (name or "").strip().lower()
        if len(name) < 2:
            continue
        match = re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", lowered)
        if match and (best is None or match.start() < best):
            best = match.start()
    return best


def title_mention_roles(title: str, entity_names: Dict[str, Sequence[str]]) -> Dict[str, str]:
    """
    `roles-title-position-v1` (QB-033). `entity_names` maps each linked
    entity id to its surface names (canonical name, aliases, ticker).
    Returns {entity_id: role}. Ties in position are UNKNOWN for both.
    """
    positions = {eid: _first_position(title, names) for eid, names in entity_names.items()}
    found = {eid: pos for eid, pos in positions.items() if pos is not None}
    roles = {eid: ROLE_UNKNOWN for eid in entity_names}
    if not found:
        if len(entity_names) == 1:
            roles[next(iter(entity_names))] = ROLE_UNKNOWN
        return roles
    first = min(found.values())
    leaders = [eid for eid, pos in found.items() if pos == first]
    if len(leaders) == 1:
        roles[leaders[0]] = ROLE_PRIMARY
        for eid in found:
            if eid != leaders[0]:
                roles[eid] = ROLE_SECONDARY
    return roles
