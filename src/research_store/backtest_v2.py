"""
src/research_store/backtest_v2.py
---------------------------------
M10A A7: `backtest-v2` — event-driven, session-stepped, portfolio level. PAPER ONLY: it never
connects to a broker and produces no order.

Rules (labels stored with every result and every fill):
* `capital-rules-draft-v1`: USD 10,000; at most 4 concurrent positions; at most 25% of equity per
  position (30% is the hard ceiling of the parameter); 1% of equity at risk per trade, the risk
  being the distance to the wide volatility stop (`wide-vol-stop-v1`: 3 x the 20-session daily
  return sd x sqrt(h) x the entry price); loss limits: a close below -2% of the previous close
  blocks new entries the next session, -5% from the week's start blocks the rest of the week,
  -15% from the month's start blocks the rest of the month; -30% from the initial capital is a
  FULL STOP (every position closed at the next open, no new entry).
* costs `ibkr-tiered-v1` + `slippage-v1` (0.1% per side) on every fill; the 2x stress reruns.
* liquidity: the prior session's raw close >= $5 (no bar on the prior session -> no entry); median
  dollar volume over the 60 sessions before the entry >= $5M (>= 50 bars in them); a position <= 1%
  of that median.
* corporate actions (`return-convention-v1`, the event study's rules, `returns_v2.holding_effect`):
  at the open of their effect session, splits and stock dividends rescale an open position's shares,
  entry and stop; cash dividends and distributions are credited (a short pays them); a merger or a
  redemption closes it at the documented consideration; an effect without a documented value closes
  it at the last close and is counted (`backtest-missing-exit-v1`). The volatility estimate uses
  action-adjusted returns. (M10A B3 review, finding F4.) An action reaches a position only through
  `returns_v2.subject_actions` (`action-subject-v1`, M10A2 review F3): the security must be the action's subject
  and the action must fall in its symbol's bars window; an acquirer is never taken out by its target's merger.
* exits (`exit-rules-v3`; M10A2 G1-6 and the independent review replace `exit-rules-v1` and `exit-rules-v2`, whose
  outputs are superseded and refused by the stage gate): the horizon close; the wide volatility stop (daily low/high crosses
  it -> filled at the stop, or at the open on a gap through it); a contrary new event (next open
  after its decision); before the next earnings release (the close before the session of a later
  2.02 — historical 2.02 dates stand in for scheduled dates: a NAMED RELAXATION). No take-profit,
  no trailing stop. A planned exit session without a bar closes the position at the next open with a
  bar (`late`, counted; F5). A position whose security stops trading without a documented
  consideration is closed at its last close and counted (`backtest-missing-exit-v1`), and the metrics
  carry the -100% sensitivity of those long positions (`net_return_missing_exits_worthless`) and, new in
  `exit-rules-v3`, the ADVERSE sensitivity of every counted missing exit, long or short
  (`net_return_missing_exits_adverse`: a long worth nothing, a short bought back at twice its last close).
  `backtest-bars-ended-v1` (`exit-rules-v2`): when the bars end before the segment's closure date or
  without one (a coverage gap, an unconfirmed closure, a closure dated late), a position still open on or after
  its planned exit session, with no bar that session and no later bar in the run's series, is closed at its
  last close, counted as a missing exit (`unresolved_exits`, `bars_ended_exits`) and carried by the -100%
  sensitivity. A closure date on or before that session closes it first (`backtest-missing-exit-v1`); before
  the planned exit session the position waits, so a documented consideration taking effect in between is still
  applied (`delisting-return-v1`). Under `exit-rules-v1` such a position stayed open at its stale close until
  the closure date, or the end of the window without one, uncounted in the latter case (M10A2 Part B, G1-6).
  `exit-rules-v3` (review F8): a position still open at the end of the run whose security has no bar on the run's
  last session (its bars ended before it) is closed by `backtest-bars-ended-v1` too, counted, instead of
  `end-of-window` (a planned exit after the run end no longer hides it).
* long-only or long/short (paper only); short borrow costs are not modelled (named gap). USD only.
* benchmarks: zero; SPY buy-and-hold with its dividends and splits; `random-entry-placebo-v1` (draws
  of random entries matched in count per calendar month, each a (session, security) pair drawn from the
  universe OF THAT SESSION, with the same sizing and rules, the security's earnings and delisting
  exits; a random entry has no event of its own, so no contrary-event exit: a NAMED RELAXATION; F9).
* long/short: short-sale proceeds are cash that can fund longs; no margin model (named gap).
* one row per fill with every input, for later paper reconciliation.
Prices come only through the sealed reader (`event_study_v2.Prices`): the holdout is refused.
"""

