"""
scripts/build_td29_td30_research_database.py
-------------------------------------------------
Build the point-in-time-correct research artifact (TD-29 + TD-30) from
T7. See src/research/td29_td30_remediation.py and
docs/QUANT_MODELS_TD29_TD30_REMEDIATION_2026_11_10.md.

    PYTHONPATH=src python scripts/build_td29_td30_research_database.py --out <NEW path>.db

SAFETY
  * T7 is opened mode=ro and byte-copied; its hash is checked before and
    after. A different T7 is refused.
  * `--out` must not exist. The build writes `<out>.building`, verifies it
    INDEPENDENTLY, and renames only on PASS. A failed temp is kept.
  * No network, broker, market-data, production or pipeline access.
"""

import argparse
import json
import os
import sys

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, REPO)

from src.research import td29_td30_remediation as rem  # noqa: E402

# M02 (QB-194): the source and the run #19 snapshot are historical artifacts; their
# paths are named by the owner (--source, --run19), never hard-coded defaults.
RUN19_SHA256 = "f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True, help="the T7 research database (required)")
    parser.add_argument("--run19", default=None,
                        help="the run #19 snapshot to hash into the inventory (optional; hashed only)")
    parser.add_argument("--allow-protected-db", action="store_true",
                        help="explicitly accept a protected or historical database path (owner only)")
    parser.add_argument("--out", required=True, help="a NEW .db path")
    parser.add_argument("--report", default=None, help="write the build report JSON to this NEW path")
    args = parser.parse_args()
    from src.safety.protected_paths import RESEARCH_CATEGORIES, allow_from_args, guard_path
    for path in (args.source, args.run19):
        if path:
            guard_path(path, allow_protected=allow_from_args(args, RESEARCH_CATEGORIES), purpose="open the database")

    if args.report and os.path.exists(args.report):
        print(f"REFUSED: report path exists: {args.report}")
        return 1

    extra = []
    RUN19 = args.run19
    if RUN19 and os.path.exists(RUN19):
        run19 = rem.sha256_file(RUN19)
        extra.append(("candle_origin_run19", os.path.basename(RUN19), run19, os.path.getsize(RUN19),
                      "origin of T7's price_candle_cache (hashed only, not opened)",
                      "matches recorded hash" if run19 == RUN19_SHA256 else "HASH DIFFERS FROM RECORD"))
        if run19 != RUN19_SHA256:
            print("REFUSED: run #19 snapshot hash differs from the record")
            return 1

    try:
        report = rem.build(args.source, args.out, REPO, extra_inventory=extra)
    except rem.BuildRefused as refusal:
        print(f"REFUSED: {refusal}")
        return 1

    print(json.dumps({k: v for k, v in report.items() if k not in ("fingerprint",)}, indent=1, default=str))
    print("logical fingerprint:", report["fingerprint"]["logical_fingerprint"])
    if args.report:
        with open(args.report, "x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=1, sort_keys=True, default=str)
        print("report:", args.report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
