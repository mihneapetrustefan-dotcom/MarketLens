"""
tests/safety/test_m08_actions_manifest.py
-------------------------------------------
M08 (A6, owner decision D-M08-10): every action is pinned to a Node-24 release
and `docs/quanonic/ci/ACTIONS_PINS.md` keeps the manifest honest:

  * every 40-hex SHA used in a workflow appears in the manifest's current-pins
    table, with its action, version and runtime `node24`;
  * every row of that table is used by at least one workflow (no stale row);
  * the manifest and the M05 pin table (`PINNED_ACTIONS`) agree;
  * no workflow still uses a superseded Node-20 pin.

Static (reads the workflow files and the manifest); data-free; runs in CI.
"""
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from tests.safety.test_m05_action_pinning import PINNED_ACTIONS, USES, _text, _workflows  # noqa: E402

MANIFEST = os.path.join(ROOT, "docs", "quanonic", "ci", "ACTIONS_PINS.md")
ROW = re.compile(r"^\|\s*`(?P<action>[\w.-]+/[\w.-]+)`\s*\|\s*(?P<version>v[\d.]+)[^|]*\|\s*`(?P<sha>[0-9a-f]{40})`\s*\|"
                 r"\s*`(?P<runtime>node\d+)`\s*\|")
NODE20_PINS = {"11d5960a326750d5838078e36cf38b85af677262", "a26af69be951a213d495a4c3e4e4022e16d87065",
               "ea165f8d65b6e75b540449e92b4886f43607fa02"}


def manifest_current_rows():
    with open(MANIFEST, encoding="utf-8") as fh:
        text = fh.read()
    current = text.split("## Current pins", 1)[1].split("\n## ", 1)[0]
    return [m.groupdict() for m in (ROW.match(line) for line in current.splitlines()) if m]


def used_pins():
    pins = {}
    for name in _workflows():
        for line in _text(name).splitlines():
            match = USES.match(line)
            if match and not match.group(1).startswith("./"):
                action, _, sha = match.group(1).partition("@")
                pins.setdefault((action, sha), set()).add(name)
    return pins


class TestActionsManifest(unittest.TestCase):
    def test_the_manifest_parses(self):
        rows = manifest_current_rows()
        self.assertEqual(len(rows), 3)

    def test_every_used_sha_is_in_the_manifest_as_node24(self):
        rows = {(r["action"], r["sha"]): r for r in manifest_current_rows()}
        for (action, sha), files in used_pins().items():
            self.assertIn((action, sha), rows, f"{action}@{sha} used in {sorted(files)} but not in ACTIONS_PINS.md")
            self.assertEqual(rows[(action, sha)]["runtime"], "node24", action)

    def test_every_manifest_row_is_used(self):
        used = set(used_pins())
        for row in manifest_current_rows():
            self.assertIn((row["action"], row["sha"]), used, row)

    def test_the_manifest_agrees_with_the_m05_pin_table(self):
        for row in manifest_current_rows():
            sha, tag, release = PINNED_ACTIONS[row["action"]]
            self.assertEqual(row["sha"], sha)
            self.assertEqual(row["version"], release)
            self.assertTrue(release.startswith(tag + "."))

    def test_no_node20_pin_remains(self):
        for (action, sha), files in used_pins().items():
            self.assertNotIn(sha, NODE20_PINS, (action, sorted(files)))


if __name__ == "__main__":
    unittest.main()
