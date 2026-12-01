"""
src/research/code_version.py
--------------------------------
The code a research, challenger, autoresearch or promotion record ran against
(Mission M04, WP-4, QB-126).

It used to be `git rev-parse --short HEAD` in four places, so a run on a
working tree with uncommitted changes recorded the clean commit it was NOT
running. Now a dirty tree is visible in every lineage record:

    <short sha>                       clean tree
    <short sha>+dirty.<12 hex>        tracked changes (staged or not); the
                                      digest is SHA-256 of `git diff HEAD`, so
                                      two different dirty states differ
    ""                                no git, or git failed (honest: unknown)

Only CODE is part of the digest (`CODE_PATHS`: `src/`, `scripts/`, the root
`*.py` and `requirements.txt`), with the protected locations explicitly
excluded -- never data, documents, archives or ledgers, and untracked files
never. `code_version_of(paths)` keys on the committed TREE of given paths, so a
consumer depending on a few modules (the incremental event studies) does not
change identity with every unrelated commit. Read-only git commands only;
never raises.
"""

from __future__ import annotations

import hashlib
import subprocess
from typing import Optional

DIRTY_MARKER = "+dirty."

#: M04 review (F6): what the dirty digest covers -- code only.
CODE_PATHS = ("src", "scripts", ":(glob)*.py", "requirements.txt")
EXCLUDED_PATHS = (":(exclude)data", ":(exclude)research/protected_tests", ":(exclude)docs",
                  ":(exclude)*.db", ":(exclude)*.sqlite", ":(exclude)*.sqlite3")


def _git(args, cwd: Optional[str]) -> Optional[str]:
    try:
        out = subprocess.run(["git", "--no-optional-locks", *args], capture_output=True, text=True,
                             timeout=10, cwd=cwd)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def code_version(cwd: Optional[str] = None) -> str:
    """See the module docstring. Best effort; an empty string means unknown."""
    head = _git(["rev-parse", "--short", "HEAD"], cwd)
    if not head or not head.strip():
        return ""
    sha = head.strip()
    diff = _git(["diff", "HEAD", "--no-ext-diff", "--binary", "--", *CODE_PATHS, *EXCLUDED_PATHS], cwd)
    if diff is None:
        return sha + DIRTY_MARKER + "unknown"
    if not diff:
        return sha
    return sha + DIRTY_MARKER + hashlib.sha256(diff.encode("utf-8", "surrogateescape")).hexdigest()[:12]


def code_version_of(paths, cwd: Optional[str] = None) -> str:
    """
    M04 review (F7): the version of the code at `paths` only: `tree:<12 hex>`
    over the committed object ids of each path (a directory's tree id
    changes only when something under it changes), plus the dirty marker and
    digest of uncommitted changes UNDER THOSE PATHS. "" when git is missing or
    a path is unknown to HEAD (callers then never reuse anything).
    """
    ids = []
    for path in paths:
        out = _git(["rev-parse", f"HEAD:{path}"], cwd)
        if not out or not out.strip():
            return ""
        ids.append(f"{path}={out.strip()}")
    version = "tree:" + hashlib.sha256("|".join(ids).encode("utf-8")).hexdigest()[:12]
    diff = _git(["diff", "HEAD", "--no-ext-diff", "--binary", "--", *paths], cwd)
    if diff is None:
        return version + DIRTY_MARKER + "unknown"
    if diff:
        version += DIRTY_MARKER + hashlib.sha256(diff.encode("utf-8", "surrogateescape")).hexdigest()[:12]
    return version


def is_known(version: Optional[str]) -> bool:
    """
    Whether a cache may be keyed on this version. The version is always PART of
    the key, so a changed (known) evaluator never reuses a result. An empty
    version (no git at all) only ever matches other runs that also had none --
    the pre-M04 behaviour for that case, stated rather than hidden. A dirty tree
    whose diff could not be read is refused outright.
    """
    return not str(version or "").endswith(DIRTY_MARKER + "unknown")
