"""
email_notifier.py
---------------------
Email Notifier module for MarketLens.

RESPONSIBILITY:
Send real-time alerts via SMTP email when something worth knowing
about NOW happens (an upgrade or downgrade) — the email equivalent of
telegram_notifier.py, for anyone who prefers email over Telegram.

WHY SMTP (not a paid email API): Python's built-in `smtplib` needs no
extra dependency and works with any SMTP provider (Gmail, Outlook,
etc.) — free. Most providers require an "app password" rather than
your normal account password for automated SMTP login, since plain
password login is usually blocked for security.

Configuration is read from environment variables (GitHub Actions
secrets in the automated deployment) — NEVER hardcoded:
  SMTP_HOST       e.g. "smtp.gmail.com"
  SMTP_PORT       e.g. "587"
  SMTP_USERNAME   the sending email address
  SMTP_PASSWORD   an app password (NOT the normal account password)
  ALERT_EMAIL_TO  address to send alerts to (can equal SMTP_USERNAME,
                  to send alerts to yourself)

M08 (A7, owner decision D-M08-6: alerts move to a dedicated Gmail account,
smtp.gmail.com with an app password):
  * the TLS mode follows the port: 465 = implicit TLS (SMTP over SSL, the
    fallback), any other port (587, the primary) = STARTTLS; both with a
    certificate-verifying TLS context (`ssl.create_default_context()`);
  * a failure is logged as ONE redacted line: the password never appears,
    e-mail addresses (the username included) appear as `a***@domain`
    (`describe_failure`); the same text is kept in `last_error`;
  * the failure semantics are UNCHANGED: `send_message` still returns False
    and never raises, so a failed alert never changes a run's outcome.
"""

import os
import re
import smtplib
import ssl
import logging
from email.mime.text import MIMEText
from typing import Optional, Tuple, List, Dict, Any

logger = logging.getLogger("marketlens.email_notifier")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)

#: M08: the port that means implicit TLS (SMTP over SSL); every other port uses STARTTLS.
SMTP_SSL_PORT = 465
SMTP_TIMEOUT_SECONDS = 15
_MAX_FAILURE_TEXT = 300
_ADDRESS = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")


def tls_mode(port: Optional[int]) -> str:
    """'ssl' for port 465 (implicit TLS), otherwise 'starttls' (587 and the rest)."""
    return "ssl" if port == SMTP_SSL_PORT else "starttls"


def redact_address(address: Optional[str]) -> str:
    """`alerts@example.com` -> `a***@example.com`; anything that is not an address -> `***`."""
    match = re.fullmatch(r"([^@\s])[^@\s]*@([^@\s]+)", (address or "").strip())
    return f"{match.group(1)}***@{match.group(2)}" if match else "***"


def redact_text(text: Any, *, username: Optional[str] = None, password: Optional[str] = None) -> str:
    """The text with the password removed and every e-mail address shortened to `a***@domain`."""
    out = str(text)
    if password:
        out = out.replace(password, "[REDACTED]")
        compact = password.replace(" ", "")
        if compact and compact != password:
            out = out.replace(compact, "[REDACTED]")
    if username:
        out = out.replace(username, redact_address(username))
    return _ADDRESS.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", out)


def describe_failure(exc: BaseException, *, username: Optional[str] = None,
                     password: Optional[str] = None) -> str:
    """One redacted line saying why a send failed (never the password, never a full address)."""
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        said = exc.smtp_error.decode("utf-8", "replace") if isinstance(exc.smtp_error, bytes) else str(exc.smtp_error)
        text = (f"authentication rejected by the server ({exc.smtp_code}): check SMTP_USERNAME and that "
                f"SMTP_PASSWORD is an app password; server said: {said}")
    elif isinstance(exc, smtplib.SMTPResponseException):
        said = exc.smtp_error.decode("utf-8", "replace") if isinstance(exc.smtp_error, bytes) else str(exc.smtp_error)
        text = f"{type(exc).__name__} ({exc.smtp_code}): {said}"
    else:
        text = f"{type(exc).__name__}: {exc}"
    text = " ".join(redact_text(text, username=username, password=password).split())
    return text[:_MAX_FAILURE_TEXT]


