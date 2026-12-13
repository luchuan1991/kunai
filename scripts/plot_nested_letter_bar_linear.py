# -*- coding: utf-8 -*-
"""嵌套字母柱状图（线性坐标版）

复现平台「统计学分析 - 嵌套字母柱状图」卡片（第二版：线性 y 轴、4 个子柱）。

数据结构：第一列子柱 ID（T1–T4）、第二列重复编号（C1–C5）、其后每列一个母柱（groupA–D），
每格 5 个重复。

平台实现规则（由截图像素反解，误差 ≤ 2%）：
    1. 母柱（灰柱）高度 = 重复数 × mean(各子柱均值)，误差线 = 重复数 × SD(各子柱均值)；
       等价于「该组全部观测值之和 ÷ 子柱数」。这一步保证灰柱顶与截图刻度换算值一致。
    2. 子柱高度 = 各子柱均值，误差线 = ±SD（只向上）；
    3. 母柱比较：以「子柱均值」为观测（每组 n = 子柱数）做单因素 ANOVA + Fisher LSD，
       df = 总观测数 − 组数，再转紧凑字母；
    4. 子柱比较：母柱内各子柱的 5 次重复做单因素 ANOVA + Fisher LSD（df = 4×(n−1)），
       显著者画水平连线标 */**/***。

输出：output/嵌套字母柱状图/ 下 PNG(300dpi,RGB)/PDF/SVG/TIFF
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
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter
from scipy import stats

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/嵌套字母柱状图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/嵌套字母柱状图")
STEM = "嵌套字母柱状图"

SUB_COLORS = {"T1": "#D6A276", "T2": "#9E2CB1", "T3": "#7982D8", "T4": "#F1CACF"}
GREY = "#BFBFBF"
INK = "#333333"
BAR_W = 0.203        # 子柱宽（组间距为 1）
SUB_OFF = 0.227      # 子柱中心相对组中心偏移
GREY_W = 0.909       # 灰柱（母柱）宽

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "path",
})


def lsd_pairwise(samples: list[np.ndarray]):
    """单因素 ANOVA + Fisher LSD：两两 p 值矩阵、MSE、组内自由度。"""
    k = len(samples)
    n_i = np.array([len(s) for s in samples], float)
    means = np.array([s.mean() for s in samples])
    ss_w = sum(((s - s.mean()) ** 2).sum() for s in samples)
    df_w = int(n_i.sum() - k)
    mse = ss_w / df_w
    pmat = np.ones((k, k))
    for i, j in combinations(range(k), 2):
        se = np.sqrt(mse * (1 / n_i[i] + 1 / n_i[j]))
        pmat[i, j] = pmat[j, i] = 2 * stats.t.sf(abs(means[i] - means[j]) / se, df_w)
    return pmat, mse, df_w


def stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def compact_letters(pmat: np.ndarray, means: np.ndarray | None = None) -> list[str]:
    """紧凑字母显示（Piepho 全子集算法）。

    枚举所有「组内两两不显著」的子集，保留极大子集，每个极大子集给一个字母；
    字母按子集内最大均值降序分配，组按字母序拼接。
    """
    k = pmat.shape[0]
    ns = pmat > 0.05
    if means is None:
        means = np.zeros(k)

    valid: list[tuple[int, ...]] = []
    for size in range(k, 0, -1):
        for comb in combinations(range(k), size):
            if all(ns[i, j] for i, j in combinations(comb, 2)):
                valid.append(comb)
    maximal = [c for c in valid if not any(set(c) < set(d) for d in valid)]

    maximal.sort(key=lambda c: -means[list(c)].max())
    letters = "abcdefghijklmn"
    assign = ["" for _ in range(k)]
    for gi, comb in enumerate(maximal):
        for i in comb:
            if letters[gi] not in assign[i]:
                assign[i] += letters[gi]
    return [ "".join(sorted(a)) for a in assign ]


def main() -> None:
    raw = pd.read_excel(DATA_FILE)
    sub_id, rep_id = raw.columns[0], raw.columns[1]
    mothers = list(raw.columns[2:])
    subs = list(dict.fromkeys(raw[sub_id]))
    n_rep = int(raw.groupby(sub_id).size().max())
    n_sub = len(subs)

    long = raw.melt(id_vars=[sub_id, rep_id], value_vars=mothers,
                    var_name="mother", value_name="value").dropna()

    mean = long.groupby(["mother", sub_id])["value"].mean().unstack()
    sd = long.groupby(["mother", sub_id])["value"].std(ddof=1).unstack()

    print(f"数据 {len(raw)} 行：{n_sub} 个子柱 × {n_rep} 次重复 × {len(mothers)} 个母柱")
    print("\n子柱均值 ± SD：")
    print((mean.round(2).astype(str) + " ± " + sd.round(2).astype(str)).to_string())

    # 母柱：以子柱均值为观测（n = 子柱数），高度与误差再乘重复数
    grey_h = {g: n_rep * mean.loc[g].mean() for g in mothers}
    grey_e = {g: n_rep * mean.loc[g].std(ddof=1) for g in mothers}
    print("\n母柱（= 重复数 × 子柱均值均值）：")
    for g in mothers:
        print(f"  {g}: {grey_h[g]:.1f} ± {grey_e[g]:.1f}")

    # 母柱多重比较
    m_samples = [mean.loc[g].to_numpy() for g in mothers]
    mpmat, mmse, mdf = lsd_pairwise(m_samples)
    mletters = compact_letters(mpmat, np.array([mean.loc[g].mean() for g in mothers]))
    print(f"\n母柱 LSD(df={mdf}, MSE={mmse:.4g})：")
    for i, j in combinations(range(len(mothers)), 2):
        print(f"   {mothers[i]} vs {mothers[j]}: p={mpmat[i, j]:.4g} {stars(mpmat[i, j])}")
    print("   字母:", {g: l for g, l in zip(mothers, mletters)})

    # 子柱比较
    sub_tests = {}
    for g in mothers:
        samples = [long[(long.mother == g) & (long[sub_id] == s)]["value"].to_numpy()
                   for s in subs]
        pmat, mse, dfw = lsd_pairwise(samples)
        sub_tests[g] = pmat
        print(f"\n[{g}] 子柱 LSD(df={dfw}, MSE={mse:.4g})")
        for i, j in combinations(range(n_sub), 2):
            print(f"   {subs[i]} vs {subs[j]}: p={pmat[i, j]:.4g} {stars(pmat[i, j])}")

    # ---------------------------------------------------------------- 画布
    fig, ax = plt.subplots(figsize=(5.6, 5.1), facecolor="white")
    ax.set_facecolor("white")
    xpos = {g: i for i, g in enumerate(mothers)}
    ymax = 1700

    for g in mothers:
        x = xpos[g]
        total = float(grey_h[g])

        ax.bar(x, total, width=GREY_W, color=GREY, edgecolor=INK,
               linewidth=0.6, zorder=1)

        for k, s in enumerate(subs):
            xo = x + (k - (n_sub - 1) / 2) * SUB_OFF
            m, d = float(mean.loc[g, s]), float(sd.loc[g, s])
            ax.bar(xo, m, width=BAR_W, color=SUB_COLORS.get(s, "#888"),
                   edgecolor=INK, linewidth=0.6, zorder=2)
            ax.errorbar(xo, m, yerr=[[0], [d]], fmt="none", ecolor=INK,
                        elinewidth=0.7, capsize=2.0, capthick=0.7, zorder=3)

        ax.errorbar(x, total, yerr=[[0], [float(grey_e[g])]], fmt="none", ecolor=INK,
                    elinewidth=0.7, capsize=3.2, capthick=0.7, zorder=3)

        pmat = sub_tests[g]
        y_prev = None
        for i, j in combinations(range(n_sub), 2):
            p = pmat[i, j]
            if p >= 0.05:
                continue
            top = max(float(mean.loc[g, subs[i]] + sd.loc[g, subs[i]]),
                      float(mean.loc[g, subs[j]] + sd.loc[g, subs[j]]))
            # 沿全局高度单调递增，避免不同基准造成连线叠压
            y = top + 14 if y_prev is None else max(top + 14, y_prev + 34)
            y_prev = y
            x1 = x + (i - (n_sub - 1) / 2) * SUB_OFF
            x2 = x + (j - (n_sub - 1) / 2) * SUB_OFF
            ax.plot([x1, x2], [y, y], color=INK, linewidth=0.7,
                    solid_capstyle="butt", zorder=4)
            ax.text((x1 + x2) / 2, y + 3, stars(p), ha="center", va="bottom",
                    fontsize=6.2, color=INK, zorder=5)

        ax.text(x, total + float(grey_e[g]) + 30, mletters[x], ha="center", va="bottom",
                fontsize=10, color=INK, zorder=5)

    ax.set_ylim(0, ymax)
    ax.set_xlim(-0.55, 3.55)
    ax.set_yticks([0, 300, 600, 900, 1200, 1500, 1700])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v):,}"))
    ax.set_xticks(list(xpos.values()))
    ax.set_xticklabels(mothers)
    ax.tick_params(axis="y", labelsize=7.5, length=2.5, width=0.7, color=INK,
                   direction="out", pad=2)
    ax.tick_params(axis="x", length=0, labelsize=7.5, pad=4, colors=INK)
    ax.set_ylabel("Y", fontsize=7.5, labelpad=3, color=INK)

    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.7)
        ax.spines[side].set_color(INK)

    handles = [Patch(facecolor=SUB_COLORS.get(s, "#888"), edgecolor=INK,
                     linewidth=0.5, label=s) for s in subs]
    leg = ax.legend(handles=handles, title="Group", loc="upper left",
                    bbox_to_anchor=(-0.205, 1.0), frameon=False, fontsize=6.5,
                    title_fontsize=7, handlelength=0.85, handleheight=0.75,
                    handletextpad=0.45, labelspacing=0.22, borderpad=0.1)
    leg._legend_box.align = "left"

    fig.subplots_adjust(left=0.195, right=0.975, bottom=0.075, top=0.985)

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

    print("\n输出目录:", OUT_DIR)
    for f in sorted(OUT_DIR.iterdir()):
        print(f"  {f.name}  {os.path.getsize(f) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
