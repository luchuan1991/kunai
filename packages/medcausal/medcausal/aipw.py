"""AIPW 增广逆概率加权（双重稳健）估计模块。

对应资产库第四十五章，需求 R-20。

AIPW 同时使用结局模型 μ(X) = E[Y|X,T] 与倾向得分模型 ps(X) = P(T=1|X)，
只要二者之一正确即一致（双重稳健），支持 K 折交叉拟合消除过拟合偏差。

用法：
    from medcausal import aipw_estimate
    res = aipw_estimate(y, treatment, X)
    res["effect"], res["se"], res["ci_low"], res["ci_high"]
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from medcausal._utils import (
    _as_float_array,
    _check_binary,
    _check_lengths_equal,
    _ci_bounds,
    _clip_ps,
    _cross_fit_predict,
    _predict_value,
    _z_to_p,
)


def _cross_fit_counterfactual(model, X, y, treatment, group, n_splits, random_state):
    """K 折交叉拟合：在其它折的 group 子集上训练，预测当前折全部个体的反事实结局。"""
    from sklearn.base import clone
    from sklearn.model_selection import KFold

    n = len(y)
    pred = np.zeros(n, dtype=float)
    kf = KFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    mask = (treatment == group)
    for train_idx, val_idx in kf.split(X):
        sub = mask[train_idx]
        if sub.sum() >= 2:
            m = clone(model).fit(X[train_idx][sub], y[train_idx][sub])
        else:
            m = clone(model).fit(X[train_idx], y[train_idx])
        pred[val_idx] = m.predict(X[val_idx])
    return pred


def aipw_estimate(y, treatment, X, outcome_model=None, ps_model=None,
                  target: str = "ATE", cross_fit: bool = True, n_splits: int = 5,
                  random_state: int = 42) -> dict:
    """AIPW 双重稳健因果效应估计。（R-20）

    参数:
        y: 结局变量 (n,)。
        treatment: 处理指示 (n,)，0/1。
        X: 协变量矩阵 (n, p)。
        outcome_model: 结局回归模型（默认 GradientBoostingRegressor）。
        ps_model: 倾向得分模型（默认 LogisticRegression）。
        target: "ATE" 或 "ATT"。
        cross_fit: 是否 K 折交叉拟合（默认 True）。
        n_splits: 交叉拟合折数。
        random_state: 随机种子。

    返回:
        dict，键：effect / se / ci_low / ci_high / z / p_value。
        ATT 的 SE 用内部 bootstrap（300 次）估计。
    """
    y = _as_float_array(y, name="结局 y")
    treatment = _check_binary(treatment, "处理 treatment")
    X = _as_float_array(X, name="协变量 X")
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    _check_lengths_equal({"y": y, "treatment": treatment, "X": X})
    n = len(y)

    if outcome_model is None:
        from sklearn.ensemble import GradientBoostingRegressor

        outcome_model = GradientBoostingRegressor(
            n_estimators=300, max_depth=3, random_state=random_state)
    if ps_model is None:
        from sklearn.linear_model import LogisticRegression

        ps_model = LogisticRegression(max_iter=1000)

    if cross_fit:
        mu1 = _cross_fit_counterfactual(outcome_model, X, y, treatment, 1.0,
                                        n_splits, random_state)
        mu0 = _cross_fit_counterfactual(outcome_model, X, y, treatment, 0.0,
                                        n_splits, random_state)
        ps = _cross_fit_predict(ps_model, X, treatment, n_splits, random_state)
    else:
        from sklearn.base import clone

        m1 = clone(outcome_model).fit(X[treatment == 1], y[treatment == 1])
        m0 = clone(outcome_model).fit(X[treatment == 0], y[treatment == 0])
        mu1 = m1.predict(X)
        mu0 = m0.predict(X)
        psm = clone(ps_model).fit(X, treatment)
        ps = _predict_value(psm, X)

    ps = _clip_ps(ps)

    if target == "ATE":
        phi1 = mu1 + treatment * (y - mu1) / ps
        phi0 = mu0 + (1.0 - treatment) * (y - mu0) / (1.0 - ps)
        effect = float(np.mean(phi1 - phi0))
        eif = (phi1 - phi0) - effect
        se = float(np.sqrt(np.mean(eif ** 2) / n))
    elif target == "ATT":
        p1 = float(np.mean(treatment))
        # ATT 的 AIPW 伪结局
        psi = (treatment * (y - mu0)
               - (1.0 - treatment) * ps / (1.0 - ps) * (y - mu0))
        effect = float(np.mean(psi) / p1)
        # 内部 bootstrap 估计 SE
        rng = np.random.default_rng(random_state)
        boots = np.zeros(300)
        for b in range(300):
            idx = rng.integers(0, n, size=n)
            boots[b] = float(np.mean(psi[idx]) / np.mean(treatment[idx]))
        se = float(np.std(boots, ddof=1))
    else:
        raise ValueError(f"未知 target：{target}（可选 ATE/ATT）")

    z = effect / se if se > 0 else 0.0
    p_value = _z_to_p(z)
    ci_low, ci_high = _ci_bounds(effect, se)
    return {
        "effect": float(effect),
        "se": float(se),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "z": float(z),
        "p_value": p_value,
    }


__all__ = ["aipw_estimate"]
