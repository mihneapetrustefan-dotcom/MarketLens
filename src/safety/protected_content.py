"""
src/safety/protected_content.py
---------------------------------
M05 (P4): SQL predicates that keep the protected D20 study out of every
READ-ONLY report run on a copy of the real (published) database.

A copy of the published database contains rows that belong to the protected
D20 study: d20/d60 labels and windows, the predictor `market.return_60d`,
and the protected experiment `exp-d20-reversal-anchor-v2-protected`. A
report must not select, count, compare or print them. The exclusion happens
IN THE SQL (a WHERE predicate), so the rows are never read; filtering them
in Python after a SELECT would already have read them.

`exclusion_predicate(table, columns_of)` builds the predicate for one table
from the columns that table actually has, so one rule set covers every
table without a per-table list that could go stale:

  * windows / horizons      `window_name`, `horizon`, `window`, ...   NOT IN EXCLUDED_WINDOWS
  * horizon in days         `expected_return_horizon_days`, ...      NOT IN EXCLUDED_HORIZON_DAYS
  * features                `qualified_name`, `feature_name`         NOT IN EXCLUDED_FEATURES
  * labels                  `label_name` (and `name` on label tables) NOT LIKE 'd20.%' / 'd60.%'
  * experiments             `experiment_id` (and `name` on `experiments`) NOT LIKE '%d20%' / '%protected%'
  * rows derived from a model trained on a d20/d60 label: by `trained_model_id`, `prediction_id`,
    `evaluation_id`, `signal_id` and (`subject_kind`, `subject_id`) links
  * whole tables whose name marks them as protected (`protected_table`)

RULE VERSIONS (M06, owner decision O-M05-11b)
---------------------------------------------
`protected-content-exclusion-v1` is the M05 rule above, unchanged and still
selectable (`version=PROTECTED_CONTENT_VERSION_V1`).

`protected-content-exclusion-v2` (the default) adds:

  * the anchor-v2 labels tied to the protected predictor by
    `src/impact/label_readiness.py` (METHOD_VERSION, WINDOWS, FEATURE): the
    names `f"{w}.abnormal_return.{METHOD_VERSION}"` for every window `w`
    (`ANCHOR_LABEL_NAMES`), any label name ending in `.anchor-v2`, label rows
    whose `calculation` is `anchor-v2`, and any `label_version` `anchor-v2`;
  * experiments whose definition JSON (`dataset_json`, `protocol_json`,
    `baseline_params_json`, `candidate_params_json`) names a protected label,
    window or predictor -- parsed with SQLite's JSON functions (`json_tree`),
    not substring matching; a definition that is not valid JSON counts as
    protected (fail closed) -- and every row linked to such an experiment by
    `experiment_id`;
  * `exclude_derived=True` (explicit, default OFF): ALSO the models whose
    stored feature list (`feature_names_json`) contains a protected predictor
    -- every model trained before `feature-policy-v2` -- and every row derived
    from them (predictions, evaluations, signals and their contributions,
    outcomes, attributions, experiences, per-model cohorts), through the same
    links. Owner decision O-M05-10a keeps those derived rows ORDINARY for
    reporting, so no report sets the flag; it exists for a caller that needs
    the strict exclusion.

Nothing here opens a database: callers pass `columns_of(table) -> set`
(empty for a table that does not exist). Every value is a module constant;
no caller-supplied text reaches the SQL. v2 requires SQLite's JSON functions
(present in every supported Python); without them the query fails, closed.
"""

from __future__ import annotations

from typing import Callable, Iterable, List, Optional, Set

from src.impact.label_readiness import FEATURE as ANCHOR_FEATURE
from src.impact.label_readiness import METHOD_VERSION as ANCHOR_METHOD_VERSION
from src.impact.label_readiness import WINDOWS as ANCHOR_WINDOWS

PROTECTED_CONTENT_VERSION_V1 = "protected-content-exclusion-v1"
PROTECTED_CONTENT_VERSION_V2 = "protected-content-exclusion-v2"
PROTECTED_CONTENT_VERSIONS = (PROTECTED_CONTENT_VERSION_V1, PROTECTED_CONTENT_VERSION_V2)
#: The rule the M04-M06 reports apply (M06: v2). v1 stays selectable.
PROTECTED_CONTENT_VERSION = PROTECTED_CONTENT_VERSION_V2

