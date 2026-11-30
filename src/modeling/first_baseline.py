"""
src/modeling/first_baseline.py
-----------------------------------
QUANT & MODELS -- the first predictive baseline (2026-11-10).

ONE QUESTION: do MarketLens event-derived features, as they existed at
the moment an event became public, carry measurable OUT-OF-SAMPLE
information about the sign of the next-session abnormal return?

It is answered on the isolated T7 research database only, opened
read-only. Nothing here writes to a database, reaches the network,
or emits a signal, order, allocation or position. The output is a
deterministic evaluation report and nothing else.

WHY THE DATASET IS SMALLER THAN T7
-----------------------------------
Two defects were established by inspecting T7 before any model was
fitted (see docs/QUANT_MODELS_FIRST_BASELINE_2026_11_10.md):

1. Every daily candle is stamped at the session DATE (04:00/05:00 UTC
   for US listings, 00:00 UTC for crypto) while its price is the
   session CLOSE. The feature engine treats a candle as known once its
   timestamp is <= the cutoff, so for an event published during or
   before a session, that session's close -- hours in the future --
   enters every candle-derived feature. All `market.*`, `volatility.*`,
   `liquidity.*` and `technical.*` features are therefore excluded.

2. The `anchor-v1` label base is "latest merged candle at or before the
   event". When that is the event-day DAILY candle, the label starts at
   a close that happened AFTER the prediction time. The d1 label thus
   carries two different definitions in one column. Only observations
   whose base price was genuinely the last price realized by the event
   time (instrument AND benchmark) are kept, so the target has a
   single meaning: last realized price at publication -> close of the
   d1 end session.

NOTHING IS IMPUTED. A missing feature removes the row from the
complete-case design matrix and is counted; it never becomes a number.

DETERMINISM: no wall-clock value enters the result, all iteration
orders are sorted, and the bootstrap uses a fixed seed. `result_digest`
is the SHA-256 of the canonical JSON of the result, so two runs can be
compared byte for byte.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from src.domain.model_models import ModelFamily
from src.modeling import algorithms

EXPERIMENT_ID = "quant-models-first-baseline-2026-11-10"
EXPERIMENT_VERSION = "1"

# ------------------------------------------------------------------
# Target
# ------------------------------------------------------------------

TARGET_LABEL = "d1.abnormal_return"
TARGET_WINDOW = "d1"
#: Positive class: abnormal return strictly above zero (the existing
#: `fit_logistic` / `fit_majority_class_baseline` convention).
TARGET_THRESHOLD = 0.0

# ------------------------------------------------------------------
# Features
# ------------------------------------------------------------------

#: Numeric features used, all computed from data with a publication
#: timestamp <= the cutoff (article and canonical-event publication).
NUMERIC_FEATURES: Tuple[str, ...] = (
    "event.count_7d",
    "event.count_30d",
    "event.novelty_365d",
    "news.article_count_7d",
    "news.source_diversity_7d",
    "sentiment.mean_7d",
    "sentiment.dispersion_7d",
)

#: Fixed, parameter-free transform for heavy-tailed counts. It has no
#: fitted state, so it cannot carry information across a split.
LOG1P_FEATURES = frozenset({"event.count_7d", "event.count_30d", "news.article_count_7d"})

#: The single categorical feature. Its vocabulary is learned from each
#: TRAINING fold only.
CATEGORICAL_FEATURE = "event.event_type"
#: A type needs this many training rows to get its own indicator;
#: rarer types share the `__other__` indicator.
MIN_CATEGORY_COUNT = 10
OTHER_CATEGORY = "__other__"

_CANDLE_LEAK = ("derived from daily candles stamped at the session date but priced at the "
                "session close; the event-day close (after the cutoff) enters the feature")
_PHASE6_CANDLE = ("phase-6 event-study statistic over the merged daily+minute 'known' view; "
                  "the event-day daily candle (priced at the future close) is inside it")

#: Every other feature in T7 and why it is not used. The loader FAILS
#: CLOSED: a feature present in the database that is in neither list is
#: an error, so a newly added feature can never slip in unreviewed.
EXCLUDED_FEATURES: Dict[str, str] = {
    "market.return_1d": _CANDLE_LEAK,
    "market.return_5d": _CANDLE_LEAK,
    "market.return_20d": _CANDLE_LEAK,
    "market.return_60d": _CANDLE_LEAK,
    "market.distance_from_ma20": _CANDLE_LEAK,
    "market.drawdown_60d": _CANDLE_LEAK,
    "volatility.realized_5d": _CANDLE_LEAK,
    "volatility.realized_20d": _CANDLE_LEAK,
    "volatility.percentile_20d": _CANDLE_LEAK,
    "liquidity.relative_volume_20d": _CANDLE_LEAK,
    "liquidity.volume_zscore_20d": _CANDLE_LEAK,
    "technical.rsi_14": _CANDLE_LEAK + "; also documented as Wilder but implemented unsmoothed",
    "volatility.pre_volatility": _PHASE6_CANDLE,
    "liquidity.baseline_mean_volume": _PHASE6_CANDLE,
    "liquidity.baseline_std_volume": _PHASE6_CANDLE,
    "event.confidence": ("final state of the fused canonical event; 228 events absorbed reports "
                         "published after the cutoff, so the point-in-time value is unverified"),
    "event.quality_confidence": "same fused final-state provenance as event.confidence",
    "event.independent_source_count": ("constant 0 for all 1,129 rows although 266 events have "
                                        "more than one report: a default, not an observation"),
    "event.days_since_last": ("constant 0.0 for all 1,129 rows: the definition counts the event "
                               "itself as its own most recent prior event"),
    "event.category": "a coarse function of event.event_type (95% 'corporate'); redundant",
    "entity.ticker": "identifier",
    "entity.exchange_id": "identifier",
    "entity.asset_class": ("instrument-class proxy (3 values, 1:1 with exchange), not "
                            "event-derived information"),
    "peer.relative_return_5d": "unavailable for every row (entity_relationships does not exist)",
    "peer.dispersion_5d": "unavailable for every row (entity_relationships does not exist)",
}

#: Namespaces that may never feed the model, whatever the lists say.
FORBIDDEN_NAMESPACES = frozenset({"market", "volatility", "liquidity", "technical", "peer", "entity"})

# ------------------------------------------------------------------
# Model (fixed a priori; nothing is tuned on any evaluation period)
# ------------------------------------------------------------------

LOGISTIC_HYPERPARAMETERS = {
    "threshold": TARGET_THRESHOLD,
    "learning_rate": 0.1,
    "iterations": 2000,
    "l2": 0.1,
    "standardize": True,
}

# ------------------------------------------------------------------
# Walk-forward design (fixed a priori from sample COUNTS, never outcomes)
# ------------------------------------------------------------------

#: Weekly test blocks, Monday 00:00 UTC, expanding training window.
TEST_BLOCK_DAYS = 7
#: First development test block. Everything before it is history only.
FIRST_TEST_START = datetime(2026, 7, 27, tzinfo=timezone.utc)
#: The final holdout period. It is reported separately and was used for
#: no design decision. Chosen from eligible-row COUNTS only: a 24 Aug
#: start would leave 27 holdout rows; 17 Aug leaves 155, fitted once on
#: the 214 clean rows before it.
FINAL_HOLDOUT_START = datetime(2026, 8, 17, tzinfo=timezone.utc)
#: End of data (exclusive): the day after the last cutoff in T7.
DATA_END = datetime(2026, 9, 2, tzinfo=timezone.utc)
#: Training observations whose CUTOFF falls within this many days of the
#: test start are embargoed (the existing splits.py default).
EMBARGO_DAYS = 1.0
#: A fold with fewer clean training rows than this is skipped and
#: reported, never evaluated with weakened constraints.
MIN_TRAIN_ROWS = 100
MIN_TEST_ROWS = 10

BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261110

#: A one-minute bar starting at or before the cutoff is accepted as the
#: price at the event time (its close lands at most 60 s later).
MINUTE_BAR_TOLERANCE = timedelta(minutes=1)
#: The instrument and benchmark legs of an abnormal return must start
#: within this of each other (anchoring.DEFAULT_INTRADAY_TOLERANCE).
BENCHMARK_ALIGNMENT_TOLERANCE = timedelta(minutes=5)


# ==================================================================
# Point-in-time realization of a candle's price
# ==================================================================

def realized_at(instrument_id: str, timestamp: datetime, interval: str) -> datetime:
    """
    When a cached candle's price actually became known.

    Daily US candles are stamped at local midnight (04:00 UTC in EDT,
    05:00 UTC in EST) and priced at the 16:00 local close, i.e. 16 h
    later. Crypto daily candles are stamped 00:00 UTC and close 24 h
    later. A minute bar closes one minute after its stamp.
    """
    if interval == "1m":
        return timestamp + timedelta(minutes=1)
    if interval != "1d":
        raise ValueError(f"unsupported interval {interval!r}")
    if instrument_id.startswith("crypto"):
        return timestamp + timedelta(hours=24)
    return timestamp + timedelta(hours=16)


@dataclass(frozen=True)
class CachedCandle:
    timestamp: datetime
    interval: str
    price: float


BASE_PRE_EVENT = "pre_event_realized"
BASE_POST_CUTOFF = "base_realized_after_cutoff"
BASE_STALE = "base_stale_newer_price_realized"
BASE_MISSING = "no_base_candle"
BASE_MISMATCH = "reconstruction_mismatch"
BASE_MISALIGNED = "benchmark_misaligned_with_instrument_base"


def latest_at_or_before(candles: Sequence[CachedCandle], moment: datetime) -> Optional[CachedCandle]:
    """anchor-v1's lookup: the latest merged candle stamped <= moment. Ties: last in input order."""
    best = None
    for candle in candles:
        if candle.timestamp <= moment and (best is None or candle.timestamp >= best.timestamp):
            best = candle
    return best


