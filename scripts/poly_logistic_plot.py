# -*- coding: utf-8 -*-
"""多项式逻辑回归（二次，分组曲线 + 置信带）平台卡片复现。

数据：data/prediction_model/多项式逻辑回归.xlsx，90 行；自变量 age（第2列）、分组 sex（第3列）、
因变量 survived（第4列），最高次方 2。
做法：按 sex 分组各自拟合 logistic 回归（Binomial GLM），
置信带为预测概率的 95% CI（delta 法，概率尺度）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from matplotlib.lines import Line2D

XLSX = "data/prediction_model/多项式逻辑回归.xlsx"
OUT = Path("figures/多项式逻辑回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

GROUPS = [("Male", "#D9A277"), ("Female", "#A237B4")]
BAND = "#A0A0A0"
BAND_ALPHA = 0.28

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
df.columns = ["family", "age", "sex", "survived"]

fig, ax = plt.subplots(figsize=(5.9, 5.1), dpi=300)
ax.set_axisbelow(True)

summary = []
for name, color in GROUPS:
    sub = df[df["sex"] == name]
    x = sub["age"].to_numpy(float)
    y = sub["survived"].to_numpy(float)

    X = np.column_stack([np.ones_like(x), x, x ** 2])
    res = sm.GLM(y, X, family=sm.families.Binomial()).fit()
    b0, b1, b2 = res.params

    gx = np.linspace(0, 71, 300)
    G = np.column_stack([np.ones_like(gx), gx, gx ** 2])
    p = res.predict(G)
    dp = p * (1 - p)
    grad = np.column_stack([dp, dp * gx, dp * gx ** 2])
    se = np.sqrt(np.einsum("ij,jk,ik->i", grad, res.cov_params(), grad))
    lo, hi = np.clip(p - 1.96 * se, 0, 1.05), np.clip(p + 1.96 * se, 0, 1.05)

    ax.fill_between(gx, lo, hi, color=BAND, alpha=BAND_ALPHA, lw=0, zorder=1)
    ax.scatter(x, y, s=38, c=color, alpha=0.70, edgecolors="none", zorder=2)
    ax.plot(gx, p, color=color, lw=1.7, zorder=3)

    summary.append((name, b0, b1, b2, float(p[0]), float(p[-1])))

ax.set_xlim(0, 71.5)
ax.set_ylim(-0.1, 1.1)
ax.set_xticks(np.arange(0, 71, 10))
ax.set_yticks([-0.1, 0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.1])
ax.set_yticklabels(["-0.1", "0", "0.2", "0.4", "0.6", "0.8", "1", "1.1"])
ax.set_xlabel("X", fontsize=12, fontweight="bold", labelpad=6)
ax.set_ylabel("Y", fontsize=12, fontweight="bold", labelpad=6)
ax.tick_params(axis="both", labelsize=9, length=3.5, width=0.9, pad=4)

for s in ax.spines.values():
    s.set_color("#8C8C8C")
    s.set_linewidth(0.9)

handles = [Line2D([], [], marker="s", ls="none", markersize=7,
                  markerfacecolor=c, markeredgecolor="none", label=g)
           for g, c in GROUPS]
ax.legend(handles=handles, title="Gender", loc="center left",
          bbox_to_anchor=(1.015, 0.50), frameon=False, fontsize=8.5,
          title_fontsize=8.5, handlelength=0.7, handletextpad=0.5,
          labelspacing=0.55, borderaxespad=0)

fig.subplots_adjust(left=0.13, right=0.83, top=0.97, bottom=0.115)

base = OUT / "多项式逻辑回归_分组曲线"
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

for name, b0, b1, b2, p0, p70 in summary:
    print(f"{name:7s} logit = {b0:+.4f} {b1:+.5f}*age {b2:+.6f}*age^2   "
          f"P(0)={p0:.3f}  P(70)={p70:.3f}")
print("saved:", base.with_suffix(".png"))
