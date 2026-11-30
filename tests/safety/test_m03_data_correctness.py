"""
tests/safety/test_m03_data_correctness.py
---------------------------------------------
Mission M03, Phase 2 (WP-3): data, identity and price-input correctness.

Known-answer tests. Every test is hermetic: in-memory SQLite or a temporary
directory, fake fetchers, no network, no broker, no protected path. Each
names the backlog item it proves. A v2 rule is always checked BESIDE its v1
rule: v1 must keep its old answer (the default is unchanged) and v2 must give
the corrected one.
"""

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock
from urllib.error import HTTPError

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from src.marketdata.calendar import NEW_YORK  # noqa: E402

UTC = timezone.utc
INSTRUMENT = "us_and_intl-aaa"


def ny_midnight(day: date) -> datetime:
    """How a Polygon US day bar is stamped."""
    return datetime(day.year, day.month, day.day, tzinfo=NEW_YORK).astimezone(UTC)


TUE, WED, THU = date(2026, 11, 17), date(2026, 11, 18), date(2026, 11, 19)


# ======================================================================
# News (QB-019 ... QB-027, QB-047)
# ======================================================================

class TestDenialMarkersV2(unittest.TestCase):
    """QB-047: word boundaries, a negation window, an object; v1 unchanged."""

    @staticmethod
    def verdicts(title, description=None):
        from tests.fusion.test_fusion_engine import make_report
        from src.fusion.corroboration import detect_denial_versioned
        report = make_report("d1", title=title, description=description or title)
        return (detect_denial_versioned(report, "denial-markers-v1"),
                detect_denial_versioned(report, "denial-markers-v2"))

    def test_a_negated_denial_is_not_a_denial_under_v2(self):
        from src.domain.fusion_models import ContradictionType
        v1, v2 = self.verdicts("NVIDIA never denied the report of a TSMC deal")
        self.assertEqual(v1, ContradictionType.DIRECT_DENIAL)
        self.assertIsNone(v2)

    def test_a_cancelled_flight_is_not_a_cancelled_deal_under_v2(self):
        from src.domain.fusion_models import ContradictionType
        v1, v2 = self.verdicts("Flight cancelled as NVIDIA expands TSMC partnership")
        self.assertEqual(v1, ContradictionType.CANCELLATION)
        self.assertIsNone(v2)

    def test_real_denials_cancellations_and_corrections_are_still_found(self):
        from src.domain.fusion_models import ContradictionType
        self.assertEqual(self.verdicts("NVIDIA denies the merger report")[1], ContradictionType.DIRECT_DENIAL)
        self.assertEqual(self.verdicts("NVIDIA called off the TSMC merger")[1], ContradictionType.CANCELLATION)
        self.assertEqual(self.verdicts("Correction: NVIDIA raises guidance")[1], ContradictionType.RETRACTION)

    def test_an_unknown_version_is_refused(self):
        from tests.fusion.test_fusion_engine import make_report
        from src.fusion.corroboration import detect_denial_versioned
        with self.assertRaises(ValueError):
            detect_denial_versioned(make_report("d2"), "denial-markers-v9")


class TestFusionDeterminism(unittest.TestCase):
    """QB-050: identical input, two processes, different hash seeds and uuid streams -> identical groups."""

    SCRIPT = r'''
import json, sys
from datetime import timedelta
sys.path.insert(0, sys.argv[1])
from tests.fusion.test_fusion_engine import JAN, make_report
from src.events.taxonomy import EventType
from src.fusion.engine import FusionEngine
reports = []
for i in range(6):
    reports.append(make_report(f"r{i}", EventType.ACQUISITION, ("x", "y"), title="X to acquire Y",
                               moment=JAN + timedelta(hours=i), source_name=f"S{i % 3}"))
for i in range(4):
    reports.append(make_report(f"p{i}", EventType.PARTNERSHIP, ("x", "z"), title="X partners with Z",
                               moment=JAN + timedelta(days=3, hours=i), source_name=f"S{i % 2}"))
engine = FusionEngine()
engine.process_batch(reports)
print(json.dumps(sorted(sorted(e.report_ids) for e in engine.canonical_events.values())))
'''

    def test_two_processes_with_different_hash_seeds_group_identically(self):
        import subprocess
        outputs = []
        for seed in ("1", "2"):
            env = dict(os.environ, PYTHONHASHSEED=seed)
            done = subprocess.run([sys.executable, "-c", self.SCRIPT, os.path.abspath(ROOT)], env=env,
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr[-800:])
            outputs.append(done.stdout.strip().splitlines()[-1])
        self.assertEqual(outputs[0], outputs[1])
        self.assertGreater(len(outputs[0]), 2)


class TestTaxonomyV2(unittest.TestCase):
    """QB-034: whole-phrase matching; v1 keeps its substring answers."""

    def types(self, text):
        from src.events.extractor import EventExtractor
        return ({t for t, _, _ in EventExtractor.classify(text)},
                {t for t, _, _ in EventExtractor.classify_v2(text)})

    def test_issues_is_not_litigation(self):
        from src.events.taxonomy import EventType
        v1, v2 = self.types("Acme issues new bonds to fund expansion")
        self.assertIn(EventType.LITIGATION, v1)
        self.assertNotIn(EventType.LITIGATION, v2)

    def test_specialists_on_is_not_a_listing_change(self):
        from src.events.taxonomy import EventType
        v1, v2 = self.types("Floor specialists on the exchange discuss volumes")
        self.assertIn(EventType.LISTING_CHANGE, v1)
        self.assertNotIn(EventType.LISTING_CHANGE, v2)

    def test_a_real_lawsuit_is_still_litigation(self):
        from src.events.taxonomy import EventType
        self.assertIn(EventType.LITIGATION, self.types("Regulator sues Acme over accounting")[1])

    def test_upbeat_is_not_a_beat_and_executive_is_not_a_cut(self):
        from src.events.extractor import EventExtractor
        from src.events.taxonomy import EventType
        earnings = "Acme posts upbeat quarterly earnings"
        self.assertEqual(EventExtractor.extract_attributes(EventType.EARNINGS, earnings).get("outcome"), "beat")
        self.assertNotIn("outcome", EventExtractor.extract_attributes_v2(EventType.EARNINGS, earnings))
        guidance = "Acme executive comments on guidance"
        self.assertEqual(EventExtractor.extract_attributes(EventType.GUIDANCE, guidance).get("direction"), "cut")
        self.assertNotIn("direction", EventExtractor.extract_attributes_v2(EventType.GUIDANCE, guidance))
        self.assertEqual(EventExtractor.extract_attributes_v2(EventType.EARNINGS, "Acme beats estimates")
                         .get("outcome"), "beat")


