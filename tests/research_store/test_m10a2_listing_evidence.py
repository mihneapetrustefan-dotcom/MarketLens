"""
M10A2 WP1-WP5: `dei-cover-v2` (per-class cover parser), `symbol-validity-v1`, `class-key-v2`,
`research-store-v3` (schema, writer, sealed reader), the seal date hardening, `cessation-coverage-v1` and
`security-master-v3`. Synthetic fixtures (tests/research_store/fixtures_m10a2) and temp stores only.
"""

import os
import sqlite3
import unittest
from datetime import date, datetime, timedelta, timezone

from src.research_store import cover_v2 as cv
from src.research_store import security_master_v3 as sm3
from src.research_store.class_key import classify
from src.research_store.coverage import Coverage, quarters_between
from src.research_store.holdout import SealedReadError, UnsealToken, period_of, seal_date
from src.research_store.reader import ResearchStoreReadError
from src.research_store.reader_v3 import DEV_EVIDENCE_LAST, ResearchStoreReaderV3
from src.research_store.symbols import check_symbol
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import FakeTransport, TempDir, ok_text
from tests.research_store.test_m09_sec import _client

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures_m10a2")
FETCHED = "2026-12-15T12:00:00Z"


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


# ---------------------------------------------------------------------------- WP2 symbol-validity-v1
class TestSymbolValidity(unittest.TestCase):
    def test_valid_forms_are_canonical(self):
        for raw, canonical in (("AAPL", "AAPL"), (" meta ", "META"), ("brk.b", "BRK.B"), ("BF-B", "BF.B"),
                               ("BRK.A", "BRK.A"), ("GOOGL", "GOOGL"), ("JPM-PD", "JPM.PD")):
            self.assertEqual(check_symbol(raw), (canonical, None), raw)

    def test_invalid_forms_have_named_reasons(self):
        for raw, reason in (("", "empty"), (None, "empty"), ("*", "placeholder"), ("N/A", "placeholder"),
                            ("-", "placeholder"), ("—", "placeholder"), ("�", "non-ascii"),
                            ("AAPL�", "non-ascii"), ("SYN\x00", "non-printable"),
                            ("JPM PR D", "contains-space"), ("ACAH WS", "contains-space"),
                            ("PG20", "unclassifiable"), ("ABCDEF", "unclassifiable"), ("A.B.C", "unclassifiable"),
                            ("ABCDE.FGHI", "too-long")):
            self.assertEqual(check_symbol(raw)[1], reason, repr(raw))
            self.assertIsNone(check_symbol(raw)[0])


# ---------------------------------------------------------------------------- WP3 class-key-v2
class TestClassKey(unittest.TestCase):
    def test_par_value_wording_never_splits_a_class(self):
        keys = {classify(t)[1] for t in ("Class A Common Stock, par value $0.000006 per share",
                                         "Class A Common Stock, $0.000006 par value", "Class A common stock",
                                         "Class A Common Stock $.001 par value per share")}
        self.assertEqual(keys, {"class-a-common"})
        keys = {classify(t)[1] for t in ("Common Stock", "Common Stock, $0.01 par value per share",
                                         "Common Stock (par value $.01 per share)", "Common Stock, no par value",
                                         "Common stock, $1 par value per share", "Ordinary Shares, nominal value "
                                         "$0.0001 per share", "Common shares, without par value",
                                         "Common Stock, par value EUR 0.01 per share")}
        self.assertEqual(keys, {"common"})

    def test_two_common_classes_have_two_keys(self):
        self.assertEqual(classify("Class A Common Stock, $0.001 par value")[:2], ("common", "class-a-common"))
        self.assertEqual(classify("Class C Capital Stock, $0.001 par value")[:2], ("common", "class-c-common"))
        self.assertEqual(classify("Common Stock, Class B")[:2], ("common", "class-b-common"))   # class-key-v3 order
        self.assertEqual(classify("Series A Liberty SiriusXM Common Stock")[0], "common")

    def test_kinds(self):
        for title, kind in (
                ("Depositary Shares, each representing a 1/400th interest in a share of 5.75% Non-Cumulative "
                 "Preferred Stock, Series DD", "preferred_or_depositary"),
                ("American Depositary Shares, each representing one ordinary share", "preferred_or_depositary"),
                ("0.875% Notes due 2025", "notes_or_debt"),
                ("1.125% Senior Unsecured Debt Securities due 2031", "notes_or_debt"),
                ("Redeemable warrants, each whole warrant exercisable for one share", "warrant_or_right"),
                ("Units, each consisting of one share of Class A common stock and one-half of one warrant", "unit"),
                ("Common Units representing limited partner interests", "unit"),
                ("SPDR Gold Shares", "other"), ("Common Stock, $0.01 par value per share, and associated Preferred "
                                                "Stock Purchase Rights", "common"),
                ("Common Shares of Beneficial Interest", "common"), ("", "untitled"), (None, "untitled")):
            self.assertEqual(classify(title)[0], kind, title)

    def test_a_key_depends_on_its_own_title_only(self):
        self.assertEqual(classify("Common Stock")[1], classify("Common Stock")[1])
        self.assertTrue(classify("Preferred Stock, Series A")[1].startswith("preferred-"))


