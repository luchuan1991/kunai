# -*- coding: utf-8 -*-
"""
分布图（half-eye + box + rug）：每行 = 核密度（上）+ 箱线（中）+ 数据短线（下）
输入：data/charts/box_violin/分布图.xlsx（每列一组，允许缺失）
输出：figures/分布图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Circle
from PIL import Image
from scipy.stats import gaussian_kde

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "分布图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "分布图.xlsx")
COLS = list(df.columns)[::-1]          # 平台自上而下 E→A（表里 A 在最左）

XMIN, XMAX = -60, 150
XT = np.arange(-60, 151, 30)
H_DENS, H_RUG = 0.62, 0.16             # 相对行距的密度高度 / 短线长度
BOX_T = 0.038                          # 箱体厚度
MED_S = 176.0                           # 中位数圆点面积（pt²）

C_FILL = "#B6B6B6"
C_RUG = "#7D7D7D"
C_AXIS = "#3F3F3F"
C_GRID = "#E3E9F2"

fig = plt.figure(figsize=(6.05, 6.45), facecolor="white")
ax = fig.add_axes([0.125, 0.088, 0.855, 0.885])
ax.set_xlim(XMIN, XMAX)
ax.set_ylim(-0.42, len(COLS) - 1 + H_DENS + 0.30)

for t in XT:
    ax.add_line(Line2D([t, t], [-0.42, len(COLS) - 1 + H_DENS + 0.30],
                       color=C_GRID, lw=0.7, zorder=0))

for i, c in enumerate(COLS):
    y0 = len(COLS) - 1 - i
    v = df[c].dropna().to_numpy(float)

    # 核密度（基线以上）
    bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=bw / np.sqrt(np.var(v, ddof=1)))
    gx = np.linspace(max(XMIN, v.min() - 3 * bw), min(XMAX, v.max() + 3 * bw), 400)
    d = kde(gx)
    h = d / d.max() * H_DENS
    ax.fill_between(gx, y0, y0 + h, color=C_FILL, lw=0, zorder=2)

    # 箱线：须（1.5 IQR）+ 箱体 + 中位数圆点
    q1, q2, q3 = np.percentile(v, [25, 50, 75])
    iqr = q3 - q1
    lo, hi = max(v.min(), q1 - 1.5 * iqr), min(v.max(), q3 + 1.5 * iqr)
    ax.add_line(Line2D([lo, hi], [y0, y0], color="#111111", lw=0.75, zorder=4))
    ax.add_patch(plt.Rectangle((q1, y0 - BOX_T / 2), q3 - q1, BOX_T,
                               fc="black", ec="black", lw=0, zorder=5))
    ax.scatter([q2], [y0], s=MED_S, c="black", edgecolors="none", zorder=6,
               clip_on=False)

    # 数据短线（基线以下）
    for xv in v:
        ax.add_line(Line2D([xv, xv], [y0 - 0.05, y0 - 0.05 - H_RUG],
                           color=C_RUG, lw=0.7, zorder=3))

# ------------------------------------------------------------------ 轴
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(C_AXIS)
    ax.spines[s].set_linewidth(0.9)
ax.set_xticks(XT)
ax.set_xticklabels([f"{t:g}" for t in XT], family="Arial", fontsize=7.0, color="#222222")
ax.set_yticks(list(range(len(COLS))))
ax.set_yticklabels(list(df.columns), family="Arial", fontsize=7.2, color="#222222")
ax.tick_params(axis="x", length=3.2, width=0.9, color=C_AXIS, pad=4)
ax.tick_params(axis="y", length=3.2, width=0.9, color=C_AXIS, pad=3)
ax.set_xlabel("X", family="Arial", fontsize=8.0, color="#222222", labelpad=5)
ax.set_ylabel("Y", family="Arial", fontsize=8.0, color="#222222", labelpad=8)

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "分布图.pdf", facecolor="white")
fig.savefig(OUT / "分布图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "分布图.png", dpi=(300, 300))
im.save(OUT / "分布图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for c in df.columns:
    v = df[c].dropna()
    print(f"{c}  n={len(v):2d} med={v.median():5.1f} IQR={np.percentile(v,25):5.1f}-"
          f"{np.percentile(v,75):5.1f} min={v.min():.0f} max={v.max():.1f}")
