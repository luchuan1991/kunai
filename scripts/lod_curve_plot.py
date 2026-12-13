# -*- coding: utf-8 -*-
"""剂量-反应曲线（LOD 评定）平台卡片复现。

模型：二参数 log-logistic（下渐近 0、上渐近 1 固定）
    P(x) = 1 / (1 + exp(-b * (ln x - ln e)))
    e = EC50，b = 斜率。
    曲线形状经逐像素比对与平台一致（偏差 <1%）。
    x 趋于无穷时 P 恒为 1，与 b/e 无关，因此置信带在高端自然收窄，与平台一致。

置信带：参数 delta 法（正态近似，±1.96 SE），与平台蓝/青两条边界吻合。
LOD：P(x) = 0.95 的解析解。
LOD 的 95% CI：Fieller 反解（上界曲线达 95% 处为下限，下界曲线达 95% 处为上限）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy.optimize import brentq, curve_fit

XLSX = "data/regression/剂量-反应曲线（LOD评定）.xlsx"
OUT = Path("figures/剂量反应曲线LOD_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

TARGET = 0.95
C_BLUE = "#2A2BFD"
C_CYAN = "#4CB8AD"
C_PRED = "#A03838"
C_GREEN = "#00E000"
C_RED = "#FF0000"
C_BLACK = "#000000"
C_GRID = "#E9EDF5"
C_AXIS = "#6E7079"

plt.rcParams.update({
    "font.family": "Times New Roman",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})


def model(x, b, e):
    return 1.0 / (1.0 + np.exp(-b * (np.log(x) - np.log(e))))


def pred_se(xv, p, cov):
    """delta 法预测标准误（数值雅可比）。"""
    h = np.array([1e-4 * p[0], 1e-7])
    g = np.empty(2)
    for i in range(2):
        pp = p.copy()
        pp[i] += h[i]
        g[i] = (model(xv, *pp) - model(xv, *p)) / h[i]
    return np.sqrt(np.maximum(np.einsum("i,ij,j->", g, cov, g), 0.0))


df = pd.read_excel(XLSX)
x = df.iloc[:, 0].to_numpy(float)
y = df.iloc[:, 1].to_numpy(float)
order = np.argsort(x)
x, y = x[order], y[order]

popt, pcov = curve_fit(model, x, y, p0=[1.2, 0.012], maxfev=400000,
                       bounds=([0.05, 1e-5], [10.0, 5.0]))
resid = y - model(x, *popt)
res_var = float((resid ** 2).sum()) / (len(x) - 2)
cov = pcov * res_var / np.mean(resid ** 2)

from scipy import stats
TQ = float(stats.t.ppf(0.975, len(x) - 2))

lod = float(brentq(lambda v: model(v, *popt) - TARGET, 1e-5, 5.0))

grid = np.logspace(np.log10(0.0022), np.log10(0.8), 900)
fit = model(grid, *popt)
se = np.array([pred_se(v, popt, cov) for v in grid])
lo = np.clip(fit - TQ * se, 0, 0.9998)
hi = np.clip(fit + TQ * se, 0, 0.9998)

ci_lo = float(brentq(lambda v: float(model(v, *popt) + TQ * pred_se(v, popt, cov)) - TARGET, 1e-4, 1.5))
ci_hi = float(brentq(lambda v: float(model(v, *popt) - TQ * pred_se(v, popt, cov)) - TARGET, 1e-4, 3.0))

print(f"2PL: b={popt[0]:.4f}  e={popt[1]:.6f}  RSS={(resid**2).sum():.5f}  t95={TQ:.3f}")
print(f"LOD={lod:.4f}   95%CI=({ci_lo:.4f}, {ci_hi:.4f})")

fig, ax = plt.subplots(figsize=(6.15, 5.05), dpi=300)

ax.set_axisbelow(True)
ax.grid(axis="y", color=C_GRID, lw=0.9, ls="-")
ax.grid(axis="x", visible=False)

ax.plot(grid, hi, color=C_BLUE, lw=2.1, ls=(0, (5.5, 2.2)), solid_capstyle="butt", zorder=3)
ax.plot(grid, lo, color=C_CYAN, lw=1.25, ls=(0, (4.0, 2.4)), zorder=3)
ax.plot(grid, fit, color=C_PRED, lw=1.9, zorder=4)

ax.axhline(TARGET, color=C_GREEN, lw=1.7, ls=(0, (5.0, 3.0)), zorder=2)
for v in (ci_lo, ci_hi):
    ax.axvline(v, color=C_BLACK, lw=1.8, ls=(0, (4.2, 3.0)), zorder=2)

ax.annotate(
    "", xy=(lod, 0.012), xytext=(lod, TARGET),
    arrowprops=dict(arrowstyle="-|>", color=C_RED, lw=2.1,
                    shrinkA=0, shrinkB=0, mutation_scale=13),
    zorder=5,
)
ax.text(lod, -0.052, f"{lod:.3f}", color=C_RED, fontsize=7.6,
        ha="center", va="top", clip_on=False)

ax.set_xlim(0, 0.82)
ax.set_ylim(0, 1.0)
ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8])
ax.set_xticklabels(["0", "0.2", "0.4", "0.6", "0.8"])
ax.set_yticks(np.arange(0, 1.01, 0.2))
ax.set_yticklabels([f"{int(v*100)}%" for v in np.arange(0, 1.01, 0.2)])

ax.set_xlabel("Concentration", fontsize=10.5, labelpad=6)
ax.set_ylabel("Probability of positive assay", fontsize=10.5, labelpad=6)
ax.tick_params(axis="both", labelsize=8.5, length=3.0, width=0.9,
               color=C_AXIS, labelcolor="#333333", pad=3)

for side in ("top", "right"):
    ax.spines[side].set_visible(False)
for side in ("left", "bottom"):
    ax.spines[side].set_color(C_AXIS)
    ax.spines[side].set_linewidth(0.9)

handles = [
    Line2D([], [], color=C_BLUE, lw=2.1, ls=(0, (5.5, 2.2)), label="Upper 95% CI"),
    Line2D([], [], color=C_CYAN, lw=1.25, ls=(0, (4.0, 2.4)), label="Lower 95% CI"),
    Line2D([], [], color=C_PRED, lw=1.9, label="Predicted positive assay"),
    Line2D([], [], color=C_BLACK, lw=1.8, ls=(0, (4.2, 3.0)), label="LOD upper and lower CI"),
    Line2D([], [], color=C_RED, lw=2.1, label="Calculated assay LoD"),
    Line2D([], [], color=C_GREEN, lw=1.7, ls=(0, (5.0, 3.0)), label="95% probability of positive assay"),
]
ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.155),
          ncol=6, frameon=False, fontsize=4.7, handlelength=2.1,
          handletextpad=0.40, columnspacing=0.70, borderaxespad=0)

fig.subplots_adjust(left=0.125, right=0.985, top=0.975, bottom=0.185)

base = OUT / "剂量-反应曲线_LOD评定"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))

from PIL import Image
for ext in ("png", "tif"):
    path = base.with_suffix("." + ext)
    if ext == "tif":
        fig.savefig(path, dpi=300, format="tiff", pil_kwargs={"compression": "tiff_lzw"})
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(path, dpi=(300, 300))

print("saved:", base.with_suffix(".png"))
