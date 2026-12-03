"""
src/safety/protected_paths.py
-------------------------------------
One guard for every path the project must never open by accident
(Mission M02, WP-1 step 1; backlog QB-194, QB-216, QB-202).

WHAT IS PROTECTED
---------------------
A path is protected when, after `os.path.realpath` and case folding on
Windows, it matches one of these patterns. The patterns are matched by
path components, anywhere in the path, so a second clone of the
repository or a copy kept under the same layout is protected too:

  .../data/marketlens.db               category "canonical_db"
  .../data/marketlens_corpus_v2.db     category "corpus_v2"
  .../data/capture/**                  category "capture"
  .../research/protected_tests/**      category "ledger"
  .../docs/recovery/**                 category "recovery"
  any directory named *MarketLensRecovery* or *MarketLensBackups*
                                       category "recovery" (T6B, T7, V4, run #19)

The SQLite side files (`-wal`, `-shm`, `-journal`) of a protected
database are protected with it. A disposable copy must therefore live
at a path that does not look like the repository layout, for example
`%TEMP%\\work\\marketlens_copy.db`.

THE TWO FLAGS AND HOW THEY INTERACT
---------------------------------------
`MARKETLENS_TEST_HERMETIC=1`
    Set by `tests/__init__.py` (forced, unless the owner opted in) and by
    `.github/workflows/tests.yml`. While it is set, resolving ANY
    protected path raises `ProtectedPathError`, whatever the caller
    passed as `allow_protected`. Subprocesses inherit it.

`MARKETLENS_ALLOW_PROTECTED_TESTS=1`
    The owner's explicit opt-in for the protected-touching test modules
    (07_VERIFICATION_CONSTRAINTS.md §1.1). It has an effect only when the
    hermetic flag is NOT set: `protected_tests_allowed()` is true only for
    "opt-in set AND hermetic not set". It is never set in CI.

Invariant (documented in TESTING_AND_QUALITY_ASSURANCE.md): without the
opt-in, (1) `tests/__init__.py` forces the hermetic flag, so the guard
raises on every protected path, and (2) every protected-touching test is
skipped by `protected_tests_allowed()`, which is false whether or not
`tests/__init__.py` ran. A full discovery of `tests/` therefore cannot
resolve a protected path. With both flags set, the hermetic flag wins.

THE DATABASE CONTRACT
-------------------------
`resolve_db(path, apply=..., allow_protected=...)` returns a connection:
read-only (`file:...?mode=ro`) unless `apply` is true. It refuses, with
exit status 2 and a message on stderr, when no path is given, when the
file does not exist (unless `create=True` with `apply`), and when the
path is protected and `allow_protected` does not cover its category.
`allow_protected` is only ever set from an explicit, named command-line
flag (`--allow-protected-db`), never from a default.
"""

from __future__ import annotations

import os
import pathlib
import sqlite3
import sys
from typing import Iterable, Optional, Union

HERMETIC_ENV = "MARKETLENS_TEST_HERMETIC"
ALLOW_PROTECTED_TESTS_ENV = "MARKETLENS_ALLOW_PROTECTED_TESTS"

#: Exit status of every refusal, the same as an argparse usage error.
EXIT_REFUSED = 2

CATEGORIES = ("canonical_db", "corpus_v2", "capture", "ledger", "recovery")

PROTECTED_TESTS_SKIP_REASON = (
    "protected data: runs only with MARKETLENS_ALLOW_PROTECTED_TESTS=1 set by the "
    "owner and MARKETLENS_TEST_HERMETIC unset (see TESTING_AND_QUALITY_ASSURANCE.md)")

_SIDE_SUFFIXES = ("-wal", "-shm", "-journal")

AllowSpec = Union[bool, Iterable[str], None]


class ProtectedPathError(SystemExit):
    """
    A refusal by the guard. It is a `SystemExit` with code 2, so a script
    that does not catch it exits 2; `str()` gives the reason.
    """

    def __init__(self, message: str, category: Optional[str] = None):
        super().__init__(EXIT_REFUSED)
        self.message = message
        self.category = category

    def __str__(self) -> str:
        return self.message


# ----------------------------------------------------------------------
# Flags
# ----------------------------------------------------------------------

def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip() == "1"


def hermetic() -> bool:
    """True while the test-only hermetic flag is set to exactly "1"."""
    return _flag(HERMETIC_ENV)


def protected_tests_allowed() -> bool:
    """True only for the owner opt-in AND no hermetic flag (the hermetic flag wins)."""
    return _flag(ALLOW_PROTECTED_TESTS_ENV) and not hermetic()


# ----------------------------------------------------------------------
# Classification
# ----------------------------------------------------------------------

def _components(path: str) -> list:
    real = os.path.realpath(os.path.abspath(path))
    folded = os.path.normcase(real)
    if os.name == "nt":
        folded = folded.lower()
    parts = [p for p in pathlib.PurePath(folded).parts]
    return parts


def _strip_side_suffix(name: str) -> str:
    for suffix in _SIDE_SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def protected_category(path: Optional[str]) -> Optional[str]:
    """The protected category `path` falls in, or None. Never opens the path."""
    if not path:
        return None
    parts = _components(str(path))
    if not parts:
        return None
    lowered = [p.lower() for p in parts]
    last = _strip_side_suffix(lowered[-1])
    parent = lowered[-2] if len(lowered) >= 2 else ""
    if parent == "data" and last == "marketlens.db":
        return "canonical_db"
    if parent == "data" and last == "marketlens_corpus_v2.db":
        return "corpus_v2"
    for index in range(len(lowered) - 1):
        pair = (lowered[index], lowered[index + 1])
        if pair == ("data", "capture"):
            return "capture"
        if pair == ("research", "protected_tests"):
            return "ledger"
        if pair == ("docs", "recovery"):
            return "recovery"
    if any("marketlensrecovery" in part or "marketlensbackup" in part for part in lowered[:-1]):
        return "recovery"
    return None


