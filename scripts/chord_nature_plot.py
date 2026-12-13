#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""弦图（Nature 风格：外圈扇形 + 半透明弦）平台卡片复现

结构（截图像素标定，圆心取图心，R=259）：
  扇区环 237–259（厚 22），扇区间白隙 2.4°；弦从 237 处起，颜色=起点节点色，alpha 0.5；
  标签在 r≈274，沿切向旋转并翻正。

用法：
  python chord_nature_plot.py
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

# Highcharts 默认色板（平台"随机变色"前的基础色板）
PALETTE = [
    "#7CB5EC", "#434348", "#90ED7D", "#F7A35C", "#8085E9",
    "#F15C80", "#E4D354", "#2B908F", "#F45B5B", "#91E8E1", "#8D4654",
]

R_OUT, R_IN = 259.0, 237.0
R_LAB = 272.0
GAP = 2.4
START = 90.0
ALPHA = 0.5
S = 0.0102


def ribbon(a1, a2, b1, b2, r, n=90):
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
    df.columns = [str(c).strip().lower() for c in df.columns]
    df["value"] = pd.to_numeric(df["value"], errors="coerce").fillna(1)

    nodes, seen = [], set()
    for f, t in zip(df["from"], df["to"]):
        for k in (f, t):
            if k not in seen:
                seen.add(k)
                nodes.append(k)

    out_sum = df.groupby("from")["value"].sum()
    in_sum = df.groupby("to")["value"].sum()
    tot = {n: float(out_sum.get(n, 0) + in_sum.get(n, 0)) for n in nodes}
    total = sum(tot.values())
    scale = (360 - GAP * len(nodes)) / total

    # 每个节点：先出边后入边，均按节点顺序
    arcs, sub = {}, {}
    cur = START
    for n in nodes:
        s0 = cur + GAP
        s1 = s0 + tot[n] * scale
        arcs[n] = (s0, s1)
        cur = s1
        pos = s0
        for m in nodes:                       # 出边
            v = df[(df["from"] == n) & (df["to"] == m)]["value"].sum()
            if v > 0:
                sub[(n, m, "out")] = (pos, pos + v * scale)
                pos += v * scale
        for m in nodes:                       # 入边
            v = df[(df["from"] == m) & (df["to"] == n)]["value"].sum()
            if v > 0:
                sub[(n, m, "in")] = (pos, pos + v * scale)
                pos += v * scale

    colors = {n: PALETTE[i % len(PALETTE)] for i, n in enumerate(nodes)}

    fig = plt.figure(figsize=(600 * S, 600 * S), dpi=300, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-300, 300)
    ax.set_ylim(-300, 300)
    ax.set_aspect("equal")
    ax.axis("off")

    # 弦
    for f in nodes:
        for t in nodes:
            key_o, key_i = (f, t, "out"), (t, f, "in")
            if key_o not in sub or key_i not in sub:
                continue
            a1, a2 = sub[key_o]
            b1, b2 = sub[key_i]
            ax.add_patch(Polygon(ribbon(a1, a2, b1, b2, R_IN), closed=True,
                                 facecolor=colors[f], alpha=ALPHA,
                                 edgecolor="white", linewidth=0.25, zorder=2))

    # 扇区环
    for n in nodes:
        s0, s1 = arcs[n]
        ax.add_patch(Wedge((0, 0), R_OUT, s0, s1, width=R_OUT - R_IN,
                           facecolor=colors[n], edgecolor="none", zorder=4))

    # 标签
    for n in nodes:
        s0, s1 = arcs[n]
        mid = (s0 + s1) / 2
        x = R_LAB * math.cos(math.radians(mid))
        y = R_LAB * math.sin(math.radians(mid))
        rot = mid - 90
        while rot <= -90:
            rot += 180
        while rot > 90:
            rot -= 180
        ax.text(x, y, n, rotation=rot, rotation_mode="anchor",
                ha="center", va="bottom", fontsize=8.2, fontweight="bold",
                color="black", family="Arial", zorder=6)

    out_base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(out_base.with_suffix(".pdf"), facecolor="white")
    fig.savefig(out_base.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    Image.open(out_base.with_suffix(".png")).convert("RGB").save(
        out_base.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")


def main():
    draw(Path("data/charts/flow/弦图.xlsx"), Path("figures/弦图_平台复现/弦图"))
    print("saved -> figures/弦图_平台复现/")


if __name__ == "__main__":
    main()
