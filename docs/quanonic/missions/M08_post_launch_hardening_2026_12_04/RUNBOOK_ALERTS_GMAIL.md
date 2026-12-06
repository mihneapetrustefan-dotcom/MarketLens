# Runbook — alert e-mails through a dedicated Gmail account (A7)

**Owner decisions:** D-M08-6 (alerts move to a dedicated Gmail account with an app password) and D-M08-8 (a manual
self-test workflow). No other alert channel was added (D-M08-7).
**Status:** implemented and TESTED locally with a mocked SMTP server (`tests/safety/test_m08_alerts.py`); **not
deployed** (nothing is pushed or merged) and **NOT VERIFIED against Gmail** (no network connection to Google was
made, and no secret was read, set or printed). The real proof is step 4 below, after the merge.

Placeholders: `<alerts-gmail-address>` = the new Gmail address that sends the alerts; `<owner inbox>` = the
address that receives them. Never put either, or the app password, in a file, a commit or an issue.

---

## 1. How the code sends an alert (A7.1)

| Aspect | Behaviour (`src/email_notifier.py`) |
|---|---|
| Settings | Read from the environment (in GitHub: the repository secrets, passed as `env:` of one step): `SMTP_HOST`, `SMTP_PORT` (converted with `int()`), `SMTP_USERNAME` (also the `From:` address), `SMTP_PASSWORD`, `ALERT_EMAIL_TO`. Explicit constructor arguments win over the environment. Missing any of the five = "not configured": nothing is sent, a warning is logged. |
| TLS mode | Chosen by the port. **587 (primary): STARTTLS** — `smtplib.SMTP(host, 587)`, then `starttls()`, then login. **465 (fallback): implicit TLS** — `smtplib.SMTP_SSL(host, 465)`. Any other port is treated as STARTTLS. Both use `ssl.create_default_context()`, which verifies the server certificate and host name (before M08 the STARTTLS call used Python's default context). |
| Timeout | 15 seconds for the connection and each SMTP command (`SMTP_TIMEOUT_SECONDS`; before M08 there was none, so a stuck server could hold a step until the job timeout). |
| Errors | `send_message` catches every exception, logs **one redacted line** (`Failed to send alert email: …`), stores the same text in `notifier.last_error`, and returns `False`. It never raises. |
| Redaction | The password (as typed and without spaces) is replaced by `[REDACTED]`; every e-mail address, the username included, is shortened to `a***@domain`; the line is at most 300 characters. A 535 reply reads: `authentication rejected by the server (535): check SMTP_USERNAME and that SMTP_PASSWORD is an app password; server said: …`. `describe()` prints `host:port (MODE) from a***@domain to o***@domain`. GitHub also masks secret values in logs. |

**Who sends alerts.**

- `scripts/notify_workflow_failure.py` is the failure alert. It runs in the last step of `daily.yml` and `pipeline.yml`, with `if: failure()` and `continue-on-error: true`. It names only the workflow, the run link, the commit and the time.
- `run_daily.py` sends the upgrade/downgrade alert.
- `test_email_setup.py` is the older manual test (workflow "Test Email Setup"). It now prints the redacted `describe()` instead of the two full addresses.
- `scripts/alert_selftest.py` is the new self-test.

## 2. A failed alert never changes a run's outcome (A7.4, unchanged by M08)

| Where | What happens when the alert fails |
|---|---|
| Failure alert (`daily.yml`, `pipeline.yml`) | The step runs only when the run has **already failed**. `send_message` returns `False`, the script prints `Failure alert could NOT be sent` and **exits 0**. The step also has `continue-on-error: true`. The run stays failed for its own reason, never a different one. |
| Market alert (`run_daily.py`) | `send_message` runs inside `_safe_stage` and returns `False`. The run prints `Email alert FAILED to send` and continues. |
| Not configured | Nothing is sent. The run continues and logs `not configured`. |

**Pre-existing edge, kept as it is:** `SMTP_PORT` is converted with `int()` when the notifier is created. A non-numeric value (for example `587x`) raises before any send.

- In `run_daily.py`, the creation sits outside `_safe_stage`, so a malformed port would fail the daily run.
- In the failure-alert step, `continue-on-error: true` absorbs it.

This was the behaviour before M08, and the brief requires the same semantics. Set `SMTP_PORT` to exactly `587`, or `465`. The self-test reports a malformed port as a settings problem (exit 2) before anything else.

## 3. Owner steps: create the account and the app password

These are the owner's own actions. Claude does not create accounts, enter passwords or change secrets.

The Google help links below are the official pages as known on 2026-12-04. They were **NOT VERIFIED** in this mission, because the network was limited to GitHub and package indexes. If Google has moved a page, search its help centre for "app passwords".

1. **Create a dedicated Gmail account** for alerts only, for example a name that says "alerts". Use it for nothing else. Do not reuse the owner's personal account or password.
2. **Turn on 2-Step Verification** for that account. Google offers app passwords only when 2-Step Verification is on.
   - Google Account → *Security* → *2-Step Verification* → follow the steps.
   - Help: https://support.google.com/accounts/answer/185839
3. **Create an app password.**
   - Google Account → *Security* → *2-Step Verification* → *App passwords* (direct page: https://myaccount.google.com/apppasswords).
   - Give it a name such as `quanonic-alerts` and create it.
   - Google shows a **16-character** password once, in four groups of four.
   - Copy it **without the spaces**, and do not store it anywhere else.
   - Help: https://support.google.com/accounts/answer/185833
   - If *App passwords* is missing, 2-Step Verification is off, or the account is managed by an organisation that blocks it.

## 4. Owner steps: update the five repository secrets

GitHub → the repository → *Settings* → *Secrets and variables* → *Actions*. Under *Repository secrets*, open each secret below and choose *Update*; if one does not exist, use *New repository secret*.

| Secret | Value |
|---|---|
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` |
| `SMTP_USERNAME` | `<alerts-gmail-address>` (the full address) |
| `SMTP_PASSWORD` | `<16-character app password, no spaces>` |
| `ALERT_EMAIL_TO` | `<owner inbox>` |

GitHub never shows a secret again after it is saved. To change one, update it again.

## 5. Owner steps: run the self-test (after the merge)

A `workflow_dispatch` workflow appears in the *Actions* list, with its *Run workflow* button, **only once its file is on the default branch** (`main`). Before M08 is merged, the button does not exist.

1. GitHub → *Actions* → **alert-selftest** (left list) → **Run workflow** → branch `main` → **Run workflow**.
2. Wait about one minute. The job has a 5-minute limit. Open the run and the step **Send the alert self-test e-mail**.
3. Check the **inbox and the spam folder** of `<owner inbox>` for the subject **`Quanonic alert self-test`**.
   - The body holds only the UTC time and the run id.
   - If it is in spam, mark it *Not spam*, so later failure alerts are not filtered.

| Log line | Exit | Meaning and next step |
|---|---|---|
| `SENT: 'Quanonic alert self-test' to o***@…` | 0 | Done. Confirm the e-mail arrived. |
| `SETTINGS PROBLEM: SMTP_PASSWORD is missing` (or another setting) | 2 | A secret is missing or malformed: names and shapes only, never values. Fix it in step 4 and run again. Nothing was sent. |
| `WARNING: SMTP_PASSWORD does not look like a Gmail app password` | – | The stored value contains a space or is not 16 characters. Re-enter it without spaces. |
| `FAILED: authentication rejected by the server (535) …` | 1 | Gmail refused the login. Check that `SMTP_USERNAME` is the full alerts address and that `SMTP_PASSWORD` is the app password (not the account password), with 2-Step Verification on. If in doubt, create a new app password and update the secret. |
| `FAILED: TimeoutError …` / `ConnectionRefusedError …` / `SSLError …` | 1 | The connection did not work. Check `SMTP_HOST` and `SMTP_PORT`. If 587 keeps failing, use the fallback: set `SMTP_PORT` to `465` (implicit TLS, chosen automatically by the port) and run again. |

You can also run it locally without connecting anywhere. Set the five variables in your own PowerShell session; never in a file.

```powershell
python scripts\alert_selftest.py --dry-run
```

## 6. Later

- **Revoke an app password:** Google Account → *Security* → *App passwords* → remove it. Alerts stop until a new one is stored in `SMTP_PASSWORD`.
- **Change the receiving address:** update `ALERT_EMAIL_TO` only, then run the self-test again.
- The older "Test Email Setup" workflow (`test_email.yml`) still works and uses the same secrets. `alert-selftest` is the one to use from now on, because it validates the settings first and exits non-zero on failure.
