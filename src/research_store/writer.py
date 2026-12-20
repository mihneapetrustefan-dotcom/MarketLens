"""
src/research_store/writer.py
----------------------------
The ONLY writer of the research store's `rs_*` tables (M09, A1.3; declared in
`src/data_access/table_owners.py`).

* Append-only: every write is `INSERT OR IGNORE` (the schema's triggers abort any
  UPDATE or DELETE). Re-ingesting the same fact is a no-op (same `fact_hash`); a
  changed fact (a revised bar, an edited headline) is a new row with its own
  `knowable_at`.
* `knowable_at` is derived here, by documented rules, never taken on trust:
  SEC -> the acceptance datetime; news -> `max(created_at, updated_at)` (the text we
  store is the latest version, which was not knowable before `updated_at`); bars ->
  the session close plus the documented vendor lag (`rs_vendor_lags`); corporate
  actions -> the ex-date session open (`ex-date-open-v1`, conservative).
* The store must be a research store: an existing non-empty file without the marker
  is refused (byte scan, never opened as a database), and the location guard refuses
  git working trees and protected paths.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
import sqlite3
import uuid
from datetime import timedelta
from typing import Iterable, Optional

from src.research_store import location
from src.research_store.schema import (MARKER_KEY, MARKER_VALUE, SCHEMA_VERSION, VENDOR_LAG_VERSION,
                                       VENDOR_LAGS, ddl_statements)
from src.research_store.timeutil import (ResearchCalendar, end_of_day_utc, is_store_time, now_utc,
                                         parse_date, regular_open_utc, utc_iso)

CORPORATE_ACTION_KNOWABLE_BASIS = "ex-date-open-v1"
AMENDMENT_LINK_RULE = "same-cik-same-period-v1"


class ResearchStoreError(RuntimeError):
    """A research-store write was refused (the message names the rule, never a value)."""


def canonical_hash(table: str, fields: dict) -> str:
    body = json.dumps({"table": table, "fields": fields}, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, default=str)
    return hashlib.sha256(body.encode("ascii")).hexdigest()


def _json(value) -> str:
    return json.dumps(value if value is not None else {}, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True)


def _require_time(name: str, value: str) -> str:
    if not is_store_time(value):
        raise ResearchStoreError(f"{name} must be research-store UTC text (YYYY-MM-DDTHH:MM:SSZ)")
    return value


def _optional_date(name: str, value) -> Optional[str]:
    if value in (None, ""):
        return None
    parse_date(value)  # raises TimeFormatError on a bad value (value not echoed)
    return value


class ResearchStoreWriter:
    """Append-only, idempotent writes to one research store."""

    def __init__(self, path, *, calendar: Optional[ResearchCalendar] = None):
        self.path = location.guard_store_path(path, purpose="write")
        if self.path.exists() and self.path.stat().st_size > 0 \
                and not location.carries_research_store_marker(self.path):
            raise ResearchStoreError("refused: an existing file that is not a research store")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.calendar = calendar or ResearchCalendar()
        self.conn = sqlite3.connect(str(self.path))
        self.conn.execute("PRAGMA journal_mode=DELETE")
        self._lags = {}
        self.ensure_schema()

    # ------------------------------------------------------------------ lifecycle
    def ensure_schema(self) -> None:
        with self.conn:
            for statement in ddl_statements():
                self.conn.execute(statement)
            stamp = now_utc()
            for key, value in ((MARKER_KEY, MARKER_VALUE), ("schema_version", SCHEMA_VERSION),
                               ("created_at", stamp)):
                self.conn.execute("INSERT OR IGNORE INTO rs_store_meta (key, value, written_at) "
                                  "VALUES (?, ?, ?)", (key, value, stamp))
            for source, dataset, lag, basis in VENDOR_LAGS:
                self.conn.execute(
                    "INSERT OR IGNORE INTO rs_vendor_lags (version, source, dataset, lag_seconds, basis, "
                    "recorded_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (VENDOR_LAG_VERSION, source, dataset, lag, basis, stamp))
        self.migrate_v2()
        self.migrate_v3()
        for source, dataset, lag in self.conn.execute(
                "SELECT source, dataset, lag_seconds FROM rs_vendor_lags WHERE version = ?",
                (VENDOR_LAG_VERSION,)):
            self._lags[(source, dataset)] = lag

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextlib.contextmanager
    def unit(self):
        """M10A3: one unit of work (an 8-K accession with its items, a cover filing with its class rows) is written
        whole or not at all. A savepoint inside the open transaction (no commit: the next checkpoint commits it as
        before); an exception or Ctrl+C in the middle rolls the unit back, so a resumed run never skips a unit whose
        "done" row exists without the rest of its rows."""
        if not self.conn.in_transaction:
            self.conn.execute("BEGIN")
        self.conn.execute("SAVEPOINT rs_unit")
        try:
            yield self
        except BaseException:
            self.conn.execute("ROLLBACK TO SAVEPOINT rs_unit")
            self.conn.execute("RELEASE SAVEPOINT rs_unit")
            raise
        self.conn.execute("RELEASE SAVEPOINT rs_unit")

    def _insert(self, sql: str, params: tuple) -> bool:
        before = self.conn.total_changes
        self.conn.execute(sql, params)
        return self.conn.total_changes > before

    # ------------------------------------------------------------------ securities
    def add_security(self, *, source: str, security_key: str, security_type: str, type_basis: str,
                     fetched_at: str, knowable_at: str, cik=None, symbol=None, name=None, exchange=None,
                     status=None, listed_on=None, delisted_on=None, attributes=None, run_id=None) -> bool:
        _require_time("fetched_at", fetched_at)
        _require_time("knowable_at", knowable_at)
        listed_on = _optional_date("listed_on", listed_on)
        delisted_on = _optional_date("delisted_on", delisted_on)
        attrs = _json(attributes)
        fields = dict(source=source, security_key=security_key, cik=cik, symbol=symbol, name=name,
                      security_type=security_type, type_basis=type_basis, exchange=exchange, status=status,
                      listed_on=listed_on, delisted_on=delisted_on, attributes=attrs)
        return self._insert(
            "INSERT OR IGNORE INTO rs_securities (security_key, cik, symbol, name, security_type, type_basis, "
            "exchange, status, listed_on, delisted_on, attributes, fact_hash, source, fetched_at, knowable_at, "
            "run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (security_key, cik, symbol, name, security_type, type_basis, exchange, status, listed_on,
             delisted_on, attrs, canonical_hash("rs_securities", fields), source, fetched_at, knowable_at,
             run_id))

    def add_symbol_interval(self, *, source: str, symbol: str, security_key: str, basis: str,
                            fetched_at: str, knowable_at: str, cik=None, vendor_id=None, valid_from=None,
                            valid_to=None, run_id=None) -> bool:
        _require_time("fetched_at", fetched_at)
        _require_time("knowable_at", knowable_at)
        valid_from = _optional_date("valid_from", valid_from)
        valid_to = _optional_date("valid_to", valid_to)
        fields = dict(source=source, symbol=symbol, security_key=security_key, cik=cik, vendor_id=vendor_id,
                      valid_from=valid_from, valid_to=valid_to, basis=basis)
        return self._insert(
            "INSERT OR IGNORE INTO rs_symbol_history (symbol, security_key, cik, vendor_id, valid_from, "
            "valid_to, basis, fact_hash, source, fetched_at, knowable_at, run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (symbol, security_key, cik, vendor_id, valid_from, valid_to, basis,
             canonical_hash("rs_symbol_history", fields), source, fetched_at, knowable_at, run_id))

    # ------------------------------------------------------------------ bars
    def bar_knowable_at(self, source: str, session_date: str) -> str:
        lag = self._lags.get((source, "bars-daily"))
        if lag is None:
            raise ResearchStoreError("no documented vendor lag for this bar source")
        day = parse_date(session_date)
        if self.calendar.is_session(day):
            base = self.calendar.close_utc(day)
        else:  # stored, and counted by the quality report as a bar on a non-session day
            base = end_of_day_utc(day)
        return utc_iso(base + timedelta(seconds=lag))

    def add_bars(self, *, source: str, feed: str, bars: Iterable[dict], fetched_at: str, vintage: str,
                 run_id=None) -> dict:
        """Raw daily bars (adjustment=raw only). Returns counts: inserted, duplicate, revisions."""
        _require_time("fetched_at", fetched_at)
        parse_date(vintage)
        counts = {"inserted": 0, "duplicate": 0, "revisions": 0}
        for bar in bars:
            session_date = bar["session_date"]
            fields = dict(source=source, feed=feed, symbol=bar["symbol"], session_date=session_date,
                          open=bar["open"], high=bar["high"], low=bar["low"], close=bar["close"],
                          volume=bar["volume"], trade_count=bar.get("trade_count"), vwap=bar.get("vwap"))
            fact_hash = canonical_hash("rs_bars_daily", fields)
            knowable_at = self.bar_knowable_at(source, session_date)
            # A first observation is knowable by the documented rule (session close + lag). A
            # REVISION (other values for a session already stored) was only observed at fetch
            # time, so it is never knowable before `fetched_at`.
            is_new = not self.conn.execute("SELECT 1 FROM rs_bars_daily WHERE fact_hash = ?", (fact_hash,)).fetchone()
            if is_new and self.conn.execute(
                        "SELECT 1 FROM rs_bars_daily WHERE source = ? AND feed = ? AND symbol = ? AND session_date = ? "
                        "LIMIT 1", (source, feed, bar["symbol"], session_date)).fetchone():
                knowable_at = max(knowable_at, fetched_at)
                counts["revisions"] += 1
            inserted = self._insert(
                "INSERT OR IGNORE INTO rs_bars_daily (symbol, security_key, session_date, open, high, low, "
                "close, volume, trade_count, vwap, feed, adjustment, vintage, fact_hash, source, fetched_at, "
                "knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'raw', ?, ?, ?, ?, ?, ?)",
                (bar["symbol"], bar.get("security_key"), session_date, bar["open"], bar["high"], bar["low"],
                 bar["close"], bar["volume"], bar.get("trade_count"), bar.get("vwap"), feed, vintage,
                 fact_hash, source, fetched_at, knowable_at, run_id))
            counts["inserted" if inserted else "duplicate"] += 1
        return counts

    # ------------------------------------------------------------------ corporate actions
    def add_corporate_action(self, *, source: str, action_type: str, symbol: str, ex_date: str,
                             fetched_at: str, record_date=None, payable_date=None, process_date=None,
                             old_rate=None, new_rate=None, cash_amount=None, vendor_action_id=None,
                             security_key=None, run_id=None) -> bool:
        _require_time("fetched_at", fetched_at)
        parse_date(ex_date)
        record_date = _optional_date("record_date", record_date)
        payable_date = _optional_date("payable_date", payable_date)
        process_date = _optional_date("process_date", process_date)
        knowable_at = utc_iso(regular_open_utc(parse_date(ex_date)))
        fields = dict(source=source, action_type=action_type, symbol=symbol, ex_date=ex_date,
                      record_date=record_date, payable_date=payable_date, process_date=process_date,
                      old_rate=old_rate, new_rate=new_rate, cash_amount=cash_amount,
                      vendor_action_id=vendor_action_id)
        return self._insert(
            "INSERT OR IGNORE INTO rs_corporate_actions (action_type, symbol, security_key, ex_date, record_date, "
            "payable_date, process_date, old_rate, new_rate, cash_amount, vendor_action_id, knowable_basis, "
            "fact_hash, source, fetched_at, knowable_at, run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (action_type, symbol, security_key, ex_date, record_date, payable_date, process_date, old_rate,
             new_rate, cash_amount, vendor_action_id, CORPORATE_ACTION_KNOWABLE_BASIS,
             canonical_hash("rs_corporate_actions", fields), source, fetched_at, knowable_at, run_id))

    # ------------------------------------------------------------------ SEC
    def _amendment_link(self, cik: str, period_of_report, acceptance: str):
        if not period_of_report:
            return None, "unresolved:no-period-of-report"
        rows = self.conn.execute(
            "SELECT DISTINCT accession FROM rs_filings_8k WHERE cik = ? AND form = '8-K' "
            "AND period_of_report = ? AND acceptance_datetime <= ?",
            (cik, period_of_report, acceptance)).fetchall()
        if len(rows) == 1:
            return rows[0][0], f"linked:{AMENDMENT_LINK_RULE}"
        if not rows:
            return None, "unresolved:no-original-in-store"
        return None, "unresolved:ambiguous"

    def has_filing(self, accession: str) -> bool:
        return self.conn.execute("SELECT 1 FROM rs_filings_8k WHERE accession = ? LIMIT 1",
                                 (accession,)).fetchone() is not None

    def add_filing_8k(self, *, accession: str, cik: str, form: str, filed_date: str, acceptance_datetime: str,
                      fetched_at: str, company_name=None, period_of_report=None, run_id=None,
                      source: str = "sec-edgar") -> bool:
        _require_time("acceptance_datetime", acceptance_datetime)
        _require_time("fetched_at", fetched_at)
        parse_date(filed_date)
        period_of_report = _optional_date("period_of_report", period_of_report)
        if form not in ("8-K", "8-K/A"):
            raise ResearchStoreError("only 8-K and 8-K/A filings are stored")
        if form == "8-K/A":
            amends, link = self._amendment_link(cik, period_of_report, acceptance_datetime)
        else:
            amends, link = None, "not-an-amendment"
        fields = dict(source=source, accession=accession, cik=cik, company_name=company_name, form=form,
                      filed_date=filed_date, acceptance_datetime=acceptance_datetime,
                      period_of_report=period_of_report)
        return self._insert(
            "INSERT OR IGNORE INTO rs_filings_8k (accession, cik, company_name, form, filed_date, "
            "acceptance_datetime, period_of_report, amends_accession, amendment_link, fact_hash, source, "
            "fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (accession, cik, company_name, form, filed_date, acceptance_datetime, period_of_report, amends,
             link, canonical_hash("rs_filings_8k", fields), source, fetched_at, acceptance_datetime, run_id))

    def add_filing_items(self, *, accession: str, items: Iterable[tuple], map_version: str,
                         acceptance_datetime: str, fetched_at: str, run_id=None,
                         source: str = "sec-edgar") -> int:
        _require_time("acceptance_datetime", acceptance_datetime)
        _require_time("fetched_at", fetched_at)
        inserted = 0
        for item_code, event_type in items:
            fields = dict(source=source, accession=accession, item_code=item_code, event_type=event_type,
                          map_version=map_version)
            inserted += self._insert(
                "INSERT OR IGNORE INTO rs_filing_items (accession, item_code, event_type, map_version, "
                "fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (accession, item_code, event_type, map_version, canonical_hash("rs_filing_items", fields),
                 source, fetched_at, acceptance_datetime, run_id))
        return inserted

    def add_earnings_event(self, *, accession: str, cik: str, acceptance_datetime: str, local_date: str,
                           timing: str, reaction_session: str, rule_version: str, fetched_at: str,
                           run_id=None, source: str = "sec-edgar") -> bool:
        _require_time("acceptance_datetime", acceptance_datetime)
        _require_time("fetched_at", fetched_at)
        fields = dict(source=source, accession=accession, cik=cik, acceptance_datetime=acceptance_datetime,
                      local_date=local_date, timing=timing, reaction_session=reaction_session,
                      rule_version=rule_version)
        return self._insert(
            "INSERT OR IGNORE INTO rs_earnings_events (accession, cik, acceptance_datetime, local_date, timing, "
            "reaction_session, rule_version, fact_hash, source, fetched_at, knowable_at, run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (accession, cik, acceptance_datetime, local_date, timing, reaction_session, rule_version,
             canonical_hash("rs_earnings_events", fields), source, fetched_at, acceptance_datetime, run_id))

    # ------------------------------------------------------------------ news
    def add_headline(self, *, benzinga_id: str, headline: str, symbols, created_at: str, updated_at: str,
                     fetched_at: str, summary=None, author=None, url=None, news_source=None, run_id=None,
                     source: str = "alpaca-benzinga") -> bool:
        """A headline per D7 (no article body: there is no column for one)."""
        for name, value in (("created_at", created_at), ("updated_at", updated_at), ("fetched_at", fetched_at)):
            _require_time(name, value)
        knowable_at = max(created_at, updated_at)
        symbol_text = json.dumps(sorted({str(s) for s in (symbols or [])}), separators=(",", ":"))
        fields = dict(source=source, benzinga_id=str(benzinga_id), headline=headline, summary=summary,
                      author=author, url=url, symbols=symbol_text, created_at=created_at,
                      updated_at=updated_at, news_source=news_source)
        return self._insert(
            "INSERT OR IGNORE INTO rs_news_headlines (benzinga_id, headline, summary, author, url, symbols, "
            "created_at, updated_at, news_source, fact_hash, source, fetched_at, knowable_at, run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(benzinga_id), headline, summary, author, url, symbol_text, created_at, updated_at, news_source,
             canonical_hash("rs_news_headlines", fields), source, fetched_at, knowable_at, run_id))

    # ------------------------------------------------------------------ universe
    def add_universe_membership(self, *, as_of_date: str, security_key: str, rule_version: str, member: bool,
                                reason: str, inputs: dict, knowable_at: str, fetched_at: str, cik=None,
                                symbol=None, run_id=None, source: str = "derived") -> bool:
        parse_date(as_of_date)
        _require_time("knowable_at", knowable_at)
        _require_time("fetched_at", fetched_at)
        inputs_text = _json(inputs)
        fields = dict(source=source, as_of_date=as_of_date, security_key=security_key, cik=cik, symbol=symbol,
                      rule_version=rule_version, member=int(bool(member)), reason=reason, inputs=inputs_text)
        return self._insert(
            "INSERT OR IGNORE INTO rs_universe_membership (as_of_date, security_key, cik, symbol, rule_version, "
            "member, reason, inputs, fact_hash, source, fetched_at, knowable_at, run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (as_of_date, security_key, cik, symbol, rule_version, int(bool(member)), reason, inputs_text,
             canonical_hash("rs_universe_membership", fields), source, fetched_at, knowable_at, run_id))

    # ------------------------------------------------------------------ bookkeeping
    def start_run(self, source: str, parameters: Optional[dict] = None) -> str:
        run_id = uuid.uuid4().hex
        with self.conn:
            self.conn.execute(
                "INSERT INTO rs_ingestion_runs (run_id, event, at, source, parameters) VALUES (?, 'started', ?, ?, ?)",
                (run_id, now_utc(), source, _json(parameters)))
        return run_id

    def end_run(self, run_id: str, source: str, event: str, counts: Optional[dict] = None,
                detail: Optional[str] = None) -> None:
        if event not in ("finished", "stopped", "failed"):
            raise ResearchStoreError("a run ends as finished, stopped or failed")
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO rs_ingestion_runs (run_id, event, at, source, counts, detail) "
                "VALUES (?, ?, ?, ?, ?, ?)", (run_id, event, now_utc(), source, _json(counts), detail))

    def checkpoint(self, *, source: str, scope_key: str, state: str, run_id: str, cursor=None,
                   counts: Optional[dict] = None) -> None:
        """Record a checkpoint AND commit every fact written before it (one transaction)."""
        self.conn.execute(
            "INSERT INTO rs_ingestion_checkpoints (source, scope_key, state, cursor, counts, at, run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", (source, scope_key, state, cursor, _json(counts), now_utc(), run_id))
        self.conn.commit()

    def latest_checkpoint(self, source: str, scope_key: str):
        row = self.conn.execute(
            "SELECT state, cursor, counts, at FROM rs_ingestion_checkpoints WHERE source = ? AND scope_key = ? "
            "ORDER BY id DESC LIMIT 1", (source, scope_key)).fetchone()
        if not row:
            return None
        return {"state": row[0], "cursor": row[1], "counts": json.loads(row[2]), "at": row[3]}

    def unfinished_scopes(self, source_prefix: str) -> list:
        """Scopes of sources starting with `source_prefix` whose LATEST checkpoint is not `done`."""
        rows = self.conn.execute(
            "SELECT c.source, c.scope_key, c.state FROM rs_ingestion_checkpoints c JOIN ("
            "SELECT source, scope_key, MAX(id) AS id FROM rs_ingestion_checkpoints GROUP BY source, scope_key"
            ") last ON last.id = c.id WHERE c.source LIKE ? AND c.state != 'done' ORDER BY c.source, c.scope_key",
            (source_prefix.replace("%", "") + "%",)).fetchall()
        return [{"source": r[0], "scope_key": r[1], "state": r[2]} for r in rows]

    def add_quality_result(self, *, report_version: str, report_id: str, check_name: str, scope: str,
                           value, detail: Optional[dict] = None) -> bool:
        return self._insert(
            "INSERT OR IGNORE INTO rs_data_quality (report_version, report_id, check_name, scope, value, detail, at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (report_version, report_id, check_name, scope, value, _json(detail), now_utc()))

    # ================================================================== research-store-v2 (M10A)
    def migrate_v2(self) -> dict:
        """
        The additive, idempotent `research-store-v2` migration (schema_v2). Records the
        schema key, the holdout seal and the `bars-v1-unscoped` mark of the M09 bars.
        """
        from src.research_store import schema_v2 as v2
        from src.research_store.holdout import HOLDOUT_END, HOLDOUT_START, SEAL_VERSION
        stamp = now_utc()
        with self.conn:
            for statement in v2.ddl_statements_v2():
                self.conn.execute(statement)
            self.conn.execute("INSERT OR IGNORE INTO rs_store_meta (key, value, written_at) VALUES (?, ?, ?)",
                              (v2.SCHEMA_V2_KEY, v2.SCHEMA_V2_VERSION, stamp))
            self.conn.execute("INSERT OR IGNORE INTO rs_holdout_seal (seal_version, start_date, end_date, sealed_at) "
                              "VALUES (?, ?, ?, ?)",
                              (SEAL_VERSION, HOLDOUT_START.isoformat(), HOLDOUT_END.isoformat(), stamp))
            count, max_id = self.conn.execute("SELECT COUNT(*), MAX(id) FROM rs_bars_daily").fetchone()
            self.conn.execute("INSERT OR IGNORE INTO rs_bars_scope_marks (table_name, mark, rule_version, max_id, "
                              "row_count, marked_at) VALUES (?, ?, ?, ?, ?, ?)",
                              ("rs_bars_daily", v2.BARS_V1_SCOPE, v2.BARS_SCOPE_RULE, max_id, int(count), stamp))
        return {"schema": v2.SCHEMA_V2_VERSION, "v1_bars_marked_unscoped": int(count)}

    def migrate_v3(self) -> dict:
        """The additive, idempotent `research-store-v3` migration (M10A2, schema_v3): new tables only."""
        from src.research_store import schema_v3 as v3
        stamp = now_utc()
        with self.conn:
            for statement in v3.ddl_statements_v3():
                self.conn.execute(statement)
            self.conn.execute("INSERT OR IGNORE INTO rs_store_meta (key, value, written_at) VALUES (?, ?, ?)",
                              (v3.SCHEMA_V3_KEY, v3.SCHEMA_V3_VERSION, stamp))
        return {"schema": v3.SCHEMA_V3_VERSION}

    def _fact(self, sql: str, columns: dict, *, source: str, fetched_at: str, knowable_at: str,
              run_id=None, hash_fields: Optional[dict] = None) -> bool:
        """
        Insert one v2 fact row. `sql` is the literal INSERT OR IGNORE statement of the caller (kept
        literal so the one-writer-per-table scan sees it); its column list must be `columns` plus the
        five provenance columns, in order (checked). The fact hash covers `hash_fields` or `columns`.
        """
        _require_time("fetched_at", fetched_at)
        _require_time("knowable_at", knowable_at)
        match = re.match(r"^INSERT OR IGNORE INTO (rs_[a-z0-9_]+) \(([^)]*)\) VALUES", sql)
        names = [n.strip() for n in match.group(2).split(",")] if match else []
        if names != list(columns) + ["fact_hash", "source", "fetched_at", "knowable_at", "run_id"] \
                or sql.count("?") != len(names):
            raise ResearchStoreError("internal: a v2 insert does not match its columns")
        fields = dict(hash_fields if hash_fields is not None else columns)
        fields["source"] = source
        values = list(columns.values()) + [canonical_hash(match.group(1), fields), source, fetched_at, knowable_at,
                                           run_id]
        return self._insert(sql, tuple(values))

    # ------------------------------------------------------------------ SEC listing / filings / cover
    def add_listing_event(self, *, cik: str, accession: str, form: str, event_kind: str, role: str,
                          filed_date: str, effective_date: str, effective_rule: str, knowable_at: str,
                          knowable_basis: str, fetched_at: str, exchange=None, exchange_basis=None,
                          acceptance_datetime=None, company_name=None, run_id=None,
                          source: str = "sec-edgar") -> bool:
        parse_date(filed_date)
        parse_date(effective_date)
        if acceptance_datetime is not None:
            _require_time("acceptance_datetime", acceptance_datetime)
            if knowable_at < acceptance_datetime:
                raise ResearchStoreError("a listing event is never knowable before its acceptance")
        return self._fact(
                "INSERT OR IGNORE INTO rs_listing_events (cik, accession, form, event_kind, role, exchange, "
                "exchange_basis, filed_date, effective_date, effective_rule, acceptance_datetime, "
                "knowable_basis, company_name, fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, ?, "
                "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                dict(
            cik=cik, accession=accession, form=form, event_kind=event_kind, role=role, exchange=exchange,
            exchange_basis=exchange_basis, filed_date=filed_date, effective_date=effective_date,
            effective_rule=effective_rule, acceptance_datetime=acceptance_datetime, knowable_basis=knowable_basis,
            company_name=company_name), source=source, fetched_at=fetched_at, knowable_at=knowable_at,
            run_id=run_id)

    def add_filing_index_row(self, *, cik: str, accession: str, form: str, filed_date: str, knowable_at: str,
                             knowable_basis: str, fetched_at: str, report_date=None, acceptance_datetime=None,
                             primary_document=None, file_number=None, items=None, company_name=None, run_id=None,
                             source: str = "sec-edgar") -> bool:
        parse_date(filed_date)
        report_date = _optional_date("report_date", report_date)
        if acceptance_datetime is not None:
            _require_time("acceptance_datetime", acceptance_datetime)
        return self._fact(
                "INSERT OR IGNORE INTO rs_sec_filing_index (cik, accession, form, filed_date, report_date, "
                "acceptance_datetime, primary_document, file_number, items, knowable_basis, company_name, "
                "fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?, ?, ?)",
                dict(
            cik=cik, accession=accession, form=form, filed_date=filed_date, report_date=report_date,
            acceptance_datetime=acceptance_datetime, primary_document=primary_document, file_number=file_number,
            items=items, knowable_basis=knowable_basis, company_name=company_name),
            source=source, fetched_at=fetched_at, knowable_at=knowable_at, run_id=run_id)

    def has_filing_index_row(self, accession: str, source: str) -> bool:
        return self.conn.execute("SELECT 1 FROM rs_sec_filing_index WHERE accession = ? AND source = ? LIMIT 1",
                                 (accession, source)).fetchone() is not None

    def add_cover_fact(self, *, cik: str, accession: str, form: str, knowable_at: str, fetched_at: str,
                       parse_source: str, rule_version: str, class_title=None, trading_symbol=None,
                       exchange_name=None, exchange=None, run_id=None, source: str = "sec-edgar") -> bool:
        return self._fact(
                "INSERT OR IGNORE INTO rs_sec_cover_facts (cik, accession, form, class_title, trading_symbol, "
                "exchange_name, exchange, parse_source, rule_version, fact_hash, source, fetched_at, "
                "knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                dict(
            cik=cik, accession=accession, form=form, class_title=class_title, trading_symbol=trading_symbol,
            exchange_name=exchange_name, exchange=exchange, parse_source=parse_source, rule_version=rule_version),
            source=source, fetched_at=fetched_at, knowable_at=knowable_at, run_id=run_id)

    def has_cover_facts(self, accession: str) -> bool:
        return self.conn.execute("SELECT 1 FROM rs_sec_cover_facts WHERE accession = ? LIMIT 1",
                                 (accession,)).fetchone() is not None

    # ------------------------------------------------------------------ security master v2
    def add_security_master_row(self, row: dict, *, build_id: str, build_mode: str, build_cutoff: str,
                                fetched_at: str, run_id=None) -> bool:
        _require_time("build_cutoff", build_cutoff)
        columns = dict(build_id=build_id, build_mode=build_mode, build_cutoff=build_cutoff,
                       rule_version=row["rule_version"], security_id=row["security_id"], cik=row["cik"],
                       class_key=row["class_key"], listed_from=row.get("listed_from"), listed_to=row.get("listed_to"),
                       start_basis=row["start_basis"], end_basis=row.get("end_basis"), exchange=row.get("exchange"),
                       exchange_basis=row["exchange_basis"], security_type=row["security_type"],
                       type_basis=row["type_basis"], company_name=row.get("company_name"),
                       evidence=_json(row.get("evidence")))
        return self._fact(
                "INSERT OR IGNORE INTO rs_security_master_v2 (build_id, build_mode, build_cutoff, rule_version, "
                "security_id, cik, class_key, listed_from, listed_to, start_basis, end_basis, exchange, "
                "exchange_basis, security_type, type_basis, company_name, evidence, fact_hash, source, "
                "fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?, ?, ?)",
                columns, source="derived", fetched_at=fetched_at,
                          knowable_at=row["knowable_at"], run_id=run_id)

    def add_ticker_interval(self, row: dict, *, build_id: str, fetched_at: str, run_id=None) -> bool:
        columns = dict(build_id=build_id, security_id=row["security_id"], symbol=row["symbol"],
                       valid_from=row.get("valid_from"), valid_to=row.get("valid_to"), asof_date=row.get("asof_date"),
                       link_source=row["link_source"], confidence=row["confidence"],
                       rule_version=row["rule_version"], evidence=_json(row.get("evidence")))
        return self._fact(
                "INSERT OR IGNORE INTO rs_ticker_intervals_v2 (build_id, security_id, symbol, valid_from, "
                "valid_to, asof_date, link_source, confidence, rule_version, evidence, fact_hash, source, "
                "fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                columns, source="derived", fetched_at=fetched_at,
                          knowable_at=row["knowable_at"], run_id=run_id)

    # ------------------------------------------------------------------ vendor data v2
    def add_corporate_action_v2(self, *, action_type: str, symbol: str, effective_date: str, effective_field: str,
                                details: dict, knowable_basis: str, knowable_at: str, fetched_at: str,
                                vendor_action_id=None, other_symbol=None, security_id=None, process_date=None,
                                run_id=None, source: str = "alpaca") -> bool:
        parse_date(effective_date)
        process_date = _optional_date("process_date", process_date)
        return self._fact(
                "INSERT OR IGNORE INTO rs_corporate_actions_v2 (action_type, vendor_action_id, symbol, "
                "other_symbol, security_id, effective_date, effective_field, process_date, details, "
                "knowable_basis, fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, "
                "?, ?, ?, ?, ?, ?, ?, ?, ?)",
                dict(
            action_type=action_type, vendor_action_id=vendor_action_id, symbol=symbol, other_symbol=other_symbol,
            security_id=security_id, effective_date=effective_date, effective_field=effective_field,
            process_date=process_date, details=_json(details), knowable_basis=knowable_basis),
            source=source, fetched_at=fetched_at, knowable_at=knowable_at, run_id=run_id)

    def add_bars_v2(self, *, security_id: str, symbol: str, asof_date: str, feed: str, bars: Iterable[dict],
                    fetched_at: str, vintage: str, source: str = "alpaca", run_id=None) -> dict:
        """Raw daily bars scoped to one security by the vendor `asof` (scope `bars-v2-asof`)."""
        from src.research_store.schema_v2 import BARS_V2_SCOPE
        _require_time("fetched_at", fetched_at)
        parse_date(asof_date)
        parse_date(vintage)
        counts = {"inserted": 0, "duplicate": 0, "revisions": 0}
        for bar in bars:
            session_date = bar["session_date"]
            fields = dict(source=source, feed=feed, security_id=security_id, symbol=symbol, asof_date=asof_date,
                          session_date=session_date, open=bar["open"], high=bar["high"], low=bar["low"],
                          close=bar["close"], volume=bar["volume"], trade_count=bar.get("trade_count"),
                          vwap=bar.get("vwap"))
            fact_hash = canonical_hash("rs_bars_daily_v2", fields)
            knowable_at = self.bar_knowable_at(source, session_date)
            is_new = not self.conn.execute("SELECT 1 FROM rs_bars_daily_v2 WHERE fact_hash = ?",
                                           (fact_hash,)).fetchone()
            if is_new and self.conn.execute(
                    "SELECT 1 FROM rs_bars_daily_v2 WHERE source = ? AND feed = ? AND security_id = ? "
                    "AND session_date = ? LIMIT 1", (source, feed, security_id, session_date)).fetchone():
                knowable_at = max(knowable_at, fetched_at)
                counts["revisions"] += 1
            inserted = self._insert(
                "INSERT OR IGNORE INTO rs_bars_daily_v2 (security_id, symbol, asof_date, session_date, open, high, "
                "low, close, volume, trade_count, vwap, feed, adjustment, scope, vintage, fact_hash, source, "
                "fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'raw', ?, ?, ?, ?, ?, ?, ?)",
                (security_id, symbol, asof_date, session_date, bar["open"], bar["high"], bar["low"], bar["close"],
                 bar["volume"], bar.get("trade_count"), bar.get("vwap"), feed, BARS_V2_SCOPE, vintage, fact_hash,
                 source, fetched_at, knowable_at, run_id))
            counts["inserted" if inserted else "duplicate"] += 1
        return counts

    #: A minute bar is complete at its minute's end; knowable one further minute later (conservative).
    MINUTE_KNOWABLE_RULE = "minute-end-plus-60s-v1"

    def add_minute_bars(self, *, security_id: str, symbol: str, asof_date: str, feed: str, bars: Iterable[dict],
                        fetched_at: str, source: str = "alpaca", run_id=None) -> dict:
        from src.research_store.timeutil import parse_utc
        counts = {"inserted": 0, "duplicate": 0}
        for bar in bars:
            minute = _require_time("minute_utc", bar["minute_utc"])
            knowable_at = utc_iso(parse_utc(minute) + timedelta(seconds=120))
            inserted = self._fact(
                "INSERT OR IGNORE INTO rs_bars_minute (security_id, symbol, asof_date, session_date, minute_utc, "
                "open, high, low, close, volume, trade_count, vwap, feed, adjustment, fact_hash, source, "
                "fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?)",
                dict(
                security_id=security_id, symbol=symbol, asof_date=asof_date, session_date=bar["session_date"],
                minute_utc=minute, open=bar["open"], high=bar["high"], low=bar["low"], close=bar["close"],
                volume=bar["volume"], trade_count=bar.get("trade_count"), vwap=bar.get("vwap"), feed=feed,
                adjustment="raw"), source=source, fetched_at=fetched_at, knowable_at=knowable_at, run_id=run_id)
            counts["inserted" if inserted else "duplicate"] += 1
        return counts

    def add_bar_validation(self, *, security_id: str, symbol: str, check_name: str, outcome: str,
                           rule_version: str, asof_date=None, detail: Optional[dict] = None, run_id=None) -> bool:
        return self._insert(
            "INSERT INTO rs_bar_validation (security_id, symbol, asof_date, check_name, outcome, detail, "
            "rule_version, at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (security_id, symbol, asof_date, check_name, outcome, _json(detail), rule_version, now_utc(), run_id))

    # ------------------------------------------------------------------ E6 subtype documents
    def add_filing_document(self, *, accession: str, cik: str, item_code: str, rule_version: str, subtype: str,
                            fields: dict, matched_rules: list, knowable_at: str, fetched_at: str,
                            document_name=None, document_sha256=None, run_id=None,
                            source: str = "sec-edgar") -> bool:
        """Extracted subtype fields and the matched rule ids only: there is no column for document text."""
        return self._fact(
                "INSERT OR IGNORE INTO rs_filing_documents (accession, cik, item_code, document_name, "
                "rule_version, subtype, fields, matched_rules, document_sha256, fact_hash, source, fetched_at, "
                "knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                dict(
            accession=accession, cik=cik, item_code=item_code, document_name=document_name,
            rule_version=rule_version, subtype=subtype, fields=_json(fields),
            matched_rules=json.dumps(sorted(matched_rules), separators=(",", ":")),
            document_sha256=document_sha256), source=source, fetched_at=fetched_at, knowable_at=knowable_at,
            run_id=run_id)

    def has_filing_document(self, accession: str, item_code: str, rule_version: str) -> bool:
        return self.conn.execute("SELECT 1 FROM rs_filing_documents WHERE accession = ? AND item_code = ? "
                                 "AND rule_version = ? LIMIT 1", (accession, item_code, rule_version)).fetchone() \
            is not None

    # ------------------------------------------------------------------ universe-v2
    def add_universe_v2_member(self, *, as_of_date: str, security_id: str, rule_version: str, mode: str,
                               build_id: str, inputs: dict, knowable_at: str, fetched_at: str, cik=None,
                               symbol=None, run_id=None) -> bool:
        parse_date(as_of_date)
        columns = dict(as_of_date=as_of_date, security_id=security_id, rule_version=rule_version, mode=mode,
                       build_id=build_id, cik=cik, symbol=symbol, inputs=_json(inputs))
        return self._fact(
                "INSERT OR IGNORE INTO rs_universe_v2_members (as_of_date, security_id, rule_version, mode, "
                "build_id, cik, symbol, inputs, fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, "
                "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                columns, source="derived", fetched_at=fetched_at,
                          knowable_at=knowable_at, run_id=run_id)

    def add_universe_v2_count(self, *, as_of_date: str, rule_version: str, mode: str, build_id: str, reason: str,
                              count: int, knowable_at: str, fetched_at: str, run_id=None) -> bool:
        parse_date(as_of_date)
        columns = dict(as_of_date=as_of_date, rule_version=rule_version, mode=mode, build_id=build_id,
                       reason=reason, count=int(count))
        return self._fact(
                "INSERT OR IGNORE INTO rs_universe_v2_counts (as_of_date, rule_version, mode, build_id, reason, "
                "count, fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?)",
                columns, source="derived", fetched_at=fetched_at,
                          knowable_at=knowable_at, run_id=run_id)

    # ------------------------------------------------------------------ research-store-v3 (M10A2)
    def add_cover_fact_v2(self, *, cik: str, accession: str, form: str, filed_date: str, knowable_at: str,
                          fetched_at: str, row_kind: str, cover_state: str, parse_source: str,
                          acceptance_datetime=None, context_ref=None, class_member=None, alignment=None,
                          class_title_raw=None, class_12g_title_raw=None, symbol_raw=None, exchange_raw=None,
                          exchange=None, no_trading_symbol_flag=None, parser_version: str = "dei-cover-v2",
                          run_id=None, source: str = "sec-edgar") -> bool:
        """One `dei-cover-v2` row (raw values kept as read; the v3 master validates them)."""
        parse_date(filed_date)
        if acceptance_datetime is not None:
            _require_time("acceptance_datetime", acceptance_datetime)
            if knowable_at < acceptance_datetime:
                raise ResearchStoreError("a cover fact is never knowable before its acceptance")
        return self._fact(
                "INSERT OR IGNORE INTO rs_sec_cover_facts_v2 (cik, accession, form, filed_date, acceptance_datetime, "
                "row_kind, context_ref, class_member, alignment, class_title_raw, class_12g_title_raw, symbol_raw, "
                "exchange_raw, exchange, no_trading_symbol_flag, cover_state, parse_source, parser_version, "
                "fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                dict(
            cik=cik, accession=accession, form=form, filed_date=filed_date, acceptance_datetime=acceptance_datetime,
            row_kind=row_kind, context_ref=context_ref, class_member=class_member, alignment=alignment,
            class_title_raw=class_title_raw, class_12g_title_raw=class_12g_title_raw, symbol_raw=symbol_raw,
            exchange_raw=exchange_raw, exchange=exchange, no_trading_symbol_flag=no_trading_symbol_flag,
            cover_state=cover_state, parse_source=parse_source, parser_version=parser_version),
            source=source, fetched_at=fetched_at, knowable_at=knowable_at, run_id=run_id)

    def has_cover_facts_v2(self, accession: str) -> bool:
        return self.conn.execute("SELECT 1 FROM rs_sec_cover_facts_v2 WHERE accession = ? AND row_kind = 'filing' "
                                 "LIMIT 1", (accession,)).fetchone() is not None

    def add_security_master_v3_row(self, row: dict, *, build_id: str, family: str, build_cutoff: str,
                                   evidence_cutoff: str, fetched_at: str, run_id=None) -> bool:
        _require_time("build_cutoff", build_cutoff)
        _require_time("evidence_cutoff", evidence_cutoff)
        columns = dict(build_id=build_id, family=family, build_cutoff=build_cutoff, evidence_cutoff=evidence_cutoff,
                       rule_version=row["rule_version"], security_id=row["security_id"], cik=row["cik"],
                       class_key=row["class_key"], class_kind=row["class_kind"], segment_no=int(row["segment_no"]),
                       listed_from=row.get("listed_from"), listed_to=row.get("listed_to"),
                       open_basis=row["open_basis"], open_accession=row["open_accession"],
                       open_known_asof=row["open_known_asof"], status=row["status"],
                       close_rule=row.get("close_rule"), close_dating=row.get("close_dating"),
                       close_accession=row.get("close_accession"), close_known_asof=row.get("close_known_asof"),
                       company_name=row.get("company_name"), evidence=_json(row.get("evidence")))
        return self._fact(
                "INSERT OR IGNORE INTO rs_security_master_v3 (build_id, family, build_cutoff, evidence_cutoff, "
                "rule_version, security_id, cik, class_key, class_kind, segment_no, listed_from, listed_to, "
                "open_basis, open_accession, open_known_asof, status, close_rule, close_dating, close_accession, "
                "close_known_asof, company_name, evidence, fact_hash, source, fetched_at, knowable_at, run_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                columns, source="derived", fetched_at=fetched_at, knowable_at=row["knowable_at"], run_id=run_id)

    def add_listing_attribute_v3(self, row: dict, *, build_id: str, family: str, fetched_at: str,
                                 run_id=None) -> bool:
        columns = dict(build_id=build_id, family=family, security_id=row["security_id"], attribute=row["attribute"],
                       value=row["value"], valid_from=row.get("valid_from"), valid_to=row.get("valid_to"),
                       last_seen=row.get("last_seen"), evidence_accession=row["evidence_accession"],
                       rule_version=row["rule_version"])
        return self._fact(
                "INSERT OR IGNORE INTO rs_listing_attributes_v3 (build_id, family, security_id, attribute, value, "
                "valid_from, valid_to, last_seen, evidence_accession, rule_version, fact_hash, source, fetched_at, "
                "knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                columns, source="derived", fetched_at=fetched_at, knowable_at=row["knowable_at"], run_id=run_id)

    def add_bars_v3(self, *, security_id: str, symbol: str, asof_date: str, window_from: str, window_to: str,
                    window_rule: str, feed: str, bars: Iterable[dict], fetched_at: str, vintage: str,
                    source: str = "alpaca", run_id=None) -> dict:
        """Raw daily bars of ONE (segment, symbol run) series inside its `bars-window-v2` window. A bar outside
        the window is not stored (counted); it can never be attached to another segment."""
        from src.research_store.schema_v3 import BARS_V3_SCOPE
        _require_time("fetched_at", fetched_at)
        for name, value in (("asof_date", asof_date), ("window_from", window_from), ("window_to", window_to),
                            ("vintage", vintage)):
            parse_date(value)
        if window_from > window_to:
            raise ResearchStoreError("a bar window starts after it ends")
        counts = {"inserted": 0, "duplicate": 0, "revisions": 0, "outside_window": 0}
        for bar in bars:
            session_date = bar["session_date"]
            if not window_from <= session_date <= window_to:
                counts["outside_window"] += 1
                continue
            fields = dict(source=source, feed=feed, security_id=security_id, symbol=symbol, asof_date=asof_date,
                          window_from=window_from, window_to=window_to, session_date=session_date, open=bar["open"],
                          high=bar["high"], low=bar["low"], close=bar["close"], volume=bar["volume"],
                          trade_count=bar.get("trade_count"), vwap=bar.get("vwap"))
            fact_hash = canonical_hash("rs_bars_daily_v3", fields)
            knowable_at = self.bar_knowable_at(source, session_date)
            is_new = not self.conn.execute("SELECT 1 FROM rs_bars_daily_v3 WHERE fact_hash = ?",
                                           (fact_hash,)).fetchone()
            if is_new and self.conn.execute(
                    "SELECT 1 FROM rs_bars_daily_v3 WHERE source = ? AND feed = ? AND security_id = ? AND symbol = ? "
                    "AND session_date = ? LIMIT 1", (source, feed, security_id, symbol, session_date)).fetchone():
                knowable_at = max(knowable_at, fetched_at)
                counts["revisions"] += 1
            inserted = self._insert(
                "INSERT OR IGNORE INTO rs_bars_daily_v3 (security_id, symbol, asof_date, window_from, window_to, "
                "window_rule, session_date, open, high, low, close, volume, trade_count, vwap, feed, adjustment, "
                "scope, vintage, fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, "
                "?, ?, ?, ?, ?, ?, ?, ?, 'raw', ?, ?, ?, ?, ?, ?, ?)",
                (security_id, symbol, asof_date, window_from, window_to, window_rule, session_date, bar["open"],
                 bar["high"], bar["low"], bar["close"], bar["volume"], bar.get("trade_count"), bar.get("vwap"), feed,
                 BARS_V3_SCOPE, vintage, fact_hash, source, fetched_at, knowable_at, run_id))
            counts["inserted" if inserted else "duplicate"] += 1
        return counts

    def add_bar_validation_v2(self, *, build_id: str, security_id: str, rule_version: str, outcome: str,
                              reasons: dict, fetched_at: str, knowable_at: str, first_fail_session=None,
                              first_fail_reason=None, checked_through=None, run_id=None) -> bool:
        first_fail_session = _optional_date("first_fail_session", first_fail_session)
        checked_through = _optional_date("checked_through", checked_through)
        return self._fact(
                "INSERT OR IGNORE INTO rs_bar_validation_v2 (build_id, security_id, rule_version, outcome, "
                "first_fail_session, first_fail_reason, reasons, checked_through, fact_hash, source, fetched_at, "
                "knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                dict(build_id=build_id, security_id=security_id, rule_version=rule_version, outcome=outcome,
                     first_fail_session=first_fail_session, first_fail_reason=first_fail_reason,
                     reasons=_json(reasons), checked_through=checked_through),
                source="derived", fetched_at=fetched_at, knowable_at=knowable_at, run_id=run_id)

    def add_universe_v3_member(self, *, as_of_date: str, security_id: str, rule_version: str, family: str,
                               family_label: str, build_id: str, inputs: dict, knowable_at: str, fetched_at: str,
                               cik=None, class_key=None, symbol=None, exchange=None, run_id=None) -> bool:
        parse_date(as_of_date)
        return self._fact(
                "INSERT OR IGNORE INTO rs_universe_v3_members (as_of_date, security_id, rule_version, family, "
                "family_label, build_id, cik, class_key, symbol, exchange, inputs, fact_hash, source, fetched_at, "
                "knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                dict(as_of_date=as_of_date, security_id=security_id, rule_version=rule_version, family=family,
                     family_label=family_label, build_id=build_id, cik=cik, class_key=class_key, symbol=symbol,
                     exchange=exchange, inputs=_json(inputs)),
                source="derived", fetched_at=fetched_at, knowable_at=knowable_at, run_id=run_id)

    def add_universe_v3_count(self, *, as_of_date: str, rule_version: str, family: str, build_id: str, reason: str,
                              count: int, knowable_at: str, fetched_at: str, run_id=None) -> bool:
        parse_date(as_of_date)
        return self._fact(
                "INSERT OR IGNORE INTO rs_universe_v3_counts (as_of_date, rule_version, family, build_id, reason, "
                "count, fact_hash, source, fetched_at, knowable_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?)",
                dict(as_of_date=as_of_date, rule_version=rule_version, family=family, build_id=build_id,
                     reason=reason, count=int(count)),
                source="derived", fetched_at=fetched_at, knowable_at=knowable_at, run_id=run_id)

    # ------------------------------------------------------------------ pre-registration, variants, unseal
    def record_prereg(self, *, prereg_sha256: str, prereg_version: str, document_name: str) -> bool:
        """Record the pre-registration hash (M10B start). A second, different hash is a new version row."""
        if len(prereg_sha256) != 64:
            raise ResearchStoreError("a pre-registration hash is 64 hex characters")
        return self._insert("INSERT OR IGNORE INTO rs_prereg_registry (prereg_sha256, prereg_version, "
                            "document_name, recorded_at) VALUES (?, ?, ?, ?)",
                            (prereg_sha256.lower(), prereg_version, document_name, now_utc()))

    def register_variant(self, *, variant_key: str, prereg_sha256: str, engine: str, family: str,
                         hypothesis_id: str, spec: dict, run_kind: str) -> bool:
        """Count a variant (E10). Idempotent per `variant_key`: the same variant is counted once."""
        return self._insert("INSERT OR IGNORE INTO rs_variant_registry (variant_key, prereg_sha256, engine, family, "
                            "hypothesis_id, spec, run_kind, registered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (variant_key, prereg_sha256, engine, family, hypothesis_id, _json(spec), run_kind,
                             now_utc()))

    def record_unseal(self, *, prereg_sha256: str, acknowledgement: str, tool_version: str) -> None:
        """
        ONE unseal per pre-registration hash (UNIQUE): a second unseal for the same hash raises.
        Only `scripts/research_unseal_holdout.py` calls this, after its own checks.
        """
        from src.research_store.holdout import SEAL_VERSION
        if acknowledgement != "i-understand-this-is-one-time":
            raise ResearchStoreError("the unseal needs the one-time acknowledgement")
        if self.conn.execute("SELECT 1 FROM rs_unseal_log WHERE prereg_sha256 = ?",
                             (prereg_sha256.lower(),)).fetchone():
            raise ResearchStoreError("refused: the holdout was already unsealed for this pre-registration hash")
        with self.conn:
            self.conn.execute("INSERT INTO rs_unseal_log (seal_version, prereg_sha256, unsealed_at, acknowledgement, "
                              "tool_version) VALUES (?, ?, ?, ?, ?)",
                              (SEAL_VERSION, prereg_sha256.lower(), now_utc(), acknowledgement, tool_version))


def open_writer(path) -> ResearchStoreWriter:
    return ResearchStoreWriter(path)


__all__ = ["ResearchStoreWriter", "ResearchStoreError", "open_writer", "canonical_hash",
           "CORPORATE_ACTION_KNOWABLE_BASIS", "AMENDMENT_LINK_RULE"]
