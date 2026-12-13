"""
src/research_store/costs.py
---------------------------
M10A A7: `ibkr-tiered-v1` costs plus `slippage-v1` (0.1% per side; stress x2).

Read on 2026-12-13 from the IBKR US stock commissions page (`SOURCE_URL`, Tiered, Americas):
* commission per share by MONTHLY volume (marginal): <= 300,000 USD 0.0035; 300,001-3,000,000
  0.0020; 3,000,001-20,000,000 0.0015; 20,000,001-100,000,000 0.0010; > 100,000,000 0.0005;
  minimum per order USD 0.35; maximum 1% of trade value (if the maximum is below the minimum,
  the maximum applies); orders capped by the maximum do not count toward the tiers;
* regulatory: SEC transaction fee USD 0.0000206 x value of aggregate SALES; FINRA trading
  activity fee per share SOLD (the page showed USD 0.00 for a fee holiday from 2026-10-01 to
  2026-12-31; the parameter default is USD 0.000166/share, max USD 8.30 per trade — NOT VERIFIED,
  owner question); FINRA CAT fee USD 0.000003 x quantity;
* clearing (NSCC, DTC) USD 0.00020 per share, max 0.5% of trade value;
* pass-through: NYSE = commission x 0.000175; FINRA = commission x 0.000565;
* exchange fees are venue-specific and not listed numerically on the page: a NAMED ASSUMPTION
  of USD 0.0030 per share (removing liquidity) is used — NOT VERIFIED, owner question.
Historical rates (the SEC fee changes every fiscal year) are not modelled: one schedule for
all dates (a named simplification). USD only; EUR->USD conversion is out of scope.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Dict, Tuple

COST_VERSION = "ibkr-tiered-v1"
SLIPPAGE_VERSION = "slippage-v1"
SOURCE_URL = "https://www.interactivebrokers.com/en/pricing/commissions-stocks.php?region=americas"
READ_ON = "2026-12-13"


@dataclass(frozen=True)
class CostParams:
    tiers: Tuple[Tuple[float, float], ...] = ((300_000, 0.0035), (3_000_000, 0.0020), (20_000_000, 0.0015),
                                              (100_000_000, 0.0010), (math.inf, 0.0005))
    min_per_order: float = 0.35
    max_pct_of_value: float = 0.01
    sec_fee_rate: float = 0.0000206
    finra_taf_per_share: float = 0.000166
    finra_taf_max: float = 8.30
    finra_cat_per_share: float = 0.000003
    clearing_per_share: float = 0.00020
    clearing_max_pct: float = 0.005
    nyse_pass_through: float = 0.000175
    finra_pass_through: float = 0.000565
    exchange_fee_per_share: float = 0.0030
    slippage_per_side: float = 0.001
    slippage_multiplier: float = 1.0

    def stressed(self, factor: float = 2.0) -> "CostParams":
        values = asdict(self)
        values["slippage_multiplier"] = factor
        values["tiers"] = self.tiers
        return CostParams(**values)

    @property
    def slippage(self) -> float:
        return self.slippage_per_side * self.slippage_multiplier


def tiered_commission(shares: float, month_volume_before: float, params: CostParams) -> float:
    """Marginal tiered commission per share (before the order minimum and maximum)."""
    remaining, volume, total, lower = shares, month_volume_before, 0.0, 0.0
    for upper, rate in params.tiers:
        if remaining <= 0:
            break
        if volume < upper:
            take = min(remaining, upper - volume)
            total += take * rate
            remaining -= take
            volume += take
        lower = upper
    _ = lower
    return total


@dataclass
class FillCost:
    commission: float
    exchange_fee: float
    clearing: float
    pass_through: float
    sec_fee: float
    finra_taf: float
    finra_cat: float
    slippage: float
    capped_by_max: bool
    counts_toward_tiers: bool

    @property
    def total_fees(self) -> float:
        return (self.commission + self.exchange_fee + self.clearing + self.pass_through + self.sec_fee
                + self.finra_taf + self.finra_cat)

    @property
    def total(self) -> float:
        return self.total_fees + self.slippage

    def as_dict(self) -> Dict[str, float]:
        out = asdict(self)
        out.update(total_fees=self.total_fees, total=self.total)
        return out


def order_cost(*, shares: int, price: float, side: str, month_volume_before: float,
               params: CostParams = CostParams()) -> FillCost:
    """Costs of one order of `shares` at the reference `price`. `side`: buy | sell (short sale = sell)."""
    if shares <= 0 or price <= 0:
        raise ValueError("an order needs positive shares and price")
    if side not in ("buy", "sell"):
        raise ValueError("side is buy or sell")
    value = shares * price
    raw = tiered_commission(shares, month_volume_before, params)
    maximum = params.max_pct_of_value * value
    commission = max(raw, params.min_per_order)
    capped = commission > maximum
    if capped:
        commission = maximum   # also when the maximum is below the minimum
    selling = side == "sell"
    return FillCost(
        commission=commission,
        exchange_fee=shares * params.exchange_fee_per_share,
        clearing=min(shares * params.clearing_per_share, params.clearing_max_pct * value),
        pass_through=commission * (params.nyse_pass_through + params.finra_pass_through),
        sec_fee=value * params.sec_fee_rate if selling else 0.0,
        finra_taf=min(shares * params.finra_taf_per_share, params.finra_taf_max) if selling else 0.0,
        finra_cat=shares * params.finra_cat_per_share,
        slippage=value * params.slippage,
        capped_by_max=capped,
        counts_toward_tiers=not capped)


def fill_price(price: float, side: str, params: CostParams = CostParams()) -> float:
    """The slipped fill price: buys pay up, sells receive less."""
    return price * (1 + params.slippage) if side == "buy" else price * (1 - params.slippage)


__all__ = ["CostParams", "FillCost", "order_cost", "fill_price", "tiered_commission", "COST_VERSION",
           "SLIPPAGE_VERSION", "SOURCE_URL", "READ_ON"]
_ = field