def classify_base(instrument_id: str, candles: Sequence[CachedCandle], anchor: datetime,
                  stored_price_before: Optional[float] = None) -> Tuple[str, Optional[CachedCandle]]:
    """
    Reconstruct the anchor-v1 base candle and say whether it was a price
    that had genuinely been realized by `anchor`.

    PRE_EVENT  -- realized by the anchor (a minute bar within the
                  tolerance) AND no other price was realized between it
                  and the anchor: the last price a reader could have seen.
    POST_CUTOFF -- the base's price was realized after the anchor (the
                  event-day close): the label starts in the future.
    STALE      -- realized by the anchor, but a newer price had also been
                  realized: the label silently includes a known move.
    """
    base = latest_at_or_before(candles, anchor)
    if base is None:
        return BASE_MISSING, None
    if stored_price_before is not None and abs(base.price - stored_price_before) > 1e-6:
        return BASE_MISMATCH, base
    base_realized = realized_at(instrument_id, base.timestamp, base.interval)
    limit = anchor + (MINUTE_BAR_TOLERANCE if base.interval == "1m" else timedelta(0))
    if base_realized > limit:
        return BASE_POST_CUTOFF, base
    for candle in candles:
        moment = realized_at(instrument_id, candle.timestamp, candle.interval)
        if base_realized < moment <= anchor:
            return BASE_STALE, base
    return BASE_PRE_EVENT, base


