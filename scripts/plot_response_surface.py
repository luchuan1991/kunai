# -*- coding: utf-8 -*-
"""响应面优化（Response surface optimization）离线出图

复现平台卡片：首列因变量 y，其余列为自变量 x；一阶 / 二阶模型 OLS 拟合，
每个自变量对画一张 3D 响应面（第三个因子固定在其均值），拼成 1×3 联图。

输出两套四件套：
    output/响应面优化/响应面优化_一阶模型.{png,pdf,svg,tif}
    output/响应面优化/响应面优化_二阶模型.{png,pdf,svg,tif}
"""

from __future__ import annotations

import os
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import cm

# ---------------------------------------------------------------- 参数
DATA_FILE = Path(__file__).resolve().parents[1] / "data/regression/响应面优化.xlsx"
OUT_DIR = Path(r"D:/kunai/output/响应面优化")
GRID_N = 40
ELEV, AZIM = 22, -60

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def design(X: np.ndarray, order: int) -> tuple[np.ndarray, list[str]]:
    """构造设计矩阵：一阶 [1, x_i]；二阶再加平方项与两两交互项。"""
    n, k = X.shape
    cols = [np.ones(n)]
    names = ["const"] + [f"x{i+1}" for i in range(k)]
    for j in range(k):
        cols.append(X[:, j])
    if order == 2:
        for j in range(k):
            cols.append(X[:, j] ** 2)
            names.append(f"x{j+1}^2")
        for a, b in combinations(range(k), 2):
            cols.append(X[:, a] * X[:, b])
            names.append(f"x{a+1}*x{b+1}")
    return np.column_stack(cols), names


def fit(X: np.ndarray, y: np.ndarray, order: int) -> dict:
    A, names = design(X, order)
    n, p = A.shape
    beta = np.linalg.lstsq(A, y, rcond=None)[0]
    yhat = A @ beta
    sse = float(((y - yhat) ** 2).sum())
    sst = float(((y - y.mean()) ** 2).sum())
    mse = sse / (n - p)
    r2 = 1 - sse / sst
    adj = 1 - (1 - r2) * (n - 1) / (n - p)
    cov = mse * np.linalg.inv(A.T @ A)
    se = np.sqrt(np.diag(cov))
    tval = beta / se
    pval = 2 * stats.t.sf(np.abs(tval), n - p)
    return {"beta": beta, "names": names, "r2": r2, "adj": adj,
            "se": se, "t": tval, "p": pval, "n": n, "kparam": p, "mse": mse}


def predict(model: dict, x: np.ndarray, order: int) -> float:
    """单条记录 x = (x1,..,xk) -> 预测 y。"""
    terms = [1.0] + list(x)
    if order == 2:
        terms += [v * v for v in x]
        terms += [x[a] * x[b] for a, b in combinations(range(len(x)), 2)]
    return float(np.dot(terms, model["beta"]))


def stationary(model: dict, k: int) -> np.ndarray | None:
    """二阶模型的驻点：-1/2 * B^-1 b；B 负定则为极大点。"""
    if k != 3:
        return None
    beta = model["beta"]
    b = beta[1:4]
    B = np.array([
        [beta[4], beta[7] / 2, beta[8] / 2],
        [beta[7] / 2, beta[5], beta[9] / 2],
        [beta[8] / 2, beta[9] / 2, beta[6]],
    ])
    try:
        xs = -0.5 * np.linalg.solve(B, b)
    except np.linalg.LinAlgError:
        return None
    return xs if np.all(np.linalg.eigvalsh(B) < 0) else None


def make_surface(X: np.ndarray, model: dict, order: int, i: int, j: int) -> tuple:
    k = X.shape[1]
    lo, hi = X[:, [i, j]].min(axis=0), X[:, [i, j]].max(axis=0)
    gx = np.linspace(lo[0], hi[0], GRID_N)
    gy = np.linspace(lo[1], hi[1], GRID_N)
    GX, GY = np.meshgrid(gx, gy)
    GZ = np.zeros_like(GX)
    for a in range(GRID_N):
        for b in range(GRID_N):
            vec = X.mean(axis=0).copy()
            vec[i], vec[j] = GX[a, b], GY[a, b]
            GZ[a, b] = predict(model, vec, order)
    return gx, gy, GX, GY, GZ


