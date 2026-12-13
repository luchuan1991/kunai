# -*- coding: utf-8 -*-
"""花瓣图（flower plot，组数不限）平台卡片复现

每片花瓣 = 该组独有元素数，中心白圆 = 所有组共有元素数。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle, Polygon

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/花瓣韦恩图（数据组数不限）宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/花瓣韦恩图（数据组数不限）长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/花瓣图_不限组数_平台复现")
BASENAME = "花瓣图_独有与核心"
PREVIEW = False

COLORS = ["#F4A3B8", "#8FD3E8", "#B7A8E0", "#8CD9A8", "#F5CE7E", "#EFA0C8",
          "#9EC8F0", "#C8D98A", "#E8A87C", "#A8C7E8", "#D5A6E0", "#96D6C4",
          "#F3B6A0", "#B0C4E8", "#D9C48F", "#8FCBB8", "#E7A2A2", "#A9B8E0",
          "#C9E0A0", "#F0B8D0"]
EDGE = "#4B4B4B"
R_TIP = 1.0
POWER = 1.55          # 花瓣轮廓的胖瘦（越大越瘦长）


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


def unique_counts(sets):
    mem: dict[str, set[str]] = {}
    for nm, els in sets.items():
        for e in els:
            mem.setdefault(e, set()).add(nm)
    names = list(sets)
    uniq = {nm: 0 for nm in names}
    for e, g in mem.items():
        if len(g) == 1:
            uniq[next(iter(g))] += 1
    core = sum(1 for g in mem.values() if len(g) == len(names))
    return uniq, core, len(mem)


# ---------------------------------------------------------------- 绘制
def petal_polygon(theta0, delta, r=R_TIP, power=POWER, k=90):
    t = np.linspace(-delta, delta, k)
    rr = r * np.cos(np.pi * t / (2 * delta)) ** power
    ang = theta0 + t
    pts = np.column_stack([rr * np.cos(ang), rr * np.sin(ang)])
    return np.vstack([pts, pts[0]])


def draw(names, uniq, core, stem: Path):
    n = len(names)
    pitch = 2 * np.pi / n
    delta = pitch * 0.52            # 略大于半间距 → 相邻花瓣轻微交叠
    fig = plt.figure(figsize=(7.4, 7.0), dpi=(110 if PREVIEW else 300), facecolor="white")
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
    ax.set_xlim(-1.46, 1.46)
    ax.set_ylim(-1.24, 1.24)
    ax.set_aspect("equal")
    ax.axis("off")

    for i in range(n):
        th = np.pi / 2 - pitch * i
        poly = petal_polygon(th, delta)
        ax.add_patch(Polygon(poly, closed=True, facecolor=COLORS[i % len(COLORS)],
                             edgecolor=EDGE, lw=1.0, alpha=0.88, zorder=2 + i))

    for i in range(n):
        th = np.pi / 2 - pitch * i
        ax.text(0.66 * R_TIP * np.cos(th), 0.66 * R_TIP * np.sin(th), str(uniq[names[i]]),
                ha="center", va="center", fontsize=12 if n <= 8 else 10,
                color="#1A1A1A", zorder=30)

    ax.add_patch(Circle((0, 0), 0.30, facecolor="white", edgecolor=EDGE, lw=1.1, zorder=40))
    ax.text(0, 0, str(core), ha="center", va="center", fontsize=20 if n <= 8 else 15,
            fontweight="bold", color="#1A1A1A", zorder=41)

    for i in range(n):
        th = np.pi / 2 - pitch * i
        if n <= 6:
            r = 1.05
            lx, ly = r * np.cos(th), r * np.sin(th)
            if abs(lx) > abs(ly):
                ha, va = ("left" if lx > 0 else "right"), "center"
            else:
                ha, va = "center", ("bottom" if ly > 0 else "top")
            ax.text(lx, ly, names[i], ha=ha, va=va, fontsize=11, color="#222222", zorder=50)
        else:
            r = 1.12
            lx, ly = r * np.cos(th), r * np.sin(th)
            rot = np.degrees(th) - 90
            if 90 < (rot % 360) < 270:
                rot += 180
            ax.text(lx, ly, names[i], rotation=rot, rotation_mode="anchor",
                    ha="center", va="center", fontsize=9, color="#222222", zorder=50)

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
    uniq, core, total = unique_counts(sets)
    print("分组:", {k: len(v) for k, v in sets.items()}, "并集:", total)
    print("独有元素:", uniq, "全部共有:", core)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"set": k, "size": len(v), "unique": uniq[k]} for k, v in sets.items()]
                 ).to_csv(OUTDIR / f"{BASENAME}_统计.csv", index=False, encoding="utf-8-sig")
    draw(names, uniq, core, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
