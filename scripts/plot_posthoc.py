# -*- coding: utf-8 -*-
"""事后检验三联图（Post-hoc: bar / box / violin）

复现平台卡片：宽数据（每列一个物质/组），先做全局检验（ANOVA 或 Kruskal-Wallis），
再做所有组别两两比较（ANOVA→t-test；KW→Mann-Whitney U），在图上用括号标显著。
三联动：左上柱状图（均值±SD）、右上箱线图（散点为异常值）、左下小提琴图。

输出：output/事后检验/事后检验.{png,pdf,svg,tif} + 事后检验结果.{xlsx,csv}
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/事后检验.xlsx"
OUT_DIR = Path(r"D:/kunai/output/事后检验")

METHOD = "kruskal"          # anova / kruskal
BAR_COLORS = ["#F2749C", "#8E24C7", "#E040FB", "#1E4FE0", "#26A69A", "#EF6C00"]
BOX_COLORS = ["#E91E63", "#7B1FA2", "#1565C0", "#2E7D32", "#00838F", "#C62828"]
VIOLIN_COLORS = ["#1976D2", "#FF8F00", "#26A69A", "#EC407A", "#7E57C2", "#43A047"]
FS = 8

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def stars(p: float) -> str:
    if not np.isfinite(p):
        return "ns"
    if p < 0.001:
        return "****"
    if p < 0.005:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def pairwise(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    if METHOD == "anova":
        return stats.ttest_ind(a, b, equal_var=True)
    return stats.mannwhitneyu(a, b, alternative="two-sided")


def draw_brackets(ax, groups, data, ymax_data, span, sig_only=True):
    """在图上画两两比较括号（只画显著的，逐层错开避免重叠）。"""
    pairs = []
    for i, j in combinations(range(len(groups)), 2):
        a, b = data[i], data[j]
        s, p = pairwise(a, b)
        if (not sig_only) or p < 0.05:
            pairs.append((i, j, p))
    if not pairs:
        return
    # 按跨度（j-i）降序：跨度大的放上层
    pairs.sort(key=lambda t: -(t[1] - t[0]))
    levels = {}
    step = span * 0.045
    base = ymax_data + span * 0.06
    for i, j, p in pairs:
        lv = levels.get((i, j), 0)
        # 找同层里与当前区间不重叠的层
        lv = 0
        while any(not (j < a or i > b) for (a, b), l in levels.items() if l == lv):
            lv += 1
        levels[(i, j)] = lv
        h = base + lv * step
        x1, x2 = i + 1, j + 1
        tick = span * 0.006
        ax.plot([x1, x1, x2, x2], [h - tick, h, h, h - tick],
                color="#555555", linewidth=0.7, zorder=6)
        ax.text((x1 + x2) / 2, h + tick, stars(p), ha="center", va="bottom",
                fontsize=6.5, color="#222222", zorder=7)


def main() -> None:
    df = pd.read_excel(DATA_FILE).dropna(axis=1, how="all")
    groups = list(df.columns)
    data = [df[c].dropna().to_numpy(float) for c in groups]
    print(f"组别 {groups}；方法 {METHOD}")

    # 全局检验
    if METHOD == "anova":
        global_stat, global_p = stats.f_oneway(*data)
        gname = "anova"
    else:
        global_stat, global_p = stats.kruskal(*data)
        gname = "kruskal"
    print(f"全局检验 {gname}: stat={global_stat:.4f} p={global_p:.4g}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(13.6, 9.0), facecolor="white")
    gs = fig.add_gridspec(2, 2, hspace=0.38, wspace=0.28,
                          left=0.07, right=0.98, top=0.94, bottom=0.08)
    ax_bar = fig.add_subplot(gs[0, 0])
    ax_box = fig.add_subplot(gs[0, 1])
    ax_vio = fig.add_subplot(gs[1, 0])

    ymax_data = max(v.max() for v in data)
    ymin_data = min(v.min() for v in data)
    span = ymax_data - ymin_data
    ymax = ymax_data + span * 0.55
    plabel = f"{gname} p={global_p:.2e}"

    # ---- 柱状图（均值 ± SD）----
    means = [v.mean() for v in data]
    sds = [v.std(ddof=1) for v in data]
    xs = np.arange(1, len(groups) + 1)
    ax_bar.bar(xs, means, width=0.62, yerr=sds, color=BAR_COLORS[:len(groups)],
               edgecolor="#333333", linewidth=0.6, capsize=3,
               error_kw={"elinewidth": 0.8, "ecolor": "#333333"}, zorder=3)
    ax_bar.set_title("Bar plot", fontsize=FS + 2, pad=6)
    ax_bar.text(0.02, 0.96, plabel, transform=ax_bar.transAxes, fontsize=FS - 0.5,
                color="#333333", va="top")
    ax_bar.set_xticks(xs); ax_bar.set_xticklabels(groups, fontsize=FS)
    ax_bar.set_ylim(0, ymax)
    ax_bar.tick_params(axis="y", labelsize=FS - 0.5)
    ax_bar.grid(False)
    draw_brackets(ax_bar, groups, data, ymax_data, span)

    # ---- 箱线图（散点为异常值）----
    bp = ax_box.boxplot(data, positions=xs, widths=0.55, patch_artist=True,
                        showfliers=False, manage_ticks=False,
                        medianprops=dict(color="#222222", linewidth=1.2),
                        whiskerprops=dict(color="#333333", linewidth=1),
                        capprops=dict(color="#333333", linewidth=1),
                        boxprops=dict(edgecolor="#333333", linewidth=0.9), zorder=3)
    for patch, c in zip(bp["boxes"], BOX_COLORS):
        patch.set_facecolor(c)
    # 异常值单独画点
    for i, v in enumerate(data):
        q1, q3 = np.percentile(v, [25, 75]); iqr = q3 - q1
        out = v[(v < q1 - 1.5 * iqr) | (v > q3 + 1.5 * iqr)]
        if len(out):
            ax_box.scatter(np.full(len(out), i + 1), out, s=8, color="#333333", zorder=5)
    ax_box.set_title("Box plot", fontsize=FS + 2, pad=6)
    ax_box.text(0.02, 0.96, plabel, transform=ax_box.transAxes, fontsize=FS - 0.5,
                color="#333333", va="top")
    ax_box.set_xticks(xs); ax_box.set_xticklabels(groups, fontsize=FS)
    ax_box.set_ylim(0, ymax)
    ax_box.tick_params(axis="y", labelsize=FS - 0.5)
    ax_box.grid(False)
    draw_brackets(ax_box, groups, data, ymax_data, span)

    # ---- 小提琴图 ----
    vp = ax_vio.violinplot(data, positions=xs, widths=0.62, showmeans=False,
                           showmedians=True, showextrema=False)
    for body, c in zip(vp["bodies"], VIOLIN_COLORS):
        body.set_facecolor(c); body.set_edgecolor("#333333")
        body.set_alpha(0.9)
    for key in ("cmedians",):
        if key in vp:
            vp[key].set_color("#222222"); vp[key].set_linewidth(1.4)
    ax_vio.set_title("Violin plot", fontsize=FS + 2, pad=6)
    ax_vio.text(0.02, 0.96, plabel, transform=ax_vio.transAxes, fontsize=FS - 0.5,
                color="#333333", va="top")
    ax_vio.set_xticks(xs); ax_vio.set_xticklabels(groups, fontsize=FS)
    ax_vio.set_ylim(0, ymax)
    ax_vio.tick_params(axis="y", labelsize=FS - 0.5)
    ax_vio.grid(False)
    draw_brackets(ax_vio, groups, data, ymax_data, span)

    for ax in (ax_bar, ax_box, ax_vio):
        for sp in ax.spines.values():
            sp.set_linewidth(0.8); sp.set_color("#888888")
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        ax.set_xlabel("")

    png = OUT_DIR / "事后检验.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / "事后检验.pdf", facecolor="white")
    fig.savefig(OUT_DIR / "事后检验.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / "事后检验.tif", dpi=(300, 300), compression="tiff_lzw")

    # 结果表
    records = []
    for i, j in combinations(range(len(groups)), 2):
        s, p = pairwise(data[i], data[j])
        records.append({"group1": groups[i], "group2": groups[j], "method": METHOD,
                        "statistic": s, "p": p, "significance": stars(p)})
    res = pd.DataFrame(records)
    res.to_csv(OUT_DIR / "事后检验结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "事后检验结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="两两比较", index=False)
        pd.DataFrame({"group": groups, "n": [len(v) for v in data],
                      "mean": [v.mean() for v in data], "sd": [v.std(ddof=1) for v in data],
                      "global_test": gname, "global_stat": global_stat,
                      "global_p": global_p}).to_excel(w, sheet_name="全局检验", index=False)
    print(res.to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
