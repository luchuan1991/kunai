# -*- coding: utf-8 -*-
"""比例韦恩图（圆面积 ∝ 集合大小，位置按两两交集拟合）平台卡片复现

仅保证"面积成比例"，交叠区形状是位置优化的副产物；
≥4 组时四交区可能不存在或过小，属该图型固有限制。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

import sys

import itertools
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import matplotlib.patheffects as pe
from matplotlib.patches import Circle
from scipy import ndimage, optimize

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/比例韦恩图（仅限2-3组数据）宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/比例韦恩图（仅限2-3组数据）长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/比例韦恩图_平台复现")
BASENAME = "比例韦恩图_实色版" if "--solid" in __import__("sys").argv else "比例韦恩图_面积成比例"
PREVIEW = False

COLORS = ["#E4553F", "#3F8FD4", "#3FA85C", "#8E6BC8", "#D9A13B", "#4FA8A0"]
SOLID_COLORS = ["#FE3BA0", "#FEA03B", "#3B3CE6", "#C200E7", "#1AD90F", "#22B8C4"]
STYLE = "solid" if "--solid" in sys.argv else "outline"   # solid = 卡片实色版
GRID = 260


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


# ---------------------------------------------------------------- 几何
def lens_area(r1, r2, d):
    if d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        return np.pi * min(r1, r2) ** 2
    a1 = np.arccos((d * d + r1 * r1 - r2 * r2) / (2 * d * r1))
    a2 = np.arccos((d * d + r2 * r2 - r1 * r1) / (2 * d * r2))
    return r1 * r1 * (a1 - np.sin(2 * a1) / 2) + r2 * r2 * (a2 - np.sin(2 * a2) / 2)


def solve_d(r1, r2, target):
    """解两圆圆心距，使透镜面积 = target（取较远的解）"""
    lo, hi = abs(r1 - r2) + 1e-6, r1 + r2 - 1e-6
    if target <= 0:
        return hi
    if lens_area(r1, r2, hi) >= target:
        return hi
    for _ in range(80):
        mid = (lo + hi) / 2
        if lens_area(r1, r2, mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def fit(names, sets, radii):
    n = len(names)
    pairs = list(itertools.combinations(range(n), 2))
    k = np.pi * radii[0] ** 2 / max(len(s) for s in sets.values())
    target = {(i, j): k * len(sets[names[i]] & sets[names[j]]) for i, j in pairs}

    def loss(p):
        cen = p.reshape(-1, 2)
        err = 0.0
        for (i, j), t in target.items():
            d = float(np.hypot(*(cen[i] - cen[j])))
            e = (lens_area(radii[i], radii[j], d) - t) / max(t, 0.04)
            err += min(e * e, 400.0)
        return err

    # 以最大集合为枢纽做解析初值
    big = int(np.argmax(radii))
    best = None
    rng = np.random.default_rng(3)
    others = [i for i in range(n) if i != big]
    for t in range(40):
        p0 = np.zeros(2 * n)
        base = rng.uniform(0, 2 * np.pi)
        for m, i in enumerate(others):
            d = solve_d(radii[big], radii[i], target[tuple(sorted((big, i)))])
            a = base + rng.uniform(0, 2 * np.pi) if t else base + 2 * np.pi * m / len(others)
            p0[2 * i:2 * i + 2] = [d * np.cos(a), d * np.sin(a)]
        res = optimize.minimize(loss, p0, method="Nelder-Mead",
                                options={"maxiter": 12000, "adaptive": True,
                                         "fatol": 1e-7, "xatol": 1e-6})
        if best is None or res.fun < best.fun:
            best = res
    return best.x.reshape(-1, 2)


# ---------------------------------------------------------------- 绘制
def draw(names, sets, radii, cen, stem: Path):
    n = len(names)
    pad = 0.16
    x0 = min(cen[i][0] - radii[i] for i in range(n)) - pad
    x1 = max(cen[i][0] + radii[i] for i in range(n)) + pad
    y0 = min(cen[i][1] - radii[i] for i in range(n)) - pad - 0.22
    y1 = max(cen[i][1] + radii[i] for i in range(n)) + pad
    w, h = x1 - x0, y1 - y0
    fig = plt.figure(figsize=(w * 1.35, h * 1.35), dpi=(110 if PREVIEW else 300),
                     facecolor="white")
    ax = fig.add_axes([0.01, 0.01, 0.98, 0.98])
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.axis("off")

    cols = SOLID_COLORS if STYLE == "solid" else COLORS
    if STYLE == "solid":
        for i in range(n):
            ax.add_patch(Circle(cen[i], radii[i], facecolor=cols[i % len(cols)],
                                alpha=0.80, edgecolor="none", zorder=2 + i))
    else:
        for i in range(n):
            ax.add_patch(Circle(cen[i], radii[i], facecolor=cols[i % len(cols)],
                                alpha=0.15, edgecolor="none", zorder=2 + i))
        for i in range(n):
            ax.add_patch(Circle(cen[i], radii[i], facecolor="none",
                                edgecolor=cols[i % len(cols)], lw=2.6, zorder=2.5 + i))

    # 标签放在该组"独有"区域的中心；若无独有区则放圆心
    for i in range(n):
        only = set(sets[names[i]])
        for j in range(n):
            if j != i:
                only -= sets[names[j]]
        xs = np.linspace(cen[i][0] - radii[i], cen[i][0] + radii[i], 160)
        ys = np.linspace(cen[i][1] - radii[i], cen[i][1] + radii[i], 160)
        X, Y = np.meshgrid(xs, ys)
        code = np.zeros(X.shape, np.int16)
        for j in range(n):
            code |= (((X - cen[j][0]) ** 2 + (Y - cen[j][1]) ** 2) <= radii[j] ** 2
                     ).astype(np.int16) << j
        m = code == (1 << i)
        if m.sum() > 40:
            dt = ndimage.distance_transform_edt(m)
            iy, ix = np.unravel_index(int(np.argmax(dt)), dt.shape)
            tx, ty = X[iy, ix], Y[iy, ix]
        else:
            tx, ty = cen[i]
        if STYLE == "solid":
            tx, ty = cen[i]
            fs, stroke = 8.5, 1.8
        else:
            vx, vy = tx - cen[i][0], ty - cen[i][1]
            dist = np.hypot(vx, vy)
            lim = 0.52 * radii[i]
            if dist > lim and dist > 0:
                tx, ty = cen[i][0] + vx / dist * lim, cen[i][1] + vy / dist * lim
            fs, stroke = 11.5, 2.6
        ax.text(tx, ty, names[i], ha="center", va="center", fontsize=fs,
                color="#1A1A1A" if STYLE == "solid" else "#333333", zorder=30,
                path_effects=[pe.withStroke(linewidth=stroke, foreground="white")])

    if STYLE != "solid":
        ax.text(x1 - 0.07, y0 + 0.06,
                "circle area prop. to set size | n = " + ", ".join(f"{len(sets[k])}" for k in names),
                ha="right", va="bottom", fontsize=7.5, color="#8a8a8a", style="italic")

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
    n = len(names)
    sizes = np.array([len(sets[k]) for k in names], float)
    radii = np.sqrt(sizes / sizes.max())
    cen = fit(names, sets, radii)
    print("分组:", dict(zip(names, sizes.astype(int))))
    for i, j in itertools.combinations(range(n), 2):
        d = np.hypot(*(cen[i] - cen[j]))
        print(f"  {names[i]}∩{names[j]}: 实际 {len(sets[names[i]] & sets[names[j]])}  "
              f"图形重叠面积 {lens_area(radii[i], radii[j], d):.3f}")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"set": k, "size": len(v)} for k, v in sets.items()]
                 ).to_csv(OUTDIR / f"{BASENAME}_集合大小.csv", index=False, encoding="utf-8-sig")
    draw(names, sets, radii, cen, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