class TestUrlLessRefusal(unittest.TestCase):
    """QB-022: two URL-less articles are both refused, each with a named reason."""

    def test_two_url_less_articles_are_both_refused_and_recorded(self):
        from news_database import NewsDatabase, REFUSAL_MISSING_URL
        db = NewsDatabase(":memory:")
        self.addCleanup(db.close)
        articles = [{"article_id": f"a{i}", "url": "", "title": f"Distinct headline number {i}",
                     "source": "Feed", "collected_at": "2026-11-20T10:00:00+00:00"} for i in (1, 2)]
        self.assertEqual(db.save_articles(articles), 0)
        self.assertEqual(db._conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0], 0)
        reasons = [r[0] for r in db._conn.execute("SELECT reason FROM article_ingest_refusals")]
        self.assertEqual(reasons, [REFUSAL_MISSING_URL, REFUSAL_MISSING_URL])

    def test_provider_and_publisher_are_recorded_per_row(self):
        """QB-023/QB-027: additive provenance columns."""
        from news_database import NewsDatabase
        db = NewsDatabase(":memory:")
        self.addCleanup(db.close)
        db.save_articles([{"article_id": "p1", "url": "https://example.com/p1", "title": "A headline here",
                           "source": "MarketWatch", "provider": "finnhub", "publisher": "MarketWatch",
                           "channel": "finnhub:company-news:AAA", "collected_at": "2026-11-20T10:00:00+00:00"}])
        row = db._conn.execute("SELECT provider, publisher, channel FROM articles").fetchone()
        self.assertEqual(tuple(row), ("finnhub", "MarketWatch", "finnhub:company-news:AAA"))


class TestCollectorProvenanceAndRetry(unittest.TestCase):
    """QB-026 (bounded retry, recorded outcomes) and QB-027 (Google News publisher)."""

    def test_google_news_publisher_is_the_source_element(self):
        from rss_collector import RSSCollector
        entry = SimpleNamespace(source={"title": "Reuters"})
        provenance = RSSCollector._provenance(entry, "Google News: Apple",
                                              "https://news.google.com/rss/search?q=Apple")
        self.assertEqual(provenance, ("google_news", "Reuters", "google_news_search:Apple"))

    def test_a_flaky_feed_is_retried_with_bounded_backoff_and_recorded(self):
        from rss_collector import RSSCollector
        sleeps = []
        collector = RSSCollector(feeds=[], sleep=sleeps.append)
        entry = SimpleNamespace(title="Acme wins a large contract today", summary="", link="https://example.com/a")
        answers = [OSError("dns"), OSError("reset"), SimpleNamespace(bozo=0, entries=[entry])]

        def fake_fetch(url):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with mock.patch.object(collector, "fetch_feed", side_effect=fake_fetch):
            articles = collector.collect_from_source({"name": "Feed", "url": "https://example.com/rss",
                                                      "category": "stocks"})
        self.assertEqual(len(articles), 1)
        self.assertEqual(sleeps, [2.0, 4.0])
        record = collector.outcomes.records[-1]
        self.assertEqual((record.outcome, record.articles, record.attempts), ("ok", 1, 3))

    def test_a_source_down_after_all_attempts_is_an_error_not_no_news(self):
        from rss_collector import RSSCollector
        collector = RSSCollector(feeds=[], sleep=lambda s: None)
        with mock.patch.object(collector, "fetch_feed", side_effect=OSError("down")):
            self.assertEqual(collector.collect_from_source({"name": "Feed", "url": "https://example.com/rss",
                                                            "category": "stocks"}), [])
        self.assertEqual([r.outcome for r in collector.outcomes.failed()], ["error"])

    def test_outcomes_are_appended_once_per_run(self):
        from src.news.fetch_outcomes import FetchOutcomes, persist_outcomes, with_retry
        result, attempts, error = with_retry(lambda: 1 / 0, attempts=2, sleep=lambda s: None)
        self.assertIsNone(result)
        self.assertEqual(attempts, 2)
        self.assertIsInstance(error, ZeroDivisionError)
        outcomes = FetchOutcomes()
        outcomes.record("Feed", "rss", 0, attempts, error=error)
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        persist_outcomes(conn, outcomes, run_id="run-1")
        persist_outcomes(conn, outcomes, run_id="run-1")
        self.assertEqual(conn.execute("SELECT COUNT(*), MAX(outcome) FROM news_fetch_outcomes").fetchone(),
                         (1, "error"))

    def test_finnhub_records_its_provider_and_its_failures(self):
        from finnhub_news_collector import FinnhubNewsCollector
        collector = FinnhubNewsCollector(api_key="fixture", sleep=lambda s: None)
        items = [{"id": 1, "headline": "Acme beats estimates", "url": "https://example.com/f1",
                  "source": "Yahoo", "datetime": 1763600000}]
        with mock.patch.object(collector, "fetch_raw", return_value=items):
            article = collector.collect_for_ticker("AAA")[0]
        self.assertEqual((article["provider"], article["publisher"]), ("finnhub", "Yahoo"))
        with mock.patch.object(collector, "fetch_raw", side_effect=OSError("503")):
            self.assertEqual(collector.collect_for_ticker("AAA"), [])
        self.assertEqual(collector.outcomes.records[-1].outcome, "error")


