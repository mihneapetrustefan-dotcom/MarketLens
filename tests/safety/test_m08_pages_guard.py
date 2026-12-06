"""
tests/safety/test_m08_pages_guard.py
-------------------------------------
M08 (A2): GitHub Pages serves the dashboard from `docs/` on `main`
(owner launch, 2026-12-03). Two static facts keep that working:

  * `docs/.nojekyll` exists and is TRACKED -- without it Pages runs Jekyll,
    which drops files and folders whose names start with `_` and may fail the
    build on Liquid-like text in generated pages;
  * the entry point the dashboard generator writes (`docs/index.html`, the
    default of `scripts/build_dashboard.py` and of run_daily.py's
    REPORT_PATH) exists.

Static checks only (file system and `git ls-files`); data-free; runs in CI.
"""
import os
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

NOJEKYLL = os.path.join("docs", ".nojekyll")
ENTRY = os.path.join("docs", "index.html")


def _git_tracked(relative):
    try:
        out = subprocess.run(["git", "-C", ROOT, "ls-files", "--error-unmatch", "--", relative.replace(os.sep, "/")],
                             capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0 and "not a git repository" in (out.stderr or "").lower():
        return None
    return out.returncode == 0


class TestPagesGuard(unittest.TestCase):
    def test_nojekyll_exists(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, NOJEKYLL)), "docs/.nojekyll is missing")

    def test_nojekyll_is_tracked(self):
        tracked = _git_tracked(NOJEKYLL)
        if tracked is None:
            self.skipTest("not a git work tree (git unavailable)")
        self.assertTrue(tracked, "docs/.nojekyll exists but is not tracked by git")

    def test_the_entry_point_exists(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, ENTRY)), "docs/index.html (Pages entry point) is missing")

    def test_the_generators_write_the_entry_point(self):
        with open(os.path.join(ROOT, "scripts", "build_dashboard.py"), encoding="utf-8") as fh:
            build = fh.read()
        self.assertIn('DEFAULT_PAGE = os.path.join(REPO_ROOT, "docs", "index.html")', build)
        with open(os.path.join(ROOT, "run_daily.py"), encoding="utf-8") as fh:
            daily = fh.read()
        self.assertRegex(daily, r"REPORT_PATH\s*=.*docs.*index\.html")

    def test_no_underscore_names_are_relied_upon_in_docs_root(self):
        # Jekyll would drop them; with .nojekyll they are served, but nothing the
        # dashboard needs may depend on that by accident.
        offenders = [name for name in os.listdir(os.path.join(ROOT, "docs"))
                     if name.startswith("_") and name not in ("_config.yml",)]
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
