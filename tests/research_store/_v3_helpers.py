"""
M10A2 test helpers: synthetic `research-store-v3` rows for the engine tests (no vendor call, no real data).
"""

from src.research_store.bars_v3 import WINDOW_RULE
from src.research_store.security_master_v3 import RULES


def write_bars_v3(writer, *, security_id, symbol, asof_date, bars, fetched_at, vintage, feed="sip", window_from=None,
                  window_to=None):
    """One `bars-window-v2` series whose window covers every given bar (unless a window is given)."""
    bars = list(bars)
    days = [b["session_date"] for b in bars] or [asof_date]
    return writer.add_bars_v3(security_id=security_id, symbol=symbol, asof_date=asof_date,
                              window_from=window_from or min(days), window_to=window_to or max(max(days), asof_date),
                              window_rule=WINDOW_RULE, feed=feed, bars=bars, fetched_at=fetched_at, vintage=vintage)


def master_v3_row(*, security_id, cik, class_key="common", segment_no=1, listed_from=None, listed_to=None,
                  open_accession="0000000001-16-000001", open_known_asof="2016-01-04T21:00:00Z", status="open",
                  company_name="ALPHA CORP", rule_version="security-master-v3"):
    return {"rule_version": rule_version, "security_id": security_id, "cik": cik, "class_key": class_key,
            "class_kind": "common", "segment_no": segment_no, "listed_from": listed_from, "listed_to": listed_to,
            "open_basis": "cover-listing", "open_accession": open_accession, "open_known_asof": open_known_asof,
            "status": status, "close_rule": None, "close_dating": None, "close_accession": None,
            "close_known_asof": None, "company_name": company_name, "evidence": {"test": True, "rules": RULES},
            "knowable_at": open_known_asof}
