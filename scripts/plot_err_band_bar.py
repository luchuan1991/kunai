# -*- coding: utf-8 -*-
"""误差柱状图 + 带状折线图（Combo: error bar chart + banded line）

数据一（柱状）：首列分类 ID，第一行物质 ID（时间点）；
数据二（带状折线）：行列须与数据一完全一致。
双 Y 轴：柱状与带状各有自己的刻度（本例都 0~120）。
带状中线为均值，上下边界为均值±误差（SEM / SD / CI）；
曲率 -1~1 控制样条平滑（0 为折线），平滑后均值可能轻微偏移。

输出：output/误差柱状图+带状折线图/误差柱状图+带状折线图.{png,pdf,svg,tif}
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.interpolate import make_interp_spline

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

D1 = Path(__file__).resolve().parents[1] / "data/charts/bar/误差柱状图+带状折线图.xlsx"
D2 = Path(__file__).resolve().parents[1] / "data/charts/bar/误差柱状图+带状折线图 (1).xlsx"
OUT = Path(r"D:/kunai/output/误差柱状图+带状折线图")

ERROR = "sem"       # sem / sd / ci
CURV = 0.5          # -1 ~ 1
COLORS = ["#E3A45A", "#A020C8", "#4A6FE0", "#2E7D32", "#C62828"]
BAND_ALPHA = 0.30
FS = 9

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Microsoft YaHei", "Arial", "DejaVu Sans"],
    "axes.unicode_minus": False, "pdf.fonttype": 42, "ps.fonttype": 42,
})


def err_of(a):
    s, n = np.std(a, ddof=1), len(a)
    if ERROR == "sd": return s
    if ERROR == "ci": return stats.t.ppf(0.975, n - 1) * s / np.sqrt(n)
    return s / np.sqrt(n)


def smooth(xs, y, curv):
    if curv <= 0 or len(xs) < 3:
        return xs, np.asarray(y, float)
    sp = make_interp_spline(xs, np.asarray(y, float), k=3)
    xd = np.linspace(xs[0], xs[-1], 260)
    return xd, sp(xd)


def main():
    d1 = pd.read_excel(D1)
    d2 = pd.read_excel(D2)
    groups = list(dict.fromkeys(d1.iloc[:, 0]))
    xs = np.array([float(c) for c in d1.columns[1:]])
    print(f"分组 {groups}；时间点 {len(xs)}（{xs[0]:g}~{xs[-1]:g}）；误差 {ERROR}；曲率 {CURV}")

    OUT.mkdir(parents=True, exist_ok=True)
    fig, ax1 = plt.subplots(figsize=(11.0, 6.8), facecolor="white")
    ax2 = ax1.twinx()

    # ---------- 数据一：柱状（左轴） ----------
    bar_m, bar_e = [], []
    for g in groups:
        mat = d1[d1.iloc[:, 0] == g][d1.columns[1:]].to_numpy(float)
        bar_m.append(mat.mean(0)); bar_e.append(np.array([err_of(v) for v in mat.T]))
    n = len(groups)
    width = (xs[1] - xs[0]) * 0.78 / n
    x = xs                      # 柱状与带状共用真实时间点坐标（不可错位）
    for gi, g in enumerate(groups):
        off = (gi - (n - 1) / 2) * width
        ax1.bar(x + off, bar_m[gi], width, yerr=bar_e[gi], color=COLORS[gi % len(COLORS)],
                edgecolor="#555555", linewidth=0.5, capsize=2.5,
                error_kw={"elinewidth": 0.9, "ecolor": "#333333"}, zorder=3)

    # ---------- 数据二：带状折线（右轴） ----------
    for gi, g in enumerate(groups):
        mat = d2[d2.iloc[:, 0] == g][d2.columns[1:]].to_numpy(float)
        m = mat.mean(0)
        e = np.array([err_of(v) for v in mat.T])
        xd, ys = smooth(xs, m, CURV)
        _, ylo = smooth(xs, m - e, CURV)
        _, yhi = smooth(xs, m + e, CURV)
        c = COLORS[gi % len(COLORS)]
        ax2.fill_between(xd, ylo, yhi, color=c, alpha=BAND_ALPHA, linewidth=0, zorder=2)
        ax2.plot(xd, ys, color=c, linewidth=1.4, zorder=4)

    # 双轴统一到 0~120（取两表最大值向上取整到 20）
    gmax = max(np.nanmax(d1.iloc[:, 1:].to_numpy(float)), np.nanmax(d2.iloc[:, 1:].to_numpy(float)))
    ytop = int(np.ceil(gmax / 20) * 20)
    ax1.set_ylim(0, ytop); ax2.set_ylim(0, ytop)
    ax1.set_xticks(xs[::2]); ax1.set_xticklabels([str(int(v)) for v in xs[::2]], fontsize=FS)
    ax1.set_xlim(xs[0]-1.5, xs[-1]+1.5)
    ax1.set_xlabel("X", fontsize=FS + 1)
    ax1.set_ylabel("误差柱-Y", fontsize=FS + 1)
    ax2.set_ylabel("误差带-Y", fontsize=FS + 1)
    ax1.tick_params(axis="y", labelsize=FS)
    ax2.tick_params(axis="y", labelsize=FS)
    ax1.grid(False); ax2.grid(False)
    for ax in (ax1, ax2):
        for sp in ax.spines.values():
            sp.set_linewidth(0.9); sp.set_color("#333333")
    ax1.spines["top"].set_visible(False); ax2.spines["top"].set_visible(False)

    handles = [Patch(facecolor=COLORS[gi % len(COLORS)], edgecolor="#555555", label=g)
               for gi, g in enumerate(groups)]
    ax1.legend(handles=handles, frameon=False, fontsize=FS, loc="upper right")
    fig.subplots_adjust(left=0.09, right=0.91, bottom=0.12, top=0.95)

    png = OUT / "误差柱状图+带状折线图.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT / "误差柱状图+带状折线图.pdf", facecolor="white")
    fig.savefig(OUT / "误差柱状图+带状折线图.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT / "误差柱状图+带状折线图.tif", dpi=(300, 300), compression="tiff_lzw")
    print(f"[ok] 输出目录: {OUT}")


if __name__ == "__main__":
    main()
