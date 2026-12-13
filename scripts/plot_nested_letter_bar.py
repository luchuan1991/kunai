# -*- coding: utf-8 -*-
"""嵌套字母柱状图（指数比例）

复现平台「统计学分析 - 嵌套字母柱状图（指数比例）」卡片。

数据结构（长表，15 行）：name=子柱 ID（T1/T2/T3）、sum=重复编号（C1–C5）、
groupA–groupD 为四个母柱，每格 5 个重复。

绘图规则（由平台截图反解）：
    1. 每个母柱先画一个灰色底柱，高度 = 三个子柱均值之和（对数轴）；
    2. 三个子柱并排画在灰柱内，各自高度 = 该子柱均值，误差线为 ±SD（只向上）；
    3. 灰柱顶部画母柱总和的 ±SD 误差线，上方标多重比较字母；
    4. 母柱内三子柱两两比较（单因素 ANOVA + Fisher LSD，df=12），
       显著者画水平连线并标 */**/***，不显著不画。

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
from scipy import stats

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/嵌套字母柱状图（指数比例）.xlsx"
OUT_DIR = Path(r"D:/kunai/output/嵌套字母柱状图")
STEM = "嵌套字母柱状图_指数比例"

SUB_COLORS = {"T1": "#A4482E", "T2": "#285D7F", "T3": "#A8CCE5"}
GREY = "#BFBFBF"
INK = "#1F1F1E"
BAR_W = 0.266        # 子柱宽（以组间距为 1）
SUB_OFF = 0.276      # 子柱中心相对组中心的偏移
GREY_W = 0.833       # 灰柱（母柱）宽

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "path",
})


# ---------------------------------------------------------------- 统计
def lsd_pairwise(samples: list[np.ndarray]) -> tuple[np.ndarray, float, int]:
    """单因素 ANOVA + Fisher LSD：返回两两 p 值矩阵、MSE、组内自由度。"""
    k = len(samples)
    n_i = np.array([len(s) for s in samples], float)
    means = np.array([s.mean() for s in samples])
    ss_w = sum(((s - s.mean()) ** 2).sum() for s in samples)
    df_w = int(n_i.sum() - k)
    mse = ss_w / df_w

    pmat = np.ones((k, k))
    for i, j in combinations(range(k), 2):
        se = np.sqrt(mse * (1 / n_i[i] + 1 / n_i[j]))
        t = abs(means[i] - means[j]) / se
        p = 2 * stats.t.sf(t, df_w)
        pmat[i, j] = pmat[j, i] = p
    return pmat, mse, df_w


def stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def compact_letters(pmat: np.ndarray, means=None) -> list[str]:
    """紧凑字母显示（Piepho 全子集算法）。"""
    k = pmat.shape[0]
    ns = pmat > 0.05
    order = list(range(k))
    groups: list[list[int]] = []
    for i in order:
        placed = False
        for g in groups:
            if all(ns[i, j] for j in g):
                g.append(i)
                placed = True
        if not placed:
            groups.append([i])

    letters = "abcdefghijklmn"
    assign = ["" for _ in range(k)]
    for gi, g in enumerate(groups):
        for i in g:
            if letters[gi] not in assign[i]:
                assign[i] += letters[gi]
    return assign


# ---------------------------------------------------------------- 绘图
def main() -> None:
    raw = pd.read_excel(DATA_FILE)
    cols = list(raw.columns)
    sub_id, rep_id, mothers = cols[0], cols[1], cols[2:]
    subs = list(dict.fromkeys(raw[sub_id]))

    long = raw.melt(id_vars=[sub_id, rep_id], value_vars=mothers,
                    var_name="mother", value_name="value").dropna()

    mean = long.groupby(["mother", sub_id])["value"].mean().unstack()
    sd = long.groupby(["mother", sub_id])["value"].std(ddof=1).unstack()
    n_rep = int(long.groupby([sub_id, "mother"]).size().max())

    # 母柱值：同一重复下三个子柱求和
    sums = raw.groupby(rep_id)[mothers].sum()
    m_mean, m_sd = sums.mean(), sums.std(ddof=1)

    print(f"数据 {len(raw)} 行：{len(subs)} 个子柱 × {n_rep} 次重复 × {len(mothers)} 个母柱")
    print("\n子柱均值 ± SD：")
    print((mean.round(4).astype(str) + " ± " + sd.round(4).astype(str)).to_string())
    print("\n母柱（三子柱之和）：")
    for g in mothers:
        print(f"  {g}: {m_mean[g]:.4f} ± {m_sd[g]:.4f}")

    # 每个母柱内三子柱两两比较
    sub_tests: dict[str, dict] = {}
    for g in mothers:
        samples = [long[(long.mother == g) & (long[sub_id] == s)]["value"].to_numpy()
                   for s in subs]
        pmat, mse, dfw = lsd_pairwise(samples)
        sub_tests[g] = {"pmat": pmat, "mse": mse, "df": dfw}
        print(f"\n[{g}] 子柱 LSD(df={dfw}, MSE={mse:.6g})")
        for i, j in combinations(range(len(subs)), 2):
            print(f"   {subs[i]} vs {subs[j]}: p={pmat[i, j]:.4g} {stars(pmat[i, j])}")

    # 母柱间多重比较
    mpmat, mmse, mdf = lsd_pairwise([sums[g].to_numpy() for g in mothers])
    mletters = compact_letters(mpmat)
    print(f"\n母柱 LSD(df={mdf}, MSE={mmse:.6g}) 字母:",
          {g: l for g, l in zip(mothers, mletters)})
    for i, j in combinations(range(len(mothers)), 2):
        print(f"   {mothers[i]} vs {mothers[j]}: p={mpmat[i, j]:.4g} {stars(mpmat[i, j])}")

    # ------------------------------------------------------------ 画布
    fig, ax = plt.subplots(figsize=(5.4, 5.2), facecolor="white")
    ax.set_facecolor("white")
    ax.set_yscale("log")
    Y_BOT = 0.01

    xpos = {g: i for i, g in enumerate(mothers)}

    for g in mothers:
        x = xpos[g]
        total = float(m_mean[g])

        # 灰柱（母柱底）
        ax.bar(x, total - Y_BOT, width=GREY_W, bottom=Y_BOT, color=GREY,
               edgecolor=INK, linewidth=0.55, zorder=1)

        # 子柱 + 误差线
        for k, s in enumerate(subs):
            xo = x + (k - (len(subs) - 1) / 2) * SUB_OFF
            m, d = float(mean.loc[g, s]), float(sd.loc[g, s])
            ax.bar(xo, m - Y_BOT, width=BAR_W, bottom=Y_BOT, color=SUB_COLORS.get(s, "#888"),
                   edgecolor=INK, linewidth=0.55, zorder=2)
            ax.errorbar(xo, m, yerr=[[0], [d]], fmt="none", ecolor=INK,
                        elinewidth=0.8, capsize=2.6, capthick=0.8, zorder=3)

        # 母柱误差线（总和 ±SD，只向上）
        ax.errorbar(x, total, yerr=[[0], [float(m_sd[g])]], fmt="none", ecolor=INK,
                    elinewidth=0.8, capsize=3.6, capthick=0.8, zorder=3)

        # 子柱两两比较连线
        pmat = sub_tests[g]["pmat"]
        idx = 0
        for i, j in combinations(range(len(subs)), 2):
            p = pmat[i, j]
            if p >= 0.05:
                continue
            top = max(float(mean.loc[g, subs[i]] + sd.loc[g, subs[i]]),
                      float(mean.loc[g, subs[j]] + sd.loc[g, subs[j]]))
            y = top * 10 ** (0.05 + 0.085 * idx)
            x1 = x + (i - (len(subs) - 1) / 2) * SUB_OFF
            x2 = x + (j - (len(subs) - 1) / 2) * SUB_OFF
            ax.plot([x1, x2], [y, y], color=INK, linewidth=0.8,
                    solid_capstyle="butt", zorder=4)
            ax.text((x1 + x2) / 2, y * 1.02, stars(p), ha="center", va="bottom",
                    fontsize=8.5, color=INK, zorder=5)
            idx += 1

        # 母柱字母
        y_lab = (total + float(m_sd[g])) * 10 ** 0.13
        ax.text(x, y_lab, mletters[x], ha="center", va="bottom",
                fontsize=11, color=INK, zorder=5)

    ax.set_ylim(Y_BOT, 1.0)
    ax.set_xlim(-0.45, 3.62)
    ax.set_yticks([0.01, 0.1, 1])
    ax.set_yticklabels(["0.01", "0.1", "1"])
    ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_xticks(list(xpos.values()))
    ax.set_xticklabels(mothers)
    ax.tick_params(axis="y", which="major", labelsize=8, length=3, width=0.8,
                   color=INK, direction="out", pad=2.5)
    ax.tick_params(axis="x", length=0, labelsize=8, pad=5, colors=INK)

    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.8)
        ax.spines[side].set_color(INK)

    handles = [Patch(facecolor=SUB_COLORS.get(s, "#888"), edgecolor=INK,
                     linewidth=0.5, label=s) for s in subs]
    leg = ax.legend(handles=handles, title="Group", loc="upper left",
                    bbox_to_anchor=(0.785, 0.995), frameon=False, fontsize=7.5,
                    title_fontsize=8, handlelength=1.0, handleheight=0.9,
                    handletextpad=0.5, labelspacing=0.35, borderpad=0.2)
    leg._legend_box.align = "left"

    fig.subplots_adjust(left=0.115, right=0.975, bottom=0.075, top=0.985)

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
