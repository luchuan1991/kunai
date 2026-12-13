# -*- coding: utf-8 -*-
"""差异趋势图（四联：箱式图 / 柱状图 / 小提琴图 / 散点图 + 带状误差趋势线）

复现平台「统计学分析 - 差异趋势图」卡片。

数据：第一列 group（A/B 两组），其后每列一个物质（BS/RS/RE/VE/SE）。
每个子图在 5 个物质位置画分布，并叠加一条灰蓝色带状趋势线
（中线 = 该物质全部样本均值，带宽 = 均值 ± SEM），顶部标注物质两两差异。

输出：output/差异趋势图/差异趋势图.{png,pdf,svg,tif}
"""

from __future__ import annotations

import os
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from scipy import stats
from scipy.interpolate import PchipInterpolator

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/差异趋势图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/差异趋势图")
STEM = "差异趋势图"

COLORS = ["#D6A276", "#9E2CB1", "#7982D8", "#F1CACF", "#91BCB6"]
BAND_FILL = "#AFC0DB"
BAND_LINE = "#4A7BC8"
INK = "#333333"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "path",
})


def stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "n.s."


def add_band(ax, xs, mean, sem, n_dense=200):
    xd = np.linspace(xs.min(), xs.max(), n_dense)
    f_m = PchipInterpolator(xs, mean)
    f_lo = PchipInterpolator(xs, mean - sem)
    f_hi = PchipInterpolator(xs, mean + sem)
    ax.fill_between(xd, f_lo(xd), f_hi(xd), color=BAND_FILL, alpha=0.55,
                    linewidth=0, zorder=3)
    ax.plot(xd, f_m(xd), color=BAND_LINE, linewidth=1.5, zorder=4,
            solid_capstyle="round")


