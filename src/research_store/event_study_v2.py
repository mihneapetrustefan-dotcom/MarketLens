"""
src/research_store/event_study_v2.py
------------------------------------
M10A A6: `event-study-v2`. Specification with worked examples:
docs/quanonic/research/EVENT_STUDY_V2_SPEC.md (the spec is the reference; this is its code).

* Abnormal return vs SPY: market-adjusted (primary) AR = R_i - R_SPY over the same entry and
  exit; market model (robustness) with alpha/beta from daily returns on sessions [-250, -30]
  before the entry session, at least 120 valid paired days, read POINT-IN-TIME (a view at the
  decision time).
* Horizons 1, 3, 5, 10 sessions (the entry session is session 1; exit at the h-th close).
* Entry variants A / B / C (`event_clock.entry_plan`). SPY enters by the same rule.
* Per event and horizon: AR (market-adjusted), AR (market model), CAR (sum of daily ARs),
  BHAR, |AR|, realized-volatility ratio post/pre (h >= 3; pre = 60 sessions before entry) and
  the naive volatility baseline `naive-abs-move-v1` (the mean |market-adjusted h-session move|
  over non-overlapping windows in [-250, -30], at least 10 windows, PIT; without enough own
  history, the type cross-section: the mean |AR| of earlier events of the same type and horizon
  whose exit precedes the entry, at least 30).
* Summaries per (type, horizon) (and per subtype, exploratory): CAAR with an SE clustered by
  event date, t, p (Student t, G-1 df), 95% CI, median, share positive, per-year means and the
  same-sign share, Cohen's d with CI, BHAR, the market-model robustness mean and p; the E11 net
  test (`event-net-cost-v1`: d x AR - round-trip cost, base and 2x slippage); for the
  volatility family the walk-forward MAE improvement (`vol-walk-forward-v1`). EVERY summary is
  registered in the variant registry before it is computed (E10).
* SEALED: development runs exclude an event whose horizon crosses into the holdout
  (`holdout-horizon-v1`: excluded, never truncated); prices are read only through the sealed
  reader. Missing data -> excluded with a named reason; nothing is imputed.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from src.research_store import stats_v2
from src.research_store.costs import CostParams, order_cost
from src.research_store.event_clock import entry_from_minutes, entry_plan, horizon_sessions, sessions_before
from src.research_store.holdout import SealedReadError, horizon_allowed
from src.research_store.prereg import RunContext, register
from src.research_store.returns_v2 import ACTION_RULE, daily_returns, subject_actions, window_return
from src.research_store.timeutil import ResearchCalendar

ENGINE = "event-study-v2"
SPEC_VERSION = "event-study-v2-spec-v1"
BENCHMARK_ID = "benchmark:SPY"
BENCHMARK_SYMBOL = "SPY"
ESTIMATION = (250, 30)          # sessions before entry: [-250, -30]
MIN_ESTIMATION = 120
PRE_VOL_SESSIONS = 60
NAIVE_RULE = "naive-abs-move-v1"
WALK_FORWARD_RULE = "vol-walk-forward-v1"
MIN_TRAIN_EVENTS = 30
MIN_NAIVE_WINDOWS = 10
HORIZONS = (1, 3, 5, 10)
#: `event-net-cost-v1`: the E11 net return of an event is d x AR - c, where c is the round-trip cost
#: of a REFERENCE position (USD 2,500 = 25% of the USD 10,000 capital rule; at least one share) at the
#: entry price, closed at entry x (1 + R_stock): `ibkr-tiered-v1` at the first tier (month volume 0,
#: conservative) plus `slippage-v1` 0.1% per side (and 0.2% for the 2x stress), as a fraction of the
#: entry value. c is computed for both trade directions (a short sells first).
NET_COST_RULE = "event-net-cost-v1"
REFERENCE_POSITION = 2_500.0


class Prices:
    """Sealed price access for one run: outcome reads at the run cutoff, estimation reads PIT."""

    def __init__(self, reader, ctx: RunContext, run_cutoff: str):
        self.reader, self.ctx, self.run_cutoff = reader, ctx, run_cutoff

    def view(self, cutoff: Optional[str] = None):
        return self.reader.as_of_v3(cutoff or self.run_cutoff, unseal=self.ctx.unseal)

    def bars(self, security_id: str, start: str, end: str, cutoff: Optional[str] = None) -> List[dict]:
        """`bars-v3-segment` bars of one segment (M10A2); any other scope is refused."""
        from src.research_store.returns_v2 import require_v2_scope
        return require_v2_scope(self.view(cutoff).security_bars_v3(security_id, start, end),
                                allowed=("bars-v3-segment",))

    def actions(self, symbols: Iterable[str], cutoff: Optional[str] = None) -> List[dict]:
        """The RAW actions naming one of `symbols` as subject OR other symbol: a caller keeps only the security's own
        through `returns_v2.subject_actions` (`action-subject-v1`, M10A2 review F3) before applying any."""
        return self.view(cutoff).corporate_actions_v2([s for s in symbols if s])

    def minutes(self, security_id: str, session: str) -> List[dict]:
        return self.view().minute_bars(security_id, session)

    def price_of(self, cutoff: Optional[str] = None) -> Callable[[str, str], Optional[float]]:
        view = self.view(cutoff)
        return lambda symbol, session: view.close_by_symbol_v3(symbol, session)


def _entry_price(plan, security_id: str, bars_by: Dict[str, dict], prices: Prices) -> Tuple[Optional[float], str]:
    if plan.bar_kind == "daily-open":
        bar = bars_by.get(plan.entry_session)
        if not bar or not bar["volume"] or bar["volume"] <= 0:
            return None, "no-entry-bar"
        return bar["open"], "daily-open"
    found = entry_from_minutes(plan, prices.minutes(security_id, plan.entry_session))
    if not found:
        return None, "no-minute-entry-bar"
    return found["open"], "minute-open"


def round_trip_cost(entry_price: float, exit_price: float, direction: int, params: CostParams) -> float:
    """`event-net-cost-v1`: the round-trip cost of the reference position as a fraction of its entry value."""
    shares = max(1, math.floor(REFERENCE_POSITION / entry_price))
    first, second = ("buy", "sell") if direction == 1 else ("sell", "buy")
    a = order_cost(shares=shares, price=entry_price, side=first, month_volume_before=0, params=params)
    b = order_cost(shares=shares, price=exit_price, side=second, month_volume_before=0, params=params)
    return (a.total + b.total) / (shares * entry_price)


def _ols(xs: Sequence[float], ys: Sequence[float]) -> Tuple[float, float]:
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    beta = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return my - beta * mx, beta


def _path(bars, actions, entry, price, sessions, listed_to, price_of) -> List[Optional[float]]:
    out = []
    for exit_session in sessions:
        value, _basis = window_return(bars, actions, entry_session=entry, entry_price=price,
                                      exit_session=exit_session, listed_to=listed_to, price_of=price_of)
        out.append(None if value is None else 1.0 + value)
    return out


def measure_event(event, prices: Prices, *, variant: str, horizons: Sequence[int] = HORIZONS,
                  listed_to: Optional[str] = None, calendar: Optional[ResearchCalendar] = None) -> List[dict]:
    """One row per horizon: the measures or the exclusion reason."""
    calendar = calendar or ResearchCalendar()
    plan = entry_plan(event.decision_utc, variant, calendar)
    entry = plan.entry_session
    all_sessions = horizon_sessions(entry, max(horizons), calendar)
    base = {"event_id": event.event_id, "event_type": event.event_type, "subtype": event.subtype,
            "security_id": event.security_id, "variant": variant, "entry_session": entry,
            "year": entry[:4], "timing": plan.timing, "flags": list(event.flags)}
    rows, allowed = [], []
    for h in horizons:
        exit_session = all_sessions[h - 1]
        reason = None
        if event.excluded:
            reason = event.excluded
        elif prices.ctx.run_kind != "holdout":
            if entry < prices.ctx.first_date:
                reason = "before-development-period"
            else:
                reason = horizon_allowed(entry, exit_session, unsealed=False)
        elif entry < prices.ctx.first_date or exit_session > prices.ctx.last_date:
            reason = "outside-holdout-window"
        rows.append({**base, "horizon": h, "exit_session": exit_session, "excluded": reason})
        if reason is None:
            allowed.append(h)
    if not allowed:
        return rows
    last = all_sessions[max(allowed) - 1]
    try:
        stock = prices.bars(event.security_id, entry, last)
        spy = prices.bars(BENCHMARK_ID, entry, last)
    except SealedReadError:
        for row in rows:
            row["excluded"] = row["excluded"] or "sealed"
        return rows
    s_by, m_by = {b["session_date"]: b for b in stock}, {b["session_date"]: b for b in spy}
    p_stock, why_s = _entry_price(plan, event.security_id, s_by, prices)
    p_spy, why_m = _entry_price(plan, BENCHMARK_ID, m_by, prices)
    actions = subject_actions(prices.actions([event.symbol]), stock, [event.symbol])      # action-subject-v1
    spy_actions = subject_actions(prices.actions([BENCHMARK_SYMBOL]), spy, [BENCHMARK_SYMBOL])
    price_of = prices.price_of()
    est = _estimation(event, prices, entry, calendar)
    for row in rows:
        if row["excluded"]:
            continue
        if p_stock is None or p_spy is None:
            row["excluded"] = why_s if p_stock is None else f"benchmark-{why_m}"
            continue
        h = row["horizon"]
        sessions = all_sessions[:h]
        vi = _path(stock, actions, entry, p_stock, sessions, listed_to, price_of)
        vm = _path(spy, spy_actions, entry, p_spy, sessions, None, price_of)
        if vi[-1] is None or vm[-1] is None:
            _v, reason = window_return(stock, actions, entry_session=entry, entry_price=p_stock,
                                       exit_session=sessions[-1], listed_to=listed_to, price_of=price_of)
            row["excluded"] = reason if vi[-1] is None else "benchmark-no-exit-bar"
            continue
        r_i, r_m = vi[-1] - 1.0, vm[-1] - 1.0
        row.update(entry_price_basis=why_s, r_stock=r_i, r_market=r_m, ar=r_i - r_m, abs_ar=abs(r_i - r_m),
                   bhar=vi[-1] - vm[-1])
        exit_price = p_stock * (1.0 + r_i)
        if exit_price > 0:
            base_params, stress = CostParams(), CostParams().stressed(2.0)
            row.update(cost_long=round_trip_cost(p_stock, exit_price, 1, base_params),
                       cost_short=round_trip_cost(p_stock, exit_price, -1, base_params),
                       cost_long_2x=round_trip_cost(p_stock, exit_price, 1, stress),
                       cost_short_2x=round_trip_cost(p_stock, exit_price, -1, stress))
        daily_i = _daily_from_path(vi)
        daily_m = _daily_from_path(vm)
        if daily_i and daily_m:
            row["car"] = sum(a - b for a, b in zip(daily_i, daily_m))
        if est.get("beta") is not None:
            row["ar_mm"] = r_i - (est["alpha"] * h + est["beta"] * r_m)
        else:
            row["ar_mm_missing"] = est.get("reason")
        if h >= 3 and daily_i and len(daily_i) >= 3 and est.get("pre_sd"):
            post = stats_v2.sd(daily_i)
            row["vol_ratio"] = post / est["pre_sd"] if post is not None else None
        naive = est.get("naive", {}).get(h)
        row["naive_abs"] = naive
        if naive is None:
            row["naive_missing"] = est.get("naive_reason", "naive-insufficient-windows")
    return rows


def _daily_from_path(values: List[Optional[float]]) -> Optional[List[float]]:
    if any(v is None for v in values):
        return None
    out, prev = [], 1.0
    for v in values:
        out.append(v / prev - 1.0)
        prev = v
    return out


def _estimation(event, prices: Prices, entry: str, calendar: ResearchCalendar) -> dict:
    """Beta, pre-event volatility and the naive baseline, read at the DECISION time (PIT)."""
    window = sessions_before(entry, ESTIMATION[0], calendar)
    est = window[: ESTIMATION[0] - ESTIMATION[1] + 1]           # [-250, -30]
    pre = window[-PRE_VOL_SESSIONS:]
    cutoff = event.decision_utc
    out: dict = {}
    try:
        stock = prices.bars(event.security_id, window[0], window[-1], cutoff)
        spy = prices.bars(BENCHMARK_ID, window[0], window[-1], cutoff)
    except SealedReadError:
        return {"reason": "sealed"}
    actions = subject_actions(prices.actions([event.symbol], cutoff), stock, [event.symbol])
    spy_actions = subject_actions(prices.actions([BENCHMARK_SYMBOL], cutoff), spy, [BENCHMARK_SYMBOL])
    ri, rm = daily_returns(stock, actions, calendar), daily_returns(spy, spy_actions, calendar)
    est_set = set(est)
    paired = [(rm[d], ri[d]) for d in sorted(ri) if d in rm and d in est_set]
    if len(paired) >= MIN_ESTIMATION:
        out["alpha"], out["beta"] = _ols([p[0] for p in paired], [p[1] for p in paired])
    else:
        out["reason"] = "insufficient-estimation-window"
    pre_returns = [ri[d] for d in pre if d in ri]
    out["pre_sd"] = stats_v2.sd(pre_returns) if len(pre_returns) >= PRE_VOL_SESSIONS // 2 else None
    s_by, m_by = {b["session_date"]: b for b in stock}, {b["session_date"]: b for b in spy}
    out["naive"] = {}
    for h in HORIZONS:
        moves = []
        for k in range(0, len(est) - h, h):
            a, b = est[k], est[k + h]
            if a in s_by and b in s_by and a in m_by and b in m_by:
                vi, _ = window_return(stock, actions, entry_session=a, entry_price=s_by[a]["close"], exit_session=b)
                vm, _ = window_return(spy, spy_actions, entry_session=a, entry_price=m_by[a]["close"], exit_session=b)
                if vi is not None and vm is not None:
                    moves.append(abs(vi - vm))
        if len(moves) >= MIN_NAIVE_WINDOWS:
            out["naive"][h] = sum(moves) / len(moves)
    return out


# ---------------------------------------------------------------------------- summaries
def _family(kind: str, variant: str, by_subtype: bool) -> str:
    if by_subtype:
        return "exploratory"
    if variant != "B":
        return "secondary"
    return "primary-direction" if kind == "direction" else "primary-volatility"


def net_returns(used: List[dict], direction: int, stress: bool = False) -> List[Optional[float]]:
    """E11 net return per event: d x AR - c (`event-net-cost-v1`); None when the cost is unavailable."""
    key = ("cost_long" if direction == 1 else "cost_short") + ("_2x" if stress else "")
    return [direction * r["ar"] - r[key] if r.get(key) is not None else None for r in used]


def _net_test(used: List[dict], direction: int, stress: bool) -> dict:
    nets = net_returns(used, direction, stress)
    pairs = [(n, r) for n, r in zip(nets, used) if n is not None]
    test = stats_v2.clustered_mean([n for n, _ in pairs], [r["entry_session"] for _, r in pairs])
    years = stats_v2.per_year((r["year"], n) for n, r in pairs)
    return {"n": test["n"], "mean": test["mean"], "se_clustered": test["se"], "t": test["t"], "p": test["p"],
            "ci_low": test["ci_low"], "ci_high": test["ci_high"], "per_year": years,
            "same_sign_year_share": stats_v2.same_sign_share(years, test["mean"]) if test["mean"] is not None
            else None, "rule": NET_COST_RULE}


def direction_summary(rows: List[dict], direction: Optional[int] = None) -> dict:
    """
    The gross market-adjusted AR test, plus the E11 NET test: the trade direction d is the sign of the
    gross DEVELOPMENT CAAR (+1 when it is zero) and the net p-value is TWO-SIDED, which pays for choosing d
    from the data (pre-registered, M10B_STAGE_B_PREREG.md section 5). A development or sample run takes d
    from its own rows; a holdout run passes the development d (`direction`) and never re-chooses it from
    holdout data (M10A B3 review, finding F2).
    """
    used = [r for r in rows if not r.get("excluded") and r.get("ar") is not None]
    ars = [r["ar"] for r in used]
    clusters = [r["entry_session"] for r in used]
    test = stats_v2.clustered_mean(ars, clusters)
    years = stats_v2.per_year((r["year"], r["ar"]) for r in used)
    if direction in (1, -1):
        source = "development"
    else:
        direction, source = (-1 if (test["mean"] or 0.0) < 0 else 1), "data"
    mm = [r["ar_mm"] for r in used if r.get("ar_mm") is not None]
    mm_test = stats_v2.clustered_mean(mm, [r["entry_session"] for r in used if r.get("ar_mm") is not None])
    excluded: Dict[str, int] = {}
    for r in rows:
        if r.get("excluded"):
            key = r["excluded"].split(":")[0] if r["excluded"].startswith("clustered-into") else r["excluded"]
            excluded[key] = excluded.get(key, 0) + 1
    return {"n": len(used), "caar": test["mean"], "se_clustered": test["se"], "t": test["t"], "p": test["p"],
            "ci_low": test["ci_low"], "ci_high": test["ci_high"], "clusters": test["clusters"],
            "median": stats_v2.median(ars), "share_positive": stats_v2.share_positive(ars),
            "per_year": years, "same_sign_year_share": stats_v2.same_sign_share(years, test["mean"]),
            "effect_size": stats_v2.effect_size(ars),
            "bhar_mean": stats_v2.mean([r["bhar"] for r in used]),
            "car_mean": stats_v2.mean([r["car"] for r in used if r.get("car") is not None]),
            "market_model": {"n": mm_test["n"], "mean": mm_test["mean"], "p": mm_test["p"]},
            "confounded": sum(1 for r in used if any(f.startswith("confound:") for f in r["flags"])),
            "excluded": excluded, "direction": direction, "direction_source": source,
            "net": _net_test(used, direction, False) if used else None,
            "net_2x_slippage": _net_test(used, direction, True) if used else None}


def fill_cross_section_naive(rows: List[dict]) -> int:
    """
    `naive-abs-move-v1` fallback: an event without enough own history gets the mean |AR| of the SAME
    type and horizon over earlier events whose exit precedes its entry (>= 30 events, PIT). Returns the
    number filled; each filled row carries `naive_basis = type-cross-section`.
    """
    filled = 0
    done = sorted((r for r in rows if not r.get("excluded") and r.get("abs_ar") is not None),
                  key=lambda r: r["exit_session"])
    for row in rows:
        if row.get("excluded") or row.get("abs_ar") is None:
            continue
        if row.get("naive_abs"):
            row.setdefault("naive_basis", "same-security")
            continue
        prior = [r["abs_ar"] for r in done if r["event_type"] == row["event_type"] and r["horizon"] == row["horizon"]
                 and r["exit_session"] < row["entry_session"]]
        if len(prior) >= MIN_TRAIN_EVENTS:
            row["naive_abs"] = sum(prior) / len(prior)
            row["naive_basis"] = "type-cross-section"
            filled += 1
    return filled


def volatility_summary(rows: List[dict]) -> dict:
    """`vol-walk-forward-v1`: k_Y = median(|AR| / naive) over events of earlier years (>= 30), predict k x naive."""
    fill_cross_section_naive(rows)
    used = sorted((r for r in rows if not r.get("excluded") and r.get("abs_ar") is not None
                   and r.get("naive_abs")), key=lambda r: (r["entry_session"], r["event_id"]))
    improvements, clusters, predicted = [], [], 0
    for row in used:
        train = [r["abs_ar"] / r["naive_abs"] for r in used if r["year"] < row["year"]]
        if len(train) < MIN_TRAIN_EVENTS:
            continue
        k = stats_v2.median(train)
        predicted += 1
        err_naive = abs(row["abs_ar"] - row["naive_abs"])
        err_model = abs(row["abs_ar"] - k * row["naive_abs"])
        improvements.append(err_naive - err_model)
        clusters.append(row["entry_session"])
    test = stats_v2.clustered_mean(improvements, clusters)
    ratios = [r["vol_ratio"] for r in used if r.get("vol_ratio") is not None]
    return {"n": len(used), "n_predicted": predicted, "mean_abs_ar": stats_v2.mean([r["abs_ar"] for r in used]),
            "mean_naive": stats_v2.mean([r["naive_abs"] for r in used]),
            "mae_improvement": test["mean"], "se_clustered": test["se"], "p": test["p"],
            "ci_low": test["ci_low"], "ci_high": test["ci_high"], "median_vol_ratio": stats_v2.median(ratios),
            "rule": WALK_FORWARD_RULE}


def summarize(rows: List[dict], ctx: RunContext, registry, *, by_subtype: bool = False,
              directions: Optional[Dict[str, int]] = None) -> List[dict]:
    """
    Register, then compute, every (type[, subtype], horizon) summary of both families. With `directions`
    (a holdout run: {hypothesis id: development d}), a direction hypothesis without a development
    direction is not evaluated (prereg section 9) and is not registered.
    """
    groups: Dict[tuple, List[dict]] = {}
    for row in rows:
        key = (row["event_type"], row["subtype"] if by_subtype else None, row["horizon"], row["variant"])
        groups.setdefault(key, []).append(row)
    out = []
    for (etype, subtype, h, variant), members in sorted(groups.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        for kind in ("direction", "volatility"):
            family = _family(kind, variant, by_subtype)
            spec = {"spec": SPEC_VERSION, "type": etype, "subtype": subtype, "horizon": h, "variant": variant,
                    "measure": "ar-market-adjusted" if kind == "direction" else WALK_FORWARD_RULE}
            hypothesis = f"{kind}:{etype}{':' + subtype if subtype else ''}:h{h}:{variant}"
            fixed = None
            if kind == "direction" and directions is not None:
                fixed = directions.get(hypothesis)
                if fixed not in (1, -1):
                    continue
            key = register(registry, engine=ENGINE, family=family, hypothesis_id=hypothesis, spec=spec, ctx=ctx)
            result = direction_summary(members, fixed) if kind == "direction" else volatility_summary(members)
            out.append({"variant_key": key, "family": family, "hypothesis_id": hypothesis, "label": ctx.label,
                        "run_kind": ctx.run_kind, **spec, "result": result})
    return out


def run(events, prices: Prices, ctx: RunContext, registry, *, variant: str = "B",
        horizons: Sequence[int] = HORIZONS, listed_to: Optional[Dict[str, Optional[str]]] = None,
        calendar: Optional[ResearchCalendar] = None, directions: Optional[Dict[str, int]] = None) -> dict:
    rows = []
    for event in events:
        rows.extend(measure_event(event, prices, variant=variant, horizons=horizons,
                                  listed_to=(listed_to or {}).get(event.security_id), calendar=calendar))
    summaries = summarize(rows, ctx, registry, directions=directions)
    if any(r.get("subtype") for r in rows):
        summaries += summarize([r for r in rows if r.get("subtype")], ctx, registry, by_subtype=True,
                               directions=directions)
    return {"label": ctx.label, "engine": ENGINE, "spec": SPEC_VERSION, "actions": ACTION_RULE, "rows": rows,
            "summaries": summaries}


__all__ = ["run", "measure_event", "summarize", "direction_summary", "volatility_summary", "Prices", "ENGINE",
           "SPEC_VERSION", "BENCHMARK_ID", "BENCHMARK_SYMBOL", "HORIZONS", "NET_COST_RULE", "round_trip_cost",
           "net_returns"]