def classify_benchmark_base(benchmark_id: str, candles: Sequence[CachedCandle],
                            instrument_id: str, instrument_base: CachedCandle,
                            anchor: datetime) -> str:
    """
    anchor-v1 looks the benchmark up at the INSTRUMENT base timestamp,
    not at the anchor. The market-adjusted abnormal return is a
    single-definition target only if that benchmark price (a) had been
    realized by the anchor and (b) was realized at the same moment as
    the instrument's base, within BENCHMARK_ALIGNMENT_TOLERANCE -- so
    both legs of the return start together.

    NOT required: that the benchmark price is the LATEST one realized by
    the anchor. For an after-close event on an instrument with daily data
    only, the instrument base is the 16:00 ET close and SPY's base is the
    same close; SPY's after-hours minute prints do not misalign that
    window. (A first, stricter draft rejected these 194 aligned windows;
    it was corrected before any model was fitted.)
    """
    base = latest_at_or_before(candles, instrument_base.timestamp)
    if base is None:
        return BASE_MISSING
    base_realized = realized_at(benchmark_id, base.timestamp, base.interval)
    limit = anchor + (MINUTE_BAR_TOLERANCE if base.interval == "1m" else timedelta(0))
    if base_realized > limit:
        return BASE_POST_CUTOFF
    instrument_realized = realized_at(instrument_id, instrument_base.timestamp, instrument_base.interval)
    if abs(base_realized - instrument_realized) > BENCHMARK_ALIGNMENT_TOLERANCE:
        return BASE_MISALIGNED
    return BASE_PRE_EVENT


# ==================================================================
# Observations
# ==================================================================

@dataclass
class Observation:
    observation_id: str
    event_id: str
    instrument_id: str
    cutoff: datetime
    label: Optional[float]
    label_resolved_at: Optional[datetime]
    event_type: Optional[str]
    numeric: Dict[str, Optional[float]] = field(default_factory=dict)
    relation_keys: Set[str] = field(default_factory=set)
    base_class: str = ""
    benchmark_base_class: str = ""
    exclusion: str = ""

    @property
    def positive(self) -> Optional[bool]:
        return None if self.label is None else self.label > TARGET_THRESHOLD