from __future__ import annotations

import bisect
import hashlib
import math
import random
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from src.research_store import stats_v2
from src.research_store.costs import COST_VERSION, SLIPPAGE_VERSION, CostParams, order_cost
from src.research_store.event_clock import entry_from_minutes, entry_plan, horizon_sessions
from src.research_store.holdout import SealedReadError
from src.research_store.prereg import RefusedRun, RunContext, register
from src.research_store.returns_v2 import ACTION_RULE, effects_by_session, holding_effect, subject_actions
from src.research_store.timeutil import ResearchCalendar

ENGINE = "backtest-v2"
CAPITAL_RULES = "capital-rules-draft-v1"
EXIT_RULES = "exit-rules-v3"
#: exit-rule versions whose backtest outputs are superseded (refused by `stage_gate.check_inputs`)
SUPERSEDED_EXIT_RULES = ("exit-rules-v1", "exit-rules-v2")
STOP_RULE = "wide-vol-stop-v1"
PLACEBO_RULE = "random-entry-placebo-v1"
MISSING_EXIT_RULE = "backtest-missing-exit-v1"
BARS_ENDED_RULE = "backtest-bars-ended-v1"
BENCHMARK_SYMBOL = "SPY"


@dataclass(frozen=True)
class CapitalRules:
    initial: float = 10_000.0
    max_positions: int = 4
    position_cap: float = 0.25
    risk_per_trade: float = 0.01
    stop_multiple: float = 3.0
    vol_lookback: int = 20
    min_vol_bars: int = 15
    daily_loss: float = 0.02
    weekly_loss: float = 0.05
    monthly_loss: float = 0.15
    full_stop: float = 0.30
    max_participation: float = 0.01
    min_prior_close: float = 5.0
    min_median_dollar_volume: float = 5_000_000.0
    liquidity_lookback: int = 60
    min_liquidity_bars: int = 50

    def __post_init__(self):
        if not 3 <= self.max_positions <= 4:
            raise ValueError("capital-rules-draft-v1: 3 to 4 concurrent positions")
        if not 0 < self.position_cap <= 0.30:
            raise ValueError("capital-rules-draft-v1: at most 30% per position")


@dataclass
class Signal:
    signal_id: str
    security_id: str
    symbol: str
    decision_utc: str
    direction: int = 1
    horizon: int = 5
    earnings_sessions: List[str] = field(default_factory=list)
    contrary_decisions: List[str] = field(default_factory=list)
    listed_to: Optional[str] = None


@dataclass
class Position:
    signal: Signal
    shares: int
    direction: int
    entry_session: str
    entry_price: float
    stop_price: float
    exit_session: str
    exit_reason: str
    last_close: float
    income: float = 0.0


class BarData:
    """
    Daily bars per security, preloaded through the sealed reader for [first, last], and the corporate
    actions of each security's symbols (sealed reader; keyed by effect session).
    """

    def __init__(self, prices, security_ids: Iterable[str], first: str, last: str,
                 symbols: Optional[Dict[str, Iterable[str]]] = None, calendar: Optional[ResearchCalendar] = None):
        self.prices = prices
        self.calendar = calendar or ResearchCalendar()
        self.by: Dict[str, Dict[str, dict]] = {}
        self._dates: Dict[str, List[str]] = {}
        self._rows: Dict[str, List[dict]] = {}
        for sid in sorted(set(security_ids)):
            rows = sorted(prices.bars(sid, first, last), key=lambda b: b["session_date"])
            self.by[sid] = {b["session_date"]: b for b in rows}
            self._rows[sid] = list(self.by[sid].values())
            self._dates[sid] = list(self.by[sid])
        self.symbols = {sid: sorted({s for s in syms if s}) for sid, syms in (symbols or {}).items()}
        self._effects: Dict[str, Dict[str, List[dict]]] = {}
        self._price_of = None
        self._before: Dict[Tuple[str, int], List[str]] = {}

    def bar(self, sid: str, session: str) -> Optional[dict]:
        return self.by.get(sid, {}).get(session)

    def has_bar_after(self, sid: str, session: str) -> bool:
        """Whether the run's series of `sid` holds a bar strictly after `session`."""
        dates = self._dates.get(sid, [])
        return bisect.bisect_right(dates, session) < len(dates)

    def before(self, sid: str, session: str, n: int) -> List[dict]:
        """The last `n` bars strictly before `session`."""
        dates = self._dates.get(sid, [])
        i = bisect.bisect_left(dates, session)
        return self._rows.get(sid, [])[max(0, i - n):i]

    def sessions_before(self, session: str, n: int) -> List[str]:
        """The `n` sessions before `session`, nearest first."""
        key = (session, n)
        if key not in self._before:
            out, day = [], date.fromisoformat(session)
            for _ in range(n):
                day = self.calendar.previous_session(day)
                out.append(day.isoformat())
            self._before[key] = out
        return self._before[key]

    def effects(self, sid: str) -> Dict[str, List[dict]]:
        """{effect session: corporate actions v2} of the security: the actions whose subject is one of its symbols
        inside that symbol's bars window (`action-subject-v1`); empty without symbols."""
        if sid not in self._effects:
            syms = self.symbols.get(sid) or []
            actions = subject_actions(self.prices.actions(syms), self._rows.get(sid, []), syms) if syms else []
            self._effects[sid] = effects_by_session(actions, self.calendar)
        return self._effects[sid]

    def price_of(self):
        if self._price_of is None:
            self._price_of = self.prices.price_of()
        return self._price_of


