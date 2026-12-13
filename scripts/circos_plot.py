#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Circos 圈图（特征–分组 环形连线 + 外圈热图带）平台卡片复现

结构（截图像素标定）：
  弦（r<190）→ 扇区色环 196–210 → 白隙 → 外圈热图带 238–255（每格一个样本，颜色=样本组色，alpha∝数值）→ 标签 r≈263
  圆周 = 前 N 个 feature 扇区 + 3 个分组扇区，扇区宽度 ∝ 总量；弦连接 feature → 分组。

用法：
  python circos_plot.py --features 10 --group Category1
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Polygon, Wedge

FEATURE_COLORS = ["#7BC67E", "#E8722B", "#8FD5E0", "#9C8CC4", "#A8B545",
                  "#F0A24B", "#E8651D", "#B5D96B", "#6FA8D6", "#C9A227"]
GROUP_COLORS = {"C": "#BEB1D3", "T1": "#F4A26B", "T2": "#F6F16E"}

R_RIB = 190.0
R_SEC_OUT, R_SEC_IN = 210.0, 196.0
R_HT_OUT, R_HT_IN = 255.0, 238.0
R_LAB = 264.0
GAP = 2.5
START = 90.0
ALPHA = 0.45
S = 0.0095


def ribbon(a1, a2, b1, b2, r, n=90):
    t1 = np.linspace(a1, a2, n)
    t2 = np.linspace(b1, b2, n)
    p1 = np.stack([r * np.cos(np.radians(t1)), r * np.sin(np.radians(t1))], 1)
    p2 = np.stack([r * np.cos(np.radians(t2)), r * np.sin(np.radians(t2))], 1)
    s = np.linspace(0, 1, 90)[:, None]
    bez1 = (1 - s) ** 2 * p1[-1] + s ** 2 * p2[-1]
    bez2 = (1 - s) ** 2 * p2[0] + s ** 2 * p1[0]
    return np.vstack([p1, bez1, p2[::-1], bez2])


