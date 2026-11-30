"""
source_credibility.py
-------------------------
Source Credibility module for MarketLens.

WHAT THIS DELIBERATELY IS, AND IS NOT: this is a TRANSPARENT
CLASSIFICATION of source TYPE (official government/central-bank
release, established wire/financial press, or specialized/aggregator
outlet) — not a "fake news detector". A rule-based system without
real fact-checking or cross-referencing capability cannot honestly
claim to detect misinformation; claiming otherwise would be the kind
of overclaiming this project avoids everywhere else (see the "facts,
no verdict" policy on the Date de piață market table). What this DOES
provide honestly: letting a person see, for any entity's coverage,
what proportion comes from official/major sources versus more
specialized or unclassified ones — real, verifiable information about
WHERE a story came from, not a verdict on whether it's true.

CURRENT SCOPE (corrected by M03, WP-3, QB-039): the legacy dashboard uses
it for transparency, AND `get_source_tier` IS WIRED INTO EVENT CONFIDENCE:
scripts/populate_events.py passes it as `source_tier`, and `source_quality`
is 20% of every event's confidence (src/domain/event_models.py). It is not
wired into the legacy ConfidenceEngine/RecommendationEngine.

VERSIONING. The table below is `source-tiers-v1` and is FROZEN: any edit
changes the report-content-v1 hash of every event whose source moves tier
and resets its D8 first-seen clock (QB-031). Improvements live in
`SOURCE_TIERS_V2` / `get_source_tier_v2` (`source-tiers-v2`, opt-in), which
classify by the PUBLISHER when one is recorded (M03: Google News `<source>`,
Finnhub / Alpha Vantage publisher fields) and normalise spelling variants.
Promotion is an owner decision (OG-1 / TD-18).
"""

from collections import Counter
from typing import Dict, List, Any, Optional

# source name (must match exactly what appears in an article's
# "source" field — see sources.py) -> credibility tier.
SOURCE_TIERS: Dict[str, str] = {
    # --- Official (government / central bank primary releases) ---
    "SEC Press Releases": "official",
    "Federal Reserve Press Releases": "official",
    "European Central Bank": "official",

    # --- Wire services & established financial press ---
    "Reuters": "wire_and_major_press",
    "CNBC Top News": "wire_and_major_press",
    "CNBC": "wire_and_major_press",
    "Bloomberg": "wire_and_major_press",
    "MarketWatch Top Stories": "wire_and_major_press",
    "MarketWatch": "wire_and_major_press",
    "Yahoo Finance": "wire_and_major_press",
    "Ziarul Financiar": "wire_and_major_press",
    "Profit.ro": "wire_and_major_press",

    # --- Specialized / aggregator outlets (legitimate, but more
    # specialized or less institutionally established than the above) ---
    "Investing.com Stock Market News": "specialized_or_aggregator",
    "Investing.com": "specialized_or_aggregator",
    "Economedia": "specialized_or_aggregator",
    "CoinDesk": "specialized_or_aggregator",
    "CoinTelegraph": "specialized_or_aggregator",
    "Decrypt": "specialized_or_aggregator",
}

# Display order and Romanian labels for the Dashboard.
TIER_LABELS: Dict[str, str] = {
    "official": "Surse oficiale (guvern / bancă centrală)",
    "wire_and_major_press": "Agenții de presă și presă financiară majoră",
    "specialized_or_aggregator": "Surse specializate / agregatoare",
    "unclassified": "Neclasificate încă",
}
TIER_ORDER: List[str] = ["official", "wire_and_major_press", "specialized_or_aggregator", "unclassified"]


#: Prefixes whose tier follows from the RETRIEVAL CHANNEL rather than
#: from a named publisher.
#:
#: 83% of this corpus arrives as "Google News: <Company>" — not 385
#: separate publishers but one aggregator queried 385 ways. Calling
#: those "unclassified" was accurate about the name and wrong about the
#: source, and it pinned `source_quality` to the unclassified floor for
#: every event in the database.
#:
#: An aggregator tier is the honest ceiling here: Google News does not
#: tell us which publisher actually wrote the piece, so we cannot claim
#: wire-service quality even when the underlying article is from one.
CHANNEL_TIERS: List[tuple] = [
    ("Google News:", "specialized_or_aggregator"),
]

#: The `news_sources` table spells this tier with "or", this module
#: with "and". Same tier, and a source resolved through one path used
#: to fall through to "unclassified" on the other.
TIER_ALIASES: Dict[str, str] = {
    "wire_or_major_press": "wire_and_major_press",
}


