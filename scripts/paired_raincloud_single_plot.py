# -*- coding: utf-8 -*-
"""
配对云雨图（paired raincloud：半小提琴 + 箱线 + 散点 + 误差棒）—— CNS 复现图案例
----------------------------------------------------------------------------------
输入 data/charts/box_violin/配对云雨图.xlsx：Sample / TissueA / TissueB（允许缺失）

版式反解（1749x775 平台截图逐像素标定）：
  · 每组四件套自外向内排列：半小提琴（外侧、平边朝内）→ 箱线（含须与帽）
    → 抖动散点 → 均值±SD 误差棒；两个均值黑点用粗黑线相连。
  · 半小提琴与箱线为实心填充 + 黑描边（A #FF8000、B #FE2EF7）；散点为同色实心无描边。
  · 配对连线为浅灰细线；顶部括号标注配对 t 检验 p 值；仅左/下两条坐标轴。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde, ttest_rel, wilcoxon
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "配对云雨图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "配对云雨图.xlsx")
A, B = df.columns[1], df.columns[2]
COL = {A: "#FF8000", B: "#FE2EF7"}
POS = {A: 0.0, B: 1.0}
SIDE = {A: -1, B: +1}      # 小提琴/箱线朝外
D_VIOLIN, D_BOX, D_RAIN, D_SD, D_DOT = 0.27, 0.15, 0.00, 0.14, 0.20
METHOD = "t"
rng = np.random.default_rng(20261126)

fig, ax = plt.subplots(figsize=(5.0, 5.0))
fig.subplots_adjust(left=0.10, right=0.98, top=0.90, bottom=0.09)

a = df[A].to_numpy(float)
b = df[B].to_numpy(float)
ja = rng.normal(0, 0.045, len(a))
jb = rng.normal(0, 0.045, len(b))

ymin, ymax = 0.0, 1.0
grid = np.linspace(ymin - 0.3, ymax + 0.3, 600)

# 配对连线
for i in range(len(a)):
    ax.add_line(Line2D([POS[A] + D_RAIN + ja[i], POS[B] + D_RAIN + jb[i]],
                       [a[i], b[i]], color="#D9D9D9", lw=0.7, zorder=1))

for name, v, jit in [(A, a, ja), (B, b, jb)]:
    x0, s, col = POS[name], SIDE[name], COL[name]

    # 半小提琴（平边朝内）
    dens = gaussian_kde(v)(grid)
    w = dens / dens.max() * 0.13
    keep = (grid >= ymin) & (grid <= ymax)          # 只保留画布内的部分
    gy, gw = grid[keep], w[keep]
    xx = x0 + s * (D_VIOLIN + gw)
    xin = x0 + s * D_VIOLIN
    ax.add_patch(Polygon(np.c_[np.r_[xx, np.full_like(xx, xin)[::-1]],
                               np.r_[gy, gy[::-1]]], closed=True,
                         fc=col, ec="black", lw=0.9, zorder=3))

    # 箱线
    q1, md, q3 = np.percentile(v, [25, 50, 75])
    iqr = q3 - q1
    wlo, whi = max(v.min(), q1 - 1.5 * iqr), min(v.max(), q3 + 1.5 * iqr)
    bx = x0 + s * D_BOX
    ax.add_patch(Rectangle((bx - 0.045, q1), 0.09, q3 - q1, fc=col, ec="black", lw=0.9, zorder=4))
    ax.add_line(Line2D([bx, bx], [wlo, q1], color="black", lw=0.9, zorder=3))
    ax.add_line(Line2D([bx, bx], [q3, whi], color="black", lw=0.9, zorder=3))
    for yv in (wlo, whi):
        ax.add_line(Line2D([bx - 0.028, bx + 0.028], [yv, yv], color="black", lw=0.9, zorder=3))

    # 散点
    ax.scatter(np.full_like(v, x0 + D_RAIN) + jit, v, s=26, c=col, edgecolors="none", zorder=5)

    # 均值±SD
    m, sd = v.mean(), v.std(ddof=1)
    sb = x0 + s * D_SD
    ax.add_line(Line2D([sb, sb], [m - sd, m + sd], color=col, lw=2.6, zorder=6))
    for yv in (m - sd, m + sd):
        ax.add_line(Line2D([sb - 0.022, sb + 0.022], [yv, yv], color=col, lw=1.6, zorder=6))

    # 均值黑点
    ax.scatter([x0 + s * D_DOT], [m], s=42, c="black", zorder=8)

ax.add_line(Line2D([POS[A] + D_DOT, POS[B] - D_DOT], [a.mean(), b.mean()],
                   color="black", lw=2.2, zorder=7))

# 括号 + p
p = ttest_rel(a, b).pvalue if METHOD == "t" else wilcoxon(a, b).pvalue
yb = 1.04
ax.add_line(Line2D([POS[A] + D_VIOLIN, POS[A] + D_VIOLIN, POS[B] - D_VIOLIN,
                    POS[B] - D_VIOLIN],
                   [yb - 0.03, yb, yb, yb - 0.03], color="#3D3D3D", lw=0.9))
ax.text(0.5, yb + 0.008, f"{p:.4f}", ha="center", va="bottom", fontsize=7.6, family="Arial")

ax.set_xlim(-0.60, 1.60)
ax.set_ylim(ymin, 1.09)
ax.set_xticks([POS[A], POS[B]])
ax.set_xticklabels([A, B], fontsize=8, family="Arial")
ax.set_yticks(np.arange(0, 1.01, 0.2))
ax.tick_params(axis="x", length=0, pad=6)
ax.tick_params(axis="y", labelsize=7.4, width=0.8, length=3, colors="#333333")
for lb in ax.get_yticklabels():
    lb.set_family("Arial")
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax.spines[sp].set_color("#333333")
    ax.spines[sp].set_linewidth(0.9)

fig.savefig(OUT / "配对云雨图.pdf", facecolor="white")
fig.savefig(OUT / "配对云雨图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "配对云雨图.png", dpi=(300, 300))
im.save(OUT / "配对云雨图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print(f"{A} n={len(a)} mean±SD {a.mean():.3f}±{a.std(ddof=1):.3f}")
print(f"{B} n={len(b)} mean±SD {b.mean():.3f}±{b.std(ddof=1):.3f}")
print(f"配对 t p={ttest_rel(a, b).pvalue:.4f}；Wilcoxon p={wilcoxon(a, b).pvalue:.4f}")
print("输出：", OUT)
