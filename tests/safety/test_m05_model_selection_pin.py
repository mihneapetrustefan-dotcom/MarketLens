"""
tests/safety/test_m05_model_selection_pin.py
-----------------------------------------------
Mission M05, P8 (owner decision O-M04-10, QB-095 remainder): the trading
loop and the promotion CLI select models by label DEFINITION -- (label name,
label version) -- pinned by default to what the scheduled pipeline trains
and scores. No fallback to "any label version"; no match fails closed.

Synthetic registries only (temporary directory). No broker, no order path:
the loop's model gate is exercised through `_model_governance` alone, and a
static check proves that the P8 change lives in that one method.
"""

import ast
import contextlib
import io
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from src.modeling import selection  # noqa: E402


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


def _registry(path, models):
    from src.data_access.model_schema import initialize_model_schema
    conn = sqlite3.connect(path)
    initialize_model_schema(conn)
    info = conn.execute("PRAGMA table_info(trained_models)").fetchall()
    for model_id, label, version, trained_at in models:
        row = {"trained_model_id": model_id, "model_id": "m", "model_qualified_id": f"q-{model_id}",
               "task": "regression", "family": "linear", "model_version": "1", "label_name": label,
               "label_version": version, "status": "evaluated", "trained_at": trained_at}
        for _cid, name, ctype, notnull, default, _pk in info:
            if name not in row and notnull and default is None:
                row[name] = 0 if "INT" in (ctype or "").upper() else "x"
        cols = list(row)
        conn.execute(f"INSERT INTO trained_models ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [row[c] for c in cols])
    conn.commit()
    return conn


MIXED = [("tm-d5-v1", "d5.abnormal_return", "v1", "2026-11-01T00:00:00.000001+00:00"),
         ("tm-d5-pit", "d5.abnormal_return", "pit-session-v1", "2026-11-02T00:00:00.000001+00:00"),
         ("tm-d1-v1", "d1.abnormal_return", "v1", "2026-11-03T00:00:00.000001+00:00")]


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="m05_pin_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.db = os.path.join(self.folder, "registry.db")


class TestTheConstantIsTheScheduledLabel(unittest.TestCase):
    def test_default_equals_what_stage_8_trains_and_stage_9_scores(self):
        train = _read("scripts", "train_models.py")
        predict = _read("scripts", "predict.py")
        dataset = _read("src", "modeling", "dataset.py")
        self.assertIn(f'DEFAULT_LABEL = "{selection.SELECTION_LABEL_NAME}"', train)
        self.assertIn("default=training_dataset.LEGACY_LABEL_VERSION", train)
        self.assertIn(f'LEGACY_LABEL_VERSION = "{selection.SELECTION_LABEL_VERSION}"', dataset)
        self.assertIn(f'"--label", default="{selection.SELECTION_LABEL_NAME}"', predict)
        self.assertIn(f'"--label-version", default="{selection.SELECTION_LABEL_VERSION}"', predict)

    def test_the_scheduled_stages_pass_no_label_override(self):
        workflow = _read(".github", "workflows", "pipeline.yml")
        stage8 = re.search(r"run: python scripts/train_models\.py --apply --db \"\$ML_DB\"\n", workflow)
        stage9 = re.search(r"run: python scripts/predict\.py --apply --experimental --db \"\$ML_DB\"\n", workflow)
        self.assertIsNotNone(stage8)
        self.assertIsNotNone(stage9)


class TestLoopModelGate(Case):
    def governance(self, conn):
        from src.trading.loop import TradingLoop
        return TradingLoop._model_governance(types.SimpleNamespace(conn=conn))

    def test_mixed_registry_selects_exactly_the_pinned_definition(self):
        conn = _registry(self.db, MIXED)
        deployable, statuses, detail = self.governance(conn)
        self.assertEqual(detail, "")
        self.assertEqual(set(deployable), {"tm-d5-v1"})
        self.assertEqual(set(statuses), {"tm-d5-v1"})
        self.assertEqual(deployable["tm-d5-v1"], False)          # evaluated, not promoted: not deployable

    def test_no_model_of_the_pinned_definition_fails_closed_with_a_message(self):
        conn = _registry(self.db, [m for m in MIXED if m[0] != "tm-d5-v1"])
        deployable, statuses, detail = self.governance(conn)
        self.assertEqual((deployable, statuses), ({}, {}))
        self.assertIn("no trained model of the pinned label 'd5.abnormal_return'", detail)
        self.assertIn("'v1'", detail)

    def test_an_empty_registry_is_still_an_answer_not_a_failure(self):
        conn = _registry(self.db, [])
        self.assertEqual(self.governance(conn), ({}, {}, ""))
        bare = sqlite3.connect(os.path.join(self.folder, "bare.db"))
        self.addCleanup(bare.close)
        self.assertEqual(self.governance(bare), ({}, {}, ""))

    def test_review_f8_an_empty_pin_fails_closed_instead_of_meaning_every_model(self):
        conn = _registry(self.db, MIXED)
        for name, version in (("", "v1"), ("d5.abnormal_return", "")):
            with mock.patch.object(selection, "SELECTION_LABEL_NAME", name), \
                    mock.patch.object(selection, "SELECTION_LABEL_VERSION", version):
                deployable, statuses, detail = self.governance(conn)
            self.assertEqual((deployable, statuses), ({}, {}))
            self.assertIn("is empty", detail)

    def test_an_active_model_of_another_definition_is_never_deployable(self):
        conn = _registry(self.db, MIXED)
        conn.execute("UPDATE trained_models SET status = 'active' WHERE trained_model_id = 'tm-d5-pit'")
        conn.commit()
        deployable, _statuses, _detail = self.governance(conn)
        self.assertNotIn("tm-d5-pit", deployable)


class TestPromotionCli(Case):
    def run_cli(self, *argv):
        import scripts.promote_model as cli
        buffer = io.StringIO()
        with mock.patch.object(sys, "argv", ["promote_model.py", "--db", self.db, *argv]), \
                contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = cli.main()
        return code, buffer.getvalue()

    def test_list_shows_only_the_pinned_definition(self):
        _registry(self.db, MIXED).close()
        code, out = self.run_cli("--list")
        self.assertEqual(code, 0)
        self.assertIn("tm-d5-v1", out)
        self.assertNotIn("tm-d5-pit", out)
        self.assertNotIn("tm-d1-v1", out)

    def test_promoting_a_model_of_another_definition_is_refused_and_writes_nothing(self):
        _registry(self.db, MIXED).close()
        code, out = self.run_cli("--model", "tm-d5-pit", "--approved-by", "owner", "--reason", "test", "--apply")
        self.assertEqual(code, 2)
        self.assertIn("is trained on label 'd5.abnormal_return' (label version 'pit-session-v1')", out)
        conn = sqlite3.connect(self.db)
        self.addCleanup(conn.close)
        self.assertEqual(conn.execute("SELECT status FROM trained_models WHERE trained_model_id='tm-d5-pit'")
                         .fetchone()[0], "evaluated")

    def test_an_explicit_definition_is_honoured_not_a_fallback(self):
        _registry(self.db, MIXED).close()
        code, out = self.run_cli("--list", "--label-version", "pit-session-v1")
        self.assertEqual(code, 0)
        self.assertIn("tm-d5-pit", out)
        self.assertNotIn("tm-d5-v1", out)

    def test_review_f8_an_empty_cli_value_is_refused(self):
        _registry(self.db, MIXED).close()
        for argv in (("--list", "--label", ""), ("--list", "--label-version", " ")):
            code, out = self.run_cli(*argv)
            self.assertEqual(code, 2)
            self.assertIn("must name one label definition", out)

    def test_no_match_says_there_is_no_fallback(self):
        _registry(self.db, [m for m in MIXED if m[0] != "tm-d5-v1"]).close()
        code, out = self.run_cli("--list")
        self.assertEqual(code, 0)
        self.assertIn("There is no fallback to another label or label version.", out)


class TestP8TouchesNoExecutionPath(unittest.TestCase):
    def test_only_the_model_gate_method_uses_the_pin(self):
        tree = ast.parse(_read("src", "trading", "loop.py"))
        users = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                 and "SELECTION_LABEL" in ast.unparse(node)}
        self.assertEqual(users, {"_model_governance"})

    def test_the_gate_method_calls_no_broker_order_or_risk_code(self):
        tree = ast.parse(_read("src", "trading", "loop.py"))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_model_governance")
        calls = {ast.unparse(n.func) for n in ast.walk(method) if isinstance(n, ast.Call)}
        forbidden = re.compile(r"submit|order|broker|ibkr|transport|risk|gate\.|stack|place|route|size", re.I)
        self.assertEqual(sorted(c for c in calls if forbidden.search(c)), [])


if __name__ == "__main__":
    unittest.main()
