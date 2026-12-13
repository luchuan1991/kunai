# -*- coding: utf-8 -*-
"""分段多项式回归（分段独立拟合）平台卡片复现。

数据：data/regression/分段多项式回归.xlsx，182 行。
图中实际绘制：x = factorB，y = age；节点 40 与 56（三段），每段内三次多项式，
段与段之间不施加连续性约束，故曲线在节点处断开。
各段上方标注调整后 R² 与模型整体 F 检验 P 值（3 位有效数字）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

XLSX = "data/regression/分段多项式回归.xlsx"
OUT = Path("figures/分段多项式回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

KNOTS = [40.0, 56.0]
DEG = 3
C_RED = "#A6304F"
C_BLUE = "#2B3FC0"
C_DOT = "#B0B0B0"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
x, y = df["factorB"].to_numpy(float), df["age"].to_numpy(float)

edges = [x.min() - 1e-9, KNOTS[0], KNOTS[1], x.max() + 1e-9]
seg_colors = [C_RED, C_BLUE, C_RED]

fig, ax = plt.subplots(figsize=(6.0, 5.0), dpi=300)
ax.set_axisbelow(True)

ax.scatter(x, y, s=26, c=C_DOT, alpha=0.85, edgecolors="none", zorder=2)

notes = []
for i in range(3):
    m = (x > edges[i]) & (x <= edges[i + 1])
    sx, sy = x[m], y[m]
    coef = np.polyfit(sx, sy, DEG)
    gx = np.linspace(edges[i], edges[i + 1], 200)
    ax.plot(gx, np.polyval(coef, gx), color=seg_colors[i], lw=2.0, zorder=3)

    X = np.column_stack([sx ** k for k in range(DEG + 1)])
    fit = sm.OLS(sy, X).fit()
    notes.append((fit.rsquared_adj, fit.f_pvalue))

for k in KNOTS:
    ax.axvline(k, color="#222222", lw=0.9, ls=(0, (4, 3)), zorder=1)

for i, (r2, p) in enumerate(notes):
    ax.text(0.025, 0.955 - i * 0.052, f"R\u00b2 = {r2:.3g}; P$_{{PR}}$ = {p:.3g}",
            transform=ax.transAxes, color=C_RED, fontsize=8.2,
            ha="left", va="top")

ax.set_xlim(0, 100)
ax.set_ylim(0, 80)
ax.set_xticks(np.arange(0, 101, 20))
ax.set_yticks(np.arange(20, 81, 20))
ax.set_xlabel("factorB", fontsize=11, fontweight="bold", labelpad=6)
ax.set_ylabel("age", fontsize=11, fontweight="bold", labelpad=4)
ax.tick_params(axis="both", labelsize=8.5, length=3.2, width=0.9, pad=4)

for s in ax.spines.values():
    s.set_color("#333333")
    s.set_linewidth(0.9)

fig.subplots_adjust(left=0.115, right=0.975, top=0.965, bottom=0.115)

base = OUT / "分段多项式回归_三分段"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))
fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
            pil_kwargs={"compression": "tiff_lzw"})

from PIL import Image
for ext in ("png", "tif"):
    path = base.with_suffix("." + ext)
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(path, dpi=(300, 300))

bounds = [f"{edges[0]:.2f}"] + [str(k) for k in KNOTS] + [f"{edges[-1]:.2f}"]
for i, (r2, p) in enumerate(notes):
    n = int(((x > edges[i]) & (x <= edges[i + 1])).sum())
    print(f"段{i+1} ({bounds[i]}–{bounds[i+1]}) n={n:3d}  adjR²={r2:+.4f}  P={p:.4f}")
print("saved:", base.with_suffix(".png"))