def _fill_id(*parts) -> str:
    return "fill-" + hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


class Backtest:
    def __init__(self, data: BarData, *, rules: CapitalRules = CapitalRules(), params: CostParams = CostParams(),
                 ctx: RunContext, long_short: bool = False, entry_variant: str = "B",
                 calendar: Optional[ResearchCalendar] = None, record_fills: bool = True):
        self.data, self.rules, self.params, self.ctx = data, rules, params, ctx
        self.long_short, self.variant = long_short, entry_variant
        self.calendar = calendar or ResearchCalendar()
        self.record = record_fills

    # ------------------------------------------------------------------ helpers
    def _sigma(self, sid: str, session: str) -> Optional[float]:
        """The sd of action-adjusted daily returns over the last bars before `session` (F4)."""
        bars = self.data.before(sid, session, self.rules.vol_lookback + 1)
        effects = self.data.effects(sid)
        rets = []
        for a, b in zip(bars, bars[1:]):
            if a["close"] <= 0:
                continue
            todays = effects.get(b["session_date"])
            if not todays:
                rets.append(b["close"] / a["close"] - 1)
                continue
            effect = holding_effect(todays, day=b["session_date"])
            if effect["missing"] is None and effect["terminal"] is None:
                rets.append((effect["ratio"] * b["close"] + effect["cash"]) / a["close"] - 1)
        return stats_v2.sd(rets) if len(rets) >= self.rules.min_vol_bars else None

    def _liquidity(self, sid: str, session: str) -> Tuple[Optional[float], Optional[float], int]:
        """The prior SESSION's close (None without a bar on it) and the median dollar volume of the bars in
        the 60 sessions before `session` (F11)."""
        window = self.data.sessions_before(session, self.rules.liquidity_lookback)
        bars = [b for b in self.data.before(sid, session, self.rules.liquidity_lookback)
                if b["session_date"] >= window[-1]]
        prior = bars[-1]["close"] if bars and bars[-1]["session_date"] == window[0] else None
        dollar = stats_v2.median([b["close"] * b["volume"] for b in bars]) if bars else None
        return prior, dollar, len(bars)

    def _entry_price(self, plan, sid: str) -> Optional[float]:
        if plan.bar_kind == "daily-open":
            bar = self.data.bar(sid, plan.entry_session)
            return bar["open"] if bar and bar["volume"] > 0 else None
        found = entry_from_minutes(plan, self.data.prices.minutes(sid, plan.entry_session))
        return found["open"] if found else None

    # ------------------------------------------------------------------ run
    def run(self, signals: Sequence[Signal], *, start: str, end: str) -> dict:
        if end > self.ctx.last_date or start < self.ctx.first_date:
            raise SealedReadError("backtest-v2: the run window must lie inside the run kind's period")
        sessions = [d.isoformat() for d in self.calendar.sessions(date.fromisoformat(start), date.fromisoformat(end))]
        plans: Dict[str, List[Tuple[Signal, object]]] = {}
        skipped: Dict[str, int] = {}
        for signal in sorted(signals, key=lambda s: (s.decision_utc, s.signal_id)):
            if signal.direction not in (1, -1) or (signal.direction == -1 and not self.long_short):
                skipped["short-not-allowed"] = skipped.get("short-not-allowed", 0) + 1
                continue
            plan = entry_plan(signal.decision_utc, self.variant, self.calendar)
            if plan.entry_time_utc <= signal.decision_utc:
                raise RefusedRun("look-ahead: an entry before its decision")
            plans.setdefault(plan.entry_session, []).append((signal, plan))
        cash, positions = self.rules.initial, []  # type: float, List[Position]
        fills, trades, curve = [], [], []
        month_volume: Dict[str, float] = {}
        prev_close_equity = self.rules.initial
        week_start = month_start = self.rules.initial
        block_until = {"day": "", "week": "", "month": ""}
        halted, liquidate, days_blocked, unresolved, late = False, False, 0, 0, 0
        bars_ended = 0
        exposure_sum, costs_total, income_total = 0.0, 0.0, 0.0
        triggers: List[dict] = []

        def trade(pos: Position, session: str, price: float, basis: str, reason: str, side: str, shares: int):
            nonlocal cash, costs_total
            month = session[:7]
            before = month_volume.get(month, 0.0)
            cost = order_cost(shares=shares, price=price, side=side, month_volume_before=before, params=self.params)
            if cost.counts_toward_tiers:
                month_volume[month] = before + shares
            flow = shares * price
            cash_before = cash
            cash += (-flow if side == "buy" else flow) - cost.total
            costs_total += cost.total
            if self.record:
                fills.append({"fill_id": _fill_id(pos.signal.signal_id, session, side, reason),
                              "signal_id": pos.signal.signal_id, "security_id": pos.signal.security_id,
                              "symbol": pos.signal.symbol, "side": side, "session": session, "price_basis": basis,
                              "reference_price": price, "effective_price": price + (cost.slippage / shares) *
                              (1 if side == "buy" else -1), "shares": shares, "direction": pos.direction,
                              "reason": reason, "month_volume_before": before, "cash_before": cash_before,
                              "costs": cost.as_dict(), "stop_price": pos.stop_price,
                              "planned_exit": pos.exit_session, "cost_version": COST_VERSION,
                              "slippage_version": SLIPPAGE_VERSION, "rules": CAPITAL_RULES, "label": self.ctx.label})
            return cost

        def close_position(pos: Position, session: str, price: float, basis: str, reason: str,
                           missing: bool = False):
            side = "sell" if pos.direction == 1 else "buy"
            cost = trade(pos, session, price, basis, reason, side, pos.shares)
            pnl = pos.direction * (price - pos.entry_price) * pos.shares - cost.total + pos.income
            trades.append({"signal_id": pos.signal.signal_id, "entry_session": pos.entry_session,
                           "exit_session": session, "reason": reason, "pnl_after_exit_costs": pnl,
                           "gross_return": pos.direction * (price / pos.entry_price - 1)
                           + pos.income / (pos.entry_price * pos.shares),
                           "direction": pos.direction, "income": pos.income, "missing_exit": missing,
                           "exit_value": pos.shares * price})
            positions.remove(pos)

        for session in sessions:
            # A0. corporate actions taking effect today, at the open, for positions held from an earlier session
            for pos in list(positions):
                todays = self.data.effects(pos.signal.security_id).get(session)
                if not todays or session <= pos.entry_session:
                    continue
                effect = holding_effect(todays, day=session, price_of=self.data.price_of())
                if effect["missing"]:
                    unresolved += 1
                    close_position(pos, session, pos.last_close, "last-close",
                                   f"{MISSING_EXIT_RULE}:{effect['missing']}", missing=True)
                    continue
                if effect["terminal"]:
                    value, basis = effect["terminal"]
                    close_position(pos, session, value, "consideration", basis)
                    continue
                if effect["cash"]:
                    income = pos.direction * pos.shares * effect["cash"]
                    cash += income
                    pos.income += income
                    income_total += income
                if effect["ratio"] != 1.0:
                    ratio = effect["ratio"]
                    pos.shares *= ratio
                    pos.entry_price /= ratio
                    pos.stop_price /= ratio
                    pos.last_close /= ratio
            bars_today = {p.signal.security_id: self.data.bar(p.signal.security_id, session) for p in positions}
            # A. open: liquidation after a full stop, an exit overdue because its session had no bar,
            # contrary-event exits
            for pos in list(positions):
                bar = bars_today.get(pos.signal.security_id)
                if liquidate and bar:
                    close_position(pos, session, bar["open"], "open", "full-stop")
                    continue
                if bar and session > pos.exit_session:
                    late += 1
                    close_position(pos, session, bar["open"], "open", f"{pos.exit_reason}:late")
                    continue
                if bar and any(entry_plan(d, "B", self.calendar).entry_session == session
                               for d in pos.signal.contrary_decisions if d > pos.signal.decision_utc):
                    close_position(pos, session, bar["open"], "open", "contrary-event")
            liquidate = liquidate and bool(positions)   # a position without a bar today is closed at its next open
            # B. entries
            blocked = halted or any(block_until[k] and session <= block_until[k] for k in block_until)
            if blocked and plans.get(session):
                days_blocked += 1
            for signal, plan in plans.get(session, []):
                self._last_sizing = None
                reason = self._enter(signal, plan, session, positions, blocked, cash, prev_close_equity, trade)
                if reason:
                    skipped[reason] = skipped.get(reason, 0) + 1
                elif self.record and fills:
                    fills[-1]["sizing"] = self._last_sizing
                    fills[-1]["decision_utc"] = signal.decision_utc
                    fills[-1]["entry_time_utc"] = plan.entry_time_utc
            # C. intraday stop, D. close exits
            for pos in list(positions):
                bar = self.data.bar(pos.signal.security_id, session)
                if bar is None:
                    if pos.signal.listed_to and session >= pos.signal.listed_to:
                        unresolved += 1
                        close_position(pos, session, pos.last_close, "last-close", MISSING_EXIT_RULE, missing=True)
                    elif session >= pos.exit_session and not self.data.has_bar_after(pos.signal.security_id, session):
                        unresolved += 1      # the bars ended before any closure date (G1-6, exit-rules-v2+)
                        bars_ended += 1
                        close_position(pos, session, pos.last_close, "last-close", BARS_ENDED_RULE, missing=True)
                    continue
                hit = bar["low"] <= pos.stop_price if pos.direction == 1 else bar["high"] >= pos.stop_price
                if hit and session >= pos.entry_session:
                    gap = bar["open"] < pos.stop_price if pos.direction == 1 else bar["open"] > pos.stop_price
                    price = bar["open"] if gap and session > pos.entry_session else pos.stop_price
                    close_position(pos, session, price, "stop", STOP_RULE)
                    continue
                pos.last_close = bar["close"]
                if session == pos.exit_session:
                    close_position(pos, session, bar["close"], "close", pos.exit_reason)
            # E. mark to market and the loss limits
            equity = cash + sum(p.direction * p.shares * p.last_close for p in positions)
            gross = sum(p.shares * p.last_close for p in positions)
            exposure_sum += gross / equity if equity > 0 else 0.0
            curve.append({"session": session, "equity": equity})
            if equity < (1 - self.rules.full_stop) * self.rules.initial and not halted:
                halted, liquidate = True, True
                triggers.append({"session": session, "limit": "full-stop", "equity": equity,
                                 "reference": self.rules.initial, "action": "close-all-next-open;no-new-entries"})
            if equity < (1 - self.rules.daily_loss) * prev_close_equity:
                block_until["day"] = self.calendar.next_session(date.fromisoformat(session)).isoformat()
                triggers.append({"session": session, "limit": "daily", "equity": equity,
                                 "reference": prev_close_equity, "action": f"no-new-entries-until:{block_until['day']}"})
            if equity < (1 - self.rules.weekly_loss) * week_start and block_until["week"] != _week_end(session):
                block_until["week"] = _week_end(session)
                triggers.append({"session": session, "limit": "weekly", "equity": equity, "reference": week_start,
                                 "action": f"no-new-entries-until:{block_until['week']}"})
            if equity < (1 - self.rules.monthly_loss) * month_start and block_until["month"] != _month_end(session):
                block_until["month"] = _month_end(session)
                triggers.append({"session": session, "limit": "monthly", "equity": equity, "reference": month_start,
                                 "action": f"no-new-entries-until:{block_until['month']}"})
            prev_close_equity = equity
            nxt = self.calendar.next_session(date.fromisoformat(session)).isoformat()
            if _week_end(nxt) != _week_end(session):
                week_start = equity
            if nxt[:7] != session[:7]:
                month_start = equity
        for pos in list(positions):   # still open at the end: valued at the last close
            sid = pos.signal.security_id
            if self.data.bar(sid, sessions[-1]) is None and not self.data.has_bar_after(sid, sessions[-1]):
                unresolved += 1          # its bars ended before the run's last session (exit-rules-v3, review F8)
                bars_ended += 1
                close_position(pos, sessions[-1], pos.last_close, "last-close", BARS_ENDED_RULE, missing=True)
            else:
                close_position(pos, sessions[-1], pos.last_close, "last-close", "end-of-window")
        if curve:
            curve[-1]["equity"] = cash
        return {"curve": curve, "fills": fills, "trades": trades, "skipped": skipped, "days_blocked": days_blocked,
                "loss_limit_triggers": triggers,
                "halted": halted, "costs_total": costs_total, "unresolved_exits": unresolved, "late_exits": late,
                "bars_ended_exits": bars_ended,
                "income_total": income_total,
                "exposure": exposure_sum / len(curve) if curve else 0.0, "label": self.ctx.label}

    def _enter(self, signal, plan, session, positions, blocked, cash, equity, trade) -> Optional[str]:
        rules = self.rules
        if blocked:
            return "blocked-by-loss-limit"
        if len(positions) >= rules.max_positions:
            return "max-positions"
        if any(p.signal.security_id == signal.security_id for p in positions):
            return "already-held"
        sessions = horizon_sessions(session, signal.horizon, self.calendar)
        exit_session, exit_reason = sessions[-1], "horizon"
        for earnings in sorted(signal.earnings_sessions):
            if session <= earnings <= exit_session:
                if earnings == session:
                    return "earnings-at-entry"
                exit_session = self.calendar.previous_session(date.fromisoformat(earnings)).isoformat()
                exit_reason = "before-earnings"
                break
        prior, dollar, nbars = self._liquidity(signal.security_id, session)
        if prior is None:
            return "no-prior-bar"
        if prior < rules.min_prior_close:
            return "prior-close-below-5"
        if nbars < rules.min_liquidity_bars or dollar is None or dollar < rules.min_median_dollar_volume:
            return "liquidity"
        sigma = self._sigma(signal.security_id, session)
        if not sigma:
            return "no-volatility-estimate"
        price = self._entry_price(plan, signal.security_id)
        if price is None or price <= 0:
            return "no-entry-price"
        stop_distance = rules.stop_multiple * sigma * math.sqrt(signal.horizon) * price
        by_risk = math.floor(rules.risk_per_trade * equity / stop_distance)
        by_cap = math.floor(rules.position_cap * equity / price)
        by_liquidity = math.floor(rules.max_participation * dollar / price)
        by_cash = math.floor(max(cash, 0) / (price * (1 + 2 * self.params.slippage)))
        shares = min(by_risk, by_cap, by_liquidity, by_cash if signal.direction == 1 else by_cap)
        if shares <= 0:
            return "size-zero"
        stop = price - signal.direction * stop_distance
        pos = Position(signal, shares, signal.direction, session, price, stop, exit_session, exit_reason, price)
        positions.append(pos)
        side = "buy" if signal.direction == 1 else "sell"
        trade(pos, session, price, plan.bar_kind, "entry", side, shares)
        if self.record:
            self._last_sizing = {"sigma": sigma, "stop_distance": stop_distance, "by_risk": by_risk, "by_cap": by_cap,
                                 "by_liquidity": by_liquidity, "by_cash": by_cash, "prior_close": prior,
                                 "median_dollar_volume": dollar, "equity": equity}
        return None


