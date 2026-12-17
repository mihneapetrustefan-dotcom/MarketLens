"""
M10A2: the research-store-v3 backfill sources of `scripts/research_backfill.py`, offline and end to end on
synthetic responses: listing forms (index + submissions, the steps allowed on `main`) -> `sec-cover-v2`
(instance, then the inline primary document) -> `security-master-v3-build` -> `alpaca-bars-v3` (one
`bars-window-v2` series per segment run, + SPY) -> `bar-validation-v2` -> `universe-v3-build` ->
`sec-subtype-docs` (`subtype-scope-v3`); resume without new requests; the prerequisites; the holdout refusal;
the M10A2 cumulative sample caps; a v2 build is refused by the engines.
"""

import json
import os
import unittest
from unittest import mock

from scripts import research_backfill as cli
from src.research_store import backfill_v3
from src.research_store.alpaca import BARS_PATH
from src.research_store.reader_v3 import ResearchStoreReaderV3
from src.research_store.sec_edgar import quarter_index_path
from src.research_store.sec_listing import archive_path
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import FakeTransport, ok_json, ok_text
from tests.research_store.test_m10a_backfill_v2 import HEADER, V2Cli, bars_page

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures_m10a2")
CIK = "1000001"
K1, K2 = "0001000001-19-000020", "0001000001-20-000030"
INDEX_2019Q3 = HEADER + f"{CIK}|ALPHA CORP|10-K|2019-08-01|edgar/data/{CIK}/{K1}.txt\n"
INDEX_2020Q3 = HEADER + f"{CIK}|ALPHA CORP|10-K|2020-07-31|edgar/data/{CIK}/{K2}.txt\n"
SUBMISSIONS = {"name": "ALPHA CORP", "filings": {"recent": {
    "accessionNumber": [K2, K1], "filingDate": ["2020-07-31", "2019-08-01"], "reportDate": ["2020-06-30", "2019-06-30"],
    "acceptanceDateTime": ["2020-07-31T20:05:00.000Z", "2019-08-01T20:05:00.000Z"], "form": ["10-K", "10-K"],
    "fileNumber": ["001-00001", "001-00001"], "items": ["", ""],
    "primaryDocument": ["alpha-20200630.htm", "alpha-20190630.htm"]}, "files": []}}


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


class V3Cli(V2Cli):
    SAMPLE = ["--sample", f"AAA:{CIK}"]

    def sec(self):
        routes = {quarter_index_path(2019, 3): [ok_text(INDEX_2019Q3)],
                  quarter_index_path(2020, 3): [ok_text(INDEX_2020Q3)],
                  f"/submissions/CIK{int(CIK):010d}.json": [ok_json(SUBMISSIONS)],
                  archive_path(CIK, K1, "alpha-20190630_htm.xml"):
                      [ok_text(fixture("single_class_instance.xml").replace("SYNA", "AAA"))],
                  archive_path(CIK, K2, "alpha-20200630.htm"):
                      [ok_text(fixture("single_class_primary.htm").replace("SYNI", "AAA")
                               .replace("The Nasdaq Stock Market LLC", "New York Stock Exchange"))]}
        return FakeTransport(routes)

    def listing(self, transport=None, extra=()):
        return self.run_cli(["--source", "sec-listing-forms", "--store", self.store, *self.SAMPLE,
                             "--from", "2019-01-01", "--to", "2020-12-31", "--steps", "index,submissions", *extra],
                            transport or self.sec())

    def covers(self, transport=None, extra=()):
        return self.run_cli(["--source", "sec-cover-v2", "--store", self.store, *self.SAMPLE, *extra],
                            transport or self.sec())

    def through_master(self):
        for step in (self.listing, self.covers):
            code, _, err = step()
            self.assertEqual(code, 0, err)
        code, out, err = self.run_cli(["--source", "security-master-v3-build", "--store", self.store])
        self.assertEqual(code, 0, err)
        return next(r for r in self.records(out) if r.get("source") == "security-master-v3-build")

    def actions(self):
        with ResearchStoreWriter(self.store) as writer:      # what alpaca-actions-v2 stores (a dividend of AAA)
            writer.add_corporate_action_v2(action_type="cash_dividend", symbol="AAA", effective_date="2020-03-02",
                                           effective_field="ex_date", details={"rate": 0.1}, knowable_basis="test",
                                           knowable_at="2020-02-14T12:00:00Z", fetched_at="2026-12-15T12:00:00Z")
            writer.commit()

    def through_universe(self):
        self.through_master()
        self.actions()
        alpaca = FakeTransport({BARS_PATH: [ok_json(bars_page("AAA", "2019-05-03", "2020-12-31")),
                                            ok_json(bars_page("SPY", "2015-10-03", "2020-12-31", close=300.0))]})
        code, out, err = self.run_cli(["--source", "alpaca-bars-v3", "--store", self.store, *self.SAMPLE,
                                       "--to", "2020-12-31"], alpaca)
        self.assertEqual(code, 0, err)
        code, out2, err = self.run_cli(["--source", "bar-validation-v2", "--store", self.store, "--to", "2020-12-31"])
        self.assertEqual(code, 0, err)
        code, out3, err = self.run_cli(["--source", "universe-v3-build", "--store", self.store,
                                        "--from", "2020-12-14", "--to", "2020-12-18"])
        self.assertEqual(code, 0, err)
        return alpaca, self.records(out), self.records(out2), self.records(out3)