# ---------------------------------------------------------------------------- WP1 dei-cover-v2
class TestCoverParser(unittest.TestCase):
    def classes(self, rows):
        return {(r["class_title_raw"], r["symbol_raw"], r["exchange"]) for r in rows
                if r["row_kind"] == "class" and r["class_title_raw"]}

    def test_single_class_default_context(self):
        rows, summary = cv.parse_instance(fixture("single_class_instance.xml"))
        self.assertEqual(summary["cover_state"], "classes")
        self.assertEqual(rows[0]["alignment"], "context-default")
        self.assertEqual(self.classes(rows), {("Common Stock, $0.01 par value per share", "SYNA", "NYSE")})

    def test_interleaved_facts_align_by_context_not_position(self):
        rows, _ = cv.parse_instance(fixture("interleaved_jpm_like_instance.xml"))
        got = {r["symbol_raw"]: r["class_title_raw"] for r in rows if r["row_kind"] == "class"}
        self.assertEqual(got["SYNJ"], "Common stock")
        self.assertTrue(got["SYNJ PR D"].startswith("Depositary Shares"))
        self.assertEqual(got["SYNJ/26"], "Floating Rate Notes due 2026")
        self.assertTrue(all(r["alignment"] == "context-member" for r in rows))

    def test_two_common_classes(self):
        rows, _ = cv.parse_instance(fixture("two_classes_alphabet_like_instance.xml"))
        self.assertEqual({r["symbol_raw"]: classify(r["class_title_raw"])[1] for r in rows},
                         {"SYNG": "class-a-common", "SYNK": "class-c-common"})
        rows, _ = cv.parse_instance(fixture("two_classes_out_of_order_instance.xml"))
        self.assertEqual({r["symbol_raw"]: r["class_title_raw"] for r in rows},
                         {"BRK.A": "Class A Common Stock", "BRK.B": "Class B Common Stock"})

    def test_no_trading_symbol_flag(self):
        rows, _ = cv.parse_instance(fixture("no_trading_symbol_instance.xml"))
        flags = {r["class_title_raw"]: r["no_trading_symbol_flag"] for r in rows}
        self.assertEqual(flags, {"Common Stock": None, "Warrants": 1})

    def test_malformed_values_are_kept_raw_and_conflicts_unaligned(self):
        rows, summary = cv.parse_instance(fixture("malformed_values_instance.xml"))
        common = [r for r in rows if r["row_kind"] == "class"]
        self.assertEqual((common[0]["symbol_raw"], common[0]["exchange"]), ("N/A", "OTHER"))
        unaligned = [r for r in rows if r["row_kind"] == "unaligned"]
        self.assertEqual(len(unaligned), 1)  # two titles in one context: never a member
        self.assertEqual(summary["cover_state"], "classes")

    def test_inline_primary_document(self):
        rows, summary = cv.parse_ixbrl(fixture("single_class_primary.htm"))
        self.assertEqual(self.classes(rows), {("Common Stock, $0.00001 par value per share", "SYNI", "NASDAQ")})
        self.assertEqual(summary["cover_state"], "classes")

    def test_cover_states(self):
        self.assertEqual(cv.parse_instance(fixture("no_12b_instance.xml"))[1]["cover_state"], "no-12b")
        self.assertEqual(cv.parse_instance(fixture("legacy_dei_only_instance.xml"))[1]["cover_state"], "none")

    def test_dtd_and_malformed_xml_are_refused(self):
        with self.assertRaises(cv.CoverParseError):
            cv.parse_instance(fixture("entity_refused_instance.xml"))
        with self.assertRaises(cv.CoverParseError):
            cv.parse_instance("<xbrli:xbrl>")
        with self.assertRaises(cv.CoverParseError):
            cv.parse_ixbrl("<html><!DOCTYPE html [<!ENTITY a 'b'>]></html>")

    def _loose(self, members):
        ctx = "".join(f'<xbrli:context id="{c}"><xbrli:entity><xbrli:segment><xbrldi:explicitMember '
                      f'dimension="dei:EntityListingsExchangeAxis">{m}</xbrldi:explicitMember></xbrli:segment>'
                      f'</xbrli:entity></xbrli:context>' for c, m in members)
        return ctx

    def test_unresolved_facts_attach_only_to_a_single_class(self):
        head = ('<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:dei="http://xbrl.sec.gov/dei/2023" '
                'xmlns:xbrldi="http://xbrl.org/2006/xbrldi">'
                '<xbrli:context id="D"><xbrli:entity></xbrli:entity></xbrli:context>'
                + self._loose([("E1", "x:NyseMember")]) + '<dei:EntityFileNumber contextRef="D">1</dei:EntityFileNumber>')
        one = head + ('<dei:Security12bTitle contextRef="D">Common Stock</dei:Security12bTitle>'
                      '<dei:TradingSymbol contextRef="E1">SYNL</dei:TradingSymbol>'
                      '<dei:SecurityExchangeName contextRef="E1">NYSE</dei:SecurityExchangeName></xbrli:xbrl>')
        rows, _ = cv.parse_instance(one)
        self.assertEqual([(r["alignment"], r["symbol_raw"], r["exchange"]) for r in rows],
                         [("context-default", "SYNL", "NYSE")])
        two = head.replace('</xbrli:entity></xbrli:context><xbrli:context id="E1">',
                           '</xbrli:entity></xbrli:context><xbrli:context id="E1">') + (
            '<xbrli:context id="M1"><xbrli:entity><xbrli:segment><xbrldi:explicitMember '
            'dimension="us-gaap:StatementClassOfStockAxis">x:AMember</xbrldi:explicitMember></xbrli:segment>'
            '</xbrli:entity></xbrli:context>'
            '<xbrli:context id="M2"><xbrli:entity><xbrli:segment><xbrldi:explicitMember '
            'dimension="us-gaap:StatementClassOfStockAxis">x:BMember</xbrldi:explicitMember></xbrli:segment>'
            '</xbrli:entity></xbrli:context>'
            '<dei:Security12bTitle contextRef="M1">Class A Common Stock</dei:Security12bTitle>'
            '<dei:Security12bTitle contextRef="M2">Class B Common Stock</dei:Security12bTitle>'
            '<dei:TradingSymbol contextRef="E1">SYNL</dei:TradingSymbol></xbrli:xbrl>')
        rows, summary = cv.parse_instance(two)
        self.assertEqual(sorted(r["alignment"] for r in rows), ["context-member", "context-member", "unaligned"])
        self.assertEqual([r["symbol_raw"] for r in rows if r["row_kind"] == "unaligned"], ["SYNL"])
        self.assertTrue(all(r["symbol_raw"] is None for r in rows if r["row_kind"] == "class"))

    def test_cover_selection_v2_adds_the_first_cover_of_every_cik(self):
        """v1 took the first 10-Q from 2019-06-15 only for a CIK without listing events (or after an earlier
        event): a CIK whose events all come later and that files no 10-K after 2019-06-15 had no cover."""
        def row(acc, form, filed, cik="0000000009"):
            return {"cik": cik, "accession": acc, "form": form, "filed_date": filed, "primary_document": f"{acc}.htm",
                    "knowable_at": f"{filed}T21:00:00Z", "acceptance_datetime": f"{filed}T20:05:00Z"}
        index = [row("q1", "10-Q", "2019-08-05"), row("q2", "10-Q", "2019-11-04"), row("q3", "10-Q", "2020-02-03"),
                 row("old", "10-Q", "2019-05-06"), row("k1", "10-K", "2020-02-20", cik="0000000010"),
                 row("q4", "10-Q", "2020-05-05", cik="0000000010")]
        events = [{"cik": "0000000009", "form": "25-NSE", "role": "subject", "filed_date": "2020-03-23"},
                  {"cik": "0000000010", "form": "8-A12B", "role": "subject", "filed_date": "2020-04-01"}]
        v1 = cv.select_cover_targets(index, events)
        self.assertEqual([t["accession"] for t in v1], ["k1", "q4"])               # CIK 9 has no cover at all
        v2 = cv.select_targets_v2(index, events)
        self.assertEqual([t["accession"] for t in v2], ["q1", "k1", "q4"])          # + the first cover per CIK
        self.assertEqual(v2[0]["acceptance_datetime"], "2019-08-05T20:05:00Z")
        self.assertEqual(cv.SELECTION_RULE, "cover-selection-v2")

    def test_instance_name(self):
        self.assertEqual(cv.instance_name("syn-20231231.htm"), "syn-20231231_htm.xml")
        self.assertIsNone(cv.instance_name("a/b.htm"))
        self.assertIsNone(cv.instance_name("doc.txt"))
        self.assertIsNone(cv.instance_name(None))