#: Windows / horizons of the protected D20 study (as used by M04's reports).
EXCLUDED_WINDOWS = ("d20", "20d", "60d", "d60")
#: The same horizons expressed in days (signals store a number of days).
EXCLUDED_HORIZON_DAYS = (20, 60)
#: M06 (A, owner decision O-M05-10c): the predictors of the protected D20
#: study. ONE definition: the reports exclude them (EXCLUDED_FEATURES) and
#: `feature-policy-v2` (src/modeling/dataset.py) keeps them out of every model
#: trained by scripts/train_models.py.
PROTECTED_PREDICTORS = ("market.return_60d",)
#: Predictors of the protected D20 study.
EXCLUDED_FEATURES = PROTECTED_PREDICTORS
#: Label-name prefixes of the protected D20 study.
EXCLUDED_LABEL_PREFIXES = ("d20.", "d60.")
#: An experiment whose id or name contains one of these is protected.
PROTECTED_EXPERIMENT_MARKERS = ("d20", "protected")
#: A table whose name contains one of these exists only for the protected study.
PROTECTED_TABLE_MARKERS = ("d20", "d60", "protected")

#: v2: the anchor-v2 labels, derived from src/impact/label_readiness.py (line 284 builds
#: `f"{w}.abnormal_return.{METHOD_VERSION}" for w in WINDOWS`): d5.abnormal_return.anchor-v2 and
#: d20.abnormal_return.anchor-v2. `FEATURE` there is the protected predictor (asserted below).
ANCHOR_LABEL_NAMES = tuple(f"{window}.abnormal_return.{ANCHOR_METHOD_VERSION}" for window in ANCHOR_WINDOWS)
#: v2: any label name ending in this is an anchor-v2 label.
ANCHOR_LABEL_SUFFIX = "." + ANCHOR_METHOD_VERSION
#: v2: label rows computed by the anchor-v2 method carry this `calculation` / `label_version`.
ANCHOR_CALCULATION = ANCHOR_METHOD_VERSION
#: v2: the experiment definition columns parsed as JSON.
EXPERIMENT_JSON_COLUMNS = ("dataset_json", "protocol_json", "baseline_params_json", "candidate_params_json")
#: v2: a numeric JSON value 20 or 60 under a key containing one of these names a protected horizon.
JSON_HORIZON_KEY_MARKERS = ("horizon", "window")

if ANCHOR_FEATURE not in PROTECTED_PREDICTORS:          # pragma: no cover - a definition drift
    raise ImportError(f"label_readiness.FEATURE {ANCHOR_FEATURE!r} is not a protected predictor")

#: Tables that link a signal to the prediction/model it came from (M05 review F2).
SIGNAL_LINK_TABLES = ("signal_contributions", "signal_provenance")
#: Cohort aggregates keyed by a trained model id (`src/outcomes/analytics.py`: ("model", "trained_model_id")).
MODEL_COHORT_KIND = "model"

WINDOW_COLUMNS = ("window_name", "horizon", "window", "label_window", "horizon_label", "target_window")
HORIZON_DAYS_COLUMNS = ("expected_return_horizon_days", "horizon_days")
FEATURE_COLUMNS = ("qualified_name", "feature_name")

ColumnsOf = Callable[[str], Set[str]]


def _check(version: str, exclude_derived: bool) -> None:
    if version not in PROTECTED_CONTENT_VERSIONS:
        raise ValueError(f"unknown protected-content rule {version!r}; expected one of {PROTECTED_CONTENT_VERSIONS}")
    if exclude_derived and version != PROTECTED_CONTENT_VERSION_V2:
        raise ValueError("exclude_derived requires protected-content-exclusion-v2")


def protected_table(name: str) -> bool:
    """True for a table that exists only for the protected study (never read)."""
    lowered = (name or "").lower()
    return any(marker in lowered for marker in PROTECTED_TABLE_MARKERS)


def _quoted(values: Iterable) -> str:
    return ", ".join(repr(v) if isinstance(v, str) else str(int(v)) for v in values)


def _col(alias: str, column: str) -> str:
    return f"{alias}.{column}" if alias else column


def _lowered(values: Iterable[str]) -> str:
    return _quoted(v.lower() for v in values)


def _names_protected_label(expr: str) -> str:
    """v2: TRUE when the text `expr` is a protected label name (d20/d60 or anchor-v2); case-insensitive."""
    parts = [f"{expr} LIKE '{p}%'" for p in EXCLUDED_LABEL_PREFIXES]                 # LIKE ignores ASCII case
    parts += [f"lower({expr}) IN ({_lowered(ANCHOR_LABEL_NAMES)})", f"{expr} LIKE '%{ANCHOR_LABEL_SUFFIX}'"]
    return "(" + " OR ".join(parts) + ")"


