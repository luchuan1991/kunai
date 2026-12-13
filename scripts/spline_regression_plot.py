# -*- coding: utf-8 -*-
"""分段多项式样条回归（B-spline, knots=40, degree=3）复现平台出图。

统计口径与平台一致：
- R² 取调整后 R²（adj R²），degree 4 个样条基 + 截距，n=182 → -0.000198
- P_knot 为模型整体 F 检验 p 值（样条项联合显著性与整体 F 等价）→ 0.414
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from patsy import dmatrix

XLSX = "data/regression/样条回归.xlsx"
KNOTS = [40]
DEGREE = 3
PURPLE = "#9778C8"
GREY = "#B0B0B0"

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 12,
    "axes.linewidth": 0.9,
    "xtick.direction": "out",
    "ytick.direction": "out",
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

df = pd.read_excel(XLSX)
x = df["age"].values.astype(float)
y = df["wage"].values.astype(float)

basis = dmatrix(
    f"bs(x, knots={KNOTS}, degree={DEGREE}, include_intercept=False)",
    {"x": x}, return_type="dataframe",
)
model = sm.OLS(y, sm.add_constant(basis)).fit()
adj_r2 = model.rsquared_adj
p_knot = model.f_pvalue

grid = np.linspace(x.min(), x.max(), 400)
pred = model.predict(sm.add_constant(
    dmatrix(f"bs(x, knots={KNOTS}, degree={DEGREE}, include_intercept=False)",
            {"x": grid}, return_type="dataframe")
))

fig, ax = plt.subplots(figsize=(5.6, 4.5), dpi=300)

ax.scatter(x, y, s=46, c=GREY, alpha=0.65, edgecolors="none", zorder=2)
ax.plot(grid, pred, color=PURPLE, lw=2.6, solid_capstyle="round", zorder=3)

for k in KNOTS:
    ax.axvline(k, color="#333333", ls=(0, (3, 2.2)), lw=1.1, zorder=1)

ax.text(0.03, 0.95,
        f"R$^2$ = {adj_r2:.6f};  P$_{{knot}}$ = {p_knot:.3f}",
        transform=ax.transAxes, color=PURPLE, fontsize=11.5,
        ha="left", va="top")

ax.set_xlabel("age", fontsize=15, fontweight="bold", labelpad=6)
ax.set_ylabel("wage", fontsize=15, fontweight="bold", labelpad=6)
ax.set_xlim(7, 80)
ax.set_ylim(0, 350)
ax.set_xticks(np.arange(10, 81, 10))
ax.set_yticks(np.arange(0, 351, 50))
ax.tick_params(axis="both", labelsize=12, length=4, width=0.9, pad=5)

for s in ax.spines.values():
    s.set_color("#222222")
    s.set_linewidth(0.9)

fig.subplots_adjust(left=0.14, right=0.97, top=0.96, bottom=0.13)

for ext, kw in [("png", {"dpi": 300}), ("pdf", {}), ("svg", {})]:
    fig.savefig(f"figures/样条回归_平台复现/分段多项式样条回归_wage-age.{ext}", **kw)

print(f"n={len(y)}  adj_R2={adj_r2:.6f}  P_knot={p_knot:.4f}")
print("saved: figures/样条回归_平台复现/分段多项式样条回归_wage-age.{png,pdf,svg}")
