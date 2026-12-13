"""
scripts/build_owner_dashboard.py
---------------------------------
M08 (A9.5): the LOCAL OWNER VIEW -- one self-contained HTML file for the owner
only. It is never committed and never published, so it may show OWNER-ONLY
detail (docs/quanonic/dashboard/EXPOSURE_MANIFEST.md), but never NEVER-class
content.

Output
  `<home>/Documents/marketlens/_owner_view/owner_view.html` by default (on the
  owner's machine, the folder the M08 brief names), or `--out <folder>`. Before
  anything is read, the script REFUSES an output folder that is inside a git
  working tree (this repository or any other: the folder or one of its parents
  holds `.git`) or on a protected path.

Inputs (each optional; a missing one is shown as "not provided")
  --db FILE         a DISPOSABLE COPY of the database (owner decision D-M08-2:
                    the `_m08_realdata` copy). Read only through
                    `src/safety/denylist_reader.py`: the path guard, `mode=ro`,
                    `query_only`, an authorizer that denies protected tables and
                    columns, writes and pragmas, and protection rule v2 in every
                    query.
  --ledger FILE     a local copy of the publication ledger, e.g.
                      git show origin/db-publication-ledger:ledger/db-publications.jsonl
                    validated end to end with `db_publication.parse_ledger`.
  --summaries DIR   saved run summaries: the A8 "Run health summary" sections
                    saved as `*.md`, and `data-health/data_health_*.json`
                    reports (from the `pipeline-reports-<run id>` artifact).
  --progress FILE   default `docs/quanonic/RESEARCH_PROGRESS.md`.
  --research-section FILE
                    M10A A11: the counts-only "Research (local)" section written by
                    `scripts/research_owner_view.py` (`research-owner-section-v1`);
                    default `<out>/research_owner_section.json` when present. Only
                    this JSON file is read (never a research database), and it is
                    validated structurally (short plain cells only) before rendering.

Fail closed
  The page data passes `sanitize_public_payload`; the rendered HTML is scanned
  for every NEVER pattern. Any hit: nothing is written, exit 3.

Exit codes: 0 written; 2 refused (output folder, protected or missing
database); 3 NEVER-class content found (nothing written).

M08 Part A builds and tests this on synthetic fixtures only; the real build is
Part B step B6.
"""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import os
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.dashboard import DashboardGenerator, model_verdict  # noqa: E402  (one verdict definition: A9.4.3)
from src.pipeline import db_publication as pub  # noqa: E402
from src.safety import protected_content as pc  # noqa: E402
from src.safety import public_exposure as pe  # noqa: E402
from src.safety.denylist_reader import _NAMED_TABLE, READER_VERSION, DenylistReader, protected_name  # noqa: E402
from src.safety.protected_paths import ProtectedPathError, is_protected  # noqa: E402

VIEW_VERSION = "owner-view-v1"
OUTPUT_NAME = "owner_view.html"
DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Documents", "marketlens", "_owner_view")
DEFAULT_PROGRESS = os.path.join(REPO_ROOT, "docs", "quanonic", "RESEARCH_PROGRESS.md")
EXIT_OK, EXIT_REFUSED, EXIT_NEVER = 0, 2, 3
NA = "not provided"
#: M10A A11: the local research section file and its version (counts, states and labels only).
RESEARCH_SECTION_FILE = "research_owner_section.json"
RESEARCH_SECTION_VERSION = "research-owner-section-v1"
RESEARCH_SECTION_MAX_BYTES = 2 * 1024 * 1024
MAX_TEXT_BYTES = 50 * 1024 * 1024

#: Expected cadence (hours) before a workflow's last successful run counts as stale.
#: daily.yml runs at 13:00, 16:30 and 21:15 UTC (longest gap ~16 h); pipeline.yml
#: on Sunday and Wednesday at 02:00 UTC (longest gap 4 days).
CADENCE_HOURS = {"daily.yml": 24, "pipeline.yml": 108}
DEFAULT_CADENCE_HOURS = 7 * 24

#: Data health from the database: rows the owner view may count (rule v2 applied).
#: M08 Part B (owner decision P7): this view is on the read-only lists of the three §52 leakage guards
#: (tests/outcomes, tests/attribution, tests/memory), so it may name the outcome, error-attribution and memory
#: tables, but only while it meets the structural criterion in tests/_owner_view_criterion.py: the database
#: only through DenylistReader, no other opener, never the apply mode, no SQL write, no import of a stage write path.
CORE_TABLES = ("news_articles", "canonical_events", "event_studies", "research_observations", "research_features",
               "price_candle_cache", "trained_models", "model_evaluations", "predictions", "signals", "experiments",
               "outcome_measurements", "error_attributions", "trading_experiences", "memory_patterns")

