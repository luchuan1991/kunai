# -*- coding: utf-8 -*-
"""
矩阵柱状山峦图（ridge matrix + bar panel）—— CNS 复现图案例（Nat Commun 风格）
------------------------------------------------------------------------------
数据一 data/charts/box_violin/矩阵柱状山峦图.xlsx  ：Group + 8 个分面，每行一个观测的 Xβ（含缺失）
数据二 data/charts/box_violin/矩阵柱状山峦图1.xlsx ：Group + 8 个分面，每行一个组的比例（0~1，画成左侧小柱）

版式反解（1742x855 平台截图逐像素标定）：
  · 8 个分面等距堆叠，基线间距 73 px，最底一条基线即 x 轴线，无右/上边框。
  · 基线上方叠两条 KDE 密度（C=#F8766D、H=#00BFC4，α≈0.45，深灰细描边），
    每个分面按两组的最大密度统一缩放到 0.86 个分面高。
  · 左侧独立一栏（竖线分隔）画两根竖柱，高度 ∝ 比例；平台按 1.95 格/单位，
    本数据最大到 0.76，改为归一化到 0.92 格，避免柱子越过相邻分面。
  · x 轴刻度 -0.4~0.3 每 0.1 一格；分面名写在绘图区左上、基线之上。

数据处理：全表 517 个值中有 1 个 Axl/C = -1.17 的极端值（其余均在 -0.34~0.22），
会把坐标轴拉长 3 倍并把该分面密度摊平，故按 CLIP 截除并在终端提示。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "矩阵柱状山峦图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

CLIP = (-0.80, 0.30)

ridge = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "矩阵柱状山峦图.xlsx")
bar = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "矩阵柱状山峦图1.xlsx")
facets = list(ridge.columns[1:])
groups = ["C", "H"]
COL = {"C": "#F19C97", "H": "#A0DCDC"}

XMIN, XMAX = CLIP
BAR_X0, BAR_W, BAR_GAP = -0.785, 0.030, 0.006
SEP_X = -0.712
YMAX = 8.0
bar_max = float(bar[facets].to_numpy().max())
BAR_SCALE = 0.92 / bar_max

fig = plt.figure(figsize=(6.6, 7.7), facecolor="white")
ax = fig.add_axes([0.015, 0.03, 0.97, 0.95])
ax.set_xlim(-0.825, 0.44)
ax.set_ylim(-0.55, YMAX + 0.05)
ax.set_axis_off()

# ---------------------------------------------------------------- 基线与框
for i in range(int(YMAX)):          # 8 条基线，最上一条之上不封口
    ax.add_line(Line2D([XMIN, XMAX], [i, i], color="#3A3A3A", lw=0.8, zorder=2))
ax.add_line(Line2D([SEP_X, SEP_X], [0, YMAX], color="#3A3A3A", lw=0.8, zorder=2))
ax.add_line(Line2D([XMIN, XMIN], [0, YMAX], color="#3A3A3A", lw=0.8, zorder=2))

for t in np.round(np.arange(-0.8, 0.31, 0.1), 10):
    ax.text(t, -0.09, f"{round(t, 1) + 0.0:g}", ha="center", va="top", fontsize=7.6,
            family="Arial", color="#222222")
ax.text((XMIN + XMAX) / 2, -0.44, "Xβ", ha="center", va="top", fontsize=9,
        family="Arial", color="#222222")

# ---------------------------------------------------------------- 分面
grid = np.linspace(XMIN, XMAX, 400)
dropped = 0
for k, f in enumerate(facets):
    base = YMAX - 1 - k

    for j, g in enumerate(groups):
        v = float(bar.loc[bar.Group == g, f].iloc[0])
        ax.add_patch(Rectangle((BAR_X0 + j * (BAR_W + BAR_GAP), base), BAR_W,
                               BAR_SCALE * v, fc=COL[g], ec="none", zorder=1))

    dens = {}
    for g in groups:
        v = ridge.loc[ridge.Group == g, f].dropna().to_numpy(float)
        dropped += int(((v < CLIP[0]) | (v > CLIP[1])).sum())
        v = v[(v >= CLIP[0]) & (v <= CLIP[1])]
        dens[g] = gaussian_kde(v)(grid) if len(v) >= 3 and np.ptp(v) > 0 \
            else np.zeros_like(grid)
    peak = max(d.max() for d in dens.values()) or 1.0
    for g in groups:
        y = base + dens[g] / peak * 0.86
        ax.add_patch(Polygon(np.c_[np.r_[grid, grid[::-1]], np.r_[y, np.full_like(y, base)]],
                             closed=True, fc=COL[g], alpha=0.60, ec="#555555",
                             lw=0.6, zorder=3 if g == "C" else 4, joinstyle="round"))
    ax.text(SEP_X + 0.014, base + 0.90, f, ha="left", va="top", fontsize=7.4,
            family="Arial", color="#222222")

# ---------------------------------------------------------------- 图例
for j, g in enumerate(groups):
    ax.add_patch(Rectangle((0.335, YMAX / 2 - 0.10 - j * 0.28), 0.020, 0.18,
                           fc=COL[g], ec="none"))
    ax.text(0.372, YMAX / 2 - 0.01 - j * 0.28, g, ha="left", va="center",
            fontsize=8.2, family="Arial", color="#222222")

fig.savefig(OUT / "矩阵柱状山峦图.pdf", facecolor="white")
fig.savefig(OUT / "矩阵柱状山峦图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "矩阵柱状山峦图.png", dpi=(300, 300))
im.save(OUT / "矩阵柱状山峦图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("分面", len(facets), facets)
print(ridge.groupby("Group")[facets].count().to_string())
print("截除的越界值个数（仅用于出图）：", dropped)
print("柱状数据最大值 %.2f → 高度系数 %.2f 格/单位" % (bar_max, BAR_SCALE))
print("输出：", OUT)
