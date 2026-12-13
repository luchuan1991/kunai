# -*- coding: utf-8 -*-
"""分组误差图（Grouped error bar plot with custom zones）

复现平台卡片：首列物质 ID、第二列分组 ID、第三列效应量、第四/五列置信上下限。
按效应量升序排列，y 轴向下增大，三个自定义水平分区用虚线分隔并标注区域名。

输出：output/分组误差图/分组误差图.{png,pdf,svg,tif}（300dpi）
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
from matplotlib.transforms import blended_transform_factory

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/bar/分组误差图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/分组误差图")

COLORS = {"A": "#4A86C8", "B": "#FFA000", "C": "#2EAA5B"}
ZONES = [
    {"lo": 150, "hi": 340, "label": "区域1", "color": "#DCE6F1", "side": "left"},
    {"lo": 115, "hi": 150, "label": "区域2", "color": "#FFF2CC", "side": "right"},
    {"lo": 70, "hi": 115, "label": "区域3", "color": "#FFF2CC", "side": "right"},
]
FS_LABEL = 8

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    df.columns = ["name", "group", "value", "low", "high"]
    df = df.dropna(subset=["name", "group", "value", "low", "high"])
    groups = list(dict.fromkeys(df["group"]))   # 图例顺序按原表出现次序，不随排序改变
    df = df.sort_values("value", kind="stable").reset_index(drop=True)
    print(f"记录 {len(df)} 条；分组 {groups}；效应量 {df.value.min():.2f}~{df.value.max():.2f}")

    fig, ax = plt.subplots(figsize=(9.6, 5.6), facecolor="white")
    ax.set_axisbelow(True)

    for z in ZONES:
        ax.axhspan(z["lo"], z["hi"], facecolor=z["color"], zorder=0)
        for y in (z["lo"], z["hi"]):
            ax.axhline(y, color="#9A9A9A", linestyle=(0, (3, 3)), linewidth=0.8, zorder=1)
        xpos = 0.02 if z["side"] == "left" else 0.97
        ha = "left" if z["side"] == "left" else "right"
        # x 用轴比例（0~1）、y 用数据坐标；get_xaxis_transform 的 y 也是轴比例，
        # 会把 y=245 放到画布外，必须用 blended_transform_factory
        zoneTrans = blended_transform_factory(ax.transAxes, ax.transData)
        ax.text(xpos, (z["lo"] + z["hi"]) / 2, z["label"],
                transform=zoneTrans, ha=ha, va="center",
                fontsize=10, color="#A6A6A6", zorder=2,
                fontfamily="Microsoft YaHei")   # Arial 没有中文字形，单独指定

    xs = np.arange(len(df))
    for gi, g in enumerate(groups):
        sub = df[df["group"] == g]
        idx = sub.index.to_numpy()
        ax.errorbar(idx, sub.value.to_numpy(float),
                    yerr=[sub.value.to_numpy(float) - sub.low.to_numpy(float),
                          sub.high.to_numpy(float) - sub.value.to_numpy(float)],
                    fmt="o", color=COLORS.get(g, "#777777"), ecolor="#9A9A9A",
                    markersize=4.2, elinewidth=0.9, capsize=2.2, capthick=0.8,
                    linestyle="none", zorder=3)

    ax.set_xlim(-1.2, len(df) - 0.2)
    ymax = float(max(df.high.max(), max(z["hi"] for z in ZONES))) + 45
    ax.set_ylim(ymax, -20)
    ax.set_xticks(xs)
    ax.set_xticklabels(df.name, rotation=90, ha="center", va="top", fontsize=FS_LABEL)
    ax.tick_params(axis="y", labelsize=8, length=3, width=0.8, colors="#333333")
    ax.tick_params(axis="x", length=3, width=0.8, colors="#333333", pad=3)

    handles = [Line2D([0], [0], marker="o", color="none",
                      markerfacecolor=COLORS.get(g, "#777777"),
                      markeredgecolor=COLORS.get(g, "#777777"),
                      markersize=7, label=g) for g in groups]
    ax.legend(handles=handles, frameon=False, fontsize=9,
              loc="center left", bbox_to_anchor=(1.01, 0.5), handletextpad=0.5)

    for sp in ax.spines.values():
        sp.set_linewidth(0.9)
        sp.set_color("#333333")
    ax.grid(False)

    fig.subplots_adjust(left=0.09, right=0.86, bottom=0.20, top=0.97)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = "分组误差图"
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

    print(f"ylim 倒序 [{ymax:.0f}, -20]；分区 {[(z['lo'], z['hi'], z['label']) for z in ZONES]}")
    print(f"[ok] 输出目录: {OUT_DIR}")
    for f in sorted(OUT_DIR.iterdir()):
        print(f"  {f.name}  {os.path.getsize(f) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
