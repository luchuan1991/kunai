# -*- coding: utf-8 -*-
"""
多分组聚类热图（grouped heatmap）：行聚类树 + 双层列注释 + 数值 + 横向色标

平台卡片复现（CNS 复现图案例）。
几何按截图像素反解：
  热图单元格 31×63 px（宽:高 = 1:2）、21 列 × 6 行
  组织注释条 26 px、条件注释条 27 px，均带黑色边框
  行聚类树占热图宽度的 0.172，线色 #A0A0A0
  色标 119×10 px，标题 log(FC)，刻度 ≥0.5 / 0.00 / ≤-0.5（左红右蓝）
配色：发散色带 = 白(0) → #C94A40 / #2A77B3(±0.25) → #66101F / #182E52(±0.5)，
      对平台 22 个取值逐点核对，通道最大误差 5、平均 2；超出 ±0.5 的值取端点色
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize, to_rgba
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
from scipy.cluster.hierarchy import dendrogram, linkage
from PIL import Image
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D1 = ROOT / "data" / "charts" / "heatmap" / "多分组聚类热图.xlsx"
D2 = ROOT / "data" / "charts" / "heatmap" / "多分组聚类热图1.xlsx"
OUT = ROOT / "figures" / "多分组聚类热图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

mat = pd.read_excel(D1).set_index("name")
grp = pd.read_excel(D2)

# ------------------------------------------------------------------ 列注释
COLS = list(mat.columns)
g1 = grp.set_index("name").loc[COLS, "group1"].tolist()          # a / c / v
g2 = grp.set_index("name").loc[COLS, "group2"].tolist()          # Brain / Heart ...

TISSUE = list(dict.fromkeys(g2))
C_TISSUE = {
    "Brain": "#DC0C1B", "Heart": "#48AC95", "Lungs": "#4968A9",
    "Kidneys": "#ED716B", "Liver": "#C89D0D", "Vis AT": "#16B4E9",
    "Sc AT": "#5AAF33",
}
C_COND = {"a": "#37B18E", "c": "#9F8DC2", "v": "#D86AA5"}

# ------------------------------------------------------------------ 行聚类
# 平台展示的行序 = Lpl, Dbi, Cd36, Fabp4, Fabp5, Fabp1
# complete 连接的合并顺序为 (Fabp4,Cd36)=0.686 → +Fabp5=0.848 → (Dbi,Lpl)=1.039
# → 两簇=1.484 → +Fabp1=1.668；注意标准结果里 Fabp1 先与 (Dbi,Lpl) 合并(1.279)，
# 平台把它放到最后一次合并，此处按平台的树形绘制（距离仍取真实的 complete 距离）。
ROWS = ["Lpl", "Dbi", "Cd36", "Fabp4", "Fabp5", "Fabp1"]
Z = np.array([
    [2, 3, 0.686, 2],      # Cd36 + Fabp4              -> node 6
    [6, 4, 0.848, 3],      # (Cd36,Fabp4) + Fabp5      -> node 7
    [0, 1, 1.039, 2],      # Lpl + Dbi                 -> node 8
    [8, 7, 1.484, 5],      # 两簇合并                  -> node 9
    [9, 5, 1.668, 6],      # + Fabp1                   -> root
], dtype=float)

CMAP = LinearSegmentedColormap.from_list("rwb", [
    (0.00, "#182E52"), (0.25, "#2A77B3"), (0.50, "#FFFFFF"),
    (0.75, "#C94A40"), (1.00, "#66101F")])
NORM = Normalize(-0.5, 0.5, clip=True)

VAL = mat.loc[ROWS].values

# ------------------------------------------------------------------ 画布
FIG_W, FIG_H = 5.10, 3.15
L, R = 0.147, 0.912            # 热图左右边界（figure 比例）
HEAT_B, HEAT_H = 0.130, 0.7206  # 单元格 31:63 → 面板 1.722:1
ANN2_B, ANN_H = HEAT_B + HEAT_H, 0.0495
ANN1_B = ANN2_B + ANN_H
DEND_L, DEND_W = 0.016, L - 0.016

fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")
axh = fig.add_axes([L, HEAT_B, R - L, HEAT_H])
ax2 = fig.add_axes([L, ANN2_B, R - L, ANN_H])
ax1 = fig.add_axes([L, ANN1_B, R - L, ANN_H])

nR, nC = VAL.shape
axh.set_xlim(0, nC)
axh.set_ylim(nR, 0)
axh.set_xticks([])
axh.set_yticks([])
for sp in axh.spines.values():
    sp.set_visible(False)

xs = np.arange(nC + 1)
ys = np.arange(nR + 1)
axh.pcolormesh(xs, ys, VAL, cmap=CMAP, norm=NORM,
               edgecolors="#1A1A1A", linewidth=0.45, zorder=2)
for i in range(nR):
    for j in range(nC):
        axh.text(j + 0.5, i + 0.5, f"{VAL[i, j]:.2f}", ha="center", va="center",
                 fontsize=4.0, family="Arial", color="#1A1A1A", zorder=3)

# ------------------------------------------------------------------ 注释条
for ax, band_h in ((ax2, 1.0), (ax1, 1.0)):
    ax.set_xlim(0, nC)
    ax.set_ylim(0, band_h)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)

for j, (cd, ts) in enumerate(zip(g1, g2)):
    ax2.add_patch(Rectangle((j, 0), 1, 1, facecolor=C_COND[cd],
                            edgecolor="#1A1A1A", lw=0.55))
    ax2.text(j + 0.5, 0.5, cd, ha="center", va="center", fontsize=7.8,
             family="Arial", fontweight="bold", color="#111111")

start = 0
for t in TISSUE:
    k = g2.count(t)
    ax1.add_patch(Rectangle((start, 0), k, 1, facecolor=C_TISSUE[t],
                            edgecolor="#1A1A1A", lw=0.55))
    ax1.text(start + k / 2, 0.5, t, ha="center", va="center", fontsize=7.8,
             family="Arial", fontweight="bold", color="#111111")
    start += k

# ------------------------------------------------------------------ 行标签
for i, name in enumerate(ROWS):
    axh.text(nC + 0.35, i + 0.5, name, ha="left", va="center", fontsize=7.6,
             family="Arial", fontweight="bold", color="#111111", clip_on=False)

# ------------------------------------------------------------------ 树状图
axd = fig.add_axes([DEND_L, HEAT_B, DEND_W, HEAT_H])
ddata = dendrogram(Z, orientation="left", no_plot=True)
axd.set_xlim(1.668 * 1.02, 0)   # 根在左、叶在右
axd.set_ylim(nR, 0)            # 与热图行序一致（自上而下）
axd.axis("off")
for ic, dc in zip(ddata["icoord"], ddata["dcoord"]):
    yy = (np.asarray(ic) - 5) / 10 + 0.5
    axd.add_line(Line2D(dc, yy, color="#A0A0A0", lw=0.9, solid_capstyle="butt"))

# ------------------------------------------------------------------ 色标
cax = fig.add_axes([0.462, 0.054, 0.135, 0.019])
cb = fig.colorbar(plt.cm.ScalarMappable(norm=NORM, cmap=CMAP), cax=cax,
                  orientation="horizontal", ticks=[-0.5, 0.0, 0.5])
cb.ax.invert_xaxis()
cb.set_ticklabels(["≤-0.5", "0.00", "≥0.5"])
cb.ax.tick_params(length=3.0, width=0.7, labelsize=6.0, pad=2, color="#333333")
cb.outline.set_linewidth(0.6)
cb.outline.set_edgecolor("#333333")
fig.text(0.5295, 0.085, "log(FC)", ha="center", va="bottom",
         family="Arial", fontsize=7.6, color="#111111")

fig.savefig(OUT / "多分组聚类热图.pdf", facecolor="white")
fig.savefig(OUT / "多分组聚类热图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "多分组聚类热图.png", dpi=(300, 300))
im.save(OUT / "多分组聚类热图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()
print("size", im.size)
print(mat.loc[ROWS].round(2).to_string())
