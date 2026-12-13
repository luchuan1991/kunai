# -*- coding: utf-8 -*-
"""
多组小提琴图（grouped violin / dodge violin）
输入：data/charts/box_violin/小提琴图.xlsx
      第 1 列 = 分组（Female / Male，只取前两个），第 2 列起 = x 轴各分类
输出：figures/小提琴图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon, Rectangle
from PIL import Image
from scipy.stats import gaussian_kde

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "小提琴图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------ 数据
df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "小提琴图.xlsx")
grp_col = df.columns[0]
cats = list(df.columns[1:])
# 第 5 列在 xlsx 里被列宽截断成 "ive.T"，平台实际显示 Naive.T
cats_label = ["T", "HSC", "pDC", "NK", "Naive.T"]

groups = list(pd.unique(df[grp_col].dropna()))[:2]      # 平台只取前两个
GROUPS = [g for g in ("Female", "Male") if g in groups]
COL = {"Female": "#E84CE3", "Male": "#4ECA6E"}
EDGE = {k: tuple(int(round(c * 255 * 0.40)) / 255 for c in matplotlib.colors.to_rgb(v))
        for k, v in COL.items()}

# ------------------------------------------------------------------ 版式常量
YMIN, YMAX = -21.0, 127.0
YTICKS = [-21, 0, 30, 60, 90, 120, 127]
HALF_W = 0.196                 # 单个小提琴最大半宽（类别单位）
DODGE = 0.221                  # 组内偏移
BOX_W = 0.032                  # 箱体宽度
C_GRID = "#E7ECF4"
C_FRAME = "#434343"
C_WHISK = "#1A1A1A"
C_MED = "#CCCCCC"

fig = plt.figure(figsize=(7.2, 6.15), facecolor="white")
ax = fig.add_axes([0.098, 0.083, 0.868, 0.845])
ax.set_xlim(0.5, len(cats) + 0.5)
ax.set_ylim(YMIN, YMAX)

# 网格（仅水平）与边框
for t in YTICKS[1:-1]:
    ax.add_line(Line2D([0.5, len(cats) + 0.5], [t, t], color=C_GRID, lw=0.8, zorder=0))
for s in ax.spines.values():
    s.set_color(C_FRAME)
    s.set_linewidth(0.8)
ax.set_yticks(YTICKS)
ax.set_yticklabels([f"{t:g}" for t in YTICKS], fontsize=11.6, family="Arial", color="#333333")
ax.set_xticks(range(1, len(cats) + 1))
ax.set_xticklabels(cats_label, fontsize=8.2, family="Arial", color="#333333")
ax.tick_params(axis="y", which="both", length=3.2, width=0.8, color=C_FRAME, pad=3)
ax.tick_params(axis="x", which="both", length=3.2, width=0.8, color=C_FRAME, pad=5)


# 全局带宽（平台所有小提琴共用一个 bw，故尾部与峰宽一致）
_all = df[cats].to_numpy(float).ravel()
_all = _all[~np.isnan(_all)]
_bw_all = 0.9 * min(_all.std(ddof=1), (np.percentile(_all, 75) - np.percentile(_all, 25)) / 1.34) \
    * len(_all) ** (-0.2)


def violin(xc, v, col, edge):
    """画一个 violin + 黑箱线 + 灰中位点"""
    v = np.asarray(v, float)
    lo, hi = v.min(), v.max()
    bw = _bw_all * 1.35
    kde = gaussian_kde(v, bw_method=bw / np.sqrt(np.cov(v, ddof=1)))
    cut = 3.4 * bw
    grid = np.linspace(lo - cut, hi + cut, 700)
    w = kde(grid)
    w = w / w.max() * HALF_W
    # 两端补 0 宽度，让琴身在密度尾部收成尖
    grid = np.r_[grid[0] - 0.15 * bw, grid, grid[-1] + 0.15 * bw]
    w = np.r_[0.0, w, 0.0]
    ax.add_patch(Polygon(np.c_[np.r_[xc + w, (xc - w)[::-1]], np.r_[grid, grid[::-1]]],
                         closed=True, fc=col, ec=edge, lw=0.7,
                         joinstyle="round", zorder=2))
    q1, q3 = np.percentile(v, [25, 75])
    ax.add_patch(Rectangle((xc - BOX_W / 2, q1), BOX_W, q3 - q1,
                           fc="black", ec="black", lw=0, zorder=3))
    ax.add_line(Line2D([xc, xc], [lo, hi], color=C_WHISK, lw=0.7, zorder=3))
    ax.scatter([xc], [np.median(v)], s=13, c=C_MED, edgecolors="none", zorder=4)


for i, cat in enumerate(cats, start=1):
    for k, g in enumerate(GROUPS):
        v = df.loc[df[grp_col] == g, cat].dropna()
        if len(v) < 2:
            continue
        xc = i + (k - (len(GROUPS) - 1) / 2) * 2 * DODGE
        violin(xc, v, COL[g], EDGE[g])

# ------------------------------------------------------------------ 图例（绘图区上方、右对齐）
handles = [Rectangle((0, 0), 1, 1, fc=COL[g], ec="none") for g in GROUPS]
leg = ax.legend(handles, GROUPS, loc="lower right", bbox_to_anchor=(1.0, 1.002),
                ncol=len(GROUPS), frameon=False, fontsize=8.4,
                handlelength=1.05, handleheight=1.15, handletextpad=0.35,
                columnspacing=0.9, borderpad=0.0, borderaxespad=0.0)
for t in leg.get_texts():
    t.set_family("Arial")
    t.set_color("#333333")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "小提琴图.pdf", facecolor="white")
fig.savefig(OUT / "小提琴图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "小提琴图.png", dpi=(300, 300))
im.save(OUT / "小提琴图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for i, cat in enumerate(cats):
    for g in GROUPS:
        v = df.loc[df[grp_col] == g, cat].dropna()
        print(f"{cats_label[i]:8s} {g:6s} n={len(v):3d} med={v.median():5.1f} "
              f"IQR={np.percentile(v,25):.1f}-{np.percentile(v,75):.1f}")
