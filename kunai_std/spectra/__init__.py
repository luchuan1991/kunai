"""光谱化学计量学：预处理、偏最小二乘、变量重要性、色度。

适用场景
--------
近红外/拉曼/红外光谱做定量（含药量、含水量、掺伪鉴别）与颜色质量控制。
医院/药学部最常用的是"光谱 + 参考值 → PLSR 定量模型"这一条链。

预处理顺序（经验，照 R 的 prospectr 习惯）
---------------------------------------
``原始 → SG 平滑/求导 → SNV 或 MSC → 中心化 → PLSR``

只依赖 numpy/scipy，不引入 sklearn/pyopls。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import signal

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result


# ---------------------------------------------------------------------------
# 预处理
# ---------------------------------------------------------------------------
def snv(X: np.ndarray) -> np.ndarray:
    """标准正态变换（逐条光谱减均值除标准差），消除散射差异。"""
    X = np.atleast_2d(np.asarray(X, dtype=float))
    mu = X.mean(axis=1, keepdims=True)
    sd = X.std(axis=1, ddof=1, keepdims=True)
    return (X - mu) / np.where(sd == 0, 1, sd)


def msc(X: np.ndarray, reference: np.ndarray | None = None) -> np.ndarray:
    """多元散射校正：把每条光谱对参考光谱做一元线性回归后校正。"""
    X = np.atleast_2d(np.asarray(X, dtype=float))
    ref = np.asarray(reference, dtype=float) if reference is not None else X.mean(axis=0)
    out = np.empty_like(X)
    for i, row in enumerate(X):
        A = np.column_stack([np.ones_like(ref), ref])
        coef = np.linalg.lstsq(A, row, rcond=None)[0]
        out[i] = (row - coef[0]) / (coef[1] if abs(coef[1]) > 1e-12 else 1.0)
    return out


def savgol(X: np.ndarray, window: int = 11, poly: int = 3, deriv: int = 0) -> np.ndarray:
    """Savitzky-Golay 平滑/求导。``window`` 必须为奇数且 > poly。"""
    X = np.atleast_2d(np.asarray(X, dtype=float))
    if window % 2 == 0:
        window += 1
    if window <= poly:
        raise ValueError("window 必须大于 poly")
    return signal.savgol_filter(X, window_length=window, polyorder=poly, deriv=deriv, axis=1)


def detrend_linear(X: np.ndarray, wav: np.ndarray | None = None) -> np.ndarray:
    """线性去趋势（去除基线漂移）。"""
    X = np.atleast_2d(np.asarray(X, dtype=float))
    n = X.shape[1]
    x = np.asarray(wav, dtype=float) if wav is not None else np.arange(n, dtype=float)
    A = np.column_stack([np.ones(n), x])
    out = np.empty_like(X)
    for i, row in enumerate(X):
        coef = np.linalg.lstsq(A, row, rcond=None)[0]
        out[i] = row - A @ coef
    return out


# ---------------------------------------------------------------------------
# PLSR（NIPALS）
# ---------------------------------------------------------------------------
def plsr(X: np.ndarray, y: np.ndarray, n_comp: int = 5) -> dict:
    """偏最小二乘回归（NIPALS）。返回回归系数、得分、载荷、VIP。"""
    X = np.atleast_2d(np.asarray(X, dtype=float))
    y = np.asarray(y, dtype=float).reshape(-1)
    if X.shape[0] != y.size:
        raise ValueError("X 行数必须等于 y 长度")
    n_comp = int(min(n_comp, X.shape[1], X.shape[0] - 1))
    if n_comp < 1:
        raise ValueError("样本或变量太少，无法做 PLSR")

    X0, y0 = X.copy(), y.copy()
    x_mean, y_mean = X0.mean(axis=0), y0.mean()
    Xc, yc = X0 - x_mean, y0 - y_mean

    W = np.zeros((X.shape[1], n_comp))
    P = np.zeros((X.shape[1], n_comp))
    Q = np.zeros(n_comp)
    T = np.zeros((X.shape[0], n_comp))
    E, f = Xc.copy(), yc.copy()

    for a in range(n_comp):
        w = E.T @ f
        nw = np.linalg.norm(w)
        if nw < 1e-12:
            n_comp = a
            break
        w /= nw
        t = E @ w
        tt = float(t @ t)
        if tt < 1e-12:
            n_comp = a
            break
        p = E.T @ t / tt
        q = float(f @ t / tt)
        E = E - np.outer(t, p)
        f = f - q * t
        W[:, a], P[:, a], Q[a], T[:, a] = w, p, q, t

    B = W[:, :n_comp] @ np.linalg.pinv(P[:, :n_comp].T @ W[:, :n_comp]) @ Q[:n_comp]
    # VIP
    s = np.array([float(T[:, a] @ T[:, a]) * float(Q[a] ** 2) for a in range(n_comp)])
    wnorm = W[:, :n_comp] / np.where(np.linalg.norm(W[:, :n_comp], axis=0) == 0, 1,
                                     np.linalg.norm(W[:, :n_comp], axis=0))
    vip = np.sqrt(X.shape[1] * (wnorm**2 @ s) / s.sum()) if s.sum() > 0 else np.ones(X.shape[1])

    pred = X0 @ B + (y_mean - x_mean @ B)
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y_mean) ** 2).sum())
    return {"coef": B, "intercept": float(y_mean - x_mean @ B), "vip": vip,
            "n_comp": n_comp, "r2": 1 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
            "rmse": float(np.sqrt(ss_res / len(y))), "scores": T[:, :n_comp],
            "x_mean": x_mean, "y_mean": y_mean}


def vip_select(model: dict, wav: np.ndarray | None = None, threshold: float = 1.0) -> pd.DataFrame:
    """按 VIP>1 选变量（PLSR 变量筛选的通用做法）。"""
    vip = model["vip"]
    n = len(vip)
    x = np.asarray(wav, dtype=float) if wav is not None else np.arange(n, dtype=float)
    return pd.DataFrame({"波长": x, "VIP": vip, "入选": vip >= threshold}).sort_values(
        "VIP", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 色度
# ---------------------------------------------------------------------------
def cielab_from_rgb(rgb) -> dict:
    """sRGB(0–255) → CIELAB（D65）。用于中药粉末/饮片颜色质控。"""
    if isinstance(rgb, str):
        rgb = rgb.replace("，", ",").split(",")
    c = np.asarray(rgb, dtype=float).reshape(-1, 3) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T
    white = np.array([0.95047, 1.0, 1.08883])
    xyz_n = xyz / white
    f = np.where(xyz_n > 0.008856, xyz_n ** (1 / 3), 7.787 * xyz_n + 16 / 116)
    L = 116 * f[:, 1] - 16
    a = 500 * (f[:, 0] - f[:, 1])
    b = 200 * (f[:, 1] - f[:, 2])
    return {"L": L, "a": a, "b": b,
            "mean": {"L": float(L.mean()), "a": float(a.mean()), "b": float(b.mean())}}


def delta_e(lab1: dict, lab2: dict) -> float:
    """CIE76 色差（ΔE*ab）。ΔE<1 肉眼难辨，>5 明显不同。"""
    return float(np.sqrt((lab1["L"] - lab2["L"]) ** 2 +
                         (lab1["a"] - lab2["a"]) ** 2 +
                         (lab1["b"] - lab2["b"]) ** 2))


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def spectral_report(kind: str, run: RunContext | None = None, **kwargs) -> Result:
    """``kind`` ∈ {pretreat, plsr, color}。"""
    if kind == "pretreat":
        X = np.atleast_2d(np.asarray(kwargs.pop("X"), dtype=float))
        steps = kwargs.pop("steps", ("sg", "snv"))
        out = X
        applied = []
        for s in steps:
            if s == "snv":
                out = snv(out)
            elif s == "msc":
                out = msc(out)
            elif s == "sg":
                out = savgol(out, kwargs.get("window", 11), kwargs.get("poly", 3),
                             kwargs.get("deriv", 0))
            elif s == "detrend":
                out = detrend_linear(out)
            else:
                raise ValueError(f"未知预处理 {s}（sg/snv/msc/detrend）")
            applied.append(s)
        r = Result.create("光谱预处理", run, n_spectra=out.shape[0], steps="→".join(applied))
        r.add_table("preview", pd.DataFrame(out[:, : min(20, out.shape[1])]).round(4))
        plt = style()
        fig, ax = plt.subplots(figsize=(7, 4))
        for row in out[: min(10, len(out))]:
            ax.plot(row, alpha=0.7, lw=1)
        ax.set_title(f"预处理后光谱（{'→'.join(applied)}）")
        ax.set_xlabel("变量序号")
        ax.set_ylabel("强度")
        r.add_figure(fig, "spectra")
        plt.close(fig)
        r.save()
        return r

    if kind == "plsr":
        X_in = np.atleast_2d(np.asarray(kwargs.pop("X"), dtype=float))
        y_in = np.asarray(kwargs.pop("y"), dtype=float).reshape(-1)
        m = plsr(X_in, y_in, kwargs.pop("n_comp", 5))
        r = Result.create("PLSR 定量模型", run, n_comp=m["n_comp"])
        r.add_table("vip", vip_select(m).head(50).round(4))
        r.add_metric("r2", round(m["r2"], 4))
        r.add_metric("rmse", round(m["rmse"], 4))
        r.add_metric("n_comp", m["n_comp"])
        plt = style()
        fig, ax = plt.subplots(figsize=(5.2, 5.2))
        pred = X_in @ m["coef"] + m["intercept"]
        ax.scatter(y_in, pred, s=18, c="#2f54eb", alpha=0.8)
        lim = [float(min(y_in.min(), pred.min())), float(max(y_in.max(), pred.max()))]
        ax.plot(lim, lim, "--", c="grey", lw=1)
        ax.set_xlabel("实测值")
        ax.set_ylabel("预测值")
        ax.set_title(f"PLSR（R²={m['r2']:.3f}, RMSE={m['rmse']:.3f}）")
        r.add_figure(fig, "plsr_pred")
        plt.close(fig)
        r.add_text(f"{m['n_comp']} 个成分，R²={m['r2']:.3f}，RMSE={m['rmse']:.3f}。"
                   "外部验证集必须独立采样，不能与建模集同批。")
        r.save()
        return r

    if kind == "color":
        lab = cielab_from_rgb(kwargs.pop("rgb"))
        r = Result.create("色度分析（CIELAB）", run, n=len(lab["L"]))
        r.add_table("lab", pd.DataFrame({"L": lab["L"], "a": lab["a"], "b": lab["b"]}).round(3))
        r.add_metric("mean_L", round(lab["mean"]["L"], 3))
        r.add_metric("mean_a", round(lab["mean"]["a"], 3))
        r.add_metric("mean_b", round(lab["mean"]["b"], 3))
        r.add_text("L 表明度，a 表红绿（+红/−绿），b 表黄蓝（+黄/−蓝）；"
                   "ΔE<1 肉眼难辨，>5 明显差异。")
        r.save()
        return r

    raise ValueError(f"未知光谱方法 {kind}（pretreat/plsr/color）")
