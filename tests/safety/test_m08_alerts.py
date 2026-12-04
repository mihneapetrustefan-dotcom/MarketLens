"""
tests/safety/test_m08_alerts.py
---------------------------------
M08 (A7, owner decisions D-M08-6 / D-M08-8): the alert e-mail path works with
Gmail (smtp.gmail.com, app password) and never leaks a secret.

  * port 587 -> STARTTLS, port 465 -> implicit TLS (SMTP over SSL); both with a
    certificate-verifying TLS context;
  * an authentication failure (535) is reported as one redacted line: no
    password, no full address (`a***@domain`);
  * a failed send still returns False and never raises (the failure semantics
    are unchanged: an alert never changes a run's outcome);
  * `scripts/alert_selftest.py`: `--dry-run` connects to nothing; settings
    problems exit 2, a failed send exits 1, a sent message exits 0; the output
    never holds the password or a full address; the message is fixed and
    data-free;
  * `.github/workflows/alert-selftest.yml`: manual only, read-only, its own
    concurrency group, 5-minute timeout, pinned actions, secrets only as env of
    the single self-test step, nothing echoed;
  * no Telegram code in the M08 alert files (owner decision D-M08-7).

Every SMTP call is mocked (no network); all values are synthetic.
"""
import contextlib
import importlib.util
import io
import os
import smtplib
import ssl
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import email_notifier as en  # noqa: E402
from tests.safety.test_m05_action_pinning import PINNED_ACTIONS  # noqa: E402

USERNAME = "alerts.bot@example.com"
TO = "owner.inbox@example.org"
PASSWORD = "testonlypassword"          # synthetic, 16 characters like a Gmail app password
SPACED_PASSWORD = "test only pass wd"   # the form Google displays (with spaces)
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "alert-selftest.yml")
SELFTEST = os.path.join(ROOT, "scripts", "alert_selftest.py")
RUNBOOK = os.path.join(ROOT, "docs", "quanonic", "missions", "M08_post_launch_hardening_2026_12_04",
                       "RUNBOOK_ALERTS_GMAIL.md")
SECRETS = ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "ALERT_EMAIL_TO")


def _selftest_module():
    spec = importlib.util.spec_from_file_location("m08_alert_selftest", SELFTEST)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _env(port="587", **overrides):
    env = {"SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": port, "SMTP_USERNAME": USERNAME,
           "SMTP_PASSWORD": PASSWORD, "ALERT_EMAIL_TO": TO}
    env.update(overrides)
    return env


def _notifier(port, password=PASSWORD):
    return en.EmailNotifier(smtp_host="smtp.gmail.com", smtp_port=port, username=USERNAME,
                            password=password, to_address=TO)


def _assert_verifying(test, context):
    test.assertIsInstance(context, ssl.SSLContext)
    test.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
    test.assertTrue(context.check_hostname)


def _auth_error(password=PASSWORD):
    # A server reply that (unusually) echoes the login: the redaction must still hold.
    return smtplib.SMTPAuthenticationError(
        535, f"5.7.8 Username and Password not accepted for {USERNAME} ({password})".encode())


