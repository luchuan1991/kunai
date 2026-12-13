# -*- coding: utf-8 -*-
"""拟合曲线散点图（散点 + 平滑曲线）平台卡片复现。

数据：data/regression/拟合曲线散点图.xlsx，165 行；MSC（x）、Myeloid（y）。
曲线用平滑样条（UnivariateSpline，s≈70）拟合，形状为单峰：升到 x≈8 处约 3.2 后回落。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy.interpolate import UnivariateSpline

XLSX = "data/regression/拟合曲线散点图.xlsx"
OUT = Path("figures/拟合曲线散点图_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_DOT = "#1F6FE5"
C_LINE = "#E8505B"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX).sort_values("MSC")
x, y = df["MSC"].to_numpy(float), df["Myeloid"].to_numpy(float)

spline = UnivariateSpline(x, y, s=60)
gx = np.linspace(x.min(), x.max(), 400)

fig, ax = plt.subplots(figsize=(5.6, 4.4), dpi=300)
ax.set_axisbelow(True)

ax.scatter(x, y, s=11, c=C_DOT, alpha=0.9, edgecolors="none", zorder=2)
ax.plot(gx, spline(gx), color=C_LINE, lw=1.6, zorder=3)

ax.set_xlim(0, 12)
ax.set_ylim(0, 7)
ax.set_xticks(np.arange(0, 13, 2))
ax.set_yticks(np.arange(0, 8, 1))
ax.set_xlabel("X axis", fontsize=9, labelpad=6)
ax.set_ylabel("Y axis", fontsize=9, labelpad=6)
ax.tick_params(axis="both", labelsize=7.5, length=3, width=0.8, pad=3)

for s in ax.spines.values():
    s.set_color("#666666")
    s.set_linewidth(0.9)

handles = [
    Line2D([], [], marker="o", ls="none", markersize=3.6,
           markerfacecolor=C_DOT, markeredgecolor="none", label="original values"),
    Line2D([], [], color=C_LINE, lw=1.6, label="fitted values"),
]
ax.legend(handles=handles, loc="lower right", bbox_to_anchor=(0.99, 0.02),
          frameon=False, fontsize=6.5, handlelength=1.6,
          handletextpad=0.5, labelspacing=0.45, borderaxespad=0)

fig.subplots_adjust(left=0.10, right=0.985, top=0.975, bottom=0.115)

base = OUT / "拟合曲线散点图_平滑拟合"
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

print(f"n={len(df)}  x {x.min():.2f}–{x.max():.2f}  y {y.min():.2f}–{y.max():.2f}")
print("曲线上若干点:", np.round(spline(np.array([0, 2, 4, 6, 8, 10, 11])), 2))
print("saved:", base.with_suffix(".png"))
