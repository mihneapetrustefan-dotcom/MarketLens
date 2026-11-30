"""
scripts/verify_td29_td30_research_database.py
-------------------------------------------------
Independently verify a TD-29/TD-30 research artifact against T7.
Read-only on both. Exit 0 on PASS, 1 on any FAIL.

    PYTHONPATH=src python scripts/verify_td29_td30_research_database.py --artifact <db>
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from src.research import td29_td30_verifier as verifier  # noqa: E402

# M02 (QB-194): the source is named by the owner (--source); no hard-coded default.
EXPECTED_T7_SHA256 = "00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--artifact", required=True)
    parser.add_argument("--source", required=True, help="the T7 research database (required)")
    parser.add_argument("--allow-protected-db", action="store_true",
                        help="explicitly accept a protected or historical database path (owner only)")
    parser.add_argument("--json", action="store_true", help="print the full result as JSON")
    args = parser.parse_args()
    from src.safety.protected_paths import RESEARCH_CATEGORIES, allow_from_args, guard_path
    for path in (args.artifact, args.source):
        guard_path(path, allow_protected=allow_from_args(args, RESEARCH_CATEGORIES), purpose="open the database")
    result = verifier.verify(args.artifact, args.source, expected_source_sha256=EXPECTED_T7_SHA256)
    if args.json:
        print(json.dumps(result, indent=1, default=str))
    else:
        for check in result["checks"]:
            detail = check["detail"]
            text = json.dumps(detail, default=str) if not isinstance(detail, str) else detail
            print(f"  {check['status']:4s}  {check['check']:70s} {text[:110]}")
        print(f"\n{result['verifier']}: {result['status']}  "
              f"({len(result['checks'])} checks, {result['fail_count']} FAIL)")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
