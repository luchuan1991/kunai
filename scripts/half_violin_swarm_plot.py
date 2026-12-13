# -*- coding: utf-8 -*-
"""
半面小提琴图：左侧蜂群散点 + 右侧半面核密度 + 均值±SD 误差棒
输入：data/charts/box_violin/半面小提琴图.xlsx（首列性别，其余列每列一个分类）
输出：figures/半面小提琴图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon
from PIL import Image
from scipy.stats import gaussian_kde

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "半面小提琴图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "半面小提琴图.xlsx")
GCOL = df.columns[0]
COLS = [c for c in df.columns if c != GCOL]
LABEL = {"T": "Activated.T", "HSC": "HSC", "pDC": "pDC", "NK": "NK", "ive.T": "Naive.T"}
COL = ["#5597C2", "#0B817E", "#AA817C", "#E23D28", "#F3A22E"]

YMAX = 120
H_VIOL = 0.255
SW_W = 0.052
RNG = np.random.default_rng(11)

fig = plt.figure(figsize=(6.3, 5.7), facecolor="white")
ax = fig.add_axes([0.10, 0.105, 0.885, 0.865])
ax.set_xlim(0.45, len(COLS) + 0.55)
ax.set_ylim(0, YMAX)


def swarm(v, width, ymax):
    order = np.argsort(v)
    vs = v[order]
    step = ymax * 0.008
    bins = np.floor((vs - vs.min()) / step).astype(int)
    offs = np.zeros(len(vs))
    for b in np.unique(bins):
        idx = np.where(bins == b)[0]
        for j, ii in enumerate(idx):
            k = (j + 1) // 2
            offs[ii] = (0 if j == 0 else (k if j % 2 else -k)) * (width / 2.4)
    out = np.zeros(len(v))
    out[order] = np.clip(offs, -width, width)
    return out


for i, col in enumerate(COLS):
    xc = i + 1
    v = df[col].dropna().to_numpy(float)
    c = COL[i]

    # 半面小提琴（平边在 xc，向右鼓出）
    bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=bw / np.sqrt(np.var(v, ddof=1)))
    g = np.linspace(0, YMAX, 400)
    d = kde(g)
    d = d / d.max() * H_VIOL
    k = max(4, int(0.09 * len(g)))
    d[:k] *= np.linspace(0, 1, k)
    d[-k:] *= np.linspace(1, 0, k)
    ax.add_patch(Polygon(np.c_[np.r_[xc + d, np.full_like(g, xc)[::-1]], np.r_[g, g[::-1]]],
                         closed=True, fc=c, ec=c, lw=0.55, alpha=0.72, zorder=2))

    # 蜂群
    ax.scatter(xc - 0.17 + swarm(v, SW_W, YMAX), v, s=4, facecolor=c,
               edgecolor="none", alpha=0.85, zorder=3)

    # 均值 ± SD
    m, sd = v.mean(), v.std(ddof=1)
    ax.add_line(Line2D([xc, xc], [max(0, m - sd), m + sd], color="#111111", lw=1.2, zorder=5))
    ax.scatter([xc], [m], s=20, c="#111111", edgecolors="none", zorder=6)

ax.set_xticks(range(1, len(COLS) + 1))
ax.set_xticklabels([LABEL[c] for c in COLS], family="Arial", fontsize=6.7, color="#333333")
ax.set_yticks(np.arange(0, YMAX + 1, 30))
ax.set_yticklabels([f"{t:g}" for t in np.arange(0, YMAX + 1, 30)],
                   family="Arial", fontsize=7.6, color="#333333")
ax.tick_params(axis="both", length=3.0, width=0.8, color="#6E6E6E", pad=3)
for sp in ax.spines.values():
    sp.set_color("#5F5F5F")
    sp.set_linewidth(0.85)
ax.grid(axis="y", color="#E9EDF5", lw=0.8, zorder=0)
ax.set_axisbelow(True)

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "半面小提琴图.pdf", facecolor="white")
fig.savefig(OUT / "半面小提琴图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "半面小提琴图.png", dpi=(300, 300))
im.save(OUT / "半面小提琴图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for c in COLS:
    v = df[c].dropna()
    print(f"{LABEL[c]:12s} n={len(v):3d} mean={v.mean():5.1f}±{v.std(ddof=1):4.1f} "
          f"med={v.median():5.1f}")
