#!/usr/bin/env python3
"""
scripts/build_pit_labels.py
---------------------------------
Stage 6b of the research pipeline: POINT-IN-TIME labels and pre-event
baselines (`pit-session-v1` / `pit-study-v1`), written beside the legacy
ones. Opt-in and additive.

WHERE IT SITS
-----------------
    cache prices -> build_event_studies -> build_research_observations
        -> [ build_pit_labels ] -> compute_features -> train_models ...

It reads `research_observations` (for each observation's instrument and
information cutoff -- the SAME cutoff the feature stage uses) and
`price_candle_cache`. It writes ONLY `pit_event_labels`,
`pit_event_baselines` and `pit_label_revisions`.

WHAT IT DOES NOT TOUCH
--------------------------
`event_studies`, `event_study_*`, `research_labels` and
`research_features` are never written. The legacy labels remain exactly
as stage 5/6 produced them; training reads the point-in-time labels only
when asked to (`train_models.py --label-version pit-session-v1`).

It never contacts a price provider, and it produces no d20 label (the
target of the protected D20 experiment).

    python scripts/build_pit_labels.py            # dry run: counts only
    python scripts/build_pit_labels.py --apply
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db
from src.data_access.pit_schema import initialize_pit_schema
from src.impact import pit_study
from src.impact.session_labels import BENCHMARK_ID, LABEL_DEFINITION
from src.marketdata.price_basis import PriceBasisGuard



def _parse(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def build(conn: sqlite3.Connection, limit: Optional[int] = None) -> Dict:
    """Compute every study in memory. Reads only; returns studies and a report."""
    rows = conn.execute(
        "SELECT observation_id, event_id, instrument_id, information_cutoff "
        "FROM research_observations WHERE information_cutoff IS NOT NULL "
        "ORDER BY information_cutoff DESC, observation_id").fetchall()
    if limit:
        rows = rows[:limit]

    guard = PriceBasisGuard(conn)
    series: Dict[str, pit_study.Series] = {}

    def series_for(instrument_id: str) -> pit_study.Series:
        if instrument_id not in series:
            series[instrument_id] = pit_study.Series(instrument_id, pit_study.load_daily(conn, instrument_id))
        return series[instrument_id]

    benchmark = series_for(BENCHMARK_ID)
    studies: List[pit_study.PitStudy] = []
    status = Counter()
    reasons = Counter()
    categories = Counter()
    baselines = Counter()
    undated = 0
    for observation_id, event_id, instrument_id, cutoff_text in rows:
        cutoff = _parse(cutoff_text)
        if cutoff is None or not instrument_id:
            undated += 1
            continue
        study = pit_study.build_study(observation_id, event_id, cutoff, series_for(instrument_id),
                                      benchmark, guard)
        studies.append(study)
        categories[pit_study.cutoff_category(cutoff)] += 1
        baselines["eligible" if study.baseline.eligible else "ineligible"] += 1
        for window in study.windows:
            status[(window.window_name, window.status)] += 1
            if window.status == pit_study.STATUS_EXCLUDED:
                reasons[window.exclusion_reason] += 1

    not_final = sum(len(s.not_final) for s in series.values())
    report = {
        "methodology": pit_study.METHODOLOGY,
        "observations": len(studies), "undated_or_no_instrument": undated,
        "instruments": len(series) - 1,
        "status_by_window": {f"{w}:{s}": n for (w, s), n in sorted(status.items())},
        "exclusion_reasons": dict(reasons.most_common()),
        "cutoff_categories": dict(sorted(categories.items())),
        "legacy_base_leak_observations": sum(categories[c] for c in pit_study.LEGACY_LEAK_CATEGORIES),
        "baselines": dict(baselines),
        "daily_bars_not_final": not_final,
        "daily_bars_unresolved_availability": sum(s.unresolved for s in series.values()),
        "instruments_with_basis_break": sorted(i for i in series if guard.breaks(i)),
    }
    return {"studies": studies, "report": report}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_db_arguments(parser)
    parser.add_argument("--limit", type=int, default=None, help="Max observations, newest first.")
    parser.add_argument("--json", action="store_true", help="Print the report as JSON.")
    parser.add_argument("--apply", action="store_true",
                        help="Actually write. Without this the script is a dry run.")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"EROARE: baza nu exista: {args.db}")
        return 1
    conn = resolve_db(args.db, apply=args.apply, allow_protected=allow_from_args(args), scratch=True)
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_observations'"
                    ).fetchone() is None:
        print("Nicio observatie de cercetare: ruleaza intai build_research_observations.py.")
        conn.close()
        return 2

    started = time.time()
    result = build(conn, args.limit)
    report = result["report"]
    report["seconds"] = round(time.time() - started, 3)

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"Etichete point-in-time ({LABEL_DEFINITION}, {pit_study.PIT_STUDY_VERSION})")
        print(f"Observatii: {report['observations']:,}  instrumente: {report['instruments']:,}  "
              f"({report['seconds']}s)")
        print("Stare pe fereastra:")
        for key, count in report["status_by_window"].items():
            print(f"  {key:22s} {count:>7,}")
        if report["exclusion_reasons"]:
            print("Motive de excludere:")
            for reason, count in report["exclusion_reasons"].items():
                print(f"  {count:>7,}  {reason}")
        print(f"Categorii de cutoff: {report['cutoff_categories']}")
        print(f"Observatii la care studiul vechi folosea inchiderea zilei evenimentului ca baza: "
              f"{report['legacy_base_leak_observations']:,}")
        print(f"Bare zilnice nefinale (preluate inainte de inchidere): {report['daily_bars_not_final']:,}")
        if report["instruments_with_basis_break"]:
            print(f"Instrumente cu ruptura de baza de pret: {report['instruments_with_basis_break']}")

    if not args.apply:
        print("DRY RUN — nimic nu a fost scris. Adaugati --apply pentru a scrie.")
        conn.close()
        return 0

    initialize_pit_schema(conn)
    counts = pit_study.persist(conn, result["studies"])
    conn.commit()
    conn.close()
    print(f"SCRIS: {counts['written']:,} etichete, {counts['baselines']:,} linii de baza; "
          f"{counts['kept_resolved']:,} etichete rezolvate pastrate neschimbate; "
          f"{counts['revisions']:,} diferente la recalculare inregistrate")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        raise SystemExit(main())
