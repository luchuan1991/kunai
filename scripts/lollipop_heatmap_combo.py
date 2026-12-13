# -*- coding: utf-8 -*-
"""
棒棒糖组合热图：热图 + 顶部柱状图（列合计）+ 左侧棒棒糖（行合计）

平台卡片复现。几何按截图像素反解：
  单元格 13.07 × 18.92 px（宽:高 = 1:1.45），28 列 × 25 行
  柱状图：基线在热图上沿，0~350,000 对应 141.5 px；柱宽 = 0.77 个单元格
  棒棒糖：0 在热图左沿，300,000 对应 146.6 px（向右递减的轴）
  柱状图的 y 轴在热图右沿（标签在轴外侧、水平），棒棒糖的 x 轴在热图上沿
  （刻度线朝上、数字旋转 90°，平台的这个摆法原样保留）
配色：热图色带 0→#FDE8EA 到 vmax→#670672（逐像素取自图例色条，vmax = 数据最大值）
      柱 #FF4F81、棒 #8EC06C
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from PIL import Image
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "charts" / "heatmap" / "棒棒糖组合热图.xlsx"
OUT = ROOT / "figures" / "棒棒糖组合热图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(DATA).set_index("SP")
ROWS = list(df.index)
COLS = list(df.columns)
V = df.values.astype(float)
rowsum = V.sum(1)
colsum = V.sum(0)
VMAX = V.max()

C_BAR = "#FF4F81"
C_LOL = "#8EC06C"
C_EDGE = "#DFDAD9"

CMAP = LinearSegmentedColormap.from_list("pinkpurple", [
    (0.0000, "#FEF2F0"), (0.0345, "#FDEBEC"), (0.1330, "#FCD0DC"),
    (0.2315, "#FBB6CD"), (0.3300, "#F99BBC"), (0.4286, "#F881AE"),
    (0.5271, "#F2679F"), (0.6256, "#D45295"), (0.7241, "#B73E8C"),
    (0.8227, "#992982"), (0.9212, "#7C1479"), (1.0000, "#670672")])
NORM = Normalize(0, VMAX)

# --------------------------------------------------------------- 画布
CELL_W, CELL_H = 0.115, 0.166
nR, nC = V.shape
W_H, H_H = nC * CELL_W, nR * CELL_H
H_B = 141.5 / 18.92 * CELL_H          # 柱状图区高
W_L = 146.6 / 13.07 * CELL_W          # 棒棒糖区宽

FIG_W = 0.26 + W_L + W_H + 2.45
FIG_H = 0.42 + H_H + H_B + 0.62

L = (0.26 + W_L) / FIG_W
B = 0.42 / FIG_H
WH, HH = W_H / FIG_W, H_H / FIG_H
WB, HB = W_H / FIG_W, H_B / FIG_H
WL = W_L / FIG_W

fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")
axh = fig.add_axes([L, B, WH, HH])
axb = fig.add_axes([L, B + HH, WB, HB])
axl = fig.add_axes([L - WL, B, WL, HH])

# --------------------------------------------------------------- 热图
axh.set_xlim(0, nC)
axh.set_ylim(nR, 0)
axh.set_xticks([])
axh.set_yticks([])
for sp in axh.spines.values():
    sp.set_visible(False)
axh.pcolormesh(np.arange(nC + 1), np.arange(nR + 1), V, cmap=CMAP, norm=NORM,
               edgecolors=C_EDGE, linewidth=0.45)

# 列标签（旋转 90°）
for j, c in enumerate(COLS):
    axh.text(j + 0.5, nR + 0.45, c, rotation=90, ha="center", va="top",
             fontsize=6.7, family="Arial", color="#1A1A1A", clip_on=False)
# 行标签（右侧、水平）
for i, r in enumerate(ROWS):
    axh.text(nC + 0.55, i + 0.5, r.replace("_", "_"), ha="left", va="center",
             fontsize=11.2, family="Arial", color="#1A1A1A", clip_on=False)

# --------------------------------------------------------------- 柱状图
axb.set_xlim(0, nC)
axb.set_ylim(0, 350000)
axb.set_xticks([])
axb.set_yticks([])
for sp in axb.spines.values():
    sp.set_visible(False)
axb.bar(np.arange(nC) + 0.5, colsum, width=0.77, color=C_BAR,
        edgecolor="none", zorder=2)

# 柱状图 y 轴：在热图右沿，刻度朝左、数字在轴外
axb.add_line(Line2D([nC, nC], [0, 350000], color="#333333", lw=0.9,
                    clip_on=False, zorder=3))
for t in range(0, 350001, 50000):
    axb.add_line(Line2D([nC - 0.55, nC], [t, t], color="#333333", lw=0.9,
                        clip_on=False, zorder=3))
    axb.text(nC + 0.55, t, f"{t:,}", ha="left", va="center", fontsize=8.2,
             family="Arial", color="#1A1A1A", clip_on=False)

# --------------------------------------------------------------- 棒棒糖
axl.set_xlim(300000, 0)              # 0 在右（贴热图），向左递增
axl.set_ylim(nR, 0)
axl.set_xticks([])
axl.set_yticks([])
for sp in axl.spines.values():
    sp.set_visible(False)
for i, v in enumerate(rowsum):
    axl.add_line(Line2D([0, v], [i + 0.5, i + 0.5], color=C_LOL, lw=2.2,
                        solid_capstyle="butt", zorder=2))
DOT_PT = 0.63 * CELL_H * 72          # 点径 = 0.63 行高
axl.scatter(rowsum, np.arange(nR) + 0.5, s=DOT_PT ** 2, c=C_LOL,
            edgecolors="none", zorder=3, clip_on=False)

# 棒棒糖 x 轴：在热图上沿，刻度朝上、数字旋转 90°
axl.add_line(Line2D([0, 300000], [-0.02, -0.02], color="#333333", lw=0.9,
                    clip_on=False, zorder=3))
for t in range(0, 300001, 50000):
    axl.add_line(Line2D([t, t], [-0.02, -0.42], color="#333333", lw=0.9,
                        clip_on=False, zorder=3))
    axl.text(t, -0.62, f"{t:,}", rotation=90, ha="center", va="bottom",
             fontsize=8.2, family="Arial", color="#1A1A1A", clip_on=False)

# --------------------------------------------------------------- 色标
LEG_W = 0.16 / FIG_W
LEG_H = 0.90 / FIG_H
axc = fig.add_axes([L + WH + 1.66 / FIG_W, B + HH * 0.55, LEG_W, LEG_H])
axc.imshow(np.linspace(1, 0, 200).reshape(-1, 1), aspect="auto",
           cmap=CMAP, vmin=0, vmax=1, extent=[0, 1, 0, VMAX])
axc.set_xticks([])
axc.set_yticks([])
for sp in axc.spines.values():
    sp.set_color("#333333")
    sp.set_linewidth(0.7)
for t in (20000, 40000, 60000):
    axc.add_line(Line2D([1.0, 1.32], [t, t], color="#333333", lw=0.8,
                        clip_on=False))
    axc.text(1.62, t, f"{t:,}", ha="left", va="center", fontsize=8.2,
             family="Arial", color="#1A1A1A", clip_on=False)
axc.text(-0.75, VMAX * 0.5, "key", rotation=90, ha="center", va="center",
         fontsize=8.6, family="Arial", color="#1A1A1A", clip_on=False)

fig.savefig(OUT / "棒棒糖组合热图.pdf", facecolor="white")
fig.savefig(OUT / "棒棒糖组合热图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "棒棒糖组合热图.png", dpi=(300, 300))
im.save(OUT / "棒棒糖组合热图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()
print("size", im.size)
print("行合计 max", int(rowsum.max()), "列合计 max", int(colsum.max()), "单元格 max", int(VMAX))