class TestDuplicateOfAndClusters(unittest.TestCase):
    """QB-019 (duplicate_of never rewritten) and QB-020 (append-only clusters)."""

    def test_a_stored_duplicate_of_survives_the_winner_being_archived(self):
        from scripts.migrate_news_to_canonical import _preserve_existing_duplicates
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE news_articles (article_id TEXT PRIMARY KEY, duplicate_of TEXT, "
                     "duplicate_match_level TEXT)")
        conn.execute("INSERT INTO news_articles VALUES ('b', 'a', 'title_source_time')")
        # The winner 'a' was archived: a fresh computation makes 'b' an original.
        batch = [SimpleNamespace(article_id="b", duplicate_of=None, duplicate_match_level=None),
                 SimpleNamespace(article_id="new", duplicate_of=None, duplicate_match_level=None)]
        self.assertEqual(_preserve_existing_duplicates(conn, batch), 1)
        self.assertEqual(batch[0].duplicate_of, "a")
        self.assertEqual(batch[0].duplicate_match_level.value, "title_source_time")
        self.assertIsNone(batch[1].duplicate_of)

    def test_cluster_v1_leaves_a_cross_source_member_an_original(self):
        from news_database import NewsDatabase
        from scripts.migrate_news_to_canonical import to_normalized
        db = NewsDatabase(":memory:")
        self.addCleanup(db.close)
        db.save_articles([
            {"article_id": a, "url": f"https://example.com/{a}", "title": "Acme to acquire Beta",
             "source": s, "duplicate_group_id": "g1", "duplicate_group_size": 2,
             "collected_at": "2026-11-20T10:00:00+00:00"} for a, s in (("a1", "Reuters"), ("a2", "CNBC"))])
        row = db._conn.execute("SELECT * FROM articles WHERE article_id='a2'").fetchone()
        self.assertEqual(to_normalized(row, {}, {"g1": "a1"}).duplicate_of, "a1")
        self.assertIsNone(to_normalized(row, {}, {"g1": "a1"}, duplicate_rule="cluster-v1").duplicate_of)

    def test_cluster_membership_is_deterministic_and_append_only(self):
        from scripts.migrate_news_to_canonical import _record_clusters, cluster_id_for
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        rows = [("g1", "a1", "Reuters"), ("g1", "a2", "CNBC")]
        self.assertEqual(_record_clusters(conn, rows), 2)
        self.assertEqual(_record_clusters(conn, rows), 0)
        ids = {r[0] for r in conn.execute("SELECT cluster_id FROM article_clusters")}
        self.assertEqual(ids, {cluster_id_for("g1")})
        self.assertEqual(cluster_id_for("g1"), cluster_id_for("g1"))


class TestClusterV1Grouping(unittest.TestCase):
    """QB-021: distinct-source size, deterministic ids, cross-run linking."""

    @staticmethod
    def art(url, title, source, published="2026-11-20T09:00:00+00:00"):
        return {"url": url, "title": title, "source": source, "published_at": published}

    def test_a_same_source_chain_counts_two_sources_not_three(self):
        from duplicate_detector import DuplicateDetector
        chain = [self.art("https://x/1", "Acme Beta merger talks advance", "src1"),
                 self.art("https://x/2", "Acme Beta merger talks advance quickly", "src2"),
                 self.art("https://x/3", "Acme Beta merger talks advance quickly today", "src1")]
        legacy = DuplicateDetector().group_near_duplicates(chain)
        self.assertEqual({a["duplicate_group_size"] for a in legacy}, {3})
        v1 = DuplicateDetector(grouping="cluster-v1").group_near_duplicates(chain)
        self.assertEqual({a["duplicate_group_size"] for a in v1}, {2})
        self.assertEqual(len({a["duplicate_group_id"] for a in v1}), 1)

    def test_group_ids_are_deterministic(self):
        from duplicate_detector import DuplicateDetector
        batch = [self.art("https://x/1", "Acme Beta merger talks advance", "src1"),
                 self.art("https://y/1", "Acme Beta merger talks advance", "src2")]
        first = DuplicateDetector(grouping="cluster-v1").group_near_duplicates(batch)
        second = DuplicateDetector(grouping="cluster-v1").group_near_duplicates(list(reversed(batch)))
        self.assertEqual({a["duplicate_group_id"] for a in first}, {a["duplicate_group_id"] for a in second})
        self.assertTrue(first[0]["duplicate_group_id"].startswith("dg1-"))

    def test_a_later_corroboration_joins_the_stored_group(self):
        from duplicate_detector import DuplicateDetector
        from news_database import NewsDatabase
        db = NewsDatabase(":memory:")
        self.addCleanup(db.close)
        now = datetime.now(UTC).isoformat()
        x = dict(self.art("https://x/1", "Acme Beta merger talks advance", "X"), article_id="x", collected_at=now)
        run1 = DuplicateDetector(grouping="cluster-v1").deduplicate([x])
        db.save_articles(run1)
        db.record_cluster_members(run1)
        stored = db.load_recent_for_clustering(hours=48)
        y = dict(self.art("https://y/1", "Acme Beta merger talks advance", "Y"), article_id="y", collected_at=now)
        detector = DuplicateDetector(grouping="cluster-v1")
        run2 = detector.deduplicate([dict(x), y], stored=stored)
        self.assertEqual({a["duplicate_group_id"] for a in run2}, {run1[0]["duplicate_group_id"]})
        self.assertEqual({a["duplicate_group_size"] for a in run2}, {2})
        db.save_articles(run2)
        db.record_cluster_members(run2, detector.stored_links)
        members = db._conn.execute("SELECT group_id, COUNT(DISTINCT source) FROM article_cluster_members "
                                   "GROUP BY group_id").fetchall()
        self.assertEqual([tuple(m) for m in members], [(run1[0]["duplicate_group_id"], 2)])
        # The stored X row itself is never rewritten.
        self.assertEqual(db._conn.execute("SELECT duplicate_group_size FROM articles WHERE url='https://x/1'")
                         .fetchone()[0], 1)

    def test_cluster_v1_identifies_a_source_by_its_publisher(self):
        """QB-027: two Google News searches returning Reuters are ONE source under cluster-v1."""
        from duplicate_detector import DuplicateDetector
        batch = [dict(self.art("https://g/1", "Acme Beta merger talks advance", "Google News: Acme"),
                      publisher="Reuters"),
                 dict(self.art("https://g/2", "Acme Beta merger talks advance", "Google News: Beta"),
                      publisher="Reuters"),
                 dict(self.art("https://c/1", "Acme Beta merger talks advance", "CNBC"), publisher="CNBC")]
        legacy = DuplicateDetector().group_near_duplicates(batch)
        self.assertEqual({a["duplicate_group_size"] for a in legacy}, {3})
        v1 = DuplicateDetector(grouping="cluster-v1").group_near_duplicates(batch)
        self.assertEqual({a["duplicate_group_size"] for a in v1}, {2})

    def test_legacy_is_unchanged_and_ignores_stored_rows(self):
        from duplicate_detector import DuplicateDetector
        batch = [self.art("https://y/1", "Acme Beta merger talks advance", "Y")]
        stored = [dict(self.art("https://x/1", "Acme Beta merger talks advance", "X"), duplicate_group_id="old")]
        out = DuplicateDetector().group_near_duplicates(batch, stored=stored)
        self.assertEqual(out[0]["duplicate_group_size"], 1)
        self.assertNotIn("duplicate_grouping", out[0])
        with self.assertRaises(ValueError):
            DuplicateDetector(grouping="cluster-v9")


