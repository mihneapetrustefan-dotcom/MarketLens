"""
src/research_store/stats_v2.py
------------------------------
M10A A6/A7/A8: statistics of the research engines, standard library only (no new dependency).

* mean / median / sample standard deviation;
* `clustered_mean`: the mean with a standard error CLUSTERED BY EVENT DATE (CR1: the sum of
  within-cluster residual sums, squared, x G/(G-1)), t = mean/SE, two-sided p from Student's
  t with G-1 degrees of freedom (the regularized incomplete beta function, Numerical Recipes
  continued fraction), and a 95% CI from the same t quantile;
* `effect_size`: Cohen's d = mean / sd with the large-sample 95% CI d +- 1.96 sqrt(1/n + d^2/(2n));
* `holm`: Holm-Bonferroni adjusted p-values (step-down, monotone);
* `deflated_sharpe`: Bailey & Lopez de Prado (2014): the probability that the true Sharpe ratio
  exceeds the expected maximum of N trials' Sharpe ratios, with skewness and kurtosis of the
  returns; N = every variant counted (E10).
"""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

EULER_GAMMA = 0.5772156649015329
_N = NormalDist()


def mean(xs: Sequence[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def median(xs: Sequence[float]) -> Optional[float]:
    if not xs:
        return None
    s = sorted(xs)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def sd(xs: Sequence[float]) -> Optional[float]:
    if len(xs) < 2:
        return None
    mu = mean(xs)
    return math.sqrt(sum((x - mu) ** 2 for x in xs) / (len(xs) - 1))


# ---------------------------------------------------------------------------- Student t
def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction of the incomplete beta function (modified Lentz, Numerical Recipes)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) >= tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) >= tiny else tiny)
            c = 1.0 + aa / c
            c = c if abs(c) >= tiny else tiny
            delta = d * c
            h *= delta
        if abs(delta - 1.0) < 1e-13:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """The regularized incomplete beta function I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    ln = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    front = math.exp(ln)
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1 - x) / b


def t_two_sided_p(t: float, df: float) -> float:
    if df <= 0 or math.isnan(t):
        return float("nan")
    return betainc(df / 2.0, 0.5, df / (df + t * t))


def t_quantile(p: float, df: float) -> float:
    """The p-quantile of Student's t (bisection on the CDF)."""
    if df <= 0:
        return float("nan")
    target = 2 * (1 - p)  # two-sided tail mass for p > 0.5
    lo, hi = 0.0, 1000.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_two_sided_p(mid, df) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ---------------------------------------------------------------------------- clustered mean
def clustered_mean(values: Sequence[float], clusters: Sequence[str]) -> Dict[str, Optional[float]]:
    """Mean, CR1 standard error clustered by `clusters` (the event date), t, two-sided p, 95% CI."""
    n = len(values)
    out = {"n": n, "clusters": len(set(clusters)), "mean": mean(values), "se": None, "t": None, "p": None,
           "ci_low": None, "ci_high": None}
    groups = out["clusters"]
    if n < 2 or groups < 2:
        return out
    mu = out["mean"]
    sums: Dict[str, float] = {}
    for x, g in zip(values, clusters):
        sums[g] = sums.get(g, 0.0) + (x - mu)
    var = sum(v * v for v in sums.values()) / (n * n) * groups / (groups - 1)
    se = math.sqrt(var)
    out["se"] = se
    if se == 0:
        return out
    df = groups - 1
    t = mu / se
    q = t_quantile(0.975, df)
    out.update(t=t, p=t_two_sided_p(t, df), ci_low=mu - q * se, ci_high=mu + q * se)
    return out


def effect_size(values: Sequence[float]) -> Dict[str, Optional[float]]:
    s = sd(values)
    n = len(values)
    if not s or n < 2:
        return {"d": None, "ci_low": None, "ci_high": None}
    d = mean(values) / s
    half = 1.96 * math.sqrt(1.0 / n + d * d / (2.0 * n))
    return {"d": d, "ci_low": d - half, "ci_high": d + half}


def share_positive(values: Sequence[float]) -> Optional[float]:
    return sum(1 for v in values if v > 0) / len(values) if values else None


def holm(pvalues: Dict[str, float]) -> Dict[str, float]:
    """Holm-Bonferroni adjusted p-values (missing p -> 1.0)."""
    items = sorted(((p if p is not None and not math.isnan(p) else 1.0), k) for k, p in pvalues.items())
    m = len(items)
    out, running = {}, 0.0
    for i, (p, key) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[key] = running
    return out


# ---------------------------------------------------------------------------- Sharpe
def sharpe(returns: Sequence[float], periods_per_year: int = 252) -> Optional[float]:
    s = sd(returns)
    if not s:
        return None
    return mean(returns) / s * math.sqrt(periods_per_year)


def _moments(xs: Sequence[float]) -> Tuple[float, float]:
    mu, n = mean(xs), len(xs)
    m2 = sum((x - mu) ** 2 for x in xs) / n
    if m2 == 0:
        return 0.0, 3.0
    m3 = sum((x - mu) ** 3 for x in xs) / n
    m4 = sum((x - mu) ** 4 for x in xs) / n
    return m3 / m2 ** 1.5, m4 / m2 ** 2


def deflated_sharpe(returns: Sequence[float], *, trials: int, trial_sharpe_variance: Optional[float] = None
                    ) -> Dict[str, Optional[float]]:
    """
    DSR on per-period (non-annualized) Sharpe ratios. `trials` = every variant counted (>= 1).
    Without the trials' Sharpe variance, the variance of one Sharpe estimate is used (conservative
    only for a single trial; the engines pass the registry's count).
    """
    n = len(returns)
    s = sd(returns)
    if n < 3 or not s or trials < 1:
        return {"dsr": None, "sr": None, "sr0": None, "trials": trials}
    sr = mean(returns) / s
    skew, kurt = _moments(returns)
    var_sr = trial_sharpe_variance if trial_sharpe_variance is not None else (1 + 0.5 * sr * sr) / (n - 1)
    if trials == 1:
        sr0 = 0.0
    else:
        sr0 = math.sqrt(var_sr) * ((1 - EULER_GAMMA) * _N.inv_cdf(1 - 1.0 / trials)
                                   + EULER_GAMMA * _N.inv_cdf(1 - 1.0 / (trials * math.e)))
    denom = 1 - skew * sr + (kurt - 1) / 4.0 * sr * sr
    if denom <= 0:
        return {"dsr": None, "sr": sr, "sr0": sr0, "trials": trials}
    z = (sr - sr0) * math.sqrt(n - 1) / math.sqrt(denom)
    return {"dsr": _N.cdf(z), "sr": sr, "sr0": sr0, "trials": trials}


def per_year(values: Iterable[Tuple[str, float]]) -> Dict[str, Dict[str, float]]:
    by: Dict[str, List[float]] = {}
    for year, value in values:
        by.setdefault(year, []).append(value)
    return {y: {"n": len(v), "mean": mean(v)} for y, v in sorted(by.items())}


def same_sign_share(year_means: Dict[str, Dict[str, float]], overall: float) -> Optional[float]:
    years = [v["mean"] for v in year_means.values() if v["mean"] is not None]
    if not years or overall is None or overall == 0:
        return None
    return sum(1 for m in years if (m > 0) == (overall > 0) and m != 0) / len(years)


__all__ = ["mean", "median", "sd", "clustered_mean", "effect_size", "share_positive", "holm", "sharpe",
           "deflated_sharpe", "per_year", "same_sign_share", "t_two_sided_p", "t_quantile", "betainc"]
