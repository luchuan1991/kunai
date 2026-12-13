# -*- coding: utf-8 -*-
"""
富集饼图（enrichment dot plot with pie markers）—— 平台卡片复现
----------------------------------------------------------------
输入 data/enrichment/富集饼图.xlsx：ID / pvalue / up_gene / down_gene

版式反解（1733x783 平台截图逐像素标定）：
  · 绘图框 447x444 px，10 行、行距 44 px；只有竖向浅灰网格线（每个刻度一条），
    四边浅灰细框；x 轴标题 "-log10pvalue"，y 轴无标题。
  · 标记为直径 24.6 px 的饼图：上扬基因 #F8766D、下调基因 #00BFC4，
    自 12 点方向顺时针；右侧图例为两个 8 px 方块 + 文字 up_gene / down_gene。
  · 行序：表格第 1 行在最下、末行在最上（截图 y 轴自下而上即表格顺序）。

数据核对：截图 10 个饼的上下调比例与表前 10 行逐个吻合（误差<0.03），
但点位 x 与 p 值不符（两行 p 相同却 x 相差约 1 个单位；x 轴 0–25 而本表
-log10(p) 仅 1.75–2.18），说明平台该图的 x 并非由本表 p 换算。
本脚本按 -log10(pvalue) 正确定义绘制，并画全部 23 行。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Wedge
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "富集饼图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "enrichment" / "富集饼图.xlsx")
df["neglog"] = -np.log10(df["pvalue"])
df = df.sort_values("pvalue").reset_index(drop=True)      # 第 1 行在最下

C_UP, C_DOWN = "#F8766D", "#00BFC4"
C_GRID, C_FRAME = "#E6E6E6", "#B0B0B0"

BOX_W = 447.0
ROW_H = 26.0
R_MARK = 0.28 * ROW_H
BOX_H = ROW_H * len(df)

fig = plt.figure(figsize=(842 * 0.7 / 72 * 1.0, (BOX_H + 150) * 0.7 / 72 * 1.0),
                 facecolor="white")
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(-282, 560)
ax.set_ylim(-BOX_H - 66, 16)
ax.set_aspect("equal")
ax.set_axis_off()

x0, x1 = 0.0, BOX_W
xmin = np.floor(df.neglog.min() * 10) / 10 - 0.02
xmax = np.ceil(df.neglog.max() * 10) / 10 + 0.02


def sx(v):
    return x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)


# 绘图框与竖网格
ax.add_patch(Rectangle((x0, -BOX_H), BOX_W, BOX_H, fill=False, ec=C_FRAME, lw=0.9, zorder=1))
t = np.ceil(xmin * 10) / 10
while t <= xmax:
    if t >= xmin:
        ax.add_line(Line2D([sx(t)] * 2, [0, -BOX_H], color=C_GRID, lw=0.8, zorder=0))
        ax.add_line(Line2D([sx(t)] * 2, [-BOX_H, -BOX_H - 3], color=C_FRAME, lw=0.8, zorder=1))
        ax.text(sx(t), -BOX_H - 7, f"{t:g}", ha="center", va="top", fontsize=7.0,
                family="Arial", color="#333333")
    t = round(t + 0.1, 10)

ax.text((x0 + x1) / 2, -BOX_H - 26, "-log10pvalue", ha="center", va="top",
        fontsize=8.0, family="Arial", color="#333333")

# 饼图标记
for i, r in df.iterrows():
    cy = -(len(df) - i - 0.5) * ROW_H
    cx = sx(r.neglog)
    tot = r.up_gene + r.down_gene
    frac = r.up_gene / tot
    a0 = 90.0
    for val, col in [(r.up_gene, C_UP), (r.down_gene, C_DOWN)]:
        span = 360.0 * val / tot
        ax.add_patch(Wedge((cx, cy), R_MARK, a0 - span, a0, fc=col, ec="white",
                           lw=0.5, zorder=3))
        a0 -= span
    ax.text(x0 - 8, cy, str(r.ID), ha="right", va="center", fontsize=7.2,
            family="Arial", color="#222222")

# 图例
lx = BOX_W + 18
for k, (lab, col) in enumerate([("up_gene", C_UP), ("down_gene", C_DOWN)]):
    ly = -BOX_H / 2 + 10 - k * 16
    ax.add_patch(Rectangle((lx, ly - 3.2), 6.4, 6.4, fc=col, ec="none", zorder=3))
    ax.text(lx + 11, ly, lab, ha="left", va="center", fontsize=7.0,
            family="Arial", color="#333333")

# 输出
fig.savefig(OUT / "富集饼图.pdf", facecolor="white")
fig.savefig(OUT / "富集饼图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "富集饼图.png", dpi=(300, 300))
im.save(OUT / "富集饼图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print(f"通路 {len(df)} 条；-log10(p) {df.neglog.min():.3f} ~ {df.neglog.max():.3f}")
print(f"上调 {df.up_gene.sum()} / 下调 {df.down_gene.sum()}")
print("输出：", OUT)
for f in sorted(OUT.iterdir()):
    print("  ", f.name, round(f.stat().st_size / 1024, 1), "KB")
