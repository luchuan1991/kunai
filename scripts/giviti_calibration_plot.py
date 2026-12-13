"""giviti 校准曲线（逻辑回归）平台卡片复现。

步骤：
1. 用 outcome 对其余 15 个自变量（按因子哑变量）拟合 logistic 回归，得到预测概率 e；
2. 令 x = logit(e)，拟合 logit(pi) = b0 + b1 x + b2 x^2 的多项式校准模型
   （阶数按平台显示取 2）；b0、b1 的 LR 检验即为校准检验的 p 值；
3. 在 x 的取值范围内用 delta 法求逐点标准误，按 80%/95% 正态分位数画校准带；
4. 判断两条带是否整体位于对角线上方/下方（Under/Over the bisector）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

XLSX = "data/prediction_model/giviti校准曲线（逻辑回归）.xlsx"
OUT = Path("figures/giviti校准曲线_平台复现")
DEG = 2
LEVELS = (0.80, 0.95)

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 8,
    "axes.linewidth": 0.8,
    "xtick.direction": "out",
    "ytick.direction": "out",
})

# ---------- 1. 预测概率 ----------
df = pd.read_excel(XLSX)
y = df["outcome"].to_numpy(float)
Xd = pd.get_dummies(df.drop(columns=["outcome"]), drop_first=True, dtype=float)
Xd = sm.add_constant(Xd)
fit = sm.GLM(y, Xd, family=sm.families.Binomial()).fit()
e = np.clip(fit.predict(Xd).to_numpy(float), 1e-12, 1 - 1e-12)
n = len(e)
print(f"n={n}  events={int(y.sum())}  e: {e.min():.4f}..{e.max():.4f}")

# ---------- 2. 多项式校准模型 ----------
lg = np.log(e / (1 - e))
Z = np.column_stack([lg ** k for k in range(DEG + 1)])
mod = sm.GLM(y, Z, family=sm.families.Binomial()).fit()
b = mod.params
V = mod.cov_params()

# 逐阶 LR 检验
devs = {}
for d in range(0, DEG + 1):
    m = sm.GLM(y, np.column_stack([lg ** k for k in range(d + 1)]),
               family=sm.families.Binomial()).fit()
    devs[d] = m.deviance
lr = devs[DEG - 1] - devs[DEG]
p_lr = float(stats.chi2.sf(lr, 1))
print(f"degree {DEG}: LR={lr:.4f}  p={p_lr:.4f}")
print("coef", np.round(b, 4), " se", np.round(np.sqrt(np.diag(V)), 4))
r2 = 1 - ((y - e) ** 2).sum() / ((y - y.mean()) ** 2).sum()

# ---------- 3. 校准带 ----------
grid = np.linspace(lg.min(), lg.max(), 500)
Zg = np.column_stack([grid ** k for k in range(DEG + 1)])
eta = Zg @ b
se = np.sqrt(np.einsum("ij,jk,ik->i", Zg, V, Zg))
pg = 1 / (1 + np.exp(-eta))

bands = {}
for lev in LEVELS:
    c = stats.norm.ppf(0.5 + lev / 2)
    lo = 1 / (1 + np.exp(-(eta - c * se)))
    hi = 1 / (1 + np.exp(-(eta + c * se)))
    bands[lev] = (lo, hi, c)

# Under / Over：整条带是否完全落在对角线下方/上方
bis = 1 / (1 + np.exp(-grid))
flags = {}
for lev in LEVELS:
    lo, hi, _ = bands[lev]
    under = bool(np.any(hi < bis))
    over = bool(np.any(lo > bis))
    flags[lev] = ("EVER" if under else "NEVER", "EVER" if over else "NEVER")
    print(f"{lev:.0%}: under={flags[lev][0]}  over={flags[lev][1]}"
          f"  min(hi-bis)={np.min(hi - bis):+.4f}"
          f"  max(lo-bis)={np.max(lo - bis):+.4f}")

# ---------- 4. 绘图 ----------
fig = plt.figure(figsize=(4.55, 4.25), dpi=300, facecolor="white")
ax = fig.add_axes([0.115, 0.125, 0.855, 0.845])

ax.plot([0, 1], [0, 1], color="#F03B3B", lw=1.0, zorder=4)

for lev, col in ((0.95, "#808080"), (0.80, "#CCCCCC")):
    lo, hi, _ = bands[lev]
    ax.fill_between(pg, lo, hi, color=col, lw=0, zorder=2)

ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_xticks(np.arange(0, 1.01, 0.2))
ax.set_yticks(np.arange(0, 1.01, 0.2))
ax.set_xticklabels(["0", "0.2", "0.4", "0.6", "0.8", "1"])
ax.set_yticklabels(["0", "0.2", "0.4", "0.6", "0.8", "1"])
ax.tick_params(labelsize=7.2, length=2.6, width=0.7, pad=2.5)
ax.set_xlabel("predicted probability", fontsize=8.5, labelpad=5)
ax.set_ylabel("Observed mortality", fontsize=8.5, labelpad=5)
for s in ax.spines.values():
    s.set_color("#333333")
    s.set_linewidth(0.8)

ax.text(0.028, 0.972,
        f"Polynomial degree: {DEG}\np-value: {p_lr:.3f}\nn: {n}",
        transform=ax.transAxes, fontsize=6.4, ha="left", va="top",
        linespacing=1.45, color="#111111")

# 右下角三线表式图例
X_L, X_U, X_O = 0.512, 0.735, 0.905
Y_H, Y_1, Y_2 = 0.192, 0.134, 0.082
for yy in (0.228, 0.164, 0.048):
    ax.plot([0.455, 0.985], [yy, yy], transform=ax.transAxes,
            color="#333333", lw=0.6, clip_on=False, zorder=6)
ax.text(X_L, Y_H, "Confidence level", transform=ax.transAxes, fontsize=5.4,
        ha="center", va="center", zorder=7)
ax.text(X_U, Y_H, "Under the bisector", transform=ax.transAxes, fontsize=5.4,
        ha="center", va="center", zorder=7)
ax.text(X_O, Y_H, "Over the bisector", transform=ax.transAxes, fontsize=5.4,
        ha="center", va="center", zorder=7)
for lev, yy, col in ((0.80, Y_1, "#CCCCCC"), (0.95, Y_2, "#808080")):
    ax.add_patch(plt.Rectangle((0.458, yy - 0.016), 0.026, 0.032,
                               transform=ax.transAxes, facecolor=col,
                               edgecolor="none", clip_on=False, zorder=7))
    ax.text(X_L + 0.012, yy, f"{lev:.0%}", transform=ax.transAxes, fontsize=5.4,
            ha="center", va="center", zorder=7)
    under, over = flags[lev]
    ax.text(X_U, yy, under, transform=ax.transAxes, fontsize=5.4,
            ha="center", va="center", zorder=7)
    ax.text(X_O, yy, over, transform=ax.transAxes, fontsize=5.4,
            ha="center", va="center", zorder=7)

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "giviti校准曲线_逻辑回归"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))
fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
            pil_kwargs={"compression": "tiff_lzw"})

from PIL import Image
for ext in ("png", "tif"):
    f = base.with_suffix("." + ext)
    im = Image.open(f).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(f, dpi=(300, 300))
print("saved:", base.with_suffix(".png"))
