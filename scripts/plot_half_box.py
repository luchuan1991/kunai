# -*- coding: utf-8 -*-
"""半边箱线图（half boxplot + jitter points）

复现平台卡片「半边箱线图」：
  第 1 列 = 大分类（分面，顶部彩色条 + 浅色底板）
  第 2 列 = 每个分面内的颜色分组（箱体颜色）
  第 3 列 = 数值

每个分组：箱体画在左侧（Q1–Q3 + 中位线），须线沿箱体右缘竖线上延/下延到 1.5×IQR
范围内的极值并带短帽，散点抖动排在须线右侧——箱与点各占一半，互不遮挡。

检验
  分面内两两比较（默认 Welch t 检验，可切 Wilcoxon 秩和），星号标在括号上方：
  *** p<0.001, ** p<0.01, * p<0.05, ns p≥0.05（未校正）

输出：output/半边箱线图/
  半边箱线图.{png,pdf,svg,tif}
  半边箱线图结果.xlsx（描述统计 / 两两检验）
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
from matplotlib.patches import Rectangle

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/box_violin/半边箱线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/半边箱线图")

METHOD = "t"                     # t（Welch）/ wilcox
GROUP_COLORS = ["#C89B6A", "#A6208E", "#6B7FD7", "#2E8B57", "#C0392B"]
PANEL_BG = ["#DCE8F7", "#F4DBF1", "#FBE7D2", "#E3F0DA"]
PANEL_STRIP = ["#9DB9E8", "#D9AED6", "#F0C08A", "#A9CE96"]
FS = 8

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def stars(p: float) -> str:
    if not np.isfinite(p):
        return "NA"
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    c1, c2, c3 = df.columns[:3]
    df[c1] = df[c1].astype(str).str.strip()
    df[c2] = df[c2].astype(str).str.strip()
    df[c3] = pd.to_numeric(df[c3], errors="coerce")
    facets = list(dict.fromkeys(df[c1]))
    groups = list(dict.fromkeys(df[c2]))
    print(f"分面 {facets}；分组 {groups}；n = {len(df)}")

    # ---------------- 统计
    desc, tests = [], []
    for fc in facets:
        sub = df[df[c1] == fc]
        for g in groups:
            v = sub.loc[sub[c2] == g, c3].dropna().to_numpy(float)
            desc.append({"分面": fc, "分组": g, "n": len(v),
                         "mean": round(float(v.mean()), 3),
                         "sd": round(float(v.std(ddof=1)), 3),
                         "median": round(float(np.median(v)), 3),
                         "q1": round(float(np.percentile(v, 25)), 3),
                         "q3": round(float(np.percentile(v, 75)), 3)})
        for a, b in combinations(groups, 2):
            x = sub.loc[sub[c2] == a, c3].dropna().to_numpy(float)
            y = sub.loc[sub[c2] == b, c3].dropna().to_numpy(float)
            if METHOD == "wilcox":
                s, p = stats.mannwhitneyu(x, y, alternative="two-sided")
            else:
                s, p = stats.ttest_ind(x, y, equal_var=False)
            tests.append({"分面": fc, "组1": a, "组2": b, "n1": len(x), "n2": len(y),
                          "statistic": round(float(s), 4), "p": float(p),
                          "significance": stars(p)})
    tests = pd.DataFrame(tests)
    print(tests.to_string(index=False))

    # ---------------- 绘图
    nf = len(facets)
    vmin = float(df[c3].min())
    vmax = float(df[c3].max())
    span = vmax - vmin
    y_lo = vmin - span * 0.04
    y_hi = vmax + span * 0.36                     # 给括号留空间

    fig, axes = plt.subplots(1, nf, figsize=(2.35 * nf + 0.9, 4.4), facecolor="white",
                             sharey=True)
    for k, fc in enumerate(facets):
        ax = axes[k]
        ax.set_facecolor(PANEL_BG[k % len(PANEL_BG)])
        sub = df[df[c1] == fc]
        for gi, g in enumerate(groups):
            v = sub.loc[sub[c2] == g, c3].dropna().to_numpy(float)
            color = GROUP_COLORS[gi % len(GROUP_COLORS)]
            q1, med, q3 = np.percentile(v, [25, 50, 75])
            iqr = q3 - q1
            lo = v[v >= q1 - 1.5 * iqr].min()
            hi = v[v <= q3 + 1.5 * iqr].max()
            x = gi
            box_l, box_r = x - 0.34, x - 0.04         # 箱体占左半
            # 箱体 + 中位线
            ax.add_patch(Rectangle((box_l, q1), box_r - box_l, q3 - q1,
                                   facecolor=color, edgecolor="#2B2B2B", lw=0.7,
                                   zorder=3))
            ax.plot([box_l, box_r], [med, med], color="#1A1A1A", lw=1.0, zorder=4)
            # 须线沿箱体右缘，带短帽
            for y0, y1 in ((q3, hi), (q1, lo)):
                ax.plot([box_r, box_r], [y0, y1], color="#2B2B2B", lw=0.7, zorder=3)
                ax.plot([box_r - 0.09, box_r + 0.09], [y1, y1], color="#2B2B2B",
                        lw=0.7, zorder=3)
            # 散点抖动在右半
            rng = np.random.default_rng(1000 + gi * 7 + k)
            jx = x + rng.uniform(0.04, 0.36, len(v))
            ax.scatter(jx, v, s=8, color=color, alpha=0.62, lw=0, zorder=2)

        # 括号：三层（按跨度排序，窄在下）
        rows = tests[tests["分面"] == fc]
        order = sorted(range(len(rows)),
                       key=lambda i: groups.index(rows.iloc[i]["组2"]) -
                       groups.index(rows.iloc[i]["组1"]))
        step = span * 0.080
        y0 = vmax + span * 0.045
        for j, idx in enumerate(order):
            r = rows.iloc[idx]
            x1, x2 = groups.index(r["组1"]), groups.index(r["组2"])
            h = y0 + j * step
            ax.plot([x1, x1, x2, x2], [h, h + step * 0.30, h + step * 0.30, h],
                    color="#2B2B2B", lw=0.7, zorder=5, clip_on=False)
            ax.text((x1 + x2) / 2, h + step * 0.42, r["significance"], ha="center",
                    va="bottom", fontsize=FS - 1.5, color="#1A1A1A", zorder=6)

        ax.set_xlim(-0.55, len(groups) - 0.45)
        ax.set_ylim(y_lo, y_hi)
        ax.set_xticks(range(len(groups)))
        ax.set_xticklabels(groups, fontsize=FS - 1.5, rotation=45, ha="right",
                           rotation_mode="anchor")
        ax.set_title(fc, fontsize=FS, pad=3, color="#1A1A1A",
                     bbox=dict(boxstyle="square,pad=0.30", fc=PANEL_STRIP[k % len(PANEL_STRIP)],
                               ec="none"))
        ax.grid(True, axis="y", color="white", lw=0.7, zorder=0)
        ax.set_axisbelow(True)
        for sp in ax.spines.values():
            sp.set_linewidth(0.7)
            sp.set_color("#7A7A7A")
        ax.tick_params(length=2, width=0.6, color="#4A4A4A", labelsize=FS - 1.5)
        if k == 0:
            ax.set_ylabel("Relative protein density", fontsize=FS, labelpad=5)
            ax.tick_params(axis="y", labelsize=FS - 1)

    fig.subplots_adjust(left=0.075, right=0.99, top=0.885, bottom=0.165, wspace=0.10)
    lab = ("Welch's t-test" if METHOD == "t" else "Mann-Whitney U test")
    fig.text(0.012, 0.075,
             "Each group: half box (Q1\u2013Q3, median) on the left, 1.5\u00d7IQR whisker "
             "along the box edge, jittered observations on the right.",
             fontsize=6.4, color="#404040", ha="left")
    fig.text(0.012, 0.032,
             f"Pairwise {lab} within each facet, unadjusted; "
             "*** p<0.001, ** p<0.01, * p<0.05, ns p\u22650.05.",
             fontsize=6.4, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "半边箱线图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "半边箱线图结果.xlsx", engine="openpyxl") as w:
        pd.DataFrame(desc).to_excel(w, sheet_name="描述统计", index=False)
        tests.to_excel(w, sheet_name="两两检验", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
