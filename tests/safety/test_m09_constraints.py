"""
M09 A9.3 (P14): `constraints.txt` pins the whole resolved dependency set, and every
workflow install line uses it. Static checks only (no install, no network).
"""

import os
import re
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
INSTALL_LINE = "pip install -r requirements.txt -c constraints.txt"
UNPINNED_BY_DESIGN = ("certifi", "tzdata")
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;#]+)$")


def _normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _pins(filename):
    pins, other = {}, []
    with open(os.path.join(ROOT, filename), encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            match = PIN.match(line)
            if match:
                pins[_normalize(match.group(1))] = match.group(2)
            else:
                other.append(line)
    return pins, other


def _install_commands():
    """(workflow, step name, command line) for every `pip install` in a step's run script."""
    out = []
    for name in sorted(os.listdir(WORKFLOWS)):
        if not name.endswith((".yml", ".yaml")):
            continue
        with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        for job in (doc.get("jobs") or {}).values():
            for step in job.get("steps") or []:
                for line in (step.get("run") or "").splitlines():
                    if re.search(r"\bpip3?\s+install\b", line) and not line.strip().startswith("#"):
                        out.append((name, step.get("name"), line.strip()))
    return out


class TestConstraintsFile(unittest.TestCase):
    def setUp(self):
        self.constraints, self.other = _pins("constraints.txt")
        self.requirements, _ = _pins("requirements.txt")

    def test_every_line_is_an_exact_pin(self):
        self.assertEqual(self.other, [])
        self.assertGreater(len(self.constraints), len(self.requirements))   # transitive packages too

    def test_it_agrees_with_requirements_on_every_shared_package(self):
        for name, version in self.requirements.items():
            self.assertEqual(self.constraints.get(name), version, name)

    def test_certifi_and_tzdata_are_unpinned_with_a_documented_reason(self):
        with open(os.path.join(ROOT, "constraints.txt"), encoding="utf-8") as handle:
            text = handle.read()
        for name in UNPINNED_BY_DESIGN:
            self.assertNotIn(name, self.constraints)
            self.assertRegex(text, rf"#\s+\*\s+{name}\s+--\s+\S")
        self.assertIn("Neither package contains code", text)

    def test_the_encryption_dependency_chain_is_pinned(self):
        for name in ("cryptography", "cffi", "pycparser"):
            self.assertIn(name, self.constraints)

    def test_the_project_itself_is_not_pinned(self):
        for name in ("marketlens", "quanonic"):
            self.assertNotIn(name, self.constraints)


class TestWorkflowInstallLines(unittest.TestCase):
    def test_every_install_line_uses_the_constraints(self):
        commands = _install_commands()
        self.assertGreaterEqual(len(commands), 28)
        offenders = [(wf, step, cmd) for wf, step, cmd in commands if cmd != INSTALL_LINE]
        self.assertEqual(offenders, [])

    def test_every_workflow_that_installs_does_so_from_the_repository_root_files(self):
        for name in sorted(os.listdir(WORKFLOWS)):
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
                text = handle.read()
            if "pip install" in text:
                self.assertNotIn("--no-deps", text, name)
                self.assertNotIn("--upgrade", text, name)


if __name__ == "__main__":
    unittest.main()