def draw(order: int, X: np.ndarray, y: np.ndarray, names: list[str], yname: str) -> Path:
    model = fit(X, y, order)
    pairs = list(combinations(range(3), 2))

    fig = plt.figure(figsize=(11.4, 3.9), facecolor="white")
    gs = fig.add_gridspec(1, 3, wspace=0.16, left=0.03, right=0.86,
                          bottom=0.04, top=0.95)
    zall = []
    surfaces = []
    for idx, (i, j) in enumerate(pairs):
        gx, gy, GX, GY, GZ = make_surface(X, model, order, i, j)
        zall.append((GZ.min(), GZ.max()))
        surfaces.append((gx, gy, GX, GY, GZ, i, j))

    zmin = min(v[0] for v in zall)
    zmax = max(v[1] for v in zall)
    pad = (zmax - zmin) * 0.04
    norm = plt.Normalize(zmin - pad, zmax + pad)

    for idx, (gx, gy, GX, GY, GZ, i, j) in enumerate(surfaces):
        ax = fig.add_subplot(gs[0, idx], projection="3d")
        ax.plot_surface(GX, GY, GZ, cmap=cm.jet, norm=norm,
                        edgecolor="#404040", linewidth=0.25,
                        rstride=1, cstride=1, alpha=1.0, antialiased=True)
        ax.set_xlabel(names[i + 1], labelpad=4, fontsize=10)
        ax.set_ylabel(names[j + 1], labelpad=4, fontsize=10)
        ax.set_zlabel(yname, labelpad=4, fontsize=10)
        ax.set_xlim(gx.min(), gx.max())
        ax.set_ylim(gy.min(), gy.max())
        ax.set_zlim(zmin - pad, zmax + pad)
        ax.view_init(elev=ELEV, azim=AZIM)
        ax.set_title(f"{names[i+1]} – {names[j+1]}", fontsize=11, pad=4)
        ax.xaxis.set_major_locator(plt.MaxNLocator(5))
        ax.yaxis.set_major_locator(plt.MaxNLocator(5))
        ax.zaxis.set_major_locator(plt.MaxNLocator(4))
        ax.tick_params(labelsize=8, pad=2)
        ax.xaxis.pane.set_alpha(1.0)
        ax.yaxis.pane.set_alpha(1.0)
        ax.zaxis.pane.set_alpha(1.0)
        for pane in (ax.xaxis.pane, ax.yaxis.pane, ax.zaxis.pane):
            pane.set_facecolor("#FFFFFF")
            pane.set_edgecolor("#CCCCCC")
        ax.grid(True, color="#CCCCCC", linewidth=0.5)

    sm = cm.ScalarMappable(norm=norm, cmap=cm.jet)
    cbar = fig.colorbar(sm, ax=fig.axes, fraction=0.035, pad=0.02)
    cbar.set_label(yname, fontsize=10)
    cbar.ax.tick_params(labelsize=8)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tag = "一阶模型" if order == 1 else "二阶模型"
    stem = f"响应面优化_{tag}"
    png = OUT_DIR / f"{stem}.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.svg", facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / f"{stem}.tif", dpi=(300, 300), compression="tiff_lzw")

    print(f"\n=== {tag} ===")
    print(f"R2={model['r2']:.4f} adjR2={model['adj']:.4f} MSE={model['mse']:.5f} "
          f"n={model['n']} k={model['kparam']}")
    for nm, b, se, tv, pv in zip(model["names"], model["beta"], model["se"],
                                 model["t"], model["p"]):
        print(f"  {nm:8s} {b: .4f}  se={se:.4f}  t={tv: .3f}  p={pv:.4g}")
    if order == 2:
        xs = stationary(model, 3)
        if xs is not None:
            print("  极大点:", np.round(xs, 3), "预测 y =", round(predict(model, xs, 2), 4))
    print(f"  -> {stem}.{{png,pdf,svg,tif}}")
    return OUT_DIR


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    yname = str(df.columns[0])
    names = [str(c) for c in df.columns]
    X = df.iloc[:, 1:].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    y = pd.to_numeric(df.iloc[:, 0], errors="coerce").to_numpy(float)
    ok = np.isfinite(X).all(axis=1) & np.isfinite(y)
    X, y = X[ok], y[ok]
    if X.shape[1] != 3:
        raise SystemExit(f"当前实现面向 3 个自变量，实际 {X.shape[1]} 个")
    print(f"数据 {X.shape[0]} 行，因变量 {yname}，自变量 {names[1:]}")
    for order in (1, 2):
        draw(order, X, y, names, yname)
    print(f"\n输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
