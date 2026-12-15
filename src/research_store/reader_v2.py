"""
src/research_store/reader_v2.py
-------------------------------
Read-only, point-in-time access to the `research-store-v2` tables (M10A, A1-A6).

* Opens like the v1 reader (`mode=ro`, marker-checked, location guard) and additionally
  requires the v2 migration (`rs_store_meta.schema_v2`).
* `as_of_v2(T, unseal=None)` returns a view whose every query filters `knowable_at <= T`.
* SEALED (E9): every path that returns PRICES (daily v2 bars, minute bars, the labelled
  v1 bars) takes an explicit date range and calls `holdout.guard_range`. A range touching
  2025-12-01..2026-11-30 is refused unless the reader verified an `rs_unseal_log` row for
  the EXACT pre-registration hash of the presented token; a range past 2026-11-30 is
  always refused (not used in M10). Returns and outcomes are computed only from these
  paths (`returns_v2`, `event_study_v2`, `backtest_v2`), so they inherit the seal.
* Bars of `rs_bars_daily` (M09) are returned only labelled `bars-v1-unscoped`; the v2
  engines refuse them (`returns_v2.require_v2_scope`).
"""

from __future__ import annotations

import json
from typing import Iterable, Optional

from src.research_store.holdout import (DEV_END, HOLDOUT_END, SEAL_VERSION, SealedReadError, UnsealToken,
                                        guard_range, guard_rows)
from src.research_store.reader import AsOfView, ResearchStoreReadError, ResearchStoreReader, _as_store_time, _latest
from src.research_store.schema_v2 import BARS_V1_SCOPE, FACT_TABLES_V2, TABLES_V2, has_v2


