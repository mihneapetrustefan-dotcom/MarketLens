"""
src/research_store/price_source.py
----------------------------------
The `PriceSource` interface (M09, A3.6). Callers (the backfill orchestrator, the
universe builder, the quality report) depend only on this interface, so an EODHD
adapter can be added later (D6, only after the owner's `APPROVE EODHD`) without
changing them. Alpaca is the first implementation (`alpaca.AlpacaPriceSource`).
EODHD is NOT implemented in M09 Part A.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Iterator, List, Optional


@dataclass(frozen=True)
class RawDailyBar:
    """One raw (unadjusted) daily bar. `session_date` is the US/Eastern trading date."""
    symbol: str
    session_date: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    trade_count: Optional[int] = None
    vwap: Optional[float] = None

    def as_row(self) -> dict:
        return {"symbol": self.symbol, "session_date": self.session_date, "open": self.open, "high": self.high,
                "low": self.low, "close": self.close, "volume": self.volume, "trade_count": self.trade_count,
                "vwap": self.vwap}


@dataclass(frozen=True)
class CorporateAction:
    action_type: str  # forward_split | reverse_split | unit_split | cash_dividend | ...
    symbol: str
    ex_date: str
    record_date: Optional[str] = None
    payable_date: Optional[str] = None
    process_date: Optional[str] = None
    old_rate: Optional[float] = None
    new_rate: Optional[float] = None
    cash_amount: Optional[float] = None
    vendor_action_id: Optional[str] = None


@dataclass(frozen=True)
class ListedAsset:
    vendor_id: str
    symbol: str
    name: Optional[str]
    exchange: Optional[str]
    asset_class: Optional[str]
    status: Optional[str]
    tradable: Optional[bool]
    attributes: tuple = ()


class PriceSource(ABC):
    """A vendor of raw daily bars, corporate actions and the listed-asset master."""

    #: The `source` value written to the store, and the `rs_vendor_lags` source.
    name: str = ""
    #: The data feed recorded with each bar (e.g. Alpaca `iex` or `sip`).
    feed: str = ""

    @abstractmethod
    def daily_bars(self, symbols: List[str], start: date, end: date) -> Iterator[RawDailyBar]:
        """Raw daily bars (no adjustment) for `symbols`, sessions start..end inclusive."""

    @abstractmethod
    def corporate_actions(self, symbols: List[str], start: date, end: date) -> Iterator[CorporateAction]:
        """Splits and dividends with ex-date in start..end."""

    @abstractmethod
    def assets(self, include_inactive: bool = True) -> Iterable[ListedAsset]:
        """The vendor's asset master, inactive (delisted) assets included."""