def _week_end(session: str) -> str:
    d = date.fromisoformat(session)
    return date.fromordinal(d.toordinal() + (6 - d.weekday())).isoformat()


def _month_end(session: str) -> str:
    d = date.fromisoformat(session)
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1).isoformat()


# ---------------------------------------------------------------------------- metrics and benchmarks
def metrics(result: dict, *, initial: float, trials: int = 1) -> dict:
    curve = [c["equity"] for c in result["curve"]]
    if len(curve) < 2:
        return {"net_return": 0.0}
    daily = [b / a - 1 for a, b in zip([initial] + curve[:-1], curve)]
    years = len(curve) / 252.0
    final = curve[-1]
    peak, max_dd = initial, 0.0
    for value in curve:
        peak = max(peak, value)
        max_dd = max(max_dd, 1 - value / peak)
    pnl = [t["pnl_after_exit_costs"] for t in result["trades"]]
    wins, losses = [t["gross_return"] for t in result["trades"] if t["gross_return"] > 0], \
        [t["gross_return"] for t in result["trades"] if t["gross_return"] <= 0]
    traded = sum(f["shares"] * f["reference_price"] for f in result["fills"])
    sd = stats_v2.sd(daily)
    lost = sum(t["exit_value"] for t in result["trades"] if t.get("missing_exit") and t.get("direction") == 1)
    # exit-rules-v3: a missing exit of a short is bought back at twice its last close (it loses exit_value more)
    adverse = sum(t["exit_value"] for t in result["trades"] if t.get("missing_exit"))
    return {"net_return": final / initial - 1, "cagr": (final / initial) ** (1 / years) - 1 if final > 0 else -1.0,
            "volatility": sd * math.sqrt(252) if sd else None, "sharpe": stats_v2.sharpe(daily),
            "deflated_sharpe": stats_v2.deflated_sharpe(daily, trials=max(1, trials)), "max_drawdown": max_dd,
            "turnover": traded / (stats_v2.mean(curve) or initial) / years if years else None,
            "trades": len(result["trades"]), "hit_rate": len(wins) / len(pnl) if pnl else None,
            "average_win": stats_v2.mean(wins), "average_loss": stats_v2.mean(losses),
            "exposure": result["exposure"], "costs": result["costs_total"], "days_blocked": result["days_blocked"],
            "unresolved_exits": result["unresolved_exits"], "late_exits": result.get("late_exits", 0),
            "bars_ended_exits": result.get("bars_ended_exits", 0),
            "net_return_missing_exits_worthless": (final - lost) / initial - 1,
            "net_return_missing_exits_adverse": (final - adverse) / initial - 1,
            "income": result.get("income_total", 0.0), "halted": result["halted"]}


