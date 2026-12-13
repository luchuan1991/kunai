"""边际散点图（散点 + 顶部/右侧山峦与直方边际）平台卡片复现。

数据：data/charts/scatter_line/边际散点图.xlsx，150 行（iris）：group / X / Y / Size。
参数：误差棒算法 = 标准差（组质心的十字误差棒为 ±SD）。
顶部与右侧边际同时画频次直方图与核密度曲线；核密度按最高柱高的 0.92
放大，使其与直方图同处一个纵坐标量级（平台说明中的“放大处理”）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde

XLSX = "data/charts/scatter_line/边际散点图.xlsx"
OUT = Path("figures/边际散点图_平台复现")

plt.rcParams.update({"font.family": "Arial", "font.size": 8,
                     "axes.linewidth": 0.7})

COLORS = {"setosa": "#F5A623", "versicolor": "#2F71BA", "virginica": "#9DB8DE"}
ALPHA = 0.60
BINS = 18

df = pd.read_excel(XLSX)
groups = list(dict.fromkeys(df["group"]))
x, y, size = df["X"].to_numpy(float), df["Y"].to_numpy(float), df["Size"].to_numpy(float)

fig = plt.figure(figsize=(6.1, 5.0), dpi=300, facecolor="white")
gs = fig.add_gridspec(2, 2, width_ratios=[4.2, 1.0], height_ratios=[1.0, 4.2],
                      left=0.085, right=0.975, bottom=0.085, top=0.975,
                      wspace=0.035, hspace=0.035)
ax_main = fig.add_subplot(gs[1, 0])
ax_top = fig.add_subplot(gs[0, 0], sharex=ax_main)
ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)

X0, X1 = 4.0, 8.2
Y0, Y1 = 1.8, 5.2

xbins = np.linspace(X0, X1, BINS + 1)
ybins = np.linspace(Y0, Y1, BINS + 1)

# ---- 边际：直方图 + 核密度 ----
hx = {g: np.histogram(x[df["group"] == g], bins=xbins)[0] for g in groups}
hy = {g: np.histogram(y[df["group"] == g], bins=ybins)[0] for g in groups}
top_max = max(h.max() for h in hx.values())
right_max = max(h.max() for h in hy.values())

for g in groups:
    c = COLORS[g]
    ax_top.bar(0.5 * (xbins[:-1] + xbins[1:]), hx[g], width=np.diff(xbins) * 0.92,
               color=c, alpha=0.42, edgecolor="white", lw=0.5, zorder=2)
    ax_right.barh(0.5 * (ybins[:-1] + ybins[1:]), hy[g], height=np.diff(ybins) * 0.92,
                  color=c, alpha=0.42, edgecolor="white", lw=0.5, zorder=2)

    kx = gaussian_kde(x[df["group"] == g])
    gx = np.linspace(X0, X1, 300)
    dx = kx(gx) * len(x[df["group"] == g]) * (xbins[1] - xbins[0])
    dx *= 0.92 * top_max / dx.max()
    ax_top.plot(gx, dx, color=c, lw=1.2, zorder=3)
    ax_top.fill_between(gx, 0, dx, color=c, alpha=0.22, lw=0, zorder=1)

    ky = gaussian_kde(y[df["group"] == g])
    gy = np.linspace(Y0, Y1, 300)
    dy = ky(gy) * len(y[df["group"] == g]) * (ybins[1] - ybins[0])
    dy *= 0.92 * right_max / dy.max()
    ax_right.plot(dy, gy, color=c, lw=1.2, zorder=3)
    ax_right.fill_betweenx(gy, 0, dy, color=c, alpha=0.22, lw=0, zorder=1)

# ---- 主图 ----
s = 12 + (size - size.min()) / (size.max() - size.min()) * 62
for g in groups:
    m = (df["group"] == g).to_numpy()
    ax_main.scatter(x[m], y[m], s=s[m], c=COLORS[g], alpha=ALPHA,
                    edgecolors="none", zorder=2)

for g in groups:
    m = (df["group"] == g).to_numpy()
    mx, my = x[m].mean(), y[m].mean()
    sx, sy = x[m].std(ddof=1), y[m].std(ddof=1)
    ax_main.errorbar(mx, my, xerr=sx, yerr=sy, fmt="none", ecolor=COLORS[g],
                     elinewidth=1.0, capsize=2.6, capthick=1.0, alpha=0.95, zorder=4)
    ax_main.plot(mx, my, "o", ms=8.5, mfc="none", mec=COLORS[g], mew=1.3, zorder=5)
    print(f"{g:10s} mean=({mx:.2f}, {my:.2f})  SD=({sx:.2f}, {sy:.2f})")

ax_main.set_xlim(X0, X1)
ax_main.set_ylim(Y0, Y1)
ax_main.set_xticks([4, 5, 6, 7, 8])
ax_main.set_yticks([2, 2.75, 3.5, 4.25, 5])
ax_main.set_yticklabels(["2", "2.75", "3.5", "4.25", "5"])
ax_main.set_xlabel("X", fontsize=9, labelpad=3)
ax_main.set_ylabel("Y", fontsize=9, labelpad=3)

for ax in (ax_main, ax_top, ax_right):
    ax.tick_params(labelsize=7, length=2.4, width=0.7, pad=2)
    for sp in ax.spines.values():
        sp.set_color("#888888")
        sp.set_linewidth(0.7)
ax_main.spines["top"].set_visible(False)
ax_main.spines["right"].set_visible(False)
for sp in ("top", "left", "right"):
    ax_top.spines[sp].set_visible(False)
for sp in ("top", "right", "bottom"):
    ax_right.spines[sp].set_visible(False)
ax_top.tick_params(axis="x", bottom=False, labelbottom=False)
ax_right.tick_params(axis="y", left=False, labelleft=False)
ax_top.set_yticks([])
ax_top.set_ylim(0, top_max * 1.12)
ax_right.set_xticks([])
ax_right.set_xlim(0, right_max * 1.12)

handles = [Line2D([], [], marker="o", ls="none", ms=5.5, alpha=ALPHA,
                  markerfacecolor=COLORS[g], markeredgecolor="none", label=g)
           for g in groups]
ax_main.legend(handles=handles, loc="upper right", frameon=False, fontsize=7.5,
               handletextpad=0.3, labelspacing=0.35, borderaxespad=0.4)

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "边际散点图_分组边际分布"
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