class TestUrlNormalizationV2(unittest.TestCase):
    """QB-023: one story via two URL spellings has one url under v2; v1 unchanged."""

    def test_two_spellings_of_one_story_collapse_under_v2(self):
        from news_cleaner import NewsCleaner
        a = "http://WWW.MarketWatch.com/story/acme-deal/?utm_source=rss&b=2&a=1#top"
        b = "https://marketwatch.com/story/acme-deal?a=1&b=2"
        v1, v2 = NewsCleaner(), NewsCleaner(url_normalization="url-normalization-v2")
        self.assertNotEqual(v1.clean_url(a), v1.clean_url(b))
        self.assertEqual(v2.clean_url(a), v2.clean_url(b))
        self.assertEqual(v2.clean_url(b), "https://marketwatch.com/story/acme-deal?a=1&b=2")

    def test_amp_ports_and_case_sensitive_paths(self):
        from news_cleaner import canonicalize_url_v2
        self.assertEqual(canonicalize_url_v2("https://m.example.com:443/Story/amp/?outputType=amp"),
                         "https://example.com/Story")
        self.assertEqual(canonicalize_url_v2("https://example.com:8443/a/"), "https://example.com:8443/a")
        self.assertEqual(canonicalize_url_v2(""), "")
        self.assertEqual(canonicalize_url_v2("not a url"), "not a url")

    def test_the_v1_rule_is_byte_identical_to_before(self):
        from news_cleaner import NewsCleaner
        url = "http://WWW.Example.com/Path/?utm_source=x&q=1#frag"
        self.assertEqual(NewsCleaner().clean_url(url), "http://WWW.Example.com/Path/?q=1")
        with self.assertRaises(ValueError):
            NewsCleaner(url_normalization="url-normalization-v9")

    def test_the_pipeline_default_is_the_legacy_chain(self):
        from pipeline_core import process_articles
        raw = [{"article_id": "1", "title": "Tesla shares surge to record high after earnings",
                "summary": "", "url": "http://WWW.a.com/1/", "source": "S", "category": "stocks",
                "published_at": None, "collected_at": "2026-08-04T09:00:00+00:00"}]
        self.assertEqual(process_articles(raw)[0]["url"], "http://WWW.a.com/1/")


# ======================================================================
# Entities (QB-033, QB-037, QB-038, QB-039)
# ======================================================================

class TestResolverContextV2(unittest.TestCase):
    """QB-038: an alias supports a candidate only as whole tokens under v2."""

    def resolver(self, version):
        from src.entities.alias_index import AliasIndex, normalize_name
        from src.entities.resolver import EntityResolver
        from src.domain.entity_models import EntityAlias, EntityType, AliasType

        def alias(entity_id, text):
            return EntityAlias(entity_id=entity_id, entity_type=EntityType.COMPANY, alias=text,
                               normalized_alias=normalize_name(text), alias_type=AliasType.DISPLAY_NAME)
        index = AliasIndex(aliases=[alias("intel", "Intel"), alias("intelsat", "Intel"),
                                    alias("intelsat", "Intelsat")], identifiers=[])
        return EntityResolver(index, context_matching=version)

    def test_intelligence_does_not_support_intel_under_v2(self):
        from src.domain.entity_models import ResolutionStatus
        context = "Intelligence agencies cite Intelsat shares"
        v1 = self.resolver("resolver-context-v1").resolve("Intel", context=context)
        v2 = self.resolver("resolver-context-v2").resolve("Intel", context=context)
        self.assertEqual(v1.status, ResolutionStatus.AMBIGUOUS)
        self.assertEqual((v2.status, v2.entity_id), (ResolutionStatus.HIGH_CONFIDENCE, "intelsat"))

    def test_an_unknown_rule_is_refused(self):
        with self.assertRaises(ValueError):
            self.resolver("resolver-context-v9")


class TestTitleRolesAndLinkProvenance(unittest.TestCase):
    """QB-033 (roles-title-position-v1) and QB-037 (entity-links-v2)."""

    def test_the_first_title_mention_is_primary(self):
        from src.entities.link_provenance import title_mention_roles
        roles = title_mention_roles("Beta acquires Alpha in all-stock deal",
                                    {"alpha": ["Alpha Corp", "Alpha"], "beta": ["Beta"]})
        self.assertEqual(roles, {"beta": "primary", "alpha": "secondary"})

    def test_no_title_mention_is_unknown_never_guessed(self):
        from src.entities.link_provenance import title_mention_roles
        roles = title_mention_roles("Markets rally on rate hopes", {"alpha": ["Alpha"], "beta": ["Beta"]})
        self.assertEqual(roles, {"alpha": "unknown", "beta": "unknown"})
        self.assertEqual(title_mention_roles("Alphabet rises", {"alpha": ["Alpha"]}), {"alpha": "unknown"})

    def test_links_known_at_excludes_later_and_unprovenanced_links(self):
        from src.entities.link_provenance import links_known_at, record_links, registry_digest
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        self.assertEqual(links_known_at(conn, datetime(2026, 7, 1, tzinfo=UTC)), set())
        digest = registry_digest([{"id": "acme"}])
        record_links(conn, [("a1", "company", "acme")], registry_version=digest, method="backfill",
                     at="2026-07-01T00:00:00+00:00")
        record_links(conn, [("a2", "company", "newco")], registry_version=digest, method="backfill",
                     at="2026-10-01T00:00:00+00:00")
        self.assertEqual(record_links(conn, [("a1", "company", "acme")], registry_version="later",
                                      method="backfill", at="2026-12-01T00:00:00+00:00"), 0)
        self.assertEqual(links_known_at(conn, datetime(2026, 8, 1, tzinfo=UTC)), {("a1", "acme")})
        first = conn.execute("SELECT first_linked_at FROM article_entity_link_provenance "
                             "WHERE article_id='a1'").fetchone()[0]
        self.assertEqual(first, "2026-07-01T00:00:00+00:00")


class TestSourceTiersV2(unittest.TestCase):
    """QB-039: the v1 table is frozen; v2 classifies by publisher, normalised."""

    def test_v1_answers_are_unchanged(self):
        from src.source_credibility import get_source_tier
        self.assertEqual(get_source_tier("Google News: Apple"), "specialized_or_aggregator")
        self.assertEqual(get_source_tier("Reuters.com"), "unclassified")

    def test_v2_uses_the_publisher_and_normalises_spelling(self):
        from src.source_credibility import get_source_tier_v2
        self.assertEqual(get_source_tier_v2("Google News: Apple", publisher="Reuters.com"),
                         "wire_and_major_press")
        self.assertEqual(get_source_tier_v2("REUTERS"), "wire_and_major_press")
        self.assertEqual(get_source_tier_v2("SEC Press Releases"), "official")
        self.assertEqual(get_source_tier_v2("Investing.com"), "specialized_or_aggregator")
        self.assertEqual(get_source_tier_v2("Google News: Apple"), "specialized_or_aggregator")
        self.assertEqual(get_source_tier_v2("Telecom"), "unclassified")
        self.assertEqual(get_source_tier_v2(None), "unclassified")


