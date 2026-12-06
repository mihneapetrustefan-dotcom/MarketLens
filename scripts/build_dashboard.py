"""
scripts/build_dashboard.py
------------------------------
Manually-triggered rebuild of docs/index.html directly from the
database, independent of run_daily.py's own run.

WHY THIS SCRIPT EXISTS SEPARATELY FROM run_daily.py
-----------------------------------------------------
run_daily.py calls the exact same DashboardGenerator (src/dashboard.py)
with the CURRENT run's in-memory extras attached (live prices, the
daily narrative). This script has none of those — it only has the
database — so it renders the terminal DB-only: every phase that is
actually persisted still appears (recommendations, events, impact,
research, models, signals), and the few things that are only ever
computed in-memory during a live run (live prices, the daily summary)
show their honest "unavailable" state instead.

Used by .github/workflows/rebuild_dashboard.yml to refresh the
published dashboard on demand, without waiting for the next scheduled
run_daily.py pass.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# BOTH, and the repo root matters. `src/` alone lets `from dashboard
# import ...` work but breaks every `from src.x import y` a collector
# does. The portfolio collector has carried an `except ImportError`
# fallback for exactly this since Phase 11 -- latent so far, because it
# returns early while `portfolios` is empty, which it is. Phase 25's
# collector needs its import unconditionally, so the cause is fixed
# here rather than a third guard added.
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

from dashboard import DashboardGenerator  # noqa: E402
from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db  # noqa: E402

DEFAULT_PAGE = os.path.join(REPO_ROOT, "docs", "index.html")
WATCHLIST_PATH = os.path.join(REPO_ROOT, "watchlist.txt")


def _load_watchlist():
    if not os.path.exists(WATCHLIST_PATH):
        return None
    with open(WATCHLIST_PATH, encoding="utf-8") as f:
        names = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
    return names or None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_db_arguments(parser)
    parser.add_argument("--out", default=DEFAULT_PAGE)
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"EROARE: baza nu exista: {args.db}")
        return 1

    conn = resolve_db(args.db, apply=False, allow_protected=allow_from_args(args))
    generator = DashboardGenerator()
    page = generator.generate_report(conn=conn, watchlist=_load_watchlist())
    conn.close()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    generator.save_report(page, args.out)

    print(f"Dashboard generat: {args.out} ({len(page):,} caractere)")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        raise SystemExit(main())
