# -*- coding: utf-8 -*-
"""
豆荚图（pod plot）：每组上下两片密度 + 组均值短竖线 + 总体均值虚线
输入：data/charts/box_violin/豆荚图.xlsx（首列性别取前两类，其余列每列一个豆荚）
输出：figures/豆荚图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from PIL import Image
from scipy.stats import gaussian_kde, ttest_ind

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "豆荚图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "豆荚图.xlsx")
GCOL = df.columns[0]
SEX = list(dict.fromkeys(df[GCOL]))[:2]              # Female / Male
COLS = [c for c in df.columns if c != GCOL]
LABEL = {"T": "T", "HSC": "HSC", "pDC": "pDC", "NK": "NK", "ive.T": "Naive.T"}

C_UP, C_DN = "#4C4CE8", "#FF4C4C"
H = 0.36                      # 单片最大高度（行距 = 1）
XMIN, XMAX = -34, 136
XT = [0, 30, 60, 90, 120]

fig = plt.figure(figsize=(6.6, 5.4), facecolor="white")
ax = fig.add_axes([0.115, 0.10, 0.750, 0.865])
ax.set_xlim(XMIN, XMAX)
ax.set_ylim(-0.62, len(COLS) - 0.38)

allv = df[COLS].to_numpy(float)
DASH_X = float(np.nanmean(allv))
ax.add_line(Line2D([DASH_X, DASH_X], [-0.62, len(COLS) - 0.38], color="#CFCFCF",
                   lw=0.8, ls=(0, (3, 3)), zorder=0))

for i, col in enumerate(reversed(COLS)):
    y0 = len(COLS) - 1 - i
    for k, sex in enumerate(SEX):
        v = df.loc[df[GCOL] == sex, col].dropna().to_numpy(float)
        bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
            * len(v) ** (-0.2)
        kde = gaussian_kde(v, bw_method=bw / np.sqrt(np.var(v, ddof=1)))
        g = np.linspace(XMIN, XMAX, 600)
        d = kde(g)
        d = d / d.max() * H
        sgn = 1 if k == 0 else -1                # Female 上、Male 下
        ax.fill_between(g, y0, y0 + sgn * d, color=C_UP if k == 0 else C_DN,
                        lw=0, zorder=2)
    # 基线
    ax.add_line(Line2D([XMIN, XMAX], [y0, y0], color="#B5B5B5", lw=0.6, zorder=1))
    # 该列总体均值短竖线
    m = float(df[col].dropna().mean())
    ax.add_line(Line2D([m, m], [y0 - 0.34, y0 + 0.34], color="#111111", lw=1.6, zorder=5))

ax.set_yticks(range(len(COLS)))
ax.set_yticklabels([LABEL[c] for c in COLS], family="Arial",
                   fontsize=8.2, color="#222222")
ax.set_xticks(XT)
ax.set_xticklabels([f"{t:g}" for t in XT], family="Arial", fontsize=7.2, color="#555555")
ax.tick_params(axis="both", length=3.0, width=0.8, color="#7A7A7A", pad=3)
for sp in ax.spines.values():
    sp.set_color("#6E6E6E")
    sp.set_linewidth(0.8)
# 两端刻度（平台把轴端点也标出来）
ax.text(XMIN, -0.72, f"{XMIN:g}", ha="center", va="top", fontsize=7.2,
        family="Arial", color="#555555")
ax.text(XMAX, -0.72, f"{XMAX:g}", ha="center", va="top", fontsize=7.2,
        family="Arial", color="#555555")

leg = ax.legend(handles=[Line2D([], [], marker="s", ls="", markersize=6.5,
                               markerfacecolor=C_DN, markeredgecolor="none", label="Male"),
                         Line2D([], [], marker="s", ls="", markersize=6.5,
                               markerfacecolor=C_UP, markeredgecolor="none", label="Female")],
                loc="center left", bbox_to_anchor=(1.005, 0.50), frameon=False,
                fontsize=7.4, handletextpad=0.4, labelspacing=0.35, borderpad=0.1)
for t in leg.get_texts():
    t.set_family("Arial")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "豆荚图.pdf", facecolor="white")
fig.savefig(OUT / "豆荚图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "豆荚图.png", dpi=(300, 300))
im.save(OUT / "豆荚图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size, "dash at", round(DASH_X, 2))
for col in COLS:
    a = df.loc[df[GCOL] == SEX[0], col].dropna()
    b = df.loc[df[GCOL] == SEX[1], col].dropna()
    p = ttest_ind(a, b).pvalue
    star = "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"
    print(f"{LABEL[col]:8s} n={len(a)}/{len(b)} F={a.mean():5.1f} M={b.mean():5.1f} "
          f"all={df[col].mean():5.1f} p={p:.3f} {star}")
