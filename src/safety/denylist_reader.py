"""
src/safety/denylist_reader.py
------------------------------
M08 (A9.5; owner decision D-M08-2): a READ-ONLY reader for a disposable copy of
the database that cannot select protected content, built from the M05/M06
protections in one place:

  1. the path guard (`protected_paths.resolve_db_path`): `data/marketlens.db`,
     the corpus, `data/capture/`, `research/protected_tests/`, `docs/recovery/`
     and the recovery/backup folders are refused before anything is opened;
  2. SQLite `mode=ro` (`protected_paths.connect_read_only`) and
     `PRAGMA query_only = ON`;
  3. an authorizer (`sqlite3.Connection.set_authorizer`) that DENIES
       * reading any table protection rule v2 calls protected
         (`protected_content.protected_table`: d20 / d60 / protected markers),
       * reading any column whose name carries those markers or a protected
         predictor name,
       * every write, DDL, ATTACH / DETACH, transaction and recursive query,
       * every pragma except `table_info` of an unprotected table;
  4. protection rule v2 (`protected_content.exclusion_predicate`) for every
     query, through `keep()` -- the caller puts it in each WHERE / ON clause.

A denied operation raises `sqlite3.DatabaseError` ("not authorized"), so a
query that would touch protected content fails instead of returning it.
`denied` counts the denials. Nothing here writes, copies, hashes or prints a
value.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Iterable, List, Sequence, Tuple

from src.safety import protected_content as pc
from src.safety.protected_paths import connect_read_only, resolve_db_path

#: v2 (M08 Part B, harness acceptance test 2026-12-06): `protected_name` also
#: denies identifier-form names -- every excluded window as a token (`20d`,
#: `60d` as well as `d20`, `d60`) and the protected predictors spelled as SQL
#: identifiers (`market_return_60d`, `marketreturn60d`). v1 denied only the
#: table markers and the dotted predictor name, which a column cannot carry
#: unquoted. Only tightens: everything v1 denied, v2 denies.
READER_VERSION = "denylist-reader-v2"

_SCHEMA_TABLES = frozenset({"sqlite_master", "sqlite_schema", "sqlite_temp_master", "sqlite_temp_schema"})
#: Table names after FROM / JOIN (quoted or bare), for the pre-check in `rows()`.
_NAMED_TABLE = re.compile(r"\b(?:FROM|JOIN)\s+[\"`\[]?([A-Za-z_][A-Za-z0-9_]*)", re.I)
#: An excluded window as a token of an identifier (`abnormal_return_60d`, `d20_x`;
#: not `120d` or `d200`): letters and digits around it end the match.
_WINDOW_TOKEN = re.compile(r"(?<![a-z0-9])(?:%s)(?![a-z0-9])" % "|".join(
    re.escape(w.lower()) for w in pc.EXCLUDED_WINDOWS))


def _predictor_spellings() -> tuple:
    out = []
    for predictor in pc.PROTECTED_PREDICTORS:
        p = predictor.lower()
        out += [p.replace(".", "_"), re.sub(r"[^a-z0-9]", "", p)]
    return tuple(out)


_PREDICTOR_SPELLINGS = _predictor_spellings()


def protected_name(name: str) -> bool:
    """A table or column name that belongs to the protected study."""
    from src.safety import public_exposure as pe
    text = name or ""
    lowered = text.lower()
    return (pc.protected_table(text) or bool(pe.never_hits(text)) or bool(_WINDOW_TOKEN.search(lowered))
            or any(s in lowered or s in re.sub(r"[^a-z0-9]", "", lowered) for s in _PREDICTOR_SPELLINGS))


class DenylistReader:
    """Open `path` read-only behind the guard, the authorizer and rule v2."""

    def __init__(self, path: str):
        real = resolve_db_path(path, apply=False)          # refuses protected paths and missing files
        self.path = real
        self.denied = 0
        self.conn = connect_read_only(real)
        self.conn.execute("PRAGMA query_only = ON")
        self.conn.set_authorizer(self._authorize)
        self.columns_of = pc.sqlite_columns_of(self.conn)

    # -- the authorizer ---------------------------------------------------
    def _deny(self) -> int:
        self.denied += 1
        return sqlite3.SQLITE_DENY

    def _authorize(self, action, arg1, arg2, _database, _source) -> int:
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION):
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            table, column = arg1 or "", arg2 or ""
            if table.lower() in _SCHEMA_TABLES:
                return sqlite3.SQLITE_OK
            if protected_name(table) or (column and protected_name(column)):
                return self._deny()
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_PRAGMA:
            if (arg1 or "").lower() == "table_info" and arg2 and not protected_name(arg2):
                return sqlite3.SQLITE_OK
            return self._deny()
        return self._deny()                                   # writes, DDL, ATTACH, transactions, ...

    # -- queries ----------------------------------------------------------
    def keep(self, table: str, alias: str = "") -> str:
        """Rule v2's predicate for `table` ("1=0" for a protected table)."""
        return pc.exclusion_predicate(table, self.columns_of, alias)

    def has(self, table: str) -> bool:
        return not protected_name(table) and bool(self.columns_of(table))

    def pick(self, table: str, wanted: Iterable[str]) -> List[str]:
        """The wanted columns that exist and are not protected, in order."""
        present = self.columns_of(table) if not protected_name(table) else set()
        return [c for c in wanted if c in present and not protected_name(c)]

    def rows(self, sql: str, params: Sequence = ()) -> List[Tuple]:
        # A protected table named in the SQL is refused before SQLite sees it: the
        # authorizer is not consulted for e.g. `COUNT(*)`, which reads no column.
        if any(protected_name(name) for name in _NAMED_TABLE.findall(sql)):
            self.denied += 1
            raise sqlite3.DatabaseError("not authorized: the query names a protected table")
        return self.conn.execute(sql, tuple(params)).fetchall()

    def close(self) -> None:
        self.conn.close()
