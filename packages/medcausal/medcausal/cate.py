"""处理效应异质性（CATE）估计模块。

对应资产库第四十五章，需求 R-25。

提供 S-learner / T-learner / X-learner + 简化诚实因果森林（半样本拆分 +
sklearn 树），零新重依赖（不引入 econml/grf）。

用法：
    from medcausal import cate_estimate
    res = cate_estimate(y, treatment, X, method="x_learner")
    res["cate"], res["ate"], res["feature_importance"]
"""

from __future__ import annotations

import numpy as np

from medcausal._utils import _as_float_array, _check_binary, _check_lengths_equal


def _base_reg(random_state: int):
    from sklearn.ensemble import GradientBoostingRegressor

    return GradientBoostingRegressor(n_estimators=200, max_depth=3, random_state=random_state)


def _importance(model, p: int) -> np.ndarray:
    """从模型提取特征重要性（p 维）；无 feature_importances_ 时退化为 0。"""
    if hasattr(model, "feature_importances_"):
        imp = np.asarray(model.feature_importances_, dtype=float)
        if imp.shape[0] == p:
            return imp
    return np.zeros(p, dtype=float)


def _fit_slearner(y, t, X, seed):
    Xaug = np.column_stack([X, t])
    model = _base_reg(seed).fit(Xaug, y)
    X1 = np.column_stack([X, np.ones(len(y))])
    X0 = np.column_stack([X, np.zeros(len(y))])
    cate = model.predict(X1) - model.predict(X0)
    imp = _importance(model, X.shape[1] + 1)[:X.shape[1]]
    return cate, imp


def _fit_tlearner(y, t, X, seed):
    m1 = _base_reg(seed).fit(X[t == 1], y[t == 1])
    m0 = _base_reg(seed + 1).fit(X[t == 0], y[t == 0])
    cate = m1.predict(X) - m0.predict(X)
    imp = (_importance(m1, X.shape[1]) + _importance(m0, X.shape[1])) / 2.0
    return cate, imp


def _fit_xlearner(y, t, X, seed):
    from sklearn.linear_model import LogisticRegression

    m1 = _base_reg(seed).fit(X[t == 1], y[t == 1])
    m0 = _base_reg(seed + 1).fit(X[t == 0], y[t == 0])
    # 反事实伪结局
    tau1 = y[t == 1] - m0.predict(X[t == 1])
    tau0 = m1.predict(X[t == 0]) - y[t == 0]
    t1 = _base_reg(seed + 2).fit(X[t == 1], tau1)
    t0 = _base_reg(seed + 3).fit(X[t == 0], tau0)
    ps = LogisticRegression(max_iter=1000).fit(X, t).predict_proba(X)[:, 1]
    cate = ps * t0.predict(X) + (1.0 - ps) * t1.predict(X)
    imp = (_importance(t1, X.shape[1]) + _importance(t0, X.shape[1])) / 2.0
    return cate, imp


def _fit_honest_forest(y, t, X, seed):
    """简化诚实森林：半样本拆分 + RandomForestRegressor（训练/预测集分离保证诚实性）。"""
    from sklearn.ensemble import RandomForestRegressor

    n = len(y)
    rng = np.random.default_rng(seed)
    idx = rng.permutation(n)
    half = n // 2
    idx_a, idx_b = idx[:half], idx[half:]
    cate = np.zeros(n)
    imps = []
    for tr, pr in [(idx_a, idx_b), (idx_b, idx_a)]:
        m1 = RandomForestRegressor(n_estimators=200, random_state=seed).fit(
            X[tr][t[tr] == 1], y[tr][t[tr] == 1])
        m0 = RandomForestRegressor(n_estimators=200, random_state=seed + 1).fit(
            X[tr][t[tr] == 0], y[tr][t[tr] == 0])
        cate[pr] = m1.predict(X[pr]) - m0.predict(X[pr])
        imps.append((_importance(m1, X.shape[1]) + _importance(m0, X.shape[1])) / 2.0)
    imp = np.mean(imps, axis=0)
    return cate, imp


def cate_estimate(y, treatment, X, method: str = "x_learner",
                  n_splits: int = 5, random_state: int = 42) -> dict:
    """处理效应异质性（CATE）估计。（R-25）

    参数:
        y: 结局变量 (n,)。
        treatment: 处理指示 (n,)，0/1。
        X: 协变量矩阵 (n, p)。
        method: "s_learner" | "t_learner" | "x_learner" | "honest_forest"。
        n_splits: 保留接口（部分方法内部使用）。
        random_state: 随机种子。

    返回:
        dict，键：cate(n,) / ate / cate_se(n,) / feature_importance(p,) / method。
        cate_se 通过 3 个不同随机种子的集成标准差近似。
    """
    y = _as_float_array(y, name="结局 y")
    treatment = _check_binary(treatment, "处理 treatment")
    X = _as_float_array(X, name="协变量 X")
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    _check_lengths_equal({"y": y, "treatment": treatment, "X": X})

    fitter = {
        "s_learner": _fit_slearner,
        "t_learner": _fit_tlearner,
        "x_learner": _fit_xlearner,
        "honest_forest": _fit_honest_forest,
    }
    if method not in fitter:
        raise ValueError(f"未知 method：{method}（可选 {list(fitter.keys())}）")

    cate, imp = fitter[method](y, treatment, X, random_state)

    # 集成 3 个种子近似 cate_se
    cates = [cate]
    for s in (random_state + 1, random_state + 2):
        cates.append(fitter[method](y, treatment, X, s)[0])
    cate_se = np.std(np.stack(cates, axis=0), axis=0)

    return {
        "cate": cate,
        "ate": float(np.mean(cate)),
        "cate_se": cate_se,
        "feature_importance": imp,
        "method": method,
    }


__all__ = ["cate_estimate"]
