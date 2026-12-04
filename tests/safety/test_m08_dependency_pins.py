"""
tests/safety/test_m08_dependency_pins.py
-----------------------------------------
M08 (A4, owner decision O-M07b-1 "Pin numpy explicitly"). numpy was a
transitive dependency of pandas, so CI installed whatever pip resolved on the
day. It is now pinned in `requirements.txt`; this module keeps it that way:

  * numpy is listed with an exact `==X.Y.Z` pin;
  * every requirement line is an exact pin (no ranges, no bare names), as the
    file's own header requires;
  * the M07b import guard (tests/safety/test_m07b_requirements_cover_imports)
    still holds: numpy now resolves to a LISTED distribution directly, and
    removing the numpy line would still be covered by pandas (the documented
    hard dependency), so the M07b mapping stays accurate and is not weakened.

Static (reads requirements.txt only); data-free; runs in CI.
"""
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from tests.safety import test_m07b_requirements_cover_imports as m07b  # noqa: E402

EXACT = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==(\d+(?:\.\d+)*)$")


def _lines():
    with open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8") as handle:
        for raw in handle.read().splitlines():
            line = raw.split("#", 1)[0].strip()
            if line:
                yield line


class TestDependencyPins(unittest.TestCase):
    def test_numpy_is_pinned_exactly(self):
        pins = {EXACT.match(line).group(1).lower(): EXACT.match(line).group(2)
                for line in _lines() if EXACT.match(line)}
        self.assertIn("numpy", pins)
        self.assertRegex(pins["numpy"], r"^\d+\.\d+\.\d+$")

    def test_every_requirement_is_an_exact_pin(self):
        loose = [line for line in _lines() if not EXACT.match(line)]
        self.assertEqual(loose, [], "requirements.txt lines that are not exact pins: %s" % loose)

    def test_the_m07b_guard_still_covers_numpy(self):
        text = m07b._requirements()
        self.assertNotIn("numpy", m07b.missing_from(text))
        without_numpy = "\n".join(line for line in text.splitlines()
                                  if not line.strip().lower().startswith("numpy"))
        # pandas declares numpy as a hard dependency: still covered, as M07b documented.
        self.assertNotIn("numpy", m07b.missing_from(without_numpy))
        self.assertEqual(m07b.PROVIDED_BY.get("numpy"), "pandas")


if __name__ == "__main__":
    unittest.main()
