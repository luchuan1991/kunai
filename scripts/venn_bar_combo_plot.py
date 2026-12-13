# -*- coding: utf-8 -*-
"""
差异韦恩图 + 富集柱状图组合图 —— 科研作图平台卡片复现
------------------------------------------------------
数据一 差异韦恩图+富集柱状图组合图.xlsx：两列 Group1 / Group2，列内为物质 ID
数据二 差异韦恩图+富集柱状图组合图1.xlsx：group / Description / -log10(Pvalue)

版式反解（1661x781 平台截图逐像素标定）：
  · 上方两个 204x103 px 椭圆，中心 x 相差 106 px，填充同柱色 α≈0.65、黑描边 1 px；
    组名标在椭圆正上方，交集/差集数字放在三个区域正中。
  · 下方横向条形：基线 x=172，0~12 对应 560 px（46.75 px/单位），条高 16 px、
    行距 20 px，两组之间留 5 px 空隙；条内左侧写字（右留白 3 px）。
  · 只有 x 轴线（#6E7079）+ 4 px 刻度，无 y 轴线、无网格；左侧竖排 Group1/Group2。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Ellipse
from matplotlib.lines import Line2D
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "差异韦恩图+富集柱状图组合图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

venn = pd.read_excel(ROOT / "data" / "enrichment" / "差异韦恩图+富集柱状图组合图.xlsx")
bar = pd.read_excel(ROOT / "data" / "enrichment" / "差异韦恩图+富集柱状图组合图1.xlsx")

g1 = [x for x in venn.iloc[:, 0].dropna().astype(str)]
g2 = [x for x in venn.iloc[:, 1].dropna().astype(str)]
n1, n2 = set(g1), set(g2)
only1, both, only2 = len(n1 - n2), len(n1 & n2), len(n2 - n1)

groups = list(dict.fromkeys(bar["group"]))
gname = {groups[0]: venn.columns[0], groups[1]: venn.columns[1]}
COL = {groups[0]: "#DAAB83", groups[1]: "#A741B8"}      # 柱色（韦恩同色 α=0.65）
COLNAME = {groups[0]: venn.columns[0], groups[1]: venn.columns[1]}

# 几何（截图像素）
X0, XSCALE = 172.0, (733.0 - 172.0) / 12.0       # 基线、px per unit
BAR_H, ROW_H, BLOCK_GAP = 16.0, 20.0, 5.0
Y_TOP = 303.0
AXIS_Y = 700.0
V1, V2 = (396.0, 243.5), (502.0, 243.5)
EW, EH = 204.0, 103.0

PX = 0.85                                        # 1 截图 px ≈ 0.85 pt
fig = plt.figure(figsize=(670 * PX / 72, 595 * PX / 72), facecolor="white")
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(110, 780)
ax.set_ylim(-745, -150)
ax.set_aspect("equal")
ax.set_axis_off()


def yy(v):
    return -float(v)


# --------------------------------------------------------------- 韦恩图
for cen, col in [(V1, COL[groups[0]]), (V2, COL[groups[1]])]:
    ax.add_patch(Ellipse((cen[0], yy(cen[1])), EW, EH, fc=col, ec="#352E28",
                         lw=1.1, alpha=0.65, zorder=2))
ax.text(V1[0], yy(171), COLNAME[groups[0]], ha="center", va="bottom",
        fontsize=7.2, family="Arial", color="#333333")
ax.text(V2[0], yy(171), COLNAME[groups[1]], ha="center", va="bottom",
        fontsize=7.2, family="Arial", color="#333333")
for x, v in [(346, only1), (450, both), (554, only2)]:
    ax.text(x, yy(243), str(v), ha="center", va="center", fontsize=9.0,
            family="Arial", color="#1A1A1A", zorder=4)

# --------------------------------------------------------------- 条形图
y = Y_TOP
for gi, g in enumerate(groups):
    sub = bar[bar["group"] == g].sort_values("-log10(Pvalue)", ascending=False)
    if gi > 0:
        y += BLOCK_GAP
    for _, r in sub.iterrows():
        w = float(r["-log10(Pvalue)"]) * XSCALE
        ax.add_patch(Rectangle((X0, yy(y + BAR_H)), w, BAR_H, fc=COL[g],
                               ec="#4D4D4D", lw=0.55, zorder=2))
        ax.text(X0 + 3, yy(y + BAR_H / 2), str(r["Description"]), ha="left",
                va="center", fontsize=6.2, family="Arial", color="#1A1A1A",
                zorder=3)
        y += ROW_H
    # 竖排组名
    y0 = y - len(sub) * ROW_H - (BLOCK_GAP if gi > 0 else 0)
    ax.text(X0 - 13, yy((y0 + y - ROW_H) / 2), COLNAME[g], rotation=90,
            ha="center", va="center", fontsize=6.8, family="Arial",
            color="#333333")

# --------------------------------------------------------------- 坐标轴
ax.add_line(Line2D([X0, X0], [yy(Y_TOP - 3), yy(AXIS_Y)], color="#82828A",
                   lw=0.9, zorder=1))
ax.add_line(Line2D([X0, X0 + 12 * XSCALE], [yy(AXIS_Y)] * 2, color="#6E7079",
                   lw=0.9, zorder=1))
for t in np.arange(0, 12.01, 2.4):
    tx = X0 + t * XSCALE
    ax.add_line(Line2D([tx, tx], [yy(AXIS_Y), yy(AXIS_Y + 4)], color="#6E7079",
                       lw=0.9, zorder=1))
    ax.text(tx, yy(AXIS_Y + 7), f"{t:g}", ha="center", va="top",
            fontsize=7.2, family="Arial", color="#333333")
ax.text((X0 + X0 + 12 * XSCALE) / 2, yy(AXIS_Y + 22), "-log10(Pvalue)",
        ha="center", va="top", fontsize=7.6, family="Arial", color="#333333")

# --------------------------------------------------------------- 输出
fig.savefig(OUT / "差异韦恩图+富集柱状图组合图.pdf", facecolor="white")
fig.savefig(OUT / "差异韦恩图+富集柱状图组合图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "差异韦恩图+富集柱状图组合图.png", dpi=(300, 300))
im.save(OUT / "差异韦恩图+富集柱状图组合图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print(f"{venn.columns[0]} {len(n1)} 个，{venn.columns[1]} {len(n2)} 个")
print(f"仅 {venn.columns[0]}: {only1}；交集: {both}；仅 {venn.columns[1]}: {only2}")
print(bar.groupby("group")["-log10(Pvalue)"].agg(["count", "min", "max"]).to_string())
print("输出：", OUT)
for f in sorted(OUT.iterdir()):
    print("  ", f.name, round(f.stat().st_size / 1024, 1), "KB")
