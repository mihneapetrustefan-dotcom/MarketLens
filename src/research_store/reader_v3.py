"""
src/research_store/reader_v3.py
-------------------------------
Read-only, point-in-time access to the `research-store-v3` tables (M10A2). Design:
docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md §6.

* Opens like the v2 reader and additionally requires the v3 migration (`rs_store_meta.schema_v3`).
* `as_of_v3(T, unseal=None)` returns a view whose every query filters `knowable_at <= T`.
* SEALED EVIDENCE (new in v3): the SEC evidence the v3 master is built from (covers v2, the filing index, listing
  events, 8-K items) is returned only while the view's cutoff is inside development
  (`knowable_at <= DEV_EVIDENCE_LAST`), unless the reader verified an unseal row for the exact pre-registration
  hash. The development master therefore never reads a filing accepted after 2025-11-30 (New York).
* SEALED PRICES: `daily_bars_v3` takes an explicit range and calls `guard_range` and `guard_rows`, like v2.
* DEVELOPMENT-ONLY READS (M10A2 review F4): without a verified unseal, the inherited evidence reads of the view
  (`filing_index`, `listing_events`, `item_filings`, `filing_documents`) and the master reads
  (`security_master_v3`, `listing_attributes_v3`) return only rows knowable by `DEV_EVIDENCE_LAST`, whatever the
  view's cutoff (an engine reads at the run time: holdout 8-Ks no longer enter its event counts);
  `bar_series_v3` counts development sessions only; the `static-reference` reads refuse a build whose evidence
  reaches past development.
* Superseded v2 outputs are not read here; the v3 engines refuse them (`require_v3`).
"""

from __future__ import annotations

import json
from typing import Iterable, Optional

from src.research_store.holdout import DEV_END, SEAL_VERSION, SealedReadError, UnsealToken, guard_range, guard_rows
from src.research_store.reader import ResearchStoreReadError, _as_store_time, _latest
from src.research_store.reader_v2 import AsOfViewV2, ResearchStoreReaderV2
from src.research_store.schema_v3 import FACT_TABLES_V3, FAMILIES, has_v3

#: The last store time of development evidence: a `Z` time on 2025-11-30 is 2025-11-30 in New York or earlier
#: (`seal-date-ny-max-v1` treats any later UTC time as holdout).
DEV_EVIDENCE_LAST = "2025-11-30T23:59:59Z"
EVIDENCE_SEAL_RULE = "evidence-seal-v1"
BUILD_TABLES_V3 = ("rs_security_master_v3", "rs_listing_attributes_v3", "rs_universe_v3_members",
                   "rs_universe_v3_counts", "rs_bar_validation_v2")