def spy_buy_and_hold(data: BarData, *, start: str, end: str, initial: float, params: CostParams,
                     security_id: str, calendar: Optional[ResearchCalendar] = None) -> dict:
    calendar = calendar or ResearchCalendar()
    sessions = [d.isoformat() for d in calendar.sessions(date.fromisoformat(start), date.fromisoformat(end))]
    first = next((data.bar(security_id, s) for s in sessions if data.bar(security_id, s)), None)
    last = next((data.bar(security_id, s) for s in reversed(sessions) if data.bar(security_id, s)), None)
    if not first or not last:
        return {"net_return": None, "reason": "benchmark-bars-missing"}
    shares = math.floor(initial / (first["open"] * (1 + 2 * params.slippage)))
    held, income = float(shares), 0.0
    effects = data.effects(security_id)
    for session in sessions:     # dividends and splits after the first session (total return, F4)
        if not first["session_date"] < session <= last["session_date"] or session not in effects:
            continue
        effect = holding_effect(effects[session], day=session)
        if effect["missing"] or effect["terminal"]:
            return {"net_return": None, "reason": effect["missing"] or "benchmark-taken-out"}
        income += held * effect["cash"]
        held *= effect["ratio"]
    buy = order_cost(shares=shares, price=first["open"], side="buy", month_volume_before=0, params=params)
    sell = order_cost(shares=held, price=last["close"], side="sell", month_volume_before=0, params=params)
    final = initial - shares * first["open"] - buy.total + held * last["close"] + income - sell.total
    return {"net_return": final / initial - 1, "income": income}


