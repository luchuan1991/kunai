"""回归转诊（selective prediction for regression）单元测试。"""

import numpy as np
import pytest

from meduncertainty import (
    apply_referral_regression,
    evaluate_referral_regression,
    recommend_referral_regression,
    selective_risk_coverage_regression,
    uncertainty_from_interval_width,
)


def _reg_signal(n=400, seed=0):
    """不确定性强相关于 |误差| 的回归数据。"""
    rng = np.random.default_rng(seed)
    y = rng.normal(0, 1, n)
    err = rng.normal(0, 1, n)
    pred = y + err
    u = np.abs(err)  # 强信号：不确定性与误差正相关
    return pred, y, u


def test_regression_length_mismatch_raises():
    pred = np.zeros(10)
    y = np.zeros(10)
    u = np.zeros(9)
    with pytest.raises(ValueError):
        selective_risk_coverage_regression(pred, y, u)
    with pytest.raises(ValueError):
        recommend_referral_regression(pred, y, u, max_error=1.0)


def test_selective_risk_coverage_regression_bounds():
    pred, y, u = _reg_signal()
    rc = selective_risk_coverage_regression(pred, y, u, metric="mae")
    cov = rc["coverage"]
    risk = rc["risk"]
    assert cov[0] == 0.0 and cov[-1] == 1.0
    assert np.all(risk >= 0.0)
    assert risk[0] == 0.0
    # coverage=1 时 risk = 全体 MAE
    assert abs(risk[-1] - np.mean(np.abs(pred - y))) < 1e-9


def test_regression_metric_consistency():
    pred, y, u = _reg_signal()
    rc_mse = selective_risk_coverage_regression(pred, y, u, metric="mse")
    rc_rmse = selective_risk_coverage_regression(pred, y, u, metric="rmse")
    assert np.allclose(rc_rmse["risk"], np.sqrt(rc_mse["risk"]))
    with pytest.raises(ValueError):
        selective_risk_coverage_regression(pred, y, u, metric="nope")


def test_selective_error_separates_errors_regression():
    pred, y, u = _reg_signal()
    rc = selective_risk_coverage_regression(pred, y, u, metric="mae")
    n = len(y)
    # 强信号：coverage 0.5 时选择性 MAE 应显著低于整体 MAE
    assert rc["risk"][n // 2] < 0.5 * rc["risk"][-1]

    # 无信号：不确定性与误差无关 → 选择性 MAE 接近整体 MAE
    rng = np.random.default_rng(3)
    u_rand = rng.random(n)
    rc_rand = selective_risk_coverage_regression(pred, y, u_rand, metric="mae")
    assert rc_rand["risk"][n // 2] > 0.75 * rc_rand["risk"][-1]


def test_recommend_referral_regression_respects_max_error():
    pred, y, u = _reg_signal()
    rec = recommend_referral_regression(pred, y, u, max_error=0.3, metric="mae")
    assert rec["coverage"] > 0.0 and rec["coverage"] <= 1.0
    assert rec["selective_error"] <= rec["max_error"] + 1e-9
    assert abs(rec["refer_rate"] - (1.0 - rec["coverage"])) < 1e-12
    ev = evaluate_referral_regression(pred, y, u, rec["threshold"], metric="mae")
    assert abs(ev["coverage"] - rec["coverage"]) < 1e-9
    assert abs(ev["selective_error"] - rec["selective_error"]) < 1e-6


def test_recommend_referral_regression_bad_args():
    pred, y, u = _reg_signal()
    with pytest.raises(ValueError):
        recommend_referral_regression(pred, y, u, max_error=-1.0)
    with pytest.raises(ValueError):
        recommend_referral_regression(pred, y, u, max_error=1.0, metric="foo")


def test_evaluate_referral_regression_metrics():
    pred = np.array([0.0, 0.0, 0.0, 0.0])
    y = np.array([0.0, 0.0, 5.0, 5.0])  # idx0,1 误差 0；idx2,3 误差 5
    u = np.array([0.1, 0.2, 0.9, 0.8])
    ev = evaluate_referral_regression(pred, y, u, threshold=0.5, metric="mae")
    assert abs(ev["coverage"] - 0.5) < 1e-9
    assert abs(ev["refer_rate"] - 0.5) < 1e-9
    assert abs(ev["full_error"] - 2.5) < 1e-9
    assert abs(ev["selective_error"] - 0.0) < 1e-9  # 自动子集误差为 0
    assert ev["unsafe_auto_rate"] == 0.0  # 自动判读中无大误差


def test_evaluate_referral_regression_explicit_tolerance():
    pred = np.array([0.0, 0.0, 0.0, 0.0])
    y = np.array([0.0, 0.0, 5.0, 5.0])
    u = np.array([0.9, 0.8, 0.1, 0.2])  # 大误差样本反而被自动判读
    ev = evaluate_referral_regression(
        pred, y, u, threshold=0.5, metric="mae", error_tolerance=2.0
    )
    # auto = idx2,3（误差 5 > 2）→ 危险自动判读
    assert ev["unsafe_auto_rate"] == 0.5
    assert ev["excessive_auto_rate"] == 1.0


def test_apply_referral_regression_actions():
    pred = np.array([1.0, 2.0, 3.0, 4.0])
    u = np.array([0.1, 0.2, 0.9, 0.8])
    actions, preds = apply_referral_regression(pred, u, threshold=0.5)
    assert actions.shape == (4,)
    assert list(actions) == ["auto", "auto", "refer", "refer"]
    assert np.allclose(preds, pred)  # 连续预测透传


def test_uncertainty_from_interval_width():
    intervals = np.array([[0.0, 2.0], [1.0, 4.0], [3.0, 5.0]])
    u = uncertainty_from_interval_width(intervals)
    assert np.allclose(u, [2.0, 3.0, 2.0])
    with pytest.raises(ValueError):
        uncertainty_from_interval_width(np.array([1.0, 2.0, 3.0]))  # 非 (n,2)
