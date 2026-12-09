"""
scripts/data_health_report.py
---------------------------------
A READ-ONLY data-health report over one MarketLens database (Mission M03,
Phase 3). It writes two files into `--out` and nothing anywhere else:

    data_health_<UTC timestamp>.json   every number, machine-readable
    data_health_<UTC timestamp>.md     the same, for a person

M09 A9.5 (O-M08-6 (c), F11): `--out` is uploaded as a run artifact of a public
repository, so both files hold the COUNTS-ONLY view `data-health-public-v1`
by default (`public_report`, checked by `src/safety/public_report.py`): no
sample, no example row, no identifier, no free error text, no database path.
The full report is written only with `--owner-detail`, on a developer
machine (refused on a GitHub runner).

WHAT IT COVERS
--------------
* orphans for every parent/child relation listed in QB-188;
* daily price coverage gaps, and studied instruments with no daily bars;
* open price vintages per instrument (the SPY benchmark flagged);
* failed or forbidden fetches per source and range (`price_fetch_outcomes`,
  `news_fetch_outcomes`, QB-061 / QB-026);
* `events.ingestion_time` NULL counts;
* duplicate contradiction groups (the QB-044 legacy duplicates);
* fusion review cases, open and resolved;
* the PENDING outcome backlog by method version;
* UNKNOWN attributions whose outcome is not settled;
* execution rows placed through the mock transport;
* unique-index readiness for the QB-193 / QB-241 keys;
* per-source article counts and URL-less refusals (QB-022).

SAFETY
------
* `--db` is required and opened through M02's guard
  (`open_pipeline_db(..., apply=False)` -> `resolve_db` -> `mode=ro`), with
  `PRAGMA query_only = ON` on top: no row, no DDL, no view, no index is ever
  written. A table or column that does not exist is reported as "absent",
  never created. The database file is byte-identical after a run (tested).
* Use a disposable copy, never the protected database: the M02 rules apply
  (protected paths refused unless `--allow-protected-db`, always refused
  under MARKETLENS_TEST_HERMETIC=1).
* Report only. No threshold fails the run: the exit code is 0 unless the
  report itself could not be produced (1), or the guard refused (2).
  Wiring it into a workflow is Mission M04.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.safety.protected_paths import (  # noqa: E402
    add_db_arguments, allow_from_args, is_protected, refuse,
)
from src.data_access.connection import open_pipeline_db  # noqa: E402
from src.data_access import unique_index_migrations as uim  # noqa: E402
from src.safety.protected_content import (  # noqa: E402
    PROTECTED_CONTENT_VERSION, exclusion_predicate,
)
from src.safety import public_report as pr  # noqa: E402  (M09 A9.5)

#: M05 (P4): v2 = v1 with the protected D20 study excluded IN THE SQL of every
#: section that can hold its rows (labels, windows, horizons, the predictor
#: `market.return_60d`, rows derived from d20/d60 models); see
#: src/safety/protected_content.py. Its rows are never selected or counted.
#: M06 (B, O-M05-11b): v3 = v2 under protection rule v2 (PROTECTED_CONTENT_VERSION =
#: protected-content-exclusion-v2: also the anchor-v2 labels and the experiments whose
#: definition names protected content). Derived rows stay ordinary (O-M05-10a).
REPORT_VERSION = "data-health-v3"
#: Owner-configurable: a gap between consecutive daily bars longer than this
#: many calendar days is reported (a long weekend plus a holiday is 4).
PRICE_GAP_CALENDAR_DAYS = 5
#: Owner-configurable: example ids / rows shown per finding.
SAMPLE_SIZE = 5
#: Owner-configurable: sources listed in the Markdown table (JSON has all).
MARKDOWN_SOURCE_ROWS = 40
BENCHMARK_INSTRUMENT_ID = "benchmark-spy"
SETTLED_OUTCOME_STATUSES = ("available", "insufficient_data", "invalid")

#: QB-188: (name, child table, child column, parent table, parent column, extra child predicate)
ORPHAN_RELATIONS: Tuple[Tuple[str, str, str, str, str, str], ...] = (
    ("observation->canonical_event", "research_observations", "event_id",
     "canonical_events", "canonical_event_id", ""),
    ("event_study->canonical_event", "event_studies", "event_id", "canonical_events", "canonical_event_id", ""),
    ("signal->canonical_event", "signals", "event_id", "canonical_events", "canonical_event_id", ""),
    ("signal->observation", "signals", "observation_id", "research_observations", "observation_id", ""),
    ("prediction->trained_model", "predictions", "trained_model_id", "trained_models", "trained_model_id", ""),
    ("prediction->observation", "predictions", "observation_id", "research_observations", "observation_id", ""),
    ("evaluation->trained_model", "model_evaluations", "trained_model_id",
     "trained_models", "trained_model_id", ""),
    ("baseline_comparison->evaluation", "model_baseline_comparisons", "evaluation_id",
     "model_evaluations", "evaluation_id", ""),
    ("signal_contribution->prediction", "signal_contributions", "prediction_id",
     "predictions", "prediction_id", ""),
    ("feature->observation", "research_features", "observation_id", "research_observations", "observation_id", ""),
    ("label->observation", "research_labels", "observation_id", "research_observations", "observation_id", ""),
    ("pit_label->observation", "pit_event_labels", "observation_id",
     "research_observations", "observation_id", ""),
    ("outcome->prediction", "outcome_measurements", "subject_id", "predictions", "prediction_id",
     "subject_kind = 'prediction'"),
    ("outcome->signal", "outcome_measurements", "subject_id", "signals", "signal_id", "subject_kind = 'signal'"),
    ("canonical_report->event", "canonical_event_reports", "report_id", "events", "event_id", ""),
    ("order_intent->risk_decision", "order_intents", "decision_id", "risk_decisions", "decision_id", ""),
    ("risk_violation->risk_decision", "risk_violations", "decision_id", "risk_decisions", "decision_id", ""),
)


class Absent(Exception):
    """A table or column this section needs does not exist (never created)."""


class Reader:
    """Schema-tolerant, read-only queries."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}
        self._columns: Dict[str, set] = {}

    def columns(self, table: str) -> set:
        if table not in self._columns:
            self._columns[table] = ({r[1] for r in self.conn.execute(f'PRAGMA table_info("{table}")')}
                                    if table in self.tables else set())
        return self._columns[table]

    def need(self, table: str, *columns: str) -> None:
        if table not in self.tables:
            raise Absent(f"table {table}")
        missing = [c for c in columns if c not in self.columns(table)]
        if missing:
            raise Absent(f"{table}.{', '.join(missing)}")

    def has(self, table: str, *columns: str) -> bool:
        try:
            self.need(table, *columns)
            return True
        except Absent:
            return False

    def all(self, sql: str, params: Sequence = ()) -> List[tuple]:
        return [tuple(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: Sequence = ()):
        return self.conn.execute(sql, params).fetchone()


# ----------------------------------------------------------------- sections

def orphans(r: Reader) -> Dict[str, Any]:
    out = {}
    for name, child, ccol, parent, pcol, extra in ORPHAN_RELATIONS:
        try:
            r.need(child, ccol, *([extra.split()[0]] if extra else []))
            r.need(parent, pcol)
        except Absent as missing:
            out[name] = {"status": "absent", "missing": str(missing)}
            continue
        where = f"AND {extra}" if extra else ""
        # M05: the protected D20 study's rows are excluded before anything is counted.
        keep = exclusion_predicate(child, r.columns)
        keep_c = exclusion_predicate(child, r.columns, alias="c")
        total, nulls = r.one(f"SELECT COUNT(*), SUM(CASE WHEN {ccol} IS NULL THEN 1 ELSE 0 END) "
                             f"FROM {child} WHERE 1=1 {where} AND {keep}")
        dangling_sql = (f"FROM {child} c WHERE c.{ccol} IS NOT NULL {where.replace('AND ', 'AND c.', 1)} "
                        f"AND {keep_c} "
                        f"AND NOT EXISTS (SELECT 1 FROM {parent} p WHERE p.{pcol} = c.{ccol})")
        rows, ids = r.one(f"SELECT COUNT(*), COUNT(DISTINCT c.{ccol}) {dangling_sql}")
        sample = [x[0] for x in r.all(f"SELECT DISTINCT c.{ccol} {dangling_sql} ORDER BY 1 LIMIT ?",
                                      (SAMPLE_SIZE,))]
        out[name] = {"status": "ok", "child": f"{child}.{ccol}", "parent": f"{parent}.{pcol}",
                     "rows": total, "null": nulls or 0, "dangling_rows": rows, "dangling_ids": ids,
                     "sample": sample}
    return out


def price_coverage(r: Reader) -> Dict[str, Any]:
    r.need("price_candle_cache", "instrument_id", "interval", "timestamp")
    gaps = r.all("""
        SELECT instrument_id, COUNT(*) AS gaps, MAX(days) AS worst, MIN(prev) AS first_gap_after
        FROM (SELECT instrument_id, timestamp,
                     LAG(timestamp) OVER (PARTITION BY instrument_id ORDER BY timestamp) AS prev,
                     julianday(timestamp) - julianday(LAG(timestamp) OVER (
                         PARTITION BY instrument_id ORDER BY timestamp)) AS days
              FROM price_candle_cache WHERE interval = '1d')
        WHERE days > ? GROUP BY instrument_id ORDER BY gaps DESC, instrument_id
    """, (PRICE_GAP_CALENDAR_DAYS,))
    instruments = r.one("SELECT COUNT(DISTINCT instrument_id) FROM price_candle_cache WHERE interval = '1d'")[0]
    uncovered: Dict[str, Any] = {}
    for table in ("research_observations", "event_studies"):
        if not r.has(table, "instrument_id"):
            uncovered[table] = {"status": "absent"}
            continue
        rows = r.all(f"""
            SELECT DISTINCT t.instrument_id FROM {table} t
            WHERE NOT EXISTS (SELECT 1 FROM price_candle_cache p
                              WHERE p.instrument_id = t.instrument_id AND p.interval = '1d')
            ORDER BY 1""")
        uncovered[table] = {"status": "ok", "instruments": len(rows), "sample": [x[0] for x in rows[:SAMPLE_SIZE]]}
    return {"status": "ok", "gap_threshold_calendar_days": PRICE_GAP_CALENDAR_DAYS,
            "daily_instruments": instruments, "instruments_with_gaps": len(gaps),
            "gaps": [{"instrument_id": i, "gaps": g, "worst_calendar_days": round(w, 2), "first_gap_after": f}
                     for i, g, w, f in gaps],
            "studied_without_daily_bars": uncovered}


def open_vintages(r: Reader) -> Dict[str, Any]:
    r.need("price_cache_vintage_checks", "instrument_id", "interval", "checked_at", "consistent")
    rows = r.all("""
        SELECT instrument_id, interval, MIN(checked_at), COUNT(*), MAX(max_relative_change)
        FROM price_cache_vintage_checks WHERE consistent = 0
        GROUP BY instrument_id, interval ORDER BY instrument_id
    """) if r.has("price_cache_vintage_checks", "max_relative_change") else [
        row + (None,) for row in r.all("""
        SELECT instrument_id, interval, MIN(checked_at), COUNT(*) FROM price_cache_vintage_checks
        WHERE consistent = 0 GROUP BY instrument_id, interval ORDER BY instrument_id""")]
    kept = {}
    if r.has("price_candle_vintages", "instrument_id"):
        kept = {(i, iv): n for i, iv, n in r.all(
            "SELECT instrument_id, interval, COUNT(*) FROM price_candle_vintages GROUP BY 1, 2")}
    items = [{"instrument_id": i, "interval": iv, "opened_at": opened, "inconsistent_checks": n,
              "max_relative_change": worst, "bars_kept_aside": kept.get((i, iv), 0),
              "benchmark": i == BENCHMARK_INSTRUMENT_ID} for i, iv, opened, n, worst in rows]
    return {"status": "ok", "open": len(items), "benchmark_open": any(x["benchmark"] for x in items),
            "vintages": items}


def failed_fetches(r: Reader) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if r.has("price_fetch_outcomes", "instrument_id", "interval", "outcome", "range_start", "range_end",
             "attempted_at"):
        rows = r.all("""
            SELECT instrument_id, interval, outcome, COUNT(*), MIN(range_start), MAX(range_end),
                   MAX(attempted_at)
            FROM price_fetch_outcomes WHERE outcome NOT IN ('ok', 'ok_empty')
            GROUP BY instrument_id, interval, outcome ORDER BY COUNT(*) DESC, instrument_id
        """)
        out["prices"] = {"status": "ok", "groups": len(rows), "attempts": sum(x[3] for x in rows),
                         "rows": [{"instrument_id": i, "interval": iv, "outcome": o, "attempts": n,
                                   "range_start": a, "range_end": b, "last_attempt": t}
                                  for i, iv, o, n, a, b, t in rows]}
    else:
        out["prices"] = {"status": "absent", "missing": "table price_fetch_outcomes"}
    if r.has("news_fetch_outcomes", "run_id", "provider", "source", "outcome", "fetched_at", "error"):
        rows = r.all("""
            SELECT provider, source, COUNT(*), MAX(fetched_at), MAX(error)
            FROM news_fetch_outcomes WHERE outcome = 'error'
            GROUP BY provider, source ORDER BY COUNT(*) DESC, provider, source
        """)
        runs = r.one("SELECT COUNT(DISTINCT run_id) FROM news_fetch_outcomes")[0]
        out["news"] = {"status": "ok", "runs": runs, "failing_sources": len(rows),
                       "rows": [{"provider": p, "source": s, "failed_runs": n, "last_failure": t,
                                 "last_error": (e or "")[:200]} for p, s, n, t, e in rows]}
    else:
        out["news"] = {"status": "absent", "missing": "table news_fetch_outcomes"}
    return out


def ingestion_time(r: Reader) -> Dict[str, Any]:
    r.need("events", "ingestion_time")
    total, nulls = r.one("SELECT COUNT(*), SUM(CASE WHEN ingestion_time IS NULL THEN 1 ELSE 0 END) FROM events")
    return {"status": "ok", "events": total, "null_ingestion_time": nulls or 0}


def duplicate_contradictions(r: Reader) -> Dict[str, Any]:
    r.need("fusion_contradictions", "canonical_event_id", "contradiction_type")
    field = "COALESCE(field_name, '')" if "field_name" in r.columns("fusion_contradictions") else "''"
    desc = "COALESCE(description, '')" if "description" in r.columns("fusion_contradictions") else "''"
    total = r.one("SELECT COUNT(*) FROM fusion_contradictions")[0]
    groups, rows = r.one(f"""
        SELECT COUNT(*), COALESCE(SUM(n), 0) FROM (
            SELECT COUNT(*) AS n FROM fusion_contradictions
            GROUP BY canonical_event_id, contradiction_type, {field}, {desc} HAVING COUNT(*) > 1)""")
    return {"status": "ok", "rows": total, "duplicate_groups": groups, "rows_in_duplicate_groups": rows,
            "dedup_view_present": "fusion_contradictions_dedup_v1" in r.tables}


def review_cases(r: Reader) -> Dict[str, Any]:
    r.need("fusion_review_cases", "resolved")
    by_reason = []
    if "reason" in r.columns("fusion_review_cases"):
        by_reason = [{"reason": a, "open": o, "resolved": c} for a, o, c in r.all("""
            SELECT reason, SUM(CASE WHEN resolved = 0 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN resolved != 0 THEN 1 ELSE 0 END)
            FROM fusion_review_cases GROUP BY reason ORDER BY reason""")]
    total, open_ = r.one("SELECT COUNT(*), SUM(CASE WHEN resolved = 0 THEN 1 ELSE 0 END) FROM fusion_review_cases")
    resolutions = None
    if r.has("fusion_contradiction_resolutions", "contradiction_id"):
        resolutions = r.one("SELECT COUNT(*) FROM fusion_contradiction_resolutions")[0]
    return {"status": "ok", "cases": total, "open": open_ or 0, "by_reason": by_reason,
            "contradiction_resolutions": resolutions}


def pending_outcomes(r: Reader) -> Dict[str, Any]:
    r.need("outcome_measurements", "status", "method_version", "subject_kind")
    keep = exclusion_predicate("outcome_measurements", r.columns)          # M05: D20 never counted
    rows = r.all(f"""
        SELECT method_version, subject_kind, COUNT(*) FROM outcome_measurements
        WHERE status = 'pending' AND {keep}
        GROUP BY method_version, subject_kind ORDER BY method_version, subject_kind
    """)
    by_status = dict(r.all(f"SELECT status, COUNT(*) FROM outcome_measurements WHERE {keep} GROUP BY status"))
    return {"status": "ok", "pending": sum(x[2] for x in rows), "by_status": by_status,
            "pending_by_method": [{"method_version": m, "subject_kind": k, "pending": n} for m, k, n in rows]}


def unknown_attributions(r: Reader) -> Dict[str, Any]:
    r.need("error_attributions", "subject_kind", "subject_id", "horizon", "error_type")
    keep = exclusion_predicate("error_attributions", r.columns)            # M05: D20 never counted
    keep_a = exclusion_predicate("error_attributions", r.columns, alias="a")
    unknown_total = r.one(f"SELECT COUNT(*) FROM error_attributions WHERE error_type = 'unknown' AND {keep}")[0]
    if not r.has("outcome_measurements", "subject_kind", "subject_id", "horizon", "status", "method_version"):
        return {"status": "ok", "unknown": unknown_total, "outcomes": "absent",
                "note": "outcome_measurements absent: settlement cannot be checked"}
    version_join = ("AND (a.outcome_method_version = '' OR o.method_version = a.outcome_method_version)"
                    if "outcome_method_version" in r.columns("error_attributions") else "")
    rows = r.all(f"""
        SELECT COALESCE(o.status, '(no outcome row)'), COUNT(DISTINCT a.subject_kind || '|' || a.subject_id
                                                            || '|' || a.horizon)
        FROM error_attributions a
        LEFT JOIN outcome_measurements o ON o.subject_kind = a.subject_kind AND o.subject_id = a.subject_id
             AND o.horizon = a.horizon {version_join}
        WHERE a.error_type = 'unknown' AND {keep_a} GROUP BY 1 ORDER BY 1
    """)
    by_outcome = dict(rows)
    stuck = sum(n for status, n in rows if status not in SETTLED_OUTCOME_STATUSES)
    return {"status": "ok", "unknown": unknown_total, "unknown_subjects_by_outcome_status": by_outcome,
            "unknown_on_non_settled": stuck, "settled_statuses": list(SETTLED_OUTCOME_STATUSES)}


def mock_execution(r: Reader) -> Dict[str, Any]:
    r.need("brokers", "broker_id", "adapter")
    mock = [x[0] for x in r.all("SELECT broker_id FROM brokers WHERE adapter LIKE '%/mock' ORDER BY 1")]
    out: Dict[str, Any] = {"status": "ok", "mock_brokers": mock}
    marks = ",".join("?" * len(mock))
    for table in ("execution_orders", "execution_fills", "broker_accounts"):
        if not r.has(table, "broker_id"):
            out[table] = "absent"
        elif not mock:
            out[table] = 0
        else:
            out[table] = r.one(f"SELECT COUNT(*) FROM {table} WHERE broker_id IN ({marks})", mock)[0]
    return out


def unique_index_readiness(r: Reader) -> Dict[str, Any]:
    """The same answer as `uim.plan` (read only), tolerant of a missing key column."""
    indexes = []
    for spec in uim.UNIQUE_INDEXES:
        item: Dict[str, Any] = {"name": spec.name, "table": spec.table, "key": list(spec.columns)}
        if spec.table not in r.tables:
            item["state"] = "absent_table"
        elif not set(spec.columns) <= r.columns(spec.table):
            item["state"] = "absent_columns"
        elif r.one("SELECT 1 FROM sqlite_master WHERE type='index' AND name = ?", (spec.name,)):
            item["state"] = "exists"
        else:
            dup = uim.duplicate_count(r.conn, spec,                             # M05: D20 never counted
                                      extra_where=exclusion_predicate(spec.table, r.columns))
            item.update(state="duplicates" if dup["groups"] else "ready", duplicate_groups=dup["groups"],
                        duplicate_rows=dup["rows"],
                        examples=[list(map(str, e)) for e in list(dup["examples"])[:SAMPLE_SIZE]])
        indexes.append(item)
    return {"status": "ok", "indexes": indexes}


def articles(r: Reader) -> Dict[str, Any]:
    out: Dict[str, Any] = {"status": "ok"}
    if r.has("articles", "source"):
        rows = r.all("SELECT COALESCE(source, '(none)'), COUNT(*) FROM articles GROUP BY 1 ORDER BY 2 DESC, 1")
        out["legacy_articles"] = {"total": sum(n for _, n in rows), "sources": len(rows),
                                  "by_source": [{"source": s, "articles": n} for s, n in rows]}
    else:
        out["legacy_articles"] = "absent"
    if r.has("news_articles", "source_name"):
        rows = r.all("SELECT COALESCE(source_name, '(none)'), COUNT(*) FROM news_articles "
                     "GROUP BY 1 ORDER BY 2 DESC, 1")
        out["canonical_articles"] = {"total": sum(n for _, n in rows), "sources": len(rows),
                                     "by_source": [{"source": s, "articles": n} for s, n in rows]}
    else:
        out["canonical_articles"] = "absent"
    if r.has("article_ingest_refusals", "reason", "source"):
        rows = r.all("SELECT reason, COALESCE(source, '(none)'), COUNT(*) FROM article_ingest_refusals "
                     "GROUP BY 1, 2 ORDER BY 3 DESC, 1, 2")
        out["refusals"] = {"total": sum(x[2] for x in rows),
                           "rows": [{"reason": a, "source": s, "refused": n} for a, s, n in rows]}
    else:
        out["refusals"] = "absent"
    if out["legacy_articles"] == "absent" and out["canonical_articles"] == "absent":
        raise Absent("tables articles, news_articles")
    return out


SECTIONS: Tuple[Tuple[str, str, Callable[[Reader], Dict[str, Any]]], ...] = (
    ("orphans", "Orphans per QB-188 relation", orphans),
    ("price_coverage", "Daily price coverage gaps", price_coverage),
    ("open_vintages", "Open price vintages", open_vintages),
    ("failed_fetches", "Failed or forbidden fetches", failed_fetches),
    ("ingestion_time", "events.ingestion_time", ingestion_time),
    ("duplicate_contradictions", "Duplicate contradiction groups (QB-044)", duplicate_contradictions),
    ("review_cases", "Fusion review cases", review_cases),
    ("pending_outcomes", "PENDING outcome backlog", pending_outcomes),
    ("unknown_attributions", "UNKNOWN attributions on non-settled outcomes", unknown_attributions),
    ("mock_execution", "Mock execution rows", mock_execution),
    ("unique_index_readiness", "Unique-index readiness (QB-193 / QB-241)", unique_index_readiness),
    ("articles", "Articles per source and URL-less refusals", articles),
)


def build_report(conn: sqlite3.Connection, database_label: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Every section, each independently tolerant of a missing table. Read only."""
    reader = Reader(conn)
    now = now or datetime.now(timezone.utc)
    report: Dict[str, Any] = {"report_version": REPORT_VERSION, "generated_at": now.isoformat(),
                              "database": database_label, "tables_present": len(reader.tables),
                              "protected_exclusion": PROTECTED_CONTENT_VERSION,
                              "sections": {}, "errors": []}
    for key, _title, section in SECTIONS:
        try:
            report["sections"][key] = section(reader)
        except Absent as missing:
            report["sections"][key] = {"status": "absent", "missing": str(missing)}
        except sqlite3.Error as error:
            report["sections"][key] = {"status": "error", "detail": str(error)[:300]}
            report["errors"].append(key)
    return report


# ----------------------------------------------------------------- public view

#: M09 A9.5 (O-M08-6 (c), F11): the files written to `--out` are uploaded as a run artifact of a
#: public repository, so by default they hold this COUNTS-ONLY view of the report: no sample,
#: no example row, no identifier, no free error text, no database path (`public-report-v1`).
PUBLIC_VERSION = "data-health-public-v1"


def _public_absent(body: Dict[str, Any]) -> Dict[str, Any]:
    if body.get("status") == "absent":
        missing = body.get("missing")
        return {"status": "absent", "missing": missing if isinstance(missing, str) else "unknown"}
    return {"status": "error"}                 # the database error text is never published


def _public_orphans(body):
    out = {}
    for name, item in body.items():
        if not isinstance(item, dict):
            continue
        if item.get("status") != "ok":
            out[name] = _public_absent(item)
            continue
        out[name] = {k: item.get(k) for k in ("status", "child", "parent", "rows", "null",
                                              "dangling_rows", "dangling_ids")}
    return out


def _public_price_coverage(body):
    gaps = body.get("gaps") or []
    worst = [g.get("worst_calendar_days") for g in gaps if isinstance(g.get("worst_calendar_days"), (int, float))]
    studied = {}
    for table, item in (body.get("studied_without_daily_bars") or {}).items():
        studied[table] = ({"status": "ok", "instruments": item.get("instruments")} if item.get("status") == "ok"
                          else {"status": "absent"})
    return {"status": "ok", "gap_threshold_calendar_days": body.get("gap_threshold_calendar_days"),
            "daily_instruments": body.get("daily_instruments"),
            "instruments_with_gaps": body.get("instruments_with_gaps"),
            "gap_count": pr.total(g.get("gaps") for g in gaps),
            "worst_gap_calendar_days": max(worst) if worst else None,
            "studied_without_daily_bars": studied}


def _public_open_vintages(body):
    items = body.get("vintages") or []
    return {"status": "ok", "open": body.get("open"), "benchmark_open": bool(body.get("benchmark_open")),
            "inconsistent_checks": pr.total(x.get("inconsistent_checks") for x in items),
            "bars_kept_aside": pr.total(x.get("bars_kept_aside") for x in items)}


def _public_failed_fetches(body):
    out = {}
    prices = body.get("prices") or {}
    if prices.get("status") == "ok":
        by_outcome: Dict[str, int] = {}
        for row in prices.get("rows") or []:
            pr.add_count(by_outcome, row.get("outcome"), row.get("attempts"))
        out["prices"] = {"status": "ok", "groups": prices.get("groups"), "attempts": prices.get("attempts"),
                         "attempts_by_outcome": by_outcome}
    else:
        out["prices"] = _public_absent(prices)
    news = body.get("news") or {}
    if news.get("status") == "ok":
        out["news"] = {"status": "ok", "runs": news.get("runs"), "failing_sources": news.get("failing_sources"),
                       "failed_runs": pr.total(row.get("failed_runs") for row in news.get("rows") or [])}
    else:
        out["news"] = _public_absent(news)
    return out


def _public_review_cases(body):
    by_reason: Dict[str, Dict[str, int]] = {}
    for row in body.get("by_reason") or []:
        bucket = by_reason.setdefault(pr.code(row.get("reason")), {"open": 0, "resolved": 0})
        bucket["open"] += pr.total([row.get("open")])
        bucket["resolved"] += pr.total([row.get("resolved")])
    return {"status": "ok", "cases": body.get("cases"), "open": body.get("open"), "by_reason": by_reason,
            "contradiction_resolutions": body.get("contradiction_resolutions")}


def _public_pending_outcomes(body):
    by_status: Dict[str, int] = {}
    for status, n in (body.get("by_status") or {}).items():
        pr.add_count(by_status, status, n)
    by_method: Dict[str, int] = {}
    for row in body.get("pending_by_method") or []:
        name = f"{pr.code(row.get('method_version'))} {pr.code(row.get('subject_kind'))}"
        pr.add_count(by_method, name, row.get("pending"))
    return {"status": "ok", "pending": body.get("pending"), "by_status": by_status,
            "pending_by_method_and_subject": by_method}


def _public_unknown_attributions(body):
    out = {"status": "ok", "unknown": body.get("unknown")}
    if body.get("outcomes") == "absent":
        out["outcomes"] = "absent"
        return out
    by_outcome: Dict[str, int] = {}
    for status, n in (body.get("unknown_subjects_by_outcome_status") or {}).items():
        pr.add_count(by_outcome, status, n)
    out.update(unknown_subjects_by_outcome_status=by_outcome,
               unknown_on_non_settled=body.get("unknown_on_non_settled"),
               settled_statuses=list(SETTLED_OUTCOME_STATUSES))
    return out


def _public_mock_execution(body):
    out = {"status": "ok", "mock_brokers": len(body.get("mock_brokers") or [])}
    for table in ("execution_orders", "execution_fills", "broker_accounts"):
        value = body.get(table)
        out[table] = value if value == "absent" or (isinstance(value, int) and not isinstance(value, bool)) else None
    return out


def _public_unique_indexes(body):
    keep = ("name", "table", "key", "state", "duplicate_groups", "duplicate_rows")
    return {"status": "ok", "indexes": [{k: item[k] for k in keep if k in item} for item in body.get("indexes") or []]}


def _public_articles(body):
    out: Dict[str, Any] = {"status": "ok"}
    for part in ("legacy_articles", "canonical_articles"):
        item = body.get(part)
        out[part] = ("absent" if not isinstance(item, dict)
                     else {"total": item.get("total"), "sources": item.get("sources")})
    refusals = body.get("refusals")
    if isinstance(refusals, dict):
        by_reason: Dict[str, int] = {}
        for row in refusals.get("rows") or []:
            pr.add_count(by_reason, row.get("reason"), row.get("refused"))
        out["refusals"] = {"total": refusals.get("total"), "by_reason": by_reason}
    else:
        out["refusals"] = "absent"
    return out


def _passthrough(*keys):
    return lambda body: {k: body.get(k) for k in ("status",) + keys}


#: Section key -> its counts-only projection. A section without one is withheld (fail closed).
PUBLIC_SECTIONS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    "orphans": _public_orphans,
    "price_coverage": _public_price_coverage,
    "open_vintages": _public_open_vintages,
    "failed_fetches": _public_failed_fetches,
    "ingestion_time": _passthrough("events", "null_ingestion_time"),
    "duplicate_contradictions": _passthrough("rows", "duplicate_groups", "rows_in_duplicate_groups",
                                             "dedup_view_present"),
    "review_cases": _public_review_cases,
    "pending_outcomes": _public_pending_outcomes,
    "unknown_attributions": _public_unknown_attributions,
    "mock_execution": _public_mock_execution,
    "unique_index_readiness": _public_unique_indexes,
    "articles": _public_articles,
}


def public_report(report: Dict[str, Any]) -> Dict[str, Any]:
    """The counts-only view of `build_report`'s result (what `--out` receives by default)."""
    view: Dict[str, Any] = {"report_version": report["report_version"], "public_version": PUBLIC_VERSION,
                            "public_rule": pr.PUBLIC_REPORT_VERSION, "generated_at": report["generated_at"],
                            "tables_present": report["tables_present"],
                            "protected_exclusion": report["protected_exclusion"],
                            "sections": {}, "errors": [k for k in report["errors"] if k in PUBLIC_SECTIONS]}
    for key, body in report["sections"].items():
        project = PUBLIC_SECTIONS.get(key)
        if project is None:
            view["sections"][key] = {"status": "withheld"}
        elif body.get("status") in ("absent", "error"):
            view["sections"][key] = _public_absent(body)
        else:
            view["sections"][key] = project(body)
    return view


# ----------------------------------------------------------------- markdown

def _md_value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)


def to_markdown(report: Dict[str, Any]) -> str:
    lines = [f"# Data-health report ({report['report_version']})", "", f"- generated: {report['generated_at']}"]
    if report.get("public_version"):
        lines.append(f"- public view: {report['public_version']} (counts only; the full report is written "
                     "only on a developer machine with --owner-detail)")
    if report.get("database"):
        lines.append(f"- database: `{report['database']}`")
    lines += [f"- tables and views present: {report['tables_present']}",
              "- report only: no threshold fails the run; absent tables are reported, never created.", ""]
    titles = {key: title for key, title, _ in SECTIONS}
    for key, body in report["sections"].items():
        lines += [f"## {titles[key]}", ""]
        status = body.get("status")
        if status in ("absent", "error"):
            lines += [f"**{status.upper()}**: {body.get('missing') or body.get('detail')}", ""]
            continue
        if key == "orphans":
            # M09 A9.5: the sample column only in the owner-detail report (the public view has none).
            sampled = any(isinstance(item, dict) and "sample" in item for item in body.values())
            head = "| relation | child | rows | null | dangling rows | dangling ids |" + (" sample |" if sampled else "")
            lines += [head, "|" + "---|" * (7 if sampled else 6)]
            for name, item in body.items():
                if item.get("status") != "ok":
                    lines.append(f"| {name} | absent: {item.get('missing')} | | | | |" + (" |" if sampled else ""))
                else:
                    lines.append(f"| {name} | {item['child']} | {item['rows']} | {item['null']} | "
                                 f"{item['dangling_rows']} | {item['dangling_ids']} |"
                                 + (f" {', '.join(map(str, item.get('sample', [])))} |" if sampled else ""))
        elif key == "articles":
            for part in ("legacy_articles", "canonical_articles"):
                item = body[part]
                if item == "absent":
                    lines.append(f"- {part}: absent")
                    continue
                lines.append(f"- {part}: {item['total']} article(s) from {item['sources']} source(s)")
                by_source = item.get("by_source")        # owner-detail report only
                if by_source:
                    lines += ["", "| source | articles |", "|---|---|"]
                    lines += [f"| {x['source']} | {x['articles']} |" for x in by_source[:MARKDOWN_SOURCE_ROWS]]
                    if len(by_source) > MARKDOWN_SOURCE_ROWS:
                        lines.append(f"| ... {len(by_source) - MARKDOWN_SOURCE_ROWS} more (see JSON) | |")
                lines.append("")
            refusals = body["refusals"]
            lines.append(f"- URL-less / refused articles: "
                         f"{'absent' if refusals == 'absent' else refusals['total']}")
        else:
            for name, value in body.items():
                if name != "status":
                    lines.append(f"- {name}: {_md_value(value)}")
        lines.append("")
    if report["errors"]:
        lines += ["## Errors", "", f"Sections that could not be computed: {', '.join(report['errors'])}", ""]
    return "\n".join(lines)


# ----------------------------------------------------------------- CLI

def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Read-only MarketLens data-health report (M03).")
    add_db_arguments(parser, help_text="database to inspect (required; opened read-only). "
                                       "Use a disposable copy, never the protected database.")
    parser.add_argument("--out", required=True, help="directory for data_health_<UTC>.json and .md")
    parser.add_argument("--owner-detail", action="store_true",
                        help="M09: write the FULL report (samples, free error text, the database name) instead "
                             "of the public counts-only view. Developer machine only: refused on a GitHub runner.")
    return parser.parse_args(argv)


def main(argv=None, env=None) -> int:
    args = parse_args(argv)
    if args.owner_detail:
        refusal = pr.refuse_owner_detail_on_runner(os.environ if env is None else env)
        if refusal:
            print(f"data-health report {refusal}", file=sys.stderr)
            return 2
    out_dir = os.path.abspath(args.out)
    if is_protected(os.path.join(out_dir, "data_health.json")):
        refuse(f"refusing to write the report into a protected location: {args.out}")
    conn = open_pipeline_db(args.db, apply=False, allow_protected=allow_from_args(args))
    try:
        conn.execute("PRAGMA query_only = ON")
        now = datetime.now(timezone.utc)
        report = build_report(conn, os.path.basename(args.db), now)
    finally:
        conn.close()
    # M09 A9.5 (O-M08-6 (c), F11): `--out` is uploaded as a run artifact of a public repository, so
    # by default it receives the counts-only view, checked before anything is written (fail closed).
    if args.owner_detail:
        content, markdown, label = report, to_markdown(report), "owner detail, not for publication"
    else:
        content = public_report(report)
        markdown = to_markdown(content)
        problems = pr.public_report_problems(content, markdown)
        if problems:
            print(f"data-health report NOT written: the public view failed {pr.PUBLIC_REPORT_VERSION} "
                  f"({len(problems)} problem(s): {'; '.join(problems[:5])})")
            return 1
        label = f"public view {PUBLIC_VERSION}"
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, f"data_health_{now.strftime('%Y%m%dT%H%M%SZ')}")
    with open(stem + ".json", "w", encoding="utf-8") as handle:
        json.dump(content, handle, indent=2, sort_keys=True, default=str)
    with open(stem + ".md", "w", encoding="utf-8") as handle:
        handle.write(markdown)
    # The file NAME only: the step log is public and the folder is an absolute runner path.
    print(f"data-health report: {os.path.basename(stem)}.json / .md ({label}; {len(report['sections'])} "
          f"sections, {len(report['errors'])} error(s))")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M08 P21: printed output only
    with public_stage_output():
        sys.exit(main())