def _pool_entries(pool) -> List[Tuple[str, str, str]]:
    """Normalise a month's pool to (session, security id, symbol); a (security id, symbol) pair has no session."""
    return [tuple(p) if len(p) == 3 else ("", p[0], p[1]) for p in pool]


def placebo(make_backtest, signals: Sequence[Signal], universe_by_month: Dict[str, list], *,
            start: str, end: str, draws: int = 1000, seed: int = 20261213, initial: float,
            calendar: Optional[ResearchCalendar] = None, listed_to: Optional[Dict[str, Optional[str]]] = None,
            earnings: Optional[Dict[str, List[str]]] = None) -> dict:
    """
    `random-entry-placebo-v1`: per draw, for every calendar month, as many random entries as the strategy's
    signals in that month, with the strategy's directions and horizons; the same engine, sizing and rules.
    Each entry is a (session, security) pair drawn from the members OF THAT SESSION when the pool gives
    (session, security id, symbol) members (engine_runner does); a pool of (security id, symbol) pairs is
    drawn with a random session of the month. A drawn security keeps its earnings and delisting exits.
    -> the net-return distribution.
    """
    calendar = calendar or ResearchCalendar()
    rng = random.Random(seed)
    by_month: Dict[str, List[Signal]] = {}
    for signal in signals:
        by_month.setdefault(entry_plan(signal.decision_utc, "B", calendar).entry_session[:7], []).append(signal)
    nets = []
    pools: Dict[str, tuple] = {}
    for draw in range(draws):
        fake = []
        for month, members in sorted(by_month.items()):
            pool = pools.get(month)
            if pool is None:
                entries = _pool_entries(universe_by_month.get(month, []))
                dated = [e for e in entries if e[0] and start <= e[0] <= end]
                undated = [e for e in entries if not e[0]]
                pool = pools[month] = (dated, undated)
            dated, undated = pool
            days = [d.isoformat() for d in calendar.sessions(date.fromisoformat(month + "-01"),
                                                             date.fromisoformat(_month_end(month + "-01")))
                    if start <= d.isoformat() <= end]
            if not (dated or (undated and days)):
                continue
            for i, real in enumerate(members):
                if dated:
                    day, sid, symbol = rng.choice(dated)
                else:
                    _blank, sid, symbol = rng.choice(undated)
                    day = rng.choice(days)
                prev = calendar.previous_session(date.fromisoformat(day))
                decision = calendar.close_utc(prev).strftime("%Y-%m-%dT%H:%M:%SZ")
                fake.append(Signal(f"placebo-{draw}-{month}-{i}", sid, symbol, decision, real.direction,
                                   real.horizon, earnings_sessions=list((earnings or {}).get(sid, [])),
                                   listed_to=(listed_to or {}).get(sid)))
        result = make_backtest().run(fake, start=start, end=end)
        curve = result["curve"]
        nets.append(curve[-1]["equity"] / initial - 1 if curve else 0.0)
    nets.sort()
    return {"rule": PLACEBO_RULE, "draws": draws, "mean": stats_v2.mean(nets), "p05": nets[int(0.05 * len(nets))]
            if nets else None, "p95": nets[min(len(nets) - 1, int(0.95 * len(nets)))] if nets else None,
            "nets": nets}


