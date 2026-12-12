"""OOD 分数融合与验收报告单元测试。"""

import os

import numpy as np
import pytest

from meduncertainty import (
    acceptance_report,
    combine_ood_scores,
    ood_score_edl,
    ood_score_entropy,
    save_report_pdf,
)


def _make_data(n_id=1500, n_ood=1500, seed=0):
    rng = np.random.default_rng(seed)
    K = 3
    id_logits = rng.normal(0, 0.5, (n_id, K))
    id_idx = rng.integers(K, size=n_id)
    id_logits[np.arange(n_id), id_idx] += 4.0
    ood_logits = rng.normal(0, 0.3, (n_ood, K))
    id_u = ood_score_edl(id_logits)
    ood_u = ood_score_edl(ood_logits)
    scores = np.concatenate([id_u, ood_u])
    labels = np.concatenate([np.zeros(n_id), np.ones(n_ood)])
    return id_u, ood_u, scores, labels, K


def test_combine_ood_scores_shapes_and_methods():
    id_u, ood_u, scores, labels, K = _make_data()
    rng = np.random.default_rng(7)
    probs = rng.dirichlet([3, 2, 1], len(scores))
    e = ood_score_entropy(probs)
    for method in ("zscore", "rank", "max"):
        fused = combine_ood_scores([scores, e], method=method)
        assert fused.shape == scores.shape


def test_combine_ood_scores_dilution_is_bounded():
    """融合会稀释强信号（不保证提升），但下降受控、仍优于随机。"""
    id_u, ood_u, scores, labels, K = _make_data()
    rng = np.random.default_rng(7)
    probs = rng.dirichlet([3, 2, 1], len(scores))
    e = ood_score_entropy(probs)
    from meduncertainty.ood import ood_evaluate

    a_s = ood_evaluate(scores, labels, id_scores=scores[: len(id_u)])["auroc"]
    a_e = ood_evaluate(e, labels, id_scores=e[: len(id_u)])["auroc"]
    for method in ("zscore", "rank"):
        fused = combine_ood_scores([scores, e], method=method)
        a_f = ood_evaluate(fused, labels, id_scores=fused[: len(id_u)])["auroc"]
        assert a_f >= min(a_s, a_e) - 0.15
        assert a_f >= 0.5


def test_combine_ood_scores_two_strong_signals_stay_strong():
    """两个都强分离的分数融合后仍保持高区分度（融合价值所在）。"""
    from meduncertainty.ood import ood_evaluate, ood_score_edl_epistemic

    id_u, ood_u, scores, labels, K = _make_data(seed=5)
    rng = np.random.default_rng(6)
    n_id, n_ood = 1500, 1500
    id_logits = rng.normal(0, 0.5, (n_id, K))
    id_logits[np.arange(n_id), rng.integers(K, size=n_id)] += 4.0
    ood_logits = rng.normal(0, 0.3, (n_ood, K))
    epi = np.concatenate(
        [ood_score_edl_epistemic(id_logits), ood_score_edl_epistemic(ood_logits)]
    )
    fused = combine_ood_scores([scores, epi], method="zscore")
    assert ood_evaluate(fused, labels, id_scores=fused[:n_id])["auroc"] > 0.9


def test_combine_ood_scores_weights_length_check():
    a = np.array([0.1, 0.2, 0.3])
    b = np.array([0.4, 0.5, 0.6])
    with pytest.raises(ValueError):
        combine_ood_scores([a, b], weights=[1.0])  # 长度不匹配


def test_combine_ood_scores_max_is_upper_bound():
    a = np.array([0.1, 0.9, 0.3])
    b = np.array([0.5, 0.2, 0.8])
    fused = combine_ood_scores([a, b], method="max")
    assert np.allclose(fused, np.maximum(a, b))


def test_acceptance_report_keys():
    id_u, ood_u, scores, labels, K = _make_data(seed=11)
    rng = np.random.default_rng(12)
    probs = rng.dirichlet([3, 2, 1], len(labels))
    rep = acceptance_report(
        probs, labels, probs_cal=probs, id_scores=id_u, ood_scores=scores, ood_labels=labels
    )
    assert "ece" in rep and "brier" in rep and "ood_auroc" in rep
    assert 0.0 <= rep["ood_auroc"] <= 1.0


def test_save_report_pdf(tmp_path):
    pytest.importorskip("matplotlib")
    import matplotlib

    matplotlib.use("Agg")
    id_u, ood_u, scores, labels, K = _make_data(seed=21)
    rng = np.random.default_rng(22)
    probs = rng.dirichlet([3, 2, 1], len(labels))
    path = os.path.join(tmp_path, "acceptance.pdf")
    rep = save_report_pdf(
        path,
        probs,
        labels,
        probs_cal=probs,
        id_scores=id_u,
        ood_scores=scores,
        ood_labels=labels,
    )
    assert os.path.exists(path)
    assert os.path.getsize(path) > 0
    assert "ood_auroc" in rep
