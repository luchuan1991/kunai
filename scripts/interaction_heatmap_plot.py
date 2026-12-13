#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""互作热图（双热图 + 中间互作连线）平台卡片复现

版式还原自平台截图（坐标以截图像素为单位，S 为缩放系数）：
  - 左热图：列标签在顶部（竖排），行标签在右侧（左对齐，带刻度短线）
  - 右热图：行标签在左侧（右对齐），列标签同样在顶部
  - 中间：源基因节点列 / 靶基因节点列，紫色直线连接，节点 = 深蓝填充 + 紫罗兰描边
  - 右侧：胶囊形竖直色条，仅标注两端（上 3、下 -2），±0.5 处有白色小刻度

用法：
  python interaction_heatmap_plot.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import FancyBboxPatch, Rectangle

# 色阶：直接从平台色条上采样（下红 → 上蓝）
STOPS = [
    (0.0, "#D42218"), (0.1, "#E76740"), (0.2, "#F69958"), (0.3, "#F5BD83"),
    (0.4, "#EAD8BE"), (0.5, "#DDF0F6"), (0.6, "#A0BFDB"), (0.7, "#648EC1"),
    (0.8, "#4168AE"), (0.9, "#384FA0"), (1.0, "#313695"),
]
CMAP = LinearSegmentedColormap.from_list("platform_rdbu", STOPS, N=512)
VMIN, VMAX = -1.5, 2.5   # 由截图逐格反解得到的真实色阶（平台色条却印成 3 / -2）
NODE_FACE = "#30378F"
EDGE_COL = "#A82DF0"
LAB_COL = "#5c5c6e"

# ---- 版式常量（截图像素）----
X0, Y0 = 48.0, 325.0
CW, CH = 17.9, 12.52
GAPW = 299.0
S = 0.0112          # inch per px
FS = 6.8


