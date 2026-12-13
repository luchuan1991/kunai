# -*- coding: utf-8 -*-
"""线性回归散点图（单组，含 Spearman）平台卡片复现。

数据：data/regression/线性回归.xlsx，566 行；MSC（x）、Myeloid（y）。
OLS 拟合直线 + 95% 置信带；顶部标注 Spearman rho、p 与 R²，线旁标注方程（4 位有效数字）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

XLSX = "data/regression/线性回归.xlsx"
OUT = Path("figures/线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_DOT = "#E8834A"
C_LINE = "#222222"
C_BAND = "#D4D4D4"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
x, y = df.iloc[:, 0].to_numpy(float), df.iloc[:, 1].to_numpy(float)

model = sm.OLS(y, sm.add_constant(x)).fit()
b0, b1 = model.params
rho, p = stats.spearmanr(x, y)

fig, ax = plt.subplots(figsize=(5.6, 5.2), dpi=300)
ax.set_axisbelow(True)

gx = np.linspace(0, 5, 200)
pf = model.get_prediction(sm.add_constant(gx)).summary_frame(alpha=0.05)
ax.fill_between(gx, pf["mean_ci_lower"], pf["mean_ci_upper"],
                color=C_BAND, alpha=0.5, lw=0, zorder=2)
ax.plot(gx, b0 + b1 * gx, color=C_LINE, lw=1.1, zorder=3)
ax.scatter(x, y, s=10, c=C_DOT, alpha=0.72, edgecolors="none", zorder=4)

ax.text(0.03, 1.005, f"rho = {rho:.4g} ; p = {p:.4g} ; R^2 = {model.rsquared:.4g}",
        transform=ax.transAxes, fontsize=7.2, ha="left", va="bottom")
ax.text(2.45, b0 + b1 * 2.45 + 0.08, f"y = {b1:.4g} * x + {b0:.4g}",
        fontsize=6.2, color="#222222", ha="left", va="bottom")

ax.set_xlim(0, 5)
ax.set_ylim(0, 3)
ax.set_xticks(np.arange(0, 6, 1))
ax.set_yticks([0, 0.5, 1, 1.5, 2, 2.5, 3])
ax.set_xlabel("MSC", fontsize=9, labelpad=6)
ax.set_ylabel("Myeloid", fontsize=9, labelpad=6)
ax.tick_params(axis="both", labelsize=7.5, length=3, width=0.8, pad=3,
               direction="out", top=True, right=True)

for s in ax.spines.values():
    s.set_color("#333333")
    s.set_linewidth(1.0)

fig.subplots_adjust(left=0.115, right=0.975, top=0.925, bottom=0.115)

base = OUT / "线性回归_单组散点拟合"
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

print(f"y = {b1:.4f}x + {b0:.4f}  R²={model.rsquared:.4f}")
print(f"spearman rho={rho:.4f}  p={p:.3g}  n={len(df)}")
print("saved:", base.with_suffix(".png"))
