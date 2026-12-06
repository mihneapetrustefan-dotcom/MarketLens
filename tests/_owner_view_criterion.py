"""
The structural criterion for the local owner view (M08 Part B, owner decision P7).

The three section-52 leakage guards (tests/outcomes/test_leakage.py,
tests/attribution/test_engine_and_leakage.py,
tests/memory/test_patterns_and_leakage.py) allow no script outside its own
stage to name the outcome, error-attribution or memory tables, except the
read-only reports they list. P7 adds `scripts/build_owner_dashboard.py` to
those lists, but only while ALL of these hold for its source:

  * it opens the database only through `DenylistReader` (the path guard,
    `mode=ro`, `query_only`, the authorizer that denies writes, pragmas and
    protected tables and columns);
  * it never opens a database any other way (`sqlite3.connect`,
    `open_pipeline_db`, `connect_read_only`) and never removes the authorizer;
  * it never says `apply=True`;
  * it carries no SQL write statement;
  * it imports no stage write path (a stage script, or a package whose code
    writes stage tables).

A name on the list is not enough: a script with that name that breaks any
condition is still an offender (tested with planted scripts in
tests/safety/test_m08_part_b.py).

B9 review (F3): the text checks are joined by checks on the parsed source, which
spacing, aliases, keyword unpacking, quoted table names or dynamic imports cannot
dodge:

  * a source that does not parse fails (fail closed);
  * it must call `DenylistReader(...)`;
  * no call of an opener or of a code loader, by any spelling (`connect`,
    `open_pipeline_db`, `connect_read_only`, `set_authorizer`, `executescript`,
    `backup`, `import_module`, `run_path`, `run_module`, `SourceFileLoader`; the
    builtins `exec`, `eval`, `compile`, `__import__`), and no import of those names;
  * no `apply` keyword other than False or None, and no "apply" key in a dict
    literal (keyword unpacking);
  * imports: the standard library, plus only the repository modules in
    `ALLOWED_REPOSITORY_IMPORTS` (an allowlist, so a new import needs a reviewed
    change here);
  * a file loaded by path (`spec_from_file_location`) must name a file in
    `ALLOWED_PATH_LOADS`.
"""

import ast
import os
import re
import sys

OWNER_VIEW_SCRIPTS = frozenset({"build_owner_dashboard.py"})

#: The repository modules an owner-view script may import (each read-only for it).
ALLOWED_REPOSITORY_IMPORTS = frozenset({
    "src.dashboard", "src.pipeline.db_publication", "src.safety.protected_content",
    "src.safety.public_exposure", "src.safety.denylist_reader", "src.safety.protected_paths",
})
#: The files an owner-view script may load by path.
ALLOWED_PATH_LOADS = frozenset({"run_health_summary.py"})

