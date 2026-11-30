"""
tests
---------
Every test process is hermetic unless the owner opts in explicitly
(Mission M02, WP-1; src/safety/protected_paths.py).

Without MARKETLENS_ALLOW_PROTECTED_TESTS=1 this package forces
MARKETLENS_TEST_HERMETIC=1, so any attempt to resolve a protected path
(the two databases, data/capture/, research/protected_tests/,
docs/recovery/) raises, here and in every subprocess a test starts.
With the opt-in, the hermetic flag is left as the caller set it; the
protected-touching tests still run only when it is not "1".
"""

import os

if os.environ.get("MARKETLENS_ALLOW_PROTECTED_TESTS", "").strip() != "1":
    os.environ["MARKETLENS_TEST_HERMETIC"] = "1"
