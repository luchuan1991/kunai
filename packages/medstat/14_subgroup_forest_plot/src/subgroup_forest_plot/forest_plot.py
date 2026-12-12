"""森林图绘制：横轴 OR 对数刻度，画 OR 点 + 95%CI 线 + 无效线 1.0。"""
from __future__ import annotations

import numpy as np


def forest_plot(results, save_path=None, title="Subgroup Forest Plot", figsize=None):
    """
    绘制亚组分析森林图。

    Parameters
    ----------
    results : pandas.DataFrame
        subgroup_analysis() 返回的结果表，需含 or、ci_low、ci_high、level 列。
    save_path : str, optional
        保存路径；为 None 时不保存。
    title : str
        图标题。
    figsize : tuple, optional
        图形尺寸，默认按亚组数量自适应。

    Returns
    -------
    matplotlib.figure.Figure
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 过滤掉 OR/CI 无法估计（NaN）的亚组行
    results = results.dropna(subset=["or", "ci_low", "ci_high"]).reset_index(drop=True)
    n = len(results)
    if n == 0:
        raise ValueError("没有可绘制的亚组（OR 均为 NaN）。")
    if figsize is None:
        figsize = (8.5, max(3.0, 0.55 * n + 1.2))

    fig, ax = plt.subplots(figsize=figsize)

    y = np.arange(n)[::-1]  # 第一行显示在最上方
    ors = results["or"].astype(float).values
    low = results["ci_low"].astype(float).values
    high = results["ci_high"].astype(float).values

    xerr = np.vstack([ors - low, high - ors])  # 非对称误差条

    ax.errorbar(ors, y, xerr=xerr, fmt="o", ms=7, color="#4C72B0",
                ecolor="#4C72B0", elinewidth=1.5, capsize=4, zorder=3)
    ax.axvline(1.0, color="#C44E52", ls="--", lw=1.2, zorder=2)

    ax.set_yticks(y)
    ax.set_yticklabels([str(v) for v in results["level"]])
    ax.set_xscale("log")
    ax.set_xlabel("Odds Ratio (95% CI)")
    ax.set_title(title)
    ax.grid(axis="x", ls=":", alpha=0.5)
    ax.set_ylim(-0.8, n - 0.2)

    # 在点右侧标注 OR (95%CI)
    for i, (o, lo, hi) in enumerate(zip(ors, low, high)):
        ax.text(o, y[i], f"  {o:.2f} ({lo:.2f}-{hi:.2f})",
                va="center", ha="left", fontsize=8)

    fig.tight_layout()
    if save_path is not None:
        from .utils import save_figure
        save_figure(fig, save_path)
    return fig
