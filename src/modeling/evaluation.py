"""
src/modeling/evaluation.py
----------------------------------
The unified evaluation contract (`eval-contract-v1`): task-appropriate
metrics, valid baselines, and uncertainty that respects dependence.

THE CONTRACT
----------------
1. ONE POPULATION. Every model and every baseline in a comparison is
   scored on exactly the same test observations. A model that abstains
   on rows with a missing feature while a constant baseline answers all
   of them is not being compared with that baseline; it is being
   compared on an easier set. Eligibility is decided once, before any
   model is fitted, and every scorer receives the same rows.

2. THE TASK DECIDES THE METRICS AND THE BASELINES.
   Regression (a return):       MAE, RMSE, bias, out-of-sample R-squared
                                against the training mean, error
                                quantiles. Baselines: zero, the training
                                mean, the training median.
   Classification (a direction): Brier score, log loss, ROC-AUC (only
                                when both classes are present in enough
                                number), precision, recall, balanced
                                accuracy, calibration. Baselines: the
                                training base rate, a coin, the majority
                                class.
   A majority-class indicator is not a regression baseline: its "error"
   against a return is the distance between a return and the number 1.

3. UNCERTAINTY IS CLUSTERED, AND ABSENT WHEN IT CANNOT BE HONEST.
   Event observations are not independent: several fall on the same
   instrument and on the same days. Confidence intervals come from a
   bootstrap over CLUSTERS, with a fixed seed. Below a minimum number of
   clusters no interval is reported -- a missing interval is a statement,
   a narrow one from five clusters is a fabrication.

4. A MODEL IS COMPARED BY PAIRED LOSS. The quantity of interest is
   (baseline loss - model loss) on the same rows, and its clustered
   interval. A point estimate that favours the model while that interval
   contains zero has not shown the model to be better.

Nothing here fits a model, reads a database, or decides to deploy.
"""

from __future__ import annotations

import math
import random
import statistics
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

EVALUATION_CONTRACT_VERSION = "eval-contract-v1"

TASK_REGRESSION = "regression"
TASK_CLASSIFICATION = "classification"

#: Below this many clusters no bootstrap interval is reported.
MIN_CLUSTERS_FOR_INTERVAL = 20
#: ROC-AUC needs both classes, and enough of the rarer one to mean something.
MIN_PER_CLASS_FOR_AUC = 10
#: Probabilities are clipped this far from 0 and 1 before a logarithm.
LOG_LOSS_CLIP = 1e-6
DEFAULT_BOOTSTRAP = 1000


# ======================================================================
# Regression
# ======================================================================

