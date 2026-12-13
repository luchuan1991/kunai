# -*- coding: utf-8 -*-
"""Flower 韦恩图（4 组椭圆花瓣式 Venn）平台卡片复现

4 个椭圆沿 45°/135°/225°/315° 放射排布，15 个分区全部存在；
区域面积是示意性的（非比例），数字才是数据。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Ellipse
from scipy import ndimage

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/Flower韦恩图（2-5组数据）宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/Flower韦恩图（2-5组数据）长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/Flower韦恩图_平台复现")
BASENAME = "Flower韦恩图_四组"
PREVIEW = False

COLORS = ["#8FB8E0", "#8FD0A8", "#B9A6D8", "#F2A87C"]
EDGE = "#5A5A5A"
D, A_, B_ = 0.46, 1.00, 0.40
ANGLES = [135, 45, 225, 315]          # A 左上、B 右上、C 左下、D 右下
GRID = 1000
LIM = 1.62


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


def region_counts(sets):
    mem: dict[str, set[int]] = {}
    for i, nm in enumerate(sets):
        for e in sets[nm]:
            mem.setdefault(e, set()).add(i)
    cnt: dict[int, int] = {}
    for idx in mem.values():
        k = sum(1 << i for i in idx)
        cnt[k] = cnt.get(k, 0) + 1
    return mem, cnt


def geometry(n, g=GRID, lim=LIM):
    ang = ANGLES[:n]
    xs = np.linspace(-lim, lim, g)
    X, Y = np.meshgrid(xs, xs)
    code = np.zeros(X.shape, np.int16)
    cen = []
    for i, deg in enumerate(ang):
        th = np.radians(deg)
        cx, cy = D * np.cos(th), D * np.sin(th)
        cen.append((cx, cy))
        dx, dy = X - cx, Y - cy
        u = dx * np.cos(th) + dy * np.sin(th)
        v = -dx * np.sin(th) + dy * np.cos(th)
        code |= (((u / A_) ** 2 + (v / B_) ** 2) <= 1).astype(np.int16) << i
    return xs, X, Y, code, cen, ang


def draw(names, counts, stem: Path):
    n = len(names)
    xs, X, Y, code, cen, ang = geometry(n)
    fig = plt.figure(figsize=(6.6, 5.6), dpi=(110 if PREVIEW else 300), facecolor="white")
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
    ax.set_xlim(-LIM, LIM * 0.98)
    ax.set_ylim(-LIM * 0.95, LIM)
    ax.set_aspect("equal")
    ax.axis("off")

    for i in range(n):
        ax.add_patch(Ellipse(cen[i], width=2 * B_, height=2 * A_, angle=ANGLES[i] - 90,
                             facecolor=COLORS[i % len(COLORS)], alpha=0.45,
                             edgecolor=EDGE, lw=0.9, zorder=2 + i))

    for k in np.unique(code):
        if k == 0:
            continue
        m = code == k
        lab, nl = ndimage.label(m)
        if nl == 0:
            continue
        sizes = ndimage.sum(m, lab, range(1, nl + 1))
        j = int(np.argmax(sizes)) + 1
        v = counts.get(int(k), 0)
        if v == 0 and sizes[j - 1] < 3000:      # 空区域只在够大时才标 0，避免中心堆字
            continue
        if sizes[j - 1] < 50:
            continue
        sub = lab == j
        dt = ndimage.distance_transform_edt(sub)
        iy, ix = np.unravel_index(int(np.argmax(dt)), dt.shape)
        ax.text(X[iy, ix], Y[iy, ix], str(v), fontsize=9.5 if v else 8,
                color="#1A1A1A" if v else "#9A9A9A", ha="center", va="center",
                zorder=30,
                path_effects=[pe.withStroke(linewidth=2.0, foreground="white")])

    for i, deg in enumerate(ang):
        th = np.radians(deg)
        r = D + A_ + 0.10
        lx, ly = r * np.cos(th), r * np.sin(th)
        ax.text(lx, ly, names[i], ha="center", va="center", fontsize=11,
                color="#222222", zorder=40)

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
    mem, counts = region_counts(sets)
    n = len(names)
    print("分组:", {k: len(v) for k, v in sets.items()}, "并集:", len(mem))
    xs, X, Y, code, cen, ang = geometry(n, g=400)
    for k, c in sorted(counts.items(), key=lambda kv: -kv[1]):
        lbl = "∩".join(names[i] for i in range(n) if k >> i & 1)
        print(f"  {lbl:<10} n={c:<3} {'OK' if (code == k).any() else '<- 版式无法显示'}")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    rows = [{"region": "∩".join(names[i] for i in range(n) if k >> i & 1), "n": c}
            for k, c in sorted(counts.items(), key=lambda kv: -kv[1])]
    pd.DataFrame(rows).to_csv(OUTDIR / f"{BASENAME}_分区统计.csv", index=False,
                              encoding="utf-8-sig")
    draw(names, counts, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
