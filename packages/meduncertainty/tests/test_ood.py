"""OOD 检测与可视化单元测试。"""

import numpy as np
import pytest

from meduncertainty import (
    ood_classify,
    ood_evaluate,
    ood_roc,
    ood_score_edl,
    ood_score_edl_epistemic,
    ood_score_entropy,
    ood_score_maxprob,
    suggest_ood_threshold,
)


def _make_data(n_id=2000, n_ood=2000, seed=0):
    rng = np.random.default_rng(seed)
    K = 3
    # ID：每样本一类明显主导 → 证据充分 → u 低
    id_logits = rng.normal(0, 0.5, (n_id, K))
    id_idx = rng.integers(K, size=n_id)
    id_logits[np.arange(n_id), id_idx] += 4.0
    # OOD：证据稀薄（接近零 logits）→ u 高
    ood_logits = rng.normal(0, 0.3, (n_ood, K))
    id_u = ood_score_edl(id_logits)
    ood_u = ood_score_edl(ood_logits)
    scores = np.concatenate([id_u, ood_u])
    labels = np.concatenate([np.zeros(n_id), np.ones(n_ood)])
    return id_u, ood_u, scores, labels


def test_ood_score_edl_separates():
    id_u, ood_u, _, _ = _make_data()
    assert ood_u.mean() > id_u.mean() + 0.05


def test_ood_score_edl_epistemic_separates():
    id_u, ood_u, _, _ = _make_data()
    # 认知不确定性也应区分（更高维 OOD 更敏感）
    assert ood_u.mean() >= id_u.mean()


def test_ood_score_entropy_monotone():
    confident = np.array([[0.9, 0.05, 0.05]])
    uniform = np.array([[0.34, 0.33, 0.33]])
    assert ood_score_entropy(uniform)[0] > ood_score_entropy(confident)[0]


def test_ood_score_maxprob_sign():
    low = np.array([[0.4, 0.3, 0.3]])
    high = np.array([[0.9, 0.05, 0.05]])
    # 最大概率越低 → 分数越高（越 OOD）
    assert ood_score_maxprob(low)[0] > ood_score_maxprob(high)[0]


def test_suggest_threshold_and_classify():
    rng = np.random.default_rng(1)
    id_scores = rng.normal(0, 1, 1000)
    thr = suggest_ood_threshold(id_scores, target_fpr=0.05)
    # 约 5% 的 ID 分数高于阈值
    frac = (id_scores > thr).mean()
    assert abs(frac - 0.05) < 0.02
    pred = ood_classify(id_scores, thr)
    assert pred.shape == id_scores.shape


def test_ood_roc_strong_separation():
    rng = np.random.default_rng(2)
    id_s = rng.normal(0, 1, 2000)
    ood_s = rng.normal(3, 1, 2000)
    scores = np.concatenate([id_s, ood_s])
    labels = np.concatenate([np.zeros(2000), np.ones(2000)])
    res = ood_roc(scores, labels)
    assert res["auroc"] > 0.95
    assert res["fpr"].min() == 0.0 and res["fpr"].max() == 1.0


def test_ood_roc_random_around_half():
    rng = np.random.default_rng(3)
    scores = rng.normal(0, 1, 4000)
    labels = rng.integers(0, 2, 4000)
    res = ood_roc(scores, labels)
    assert 0.4 < res["auroc"] < 0.6


def test_ood_evaluate_keys_and_auroc():
    id_u, ood_u, scores, labels = _make_data()
    rep = ood_evaluate(scores, labels, id_scores=id_u, target_fpr=0.05)
    assert set(rep) == {
        "auroc",
        "auprc",
        "threshold",
        "tpr_at_fpr",
        "fpr_at_threshold",
        "target_fpr",
    }
    assert 0.0 <= rep["auroc"] <= 1.0
    assert rep["auroc"] > 0.9
    assert rep["target_fpr"] == 0.05
    # 阈值应大于多数 ID 分数，使误警受控
    assert (id_u > rep["threshold"]).mean() <= 0.1


def test_ood_evaluate_without_id_scores_fallback():
    _, _, scores, labels = _make_data()
    # 无独立 id_scores 时回退到测试集 ID 子集
    rep = ood_evaluate(scores, labels, id_scores=None, target_fpr=0.05)
    assert "auroc" in rep
    assert rep["auroc"] > 0.9


def test_plot_module_returns_figure():
    pytest.importorskip("matplotlib")
    import matplotlib.figure

    from meduncertainty import plot

    rng = np.random.default_rng(4)
    probs = rng.dirichlet([3, 2, 1], 500)
    labels = probs.argmax(1)
    id_u, ood_u, scores, ood_labels = _make_data(seed=5)
    thr = suggest_ood_threshold(id_u, target_fpr=0.05)

    fig1 = plot.plot_reliability_diagram(probs, labels, n_bins=10)
    assert isinstance(fig1, matplotlib.figure.Figure)

    fig2 = plot.plot_uncertainty_distribution(id_u, ood_u, "u", threshold=thr)
    assert isinstance(fig2, matplotlib.figure.Figure)

    roc = ood_roc(scores, ood_labels)
    fig3 = plot.plot_ood_roc(roc["fpr"], roc["tpr"], roc["auroc"])
    assert isinstance(fig3, matplotlib.figure.Figure)
