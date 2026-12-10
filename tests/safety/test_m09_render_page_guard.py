"""
M09 A9.6 (M08 review finding F12): `DashboardGenerator.render_page` refuses a
payload that `public-view-v1` has not projected, whoever calls it.

Accepted: `build_payload` (the projection). Refused: the full payload, a
forged marker over owner-only content, and a projected payload into which an
owner-only field, a per-instrument memory pattern, a rating-change sentence
or a person name was put back. The refusal names keys, never values.

Synthetic, in-memory databases only.
"""

import copy
import os
import re
import sqlite3
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _path in (ROOT, os.path.join(ROOT, "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from src import dashboard as dash  # noqa: E402
from src.dashboard import DashboardGenerator  # noqa: E402

PLANT = "ZZQT"


class TestRenderPageRefusesUnprojectedPayloads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = DashboardGenerator()
        cls.full = cls.gen.build_full_payload(conn=sqlite3.connect(":memory:"))
        cls.public = cls.gen.build_payload(conn=sqlite3.connect(":memory:"))

    def refused(self, payload):
        with self.assertRaises(dash.UnprojectedPayload) as caught:
            self.gen.render_page(payload)
        self.assertNotIn(PLANT, str(caught.exception))
        return str(caught.exception)

    def test_the_projection_is_accepted(self):
        self.assertEqual(dash.public_view_problems(self.public), [])
        html = self.gen.render_page(self.public)
        self.assertIn('id="ml-public-notice"', html)

    def test_the_full_payload_is_refused(self):
        message = self.refused(self.full)
        self.assertIn("no public-view-v1 marker", message)
        self.assertIn("owner-only content present", message)

    def test_a_forged_marker_over_owner_only_content_is_refused(self):
        forged = copy.deepcopy(self.full)
        forged["meta"]["public_view"] = {"version": dash.PUBLIC_VIEW_VERSION}
        message = self.refused(forged)
        self.assertNotIn("marker", message)
        self.assertIn("owner-only content present", message)

    def test_content_put_back_into_a_projected_payload_is_refused(self):
        section, field = sorted(dash.OWNER_ONLY_FIELDS)[0]
        cases = {
            "owner-only field": lambda p: p.setdefault(section, {}).__setitem__(field, [[PLANT]]),
            "owner-only section": lambda p: p.__setitem__(sorted(dash.OWNER_ONLY_SECTIONS)[0], {"x": PLANT}),
            "per-instrument memory pattern": lambda p: p.setdefault("memory", {}).__setitem__(
                "top_patterns", [["instrument=" + PLANT, "{}"]]),
            "rating-change sentence": lambda p: p["meta"].__setitem__(
                "daily_summary", f"Upgraded since last check: {PLANT} Corp."),
            "person name": lambda p: p.setdefault("researchlab", {}).__setitem__(
                "by_actor", [[PLANT + " Person", 3]]),
        }
        for label, plant in cases.items():
            with self.subTest(label):
                payload = copy.deepcopy(self.public)
                plant(payload)
                self.refused(payload)

    def test_anything_but_an_object_is_refused(self):
        for payload in (None, [], "x"):
            with self.subTest(payload=payload):
                self.assertEqual(dash.public_view_problems(payload), ["the payload is not an object"])

    def test_generate_report_still_renders(self):
        html = self.gen.generate_report(conn=sqlite3.connect(":memory:"))
        self.assertIn("__DATA_JSON__", dash.PAGE_TEMPLATES["terminal"])
        self.assertNotIn("__DATA_JSON__", html)

    def test_only_render_page_calls_the_unchecked_fill(self):
        calls = []
        for top in ("src", "scripts"):
            for folder, _dirs, files in os.walk(os.path.join(ROOT, top)):
                for name in files:
                    if not name.endswith(".py"):
                        continue
                    path = os.path.join(folder, name)
                    with open(path, encoding="utf-8", errors="replace") as handle:
                        for line in handle:
                            if "_render_unchecked(" in line and not re.match(r"\s*def _render_unchecked\(", line):
                                calls.append((os.path.relpath(path, ROOT).replace("\\", "/"), line.strip()))
        self.assertEqual(calls, [("src/dashboard.py", "return self._render_unchecked(data, template)")])


if __name__ == "__main__":
    unittest.main()