# ======================================================================
# Prices (QB-060 ... QB-063, QB-067, QB-068, QB-070, QB-092, QB-250)
# ======================================================================

def candle(day: date, close: float):
    from src.impact.engine import Candle
    return Candle(timestamp=ny_midnight(day), open_=close, high=close, low=close, close=close, volume=1000)


class FakeConnector:
    def __init__(self, daily=None, minute=None):
        self.daily, self.minute, self.minute_calls = daily, minute, 0

    def fetch_daily_result(self, symbol, start, end):
        return self.daily

    def fetch_minute_result(self, symbol, start, end):
        self.minute_calls += 1
        return self.minute


class PriceCase(unittest.TestCase):
    def setUp(self):
        from src.data_access.price_cache_schema import initialize_price_cache_schema
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        initialize_price_cache_schema(self.conn)

    def outcomes(self):
        return self.conn.execute("SELECT interval, outcome, http_status, row_count, partial_bars_dropped "
                                 "FROM price_fetch_outcomes").fetchall()

    def closes(self, instrument=INSTRUMENT):
        return [r[0] for r in self.conn.execute(
            "SELECT close FROM price_candle_cache WHERE instrument_id=? AND interval='1d' ORDER BY timestamp",
            (instrument,))]


class TestPriceFetchOutcomes(PriceCase):

    def test_a_403_is_a_failed_fetch_never_coverage(self):
        """QB-061."""
        import scripts.cache_price_candles as cpc
        from src.impact.polygon_connector import FetchResult
        fake = FakeConnector(daily=FetchResult(False, [], "forbidden", 403, "HTTP 403"))
        start, end = ny_midnight(TUE), ny_midnight(WED)
        self.assertEqual(cpc.refresh_daily(self.conn, fake, INSTRUMENT, "AAA", start, start, end, False,
                                           datetime(2026, 11, 20, 12, tzinfo=UTC)), ("fetch_failed", 0))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM price_cache_requests").fetchone()[0], 0)
        self.assertEqual(self.outcomes(), [("1d", "forbidden", 403, 0, 0)])

    def test_the_connector_reports_403_and_429_as_failures(self):
        from src.impact.polygon_connector import PolygonConnector
        connector = PolygonConnector(api_key="fixture", min_interval_seconds=0)
        for code, reason in ((403, "forbidden"), (429, "rate_limited")):
            error = HTTPError("https://example.invalid", code, "x", None, None)
            with mock.patch.object(connector, "fetch_daily_bars_raw", side_effect=error):
                result = connector.fetch_daily_result("AAA", TUE, WED)
            self.assertEqual((result.ok, result.reason, result.http_status), (False, reason, code))
        with mock.patch.object(connector, "fetch_daily_bars_raw", return_value={"status": "OK", "results": []}):
            self.assertEqual((lambda r: (r.ok, r.reason))(connector.fetch_daily_result("AAA", TUE, WED)),
                             (True, "ok_empty"))

    def test_a_partial_session_bar_is_not_stored_as_final(self):
        """QB-062: fetched at 13:00 New York time, Wednesday's bar is a partial session."""
        import scripts.cache_price_candles as cpc
        from src.impact.polygon_connector import FetchResult
        during_session = datetime(2026, 11, 18, 18, 0, tzinfo=UTC)
        fake = FakeConnector(daily=FetchResult(True, [candle(TUE, 10.0), candle(WED, 10.5)], "ok"))
        start = ny_midnight(TUE)
        outcome = cpc.refresh_daily(self.conn, fake, INSTRUMENT, "AAA", start, start, during_session, False,
                                    during_session)
        self.assertEqual(outcome, ("stored", 1))
        self.assertEqual(self.closes(), [10.0])
        self.assertEqual(self.outcomes(), [("1d", "ok", None, 1, 1)])


class TestVintages(PriceCase):

    def seed(self, instrument, close):
        import scripts.cache_price_candles as cpc
        cpc.store_candles(self.conn, instrument, "1d", [candle(TUE, close), candle(WED, close)])

    def test_a_split_seen_by_a_non_incremental_fetch_opens_a_vintage(self):
        """QB-060: the vintage check runs on EVERY overlapping fetch."""
        import scripts.cache_price_candles as cpc
        from src.impact.polygon_connector import FetchResult
        self.seed(INSTRUMENT, 100.0)
        fake = FakeConnector(daily=FetchResult(True, [candle(TUE, 50.0), candle(WED, 50.0)], "ok"))
        run_now = datetime(2026, 11, 20, 12, tzinfo=UTC)
        start = ny_midnight(TUE)
        outcome = cpc.refresh_daily(self.conn, fake, INSTRUMENT, "AAA", start, start, ny_midnight(WED),
                                    False, run_now)
        self.assertEqual(outcome, ("basis_break", 2))
        self.assertEqual(self.closes(), [100.0, 100.0])
        self.assertIsNotNone(cpc.open_vintage(self.conn, INSTRUMENT))

    def test_the_overlap_reaches_stored_bars_when_coverage_runs_past_the_data(self):
        """QB-060/QB-068: a range recorded beyond the last returned bar must still be re-compared."""
        import scripts.cache_price_candles as cpc
        from src.impact.polygon_connector import FetchResult
        self.seed(INSTRUMENT, 100.0)                     # bars on TUE and WED only
        start = ny_midnight(date(2026, 10, 1))
        covered_to = datetime(2026, 12, 15, tzinfo=UTC)  # asked for far past the data
        cpc.record_request(self.conn, INSTRUMENT, "1d", start, covered_to, 2)
        self.conn.execute("UPDATE price_cache_requests SET requested_at = ?", (covered_to.isoformat(),))
        now = datetime(2027, 1, 20, tzinfo=UTC)
        fetch_start, fetch_end, incremental = cpc.plan_daily_fetch(self.conn, INSTRUMENT, start,
                                                                   datetime(2027, 1, 15, tzinfo=UTC), now)
        self.assertTrue(incremental)
        self.assertLessEqual(fetch_start, ny_midnight(TUE))
        later = date(2027, 1, 12)
        fake = FakeConnector(daily=FetchResult(True, [candle(TUE, 50.0), candle(WED, 50.0), candle(later, 50.0)],
                                               "ok"))
        outcome, _ = cpc.refresh_daily(self.conn, fake, INSTRUMENT, "AAA", start, fetch_start, fetch_end,
                                       incremental, now)
        self.assertEqual(outcome, "basis_break")
        self.assertEqual(self.closes(), [100.0, 100.0])

    def test_minute_bars_are_refused_while_a_daily_vintage_is_open(self):
        """QB-063."""
        import scripts.cache_price_candles as cpc
        self.conn.execute("INSERT INTO price_cache_vintage_checks (instrument_id, interval, checked_at, "
                          "overlap_start, overlap_end, compared_sessions, max_relative_change, consistent) "
                          "VALUES (?, '1d', '2026-11-19T00:00:00+00:00', 'a', 'b', 2, 0.5, 0)", (INSTRUMENT,))
        fake = FakeConnector()
        moment = datetime(2026, 11, 18, 15, tzinfo=UTC)
        self.assertEqual(cpc.refresh_minutes(self.conn, fake, INSTRUMENT, "AAA", moment,
                                             moment + timedelta(hours=1)), 0)
        self.assertEqual(fake.minute_calls, 0)
        self.assertEqual(self.outcomes(), [("1m", "refused_open_vintage", None, 0, 0)])

    def test_a_one_percent_benchmark_revision_does_not_freeze_spy(self):
        """QB-068: the benchmark needs split-sized evidence; an instrument does not."""
        import scripts.cache_price_candles as cpc
        from src.impact.polygon_connector import FetchResult
        run_now = datetime(2026, 11, 20, 12, tzinfo=UTC)
        start, end = ny_midnight(TUE), ny_midnight(WED)
        for instrument, min_break, expected in ((cpc.BENCHMARK_INSTRUMENT_ID, cpc.BENCHMARK_SPLIT_EVIDENCE,
                                                 "stored"), (INSTRUMENT, None, "basis_break")):
            self.seed(instrument, 100.0)
            fake = FakeConnector(daily=FetchResult(True, [candle(TUE, 101.0), candle(WED, 101.0)], "ok"))
            outcome, _ = cpc.refresh_daily(self.conn, fake, instrument, "X", start, start, end, True, run_now,
                                           min_break=min_break)
            self.assertEqual(outcome, expected, instrument)
        self.assertIsNone(cpc.open_vintage(self.conn, cpc.BENCHMARK_INSTRUMENT_ID))
        self.assertGreater(cpc.BENCHMARK_SPLIT_EVIDENCE, cpc.VINTAGE_TOLERANCE)


