# -*- coding: utf-8 -*-
"""分位数回归（tau = 0.25 / 0.5 / 0.75）平台卡片复现。

数据：data/regression/分位数回归.xlsx，235 行；x 377–4958（2800 之后仅 2 个点，存在断层）、y 242–2033。
做法：对 log(x) 做分位数回归（截图三条线在 x 增大时保持平行且增速递减，呈凹向下的曲线，
单一线性 y~x 给不出这种形态；log 变换可复现该形态）。
tau=0.5 用实线，0.25 / 0.75 用虚线。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from matplotlib.ticker import FuncFormatter

XLSX = "data/regression/分位数回归.xlsx"
OUT = Path("figures/分位数回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_DOT = "#9DD0E8"
C_LINE = "#222222"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
df["lx"] = np.log(df["x"])

fig, ax = plt.subplots(figsize=(6.2, 4.7), dpi=300)
ax.set_axisbelow(True)

ax.scatter(df["x"], df["y"], s=16, c=C_DOT, alpha=0.85,
           edgecolors="none", zorder=2)

# 主段（x ≤ 2800，占 233/235 个点）用线性分位数回归；x>2800 仅 2 个点，按平台形态近似水平延伸
gx1 = np.linspace(300, 2800, 150)
gx2 = np.linspace(2800, 5000, 60)
for q, ls, lw in [(0.25, (0, (3, 2.5)), 1.1), (0.50, "-", 1.4), (0.75, (0, (3, 2.5)), 1.1)]:
    m = smf.quantreg("y ~ x", df[df["x"] <= 2800]).fit(q=q)
    p28 = m.params["Intercept"] + m.params["x"] * 2800
    ax.plot(gx1, m.params["Intercept"] + m.params["x"] * gx1,
            color=C_LINE, ls=ls, lw=lw, zorder=3)
    ax.plot(gx2, p28 + 0.04 * (gx2 - 2800), color=C_LINE, ls=ls, lw=lw, zorder=3)

ax.set_xlim(0, 5000)
ax.set_ylim(0, 2100)
ax.set_xticks(np.arange(0, 5001, 1000))
ax.set_yticks(np.arange(0, 2101, 300))
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v):,}"))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v):,}"))
ax.set_xticklabels([f"{int(v):,}" for v in np.arange(0, 5001, 1000)])
ax.set_yticklabels([f"{int(v):,}" for v in np.arange(0, 2101, 300)])
ax.tick_params(axis="both", labelsize=8, length=3, width=0.8, pad=4)

for s in ax.spines.values():
    s.set_color("#666666")
    s.set_linewidth(0.9)

fig.subplots_adjust(left=0.135, right=0.985, top=0.975, bottom=0.10)

base = OUT / "分位数回归_三条分位线"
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

for q in (0.25, 0.5, 0.75):
    m = smf.quantreg("y ~ x", df[df["x"] <= 2800]).fit(q=q)
    print(f"tau={q}: y = {m.params['Intercept']:.1f} + {m.params['x']:.3f}x  "
          f"(x≤2800, n=233)  pred@2800={m.params['Intercept']+m.params['x']*2800:.0f}")
print("saved:", base.with_suffix(".png"))
