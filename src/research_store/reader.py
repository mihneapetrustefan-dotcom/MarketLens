"""
src/research_store/reader.py
----------------------------
Read-only, point-in-time access to a research store (M09, A1.4-A1.5).

* The store is opened `mode=ro` and only if it carries the research-store marker
  (byte scan first, then the marker row), so this reader can never be pointed at a
  production database: protected paths are refused before anything is opened.
* `ResearchStoreReader.as_of(T)` returns a view whose every query filters
  `knowable_at <= T`; where a fact has several versions (a revised bar, an edited
  headline, a re-classified security) the view returns the latest version that was
  knowable at T, never a later one.
* Adjusted prices are DERIVED here from raw bars and the corporate actions knowable
  at T; they are never stored (A1.4).
"""

from __future__ import annotations

import json
import sqlite3
import urllib.parse
from datetime import datetime
from typing import Optional

from src.research_store import location
from src.research_store.holdout import HOLDOUT_END, HOLDOUT_START, SealedReadError
from src.research_store.schema import FACT_TABLES, TABLES, has_marker
from src.research_store.timeutil import is_store_time, utc_iso

SPLIT_TYPES = ("forward_split", "reverse_split", "unit_split")
DIVIDEND_TYPES = ("cash_dividend",)


def _day_after(day) -> str:
    from datetime import timedelta
    return (day + timedelta(days=1)).isoformat()


class ResearchStoreReadError(RuntimeError):
    """A research-store read was refused (the message names the rule, never a value)."""


def _as_store_time(moment) -> str:
    if isinstance(moment, datetime):
        return utc_iso(moment)
    if is_store_time(moment):
        return moment
    raise ResearchStoreReadError("as_of needs an aware datetime or research-store UTC text")


def _latest(rows, key_fields):
    """The latest version (max knowable_at, then id) per key."""
    best = {}
    for row in rows:
        key = tuple(row[k] for k in key_fields)
        current = best.get(key)
        if current is None or (row["knowable_at"], row["id"]) > (current["knowable_at"], current["id"]):
            best[key] = row
    return list(best.values())


