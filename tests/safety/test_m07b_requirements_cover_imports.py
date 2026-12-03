"""
tests/safety/test_m07b_requirements_cover_imports.py
------------------------------------------------------
M07b (CI parity). Two regressions that only the GitHub runner saw:

1. `requirements.txt` did not list PyYAML, which four test modules import at
   module level (`import yaml`): the runner, which installs exactly
   `requirements.txt`, failed to import them. GUARD: every third-party module
   imported anywhere in `src/`, `scripts/`, `tests/` or a root `*.py` must map
   to a distribution listed in `requirements.txt` (directly, or through a
   documented hard dependency of a listed one), unless it is a documented
   OPTIONAL import that is always guarded by `try/except ImportError`.
2. `scripts/signal_horizon_status.py --scenario` (fixtures only) required
   `--db` since M02. Scenario mode opens no database, so it is now the one mode
   that runs without `--db`; every other mode still requires it, and a
   protected `--db` is still refused.

The import guard is a STATIC check (`ast`, import names only; no module is
imported or executed). The pinned T7/T8 files and the V4/T7 study code are
never parsed (by name); the protected-touching test modules are parsed for
their import names only.
"""
import ast
import contextlib
import hashlib
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

#: Import name -> distribution name, where they differ.
IMPORT_TO_DISTRIBUTION = {
    "yaml": "PyYAML",
}
#: Import name -> the LISTED distribution that provides it as a hard dependency.
#: numpy: pandas (pinned in requirements.txt) declares numpy as a required
#: dependency, so `pip install -r requirements.txt` always installs it.
PROVIDED_BY = {
    "numpy": "pandas",
}
#: Optional third-party imports: allowed to be absent from requirements.txt
#: ONLY if every import of them is inside `try: … except ImportError` (or
#: ModuleNotFoundError). Empty today: every third-party import is listed.
OPTIONAL_GUARDED = set()

#: Never parsed: the pinned T7/T8 files and the V4/T7 study code (by name).
NEVER_PARSED = re.compile(r"(t7|t8|v4_)", re.I)
NEVER_PARSED_FILES = {"first_baseline.py"}


def _normalise(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_names(text):
    names = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", line)
        if match:
            names.add(_normalise(match.group(1)))
    return names


def _first_party():
    names = {f[:-3] for f in os.listdir(ROOT) if f.endswith(".py")}
    names |= {"src", "scripts", "tests", "config", "deploy"}
    for folder in ("src", "scripts"):
        for entry in os.listdir(os.path.join(ROOT, folder)):
            if entry.endswith(".py"):
                names.add(entry[:-3])
            elif os.path.isdir(os.path.join(ROOT, folder, entry)) and not entry.startswith(("_", ".")):
                names.add(entry)
    return names


def _source_files():
    files = [f for f in os.listdir(ROOT) if f.endswith(".py")]
    for top in ("src", "scripts", "tests"):
        for directory, dirs, names in os.walk(os.path.join(ROOT, top)):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in names:
                if not name.endswith(".py") or NEVER_PARSED.search(name) or name in NEVER_PARSED_FILES:
                    continue
                files.append(os.path.relpath(os.path.join(directory, name), ROOT).replace("\\", "/"))
    return sorted(files)


def third_party_imports():
    """{top-level module: {file: True if EVERY import of it there is guarded by try/except ImportError}}."""
    first_party = _first_party()
    found = {}
    for rel in _source_files():
        with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as handle:
            tree = ast.parse(handle.read())
        guarded_ids = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Try) and any(
                    handler.type is not None
                    and re.search(r"\b(ImportError|ModuleNotFoundError)\b", ast.unparse(handler.type))
                    for handler in node.handlers):
                for statement in node.body:
                    guarded_ids.update(id(sub) for sub in ast.walk(statement))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules = [node.module.split(".")[0]]
            else:
                continue
            for module in modules:
                if module == "__future__" or module in sys.stdlib_module_names or module in first_party:
                    continue
                per_file = found.setdefault(module, {})
                per_file[rel] = per_file.get(rel, True) and id(node) in guarded_ids
    return found


def missing_from(requirements_text):
    """Third-party modules not covered by `requirements_text`, with example files."""
    listed = requirement_names(requirements_text)
    missing = {}
    for module, files in third_party_imports().items():
        distribution = _normalise(IMPORT_TO_DISTRIBUTION.get(module, module))
        if distribution in listed:
            continue
        provider = PROVIDED_BY.get(module)
        if provider and _normalise(provider) in listed:
            continue
        if module in OPTIONAL_GUARDED and all(files.values()):
            continue
        missing[module] = sorted(files)[:5]
    return missing


