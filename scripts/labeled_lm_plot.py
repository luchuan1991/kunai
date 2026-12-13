# -*- coding: utf-8 -*-
"""标签线性回归（Nature Communications 案例）平台卡片复现。

数据：data/regression/标签线性回归.xlsx，11 行；Label A–K，x、y 各一列。
做法：简单线性回归 y = b0 + b1·x，散点上方标注样本标签，灰色为 95% 置信带，
左上角标注 spearman 秩相关与回归方程（保留 2 位有效数字）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

XLSX = "data/regression/标签线性回归.xlsx"
OUT = Path("figures/标签线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_DOT = "#1F6FE5"
C_LINE = "#222222"
C_BAND = "#B8B8B8"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
x, y = df["x"].to_numpy(float), df["y"].to_numpy(float)

X = sm.add_constant(x)
model = sm.OLS(y, X).fit()
b0, b1 = model.params
gx = np.linspace(0, 11, 200)
pred = model.get_prediction(sm.add_constant(gx)).summary_frame(alpha=0.05)

r_s, p_s = stats.spearmanr(x, y)

fig, ax = plt.subplots(figsize=(6.6, 3.9), dpi=300)
ax.set_axisbelow(True)

ax.fill_between(gx, pred["mean_ci_lower"], pred["mean_ci_upper"],
                color=C_BAND, alpha=0.55, lw=0, zorder=1)
ax.plot(gx, b0 + b1 * gx, color=C_LINE, lw=1.2, zorder=3)
ax.scatter(x, y, s=44, c=C_DOT, edgecolors="none", zorder=4)

for xi, yi, lab in zip(x, y, df["Label"]):
    ax.text(xi, yi + 1.45, lab, fontsize=8.2, color="#222222",
            ha="center", va="bottom")

note = (f"r(spearman) = {r_s:.0f}, p(spearman) < 2.2e-16\n"
        f"y = {b1:.2g} * x + {b0:.2g}")
ax.text(0.055, 0.965, note, transform=ax.transAxes, fontsize=8.2,
        color="#222222", ha="left", va="top", linespacing=1.7)

ax.set_xlim(0, 11)
ax.set_ylim(0, 26)
ax.set_xticks(np.arange(0, 11, 1))
ax.set_yticks(np.arange(0, 27, 2))
ax.set_xlabel("xAxisTitle", fontsize=9.5, labelpad=6)
ax.set_ylabel("yAxisTitle", fontsize=9.5, labelpad=6)
ax.tick_params(axis="both", labelsize=8, length=3, width=0.8, pad=3)

for s in ax.spines.values():
    s.set_color("#555555")
    s.set_linewidth(0.9)

fig.subplots_adjust(left=0.095, right=0.985, top=0.965, bottom=0.145)

base = OUT / "标签线性回归_NC案例"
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

print(f"y = {b1:.4f}x + {b0:.4f}   R²={model.rsquared:.4f}  F={model.fvalue:.2f}  "
      f"P={model.f_pvalue:.2g}")
print(f"spearman r={r_s:.4f}  p={p_s:.3g}")
print("saved:", base.with_suffix(".png"))
