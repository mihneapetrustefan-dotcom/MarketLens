"""
M10A3 WP4: synthetic EDGAR worlds for the `sec-fetch-parallel-v1` tests: the M09 8-K step (master.idx + SGML
headers), `sec-cover-v2` (filing index rows, submissions JSON, XBRL instances, inline-XBRL primary documents) and
`sec-subtype-docs` (8-K primary documents). Every CIK, company, accession and document is INVENTED ("SYN ...");
the cover documents reuse the M10A2 synthetic fixtures. No request leaves the machine; no research-store content.

Each world returns `routes` (path -> body, or (status, body)) for `mock_edgar.MockEdgar`, and what the step needs.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List, Tuple

from src.research_store.sec_edgar import header_path, quarter_index_path
from src.research_store.sec_listing import archive_path

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures_m10a2")
MASTER_HEAD = ("Description:           Master Index of EDGAR Dissemination Feed\n\n"
               "CIK|Company Name|Form Type|Date Filed|Filename\n" + "-" * 80 + "\n")
ITEM_SETS = (("2.02", "9.01"), ("5.02",), ("1.01", "2.03", "9.01"), ("7.01",), ("8.01", "9.01"), ("2.02",),
             ("3.01",), ("5.07",))
TIMES = ("073000", "121500", "173000", "163000")
FETCHED = "2026-12-20T12:00:00Z"


def _fixture(name: str) -> str:
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as handle:
        return handle.read()


# ---------------------------------------------------------------------------- the M09 8-K step
def _header(accession: str, form: str, filed: str, period: str, accepted: str, items, filers) -> str:
    lines = [f"<SEC-HEADER>{accession}.hdr.sgml : {filed.replace('-', '')}",
             f"<ACCEPTANCE-DATETIME>{filed.replace('-', '')}{accepted}",
             f"<ACCESSION-NUMBER>{accession}", f"<TYPE>{form}", f"<PERIOD>{period.replace('-', '')}"]
    lines += [f"<ITEMS>{code}" for code in items]
    lines.append(f"<FILING-DATE>{filed.replace('-', '')}")
    for cik, name in filers:
        lines += ["<FILER>", "<COMPANY-DATA>", f"<CONFORMED-NAME>{name}", f"<CIK>{cik}", "</COMPANY-DATA>",
                  "</FILER>"]
    lines.append("</SEC-HEADER>")
    return "\n".join(lines) + "\n"


def eight_k_world(quarters: List[Tuple[int, int]], ciks: int = 6, per_cik: int = 2) -> dict:
    """
    Per quarter: `per_cik` originals per CIK, one co-registrant filing (two CIKs, one accession), one 8-K/A whose
    original is in the SAME quarter (its header is made slow by `slow_paths`, so a writer in completion order would
    store the amendment before its original and lose the link), one 8-K/A whose original is in the previous
    quarter, one header that answers 404, one whose header is not an 8-K (form mismatch) and 10-Q rows (ignored).
    """
    routes: Dict[str, object] = {}
    slow, expected_items, accessions = set(), {}, []
    names = {i: f"SYN EIGHTK {i:02d} INC" for i in range(1, ciks + 1)}
    cik10 = {i: f"{2000000 + i:010d}" for i in range(1, ciks + 1)}
    previous_original = None
    for qi, (year, quarter) in enumerate(quarters):
        month = 3 * (quarter - 1) + 1
        rows, seq = [], 0

        def acc(i):
            nonlocal seq
            seq += 1
            return f"{cik10[i]}-{year % 100:02d}-{qi * 1000 + seq:06d}"

        firsts = {}
        for i in range(1, ciks + 1):
            for k in range(per_cik):
                a = acc(i)
                day = 3 + (2 * i + 9 * k) % 24
                filed = f"{year}-{month + k % 3:02d}-{day:02d}"   # inside the quarter
                items = ITEM_SETS[(i + k + qi) % len(ITEM_SETS)]
                rows.append(f"{int(cik10[i])}|{names[i]}|8-K|{filed}|edgar/data/{int(cik10[i])}/{a}.txt")
                routes[header_path(cik10[i], a)] = _header(a, "8-K", filed, filed, TIMES[(i + k) % 4], items,
                                                           [(cik10[i], names[i])])
                expected_items[a] = len(items)
                accessions.append(a)
                firsts.setdefault(i, (a, filed))
        # co-registrants: one accession, two CIKs in master.idx and in the header
        a = acc(ciks)
        filed = f"{year}-{month + 1:02d}-25"
        for i in (ciks - 1, ciks):
            rows.append(f"{int(cik10[i])}|{names[i]}|8-K|{filed}|edgar/data/{int(cik10[i])}/{a}.txt")
        routes[header_path(cik10[ciks - 1], a)] = _header(a, "8-K", filed, filed, "080000", ("5.02",),
                                                          [(cik10[ciks - 1], names[ciks - 1]), (cik10[ciks], names[ciks])])
        expected_items[a] = 1
        accessions.append(a)
        # an amendment of CIK 1's first original of THIS quarter (same period, accepted later); the original is slow
        orig, orig_filed = firsts[1]
        slow.add(header_path(cik10[1], orig))
        a = acc(1)
        filed = f"{year}-{month + 2:02d}-02"
        rows.append(f"{int(cik10[1])}|{names[1]}|8-K/A|{filed}|edgar/data/{int(cik10[1])}/{a}.txt")
        routes[header_path(cik10[1], a)] = _header(a, "8-K/A", filed, orig_filed, "090000", ("2.02",),
                                                   [(cik10[1], names[1])])
        expected_items[a] = 1
        accessions.append(a)
        # an amendment of the previous quarter's original (the link reads the store across quarters)
        if previous_original:
            p_acc, p_filed = previous_original
            a = acc(2)
            filed = f"{year}-{month:02d}-28"
            rows.append(f"{int(cik10[2])}|{names[2]}|8-K/A|{filed}|edgar/data/{int(cik10[2])}/{a}.txt")
            routes[header_path(cik10[2], a)] = _header(a, "8-K/A", filed, p_filed, "100000", ("8.01",),
                                                       [(cik10[2], names[2])])
            expected_items[a] = 1
            accessions.append(a)
        previous_original = firsts[2]
        # a header that answers 404, a form mismatch, and 10-Q rows
        a = acc(3)
        rows.append(f"{int(cik10[3])}|{names[3]}|8-K|{year}-{month + 2:02d}-10|edgar/data/{int(cik10[3])}/{a}.txt")
        a = acc(4)
        filed = f"{year}-{month + 2:02d}-11"
        rows.append(f"{int(cik10[4])}|{names[4]}|8-K|{filed}|edgar/data/{int(cik10[4])}/{a}.txt")
        routes[header_path(cik10[4], a)] = _header(a, "10-K", filed, filed, "120000", (), [(cik10[4], names[4])])
        for i in range(1, ciks + 1):
            rows.append(f"{int(cik10[i])}|{names[i]}|10-Q|{year}-{month + 1:02d}-15|"
                        f"edgar/data/{int(cik10[i])}/{acc(i)}.txt")
        routes[quarter_index_path(year, quarter)] = MASTER_HEAD + "\n".join(sorted(rows)) + "\n"
    return {"routes": routes, "slow_paths": slow, "expected_items": expected_items, "accessions": accessions,
            "ciks": [cik10[i] for i in range(1, ciks + 1)]}


# ---------------------------------------------------------------------------- sec-cover-v2 (targets given)
COVER_INSTANCES = ("single_class_instance.xml", "two_classes_alphabet_like_instance.xml",
                   "interleaved_jpm_like_instance.xml", "no_12b_instance.xml", "no_trading_symbol_instance.xml",
                   "two_classes_out_of_order_instance.xml", "malformed_values_instance.xml",
                   "legacy_dei_only_instance.xml")


def cover_targets_world(n: int = 18) -> dict:
    """`n` cover targets: most with an instance; others exercise the primary-document fallback (instance 404, a
    refused instance with a DTD, an instance answering 503 past its one back-off), a filing whose documents are
    both missing, and one without a primary document name (no request)."""
    routes: Dict[str, object] = {}
    targets, faults = [], {}
    for k in range(n):
        cik = f"{3000000 + k % 6:010d}"
        accession = f"{cik}-21-{k + 1:06d}"
        stem = f"syn{k:02d}-20211231"
        primary = f"{stem}.htm"
        filed = f"2022-{1 + k % 9:02d}-{10 + k % 15:02d}"
        target = {"cik": cik, "accession": accession, "form": "10-K" if k % 3 else "10-Q", "filed_date": filed,
                  "knowable_at": f"{filed}T21:00:00Z", "acceptance_datetime": f"{filed}T21:00:00Z",
                  "primary_document": primary}
        inst_path = archive_path(cik, accession, f"{stem}_htm.xml")
        prim_path = archive_path(cik, accession, primary)
        kind = k % 9
        if kind == 4:                       # instance 404 -> the inline primary document
            routes[prim_path] = _fixture("single_class_primary.htm")
        elif kind == 5:                     # a refused instance (DTD) -> the inline primary document
            routes[inst_path] = _fixture("entity_refused_instance.xml")
            routes[prim_path] = _fixture("single_class_primary.htm")
        elif kind == 7:                     # instance 503 past its one back-off -> the primary document
            routes[inst_path] = _fixture("single_class_instance.xml")
            faults[inst_path] = 2
            routes[prim_path] = _fixture("single_class_primary.htm")
        elif kind == 8 and k == 8:          # both documents missing: a `none` cover row
            pass
        else:
            routes[inst_path] = _fixture(COVER_INSTANCES[k % len(COVER_INSTANCES)])
        if k == n - 1:
            target["primary_document"] = None   # no L2 row: counted, no request
        targets.append(target)
    targets.sort(key=lambda t: (t["filed_date"], t["accession"]))
    return {"routes": routes, "targets": targets, "faults_503": faults}


# ---------------------------------------------------------------------------- sec-cover-v2 (from the store)
def cover_store_world(ciks: int = 6) -> dict:
    """Filing-index rows for `backfill_v3.cover_v2` (target selection from the store): yearly 10-Ks 2020-2022 and a
    first 10-Q in 2019-08 per CIK; two CIKs have index rows WITHOUT a primary document, so the step fetches their
    submissions first (`submissions-for-covers`), which give the primary document and the acceptance."""
    routes: Dict[str, object] = {}
    index_rows: List[dict] = []
    for i in range(1, ciks + 1):
        cik = f"{4000000 + i:010d}"
        name = f"SYN COVER {i:02d} CORP"
        no_l2 = i in (2, 5)
        filings = [("10-Q", "2019-08-14")] + [("10-K", f"{y}-02-2{i % 8}") for y in (2020, 2021, 2022)]
        recent = {k: [] for k in ("accessionNumber", "filingDate", "reportDate", "acceptanceDateTime", "form",
                                  "fileNumber", "items", "primaryDocument")}
        for n, (form, filed) in enumerate(filings, start=1):
            accession = f"{cik}-{filed[2:4]}-{n:06d}"
            primary = f"syncov{i:02d}-{filed.replace('-', '')}.htm"
            index_rows.append({"cik": cik, "accession": accession, "form": form, "filed_date": filed,
                               "primary_document": None if no_l2 else primary,
                               "acceptance_datetime": None if no_l2 else f"{filed}T21:05:00Z",
                               "company_name": name})
            for key, value in (("accessionNumber", accession), ("filingDate", filed), ("reportDate", ""),
                               ("acceptanceDateTime", f"{filed}T21:05:00.000Z"), ("form", form),
                               ("fileNumber", f"001-{i:05d}"), ("items", ""), ("primaryDocument", primary)):
                recent[key].append(value)
            stem = primary.rsplit(".", 1)[0]
            if (i + n) % 5 == 0:            # instance missing -> the inline primary document
                routes[archive_path(cik, accession, primary)] = _fixture("single_class_primary.htm")
            else:
                routes[archive_path(cik, accession, f"{stem}_htm.xml")] = _fixture(
                    COVER_INSTANCES[(i + n) % len(COVER_INSTANCES)])
        routes[f"/submissions/CIK{cik}.json"] = json.dumps({"cik": cik, "name": name,
                                                            "filings": {"recent": recent, "files": []}})
    return {"routes": routes, "index_rows": index_rows}


def seed_cover_store(writer, world: dict) -> None:
    """Write the world's filing-index rows (the L1/L2 facts a real store holds before sec-cover-v2)."""
    for row in world["index_rows"]:
        knowable = row["acceptance_datetime"] or f"{row['filed_date']}T23:59:59Z"
        writer.add_filing_index_row(cik=row["cik"], accession=row["accession"], form=row["form"],
                                    filed_date=row["filed_date"], acceptance_datetime=row["acceptance_datetime"],
                                    primary_document=row["primary_document"], knowable_at=knowable,
                                    knowable_basis="sec-acceptance" if row["acceptance_datetime"]
                                    else "sec-filed-date-eod-v1",
                                    fetched_at=FETCHED, company_name=row["company_name"], run_id="seed",
                                    source="sec-master-index" if row["primary_document"] is None
                                    else "sec-submissions")
    writer.commit()


