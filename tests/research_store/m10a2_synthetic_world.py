"""
M10A2 Part A close (mission prompt §7 item 2): ONE synthetic research store holding every regression pattern
of §8.3, run through the M10A logic and the M10A2 logic on the SAME raw facts:

  M10A (before):  listing forms (index + submissions) -> `dei-cover-v1` (R1 page, positional) ->
                  `security-master-v2` (strict) -> `bars-v2-asof` -> `universe-v2` (strict)
  M10A2 (after):  listing forms (index + submissions) -> `dei-cover-v2` (XBRL instance, by context) ->
                  `security-master-v3` (strict) -> `bars-window-v2` -> `bar-validation-v2` -> `universe-v3`

Every issuer, symbol, filing and price is INVENTED ("SYN ... LIKE"; tickers end in X, except the reused `S`).
The R1 pages are generated in the column layout of multi-class covers (one column per class context) that the
M10A Part B sample showed; the instances carry one class-of-stock member per class. No request is made: the SEC
and the vendor are fake transports. No research-store content, no protected data.

`run(workdir)` builds the store and returns the comparison; `to_markdown(result)` renders the before/after tables;
`python -m tests.research_store.m10a2_synthetic_world <out.md>` (repository root, PYTHONPATH=src) writes them.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from src.research_store import backfill_v2, backfill_v3
from src.research_store.alpaca import AlpacaClient, BARS_PATH
from src.research_store.http import HttpResponse
from src.research_store.rate_limit import RequestBudget
from src.research_store.reader_v2 import ResearchStoreReaderV2
from src.research_store.reader_v3 import ResearchStoreReaderV3
from src.research_store.sec_edgar import SecEdgarClient, quarter_index_path
from src.research_store.sec_items import MAP_VERSION
from src.research_store.sec_listing import archive_path, ingest_cover_facts, select_cover_targets
from src.research_store.symbols import check_symbol
from src.research_store.timeutil import ResearchCalendar
from src.research_store.universe_v2 import RULE_VERSION as UNIVERSE_V2
from src.research_store.universe_v3 import RULE_VERSION as UNIVERSE_V3, final_rows
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import (FakeClock, fake_alpaca_keys, fake_limiter, fake_sec_contact, ok_json,
                                           ok_text)

START, END = "2016-01-01", "2025-11-30"
PROBES = ("2019-12-18", "2020-06-17", "2022-12-14", "2025-10-15")
BUILD_TIME = "2026-12-15T12:00:00Z"
CAL = ResearchCalendar()
HEADER = "Description: Master Index\n\nCIK|Company Name|Form Type|Date Filed|Filename\n" + "-" * 40 + "\n"
ITEM_TYPES = {"2.01": "acquisition_or_disposition", "3.01": "delisting_notice"}
NASDAQ, NYSE = "The Nasdaq Stock Market LLC", "New York Stock Exchange"


@dataclass
class Line:
    member: str
    title: str
    symbol: Optional[str]
    exchange: Optional[str]
    reg: str = "12b"                                   # "12g": Security12gTitle (registered, not exchange-listed)


@dataclass
class Co:
    label: str                                         # the §8.3 regression pattern it reproduces
    cik: int
    name: str
    lines: Callable[[str], List[Line]]                 # the cover lines of a filing filed on that date
    ks: List[str]
    qs: List[str]
    events: List[Tuple[str, str]] = field(default_factory=list)       # (listing form, filed date)
    eight_k: List[Tuple[str, str]] = field(default_factory=list)      # (filed date, item)
    r1: str = "auto"                                   # "auto" | "no-title-label" (XOM-like R1 rows)
    default_context: bool = False                      # a single class in a context without dimensions
    entities: Tuple[str, ...] = ()                     # the vendor entities of its own classes

    @property
    def cik10(self) -> str:
        return f"{self.cik:010d}"


def _year_dates(first: int, last: int, month_days, until: str = END, since: str = "2019-01-01") -> List[str]:
    out = [f"{y}-{md}" for y in range(first, last + 1) for md in month_days]
    return sorted(d for d in out if since <= d <= until)


CAL_K = _year_dates(2019, 2025, ["02-20"])
CAL_Q = _year_dates(2019, 2025, ["05-05", "08-05", "11-05"])


def _const(*lines):
    return lambda filed: list(lines)


def world() -> List[Co]:
    jpm_lines = _const(
        Line("CommonStockMember", "Common stock", "JPMX", NYSE),
        Line("DepositarySharesSeriesDDMember", "Depositary Shares, each representing a one-four hundredth interest in "
             "a share of 5.75% Non-Cumulative Preferred Stock, Series DD", "JPMX PR D", NYSE),
        Line("GuaranteeNotes2028Member", "Guarantee of Callable Step-Up Fixed Rate Notes due April 26, 2028 of SYN "
             "Financial Company LLC", "JPMX/28", NYSE))
    xom_lines = _const(Line("CommonStockMember", "Common Stock, without par value", "XOMX", NYSE),
                       Line("Notes2024Member", "0.142% Notes due 2024", "XOMX24", NYSE))

    def aapl(filed):
        common = Line("CommonStockMember", "Common Stock, $0.00001 par value per share",
                      "�" if filed == "2020-08-05" else "AAPX", NASDAQ)
        notes = Line("Notes2029Member", "1.375% Notes due 2029", None, NYSE)
        return [common, notes] if filed >= "2020-08-05" else [common]

    def meta(filed):
        title = ("Class A Common Stock, $0.000006 par value" if filed < "2021-01-01"
                 else "Class A Common Stock, par value $0.000006 per share")
        return [Line("CommonClassAMember", title, "FBX" if filed < "2022-06-09" else "METX", NASDAQ),
                Line("CommonClassBMember", "Class B Common Stock, $0.000006 par value", None, None, reg="12g")]

    def brk(filed):
        return [Line("CommonClassAMember", "Class A Common Stock", "BRKX.A", NYSE),
                Line("CommonClassBMember", "Class B Common Stock", "BRKX-B" if filed[:4] == "2022" else "BRKX.B", NYSE),
                Line("SeniorNotes2027Member", "1.125% Senior Notes due 2027", "BRK27", NYSE)]

    def jcp(filed):
        if filed >= "2020-06-01":   # after the delisting: the 12(b) line kept with `*` as symbol and exchange
            return [Line("CommonStockMember", "Common Stock of 50 cents par value", "*", "*")]
        return [Line("CommonStockMember", "Common Stock of 50 cents par value", "JCPX", NYSE)]

    sentinel_lines = _const(Line("CommonClassAMember", "Class A common stock, $0.0001 par value", "S", NYSE),
                            Line("CommonClassBMember", "Class B common stock, $0.0001 par value", None, None, "12g"))
    return [
        Co("JPM: notes and preferred interleaved; their Form 25/15/8-A are evidence only", 2000001,
           "SYN JPM-LIKE BANCORP", jpm_lines, CAL_K, CAL_Q,
           events=[("8-A12B", "2016-03-01"), ("CERTNYS", "2016-03-02"), ("25-NSE", "2021-03-10"),
                   ("15-12B", "2021-04-12"), ("8-A12B", "2021-05-20"), ("CERTNYS", "2021-05-21"),
                   ("25-NSE", "2023-09-01"), ("15-12B", "2023-09-20")],
           eight_k=[("2021-03-01", "3.01")], entities=("jpm",)),
        Co("XOM: NYSE; R1 rows carry no class title; a notes 3.01", 2000002, "SYN XOM-LIKE OIL", xom_lines,
           CAL_K, CAL_Q, events=[("8-A12B", "2019-06-20"), ("CERTNYS", "2019-06-21"), ("25-NSE", "2024-05-01"),
                                 ("15-12B", "2024-05-20")],
           eight_k=[("2023-03-01", "3.01")], r1="no-title-label", entities=("xom",)),
        Co("AAPL: Nasdaq; notes on NYSE (8-A12B + CERTNYS); a U+FFFD symbol", 2000003, "SYN AAPL-LIKE DEVICES",
           aapl, CAL_K, CAL_Q, events=[("8-A12B", "2020-05-11"), ("CERTNYS", "2020-05-12")], entities=("aapl",)),
        Co("MSFT: Nasdaq; a notes CERTNYS", 2000004, "SYN MSFT-LIKE SOFTWARE",
           _const(Line("CommonStockMember", "Common stock, $0.00000625 par value per share", "MSFX", "NASDAQ")),
           CAL_K, CAL_Q, events=[("8-A12B", "2019-11-01"), ("CERTNYS", "2019-11-04")], default_context=True,
           entities=("msft",)),
        Co("META: FB->META rename; par wording changes; Class B (12(g)) never a member", 2000005,
           "SYN META-LIKE PLATFORMS", meta, CAL_K, CAL_Q, entities=("meta",)),
        Co("Sprint `S`: acquired 2020 (8-K 2.01, Form 25)", 2000006, "SYN SPRINT-LIKE WIRELESS",
           _const(Line("CommonStockMember", "Common Stock, $0.01 par value", "S", NYSE)),
           [], ["2019-08-05", "2019-11-04", "2020-02-03"],
           events=[("8-A12B", "2018-03-01"), ("CERTNYS", "2018-03-02"), ("25-NSE", "2020-03-23"),
                   ("15-12B", "2020-04-13")], eight_k=[("2020-04-01", "2.01")], default_context=True,
           entities=("sprint",)),
        Co("SentinelOne `S`: listed 2021 (reuses Sprint's symbol)", 2000007, "SYN SENTINEL-LIKE SECURITY",
           sentinel_lines, ["2022-03-30", "2023-03-30", "2024-03-28", "2025-03-27"],
           _year_dates(2021, 2025, ["06-05", "09-05", "12-05"], since="2021-09-01"),
           events=[("8-A12B", "2021-06-28"), ("CERTNYS", "2021-06-29")], entities=("sentinel",)),
        Co("GOOGL/GOOG: two listed common classes, Nasdaq", 2000008, "SYN ALPHABET-LIKE",
           _const(Line("CommonClassAMember", "Class A Common Stock, $0.001 par value", "GOOXL",
                       "Nasdaq Global Select Market"),
                  Line("CapitalClassCMember", "Class C Capital Stock, $0.001 par value", "GOOX",
                       "Nasdaq Global Select Market")), CAL_K, CAL_Q, entities=("goog-a", "goog-c")),
        Co("BRK.A/BRK.B: two listed common classes, NYSE; notes; `BRK-B` spelling", 2000009,
           "SYN BERKSHIRE-LIKE HOLDINGS", brk, CAL_K, CAL_Q, events=[("8-A12B", "2019-03-11"), ("CERTNYS", "2019-03-12")],
           entities=("brk-a", "brk-b")),
        Co("Delisted (JCP): 8-K 3.01, Form 25; the next cover shows `*`", 2000010, "SYN JCP-LIKE STORES", jcp,
           ["2020-03-20"], ["2019-09-06", "2019-12-06", "2020-06-12", "2020-09-11"],
           events=[("25-NSE", "2020-05-18")], eight_k=[("2020-05-15", "3.01")], default_context=True,
           entities=("jcp",)),
        Co("Coverage gap: a 3.01 after the last fetched cover, an unfetched 10-Q in the 120 days", 2000011,
           "SYN GAP-LIKE INDUSTRIES", _const(Line("CommonStockMember", "Common Stock", "GAPX", NYSE)), CAL_K, CAL_Q,
           eight_k=[("2025-03-10", "3.01")], default_context=True, entities=("gap",)),
        Co("Sealed closure: acquired 2025-09 (Form 25, 8-K 2.01); the 120 days end after 2025-11-30", 2000012,
           "SYN SEALED-LIKE THERAPEUTICS", _const(Line("CommonStockMember", "Common Stock", "SLDX", NASDAQ)),
           CAL_K, [d for d in CAL_Q if d <= "2025-08-05"],
           events=[("25-NSE", "2025-09-05")], eight_k=[("2025-09-15", "2.01")], default_context=True,
           entities=("sealed",)),
    ]


# ---------------------------------------------------------------------------- the vendor (one price per entity)
#: symbol -> [(asof from, asof to, entity)]: the vendor's symbol map; `S` names Sprint until its merger and
#: SentinelOne from its listing; FB/META is one entity under two symbols.
SYMBOL_MAP = {"JPMX": [(None, None, "jpm")], "XOMX": [(None, None, "xom")], "AAPX": [(None, None, "aapl")],
              "MSFX": [(None, None, "msft")], "FBX": [(None, "2022-06-08", "meta")],
              "METX": [("2022-06-09", None, "meta")], "S": [(None, "2020-04-01", "sprint"),
                                                         ("2021-06-30", None, "sentinel")],
              "GOOXL": [(None, None, "goog-a")], "GOOX": [(None, None, "goog-c")], "BRKX.A": [(None, None, "brk-a")],
              "BRKX.B": [(None, None, "brk-b")], "JCPX": [(None, "2020-05-27", "jcp")],
              "GAPX": [(None, None, "gap")], "SLDX": [(None, "2025-09-12", "sealed")], "SPY": [(None, None, "spy")]}
#: entity -> (first session, last session, close, volume): every entity has its own price, so a bar attached to
#: the wrong issuer is visible by its close.
ENTITIES = {"jpm": ("2015-06-01", END, 120.0, 2_000_000), "xom": ("2015-06-01", END, 80.0, 2_000_000),
            "aapl": ("2015-06-01", END, 150.0, 2_000_000), "msft": ("2015-06-01", END, 300.0, 1_000_000),
            "meta": ("2015-06-01", END, 200.0, 1_000_000), "sprint": ("2015-06-01", "2020-03-31", 8.0, 9_000_000),
            "sentinel": ("2021-06-30", END, 25.0, 3_000_000), "goog-a": ("2015-06-01", END, 101.0, 1_000_000),
            "goog-c": ("2015-06-01", END, 102.0, 1_000_000), "brk-a": ("2015-06-01", END, 400_000.0, 1_000),
            "brk-b": ("2015-06-01", END, 300.0, 1_000_000), "jcp": ("2015-06-01", "2020-05-27", 6.0, 5_000_000),
            "gap": ("2015-06-01", END, 30.0, 1_000_000), "sealed": ("2015-06-01", "2025-09-12", 45.0, 1_000_000),
            "spy": ("2015-06-01", END, 350.0, 50_000_000)}
PRICE_OWNER = {v[2]: k for k, v in ENTITIES.items()}


def _entity(symbol: str, asof: Optional[str]) -> Optional[str]:
    day = asof or END
    for lo, hi, entity in SYMBOL_MAP.get(symbol, []):
        if (lo is None or day >= lo) and (hi is None or day <= hi):
            return entity
    return None


def vendor_bars(url, headers, params):
    symbol, asof = params["symbols"], params.get("asof")
    entity = _entity(symbol, asof)
    rows = []
    if entity:
        first, last, close, volume = ENTITIES[entity]
        lo, hi = max(first, params["start"][:10]), min(last, params["end"][:10])
        if lo <= hi:
            rows = [{"t": f"{d.isoformat()}T05:00:00Z", "o": close, "h": close, "l": close, "c": close, "v": volume,
                     "n": 10, "vw": close} for d in CAL.sessions(date.fromisoformat(lo), date.fromisoformat(hi))]
    return HttpResponse(200, json.dumps({"bars": {symbol: rows}, "next_page_token": None}).encode("utf-8"), {})


# ---------------------------------------------------------------------------- the SEC (filings and documents)
@dataclass
class Filing:
    co: Co
    form: str
    filed: str
    accession: str
    primary: str


def filings(companies: List[Co]) -> List[Filing]:
    out: List[Filing] = []
    for co in companies:
        seq = 0
        rows = [("10-K", d) for d in co.ks] + [("10-Q", d) for d in co.qs] + list(co.events)
        for form, filed in sorted(rows, key=lambda r: (r[1], r[0])):
            seq += 1
            acc = f"{co.cik10}-{filed[2:4]}-{seq:06d}"
            stem = co.name.split()[1].split("-")[0].lower()
            primary = (f"{stem}-{filed.replace('-', '')}.htm" if form in ("10-K", "10-Q")
                       else f"{form.lower().replace('-', '')}.xml")
            out.append(Filing(co, form, filed, acc, primary))
    return out


def _quarter(day: str) -> Tuple[int, int]:
    return int(day[:4]), (int(day[5:7]) - 1) // 3 + 1


def instance(f: Filing) -> str:
    lines = f.co.lines(f.filed)
    cik = f.co.cik10
    period = "<xbrli:period><xbrli:instant>{}</xbrli:instant></xbrli:period>".format(f.filed)

    def ctx(cid, member=None):
        seg = (f'<xbrli:segment><xbrldi:explicitMember dimension="us-gaap:StatementClassOfStockAxis">'
               f'x:{member}</xbrldi:explicitMember></xbrli:segment>' if member else "")
        return (f'<xbrli:context id="{cid}"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">{cik}'
                f'</xbrli:identifier>{seg}</xbrli:entity>{period}</xbrli:context>')

    single = f.co.default_context and len(lines) == 1
    contexts = [ctx("D")] + ([] if single else [ctx(f"C{i}", ln.member) for i, ln in enumerate(lines)])
    facts = [f'<dei:DocumentType contextRef="D">{f.form}</dei:DocumentType>',
             f'<dei:EntityFileNumber contextRef="D">001-{f.co.cik % 100000:05d}</dei:EntityFileNumber>']
    ref = (lambda i: "D") if single else (lambda i: f"C{i}")
    # facts written concept by concept, in reverse class order (never paired by position)
    for i, ln in reversed(list(enumerate(lines))):
        concept = "Security12bTitle" if ln.reg == "12b" else "Security12gTitle"
        facts.append(f'<dei:{concept} contextRef="{ref(i)}">{ln.title}</dei:{concept}>')
    for i, ln in enumerate(lines):
        if ln.symbol is not None:
            facts.append(f'<dei:TradingSymbol contextRef="{ref(i)}">{ln.symbol}</dei:TradingSymbol>')
    for i, ln in reversed(list(enumerate(lines))):
        if ln.exchange is not None:
            facts.append(f'<dei:SecurityExchangeName contextRef="{ref(i)}">{ln.exchange}</dei:SecurityExchangeName>')
    return ('<?xml version="1.0" encoding="utf-8"?>\n<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" '
            'xmlns:dei="http://xbrl.sec.gov/dei/2023" xmlns:xbrldi="http://xbrl.org/2006/xbrldi" '
            'xmlns:us-gaap="http://fasb.org/us-gaap/2023" xmlns:x="http://synthetic.example/2023">\n'
            + "\n".join(contexts + facts) + "\n</xbrli:xbrl>\n")


def r1_page(f: Filing) -> str:
    """The rendered cover (R1.htm): one column per class context, empty cells where a class has no fact."""
    lines = [ln for ln in f.co.lines(f.filed)]
    title_label = "Title of each class" if f.co.r1 == "no-title-label" else "Title of 12(b) Security"
    rows = ["<tr><th>Cover</th>" + "".join(f"<th>{ln.member}</th>" for ln in lines) + "</tr>"]

    def row(label, values):
        return f"<tr><td>{label}</td>" + "".join(f"<td>{v or ''}</td>" for v in values) + "</tr>"

    rows.append(row("Document Type", [f.form] + [""] * (len(lines) - 1)))
    rows.append(row(title_label, [ln.title if ln.reg == "12b" else "" for ln in lines]))
    rows.append(row("Title of 12(g) Security", [ln.title if ln.reg == "12g" else "" for ln in lines]))
    rows.append(row("Trading Symbol", [ln.symbol for ln in lines]))
    rows.append(row("Security Exchange Name", [ln.exchange for ln in lines]))
    return "<html><body><table>" + "".join(rows) + "</table></body></html>"


def sec_transport(companies: List[Co], all_filings: List[Filing]):
    from tests.research_store._helpers import FakeTransport
    routes: Dict[str, list] = {}
    by_quarter: Dict[Tuple[int, int], List[str]] = {}
    for f in all_filings:
        by_quarter.setdefault(_quarter(f.filed), []).append(
            f"{f.co.cik}|{f.co.name}|{f.form}|{f.filed}|edgar/data/{f.co.cik}/{f.accession}.txt")
    first_y, last_y = int(START[:4]), int(END[:4])
    for y in range(first_y, last_y + 1):
        for q in range(1, 5):
            routes[quarter_index_path(y, q)] = [ok_text(HEADER + "".join(l + "\n" for l in by_quarter.get((y, q), [])))]
    for co in companies:
        own = [f for f in all_filings if f.co is co]
        recent = {"accessionNumber": [], "filingDate": [], "reportDate": [], "acceptanceDateTime": [], "form": [],
                  "fileNumber": [], "items": [], "primaryDocument": []}
        for f in sorted(own, key=lambda x: x.filed, reverse=True):
            recent["accessionNumber"].append(f.accession)
            recent["filingDate"].append(f.filed)
            recent["reportDate"].append("")
            recent["acceptanceDateTime"].append(f"{f.filed}T20:05:00.000Z")
            recent["form"].append(f.form)
            recent["fileNumber"].append(f"001-{co.cik % 100000:05d}")
            recent["items"].append("")
            recent["primaryDocument"].append(f.primary)
        routes[f"/submissions/CIK{co.cik10}.json"] = [ok_json({"name": co.name, "filings": {"recent": recent,
                                                                                           "files": []}})]
        for f in own:
            if f.form in ("10-K", "10-Q"):
                routes[archive_path(co.cik10, f.accession, "R1.htm")] = [ok_text(r1_page(f))]
                stem = f.primary.rsplit(".", 1)[0]
                routes[archive_path(co.cik10, f.accession, f"{stem}_htm.xml")] = [ok_text(instance(f))]
    return FakeTransport(routes)


# ---------------------------------------------------------------------------- the run
def _emit(_record):
    return None


def _clients(transport):
    clock = FakeClock()
    sec = SecEdgarClient(transport=transport, budget=RequestBudget("sec", None), contact=fake_sec_contact(),
                         limiter=fake_limiter(1000, 1.0, clock), sleep=clock.sleep)
    return sec, clock


def _alpaca():
    from tests.research_store._helpers import FakeTransport
    clock = FakeClock()
    transport = FakeTransport({BARS_PATH: [vendor_bars]})
    client = AlpacaClient(transport=transport, budget=RequestBudget("alpaca", None), keys=fake_alpaca_keys(),
                          limiter=fake_limiter(1000, 1.0, clock), sleep=clock.sleep)
    return client, transport


def build_store(path: str) -> dict:
    """The raw facts of the steps allowed on `main` (index + submissions, 8-K items, corporate actions), once."""
    companies = world()
    all_filings = filings(companies)
    transport = sec_transport(companies, all_filings)
    sec, _ = _clients(transport)
    with ResearchStoreWriter(path) as writer:
        writer.migrate_v2()
        writer.migrate_v3()
        backfill_v2.listing_forms(sec, writer, start=START, end=END, run_id="synthetic", emit=_emit,
                                  steps=("index", "submissions"))
        for co in companies:                                  # what the M09 8-K step stores (items only)
            for n, (filed, item) in enumerate(co.eight_k, start=1):
                acc = f"{co.cik10}-{filed[2:4]}-8{n:05d}"
                stamp = f"{filed}T21:30:00Z"
                writer.add_filing_8k(accession=acc, cik=co.cik10, form="8-K", filed_date=filed,
                                     acceptance_datetime=stamp, fetched_at=BUILD_TIME, company_name=co.name)
                writer.add_filing_items(accession=acc, items=[(item, ITEM_TYPES[item])], map_version=MAP_VERSION,
                                        acceptance_datetime=stamp, fetched_at=BUILD_TIME)
        writer.add_corporate_action_v2(action_type="cash_dividend", symbol="JPMX", effective_date="2020-03-02",
                                       effective_field="ex_date", details={"rate": 0.9}, knowable_basis="synthetic",
                                       knowable_at="2020-02-14T12:00:00Z", fetched_at=BUILD_TIME)
        writer.commit()
    return {"companies": companies, "filings": all_filings, "transport": transport, "sec": sec}


def run_before(path: str, ctx: dict) -> dict:
    """M10A logic: `dei-cover-v1` (R1 first) -> `security-master-v2` strict -> `bars-v2-asof` -> `universe-v2`."""
    with ResearchStoreWriter(path) as writer:
        with ResearchStoreReaderV2(path) as reader:
            view = reader.as_of_v2(BUILD_TIME)
            targets = select_cover_targets(view.filing_index(), view.listing_events())
        cover = ingest_cover_facts(ctx["sec"], writer, targets=targets, run_id="before", fetched_at=BUILD_TIME)
        writer.commit()
        build = backfill_v2.master_build(writer, mode="strict", run_id="before", emit=_emit, build_time=BUILD_TIME)
        with ResearchStoreReaderV2(path) as reader:
            bar_targets = backfill_v2.bars_targets(reader, mode="strict", build_id=build["build_id"], start=START,
                                                   end=END)
        client, alpaca = _alpaca()
        bars = backfill_v2.bars(client, writer, targets=bar_targets, run_id="before", emit=_emit)
        for day in PROBES:
            backfill_v2.universe(writer, mode="strict", build_id=build["build_id"], start=day, end=day,
                                 run_id="before", emit=_emit)
        writer.commit()
    return {"cover": cover, "build": build, "bars": bars, "bar_requests": alpaca.calls}


def run_after(path: str, ctx: dict) -> dict:
    """M10A2 logic: `dei-cover-v2` -> `security-master-v3` strict -> `bars-window-v2` -> `bar-validation-v2` ->
    `universe-v3`."""
    with ResearchStoreWriter(path) as writer:
        cover = backfill_v3.cover_v2(ctx["sec"], writer, end=END, run_id="after", emit=_emit)
        build = backfill_v3.master_build_v3(writer, family="strict", run_id="after", emit=_emit,
                                            build_time=BUILD_TIME)
        with ResearchStoreReaderV3(path) as reader:
            series = backfill_v3.bars_series(reader, family="strict", build_id=build["build_id"], start=START, end=END)
        client, alpaca = _alpaca()
        bars = backfill_v3.bars_v3(client, writer, series=series, run_id="after", emit=_emit)
        validation = backfill_v3.validation(writer, family="strict", build_id=build["build_id"], end=END,
                                            run_id="after", emit=_emit)
        for day in PROBES:
            backfill_v3.universe_v3(writer, family="strict", build_id=build["build_id"], start=day, end=day,
                                    run_id="after", emit=_emit)
        writer.commit()
    return {"cover": cover, "build": build, "bars": bars, "validation": validation, "series": series,
            "bar_requests": alpaca.calls}


def _cik_of(sid: str) -> str:
    return sid.split(":")[1]


def run(workdir: str) -> dict:
    """Two stores with the SAME raw facts: one runs the M10A logic, the other the M10A2 logic."""
    before_path = os.path.join(workdir, "before", "research_sample_synthetic.db")
    after_path = os.path.join(workdir, "after", "research_sample_synthetic.db")
    os.makedirs(os.path.dirname(before_path), exist_ok=True)
    os.makedirs(os.path.dirname(after_path), exist_ok=True)
    ctx_before = build_store(before_path)
    before = run_before(before_path, ctx_before)
    ctx_after = build_store(after_path)
    after = run_after(after_path, ctx_after)
    return {"before_path": before_path, "after_path": after_path, "ctx": ctx_after, "before": before,
            "after": after, "summary": _merge(before_path, after_path, ctx_after, before, after)}


def _merge(before_path, after_path, ctx, before, after) -> dict:
    """Per issuer: the v2 facts read from the before store, the v3 facts from the after store."""
    v2 = summarize_v2(before_path, ctx, before)
    v3 = summarize_v3(after_path, ctx, after)
    issuers = {cik: {**v2["issuers"][cik], **v3["issuers"][cik]} for cik in v2["issuers"]}
    return {"issuers": issuers, "cross_issuer_bars": {"v2": v2["foreign"], "v3": v3["foreign"]},
            "v3_counts": v3["counts"], "v3_validation_reasons": v3["reasons"], "v3_series": v3["series"],
            "requests": {"alpaca_v2": len(before["bar_requests"]), "alpaca_v3": len(after["bar_requests"])},
            "cover_v3": {k: v for k, v in after["cover"].items() if isinstance(v, int)},
            "cover_v1": {k: v for k, v in before["cover"].items() if isinstance(v, int)}}


def _foreign(rows, ctx) -> List[dict]:
    own_prices = {co.cik10: {ENTITIES[e][2] for e in co.entities} for co in ctx["companies"]}
    out = []
    for sid, symbol, close, n in rows:
        if sid.startswith("benchmark"):
            continue
        cik = _cik_of(sid)
        if cik in own_prices and close not in own_prices[cik]:
            out.append({"security": sid, "symbol": symbol, "bars": n, "price_of": PRICE_OWNER.get(close, "?")})
    return out


def summarize_v2(path: str, ctx: dict, before: dict) -> dict:
    build_id = before["build"]["build_id"]
    issuers: Dict[str, dict] = {}
    with ResearchStoreReaderV2(path) as reader:
        view = reader.as_of_v2(BUILD_TIME)
        master = view.security_master(build_id)
        links = view.ticker_intervals(build_id)
        covers = view.cover_facts()
        members = {day: view.universe_v2(day, UNIVERSE_V2, "strict", build_id) for day in PROBES}
        bars = reader.conn.execute("SELECT security_id, symbol, close, COUNT(*) FROM rs_bars_daily_v2 "
                                   "GROUP BY security_id, symbol, close").fetchall()
    for co in ctx["companies"]:
        cik = co.cik10
        rows = [r for r in covers if r["cik"] == cik and r.get("parse_source") != "none"]
        segs = sorted((m for m in master if m["cik"] == cik), key=lambda m: (m["class_key"], m["listed_from"] or ""))
        own_links = [l for l in links if _cik_of(l["security_id"]) == cik and l["symbol"]]
        issuers[cik] = {
            "label": co.label, "name": co.name,
            "v1_cover_rows": len(rows),
            "v1_symbol_rows_without_title": sum(1 for r in rows if r.get("trading_symbol") and not r.get("class_title")),
            "v2_segments": [{"id": m["security_id"], "from": m["listed_from"], "to": m["listed_to"],
                             "exchange": m["exchange"], "type": m["security_type"]} for m in segs],
            "v2_links": [{"id": l["security_id"], "symbol": l["symbol"], "from": l["valid_from"], "to": l["valid_to"],
                          "confidence": l["confidence"]} for l in own_links],
            "v2_junk_links": sorted({l["symbol"] for l in own_links if check_symbol(l["symbol"])[0] is None}),
            "v2_members": {day: sorted(r.get("symbol") or "?" for r in members[day]
                                       if not r["security_id"].startswith("benchmark")
                                       and _cik_of(r["security_id"]) == cik) for day in PROBES}}
    return {"issuers": issuers, "foreign": _foreign(bars, ctx)}


def summarize_v3(path: str, ctx: dict, after: dict) -> dict:
    build_id = after["build"]["build_id"]
    issuers: Dict[str, dict] = {}
    with ResearchStoreReaderV3(path) as reader:
        master, attrs = final_rows(reader, build_id, "strict")
        view = reader.as_of_v3(BUILD_TIME)
        members = {day: view.universe_v3(day, UNIVERSE_V3, "strict", build_id) for day in PROBES}
        counts = {day: view.universe_v3_counts(day, UNIVERSE_V3, "strict", build_id) for day in PROBES}
        validations = [dict(r) for r in reader.conn.execute(
            "SELECT * FROM rs_bar_validation_v2 WHERE build_id = ? ORDER BY id", (build_id,))]
        bars = reader.conn.execute("SELECT security_id, symbol, close, COUNT(*) FROM rs_bars_daily_v3 "
                                   "GROUP BY security_id, symbol, close").fetchall()
    reasons: Dict[str, int] = {}
    for co in ctx["companies"]:
        cik = co.cik10
        segs = sorted((m for m in master if m["cik"] == cik), key=lambda m: m["security_id"])
        sids = {m["security_id"] for m in segs}
        own_val = [v for v in validations if v["security_id"] in sids]
        for v in own_val:
            if v.get("first_fail_reason"):
                reasons[v["first_fail_reason"]] = reasons.get(v["first_fail_reason"], 0) + 1
        issuers[cik] = {
            "v3_segments": [{"id": m["security_id"], "from": m["listed_from"], "to": m["listed_to"],
                             "status": m["status"], "rule": m["close_rule"], "dating": m["close_dating"],
                             "notes": sorted(k for k in ((m.get("evidence") or {}).get("notes") or {})
                                             if k.startswith(("coverage_gap", "symbol-invalid", "closure-window",
                                                              "form25")))} for m in segs],
            "v3_symbols": [{"id": a["security_id"], "symbol": a["value"], "from": a["valid_from"],
                            "to": a["valid_to"]} for a in attrs if a["security_id"] in sids
                           and a["attribute"] == "symbol"],
            "v3_exchanges": sorted({a["value"] for a in attrs if a["security_id"] in sids
                                    and a["attribute"] == "exchange"}),
            "v3_validation": own_val,
            "v3_members": {day: sorted(_member_symbol(r) for r in members[day] if _cik_of(r["security_id"]) == cik)
                           for day in PROBES}}
    series = [{k: s[k] for k in ("security_id", "symbol", "window_from", "window_to", "asof")}
              for s in after["series"]]
    return {"issuers": issuers, "foreign": _foreign(bars, ctx), "counts": counts, "reasons": reasons,
            "series": series}


def _member_symbol(row: dict) -> str:
    return (row.get("inputs") or {}).get("symbol") or row.get("symbol") or row["security_id"]


# ---------------------------------------------------------------------------- report
def _short(sid: str) -> str:
    return sid.split(":", 2)[2] if sid.count(":") >= 2 else sid


def _interval(lo, hi) -> str:
    return f"{lo or '…'}→{hi or 'open'}"


def _v2_cell(entry: dict) -> str:
    segs = "; ".join(f"{_short(s['id'])} {_interval(s['from'], s['to'])} {s['exchange'] or '-'} {s['type']}"
                     for s in entry["v2_segments"]) or "none"
    links = ", ".join(f"{l['symbol']} {_interval(l['from'], l['to'])} ({l['confidence']})"
                      for l in entry["v2_links"]) or "no link"
    return f"{len(entry['v2_segments'])} segment(s): {segs}. Links: {links}"


def _v3_cell(entry: dict) -> str:
    parts = []
    for s in entry["v3_segments"]:
        close = f" closed by {s['rule']} ({s['dating']})" if s["status"] == "closed" else f" {s['status']}"
        notes = f" [{', '.join(s['notes'])}]" if s["notes"] else ""
        syms = " → ".join(a["symbol"] for a in entry["v3_symbols"] if a["id"] == s["id"])
        parts.append(f"{_short(s['id'])} {_interval(s['from'], s['to'])}{close}{notes}; symbols {syms or '-'}")
    val = ", ".join(f"{_short(v['security_id'])} {v['outcome']}" + (f" from {v['first_fail_session']} "
                                                                     f"({v['first_fail_reason']})"
                                                                     if v.get("first_fail_reason") else "")
                    for v in entry["v3_validation"])
    return (f"{len(entry['v3_segments'])} segment(s): " + "; ".join(parts) +
            f". Exchange: {', '.join(entry['v3_exchanges']) or '-'}. Validation: {val or '-'}")


def to_markdown(summary: dict) -> str:
    out = ["## Synthetic end-to-end run: M10A logic (before) and M10A2 logic (after)", "",
           "FIXTURE: one synthetic store per logic, with the SAME raw facts (index, submissions, 8-K items, one "
           "corporate action) and the same fake SEC and vendor responses. Every issuer, ticker and price is invented. "
           "Strict family only (the primary family). Probe sessions: " + ", ".join(PROBES) + ".", "",
           "### Per regression pattern", "", "| Pattern (§8.3) | Before: dei-cover-v1 + security-master-v2 | "
           "After: dei-cover-v2 + security-master-v3 + bar-validation-v2 |", "|---|---|---|"]
    for entry in summary["issuers"].values():
        before = _v2_cell(entry)
        if entry["v1_symbol_rows_without_title"]:
            before += (f". R1 rows: {entry['v1_cover_rows']}, {entry['v1_symbol_rows_without_title']} with a symbol "
                       f"and no title")
        if entry["v2_junk_links"]:
            before += f". Junk links: {', '.join(repr(x) for x in entry['v2_junk_links'])}"
        out.append(f"| {entry['label']} | {before} | {_v3_cell(entry)} |")
    out += ["", "### Strict members on the probe sessions", "",
            "| Issuer | " + " | ".join(f"{d} before | {d} after" for d in PROBES) + " |",
            "|---|" + "---|---|" * len(PROBES)]
    for entry in summary["issuers"].values():
        cells = []
        for day in PROBES:
            cells.append(", ".join(entry["v2_members"][day]) or "—")
            cells.append(", ".join(entry["v3_members"][day]) or "—")
        out.append(f"| {entry['name']} | " + " | ".join(cells) + " |")
    totals = {"before": {d: sum(len(e["v2_members"][d]) for e in summary["issuers"].values()) for d in PROBES},
              "after": {d: sum(len(e["v3_members"][d]) for e in summary["issuers"].values()) for d in PROBES}}
    out.append("| **members** | " + " | ".join(f"{totals['before'][d]} | {totals['after'][d]}" for d in PROBES) + " |")
    out += ["", "### Counts", "", "| Measure | Before | After |", "|---|---:|---:|"]
    seg2 = sum(len(e["v2_segments"]) for e in summary["issuers"].values())
    seg3 = sum(len(e["v3_segments"]) for e in summary["issuers"].values())
    junk = sum(len(e["v2_junk_links"]) for e in summary["issuers"].values())
    out.append(f"| Segments (12 issuers; 14 listed common classes) | {seg2} | {seg3} |")
    out.append(f"| Junk symbol links (`*`, U+FFFD) | {junk} | 0 (symbol-validity-v1) |")
    out.append(f"| Cross-issuer bar series (a bar priced as another entity) | {len(summary['cross_issuer_bars']['v2'])} "
               f"| {len(summary['cross_issuer_bars']['v3'])} |")
    out.append(f"| Vendor bar requests | {summary['requests']['alpaca_v2']} | {summary['requests']['alpaca_v3']} |")
    reasons = ", ".join(f"{k} {v}" for k, v in sorted(summary["v3_validation_reasons"].items())) or "none"
    out.append(f"| bar-validation-v2 failures by first reason | n/a (v1 not enforced) | {reasons} |")
    for side in ("v2", "v3"):
        for row in summary["cross_issuer_bars"][side]:
            out.append(f"| cross-issuer ({'before' if side == 'v2' else 'after'}) | {_short(row['security'])} "
                       f"`{row['symbol']}`: {row['bars']} bars priced as `{row['price_of']}` | |")
    reason_rows = {}
    for day, counts in summary["v3_counts"].items():
        for reason, n in counts.items():
            reason_rows.setdefault(reason, {})[day] = n
    out += ["", "### universe-v3 counts by reason (after)", "", "| Reason | " + " | ".join(PROBES) + " |",
            "|---|" + "---:|" * len(PROBES)]
    for reason in sorted(reason_rows):
        out.append(f"| {reason} | " + " | ".join(str(reason_rows[reason].get(d, 0)) for d in PROBES) + " |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":   # pragma: no cover - evidence writer
    import tempfile
    with tempfile.TemporaryDirectory(prefix="m10a2_synthetic_") as tmp:
        text = to_markdown(run(tmp)["summary"])
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
