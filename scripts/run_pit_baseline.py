#!/usr/bin/env python3
"""
scripts/run_pit_baseline.py
---------------------------------
The point-in-time research baseline, built in a NEW isolated artifact.

    prices + observation cutoffs  (read-only source)
        -> point-in-time candle features   (pit-availability-v1)
        -> point-in-time labels            (pit-session-v1)
        -> walk-forward validation         (walk-forward-v1, eval-contract-v1)
        -> one artifact with everything needed to re-derive the result

WHAT IT TAKES FROM THE SOURCE, AND WHAT IT NEVER TAKES
----------------------------------------------------------
Copied: `price_candle_cache` (and the vintage checks), the observation
rows (id, event, instrument, cutoff, quality), and the event-report links
used to purge shared information. NOTHING ELSE. In particular it copies
no label, no feature value, no prediction and no outcome: every feature
and every label in the artifact is recomputed there, from prices, under
the point-in-time rules. The source is opened read-only and its hash is
verified again at the end.

GUARDS
----------
* The output must not exist. Nothing is overwritten, ever.
* The source must be DECLARED authorized (`--source-authorized "..."`);
  the statement is stored in the artifact. This script cannot know which
  databases are protected, so it refuses to guess.
* Protected test windows must be stated: `--exclude-window START END`
  (repeatable) drops every observation whose cutoff falls inside a window
  or within `--exclude-margin-days` before it (so no label reaches in), or
  `--no-protected-window` attests there is none. One of the two is
  required.
* `market.return_60d` -- the registered predictor of the protected D20
  experiment -- is never computed. No d20 label is produced.

THIS SCRIPT DOES NOT ESTABLISH AN EDGE BY ITSELF. It reports what the
walk-forward evidence says, including "nothing".

    python scripts/run_pit_baseline.py --source data/some.db \\
        --out research/baselines/pit_baseline_2026_11_13.db \\
        --source-authorized "owner: unprotected snapshot" --no-protected-window
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.data_access.model_schema import initialize_model_schema
from src.data_access.pit_schema import initialize_pit_schema
from src.data_access.price_cache_schema import initialize_price_cache_schema
from src.data_access.research_schema import initialize_research_schema
from src.data_access.walk_forward_schema import initialize_walk_forward_schema, persist_walk_forward
from src.features.engine import FeatureEngine
from src.features.library import build_default_registry
from src.impact import pit_study
from src.impact.session_labels import BENCHMARK_ID, LABEL_DEFINITION
from src.marketdata.candle_availability import AVAILABILITY_RULE_VERSION
from src.marketdata.price_basis import BASIS_RULE_VERSION, PriceBasisGuard, audit as basis_audit
from src.modeling import dataset as training_dataset
from src.modeling import evaluation as ev
from src.modeling import walk_forward as wf
from src.research.td29_td30_remediation import (
    PHASE8_CANDLE_FEATURES, PROTECTED_FEATURE, CachedCandle, recompute_phase8,
)

BASELINE_VERSION = "pit-baseline-v1"
FEATURE_SOURCE = "pit_baseline_recompute_v1"
DEFAULT_LABELS = ("d1.abnormal_return", "d5.abnormal_return")


class Refused(RuntimeError):
    pass


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _parse(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _has(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (table,)).fetchone() is not None


def excluded_by_window(cutoff: datetime, windows: Sequence[Tuple[datetime, datetime]],
                       margin_days: float) -> bool:
    return any(start - timedelta(days=margin_days) <= cutoff <= end for start, end in windows)


def copy_inputs(source: sqlite3.Connection, target: sqlite3.Connection,
                windows: Sequence[Tuple[datetime, datetime]], margin_days: float) -> Dict[str, Any]:
    """Copy prices, observation identities and report links. No label, no feature value."""
    counts: Dict[str, Any] = {}
    rows = source.execute(
        "SELECT instrument_id, interval, timestamp, open, high, low, close, adjusted_close, volume, "
        "source, fetched_at FROM price_candle_cache WHERE interval = '1d'").fetchall()
    target.executemany("INSERT INTO price_candle_cache VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    counts["daily_bars"] = len(rows)
    if _has(source, "price_cache_vintage_checks"):
        checks = source.execute("SELECT * FROM price_cache_vintage_checks").fetchall()
        target.executemany("INSERT INTO price_cache_vintage_checks VALUES (?,?,?,?,?,?,?,?)", checks)
        counts["vintage_checks"] = len(checks)

    kept = dropped = 0
    events = set()
    for row in source.execute(
            "SELECT observation_id, event_id, instrument_id, benchmark_id, event_type, "
            "observation_created_at, information_cutoff, event_cluster_id, quality_level, "
            "dataset_version FROM research_observations WHERE information_cutoff IS NOT NULL"):
        cutoff = _parse(row[6])
        if cutoff is None or excluded_by_window(cutoff, windows, margin_days):
            dropped += 1
            continue
        target.execute(
            "INSERT INTO research_observations (observation_id, event_id, instrument_id, benchmark_id, "
            "event_type, observation_created_at, information_cutoff, event_cluster_id, quality_level, "
            "dataset_version) VALUES (?,?,?,?,?,?,?,?,?,?)", row)
        events.add(row[1])
        kept += 1
    counts["observations"] = kept
    counts["observations_excluded_by_window"] = dropped

    if _has(source, "canonical_event_reports"):
        target.execute("CREATE TABLE canonical_event_reports (canonical_event_id TEXT NOT NULL, "
                       "report_id TEXT NOT NULL, PRIMARY KEY (canonical_event_id, report_id))")
        links = [row for row in source.execute("SELECT canonical_event_id, report_id "
                                               "FROM canonical_event_reports") if row[0] in events]
        target.executemany("INSERT OR IGNORE INTO canonical_event_reports VALUES (?,?)", links)
        counts["event_reports"] = len(links)
        if _has(source, "event_evidence") and links:
            target.execute("CREATE TABLE event_evidence (event_id TEXT NOT NULL, article_id TEXT NOT NULL)")
            wanted = {link[1] for link in links}
            evidence = [row for row in source.execute("SELECT event_id, article_id FROM event_evidence")
                        if row[0] in wanted]
            target.executemany("INSERT INTO event_evidence VALUES (?,?)", evidence)
            counts["event_evidence"] = len(evidence)
    return counts


def recompute_features(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    The existing phase-8 candle feature DEFINITIONS, fed only candles whose
    close (and volume) was published by each observation's cutoff. The
    protected D20 predictor is never computed.
    """
    registry = build_default_registry()
    engine = FeatureEngine(registry)
    candles: Dict[str, List[CachedCandle]] = {}
    for instrument_id, interval, stamp, close, adjusted, volume in conn.execute(
            "SELECT instrument_id, interval, timestamp, close, adjusted_close, volume "
            "FROM price_candle_cache ORDER BY instrument_id, timestamp"):
        moment = _parse(stamp)
        if moment is not None:
            candles.setdefault(instrument_id, []).append(
                CachedCandle(instrument_id, interval, moment, close, adjusted, volume))
    written = Counter()
    rows = []
    calculation = f"existing definition over candles known at the cutoff [inputs: {AVAILABILITY_RULE_VERSION}]"
    for observation_id, instrument_id, cutoff_text in conn.execute(
            "SELECT observation_id, instrument_id, information_cutoff FROM research_observations "
            "ORDER BY observation_id").fetchall():
        cutoff = _parse(cutoff_text)
        result = recompute_phase8(engine, registry, instrument_id, cutoff,
                                  candles.get(instrument_id, []), withhold_protected=True)
        for name in PHASE8_CANDLE_FEATURES:
            if name == PROTECTED_FEATURE:
                continue
            value = result["values"].get(name)
            if value is None or value.value is None:
                continue
            rows.append((observation_id, name, name.split(".")[0], json.dumps(value.value),
                         cutoff.isoformat(), FEATURE_SOURCE, calculation, "v1", 0))
            written[name] += 1
    conn.executemany("INSERT INTO research_features VALUES (?,?,?,?,?,?,?,?,?)", rows)
    return {"values_written": len(rows), "by_feature": dict(sorted(written.items())),
            "never_computed": PROTECTED_FEATURE}


