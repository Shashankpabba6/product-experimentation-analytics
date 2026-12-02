import numpy as np
import pytest
from scipy import stats as sps

from analysis import stats as st


def test_welch_matches_scipy():
    rng = np.random.default_rng(0)
    a, b = rng.normal(10, 3, 500), rng.normal(10.5, 4, 700)
    e = st.welch("m", a, b)
    ref = sps.ttest_ind(b, a, equal_var=False)
    assert e.p_value == pytest.approx(ref.pvalue, rel=1e-9)
    assert e.ci_low < e.abs_diff < e.ci_high


def test_two_proportions_known_values():
    e = st.two_proportions("conv", 100, 1000, 130, 1000)
    assert e.abs_diff == pytest.approx(0.03)
    assert 0.03 < e.p_value < 0.05  # z ~ 2.10


def test_srm_flags_bad_split():
    assert not st.srm_check(5000, 5050)["srm_detected"]
    assert st.srm_check(5000, 5400)["srm_detected"]


def test_cuped_reduces_variance_and_keeps_mean_difference():
    rng = np.random.default_rng(1)
    n = 4000
    x = rng.gamma(3, 5, 2 * n)
    treat = np.r_[np.zeros(n), np.ones(n)]
    y = 0.8 * x + rng.normal(0, 4, 2 * n) + 1.0 * treat
    y_adj, theta, red = st.cuped_adjust(y, x)
    assert theta == pytest.approx(0.8, abs=0.05)
    assert red > 0.5
    raw = st.welch("y", y[:n], y[n:])
    adj = st.welch("y", y_adj[:n], y_adj[n:])
    # unbiased: both estimate ~1.0, but CUPED interval is much tighter
    assert adj.abs_diff == pytest.approx(1.0, abs=0.3)
    assert (adj.ci_high - adj.ci_low) < 0.75 * (raw.ci_high - raw.ci_low)


def test_cuped_false_positive_rate_is_nominal():
    """A/A simulation: with no true effect, CUPED should reject ~5% of the time."""
    rng = np.random.default_rng(2)
    rejections = 0
    trials = 300
    for _ in range(trials):
        x = rng.poisson(20, 1000).astype(float)
        y = 0.7 * x + rng.normal(0, 5, 1000)
        y_adj, *_ = st.cuped_adjust(y, x)
        rejections += st.welch("y", y_adj[:500], y_adj[500:]).p_value < 0.05
    assert 0.02 < rejections / trials < 0.09


def test_holm():
    adj = st.holm([0.01, 0.04, 0.03, 0.5])
    assert adj == pytest.approx([0.04, 0.09, 0.09, 0.5])
    assert all(a >= p for a, p in zip(adj, [0.01, 0.04, 0.03, 0.5]))


def test_bootstrap_close_to_welch():
    rng = np.random.default_rng(3)
    a, b = rng.exponential(10, 2000), rng.exponential(11, 2000)
    lo, hi = st.bootstrap_diff(a, b)
    e = st.welch("m", a, b)
    assert lo == pytest.approx(e.ci_low, abs=0.25)
    assert hi == pytest.approx(e.ci_high, abs=0.25)


def test_power_helpers():
    # classic textbook case: 10% -> 12%, ~3,840 per arm
    assert 3700 < st.sample_size_proportion(0.10, 0.20) < 4000
    assert st.mde_mean(10, 1000) == pytest.approx(1.2529, rel=1e-3)
