"""
M09 A4: `universe-v1` on synthetic securities: a rename, a reused ticker, delistings by
acquisition and by bankruptcy, a reverse split crossing $5, an ETF and an ADR, an
uncertain name confirmed (or not) by SEC data, an IEX-only series, an excluded exchange.
M09 Part B (live-sample findings): SEC symbology rows never make a symbol ambiguous; an active
uncertain name links to its CIK by an exact current ticker; zero-volume carry-forward bars are
not trades.
"""

import unittest
from datetime import date

from src.research_store.reader import ResearchStoreReader
from src.research_store.timeutil import ResearchCalendar
from src.research_store.universe import (RULE_VERSION, build_membership, classify_name, membership_cutoff,
                                         write_membership)
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import TempDir

FETCHED = "2026-12-08T12:00:00Z"
CAL = ResearchCalendar()


def sessions(start, end):
    return [d.isoformat() for d in CAL.sessions(date.fromisoformat(start), date.fromisoformat(end))]


class TestUniverse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TempDir()
        cls.path = cls.tmp.join("research.db")
        w = ResearchStoreWriter(cls.path)

        def security(key, symbol, name, exchange="NASDAQ", status="active", cik=None):
            from src.research_store.universe import classify_name as cn
            kind, basis = cn(symbol, name)
            w.add_security(source="alpaca", security_key=key, symbol=symbol, name=name, security_type=kind,
                           type_basis=basis, exchange=exchange, status=status, cik=cik, fetched_at=FETCHED,
                           knowable_at=FETCHED)

        def interval(symbol, key, valid_from=None, valid_to=None, cik=None):
            w.add_symbol_interval(source="alpaca", symbol=symbol, security_key=key, basis="test-interval",
                                  valid_from=valid_from, valid_to=valid_to, cik=cik, fetched_at=FETCHED,
                                  knowable_at=FETCHED)

        def bars(symbol, start, end, close, volume, feed="sip"):
            w.add_bars(source="alpaca", feed=feed, fetched_at=FETCHED, vintage="2026-12-08",
                       bars=[{"symbol": symbol, "session_date": d, "open": close, "high": close, "low": close,
                              "close": close, "volume": volume} for d in sessions(start, end)])

        # a plain member
        security("alpaca:PLAIN", "PLN", "Plain Corp. Common Stock")
        bars("PLN", "2015-09-01", "2016-07-29", 50.0, 200_000)
        # rename: OLDN until 2016-03-31, NEWN from 2016-04-01 (one security)
        security("alpaca:REN", "NEWN", "Renamed Platforms Inc. Class A Common Stock")
        interval("OLDN", "alpaca:REN", valid_to="2016-03-31")
        interval("NEWN", "alpaca:REN", valid_from="2016-04-01")
        bars("OLDN", "2015-09-01", "2016-03-31", 40.0, 300_000)
        bars("NEWN", "2016-04-01", "2016-07-29", 41.0, 300_000)
        # ticker reuse: REU held by company A (delisted 2016-02-29), then by company B from 2016-04-01
        security("alpaca:REUA", "REU", "Reuse Alpha Inc. Common Stock", status="inactive")
        security("alpaca:REUB", "REU", "Reuse Beta Corp. Common Stock")
        interval("REU", "alpaca:REUA", valid_to="2016-02-29")
        interval("REU", "alpaca:REUB", valid_from="2016-04-01")
        bars("REU", "2015-09-01", "2016-02-29", 30.0, 400_000)
        bars("REU", "2016-04-01", "2016-07-29", 7.0, 2_000_000)
        # acquisition: trades until 2016-03-15, then delisted
        security("alpaca:ACQ", "ACQ", "Acquired Target Inc. Common Stock", status="inactive")
        bars("ACQ", "2015-09-01", "2016-03-15", 25.0, 400_000)
        # bankruptcy: falls below $5 from 2016-02-01, delisted 2016-04-29
        security("alpaca:BKR", "BKR", "Bankrupt Retail Corp Common Stock", status="inactive")
        bars("BKR", "2015-09-01", "2016-01-29", 9.0, 1_000_000)
        bars("BKR", "2016-02-01", "2016-04-29", 0.8, 3_000_000)
        # reverse split 1:10 on 2016-03-01: $2 -> $20 (raw)
        security("alpaca:RVS", "RVS", "Reverse Split Bio Inc. Common Stock")
        bars("RVS", "2015-09-01", "2016-02-29", 2.0, 10_000_000)
        bars("RVS", "2016-03-01", "2016-07-29", 20.0, 1_000_000)
        w.add_corporate_action(source="alpaca", action_type="reverse_split", symbol="RVS", ex_date="2016-03-01",
                               old_rate=10, new_rate=1, fetched_at=FETCHED)
        # exclusion controls
        security("alpaca:ETF", "SPYX", "Example S&P 500 ETF Trust", exchange="ARCA")
        bars("SPYX", "2015-09-01", "2016-07-29", 200.0, 5_000_000)
        security("alpaca:ADR", "FORX", "Foreign Example plc American Depositary Shares")
        bars("FORX", "2015-09-01", "2016-07-29", 30.0, 1_000_000)
        # uncertain name, confirmed by an 8-K accepted 2016-01-15 (CIK linked through an interval)
        security("alpaca:UNC", "ZETA", "Zeta Holdings")
        interval("ZETA", "alpaca:UNC", cik="0000777777")
        bars("ZETA", "2015-09-01", "2016-07-29", 15.0, 1_000_000)
        w.add_filing_8k(accession="0000777777-16-000001", cik="0000777777", form="8-K", filed_date="2016-01-15",
                        acceptance_datetime="2016-01-15T21:30:00Z", fetched_at=FETCHED)
        # uncertain name with no SEC data
        security("alpaca:UNK", "OMGA", "Omega Holdings")
        bars("OMGA", "2015-09-01", "2016-07-29", 15.0, 1_000_000)
        # IEX-only series, and an excluded exchange
        security("alpaca:IEX", "IEXO", "Iex Only Corp. Common Stock")
        bars("IEXO", "2015-09-01", "2016-07-29", 50.0, 200_000, feed="iex")
        security("alpaca:OTC", "OTCX", "Otc Listed Inc. Common Stock", exchange="OTC")
        bars("OTCX", "2015-09-01", "2016-07-29", 50.0, 200_000)
        # M09 B2: SEC current-ticker symbology rows (cik: keys) beside the vendor's securities
        def sec_ticker(symbol, cik):
            w.add_symbol_interval(source="sec-submissions", symbol=symbol, security_key=f"cik:{cik}", cik=cik,
                                  basis="sec-submissions-current", fetched_at=FETCHED, knowable_at=FETCHED)
        sec_ticker("PLN", "0000111111")                        # must not make PLN ambiguous
        security("alpaca:LNK", "LNKX", "Link Holdings")        # active, uncertain, linked by current ticker
        bars("LNKX", "2015-09-01", "2016-07-29", 15.0, 1_000_000)
        sec_ticker("LNKX", "0000888888")
        w.add_filing_8k(accession="0000888888-16-000001", cik="0000888888", form="8-K", filed_date="2016-01-15",
                        acceptance_datetime="2016-01-15T21:30:00Z", fetched_at=FETCHED)
        security("alpaca:LNKI", "LNKI", "Linked Inactive Holdings", status="inactive")  # never linked
        bars("LNKI", "2015-09-01", "2016-07-29", 15.0, 1_000_000)
        sec_ticker("LNKI", "0000888888")
        security("alpaca:AMB", "AMBX", "Ambiguous Link Holdings")  # two CIKs hold the ticker: no link
        bars("AMBX", "2015-09-01", "2016-07-29", 15.0, 1_000_000)
        sec_ticker("AMBX", "0000888888")
        sec_ticker("AMBX", "0000999999")
        # renamed after an earlier asset-master fetch: its old symbol now belongs to another SEC issuer
        security("alpaca:RNL", "NEWL", "Newlink Holdings")
        interval("OLDL", "alpaca:RNL")
        bars("NEWL", "2015-09-01", "2016-07-29", 15.0, 1_000_000)
        sec_ticker("OLDL", "0000555555")
        w.add_filing_8k(accession="0000555555-16-000001", cik="0000555555", form="8-K", filed_date="2016-01-15",
                        acceptance_datetime="2016-01-15T21:30:00Z", fetched_at=FETCHED)
        # zero-volume carry-forward bars after the last trade (2016-03-15), as the vendor returns them
        security("alpaca:ZVL", "ZVL", "Zero Volume Corp. Common Stock", status="inactive")
        bars("ZVL", "2015-09-01", "2016-03-15", 25.0, 400_000)
        bars("ZVL", "2016-03-16", "2016-07-29", 25.0, 0)
        # an unattributed reuse: two securities share a symbol with no intervals
        security("alpaca:DUP1", "DUP", "Duplicate One Inc. Common Stock")
        security("alpaca:DUP2", "DUP", "Duplicate Two Inc. Common Stock")
        bars("DUP", "2015-09-01", "2016-07-29", 50.0, 200_000)
        w.close()
        cls.reader = ResearchStoreReader(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.reader.close()
        cls.tmp.cleanup()

    def reasons(self, day, mode="static-reference"):
        return {r["security_key"]: r for r in build_membership(self.reader, day, classification_mode=mode)}

    def test_plain_member_and_inputs(self):
        row = self.reasons("2016-02-01")["alpaca:PLAIN"]
        self.assertTrue(row["member"])
        self.assertEqual(row["rule_version"], RULE_VERSION)
        self.assertEqual(row["inputs"]["window_bars"], 60)
        self.assertEqual(row["inputs"]["median_dollar_volume_60"], 10_000_000.0)
        self.assertEqual(row["knowable_at"], "2016-01-29T22:00:00Z")  # Fri close 16:00 EST + 1 h

    def test_cutoff_is_the_previous_session(self):
        previous, cutoff = membership_cutoff(date(2016, 1, 4), CAL)
        self.assertEqual(previous, date(2015, 12, 31))
        self.assertEqual(cutoff, "2015-12-31T22:00:00Z")

    def test_rename_keeps_one_continuous_series(self):
        row = self.reasons("2016-05-02")["alpaca:REN"]
        self.assertTrue(row["member"], row["reason"])
        self.assertEqual(row["symbol"], "NEWN")
        self.assertEqual(row["inputs"]["window_bars"], 60)

    def test_reused_ticker_never_mixes_companies(self):
        early = self.reasons("2016-02-26")
        self.assertTrue(early["alpaca:REUA"]["member"])
        self.assertEqual(early["alpaca:REUB"]["reason"], "no-bars")
        late = self.reasons("2016-07-01")["alpaca:REUB"]
        self.assertTrue(late["member"], late["reason"])
        self.assertEqual(late["inputs"]["prior_close"], 7.0)  # B's price, never A's
        self.assertEqual(self.reasons("2016-07-01")["alpaca:REUA"]["reason"], "no-bars")
        dup = self.reasons("2016-02-01")
        self.assertEqual(dup["alpaca:DUP1"]["reason"], "ambiguous-symbol")
        self.assertEqual(dup["alpaca:DUP2"]["reason"], "ambiguous-symbol")

    def test_delisted_by_acquisition_is_included_while_it_qualified(self):
        self.assertTrue(self.reasons("2016-03-14")["alpaca:ACQ"]["member"])
        self.assertEqual(self.reasons("2016-04-15")["alpaca:ACQ"]["reason"], "stale-price")

    def test_delisted_by_bankruptcy(self):
        self.assertTrue(self.reasons("2016-01-29")["alpaca:BKR"]["member"])
        self.assertEqual(self.reasons("2016-02-03")["alpaca:BKR"]["reason"], "price-below-5")
        self.assertEqual(self.reasons("2016-06-01")["alpaca:BKR"]["reason"], "stale-price")

    def test_reverse_split_crossing_five_dollars_uses_raw_prices(self):
        self.assertEqual(self.reasons("2016-03-01")["alpaca:RVS"]["reason"], "price-below-5")
        row = self.reasons("2016-03-02")["alpaca:RVS"]
        self.assertTrue(row["member"], row["reason"])
        self.assertEqual(row["inputs"]["prior_close"], 20.0)

    def test_exclusion_controls(self):
        rows = self.reasons("2016-02-01")
        self.assertEqual(rows["alpaca:ETF"]["reason"], "excluded-type:etf_etn_fund")
        self.assertEqual(rows["alpaca:ADR"]["reason"], "excluded-type:adr")
        self.assertFalse(rows["alpaca:ETF"]["member"] or rows["alpaca:ADR"]["member"])
        self.assertEqual(rows["alpaca:OTC"]["reason"], "exchange-not-allowed")
        self.assertEqual(rows["alpaca:IEX"]["reason"], "feed-not-consolidated")

    def test_uncertain_type_needs_point_in_time_sec_confirmation(self):
        self.assertEqual(self.reasons("2016-01-15")["alpaca:UNC"]["reason"], "uncertain-security-type")
        confirmed = self.reasons("2016-01-19")["alpaca:UNC"]
        self.assertTrue(confirmed["member"], confirmed["reason"])
        self.assertTrue(confirmed["inputs"]["sec_confirmed"])
        self.assertEqual(self.reasons("2016-06-01")["alpaca:UNK"]["reason"], "uncertain-security-type")

    def test_sec_symbology_rows_never_make_a_symbol_ambiguous(self):
        row = self.reasons("2016-02-01")["alpaca:PLAIN"]
        self.assertTrue(row["member"], row["reason"])

    def test_active_uncertain_name_links_by_exact_current_ticker(self):
        before = self.reasons("2016-01-15")["alpaca:LNK"]
        self.assertEqual(before["reason"], "uncertain-security-type")       # the 8-K is not yet knowable
        row = self.reasons("2016-02-01")["alpaca:LNK"]
        self.assertTrue(row["member"], row["reason"])
        self.assertEqual((row["inputs"]["cik_link"], row["inputs"]["ciks"]), ("sec-current-ticker-v1", ["0000888888"]))
        inactive = self.reasons("2016-02-01")["alpaca:LNKI"]
        self.assertEqual(inactive["reason"], "uncertain-security-type")     # an inactive asset is never linked
        self.assertNotIn("cik_link", inactive["inputs"])
        ambiguous = self.reasons("2016-02-01")["alpaca:AMB"]
        self.assertEqual(ambiguous["reason"], "uncertain-security-type")    # two CIKs hold the ticker
        self.assertEqual(ambiguous["inputs"]["ciks"], [])

    def test_the_cik_link_uses_the_current_ticker_only(self):
        # M09 B5 review: a former symbol of the security never links it to the CIK now holding that symbol.
        row = self.reasons("2016-02-01")["alpaca:RNL"]
        self.assertEqual(row["reason"], "uncertain-security-type")
        self.assertNotIn("cik_link", row["inputs"])
        self.assertEqual(row["inputs"]["ciks"], [])

    def test_zero_volume_carry_forward_bars_are_not_trades(self):
        self.assertTrue(self.reasons("2016-03-14")["alpaca:ZVL"]["member"])
        stale = self.reasons("2016-04-15")["alpaca:ZVL"]
        self.assertEqual(stale["reason"], "stale-price")                    # never a member on filler bars
        self.assertGreater(stale["inputs"]["zero_volume_bars_ignored"], 0)
        self.assertEqual(self.reasons("2016-06-01")["alpaca:ZVL"]["reason"], "stale-price")

    def test_strict_mode_uses_only_reference_rows_knowable_at_the_cutoff(self):
        self.assertEqual(build_membership(self.reader, "2016-02-01", classification_mode="strict"), [])

    def test_membership_rows_are_stored_append_only(self):
        rows = build_membership(self.reader, "2016-02-01")
        tmp = TempDir()
        try:
            import shutil
            copy = tmp.join("research.db")
            shutil.copyfile(self.path, copy)
            with ResearchStoreWriter(copy) as writer:
                self.assertEqual(write_membership(writer, rows, fetched_at=FETCHED), len(rows))
                self.assertEqual(write_membership(writer, rows, fetched_at=FETCHED), 0)
            with ResearchStoreReader(copy) as reader:
                stored = reader.as_of("2016-01-29T22:00:00Z").universe("2016-02-01", RULE_VERSION)
                self.assertEqual(len(stored), len(rows))
                self.assertEqual(reader.as_of("2016-01-29T21:59:59Z").universe("2016-02-01", RULE_VERSION), [])
        finally:
            tmp.cleanup()

    def test_classification_rules(self):
        cases = {("AAPL", "Apple Inc. Common Stock"): "common_stock",
                 ("SPY", "SPDR S&P 500 ETF Trust"): "etf_etn_fund",
                 ("BABA", "Alibaba Group Holding Limited American Depositary Shares"): "adr",
                 ("ABC.WS", "Abc Corp Warrant"): "warrant",
                 ("SPAC.U", "Blank Check Acquisition Corp Units"): "unit",
                 ("XYZ-PA", "Xyz Corp 6.5% Series A Preferred Stock"): "preferred",
                 ("RGT.R", "Rights Co"): "right",
                 ("O", "Realty Income Corporation Common Stock"): "common_stock",
                 ("REIT", "Example Trust Common Shares of Beneficial Interest"): "common_stock",
                 ("CEF", "Adams Diversified Equity Fund Common Stock"): "etf_etn_fund",
                 ("NOPE", "Nope Holdings"): "uncertain"}
        for (symbol, name), expected in cases.items():
            self.assertEqual(classify_name(symbol, name)[0], expected, name)


if __name__ == "__main__":
    unittest.main()
