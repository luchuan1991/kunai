# -*- coding: utf-8 -*-
"""分组环状箱线图（circular group boxplot）

复现平台「统计学分析 - 分组环状箱线图」卡片。

数据结构（三级分组）：
    第一列 Class     —— 最外圈分组（A/B，各占半圆，外环两种底色）
    第二列 Condition —— 扇形分区（High/Med/Low/Ex-Low，四色循环）
    第三列起 S1/S2/S3 —— 每个扇形内的三组箱线图

极坐标布局（由截图像素反解）：
    8 个扇区各 45°，中心角 22.5° + 45°k；
    每个扇区三等分，S2 在中心 −11.25°、S1 居中、S3 在中心 +11.25°；
    半径 = 数值（约 value/23，0 在圆心，1 在外缘），箱体径向跨 Q1–Q3，
    须到 min/max，中位数为白点；扇区外缘标 *** 。

输出：output/分组环状箱线图/分组环状箱线图.{png,pdf,svg,tif}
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
from matplotlib.patches import Patch

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/box_violin/分组环状箱线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/分组环状箱线图")
STEM = "分组环状箱线图"

SECTOR_FILL = {
    "High": "#FBFFDE",
    "Med": "#ECFEEA",
    "Low": "#DCEBFF",
    "Ex-Low": "#F2E3D5",
}
SECTOR_EDGE = {
    "High": "#F0D996",
    "Med": "#B9E2D0",
    "Low": "#A8C8F0",
    "Ex-Low": "#D8B48C",
}
CLASS_RING = {"A": "#F0D996", "B": "#B9E2D0"}
BOX_STYLE = {
    "S1": {"face": "#FDA993", "edge": "#E64B35"},
    "S2": {"face": "#52D2F1", "edge": "#7A5AA8"},
    "S3": {"face": "#3384C3", "edge": "#1F5C87"},
}
SLOT_OFFSET = {"S2": -11.25, "S1": 0.0, "S3": 11.25}
SLOT_W = 9.6          # 箱体角宽（度）
R_MAX = 0.96          # 数据最大值对应的半径
V_SCALE = 23.0        # 半径换算分母

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "DejaVu Serif"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "path",
})


def five_num(x: np.ndarray):
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    return x.min(), q1, med, q3, x.max()


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    cls_col, cond_col = df.columns[0], df.columns[1]
    boxes = list(df.columns[2:])
    classes = list(dict.fromkeys(df[cls_col]))
    conds = list(dict.fromkeys(df[cond_col]))
    print(f"{len(df)} 行：Class {classes} × Condition {conds}，箱线组 {boxes}")
    print(df.groupby([cls_col, cond_col])[boxes].size().to_string())

    # 扇区顺序：Class 主序，Condition 次序（与截图角度顺序一致）
    sectors = [(c, q) for c in classes for q in conds]
    n_sec = len(sectors)
    sec_w = 360.0 / n_sec

    fig = plt.figure(figsize=(5.9, 5.9), facecolor="white")
    ax = fig.add_subplot(111, projection="polar")
    ax.set_facecolor("white")
    ax.set_theta_zero_location("E")
    ax.set_theta_direction(1)

    for k, (c, q) in enumerate(sectors):
        c0 = k * sec_w
        ctr = c0 + sec_w / 2
        sub = df[(df[cls_col] == c) & (df[cond_col] == q)]

        # 扇区底
        ax.bar(np.radians(c0), 1.0, width=np.radians(sec_w - 0.55), bottom=0,
               color=SECTOR_FILL.get(q, "#EEEEEE"), edgecolor="white",
               linewidth=0.8, zorder=1, align="edge")

        # 箱线
        for b in boxes:
            v = sub[b].to_numpy(float)
            lo, q1, med, q3, hi = five_num(v)
            th = np.radians(ctr + SLOT_OFFSET.get(b, 0.0))
            half = np.radians(SLOT_W / 2)
            st = BOX_STYLE.get(b, {"face": "#999999", "edge": "#555555"})

            ax.fill_between([th - half, th + half],
                            [q1 / V_SCALE] * 2, [q3 / V_SCALE] * 2,
                            color=st["face"], edgecolor=st["edge"],
                            linewidth=0.9, zorder=4)
            ax.plot([th, th], [lo / V_SCALE, q1 / V_SCALE], color=st["edge"],
                    linewidth=0.9, zorder=4, solid_capstyle="butt")
            ax.plot([th, th], [q3 / V_SCALE, hi / V_SCALE], color=st["edge"],
                    linewidth=0.9, zorder=4, solid_capstyle="butt")
            for rv in (lo, hi):
                ax.plot([th - half * 0.45, th + half * 0.45],
                        [rv / V_SCALE] * 2, color=st["edge"],
                        linewidth=0.9, zorder=4)
            ax.plot([th], [med / V_SCALE], marker="o", markersize=2.4,
                    markerfacecolor="white", markeredgecolor=st["edge"],
                    markeredgewidth=0.6, zorder=5)

        # 扇区外缘星号
        ax.text(np.radians(ctr), 0.975, "***", ha="center", va="center",
                fontsize=6.8, color="#1A1A1A", zorder=6)

    # 外环（Class，各占半圆）
    for c in classes:
        idx = [i for i, s in enumerate(sectors) if s[0] == c]
        a0 = idx[0] * sec_w
        a1 = (idx[-1] + 1) * sec_w
        ax.fill_between(np.radians(np.linspace(a0, a1, 120)), 1.015, 1.075,
                        color=CLASS_RING.get(c, "#DDDDDD"), edgecolor="white",
                        linewidth=0.0, zorder=3)

    # 半径参考虚线圆
    for rr in (0.25, 0.5, 0.75):
        th = np.linspace(0, 2 * np.pi, 360)
        ax.plot(th, [rr] * 360, color="#BBBBBB", linewidth=0.7,
                linestyle=(0, (4, 3)), zorder=2)

    ax.set_ylim(0, 1.09)
    ax.set_yticks([])
    ax.set_xticks(np.radians([0, 45, 90, 135, 180, 225, 270, 315]))
    ax.set_xticklabels([])
    ax.grid(False)
    ax.spines["polar"].set_visible(False)

    # 图例
    box_handles = [Patch(facecolor=BOX_STYLE[b]["face"], edgecolor=BOX_STYLE[b]["edge"],
                         linewidth=0.8, label=b) for b in boxes]
    leg1 = ax.legend(handles=box_handles, title="Box", loc="upper left",
                     bbox_to_anchor=(0.735, 1.015), frameon=False, fontsize=6,
                     title_fontsize=6.5, handlelength=0.8, handleheight=0.8,
                     labelspacing=0.25, borderpad=0.1, handletextpad=0.4)
    leg1._legend_box.align = "left"
    ax.add_artist(leg1)

    cond_handles = [Patch(facecolor=SECTOR_FILL[q], edgecolor=SECTOR_EDGE.get(q, "#CCCCCC"),
                          linewidth=0.6, label=q) for q in conds]
    leg2 = ax.legend(handles=cond_handles, title="Condition", loc="lower left",
                     bbox_to_anchor=(-0.02, -0.075), frameon=False, fontsize=6,
                     title_fontsize=6.5, handlelength=0.8, handleheight=0.8,
                     labelspacing=0.25, borderpad=0.1, handletextpad=0.4,
                     ncol=2, columnspacing=0.6)
    leg2._legend_box.align = "left"

    fig.subplots_adjust(left=0.13, right=0.87, bottom=0.13, top=0.93)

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