def _text_is_protected(expr: str) -> str:
    """
    v2: TRUE when the text `expr` names a protected label, window, predictor or the
    anchor-v2 method itself (M06 review F5: case-insensitive; a bare 'anchor-v2').
    """
    low = f"lower({expr})"
    predictors = " OR ".join(f"instr({low}, {p.lower()!r}) > 0" for p in PROTECTED_PREDICTORS)
    return (f"({_names_protected_label(expr)} OR {low} IN ({_lowered(EXCLUDED_WINDOWS)}) OR {predictors} "
            f"OR instr({low}, {ANCHOR_LABEL_SUFFIX.lower()!r}) > 0 OR {low} = {ANCHOR_CALCULATION.lower()!r})")


def _json_names_protected(column_expr: str) -> str:
    """
    v2: TRUE when the JSON document in `column_expr` names a protected label,
    window or predictor anywhere (a text value or a key), or a protected
    horizon (20/60 under a `*horizon*` / `*window*` key). Parsed with
    `json_tree`; a document that is not valid JSON counts as protected.
    """
    doc = f"COALESCE({column_expr}, '{{}}')"
    # M06 review F5: the key OR the container path (array elements have integer keys:
    # {"horizons": [5, 20]} -> path '$.horizons').
    keys = " OR ".join(f"(COALESCE(j.path, '') || '.' || COALESCE(CAST(j.key AS TEXT), '')) LIKE '%{m}%'"
                       for m in JSON_HORIZON_KEY_MARKERS)
    return (f"(CASE WHEN json_valid({doc}) THEN EXISTS (SELECT 1 FROM json_tree("
            f"CASE WHEN json_valid({doc}) THEN {doc} ELSE '{{}}' END) AS j WHERE "
            f"(j.type = 'text' AND {_text_is_protected('j.atom')}) "
            f"OR (typeof(j.key) = 'text' AND {_text_is_protected('j.key')}) "
            f"OR (j.type IN ('integer', 'real') AND j.atom IN ({_quoted(EXCLUDED_HORIZON_DAYS)}) "
            f"AND ({keys}))) ELSE 1 END)")


def _json_list_contains(column_expr: str, values: Iterable[str]) -> str:
    """TRUE when the JSON list in `column_expr` contains one of `values`; not valid JSON counts as TRUE."""
    doc = f"COALESCE({column_expr}, '[]')"
    return (f"(CASE WHEN json_valid({doc}) THEN EXISTS (SELECT 1 FROM json_each("
            f"CASE WHEN json_valid({doc}) THEN {doc} ELSE '[]' END) AS e WHERE e.value IN ({_quoted(values)})) "
            f"ELSE 1 END)")


def protected_models_sql(columns_of: ColumnsOf, version: str = PROTECTED_CONTENT_VERSION,
                         exclude_derived: bool = False) -> Optional[str]:
    """
    SELECT of the protected trained models, or None: models whose label is a
    protected label (v1: d20/d60; v2: also anchor-v2) and, with
    `exclude_derived`, models whose stored feature list contains a protected
    predictor.
    """
    _check(version, exclude_derived)
    columns = columns_of("trained_models")
    if "label_name" not in columns:
        return None
    if version == PROTECTED_CONTENT_VERSION_V1:
        labels = " OR ".join(f"label_name LIKE '{p}%'" for p in EXCLUDED_LABEL_PREFIXES)
        return f"SELECT trained_model_id FROM trained_models WHERE {labels}"
    parts = [_names_protected_label("COALESCE(label_name, '')")]
    if "label_version" in columns:
        parts.append(f"COALESCE(label_version, '') = '{ANCHOR_CALCULATION}'")
    if exclude_derived:
        parts.append(_json_list_contains("feature_names_json", PROTECTED_PREDICTORS)
                     if "feature_names_json" in columns else "1=1")      # cannot be checked: fail closed
    return f"SELECT trained_model_id FROM trained_models WHERE {' OR '.join(parts)}"


def protected_predictions_sql(columns_of: ColumnsOf, version: str = PROTECTED_CONTENT_VERSION,
                              exclude_derived: bool = False) -> Optional[str]:
    models = protected_models_sql(columns_of, version, exclude_derived)
    if models is None or not {"prediction_id", "trained_model_id"} <= columns_of("predictions"):
        return None
    return f"SELECT prediction_id FROM predictions WHERE trained_model_id IN ({models})"


