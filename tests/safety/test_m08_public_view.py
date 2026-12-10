"""
tests/safety/test_m08_public_view.py
------------------------------------
M08 Part B (owner decisions P6, P8, P9, P10, P11; addendum 2.3). The public
dashboard carries counts, aggregates and evaluation cohorts only. These tests
prove, on SYNTHETIC payloads with a planted row in every moved place, that:

  * every OWNER-ONLY section and field is ABSENT from the public payload and
    from the rendered page, and is listed in `meta.public_view.unpublished`;
  * the aggregates next to them are unchanged (no over-removal);
  * instrument-named memory patterns are removed, the others kept;
  * person names become roles (P9), in the actor columns and inside reasons;
  * the full payload (the owner view's input) is not mutated;
  * the visible not-advice notice is on every page;
  * the page reads every absent section and field safely (static: the
    normalisation shim, the "not published" notes, the trading-view intercept),
    in all three formats: pre-M08, terminal-data-v2, and public-view-v1;
  * a MUTATION that forgets one moved field is caught by the planted-row check.

No real data is read.
"""
import copy
import json
import os
import re
import sys
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import dashboard as dash  # noqa: E402
from src.dashboard import DashboardGenerator, public_projection, public_role  # noqa: E402
from src.safety import public_exposure as pe  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
PLANT = "zzplanted"
PLANTED = re.compile(PLANT + r"-[A-Za-z0-9_.\-]+")


def _fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return json.load(fh)


def _data_of(html):
    return json.loads(re.search(r"var D = (\{.*?\});\n", html, re.S).group(1))


def a_full_payload_with_planted_rows():
    """terminal-data-v2 with a planted row in every OWNER-ONLY place."""
    full = _fixture("m08_dashboard_payload_terminal_data_v2.json")
    for key in dash.OWNER_ONLY_SECTIONS:
        full[key] = {"available": True, "rows": [[f"{PLANT}-{key}", 1.0]]}
    for (section, field) in dash.OWNER_ONLY_FIELDS:
        block = full.setdefault(section, {})
        block["available"] = True
        block[field] = [[f"{PLANT}-{section}.{field}", "x", 1]]
    full["signals"].update({"total": 7, "by_status": [["active", 3]]})
    full["memory"]["top_patterns"] = [
        [json.dumps({"instrument_id": f"{PLANT}-pattern"}), "fam", 40, 0.5, 0.01, "good", 0, "n", 0, 1],
        [json.dumps({"sector": "tech"}), "fam", 40, 0.5, 0.01, "good", 0, "n", 0, 1],
    ]
    return full


def leaked(value):
    return sorted(set(PLANTED.findall(json.dumps(value, default=str))))


class TestOwnerOnlyContentIsAbsent(unittest.TestCase):

    def setUp(self):
        self.full = a_full_payload_with_planted_rows()
        self.before = copy.deepcopy(self.full)
        self.public, self.removed = public_projection(self.full)

    def test_the_planted_rows_exist_in_the_full_payload(self):
        # the check below is not vacuous: every moved place carries a planted row
        expected = {f"{PLANT}-{k}" for k in dash.OWNER_ONLY_SECTIONS}
        expected |= {f"{PLANT}-{s}.{f}" for (s, f) in dash.OWNER_ONLY_FIELDS}
        expected.add(f"{PLANT}-pattern")
        self.assertEqual(set(leaked(self.full)), expected)

    def test_every_moved_section_is_absent(self):
        for key in dash.OWNER_ONLY_SECTIONS:
            self.assertNotIn(key, self.public, key)
            self.assertIn(key, self.removed)

    def test_every_moved_field_is_absent_and_its_section_stays(self):
        for (section, field) in dash.OWNER_ONLY_FIELDS:
            self.assertIn(section, self.public, section)
            self.assertNotIn(field, self.public[section], f"{section}.{field}")
            self.assertIn(f"{section}.{field}", self.removed)

    def test_no_planted_row_reaches_the_payload_or_the_page(self):
        self.assertEqual(leaked(self.public), [])
        html = DashboardGenerator().render_page(self.public)
        self.assertNotIn(PLANT, html)
        never = {k: n for k, n in pe.scan_text(html).items() if k[2] == "NEVER"}
        self.assertEqual(never, {})

    def test_the_unpublished_list_is_on_the_page(self):
        meta = self.public["meta"]["public_view"]
        self.assertEqual(meta["version"], dash.PUBLIC_VIEW_VERSION)
        self.assertEqual(meta["unpublished"], self.removed)
        self.assertEqual(meta["notice"], dash.PUBLIC_NOTICE)

    def test_aggregates_are_kept(self):
        self.assertEqual(self.public["signals"]["total"], 7)
        self.assertEqual(self.public["signals"]["by_status"], [["active", 3]])
        for section in ("outcomes", "attribution", "memory", "legacy"):
            kept = {k: v for k, v in self.before[section].items()
                    if (section, k) not in dash.OWNER_ONLY_FIELDS and k != "top_patterns"}
            self.assertEqual({k: v for k, v in self.public[section].items() if k != "top_patterns"}, kept, section)

    def test_instrument_named_patterns_go_others_stay(self):
        patterns = self.public["memory"]["top_patterns"]
        self.assertEqual(len(patterns), 1)
        self.assertIn("sector", patterns[0][0])
        self.assertIn("memory.top_patterns[instrument-named]", self.removed)

    def test_the_full_payload_is_not_mutated(self):
        self.assertEqual(self.full, self.before)

    def test_the_generator_publishes_the_projection(self):
        gen = DashboardGenerator()
        with mock.patch.object(DashboardGenerator, "build_full_payload", return_value=self.full):
            public = gen.build_payload()
        self.assertEqual(leaked(public), [])
        self.assertEqual(public["meta"]["public_view"]["unpublished"], self.removed)


