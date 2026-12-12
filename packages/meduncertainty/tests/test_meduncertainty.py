"""meduncertainty 单元测试。

运行：pytest packages/meduncertainty/tests -q
"""

import numpy as np

from meduncertainty import (
    average_interval_width,
    average_set_size,
    brier_score,
    classification_coverage,
    conformal_prediction,
    conformal_prediction_class_conditional,
    conformal_regression,
    edl_loss,
    edl_predict,
    edl_uncertainty_decompose,
    ensemble_uncertainty,
    evaluate_classification_cp,
    evaluate_regression_cp,
    expected_calibration_error,
    mc_dropout_uncertainty,
    reliability_diagram,
    regression_coverage,
    temperature_scaling,
    apply_temperature,
)


# ----------------------------- EDL -----------------------------


def test_edl_predict_shape_and_range():
    rng = np.random.default_rng(0)
    logits = rng.normal(0, 2, (50, 4))
    prob, u = edl_predict(logits)
    assert prob.shape == (50, 4)
    assert u.shape == (50,)
    assert np.allclose(prob.sum(1), 1.0, atol=1e-6)
    assert np.all(u > 0) and np.all(u <= 1.0 + 1e-9)


def test_edl_single_input_returns_float():
    p, u = edl_predict(np.array([3.0, 1.0, 0.5]))
    assert p.ndim == 1 and isinstance(u, float)


def test_edl_decompose_nonneg():
    rng = np.random.default_rng(1)
    logits = rng.normal(0, 3, (40, 5))
    tot, alea, epi = edl_uncertainty_decompose(logits)
    assert np.all(alea >= 0) and np.all(epi >= 0) and np.all(tot > 0)


def test_edl_low_evidence_high_uncertainty():
    _, u_low = edl_predict(np.array([0.0, 0.0, 0.0]))
    _, u_high = edl_predict(np.array([8.0, 0.0, 0.0]))
    assert u_low > u_high


def test_edl_loss_finite_and_wrong_higher():
    rng = np.random.default_rng(2)
    logits = rng.normal(0, 1, (30, 3))
    y = logits.argmax(1)
    l_ok = edl_loss(logits, y)
    l_wrong = edl_loss(logits, (y + 1) % 3)
    assert np.isfinite(l_ok) and np.isfinite(l_wrong)
    assert l_wrong > l_ok


# ------------------------- Conformal (分类) -------------------------


def test_conformal_coverage_marginal():
    rng = np.random.default_rng(3)
    cal = rng.dirichlet([3, 2, 1], 2000)
    cal_y = cal.argmax(1)
    test = rng.dirichlet([3, 2, 1], 2000)
    test_y = test.argmax(1)
    sets = conformal_prediction(cal, cal_y, test, alpha=0.1, as_matrix=True)
    cov = classification_coverage(sets, test_y)
    assert cov >= 0.85  # 1-α=0.9，留 0.05 容差（大样本经验）


def test_conformal_cc_returns_sets():
    rng = np.random.default_rng(4)
    cal = rng.dirichlet([3, 2, 1], 500)
    cal_y = cal.argmax(1)
    test = rng.dirichlet([3, 2, 1], 50)
    sets = conformal_prediction_class_conditional(cal, cal_y, test, alpha=0.1)
    assert len(sets) == 50
    assert all(isinstance(s, set) for s in sets)


def test_conformal_evaluate_report_keys():
    rng = np.random.default_rng(3)
    cal = rng.dirichlet([3, 2, 1], 500)
    cal_y = cal.argmax(1)
    test = rng.dirichlet([3, 2, 1], 100)
    test_y = test.argmax(1)
    sets = conformal_prediction(cal, cal_y, test, alpha=0.1, as_matrix=True)
    rep = evaluate_classification_cp(sets, test_y, alpha=0.1)
    assert set(rep) == {"coverage", "average_set_size", "target_coverage", "marginal_guarantee"}