def draw(data_f: Path, group_f: Path, out_base: Path, n_feat: int, group_col: str):
    df = pd.read_excel(data_f).set_index("name")
    feat = df.head(n_feat)
    gp = pd.read_excel(group_f)
    grp = dict(zip(gp["SampleID"], gp[group_col]))
    groups = list(dict.fromkeys(gp[group_col]))

    samples = list(feat.columns)
    f_tot = feat.sum(1).to_dict()
    g_tot = {g: float(feat[[s for s in samples if grp.get(s) == g]].values.sum())
             for g in groups}

    names = list(feat.index) + groups
    tot = {n: (f_tot[n] if n in f_tot else g_tot[n]) for n in names}
    scale = (360 - GAP * len(names)) / sum(tot.values())

    arcs, fsub, gsub = {}, {}, {}
    cur = START
    for n in names:
        a0 = cur + GAP
        a1 = a0 + tot[n] * scale
        arcs[n] = (a0, a1)
        cur = a1

    # feature 扇区内部：按样本切分（用于热图带）
    for n in feat.index:
        a0, a1 = arcs[n]
        pos = a0
        for s in samples:
            w = feat.loc[n, s] / f_tot[n] * (a1 - a0)
            fsub[(n, s)] = (pos, pos + w)
            pos += w
        # 弦的子弧：按分组
        pos2 = a0
        for g in groups:
            v = sum(feat.loc[n, s] for s in samples if grp.get(s) == g)
            fsub[(n, g, "link")] = (pos2, pos2 + v * scale)
            pos2 += v * scale
    for g in groups:
        a0, a1 = arcs[g]
        pos = a0
        for n in feat.index:
            fsub[(g, n, "link")] = (pos, pos + f_tot[n] * 0 + 0)
        pos2 = a0
        for n in feat.index:
            v = sum(feat.loc[n, s] for s in samples if grp.get(s) == g)
            vv = sum(feat.loc[n, s] for s in samples if grp.get(s) == g)
            fsub[(g, n, "link")] = (pos2, pos2 + vv * scale)
            pos2 += vv * scale

    # 热图带：特征扇区按样本、分组扇区按特征
    hc, hv = {}, {}
    vmax = float(feat.values.max())
    tmax = float(max(f_tot.values()))
    for n in feat.index:
        w = (arcs[n][1] - arcs[n][0]) / len(samples)
        for i, s in enumerate(samples):
            hc[(n, i)] = (arcs[n][0] + i * w, arcs[n][0] + (i + 1) * w)
            hv[(n, i)] = (grp.get(s), feat.loc[n, s] / vmax)
    for g in groups:
        w = (arcs[g][1] - arcs[g][0]) / len(feat.index)
        for i, n in enumerate(feat.index):
            hc[(g, i)] = (arcs[g][0] + i * w, arcs[g][0] + (i + 1) * w)
            hv[(g, i)] = (g, f_tot[n] / tmax)

    fcol = {n: FEATURE_COLORS[i % len(FEATURE_COLORS)] for i, n in enumerate(feat.index)}
    gpal = ["#BEB1D3", "#F4A26B", "#F6F16E", "#8FD5E0", "#C3E0A8"]
    gcol = {g: GROUP_COLORS.get(g, gpal[i % len(gpal)]) for i, g in enumerate(groups)}
    col = {**fcol, **gcol}

    fig = plt.figure(figsize=(620 * S, 620 * S), dpi=300, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-310, 310)
    ax.set_ylim(-310, 310)
    ax.set_aspect("equal")
    ax.axis("off")

    # 弦
    for n in feat.index:
        for g in groups:
            a1, a2 = fsub[(n, g, "link")]
            b1, b2 = fsub[(g, n, "link")]
            if a2 - a1 <= 0:
                continue
            ax.add_patch(Polygon(ribbon(a1, a2, b1, b2, R_RIB), closed=True,
                                 facecolor=fcol[n], alpha=ALPHA,
                                 edgecolor="white", linewidth=0.2, zorder=2))

    # 扇区色环
    for n in names:
        a0, a1 = arcs[n]
        ax.add_patch(Wedge((0, 0), R_SEC_OUT, a0, a1, width=R_SEC_OUT - R_SEC_IN,
                           facecolor=col[n], edgecolor="none", zorder=4))

    # 外圈热图带
    for (n, i), (b0, b1) in hc.items():
        g, a = hv[(n, i)]
        c = matplotlib.colors.to_rgba(col.get(g, "#cccccc"),
                                      0.10 + 0.90 * min(max(a, 0), 1) ** 0.55)
        ax.add_patch(Wedge((0, 0), R_HT_OUT, b0 + 0.06, b1 - 0.06,
                           width=R_HT_OUT - R_HT_IN, facecolor=c,
                           edgecolor="none", zorder=4))

    # 标签
    for n in names:
        a0, a1 = arcs[n]
        mid = (a0 + a1) / 2
        x, y = R_LAB * math.cos(math.radians(mid)), R_LAB * math.sin(math.radians(mid))
        rot = mid - 90
        while rot <= -90:
            rot += 180
        while rot > 90:
            rot -= 180
        ax.text(x, y, n, rotation=rot, rotation_mode="anchor", ha="center",
                va="bottom", fontsize=7.2, color=col[n], family="Arial",
                fontweight="bold", zorder=6)

    out_base.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_base.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(out_base.with_suffix(".pdf"), facecolor="white")
    fig.savefig(out_base.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    Image.open(out_base.with_suffix(".png")).convert("RGB").save(
        out_base.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", type=int, default=10)
    ap.add_argument("--group", default="Category1")
    a = ap.parse_args()
    draw(Path("data/correlation_network/Circos圈图.xlsx"), Path("data/correlation_network/Circos圈图1.xlsx"),
         Path("figures/Circos圈图_平台复现/Circos圈图"), a.features, a.group)
    print("saved -> figures/Circos圈图_平台复现/")


if __name__ == "__main__":
    main()