class TestDailySummaryRatingChanges(unittest.TestCase):
    """
    B9 review F1 (P8): `meta.daily_summary` (src/daily_summary.py, written by
    run_daily.py) names the companies whose rating changed. The public page keeps
    the counts and the sector sentence and drops those names.
    """

    SUMMARY = ("Today: 2 BUY and 1 SELL recommendation(s) across 9 tracked entities. "
               f"Upgraded since last check: {PLANT}-up-a, {PLANT}-up-b (+2 more). "
               f"Downgraded since last check: {PLANT}-down-c. "
               "Most-covered sector: Technology (12 articles, positive sentiment).")

    def test_the_names_go_and_the_aggregates_stay(self):
        text, changed = dash.public_daily_summary(self.SUMMARY)
        self.assertTrue(changed)
        self.assertEqual(text, "Today: 2 BUY and 1 SELL recommendation(s) across 9 tracked entities. "
                               "Most-covered sector: Technology (12 articles, positive sentiment).")

    def test_only_a_downgrade_or_only_an_upgrade(self):
        for summary in (f"Today: 0 BUY and 1 SELL recommendation(s) across 3 tracked entities. "
                        f"Downgraded since last check: {PLANT}-x.",
                        f"Upgraded since last check: {PLANT}-y."):
            text, changed = dash.public_daily_summary(summary)
            self.assertTrue(changed)
            self.assertNotIn(PLANT, text or "")

    def test_a_summary_without_changes_is_unchanged(self):
        summary = ("Today: 0 BUY and 0 SELL recommendation(s) across 3 tracked entities. "
                   "No actionable changes today — all tracked entities remain at HOLD.")
        self.assertEqual(dash.public_daily_summary(summary), (summary, False))
        self.assertEqual(dash.public_daily_summary(None), (None, False))

    def test_fail_closed(self):
        # a trace of a rating change that the sentence pattern does not take, or a value that is not text
        self.assertEqual(dash.public_daily_summary(f"{PLANT}-z was upgraded since last check"), (None, True))
        self.assertEqual(dash.public_daily_summary({"text": f"{PLANT}-z"}), (None, True))

    def test_the_projection_and_the_page(self):
        full = a_full_payload_with_planted_rows()
        full.setdefault("meta", {})["daily_summary"] = self.SUMMARY
        public, removed = public_projection(full)
        self.assertIn("meta.daily_summary[rating changes]", removed)
        self.assertIn("Most-covered sector", public["meta"]["daily_summary"])
        self.assertEqual(leaked(public), [])
        self.assertEqual(leaked(DashboardGenerator().render_page(public)), [])
        self.assertEqual(full["meta"]["daily_summary"], self.SUMMARY)       # the full payload is not mutated

    def test_the_generator_publishes_it_without_the_names(self):
        html = DashboardGenerator().generate_report(daily_summary_text=self.SUMMARY)
        self.assertNotIn(PLANT, html)
        self.assertIn("2 BUY and 1 SELL", _data_of(html)["meta"]["daily_summary"])


