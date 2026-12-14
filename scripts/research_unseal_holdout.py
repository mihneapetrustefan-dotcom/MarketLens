"""
scripts/research_unseal_holdout.py
----------------------------------
M10A A8 (E9): the ONE-TIME unseal of the Stage B holdout (2025-12-01 .. 2026-11-30, US/Eastern)
for ONE pre-registration hash. OWNER-RUN ONLY, in a later mission: it is never run on a real
store in M10A, and no workflow runs it.

    python scripts/research_unseal_holdout.py --store PATH --prereg-sha256 HASH \
        --i-understand-this-is-one-time

Before it writes, it checks that:
* the store is a research store migrated to research-store-v2;
* HASH is 64 hex characters and is the LATEST pre-registration hash recorded in the store
  (`rs_prereg_registry`, recorded when M10B starts) and equals the hash (`prereg-hash-v1`) of the
  committed pre-registration file now, which has no uncommitted change (no other file can be named);
* the holdout was never unsealed for HASH (a second unseal for the same hash is refused).
It prints the consequences, then appends ONE row to `rs_unseal_log` (through the writer).

Exit codes: 0 unsealed; 2 refused (the message names the rule).
"""

from __future__ import annotations

import argparse
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.research_store import location  # noqa: E402
from src.research_store.holdout import HOLDOUT_END, HOLDOUT_START, SEAL_VERSION, UnsealToken  # noqa: E402
from src.research_store.prereg import PREREG_RELPATH, current_prereg_sha256, prereg_uncommitted  # noqa: E402

TOOL_VERSION = "research-unseal-holdout-v1"
ACKNOWLEDGEMENT = "i-understand-this-is-one-time"
EXIT_OK, EXIT_REFUSED = 0, 2


def consequences(prereg_sha256: str) -> str:
    return "\n".join([
        f"UNSEAL {SEAL_VERSION}: holdout {HOLDOUT_START.isoformat()} .. {HOLDOUT_END.isoformat()} (US/Eastern dates)",
        f"  pre-registration hash: {prereg_sha256[:12]}... ({PREREG_RELPATH})",
        "  Consequences:",
        "  * this is ONE-TIME: a second unseal for this hash is refused, for ever;",
        "  * holdout prices, returns and outcomes become readable ONLY for runs under this exact hash;",
        "  * any change to the pre-registration is a new version with a new hash, which stays sealed",
        "    and is counted in the variant registry (E10);",
        "  * the holdout result is final for this pre-registration: re-running with other choices is",
        "    a new hypothesis, not a second look at the same one;",
        "  * the row appended to rs_unseal_log cannot be deleted (append-only store).",
    ])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--store", required=True)
    parser.add_argument("--prereg-sha256", required=True)
    parser.add_argument("--i-understand-this-is-one-time", dest="acknowledged", action="store_true")
    args = parser.parse_args(argv)

    digest = args.prereg_sha256.strip().lower()
    if not args.acknowledged:
        print("REFUSED: the unseal needs --i-understand-this-is-one-time", file=sys.stderr)
        return EXIT_REFUSED
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        print("REFUSED: --prereg-sha256 must be 64 hex characters", file=sys.stderr)
        return EXIT_REFUSED

    from src.research_store.reader import ResearchStoreReadError
    from src.research_store.reader_v2 import ResearchStoreReaderV2
    from src.research_store.writer import ResearchStoreError, ResearchStoreWriter
    try:
        location.guard_store_path(args.store, purpose="open")
        if not os.path.isfile(args.store):
            raise ResearchStoreReadError("no research store at that path")
        with ResearchStoreReaderV2(args.store) as reader:
            recorded = [r["prereg_sha256"] for r in reader.recorded_preregs()]
            already = reader.unsealed_for(UnsealToken(digest))
    except (ResearchStoreReadError, location.ResearchStoreLocationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    if not recorded:
        print("REFUSED: no pre-registration hash is recorded in the store (M10B has not started)", file=sys.stderr)
        return EXIT_REFUSED
    if recorded[-1] != digest:
        print("REFUSED: the hash is not the latest pre-registration hash recorded in the store", file=sys.stderr)
        return EXIT_REFUSED
    problem = prereg_uncommitted()
    if problem:
        print(f"REFUSED: {problem}", file=sys.stderr)
        return EXIT_REFUSED
    if current_prereg_sha256() != digest:
        print("REFUSED: the pre-registration file does not match the hash", file=sys.stderr)
        return EXIT_REFUSED
    if already:
        print("REFUSED: the holdout was already unsealed for this pre-registration hash", file=sys.stderr)
        return EXIT_REFUSED

    print(consequences(digest))
    try:
        with ResearchStoreWriter(args.store) as writer:
            writer.record_unseal(prereg_sha256=digest, acknowledgement=ACKNOWLEDGEMENT, tool_version=TOOL_VERSION)
    except ResearchStoreError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    print("UNSEALED: one row appended to rs_unseal_log")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
