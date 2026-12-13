# -*- coding: utf-8 -*-
"""LOESS 回归（两组局部加权回归）平台卡片复现。

数据：data/regression/LOESS回归.xlsx，236 行；sex(f/m)、ageYear、heightIn。
注意：截图是 HIV / Non-HIV 的病毒载量数据（x 0–22 天、y 3–12），与本文件的
身高-年龄数据不是同一份；此处按文件数据出图，仅沿用截图的版式（双色散点 +
LOESS 曲线 + 置信带 + 右侧图例）。

参数：带宽 frac = 0.75、多项式阶数 2（局部二次加权回归，tricube 权重）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

XLSX = "data/regression/LOESS回归.xlsx"
OUT = Path("figures/LOESS回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

FRAC, DEG = 0.75, 2
STYLE = {"m": "#3B5B8C", "f": "#E8505B"}

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})


def loess(x, y, grid, frac=0.75, deg=2):
    """局部多项式回归，返回预测值与标准误。"""
    n = len(x)
    k = max(int(np.ceil(frac * n)), deg + 1)
    pred = np.empty(len(grid))
    se = np.empty(len(grid))
    for i, x0 in enumerate(grid):
        d = np.abs(x - x0)
        h = np.sort(d)[k - 1]
        if h <= 0:
            h = 1e-9
        u = np.clip(d / h, 0, 1)
        w = (1 - u ** 3) ** 3
        Xd = np.column_stack([(x - x0) ** p for p in range(deg + 1)])
        WX = Xd * w[:, None]
        A = Xd.T @ WX
        try:
            Ainv = np.linalg.inv(A)
        except np.linalg.LinAlgError:
            Ainv = np.linalg.pinv(A)
        beta = Ainv @ (WX.T @ y)
        pred[i] = beta[0]
        resid = y - Xd @ beta
        s2 = float((w * resid ** 2).sum() / max(w.sum() - deg - 1, 1))
        se[i] = np.sqrt(max(s2 * Ainv[0, 0], 0))
    return pred, se


df = pd.read_excel(XLSX)
fig, ax = plt.subplots(figsize=(6.4, 4.4), dpi=300)
ax.set_axisbelow(True)

handles = []
for grp in ["m", "f"]:
    sub = df[df["sex"] == grp]
    x = sub["ageYear"].to_numpy(float)
    y = sub["heightIn"].to_numpy(float)
    color = STYLE[grp]

    ax.scatter(x, y, s=14, c=color, alpha=0.75, edgecolors="none", zorder=2)

    grid = np.linspace(x.min(), x.max(), 160)
    pred, se = loess(x, y, grid, FRAC, DEG)
    ax.fill_between(grid, pred - 1.96 * se, pred + 1.96 * se,
                    color=color, alpha=0.22, lw=0, zorder=1)
    ax.plot(grid, pred, color=color, lw=1.6, zorder=3)

    handles.append(Line2D([], [], marker="s", ls="none", markersize=7,
                          markerfacecolor=color, markeredgecolor="none", label=grp))

ax.set_xlim(11.4, 17.7)
ax.set_ylim(48, 74)
ax.set_xticks(np.arange(11, 18, 1))
ax.set_yticks(np.arange(50, 71, 5))
ax.set_xlabel("ageYear", fontsize=10, labelpad=6)
ax.set_ylabel("heightIn", fontsize=10, labelpad=6)
ax.tick_params(axis="both", labelsize=8, length=3, width=0.8, pad=3)

for s in ax.spines.values():
    s.set_color("#555555")
    s.set_linewidth(0.9)

ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.015, 0.50),
          frameon=False, fontsize=8, handlelength=0.9, handletextpad=0.5,
          labelspacing=0.55, borderaxespad=0)

fig.subplots_adjust(left=0.105, right=0.90, top=0.975, bottom=0.115)

base = OUT / "LOESS回归_分组局部拟合"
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

print(f"frac={FRAC}  degree={DEG}  n={len(df)}  (m={(df.sex=='m').sum()}, f={(df.sex=='f').sum()})")
print("saved:", base.with_suffix(".png"))