def test_conformal_coverage_mean_over_trials():
    """split conformal 边际保证的实证：多次试验平均覆盖率应接近 1-α。"""
    rng = np.random.default_rng(11)
    covs = []
    for _ in range(20):
        cal = rng.dirichlet([3, 2, 1], 2000)
        cal_y = cal.argmax(1)
        test = rng.dirichlet([3, 2, 1], 2000)
        test_y = test.argmax(1)
        sets = conformal_prediction(cal, cal_y, test, alpha=0.1, as_matrix=True)
        covs.append(classification_coverage(sets, test_y))
    assert np.mean(covs) >= 0.88  # 期望≈0.9，留容差


# ------------------------- Conformal (回归) -------------------------


def test_conformal_regression_coverage():
    rng = np.random.default_rng(5)
    cal_pred = rng.normal(0, 1, 2000)
    cal_y = cal_pred + rng.normal(0, 0.3, 2000)
    test_pred = rng.normal(0, 1, 2000)
    test_y = test_pred + rng.normal(0, 0.3, 2000)
    intervals = conformal_regression(cal_pred, cal_y, test_pred, alpha=0.1)
    cov = regression_coverage(intervals, test_y)
    assert intervals.shape == (2000, 2)
    assert cov >= 0.85


def test_conformal_regression_evaluate():
    rng = np.random.default_rng(5)
    cal_pred = rng.normal(0, 1, 500)
    cal_y = cal_pred + rng.normal(0, 0.3, 500)
    test_pred = rng.normal(0, 1, 200)
    test_y = test_pred + rng.normal(0, 0.3, 200)
    intervals = conformal_regression(cal_pred, cal_y, test_pred, alpha=0.1)
    rep = evaluate_regression_cp(intervals, test_y, alpha=0.1)
    assert set(rep) == {"coverage", "average_width", "target_coverage"}


# ----------------------------- Calibration -----------------------------


def test_temperature_scaling_reduces_ece():
    rng = np.random.default_rng(6)
    n, K = 3000, 3
    logits = rng.normal(0, 3, (n, K))
    labels = logits.argmax(1)
    T = temperature_scaling(logits, labels)
    raw = apply_temperature(logits, 1.0)
    cal = apply_temperature(logits, T)
    ece_before = expected_calibration_error(raw, labels)
    ece_after = expected_calibration_error(cal, labels)
    assert T > 0
    assert ece_after <= ece_before + 1e-9


def test_brier_score_perfect_and_range():
    probs = np.array([[1.0, 0.0], [0.0, 1.0]])
    labels = np.array([0, 1])
    assert abs(brier_score(probs, labels)) < 1e-9
    assert brier_score(np.full((2, 2), 0.5), labels) > 0


def test_reliability_diagram_counts():
    rng = np.random.default_rng(7)
    probs = rng.dirichlet([3, 2], 500)
    labels = probs.argmax(1)
    centers, accs, counts = reliability_diagram(probs, labels, n_bins=5)
    assert len(centers) == len(accs) == len(counts)
    assert int(counts.sum()) == 500


# ----------------------------- Bayesian -----------------------------


def test_mc_dropout_decompose():
    rng = np.random.default_rng(8)
    samples = rng.dirichlet([5, 3, 2], (40, 100))
    out = mc_dropout_uncertainty(samples)
    assert out["mutual_information"].shape == (100,)
    assert np.all(out["mutual_information"] >= 0)
    assert np.all(out["predictive_entropy"] >= out["mutual_information"] - 1e-9)


def test_ensemble_uncertainty():
    rng = np.random.default_rng(9)
    preds = rng.dirichlet([4, 3], (10, 100))
    out = ensemble_uncertainty(preds)
    assert out["mean_prob"].shape == (100, 2)
    assert np.allclose(out["mean_prob"].sum(1), 1.0, atol=1e-6)


def test_metrics_average_set_size_list():
    pred_sets = [set([0]), set([0, 1]), set([1, 2])]
    assert abs(average_set_size(pred_sets) - 5 / 3) < 1e-9