def _requirements():
    with open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8") as handle:
        return handle.read()


class TestRequirementsCoverEveryImport(unittest.TestCase):
    def test_every_third_party_import_is_installed_by_requirements(self):
        missing = missing_from(_requirements())
        self.assertEqual(missing, {}, "third-party imports not covered by requirements.txt "
                                      "(CI installs only that file): %s" % missing)

    def test_the_guard_catches_the_pyyaml_regression(self):
        # Without the M07b line, `yaml` is reported -- the guard would have failed CI's first PR run early.
        without = "\n".join(line for line in _requirements().splitlines()
                            if not line.strip().lower().startswith("pyyaml"))
        self.assertIn("yaml", missing_from(without))

    def test_pyyaml_is_pinned(self):
        self.assertRegex(_requirements(), r"(?m)^PyYAML==\d+\.\d+\.\d+\s*$")

    def test_the_documented_mappings_are_current(self):
        listed = requirement_names(_requirements())
        for provider in PROVIDED_BY.values():
            self.assertIn(_normalise(provider), listed)
        for distribution in IMPORT_TO_DISTRIBUTION.values():
            self.assertIn(_normalise(distribution), listed)
        for module in OPTIONAL_GUARDED:
            files = third_party_imports().get(module, {})
            self.assertTrue(all(files.values()), f"{module} is optional but imported unguarded: {files}")

    def test_the_scan_sees_the_known_third_party_imports(self):
        found = third_party_imports()
        for module in ("yaml", "pandas", "feedparser", "requests"):
            self.assertIn(module, found)
        self.assertNotIn("src", found)
        self.assertNotIn("json", found)


def _sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _run_main(argv):
    from scripts import signal_horizon_status as script
    out, err = io.StringIO(), io.StringIO()
    old = sys.argv
    sys.argv = ["signal_horizon_status.py"] + list(argv)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = script.main()
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 2
                err.write(str(exc))          # a guard refusal carries its reason in the exception
    finally:
        sys.argv = old
    return code, out.getvalue(), err.getvalue()


class TestScenarioModeNeedsNoDatabase(unittest.TestCase):
    def test_scenarios_run_without_db_and_open_no_database(self):
        from scripts import signal_horizon_status as script
        refuse = AssertionError("scenario mode must not open a database")
        with mock.patch("sqlite3.connect", side_effect=refuse), \
                mock.patch.object(script, "_open", side_effect=refuse), \
                mock.patch("src.safety.protected_paths.resolve_db", side_effect=refuse), \
                mock.patch("src.safety.protected_paths.open_readonly", side_effect=refuse, create=True):
            code, out, err = _run_main(["--scenario", "all", "--json"])
        self.assertEqual(code, 0, err[-600:])
        payload = json.loads(out)
        self.assertFalse(payload["G_target_without_model"]["answered"])
        self.assertTrue(payload["H_target_with_valid_estimate"]["answered"])
        self.assertIsNone(payload["E_horizon_disagreement"]["preferred_horizon"])

    def test_the_command_line_of_the_ci_test_exits_0(self):
        # The exact invocation of tests/adaptive/test_signal_boundary.py's scenario test (which ran on CI).
        environment = dict(os.environ)
        environment["PYTHONPATH"] = ROOT
        result = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "signal_horizon_status.py"), "--scenario", "all", "--json"],
            capture_output=True, text=True, env=environment, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr[-600:])
        self.assertIn("J_protected_horizon", json.loads(result.stdout))

    def test_every_other_mode_still_requires_db(self):
        for argv in ([], ["--horizons"], ["--models", "--json"], ["--instrument", "x"], ["--json"]):
            with self.subTest(argv=argv):
                code, _out, err = _run_main(argv)
                self.assertEqual(code, 2)
                self.assertIn("--db", err)

    def test_a_protected_db_is_still_refused_even_with_scenario(self):
        with tempfile.TemporaryDirectory() as folder:
            protected = os.path.join(folder, "data", "marketlens.db")
            os.makedirs(os.path.dirname(protected))
            conn = sqlite3.connect(protected)
            conn.execute("CREATE TABLE placeholder (x INTEGER)")
            conn.commit()
            conn.close()
            before = _sha(protected)
            for argv in (["--scenario", "all", "--db", protected], ["--horizons", "--db", protected]):
                with self.subTest(argv=argv[:2]):
                    code, out, err = _run_main(argv)
                    self.assertEqual(code, 2)
                    self.assertIn("protected", (out + err).lower())
            self.assertEqual(_sha(protected), before)


if __name__ == "__main__":
    unittest.main()