class TestPublicPageCorrections(unittest.TestCase):
    """B9 review F7 and F9 (static)."""

    def test_the_review_count_is_not_shown_as_zero_when_unpublished(self):
        page = DashboardGenerator().render_page(_fixture("m08_dashboard_payload_public_view_v1.json"))
        cell = page[page.index("in asteptarea unui om") - 600:page.index("in asteptarea unui om") + 40]
        self.assertIn('unpublished("attribution.review")', cell)
        self.assertIn("in asteptarea unui om (nepublicat)", page)

    def test_empty_rows_span_the_nine_columns(self):
        page = DashboardGenerator().render_page(_fixture("m08_dashboard_payload_public_view_v1.json"))
        self.assertIn('emptyRow(9, "attribution.recent"', page)
        self.assertIn('emptyRow(9, "memory.recent"', page)


class TestTheMutationIsCaught(unittest.TestCase):
    """One mutation check (addendum 2.3): forgetting a moved field must fail the planted check."""

    def test_forgetting_the_signal_table_leaks_it(self):
        full = a_full_payload_with_planted_rows()          # planted with the real lists
        reduced = {k: v for k, v in dash.OWNER_ONLY_FIELDS.items() if k != ("signals", "recent")}
        with mock.patch.object(dash, "OWNER_ONLY_FIELDS", reduced):
            public, _ = public_projection(full)
        self.assertEqual(leaked(public), [f"{PLANT}-signals.recent"])

    def test_forgetting_a_section_leaks_it(self):
        full = a_full_payload_with_planted_rows()
        reduced = {k: v for k, v in dash.OWNER_ONLY_SECTIONS.items() if k != "tradingloop"}
        with mock.patch.object(dash, "OWNER_ONLY_SECTIONS", reduced):
            public, _ = public_projection(full)
        self.assertEqual(leaked(public), [f"{PLANT}-tradingloop"])


class TestNamesBecomeRoles(unittest.TestCase):
    """P9: names become roles (owner, architect, agent). Synthetic names only."""

    def test_public_role(self):
        self.assertEqual(public_role("github-actions[bot]", "owner"), "agent")
        self.assertEqual(public_role("autoresearch", "owner"), "agent")
        self.assertEqual(public_role("pipeline", "owner"), "agent")
        self.assertEqual(public_role("Jane Example", "owner"), "owner")
        self.assertEqual(public_role("Architect", "owner"), "architect")
        self.assertEqual(public_role("", "owner"), "")
        self.assertIsNone(public_role(None, "owner"))

    def test_actor_columns_and_reasons(self):
        full = _fixture("m08_dashboard_payload_terminal_data_v2.json")
        full["models"]["promotions"] = [
            ["m1", "challenger", "champion", "2026-12-01", "Jane Example", "approved by Jane Example after review"],
            ["m2", "challenger", "retired", "2026-12-02", "claude", "automatic retirement"],
        ]
        full["challengers"] = {"available": True, "reviews": [["c1", "x", "y", "Jane Example", "Jane Example: keep"]]}
        full["researchlab"] = {"available": True, "cycles": [["cy1", "t", "Jane Example"]],
                               "by_actor": [["Jane Example", 2], ["claude", 3], ["owner", 1]]}
        public, _ = public_projection(full)
        text = json.dumps(public)
        self.assertNotIn("Jane", text)
        self.assertEqual(public["models"]["promotions"][0][4], "owner")
        self.assertEqual(public["models"]["promotions"][0][5], "approved by owner after review")
        self.assertEqual(public["models"]["promotions"][1][4], "agent")
        self.assertEqual(public["challengers"]["reviews"][0][3:], ["owner", "owner: keep"])
        self.assertEqual(public["researchlab"]["cycles"][0][2], "owner")
        self.assertEqual(sorted(public["researchlab"]["by_actor"]), [["agent", 3], ["owner", 3]])

    def test_architect_is_never_assigned_automatically(self):
        for value in ("Jane Example", "claude", "github-actions[bot]", "someone"):
            self.assertNotEqual(public_role(value, "owner"), "architect")


