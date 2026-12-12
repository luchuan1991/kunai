"""
相关分析 (correlation)。

提供 Pearson / Spearman 相关及相关系数矩阵（下三角，r 与 p 组合格式）。
"""
from __future__ import annotations

from typing import List

import numpy as np
import pandas as pd
from scipy import stats

from .utils import fmt_pvalue


def _clean(x) -> np.ndarray:
    """剔除 NaN 并转为 float 数组。"""
    return np.asarray([v for v in x if v == v], dtype=float)


def pearson(x, y):
    """
    Pearson 积差相关系数及检验。

    Returns
    -------
    (r, p) : tuple of float
    """
    xa, ya = _clean(x), _clean(y)
    r, p = stats.pearsonr(xa, ya)
    return float(r), float(p)


def spearman(x, y):
    """
    Spearman 秩相关系数及检验。

    Returns
    -------
    (rho, p) : tuple of float
    """
    xa, ya = _clean(x), _clean(y)
    rho, p = stats.spearmanr(xa, ya)
    return float(rho), float(p)


def correlation_matrix(df: pd.DataFrame, cols: List[str],
                       method: str = "pearson") -> pd.DataFrame:
    """
    计算相关系数矩阵，返回下三角 DataFrame（单元格为 "r (p)" 组合格式）。

    Parameters
    ----------
    df : pd.DataFrame
    cols : list of str
        参与相关的列。
    method : {'pearson', 'spearman'}
        相关方法，默认 Pearson。

    Returns
    -------
    pd.DataFrame
        行、列均为 ``cols``；对角线为 "1.00"，下三角为 "r (p)"，上三角留空。
    """
    if method not in ("pearson", "spearman"):
        raise ValueError("method 必须是 'pearson' 或 'spearman'。")

    cols = [c for c in cols if c in df.columns]
    if len(cols) < 2:
        raise ValueError("至少需要 2 个有效列。")

    data = df[cols].dropna()
    fun = pearson if method == "pearson" else spearman

    mat = pd.DataFrame("", index=cols, columns=cols)
    n = len(cols)
    for i in range(n):
        mat.iloc[i, i] = "1.00"
    for i in range(n):
        for j in range(i):  # 仅下三角
            r, p = fun(data[cols[i]], data[cols[j]])
            mat.iloc[i, j] = f"{r:.3f} ({fmt_pvalue(p)})"
    return mat


def plot_correlation_matrix(df: pd.DataFrame, cols: List[str],
                            method: str = "pearson", path: str = None) -> None:
    """绘制相关系数热图（matplotlib imshow，无 seaborn 依赖）。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from .config import FIGURE_SIZE

    cols = [c for c in cols if c in df.columns]
    data = df[cols].dropna()
    fun = pearson if method == "pearson" else spearman
    n = len(cols)
    rmat = np.eye(n)
    for i in range(n):
        for j in range(i):
            r, _ = fun(data[cols[i]], data[cols[j]])
            rmat[i, j] = r
            rmat[j, i] = r

    fig, ax = plt.subplots(figsize=(FIGURE_SIZE[0] * 0.9, FIGURE_SIZE[1] * 0.9))
    im = ax.imshow(rmat, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(n))
    ax.set_yticks(range(n))
    ax.set_xticklabels(cols, rotation=45, ha="right")
    ax.set_yticklabels(cols)
    for i in range(n):
        for j in range(n):
            ax.text(j, i, f"{rmat[i, j]:.2f}", ha="center", va="center",
                    color="black")
    fig.colorbar(im, ax=ax, label=method)
    ax.set_title(f"Correlation matrix ({method})")
    fig.tight_layout()

    from .utils import save_figure
    save_figure(fig, path)
