"""T01：_utils.py 共享工具单元测试。

覆盖 §3.1 全部函数 + _UnpackableDict，并对 _sandwich_se / _hajek_iptw_se
用 DGP-1 做 Monte Carlo 覆盖率与偏差校验。
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import norm

from medcausal._utils import (
    _UnpackableDict,
    _adjust_pvalues,
    _as_float_array,
    _bootstrap,
    _check_binary,
    _check_balance,
    _check_lengths_equal,
    _check_ps,
    _ci_bounds,
    _clip_ps,
    _cross_fit_predict,
    _ess,
    _hajek_iptw_se,
    _percentile_ci,
    _predict_value,
    _safe_divide,
    _sandwich_se,
    _stabilize_iptw,
    _trim_weights,
    _weighted_smd,
    _z_to_p,
)
from _simdata import make_dgp1


# ============================================================================
# 校验
# ============================================================================

def test_as_float_array_basic():
    arr = _as_float_array([1, 2, 3], name="x")
    assert arr.dtype == float
    assert arr.shape == (3,)


def test_as_float_array_scalar_at_least_1d():
    assert _as_float_array(5.0).shape == (1,)


def test_as_float_array_empty_raises():
    with pytest.raises(ValueError, match="空"):
        _as_float_array([], name="x")


def test_as_float_array_nan_raises():
    with pytest.raises(ValueError, match="NaN|无穷"):
        _as_float_array([1.0, np.nan], name="x")


def test_as_float_array_non_numeric_raises():
    with pytest.raises(ValueError, match="无法转换"):
        _as_float_array(["abc"], name="x")


def test_check_lengths_equal_ok():
    _check_lengths_equal({"a": np.zeros(5), "b": np.ones(5)})


def test_check_lengths_equal_fail():
    with pytest.raises(ValueError, match="长度不一致"):
        _check_lengths_equal({"a": np.zeros(5), "b": np.ones(6)})


def test_check_binary_ok():
    out = _check_binary([0, 1, 1, 0], name="t")
    assert np.allclose(out, [0, 1, 1, 0])


def test_check_binary_fail():
    with pytest.raises(ValueError, match="二元"):
        _check_binary([0, 2], name="t")


# ============================================================================
# 数值稳定性
# ============================================================================

def test_clip_ps_range():
    ps = _clip_ps(np.array([-0.1, 0.5, 1.5]))
    assert ps.min() >= 1e-3
    assert ps.max() <= 1 - 1e-3


def test_check_ps_clips():
    ps = _check_ps(np.array([0.0, 1.0]))
    assert ps.min() >= 1e-3 and ps.max() <= 1 - 1e-3


def test_trim_weights():
    w = np.array([1.0, 2.0, 10.0, 100.0])
    wt, n_trim, mask = _trim_weights(w, trim_quantile=0.5)
    assert wt.max() <= np.quantile(w, 0.5) + 1e-12
    assert n_trim == int(mask.sum())
    assert n_trim >= 1


def test_trim_weights_none():
    w = np.array([1.0, 2.0, 3.0])
    wt, n_trim, mask = _trim_weights(w, trim_quantile=None)
    assert np.allclose(wt, w)
    assert n_trim == 0


def test_ess_manual():
    w = np.array([1.0, 2.0, 3.0, 4.0])
    assert _ess(w) == pytest.approx(np.sum(w) ** 2 / np.sum(w ** 2))


def test_safe_divide():
    num = np.array([1.0, 2.0])
    den = np.array([0.0, 4.0])
    out = _safe_divide(num, den, fill=9.0)
    assert out[0] == 9.0
    assert out[1] == pytest.approx(0.5)


def test_stabilize_iptw_att():
    treatment = np.array([1, 0, 1, 0], dtype=float)
    ps = np.array([0.5, 0.25, 0.75, 0.2])
    w = _stabilize_iptw(treatment, ps, target="ATT")
    assert w[0] == 1.0 and w[2] == 1.0
    assert w[1] == pytest.approx(0.25 / 0.75)
    assert w[3] == pytest.approx(0.2 / 0.8)


def test_stabilize_iptw_ate_mean():
    rng = np.random.default_rng(0)
    ps = np.clip(rng.uniform(0.1, 0.9, 1000), 1e-3, 1 - 1e-3)
    treatment = (rng.random(1000) < ps).astype(float)
    w = _stabilize_iptw(treatment, ps, target="ATE")
    assert np.mean(w) == pytest.approx(1.0, abs=0.05)


# ============================================================================
# 稳健方差
# ============================================================================

def test_sandwich_se_matches_statsmodels():
    import statsmodels.api as sm

    rng = np.random.default_rng(123)
    n, p = 500, 4
    X = rng.normal(0, 1, (n, p))
    Xd = np.column_stack([np.ones(n), X])
    beta = np.array([0.5, 1.0, -0.5, 0.3, 0.2])
    y = Xd @ beta + rng.normal(0, 1, n)
    w = rng.uniform(0.5, 2.0, n)
    res = sm.WLS(y, Xd, weights=w).fit(cov_type="HC0")
    se_hand = _sandwich_se(Xd, w, np.asarray(res.resid), cov_type="HC0")
    assert np.allclose(se_hand, np.asarray(res.bse), rtol=0.05, atol=1e-6)


def test_hajek_iptw_se_coverage_and_differs_from_naive():
    """DGP-1 上 95%CI 覆盖率 90%~98%，且与旧 np.var(w*y)/n 显著不同。"""
    from medcausal.propensity import propensity_score

    n = 1000
    n_reps = 200
    coverage = 0
    differs = 0
    for seed in range(n_reps):
        d = make_dgp1(n=n, seed=seed)
        y, t, X = d["y"], d["treatment"], d["X"]
        ps = propensity_score(X, t)
        ps = np.clip(ps, 1e-3, 1 - 1e-3)
        w = t / ps + (1 - t) / (1 - ps)
        # Hájek 点估计
        mu1 = np.sum(w * t * y) / np.sum(w * t)
        mu0 = np.sum(w * (1 - t) * y) / np.sum(w * (1 - t))
        effect = mu1 - mu0
        se = _hajek_iptw_se(y, t, w)
        lo, hi = _ci_bounds(effect, se)
        if lo <= 2.0 <= hi:
            coverage += 1
        naive_se = np.sqrt(np.var(w * y) / n)
        if not np.isclose(se, naive_se, rtol=0.01):
            differs += 1
    cov_rate = coverage / n_reps
    assert 0.90 <= cov_rate <= 0.98, f"覆盖率 {cov_rate} 超出 [0.90, 0.98]"
    assert differs > 0, "Hájek SE 应与旧 naive 方差显著不同"


# ============================================================================
# 显著性
# ============================================================================

def test_z_to_p():
    assert _z_to_p(1.96) == pytest.approx(0.05, abs=0.001)
    assert _z_to_p(100) >= 1e-300


def test_ci_bounds():
    lo, hi = _ci_bounds(1.0, 0.5)
    z = norm.ppf(0.975)
    assert lo == pytest.approx(1.0 - z * 0.5)
    assert hi == pytest.approx(1.0 + z * 0.5)


# ============================================================================
# 平衡性
# ============================================================================

def test_weighted_smd_unweighted_matches_legacy():
    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, (500, 3))
    t = (rng.random(500) < 0.5).astype(float)
    got = _weighted_smd(X, t)
    legacy = []
    for j in range(X.shape[1]):
        x1 = X[t == 1, j]
        x0 = X[t == 0, j]
        s = (np.mean(x1) - np.mean(x0)) / np.sqrt((np.var(x1) + np.var(x0)) / 2 + 1e-8)
        legacy.append(abs(s))
    assert np.allclose(got, legacy)


def test_weighted_smd_binary():
    X = np.array([[0], [1], [0], [1], [0], [1]], dtype=float)
    t = np.array([1, 1, 1, 0, 0, 0], dtype=float)
    smd = _weighted_smd(X, t, binary_vars=[True])
    assert smd[0] == pytest.approx(abs(2 / 3 - 1 / 3))


def test_check_balance():
    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, (500, 2))
    t = (rng.random(500) < 0.5).astype(float)
    res = _check_balance(X, t, core_mask=[True, False])
    assert set(res.keys()) == {"smd_unweighted", "smd_weighted", "balanced", "failed_vars"}
    assert isinstance(res["balanced"], bool)


# ============================================================================
# bootstrap
# ============================================================================

def test_bootstrap_and_percentile_ci():
    rng = np.random.default_rng(7)
    y = rng.normal(5, 2, 300)
    boot = _bootstrap(lambda a: float(np.mean(a)), y, n_bootstrap=500, random_state=42)
    assert boot.shape == (500,)
    lo, hi = _percentile_ci(boot)
    assert lo < np.mean(y) < hi


# ============================================================================
# 交叉拟合
# ============================================================================

def test_predict_value_classifier_and_regressor():
    from sklearn.linear_model import LinearRegression, LogisticRegression

    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, (200, 2))
    yb = (X[:, 0] > 0).astype(int)
    clf = LogisticRegression().fit(X, yb)
    p = _predict_value(clf, X)
    assert p.shape == (200,) and np.all((p >= 0) & (p <= 1))

    yr = X[:, 0] * 2 + rng.normal(0, 1, 200)
    reg = LinearRegression().fit(X, yr)
    assert _predict_value(reg, X).shape == (200,)


def test_cross_fit_predict_length():
    from sklearn.linear_model import LinearRegression

    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, (250, 3))
    y = X[:, 0] + rng.normal(0, 1, 250)
    oof = _cross_fit_predict(LinearRegression(), X, y, n_splits=5, random_state=42)
    assert oof.shape == (250,)


# ============================================================================
# 多重比较
# ============================================================================

def test_adjust_pvalues():
    p = np.array([0.001, 0.01, 0.05])
    bonf = _adjust_pvalues(p, "bonferroni")
    assert np.allclose(bonf, p * 3)
    holm = _adjust_pvalues(p, "holm")
    assert holm[0] == pytest.approx(0.003)
    assert np.allclose(_adjust_pvalues(p, "none"), p)


def test_adjust_pvalues_invalid():
    with pytest.raises(ValueError, match="未知"):
        _adjust_pvalues([0.1], method="foo")


# ============================================================================
# _UnpackableDict
# ============================================================================

def test_unpackable_dict_tuple_unpack():
    d = _UnpackableDict({"beta": 1.0, "se": 2.0}, unpack_order=["beta", "se"])
    beta, se = d
    assert beta == 1.0 and se == 2.0
    assert d["se"] == 2.0


def test_unpackable_dict_default_order():
    d = _UnpackableDict(beta=3.0, se=4.0)
    beta, se = d
    assert beta == 3.0 and se == 4.0


def test_unpackable_dict_len_and_list_semantics():
    d = _UnpackableDict({"beta": 1.0, "se": 2.0}, unpack_order=["beta", "se"])
    assert len(d) == 2  # len() 返回键数
    assert list(d) == [1.0, 2.0]  # 迭代只产出值（非键）
    assert list(d.keys()) == ["beta", "se"]
    assert d["se"] == 2.0