def run(signals: Sequence[Signal], prices, ctx: RunContext, registry, *, start: str, end: str,
        hypothesis_id: str, family: str, universe_by_month: Optional[Dict[str, list]] = None,
        rules: CapitalRules = CapitalRules(), params: CostParams = CostParams(), long_short: bool = False,
        entry_variant: str = "B", benchmark_id: str = "benchmark:SPY", placebo_draws: int = 1000,
        trials: int = 1, calendar: Optional[ResearchCalendar] = None,
        listed_to: Optional[Dict[str, Optional[str]]] = None, earnings: Optional[Dict[str, List[str]]] = None) -> dict:
    """Register the test, then run the strategy, the 2x-slippage stress and the benchmarks."""
    calendar = calendar or ResearchCalendar()
    spec = {"engine": ENGINE, "rules": CAPITAL_RULES, "costs": COST_VERSION, "exits": EXIT_RULES,
            "actions": ACTION_RULE, "long_short": long_short, "entry_variant": entry_variant, "start": start, "end": end}
    key = register(registry, engine=ENGINE, family=family, hypothesis_id=hypothesis_id, spec=spec, ctx=ctx)
    first = calendar.previous_session(date.fromisoformat(start))
    for _ in range(rules.liquidity_lookback + 5):
        first = calendar.previous_session(first)
    symbols: Dict[str, set] = {benchmark_id: {BENCHMARK_SYMBOL}}
    for s in signals:
        symbols.setdefault(s.security_id, set()).add(s.symbol)
    for pool in (universe_by_month or {}).values():
        for _day, sid, symbol in _pool_entries(pool):
            symbols.setdefault(sid, set()).add(symbol)
    data = BarData(prices, symbols, first.isoformat(), end, symbols=symbols, calendar=calendar)

    def make(p=params, record=True):
        return Backtest(data, rules=rules, params=p, ctx=ctx, long_short=long_short, entry_variant=entry_variant,
                        calendar=calendar, record_fills=record)
    main = make().run(signals, start=start, end=end)
    stressed = make(params.stressed(2.0), False).run(signals, start=start, end=end)
    out = {"variant_key": key, "label": ctx.label, "spec": spec, "fills": main["fills"], "skipped": main["skipped"],
           "loss_limit_triggers": main["loss_limit_triggers"],
           "metrics": metrics(main, initial=rules.initial, trials=trials),
           "stress_2x_slippage": metrics(stressed, initial=rules.initial, trials=trials),
           "benchmarks": {"zero": {"net_return": 0.0},
                          "spy_buy_and_hold": spy_buy_and_hold(data, start=start, end=end, initial=rules.initial,
                                                               params=params, security_id=benchmark_id,
                                                               calendar=calendar)}}
    if universe_by_month is not None and placebo_draws:
        dist = placebo(lambda: make(params, False), signals, universe_by_month, start=start, end=end,
                       draws=placebo_draws, initial=rules.initial, calendar=calendar, listed_to=listed_to,
                       earnings=earnings)
        strat = out["metrics"]["net_return"]
        dist["p_value"] = sum(1 for n in dist["nets"] if n >= strat) / len(dist["nets"]) if dist["nets"] else None
        dist.pop("nets")
        out["benchmarks"]["placebo"] = dist
    return out


__all__ = ["Backtest", "BarData", "CapitalRules", "Signal", "metrics", "placebo", "spy_buy_and_hold", "run",
           "ENGINE", "CAPITAL_RULES", "EXIT_RULES", "SUPERSEDED_EXIT_RULES", "PLACEBO_RULE", "MISSING_EXIT_RULE",
           "BARS_ENDED_RULE"]
