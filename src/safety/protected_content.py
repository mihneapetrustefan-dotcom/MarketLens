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

Nothing here opens a database: callers pass `columns_of(table) -> set`
(empty for a table that does not exist). Every value is a module constant;
no caller-supplied text reaches the SQL.
"""

from __future__ import annotations

from typing import Callable, Iterable, List, Optional, Set

PROTECTED_CONTENT_VERSION = "protected-content-exclusion-v1"

#: Windows / horizons of the protected D20 study (as used by M04's reports).
EXCLUDED_WINDOWS = ("d20", "20d", "60d", "d60")
#: The same horizons expressed in days (signals store a number of days).
EXCLUDED_HORIZON_DAYS = (20, 60)
#: Predictors of the protected D20 study.
EXCLUDED_FEATURES = ("market.return_60d",)
#: Label-name prefixes of the protected D20 study.
EXCLUDED_LABEL_PREFIXES = ("d20.", "d60.")
#: An experiment whose id or name contains one of these is protected.
PROTECTED_EXPERIMENT_MARKERS = ("d20", "protected")
#: A table whose name contains one of these exists only for the protected study.
PROTECTED_TABLE_MARKERS = ("d20", "d60", "protected")

#: Tables that link a signal to the prediction/model it came from (M05 review F2).
SIGNAL_LINK_TABLES = ("signal_contributions", "signal_provenance")
#: Cohort aggregates keyed by a trained model id (`src/outcomes/analytics.py`: ("model", "trained_model_id")).
MODEL_COHORT_KIND = "model"

WINDOW_COLUMNS = ("window_name", "horizon", "window", "label_window", "horizon_label", "target_window")
HORIZON_DAYS_COLUMNS = ("expected_return_horizon_days", "horizon_days")
FEATURE_COLUMNS = ("qualified_name", "feature_name")

ColumnsOf = Callable[[str], Set[str]]


def protected_table(name: str) -> bool:
    """True for a table that exists only for the protected study (never read)."""
    lowered = (name or "").lower()
    return any(marker in lowered for marker in PROTECTED_TABLE_MARKERS)


def _quoted(values: Iterable) -> str:
    return ", ".join(repr(v) if isinstance(v, str) else str(int(v)) for v in values)


def _col(alias: str, column: str) -> str:
    return f"{alias}.{column}" if alias else column


def protected_models_sql(columns_of: ColumnsOf) -> Optional[str]:
    """SELECT of the trained models whose label is a protected (d20/d60) label, or None."""
    if "label_name" not in columns_of("trained_models"):
        return None
    labels = " OR ".join(f"label_name LIKE '{p}%'" for p in EXCLUDED_LABEL_PREFIXES)
    return f"SELECT trained_model_id FROM trained_models WHERE {labels}"


def protected_predictions_sql(columns_of: ColumnsOf) -> Optional[str]:
    models = protected_models_sql(columns_of)
    if models is None or not {"prediction_id", "trained_model_id"} <= columns_of("predictions"):
        return None
    return f"SELECT prediction_id FROM predictions WHERE trained_model_id IN ({models})"


def protected_evaluations_sql(columns_of: ColumnsOf) -> Optional[str]:
    models = protected_models_sql(columns_of)
    if models is None or not {"evaluation_id", "trained_model_id"} <= columns_of("model_evaluations"):
        return None
    return f"SELECT evaluation_id FROM model_evaluations WHERE trained_model_id IN ({models})"


def protected_signals_sql(columns_of: ColumnsOf) -> Optional[str]:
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
    models = protected_models_sql(columns_of)
    if models and "trained_model_id" in columns:
        parts.append(f"trained_model_id IN ({models})")
    predictions = protected_predictions_sql(columns_of)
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


def exclusion_predicate(table: str, columns_of: ColumnsOf, alias: str = "") -> str:
    """
    A SQL predicate (never empty; "1=1" when nothing applies) that is FALSE
    for every row of `table` belonging to the protected D20 study. Use it as
    `... WHERE <predicate>`; for a protected table it is "1=0".
    """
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
    label_columns = ["label_name"] + (["name"] if "label" in table.lower() else [])
    for column in label_columns:
        if column in columns:
            clauses += [f"COALESCE({_col(alias, column)}, '') NOT LIKE '{p}%'" for p in EXCLUDED_LABEL_PREFIXES]
    experiment_columns = ["experiment_id"] + (["name"] if table == "experiments" else [])
    for column in experiment_columns:
        if column in columns:
            clauses += [f"COALESCE({_col(alias, column)}, '') NOT LIKE '%{m}%'" for m in PROTECTED_EXPERIMENT_MARKERS]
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
            subquery = builder(columns_of)
            if subquery:
                clauses.append(f"COALESCE({_col(alias, column)}, '') NOT IN ({subquery})")
    if {"cohort_kind", "cohort_value"} <= columns:
        # M05 review F2: per-model cohort aggregates of a protected model.
        models = protected_models_sql(columns_of)
        if models:
            clauses.append(f"NOT ({_col(alias, 'cohort_kind')} = '{MODEL_COHORT_KIND}' AND "
                           f"{_col(alias, 'cohort_value')} IN ({models}))")
    if table == "signals":
        subquery = protected_signals_sql(columns_of)
        if subquery:
            clauses.append(f"{_col(alias, 'signal_id')} NOT IN ({subquery})")
    if {"subject_kind", "subject_id"} <= columns:
        for kind, builder in (("prediction", protected_predictions_sql), ("signal", protected_signals_sql)):
            subquery = builder(columns_of)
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
