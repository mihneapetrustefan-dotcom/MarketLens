"""
src/modeling/walk_forward.py
------------------------------------
Expanding-window walk-forward validation for EVENT data
(`walk-forward-v1`), under the unified evaluation contract.

WHY NOT `WalkForwardSplitter` (src/modeling/splits.py) AS IT STANDS
-----------------------------------------------------------------------
That splitter cuts the calendar into fixed month blocks (36 months of
training, 6 of test) and purges with ONE label horizon in calendar days.
Two things make it unusable for the scheduled dataset, which is why the
scheduled training never called it:

  * events are irregular and the history is months, not years: no fixed
    month grid yields even one fold;
  * a `dN` label spans N SESSIONS -- seven calendar days or eleven,
    depending on weekends and holidays -- so a single day count either
    under-purges or throws data away.

Its `purge`, `embargo` and `verify_no_temporal_overlap` helpers remain
correct for what they state and are untouched. This module replaces the
fold construction and the purge RULE:

FOLDS FOLLOW THE OBSERVATIONS
---------------------------------
Rows are ordered by information cutoff. The earliest
`initial_train_fraction` of them is the first training set; the rest is
cut into `n_folds` consecutive TEST blocks of equal row count. A block
boundary is a TIMESTAMP and never splits observations that share a
cutoff. Fold k trains on everything before block k (expanding) and tests
on block k. Given the same rows and configuration the folds are
identical; nothing is random.

FOUR EXCLUSIONS, EACH RECORDED PER ROW WITH ITS REASON
----------------------------------------------------------
  label_unresolved   the row's label was not yet KNOWN at the test
                     boundary. Each label carries its own resolution
                     time (the publication of its outcome close), so the
                     rule is exact rather than a day-count guess. A row
                     with no resolution time is excluded: it cannot be
                     shown to be clean.
  embargo            the row's cutoff lies within `embargo_days` before
                     the boundary.
  shared_information the row shares an event, report or article with a
                     test row. One article can produce observations on
                     several instruments; they are one piece of news.
  missing_features   the row lacks a feature the fold selected.

Overlap of a training label's outcome interval with a test row's is
excluded by the first rule (every training label resolves before the
first test cutoff); `verify_fold` re-derives all of it independently.

PREPROCESSING BELONGS TO THE TRAINING FOLD
----------------------------------------------
Which features a fold uses is decided from its TRAINING rows alone
(coverage, non-constant). Standardisation, the baselines' constants and
the regime thresholds are fitted on training rows alone. A test row can
change none of them.

ONE POPULATION
------------------
Within a fold every model and every baseline is scored on the same
eligible test rows. Nobody abstains.

WHAT A FOLD CANNOT DO SILENTLY
----------------------------------
A fold with too few training rows, test rows, training clusters, or
rows per feature is SKIPPED and recorded with its reason. It is not
quietly evaluated on whatever was left.
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Tuple

from src.domain.model_models import ModelFamily
from src.modeling import algorithms
from src.modeling import evaluation as ev

WALK_FORWARD_VERSION = "walk-forward-v1"

ROLE_TRAIN, ROLE_TEST, ROLE_EXCLUDED = "train", "test", "excluded"
REASON_UNRESOLVED = "label_unresolved"
REASON_EMBARGO = "embargo"
REASON_SHARED = "shared_information"
REASON_MISSING = "missing_features"

#: Effective sample (clusters) below which a pooled result is descriptive only.
MIN_EFFECTIVE_CLUSTERS = 30


@dataclass(frozen=True)
class WalkForwardConfig:
    n_folds: int = 5
    initial_train_fraction: float = 0.4
    embargo_days: float = 1.0
    min_train: int = 60
    min_test: int = 20
    min_train_clusters: int = 10
    min_rows_per_feature: float = 5.0
    min_feature_coverage: float = 0.6
    min_valid_folds: int = 3
    seed: int = 20261113
    bootstrap: int = 1000
    cost_bps: float = 20.0
    slippage_bps: float = 10.0
    regime_feature: str = "volatility.realized_20d"

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Row:
    """One training observation with everything the temporal rules need."""
    observation_id: str
    cutoff: datetime
    resolved_at: Optional[datetime]
    cluster_id: str
    label: float
    features: List[Optional[float]]
    groups: FrozenSet[str] = frozenset()
    #: Cluster for RETURN uncertainty (events of one day move together).
    day_cluster: Optional[str] = None
    #: A second realized return over a reachable interval, if one exists.
    aux_return: Optional[float] = None


@dataclass(frozen=True)
class ModelSpec:
    name: str
    task: str
    family: Optional[ModelFamily] = None
    hyperparameters: Tuple[Tuple[str, Any], ...] = ()
    is_baseline: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "task": self.task, "is_baseline": self.is_baseline,
                "family": self.family.value if self.family else None,
                "hyperparameters": dict(self.hyperparameters)}


REGRESSION_BASELINES = (
    ModelSpec("zero", ev.TASK_REGRESSION, is_baseline=True),
    ModelSpec("train_mean", ev.TASK_REGRESSION, is_baseline=True),
    ModelSpec("train_median", ev.TASK_REGRESSION, is_baseline=True),
)
CLASSIFICATION_BASELINES = (
    ModelSpec("base_rate", ev.TASK_CLASSIFICATION, is_baseline=True),
    ModelSpec("coin", ev.TASK_CLASSIFICATION, is_baseline=True),
    ModelSpec("majority_class", ev.TASK_CLASSIFICATION, is_baseline=True),
)

#: The scheduled specification first; the rest are pre-declared
#: challengers. Stronger shrinkage is the natural challenger when the
#: independent sample is small; the logistic model asks the direction
#: question of the same label. Every one is reported, and the bar a
#: challenger must clear is raised for the number of them (Bonferroni).
RIDGE_SCHEDULED = ModelSpec("ridge_a1", ev.TASK_REGRESSION, ModelFamily.RIDGE_REGRESSION,
                            (("alpha", 1.0),))
DEFAULT_MODELS: Tuple[ModelSpec, ...] = (
    RIDGE_SCHEDULED,
    ModelSpec("ridge_a10", ev.TASK_REGRESSION, ModelFamily.RIDGE_REGRESSION, (("alpha", 10.0),)),
    ModelSpec("ridge_a100", ev.TASK_REGRESSION, ModelFamily.RIDGE_REGRESSION, (("alpha", 100.0),)),
    ModelSpec("logistic_l2", ev.TASK_CLASSIFICATION, ModelFamily.LOGISTIC_REGRESSION,
              (("l2", 0.01), ("learning_rate", 0.1), ("iterations", 300), ("threshold", 0.0))),
)


def baselines_for(task: str) -> Tuple[ModelSpec, ...]:
    return REGRESSION_BASELINES if task == ev.TASK_REGRESSION else CLASSIFICATION_BASELINES


def primary_loss(task: str) -> str:
    return "mae" if task == ev.TASK_REGRESSION else "brier"


# ======================================================================
# Folds
# ======================================================================

@dataclass
class FoldPlan:
    index: int
    test_start: datetime
    test_end: Optional[datetime]            # exclusive; None = open-ended last block
    train_pool: List[int] = field(default_factory=list)
    test: List[int] = field(default_factory=list)


def ordered(rows: Sequence[Row]) -> List[Row]:
    return sorted(rows, key=lambda row: (row.cutoff, row.observation_id))


def plan_folds(rows: Sequence[Row], config: WalkForwardConfig) -> List[FoldPlan]:
    """
    Fold boundaries from the observations themselves. `rows` must be in
    `ordered` order. Deterministic.
    """
    n = len(rows)
    if n == 0 or config.n_folds < 1:
        return []
    first_test = int(n * config.initial_train_fraction)
    if first_test <= 0 or first_test >= n:
        return []
    block = (n - first_test) / float(config.n_folds)
    starts: List[int] = []
    for k in range(config.n_folds):
        position = first_test + int(round(k * block))
        # Never split observations that share a cutoff: move forward to the
        # first row of the next distinct cutoff.
        while 0 < position < n and rows[position].cutoff == rows[position - 1].cutoff:
            position += 1
        if position < n and (not starts or position > starts[-1]):
            starts.append(position)
    plans = []
    for k, start in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else n
        plans.append(FoldPlan(index=k + 1, test_start=rows[start].cutoff,
                              test_end=rows[end].cutoff if end < n else None,
                              train_pool=list(range(0, start)), test=list(range(start, end))))
    return plans


def select_features(rows: Sequence[Row], indices: Sequence[int], names: Sequence[str],
                    min_coverage: float) -> Tuple[List[int], Dict[str, str]]:
    """
    Which feature columns a fold uses, decided from TRAINING rows only:
    present on at least `min_coverage` of them, and not constant there.
    """
    kept, dropped = [], {}
    total = len(indices)
    for column, name in enumerate(names):
        values = [rows[i].features[column] for i in indices if rows[i].features[column] is not None]
        coverage = len(values) / total if total else 0.0
        if coverage < min_coverage:
            dropped[name] = f"training coverage {coverage:.2f} below {min_coverage:.2f}"
        elif len(set(values)) < 2:
            dropped[name] = "constant in the training rows"
        else:
            kept.append(column)
    return kept, dropped


def _complete(row: Row, columns: Sequence[int]) -> bool:
    return all(row.features[c] is not None for c in columns)


@dataclass
class Fold:
    index: int
    status: str                              # 'valid' | 'skipped'
    reason: str = ""
    test_start: Optional[datetime] = None
    test_end: Optional[datetime] = None
    train_start: Optional[datetime] = None
    train_end: Optional[datetime] = None
    train: List[int] = field(default_factory=list)
    test: List[int] = field(default_factory=list)
    exclusions: Dict[str, int] = field(default_factory=dict)
    features: List[str] = field(default_factory=list)
    dropped_features: Dict[str, str] = field(default_factory=dict)
    columns: List[int] = field(default_factory=list)
    train_clusters: int = 0
    test_clusters: int = 0
    metrics: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    parameters: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    violations: List[str] = field(default_factory=list)


def prepare_fold(rows: Sequence[Row], names: Sequence[str], plan: FoldPlan,
                 config: WalkForwardConfig, assignments: List[Tuple]) -> Fold:
    """Apply the exclusions, select features from training rows, check the minimums."""
    fold = Fold(index=plan.index, status="valid", test_start=plan.test_start, test_end=plan.test_end)
    exclusions = {REASON_UNRESOLVED: 0, REASON_EMBARGO: 0, REASON_SHARED: 0,
                  f"train_{REASON_MISSING}": 0, f"test_{REASON_MISSING}": 0}
    embargo_from = plan.test_start - timedelta(days=config.embargo_days)
    test_groups = set()
    for i in plan.test:
        test_groups |= rows[i].groups

    candidates = []
    for i in plan.train_pool:
        row = rows[i]
        if row.resolved_at is None or row.resolved_at >= plan.test_start:
            reason = REASON_UNRESOLVED
        elif config.embargo_days > 0 and row.cutoff > embargo_from:
            reason = REASON_EMBARGO
        elif row.groups & test_groups:
            reason = REASON_SHARED
        else:
            candidates.append(i)
            continue
        exclusions[reason] += 1
        assignments.append((plan.index, row.observation_id, ROLE_EXCLUDED, reason))

    fold.columns, fold.dropped_features = select_features(rows, candidates, names,
                                                          config.min_feature_coverage)
    fold.features = [names[c] for c in fold.columns]
    for i in candidates:
        if _complete(rows[i], fold.columns):
            fold.train.append(i)
        else:
            exclusions[f"train_{REASON_MISSING}"] += 1
            assignments.append((plan.index, rows[i].observation_id, ROLE_EXCLUDED, REASON_MISSING))
    for i in plan.test:
        if _complete(rows[i], fold.columns):
            fold.test.append(i)
        else:
            exclusions[f"test_{REASON_MISSING}"] += 1
            assignments.append((plan.index, rows[i].observation_id, ROLE_EXCLUDED, REASON_MISSING))
    fold.exclusions = exclusions
    fold.train_clusters = len({rows[i].cluster_id for i in fold.train})
    fold.test_clusters = len({rows[i].cluster_id for i in fold.test})
    if fold.train:
        fold.train_start, fold.train_end = rows[fold.train[0]].cutoff, rows[fold.train[-1]].cutoff

    problems = []
    if not fold.columns:
        problems.append("no feature is usable in the training rows")
    if len(fold.train) < config.min_train:
        problems.append(f"{len(fold.train)} training rows, need {config.min_train}")
    if len(fold.test) < config.min_test:
        problems.append(f"{len(fold.test)} test rows, need {config.min_test}")
    if fold.train_clusters < config.min_train_clusters:
        problems.append(f"{fold.train_clusters} training clusters, need {config.min_train_clusters}")
    if fold.columns and len(fold.train) < config.min_rows_per_feature * len(fold.columns):
        problems.append(f"{len(fold.train)} training rows for {len(fold.columns)} features: fewer "
                        f"than {config.min_rows_per_feature:g} rows per feature")
    if problems:
        fold.status, fold.reason = "skipped", "; ".join(problems)
    role_train = ROLE_TRAIN if fold.status == "valid" else ROLE_EXCLUDED
    role_test = ROLE_TEST if fold.status == "valid" else ROLE_EXCLUDED
    skipped = "" if fold.status == "valid" else "fold_skipped"
    for i in fold.train:
        assignments.append((plan.index, rows[i].observation_id, role_train, skipped))
    for i in fold.test:
        assignments.append((plan.index, rows[i].observation_id, role_test, skipped))
    return fold


def verify_fold(rows: Sequence[Row], fold: Fold, config: WalkForwardConfig) -> List[str]:
    """
    Independent re-derivation of every temporal rule for one fold. Shares
    no code with `prepare_fold`: it reads only the final train and test
    lists. Empty means clean.
    """
    violations: List[str] = []
    if not fold.train or not fold.test:
        return violations
    earliest_test = min(rows[i].cutoff for i in fold.test)
    test_groups = set()
    for i in fold.test:
        test_groups |= rows[i].groups
        if rows[i].cutoff < fold.test_start or (fold.test_end is not None
                                                and rows[i].cutoff >= fold.test_end):
            violations.append(f"{rows[i].observation_id}: test row outside its window")
    for i in fold.train:
        row = rows[i]
        if row.cutoff >= earliest_test:
            violations.append(f"{row.observation_id}: training cutoff at or after the earliest test cutoff")
        if row.resolved_at is None:
            violations.append(f"{row.observation_id}: training label has no resolution time")
        elif row.resolved_at >= earliest_test:
            violations.append(f"{row.observation_id}: training label resolves inside the test period")
        if config.embargo_days > 0 and row.cutoff > earliest_test - timedelta(days=config.embargo_days):
            violations.append(f"{row.observation_id}: training row inside the embargo")
        if row.groups & test_groups:
            violations.append(f"{row.observation_id}: shares an event, report or article with a test row")
    return violations


# ======================================================================
# Fitting and scoring
# ======================================================================

def _matrix(rows: Sequence[Row], indices: Sequence[int], columns: Sequence[int]) -> List[List[float]]:
    return [[float(rows[i].features[c]) for c in columns] for i in indices]


def fit_and_predict(spec: ModelSpec, X_train, y_train, X_test) -> Tuple[List[float], Dict[str, Any]]:
    """
    Fit one specification on training rows and predict every test row.
    Returns (predictions, parameters). A regression predicts a return; a
    classification predicts P(up).
    """
    ups = [1 if y > 0 else 0 for y in y_train]
    if spec.is_baseline:
        if spec.name == "zero":
            value, parameters = 0.0, {"constant": 0.0}
        elif spec.name == "train_mean":
            value = statistics.fmean(y_train)
            parameters = {"constant": value}
        elif spec.name == "train_median":
            value = statistics.median(y_train)
            parameters = {"constant": value}
        elif spec.name == "base_rate":
            value = statistics.fmean(ups)
            parameters = {"probability": value}
        elif spec.name == "coin":
            value, parameters = 0.5, {"probability": 0.5}
        elif spec.name == "majority_class":
            value = 1.0 if sum(ups) * 2 >= len(ups) else 0.0
            parameters = {"probability": value}
        else:
            raise ValueError(f"unknown baseline {spec.name!r}")
        return [value] * len(X_test), parameters
    parameters = algorithms.fit(spec.family, X_train, y_train, **dict(spec.hyperparameters))
    predictions = algorithms.predict_batch(parameters, X_test)
    if any(p is None for p in predictions):
        raise RuntimeError(f"{spec.name} abstained on an eligible row "
                           f"({'singular' if parameters.get('singular') else 'unexpected'})")
    return [float(p) for p in predictions], parameters


def _score(task: str, actual: Sequence[float], predictions: Sequence[float],
           train_mean: Optional[float]) -> Dict[str, Any]:
    if task == ev.TASK_REGRESSION:
        return ev.regression_metrics(actual, predictions, reference_mean=train_mean)
    return ev.classification_metrics([1 if a > 0 else 0 for a in actual], predictions)


def _losses(task: str, actual: Sequence[float], predictions: Sequence[float]) -> List[float]:
    if task == ev.TASK_REGRESSION:
        return ev.absolute_errors(actual, predictions)
    return ev.brier_losses([1 if a > 0 else 0 for a in actual], predictions)


def _stable_seed(seed: int, *parts: str) -> int:
    digest = hashlib.sha256("|".join((str(seed),) + parts).encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


@dataclass
class WalkForwardResult:
    run_id: str
    dataset_digest: str
    config: WalkForwardConfig
    models: List[ModelSpec]
    feature_names: List[str]
    folds: List[Fold]
    assignments: List[Tuple]                 # (fold, observation_id, role, reason)
    predictions: List[Tuple]                 # (fold, observation_id, model, task, prediction, actual, cluster, cutoff)
    summary: Dict[str, Any]

    @property
    def valid_folds(self) -> List[Fold]:
        return [fold for fold in self.folds if fold.status == "valid"]


def dataset_digest(rows: Sequence[Row], names: Sequence[str]) -> str:
    digest = hashlib.sha256(json.dumps(list(names)).encode("utf-8"))
    for row in rows:
        digest.update(json.dumps([
            row.observation_id, row.cutoff.isoformat(),
            row.resolved_at.isoformat() if row.resolved_at else None, row.cluster_id,
            row.label, row.features, sorted(row.groups), row.day_cluster, row.aux_return,
        ]).encode("utf-8"))
    return digest.hexdigest()


def run(rows: Sequence[Row], feature_names: Sequence[str],
        config: Optional[WalkForwardConfig] = None,
        models: Sequence[ModelSpec] = DEFAULT_MODELS,
        versions: Optional[Dict[str, Any]] = None) -> WalkForwardResult:
    """Run the whole walk-forward evaluation. Pure: no database, no clock, no randomness."""
    config = config or WalkForwardConfig()
    rows = ordered(rows)
    names = list(feature_names)
    digest = dataset_digest(rows, names)
    specs = list(models)
    run_id = "wf-" + hashlib.sha256(json.dumps(
        [digest, config.as_dict(), [s.as_dict() for s in specs], WALK_FORWARD_VERSION,
         ev.EVALUATION_CONTRACT_VERSION, versions or {}], sort_keys=True, default=str
    ).encode("utf-8")).hexdigest()[:16]

    assignments: List[Tuple] = []
    predictions: List[Tuple] = []
    folds: List[Fold] = []
    tasks = sorted({spec.task for spec in specs})
    pooled: Dict[str, Dict[str, List[Any]]] = {}      # model -> lists
    regimes: Dict[int, str] = {}

    for plan in plan_folds(rows, config):
        fold = prepare_fold(rows, names, plan, config, assignments)
        folds.append(fold)
        if fold.status != "valid":
            continue
        fold.violations = verify_fold(rows, fold, config)
        if fold.violations:
            raise RuntimeError(f"fold {fold.index} is not temporally clean: {fold.violations[:3]}")

        X_train, X_test = _matrix(rows, fold.train, fold.columns), _matrix(rows, fold.test, fold.columns)
        y_train = [rows[i].label for i in fold.train]
        y_test = [rows[i].label for i in fold.test]
        train_mean = statistics.fmean(y_train)

        # Regime thresholds: terciles of one feature over the TRAINING rows.
        if config.regime_feature in names:
            column = names.index(config.regime_feature)
            train_values = sorted(rows[i].features[column] for i in fold.train
                                  if rows[i].features[column] is not None)
            if len(train_values) >= 3:
                low, high = (train_values[len(train_values) // 3],
                             train_values[(2 * len(train_values)) // 3])
                for i in fold.test:
                    value = rows[i].features[column]
                    if value is not None:
                        regimes[i] = "low" if value < low else ("high" if value >= high else "mid")

        for task in tasks:
            for spec in list(baselines_for(task)) + [s for s in specs if s.task == task]:
                predicted, parameters = fit_and_predict(spec, X_train, y_train, X_test)
                fold.metrics[spec.name] = _score(task, y_test, predicted, train_mean)
                fold.parameters[spec.name] = {
                    "digest": hashlib.sha256(json.dumps(parameters, sort_keys=True, default=str)
                                             .encode("utf-8")).hexdigest()[:16],
                    "n_train": len(y_train)}
                store = pooled.setdefault(spec.name, {"task": task, "actual": [], "predicted": [],
                                                      "index": [], "fold": [], "train_mean": []})
                store["actual"] += y_test
                store["predicted"] += predicted
                store["index"] += fold.test
                store["fold"] += [fold.index] * len(y_test)
                store["train_mean"] += [train_mean] * len(y_test)
                for i, value in zip(fold.test, predicted):
                    predictions.append((fold.index, rows[i].observation_id, spec.name, task, value,
                                        rows[i].label, rows[i].cluster_id, rows[i].cutoff.isoformat()))

    summary = summarise(rows, folds, pooled, specs, config, regimes)
    summary.update({"run_id": run_id, "dataset_digest": digest, "rows": len(rows),
                    "walk_forward_version": WALK_FORWARD_VERSION,
                    "evaluation_contract": ev.EVALUATION_CONTRACT_VERSION,
                    "versions": versions or {}, "config": config.as_dict(),
                    "models": [s.as_dict() for s in specs]})
    return WalkForwardResult(run_id, digest, config, specs, names, folds, assignments, predictions, summary)


def summarise(rows: Sequence[Row], folds: Sequence[Fold], pooled: Dict[str, Dict[str, List[Any]]],
              specs: Sequence[ModelSpec], config: WalkForwardConfig,
              regimes: Dict[int, str]) -> Dict[str, Any]:
    """Pooled out-of-sample metrics, paired comparisons, stability and a verdict per model."""
    valid = [fold for fold in folds if fold.status == "valid"]
    out: Dict[str, Any] = {
        "folds_planned": len(folds), "folds_valid": len(valid),
        "folds_skipped": [{"fold": f.index, "reason": f.reason} for f in folds if f.status != "valid"],
        "pooled": {}, "comparisons": {}, "stability": {}, "verdicts": {}, "usefulness": {},
    }
    if not valid:
        out["note"] = ("no fold met the minimum sizes: there is NO out-of-sample evidence for any "
                       "model in this run")
        return out

    for name, store in pooled.items():
        task, actual, predicted = store["task"], store["actual"], store["predicted"]
        metrics = _score(task, actual, predicted, None)
        if task == ev.TASK_REGRESSION:
            reference = sum((a - m) ** 2 for a, m in zip(actual, store["train_mean"]))
            if reference > 0:
                metrics["r2_oos"] = 1.0 - sum((p - a) ** 2 for a, p in zip(actual, predicted)) / reference
        metrics["clusters"] = len({rows[i].cluster_id for i in store["index"]})
        out["pooled"][name] = metrics

    for task in sorted({spec.task for spec in specs}):
        challengers = [spec for spec in specs if spec.task == task]
        if not challengers:
            continue
        # Bonferroni across the challengers of one task: K models each get
        # a chance to look good, so each must clear a higher bar.
        level = 1.0 - 0.05 / len(challengers)
        loss_name = primary_loss(task)
        for spec in challengers:
            store = pooled.get(spec.name)
            if store is None:
                continue
            clusters = [rows[i].cluster_id for i in store["index"]]
            model_losses = _losses(task, store["actual"], store["predicted"])
            comparisons, beats_all_point, shown_all = {}, True, True
            for baseline in baselines_for(task):
                base = pooled[baseline.name]
                result = ev.paired_improvement(
                    model_losses, _losses(task, base["actual"], base["predicted"]), clusters,
                    resamples=config.bootstrap,
                    seed=_stable_seed(config.seed, spec.name, baseline.name), level=level)
                result["loss"] = loss_name
                result["model_loss"] = statistics.fmean(model_losses)
                result["baseline_loss"] = result["model_loss"] + result["mean_improvement"]
                comparisons[baseline.name] = result
                beats_all_point = beats_all_point and result["mean_improvement"] > 0
                shown_all = shown_all and result["shown_better"] is True
            out["comparisons"][spec.name] = comparisons

            per_fold, folds_beating = [], 0
            for fold in valid:
                value = fold.metrics[spec.name].get(loss_name)
                per_fold.append(value)
                if all(value < fold.metrics[b.name].get(loss_name, float("inf")) for b in baselines_for(task)):
                    folds_beating += 1
            out["stability"][spec.name] = {
                "loss": loss_name, "per_fold": per_fold, "best": min(per_fold), "worst": max(per_fold),
                "stdev": statistics.stdev(per_fold) if len(per_fold) > 1 else None,
                "folds_beating_every_baseline": folds_beating, "folds": len(valid)}

            effective = out["pooled"][spec.name]["clusters"]
            reasons = []
            if len(valid) < config.min_valid_folds:
                reasons.append(f"{len(valid)} valid fold(s), need {config.min_valid_folds}")
            if effective < MIN_EFFECTIVE_CLUSTERS:
                reasons.append(f"effective sample {effective} clusters, need {MIN_EFFECTIVE_CLUSTERS}")
            if not beats_all_point:
                reasons.append("does not beat every baseline on the pooled out-of-sample loss")
            if not shown_all:
                reasons.append(f"improvement over a baseline is not shown at the {level:.4f} level "
                               f"(clustered, Bonferroni for {len(challengers)} model(s))")
            if folds_beating * 2 <= len(valid):
                reasons.append(f"beats every baseline in only {folds_beating} of {len(valid)} folds")
            out["verdicts"][spec.name] = {
                "qualified": not reasons, "reasons": reasons, "interval_level": level,
                "effective_sample_clusters": effective, "beats_all_baselines_point": beats_all_point}

            # Usefulness: follow the sign, on the label interval and, where
            # one exists, on an interval that could actually be entered.
            sign = (lambda p: 1 if p > 0 else (-1 if p < 0 else 0)) if task == ev.TASK_REGRESSION \
                else (lambda p: 1 if p > 0.5 else (-1 if p < 0.5 else 0))
            positions = [sign(p) for p in store["predicted"]]
            order = [rows[i].cutoff for i in store["index"]]
            day = [rows[i].day_cluster or rows[i].cluster_id for i in store["index"]]
            kwargs = dict(cost_bps=config.cost_bps, slippage_bps=config.slippage_bps,
                          resamples=config.bootstrap, seed=_stable_seed(config.seed, spec.name, "use"))
            block = {"label_interval": ev.directional_usefulness(
                positions, store["actual"], order, day, **kwargs)}
            block["label_interval"]["note"] = ("the label's own interval; for a point-in-time label it "
                                               "starts at the prior close, which could not be traded at")
            aux = [rows[i].aux_return for i in store["index"]]
            if any(value is not None for value in aux):
                block["reachable_interval"] = ev.directional_usefulness(positions, aux, order, day, **kwargs)
            by_regime = {}
            for regime in ("low", "mid", "high"):
                members = [k for k, i in enumerate(store["index"]) if regimes.get(i) == regime]
                if members:
                    by_regime[regime] = ev.directional_usefulness(
                        [positions[k] for k in members], [store["actual"][k] for k in members],
                        [order[k] for k in members], [day[k] for k in members], **kwargs)
            if by_regime:
                block["by_regime"] = {"feature": config.regime_feature,
                                      "thresholds": "training-fold terciles", "label_interval": by_regime}
            out["usefulness"][spec.name] = block
    return out


def fit_final(rows: Sequence[Row], feature_names: Sequence[str], spec: ModelSpec,
              config: WalkForwardConfig) -> Dict[str, Any]:
    """
    The model to DEPLOY: the same specification fitted on every row with a
    resolved label. Its out-of-sample evidence is the walk-forward result
    of that specification, not anything measured on these rows.
    """
    rows = ordered(rows)
    usable = [i for i, row in enumerate(rows) if row.resolved_at is not None]
    columns, dropped = select_features(rows, usable, feature_names, config.min_feature_coverage)
    train = [i for i in usable if _complete(rows[i], columns)]
    out: Dict[str, Any] = {"feature_names": [feature_names[c] for c in columns], "dropped": dropped,
                           "n_train": len(train), "parameters": None,
                           "train_clusters": len({rows[i].cluster_id for i in train})}
    if not columns or len(train) < 2:
        out["reason"] = "no usable feature or fewer than two complete rows"
        return out
    out["train_start"], out["train_end"] = rows[train[0]].cutoff, rows[train[-1]].cutoff
    out["latest_label_resolved_at"] = max(rows[i].resolved_at for i in train)
    out["observation_ids"] = [rows[i].observation_id for i in train]
    out["parameters"] = algorithms.fit(spec.family, _matrix(rows, train, columns),
                                       [rows[i].label for i in train], **dict(spec.hyperparameters))
    return out


def feature_ablation(rows: Sequence[Row], feature_names: Sequence[str],
                     config: Optional[WalkForwardConfig] = None,
                     spec: ModelSpec = RIDGE_SCHEDULED) -> Dict[str, Any]:
    """
    What each feature NAMESPACE contributes out of sample, measured the only
    way that means anything: refit without it, under the same walk-forward
    folds, and compare the loss on the SAME test rows.

    To keep the population identical across variants, only rows complete on
    EVERY feature are used (so dropping a namespace cannot change who is
    eligible). For each namespace the result is

        loss(without the namespace) - loss(with everything)

    per test row, with a clustered interval: positive means the namespace
    helps. With no valid fold the answer is that nothing can be said.
    """
    config = config or WalkForwardConfig()
    names = list(feature_names)
    complete = [row for row in ordered(rows) if all(value is not None for value in row.features)]
    out: Dict[str, Any] = {"model": spec.name, "rows_complete_case": len(complete),
                           "rows_dropped_incomplete": len(rows) - len(complete), "namespaces": {}}
    full = run(complete, names, config, models=(spec,))
    out["folds_valid"] = full.summary["folds_valid"]
    if not full.summary["folds_valid"]:
        out["note"] = "no valid fold: feature contributions cannot be measured"
        return out

    def losses(result) -> Dict[Tuple[int, str], float]:
        return {(fold, observation_id): abs(prediction - actual)
                for fold, observation_id, model, _task, prediction, actual, _c, _t in result.predictions
                if model == spec.name}

    cluster_of = {row.observation_id: row.cluster_id for row in complete}
    reference = losses(full)
    out["loss_with_all_features"] = statistics.fmean(reference.values())
    for namespace in sorted({name.split(".")[0] for name in names}):
        keep = [index for index, name in enumerate(names) if name.split(".")[0] != namespace]
        if not keep:
            out["namespaces"][namespace] = {"note": "the only namespace: nothing to compare with"}
            continue
        reduced_rows = [Row(observation_id=row.observation_id, cutoff=row.cutoff,
                            resolved_at=row.resolved_at, cluster_id=row.cluster_id, label=row.label,
                            features=[row.features[index] for index in keep], groups=row.groups,
                            day_cluster=row.day_cluster, aux_return=row.aux_return) for row in complete]
        reduced = losses(run(reduced_rows, [names[index] for index in keep], config, models=(spec,)))
        shared = sorted(set(reference) & set(reduced))
        if not shared:
            out["namespaces"][namespace] = {"note": "no test row in common"}
            continue
        result = ev.paired_improvement(
            [reference[key] for key in shared], [reduced[key] for key in shared],
            [cluster_of[key[1]] for key in shared], resamples=config.bootstrap,
            seed=_stable_seed(config.seed, "ablation", namespace))
        out["namespaces"][namespace] = {
            "features_removed": [name for name in names if name.split(".")[0] == namespace],
            "loss_without": statistics.fmean(reduced[key] for key in shared),
            "contribution": result["mean_improvement"],        # > 0: the namespace helps
            "low": result["low"], "high": result["high"], "clusters": result["clusters"],
            "shown_to_help": result["shown_better"], "test_rows": len(shared)}
    return out