def draw_sig(ax, xs, pmat, y_start, y_step, ycap):
    """顶部两两比较：跨度小的画在内层，逐行上叠。"""
    pairs = sorted(combinations(range(len(xs)), 2), key=lambda t: (t[1] - t[0], t[0]))
    for row, (i, j) in enumerate(pairs):
        y = y_start + row * y_step
        x1, x2 = xs[i], xs[j]
        ax.plot([x1, x1, x2, x2], [y - y_step * 0.18, y, y, y - y_step * 0.18],
                color="#666666", linewidth=0.6, solid_capstyle="butt", zorder=6)
        ax.text((x1 + x2) / 2, y + y_step * 0.16, stars(pmat[i, j]),
                ha="center", va="bottom", fontsize=4.0, color=INK, zorder=7)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol = df.columns[0]
    subs = list(df.columns[1:])
    print(f"{len(df)} 行：分组 {df[gcol].value_counts().to_dict()}；物质 {subs}")

    vals = [df[s].dropna().to_numpy(float) for s in subs]
    mean = np.array([v.mean() for v in vals])
    sem = np.array([v.std(ddof=1) for v in vals])   # 带宽 = ±SD（对齐平台表现）
    print("\n各物质 均值 ± SD：")
    for s, m, e in zip(subs, mean, sem):
        print(f"  {s}: {m:.2f} ± {e:.2f} (n={len(df[s].dropna())})")

    pmat = np.ones((len(subs), len(subs)))
    for i, j in combinations(range(len(subs)), 2):
        pmat[i, j] = pmat[j, i] = stats.ttest_ind(vals[i], vals[j], equal_var=False).pvalue
    print("\n两两 Welch t 检验：")
    for i, j in combinations(range(len(subs)), 2):
        print(f"  {subs[i]} vs {subs[j]}: p={pmat[i, j]:.3g} {stars(pmat[i, j])}")

    xs = np.arange(len(subs))
    y_top = float((mean + sem).max())
    ylim_max = y_top * 1.55

    fig, axes = plt.subplots(2, 2, figsize=(7.4, 6.8), facecolor="white")
    kinds = ["box", "bar", "violin", "scatter"]
    rng = np.random.default_rng(7)

    for ax, kind in zip(axes.ravel(), kinds):
        ax.set_facecolor("white")
        ax.set_axisbelow(True)

        for k, (s, v) in enumerate(zip(subs, vals)):
            c = COLORS[k % len(COLORS)]
            jit = rng.uniform(-0.16, 0.16, len(v))

            if kind == "box":
                bp = ax.boxplot([v], positions=[k], widths=0.58, patch_artist=True,
                                showfliers=False, zorder=2,
                                medianprops=dict(color="#333333", linewidth=1.0),
                                whiskerprops=dict(color="#555555", linewidth=0.8),
                                capprops=dict(color="#555555", linewidth=0.8),
                                boxprops=dict(facecolor=c, edgecolor="#555555",
                                              linewidth=0.8, alpha=0.6))
                ax.scatter(k + jit, v, s=5, color=c, alpha=0.85, linewidths=0,
                           zorder=2.5)
            elif kind == "bar":
                ax.bar(k, v.mean(), width=0.62, color=c, edgecolor="none", zorder=2)
                ax.errorbar(k, v.mean(), yerr=v.std(ddof=1), fmt="none",
                            ecolor="#555555", elinewidth=0.9, capsize=3, zorder=2.6)
                ax.scatter(k + jit * 1.1, v, s=5, color=c, alpha=0.55,
                           linewidths=0, zorder=3)
            elif kind == "violin":
                vp = ax.violinplot([v], positions=[k], widths=0.82,
                                   showmeans=False, showextrema=False,
                                   showmedians=False)
                for body in vp["bodies"]:
                    body.set_facecolor(c)
                    body.set_edgecolor("#555555")
                    body.set_linewidth(0.8)
                    body.set_alpha(0.55)
                    body.set_zorder(2)
                ax.scatter(k + jit, v, s=5, color=c, alpha=0.85, linewidths=0, zorder=2.5)
            else:
                ax.scatter(k + jit, v, s=6, color=c, alpha=0.9, linewidths=0, zorder=2.5)

        add_band(ax, xs, mean, sem)

        ax.set_xlim(-0.65, len(subs) - 0.35)
        ax.set_ylim(0, ylim_max)
        ax.set_xticks(xs)
        ax.set_xticklabels(subs, fontsize=6.5)
        yticks = np.arange(0, ylim_max, 3)
        ax.set_yticks(yticks)
        ax.tick_params(axis="y", labelsize=6, length=2, width=0.6, color=INK, pad=1.5)
        ax.tick_params(axis="x", length=0, pad=3, colors=INK)

        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_linewidth(0.7)
            ax.spines[side].set_color(INK)

        draw_sig(ax, xs, pmat, y_start=y_top * 1.06, y_step=y_top * 0.048,
                 ycap=ylim_max * 0.98)

    handles = [Line2D([0], [0], marker="o", color="none", markersize=3.6,
                      markerfacecolor=COLORS[k % len(COLORS)],
                      markeredgecolor="#555555", markeredgewidth=0.4, label=s)
               for k, s in enumerate(subs)]
    axes[0, 1].legend(handles=handles, loc="center left",
                      bbox_to_anchor=(1.02, 0.5), frameon=False, fontsize=6,
                      handletextpad=0.4, labelspacing=0.35, borderpad=0.2)

    fig.subplots_adjust(left=0.075, right=0.905, bottom=0.06, top=0.985,
                        wspace=0.28, hspace=0.22)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    png = OUT_DIR / f"{STEM}.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{STEM}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{STEM}.svg", facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / f"{STEM}.tif", dpi=(300, 300), compression="tiff_lzw")

    print(f"\nylim 统一 0–{ylim_max:.1f}；输出目录:", OUT_DIR)
    for f in sorted(OUT_DIR.iterdir()):
        print(f"  {f.name}  {os.path.getsize(f) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