def run(source_path: str, out_path: str, *, authorization: str,
        windows: Sequence[Tuple[datetime, datetime]] = (), margin_days: float = 30.0,
        no_protected_window: bool = False, labels: Sequence[str] = DEFAULT_LABELS,
        config: Optional[wf.WalkForwardConfig] = None,
        created_at: Optional[str] = None) -> Dict[str, Any]:
    """Build the artifact and return the full report. Raises `Refused` before writing anything."""
    if not authorization or not authorization.strip():
        raise Refused("the source must be declared authorized (--source-authorized TEXT)")
    if not windows and not no_protected_window:
        raise Refused("state the protected test window(s) with --exclude-window, or attest there is "
                      "none with --no-protected-window")
    if os.path.exists(out_path):
        raise Refused(f"output exists and will not be overwritten: {out_path}")
    if os.path.abspath(source_path) == os.path.abspath(out_path):
        raise Refused("the output is the source")
    if not os.path.exists(source_path):
        raise Refused(f"no source database at {source_path}")
    for label in labels:
        if label.startswith("d20."):
            raise Refused("d20 labels are reserved for the protected D20 experiment")

    timings: Dict[str, float] = {}
    source_hash = sha256_file(source_path)
    source = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(source_path).replace("\\", "/"), uri=True)
    temporary = out_path + ".building"
    if os.path.exists(temporary):
        raise Refused(f"temporary path exists: {temporary}")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    target = sqlite3.connect(temporary)
    config = config or wf.WalkForwardConfig()
    report: Dict[str, Any] = {"baseline_version": BASELINE_VERSION, "labels": {}}
    try:
        for initialize in (initialize_price_cache_schema, initialize_research_schema,
                           initialize_pit_schema, initialize_model_schema,
                           initialize_walk_forward_schema):
            initialize(target)
        started = time.time()
        report["inputs"] = copy_inputs(source, target, windows, margin_days)
        timings["copy_inputs"] = time.time() - started

        started = time.time()
        report["features"] = recompute_features(target)
        timings["features"] = time.time() - started

        started = time.time()
        guard = PriceBasisGuard(target)
        series: Dict[str, pit_study.Series] = {}

        def series_for(instrument_id):
            if instrument_id not in series:
                series[instrument_id] = pit_study.Series(instrument_id,
                                                         pit_study.load_daily(target, instrument_id))
            return series[instrument_id]

        studies = []
        categories = Counter()
        for observation_id, event_id, instrument_id, cutoff_text in target.execute(
                "SELECT observation_id, event_id, instrument_id, information_cutoff "
                "FROM research_observations ORDER BY information_cutoff, observation_id").fetchall():
            cutoff = _parse(cutoff_text)
            studies.append(pit_study.build_study(observation_id, event_id, cutoff,
                                                 series_for(instrument_id), series_for(BENCHMARK_ID), guard))
            categories[pit_study.cutoff_category(cutoff)] += 1
        stamp = created_at or datetime.now(timezone.utc).isoformat()
        pit_study.persist(target, studies, computed_at=stamp)
        status = Counter()
        reasons = Counter()
        for study in studies:
            for window in study.windows:
                status[f"{window.window_name}:{window.status}"] += 1
                if window.status == pit_study.STATUS_EXCLUDED:
                    reasons[window.exclusion_reason] += 1
        report["label_build"] = {"status_by_window": dict(sorted(status.items())),
                                 "exclusion_reasons": dict(reasons.most_common()),
                                 "cutoff_categories": dict(sorted(categories.items()))}
        report["price_basis"] = {key: value for key, value in basis_audit(target).items()
                                 if key in ("recorded_breaks", "mixed_sources", "suspected_breaks")}
        timings["labels"] = time.time() - started

        versions = {"baseline": BASELINE_VERSION, "label_version": LABEL_DEFINITION,
                    "study": pit_study.PIT_STUDY_VERSION, "availability_rule": AVAILABILITY_RULE_VERSION,
                    "price_basis_rule": BASIS_RULE_VERSION,
                    "feature_policy": training_dataset.PIT_FEATURE_POLICY,
                    "feature_source": FEATURE_SOURCE}
        for label in labels:
            started = time.time()
            names, rows, dataset_report = training_dataset.load_rows(target, label, LABEL_DEFINITION)
            result = wf.run(rows, names, config, versions=dict(versions, label_name=label))
            persist_walk_forward(target, result, label_name=label, label_version=LABEL_DEFINITION,
                                 feature_policy=dataset_report["feature_policy"],
                                 dataset_report=dataset_report, created_at=stamp)
            timings[f"walk_forward:{label}"] = time.time() - started
            report["labels"][label] = {"run_id": result.run_id, "dataset": dataset_report,
                                       "summary": result.summary}

        target.execute("CREATE TABLE baseline_run (key TEXT PRIMARY KEY, value TEXT)")
        inventory = {
            "baseline_version": BASELINE_VERSION, "created_at": stamp,
            "source_name": os.path.basename(source_path), "source_sha256": source_hash,
            "source_size_bytes": str(os.path.getsize(source_path)),
            "source_authorization": authorization.strip(),
            "excluded_windows": json.dumps([[a.isoformat(), b.isoformat()] for a, b in windows]),
            "exclude_margin_days": str(margin_days),
            "no_protected_window_attested": str(bool(no_protected_window)),
            "copied_from_source": "price_candle_cache (1d), observation identities, event-report links",
            "never_copied": "labels, feature values, predictions, outcomes",
            "never_computed": f"{PROTECTED_FEATURE}; any d20 label",
            "versions": json.dumps(versions, sort_keys=True),
            "config": json.dumps(config.as_dict(), sort_keys=True),
        }
        target.executemany("INSERT INTO baseline_run VALUES (?,?)", sorted(inventory.items()))
        target.commit()
        report["provenance"] = inventory
    finally:
        target.close()
        source.close()

    after = sha256_file(source_path)
    if after != source_hash:
        raise Refused(f"THE SOURCE CHANGED during the build; kept {temporary}")
    os.replace(temporary, out_path)
    report["timings_seconds"] = {key: round(value, 3) for key, value in timings.items()}
    report["artifact"] = {"path": out_path, "sha256": sha256_file(out_path),
                          "size_bytes": os.path.getsize(out_path)}
    report["source_sha256_unchanged"] = True
    return report


