# -*- coding: utf-8 -*-
"""分组森林图（Grouped forest plot）离线出图

复现平台卡片版式：
    首列分组 ID、第二列物质 ID、第三列效应量 β、第四列下限、第五列上限、第六列 P/Q 值；
    同一物质的各分组在同一行内上下错位叠加（黑 A / 红 B / 橙 C），
    斑马纹背景按物质交替，x=0 竖向虚线为无效线，右侧按 p 值标星号。

输出：output/分组森林图/分组森林图.{png,pdf,svg,tif}（300dpi）
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

DATA_FILE = Path(__file__).resolve().parents[1] / "data/prediction_model/分组森林图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/分组森林图")

COLORS = ["#4D4D4D", "#C00000", "#F5A623"]   # A / B / C
BAND = "#F2F2F2"
FS_LABEL = 9
FS_TICK = 9
OFFSET = 0.22                                  # 同组内三系列的纵向错位

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def stars(p: float) -> str:
    if not np.isfinite(p):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return ""


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    df.columns = ["group", "variable", "beta", "low", "high", "p"]
    df = df.dropna(subset=["group", "variable", "beta", "low", "high"])
    groups = list(dict.fromkeys(df["group"]))
    variables = list(dict.fromkeys(df["variable"]))
    print(f"分组 {groups}；物质 {len(variables)} 个；记录 {len(df)} 条")

    span = float(df["high"].max() - df["low"].min())
    xlo = float(df["low"].min() - 0.15 * span)
    xhi = float(df["high"].max() + 0.15 * span)

    fig, ax = plt.subplots(figsize=(8.6, 6.2), facecolor="white")
    ax.set_axisbelow(True)

    for i, var in enumerate(variables):
        if i % 2 == 1:
            ax.axhspan(i - 0.5, i + 0.5, color=BAND, zorder=0)
        sub = df[df["variable"] == var]
        for k, (_, row) in enumerate(sub.iterrows()):
            gi = groups.index(row.group)
            # invert_yaxis 后数据 y 越小越靠上：A 取 -0.22、B 取 0、C 取 +0.22
            yoff = gi * OFFSET - (len(groups) - 1) / 2 * OFFSET
            y = i + yoff
            col = COLORS[gi % len(COLORS)]
            ax.errorbar(row.beta, y,
                        xerr=[[row.beta - row.low], [row.high - row.beta]],
                        fmt="o", color=col, ecolor=col, markersize=4.6,
                        elinewidth=1.2, capsize=2.6, capthick=1.0, zorder=3)
            st = stars(row.p)
            if st:
                ax.text(row.high + 0.012 * span, y, st, fontsize=8,
                        color=col, va="center", ha="left", zorder=4)

    ax.axvline(0, color="black", linestyle=(0, (4, 3)), linewidth=1.0, zorder=2)

    ax.set_xlim(xlo, xhi)
    ax.set_ylim(-0.9, len(variables) - 0.1)
    ax.invert_yaxis()          # gene1 在最上，与平台卡片一致
    ax.set_yticks(range(len(variables)))
    ax.set_yticklabels(variables, fontsize=FS_LABEL)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=8))
    ax.tick_params(axis="x", labelsize=FS_TICK, length=3, width=0.8, colors="#222222")
    ax.tick_params(axis="y", length=0, pad=6, colors="#222222")
    ax.set_xlabel("")
    ax.set_ylabel("")

    handles = [Line2D([0], [0], marker="o", color="none",
                      markerfacecolor=COLORS[k], markeredgecolor=COLORS[k],
                      markersize=7, label=g) for k, g in enumerate(groups)]
    ax.legend(handles=handles, title="", frameon=False, fontsize=9,
              loc="center left", bbox_to_anchor=(1.01, 0.5), handletextpad=0.6)

    for sp in ax.spines.values():
        sp.set_linewidth(0.9)
        sp.set_color("#333333")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)

    fig.subplots_adjust(left=0.12, right=0.84, bottom=0.10, top=0.98)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = "分组森林图"
    png = OUT_DIR / f"{stem}.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.svg", facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / f"{stem}.tif", dpi=(300, 300), compression="tiff_lzw")

    print(f"xlim [{xlo:.3f}, {xhi:.3f}]；显著记录 {sum(stars(p) != '' for p in df.p)}/{len(df)}")
    print(f"[ok] 输出目录: {OUT_DIR}")
    for f in sorted(OUT_DIR.iterdir()):
        print(f"  {f.name}  {os.path.getsize(f) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