def protected_evaluations_sql(columns_of: ColumnsOf, version: str = PROTECTED_CONTENT_VERSION,
                              exclude_derived: bool = False) -> Optional[str]:
    models = protected_models_sql(columns_of, version, exclude_derived)
    if models is None or not {"evaluation_id", "trained_model_id"} <= columns_of("model_evaluations"):
        return None
    return f"SELECT evaluation_id FROM model_evaluations WHERE trained_model_id IN ({models})"


def protected_experiments_sql(columns_of: ColumnsOf, version: str = PROTECTED_CONTENT_VERSION) -> Optional[str]:
    """
    v2: SELECT of the protected experiments (id or name marked, or a
    definition JSON naming a protected label/window/predictor), or None.
    """
    _check(version, False)
    columns = columns_of("experiments")
    if "experiment_id" not in columns:
        return None
    parts = [f"COALESCE(experiment_id, '') LIKE '%{m}%'" for m in PROTECTED_EXPERIMENT_MARKERS]
    if "name" in columns:
        parts += [f"COALESCE(name, '') LIKE '%{m}%'" for m in PROTECTED_EXPERIMENT_MARKERS]
    if version == PROTECTED_CONTENT_VERSION_V2:
        parts += [_json_names_protected(c) for c in EXPERIMENT_JSON_COLUMNS if c in columns]
        if "label_version" in columns:
            parts.append(f"COALESCE(label_version, '') = '{ANCHOR_CALCULATION}'")
    return f"SELECT experiment_id FROM experiments WHERE {' OR '.join(parts)}"


def protected_signals_sql(columns_of: ColumnsOf, version: str = PROTECTED_CONTENT_VERSION,
                          exclude_derived: bool = False) -> Optional[str]:
    """Signals that carry a protected horizon or derive from a protected model/prediction."""
    columns = columns_of("signals")
    if "signal_id" not in columns:
        return None
    parts: List[str] = []
    for column in HORIZON_DAYS_COLUMNS:
        if column in columns:
            parts.append(f"{column} IN ({_quoted(EXCLUDED_HORIZON_DAYS)})")
    for column in WINDOW_COLUMNS:
        if column in columns:
            parts.append(f"{column} IN ({_quoted(EXCLUDED_WINDOWS)})")
    models = protected_models_sql(columns_of, version, exclude_derived)
    if models and "trained_model_id" in columns:
        parts.append(f"trained_model_id IN ({models})")
    predictions = protected_predictions_sql(columns_of, version, exclude_derived)
    if predictions and "prediction_id" in columns:
        parts.append(f"prediction_id IN ({predictions})")
    # M05 review F2: `signals` itself carries no model link; a signal derives
    # from a protected model through its contributions and its provenance.
    for link_table in SIGNAL_LINK_TABLES:
        link_columns = columns_of(link_table)
        if "signal_id" not in link_columns:
            continue
        via = []
        if models and "trained_model_id" in link_columns:
            via.append(f"trained_model_id IN ({models})")
        if predictions and "prediction_id" in link_columns:
            via.append(f"prediction_id IN ({predictions})")
        if via:
            parts.append(f"signal_id IN (SELECT signal_id FROM {link_table} WHERE {' OR '.join(via)})")
    if not parts:
        return None
    return f"SELECT signal_id FROM signals WHERE {' OR '.join(parts)}"


