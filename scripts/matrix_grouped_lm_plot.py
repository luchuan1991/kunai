# -*- coding: utf-8 -*-
"""矩阵多组线性回归（3 分面 × 3 色组）平台卡片复现。

数据：data/regression/矩阵多组线性回归.xlsx，210 行；Sample（A/B/C 分面）、Condition（颜色组）、
x = fheuiosnb、y = feosghnofe。
参数：保留 4 位有效数字、R² 取调整后 R²、置信区间 0.85。
每个分面内按 Condition 各自做简单线性回归，绘制回归线与 85% 置信带，线旁标注方程与 adj R²。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from matplotlib.lines import Line2D
from scipy import stats

XLSX = "data/regression/矩阵多组线性回归.xlsx"
OUT = Path("figures/矩阵多组线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

COLORS = {"Condition1": "#9E2CB1", "Condition2": "#D6A276", "Condition3": "#7982D8"}
ALPHA = 0.85

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.8,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
samples = ["A", "B", "C"]

fig, axes = plt.subplots(1, 3, figsize=(8.2, 4.2), dpi=300, sharey=False)

for ax, samp in zip(axes, samples):
    ax.set_axisbelow(True)
    sub = df[df["Sample"] == samp]
    for cond, color in COLORS.items():
        g = sub[sub["Condition"] == cond]
        x, y = g["fheuiosnb"].to_numpy(float), g["feosghnofe"].to_numpy(float)
        ax.scatter(x, y, s=9, c=color, alpha=0.85, edgecolors="none", zorder=2)

        model = sm.OLS(y, sm.add_constant(x)).fit()
        b0, b1 = model.params
        tq = stats.t.ppf(0.5 + ALPHA / 2, int(model.df_resid))

        gx = np.linspace(0, 8, 120)
        G = np.column_stack([np.ones_like(gx), gx])
        fit = G @ model.params
        se = np.sqrt(np.einsum("ij,jk,ik->i", G, model.cov_params(), G))
        ax.fill_between(gx, fit - tq * se, fit + tq * se, color=color,
                        alpha=0.16, lw=0, zorder=1)
        ax.plot(gx, fit, color=color, lw=1.1, zorder=3)

        xpos = {"Condition1": 3.55, "Condition2": 4.55, "Condition3": 5.55}[cond]
        ax.text(xpos, float(b0 + b1 * xpos) + 1.8,
                f"y={b1:.4g}*x+{b0:.4g}\nR\u00b2={model.rsquared_adj:.4g}",
                color=color, fontsize=4.0, ha="left", va="bottom",
                linespacing=1.5, zorder=5)

    ax.set_xlim(0, 8)
    ax.set_ylim(0, 70)
    ax.set_xticks([0, 2, 4, 6, 8])
    ax.set_yticks([20, 40, 60])
    ax.set_title(samp, fontsize=7.5, pad=3)
    ax.tick_params(axis="both", labelsize=6, length=2.4, width=0.7, pad=2)
    for s in ax.spines.values():
        s.set_color("#777777")
        s.set_linewidth(0.8)

handles = [Line2D([], [], marker="s", ls="none", markersize=5,
                  markerfacecolor=c, markeredgecolor="none", label=k)
           for k, c in COLORS.items()]
fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.005, 0.995),
           frameon=False, fontsize=5.2, handlelength=0.7,
           handletextpad=0.4, labelspacing=0.3, borderaxespad=0,
           title="Condition", title_fontsize=5.2)

fig.subplots_adjust(left=0.045, right=0.995, top=0.905, bottom=0.075, wspace=0.10)

base = OUT / "矩阵多组线性回归_三分面三组"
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

print("saved:", base.with_suffix(".png"))
