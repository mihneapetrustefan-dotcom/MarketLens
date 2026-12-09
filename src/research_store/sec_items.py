"""
src/research_store/sec_items.py
-------------------------------
`sec-8k-item-map-v1` (M09, A2.5): Form 8-K item codes -> research event types.

Codes follow the Form 8-K general instructions (items 1.01-9.01, as amended in 2004;
item 1.05 added in 2023). A code not in the map is stored as `unmapped`, never guessed.
A change of meaning is a new map version beside this one (`sec-8k-item-map-v2`, ...);
stored rows keep the version they were mapped with.

Header text: EDGAR SGML headers list items as `ITEM INFORMATION:` lines whose text is
the item TITLE (e.g. `Results of Operations and Financial Condition`), not the number,
so the parser maps both numbered codes and the documented titles.
"""

from __future__ import annotations

import re
from typing import Iterable, List, Tuple

MAP_VERSION = "sec-8k-item-map-v1"
UNMAPPED = "unmapped"

#: code -> (event type, documented item title)
ITEM_MAP = {
    "1.01": ("material_agreement", "Entry into a Material Definitive Agreement"),
    "1.02": ("agreement_termination", "Termination of a Material Definitive Agreement"),
    "1.03": ("bankruptcy_or_receivership", "Bankruptcy or Receivership"),
    "1.04": ("mine_safety", "Mine Safety - Reporting of Shutdowns and Patterns of Violations"),
    "1.05": ("cybersecurity_incident", "Material Cybersecurity Incidents"),
    "2.01": ("acquisition_or_disposition", "Completion of Acquisition or Disposition of Assets"),
    "2.02": ("earnings_results", "Results of Operations and Financial Condition"),
    "2.03": ("direct_financial_obligation",
             "Creation of a Direct Financial Obligation or an Obligation under an Off-Balance Sheet "
             "Arrangement of a Registrant"),
    "2.04": ("obligation_triggering_event",
             "Triggering Events That Accelerate or Increase a Direct Financial Obligation or an "
             "Obligation under an Off-Balance Sheet Arrangement"),
    "2.05": ("exit_or_restructuring_costs", "Costs Associated with Exit or Disposal Activities"),
    "2.06": ("material_impairment", "Material Impairments"),
    "3.01": ("delisting_notice",
             "Notice of Delisting or Failure to Satisfy a Continued Listing Rule or Standard; "
             "Transfer of Listing"),
    "3.02": ("unregistered_equity_sale", "Unregistered Sales of Equity Securities"),
    "3.03": ("security_holder_rights_modification", "Material Modification to Rights of Security Holders"),
    "4.01": ("auditor_change", "Changes in Registrant's Certifying Accountant"),
    "4.02": ("non_reliance_restatement",
             "Non-Reliance on Previously Issued Financial Statements or a Related Audit Report or "
             "Completed Interim Review"),
    "5.01": ("change_in_control", "Changes in Control of Registrant"),
    "5.02": ("officer_director_change",
             "Departure of Directors or Certain Officers; Election of Directors; Appointment of Certain "
             "Officers; Compensatory Arrangements of Certain Officers"),
    "5.03": ("articles_or_bylaws_amendment",
             "Amendments to Articles of Incorporation or Bylaws; Change in Fiscal Year"),
    "5.04": ("benefit_plan_trading_suspension",
             "Temporary Suspension of Trading Under Registrant's Employee Benefit Plans"),
    "5.05": ("code_of_ethics_change",
             "Amendments to the Registrant's Code of Ethics, or Waiver of a Provision of the Code of Ethics"),
    "5.06": ("shell_status_change", "Change in Shell Company Status"),
    "5.07": ("shareholder_vote", "Submission of Matters to a Vote of Security Holders"),
    "5.08": ("shareholder_director_nominations", "Shareholder Director Nominations"),
    "6.01": ("abs_informational_material", "ABS Informational and Computational Material"),
    "6.02": ("abs_servicer_change", "Change of Servicer or Trustee"),
    "6.03": ("abs_credit_enhancement_change", "Change in Credit Enhancement or Other External Support"),
    "6.04": ("abs_distribution_failure", "Failure to Make a Required Distribution"),
    "6.05": ("abs_securities_act_updating", "Securities Act Updating Disclosure"),
    "7.01": ("reg_fd_disclosure", "Regulation FD Disclosure"),
    "8.01": ("other_events", "Other Events"),
    "9.01": ("financial_statements_exhibits", "Financial Statements and Exhibits"),
}

#: The items the mission requires the map to cover (A2.5), checked by the tests.
REQUIRED_CODES = ("1.01", "1.02", "1.03", "2.01", "2.02", "2.03", "2.05", "2.06", "3.01", "3.02", "4.01",
                  "4.02", "5.01", "5.02", "5.03", "5.07", "7.01", "8.01", "9.01")

EARNINGS_CODE = "2.02"


def _norm_title(text: str) -> str:
    text = text.lower().replace("’", "'").replace("&amp;", "&")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


_TITLE_TO_CODE = {_norm_title(title): code for code, (_event, title) in ITEM_MAP.items()}
_CODE_RX = re.compile(r"^\s*(?:item\s*)?(\d{1,2})\.(\d{2})\b", re.I)


def code_for(text: str) -> str:
    """
    The item code for an `ITEM INFORMATION` value or an `items` entry: a number
    (`2.02`, `Item 2.02`) or a documented title. Unknown text -> the normalised text
    prefixed with `title:` (kept, and mapped to `unmapped`).
    """
    raw = (text or "").strip()
    match = _CODE_RX.match(raw)
    if match:
        return f"{int(match.group(1))}.{match.group(2)}"
    normalised = _norm_title(raw)
    if normalised in _TITLE_TO_CODE:
        return _TITLE_TO_CODE[normalised]
    return "title:" + normalised[:120]


def event_type_for(code: str) -> str:
    entry = ITEM_MAP.get(code)
    return entry[0] if entry else UNMAPPED


def map_items(values: Iterable[str]) -> List[Tuple[str, str]]:
    """[(code, event_type)] for item texts, de-duplicated, in first-seen order."""
    seen, out = set(), []
    for value in values:
        if not value or not value.strip():
            continue
        code = code_for(value)
        if code in seen:
            continue
        seen.add(code)
        out.append((code, event_type_for(code)))
    return out
