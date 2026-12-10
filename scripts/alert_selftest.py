#!/usr/bin/env python3
"""
scripts/alert_selftest.py
---------------------------
M08 (A7, owner decisions D-M08-6 and D-M08-8): send ONE fixed, data-free
test e-mail through the alert path (`src/email_notifier.py`), so the owner can
prove the Gmail settings work without waiting for a real failure.

    python scripts/alert_selftest.py --dry-run     # validate the settings, build the message, connect to nothing
    python scripts/alert_selftest.py               # send the test e-mail
    python scripts/alert_selftest.py --run-id 123  # (optional) name a run in the body; default: $GITHUB_RUN_ID

Settings (environment; in GitHub, the repository secrets): SMTP_HOST, SMTP_PORT
(587 = STARTTLS, 465 = implicit TLS), SMTP_USERNAME, SMTP_PASSWORD,
ALERT_EMAIL_TO.

The message: subject `Quanonic alert self-test`; the body says what it is and
carries only the UTC time and the run id (digits only, else "local"). No
pipeline data, no settings.

Output: the host, port, TLS mode and the two addresses REDACTED (`a***@domain`);
never the password; on failure one redacted reason line.

Exit status: 0 sent (or dry run valid); 1 the send failed; 2 the settings are
missing or invalid (nothing was sent).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime, timezone
from typing import Dict, List, Mapping, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.email_notifier import EmailNotifier, redact_address, tls_mode  # noqa: E402

SUBJECT = "Quanonic alert self-test"
SETTINGS = ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "ALERT_EMAIL_TO")
EXIT_SEND_FAILED = 1
EXIT_BAD_SETTINGS = 2
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
_ADDRESS = re.compile(r"^[^@\s,;]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
_RUN_ID = re.compile(r"^[0-9]{1,20}$")


def build_message(run_id: Optional[str], now: Optional[datetime] = None) -> Tuple[str, str]:
    """(subject, body): fixed text, the UTC time and a digits-only run id. Nothing else."""
    now = now or datetime.now(timezone.utc)
    run = run_id if run_id and _RUN_ID.match(run_id) else "local"
    body = "\n".join([
        "This is a self-test of the Quanonic alert e-mail path.",
        "It carries no data. If you can read it, the alert settings work.",
        "",
        f"UTC time : {now.strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"Run      : {run}",
    ])
    return SUBJECT, body


def validate(env: Mapping[str, str]) -> Tuple[Dict[str, object], List[str], List[str]]:
    """(settings, problems, warnings). Problems name a setting, never its value."""
    values = {name: (env.get(name) or "").strip() for name in SETTINGS}
    problems = [f"{name} is missing" for name in SETTINGS if not values[name]]
    warnings: List[str] = []
    port: Optional[int] = None
    if values["SMTP_PORT"]:
        if values["SMTP_PORT"].isdigit() and 0 < int(values["SMTP_PORT"]) < 65536:
            port = int(values["SMTP_PORT"])
            if port not in (587, 465):
                warnings.append("SMTP_PORT is neither 587 (STARTTLS) nor 465 (SSL); it is used with STARTTLS")
        else:
            problems.append("SMTP_PORT is not a port number (use 587, or 465 for SSL)")
    if values["SMTP_HOST"] and not _HOST.match(values["SMTP_HOST"]):
        problems.append("SMTP_HOST is not a host name (e.g. smtp.gmail.com)")
    for name in ("SMTP_USERNAME", "ALERT_EMAIL_TO"):
        if values[name] and not _ADDRESS.match(values[name]):
            problems.append(f"{name} is not a single e-mail address")
    password = env.get("SMTP_PASSWORD") or ""
    if values["SMTP_HOST"].lower() == "smtp.gmail.com" and password:
        if " " in password or len(password) != 16:
            warnings.append("SMTP_PASSWORD does not look like a Gmail app password (16 characters, no spaces)")
    settings = {"host": values["SMTP_HOST"], "port": port, "username": values["SMTP_USERNAME"],
                "password": password, "to": values["ALERT_EMAIL_TO"]}
    return settings, problems, warnings


def main(argv: Optional[List[str]] = None, env: Optional[Mapping[str, str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Send one data-free test alert e-mail.")
    parser.add_argument("--dry-run", action="store_true",
                        help="validate the settings and build the message; connect to nothing")
    parser.add_argument("--run-id", default=None, help="run id named in the body (digits; default $GITHUB_RUN_ID)")
    args = parser.parse_args(argv)
    env = os.environ if env is None else env

    settings, problems, warnings = validate(env)
    subject, body = build_message(args.run_id or env.get("GITHUB_RUN_ID"))
    port = settings["port"]
    print(f"Alert self-test: host {settings['host'] or '-'}, port {port or '-'}"
          f"{' (' + tls_mode(port).upper() + ')' if port else ''}, "
          f"from {redact_address(settings['username'])} to {redact_address(settings['to'])}")
    for warning in warnings:
        print(f"WARNING: {warning}")
    if problems:
        for problem in problems:
            print(f"SETTINGS PROBLEM: {problem}")
        print("NOT SENT: fix the settings above (GitHub: Settings -> Secrets and variables -> Actions).")
        return EXIT_BAD_SETTINGS
    if args.dry_run:
        print(f"DRY RUN: settings valid; message built (subject '{subject}', {len(body.splitlines())} lines). "
              f"Nothing was sent; no connection was made.")
        return 0

    notifier = EmailNotifier(smtp_host=settings["host"], smtp_port=port, username=settings["username"],
                             password=settings["password"], to_address=settings["to"])
    if notifier.send_message(subject, body):
        print(f"SENT: '{subject}' to {redact_address(settings['to'])}. Check the inbox and the spam folder.")
        return 0
    print(f"FAILED: {notifier.last_error or 'unknown reason'}", file=sys.stderr)
    return EXIT_SEND_FAILED


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M09 A9.5 (F11): printed output only
    with public_stage_output():
        sys.exit(main())
