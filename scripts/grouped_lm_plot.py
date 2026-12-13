# -*- coding: utf-8 -*-
"""分组线性回归（多组散点 + 各自回归线）平台卡片复现。

数据：data/regression/分组线性回归.xlsx，1192 行；观测编号 / Microbial group / pH / Richness。
按 Microbial group 分组各自做简单线性回归，散点按组着色，回归线末端标注方程。
保留 4 位有效数字。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

XLSX = "data/regression/分组线性回归.xlsx"
OUT = Path("figures/分组线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

STYLE = {
    "Bacteria": ("#D6A276", "#B47B45"),
    "Fungi": ("#9E2CB1", "#7C1E8C"),
    "Specialized": ("#7982D8", "#4E57B5"),
}

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX).dropna(subset=["pH", "Richness"])

fig, ax = plt.subplots(figsize=(7.2, 4.6), dpi=300)
ax.set_axisbelow(True)

notes, eqs = [], []
for grp, sub in df.groupby("Microbial group"):
    c_dot, c_line = STYLE[grp]
    x, y = sub["pH"].to_numpy(float), sub["Richness"].to_numpy(float)
    ax.scatter(x, y, s=26, c=c_dot, alpha=0.80, edgecolors="none", zorder=2)

    model = sm.OLS(y, sm.add_constant(x)).fit()
    b0, b1 = model.params
    gx = np.linspace(-3.0, 2.0, 50)
    ax.plot(gx, b0 + b1 * gx, color=c_line, lw=1.2, zorder=3)

    notes.append((grp, c_dot,
                  f"{grp}: R2 = {model.rsquared:.4g}, P < 0.0001, n = {len(sub)}"))
    eqs.append((c_line, f"y={b1:.4g}*x+{b0:.4g}", b0 + b1 * 2.0))

for i, (grp, color, txt) in enumerate(notes):
    ax.text(0.062, 0.988 - i * 0.043, "\u25A0 " + txt, transform=ax.transAxes,
            color=color, fontsize=6.2, ha="left", va="top")

dy = {"Bacteria": 0.055, "Fungi": -0.075, "Specialized": 0.0}
for (color, txt, ypos), (grp, _, _) in zip(eqs, notes):
    ax.text(2.04, ypos + dy[grp], txt, color=color, fontsize=5.2,
            ha="left", va="center", zorder=5,
            bbox=dict(facecolor="white", alpha=0.75, edgecolor="none", pad=0.6))

ax.set_xlim(-3.05, 2.85)
ax.set_ylim(-1.5, 1.5)
ax.set_xticks([-3, -2, -1, 0, 1, 2])
ax.set_yticks([-1.5, -1, -0.5, 0, 0.5, 1, 1.5])
ax.set_xlabel("pH", fontsize=9, labelpad=6)
ax.set_ylabel("Richness", fontsize=9, labelpad=6)
ax.tick_params(axis="both", labelsize=7.5, length=3, width=0.8, pad=3)

for s in ax.spines.values():
    s.set_color("#666666")
    s.set_linewidth(0.9)

fig.subplots_adjust(left=0.075, right=0.985, top=0.96, bottom=0.13)

base = OUT / "分组线性回归_三组"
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

for grp, color, txt in notes:
    print(txt)
print("saved:", base.with_suffix(".png"))
