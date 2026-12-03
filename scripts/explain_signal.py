"""
scripts/explain_signal.py
-----------------------------
READ-ONLY: what produced a signal, as recorded when it was made
(Mission M04, Phase 4, P2; `src/signals/provenance.py`).

    python scripts/explain_signal.py --db <copy> --explain <signal_id> [--json]

Prints the signal, its recorded provenance (strategy and validation
configuration, identity version, each contributing prediction with its model,
label definition, evaluation contract, model status and selection policy at
prediction time) and its lifecycle. A signal written before M04 is reported as
"provenance not recorded (pre-M04)"; nothing is reconstructed.

Opened through the M02 guard read-only (`apply=False`: `mode=ro`) with
`PRAGMA query_only`. Exit 0 = explained (also for an unknown or pre-M04
signal), 2 = refused by the guard or missing arguments.
"""

from __future__ import annotations

import argparse
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.data_access.connection import open_pipeline_db  # noqa: E402
from src.safety.protected_paths import add_db_arguments, allow_from_args  # noqa: E402
from src.signals.provenance import as_json, explain_signal, format_explanation  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Explain one signal from its recorded provenance (read-only).")
    add_db_arguments(parser, help_text="database to read (required; opened read-only)")
    parser.add_argument("--explain", required=True, metavar="SIGNAL_ID", help="the signal to explain")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args(argv)
    conn = open_pipeline_db(args.db, apply=False, allow_protected=allow_from_args(args))
    try:
        conn.execute("PRAGMA query_only = ON")
        explanation = explain_signal(conn, args.explain)
    finally:
        conn.close()
    print(as_json(explanation) if args.json else format_explanation(explanation))
    return 0


if __name__ == "__main__":
    sys.exit(main())
