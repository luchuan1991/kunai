"""光谱建模：PLSR / SVR + RPD 评估。

对应资产库第九十七章（建模七法 + RPD 指标）。

RPD（Ratio of Performance to Deviation）= SD(y) / RMSE：
  >3.0 极好；2.5~3 良好；2~2.5 可用于初筛；<2 不可靠。

用法：
    from medspectra import plsr, rpd, rmse
    model = plsr(X, y, n_comp=5)
    yhat = model.predict(X)
    print(rpd(y, yhat))
"""

from __future__ import annotations

import numpy as np


def plsr(X: np.ndarray, y: np.ndarray, n_comp: int = 5):
    """偏最小二乘回归（PLS）。返回训练好的 sklearn PLSRegression 或兜底实现。"""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    try:
        from sklearn.cross_decomposition import PLSRegression
        model = PLSRegression(n_components=min(n_comp, X.shape[0], X.shape[1]))
        model.fit(X, y.reshape(-1, 1) if y.ndim == 1 else y)
        return model
    except ImportError:
        return _SimplePLS(X, y, n_comp)


class _SimplePLS:
    """极简 NIPALS PLS 兜底实现（无 sklearn 时）。"""

    def __init__(self, X, y, n_comp):
        X = np.asarray(X, float)
        y = np.asarray(y, float).reshape(-1, 1)
        self.Xmean = X.mean(0)
        self.ymean = y.mean()
        Xc = X - self.Xmean
        yc = y - self.ymean
        W, P, T, Q = [], [], [], []
        for _ in range(n_comp):
            w = Xc.T @ yc
            w = w / (np.linalg.norm(w) + 1e-12)
            t = Xc @ w
            p = (Xc.T @ t) / (t.T @ t + 1e-12)
            q = (yc.T @ t) / (t.T @ t + 1e-12)
            Xc = Xc - np.outer(t, p)
            yc = yc - t * q
            W.append(w[:, 0]); P.append(p[:, 0]); T.append(t[:, 0]); Q.append(q[0, 0])
        self.W = np.array(W).T
        self.P = np.array(P).T
        self.T = np.array(T).T
        self.Q = np.array(Q)

    def predict(self, X):
        X = np.asarray(X, float)
        Xc = X - self.Xmean
        T_new = Xc @ self.W @ np.linalg.inv(self.P.T @ self.W + 1e-12 * np.eye(self.W.shape[1]))
        return self.ymean + T_new @ self.Q


def svr_model(X: np.ndarray, y: np.ndarray, **kwargs):
    """支持向量回归（SVR）。"""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    from sklearn.svm import SVR
    model = SVR(**kwargs)
    model.fit(X, y)
    return model


def rmse(y_true, y_pred) -> float:
    return float(np.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2)))


def rpd(y_true, y_pred) -> float:
    """RPD = SD(y) / RMSE。"""
    y_true = np.asarray(y_true, float)
    y_pred = np.asarray(y_pred, float)
    sd = y_true.std()
    e = rmse(y_true, y_pred)
    if e == 0:
        return float("inf")
    return float(sd / e)
