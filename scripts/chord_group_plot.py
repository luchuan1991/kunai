#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分组弦图（外圈分组带 + 节点色环 + 半透明弦）平台卡片复现

自内向外：弦（r<215）→ 节点色环 215–228 → 分组淡带 229–244 → 白隙 → 分组名弧带 257–272 → 节点标签 r≈284。
分组名沿弧逐字排布（每字切向旋转），与平台一致。

用法：
  python chord_group_plot.py
"""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import to_rgb
from matplotlib.patches import Polygon, Wedge

# 分组色
GROUP_COLOR = {"AAA": "#E57272", "BBB": "#7BB661"}
# 节点色：A 组暖色系、B 组绿系、未分组冷色系
NODE_COLOR = {
    "A1": "#B94423", "A2": "#D9683A", "A3": "#E39A52",
    "B1": "#438965", "B2": "#6FA97C",
    "C1": "#4A7FB5", "C2": "#2E8B8B", "C3": "#7B5EA7",
    "C4": "#8C6D46", "C5": "#5E8FA8",
}
R_NODE_OUT, R_NODE_IN = 228.0, 215.0
R_PALE_OUT, R_PALE_IN = 244.0, 229.0
R_GRP_OUT, R_GRP_IN = 272.0, 257.0
R_LAB = 284.0
GAP = 2.2
START = 90.0
ALPHA = 0.45
S = 0.0098


def ribbon(a1, a2, b1, b2, r, n=90):
    t1 = np.linspace(a1, a2, n)
    t2 = np.linspace(b1, b2, n)
    p1 = np.stack([r * np.cos(np.radians(t1)), r * np.sin(np.radians(t1))], 1)
    p2 = np.stack([r * np.cos(np.radians(t2)), r * np.sin(np.radians(t2))], 1)
    s = np.linspace(0, 1, 90)[:, None]
    bez1 = (1 - s) ** 2 * p1[-1] + s ** 2 * p2[-1]
    bez2 = (1 - s) ** 2 * p2[0] + s ** 2 * p1[0]
    return np.vstack([p1, bez1, p2[::-1], bez2])


def draw(edge_file: Path, group_file: Path, out_base: Path):
    df = pd.read_excel(edge_file)
    df.columns = [str(c).strip().lower() for c in df.columns]
    gp = pd.read_excel(group_file)
    gp.columns = [str(c).strip().lower() for c in gp.columns]
    grp = dict(zip(gp.iloc[:, 0], gp.iloc[:, 1]))

    # 节点顺序：先按分组聚在一起（分组按首次出现），再放未分组节点
    order, seen = [], set()
    for g in dict.fromkeys(grp.values()):
        for n, gg in grp.items():
            if gg == g and n not in seen:
                seen.add(n)
                order.append(n)
    for n in list(df["from"]) + list(df["to"]):
        if n not in seen:
            seen.add(n)
            order.append(n)

    out_sum = df.groupby("from")["value"].sum()
    in_sum = df.groupby("to")["value"].sum()
    tot = {n: float(out_sum.get(n, 0) + in_sum.get(n, 0)) for n in order}
    scale = (360 - GAP * len(order)) / sum(tot.values())

    arcs, sub = {}, {}
    cur = START
    for n in order:
        s0 = cur + GAP
        s1 = s0 + tot[n] * scale
        arcs[n] = (s0, s1)
        cur = s1
        pos = s0
        for m in order:
            v = df[(df["from"] == n) & (df["to"] == m)]["value"].sum()
            if v > 0:
                sub[(n, m, "out")] = (pos, pos + v * scale)
                pos += v * scale
        for m in order:
            v = df[(df["from"] == m) & (df["to"] == n)]["value"].sum()
            if v > 0:
                sub[(n, m, "in")] = (pos, pos + v * scale)
                pos += v * scale

    fig = plt.figure(figsize=(620 * S, 620 * S), dpi=300, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-310, 310)
    ax.set_ylim(-310, 310)
    ax.set_aspect("equal")
    ax.axis("off")

    # ---------- 弦（按起点所在分组的颜色）----------
    for f in order:
        g = grp.get(f)
        col = GROUP_COLOR.get(g) if g else NODE_COLOR.get(f, "#999999")
        for t in order:
            ko, ki = (f, t, "out"), (t, f, "in")
            if ko not in sub or ki not in sub:
                continue
            a1, a2 = sub[ko]
            b1, b2 = sub[ki]
            ax.add_patch(Polygon(ribbon(a1, a2, b1, b2, R_NODE_IN), closed=True,
                                 facecolor=col, alpha=ALPHA,
                                 edgecolor="white", linewidth=0.25, zorder=2))

    # ---------- 节点色环 ----------
    for n in order:
        s0, s1 = arcs[n]
        ax.add_patch(Wedge((0, 0), R_NODE_OUT, s0, s1, width=R_NODE_OUT - R_NODE_IN,
                           facecolor=NODE_COLOR.get(n, "#888888"),
                           edgecolor="none", zorder=4))

    # ---------- 分组淡带（整组连续）----------
    for g in dict.fromkeys(grp.values()):
        segs = [arcs[n] for n in order if grp.get(n) == g]
        c = to_rgb(GROUP_COLOR[g])
        ax.add_patch(Wedge((0, 0), R_PALE_OUT, segs[0][0], segs[-1][1],
                           width=R_PALE_OUT - R_PALE_IN,
                           facecolor=c + (0.18,), edgecolor="none", zorder=4))

    # ---------- 分组名弧带 ----------
    for g in dict.fromkeys(grp.values()):
        segs = [arcs[n] for n in order if grp.get(n) == g]
        a0, a1 = segs[0][0], segs[-1][1]
        ax.add_patch(Wedge((0, 0), R_GRP_OUT, a0, a1, width=R_GRP_OUT - R_GRP_IN,
                           facecolor=GROUP_COLOR[g], edgecolor="none", zorder=4))
        # 逐字沿弧排布
        mid_r = (R_GRP_OUT + R_GRP_IN) / 2
        step = 8.0
        n_fit = max(int((a1 - a0) * 0.86 / step), 0)
        label = (str(g) * (n_fit // max(len(str(g)), 1) + 1))[:n_fit]
        start = (a0 + a1) / 2 - step * (len(label) - 1) / 2
        if label:
            for i, ch in enumerate(label):
                a = start + i * step
                x, y = mid_r * math.cos(math.radians(a)), mid_r * math.sin(math.radians(a))
                rot = a - 90
                while rot <= -90:
                    rot += 180
                while rot > 90:
                    rot -= 180
                ax.text(x, y, ch, rotation=rot, rotation_mode="anchor",
                        ha="center", va="center", fontsize=6.2, fontweight="bold",
                        color="white", family="Arial", zorder=6)

    # ---------- 节点标签 ----------
    for n in order:
        s0, s1 = arcs[n]
        mid = (s0 + s1) / 2
        x, y = R_LAB * math.cos(math.radians(mid)), R_LAB * math.sin(math.radians(mid))
        rot = mid - 90
        while rot <= -90:
            rot += 180
        while rot > 90:
            rot -= 180
        ax.text(x, y, n, rotation=rot, rotation_mode="anchor",
                ha="center", va="bottom", fontsize=7.0, color="black",
                family="Arial", zorder=6)

    out_base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(out_base.with_suffix(".pdf"), facecolor="white")
    fig.savefig(out_base.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    Image.open(out_base.with_suffix(".png")).convert("RGB").save(
        out_base.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")


def main():
    draw(Path("data/charts/flow/分组弦图.xlsx"), Path("data/charts/flow/分组弦图1.xlsx"),
         Path("figures/分组弦图_平台复现/分组弦图"))
    print("saved -> figures/分组弦图_平台复现/")


if __name__ == "__main__":
    main()