class TestTlsModes(unittest.TestCase):
    def test_the_mode_follows_the_port(self):
        self.assertEqual(en.tls_mode(587), "starttls")
        self.assertEqual(en.tls_mode(465), "ssl")
        self.assertEqual(en.tls_mode(25), "starttls")
        self.assertEqual(en.tls_mode(None), "starttls")

    def test_port_587_uses_starttls_with_a_verifying_context(self):
        with mock.patch("smtplib.SMTP") as smtp, mock.patch("smtplib.SMTP_SSL") as smtp_ssl:
            self.assertTrue(_notifier(587).send_message("s", "b"))
        smtp_ssl.assert_not_called()
        smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=en.SMTP_TIMEOUT_SECONDS)
        server = smtp.return_value.__enter__.return_value
        server.starttls.assert_called_once()
        _assert_verifying(self, server.starttls.call_args.kwargs["context"])
        server.login.assert_called_once_with(USERNAME, PASSWORD)
        self.assertEqual(server.sendmail.call_args.args[:2], (USERNAME, [TO]))
        self.assertLess(server.method_calls.index(mock.call.starttls(context=mock.ANY)),
                        server.method_calls.index(mock.call.login(USERNAME, PASSWORD)))

    def test_port_465_uses_implicit_tls_with_a_verifying_context(self):
        with mock.patch("smtplib.SMTP") as smtp, mock.patch("smtplib.SMTP_SSL") as smtp_ssl:
            self.assertTrue(_notifier(465).send_message("s", "b"))
        smtp.assert_not_called()
        smtp_ssl.assert_called_once()
        self.assertEqual(smtp_ssl.call_args.args, ("smtp.gmail.com", 465))
        self.assertEqual(smtp_ssl.call_args.kwargs["timeout"], en.SMTP_TIMEOUT_SECONDS)
        _assert_verifying(self, smtp_ssl.call_args.kwargs["context"])
        server = smtp_ssl.return_value.__enter__.return_value
        server.starttls.assert_not_called()
        server.login.assert_called_once_with(USERNAME, PASSWORD)

    def test_describe_is_redacted(self):
        text = _notifier(465).describe()
        self.assertEqual(text, "smtp.gmail.com:465 (SSL) from a***@example.com to o***@example.org")


class TestRedactedFailures(unittest.TestCase):
    def test_a_535_is_reported_redacted(self):
        with mock.patch("smtplib.SMTP") as smtp:
            smtp.return_value.__enter__.return_value.login.side_effect = _auth_error()
            notifier = _notifier(587)
            with self.assertLogs("marketlens.email_notifier", "ERROR") as logs:
                self.assertFalse(notifier.send_message("s", "b"))
        text = "\n".join(logs.output) + "\n" + notifier.last_error
        self.assertIn("authentication rejected by the server (535)", notifier.last_error)
        self.assertIn("app password", notifier.last_error)
        self.assertIn("a***@example.com", text)
        self.assertNotIn(PASSWORD, text)
        self.assertNotIn(USERNAME, text)
        self.assertNotIn(TO, text)

    def test_the_spaced_and_compact_password_forms_are_both_removed(self):
        compact = SPACED_PASSWORD.replace(" ", "")
        for echoed in (SPACED_PASSWORD, compact):
            text = en.describe_failure(_auth_error(echoed), username=USERNAME, password=SPACED_PASSWORD)
            self.assertNotIn(echoed, text)
            self.assertIn("[REDACTED]", text)

    def test_any_address_in_an_error_is_shortened(self):
        text = en.describe_failure(OSError(f"cannot reach mail for {TO} or someone.else@example.net"),
                                   username=USERNAME, password=PASSWORD)
        self.assertNotIn(TO, text)
        self.assertNotIn("someone.else@example.net", text)
        self.assertIn("o***@example.org", text)
        self.assertIn("s***@example.net", text)

    def test_the_failure_line_is_bounded(self):
        text = en.describe_failure(OSError("x" * 5000), username=USERNAME, password=PASSWORD)
        self.assertLessEqual(len(text), 300)
        self.assertNotIn("\n", text)

    def test_redact_address(self):
        self.assertEqual(en.redact_address(USERNAME), "a***@example.com")
        self.assertEqual(en.redact_address(""), "***")
        self.assertEqual(en.redact_address(None), "***")
        self.assertEqual(en.redact_address("not an address"), "***")


class TestFailureSemanticsUnchanged(unittest.TestCase):
    def test_every_send_failure_returns_false_and_never_raises(self):
        failures = [_auth_error(), smtplib.SMTPServerDisconnected("closed"), ConnectionRefusedError(111, "refused"),
                    TimeoutError("timed out"), ssl.SSLError("bad certificate"), OSError("no route")]
        for exc in failures:
            with self.subTest(exc=type(exc).__name__), mock.patch("smtplib.SMTP", side_effect=exc):
                notifier = _notifier(587)
                with self.assertLogs("marketlens.email_notifier", "ERROR"):
                    self.assertFalse(notifier.send_message("s", "b"))
                self.assertTrue(notifier.last_error)

    def test_a_success_clears_the_last_error(self):
        notifier = _notifier(587)
        notifier.last_error = "earlier"
        with mock.patch("smtplib.SMTP"):
            self.assertTrue(notifier.send_message("s", "b"))
        self.assertIsNone(notifier.last_error)

    def test_unconfigured_still_skips_without_connecting(self):
        with mock.patch("smtplib.SMTP") as smtp, mock.patch("smtplib.SMTP_SSL") as smtp_ssl:
            notifier = _notifier(587)
            notifier.password = None
            self.assertFalse(notifier.send_message("s", "b"))
        smtp.assert_not_called()
        smtp_ssl.assert_not_called()


