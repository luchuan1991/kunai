# -*- coding: utf-8 -*-
"""多项式回归（分组二次拟合 + 置信带）平台卡片复现。

数据：data/regression/多项式回归.xlsx，120 行 = 3 个物种 × 40。
    x = Phylogenetic distance，y = LRR，group = Focal species identity。
参数：最高次方 2、相关性检测 pearson、保留 4 位有效数字。
模型：各组独立 OLS  y = b0 + b1*x + b2*x^2，置信带为预测均值的 95% CI（t 分布、delta 法）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy import stats

XLSX = "data/regression/多项式回归.xlsx"
OUT = Path("figures/多项式回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

GROUPS = [
    ("Celosia argentea", "#E0A877"),
    ("Senna occidentalis", "#9327C8"),
    ("Setaria viridis", "#7189DC"),
]
BAND = "#9E9E9E"
BAND_ALPHA = 0.22

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 1.0,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})


def sig4(v):
    """4 位有效数字的字符串（与平台"保留有效数字位数"一致）。"""
    return f"{v:.4g}"


df = pd.read_excel(XLSX)
df.columns = ["grp", "y", "x"]

fig, ax = plt.subplots(figsize=(7.0, 5.3), dpi=300)
ax.set_axisbelow(True)

notes = []
x_max_all = 0.0

for name, color in GROUPS:
    sub = df[df["grp"] == name]
    xx = sub["x"].to_numpy(float)
    yy = sub["y"].to_numpy(float)
    n = len(sub)

    ax.scatter(xx, yy, s=46, c=color, alpha=0.82, edgecolors="none", zorder=2)

    X = np.column_stack([np.ones(n), xx, xx ** 2])
    beta, *_ = np.linalg.lstsq(X, yy, rcond=None)
    resid = yy - X @ beta
    dof = n - 3
    s2 = float(resid @ resid) / dof
    cov = np.linalg.inv(X.T @ X) * s2
    tq = stats.t.ppf(0.975, dof)

    gx = np.linspace(0, xx.max(), 300)
    G = np.column_stack([np.ones_like(gx), gx, gx ** 2])
    fit = G @ beta
    se = np.sqrt(np.einsum("ij,jk,ik->i", G, cov, G))

    ax.fill_between(gx, fit - tq * se, fit + tq * se, color=BAND,
                    alpha=BAND_ALPHA, lw=0, zorder=3)
    ax.plot(gx, fit, color=color, lw=2.0, zorder=4)

    r, p = stats.pearsonr(xx, yy)
    notes.append((color, f"cor = {sig4(r)} ; p = {sig4(p)}"))
    x_max_all = max(x_max_all, xx.max())

for i, (color, txt) in enumerate(notes):
    ax.text(0.022, 0.965 - i * 0.048, txt, transform=ax.transAxes,
            color=color, fontsize=6.6, ha="left", va="top")

ax.set_xlim(0, 2.0)
ax.set_ylim(-3, 3)
ax.set_xticks([0, 0.5, 1.0, 1.5, 2.0])
ax.set_xticklabels(["0", "0.5", "1", "1.5", "2"])
ax.set_yticks(np.arange(-3, 3.1, 1))
ax.set_xlabel("X", fontsize=13, fontweight="bold", labelpad=6)
ax.set_ylabel("Y", fontsize=13, fontweight="bold", labelpad=6)
ax.tick_params(axis="both", labelsize=11, length=4, width=1.0, pad=5)

for s in ax.spines.values():
    s.set_color("#222222")
    s.set_linewidth(1.0)

handles = [Line2D([], [], marker="s", ls="none", markersize=9,
                  markerfacecolor=c, markeredgecolor="none", label=g)
           for g, c in GROUPS]
ax.legend(handles=handles, title="Gender", loc="center left",
          bbox_to_anchor=(1.01, 0.62), frameon=False, fontsize=9.0,
          title_fontsize=9.0, handlelength=0.8, handletextpad=0.55,
          labelspacing=0.55, borderaxespad=0)

fig.subplots_adjust(left=0.095, right=0.72, top=0.97, bottom=0.105)

base = OUT / "多项式回归_分组二次拟合"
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

for color, txt in notes:
    print(txt)
print("saved:", base.with_suffix(".png"))