class ResearchStoreReader:
    def __init__(self, path):
        self.path = location.guard_store_path(path, purpose="read")
        if not self.path.exists():
            raise ResearchStoreReadError("research store not found")
        if not location.carries_research_store_marker(self.path):
            raise ResearchStoreReadError("refused: the file is not a research store")
        uri = "file:" + urllib.parse.quote(str(self.path).replace("\\", "/")) + "?mode=ro"
        self.conn = sqlite3.connect(uri, uri=True)
        self.conn.row_factory = sqlite3.Row
        if not has_marker(self.conn):
            self.conn.close()
            raise ResearchStoreReadError("refused: the file is not a research store")

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def as_of(self, moment) -> "AsOfView":
        return AsOfView(self.conn, _as_store_time(moment))

    def counts(self) -> dict:
        """Row counts per table (the only thing an owner-view summary may show)."""
        out = {}
        for table in TABLES:
            out[table] = int(self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        return out

    def static_reference(self, table: str) -> list:
        """
        REFERENCE DATA, NOT POINT-IN-TIME: the latest version of every security or symbol
        interval regardless of `knowable_at`. Only `universe-v1` in its
        `static-reference` classification mode uses it, for time-invariant attributes
        (security type, listing exchange, symbol intervals); prices, volumes and SEC
        filings always go through `as_of`. Owner question O-M09-1 records this choice.
        """
        if table == "rs_securities":
            rows = [dict(r) for r in self.conn.execute("SELECT * FROM rs_securities ORDER BY id")]
            out = _latest(rows, ("security_key",))
            for row in out:
                row["attributes"] = json.loads(row["attributes"] or "{}")
            return sorted(out, key=lambda r: r["security_key"])
        if table == "rs_symbol_history":
            rows = [dict(r) for r in self.conn.execute("SELECT * FROM rs_symbol_history ORDER BY id")]
            return _latest(rows, ("symbol", "security_key", "valid_from"))
        raise ResearchStoreReadError("static reference covers rs_securities and rs_symbol_history only")

    def vendor_lags(self) -> list:
        return [dict(r) for r in self.conn.execute(
            "SELECT version, source, dataset, lag_seconds, basis FROM rs_vendor_lags ORDER BY version, source")]

    # ------------------------------------------------------------------ bookkeeping (counts only)
    def checkpoint_states(self) -> dict:
        """{source: {state: number of scopes}} by the LATEST checkpoint of every scope (progress view)."""
        out: dict = {}
        for row in self.conn.execute(
                "SELECT c.source, c.state FROM rs_ingestion_checkpoints c JOIN ("
                "SELECT source, scope_key, MAX(id) AS id FROM rs_ingestion_checkpoints GROUP BY source, scope_key"
                ") last ON last.id = c.id ORDER BY c.source"):
            out.setdefault(row[0], {}).setdefault(row[1], 0)
            out[row[0]][row[1]] += 1
        return out

    def run_events(self) -> dict:
        """{event: count} over rs_ingestion_runs (started / finished / stopped / failed)."""
        return {row[0]: int(row[1]) for row in self.conn.execute(
            "SELECT event, COUNT(*) FROM rs_ingestion_runs GROUP BY event ORDER BY event")}

    # ------------------------------------------------------------------ data-quality inputs (A6)
    # Whole-store REFERENCE reads for `quality.py` (research-data-quality-v1): aggregates and
    # streams of counts, dates and prices; never a headline, summary or other content text.
    _COVERAGE = {
        "rs_filings_8k": "SELECT substr(acceptance_datetime, 1, 4), COUNT(DISTINCT accession) FROM rs_filings_8k GROUP BY 1",
        "rs_filing_items": "SELECT substr(knowable_at, 1, 4), COUNT(*) FROM rs_filing_items GROUP BY 1",
        "rs_earnings_events": "SELECT substr(acceptance_datetime, 1, 4), COUNT(DISTINCT accession) "
                              "FROM rs_earnings_events GROUP BY 1",
        "rs_bars_daily": "SELECT substr(session_date, 1, 4), COUNT(DISTINCT symbol || '|' || session_date) "
                         "FROM rs_bars_daily GROUP BY 1",
        "rs_corporate_actions": "SELECT substr(ex_date, 1, 4), COUNT(*) FROM rs_corporate_actions GROUP BY 1",
        "rs_news_headlines": "SELECT substr(created_at, 1, 4), COUNT(DISTINCT benzinga_id) FROM rs_news_headlines "
                             "GROUP BY 1",
        "rs_universe_membership": "SELECT substr(as_of_date, 1, 4), COUNT(*) FROM rs_universe_membership "
                                  "WHERE member = 1 GROUP BY 1",
    }
    _DUPLICATES = {
        "bars_revised": "SELECT COUNT(*) FROM (SELECT 1 FROM rs_bars_daily GROUP BY source, feed, symbol, session_date "
                        "HAVING COUNT(*) > 1)",
        "bars_revised_with_other_values": "SELECT COUNT(*) FROM (SELECT 1 FROM rs_bars_daily GROUP BY source, feed, "
                                          "symbol, session_date HAVING COUNT(DISTINCT open || '|' || high || '|' || "
                                          "low || '|' || close || '|' || volume) > 1)",
        "filings_repeated": "SELECT COUNT(*) FROM (SELECT 1 FROM rs_filings_8k GROUP BY accession, cik "
                            "HAVING COUNT(*) > 1)",
        "items_repeated": "SELECT COUNT(*) FROM (SELECT 1 FROM rs_filing_items GROUP BY accession, item_code, "
                          "map_version HAVING COUNT(*) > 1)",
        "headlines_edited": "SELECT COUNT(*) FROM (SELECT 1 FROM rs_news_headlines GROUP BY benzinga_id "
                            "HAVING COUNT(*) > 1)",
        "actions_repeated": "SELECT COUNT(*) FROM (SELECT 1 FROM rs_corporate_actions GROUP BY source, action_type, "
                            "symbol, ex_date HAVING COUNT(*) > 1)",
    }
    _PIT_SQL = {
        "filings_knowable_before_acceptance": "SELECT COUNT(*) FROM rs_filings_8k WHERE knowable_at < acceptance_datetime",
        "items_knowable_before_acceptance": "SELECT COUNT(*) FROM rs_filing_items i WHERE i.knowable_at < "
                                            "(SELECT MIN(f.acceptance_datetime) FROM rs_filings_8k f "
                                            "WHERE f.accession = i.accession)",
        "earnings_knowable_before_acceptance": "SELECT COUNT(*) FROM rs_earnings_events "
                                               "WHERE knowable_at < acceptance_datetime",
        "headlines_knowable_before_created_or_updated": "SELECT COUNT(*) FROM rs_news_headlines "
                                                        "WHERE knowable_at < created_at OR knowable_at < updated_at",
        "bars_before_listing": "SELECT COUNT(*) FROM rs_bars_daily b JOIN rs_securities s "
                               "ON s.security_key = b.security_key WHERE s.listed_on IS NOT NULL "
                               "AND b.session_date < s.listed_on",
        "bars_after_delisting": "SELECT COUNT(*) FROM rs_bars_daily b JOIN rs_securities s "
                                "ON s.security_key = b.security_key WHERE s.delisted_on IS NOT NULL "
                                "AND b.session_date > s.delisted_on",
    }

    def coverage_by_year(self) -> dict:
        return {table: {str(y): int(n) for y, n in self.conn.execute(sql)} for table, sql in self._COVERAGE.items()}

    def duplicate_counts(self) -> dict:
        return {name: int(self.conn.execute(sql).fetchone()[0]) for name, sql in self._DUPLICATES.items()}

    def pit_counts(self) -> dict:
        return {name: int(self.conn.execute(sql).fetchone()[0]) for name, sql in self._PIT_SQL.items()}

    def iter_bar_times(self):
        """(session_date, knowable_at) of every stored bar version, for the session-close PIT check."""
        yield from self.conn.execute("SELECT session_date, knowable_at FROM rs_bars_daily ORDER BY session_date")

    def iter_action_times(self):
        """(action_type, ex_date, knowable_at) of every corporate action version."""
        yield from self.conn.execute("SELECT action_type, ex_date, knowable_at FROM rs_corporate_actions "
                                     "ORDER BY ex_date")

    def iter_bar_closes(self):
        """
        (source, feed, symbol, session_date, close): the LATEST stored version per bar, in series order.
        M10A seal (E9): for a session in the sealed holdout the close is WITHHELD (None); the session
        itself still counts as present, so a gap count is unchanged, but no holdout price is returned.
        """
        lo, hi = HOLDOUT_START.isoformat(), HOLDOUT_END.isoformat()
        last = None
        for row in self.conn.execute("SELECT source, feed, symbol, session_date, close FROM rs_bars_daily "
                                     "ORDER BY source, feed, symbol, session_date, id"):
            key = tuple(row[:4])
            if last is not None and key != tuple(last[:4]):
                yield tuple(last)
            last = tuple(row[:4]) + ((None,) if lo <= row[3] <= hi else (row[4],))
        if last is not None:
            yield tuple(last)

    def split_dates(self) -> set:
        """{(symbol, ex_date)} of every recorded split (forward, reverse, unit)."""
        marks = ",".join("?" for _ in SPLIT_TYPES)
        return {(r[0], r[1]) for r in self.conn.execute(
            f"SELECT DISTINCT symbol, ex_date FROM rs_corporate_actions WHERE action_type IN ({marks})", SPLIT_TYPES)}

    def symbol_mapping_counts(self) -> dict:
        one = lambda sql: int(self.conn.execute(sql).fetchone()[0])  # noqa: E731
        return {
            "bar_symbols": one("SELECT COUNT(DISTINCT symbol) FROM rs_bars_daily"),
            "bar_symbols_without_history": one("SELECT COUNT(DISTINCT symbol) FROM rs_bars_daily WHERE symbol NOT IN "
                                               "(SELECT symbol FROM rs_symbol_history)"),
            "bars_without_security_key": one("SELECT COUNT(*) FROM rs_bars_daily WHERE security_key IS NULL"),
            "earnings_ciks": one("SELECT COUNT(DISTINCT cik) FROM rs_earnings_events"),
            "earnings_ciks_without_symbol": one(
                "SELECT COUNT(DISTINCT cik) FROM rs_earnings_events WHERE cik NOT IN "
                "(SELECT cik FROM rs_symbol_history WHERE cik IS NOT NULL) AND cik NOT IN "
                "(SELECT cik FROM rs_securities WHERE cik IS NOT NULL)"),
        }

    def item_counts_by_year(self) -> dict:
        out: dict = {}
        for year, code, n in self.conn.execute(
                "SELECT substr(knowable_at, 1, 4), item_code, COUNT(DISTINCT accession) FROM rs_filing_items "
                "GROUP BY 1, 2 ORDER BY 1, 2"):
            out.setdefault(str(year), {})[code] = int(n)
        return out

    def headline_counts_by_symbol_year(self) -> dict:
        """{year: {symbol: distinct headlines}} (symbols are public tickers; no text is read)."""
        out: dict = {}
        for year, symbol, n in self.conn.execute(
                "SELECT substr(h.created_at, 1, 4), j.value, COUNT(DISTINCT h.benzinga_id) "
                "FROM rs_news_headlines h, json_each(h.symbols) j GROUP BY 1, 2"):
            out.setdefault(str(year), {})[str(symbol)] = int(n)
        return out

    def earnings_acceptances(self) -> list:
        """(cik, acceptance_datetime) of every item 2.02 earnings event."""
        return [(r[0], r[1]) for r in self.conn.execute(
            "SELECT DISTINCT cik, acceptance_datetime FROM rs_earnings_events ORDER BY acceptance_datetime")]

    def cik_symbols(self) -> dict:
        """{cik: {symbols}} from the symbol history and the securities (reference data)."""
        out: dict = {}
        for cik, symbol in self.conn.execute(
                "SELECT cik, symbol FROM rs_symbol_history WHERE cik IS NOT NULL UNION "
                "SELECT cik, symbol FROM rs_securities WHERE cik IS NOT NULL AND symbol IS NOT NULL"):
            out.setdefault(cik, set()).add(symbol)
        return out

    def headline_times(self, symbols) -> dict:
        """{symbol: sorted created_at} for the given symbols (times only, never text)."""
        wanted = sorted({str(s) for s in symbols})
        out: dict = {s: [] for s in wanted}
        for start in range(0, len(wanted), 500):
            chunk = wanted[start:start + 500]
            marks = ",".join("?" for _ in chunk)
            for symbol, created in self.conn.execute(
                    f"SELECT DISTINCT j.value, h.created_at FROM rs_news_headlines h, json_each(h.symbols) j "
                    f"WHERE j.value IN ({marks})", chunk):
                out[symbol].append(created)
        for times in out.values():
            times.sort()
        return out

    def members_by_year(self, rule_version: str) -> dict:
        """{year: {security_key: member-days}} for `rule_version`."""
        out: dict = {}
        for year, key, n in self.conn.execute(
                "SELECT substr(as_of_date, 1, 4), security_key, COUNT(*) FROM rs_universe_membership "
                "WHERE member = 1 AND rule_version = ? GROUP BY 1, 2", (rule_version,)):
            out.setdefault(str(year), {})[key] = int(n)
        return out

    def filing_ciks(self) -> list:
        """Every CIK with a stored 8-K/8-K/A (reference list for the symbology step; not point-in-time)."""
        return [row[0] for row in self.conn.execute("SELECT DISTINCT cik FROM rs_filings_8k ORDER BY cik")]


class AsOfView:
    """Every query returns only rows with `knowable_at <= self.cutoff`."""

    def __init__(self, conn: sqlite3.Connection, cutoff: str):
        self.conn = conn
        self.cutoff = cutoff

    def _rows(self, table: str, where: str = "", params: tuple = ()) -> list:
        if table not in FACT_TABLES:
            raise ResearchStoreReadError("not a fact table")
        sql = f"SELECT * FROM {table} WHERE knowable_at <= ?"
        if where:
            sql += " AND " + where
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY id", (self.cutoff,) + tuple(params))]

    # ------------------------------------------------------------------ reference data
    def securities(self, security_key: Optional[str] = None) -> list:
        rows = self._rows("rs_securities", "security_key = ?", (security_key,)) if security_key \
            else self._rows("rs_securities")
        out = _latest(rows, ("security_key",))
        for row in out:
            row["attributes"] = json.loads(row["attributes"] or "{}")
        return sorted(out, key=lambda r: r["security_key"])

    def symbol_history(self, symbol: Optional[str] = None, security_key: Optional[str] = None) -> list:
        clauses, params = [], []
        if symbol:
            clauses.append("symbol = ?")
            params.append(symbol)
        if security_key:
            clauses.append("security_key = ?")
            params.append(security_key)
        rows = self._rows("rs_symbol_history", " AND ".join(clauses), tuple(params))
        return _latest(rows, ("symbol", "security_key", "valid_from"))

    # ------------------------------------------------------------------ prices
    def _raw_rows(self, symbol: str, start: Optional[str] = None, end: Optional[str] = None) -> list:
        clauses, params = ["symbol = ?"], [symbol]
        if start:
            clauses.append("session_date >= ?")
            params.append(start)
        if end:
            clauses.append("session_date <= ?")
            params.append(end)
        rows = self._rows("rs_bars_daily", " AND ".join(clauses), tuple(params))
        return sorted(_latest(rows, ("symbol", "session_date")), key=lambda r: r["session_date"])

    @staticmethod
    def _in_holdout(row) -> bool:
        return HOLDOUT_START.isoformat() <= row["session_date"] <= HOLDOUT_END.isoformat()

    def raw_bars(self, symbol: str, start: Optional[str] = None, end: Optional[str] = None) -> list:
        """
        Raw bars knowable at the cutoff. M10A seal (E9): a read that would RETURN a bar of the sealed
        holdout (2025-12-01..2026-11-30) is refused; v1 bars are never unsealed (M10 reads v2 only).
        """
        rows = self._raw_rows(symbol, start, end)
        if any(self._in_holdout(r) for r in rows):
            raise SealedReadError("holdout-seal-m10-v1: v1 bars in the sealed holdout are not returned")
        return rows

    def corporate_actions(self, symbol: Optional[str] = None) -> list:
        rows = self._rows("rs_corporate_actions", "symbol = ?", (symbol,)) if symbol \
            else self._rows("rs_corporate_actions")
        return sorted(_latest(rows, ("action_type", "symbol", "ex_date")), key=lambda r: (r["ex_date"], r["id"]))

    def adjusted_bars(self, symbol: str, start: Optional[str] = None, end: Optional[str] = None,
                      mode: str = "split") -> dict:
        """
        Bars adjusted on read with the actions knowable at the cutoff. `mode`: `split`
        (splits only) or `all` (splits and cash dividends). Returns
        `{"bars": [...], "issues": [...]}`; an action that cannot be applied (a missing
        previous close, a dividend not below the close) is listed in `issues`, never imputed.
        """
        if mode not in ("split", "all"):
            raise ResearchStoreReadError("mode is 'split' or 'all'")
        # M10A seal (E9): holdout bars never enter the result or an adjustment factor.
        every_bar = self._raw_rows(symbol)
        if any(self._in_holdout(b) for b in every_bar if (not start or b["session_date"] >= start)
               and (not end or b["session_date"] <= end)):
            raise SealedReadError("holdout-seal-m10-v1: v1 bars in the sealed holdout are not returned")
        all_bars = [b for b in every_bar if not self._in_holdout(b)]
        actions = self.corporate_actions(symbol)
        if mode == "all" and any(b for b in every_bar if self._in_holdout(b)) and any(
                a["action_type"] in DIVIDEND_TYPES
                and HOLDOUT_START.isoformat() <= a["ex_date"] <= _day_after(HOLDOUT_END) for a in actions):
            raise SealedReadError("holdout-seal-m10-v1: a dividend adjustment would need a sealed holdout close")
        price_steps, volume_steps, issues = [], [], []
        for action in actions:
            kind = action["action_type"]
            if kind in SPLIT_TYPES:
                old, new = action["old_rate"], action["new_rate"]
                if not old or not new or old <= 0 or new <= 0:
                    issues.append({"action_id": action["id"], "issue": "split without positive rates"})
                    continue
                price_steps.append((action["ex_date"], old / new))
                volume_steps.append((action["ex_date"], new / old))
            elif kind in DIVIDEND_TYPES and mode == "all":
                prior = [b for b in all_bars if b["session_date"] < action["ex_date"]]
                amount = action["cash_amount"]
                if not prior or amount is None:
                    issues.append({"action_id": action["id"], "issue": "dividend without a previous close"})
                    continue
                prev_close = prior[-1]["close"]
                if prev_close <= 0 or amount >= prev_close or amount < 0:
                    issues.append({"action_id": action["id"], "issue": "dividend not below the previous close"})
                    continue
                price_steps.append((action["ex_date"], 1.0 - amount / prev_close))
        out = []
        for bar in all_bars:
            if (start and bar["session_date"] < start) or (end and bar["session_date"] > end):
                continue
            price_factor = 1.0
            for ex_date, factor in price_steps:
                if bar["session_date"] < ex_date:
                    price_factor *= factor
            volume_factor = 1.0
            for ex_date, factor in volume_steps:
                if bar["session_date"] < ex_date:
                    volume_factor *= factor
            adjusted = dict(bar)
            for field in ("open", "high", "low", "close"):
                adjusted[field] = bar[field] * price_factor
            if bar.get("vwap") is not None:
                adjusted["vwap"] = bar["vwap"] * price_factor
            adjusted["volume"] = bar["volume"] * volume_factor
            adjusted["adjustment"] = f"derived-on-read:{mode}"
            adjusted["price_factor"] = price_factor
            out.append(adjusted)
        return {"bars": out, "issues": issues}

    # ------------------------------------------------------------------ SEC
    def filings(self, cik: Optional[str] = None) -> list:
        rows = self._rows("rs_filings_8k", "cik = ?", (cik,)) if cik else self._rows("rs_filings_8k")
        return sorted(_latest(rows, ("accession",)), key=lambda r: (r["acceptance_datetime"], r["accession"]))

    def filing_items(self, accession: Optional[str] = None) -> list:
        rows = self._rows("rs_filing_items", "accession = ?", (accession,)) if accession \
            else self._rows("rs_filing_items")
        return rows

    def earnings_events(self, cik: Optional[str] = None) -> list:
        rows = self._rows("rs_earnings_events", "cik = ?", (cik,)) if cik else self._rows("rs_earnings_events")
        return sorted(_latest(rows, ("accession", "rule_version")), key=lambda r: r["acceptance_datetime"])

    # ------------------------------------------------------------------ news
    def headlines(self, symbol: Optional[str] = None, start: Optional[str] = None,
                  end: Optional[str] = None) -> list:
        clauses, params = [], []
        if symbol:
            clauses.append("symbols LIKE ?")
            params.append('%"' + symbol.replace("%", "").replace("_", "") + '"%')
        if start:
            clauses.append("created_at >= ?")
            params.append(start)
        if end:
            clauses.append("created_at <= ?")
            params.append(end)
        rows = self._rows("rs_news_headlines", " AND ".join(clauses), tuple(params))
        out = _latest(rows, ("benzinga_id",))
        for row in out:
            row["symbols"] = json.loads(row["symbols"])
        if symbol:
            out = [r for r in out if symbol in r["symbols"]]
        return sorted(out, key=lambda r: (r["created_at"], r["benzinga_id"]))

    # ------------------------------------------------------------------ universe
    def universe(self, as_of_date: str, rule_version: str) -> list:
        """M09 membership. Its inputs hold the prior close and dollar volume (prices), so a date in the
        sealed holdout is refused, like v1 bars (M10A B3 review, finding F6); v1 is never unsealed."""
        if HOLDOUT_START.isoformat() <= str(as_of_date)[:10] <= HOLDOUT_END.isoformat():
            raise SealedReadError("holdout-seal-m10-v1: universe inputs in the sealed holdout are not returned")
        rows = self._rows("rs_universe_membership", "as_of_date = ? AND rule_version = ?",
                          (as_of_date, rule_version))
        out = _latest(rows, ("as_of_date", "security_key", "rule_version"))
        for row in out:
            row["inputs"] = json.loads(row["inputs"])
        return sorted(out, key=lambda r: r["security_key"])


def open_reader(path) -> ResearchStoreReader:
    return ResearchStoreReader(path)