def _quantile(values: Sequence[float], q: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    position = q * (len(ordered) - 1)
    low, high = int(math.floor(position)), int(math.ceil(position))
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def regression_metrics(actual: Sequence[float], predicted: Sequence[float],
                       reference_mean: Optional[float] = None) -> Dict[str, Any]:
    """
    Error of a return forecast. `reference_mean` is the TRAINING mean; the
    out-of-sample R-squared is measured against predicting it, not against
    the test set's own mean (which no forecaster could have known).
    """
    if len(actual) != len(predicted):
        raise ValueError("actual and predicted differ in length")
    n = len(actual)
    if n == 0:
        return {"n": 0}
    errors = [p - a for a, p in zip(actual, predicted)]
    absolute = [abs(e) for e in errors]
    out: Dict[str, Any] = {
        "n": n,
        "mae": statistics.fmean(absolute),
        "rmse": math.sqrt(statistics.fmean(e * e for e in errors)),
        "bias": statistics.fmean(errors),                 # mean(predicted - actual)
        "median_abs_error": _quantile(absolute, 0.5),
        "p90_abs_error": _quantile(absolute, 0.9),
        "max_abs_error": max(absolute),
        "mean_actual": statistics.fmean(actual),
        "mean_predicted": statistics.fmean(predicted),
    }
    if reference_mean is not None:
        reference_sse = sum((a - reference_mean) ** 2 for a in actual)
        if reference_sse > 0:
            out["r2_oos"] = 1.0 - sum(e * e for e in errors) / reference_sse
    decided = [(a, p) for a, p in zip(actual, predicted) if a != 0 and p != 0]
    if decided:
        out["sign_agreement"] = sum(1 for a, p in decided if (a > 0) == (p > 0)) / len(decided)
        out["sign_agreement_n"] = len(decided)
    return out


# ======================================================================
# Classification
# ======================================================================

def roc_auc(outcomes: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    """
    Area under the ROC curve by ranks (ties share their mean rank). None
    when either class has fewer than MIN_PER_CLASS_FOR_AUC members.
    """
    positives = sum(1 for y in outcomes if y == 1)
    negatives = len(outcomes) - positives
    if positives < MIN_PER_CLASS_FOR_AUC or negatives < MIN_PER_CLASS_FOR_AUC:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    index = 0
    while index < len(order):
        tail = index
        while tail + 1 < len(order) and scores[order[tail + 1]] == scores[order[index]]:
            tail += 1
        mean_rank = (index + tail) / 2.0 + 1.0
        for position in range(index, tail + 1):
            ranks[order[position]] = mean_rank
        index = tail + 1
    positive_rank_sum = sum(rank for rank, y in zip(ranks, outcomes) if y == 1)
    return (positive_rank_sum - positives * (positives + 1) / 2.0) / (positives * negatives)


def calibration_table(outcomes: Sequence[int], probabilities: Sequence[float],
                      bins: int = 5) -> Dict[str, Any]:
    """Stated probability against observed frequency, and the expected calibration error."""
    table, total_gap = [], 0.0
    for index in range(bins):
        low, high = index / bins, (index + 1) / bins
        members = [(p, y) for p, y in zip(probabilities, outcomes)
                   if low <= p < high or (index == bins - 1 and p == 1.0)]
        row: Dict[str, Any] = {"low": low, "high": high, "n": len(members)}
        if members:
            row["mean_probability"] = statistics.fmean(p for p, _ in members)
            row["observed_frequency"] = statistics.fmean(y for _, y in members)
            total_gap += abs(row["mean_probability"] - row["observed_frequency"]) * len(members)
        table.append(row)
    return {"bins": table,
            "expected_calibration_error": total_gap / len(outcomes) if outcomes else None}


def classification_metrics(outcomes: Sequence[int], probabilities: Sequence[float]) -> Dict[str, Any]:
    """
    Quality of a probability of "up". `outcomes` are 0/1; `probabilities`
    are P(up). The class decision is taken at one half.
    """
    if len(outcomes) != len(probabilities):
        raise ValueError("outcomes and probabilities differ in length")
    n = len(outcomes)
    if n == 0:
        return {"n": 0}
    clipped = [min(1.0 - LOG_LOSS_CLIP, max(LOG_LOSS_CLIP, p)) for p in probabilities]
    positives = sum(outcomes)
    predicted = [1 if p > 0.5 else 0 for p in probabilities]
    true_positive = sum(1 for y, c in zip(outcomes, predicted) if y == 1 and c == 1)
    true_negative = sum(1 for y, c in zip(outcomes, predicted) if y == 0 and c == 0)
    predicted_positive = sum(predicted)
    out: Dict[str, Any] = {
        "n": n,
        "base_rate": positives / n,
        "brier": statistics.fmean((p - y) ** 2 for p, y in zip(probabilities, outcomes)),
        "log_loss": -statistics.fmean(y * math.log(p) + (1 - y) * math.log(1 - p)
                                      for p, y in zip(clipped, outcomes)),
        "accuracy": (true_positive + true_negative) / n,
        "predicted_positive_rate": predicted_positive / n,
    }
    # Each of these is undefined, not zero, when its denominator is empty.
    if predicted_positive:
        out["precision"] = true_positive / predicted_positive
    if positives:
        out["recall"] = true_positive / positives
    if positives and positives < n:
        out["balanced_accuracy"] = 0.5 * (true_positive / positives + true_negative / (n - positives))
    auc = roc_auc(outcomes, probabilities)
    if auc is not None:
        out["roc_auc"] = auc
    else:
        out["roc_auc_note"] = (f"not computed: fewer than {MIN_PER_CLASS_FOR_AUC} observations in "
                               f"one class ({positives} up, {n - positives} down)")
    out["calibration"] = calibration_table(outcomes, probabilities)
    return out


# ======================================================================
# Per-observation losses (what a paired comparison is made of)
# ======================================================================

def absolute_errors(actual: Sequence[float], predicted: Sequence[float]) -> List[float]:
    return [abs(p - a) for a, p in zip(actual, predicted)]


def squared_errors(actual: Sequence[float], predicted: Sequence[float]) -> List[float]:
    return [(p - a) ** 2 for a, p in zip(actual, predicted)]


def brier_losses(outcomes: Sequence[int], probabilities: Sequence[float]) -> List[float]:
    return [(p - y) ** 2 for p, y in zip(probabilities, outcomes)]


# ======================================================================
# Clustered uncertainty
# ======================================================================

def cluster_bootstrap(values: Sequence[float], clusters: Sequence[Any],
                      statistic: Callable[[Sequence[float]], float] = statistics.fmean,
                      resamples: int = DEFAULT_BOOTSTRAP, seed: int = 0,
                      level: float = 0.95) -> Dict[str, Any]:
    """
    A percentile interval for `statistic(values)` from resampling whole
    CLUSTERS with replacement. Deterministic for a given seed.

    Returns `{"estimate", "low", "high", "clusters", "level"}`, with `low`
    and `high` None (and a `note`) when there are too few clusters.
    """
    if len(values) != len(clusters):
        raise ValueError("values and clusters differ in length")
    out: Dict[str, Any] = {"estimate": statistic(values) if values else None,
                           "low": None, "high": None, "level": level}
    groups: Dict[Any, List[float]] = {}
    for value, cluster in zip(values, clusters):
        groups.setdefault(cluster, []).append(value)
    out["clusters"] = len(groups)
    if len(groups) < MIN_CLUSTERS_FOR_INTERVAL:
        out["note"] = (f"no interval: {len(groups)} clusters, fewer than the "
                       f"{MIN_CLUSTERS_FOR_INTERVAL} needed for a cluster bootstrap to mean anything")
        return out
    keys = sorted(groups, key=str)
    generator = random.Random(seed)
    draws = []
    for _ in range(resamples):
        sample: List[float] = []
        for _ in keys:
            sample.extend(groups[keys[generator.randrange(len(keys))]])
        draws.append(statistic(sample))
    draws.sort()
    tail = (1.0 - level) / 2.0
    out["low"], out["high"] = _quantile(draws, tail), _quantile(draws, 1.0 - tail)
    out["resamples"], out["seed"] = resamples, seed
    return out


def paired_improvement(model_losses: Sequence[float], baseline_losses: Sequence[float],
                       clusters: Sequence[Any], resamples: int = DEFAULT_BOOTSTRAP,
                       seed: int = 0, level: float = 0.95) -> Dict[str, Any]:
    """
    (baseline loss - model loss) on the SAME rows, with a clustered
    interval. Positive means the model is better. `shown_better` is True
    only when the whole interval is above zero, False when it is not, and
    None when no interval could be computed.
    """
    if len(model_losses) != len(baseline_losses):
        raise ValueError("the two models were not scored on the same rows")
    differences = [b - m for m, b in zip(model_losses, baseline_losses)]
    out = cluster_bootstrap(differences, clusters, resamples=resamples, seed=seed, level=level)
    out["mean_improvement"] = out.pop("estimate")
    out["shown_better"] = None if out["low"] is None else bool(out["low"] > 0)
    return out


# ======================================================================
# Financial usefulness (a diagnostic, never a backtest)
# ======================================================================

def directional_usefulness(positions: Sequence[int], returns: Sequence[Optional[float]],
                           order: Sequence[Any], clusters: Sequence[Any],
                           cost_bps: float = 20.0, slippage_bps: float = 10.0,
                           resamples: int = DEFAULT_BOOTSTRAP, seed: int = 0) -> Dict[str, Any]:
    """
    What following the sign of a forecast would have returned per event.

    `positions` are +1 / -1 / 0. `returns` are the realized return of each
    event over the measured interval (None where it does not exist; such
    events are left out and counted). One event is one round trip; costs
    are charged once per traded event:

        net = position * return - (cost_bps + slippage_bps) / 10,000

    THIS IS NOT A BACKTEST. Events overlap in time, nothing is sized, no
    capital constraint or borrow cost exists, and the interval may start
    at a price nobody could trade at. It answers one question: is there
    anything left after a stated cost, on average, with what uncertainty.
    """
    charge = (cost_bps + slippage_bps) / 10_000.0
    rows = [(o, p, r, c) for o, p, r, c in zip(order, positions, returns, clusters)
            if r is not None and p != 0]
    out: Dict[str, Any] = {
        "events": len(positions), "traded": len(rows),
        "not_traded_or_unmeasured": len(positions) - len(rows),
        "cost_bps": cost_bps, "slippage_bps": slippage_bps,
        "assumptions": "one round trip per event; equal weight; no sizing, capital or borrow model",
    }
    if not rows:
        return out
    rows.sort(key=lambda row: (row[0], str(row[3])))
    gross = [p * r for _, p, r, _ in rows]
    net = [g - charge for g in gross]
    out["mean_gross"] = statistics.fmean(gross)
    out["mean_net"] = statistics.fmean(net)
    out["hit_rate"] = sum(1 for g in gross if g > 0) / len(gross)
    out["total_net"] = sum(net)
    out["long_share"] = sum(1 for _, p, _, _ in rows if p > 0) / len(rows)
    if len(net) > 1:
        deviation = statistics.stdev(net)
        out["net_stdev"] = deviation
        if deviation > 0:
            out["net_mean_over_stdev"] = out["mean_net"] / deviation      # per event, not annualised
    running, peak, drawdown = 0.0, 0.0, 0.0
    for value in net:
        running += value
        peak = max(peak, running)
        drawdown = max(drawdown, peak - running)
    out["max_drawdown_of_cumulative_net"] = drawdown
    out["turnover_round_trips"] = len(rows)
    interval = cluster_bootstrap(net, [c for _, _, _, c in rows], resamples=resamples, seed=seed)
    out["mean_net_interval"] = {k: interval.get(k) for k in ("low", "high", "clusters", "note", "level")}
    return out
