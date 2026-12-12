"""自适应（局部）保形回归单元测试。"""

import numpy as np
import pytest

from meduncertainty import (
    conformal_regression,
    conformal_regression_adaptive,
    regression_coverage,
    average_interval_width,
    residual_scale_knn,
)


def _hetero(n=2400, seed=0):
    """异方差回归数据：噪声尺度随 x 单调增大。"""
    rng = np.random.default_rng(seed)
    x = rng.uniform(-3, 3, n)
    scale = 0.1 + 0.6 * ((x + 3) / 6)  # 0.1 ~ 0.7
    mean = np.sin(x) + 0.3 * x
    y = mean + scale * rng.standard_normal(n)
    return x, mean, y, scale


def _split(x, mean, y, scale, n_cal=1500):
    cal_x, test_x = x[:n_cal], x[n_cal:]
    cal_m, test_m = mean[:n_cal], mean[n_cal:]
    cal_y, test_y = y[:n_cal], y[n_cal:]
    test_scale = scale[n_cal:]
    return cal_x, test_x, cal_m, test_m, cal_y, test_y, test_scale


def test_residual_scale_knn_shapes():
    rng = np.random.default_rng(0)
    cal_x = rng.normal(0, 1, (500, 3))
    cal_resid = rng.normal(0, 1, 500)
    test_x = rng.normal(0, 1, (100, 3))
    cal_scale, test_scale = residual_scale_knn(cal_x, cal_resid, test_x, n_neighbors=20)
    assert cal_scale.shape == (500,)
    assert test_scale.shape == (100,)
    assert np.all(cal_scale > 0) and np.all(test_scale > 0)


def test_residual_scale_knn_correlates_with_noise():
    x, mean, y, scale = _hetero()
    cal_x, test_x, cal_m, test_m, cal_y, test_y, test_scale = _split(x, mean, y, scale)
    cal_resid = cal_y - cal_m
    _, test_scale_hat = residual_scale_knn(cal_x, cal_resid, test_x, n_neighbors=30)
    # 估计尺度应与真实噪声尺度正相关（皮尔逊 > 0.7）
    r = np.corrcoef(test_scale_hat, test_scale)[0, 1]
    assert r > 0.7


def test_adaptive_conformal_coverage_guarantee():
    x, mean, y, scale = _hetero()
    cal_x, test_x, cal_m, test_m, cal_y, test_y, _ = _split(x, mean, y, scale)
    cal_resid = cal_y - cal_m
    cal_scale, test_scale = residual_scale_knn(cal_x, cal_resid, test_x, n_neighbors=30)
    intervals = conformal_regression_adaptive(
        cal_m, cal_y, test_m, cal_scale, test_scale, alpha=0.1
    )
    cov = regression_coverage(intervals, test_y)
    # 大样本下经验覆盖率应 ≥ 1-α（留 3% 容差）
    assert cov >= 1 - 0.1 - 0.03


def test_adaptive_conformal_width_varies_and_narrower_than_fixed():
    x, mean, y, scale = _hetero()
    cal_x, test_x, cal_m, test_m, cal_y, test_y, test_scale = _split(x, mean, y, scale)
    cal_resid = cal_y - cal_m
    cal_scale, test_scale = residual_scale_knn(cal_x, cal_resid, test_x, n_neighbors=30)

    adapt = conformal_regression_adaptive(cal_m, cal_y, test_m, cal_scale, test_scale, alpha=0.1)
    fixed = conformal_regression(cal_m, cal_y, test_m, alpha=0.1)

    adapt_w = adapt[:, 1] - adapt[:, 0]
    fixed_w = fixed[:, 1] - fixed[:, 0]

    # 自适应区间宽度有明显方差（区分度）——这正是 uncertainty_from_interval_width 需要的
    assert adapt_w.std() / adapt_w.mean() > 0.3
    # 平均宽度比固定区间更窄（效率增益），且二者覆盖都达标
    assert adapt_w.mean() < fixed_w.mean()
    assert regression_coverage(adapt, test_y) >= 0.87
    assert regression_coverage(fixed, test_y) >= 0.87

    # 高噪声区域宽度 > 低噪声区域宽度
    hi = test_scale >= np.median(test_scale)
    assert adapt_w[hi].mean() > adapt_w[~hi].mean()


def test_adaptive_conformal_length_mismatch():
    with pytest.raises(ValueError):
        conformal_regression_adaptive(
            np.zeros(10), np.zeros(9), np.zeros(5),
            np.zeros(10), np.zeros(5), alpha=0.1,
        )


def test_adaptive_conformal_homoscedastic_degenerates_to_constant():
    """同方差时自适应区间退化为近似恒定宽度（与固定区间接近）。"""
    rng = np.random.default_rng(1)
    n_cal, n_test = 1200, 600
    cal_x = rng.normal(0, 1, (n_cal, 1))
    test_x = rng.normal(0, 1, (n_test, 1))
    cal_m = rng.normal(0, 1, n_cal)
    test_m = rng.normal(0, 1, n_test)
    cal_y = cal_m + rng.normal(0, 0.3, n_cal)
    test_y = test_m + rng.normal(0, 0.3, n_test)
    cal_resid = cal_y - cal_m
    cal_scale, test_scale = residual_scale_knn(cal_x, cal_resid, test_x, n_neighbors=30)
    adapt = conformal_regression_adaptive(cal_m, cal_y, test_m, cal_scale, test_scale, alpha=0.1)
    adapt_w = adapt[:, 1] - adapt[:, 0]
    assert adapt_w.std() / adapt_w.mean() < 0.2  # 宽度近乎恒定（相对方差小）
