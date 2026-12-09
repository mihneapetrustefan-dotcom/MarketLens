"""
dashboard.py
---------------
MarketLens Terminal — the presentation layer.

RESPONSIBILITY
--------------
Builds ONE self-contained HTML application ("MarketLens Terminal")
covering every phase of the pipeline: ingestion/health, entity
resolution, events + fusion, market impact, research/features, models,
signals, and the legacy recommendations/portfolio track record — plus
a Markets explorer, per-company drill-down, and a Sectors explorer
built from the static company/sector registries.

WHY ONE MODULE, NOT TWO
------------------------
Earlier versions of this project had two competing dashboard builders:
this module (fed only by the CURRENT run's in-memory objects — today's
recommendations, live market prices, the daily narrative) and
scripts/build_dashboard.py (fed only by reading the database directly,
covering phases the first one never saw). Neither alone had the full
picture. This module now does both: it always reads straight from a
SQLite connection for anything durable, and additionally accepts the
CURRENT run's in-memory extras (live prices, the daily summary) for
the few things that are computed fresh each run and never persisted.
Passing no connection (or no live extras) degrades gracefully section
by section — never a crash, never an invented number.

SELF-CONTAINED BY DESIGN
-------------------------
The output is a single HTML file: inline CSS, inline JS, one embedded
JSON data blob. No build step, no bundler, no separate JS/CSS assets
to keep in sync — it works the moment GitHub Pages serves the file,
exactly like every previous version of this dashboard.

NO FAKE DATA
------------
Every figure comes from a real query against the database or a value
the caller actually computed this run. Where something cannot be
computed (live prices in the DB-only path, a phase that hasn't run
yet), the UI says so explicitly instead of omitting the section or
inventing a placeholder.

SAFETY: every piece of user/article-derived text is HTML-escaped by
the client-side renderer before insertion (see esc() in the embedded
script), and the JSON payload itself is escaped against "</" so a
stray headline can never break out of its <script> block.
"""

import json
import math
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from company_registry import COMPANY_REGISTRY
from sector_registry import COMPANY_SECTOR_MAP, SECTOR_KEYWORDS
from event_lexicon import EVENT_LEXICON


def _finite_or_none(value: Any) -> Any:
    """
    M04 (QB-248, TD-23): the dashboard data as STRICT JSON. A NaN or an
    infinity is not a number a browser can parse (`JSON.parse` rejects the
    whole blob), so a non-finite float is published as null -- "no value",
    which every view already renders as missing -- never as NaN/Infinity.
    """
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite_or_none(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite_or_none(item) for item in value]
    return value


def strict_json(data: Any) -> str:
    """
    The serialisation the dashboard embeds (strict: `allow_nan=False`).

    M08 (A9.4.4): compact separators (no space after "," and ":"): the same
    JSON value, about 6.5 % fewer bytes on the published payload (measured with
    `scripts/public_exposure_audit.py --sizes`, byte counts only).
    """
    return json.dumps(_finite_or_none(data), ensure_ascii=False, default=str, allow_nan=False,
                      separators=(",", ":"))


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _absent_table(exc: sqlite3.OperationalError) -> bool:
    """
    True only for "no such table", the one failure these helpers are
    meant to absorb.

    WHY THIS DISTINCTION IS DRAWN AT ALL: a missing table is expected
    -- an older export, or a phase that has not run -- and degrading to
    an empty section is the correct behaviour. A missing COLUMN is not
    expected: it means the query and the schema disagree, which is a
    bug in this file. Absorbing both looks identical from the outside
    (an empty section) and the second one cost real debugging time
    three separate times, because a page that renders "no data" is
    indistinguishable from a page whose query never ran.

    So the narrow error is swallowed and everything else is raised.
    """
    return "no such table" in str(exc).lower()


def _scalar(conn: sqlite3.Connection, sql: str, params: tuple = (), default=None):
    try:
        row = conn.execute(sql, params).fetchone()
        return row[0] if row and row[0] is not None else default
    except sqlite3.OperationalError as exc:
        if _absent_table(exc):
            return default
        raise


def _safe_json(raw, default):
    """Parse a stored JSON blob, or fall back rather than crash the page."""
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


def _rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> List[tuple]:
    try:
        return conn.execute(sql, params).fetchall()
    except sqlite3.OperationalError as exc:
        if _absent_table(exc):
            return []
        raise


#: M08 (A9.4): the version of the page's DATA format. `terminal-data-v2` adds
#: `meta.format_version`, `meta.protection`, `meta.runs`, `meta.generated_by` and
#: `models.verdicts`, and removes rows of the protected D20 study (NEVER class,
#: docs/quanonic/dashboard/EXPOSURE_MANIFEST.md). Every pre-M08 key is kept, so a
#: reader of the old format still finds what it reads; the frontend reads every
#: new key defensively, so it renders both formats.
DASHBOARD_FORMAT_VERSION = "terminal-data-v2"

#: M08 (A9.4.3): the public label of a model, derived from its stored evaluation
#: (`model_evaluations.beats_all_baselines`) and status -- never hard-coded per model.
VERDICT_DOES_NOT_BEAT = "EXPERIMENTAL \u2014 does not beat naive baselines"
VERDICT_BEATS_NOT_PROMOTED = "EXPERIMENTAL \u2014 beats naive baselines, not promoted"
VERDICT_BEATS_PROMOTED = "beats naive baselines (promoted)"
VERDICT_NOT_EVALUATED = "EXPERIMENTAL \u2014 not evaluated against baselines"


def model_verdict(beats_all_baselines: Any, status: Any) -> str:
    """M08 (A9.4.3): the verdict label of one model row (see the constants above)."""
    if beats_all_baselines is None:
        return VERDICT_NOT_EVALUATED
    if not beats_all_baselines:
        return VERDICT_DOES_NOT_BEAT
    return VERDICT_BEATS_PROMOTED if status == "active" else VERDICT_BEATS_NOT_PROMOTED


def _keep(conn: sqlite3.Connection, table: str, alias: str = "") -> str:
    """
    M08 (A9.4, D-M08-4): the protection rule's SQL predicate for `table`
    (`src.safety.protected_content.exclusion_predicate`, rule v2) -- FALSE for
    every row of the protected D20 study, so those rows are never selected for
    the public page. "1=1" when nothing applies; "1=0" for a protected table.
    """
    from src.safety.protected_content import exclusion_predicate, sqlite_columns_of
    return exclusion_predicate(table, sqlite_columns_of(conn), alias)


def _keep_pattern(conn: sqlite3.Connection, alias: str = "") -> str:
    """
    M08 (A9.4.1): `memory_patterns` carry their subject INSIDE `conditions_json`
    (`src/memory/patterns.py` PATTERN_DEFINITIONS: `horizon`, `trained_model_id`),
    where the column-driven rule cannot see it. A pattern conditioned on a
    protected horizon or on a protected model is never selected, and a pattern
    whose conditions are not valid JSON is not selected either (fail closed).
    """
    from src.safety import protected_content as pc
    columns_of = pc.sqlite_columns_of(conn)
    col = f"{alias}.conditions_json" if alias else "conditions_json"

    def field(key: str) -> str:
        return f"COALESCE(json_extract({col}, '$.{key}'), '')"
    windows = ", ".join(f"'{w}'" for w in pc.EXCLUDED_WINDOWS)
    clauses = [pc.exclusion_predicate("memory_patterns", columns_of, alias),
               f"json_valid(COALESCE({col}, ''))",
               f"{field('horizon')} NOT IN ({windows})"]
    models = pc.protected_models_sql(columns_of)
    if models:
        clauses.append(f"{field('trained_model_id')} NOT IN ({models})")
    return " AND ".join(clauses)


def _not_protected_challenger(conn: sqlite3.Connection, column: str) -> str:
    """
    M08 (A9.4.1): challenger results, reviews and queue rows are linked to their
    challenger only by `challenger_id`, which the column-driven rule does not
    follow. Rows of a challenger the rule excludes (any version) are never
    selected. "1=1"-equivalent when no challenger is excluded.
    """
    if not _table_exists(conn, "challengers"):
        return "1=1"
    return (f"COALESCE({column}, '') NOT IN (SELECT xc.challenger_id FROM challengers xc "
            f"WHERE NOT ({_keep(conn, 'challengers', 'xc')}))")


# --------------------------------------------------------------------------
# M08 Part B (owner decisions P6, P8, P9, P10, P11; EXPOSURE_MANIFEST.md):
# the PUBLIC page carries counts, aggregates and evaluation cohorts only.
# The sections below are OWNER-ONLY: `public_projection` removes them from
# the public payload, and the local owner view
# (scripts/build_owner_dashboard.py) shows them. Person names become roles.
# --------------------------------------------------------------------------

PUBLIC_VIEW_VERSION = "public-view-v1"

#: top-level section -> owner decision
OWNER_ONLY_SECTIONS: Dict[str, str] = {
    "current_recs": "P8", "rec_index": "P8",
    "portfolio": "P10", "constraints": "P10", "backtests": "P10", "paper": "P10",
    "execution": "P10", "broker_detail": "P10", "tradingloop": "P10", "operations": "P10",
    "portfolio_result": "P10",
    "market_data": "P11", "price_history": "P11", "risk_data": "P11",
}

#: (section, field) -> owner decision
OWNER_ONLY_FIELDS: Dict[Tuple[str, str], str] = {
    ("signals", "recent"): "P6",
    ("outcomes", "recent"): "P6", ("outcomes", "by_instrument"): "P6",
    ("attribution", "recent"): "P6", ("attribution", "review"): "P6",
    ("memory", "recent"): "P6", ("memory", "instrument_memory"): "P6",
    ("legacy", "recent"): "P8", ("legacy", "portfolio_history"): "P10",
}

#: The visible line on the public page (P addendum 2.3.6), in the page's language.
PUBLIC_NOTICE = ("Continut de cercetare generat de modele experimentale care nu bat baseline-urile "
                 "simple. Nu este o recomandare de investitii.")

ROLE_OWNER, ROLE_ARCHITECT, ROLE_AGENT = "owner", "architect", "agent"
_ROLES = (ROLE_OWNER, ROLE_ARCHITECT, ROLE_AGENT)
#: An actor value that names automation, not a person (documented in EXPOSURE_MANIFEST.md).
_AUTOMATION_ACTOR = re.compile(
    r"(?:^|[^a-z])(?:bot|agent|pipeline|workflow|github|actions?|scheduler|scheduled|schedule|cron|"
    r"system|auto|automatic|autoresearch|claude|script|stage|ci|runner)(?:$|[^a-z])", re.I)

#: P9: (section, list field, actor column, reason column or None, role for a person)
PERSON_FIELDS: Tuple[Tuple[str, str, int, Optional[int], str], ...] = (
    ("models", "promotions", 4, 5, ROLE_OWNER),          # approved_by, reason
    ("challengers", "reviews", 3, 4, ROLE_OWNER),        # reviewer, reason
    ("researchlab", "cycles", 2, None, ROLE_OWNER),      # actor
    ("researchlab", "by_actor", 0, None, ROLE_OWNER),    # actor (aggregated again by role)
)


def public_role(value: Any, person_role: str) -> Any:
    """The role shown publicly for an actor value (P9). Empty stays empty."""
    if value is None or str(value).strip() == "":
        return value
    text = str(value).strip()
    if text.lower() in _ROLES:
        return text.lower()
    if _AUTOMATION_ACTOR.search(text):
        return ROLE_AGENT
    return person_role


def _instrument_named_pattern(row: Any) -> bool:
    """A memory pattern conditioned on one instrument (P6: per-subject)."""
    if not isinstance(row, (list, tuple)) or not row:
        return False
    if "instrument" in str(row[0] or "").lower():
        return True
    conditions = row[1] if len(row) > 1 else None
    try:
        decoded = json.loads(conditions) if isinstance(conditions, str) else conditions
    except (TypeError, ValueError):
        decoded = None
    return isinstance(decoded, dict) and any("instrument" in str(k).lower() for k in decoded)


def _replace_names(text: Any, names: Dict[str, str]) -> Any:
    if not isinstance(text, str) or not names:
        return text
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(name), names[name], text, flags=re.I)
    return text


#: P8 (B9 review F1): the daily summary (src/daily_summary.py) names the companies whose
#: rating changed since the last check. Those sentences are per-company ratings, so the
#: public page drops them and keeps the counts and the sector sentence.
_RATING_CHANGE_SENTENCE = re.compile(
    r"\s*(?:Upgraded|Downgraded) since last check:.*?"
    r"(?=\s+(?:Downgraded since last check:|Most-covered sector:|No actionable changes today)|\s*$)",
    re.S)
_RATING_CHANGE_MARKER = re.compile(r"(?:upgrad|downgrad)\w*\s+since\s+last\s+check", re.I)


def public_daily_summary(text: Any) -> Tuple[Any, bool]:
    """
    (the public daily summary, whether anything was removed). The per-company
    rating-change sentences are removed. If a trace of them survives, or the
    value is not text, the whole summary is withheld (fail closed).
    """
    if text is None:
        return None, False
    if not isinstance(text, str):
        return None, True
    kept = _RATING_CHANGE_SENTENCE.sub("", text).strip()
    if _RATING_CHANGE_MARKER.search(kept):
        return None, True
    return (kept or None), kept != text.strip()


def public_projection(full: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """
    The public payload from the full one: OWNER-ONLY sections and fields
    removed (absent, not emptied), instrument-named memory patterns removed,
    person names replaced by roles. Returns (payload, removed paths).
    Never mutates `full`.
    """
    data = json.loads(strict_json(full))
    removed: List[str] = []
    for key in OWNER_ONLY_SECTIONS:
        if key in data:
            del data[key]
            removed.append(key)
    for (section, field) in OWNER_ONLY_FIELDS:
        block = data.get(section)
        if isinstance(block, dict) and field in block:
            del block[field]
            removed.append(f"{section}.{field}")
    memory = data.get("memory")
    if isinstance(memory, dict) and isinstance(memory.get("top_patterns"), list):
        kept = [row for row in memory["top_patterns"] if not _instrument_named_pattern(row)]
        if len(kept) != len(memory["top_patterns"]):
            removed.append("memory.top_patterns[instrument-named]")
        memory["top_patterns"] = kept

    # P9: every person name becomes a role; the same names inside the reasons too.
    names: Dict[str, str] = {}
    for section, field, actor, _reason, person_role in PERSON_FIELDS:
        rows = (data.get(section) or {}).get(field) if isinstance(data.get(section), dict) else None
        for row in rows or []:
            if isinstance(row, list) and len(row) > actor and row[actor] not in (None, ""):
                role = public_role(row[actor], person_role)
                if str(row[actor]).strip().lower() not in _ROLES:
                    names[str(row[actor]).strip()] = role
    for section, field, actor, reason, person_role in PERSON_FIELDS:
        block = data.get(section)
        if not isinstance(block, dict) or not isinstance(block.get(field), list):
            continue
        rows = []
        for row in block[field]:
            if isinstance(row, list) and len(row) > actor:
                row = list(row)
                row[actor] = public_role(row[actor], person_role)
                if reason is not None and len(row) > reason:
                    row[reason] = _replace_names(row[reason], names)
            rows.append(row)
        if field == "by_actor":                       # merge counts that now share a role
            merged: Dict[Any, Any] = {}
            for row in rows:
                if isinstance(row, list) and len(row) >= 2 and isinstance(row[1], (int, float)):
                    merged[row[0]] = merged.get(row[0], 0) + row[1]
            rows = [[k, v] for k, v in merged.items()]
        block[field] = rows

    meta = data.setdefault("meta", {})
    if isinstance(meta, dict) and "daily_summary" in meta:           # P8 (B9 review F1)
        meta["daily_summary"], changed = public_daily_summary(meta["daily_summary"])
        if changed:
            removed.append("meta.daily_summary[rating changes]")
    meta["public_view"] = {"version": PUBLIC_VIEW_VERSION, "unpublished": removed,
                           "notice": PUBLIC_NOTICE, "roles": "names replaced by roles (P9)"}
    return data, removed


class UnprojectedPayload(ValueError):
    """M09 A9.6 (M08 review F12): a payload `public_projection` has not produced. Names keys, never values."""


def _without_view_marker(payload: Dict[str, Any]) -> Dict[str, Any]:
    out = json.loads(strict_json(payload))
    if isinstance(out.get("meta"), dict):
        out["meta"].pop("public_view", None)
    return out


def public_view_problems(data: Any) -> List[str]:
    """
    M09 A9.6 (M08 review F12): why `data` is not a `public-view-v1` payload; empty when it is.

      * the marker `meta.public_view.version` that `public_projection` writes;
      * no OWNER-ONLY section or field present;
      * projecting it again changes nothing (no owner-only content, no instrument-named memory
        pattern, no rating-change sentence, no person name left to replace).
    """
    if not isinstance(data, dict):
        return ["the payload is not an object"]
    meta = data.get("meta")
    view = meta.get("public_view") if isinstance(meta, dict) else None
    problems: List[str] = []
    if not isinstance(view, dict) or view.get("version") != PUBLIC_VIEW_VERSION:
        problems.append(f"no {PUBLIC_VIEW_VERSION} marker (meta.public_view.version)")
    present = [key for key in OWNER_ONLY_SECTIONS if key in data]
    present += [f"{section}.{field}" for (section, field) in OWNER_ONLY_FIELDS
                if isinstance(data.get(section), dict) and field in data[section]]
    if present:
        problems.append(f"owner-only content present: {', '.join(sorted(present))}")
    try:
        again, removed = public_projection(data)
        changed = bool(removed) or _without_view_marker(again) != _without_view_marker(data)
    except (TypeError, ValueError):
        changed = True
    if changed:
        problems.append(f"{PUBLIC_VIEW_VERSION} would still change this payload")
    return problems


class DashboardGenerator:
    """
    Builds the MarketLens Terminal: a single-page application (client
    routing, no server) rendering Overview / Markets / Company /
    Sectors / News / Events / Signals / Outcomes / Models, plus honest
    placeholders for Watchlist / Portfolio / Research / Features.
    """

    # ------------------------------------------------------------------
    # Phase-by-phase data collection — each method is self-contained and
    # tolerant of missing tables (an older export, or a phase that
    # hasn't run yet), same discipline as the rest of this project's
    # data-access layer.
    # ------------------------------------------------------------------

    _FLOW_STAGES = [
        ("Ingestie", "articles", "articole"),
        ("Entitati", "article_entities", "legaturi"),
        ("Evenimente", "events", "rapoarte"),
        ("Fuziune", "canonical_events", "evenimente"),
        ("Impact", "event_studies", "studii"),
        ("Cercetare", "research_observations", "observatii"),
        ("Caracteristici", "research_features", "valori"),
        ("Modele", "trained_models", "modele"),
        ("Semnale", "signals", "semnale"),
    ]

    def _collect_flow(self, conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        flow = []
        for label, table, unit in self._FLOW_STAGES:
            count = _scalar(conn, f"SELECT COUNT(*) FROM {table}") if _table_exists(conn, table) else None
            flow.append({"label": label, "count": count, "unit": unit})
        return flow

    def _collect_health(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        size_bytes = None
        try:
            page_count = _scalar(conn, "PRAGMA page_count", default=0)
            page_size = _scalar(conn, "PRAGMA page_size", default=0)
            if page_count and page_size:
                size_bytes = page_count * page_size
        except sqlite3.OperationalError:
            pass

        # TD-02b. These three aggregates now describe the CANONICAL
        # corpus (`news_articles`), which is the source of truth the
        # migration established. They fall back to the legacy table on
        # a database predating the migration -- a health page that
        # reports zero articles because a table is absent is worse than
        # one reporting the older number.
        #
        # The two corpora differ on purpose: `archive_old_articles.py`
        # prunes `articles` to 60 days and nothing prunes canonical, so
        # canonical is a superset reaching further back. Measured on
        # production 2026-09-05: 48,955 canonical vs 48,906 legacy,
        # oldest 2023-12-15 vs 2026-07-07.
        news_table = ("news_articles" if _table_exists(conn, "news_articles")
                      and _scalar(conn, "SELECT COUNT(*) FROM news_articles", default=0)
                      else "articles")
        source_column = "source_name" if news_table == "news_articles" else "source"
        total_articles = _scalar(conn, f"SELECT COUNT(*) FROM {news_table}", default=0) if _table_exists(conn, news_table) else 0
        linked_articles = _scalar(
            conn, "SELECT COUNT(DISTINCT article_id) FROM article_entities", default=0
        ) if _table_exists(conn, "article_entities") else 0
        sources = _scalar(conn, f"SELECT COUNT(DISTINCT {source_column}) FROM {news_table} WHERE {source_column} IS NOT NULL", default=0) \
            if _table_exists(conn, "articles") else 0
        latest_article = _scalar(conn, f"SELECT MAX(published_at) FROM {news_table}") if _table_exists(conn, news_table) else None
        oldest_article = _scalar(conn, f"SELECT MIN(published_at) FROM {news_table}") if _table_exists(conn, news_table) else None
        return {
            "size_bytes": size_bytes,
            "total_articles": total_articles,
            "linked_articles": linked_articles,
            "entity_coverage": (linked_articles / total_articles) if total_articles else None,
            "sources": sources,
            "latest_article": latest_article,
            "oldest_article": oldest_article,
            #: Which corpus the four numbers above describe. Named so
            #: the page can say it rather than leaving a reader to
            #: assume, and so a fallback to legacy is visible.
            "news_table": news_table,
            "legacy_articles": _scalar(conn, "SELECT COUNT(*) FROM articles",
                                       default=0) if _table_exists(conn, "articles") else 0,
        }

    def _collect_events(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        if not _table_exists(conn, "canonical_events"):
            return {"available": False}
        total = _scalar(conn, "SELECT COUNT(*) FROM canonical_events", default=0)
        corroboration = _rows(conn, """
            SELECT corroboration_state, COUNT(*) FROM canonical_events
            GROUP BY corroboration_state ORDER BY 2 DESC""")
        by_type = _rows(conn, """
            SELECT event_type, COUNT(*) FROM canonical_events
            GROUP BY event_type ORDER BY 2 DESC""")
        return {"available": True, "total": total, "corroboration": corroboration, "by_type": by_type}

    def _collect_impact(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        if not _table_exists(conn, "event_studies"):
            return {"available": False}
        total = _scalar(conn, "SELECT COUNT(*) FROM event_studies", default=0)
        quality = _rows(conn, "SELECT quality_level, COUNT(*) FROM event_studies GROUP BY quality_level ORDER BY 2 DESC")
        # M08 (A9.4): the protected windows (d20/d60) are never selected.
        by_window = _rows(conn, f"""
            SELECT window_name, COUNT(*), AVG(abnormal_return) FROM event_study_returns
            WHERE abnormal_return IS NOT NULL AND {_keep(conn, "event_study_returns")}
            GROUP BY window_name
        """) if _table_exists(conn, "event_study_returns") else []
        return {"available": True, "total": total, "quality": quality, "by_window": by_window}

    def _collect_research(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        if not _table_exists(conn, "research_observations"):
            return {"available": False}
        keep_o = _keep(conn, "research_observations")       # M08 (A9.4.1): rule v2
        total = _scalar(conn, f"SELECT COUNT(*) FROM research_observations WHERE {keep_o}", default=0)
        quality = _rows(conn, f"SELECT quality_level, COUNT(*) FROM research_observations WHERE {keep_o} "
                              "GROUP BY quality_level ORDER BY 2 DESC")
        # M08 (A9.4): the protected predictor(s) are never selected or counted.
        feature_coverage = _rows(conn, f"""
            SELECT qualified_name, COUNT(DISTINCT observation_id) FROM research_features
            WHERE source='phase8_feature_engine' AND value_json != 'null'
              AND {_keep(conn, "research_features")}
            GROUP BY qualified_name ORDER BY 2 DESC
        """) if _table_exists(conn, "research_features") else []
        total_features_attempted = _scalar(conn, f"""
            SELECT COUNT(DISTINCT qualified_name) FROM research_features WHERE source='phase8_feature_engine'
              AND {_keep(conn, "research_features")}
        """, default=0) if _table_exists(conn, "research_features") else 0
        return {"available": True, "total": total, "quality": quality,
                "feature_coverage": feature_coverage, "feature_count": total_features_attempted}

    def _collect_models(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Models, with the lifecycle status that decides whether they may
        score (Phase 18, NEW-01).

        Columns 7-11 are APPENDED to the existing seven. The page reads
        this tuple positionally, so a new column goes on the end or it
        silently relabels five others.
        """
        if not _table_exists(conn, "trained_models"):
            return {"available": False}
        # M08 (A9.4): models trained on a protected (d20/d60/anchor-v2) label and
        # their evaluations and predictions are never selected for the public page.
        models = _rows(conn, f"""
            SELECT m.model_qualified_id, m.label_name, m.train_sample_size, m.train_cluster_count,
                   e.small_sample, e.beats_all_baselines, e.metrics_json,
                   m.status, m.trained_at, e.evaluated_at,
                   m.dataset_version, m.feature_set_version
            FROM trained_models m LEFT JOIN model_evaluations e ON e.trained_model_id = m.trained_model_id
            WHERE {_keep(conn, "trained_models", "m")}
            ORDER BY m.trained_at DESC LIMIT 20
        """)
        predictions = _scalar(conn, f"SELECT COUNT(*) FROM predictions WHERE {_keep(conn, 'predictions')}",
                              default=0) if _table_exists(conn, "predictions") else 0
        active = _scalar(conn, f"""
            SELECT COUNT(*) FROM trained_models WHERE status = 'active' AND {_keep(conn, "trained_models")}
        """, default=0)
        # Promotion history is optional: the table only exists once
        # something has been promoted, and a dashboard must not require
        # it in order to render.
        promotions = _rows(conn, f"""
            SELECT trained_model_id, action, from_status, to_status,
                   approved_by, reason, promoted_at
            FROM model_promotions WHERE {_keep(conn, "model_promotions")}
            ORDER BY promoted_at DESC LIMIT 10
        """) if _table_exists(conn, "model_promotions") else []
        # M08 (A9.4.3): one verdict label per model row, from its stored evaluation.
        verdicts = [model_verdict(row[5], row[7]) for row in models]
        return {"available": True, "models": models, "predictions": predictions,
                "active": active, "promotions": promotions, "verdicts": verdicts}

    def _collect_outcomes(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Outcome intelligence (Phase 19).

        Guarded end to end: this table only exists once
        `scripts/measure_outcomes.py` has run, and a dashboard must
        render on a database where it has not. Every query goes through
        `_rows`/`_scalar`, which swallow a missing table into an empty
        result — so an absent outcome layer produces an empty workspace,
        never a broken page.
        """
        if not _table_exists(conn, "outcome_measurements"):
            return {"available": False}

        # M08 (A9.4.1): outcomes of protected signals / predictions / models and at
        # protected horizons are never selected (rule v2); every query carries it.
        keep_m = _keep(conn, "outcome_measurements")
        has_agg = _table_exists(conn, "outcome_aggregates")
        keep_agg = _keep(conn, "outcome_aggregates") if has_agg else "1=1"
        keep_a = _keep(conn, "outcome_aggregates", "a") if has_agg else "1=1"
        by_status = _rows(conn, f"""
            SELECT status, COUNT(*) FROM outcome_measurements WHERE {keep_m} GROUP BY status
        """)
        total = sum(row[1] for row in by_status) or 0
        available = dict(by_status).get("available", 0)

        verdicts = dict(_rows(conn, f"""
            SELECT direction_result, COUNT(*) FROM outcome_measurements
            WHERE status='available' AND {keep_m} GROUP BY direction_result
        """))
        hits, misses = verdicts.get("hit", 0), verdicts.get("miss", 0)

        # The decay curve, ordered by TIME rather than by string. '10d'
        # sorts before '5d' as text, and a decay chart built on string
        # order is wrong in a way that looks entirely plausible.
        decay = _rows(conn, f"""
            SELECT a.horizon, a.sample_size, a.directional_accuracy,
                   a.mean_return, a.median_return, a.mean_mfe, a.mean_mae,
                   a.small_sample, a.ci_low, a.ci_high,
                   MIN(m.horizon_value), MIN(m.horizon_unit)
            FROM outcome_aggregates a
            JOIN outcome_measurements m ON m.horizon = a.horizon
            WHERE a.cohort_kind='overall' AND a.cohort_value='all'
              AND a.subject_kind='signal' AND {keep_a}
              AND {_keep(conn, "outcome_measurements", "m")}
            GROUP BY a.horizon
        """)
        def seconds(row):
            value, unit = row[10] or 0, row[11] or "d"
            return value * {"m": 60.0, "h": 3600.0}.get(unit, 6.5 * 3600.0)
        decay = sorted(decay, key=seconds)

        cohort_for = lambda kind: _rows(conn, f"""
            SELECT cohort_value, horizon, sample_size, directional_accuracy,
                   mean_return, median_return, mean_mfe, mean_mae, small_sample
            FROM outcome_aggregates
            WHERE cohort_kind = ? AND subject_kind='signal' AND horizon='5d' AND {keep_agg}
            ORDER BY sample_size DESC LIMIT 25
        """, (kind,))

        # Model training metrics beside the realized record (section 45).
        # Kept apart deliberately: a model that scored well on a held-out
        # split and badly forward is exactly the case worth seeing.
        quality = _rows(conn, f"""
            SELECT m.trained_model_id, m.model_qualified_id, m.status,
                   e.metrics_json, e.beats_all_baselines,
                   a.sample_size, a.directional_accuracy, a.mean_return,
                   a.small_sample
            FROM trained_models m
            LEFT JOIN model_evaluations e ON e.trained_model_id = m.trained_model_id
                  AND {_keep(conn, "model_evaluations", "e")}
            LEFT JOIN outcome_aggregates a
                   ON a.cohort_kind='model' AND a.cohort_value = m.trained_model_id
                  AND a.horizon='5d' AND a.subject_kind='signal' AND {keep_a}
            WHERE {_keep(conn, "trained_models", "m")}
            ORDER BY m.trained_at DESC LIMIT 10
        """) if _table_exists(conn, "trained_models") else []

        recent = _rows(conn, f"""
            SELECT subject_id, instrument_id, horizon, expected_direction,
                   status, simple_return, mfe, mae, direction_result,
                   confidence, strength, model_status, reference_price,
                   end_price, bars_observed, information_cutoff
            FROM outcome_measurements
            WHERE subject_kind='signal' AND {keep_m}
            ORDER BY information_cutoff DESC, horizon LIMIT 60
        """)

        return {
            "available": True,
            "total": total,
            "by_status": by_status,
            "coverage": (available / total) if total else None,
            "hits": hits, "misses": misses,
            "neutrals": verdicts.get("neutral", 0),
            # None, not 0.0, when nothing was decided: "no signal was
            # right" and "nothing was measured" are different facts.
            "accuracy": (hits / (hits + misses)) if (hits + misses) else None,
            "decay": decay,
            "by_instrument": cohort_for("instrument"),
            "by_regime": cohort_for("regime"),
            "by_direction": cohort_for("direction"),
            "by_confidence": cohort_for("confidence_bucket"),
            "by_strength": cohort_for("strength_bucket"),
            "by_model_status": cohort_for("model_status"),
            "quality": quality,
            "recent": recent,
            "cohorts": _scalar(conn, f"SELECT COUNT(*) FROM outcome_aggregates WHERE {keep_agg}",
                               default=0),
            "method_version": _scalar(
                conn, f"SELECT method_version FROM outcome_measurements WHERE {keep_m} LIMIT 1",
                default=""),
            "measured_at": _scalar(
                conn, f"SELECT MAX(computed_at) FROM outcome_measurements WHERE {keep_m}"),
            "data_as_of": _scalar(
                conn, f"SELECT MAX(data_as_of) FROM outcome_measurements WHERE {keep_m}"),
        }

    def _collect_attribution(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Error attribution (Phase 20).

        Guarded throughout: the tables only exist once
        `scripts/attribute_errors.py` has run, and a dashboard must
        render on a database where it has not.

        Coverage is collected FIRST and rendered first. An error rate
        over two thirds of the record means something different from one
        over all of it, and six of the nine layers have no evidence
        source at all — so the denominator is the honest headline.
        """
        if not _table_exists(conn, "error_attributions"):
            return {"available": False}

        # ONE methodology version, never a blend. Versions coexist by
        # design (§44) — a rule change writes new rows beside the old
        # ones — so a page that did not filter would add two
        # methodologies together and report double the findings over the
        # same subjects. Newest wins, and the page says which it is.
        # Ordered by time written, then by version string. The second
        # key is not decoration: two versions written in the same second
        # would otherwise tie and the page would pick one arbitrarily,
        # which is a reproducibility bug (§65) that only shows up when
        # somebody recomputes twice quickly.
        # M08 (A9.4.1): attributions of protected subjects / models / horizons are
        # never selected (rule v2); the predicate rides on every query below.
        keep_ea = _keep(conn, "error_attributions")
        version = _scalar(conn, f"""
            SELECT method_version FROM error_attributions WHERE {keep_ea}
            ORDER BY attributed_at DESC, method_version DESC LIMIT 1
        """, default="")
        if not version:
            return {"available": False}
        v = (version,)

        # M04 (QB-121): ONE outcome method version too. Attribution rows
        # record the outcome version they diagnosed; a page that pooled
        # outcome versions would add two measurement methodologies together.
        # Newest wins (same ordering rule as the method version), the page says
        # which, and the subject kinds are reported separately as well.
        has_outcome = "outcome_method_version" in {
            row[1] for row in conn.execute("PRAGMA table_info(error_attributions)")}
        outcome_version = _scalar(conn, f"""
            SELECT COALESCE(outcome_method_version, '') FROM error_attributions
            WHERE method_version = ? AND {keep_ea}
            ORDER BY attributed_at DESC, outcome_method_version DESC LIMIT 1
        """, v, default="") if has_outcome else ""
        oc = (" AND COALESCE(outcome_method_version, '')=?" if has_outcome else "") \
            + " AND " + keep_ea
        oca = (" AND COALESCE(a.outcome_method_version, '')=?" if has_outcome else "") \
            + " AND " + _keep(conn, "error_attributions", "a")
        va = v + ((outcome_version or "",) if has_outcome else ())

        by_status = _rows(conn, f"""
            SELECT status, COUNT(*) FROM error_attributions
            WHERE method_version=?{oc} AND role='primary' AND observability='observed'
            GROUP BY 1
        """, va)
        total = sum(row[1] for row in by_status) or 0
        assessable = total - dict(by_status).get("insufficient_evidence", 0)

        primary = _rows(conn, f"""
            SELECT error_type, COUNT(*) FROM error_attributions
            WHERE method_version=?{oc} AND role='primary' AND observability='observed'
            GROUP BY 1 ORDER BY 2 DESC
        """, va)
        contributing = _rows(conn, f"""
            SELECT error_type, COUNT(*) FROM error_attributions
            WHERE method_version=?{oc} AND role='contributing' AND observability='observed'
            GROUP BY 1 ORDER BY 2 DESC
        """, va)

        cohort = lambda kind: _rows(conn, f"""
            SELECT a.trained_model_id, a.error_type, COUNT(*)
            FROM error_attributions a WHERE a.method_version=?{oca} AND a.role='primary'
              AND a.observability='observed' AND a.status != 'insufficient_evidence'
            GROUP BY 1,2 ORDER BY 3 DESC LIMIT 40
        """, va) if kind == "model" else []

        # Per model: assessed count and the leading failure mode (49, 50).
        models = _rows(conn, f"""
            SELECT trained_model_id,
                   SUM(CASE WHEN status != 'insufficient_evidence' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN error_type NOT IN ('no_error','expected_loss','unknown')
                            AND status != 'insufficient_evidence' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN error_type='prediction_error' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN error_type='magnitude_error' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN error_type='horizon_mismatch' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN error_type='timing_error' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN error_type='expected_loss' THEN 1 ELSE 0 END)
            FROM error_attributions
            WHERE method_version=?{oc} AND role='primary' AND observability='observed'
              AND trained_model_id IS NOT NULL
            GROUP BY 1 ORDER BY 2 DESC LIMIT 10
        """, va)

        by_horizon = _rows(conn, f"""
            SELECT horizon,
                   SUM(CASE WHEN status != 'insufficient_evidence' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN error_type NOT IN ('no_error','expected_loss','unknown')
                            AND status != 'insufficient_evidence' THEN 1 ELSE 0 END)
            FROM error_attributions
            WHERE method_version=?{oc} AND role='primary' AND observability='observed'
            GROUP BY 1
        """, va)

        by_signal_status = _rows(conn, f"""
            SELECT signal_status, error_type, COUNT(*)
            FROM error_attributions
            WHERE method_version=?{oc} AND role='primary' AND observability='observed'
              AND subject_kind='signal' AND signal_status IS NOT NULL
            GROUP BY 1,2 ORDER BY 3 DESC LIMIT 30
        """, va)

        # Individual cases, with their evidence (52).
        recent = _rows(conn, f"""
            SELECT a.subject_kind, a.subject_id, a.horizon, a.error_type,
                   a.confidence, a.severity, a.status, a.summary,
                   a.expected_direction, a.expected_return, a.realized_return,
                   a.instrument_id, a.model_status,
                   (SELECT COUNT(*) FROM attribution_evidence e
                     WHERE e.subject_kind=a.subject_kind AND e.subject_id=a.subject_id
                       AND e.horizon=a.horizon AND e.error_type=a.error_type
                       AND {_keep(conn, "attribution_evidence", "e")})
            FROM error_attributions a
            WHERE a.method_version=?{oca} AND a.role='primary'
              AND a.observability='observed' AND a.error_type NOT IN ('unknown')
            ORDER BY CASE a.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                     WHEN 'medium' THEN 2 WHEN 'low' THEN 3 ELSE 4 END,
                     a.subject_id LIMIT 40
        """, va)

        keep_ev = _keep(conn, "attribution_evidence")
        evidence = _rows(conn, f"""
            SELECT kind, COUNT(*) FROM attribution_evidence
            WHERE method_version=? AND {keep_ev} GROUP BY 1 ORDER BY 2 DESC
        """, v)

        review = _rows(conn, f"""
            SELECT subject_kind, subject_id, horizon, reason, candidate_types,
                   recommended_check, severity, queued_at
            FROM attribution_review_queue
            WHERE method_version=? AND state='open' AND {_keep(conn, "attribution_review_queue")}
            ORDER BY queued_at DESC LIMIT 25
        """, v) if _table_exists(conn, "attribution_review_queue") else []

        by_subject_kind = _rows(conn, f"""
            SELECT subject_kind, COUNT(*) FROM error_attributions
            WHERE method_version=?{oc} AND role='primary' AND observability='observed'
            GROUP BY 1 ORDER BY 1
        """, va)

        return {
            "available": True,
            "total": total,
            "assessable": assessable,
            "coverage": (assessable / total) if total else None,
            "by_status": by_status,
            "primary": primary,
            "contributing": contributing,
            "models": models,
            "by_horizon": by_horizon,
            "by_signal_status": by_signal_status,
            "recent": recent,
            "evidence_kinds": evidence,
            "review": review,
            "evidence_rows": _scalar(
                conn, "SELECT COUNT(*) FROM attribution_evidence "
                      f"WHERE method_version=? AND {keep_ev}", v, default=0),
            "method_version": version,
            "outcome_method_version": outcome_version,
            "by_subject_kind": by_subject_kind,
        }

    def _collect_memory(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Trading memory (Phase 21).

        Guarded throughout: the tables exist only after
        `scripts/build_memory.py` has run.

        Pinned to ONE memory version, for the reason the attribution
        page is: versions coexist by design, so an unfiltered page would
        add two methodologies together over the same experiences.
        """
        if not _table_exists(conn, "trading_experiences"):
            return {"available": False}

        # M08 (A9.4.1): experiences of protected subjects / models / horizons, and
        # patterns conditioned on a protected horizon or model, are never selected.
        keep_t = _keep(conn, "trading_experiences")
        keep_p = _keep_pattern(conn) if _table_exists(conn, "memory_patterns") else "1=1"
        version = _scalar(conn, f"""
            SELECT memory_version FROM trading_experiences WHERE {keep_t}
            ORDER BY created_at DESC, memory_version DESC LIMIT 1
        """, default="")
        if not version:
            return {"available": False}
        v = (version,)

        by_quality = _rows(conn, f"""
            SELECT quality, COUNT(*) FROM trading_experiences
            WHERE memory_version=? AND {keep_t} GROUP BY 1 ORDER BY 2 DESC
        """, v)
        by_class = _rows(conn, f"""
            SELECT experience_class, COUNT(*) FROM trading_experiences
            WHERE memory_version=? AND {keep_t} GROUP BY 1 ORDER BY 2 DESC
        """, v)
        total = sum(r[1] for r in by_quality) or 0

        # The timeline is built from `available_at` — when knowledge
        # BECAME available — not from when rows were written. Any other
        # version of this chart would be meaningless.
        timeline = _rows(conn, f"""
            SELECT substr(available_at,1,10), COUNT(*)
            FROM trading_experiences
            WHERE memory_version=? AND available_at IS NOT NULL AND {keep_t}
            GROUP BY 1 ORDER BY 1
        """, v)

        patterns_by_quality = _rows(conn, f"""
            SELECT quality, COUNT(*) FROM memory_patterns
            WHERE memory_version=? AND {keep_p} GROUP BY 1 ORDER BY 2 DESC
        """, v) if _table_exists(conn, "memory_patterns") else []
        patterns_by_confidence = _rows(conn, f"""
            SELECT confidence, COUNT(*) FROM memory_patterns
            WHERE memory_version=? AND {keep_p} GROUP BY 1 ORDER BY 2 DESC
        """, v) if _table_exists(conn, "memory_patterns") else []

        top_patterns = _rows(conn, f"""
            SELECT pattern_type, conditions_json, sample_size, hit_rate,
                   mean_return, quality, confidence, stability,
                   instrument_count, experimental_count, first_seen, last_seen
            FROM memory_patterns WHERE memory_version=? AND {keep_p}
            ORDER BY sample_size DESC LIMIT 30
        """, v) if _table_exists(conn, "memory_patterns") else []

        # Model, event and instrument memory, from the pattern families.
        family = lambda name: _rows(conn, f"""
            SELECT conditions_json, sample_size, hit_rate, mean_return,
                   quality, confidence, stability
            FROM memory_patterns WHERE memory_version=? AND pattern_type=? AND {keep_p}
            ORDER BY sample_size DESC LIMIT 15
        """, (version, name)) if _table_exists(conn, "memory_patterns") else []

        recent = _rows(conn, f"""
            SELECT experience_id, subject_kind, subject_id, horizon,
                   instrument_id, expected_direction, expected_return,
                   actual_return, direction_result, primary_error,
                   experience_class, quality, evidence_count, available_at,
                   event_type, mfe, mae
            FROM trading_experiences
            WHERE memory_version=? AND available_at IS NOT NULL AND {keep_t}
            ORDER BY available_at DESC LIMIT 40
        """, v)

        snapshots = _rows(conn, """
            SELECT as_of, experience_count, pattern_count, validated_count,
                   experimental_count, created_at
            FROM memory_snapshots WHERE memory_version=? ORDER BY as_of
        """, v) if _table_exists(conn, "memory_snapshots") else []

        return {
            "available": True,
            "memory_version": version,
            "total": total,
            "by_quality": by_quality,
            "by_class": by_class,
            "timeline": timeline,
            "patterns_total": _scalar(
                conn, f"SELECT COUNT(*) FROM memory_patterns WHERE memory_version=? AND {keep_p}",
                v, default=0),
            "patterns_by_quality": patterns_by_quality,
            "patterns_by_confidence": patterns_by_confidence,
            "top_patterns": top_patterns,
            "model_memory": family("model_horizon"),
            "event_memory": family("event_direction"),
            "instrument_memory": family("instrument_direction"),
            "regime_memory": family("regime_direction"),
            "recent": recent,
            "snapshots": snapshots,
            "evidence_rows": _scalar(
                conn, "SELECT COUNT(*) FROM memory_pattern_evidence "
                      f"WHERE memory_version=? AND {_keep(conn, 'memory_pattern_evidence')}",
                v, default=0),
            "contradictions": _scalar(
                conn, "SELECT COUNT(*) FROM memory_patterns "
                      f"WHERE memory_version=? AND quality='conflicting' AND {keep_p}",
                v, default=0),
        }

    def _collect_signals(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        if not _table_exists(conn, "signals"):
            return {"available": False}
        # M08 (A9.4.1): signals at a protected horizon or derived from a protected
        # model / prediction, and their suppressions, contributions and
        # evaluations, are never selected (rule v2).
        keep_s = _keep(conn, "signals")
        total = _scalar(conn, f"SELECT COUNT(*) FROM signals WHERE {keep_s}", default=0)
        by_status = _rows(conn, f"SELECT status, COUNT(*) FROM signals WHERE {keep_s} "
                                "GROUP BY status ORDER BY 2 DESC")
        by_direction = _rows(conn, f"""
            SELECT direction, COUNT(*) FROM signals WHERE status='active' AND {keep_s}
            GROUP BY direction ORDER BY 2 DESC
        """)
        suppression = _rows(conn, f"""
            SELECT reason, COUNT(*) FROM signal_suppressions WHERE {_keep(conn, "signal_suppressions")}
            GROUP BY reason ORDER BY 2 DESC
        """) if _table_exists(conn, "signal_suppressions") else []
        recent = _rows(conn, f"""
            SELECT signal_id, instrument_id, direction, status, strength,
                   confidence, expected_return, source_information_cutoff
            FROM signals WHERE {keep_s} ORDER BY source_information_cutoff DESC LIMIT 40
        """)

        # Company name and ticker, APPENDED at 8 and 9 -- never
        # inserted, because the page indexes this tuple positionally and
        # shifting a column would mislabel five fields silently instead
        # of failing.
        #
        # Looked up SEPARATELY rather than joined into the query above.
        # Joining made instruments/securities/companies a hard
        # dependency, and `_rows` swallows a missing table into [] — so
        # a database with signals but no registry lost every signal
        # rather than merely losing the labels. A label must never be
        # able to delete the thing it labels.
        names = {}
        for instrument_id, ticker, name in _rows(conn, """
            SELECT i.instrument_id, i.ticker, co.canonical_name
            FROM instruments i
            JOIN securities se ON se.security_id = i.security_id
            JOIN companies co ON co.company_id = se.company_id
        """):
            names[instrument_id] = (name, ticker)

        # Index 10: the status of the model that produced this signal
        # (Phase 18, NEW-01/§11/§12).
        #
        # DERIVED at read time from `trained_models.status` rather than
        # stored on the signal. Storing a snapshot would let a signal go
        # on claiming validated provenance after its model was demoted,
        # and "was this produced by a model that is approved NOW" is the
        # question a reader is actually asking before acting on it.
        #
        # Guarded separately for the same reason the name lookup is:
        # `_rows` swallows a missing table into [], so joining this into
        # the signals query would delete every signal on a database
        # without a model registry.
        model_status = {}
        for signal_id, status in _rows(conn, f"""
            SELECT c.signal_id, m.status
            FROM signal_contributions c
            JOIN trained_models m ON m.trained_model_id = c.trained_model_id
            WHERE {_keep(conn, "signal_contributions", "c")} AND {_keep(conn, "trained_models", "m")}
        """):
            # A signal with several contributions is only as validated
            # as its weakest input: one unpromoted model in the mix
            # makes the whole signal experimental.
            if signal_id not in model_status or status != "active":
                model_status[signal_id] = status
        recent = [tuple(row) + names.get(row[1], (None, None))
                  + (model_status.get(row[0]),)
                  for row in recent]
        evaluations = _rows(conn, f"""
            SELECT cohort_kind, cohort_value, horizon, sample_size, hit_rate,
                   baseline_hit_rate, beats_baseline, small_sample
            FROM signal_evaluations WHERE cohort_kind='overall' AND {_keep(conn, "signal_evaluations")}
            ORDER BY horizon
        """) if _table_exists(conn, "signal_evaluations") else []
        return {"available": True, "total": total, "by_status": by_status,
                "by_direction": by_direction, "suppression": suppression,
                "recent": recent, "evaluations": evaluations}

    def _sector_breakdown(self, conn: sqlite3.Connection) -> List[Tuple[str, int]]:
        """Companies with >=1 recommendation, grouped by sector — using the SAME
        in-process registry the rest of this module already imports (no fragile
        sys.path import, unlike this figure's earlier incarnation)."""
        if not _table_exists(conn, "recommendations"):
            return []
        from collections import Counter
        active_entities = {r[0] for r in _rows(conn, "SELECT DISTINCT entity FROM recommendations")}
        counts = Counter(sector for company, sector in COMPANY_SECTOR_MAP.items() if company in active_entities)
        return counts.most_common(20)

    def _collect_experiments(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        The Experiment Lab (Phase 22, 67, 68).

        Guarded like every collector since Phase 19: the tables exist
        only once `scripts/run_experiment.py` has run, and the dashboard
        must render on a database where it has not.

        THE HEADLINE IS THE DENOMINATOR, NOT THE PASS RATE.
        An experiment that was proposed and never run is not evidence of
        anything, and a lab whose page counts drafts alongside completed
        runs reports a body of research it has not done. So `total`,
        `completed` and `drafted` are collected separately and the page
        leads with all three.

        PASS MEANS THE PREDEFINED CRITERIA WERE MET (4). It does not
        mean profitable, it does not mean deployable, and nothing on
        this page promotes anything: the Lab is read-only over tables
        that only the CLI writes.
        """
        if not _table_exists(conn, "experiments"):
            return {"available": False}

        # ONE methodology version, exactly as Phases 20 and 21 pin
        # theirs. Versions coexist by design, so an unfiltered page
        # would add two methodologies over the same experiments. Newest
        # written wins; the version string breaks a same-second tie so
        # the choice is deterministic rather than arbitrary.
        # M08 (A9.4): protected experiments (the D20 study: id/name markers and,
        # under rule v2, definitions naming a protected label, window or
        # predictor) are never selected or counted on the public page.
        keep_e = _keep(conn, "experiments", "e")
        keep_x = _keep(conn, "experiments")
        version = _scalar(conn, f"""
            SELECT method_version FROM experiments WHERE {keep_x}
            ORDER BY created_at DESC, method_version DESC LIMIT 1
        """, default="")
        if not version:
            return {"available": False}
        v = (version,)

        by_status = _rows(conn, f"""
            SELECT status, COUNT(*) FROM experiments WHERE method_version=? AND {keep_x}
            GROUP BY 1 ORDER BY 2 DESC
        """, v)
        status_map = dict(by_status)
        total = sum(row[1] for row in by_status) or 0
        # A finished experiment does NOT sit in status 'completed': the
        # engine writes the verdict as the status, so a FAIL lands in
        # 'rejected' and a PASS in 'passed'. Counting only 'completed'
        # reported zero finished experiments on a database that had
        # run one, which understates the work done rather than
        # overstating it -- still wrong, and in a way a reader cannot
        # detect. 'completed' here means "ran to a verdict".
        completed = sum(status_map.get(s, 0) for s in
                        ("completed", "passed", "rejected", "inconclusive"))
        drafted = sum(status_map.get(s, 0) for s in
                      ("draft", "planned", "queued"))

        by_type = _rows(conn, f"""
            SELECT experiment_type, COUNT(*) FROM experiments
            WHERE method_version=? AND {keep_x} GROUP BY 1 ORDER BY 2 DESC
        """, v)
        by_source = _rows(conn, f"""
            SELECT hypothesis_source, COUNT(*) FROM experiments
            WHERE method_version=? AND {keep_x} GROUP BY 1 ORDER BY 2 DESC
        """, v)

        has_results = _table_exists(conn, "experiment_results")
        by_decision = _rows(conn, f"""
            SELECT r.decision, COUNT(*) FROM experiment_results r
            JOIN experiments e ON e.experiment_id = r.experiment_id
            WHERE e.method_version=? AND {keep_e} GROUP BY 1 ORDER BY 2 DESC
        """, v) if has_results else []
        decided = sum(row[1] for row in by_decision) or 0

        # Overfitting is the phase's central measurement, so it is a
        # first-class number rather than something buried in a detail
        # page: in-sample effect minus out-of-sample effect, per run.
        overfit = _rows(conn, f"""
            SELECT e.name, r.effect_in_sample, r.effect,
                   r.effect_in_sample - r.effect, r.decision
            FROM experiment_results r
            JOIN experiments e ON e.experiment_id = r.experiment_id
            WHERE e.method_version=? AND {keep_e} AND r.effect IS NOT NULL
              AND r.effect_in_sample IS NOT NULL
            ORDER BY 4 DESC LIMIT 12
        """, v) if has_results else []

        # An interval that includes zero is the single most common
        # reason a candidate fails, and counting it separately stops a
        # reader inferring that failures were near misses.
        spans_zero = _scalar(conn, f"""
            SELECT COUNT(*) FROM experiment_results r
            JOIN experiments e ON e.experiment_id = r.experiment_id
            WHERE e.method_version=? AND {keep_e} AND r.effect_low IS NOT NULL
              AND r.effect_high IS NOT NULL
              AND r.effect_low <= 0 AND r.effect_high >= 0
        """, v, default=0) if has_results else 0

        families = _rows(conn, f"""
            SELECT f.name, COUNT(e.experiment_id), f.core_statement
            FROM hypothesis_families f
            LEFT JOIN experiments e ON e.family_id = f.family_id AND {keep_e}
            GROUP BY f.family_id ORDER BY 2 DESC LIMIT 20
        """) if _table_exists(conn, "hypothesis_families") else []

        # How much of the record is a repeat (§41-§43). Two experiments
        # calling the same evaluator with the same parameters over the
        # same cohort measure one thing, however they are named -- and
        # naming was the only difference between three of the first
        # five proposals, which returned byte-identical results. Read
        # as three findings they would treble the apparent evidence.
        # Keyed on what is measured, never on the label.
        duplicate_comparisons = _scalar(conn, f"""
            SELECT COALESCE(SUM(n - 1), 0) FROM (
                SELECT COUNT(*) AS n FROM experiments
                WHERE method_version = ? AND {keep_x}
                GROUP BY baseline_evaluator, baseline_params_json,
                         candidate_evaluator, candidate_params_json,
                         dataset_json, metric
                HAVING COUNT(*) > 1)
        """, v, default=0)

        runs_total = _scalar(conn, f"SELECT COUNT(*) FROM experiment_runs WHERE {_keep(conn, 'experiment_runs')}",
                             default=0) if _table_exists(conn, "experiment_runs") else 0
        cache_hits = _scalar(conn, "SELECT COUNT(*) FROM experiment_runs WHERE cache_hit=1 AND "
                             + _keep(conn, "experiment_runs"),
                             default=0) if _table_exists(conn, "experiment_runs") else 0

        # The list the Lab page renders. LEFT JOIN so drafts appear
        # with empty verdicts rather than vanishing -- a proposal that
        # disappears until it is run is how a backlog becomes invisible.
        listing = _rows(conn, f"""
            SELECT e.experiment_id, e.name, e.experiment_type, e.status,
                   e.statement, e.mechanism, e.hypothesis_source,
                   e.created_at, e.family_id, e.source_reference,
                   r.decision, r.effect, r.effect_in_sample,
                   r.effect_low, r.effect_high,
                   r.baseline_oos_json, r.candidate_oos_json,
                   r.robust_slices, r.robust_slices_passing,
                   r.economically_significant, r.family_experiment_count,
                   e.baseline_name, e.candidate_name, e.changed_variables_json,
                   r.reasons_json, r.limitations_json, e.fingerprint,
                   e.metric, e.expected_effect, e.criteria_json,
                   r.sensitivity_json, r.complexity_ratio
            FROM experiments e
            LEFT JOIN experiment_results r ON r.experiment_id = e.experiment_id
            WHERE e.method_version=? AND {keep_e}
            ORDER BY e.created_at DESC LIMIT 120
        """, v) if has_results else _rows(conn, f"""
            SELECT e.experiment_id, e.name, e.experiment_type, e.status,
                   e.statement, e.mechanism, e.hypothesis_source,
                   e.created_at, e.family_id, e.source_reference,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL,
                   e.baseline_name, e.candidate_name, e.changed_variables_json,
                   NULL, NULL, e.fingerprint, e.metric, e.expected_effect,
                   e.criteria_json, NULL, NULL
            FROM experiments e WHERE e.method_version=? AND {keep_e}
            ORDER BY e.created_at DESC LIMIT 120
        """, v)

        return {
            "available": True,
            "method_version": version,
            "total": total,
            "completed": completed,
            "drafted": drafted,
            "running": status_map.get("running", 0),
            "failed_runs": status_map.get("failed", 0),
            "by_status": by_status,
            "by_type": by_type,
            "by_source": by_source,
            "by_decision": by_decision,
            "decided": decided,
            "passed": dict(by_decision).get("pass", 0),
            "failed": dict(by_decision).get("fail", 0),
            "inconclusive": dict(by_decision).get("inconclusive", 0),
            "spans_zero": spans_zero,
            "duplicate_comparisons": duplicate_comparisons,
            "overfit": overfit,
            "families": families,
            "runs_total": runs_total,
            "cache_hits": cache_hits,
            "listing": listing,
        }

    def _collect_research_lab(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        The Autonomous Research Lab (Phase 23, §78, §79, §80).

        Guarded like every collector since Phase 19: the tables exist
        only once `scripts/run_research.py` has run.

        THE HEADLINE IS THE REFUSALS, NOT THE FINDINGS.
        A research programme is described by what it declined to test
        and what it failed to show, far more than by its successes. So
        the page leads with the triage breakdown (seven of eight states
        are a "no"), the blind spots, and the count of conclusions that
        are not SUPPORTED — and only then the promising candidates.

        Nothing here can change anything. The Lab is read-only over
        tables only the CLI writes, and the dashboard is a static file
        with no server behind it.
        """
        if not _table_exists(conn, "autoresearch_questions"):
            return {"available": False}

        # Availability is decided by questions OR conclusions, not by
        # questions alone. A database holding findings but no stored
        # questions would otherwise report the whole Lab as absent and
        # silently hide real research -- the opposite of what an
        # availability guard is for.
        # M08 (A9.4.1): research rows linked to a protected experiment, model or
        # horizon are never selected (rule v2); every query below carries it.
        keep_q = _keep(conn, "autoresearch_questions")
        keep_c = _keep(conn, "autoresearch_conclusions") \
            if _table_exists(conn, "autoresearch_conclusions") else "1=1"
        keep_h = _keep(conn, "autoresearch_hypotheses") \
            if _table_exists(conn, "autoresearch_hypotheses") else "1=1"
        version = _scalar(conn, f"""
            SELECT method_version FROM autoresearch_questions WHERE {keep_q}
            ORDER BY created_at DESC, method_version DESC LIMIT 1
        """, default="")
        if not version and _table_exists(conn, "autoresearch_conclusions"):
            version = _scalar(conn, f"""
                SELECT method_version FROM autoresearch_conclusions WHERE {keep_c}
                ORDER BY concluded_at DESC, method_version DESC LIMIT 1
            """, default="")
        if not version:
            return {"available": False}
        v = (version,)

        by_triage = _rows(conn, f"""
            SELECT triage, COUNT(*) FROM autoresearch_questions
            WHERE method_version=? AND {keep_q} GROUP BY 1 ORDER BY 2 DESC
        """, v)
        triage_map = dict(by_triage)
        questions_total = sum(row[1] for row in by_triage) or 0

        by_conclusion = _rows(conn, f"""
            SELECT conclusion, COUNT(*) FROM autoresearch_conclusions
            WHERE method_version=? AND {keep_c} GROUP BY 1 ORDER BY 2 DESC
        """, v) if _table_exists(conn, "autoresearch_conclusions") else []
        conclusions_total = sum(row[1] for row in by_conclusion) or 0
        supported = dict(by_conclusion).get("supported", 0)

        by_confidence = _rows(conn, f"""
            SELECT confidence, COUNT(*) FROM autoresearch_conclusions
            WHERE method_version=? AND {keep_c} GROUP BY 1 ORDER BY 2 DESC
        """, v) if _table_exists(conn, "autoresearch_conclusions") else []

        conclusions = _rows(conn, f"""
            SELECT c.conclusion_id, h.statement, c.conclusion, c.confidence,
                   c.effect, c.effect_in_sample, c.effect_low, c.effect_high,
                   c.sample_size, c.promising, c.warnings_json,
                   c.reasons_json, c.limitations_json, c.experiment_id,
                   h.mechanism, h.family_name, c.family_experiment_count,
                   c.hypothesis_id, h.evaluator, h.source, h.source_reference,
                   q.question, q.title, c.concluded_at
            FROM autoresearch_conclusions c
            LEFT JOIN autoresearch_hypotheses h
                   ON h.hypothesis_id = c.hypothesis_id
                  AND {_keep(conn, "autoresearch_hypotheses", "h")}
            LEFT JOIN autoresearch_questions q
                   ON q.question_id = c.question_id
                  AND {_keep(conn, "autoresearch_questions", "q")}
            WHERE c.method_version=? AND {_keep(conn, "autoresearch_conclusions", "c")}
            ORDER BY c.concluded_at DESC LIMIT 60
        """, v) if _table_exists(conn, "autoresearch_conclusions") else []

        # The refused questions, with their reasons. This is the part a
        # reader most needs and would never think to ask for.
        refused = _rows(conn, f"""
            SELECT triage, question, triage_reason, priority, sample_size
            FROM autoresearch_questions
            WHERE method_version=? AND triage NOT IN ('testable','researching') AND {keep_q}
            ORDER BY priority DESC LIMIT 40
        """, v)

        candidates = _rows(conn, f"""
            SELECT candidate_id, name, status, effect, base_version,
                   review_reason, requires_review, created_at
            FROM autoresearch_candidates
            WHERE method_version=? AND {_keep(conn, "autoresearch_candidates")}
            ORDER BY created_at DESC LIMIT 20
        """, v) if _table_exists(conn, "autoresearch_candidates") else []

        families = _rows(conn, f"""
            SELECT f.family_id, f.status, f.experiments, f.supported,
                   f.rejected, f.inconclusive, f.best_effect, f.median_effect,
                   f.reason,
                   (SELECT family_name FROM autoresearch_hypotheses h
                     WHERE h.family_id = f.family_id
                       AND {_keep(conn, "autoresearch_hypotheses", "h")} LIMIT 1)
            FROM autoresearch_family_state f WHERE {_keep(conn, "autoresearch_family_state", "f")}
            ORDER BY f.experiments DESC LIMIT 30
        """) if _table_exists(conn, "autoresearch_family_state") else []

        snooping = _rows(conn, f"""
            SELECT window_key, COUNT(*), COUNT(DISTINCT hypothesis_id)
            FROM autoresearch_window_usage WHERE {_keep(conn, "autoresearch_window_usage")}
            GROUP BY 1 ORDER BY 2 DESC LIMIT 10
        """) if _table_exists(conn, "autoresearch_window_usage") else []

        # M08 (A9.4): `autoresearch_protected_windows` is protected by name
        # (`protected_content.protected_table`): its rows are never collected for
        # the public page. The key stays (empty) so the page renders unchanged.
        protected: List[tuple] = []

        cycles = _rows(conn, f"""
            SELECT cycle_id, trigger, actor, observations_made,
                   questions_raised, hypotheses_formed, conclusions_drawn,
                   candidates_proposed, duplicates_skipped,
                   termination_reason, runtime_seconds, started_at
            FROM autoresearch_cycles WHERE {_keep(conn, "autoresearch_cycles")}
            ORDER BY started_at DESC LIMIT 12
        """) if _table_exists(conn, "autoresearch_cycles") else []

        by_actor = _rows(conn, f"""
            SELECT actor, COUNT(*) FROM autoresearch_audit WHERE {_keep(conn, "autoresearch_audit")} GROUP BY 1
        """) if _table_exists(conn, "autoresearch_audit") else []

        queue_states = _rows(conn, f"""
            SELECT state, COUNT(*) FROM autoresearch_queue WHERE {_keep(conn, "autoresearch_queue")} GROUP BY 1
        """) if _table_exists(conn, "autoresearch_queue") else []

        observations_total = _scalar(
            conn, "SELECT COUNT(*) FROM autoresearch_observations "
                  f"WHERE {_keep(conn, 'autoresearch_observations')}",
            default=0) if _table_exists(conn, "autoresearch_observations") else 0

        hypotheses_total = _scalar(
            conn, "SELECT COUNT(*) FROM autoresearch_hypotheses "
                  f"WHERE method_version=? AND {keep_h}", v,
            default=0) if _table_exists(conn, "autoresearch_hypotheses") else 0
        distinct_claims = _scalar(
            conn, "SELECT COUNT(DISTINCT claim_fingerprint) "
                  f"FROM autoresearch_hypotheses WHERE method_version=? AND {keep_h}", v,
            default=0) if _table_exists(conn, "autoresearch_hypotheses") else 0

        return {
            "available": True,
            "method_version": version,
            "observations": observations_total,
            "questions_total": questions_total,
            "by_triage": by_triage,
            "testable": triage_map.get("testable", 0),
            "refused_total": questions_total - triage_map.get("testable", 0),
            "refused": refused,
            "hypotheses": hypotheses_total,
            "distinct_claims": distinct_claims,
            "repeated_claims": max(0, hypotheses_total - distinct_claims),
            "conclusions_total": conclusions_total,
            "supported": supported,
            "not_supported": conclusions_total - supported,
            "by_conclusion": by_conclusion,
            "by_confidence": by_confidence,
            "conclusions": conclusions,
            "candidates": candidates,
            "families": families,
            "snooping": snooping,
            "protected": protected,
            "cycles": cycles,
            "by_actor": by_actor,
            "queue_states": queue_states,
        }

    def _collect_challengers(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        The Challenger Lab (Phase 24, §62, §63, §64).

        Guarded like every collector since Phase 19: the tables exist
        only once `scripts/run_challenger.py` has run.

        THE PAGE MUST NOT BE ABLE TO SHOW ONLY THE WINNERS.
        `rejected` and `not_superior` are collected beside `superior`,
        and the listing includes every status. A challenger record
        filtered to its winners is not a record -- and on a comparison
        page that failure mode is worse than elsewhere, because the
        whole point is the fairness of the comparison.

        There is no overall score anywhere in this payload. The
        scorecard travels as six named dimensions (§37); collapsing it
        into one number is exactly what a sortable column would invite.
        """
        if not _table_exists(conn, "challengers"):
            return {"available": False}

        # M08 (A9.4.1): challengers linked to a protected experiment, and every
        # row linked to such a challenger, are never selected (rule v2).
        keep_ch = _keep(conn, "challengers", "c")
        version = _scalar(conn, f"""
            SELECT method_version FROM challengers WHERE {_keep(conn, "challengers")}
            ORDER BY created_at DESC, method_version DESC LIMIT 1
        """, default="")
        if not version:
            return {"available": False}
        v = (version,)

        by_status = _rows(conn, f"""
            SELECT status, COUNT(*) FROM (
                SELECT c.challenger_id, c.status FROM challengers c
                WHERE c.method_version = ? AND {keep_ch}
                  AND c.version = (SELECT MAX(x.version) FROM challengers x
                                   WHERE x.challenger_id = c.challenger_id)
            ) GROUP BY status ORDER BY 2 DESC
        """, v)
        status_map = dict(by_status)
        total = sum(row[1] for row in by_status) or 0

        by_decision = _rows(conn, f"""
            SELECT decision, COUNT(*) FROM challenger_results
            WHERE method_version = ? AND {_keep(conn, "challenger_results")}
              AND {_not_protected_challenger(conn, "challenger_id")}
            GROUP BY 1 ORDER BY 2 DESC
        """, v) if _table_exists(conn, "challenger_results") else []
        decided = sum(row[1] for row in by_decision) or 0
        superior = dict(by_decision).get("superior", 0)

        listing = _rows(conn, f"""
            SELECT c.challenger_id, c.version, c.name, c.status,
                   c.baseline_name, c.baseline_version, c.change_summary,
                   c.candidate_id, c.hypothesis_id, c.experiment_id,
                   c.conclusion_id, c.family_id, c.experimental_basis,
                   c.dataset_cutoff, c.created_at,
                   r.decision, r.effect, r.effect_in_sample, r.effect_low,
                   r.effect_high, r.complexity_ratio, r.robust_slices,
                   r.robust_favourable, r.walk_forward_folds,
                   r.walk_forward_favourable, r.scorecard_json,
                   r.slices_json, r.reasons_json, r.limitations_json,
                   r.warnings_json, r.family_challenger_count,
                   r.window_reuse_count, r.baseline_oos_json,
                   r.challenger_oos_json, r.sensitivity_json, r.run_id
            FROM challengers c
            LEFT JOIN challenger_results r
                   ON r.challenger_id = c.challenger_id
                  AND r.challenger_version = c.version
                  AND {_keep(conn, "challenger_results", "r")}
            WHERE c.method_version = ? AND {keep_ch}
              AND {_not_protected_challenger(conn, "c.challenger_id")}
              AND c.version = (SELECT MAX(x.version) FROM challengers x
                               WHERE x.challenger_id = c.challenger_id)
            ORDER BY c.created_at DESC LIMIT 60
        """, v)

        reviews = _rows(conn, f"""
            SELECT challenger_id, challenger_version, outcome, reviewer,
                   reason, reviewed_at
            FROM challenger_reviews
            WHERE {_keep(conn, "challenger_reviews")} AND {_not_protected_challenger(conn, "challenger_id")}
            ORDER BY reviewed_at DESC LIMIT 40
        """) if _table_exists(conn, "challenger_reviews") else []

        queue_states = _rows(conn, f"""
            SELECT state, COUNT(*) FROM challenger_queue WHERE {_keep(conn, "challenger_queue")} GROUP BY 1
        """) if _table_exists(conn, "challenger_queue") else []

        candidates = _rows(conn, f"""
            SELECT n.candidate_id, n.name, n.status, n.effect,
                   (SELECT COUNT(*) FROM challengers c
                     WHERE c.candidate_id = n.candidate_id AND {keep_ch})
            FROM autoresearch_candidates n WHERE {_keep(conn, "autoresearch_candidates", "n")}
            ORDER BY n.created_at DESC LIMIT 20
        """) if _table_exists(conn, "autoresearch_candidates") else []

        keep_runs = _keep(conn, "challenger_runs") if _table_exists(conn, "challenger_runs") else "1=1"
        runs_total = _scalar(conn, f"SELECT COUNT(*) FROM challenger_runs WHERE {keep_runs}",
                             default=0) if _table_exists(conn, "challenger_runs") else 0
        cache_hits = _scalar(conn,
                             f"SELECT COUNT(*) FROM challenger_runs WHERE cache_hit=1 AND {keep_runs}",
                             default=0) if _table_exists(conn, "challenger_runs") else 0

        return {
            "available": True,
            "method_version": version,
            "total": total,
            "by_status": by_status,
            "paper_candidates": status_map.get("paper_candidate", 0),
            "rejected": status_map.get("rejected", 0),
            "requires_review": status_map.get("requires_review", 0),
            "by_decision": by_decision,
            "decided": decided,
            "superior": superior,
            "not_superior": decided - superior,
            "listing": listing,
            "reviews": reviews,
            "queue_states": queue_states,
            "candidates": candidates,
            "runs_total": runs_total,
            "cache_hits": cache_hits,
        }

    def _collect_legacy(self, conn: sqlite3.Connection, watchlist: Optional[List[str]]) -> Dict[str, Any]:
        if not _table_exists(conn, "recommendations"):
            return {"available": False}

        total_recs = _scalar(conn, "SELECT COUNT(*) FROM recommendations", default=0)
        by_rec = _rows(conn, "SELECT recommendation, COUNT(*) FROM recommendations GROUP BY recommendation ORDER BY 2 DESC")
        checked = _scalar(conn, "SELECT COUNT(*) FROM recommendations WHERE was_correct IS NOT NULL", default=0)
        correct = _scalar(conn, "SELECT COUNT(*) FROM recommendations WHERE was_correct = 1", default=0)

        recent = _rows(conn, """
            SELECT entity, ticker, recommendation, confidence_score, time_horizon,
                   generated_at, was_correct
            FROM recommendations ORDER BY generated_at DESC LIMIT 40
        """)

        verified = _rows(conn, """
            SELECT entity, was_correct FROM recommendations r
            WHERE was_correct IS NOT NULL
              AND generated_at = (
                  SELECT MAX(generated_at) FROM recommendations r2
                  WHERE r2.entity = r.entity AND r2.was_correct IS NOT NULL
              )
            ORDER BY entity
        """)
        verified_correct = sum(1 for _, w in verified if w)

        checked_rows = _rows(conn, """
            SELECT checked_at, was_correct FROM recommendations
            WHERE was_correct IS NOT NULL AND checked_at IS NOT NULL
            ORDER BY checked_at ASC
        """)
        daily_accuracy: Dict[str, Tuple[int, int]] = {}
        running_correct, running_total = 0, 0
        for checked_at, was_correct in checked_rows:
            running_total += 1
            running_correct += int(bool(was_correct))
            day = str(checked_at)[:10]
            daily_accuracy[day] = (running_correct, running_total)
        accuracy_trend = [(day, c / t) for day, (c, t) in sorted(daily_accuracy.items())][-30:]

        calibration_rows = _rows(conn, """
            SELECT confidence_score, was_correct FROM recommendations
            WHERE was_correct IS NOT NULL AND confidence_score IS NOT NULL AND confidence_score >= 0.5
        """)
        buckets: Dict[float, List[int]] = {}
        for confidence, was_correct in calibration_rows:
            bucket = round((confidence // 0.1) * 0.1, 2)
            buckets.setdefault(bucket, []).append(int(bool(was_correct)))
        calibration = [(f"{b:.1f}-{b+0.1:.1f}", len(v), sum(v) / len(v))
                       for b, v in sorted(buckets.items())]

        portfolio_history = _rows(conn, """
            SELECT recorded_at, total_invested, total_final_value, total_return_pct, trades_simulated
            FROM portfolio_snapshots ORDER BY recorded_at DESC LIMIT 20
        """) if _table_exists(conn, "portfolio_snapshots") else []

        return {
            "available": True, "total_recs": total_recs, "by_rec": by_rec,
            "checked": checked, "correct": correct,
            "accuracy": (correct / checked) if checked else None,
            "recent": recent, "verified_count": len(verified), "verified_correct": verified_correct,
            "accuracy_trend": accuracy_trend, "calibration": calibration,
            "portfolio_history": portfolio_history,
            "sector_breakdown": self._sector_breakdown(conn),
            "watchlist": watchlist or [],
        }

    def _collect_portfolio(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Phase 11: declared portfolios, their state, and the latest risk
        decision for each.

        The state is computed LIVE at page-build time rather than read
        from a stored snapshot. That is deliberate: it uses only the
        cached candles (no network), so it is cheap and reproducible,
        and it means the page reflects the portfolio as it stands now
        instead of whenever someone last ran the evaluator by hand.

        Anchored at wall-clock now, which is honest rather than
        convenient: if the newest candle is four days old, the page
        says the prices are stale instead of quietly anchoring itself
        to the last date that happened to have data.
        """
        if not _table_exists(conn, "portfolios"):
            return {"available": False,
                    "reason": "Phase 11 tables are not present in this database"}

        rows = _rows(conn, """
            SELECT portfolio_id, name, base_currency, cash, kind
            FROM portfolios ORDER BY portfolio_id
        """)
        if not rows:
            return {"available": True, "portfolios": [], "detail": {}}

        try:
            from src.portfolio.service import PortfolioService
            from src.domain.portfolio_models import ExposureDimension
        except ImportError:
            # The package is unreachable (e.g. generated from a context
            # where only src/ is importable). Listing what exists is
            # still better than claiming there is nothing.
            return {"available": True, "reason": "risk engine not importable here",
                    "portfolios": [{"id": r[0], "name": r[1], "currency": r[2],
                                    "cash": r[3], "kind": r[4]} for r in rows],
                    "detail": {}}

        service = PortfolioService(conn)
        as_of = datetime.now(timezone.utc)

        portfolios: List[Dict[str, Any]] = []
        detail: Dict[str, Any] = {}

        for portfolio_id, name, currency, cash, kind in rows:
            try:
                result = service.evaluate(portfolio_id, as_of, persist=False)
            except Exception as exc:      # noqa: BLE001 — one bad book must not blank the page
                portfolios.append({"id": portfolio_id, "name": name,
                                   "currency": currency, "cash": cash, "kind": kind,
                                   "positions": None, "error": str(exc)})
                continue

            snapshot, metrics, decision = result.snapshot, result.metrics, result.decision

            exposures = {}
            for dimension, breakdown in service.exposures.all_breakdowns(snapshot).items():
                exposures[dimension.value] = {
                    "buckets": [{"key": b.key, "label": b.label, "exposure": b.exposure,
                                 "weight": b.weight, "count": b.position_count,
                                 "long": b.long_exposure, "short": b.short_exposure}
                                for b in breakdown.buckets],
                    "unclassified": breakdown.unclassified_exposure,
                    "unclassified_count": breakdown.unclassified_count,
                }

            positions = [{
                "instrument_id": v.position.instrument_id,
                "quantity": v.position.quantity,
                "entry": v.position.average_entry_price,
                "price": v.price,
                "market_value": v.market_value,
                "exposure": v.exposure,
                "weight": snapshot.weight_of(v.position.instrument_id),
                "unrealized": v.unrealized_pnl,
                "status": v.status.value,
                "age_days": v.price_age_days,
                "currency": v.position.currency,
            } for v in snapshot.valuations] + [{
                "instrument_id": v.position.instrument_id,
                "quantity": v.position.quantity,
                "entry": v.position.average_entry_price,
                "price": None, "market_value": None, "exposure": None,
                "weight": None, "unrealized": None,
                "status": v.status.value, "age_days": None,
                "currency": v.position.currency,
            } for v in snapshot.unvalued_positions]

            portfolios.append({
                "id": portfolio_id, "name": name, "currency": currency,
                "cash": cash, "kind": kind, "positions": len(positions),
                "equity": snapshot.equity, "state": decision.state.value,
            })

            detail[portfolio_id] = {
                "snapshot": {
                    "as_of": snapshot.as_of, "equity": snapshot.equity,
                    "cash": snapshot.cash, "gross": snapshot.gross_exposure,
                    "net": snapshot.net_exposure, "long": snapshot.long_exposure,
                    "short": snapshot.short_exposure, "leverage": snapshot.leverage,
                    "unrealized": snapshot.unrealized_pnl,
                    "realized": snapshot.realized_pnl,
                    "complete": snapshot.is_complete,
                    "stale": snapshot.has_stale_prices,
                    "multi_currency": snapshot.is_multi_currency,
                    "currency": snapshot.base_currency,
                    "unvalued": [v.position.instrument_id
                                 for v in snapshot.unvalued_positions],
                },
                "positions": positions,
                "exposures": exposures,
                "metrics": {
                    "volatility": metrics.volatility.value,
                    "volatility_obs": metrics.volatility.observations,
                    "volatility_note": metrics.volatility.note,
                    "volatility_insufficient": metrics.volatility.insufficient_data,
                    "volatility_method": metrics.volatility.method,
                    "var": metrics.value_at_risk.value,
                    "var_confidence": metrics.value_at_risk.confidence_level,
                    "es": metrics.value_at_risk.expected_shortfall,
                    "var_insufficient": metrics.value_at_risk.insufficient_data,
                    "var_note": metrics.value_at_risk.note,
                    "max_drawdown": metrics.drawdown.max_drawdown,
                    "current_drawdown": metrics.drawdown.current_drawdown,
                    "drawdown_insufficient": metrics.drawdown.insufficient_data,
                    "hhi": metrics.concentration.hhi,
                    "effective_positions": metrics.concentration.effective_positions,
                    "invested_weight": metrics.concentration.invested_weight,
                    "largest_weight": metrics.concentration.largest_weight,
                    "largest_instrument": metrics.concentration.largest_instrument_id,
                    "top_5": metrics.concentration.top_5_weight,
                    "avg_correlation": metrics.correlation.average_correlation,
                    "max_correlation": metrics.correlation.max_correlation,
                    "correlated_pairs": metrics.correlation.highly_correlated_pairs,
                    "correlation_pairs": metrics.correlation.computed_pairs,
                    "correlation_thin": metrics.correlation.insufficient_pairs,
                    "unavailable": metrics.unavailable,
                },
                "decision": {
                    "id": decision.decision_id,
                    "state": decision.state.value,
                    "summary": decision.summary,
                    "reasons": decision.reasons,
                    "evaluated": decision.evaluated_scopes,
                    "skipped": decision.skipped_scopes,
                    "engine_version": decision.provenance.risk_engine_version,
                    "constraint_version": decision.provenance.constraint_set_version,
                    "violations": [{
                        "constraint_id": v.constraint_id, "scope": v.scope.value,
                        "severity": v.severity.value, "message": v.message,
                        "observed": v.observed_value, "current": v.current_value,
                        "limit": v.limit_value, "applies_to": v.applies_to,
                        "remediated": v.remediated,
                    } for v in decision.violations],
                },
                "intents": len(result.intents),
            }

        return {"available": True, "portfolios": portfolios, "detail": detail}

    def _collect_backtests(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Phase 12: stored backtest runs and their results.

        Reads only what a run PERSISTED. Unlike the portfolio page,
        nothing is recomputed live — a backtest is an expensive,
        deliberate experiment, and silently re-running one on every
        page build would be both slow and misleading about when it
        happened.
        """
        if not _table_exists(conn, "backtest_runs"):
            return {"available": False,
                    "reason": "Phase 12 tables are not present in this database"}

        rows = _rows(conn, """
            SELECT run_id, backtest_id, status, period_start, period_end,
                   initial_capital, execution_timing, cost_model_version,
                   slippage_method, config_fingerprint, started_at,
                   observations_processed, duration_seconds, quality_json,
                   constraint_set_version, code_version
            FROM backtest_runs ORDER BY started_at DESC LIMIT 25
        """)
        if not rows:
            return {"available": True, "runs": [], "detail": {}}

        runs: List[Dict[str, Any]] = []
        detail: Dict[str, Any] = {}

        for (run_id, backtest_id, status, start, end, capital, timing,
             cost_version, slippage_method, fingerprint, started_at,
             observations, duration, quality_json, constraints,
             code_version) in rows:
            try:
                quality = json.loads(quality_json) if quality_json else {}
            except (ValueError, TypeError):
                quality = {}

            metrics: Dict[str, Any] = {}
            unavailable: Dict[str, Any] = {}
            for metric, value, reason in _rows(conn,
                    "SELECT metric, value, unavailable_reason FROM backtest_metrics "
                    "WHERE run_id = ?", (run_id,)):
                if metric.startswith("unavailable::"):
                    unavailable[metric.split("::", 1)[1]] = reason
                else:
                    metrics[metric] = value

            runs.append({
                "run_id": run_id, "backtest_id": backtest_id, "status": status,
                "period": [start, end], "capital": capital, "timing": timing,
                "cost_version": cost_version, "slippage_method": slippage_method,
                "fingerprint": fingerprint, "started_at": started_at,
                "observations": observations, "duration": duration,
                "quality_score": quality.get("score"),
                "total_return": metrics.get("total_return"),
                "sharpe": metrics.get("sharpe"),
                "max_drawdown": metrics.get("max_drawdown"),
                "trades": metrics.get("total_trades"),
            })

            detail[run_id] = {
                "metrics": metrics,
                "unavailable": unavailable,
                "quality": quality,
                "constraints": constraints,
                "code_version": code_version,
                "equity": [{"t": r[0], "e": r[1], "b": r[2], "d": r[3]}
                           for r in _rows(conn,
                               "SELECT timestamp, equity, benchmark_value, drawdown "
                               "FROM backtest_equity WHERE run_id = ? "
                               "ORDER BY timestamp ASC", (run_id,))],
                "trades": [{
                    "instrument_id": r[0], "side": r[1], "quantity": r[2],
                    "entry_price": r[3], "exit_price": r[4], "entry_at": r[5],
                    "exit_at": r[6], "net_pnl": r[7], "costs": r[8],
                    "holding_days": r[9], "exit_reason": r[10],
                } for r in _rows(conn, """
                    SELECT instrument_id, side, quantity, entry_price, exit_price,
                           entry_at, exit_at, net_pnl, costs, holding_days,
                           exit_reason
                    FROM backtest_trades WHERE run_id = ?
                    ORDER BY exit_at DESC LIMIT 60
                """, (run_id,))],
                "attribution": [{
                    "dimension": r[0], "key": r[1], "label": r[2],
                    "trades": r[3], "wins": r[4], "net_pnl": r[5],
                } for r in _rows(conn, """
                    SELECT dimension, bucket_key, label, trades, wins, net_pnl
                    FROM backtest_attribution WHERE run_id = ?
                    ORDER BY dimension, net_pnl DESC
                """, (run_id,))],
                "warnings": [{"code": r[0], "message": r[1], "detail": r[2]}
                             for r in _rows(conn,
                                 "SELECT code, message, detail FROM backtest_warnings "
                                 "WHERE run_id = ? ORDER BY code", (run_id,))],
                "orders": _scalar(conn,
                    "SELECT COUNT(*) FROM simulated_orders WHERE run_id = ? "
                    f"AND {_keep(conn, 'simulated_orders')}",
                    (run_id,), default=0),
                "rejected_orders": _scalar(conn,
                    "SELECT COUNT(*) FROM simulated_orders WHERE run_id = ? "
                    f"AND state = 'rejected' AND {_keep(conn, 'simulated_orders')}",
                    (run_id,), default=0),
                "risk_events": [{"kind": r[0], "at": r[1], "reason": r[2]}
                                for r in _rows(conn, """
                    SELECT kind, occurred_at, reason FROM backtest_risk_events
                    WHERE run_id = ? ORDER BY seq ASC LIMIT 40
                """, (run_id,))],
                "config": self._backtest_config(conn, run_id),
            }

        return {"available": True, "runs": runs, "detail": detail}

    def _collect_execution(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Phase 14: brokers, accounts, orders and the execution boundary.

        Every broker is listed, including the ones with no adapter, and
        each carries `implemented` plus the reason. A venue hidden
        because it is not built yet is worse than one shown as absent —
        the reader would have to guess whether it exists.

        No connection is ever displayed as live, because none is. The
        workspace states that the phase has no real-money path rather
        than leaving it to be inferred from an empty table.
        """
        if not _table_exists(conn, "execution_orders"):
            return {"available": False, "live_execution": False,
                    "reason": "Phase 14 tables are not present in this database"}

        brokers = [{
            "broker_id": r[0], "name": r[1], "environment": r[2],
            "adapter": r[3], "enabled": bool(r[4]), "implemented": bool(r[5]),
        } for r in _rows(conn, """
            SELECT broker_id, name, environment, adapter, enabled, implemented
            FROM brokers ORDER BY implemented DESC, broker_id
        """)]

        capabilities: Dict[str, Any] = {}
        for broker_id, raw, notes in _rows(conn,
                "SELECT broker_id, capability_json, notes FROM broker_capability"):
            try:
                capabilities[broker_id] = json.loads(raw) if raw else {}
            except (ValueError, TypeError):
                capabilities[broker_id] = {}
            capabilities[broker_id]["notes"] = notes or ""

        accounts = [{
            "account_id": r[0], "broker_id": r[1], "name": r[2],
            "environment": r[3], "base_currency": r[4], "enabled": bool(r[5]),
            "position_accounting": r[6],
        } for r in _rows(conn, """
            SELECT account_id, broker_id, name, environment, base_currency,
                   enabled, position_accounting
            FROM broker_accounts ORDER BY broker_id, account_id
        """)]

        # M08 (A9.4.1): orders of protected signals / predictions are never
        # selected or counted (rule v2).
        keep_eo = _keep(conn, "execution_orders")
        orders = [{
            "order_id": r[0], "broker_id": r[1], "account_id": r[2],
            "instrument_id": r[3], "side": r[4], "quantity": r[5],
            "order_type": r[6], "state": r[7], "filled": r[8],
            "average_price": r[9], "reject_code": r[10],
            "reject_detail": r[11], "broker_order_id": r[12],
            "client_order_id": r[13], "correlation_id": r[14],
            "signal_id": r[15], "strategy_id": r[16], "policy": r[17],
            "environment": r[18], "intent_at": r[19],
            "decision_price": r[20], "commission": r[21],
        } for r in _rows(conn, f"""
            SELECT order_id, broker_id, account_id, instrument_id, side,
                   quantity, order_type, state, filled_quantity,
                   average_fill_price, reject_code, reject_detail,
                   broker_order_id, client_order_id, correlation_id, signal_id,
                   strategy_id, execution_policy, environment, intent_at,
                   decision_price, commission
            FROM execution_orders WHERE {keep_eo}
            ORDER BY COALESCE(intent_at, '') DESC LIMIT 60
        """)]

        by_state = {r[0]: r[1] for r in _rows(conn,
            f"SELECT state, COUNT(*) FROM execution_orders WHERE {keep_eo} GROUP BY state")}
        rejections = [{"code": r[0] or "unspecified", "count": r[1]}
                      for r in _rows(conn, f"""
            SELECT reject_code, COUNT(*) FROM execution_orders
            WHERE state = 'rejected' AND {keep_eo} GROUP BY reject_code ORDER BY COUNT(*) DESC
        """)]

        detail: Dict[str, Any] = {}
        for order in orders[:25]:
            order_id = order["order_id"]
            detail[order_id] = {
                "states": [{"seq": r[0], "from": r[1], "to": r[2], "at": r[3],
                            "reason": r[4]}
                           for r in _rows(conn, """
                    SELECT sequence, from_state, to_state, at, reason
                    FROM order_state_history WHERE order_id = ?
                    ORDER BY sequence ASC
                """, (order_id,))],
                "fills": [{"fill_id": r[0], "quantity": r[1], "price": r[2],
                           "reference_price": r[3], "commission": r[4],
                           "fees": r[5], "at": r[6], "broker_order_id": r[7]}
                          for r in _rows(conn, """
                    SELECT fill_id, quantity, price, reference_price, commission,
                           fees, filled_at, broker_order_id
                    FROM execution_fills WHERE order_id = ?
                    ORDER BY COALESCE(filled_at, '') ASC
                """, (order_id,))],
            }

        reconciliations = [{
            "reconciliation_id": r[0], "broker_id": r[1], "account_id": r[2],
            "at": r[3], "checks": r[4], "clean": bool(r[5]),
            "mismatches": _safe_json(r[6], []),
        } for r in _rows(conn, """
            SELECT reconciliation_id, broker_id, account_id, at,
                   checks_performed, is_clean, mismatches_json
            FROM reconciliation_records ORDER BY at DESC LIMIT 20
        """)]

        errors = [{"error_id": r[0], "at": r[1], "code": r[2], "message": r[3],
                   "broker_id": r[4], "order_id": r[5]}
                  for r in _rows(conn, """
            SELECT error_id, at, code, message, broker_id, order_id
            FROM execution_errors ORDER BY COALESCE(at, '') DESC LIMIT 30
        """)]

        events = [{"event_id": r[0], "type": r[1], "at": r[2],
                   "broker_id": r[3], "order_id": r[4], "instrument_id": r[5]}
                  for r in _rows(conn, """
            SELECT event_id, event_type, at, broker_id, order_id, instrument_id
            FROM execution_events ORDER BY COALESCE(at, '') DESC LIMIT 40
        """)]

        audit = [{"at": r[0], "action": r[1], "actor": r[2],
                  "subject_id": r[3], "detail": r[4]}
                 for r in _rows(conn, """
            SELECT at, action, actor, subject_id, detail
            FROM execution_audit ORDER BY COALESCE(at, '') DESC LIMIT 30
        """)]

        mappings = [{"instrument_id": r[0], "broker_id": r[1], "symbol": r[2],
                     "asset_class": r[3], "currency": r[4],
                     "increment": r[5], "minimum": r[6], "tradable": bool(r[7])}
                    for r in _rows(conn, """
            SELECT canonical_instrument_id, broker_id, broker_symbol,
                   asset_class, currency, quantity_increment, minimum_quantity,
                   tradable
            FROM broker_instrument_mapping ORDER BY broker_id, broker_symbol
            LIMIT 60
        """)]

        return {
            "available": True,
            #: Structurally False. No adapter in this repository can
            #: place a real-money order.
            "live_execution": False,
            "brokers": brokers, "capabilities": capabilities,
            "accounts": accounts, "orders": orders, "detail": detail,
            "orders_by_state": by_state, "rejections": rejections,
            "reconciliations": reconciliations, "errors": errors,
            "events": events, "audit": audit, "mappings": mappings,
            "totals": {
                "orders": _scalar(conn, f"SELECT COUNT(*) FROM execution_orders WHERE {keep_eo}",
                                  default=0),
                "fills": _scalar(conn, "SELECT COUNT(*) FROM execution_fills",
                                 default=0),
                "brokers": len(brokers),
                "implemented_brokers": sum(1 for b in brokers if b["implemented"]),
            },
        }

    def _collect_broker_detail(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Per-broker execution detail (Phase 15).

        Reads the SAME Phase 14 tables as everything else — there is no
        IBKR-specific table, because the canonical records already hold
        what a venue-specific panel needs. What differs per broker is
        the mapping payload (IBKR keeps its conid there) and the
        capability row, and both are already canonical.

        Nothing here is invented. A broker with no orders reports no
        orders rather than a plausible-looking zero state.
        """
        if not _table_exists(conn, "execution_orders"):
            return {"available": False}

        out: Dict[str, Any] = {}
        for (broker_id, name, environment, adapter, enabled,
             implemented) in _rows(conn, """
                SELECT broker_id, name, environment, adapter, enabled, implemented
                FROM brokers ORDER BY broker_id
            """):
            mappings = [{
                "instrument_id": r[0], "symbol": r[1], "venue": r[2],
                "asset_class": r[3], "currency": r[4],
                "increment": r[5], "minimum": r[6],
                "payload": _safe_json(r[7], {}),
            } for r in _rows(conn, """
                SELECT canonical_instrument_id, broker_symbol, venue,
                       asset_class, currency, quantity_increment,
                       minimum_quantity, broker_payload_json
                FROM broker_instrument_mapping WHERE broker_id = ?
                ORDER BY broker_symbol LIMIT 40
            """, (broker_id,))]

            health = [{"at": r[0], "state": r[1], "latency_ms": r[2],
                       "detail": r[3]}
                      for r in _rows(conn, """
                SELECT at, state, latency_ms, detail FROM broker_health
                WHERE broker_id = ? ORDER BY at DESC LIMIT 5
            """, (broker_id,))]

            out[broker_id] = {
                "broker_id": broker_id, "name": name,
                "environment": environment, "adapter": adapter,
                "enabled": bool(enabled), "implemented": bool(implemented),
                "mappings": mappings,
                "health": health,
                "orders": _scalar(conn,
                    "SELECT COUNT(*) FROM execution_orders WHERE broker_id = ? "
                    f"AND {_keep(conn, 'execution_orders')}",
                    (broker_id,), default=0),
                "fills": _scalar(conn,
                    "SELECT COUNT(*) FROM execution_fills WHERE broker_id = ?",
                    (broker_id,), default=0),
                "accounts": [{"account_id": r[0], "name": r[1],
                              "environment": r[2], "currency": r[3],
                              "enabled": bool(r[4])}
                             for r in _rows(conn, """
                    SELECT account_id, name, environment, base_currency, enabled
                    FROM broker_accounts WHERE broker_id = ? ORDER BY account_id
                """, (broker_id,))],
            }
        return {"available": True, "brokers": out}

    def _collect_price_history(self, conn: sqlite3.Connection
                               ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """
        Price history and a last-close summary, read from the database.

        WHY THIS EXISTS
        -------------------
        `price_history_map` and `market_data` are supplied in memory by
        run_daily.py from a live fetch. A dashboard rebuilt from the
        database alone had neither, so every instrument page reported
        "price_candle_cache - indisponibil" while that very table held
        116,719 candles. The data was present and discarded.

        Returns (history_by_name, summary_by_ticker) so the page can
        fall back to stored candles when a live quote is absent. Keys
        match what the page already looks up: company canonical name
        for history, ticker for the summary.

        This is NOT a live price and does not pretend to be. The
        summary carries `as_of` and the page labels it, because a close
        from three days ago shown as today's price would be worse than
        showing nothing.
        """
        if not _table_exists(conn, "price_candle_cache"):
            return {}, {}

        names = {}
        for instrument_id, ticker, name in _rows(conn, """
            SELECT i.instrument_id, i.ticker, co.canonical_name
            FROM instruments i
            JOIN securities s ON i.security_id = s.security_id
            JOIN companies co ON s.company_id = co.company_id
        """):
            names[instrument_id] = (ticker, name)

        if not names:
            return {}, {}

        # Daily bars only. Intraday rows would swamp a sparkline and
        # are not what it shows.
        #
        # Stored as a FLAT LIST OF CLOSES, not objects. The sparkline
        # reads `p.close !== undefined ? p.close : p`, so it accepts
        # both -- and the object form cost 1,835 KB of embedded JSON on
        # a page that is otherwise 278 KB. Per-point timestamps were
        # never read; the date shown in the label comes from `as_of` in
        # the summary below.
        raw: Dict[str, list] = {}
        for instrument_id, timestamp, close in _rows(conn, """
            SELECT instrument_id, timestamp, COALESCE(adjusted_close, close)
            FROM price_candle_cache
            WHERE interval = '1d' AND close IS NOT NULL
            ORDER BY instrument_id, timestamp ASC
        """):
            if instrument_id not in names:
                continue
            raw.setdefault(instrument_id, []).append((timestamp, close))

        history: Dict[str, Any] = {}
        summary: Dict[str, Any] = {}
        for instrument_id, (ticker, name) in names.items():
            series = raw.get(instrument_id)
            if not series:
                continue
            # 90 points is more than a 400px sparkline can resolve; the
            # rest is payload for nothing.
            series = series[-90:]
            closes = [round(float(close), 4) for _, close in series]
            history[name] = closes

            last_close = closes[-1]
            previous = closes[-2] if len(closes) > 1 else None
            change = None
            if previous:
                change = (last_close - previous) / previous * 100.0
            summary[ticker] = {
                "current_price": last_close,
                "daily_change_pct": change,
                "as_of": series[-1][0],
                "points": len(closes),
                # Says plainly where this came from. A stored close is
                # not a live quote and the page must not imply it is.
                "from_cache": True,
            }
        return history, summary

    def _collect_operations(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        The operations centre (Phase 16, spec §88-§93).

        Governance, sessions, limits, alerts and trade outcomes. Every
        panel reports what the database actually holds; a table that
        does not exist yet reports `available: False` rather than an
        empty state that would read as "nothing wrong".

        The distinction matters more here than anywhere else in this
        file. An operations screen that renders a confident green on
        absent data is worse than no screen, because it converts a
        monitoring failure into a false assurance.
        """
        if not _table_exists(conn, "trading_sessions"):
            return {"available": False}

        sessions = [{
            "session_id": r[0], "state": r[1], "operator": r[2],
            "broker_id": r[3], "account_id": r[4], "environment": r[5],
            "level": r[6], "fingerprint": r[7], "model_version": r[8],
            "capital_limit": r[9], "created_at": r[10], "started_at": r[11],
            "ended_at": r[12], "termination_reason": r[13],
            "preflight": _safe_json(r[14], []),
            "summary": _safe_json(r[15], {}),
        } for r in _rows(conn, """
            SELECT session_id, state, operator, broker_id, account_id,
                   environment, level, config_fingerprint, model_version,
                   capital_limit, created_at, started_at, ended_at,
                   termination_reason, preflight_json, summary_json
            FROM trading_sessions
            ORDER BY COALESCE(started_at, created_at) DESC LIMIT 12
        """)]
        active = next((s for s in sessions
                       if s["state"] in ("active", "paused")), None)

        events = []
        if active is not None:
            events = [{"at": r[0], "action": r[1], "actor": r[2],
                       "from_state": r[3], "to_state": r[4], "reason": r[5]}
                      for r in _rows(conn, """
                SELECT at, action, actor, from_state, to_state, reason
                FROM session_events WHERE session_id = ?
                ORDER BY sequence DESC LIMIT 20
            """, (active["session_id"],))]

        promotions = [{
            "request_id": r[0], "level": r[1], "level_label": r[2],
            "state": r[3], "requested_by": r[4], "requested_at": r[5],
            "reason": r[6], "approved_by": r[7], "approved_at": r[8],
            "expires_at": r[9], "note": r[10],
        } for r in _rows(conn, """
            SELECT request_id, level, level_label, state, requested_by,
                   requested_at, reason, approved_by, approved_at,
                   expires_at, decision_note
            FROM promotion_requests ORDER BY requested_at DESC LIMIT 10
        """)] if _table_exists(conn, "promotion_requests") else []

        readiness = None
        if _table_exists(conn, "readiness_assessments"):
            row = _rows(conn, """
                SELECT at, is_ready, verdicts_json, notes_json
                FROM readiness_assessments ORDER BY at DESC LIMIT 1
            """)
            if row:
                readiness = {
                    "at": row[0][0], "is_ready": bool(row[0][1]),
                    "verdicts": _safe_json(row[0][2], {}),
                    "notes": _safe_json(row[0][3], {}),
                }

        health = []
        if _table_exists(conn, "system_health_readings"):
            latest = _scalar(conn,
                "SELECT MAX(at) FROM system_health_readings")
            if latest:
                health = [{"capability": r[0], "state": r[1], "detail": r[2],
                           "latency_ms": r[3], "age_seconds": r[4], "at": latest}
                          for r in _rows(conn, """
                    SELECT capability, state, detail, latency_ms, age_seconds
                    FROM system_health_readings WHERE at = ?
                    ORDER BY capability
                """, (latest,))]

        alerts = [{"alert_id": r[0], "at": r[1], "code": r[2], "severity": r[3],
                   "message": r[4], "detail": r[5], "order_id": r[6]}
                  for r in _rows(conn, """
            SELECT alert_id, at, code, severity, message, detail, order_id
            FROM execution_alerts WHERE acknowledged = 0
            ORDER BY at DESC LIMIT 25
        """)] if _table_exists(conn, "execution_alerts") else []

        breaches = [{"breach_id": r[0], "at": r[1], "limit_name": r[2],
                     "detail": r[3], "latched": bool(r[4]), "order_id": r[5]}
                    for r in _rows(conn, """
            SELECT breach_id, at, limit_name, detail, latched, order_id
            FROM limit_breaches WHERE cleared_at IS NULL
            ORDER BY at DESC LIMIT 25
        """)] if _table_exists(conn, "limit_breaches") else []

        outcomes: List[Dict[str, Any]] = []
        quality: Dict[str, Any] = {}
        if _table_exists(conn, "trade_outcomes"):
            outcomes = [{
                "outcome_id": r[0], "instrument_id": r[1], "side": r[2],
                "quantity": r[3], "entry_at": r[4], "exit_at": r[5],
                "entry_price": r[6], "exit_price": r[7], "net_pnl": r[8],
                "return_pct": r[9], "holding_days": r[10],
                "exit_reason": r[11], "slippage_bps": r[12],
                "environment": r[13], "is_open": bool(r[14]),
                "lineage_complete": bool(r[15]),
                "strategy_id": r[16], "model_version": r[17],
                "market_regime": r[18], "order_id": r[19],
            } for r in _rows(conn, f"""
                SELECT outcome_id, instrument_id, side, quantity, entry_at,
                       exit_at, entry_price, exit_price, net_pnl, return_pct,
                       holding_days, exit_reason, slippage_bps, environment,
                       is_open, lineage_complete, strategy_id, model_version,
                       market_regime, order_id
                FROM trade_outcomes WHERE {_keep(conn, "trade_outcomes")}
                ORDER BY COALESCE(exit_at, entry_at) DESC LIMIT 60
            """)]

            closed = [o for o in outcomes if not o["is_open"]]
            realized = [o["net_pnl"] for o in closed if o["net_pnl"] is not None]
            slips = sorted(o["slippage_bps"] for o in closed
                           if o["slippage_bps"] is not None)
            quality = {
                "closed": len(closed),
                "open": sum(1 for o in outcomes if o["is_open"]),
                # None, not zero. No trades is not a flat P&L.
                "net_pnl": sum(realized) if realized else None,
                "wins": sum(1 for p in realized if p > 0),
                "losses": sum(1 for p in realized if p <= 0),
                "median_slippage_bps": (slips[len(slips) // 2]
                                        if slips else None),
                "worst_slippage_bps": (max(slips) if slips else None),
                "lineage_complete": sum(1 for o in outcomes
                                        if o["lineage_complete"]),
            }

        missed = [{"missed_id": r[0], "at": r[1], "instrument_id": r[2],
                   "reason": r[3], "detail": r[4], "prevented": bool(r[5])}
                  for r in _rows(conn, f"""
            SELECT missed_id, at, instrument_id, reason, detail,
                   prevented_by_system
            FROM missed_trades WHERE {_keep(conn, "missed_trades")} ORDER BY at DESC LIMIT 30
        """)] if _table_exists(conn, "missed_trades") else []

        return {
            "available": True,
            "sessions": sessions, "active": active, "events": events,
            "promotions": promotions, "readiness": readiness,
            "health": health, "alerts": alerts, "breaches": breaches,
            "outcomes": outcomes,
            "attribution": attribution,
            "memory": memory, "quality": quality, "missed": missed,
        }

    def _collect_paper(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Phase 13: paper trading sessions.

        Every number here is simulated. The workspace that renders it
        says so permanently and in the same words, because a page
        showing an equity curve, positions and fills without that label
        would be indistinguishable at a glance from one showing a real
        account (spec 54, 56).

        Like the backtest collector, this reads only what a session
        PERSISTED. No session is ticked while a page is being built.
        """
        if not _table_exists(conn, "paper_sessions"):
            return {"available": False, "is_paper": True,
                    "reason": "Phase 13 tables are not present in this database"}

        accounts = [{
            "account_id": r[0], "name": r[1], "status": r[2],
            "initial_capital": r[3], "base_currency": r[4],
            "account_type": r[5], "generation": r[6],
        } for r in _rows(conn, """
            SELECT account_id, name, status, initial_capital, base_currency,
                   account_type, generation
            FROM paper_accounts ORDER BY account_id
        """)]

        rows = _rows(conn, """
            SELECT session_id, account_id, name, status, config_fingerprint,
                   clock_kind, started_at, ended_at, last_tick_at,
                   ticks_processed, code_version, constraint_set_version,
                   cost_model_version, slippage_model_version,
                   execution_model_version, config_json
            FROM paper_sessions
            -- Ordered by when the session ROW was written, which is the
            -- one timestamp here that is always wall clock. Ordering by
            -- last_tick_at would compare a replay session ticking through
            -- 2026-04 against a session created today, and rank the
            -- actively-running one last.
            ORDER BY COALESCE(created_at, started_at) DESC
            LIMIT 20
        """)
        if not rows:
            return {"available": True, "is_paper": True,
                    "accounts": accounts, "sessions": [], "detail": {}}

        sessions: List[Dict[str, Any]] = []
        detail: Dict[str, Any] = {}

        for (session_id, account_id, name, status, fingerprint, clock_kind,
             started_at, ended_at, last_tick_at, ticks, code_version,
             constraints, cost_version, slippage_version, execution_version,
             config_json) in rows:
            try:
                config = json.loads(config_json) if config_json else {}
            except (ValueError, TypeError):
                config = {}

            latest = _rows(conn, """
                SELECT at, equity, cash, positions_value, gross_exposure,
                       net_exposure, leverage, realized_pnl, unrealized_pnl,
                       drawdown, open_positions, unpriced_positions,
                       data_freshness, health
                FROM paper_snapshots WHERE session_id = ?
                ORDER BY at DESC LIMIT 1
            """, (session_id,))
            last = latest[0] if latest else None

            capital = _scalar(conn,
                "SELECT initial_capital FROM paper_accounts WHERE account_id = ?",
                (account_id,), default=None)
            equity = last[1] if last else None
            # Reported, never framed as a result: a paper period cannot
            # establish anything about a strategy, so this describes the
            # simulated book rather than claiming a track record.
            change = None
            if equity is not None and capital:
                change = (equity - capital) / capital

            keep_po = _keep(conn, "paper_orders")           # M08 (A9.4.1): rule v2
            orders_total = _scalar(conn,
                f"SELECT COUNT(*) FROM paper_orders WHERE session_id = ? AND {keep_po}",
                (session_id,), default=0)
            fills_total = _scalar(conn,
                "SELECT COUNT(*) FROM paper_fills WHERE session_id = ?",
                (session_id,), default=0)

            sessions.append({
                "session_id": session_id, "account_id": account_id,
                "name": name, "status": status, "fingerprint": fingerprint,
                "clock_kind": clock_kind, "started_at": started_at,
                "ended_at": ended_at, "last_tick_at": last_tick_at,
                "ticks": ticks, "orders": orders_total, "fills": fills_total,
                "equity": equity, "capital": capital, "change": change,
                "cash": last[2] if last else None,
                "drawdown": last[9] if last else None,
                "open_positions": last[10] if last else 0,
                "unpriced": last[11] if last else 0,
                "health": last[13] if last else None,
                "freshness": last[12] if last else None,
            })

            by_state = {r[0]: r[1] for r in _rows(conn,
                f"SELECT state, COUNT(*) FROM paper_orders WHERE session_id = ? AND {keep_po} "
                "GROUP BY state", (session_id,))}
            by_reject = [{"reason": r[0] or "unspecified", "count": r[1]}
                         for r in _rows(conn, f"""
                SELECT reject_reason, COUNT(*) FROM paper_orders
                WHERE session_id = ? AND state = 'rejected' AND {keep_po}
                GROUP BY reject_reason ORDER BY COUNT(*) DESC
            """, (session_id,))]

            recon = _rows(conn, """
                SELECT at, is_clean, checks_performed, discrepancies_json
                FROM paper_reconciliations WHERE session_id = ?
                ORDER BY at DESC LIMIT 1
            """, (session_id,))
            reconciliation = None
            if recon:
                try:
                    discrepancies = json.loads(recon[0][3] or "[]")
                except (ValueError, TypeError):
                    discrepancies = []
                reconciliation = {"at": recon[0][0], "clean": bool(recon[0][1]),
                                  "checks": recon[0][2],
                                  "discrepancies": discrepancies[:20]}

            detail[session_id] = {
                "config": config,
                "versions": {
                    "code": code_version, "constraints": constraints,
                    "cost": cost_version, "slippage": slippage_version,
                    "execution": execution_version,
                },
                "equity": [{"t": r[0], "e": r[1], "d": r[2], "f": r[3],
                            "h": r[4], "u": r[5]}
                           for r in _rows(conn, """
                    SELECT at, equity, drawdown, data_freshness, health,
                           unpriced_positions
                    FROM paper_snapshots WHERE session_id = ?
                    ORDER BY at ASC
                """, (session_id,))],
                "positions": [{"instrument_id": r[0], "quantity": r[1],
                               "average_cost": r[2], "opened_at": r[3],
                               "signal_id": r[4]}
                              for r in _rows(conn, """
                    SELECT instrument_id, quantity, average_cost, opened_at,
                           entry_signal_id
                    FROM paper_positions WHERE session_id = ? AND quantity != 0
                    ORDER BY instrument_id
                """, (session_id,))],
                "orders_by_state": by_state,
                "rejections": by_reject,
                "fills": [{"instrument_id": r[0], "side": r[1], "quantity": r[2],
                           "price": r[3], "reference_price": r[4],
                           "commission": r[5], "slippage_cost": r[6],
                           "at": r[7], "partial": bool(r[8]),
                           "ambiguous": bool(r[9]), "venue": r[10]}
                          for r in _rows(conn, """
                    SELECT instrument_id, side, quantity, price, reference_price,
                           commission, slippage_cost, filled_at, is_partial,
                           intrabar_ambiguous, venue
                    FROM paper_fills WHERE session_id = ?
                    ORDER BY filled_at DESC LIMIT 60
                """, (session_id,))],
                "health": [{"at": r[0], "component": r[1], "state": r[2],
                            "detail": r[3], "latency_ms": r[4]}
                           for r in _rows(conn, """
                    SELECT at, component, state, detail, latency_ms
                    FROM paper_health WHERE session_id = ?
                      AND at = (SELECT MAX(at) FROM paper_health WHERE session_id = ?)
                    ORDER BY component
                """, (session_id, session_id))],
                "alerts": [{"code": r[0], "severity": r[1], "message": r[2],
                            "detail": r[3], "at": r[4]}
                           for r in _rows(conn, """
                    SELECT code, severity, message, detail, at FROM paper_alerts
                    WHERE session_id = ? ORDER BY at DESC LIMIT 40
                """, (session_id,))],
                "controls": [{"action": r[0], "at": r[1], "actor": r[2],
                              "reason": r[3]}
                             for r in _rows(conn, """
                    SELECT action, at, actor, reason FROM paper_control_actions
                    WHERE session_id = ? ORDER BY at DESC LIMIT 30
                """, (session_id,))],
                "events": [{"seq": r[0], "at": r[1], "kind": r[2],
                            "instrument_id": r[3], "message": r[4]}
                           for r in _rows(conn, f"""
                    SELECT sequence, at, kind, instrument_id, message
                    FROM paper_events WHERE session_id = ? AND {_keep(conn, "paper_events")}
                    ORDER BY sequence DESC LIMIT 60
                """, (session_id,))],
                "checkpoints": _scalar(conn,
                    "SELECT COUNT(*) FROM paper_checkpoints WHERE session_id = ?",
                    (session_id,), default=0),
                "last_checkpoint": _scalar(conn,
                    "SELECT MAX(at) FROM paper_checkpoints WHERE session_id = ?",
                    (session_id,), default=None),
                "reconciliation": reconciliation,
                "latency": [{"stage": r[0], "mean": r[1], "worst": r[2]}
                            for r in _rows(conn, """
                    SELECT stage, AVG(milliseconds), MAX(milliseconds)
                    FROM paper_latency WHERE session_id = ?
                    GROUP BY stage ORDER BY stage
                """, (session_id,))],
            }

        return {"available": True, "is_paper": True, "accounts": accounts,
                "sessions": sessions, "detail": detail}

    def _backtest_config(self, conn: sqlite3.Connection, run_id: str) -> Dict[str, Any]:
        raw = _scalar(conn, "SELECT config_json FROM backtest_runs WHERE run_id = ?",
                      (run_id,), default="{}")
        try:
            return json.loads(raw) if raw else {}
        except (ValueError, TypeError):
            return {}

    def _collect_trading_loop(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        Phase 25: the paper-trading operating loop.

        THE ONE RULE THIS PAGE FOLLOWS
        ----------------------------------
        Spec 30: do not fabricate numbers. Every figure here is a row
        somebody wrote, and where a row is absent the page says absent
        rather than showing a zero. In particular:

          * `positions` are ONLY those the broker reported and
            reconciliation agreed with -- filtered on origin inside the
            query, not by whoever reads it (16);
          * account figures carry the SOURCE that produced them (17);
          * every signal the loop saw has a verdict, including the ones
            that did not trade, because a page that shows only the
            trades cannot explain the ones that did not happen (14).
        """
        if not _table_exists(conn, "trading_cycles"):
            return {"available": False, "is_paper": True,
                    "mode": "off", "kill_switch": False,
                    "reason": "Faza 25 nu a rulat inca pe aceasta baza de date"}

        # Resolved by the module that owns the rule, never re-derived
        # here. `TradingModeStore.resolve` applies all of it: a stored
        # "live" resolves to OFF with its own reason, a misspelling
        # resolves to OFF with a different one, and an active kill
        # switch overrides a permitted mode. A second implementation on
        # this page would eventually disagree with the one the loop
        # obeys, and the page would then show PAPER while the loop
        # refused to trade.
        from src.trading.mode import TradingModeStore

        store = TradingModeStore(conn)
        resolution = store.resolve(datetime.now(timezone.utc))
        raw_state = store.state()
        mode = {"mode": resolution.mode.value,
                "reason": resolution.reason,
                "stored_raw": raw_state.get("mode"),
                "kill_switch": bool(raw_state.get("kill_switch")),
                "kill_reason": raw_state.get("kill_reason") or "",
                "actor": raw_state.get("actor") or "",
                "updated_at": raw_state.get("updated_at")}

        cycles = [{
            "cycle_id": r[0], "session_id": r[1], "anchor": r[2],
            "status": r[3], "mode": r[4], "health": r[5],
            "signals_seen": r[6], "signals_eligible": r[7],
            "targets": r[8], "intents": r[9], "orders": r[10],
            "rejected": r[11], "fills": r[12], "positions": r[13],
            "discrepancies": r[14], "outcomes": r[15],
            "blocks": _safe_json(r[16], []), "finished_at": r[17],
        } for r in _rows(conn, """
            SELECT cycle_id, session_id, anchor, status, mode, health,
                   signals_seen, signals_eligible, targets_set,
                   intents_created, orders_submitted, orders_rejected,
                   fills_recorded, positions_reconciled, discrepancies,
                   outcomes_recorded, blocks_json, finished_at
              FROM trading_cycles ORDER BY anchor DESC LIMIT 40
        """)]

        sessions = [{
            "session_id": r[0], "name": r[1], "mode": r[2], "status": r[3],
            "broker_id": r[4], "account_id": r[5], "challenger_id": r[6],
            "experimental": bool(r[7]), "fingerprint": r[8],
            "started_at": r[9], "ended_at": r[10],
        } for r in _rows(conn, f"""
            SELECT session_id, name, mode, status, broker_id, account_id,
                   challenger_id, experimental, configuration_fingerprint,
                   started_at, ended_at
              FROM paper_loop_sessions
             WHERE {_keep(conn, "paper_loop_sessions")} AND {_not_protected_challenger(conn, "challenger_id")}
             ORDER BY started_at DESC LIMIT 10
        """)]

        account_rows = _rows(conn, """
            SELECT broker_id, account_id, source, base_currency, cash, equity,
                   buying_power, realized_pnl, unrealized_pnl, open_positions,
                   open_orders, connection_state, observed_at, detail
              FROM loop_account_states ORDER BY observed_at DESC LIMIT 1
        """)
        account = None
        if account_rows:
            r = account_rows[0]
            account = {"broker_id": r[0], "account_id": r[1], "source": r[2],
                       "currency": r[3], "cash": r[4], "equity": r[5],
                       "buying_power": r[6], "realized_pnl": r[7],
                       "unrealized_pnl": r[8], "open_positions": r[9],
                       "open_orders": r[10], "connection": r[11],
                       "observed_at": r[12], "detail": r[13]}

        # ONLY reconciled broker positions. The filter is in the SQL so
        # a reader cannot forget it (16).
        positions = [{
            "instrument_id": r[0], "quantity": r[1], "average_price": r[2],
            "market_price": r[3], "unrealized_pnl": r[4], "observed_at": r[5],
        } for r in _rows(conn, """
            SELECT p.instrument_id, p.quantity, p.average_price,
                   p.market_price, p.unrealized_pnl, p.observed_at
              FROM position_actuals p
              JOIN (SELECT instrument_id, MAX(observed_at) AS newest
                      FROM position_actuals WHERE origin = 'broker_reconciled'
                     GROUP BY instrument_id) latest
                ON p.instrument_id = latest.instrument_id
               AND p.observed_at = latest.newest
             WHERE p.origin = 'broker_reconciled' AND p.quantity != 0
             ORDER BY p.instrument_id
        """)]

        # Target versus actual, for the same instruments, kept apart.
        deltas = [{
            "instrument_id": r[0], "target": r[1], "actual": r[2],
            "pending": r[3], "outstanding": r[4], "action": r[5],
        } for r in _rows(conn, """
            SELECT d.instrument_id, d.target_quantity, d.actual_quantity,
                   d.pending_quantity, d.outstanding, d.action
              FROM position_deltas d
             WHERE d.cycle_id = (SELECT cycle_id FROM trading_cycles
                                  ORDER BY anchor DESC LIMIT 1)
             ORDER BY d.instrument_id
        """)]

        # M08 (A9.4.1): eligibility, orders, lineage and outcomes of protected
        # signals / models are never selected (rule v2).
        keep_se = _keep(conn, "signal_eligibility")
        eligibility = [{"code": r[0], "count": r[1], "example": r[2]}
                       for r in _rows(conn, f"""
            SELECT code, COUNT(*) n, MAX(detail) FROM signal_eligibility
             WHERE {keep_se} GROUP BY code ORDER BY n DESC
        """)]

        orders = [{
            "order_id": r[0], "instrument_id": r[1], "side": r[2],
            "quantity": r[3], "filled": r[4], "state": r[5],
            "signal_id": r[6], "environment": r[7], "at": r[8],
            "fill_price": r[9],
        } for r in _rows(conn, f"""
            SELECT order_id, instrument_id, side, quantity, filled_quantity,
                   state, signal_id, environment, intent_at, average_fill_price
              FROM execution_orders WHERE {_keep(conn, "execution_orders")}
             ORDER BY intent_at DESC LIMIT 25
        """)]

        lineage = [{
            "instrument_id": r[0], "signal_id": r[1], "decision_id": r[2],
            "order_id": r[3], "fill_id": r[4], "outcome_id": r[5],
            "complete": bool(r[6]), "broken": bool(r[7]),
        } for r in _rows(conn, f"""
            SELECT instrument_id, signal_id, decision_id, order_id, fill_id,
                   outcome_id, complete, broken
              FROM trade_lineage WHERE {_keep(conn, "trade_lineage")}
             ORDER BY recorded_at DESC LIMIT 25
        """)]

        validations = [{
            "validation_id": r[0], "strategy_id": r[1], "version": r[2],
            "challenger_id": r[3], "state": r[4], "orders": r[5],
            "fills": r[6], "trades": r[7], "realized_pnl": r[8],
            "conclusive": bool(r[9]), "unmeasured": _safe_json(r[10], []),
        } for r in _rows(conn, f"""
            SELECT validation_id, strategy_id, strategy_version, challenger_id,
                   state, orders, fills, completed_trades, realized_pnl,
                   conclusive, unmeasured_json
              FROM paper_validations
             WHERE {_keep(conn, "paper_validations")} AND {_not_protected_challenger(conn, "challenger_id")}
             ORDER BY started_at DESC LIMIT 10
        """)]

        return {
            # A table that exists but holds no cycle is NOT availability.
            # The convention since Phase 19: absence is reported as
            # absence, and an empty page that looks populated is worse
            # than one that says nothing has run.
            "available": bool(cycles), "is_paper": True,
            "method_version": _scalar(
                conn, "SELECT method_version FROM trading_cycles "
                      "ORDER BY anchor DESC LIMIT 1", default="") or "",
            "mode": mode["mode"], "mode_detail": mode,
            "kill_switch": mode["kill_switch"],
            "sessions": sessions, "cycles": cycles,
            "total_cycles": _scalar(
                conn, "SELECT COUNT(*) FROM trading_cycles", default=0) or 0,
            "blocked_cycles": _scalar(
                conn, "SELECT COUNT(*) FROM trading_cycles "
                      "WHERE status = 'blocked'", default=0) or 0,
            "account": account, "positions": positions, "deltas": deltas,
            "eligibility": eligibility, "orders": orders, "lineage": lineage,
            "validations": validations,
            "signals_seen": _scalar(
                conn, f"SELECT COUNT(*) FROM signal_eligibility WHERE {keep_se}",
                default=0) or 0,
            "eligible": _scalar(
                conn, "SELECT COUNT(*) FROM signal_eligibility "
                      f"WHERE code = 'eligible' AND {keep_se}", default=0) or 0,
            "fills": _scalar(
                conn, "SELECT COUNT(*) FROM execution_fills", default=0) or 0,
            "trade_outcomes": _scalar(
                conn, f"SELECT COUNT(*) FROM trade_outcomes WHERE {_keep(conn, 'trade_outcomes')}",
                default=0) or 0,
        }

    def _collect_constraints(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """The active risk limits, so the Risk page can show what is being enforced."""
        if not _table_exists(conn, "risk_constraints"):
            return {"available": False}
        rows = _rows(conn, """
            SELECT constraint_set_version, constraint_id, scope, severity,
                   max_value, min_value, applies_to, description, enabled
            FROM risk_constraints ORDER BY constraint_set_version, scope, constraint_id
        """)
        if not rows:
            return {"available": False}
        state = _scalar(conn,
                        "SELECT trading_state FROM risk_constraint_sets "
                        "ORDER BY version DESC LIMIT 1", default="enabled")
        return {
            "available": True,
            "trading_state": state,
            "constraints": [{
                "version": r[0], "id": r[1], "scope": r[2], "severity": r[3],
                "max": r[4], "min": r[5], "applies_to": r[6],
                "description": r[7], "enabled": bool(r[8]),
            } for r in rows],
        }

    def _collect_rec_index(self, conn: sqlite3.Connection) -> Dict[str, Dict[str, Any]]:
        """entity -> latest recommendation, across the FULL history table (every
        entity that has ever received one) — used to power the Markets 'call'
        column and the Company page's last-call panel."""
        if not _table_exists(conn, "recommendations"):
            return {}
        # One aggregate pass, joined back -- NOT a correlated subquery.
        #
        # The previous form asked, for each of 22,725 rows, "what is the
        # maximum generated_at for THIS row's entity", re-scanning the
        # whole table each time because no index covers `entity`. It
        # took 505 seconds to produce 389 rows. This computes each
        # entity maximum once.
        latest = _rows(conn, """
            SELECT r.entity, r.ticker, r.recommendation, r.confidence_score,
                   r.time_horizon, r.generated_at
            FROM recommendations r
            JOIN (
                SELECT entity, MAX(generated_at) AS newest
                FROM recommendations
                GROUP BY entity
            ) m ON m.entity = r.entity AND m.newest = r.generated_at
        """)
        return {
            entity: {
                "ticker": ticker, "recommendation": rec, "confidence_score": conf,
                "time_horizon": horizon, "generated_at": generated_at,
            }
            for entity, ticker, rec, conf, horizon, generated_at in latest
        }

    # ------------------------------------------------------------------
    # Static registries — the "universe" (companies/instruments), the
    # sector directory, and the event-type lexicon. These never touch
    # the database: they are exactly what COMPANY_REGISTRY /
    # COMPANY_SECTOR_MAP / EVENT_LEXICON already define in this repo,
    # so they can never drift stale the way a pre-generated export can.
    # ------------------------------------------------------------------

    def _build_universe(self) -> List[Dict[str, Any]]:
        return [
            {
                "t": c["ticker"], "n": c["canonical_name"], "a": c["aliases"],
                "c": c["category"], "s": COMPANY_SECTOR_MAP.get(c["canonical_name"], ""),
            }
            for c in COMPANY_REGISTRY
        ]

    def _build_sector_summary(self) -> List[Dict[str, Any]]:
        from collections import Counter
        company_counts = Counter(COMPANY_SECTOR_MAP.values())
        sectors = sorted(SECTOR_KEYWORDS.keys())
        return [
            {
                "name": s, "company_count": company_counts.get(s, 0),
                "keyword_count": len(SECTOR_KEYWORDS.get(s, [])),
            }
            for s in sectors
        ]

    def _build_event_lexicon_summary(self, conn: sqlite3.Connection) -> Dict[str, Dict[str, Any]]:
        fired_types = set()
        if _table_exists(conn, "canonical_events"):
            fired_types = {row[0] for row in _rows(conn, "SELECT DISTINCT event_type FROM canonical_events")}
        return {
            event_type: {"phrases": phrases, "fired": event_type in fired_types}
            for event_type, phrases in EVENT_LEXICON.items()
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_report(self, *args: Any, **kwargs: Any) -> str:
        """
        Build the full MarketLens Terminal HTML document (a string).

        M08 (A9.4.6): the data layer (`build_payload`) and the layout layer
        (`render_page`, `PAGE_TEMPLATES`) are separate, so another page (e.g. a
        future public presentation page) can be added as a template over the same
        public-safe payload without rewriting the collectors. Same arguments as
        `build_payload`.
        """
        return self.render_page(self.build_payload(*args, **kwargs))

    def render_page(self, data: Dict[str, Any], template: str = "terminal") -> str:
        """
        Render a public-safe payload (`build_payload`) into one of `PAGE_TEMPLATES`.

        M09 A9.6 (M08 review F12): the page is public, so a payload that `public-view-v1`
        has not projected is REFUSED here (`UnprojectedPayload`), whoever calls this method.
        """
        problems = public_view_problems(data)
        if problems:
            raise UnprojectedPayload("; ".join(problems))
        return self._render_unchecked(data, template)

    @staticmethod
    def _render_unchecked(data: Dict[str, Any], template: str = "terminal") -> str:
        """
        The template fill alone, WITHOUT the public-view check. In code only `render_page`
        calls it (tested); tests use it to show that the template still copes with historic
        payload formats. It never writes a file.
        """
        # M04 (QB-248): strict JSON (no NaN/Infinity), see strict_json().
        json_blob = strict_json(data).replace("</", "<\\/")
        return PAGE_TEMPLATES[template].replace("__DATA_JSON__", json_blob)

    def _collect_run_freshness(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        """
        M08 (A9.4.7): what the page needs to show how fresh it is. Public-safe:
        stage names, states and UTC timestamps only (no data values).
        """
        out: Dict[str, Any] = {"generated_by": os.environ.get("GITHUB_WORKFLOW") or "local",
                               "last_confirmed_by_stage": [], "last_confirmed_at": None}
        if not _table_exists(conn, "pipeline_runs"):
            return out
        rows = _rows(conn, """
            SELECT stage, MAX(confirmed_at) FROM pipeline_runs
            WHERE state IN ('confirmed', 'reconciled_confirmed', 'durable') AND confirmed_at IS NOT NULL
            GROUP BY stage ORDER BY 2 DESC LIMIT 20
        """)
        out["last_confirmed_by_stage"] = rows
        out["last_confirmed_at"] = rows[0][1] if rows else None
        return out

    def build_payload(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        """
        The PUBLIC page's data (M08 Part B): `build_full_payload` passed through
        `public_projection` -- OWNER-ONLY sections and fields are absent,
        person names are roles. Same arguments as `build_full_payload`.
        """
        payload, _removed = public_projection(self.build_full_payload(*args, **kwargs))
        return payload

    def build_full_payload(
        self,
        conn: Optional[sqlite3.Connection] = None,
        recommendations: Optional[List[Dict[str, Any]]] = None,
        articles: Optional[List[Dict[str, Any]]] = None,
        db_stats: Optional[Dict[str, Any]] = None,
        market_data: Optional[Dict[str, Dict[str, Any]]] = None,
        risk_data: Optional[Dict[str, Dict[str, Any]]] = None,
        sector_scores: Optional[List[Dict[str, Any]]] = None,
        upgrade_downgrade_map: Optional[Dict[str, Dict[str, Any]]] = None,
        portfolio_result: Optional[Dict[str, Any]] = None,
        daily_summary_text: Optional[str] = None,
        entity_sector_map: Optional[Dict[str, str]] = None,
        verified_track_record: Optional[Dict[str, Optional[bool]]] = None,
        entity_articles_map: Optional[Dict[str, List[Dict[str, Any]]]] = None,
        price_history_map: Optional[Dict[str, List[Dict[str, Any]]]] = None,
        portfolio_history: Optional[List[Dict[str, Any]]] = None,
        watchlist: Optional[List[str]] = None,
        upgrade_downgrade_results: Optional[List[Dict[str, Any]]] = None,
        accuracy_history: Optional[List[Dict[str, Any]]] = None,
        calibration_report: Optional[List[Dict[str, Any]]] = None,
        events: Optional[List[Dict[str, Any]]] = None,
        macro_snapshots: Optional[Dict[str, Dict[str, Any]]] = None,
        macro_indicators: Optional[List[Dict[str, Any]]] = None,
        fomc_meetings: Optional[List[Dict[str, Any]]] = None,
        source_summary: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Build the FULL data (a dict; M08: rows of the protected D20 study are
        removed by the collectors' SQL and, as defence in depth, by
        `sanitize_public_payload`). M08 Part B: this full payload is for the
        local owner view; the public page uses `build_payload`, its projection.

        `conn` is an optional SQLite connection used to read every
        durable phase of the pipeline (health, events, impact,
        research, models, signals, recommendation history). Without
        one, those sections render an honest "unavailable" state
        instead of crashing or inventing numbers.

        Every other argument mirrors what run_daily.py already
        computes in memory each run (live prices, the daily narrative,
        today's watchlist) — things that are never persisted to the
        database, so they can only be shown when the caller passes
        them directly. All are optional; omitting them degrades the
        corresponding section gracefully, never the whole page.
        """
        conn = conn or sqlite3.connect(":memory:")

        generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        flow = self._collect_flow(conn)
        health = self._collect_health(conn)
        events_data = self._collect_events(conn)
        impact = self._collect_impact(conn)
        research = self._collect_research(conn)
        models = self._collect_models(conn)
        signals = self._collect_signals(conn)
        outcomes = self._collect_outcomes(conn)
        attribution = self._collect_attribution(conn)
        memory = self._collect_memory(conn)
        experiments = self._collect_experiments(conn)
        research_lab = self._collect_research_lab(conn)
        challengers = self._collect_challengers(conn)
        legacy = self._collect_legacy(conn, watchlist)
        rec_index = self._collect_rec_index(conn)
        portfolio = self._collect_portfolio(conn)
        constraints = self._collect_constraints(conn)
        backtests = self._collect_backtests(conn)
        paper = self._collect_paper(conn)
        cached_history, cached_prices = self._collect_price_history(conn)
        execution = self._collect_execution(conn)
        trading_loop = self._collect_trading_loop(conn)
        broker_detail = self._collect_broker_detail(conn)
        operations = self._collect_operations(conn)

        universe = self._build_universe()
        sector_summary = self._build_sector_summary()
        unmapped = [{"t": c["ticker"], "n": c["canonical_name"]} for c in COMPANY_REGISTRY
                    if c["canonical_name"] not in COMPANY_SECTOR_MAP]
        lexicon = self._build_event_lexicon_summary(conn)

        # Prefer this run's freshly computed recommendations (has the full
        # explanation/breakdown a person can read); fall back to the
        # DB-derived index so the page is still complete when generated
        # DB-only (scripts/build_dashboard.py, no in-memory run).
        current_recs_by_entity: Dict[str, Dict[str, Any]] = {}
        if recommendations:
            for r in recommendations:
                current_recs_by_entity[r["entity"]] = r

        data: Dict[str, Any] = {
            "meta": {
                "generated_at": generated_at,
                "db_size_mb": round(health["size_bytes"] / (1024 * 1024), 1) if health.get("size_bytes") else None,
                "total_companies": len(universe),
                "total_sectors": len(sector_summary),
                "watchlist_count": len(watchlist or []),
                "daily_summary": daily_summary_text,
            },
            "flow": flow,
            "health": health,
            "events": events_data,
            "impact": impact,
            "research": research,
            "models": models,
            "signals": signals,
            "outcomes": outcomes,
            # Phases 20 and 21 collected these and put them only in the
            # operations payload, while the sidebar dereferences
            # D.attribution.available and D.memory.available at the top
            # level. The nav array is evaluated before anything renders,
            # so the missing keys threw a TypeError and the whole
            # terminal came up blank -- a total failure that looked like
            # a styling problem and survived two phases because the page
            # was never opened in a browser.
            "attribution": attribution,
            "memory": memory,
            "experiments": experiments,
            "researchlab": research_lab,
            "challengers": challengers,
            "legacy": legacy,
            "portfolio": portfolio,
            "constraints": constraints,
            "backtests": backtests,
            "paper": paper,
            "execution": execution,
            "tradingloop": trading_loop,
            "broker_detail": broker_detail,
            "operations": operations,
            "rec_index": rec_index,
            "current_recs": current_recs_by_entity,
            "universe": universe,
            "sector_summary": sector_summary,
            "unmapped": unmapped,
            "lexicon": lexicon,
            # Live quotes when a run supplied them; last stored close
            # otherwise, flagged `from_cache` so the page can label it
            # rather than pass a three-day-old close off as today's.
            "market_data": market_data or cached_prices or None,
            "risk_data": risk_data or None,
            # Live history when a run supplied it; stored candles
            # otherwise. Previously this was None on any DB-only
            # rebuild and every chart vanished.
            "price_history": price_history_map or cached_history or None,
            "macro": {
                "snapshots": macro_snapshots or None,
                "indicators": macro_indicators or None,
                "fomc": fomc_meetings or None,
            },
            "source_summary": source_summary or None,
            "portfolio_result": portfolio_result if (portfolio_result and portfolio_result.get("trades_simulated")) else None,
        }

        # M08 (A9.4.7): freshness (stage names and timestamps only).
        data["meta"]["runs"] = self._collect_run_freshness(conn)
        data["meta"]["generated_by"] = data["meta"]["runs"]["generated_by"]
        data["meta"]["format_version"] = DASHBOARD_FORMAT_VERSION
        # M08 (A9.4.1): defence in depth -- no NEVER-class content leaves this
        # method, whatever a collector selected (EXPOSURE_MANIFEST.md).
        from src.safety.protected_content import PROTECTED_CONTENT_VERSION
        from src.safety.public_exposure import EXPOSURE_RULE_VERSION, sanitize_public_payload
        payload, withheld = sanitize_public_payload(data)
        payload["meta"]["protection"] = {"rule": PROTECTED_CONTENT_VERSION,
                                         "exposure_rule": EXPOSURE_RULE_VERSION,
                                         "withheld_items": sum(withheld.values())}
        return payload

    def save_report(self, html: str, path: str) -> None:
        """Write the generated HTML report to a file."""
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MarketLens Terminal</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@400;500;600;700;800&family=Fira+Code:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root {
  --ink:#201e1d; --bg:#f3f2f2; --bg2:#f8f4f4; --panel:#eae9e9;
  --line:#d7d3d3; --line-strong:#201e1d; --muted:#605d5d; --faint:#7d7979; --border-mid:#bab6b6;
  --accent:#ec3013; --accent-dark:#ae1800; --accent-darker:#7c1405; --accent-bg:#ffe0d9;
  --up:#00795a; --down:#ae1800; --mono:'Fira Code',ui-monospace,Menlo,monospace;
}
* { box-sizing:border-box; }
html,body { margin:0; padding:0; background:var(--bg); }
body { font-family:'Archivo',system-ui,sans-serif; color:var(--ink); -webkit-font-smoothing:antialiased; font-variant-numeric:tabular-nums; }
a { color:var(--accent-dark); text-decoration:none; }
a:hover { color:var(--accent); text-decoration:underline; }
button, select, input { font-family:'Archivo',sans-serif; }
table { border-collapse:collapse; width:100%; }
::selection { background:var(--accent-bg); }
.hidden { display:none !important; }

#header { display:flex; align-items:stretch; border-bottom:2px solid var(--line-strong); background:var(--bg); position:sticky; top:0; z-index:40; }
.brand { width:232px; flex:none; display:flex; align-items:center; gap:8px; padding:0 16px; border-right:2px solid var(--line-strong); height:56px; cursor:pointer; }
.brand .dot { width:12px; height:12px; background:var(--accent); flex:none; }
.brand .name { font-weight:800; font-size:15px; letter-spacing:-0.01em; }
.headbar { flex:1; display:flex; align-items:center; gap:16px; padding:0 16px; min-width:0; }
.search-wrap { position:relative; flex:1; max-width:460px; }
.search-wrap input { width:100%; height:34px; padding:0 46px 0 10px; border:2px solid var(--line-strong); background:var(--bg2); font-size:13px; color:var(--ink); border-radius:0; }
.search-wrap .kbd { position:absolute; right:8px; top:9px; font-size:10px; font-weight:700; color:var(--faint); letter-spacing:0.06em; pointer-events:none; }
.search-results { position:absolute; top:38px; left:0; right:0; background:var(--bg2); border:2px solid var(--line-strong); box-shadow:0 12px 32px rgba(45,43,43,0.22); max-height:420px; overflow:auto; z-index:50; }
.sr-group-head { display:flex; justify-content:space-between; padding:6px 10px; background:var(--panel); font-size:10px; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:var(--muted); }
.sr-item { display:flex; align-items:baseline; gap:10px; padding:7px 10px; font-size:13px; cursor:pointer; border-bottom:1px solid var(--line); }
.sr-item:hover { background:var(--accent-bg); }
.sr-item .k { font-weight:700; min-width:62px; }
.sr-item .n { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.sr-item .m { font-size:11px; color:var(--muted); }
.headbar-fill { flex:1; }
.headbar .lastrun { font-size:11px; line-height:1.35; color:var(--muted); text-align:right; }
.headbar .lastrun b { font-weight:700; color:var(--ink); }

#shell { display:flex; align-items:stretch; min-height:calc(100vh - 56px); }
#nav { width:232px; flex:none; border-right:2px solid var(--line-strong); padding:0 0 32px 0; background:var(--bg); }
.nav-group { border-bottom:1px solid var(--line); padding:12px 0 10px 0; }
.nav-group-label { padding:0 16px 8px 16px; font-size:10px; font-weight:700; letter-spacing:0.1em; text-transform:uppercase; color:var(--faint); }
.nav-item { display:flex; align-items:center; gap:8px; padding:7px 16px; font-size:13px; font-weight:500; cursor:pointer; color:var(--ink); }
.nav-item:hover { background:var(--accent-bg); }
.nav-item.active { background:var(--ink); color:var(--bg); font-weight:700; }
.nav-item .lbl { flex:1; min-width:0; }
.nav-item .tag { font-size:9px; font-weight:700; letter-spacing:0.06em; padding:1px 4px; background:var(--panel); color:var(--muted); }
.nav-item.active .tag { background:var(--accent); color:var(--bg); }
.nav-item.stub { opacity:0.55; }
.nav-note { padding:12px 16px; font-size:11px; line-height:1.5; color:var(--faint); }

#main { flex:1; min-width:0; padding:0 0 64px 0; }
.page-head { display:flex; align-items:flex-end; justify-content:space-between; gap:24px; padding:24px 24px 16px 24px; border-bottom:2px solid var(--line-strong); flex-wrap:wrap; }
.kicker { font-size:10px; font-weight:700; letter-spacing:0.12em; text-transform:uppercase; color:var(--faint); margin-bottom:6px; }
.page-head h1 { margin:0; font-size:30px; font-weight:800; letter-spacing:-0.02em; line-height:1.05; }
.stat-pill-row { display:flex; border:2px solid var(--line-strong); flex:none; }
.stat-pill { padding:6px 12px; }
.stat-pill + .stat-pill { border-left:2px solid var(--line-strong); }
.stat-pill .l { font-size:10px; letter-spacing:0.08em; text-transform:uppercase; color:var(--muted); }
.stat-pill .v { font-size:15px; font-weight:800; }

section.blk { border-bottom:2px solid var(--line-strong); }
.blk-head { display:flex; align-items:baseline; justify-content:space-between; padding:14px 24px 10px 24px; gap:12px; flex-wrap:wrap; }
.blk-head h2 { margin:0; font-size:13px; font-weight:800; letter-spacing:0.08em; text-transform:uppercase; }
.blk-note { font-size:11px; color:var(--muted); }
.blk-note.warn { color:var(--accent-dark); font-weight:700; }
.blk-body { border-top:1px solid var(--line); padding:16px 24px 20px 24px; }
.grid2 { display:grid; grid-template-columns:1fr 1fr; }
.grid2 > div:first-child { border-right:2px solid var(--line-strong); }
.grid32 { display:grid; grid-template-columns:3fr 2fr; }
.grid32 > div:first-child { border-right:2px solid var(--line-strong); }

.flowstrip { display:grid; grid-template-columns:repeat(9,1fr); border-top:1px solid var(--line); }
.flow-cell { padding:12px 12px 14px 12px; border-right:1px solid var(--line); }
.flow-cell .lbl { font-size:9px; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:var(--faint); margin-bottom:8px; }
.flow-cell .n { font-size:22px; font-weight:800; letter-spacing:-0.02em; line-height:1; }
.flow-cell .u { font-size:10px; color:var(--muted); margin-top:3px; }
.flow-cell .bartrack { height:4px; margin-top:10px; background:var(--line); }
.flow-cell .barfill { height:4px; background:var(--ink); }

.statgrid { display:grid; border-top:1px solid var(--line); }
.statgrid .cell { padding:12px; border-right:1px solid var(--line); }
.statgrid .cell:last-child { border-right:0; }
.statgrid .cell .n { font-size:20px; font-weight:800; letter-spacing:-0.02em; }
.statgrid .cell .l { font-size:10px; line-height:1.3; color:var(--muted); margin-top:4px; }

.barrow { display:grid; grid-template-columns:150px 1fr 46px; align-items:center; gap:10px; margin-bottom:7px; }
.barrow .lbl { font-size:12px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.barrow .track { height:10px; background:var(--line); }
.barrow .fill { display:block; height:10px; background:var(--ink); }
.barrow .val { font-size:12px; font-weight:700; text-align:right; }
.barrow.clickable { cursor:pointer; padding:2px 4px; margin:0 -4px 5px -4px; }
.barrow.clickable:hover { background:var(--accent-bg); }

.mono { font-family:var(--mono); }
p.copy { margin:0; font-size:12px; line-height:1.55; color:#444141; max-width:60ch; }
p.copy.wide { max-width:80ch; }

table.data { width:100%; font-size:12px; }
table.data th { padding:7px 24px; font-size:10px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; border-bottom:2px solid var(--line-strong); background:var(--panel); text-align:left; }
table.data th.r { text-align:right; }
table.data th:first-child, table.data td:first-child { padding-left:24px; }
table.data th:last-child, table.data td:last-child { padding-right:24px; }
table.data td { padding:8px; border-bottom:1px solid var(--line); }
table.data td.r { text-align:right; }
table.data tr.rowlink { cursor:pointer; }
table.data tr.rowlink:hover { background:#fff2ef; }
table.data tr.sel { background:var(--accent-bg); }

.pill { display:inline-block; font-size:10px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; padding:2px 5px; }
.pill.outline-up { border:1px solid var(--up); color:var(--up); }
.pill.solid { background:var(--ink); color:var(--bg); }
.pill.ghost { border:1px solid var(--border-mid); color:var(--border-mid); }
.pill.warn-outline { border:2px solid var(--accent); padding:3px 8px; }

.callout { border:2px solid var(--accent); padding:14px 16px; max-width:92ch; }
.callout .t { font-size:10px; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:var(--accent-dark); margin-bottom:6px; }
.hatched { border:1px solid var(--border-mid); background:repeating-linear-gradient(135deg,var(--panel) 0 6px,var(--bg) 6px 12px); padding:24px; }

.filterbar { display:flex; align-items:center; flex-wrap:wrap; gap:12px; padding:12px 24px; border-bottom:1px solid var(--line); }
.segbtns { display:flex; border:2px solid var(--line-strong); }
.segbtns button { height:28px; padding:0 12px; border:0; background:transparent; font-size:11px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; cursor:pointer; color:var(--ink); }
.segbtns button + button { border-left:2px solid var(--line-strong); }
.segbtns button.active { background:var(--ink); color:var(--bg); }
.field { height:32px; padding:0 10px; border:2px solid var(--line-strong); background:var(--bg2); font-size:12px; color:var(--ink); border-radius:0; }
.grow { flex:1; }

.regcard { border:2px solid var(--line-strong); padding:12px; }
.regcard .rc-top { display:flex; align-items:baseline; justify-content:space-between; margin-bottom:4px; }
.regcard .rc-key { font-size:12px; font-weight:800; font-family:var(--mono); }
.sector-tile { padding:12px 14px; border-right:1px solid var(--line); border-bottom:1px solid var(--line); cursor:pointer; }
.sector-tile:hover { background:var(--accent-bg); }
.sectorgrid { display:grid; grid-template-columns:repeat(4,1fr); border-top:1px solid var(--line); border-left:1px solid var(--line); }
@media (max-width:1100px) { .sectorgrid { grid-template-columns:repeat(2,1fr); } .grid2, .grid32 { grid-template-columns:1fr; } .grid2 > div:first-child, .grid32 > div:first-child { border-right:0; border-bottom:2px solid var(--line-strong); } .flowstrip { grid-template-columns:repeat(3,1fr); } }
@media (max-width:760px) { #nav { display:none; } .brand { width:auto; } }

.backbtn { height:28px; padding:0 12px; border:2px solid var(--line-strong); background:transparent; font-size:11px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; cursor:pointer; color:var(--ink); }
.backbtn:hover { background:var(--accent-bg); }
.aliaschip { font-size:12px; font-family:var(--mono); padding:3px 8px; border:2px solid var(--line-strong); display:inline-block; margin:0 6px 6px 0; }
.phrasechip { font-size:12px; font-family:var(--mono); padding:3px 8px; border:1px solid var(--border-mid); display:inline-block; margin:0 6px 6px 0; }
.unfired-chip { font-size:11px; font-family:var(--mono); padding:3px 8px; border:1px solid var(--accent); color:var(--accent-darker); display:inline-block; margin:0 6px 6px 0; }

.footer { border-top:2px solid var(--line-strong); padding:16px 24px; font-size:11px; line-height:1.6; color:var(--muted); max-width:90ch; }
.empty { color:var(--muted); font-size:12.5px; font-style:italic; padding:6px 0; }

/* --- Phase 13: the paper-mode indicator ---------------------------
   Deliberately loud and deliberately unremovable. Every number in the
   paper workspace is simulated, and a page showing equity, positions
   and fills without saying so would be indistinguishable at a glance
   from one showing a real account. The banner is sticky so it stays on
   screen however far the reader scrolls. */
.papermode { position:sticky; top:56px; z-index:40; display:flex; align-items:center; gap:12px;
  background:var(--accent); color:#fff; padding:9px 24px; border-bottom:2px solid var(--line-strong); }
.papermode .tagname { font-size:12px; font-weight:800; letter-spacing:0.14em; text-transform:uppercase;
  border:2px solid #fff; padding:2px 8px; flex:none; }
.papermode .msg { font-size:11.5px; line-height:1.4; }
.papermode .msg b { font-weight:800; }
.headbar .papertag { font-size:10px; font-weight:800; letter-spacing:0.1em; text-transform:uppercase;
  background:var(--accent); color:#fff; padding:3px 8px; margin-right:12px; }
.headbar .papertag.hidden { display:none; }
/* M08 Part B (addendum 2.3.6): the public notice, visible near the top of every view. */
.pubnotice { font-size:12px; line-height:1.4; padding:7px 16px; border-bottom:1px solid var(--line-strong); background:#fff4e0; color:#5a3d00; }
.pubnotice b { font-weight:800; }

/* --- Phase 14: the execution boundary -----------------------------
   The banner states what the phase cannot do, in the same place every
   time. A workspace showing brokers, accounts and orders reads at a
   glance like one attached to a real account without it. */
.xbanner { position:sticky; top:56px; z-index:40; display:flex; align-items:center; gap:12px;
  background:var(--ink); color:var(--bg); padding:9px 24px; border-bottom:2px solid var(--accent); }
.xbanner .tagname { font-size:12px; font-weight:800; letter-spacing:0.14em; text-transform:uppercase;
  background:var(--accent); color:#fff; padding:2px 8px; flex:none; }
.xbanner .msg { font-size:11.5px; line-height:1.4; }
.xbanner .msg b { font-weight:800; }
.envrow { display:flex; gap:8px; flex-wrap:wrap; padding:12px 24px; border-bottom:1px solid var(--line); }
.envchip { font-size:10px; font-weight:700; letter-spacing:0.07em; text-transform:uppercase;
  border:2px solid var(--line-strong); padding:4px 9px; }
.envchip.on { background:var(--ink); color:var(--bg); }
.envchip.off { opacity:0.5; }
.envchip.danger { border-color:var(--accent); color:var(--accent-dark); }
.xstate { font-size:10px; font-weight:700; letter-spacing:0.05em; text-transform:uppercase;
  padding:2px 6px; border:1px solid currentColor; white-space:nowrap; }
.pp-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); border-top:1px solid var(--line); }
.pp-hstate { display:inline-block; width:8px; height:8px; margin-right:6px; }
</style>
</head>
<body>
<div id="header">
  <div class="brand" onclick="MLGo('overview')">
    <span class="dot"></span><span class="name">MarketLens</span>
  </div>
  <div class="headbar">
    <div class="search-wrap">
      <input id="ml-search-input" type="text" placeholder="Cauta companii, instrumente, sectoare, tipuri de eveniment..." oninput="MLSearchInput(this.value)" onfocus="MLSearchOpen(true)">
      <span class="kbd">/</span>
      <div id="ml-search-results" class="search-results hidden"></div>
    </div>
    <div class="headbar-fill"></div>
    <span class="papertag hidden" id="ml-papertag">Paper mode &middot; simulat</span>
    <div class="lastrun" id="ml-lastrun"></div>
  </div>
</div>
<div id="ml-public-notice" class="pubnotice"><b>Cercetare experimentala.</b> Continut de cercetare generat de modele experimentale care nu bat baseline-urile simple. <b>Nu este o recomandare de investitii.</b></div>
<div id="shell">
  <nav id="nav"></nav>
  <main id="main"></main>
</div>

<script>
(function () {
  "use strict";
  var D = __DATA_JSON__;

  // ---------------------------------------------------------------
  // M08 Part B (owner decisions P6, P8, P10, P11): sections moved to the
  // owner view are ABSENT from the public payload (listed in
  // D.meta.public_view.unpublished). They are normalised to empty values
  // here, so every view renders; where moved data would have been, a view
  // shows UNPUB instead of a panel. Older payloads carry every section and
  // no list, and render as before.
  // ---------------------------------------------------------------
  var UNPUBLISHED = (D.meta && D.meta.public_view && D.meta.public_view.unpublished) || [];
  function unpublished(path) { return UNPUBLISHED.indexOf(path) !== -1; }
  var UNPUB_TEXT = "Nepublicat pe pagina publica: aceste detalii sunt doar in vizualizarea locala a proprietarului.";
  var UNPUB = '<div class="empty">' + UNPUB_TEXT + '</div>';
  function emptyRow(cols, path, fallback) {
    return '<tr><td colspan="' + cols + '" class="empty">' + (unpublished(path) ? UNPUB_TEXT : fallback) + '</td></tr>';
  }
  (function normaliseAbsentSections() {
    ["current_recs", "rec_index"].forEach(function (k) { if (!D[k] || typeof D[k] !== "object") D[k] = {}; });
    ["portfolio", "constraints", "backtests", "paper", "execution", "broker_detail", "operations"].forEach(function (k) {
      if (!D[k] || typeof D[k] !== "object") D[k] = { available: false, unpublished: true };
    });
    if (!D.tradingloop || typeof D.tradingloop !== "object") {
      D.tradingloop = { available: false, unpublished: true, reason: UNPUB_TEXT };
    }
    [["signals", "recent"], ["outcomes", "recent"], ["outcomes", "by_instrument"], ["attribution", "recent"],
     ["attribution", "review"], ["memory", "recent"], ["memory", "instrument_memory"], ["memory", "top_patterns"],
     ["legacy", "recent"], ["legacy", "portfolio_history"]].forEach(function (p) {
      if (D[p[0]] && typeof D[p[0]] === "object" && !Array.isArray(D[p[0]][p[1]])) D[p[0]][p[1]] = [];
    });
  })();

  // ---------------------------------------------------------------
  // small helpers
  // ---------------------------------------------------------------
  function esc(v) {
    if (v === null || v === undefined) return "";
    return String(v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function fmtNum(n, digits) {
    if (n === null || n === undefined) return "—";
    return Number(n).toLocaleString("ro-RO", { maximumFractionDigits: digits === undefined ? 0 : digits, minimumFractionDigits: digits === undefined ? 0 : digits });
  }
  function fmtPct(x, digits) {
    if (x === null || x === undefined) return "—";
    return (x * 100).toFixed(digits === undefined ? 1 : digits) + "%";
  }
  function fmtSignedPct(x, digits) {
    if (x === null || x === undefined) return "—";
    var v = x * 100;
    return (v >= 0 ? "+" : "") + v.toFixed(digits === undefined ? 2 : digits) + "%";
  }
  function fmtDate(s) { return s ? esc(String(s).slice(0, 16)).replace("T", " ") : "—"; }
  function cap(s) { return s === null || s === undefined ? "—" : String(s); }

  function barRows(pairs, valueFmt) {
    valueFmt = valueFmt || function (v) { return fmtNum(v); };
    if (!pairs || !pairs.length) return '<div class="empty">Fara date.</div>';
    var max = Math.max.apply(null, pairs.map(function (p) { return p[1] || 0; })) || 1;
    return pairs.map(function (p) {
      var pct = (100 * (p[1] || 0) / max).toFixed(1);
      return '<div class="barrow"><div class="lbl mono">' + esc(p[0]) + '</div>' +
        '<div class="track"><span class="fill" style="width:' + pct + '%"></span></div>' +
        '<div class="val">' + valueFmt(p[1]) + '</div></div>';
    }).join("");
  }

  function statPillRow(pills) {
    return '<div class="stat-pill-row">' + pills.map(function (p) {
      return '<div class="stat-pill"><div class="l">' + esc(p[0]) + '</div><div class="v">' + esc(p[1]) + '</div></div>';
    }).join("") + '</div>';
  }

  function pageHead(kicker, title, pills) {
    return '<div class="page-head"><div><div class="kicker">' + esc(kicker) + '</div><h1>' + esc(title) + '</h1></div>' +
      (pills ? statPillRow(pills) : "") + '</div>';
  }

  function blk(title, note, bodyHtml, noteClass) {
    return '<section class="blk"><div class="blk-head"><h2>' + esc(title) + '</h2>' +
      (note ? '<span class="blk-note' + (noteClass ? " " + noteClass : "") + '">' + note + '</span>' : "") +
      '</div><div class="blk-body">' + bodyHtml + '</div></section>';
  }

  // Phase 18 / NEW-01. One definition of what a model status looks
  // like, used by the model cards, the signal rows and the detail
  // panel, so the three cannot end up disagreeing about whether a
  // model is approved.
  var MODEL_STATUS_LABEL = {
    active:    ["VALIDAT", "#00795a", "model promovat de un om dupa ce a trecut pragul de calitate"],
    evaluated: ["EXPERIMENTAL", "#ae6c00", "model masurat dar nepromovat — rezultat de cercetare, nu de productie"],
    trained:   ["NEEVALUAT", "#8a8a8a", "model antrenat dar neevaluat — nu poate fi judecat"],
    draft:     ["SCHITA", "#8a8a8a", "model incomplet"],
    degraded:  ["DEGRADAT", "#ae1800", "a fost activ; dovezile ulterioare l-au retras"],
    retired:   ["RETRAS", "#8a8a8a", "inlocuit de un model mai bun; pastrat pentru audit"]
  };

  function modelStatusPill(status, size) {
    var entry = MODEL_STATUS_LABEL[String(status || "").toLowerCase()];
    if (!entry) return "";
    return '<span class="pill" title="' + esc(entry[2]) + '" style="border:1px solid ' +
      entry[1] + ';color:' + entry[1] + ';font-size:' + (size || 10) + 'px;padding:2px 6px;">' +
      entry[0] + '</span>';
  }

  // s[10] is the status of the model that produced this signal.
  // Anything that is not 'active' means the reader must not treat the
  // number as a validated claim.
  function signalIsExperimental(s) {
    return String(s[10] || "").toLowerCase() !== "active";
  }

  function signalLabel(s) {
    // s[8] company name, s[9] ticker, s[1] instrument_id.
    // The id is the fallback, not the default: it is a storage key, and
    // "us_and_intl-brk.b" tells a reader which bucket the row lives in
    // rather than that this is Berkshire Hathaway.
    var name = s[8], ticker = s[9];
    if (name && ticker) return esc(name) + ' <span class="mono" style="color:var(--muted);font-weight:400;">' + esc(ticker) + '</span>';
    if (name) return esc(name);
    return '<span class="mono">' + esc(s[1]) + '</span>';
  }

  function sparkline(series, width, height) {
    width = width || 160; height = height || 28;
    var vals = series.map(function (p) { return p.close !== undefined ? p.close : p; }).filter(function (v) { return v !== null && v !== undefined; });
    if (vals.length < 2) return "";
    var min = Math.min.apply(null, vals), max = Math.max.apply(null, vals);
    var range = (max - min) || 1;
    var up = vals[vals.length - 1] >= vals[0];
    var pts = vals.map(function (v, i) {
      var x = (i / (vals.length - 1)) * width;
      var y = height - ((v - min) / range) * height;
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    return '<svg viewBox="0 0 ' + width + ' ' + height + '" width="100%" height="' + height + '" preserveAspectRatio="none" style="display:block;margin-top:8px;">' +
      '<polyline points="' + pts + '" fill="none" stroke="' + (up ? "#00795a" : "#ae1800") + '" stroke-width="1.5"></polyline></svg>';
  }

  // ---------------------------------------------------------------
  // Phase 11 — portfolio and risk
  // ---------------------------------------------------------------
  var PF = D.portfolio || { available: false };
  var PF_LIST = PF.portfolios || [];
  var PF_COUNT = PF_LIST.length;

  function pfSelected() {
    // The route parameter selects a book; with one portfolio (the
    // common case) it is implicit.
    if (!PF_COUNT) return null;
    var id = state.param;
    if (id && PF.detail && PF.detail[id]) return { id: id, d: PF.detail[id] };
    var first = PF_LIST[0].id;
    return PF.detail && PF.detail[first] ? { id: first, d: PF.detail[first] } : null;
  }

  var STATE_LABEL = {
    approved: "APROBAT", reduced: "REDUS", rejected: "RESPINS",
    requires_review: "NECESITA REVIZUIRE", insufficient_data: "DATE INSUFICIENTE"
  };
  var STATE_COLOR = {
    approved: "var(--up)", reduced: "var(--up)", rejected: "var(--accent-dark)",
    requires_review: "var(--accent-dark)", insufficient_data: "var(--faint)"
  };

  var RISK_TAG = (function () {
    var sel = PF_COUNT ? (PF.detail || {})[PF_LIST[0].id] : null;
    if (!sel || !sel.decision) return "0";
    var n = (sel.decision.violations || []).filter(function (v) { return !v.remediated; }).length;
    return String(n);
  })();

  function pfMoney(v, currency) {
    if (v === null || v === undefined) return "—";
    return fmtNum(v, 2) + (currency ? " " + currency : "");
  }

  function pfEmptyState() {
    if (!PF.available) {
      return blk("Portofoliu", "Faza 11",
        '<div class="callout"><b>Tabelele Fazei 11 nu exista in aceasta baza de date.</b>' +
        '<p>Motorul de portofoliu si risc este implementat, dar schema nu a fost inca creata aici. ' +
        'Ruleaza <span class="mono">python scripts/evaluate_portfolio_risk.py --portfolio &lt;nume&gt; --create</span> ' +
        'pentru a crea tabelele si a declara un portofoliu.</p></div>');
    }
    return blk("Portofoliu", "niciun portofoliu declarat",
      '<div class="callout"><b>Niciun portofoliu nu este declarat inca.</b>' +
      '<p>Aceasta nu este o eroare si nu exista date simulate afisate in loc. ' +
      'Motorul de risc (Faza 11) este complet functional, dar opereaza doar pe pozitii ' +
      'declarate explicit — nu inventeaza un portofoliu.</p>' +
      '<p>Pentru a declara unul:</p>' +
      '<div class="mono" style="margin-top:8px;font-size:11px;background:var(--panel);padding:10px;">' +
      'python scripts/evaluate_portfolio_risk.py --portfolio meu --create --cash 100000</div>' +
      '<p style="margin-top:10px;">Odata ce exista pozitii, aceasta pagina arata expunerea reala, ' +
      'ponderile, P&amp;L nerealizat si verdictul motorului de risc.</p></div>');
  }

  function pfQualityCallouts(s) {
    var out = "";
    if (!s.complete) {
      out += '<div class="callout"><b>Instantaneu incomplet.</b> ' +
        esc((s.unvalued || []).length) + ' pozitie(i) nu au avut pret la ancora: ' +
        '<span class="mono">' + esc((s.unvalued || []).join(", ")) + '</span>. ' +
        'Capitalul propriu este subevaluat, deci fiecare pondere calculata fata de el este ' +
        'supraevaluata — motorul de risc refuza sa aprobe in aceasta stare.</div>';
    }
    if (s.stale) {
      out += '<div class="callout"><b>Preturi invechite.</b> Cel putin o pozitie a fost ' +
        'evaluata pe baza unei lumanari mai vechi decat limita de prospetime. Valoarea este ' +
        'afisata, dar marcata — o decizie de risc pe date invechite nu este aprobata.</div>';
    }
    if (s.multi_currency) {
      out += '<div class="callout"><b>Mai multe valute.</b> Nu exista date FX in acest sistem, ' +
        'deci totalurile de mai jos aduna unitati diferite. Sunt afisate exact asa cum sunt, ' +
        'fara curs inventat.</div>';
    }
    return out;
  }

  function viewPortfolio() {
    var sel = pfSelected();
    if (!sel) return pageHead("Portofoliu", "Portofoliu") + pfEmptyState();

    var d = sel.d, s = d.snapshot;
    var html = pageHead("Portofoliu - stare curenta", sel.id, [
      ["Capital propriu", pfMoney(s.equity, s.currency)],
      ["Pozitii", String((d.positions || []).length)]
    ]);

    if (PF_COUNT > 1) {
      html += '<div class="filterbar"><div class="segbtns">' + PF_LIST.map(function (p) {
        return '<button class="' + (p.id === sel.id ? "on" : "") + '" onclick="MLGo(\'portfolio\',\'' +
          esc(p.id) + '\')">' + esc(p.name) + '</button>';
      }).join("") + '</div></div>';
    }

    var q = pfQualityCallouts(s);
    if (q) html += blk("Calitatea datelor", "verificari de integritate", q, "warn");

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(6,1fr);">' +
      '<div class="cell"><div class="n">' + pfMoney(s.equity) + '</div><div class="l">capital propriu (' + esc(s.currency) + ')</div></div>' +
      '<div class="cell"><div class="n">' + pfMoney(s.cash) + '</div><div class="l">numerar</div></div>' +
      '<div class="cell"><div class="n">' + pfMoney(s.gross) + '</div><div class="l">expunere bruta</div></div>' +
      '<div class="cell"><div class="n">' + pfMoney(s.net) + '</div><div class="l">expunere neta</div></div>' +
      '<div class="cell"><div class="n">' + (s.leverage === null || s.leverage === undefined ? "—" : Number(s.leverage).toFixed(2) + "x") + '</div><div class="l">levier</div></div>' +
      '<div class="cell"><div class="n" style="color:' + ((s.unrealized || 0) >= 0 ? "var(--up)" : "var(--down)") + '">' +
        pfMoney(s.unrealized) + '</div><div class="l">P&amp;L nerealizat</div></div>' +
      '</div></section>';

    // --- positions ---
    var rows = (d.positions || []).map(function (p) {
      var statusPill = p.status === "valued"
        ? ''
        : '<span class="pill warn-outline">' + esc(p.status === "stale_price" ? "invechit" : "fara pret") + '</span>';
      return '<tr>' +
        '<td class="mono">' + esc(p.instrument_id) + '</td>' +
        '<td class="r">' + fmtNum(p.quantity, 4) + '</td>' +
        '<td class="r">' + (p.entry === null ? "—" : fmtNum(p.entry, 2)) + '</td>' +
        '<td class="r">' + (p.price === null ? "—" : fmtNum(p.price, 2)) + '</td>' +
        '<td class="r">' + pfMoney(p.market_value) + '</td>' +
        '<td class="r">' + fmtPct(p.weight, 2) + '</td>' +
        '<td class="r" style="color:' + ((p.unrealized || 0) >= 0 ? "var(--up)" : "var(--down)") + '">' +
          pfMoney(p.unrealized) + '</td>' +
        '<td>' + statusPill + '</td></tr>';
    }).join("");

    html += blk("Pozitii", String((d.positions || []).length) + " detinute",
      rows
        ? '<table class="data"><thead><tr><th>Instrument</th><th class="r">Cantitate</th>' +
          '<th class="r">Pret intrare</th><th class="r">Pret curent</th><th class="r">Valoare</th>' +
          '<th class="r">Pondere</th><th class="r">P&amp;L</th><th>Stare</th></tr></thead><tbody>' +
          rows + '</tbody></table>'
        : '<div class="empty">Portofoliu gol - doar numerar.</div>');

    // --- allocation ---
    var allocBlocks = "";
    ["sector", "asset_class", "currency"].forEach(function (dim) {
      var ex = (d.exposures || {})[dim];
      if (!ex || !ex.buckets.length) return;
      var pairs = ex.buckets.map(function (b) { return [b.label + " (" + b.count + ")", b.weight || 0]; });
      var note = ex.unclassified_count
        ? '<span class="blk-note warn">' + ex.unclassified_count + ' neclasificat(e)</span>' : "";
      allocBlocks += '<div><div class="blk-head"><h2>' +
        esc({ sector: "Alocare pe sector", asset_class: "Pe clasa de activ", currency: "Pe valuta" }[dim]) +
        '</h2>' + note + '</div><div class="blk-body">' +
        barRows(pairs, function (v) { return fmtPct(v, 1); }) + '</div></div>';
    });
    if (allocBlocks) {
      html += '<section class="blk"><div class="grid2">' + allocBlocks + '</div></section>';
    }

    html += blk("Provenienta", "de unde vine fiecare cifra",
      '<div class="copy"><p>Preturile provin exclusiv din <span class="mono">price_candle_cache</span> ' +
      '(lumanari deja stocate), niciodata dintr-un apel live — de aceea aceeasi stare poate fi ' +
      'recalculata identic mai tarziu. Sectorul vine din lantul canonic ' +
      '<span class="mono">instruments -> securities -> companies -> sectors</span>, nu din ' +
      'potrivirea pe cuvinte-cheie.</p>' +
      '<p>Ancora: <span class="mono">' + fmtDate(s.as_of) + '</span>. ' +
      'Nicio lumanare de dupa aceasta data nu este citita.</p></div>');

    return html;
  }

  function viewRisk() {
    var sel = pfSelected();
    if (!sel) {
      return pageHead("Risc", "Motorul de risc") +
        blk("Stare", "Faza 11",
          '<div class="callout"><b>Niciun portofoliu de evaluat.</b>' +
          '<p>Motorul de risc este implementat si testat, dar nu are pe ce sa opereze pana cand ' +
          'nu este declarat un portofoliu. Limitele active sunt afisate mai jos.</p></div>') +
        riskConstraintsBlock();
    }

    var d = sel.d, m = d.metrics, dec = d.decision;
    var color = STATE_COLOR[dec.state] || "var(--muted)";

    var html = pageHead("Risc - decizie", sel.id, [
      ["Verdict", STATE_LABEL[dec.state] || dec.state],
      ["Limite", dec.constraint_version]
    ]);

    html += '<section class="blk"><div class="blk-body">' +
      '<div style="border:2px solid ' + color + ';padding:14px 16px;">' +
      '<div style="font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:' + color + ';">' +
      esc(STATE_LABEL[dec.state] || dec.state) + '</div>' +
      '<div style="font-size:15px;font-weight:700;margin-top:6px;">' + esc(dec.summary) + '</div>' +
      '<div class="mono" style="font-size:11px;color:var(--muted);margin-top:8px;">' +
      esc(dec.id) + ' - motor ' + esc(dec.engine_version) + ' / limite ' + esc(dec.constraint_version) +
      '</div></div></div></section>';

    // --- violations ---
    var vrows = (dec.violations || []).map(function (v) {
      var sev = v.remediated
        ? '<span class="pill ghost">remediat</span>'
        : (v.severity === "hard" ? '<span class="pill" style="background:var(--accent-dark);color:var(--bg);">HARD</span>'
                                 : '<span class="pill warn-outline">soft</span>');
      return '<tr><td>' + sev + '</td>' +
        '<td class="mono">' + esc(v.constraint_id) + '</td>' +
        '<td>' + esc(v.applies_to || "-") + '</td>' +
        '<td class="r">' + (v.current === null ? "—" : fmtPct(v.current, 2)) + '</td>' +
        '<td class="r"><b>' + (v.observed === null ? "—" : fmtPct(v.observed, 2)) + '</b></td>' +
        '<td class="r">' + (v.limit === null ? "—" : fmtPct(v.limit, 2)) + '</td></tr>';
    }).join("");

    html += blk("Limite incalcate", (dec.violations || []).length + " total",
      vrows
        ? '<table class="data"><thead><tr><th>Severitate</th><th>Limita</th><th>Se aplica la</th>' +
          '<th class="r">Curent</th><th class="r">Proiectat</th><th class="r">Prag</th></tr></thead>' +
          '<tbody>' + vrows + '</tbody></table>'
        : '<div class="empty">Nicio limita incalcata.</div>');

    // --- metrics ---
    function metricCell(label, value, note) {
      return '<div class="cell"><div class="n">' + value + '</div><div class="l">' + esc(label) +
        (note ? '<br><span style="color:var(--faint);">' + esc(note) + '</span>' : "") + '</div></div>';
    }
    html += '<section class="blk"><div class="blk-head"><h2>Metrici de risc</h2>' +
      '<span class="blk-note">masurate pe istoricul stocat, nu prognoze</span></div>' +
      '<div class="statgrid" style="grid-template-columns:repeat(4,1fr);">' +
      metricCell("volatilitate anualizata",
        m.volatility_insufficient ? "—" : fmtPct(m.volatility, 1),
        m.volatility_insufficient ? m.volatility_note : m.volatility_obs + " observatii") +
      metricCell("VaR " + fmtPct(m.var_confidence, 0) + " (1 zi)",
        m.var_insufficient ? "—" : fmtPct(m.var, 2),
        m.var_insufficient ? m.var_note : "istoric, din capital propriu") +
      metricCell("expected shortfall",
        m.var_insufficient ? "—" : fmtPct(m.es, 2),
        m.var_insufficient ? "" : "pierderea medie dincolo de VaR") +
      metricCell("drawdown maxim",
        m.drawdown_insufficient ? "—" : fmtPct(m.max_drawdown, 2),
        m.drawdown_insufficient ? "necesita istoric de instantanee" : "din instantanee reale") +
      '</div><div class="statgrid" style="grid-template-columns:repeat(4,1fr);">' +
      metricCell("HHI (concentrare)", m.hhi === null ? "—" : Number(m.hhi).toFixed(4),
        "fata de capitalul propriu") +
      metricCell("largime efectiva",
        m.effective_positions === null ? "—" : Number(m.effective_positions).toFixed(2),
        "pozitii echivalente, din partea investita") +
      metricCell("cea mai mare pozitie", fmtPct(m.largest_weight, 2),
        m.largest_instrument || "") +
      metricCell("corelatie medie",
        m.avg_correlation === null ? "—" : Number(m.avg_correlation).toFixed(3),
        m.correlation_pairs + " perechi, " + m.correlation_thin + " prea subtiri") +
      '</div></section>';

    if ((m.correlated_pairs || []).length) {
      html += blk("Perechi puternic corelate", "se misca impreuna",
        '<div class="copy"><p>Aceste pozitii nu diversifica atat cat sugereaza numarul lor.</p></div>' +
        '<table class="data"><thead><tr><th>Instrument A</th><th>Instrument B</th>' +
        '<th class="r">Corelatie</th></tr></thead><tbody>' +
        m.correlated_pairs.map(function (p) {
          return '<tr><td class="mono">' + esc(p[0]) + '</td><td class="mono">' + esc(p[1]) +
            '</td><td class="r"><b>' + Number(p[2]).toFixed(2) + '</b></td></tr>';
        }).join("") + '</tbody></table>', "warn");
    }

    // --- audit: what ran, what did not ---
    var skipped = dec.skipped || {};
    var skippedKeys = Object.keys(skipped);
    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Verificari efectuate</h2><span class="blk-note">' +
      (dec.evaluated || []).length + '</span></div><div class="blk-body">' +
      ((dec.evaluated || []).length
        ? '<div style="display:flex;flex-wrap:wrap;gap:6px;">' + dec.evaluated.map(function (s) {
            return '<span class="phrasechip mono">' + esc(s) + '</span>'; }).join("") + '</div>'
        : '<div class="empty">Nicio verificare nu a rulat.</div>') +
      '</div></div>' +
      '<div><div class="blk-head"><h2>Verificari care nu au putut rula</h2><span class="blk-note' +
      (skippedKeys.length ? ' warn' : '') + '">' + skippedKeys.length + '</span></div><div class="blk-body">' +
      (skippedKeys.length
        ? skippedKeys.map(function (k) {
            return '<div style="border-bottom:1px solid var(--line);padding:6px 0;font-size:12px;">' +
              '<span class="mono"><b>' + esc(k) + '</b></span><br>' +
              '<span style="color:var(--muted);">' + esc(skipped[k]) + '</span></div>'; }).join("")
        : '<div class="empty">Toate verificarile aplicabile au rulat.</div>') +
      '</div></div></section>';

    if ((dec.reasons || []).length) {
      html += blk("Rationament", "de ce acest verdict",
        '<div class="copy">' + dec.reasons.map(function (r) {
          return '<p>- ' + esc(r) + '</p>'; }).join("") + '</div>');
    }

    html += blk("Intentii de ordin", d.intents + " generate",
      '<div class="copy"><p>O intentie de ordin este o <b>inregistrare inerta</b>: descrie ce ' +
      '<i>ar fi</i> instruit daca ar exista un nivel de executie. Nu are cont, broker, bursa sau ' +
      'identificator de ordin, si nimic din aceasta faza nu o poate transmite nicaieri. ' +
      'Integrarea Interactive Brokers apartine Fazei 15.</p></div>');

    html += riskConstraintsBlock();
    return html;
  }

  function riskConstraintsBlock() {
    var C = D.constraints || { available: false };
    if (!C.available) {
      return blk("Limite de risc", "neconfigurate",
        '<div class="empty">Setul de limite nu a fost inca scris in baza de date. ' +
        'Prima rulare a evaluatorului il creeaza din valorile implicite.</div>');
    }
    var rows = C.constraints.filter(function (c) { return c.enabled; }).map(function (c) {
      var bound = c.max !== null && c.max !== undefined
        ? "max " + Number(c.max).toFixed(2)
        : "min " + Number(c.min).toFixed(2);
      return '<tr><td>' + (c.severity === "hard"
          ? '<span class="pill solid">HARD</span>'
          : '<span class="pill ghost">soft</span>') + '</td>' +
        '<td class="mono">' + esc(c.id) + '</td>' +
        '<td class="mono">' + esc(c.scope) + '</td>' +
        '<td class="r mono">' + esc(bound) + '</td>' +
        '<td style="color:var(--muted);font-size:11px;">' + esc(c.description) + '</td></tr>';
    }).join("");

    return blk("Limite active",
      'set <span class="mono">' + esc((C.constraints[0] || {}).version || "v1") +
      '</span> - stare ' + esc(C.trading_state),
      '<table class="data"><thead><tr><th>Severitate</th><th>Identificator</th><th>Domeniu</th>' +
      '<th class="r">Prag</th><th>Ce protejeaza</th></tr></thead><tbody>' + rows + '</tbody></table>');
  }

  // ---------------------------------------------------------------
  // Phase 12 — backtesting
  // ---------------------------------------------------------------
  var PP = D.paper || { available: false, is_paper: true };
  var PP_SESSIONS = PP.sessions || [];

  var PP_HEALTH_COLOR = {
    healthy: "var(--up)", degraded: "#b07000", stale: "#b07000",
    failed: "var(--accent-dark)", paused: "var(--muted)"
  };
  var PP_FRESH_LABEL = {
    fresh: "proaspete", aging: "in imbatranire", stale: "invechite",
    invalid: "invalide", unavailable: "indisponibile"
  };

  var XE = D.execution || { available: false, live_execution: false };
  var XE_BROKERS = XE.brokers || [];
  var XE_ORDERS = XE.orders || [];

  var XSTATE_COLOR = {
    filled: "var(--up)", partially_filled: "var(--up)",
    working: "var(--ink)", acknowledged: "var(--ink)", submitted: "var(--ink)",
    approved: "var(--muted)", validating: "var(--muted)", created: "var(--muted)",
    submitting: "var(--muted)",
    rejected: "var(--accent-dark)", failed: "var(--accent-dark)",
    cancelled: "var(--muted)", expired: "var(--muted)",
    unknown: "#b07000", reconciliation_required: "#b07000"
  };

  var BT = D.backtests || { available: false };
  var BT_RUNS = BT.runs || [];

  function btSelected() {
    if (!BT_RUNS.length) return null;
    var id = state.param;
    if (id && BT.detail && BT.detail[id]) return { id: id, d: BT.detail[id] };
    var first = BT_RUNS[0].run_id;
    return BT.detail && BT.detail[first] ? { id: first, d: BT.detail[first] } : null;
  }

  var BT_STATE_COLOR = {
    completed: "var(--up)", completed_with_warnings: "var(--accent-dark)",
    failed: "var(--accent-dark)", cancelled: "var(--faint)", running: "var(--muted)"
  };

  function btQualityBand(score) {
    if (score === null || score === undefined) return "neevaluat";
    if (score >= 0.75) return "puternic";
    if (score >= 0.5) return "moderat";
    if (score >= 0.25) return "slab";
    return "foarte slab";
  }

  function btEmptyState() {
    if (!BT.available) {
      return blk("Backtesting", "Faza 12",
        '<div class="callout"><b>Tabelele Fazei 12 nu exista in aceasta baza de date.</b>' +
        '<p>Motorul de backtesting este implementat, dar schema nu a fost creata aici. ' +
        'Ruleaza <span class="mono">python scripts/run_backtest.py</span> pentru a o crea ' +
        'si a inregistra prima rulare.</p></div>');
    }
    return blk("Backtesting", "nicio rulare inregistrata",
      '<div class="callout"><b>Niciun backtest nu a fost rulat inca.</b>' +
      '<p>Aceasta nu este o eroare si nu se afiseaza rezultate simulate in loc. ' +
      'Motorul reia intregul lant de decizie istoric — semnal, risc, alocare, ' +
      'executie simulata — dar nu inventeaza nimic.</p>' +
      '<div class="mono" style="margin-top:8px;font-size:11px;background:var(--panel);padding:10px;">' +
      'python scripts/run_backtest.py --name prima-rulare</div>' +
      '<p style="margin-top:10px;"><b>Atentie:</b> toate semnalele stocate in aceasta baza ' +
      'sunt <i>suprimate</i> (incredere scazuta, predictii invechite, esantion mic), deci o ' +
      'rulare reala produce zero tranzactii si raporteaza exact asta. Foloseste ' +
      '<span class="mono">--synthetic-signals</span> pentru a testa mecanismul — dar acele ' +
      'rulari nu spun nimic despre vreo strategie.</p></div>');
  }

  function viewBacktests() {
    var sel = btSelected();
    if (!sel) return pageHead("Backtesting", "Backtesting") + btEmptyState();

    var d = sel.d, m = d.metrics || {}, un = d.unavailable || {};
    var run = null;
    for (var i = 0; i < BT_RUNS.length; i++) {
      if (BT_RUNS[i].run_id === sel.id) { run = BT_RUNS[i]; break; }
    }
    run = run || BT_RUNS[0];

    var html = pageHead("Backtesting - simulare istorica", run.backtest_id || sel.id, [
      ["Verdict", (run.status || "").toUpperCase().replace(/_/g, " ")],
      ["Tranzactii", String(m.total_trades === undefined ? 0 : Math.round(m.total_trades))]
    ]);

    if (BT_RUNS.length > 1) {
      html += '<div class="filterbar"><div class="segbtns">' + BT_RUNS.slice(0, 8).map(function (r) {
        return '<button class="' + (r.run_id === sel.id ? "on" : "") +
          '" onclick="MLGo(\'backtests\',\'' + esc(r.run_id) + '\')">' +
          esc((r.run_id || "").slice(4, 12)) + '</button>';
      }).join("") + '</div></div>';
    }

    // --- status banner ---
    var color = BT_STATE_COLOR[run.status] || "var(--muted)";
    html += '<section class="blk"><div class="blk-body">' +
      '<div style="border:2px solid ' + color + ';padding:14px 16px;">' +
      '<div style="font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:' + color + ';">' +
      esc((run.status || "").replace(/_/g, " ")) + '</div>' +
      '<div style="font-size:14px;margin-top:6px;">' +
      esc(fmtDate(run.period ? run.period[0] : "")) + ' &rarr; ' +
      esc(fmtDate(run.period ? run.period[1] : "")) + ' &middot; ' +
      esc(run.observations || 0) + ' observatii &middot; ' +
      esc(d.orders || 0) + ' ordine</div>' +
      '<div class="mono" style="font-size:11px;color:var(--muted);margin-top:8px;">' +
      esc(sel.id) + ' &middot; amprenta ' + esc(run.fingerprint || "") + '</div>' +
      '</div></div></section>';

    // --- headline metrics ---
    function cell(label, value, note) {
      return '<div class="cell"><div class="n">' + value + '</div><div class="l">' +
        esc(label) + (note ? '<br><span style="color:var(--faint);">' + esc(note) + '</span>' : "") +
        '</div></div>';
    }
    function num(v, digits) {
      return (v === null || v === undefined) ? "—" : Number(v).toFixed(digits === undefined ? 2 : digits);
    }
    html += '<section class="blk"><div class="blk-head"><h2>Performanta</h2>' +
      '<span class="blk-note">masurata pe seria simulata, nu o prognoza</span></div>' +
      '<div class="statgrid" style="grid-template-columns:repeat(5,1fr);">' +
      cell("randament total", fmtPct(m.total_return, 2)) +
      cell("CAGR", fmtPct(m.cagr, 2)) +
      cell("volatilitate", fmtPct(m.volatility, 1), un.volatility || "") +
      cell("Sharpe", num(m.sharpe), un.sharpe || "") +
      cell("drawdown maxim", fmtPct(m.max_drawdown, 2), un.max_drawdown || "") +
      '</div><div class="statgrid" style="grid-template-columns:repeat(5,1fr);">' +
      cell("rata de castig", fmtPct(m.win_rate, 1)) +
      cell("profit factor", num(m.profit_factor), un.profit_factor || "") +
      cell("rulaj", num(m.turnover) + "x", "anualizat " + num(m.annualized_turnover) + "x") +
      cell("costuri", num(m.total_costs), "comision") +
      cell("slippage", num(m.total_slippage), "cost de executie") +
      '</div></section>';

    // --- benchmark ---
    if (m.benchmark_return !== null && m.benchmark_return !== undefined) {
      html += '<section class="blk"><div class="blk-head"><h2>Fata de benchmark</h2></div>' +
        '<div class="statgrid" style="grid-template-columns:repeat(3,1fr);">' +
        cell("strategie", fmtPct(m.total_return, 2)) +
        cell("benchmark", fmtPct(m.benchmark_return, 2)) +
        cell("excedent", fmtPct(m.excess_return, 2)) +
      '</div></section>';
    }

    // --- equity curve ---
    var eq = d.equity || [];
    if (eq.length > 1) {
      html += blk("Curba de capital", eq.length + " observatii",
        btEquityChart(eq) +
        '<div class="copy" style="margin-top:10px;"><p>Linia continua este capitalul ' +
        'simulat; cea punctata, benchmark-ul reindexat la acelasi capital initial. ' +
        'Zona de sub linia zero este drawdown-ul.</p></div>');
    }

    // --- research quality ---
    var q = d.quality || {};
    if (q.score !== null && q.score !== undefined) {
      var factors = q.factors || {};
      html += '<section class="blk"><div class="blk-head"><h2>Calitatea cercetarii</h2>' +
        '<span class="blk-note warn">NU masoara profitabilitatea</span></div>' +
        '<div class="blk-body"><div style="display:flex;align-items:baseline;gap:14px;margin-bottom:12px;">' +
        '<span style="font-size:32px;font-weight:800;letter-spacing:-0.02em;">' +
        num(q.score, 3) + '</span>' +
        '<span style="font-size:13px;font-weight:700;">' + esc(btQualityBand(q.score)) + '</span>' +
        '</div>' +
        '<div class="copy"><p><b>Ce inseamna:</b> cat de mult se poate avea incredere in ' +
        'aceste cifre — marimea esantionului, realismul executiei, integritatea ' +
        'punct-in-timp. O rulare foarte profitabila poate avea un scor mic, si invers. ' +
        'Nu este un scor de profitabilitate.</p></div>' +
        barRows(Object.keys(factors).map(function (k) { return [k, factors[k]]; }),
                function (v) { return num(v, 2); }) +
        ((q.notes || []).length
          ? '<div class="copy" style="margin-top:12px;">' + q.notes.map(function (n) {
              return '<p>- ' + esc(n) + '</p>'; }).join("") + '</div>'
          : "") +
      '</div></section>';
    }

    // --- warnings ---
    var warns = d.warnings || [];
    html += blk("Limitari declarate", warns.length + " avertisment(e)",
      warns.length
        ? warns.map(function (w) {
            return '<div style="border-bottom:1px solid var(--line);padding:8px 0;">' +
              '<span class="mono" style="font-weight:700;color:var(--accent-dark);">' +
              esc(w.code) + '</span><br>' + esc(w.message) +
              (w.detail ? '<br><span style="color:var(--muted);font-size:12px;">' +
                esc(w.detail) + '</span>' : "") + '</div>';
          }).join("")
        : '<div class="empty">Nicio limitare semnalata.</div>', "warn");

    // --- unavailable metrics ---
    var unKeys = Object.keys(un);
    if (unKeys.length) {
      html += blk("Ce nu a putut fi masurat", unKeys.length + " metrici",
        '<div class="copy"><p>Absente, nu zero — esantionul nu le sustine.</p></div>' +
        unKeys.map(function (k) {
          return '<div style="border-bottom:1px solid var(--line);padding:6px 0;font-size:12px;">' +
            '<span class="mono"><b>' + esc(k) + '</b></span> ' +
            '<span style="color:var(--muted);">' + esc(un[k]) + '</span></div>';
        }).join(""));
    }

    // --- risk events ---
    var events = d.risk_events || [];
    if (events.length) {
      html += blk("Alocari respinse sau reduse de motorul de risc", events.length + " eveniment(e)",
        '<div class="copy"><p>Pastrate, nu aruncate: arata cat a costat disciplina de risc.</p></div>' +
        '<table class="data"><thead><tr><th>Tip</th><th>Cand</th><th>Motiv</th>' +
        '</tr></thead><tbody>' + events.slice(0, 20).map(function (e) {
          return '<tr><td><span class="pill ' +
            (e.kind === "rejected" ? "warn-outline" : "ghost") + '">' + esc(e.kind) +
            '</span></td><td class="mono">' + esc(fmtDate(e.at)) + '</td><td>' +
            esc(e.reason) + '</td></tr>';
        }).join("") + '</tbody></table>');
    }

    // --- trades ---
    var trades = d.trades || [];
    if (trades.length) {
      html += blk("Registrul de tranzactii", trades.length + " afisate",
        '<table class="data"><thead><tr><th>Instrument</th><th>Directie</th>' +
        '<th class="r">Cantitate</th><th class="r">Intrare</th><th class="r">Iesire</th>' +
        '<th class="r">P&amp;L net</th><th class="r">Zile</th><th>Motiv iesire</th>' +
        '</tr></thead><tbody>' + trades.map(function (t) {
          return '<tr><td class="mono">' + esc(t.instrument_id) + '</td>' +
            '<td>' + esc(t.side) + '</td>' +
            '<td class="r">' + num(t.quantity, 4) + '</td>' +
            '<td class="r">' + num(t.entry_price) + '</td>' +
            '<td class="r">' + num(t.exit_price) + '</td>' +
            '<td class="r" style="color:' + ((t.net_pnl || 0) >= 0 ? "var(--up)" : "var(--down)") +
            '">' + num(t.net_pnl) + '</td>' +
            '<td class="r">' + num(t.holding_days, 1) + '</td>' +
            '<td style="font-size:11px;color:var(--muted);">' + esc(t.exit_reason) + '</td></tr>';
        }).join("") + '</tbody></table>');
    }

    // --- attribution ---
    var attr = d.attribution || [];
    if (attr.length) {
      var dims = {};
      attr.forEach(function (a) { (dims[a.dimension] = dims[a.dimension] || []).push(a); });
      var blocks = "";
      Object.keys(dims).forEach(function (dim) {
        var pairs = dims[dim].slice(0, 8).map(function (a) {
          return [a.label || a.key, a.net_pnl];
        });
        blocks += '<div><div class="blk-head"><h2>' + esc(dim) + '</h2>' +
          '<span class="blk-note">' + dims[dim].length + '</span></div>' +
          '<div class="blk-body">' + barRows(pairs, function (v) { return num(v); }) +
          '</div></div>';
      });
      html += '<section class="blk"><div class="grid2">' + blocks + '</div></section>';
      html += blk("Despre atribuire", "descriere, nu cauzalitate",
        '<div class="copy"><p>Aceste grupari arata <b>unde s-a acumulat</b> P&amp;L-ul. ' +
        'Nu demonstreaza ca acel tip de eveniment sau acel sector <i>a cauzat</i> ' +
        'rezultatul — pozitiile pot fi corelate si pot fi purtate de o miscare generala ' +
        'de piata careia eticheta doar i s-a suprapus.</p></div>');
    }

    // --- configuration and reproducibility ---
    var cfg = d.config || {};
    var exec = cfg.execution || {}, costs = cfg.costs || {}, slip = cfg.slippage || {};
    html += blk("Configuratie si reproductibilitate", "tot ce determina rezultatul",
      '<table class="data"><tbody>' +
      [["capital initial", num(cfg.initial_capital)],
       ["universe", String((cfg.universe || []).length) + " instrumente"],
       ["benchmark", esc(cfg.benchmark_instrument_id || "—")],
       ["moment executie", esc(exec.timing || "—")],
       ["latenta semnal&rarr;ordin", num(exec.signal_to_order_seconds, 0) + "s"],
       ["plafon participare", exec.max_participation === null || exec.max_participation === undefined
          ? "fara" : fmtPct(exec.max_participation, 0)],
       ["model cost", esc(costs.version || "—") + " &middot; " + num(costs.commission_bps, 2) + " bps"],
       ["model slippage", esc(slip.version || "—") + " &middot; " + esc(slip.method || "—") +
          " &middot; " + num(slip.base_bps, 2) + " bps"],
       ["set de limite risc", esc(d.constraints || "—")],
       ["reechilibrare", String(cfg.rebalance_days || "—") + " zile"],
       ["rata fara risc", num(cfg.risk_free_rate, 4) + " (" + esc(cfg.risk_free_source || "") + ")"],
       ["versiune cod", esc(d.code_version || "—")],
       ["amprenta configuratie", '<span class="mono">' + esc(run.fingerprint || "") + '</span>']
      ].map(function (row) {
        return '<tr><td style="width:34%;color:var(--muted);">' + row[0] + '</td>' +
          '<td class="mono">' + row[1] + '</td></tr>';
      }).join("") + '</tbody></table>' +
      '<div class="copy" style="margin-top:12px;"><p>Aceleasi intrari, aceleasi versiuni ' +
      'si aceeasi amprenta produc acelasi rezultat. O rulare a carei configuratie difera ' +
      'primeste un identificator diferit, deci nu poate fi confundata cu o reluare.</p></div>');

    html += blk("Ce nu este un backtest", "citire onesta",
      '<div class="copy"><p>Un backtest <b>nu este o dovada de profitabilitate viitoare</b>. ' +
      'Este o reconstructie a ceea ce ar fi produs aceste reguli pe aceste date, sub ' +
      'aceste ipoteze de executie si cost. Perioada este scurta, esantionul este mic si ' +
      'preturile sunt ajustate retroactiv.</p>' +
      '<p>Nu exista integrare cu broker si nicio capacitate de executie in aceasta faza. ' +
      'Singurul executor implementat scrie tranzactii simulate pe lumanari deja stocate.</p></div>');

    return html;
  }

  function btEquityChart(points) {
    var width = 900, height = 200, pad = 4;
    var eqs = points.map(function (p) { return p.e; }).filter(function (v) {
      return v !== null && v !== undefined; });
    if (eqs.length < 2) return '<div class="empty">Prea putine observatii.</div>';

    var base = eqs[0];
    var bench = [], bench0 = null;
    points.forEach(function (p) {
      if (p.b !== null && p.b !== undefined) {
        if (bench0 === null) bench0 = p.b;
        bench.push(base * (p.b / bench0));
      } else { bench.push(null); }
    });

    var all = eqs.concat(bench.filter(function (v) { return v !== null; }));
    var min = Math.min.apply(null, all), max = Math.max.apply(null, all);
    var range = (max - min) || 1;

    function path(series) {
      var out = [], started = false;
      for (var i = 0; i < series.length; i++) {
        var v = series[i];
        if (v === null || v === undefined) continue;
        var x = pad + (i / (series.length - 1)) * (width - 2 * pad);
        var y = height - pad - ((v - min) / range) * (height - 2 * pad);
        out.push((started ? "L" : "M") + x.toFixed(1) + "," + y.toFixed(1));
        started = true;
      }
      return out.join(" ");
    }

    return '<div style="overflow-x:auto;"><svg viewBox="0 0 ' + width + ' ' + height +
      '" width="100%" height="' + height + '" preserveAspectRatio="none" ' +
      'style="display:block;border:1px solid var(--line);background:var(--bg2);">' +
      '<path d="' + path(bench) + '" fill="none" stroke="var(--border-mid)" ' +
      'stroke-width="1.5" stroke-dasharray="4 3"></path>' +
      '<path d="' + path(eqs) + '" fill="none" stroke="var(--ink)" stroke-width="2"></path>' +
      '</svg></div>';
  }

  // ---------------------------------------------------------------
  // navigation state
  // ---------------------------------------------------------------
  var STUB_META = {
    watchlist: { kicker: "Sectiune", title: "Watchlist", stat: [String(D.meta.watchlist_count), "companii urmarite"],
      body: D.meta.watchlist_count
        ? "Companiile urmarite (" + D.meta.watchlist_count + ") sunt pinuite pe pagina Rezumat de mai sus fiecare data cand pipeline-ul zilnic ruleaza cu un fisier watchlist.txt prezent. O vedere dedicata (alerte, comparatie side-by-side) este un punct de extindere viitor, nu o functie neimplementata azi."
        : "Nicio companie urmarita momentan. Adauga nume de companii (unul pe linie) in watchlist.txt la radacina repo-ului, iar urmatoarea rulare zilnica le va pinui pe pagina Rezumat." },
    research: { kicker: "Sectiune", title: "Cercetare", stat: [fmtNum(D.research.available ? D.research.total : 0), "observatii"],
      body: D.research.available
        ? "Setul de cercetare are " + fmtNum(D.research.total) + " observatii (Faza 7) si " + fmtNum(D.research.feature_count) + " caracteristici in registru (Faza 8) — vezi sectiunea Modele pentru acoperirea lor pe nume. O pagina dedicata de explorare (filtrare pe fereastra, export, comparatie intre versiuni de dataset) este un punct de extindere viitor."
        : "Faza 7 (setul de date de cercetare) nu a rulat inca pe aceasta baza de date." },
    features: { kicker: "Sectiune", title: "Caracteristici", stat: [fmtNum(D.research.available ? D.research.feature_count : 0), "in registru"],
      body: "Acoperirea caracteristicilor per nume calificat este afisata in sectiunea Modele. O bibliotecă dedicată (definiție, formulă, distribuție per caracteristică) este un punct de extindere viitor." }
  };

  var NAV = [
    { label: "Prezentare", items: [
      { id: "overview", label: "Rezumat", tag: "" }
    ]},
    { label: "Piata", items: [
      { id: "markets", label: "Piete", tag: String(D.meta.total_companies) },
      { id: "sectors", label: "Sectoare", tag: String(D.meta.total_sectors) },
      { id: "watchlist", label: "Watchlist", tag: D.meta.watchlist_count ? String(D.meta.watchlist_count) : "0", stub: true }
    ]},
    { label: "Inteligenta", items: [
      { id: "news", label: "Stiri", tag: fmtNum(D.health.total_articles) },
      { id: "events", label: "Evenimente", tag: D.events.available ? fmtNum(D.events.total) : "0" },
      { id: "signals", label: "Semnale (model)", tag: D.signals.available ? fmtNum(D.signals.total) : "0" }
    ]},
    { label: "Portofoliu", items: [
      { id: "portfolio", label: "Portofoliu", tag: PF_COUNT ? String(PF_COUNT) : "0" },
      { id: "risk", label: "Risc", tag: RISK_TAG },
      { id: "backtests", label: "Backtesting", tag: BT_RUNS.length ? String(BT_RUNS.length) : "0" },
      { id: "paper", label: "Paper trading", tag: PP_SESSIONS.length ? String(PP_SESSIONS.length) : "0" },
      { id: "execution", label: "Executie", tag: XE_BROKERS.length ? String(XE_BROKERS.length) : "0" },
      { id: "tradingloop", label: "Bucla de tranzactionare", tag: D.tradingloop.available ? fmtNum(D.tradingloop.total_cycles) : "0" }
    ]},
    { label: "Performanta", items: [
      { id: "recommendations", label: "Recomandari (sentiment)", tag: D.legacy.available ? fmtNum(D.legacy.checked) : "0" },
      { id: "models", label: "Modele", tag: D.models.available ? String(D.models.models.length) : "0" },
      { id: "outcomes", label: "Rezultate reale", tag: D.outcomes.available ? fmtNum(D.outcomes.total) : "0" },
      { id: "experiments", label: "Experimente", tag: D.experiments.available ? fmtNum(D.experiments.total) : "0" },
      { id: "attribution", label: "Diagnostic erori", tag: D.attribution.available ? fmtNum(D.attribution.total) : "0" },
      { id: "memory", label: "Memorie", tag: D.memory.available ? fmtNum(D.memory.total) : "0" },
      { id: "researchlab", label: "Cercetare autonoma", tag: D.researchlab.available ? fmtNum(D.researchlab.conclusions_total) : "0" },
      { id: "challengers", label: "Challengeri", tag: D.challengers.available ? fmtNum(D.challengers.total) : "0" }
    ]}
  ];

  var state = { view: "overview", param: null, mktFilter: "all", mktSector: "", mktQuery: "", sigIdx: 0, searchOpen: false,
    expFilter: { type: "", status: "", source: "", decision: "", q: "" } };

  function parseHash() {
    var h = location.hash.replace(/^#\/?/, "");
    var parts = h.split("/").filter(Boolean).map(decodeURIComponent);
    state.view = parts[0] || "overview";
    state.param = parts[1] || null;
  }

  window.MLGo = function (view, param) {
    location.hash = "#/" + view + (param ? "/" + encodeURIComponent(param) : "");
  };
  window.MLSetMktFilter = function (f) { state.mktFilter = f; render(); };
  window.MLSetMktSector = function (s) { state.mktSector = s; render(); };
  window.MLSetMktQuery = function (v) { state.mktQuery = v; render(); };
  window.MLSetSigIdx = function (i) { state.sigIdx = i; render(); };

  window.MLSearchOpen = function (open) {
    state.searchOpen = open;
    document.getElementById("ml-search-results").classList.toggle("hidden", !open);
  };
  window.MLSearchInput = function (q) {
    var box = document.getElementById("ml-search-results");
    q = (q || "").trim().toLowerCase();
    if (!q) { box.classList.add("hidden"); box.innerHTML = ""; return; }
    var companies = D.universe.filter(function (i) {
      return i.n.toLowerCase().indexOf(q) !== -1 || i.t.toLowerCase().indexOf(q) !== -1;
    }).slice(0, 8);
    var sectors = D.sector_summary.filter(function (s) { return s.name.toLowerCase().indexOf(q) !== -1; }).slice(0, 5);
    var eventTypes = Object.keys(D.lexicon).filter(function (k) { return k.toLowerCase().indexOf(q) !== -1; }).slice(0, 5);
    var groups = [];
    if (companies.length) groups.push(["Companii / instrumente", companies.map(function (c) {
      return { key: c.t, name: c.n, meta: c.s || "nemapat", go: "MLGo('company','" + c.t + "')" };
    })]);
    if (sectors.length) groups.push(["Sectoare", sectors.map(function (s) {
      return { key: "—", name: s.name, meta: s.company_count + " companii", go: "MLGo('sectors')" };
    })]);
    if (eventTypes.length) groups.push(["Tipuri de eveniment", eventTypes.map(function (k) {
      return { key: "—", name: k, meta: D.lexicon[k].fired ? "are evenimente" : "fara evenimente inca", go: "MLGo('events','" + k + "')" };
    })]);
    if (!groups.length) {
      box.innerHTML = '<div class="sr-item">Niciun rezultat pentru “' + esc(q) + '”</div>';
    } else {
      box.innerHTML = groups.map(function (g) {
        return '<div class="sr-group-head"><span>' + esc(g[0]) + '</span><span>' + g[1].length + '</span></div>' +
          g[1].map(function (it) {
            return '<div class="sr-item" onclick="' + it.go + '"><span class="k mono">' + esc(it.key) + '</span><span class="n">' + esc(it.name) + '</span><span class="m">' + esc(it.meta) + '</span></div>';
          }).join("");
      }).join("");
    }
    box.classList.remove("hidden");
  };
  document.addEventListener("click", function (e) {
    if (!e.target.closest(".search-wrap")) MLSearchOpen(false);
  });

  // ---------------------------------------------------------------
  // view renderers
  // ---------------------------------------------------------------

  function viewOverview() {
    var html = pageHead("Panou de control · pipeline zilnic", "Ce a produs sistemul", [
      ["Baza de date", D.meta.db_size_mb ? D.meta.db_size_mb + " MB" : "—"],
      ["Cel mai recent articol", fmtDate(D.health.latest_article)]
    ]);

    if (D.meta.daily_summary) {
      html += '<section class="blk"><div class="blk-body"><p class="copy wide" style="font-style:italic;">' + esc(D.meta.daily_summary) + '</p></div></section>';
    }

    var flowHtml = '<div class="flowstrip">' + D.flow.map(function (s) {
      var max = Math.max.apply(null, D.flow.map(function (x) { return x.count || 0; })) || 1;
      var w = s.count ? (100 * s.count / max).toFixed(1) : 0;
      return '<div class="flow-cell"><div class="lbl">' + esc(s.label) + '</div>' +
        '<div class="n">' + (s.count === null ? "n/a" : fmtNum(s.count)) + '</div>' +
        '<div class="u">' + esc(s.unit) + '</div>' +
        '<div class="bartrack"><div class="barfill" style="width:' + w + '%"></div></div></div>';
    }).join("") + '</div>';
    html += blk("Pipeline · fazele 1-10", "volume reale din baza de date", flowHtml);

    var healthLeft = '<div class="statgrid" style="grid-template-columns:repeat(4,1fr);">' +
      ['<div class="cell"><div class="n">' + fmtNum(D.health.total_articles) + '</div><div class="l">articole totale</div></div>',
       '<div class="cell"><div class="n">' + fmtPct(D.health.entity_coverage) + '</div><div class="l">acoperire entitati</div></div>',
       '<div class="cell"><div class="n">' + fmtNum(D.health.sources) + '</div><div class="l">surse active</div></div>',
       '<div class="cell"><div class="n">' + fmtNum(D.meta.total_companies) + '</div><div class="l">companii in registru</div></div>'].join("") + '</div>';
    var marketRight = unpublished("market_data") ? UNPUB
      : D.market_data
      ? '<p class="copy">Preturi live disponibile pentru ' + Object.keys(D.market_data).length + ' instrumente urmarite in aceasta rulare.</p>' +
        Object.keys(D.market_data).slice(0, 6).map(function (t) {
          var s = D.market_data[t]; if (!s || s.error) return "";
          var chg = s.daily_change_pct; var up = (chg || 0) >= 0;
          return '<div style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid var(--line);font-size:12px;"><span class="mono" style="font-weight:700;">' + esc(t) + '</span><span>' + fmtNum(s.current_price, 2) + '</span><span style="color:' + (up ? "#00795a" : "#ae1800") + ';font-weight:700;">' + fmtSignedPct(chg / 100, 2) + '</span></div>';
        }).join("")
      : '<div class="hatched" style="text-align:center;"><span class="mono" style="font-size:11px;color:var(--muted);">price_candle_cache — indisponibil</span></div>' +
        '<p class="copy" style="margin-top:12px;">Preturile live nu sunt persistate in baza de date — se calculeaza doar in timpul rularii zilnice. Aceasta sectiune se populeaza cand run_daily.py transmite instantaneul de piata generatorului.</p>';
    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Sanatatea datelor</h2></div><div class="blk-body">' + healthLeft + '</div></div>' +
      '<div><div class="blk-head"><h2>Date de piata</h2></div><div class="blk-body">' + marketRight + '</div></div>' +
      '</div></section>';

    if (D.events.available) {
      var singleSrc = 0, multiSrc = 0;
      D.events.corroboration.forEach(function (p) { if (p[0] === "single_source") singleSrc = p[1]; else multiSrc += p[1]; });
      var totalCorrob = singleSrc + multiSrc || 1;
      var corrobPct = (100 * singleSrc / totalCorrob).toFixed(1);
      var evLeft = barRows(D.events.by_type.slice(0, 8));
      var evRight = '<div style="display:flex;height:28px;border:2px solid var(--line-strong);">' +
        '<div style="width:' + corrobPct + '%;background:var(--ink);"></div><div style="width:' + (100 - corrobPct) + '%;background:var(--accent);"></div></div>' +
        '<div style="display:flex;justify-content:space-between;margin-top:8px;font-size:12px;"><span><b>' + fmtNum(singleSrc) + '</b> single_source</span><span><b>' + fmtNum(multiSrc) + '</b> multi_source</span></div>' +
        '<p class="copy" style="margin-top:14px;">' + (singleSrc / totalCorrob > 0.5
          ? "Majoritatea evenimentelor canonice se sprijina pe o singura sursa independenta. Pana cand numarul de surse creste, increderea in evenimente trebuie citita ca provizorie."
          : "Majoritatea evenimentelor canonice sunt confirmate de mai multe surse independente.") + '</p>';
      html += '<section class="blk"><div class="grid2">' +
        '<div><div class="blk-head"><h2>Evenimente pe tip</h2><span class="blk-note">' + fmtNum(D.events.total) + ' evenimente canonice</span></div><div class="blk-body">' + evLeft + '</div></div>' +
        '<div><div class="blk-head"><h2>Corroborare</h2><span class="blk-note warn">' + corrobPct + '% o singura sursa</span></div><div class="blk-body">' + evRight + '</div></div>' +
      '</div></section>';
    } else {
      html += blk("Evenimente si fuziune", null, '<div class="empty">Fazele 4-5 nu au rulat inca pe aceasta baza de date.</div>');
    }

    if (D.impact.available && D.impact.by_window.length) {
      var rows = D.impact.by_window.map(function (w) {
        var color = (w[2] || 0) < 0 ? "#ae1800" : "#00795a";
        return '<tr><td class="mono" style="font-weight:700;">' + esc(w[0]) + '</td><td class="r">' + fmtNum(w[1]) + '</td><td class="r" style="font-weight:700;color:' + color + ';">' + fmtSignedPct(w[2]) + '</td></tr>';
      }).join("");
      html += blk("Randament anormal mediu pe fereastra", fmtNum(D.impact.total) + " studii de impact · benchmark-ajustat",
        '<table class="data"><thead><tr><th>Fereastra</th><th class="r">N</th><th class="r">Randament</th></tr></thead><tbody>' + rows + '</tbody></table>');
    } else {
      html += blk("Impact de piata", null, '<div class="empty">Faza 6 nu a rulat inca pe aceasta baza de date.</div>');
    }

    if (D.signals.available) {
      var sigRows = D.signals.recent.slice(0, 8).map(function (s) {
        return '<tr><td style="font-weight:700;">' + signalLabel(s) + (signalIsExperimental(s) ? ' ' + modelStatusPill(s[10], 9) : '') + '</td><td><span class="pill outline-up">' + esc(s[2]) + '</span></td><td class="r">' + fmtNum(s[4], 2) + '</td><td class="r" style="color:var(--accent-dark);font-weight:700;">' + fmtNum(s[5], 2) + '</td><td class="r">' + fmtSignedPct(s[6]) + '</td></tr>';
      }).join("");
      var activeCount = 0; D.signals.by_status.forEach(function (p) { if (p[0] === "active") activeCount = p[1]; });
      html += '<section class="blk"><div class="grid32">' +
        '<div><div class="blk-head"><h2>Semnale recente</h2><span class="blk-note warn">' + activeCount + ' / ' + D.signals.total + ' active</span></div>' +
        '<table class="data"><thead><tr><th>Instrument</th><th>Directie</th><th class="r" title="Marimea miscarii asteptate raportata la scara strategiei. Nu este probabilitate.">Forta</th><th class="r" title="Scor euristic, nu probabilitate. scor = increderea modelului x calitatea datelor x acordul intre modele x esantion. Nu este calibrat fata de rezultate: 0,30 nu inseamna 30% sanse.">Scor incredere</th><th class="r">R. asteptat</th></tr></thead><tbody>' + (sigRows || emptyRow(5, "signals.recent", "Niciun semnal")) + '</tbody></table></div>' +
        '<div><div class="blk-head"><h2>Suprimari</h2></div><div class="blk-body">' + barRows(D.signals.suppression) + '</div></div>' +
      '</div></section>';
    } else {
      html += blk("Semnale", null, '<div class="empty">Faza 10 nu a rulat inca pe aceasta baza de date.</div>');
    }

    if (D.legacy.available) {
      var accColor = (D.legacy.accuracy || 0) >= 0.5 ? "var(--ink)" : "var(--accent-dark)";
      var legLeft = '<div class="statgrid" style="grid-template-columns:repeat(3,1fr);">' +
        '<div class="cell"><div class="n">' + fmtNum(D.legacy.total_recs) + '</div><div class="l">recomandari emise</div></div>' +
        '<div class="cell"><div class="n" style="color:' + accColor + ';">' + fmtPct(D.legacy.accuracy) + '</div><div class="l">acuratete bruta (' + fmtNum(D.legacy.checked) + ' verificate)</div></div>' +
        '<div class="cell"><div class="n">' + fmtNum(D.legacy.verified_count) + '</div><div class="l">un apel per companie</div></div></div>';
      var mixRows = D.legacy.by_rec.map(function (p) { return [p[0], p[1]]; });
      html += '<section class="blk"><div class="grid2">' +
        '<div><div class="blk-head"><h2>Istoric recomandari</h2></div><div class="blk-body">' + legLeft + '</div></div>' +
        '<div><div class="blk-head"><h2>Distributia recomandarilor</h2></div><div class="blk-body">' + barRows(mixRows) + '</div></div>' +
      '</div></section>';
    }

    html += blk("Sectoare active", D.legacy.available ? "companii cu recomandari, pe sector" : null,
      D.legacy.available ? barRows(D.legacy.sector_breakdown) : '<div class="empty">Necesita istoric de recomandari.</div>');

    return html;
  }

  function callFor(entity) {
    var r = D.current_recs[entity] || D.rec_index[entity];
    return r ? r.recommendation : null;
  }

  function viewMarkets() {
    var counts = { all: D.universe.length, stocks: 0, bvb: 0, crypto: 0, unmapped: 0 };
    D.universe.forEach(function (i) { counts[i.c] = (counts[i.c] || 0) + 1; if (!i.s) counts.unmapped++; });
    var CAT_LABEL = { stocks: "actiuni SUA", bvb: "BVB", crypto: "crypto" };

    var rows = D.universe.filter(function (i) {
      if (state.mktFilter === "unmapped" && i.s) return false;
      if (state.mktFilter !== "all" && state.mktFilter !== "unmapped" && i.c !== state.mktFilter) return false;
      if (state.mktSector && i.s !== state.mktSector) return false;
      if (state.mktQuery) {
        var q = state.mktQuery.toLowerCase();
        if (i.n.toLowerCase().indexOf(q) === -1 && i.t.toLowerCase().indexOf(q) === -1) return false;
      }
      return true;
    });

    var html = pageHead("Piata · registrul companiilor", "Piete", [
      ["Instrumente", String(D.universe.length)], ["Companii", String(D.universe.length)]
    ]);

    html += '<div class="filterbar"><div class="segbtns">' +
      ["all", "stocks", "bvb", "crypto", "unmapped"].map(function (f) {
        return '<button class="' + (state.mktFilter === f ? "active" : "") + '" onclick="MLSetMktFilter(\'' + f + '\')">' + (f === "all" ? "toate" : (f === "unmapped" ? "nemapate" : CAT_LABEL[f])) + ' · ' + counts[f] + '</button>';
      }).join("") + '</div>' +
      '<select class="field" onchange="MLSetMktSector(this.value)"><option value="">toate sectoarele</option>' +
      D.sector_summary.map(function (s) { return '<option value="' + esc(s.name) + '"' + (state.mktSector === s.name ? " selected" : "") + '>' + esc(s.name) + ' · ' + s.company_count + '</option>'; }).join("") +
      '</select><input class="field" type="text" placeholder="filtreaza dupa nume sau ticker" value="' + esc(state.mktQuery) + '" oninput="MLSetMktQuery(this.value)"><div class="grow"></div>' +
      '<span style="font-size:11px;font-weight:700;">se afiseaza ' + rows.length + ' / ' + D.universe.length + '</span></div>';

    var trs = rows.slice(0, 400).map(function (i) {
      var call = callFor(i.n);
      var callHtml = call ? '<span class="pill solid">' + esc(call) + '</span>' : '<span style="color:var(--border-mid);">—</span>';
      var mkt = D.market_data && D.market_data[i.t];
      var priceHtml = (mkt && !mkt.error) ? fmtNum(mkt.current_price, 2) : '<span class="mono" style="color:var(--faint);">n/a</span>';
      return '<tr class="rowlink" onclick="MLGo(\'company\',\'' + esc(i.t) + '\')">' +
        '<td class="mono" style="font-weight:700;">' + esc(i.t) + '</td><td>' + esc(i.n) + '</td>' +
        '<td style="font-size:11px;color:var(--muted);">' + esc(CAT_LABEL[i.c] || i.c) + '</td>' +
        '<td style="font-size:11px;color:' + (i.s ? "var(--muted)" : "var(--accent-dark)") + ';">' + esc(i.s || "nemapat") + '</td>' +
        '<td>' + callHtml + '</td><td class="r">' + priceHtml + '</td>' +
        '</tr>';
    }).join("");

    if (unpublished("market_data") || unpublished("current_recs")) {
      html += '<p class="copy" style="padding:8px 24px;font-size:11px;color:var(--muted);">Coloanele Apel si Pret: ' + UNPUB_TEXT + '</p>';
    }
    html += '<table class="data"><thead><tr><th>Instrument</th><th>Companie</th><th>Clasa</th><th>Sector</th><th>Apel</th><th class="r">Pret</th></tr></thead>' +
      '<tbody>' + (trs || '<tr><td colspan="6" class="empty">Niciun rezultat pentru filtrele curente.</td></tr>') + '</tbody></table>';

    html += '<div class="blk-body" style="border-top:2px solid var(--line-strong);"><p class="copy wide">Coloana "Apel" arata ultima recomandare emisa pentru companie, din tabela recommendations — nu doar cele mai recente ' + D.legacy.total_recs + ' randuri, ci istoricul complet per companie. "—" inseamna ca nicio recomandare nu a fost emisa inca pentru acea companie.</p></div>';
    return html;
  }

  function viewCompany(ticker) {
    var sel = D.universe.find(function (i) { return i.t === ticker; }) || D.universe[0];
    if (!sel) return pageHead("Piata", "Companie negasita", null);
    var CAT_LABEL = { stocks: "actiuni SUA", bvb: "BVB", crypto: "crypto" };
    var rec = D.current_recs[sel.n] || D.rec_index[sel.n];

    var html = '<div class="blk-body" style="border-bottom:1px solid var(--line);padding:14px 24px;"><button class="backbtn" onclick="MLGo(\'markets\')">← inapoi la Piete</button></div>';
    html += pageHead((CAT_LABEL[sel.c] || sel.c) + " · " + sel.t, sel.n, null);

    var mkt = D.market_data && D.market_data[sel.t];
    var hist = D.price_history && D.price_history[sel.n];
    var priceHtml;
    if (mkt && !mkt.error) {
      var chg = mkt.daily_change_pct; var up = (chg || 0) >= 0;
      // `from_cache` marks a last stored close rather than a live
      // quote. Rendering it as "azi" would be a lie the reader cannot
      // detect, so the label states what it is and when.
      var when = mkt.from_cache
        ? 'ultima inchidere stocata' + (mkt.as_of ? ' · ' + esc(String(mkt.as_of).slice(0, 10)) : '')
        : 'azi';
      priceHtml = '<div style="font-size:28px;font-weight:800;">' + fmtNum(mkt.current_price, 2) + '</div>' +
        '<div style="font-size:13px;font-weight:700;color:' + (up ? "#00795a" : "#ae1800") + ';">' +
        (chg === null || chg === undefined ? '—' : fmtSignedPct(chg / 100, 2)) + ' ' + when + '</div>' +
        (hist ? sparkline(hist, 400, 60) : "") +
        (mkt.from_cache
          ? '<p class="copy" style="margin-top:8px;font-size:11px;color:var(--muted);">' +
            'Din <span class="mono">price_candle_cache</span>' +
            (mkt.points ? ' · ' + fmtNum(mkt.points) + ' lumanari zilnice' : '') +
            '. Nu e un pret live.</p>'
          : "");
    } else if (unpublished("market_data") || unpublished("price_history")) {
      priceHtml = UNPUB;
    } else {
      priceHtml = '<div class="hatched" style="text-align:center;"><span class="mono" style="font-size:11px;color:var(--muted);">price_candle_cache — indisponibil</span></div>' +
        '<p class="copy" style="margin-top:12px;">Nu exista lumanari zilnice stocate pentru acest instrument. ' +
        'Ruleaza <span class="mono">Cache Price Candles</span> ca sa le colectezi.</p>';
    }
    var callHtml = rec
      ? '<div style="display:flex;align-items:baseline;gap:12px;margin-bottom:12px;"><span class="pill solid" style="font-size:11px;padding:3px 7px;">' + esc(rec.recommendation) + '</span><span style="font-size:22px;font-weight:800;">' + fmtPct(rec.confidence_score, 0) + '</span><span style="font-size:11px;color:var(--muted);">incredere</span></div>' +
        '<p class="copy">Orizont: ' + esc(rec.time_horizon || "—") + ' · emisa ' + fmtDate(rec.generated_at) + '.</p>'
      : (unpublished("current_recs") || unpublished("rec_index")) ? UNPUB
      : '<p class="copy">Nicio recomandare emisa inca pentru aceasta companie.</p>';

    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Istoric pret</h2></div><div class="blk-body">' + priceHtml + '</div></div>' +
      '<div><div class="blk-head"><h2>Ultimul apel</h2></div><div class="blk-body">' + callHtml + '</div></div>' +
      '</div></section>';

    var sigs = D.signals.available ? D.signals.recent.filter(function (s) {
      // Match on the TICKER (s[9]), not on the instrument_id with
      // "crypto-" stripped. That older rule matched crypto by accident
      // and missed every US stock: "us_and_intl-aapl" minus "crypto-"
      // is still "us_and_intl-aapl", never "AAPL". Company pages for
      // US equities therefore showed no signals even when they had
      // some. The id remains a fallback for rows that resolve to no
      // instrument row.
      var tick = s[9] ? String(s[9]) : String(s[1]).replace("crypto-", "");
      return tick.toUpperCase() === sel.t.toUpperCase();
    }) : [];
    var sigHtml = sigs.length ? sigs.map(function (s) {
      return '<div style="display:flex;align-items:baseline;justify-content:space-between;gap:12px;padding:10px 24px;border-bottom:1px solid var(--line);">' +
        '<span class="pill outline-up">' + esc(s[2]) + '</span><span>forta <b>' + fmtNum(s[4], 2) + '</b></span><span>r. asteptat <b>' + fmtSignedPct(s[6]) + '</b></span></div>';
    }).join("") : unpublished("signals.recent") ? '<div class="blk-body">' + UNPUB + '</div>'
      : '<div class="blk-body"><p class="copy">Niciun semnal pentru acest instrument inca.</p></div>';

    var path = sel.s ? "source = company" : "source = keyword";
    var pathBody = sel.s
      ? "Numele canonic exista in COMPANY_SECTOR_MAP, deci articolele care mentioneaza aceasta companie se clasifica determinist in sectorul de mai sus."
      : "Numele canonic lipseste din COMPANY_SECTOR_MAP. Articolele care o mentioneaza pot ajunge intr-un sector doar prin calea de rezerva, pe cuvinte-cheie — sau in niciunul.";

    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Semnale</h2></div>' + sigHtml + '</div>' +
      '<div><div class="blk-head"><h2>Suprafata de detectie</h2><span class="blk-note">' + sel.a.length + ' alias(uri)</span></div><div class="blk-body">' +
      sel.a.map(function (a) { return '<span class="aliaschip">' + esc(a) + '</span>'; }).join("") +
      '<div style="padding-top:14px;margin-top:14px;border-top:1px solid var(--line);">' +
      '<div style="font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:var(--faint);margin-bottom:8px;">Cale de clasificare</div>' +
      '<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;"><span style="width:9px;height:9px;background:' + (sel.s ? "var(--ink)" : "var(--accent)") + ';display:inline-block;"></span><span class="mono" style="font-weight:700;font-size:12px;">' + path + '</span></div>' +
      '<p class="copy">' + pathBody + '</p></div></div></div>' +
      '</div></section>';

    return html;
  }

  function viewSectors() {
    var html = pageHead("Piata · registrul sectoarelor", "Sectoare", [["Definite", String(D.sector_summary.length)]]);

    html += '<section class="blk"><div class="blk-body"><div class="callout"><div class="t">Clasificare pe doua cai</div>' +
      '<p style="margin:0 0 8px 0;font-size:13px;line-height:1.55;">Un sector se determina fie determinist (compania e in COMPANY_SECTOR_MAP), fie prin cuvinte-cheie de rezerva (SECTOR_KEYWORDS), fie deloc.</p>' +
      '<p style="margin:0;font-size:13px;line-height:1.55;color:#444141;">' + D.unmapped.length + ' din ' + D.meta.total_companies + ' companii din registru nu sunt in COMPANY_SECTOR_MAP si cad pe calea de rezerva.</p></div></div></section>';

    var tiles = D.sector_summary.map(function (s) {
      var max = Math.max.apply(null, D.sector_summary.map(function (x) { return x.company_count; })) || 1;
      var w = (100 * s.company_count / max).toFixed(0);
      return '<div class="sector-tile" onclick="MLGo(\'markets-sector\',\'' + esc(s.name) + '\')" data-sector="' + esc(s.name) + '">' +
        '<div style="display:flex;align-items:baseline;justify-content:space-between;gap:8px;"><span style="font-size:14px;font-weight:700;">' + esc(s.name) + '</span><span style="font-size:17px;font-weight:800;">' + s.company_count + '</span></div>' +
        '<div style="height:6px;margin-top:8px;background:var(--line);"><div style="height:6px;width:' + w + '%;background:var(--ink);"></div></div>' +
        '<div style="font-size:10px;color:var(--faint);margin-top:6px;" class="mono">' + s.keyword_count + ' cuvinte-cheie</div></div>';
    }).join("");
    html += blk("Registru sectoare", "src/sector_registry.py", '<div class="sectorgrid">' + tiles + '</div>');

    var unmappedChips = D.unmapped.slice(0, 24).map(function (u) {
      return '<span class="unfired-chip" style="cursor:pointer;" onclick="MLGo(\'company\',\'' + esc(u.t) + '\')">' + esc(u.t) + ' · ' + esc(u.n) + '</span>';
    }).join("");
    html += '<section class="blk"><div class="blk-body"><div class="callout">' +
      '<div style="display:flex;align-items:baseline;gap:12px;margin-bottom:6px;"><span style="font-size:24px;font-weight:800;color:var(--accent-dark);">' + D.unmapped.length + '</span><span style="font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:var(--accent-dark);">companii fara sector mapat</span></div>' +
      '<p style="margin:0 0 12px 0;font-size:12px;line-height:1.5;color:#444141;">Sunt in COMPANY_REGISTRY, dar lipsesc din COMPANY_SECTOR_MAP. Pentru ele, clasificarea cade pe calea de rezerva, cu cuvinte-cheie.</p>' +
      '<div>' + unmappedChips + '</div></div></div></section>';

    return html;
  }

  function viewNews() {
    var html = pageHead("Inteligenta · fluxul de stiri", "Stiri", [["Cel mai recent", fmtDate(D.health.latest_article)]]);

    // TD-02b. These counts describe the canonical corpus. It is a
    // superset of the legacy table, which is pruned to 60 days, so the
    // difference is by design and saying so beats letting a reader
    // wonder why two numbers disagree.
    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Corpus: <span class="mono">' + esc(D.health.news_table) + '</span>.</strong> ' +
      fmtNum(D.health.total_articles) + ' articole, din ' + fmtDate(D.health.oldest_article) + ' pana in ' + fmtDate(D.health.latest_article) + '. ' +
      (D.health.news_table === "news_articles" && D.health.legacy_articles
        ? 'Tabela veche <span class="mono">articles</span> are ' + fmtNum(D.health.legacy_articles) + ' randuri: este taiata la 60 de zile de arhivator, ' +
          'in timp ce corpusul canonic pastreaza tot istoricul. Diferenta este intentionata, nu o pierdere de date.'
        : 'Corpusul canonic nu este inca populat pe aceasta baza de date; numerele vin din tabela veche.') +
      '</div></section>';
    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(4,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(D.health.total_articles) + '</div><div class="l">articole</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(D.health.sources) + '</div><div class="l">surse</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(D.health.linked_articles) + '</div><div class="l">articole cu entitate</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtPct(D.health.entity_coverage) + '</div><div class="l">acoperire entitati</div></div>' +
      '</div></section>';

    var withE = D.health.linked_articles, withoutE = Math.max(0, D.health.total_articles - D.health.linked_articles);
    var totalA = withE + withoutE || 1;
    var covPct = (100 * withE / totalA).toFixed(1);
    var covHtml = '<div style="display:flex;height:28px;border:2px solid var(--line-strong);"><div style="width:' + covPct + '%;background:var(--ink);"></div>' +
      '<div style="width:' + (100 - covPct) + '%;background:repeating-linear-gradient(135deg,var(--panel) 0 6px,var(--bg) 6px 12px);"></div></div>' +
      '<div style="display:flex;justify-content:space-between;margin-top:8px;font-size:12px;"><span><b>' + fmtNum(withE) + '</b> cu entitate</span><span style="color:var(--muted);"><b>' + fmtNum(withoutE) + '</b> fara entitate</span></div>' +
      '<p class="copy" style="margin-top:14px;">Un articol "fara entitate" nu a fost inca legat de nicio companie/instrument cunoscut de Company/Ticker Detector — fie pentru ca nu mentioneaza una, fie pentru ca alias-ul folosit nu e inca in registru.</p>';

    var taxHtml = ['company · ' + D.meta.total_companies + ' in registru', 'instrument · ' + D.meta.total_companies + ' in registru',
      'sector · ' + D.meta.total_sectors + ' in registru', 'event · ' + (D.events.available ? D.events.total : 0)].map(function (t) {
      var parts = t.split(" · ");
      return '<div style="display:flex;justify-content:space-between;border-bottom:1px solid var(--line);padding:5px 0;font-size:12px;"><span class="mono">' + esc(parts[0]) + '</span><span style="color:var(--faint);">' + esc(parts[1]) + '</span></div>';
    }).join("") + '<p class="copy" style="margin-top:12px;">Taxonomia de entitati folosita de sistem — fiecare tip are propriul registru sau propria tabela.</p>';

    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Acoperire entitati</h2></div><div class="blk-body">' + covHtml + '</div></div>' +
      '<div><div class="blk-head"><h2>Taxonomie</h2></div><div class="blk-body">' + taxHtml + '</div></div>' +
      '</div></section>';

    html += '<section class="blk"><div class="blk-body"><div class="hatched"><div style="font-size:13px;font-weight:800;margin-bottom:6px;">Flux de stiri per articol — punct de extindere</div>' +
      '<div style="font-size:12px;line-height:1.5;color:#444141;max-width:60ch;">Un tabel filtrabil, cautabil, per articol (sursa, companie, sector, tip eveniment, sentiment, impact, incredere) este planificat, dar articolele individuale nu sunt inca exportate in acest instantaneu — doar agregatele de mai sus.</div></div></div></section>';

    return html;
  }

  function viewEvents(highlightType) {
    if (!D.events.available) {
      return pageHead("Inteligenta · evenimente", "Evenimente", null) +
        blk("Fara date", null, '<div class="empty">Fazele 4-5 (detectie si fuziune) nu au rulat inca pe aceasta baza de date.</div>');
    }
    var html = pageHead("Inteligenta · evenimente canonice", "Evenimente", [["Canonice", fmtNum(D.events.total)]]);

    var typeRows = D.events.by_type.map(function (p) {
      var max = Math.max.apply(null, D.events.by_type.map(function (x) { return x[1]; })) || 1;
      var w = (100 * p[1] / max).toFixed(1);
      var active = p[0] === highlightType;
      return '<div class="barrow clickable' + (active ? '" style="background:var(--accent-bg);' : '') + '" onclick="MLGo(\'events\',\'' + esc(p[0]) + '\')"><div class="lbl mono">' + esc(p[0]) + '</div>' +
        '<div class="track"><span class="fill" style="width:' + w + '%"></span></div><div class="val">' + p[1] + '</div></div>';
    }).join("");

    var single = 0, multi = 0;
    D.events.corroboration.forEach(function (p) { if (p[0] === "single_source") single = p[1]; else multi += p[1]; });
    var fusionRight = '<div style="display:flex;align-items:center;gap:12px;margin-bottom:14px;">' +
      '<div style="flex:1;"><div style="height:24px;background:var(--line);"><div style="height:24px;width:100%;background:var(--ink);"></div></div><div style="font-size:11px;margin-top:4px;">' + fmtNum(D.events.total + 0) + ' rapoarte</div></div>' +
      '<span style="font-size:16px;font-weight:800;color:var(--faint);">→</span>' +
      '<div style="flex:1;"><div style="height:24px;background:var(--line);"><div style="height:24px;width:100%;background:var(--accent);"></div></div><div style="font-size:11px;margin-top:4px;">' + fmtNum(D.events.total) + ' canonice</div></div></div>' +
      '<div style="display:flex;gap:24px;padding-top:12px;border-top:1px solid var(--line);"><div><span style="font-size:20px;font-weight:800;">' + fmtNum(single) + '</span> <span style="font-size:12px;color:var(--muted);">single_source</span></div><div><span style="font-size:20px;font-weight:800;">' + fmtNum(multi) + '</span> <span style="font-size:12px;color:var(--muted);">multi_source</span></div></div>';

    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Evenimente pe tip</h2></div><div class="blk-body">' + typeRows + '<div style="margin-top:6px;font-size:11px;color:var(--faint);">Click pe un tip pentru detaliu.</div></div></div>' +
      '<div><div class="blk-head"><h2>Rapoarte → canonice</h2></div><div class="blk-body">' + fusionRight + '</div></div>' +
      '</div></section>';

    if (D.impact.available && D.impact.by_window.length) {
      var wRows = D.impact.by_window.map(function (w) {
        var color = (w[2] || 0) < 0 ? "#ae1800" : "#00795a";
        var reliable = w[1] >= 100;
        return '<tr><td class="mono" style="font-weight:700;">' + esc(w[0]) + '</td><td class="r" style="color:var(--muted);">' + w[1] + '</td><td class="r" style="font-weight:700;color:' + color + ';">' + fmtSignedPct(w[2]) + '</td><td><span class="pill" style="border:1px solid ' + (reliable ? "#00795a" : "#ae1800") + ';color:' + (reliable ? "#00795a" : "#ae1800") + ';">' + (reliable ? "solid" : "subtire") + '</span></td></tr>';
      }).join("");
      html += blk("Studii de impact pe fereastra", fmtNum(D.impact.total) + " studii · benchmark-ajustat",
        '<table class="data"><thead><tr><th>Fereastra</th><th class="r">N</th><th class="r">Randament anormal</th><th>Fiabilitate</th></tr></thead><tbody>' + wRows + '</tbody></table>');
    }

    var firedTypes = {}; D.events.by_type.forEach(function (p) { firedTypes[p[0]] = true; });
    var unfired = Object.keys(D.lexicon).filter(function (k) { return !firedTypes[k]; });
    if (unfired.length) {
      var chips = unfired.map(function (k) { return '<span class="unfired-chip" onclick="MLGo(\'events\',\'' + esc(k) + '\')" style="cursor:pointer;">' + esc(k) + ' · ' + D.lexicon[k].phrases.length + ' fraze</span>'; }).join("");
      html += blk("Tipuri din lexicon fara evenimente inca", unfired.length + " / " + Object.keys(D.lexicon).length + " tipuri de lexicon",
        '<p class="copy wide">Aceste tipuri au fraze declanșatoare definite in event_lexicon.py, dar nicio stire nu a produs inca un eveniment canonic din aceasta categorie.</p><div style="margin-top:12px;">' + chips + '</div>');
    }

    if (highlightType && D.lexicon[highlightType]) {
      var lex = D.lexicon[highlightType];
      var count = 0; D.events.by_type.forEach(function (p) { if (p[0] === highlightType) count = p[1]; });
      html += blk("Detaliu tip: " + highlightType, count + " evenimente canonice",
        '<p class="copy" style="margin-bottom:10px;">Fraze declansatoare din lexicon:</p>' +
        (lex.phrases.length ? lex.phrases.map(function (p) { return '<span class="phrasechip">' + esc(p) + '</span>'; }).join("") : '<div class="empty">Fara fraze definite.</div>'));
    }

    return html;
  }

  function viewSignals() {
    if (!D.signals.available) {
      return pageHead("Inteligenta · semnale", "Semnale (model)", null) + blk("Fara date", null, '<div class="empty">Faza 10 nu a rulat inca pe aceasta baza de date.</div>');
    }
    var activeCount = 0; D.signals.by_status.forEach(function (p) { if (p[0] === "active") activeCount = p[1]; });
    var html = pageHead("Centrul de semnale (derivate din model)", "Semnale (model)", [["Active", activeCount + " / " + D.signals.total]]);

    // TD-03, the other half. See the note on the recommendations page.
    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Sursa canonica pentru ideile derivate din model.</strong> Fiecare semnal are instrument_id, ' +
      'legatura catre modelul si predictia care l-au produs, orizont, prag de informatie si ciclu de viata. ' +
      'Pagina <strong>Recomandari (sentiment)</strong> arata un obiect diferit — euristica pe stiri, cheie pe numele companiei — ' +
      'nu o versiune mai veche a acestuia. Cele doua nu se compara direct.' +
      '</div></section>';

    var sig = D.signals.recent[state.sigIdx] || D.signals.recent[0];
    var rows = D.signals.recent.map(function (s, idx) {
      var active = idx === state.sigIdx;
      return '<tr class="rowlink' + (active ? " sel" : "") + '" onclick="MLSetSigIdx(' + idx + ')"><td style="font-weight:700;">' + signalLabel(s) + (signalIsExperimental(s) ? ' ' + modelStatusPill(s[10], 9) : '') + '</td><td><span class="pill outline-up">' + esc(s[2]) + '</span></td><td class="r">' + fmtNum(s[4], 2) + '</td><td class="r" style="color:var(--accent-dark);font-weight:700;">' + fmtNum(s[5], 2) + '</td><td class="r">' + fmtSignedPct(s[6]) + '</td></tr>';
    }).join("");

    var detail = "";
    if (sig) {
      detail = (signalIsExperimental(sig)
          ? '<div style="border:1px solid #ae6c00;background:rgba(174,108,0,0.07);padding:9px 11px;margin-bottom:12px;font-size:11px;line-height:1.5;">' +
            '<strong>' + modelStatusPill(sig[10], 10) + '</strong> ' +
            'Semnal produs de un model care nu a fost promovat. Modelul nu a depasit baseline-ul propriu, ' +
            'deci acest numar este un rezultat de cercetare, nu o recomandare validata.' +
            '</div>'
          : '') +
        '<div style="font-size:20px;font-weight:800;letter-spacing:-0.02em;margin-bottom:2px;">' + signalLabel(sig) + '</div>' +
        '<div style="font-size:11px;color:var(--muted);" class="mono">' + esc(sig[1]) + ' · cutoff ' + esc(sig[7] || "—") + '</div>' +
        '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;padding:14px 0;margin-top:12px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);">' +
        '<div><div style="font-size:17px;font-weight:800;">' + fmtNum(sig[4], 2) + '</div><div style="font-size:10px;color:var(--muted);">forta</div></div>' +
        '<div><div style="font-size:17px;font-weight:800;color:var(--accent-dark);" title="Scor euristic, nu probabilitate. scor = increderea modelului x calitatea datelor x acordul intre modele x esantion. Nu este calibrat fata de rezultate: 0,30 nu inseamna 30% sanse.">' + fmtNum(sig[5], 2) + '</div><div style="font-size:10px;color:var(--muted);">scor incredere</div></div>' +
        '<div><div style="font-size:17px;font-weight:800;">' + fmtSignedPct(sig[6]) + '</div><div style="font-size:10px;color:var(--muted);">r. asteptat</div></div></div>' +
        '<div style="padding:14px 0;"><div style="font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:var(--faint);margin-bottom:8px;">stare</div>' +
        '<span class="pill" style="border:1px solid var(--line-strong);">' + esc(sig[3]) + '</span></div>';
    }

    html += '<section class="blk"><div class="grid32">' +
      '<div><table class="data"><thead><tr><th>Instrument</th><th>Directie</th><th class="r" title="Marimea miscarii asteptate raportata la scara strategiei. Nu este probabilitate.">Forta</th><th class="r" title="Scor euristic, nu probabilitate. scor = increderea modelului x calitatea datelor x acordul intre modele x esantion. Nu este calibrat fata de rezultate: 0,30 nu inseamna 30% sanse.">Scor incredere</th><th class="r">R. asteptat</th></tr></thead><tbody>' + (rows || emptyRow(5, "signals.recent", "Niciun semnal")) + '</tbody></table></div>' +
      '<div><div class="blk-head"><h2>Detaliu semnal</h2></div><div class="blk-body">' + detail + '</div></div>' +
      '</div></section>';

    html += '<section class="blk"><div class="blk-body" style="font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Despre cele doua numere.</strong> <em>Forta</em> este marimea miscarii asteptate raportata la scara strategiei (5% = 1,00). ' +
      '<em>Scorul de incredere</em> este o euristica multiplicativa: increderea modelului x calitatea datelor x acordul intre modele x esantion. ' +
      'Niciunul nu este o probabilitate si niciunul nu este calibrat fata de rezultate. ' +
      'Scorul este aproape constant (0,30) fiindca trei din cei patru factori sunt momentan ficsi: modelul ridge nu raporteaza incredere proprie (0,5), ' +
      'exista o singura familie de modele deci nu exista acord de verificat (0,6), iar toate observatiile trec drept calitate inalta (1,0). ' +
      'Va incepe sa varieze cand apare o a doua familie de modele, nu inainte.' +
      '</div></section>';

    if (D.signals.evaluations.length) {
      var evalRows = D.signals.evaluations.map(function (e) {
        return '<tr><td>' + esc(e[2]) + '</td><td class="r">' + e[3] + (e[7] ? ' <span class="pill" style="border:1px solid var(--accent);color:var(--accent-dark);">esantion mic</span>' : '') + '</td><td class="r">' + fmtPct(e[4]) + '</td><td class="r">' + fmtPct(e[5]) + '</td><td>' + (e[6] ? '<span class="pill" style="border:1px solid #00795a;color:#00795a;">da</span>' : '<span class="pill" style="border:1px solid #ae1800;color:#ae1800;">nu</span>') + '</td></tr>';
      }).join("");
      html += blk("Evaluare vs. baseline", null, '<table class="data"><thead><tr><th>Orizont</th><th class="r">N</th><th class="r">Rata succes</th><th class="r">Baseline</th><th>Bate</th></tr></thead><tbody>' + evalRows + '</tbody></table>');
    }
    if (D.signals.suppression.length) {
      html += blk("Motive de suprimare", null, barRows(D.signals.suppression));
    }

    return html;
  }

  function viewRecommendations() {
    if (!D.legacy.available) {
      return pageHead("Performanta · rezultate", "Rezultate", null) + blk("Fara date", null, '<div class="empty">Nicio recomandare in baza de date.</div>');
    }
    var html = pageHead("Recomandari din sentiment · track record", "Recomandari (sentiment)", [["Emise", fmtNum(D.legacy.total_recs)]]);

    // TD-03. Two tables in this database describe trade ideas and they
    // are NOT the same object. Saying so here and on the signals page
    // is the whole remediation: the ambiguity was in the presentation,
    // not in the data.
    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Ce este aceasta pagina.</strong> Recomandari produse de motorul de sentiment din stiri (Fazele 1-9), ' +
      'cheie pe <em>numele companiei</em>, aproximativ 1.940 pe zi, regenerate integral la fiecare rulare. ' +
      'Nu au model, nu au orizont de informatie si nu au ciclu de viata — dar au singurul istoric verificat fata de pret din sistem. ' +
      'Sursa canonica pentru ideile derivate din model este pagina <strong>Semnale (model)</strong>, care este un obiect diferit, nu o versiune mai noua a acesteia.' +
      '</div></section>';

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(4,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(D.legacy.checked) + '</div><div class="l">verificate</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtPct(D.legacy.accuracy) + '</div><div class="l">acuratete bruta</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtPct(D.legacy.verified_correct / (D.legacy.verified_count || 1)) + '</div><div class="l">un apel per companie (' + D.legacy.verified_count + ')</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + D.legacy.verified_count + '</div><div class="l">companii unice</div></div></div></section>';

    var calibRows = D.legacy.calibration.map(function (c) {
      return '<tr><td class="mono" style="font-weight:700;">' + esc(c[0]) + '</td><td class="r" style="color:var(--muted);">' + c[1] + '</td><td class="r" style="font-weight:700;">' + fmtPct(c[2]) + '</td></tr>';
    }).join("");
    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Calibrare</h2></div><table class="data"><thead><tr><th>Interval incredere</th><th class="r">N</th><th class="r">Rata reala</th></tr></thead><tbody>' + (calibRows || '<tr><td colspan="3" class="empty">Fara date</td></tr>') + '</tbody></table></div>' +
      '<div><div class="blk-head"><h2>Distributia recomandarilor</h2></div><div class="blk-body">' + barRows(D.legacy.by_rec) + '</div></div>' +
      '</div></section>';

    if (D.legacy.accuracy_trend.length) {
      html += blk("Acuratete cumulativa in timp", "ultimele " + D.legacy.accuracy_trend.length + " zile cu verificari",
        barRows(D.legacy.accuracy_trend, function (v) { return fmtPct(v); }));
    }

    var recRows = D.legacy.recent.map(function (r) {
      var verify = r[6] === 1 ? '<span class="pill" style="border:1px solid #00795a;color:#00795a;">corect</span>' : (r[6] === 0 ? '<span class="pill" style="border:1px solid #ae1800;color:#ae1800;">gresit</span>' : '<span style="color:var(--faint);font-size:11px;">neverificat</span>');
      return '<tr><td>' + esc(r[0]) + '</td><td style="font-weight:700;">' + esc(r[1] || "") + '</td><td><span class="pill solid">' + esc(r[2]) + '</span></td><td class="r" style="font-weight:700;">' + fmtPct(r[3]) + '</td><td class="r">' + verify + '</td></tr>';
    }).join("");
    html += blk("Recomandari recente", null, '<table class="data"><thead><tr><th>Companie</th><th>Ticker</th><th>Apel</th><th class="r">Incredere</th><th class="r">Verificare</th></tr></thead><tbody>' + (recRows || emptyRow(5, "legacy.recent", "Fara recomandari")) + '</tbody></table>');

    return html;
  }

  function viewOutcomes() {
    if (!D.outcomes.available) {
      return pageHead("Performanta · rezultate reale", "Rezultate reale", null) +
        blk("Fara date", null, '<div class="empty">Faza 19 nu a rulat inca pe aceasta baza de date. Ruleaza <span class="mono">scripts/measure_outcomes.py --apply</span>.</div>');
    }
    var O = D.outcomes;
    var pct = function (v, d) { return v === null || v === undefined ? "—" : (100 * v).toFixed(d === undefined ? 1 : d) + "%"; };
    var sgn = function (v, d) { return v === null || v === undefined ? "—" : (v >= 0 ? "+" : "") + (100 * v).toFixed(d === undefined ? 2 : d) + "%"; };

    var html = pageHead("Performanta · ce s-a intamplat dupa semnal", "Rezultate reale",
      [["Masuratori", fmtNum(O.total)], ["Acoperire", pct(O.coverage)]]);

    // Coverage FIRST, deliberately. "51% acuratete" inseamna ceva foarte
    // diferit la 66% acoperire fata de 95%, iar o pagina care ar incepe cu
    // rata l-ar invita pe cititor sa sara peste numarul care o califica.
    var statusRows = O.by_status.map(function (s) {
      var label = { available: "masurate", pending: "in asteptare (fereastra deschisa)",
                    insufficient_data: "date insuficiente", invalid: "semnalate ca invalide",
                    superseded: "inlocuite" }[s[0]] || s[0];
      return '<tr><td>' + esc(label) + '</td><td class="r" style="font-weight:700;">' + fmtNum(s[1]) + '</td><td class="r" style="color:var(--muted);">' + pct(s[1] / O.total) + '</td></tr>';
    }).join("");

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Ce masoara aceasta pagina.</strong> Ce a facut piata DUPA fiecare semnal — randament, excursie favorabila (MFE), excursie adversa (MAE), directie. ' +
      'Nu masoara profit: nu exista ordine si nu exista pozitii, iar un "randament" care ar presupune tacit marimi egale de pozitie ar fi un rezultat de portofoliu deghizat in semnal. ' +
      '<em>Date insuficiente</em> nu inseamna niciodata randament zero si nu inseamna niciodata ratare — inseamna ca datele de pret nu pot raspunde la intrebare. ' +
      'Metodologie <span class="mono">' + esc(O.method_version) + '</span>, preturi pana la ' + fmtDate(O.data_as_of) + '.' +
      '</div></section>';

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(5,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + pct(O.coverage) + '</div><div class="l">acoperire</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + pct(O.accuracy) + '</div><div class="l">acuratete directionala</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(O.hits) + '</div><div class="l">corecte</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(O.misses) + '</div><div class="l">gresite</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(O.neutrals) + '</div><div class="l">neutre (excluse din rata)</div></div>' +
      '</div></section>';

    html += blk("Stare masuratori", "acoperirea inainte de rezultat",
      '<table class="data"><thead><tr><th>Stare</th><th class="r">N</th><th class="r">Pondere</th></tr></thead><tbody>' + statusRows + '</tbody></table>');

    // Decay: the question section 14 asks — does the edge fade?
    var decayRows = O.decay.map(function (d) {
      return '<tr><td class="mono" style="font-weight:700;">' + esc(d[0]) + '</td>' +
        '<td class="r">' + fmtNum(d[1]) + (d[7] ? ' <span class="pill" style="border:1px solid var(--accent);color:var(--accent-dark);font-size:9px;">esantion mic</span>' : '') + '</td>' +
        '<td class="r" style="font-weight:700;">' + pct(d[2]) + '</td>' +
        '<td class="r">' + sgn(d[3]) + '</td><td class="r">' + sgn(d[4]) + '</td>' +
        '<td class="r" style="color:#00795a;">' + sgn(d[5]) + '</td>' +
        '<td class="r" style="color:#ae1800;">' + sgn(d[6]) + '</td></tr>';
    }).join("");
    html += blk("Decaderea semnalului", "acelasi semnal, masurat pe orizonturi crescatoare",
      '<table class="data"><thead><tr><th>Orizont</th><th class="r">N</th><th class="r">Acuratete</th><th class="r">Randament mediu</th><th class="r">Median</th><th class="r">MFE mediu</th><th class="r">MAE mediu</th></tr></thead><tbody>' + decayRows + '</tbody></table>');

    // Section 45 — training metrics beside the realized record.
    var qualityRows = O.quality.map(function (m) {
      var metrics = {}; try { metrics = m[3] ? JSON.parse(m[3]) : {}; } catch (e) {}
      var r2 = metrics.r_squared;
      return '<tr><td class="mono" style="font-size:10px;">' + esc(m[0]) + '</td>' +
        '<td>' + modelStatusPill(m[2], 9) + '</td>' +
        '<td class="r" style="' + (r2 < 0 ? 'color:#ae1800;' : '') + '">' + (r2 === undefined ? "—" : Number(r2).toFixed(3)) + '</td>' +
        '<td>' + (m[4] === 1 ? '<span class="pill" style="border:1px solid #00795a;color:#00795a;">da</span>' : (m[4] === 0 ? '<span class="pill" style="border:1px solid #ae1800;color:#ae1800;">nu</span>' : '—')) + '</td>' +
        '<td class="r">' + (m[5] === null ? "—" : fmtNum(m[5])) + (m[8] ? ' <span class="pill" style="border:1px solid var(--accent);color:var(--accent-dark);font-size:9px;">mic</span>' : '') + '</td>' +
        '<td class="r" style="font-weight:700;">' + pct(m[6]) + '</td>' +
        '<td class="r">' + sgn(m[7]) + '</td></tr>';
    }).join("");
    html += blk("Evaluare la antrenare vs. rezultat realizat", "orizont 5d — cele doua coloane raspund la intrebari diferite",
      '<table class="data"><thead><tr><th>Model</th><th>Stare</th><th class="r">r&sup2; (antrenare)</th><th>Bate baseline</th><th class="r">N (realizat)</th><th class="r">Acuratete realizata</th><th class="r">Randament mediu</th></tr></thead><tbody>' + qualityRows + '</tbody></table>' +
      '<div class="blk-body" style="font-size:11px;color:var(--muted);line-height:1.6;padding-top:0;">' +
      'Coloanele din stanga sunt masurate pe o impartire chronologica retinuta la antrenare; cele din dreapta sunt ce a facut piata dupa aceea. ' +
      'Un model bun la antrenare si slab in realitate este exact cazul care merita vazut, iar amestecarea celor doua l-ar ascunde.' +
      '</div>');

    var cohortTable = function (title, note, rows) {
      var body = rows.map(function (r) {
        return '<tr><td>' + esc(r[0]) + '</td><td class="r">' + fmtNum(r[2]) +
          (r[8] ? ' <span class="pill" style="border:1px solid var(--accent);color:var(--accent-dark);font-size:9px;">mic</span>' : '') + '</td>' +
          '<td class="r" style="font-weight:700;">' + pct(r[3]) + '</td>' +
          '<td class="r">' + sgn(r[4]) + '</td><td class="r">' + sgn(r[5]) + '</td>' +
          '<td class="r" style="color:#00795a;">' + sgn(r[6]) + '</td>' +
          '<td class="r" style="color:#ae1800;">' + sgn(r[7]) + '</td></tr>';
      }).join("");
      return blk(title, note, '<table class="data"><thead><tr><th>Cohorta</th><th class="r">N</th><th class="r">Acuratete</th><th class="r">Mediu</th><th class="r">Median</th><th class="r">MFE</th><th class="r">MAE</th></tr></thead><tbody>' + (body || '<tr><td colspan="7" class="empty">Fara date</td></tr>') + '</tbody></table>');
    };

    html += cohortTable("Dupa directie", "orizont 5d", O.by_direction);
    html += cohortTable("Dupa stare model", "experimental vs. validat — nu se amesteca", O.by_model_status);
    html += cohortTable("Dupa regim de piata", "orizont 5d", O.by_regime);
    html += cohortTable("Dupa scor de incredere", "scorul e aproape constant (0,30) — vezi pagina Semnale", O.by_confidence);
    html += cohortTable("Dupa forta semnalului", "forta NU e acelasi lucru cu increderea", O.by_strength);
    html += unpublished("outcomes.by_instrument") ? blk("Dupa instrument", null, UNPUB)
      : cohortTable("Dupa instrument", "primele 25 dupa marimea esantionului", O.by_instrument);

    // Section 41 — the multiplicity caveat, on the page with the numbers.
    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid #ae6c00;font-size:11px;line-height:1.6;">' +
      '<strong>Despre tabelele de mai sus.</strong> ' + fmtNum(O.cohorts) + ' cohorte au fost calculate din aceleasi masuratori. ' +
      'Feliind repetat dupa orizont, model, instrument, regim, directie si incredere se obtin subgrupuri care difera din intamplare: ' +
      'la pragul obisnuit de 5%, aproximativ una din douazeci va parea remarcabila fara sa existe vreun efect, ' +
      'iar cohorta cu valoarea cea mai extrema este cea mai probabil zgomot. ' +
      'Niciun test de semnificatie nu a fost rulat si niciun numar de aici nu este prezentat ca semnificativ.' +
      '</div></section>';

    var recentRows = O.recent.slice(0, 40).map(function (r) {
      var statusPill = r[4] === "available" ? "" :
        '<span class="pill" style="border:1px solid var(--accent);color:var(--accent-dark);font-size:9px;">' + esc(r[4]) + '</span>';
      var verdict = { hit: '<span style="color:#00795a;font-weight:700;">corect</span>',
                      miss: '<span style="color:#ae1800;font-weight:700;">gresit</span>',
                      neutral: '<span style="color:var(--muted);">neutru</span>' }[r[8]] ||
                    '<span style="color:var(--muted);">—</span>';
      return '<tr><td class="mono" style="font-size:10px;">' + esc(r[1]) + '</td>' +
        '<td class="mono">' + esc(r[2]) + '</td><td>' + esc(r[3]) + '</td>' +
        '<td>' + verdict + ' ' + statusPill + '</td>' +
        '<td class="r">' + sgn(r[5]) + '</td>' +
        '<td class="r" style="color:#00795a;">' + sgn(r[6]) + '</td>' +
        '<td class="r" style="color:#ae1800;">' + sgn(r[7]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + (r[14] || 0) + '</td></tr>';
    }).join("");
    html += blk("Masuratori recente", "un rand per semnal si orizont",
      '<table class="data"><thead><tr><th>Instrument</th><th>Orizont</th><th>Directie</th><th>Verdict</th><th class="r">Randament</th><th class="r">MFE</th><th class="r">MAE</th><th class="r">Bare</th></tr></thead><tbody>' + (recentRows || emptyRow(8, "outcomes.recent", "Nicio masuratoare")) + '</tbody></table>');

    return html;
  }

  // Phase 20. One place that decides how an error type is shown, so the
  // distribution table, the case list and the model table cannot end up
  // disagreeing about what counts as a fault.
  var ERROR_LABEL = {
    prediction_error: ["Predictie", "#ae1800", "directia a fost gresita la orizontul declarat"],
    magnitude_error:  ["Magnitudine", "#ae6c00", "directia corecta, marimea prost estimata"],
    horizon_mismatch: ["Orizont", "#ae6c00", "gresit la orizontul cerut, corect mai tarziu"],
    signal_error:     ["Semnal", "#ae6c00", "traducerea predictie-semnal a costat ceva"],
    timing_error:     ["Sincronizare", "#ae6c00", "miscarea favorabila a existat si nu a fost prinsa"],
    sizing_error:     ["Dimensionare", "#ae1800", "pozitia nepotrivita fata de bugetul de risc"],
    risk_error:       ["Risc", "#ae1800", "decizia de risc a contrazis propria politica"],
    execution_error:  ["Executie", "#ae1800", "pretul obtinut a deviat material"],
    regime_error:     ["Regim", "#ae6c00", "modelul se comporta diferit in acest regim"],
    data_error:       ["Date", "#ae1800", "datele erau proaste in momentul deciziei"],
    portfolio_error:  ["Portofoliu", "#ae1800", "constructia portofoliului, nu semnalul"],
    no_error:         ["Fara eroare", "#00795a", "fiecare strat evaluabil s-a comportat conform proiectului"],
    expected_loss:    ["Pierdere normala", "#00795a", "o miscare adversa obisnuita pentru aceasta cohorta"],
    unknown:          ["Necunoscut", "#8a8a8a", "dovezile nu sustin o concluzie"]
  };

  function errorPill(type, size) {
    var e = ERROR_LABEL[String(type || "").toLowerCase()];
    if (!e) return esc(String(type || ""));
    return '<span class="pill" title="' + esc(e[2]) + '" style="border:1px solid ' + e[1] +
      ';color:' + e[1] + ';font-size:' + (size || 10) + 'px;padding:2px 6px;">' + e[0] + '</span>';
  }

  function confPill(c) {
    var m = { high: ["inalta", "#00795a"], medium: ["medie", "#ae6c00"],
              low: ["scazuta", "#8a8a8a"], insufficient_evidence: ["dovezi insuficiente", "#8a8a8a"] };
    var e = m[String(c || "").toLowerCase()];
    if (!e) return "";
    return '<span class="pill" style="border:1px solid ' + e[1] + ';color:' + e[1] + ';font-size:9px;">' + e[0] + '</span>';
  }

  function viewAttribution() {
    if (!D.attribution.available) {
      return pageHead("Performanta · diagnostic erori", "Diagnostic erori", null) +
        blk("Fara date", null, '<div class="empty">Faza 20 nu a rulat inca. Ruleaza <span class="mono">scripts/attribute_errors.py --apply</span>.</div>');
    }
    var A = D.attribution;
    var pct = function (v, d) { return v === null || v === undefined ? "—" : (100 * v).toFixed(d === undefined ? 1 : d) + "%"; };
    var sgn = function (v) { return v === null || v === undefined ? "—" : (v >= 0 ? "+" : "") + (100 * v).toFixed(2) + "%"; };

    var html = pageHead("Performanta · unde a aparut devierea", "Diagnostic erori",
      [["Verdicte", fmtNum(A.total)], ["Evaluabile", pct(A.coverage)]]);

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Ce face aceasta pagina.</strong> Pentru fiecare rezultat masurat in Faza 19, unsprezece reguli deterministe verifica ' +
      'unde a aparut devierea, si fiecare concluzie pastreaza numerele care au produs-o. ' +
      '<strong>O pierdere nu este o greseala</strong> si un castig nu este o decizie corecta: ' +
      '<em>Fara eroare</em>, <em>Pierdere normala</em> si <em>Necunoscut</em> sunt rezultate de prim rang, nu lipsuri. ' +
      'Sase din cele noua straturi nu au nicio sursa de dovezi in aceasta baza — dimensionare, risc, executie, portofoliu, regim, ' +
      'si stratul de semnal pentru predictii — iar detectoarele lor spun exact ce tabel lipseste in loc sa raporteze ca totul e in regula. ' +
      'Metodologie <span class="mono">' + esc(A.method_version) + '</span>, ' + fmtNum(A.evidence_rows) + ' randuri de dovezi.' +
      '</div></section>';

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(5,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + pct(A.coverage) + '</div><div class="l">evaluabile</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(A.assessable) + '</div><div class="l">verdicte cu dovezi</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(A.total - A.assessable) + '</div><div class="l">dovezi insuficiente</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(A.evidence_rows) + '</div><div class="l">randuri de dovezi</div></div>' +
      (unpublished("attribution.review")
        ? '<div class="cell"><div class="n" style="font-size:26px;">&mdash;</div><div class="l">in asteptarea unui om (nepublicat)</div></div>'
        : '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(A.review.length) + '</div><div class="l">in asteptarea unui om</div></div>') +
      '</div></section>';

    var byType = {};
    A.contributing.forEach(function (r) { byType[r[0]] = byType[r[0]] || [0, 0]; byType[r[0]][1] = r[1]; });
    A.primary.forEach(function (r) { byType[r[0]] = byType[r[0]] || [0, 0]; byType[r[0]][0] = r[1]; });
    var typeRows = Object.keys(byType).sort(function (a, b) {
      return (byType[b][0] + byType[b][1]) - (byType[a][0] + byType[a][1]);
    }).map(function (k) {
      return '<tr><td>' + errorPill(k, 10) + '</td>' +
        '<td class="r" style="font-weight:700;">' + fmtNum(byType[k][0]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + fmtNum(byType[k][1]) + '</td>' +
        '<td class="r">' + fmtNum(byType[k][0] + byType[k][1]) + '</td></tr>';
    }).join("");
    html += blk("Distributia cauzelor", "principala vs. contribuitoare — sunt afirmatii diferite",
      '<table class="data"><thead><tr><th>Tip</th><th class="r">Principala</th><th class="r">Contribuitoare</th><th class="r">Total</th></tr></thead><tbody>' + typeRows + '</tbody></table>');

    var horizonRows = A.by_horizon.map(function (r) {
      var rate = r[1] ? r[2] / r[1] : null;
      return '<tr><td class="mono" style="font-weight:700;">' + esc(r[0]) + '</td>' +
        '<td class="r">' + fmtNum(r[1]) + '</td><td class="r">' + fmtNum(r[2]) + '</td>' +
        '<td class="r" style="font-weight:700;">' + pct(rate) + '</td></tr>';
    }).join("");
    html += blk("Dupa orizont", "rata este calculata doar peste rezultatele evaluabile",
      '<table class="data"><thead><tr><th>Orizont</th><th class="r">Evaluate</th><th class="r">Cu eroare</th><th class="r">Rata</th></tr></thead><tbody>' + horizonRows + '</tbody></table>');

    var modelRows = A.models.map(function (m) {
      var rate = m[1] ? m[2] / m[1] : null;
      var small = m[1] < 30;
      return '<tr><td class="mono" style="font-size:10px;">' + esc(m[0]) + '</td>' +
        '<td class="r">' + fmtNum(m[1]) + (small ? ' <span class="pill" style="border:1px solid var(--accent);color:var(--accent-dark);font-size:9px;">esantion mic</span>' : '') + '</td>' +
        '<td class="r" style="font-weight:700;">' + (small ? "—" : pct(rate)) + '</td>' +
        '<td class="r">' + fmtNum(m[3]) + '</td><td class="r">' + fmtNum(m[4]) + '</td>' +
        '<td class="r">' + fmtNum(m[5]) + '</td><td class="r">' + fmtNum(m[6]) + '</td>' +
        '<td class="r" style="color:#00795a;">' + fmtNum(m[7]) + '</td></tr>';
    }).join("");
    html += blk("Profil de eroare pe model", "sub 30 de observatii nu se afiseaza nicio rata",
      '<table class="data"><thead><tr><th>Model</th><th class="r">Evaluate</th><th class="r">Rata eroare</th><th class="r">Predictie</th><th class="r">Magnitudine</th><th class="r">Orizont</th><th class="r">Sincronizare</th><th class="r">Pierdere normala</th></tr></thead><tbody>' + (modelRows || '<tr><td colspan="8" class="empty">Fara date</td></tr>') + '</tbody></table>');

    var evidenceRows = A.evidence_kinds.map(function (e) {
      return '<tr><td class="mono">' + esc(e[0]) + '</td><td class="r">' + fmtNum(e[1]) + '</td></tr>';
    }).join("");
    html += blk("Dovezi, dupa tip", "fiecare concluzie citeaza numerele care au produs-o",
      '<table class="data"><thead><tr><th>Tip dovada</th><th class="r">Randuri</th></tr></thead><tbody>' + evidenceRows + '</tbody></table>');

    var caseRows = A.recent.map(function (r) {
      return '<tr><td class="mono" style="font-size:10px;">' + esc(r[11] || r[1]) + '</td>' +
        '<td class="mono">' + esc(r[2]) + '</td>' +
        '<td>' + errorPill(r[3], 10) + '</td>' +
        '<td>' + confPill(r[4]) + '</td>' +
        '<td>' + esc(r[5]) + '</td>' +
        '<td class="r">' + sgn(r[9]) + '</td><td class="r">' + sgn(r[10]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + fmtNum(r[13]) + '</td>' +
        '<td style="font-size:10px;color:var(--muted);">' + esc(r[7]) + '</td></tr>';
    }).join("");
    html += blk("Cazuri individuale", "cele mai severe intai — asteptat, realizat, si cate dovezi sustin concluzia",
      '<div style="overflow-x:auto;"><table class="data"><thead><tr><th>Instrument</th><th>Orizont</th><th>Cauza principala</th><th>Incredere</th><th>Severitate</th><th class="r">Asteptat</th><th class="r">Realizat</th><th class="r">Dovezi</th><th>Rezumat</th></tr></thead><tbody>' + (caseRows || emptyRow(9, "attribution.recent", "Niciun caz")) + '</tbody></table></div>');

    if (unpublished("attribution.review")) html += blk("Coada de revizuire umana", null, UNPUB);
    if (A.review.length) {
      var reviewRows = A.review.map(function (r) {
        return '<tr><td class="mono" style="font-size:10px;">' + esc(r[1]) + '</td>' +
          '<td class="mono">' + esc(r[2]) + '</td>' +
          '<td>' + esc(r[6]) + '</td>' +
          '<td style="font-size:10px;">' + esc(r[3]) + '</td>' +
          '<td style="font-size:10px;color:var(--muted);">' + esc(r[5]) + '</td></tr>';
      }).join("");
      html += blk("Coada de revizuire umana", "cazuri in care regulile nu au putut decide",
        '<table class="data"><thead><tr><th>Subiect</th><th>Orizont</th><th>Severitate</th><th>Motiv</th><th>Verificare recomandata</th></tr></thead><tbody>' + reviewRows + '</tbody></table>' +
        '<div class="blk-body" style="font-size:11px;color:var(--muted);line-height:1.6;padding-top:0;">' +
        'Aceste cazuri nu se inchid automat. Coada exista fiindca regulile nu au putut decide, deci o regula nu poate decide nici ca s-a terminat.' +
        '</div>');
    }

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid #ae6c00;font-size:11px;line-height:1.6;">' +
      '<strong>Ce nu spune aceasta pagina.</strong> Increderea este o eticheta ordinala, nu o probabilitate: nimic nu a verificat vreodata ' +
      'cat de des o atribuire se dovedeste corecta, iar un numar precum 0,87 ar sugera o calibrare care nu exista. ' +
      'Severitatea spune cat de mult a contat, nu cat de siguri suntem — cele doua sunt separate deliberat. ' +
      'Nicio concluzie de aici nu modifica vreun model, prag, strategie, limita de risc sau capital.' +
      '</div></section>';

    return html;
  }

  // Phase 21. One definition of how an experience class and a pattern
  // quality are shown, so the tables cannot drift apart.
  var CLASS_LABEL = {
    successful:      ["Reusit", "#00795a"],
    unsuccessful:    ["Nereusit", "#ae1800"],
    mixed:           ["Mixt", "#ae6c00"],
    expected_loss:   ["Pierdere normala", "#8a8a8a"],
    expected_win:    ["Castig normal", "#00795a"],
    unexpected_loss: ["Pierdere neobisnuita", "#ae1800"],
    unexpected_win:  ["Castig neobisnuit", "#ae6c00"],
    no_clear_result: ["Fara rezultat clar", "#8a8a8a"]
  };
  var PATQ_LABEL = {
    confirmed:       ["Confirmat", "#00795a", "esantion suficient si stabil intre subperioade"],
    weak:            ["Slab", "#8a8a8a", "sub 30 de experiente — nu se citeaza nicio rata"],
    conflicting:     ["Contradictoriu", "#ae1800", "subpopulatiile nu sunt de acord; o medie nu descrie niciuna"],
    unstable:        ["Instabil", "#ae6c00", "rata variaza mult intre subperioade"],
    stale:           ["Invechit", "#8a8a8a", "cea mai recenta dovada e veche"],
    superseded:      ["Inlocuit", "#8a8a8a", ""],
    requires_review: ["De revizuit", "#ae6c00", "destule observatii, prea putin istoric"]
  };

  function classPill(c) {
    var e = CLASS_LABEL[String(c || "").toLowerCase()];
    if (!e) return esc(String(c || ""));
    return '<span class="pill" style="border:1px solid ' + e[1] + ';color:' + e[1] + ';font-size:9px;">' + e[0] + '</span>';
  }
  function patQualityPill(q) {
    var e = PATQ_LABEL[String(q || "").toLowerCase()];
    if (!e) return esc(String(q || ""));
    return '<span class="pill" title="' + esc(e[2]) + '" style="border:1px solid ' + e[1] + ';color:' + e[1] + ';font-size:9px;">' + e[0] + '</span>';
  }

  function viewMemory() {
    if (!D.memory.available) {
      return pageHead("Inteligenta · memorie", "Memorie", null) +
        blk("Fara date", null, '<div class="empty">Faza 21 nu a rulat inca. Ruleaza <span class="mono">scripts/build_memory.py --apply</span>.</div>');
    }
    var M = D.memory;
    var pct = function (v, d) { return v === null || v === undefined ? "—" : (100 * v).toFixed(d === undefined ? 1 : d) + "%"; };
    var sgn = function (v) { return v === null || v === undefined ? "—" : (v >= 0 ? "+" : "") + (100 * v).toFixed(2) + "%"; };
    var cond = function (raw) { try { var o = JSON.parse(raw); return Object.keys(o).sort().map(function (k) { return k + "=" + o[k]; }).join(" · "); } catch (e) { return esc(String(raw)); } };

    var validated = 0, experimental = 0, incomplete = 0;
    M.by_quality.forEach(function (r) {
      if (r[0] === "validated") validated = r[1];
      else if (r[0] === "experimental") experimental = r[1];
      else if (r[0] === "incomplete") incomplete = r[1];
    });

    var html = pageHead("Inteligenta · ce a trait sistemul pana acum", "Memorie",
      [["Experiente", fmtNum(M.total)], ["Tipare", fmtNum(M.patterns_total)]]);

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Ce este memoria.</strong> O experienta este o imbinare, nu o parafraza: context la momentul deciziei + ce s-a asteptat + ce s-a intamplat + ce eroare a fost atribuita + dovezile. ' +
      'Nimic nu este inventat si nicio propozitie de aici nu poate fi urmarita inapoi la altceva decat la un rand. ' +
      '<strong>Un tipar descrie o co-aparitie, nu o cauza</strong>, si nu spune ce se va intampla data viitoare. ' +
      'Experienta <em>experimentala</em> (model nepromovat) este pastrata dar niciodata amestecata cu cea de productie. ' +
      'Versiuni: memorie <span class="mono">' + esc(M.memory_version) + '</span>, ' + fmtNum(M.evidence_rows) + ' legaturi tipar&rarr;experienta.' +
      '</div></section>';

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(5,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(validated) + '</div><div class="l">validate</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;color:var(--accent-dark);">' + fmtNum(experimental) + '</div><div class="l">experimentale</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;color:var(--muted);">' + fmtNum(incomplete) + '</div><div class="l">incomplete</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(M.patterns_total) + '</div><div class="l">tipare</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(M.timeline.length) + '</div><div class="l">zile de istoric</div></div>' +
      '</div></section>';

    var classRows = M.by_class.map(function (r) {
      return '<tr><td>' + classPill(r[0]) + '</td><td class="r" style="font-weight:700;">' + fmtNum(r[1]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + pct(r[1] / M.total) + '</td></tr>';
    }).join("");
    html += blk("Clasificarea experientei", "condusa de atribuire, nu de profit — un rezultat profitabil poate fi tot o decizie slaba",
      '<table class="data"><thead><tr><th>Clasa</th><th class="r">N</th><th class="r">Pondere</th></tr></thead><tbody>' + classRows + '</tbody></table>');

    var patQualRows = M.patterns_by_quality.map(function (r) {
      return '<tr><td>' + patQualityPill(r[0]) + '</td><td class="r" style="font-weight:700;">' + fmtNum(r[1]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + pct(r[1] / (M.patterns_total || 1)) + '</td></tr>';
    }).join("");
    html += blk("Calitatea tiparelor", "majoritatea sunt slabe, fiindca istoricul e scurt — asta este constatarea, nu un defect",
      '<table class="data"><thead><tr><th>Calitate</th><th class="r">N</th><th class="r">Pondere</th></tr></thead><tbody>' + patQualRows + '</tbody></table>');

    var patRows = M.top_patterns.map(function (r) {
      var small = r[2] < 30;
      return '<tr><td style="font-size:10px;">' + esc(cond(r[1])) + '</td>' +
        '<td class="mono" style="font-size:10px;color:var(--muted);">' + esc(r[0]) + '</td>' +
        '<td class="r">' + fmtNum(r[2]) + '</td>' +
        '<td class="r" style="font-weight:700;">' + (small ? "—" : pct(r[3])) + '</td>' +
        '<td class="r">' + (small ? "—" : sgn(r[4])) + '</td>' +
        '<td>' + patQualityPill(r[5]) + '</td>' +
        '<td style="font-size:10px;color:var(--muted);">' + esc(r[7]) + '</td>' +
        '<td class="r" style="color:var(--accent-dark);">' + fmtNum(r[9]) + '</td></tr>';
    }).join("");
    html += blk("Cele mai sustinute tipare", "sub 30 de experiente nu se afiseaza nicio rata",
      '<div style="overflow-x:auto;"><table class="data"><thead><tr><th>Conditii</th><th>Familie</th><th class="r">N</th><th class="r">Rata succes</th><th class="r">Randament mediu</th><th>Calitate</th><th>Stabilitate</th><th class="r">Din model nepromovat</th></tr></thead><tbody>' + (patRows || emptyRow(9, "memory.top_patterns[instrument-named]", "Niciun tipar")) + '</tbody></table></div>');

    var famTable = function (title, note, rows) {
      var body = rows.map(function (r) {
        var small = r[1] < 30;
        return '<tr><td style="font-size:10px;">' + esc(cond(r[0])) + '</td>' +
          '<td class="r">' + fmtNum(r[1]) + '</td>' +
          '<td class="r" style="font-weight:700;">' + (small ? "—" : pct(r[2])) + '</td>' +
          '<td class="r">' + (small ? "—" : sgn(r[3])) + '</td>' +
          '<td>' + patQualityPill(r[4]) + '</td></tr>';
      }).join("");
      return blk(title, note, '<table class="data"><thead><tr><th>Conditii</th><th class="r">N</th><th class="r">Rata succes</th><th class="r">Mediu</th><th>Calitate</th></tr></thead><tbody>' + (body || '<tr><td colspan="5" class="empty">Fara date</td></tr>') + '</tbody></table>');
    };
    html += famTable("Memoria modelelor", "un istoric, nu un verdict — promovarea ramane o decizie umana", M.model_memory);
    html += famTable("Memoria evenimentelor", "co-aparitie; nimic de aici nu stabileste ca evenimentul a cauzat miscarea", M.event_memory);
    html += unpublished("memory.instrument_memory") ? blk("Memoria instrumentelor", null, UNPUB)
      : famTable("Memoria instrumentelor", "un singur instrument e cel mai usor loc de supra-ajustare", M.instrument_memory);
    html += famTable("Memoria regimurilor", "goala prin date, nu prin proiectare: market_regime nu e populat nicaieri", M.regime_memory);

    var timelineRows = M.timeline.map(function (r) {
      var max = Math.max.apply(null, M.timeline.map(function (x) { return x[1]; })) || 1;
      return '<div style="display:grid;grid-template-columns:90px 1fr 50px;align-items:center;gap:10px;border-bottom:1px solid var(--line);padding:4px 0;font-size:11px;">' +
        '<span class="mono">' + esc(r[0]) + '</span>' +
        '<span style="height:8px;background:var(--line);"><span style="display:block;height:8px;width:' + (100 * r[1] / max).toFixed(0) + '%;background:var(--ink);"></span></span>' +
        '<span style="text-align:right;font-weight:700;">' + r[1] + '</span></div>';
    }).join("");
    html += blk("Cronologia memoriei", "cand a devenit cunoscuta fiecare experienta — nu cand a fost scris randul",
      '<div class="blk-body">' + timelineRows + '</div>');

    if (M.snapshots.length) {
      var snapRows = M.snapshots.map(function (s) {
        return '<tr><td class="mono">' + esc(String(s[0]).slice(0, 10)) + '</td>' +
          '<td class="r">' + fmtNum(s[1]) + '</td><td class="r">' + fmtNum(s[2]) + '</td>' +
          '<td class="r">' + fmtNum(s[3]) + '</td><td class="r" style="color:var(--accent-dark);">' + fmtNum(s[4]) + '</td></tr>';
      }).join("");
      html += blk("Instantanee", "ce stia sistemul la un moment dat",
        '<table class="data"><thead><tr><th>La data</th><th class="r">Experiente</th><th class="r">Tipare</th><th class="r">Validate</th><th class="r">Experimentale</th></tr></thead><tbody>' + snapRows + '</tbody></table>');
    }

    var recentRows = M.recent.map(function (r) {
      return '<tr><td class="mono" style="font-size:10px;">' + esc(r[4] || r[2]) + '</td>' +
        '<td class="mono">' + esc(r[3]) + '</td>' +
        '<td>' + esc(r[5]) + '</td>' +
        '<td class="r">' + sgn(r[6]) + '</td><td class="r">' + sgn(r[7]) + '</td>' +
        '<td>' + classPill(r[10]) + '</td>' +
        '<td style="font-size:10px;color:var(--muted);">' + esc(r[9] || "—") + '</td>' +
        '<td class="r" style="color:var(--muted);">' + fmtNum(r[12]) + '</td>' +
        '<td class="mono" style="font-size:10px;color:var(--muted);">' + esc(String(r[13] || "").slice(0, 10)) + '</td></tr>';
    }).join("");
    html += blk("Experiente recente", "cele mai recent devenite cunoscute",
      '<div style="overflow-x:auto;"><table class="data"><thead><tr><th>Instrument</th><th>Orizont</th><th>Directie</th><th class="r">Asteptat</th><th class="r">Realizat</th><th>Clasa</th><th>Cauza principala</th><th class="r">Dovezi</th><th>Cunoscuta din</th></tr></thead><tbody>' + (recentRows || emptyRow(9, "memory.recent", "Nicio experienta")) + '</tbody></table></div>');

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid #ae6c00;font-size:11px;line-height:1.6;">' +
      '<strong>Ce nu spune aceasta pagina.</strong> Un tipar este o observatie despre co-aparitie: nu stabileste o cauza si nu prezice. ' +
      'Increderea in memorie este o eticheta ordinala si este un lucru diferit de increderea modelului si de scorul de incredere al semnalului. ' +
      'Contradictiile intre tipare sunt pastrate vizibile, nu rezolvate — care generalizeaza este o intrebare de cercetare, nu un departajaj. ' +
      'Nimic de aici nu modifica vreun model, prag, strategie, dimensionare, risc, executie sau capital.' +
      '</div></section>';

    return html;
  }


  // ==================================================================
  // Phase 22 - Experiment Lab (67, 68, 69, 70)
  //
  // Read-only over tables only the CLI writes. There is no "run" button
  // and there cannot be one: the dashboard is a static file with no
  // server behind it, and 80 forbids arbitrary execution through a
  // public interface. Where an action is the sensible next step the
  // page shows the exact command instead, which is honest about where
  // the capability lives.
  // ==================================================================
  var EXPDEC_LABEL = {
    pass:         ["Trecut", "#00795a", "criteriile definite INAINTE de rulare au fost indeplinite — nu inseamna profitabil"],
    fail:         ["Cazut", "#ae1800", "cel putin un criteriu predefinit nu a fost indeplinit"],
    inconclusive: ["Neconcludent", "#ae6c00", "dovezile nu sustin nici trecerea, nici respingerea"]
  };
  var EXPST_LABEL = {
    draft:        ["Ciorna", "#8a8a8a"],
    planned:      ["Planificat", "#8a8a8a"],
    queued:       ["In asteptare", "#8a8a8a"],
    running:      ["Ruleaza", "#ae6c00"],
    completed:    ["Incheiat", "#00795a"],
    passed:       ["Trecut", "#00795a"],
    rejected:     ["Respins", "#ae1800"],
    inconclusive: ["Neconcludent", "#ae6c00"],
    failed:       ["Esuat", "#ae1800"],
    cancelled:    ["Anulat", "#8a8a8a"]
  };
  var EXPSRC_LABEL = {
    researcher:        "cercetator",
    memory_pattern:    "tipar din memorie",
    error_attribution: "eroare recurenta",
    literature:        "literatura"
  };

  function expDecPill(d) {
    if (!d) return '<span class="pill" style="border:1px solid var(--line);color:var(--muted);font-size:9px;" title="propunerea nu a fost rulata">nerulat</span>';
    var e = EXPDEC_LABEL[String(d).toLowerCase()];
    if (!e) return esc(String(d));
    return '<span class="pill" title="' + esc(e[2]) + '" style="border:1px solid ' + e[1] + ';color:' + e[1] + ';font-size:9px;">' + e[0] + '</span>';
  }
  function expStatusPill(s) {
    var e = EXPST_LABEL[String(s || "").toLowerCase()];
    if (!e) return esc(String(s || ""));
    return '<span class="pill" style="border:1px solid ' + e[1] + ';color:' + e[1] + ';font-size:9px;">' + e[0] + '</span>';
  }
  function expN(raw) {
    // The stored blob is an ArmMetrics, whose field is `sample_size`.
    // Reading `n` returned undefined every time, so the N column was
    // permanently "—" on rows that had a perfectly good sample size.
    try {
      var o = JSON.parse(raw);
      return (o && o.sample_size !== undefined && o.sample_size !== null) ? o.sample_size : null;
    } catch (e) { return null; }
  }
  function expList(raw) {
    try { var o = JSON.parse(raw); return (o && o.length) ? o : []; } catch (e) { return []; }
  }
  function expSgn(v, d) {
    return (v === null || v === undefined) ? "—" : (v >= 0 ? "+" : "") + (100 * v).toFixed(d === undefined ? 2 : d) + "%";
  }
  function expCmd(text) {
    return '<div class="mono" style="font-size:10px;background:var(--paper2);border:1px solid var(--line);padding:6px 8px;margin-top:6px;overflow-x:auto;white-space:nowrap;">' + esc(text) + '</div>';
  }

  window.MLSetExpFilter = function (k, v) { state.expFilter[k] = v; render(); };

  function expFiltered() {
    var f = state.expFilter;
    return D.experiments.listing.filter(function (r) {
      if (f.type && r[2] !== f.type) return false;
      if (f.status && r[3] !== f.status) return false;
      if (f.source && r[6] !== f.source) return false;
      if (f.decision === "__none" ? r[10] : (f.decision && r[10] !== f.decision)) return false;
      if (f.q) {
        var hay = (String(r[1]) + " " + String(r[4])).toLowerCase();
        if (hay.indexOf(f.q.toLowerCase()) === -1) return false;
      }
      return true;
    });
  }

  function viewExperiments() {
    if (!D.experiments.available) {
      return pageHead("Cercetare · laborator", "Experimente", null) +
        blk("Fara date", null, '<div class="empty">Faza 22 nu a rulat inca pe aceasta baza de date. Ruleaza <span class="mono">scripts/run_experiment.py --propose --apply</span>.</div>');
    }
    var X = D.experiments;
    var rows = expFiltered();

    var html = pageHead("Cercetare · ipoteze testate impotriva propriei evidente", "Experimente",
      [["Definite", fmtNum(X.total)], ["Rulate", fmtNum(X.decided)]]);

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Ce inseamna TRECUT.</strong> Ca au fost indeplinite criteriile scrise <em>inainte</em> de rulare. Nu inseamna profitabil, nu inseamna de pus in productie, si nu promoveaza nimic: ' +
      'criteriile fac parte din amprenta experimentului, deci succesul nu poate fi redefinit dupa ce raspunsul e vizibil. ' +
      '<strong>O ciorna nu este o dovada.</strong> Din ' + fmtNum(X.total) + ' experimente definite, ' + fmtNum(X.decided) + ' au fost efectiv rulate; restul sunt propuneri. ' +
      'Impartirea este cronologica, niciodata aleatoare, iar efectul raportat este cel <em>in afara esantionului</em>. ' +
      'Versiune metodologie <span class="mono">' + esc(X.method_version) + '</span>.' +
      '</div></section>';

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(6,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(X.total) + '</div><div class="l">definite</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;color:var(--muted);">' + fmtNum(X.drafted) + '</div><div class="l">ciorne (nerulate)</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;">' + fmtNum(X.completed) + '</div><div class="l">duse pana la un verdict</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;color:#00795a;">' + fmtNum(X.passed) + '</div><div class="l">trecute</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;color:var(--accent-dark);">' + fmtNum(X.failed) + '</div><div class="l">cazute</div></div>' +
      '<div class="cell"><div class="n" style="font-size:26px;color:#ae6c00;">' + fmtNum(X.inconclusive) + '</div><div class="l">neconcludente</div></div>' +
      '</div></section>';

    if (X.decided === 0) {
      html += blk("Nicio ipoteza testata inca", null,
        '<div class="empty" style="text-align:left;line-height:1.6;">Exista ' + fmtNum(X.total) + ' propuneri si niciun rezultat. ' +
        'Pagina nu raporteaza o rata de reusita, fiindca nu exista niciuna de raportat.' +
        expCmd("PYTHONPATH=src python scripts/run_experiment.py --run <experiment_id> --apply") + '</div>');
    } else if (X.spans_zero > 0) {
      html += blk("Cate intervale includ zero", "un interval care contine zero nu este o reusita ratata la limita — este absenta unui efect masurabil",
        '<div class="blk-body" style="font-size:11px;line-height:1.6;">' + fmtNum(X.spans_zero) + ' din ' + fmtNum(X.decided) +
        ' rezultate au un interval bootstrap care include zero.</div>');
    }

    if (X.duplicate_comparisons > 0) {
      html += blk("Experimente care repeta o comparatie existenta",
        "acelasi evaluator, aceiasi parametri, acelasi esantion — numele difera, masuratoarea nu",
        '<div class="blk-body" style="font-size:11px;line-height:1.6;">' +
        fmtNum(X.duplicate_comparisons) + ' din ' + fmtNum(X.total) +
        ' experimente masoara ceva ce alt experiment masoara deja. ' +
        'Citite ca rezultate separate, ar inmulti dovada fara sa adauge una. ' +
        'Corectia pentru testare multipla nu le prinde: stau in familii diferite.' +
        '</div>');
    }

    // ---- filters (67) -------------------------------------------
    var opts = function (key, pairs, label) {
      return '<select class="field" onchange="MLSetExpFilter(\'' + key + '\', this.value)"><option value="">' + label + '</option>' +
        pairs.map(function (pr) {
          return '<option value="' + esc(pr[0]) + '"' + (state.expFilter[key] === pr[0] ? " selected" : "") + '>' + esc(pr[1]) + ' · ' + pr[2] + '</option>';
        }).join("") + '</select>';
    };
    html += '<section class="blk"><div class="blk-body" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">' +
      opts("type", X.by_type.map(function (r) { return [r[0], r[0], r[1]]; }), "toate tipurile") +
      opts("status", X.by_status.map(function (r) { return [r[0], (EXPST_LABEL[r[0]] || [r[0]])[0], r[1]]; }), "toate starile") +
      opts("source", X.by_source.map(function (r) { return [r[0], EXPSRC_LABEL[r[0]] || r[0], r[1]]; }), "toate sursele") +
      opts("decision", X.by_decision.map(function (r) { return [r[0], (EXPDEC_LABEL[r[0]] || [r[0]])[0], r[1]]; }), "toate verdictele") +
      '<input class="field" placeholder="cauta in nume si ipoteza" value="' + esc(state.expFilter.q || "") +
      '" oninput="MLSetExpFilter(\'q\', this.value)" style="flex:1;min-width:180px;">' +
      '<span style="font-size:10px;color:var(--muted);">' + fmtNum(rows.length) + ' din ' + fmtNum(X.listing.length) + '</span>' +
      '</div></section>';

    var listRows = rows.map(function (r) {
      var n = expN(r[16]);
      var gap = (r[11] !== null && r[12] !== null) ? (r[12] - r[11]) : null;
      return '<tr class="rowlink" onclick="MLGo(\'experiment\',\'' + esc(r[0]) + '\')">' +
        '<td style="font-size:10px;">' + esc(r[1]) + '</td>' +
        '<td style="font-size:10px;color:var(--muted);">' + esc(EXPSRC_LABEL[r[6]] || r[6]) + '</td>' +
        '<td>' + expStatusPill(r[3]) + '</td>' +
        '<td>' + expDecPill(r[10]) + '</td>' +
        '<td class="r" style="font-weight:700;">' + expSgn(r[11]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + expSgn(r[12]) + '</td>' +
        '<td class="r" style="color:' + (gap !== null && gap > 0.02 ? "var(--accent-dark)" : "var(--muted)") + ';">' + expSgn(gap) + '</td>' +
        '<td class="r" style="font-size:10px;color:var(--muted);">' + (r[13] === null ? "—" : "[" + expSgn(r[13], 1) + ", " + expSgn(r[14], 1) + "]") + '</td>' +
        '<td class="r">' + (n === null ? "—" : fmtNum(n)) + '</td></tr>';
    }).join("");
    html += blk("Experimente", "efectul principal este cel din afara esantionului; diferenta fata de esantion arata cat s-a potrivit candidatul pe datele lui",
      '<table class="data"><thead><tr><th>Nume</th><th>Sursa</th><th>Stare</th><th>Verdict</th>' +
      '<th class="r">Efect (OOS)</th><th class="r">In esantion</th><th class="r">Diferenta</th><th class="r">Interval</th><th class="r">N</th></tr></thead><tbody>' +
      (listRows || '<tr><td colspan="9" class="empty">Niciun experiment nu trece de filtre.</td></tr>') + '</tbody></table>');

    if (X.overfit.length) {
      var ofRows = X.overfit.map(function (r) {
        return '<tr><td style="font-size:10px;">' + esc(r[0]) + '</td>' +
          '<td class="r">' + expSgn(r[1]) + '</td><td class="r">' + expSgn(r[2]) + '</td>' +
          '<td class="r" style="font-weight:700;color:' + (r[3] > 0.02 ? "var(--accent-dark)" : "var(--ink)") + ';">' + expSgn(r[3]) + '</td>' +
          '<td>' + expDecPill(r[4]) + '</td></tr>';
      }).join("");
      html += blk("Supra-potrivire, masurata", "un efect mare in esantion care dispare in afara lui este semnatura potrivirii pe date, nu a unui efect",
        '<table class="data"><thead><tr><th>Experiment</th><th class="r">In esantion</th><th class="r">In afara</th><th class="r">Diferenta</th><th>Verdict</th></tr></thead><tbody>' + ofRows + '</tbody></table>');
    }

    if (X.families.length) {
      var famRows = X.families.map(function (r) {
        return '<tr><td style="font-size:10px;">' + esc(r[0]) + '</td><td class="r">' + fmtNum(r[1]) + '</td>' +
          '<td style="font-size:10px;color:var(--muted);">' + esc(r[2] || "") + '</td></tr>';
      }).join("");
      html += blk("Familii de ipoteze", "cate experimente ating aceeasi idee — numarul conteaza fiindca a 20-a incercare pe aceeasi ipoteza trece si din intamplare",
        '<table class="data"><thead><tr><th>Familie</th><th class="r">Experimente</th><th>Enunt</th></tr></thead><tbody>' + famRows + '</tbody></table>');
    }

    return html;
  }

  function viewExperiment(id) {
    var X = D.experiments;
    var r = null;
    if (X.available) {
      for (var i = 0; i < X.listing.length; i++) { if (X.listing[i][0] === id) { r = X.listing[i]; break; } }
    }
    if (!r) {
      return pageHead("Cercetare · experiment", "Experiment", null) +
        blk("Negasit", null, '<div class="empty">Nu exista niciun experiment cu identificatorul <span class="mono">' + esc(String(id || "")) + '</span>.</div>');
    }

    var n_b = expN(r[15]), n_c = expN(r[16]);
    var gap = (r[11] !== null && r[12] !== null) ? (r[12] - r[11]) : null;
    var html = '<div class="blk-body" style="border-bottom:1px solid var(--line);padding:14px 24px;">' +
      '<button class="backbtn" onclick="MLGo(\'experiments\')">← inapoi la Experimente</button></div>';
    html += pageHead("Cercetare · experiment", r[1],
      [["Tip", esc(r[2])], ["Stare", esc((EXPST_LABEL[r[3]] || [r[3]])[0])]]);

    html += '<section class="blk"><div class="blk-body" style="font-size:11px;line-height:1.7;">' +
      '<div style="margin-bottom:8px;"><strong>Ipoteza.</strong> ' + esc(r[4]) + '</div>' +
      '<div style="margin-bottom:8px;"><strong>Mecanismul propus.</strong> ' + esc(r[5]) + '</div>' +
      (r[28] ? '<div style="margin-bottom:8px;"><strong>Efect asteptat.</strong> ' + esc(r[28]) + '</div>' : "") +
      '<div style="color:var(--muted);"><strong>De ce exista.</strong> ' + esc(EXPSRC_LABEL[r[6]] || r[6]) +
      (r[9] ? ' · <span class="mono">' + esc(r[9]) + '</span>' : "") +
      (r[6] === "memory_pattern" ? ' — o ipoteza extrasa din exact inregistrarea pe care va fi testata; corelatia care a sugerat-o nu este o dovada pentru ea.' : "") +
      '</div></div></section>';

    html += blk("Bratele comparatiei", "un singur lucru difera; ce s-a schimbat este calculat din definitii, nu declarat",
      '<table class="data"><tbody>' +
      '<tr><td style="width:120px;color:var(--muted);">Referinta</td><td>' + esc(r[21]) + (n_b === null ? "" : ' <span style="color:var(--muted);">· N=' + fmtNum(n_b) + '</span>') + '</td></tr>' +
      '<tr><td style="color:var(--muted);">Candidat</td><td>' + esc(r[22]) + (n_c === null ? "" : ' <span style="color:var(--muted);">· N=' + fmtNum(n_c) + '</span>') + '</td></tr>' +
      '<tr><td style="color:var(--muted);">Variabile schimbate</td><td class="mono" style="font-size:10px;">' + esc(expList(r[23]).join(", ") || "—") + '</td></tr>' +
      '<tr><td style="color:var(--muted);">Metrica</td><td class="mono" style="font-size:10px;">' + esc(r[27] || "") + '</td></tr>' +
      '</tbody></table>');

    var crit = "";
    try {
      var c = JSON.parse(r[29] || "{}");
      crit = Object.keys(c).sort().map(function (k) {
        return '<tr><td style="color:var(--muted);width:220px;">' + esc(k) + '</td><td class="mono" style="font-size:10px;">' + esc(String(c[k])) + '</td></tr>';
      }).join("");
    } catch (e) { crit = ""; }
    html += blk("Criterii de acceptare", "scrise inainte de rulare si incluse in amprenta — daca s-ar schimba, experimentul ar deveni altul si rularea ar fi refuzata",
      '<table class="data"><tbody>' + (crit || '<tr><td class="empty">—</td></tr>') + '</tbody></table>');

    if (r[10]) {
      html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(4,1fr);">' +
        '<div class="cell"><div class="n" style="font-size:24px;">' + expSgn(r[11]) + '</div><div class="l">efect in afara esantionului</div></div>' +
        '<div class="cell"><div class="n" style="font-size:24px;color:var(--muted);">' + expSgn(r[12]) + '</div><div class="l">efect in esantion</div></div>' +
        '<div class="cell"><div class="n" style="font-size:24px;color:' + (gap !== null && gap > 0.02 ? "var(--accent-dark)" : "var(--ink)") + ';">' + expSgn(gap) + '</div><div class="l">diferenta (supra-potrivire)</div></div>' +
        '<div class="cell"><div class="n" style="font-size:16px;padding-top:6px;">' + expDecPill(r[10]) + '</div><div class="l">verdict</div></div>' +
        '</div></section>';

      html += blk("Interval bootstrap", "daca intervalul include zero, datele nu deosebesc candidatul de referinta",
        '<div class="blk-body" style="font-size:12px;">' +
        (r[13] === null ? "—" : '[' + expSgn(r[13]) + ", " + expSgn(r[14]) + ']' +
          ((r[13] <= 0 && r[14] >= 0) ? ' <span style="color:var(--accent-dark);">· include zero</span>' : '')) +
        '</div>');

      var reasons = expList(r[24]).map(function (x) { return '<li style="margin-bottom:4px;">' + esc(String(x)) + '</li>'; }).join("");
      html += blk("Motivele verdictului", "fiecare criteriu verificat este consemnat, indiferent daca a trecut sau nu",
        '<div class="blk-body"><ul style="font-size:11px;line-height:1.6;margin:0;padding-left:18px;">' + (reasons || '<li>—</li>') + '</ul></div>');

      var lims = expList(r[25]).map(function (x) { return '<li style="margin-bottom:4px;">' + esc(String(x)) + '</li>'; }).join("");
      if (lims) {
        html += blk("Limite", "raportate impreuna cu rezultatul, nu separat de el",
          '<div class="blk-body"><ul style="font-size:11px;line-height:1.6;margin:0;padding-left:18px;color:var(--muted);">' + lims + '</ul></div>');
      }

      html += blk("Robustete si selectie", null,
        '<table class="data"><tbody>' +
        '<tr><td style="width:220px;color:var(--muted);">Felii care confirma</td><td>' + fmtNum(r[18]) + ' din ' + fmtNum(r[17]) + '</td></tr>' +
        '<tr><td style="color:var(--muted);">Semnificatie economica</td><td>' + (r[19] === null ? "—" : (r[19] ? "da" : "nu")) + '</td></tr>' +
        '<tr><td style="color:var(--muted);">Experimente in familie</td><td>' + fmtNum(r[20]) + '</td></tr>' +
        '<tr><td style="color:var(--muted);">Raport de complexitate</td><td>' + (r[31] === null ? "—" : String(r[31])) + '</td></tr>' +
        '</tbody></table>');
    } else {
      html += blk("Nerulat", null,
        '<div class="empty" style="text-align:left;line-height:1.6;">Aceasta este o propunere. Nu exista niciun rezultat, deci nu exista nimic de interpretat.' +
        expCmd("PYTHONPATH=src python scripts/run_experiment.py --run " + id + " --apply") + '</div>');
    }

    html += '<section class="blk"><div class="blk-body" style="font-size:10px;color:var(--muted);">' +
      'Amprenta <span class="mono">' + esc(r[26]) + '</span> · creat ' + esc(String(r[7] || "")) +
      '</div></section>';
    return html;
  }


  // ==================================================================
  // Phase 23 - Autonomous Research Lab (78, 79, 80)
  //
  // Read-only. The page leads with what the researcher REFUSED to
  // test and what it failed to show, because a research programme is
  // described far better by those than by its handful of successes.
  // ==================================================================
  var RTRIAGE_LABEL = {
    testable:          ["Testabil", "#00795a", "poate deveni o ipoteza"],
    untestable:        ["Netestabil", "#ae6c00", "nimic din sistem nu poate exprima testul"],
    insufficient_data: ["Date insuficiente", "#8a8a8a", "sub pragul de 30 de observatii"],
    duplicate:         ["Duplicat", "#8a8a8a", "aceeasi afirmatie a fost deja testata"],
    low_priority:      ["Prioritate mica", "#8a8a8a", "real, dar nu merita bugetul acum"],
    ignored:           ["Ignorat", "#8a8a8a", ""],
    queued:            ["In asteptare", "#8a8a8a", ""],
    researching:       ["In lucru", "#ae6c00", ""]
  };
  var RCONCL_LABEL = {
    supported:            ["Sustinut", "#00795a", "criteriile fixate INAINTE de test au fost indeplinite"],
    partially_supported:  ["Partial sustinut", "#ae6c00", "directia se potriveste, marimea nu"],
    rejected:             ["Respins", "#ae1800", "efectul merge in directia opusa"],
    inconclusive:         ["Neconcludent", "#8a8a8a", "datele nu deosebesc candidatul de referinta"],
    insufficient_data:    ["Date insuficiente", "#8a8a8a", "esantion sub prag; nu se concluzioneaza nimic"],
    conflicting_evidence: ["Dovezi contradictorii", "#ae6c00", "o concluzie anterioara nu este de acord"]
  };
  var RCONF_LABEL = {
    high: ["Ridicata", "#00795a"], medium: ["Medie", "#ae6c00"],
    low: ["Scazuta", "#8a8a8a"], insufficient: ["Insuficienta", "#8a8a8a"]
  };

  function rPill(map, key) {
    var e = map[String(key || "").toLowerCase()];
    if (!e) return esc(String(key || ""));
    return '<span class="pill" title="' + esc(e[2] || "") + '" style="border:1px solid ' + e[1] + ';color:' + e[1] + ';font-size:9px;">' + e[0] + '</span>';
  }
  function rSgn(v, d) {
    return (v === null || v === undefined) ? "—" : (v >= 0 ? "+" : "") + (100 * v).toFixed(d === undefined ? 2 : d) + "%";
  }
  function rList(raw) { try { var o = JSON.parse(raw); return (o && o.length) ? o : []; } catch (e) { return []; } }

  function viewResearchLab() {
    if (!D.researchlab.available) {
      return pageHead("Cercetare · laborator autonom", "Cercetare autonoma", null) +
        blk("Fara date", null, '<div class="empty">Faza 23 nu a rulat inca pe aceasta baza de date. Ruleaza <span class="mono">scripts/run_research.py --cycle --apply</span>.</div>');
    }
    var R = D.researchlab;

    var html = pageHead("Cercetare · observa, intreaba, testeaza, afla ca s-a inselat", "Cercetare autonoma",
      [["Intrebari", fmtNum(R.questions_total)], ["Concluzii", fmtNum(R.conclusions_total)]]);

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Ce face si ce nu face.</strong> Sistemul observa tiparele si erorile din propriul registru, formuleaza intrebari, le trece printr-un triaj, ' +
      'transforma doar o parte in ipoteze falsificabile si le testeaza cu motorul Fazei 22. <strong>Nu modifica nimic din productie:</strong> ' +
      'niciun model, nicio strategie, niciun prag, nicio limita de risc, niciun capital. Un rezultat promitator devine <em>candidat</em> si atat — ' +
      'promovarea ramane o decizie umana. ' +
      '<strong>O ipoteza respinsa este un rezultat.</strong> Din ' + fmtNum(R.conclusions_total) + ' concluzii, ' + fmtNum(R.not_supported) + ' nu sunt sustinute, si raman toate in registru. ' +
      'Versiune metodologie <span class="mono">' + esc(R.method_version) + '</span>.' +
      '</div></section>';

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(6,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(R.observations) + '</div><div class="l">observatii</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(R.questions_total) + '</div><div class="l">intrebari</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:var(--accent-dark);">' + fmtNum(R.refused_total) + '</div><div class="l">refuzate la triaj</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(R.hypotheses) + '</div><div class="l">ipoteze</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:#00795a;">' + fmtNum(R.supported) + '</div><div class="l">sustinute</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:var(--muted);">' + fmtNum(R.not_supported) + '</div><div class="l">nesustinute</div></div>' +
      '</div></section>';

    // ---- what it refused to test (the honest headline) ----------
    var triageRows = R.by_triage.map(function (r) {
      return '<tr><td>' + rPill(RTRIAGE_LABEL, r[0]) + '</td><td class="r" style="font-weight:700;">' + fmtNum(r[1]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + (100 * r[1] / (R.questions_total || 1)).toFixed(1) + '%</td></tr>';
    }).join("");
    html += blk("Triajul intrebarilor", "sapte din cele opt stari inseamna „nu” — decizia de a nu cerceta ceva este si ea o decizie de cercetare",
      '<table class="data"><thead><tr><th>Stare</th><th class="r">N</th><th class="r">Pondere</th></tr></thead><tbody>' + triageRows + '</tbody></table>');

    if (R.refused.length) {
      var refRows = R.refused.slice(0, 14).map(function (r) {
        return '<tr><td>' + rPill(RTRIAGE_LABEL, r[0]) + '</td>' +
          '<td style="font-size:10px;">' + esc(String(r[1]).slice(0, 92)) + '</td>' +
          '<td style="font-size:10px;color:var(--muted);">' + esc(String(r[2]).slice(0, 150)) + '</td></tr>';
      }).join("");
      html += blk("De ce nu au fost testate", "motivul este pastrat, nu doar decizia",
        '<table class="data"><thead><tr><th>Stare</th><th>Intrebare</th><th>Motiv</th></tr></thead><tbody>' + refRows + '</tbody></table>');
    }

    // ---- conclusions --------------------------------------------
    var conclRows = R.conclusions.map(function (r) {
      var gap = (r[4] !== null && r[5] !== null) ? (r[5] - r[4]) : null;
      return '<tr class="rowlink" onclick="MLGo(\'conclusion\',\'' + esc(r[0]) + '\')">' +
        '<td style="font-size:10px;">' + esc(String(r[1] || "").slice(0, 62)) + '</td>' +
        '<td>' + rPill(RCONCL_LABEL, r[2]) + '</td>' +
        '<td>' + rPill(RCONF_LABEL, r[3]) + '</td>' +
        '<td class="r" style="font-weight:700;">' + rSgn(r[4]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + rSgn(r[5]) + '</td>' +
        '<td class="r" style="color:' + (gap !== null && gap > 0.02 ? "var(--accent-dark)" : "var(--muted)") + ';">' + rSgn(gap) + '</td>' +
        '<td class="r" style="font-size:10px;color:var(--muted);">' + (r[6] === null ? "—" : "[" + rSgn(r[6], 1) + ", " + rSgn(r[7], 1) + "]") + '</td>' +
        '<td class="r">' + fmtNum(r[8]) + '</td>' +
        '<td class="r" style="font-size:10px;">' + (r[9] ? '<span style="color:#00795a;">promitator</span>' : "—") + '</td></tr>';
    }).join("");
    html += blk("Concluzii", "efectul principal este cel din afara esantionului; toate concluziile raman, inclusiv cele negative",
      '<table class="data"><thead><tr><th>Ipoteza</th><th>Concluzie</th><th>Incredere</th><th class="r">Efect (OOS)</th><th class="r">In esantion</th><th class="r">Diferenta</th><th class="r">Interval</th><th class="r">N</th><th class="r">Poarta</th></tr></thead><tbody>' +
      (conclRows || '<tr><td colspan="9" class="empty">Nicio concluzie inca.</td></tr>') + '</tbody></table>');

    // ---- candidates ---------------------------------------------
    if (R.candidates.length) {
      var candRows = R.candidates.map(function (r) {
        return '<tr><td style="font-size:10px;">' + esc(String(r[1]).slice(0, 70)) + '</td>' +
          '<td><span class="pill" style="border:1px solid #ae6c00;color:#ae6c00;font-size:9px;">' + esc(r[2]) + '</span></td>' +
          '<td class="r" style="font-weight:700;">' + rSgn(r[3]) + '</td>' +
          '<td class="mono" style="font-size:10px;color:var(--muted);">' + esc(r[4]) + '</td>' +
          '<td style="font-size:10px;color:var(--muted);">' + esc(String(r[5]).slice(0, 190)) + '</td></tr>';
      }).join("");
      html += blk("Candidati (necesita revizuire umana)", "un candidat este o inregistrare, nu o punere in productie — nimic de aici nu poate promova nimic",
        '<table class="data"><thead><tr><th>Nume</th><th>Stare</th><th class="r">Efect</th><th>Referinta</th><th>De ce ajunge la un om</th></tr></thead><tbody>' + candRows + '</tbody></table>');
    } else {
      html += blk("Candidati", null, '<div class="empty">Nicio concluzie nu a trecut poarta de calitate.</div>');
    }

    // ---- families -----------------------------------------------
    if (R.families.length) {
      var famRows = R.families.map(function (r) {
        return '<tr><td style="font-size:10px;">' + esc(r[9] || r[0]) + '</td>' +
          '<td style="font-size:10px;color:var(--muted);">' + esc(r[1]) + '</td>' +
          '<td class="r">' + fmtNum(r[2]) + '</td><td class="r">' + fmtNum(r[3]) + '</td>' +
          '<td class="r">' + fmtNum(r[4]) + '</td><td class="r">' + fmtNum(r[5]) + '</td>' +
          '<td class="r" style="font-weight:700;">' + rSgn(r[6]) + '</td>' +
          '<td class="r">' + rSgn(r[7]) + '</td></tr>';
      }).join("");
      html += blk("Familii de ipoteze", "cel mai bun SI medianul — o familie al carei cel mai bun rezultat e +0,4% si al carei median e -0,2% este o familie slaba, iar niciun numar singur nu ar spune asta",
        '<table class="data"><thead><tr><th>Familie</th><th>Stare</th><th class="r">Exp.</th><th class="r">Sustinute</th><th class="r">Respinse</th><th class="r">Neconcl.</th><th class="r">Cel mai bun</th><th class="r">Median</th></tr></thead><tbody>' + famRows + '</tbody></table>');
    }

    // ---- governance ---------------------------------------------
    var snoopRows = R.snooping.map(function (r) {
      return '<tr><td class="mono" style="font-size:10px;">' + esc(r[0]) + '</td>' +
        '<td class="r" style="font-weight:700;color:' + (r[1] >= 3 ? "var(--accent-dark)" : "var(--ink)") + ';">' + fmtNum(r[1]) + '</td>' +
        '<td class="r">' + fmtNum(r[2]) + '</td></tr>';
    }).join("");
    html += blk("Registrul de data snooping", "de cate ori a fost testata aceeasi fereastra — un rezultat gasit la a patra trecere peste aceleasi doua saptamani cantareste mai putin decat unul gasit la prima",
      '<table class="data"><thead><tr><th>Fereastra de evaluare</th><th class="r">Utilizari</th><th class="r">Ipoteze distincte</th></tr></thead><tbody>' +
      (snoopRows || '<tr><td colspan="3" class="empty">Nicio fereastra folosita inca.</td></tr>') + '</tbody></table>');

    html += blk("Ferestre protejate", "date pe care cercetatorul autonom nu are voie sa le atinga",
      R.protected.length
        ? '<table class="data"><thead><tr><th>Eticheta</th><th>De la</th><th>Pana la</th><th>Politica</th></tr></thead><tbody>' +
          R.protected.map(function (r) {
            return '<tr><td>' + esc(r[0]) + '</td><td class="mono" style="font-size:10px;">' + esc(r[1]) + '</td>' +
              '<td class="mono" style="font-size:10px;">' + esc(r[2]) + '</td><td>' + esc(r[3]) + '</td></tr>';
          }).join("") + '</tbody></table>'
        : '<div class="empty" style="text-align:left;line-height:1.6;">Nicio fereastra nu este rezervata pe aceasta baza. Declara una cu <span class="mono">scripts/run_research.py --protect &lt;eticheta&gt; &lt;de-la&gt; &lt;pana-la&gt; --apply</span>.</div>');

    // ---- cycles and actors --------------------------------------
    if (R.cycles.length) {
      var cycRows = R.cycles.map(function (r) {
        return '<tr><td class="mono" style="font-size:10px;">' + esc(r[0]) + '</td>' +
          '<td style="font-size:10px;">' + esc(r[1]) + '</td>' +
          '<td class="r">' + fmtNum(r[3]) + '</td><td class="r">' + fmtNum(r[4]) + '</td>' +
          '<td class="r">' + fmtNum(r[5]) + '</td><td class="r">' + fmtNum(r[6]) + '</td>' +
          '<td class="r">' + fmtNum(r[8]) + '</td>' +
          '<td style="font-size:10px;color:var(--muted);">' + esc(String(r[9]).slice(0, 110)) + '</td></tr>';
      }).join("");
      html += blk("Cicluri de cercetare", "fiecare ciclu spune de ce s-a oprit — o bucla care se termina fara sa spuna de ce nu se deosebeste de una care a crapat",
        '<table class="data"><thead><tr><th>Ciclu</th><th>Declansat</th><th class="r">Obs.</th><th class="r">Intrebari</th><th class="r">Ipoteze</th><th class="r">Concluzii</th><th class="r">Dupl.</th><th>Motivul opririi</th></tr></thead><tbody>' + cycRows + '</tbody></table>');
    }

    var actorRows = R.by_actor.map(function (r) {
      return '<tr><td>' + esc(r[0]) + '</td><td class="r">' + fmtNum(r[1]) + '</td></tr>';
    }).join("");
    html += blk("Cine a actionat", "randul „llm” este zero fiindca niciun LLM nu este folosit — absenta este masurata, nu afirmata",
      '<table class="data"><thead><tr><th>Actor</th><th class="r">Actiuni</th></tr></thead><tbody>' +
      (actorRows || '<tr><td colspan="2" class="empty">Nicio actiune inregistrata.</td></tr>') + '</tbody></table>');

    return html;
  }

  function viewConclusion(id) {
    var R = D.researchlab;
    var r = null;
    if (R.available) {
      for (var i = 0; i < R.conclusions.length; i++) { if (R.conclusions[i][0] === id) { r = R.conclusions[i]; break; } }
    }
    if (!r) {
      return pageHead("Cercetare · concluzie", "Concluzie", null) +
        blk("Negasit", null, '<div class="empty">Nu exista nicio concluzie cu identificatorul <span class="mono">' + esc(String(id || "")) + '</span>.</div>');
    }

    var gap = (r[4] !== null && r[5] !== null) ? (r[5] - r[4]) : null;
    var html = '<div class="blk-body" style="border-bottom:1px solid var(--line);padding:14px 24px;">' +
      '<button class="backbtn" onclick="MLGo(\'researchlab\')">← inapoi la Cercetare</button></div>';
    html += pageHead("Cercetare · concluzie", String(r[22] || r[1] || "").slice(0, 90), null);

    html += '<section class="blk"><div class="blk-body" style="font-size:11px;line-height:1.7;">' +
      (r[21] ? '<div style="margin-bottom:8px;"><strong>Intrebarea.</strong> ' + esc(r[21]) + '</div>' : "") +
      '<div style="margin-bottom:8px;"><strong>Ipoteza.</strong> ' + esc(r[1] || "") + '</div>' +
      '<div style="margin-bottom:8px;"><strong>Mecanismul propus.</strong> ' + esc(r[14] || "") + '</div>' +
      '<div style="color:var(--muted);"><strong>Provenienta.</strong> ' + esc(r[19] || "") +
      (r[20] ? ' · <span class="mono">' + esc(r[20]) + '</span>' : "") +
      ' · experiment <span class="mono">' + esc(r[13] || "") + '</span></div>' +
      '</div></section>';

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(4,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + rSgn(r[4]) + '</div><div class="l">efect in afara esantionului</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:var(--muted);">' + rSgn(r[5]) + '</div><div class="l">efect in esantion</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:' + (gap !== null && gap > 0.02 ? "var(--accent-dark)" : "var(--ink)") + ';">' + rSgn(gap) + '</div><div class="l">diferenta</div></div>' +
      '<div class="cell"><div class="n" style="font-size:15px;padding-top:8px;">' + rPill(RCONCL_LABEL, r[2]) + '</div><div class="l">concluzie</div></div>' +
      '</div></section>';

    html += blk("Interval bootstrap", "daca include zero, datele nu deosebesc candidatul de referinta",
      '<div class="blk-body" style="font-size:12px;">' +
      (r[6] === null ? "—" : '[' + rSgn(r[6]) + ", " + rSgn(r[7]) + ']' +
        ((r[6] <= 0 && r[7] >= 0) ? ' <span style="color:var(--accent-dark);">· include zero</span>' : '')) +
      ' · esantion ' + fmtNum(r[8]) + ' · incredere ' + rPill(RCONF_LABEL, r[3]) + '</div>');

    var reasons = rList(r[11]).map(function (x) { return '<li style="margin-bottom:4px;">' + esc(String(x)) + '</li>'; }).join("");
    html += blk("Motivele concluziei", "fiecare criteriu verificat este consemnat, indiferent daca a trecut sau nu",
      '<div class="blk-body"><ul style="font-size:11px;line-height:1.6;margin:0;padding-left:18px;">' + (reasons || '<li>—</li>') + '</ul></div>');

    var warns = rList(r[10]);
    if (warns.length) {
      html += blk("Semne de supra-potrivire", "forme in rezultat, nu judecati despre intentie",
        '<div class="blk-body"><ul style="font-size:11px;line-height:1.6;margin:0;padding-left:18px;color:var(--accent-dark);">' +
        warns.map(function (x) { return '<li>' + esc(String(x)) + '</li>'; }).join("") + '</ul></div>');
    }

    var lims = rList(r[12]).map(function (x) { return '<li style="margin-bottom:4px;">' + esc(String(x)) + '</li>'; }).join("");
    if (lims) {
      html += blk("Limite", "raportate impreuna cu rezultatul, nu separat de el",
        '<div class="blk-body"><ul style="font-size:11px;line-height:1.6;margin:0;padding-left:18px;color:var(--muted);">' + lims + '</ul></div>');
    }

    html += '<section class="blk"><div class="blk-body" style="font-size:10px;color:var(--muted);">' +
      fmtNum(r[16]) + ' ipoteze in aceasta familie · concluzionat ' + esc(String(r[23] || "")) +
      '</div></section>';
    return html;
  }


  // ==================================================================
  // Phase 24 - Challenger Lab (62, 63, 64, 65)
  //
  // Read-only. The page shows every challenger including the rejected
  // ones, and the scorecard is shown as six named dimensions with NO
  // overall column - a sortable score is what turns a comparison into
  // a leaderboard, and the top of a leaderboard is where noise sits.
  // ==================================================================
  var CHDEC_LABEL = {
    superior:          ["Superior", "#00795a", "a batut referinta pe fiecare dimensiune fixata inainte"],
    inferior:          ["Inferior", "#ae1800", "ramane in urma referintei in afara esantionului"],
    inconclusive:      ["Neconcludent", "#8a8a8a", "dovezile nu separa challengerul de referinta"],
    context_dependent: ["Depinde de context", "#ae6c00", "castiga in unele contexte si pierde in altele; nu se face media"],
    requires_review:   ["Necesita revizuire", "#ae6c00", "un compromis pe care il cantareste un om, nu sistemul"]
  };
  var CHST_LABEL = {
    proposed:        ["Propus", "#8a8a8a"],
    validating:      ["In validare", "#ae6c00"],
    testing:         ["In testare", "#ae6c00"],
    promising:       ["Promitator", "#00795a"],
    paper_candidate: ["Candidat paper", "#00795a"],
    requires_review: ["Necesita revizuire", "#ae6c00"],
    rejected:        ["Respins", "#ae1800"],
    retired:         ["Retras", "#8a8a8a"]
  };
  var CHDIM_LABEL = {
    performance: "performanta", risk: "risc", robustness: "robustete",
    stability: "stabilitate", complexity: "complexitate", evidence: "dovezi"
  };
  var CHVERDICT_LABEL = {
    better:  ["mai bun", "#00795a"], similar: ["comparabil", "#8a8a8a"],
    worse:   ["mai slab", "#ae1800"], unknown: ["nemasurat", "#ae6c00"]
  };

  function chPill(map, key) {
    var e = map[String(key || "").toLowerCase()];
    if (!e) return esc(String(key || ""));
    return '<span class="pill" title="' + esc(e[2] || "") + '" style="border:1px solid ' + e[1] + ';color:' + e[1] + ';font-size:9px;">' + e[0] + '</span>';
  }
  function chSgn(v, d) {
    return (v === null || v === undefined) ? "—" : (v >= 0 ? "+" : "") + (100 * v).toFixed(d === undefined ? 2 : d) + "%";
  }
  function chNum(v) {
    if (v === null || v === undefined) return "—";
    if (typeof v !== "number") return esc(String(v));
    return Math.abs(v) >= 1 ? fmtNum(Math.round(v * 100) / 100) : (v >= 0 ? "+" : "") + v.toFixed(4);
  }
  function chList(raw) { try { var o = JSON.parse(raw); return (o && o.length) ? o : []; } catch (e) { return []; } }
  function chObj(raw) { try { return JSON.parse(raw) || {}; } catch (e) { return {}; } }

  function tlPill(text, colour) {
    return '<span class="pill" style="border:1px solid ' + colour + ';color:' + colour + ';font-size:9px;">' + esc(text) + '</span>';
  }

  var TL_HEALTH = { healthy: "#00795a", degraded: "#ae6c00", blocked: "var(--accent-dark)" };
  var TL_STATUS = { completed: "#00795a", blocked: "#ae6c00", failed: "var(--accent-dark)", abandoned: "var(--muted)", claimed: "var(--muted)" };

  function viewTradingLoop() {
    if (!D.tradingloop.available) {
      return pageHead("Portofoliu · bucla de tranzactionare", "Bucla de tranzactionare", null) +
        blk("Fara date", null,
          '<div class="empty">' + esc(D.tradingloop.reason || "Faza 25 nu a rulat inca.") +
          ' Ruleaza <span class="mono">scripts/run_trading_loop.py --mock --cycles 1</span>.</div>');
    }
    var T = D.tradingloop;

    var html = pageHead("Portofoliu · semnal → portofoliu → risc → ordin → IBKR PAPER → pozitie → rezultat",
      "Bucla de tranzactionare",
      [["Cicluri", fmtNum(T.total_cycles)], ["Mod", String(T.mode).toUpperCase()]]);

    // ---- the permanent label -----------------------------------
    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid ' +
      (T.mode === "paper" ? "#00795a" : "var(--accent-dark)") + ';font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Totul de pe aceasta pagina este PAPER.</strong> Tranzactionarea reala este blocata: nu exista niciun mod, ' +
      'nicio configuratie si niciun adaptor care sa o poata activa, iar valoarea <span class="mono">live</span> ' +
      'este refuzata atat la scriere cat si la citire. ' +
      '<strong>Mod curent: ' + esc(String(T.mode).toUpperCase()) + '</strong>' +
      (T.mode_detail && T.mode_detail.reason ? ' — ' + esc(T.mode_detail.reason) : '') + '. ' +
      (T.kill_switch ? '<strong style="color:var(--accent-dark);">Intrerupatorul de urgenta este ACTIV</strong>' +
        (T.mode_detail.kill_reason ? ' — ' + esc(T.mode_detail.kill_reason) : '') + '. ' : '') +
      'Versiune metodologie <span class="mono">' + esc(T.method_version) + '</span>.' +
      '</div></section>';

    // ---- conversion --------------------------------------------
    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(6,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(T.signals_seen) + '</div><div class="l">semnale vazute</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(T.eligible) + '</div><div class="l">eligibile</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(T.orders.length) + '</div><div class="l">ordine</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(T.fills) + '</div><div class="l">executii</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(T.trade_outcomes) + '</div><div class="l">rezultate</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:' + (T.blocked_cycles ? "#ae6c00" : "var(--muted)") + ';">' +
        fmtNum(T.blocked_cycles) + '</div><div class="l">cicluri blocate</div></div>' +
      '</div></section>';

    // ---- account, with its source ------------------------------
    if (T.account) {
      var A = T.account;
      html += blk("Cont la broker", "fiecare cifra poarta sursa care a produs-o — nimic nu este estimat fara eticheta",
        '<table class="data"><tbody>' +
        '<tr><td>Broker / cont</td><td class="mono">' + esc(A.broker_id) + ' / ' + esc(A.account_id) + '</td></tr>' +
        '<tr><td>Sursa</td><td>' + tlPill(A.source, A.source === "broker" ? "#00795a" : "var(--accent-dark)") + '</td></tr>' +
        '<tr><td>Capital (equity)</td><td class="r mono">' + (A.equity === null ? "—" : fmtNum(A.equity)) + ' ' + esc(A.currency) + '</td></tr>' +
        '<tr><td>Numerar</td><td class="r mono">' + (A.cash === null ? "—" : fmtNum(A.cash)) + '</td></tr>' +
        '<tr><td>Putere de cumparare</td><td class="r mono">' + (A.buying_power === null ? "—" : fmtNum(A.buying_power)) + '</td></tr>' +
        '<tr><td>P&amp;L nerealizat (raportat de broker)</td><td class="r mono">' + (A.unrealized_pnl === null ? "—" : fmtNum(A.unrealized_pnl)) + '</td></tr>' +
        '<tr><td>Conexiune</td><td>' + esc(A.connection) + '</td></tr>' +
        '<tr><td>Observat la</td><td class="mono" style="font-size:10px;">' + esc(A.observed_at || "—") + '</td></tr>' +
        '</tbody></table>');
    } else {
      html += blk("Cont la broker", null, '<div class="empty">Nicio stare de cont nu a fost inregistrata.</div>');
    }

    // ---- positions: broker-reconciled only ---------------------
    var posRows = T.positions.map(function (p) {
      return '<tr><td class="mono">' + esc(p.instrument_id) + '</td>' +
        '<td class="r">' + fmtNum(p.quantity) + '</td>' +
        '<td class="r">' + (p.average_price === null ? "—" : fmtNum(p.average_price)) + '</td>' +
        '<td class="r">' + (p.market_price === null ? "—" : fmtNum(p.market_price)) + '</td>' +
        '<td class="r">' + (p.unrealized_pnl === null ? "—" : fmtNum(p.unrealized_pnl)) + '</td></tr>';
    }).join("");
    html += blk("Pozitii detinute", "exclusiv pozitii raportate de broker si confirmate de reconciliere — nu intentii",
      '<table class="data"><thead><tr><th>Instrument</th><th class="r">Cantitate</th><th class="r">Pret mediu</th><th class="r">Pret piata</th><th class="r">P&amp;L nerealizat</th></tr></thead><tbody>' +
      (posRows || '<tr><td colspan="5" class="empty">Nicio pozitie deschisa.</td></tr>') + '</tbody></table>');

    // ---- target vs actual --------------------------------------
    var dRows = T.deltas.map(function (d) {
      return '<tr><td class="mono">' + esc(d.instrument_id) + '</td>' +
        '<td class="r">' + (d.target === null ? "—" : fmtNum(d.target)) + '</td>' +
        '<td class="r">' + fmtNum(d.actual) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + fmtNum(d.pending) + '</td>' +
        '<td class="r" style="font-weight:700;">' + (d.outstanding === null ? "—" : fmtNum(d.outstanding)) + '</td>' +
        '<td>' + esc(d.action) + '</td></tr>';
    }).join("");
    html += blk("Tinta fata de realitate", "cele doua nu se contopesc niciodata: tinta este o intentie, realitatea este ce spune brokerul",
      '<table class="data"><thead><tr><th>Instrument</th><th class="r">Tinta</th><th class="r">Detinut</th><th class="r">In curs</th><th class="r">Ramas de facut</th><th>Actiune</th></tr></thead><tbody>' +
      (dRows || '<tr><td colspan="6" class="empty">Niciun delta in ultimul ciclu.</td></tr>') + '</tbody></table>');

    // ---- why signals did not trade -----------------------------
    var eRows = T.eligibility.map(function (e) {
      var ok = e.code === "eligible";
      return '<tr><td>' + tlPill(e.code, ok ? "#00795a" : "var(--muted)") + '</td>' +
        '<td class="r">' + fmtNum(e.count) + '</td>' +
        '<td style="font-size:10px;color:var(--muted);">' + esc(String(e.example || "").slice(0, 110)) + '</td></tr>';
    }).join("");
    html += blk("De ce semnalele nu au tranzactionat", "fiecare semnal pe care bucla l-a vazut primeste un verdict, inclusiv cele care au trecut",
      '<table class="data"><thead><tr><th>Verdict</th><th class="r">Semnale</th><th>Exemplu</th></tr></thead><tbody>' +
      (eRows || '<tr><td colspan="3" class="empty">Niciun semnal evaluat.</td></tr>') + '</tbody></table>');

    // ---- orders -------------------------------------------------
    var oRows = T.orders.map(function (o) {
      return '<tr><td class="mono" style="font-size:10px;">' + esc(String(o.order_id).slice(0, 18)) + '</td>' +
        '<td class="mono">' + esc(o.instrument_id) + '</td>' +
        '<td>' + esc(o.side) + '</td>' +
        '<td class="r">' + fmtNum(o.quantity) + '</td>' +
        '<td class="r">' + fmtNum(o.filled) + '</td>' +
        '<td>' + esc(o.state) + '</td>' +
        '<td class="r">' + (o.fill_price === null ? "—" : fmtNum(o.fill_price)) + '</td>' +
        '<td>' + tlPill(o.environment, o.environment === "paper" ? "#00795a" : "var(--accent-dark)") + '</td></tr>';
    }).join("");
    html += blk("Ordine", "ciclul de viata complet, asa cum l-a inregistrat Faza 14",
      '<table class="data"><thead><tr><th>Ordin</th><th>Instrument</th><th>Sens</th><th class="r">Cantitate</th><th class="r">Executat</th><th>Stare</th><th class="r">Pret</th><th>Mediu</th></tr></thead><tbody>' +
      (oRows || '<tr><td colspan="8" class="empty">Niciun ordin.</td></tr>') + '</tbody></table>');

    // ---- lineage ------------------------------------------------
    var lRows = T.lineage.map(function (l) {
      return '<tr><td class="mono">' + esc(l.instrument_id) + '</td>' +
        '<td class="mono" style="font-size:10px;">' + esc(l.signal_id || "—") + '</td>' +
        '<td class="mono" style="font-size:10px;">' + esc(l.decision_id || "—") + '</td>' +
        '<td class="mono" style="font-size:10px;">' + esc(String(l.order_id || "—").slice(0, 16)) + '</td>' +
        '<td class="mono" style="font-size:10px;">' + esc(l.fill_id || "—") + '</td>' +
        '<td class="mono" style="font-size:10px;">' + esc(l.outcome_id || "—") + '</td>' +
        '<td>' + (l.broken ? tlPill("rupt", "var(--accent-dark)") : (l.complete ? tlPill("complet", "#00795a") : tlPill("in curs", "var(--muted)"))) + '</td></tr>';
    }).join("");
    html += blk("Lantul de provenienta", "semnal → decizie → ordin → executie → pozitie → rezultat; un lant incomplet nu este acelasi lucru cu unul rupt",
      '<table class="data"><thead><tr><th>Instrument</th><th>Semnal</th><th>Decizie de risc</th><th>Ordin</th><th>Executie</th><th>Rezultat</th><th>Stare</th></tr></thead><tbody>' +
      (lRows || '<tr><td colspan="7" class="empty">Niciun lant inregistrat.</td></tr>') + '</tbody></table>');

    // ---- cycles -------------------------------------------------
    var cRows = T.cycles.map(function (c) {
      var reasons = (c.blocks || []).map(function (b) { return b.reason; }).join(", ");
      return '<tr><td class="mono" style="font-size:10px;">' + esc(String(c.anchor).slice(0, 16)) + '</td>' +
        '<td>' + tlPill(c.status, TL_STATUS[c.status] || "var(--muted)") + '</td>' +
        '<td>' + tlPill(c.health, TL_HEALTH[c.health] || "var(--muted)") + '</td>' +
        '<td class="r">' + fmtNum(c.signals_seen) + " / " + fmtNum(c.signals_eligible) + '</td>' +
        '<td class="r">' + fmtNum(c.orders) + '</td>' +
        '<td class="r">' + fmtNum(c.fills) + '</td>' +
        '<td class="r">' + fmtNum(c.positions) + '</td>' +
        '<td class="r" style="color:' + (c.discrepancies ? "var(--accent-dark)" : "var(--muted)") + ';">' + fmtNum(c.discrepancies) + '</td>' +
        '<td style="font-size:10px;color:var(--muted);">' + esc(reasons) + '</td></tr>';
    }).join("");
    html += blk("Cicluri", "un ciclu blocat este sistemul care functioneaza; unul esuat este sistemul care nu functioneaza",
      '<table class="data"><thead><tr><th>Ancora</th><th>Stare</th><th>Sanatate</th><th class="r">Semnale</th><th class="r">Ordine</th><th class="r">Executii</th><th class="r">Pozitii</th><th class="r">Discrepante</th><th>Blocaje</th></tr></thead><tbody>' +
      (cRows || '<tr><td colspan="9" class="empty">Niciun ciclu.</td></tr>') + '</tbody></table>');

    // ---- validations --------------------------------------------
    if (T.validations.length) {
      var vRows = T.validations.map(function (v) {
        return '<tr><td class="mono" style="font-size:10px;">' + esc(v.strategy_id) + '@' + esc(v.version) + '</td>' +
          '<td>' + esc(v.state) + '</td>' +
          '<td class="r">' + fmtNum(v.orders) + '</td>' +
          '<td class="r">' + fmtNum(v.trades) + '</td>' +
          '<td class="r">' + (v.realized_pnl === null ? "—" : fmtNum(v.realized_pnl)) + '</td>' +
          '<td>' + (v.conclusive ? tlPill("concludent", "#00795a") : tlPill("neconcludent", "var(--muted)")) + '</td>' +
          '<td style="font-size:10px;color:var(--muted);">' + esc((v.unmeasured || []).join(", ")) + '</td></tr>';
      }).join("");
      html += blk("Validari in paper", "performanta in paper este dovada, nu demonstratie — o dimensiune nemasurata nu este o dimensiune trecuta",
        '<table class="data"><thead><tr><th>Strategie</th><th>Stare</th><th class="r">Ordine</th><th class="r">Tranzactii inchise</th><th class="r">P&amp;L realizat</th><th>Concluzie</th><th>Nemasurat</th></tr></thead><tbody>' +
        vRows + '</tbody></table>');
    }

    html += '<section class="blk"><div class="blk-body" style="font-size:11px;color:var(--muted);line-height:1.6;">' +
      'Bucla se avanseaza cu <span class="mono">scripts/run_trading_loop.py --cycles N</span>. ' +
      'Nu exista niciun buton aici care sa plaseze un ordin: pagina este un cititor, iar executia trece prin ' +
      'poarta de risc a Fazei 11, validatorul Fazei 14 si adaptorul IBKR al Fazei 15, in aceasta ordine.' +
      '</div></section>';

    return html;
  }

  function viewChallengers() {
    if (!D.challengers.available) {
      return pageHead("Cercetare · challengeri", "Challengeri", null) +
        blk("Fara date", null, '<div class="empty">Faza 24 nu a rulat inca pe aceasta baza de date. Ruleaza <span class="mono">scripts/run_challenger.py --candidates</span>.</div>');
    }
    var C = D.challengers;

    var html = pageHead("Cercetare · este schimbarea chiar mai buna decat referinta?", "Challengeri",
      [["Definiti", fmtNum(C.total)], ["Evaluati", fmtNum(C.decided)]]);

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--line);font-size:11px;color:var(--muted);line-height:1.6;">' +
      '<strong>Ce este un challenger.</strong> Un <em>candidat</em> din Faza 23 este o idee promitatoare masurata o singura data. Un <em>challenger</em> este aceeasi idee, ' +
      'versionata independent si pusa intr-o comparatie mai dura fata de o referinta <strong>numita si versionata</strong>: walk-forward, felii de timp, de instrument si de orizont, ' +
      'sensibilitate in jurul parametrului, complexitate si semnificatie economica. ' +
      '<strong>Nu exista un scor general.</strong> Fisa are sase dimensiuni separate, fiindca un singur numar ar fi sortat — iar varful unei liste de o suta este exact locul unde se aduna zgomotul. ' +
      '<strong>SUPERIOR nu inseamna aprobare pentru productie.</strong> Cel mai departe ajunge acest sistem este <em>candidat paper</em>, o eticheta pe care o pune un om si care nu executa nimic. ' +
      'Versiune metodologie <span class="mono">' + esc(C.method_version) + '</span>.' +
      '</div></section>';

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(6,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(C.total) + '</div><div class="l">challengeri</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + fmtNum(C.decided) + '</div><div class="l">evaluati</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:#00795a;">' + fmtNum(C.superior) + '</div><div class="l">superiori</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:var(--muted);">' + fmtNum(C.not_superior) + '</div><div class="l">nu superiori</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:var(--accent-dark);">' + fmtNum(C.rejected) + '</div><div class="l">respinsi</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:#00795a;">' + fmtNum(C.paper_candidates) + '</div><div class="l">candidati paper</div></div>' +
      '</div></section>';

    // ---- candidates waiting -------------------------------------
    if (C.candidates.length) {
      var candRows = C.candidates.map(function (r) {
        return '<tr><td class="mono" style="font-size:10px;">' + esc(r[0]) + '</td>' +
          '<td style="font-size:10px;">' + esc(String(r[1]).slice(0, 72)) + '</td>' +
          '<td>' + esc(r[2]) + '</td>' +
          '<td class="r">' + chSgn(r[3]) + '</td>' +
          '<td class="r">' + (r[4] ? fmtNum(r[4]) + ' challenger(i)' : '<span style="color:var(--muted);">niciunul</span>') + '</td></tr>';
      }).join("");
      html += blk("Candidati din cercetare", "nu fiecare candidat devine challenger — construirea unuia costa felii, folduri si un sweep",
        '<table class="data"><thead><tr><th>Candidat</th><th>Nume</th><th>Stare</th><th class="r">Efect</th><th class="r">Challengeri</th></tr></thead><tbody>' + candRows + '</tbody></table>');
    }

    // ---- the challengers ----------------------------------------
    var rows = C.listing.map(function (r) {
      var gap = (r[16] !== null && r[17] !== null) ? (r[17] - r[16]) : null;
      return '<tr class="rowlink" onclick="MLGo(\'challenger\',\'' + esc(r[0]) + '\')">' +
        '<td style="font-size:10px;">' + esc(String(r[2]).slice(0, 54)) + (r[12] ? ' <span class="pill" style="border:1px solid #ae6c00;color:#ae6c00;font-size:8px;">experimental</span>' : '') + '</td>' +
        '<td style="font-size:10px;color:var(--muted);">' + esc(r[4]) + '</td>' +
        '<td>' + chPill(CHST_LABEL, r[3]) + '</td>' +
        '<td>' + (r[15] ? chPill(CHDEC_LABEL, r[15]) : '<span class="pill" style="border:1px solid var(--line);color:var(--muted);font-size:9px;">neevaluat</span>') + '</td>' +
        '<td class="r" style="font-weight:700;">' + chSgn(r[16]) + '</td>' +
        '<td class="r" style="color:var(--muted);">' + chSgn(r[17]) + '</td>' +
        '<td class="r" style="color:' + (gap !== null && gap > 0.02 ? "var(--accent-dark)" : "var(--muted)") + ';">' + chSgn(gap) + '</td>' +
        '<td class="r" style="font-size:10px;color:var(--muted);">' + (r[18] === null ? "—" : "[" + chSgn(r[18], 1) + ", " + chSgn(r[19], 1) + "]") + '</td>' +
        '<td class="r">' + (r[21] ? fmtNum(r[22]) + "/" + fmtNum(r[21]) : "—") + '</td>' +
        '<td class="r">' + (r[23] ? fmtNum(r[24]) + "/" + fmtNum(r[23]) : '<span style="color:var(--accent-dark);">0</span>') + '</td></tr>';
    }).join("");
    html += blk("Challengeri", "efectul principal este cel din afara esantionului; respinsii raman in lista",
      '<table class="data"><thead><tr><th>Challenger</th><th>Referinta</th><th>Stare</th><th>Verdict</th>' +
      '<th class="r">Efect (OOS)</th><th class="r">In esantion</th><th class="r">Diferenta</th><th class="r">Interval</th>' +
      '<th class="r">Felii</th><th class="r">Walk-fwd</th></tr></thead><tbody>' +
      (rows || '<tr><td colspan="10" class="empty">Niciun challenger inca.</td></tr>') + '</tbody></table>');

    // ---- reviews ------------------------------------------------
    if (C.reviews.length) {
      var revRows = C.reviews.map(function (r) {
        return '<tr><td class="mono" style="font-size:10px;">' + esc(String(r[0]).slice(0, 24)) + '</td>' +
          '<td>' + esc(r[2]) + '</td><td>' + esc(r[3]) + '</td>' +
          '<td style="font-size:10px;color:var(--muted);">' + esc(String(r[4]).slice(0, 130)) + '</td>' +
          '<td class="mono" style="font-size:10px;">' + esc(String(r[5]).slice(0, 19)) + '</td></tr>';
      }).join("");
      html += blk("Revizuiri umane", "singura iesire din sistem — o aprobare pe care nu a semnat-o nimeni nu este o aprobare",
        '<table class="data"><thead><tr><th>Challenger</th><th>Rezultat</th><th>Revizor</th><th>Motiv</th><th>Cand</th></tr></thead><tbody>' + revRows + '</tbody></table>');
    } else {
      html += blk("Revizuiri umane", null, '<div class="empty">Niciun challenger nu a fost revizuit de un om.</div>');
    }

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--accent-dark);font-size:11px;line-height:1.6;">' +
      '<strong>Rezultat de cercetare ≠ aprobare pentru productie.</strong> Nimic din aceasta pagina nu poate schimba un model, o strategie, un prag, o limita de risc sau capitalul. ' +
      'Promovarea unui model ramane decizia umana din Faza 18.' +
      '</div></section>';

    return html;
  }

  function viewChallenger(id) {
    var C = D.challengers;
    var r = null;
    if (C.available) {
      for (var i = 0; i < C.listing.length; i++) { if (C.listing[i][0] === id) { r = C.listing[i]; break; } }
    }
    if (!r) {
      return pageHead("Cercetare · challenger", "Challenger", null) +
        blk("Negasit", null, '<div class="empty">Nu exista niciun challenger cu identificatorul <span class="mono">' + esc(String(id || "")) + '</span>.</div>');
    }

    var gap = (r[16] !== null && r[17] !== null) ? (r[17] - r[16]) : null;
    var base = chObj(r[32]), chal = chObj(r[33]);
    var html = '<div class="blk-body" style="border-bottom:1px solid var(--line);padding:14px 24px;">' +
      '<button class="backbtn" onclick="MLGo(\'challengers\')">← inapoi la Challengeri</button></div>';
    html += pageHead("Cercetare · challenger v" + r[1], String(r[2]).slice(0, 90),
      [["Stare", esc((CHST_LABEL[r[3]] || [r[3]])[0])]]);

    // ---- lineage ------------------------------------------------
    html += '<section class="blk"><div class="blk-body" style="font-size:11px;line-height:1.7;">' +
      '<div style="margin-bottom:8px;"><strong>Ce s-a schimbat.</strong> ' + esc(r[6]) + '</div>' +
      '<div style="margin-bottom:8px;"><strong>Referinta.</strong> ' + esc(r[4]) + ' <span class="mono" style="color:var(--muted);">' + esc(r[5]) + '</span> — versionata, ca sa nu se poata muta sub comparatie.</div>' +
      '<div style="color:var(--muted);"><strong>Provenienta.</strong> candidat <span class="mono">' + esc(r[7]) + '</span> · concluzie <span class="mono">' + esc(r[10]) + '</span> · ipoteza <span class="mono">' + esc(r[8]) + '</span> · experiment <span class="mono">' + esc(r[9]) + '</span></div>' +
      (r[12] ? '<div style="margin-top:8px;color:var(--accent-dark);"><strong>Baza experimentala:</strong> niciun model nu a fost promovat, deci referinta este o regula de semnal, nu un model validat de productie.</div>' : '') +
      '</div></section>';

    if (!r[15]) {
      html += blk("Neevaluat", null, '<div class="empty" style="text-align:left;line-height:1.6;">Acest challenger nu a fost inca evaluat.' +
        '<div class="mono" style="font-size:10px;background:var(--paper2);border:1px solid var(--line);padding:6px 8px;margin-top:6px;overflow-x:auto;white-space:nowrap;">PYTHONPATH=src python scripts/run_challenger.py --queue-run ' + esc(id) + ' --apply &amp;&amp; python scripts/run_challenger.py --work --apply</div></div>');
      return html;
    }

    html += '<section class="blk"><div class="statgrid" style="grid-template-columns:repeat(4,1fr);">' +
      '<div class="cell"><div class="n" style="font-size:24px;">' + chSgn(r[16]) + '</div><div class="l">efect in afara esantionului</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:var(--muted);">' + chSgn(r[17]) + '</div><div class="l">efect in esantion</div></div>' +
      '<div class="cell"><div class="n" style="font-size:24px;color:' + (gap !== null && gap > 0.02 ? "var(--accent-dark)" : "var(--ink)") + ';">' + chSgn(gap) + '</div><div class="l">diferenta</div></div>' +
      '<div class="cell"><div class="n" style="font-size:14px;padding-top:9px;">' + chPill(CHDEC_LABEL, r[15]) + '</div><div class="l">verdict</div></div>' +
      '</div></section>';

    // ---- side by side -------------------------------------------
    var metrics = [["acuratete directionala", "directional_accuracy"], ["randament mediu", "mean_return"],
                   ["randament median", "median_return"], ["volatilitate", "stdev_return"],
                   ["MFE mediu", "mean_mfe"], ["MAE mediu", "mean_mae"],
                   ["esantion", "sample_size"], ["instrumente", "instrument_count"]];
    var sbsRows = metrics.map(function (m) {
      var b = base[m[1]], c2 = chal[m[1]];
      if (b === undefined && c2 === undefined) return "";
      var diff = (typeof b === "number" && typeof c2 === "number") ? c2 - b : null;
      return '<tr><td>' + m[0] + '</td><td class="r">' + chNum(b) + '</td><td class="r">' + chNum(c2) + '</td>' +
        '<td class="r" style="font-weight:700;color:' + (diff !== null && diff < 0 ? "var(--accent-dark)" : "var(--ink)") + ';">' + chNum(diff) + '</td></tr>';
    }).join("");
    sbsRows += '<tr><td>complexitate</td><td class="r">' + fmtNum(1) + '</td><td class="r">' + chNum(r[20]) + 'x</td><td class="r"></td></tr>';
    html += blk("Referinta vs challenger", "asezate una langa alta, nu clasate",
      '<table class="data"><thead><tr><th>Metrica</th><th class="r">Referinta</th><th class="r">Challenger</th><th class="r">Diferenta</th></tr></thead><tbody>' + sbsRows + '</tbody></table>');

    // ---- scorecard ----------------------------------------------
    var card = chObj(r[25]);
    var cardRows = Object.keys(card).map(function (k) {
      var d = card[k], vl = CHVERDICT_LABEL[d.verdict] || [d.verdict, "#8a8a8a"];
      return '<tr><td style="font-weight:700;">' + esc(CHDIM_LABEL[k] || k) + '</td>' +
        '<td><span class="pill" style="border:1px solid ' + vl[1] + ';color:' + vl[1] + ';font-size:9px;">' + vl[0] + '</span></td>' +
        '<td style="font-size:10px;color:var(--muted);">' + esc(String(d.detail).slice(0, 150)) + '</td></tr>';
    }).join("");
    html += blk("Fisa de evaluare", "sase dimensiuni, fara total — un scor unic ar fi sortat, iar varful listei este locul unde se aduna zgomotul",
      '<table class="data"><thead><tr><th>Dimensiune</th><th>Verdict</th><th>De ce</th></tr></thead><tbody>' + cardRows + '</tbody></table>');

    // ---- contexts -----------------------------------------------
    var slices = chList(r[26]);
    if (slices.length) {
      var slRows = slices.map(function (s) {
        return '<tr><td style="font-size:10px;color:var(--muted);">' + esc(s.kind) + '</td>' +
          '<td class="mono" style="font-size:10px;">' + esc(String(s.label).slice(0, 30)) + '</td>' +
          '<td class="r">' + chNum(s.baseline_metric) + '</td><td class="r">' + chNum(s.challenger_metric) + '</td>' +
          '<td class="r" style="font-weight:700;color:' + (s.effect !== null && s.effect < 0 ? "var(--accent-dark)" : "#00795a") + ';">' + chSgn(s.effect) + '</td>' +
          '<td class="r">' + fmtNum(s.sample_size) + '</td></tr>';
      }).join("");
      html += blk("Contexte", "pastrate separat, niciodata mediate — un challenger care castiga intr-un context si pierde in altul a spus ceva, iar media ar distruge tocmai asta",
        '<table class="data"><thead><tr><th>Tip</th><th>Context</th><th class="r">Referinta</th><th class="r">Challenger</th><th class="r">Efect</th><th class="r">N</th></tr></thead><tbody>' + slRows + '</tbody></table>');
    }

    var sens = chObj(r[34]);
    if (sens.shape) {
      html += blk("Sensibilitate", "un platou este forma pe care o face un efect real; un varf singular este forma pe care o face supra-potrivirea",
        '<div class="blk-body" style="font-size:11px;line-height:1.6;"><strong>' + esc(sens.shape) + '</strong> — ' + esc(sens.note || "") + '</div>');
    }

    var reasons = chList(r[27]).map(function (x) { return '<li style="margin-bottom:4px;">' + esc(String(x)) + '</li>'; }).join("");
    html += blk("Motivele verdictului", "fiecare verificare este consemnata, inclusiv cele trecute",
      '<div class="blk-body"><ul style="font-size:11px;line-height:1.6;margin:0;padding-left:18px;">' + (reasons || '<li>—</li>') + '</ul></div>');

    var lims = chList(r[28]).map(function (x) { return '<li style="margin-bottom:4px;">' + esc(String(x)) + '</li>'; }).join("");
    if (lims) {
      html += blk("Limite", "raportate impreuna cu rezultatul",
        '<div class="blk-body"><ul style="font-size:11px;line-height:1.6;margin:0;padding-left:18px;color:var(--muted);">' + lims + '</ul></div>');
    }

    html += '<section class="blk"><div class="blk-body" style="border-left:3px solid var(--accent-dark);font-size:11px;line-height:1.6;">' +
      '<strong>Acesta este un rezultat de cercetare, nu o aprobare de productie.</strong> ' + fmtNum(r[30]) + ' challenger(i) in aceasta familie · fereastra a fost folosita de ' + fmtNum(r[31]) + ' ori. ' +
      'Nimic din ce se vede aici nu poate schimba un model, o strategie, un prag, o limita de risc sau capitalul.' +
      '</div></section>';

    html += '<section class="blk"><div class="blk-body" style="font-size:10px;color:var(--muted);">' +
      'taietura date ' + esc(String(r[13])) + ' · creat ' + esc(String(r[14])) + ' · rulare <span class="mono">' + esc(String(r[35] || "")) + '</span></div></section>';
    return html;
  }

  function viewModels() {
    if (!D.models.available) {
      return pageHead("Performanta · modele", "Modele", null) + blk("Fara date", null, '<div class="empty">Faza 9 nu a rulat inca pe aceasta baza de date.</div>');
    }
    var html = pageHead("Performanta · inteligenta modelelor", "Modele", [["Antrenate", String(D.models.models.length)], ["Validate", String(D.models.active || 0)], ["Predictii", fmtNum(D.models.predictions)]]);

    // Phase 18 / NEW-01. Inference used to take the newest model. It
    // now takes only a promoted one, and this states which of the two
    // situations the system is in rather than leaving a reader to
    // infer it from a table of numbers.
    html += (D.models.active
      ? '<section class="blk"><div class="blk-body" style="border-left:3px solid #00795a;font-size:12px;line-height:1.6;">' +
        '<strong>' + D.models.active + ' model validat.</strong> Semnalele de productie provin din modelul promovat. ' +
        'Promovarea este o decizie umana, inregistrata cu autor si motiv.</div></section>'
      : '<section class="blk"><div class="blk-body" style="border-left:3px solid #ae6c00;font-size:12px;line-height:1.6;">' +
        '<strong>Niciun model validat.</strong> Niciun model nu a depasit baseline-ul propriu pe un esantion efectiv suficient, ' +
        'deci niciunul nu a fost promovat. Inferenta refuza implicit sa scoreze in acest caz; etapa 9 a pipeline-ului ' +
        'ruleaza explicit in mod <em>experimental</em>, iar toate semnalele rezultate sunt marcate ca atare. ' +
        'Aceasta este poarta de calitate functionand, nu o eroare de configurare.</div></section>');

    if (D.models.promotions && D.models.promotions.length) {
      var promoRows = D.models.promotions.map(function (r) {
        return '<tr><td class="mono" style="font-size:10px;">' + esc(String(r[6] || "").slice(0, 19)) + '</td>' +
          '<td>' + esc(r[1]) + '</td><td class="mono" style="font-size:10px;">' + esc(r[0]) + '</td>' +
          '<td>' + esc(r[2]) + ' &rarr; ' + esc(r[3]) + '</td><td>' + esc(r[4]) + '</td><td>' + esc(r[5]) + '</td></tr>';
      }).join("");
      html += blk("Istoric promovari", "cine, cand, si de ce", '<table class="data"><thead><tr><th>Cand</th><th>Actiune</th><th>Model</th><th>Stare</th><th>Aprobat de</th><th>Motiv</th></tr></thead><tbody>' + promoRows + '</tbody></table>');
    }

    var cards = D.models.models.map(function (m, idx) {
      var qid = m[0], label = m[1], n = m[2], clusters = m[3], small = m[4], beats = m[5], metricsJson = m[6];
      var status = m[7], trainedAt = m[8], evaluatedAt = m[9], dsv = m[10], fsv = m[11];
      var metrics = {}; try { metrics = metricsJson ? JSON.parse(metricsJson) : {}; } catch (e) {}
      // M08 (A9.4.3): the label derived from the stored evaluation (terminal-data-v2);
      // the pre-M08 pill below stays for the older data format.
      var m08Verdict = (D.models.verdicts && D.models.verdicts[idx]) || null;
      var verdict = m08Verdict ? '<span class="pill" style="border:1px solid ' + (beats ? '#00795a;color:#00795a;' : '#ae1800;color:#ae1800;') + '">' + esc(m08Verdict) + '</span>' : beats ? '<span class="pill" style="border:1px solid #00795a;color:#00795a;">bate baseline</span>' : (beats === 0 ? '<span class="pill" style="border:1px solid #ae1800;color:#ae1800;">nu bate baseline</span>' : '<span class="pill" style="border:1px solid #8a8a8a;color:#8a8a8a;">fara baseline — nejudecabil</span>');
      var num = function (v, d) { return (v === undefined || v === null) ? "—" : Number(v).toFixed(d); };
      return '<div class="regcard" style="margin-bottom:14px;"><div class="rc-top"><span class="rc-key">' + esc(qid) + '</span>' + modelStatusPill(status, 10) + '</div>' +
        '<div style="font-size:11px;color:var(--muted);" class="mono">' + esc(label) + '</div>' +
        '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:12px;padding-top:12px;border-top:1px solid var(--line);">' +
        '<div><div style="font-size:17px;font-weight:800;">' + fmtNum(n) + '</div><div style="font-size:10px;color:var(--muted);">N antrenare</div></div>' +
        '<div><div style="font-size:17px;font-weight:800;' + (small ? 'color:var(--accent-dark);' : '') + '">' + (clusters === null ? "—" : fmtNum(clusters)) + '</div><div style="font-size:10px;color:var(--muted);">esantion efectiv' + (small ? ' (mic)' : '') + '</div></div>' +
        '<div><div style="font-size:17px;font-weight:800;' + (metrics.r_squared < 0 ? 'color:#ae1800;' : '') + '">' + num(metrics.r_squared, 3) + '</div><div style="font-size:10px;color:var(--muted);">r&sup2;</div></div>' +
        '<div><div style="font-size:17px;font-weight:800;' + (metrics.directional_accuracy < 0.5 ? 'color:#ae1800;' : '') + '">' + num(metrics.directional_accuracy, 3) + '</div><div style="font-size:10px;color:var(--muted);">acuratete directionala</div></div></div>' +
        '<div style="margin-top:12px;">' + verdict + '</div>' +
        '<div style="margin-top:10px;padding-top:9px;border-top:1px solid var(--line);font-size:10px;color:var(--muted);line-height:1.6;" class="mono">' +
        'antrenat ' + esc(String(trainedAt || "—").slice(0, 19)) +
        ' · evaluat ' + esc(String(evaluatedAt || "—").slice(0, 19)) +
        '<br>dataset ' + esc(dsv || "—") + ' · caracteristici ' + esc(fsv || "—") + '</div></div>';
    }).join("");

    var featHtml = D.research.available && D.research.feature_coverage.length
      ? D.research.feature_coverage.slice(0, 16).map(function (f) {
          var max = Math.max.apply(null, D.research.feature_coverage.map(function (x) { return x[1]; })) || 1;
          var pct = (100 * f[1] / max).toFixed(0);
          return '<div style="display:grid;grid-template-columns:1fr 80px 48px;align-items:center;gap:10px;border-bottom:1px solid var(--line);padding:5px 0;font-size:11px;">' +
            '<span class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">' + esc(f[0]) + '</span>' +
            '<span style="height:8px;background:var(--line);"><span style="display:block;height:8px;width:' + pct + '%;background:var(--ink);"></span></span>' +
            '<span style="text-align:right;font-weight:700;">' + f[1] + '</span></div>';
        }).join("")
      : '<div class="empty">Faza 8 nu a rulat inca.</div>';

    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Modele antrenate</h2></div><div class="blk-body">' + cards + '</div></div>' +
      '<div><div class="blk-head"><h2>Acoperire caracteristici</h2><span class="blk-note">' + (D.research.available ? D.research.feature_count : 0) + ' in registru</span></div><div class="blk-body">' + featHtml + '</div></div>' +
      '</div></section>';

    return html;
  }

  // -----------------------------------------------------------------
  // Phase 13 - paper trading
  // -----------------------------------------------------------------
  function paperBanner() {
    return '<div class="papermode"><span class="tagname">Paper mode</span>' +
      '<span class="msg"><b>Fiecare cifra de pe aceasta pagina este simulata.</b> ' +
      'Nu exista cont real, broker, credentiale sau ordine trimise undeva. ' +
      'Executia este simulata local cu aceleasi modele de cost si slippage ' +
      'folosite la backtesting.</span></div>';
  }

  function paperSelected() {
    if (!PP.available || !PP_SESSIONS.length) return null;
    var id = state.param;
    var found = null;
    for (var i = 0; i < PP_SESSIONS.length; i++) {
      if (PP_SESSIONS[i].session_id === id) { found = PP_SESSIONS[i]; break; }
    }
    found = found || PP_SESSIONS[0];
    return { s: found, d: (PP.detail || {})[found.session_id] || {} };
  }

  function paperEmptyState() {
    if (!PP.available) {
      return blk("Paper trading", "Faza 13",
        '<div class="callout"><b>Tabelele Fazei 13 nu exista in aceasta baza de date.</b>' +
        '<p>Motorul de paper trading este implementat, dar schema nu a fost creata aici. ' +
        'Ruleaza <span class="mono">python scripts/run_paper_session.py</span> pentru a o ' +
        'crea si a inregistra prima sesiune.</p></div>');
    }
    return blk("Paper trading", "nicio sesiune inregistrata",
      '<div class="callout"><b>Nicio sesiune de paper trading nu a rulat inca.</b>' +
      '<p>Aceasta nu este o eroare. Nu se afiseaza o sesiune inventata in loc.</p>' +
      '<div class="mono" style="margin-top:8px;font-size:11px;background:var(--panel);padding:10px;">' +
      'python scripts/run_paper_session.py --name prima-sesiune</div>' +
      '<p style="margin-top:10px;">Sesiunea foloseste exact acelasi lant ca productia — ' +
      'semnal, motor de risc, alocare, intentie de ordin — si difera intr-un singur punct: ' +
      'executorul, care simuleaza umplerea in loc sa trimita ordinul undeva.</p></div>');
  }

  function paperEquityChart(series) {
    var pts = (series || []).filter(function (r) { return r.e !== null && r.e !== undefined; });
    if (pts.length < 2) {
      return '<div class="empty">Sub doua observatii — nu se deseneaza o curba din care ' +
        'nu se poate citi nimic.</div>';
    }
    var vals = pts.map(function (r) { return r.e; });
    var min = Math.min.apply(null, vals), max = Math.max.apply(null, vals);
    var range = (max - min) || 1;
    var w = 1000, h = 180;
    var line = pts.map(function (r, i) {
      var x = (i / (pts.length - 1)) * w;
      var y = h - ((r.e - min) / range) * h;
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    return '<svg viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h +
      '" preserveAspectRatio="none" style="display:block;border:1px solid var(--line);">' +
      '<polyline points="' + line + '" fill="none" stroke="var(--ink)" stroke-width="2" ' +
      'vector-effect="non-scaling-stroke"></polyline></svg>' +
      '<div style="display:flex;justify-content:space-between;font-size:10px;color:var(--muted);margin-top:4px;">' +
      '<span class="mono">' + esc(fmtDate(pts[0].t)) + '</span>' +
      '<span class="mono">capital simulat ' + fmtNum(min, 0) + ' – ' + fmtNum(max, 0) + '</span>' +
      '<span class="mono">' + esc(fmtDate(pts[pts.length - 1].t)) + '</span></div>';
  }

  function viewPaper() {
    var sel = paperSelected();
    if (!sel) return pageHead("Paper trading", "Paper trading") + paperBanner() + paperEmptyState();

    var s = sel.s, d = sel.d;
    var v = d.versions || {};
    var cfg = d.config || {};

    var html = pageHead("Paper trading - simulare in timp real", s.name || s.session_id, [
      ["Stare", (s.status || "").toUpperCase()],
      ["Ticks", fmtNum(s.ticks)],
      ["Ordine", fmtNum(s.orders)]
    ]);
    html += paperBanner();

    if (PP_SESSIONS.length > 1) {
      html += '<div class="filterbar"><div class="segbtns">' + PP_SESSIONS.slice(0, 8).map(function (r) {
        return '<button class="' + (r.session_id === s.session_id ? "on" : "") +
          '" onclick="MLGo(\'paper\',\'' + esc(r.session_id) + '\')">' +
          esc((r.name || r.session_id).slice(0, 14)) + '</button>';
      }).join("") + '</div></div>';
    }

    // --- state of the session ---
    var hcolor = PP_HEALTH_COLOR[s.health] || "var(--muted)";
    html += '<section class="blk"><div class="blk-body">' +
      '<div style="border:2px solid ' + hcolor + ';padding:14px 16px;">' +
      '<div style="font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:' + hcolor + ';">' +
      esc(s.status || "") + ' &middot; sanatate ' + esc(s.health || "necunoscuta") + '</div>' +
      '<div style="font-size:14px;margin-top:6px;">ultimul tick ' + esc(fmtDate(s.last_tick_at)) +
      ' &middot; ' + fmtNum(s.ticks) + ' ticks &middot; ceas <span class="mono">' +
      esc(s.clock_kind || "system") + '</span></div>' +
      '<div class="mono" style="font-size:11px;color:var(--muted);margin-top:8px;">' +
      esc(s.session_id) + ' &middot; amprenta ' + esc(s.fingerprint || "") + '</div>' +
      '</div></div></section>';

    // --- the book ---
    function cell(label, value, note) {
      return '<div class="cell"><div class="n">' + value + '</div><div class="l">' +
        esc(label) + (note ? '<br><span style="color:var(--faint);">' + esc(note) + '</span>' : "") +
        '</div></div>';
    }
    html += '<section class="blk"><div class="blk-head"><h2>Cont simulat</h2>' +
      '<span class="blk-note">stare la ultimul snapshot, nu un rezultat</span></div>' +
      '<div class="statgrid pp-grid">' +
      cell("capital initial", fmtNum(s.capital, 0)) +
      cell("valoare curenta", fmtNum(s.equity, 0), "simulata") +
      cell("numerar", fmtNum(s.cash, 0)) +
      cell("variatie", fmtSignedPct(s.change, 2), "nu e un rezultat masurabil") +
      cell("drawdown", fmtPct(s.drawdown, 2)) +
      cell("pozitii", fmtNum(s.open_positions) + (s.unpriced ? " (" + s.unpriced + " fara pret)" : "")) +
      '</div></section>';

    html += blk("Evolutia contului simulat",
      "o perioada scurta de paper trading nu stabileste nimic despre o strategie",
      paperEquityChart(d.equity));

    // --- data freshness: the honesty that makes the rest readable ---
    var fresh = s.freshness || "unavailable";
    html += blk("Prospetimea datelor", esc(PP_FRESH_LABEL[fresh] || fresh),
      '<div class="callout"><b>Datele folosite sunt ' +
      esc(PP_FRESH_LABEL[fresh] || fresh) + '.</b>' +
      '<p>Sesiunea masoara la fiecare tick cat de vechi sunt barele pe care decide si ' +
      'raporteaza exact asta. Nu exista flux live in acest proiect: se lucreaza pe bare ' +
      'zilnice cache-uite, iar clasificarea de mai sus este singura care spune cat de ' +
      'aproape de "acum" sunt de fapt.</p>' +
      '<p>Doar datele <i>proaspete</i> sau <i>in imbatranire</i> pot sustine un ordin nou. ' +
      'Restul opresc generarea de ordine in loc sa fie folosite oricum.</p></div>');

    // --- health components ---
    var comps = d.health || [];
    var compHtml = comps.length ? comps.map(function (c) {
      var col = PP_HEALTH_COLOR[c.state] || "var(--muted)";
      return '<div style="display:grid;grid-template-columns:1fr 110px 90px;gap:10px;align-items:center;' +
        'border-bottom:1px solid var(--line);padding:6px 0;font-size:11.5px;">' +
        '<span class="mono"><span class="pp-hstate" style="background:' + col + ';"></span>' +
        esc(c.component) + '</span>' +
        '<span style="color:' + col + ';font-weight:700;">' + esc(c.state) + '</span>' +
        '<span style="text-align:right;" class="mono">' +
        (c.latency_ms === null || c.latency_ms === undefined ? "—" : Number(c.latency_ms).toFixed(1) + " ms") +
        '</span></div>';
    }).join("") : '<div class="empty">Niciun heartbeat inregistrat.</div>';
    html += blk("Sanatatea componentelor",
      "starea generala este cea mai proasta componenta, nu media lor", compHtml);

    // --- orders ---
    var byState = d.orders_by_state || {};
    var stateRows = Object.keys(byState).sort().map(function (k) { return [k, byState[k]]; });
    var rejRows = (d.rejections || []).map(function (r) { return [r.reason, r.count]; });
    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Ordine dupa stare</h2>' +
      '<span class="blk-note">' + fmtNum(s.orders) + ' in total</span></div>' +
      '<div class="blk-body">' + barRows(stateRows) + '</div></div>' +
      '<div><div class="blk-head"><h2>Motive de respingere</h2>' +
      '<span class="blk-note">enumerate, deci numarabile</span></div>' +
      '<div class="blk-body">' + (rejRows.length ? barRows(rejRows) :
        '<div class="empty">Niciun ordin respins.</div>') + '</div></div>' +
      '</section>';

    // --- positions ---
    var pos = d.positions || [];
    var posHtml = pos.length ? '<table class="data"><thead><tr><th>Instrument</th>' +
      '<th class="r">Cantitate</th><th class="r">Cost mediu</th><th>Deschisa</th>' +
      '<th>Semnal de intrare</th></tr></thead><tbody>' + pos.map(function (r) {
        return '<tr><td class="mono">' + esc(r.instrument_id) + '</td>' +
          '<td class="r">' + fmtNum(r.quantity, 4) + '</td>' +
          '<td class="r">' + fmtNum(r.average_cost, 2) + '</td>' +
          '<td>' + esc(fmtDate(r.opened_at)) + '</td>' +
          '<td class="mono" style="font-size:10px;">' + esc(r.signal_id || "—") + '</td></tr>';
      }).join("") + '</tbody></table>'
      : '<div class="empty">Nicio pozitie deschisa.</div>';
    html += blk("Pozitii simulate", "niciuna nu exista la vreun broker", posHtml);

    // --- fills ---
    var fills = d.fills || [];
    var fillHtml = fills.length ? '<table class="data"><thead><tr><th>Instrument</th><th>Sens</th>' +
      '<th class="r">Cantitate</th><th class="r">Pret referinta</th><th class="r">Pret executat</th>' +
      '<th class="r">Comision</th><th class="r">Slippage</th><th>Moment</th><th>Loc</th></tr></thead><tbody>' +
      fills.map(function (r) {
        return '<tr><td class="mono">' + esc(r.instrument_id) + '</td>' +
          '<td>' + esc(r.side) + (r.partial ? ' <span class="pill">partial</span>' : "") +
          (r.ambiguous ? ' <span class="pill" style="background:var(--accent-bg);color:var(--accent-dark);">ambiguu</span>' : "") + '</td>' +
          '<td class="r">' + fmtNum(r.quantity, 4) + '</td>' +
          '<td class="r">' + fmtNum(r.reference_price, 2) + '</td>' +
          '<td class="r">' + fmtNum(r.price, 2) + '</td>' +
          '<td class="r">' + fmtNum(r.commission, 2) + '</td>' +
          '<td class="r">' + fmtNum(r.slippage_cost, 2) + '</td>' +
          '<td>' + esc(fmtDate(r.at)) + '</td>' +
          '<td class="mono">' + esc(r.venue) + '</td></tr>';
      }).join("") + '</tbody></table>'
      : '<div class="empty">Nicio executie simulata.</div>';
    html += blk("Executii simulate",
      "pretul de referinta e pastrat langa cel executat, deci slippage-ul aplicat e verificabil",
      fillHtml);

    // --- reconciliation ---
    var rec = d.reconciliation;
    var recHtml;
    if (!rec) {
      recHtml = '<div class="empty">Nicio reconciliere inregistrata.</div>';
    } else if (rec.clean) {
      recHtml = '<div class="callout" style="border-color:var(--up);"><b>Reconciliere curata la ' +
        esc(fmtDate(rec.at)) + '.</b><p>' + fmtNum(rec.checks) + ' verificari: pozitiile, ' +
        'numerarul si cantitatile umplute derivate din executii corespund starii pastrate.</p></div>';
    } else {
      recHtml = '<div class="callout"><b>' + fmtNum((rec.discrepancies || []).length) +
        ' neconcordante la ' + esc(fmtDate(rec.at)) + '.</b><ul style="margin:8px 0 0 16px;font-size:12px;">' +
        (rec.discrepancies || []).map(function (x) {
          return '<li>' + esc(x.detail || x.kind || "") + '</li>';
        }).join("") + '</ul></div>';
    }
    html += blk("Reconciliere", "starea pastrata comparata cu ce spun executiile", recHtml);

    // --- controls and alerts ---
    var ctrl = d.controls || [];
    var ctrlHtml = ctrl.length ? ctrl.map(function (c) {
      return '<div style="border-bottom:1px solid var(--line);padding:6px 0;font-size:11.5px;">' +
        '<span class="mono" style="font-weight:700;">' + esc(c.action) + '</span> &middot; ' +
        esc(fmtDate(c.at)) + ' &middot; ' + esc(c.actor) +
        (c.reason ? '<div style="color:var(--muted);">' + esc(c.reason) + '</div>' : "") + '</div>';
    }).join("") : '<div class="empty">Niciun control operational aplicat.</div>';

    var alerts = d.alerts || [];
    var alertHtml = alerts.length ? alerts.map(function (a) {
      return '<div style="border-bottom:1px solid var(--line);padding:6px 0;font-size:11.5px;">' +
        '<span class="pill" style="background:var(--panel);">' + esc(a.severity) + '</span> ' +
        '<span class="mono">' + esc(a.code) + '</span>' +
        '<div style="color:var(--muted);">' + esc(a.message || a.detail || "") + '</div></div>';
    }).join("") : '<div class="empty">Nicio alerta.</div>';

    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Controale operationale</h2>' +
      '<span class="blk-note">jurnal append-only</span></div>' +
      '<div class="blk-body">' + ctrlHtml + '</div></div>' +
      '<div><div class="blk-head"><h2>Alerte</h2></div>' +
      '<div class="blk-body">' + alertHtml + '</div></div></section>';

    // --- durability ---
    var lat = d.latency || [];
    var latHtml = lat.length ? lat.map(function (r) {
      return '<div style="display:grid;grid-template-columns:1fr 90px 90px;gap:10px;' +
        'border-bottom:1px solid var(--line);padding:5px 0;font-size:11.5px;">' +
        '<span class="mono">' + esc(r.stage) + '</span>' +
        '<span class="mono" style="text-align:right;">' + fmtNum(r.mean, 1) + ' ms</span>' +
        '<span class="mono" style="text-align:right;">' + fmtNum(r.worst, 1) + ' ms</span></div>';
    }).join("") : '<div class="empty">Nicio masuratoare de latenta.</div>';

    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Durabilitate</h2>' +
      '<span class="blk-note">o sesiune de paper nu poate fi re-rulata</span></div>' +
      '<div class="blk-body"><div style="font-size:12px;line-height:1.6;">' +
      '<b>' + fmtNum(d.checkpoints) + '</b> checkpoint-uri, ultimul la <span class="mono">' +
      esc(fmtDate(d.last_checkpoint)) + '</span>.' +
      '<p style="color:var(--muted);margin-top:8px;">Timpul a trecut deja peste ticks-urile ' +
      'procesate, deci recuperarea reia de la ultimul checkpoint in loc sa porneasca ' +
      'de la zero.</p></div></div></div>' +
      '<div><div class="blk-head"><h2>Latenta pe etape</h2>' +
      '<span class="blk-note">medie / cea mai proasta</span></div>' +
      '<div class="blk-body">' + latHtml + '</div></div></section>';

    // --- event log ---
    var evs = d.events || [];
    var evHtml = evs.length ? '<table class="data"><thead><tr><th class="r">#</th><th>Moment</th>' +
      '<th>Tip</th><th>Instrument</th><th>Mesaj</th></tr></thead><tbody>' + evs.map(function (e) {
        return '<tr><td class="num mono">' + e.seq + '</td><td>' + esc(fmtDate(e.at)) + '</td>' +
          '<td class="mono">' + esc(e.kind) + '</td>' +
          '<td class="mono">' + esc(e.instrument_id || "—") + '</td>' +
          '<td>' + esc(e.message || "") + '</td></tr>';
      }).join("") + '</tbody></table>' : '<div class="empty">Niciun eveniment.</div>';
    html += blk("Jurnalul sesiunii", "append-only: nicio inregistrare nu e rescrisa", evHtml);

    // --- provenance and the boundary ---
    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Versiuni</h2>' +
      '<span class="blk-note">aceleasi modele ca la backtesting</span></div>' +
      '<div class="blk-body"><div class="mono" style="font-size:11.5px;line-height:1.9;">' +
      'cod: ' + esc(v.code || "—") + '<br>' +
      'constrangeri: ' + esc(v.constraints || "—") + '<br>' +
      'cost: ' + esc(v.cost || "—") + '<br>' +
      'slippage: ' + esc(v.slippage || "—") + '<br>' +
      'executie: ' + esc(v.execution || "—") + '<br>' +
      'univers: ' + esc((cfg.universe || []).length) + ' instrumente' +
      '</div></div></div>' +
      '<div><div class="blk-head"><h2>Limita fazei</h2></div><div class="blk-body">' +
      '<div class="callout"><b>Aceasta faza nu are executie reala de niciun fel.</b>' +
      '<p>Interactive Brokers e conectat doar in mediul PAPER. Nu exista ' +
      'credentiale de broker, nu exista API de ordine si niciun cont real nu e citit ' +
      'sau modificat. Codul nu contine o cale catre asa ceva — nu e dezactivata, ' +
      'ci absenta.</p>' +
      '<p>Ce difera fata de productie este un singur obiect: executorul. Semnalele, ' +
      'motorul de risc, alocarea si contabilitatea sunt exact aceleasi.</p></div>' +
      '</div></div></section>';

    return html;
  }

  // -----------------------------------------------------------------
  // Phase 14 - broker abstraction and execution
  // -----------------------------------------------------------------
  function xBanner() {
    return '<div class="xbanner"><span class="tagname">Live execution disabled</span>' +
      '<span class="msg"><b>Nu exista executie cu bani reali.</b> ' +
      'Interactive Brokers e conectat doar in mediul PAPER; nu exista adaptor ' +
      'care sa accepte un mediu cu bani reali, nu exista credentiale in aplicatie ' +
      'si niciun cont real nu e citit sau modificat.</span></div>';
  }

  function xEnvironments() {
    var envs = [
      ["Backtest", true, "Faza 12 — bare istorice"],
      ["Paper", true, "Faza 13 — umpleri simulate"],
      ["Demo", false, "niciun adaptor implementat"],
      ["Live", false, "bani reali — refuzat structural"]
    ];
    return '<div class="envrow">' + envs.map(function (e) {
      var danger = e[0] === "Live";
      return '<span class="envchip ' + (e[1] ? "on" : "off") + (danger ? " danger" : "") +
        '" title="' + esc(e[2]) + '">' + esc(e[0]) +
        (e[1] ? "" : " · indisponibil") + '</span>';
    }).join("") + '</div>';
  }

  function xEmptyState() {
    if (!XE.available) {
      return blk("Executie", "Faza 14",
        '<div class="callout"><b>Tabelele Fazei 14 nu exista in aceasta baza de date.</b>' +
        '<p>Abstractia de broker este implementata, dar schema nu a fost creata aici. ' +
        'Ruleaza <span class="mono">python scripts/run_execution.py</span> pentru a o ' +
        'crea si a inregistra brokerii.</p></div>');
    }
    return blk("Executie", "niciun ordin inregistrat",
      '<div class="callout"><b>Niciun ordin nu a trecut inca prin orchestrator.</b>' +
      '<p>Aceasta nu este o eroare si nu se afiseaza ordine inventate in loc.</p>' +
      '<div class="mono" style="margin-top:8px;font-size:11px;background:var(--panel);padding:10px;">' +
      'python scripts/run_execution.py --dry-run-order</div></div>');
  }

  function viewExecution() {
    var html = pageHead("Executie - abstractie de broker", "Brokeri si executie", [
      ["Brokeri", String((XE.totals || {}).brokers || 0)],
      ["Implementati", String((XE.totals || {}).implemented_brokers || 0)],
      ["Ordine", String((XE.totals || {}).orders || 0)]
    ]);
    html += xBanner();
    html += xEnvironments();

    if (!XE.available || !XE_BROKERS.length) return html + xEmptyState();

    // --- brokers ---
    var caps = XE.capabilities || {};
    var brokerHtml = XE_BROKERS.map(function (b) {
      var c = caps[b.broker_id] || {};
      var types = (c.order_types || []);
      var border = b.implemented ? "var(--line-strong)" : "var(--border-mid)";
      return '<div style="border:2px solid ' + border + ';padding:12px 14px;margin-bottom:10px;' +
        (b.implemented ? "" : "opacity:0.75;") + '">' +
        '<div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:baseline;">' +
        '<span style="font-weight:800;font-size:14px;">' + esc(b.name) + '</span>' +
        '<span class="xstate" style="color:' + (b.implemented ? "var(--up)" : "var(--muted)") + ';">' +
        (b.implemented ? "adaptor implementat" : "fara adaptor") + '</span></div>' +
        '<div class="mono" style="font-size:11px;color:var(--muted);margin-top:5px;">' +
        esc(b.broker_id) + ' · mediu ' + esc(b.environment) + ' · adaptor ' + esc(b.adapter || "—") +
        '</div>' +
        '<div style="font-size:11.5px;margin-top:8px;">tipuri de ordine: ' +
        (types.length ? '<span class="mono">' + esc(types.join(", ")) + '</span>'
                      : '<i>niciunul declarat</i>') + '</div>' +
        (c.notes ? '<div style="font-size:11.5px;color:var(--muted);margin-top:4px;">' +
                   esc(c.notes) + '</div>' : "") + '</div>';
    }).join("");
    html += blk("Brokeri inregistrati",
      "cei fara adaptor sunt listati, nu ascunsi", brokerHtml);

    // --- accounts ---
    var accounts = XE.accounts || [];
    var accHtml = accounts.length ? '<table class="data"><thead><tr><th>Cont</th>' +
      '<th>Broker</th><th>Mediu</th><th>Moneda</th><th>Contabilitate</th>' +
      '<th>Stare</th></tr></thead><tbody>' + accounts.map(function (a) {
        return '<tr><td class="mono">' + esc(a.account_id) + '</td>' +
          '<td class="mono">' + esc(a.broker_id) + '</td>' +
          '<td>' + esc(a.environment) + '</td>' +
          '<td>' + esc(a.base_currency) + '</td>' +
          '<td>' + esc(a.position_accounting) + '</td>' +
          '<td>' + (a.enabled ? "activ" : "dezactivat") + '</td></tr>';
      }).join("") + '</tbody></table>'
      : '<div class="empty">Niciun cont inregistrat.</div>';
    html += blk("Conturi", "niciunul nu e real", accHtml);

    // --- orders by state and rejections ---
    var byState = XE.orders_by_state || {};
    var stateRows = Object.keys(byState).sort().map(function (k) { return [k, byState[k]]; });
    var rejRows = (XE.rejections || []).map(function (r) { return [r.code, r.count]; });
    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Ordine dupa stare</h2>' +
      '<span class="blk-note">' + fmtNum((XE.totals || {}).orders) + ' in total</span></div>' +
      '<div class="blk-body">' + (stateRows.length ? barRows(stateRows) :
        '<div class="empty">Niciun ordin.</div>') + '</div></div>' +
      '<div><div class="blk-head"><h2>Motive de respingere</h2>' +
      '<span class="blk-note">coduri enumerate</span></div>' +
      '<div class="blk-body">' + (rejRows.length ? barRows(rejRows) :
        '<div class="empty">Niciun ordin respins.</div>') + '</div></div></section>';

    // --- orders ---
    var orderHtml = XE_ORDERS.length ? '<table class="data"><thead><tr><th>Ordin</th>' +
      '<th>Instrument</th><th>Sens</th><th class="r">Cantitate</th><th class="r">Umplut</th>' +
      '<th>Tip</th><th>Stare</th><th>Broker</th></tr></thead><tbody>' +
      XE_ORDERS.map(function (o) {
        var col = XSTATE_COLOR[o.state] || "var(--muted)";
        return '<tr class="rowlink" onclick="MLGo(\'execution\',\'' + esc(o.order_id) + '\')">' +
          '<td class="mono" style="font-size:10px;">' + esc(o.order_id) + '</td>' +
          '<td class="mono">' + esc(o.instrument_id) + '</td>' +
          '<td>' + esc(o.side) + '</td>' +
          '<td class="r">' + fmtNum(o.quantity, 4) + '</td>' +
          '<td class="r">' + fmtNum(o.filled, 4) + '</td>' +
          '<td>' + esc(o.order_type) + '</td>' +
          '<td><span class="xstate" style="color:' + col + ';">' + esc(o.state) + '</span></td>' +
          '<td class="mono">' + esc(o.broker_id) + '</td></tr>';
      }).join("") + '</tbody></table>'
      : '<div class="empty">Niciun ordin inregistrat.</div>';
    html += blk("Ordine", "apasa un rand pentru lantul complet", orderHtml);

    // --- one order in full, when selected ---
    if (state.param && (XE.detail || {})[state.param]) {
      html += xOrderDetail(state.param);
    }

    // --- per-broker detail, including IBKR ---
    html += xBrokerDetail();

    // --- the operations centre (Phase 16) ---
    html += xOperations();

    // --- instrument mappings ---
    var maps = XE.mappings || [];
    var mapHtml = maps.length ? '<table class="data"><thead><tr><th>Instrument canonic</th>' +
      '<th>Broker</th><th>Simbol la broker</th><th>Clasa</th><th class="r">Increment</th>' +
      '<th class="r">Minim</th></tr></thead><tbody>' + maps.map(function (m) {
        return '<tr><td class="mono">' + esc(m.instrument_id) + '</td>' +
          '<td class="mono">' + esc(m.broker_id) + '</td>' +
          '<td class="mono"><b>' + esc(m.symbol) + '</b></td>' +
          '<td>' + esc(m.asset_class) + '</td>' +
          '<td class="r">' + fmtNum(m.increment, 4) + '</td>' +
          '<td class="r">' + fmtNum(m.minimum, 4) + '</td></tr>';
      }).join("") + '</tbody></table>'
      : '<div class="empty">Nicio corespondenta inregistrata.</div>';
    html += blk("Corespondenta instrumentelor",
      "nucleul nu invata niciodata simbolul unui broker", mapHtml);

    // --- reconciliation ---
    var recs = XE.reconciliations || [];
    var recHtml = recs.length ? recs.map(function (r) {
      var col = r.clean ? "var(--up)" : "var(--accent-dark)";
      return '<div style="border-bottom:1px solid var(--line);padding:8px 0;font-size:11.5px;">' +
        '<span class="xstate" style="color:' + col + ';">' +
        (r.clean ? "curata" : (r.mismatches || []).length + " neconcordante") + '</span> ' +
        esc(fmtDate(r.at)) + ' · <span class="mono">' + esc(r.broker_id) + '</span> · ' +
        r.checks + ' verificari' +
        ((r.mismatches || []).length ? '<ul style="margin:6px 0 0 16px;color:var(--muted);">' +
          r.mismatches.slice(0, 6).map(function (m) {
            return '<li>[' + esc(m.kind) + '] ' + esc(m.detail) + '</li>';
          }).join("") + '</ul>' : "") + '</div>';
    }).join("") : '<div class="empty">Nicio reconciliere inregistrata.</div>';
    html += blk("Reconciliere",
      "starea noastra comparata cu a brokerului; nimic nu se rescrie in tacere", recHtml);

    // --- errors and audit ---
    var errs = XE.errors || [];
    var errHtml = errs.length ? errs.map(function (e) {
      return '<div style="border-bottom:1px solid var(--line);padding:6px 0;font-size:11.5px;">' +
        '<span class="mono" style="font-weight:700;">' + esc(e.code) + '</span> · ' +
        esc(fmtDate(e.at)) + '<div style="color:var(--muted);">' + esc(e.message) + '</div></div>';
    }).join("") : '<div class="empty">Nicio eroare de executie.</div>';

    var audit = XE.audit || [];
    var auditHtml = audit.length ? audit.map(function (a) {
      return '<div style="border-bottom:1px solid var(--line);padding:6px 0;font-size:11.5px;">' +
        '<span class="mono" style="font-weight:700;">' + esc(a.action) + '</span> · ' +
        esc(a.actor) + ' · ' + esc(fmtDate(a.at)) +
        (a.detail ? '<div style="color:var(--muted);">' + esc(a.detail) + '</div>' : "") +
        '</div>';
    }).join("") : '<div class="empty">Niciun eveniment de audit.</div>';

    html += '<section class="blk"><div class="grid2">' +
      '<div><div class="blk-head"><h2>Erori de executie</h2>' +
      '<span class="blk-note">structurate, nu text liber</span></div>' +
      '<div class="blk-body">' + errHtml + '</div></div>' +
      '<div><div class="blk-head"><h2>Jurnal de audit</h2>' +
      '<span class="blk-note">append-only</span></div>' +
      '<div class="blk-body">' + auditHtml + '</div></div></section>';

    // --- the boundary, restated ---
    html += blk("Limita fazei", "",
      '<div class="callout"><b>Faza 14 construieste granita, nu un broker.</b>' +
      '<p>Nucleul se opreste la <span class="mono">OrderIntent</span>. Sub el, un ' +
      'singur adaptor per loc de executie traduce catre si dinspre tipurile canonice. ' +
      'Nimic din strategie, semnale, portofoliu sau risc nu stie cu ce broker vorbeste.</p>' +
      '<p>Interactive Brokers este implementat pe aceasta interfata (Faza 15). ' +
      'Proiectul e IBKR-only: nu exista alt broker planificat. ' +
      '<span class="mono">ExecutionEnvironment.LIVE</span> ramane refuzat ' +
      'structural — nu se poate construi un cont, un broker sau un gateway pe el.' +
      '</p></div>');

    return html;
  }

  // ============================================================
  // Operations centre (Faza 16, spec 88-93)
  // ============================================================
  //
  // Regula acestui panou: nimic nu se afiseaza verde pe date
  // absente. O masuratoare care lipseste se scrie "nemasurat" si
  // blocheaza, pentru ca un ecran de operatiuni care arata increzator
  // cand instrumentatia a cazut e mai rau decat niciun ecran.

  function opsStateColor(state) {
    if (state === "healthy" || state === "active") return "var(--up)";
    if (state === "degraded" || state === "paused") return "var(--accent-dark)";
    if (state === "unknown") return "var(--muted)";
    return "var(--down)";
  }

  function xOperations() {
    var OP = D.operations || {};
    if (!OP.available) {
      return blk("Centru de operatiuni", "faza 16",
        '<div class="empty">Nicio sesiune de tranzactionare inregistrata. ' +
        'Tabelele de guvernanta se creeaza la prima rulare a ' +
        '<span class="mono">scripts/run_operations.py</span>.</div>');
    }

    var html = "";

    // --- sesiunea activa -------------------------------------
    var a = OP.active;
    if (a) {
      var pf = (a.preflight || []);
      var pfHtml = pf.length
        ? '<table class="data"><thead><tr><th>Verificare</th><th>Rezultat</th>' +
          '<th>Detaliu</th></tr></thead><tbody>' + pf.map(function (c) {
            var measured = c.measured !== false;
            var label = !measured ? "NEMASURAT" : (c.passed ? "OK" : "BLOCAT");
            var color = !measured ? "var(--muted)"
                      : (c.passed ? "var(--up)" : "var(--down)");
            return '<tr><td class="mono">' + esc(c.name || "—") + '</td>' +
              '<td style="color:' + color + ';font-weight:700;">' + label + '</td>' +
              '<td style="font-size:11.5px;">' + esc(c.detail || "—") + '</td></tr>';
          }).join("") + '</tbody></table>'
        : '<div class="empty">Niciun preflight inregistrat.</div>';

      var evHtml = (OP.events || []).length
        ? (OP.events || []).map(function (e) {
            return '<div style="font-size:11.5px;padding:3px 0;">' +
              '<span style="color:var(--muted);">' + esc(fmtDate(e.at)) + '</span> · ' +
              '<b>' + esc(e.action) + '</b> · ' + esc(e.actor) +
              (e.from_state ? ' · <span class="mono">' + esc(e.from_state) +
                ' → ' + esc(e.to_state) + '</span>' : '') +
              (e.reason ? ' · ' + esc(e.reason) : '') + '</div>';
          }).join("")
        : '<div class="empty">Niciun eveniment.</div>';

      html += blk("Sesiune activa",
        "configuratia e inghetata cat timp sesiunea ruleaza",
        '<div style="border:2px solid var(--line-strong);padding:14px 16px;">' +
        '<div style="display:flex;justify-content:space-between;gap:10px;' +
        'flex-wrap:wrap;align-items:baseline;">' +
        '<span class="mono" style="font-weight:800;font-size:14px;">' +
        esc(a.session_id) + '</span>' +
        '<span class="xstate" style="color:' + opsStateColor(a.state) + ';">' +
        esc((a.state || "").toUpperCase()) + '</span></div>' +
        '<div class="mono" style="font-size:11px;color:var(--muted);margin-top:5px;">' +
        esc(a.operator) + ' · ' + esc(a.broker_id) + ' · ' + esc(a.account_id) +
        ' · ' + esc((a.environment || "").toUpperCase()) +
        ' · nivel ' + fmtNum(a.level) + '</div>' +
        '<div class="mono" style="font-size:10.5px;color:var(--muted);margin-top:3px;">' +
        'amprenta configuratie: ' + esc(a.fingerprint || "—") + '</div>' +
        '<div style="margin-top:12px;font-size:11px;font-weight:700;' +
        'letter-spacing:0.06em;text-transform:uppercase;color:var(--muted);">Preflight</div>' +
        pfHtml +
        '<div style="margin-top:12px;font-size:11px;font-weight:700;' +
        'letter-spacing:0.06em;text-transform:uppercase;color:var(--muted);">Istoric</div>' +
        evHtml + '</div>');
    } else {
      html += blk("Sesiune activa", "",
        '<div class="empty">Nicio sesiune activa. Ordinele nu pot fi ' +
        'trimise in afara unei sesiuni deschise explicit.</div>');
    }

    // --- sanatatea sistemului --------------------------------
    var hh = OP.health || [];
    html += blk("Sanatatea sistemului",
      "agregatul e cea mai proasta citire, niciodata o medie",
      hh.length
        ? '<table class="data"><thead><tr><th>Capabilitate</th><th>Stare</th>' +
          '<th class="r">Latenta</th><th class="r">Vechime</th><th>Detaliu</th>' +
          '</tr></thead><tbody>' + hh.map(function (h) {
            return '<tr><td class="mono">' + esc(h.capability) + '</td>' +
              '<td style="color:' + opsStateColor(h.state) +
              ';font-weight:700;">' + esc((h.state || "").toUpperCase()) + '</td>' +
              '<td class="r">' + (h.latency_ms == null ? '—' : fmtNum(h.latency_ms, 0) + ' ms') + '</td>' +
              '<td class="r">' + (h.age_seconds == null ? '—' : fmtNum(h.age_seconds, 0) + ' s') + '</td>' +
              '<td style="font-size:11.5px;">' + esc(h.detail || "—") + '</td></tr>';
          }).join("") + '</tbody></table>'
        : '<div class="empty">Nicio citire de sanatate inregistrata. ' +
          'Absenta unei masuratori nu e o stare buna — blocheaza.</div>');

    // --- limite si alerte ------------------------------------
    var br = OP.breaches || [];
    html += blk("Limite depasite",
      "cele cu zavor nu se sterg singure; cer o reactivare umana",
      br.length
        ? '<table class="data"><thead><tr><th>Limita</th><th>Zavor</th>' +
          '<th>Cand</th><th>Detaliu</th></tr></thead><tbody>' +
          br.map(function (b) {
            return '<tr><td class="mono">' + esc(b.limit_name) + '</td>' +
              '<td style="color:' + (b.latched ? 'var(--down)' : 'var(--muted)') +
              ';font-weight:700;">' + (b.latched ? 'ZAVORAT' : 'nu') + '</td>' +
              '<td class="mono" style="font-size:11px;">' + esc(fmtDate(b.at)) + '</td>' +
              '<td style="font-size:11.5px;">' + esc(b.detail || "—") + '</td></tr>';
          }).join("") + '</tbody></table>'
        : '<div class="empty">Nicio limita depasita neridicata.</div>');

    var al = OP.alerts || [];
    if (al.length) {
      html += blk("Alerte deschise", "necontirmate",
        '<table class="data"><thead><tr><th>Severitate</th><th>Cod</th>' +
        '<th>Mesaj</th><th>Cand</th></tr></thead><tbody>' +
        al.map(function (x) {
          var crit = x.severity === "critical" || x.severity === "error";
          return '<tr><td style="color:' + (crit ? 'var(--down)' : 'var(--accent-dark)') +
            ';font-weight:700;">' + esc((x.severity || "").toUpperCase()) + '</td>' +
            '<td class="mono">' + esc(x.code) + '</td>' +
            '<td style="font-size:11.5px;">' + esc(x.message || "—") + '</td>' +
            '<td class="mono" style="font-size:11px;">' + esc(fmtDate(x.at)) + '</td></tr>';
        }).join("") + '</tbody></table>');
    }

    // --- guvernanta: nivel, aprobari, pregatire --------------
    var pr = OP.promotions || [];
    var rd = OP.readiness;
    var govHtml = '<div class="callout"><b>Executia cu bani reali nu are cale in cod.</b>' +
      '<p>Nivelurile 4 si peste sunt specificate si controlate prin porti, dar ' +
      'niciunul nu e implementat: niciun adaptor nu accepta un mediu cu bani reali. ' +
      'Aprobarea unui nivel neimplementat se inregistreaza, iar nivelul efectiv ' +
      'coboara la cel mai inalt nivel <i>implementat</i>.</p></div>';

    if (pr.length) {
      govHtml += '<table class="data"><thead><tr><th>Nivel</th><th>Stare</th>' +
        '<th>Cerut de</th><th>Aprobat de</th><th>Expira</th></tr></thead><tbody>' +
        pr.map(function (p) {
          var approved = p.state === "approved";
          return '<tr><td>' + fmtNum(p.level) + ' · ' + esc(p.level_label || "—") + '</td>' +
            '<td style="color:' + (approved ? 'var(--up)' : 'var(--muted)') +
            ';font-weight:700;">' + esc((p.state || "").toUpperCase()) + '</td>' +
            '<td class="mono">' + esc(p.requested_by) + '</td>' +
            '<td class="mono">' + esc(p.approved_by || "—") + '</td>' +
            '<td class="mono" style="font-size:11px;">' +
            esc(p.expires_at ? fmtDate(p.expires_at) : "—") + '</td></tr>';
        }).join("") + '</tbody></table>';
    } else {
      govHtml += '<div class="empty">Nicio cerere de promovare. ' +
        'Nivelul implicit este PAPER.</div>';
    }

    if (rd) {
      govHtml += '<div style="margin-top:12px;font-size:11px;font-weight:700;' +
        'letter-spacing:0.06em;text-transform:uppercase;color:var(--muted);">' +
        'Pregatire (' + esc(fmtDate(rd.at)) + ')</div>' +
        '<div style="font-size:11.5px;line-height:1.9;">' +
        Object.keys(rd.verdicts || {}).map(function (k) {
          var v = rd.verdicts[k];
          var color = v === "pass" ? "var(--up)"
                    : v === "unknown" ? "var(--muted)" : "var(--down)";
          return '<span class="mono">' + esc(k) + '</span>: ' +
            '<b style="color:' + color + ';">' + esc((v || "").toUpperCase()) + '</b>';
        }).join("<br>") + '</div>';
    }

    html += blk("Guvernanta executiei",
      "nivel, promovare cu patru ochi, pregatire", govHtml);

    // --- rezultate si calitatea executiei --------------------
    var q = OP.quality || {};
    var outs = OP.outcomes || [];
    function opsCell(label, value) {
      return '<div class="cell"><div class="n">' + value + '</div>' +
        '<div class="l">' + esc(label) + '</div></div>';
    }
    var qHtml = '<div class="statgrid" style="grid-template-columns:repeat(5,1fr);">' +
      opsCell("tranzactii inchise", fmtNum(q.closed || 0)) +
      opsCell("deschise", fmtNum(q.open || 0)) +
      opsCell("P&L net",
              q.net_pnl == null ? "nemasurat" : fmtNum(q.net_pnl, 2)) +
      opsCell("slippage median",
              q.median_slippage_bps == null ? "nemasurat"
              : fmtNum(q.median_slippage_bps, 1) + " bps") +
      opsCell("lineage complet", fmtNum(q.lineage_complete || 0)) +
      '</div>';

    qHtml += outs.length
      ? '<table class="data"><thead><tr><th>Instrument</th><th>Parte</th>' +
        '<th class="r">Cant.</th><th class="r">Intrare</th><th class="r">Iesire</th>' +
        '<th class="r">P&L net</th><th class="r">Slippage</th><th>Motiv iesire</th>' +
        '<th>Lineage</th></tr></thead><tbody>' +
        outs.slice(0, 30).map(function (o) {
          var pnl = o.net_pnl;
          return '<tr><td class="mono">' + esc(o.instrument_id) + '</td>' +
            '<td>' + esc(o.side) + '</td>' +
            '<td class="r">' + fmtNum(o.quantity, 2) + '</td>' +
            '<td class="r">' + fmtNum(o.entry_price, 2) + '</td>' +
            '<td class="r">' + (o.is_open ? '—' : fmtNum(o.exit_price, 2)) + '</td>' +
            '<td class="r" style="color:' +
            (pnl == null ? 'var(--muted)' : pnl > 0 ? 'var(--up)' : 'var(--down)') +
            ';font-weight:700;">' + (pnl == null ? '—' : fmtNum(pnl, 2)) + '</td>' +
            '<td class="r">' + (o.slippage_bps == null ? '—' : fmtNum(o.slippage_bps, 1)) + '</td>' +
            '<td style="font-size:11.5px;">' + esc(o.exit_reason || "—") + '</td>' +
            '<td style="color:' + (o.lineage_complete ? 'var(--up)' : 'var(--down)') +
            ';font-weight:700;">' + (o.lineage_complete ? 'complet' : 'incomplet') +
            '</td></tr>';
        }).join("") + '</tbody></table>'
      : '<div class="empty">Nicio tranzactie inregistrata.</div>';

    html += blk("Rezultate si calitatea executiei",
      "pretul deciziei, pretul trimis si pretul umplerii raman separate", qHtml);

    // --- semnale care nu au devenit tranzactii ---------------
    var ms = OP.missed || [];
    html += blk("Semnale ratate",
      "jumatatea de dovezi pe care un sistem care inregistreaza doar ce a facut o pierde",
      ms.length
        ? '<table class="data"><thead><tr><th>Instrument</th><th>Motiv</th>' +
          '<th>Oprit de sistem</th><th>Detaliu</th></tr></thead><tbody>' +
          ms.map(function (m) {
            return '<tr><td class="mono">' + esc(m.instrument_id) + '</td>' +
              '<td class="mono">' + esc(m.reason) + '</td>' +
              '<td style="font-weight:700;color:' +
              (m.prevented ? 'var(--accent-dark)' : 'var(--muted)') + ';">' +
              (m.prevented ? 'da' : 'nu — piata') + '</td>' +
              '<td style="font-size:11.5px;">' + esc(m.detail || "—") + '</td></tr>';
          }).join("") + '</tbody></table>'
        : '<div class="empty">Niciun semnal ratat inregistrat.</div>');

    // --- istoricul sesiunilor --------------------------------
    var ss = OP.sessions || [];
    if (ss.length) {
      html += blk("Istoric sesiuni", "nimic nu se sterge la inchidere",
        '<table class="data"><thead><tr><th>Sesiune</th><th>Stare</th>' +
        '<th>Operator</th><th>Deschisa</th><th>Inchisa</th><th>Motiv</th>' +
        '</tr></thead><tbody>' + ss.map(function (s) {
          return '<tr><td class="mono" style="font-size:11px;">' +
            esc(s.session_id) + '</td>' +
            '<td style="color:' + opsStateColor(s.state) + ';font-weight:700;">' +
            esc((s.state || "").toUpperCase()) + '</td>' +
            '<td class="mono">' + esc(s.operator) + '</td>' +
            '<td class="mono" style="font-size:11px;">' +
            esc(s.started_at ? fmtDate(s.started_at) : "—") + '</td>' +
            '<td class="mono" style="font-size:11px;">' +
            esc(s.ended_at ? fmtDate(s.ended_at) : "—") + '</td>' +
            '<td style="font-size:11.5px;">' + esc(s.termination_reason || "—") +
            '</td></tr>';
        }).join("") + '</tbody></table>');
    }

    return html;
  }

  function xBrokerDetail() {
    var BD = (D.broker_detail || {}).brokers || {};
    var ids = Object.keys(BD);
    if (!ids.length) return "";

    var blocks = ids.map(function (id) {
      var b = BD[id];
      var live = false;   // structurally: no adapter can trade real money
      var envLabel = (b.environment || "").toUpperCase();
      var badge = b.implemented
        ? '<span class="xstate" style="color:var(--up);">' + esc(envLabel) + ' · adaptor activ</span>'
        : '<span class="xstate" style="color:var(--muted);">fara adaptor</span>';

      var mapHtml = (b.mappings || []).length
        ? '<table class="data"><thead><tr><th>Instrument</th><th>Simbol</th>' +
          '<th>Identificator broker</th><th>Loc</th><th class="r">Increment</th>' +
          '</tr></thead><tbody>' + b.mappings.map(function (m) {
            var native = m.payload && m.payload.conid
              ? 'conid ' + esc(m.payload.conid) : '—';
            return '<tr><td class="mono">' + esc(m.instrument_id) + '</td>' +
              '<td class="mono"><b>' + esc(m.symbol) + '</b></td>' +
              '<td class="mono">' + native + '</td>' +
              '<td>' + esc(m.venue || m.payload && m.payload.primary_exchange || '—') + '</td>' +
              '<td class="r">' + fmtNum(m.increment, 4) + '</td></tr>';
          }).join("") + '</tbody></table>'
        : '<div class="empty">Niciun instrument rezolvat pentru acest broker.</div>';

      var acctHtml = (b.accounts || []).length
        ? b.accounts.map(function (a) {
            var paper = /^DU/i.test(a.account_id);
            return '<div style="font-size:11.5px;padding:3px 0;">' +
              '<span class="mono">' + esc(a.account_id) + '</span> · ' +
              esc(a.environment) + ' · ' + esc(a.currency) +
              (a.account_id && !paper && id === "ibkr"
                ? ' <span class="xstate" style="color:var(--accent-dark);">nu incepe cu DU</span>'
                : '') + '</div>';
          }).join("")
        : '<div class="empty">Niciun cont.</div>';

      var healthHtml = (b.health || []).length
        ? b.health.slice(0, 3).map(function (h) {
            return '<div style="font-size:11.5px;padding:3px 0;color:var(--muted);">' +
              esc(fmtDate(h.at)) + ' · <span class="mono">' + esc(h.state) + '</span>' +
              (h.detail ? ' · ' + esc(h.detail) : '') + '</div>';
          }).join("")
        : '<div class="empty">Nicio verificare inregistrata.</div>';

      return '<div style="border:2px solid ' +
        (b.implemented ? 'var(--line-strong)' : 'var(--border-mid)') +
        ';padding:14px 16px;margin-bottom:14px;">' +
        '<div style="display:flex;justify-content:space-between;gap:10px;' +
        'flex-wrap:wrap;align-items:baseline;">' +
        '<span style="font-weight:800;font-size:15px;">' + esc(b.name) + '</span>' +
        badge + '</div>' +
        '<div class="mono" style="font-size:11px;color:var(--muted);margin-top:5px;">' +
        esc(b.adapter || '—') + ' · ' + fmtNum(b.orders) + ' ordine · ' +
        fmtNum(b.fills) + ' executii</div>' +
        '<div style="margin-top:10px;font-size:11px;font-weight:700;' +
        'letter-spacing:0.06em;text-transform:uppercase;color:var(--muted);">Conturi</div>' +
        acctHtml +
        '<div style="margin-top:10px;font-size:11px;font-weight:700;' +
        'letter-spacing:0.06em;text-transform:uppercase;color:var(--muted);">Sanatate</div>' +
        healthHtml +
        '<div style="margin-top:10px;font-size:11px;font-weight:700;' +
        'letter-spacing:0.06em;text-transform:uppercase;color:var(--muted);">Instrumente rezolvate</div>' +
        mapHtml + '</div>';
    }).join("");

    return blk("Brokeri in detaliu",
      "identificatorii nativi (conid la IBKR) raman sub adaptor", blocks);
  }

  function xOrderDetail(orderId) {
    var d = (XE.detail || {})[orderId];
    var order = null;
    for (var i = 0; i < XE_ORDERS.length; i++) {
      if (XE_ORDERS[i].order_id === orderId) { order = XE_ORDERS[i]; break; }
    }
    if (!d || !order) return "";

    var chain = [
      ["model", order.model_version], ["semnal", order.signal_id],
      ["strategie", order.strategy_id], ["decizie", order.decision_id],
      ["intentie", order.intent_id], ["ordin", order.order_id],
      ["client order id", order.client_order_id],
      ["broker order id", order.broker_order_id],
      ["broker", order.broker_id], ["cont", order.account_id],
      ["mediu", order.environment], ["politica", order.policy],
      ["corelatie", order.correlation_id]
    ];
    var chainHtml = '<div class="mono" style="font-size:11.5px;line-height:1.9;">' +
      chain.map(function (c) {
        return esc(c[0]) + ': ' + (c[1] ? esc(c[1]) : '—');
      }).join("<br>") + '</div>';

    var stepsHtml = (d.states || []).map(function (t) {
      return '<div style="display:grid;grid-template-columns:24px 1fr 150px;gap:10px;' +
        'border-bottom:1px solid var(--line);padding:5px 0;font-size:11.5px;">' +
        '<span class="mono">' + t.seq + '</span>' +
        '<span><span class="mono">' + esc(t.from || "start") + '</span> &rarr; ' +
        '<span class="mono"><b>' + esc(t.to) + '</b></span>' +
        '<div style="color:var(--muted);">' + esc(t.reason) + '</div></span>' +
        '<span class="mono" style="text-align:right;">' + esc(fmtDate(t.at)) + '</span></div>';
    }).join("") || '<div class="empty">Niciun istoric de stare.</div>';

    var fillsHtml = (d.fills || []).length ? '<table class="data"><thead><tr>' +
      '<th class="r">Cantitate</th><th class="r">Pret</th><th class="r">Referinta</th>' +
      '<th class="r">Comision</th><th>Moment</th></tr></thead><tbody>' +
      d.fills.map(function (f) {
        return '<tr><td class="r">' + fmtNum(f.quantity, 4) + '</td>' +
          '<td class="r">' + fmtNum(f.price, 4) + '</td>' +
          '<td class="r">' + fmtNum(f.reference_price, 4) + '</td>' +
          '<td class="r">' + fmtNum(f.commission, 4) + '</td>' +
          '<td>' + esc(fmtDate(f.at)) + '</td></tr>';
      }).join("") + '</tbody></table>' : '<div class="empty">Nicio executie.</div>';

    return '<section class="blk"><div class="blk-head"><h2>Lantul ordinului</h2>' +
      '<span class="blk-note mono">' + esc(orderId) + '</span></div>' +
      '<div class="grid2">' +
      '<div class="blk-body">' + chainHtml + '</div>' +
      '<div class="blk-body">' + stepsHtml + '</div></div>' +
      '<div class="blk-body">' + fillsHtml + '</div></section>';
  }

  function viewStub(id) {
    var meta = STUB_META[id] || STUB_META.watchlist;
    var html = pageHead(meta.kicker, meta.title, [meta.stat]);
    html += '<section class="blk" style="border-bottom:0;"><div class="blk-body"><div class="hatched" style="max-width:72ch;"><div style="font-size:13px;line-height:1.55;color:#444141;">' + meta.body + '</div></div></div></section>';
    return html;
  }

  function renderNav() {
    var nav = document.getElementById("nav");
    var html = "";
    NAV.forEach(function (grp) {
      html += '<div class="nav-group"><div class="nav-group-label">' + esc(grp.label) + '</div>';
      grp.items.forEach(function (item) {
        var active = state.view === item.id || (item.id === "markets" && state.view === "company");
        html += '<div class="nav-item' + (active ? " active" : "") + (item.stub ? " stub" : "") + '" onclick="MLGo(\'' + item.id + '\')">' +
          '<span class="lbl">' + esc(item.label) + '</span><span class="tag">' + esc(item.tag) + '</span></div>';
      });
      html += '</div>';
    });
    html += '<div class="nav-note">Fiecare cifra provine dintr-o interogare reala pe baza de date curenta — niciuna nu e inventata.</div>';
    nav.innerHTML = html;
  }

  var STUB_IDS = ["watchlist", "features"];

  // M08 (A9.4.7): how old the published data is. Works with both data formats:
  // the age comes from meta.generated_at (always present); meta.runs
  // (terminal-data-v2) adds the last confirmed pipeline stage when present.
  function m08AgeHours(stamp) {
    var m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(String(stamp || ""));
    if (!m) return null;
    var t = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]);
    return (Date.now() - t) / 3600000;
  }
  function m08Freshness() {
    var age = m08AgeHours(D.meta && D.meta.generated_at);
    if (age === null) return "";
    var stale = age > 36;
    var txt = age < 1 ? "acum &lt; 1h" : (age < 48 ? "acum " + Math.round(age) + "h" : "acum " + Math.round(age / 24) + " zile");
    var html = '<br><span style="font-size:10px;' + (stale ? 'color:#ae1800;font-weight:700;' : 'color:var(--muted);') + '">' +
      txt + (stale ? " \u00b7 DATE POSIBIL VECHI (stale)" : "") + '</span>';
    var runs = D.meta && D.meta.runs;
    if (runs && runs.last_confirmed_at) {
      var ra = m08AgeHours(runs.last_confirmed_at);
      html += '<br><span style="font-size:10px;color:var(--muted);">ultima rulare confirmata: ' + esc(String(runs.last_confirmed_at).slice(0, 16)) +
        (ra === null ? "" : " (" + Math.round(ra) + "h)") + '</span>';
    }
    return html;
  }

  // M08 P10: the trading and capital views read sections that are absent
  // from the public payload. Each such view shows one plain note instead.
  var TRADING_VIEW_KEYS = {
    portfolio: ["portfolio", "portfolio_result"], risk: ["constraints", "risk_data"],
    backtests: ["backtests"], paper: ["paper"],
    execution: ["execution", "operations", "broker_detail"], tradingloop: ["tradingloop"]
  };
  var TRADING_VIEW_TITLES = { portfolio: "Portofoliu", risk: "Risc", backtests: "Backtesturi",
    paper: "Paper trading", execution: "Executie", tradingloop: "Bucla de tranzactionare" };
  function tradingUnpublished(v) {
    return !!TRADING_VIEW_KEYS[v] && TRADING_VIEW_KEYS[v].some(unpublished);
  }
  function viewUnpublished(v) {
    return pageHead("Tranzactionare si capital", TRADING_VIEW_TITLES[v] || v, null) +
      blk("Nepublicat", null, UNPUB);
  }

  function render() {
    renderNav();
    document.getElementById("ml-lastrun").innerHTML = "<b>Ultima actualizare</b><br>" + esc(D.meta.generated_at) + m08Freshness();
    // The paper-mode chip follows the workspace: shown only where
    // simulated numbers are on screen, so it never becomes a label
    // people learn to ignore.
    var tag = document.getElementById("ml-papertag");
    if (tag) tag.className = "papertag" + (state.view === "paper" ? "" : " hidden");
    var main = document.getElementById("main");
    var v = state.view;
    if (v === "markets-sector") { state.view = "markets"; v = "markets"; state.mktSector = state.param || ""; }
    if (tradingUnpublished(v)) main.innerHTML = viewUnpublished(v);
    else if (v === "overview") main.innerHTML = viewOverview();
    else if (v === "markets") main.innerHTML = viewMarkets();
    else if (v === "company") main.innerHTML = viewCompany(state.param);
    else if (v === "sectors") main.innerHTML = viewSectors();
    else if (v === "news") main.innerHTML = viewNews();
    else if (v === "events") main.innerHTML = viewEvents(state.param);
    else if (v === "signals") main.innerHTML = viewSignals();
    else if (v === "outcomes") main.innerHTML = viewOutcomes();
    else if (v === "attribution") main.innerHTML = viewAttribution();
    else if (v === "memory") main.innerHTML = viewMemory();
    else if (v === "experiments") main.innerHTML = viewExperiments();
    else if (v === "researchlab") main.innerHTML = viewResearchLab();
    else if (v === "challengers") main.innerHTML = viewChallengers();
    else if (v === "tradingloop") main.innerHTML = viewTradingLoop();
    else if (v === "challenger") main.innerHTML = viewChallenger(state.param);
    else if (v === "conclusion") main.innerHTML = viewConclusion(state.param);
    else if (v === "experiment") main.innerHTML = viewExperiment(state.param);
    else if (v === "models") main.innerHTML = viewModels();
    else if (v === "recommendations") main.innerHTML = viewRecommendations();
    else if (v === "portfolio") main.innerHTML = viewPortfolio();
    else if (v === "risk") main.innerHTML = viewRisk();
    else if (v === "backtests") main.innerHTML = viewBacktests();
    else if (v === "paper") main.innerHTML = viewPaper();
    else if (v === "execution") main.innerHTML = viewExecution();
    else if (STUB_IDS.indexOf(v) !== -1) main.innerHTML = viewStub(v);
    else main.innerHTML = viewOverview();
    document.title = "MarketLens Terminal";
    window.scrollTo(0, 0);
  }

  window.addEventListener("hashchange", function () { parseHash(); render(); });
  parseHash();
  render();
})();
</script>
</body>
</html>"""


#: M08 (A9.4.6): page layouts over the same public-safe payload. A future public
#: presentation page is added here as a new template (and, if it needs less
#: data, a projection of the payload) -- no collector changes.
PAGE_TEMPLATES: Dict[str, str] = {"terminal": _HTML_TEMPLATE}
