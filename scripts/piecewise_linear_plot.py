# -*- coding: utf-8 -*-
"""分段线性回归（单断点，连续）平台卡片复现。

数据：data/regression/分段线性回归.xlsx，200 行；age（x）、wage（y）。
模型：y = b0 + b1·min(x, c) + b2·max(x − c, 0)，在断点 c 处连续。
断点由网格搜索最小化残差平方和自动确定；左上角标注两段方程。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

XLSX = "data/regression/分段线性回归.xlsx"
OUT = Path("figures/分段线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
x, y = df.iloc[:, 0].to_numpy(float), df.iloc[:, 1].to_numpy(float)

best = None
for c in np.arange(x.min() + 1, x.max() - 1, 0.02):
    X = np.column_stack([np.ones_like(x), np.minimum(x, c), np.maximum(x - c, 0)])
    m = sm.OLS(y, X).fit()
    if best is None or m.ssr < best[0]:
        best = (m.ssr, c, m)

_, c, model = best
b0, b1, b2 = model.params

fig, ax = plt.subplots(figsize=(6.0, 5.0), dpi=300)
ax.set_axisbelow(True)

ax.scatter(x, y, s=20, facecolors="none", edgecolors="#333333",
           linewidths=0.6, zorder=3)

gx = np.linspace(8, 76, 400)
ax.plot(gx, b0 + b1 * np.minimum(gx, c) + b2 * np.maximum(gx - c, 0),
        color="#111111", lw=2.0, zorder=4)

ax.text(0.035, 0.955, f"y = {b0:.3f} + {b1:.3f} * x",
        transform=ax.transAxes, fontsize=7.4, ha="left", va="top")
ax.text(0.035, 0.918, f"y = {b0 + b1 * c:.3f} + {b2:.3f} * (x - {c:.3f})",
        transform=ax.transAxes, fontsize=7.4, ha="left", va="top")

ax.set_xlim(8, 76)
ax.set_ylim(30, 320)
ax.set_xticks(np.arange(10, 61, 10))
ax.set_yticks(np.arange(50, 301, 50))
ax.tick_params(axis="both", labelsize=7.5, length=3, width=0.8, pad=3)

for s in ax.spines.values():
    s.set_color("#333333")
    s.set_linewidth(1.0)

fig.subplots_adjust(left=0.115, right=0.975, top=0.965, bottom=0.105)

base = OUT / "分段线性回归_单断点"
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

print(f"断点 c = {c:.3f}")
print(f"段1: y = {b0:.3f} + {b1:.3f}x   (x ≤ c)")
print(f"段2: y = {b0 + b1 * c:.3f} + {b2:.3f}(x - {c:.3f})   (x > c)")
print(f"R²={model.rsquared:.4f}  n={len(df)}")
print("saved:", base.with_suffix(".png"))
