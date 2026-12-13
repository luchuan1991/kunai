# -*- coding: utf-8 -*-
"""多元线性回归系数图 平台卡片复现。

数据：data/regression/多元线性回归.xlsx（mtcars，32 行 6 列）。
因变量 hp；其余 5 列作自变量，先做后向逐步回归（AIC 最小），保留 mpg、cyl、drat。
绘制横向系数图：β 点估计 + 95% CI（t 分布，df=28），右侧标注 β / t / p，
底部标注 AIC 与 BIC（参数个数含误差方差 σ²，与平台一致）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

XLSX = "data/regression/多元线性回归.xlsx"
OUT = Path("figures/多元线性回归_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

COLORS = {
    "drat": "#E04E6B",
    "cyl": "#8B4FCB",
    "mpg": "#E08424",
    "(Intercept)": "#2E9C8C",
}
DOT = "#E84444"
ERR = "#3A3A3A"

df = pd.read_excel(XLSX)
y = df["hp"]
X_all = df.drop(columns=["hp"])


def aic_bic(model, n, p_extra_sigma=1):
    """AIC/BIC，参数个数 = 回归系数 + σ²（与平台口径一致）。"""
    rss = float(model.ssr)
    p = model.df_model + 1 + p_extra_sigma
    aic = n * np.log(2 * np.pi * rss / n) + n + 2 * p
    bic = n * np.log(rss / n) + p * np.log(n) + n + n * np.log(2 * np.pi)
    return aic, bic


# 后向逐步回归：每次剔除使 AIC 最小的变量
vars_ = list(X_all.columns)
best = aic_bic(sm.OLS(y, sm.add_constant(X_all[vars_])).fit(), len(y))[0]
while len(vars_) > 1:
    cand, cand_aic = None, best
    for v in vars_:
        trial = [c for c in vars_ if c != v]
        a = aic_bic(sm.OLS(y, sm.add_constant(X_all[trial])).fit(), len(y))[0]
        if a < cand_aic - 1e-9:
            cand, cand_aic = trial, a
    if cand is None:
        break
    vars_, best = cand, cand_aic

model = sm.OLS(y, sm.add_constant(X_all[vars_])).fit()
n, k = len(y), int(model.df_model) + 1
dof = int(n - k)
tq = stats.t.ppf(0.975, dof)

rows = [("(Intercept)", model.params["const"], model.bse["const"], model.tvalues["const"],
         model.pvalues["const"])]
for v in vars_:
    rows.append((v, model.params[v], model.bse[v], model.tvalues[v], model.pvalues[v]))
rows.sort(key=lambda r: r[1])           # 由小到大，绘图时反转 → 顶部为最大 β
aic, bic = aic_bic(model, n)

fig, ax = plt.subplots(figsize=(7.0, 4.55), dpi=300)
ax.set_axisbelow(True)

for i, (name, b, se, t, p) in enumerate(rows):
    lo, hi = b - tq * se, b + tq * se
    ax.plot([lo, hi], [i, i], color=ERR, lw=1.7, solid_capstyle="butt", zorder=2)
    ax.scatter([b], [i], s=56, c=DOT, edgecolors="none", zorder=4)
    txt = (f"β = {round(b, 2):g}, t({dof}) = {round(t, 2):g}, "
           f"p = {p:.2g}")
    ax.text(120, i, txt, color=COLORS[name], fontsize=8.2,
            ha="right", va="center", zorder=3)

ax.axvline(0, color="#000000", lw=1.1, ls=(0, (4, 3)), zorder=1)

ax.set_xlim(-430, 200)
ax.set_ylim(-0.6, len(rows) - 0.4)
ax.set_xticks(np.arange(-400, 201, 100))
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([r[0] for r in rows], fontsize=10.5, fontweight="bold")
ax.set_xlabel("Fitted Values", fontsize=9.5, labelpad=6)
ax.tick_params(axis="x", labelsize=9, length=3.5, width=0.9, color="#666666", pad=4)
ax.tick_params(axis="y", length=0, pad=8)

for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#999999")
    ax.spines[s].set_linewidth(0.9)

ax.text(0.995, -0.135, f"AIC = {aic:.0f}, BIC = {bic:.0f}",
        transform=ax.transAxes, ha="right", va="top", fontsize=8.2, color="#555555")

fig.subplots_adjust(left=0.135, right=0.975, top=0.955, bottom=0.185)

base = OUT / "多元线性回归_系数图"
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

print("保留变量:", vars_, "| df =", dof)
for name, b, se, t, p in rows:
    print(f"  {name:12s} β={b:9.3f} CI=[{b-tq*se:8.2f},{b+tq*se:8.2f}] t={t:6.3f} p={p:.5f}")
print(f"AIC={aic:.2f}  BIC={bic:.2f}  R2={model.rsquared:.3f}")
print("saved:", base.with_suffix(".png"))