class TestV3Pipeline(V3Cli):
    def test_cover_to_universe_end_to_end(self):
        code, out, err = self.listing()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.records(out)[-1]["requests_used"], 8 + 1)      # 8 quarter indexes + submissions
        transport = self.sec()
        code, out, err = self.covers(transport)
        self.assertEqual(code, 0, err)
        result = next(r for r in self.records(out) if r.get("source") == "sec-cover-v2" and "step" not in r)
        self.assertEqual((result["targets"], result["xbrl-instance"], result["ixbrl-primary"], result["instance_404"]),
                         (2, 1, 1, 1))
        self.assertEqual(len(transport.calls), 3)
        run = self.records(out)[-1]                                         # the run totals count the targets once
        self.assertEqual((run["run"], run["targets"], run["requests_used"]), ("finished", 2, 3))
        again = self.sec()
        code, _, _ = self.covers(again)                                     # stored filings are never fetched again
        self.assertEqual((code, again.calls), (0, []))

        code, out, err = self.run_cli(["--source", "security-master-v3-build", "--store", self.store])
        self.assertEqual(code, 0, err)
        build = next(r for r in self.records(out) if r.get("source") == "security-master-v3-build")
        self.assertEqual((build["segments"], build["status_open"], build["family"]), (1, 1, "strict"))

        alpaca = FakeTransport({BARS_PATH: [ok_json(bars_page("AAA", "2019-05-03", "2020-12-31")),
                                            ok_json(bars_page("SPY", "2015-10-03", "2020-12-31", close=300.0))]})
        code, out, err = self.run_cli(["--source", "alpaca-bars-v3", "--store", self.store, *self.SAMPLE,
                                       "--to", "2020-12-31"], alpaca)
        self.assertEqual(code, 0, err)
        sent = [c["params"] for c in alpaca.calls]
        self.assertEqual([(p["symbols"], p["asof"], p["start"], p["end"]) for p in sent],
                         [("AAA", "2019-08-01", "2019-05-03", "2020-12-31"),          # asof: a cover showing it
                          ("SPY", "2020-12-31", "2015-10-03", "2020-12-31")])
        self.assertEqual({p["adjustment"] for p in sent}, {"raw"})

        code, _, err = self.run_cli(["--source", "bar-validation-v2", "--store", self.store, "--to", "2020-12-31"])
        self.assertEqual(code, 2)
        self.assertIn("alpaca-actions-v2", err)               # no corporate actions: refused, not failed
        self.actions()
        code, out, err = self.run_cli(["--source", "bar-validation-v2", "--store", self.store, "--to", "2020-12-31"])
        self.assertEqual(code, 0, err)
        validation = next(r for r in self.records(out) if r.get("source") == "bar-validation-v2")
        self.assertEqual((validation["securities"], validation["pass"]), (1, 1))

        code, out, err = self.run_cli(["--source", "universe-v3-build", "--store", self.store,
                                       "--from", "2020-12-14", "--to", "2020-12-18"])
        self.assertEqual(code, 0, err)
        uni = next(r for r in self.records(out) if r.get("source") == "universe-v3-build")
        self.assertEqual((uni["sessions"], uni["members"], uni["reason_member"]), (5, 5, 5))
        with ResearchStoreReaderV3(self.store) as reader:
            build_id = backfill_v3.latest_build_v3(reader, "strict")
            members = reader.as_of_v3("2020-12-19T00:00:00Z").universe_v3("2020-12-18", "universe-v3", "strict",
                                                                          build_id)
        self.assertEqual([(m["symbol"], m["exchange"], m["class_key"], m["family_label"]) for m in members],
                         [("AAA", "NYSE", "common", "primary")])
        self.assertTrue(build_id.startswith("sm3-strict-"))

    def test_subtype_documents_read_universe_v3(self):
        self.through_universe()
        code, _, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, *self.SAMPLE])
        self.assertEqual(code, 2)
        self.assertIn("--source sec", err)                      # the M09 8-K step is a prerequisite
        with ResearchStoreWriter(self.store) as writer:
            for accession, accepted in (("0001000001-20-000031", "2020-12-15T15:00:00Z"),    # member: fetched
                                        ("0001000001-20-000032", "2020-12-10T15:00:00Z")):   # before the universe
                writer.add_filing_8k(accession=accession, cik="0001000001", form="8-K", filed_date=accepted[:10],
                                     acceptance_datetime=accepted, fetched_at="2026-12-15T12:00:00Z")
                writer.add_filing_items(accession=accession, items=[("5.02", "x")], map_version="t",
                                        acceptance_datetime=accepted, fetched_at="2026-12-15T12:00:00Z")
            writer.commit()
        sec = FakeTransport({"/Archives/edgar/data/1000001/0001000001-20-000031.txt":
                             [ok_text("Item 5.02 Departure of Directors or Certain Officers. The Chief Executive "
                                      "Officer resigned.")]})
        code, _, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, *self.SAMPLE,
                                     "--from", "2020-12-01", "--to", "2020-12-18"], sec)
        self.assertEqual((code, sec.calls), (2, []))
        self.assertIn("universe-v3-build", err)
        code, out, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, *self.SAMPLE,
                                       "--from", "2020-12-14", "--to", "2020-12-18"], sec)
        self.assertEqual(code, 0, err)
        scope = self.records(out)[0]
        self.assertEqual((scope["step"], scope["scope"], scope["targets"]), ("scope", "subtype-scope-v3", 1))
        self.assertEqual([c["path"] for c in sec.calls], ["/Archives/edgar/data/1000001/0001000001-20-000031.txt"])

    def test_a_built_day_without_candidates_is_not_a_missing_day(self):
        """M10A2 Part B (live sample): a strict session before any segment is knowable is built (its checkpoint is
        `done`) with no candidate and so no count row; the subtype scope counts its events as `no-universe-member`
        instead of refusing the whole range. A session that was never built is still refused."""
        self.through_universe()
        code, out, err = self.run_cli(["--source", "universe-v3-build", "--store", self.store,
                                       "--from", "2019-07-01", "--to", "2019-07-05"])
        self.assertEqual(code, 0, err)
        uni = next(r for r in self.records(out) if r.get("source") == "universe-v3-build")
        self.assertEqual((uni["sessions"], uni["members"], uni["count_rows"]), (4, 0, 0))   # 4 July is closed
        with ResearchStoreWriter(self.store) as writer:
            for accession, accepted in (("0001000001-19-000041", "2019-07-02T15:00:00Z"),    # built, no candidate
                                        ("0001000001-19-000042", "2019-07-08T15:00:00Z")):   # never built
                writer.add_filing_8k(accession=accession, cik="0001000001", form="8-K", filed_date=accepted[:10],
                                     acceptance_datetime=accepted, fetched_at="2026-12-15T12:00:00Z")
                writer.add_filing_items(accession=accession, items=[("5.02", "x")], map_version="t",
                                        acceptance_datetime=accepted, fetched_at="2026-12-15T12:00:00Z")
            writer.commit()
        sec = FakeTransport({})
        code, out, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, *self.SAMPLE,
                                       "--from", "2019-07-01", "--to", "2019-07-05"], sec)
        self.assertEqual(code, 0, err)
        scope = self.records(out)[0]
        self.assertEqual((scope["targets"], scope["excluded_no-universe-member"]), (0, 1))
        self.assertEqual(sec.calls, [])
        # the strict range starts at 2019-07-01 at the earliest, like its universe (a 2016 start is not refused)
        code, out, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, *self.SAMPLE,
                                       "--from", "2016-01-01", "--to", "2019-07-05"], sec)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.records(out)[0]["excluded_no-universe-member"], 1)
        code, _, err = self.run_cli(["--source", "sec-subtype-docs", "--store", self.store, *self.SAMPLE,
                                     "--from", "2019-07-01", "--to", "2019-07-10"], sec)
        self.assertEqual((code, sec.calls), (2, []))
        self.assertIn("not built for 1 decision session(s) of the range (first 2019-07-08)", err)

    def test_prerequisites_and_the_holdout(self):
        code, _, err = self.run_cli(["--source", "security-master-v3-build", "--store", self.store])
        self.assertEqual(code, 2)
        self.assertIn("sec-cover-v2", err)
        code, _, err = self.run_cli(["--source", "alpaca-bars-v3", "--store", self.store, *self.SAMPLE])
        self.assertEqual(code, 2)
        self.assertIn("security-master-v3-build", err)
        self.through_master()
        self.actions()
        code, _, err = self.run_cli(["--source", "universe-v3-build", "--store", self.store])
        self.assertEqual(code, 2)
        self.assertIn("bar-validation-v2", err)
        code, _, err = self.run_cli(["--source", "bar-validation-v2", "--store", self.store, "--to", "2025-12-05"])
        self.assertEqual(code, 2)
        self.assertIn("unseal", err)
        code, _, err = self.run_cli(["--source", "universe-v3-build", "--store", self.store, "--from", "2025-12-01"])
        self.assertEqual(code, 2)
        code, _, err = self.run_cli(["--source", "alpaca-bars-v3", "--store", self.store, "--to", "2026-12-05"])
        self.assertEqual(code, 2)
        self.assertIn("2026-11-30", err)
        code, _, err = self.run_cli(["--source", "universe-v3-build", "--store", self.store,
                                     "--build-id", "sm2-strict-20261213T000000Z"])
        self.assertEqual(code, 2)
        self.assertIn("superseded", err)

    def test_m10a2_caps_are_cumulative_on_a_sample_store(self):
        code, _, err = self.listing()
        self.assertEqual(code, 0, err)
        with mock.patch.dict(cli.SAMPLE_BUDGETS_V3, {"sec": 9 + 2}):          # 9 used by the listing run
            code, out, _ = self.covers()
            self.assertEqual(code, cli.EXIT_BUDGET)
            self.assertEqual(self.records(out)[-1]["requests_used"], 2)
            code, _, err = self.covers(extra=["--resume"])
            self.assertEqual(code, cli.EXIT_USAGE)
            self.assertIn("used up", err)

    def test_the_engines_refuse_a_v2_build(self):
        from src.research_store.engine_runner import require_v3_build
        from src.research_store.prereg import RefusedRun
        with self.assertRaises(RefusedRun):
            require_v3_build("sm2-strict-20261213T000000Z")
        self.assertEqual(require_v3_build("sm3-strict-20261215T000000Z"), "sm3-strict-20261215T000000Z")


