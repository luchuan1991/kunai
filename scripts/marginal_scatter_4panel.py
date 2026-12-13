"""边界散点图（四联：边际核密度 / 分组核密度 / 分组直方 / 分组箱线）平台卡片复现。

数据：data/charts/scatter_line/边界散点图.xlsx，67 行：group（g1 25 / g2 42）、X、Y。
四联：
  A 散点 + 边际核密度（不分组建模）
  B 散点 + 边际核密度（分组叠加）
  C 散点 + 边际直方图（分组并排）
  D 散点 + 边际箱线图（分组并排）
配色沿用平台：纯蓝 #0000FF、纯红 #FF0000，靠 alpha 区分层次。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy.stats import gaussian_kde

XLSX = "data/charts/scatter_line/边界散点图.xlsx"
OUT = Path("figures/边界散点图_平台复现")

plt.rcParams.update({"font.family": "Arial", "font.size": 7,
                     "axes.linewidth": 0.6})

C1, C2 = "#0000FF", "#FF0000"          # g1 蓝、g2 红
GRAY_FILL, GRAY_EDGE = "#DCDCDC", "#9A9A9A"
GROUPS = ["g1", "g2"]
GCOLOR = {"g1": C1, "g2": C2}

df = pd.read_excel(XLSX)
x, y = df["X"].to_numpy(float), df["Y"].to_numpy(float)
g = df["group"].to_numpy()

X0, X1, Y0, Y1 = 5.0, 18.0, 5.0, 18.0
XT = [6, 9, 12, 15]
grid = np.linspace(X0, X1, 300)


def style(ax, main=True):
    ax.set_xlim(X0, X1)
    ax.set_ylim(Y0, Y1)
    ax.tick_params(labelsize=5.8, length=1.8, width=0.5, pad=1.5)
    for sp in ax.spines.values():
        sp.set_color("#BBBBBB")
        sp.set_linewidth(0.6)


def kde_panel(ax_main, ax_top, ax_right, grouped):
    style(ax_main)
    ax_main.set_xticks(XT)
    ax_main.set_yticks(XT)

    kmax = 0.0
    if not grouped:
        ax_main.scatter(x, y, s=6, c=C1, alpha=0.42, edgecolors="none", zorder=3)
        k = gaussian_kde(x)
        kmax = max(kmax, k(grid).max())
        ax_top.fill_between(grid, 0, k(grid), color=GRAY_FILL, lw=0,
                            edgecolor=GRAY_EDGE, zorder=2)
        ax_top.plot(grid, k(grid), color=GRAY_EDGE, lw=0.6, zorder=3)
        ky = gaussian_kde(y)
        kmax = max(kmax, ky(grid).max())
        ax_right.fill_betweenx(grid, 0, ky(grid), color=GRAY_FILL, lw=0,
                               edgecolor=GRAY_EDGE, zorder=2)
        ax_right.plot(ky(grid), grid, color=GRAY_EDGE, lw=0.6, zorder=3)
    else:
        for gname in GROUPS:
            m = g == gname
            ax_main.scatter(x[m], y[m], s=6, c=GCOLOR[gname], alpha=0.72,
                            edgecolors="none", zorder=3)
            k = gaussian_kde(x[m])
            kmax = max(kmax, k(grid).max())
            ax_top.fill_between(grid, 0, k(grid), color=GCOLOR[gname],
                                alpha=0.40, lw=0, zorder=2)
            ax_top.plot(grid, k(grid), color=GCOLOR[gname], lw=0.6, zorder=3)
            ky = gaussian_kde(y[m])
            kmax = max(kmax, ky(grid).max())
            ax_right.fill_betweenx(grid, 0, ky(grid), color=GCOLOR[gname],
                                   alpha=0.40, lw=0, zorder=2)
            ax_right.plot(ky(grid), grid, color=GCOLOR[gname], lw=0.6, zorder=3)

    ax_top.set_ylim(0, kmax * 1.06)
    ax_right.set_xlim(0, kmax * 1.06)
    ax_top.set_axis_off()
    ax_right.set_axis_off()


def hist_panel(ax_main, ax_top, ax_right):
    style(ax_main)
    ax_main.set_xticks(XT)
    ax_main.set_yticks(XT)
    bins = np.linspace(X0, X1, 16)
    w = np.diff(bins)[0]

    for i, gname in enumerate(GROUPS):
        m = g == gname
        ax_main.scatter(x[m], y[m], s=6, c=GCOLOR[gname], alpha=0.72,
                        edgecolors="none", zorder=3)
        cx, _ = np.histogram(x[m], bins=bins)
        ax_top.bar(bins[:-1] + w * (0.25 + 0.5 * i), cx, width=w * 0.5,
                   color=GCOLOR[gname], alpha=0.62, lw=0, zorder=2)
        cy, _ = np.histogram(y[m], bins=bins)
        ax_right.barh(bins[:-1] + w * (0.25 + 0.5 * i), cy, height=w * 0.5,
                      color=GCOLOR[gname], alpha=0.62, lw=0, zorder=2)

    cx_all = max(np.histogram(x[g == gg], bins=bins)[0].max() for gg in GROUPS)
    cy_all = max(np.histogram(y[g == gg], bins=bins)[0].max() for gg in GROUPS)
    ax_top.set_ylim(0, cx_all * 1.08)
    ax_right.set_xlim(0, cy_all * 1.08)
    for a in (ax_top, ax_right):
        a.set_axis_off()


def box_panel(ax_main, ax_top, ax_right):
    style(ax_main)
    ax_main.set_xticks(XT)
    ax_main.set_yticks(XT)
    for gname in GROUPS:
        m = g == gname
        ax_main.scatter(x[m], y[m], s=6, c=GCOLOR[gname], alpha=0.72,
                        edgecolors="none", zorder=3)

    common = dict(whiskerprops=dict(color="#8A8A8A", lw=0.8),
                  capprops=dict(color="#8A8A8A", lw=0.8),
                  medianprops=dict(color="#333333", lw=0.9),
                  widths=0.42, patch_artist=True, manage_ticks=False)

    pos_top = {"g2": 0.76, "g1": 0.30}       # 上面红、下面蓝
    for gname in GROUPS:
        bp = ax_top.boxplot(x[g == gname], orientation="horizontal", positions=[pos_top[gname]],
                            **common)
        bp["boxes"][0].set(facecolor=GCOLOR[gname], alpha=0.80,
                           edgecolor=GCOLOR[gname], lw=0.6)
        for f in bp["fliers"]:
            f.set(marker="o", ms=1.8, mfc=GCOLOR[gname], mec="none", alpha=0.8)

    pos_right = {"g1": 0.30, "g2": 0.74}     # 左蓝右红
    for gname in GROUPS:
        bp = ax_right.boxplot(y[g == gname], orientation="vertical",
                              positions=[pos_right[gname]], **common)
        bp["boxes"][0].set(facecolor=GCOLOR[gname], alpha=0.80,
                           edgecolor=GCOLOR[gname], lw=0.6)
        for f in bp["fliers"]:
            f.set(marker="o", ms=1.8, mfc=GCOLOR[gname], mec="none", alpha=0.8)

    ax_top.set_ylim(0, 1)
    ax_top.set_xlim(X0, X1)
    ax_right.set_xlim(0, 1)
    ax_right.set_ylim(Y0, Y1)
    for a in (ax_top, ax_right):
        a.set_axis_off()


fig = plt.figure(figsize=(7.4, 5.9), dpi=300, facecolor="white")
outer = fig.add_gridspec(2, 2, left=0.055, right=0.985, bottom=0.065,
                         top=0.965, wspace=0.30, hspace=0.32)

specs = [(0, 0, "A", kde_panel, False), (0, 1, "B", kde_panel, True),
         (1, 0, "C", hist_panel, None), (1, 1, "D", box_panel, None)]

for r, c, tag, fn, arg in specs:
    sub = outer[r, c].subgridspec(2, 2, width_ratios=[4.4, 1.15],
                                  height_ratios=[1.0, 4.6],
                                  wspace=0.04, hspace=0.04)
    ax_main = fig.add_subplot(sub[1, 0])
    ax_top = fig.add_subplot(sub[0, 0])
    ax_right = fig.add_subplot(sub[1, 1])

    if arg is None:
        fn(ax_main, ax_top, ax_right)
    else:
        fn(ax_main, ax_top, ax_right, arg)

    ax_top.set_xlim(X0, X1)
    ax_right.set_ylim(Y0, Y1)
    fig.text(ax_top.get_position().x0 - 0.028,
             ax_top.get_position().y1 - 0.005, tag, fontsize=10,
             fontweight="bold", ha="left", va="top")

handles = [Line2D([], [], marker="o", ls="none", ms=4, markerfacecolor=GCOLOR[gname],
                  markeredgecolor="none", label=gname) for gname in GROUPS]
fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.985, 0.995),
           ncol=2, frameon=False, fontsize=7, handletextpad=0.3,
           columnspacing=1.0, borderaxespad=0)

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "边界散点图_四联"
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