def normalize_tier(tier: Optional[str]) -> str:
    """Map any known spelling of a tier onto the canonical one."""
    if not tier:
        return "unclassified"
    return TIER_ALIASES.get(tier, tier)


def get_source_tier(source_name: Optional[str]) -> str:
    """
    Return the credibility tier for a source name.

    Exact matches in SOURCE_TIERS win. Failing that, a channel prefix
    (see CHANNEL_TIERS) classifies by how the article was retrieved.
    Anything else is "unclassified" — never guessed, never raised.
    """
    if not source_name:
        return "unclassified"
    exact = SOURCE_TIERS.get(source_name)
    if exact:
        return normalize_tier(exact)
    for prefix, tier in CHANNEL_TIERS:
        if source_name.startswith(prefix):
            return tier
    return "unclassified"


SOURCE_TIER_TABLE_V1 = "source-tiers-v1"
SOURCE_TIER_TABLE_V2 = "source-tiers-v2"

#: `source-tiers-v2` (opt-in): keyed by a NORMALISED publisher name
#: (lower case, punctuation and a trailing "news"/"top stories" stripped),
#: so "Reuters", "Reuters.com" and "REUTERS" are one publisher.
SOURCE_TIERS_V2: Dict[str, str] = {
    "sec": "official", "sec press releases": "official",
    "federal reserve": "official", "federal reserve press releases": "official",
    "european central bank": "official",
    "reuters": "wire_and_major_press", "cnbc": "wire_and_major_press",
    "bloomberg": "wire_and_major_press", "marketwatch": "wire_and_major_press",
    "yahoo finance": "wire_and_major_press", "yahoo": "wire_and_major_press",
    "the wall street journal": "wire_and_major_press", "wall street journal": "wire_and_major_press",
    "financial times": "wire_and_major_press", "barron s": "wire_and_major_press",
    "associated press": "wire_and_major_press", "ap": "wire_and_major_press",
    "ziarul financiar": "wire_and_major_press", "profit ro": "wire_and_major_press",
    "investing": "specialized_or_aggregator", "economedia": "specialized_or_aggregator",
    "coindesk": "specialized_or_aggregator", "cointelegraph": "specialized_or_aggregator",
    "decrypt": "specialized_or_aggregator", "seeking alpha": "specialized_or_aggregator",
    "benzinga": "specialized_or_aggregator", "the motley fool": "specialized_or_aggregator",
}


def _normalize_publisher(name: str) -> str:
    import re
    lowered = re.sub(r"[^\w\s]", " ", (name or "").lower())
    lowered = re.sub(r"\b(top stories|stock market news|news|press releases)\s*$", "", lowered.strip())
    lowered = re.sub(r"\bcom\s*$", "", lowered.strip())
    return " ".join(lowered.split())


def get_source_tier_v2(source_name: Optional[str], publisher: Optional[str] = None) -> str:
    """
    `source-tiers-v2` (opt-in, M03 QB-039): the PUBLISHER, when recorded,
    decides; otherwise the source name, normalised. An aggregator channel
    without a publisher stays at the aggregator ceiling; anything unknown is
    "unclassified" -- never guessed.
    """
    for name in (publisher, source_name):
        if not name:
            continue
        tier = SOURCE_TIERS_V2.get(_normalize_publisher(name))
        if tier:
            return tier
    if source_name:
        for prefix, tier in CHANNEL_TIERS:
            if source_name.startswith(prefix):
                return tier
    return "unclassified"


def summarize_sources(articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Summarize how many articles (in the given batch) come from each
    credibility tier, and which specific sources make up each tier.

    Returns:
        A list of {"tier", "tier_label", "article_count", "sources":
        [{"name", "article_count"}, ...]}, ordered by TIER_ORDER, most
        authoritative first. A tier with zero articles is omitted.
    """
    tier_counts: Counter = Counter()
    source_counts: Dict[str, Counter] = {tier: Counter() for tier in TIER_ORDER}

    for article in articles:
        source_name = article.get("source")
        tier = get_source_tier(source_name)
        tier_counts[tier] += 1
        if source_name:
            source_counts[tier][source_name] += 1

    summary = []
    for tier in TIER_ORDER:
        if tier_counts[tier] == 0:
            continue
        sources = [
            {"name": name, "article_count": count}
            for name, count in source_counts[tier].most_common()
        ]
        summary.append({
            "tier": tier,
            "tier_label": TIER_LABELS[tier],
            "article_count": tier_counts[tier],
            "sources": sources,
        })
    return summary