#: M08 Part B (owner decisions P6, P8, P10, P11): the sections the public page no longer carries, read here
#: with the public page's own collectors (src/dashboard.py, protection rule v2 in their SQL) on the reader's
#: connection (`mode=ro`, `query_only`, the authorizer), through `_PreCheckedConnection`, which refuses a
#: query naming a protected table before SQLite sees it, as `DenylistReader.rows` does (B9 review F2: the
#: authorizer is not consulted for a column-free read such as `COUNT(*)`). (title, collector, fields or None)
OWNER_ONLY_COLLECTORS: Tuple[Tuple[str, str, Optional[Tuple[str, ...]]], ...] = (
    ("Signals: the per-signal table (P6)", "_collect_signals", ("recent",)),
    ("Outcomes: per instrument and recent measurements (P6)", "_collect_outcomes", ("by_instrument", "recent")),
    ("Error attribution: individual cases and the review queue (P6)", "_collect_attribution", ("recent", "review")),
    ("Memory: recent experiences, instrument memory, every pattern (P6)", "_collect_memory",
     ("recent", "instrument_memory", "top_patterns")),
    ("Ratings: BUY / HOLD / SELL per company (P8)", "_collect_rec_index", None),
    ("Sentiment recommendations and their portfolio history (P8, P10)", "_collect_legacy",
     ("recent", "portfolio_history")),
    ("Portfolio (P10)", "_collect_portfolio", None),
    ("Risk constraints (P10)", "_collect_constraints", None),
    ("Backtests (P10)", "_collect_backtests", None),
    ("Paper trading (P10)", "_collect_paper", None),
    ("Execution (P10)", "_collect_execution", None),
    ("Trading loop (P10)", "_collect_trading_loop", None),
    ("Broker detail (P10)", "_collect_broker_detail", None),
    ("Operations (P10)", "_collect_operations", None),
    ("Vendor market data: cached prices (P11)", "_collect_price_history", None),
)
MAX_OWNER_ROWS = 50
FRESHNESS = (("news_articles", ("published_at", "fetched_at", "created_at")),
             ("price_candle_cache", ("fetched_at", "created_at")),
             ("research_observations", ("information_cutoff", "created_at")),
             ("trained_models", ("trained_at",)),
             ("predictions", ("predicted_at", "information_cutoff")),
             ("signals", ("source_information_cutoff", "created_at")))
_METRIC_KEY = re.compile(r"^[A-Za-z0-9_.:-]{1,60}$")


class OutputRefused(Exception):
    pass


# ---------------------------------------------------------------------------
# Output guard
# ---------------------------------------------------------------------------

def check_output_dir(out_dir: str) -> str:
    """The real output folder, or OutputRefused. Reads metadata only."""
    real = os.path.realpath(os.path.abspath(out_dir))
    if is_protected(real) or is_protected(os.path.join(real, OUTPUT_NAME)):
        raise OutputRefused("the output folder is a protected path")
    folded, repo = os.path.normcase(real), os.path.normcase(os.path.realpath(REPO_ROOT))
    if folded == repo or folded.startswith(repo.rstrip("\\/") + os.sep):
        raise OutputRefused("the output folder is inside this repository's working tree")
    probe = real
    while True:
        if os.path.exists(os.path.join(probe, ".git")):
            raise OutputRefused("the output folder is inside a git working tree")
        parent = os.path.dirname(probe)
        if parent == probe:
            return real
        probe = parent


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

def _utc(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace(" UTC", "+00:00").replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _read_text(path: str) -> Optional[str]:
    if not path or is_protected(path) or not os.path.isfile(path) or os.path.getsize(path) > MAX_TEXT_BYTES:
        return None
    with open(path, "rb") as handle:
        raw = handle.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):                    # e.g. PowerShell 5.1 `>` redirection
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n")


