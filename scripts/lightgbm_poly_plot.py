# -*- coding: utf-8 -*-
"""lightGBM 非线性回归 图1（散点 + 五次多项式拟合 + 底部直方图）平台卡片复现。

数据：data/prediction_model/lightGBM非线性回归.xlsx，100 行；y 与 x1–x8（均 0–1）。
图1 的横轴是 x1：对 y ~ x1 做 5 次多项式拟合，曲线加 95% 置信带，
底部为 x1 的频次直方图（sturges 分区）。顶部标注五次多项式方程。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

XLSX = "data/prediction_model/lightGBM非线性回归.xlsx"
OUT = Path("figures/lightGBM非线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_DOT = "#5B5BD6"
C_CURVE = "#F5C518"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
x, y = df["x1"].to_numpy(float), df["y"].to_numpy(float)
DEG = 5

X = np.column_stack([x ** k for k in range(DEG + 1)])
model = sm.OLS(y, X).fit()

gx = np.linspace(0, 1, 400)
G = np.column_stack([gx ** k for k in range(DEG + 1)])
pf = model.get_prediction(G).summary_frame(alpha=0.05)

fig = plt.figure(figsize=(7.4, 4.6), dpi=300)
gs = fig.add_gridspec(2, 1, height_ratios=[4.6, 1], hspace=0.0,
                      left=0.085, right=0.985, top=0.965, bottom=0.075)
ax = fig.add_subplot(gs[0])
axh = fig.add_subplot(gs[1], sharex=ax)

ax.fill_between(gx, pf["mean_ci_lower"], pf["mean_ci_upper"],
                color=C_CURVE, alpha=0.38, lw=0, zorder=2)
ax.plot(gx, pf["mean"], color=C_CURVE, lw=2.0, zorder=3)
ax.scatter(x, y, s=15, c=C_DOT, alpha=0.95, edgecolors="none", zorder=4)

ax.set_ylim(0, 7)
ax.set_yticks(np.arange(0, 8, 1))
ax.tick_params(axis="y", labelsize=7.5, length=3, width=0.8, pad=3)
ax.tick_params(axis="x", labelbottom=False, length=0)
for s in ("right", "top"):
    ax.spines[s].set_visible(False)

n = len(df)
bins = int(np.ceil(np.log2(n))) + 1          # sturges
axh.hist(x, bins=bins, color="#000000", edgecolor="#FFFFFF", lw=0.8)
axh.set_yticks([])
axh.tick_params(axis="x", labelsize=7.5, length=3, width=0.8, pad=3)
axh.set_xlim(0, 1)
for s in ("right", "top", "left"):
    axh.spines[s].set_visible(False)

coef = model.params
terms = " + ".join(f"{coef[k]:.4f}x" + ("" if k == 0 else ("\u00b2" if k == 2 else
                  ("\u00b3" if k == 3 else f"^{k}")) if k > 1 else "") for k in range(DEG + 1))
eq = "y=" + "".join(
    (f"{coef[0]:.4f}" if k == 0 else
     f"{'+' if coef[k] >= 0 else '-'}{abs(coef[k]):.4f}x" +
     ("" if k == 1 else ("\u00b2" if k == 2 else ("\u00b3" if k == 3 else f"^{k}"))))
    for k in range(DEG + 1))
ax.text(0.004, 0.985, eq, transform=ax.transAxes, fontsize=7.4,
        color="#222222", ha="left", va="top")

base = OUT / "lightGBM非线性回归_多项式拟合法"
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

print(eq)
print(f"R²={model.rsquared:.4f}  n={n}  sturges bins={bins}")
print("saved:", base.with_suffix(".png"))
