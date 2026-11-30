"""
src/execution/adapters/ibkr/paper_verification.py
---------------------------------------------------------
Verify, from the broker's own answer, that the session is a PAPER
account before an order can be sent (Mission M02, G6; backlog QB-159).

WHY
-------
"Paper" used to be a self-declared label: `IBKR_ENVIRONMENT=paper` and a
config flag. The Client Portal Gateway serves paper and live on the same
port; the login, not the port, decides. A gateway logged into the live
username would have received orders labelled "paper".

THE FIELD MAPPING -- UNVERIFIED AGAINST LIVE IBKR
-----------------------------------------------------
No IBKR call and no IBKR documentation was reachable when this was
written. The mapping is deliberately narrow and fails closed whenever a
field is absent or has an unexpected type:

  GET /iserver/accounts  ->  {
      "accounts":        ["DU..."],    a list of account id strings
      "isPaper":         true,         a JSON boolean, exactly true
      "selectedAccount": "DU...",      optional; must equal the target
  }

The target account must also start with `PAPER_ACCOUNT_PREFIX`. Both
the server flag AND the prefix are required: neither alone is trusted.
Before relying on this, the owner should confirm the mapping against a
real paper session (OWNER_DECISIONS_TOUCHED.md). Until then a real
gateway that does not answer exactly this way refuses every order,
which is the intended failure.

Account identifiers are never printed or stored in full: `mask_account`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

#: IBKR paper account ids start with this prefix. UNVERIFIED against live
#: IBKR in this repository (see the module docstring); a named value so the
#: owner can correct it.
PAPER_ACCOUNT_PREFIX = "DU"

METHOD = "iserver-accounts-isPaper+prefix-v1 (UNVERIFIED against live IBKR)"


def mask_account(account_id: Optional[str]) -> str:
    """An account id safe to print, log or store: prefix and last three only."""
    if not account_id:
        return "(none)"
    text = str(account_id)
    if len(text) <= 5:
        return "***"
    return f"{text[:2]}***{text[-3:]}"


@dataclass(frozen=True)
class PaperVerification:
    verified: bool
    account_masked: str
    method: str
    detail: str
    verified_at: datetime
    #: the full id, kept in memory only to compare later sessions; never printed
    _account: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"verified": self.verified, "account": self.account_masked,
                "method": self.method, "detail": self.detail,
                "verified_at": self.verified_at.isoformat()}


def verify_paper_session(info: Any, target_account: Optional[str], at: datetime,
                         previous: Optional[PaperVerification] = None,
                         prefix: str = PAPER_ACCOUNT_PREFIX) -> PaperVerification:
    """Fail-closed verification of one `/iserver/accounts` answer."""
    def refuse(detail: str, account: str = "") -> PaperVerification:
        return PaperVerification(False, mask_account(account or target_account), METHOD,
                                 detail, at, account or (target_account or ""))

    if not target_account:
        return refuse("no account is configured (IBKR_ACCOUNT_ID); an order account is "
                      "never picked from the session's list")
    if not isinstance(info, dict):
        return refuse("the session's account answer is missing or not an object")
    accounts = info.get("accounts")
    if not isinstance(accounts, list) or not all(isinstance(a, str) for a in accounts):
        return refuse("the session did not report a list of accounts")
    if len(accounts) != 1:
        return refuse(f"the session reports {len(accounts)} accounts; exactly one is required")
    if accounts[0] != target_account:
        return refuse("the session's account is not the configured account", accounts[0])
    selected = info.get("selectedAccount")
    if selected is not None and selected != target_account:
        return refuse("the session's selected account is not the configured account")
    if info.get("isPaper") is not True:
        return refuse("the broker did not report the session as paper (isPaper is "
                      f"{info.get('isPaper')!r}); unknown is refused")
    if not target_account.upper().startswith(prefix):
        return refuse(f"the account does not carry the paper prefix {prefix!r}")
    if previous is not None and previous.verified and previous._account != target_account:
        return refuse("the session's account changed within this process")
    return PaperVerification(True, mask_account(target_account), METHOD,
                             "broker-reported paper session, prefix matches", at, target_account)
