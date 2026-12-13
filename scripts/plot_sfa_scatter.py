# -*- coding: utf-8 -*-
"""随机前沿分析 SFA —— 图一（sdi × asr 年份渐变散点）

复现平台「统计学分析 - 随机前沿分析SFA」卡片图一。

数据：location_name / year / sdi / asr，178 国 × 30 年（1990–2019）。
绘图：x = sdi（0–1），y = asr（0–15），点按年份着色，右侧竖直色条标注
      1990.00 / 2004.50 / 2019.00 三个刻度。

输出：output/随机前沿分析SFA/随机前沿分析SFA_图一.{png,pdf,svg,tif}
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.ticker import FuncFormatter

DATA_FILE = Path(__file__).resolve().parents[1] / "data/regression/随机前沿分析SFA.xlsx"
OUT_DIR = Path(r"D:/kunai/output/随机前沿分析SFA")

# 色条自截图反解（1990 深紫 → 2004.5 品红 → 2019 橙）
CMAP = LinearSegmentedColormap.from_list("sfa", [
    "#710956", "#8E076B", "#9D0676", "#AC0480", "#BB1481",
    "#C73279", "#D34F71", "#E06E68", "#EC8B60", "#F8A958",
])

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "path",
})


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    df.columns = ["country", "year", "sdi", "asr"]
    df = df.dropna(subset=["sdi", "asr", "year"])
    y0, y1 = int(df.year.min()), int(df.year.max())
    print(f"{len(df)} 个观测：{df.country.nunique()} 个国家 × {df.year.nunique()} 年"
          f"（{y0}–{y1}）")
    print(f"sdi {df.sdi.min():.3f}–{df.sdi.max():.3f}；"
          f"asr {df.asr.min():.3f}–{df.asr.max():.3f}")

    fig, ax = plt.subplots(figsize=(5.8, 4.0), facecolor="white")
    ax.set_facecolor("white")

    norm = Normalize(vmin=y0, vmax=y1)
    ax.scatter(df.sdi, df.asr, c=df.year, cmap=CMAP, norm=norm,
               s=10, marker="o", linewidths=0, zorder=2)

    ax.set_xlim(0, 1)
    ax.set_ylim(0, 15)
    ax.set_xticks(np.arange(0, 1.01, 0.2))
    ax.set_yticks(np.arange(0, 16, 3))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.tick_params(axis="both", labelsize=7.5, length=2.5, width=0.7,
                   color="#333333", direction="out", pad=2)

    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.8)
        ax.spines[side].set_color("#333333")

    cax = ax.inset_axes([0.938, 0.525, 0.028, 0.395])
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=CMAP), cax=cax)
    mid = (y0 + y1) / 2
    cb.set_ticks([y0, mid, y1])
    cb.set_ticklabels([f"{y0:.2f}", f"{mid:.2f}", f"{y1:.2f}"])
    cb.ax.tick_params(labelsize=7, length=0, pad=3)
    cb.outline.set_linewidth(0.6)
    cb.outline.set_edgecolor("#333333")

    fig.subplots_adjust(left=0.075, right=0.885, bottom=0.095, top=0.985)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = "随机前沿分析SFA_图一"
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

    print("\n输出目录:", OUT_DIR)
    for f in sorted(OUT_DIR.iterdir()):
        print(f"  {f.name}  {os.path.getsize(f) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
