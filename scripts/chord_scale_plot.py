#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分组刻度弦图（带刻度轴的弦图）平台卡片复现

结构（自外向内）：
  扇区标签（径向）→ 刻度数字 + 长短刻度线 → 彩色扇区环 → 白色间隙 → 弦（ribbon）
弦按 node1（AG）颜色填充，alpha 0.75；宽度 ∝ |value|。

几何参数按截图像素标定：圆心 (574.5, 453.5)，扇区环 207–221，弦外径 202，
刻度短线 221→226、长线 221→232，数字 240，标签 262。

用法：
  python chord_scale_plot.py
"""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Polygon, Wedge

# 扇区配色（逐扇区采样自截图）
COLORS = {
    "AG1": "#2AAA3A", "AG2": "#04F733", "AG3": "#FC1C1B", "AG4": "#63569C",
    "AG5": "#6A4242", "AG6": "#4A893E", "AG7": "#C8A85E", "AG8": "#B7D3B1",
    "BG1": "#E19371", "BG2": "#EE7C78", "BG3": "#90041D", "BG4": "#BE6A15",
    "BG5": "#650E32",
}

R_OUT, R_IN = 221.0, 207.0     # 扇区环内外径
R_RIB = 202.0                  # 弦外径
T_MIN, T_MAX = 226.0, 232.0    # 刻度短线/长线外端
R_NUM, R_LAB = 240.0, 262.0    # 数字 / 标签半径
GAP = 1.4                      # 扇区间隙（度）
START = 90.0                   # 起始角，顺时针
S = 0.0118                     # inch / px
RIBBON_ALPHA = 0.75


def pt(r, deg):
    a = math.radians(deg)
    return (r * math.cos(a), r * math.sin(a))


def ribbon_path(a1, a2, b1, b2, r, n=90):
    """标准 chord 弦：两端弧 + 两条过圆心的二次贝塞尔（同侧对同侧配对）。"""
    t1 = np.linspace(a1, a2, n)
    t2 = np.linspace(b1, b2, n)
    p1 = np.stack([r * np.cos(np.radians(t1)), r * np.sin(np.radians(t1))], 1)
    p2 = np.stack([r * np.cos(np.radians(t2)), r * np.sin(np.radians(t2))], 1)
    s = np.linspace(0, 1, 90)[:, None]
    bez1 = (1 - s) ** 2 * p1[-1] + s ** 2 * p2[-1]
    bez2 = (1 - s) ** 2 * p2[0] + s ** 2 * p1[0]
    return np.vstack([p1, bez1, p2[::-1], bez2])


def draw(data: Path, out_base: Path):
    df = pd.read_excel(data)
    ags = [n for n in df["node1"].unique()]
    bgs = [n for n in df["node2"].unique()]
    nodes = ags + bgs
    val = {(a, b): v for a, b, v in df.itertuples(index=False)}

    tot = {}
    for n in nodes:
        if n in ags:
            tot[n] = sum(abs(val[(n, b)]) for b in bgs)
        else:
            tot[n] = sum(abs(val[(a, n)]) for a in ags)
    total = sum(tot.values())                       # = 2*Σ|v|
    scale = (360 - GAP * len(nodes)) / total

    # 每个节点的角区间与子弧
    arcs, sub = {}, {}
    cur = START
    for n in nodes:
        s0 = cur - GAP
        s1 = s0 - tot[n] * scale
        arcs[n] = (s1, s0)                          # (end, start)，顺时针
        cur = s1
        keys = bgs if n in ags else ags
        pos = s0
        for k in keys:
            w = abs(val[(n, k) if n in ags else (k, n)]) * scale
            sub[(n, k)] = (pos - w, pos)
            pos -= w

    fig = plt.figure(figsize=(620 * S, 620 * S), dpi=300, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-310, 310)
    ax.set_ylim(-310, 310)
    ax.set_aspect("equal")
    ax.axis("off")

    # ---------- 弦 ----------
    for a in ags:
        for b in bgs:
            a1, a2 = sub[(a, b)]
            b1, b2 = sub[(b, a)]
            pts = ribbon_path(a1, a2, b1, b2, R_RIB)
            ax.add_patch(Polygon(pts, closed=True, facecolor=COLORS[a],
                                 alpha=RIBBON_ALPHA, edgecolor="white",
                                 linewidth=0.25, zorder=2))

    # ---------- 扇区环 ----------
    for n in nodes:
        s1, s0 = arcs[n]
        ax.add_patch(Wedge((0, 0), R_OUT, s1, s0, width=R_OUT - R_IN,
                           facecolor=COLORS[n], edgecolor="none", zorder=4))

    # ---------- 刻度 + 数字 ----------
    for n in nodes:
        s1, s0 = arcs[n]
        tv = tot[n]
        v = 0.0
        while v <= tv + 1e-9:
            ang = s0 - v * scale
            major = abs(v - round(v / 2) * 2) < 1e-6
            r2 = T_MAX if major else T_MIN
            x1, y1 = pt(R_OUT, ang)
            x2, y2 = pt(r2, ang)
            ax.plot([x1, x2], [y1, y2], color="#333333",
                    lw=0.45 if major else 0.35, solid_capstyle="butt", zorder=5)
            if major:
                x, y = pt(R_NUM, ang)
                a_n = ang % 360
                rot = a_n if (a_n <= 90 or a_n >= 270) else a_n - 180
                ax.text(x, y, f"{v:g}", rotation=rot, rotation_mode="anchor",
                        ha="center", va="center", fontsize=5.0,
                        color="#333333", family="Arial", zorder=6)
            v += 0.5

    # ---------- 扇区标签 ----------
    for n in nodes:
        s1, s0 = arcs[n]
        mid = (s0 + s1) / 2
        x, y = pt(R_LAB, mid)
        m_n = mid % 360
        up = (m_n <= 90 or m_n >= 270)
        rot = m_n if up else m_n - 180
        ha = "left" if up else "right"
        ax.text(x, y, n, rotation=rot, rotation_mode="anchor", ha=ha, va="center",
                fontsize=7.6, fontweight="bold", color="black", family="Arial",
                zorder=6)

    out_base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(out_base.with_suffix(".pdf"), facecolor="white")
    fig.savefig(out_base.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    Image.open(out_base.with_suffix(".png")).convert("RGB").save(
        out_base.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")


def main():
    draw(Path("data/charts/flow/分组刻度弦图.xlsx"),
         Path("figures/分组刻度弦图_平台复现/分组刻度弦图"))
    print("saved -> figures/分组刻度弦图_平台复现/")


if __name__ == "__main__":
    main()
