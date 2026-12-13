# -*- coding: utf-8 -*-
"""
富集热图 (enrichment heatmap) —— 科研作图平台卡片复现
--------------------------------------------------------
输入 data/enrichment/富集热图.xlsx：第 1 列 name（物质 ID），中间 7 列为通路（0/1），
最后一列 logFC（差异倍数对数值）。

版式反解（1756x878 平台截图逐像素标定）：
  · 行 = 通路，自下而上按输入列顺序排列（imshow origin=lower 的效果）；
    列 = 物质，按输入行顺序排列；列标签旋转 90° 自下而上读。
  · 有颜色的格子 = 该通路包含该物质（1）；为 0 的格子不画，露出底色 #F5EDB7，
    而 #F5EDB7 正好等于色标在 logFC=0 处的颜色 —— 这是平台的刻意设计，
    也意味着 logFC≈0 的阳性格子与"不含该物质"在视觉上无法区分。
  · 色标：vmin/vmax 取 logFC 实际极值（-2.565 / 3.693），两端刻度只写整数
    （-3 / 4），因此看起来像固定范围，实为数据范围取整显示。
  · 格线 1 px 灰（#9C9C9C α≈0.5）；左侧行标签右对齐，带 5 px 刻度短线；
    色标 14x117 px，无边框、无刻度线，标题 logFC 居左上。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "富集热图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "enrichment" / "富集热图.xlsx")
genes = df["name"].tolist()
pathways = [c for c in df.columns if c not in ("name", "logFC")]
logfc = df["logFC"].to_numpy(float)

# --------------------------------------------------------------- 平台色标
# 从截图色标条逐 4 px 取色（上=vmax 蓝，下=vmin 红），重构为连续 colormap
BAR_TOP_DOWN = [
    "4C7BB7", "5B87BD", "6993C3", "779EC9", "86AAD0", "94B6D7", "A2C1DC",
    "B0CDE3", "BED8E8", "CCE4EF", "D6EBEF", "DBEBE7", "DEECDF", "E2ECD7",
    "E7ECCF", "EBEDC7", "EFEDBF", "F4EDB7", "F8EEAF", "FCEEA7", "FBE29C",
    "F8D090", "F4BC84", "F0AA77", "ED986B", "E9845E", "E47252", "E15E45",
    "DD4D39", "DA3A2D",
]
CMAP = LinearSegmentedColormap.from_list(
    "platform_RdYlBu", ["#" + c for c in BAR_TOP_DOWN[::-1]], N=256)

C_BG = "#F5EDB7"          # 空单元格 / 画布底色
C_GRID = "#9C9C9C"
C_TICK = "#B0B0B0"

# --------------------------------------------------------------- 几何（截图像素）
X0, X1 = 176.0, 597.0     # 热图左右
Y0, Y1 = 210.0, 674.0     # 热图上下
NC, NR = len(genes), len(pathways)
CW, RH = (X1 - X0) / NC, (Y1 - Y0) / NR
CB_X0, CB_X1 = 612.0, 626.0
CB_Y0, CB_Y1 = 416.0, 533.0

PX = 0.864                # 1 截图像素 ≈ 0.864 pt（图宽 7.2 in / 630 px）
fig = plt.figure(figsize=(7.2, 6.8), facecolor="white")
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(30, 660)
ax.set_ylim(-785, -190)   # y 取负：数据 y 向下
ax.set_aspect("equal")
ax.set_axis_off()


def yy(v):
    return -v


vmin, vmax = float(logfc.min()), float(logfc.max())
norm = Normalize(vmin, vmax)

# --------------------------------------------------------------- 热图
ax.add_patch(Rectangle((X0, yy(Y1)), X1 - X0, Y1 - Y0, fc=C_BG, ec="none", zorder=1))

rows = pathways[::-1]     # 自下而上：输入第一列画在最下面
for i, pw in enumerate(rows):
    for j, g in enumerate(genes):
        if df.loc[df.name == g, pw].iloc[0] != 1:
            continue
        v = float(df.loc[df.name == g, "logFC"].iloc[0])
        ax.add_patch(Rectangle((X0 + j * CW, yy(Y0 + (i + 1) * RH)), CW, RH,
                               fc=CMAP(norm(v)), ec="none", zorder=2))

# 格线（含外框）
for j in range(NC + 1):
    ax.add_line(Line2D([X0 + j * CW] * 2, [yy(Y0), yy(Y1)], color=C_GRID,
                       lw=0.6, alpha=0.6, zorder=3))
for i in range(NR + 1):
    ax.add_line(Line2D([X0, X1], [yy(Y0 + i * RH)] * 2, color=C_GRID,
                       lw=0.6, alpha=0.6, zorder=3))

# --------------------------------------------------------------- 行标签
for i, pw in enumerate(rows):
    yc = Y0 + (i + 0.5) * RH
    ax.text(X0 - 8, yy(yc), pw, ha="right", va="center", fontsize=8.6,
            family="Arial", color="#222222")
    ax.add_line(Line2D([X0 - 6, X0], [yy(yc)] * 2, color=C_TICK, lw=0.6))

# --------------------------------------------------------------- 列标签
for j, g in enumerate(genes):
    ax.text(X0 + (j + 0.5) * CW, yy(Y1 + 5), g, rotation=90, ha="right",
            va="center", fontsize=7.8, family="Arial", color="#222222")

# --------------------------------------------------------------- 色标
n_step = 90
for k in range(n_step):
    f0 = k / n_step
    ax.add_patch(Rectangle((CB_X0, yy(CB_Y0 + (f0 + 1 / n_step) * (CB_Y1 - CB_Y0))),
                           CB_X1 - CB_X0, (CB_Y1 - CB_Y0) / n_step,
                           fc=CMAP(1 - f0 - 1 / (2 * n_step)), ec="none", zorder=2))
ax.text(CB_X0 - 3, yy(CB_Y0 - 5), "logFC", ha="left", va="bottom",
        fontsize=8.6, family="Arial", color="#111111")
ax.text(CB_X1 + 6, yy(CB_Y0), f"{vmax:.0f}", ha="left", va="center",
        fontsize=8.4, family="Arial", color="#111111")
ax.text(CB_X1 + 6, yy(CB_Y1), f"{vmin:.0f}", ha="left", va="center",
        fontsize=8.4, family="Arial", color="#111111")

# --------------------------------------------------------------- 输出
fig.savefig(OUT / "富集热图.pdf", facecolor="white")
fig.savefig(OUT / "富集热图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "富集热图.png", dpi=(300, 300))
im.save(OUT / "富集热图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

# --------------------------------------------------------------- 核对
print(f"物质 {NC} × 通路 {NR}；阳性格子 {int((df[pathways].to_numpy() == 1).sum())} 个")
print(f"logFC 范围 {vmin:.3f} ~ {vmax:.3f}（色标两端标注 {vmax:.0f} / {vmin:.0f}）")
print("每通路物质数：")
print(df[pathways].sum().to_string())
print("输出：", OUT)
for f in sorted(OUT.iterdir()):
    print("  ", f.name, round(f.stat().st_size / 1024, 1), "KB")
