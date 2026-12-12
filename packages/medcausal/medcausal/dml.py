"""DML 双重机器学习（Double Machine Learning）。

对应资产库第四十五章。基于 Chernozhukov et al. (2018) 的部分线性模型，
用 Neyman 正交得分 + K 折交叉拟合（cross-fitting）估计处理变量的因果效应。

核心思想：
    部分线性模型  Y = θ·D + g(X) + U,   E[U|X,D] = 0
                  D = m(X) + V,         E[V|X] = 0
    正交得分      ψ = (Y - E[Y|X] - θ·(D - E[D|X])) · (D - E[D|X])
    估计量        θ̂ = Σ (D-m̂)(Y-ĝ) / Σ (D-m̂)²

交叉拟合把数据分成 K 折，用其余 K-1 折训练 nuisance 模型（E[Y|X]、E[D|X]），
在当前折做 out-of-fold 预测，消除 ML 过拟合带来的正则化偏差。

用法：
    from medcausal.dml import dml_estimate
    result = dml_estimate(y, treatment, X)
    result["effect"], result["se"], result["ci_low"], result["ci_high"]
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from medcausal._utils import (
    _as_float_array,
    _ci_bounds,
    _cross_fit_predict,
    _predict_value,
    _z_to_p,
)


def _default_model_t(treatment: np.ndarray):
    """处理变量的默认 nuisance 模型。

    二元处理用 logistic 回归（估计倾向得分），连续处理用梯度提升回归。
    """
    from sklearn.ensemble import GradientBoostingRegressor
    from sklearn.linear_model import LogisticRegression

    if len(np.unique(treatment)) <= 2:
        return LogisticRegression(max_iter=1000)
    return GradientBoostingRegressor(
        n_estimators=300, max_depth=3, random_state=42
    )


def dml_estimate(y, treatment, X,
                 model_y=None, model_t=None,
                 n_splits: int = 5, random_state: int = 42) -> Dict[str, float]:
    """DML 部分线性模型估计处理变量的因果效应（ATE）。

    y:          结局变量 (n,)
    treatment:  处理/暴露变量 (n,)，连续或 0/1 二元均可
    X:          混杂协变量 (n, p)
    model_y:    拟合 E[Y|X] 的 ML 模型（默认梯度提升）
    model_t:    拟合 E[D|X] 的 ML 模型（二元自动用 logistic，连续用梯度提升）
    n_splits:   交叉拟合折数
    random_state: 随机种子（保证可复现）

    返回 dict：effect / se / ci_low / ci_high / z / p_value。
    """
    y = _as_float_array(y, name="结局 y")
    treatment = _as_float_array(treatment, name="处理 treatment")
    X = _as_float_array(X, name="协变量 X")
    if X.ndim == 1:
        X = X.reshape(-1, 1)

    if model_y is None:
        from sklearn.ensemble import GradientBoostingRegressor

        model_y = GradientBoostingRegressor(
            n_estimators=300, max_depth=3, random_state=random_state
        )
    if model_t is None:
        model_t = _default_model_t(treatment)

    # 1. 交叉拟合估计 nuisance 参数 E[Y|X]、E[D|X]（out-of-fold）
    y_hat = _cross_fit_predict(model_y, X, y, n_splits, random_state)
    d_hat = _cross_fit_predict(model_t, X, treatment, n_splits, random_state)

    # 2. Neyman 正交得分（残差化）
    resid_y = y - y_hat
    resid_d = treatment - d_hat
    effect = np.sum(resid_d * resid_y) / np.sum(resid_d ** 2)

    # 3. 稳健标准误（渐近正态，Eicker-Huber-White 型）
    eps = resid_y - effect * resid_d          # 正交化残差
    score = resid_d * eps                     # 影响函数 ψ
    var = np.sum(score ** 2) / (np.sum(resid_d ** 2) ** 2)
    se = float(np.sqrt(var))

    z = effect / se if se > 0 else 0.0
    p_value = _z_to_p(z)
    ci_low, ci_high = _ci_bounds(effect, se)

    return {
        "effect": float(effect),
        "se": se,
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "z": float(z),
        "p_value": p_value,
    }


__all__ = ["dml_estimate"]