class EmailNotifier:
    """
    Sends alert emails via SMTP.
    """

    def __init__(
        self,
        smtp_host: Optional[str] = None,
        smtp_port: Optional[int] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        to_address: Optional[str] = None,
    ):
        """
        Any argument left as None falls back to the matching
        environment variable — never hardcode real credentials in
        source code.
        """
        self.smtp_host = smtp_host if smtp_host is not None else os.environ.get("SMTP_HOST")

        if smtp_port is not None:
            self.smtp_port = smtp_port
        else:
            env_port = os.environ.get("SMTP_PORT")
            self.smtp_port = int(env_port) if env_port else None

        self.username = username if username is not None else os.environ.get("SMTP_USERNAME")
        self.password = password if password is not None else os.environ.get("SMTP_PASSWORD")
        self.to_address = to_address if to_address is not None else os.environ.get("ALERT_EMAIL_TO")
        #: M08: the redacted reason of the last failed send (None after a success).
        self.last_error: Optional[str] = None

    def is_configured(self) -> bool:
        """Whether every setting needed to send an email is present."""
        return bool(self.smtp_host and self.smtp_port and self.username and self.password and self.to_address)

    def describe(self) -> str:
        """The settings in a form safe to print: host, port, TLS mode, redacted addresses."""
        return (f"{self.smtp_host}:{self.smtp_port} ({tls_mode(self.smtp_port).upper()}) "
                f"from {redact_address(self.username)} to {redact_address(self.to_address)}")

    def _send_smtp(self, message: MIMEText) -> None:
        """
        Connect, authenticate, and send one message over SMTP: implicit TLS
        on port 465, STARTTLS otherwise (M08), always with a certificate-
        verifying context. Isolated as its own method — same pattern as
        every other network call in this project — so unit tests can mock
        it with no real SMTP connection.
        """
        context = ssl.create_default_context()
        if tls_mode(self.smtp_port) == "ssl":
            with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, timeout=SMTP_TIMEOUT_SECONDS,
                                  context=context) as server:
                server.login(self.username, self.password)
                server.sendmail(self.username, [self.to_address], message.as_string())
            return
        with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=SMTP_TIMEOUT_SECONDS) as server:
            server.starttls(context=context)
            server.login(self.username, self.password)
            server.sendmail(self.username, [self.to_address], message.as_string())

    def send_message(self, subject: str, body: str) -> bool:
        """
        Send one alert email.

        Returns:
            True if the email was sent successfully, False on any
            failure (missing configuration, SMTP/network error) —
            NEVER raises.
        """
        if not self.is_configured():
            logger.warning("Email notifier not configured (missing SMTP settings) — skipping send")
            return False

        message = MIMEText(body, "plain", "utf-8")
        message["Subject"] = subject
        message["From"] = self.username
        message["To"] = self.to_address

        try:
            self._send_smtp(message)
        except Exception as exc:  # noqa: BLE001 — a notification failure must never break the pipeline
            self.last_error = describe_failure(exc, username=self.username, password=self.password)
            logger.error("Failed to send alert email: %s", self.last_error)
            return False

        self.last_error = None
        logger.info("Alert email sent successfully")
        return True


def build_alert_email(upgrade_downgrade_results: List[Dict[str, Any]]) -> Optional[Tuple[str, str]]:
    """
    Build a (subject, body) pair for an alert email from Upgrade/
    Downgrade Tracker results.

    Args:
        upgrade_downgrade_results: output of
            UpgradeDowngradeTracker.compare_batch().

    Returns:
        (subject, body), or None if there's nothing worth alerting
        about (no upgrades or downgrades this run) — the caller should
        skip sending in that case rather than emailing "nothing
        changed" every single day.
    """
    upgrades = [r for r in upgrade_downgrade_results if r["change"] == "upgrade"]
    downgrades = [r for r in upgrade_downgrade_results if r["change"] == "downgrade"]

    if not upgrades and not downgrades:
        return None

    subject = f"MarketLens: {len(upgrades)} upgrade(s), {len(downgrades)} downgrade(s)"

    lines = ["Schimbari noi in recomandarile MarketLens:", ""]
    for r in upgrades:
        lines.append(f"UPGRADE: {r['entity']}: {r['previous']} -> {r['current']}")
    for r in downgrades:
        lines.append(f"DOWNGRADE: {r['entity']}: {r['previous']} -> {r['current']}")
    body = "\n".join(lines)

    return subject, body