class ResearchStoreReaderV2(ResearchStoreReader):
    def __init__(self, path):
        super().__init__(path)
        if not has_v2(self.conn):
            self.conn.close()
            raise ResearchStoreReadError("the store is not migrated to research-store-v2 "
                                         "(open it once with the writer: research_backfill.py --migrate)")

    # ------------------------------------------------------------------ seal
    def unsealed_for(self, token: Optional[UnsealToken]) -> bool:
        """True only if `rs_unseal_log` holds the one row for this exact hash (and this seal)."""
        if token is None:
            return False
        if not isinstance(token, UnsealToken):
            raise SealedReadError("an unseal token must be an UnsealToken")
        row = self.conn.execute("SELECT COUNT(*) FROM rs_unseal_log WHERE prereg_sha256 = ? AND seal_version = ?",
                                (token.prereg_sha256.lower(), SEAL_VERSION)).fetchone()
        return bool(row) and int(row[0]) == 1

    def as_of_v2(self, moment, *, unseal: Optional[UnsealToken] = None) -> "AsOfViewV2":
        return AsOfViewV2(self.conn, _as_store_time(moment), unsealed=self.unsealed_for(unseal))

    def seal_rows(self) -> list:
        return [dict(r) for r in self.conn.execute("SELECT * FROM rs_holdout_seal ORDER BY seal_version")]

    def unseal_count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM rs_unseal_log").fetchone()[0])

    # ------------------------------------------------------------------ pre-registration / variants
    def recorded_preregs(self) -> list:
        return [dict(r) for r in self.conn.execute(
            "SELECT prereg_sha256, prereg_version, document_name, recorded_at FROM rs_prereg_registry ORDER BY id")]

    def variant_counts(self, prereg_sha256: Optional[str] = None) -> dict:
        sql = "SELECT family, run_kind, COUNT(*) FROM rs_variant_registry"
        params: tuple = ()
        if prereg_sha256:
            sql += " WHERE prereg_sha256 = ?"
            params = (prereg_sha256.lower(),)
        out: dict = {}
        for family, kind, n in self.conn.execute(sql + " GROUP BY family, run_kind", params):
            out.setdefault(family, {})[kind] = int(n)
        return out

    def total_variants(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM rs_variant_registry").fetchone()[0])

    # ------------------------------------------------------------------ bookkeeping (counts only)
    def counts_v2(self) -> dict:
        return {t: int(self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in TABLES_V2}

    def bars_scope_marks(self) -> list:
        return [dict(r) for r in self.conn.execute("SELECT table_name, mark, rule_version, max_id, row_count "
                                                   "FROM rs_bars_scope_marks ORDER BY id")]

    def latest_build_id(self, table: str, cutoff: Optional[str] = None) -> Optional[str]:
        if table not in ("rs_security_master_v2", "rs_ticker_intervals_v2", "rs_universe_v2_members",
                         "rs_universe_v2_counts"):
            raise ResearchStoreReadError("not a build table")
        sql = f"SELECT build_id FROM {table}"
        params: tuple = ()
        if cutoff:
            sql += " WHERE knowable_at <= ?"
            params = (cutoff,)
        row = self.conn.execute(sql + " ORDER BY id DESC LIMIT 1", params).fetchone()
        return row[0] if row else None

    # ------------------------------------------------------------------ STATIC REFERENCE (not point-in-time)
    def static_security_master(self, build_id: str) -> list:
        """
        REFERENCE DATA, NOT POINT-IN-TIME: a `static-reference` build (the final state of every
        segment, read regardless of the cutoff). A named relaxation used only by universe-v2 in
        its static-reference mode for listing intervals, exchange and type; prices never.
        """
        rows = [dict(r) for r in self.conn.execute(
            "SELECT * FROM rs_security_master_v2 WHERE build_id = ? AND build_mode = 'static-reference' ORDER BY id",
            (build_id,))]
        return _master_latest(rows)

    def static_ticker_intervals(self, build_id: str) -> list:
        """REFERENCE DATA, NOT POINT-IN-TIME: the links of a static-reference build."""
        rows = [dict(r) for r in self.conn.execute(
            "SELECT * FROM rs_ticker_intervals_v2 WHERE build_id = ? ORDER BY id", (build_id,))]
        return _links_latest(rows)

    def build_ids(self) -> list:
        return [dict(r) for r in self.conn.execute(
            "SELECT build_id, build_mode, MAX(build_cutoff) AS build_cutoff, COUNT(*) AS rows "
            "FROM rs_security_master_v2 GROUP BY build_id, build_mode ORDER BY MIN(id)")]

    # ------------------------------------------------------------------ backfill helpers (dates and checks only)
    def bar_sessions(self, security_ids: Iterable[str], last: str) -> dict:
        """{security_id: sorted session DATES with a v2 bar, up to `last`} (for trading cessation). Never a
        price. `last` must not reach the holdout unless sealed reads would allow it (`guard_range`)."""
        guard_range("1996-01-01", last, unsealed=False, what="bar sessions")
        out: dict = {}
        wanted = sorted(set(security_ids))
        for start in range(0, len(wanted), 500):
            chunk = wanted[start:start + 500]
            marks = ",".join("?" for _ in chunk)
            for sid, day in self.conn.execute(
                    f"SELECT DISTINCT security_id, session_date FROM rs_bars_daily_v2 WHERE security_id IN ({marks}) "
                    "AND session_date <= ? ORDER BY 1, 2", (*chunk, last)):
                out.setdefault(sid, []).append(day)
        return out

    def requests_used_by(self, sources: Iterable[str]) -> int:
        """The requests recorded by every ENDED run of `sources` (for the cumulative E14 sample caps)."""
        wanted = tuple(sorted(set(sources)))
        if not wanted:
            return 0
        marks = ",".join("?" for _ in wanted)
        total = 0
        for (counts,) in self.conn.execute(
                f"SELECT counts FROM rs_ingestion_runs WHERE source IN ({marks}) AND event IN "
                "('finished', 'stopped', 'failed')", wanted):
            total += int((json.loads(counts or "{}") or {}).get("requests_used") or 0)
        return total

    def asof_validations(self) -> dict:
        """{(security_id, symbol): {ok, asof, first, last_exclusive, candidate_source, checks}} from the
        `bar-validation-v1` rows of each asof fetch (the latest asof per pair). `first`/`last_exclusive`
        are session DATES of the stored response (MIN/MAX only; never a price)."""
        from src.research_store.bars_v2 import NON_FAILING_CHECKS
        from src.research_store.timeutil import ResearchCalendar
        from datetime import date as _date
        groups: dict = {}
        for row in self.conn.execute("SELECT security_id, symbol, asof_date, check_name, outcome, detail "
                                     "FROM rs_bar_validation ORDER BY id"):
            key = (row[0], row[1])
            entry = groups.setdefault(key, {})
            checks = entry.setdefault(row[2], {})
            checks[row[3]] = (row[4], json.loads(row[5] or "{}"))
        calendar = ResearchCalendar()
        out = {}
        for (sid, symbol), by_asof in groups.items():
            asof = max(a for a in by_asof if a)
            checks = by_asof[asof]
            ok = all(outcome == "ok" for name, (outcome, _d) in checks.items() if name not in NON_FAILING_CHECKS)
            span = self.conn.execute("SELECT MIN(session_date), MAX(session_date) FROM rs_bars_daily_v2 WHERE "
                                     "security_id = ? AND symbol = ? AND asof_date = ?", (sid, symbol, asof)).fetchone()
            last_exclusive = calendar.next_session(_date.fromisoformat(span[1])).isoformat() if span and span[1] else None
            source = next((d.get("candidate_source") for _o, d in checks.values() if d.get("candidate_source")),
                          "vendor-asof")
            out[(sid, symbol)] = {"ok": ok and bool(span and span[0]), "asof": asof, "first": span[0] if span else None,
                                  "last_exclusive": last_exclusive, "candidate_source": source,
                                  "checks": sorted(f"{n}:{o}" for n, (o, _d) in checks.items())}
        return out

    def scalar(self, sql_name: str, params: Iterable = ()) -> int:
        """Named, counts-only queries for the quality report v2 (never a price or text)."""
        sql = _COUNT_SQL.get(sql_name)
        if sql is None:
            raise ResearchStoreReadError("unknown count query")
        return int(self.conn.execute(sql, tuple(params)).fetchone()[0] or 0)

    def grouped(self, sql_name: str, params: Iterable = ()) -> list:
        sql = _GROUP_SQL.get(sql_name)
        if sql is None:
            raise ResearchStoreReadError("unknown grouped query")
        return [tuple(r) for r in self.conn.execute(sql, tuple(params))]


#: Counts-only queries (quality v2, owner view). They never return a price, a value or text.
_COUNT_SQL = {
    "listing_events": "SELECT COUNT(*) FROM rs_listing_events",
    "cover_facts": "SELECT COUNT(*) FROM rs_sec_cover_facts",
    "bar_mismatches": "SELECT COUNT(*) FROM rs_bar_validation WHERE outcome = 'mismatch'",
    "bar_validations": "SELECT COUNT(*) FROM rs_bar_validation",
    "bars_v2": "SELECT COUNT(*) FROM rs_bars_daily_v2",
    "bars_v1": "SELECT COUNT(*) FROM rs_bars_daily",
    "minute_bars": "SELECT COUNT(*) FROM rs_bars_minute",
    "actions_v2": "SELECT COUNT(*) FROM rs_corporate_actions_v2",
    "subtype_documents": "SELECT COUNT(*) FROM rs_filing_documents",
}
_GROUP_SQL = {
    "link_confidence": "SELECT confidence, COUNT(DISTINCT security_id) FROM rs_ticker_intervals_v2 "
                       "WHERE build_id = ? GROUP BY confidence",
    "bar_checks": "SELECT check_name, outcome, COUNT(*) FROM rs_bar_validation GROUP BY check_name, outcome",
    "actions_by_type": "SELECT action_type, COUNT(*) FROM rs_corporate_actions_v2 GROUP BY action_type",
    "subtypes": "SELECT item_code, subtype, COUNT(*) FROM rs_filing_documents GROUP BY item_code, subtype",
    "listing_events_by_kind_year": "SELECT event_kind, substr(effective_date, 1, 4), COUNT(*) FROM rs_listing_events "
                                   "GROUP BY 1, 2",
    "universe_counts": "SELECT as_of_date, reason, SUM(count) FROM rs_universe_v2_counts WHERE build_id = ? "
                       "GROUP BY as_of_date, reason",
}


class AsOfViewV2(AsOfView):
    """Every query returns only rows with `knowable_at <= cutoff`; price paths are sealed."""

    def __init__(self, conn, cutoff: str, *, unsealed: bool = False):
        super().__init__(conn, cutoff)
        self.unsealed = bool(unsealed)

    def _rows_v2(self, table: str, where: str = "", params: tuple = ()) -> list:
        if table not in FACT_TABLES_V2:
            raise ResearchStoreReadError("not a v2 fact table")
        sql = f"SELECT * FROM {table} WHERE knowable_at <= ?"
        if where:
            sql += " AND " + where
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY id", (self.cutoff,) + tuple(params))]

    # ------------------------------------------------------------------ SEC reference facts
    def listing_events(self, cik: Optional[str] = None) -> list:
        rows = self._rows_v2("rs_listing_events", "cik = ?", (cik,)) if cik else self._rows_v2("rs_listing_events")
        return sorted(_latest(rows, ("accession", "cik", "role")), key=lambda r: (r["effective_date"], r["id"]))

    def filing_index(self, cik: Optional[str] = None, forms: Optional[Iterable[str]] = None) -> list:
        rows = self._rows_v2("rs_sec_filing_index", "cik = ?", (cik,)) if cik \
            else self._rows_v2("rs_sec_filing_index")
        if forms is not None:
            wanted = set(forms)
            rows = [r for r in rows if r["form"] in wanted]
        # The submissions row (exact acceptance) and the index row describe one filing: keep the earliest
        # knowable version per accession (both are true; the earlier is the better-dated one).
        best: dict = {}
        for row in rows:
            key = (row["accession"], row["cik"])
            if key not in best or (row["knowable_at"], row["id"]) < (best[key]["knowable_at"], best[key]["id"]):
                best[key] = row
        return sorted(best.values(), key=lambda r: (r["filed_date"], r["accession"]))

    def cover_facts(self, cik: Optional[str] = None) -> list:
        rows = self._rows_v2("rs_sec_cover_facts", "cik = ?", (cik,)) if cik else self._rows_v2("rs_sec_cover_facts")
        return sorted(rows, key=lambda r: (r["knowable_at"], r["id"]))

    # ------------------------------------------------------------------ security master / links
    def _build(self, table: str, build_id: Optional[str]) -> Optional[str]:
        if build_id:
            return build_id
        row = self.conn.execute(f"SELECT build_id FROM {table} WHERE knowable_at <= ? ORDER BY id DESC LIMIT 1",
                                (self.cutoff,)).fetchone()
        return row[0] if row else None

    def security_master(self, build_id: Optional[str] = None) -> list:
        """The `strict` master as of the cutoff: the latest version of each segment knowable by then."""
        build = self._build("rs_security_master_v2", build_id)
        if build is None:
            return []
        rows = self._rows_v2("rs_security_master_v2", "build_id = ? AND build_mode = 'strict'", (build,))
        return _master_latest(rows)

    def ticker_intervals(self, build_id: Optional[str] = None, security_id: Optional[str] = None) -> list:
        build = self._build("rs_ticker_intervals_v2", build_id)
        if build is None:
            return []
        if security_id:
            rows = self._rows_v2("rs_ticker_intervals_v2", "build_id = ? AND security_id = ?", (build, security_id))
        else:
            rows = self._rows_v2("rs_ticker_intervals_v2", "build_id = ?", (build,))
        return _links_latest(rows)

    def item_filings(self, item_codes: Iterable[str]) -> list:
        """M09 8-K filings carrying any of `item_codes`, knowable by the cutoff (one row per filing and item)."""
        codes = sorted(set(item_codes))
        if not codes:
            return []
        marks = ",".join("?" for _ in codes)
        sql = ("SELECT f.accession, f.cik, f.form, f.filed_date, f.acceptance_datetime, f.amends_accession, "
               "f.amendment_link, f.knowable_at, i.item_code FROM rs_filings_8k f JOIN rs_filing_items i "
               f"ON i.accession = f.accession WHERE f.knowable_at <= ? AND i.knowable_at <= ? AND i.item_code IN ({marks}) "
               "ORDER BY f.acceptance_datetime, f.accession, f.cik, i.item_code")
        seen, out = set(), []
        for row in self.conn.execute(sql, (self.cutoff, self.cutoff) + tuple(codes)):
            row = dict(row)
            key = (row["accession"], row["cik"], row["item_code"])
            if key not in seen:
                seen.add(key)
                out.append(row)
        return out

    # ------------------------------------------------------------------ vendor data v2
    def corporate_actions_v2(self, symbols: Optional[Iterable[str]] = None) -> list:
        """
        Corporate actions v2 knowable at the cutoff. Sealed (M10A B3, finding F6): merger rates and dividends
        are prices, so an action EFFECTIVE in the holdout is returned only with a valid unseal, and one effective
        after the M10 window never. Development runs never need them (`holdout-horizon-v1`).
        """
        last = (HOLDOUT_END if self.unsealed else DEV_END).isoformat()
        if symbols is None:
            rows = self._rows_v2("rs_corporate_actions_v2")
        else:
            wanted = sorted({s for s in symbols if s})
            if not wanted:
                return []
            marks = ",".join("?" for _ in wanted)
            rows = self._rows_v2("rs_corporate_actions_v2", f"(symbol IN ({marks}) OR other_symbol IN ({marks}))",
                                 tuple(wanted) * 2)
        out = [r for r in _latest(rows, ("action_type", "vendor_action_id", "symbol", "effective_date"))
               if (r["effective_date"] or "")[:10] <= last]
        for row in out:
            row["details"] = json.loads(row["details"] or "{}")
        return sorted(out, key=lambda r: (r["effective_date"], r["id"]))

    def daily_bars_v2(self, security_id: str, start: str, end: str) -> list:
        """Raw daily bars of ONE security (scope `bars-v2-asof`) for [start, end]. Sealed."""
        if not start or not end:
            raise SealedReadError("a price read needs an explicit start and end")
        guard_range(start, end, unsealed=self.unsealed, what="daily bars")
        rows = self._rows_v2("rs_bars_daily_v2", "security_id = ? AND session_date >= ? AND session_date <= ?",
                             (security_id, start, end))
        rows = guard_rows(rows, unsealed=self.unsealed, what="daily bars")
        return sorted(_latest(rows, ("security_id", "session_date")), key=lambda r: r["session_date"])

    def close_by_symbol(self, symbol: str, session_date: str) -> Optional[float]:
        """The raw close of whatever security traded as `symbol` on that session (asof >= session). Sealed.
        Several different closes (ambiguous) -> None."""
        guard_range(session_date, session_date, unsealed=self.unsealed, what="daily bars")
        rows = self._rows_v2("rs_bars_daily_v2", "symbol = ? AND session_date = ? AND asof_date >= ?",
                             (symbol, session_date, session_date))
        closes = {r["close"] for r in _latest(rows, ("security_id", "session_date"))}
        return closes.pop() if len(closes) == 1 else None

    def minute_bars(self, security_id: str, session_date: str) -> list:
        guard_range(session_date, session_date, unsealed=self.unsealed, what="minute bars")
        rows = self._rows_v2("rs_bars_minute", "security_id = ? AND session_date = ?", (security_id, session_date))
        rows = guard_rows(rows, unsealed=self.unsealed, what="minute bars")
        return sorted(_latest(rows, ("security_id", "minute_utc")), key=lambda r: r["minute_utc"])

    def v1_bars_labelled(self, symbol: str, start: str, end: str) -> list:
        """M09 bars, labelled `bars-v1-unscoped` (the v2 engines refuse them). Sealed like v2."""
        guard_range(start, end, unsealed=self.unsealed, what="v1 bars")
        rows = guard_rows(AsOfView.raw_bars(self, symbol, start=start, end=end), unsealed=self.unsealed,
                          what="v1 bars")
        for row in rows:
            row["scope"] = BARS_V1_SCOPE
        return rows

    # ------------------------------------------------------------------ derived sets
    def universe(self, as_of_date: str, rule_version: str) -> list:
        """M09 membership; its inputs hold prices, so sealed like every v2 price path (F6)."""
        guard_range(as_of_date, as_of_date, unsealed=self.unsealed, what="universe inputs")
        return AsOfView.universe(self, as_of_date, rule_version)

    def universe_v2(self, as_of_date: str, rule_version: str, mode: str, build_id: Optional[str] = None) -> list:
        """Members on `as_of_date`; their inputs hold the prior close and dollar volume, so the date is sealed."""
        guard_range(as_of_date, as_of_date, unsealed=self.unsealed, what="universe inputs")
        clauses = "as_of_date = ? AND rule_version = ? AND mode = ?"
        params: tuple = (as_of_date, rule_version, mode)
        if build_id:
            clauses += " AND build_id = ?"
            params += (build_id,)
        rows = self._rows_v2("rs_universe_v2_members", clauses, params)
        out = _latest(rows, ("as_of_date", "security_id", "rule_version", "mode"))
        for row in out:
            row["inputs"] = json.loads(row["inputs"])
        return sorted(out, key=lambda r: r["security_id"])

    def universe_v2_counts(self, as_of_date: str, rule_version: str, mode: str,
                           build_id: Optional[str] = None) -> dict:
        clauses = "as_of_date = ? AND rule_version = ? AND mode = ?"
        params: tuple = (as_of_date, rule_version, mode)
        if build_id:
            clauses += " AND build_id = ?"
            params += (build_id,)
        rows = self._rows_v2("rs_universe_v2_counts", clauses, params)
        out = {}
        for row in _latest(rows, ("as_of_date", "rule_version", "mode", "reason")):
            out[row["reason"]] = int(row["count"])
        return out

    def filing_documents(self, accession: Optional[str] = None) -> list:
        rows = self._rows_v2("rs_filing_documents", "accession = ?", (accession,)) if accession \
            else self._rows_v2("rs_filing_documents")
        out = _latest(rows, ("accession", "item_code", "rule_version"))
        for row in out:
            row["fields"] = json.loads(row["fields"] or "{}")
            row["matched_rules"] = json.loads(row["matched_rules"] or "[]")
        return out


def _master_latest(rows: list) -> list:
    for row in rows:
        row["evidence"] = json.loads(row["evidence"] or "{}")
        row["_segment"] = row["evidence"].get("segment") or row["listed_from"] or ""
    out = _latest(rows, ("security_id", "_segment"))
    for row in out:
        row.pop("_segment", None)
    return sorted(out, key=lambda r: (r["security_id"], r["listed_from"] or "", r["id"]))


def _links_latest(rows: list) -> list:
    for row in rows:
        row["evidence"] = json.loads(row["evidence"] or "{}")
        row["_from"] = row["valid_from"] or ""
    out = _latest(rows, ("security_id", "symbol", "_from"))
    for row in out:
        row.pop("_from", None)
    return sorted(out, key=lambda r: (r["security_id"], r["valid_from"] or "", r["id"]))


def open_reader_v2(path) -> ResearchStoreReaderV2:
    return ResearchStoreReaderV2(path)


__all__ = ["ResearchStoreReaderV2", "AsOfViewV2", "open_reader_v2", "SealedReadError"]
