# -*- coding: utf-8 -*-
"""Euler 韦恩图（面积成比例、圆拟合）平台卡片复现

思路：用 4 个圆拟合数据里各分区的元素数（面积 ∝ 数量），
      网格光栅化后用 Nelder-Mead 最小化"几何面积 - 目标面积"的绝对差和；
      标注写数据算出的精确百分比（与平台一致：字母 + 百分比 / 仅百分比）。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

import itertools
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle
from scipy import ndimage, optimize

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/Euler韦恩图宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/Euler韦恩图长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/Euler韦恩图_平台复现")
BASENAME = "Euler韦恩图_面积成比例"
PREVIEW = False

BASE_COLORS = ["#21976B", "#1F53B5", "#1F0BFF", "#D95F02"]   # alpha 0.5 叠白底后的观感与平台接近
ALPHA = 0.5
GRID = 180
LIM = 3.2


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
    members: dict[str, set[str]] = {}
    for nm, els in sets.items():
        for e in els:
            members.setdefault(e, set()).add(nm)
    counts: dict[tuple, int] = {}
    for combo in members.values():
        key = tuple(sorted(combo))
        counts[key] = counts.get(key, 0) + 1
    return members, counts


# ---------------------------------------------------------------- 拟合
def region_masks(grid_xy, circles):
    """返回每个像素的成员组合码"""
    code = np.zeros(grid_xy[0].shape, np.int16)
    for i, (x, y, r) in enumerate(circles):
        inside = (grid_xy[0] - x) ** 2 + (grid_xy[1] - y) ** 2 <= r * r
        code |= inside.astype(np.int16) << i
    return code


def areas(code, pixel_area, n):
    keys = []
    for k in range(1, 1 << n):
        keys.append(k)
    counts = np.bincount(code.ravel(), minlength=1 << n)
    return {k: counts[k] * pixel_area for k in keys}


def fit_circles(targets: dict[int, float], n: int, seed=0, union_area=11.0, g=GRID):
    """targets: 区域码 -> 目标面积（归一化，和=1）。拟合时固定总面积 union_area。"""
    xs = np.linspace(-LIM, LIM, g)
    ys = np.linspace(-LIM, LIM, g)
    X, Y = np.meshgrid(xs, ys)
    pixel_area = (xs[1] - xs[0]) * (ys[1] - ys[0])
    target_arr = np.zeros(1 << n)
    for k, v in targets.items():
        target_arr[k] = v

    def unpack(p):
        return [(p[3 * i], p[3 * i + 1], abs(p[3 * i + 2])) for i in range(n)]

    wgt = np.array([0.0] + [1.0 / np.sqrt(max(target_arr[k], 0.02)) for k in range(1, 1 << n)])

    def loss(p):
        cir = unpack(p)
        a = areas(region_masks((X, Y), cir), pixel_area, n)
        tot = sum(a.values()) or 1e-9
        err = 0.0
        for k in range(1, 1 << n):
            err += wgt[k] * abs(a[k] / tot - target_arr[k])
        err += 2.0 * abs(tot - union_area) / union_area          # 控制整体尺度
        for x, y, r in cir:                                      # 越界/过小惩罚
            err += 0.5 * max(0.0, 0.22 - r)
            err += 0.5 * max(0.0, abs(x) + r - LIM) + 0.5 * max(0.0, abs(y) + r - LIM)
        return err

    rng = np.random.default_rng(seed)
    best = None
    for trial in range(16):
        p0 = []
        for i in range(n):
            k = (i + 1) / (n + 1) * 2 * np.pi
            rad = np.sqrt(max(targets.get(1 << i, 0.02), 0.02) * union_area / np.pi)
            p0 += [1.5 * np.cos(k) + rng.normal(0, 0.4),
                   1.5 * np.sin(k) + rng.normal(0, 0.4),
                   rad * (0.8 + 0.4 * rng.random())]
        res = optimize.minimize(loss, np.array(p0), method="Nelder-Mead",
                                options={"maxiter": 12000, "xatol": 1e-4, "fatol": 1e-5,
                                         "adaptive": True})
        if best is None or res.fun < best.fun:
            best = res
    # 细网格抛光
    g2 = 320
    xs1 = np.linspace(-LIM, LIM, g2)
    ys1 = np.linspace(-LIM, LIM, g2)
    X1, Y1 = np.meshgrid(xs1, ys1)
    pa1 = (xs1[1] - xs1[0]) ** 2
    def loss_fine(p):
        cir = unpack(p)
        a = areas(region_masks((X1, Y1), cir), pa1, n)
        tot = sum(a.values()) or 1e-9
        err = 0.0
        for k in range(1, 1 << n):
            err += wgt[k] * abs(a[k] / tot - target_arr[k])
        err += 2.0 * abs(tot - union_area) / union_area
        for x, y, r in cir:
            err += 0.5 * max(0.0, 0.22 - r)
            err += 0.5 * max(0.0, abs(x) + r - LIM) + 0.5 * max(0.0, abs(y) + r - LIM)
        return err
    res2 = optimize.minimize(loss_fine, best.x, method="Nelder-Mead",
                             options={"maxiter": 4000, "xatol": 1e-5, "fatol": 1e-6,
                                      "adaptive": True})
    if res2.fun < best.fun:
        best = res2
    cir = unpack(best.x)
    # 用更细网格复核
    xs2 = np.linspace(-LIM, LIM, 480)
    ys2 = np.linspace(-LIM, LIM, 480)
    X2, Y2 = np.meshgrid(xs2, ys2)
    pa2 = (xs2[1] - xs2[0]) * (ys2[1] - ys2[0])
    return cir, best.fun, (X2, Y2, pa2)


# ---------------------------------------------------------------- 绘制
def draw(names, counts, circles, stem: Path):
    n = len(names)
    xs = np.linspace(-LIM, LIM, GRID)
    ys = xs
    X, Y = np.meshgrid(xs, ys)
    code = region_masks((X, Y), circles)
    pa = (xs[1] - xs[0]) ** 2

    # 短名：去掉公用前缀（SampleA -> A）
    pref = "Sample" if all(nm.startswith("Sample") for nm in names) else ""
    short = {nm: (nm[len(pref):] if pref else nm) for nm in names}

    # 视图按圆的并集裁剪
    x0 = min(cx - r for cx, cy, r in circles) - 0.12
    x1 = max(cx + r for cx, cy, r in circles) + 0.12
    y0 = min(cy - r for cx, cy, r in circles) - 0.12
    y1 = max(cy + r for cx, cy, r in circles) + 0.12
    w, h = x1 - x0, y1 - y0
    fig = plt.figure(figsize=(w * 1.05, h * 1.05), dpi=(110 if PREVIEW else 300),
                     facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.axis("off")

    for i, (cx, cy, r) in enumerate(circles):
        ax.add_patch(Circle((cx, cy), r, facecolor=BASE_COLORS[i % 4], alpha=ALPHA,
                            edgecolor="black", linewidth=1.0, zorder=2 + i))

    total = sum(counts.values())
    unit = 1.0                      # 数据单位 = 1 英寸
    items = []
    for mask, cnt in counts.items():
        bits = sum(1 << names.index(s) for s in mask)
        m = code == bits
        if not m.any():
            continue
        dt = ndimage.distance_transform_edt(m)
        iy, ix = np.unravel_index(int(np.argmax(dt)), dt.shape)
        area = float(m.sum()) * pa
        pct = 100.0 * cnt / total
        txt = f"{pct:.0f} %"
        if len(mask) == 1:
            txt = f"{short[mask[0]]}\n{txt}"
        lines = txt.count("\n") + 1
        fs = 11.0 if area > 1.2 else (10.0 if area > 0.6 else 9.0)
        if len(mask) == 1:
            fs += 1.0
        items.append({"x": X[iy, ix], "y": Y[iy, ix], "txt": txt, "fs": fs,
                      "area": area, "lines": lines})

    items.sort(key=lambda d: -d["area"])
    placed = []
    for it in items:
        bw = 0.52 * (it["fs"] / 72.0) * max(len(l) for l in it["txt"].split("\n"))
        bh = 1.15 * (it["fs"] / 72.0) * it["lines"]
        cands = [(0, 0)] + [(dx, dy) for dy in (0.10, -0.10, 0.20, -0.20, 0.32, -0.32)
                            for dx in (0, 0.14, -0.14, 0.26, -0.26, 0.40, -0.40)]
        best = None
        for dx, dy in cands:
            px, py = it["x"] + dx, it["y"] + dy
            if all(abs(px - q[0]) > (bw + q[2]) / 2 + 0.03 or
                   abs(py - q[1]) > (bh + q[3]) / 2 + 0.03 for q in placed):
                best = (px, py, dx, dy)
                break
        if best is None:
            best = (it["x"], it["y"], 0, 0)
        px, py, dx, dy = best
        placed.append((px, py, bw, bh))
        if abs(dx) + abs(dy) > 0.05:
            ax.annotate(it["txt"], xy=(it["x"], it["y"]), xytext=(px, py),
                        ha="center", va="center", fontsize=it["fs"], color="black",
                        zorder=40, linespacing=1.3,
                        arrowprops=dict(arrowstyle="-", color="#8a8a8a", lw=0.6,
                                        shrinkA=2, shrinkB=2))
        else:
            ax.text(px, py, it["txt"], ha="center", va="center", fontsize=it["fs"],
                    color="black", zorder=40, linespacing=1.3)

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
    members, counts = region_counts(sets)
    n = len(names)
    total = sum(counts.values())
    print("分组:", {k: len(v) for k, v in sets.items()}, "并集:", total)
    targets = {}
    for combo, c in counts.items():
        bits = sum(1 << names.index(s) for s in combo)
        targets[bits] = c / total
        print(f"  {'∩'.join(combo):<8} n={c:<3} {100*c/total:5.1f}%")
    circles, fun, (X, Y, pa) = fit_circles(targets, n)
    print("拟合残差(总面积占比):", round(fun, 4))
    geo = areas(region_masks((X, Y), circles), pa, n)
    gt = sum(geo.values()) or 1.0
    for combo, c in sorted(counts.items(), key=lambda kv: -len(kv[0])):
        bits = sum(1 << names.index(s) for s in combo)
        print(f"  {'∩'.join(combo):<8} 目标 {100*c/total:5.1f}%  图形 {100*geo[bits]/gt:5.1f}%")
    print("圆参数:", [(round(x, 2), round(y, 2), round(r, 2)) for x, y, r in circles])

    OUTDIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for combo, c in sorted(counts.items(), key=lambda kv: (-len(kv[0]), kv[0])):
        bits = sum(1 << names.index(s) for s in combo)
        rows.append({"region": "∩".join(combo), "n": c, "pct": round(100 * c / total, 1),
                     "fit_pct": round(100 * geo[bits] / gt, 1)})
    pd.DataFrame(rows).to_csv(OUTDIR / f"{BASENAME}_分区统计.csv", index=False,
                              encoding="utf-8-sig")
    draw(names, counts, circles, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
