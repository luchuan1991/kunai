"""QSAR 构效关系建模。

对应资产库第三十六章（分子指纹 + 建模）。指纹 → 活性/性质 的定量构效关系，
用 PLS 回归（scikit-learn）或 Ridge 回归实现。

用法：
    from meddrug.qsar import train_qsar, predict_qsar
    model = train_qsar(fps, y, method="pls")
    yhat = predict_qsar(model, fps_test)
"""

from __future__ import annotations

from typing import List

import numpy as np


def train_qsar(fps: List[np.ndarray], y, method: str = "pls", n_components: int = 5):
    """训练 QSAR 模型。method: "pls" | "ridge" | "linear"。"""
    X = np.vstack([np.asarray(fp, dtype=float) for fp in fps])
    y = np.asarray(y, dtype=float)

    if method == "pls":
        try:
            from sklearn.cross_decomposition import PLSRegression
            model = PLSRegression(n_components=min(n_components, X.shape[0], X.shape[1]))
            model.fit(X, y.reshape(-1, 1))
            return {"kind": "pls", "model": model, "Xmean": X.mean(0), "Xstd": X.std(0) + 1e-9}
        except ImportError:
            method = "ridge"

    if method == "ridge":
        try:
            from sklearn.linear_model import Ridge
            model = Ridge(alpha=1.0)
            model.fit(X, y)
            return {"kind": "ridge", "model": model, "Xmean": X.mean(0), "Xstd": X.std(0) + 1e-9}
        except ImportError:
            method = "linear"

    # 兜底：正规方程线性回归
    Xc = X - X.mean(0)
    Xn = Xc / (X.std(0) + 1e-9)
    beta = np.linalg.lstsq(Xn, y - y.mean(), rcond=None)[0]
    return {"kind": "linear", "beta": beta, "ymean": y.mean(),
            "Xmean": X.mean(0), "Xstd": X.std(0) + 1e-9}


def predict_qsar(model, fps: List[np.ndarray]) -> np.ndarray:
    """用训练好的 QSAR 模型预测。"""
    X = np.vstack([np.asarray(fp, dtype=float) for fp in fps])
    Xn = (X - model["Xmean"]) / model["Xstd"]
    kind = model["kind"]
    if kind == "linear":
        return model["ymean"] + Xn @ model["beta"]
    return model["model"].predict(X).ravel()


def q2_score(y_true, y_pred) -> float:
    """留一/交叉验证 Q²（可解释方差）。"""
    y_true = np.asarray(y_true, float)
    y_pred = np.asarray(y_pred, float)
    ss_res = np.sum((y_true - y_pred) ** 2)
    ss_tot = np.sum((y_true - y_true.mean()) ** 2)
    if ss_tot == 0:
        return 0.0
    return float(1 - ss_res / ss_tot)
