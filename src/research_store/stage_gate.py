"""
src/research_store/stage_gate.py
--------------------------------
M10A A8: `stage-gate-e11-v1`, the Stage B stop gate (E11) and the kill rule (E12), exactly as
pre-registered in docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md (sections 5-7).

Inputs: the `event-study-v2` summaries and, per direction hypothesis, the `backtest-v2` output.
* The primary families are FIXED by the pre-registration, not by what a run produced:
  direction = 5 types x 4 horizons, entry B (20 hypotheses); volatility = 5 types x 4 horizons
  (20). Holm runs over the WHOLE family; a hypothesis without a result enters with p = 1
  (fail closed) and fails with `not-evaluated`.
* Direction passes only if ALL hold: n >= 300 net events; net mean > 0 with Holm-adjusted
  p < 0.05; the backtest beats the random-entry placebo (placebo p <= 0.05); the same net sign
  in >= 60% of calendar years; the 2x slippage net mean > 0 with Holm-adjusted p < 0.05 (Holm
  over the family's 2x p-values) and, the backtest's 2x-slippage net return > 0.
* Volatility passes if the walk-forward MAE improvement is > 0 with Holm-adjusted p < 0.05,
  i.e. its Holm-adjusted 95% confidence interval lies above zero.
* A type passes if at least one of its primary hypotheses passes. If no type passes, the E12
  kill rule applies: M11 does not run; the owner gets the report; the next direction is decided
  together.
The verdict carries the run label (`SAMPLE: NOT EVIDENCE` for any sample run).
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.research_store import stats_v2
from src.research_store.events_m10 import EVENT_TYPES

GATE_VERSION = "stage-gate-e11-v1"
TYPES = EVENT_TYPES
HORIZONS = (1, 3, 5, 10)
PRIMARY_VARIANT = "B"
MIN_EVENTS = 300
ALPHA = 0.05
MIN_SAME_SIGN = 0.60
PLACEBO_ALPHA = 0.05
KILL_RULE = ("E12 KILL RULE: no event type passed the Stage B gate. M11 does not run. The owner receives "
             "this report, and the next direction is decided together.")


def direction_ids() -> List[str]:
    return [f"direction:{t}:h{h}:{PRIMARY_VARIANT}" for t in TYPES for h in HORIZONS]


def volatility_ids() -> List[str]:
    return [f"volatility:{t}:h{h}:{PRIMARY_VARIANT}" for t in TYPES for h in HORIZONS]


def _p(value) -> float:
    return 1.0 if value is None else float(value)


def _crit(ok: Optional[bool], reason: str) -> dict:
    return {"pass": bool(ok), "reason": reason}


def evaluate(summaries: List[dict], backtests: Optional[Dict[str, dict]] = None, *, label: str) -> dict:
    """The verdict per primary hypothesis and per type, plus the E12 decision."""
    backtests = backtests or {}
    by_id = {s["hypothesis_id"]: s.get("result") for s in summaries if s.get("hypothesis_id")}
    d_ids, v_ids = direction_ids(), volatility_ids()

    def net(hid, key):
        result = by_id.get(hid) or {}
        return result.get(key) or {}
    holm_net = stats_v2.holm({h: _p(net(h, "net").get("p")) for h in d_ids})
    holm_2x = stats_v2.holm({h: _p(net(h, "net_2x_slippage").get("p")) for h in d_ids})
    holm_vol = stats_v2.holm({h: _p((by_id.get(h) or {}).get("p")) for h in v_ids})

    hypotheses = []
    for hid in d_ids:
        base, stress, bt = net(hid, "net"), net(hid, "net_2x_slippage"), backtests.get(hid)
        criteria = {}
        if not by_id.get(hid):
            criteria["evaluated"] = _crit(False, "not-evaluated")
        n = base.get("n") or 0
        criteria["events"] = _crit(n >= MIN_EVENTS, f"n={n} (needs >= {MIN_EVENTS})")
        mean, adj = base.get("mean"), holm_net[hid]
        criteria["net_mean_holm"] = _crit(mean is not None and mean > 0 and adj < ALPHA,
                                          f"net mean {_fmt(mean)}, Holm p {adj:.4g} (needs > 0 and < {ALPHA})")
        placebo = ((bt or {}).get("benchmarks") or {}).get("placebo") or {}
        pp = placebo.get("p_value")
        criteria["placebo"] = _crit(pp is not None and pp <= PLACEBO_ALPHA,
                                    "not-evaluated (no backtest placebo)" if pp is None
                                    else f"placebo p {pp:.4g} over {placebo.get('draws')} draws (needs <= {PLACEBO_ALPHA})")
        share = base.get("same_sign_year_share")
        criteria["years_same_sign"] = _crit(share is not None and share >= MIN_SAME_SIGN,
                                            f"same-sign share {_fmt(share)} (needs >= {MIN_SAME_SIGN})")
        s_mean, s_adj = stress.get("mean"), holm_2x[hid]
        bt_stress = ((bt or {}).get("stress_2x_slippage") or {}).get("net_return")
        ok_2x = s_mean is not None and s_mean > 0 and s_adj < ALPHA and (bt_stress is None or bt_stress > 0)
        criteria["slippage_2x"] = _crit(ok_2x and bt is not None,
                                        f"2x net mean {_fmt(s_mean)}, Holm p {s_adj:.4g}, backtest 2x net "
                                        f"{_fmt(bt_stress)}" + ("" if bt is not None else " (no backtest)"))
        hypotheses.append({"hypothesis_id": hid, "family": "primary-direction",
                           "pass": all(c["pass"] for c in criteria.values()), "criteria": criteria,
                           "holm_p": adj, "holm_p_2x": s_adj})
    for hid in v_ids:
        result = by_id.get(hid) or {}
        criteria = {}
        if not result:
            criteria["evaluated"] = _crit(False, "not-evaluated")
        imp, adj = result.get("mae_improvement"), holm_vol[hid]
        criteria["beats_naive_out_of_sample"] = _crit(
            imp is not None and imp > 0 and adj < ALPHA,
            f"walk-forward MAE improvement {_fmt(imp)} over {result.get('n_predicted', 0)} predictions, "
            f"Holm p {adj:.4g} (needs > 0 and < {ALPHA}: the Holm-adjusted 95% CI above zero)")
        hypotheses.append({"hypothesis_id": hid, "family": "primary-volatility",
                           "pass": all(c["pass"] for c in criteria.values()), "criteria": criteria, "holm_p": adj})
    types = {}
    for t in TYPES:
        passed = [h["hypothesis_id"] for h in hypotheses if h["pass"] and h["hypothesis_id"].split(":")[1] == t]
        types[t] = {"pass": bool(passed), "passing_hypotheses": passed}
    any_pass = any(v["pass"] for v in types.values())
    return {"gate": GATE_VERSION, "label": label, "types": types, "hypotheses": hypotheses,
            "family_sizes": {"primary-direction": len(d_ids), "primary-volatility": len(v_ids)},
            "kill_rule_applies": not any_pass, "kill_rule": KILL_RULE if not any_pass else None,
            "secondary_note": "secondary and exploratory analyses never pass the gate (pre-registration section 4)"}


def _fmt(value) -> str:
    return "n/a" if value is None else f"{value:.6g}"


def to_markdown(verdict: dict) -> str:
    lines = [f"# Stage B gate verdict ({verdict['gate']})", "", f"**{verdict['label']}**", ""]
    lines += ["| Type | Verdict | Passing hypotheses |", "|---|---|---|"]
    for t, v in verdict["types"].items():
        lines.append(f"| {t} | {'PASS' if v['pass'] else 'FAIL'} | {', '.join(v['passing_hypotheses']) or '-'} |")
    lines += ["", "| Hypothesis | Verdict | Criterion | Result | Reason |", "|---|---|---|---|---|"]
    for h in verdict["hypotheses"]:
        for name, c in h["criteria"].items():
            lines.append(f"| {h['hypothesis_id']} | {'PASS' if h['pass'] else 'FAIL'} | {name} | "
                         f"{'pass' if c['pass'] else 'fail'} | {c['reason']} |")
    lines += ["", verdict["secondary_note"], ""]
    if verdict["kill_rule_applies"]:
        lines += ["**" + verdict["kill_rule"] + "**", ""]
    return "\n".join(lines)


__all__ = ["evaluate", "to_markdown", "direction_ids", "volatility_ids", "GATE_VERSION", "KILL_RULE", "TYPES",
           "HORIZONS", "MIN_EVENTS", "ALPHA", "MIN_SAME_SIGN", "PLACEBO_ALPHA"]
