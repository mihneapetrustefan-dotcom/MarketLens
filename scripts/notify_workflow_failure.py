"""
scripts/notify_workflow_failure.py
-------------------------------------
One alert e-mail when a scheduled workflow run fails (Mission M04, QB-015,
TD-22).

Called by `.github/workflows/pipeline.yml` and `daily.yml` from a step with
`if: failure()` and `continue-on-error: true`. It sends ONE message through
the existing helper (`src/email_notifier.py`, the SMTP_* / ALERT_EMAIL_TO
secrets the market alerts already use).

WHAT THE MESSAGE CONTAINS -- and nothing else:
  * the workflow display name and file (from GITHUB_WORKFLOW_REF, without the
    owner/repository prefix);
  * the run link (server, repository, run id, attempt);
  * the commit the run executed (GITHUB_SHA) and the UTC time.

No stage output, no database content, no figure, no environment dump and no
secret: the body is built ONLY from the fields above (`build_alert`), each
checked against a strict pattern, so a value carrying anything unexpected is
replaced by "[unavailable]". The SMTP settings are read by the helper and are
never printed.

Exit code: always 0. An alert that cannot be sent (no SMTP settings, network
error) is logged and never turns a failed run into a different failure.
"""

from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timezone
from typing import Dict, Mapping, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

UNAVAILABLE = "[unavailable]"

#: Every field is validated before it reaches the message.
_PATTERNS = {
    "workflow": re.compile(r"^[A-Za-z0-9 ._,()\-/]{1,120}$"),
    "workflow_file": re.compile(r"^\.github/workflows/[A-Za-z0-9_.\-]{1,80}\.ya?ml(@refs/[A-Za-z0-9_./\-]{1,120})?$"),
    "server": re.compile(r"^https://[A-Za-z0-9.\-]{1,100}$"),
    "repository": re.compile(r"^[A-Za-z0-9_.\-]{1,100}/[A-Za-z0-9_.\-]{1,100}$"),
    "run_id": re.compile(r"^[0-9]{1,20}$"),
    "run_attempt": re.compile(r"^[0-9]{1,4}$"),
    "sha": re.compile(r"^[0-9a-f]{40}$"),
}


def _clean(name: str, value: Optional[str]) -> str:
    value = (value or "").strip()
    return value if value and _PATTERNS[name].match(value) else UNAVAILABLE


def workflow_file(workflow_ref: Optional[str]) -> str:
    """`owner/repo/.github/workflows/x.yml@refs/heads/main` -> `.github/workflows/x.yml@refs/heads/main`."""
    ref = (workflow_ref or "").strip()
    at = ref.find(".github/workflows/")
    return _clean("workflow_file", ref[at:] if at >= 0 else "")


def fields_from_env(env: Mapping[str, str]) -> Dict[str, str]:
    return {
        "workflow": _clean("workflow", env.get("GITHUB_WORKFLOW")),
        "workflow_file": workflow_file(env.get("GITHUB_WORKFLOW_REF")),
        "server": _clean("server", env.get("GITHUB_SERVER_URL")),
        "repository": _clean("repository", env.get("GITHUB_REPOSITORY")),
        "run_id": _clean("run_id", env.get("GITHUB_RUN_ID")),
        "run_attempt": _clean("run_attempt", env.get("GITHUB_RUN_ATTEMPT") or "1"),
        "sha": _clean("sha", env.get("GITHUB_SHA")),
    }


def build_alert(fields: Mapping[str, str], now: Optional[datetime] = None) -> Tuple[str, str]:
    """(subject, body) from validated fields only."""
    now = now or datetime.now(timezone.utc)
    if UNAVAILABLE in (fields["server"], fields["repository"], fields["run_id"]):
        link = UNAVAILABLE
    else:
        link = f"{fields['server']}/{fields['repository']}/actions/runs/{fields['run_id']}"
    subject = f"[MarketLens] workflow FAILED: {fields['workflow']}"
    body = "\n".join([
        "A MarketLens workflow run failed.",
        "",
        f"Workflow : {fields['workflow']}",
        f"File     : {fields['workflow_file']}",
        f"Run      : {link} (attempt {fields['run_attempt']})",
        f"Commit   : {fields['sha']}",
        f"Time     : {now.strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "Open the run summary for the stages that failed and whether the database",
        "was published. This message deliberately carries no output and no data.",
    ])
    return subject, body


def main(env: Optional[Mapping[str, str]] = None, notifier=None) -> int:
    env = os.environ if env is None else env
    subject, body = build_alert(fields_from_env(env))
    if notifier is None:
        from src.email_notifier import EmailNotifier
        notifier = EmailNotifier()
    if not notifier.is_configured():
        print("Failure alert NOT sent: the SMTP settings are not configured.")
        return 0
    sent = notifier.send_message(subject, body)
    print("Failure alert sent." if sent else "Failure alert could NOT be sent (see the log line above).")
    return 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M09 A9.5 (F11): printed output only
    with public_stage_output():
        sys.exit(main())