# ---------------------------------------------------------------------------- sec-subtype-docs
_DOC_502 = ("<html><body><p>Item 5.02 Departure of Directors or Certain Officers</p><p>On {d}, the Chief Executive "
            "Officer of SYN SUBTYPE {i:02d} notified the board of directors that he will resign effective {d}.</p>"
            "<p>Item 9.01 Financial Statements and Exhibits</p></body></html>")
_DOC_101 = ("<html><body><p>Item 1.01 Entry into a Material Definitive Agreement</p><p>SYN SUBTYPE {i:02d} entered "
            "into a credit agreement with a syndicate of lenders.</p><p>Item 5.02 Departure of Directors</p><p>The "
            "board of directors appointed a new chief financial officer.</p></body></html>")
_DOC_201 = ("<html><body><p>Item 2.01 Completion of Acquisition or Disposition of Assets</p><p>On {d}, SYN "
            "SUBTYPE {i:02d} announced the completion of the acquisition of a synthetic business.</p></body></html>")


def subtype_world(n: int = 14) -> dict:
    """`n` filings, sorted targets (accession, item): some filings carry two subtype items (one request), one
    document answers 404, one target has no primary document (the complete submission text file is read)."""
    routes: Dict[str, object] = {}
    targets: List[dict] = []
    for k in range(n):
        cik = f"{5000000 + k % 5:010d}"
        accession = f"{cik}-20-{k + 1:06d}"
        day = f"2020-{1 + k % 12:02d}-{5 + k % 20:02d}"
        primary = None if k == 3 else f"synsub{k:02d}-8k.htm"
        codes = [("5.02",), ("1.01", "5.02"), ("2.01",)][k % 3]
        doc = {("5.02",): _DOC_502, ("1.01", "5.02"): _DOC_101, ("2.01",): _DOC_201}[codes].format(d=day, i=k)
        if k != 6:                                    # filing 6: the document answers 404
            path = archive_path(cik, accession, primary) if primary else \
                f"/Archives/edgar/data/{int(cik)}/{accession}.txt"
            routes[path] = doc
        for code in codes:
            targets.append({"cik": cik, "accession": accession, "item_code": code, "primary_document": primary,
                            "knowable_at": f"{day}T21:30:00Z", "decision_session": day})
    targets.sort(key=lambda t: (t["accession"], t["item_code"]))
    return {"routes": routes, "targets": targets}


__all__ = ["FETCHED", "eight_k_world", "cover_targets_world", "cover_store_world", "seed_cover_store",
           "subtype_world"]
