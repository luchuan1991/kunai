# -*- coding: utf-8 -*-
"""线性回归散点图（分组着色 + 回归线）平台卡片复现。

数据：data/regression/线性回归散点图.xlsx，9 行；name / Group / value1（x）/ value2（y）。
全部点做简单线性回归，散点按 Group 着色并标注样本名，灰色为 95% 置信带，
左上角给出回归方程与 Pearson R、p。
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

XLSX = "data/regression/线性回归散点图.xlsx"
OUT = Path("figures/线性回归散点图_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

GROUPS = {"A": "#D5BBA5", "B": "#963F31", "C": "#9E2CB1"}
C_LINE = "#222222"
C_BAND = "#BEBEBE"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
x, y = df["value1"].to_numpy(float), df["value2"].to_numpy(float)

model = sm.OLS(y, sm.add_constant(x)).fit()
b0, b1 = model.params
r, p = stats.pearsonr(x, y)

fig, ax = plt.subplots(figsize=(6.6, 5.0), dpi=300)
ax.set_axisbelow(True)

gx = np.linspace(0, 9, 200)
pf = model.get_prediction(sm.add_constant(gx)).summary_frame(alpha=0.05)
ax.fill_between(gx, pf["mean_ci_lower"], pf["mean_ci_upper"],
                color=C_BAND, alpha=0.45, lw=0, zorder=1)
ax.plot(gx, b0 + b1 * gx, color=C_LINE, lw=1.0, zorder=3)

for grp, color in GROUPS.items():
    sub = df[df["Group"] == grp]
    ax.scatter(sub["value1"], sub["value2"], s=48, c=color,
               alpha=0.95, edgecolors="none", zorder=4, label=grp)

LAB_DY = {"B2": -0.55}
for _, row in df.iterrows():
    dy = LAB_DY.get(row["name"], 0.16)
    ax.text(row["value1"] + 0.18, row["value2"] + dy, row["name"],
            fontsize=6.2, color="#333333", ha="left",
            va="bottom" if dy > 0 else "top")

note = (f"Regression line: y = {b1:.4g} * x + {b0:.4g}\n"
        f"value1 vs. value2: R = {r:.4g} p-value = {p:.3g}")
ax.text(0.022, 0.978, note, transform=ax.transAxes, fontsize=5.9,
        color="#222222", ha="left", va="top", linespacing=1.8)

ax.set_xlim(0, 9)
ax.set_ylim(0, 12)
ax.set_xticks(np.arange(0, 10, 1))
ax.set_yticks(np.arange(0, 13, 1))
ax.set_xlabel("value1", fontsize=9.5, labelpad=6)
ax.set_ylabel("value2", fontsize=9.5, labelpad=6)
ax.tick_params(axis="both", labelsize=7.5, length=3, width=0.8, pad=3)

for s in ax.spines.values():
    s.set_color("#888888")
    s.set_linewidth(0.8)

handles = [Line2D([], [], marker="s", ls="none", markersize=8,
                  markerfacecolor=c, markeredgecolor="none", label=g)
           for g, c in GROUPS.items()]
ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.01, 0.50),
          frameon=False, fontsize=8, handlelength=0.9, handletextpad=0.45,
          labelspacing=0.5, borderaxespad=0)

fig.subplots_adjust(left=0.115, right=0.885, top=0.965, bottom=0.115)

base = OUT / "线性回归散点图_分组着色"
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

print(f"y = {b1:.4f}x + {b0:.4f}   R²={model.rsquared:.4f}")
print(f"pearson R={r:.4f}  p={p:.5f}")
print("saved:", base.with_suffix(".png"))
