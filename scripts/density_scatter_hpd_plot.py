# -*- coding: utf-8 -*-
"""
密度散点图（2D KDE 概率等高线 50/80/95/99% + 散点）
输入：data/charts/box_violin/密度散点图.xlsx （species / bill_length_mm / bill_depth_mm）
输出：figures/密度散点图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from PIL import Image
from scipy.stats import gaussian_kde

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "密度散点图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "密度散点图.xlsx")
XCOL, YCOL, GCOL = "bill_length_mm", "bill_depth_mm", "species"
GROUPS = list(dict.fromkeys(df[GCOL]))                     # Adelie, Gentoo, Chinstrap
COL = {"Adelie": "#D6A276", "Gentoo": "#9E2CB1", "Chinstrap": "#7982D8"}
ALPHA = {0.50: 0.80, 0.80: 0.58, 0.95: 0.32, 0.99: 0.10}   # 概率 → 填充透明度

XLM, YLM = (30, 65), (12, 24)
XT = np.arange(30, 66, 5)
YT = np.arange(12, 25, 2)

FIG_W, FIG_H = 7.20, 5.00
AX_W, AX_H = 5.70 / FIG_W, 3.93 / FIG_H
AX_L, AX_B = 0.58 / FIG_W, 0.60 / FIG_H

fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")
ax = fig.add_axes([AX_L, AX_B, AX_W, AX_H])
ax.set_xlim(*XLM)
ax.set_ylim(*YLM)


def hpd(z, gx, gy, p):
    """返回包住 p 概率质量的最小密度阈值"""
    cell = (gx[1] - gx[0]) * (gy[1] - gy[0])
    v = np.sort(z.ravel())[::-1]
    c = np.cumsum(v) * cell
    i = int(np.searchsorted(c, p))
    return v[min(i, len(v) - 1)]


for g in GROUPS:
    s = df[df[GCOL] == g]
    x, y = s[XCOL].to_numpy(float), s[YCOL].to_numpy(float)
    kde = gaussian_kde(np.vstack([x, y]))
    bw = np.sqrt(np.diag(kde.covariance))
    gx = np.linspace(x.min() - 3 * bw[0], x.max() + 3 * bw[0], 320)
    gy = np.linspace(y.min() - 3 * bw[1], y.max() + 3 * bw[1], 320)
    GX, GY = np.meshgrid(gx, gy)
    z = kde(np.vstack([GX.ravel(), GY.ravel()])).reshape(GX.shape)

    ts = {p: hpd(z, gx, gy, p) for p in (0.50, 0.80, 0.95, 0.99)}
    levels = [ts[0.99], ts[0.95], ts[0.80], ts[0.50], z.max() * 1.0001]
    rgb = matplotlib.colors.to_rgb(COL[g])
    colors = [(rgb[0], rgb[1], rgb[2], ALPHA[p]) for p in (0.99, 0.95, 0.80, 0.50)]
    ax.contourf(GX, GY, z, levels=levels, colors=colors, antialiased=True, zorder=1)

for g in GROUPS:
    s = df[df[GCOL] == g]
    ax.scatter(s[XCOL], s[YCOL], s=13, facecolor=COL[g],
               edgecolor=matplotlib.colors.to_hex(tuple(c * 0.45 for c in matplotlib.colors.to_rgb(COL[g]))),
               linewidth=0.5, zorder=3)

# ---------------------------------------------------------------- 轴与网格
for t in XT:
    ax.add_line(Line2D([t, t], [YLM[0], YLM[1]], color="#E9EDF5", lw=0.75, zorder=0))
for t in YT:
    ax.add_line(Line2D([XLM[0], XLM[1]], [t, t], color="#E9EDF5", lw=0.75, zorder=0))
for sp in ax.spines.values():
    sp.set_color("#C9C9C9")
    sp.set_linewidth(0.8)
ax.set_xticks(XT)
ax.set_yticks(YT)
ax.set_xticklabels([f"{t:g}" for t in XT], fontsize=6.6, family="Arial", color="#333333")
ax.set_yticklabels([f"{t:g}" for t in YT], fontsize=6.6, family="Arial", color="#333333")
ax.tick_params(axis="both", length=2.2, width=0.7, color="#B8B8B8", pad=2.0)
ax.set_xlabel("bill_length_mm", fontsize=6.8, family="Arial", color="#333333", labelpad=3)
ax.set_ylabel("bill_depth_mm", fontsize=6.8, family="Arial", color="#333333", labelpad=3)

# ---------------------------------------------------------------- 图例（右侧两块）
lx = (AX_L + AX_W) + 0.14 / FIG_W
ty = AX_B + AX_H - 0.02 / FIG_H
fig.text(lx, ty, "species", fontsize=7.0, family="Arial", color="#1A1A1A", va="center")
for i, g in enumerate(GROUPS):
    yy = ty - (0.26 + i * 0.20) / FIG_H
    fig.add_artist(Line2D([lx + 0.06 / FIG_W], [yy], marker="o", markersize=6.2,
                          markeredgewidth=0, color=COL[g], transform=fig.transFigure))
    fig.text(lx + 0.20 / FIG_W, yy, g, fontsize=6.8, family="Arial",
             color="#333333", va="center")

py = ty - (1.05) / FIG_H
fig.text(lx, py, "probs", fontsize=7.0, family="Arial", color="#1A1A1A", va="center")
for i, (p, a) in enumerate([(0.99, 0.10), (0.95, 0.32), (0.80, 0.58), (0.50, 0.80)]):
    yy = py - (0.26 + i * 0.20) / FIG_H
    c = 1 - a * (1 - 0.15)                        # 灰阶示意：概率越低越深
    fig.patches.append(plt.Rectangle((lx + 0.02 / FIG_W, yy - 0.055 / FIG_H),
                                     0.115 / FIG_W, 0.11 / FIG_H, transform=fig.transFigure,
                                     fc=str(c), ec="none"))
    fig.text(lx + 0.20 / FIG_W, yy, f"{int(p*100)}%", fontsize=6.8, family="Arial",
             color="#333333", va="center")

# ---------------------------------------------------------------- 输出
fig.savefig(OUT / "密度散点图.pdf", facecolor="white")
fig.savefig(OUT / "密度散点图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "密度散点图.png", dpi=(300, 300))
im.save(OUT / "密度散点图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for g in GROUPS:
    s = df[df[GCOL] == g]
    print(f"{g:10s} n={len(s):3d} x {s[XCOL].min():.1f}-{s[XCOL].max():.1f} "
          f"y {s[YCOL].min():.1f}-{s[YCOL].max():.1f}")
