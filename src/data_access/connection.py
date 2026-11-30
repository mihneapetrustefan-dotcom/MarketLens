"""
src/data_access/connection.py
---------------------------------
The one way a pipeline stage opens its database (Mission M03, WP-2, QB-189).

WHAT IT ADDS ON TOP OF THE M02 GUARD
--------------------------------------
`open_pipeline_db` never opens a file itself: it calls M02's
`src.safety.protected_paths.resolve_db`, so every M02 rule still holds --
`--db` required, protected paths refused unless the explicit flag names their
category, refused under the hermetic test flag, and a dry run (`apply=False`)
is either a `mode=ro` connection or, with `scratch=True`, an in-memory copy
of a file that was opened read-only. Nothing here can turn a dry run into a
write. On top of that connection it sets:

* `PRAGMA busy_timeout` (default 30 s, `BUSY_TIMEOUT_MS`): a reader holding a
  lock no longer aborts a stage after SQLite's default 5 s;
* `PRAGMA foreign_keys = ON` for the new connection. Declared foreign keys are
  then enforced for NEW writes. Legacy rows are never judged by it: the
  existing state is only REPORTED by `foreign_key_report` (`PRAGMA
  foreign_key_check`), which never raises and never deletes.

`transaction(conn)` is an explicit `BEGIN IMMEDIATE` ... `COMMIT` /
`ROLLBACK` block for a stage that wants its writes atomic; it works with the
default Python isolation level the existing stage code relies on.

SAFE: no DDL, no write. The helper only sets per-connection pragmas.
"""

from __future__ import annotations

import contextlib
import logging
import sqlite3
from typing import Iterator, List, Optional, Tuple

from src.safety.protected_paths import AllowSpec, resolve_db

logger = logging.getLogger("marketlens.data_access.connection")

#: Owner-configurable: how long a stage waits for a lock before failing.
BUSY_TIMEOUT_MS = 30_000
#: Owner-configurable: rows of `foreign_key_check` printed per report.
FOREIGN_KEY_REPORT_LIMIT = 50


def open_pipeline_db(path: Optional[str], *, apply: bool, allow_protected: AllowSpec = False,
                     scratch: bool = False, create: bool = False,
                     busy_timeout_ms: int = BUSY_TIMEOUT_MS,
                     foreign_keys: bool = True) -> sqlite3.Connection:
    """
    Open a stage database through the M02 guard and set the shared pragmas.

    `apply=False` keeps M02's dry-run semantics exactly (read-only, or an
    in-memory copy with `scratch=True`).
    """
    conn = resolve_db(path, apply=apply, allow_protected=allow_protected, create=create,
                      scratch=scratch)
    conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
    if foreign_keys:
        conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextlib.contextmanager
def transaction(conn: sqlite3.Connection, *, immediate: bool = True) -> Iterator[sqlite3.Connection]:
    """
    One explicit transaction: `BEGIN IMMEDIATE` (the write lock is taken up
    front, so two writers serialise instead of failing mid-way), `COMMIT` on
    success, `ROLLBACK` on any exception. An already-open transaction is
    committed first so the block really is its own unit.
    """
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()


def foreign_key_report(conn: sqlite3.Connection,
                       limit: int = FOREIGN_KEY_REPORT_LIMIT) -> Tuple[int, List[tuple]]:
    """
    `(violations, first_rows)` from `PRAGMA foreign_key_check`.

    REPORT ONLY: legacy rows that predate enforcement are listed, never
    repaired, deleted or allowed to fail the stage. Never raises.
    """
    try:
        rows = conn.execute("PRAGMA foreign_key_check").fetchall()
    except sqlite3.Error as exc:                     # noqa: BLE001 -- report only
        logger.warning("foreign_key_check unavailable: %s", exc)
        return 0, []
    if rows:
        logger.warning("foreign_key_check: %d legacy violation(s) (report only)", len(rows))
    return len(rows), [tuple(r) for r in rows[:limit]]
