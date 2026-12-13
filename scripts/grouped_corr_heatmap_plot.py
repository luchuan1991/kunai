#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分组相关性热图（样本相关矩阵 + 分组注释条 + 白色分割线）平台卡片复现

版式还原自平台截图（坐标以截图像素为单位，S 为缩放系数）：
  - 70×70 相关矩阵，深蓝对角线；左侧/顶部各一条分组注释色带
  - 组与组之间画白色分割线（同时切开注释条与热图）
  - 行标签在右侧（水平），列标签在下方（旋转 90°，首字在远端）
  - 右侧竖直色条（1 → 0.6）+ group 图例

用法：
  python grouped_corr_heatmap_plot.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize, to_rgb
from matplotlib.patches import Rectangle

# 色阶：直接采样平台色条（1.0 深蓝 → 0.6 米白）
STOPS = [
    (0.0, "#F3F6E8"), (0.1, "#D7EEE0"), (0.2, "#BBE6D7"), (0.3, "#9FDFD0"),
    (0.4, "#83D7C7"), (0.5, "#68CEBF"), (0.6, "#5DB1B2"), (0.7, "#5192A5"),
    (0.8, "#457398"), (0.9, "#3A548A"), (1.0, "#2D357C"),
]
CMAP = LinearSegmentedColormap.from_list("platform_gnbu", STOPS, N=512)

GROUP_COLORS = {
    "Asia": "#387EB8",
    "Admix": "#974DA2",
    "Europe": "#E42120",
    "Africa": "#FF8000",
    "Madeira": "#4CAF48",
}

# ---- 版式常量（截图像素）----
S = 0.0125
X_STRIP, STRIP_W = 53.0, 7.0
X_HEAT = 63.0
CELL = 7.53
Y_TOPS, TOPSTRIP_H = 172.0, 8.0
Y_HEAT = 182.0
FS = 5.4


def draw(data_dir: Path, out_base: Path, draw_all_splits: bool = True):
    mat = pd.read_excel(data_dir / "correlation_network" / "分组相关性热图.xlsx").set_index("Gene")
    grp = pd.read_excel(data_dir / "correlation_network" / "分组相关性热图1.xlsx").set_index("Gene")
    labels = list(mat.index)
    groups = [grp.loc[s, "sample_group"] for s in labels]
    n = len(labels)
    vals = mat.loc[labels, labels].values.astype(float)

    vmin = np.floor(vals.min() * 10) / 10
    vmax = np.ceil(vals.max() * 10) / 10
    norm = Normalize(vmin, vmax)

    w = n * CELL
    x_lo, x_hi = 40.0, X_HEAT + w + 122
    y_lo, y_hi = 155.0, Y_HEAT + w + 62

    fig = plt.figure(figsize=((x_hi - x_lo) * S, (y_hi - y_lo) * S), dpi=300,
                     facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(y_hi, y_lo)
    ax.axis("off")

    # ---------- 热图 ----------
    ax.imshow(vals, cmap=CMAP, norm=norm, interpolation="nearest",
              extent=(X_HEAT, X_HEAT + w, Y_HEAT + w, Y_HEAT), zorder=1)

    # ---------- 分组注释条 ----------
    def segments():
        seg, start = [], 0
        for i in range(1, n + 1):
            if i == n or groups[i] != groups[start]:
                seg.append((start, i - 1, groups[start]))
                start = i
        return seg

    segs = segments()
    for a, b, g in segs:
        col = GROUP_COLORS.get(g, "#999999")
        ax.add_patch(Rectangle((X_STRIP, Y_HEAT + a * CELL), STRIP_W,
                               (b - a + 1) * CELL, facecolor=col,
                               edgecolor="none", zorder=2))
        ax.add_patch(Rectangle((X_HEAT + a * CELL, Y_TOPS), (b - a + 1) * CELL,
                               TOPSTRIP_H, facecolor=col, edgecolor="none",
                               zorder=2))

    # ---------- 白色分割线 ----------
    bounds = [i for i in range(1, n) if groups[i] != groups[i - 1]]
    if not draw_all_splits:
        bounds = bounds[:4]          # 平台实际只画了前 4 条
    for b in bounds:
        ax.plot([X_STRIP, X_HEAT + w], [Y_HEAT + b * CELL] * 2,
                color="white", lw=2.2, solid_capstyle="butt", zorder=6)
        ax.plot([X_HEAT + b * CELL] * 2, [Y_TOPS, Y_HEAT + w],
                color="white", lw=2.2, solid_capstyle="butt", zorder=6)

    # ---------- 标签 ----------
    for i, s in enumerate(labels):
        yc = Y_HEAT + CELL * (i + 0.5)
        ax.text(X_HEAT + w + 3, yc, s, ha="left", va="center",
                fontsize=FS, color="#1a1a1a", family="Arial")
    for j, s in enumerate(labels):
        xc = X_HEAT + CELL * (j + 0.5)
        ax.text(xc, Y_HEAT + w + 3, s, rotation=90, rotation_mode="anchor",
                ha="right", va="center", fontsize=FS, color="#1a1a1a",
                family="Arial")

    # ---------- 色条 ----------
    cbx, cby, cbw, cbh = X_HEAT + w + 61, Y_TOPS, 11.0, 101.0
    grad = np.linspace(1, 0, 512).reshape(-1, 1)
    ax.imshow(grad, cmap=CMAP, vmin=0, vmax=1, aspect="auto",
              extent=(cbx, cbx + cbw, cby + cbh, cby), origin="upper", zorder=2)
    step = 0.1
    t = vmax
    while t >= vmin - 1e-9:
        yy = cby + cbh * (vmax - t) / (vmax - vmin)
        ax.plot([cbx + cbw, cbx + cbw + 4], [yy] * 2, color="#555555",
                lw=0.5, solid_capstyle="butt")
        ax.text(cbx + cbw + 6, yy, f"{t:g}", ha="left", va="center",
                fontsize=FS, color="#1a1a1a", family="Arial")
        t -= step

    # ---------- group 图例 ----------
    lx, ly = cbx, cby + cbh + 20
    ax.text(lx, ly, "group", fontsize=FS + 0.6, color="#1a1a1a", family="Arial",
            ha="left", va="center")
    seen = []
    for g in groups:
        if g not in seen:
            seen.append(g)
    for k, g in enumerate(seen):
        yy = ly + 16 + k * 13
        ax.add_patch(Rectangle((lx, yy - 5.5), 11, 11,
                               facecolor=GROUP_COLORS.get(g, "#999999"),
                               edgecolor="none"))
        ax.text(lx + 15, yy, g, ha="left", va="center", fontsize=FS + 0.6,
                color="#1a1a1a", family="Arial")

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
    ap.add_argument("--platform-splits", action="store_true",
                    help="只画前 4 条分割线（与平台截图一致）")
    a = ap.parse_args()
    draw(Path("data"), Path("figures/分组相关性热图_平台复现/分组相关性热图"),
         draw_all_splits=not a.platform_splits)
    print("saved -> figures/分组相关性热图_平台复现/")


if __name__ == "__main__":
    main()
