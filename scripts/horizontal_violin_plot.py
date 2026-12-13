# -*- coding: utf-8 -*-
"""
横版小提琴图（horizontal violin / 核密度镜像）
平台卡片复现：每列一组数据，按列顺序自上而下排列（最后一列在最上），
小提琴为核密度镜像后的形状，宽度表示密度。无箱线、无中位线、无水平基线。

几何与配色均按截图像素反解：
  x 轴 [-17, 120]，刻度 -17/0/30/60/90/120，0 位于网格线 x=158px，4.287 px/单位
  行间距 95.5px；小提琴最大全高 62~79px（占行距 0.65~0.83），本图统一 0.74
  仅竖直网格 #E9EDF4，无外框、无轴线、无刻度线
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde
from PIL import Image
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "charts" / "box_violin" / "横版小提琴图.xlsx"
OUT = ROOT / "figures" / "横版小提琴图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(DATA)
COLS = list(df.columns)

COL = {
    "小学": "#E84C74",
    "初中": "#6C6CFE",
    "高中": "#BD67D0",
    "大学": "#4ECA4E",
    "博士": "#FF4C79",
}

XMIN, XMAX = -17.0, 120.0
XTICKS = [-17, 0, 30, 60, 90, 120]
HALF = 0.37                      # 小提琴最大半高（行距 = 1）
GRID_C = "#E9EDF4"

ROWS = COLS[::-1]                # 最后一列在最上：博士→大学→高中→初中→小学

fig = plt.figure(figsize=(6.8, 5.2), facecolor="white")
ax = fig.add_axes([0.092, 0.085, 0.822, 0.885])

ax.set_xlim(XMIN, XMAX)
ax.set_ylim(len(ROWS) - 1 + 0.47, -0.47)     # y 轴翻转：第 0 行在最上
ax.set_yticks(list(range(len(ROWS))))
ax.set_yticklabels(ROWS, family="Microsoft YaHei", fontweight="bold",
                   fontsize=15.2, color="#000000")
ax.tick_params(axis="y", length=0, pad=7)
ax.set_xticks(XTICKS)
ax.set_xticklabels([f"{t:g}" for t in XTICKS], family="Arial",
                   fontsize=9.6, color="#111111")
ax.tick_params(axis="x", length=0, pad=8)
for sp in ax.spines.values():
    sp.set_visible(False)
ax.set_axisbelow(True)

for t in XTICKS:
    ax.add_line(Line2D([t, t], [-0.47, len(ROWS) - 1 + 0.47],
                       color=GRID_C, lw=1.4, zorder=0, solid_capstyle="butt"))

gx = np.linspace(XMIN, XMAX, 900)
for i, col in enumerate(ROWS):
    v = df[col].dropna().to_numpy(float)
    # R 的 bw.nrd0，与平台曲线的胖瘦一致
    bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=float(bw / np.sqrt(np.var(v, ddof=1))))
    d = np.asarray(kde(gx)).ravel()
    w = d / d.max() * HALF
    ax.fill_between(gx, i - w, i + w, color=COL[col], lw=0, zorder=2)

fig.savefig(OUT / "横版小提琴图.pdf", facecolor="white")
fig.savefig(OUT / "横版小提琴图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "横版小提琴图.png", dpi=(300, 300))
im.save(OUT / "横版小提琴图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()
print("size", im.size)

for col in COLS:
    v = df[col].dropna()
    print(f"{col} n={len(v):3d} mean={v.mean():5.1f}±{v.std(ddof=1):4.1f} "
          f"med={v.median():5.1f} range={v.min():.1f}-{v.max():.1f}")
