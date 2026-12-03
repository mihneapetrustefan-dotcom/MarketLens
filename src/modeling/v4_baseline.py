"""
src/modeling/v4_baseline.py
-------------------------------------
QUANT & MODELS -- corrected V4 baseline (2026-11-10).

The first baseline (src/modeling/first_baseline.py) re-run on the
remediated V4 artifact, with the `pit-session-v1` d1 target. Everything
that remains valid is REUSED, not re-implemented: the Observation type,
the weekly expanding walk-forward with per-row label purge, embargo and
shared-report/article relation purge (`build_folds`, `verify_fold`), the
fold constants, the L2 logistic hyperparameters, the majority-class
benchmark, every metric, and the day-clustered bootstrap with its seed.

WHAT CHANGES, AND WHY (each forced by the brief or by V4, none chosen
after seeing a result)
-----------------------------------------------------------------------
1. Target: `d1.abnormal_return` under `pit-session-v1` only, read from
   V4 with its own eligibility flag. The T7 anchor-v1 base
   reconstruction the first baseline needed no longer applies.
2. Label resolution time: each row's `instrument_outcome_available_at`
   from V4's label provenance (the R1 close + 15 min), replacing the
   first baseline's measured_at + 16 h.
3. Features: the eligibility MANIFEST below. The 14 non-protected
   recomputed candle features are now point-in-time verified and
   eligible; `event.novelty_365d` is now EXCLUDED because its
   re-performance found 22 wrong values (a feature-engine cache-key
   collision). `market.return_60d` is excluded and never read.
4. Two heavy-tailed volume LEVELS (baseline mean/std volume, up to
   ~2e8 shares) get the same fixed log1p transform the first baseline
   applied to counts. Parameter-free, so it cannot leak across folds.

The V4 database is opened `mode=ro` only. No signal, order, allocation
or position is produced.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.domain.model_models import ModelFamily
from src.modeling import algorithms
from src.modeling import first_baseline as fb

EXPERIMENT_ID = "quant-models-v4-corrected-baseline-2026-11-10"
EXPERIMENT_VERSION = "1"
EXPECTED_V4_SHA256 = "d5e485a62b4692edcfab2c66bcc0d66f1956de570020b6e9dc55206c8958f99a"
EXPECTED_V4_FINGERPRINT = "c4bfcf946779f9937b9fd12c54228efacb414df7b16c0179f1116a04050e49f0"

TARGET_LABEL = "d1.abnormal_return"
TARGET_VERSION = "pit-session-v1"
PROTECTED_FEATURE = "market.return_60d"

#: The feature-eligibility manifest. Decided BEFORE any model was fit,
#: from provenance and the point-in-time audits only.
MANIFEST: Tuple[Dict[str, str], ...] = tuple(
    [{"feature": f, "provenance": "recomputed_td29", "decision": "include",
      "reason": "TD-29 recomputed with point-in-time candle availability",
      "pit_validation": "V4 independent verifier: re-performed 0 mismatches, 0 post-cutoff inputs; "
                        "loader re-checks latest_input_close_available_at <= cutoff per row"}
     for f in ("market.return_1d", "market.return_5d", "market.return_20d", "market.distance_from_ma20",
               "market.drawdown_60d", "volatility.realized_5d", "volatility.realized_20d",
               "volatility.percentile_20d", "liquidity.relative_volume_20d", "liquidity.volume_zscore_20d",
               "technical.rsi_14", "volatility.pre_volatility", "liquidity.baseline_mean_volume",
               "liquidity.baseline_std_volume")]
    + [{"feature": PROTECTED_FEATURE, "provenance": "recomputed_td29 / withheld_protected_d20",
        "decision": "exclude", "reason": "protected D20 predictor (brief rule 4); values never read",
        "pit_validation": "not inspected"}]
    + [{"feature": f, "provenance": "copied_unaffected", "decision": "include",
        "reason": "copied from T7, not candle-derived", "pit_validation": v}
       for f, v in (("event.count_7d", "re-performed 1,129/1,129 from canonical first_reported_at <= cutoff"),
                    ("event.count_30d", "re-performed 1,129/1,129 from canonical first_reported_at <= cutoff"),
                    ("event.event_type", "1,129/1,129 equal to the earliest report's type at the cutoff"),
                    ("news.article_count_7d", "re-performed 1,129/1,129 by published_at <= cutoff "
                                              "(archive digests = T6A manifest); 78% backfilled, see report"),
                    ("news.source_diversity_7d", "re-performed 1,129/1,129 by published_at <= cutoff"),
                    ("sentiment.mean_7d", "re-performed 1,129/1,129 by published_at <= cutoff"),
                    ("sentiment.dispersion_7d", "re-performed 1,129/1,129 by published_at <= cutoff"))]
    + [{"feature": "event.novelty_365d", "provenance": "copied_unaffected", "decision": "exclude",
        "reason": "22 of 1,129 stored values wrong: FeatureEngine cache key omits the event type, so a "
                  "same-instrument same-instant event of another type received its sibling's value",
        "pit_validation": "re-performed: 1,107 match, 22 mismatch (all 22 explained by the collision)"}]
    + [{"feature": f, "provenance": "copied_unaffected", "decision": "exclude", "reason": r,
        "pit_validation": "point-in-time (static or definitional); excluded by the baseline methodology"}
       for f, r in (("event.category", "coarse function of event_type; redundant (first-baseline rule)"),
                    ("entity.ticker", "identifier"), ("entity.exchange_id", "identifier"),
                    ("entity.asset_class", "instrument-class proxy; constant 'stock' in the eligible population"))]
    + [{"feature": f, "provenance": "copied_known_defect", "decision": "exclude", "reason": r,
        "pit_validation": "not eligible (brief rule 3)"}
       for f, r in (("event.days_since_last", "TD-31"), ("event.independent_source_count", "TD-31"),
                    ("event.confidence", "TD-32"), ("event.quality_confidence", "TD-32"),
                    ("peer.relative_return_5d", "unavailable"), ("peer.dispersion_5d", "unavailable"))]
)

INCLUDED = tuple(m["feature"] for m in MANIFEST if m["decision"] == "include")
RECOMPUTED_INCLUDED = tuple(m["feature"] for m in MANIFEST
                            if m["decision"] == "include" and m["provenance"] == "recomputed_td29")
CATEGORICAL_FEATURE = "event.event_type"
NUMERIC_FEATURES = tuple(f for f in INCLUDED if f != CATEGORICAL_FEATURE)
LOG1P_FEATURES = frozenset({"event.count_7d", "event.count_30d", "news.article_count_7d",
                            "liquidity.baseline_mean_volume", "liquidity.baseline_std_volume"})


def manifest_problems() -> List[str]:
    """Static guards: the protected predictor and every known-defect feature are out."""
    problems = []
    if PROTECTED_FEATURE in INCLUDED:
        problems.append("protected predictor included")
    for m in MANIFEST:
        if m["provenance"] == "copied_known_defect" and m["decision"] == "include":
            problems.append(f"known-defect feature included: {m['feature']}")
    names = [m["feature"] for m in MANIFEST]
    if len(names) != len(set(names)):
        problems.append("duplicate manifest entry")
    return problems


# ==================================================================
# Loading (read-only)
# ==================================================================

def load(conn: sqlite3.Connection) -> Tuple[List[fb.Observation], Dict[str, Any]]:
    problems = manifest_problems()
    if problems:
        raise AssertionError(problems)
    manifest_names = {m["feature"] for m in MANIFEST}
    in_db = {r[0] for r in conn.execute("SELECT DISTINCT qualified_name FROM research_features")}
    unreviewed = sorted(in_db - manifest_names)
    if unreviewed:
        raise ValueError(f"features in V4 not covered by the manifest: {unreviewed}")

    observations: Dict[str, fb.Observation] = {}
    for oid, eid, iid, cutoff in conn.execute(
            "SELECT observation_id, event_id, instrument_id, information_cutoff FROM research_observations "
            "ORDER BY observation_id"):
        observations[oid] = fb.Observation(oid, eid, iid, fb._parse(cutoff), None, None, None)

    label_rows = {r[0]: r for r in conn.execute(
        "SELECT observation_id, value_json, label_version FROM research_labels WHERE name = ?", (TARGET_LABEL,))}
    versions = {r[2] for r in label_rows.values()}
    if versions != {TARGET_VERSION}:
        raise ValueError(f"target label versions {versions} != {{{TARGET_VERSION}}}")

    for oid, eligible, reason, inst_out, bench_out in conn.execute(
            "SELECT observation_id, eligible, exclusion_reason, instrument_outcome_available_at, "
            "benchmark_outcome_available_at FROM remediation_label_provenance "
            "WHERE label_definition = ? AND window_name = 'd1'", (TARGET_VERSION,)):
        o = observations[oid]
        if not eligible:
            o.exclusion = "label: " + reason
            continue
        if inst_out != bench_out:
            o.exclusion = "label legs resolve at different times"
            continue
        value = json.loads(label_rows[oid][1]) if label_rows.get(oid) else None
        if value is None:
            o.exclusion = "label: eligible but null value"
            continue
        o.label = float(value)
        o.label_resolved_at = fb._parse(inst_out)

    # Feature VALUES: only the included names are ever selected.
    marks = ",".join("?" for _ in INCLUDED)
    for oid, name, value in conn.execute(
            f"SELECT observation_id, qualified_name, value_json FROM research_features "
            f"WHERE qualified_name IN ({marks})", INCLUDED):
        parsed = json.loads(value) if value is not None else None
        if name == CATEGORICAL_FEATURE:
            observations[oid].event_type = parsed
        else:
            observations[oid].numeric[name] = float(parsed) if parsed is not None else None

    # Provenance re-check per row: status, and no post-cutoff latest input.
    pit_violations = 0
    status_violations = 0
    for oid, name, status, latest_av in conn.execute(
            f"SELECT observation_id, qualified_name, status, latest_input_close_available_at "
            f"FROM remediation_feature_provenance WHERE qualified_name IN ({marks})", INCLUDED):
        o = observations[oid]
        allowed = ("recomputed_td29", "recomputed_null") if name in RECOMPUTED_INCLUDED else ("copied_unaffected",)
        if status not in allowed:
            status_violations += 1
            o.exclusion = o.exclusion or f"provenance {status} for {name}"
        if latest_av is not None and fb._parse(latest_av) > o.cutoff:
            pit_violations += 1
            o.exclusion = o.exclusion or f"post-cutoff input for {name}"

    for oid, report_id, article_id in conn.execute("""
            SELECT o.observation_id, r.report_id, l.article_id FROM research_observations o
            JOIN canonical_event_reports r ON r.canonical_event_id = o.event_id
            LEFT JOIN article_event_links l ON l.event_id = r.report_id"""):
        observations[oid].relation_keys.add("report:" + report_id)
        if article_id:
            observations[oid].relation_keys.add("article:" + article_id)

    for o in observations.values():
        if o.exclusion:
            continue
        if o.event_type is None:
            o.exclusion = "missing feature: event.event_type"
            continue
        missing = [n for n in NUMERIC_FEATURES if o.numeric.get(n) is None]
        if missing:
            o.exclusion = "missing feature: " + ",".join(missing)

    ordered = sorted(observations.values(), key=lambda o: (o.cutoff, o.observation_id))
    eligible = [o for o in ordered if not o.exclusion]
    audit = {
        "observations_total": len(ordered),
        "exclusions": fb._count(o.exclusion or "eligible" for o in ordered),
        "eligible": len(eligible),
        "eligible_instruments": len({o.instrument_id for o in eligible}),
        "eligible_events": len({o.event_id for o in eligible}),
        "pit_violations": pit_violations,
        "provenance_status_violations": status_violations,
        "target_versions": sorted(versions),
    }
    if pit_violations or status_violations:
        raise AssertionError(f"point-in-time/provenance violations: {pit_violations}/{status_violations}")
    return ordered, audit


# ==================================================================
# Encoder / fit (the first baseline's, with this manifest)
# ==================================================================

@dataclass(frozen=True)
class Encoder:
    numeric: Tuple[str, ...]
    categories: Tuple[str, ...]

    @property
    def columns(self) -> List[str]:
        return list(self.numeric) + [f"{CATEGORICAL_FEATURE}={c}" for c in self.categories]

    def transform(self, o: fb.Observation) -> List[Optional[float]]:
        row: List[Optional[float]] = []
        for name in self.numeric:
            value = o.numeric.get(name)
            if value is not None and name in LOG1P_FEATURES:
                value = math.log1p(value)
            row.append(value)
        category = o.event_type if o.event_type in self.categories else fb.OTHER_CATEGORY
        row.extend(1.0 if category == c else 0.0 for c in self.categories)
        return row


def fit_encoder(train: Sequence[fb.Observation]) -> Encoder:
    counts: Dict[str, int] = {}
    for o in train:
        counts[o.event_type] = counts.get(o.event_type, 0) + 1
    frequent = sorted(t for t, n in counts.items() if n >= fb.MIN_CATEGORY_COUNT)
    return Encoder(numeric=NUMERIC_FEATURES, categories=tuple(frequent + [fb.OTHER_CATEGORY]))


def fit_fold(fold: fb.Fold) -> Dict[str, Any]:
    encoder = fit_encoder(fold.train)
    X = [encoder.transform(o) for o in fold.train]
    Y = [o.label for o in fold.train]
    model = algorithms.fit(ModelFamily.LOGISTIC_REGRESSION, X, Y, **fb.LOGISTIC_HYPERPARAMETERS)
    baseline = algorithms.fit(ModelFamily.BASELINE_MAJORITY_CLASS, X, Y, threshold=fb.TARGET_THRESHOLD)
    return {"encoder": encoder, "model": model, "baseline": baseline}


def predict_fold(fitted: Dict[str, Any], test: Sequence[fb.Observation]) -> List[Dict[str, Any]]:
    rows = []
    for o in test:
        rows.append({"observation_id": o.observation_id, "instrument_id": o.instrument_id,
                     "event_type": o.event_type, "cutoff": o.cutoff.isoformat(),
                     "y": 1 if o.positive else 0, "label": o.label,
                     "p_model": algorithms.predict_one(fitted["model"], fitted["encoder"].transform(o)),
                     "p_baseline": fitted["baseline"]["base_rate"],
                     "class_baseline": int(fitted["baseline"]["majority"])})
    return rows


# ==================================================================
# Experiment
# ==================================================================

def run(conn: sqlite3.Connection) -> Dict[str, Any]:
    observations, audit = load(conn)
    eligible = [o for o in observations if not o.exclusion]
    folds = fb.build_folds(observations)

    records, dev_rows, holdout_rows = [], [], []
    for fold in folds:
        problems = fb.verify_fold(fold)
        if problems:
            raise AssertionError(f"fold {fold.label} failed verification: {problems[:3]}")
        if fold.skipped_reason:
            records.append(fb._fold_record(fold, None, None))
            continue
        fitted = fit_fold(fold)
        rows = predict_fold(fitted, fold.test)
        for r in rows:
            r["fold"] = fold.label
        (holdout_rows if fold.is_final_holdout else dev_rows).extend(rows)
        records.append(fb._fold_record(fold, rows, fitted))

    all_rows = dev_rows + holdout_rows
    by_week: Dict[str, int] = {}
    for o in eligible:
        monday = (o.cutoff - timedelta(days=o.cutoff.weekday())).date().isoformat()
        by_week[monday] = by_week.get(monday, 0) + 1

    def scored(rows):
        return [r for r in rows if r["p_model"] is not None]

    result = {
        "experiment_id": EXPERIMENT_ID,
        "experiment_version": EXPERIMENT_VERSION,
        "target": {"label": TARGET_LABEL, "label_version": TARGET_VERSION,
                   "positive_class": f"> {fb.TARGET_THRESHOLD}"},
        "manifest": list(MANIFEST),
        "features": {"numeric": list(NUMERIC_FEATURES), "categorical": CATEGORICAL_FEATURE,
                     "log1p": sorted(LOG1P_FEATURES), "min_category_count": fb.MIN_CATEGORY_COUNT},
        "model": {"family": ModelFamily.LOGISTIC_REGRESSION.value,
                  "hyperparameters": fb.LOGISTIC_HYPERPARAMETERS},
        "baseline": {"family": ModelFamily.BASELINE_MAJORITY_CLASS.value,
                     "probability": "training-fold base rate (constant)"},
        "design": {"block_days": fb.TEST_BLOCK_DAYS, "first_test_start": fb.FIRST_TEST_START.isoformat(),
                   "final_holdout_start": fb.FINAL_HOLDOUT_START.isoformat(), "data_end": fb.DATA_END.isoformat(),
                   "embargo_days": fb.EMBARGO_DAYS, "min_train_rows": fb.MIN_TRAIN_ROWS,
                   "min_test_rows": fb.MIN_TEST_ROWS, "bootstrap": [fb.BOOTSTRAP_RESAMPLES, fb.BOOTSTRAP_SEED]},
        "dataset": {**audit, "eligible_by_week": dict(sorted(by_week.items())),
                    "eligible_cutoff_span": ([eligible[0].cutoff.isoformat(), eligible[-1].cutoff.isoformat()]
                                             if eligible else None),
                    "eligible_positive": sum(1 for o in eligible if o.positive),
                    "eligible_nonpositive": sum(1 for o in eligible if not o.positive)},
        "folds": records,
        "development": fb.compare(dev_rows) if dev_rows else None,
        "development_bootstrap": fb.cluster_bootstrap(dev_rows) if dev_rows else None,
        "final_holdout": fb.compare(holdout_rows) if holdout_rows else None,
        "final_holdout_bootstrap": fb.cluster_bootstrap(holdout_rows) if holdout_rows else None,
        "all_out_of_sample": fb.compare(all_rows) if all_rows else None,
        "all_out_of_sample_bootstrap": fb.cluster_bootstrap(all_rows) if all_rows else None,
        "all_out_of_sample_calibration": fb.calibration_bins([r["y"] for r in scored(all_rows)],
                                                             [r["p_model"] for r in scored(all_rows)]),
        "by_instrument": fb.grouped(all_rows, "instrument_id", min_rows=15),
        "by_event_type": fb.grouped(all_rows, "event_type", min_rows=15),
        "predictions": all_rows,
    }
    result["result_digest"] = fb.digest(result)
    return result