class TestValuationV2(PriceCase):
    """QB-067: at an intraday moment, v2 values at the previous session's close."""

    def setUp(self):
        super().setUp()
        import scripts.cache_price_candles as cpc
        cpc.store_candles(self.conn, INSTRUMENT, "1d", [candle(TUE, 10.0), candle(WED, 12.0)])
        self.intraday = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)   # 10:00 New York, Wednesday

    def test_the_backtest_calendar(self):
        from src.backtest.calendar import MarketCalendar
        calendar = MarketCalendar(self.conn)
        calendar.load([INSTRUMENT])
        self.assertEqual(calendar.bar_at_or_before(INSTRUMENT, self.intraday).close, 12.0)
        self.assertEqual(calendar.bar_known_at_or_before(INSTRUMENT, self.intraday).close, 10.0)
        after_close = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
        self.assertEqual(calendar.bar_known_at_or_before(INSTRUMENT, after_close).close, 12.0)

    def test_the_portfolio_price_repository(self):
        from src.portfolio.valuation import PriceRepository
        v1 = PriceRepository(self.conn).prices_as_of([INSTRUMENT], self.intraday)[INSTRUMENT]
        v2 = PriceRepository(self.conn, valuation_version="valuation-v2").prices_as_of(
            [INSTRUMENT], self.intraday)[INSTRUMENT]
        self.assertEqual((v1.price, v2.price), (12.0, 10.0))

    def test_the_fingerprint_changes_only_for_v2(self):
        from src.domain.backtest_models import BacktestConfiguration
        start, end = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 6, 1, tzinfo=UTC)
        default = BacktestConfiguration(name="x", start=start, end=end)
        v1 = BacktestConfiguration(name="x", start=start, end=end, valuation_version="valuation-v1")
        v2 = BacktestConfiguration(name="x", start=start, end=end, valuation_version="valuation-v2")
        self.assertEqual(default.fingerprint(), v1.fingerprint())
        self.assertNotEqual(v1.fingerprint(), v2.fingerprint())


class TestResearchSourcesV1(PriceCase):
    """QB-070: operational IBKR bars never enter a study under research-sources-v1."""

    def test_only_the_research_source_is_read(self):
        from scripts.build_event_studies import load_candles
        for source, close in (("polygon", 10.0), ("ibkr_operational_archive", 99.0)):
            stamp = ny_midnight(TUE) if source == "polygon" else ny_midnight(WED)
            self.conn.execute("INSERT INTO price_candle_cache (instrument_id, interval, timestamp, close, "
                              "source, fetched_at) VALUES (?, '1d', ?, ?, ?, '2026-11-20T00:00:00+00:00')",
                              (INSTRUMENT, stamp.isoformat(), close, source))
        legacy, _ = load_candles(self.conn, INSTRUMENT)
        research, _ = load_candles(self.conn, INSTRUMENT, "research-sources-v1")
        self.assertEqual([c.close for c in legacy], [10.0, 99.0])
        self.assertEqual([c.close for c in research], [10.0])


class TestFeatureInputsV2(PriceCase):
    """QB-092: bar finality and the price-basis guard; v1 rows untouched."""

    def rules(self, fetched, guard=None):
        from scripts.compute_features import _FeatureCandle, apply_input_rules_v2
        from src.marketdata.candle_availability import availability
        candles = [_FeatureCandle(ny_midnight(d), 10.0, 1.0) for d in (TUE, WED)]
        avail = [availability(INSTRUMENT, "1d", c.timestamp) for c in candles]
        return apply_input_rules_v2(INSTRUMENT, candles, avail, fetched, datetime(2026, 11, 20, tzinfo=UTC),
                                    guard)

    def test_a_bar_fetched_before_its_close_is_dropped(self):
        kept, _, counts = self.rules(["2026-11-18T12:00:00+00:00", "2026-11-18T18:00:00+00:00"])
        self.assertEqual([c.timestamp for c in kept], [ny_midnight(TUE)])
        self.assertEqual(counts, {"partial_bar": 1, "basis_break": 0})
        kept, _, counts = self.rules([None, "2026-11-19T12:00:00+00:00"])
        self.assertEqual(counts["partial_bar"], 1)

    def test_a_window_across_a_basis_break_is_not_used(self):
        from src.marketdata.price_basis import PriceBasisGuard
        self.conn.execute("INSERT INTO price_cache_vintage_checks (instrument_id, interval, checked_at, "
                          "overlap_start, overlap_end, compared_sessions, max_relative_change, consistent) "
                          "VALUES (?, '1d', '2026-11-19T06:00:00+00:00', 'a', 'b', 2, 0.5, 0)", (INSTRUMENT,))
        kept, _, counts = self.rules(["2026-11-18T12:00:00+00:00", "2026-11-19T12:00:00+00:00"],
                                     PriceBasisGuard(self.conn))
        self.assertEqual(kept, [])
        self.assertEqual(counts["basis_break"], 2)


