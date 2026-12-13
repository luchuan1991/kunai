# -*- coding: utf-8 -*-
"""带 P 值的线柱组合图（Line + bar combination with P values）

数据一（宽表）：首列分组 ID、其余列为时间点 → 折线图，末时间点两两检验；
数据二（分组 + 数值）→ 柱状图，组间两两检验。
两组分面并排，底部共享图例。差异算法 t-test / Wilcoxon，支持配对、
误差棒 SEM/SD/CI，折线曲率可调。

星号：*** p<0.001；** p<0.01；* p<0.05；否则 ns

输出：output/带P值的线柱组合图/带P值的线柱组合图.{png,pdf,svg,tif}
      + 差异检验结果.{xlsx,csv}
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.interpolate import make_interp_spline

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

D1 = Path(__file__).resolve().parents[1] / "data/group_compare/带P值的线柱组合图.xlsx"
D2 = Path(__file__).resolve().parents[1] / "data/group_compare/带P值的线柱组合图 (1).xlsx"
OUT = Path(r"D:/kunai/output/带P值的线柱组合图")

METHOD = "t_test"       # t_test / wilcoxon
PAIRED = False
ERROR = "sem"           # sem / sd / ci
CURV = 0.0              # 折线曲率，-1~1；0 为折线
SHOW_BAND = True        # 折线带状态区域（灰色高亮）
BAND_FROM = 0.42        # 带状态区域起始位置（占时间轴比例）
LEFT_FMT = "value"      # 左侧差异值显示：value(P值) / star(星号)
RIGHT_FMT = "star"      # 右侧差异值显示：star / value
COLORS = ["#D62728", "#1F3FA5", "#2CA02C", "#9467BD", "#8C564B"]
MARKERS = ["o", "s", "^", "D", "v"]
FS = 9

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False, "pdf.fonttype": 42, "ps.fonttype": 42,
})


def stars(p):
    if not np.isfinite(p): return "ns"
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"


def test(a, b):
    if METHOD == "wilcoxon":
        if PAIRED:
            d = a - b; d = d[d != 0]
            return stats.wilcoxon(d) if len(d) else (0, 1.0)
        return stats.mannwhitneyu(a, b, alternative="two-sided")
    return stats.ttest_rel(a, b) if PAIRED else stats.ttest_ind(a, b, equal_var=True)


def err_of(a):
    s, n = a.std(ddof=1), len(a)
    if ERROR == "sd": return s
    if ERROR == "ci": return stats.t.ppf(0.975, n - 1) * s / np.sqrt(n)
    return s / np.sqrt(n)


def draw_bracket(ax, x1, x2, y, text, span):
    t = span * 0.012
    ax.plot([x1, x1, x2, x2], [y - t, y, y, y - t], color="#222222", lw=0.9, zorder=8)
    ax.text((x1 + x2) / 2, y + t, text, ha="center", va="bottom",
            fontsize=FS - 1, color="#222222", zorder=9)


def main():
    d1 = pd.read_excel(D1)
    d2 = pd.read_excel(D2)
    g1 = list(dict.fromkeys(d1.iloc[:, 0]))
    g2 = list(dict.fromkeys(d2.iloc[:, 0]))
    xs = np.array([float(c) for c in d1.columns[1:]])
    print("折线组", g1, "时间点", len(xs), "；柱状组", g2)

    OUT.mkdir(parents=True, exist_ok=True)
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(12.4, 6.0), facecolor="white")
    records = []

    # ---------- 左：折线图 ----------
    lmeans, lerrs = [], []
    for g in g1:
        mat = d1[d1.iloc[:, 0] == g][d1.columns[1:]].to_numpy(float)
        lmeans.append(mat.mean(0)); lerrs.append(np.array([err_of(v) for v in mat.T]))
    # 折线带状态区域（灰色高亮，从 BAND_FROM 起到底）
    if SHOW_BAND:
        xfrom = xs[0] + (xs[-1] - xs[0]) * BAND_FROM
        axL.axvspan(xfrom, xs[-1] + 1.5, color="#BFBFBF", alpha=0.35, zorder=0)

    for gi, g in enumerate(g1):
        m = lmeans[gi]
        if CURV < 0:
            xx, yy = xs, m
        else:
            sp = make_interp_spline(xs, m, k=3)
            xx = np.linspace(xs[0], xs[-1], 240); yy = sp(xx)
        c = COLORS[gi % len(COLORS)]
        axL.plot(xx, yy, color=c, lw=2, zorder=3 + gi)
        axL.scatter(xs, m, color=c, marker=MARKERS[gi % len(MARKERS)], s=36,
                    edgecolor="white", linewidth=0.6, zorder=6 + gi)
        axL.errorbar(xs, m, yerr=lerrs[gi], fmt="none", ecolor=c, elinewidth=1.1,
                     capsize=3, zorder=5 + gi)
    last = len(xs) - 1
    lvals = [m[last] for m in lmeans]
    ylo = min(m.min() - e.max() for m, e in zip(lmeans, lerrs))
    yhi = max(m.max() + e.max() for m, e in zip(lmeans, lerrs))
    lspan = yhi - ylo
    for k, (i, j) in enumerate(combinations(range(len(g1)), 2)):
        a = d1[d1.iloc[:, 0] == g1[i]][d1.columns[-1]].to_numpy(float)
        b = d1[d1.iloc[:, 0] == g1[j]][d1.columns[-1]].to_numpy(float)
        if PAIRED:
            n = min(len(a), len(b)); a, b = a[:n], b[:n]
        s, p = test(a, b)
        records.append({"panel": "line", "variable": d1.columns[-1],
                        "group1": g1[i], "group2": g1[j], "method": METHOD,
                        "statistic": s, "p": p, "significance": stars(p)})
        lab = (f"{p:.2g}" if LEFT_FMT == "value" else stars(p))
        draw_bracket(axL, xs[-1] + 1.0 + k * 1.6, xs[-1] + 2.1 + k * 1.6,
                     max(lvals[i], lvals[j]) + lspan * (0.03 + 0.05 * k), lab, lspan)
    axL.set_xlim(xs[0] - 2, xs[-1] + 2 + 1.6 * 3)
    axL.set_ylim(ylo - lspan * 0.05, yhi + lspan * 0.18)
    axL.set_xticks(xs[::2])
    axL.set_xlabel("Age", fontsize=FS + 1)
    axL.set_ylabel("Weight", fontsize=FS + 1)
    axL.tick_params(labelsize=FS)
    axL.grid(False)

    # ---------- 右：柱状图 ----------
    bmeans, berrs, bvals = [], [], []
    for g in g2:
        v = d2[d2.iloc[:, 0] == g].iloc[:, 1].dropna().to_numpy(float)
        bvals.append(v); bmeans.append(v.mean()); berrs.append(err_of(v))
    bmax = max(m + e for m, e in zip(bmeans, berrs))
    bspan = bmax
    xb = np.arange(len(g2))
    for gi, g in enumerate(g2):
        c = COLORS[gi % len(COLORS)]
        axR.bar(xb[gi], bmeans[gi], width=0.58, color=c, edgecolor="#333333",
                linewidth=0.6, yerr=berrs[gi], capsize=3,
                error_kw={"elinewidth": 1.0, "ecolor": "#333333"}, zorder=3)
        jx = (np.arange(len(bvals[gi])) - (len(bvals[gi]) - 1) / 2) * 0.055
        axR.scatter(xb[gi] + jx, bvals[gi], s=34, color=c, edgecolor="#333333",
                    linewidth=0.6, zorder=5)
    for k, (i, j) in enumerate(combinations(range(len(g2)), 2)):
        a, b = bvals[i], bvals[j]
        if PAIRED:
            n = min(len(a), len(b)); a, b = a[:n], b[:n]
        s, p = test(a, b)
        records.append({"panel": "bar", "variable": d2.columns[1],
                        "group1": g2[i], "group2": g2[j], "method": METHOD,
                        "statistic": s, "p": p, "significance": stars(p)})
        y = bmax * (1.03 + 0.06 * k)
        t = bspan * 0.010
        axR.plot([xb[i], xb[i], xb[j], xb[j]], [y - t, y, y, y - t],
                 color="#222222", lw=0.9, zorder=8)
        rlab = (f"{p:.2g}" if RIGHT_FMT == "value" else stars(p))
        axR.text((xb[i] + xb[j]) / 2, y + t, rlab, ha="center", va="bottom",
                 fontsize=FS - 1, color="#222222", zorder=9)
    axR.set_xticks(xb); axR.set_xticklabels(g2, fontsize=FS - 1)
    axR.set_ylim(0, bmax * 1.28)
    axR.set_ylabel(d2.columns[1], fontsize=FS + 1)
    axR.tick_params(labelsize=FS)
    axR.grid(False)

    for ax in (axL, axR):
        for sp in ax.spines.values():
            sp.set_linewidth(1.0); sp.set_color("#333333")
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)

    # 底部共享图例（按折线图分组顺序）
    handles = [Line2D([0], [0], color=COLORS[i % len(COLORS)],
                      marker=MARKERS[i % len(MARKERS)], lw=2, label=g)
               for i, g in enumerate(g1)]
    fig.legend(handles=handles, loc="lower center", ncol=len(g1),
               frameon=False, fontsize=FS, bbox_to_anchor=(0.5, 0.0))
    fig.subplots_adjust(left=0.07, right=0.98, top=0.96, bottom=0.16, wspace=0.30)

    png = OUT / "带P值的线柱组合图.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT / "带P值的线柱组合图.pdf", facecolor="white")
    fig.savefig(OUT / "带P值的线柱组合图.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT / "带P值的线柱组合图.tif", dpi=(300, 300), compression="tiff_lzw")

    res = pd.DataFrame(records)
    res.to_csv(OUT / "差异检验结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT / "差异检验结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="差异检验", index=False)
    print(res.to_string(index=False))
    print(f"[ok] 输出目录: {OUT}")


if __name__ == "__main__":
    main()