_WRITE_SQL = re.compile(
    r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE\s+(?:OR\s+\w+\s+)?[\w.\"`\[\]]+\s+SET|DELETE\s+FROM|"
    r"REPLACE\s+INTO|DROP\s+(?:TABLE|INDEX|VIEW|TRIGGER)|ALTER\s+TABLE|"
    r"CREATE\s+(?:TEMP\w*\s+|UNIQUE\s+|VIRTUAL\s+)?(?:TABLE|INDEX|VIEW|TRIGGER)|"
    r"ATTACH\s+(?:DATABASE\s+)?['\"?]|DETACH\s+\w|REINDEX\b|VACUUM\b)",
    re.I)
_OTHER_OPENERS = re.compile(
    r"sqlite3\s*\.\s*connect\s*\(|\bopen_pipeline_db\s*\(|\bconnect_read_only\s*\(|set_authorizer\s*\(\s*None")
_APPLY_TEXT = re.compile(r"\bapply\s*=\s*True\b|[\"']apply[\"']\s*:\s*True\b")
_STAGE_WRITE_IMPORT = re.compile(
    r"^\s*(?:from|import)\s+(?:scripts\b|src\.(?:outcomes|attribution|memory|features|modeling|signals|"
    r"research|events|fusion|impact|data_access|execution|paper|portfolio|backtest|experiments|"
    r"autoresearch|challengers|adaptive)\b)", re.M)

#: Called as a name or an attribute.
_FORBIDDEN_CALLS = frozenset({"connect", "open_pipeline_db", "connect_read_only", "set_authorizer",
                              "executescript", "backup", "import_module", "run_path", "run_module",
                              "SourceFileLoader"})
#: Called as a bare name only (`re.compile` is fine; `compile(...)` is not).
_FORBIDDEN_BUILTINS = frozenset({"exec", "eval", "compile", "__import__"})


def _call_name(func):
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return None


def _import_allowed(module):
    stdlib = getattr(sys, "stdlib_module_names", None)
    if module in ALLOWED_REPOSITORY_IMPORTS:
        return True
    return stdlib is not None and module.split(".")[0] in stdlib


def _parsed_reasons(body):
    """The conditions broken, read from the parsed source (B9 review F3)."""
    try:
        tree = ast.parse(body)
    except SyntaxError as exc:
        return [f"does not parse ({exc.msg})"]
    reasons = []
    builds_reader = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if not _import_allowed(alias.name):
                    reasons.append(f"imports {alias.name} (not on the allowlist)")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            # `from src.safety import protected_content` imports the module src.safety.protected_content.
            if node.level or not (_import_allowed(module) or all(
                    f"{module}.{alias.name}" in ALLOWED_REPOSITORY_IMPORTS for alias in node.names)):
                reasons.append(f"imports from {'.' * node.level}{module} (not on the allowlist)")
            for alias in node.names:
                if alias.name in _FORBIDDEN_CALLS or alias.name in _FORBIDDEN_BUILTINS:
                    reasons.append(f"imports {alias.name}")
        elif isinstance(node, ast.Dict):
            if any(isinstance(k, ast.Constant) and k.value == "apply" for k in node.keys):
                reasons.append("carries an 'apply' key (keyword unpacking)")
        elif isinstance(node, ast.Call):
            name = _call_name(node.func)
            if name == "DenylistReader":
                builds_reader = True
            if name in _FORBIDDEN_CALLS or (isinstance(node.func, ast.Name) and name in _FORBIDDEN_BUILTINS):
                reasons.append(f"calls {name}()")
            for keyword in node.keywords:
                if keyword.arg == "apply" and not (isinstance(keyword.value, ast.Constant)
                                                   and keyword.value.value in (False, None)):
                    reasons.append("passes an apply mode")
            if name == "spec_from_file_location":
                names = {os.path.basename(c.value) for c in ast.walk(node)
                         if isinstance(c, ast.Constant) and isinstance(c.value, str)}
                if not names & ALLOWED_PATH_LOADS:
                    reasons.append("loads code by path from a file not on the allowlist")
    if not builds_reader:
        reasons.append("never calls DenylistReader(...)")
    return reasons


def reasons_against(body):
    """Every condition `body` breaks (empty: it meets the criterion)."""
    reasons = []
    if "DenylistReader(" not in body:
        reasons.append("does not open the database through DenylistReader")
    for match in _OTHER_OPENERS.finditer(body):
        reasons.append(f"opens or unguards a database with {match.group(0)}")
    if _APPLY_TEXT.search(body):
        reasons.append("says apply=True")
    match = _WRITE_SQL.search(body)
    if match:
        reasons.append(f"carries a SQL write ({match.group(0).strip()})")
    match = _STAGE_WRITE_IMPORT.search(body)
    if match:
        reasons.append(f"imports a stage write path ({match.group(0).strip()})")
    reasons.extend(_parsed_reasons(body))
    return reasons


def is_owner_view_read_only(name, body):
    """True only for a listed owner-view script whose source meets every condition."""
    return name in OWNER_VIEW_SCRIPTS and not reasons_against(body)
