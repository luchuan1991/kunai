"""临床转诊决策（风险-覆盖 / selective prediction）单元测试。"""

import numpy as np
import pytest

from meduncertainty import (
    apply_referral,
    evaluate_referral,
    recommend_referral,
    recommend_referral_from_scores,
    selective_risk_coverage,
)


def _signal_data(n=400, seed=0):
    """构造不确定性强相关于错误的分类数据（前半数正确且低不确定）。"""
    rng = np.random.default_rng(seed)
    K = 3
    y = rng.integers(K, size=n)
    correct = np.zeros(n, dtype=bool)
    correct[: n // 2] = True  # 前一半正确，后一半错误
    pred = np.where(correct, y, (y + 1) % K)
    probs = np.zeros((n, K))
    for i in range(n):
        probs[i, pred[i]] = 1.0  # 强制 argmax == pred
    u = np.empty(n)
    u[correct] = rng.uniform(0, 1, n // 2)        # 正确样本：低不确定
    u[~correct] = rng.uniform(100, 101, n - n // 2)  # 错误样本：高不确定
    return probs, y, u


def test_length_mismatch_raises():
    probs = np.zeros((10, 2))
    labels = np.zeros(10, dtype=int)
    u = np.zeros(9)
    with pytest.raises(ValueError):
        selective_risk_coverage(probs, labels, u)
    with pytest.raises(ValueError):
        recommend_referral(probs, labels, u, max_risk=0.05)


def test_selective_risk_coverage_bounds():
    probs, y, u = _signal_data()
    rc = selective_risk_coverage(probs, y, u)
    cov = rc["coverage"]
    risk = rc["risk"]
    assert cov[0] == 0.0 and cov[-1] == 1.0
    assert np.all(risk >= 0.0) and np.all(risk <= 1.0)
    # coverage=0.5 时全部为正确样本 → 风险 0
    assert risk[len(y) // 2] == 0.0
    # coverage=1.0 时风险 = 整体错误率（半数错误）
    n = len(y)
    assert abs(risk[-1] - 0.5) < 1e-9
    assert np.allclose(rc["selective_accuracy"], 1.0 - risk)


def test_selective_accuracy_separates_errors():
    """有信号时选择性准确率显著优于整体；无信号时无明显提升。"""
    probs, y, u = _signal_data()
    rc = selective_risk_coverage(probs, y, u)
    n = len(y)
    # 强信号：coverage 0.5 时选择性准确率应为 1
    assert rc["selective_accuracy"][n // 2] >= 0.95

    # 无信号：不确定性与错误无关
    rng = np.random.default_rng(3)
    u_rand = rng.random(n)
    rc_rand = selective_risk_coverage(probs, y, u_rand)
    # 随机抽样下，coverage 0.5 子集错误率应接近整体错误率 0.5
    assert rc_rand["selective_accuracy"][n // 2] <= 0.6


def test_recommend_referral_respects_max_risk():
    probs, y, u = _signal_data()
    rec = recommend_referral(probs, y, u, max_risk=0.05)
    # 满足风险容忍且覆盖 (0,1]
    assert rec["coverage"] > 0.0 and rec["coverage"] <= 1.0
    assert rec["selective_accuracy"] >= 1.0 - rec["max_risk"] - 0.01
    # 评估值应与推荐一致
    ev = evaluate_referral(probs, y, u, rec["threshold"])
    assert abs(ev["coverage"] - rec["coverage"]) < 1e-9
    assert abs(ev["selective_accuracy"] - rec["selective_accuracy"]) < 1e-6


def test_recommend_referral_all_refer():
    """最低不确定性样本即错误且 max_risk=0 → 全部转诊。"""
    probs = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 0.0]])
    labels = np.array([1, 1, 0])  # idx0,2 错误；idx1 正确
    u = np.array([0.1, 5.0, 3.0])  # 最低 u 在 idx0（错误）
    rec = recommend_referral(probs, labels, u, max_risk=0.0)
    assert rec["coverage"] == 0.0
    assert rec["refer_rate"] == 1.0


def test_recommend_referral_bad_max_risk():
    probs, y, u = _signal_data()
    with pytest.raises(ValueError):
        recommend_referral(probs, y, u, max_risk=1.5)


def test_evaluate_referral_metrics():
    probs = np.array(
        [[1.0, 0.0], [0.0, 1.0], [1.0, 0.0], [0.0, 1.0]]
    )
    labels = np.array([0, 1, 1, 1])  # idx0,1 正确；idx2,3 错误
    u = np.array([0.1, 0.2, 0.9, 0.8])
    ev = evaluate_referral(probs, labels, u, threshold=0.5)
    assert abs(ev["coverage"] - 0.5) < 1e-9
    assert abs(ev["refer_rate"] - 0.5) < 1e-9
    assert abs(ev["full_accuracy"] - 0.75) < 1e-9  # 4 例中 3 例正确
    assert abs(ev["selective_accuracy"] - 1.0) < 1e-9  # 自动子集全对
    assert ev["unsafe_auto_rate"] == 0.0  # 自动判读中无错误


def test_apply_referral_actions():
    probs = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 0.0], [0.0, 1.0]])
    labels = np.array([0, 1, 1, 1])
    u = np.array([0.1, 0.2, 0.9, 0.8])
    actions, preds = apply_referral(probs, u, threshold=0.5)
    assert actions.shape == (4,)
    assert set(np.unique(actions)) <= {"auto", "refer"}
    assert list(actions) == ["auto", "auto", "refer", "refer"]
    assert list(preds) == [0, 1, 0, 1]


def test_recommend_referral_from_scores():
    """融合多路不确定性信号后驱动转诊：融合分数与错误正相关、方案满足 max_risk。"""
    n = 400
    K = 3
    rng = np.random.default_rng(0)
    y = rng.integers(K, size=n)
    correct = np.zeros(n, dtype=bool)
    correct[: n // 2] = True
    pred = np.where(correct, y, (y + 1) % K)
    probs = np.zeros((n, K))
    for i in range(n):
        probs[i, pred[i]] = 1.0
    # 两路同向不确定性：正确样本低、错误样本高
    u1 = np.where(correct, rng.uniform(0, 1, n), rng.uniform(100, 101, n))
    u2 = np.where(correct, rng.uniform(0, 1, n), rng.uniform(100, 101, n))

    rec = recommend_referral_from_scores(
        probs, y, [u1, u2], method="zscore", max_risk=0.05
    )
    assert "fused_scores" in rec and "threshold" in rec
    assert rec["coverage"] > 0.0 and rec["coverage"] <= 1.0
    assert rec["selective_accuracy"] >= 1.0 - rec["max_risk"] - 0.01
    fused = np.asarray(rec["fused_scores"])
    assert fused[~correct].mean() > fused[correct].mean()  # 错误样本融合分数更高