def open_read_only(path: str) -> sqlite3.Connection:
    """The only way this module opens a database."""
    return sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _parse(ts: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(ts) if ts else None


def check_feature_inventory(names: Iterable[str]) -> List[str]:
    """Every database feature must be either used or explicitly excluded. Returns the unreviewed ones."""
    allowed = set(NUMERIC_FEATURES) | {CATEGORICAL_FEATURE}
    return sorted(n for n in set(names) if n not in allowed and n not in EXCLUDED_FEATURES)


def assert_no_forbidden_features() -> None:
    used = list(NUMERIC_FEATURES) + [CATEGORICAL_FEATURE]
    bad = [n for n in used if n.split(".", 1)[0] in FORBIDDEN_NAMESPACES or n in EXCLUDED_FEATURES]
    if bad:
        raise AssertionError(f"forbidden feature(s) in the model set: {bad}")
    if any(n.split(".", 1)[0] in ("d1", "d3", "d5", "d10", "d20") or n.startswith("intraday_")
           for n in used):
        raise AssertionError("a label name is in the feature set")


def load_observations(conn: sqlite3.Connection) -> Tuple[List[Observation], Dict[str, Any]]:
    """
    Read every T7 observation with its target, features, label timing
    and relation keys, and classify eligibility. Read-only.
    """
    assert_no_forbidden_features()
    names = [r[0] for r in conn.execute("SELECT DISTINCT qualified_name FROM research_features")]
    unreviewed = check_feature_inventory(names)
    if unreviewed:
        raise ValueError(f"unreviewed feature(s) in the database: {unreviewed}")

    observations: Dict[str, Observation] = {}
    for oid, eid, iid, cutoff, event_type in conn.execute(
            "SELECT observation_id, event_id, instrument_id, information_cutoff, event_type "
            "FROM research_observations ORDER BY observation_id"):
        observations[oid] = Observation(oid, eid, iid, _parse(cutoff), None, None, None)

    for oid, value in conn.execute(
            "SELECT observation_id, value_json FROM research_labels WHERE name = ?", (TARGET_LABEL,)):
        parsed = json.loads(value) if value is not None else None
        observations[oid].label = float(parsed) if parsed is not None else None

    # Only the used features' VALUES are ever read. Excluded features --
    # including market.return_60d, the protected D20 test's predictor --
    # are known to this module by name only.
    wanted = sorted(set(NUMERIC_FEATURES) | {CATEGORICAL_FEATURE})
    placeholders = ",".join("?" for _ in wanted)
    for oid, name, value in conn.execute(
            "SELECT observation_id, qualified_name, value_json FROM research_features "
            f"WHERE qualified_name IN ({placeholders})", wanted):
        parsed = json.loads(value) if value is not None else None
        if name == CATEGORICAL_FEATURE:
            observations[oid].event_type = parsed
        else:
            observations[oid].numeric[name] = float(parsed) if parsed is not None else None

    # Relation keys: every report id and source article id of the
    # observation's canonical event. Two observations sharing one are
    # the same underlying news and must not straddle a split.
    for oid, report_id, article_id in conn.execute("""
            SELECT o.observation_id, r.report_id, l.article_id
            FROM research_observations o
            JOIN canonical_event_reports r ON r.canonical_event_id = o.event_id
            LEFT JOIN article_event_links l ON l.event_id = r.report_id"""):
        observations[oid].relation_keys.add("report:" + report_id)
        if article_id:
            observations[oid].relation_keys.add("article:" + article_id)

    # Candles, merged as anchor-v1 merges them.
    candles: Dict[str, List[CachedCandle]] = {}
    for iid, interval, ts, close, adjusted in conn.execute(
            "SELECT instrument_id, interval, timestamp, close, adjusted_close "
            "FROM price_candle_cache ORDER BY instrument_id, timestamp, interval"):
        price = adjusted if adjusted is not None else close
        if price is None:
            continue
        candles.setdefault(iid, []).append(CachedCandle(_parse(ts), interval, float(price)))

    study_rows = conn.execute("""
        SELECT o.observation_id, s.benchmark_id, r.price_before, r.price_after
        FROM research_observations o
        JOIN event_studies s ON s.event_id = o.event_id AND s.instrument_id = o.instrument_id
        LEFT JOIN event_study_returns r ON r.study_id = s.study_id AND r.window_name = ?""",
                              (TARGET_WINDOW,)).fetchall()
    label_end = dict(conn.execute(
        "SELECT observation_id, measured_at FROM research_labels WHERE name = ?", (TARGET_LABEL,)))

    for oid, benchmark_id, price_before, _price_after in study_rows:
        observation = observations[oid]
        if observation.label is None:
            observation.exclusion = "no d1 label"
            continue
        base_class, base = classify_base(observation.instrument_id,
                                         candles.get(observation.instrument_id, []),
                                         observation.cutoff,
                                         float(price_before) if price_before is not None else None)
        observation.base_class = base_class
        end = _parse(label_end.get(oid))
        if end is not None:
            # The d1 end price is the end session's DAILY close.
            observation.label_resolved_at = realized_at(observation.instrument_id, end, "1d")
        if base_class != BASE_PRE_EVENT:
            observation.exclusion = f"label base: {base_class}"
            continue
        observation.benchmark_base_class = classify_benchmark_base(
            benchmark_id or "", candles.get(benchmark_id or "", []),
            observation.instrument_id, base, observation.cutoff)
        if observation.benchmark_base_class != BASE_PRE_EVENT:
            observation.exclusion = f"benchmark base: {observation.benchmark_base_class}"
            continue
        if observation.label_resolved_at is None:
            observation.exclusion = "label end time unknown"
            continue
        if observation.event_type is None:
            observation.exclusion = "missing event.event_type"
            continue
        missing = [n for n in NUMERIC_FEATURES if observation.numeric.get(n) is None]
        if missing:
            observation.exclusion = "missing feature: " + ",".join(missing)

    ordered = sorted(observations.values(), key=lambda o: (o.cutoff, o.observation_id))
    audit = {
        "observations_total": len(ordered),
        "exclusions": _count(o.exclusion or "eligible" for o in ordered),
        "base_classes": _count(o.base_class or "(no label)" for o in ordered),
        "eligible": sum(1 for o in ordered if not o.exclusion),
        "features_in_database": sorted(names),
    }
    return ordered, audit


def _count(values: Iterable[str]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


# ==================================================================
# Walk-forward folds
# ==================================================================

@dataclass
class Fold:
    label: str
    test_start: datetime
    test_end: datetime
    is_final_holdout: bool
    train: List[Observation]
    test: List[Observation]
    purged_label_overlap: int = 0
    embargoed: int = 0
    purged_related: int = 0
    skipped_reason: str = ""


def build_folds(observations: Sequence[Observation],
                first_test_start: datetime = None,
                final_holdout_start: datetime = None,
                data_end: datetime = None,
                block_days: int = None,
                embargo_days: float = None,
                min_train: int = None,
                min_test: int = None) -> List[Fold]:
    """
    Expanding-window weekly walk-forward over ELIGIBLE observations.

    Each training set is every eligible observation with cutoff before
    the test start, minus (1) any whose own label resolves after the
    test start, (2) any whose cutoff is within the embargo, and (3) any
    that shares a report or source article with a test observation.
    The final holdout is a single block from `final_holdout_start` to
    the end of the data.
    """
    first_test_start = first_test_start or FIRST_TEST_START
    final_holdout_start = final_holdout_start or FINAL_HOLDOUT_START
    data_end = data_end or DATA_END
    block_days = block_days if block_days is not None else TEST_BLOCK_DAYS
    embargo_days = embargo_days if embargo_days is not None else EMBARGO_DAYS
    min_train = min_train if min_train is not None else MIN_TRAIN_ROWS
    min_test = min_test if min_test is not None else MIN_TEST_ROWS

    eligible = [o for o in observations if not o.exclusion]
    boundaries: List[Tuple[datetime, datetime, bool]] = []
    start = first_test_start
    while start < final_holdout_start:
        end = min(start + timedelta(days=block_days), final_holdout_start)
        boundaries.append((start, end, False))
        start = end
    boundaries.append((final_holdout_start, data_end, True))

    folds = []
    for index, (test_start, test_end, final) in enumerate(boundaries):
        test = [o for o in eligible if test_start <= o.cutoff < test_end]
        pool = [o for o in eligible if o.cutoff < test_start]
        test_keys = set().union(*(o.relation_keys for o in test)) if test else set()
        train, overlap, embargoed, related = [], 0, 0, 0
        for o in pool:
            if o.label_resolved_at is None or o.label_resolved_at > test_start:
                overlap += 1
            elif o.cutoff > test_start - timedelta(days=embargo_days):
                embargoed += 1
            elif o.relation_keys & test_keys:
                related += 1
            else:
                train.append(o)
        fold = Fold(label="final_holdout" if final else f"dev{index + 1}",
                    test_start=test_start, test_end=test_end, is_final_holdout=final,
                    train=train, test=test, purged_label_overlap=overlap,
                    embargoed=embargoed, purged_related=related)
        if len(train) < min_train:
            fold.skipped_reason = f"insufficient history: {len(train)} clean training rows < {min_train}"
        elif len(test) < min_test:
            fold.skipped_reason = f"insufficient test rows: {len(test)} < {min_test}"
        folds.append(fold)
    return folds


def verify_fold(fold: Fold) -> List[str]:
    """
    Independent re-check of one fold. Shares no logic with build_folds
    beyond reading its output. Empty list means clean.
    """
    problems = []
    for o in fold.train:
        if o.cutoff >= fold.test_start:
            problems.append(f"{o.observation_id}: training cutoff not before test start")
        if o.label_resolved_at is None or o.label_resolved_at > fold.test_start:
            problems.append(f"{o.observation_id}: training label resolves after test start")
        if o.exclusion:
            problems.append(f"{o.observation_id}: ineligible row in training")
    for o in fold.test:
        if not (fold.test_start <= o.cutoff < fold.test_end):
            problems.append(f"{o.observation_id}: test row outside its block")
        if o.exclusion:
            problems.append(f"{o.observation_id}: ineligible row in test")
    train_ids = {o.observation_id for o in fold.train}
    if train_ids & {o.observation_id for o in fold.test}:
        problems.append("observation in both train and test")
    key_owner: Dict[str, str] = {}
    for o in fold.test:
        for key in o.relation_keys:
            key_owner.setdefault(key, o.observation_id)
    for o in fold.train:
        for key in sorted(o.relation_keys):
            if key in key_owner:
                problems.append(f"{o.observation_id}: training row shares {key} with test row "
                                f"{key_owner[key]}")
                break
    return problems


# ==================================================================
# Preprocessing -- fitted on training rows only
# ==================================================================

@dataclass(frozen=True)
class Encoder:
    numeric: Tuple[str, ...]
    categories: Tuple[str, ...]

    @property
    def columns(self) -> List[str]:
        return list(self.numeric) + [f"{CATEGORICAL_FEATURE}={c}" for c in self.categories]

    def transform(self, observation: Observation) -> List[Optional[float]]:
        row: List[Optional[float]] = []
        for name in self.numeric:
            value = observation.numeric.get(name)
            if value is not None and name in LOG1P_FEATURES:
                value = math.log1p(value)
            row.append(value)
        category = observation.event_type if observation.event_type in self.categories else OTHER_CATEGORY
        row.extend(1.0 if category == c else 0.0 for c in self.categories)
        return row


def fit_encoder(train: Sequence[Observation], min_count: int = MIN_CATEGORY_COUNT) -> Encoder:
    """Vocabulary from TRAINING rows only. An unseen test type maps to `__other__`."""
    counts: Dict[str, int] = {}
    for o in train:
        counts[o.event_type] = counts.get(o.event_type, 0) + 1
    frequent = sorted(t for t, n in counts.items() if n >= min_count)
    return Encoder(numeric=tuple(NUMERIC_FEATURES), categories=tuple(frequent + [OTHER_CATEGORY]))


def fit_fold(fold: Fold) -> Dict[str, Any]:
    """Fit encoder, model and baseline on `fold.train`. Test rows are not passed in."""
    encoder = fit_encoder(fold.train)
    X = [encoder.transform(o) for o in fold.train]
    Y = [o.label for o in fold.train]
    model = algorithms.fit(ModelFamily.LOGISTIC_REGRESSION, X, Y, **LOGISTIC_HYPERPARAMETERS)
    baseline = algorithms.fit(ModelFamily.BASELINE_MAJORITY_CLASS, X, Y, threshold=TARGET_THRESHOLD)
    return {"encoder": encoder, "model": model, "baseline": baseline}


def predict_fold(fitted: Dict[str, Any], test: Sequence[Observation]) -> List[Dict[str, Any]]:
    """Out-of-sample predictions for the SAME test rows from model and baseline."""
    rows = []
    encoder, model, baseline = fitted["encoder"], fitted["model"], fitted["baseline"]
    for o in test:
        p_model = algorithms.predict_one(model, encoder.transform(o))
        rows.append({
            "observation_id": o.observation_id,
            "instrument_id": o.instrument_id,
            "event_type": o.event_type,
            "cutoff": o.cutoff.isoformat(),
            "y": 1 if o.positive else 0,
            "label": o.label,
            "p_model": p_model,
            # The trivial benchmark: majority class for decisions, the
            # training base rate as its probability.
            "p_baseline": baseline["base_rate"],
            "class_baseline": int(baseline["majority"]),
        })
    return rows


# ==================================================================
# Metrics
# ==================================================================

def roc_auc(y: Sequence[int], score: Sequence[float]) -> Optional[float]:
    """Mann-Whitney AUC with ties counted as one half. None when a class is absent."""
    pos = [s for s, t in zip(score, y) if t == 1]
    neg = [s for s, t in zip(score, y) if t == 0]
    if not pos or not neg:
        return None
    order = sorted(range(len(score)), key=lambda i: score[i])
    ranks = [0.0] * len(score)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and score[order[j + 1]] == score[order[i]]:
            j += 1
        average = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = average
        i = j + 1
    rank_sum = sum(r for r, t in zip(ranks, y) if t == 1)
    return (rank_sum - len(pos) * (len(pos) + 1) / 2.0) / (len(pos) * len(neg))


def average_precision(y: Sequence[int], score: Sequence[float]) -> Optional[float]:
    """PR-AUC as average precision; tied scores are processed as one block."""
    total_pos = sum(y)
    if total_pos == 0:
        return None
    pairs = sorted(zip(score, y), key=lambda p: -p[0])
    ap, tp, seen, i = 0.0, 0, 0, 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        block_pos = sum(t for _, t in pairs[i:j + 1])
        tp += block_pos
        seen += j - i + 1
        ap += (block_pos / total_pos) * (tp / seen)
        i = j + 1
    return ap


def classification_metrics(y: Sequence[int], prob: Sequence[float],
                           decision: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    n = len(y)
    if n == 0:
        return {"n": 0}
    decision = list(decision) if decision is not None else [1 if p > 0.5 else 0 for p in prob]
    tp = sum(1 for t, d in zip(y, decision) if t == 1 and d == 1)
    tn = sum(1 for t, d in zip(y, decision) if t == 0 and d == 0)
    fp = sum(1 for t, d in zip(y, decision) if t == 0 and d == 1)
    fn = sum(1 for t, d in zip(y, decision) if t == 1 and d == 0)
    positives = tp + fn
    negatives = tn + fp
    recall = tp / positives if positives else None
    specificity = tn / negatives if negatives else None
    eps = 1e-12
    return {
        "n": n,
        "positives": positives,
        "positive_rate": round(positives / n, 6),
        "accuracy": round((tp + tn) / n, 6),
        "balanced_accuracy": (round((recall + specificity) / 2, 6)
                              if recall is not None and specificity is not None else None),
        "precision": round(tp / (tp + fp), 6) if (tp + fp) else None,
        "recall": round(recall, 6) if recall is not None else None,
        "predicted_positive_rate": round((tp + fp) / n, 6),
        "roc_auc": _r(roc_auc(y, prob)),
        "pr_auc": _r(average_precision(y, prob)),
        "brier": round(sum((p - t) ** 2 for p, t in zip(prob, y)) / n, 6),
        "log_loss": round(-sum(t * math.log(max(p, eps)) + (1 - t) * math.log(max(1 - p, eps))
                               for p, t in zip(prob, y)) / n, 6),
    }


def _r(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value, 6)


def calibration_bins(y: Sequence[int], prob: Sequence[float], bins: int = 5) -> List[Dict[str, Any]]:
    """Equal-width reliability bins over [0, 1]."""
    out = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        members = [(p, t) for p, t in zip(prob, y) if (lo <= p < hi) or (b == bins - 1 and p == 1.0)]
        if members:
            out.append({"bin": f"[{lo:.1f},{hi:.1f})", "n": len(members),
                        "mean_predicted": round(sum(p for p, _ in members) / len(members), 6),
                        "observed_rate": round(sum(t for _, t in members) / len(members), 6)})
    return out


def compare(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Model vs trivial benchmark on IDENTICAL rows. Abstentions are counted, never filled."""
    scored = [r for r in rows if r["p_model"] is not None]
    abstained = len(rows) - len(scored)
    y = [r["y"] for r in scored]
    model = classification_metrics(y, [r["p_model"] for r in scored])
    baseline = classification_metrics(y, [r["p_baseline"] for r in scored],
                                      decision=[r["class_baseline"] for r in scored])
    result = {"n_rows": len(rows), "n_scored": len(scored), "abstained": abstained,
              "model": model, "baseline": baseline}
    if scored and baseline.get("brier"):
        result["brier_skill_vs_baseline"] = round(1 - model["brier"] / baseline["brier"], 6)
    return result


def cluster_bootstrap(rows: Sequence[Dict[str, Any]], resamples: int = BOOTSTRAP_RESAMPLES,
                      seed: int = BOOTSTRAP_SEED) -> Dict[str, Any]:
    """
    Percentile CI for pooled OOS AUC and Brier skill, resampling whole
    cutoff DATES (events on one day share market conditions, so rows are
    not independent). Fixed seed -> deterministic.
    """
    scored = [r for r in rows if r["p_model"] is not None]
    by_day: Dict[str, List[Dict[str, Any]]] = {}
    for r in scored:
        by_day.setdefault(r["cutoff"][:10], []).append(r)
    days = sorted(by_day)
    if len(days) < 2:
        return {"days": len(days)}
    generator = random.Random(seed)
    aucs, skills = [], []
    for _ in range(resamples):
        sample = [r for _ in days for r in by_day[days[generator.randrange(len(days))]]]
        y = [r["y"] for r in sample]
        auc = roc_auc(y, [r["p_model"] for r in sample])
        if auc is not None:
            aucs.append(auc)
        brier_m = sum((r["p_model"] - r["y"]) ** 2 for r in sample) / len(sample)
        brier_b = sum((r["p_baseline"] - r["y"]) ** 2 for r in sample) / len(sample)
        if brier_b > 0:
            skills.append(1 - brier_m / brier_b)
    return {"days": len(days), "resamples": resamples, "seed": seed,
            "roc_auc_ci95": _ci(aucs), "brier_skill_ci95": _ci(skills),
            "share_auc_above_0_5": round(sum(1 for a in aucs if a > 0.5) / len(aucs), 6) if aucs else None,
            "share_brier_skill_above_0": round(sum(1 for s in skills if s > 0) / len(skills), 6) if skills else None}


def _ci(values: List[float]) -> Optional[List[float]]:
    if not values:
        return None
    ordered = sorted(values)
    lo = ordered[int(0.025 * (len(ordered) - 1))]
    hi = ordered[int(0.975 * (len(ordered) - 1))]
    return [round(lo, 6), round(hi, 6)]


def grouped(rows: Sequence[Dict[str, Any]], key: str, min_rows: int) -> List[Dict[str, Any]]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r[key], []).append(r)
    out = []
    for name in sorted(groups, key=lambda g: (-len(groups[g]), g)):
        members = groups[name]
        entry = {"group": name, "n": len(members),
                 "positive_rate": round(sum(r["y"] for r in members) / len(members), 6)}
        if len(members) >= min_rows:
            c = compare(members)
            entry.update({"model_roc_auc": c["model"].get("roc_auc"),
                          "model_balanced_accuracy": c["model"].get("balanced_accuracy"),
                          "model_brier": c["model"].get("brier"),
                          "baseline_brier": c["baseline"].get("brier")})
        out.append(entry)
    return out


# ==================================================================
# The experiment
# ==================================================================

def _fold_record(fold: Fold, rows: Optional[List[Dict[str, Any]]], fitted: Optional[Dict[str, Any]]):
    def span(obs):
        return [min(o.cutoff for o in obs).isoformat(), max(o.cutoff for o in obs).isoformat()] if obs else None
    record = {
        "fold": fold.label,
        "final_holdout": fold.is_final_holdout,
        "test_window": [fold.test_start.isoformat(), fold.test_end.isoformat()],
        "train_cutoff_span": span(fold.train),
        "test_cutoff_span": span(fold.test),
        "train_rows": len(fold.train),
        "test_rows": len(fold.test),
        "train_positive_rate": (round(sum(1 for o in fold.train if o.positive) / len(fold.train), 6)
                                if fold.train else None),
        "test_positive_rate": (round(sum(1 for o in fold.test if o.positive) / len(fold.test), 6)
                               if fold.test else None),
        "purged_label_overlap": fold.purged_label_overlap,
        "embargoed": fold.embargoed,
        "purged_related": fold.purged_related,
        "latest_train_label_resolution": (max(o.label_resolved_at for o in fold.train).isoformat()
                                          if fold.train else None),
        "skipped": fold.skipped_reason or None,
        "verification_problems": verify_fold(fold),
    }
    if rows is not None:
        record["metrics"] = compare(rows)
        record["calibration"] = calibration_bins([r["y"] for r in rows if r["p_model"] is not None],
                                                 [r["p_model"] for r in rows if r["p_model"] is not None])
        record["encoder_columns"] = fitted["encoder"].columns
        record["coefficients"] = dict(zip(fitted["encoder"].columns, fitted["model"].get("coefficients", [])))
        record["intercept"] = fitted["model"].get("intercept")
    return record


def run_experiment(conn: sqlite3.Connection) -> Dict[str, Any]:
    observations, audit = load_observations(conn)
    eligible = [o for o in observations if not o.exclusion]
    folds = build_folds(observations)

    fold_records, dev_rows, holdout_rows = [], [], []
    for fold in folds:
        problems = verify_fold(fold)
        if problems:
            raise AssertionError(f"fold {fold.label} failed verification: {problems[:3]}")
        if fold.skipped_reason:
            fold_records.append(_fold_record(fold, None, None))
            continue
        fitted = fit_fold(fold)
        rows = predict_fold(fitted, fold.test)
        for r in rows:
            r["fold"] = fold.label
        (holdout_rows if fold.is_final_holdout else dev_rows).extend(rows)
        fold_records.append(_fold_record(fold, rows, fitted))

    all_rows = dev_rows + holdout_rows
    eligible_by_week: Dict[str, int] = {}
    for o in eligible:
        monday = (o.cutoff - timedelta(days=o.cutoff.weekday())).date().isoformat()
        eligible_by_week[monday] = eligible_by_week.get(monday, 0) + 1

    result = {
        "experiment_id": EXPERIMENT_ID,
        "experiment_version": EXPERIMENT_VERSION,
        "target": {"label": TARGET_LABEL, "positive_class": f"> {TARGET_THRESHOLD}",
                   "definition": "last realized price at publication -> d1 end-session close, "
                                 "minus SPY over the aligned window (anchor-v1, pre-event-base subset)"},
        "features": {"numeric": list(NUMERIC_FEATURES), "log1p": sorted(LOG1P_FEATURES),
                     "categorical": CATEGORICAL_FEATURE, "min_category_count": MIN_CATEGORY_COUNT,
                     "excluded": dict(sorted(EXCLUDED_FEATURES.items()))},
        "model": {"family": ModelFamily.LOGISTIC_REGRESSION.value, "hyperparameters": LOGISTIC_HYPERPARAMETERS},
        "baseline": {"family": ModelFamily.BASELINE_MAJORITY_CLASS.value,
                     "probability": "training-fold base rate (constant)"},
        "design": {"block_days": TEST_BLOCK_DAYS, "first_test_start": FIRST_TEST_START.isoformat(),
                   "final_holdout_start": FINAL_HOLDOUT_START.isoformat(), "data_end": DATA_END.isoformat(),
                   "embargo_days": EMBARGO_DAYS, "min_train_rows": MIN_TRAIN_ROWS,
                   "min_test_rows": MIN_TEST_ROWS, "expanding": True},
        "dataset": {**audit, "eligible_by_week": dict(sorted(eligible_by_week.items())),
                    "eligible_cutoff_span": ([eligible[0].cutoff.isoformat(), eligible[-1].cutoff.isoformat()]
                                             if eligible else None),
                    "eligible_positive_rate": (round(sum(1 for o in eligible if o.positive) / len(eligible), 6)
                                               if eligible else None),
                    "eligible_instruments": len({o.instrument_id for o in eligible})},
        "folds": fold_records,
        "development": compare(dev_rows) if dev_rows else None,
        "development_bootstrap": cluster_bootstrap(dev_rows) if dev_rows else None,
        "final_holdout": compare(holdout_rows) if holdout_rows else None,
        "final_holdout_bootstrap": cluster_bootstrap(holdout_rows) if holdout_rows else None,
        "all_out_of_sample": compare(all_rows) if all_rows else None,
        "all_out_of_sample_calibration": calibration_bins(
            [r["y"] for r in all_rows if r["p_model"] is not None],
            [r["p_model"] for r in all_rows if r["p_model"] is not None]),
        "by_instrument": grouped(all_rows, "instrument_id", min_rows=15),
        "by_event_type": grouped(all_rows, "event_type", min_rows=15),
        "by_fold": [{"fold": f["fold"], **({"n": f["metrics"]["n_scored"],
                                             "model_auc": f["metrics"]["model"].get("roc_auc"),
                                             "brier_skill": f["metrics"].get("brier_skill_vs_baseline")}
                                            if "metrics" in f else {"skipped": f["skipped"]})}
                    for f in fold_records],
        "predictions": all_rows,
    }
    result["result_digest"] = digest(result)
    return result


def digest(result: Dict[str, Any]) -> str:
    payload = {k: v for k, v in result.items() if k != "result_digest"}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     default=str).encode("utf-8")).hexdigest()
