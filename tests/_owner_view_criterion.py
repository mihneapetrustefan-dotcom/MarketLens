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
"""

import re

OWNER_VIEW_SCRIPTS = frozenset({"build_owner_dashboard.py"})

_WRITE_SQL = re.compile(
    r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|REPLACE\s+INTO|"
    r"DROP\s+(?:TABLE|INDEX|VIEW|TRIGGER)|ALTER\s+TABLE|"
    r"CREATE\s+(?:TEMP\w*\s+|UNIQUE\s+)?(?:TABLE|INDEX|VIEW|TRIGGER)|ATTACH\s+(?:DATABASE\s+)?['\"?]|VACUUM\b)",
    re.I)
_OTHER_OPENERS = ("sqlite3.connect(", "open_pipeline_db(", "connect_read_only(", "set_authorizer(None")
_STAGE_WRITE_IMPORT = re.compile(
    r"^\s*(?:from|import)\s+(?:scripts\b|src\.(?:outcomes|attribution|memory|features|modeling|signals|"
    r"research|events|fusion|impact|data_access|execution|paper|portfolio|backtest|experiments|"
    r"autoresearch|challengers|adaptive)\b)", re.M)


def reasons_against(body):
    """Every condition `body` breaks (empty: it meets the criterion)."""
    reasons = []
    if "DenylistReader(" not in body:
        reasons.append("does not open the database through DenylistReader")
    for opener in _OTHER_OPENERS:
        if opener in body:
            reasons.append(f"opens or unguards a database with {opener}")
    if "apply=True" in body:
        reasons.append("says apply=True")
    match = _WRITE_SQL.search(body)
    if match:
        reasons.append(f"carries a SQL write ({match.group(0).strip()})")
    match = _STAGE_WRITE_IMPORT.search(body)
    if match:
        reasons.append(f"imports a stage write path ({match.group(0).strip()})")
    return reasons


def is_owner_view_read_only(name, body):
    """True only for a listed owner-view script whose source meets every condition."""
    return name in OWNER_VIEW_SCRIPTS and not reasons_against(body)
