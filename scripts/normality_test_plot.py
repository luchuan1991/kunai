# -*- coding: utf-8 -*-
"""正态分布检验三联图（直方图 + Q-Q + P-P）。

复现平台「正态分布检验」卡片的作图结果，输出投稿级四件套：
PNG(300dpi, RGB) / PDF / SVG / TIFF(300dpi, LZW)。

运行：python scripts/normality_test_plot.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.gridspec import GridSpec
from PIL import Image
from scipy import stats

# ---------------------------------------------------------------- 路径与样式
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "group_compare" / "正态分布检验.xlsx"
OUT = ROOT / "正态分布检验"

BAR_FACE = "#D9D2A3"  # 直方图填充（平台同色系）
BAR_EDGE = "#8C8256"
CURVE = "#2F2F2F"  # 正态密度曲线
POINT = "#31B5B5"  # Q-Q / P-P 散点
REF = "#A6A6A6"  # 参考线

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 9,
        "axes.labelsize": 10,
        "axes.titlesize": 10.5,
        "axes.linewidth": 0.9,
        "axes.edgecolor": "#3F3F3F",
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.width": 0.8,
        "ytick.major.width": 0.8,
        "xtick.major.size": 3.5,
        "ytick.major.size": 3.5,
        "legend.frameon": False,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",  # 保留可编辑文本
    }
)


def load_values() -> np.ndarray:
    """读取首列数值型数据（首行为样本名，非数值自动剔除）。"""
    raw = pd.read_excel(DATA)
    values = pd.to_numeric(raw.iloc[:, 0], errors="coerce").dropna().to_numpy(float)
    if values.size < 8:
        raise ValueError("有效样本量过少，无法做正态性检验")
    return values


def main() -> None:
    x = load_values()
    n = x.size
    mu, sd = x.mean(), x.std(ddof=1)

    # ---- 统计量（与平台口径一致：SW 检验 + 偏度/峰度）
    w_stat, w_p = stats.shapiro(x)
    skew, kurt = stats.skew(x, bias=False), stats.kurtosis(x, bias=False)

    fig = plt.figure(figsize=(11.0, 5.6))
    gs = GridSpec(
        2,
        2,
        figure=fig,
        width_ratios=[1.38, 1.0],
        height_ratios=[1.0, 1.0],
        left=0.062,
        right=0.972,
        top=0.935,
        bottom=0.095,
        wspace=0.30,
        hspace=0.46,
    )

    # ---------------------------------------------------------- (a) 直方图
    ax1 = fig.add_subplot(gs[:, 0])
    counts, bins, _ = ax1.hist(
        x,
        bins=20,
        density=True,
        color=BAR_FACE,
        edgecolor=BAR_EDGE,
        linewidth=0.9,
        zorder=2,
    )
    grid_x = np.linspace(x.min() - 0.06 * np.ptp(x), x.max() + 0.06 * np.ptp(x), 400)
    ax1.plot(
        grid_x,
        stats.norm.pdf(grid_x, mu, sd),
        color=CURVE,
        linewidth=1.8,
        zorder=3,
        label="Normal fit",
    )
    ax1.set_xlim(grid_x[0], grid_x[-1])
    ax1.set_ylim(0, counts.max() * 1.16)
    ax1.set_xlabel("Value")
    ax1.set_ylabel("Density")
    ax1.set_title("Histogram", pad=8)
    ax1.grid(True, color="#E6E6E6", linewidth=0.7, zorder=0)
    ax1.set_axisbelow(True)

    txt = "\n".join(
        [
            f"$n$ = {n}",
            f"Mean = {mu:.4f}",
            f"Median = {np.median(x):.4f}",
            f"Std Dev = {sd:.4f}",
            f"Skew = {skew:.3f}",
            f"Kurt = {kurt:.3f}",
            f"$W$ = {w_stat:.4f}",
            f"$p$ = {w_p:.2e}",
        ]
    )
    ax1.text(
        0.972,
        0.955,
        txt,
        transform=ax1.transAxes,
        ha="right",
        va="top",
        fontsize=8.6,
        linespacing=1.42,
        bbox=dict(boxstyle="round,pad=0.42", facecolor="white", edgecolor="#D0D0D0", linewidth=0.7),
        zorder=5,
    )

    # ---------------------------------------------------------- (b) Q-Q 图
    ax2 = fig.add_subplot(gs[0, 1])
    (osm, osr), _ = stats.probplot(x, dist="norm")
    ax2.plot(osm, osr, "o", markersize=3.0, markerfacecolor=POINT, markeredgecolor=POINT,
             alpha=0.85, zorder=3)
    ax2.plot(osm, mu + sd * osm, color=REF, linewidth=1.1, linestyle="--", zorder=2)
    ax2.set_xlim(osm[0] - 0.15, osm[-1] + 0.15)
    ax2.set_ylim(-3.0, x.max() * 1.08)
    ax2.set_xlabel("Theoretical quantiles")
    ax2.set_ylabel("Sample quantiles")
    ax2.set_title("Normal Q-Q plot", pad=8)
    ax2.grid(True, color="#EDEDED", linewidth=0.7, zorder=0)
    ax2.set_axisbelow(True)

    # ---------------------------------------------------------- (c) P-P 图
    ax3 = fig.add_subplot(gs[1, 1])
    emp = (np.arange(1, n + 1) - 0.375) / (n + 0.25)  # Blom 位置
    theo = stats.norm.cdf((np.sort(x) - mu) / sd)
    ax3.plot(theo, emp, "o", markersize=3.0, markerfacecolor=POINT, markeredgecolor=POINT,
             alpha=0.85, zorder=3)
    ax3.plot([0, 1], [0, 1], color=REF, linewidth=1.1, linestyle="--", zorder=2)
    ax3.set_xlim(-0.02, 1.02)
    ax3.set_ylim(-0.02, 1.02)
    ax3.set_xlabel("Theoretical cumulative probability")
    ax3.set_ylabel("Empirical cumulative probability")
    ax3.set_title("Normal P-P plot", pad=8)
    ax3.grid(True, color="#EDEDED", linewidth=0.7, zorder=0)
    ax3.set_axisbelow(True)

    # 面板标签
    for ax, tag in ((ax1, "a"), (ax2, "b"), (ax3, "c")):
        ax.text(0.0, 1.015, tag, transform=ax.transAxes, ha="left", va="bottom",
                fontsize=13, fontweight="bold", color="#1A1A1A")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(f"{OUT}.png", dpi=300)
    fig.savefig(f"{OUT}.pdf")
    fig.savefig(f"{OUT}.svg")
    fig.savefig(f"{OUT}.tif", dpi=300, pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)

    # PNG / TIFF 去 alpha，统一 RGB + 300 dpi
    for suffix, kw in ((".png", {"dpi": (300, 300)}), (".tif", {"compression": "tiff_lzw", "dpi": (300, 300)})):
        with Image.open(f"{OUT}{suffix}") as im:
            if im.mode != "RGB":
                im.convert("RGB").save(f"{OUT}{suffix}", **kw)

    print(f"n={n}  mean={mu:.4f}  median={np.median(x):.4f}  sd={sd:.4f}")
    print(f"skew={skew:.4f}  kurt={kurt:.4f}  W={w_stat:.6f}  p={w_p:.4e}")
    print("saved:", *[f"{OUT}{s}" for s in (".png", ".pdf", ".svg", ".tif")], sep="\n  ")


if __name__ == "__main__":
    main()