class TestReviewFindings(PriceCase):
    """Fixes for the independent review's confirmed findings (M03 Phase 4)."""

    def test_raw_payloads_are_never_archived_beside_the_article_archives(self):
        """QB-025: the article archive directory is refused; nothing is deleted."""
        import gzip
        from scripts.reduce_database_size import prune_raw_articles
        folder = tempfile.mkdtemp(prefix="m03_rawdir_")
        self.addCleanup(shutil.rmtree, folder, True)
        conn = sqlite3.connect(os.path.join(folder, "copy.db"))
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE raw_articles (raw_id TEXT PRIMARY KEY, fetched_at TEXT, payload TEXT)")
        conn.execute("INSERT INTO raw_articles VALUES ('r1', '2020-01-01T00:00:00+00:00', '{}')")
        conn.commit()
        archives = os.path.join(folder, "archives")
        os.makedirs(archives)
        with gzip.open(os.path.join(archives, "articles_2020-01.jsonl.gz"), "wt") as handle:
            handle.write("{}\n")
        self.assertEqual(prune_raw_articles(conn, 14, archives), 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM raw_articles").fetchone()[0], 1)

    def test_reduce_database_size_has_no_implicit_archive_location(self):
        text = open(os.path.join(ROOT, "scripts", "reduce_database_size.py"), encoding="utf-8").read()
        self.assertIn("archive_dir = args.archive_dir\n", text.replace("\r\n", "\n"))
        self.assertNotIn('"archives")\n    prune_raw_articles', text.replace("\r\n", "\n"))

    def test_a_backfill_before_the_stored_bars_still_reaches_one(self):
        """QB-060: a range that overlaps no stored session is widened to reach one."""
        import scripts.cache_price_candles as cpc
        cpc.store_candles(self.conn, INSTRUMENT, "1d", [candle(WED, 100.0)])
        start, end = ny_midnight(date(2026, 10, 1)), ny_midnight(date(2026, 10, 20))
        fetch_start, fetch_end, incremental = cpc.plan_daily_fetch(self.conn, INSTRUMENT, start, end,
                                                                   datetime(2026, 11, 25, tzinfo=UTC))
        self.assertFalse(incremental)
        self.assertEqual(fetch_start, start)
        self.assertGreaterEqual(fetch_end, ny_midnight(WED))

    def test_a_later_backfill_after_old_bars_still_reaches_one(self):
        import scripts.cache_price_candles as cpc
        cpc.store_candles(self.conn, INSTRUMENT, "1d", [candle(TUE, 100.0)])
        start, end = ny_midnight(date(2027, 3, 1)), ny_midnight(date(2027, 3, 10))
        fetch_start, _end, _inc = cpc.plan_daily_fetch(self.conn, INSTRUMENT, start, end,
                                                       datetime(2027, 3, 20, tzinfo=UTC))
        self.assertLessEqual(fetch_start, ny_midnight(TUE))

    def test_a_bar_whose_extended_hours_are_not_over_is_not_final(self):
        """QB-062: fetched after the close but before the volume is complete."""
        import scripts.cache_price_candles as cpc
        after_close = datetime(2026, 11, 18, 22, 0, tzinfo=UTC)        # 17:00 New York
        final, dropped = cpc.final_daily_bars(INSTRUMENT, [candle(TUE, 1.0), candle(WED, 1.0)], after_close)
        self.assertEqual(([c.timestamp for c in final], dropped), ([ny_midnight(TUE)], 1))
        final, dropped = cpc.final_daily_bars(INSTRUMENT, [candle(WED, 1.0)], datetime(2026, 11, 19, 2, tzinfo=UTC))
        self.assertEqual(dropped, 0)

    def test_the_portfolio_service_values_under_the_run_valuation_version(self):
        """QB-067: risk and sizing read the same price rule as the engine's marks."""
        import scripts.cache_price_candles as cpc
        from src.portfolio.service import PortfolioService
        cpc.store_candles(self.conn, INSTRUMENT, "1d", [candle(TUE, 10.0), candle(WED, 12.0)])
        intraday = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)
        v2 = PortfolioService(self.conn, valuation_version="valuation-v2").prices
        self.assertEqual(v2.prices_as_of([INSTRUMENT], intraday)[INSTRUMENT].price, 10.0)
        series = v2.close_series_batch([INSTRUMENT], intraday, 30)[INSTRUMENT]
        self.assertEqual([p.price for p in series], [10.0])
        v1 = PortfolioService(self.conn).prices
        self.assertEqual([p.price for p in v1.close_series_batch([INSTRUMENT], intraday, 30)[INSTRUMENT]],
                         [10.0, 12.0])
        engine_text = open(os.path.join(ROOT, "src", "backtest", "engine.py"), encoding="utf-8").read()
        self.assertIn('valuation_version=getattr(configuration, "valuation_version"', engine_text)

    def test_links_known_at_normalises_a_non_utc_cutoff(self):
        from src.entities.link_provenance import links_known_at, record_links
        record_links(self.conn, [("a1", "company", "acme")], registry_version="r", method="m",
                     at="2026-07-01T12:00:00+00:00")
        eastern = timezone(timedelta(hours=-4))
        self.assertEqual(links_known_at(self.conn, datetime(2026, 7, 1, 9, 0, tzinfo=eastern)), {("a1", "acme")})
        self.assertEqual(links_known_at(self.conn, datetime(2026, 7, 1, 7, 0, tzinfo=eastern)), set())

    def test_a_client_error_is_not_retried_but_a_rate_limit_is(self):
        from src.news.fetch_outcomes import with_retry
        calls = []

        def forbidden():
            calls.append(1)
            raise HTTPError("https://example.invalid", 403, "x", None, None)
        self.assertEqual(with_retry(forbidden, attempts=3, sleep=lambda s: None)[1], 1)
        calls.clear()

        def limited():
            calls.append(1)
            raise HTTPError("https://example.invalid", 429, "x", None, None)
        self.assertEqual(with_retry(limited, attempts=3, sleep=lambda s: None)[1], 3)

    def test_a_missing_article_archive_suspends_retention(self):
        """QB-042: a missing archive directory is not evidence that nothing was archived."""
        from src.data_access.article_archive import ArticleArchive
        self.assertTrue(ArticleArchive(os.path.join(tempfile.gettempdir(), "m03-no-such-dir")).incomplete_reasons())
        folder = tempfile.mkdtemp(prefix="m03_emptyarch_")
        self.addCleanup(shutil.rmtree, folder, True)
        self.assertEqual(ArticleArchive(folder).incomplete_reasons(), [])
        text = open(os.path.join(ROOT, "scripts", "populate_events.py"), encoding="utf-8").read()
        self.assertIn("archive = (ArticleArchive(args.archive_dir) if args.archive_dir", text)

    def test_cluster_v1_keeps_a_same_source_member_a_duplicate(self):
        """QB-020: only a member from ANOTHER source stops being duplicate_of."""
        from news_database import NewsDatabase
        from scripts.migrate_news_to_canonical import to_normalized, winner_sources
        db = NewsDatabase(":memory:")
        self.addCleanup(db.close)
        db.save_articles([
            {"article_id": a, "url": f"https://example.com/{a}", "title": "Acme to acquire Beta", "source": s,
             "duplicate_group_id": "g1", "duplicate_group_size": 3, "published_at": p,
             "collected_at": "2026-11-20T10:00:00+00:00"}
            for a, s, p in (("a1", "Reuters", "2026-11-20T08:00:00+00:00"),
                            ("a2", "CNBC", "2026-11-20T09:00:00+00:00"),
                            ("a3", "Reuters", "2026-11-20T09:30:00+00:00"))])
        src = winner_sources(db._conn)
        row = lambda a: db._conn.execute("SELECT * FROM articles WHERE article_id = ?", (a,)).fetchone()
        self.assertIsNone(to_normalized(row("a2"), {}, {"g1": "a1"}, "cluster-v1", src).duplicate_of)
        self.assertEqual(to_normalized(row("a3"), {}, {"g1": "a1"}, "cluster-v1", src).duplicate_of, "a1")

    def test_prediction_subjects_change_only_through_explicit_supersession(self):
        """QB-193 / versioning: before the migration every prediction is still a subject."""
        from src.outcomes.pipeline import load_prediction_subjects
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.executescript("""
            CREATE TABLE research_observations (observation_id TEXT, instrument_id TEXT, market_regime TEXT,
                                                event_type TEXT);
            INSERT INTO research_observations VALUES ('obs-1', 'i1', NULL, NULL);
            CREATE TABLE predictions (prediction_id TEXT, trained_model_id TEXT, observation_id TEXT,
                predicted_value REAL, confidence REAL, information_cutoff TEXT, is_abstention INTEGER,
                predicted_at TEXT, predicted_class TEXT);
            INSERT INTO predictions VALUES ('pr-1', 'tm', 'obs-1', 0.1, 0.5, '2026-11-01T00:00:00+00:00', 0,
                                            '2026-11-01T00:00:00+00:00', NULL),
                                           ('pr-2', 'tm', 'obs-1', 0.2, 0.5, '2026-11-01T00:00:00+00:00', 0,
                                            '2026-11-02T00:00:00+00:00', NULL);
        """)
        ids = lambda: sorted(s.get("subject_id") or s.get("prediction_id") for s in load_prediction_subjects(conn))
        self.assertEqual(ids(), ["pr-1", "pr-2"])                       # legacy population unchanged
        conn.execute("ALTER TABLE predictions ADD COLUMN superseded_at TEXT")
        conn.execute("UPDATE predictions SET superseded_at = '2026-11-02' WHERE prediction_id = 'pr-1'")
        self.assertEqual(ids(), ["pr-2"])                                # explicit supersession
        conn.execute("CREATE TABLE outcome_measurements (subject_kind TEXT, subject_id TEXT, status TEXT)")
        conn.execute("INSERT INTO outcome_measurements VALUES ('prediction', 'pr-1', 'pending')")
        self.assertEqual(ids(), ["pr-1", "pr-2"])                       # a pending one can still settle


