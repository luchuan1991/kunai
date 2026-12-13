#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""鱼头相关性热图（相关矩阵旋转 45° 的菱形气泡图）平台卡片复现

版式还原自平台截图（坐标即截图像素，S 为缩放系数）：
  - 严格下三角（不含对角线）的每个 (i,j) 映射到 45° 格点：
        x = XA + (i-j)*W,  y = YA + (i+j)*W
    菱形边长满足半对角 = W，因此对角相邻的菱形正好共边，拼成"鱼头"轮廓
  - 圆半径 26px，填充 = 色阶(r) 以 alpha 0.82 叠白（与截图逐点吻合）
  - 左侧 7 条水平引线（每 2W 一条）把 6 个变量名夹在中间
  - 右侧色条标题 cor，刻度 1 / 0.5 / 0 / -0.5 / -1

用法：
  python fishhead_corr_plot.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Circle, Polygon

# 色阶：采样自平台色条（r=-1 深蓝 → r=+1 深红）
STOPS = [
    (0.00, "#323896"), (0.05, "#444BA0"), (0.10, "#565EAA"), (0.15, "#6871B4"),
    (0.20, "#7781BC"), (0.25, "#8894C6"), (0.30, "#9AA7D0"), (0.35, "#ACBBDA"),
    (0.40, "#BECEE4"), (0.45, "#CFE1EE"), (0.50, "#E0F1F6"), (0.55, "#DFE0E4"),
    (0.60, "#DECCCE"), (0.65, "#DDB9BA"), (0.70, "#DCA5A4"), (0.75, "#DB918F"),
    (0.80, "#DA7D79"), (0.85, "#D96C67"), (0.90, "#D95953"), (0.95, "#D8453D"),
    (1.00, "#D7342C"),
]
CMAP = LinearSegmentedColormap.from_list("platform_cor", STOPS, N=512)
ALPHA = 0.82      # 圆填充叠白比例（反解值）

W = 50.4          # 格点间距
XA, YA = 206.3, 206.4
HALF = 50.4       # 菱形半对角 → 对角相邻共边
R = 26.0          # 圆半径
S = 0.011         # inch / px
FS = 5.6


def draw(data: Path, out_base: Path, method: str = "pearson"):
    df = pd.read_excel(data)
    names = list(df.columns)
    r = df.corr(method=method).values
    n = len(names)

    x_lo, x_hi = 40.0, 700.0
    y_lo, y_hi = 132.0, 790.0
    fig = plt.figure(figsize=((x_hi - x_lo) * S, (y_hi - y_lo) * S), dpi=300,
                     facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(y_hi, y_lo)
    ax.axis("off")
    ax.set_aspect("equal")

    norm = Normalize(-1, 1)

    def diamond(cx, cy, fill="white", lw=0.7):
        ax.add_patch(Polygon(
            [(cx - HALF, cy), (cx, cy - HALF), (cx + HALF, cy), (cx, cy + HALF)],
            closed=True, facecolor=fill, edgecolor="black", linewidth=lw, zorder=1))

    # 两端"鱼嘴"斜线段：把首/末格子的顶点接回引线，轮廓才闭合
    ax.plot([XA + W, XA], [YA, YA - W], color="black", lw=0.7,
            solid_capstyle="butt", zorder=1)
    ax.plot([XA + W, XA], [YA + (2 * n - 2) * W, YA + (2 * n - 1) * W],
            color="black", lw=0.7, solid_capstyle="butt", zorder=1)

    # ---------- 菱形 + 圆 ----------
    for i in range(n):
        for j in range(i):                      # 严格下三角
            cx = XA + (i - j) * W
            cy = YA + (i + j) * W
            diamond(cx, cy)
            ax.add_patch(Circle((cx, cy), R, facecolor=CMAP(norm(r[i, j])),
                                edgecolor="none", alpha=ALPHA, zorder=2))

    # ---------- 左侧引线与变量名 ----------
    for v in range(n + 1):                      # 7 条线
        y = YA + (2 * v - 1) * W
        ax.plot([69, XA], [y, y], color="black", lw=0.7,
                solid_capstyle="butt", zorder=1)
    for v in range(n):
        y = YA + 2 * v * W
        ax.text(134, y, names[v], ha="center", va="center",
                fontsize=FS, color="black", family="Arial")

    # ---------- 色条 ----------
    cbx, cbw = 610.0, 21.0
    cby, cbh = 390.0, 137.0
    grad = np.linspace(1, 0, 512).reshape(-1, 1)
    ax.imshow(grad, cmap=CMAP, vmin=0, vmax=1, aspect="auto",
              extent=(cbx, cbx + cbw, cby + cbh, cby), origin="upper", zorder=2)
    ax.text(cbx, cby - 26, "cor", ha="left", va="center", fontsize=FS + 0.6,
            color="black", family="Arial")
    for v in (1, 0.5, 0, -0.5, -1):
        yy = cby + cbh * (1 - v) / 2
        ax.plot([cbx + cbw, cbx + cbw + 4], [yy, yy], color="#555555",
                lw=0.5, solid_capstyle="butt")
        ax.text(cbx + cbw + 7, yy, f"{v:g}".replace("-", "\u2212"),
                ha="left", va="center", fontsize=FS, color="black",
                family="Arial")

    out_base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(out_base.with_suffix(".pdf"), facecolor="white")
    fig.savefig(out_base.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    Image.open(out_base.with_suffix(".png")).convert("RGB").save(
        out_base.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="pearson",
                    choices=["pearson", "spearman", "kendall"])
    a = ap.parse_args()
    draw(Path("data/correlation_network/鱼头相关性热图.xlsx"),
         Path("figures/鱼头相关性热图_平台复现/鱼头相关性热图"), a.method)
    print("saved -> figures/鱼头相关性热图_平台复现/")


if __name__ == "__main__":
    main()
