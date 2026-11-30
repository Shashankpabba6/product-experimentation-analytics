"""Small, dependency-light stats toolkit for A/B test readouts.

Everything here is plain numpy/scipy so the maths is visible - no black-box experiment platform.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy import stats


@dataclass
class Effect:
    metric: str
    control_mean: float
    treatment_mean: float
    abs_diff: float
    rel_lift: float
    ci_low: float           # CI on the absolute difference
    ci_high: float
    p_value: float
    n_control: int
    n_treatment: int
    method: str

    def as_dict(self):
        return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in asdict(self).items()}


def srm_check(n_control: int, n_treatment: int, expected_ratio: float = 0.5) -> dict:
    """Sample ratio mismatch: chi-square goodness of fit against the planned split.
    p < 0.001 is the usual alarm threshold - if it fires, don't trust the rest of the readout."""
    total = n_control + n_treatment
    expected = [total * expected_ratio, total * (1 - expected_ratio)]
    chi2, p = stats.chisquare([n_control, n_treatment], f_exp=expected)
    return {"n_control": n_control, "n_treatment": n_treatment, "chi2": float(chi2), "p_value": float(p),
            "srm_detected": bool(p < 0.001)}


def welch(metric: str, control: np.ndarray, treatment: np.ndarray, alpha: float = 0.05,
          method: str = "welch t-test") -> Effect:
    c, t = np.asarray(control, float), np.asarray(treatment, float)
    mc, mt = c.mean(), t.mean()
    vc, vt = c.var(ddof=1) / len(c), t.var(ddof=1) / len(t)
    se = np.sqrt(vc + vt)
    dof = (vc + vt) ** 2 / (vc ** 2 / (len(c) - 1) + vt ** 2 / (len(t) - 1))
    diff = mt - mc
    tcrit = stats.t.ppf(1 - alpha / 2, dof)
    p = 2 * stats.t.sf(abs(diff / se), dof)
    return Effect(metric, mc, mt, diff, diff / mc if mc else np.nan, diff - tcrit * se, diff + tcrit * se,
                  float(p), len(c), len(t), method)


def two_proportions(metric: str, x_c: int, n_c: int, x_t: int, n_t: int, alpha: float = 0.05) -> Effect:
    """z-test with pooled SE for the p-value, unpooled SE for the CI (standard practice)."""
    pc, pt = x_c / n_c, x_t / n_t
    pooled = (x_c + x_t) / (n_c + n_t)
    se_pooled = np.sqrt(pooled * (1 - pooled) * (1 / n_c + 1 / n_t))
    z = (pt - pc) / se_pooled if se_pooled > 0 else 0.0
    p = 2 * stats.norm.sf(abs(z))
    se = np.sqrt(pc * (1 - pc) / n_c + pt * (1 - pt) / n_t)
    zc = stats.norm.ppf(1 - alpha / 2)
    diff = pt - pc
    return Effect(metric, pc, pt, diff, diff / pc if pc else np.nan, diff - zc * se, diff + zc * se,
                  float(p), n_c, n_t, "two-proportion z-test")


def cuped_adjust(y: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, float, float]:
    """CUPED (Deng et al. 2013): y_adj = y - theta * (x - mean(x)), theta = cov(x, y) / var(x).
    Theta is estimated on the pooled sample (both arms) so it doesn't depend on treatment.
    Returns adjusted y, theta, and the share of variance removed (= corr(x, y)^2)."""
    y, x = np.asarray(y, float), np.asarray(x, float)
    theta = np.cov(x, y, ddof=1)[0, 1] / np.var(x, ddof=1)
    y_adj = y - theta * (x - x.mean())
    reduction = 1 - np.var(y_adj, ddof=1) / np.var(y, ddof=1)
    return y_adj, float(theta), float(reduction)


def bootstrap_diff(control: np.ndarray, treatment: np.ndarray, n_boot: int = 4000, alpha: float = 0.05,
                   stat=np.mean, seed: int = 0) -> tuple[float, float]:
    """Percentile bootstrap CI for stat(treatment) - stat(control). Good sanity check for skewed metrics."""
    rng = np.random.default_rng(seed)
    c, t = np.asarray(control, float), np.asarray(treatment, float)
    bc = stat(c[rng.integers(0, len(c), (n_boot, len(c)))], axis=1)
    bt = stat(t[rng.integers(0, len(t), (n_boot, len(t)))], axis=1)
    d = bt - bc
    return float(np.quantile(d, alpha / 2)), float(np.quantile(d, 1 - alpha / 2))


def holm(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values (controls family-wise error, uniformly better than Bonferroni)."""
    p = np.asarray(p_values, float)
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        adj[i] = running
    return adj.tolist()


def mde_mean(sd: float, n_per_arm: int, alpha: float = 0.05, power: float = 0.8) -> float:
    """Minimum detectable absolute difference in means for a two-sided test with equal arms."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return float(z * sd * np.sqrt(2 / n_per_arm))


def sample_size_proportion(p0: float, rel_lift: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Users per arm needed to detect a relative lift on a conversion rate."""
    p1 = p0 * (1 + rel_lift)
    pbar = (p0 + p1) / 2
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    num = (za * np.sqrt(2 * pbar * (1 - pbar)) + zb * np.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2
    return int(np.ceil(num / (p1 - p0) ** 2))
