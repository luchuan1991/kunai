# -*- coding: utf-8 -*-
"""多组比较差异箱线图（Grouped boxplot with pairwise significance）

复现平台卡片：首列为组别（High/Med/Low/Ex-Low），其余每列为一个大分组（Gene1/2/3），
显示在 X 轴；每个大分组内按组别画箱线图（含抖动散点可选），上方括号为该大分组内
所有组别两两差异检验（t-test 或 Wilcoxon）的显著性星号。

星号口径（按卡片）：**** p<0.001；*** p<0.005；** p<0.01；* p<0.05；ns p>=0.05

输出：output/多组比较差异箱线图/多组比较差异箱线图.{png,pdf,svg,tif} + 差异检验结果.{xlsx,csv}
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

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/多组比较差异箱线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/多组比较差异箱线图")

METHOD = "t_test"       # t_test / wilcoxon
SHOW_POINTS = True      # 叠加抖动散点
BOX_COLORS = ["#D99B4A", "#B44DBB", "#5C82D6", "#EFAFB8"]
BAND_COLORS = ["#DCEBF7", "#F7DCEF", "#E8F2DA"]
FS = 9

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


def test(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if len(a) < 3 or len(b) < 3:
        return float("nan"), float("nan")
    if METHOD == "wilcoxon":
        try:
            s, p = stats.mannwhitneyu(a, b, alternative="two-sided")
        except ValueError:
            s, p = float("nan"), float("nan")
    else:
        s, p = stats.ttest_ind(a, b, equal_var=True)
    return float(s), float(p)


def jitter(seed: int, n: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.uniform(-0.045, 0.045, n)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol = df.columns[0]
    groups = list(dict.fromkeys(df[gcol]))
    genes = list(df.columns[1:])
    print(f"组别 {groups}；大分组 {genes}；方法 {METHOD}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    fig, ax = plt.subplots(figsize=(10.4, 6.6), facecolor="white")

    # 每个基因内箱线图的位置：基因中心在 x=0,1,2，组内四个箱子偏移 ±0.3/±0.1
    ngrp = len(groups)
    offsets = (np.arange(ngrp) - (ngrp - 1) / 2) * 0.20
    width = 0.17

    data = {}      # (gene, group) -> ndarray
    for gi, gene in enumerate(genes):
        for ri, g in enumerate(groups):
            vals = pd.to_numeric(df[df[gcol] == g][gene], errors="coerce").dropna().to_numpy(float)
            data[(gene, g)] = vals

    global_max = max(v.max() for v in data.values() if len(v))
    global_min = min(v.min() for v in data.values() if len(v))

    # 分面背景带
    for gi, gene in enumerate(genes):
        ax.axvspan(gi - 0.5, gi + 0.5, color=BAND_COLORS[gi % len(BAND_COLORS)],
                   alpha=0.75, zorder=0)

    # 箱线图 + 抖动散点
    for gi, gene in enumerate(genes):
        for ri, g in enumerate(groups):
            vals = data[(gene, g)]
            pos = gi + offsets[ri]
            bp = ax.boxplot(vals, positions=[pos], widths=width, patch_artist=True,
                            showfliers=False, manage_ticks=False,
                            medianprops=dict(color="#333333", linewidth=1.3),
                            whiskerprops=dict(color="#333333", linewidth=1.0),
                            capprops=dict(color="#333333", linewidth=1.0),
                            boxprops=dict(edgecolor="#333333", linewidth=1.0),
                            zorder=3)
            bp["boxes"][0].set_facecolor(BOX_COLORS[ri % len(BOX_COLORS)])
            if SHOW_POINTS:
                ax.scatter(pos + jitter(gi * 100 + ri, len(vals)), vals,
                           s=5, color="#333333", alpha=0.45, linewidths=0, zorder=4)

    # 两两比较括号（每个基因内 6 条），全局统一高度，逐层升高
    span = global_max - global_min
    step = span * 0.032
    bracket_start = global_max + span * 0.055
    pair_list = list(combinations(range(ngrp), 2))
    for gi, gene in enumerate(genes):
        for k, (a, b) in enumerate(pair_list):
            ga, gb = groups[a], groups[b]
            stat, p = test(data[(gene, ga)], data[(gene, gb)])
            records.append({"gene": gene, "group1": ga, "group2": gb,
                            "method": METHOD, "statistic": stat, "p": p,
                            "significance": stars(p)})
            x1, x2 = gi + offsets[a], gi + offsets[b]
            h = bracket_start + k * step
            tick = span * 0.006
            ax.plot([x1, x1, x2, x2], [h - tick, h, h, h - tick],
                    color="#555555", linewidth=0.8, zorder=5)
            ax.text((x1 + x2) / 2, h + tick * 0.6, stars(p),
                    ha="center", va="bottom", fontsize=7, color="#222222", zorder=6)

    ax.set_xticks(range(len(genes)))
    ax.set_xticklabels(genes, fontsize=FS)
    ax.set_xlabel("x", fontsize=FS + 1)
    ax.set_ylabel("", fontsize=FS + 1)
    ymax = bracket_start + (len(pair_list) - 1) * step + span * 0.06
    ax.set_ylim(global_min - span * 0.04, ymax)
    ax.tick_params(axis="y", labelsize=FS)
    ax.yaxis.grid(True, color="#FFFFFF", linewidth=0.8, zorder=1)
    for sp in ax.spines.values():
        sp.set_linewidth(0.9); sp.set_color("#888888")
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)

    from matplotlib.patches import Patch
    handles = [Patch(facecolor=BOX_COLORS[i % len(BOX_COLORS)], edgecolor="#333333", label=g)
               for i, g in enumerate(groups)]
    ax.legend(handles=handles, frameon=False, fontsize=FS, loc="upper left",
              bbox_to_anchor=(1.01, 1.0))
    fig.subplots_adjust(left=0.08, right=0.80, bottom=0.12, top=0.95)

    png = OUT_DIR / "多组比较差异箱线图.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / "多组比较差异箱线图.pdf", facecolor="white")
    fig.savefig(OUT_DIR / "多组比较差异箱线图.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / "多组比较差异箱线图.tif", dpi=(300, 300), compression="tiff_lzw")

    res = pd.DataFrame(records)
    res.to_csv(OUT_DIR / "差异检验结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "差异检验结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="差异检验", index=False)
    print(res.to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