class TestReports(V3Cli):
    """WP8 `option-b-counts-v1` and WP9 `research-evidence-v3`: read-only, counts only, family-labelled."""

    def quality(self, report, family="strict"):
        from scripts import research_data_quality
        out_dir = self.tmp.join(f"reports-{report}")
        out, err = __import__("io").StringIO(), __import__("io").StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            code = research_data_quality.main(["--store", self.store, "--out", out_dir, "--report", report,
                                               "--mode", family])
        self.assertEqual(code, 0, err.getvalue())
        name = next(n for n in sorted(os.listdir(out_dir)) if n.endswith(".json"))
        with open(os.path.join(out_dir, name), encoding="utf-8") as handle:
            data = json.load(handle)
        with open(os.path.join(out_dir, name[:-5] + ".md"), encoding="utf-8") as handle:
            markdown = handle.read()
        return data, markdown, out.getvalue()

    def test_option_b_counts_and_evidence_tables(self):
        self.through_universe()
        with ResearchStoreWriter(self.store) as writer:
            for cik, accession, form, filed, document in (
                    ("0001000001", "0001000001-18-000001", "8-A12B", "2018-03-01", "a.htm"),
                    ("0001000001", "0001000001-21-000001", "25-NSE", "2021-05-03", None),
                    ("0002000002", "0002000002-21-000001", "25", "2021-06-01", None),
                    ("0002000002", "0002000002-26-000001", "25", "2026-01-05", None)):      # sealed: not counted
                writer.add_filing_index_row(cik=cik, accession=accession, form=form, filed_date=filed,
                                            knowable_at=f"{filed}T21:00:00Z", knowable_basis="sec-filed-date-eod-v1",
                                            fetched_at="2026-12-15T12:00:00Z", primary_document=document)
            writer.commit()
        counts_before = None
        with ResearchStoreReaderV3(self.store) as reader:
            counts_before = (reader.counts_v3(), reader.counts_v2())
        data, markdown, out = self.quality("option-b")
        self.assertEqual((data["family"], data["family_label"]), ("strict", "primary"))
        self.assertEqual(data["filings_by_year"], {"2018": {"8-A12B": 1}, "2021": {"25": 1, "25-NSE": 1}})
        self.assertEqual(data["on_issuers_with_a_common_segment"], {"25-NSE": 1, "8-A12B": 1})
        estimate = data["option_b_estimate"]
        self.assertEqual((estimate["all_filings"]["filings"], estimate["all_filings"]["requests"],
                          estimate["all_filings"]["battery_sessions_6_5h"]), (3, 5, 1))
        self.assertEqual(estimate["common_issuers_only"]["requests"], 3)
        self.assertEqual((data["segments"]["total"], data["segments"]["closed"]), (1, 0))
        self.assertIn("primary", out)
        self.assertNotIn("ALPHA", markdown + json.dumps(data))                   # counts only, no names

        data, markdown, _ = self.quality("v3")
        self.assertEqual(data["members_per_month"], {"2020-12": {"sessions": 5, "member_days": 5, "securities": 1}})
        self.assertEqual(data["first_non_empty_month"], "2020-12")
        self.assertEqual((data["segments"]["issuers"], data["segments"]["status"]), (1, {"open": 1}))
        self.assertEqual(data["bar_validation"]["outcomes"], {"pass": 1})
        self.assertEqual(data["universe_reasons"], {"member": 5})
        self.assertIn("strict family (primary)", markdown)
        self.assertNotIn("ALPHA", markdown + json.dumps(data))
        with ResearchStoreReaderV3(self.store) as reader:
            self.assertEqual((reader.counts_v3(), reader.counts_v2()), counts_before)   # read-only

        data, markdown, _ = self.quality("v3", family="static-reference")
        self.assertEqual((data["family_label"], data["build_id"]), ("secondary", None))
        self.assertIn("no security-master-v3 build", markdown)


if __name__ == "__main__":
    unittest.main()
