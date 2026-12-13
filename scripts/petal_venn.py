# -*- coding: utf-8 -*-
"""花瓣韦恩图（N 个放射状椭圆的花瓣版式）平台卡片复现

每个椭圆是一瓣（一组），花瓣尖端为该组独有元素，瓣间透镜为交集，
中心为全部组共有。数字为各区域的精确计数。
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

WIDE = Path(__file__).resolve().parents[1] / "data/venn/八组花瓣韦恩图宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/八组花瓣韦恩图长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/七组花瓣韦恩图_平台复现")
BASENAME = "花瓣韦恩图_实际四组"
PREVIEW = False

PALETTE = ["#F2A6C4", "#C7B9F0", "#8FB8E8", "#7FCB9A",
           "#F0C46A", "#E89AB0", "#A8D8D8", "#C8D98A"]
EDGE = "#4A4A4A"
GRID = 900
LIM = 2.15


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


# ---------------------------------------------------------------- 几何
def petals(n, D, A, B):
    ang = [90 - 360 / n * i for i in range(n)]
    th = np.radians(ang)
    cen = [(D * np.cos(th[i]), D * np.sin(th[i])) for i in range(n)]
    return ang, cen


def code_grid(n, cen, ang, A, B, g=GRID, lim=LIM):
    xs = np.linspace(-lim, lim, g)
    X, Y = np.meshgrid(xs, xs)
    code = np.zeros_like(X, dtype=np.int16)
    for i in range(n):
        cx, cy = cen[i]
        a = np.radians(ang[i] - 90)
        dx, dy = X - cx, Y - cy
        u = dx * np.cos(a) + dy * np.sin(a)
        v = -dx * np.sin(a) + dy * np.cos(a)
        code += (((u / B) ** 2 + (v / A) ** 2) <= 1.0).astype(np.int16) * (2 ** i)
    return xs, X, Y, code


def probe(n, D, A, B, g=170, lim=LIM):
    """粗网格下各区域的像素面积（用于挑几何参数）"""
    xs, X, Y, code = code_grid(n, petals(n, D, A, B)[1], petals(n, D, A, B)[0], A, B, g=g, lim=lim)
    u, c = np.unique(code, return_counts=True)
    return {int(k): int(v) for k, v in zip(u, c) if k > 0 and v >= 25}


def tune(n, need):
    """挑 D/A/B：先保证数据里的非空分区都存在，再让最小面积尽量大"""
    if n == 4:
        grid = [(D, A, B) for D in (0.52, 0.55, 0.58)
                for A in (0.84, 0.88) for B in (0.45, 0.47, 0.50)]
    elif n == 6:
        grid = [(D, A, B) for D in (0.58, 0.62, 0.66, 0.70)
                for A in (0.84, 0.90) for B in (0.34, 0.38, 0.42, 0.46)]
    elif n == 7:
        grid = [(D, A, B) for D in (0.60, 0.64, 0.68, 0.72)
                for A in (0.84, 0.90) for B in (0.30, 0.34, 0.38, 0.42, 0.46)]
    else:
        grid = [(D, A, B) for D in (0.64, 0.68, 0.72)
                for A in (0.86, 0.90) for B in (0.32, 0.36, 0.40, 0.44)]
    best = None
    for D, A, B in grid:
        d = probe(n, D, A, B)
        if any(k not in d for k in need):
            continue
        score = (min(d[k] for k in need), len(d))
        if best is None or score > best[0]:
            best = (score, (D, A, B))
    return best[1] if best else (0.68, 0.90, 0.36)


# ---------------------------------------------------------------- 绘制
def draw(names, counts, stem: Path, params):
    n = len(names)
    D, A, B = params
    ang, cen = petals(n, D, A, B)
    xs, X, Y, code = code_grid(n, cen, ang, A, B)

    fig = plt.figure(figsize=(6.6, 4.95), dpi=(110 if PREVIEW else 300), facecolor="white")
    ax = fig.add_axes([0.01, 0.01, 0.98, 0.98])
    ax.set_xlim(-LIM, LIM)
    ax.set_ylim(-LIM * 0.75, LIM * 0.75)
    ax.set_aspect("equal")
    ax.axis("off")

    for i in range(n):
        ax.add_patch(Ellipse(cen[i], width=2 * B, height=2 * A, angle=ang[i] - 90,
                             facecolor=PALETTE[i % len(PALETTE)], alpha=0.42,
                             edgecolor=EDGE, lw=0.9, zorder=2 + i))

    # 区域数字
    for k in np.unique(code):
        if k == 0:
            continue
        m = code == k
        lab, nl = ndimage.label(m)
        if nl == 0:
            continue
        sizes = ndimage.sum(m, lab, range(1, nl + 1))
        j = int(np.argmax(sizes)) + 1
        if sizes[j - 1] < 30:
            continue
        sub = lab == j
        dt = ndimage.distance_transform_edt(sub)
        iy, ix = np.unravel_index(int(np.argmax(dt)), dt.shape)
        v = counts.get(int(k), 0)
        big = sizes[j - 1] > 4000
        ax.text(X[iy, ix], Y[iy, ix], str(v),
                fontsize=(17 if big else (11 if v > 0 else 8)),
                fontweight=("bold" if big else "normal"),
                color=("#1A1A1A" if v > 0 else "#9A9A9A"),
                ha="center", va="center", zorder=20,
                path_effects=[pe.withStroke(linewidth=2.4, foreground="white")])

    # 组名：花瓣尖端外侧，按方向设置对齐方式，避免压到花瓣
    for i in range(n):
        if n <= 4:
            r = D + A + 0.07
            lx, ly = r * np.cos(np.radians(ang[i])), r * np.sin(np.radians(ang[i]))
            if abs(lx) > abs(ly):
                ha, va = ("left" if lx > 0 else "right"), "center"
            else:
                ha, va = "center", ("bottom" if ly > 0 else "top")
            ax.text(lx, ly, names[i], ha=ha, va=va, fontsize=11.5,
                    fontweight="bold", color="#222222", zorder=30)
        else:
            r = D + A + 0.13
            lx, ly = r * np.cos(np.radians(ang[i])), r * np.sin(np.radians(ang[i]))
            rot = ang[i] - 90
            if 90 < (rot % 360) < 270:
                rot += 180
            ax.text(lx, ly, names[i], rotation=rot, rotation_mode="anchor",
                    ha="center", va="center", fontsize=11, fontweight="bold",
                    color="#222222", zorder=30)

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
    D, A, B = tune(n, list(counts.keys()))
    print("几何参数 D/A/B =", (round(D, 3), round(A, 3), round(B, 3)))
    ang, cen = petals(n, D, A, B)
    xs, X, Y, code = code_grid(n, cen, ang, A, B, g=400)
    print("分组:", {k: len(v) for k, v in sets.items()}, "并集:", len(mem))
    for k, c in sorted(counts.items(), key=lambda kv: -kv[1]):
        lbl = "∩".join(names[i] for i in range(n) if k >> i & 1)
        ok = (code == k).any()
        print(f"  {lbl:<22} n={c:<3} {'OK' if ok else '<- 花瓣版式无法显示'}")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    rows = [{"region": "∩".join(names[i] for i in range(n) if k >> i & 1), "n": c,
             "shown_in_figure": bool((code == k).any())}
            for k, c in sorted(counts.items(), key=lambda kv: -kv[1])]
    pd.DataFrame(rows).to_csv(OUTDIR / f"{BASENAME}_分区统计.csv", index=False,
                              encoding="utf-8-sig")
    draw(names, counts, OUTDIR / BASENAME, (D, A, B))
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
