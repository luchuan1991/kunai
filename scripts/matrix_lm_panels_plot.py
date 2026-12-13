# -*- coding: utf-8 -*-
"""矩阵线性回归（多数据集小面板）平台卡片复现。

数据：data/regression/矩阵线性回归.xlsx，2427 行；Datasets（12 个队列）、MSCs（x）、Myeloid cells（y）。
每个数据集聚类内独立做简单线性回归，面板内标注 Spearman rho、p 与 R²（4 位有效数字）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

XLSX = "data/regression/矩阵线性回归.xlsx"
OUT = Path("figures/矩阵线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_DOT = "#E8834A"
C_LINE = "#333333"
C_BAND = "#D4D4D4"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.6,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
groups = sorted(df["Datasets"].unique(), key=lambda g: -len(df[df["Datasets"] == g]))

ncol, nrow = 4, int(np.ceil(len(groups) / 4))
fig, axes = plt.subplots(nrow, ncol, figsize=(9.6, 6.6), dpi=300)
axes = np.atleast_1d(axes).ravel()

for ax, g in zip(axes, groups):
    sub = df[df["Datasets"] == g]
    x = sub["MSCs"].to_numpy(float)
    y = sub["Myeloid cells"].to_numpy(float)

    model = sm.OLS(y, sm.add_constant(x)).fit()
    b0, b1 = model.params
    rho, p = stats.spearmanr(x, y)

    gx = np.linspace(0, x.max() * 1.02, 100)
    pf = model.get_prediction(sm.add_constant(gx)).summary_frame(alpha=0.05)
    ax.fill_between(gx, pf["mean_ci_lower"], pf["mean_ci_upper"],
                    color=C_BAND, alpha=0.55, lw=0, zorder=2)
    ax.plot(gx, b0 + b1 * gx, color=C_LINE, lw=0.8, zorder=3)
    ax.scatter(x, y, s=2.6, c=C_DOT, alpha=0.65, edgecolors="none", zorder=4)

    ax.set_xlim(0, x.max() * 1.04)
    ax.set_ylim(0, y.max() * 1.04)
    ax.tick_params(axis="both", labelsize=3.6, length=1.6, width=0.5,
                   pad=1.2, direction="out")
    for s in ax.spines.values():
        s.set_color("#999999")
        s.set_linewidth(0.6)

    ax.set_title(g, fontsize=4.6, pad=1.5, color="#222222")
    ax.text(0.02, 0.99, f"rho = {rho:.2f} ; p = {p:.1e}",
            transform=ax.transAxes, fontsize=3.8, color="#555555",
            ha="left", va="top")
    ax.text(0.02, 0.86, f"R\u00b2 = {model.rsquared:.2f}",
            transform=ax.transAxes, fontsize=3.8, color="#555555",
            ha="left", va="top")

for ax in axes[len(groups):]:
    ax.set_visible(False)

fig.subplots_adjust(left=0.035, right=0.995, top=0.945, bottom=0.045,
                    wspace=0.42, hspace=0.52)

base = OUT / "矩阵线性回归_多队列小面板"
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

print(f"{len(groups)} 组，最多 n={len(df[df.Datasets==groups[0]])}，最少 n={len(df[df.Datasets==groups[-1]])}")
print("saved:", base.with_suffix(".png"))
