# -*- coding: utf-8 -*-
"""NetWork 韦恩图（枢纽-元素二部网络）平台卡片复现

三个枢纽 = 三个分组，每个元素一个小节点，按归属连到对应枢纽；
单属元素绕枢纽排开，双属元素落在两枢纽之间，三属元素居中，再做排斥松弛。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import matplotlib.patheffects as pe
from matplotlib.patches import Circle

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/NetWork韦恩图宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/NetWork韦恩图长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/NetWork韦恩图_平台复现")
BASENAME = "NetWork韦恩图_三组网络"
PREVIEW = False

HUB_COLORS = ["#EF4B45", "#4FC3E8", "#F2A32C"]      # A / B / C
LEAF_COLOR = "#B9B2E8"
HUB_R = 0.105
LEAF_R = 0.038
HUB_POS = {0: (0.0, -0.78), 1: (-1.02, 0.34), 2: (0.0, 0.80)}   # A 下、B 左、C 上
DMIN = 0.225


# ---------------------------------------------------------------- 数据
def load_sets():
    if USE_LONG:
        df = pd.read_excel(LONG, header=0)
        df.columns = ["elem", "grp"]
        df = df.dropna()
        df["grp"] = df["grp"].astype(str)
        names = list(dict.fromkeys(df["grp"]))
        sets = {g: set(df.loc[df["grp"] == g, "elem"].astype(str)) for g in names}
    else:
        df = pd.read_excel(WIDE, header=0)
        names = [str(c).strip() for c in df.columns]
        sets = {str(c).strip(): set(df[c].dropna().astype(str)) for c in df.columns}
    return names, sets


def memberships(sets):
    mem: dict[str, list[int]] = {}
    for i, nm in enumerate(sets):
        for e in sets[nm]:
            mem.setdefault(e, []).append(i)
    return mem


# ---------------------------------------------------------------- 布局
def layout(mem, n):
    hubs = HUB_POS
    anchors, keys = [], []
    cent = np.array([0.0, 0.0])
    for e, grp in mem.items():
        keys.append(e)
        if len(grp) == 1:
            h = np.array(hubs[grp[0]])
            out = h - cent
            out /= np.linalg.norm(out) or 1
            ang = np.arctan2(out[1], out[0])
            anchors.append((h, ang, 0.95))
        elif len(grp) == 2:
            p1, p2 = np.array(hubs[grp[0]]), np.array(hubs[grp[1]])
            anchors.append(((p1 + p2) / 2, 0.0, 0.0))
        else:
            anchors.append((cent, 0.0, 0.0))
    # 初始位置：单属绕枢纽均分；双属沿两枢纽连线的垂直方向排成带状；三属围绕重心排小环
    pos = [None] * len(keys)
    single_ang: dict[int, list[int]] = {}
    pair_idx: dict[tuple, list[int]] = {}
    trip_idx: list[int] = []
    for i, e in enumerate(keys):
        g = mem[e]
        if len(g) == 1:
            single_ang.setdefault(g[0], []).append(i)
        elif len(g) == 2:
            pair_idx.setdefault(tuple(g), []).append(i)
        else:
            trip_idx.append(i)

    for g, lst in single_ang.items():
        h = np.array(hubs[g])
        base = np.arctan2((h - cent)[1], (h - cent)[0])
        for k, i in enumerate(lst):
            a = base + np.deg2rad(160) * (k / max(len(lst) - 1, 1) - 0.5)
            pos[i] = h + 1.00 * np.array([np.cos(a), np.sin(a)])

    for (g1, g2), lst in pair_idx.items():
        p1, p2 = np.array(hubs[g1]), np.array(hubs[g2])
        m = (p1 + p2) / 2
        v = p2 - p1
        v = v / (np.linalg.norm(v) or 1)
        perp = np.array([-v[1], v[0]])
        out = m - cent
        out = out / (np.linalg.norm(out) or 1)
        for k, i in enumerate(lst):
            off = (k - (len(lst) - 1) / 2) * 0.20
            pos[i] = m + perp * off + out * 0.10

    for k, i in enumerate(trip_idx):
        a = 2 * np.pi * k / max(len(trip_idx), 1)
        pos[i] = cent + 0.13 * np.array([np.cos(a), np.sin(a)])

    pos = np.array(pos)

    hub_arr = np.array([hubs[i] for i in range(n)])
    for it in range(400):                      # 排斥松弛
        for i in range(len(pos)):
            d = pos - pos[i]
            dist = np.hypot(d[:, 0], d[:, 1])
            dist[i] = 9
            m = dist < DMIN
            if m.any():
                push = (d[m] / dist[m, None] * (DMIN - dist[m])[:, None]).sum(0)
                pos[i] -= 0.45 * push
            dh = pos[i] - hub_arr
            dd = np.hypot(dh[:, 0], dh[:, 1])
            near = dd < 0.30
            if near.any():
                pos[i] += (dh[near] / dd[near, None] * (0.30 - dd[near])[:, None]).sum(0) * 0.5
        for i, (e, grp) in enumerate(zip(keys, [mem[k] for k in keys])):
            tgt = (np.mean([hubs[g] for g in grp], axis=0) if len(grp) > 1 else
                   np.array(hubs[grp[0]]) + 0.98 * (pos[i] - np.array(hubs[grp[0]])) /
                   (np.linalg.norm(pos[i] - np.array(hubs[grp[0]])) or 1))
            if len(grp) == 1:
                h = np.array(hubs[grp[0]])
                v = pos[i] - h
                nv = np.linalg.norm(v) or 1
                tgt = h + v / nv * 0.98
            pos[i] += 0.12 * (tgt - pos[i])
    return keys, pos


# ---------------------------------------------------------------- 绘制
def draw(names, mem, keys, pos, stem: Path):
    n = len(names)
    hubs = np.array([HUB_POS[i] for i in range(n)])
    xs = np.concatenate([pos[:, 0], hubs[:, 0]])
    ys = np.concatenate([pos[:, 1], hubs[:, 1]])
    pad = 0.62
    x0, x1, y0, y1 = xs.min() - pad, xs.max() + pad, ys.min() - pad, ys.max() + pad
    w, h = x1 - x0, y1 - y0
    SCALE = 1.75
    fig = plt.figure(figsize=(w * SCALE, h * SCALE), dpi=(110 if PREVIEW else 300),
                     facecolor="white")
    in_per_unit = (w * SCALE) / (x1 - x0)
    FS = 6.4
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.axis("off")

    for i, e in enumerate(keys):
        for g in mem[e]:
            ax.plot([hubs[g][0], pos[i][0]], [hubs[g][1], pos[i][1]],
                    color=HUB_COLORS[g % 3], lw=0.8, alpha=0.55, zorder=2,
                    solid_capstyle="round")
    for i, e in enumerate(keys):
        ax.add_patch(Circle(pos[i], LEAF_R, facecolor=LEAF_COLOR, edgecolor="none",
                            alpha=0.95, zorder=6))
    for g in range(n):
        ax.add_patch(Circle(hubs[g], HUB_R, facecolor=HUB_COLORS[g % 3],
                            edgecolor="none", zorder=8))
        ax.text(hubs[g][0], hubs[g][1] - HUB_R - 0.045, names[g], fontsize=11,
                fontweight="bold", color="#222222", ha="center", va="top", zorder=9,
                path_effects=[pe.withStroke(linewidth=3, foreground="white")])

    # 标签：沿径向朝外放置，冲突时旋转/外移
    placed = []
    boxes = [(p[0], p[1], LEAF_R) for p in pos] + [(h[0], h[1], HUB_R) for h in hubs]
    for i, e in enumerate(keys):
        hc = np.mean([hubs[g] for g in mem[e]], axis=0)
        d = pos[i] - hc
        nd = np.linalg.norm(d) or 1
        d = d / nd
        bw = len(e) * 0.52 * (FS / 72) / in_per_unit
        bh = 1.15 * (FS / 72) / in_per_unit
        best = None
        for dist in (0.10, 0.14, 0.19, 0.25, 0.32):
            for rot in (0, 0.4, -0.4, 0.8, -0.8, 1.2, -1.2, np.pi/2, -np.pi/2):
                c, s_ = np.cos(rot), np.sin(rot)
                dx, dy = d[0] * c - d[1] * s_, d[0] * s_ + d[1] * c
                px, py = pos[i][0] + dx * (dist + bw / 2), pos[i][1] + dy * (dist + bh / 2)
                if any(abs(px - q0) < (bw / 2 + q2 + 0.01) and abs(py - q1) < (bh / 2 + q2 + 0.01)
                       for q0, q1, q2 in boxes + [(a, b, 0.03) for a, b in placed]):
                    continue
                best = (px, py)
                break
            if best:
                break
        if best is None:
            best = (pos[i][0] + (0.12 if d[0] >= 0 else -0.12), pos[i][1] + 0.08)
        placed.append(best)
        ax.text(best[0], best[1], e, fontsize=FS, color="#111111",
                ha="left" if best[0] >= pos[i][0] else "right", va="center", zorder=10,
                path_effects=[pe.withStroke(linewidth=2.0, foreground="white")])

    OUTDIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(stem.with_suffix(".png"), dpi=(110 if PREVIEW else 300),
                facecolor="white", transparent=False)
    if not PREVIEW:
        fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
        fig.savefig(stem.with_suffix(".svg"), facecolor="white")
        fig.savefig(stem.with_suffix(".tif"), dpi=300, facecolor="white",
                    pil_kwargs={"compression": "tiff_lzw"})
        from PIL import Image
        for ext, kw in ((".png", {"dpi": (300, 300)}),
                        (".tif", {"dpi": (300, 300), "compression": "tiff_lzw"})):
            f = stem.with_suffix(ext)
            Image.open(f).convert("RGB").save(f, **kw)
    plt.close(fig)


def main():
    names, sets = load_sets()
    mem = memberships(sets)
    print("分组:", {k: len(v) for k, v in sets.items()}, "元素数:", len(mem))
    keys, pos = layout(mem, len(names))
    OUTDIR.mkdir(parents=True, exist_ok=True)
    rows = [{"element": e, "sets": "+".join(names[g] for g in mem[e])} for e in keys]
    pd.DataFrame(rows).to_csv(OUTDIR / f"{BASENAME}_元素归属.csv", index=False,
                              encoding="utf-8-sig")
    draw(names, mem, keys, pos, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