def is_protected(path: Optional[str]) -> bool:
    return protected_category(path) is not None


def _allowed(category: str, allow_protected: AllowSpec) -> bool:
    if allow_protected is True:
        return True
    if not allow_protected:
        return False
    return category in set(allow_protected)


# ----------------------------------------------------------------------
# Refusals
# ----------------------------------------------------------------------

def refuse(message: str, category: Optional[str] = None) -> "ProtectedPathError":
    """Write the reason to stderr and raise the exit-2 refusal."""
    print(f"REFUSED: {message}", file=sys.stderr)
    raise ProtectedPathError(message, category)


def guard_path(path: Optional[str], *, allow_protected: AllowSpec = False,
               purpose: str = "open") -> str:
    """
    Return the real path of `path`, or refuse.

    Under the hermetic flag every protected path is refused, whatever
    `allow_protected` says. Outside it, a protected path is accepted only
    when `allow_protected` is True or names the path's category.
    """
    if not path:
        refuse(f"no path given to {purpose}")
    real = os.path.realpath(os.path.abspath(str(path)))
    category = protected_category(real)
    if category is None:
        return real
    if hermetic():
        refuse(f"hermetic test mode ({HERMETIC_ENV}=1): refusing to {purpose} the protected "
               f"{category} path {path}", category)
    if not _allowed(category, allow_protected):
        refuse(f"{path} is a protected {category} path; refusing to {purpose} it. Copy it to a "
               f"disposable location and pass that path, or pass the explicit "
               f"--allow-protected-db flag if this is an approved owner or CI operation", category)
    return real


def hermetic_guard(path: Optional[str], purpose: str = "open") -> Optional[str]:
    """
    Refuse a protected `path` only under the hermetic flag.

    For library code (the protected-test ledger) whose normal operation
    targets a protected file on purpose, but which a test must never reach.
    """
    if path and hermetic() and is_protected(path):
        guard_path(path, purpose=purpose)
    return path


# ----------------------------------------------------------------------
# Databases
# ----------------------------------------------------------------------

def resolve_db_path(path: Optional[str], *, apply: bool, allow_protected: AllowSpec = False,
                    create: bool = False) -> str:
    """
    The checked real path of a database, without opening it.

    Refuses a missing argument, a protected path not covered by
    `allow_protected`, and a file that does not exist (unless `create`
    and `apply` are both true).
    """
    if not path:
        refuse("no database given: pass --db with the path of a disposable copy")
    real = guard_path(path, allow_protected=allow_protected, purpose="open the database")
    if not os.path.isfile(real):
        if not (apply and create):
            refuse(f"database {path} does not exist")
    return real


def connect_read_only(path: str, **kwargs) -> sqlite3.Connection:
    """A read-only SQLite connection (`mode=ro`); writes and DDL raise."""
    uri = pathlib.Path(os.path.realpath(os.path.abspath(path))).as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, **kwargs)


def resolve_db(path: Optional[str], *, apply: bool, allow_protected: AllowSpec = False,
               create: bool = False, scratch: bool = False, **connect_kwargs) -> sqlite3.Connection:
    """
    Check `path` and open it: read-write only when `apply` is true,
    otherwise read-only, so a dry run cannot write a row or run DDL.

    `scratch=True` (dry runs of stage scripts whose report is computed by
    the same code that would write): the file is opened read-only and
    copied into an in-memory database, and that copy is returned. The
    script's own dry-run logic, including schema creation and rolled-back
    writes, then runs against memory; nothing can reach the file. It costs
    memory equal to the database size. Ignored when `apply` is true.
    """
    real = resolve_db_path(path, apply=apply, allow_protected=allow_protected, create=create)
    if apply:
        return sqlite3.connect(real, **connect_kwargs)
    if not scratch:
        return connect_read_only(real, **connect_kwargs)
    source = connect_read_only(real)
    try:
        copy = sqlite3.connect(":memory:", **connect_kwargs)
        source.backup(copy)
    finally:
        source.close()
    return copy


def add_db_arguments(parser, *, required: bool = True, help_text: Optional[str] = None) -> None:
    """
    The shared `--db` / `--allow-protected-db` pair. `--db` has no default:
    argparse exits 2 when it is missing.
    """
    parser.add_argument("--db", required=required, default=None,
                        help=help_text or "path of the SQLite database (required; no default). "
                                          "Use a disposable copy, never the protected snapshot.")
    parser.add_argument("--allow-protected-db", action="store_true",
                        help="explicitly accept a protected database path (owner or CI only; "
                             "always refused under MARKETLENS_TEST_HERMETIC=1)")


#: What `--allow-protected-db` admits unless a script names more: the two
#: canonical databases (the CI working copy and the corpus). The capture store,
#: the ledger and recovery artifacts need their category named by the script.
DB_CATEGORIES = ("canonical_db", "corpus_v2")
RESEARCH_CATEGORIES = DB_CATEGORIES + ("recovery",)


def allow_from_args(args, categories=DB_CATEGORIES):
    """
    `allow_protected` taken only from the explicit flag, never from a default:
    the named categories when `--allow-protected-db` was passed, otherwise False.
    """
    return tuple(categories) if getattr(args, "allow_protected_db", False) else False
