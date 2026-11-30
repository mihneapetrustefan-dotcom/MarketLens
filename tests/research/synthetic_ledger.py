"""
tests/research/synthetic_ledger.py
-----------------------------------------------------------
A synthetic protected-test ledger for tests (Mission M02, QB-202;
owner decision D-NEW-CI-LEDGER, option (a)).

No test opens research/protected_tests/ledger.jsonl. Tests that exercise
code whose default is `protected_ledger.DEFAULT_LEDGER` point that
module attribute at a temporary file written here, with the D20 test
registered and unspent. The functions in `protected_ledger` read
`DEFAULT_LEDGER` at call time, so the patch reaches every default.

Checks that genuinely need the REAL ledger live in the owner-run command
`scripts/audit_protected_ledger.py`, outside unittest discovery.
"""

import os
import shutil
import tempfile
from unittest import mock

from src.research import protected_ledger as L

D20_TEST_ID = "exp-d20-reversal-anchor-v2-protected"


def write_synthetic_ledger(path: str, fingerprint: str = "synthetic-fingerprint") -> str:
    """A valid hash-chained ledger: the D20 test REGISTERED, nothing spent."""
    L.register(D20_TEST_ID, fingerprint, {"preregistration_commit": "synthetic"}, path)
    return path


class SyntheticLedger:
    """Point `protected_ledger.DEFAULT_LEDGER` at a temporary synthetic ledger."""

    def __init__(self, fingerprint: str = "synthetic-fingerprint"):
        self.fingerprint = fingerprint
        self.dir = None
        self.path = None
        self._patcher = None

    def start(self) -> str:
        self.dir = tempfile.mkdtemp(prefix="synthetic_ledger_")
        self.path = os.path.join(self.dir, "ledger.jsonl")
        write_synthetic_ledger(self.path, self.fingerprint)
        self._patcher = mock.patch.object(L, "DEFAULT_LEDGER", self.path)
        self._patcher.start()
        return self.path

    def stop(self) -> None:
        if self._patcher is not None:
            self._patcher.stop()
            self._patcher = None
        if self.dir is not None:
            shutil.rmtree(self.dir, ignore_errors=True)
            self.dir = None