def _md_tables(text: str) -> List[List[List[str]]]:
    """Markdown tables as lists of rows (cells stripped; separator rows dropped)."""
    tables, current = [], []
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line[1:-1].split("|")]
            if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c):
                current.append(cells)
        elif current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def run_summaries(folder: Optional[str], now: datetime) -> Dict[str, Any]:
    """The saved A8 summaries: one row per run, and staleness per workflow."""
    if not folder or not os.path.isdir(folder) or is_protected(folder):
        return {"runs": [], "staleness": [], "note": NA}
    runs = []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".md"):
            continue
        text = _read_text(os.path.join(folder, name))
        if not text or "run-health-summary" not in text:
            continue
        info: Dict[str, str] = {}
        failed: List[str] = []
        stages = 0
        for table in _md_tables(text):
            header = table[0][0] if table and table[0] else ""
            body = table[1:]
            if header == "Run":
                info.update({row[0]: row[1] for row in body if len(row) >= 2})
            elif header == "Stage":
                for row in body:
                    if len(row) >= 2 and row[0] != "(no step outcomes)":
                        stages += 1
                        if row[1] not in ("success", "skipped"):
                            failed.append(f"{row[0]}: {row[1]}")
        workflow = info.get("Workflow", "").strip("`")
        workflow = os.path.basename(workflow.split("@", 1)[0]) if workflow else "unknown"
        runs.append([name, workflow, info.get("Run type", "n/a"), info.get("UTC end (this summary)", "n/a"),
                     info.get("Job status so far", "n/a"), stages, "; ".join(failed) or "none"])
    staleness = []
    for workflow in sorted({r[1] for r in runs}):
        ends = [_utc(r[3]) for r in runs if r[1] == workflow and r[4] == "success"]
        ends = [e for e in ends if e]
        limit = CADENCE_HOURS.get(workflow, DEFAULT_CADENCE_HOURS)
        if not ends:
            staleness.append([workflow, "no successful run in the saved summaries", "n/a", limit, "STALE"])
            continue
        last = max(ends)
        age = round((now - last).total_seconds() / 3600.0, 1)
        staleness.append([workflow, last.strftime("%Y-%m-%d %H:%M UTC"), age, limit,
                          "STALE" if age > limit else "fresh"])
    return {"runs": runs[-30:], "staleness": staleness,
            "note": f"{len(runs)} saved summary file(s)" if runs else "no run-health-summary file found"}


