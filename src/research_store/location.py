"""
src/research_store/location.py
------------------------------
Where a research store may live, and the guards that keep it local (M09, A1.1-A1.2).

* The default store is `$env:USERPROFILE\\Documents\\marketlens\\_research_store\\research.db`;
  Part B samples go in `...\\_research_store\\sample\\research_sample.db`; reports in
  `...\\_research_store\\reports\\`.
* A store is refused inside a git working tree (it could be committed) and on a
  protected path (`src/safety/protected_paths.py`, unchanged).
* `is_research_store_path` / `carries_research_store_marker` are what
  `src/pipeline/db_publication.py` uses to refuse publishing a research store.
  The marker check scans bytes; it never opens the file as a database.
"""

from __future__ import annotations

import os
import pathlib
from typing import Optional

from src.research_store.schema import MARKER_BYTE_PATTERNS
from src.safety import protected_paths

STORE_DIR_NAME = "_research_store"
STORE_FILE = "research.db"
SAMPLE_DIR = "sample"
SAMPLE_FILE = "research_sample.db"
REPORTS_DIR = "reports"
SECRETS_DIR_NAME = "_secrets"

#: Environment override for the workspace root (the folder that holds `_research_store`
#: and `_secrets`). Default: `<home>\\Documents\\marketlens`.
WORKSPACE_ENV = "QUANONIC_RESEARCH_WORKSPACE"


class ResearchStoreLocationError(SystemExit):
    """A research-store path was refused. Exit code 2, message names the rule, never data."""

    code = 2

    def __init__(self, message: str):
        super().__init__(2)
        self.message = message

    def __str__(self) -> str:
        return self.message


def workspace_root() -> pathlib.Path:
    override = os.environ.get(WORKSPACE_ENV, "").strip()
    if override:
        return pathlib.Path(override)
    return pathlib.Path.home() / "Documents" / "marketlens"


def default_store_dir() -> pathlib.Path:
    return workspace_root() / STORE_DIR_NAME


def full_store_path() -> pathlib.Path:
    return default_store_dir() / STORE_FILE


def sample_store_path() -> pathlib.Path:
    return default_store_dir() / SAMPLE_DIR / SAMPLE_FILE


def reports_dir() -> pathlib.Path:
    return default_store_dir() / REPORTS_DIR


def secrets_dir() -> pathlib.Path:
    return workspace_root() / SECRETS_DIR_NAME


def _parts(path) -> list:
    real = os.path.realpath(os.path.abspath(str(path)))
    return [p.lower() for p in pathlib.PurePath(os.path.normcase(real)).parts]


def is_research_store_path(path) -> bool:
    """True if any component of `path` is `_research_store` (case-insensitive). Never opens it."""
    if not path:
        return False
    return STORE_DIR_NAME in _parts(path)


def git_worktree_of(path) -> Optional[pathlib.Path]:
    """The enclosing git working tree (a folder holding `.git`), or None. Metadata only."""
    current = pathlib.Path(os.path.realpath(os.path.abspath(str(path))))
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def carries_research_store_marker(path, chunk_size: int = 1 << 20) -> bool:
    """
    True if the file's bytes contain the research-store marker (the marker value or the
    marker table's schema text). A byte scan: the file is never opened as a database,
    so this is safe on any file, including a non-SQLite one.
    """
    patterns = MARKER_BYTE_PATTERNS
    keep = max(len(p) for p in patterns) - 1
    tail = b""
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                return False
            window = tail + chunk
            if any(p in window for p in patterns):
                return True
            tail = window[-keep:] if keep else b""


def guard_store_path(path, *, purpose: str = "open") -> pathlib.Path:
    """
    Refuse a research-store location that could leak:

    * inside a git working tree (a `git add -A` could commit it);
    * a protected path (the production databases, capture, ledger, recovery);
    * not a `.db` file name.
    """
    if not path:
        raise ResearchStoreLocationError("research store: no path given")
    candidate = pathlib.Path(os.path.abspath(str(path)))
    if protected_paths.is_protected(str(candidate)):
        raise ResearchStoreLocationError(
            f"research store: refused to {purpose} a protected path "
            f"(category {protected_paths.protected_category(str(candidate))})")
    if candidate.suffix.lower() != ".db":
        raise ResearchStoreLocationError(f"research store: refused to {purpose} a non-.db path")
    worktree = git_worktree_of(candidate.parent if not candidate.exists() else candidate)
    if worktree is not None:
        raise ResearchStoreLocationError(
            f"research store: refused to {purpose} a store inside a git working tree")
    return candidate