class ResearchStoreReaderV3(ResearchStoreReaderV2):
    def __init__(self, path):
        super().__init__(path)
        if not has_v3(self.conn):
            self.conn.close()
            raise ResearchStoreReadError("the store is not migrated to research-store-v3 "
                                         "(open it once with the writer: research_backfill.py --migrate)")

    def as_of_v3(self, moment, *, unseal: Optional[UnsealToken] = None) -> "AsOfViewV3":
        return AsOfViewV3(self.conn, _as_store_time(moment), unsealed=self.unsealed_for(unseal))

    def latest_build_id_v3(self, table: str, *, family: Optional[str] = None, cutoff: Optional[str] = None):
        if table not in BUILD_TABLES_V3:
            raise ResearchStoreReadError("not a v3 build table")
        clauses, params = [], []
        if family is not None and table != "rs_bar_validation_v2":
            if family not in FAMILIES:
                raise ResearchStoreReadError("unknown family")
            clauses.append("family = ?")
            params.append(family)
        if cutoff:
            clauses.append("knowable_at <= ?")
            params.append(cutoff)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        row = self.conn.execute(f"SELECT build_id FROM {table}{where} ORDER BY id DESC LIMIT 1", params).fetchone()
        return row[0] if row else None

    # ------------------------------------------------------------------ STATIC REFERENCE (not point-in-time)
    def _require_development_build(self, build_id: str) -> None:
        """Review F4: a static-reference read never shows a build whose evidence reaches past development."""
        row = self.conn.execute("SELECT MAX(evidence_cutoff) FROM rs_security_master_v3 WHERE build_id = ?",
                                (build_id,)).fetchone()
        if row and row[0] and row[0] > DEV_EVIDENCE_LAST:
            raise SealedReadError(f"{SEAL_VERSION}: the static-reference family reads development builds only "
                                  "(this build used evidence knowable after 2025-11-30)")

    def static_security_master_v3(self, build_id: str) -> list:
        """REFERENCE DATA, NOT POINT-IN-TIME: the final rows of a `static-reference` v3 build (the labelled
        secondary family). Listing intervals, exchange and kind only; prices never."""
        self._require_development_build(build_id)
        rows = [dict(r) for r in self.conn.execute(
            "SELECT * FROM rs_security_master_v3 WHERE build_id = ? AND family = 'static-reference' ORDER BY id",
            (build_id,))]
        return master_latest(rows)

    def static_listing_attributes_v3(self, build_id: str, security_id: Optional[str] = None) -> list:
        self._require_development_build(build_id)
        sql = "SELECT * FROM rs_listing_attributes_v3 WHERE build_id = ? AND family = 'static-reference'"
        params: tuple = (build_id,)
        if security_id:
            sql += " AND security_id = ?"
            params += (security_id,)
        return attributes_latest([dict(r) for r in self.conn.execute(sql + " ORDER BY id", params)])

    def master_builds_v3(self) -> list:
        return [dict(r) for r in self.conn.execute(
            "SELECT build_id, family, rule_version, MAX(build_cutoff) AS build_cutoff, "
            "MAX(evidence_cutoff) AS evidence_cutoff, COUNT(*) AS rows FROM rs_security_master_v3 "
            "GROUP BY build_id, family, rule_version ORDER BY MIN(id)")]

    def validations_v2(self, build_id: str) -> dict:
        """{security_id: the latest `bar-validation-v2` row of the build} (outcomes, never prices)."""
        rows = [dict(r) for r in self.conn.execute(
            "SELECT * FROM rs_bar_validation_v2 WHERE build_id = ? ORDER BY id", (build_id,))]
        out = {}
        for row in rows:
            row["reasons"] = json.loads(row["reasons"] or "{}")
            out[row["security_id"]] = row
        return out

    def bar_series_v3(self) -> list:
        """(security_id, symbol, window_from, window_to, sessions) of every v3 series: dates and counts only, of
        DEVELOPMENT sessions (review F4: a holdout session is never counted; a window is shown to 2025-11-30 at most)."""
        last = DEV_END.isoformat()
        return [dict(r) for r in self.conn.execute(
            "SELECT security_id, symbol, MIN(window_from) AS window_from, MIN(MAX(window_to), ?) AS window_to, "
            "COUNT(DISTINCT session_date) AS sessions FROM rs_bars_daily_v3 WHERE session_date <= ? "
            "GROUP BY security_id, symbol ORDER BY security_id, symbol", (last, last))]

    def universe_v3_month_counts(self, build_id: str, family: str) -> dict:
        """{YYYY-MM: {sessions, member_days, securities}} of a universe-v3 build, DEVELOPMENT months only (the
        holdout universe is never counted before the unseal). Counts only, never an input value."""
        rows = self.conn.execute(
            "SELECT substr(as_of_date, 1, 7) AS month, COUNT(DISTINCT as_of_date) AS sessions, "
            "COUNT(DISTINCT as_of_date || '|' || security_id) AS member_days, COUNT(DISTINCT security_id) AS securities "
            "FROM rs_universe_v3_members WHERE build_id = ? AND family = ? AND as_of_date <= ? GROUP BY month "
            "ORDER BY month", (build_id, family, DEV_EVIDENCE_LAST[:10]))
        out = {r["month"]: {"sessions": int(r["sessions"]), "member_days": int(r["member_days"]),
                            "securities": int(r["securities"])} for r in rows}
        for r in self.conn.execute(
                "SELECT substr(as_of_date, 1, 7) AS month, COUNT(DISTINCT as_of_date) AS sessions "
                "FROM rs_universe_v3_counts WHERE build_id = ? AND family = ? AND as_of_date <= ? GROUP BY month",
                (build_id, family, DEV_EVIDENCE_LAST[:10])):
            out.setdefault(r["month"], {"sessions": int(r["sessions"]), "member_days": 0, "securities": 0})
        return dict(sorted(out.items()))

    def counts_v3(self) -> dict:
        out = {}
        for table in FACT_TABLES_V3:
            out[table] = int(self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        return out

    def quarters_done(self) -> set:
        """{(year, quarter)} of the SEC full-index quarters whose L1 listing step ended `done`."""
        done = set()
        for scope, state in self.conn.execute(
                "SELECT c.scope_key, c.state FROM rs_ingestion_checkpoints c JOIN (SELECT scope_key, MAX(id) AS id "
                "FROM rs_ingestion_checkpoints WHERE source = 'sec-listing-index' GROUP BY scope_key) m "
                "ON m.id = c.id"):
            if state == "done" and scope.startswith("listing:") and len(scope) == len("listing:2020Q1"):
                year, quarter = scope[8:12], scope[13:]
                if year.isdigit() and quarter.isdigit():
                    done.add((int(year), int(quarter)))
        return done

    def universe_v3_days_done(self, family: str, build_id: str, rule_version: str) -> set:
        """The sessions whose `universe-v3-build` checkpoint (scope `<rule>:<family>:<build>:<day>`) ended `done`.
        A built session may hold no count row at all (a strict day before any segment is knowable), so "built" is
        read from the build's own checkpoints, never from the presence of count rows (M10A2 Part B)."""
        prefix = f"{rule_version}:{family}:{build_id}:"
        done = set()
        for scope, state in self.conn.execute(
                "SELECT c.scope_key, c.state FROM rs_ingestion_checkpoints c JOIN (SELECT scope_key, MAX(id) AS id "
                "FROM rs_ingestion_checkpoints WHERE source = 'universe-v3-build' GROUP BY scope_key) m "
                "ON m.id = c.id"):
            if state == "done" and scope.startswith(prefix) and len(scope) == len(prefix) + 10:
                done.add(scope[len(prefix):])
        return done


class AsOfViewV3(AsOfViewV2):
    """Every query returns only rows with `knowable_at <= cutoff`; evidence and price paths are sealed."""

    def _rows_v3(self, table: str, where: str = "", params: tuple = ()) -> list:
        if table not in FACT_TABLES_V3:
            raise ResearchStoreReadError("not a v3 fact table")
        sql = f"SELECT * FROM {table} WHERE knowable_at <= ?"
        if where:
            sql += " AND " + where
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY id", (self.cutoff,) + tuple(params))]

    def require_evidence_window(self) -> None:
        """`evidence-seal-v1`: SEC evidence past development needs a verified unseal."""
        if self.cutoff > DEV_EVIDENCE_LAST and not self.unsealed:
            raise SealedReadError(f"{SEAL_VERSION}: SEC evidence knowable after {DEV_EVIDENCE_LAST[:10]} "
                                  "(New York) is sealed; the development master reads development evidence only")

    # ------------------------------------------------------------------ development-only reads (review F4)
    def _development(self) -> Optional[AsOfViewV2]:
        """None when this view may read at its own cutoff (inside development, or unsealed); otherwise a view of the
        same store at `DEV_EVIDENCE_LAST`, so evidence knowable after development is never returned."""
        if self.unsealed or self.cutoff <= DEV_EVIDENCE_LAST:
            return None
        return AsOfViewV2(self.conn, DEV_EVIDENCE_LAST, unsealed=False)

    def filing_index(self, cik: Optional[str] = None, forms: Optional[Iterable[str]] = None) -> list:
        dev = self._development()
        return dev.filing_index(cik, forms) if dev is not None else super().filing_index(cik, forms)

    def listing_events(self, cik: Optional[str] = None) -> list:
        dev = self._development()
        return dev.listing_events(cik) if dev is not None else super().listing_events(cik)

    def item_filings(self, item_codes: Iterable[str]) -> list:
        dev = self._development()
        return dev.item_filings(item_codes) if dev is not None else super().item_filings(item_codes)

    def filing_documents(self, accession: Optional[str] = None) -> list:
        dev = self._development()
        return dev.filing_documents(accession) if dev is not None else super().filing_documents(accession)

    def _master_cutoff(self) -> str:
        return self.cutoff if (self.unsealed or self.cutoff <= DEV_EVIDENCE_LAST) else DEV_EVIDENCE_LAST

    # ------------------------------------------------------------------ sealed SEC evidence
    def cover_facts_v2(self, cik: Optional[str] = None) -> list:
        self.require_evidence_window()
        rows = self._rows_v3("rs_sec_cover_facts_v2", "cik = ?", (cik,)) if cik \
            else self._rows_v3("rs_sec_cover_facts_v2")
        return sorted(rows, key=lambda r: (r["filed_date"], r["accession"], r["id"]))

    def sealed_filing_index(self, cik: Optional[str] = None, forms: Optional[Iterable[str]] = None) -> list:
        self.require_evidence_window()
        return self.filing_index(cik, forms)

    def sealed_listing_events(self, cik: Optional[str] = None) -> list:
        self.require_evidence_window()
        return self.listing_events(cik)

    def sealed_item_filings(self, item_codes: Iterable[str]) -> list:
        self.require_evidence_window()
        return self.item_filings(item_codes)

    # ------------------------------------------------------------------ master v3
    def _build_v3(self, table: str, family: str, build_id: Optional[str]) -> Optional[str]:
        if build_id:
            return build_id
        row = self.conn.execute(f"SELECT build_id FROM {table} WHERE knowable_at <= ? AND family = ? "
                                "ORDER BY id DESC LIMIT 1", (self._master_cutoff(), family)).fetchone()
        return row[0] if row else None

    def _master_rows(self, table: str, where: str, params: tuple) -> list:
        """Rows of a master table knowable by the view's cutoff, capped at development without an unseal (F4)."""
        return [dict(r) for r in self.conn.execute(
            f"SELECT * FROM {table} WHERE knowable_at <= ? AND {where} ORDER BY id",
            (self._master_cutoff(),) + tuple(params))]

    def security_master_v3(self, build_id: Optional[str] = None) -> list:
        """The `strict` master as of the cutoff: the latest version of each segment knowable by then."""
        build = self._build_v3("rs_security_master_v3", "strict", build_id)
        if build is None:
            return []
        return master_latest(self._master_rows("rs_security_master_v3", "build_id = ? AND family = 'strict'",
                                               (build,)))

    def listing_attributes_v3(self, build_id: Optional[str] = None, security_id: Optional[str] = None) -> list:
        build = self._build_v3("rs_listing_attributes_v3", "strict", build_id)
        if build is None:
            return []
        where, params = "build_id = ? AND family = 'strict'", (build,)
        if security_id:
            where += " AND security_id = ?"
            params += (security_id,)
        return attributes_latest(self._master_rows("rs_listing_attributes_v3", where, params))

    # ------------------------------------------------------------------ bars v3 (sealed)
    def daily_bars_v3(self, security_id: str, start: str, end: str, symbol: Optional[str] = None) -> list:
        """Raw daily bars of ONE segment series (scope `bars-v3-segment`) for [start, end]. Sealed."""
        if not start or not end:
            raise SealedReadError("a price read needs an explicit start and end")
        guard_range(start, end, unsealed=self.unsealed, what="daily bars")
        where = "security_id = ? AND session_date >= ? AND session_date <= ?"
        params: tuple = (security_id, start, end)
        if symbol:
            where += " AND symbol = ?"
            params += (symbol,)
        rows = guard_rows(self._rows_v3("rs_bars_daily_v3", where, params), unsealed=self.unsealed,
                          what="daily bars")
        return sorted(_latest(rows, ("security_id", "symbol", "session_date")),
                      key=lambda r: (r["session_date"], r["symbol"]))

    def security_bars_v3(self, security_id: str, start: str, end: str) -> list:
        """ONE bar per session of a segment (its symbol runs merged; on an overlap session the earlier run's bar,
        the runs agreeing within `bar-validation-v2` tolerance or the security failing validation). Sealed."""
        out: dict = {}
        for row in sorted(self.daily_bars_v3(security_id, start, end),
                          key=lambda r: (r["session_date"], r["window_from"], r["symbol"])):
            out.setdefault(row["session_date"], row)     # the run whose window starts first
        return [out[k] for k in sorted(out)]

    def close_by_symbol_v3(self, symbol: str, session_date: str) -> Optional[float]:
        """The raw close of whatever segment traded as `symbol` on that session: a bar of a series whose
        `bars-window-v2` window (the days the symbol was that segment's) holds the session. Sealed. Several
        different closes (ambiguous) -> None."""
        guard_range(session_date, session_date, unsealed=self.unsealed, what="daily bars")
        rows = self._rows_v3("rs_bars_daily_v3", "symbol = ? AND session_date = ? AND window_from <= ? AND "
                             "window_to >= ?", (symbol, session_date, session_date, session_date))
        closes = {r["close"] for r in _latest(guard_rows(rows, unsealed=self.unsealed, what="daily bars"),
                                              ("security_id", "symbol", "session_date"))}
        return closes.pop() if len(closes) == 1 else None

    def universe_v3(self, as_of_date: str, rule_version: str, family: str, build_id: Optional[str] = None) -> list:
        guard_range(as_of_date, as_of_date, unsealed=self.unsealed, what="universe inputs")
        where, params = "as_of_date = ? AND rule_version = ? AND family = ?", (as_of_date, rule_version, family)
        if build_id:
            where += " AND build_id = ?"
            params += (build_id,)
        rows = self._rows_v3("rs_universe_v3_members", where, params)
        for row in rows:
            row["inputs"] = json.loads(row["inputs"] or "{}")
        return sorted(_latest(rows, ("security_id",)), key=lambda r: r["security_id"])

    def universe_v3_counts(self, as_of_date: str, rule_version: str, family: str,
                           build_id: Optional[str] = None) -> dict:
        guard_range(as_of_date, as_of_date, unsealed=self.unsealed, what="universe inputs")
        where, params = "as_of_date = ? AND rule_version = ? AND family = ?", (as_of_date, rule_version, family)
        if build_id:
            where += " AND build_id = ?"
            params += (build_id,)
        return {r["reason"]: r["count"] for r in _latest(self._rows_v3("rs_universe_v3_counts", where, params),
                                                         ("reason",))}


def master_latest(rows: list) -> list:
    """The latest version of each (security_id) segment (a segment id names exactly one segment)."""
    for row in rows:
        row["evidence"] = json.loads(row["evidence"] or "{}") if isinstance(row["evidence"], str) else row["evidence"]
    out = _latest(rows, ("security_id",))
    return sorted(out, key=lambda r: (r["cik"], r["class_key"], r["segment_no"]))


def attributes_latest(rows: list) -> list:
    for row in rows:
        row["_from"] = row["valid_from"] or ""
    out = _latest(rows, ("security_id", "attribute", "value", "_from"))
    for row in out:
        row.pop("_from", None)
    return sorted(out, key=lambda r: (r["security_id"], r["attribute"], r["valid_from"] or "", r["id"]))


def open_reader_v3(path) -> ResearchStoreReaderV3:
    return ResearchStoreReaderV3(path)


__all__ = ["ResearchStoreReaderV3", "AsOfViewV3", "open_reader_v3", "DEV_EVIDENCE_LAST", "EVIDENCE_SEAL_RULE",
           "master_latest", "attributes_latest"]
