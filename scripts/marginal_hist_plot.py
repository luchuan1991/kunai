# -*- coding: utf-8 -*-
"""边界柱状线性回归散点图（散点 + 边缘直方图）平台卡片复现。

数据：data/regression/边界柱状线性回归散点图.xlsx，177 行；x 为自变量、y 为因变量。
主图散点 + OLS 回归线 + 95% 置信带；顶部与右侧为对应变量的频次直方图。
上方标注回归方程 / R² / F / P / n，下方标注 Spearman 秩相关。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

XLSX = "data/regression/边界柱状线性回归散点图.xlsx"
OUT = Path("figures/边界柱状回归散点图_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_DOT = "#E8834A"
C_LINE = "#222222"
C_BAND = "#D4D4D4"
C_HX = "#4AA3C0"
C_HY = "#E8505B"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.8,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
x = df.iloc[:, 0].to_numpy(float)
y = df.iloc[:, 1].to_numpy(float)

model = sm.OLS(y, sm.add_constant(x)).fit()
b0, b1 = model.params
r_s, p_s = stats.spearmanr(x, y)

fig = plt.figure(figsize=(6.6, 5.4), dpi=300)
gs = gridspec.GridSpec(2, 2, width_ratios=[4.2, 1], height_ratios=[1, 4.2],
                       wspace=0.02, hspace=0.02,
                       left=0.10, right=0.975, top=0.885, bottom=0.135)
ax_top = fig.add_subplot(gs[0, 0])
ax = fig.add_subplot(gs[1, 0])
ax_r = fig.add_subplot(gs[1, 1])

# 顶部：x 的分布
ax_top.hist(x, bins=20, color=C_HX, edgecolor="#1E5B70", lw=0.4)
ax_top.set_xlim(0, 2.5)
ax_top.axis("off")

# 右侧：y 的分布
ax_r.hist(y, bins=20, orientation="horizontal", color=C_HY,
          edgecolor="#8E2A30", lw=0.4)
ax_r.set_ylim(0, 1.4)
ax_r.axis("off")

# 主图
ax.set_axisbelow(True)
ax.grid(color="#DDDDDD", lw=0.6, alpha=0.7)

gx = np.linspace(0, 2.5, 200)
pf = model.get_prediction(sm.add_constant(gx)).summary_frame(alpha=0.05)
ax.fill_between(gx, pf["mean_ci_lower"], pf["mean_ci_upper"],
                color=C_BAND, alpha=0.55, lw=0, zorder=2)
ax.plot(gx, b0 + b1 * gx, color=C_LINE, lw=1.2, zorder=3)
ax.scatter(x, y, s=16, c=C_DOT, alpha=0.75, edgecolors="none", zorder=4)

ax.set_xlim(0, 2.5)
ax.set_ylim(0, 1.4)
ax.set_xticks(np.arange(0, 2.6, 0.5))
ax.set_yticks(np.arange(0, 1.5, 0.2))
ax.tick_params(axis="both", labelsize=6.5, length=2.4, width=0.7, pad=2)

for s in ax.spines.values():
    s.set_color("#888888")
    s.set_linewidth(0.8)

fig.text(0.10, 0.925,
         f"y = {b1:.4f} * x + {b0:.4f}, R\u00b2={model.rsquared:.4f}, "
         f"F={model.fvalue:.2f}, P$_{{OLS}}$={model.f_pvalue:.4g}, n={len(df)}",
         fontsize=6.4, color="#222222", ha="left", va="bottom")
fig.text(0.10, 0.055,
         f"r$_{{spearman}}$ = {r_s:.4f}, p$_{{spearman}}$ < 2.2e-16",
         fontsize=6.4, color="#222222", ha="left", va="top")

base = OUT / "边界柱状回归散点图_含边缘直方图"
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

print(f"y = {b1:.4f}x + {b0:.4f}  R²={model.rsquared:.4f}  F={model.fvalue:.2f}  "
      f"P={model.f_pvalue:.4g}  n={len(df)}")
print(f"spearman r={r_s:.4f}  p={p_s:.3g}")
print("saved:", base.with_suffix(".png"))