def draw(data_dir: Path, out_base: Path, platform_labels: bool = False):
    # 平台把行序上下翻转显示（末行在最上），这里统一反转
    left = pd.read_excel(data_dir / "correlation_network" / "互作热图.xlsx").set_index("name").iloc[::-1]
    right = pd.read_excel(data_dir / "correlation_network" / "互作热图2.xlsx").set_index("name").iloc[::-1]
    edges = pd.read_excel(data_dir / "correlation_network" / "互作热图1.xlsx")

    nr = left.shape[0]
    nc = left.shape[1]
    w = nc * CW
    X2 = X0 + w + GAPW

    x_lo, x_hi = X0 - 18, X2 + w + 96
    y_lo, y_hi = Y0 - 85, Y0 + nr * CH + 8

    fig = plt.figure(figsize=((x_hi - x_lo) * S, (y_hi - y_lo) * S), dpi=300,
                     facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(y_hi, y_lo)
    ax.axis("off")

    norm = Normalize(VMIN, VMAX)

    # ---------- 两块热图 ----------
    for X, df in ((X0, left), (X2, right)):
        for i in range(nr):
            for j in range(nc):
                ax.add_patch(Rectangle((X + j * CW, Y0 + i * CH), CW, CH,
                                       facecolor=CMAP(norm(df.values[i, j])),
                                       edgecolor="none", lw=0))

    # ---------- 列标签（竖排，底端贴近热图）----------
    for X, df in ((X0, left), (X2, right)):
        for j, c in enumerate(df.columns):
            ax.text(X + CW * (j + 0.5), Y0 - 7, str(c), rotation=90,
                    rotation_mode="anchor", ha="left", va="center",
                    fontsize=FS, color=LAB_COL, family="Arial")
            ax.plot([X + CW * (j + 0.5)] * 2, [Y0 - 4.5, Y0 - 1],
                    color=LAB_COL, lw=0.5, solid_capstyle="butt")

    # ---------- 行标签 ----------
    for i, g in enumerate(left.index):
        yc = Y0 + CH * (i + 0.5)
        ax.plot([X0 + w + 1, X0 + w + 4.5], [yc] * 2,
                color=LAB_COL, lw=0.5, solid_capstyle="butt")
        ax.text(X0 + w + 6, yc, str(g), ha="left", va="center",
                fontsize=FS, color=LAB_COL, family="Arial")
    for i, g in enumerate(right.index):
        yc = Y0 + CH * (i + 0.5)
        ax.plot([X2 - 4.5, X2 - 1], [yc] * 2,
                color=LAB_COL, lw=0.5, solid_capstyle="butt")
        ax.text(X2 - 6, yc, str(g), ha="right", va="center",
                fontsize=FS, color=LAB_COL, family="Arial")

    # ---------- 中间互作网络 ----------
    cx = (X0 + w + X2) / 2
    nl, nrx = cx - 52, cx + 52
    row_l = {g: i for i, g in enumerate(left.index)}
    row_r = {g: i for i, g in enumerate(right.index)}
    pos_l = {g: (nl, Y0 + CH * (row_l[g] + 0.5)) for g in row_l}
    pos_r = {g: (nrx, Y0 + CH * (row_r[g] + 0.5)) for g in row_r}

    for _, e in edges.iterrows():
        if e.source in pos_l and e.target in pos_r:
            (x1, y1), (x2, y2) = pos_l[e.source], pos_r[e.target]
            ax.plot([x1, x2], [y1, y2], color=EDGE_COL, lw=1.5,
                    solid_capstyle="round", zorder=3)

    for g in set(edges.source) & set(pos_l):
        ax.scatter([pos_l[g][0]], [pos_l[g][1]], s=78, facecolor=NODE_FACE,
                   edgecolor=EDGE_COL, linewidth=1.6, zorder=5)
    for g in set(edges.target) & set(pos_r):
        ax.scatter([pos_r[g][0]], [pos_r[g][1]], s=78, facecolor=NODE_FACE,
                   edgecolor=EDGE_COL, linewidth=1.6, zorder=5)

    # ---------- 色条（胶囊形）----------
    cw_, ch_ = 20.0, 128.0
    cx0, cy0 = X2 + w + 38, Y0 + 107          # 左上角
    grad = np.linspace(1, 0, 512).reshape(-1, 1)
    im = ax.imshow(grad, extent=(cx0, cx0 + cw_, cy0 + ch_, cy0),
                   origin="upper", cmap=CMAP, vmin=0, vmax=1,
                   interpolation="bilinear", zorder=2)
    cap = FancyBboxPatch((cx0, cy0), cw_, ch_,
                         boxstyle=f"round,pad=0,rounding_size={cw_ / 2}",
                         facecolor="none", edgecolor="none")
    ax.add_patch(cap)
    im.set_clip_path(cap)

    for v in (-0.5, 0.5):
        yy = cy0 + ch_ * (VMAX - v) / (VMAX - VMIN)
        ax.plot([cx0 + 1.5, cx0 + 6.5], [yy] * 2, color="white", lw=1.1,
                solid_capstyle="butt", zorder=4)

    lab_max, lab_min = ("3", "-2") if platform_labels else (f"{VMAX:g}", f"−{abs(VMIN):g}")
    for v, txt in ((VMAX, lab_max), (VMIN, lab_min)):
        yy = cy0 + ch_ * (VMAX - v) / (VMAX - VMIN)
        ax.text(cx0 - 5, yy, txt, ha="right", va="center",
                fontsize=FS, color=LAB_COL, family="Arial")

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
    ap.add_argument("--platform-labels", action="store_true",
                    help="色条两端按截图印 3 / -2")
    a = ap.parse_args()
    draw(Path("data"), Path("figures/互作热图_平台复现/互作热图"),
         platform_labels=a.platform_labels)
    print("saved -> figures/互作热图_平台复现/")


if __name__ == "__main__":
    main()
