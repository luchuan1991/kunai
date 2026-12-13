# -*- coding: utf-8 -*-
"""差异柱状图（指数比例 / 对数 Y 轴）

与普通差异柱状图统计口径相同（首列组别、其余列为指标；第一组 vs 其余组，
t-test 或 Wilcoxon），区别在纵轴为 log10 指数比例，适合数值跨度巨大的数据。

星号（卡片三档）：*** p<0.001；** p<0.01；* p<0.05；否则 ns

输出：output/差异柱状图（指数比例）/差异柱状图（指数比例）.{png,pdf,svg,tif}
      + 差异检验结果.{xlsx,csv}
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/差异柱状图（指数比例）.xlsx"
OUT_DIR = Path(r"D:/kunai/output/差异柱状图（指数比例）")

METHOD = "t_test"        # t_test / wilcoxon
ERROR_TYPE = "sd"        # sd / sem
COLORS = ["#E39B4B", "#8E24C7", "#4A6FE0", "#F0B8C6", "#66A182", "#C0504D"]
YLABEL = "Relative protein density"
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
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def test(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    if METHOD == "wilcoxon":
        s, p = stats.mannwhitneyu(a, b, alternative="two-sided")
    else:
        s, p = stats.ttest_ind(a, b, equal_var=True)
    return float(s), float(p)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol = df.columns[0]
    groups = list(dict.fromkeys(df[gcol]))
    vars_ = list(df.columns[1:])
    print(f"分组 {groups}；指标 {vars_}；方法 {METHOD}；误差 {ERROR_TYPE}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    fig, ax = plt.subplots(figsize=(10.4, 6.4), facecolor="white")
    x = np.arange(len(vars_))
    nbar = len(groups)
    width = 0.78 / nbar
    offsets = (np.arange(nbar) - (nbar - 1) / 2) * width

    means = np.zeros((nbar, len(vars_)))
    errs = np.zeros_like(means)
    for gi, g in enumerate(groups):
        sub = df[df[gcol] == g]
        for vi, v in enumerate(vars_):
            vals = pd.to_numeric(sub[v], errors="coerce").dropna().to_numpy(float)
            means[gi, vi] = vals.mean() if len(vals) else np.nan
            errs[gi, vi] = (vals.std(ddof=1) if ERROR_TYPE == "sd"
                            else vals.std(ddof=1) / np.sqrt(len(vals))) if len(vals) > 1 else 0.0

    # 对数轴：柱底从数据最小值下方一个数量级起
    all_vals = df[vars_].to_numpy(float).ravel()
    all_vals = all_vals[np.isfinite(all_vals)]
    data_min, data_max = all_vals.min(), all_vals.max()
    ymin = 10 ** (np.floor(np.log10(data_min)) - 0.4)
    ymax = 10 ** (np.ceil(np.log10(data_max)) + 0.9)   # 顶部留括号空间

    for gi, g in enumerate(groups):
        ax.bar(x + offsets[gi], means[gi], width, bottom=ymin,
               color=COLORS[gi % len(COLORS)], label=g,
               edgecolor="#555555", linewidth=0.6,
               yerr=errs[gi], capsize=3,
               error_kw={"elinewidth": 0.9, "ecolor": "#333333"}, zorder=3)
        # 叠加原始散点（对数轴上直接按原值定位）
        for vi, v in enumerate(vars_):
            vals = pd.to_numeric(df[df[gcol] == g][v], errors="coerce").dropna().to_numpy(float)
            jitter_x = (np.arange(len(vals)) - (len(vals) - 1) / 2) * width * 0.055
            ax.scatter(x[vi] + offsets[gi] + jitter_x, vals,
                       s=14, facecolors="white", edgecolors=COLORS[gi % len(COLORS)],
                       linewidths=0.9, zorder=4)

    # 括号：第一组 vs 其余组
    for vi, v in enumerate(vars_):
        for gi in range(1, nbar):
            a = pd.to_numeric(df[df[gcol] == groups[0]][v], errors="coerce").to_numpy(float)
            b = pd.to_numeric(df[df[gcol] == groups[gi]][v], errors="coerce").to_numpy(float)
            s, p = test(a, b)
            records.append({"variable": v, "group1": groups[0], "group2": groups[gi],
                            "method": METHOD, "statistic": s, "p": p,
                            "significance": stars(p)})
            x1, x2 = x[vi] + offsets[0], x[vi] + offsets[gi]
            h = ymax / (10 ** (0.55 + 0.16 * (gi - 1)))
            ax.plot([x1, x1, x2, x2], [h / 1.08, h, h, h / 1.08],
                    color="#444444", linewidth=0.8, zorder=5)
            ax.text((x1 + x2) / 2, h * 1.08, stars(p),
                    ha="center", va="bottom", fontsize=7.5, color="#333333", zorder=6)

    ax.set_yscale("log")
    ax.set_ylim(ymin, ymax)
    ax.set_xticks(x)
    ax.set_xticklabels(vars_, fontsize=FS)
    ax.set_ylabel(YLABEL, fontsize=FS + 1)
    ax.tick_params(axis="y", labelsize=FS)
    ax.yaxis.set_major_formatter(matplotlib.ticker.LogFormatterMathtext())
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_linewidth(0.9); sp.set_color("#333333")
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, fontsize=FS, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    fig.subplots_adjust(left=0.11, right=0.78, bottom=0.13, top=0.90)

    png = OUT_DIR / "差异柱状图（指数比例）.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / "差异柱状图（指数比例）.pdf", facecolor="white")
    fig.savefig(OUT_DIR / "差异柱状图（指数比例）.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / "差异柱状图（指数比例）.tif", dpi=(300, 300), compression="tiff_lzw")

    res = pd.DataFrame(records)
    res.to_csv(OUT_DIR / "差异检验结果.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "差异检验结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="差异检验", index=False)
    print(res.to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