class TestTheThreeFormatsRender(unittest.TestCase):
    """Backward compatibility (addendum 2.3): pre-M08, terminal-data-v2, public-view-v1 (sections absent)."""

    @classmethod
    def setUpClass(cls):
        cls.formats = {
            "pre_m08": _fixture("m08_dashboard_payload_pre_m08.json"),
            "terminal_data_v2": _fixture("m08_dashboard_payload_terminal_data_v2.json"),
            "public_view_v1": _fixture("m08_dashboard_payload_public_view_v1.json"),
        }
        cls.template = dash.PAGE_TEMPLATES["terminal"]
        cls.shim = re.search(r"function normaliseAbsentSections\(\) \{(.*?)\n  \}\)\(\);", cls.template, re.S).group(1)

    def test_the_absent_fixture_is_the_projection(self):
        absent = self.formats["public_view_v1"]
        for key in dash.OWNER_ONLY_SECTIONS:
            self.assertNotIn(key, absent)
        self.assertEqual(sorted(absent["meta"]["public_view"]["unpublished"]), sorted(dash.OWNER_ONLY_SECTIONS))

    def render(self, name, payload):
        # M09 A9.6 (F12): render_page accepts only the projected format and refuses the two
        # historic ones; for those the template fill itself is still exercised.
        if name == "public_view_v1":
            self.assertEqual(dash.public_view_problems(payload), [])
            return DashboardGenerator().render_page(payload)
        with self.assertRaises(dash.UnprojectedPayload):
            DashboardGenerator().render_page(payload)
        return DashboardGenerator._render_unchecked(payload)

    def test_each_format_renders_with_the_notice(self):
        for name, payload in self.formats.items():
            html = self.render(name, payload)
            self.assertEqual(_data_of(html), json.loads(dash.strict_json(payload)), name)
            self.assertIn('id="ml-public-notice"', html, name)
            self.assertIn("Nu este o recomandare de investitii.", html, name)

    def test_the_sidebar_reads_only_present_or_normalised_keys(self):
        from tests._public_view_helpers import absent_but_normalised
        navigation = re.search(r"var NAV = \[(.*?)\n  \];", self.template, re.S).group(1)
        referenced = set(re.findall(r"D\.([A-Za-z_][A-Za-z0-9_]*)", navigation))
        for name, payload in self.formats.items():
            html = self.render(name, payload)
            missing = sorted(k for k in referenced if k not in payload and not absent_but_normalised(html, payload, k))
            self.assertEqual(missing, [], name)

    def test_the_shim_covers_every_moved_field(self):
        for (section, field) in dash.OWNER_ONLY_FIELDS:
            self.assertIn('["%s", "%s"]' % (section, field), self.shim, f"{section}.{field}")
        self.assertIn('["memory", "top_patterns"]', self.shim)

    def test_every_moved_section_is_read_safely(self):
        """Each OWNER-ONLY section is normalised by the shim, or every read of it is guarded."""
        body = self.template.replace(self.shim, "")
        for key in dash.OWNER_ONLY_SECTIONS:
            if '"%s"' % key in self.shim or "D.%s = {" % key in self.shim:
                continue
            # a read is safe when it sits under a guard on the same section within the
            # enclosing expression: `D.key && ...`, `D.key ? ... : ...` or `unpublished("key")`
            guard = re.compile(r'D\.%s\s*(?:&&|\?|\|\|)|unpublished\("%s"\)' % (key, key))
            for match in re.finditer(r"\bD\.%s\b" % key, body):
                window = body[max(0, match.start() - 400):match.end() + 4]
                self.assertTrue(guard.search(window), "%s read without a guard" % key)

    def test_trading_views_are_intercepted(self):
        keys = re.search(r"var TRADING_VIEW_KEYS = \{(.*?)\};", self.template, re.S).group(1)
        for key, decision in dash.OWNER_ONLY_SECTIONS.items():
            if decision == "P10":
                self.assertIn('"%s"' % key, keys, key)
        self.assertIn("if (tradingUnpublished(v)) main.innerHTML = viewUnpublished(v);", self.template)

    def test_moved_tables_show_a_not_published_note(self):
        for path in ("signals.recent", "legacy.recent", "outcomes.recent", "attribution.recent",
                     "memory.recent", "memory.top_patterns[instrument-named]"):
            self.assertIn('emptyRow(', self.template)
            self.assertRegex(self.template, r'emptyRow\(\d+, "%s"' % re.escape(path))
        for path in ("outcomes.by_instrument", "attribution.review", "memory.instrument_memory",
                     "market_data", "current_recs"):
            self.assertIn('unpublished("%s")' % path, self.template, path)


if __name__ == "__main__":
    unittest.main()