def exclusion_predicate(table: str, columns_of: ColumnsOf, alias: str = "", *,
                        version: str = PROTECTED_CONTENT_VERSION, exclude_derived: bool = False) -> str:
    """
    A SQL predicate (never empty; "1=1" when nothing applies) that is FALSE
    for every row of `table` belonging to the protected D20 study. Use it as
    `... WHERE <predicate>`; for a protected table it is "1=0".

    `version` selects the rule (default v2; v1 is M05's rule, unchanged).
    `exclude_derived=True` (v2 only, default off) also excludes the models
    whose stored feature list contains a protected predictor and every row
    derived from them (owner decision O-M05-10a: off for reporting).
    """
    _check(version, exclude_derived)
    v2 = version == PROTECTED_CONTENT_VERSION_V2
    if protected_table(table):
        return "1=0"
    columns = columns_of(table)
    clauses: List[str] = []
    for column in WINDOW_COLUMNS:
        if column in columns:
            clauses.append(f"COALESCE({_col(alias, column)}, '') NOT IN ({_quoted(EXCLUDED_WINDOWS)})")
    for column in HORIZON_DAYS_COLUMNS:
        if column in columns:
            clauses.append(f"COALESCE({_col(alias, column)}, -1) NOT IN ({_quoted(EXCLUDED_HORIZON_DAYS)})")
    for column in FEATURE_COLUMNS:
        if column in columns:
            clauses.append(f"COALESCE({_col(alias, column)}, '') NOT IN ({_quoted(EXCLUDED_FEATURES)})")
    is_label_table = "label" in table.lower()
    label_columns = ["label_name"] + (["name"] if is_label_table else [])
    for column in label_columns:
        if column in columns:
            clauses += [f"COALESCE({_col(alias, column)}, '') NOT LIKE '{p}%'" for p in EXCLUDED_LABEL_PREFIXES]
            if v2:
                clauses += [f"COALESCE({_col(alias, column)}, '') NOT IN ({_quoted(ANCHOR_LABEL_NAMES)})",
                            f"COALESCE({_col(alias, column)}, '') NOT LIKE '%{ANCHOR_LABEL_SUFFIX}'"]
    if v2 and is_label_table and "calculation" in columns:
        clauses.append(f"COALESCE({_col(alias, 'calculation')}, '') <> '{ANCHOR_CALCULATION}'")
    if v2 and "label_version" in columns:
        clauses.append(f"COALESCE({_col(alias, 'label_version')}, '') <> '{ANCHOR_CALCULATION}'")
    experiment_columns = ["experiment_id"] + (["name"] if table == "experiments" else [])
    for column in experiment_columns:
        if column in columns:
            clauses += [f"COALESCE({_col(alias, column)}, '') NOT LIKE '%{m}%'" for m in PROTECTED_EXPERIMENT_MARKERS]
    if v2 and table == "experiments":
        clauses += [f"NOT {_json_names_protected(_col(alias, c))}" for c in EXPERIMENT_JSON_COLUMNS if c in columns]
    elif v2 and "experiment_id" in columns:
        experiments = protected_experiments_sql(columns_of, version)
        if experiments:
            clauses.append(f"COALESCE({_col(alias, 'experiment_id')}, '') NOT IN ({experiments})")
    links = (("trained_model_id", "trained_models", protected_models_sql),
             ("prediction_id", "predictions", protected_predictions_sql),
             ("evaluation_id", "model_evaluations", protected_evaluations_sql),
             ("signal_id", "signals", protected_signals_sql))
    for column, owner, builder in links:
        if column in columns and table != owner:
            # M05 review F3: an `evaluation_id` is a MODEL evaluation id only in the
            # model_* tables (`signal_evaluations.evaluation_id` is another namespace).
            if column == "evaluation_id" and not table.startswith("model_"):
                continue
            subquery = builder(columns_of, version, exclude_derived)
            if subquery:
                clauses.append(f"COALESCE({_col(alias, column)}, '') NOT IN ({subquery})")
    if v2 and exclude_derived and table == "trained_models" and "trained_model_id" in columns:
        subquery = protected_models_sql(columns_of, version, exclude_derived)
        if subquery:
            clauses.append(f"COALESCE({_col(alias, 'trained_model_id')}, '') NOT IN ({subquery})")
    if {"cohort_kind", "cohort_value"} <= columns:
        # M05 review F2: per-model cohort aggregates of a protected model.
        models = protected_models_sql(columns_of, version, exclude_derived)
        if models:
            clauses.append(f"NOT ({_col(alias, 'cohort_kind')} = '{MODEL_COHORT_KIND}' AND "
                           f"{_col(alias, 'cohort_value')} IN ({models}))")
    if table == "signals":
        subquery = protected_signals_sql(columns_of, version, exclude_derived)
        if subquery:
            clauses.append(f"{_col(alias, 'signal_id')} NOT IN ({subquery})")
    if {"subject_kind", "subject_id"} <= columns:
        for kind, builder in (("prediction", protected_predictions_sql), ("signal", protected_signals_sql)):
            subquery = builder(columns_of, version, exclude_derived)
            if subquery:
                clauses.append(f"NOT ({_col(alias, 'subject_kind')} = '{kind}' AND "
                               f"{_col(alias, 'subject_id')} IN ({subquery}))")
    return " AND ".join(clauses) if clauses else "1=1"


def sqlite_columns_of(conn) -> ColumnsOf:
    """`columns_of` for a sqlite3 connection (cached; empty set for an absent table)."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}
    cache = {}

    def columns_of(table: str) -> Set[str]:
        if table not in cache:
            cache[table] = ({row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}
                            if table in tables else set())
        return cache[table]
    return columns_of