class TestBlockingTieBreak(unittest.TestCase):
    """QB-050 (review finding): two candidates equal in hits AND fingerprint, ids swapped."""

    def test_the_order_never_depends_on_the_uuid_engine_id(self):
        import copy
        from tests.fusion.test_fusion_engine import make_report
        from src.fusion.blocking import BlockingIndex
        from src.fusion.engine import FusionEngine
        engine = FusionEngine()
        engine.process_batch([make_report("seed")])
        base = next(iter(engine.canonical_events.values()))

        def variant(event_id, report_id):
            event = copy.deepcopy(base)
            event.canonical_event_id = event_id
            event.report_ids = [report_id]
            return event
        orders = []
        for first_id, second_id in (("ce-aaaa", "ce-zzzz"), ("ce-zzzz", "ce-aaaa")):
            index = BlockingIndex()
            index.add(variant(second_id, "r-B"))
            index.add(variant(first_id, "r-A"))
            orders.append([e.report_ids[0] for e in index.find_candidates(make_report("probe"))])
        self.assertEqual(orders, [["r-A", "r-B"], ["r-A", "r-B"]])


class TestCalendarCoverage(unittest.TestCase):
    """QB-250: the verifier's explicit calendar covers at least a year ahead."""

    def test_the_explicit_table_reaches_a_year_ahead(self):
        from src.research import td29_td30_verifier as ver
        self.assertGreaterEqual(ver.TABLE_END, datetime.now(UTC).date() + timedelta(days=365))
        self.assertEqual(ver.TABLE_YEARS[-1], ver.TABLE_END.year)

    def test_the_2027_and_2028_early_closes_match_the_rules_calendar(self):
        from src.research import td29_td30_verifier as ver
        from src.marketdata.calendar import USEquityCalendar
        rules = USEquityCalendar()
        for day in (date(2027, 11, 26), date(2028, 7, 3), date(2028, 11, 24)):
            self.assertEqual(ver.close_utc(day), rules.session(day).closes_at, day)
        self.assertTrue(ver.is_session(date(2028, 1, 3)))
        self.assertFalse(ver.is_session(date(2028, 12, 25)))


class TestArchiveDirectory(unittest.TestCase):
    """QB-254 (closed by M02): verified here only -- the flag is required and must exist."""

    def test_compute_features_requires_an_existing_archive_directory(self):
        path = os.path.join(ROOT, "scripts", "compute_features.py")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('parser.add_argument("--archive-dir", required=True', text)
        self.assertIn("if not os.path.isdir(args.archive_dir):", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
