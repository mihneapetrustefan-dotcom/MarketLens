"""
tests/safety/test_m08_exposure_audit_script.py
------------------------------------------------
M08 (A9.3 / A9.4.4): `scripts/public_exposure_audit.py` reads only allowlisted
generated public files, refuses `docs/recovery/` and `docs/QUANT_MODELS_V4_*`,
and prints COUNTS AND LOCATIONS ONLY -- in the scan mode and in the `--sizes`
mode (byte counts) -- never a matched value or the content around it.

Synthetic files in a temporary directory only.
"""
import contextlib
import gzip
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

SCRIPT = os.path.join(ROOT, "scripts", "public_exposure_audit.py")
VALUE = "ZZQT-sentinel-value-0.4242"          # synthetic; must never be printed


def _module():
    spec = importlib.util.spec_from_file_location("m08_public_exposure_audit", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _page(data):
    return "<html>\n<script>\nvar D = " + json.dumps(data, indent=None) + ";\n</script>\n</html>\n"


class _Root(unittest.TestCase):
    def setUp(self):
        self.mod = _module()
        self.root = tempfile.mkdtemp(prefix="m08_audit_")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.data = {"meta": {"generated_at": "2026-12-06T04:20:00+00:00"},
                     "research": {"feature_coverage": [["market." + "return_60d", 7, VALUE],
                                                       ["market.volatility_20d", 9, VALUE]]},
                     "signals": {"recent": [[VALUE, "long"]]}}
        self.write("docs/index.html", _page(self.data))
        self.write("docs/signals.html", "<html><td>" + VALUE + "</td></html>\n")
        self.write("docs/recovery/old.html", _page(self.data))
        self.write("docs/QUANT_MODELS_V4_X.html", _page(self.data))

    def write(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        return path

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.mod.main(["--root", self.root, *argv])
        return code, out.getvalue() + err.getvalue()


class TestScan(_Root):
    def test_only_the_allowlist_is_read_and_hits_are_counts(self):
        code, text = self.run_main()
        self.assertEqual(code, 1)                                    # a NEVER-class hit
        self.assertIn("docs/index.html", text)
        self.assertIn("protected_predictor x1", text)
        self.assertIn("D.research.feature_coverage[*][*]", text)
        self.assertNotIn("recovery", text)
        self.assertNotIn("QUANT_MODELS_V4", text)
        self.assertNotIn(VALUE, text)
        self.assertNotIn("return_60d", text)                         # the pattern NAME, never the match

    def test_json_output_has_no_values(self):
        code, text = self.run_main("--json")
        report = json.loads(text)
        self.assertEqual(report["never_class_hits"], 1)
        self.assertNotIn(VALUE, text)
        self.assertNotIn("return_60d", text)

    def test_named_refused_paths_exit_2(self):
        for rel in ("docs/recovery/old.html", "docs/QUANT_MODELS_V4_X.html"):
            code, text = self.run_main("--file", rel)
            self.assertEqual(code, 2, rel)
            self.assertIn("REFUSED", text)
            code, text = self.run_main("--sizes", "--file", rel)
            self.assertEqual(code, 2, rel)

    def test_a_clean_page_exits_0(self):
        self.write("docs/index.html", _page({"meta": {}, "research": {"feature_coverage": [["market.volatility_20d", 9]]}}))
        code, text = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("NEVER-class hits: 0", text)


class TestSizes(_Root):
    def test_byte_counts_only(self):
        code, text = self.run_main("--sizes")
        self.assertEqual(code, 0)
        self.assertNotIn(VALUE, text)
        self.assertNotIn("return_60d", text)
        report = json.loads(text)
        by_file = {f["file"]: f for f in report["files"]}
        self.assertEqual(sorted(by_file), ["docs/index.html", "docs/signals.html"])
        page = by_file["docs/index.html"]
        with open(os.path.join(self.root, "docs", "index.html"), "rb") as handle:
            raw = handle.read()
        self.assertEqual(page["raw_bytes"], len(raw))
        self.assertEqual(page["gzip_bytes"], len(gzip.compress(raw, compresslevel=6)))
        self.assertEqual(page["data_bytes"] + page["template_bytes"], page["raw_bytes"])
        self.assertLess(page["data_compact_bytes"], page["data_bytes"])    # json.dumps default has spaces
        self.assertEqual(sorted(page["data_keys_compact_bytes"]), ["meta", "research", "signals"])
        for value in page["data_keys_compact_bytes"].values():
            self.assertIsInstance(value, int)
        self.assertNotIn("data_bytes", by_file["docs/signals.html"])

    def test_unexpected_top_level_keys_are_pooled_not_named(self):
        self.write("docs/index.html", _page({"meta": {}, VALUE: [1, 2, 3]}))
        code, text = self.run_main("--sizes")
        self.assertEqual(code, 0)
        self.assertNotIn(VALUE, text)
        self.assertIn("(other)", text)


class TestTheGeneratorIsCompact(unittest.TestCase):
    def test_strict_json_uses_compact_separators(self):
        from src.dashboard import strict_json
        self.assertEqual(strict_json({"a": [1, 2], "b": {"c": None}}), '{"a":[1,2],"b":{"c":null}}')


if __name__ == "__main__":
    unittest.main()
