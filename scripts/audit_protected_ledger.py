"""
scripts/audit_protected_ledger.py
-------------------------------------------
Owner-run check of the REAL protected-test ledger (Mission M02, QB-202;
owner decision D-NEW-CI-LEDGER, option (a)).

These checks used to run inside unittest (tests/research/
test_protected_ledger.py::TestTheRealLedger and test_research_integrity_
25_9d.py::test_the_real_ledger_reads_d20_unconsumed), which meant every CI
run on GitHub opened, parsed and hash-verified the ledger. They now live
here, outside unittest discovery (the file name does not match test_*.py),
and run only when the owner types the command:

    python scripts/audit_protected_ledger.py --ledger research/protected_tests/ledger.jsonl

There is no default path. Under MARKETLENS_TEST_HERMETIC=1 the guard
refuses the real ledger, so no test can call this by accident. The
command only reads; it never appends.

Checks:
  1. the hash chain is intact (`protected_ledger.verify`);
  2. the D20 protected test is REGISTERED and NOT_CONSUMED (§13);
  3. its registered spec fingerprint equals `validate_d20_reversal.fingerprint()`;
  4. its registration records preregistration commit 754a7bd.

Exit status: 0 all checks pass, 1 a check failed, 2 refused (no path,
hermetic mode, unreadable ledger).
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.research import protected_ledger as L  # noqa: E402
from src.safety.protected_paths import guard_path  # noqa: E402

EXPECTED_PREREGISTRATION_COMMIT = "754a7bd"


def check(ledger_path: str) -> list:
    """(name, passed, detail) for every check; reads the ledger, never writes it."""
    import scripts.validate_d20_reversal as V

    results = []
    try:
        L.verify(ledger_path)
        results.append(("hash chain intact", True, ""))
    except L.LedgerError as error:
        results.append(("hash chain intact", False, str(error)))
        return results
    status = L.status(V.EXPERIMENT_ID, ledger_path)
    results.append(("D20 test registered and unconsumed", status["state"] == "NOT_CONSUMED",
                    status["state"]))
    registration = status["registration"] or {}
    results.append(("registered spec fingerprint matches the code",
                    registration.get("spec_fingerprint") == V.fingerprint(), ""))
    results.append(("preregistration commit recorded",
                    registration.get("preregistration_commit") == EXPECTED_PREREGISTRATION_COMMIT,
                    ""))
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Owner-run check of the real protected-test ledger.")
    parser.add_argument("--ledger", required=True,
                        help="path of the protected-test ledger (required; no default)")
    args = parser.parse_args(argv)
    path = guard_path(args.ledger, allow_protected=["ledger"],
                      purpose="read the protected-test ledger")
    if not os.path.isfile(path):
        print(f"REFUSED: ledger {args.ledger} does not exist", file=sys.stderr)
        return 2
    results = check(path)
    for name, passed, detail in results:
        # Only states and booleans are printed: never ledger content.
        print("%-4s %s%s" % ("PASS" if passed else "FAIL", name, f" ({detail})" if detail and not passed else ""))
    return 0 if all(passed for _, passed, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
