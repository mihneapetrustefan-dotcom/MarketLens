"""
src/research_store/stage_gate.py
--------------------------------
M10A A8 / M10A2 WP10: `stage-gate-e11-v2`, the Stage B stop gate (E11) and the kill rule (E12), exactly as
pre-registered in docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md (sections 5-7).
v2 (owner decisions approved 2026-12-15; `stage-gate-e11-v1` verdicts exist in local reports and keep their
meaning): the 300-event minimum also applies to volatility hypotheses (Q-M10A-9); a direction hypothesis whose
development sign is short must be backtested on the long/short PAPER variant and is flagged not tradeable with
real money (Q-M10A-11); every backtest must state that its deflated-Sharpe trials were counted across every
pre-registration hash (sample runs: every sample variant) (Q-M10A-16), else it fails `trial-count`.

Inputs: the `event-study-v2` summaries and, per direction hypothesis, the `backtest-v2` output.
* INPUT CHECK first (`check_inputs`; G1 addendum item 3, owner-approved 2026-12-16; still `stage-gate-e11-v2`,
  which had produced no verdict anywhere when this was added): every input must state its universe family and its
  period, else it is refused (fail closed); all inputs must share one family; a `static-reference` input is
  refused — with the label "survivorship-biased: descriptive only, never a gate input" when its period reaches
  before 2019-07-01, otherwise because the secondary family is never gate-eligible (pre-registration section 4).
  Superseded engine outputs are refused too: a backtest not made under `exit-rules-v3` (G1-6, review F8) and an
  event study or backtest not made under `action-subject-v1` (review F3). `evaluate` runs the check itself, so no
  caller can reach a verdict without it (review F9).
* The primary families are FIXED by the pre-registration, not by what a run produced:
  direction = 5 types x 4 horizons, entry B (20 hypotheses); volatility = 5 types x 4 horizons
  (20). Holm runs over the WHOLE family; a hypothesis without a result enters with p = 1
  (fail closed) and fails with `not-evaluated`.
* Direction passes only if ALL hold: n >= 300 net events; net mean > 0 with Holm-adjusted
  p < 0.05; the backtest beats the random-entry placebo (placebo p <= 0.05); the same net sign
  in >= 60% of calendar years; the 2x slippage net mean > 0 with Holm-adjusted p < 0.05 (Holm
  over the family's 2x p-values) and, the backtest's 2x-slippage net return > 0.
  A short-sign hypothesis also needs the long/short paper backtest; every backtest needs the
  conservative trial-count basis.
* Volatility passes if n >= 300 events and the walk-forward MAE improvement is > 0 with Holm-adjusted
  p < 0.05, i.e. its Holm-adjusted 95% confidence interval lies above zero.
* A type passes if at least one of its primary hypotheses passes. If no type passes, the E12
  kill rule applies: M11 does not run; the owner gets the report; the next direction is decided
  together.
The verdict carries the run label (`SAMPLE: NOT EVIDENCE` for any sample run).
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.research_store import stats_v2
from src.research_store.events_m10 import EVENT_TYPES
from src.research_store.universe_v3 import FAMILIES, STRICT_FROM, SURVIVORSHIP_LABEL

GATE_VERSION = "stage-gate-e11-v2"
SUPERSEDES = "stage-gate-e11-v1"
TYPES = EVENT_TYPES
HORIZONS = (1, 3, 5, 10)
PRIMARY_VARIANT = "B"
MIN_EVENTS = 300
ALPHA = 0.05
MIN_SAME_SIGN = 0.60
PLACEBO_ALPHA = 0.05
TRIAL_BASIS = {True: "sample-variants", False: "all-prereg-hashes"}
NOT_TRADEABLE = "not tradeable with real money until a margin account exists (Q-M10A-11)"
KILL_RULE = ("E12 KILL RULE: no event type passed the Stage B gate. M11 does not run. The owner receives "
             "this report, and the next direction is decided together.")


class GateInputRefused(ValueError):
    """An input the gate must not evaluate (the message names the input and the rule, never a value)."""


def check_inputs(study: dict, backtests: Optional[Dict[str, dict]] = None) -> str:
    """
    G1 addendum item 3: refuse (raise GateInputRefused) any input without a stated family or period, inputs of
    different families, and every `static-reference` input: its months before 2019-07-01 are survivorship-biased
    (descriptive only, never a gate input) and the secondary family is never gate-eligible (pre-registration §4).
    M10A2 G1-6: a backtest made under other exit rules than `backtest_v2.EXIT_RULES` (`exit-rules-v1`,
    `exit-rules-v2`) is superseded and refused; so is an event study or a backtest not made under
    `returns_v2.ACTION_RULE` (`action-subject-v1`, independent review F3).
    Returns the family of the inputs.
    """
    from src.research_store.backtest_v2 import EXIT_RULES
    from src.research_store.returns_v2 import ACTION_RULE
    if not isinstance(study, dict):
        raise GateInputRefused("the event study is not an event-study-v2 output")
    if study.get("actions") != ACTION_RULE:
        raise GateInputRefused(f"the event study was made under action rule {study.get('actions')!r}: superseded, "
                               f"re-run it under {ACTION_RULE}")
    items = [("the event study", study.get("mode"), (study.get("period") or {}).get("first"))]
    for hid, bt in sorted((backtests or {}).items()):
        bt = bt if isinstance(bt, dict) else {}
        exits = (bt.get("spec") or {}).get("exits")
        if exits != EXIT_RULES:      # M10A2 G1-6: exit-rules-v1 and -v2 outputs are superseded
            raise GateInputRefused(f"the backtest of {hid} was made under exit rules {exits!r}: superseded, "
                                   f"re-run it under {EXIT_RULES}")
        actions = (bt.get("spec") or {}).get("actions")
        if actions != ACTION_RULE:
            raise GateInputRefused(f"the backtest of {hid} was made under action rule {actions!r}: superseded, "
                                   f"re-run it under {ACTION_RULE}")
        items.append((f"the backtest of {hid}", bt.get("mode"), (bt.get("spec") or {}).get("start")))
    families = set()
    for name, family, first in items:
        if family not in FAMILIES:
            raise GateInputRefused(f"{name} does not state its universe family (strict or static-reference)")
        if not isinstance(first, str) or len(first) < 7:
            raise GateInputRefused(f"{name} does not state its period")
        if family == "static-reference":
            if first[:7] < STRICT_FROM[:7]:
                raise GateInputRefused(f"{name}: static-reference months before {STRICT_FROM} are "
                                       f"{SURVIVORSHIP_LABEL}")
            raise GateInputRefused(f"{name}: the static-reference family is secondary and never gate-eligible "
                                   "(pre-registration section 4)")
        families.add(family)
    if len(families) != 1:
        raise GateInputRefused("the inputs come from different universe families")
    return families.pop()


def direction_ids() -> List[str]:
    return [f"direction:{t}:h{h}:{PRIMARY_VARIANT}" for t in TYPES for h in HORIZONS]


def volatility_ids() -> List[str]:
    return [f"volatility:{t}:h{h}:{PRIMARY_VARIANT}" for t in TYPES for h in HORIZONS]


def _p(value) -> float:
    return 1.0 if value is None else float(value)


def _crit(ok: Optional[bool], reason: str) -> dict:
    return {"pass": bool(ok), "reason": reason}


def evaluate(study: dict, backtests: Optional[Dict[str, dict]] = None, *, label: str) -> dict:
    """The verdict per primary hypothesis and per type, plus the E12 decision, from one `event-study-v2` output
    and its backtests. `check_inputs` runs first (review F9): a refused input raises `GateInputRefused`."""
    backtests = backtests or {}
    check_inputs(study, backtests)
    summaries = study.get("summaries")
    if not isinstance(summaries, list):
        raise GateInputRefused("the event study carries no summaries")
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
        sign = (by_id.get(hid) or {}).get("direction")
        if sign == -1:
            paper = bool(((bt or {}).get("spec") or {}).get("long_short")) and (bt or {}).get("short_sign")
            criteria["short_sign_paper_variant"] = _crit(
                paper, "short sign: backtested on the long/short paper variant" if paper else
                "short sign: needs the long/short paper backtest (Q-M10A-11)")
        expected = TRIAL_BASIS[str(label).startswith("SAMPLE")]
        basis = (bt or {}).get("trial_basis")
        dsr = (((bt or {}).get("metrics") or {}).get("deflated_sharpe") or {})
        criteria["trial_count"] = _crit(
            bt is not None and basis == expected and (dsr.get("trials") or 0) >= 1,
            f"deflated Sharpe over {dsr.get('trials')} trials, basis {basis} (needs {expected}; Q-M10A-16)")
        s_mean, s_adj = stress.get("mean"), holm_2x[hid]
        bt_stress = ((bt or {}).get("stress_2x_slippage") or {}).get("net_return")
        ok_2x = s_mean is not None and s_mean > 0 and s_adj < ALPHA and (bt_stress is None or bt_stress > 0)
        criteria["slippage_2x"] = _crit(ok_2x and bt is not None,
                                        f"2x net mean {_fmt(s_mean)}, Holm p {s_adj:.4g}, backtest 2x net "
                                        f"{_fmt(bt_stress)}" + ("" if bt is not None else " (no backtest)"))
        hypotheses.append({"hypothesis_id": hid, "family": "primary-direction",
                           "pass": all(c["pass"] for c in criteria.values()), "criteria": criteria,
                           "holm_p": adj, "holm_p_2x": s_adj, "direction": sign,
                           "real_money_tradeable": sign == 1, "deflated_sharpe": dsr.get("dsr"),
                           **({"flag": NOT_TRADEABLE} if sign == -1 else {})})
    for hid in v_ids:
        result = by_id.get(hid) or {}
        criteria = {}
        if not result:
            criteria["evaluated"] = _crit(False, "not-evaluated")
        n = result.get("n") or 0
        criteria["events"] = _crit(n >= MIN_EVENTS, f"n={n} (needs >= {MIN_EVENTS}; Q-M10A-9)")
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
        real = [h for h in passed if next(x for x in hypotheses if x["hypothesis_id"] == h).get(
            "real_money_tradeable", True)]
        types[t] = {"pass": bool(passed), "passing_hypotheses": passed,
                    "real_money_tradeable": bool(real) if passed else None,
                    **({"flag": f"passes only on short-sign hypotheses: {NOT_TRADEABLE}"} if passed and not real
                       else {})}
    any_pass = any(v["pass"] for v in types.values())
    return {"gate": GATE_VERSION, "label": label, "types": types, "hypotheses": hypotheses,
            "family_sizes": {"primary-direction": len(d_ids), "primary-volatility": len(v_ids)},
            "kill_rule_applies": not any_pass, "kill_rule": KILL_RULE if not any_pass else None,
            "secondary_note": "secondary and exploratory analyses never pass the gate (pre-registration section 4)"}


def _fmt(value) -> str:
    return "n/a" if value is None else f"{value:.6g}"


def to_markdown(verdict: dict) -> str:
    lines = [f"# Stage B gate verdict ({verdict['gate']})", "", f"**{verdict['label']}**", ""]
    lines += ["| Type | Verdict | Passing hypotheses | Note |", "|---|---|---|---|"]
    for t, v in verdict["types"].items():
        lines.append(f"| {t} | {'PASS' if v['pass'] else 'FAIL'} | {', '.join(v['passing_hypotheses']) or '-'} | "
                     f"{v.get('flag', '')} |")
    lines += ["", "| Hypothesis | Verdict | Criterion | Result | Reason |", "|---|---|---|---|---|"]
    for h in verdict["hypotheses"]:
        for name, c in h["criteria"].items():
            lines.append(f"| {h['hypothesis_id']} | {'PASS' if h['pass'] else 'FAIL'} | {name} | "
                         f"{'pass' if c['pass'] else 'fail'} | {c['reason']} |")
    lines += ["", verdict["secondary_note"], ""]
    if verdict["kill_rule_applies"]:
        lines += ["**" + verdict["kill_rule"] + "**", ""]
    return "\n".join(lines)


__all__ = ["evaluate", "check_inputs", "GateInputRefused", "to_markdown", "direction_ids", "volatility_ids",
           "GATE_VERSION", "SUPERSEDES", "KILL_RULE",
           "TYPES", "HORIZONS", "MIN_EVENTS", "ALPHA", "MIN_SAME_SIGN", "PLACEBO_ALPHA", "TRIAL_BASIS", "NOT_TRADEABLE"]
