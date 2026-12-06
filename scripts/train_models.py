"""
Trains and evaluates Phase 9 models on the research dataset assembled
by Phases 7 and 8, and persists the results with their mandatory
baseline comparisons.

VALIDATION IS WALK-FORWARD BY DEFAULT (2026-11-13)
------------------------------------------------------
The specification is evaluated on expanding-window folds built from the
observations themselves (src/modeling/walk_forward.py): a training row is
kept only if its label was KNOWN before the fold's first test cutoff, an
embargo and a shared-report purge are applied, preprocessing is fitted on
training rows only, and the model and every baseline are scored on the
same eligible test rows. The model that is persisted is then fitted on
every row with a resolved label; its evaluation is the pooled
out-of-sample record of the folds. A run in which no fold meets the
minimum sizes persists a model that is explicitly NOT judged
(`beats_all_baselines` NULL), never a qualified one.

`--validation single` keeps the earlier single chronological split,
described below, for comparison with earlier runs.

`--label-version pit-session-v1` (opt-in) trains on the point-in-time
labels and feature policy. The default `v1` reads the legacy labels
exactly as before.

READ THIS BEFORE INTERPRETING ANY OUTPUT (single split)
-----------------------------------------------------------
On the current dataset this script produces a RESULT, not a FINDING.
The observations span roughly four weeks and come from a few hundred
instruments. WalkForwardSplitter's defaults need about 42 months of
history to build even one train/test cycle; there is nowhere near
that, so this script uses a SINGLE chronological split instead.

That is a deliberate, stated downgrade, not a silent one:

  - A single split cannot show whether performance is stable across
    market regimes. Walk-forward exists precisely to answer that, and
    it is not being answered here.
  - ModelEvaluation.MIN_EFFECTIVE_SAMPLE will very likely flag these
    evaluations as descriptive-only. That flag is persisted, not
    discarded.
  - Observations cluster by instrument, so the effective sample is far
    smaller than the row count. cluster_count is passed through so the
    engine's own warning about this fires.

The purpose of running it now is to prove the pipeline is wired
correctly end to end — data flows from features to labels to a fitted
model to an evaluated comparison. Whether the market is predictable is
a question this dataset cannot answer, and no number printed below
should be read as answering it.

THE SPLIT IS CHRONOLOGICAL, WITH AN EMBARGO
-----------------------------------------------
Train and test are separated by information_cutoff, never randomly:
a random split would let a model learn from observations dated after
the ones it is tested on, which is look-ahead by another name. An
embargo gap is applied between the two so that an observation whose
label resolves after the split boundary cannot appear in training —
the same purging logic walk-forward would apply, reduced to one
boundary.

FEATURES COME FROM BOTH PHASES, LABELS ONLY FROM PHASE 7
------------------------------------------------------------
research_features holds rows from Phase 7 (carried over from the
impact study) and Phase 8 (computed by the feature engine). Both are
used. Labels come from research_labels, which only Phase 7 writes.

Only observations with quality_level != 'invalid' are trained on.
Invalid rows are still counted and reported — they are excluded from
fitting, not hidden.

SAFETY
------
- Schema creation is CREATE TABLE IF NOT EXISTS.
- All research tables are read-only inputs.
- --dry-run trains and evaluates in memory, reporting everything,
  without writing.
- Re-running replaces this script's own rows rather than accumulating.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import statistics
import sys
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db
from src.data_access.model_schema import initialize_model_schema
from src.data_access.walk_forward_schema import persist_walk_forward
from src.domain.model_models import (
    BaselineComparison, EVALUATION_CONTRACT_VERSION, ModelEvaluation, ModelSpecification, ModelFamily,
    ModelStatus, PredictionTask, TrainedModel, TrainingWindow,
)
from src.marketdata.candle_availability import AVAILABILITY_RULE_VERSION
from src.modeling import dataset as training_dataset
from src.modeling import walk_forward as wf
from src.modeling.engine import ModelingEngine, primary_metric_name
from src.modeling.inference import save_predictions


#: Default label to model. d5 balances having enough post-event data
#: to resolve against not reaching so far forward that unrelated news
#: dominates the outcome.
DEFAULT_LABEL = "d5.abnormal_return"

#: Fraction of observations (chronologically earliest) used for
#: training. The rest, minus the embargo, become the test set.
TRAIN_FRACTION = 0.7

#: Gap between the last training observation and the first test one.
#: Must be at least as long as the label horizon, or a training label
#: resolves inside the test period.
EMBARGO_DAYS = 6.0


def load_dataset(conn: sqlite3.Connection, label_name: str, *,
                 exclude_protected_predictors: bool = False
                  ) -> Tuple[List[str], List[List[Optional[float]]], List[Optional[float]],
                             List[datetime], List[str], List[str], Counter]:
    """
    Build the design matrix.

    Returns (feature_names, X, Y, cutoffs, cluster_ids, observation_ids,
    quality_counts).
    Rows are ordered by information_cutoff, oldest first — the
    chronological split depends on that ordering.
    """
    observations = conn.execute("""
        SELECT observation_id, information_cutoff, event_cluster_id, quality_level
        FROM research_observations
        WHERE information_cutoff IS NOT NULL
        ORDER BY information_cutoff ASC
    """).fetchall()

    quality_counts = Counter(row[3] for row in observations)
    usable = [row for row in observations if row[3] != "invalid"]
    if not usable:
        return [], [], [], [], [], [], quality_counts

    observation_ids = [row[0] for row in usable]
    placeholders = ",".join("?" * len(observation_ids))

    # Only numeric features can enter a design matrix. Categorical
    # ones (event_type, ticker, exchange) are excluded rather than
    # silently encoded — an arbitrary integer encoding would imply an
    # ordering that does not exist.
    # M06 (A, feature-policy-v2): when asked (main() always asks), the protected
    # predictors are excluded in the SQL, so no new model ever uses them. The
    # frozen research scripts importing this function keep their recipe (review F2).
    not_protected, protected_params = (training_dataset._not_protected_sql("qualified_name")
                                       if exclude_protected_predictors else ("1=1", ()))
    feature_rows = conn.execute(f"""
        SELECT observation_id, qualified_name, value_json
        FROM research_features WHERE observation_id IN ({placeholders}) AND {not_protected}
    """, observation_ids + list(protected_params)).fetchall()

    by_observation: Dict[str, Dict[str, Optional[float]]] = defaultdict(dict)
    numeric_names = set()
    for observation_id, name, value_json in feature_rows:
        try:
            value = json.loads(value_json) if value_json else None
        except (ValueError, TypeError):
            value = None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue  # categorical or null — see comment above
        by_observation[observation_id][name] = float(value)
        numeric_names.add(name)

    label_rows = conn.execute(f"""
        SELECT observation_id, value_json FROM research_labels
        WHERE observation_id IN ({placeholders}) AND name = ?
    """, observation_ids + [label_name]).fetchall()
    labels: Dict[str, Optional[float]] = {}
    for observation_id, value_json in label_rows:
        try:
            value = json.loads(value_json) if value_json else None
        except (ValueError, TypeError):
            value = None
        labels[observation_id] = float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    feature_names = sorted(name for name in numeric_names
                           if not (exclude_protected_predictors
                                   and name in training_dataset.PROTECTED_PREDICTORS))
    X, Y, cutoffs, cluster_ids, row_observation_ids = [], [], [], [], []
    for observation_id, cutoff_str, cluster_id, _quality in usable:
        if observation_id not in labels or labels[observation_id] is None:
            continue  # no resolved label — cannot train or score on it
        row = [by_observation[observation_id].get(name) for name in feature_names]
        X.append(row)
        Y.append(labels[observation_id])
        cutoffs.append(datetime.fromisoformat(cutoff_str))
        cluster_ids.append(cluster_id or observation_id)
        row_observation_ids.append(observation_id)

    return feature_names, X, Y, cutoffs, cluster_ids, row_observation_ids, quality_counts


def chronological_split(cutoffs: Sequence[datetime], train_fraction: float,
                        embargo_days: float) -> Tuple[List[int], List[int], int]:
    """
    Split by time, not at random, with an embargo gap.

    Returns (train_indices, test_indices, embargoed_count). Rows whose
    cutoff falls inside the embargo window are dropped from BOTH sets —
    that is what an embargo is for.
    """
    if not cutoffs:
        return [], [], 0
    boundary_index = int(len(cutoffs) * train_fraction)
    if boundary_index <= 0 or boundary_index >= len(cutoffs):
        return list(range(len(cutoffs))), [], 0

    boundary = cutoffs[boundary_index]
    embargo_end = boundary + timedelta(days=embargo_days)

    train, test, embargoed = [], [], 0
    for index, cutoff in enumerate(cutoffs):
        if cutoff < boundary:
            train.append(index)
        elif embargo_days > 0 and cutoff <= embargo_end:
            # Strictly inside the embargo window. Guarded on
            # embargo_days > 0 so that a zero embargo drops nothing:
            # without the guard, `cutoff <= boundary` would still
            # exclude the row sitting exactly on the boundary.
            embargoed += 1
        else:
            test.append(index)
    return train, test, embargoed


def label_end_times(conn: sqlite3.Connection, label_name: str,
                    observation_ids: Sequence[str]) -> Dict[str, Optional[datetime]]:
    """
    When each observation's label became KNOWABLE.

    M04 (QB-088, evaluation-contract-v2): not the raw `research_labels.measured_at`
    (the START stamp of the label's end session, ~16 h before its close is
    published) but `dataset.legacy_label_resolution` -- the same allowance the
    walk-forward path uses, and never before the end session's close
    publication. The purge below then drops a training row whose label is
    still unknown at the first test cutoff, including an intraday one.
    """
    ends: Dict[str, Optional[datetime]] = {}
    for offset in range(0, len(observation_ids), 500):
        chunk = list(observation_ids[offset:offset + 500])
        rows = conn.execute(
            f"SELECT l.observation_id, l.measured_at, o.instrument_id FROM research_labels l "
            f"LEFT JOIN research_observations o ON o.observation_id = l.observation_id "
            f"WHERE l.name = ? AND l.observation_id IN ({','.join('?' * len(chunk))})",
            [label_name, *chunk]).fetchall()
        for observation_id, measured_at, instrument_id in rows:
            try:
                moment = datetime.fromisoformat(measured_at) if measured_at else None
            except (TypeError, ValueError):
                moment = None
            if moment is not None and moment.tzinfo is None:
                moment = moment.replace(tzinfo=timezone.utc)
            ends[observation_id] = training_dataset.legacy_label_resolution(moment, instrument_id)
    return ends


def _label_horizon_bound(label_name: str) -> Optional[timedelta]:
    """The longest plausible calendar span of a `dN.*` label: N sessions, weekends and holidays included."""
    match = re.match(r"^d(\d+)\.", label_name or "")
    if not match:
        return None
    return timedelta(days=int(match.group(1)) * 7.0 / 5.0 + 4)


def purge_label_overlap(train_idx: Sequence[int], test_idx: Sequence[int],
                        cutoffs: Sequence[datetime], label_ends: Sequence[Optional[datetime]],
                        label_name: str = "") -> Tuple[List[int], int]:
    """
    Drop every training row whose label was not fully resolved before the
    FIRST test cutoff. Returns (kept training indices, purged count).

    A label is the future return after its observation's cutoff. If that
    window reaches into the test period, the model is fitted on prices the
    test set is supposed to be the first to see. `label_ends[i]` is the end
    of row i's label window. A row whose end is unknown falls back to the
    longest plausible span of its `dN` horizon; if even that cannot be
    established, the row is purged -- it cannot be shown to be clean.
    """
    if not test_idx:
        return list(train_idx), 0
    first_test = min(cutoffs[index] for index in test_idx)
    bound = _label_horizon_bound(label_name)
    kept = []
    for index in train_idx:
        end = label_ends[index]
        if end is None and bound is not None:
            end = cutoffs[index] + bound
        if end is not None and end < first_test:
            kept.append(index)
    return kept, len(train_idx) - len(kept)


def persist(conn: sqlite3.Connection, model, evaluation) -> None:
    spec = model.specification
    conn.execute("""
        INSERT OR REPLACE INTO trained_models (
            trained_model_id, model_id, model_qualified_id, name, task, family,
            model_version, label_name, label_version, feature_set_id, feature_set_version,
            dataset_version, hyperparameters_json, parameters_json, feature_names_json,
            train_start, train_end, train_sample_size, train_cluster_count,
            status, training_notes_json, trained_at, evaluation_contract_version
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        model.trained_model_id, spec.model_id, spec.qualified_id, spec.name,
        spec.task.value, spec.family.value, spec.version, spec.label_name,
        spec.label_version, spec.feature_set_id, spec.feature_set_version,
        spec.dataset_version, json.dumps(spec.hyperparameters),
        json.dumps(model.parameters, default=str), json.dumps(model.feature_names),
        _iso(model.train_start), _iso(model.train_end), model.train_sample_size,
        model.train_cluster_count, model.status.value,
        json.dumps(model.training_notes), _iso(model.trained_at), EVALUATION_CONTRACT_VERSION,
    ))

    conn.execute("""
        INSERT OR REPLACE INTO model_evaluations (
            evaluation_id, trained_model_id, model_qualified_id, window_label,
            sample_size, cluster_count, effective_sample_size, small_sample,
            beats_all_baselines, abstention_rate, metrics_json, notes_json, evaluated_at,
            evaluation_contract_version
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        evaluation.evaluation_id, evaluation.trained_model_id, evaluation.model_qualified_id,
        evaluation.window_label, evaluation.sample_size, evaluation.cluster_count,
        evaluation.effective_sample_size, int(evaluation.small_sample),
        # Three states, not two. `beats_all_baselines` is
        # Optional[bool] and is None when no baseline comparison was
        # usable -- which is NOT losing to the baselines. `int(None)`
        # raised TypeError here, and `or 0` would have recorded a loss
        # that src/autoresearch/observations.py then reports as fact.
        # Same convention as src/modeling/promotion.py.
        None if evaluation.beats_all_baselines is None
        else int(evaluation.beats_all_baselines),
        evaluation.abstention_rate,
        json.dumps(evaluation.metrics), json.dumps(evaluation.notes), _iso(evaluation.evaluated_at),
        EVALUATION_CONTRACT_VERSION,
    ))

    conn.execute("DELETE FROM model_baseline_comparisons WHERE evaluation_id = ?",
                 (evaluation.evaluation_id,))
    for comparison in evaluation.baseline_comparisons:
        conn.execute("""
            INSERT OR REPLACE INTO model_baseline_comparisons
            (evaluation_id, baseline_name, metric_name, baseline_score, model_score)
            VALUES (?,?,?,?,?)
        """, (evaluation.evaluation_id, comparison.baseline_name, comparison.metric_name,
              comparison.baseline_score, comparison.model_score))


def persist_predictions(conn: sqlite3.Connection, predictions) -> int:
    """
    Store each prediction so a Phase 10 Signal can reference it by id.

    Delegates: `scripts/predict.py` writes the same rows for live
    scoring, and one INSERT shared between them is one definition of a
    prediction row.
    """
    return save_predictions(conn, predictions)


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


# ======================================================================
# Walk-forward validation (the scheduled default since 2026-11-13)
# ======================================================================

#: M04 (QB-096): the model identity version of each label definition. The
#: point-in-time specification gets its OWN version, so a legacy and a PIT
#: model never share a `qualified_id` (consumers group by it). Legacy keeps
#: "v1"; models already stored are never renamed.
MODEL_IDENTITY_VERSION = {training_dataset.LEGACY_LABEL_VERSION: "v1",
                          training_dataset.PIT_LABEL_VERSION: "pit-v1"}

#: M07 (4B, owner decision O-M06-13; supersedes D3 for model identities only):
#: the identity a model trained NOW gets. Every model this script trains follows
#: feature-policy-v2 (M06 A), so it never shares a `qualified_id` or a
#: fingerprint with a pre-policy model: "v1" -> "v1-fp2", "pit-v1" -> "pit-v1-fp2".
#: MODEL_IDENTITY_VERSION above stays the frozen record of the pre-policy
#: identities; models already stored are never renamed.
POLICY_MODEL_IDENTITY_VERSION = {label_version: training_dataset.policy_identity_version(version)
                                 for label_version, version in MODEL_IDENTITY_VERSION.items()}
#: M07 (4B): the feature-set version of every model trained under feature-policy-v2.
POLICY_FEATURE_SET_VERSION = training_dataset.policy_identity_version("v1")


def specification_for(family: str, label_name: str, label_version: str):
    """The model specification the pipeline deploys, and its walk-forward counterpart."""
    pit = label_version == training_dataset.PIT_LABEL_VERSION
    feature_set = "pit_numeric_v1" if pit else "all_numeric_v1"
    # M07 (4B): the feature-policy-v2 identity (see POLICY_MODEL_IDENTITY_VERSION).
    identity_version = POLICY_MODEL_IDENTITY_VERSION.get(
        label_version, training_dataset.policy_identity_version(label_version))
    if family == "logistic":
        spec = next(s for s in wf.DEFAULT_MODELS if s.name == "logistic_l2")
        return spec, ModelSpecification(
            model_id="logistic_direction",
            name="Logistic regression on direction of abnormal return",
            task=PredictionTask.DIRECTION, family=ModelFamily.LOGISTIC_REGRESSION, version=identity_version,
            label_name=label_name, label_version=label_version,
            feature_set_id=feature_set, feature_set_version=POLICY_FEATURE_SET_VERSION, dataset_version="v1",
            hyperparameters=dict(spec.hyperparameters))
    spec = wf.RIDGE_SCHEDULED
    return spec, ModelSpecification(
        model_id="ridge_abnormal_return", name="Ridge regression on abnormal return",
        task=PredictionTask.ABNORMAL_RETURN, family=ModelFamily.RIDGE_REGRESSION, version=identity_version,
        label_name=label_name, label_version=label_version,
        feature_set_id=feature_set, feature_set_version=POLICY_FEATURE_SET_VERSION, dataset_version="v1",
        hyperparameters=dict(spec.hyperparameters))


def walk_forward_evaluation(result, spec_name: str, model) -> ModelEvaluation:
    """
    The deployed model's evaluation: the POOLED out-of-sample record of its
    specification across the walk-forward folds.

    The gates a model must pass are written as comparisons it has to win,
    so the existing `beats_all_baselines` / `is_deployable` machinery (and
    everything that reads `model_baseline_comparisons`) enforces them
    without a second rulebook:

      * its pooled loss against each baseline's;
      * the LOWER bound of its clustered improvement over each baseline
        against zero -- a point estimate alone does not pass;
      * the share of folds in which it beat every baseline against one half;
      * the number of valid folds against the minimum.
    """
    summary = result.summary
    pooled = summary.get("pooled", {}).get(spec_name, {})
    evaluation = ModelEvaluation(
        evaluation_id=f"ev-{uuid.uuid4().hex[:16]}", trained_model_id=model.trained_model_id,
        model_qualified_id=model.specification.qualified_id,
        window_label=f"walk_forward:{result.run_id}",
        sample_size=int(pooled.get("n", 0)), cluster_count=pooled.get("clusters"),
        evaluated_at=datetime.now(timezone.utc))
    evaluation.metrics = {key: round(float(value), 6) for key, value in pooled.items()
                          if isinstance(value, (int, float)) and not isinstance(value, bool)}
    if not summary.get("folds_valid"):
        evaluation.notes.append(summary.get("note", "no valid walk-forward fold"))
        for skipped in summary.get("folds_skipped", []):
            evaluation.notes.append(f"fold {skipped['fold']} skipped: {skipped['reason']}")
        return evaluation

    evaluation.abstention_rate = 0.0
    for baseline, comparison in summary["comparisons"][spec_name].items():
        loss = comparison["loss"]
        evaluation.baseline_comparisons.append(BaselineComparison(
            baseline_name=f"wf:{baseline}", metric_name=loss,
            baseline_score=round(-comparison["baseline_loss"], 8),
            model_score=round(-comparison["model_loss"], 8)))
        if comparison["low"] is not None:
            evaluation.baseline_comparisons.append(BaselineComparison(
                baseline_name=f"wf:{baseline}", metric_name=f"{loss}_improvement_lower_bound",
                baseline_score=0.0, model_score=round(comparison["low"], 8)))
        else:
            evaluation.notes.append(f"vs {baseline}: {comparison.get('note', 'no interval')}")
    stability = summary["stability"][spec_name]
    evaluation.baseline_comparisons.append(BaselineComparison(
        baseline_name="wf:fold_majority", metric_name="share_of_folds_beating_every_baseline",
        baseline_score=0.5,
        model_score=round(stability["folds_beating_every_baseline"] / stability["folds"], 6)))
    evaluation.baseline_comparisons.append(BaselineComparison(
        baseline_name="wf:min_valid_folds", metric_name="valid_folds",
        baseline_score=result.config.min_valid_folds - 0.5, model_score=float(summary["folds_valid"])))
    verdict = summary["verdicts"][spec_name]
    evaluation.notes.append("walk-forward verdict: " + (
        "qualified" if verdict["qualified"] else "NOT qualified -- " + "; ".join(verdict["reasons"])))
    if evaluation.small_sample:
        evaluation.notes.append(
            f"effective sample {evaluation.effective_sample_size} is below "
            f"{ModelEvaluation.MIN_EFFECTIVE_SAMPLE} -- descriptive only")
    return evaluation


def deployed_column_differences(result, feature_names: Sequence[str],
                                 deployed: Sequence[str]) -> List[str]:
    """
    M04 (QB-101): one note per walk-forward fold whose feature columns differ
    from the deployed model's (which were selected on every row and were
    therefore never themselves evaluated out of sample).
    """
    notes = []
    deployed_set = set(deployed)
    for fold in getattr(result, "folds", []) or []:
        columns = getattr(fold, "columns", None)
        if columns is None or getattr(fold, "status", "valid") != "valid":
            continue
        fold_set = {feature_names[c] for c in columns if 0 <= c < len(feature_names)}
        if fold_set != deployed_set:
            added = sorted(deployed_set - fold_set)
            missing = sorted(fold_set - deployed_set)
            notes.append(f"deployed feature set differs from fold {getattr(fold, 'index', '?')}: "
                         f"+{added[:10]} -{missing[:10]}")
    return notes


def run_walk_forward(conn: sqlite3.Connection, args) -> int:
    """
    Walk-forward validation, then ONE model fitted for deployment.

    The deployed model is the same specification fitted on every row whose
    label is resolved. Its evidence is the pooled out-of-sample record of
    that specification across the folds -- never anything measured on rows
    it was fitted on. Fold predictions go to `walk_forward_predictions`;
    nothing is written to `predictions` here (live scoring is predict.py's,
    and it refuses rows inside the model's training window).
    """
    # M06 (A): every model this script trains follows feature-policy-v2.
    feature_names, rows, report = training_dataset.load_rows(conn, args.label, args.label_version,
                                                             exclude_protected_predictors=True)
    print(f"Eticheta modelata      : {args.label}  (versiune: {args.label_version})")
    print(f"Politica de caracteristici: {report['feature_policy']}")
    print(f"Politica de antrenare  : {report['training_feature_policy']} "
          f"(predictori protejati exclusi: {', '.join(report['protected_predictors_excluded'])})")
    print("Observatii pe calitate :")
    for level, count in sorted(report["observations_by_quality"].items(), key=lambda kv: -kv[1]):
        print(f"  {level:12s} {count:>6,}")
    print(f"Randuri utilizabile (cu eticheta rezolvata): {len(rows):,}")
    print(f"Caracteristici numerice: {len(feature_names)}")
    for reason, count in report.get("feature_exclusions", {}).items():
        print(f"  excluse: {count:>7,}  {reason}")
    if report.get("note"):
        print(f"  NOTA: {report['note']}")

    if len(rows) < 10:
        print("\nPREA PUTINE DATE: sub 10 randuri utilizabile. Nu antrenez nimic.")
        return 2

    config = wf.WalkForwardConfig(n_folds=args.folds, embargo_days=args.embargo_days,
                                  min_train=args.min_train, min_test=args.min_test,
                                  bootstrap=args.bootstrap)
    spec, specification = specification_for(args.family, args.label, args.label_version)
    versions = {"label_name": args.label, "label_version": args.label_version,
                "feature_policy": report["feature_policy"],
                "training_feature_policy": report["training_feature_policy"],
                "availability_rule": AVAILABILITY_RULE_VERSION,
                # M07 (4B, O-M06-13): the identity the deployed model gets.
                "model_identity_version": specification.version,
                "feature_set_version": specification.feature_set_version}
    result = wf.run(rows, feature_names, config, versions=versions)
    summary = result.summary

    print()
    print(f"Validare walk-forward  : {result.run_id}  ({summary['folds_valid']} din "
          f"{summary['folds_planned']} ferestre valide)")
    for fold in result.folds:
        if fold.status == "valid":
            print(f"  fereastra {fold.index}: antrenare {len(fold.train):>5,} / testare {len(fold.test):>5,}"
                  f"  excluse {sum(fold.exclusions.values()):>5,}  test de la {fold.test_start.date()}")
        else:
            print(f"  fereastra {fold.index}: SARITA - {fold.reason}")

    if summary["folds_valid"]:
        pooled = summary["pooled"][spec.name]
        loss = wf.primary_loss(spec.task)
        print()
        print("=== REZULTAT (in afara esantionului, toate ferestrele) ===")
        print(f"Model {spec.name}: {loss} = {pooled.get(loss):.6f} pe {pooled['n']:,} randuri, "
              f"{pooled['clusters']} clustere")
        print("Comparatii pe ACELEASI randuri (imbunatatire = pierdere baseline - pierdere model):")
        for baseline, comparison in summary["comparisons"][spec.name].items():
            interval = ("fara interval" if comparison["low"] is None
                        else f"[{comparison['low']:+.6f}, {comparison['high']:+.6f}]")
            print(f"  {baseline:16s} {comparison['mean_improvement']:+.6f}  {interval}")
        for name, verdict in summary["verdicts"].items():
            state = "CALIFICAT" if verdict["qualified"] else "necalificat"
            print(f"  verdict {name:14s} {state}" + ("" if verdict["qualified"]
                                                    else "  - " + "; ".join(verdict["reasons"])))
    else:
        print(f"\n{summary.get('note')}")

    final = wf.fit_final(rows, feature_names, spec, config)
    model = evaluation = None
    if final["parameters"] is not None:
        model = TrainedModel(
            trained_model_id=f"tm-{uuid.uuid4().hex[:16]}", specification=specification,
            parameters=final["parameters"], feature_names=final["feature_names"],
            train_start=final["train_start"], train_end=final["train_end"],
            train_sample_size=final["n_train"], train_cluster_count=final["train_clusters"],
            status=ModelStatus.EVALUATED, trained_at=datetime.now(timezone.utc))
        model.training_notes.append(
            f"fitted on every row with a resolved label; evaluated by walk-forward run {result.run_id}")
        model.training_notes.append(training_dataset.TRAINING_POLICY_NOTE)
        if final["parameters"].get("insufficient_data") or final["parameters"].get("singular"):
            model.training_notes.append("the final fit is degenerate: the model will abstain")
        evaluation = walk_forward_evaluation(result, spec.name, model)
        # M04 (QB-101): the deployed model's columns are selected on ALL rows,
        # each fold on its own; any difference is put on the record.
        evaluation.notes.extend(deployed_column_differences(result, feature_names, final["feature_names"]))
        print()
        print(f"Model final: {final['n_train']:,} randuri, {len(final['feature_names'])} caracteristici, "
              f"antrenat pana la {final['train_end'].isoformat()[:19]}")
        print(f"Bate TOATE baseline-urile (inclusiv pragurile de robustete): {evaluation.beats_all_baselines}")
        print(f"Rezumat onest: {evaluation.honest_summary()}")
    else:
        print(f"\nNiciun model final: {final.get('reason')}")

    if not args.apply:
        print("\nDRY RUN - nimic nu a fost scris. Adaugati --apply pentru a scrie.")
        return 0 if model is not None else 2

    if model is not None:
        persist(conn, model, evaluation)
    persist_walk_forward(conn, result, label_name=args.label, label_version=args.label_version,
                         feature_policy=report["feature_policy"], dataset_report=report,
                         trained_model_id=model.trained_model_id if model else None)
    conn.commit()
    print(f"\nSCRIS: rularea walk-forward {result.run_id}"
          + (f", model {model.trained_model_id}, evaluare {evaluation.evaluation_id}" if model else ""))
    return 0 if model is not None else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_db_arguments(parser)
    parser.add_argument("--label", default=DEFAULT_LABEL,
                        help=f"Label to model. Default {DEFAULT_LABEL}.")
    parser.add_argument("--train-fraction", type=float, default=TRAIN_FRACTION)
    parser.add_argument("--embargo-days", type=float, default=EMBARGO_DAYS)
    parser.add_argument("--family", choices=("ridge", "logistic"), default="ridge",
                        help=("Which specification to train. `ridge` predicts the "
                              "signed abnormal return; `logistic` predicts P(up) "
                              "from the SAME label, binarised at zero by the "
                              "fitter. They are different specifications, so a "
                              "signal carrying both has genuine corroboration "
                              "rather than one model refitted."))
    parser.add_argument("--validation", choices=("walk-forward", "single"), default="walk-forward",
                        help=("How the specification is evaluated. `walk-forward` (default): "
                              "expanding-window folds over the observations, exact label purge, "
                              "embargo, shared-report purge, one test population for the model "
                              "and every baseline. `single`: the previous one chronological "
                              "split, kept for comparison with earlier runs."))
    parser.add_argument("--label-version", choices=training_dataset.LABEL_VERSIONS,
                        default=training_dataset.LEGACY_LABEL_VERSION,
                        help=("`v1` (default): the legacy labels of research_labels, unchanged. "
                              "`pit-session-v1`: the point-in-time labels of pit_event_labels "
                              "with the point-in-time feature policy (opt-in)."))
    parser.add_argument("--folds", type=int, default=wf.WalkForwardConfig.n_folds)
    parser.add_argument("--min-train", type=int, default=wf.WalkForwardConfig.min_train)
    parser.add_argument("--min-test", type=int, default=wf.WalkForwardConfig.min_test)
    parser.add_argument("--bootstrap", type=int, default=wf.WalkForwardConfig.bootstrap,
                        help="Cluster-bootstrap resamples behind every interval (fixed seed).")
    parser.add_argument("--apply", action="store_true",
                        help="Actually write. Without this the script is a dry run.")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"EROARE: baza nu exista: {args.db}")
        return 1

    conn = resolve_db(args.db, apply=args.apply, allow_protected=allow_from_args(args), scratch=True)
    initialize_model_schema(conn)

    if args.validation == "walk-forward":
        try:
            return run_walk_forward(conn, args)
        finally:
            conn.close()
    if args.label_version != training_dataset.LEGACY_LABEL_VERSION:
        print("EROARE: etichetele point-in-time se evalueaza doar prin walk-forward "
              "(--validation walk-forward).")
        conn.close()
        return 1

    feature_names, X, Y, cutoffs, cluster_ids, row_observation_ids, quality_counts = load_dataset(
        conn, args.label, exclude_protected_predictors=True)        # M06 (A): feature-policy-v2

    print(f"Eticheta modelata      : {args.label}")
    print("Observatii pe calitate :")
    for level, count in quality_counts.most_common():
        print(f"  {level:12s} {count:>6,}")
    print(f"Randuri utilizabile (cu eticheta rezolvata): {len(X):,}")
    print(f"Caracteristici numerice: {len(feature_names)}")
    print(f"Politica de antrenare  : {training_dataset.TRAINING_FEATURE_POLICY} (predictori protejati exclusi: "
          f"{', '.join(training_dataset.PROTECTED_PREDICTORS)})")

    if len(X) < 10:
        print("\nPREA PUTINE DATE: sub 10 randuri utilizabile. Nu antrenez nimic.")
        conn.close()
        return 2

    train_idx, test_idx, embargoed = chronological_split(cutoffs, args.train_fraction, args.embargo_days)
    print()
    print(f"Impartire cronologica  : {len(train_idx):,} antrenare / {len(test_idx):,} testare")
    print(f"Sarite prin embargo    : {embargoed:,} (fereastra {args.embargo_days} zile)")
    print(f"Interval date          : {cutoffs[0].date()} -> {cutoffs[-1].date()} "
          f"({(cutoffs[-1] - cutoffs[0]).days} zile)")

    if not test_idx:
        print("\nSET DE TESTARE GOL dupa embargo. Nu pot evalua nimic onest.")
        conn.close()
        return 2

    # PURGE (2026-11-12). The embargo above is a fixed 6 calendar days, but
    # a d5 label spans five SESSIONS -- at least seven calendar days -- and
    # longer labels far more. A training row just before the boundary
    # therefore had a label measured from prices INSIDE the test period.
    # Each label's real end (`research_labels.measured_at`) is known, so the
    # rule is exact: a training row is kept only if its label was fully
    # resolved BEFORE the first test cutoff.
    ends = label_end_times(conn, args.label, row_observation_ids)
    train_idx, purged = purge_label_overlap(
        train_idx, test_idx, cutoffs,
        [ends.get(observation_id) for observation_id in row_observation_ids], args.label)
    print(f"Eliminate din antrenare (eticheta se rezolva in perioada de test): {purged:,}")
    if not train_idx:
        print("\nSET DE ANTRENARE GOL dupa eliminarea etichetelor suprapuse. Nu antrenez nimic.")
        conn.close()
        return 2

    X_train = [X[i] for i in train_idx]
    Y_train = [Y[i] for i in train_idx]
    X_test = [X[i] for i in test_idx]
    Y_test = [Y[i] for i in test_idx]
    train_clusters = len({cluster_ids[i] for i in train_idx})
    test_clusters = len({cluster_ids[i] for i in test_idx})
    print(f"Clustere (instrumente) : {train_clusters} antrenare / {test_clusters} testare")

    window = TrainingWindow(
        label="single_chronological_split",
        train_start=cutoffs[train_idx[0]], train_end=cutoffs[train_idx[-1]],
        test_start=cutoffs[test_idx[0]], test_end=cutoffs[test_idx[-1]],
        train_size=len(train_idx), test_size=len(test_idx),
        embargoed_count=embargoed,
    )

    if args.family == "logistic":
        # Same label, same features, same split. What differs is the
        # QUESTION: "how far will it move" versus "will it move up".
        # The fitter binarises at zero itself and stores the threshold,
        # so no new label is computed and nothing is derived from
        # information the abnormal return did not already carry.
        specification = ModelSpecification(
            model_id="logistic_direction",
            name="Logistic regression on direction of abnormal return",
            task=PredictionTask.DIRECTION,
            family=ModelFamily.LOGISTIC_REGRESSION,
            version=POLICY_MODEL_IDENTITY_VERSION[training_dataset.LEGACY_LABEL_VERSION],   # M07 (4B)
            label_name=args.label,
            feature_set_id="all_numeric_v1",
            feature_set_version=POLICY_FEATURE_SET_VERSION,                               # M07 (4B)
            dataset_version="v1",
            hyperparameters={"l2": 0.01, "learning_rate": 0.1,
                             "iterations": 300, "threshold": 0.0},
        )
    else:
        specification = ModelSpecification(
            model_id="ridge_abnormal_return",
            name="Ridge regression on abnormal return",
            task=PredictionTask.ABNORMAL_RETURN,
            family=ModelFamily.RIDGE_REGRESSION,
            version=POLICY_MODEL_IDENTITY_VERSION[training_dataset.LEGACY_LABEL_VERSION],   # M07 (4B)
            label_name=args.label,
            feature_set_id="all_numeric_v1",
            feature_set_version=POLICY_FEATURE_SET_VERSION,                               # M07 (4B)
            dataset_version="v1",
            hyperparameters={"alpha": 1.0},
        )

    engine = ModelingEngine()
    model, evaluation = engine.train_and_evaluate(
        specification, X_train, Y_train, X_test, Y_test,
        feature_names=feature_names, window=window, cluster_count=test_clusters,
        test_cluster_ids=[cluster_ids[i] for i in test_idx],
    )
    model.training_notes.append(training_dataset.TRAINING_POLICY_NOTE)

    # Predictions on the TEST set only. Training-set predictions are
    # in-sample and must never become signals — a signal derived from
    # a prediction the model was fitted on is not evidence of anything.
    test_observation_ids = [row_observation_ids[i] for i in test_idx]
    test_cutoffs = [cutoffs[i] for i in test_idx]
    predictions = engine.predict(model, X_test, test_observation_ids, test_cutoffs)
    abstentions = sum(1 for p in predictions if p.is_abstention)
    print(f"Predictii generate (doar set de testare): {len(predictions):,} "
          f"({abstentions} abtineri)")

    metric_name = primary_metric_name(specification.task)
    print()
    print("=== REZULTAT ===")
    print(f"Metrica principala ({metric_name}): {evaluation.metrics.get(metric_name)}")
    print(f"Toate metricile: {evaluation.metrics}")
    print(f"Rata de abtinere: {evaluation.abstention_rate}")
    print()
    print("Comparatii cu baseline-urile obligatorii:")
    for comparison in evaluation.baseline_comparisons:
        print(f"  {comparison.baseline_name:28s} baseline={comparison.baseline_score} "
              f"model={comparison.model_score}")
    print(f"Bate TOATE baseline-urile: {evaluation.beats_all_baselines}")
    print()
    print(f"Marime efectiva esantion: {evaluation.effective_sample_size} "
          f"(esantion mic: {evaluation.small_sample})")
    for note in model.training_notes:
        print(f"  NOTA MODEL: {note}")
    for note in evaluation.notes:
        print(f"  NOTA EVALUARE: {note}")

    print()
    print("INTERPRETARE: o singura impartire cronologica pe un interval de "
          f"{(cutoffs[-1] - cutoffs[0]).days} zile nu poate arata daca performanta "
          "e stabila intre regimuri de piata. Acest rezultat confirma ca lantul "
          "de date functioneaza cap-coada, nu ca piata e predictibila.")

    if not args.apply:
        print("\nDRY RUN — nimic nu a fost scris. Adaugati --apply pentru a scrie.")
        conn.close()
        return 0

    persist(conn, model, evaluation)
    written_predictions = persist_predictions(conn, predictions)
    conn.commit()
    conn.close()
    print(f"\nSCRIS: model {model.trained_model_id}, evaluare {evaluation.evaluation_id}, "
          f"{written_predictions:,} predictii")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        raise SystemExit(main())
