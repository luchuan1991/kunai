# -*- coding: utf-8 -*-
"""
表达量分布气泡图 (expression level distribution bubble plot) —— 平台卡片复现
--------------------------------------------------------------------------
输入 data/omics/表达量分布气泡图.xlsx：gene / cluster / expAvg / expPercent
  · x = 基因（字母序），y = 亚群（自下而上）
  · 气泡面积 ∝ expPercent（%），颜色 = expAvg
  · 色带 = 纯蓝 #0000FF → 洋红 #FF0C43 的线性渐变（按截图色条逐像素采样）

版式反解：绘图框 595x482 px、无内部网格、四边浅灰细框；x 轴标题 Feature、
y 轴标题 Cluster；右侧色条 12x88 px，刻度只标两端；下方 4 个黑色圆圈图例
标注 0/25/50/75，整体气泡半透明（α≈0.8）。

注意：平台截图里的气泡与本表数据不一致（截图 y 轴有 c0–c7 共 8 行，
而本表只有 6 个亚群；逐格比对大小/颜色与 expPercent/expAvg 的秩相关最高
仅 0.86，任何行/列映射都无法自洽），判断为示例数据残留或未刷新。
本脚本按表中真实数据出图，故行数为 6，标签用真实亚群名而非 c0–c7。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "表达量分布气泡图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "omics" / "表达量分布气泡图.xlsx")
genes = sorted(df["gene"].unique())
clusters = list(dict.fromkeys(df["cluster"]))          # 保持出现顺序
pct = df.pivot(index="cluster", columns="gene", values="expPercent") * 100
avg = df.pivot(index="cluster", columns="gene", values="expAvg")

CMAP = LinearSegmentedColormap.from_list("platform_bwr", ["#0000FF", "#FF0C43"])
ALPHA = 0.8

# 几何（平台截图像素）
X0, X1 = 277.0, 872.0
Y0, Y1 = 226.0, 708.0
CB_X0, CB_X1 = 898.0, 909.0
CB_Y0, CB_Y1 = 335.0, 423.0
LEG_X = 902.0
LEG_Y0 = 499.0
LEG_STEP = [0, 19.5, 44, 74]

fig = plt.figure(figsize=(8.7, 6.5), facecolor="white")
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(205, 960)
ax.set_ylim(-770, -200)
ax.set_aspect("equal")
ax.set_axis_off()


def yy(v):
    return -float(v)


vmin, vmax = float(df.expAvg.min()), float(df.expAvg.max())
norm = Normalize(vmin, vmax)


def r_of(v):
    """气泡半径（px）：面积 ∝ expPercent，并给 0 留一个最小点"""
    return 1.2 + 6.4 * np.sqrt(max(v, 0) / 100.0)


# ---------------------------------------------------------------- 绘图框
ax.add_patch(Rectangle((X0, yy(Y1)), X1 - X0, Y1 - Y0, fill=False,
                       ec="#9EA0A6", lw=0.9, zorder=1))

nx, ny = len(genes), len(clusters)
cw = (X1 - X0) / nx
rh = (Y1 - Y0) / ny

for i, cl in enumerate(clusters):          # i=0 在最下面
    cy = Y1 - (i + 0.5) * rh
    for j, g in enumerate(genes):
        cx = X0 + (j + 0.5) * cw
        v = pct.loc[cl, g]
        ax.add_patch(Circle((cx, yy(cy)), r_of(v), fc=CMAP(norm(avg.loc[cl, g])),
                            ec="none", alpha=ALPHA, zorder=3))

# ---------------------------------------------------------------- 坐标轴文字
for j, g in enumerate(genes):
    ax.text(X0 + (j + 0.5) * cw, yy(Y1 + 8), g, ha="center", va="top",
            fontsize=7.6, family="Arial", fontweight="bold", color="#111111")
for i, cl in enumerate(clusters):
    cy = Y1 - (i + 0.5) * rh
    ax.text(X0 - 7, yy(cy), cl, ha="right", va="center",
            fontsize=7.6, family="Arial", color="#333333")

ax.text((X0 + X1) / 2, yy(Y1 + 34), "Feature", ha="center", va="top",
        fontsize=8.4, family="Arial", fontweight="bold", color="#111111")
ax.text(X0 - 34, yy((Y0 + Y1) / 2), "Cluster", rotation=90, ha="center",
        va="center", fontsize=8.4, family="Arial", fontweight="bold", color="#111111")

# ---------------------------------------------------------------- 色条
n = 80
h = (CB_Y1 - CB_Y0) / n
for k in range(n):
    ax.add_patch(Rectangle((CB_X0, yy(CB_Y0 + (k + 1) * h)), CB_X1 - CB_X0, h,
                           fc=CMAP(1 - (k + 0.5) / n), ec="none", zorder=2))
ax.text(CB_X0 - 2, yy(CB_Y0 - 11), "expAvg", ha="left", va="bottom",
        fontsize=7.2, family="Arial", color="#111111")
ax.text(CB_X1 + 7, yy(CB_Y0), f"{vmax:.1f}", ha="left", va="center",
        fontsize=7.4, family="Arial", fontweight="bold", color="#111111")
ax.text(CB_X1 + 7, yy(CB_Y1), f"{vmin:.1f}", ha="left", va="center",
        fontsize=7.4, family="Arial", fontweight="bold", color="#111111")

# ---------------------------------------------------------------- 大小图例
for v, dy in zip([0, 25, 50, 75], LEG_STEP):
    ax.add_patch(Circle((LEG_X, yy(LEG_Y0 + dy)), r_of(v), fc="black",
                        ec="none", zorder=3))
    ax.text(LEG_X + 15, yy(LEG_Y0 + dy), str(v), ha="left", va="center",
            fontsize=7.4, family="Arial", color="#111111")

# ---------------------------------------------------------------- 输出
fig.savefig(OUT / "表达量分布气泡图.pdf", facecolor="white")
fig.savefig(OUT / "表达量分布气泡图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "表达量分布气泡图.png", dpi=(300, 300))
im.save(OUT / "表达量分布气泡图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print(f"基因 {nx} 个：{genes}")
print(f"亚群 {ny} 个：{clusters}")
print(f"expPercent {pct.values.min():.1f}% ~ {pct.values.max():.1f}% ；expAvg {vmin:.2f} ~ {vmax:.2f}")
print("缺格：", int(pct.isna().sum().sum()))
print("输出：", OUT)
for f in sorted(OUT.iterdir()):
    print("  ", f.name, round(f.stat().st_size / 1024, 1), "KB")