def headline(report: Dict[str, Any]) -> List[str]:
    """The result in a few plain lines. Says 'nothing' when that is the result."""
    lines = []
    for label, block in report["labels"].items():
        summary = block["summary"]
        lines.append(f"{label}: {block['dataset']['rows']} rows, {summary['folds_valid']} of "
                     f"{summary['folds_planned']} folds valid")
        if not summary["folds_valid"]:
            lines.append("  no out-of-sample evidence: no fold met the minimum sizes")
            continue
        for name, verdict in summary["verdicts"].items():
            pooled = summary["pooled"][name]
            loss = wf.primary_loss(next(m["task"] for m in summary["models"] if m["name"] == name))
            state = "QUALIFIED" if verdict["qualified"] else "not qualified"
            lines.append(f"  {name:12s} {loss} {pooled[loss]:.6f}  {state}"
                         + ("" if verdict["qualified"] else f" ({verdict['reasons'][0]})"))
    qualified = [name for block in report["labels"].values()
                 for name, verdict in block["summary"].get("verdicts", {}).items() if verdict["qualified"]]
    lines.append("RESULT: " + (f"{len(qualified)} model/label pair(s) passed every gate; this is "
                               f"out-of-sample research evidence, not a live result"
                               if qualified else
                               "no model passed the gates: no predictive value is demonstrated"))
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True)
    parser.add_argument("--out", required=True, help="New artifact path. Must not exist.")
    parser.add_argument("--source-authorized", required=True, metavar="TEXT",
                        help="Who authorized this source and why it is not a protected dataset.")
    parser.add_argument("--exclude-window", nargs=2, action="append", default=[],
                        metavar=("START", "END"), help="A protected window (ISO datetimes). Repeatable.")
    parser.add_argument("--exclude-margin-days", type=float, default=30.0)
    parser.add_argument("--no-protected-window", action="store_true",
                        help="Attest that the source contains no protected test window.")
    parser.add_argument("--labels", default=",".join(DEFAULT_LABELS))
    parser.add_argument("--folds", type=int, default=wf.WalkForwardConfig.n_folds)
    parser.add_argument("--min-train", type=int, default=wf.WalkForwardConfig.min_train)
    parser.add_argument("--min-test", type=int, default=wf.WalkForwardConfig.min_test)
    parser.add_argument("--bootstrap", type=int, default=wf.WalkForwardConfig.bootstrap)
    args = parser.parse_args()

    windows = []
    for start, end in args.exclude_window:
        first, last = _parse(start), _parse(end)
        if first is None or last is None or last < first:
            print(f"REFUSED: not a valid window: {start} .. {end}")
            return 1
        windows.append((first, last))
    config = wf.WalkForwardConfig(n_folds=args.folds, min_train=args.min_train,
                                  min_test=args.min_test, bootstrap=args.bootstrap)
    try:
        report = run(args.source, args.out, authorization=args.source_authorized, windows=windows,
                     margin_days=args.exclude_margin_days, no_protected_window=args.no_protected_window,
                     labels=[name.strip() for name in args.labels.split(",") if name.strip()],
                     config=config)
    except Refused as error:
        print(f"REFUSED: {error}")
        return 1
    summary_path = args.out + ".summary.json"
    with open(summary_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True, default=str)
    print(f"Artifact : {report['artifact']['path']}  sha256 {report['artifact']['sha256']}")
    print(f"Summary  : {summary_path}")
    print(f"Timings  : {report['timings_seconds']}")
    for line in headline(report):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