class TestCoverIngest(unittest.TestCase):
    """L3 v2 with a fake transport: instance first, primary-document fallback, rows and resumability."""

    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("store.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_instance_then_fallback(self):
        base = "/Archives/edgar/data/1/000000000123000001/"
        base2 = "/Archives/edgar/data/1/000000000123000002/"
        transport = FakeTransport()
        transport.add(base + "syn-20231231_htm.xml", ok_text(fixture("single_class_instance.xml")))
        transport.add(base2 + "syn-20240331_htm.xml", ok_text("", status=404))
        transport.add(base2 + "syn-20240331.htm", ok_text(fixture("single_class_primary.htm")))
        client = _client(transport)
        targets = [{"cik": "0000000001", "accession": "0000000001-23-000001", "form": "10-K",
                    "filed_date": "2024-02-01", "knowable_at": "2024-02-01T21:00:00Z",
                    "acceptance_datetime": "2024-02-01T21:00:00Z", "primary_document": "syn-20231231.htm"},
                   {"cik": "0000000001", "accession": "0000000001-23-000002", "form": "10-Q",
                    "filed_date": "2024-05-01", "knowable_at": "2024-05-01T21:00:00Z",
                    "acceptance_datetime": None, "primary_document": "syn-20240331.htm"},
                   {"cik": "0000000001", "accession": "0000000001-23-000003", "form": "10-Q",
                    "filed_date": "2024-08-01", "knowable_at": "2024-08-01T21:00:00Z",
                    "acceptance_datetime": None, "primary_document": None}]
        with ResearchStoreWriter(self.path) as writer:
            counts = cv.ingest_cover_facts_v2(client, writer, targets=targets, run_id="r1", fetched_at=FETCHED)
            again = cv.ingest_cover_facts_v2(client, writer, targets=targets, run_id="r2", fetched_at=FETCHED)
        self.assertEqual((counts[cv.SOURCE_INSTANCE], counts[cv.SOURCE_IXBRL], counts["instance_404"],
                          counts["no_primary_document"], counts["class_rows"]), (1, 1, 1, 1, 2))
        self.assertEqual(again["already_stored"], 2)
        reader = ResearchStoreReaderV3(self.path)
        try:
            rows = reader.as_of_v3(DEV_EVIDENCE_LAST).cover_facts_v2("0000000001")
        finally:
            reader.close()
        self.assertEqual(sorted((r["row_kind"], r["parse_source"]) for r in rows),
                         [("class", "ixbrl-primary"), ("class", "xbrl-instance"), ("filing", "ixbrl-primary"),
                          ("filing", "xbrl-instance")])
        self.assertTrue(all(r["parser_version"] == "dei-cover-v2" for r in rows))


# ---------------------------------------------------------------------------- seal date hardening
class TestSealDateEncodings(unittest.TestCase):
    def test_every_encoding(self):
        ten_west = timezone(timedelta(hours=-10))
        for value, period in (
                ("2025-11-30", "development"), ("2025-12-01", "holdout"),
                ("2025-11-30T23:30:00-10:00", "holdout"), ("2025-11-30 23:30:00-10:00", "holdout"),
                ("2025-11-30T23:59:59Z", "development"), ("2025-12-01T03:00:00Z", "holdout"),
                ("2025-11-30T23:00:00+09:00", "development"), ("2025-11-30T12:00:00", "development"),
                (datetime(2025, 11, 30, 23, 30, tzinfo=ten_west), "holdout"),
                (datetime(2025, 12, 1, 3, 0, tzinfo=timezone.utc), "holdout"),
                (datetime(2025, 11, 30, 23, 30), "development"), (date(2025, 11, 30), "development"),
                ("2026-11-30T23:30:00-10:00", "post-window")):
            self.assertEqual(period_of(value), period, repr(value))

    def test_refused_encodings(self):
        for value in ("20251130", "20251201160512", "2025-W48-7", "2025-11-30Tjunk", "2025-11-30T25:00:00Z",
                      "1764547200", 1764547200, 1764547200.0, True, "0001193125-25-301234"):
            with self.assertRaises(SealedReadError, msg=repr(value)):
                seal_date(value)


# ---------------------------------------------------------------------------- schema v3, writer, reader
class TestSchemaV3(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.path = self.tmp.join("store.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_migration_is_additive_idempotent_and_append_only(self):
        with ResearchStoreWriter(self.path) as writer:
            writer.add_cover_fact_v2(cik="0000000001", accession="a1", form="10-K", filed_date="2024-02-01",
                                     knowable_at="2024-02-01T21:00:00Z", fetched_at=FETCHED, row_kind="filing",
                                     cover_state="classes", parse_source="xbrl-instance")
        with ResearchStoreWriter(self.path) as writer:  # second open: no change, no error
            writer.migrate_v3()
        conn = sqlite3.connect(self.path)
        try:
            self.assertEqual(conn.execute("SELECT value FROM rs_store_meta WHERE key='schema_v3'").fetchone()[0],
                             "research-store-v3")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rs_sec_cover_facts_v2").fetchone()[0], 1)
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("UPDATE rs_sec_cover_facts_v2 SET cik = 'x'")
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("DELETE FROM rs_sec_cover_facts_v2")
        finally:
            conn.close()

    def test_a_cover_fact_is_never_knowable_before_its_acceptance(self):
        from src.research_store.writer import ResearchStoreError
        with ResearchStoreWriter(self.path) as writer:
            with self.assertRaises(ResearchStoreError):
                writer.add_cover_fact_v2(cik="1", accession="a", form="10-K", filed_date="2024-02-01",
                                         acceptance_datetime="2024-02-01T21:00:00Z",
                                         knowable_at="2024-02-01T20:00:00Z", fetched_at=FETCHED,
                                         row_kind="filing", cover_state="none", parse_source="none")

    def test_the_v2_tables_are_unchanged(self):
        from src.research_store.schema_v2 import TABLES_V2
        from src.research_store.schema_v3 import TABLES_V3
        self.assertFalse(set(TABLES_V2) & set(TABLES_V3))
        for ddl in TABLES_V3.values():
            self.assertNotIn("ALTER", ddl.upper())

    def test_evidence_past_development_needs_an_unseal(self):
        with ResearchStoreWriter(self.path):
            pass
        reader = ResearchStoreReaderV3(self.path)
        try:
            reader.as_of_v3(DEV_EVIDENCE_LAST).cover_facts_v2()
            for call in ("cover_facts_v2", "sealed_filing_index", "sealed_listing_events"):
                with self.assertRaises(SealedReadError):
                    getattr(reader.as_of_v3("2025-12-01T00:00:00Z"), call)()
            with self.assertRaises(SealedReadError):
                reader.as_of_v3("2025-12-01T00:00:00Z").sealed_item_filings(["2.01"])
            token = UnsealToken("ab" * 32)  # no unseal row for it: still sealed
            with self.assertRaises(SealedReadError):
                reader.as_of_v3("2025-12-01T00:00:00Z", unseal=token).cover_facts_v2()
            with self.assertRaises(SealedReadError):
                reader.as_of_v3(DEV_EVIDENCE_LAST).daily_bars_v3("sm3:x", "2025-11-01", "2025-12-01")
        finally:
            reader.close()

    def test_reader_v3_requires_the_migration(self):
        from src.research_store.reader_v2 import ResearchStoreReaderV2  # noqa: F401
        with ResearchStoreWriter(self.path):
            pass
        conn = sqlite3.connect(self.path)
        conn.execute("DROP TRIGGER IF EXISTS rs_store_meta_no_delete")
        try:
            conn.execute("DELETE FROM rs_store_meta WHERE key = 'schema_v3'")
            conn.commit()
        except sqlite3.DatabaseError:
            conn.close()
            self.skipTest("rs_store_meta is append-only in this schema")
        conn.close()
        with self.assertRaises(ResearchStoreReadError):
            ResearchStoreReaderV3(self.path)


# ---------------------------------------------------------------------------- coverage and master v3
CIK = "0000000007"


def listing(accession, filed, classes, *, state="classes", knowable=None, complete=True):
    """A CoverListing with {key: (symbol, exchange)} common classes."""
    known = knowable or f"{filed}T21:00:00Z"
    item = sm3.CoverListing(accession, CIK, "10-K", filed, known, state, complete)
    for key, (symbol, exchange) in classes.items():
        item.classes[key] = {"titles": [key], "symbols": [symbol] if symbol else [], "invalid": [],
                             "exchanges": [exchange] if exchange else [], "no_symbol": False}
    return item


def quarters(start="2019-01-01", end="2025-12-31"):
    return set(quarters_between(start, end))


def coverage(periodic=(), covers=(), done=None):
    return Coverage(quarters_done=quarters() if done is None else done, periodic_rows=list(periodic),
                    cover_filings=list(covers))


def item(accession, filed, code="2.01"):
    return {"cik": CIK, "accession": accession, "form": "8-K", "filed_date": filed, "item_code": code,
            "knowable_at": f"{filed}T21:00:00Z"}


def form25(accession, filed):
    eff = (date.fromisoformat(filed) + timedelta(days=10)).isoformat()
    return {"cik": CIK, "accession": accession, "form": "25-NSE", "role": "subject", "filed_date": filed,
            "effective_date": eff, "knowable_at": f"{filed}T21:00:00Z"}


def build(listings, *, events=(), items=(), cov=None, cutoff=DEV_EVIDENCE_LAST, sealed=True):
    return sm3.build_cik(CIK, listings, coverage=cov or coverage(), events=events, items=items,
                         evidence_cutoff=cutoff, sealed_cutoff=sealed)


class TestCoverage(unittest.TestCase):
    def test_window_reasons(self):
        periodic = [{"cik": CIK, "accession": "q1", "form": "10-Q", "filed_date": "2022-05-01"}]
        cov = coverage(periodic, [{"accession": "q1", "cover_state": "classes"}])
        self.assertEqual(cov.window(CIK, "2022-04-01", "2022-07-30"), (True, None))
        self.assertEqual(cov.window(CIK, "2018-04-01", "2018-07-30"), (False, "before-cover-tagging"))
        self.assertEqual(coverage(periodic, done=quarters("2019-01-01", "2022-03-31"))
                         .window(CIK, "2022-04-01", "2022-07-30"), (False, "index-quarter-missing"))
        self.assertEqual(coverage(periodic).window(CIK, "2022-04-01", "2022-07-30"),
                         (False, "periodic-cover-not-fetched"))
        self.assertEqual(coverage(periodic, [{"accession": "q1", "cover_state": "unaligned-only"}])
                         .window(CIK, "2022-04-01", "2022-07-30"), (False, "periodic-cover-uninformative"))


class TestMasterV3(unittest.TestCase):
    def test_rename_is_not_a_cessation(self):
        segs = build([listing("c1", "2020-02-01", {"common": ("SYNO", "NYSE")}),
                      listing("c2", "2021-02-01", {"common": ("SYNP", "NYSE")}),
                      listing("c3", "2022-02-01", {"common": ("SYNP", "NASDAQ")})])
        self.assertEqual(len(segs), 1)
        seg = segs[0]
        self.assertEqual((seg.status, seg.listed_from, seg.listed_to), ("open", None, None))
        self.assertEqual([(r.value, r.valid_from, r.valid_to) for r in seg.symbols],
                         [("SYNO", None, "2021-02-01"), ("SYNP", "2021-02-01", None)])
        self.assertEqual([r.value for r in seg.exchanges], ["NYSE", "NASDAQ"])

    def test_rule_a_closes_inside_coverage_and_dates_by_form25(self):
        covers = [listing("c1", "2020-02-01", {"common": ("SYNO", "NYSE")}),
                  listing("c2", "2021-02-01", {}, state="no-12b")]
        seg = build(covers)[0]
        self.assertEqual((seg.status, seg.close_rule, seg.listed_to, seg.close_dating, seg.close_known),
                         ("closed", "absent-from-cover", "2021-02-01", "absence-cover-upper-bound",
                          "2021-02-01T21:00:00Z"))
        seg = build(covers, events=[form25("f25", "2020-09-01")])[0]
        self.assertEqual((seg.listed_to, seg.close_dating), ("2020-09-11", "form25-plus-10"))

    def test_rule_a_needs_a_complete_cover_inside_coverage(self):
        covers = [listing("c1", "2020-02-01", {"common": ("SYNO", "NYSE")}),
                  listing("c2", "2021-02-01", {}, state="classes", complete=False),
                  listing("c3", "2021-05-01", {}, state="unaligned-only"),
                  listing("c4", "2021-08-01", {}, state="none")]
        self.assertEqual(build(covers)[0].status, "open")
        outside = coverage(done=quarters("2019-01-01", "2020-12-31"))
        seg = build([covers[0], listing("c5", "2021-02-01", {}, state="no-12b")], cov=outside)[0]
        self.assertEqual(seg.status, "open")
        self.assertIn("coverage_gap:cover-outside-coverage", seg.notes)

    def test_one_class_closing_leaves_the_other_open(self):
        segs = build([listing("c1", "2020-02-01", {"class-a-common": ("SYNA", "NYSE"),
                                                   "class-b-common": ("SYNB", "NYSE")}),
                      listing("c2", "2021-02-01", {"class-a-common": ("SYNA", "NYSE")})])
        status = {s.class_key: s.status for s in segs}
        self.assertEqual(status, {"class-a-common": "open", "class-b-common": "closed"})

    def test_relisting_opens_a_second_segment(self):
        segs = build([listing("c1", "2020-02-01", {"common": ("SYNO", "NYSE")}),
                      listing("c2", "2021-02-01", {}, state="no-12b"),
                      listing("c3", "2022-02-01", {"common": ("SYNQ", "NASDAQ")})])
        self.assertEqual([(s.segment_no, s.listed_from, s.listed_to, s.open_basis) for s in segs],
                         [(1, None, "2021-02-01", "cover-listing"),
                          (2, "2022-02-01", None, "relisting-cover-upper-bound")])
        self.assertNotEqual(segs[0].security_id, segs[1].security_id)

    def test_rule_b_closes_a_covered_window_and_dates_by_form25(self):
        covers = [listing("c1", "2021-02-01", {"common": ("SYNO", "NYSE")})]
        segs = build(covers, items=[item("k1", "2022-03-01")])
        self.assertEqual((segs[0].status, segs[0].close_rule, segs[0].listed_to, segs[0].close_dating),
                         ("closed", "item-201-301-no-cover", "2022-03-01", "item-8k-filed-date"))
        self.assertEqual(segs[0].close_known, "2022-06-30T03:59:59Z")  # end of 2022-06-29 (+120 days), New York EDT
        segs = build(covers, items=[item("k1", "2022-03-01")], events=[form25("f25", "2022-03-05")])
        self.assertEqual((segs[0].listed_to, segs[0].close_dating), ("2022-03-15", "form25-plus-10"))

    def test_rule_b_refused_when_a_periodic_filing_is_not_fetched(self):
        cov = coverage([{"cik": CIK, "accession": "q9", "form": "10-Q", "filed_date": "2022-05-01"}])
        seg = build([listing("c1", "2021-02-01", {"common": ("SYNO", "NYSE")})],
                    items=[item("k1", "2022-03-01")], cov=cov)[0]
        self.assertEqual(seg.status, "open")
        self.assertIn("coverage_gap:periodic-cover-not-fetched", seg.notes)

    def test_form25_alone_closes_nothing(self):
        seg = build([listing("c1", "2021-02-01", {"common": ("SYNO", "NYSE")})],
                    events=[form25("f25", "2022-03-01")])[0]
        self.assertEqual(seg.status, "open")
        self.assertIn("form25-unconfirmed", seg.notes)

    def test_a_window_crossing_the_seal_is_unconfirmed_sealed(self):
        seg = build([listing("c1", "2025-02-01", {"common": ("SYNO", "NYSE")})],
                    items=[item("k1", "2025-10-15")])[0]
        self.assertEqual((seg.status, seg.listed_to, seg.close_known),
                         ("closure_unconfirmed_sealed", None, DEV_EVIDENCE_LAST))
        seg = build([listing("c1", "2023-02-01", {"common": ("SYNO", "NYSE")})], items=[item("k1", "2023-10-15")],
                    cutoff="2023-12-31T23:59:59Z", sealed=False)[0]
        self.assertEqual(seg.status, "open")  # an earlier point-in-time build: pending, not sealed

    def test_strict_versions_and_static_final_rows(self):
        segs = build([listing("c1", "2020-02-01", {"common": ("SYNO", "NYSE")}),
                      listing("c2", "2021-02-01", {"common": ("SYNP", "NYSE")}),
                      listing("c3", "2022-02-01", {}, state="no-12b")])
        master, attrs = sm3.segment_rows(segs[0], family="strict", names={})
        self.assertEqual([(m["status"], m["listed_to"], m["knowable_at"]) for m in master],
                         [("open", None, "2020-02-01T21:00:00Z"), ("closed", "2022-02-01", "2022-02-01T21:00:00Z")])
        symbol_rows = [(a["value"], a["valid_from"], a["valid_to"], a["knowable_at"]) for a in attrs
                       if a["attribute"] == "symbol"]
        self.assertEqual(symbol_rows, [("SYNO", None, None, "2020-02-01T21:00:00Z"),
                                       ("SYNO", None, "2021-02-01", "2021-02-01T21:00:00Z"),
                                       ("SYNP", "2021-02-01", None, "2021-02-01T21:00:00Z"),
                                       ("SYNP", "2021-02-01", "2022-02-01", "2022-02-01T21:00:00Z")])
        master, attrs = sm3.segment_rows(segs[0], family="static-reference", names={})
        self.assertEqual([(m["status"], m["listed_to"]) for m in master], [("closed", "2022-02-01")])
        self.assertEqual(len([a for a in attrs if a["attribute"] == "symbol"]), 2)


class TestCoverListings(unittest.TestCase):
    def rows(self, accession, filed, classes, state="classes"):
        out = [{"row_kind": "filing", "accession": accession, "cik": CIK, "form": "10-K", "filed_date": filed,
                "knowable_at": f"{filed}T21:00:00Z", "cover_state": state}]
        for title, symbol, exchange, alignment, kind in classes:
            out.append({"row_kind": kind, "accession": accession, "cik": CIK, "context_ref": title,
                        "class_member": None, "alignment": alignment, "class_title_raw": title,
                        "symbol_raw": symbol, "exchange_raw": exchange, "exchange": exchange,
                        "no_trading_symbol_flag": None})
        return out

    def test_par_wording_change_keeps_one_class_and_preferred_is_not_a_segment(self):
        rows = self.rows("c1", "2020-02-01", [("Class A Common Stock, par value $0.000006 per share", "SYNF", "NASDAQ",
                                                "context-member", "class"),
                                               ("Preferred Stock, Series A", "SYNF.PA", "NASDAQ", "context-member",
                                                "class")]) + \
            self.rows("c2", "2021-02-01", [("Class A Common Stock, $0.000006 par value", "SYNM", "NASDAQ",
                                            "context-member", "class")])
        listings = sm3.cover_listings(rows)[CIK]
        self.assertEqual([sorted(l.classes) for l in listings], [["class-a-common"], ["class-a-common"]])
        self.assertEqual(listings[0].other_kinds, {"preferred_or_depositary": 1})
        segs = build(listings)
        self.assertEqual(len(segs), 1)
        self.assertEqual([r.value for r in segs[0].symbols], ["SYNF", "SYNM"])

    def test_a_line_without_a_valid_symbol_or_known_exchange_lists_nothing(self):
        """JCP pattern: after the delisting the cover keeps the 12(b) line with `*` as symbol and exchange; the
        class is no longer listed, so a complete cover closes it by rule (a), dated by the Form 25 between."""
        rows = (self.rows("c1", "2020-02-01", [("Common Stock", "SYNJ", "NYSE", "context-member", "class")])
                + self.rows("c2", "2020-06-12", [("Common Stock", "*", "*", "context-member", "class")])
                + self.rows("c3", "2020-08-01", [("Common Stock", "\ufffd", "NYSE", "context-member", "class")]))
        for row in rows:
            if row.get("exchange_raw") == "*":
                row["exchange"] = "OTHER"
        listings = sm3.cover_listings(rows)[CIK]
        self.assertEqual([sorted(l.classes) for l in listings], [["common"], [], ["common"]])
        self.assertEqual(listings[1].other_kinds, {"no-valid-symbol-or-exchange": 1})
        segs = build(listings[:2], events=[form25("f25", "2020-05-18")])
        self.assertEqual((segs[0].status, segs[0].listed_to, segs[0].close_dating),
                         ("closed", "2020-05-28", "form25-plus-10"))
        segs = build([listings[0], listings[2]])         # a known exchange keeps the line listed (junk symbol)
        self.assertEqual((segs[0].status, segs[0].notes.get("symbol-invalid:non-ascii")), ("open", 1))

    def test_unaligned_12b_row_makes_the_cover_incomplete(self):
        rows = self.rows("c1", "2020-02-01", [("Common Stock", "SYNO", "NYSE", "context-member", "class"),
                                              ("Class B Common Stock", "SYNX", None, "unaligned", "unaligned")])
        listing_ = sm3.cover_listings(rows)[CIK][0]
        self.assertFalse(listing_.complete)
        self.assertFalse(listing_.absence_informative)


if __name__ == "__main__":
    unittest.main()
