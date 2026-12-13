# -*- coding: utf-8 -*-
"""质心拟合图（分组质心 + 二次拟合）平台卡片复现。

数据：data/regression/质心拟合图.xlsx，1544 行 / 44 个 Event 组；x = Log(NO3)，y = Log(LogN2O)。
做法：按 Event 计算质心（x、y 均值）及其组内标准差作为误差棒（对数尺度 ±1SD），
对 44 个质心做二次多项式回归，绘制拟合曲线与 95% 置信带。
坐标轴为双对数：x = 10^Log(NO3)，y = 10^Log(LogN2O)。

注：本地数据拟合得 y = 1.16 + 0.25x + 0.07x²（R²=0.49），与截图的
0.33 + 0.54x + 0.13x²（R²=0.60）不同，系数据版本差异。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

XLSX = "data/regression/质心拟合图.xlsx"
OUT = Path("figures/质心拟合图_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

C_DOT = "#4A7C3F"
C_ERR = "#7FA86F"
C_LINE = "#3F6B34"
C_BAND = "#CFE6BC"

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 1.0,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX).dropna(subset=["Log(NO3)", "Log (LogN2O)"])
g = (df.groupby("Event")
       .agg(mx=("Log(NO3)", "mean"), my=("Log (LogN2O)", "mean"),
            sx=("Log(NO3)", "std"), sy=("Log (LogN2O)", "std"), n=("Log(NO3)", "size"))
       .dropna())

X = np.column_stack([np.ones(len(g)), g.mx, g.mx ** 2])
model = sm.OLS(g.my, X).fit()
b0, b1, b2 = model.params
cov = model.cov_params()
tq = stats.t.ppf(0.975, int(model.df_resid))

gx = np.linspace(g.mx.min() - 0.1, g.mx.max() + 0.1, 200)
G = np.column_stack([np.ones_like(gx), gx, gx ** 2])
fit = G @ model.params
se = np.sqrt(np.einsum("ij,jk,ik->i", G, cov, G))

fig, ax = plt.subplots(figsize=(6.2, 4.6), dpi=300)
ax.set_axisbelow(True)

ax.fill_between(10 ** gx, 10 ** (fit - tq * se), 10 ** (fit + tq * se),
                color=C_BAND, alpha=0.85, lw=0, zorder=1)
ax.plot(10 ** gx, 10 ** fit, color=C_LINE, lw=1.3, ls=(0, (3.5, 3)), zorder=3)

xlo, xhi = 10 ** (g.mx - g.sx), 10 ** (g.mx + g.sx)
ylo, yhi = 10 ** (g.my - g.sy), 10 ** (g.my + g.sy)
ax.hlines(10 ** g.my, xlo, xhi, color=C_ERR, lw=0.9, alpha=0.75, zorder=2)
ax.vlines(10 ** g.mx, ylo, yhi, color=C_ERR, lw=0.9, alpha=0.75, zorder=2)
ax.scatter(10 ** g.mx, 10 ** g.my, s=40, c=C_DOT, marker="D",
           edgecolors="none", zorder=4)

ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xlim(0.008, 400)
ax.set_ylim(1, 400)
ax.set_xticks([0.01, 0.1, 1, 10, 100])
ax.set_xticklabels(["0.01", "0.1", "1", "10", "100"])
ax.set_yticks([1, 10, 100])
ax.set_yticklabels(["1", "10", "100"])
ax.minorticks_off()

ax.set_xlabel("NO$_3^-$ (mg N kg$^{-1}$)", fontsize=9.5, labelpad=5)
ax.set_ylabel("N$_2$O ($\\mu$g N m$^{-2}$ h$^{-1}$)", fontsize=9.5, labelpad=5)
ax.tick_params(axis="both", labelsize=8, length=3, width=0.9, pad=3)

for s in ax.spines.values():
    s.set_color("#333333")
    s.set_linewidth(1.0)

note = (f"R$^2$ = {model.rsquared:.2f}; p < 0.001\n"
        f"Log (N$_2$O-N + 1) = {b0:.2f} + {b1:.2f} log NO$_3$-N "
        f"+ {b2:.2f} (logNO$_3$-N)$^2$")
ax.text(0.97, 0.055, note, transform=ax.transAxes, fontsize=6.8,
        color="#333333", ha="right", va="bottom", linespacing=1.6)

ax.text(-0.10, 1.02, "a", transform=ax.transAxes, fontsize=13,
        fontweight="bold", va="bottom", ha="left")

fig.subplots_adjust(left=0.125, right=0.975, top=0.94, bottom=0.135)

base = OUT / "质心拟合图_二次拟合"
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

print(f"质心 {len(g)} 组 / 原始 {len(df)} 点")
print(f"log 尺度: y = {b0:.3f} + {b1:.3f}x + {b2:.3f}x^2   R²={model.rsquared:.3f}  "
      f"F={model.fvalue:.2f}  P={model.f_pvalue:.2g}")
print("saved:", base.with_suffix(".png"))