class TestSelfTestScript(unittest.TestCase):
    def setUp(self):
        self.mod = _selftest_module()

    def run_main(self, argv, env):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.mod.main(argv, env=env)
        return code, out.getvalue() + err.getvalue()

    def assert_no_secret(self, text, password=PASSWORD):
        self.assertNotIn(password, text)
        self.assertNotIn(USERNAME, text)
        self.assertNotIn(TO, text)

    def test_the_message_is_fixed_and_data_free(self):
        now = datetime(2026, 12, 6, 2, 0, 0, tzinfo=timezone.utc)
        subject, body = self.mod.build_message("123456", now)
        self.assertEqual(subject, "Quanonic alert self-test")
        self.assertIn("UTC time : 2026-12-06 02:00:00 UTC", body)
        self.assertIn("Run      : 123456", body)
        self.assertEqual(len(body.splitlines()), 5)
        _, body = self.mod.build_message("12; rm -rf /", now)
        self.assertIn("Run      : local", body)
        _, body = self.mod.build_message(None, now)
        self.assertIn("Run      : local", body)

    def test_dry_run_validates_and_connects_to_nothing(self):
        for port in ("587", "465"):
            with self.subTest(port=port), mock.patch("smtplib.SMTP") as smtp, \
                    mock.patch("smtplib.SMTP_SSL") as smtp_ssl:
                code, text = self.run_main(["--dry-run"], _env(port))
            self.assertEqual(code, 0)
            smtp.assert_not_called()
            smtp_ssl.assert_not_called()
            self.assertIn("DRY RUN", text)
            self.assertIn("STARTTLS" if port == "587" else "SSL", text)
            self.assertIn("a***@example.com", text)
            self.assert_no_secret(text)

    def test_missing_settings_exit_2_and_name_only_the_setting(self):
        env = _env()
        del env["SMTP_PASSWORD"]
        env["ALERT_EMAIL_TO"] = ""
        with mock.patch("smtplib.SMTP") as smtp:
            code, text = self.run_main([], env)
        self.assertEqual(code, 2)
        smtp.assert_not_called()
        self.assertIn("SMTP_PASSWORD is missing", text)
        self.assertIn("ALERT_EMAIL_TO is missing", text)
        self.assertIn("NOT SENT", text)
        self.assert_no_secret(text)

    def test_invalid_port_host_or_address_exit_2(self):
        cases = [_env(port="587x"), _env(port="0"), _env(port="70000"), _env(SMTP_HOST="smtp.gmail.com;rm"),
                 _env(SMTP_USERNAME="two@example.com,three@example.com"), _env(ALERT_EMAIL_TO="nobody")]
        for env in cases:
            with self.subTest(env=sorted(k for k in env if env[k] != _env()[k])), mock.patch("smtplib.SMTP") as smtp:
                code, text = self.run_main(["--dry-run"], env)
            self.assertEqual(code, 2)
            smtp.assert_not_called()
            self.assertNotIn(PASSWORD, text)

    def test_an_app_password_shape_warning_never_shows_the_value_or_its_length(self):
        code, text = self.run_main(["--dry-run"], _env(SMTP_PASSWORD=SPACED_PASSWORD))
        self.assertEqual(code, 0)
        self.assertIn("does not look like a Gmail app password", text)
        self.assertNotIn(SPACED_PASSWORD, text)
        self.assertNotIn(str(len(SPACED_PASSWORD)), text)
        code, text = self.run_main(["--dry-run"], _env())
        self.assertNotIn("WARNING", text)

    def test_a_sent_message_exits_0(self):
        with mock.patch("smtplib.SMTP") as smtp:
            code, text = self.run_main([], _env(GITHUB_RUN_ID="987654"))
        self.assertEqual(code, 0)
        self.assertIn("SENT", text)
        server = smtp.return_value.__enter__.return_value
        message = server.sendmail.call_args.args[2]
        self.assertIn("Subject: Quanonic alert self-test", message)
        self.assert_no_secret(text)

    def test_a_rejected_login_exits_1_with_a_redacted_reason(self):
        with mock.patch("smtplib.SMTP") as smtp:
            smtp.return_value.__enter__.return_value.login.side_effect = _auth_error()
            with self.assertLogs("marketlens.email_notifier", "ERROR") as logs:
                code, text = self.run_main([], _env())
        self.assertEqual(code, 1)
        self.assertIn("FAILED: authentication rejected by the server (535)", text)
        self.assert_no_secret(text + "\n".join(logs.output))

    def test_an_unreachable_server_exits_1(self):
        with mock.patch("smtplib.SMTP_SSL", side_effect=TimeoutError("timed out")):
            with self.assertLogs("marketlens.email_notifier", "ERROR"):
                code, text = self.run_main([], _env(port="465"))
        self.assertEqual(code, 1)
        self.assertIn("FAILED: TimeoutError", text)
        self.assert_no_secret(text)


