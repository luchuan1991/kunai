# -*- coding: utf-8 -*-
"""
山脊图（ridgeline / joyplot）：12 个月的平均气温核密度，填充色按温度映射 Spectral 色带
输入：data/charts/box_violin/山脊图宽数据.xlsx（宽）或 data/charts/box_violin/山脊图长数据.xlsx（长）
输出：figures/山脊图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Polygon
from PIL import Image
from scipy.stats import gaussian_kde

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "山脊图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------ 数据（宽 → 长）
wide = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "山脊图宽数据.xlsx")
MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]
DATA = {m: wide[m].dropna().to_numpy(float) for m in MONTHS}

# ------------------------------------------------------------------ 版式常量
XMIN, XMAX = -17.5, 98.75           # 与色标范围一致（数据外扩后）
XTICKS = [0, 25, 50, 75, 100]
ROW_GAP = 1.0                       # 每条山脊的基线间距（y 单位）
RIDGE_H = 2.55                      # 最大密度对应的高度（× 间距）
C_LINE = "#4A4A4A"

SPECTRAL = ["#5E4FA2", "#3288BD", "#66C2A5", "#ABDDA4", "#E6F598",
            "#FFFFBF", "#FEE08B", "#FDAE61", "#F46D43", "#D53E4F", "#9E0142"]
CMAP = LinearSegmentedColormap.from_list("spectral_platform", SPECTRAL)
NORM = Normalize(vmin=XMIN, vmax=XMAX)

FIG_W, FIG_H = 7.0, 5.75
AX_L, AX_B, AX_W, AX_H = 0.215, 0.078, 0.600, 0.852

fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")
ax = fig.add_axes([AX_L, AX_B, AX_W, AX_H])
ax.set_xlim(XMIN, XMAX)
ax.set_ylim(-0.55, 11 * ROW_GAP + RIDGE_H + 0.55)
for sp in ax.spines.values():
    sp.set_visible(False)

# 竖直网格
for t in XTICKS:
    ax.add_line(plt.Line2D([t, t], [-0.55, 11 * ROW_GAP + RIDGE_H + 0.55],
                           color="#EFEFEF", lw=0.85, zorder=0))

grad = CMAP(NORM(np.linspace(XMIN, XMAX, 900)))[None, :, :]

for i, m in enumerate(MONTHS):
    y0 = (11 - i) * ROW_GAP
    v = DATA[m]
    # R 的 bw.nrd0：0.9·min(sd, IQR/1.34)·n^(-0.2)，比 scipy 默认（用 sd）窄约 25%
    _bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=_bw / np.sqrt(np.var(v, ddof=1)))
    lo, hi = max(XMIN, v.min() - 3 * float(np.sqrt(kde.covariance[0, 0]))), \
        min(XMAX, v.max() + 3 * float(np.sqrt(kde.covariance[0, 0])))
    gx = np.linspace(lo, hi, 900)
    dens = kde(gx)
    keep = dens > 0.008 * dens.max()          # 掐掉视觉上不存在的尾部
    gx, dens = gx[keep], dens[keep]
    h = dens / dens.max() * RIDGE_H
    xs = np.r_[gx, gx[::-1]]
    ys = np.r_[y0 + h, np.full_like(gx, y0)[::-1]]
    poly = Polygon(np.c_[xs, ys], closed=True, fc="none", ec="none", zorder=2 + i * 0.1)
    ax.add_patch(poly)
    im = ax.imshow(grad, extent=[XMIN, XMAX, y0, y0 + RIDGE_H], aspect="auto",
                   origin="lower", interpolation="bilinear", zorder=2 + i * 0.1)
    im.set_clip_path(poly)
    # 曲线描边（只画山脊上沿）
    ax.add_line(plt.Line2D(gx, y0 + h, color="#1A1A1A", lw=0.75, zorder=2 + i * 0.1 + 0.05))

# 基线（画在所有填充之上）
for i in range(len(MONTHS)):
    y0 = (11 - i) * ROW_GAP
    ax.add_line(plt.Line2D([XMIN, XMAX], [y0, y0], color=C_LINE, lw=0.85, zorder=40 + i * 0.1))

# x 轴
ax.set_xticks(XTICKS)
ax.set_xticklabels([f"{t:g}" for t in XTICKS], family="Arial", fontsize=9.0, color="#333333")
ax.tick_params(axis="x", length=3, width=0.8, color="#8A8A8A", pad=4,
               bottom=True, top=False)
ax.set_xlabel("Mean Temperature [F]", family="Arial", fontsize=9.2, color="#333333", labelpad=5)

# y 轴（月份标签）
ax.set_yticks([(11 - i) * ROW_GAP for i in range(len(MONTHS))])
ax.set_yticklabels(MONTHS, family="Arial", fontsize=9.6, color="#222222")
ax.tick_params(axis="y", length=0, pad=5)

# 竖排 "Month"
fig.text(AX_L - 0.148, AX_B + AX_H * 0.55, "Month", rotation=90,
         family="Arial", fontsize=9.2, color="#333333", ha="center", va="center")

# ------------------------------------------------------------------ 色标（图外右侧）
cax = fig.add_axes([0.845, AX_B + 0.364 * AX_H, 0.021, 0.156 * AX_H])
cb = matplotlib.colorbar.ColorbarBase(cax, cmap=CMAP, norm=NORM, orientation="vertical")
cb.set_ticks([0, 25, 50, 75])
cb.ax.tick_params(labelsize=8.0, length=0, pad=4, colors="#333333")
cb.ax.set_yticklabels([f"{t:g}" for t in [0, 25, 50, 75]], family="Arial")
cb.outline.set_visible(False)
fig.text(0.845, AX_B + 0.535 * AX_H, "Temp. [F]", family="Arial", fontsize=8.6, color="#1A1A1A", va="bottom")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "山脊图.pdf", facecolor="white")
fig.savefig(OUT / "山脊图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "山脊图.png", dpi=(300, 300))
im.save(OUT / "山脊图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for m in MONTHS:
    v = DATA[m]
    print(f"{m:10s} n={len(v):2d} mean={v.mean():5.1f} min={v.min():4.1f} max={v.max():4.1f}")