def _run_health_module():
    spec = importlib.util.spec_from_file_location("m08_run_health_summary",
                                                  os.path.join(REPO_ROOT, "scripts", "run_health_summary.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def summary_health(folder: Optional[str]) -> Dict[str, Any]:
    if not folder or not os.path.isdir(folder) or is_protected(folder):
        return {"rows": [], "note": NA}
    rows, note = _run_health_module().data_health_counts(folder)
    return {"rows": [[label, value] for label, value in rows], "note": note or ""}


def ledger_chain(path: Optional[str]) -> Dict[str, Any]:
    if not path:
        return {"status": NA, "rows": []}
    text = _read_text(path)
    if text is None:
        return {"status": "ledger file not readable", "rows": []}
    try:
        ledger = pub.parse_ledger(text)
    except pub.PublicationError as exc:
        return {"status": f"INVALID ({exc.reason}) -- the chain did not validate; nothing below is trusted",
                "rows": []}

    def prefix(value: Any) -> str:
        return value[:12] if isinstance(value, str) and value else "none"
    rows = []
    for entry in ledger.entries:
        kind = entry["type"]
        if kind == "publication":
            rows.append([entry["seq"], kind, entry["recorded_at"], entry["asset"], prefix(entry["new_sha256"]),
                         "bootstrap" if entry["bootstrap"] else prefix(entry["parent_sha256"]),
                         entry["workflow_run"], prefix(entry["entry_hash"])])
        else:
            rows.append([entry["seq"], kind, entry["recorded_at"], entry.get("stage", ""),
                         prefix(entry.get("asset_sha256")), "", entry.get("run_id", entry["workflow_run"]),
                         prefix(entry["entry_hash"])])
    pointer = ledger.pointer["new_sha256"][:12] if ledger.pointer else "none"
    status = (f"valid chain: {len(ledger.entries)} entries; pointer {pointer}; "
              f"head {prefix(ledger.head_hash)}; active verifications {len(ledger.active_verifications())}")
    return {"status": status, "rows": rows[-40:]}


def research_progress(path: Optional[str]) -> Dict[str, Any]:
    text = _read_text(path) if path else None
    if text is None:
        return {"rows": [], "note": NA}
    for table in _md_tables(text):
        if table and table[0] and table[0][0] == "Stage":
            rows = [row for row in table[1:] if row and re.fullmatch(r"M\d{2}", row[0])]
            return {"columns": table[0], "rows": rows, "note": ""}
    return {"rows": [], "note": "no stage table found"}


# ---------------------------------------------------------------------------
# Database sections (through the denylist reader only)
# ---------------------------------------------------------------------------

def _metrics(text: Any) -> str:
    try:
        data = json.loads(text) if isinstance(text, str) else {}
    except ValueError:
        return ""
    if not isinstance(data, dict):
        return ""
    flat = [(k, v) for k, v in data.items()
            if _METRIC_KEY.match(str(k)) and isinstance(v, (int, float)) and not isinstance(v, bool)]
    return ", ".join(f"{k}={v:.4g}" if isinstance(v, float) else f"{k}={v}" for k, v in flat[:12])


def db_models(reader: DenylistReader) -> Dict[str, Any]:
    m_cols = reader.pick("trained_models", ("trained_model_id", "model_qualified_id", "label_name", "status",
                                            "trained_at"))
    if "trained_model_id" not in m_cols:
        return {"rows": [], "note": "no model registry"}
    e_cols = reader.pick("model_evaluations", ("window_label", "sample_size", "small_sample",
                                               "beats_all_baselines", "metrics_json", "evaluated_at"))
    has_e = "beats_all_baselines" in e_cols and "trained_model_id" in reader.columns_of("model_evaluations")
    select = [f"m.{c}" for c in m_cols] + ([f"e.{c}" for c in e_cols] if has_e else [])
    join = (f" LEFT JOIN model_evaluations e ON e.trained_model_id = m.trained_model_id "
            f"AND {reader.keep('model_evaluations', 'e')}") if has_e else ""
    order = " ORDER BY m.trained_at DESC" if "trained_at" in m_cols else ""
    raw = reader.rows(f"SELECT {', '.join(select)} FROM trained_models m{join} "
                      f"WHERE {reader.keep('trained_models', 'm')}{order} LIMIT 60")
    names = m_cols + (e_cols if has_e else [])
    rows = []
    for values in raw:
        row = dict(zip(names, values))
        rows.append([row.get("model_qualified_id") or row.get("trained_model_id"), row.get("label_name"),
                     row.get("status"), row.get("trained_at"),
                     model_verdict(row.get("beats_all_baselines") if has_e else None, row.get("status")),
                     row.get("window_label", ""), row.get("sample_size", ""),
                     "small sample" if row.get("small_sample") else "",
                     _metrics(row.get("metrics_json"))])
    return {"rows": rows, "note": "" if has_e else "no stored evaluations: every model is NOT evaluated"}


def _recent(reader: DenylistReader, table: str, wanted: Sequence[str], order_by: Sequence[str],
            limit: int = 50) -> Dict[str, Any]:
    if not reader.has(table):
        return {"columns": [], "rows": [], "note": f"no {table} table"}
    cols = reader.pick(table, wanted)
    if not cols:
        return {"columns": [], "rows": [], "note": f"{table}: none of the expected columns"}
    order = next((c for c in order_by if c in cols), None)
    sql = (f"SELECT {', '.join(cols)} FROM {table} WHERE {reader.keep(table)}"
           + (f" ORDER BY {order} DESC" if order else "") + f" LIMIT {int(limit)}")
    return {"columns": cols, "rows": [list(r) for r in reader.rows(sql)], "note": ""}


def db_signals(reader: DenylistReader) -> Dict[str, Any]:
    return _recent(reader, "signals", ("signal_id", "instrument_id", "direction", "status", "strength",
                                       "confidence", "expected_return", "expected_return_horizon_days",
                                       "source_information_cutoff"), ("source_information_cutoff",))


def db_predictions(reader: DenylistReader) -> Dict[str, Any]:
    return _recent(reader, "predictions", ("prediction_id", "model_qualified_id", "observation_id",
                                           "predicted_value", "predicted_class", "confidence", "is_abstention",
                                           "model_status", "information_cutoff", "predicted_at"),
                   ("predicted_at", "information_cutoff"))


def _owner_value(method: str, value: Any, fields: Optional[Tuple[str, ...]]) -> Any:
    if method == "_collect_price_history":                       # (history by name, prices by ticker)
        history, prices = value
        return {"cached_prices": {t: {k: v for k, v in (p or {}).items() if k in
                                      ("current_price", "daily_change_pct", "as_of", "points", "from_cache")}
                                  for t, p in (prices or {}).items()},
                "price_history_points": {n: len(h or []) for n, h in (history or {}).items()}}
    if fields is not None and isinstance(value, dict):
        return {k: value[k] for k in fields if k in value}
    return value


class _PreCheckedConnection:
    """
    The reader's connection for the public collectors, with `DenylistReader.rows`'s
    pre-check (B9 review F2): a query naming a protected table is refused before
    SQLite sees it. Everything else is the reader's own connection.
    """

    def __init__(self, reader: DenylistReader):
        self._reader = reader
        self._conn = reader.conn

    def execute(self, sql: str, params: Sequence = ()):
        if any(protected_name(name) for name in _NAMED_TABLE.findall(sql)):
            self._reader.denied += 1
            raise sqlite3.DatabaseError("not authorized: the query names a protected table")
        return self._conn.execute(sql, tuple(params))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


def owner_only_sections(reader: DenylistReader) -> List[Dict[str, Any]]:
    """
    The moved sections, one collector at a time. A read the reader stops, or any
    other failure of one collector, withholds that section only (B9 review F8).
    """
    generator = DashboardGenerator()
    conn = _PreCheckedConnection(reader)
    sections = []
    for title, method, fields in OWNER_ONLY_COLLECTORS:
        collector = getattr(generator, method)
        try:
            value = collector(conn, None) if method == "_collect_legacy" else collector(conn)
            sections.append({"title": title, "value": _owner_value(method, value, fields), "note": ""})
        except sqlite3.DatabaseError as exc:
            text = str(exc).lower()
            why = ("the database reader stopped a read" if "not authorized" in text or "readonly" in text
                   else "the database could not answer the collector's query")
            sections.append({"title": title, "value": {}, "note": f"withheld: {why} ({type(exc).__name__})"})
        except Exception as exc:  # noqa: BLE001 -- one collector fails; the other sections still show
            sections.append({"title": title, "value": {},
                             "note": f"withheld: the collector failed ({type(exc).__name__})"})
    return sections


def db_health(reader: DenylistReader) -> Dict[str, Any]:
    counts = []
    for table in CORE_TABLES:
        if reader.has(table):
            counts.append([table, reader.rows(f"SELECT COUNT(*) FROM {table} WHERE {reader.keep(table)}")[0][0]])
    latest = []
    for table, candidates in FRESHNESS:
        cols = reader.pick(table, candidates) if reader.has(table) else []
        if cols:
            value = reader.rows(f"SELECT MAX({cols[0]}) FROM {table} WHERE {reader.keep(table)}")[0][0]
            latest.append([f"{table}.{cols[0]}", value if value is not None else "none"])
    return {"counts": counts, "latest": latest}


# ---------------------------------------------------------------------------
# Build, render, write
# ---------------------------------------------------------------------------

def _plain_cell(value: Any) -> bool:
    if value is None or isinstance(value, (bool, int, float)):
        return True
    return isinstance(value, str) and len(value) <= 80 and "\n" not in value and "<" not in value


def _plain_rows(rows: Any) -> bool:
    return isinstance(rows, list) and all(isinstance(r, list) and all(_plain_cell(c) for c in r) for r in rows)


def research_section(path: Optional[str]) -> Dict[str, Any]:
    """M10A A11: the local research section (a JSON file of counts); invalid -> withheld, never rendered."""
    if not path or not os.path.isfile(path):
        return {"available": False, "note": NA}
    if os.path.getsize(path) > RESEARCH_SECTION_MAX_BYTES:
        return {"available": False, "note": "withheld: the research section file is too large"}
    try:
        with open(path, encoding="utf-8") as handle:
            section = json.load(handle)
    except (OSError, ValueError):
        return {"available": False, "note": "withheld: the research section file is unreadable"}
    if not isinstance(section, dict) or section.get("version") != RESEARCH_SECTION_VERSION:
        return {"available": False, "note": "withheld: not a research-owner-section-v1 file"}
    out: Dict[str, Any] = {"available": True, "label": section.get("label"), "generated_at": section.get("generated_at")}
    for key in ("backfill", "runs", "tables", "quality"):
        if not _plain_rows(section.get(key)):
            return {"available": False, "note": f"withheld: the research section '{key}' is not plain counts"}
        out[key] = section[key]
    gate = section.get("gate")
    if not isinstance(gate, dict) or not all(_plain_cell(v) for k, v in gate.items() if k != "types") \
            or not _plain_rows(gate.get("types", [])):
        return {"available": False, "note": "withheld: the research section 'gate' is not plain values"}
    if not (_plain_cell(out["label"]) and _plain_cell(out["generated_at"])):
        return {"available": False, "note": "withheld: the research section header is not plain"}
    out["gate"] = gate
    return out


def render_research(section: Dict[str, Any]) -> str:
    if not section.get("available"):
        return f"<p class=muted>{_cell(section.get('note', NA))}</p>"
    gate = section["gate"]
    if gate.get("available"):
        kill = " &mdash; <span class=bad>E12 kill rule applies</span>" if gate.get("kill_rule_applies") else ""
        verdict = (f"<p>Latest Stage B gate verdict: <b>{_cell(gate.get('label'))}</b>{kill}</p>"
                   + _table(["Event type", "Verdict"], gate.get("types", []), "no types"))
    else:
        verdict = "<p class=muted>No Stage B gate verdict yet (M10B).</p>"
    return "".join([
        f"<p class=muted>{_cell(section.get('label'))}; generated {_cell(section.get('generated_at'))}.</p>",
        _table(["Backfill source", "Scopes done", "Scopes not done"], section["backfill"], "no backfill yet"),
        _table(["Run event", "Count"], section["runs"], "no runs"),
        _table(["Quality headline", "Count"], section["quality"], "no v2 quality counts"),
        verdict,
        _table(["Table", "Rows"], section["tables"], "no tables"),
    ])


def collect(db: Optional[str], ledger: Optional[str], summaries: Optional[str], progress: Optional[str],
            now: datetime, research: Optional[str] = None) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "status": run_summaries(summaries, now),
        "ledger": ledger_chain(ledger),
        "health_summary": summary_health(summaries),
        "progress": research_progress(progress),
        "research": research_section(research),
    }
    if db:
        reader = DenylistReader(db)                     # ProtectedPathError on a protected / missing path
        try:
            data["health_db"] = db_health(reader)
            data["models"] = db_models(reader)
            data["signals"] = db_signals(reader)
            data["predictions"] = db_predictions(reader)
            data["owner_only"] = owner_only_sections(reader)
            data["reader"] = {"version": READER_VERSION, "denied": reader.denied}
        finally:
            reader.close()
    else:
        for key in ("health_db", "models", "signals", "predictions"):
            data[key] = {"rows": [], "note": NA}
        data["owner_only"] = []
        data["reader"] = {"version": READER_VERSION, "denied": 0}
    return data


def _cell(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _table(columns: Sequence[str], rows: Sequence[Sequence[Any]], empty: str) -> str:
    if not rows:
        return f"<p class=muted>{_cell(empty)}</p>"
    head = "".join(f"<th>{_cell(c)}</th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{_cell(v)}</td>" for v in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _short(value: Any, limit: int = 240) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "..."


def _is_records(value: Any) -> bool:
    """A dict of flat dicts (e.g. ratings by company): shown as one table, one row per entry."""
    return (isinstance(value, dict) and bool(value) and all(isinstance(v, dict) for v in value.values())
            and not any(isinstance(x, dict) for v in value.values() for x in v.values()))


def _value_table(value: Any, empty: str) -> str:
    if isinstance(value, list):
        rows = [list(r) if isinstance(r, (list, tuple)) else [r] for r in value[:MAX_OWNER_ROWS]]
        width = max((len(r) for r in rows), default=0)
        rows = [[_short(v) if isinstance(v, (list, dict)) else v for v in r] for r in rows]
        more = f" (first {MAX_OWNER_ROWS} of {len(value)})" if len(value) > MAX_OWNER_ROWS else ""
        return _table([f"col {i + 1}" for i in range(width)], rows, empty) + (
            f"<p class=muted>{_cell(more)}</p>" if more else "")
    if _is_records(value):
        keys = sorted({k for v in value.values() for k in v})[:8]       # one row per entry, e.g. ratings
        rows = [[name] + [_short(entry.get(k)) if isinstance(entry.get(k), (list, dict)) else entry.get(k)
                          for k in keys] for name, entry in list(value.items())[:MAX_OWNER_ROWS]]
        more = f" (first {MAX_OWNER_ROWS} of {len(value)})" if len(value) > MAX_OWNER_ROWS else ""
        return _table(["Key"] + keys, rows, empty) + (f"<p class=muted>{_cell(more)}</p>" if more else "")
    if isinstance(value, dict):
        items = list(value.items())
        return _table(["Key", "Value"], [[k, _short(v)] for k, v in items[:MAX_OWNER_ROWS]], empty)
    return _table(["Value"], [[_short(value)]], empty)


def render_owner_only(sections: List[Dict[str, Any]]) -> str:
    if not sections:
        return f"<p class=muted>{_cell(NA)}</p>"
    parts = []
    for section in sections:
        parts.append(f"<h3>{_cell(section['title'])}</h3>")
        if section.get("note"):
            parts.append(f"<p class=muted>{_cell(section['note'])}</p>")
            continue
        value = section.get("value")
        if value in ({}, [], None):                                 # B9 review F8: never a bare heading
            parts.append(f"<p class=muted>{_cell('not available in this database')}</p>")
            continue
        if not isinstance(value, dict) or _is_records(value):
            parts.append(_value_table(value, "empty"))
            continue
        scalars = [[k, v] for k, v in value.items() if not isinstance(v, (list, dict))]
        if scalars:
            parts.append(_table(["Field", "Value"], scalars, ""))
        for key, sub in value.items():
            if isinstance(sub, (list, dict)):
                parts.append(f"<p class=muted>{_cell(key)}</p>")
                parts.append(_value_table(sub, "empty"))
    return "".join(parts)


def render(data: Dict[str, Any], withheld: Dict[str, int], now: datetime) -> str:
    st, lg, hs, hd = data["status"], data["ledger"], data["health_summary"], data["health_db"]
    models, signals, predictions, progress = data["models"], data["signals"], data["predictions"], data["progress"]
    stale = [row for row in st["staleness"] if row and row[-1] == "STALE"]
    parts = [
        "<!DOCTYPE html><html lang=en><head><meta charset=utf-8>",
        "<meta name=robots content='noindex,nofollow'><title>Quanonic owner view (local)</title>",
        "<style>body{font:14px/1.45 system-ui,sans-serif;margin:24px;color:#1b1f24;max-width:1200px}"
        "h1{font-size:20px}h2{font-size:16px;margin-top:28px;border-bottom:1px solid #ccd;padding-bottom:4px}"
        "table{border-collapse:collapse;margin:6px 0;font-size:12.5px}td,th{border:1px solid #d5d9e0;"
        "padding:3px 7px;text-align:left;vertical-align:top}th{background:#f1f3f6}.muted{color:#667}"
        ".banner{background:#fff4d6;border:1px solid #e0c36b;padding:8px 12px}"
        ".bad{color:#a40000;font-weight:600}</style></head><body>",
        "<h1>Quanonic &mdash; owner view (local file, never published)</h1>",
        f"<p class=muted>Generated {_cell(now.strftime('%Y-%m-%d %H:%M UTC'))} by {VIEW_VERSION}; "
        f"protection rule {_cell(pc.PROTECTED_CONTENT_VERSION)}; database reader "
        f"{_cell(data['reader']['version'])} (denied operations: {_cell(data['reader']['denied'])}); "
        f"items withheld by the exposure rule: {_cell(sum(withheld.values()))}.</p>",
        "<p class=banner>Every model is EXPERIMENTAL unless its verdict says it beats the naive baselines and was "
        "promoted. Protected D20 content is never shown here.</p>",
        "<h2>1. System status</h2>",
        f"<p>{'<span class=bad>STALE: ' + _cell(', '.join(r[0] for r in stale)) + '</span>' if stale else 'No stale workflow in the saved summaries.'}"
        f" <span class=muted>({_cell(st['note'])})</span></p>",
        _table(["Workflow", "Last successful run", "Age (hours)", "Expected within (hours)", "State"],
               st["staleness"], "no saved run summaries"),
        _table(["Summary file", "Workflow", "Run type", "UTC end", "Job status", "Stages", "Not successful"],
               st["runs"], "no saved run summaries"),
        "<h2>2. Publication ledger chain</h2>",
        f"<p>{_cell(lg['status'])}</p>",
        _table(["Seq", "Type", "Recorded", "Asset / stage", "Digest prefix", "Parent prefix", "Run",
                "Entry hash prefix"], lg["rows"], "no ledger entries"),
        "<h2>3. Data health</h2>",
        f"<p class=muted>From the latest saved data-health report: {_cell(hs.get('note') or 'ok')}</p>",
        _table(["Check", "Value"], hs["rows"], "no data-health report"),
        "<p class=muted>From the database copy (protected rows excluded):</p>",
        _table(["Table", "Rows"], hd.get("counts", []), hd.get("note", "no database")),
        _table(["Latest timestamp", "Value"], hd.get("latest", []), ""),
        "<h2>4. Model verdicts (EXPERIMENTAL labels, baseline comparison)</h2>",
        f"<p class=muted>{_cell(models.get('note', ''))}</p>",
        _table(["Model", "Label", "Status", "Trained", "Verdict vs naive baselines", "Window", "Sample", "",
                "Stored metrics"], models["rows"], models.get("note") or "no models"),
        "<h2>5. Signals and predictions (owner-only detail)</h2>",
        _table(signals.get("columns", []), signals["rows"], signals.get("note") or "no signals"),
        _table(predictions.get("columns", []), predictions["rows"], predictions.get("note") or "no predictions"),
        "<h2>6. Research progress (M09&ndash;M13)</h2>",
        "<p class=muted>From docs/quanonic/RESEARCH_PROGRESS.md.</p>",
        _table(progress.get("columns", ["Stage"]), progress["rows"], progress.get("note") or "no stages"),
        "<h2>7. Moved from the public page (owner-only: P6, P8, P10, P11)</h2>",
        "<p class=muted>The public dashboard carries counts, aggregates and evaluation cohorts only. These "
        "sections are shown here instead, with the original names (P9 applies to the public page only).</p>",
        render_owner_only(data.get("owner_only", [])),
        "<h2>8. Research (local)</h2>",
        "<p class=muted>Backfill status, quality headline counts and Stage B gate verdicts (M10A; counts only; "
        "local file, never published).</p>",
        render_research(data.get("research") or {"available": False, "note": NA}),
        "</body></html>\n",
    ]
    return "".join(parts)


def write_view(page: str, out_dir: str) -> int:
    """Final fail-closed scan, then an atomic write. Returns the exit code."""
    hits = pe.never_hits(page)
    if hits:
        print(f"REFUSED: NEVER-class content in the rendered page ({', '.join(sorted(set(hits)))}); "
              "nothing written.", file=sys.stderr)
        return EXIT_NEVER
    os.makedirs(out_dir, exist_ok=True)
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=out_dir,
                                         prefix=".owner_view.", suffix=".tmp", delete=False)
    try:
        with handle:
            handle.write(page)
        os.replace(handle.name, os.path.join(out_dir, OUTPUT_NAME))
    finally:
        if os.path.exists(handle.name):
            os.remove(handle.name)
    return EXIT_OK


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build the local owner view (never published).")
    parser.add_argument("--out", default=DEFAULT_OUT, help="output folder (outside every git working tree)")
    parser.add_argument("--db", help="a disposable copy of the database (read-only, denylist reader)")
    parser.add_argument("--ledger", help="a local copy of ledger/db-publications.jsonl")
    parser.add_argument("--summaries", help="folder of saved run summaries / data-health reports")
    parser.add_argument("--progress", default=DEFAULT_PROGRESS, help="RESEARCH_PROGRESS.md")
    parser.add_argument("--research-section", default=None,
                        help="the local research section JSON (default: <out>/research_owner_section.json)")
    parser.add_argument("--now", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        out_dir = check_output_dir(args.out)                  # before anything is read
    except OutputRefused as exc:
        print(f"REFUSED: {exc}; choose a folder outside every git working tree "
              "(default: <home>/Documents/marketlens/_owner_view).", file=sys.stderr)
        return EXIT_REFUSED
    now = _utc(args.now) if args.now else datetime.now(timezone.utc)
    try:
        research = args.research_section or os.path.join(out_dir, RESEARCH_SECTION_FILE)
        data = collect(args.db, args.ledger, args.summaries, args.progress, now, research)
    except ProtectedPathError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except sqlite3.DatabaseError as exc:
        print(f"REFUSED: the database reader stopped a query ({type(exc).__name__}); nothing written.",
              file=sys.stderr)
        return EXIT_REFUSED
    clean, withheld = pe.sanitize_public_payload(data)
    code = write_view(render(clean, withheld, now), out_dir)
    if code == EXIT_OK:
        print(f"WROTE {OUTPUT_NAME} ({VIEW_VERSION}); items withheld: {sum(withheld.values())}; "
              f"denied reads: {data['reader']['denied']}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