class TestSelfTestWorkflow(unittest.TestCase):
    def setUp(self):
        with open(WORKFLOW, encoding="utf-8") as handle:
            self.text = handle.read()
        self.doc = yaml.safe_load(self.text)

    def test_manual_only_read_only_own_group(self):
        self.assertEqual(self.doc.get(True, self.doc.get("on")), {"workflow_dispatch": {}})
        self.assertEqual(self.doc["permissions"], {"contents": "read"})
        self.assertEqual(self.doc["concurrency"], {"group": "alert-selftest", "cancel-in-progress": False})
        self.assertEqual(list(self.doc["jobs"]), ["alert-selftest"])
        self.assertEqual(self.doc["jobs"]["alert-selftest"]["timeout-minutes"], 5)
        self.assertNotIn("permissions", self.doc["jobs"]["alert-selftest"])

    def test_actions_are_pinned_node24_shas(self):
        steps = self.doc["jobs"]["alert-selftest"]["steps"]
        uses = [s["uses"] for s in steps if "uses" in s]
        self.assertEqual(uses, [f"actions/checkout@{PINNED_ACTIONS['actions/checkout'][0]}",
                                f"actions/setup-python@{PINNED_ACTIONS['actions/setup-python'][0]}"])
        self.assertIs(steps[0]["with"]["persist-credentials"], False)

    def test_secrets_reach_only_the_single_self_test_step_as_env(self):
        steps = self.doc["jobs"]["alert-selftest"]["steps"]
        with_secrets = [s for s in steps if "secrets." in yaml.safe_dump(s)]
        self.assertEqual(len(with_secrets), 1)
        step = with_secrets[0]
        self.assertEqual(step["run"].strip(), "python scripts/alert_selftest.py")
        self.assertEqual(step["env"], {name: "${{ secrets.%s }}" % name for name in SECRETS})
        runs = [s.get("run", "") for s in steps]
        self.assertEqual(sum("alert_selftest.py" in r for r in runs), 1)
        for run in runs:
            self.assertNotIn("echo", run)
            self.assertNotIn("set -x", run)
            self.assertNotIn("${{", run)
        self.assertNotIn("env", self.doc)
        self.assertNotIn("env", self.doc["jobs"]["alert-selftest"])


class TestNoTelegram(unittest.TestCase):
    def test_the_m08_alert_files_hold_no_telegram_code(self):
        for path in (SELFTEST, WORKFLOW, RUNBOOK):
            with open(path, encoding="utf-8") as handle:
                self.assertNotIn("telegram", handle.read().lower(), path)

    def test_no_workflow_passes_a_telegram_secret(self):
        folder = os.path.dirname(WORKFLOW)
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                self.assertNotIn("TELEGRAM", handle.read().upper(), name)


if __name__ == "__main__":
    unittest.main()
