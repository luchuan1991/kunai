"""岭回归平台卡片复现：路径图 + 交叉验证曲线 + 实测/预测散点。

数据：data/regression/岭回归.xlsx，22 行 6 列（A—F），因变量取第 6 列 F，
自变量 A—E。X 按列 z 标准化、y 中心化后求解
    min ||y - Xb||^2 + alpha * ||b||^2
alpha = 10^log(lambda)，log(lambda) 从 -3.5 到 6.5 取 101 点，
与平台横轴一致。交叉验证采用留一法（n=22），SE = sd(各折误差)/sqrt(n)，
lambda.1se 取误差不超过 min+SE 的最大 alpha。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

XLSX = "data/regression/岭回归.xlsx"
OUT = Path("figures/岭回归_平台复现")

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 8,
    "axes.linewidth": 0.75,
    "xtick.direction": "out",
    "ytick.direction": "out",
})

COLORS = {
    "A": "#D6A276",
    "B": "#9E2CB1",
    "C": "#7982D8",
    "D": "#E3A3AE",
    "E": "#91BCB6",
}

df = pd.read_excel(XLSX)
DV = df.columns[5]                       # 第 6 列 F
PRED = [c for c in df.columns if c != DV]
X = df[PRED].to_numpy(float)
y = df[DV].to_numpy(float)
n, p = X.shape

mu = X.mean(0)
sd = X.std(0, ddof=1)
Xs = (X - mu) / sd
yc = y - y.mean()

GRID = np.linspace(-3.5, 6.5, 101)
ALPHA = 10.0 ** GRID

# ---------- 1. 路径 ----------
coefs = np.zeros((len(GRID), p))
for i, a in enumerate(ALPHA):
    # 闭式解：b = (X'X + a I)^-1 X'y
    coefs[i] = np.linalg.solve(Xs.T @ Xs + a * np.eye(p), Xs.T @ yc)

# ---------- 2. 留一交叉验证 ----------
err = np.zeros((n, len(GRID)))
for k in range(n):
    tr = np.arange(n) != k
    Xt, yt = Xs[tr], y[tr]
    A = Xt.T @ Xt
    Xty = Xt.T @ (yt - yt.mean())
    for i, a in enumerate(ALPHA):
        b = np.linalg.solve(A + a * np.eye(p), Xty)
        pred = yt.mean() + Xs[k] @ b
        err[k, i] = (y[k] - pred) ** 2
mean_err = err.mean(0)
se_err = err.std(0, ddof=1) / np.sqrt(n)

i_min = int(np.argmin(mean_err))
thr = mean_err[i_min] + se_err[i_min]
i_1se = int(np.max(np.where(mean_err <= thr)[0]))

print(f"n={n}  p={p}  DV={DV}")
print(f"lambda.min  log={GRID[i_min]:.2f}  MSE={mean_err[i_min]:.4f}")
print(f"lambda.1se  log={GRID[i_1se]:.2f}  MSE={mean_err[i_1se]:.4f}  thr={thr:.4f}")


def coef_at(idx):
    b_std = np.linalg.solve(Xs.T @ Xs + ALPHA[idx] * np.eye(p), Xs.T @ yc)
    b_raw = b_std / sd
    return b_std, b_raw, y.mean() - (mu / sd) @ b_std


for tag, idx in (("min", i_min), ("1se", i_1se)):
    b_std, b_raw, b0 = coef_at(idx)
    print(f"\n[{tag}] log(lam)={GRID[idx]:.2f}  intercept={b0:.4f}")
    for c, bs, br in zip(PRED, b_std, b_raw):
        print(f"   {c}: std={bs:+.4f}  raw={br:+.4f}")

pred_min = y.mean() + Xs @ coef_at(i_min)[0]
pred_1se = y.mean() + Xs @ coef_at(i_1se)[0]
r2 = lambda pv: 1 - ((y - pv) ** 2).sum() / ((y - y.mean()) ** 2).sum()
print(f"\nR2 min={r2(pred_min):.4f}  1se={r2(pred_1se):.4f}")
print(f"pred range min {pred_min.min():.2f}..{pred_min.max():.2f}")

# ---------- 3. 绘图 ----------
fig = plt.figure(figsize=(7.6, 4.85), dpi=300, facecolor="white")

ax1 = fig.add_axes([0.070, 0.600, 0.235, 0.310])
ax2 = fig.add_axes([0.418, 0.600, 0.248, 0.310])
ax3 = fig.add_axes([0.180, 0.095, 0.285, 0.310])


def box(ax):
    for s in ax.spines.values():
        s.set_color("#333333")
        s.set_linewidth(0.75)
    ax.tick_params(axis="both", labelsize=7.5, length=2.6, width=0.75, pad=2.5)


# (a) 路径图
for j, name in enumerate(PRED):
    ax1.plot(GRID, coefs[:, j], color=COLORS[name], lw=1.5,
             solid_capstyle="round", zorder=3)
ax1.axhline(0, color="#BBBBBB", lw=0.6, zorder=1)
ax1.set_xlim(-3.5, 6.5)
ax1.set_ylim(-0.2, 1.0)
ax1.set_xticks([-3.5, -1, 1.5, 4, 6.5])
ax1.set_yticks(np.arange(-0.2, 1.01, 0.2))
ax1.set_xlabel("log($\\lambda$)", fontsize=8.5, labelpad=3)
ax1.set_ylabel("Coefficients", fontsize=8.5, labelpad=3)
box(ax1)
handles = [Line2D([], [], color=COLORS[c], lw=1.8) for c in PRED]
ax1.legend(handles, PRED, loc="center left", bbox_to_anchor=(1.02, 0.52),
           frameon=False, fontsize=7.5, handlelength=1.0,
           handletextpad=0.5, labelspacing=0.35, borderaxespad=0)

# (b) 交叉验证曲线
ax2.vlines(GRID, mean_err - se_err, mean_err + se_err,
           color="#C4C4C4", lw=0.7, zorder=1)
ax2.plot(GRID, mean_err, color="#E8352B", lw=0.9, zorder=2)
ax2.plot(GRID, mean_err, "o", ms=1.9, color="#E8352B", zorder=3)
for idx in (i_min, i_1se):
    ax2.axvline(GRID[idx], color="#333333", lw=0.85, ls=(0, (3.2, 2.2)), zorder=1)
ax2.set_xlim(-3.62, 6.88)
lo = float((mean_err - se_err).min())
hi = float((mean_err + se_err).max())
pad = (hi - lo) * 0.06
ax2.set_ylim(lo - pad, hi + pad)
ax2.set_xticks([-3.5, -1, 1.5, 4, 6.5])
ax2.set_xlabel("log($\\lambda$)", fontsize=8.5, labelpad=3)
ax2.set_ylabel("Mean-Squared Error", fontsize=8.5, labelpad=3)
box(ax2)

# (c) 实测 vs 预测
ax3.plot([1.0, 4.6], [1.0, 4.6], color="#333333", lw=0.9, zorder=1)
ax3.scatter(y, pred_min, s=17, c="#D6A276", alpha=0.85, edgecolors="none", zorder=3)
ax3.scatter(y, pred_1se, s=24, c="#9E2CB1", alpha=0.85, marker="^",
            edgecolors="none", zorder=4)
ax3.set_xlim(1.0, 4.6)
ax3.set_ylim(1.9, 3.3)
ax3.set_xticks(np.arange(1.0, 4.51, 0.5))
ax3.set_yticks(np.arange(2.0, 3.21, 0.2))
ax3.set_xlabel("Actual F", fontsize=8.5, labelpad=3)
ax3.set_ylabel("Predicted F", fontsize=8.5, labelpad=3)
box(ax3)
leg = [Line2D([], [], marker="o", ls="none", ms=5.2, markerfacecolor="#D6A276",
              markeredgecolor="none", label="$\\lambda$.min"),
       Line2D([], [], marker="^", ls="none", ms=5.6, markerfacecolor="#9E2CB1",
              markeredgecolor="none", label="$\\lambda$.1se")]
ax3.legend(handles=leg, loc="center left", bbox_to_anchor=(1.02, 0.52),
           frameon=False, fontsize=7.5, handletextpad=0.5,
           labelspacing=0.4, borderaxespad=0)

for ax, tag in ((ax1, "(a)"), (ax2, "(b)"), (ax3, "(c)")):
    ax.text(-0.235 if ax is ax1 else -0.245, 1.055, tag,
            transform=ax.transAxes, fontsize=9, fontweight="bold",
            ha="left", va="bottom")

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "岭回归_路径图与交叉验证"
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
print("\nsaved:", base.with_suffix(".png"))
