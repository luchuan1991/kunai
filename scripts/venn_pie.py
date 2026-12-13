# -*- coding: utf-8 -*-
"""韦恩饼图（Venn-Pie）平台卡片复现

输入：Excel 工作表，2 组（4 列）或 3 组（6 列），每两列为一组：
      第一列 = 分子/样本 ID，第二列 = log2(Fold Change)
逻辑：|log2FC| >= LFC_CUT 的条目进入该组集合；分区内按方向计数
      UP (log2FC > 0) / DOWN (log2FC < 0) / CONFLICT (多组方向不一致)
输出：PNG(300dpi,RGB) / PDF / SVG / TIF 四件套 + 分区统计 CSV
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle, Rectangle, Wedge

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

# ---------------------------------------------------------------- 参数
XLSX = Path(__file__).resolve().parents[1] / "data/venn/韦恩饼图.xlsx"
OUTDIR = Path(r"D:/kunai/figures/韦恩饼图_平台复现")
BASENAME = "韦恩饼图_三组交集上下调"
LFC_CUT = 1.0          # |log2FC| 阈值，改为 0 则仅按符号判定
SHOW_CONFLICT = True   # 无冲突时是否仍保留灰色图例

# 配色：与平台卡片取自同一组基色（alpha=0.5 叠加后与原图一致）
SET_COLORS = ["#FD2D63", "#2D63FD", "#2DFD63"]      # 粉 / 蓝 / 绿
UP_C, DOWN_C, CONF_C = "#E60D0D", "#5A03B4", "#727074"
TXT_GRAY = "#4D4D4D"

R = 1.0            # 集合圆半径（数据单位）
D = 0.86           # 圆心间距（相对半径）
PIE_R = 0.205 * R  # 小饼半径
GRID = 600         # 代表点搜索网格


# ---------------------------------------------------------------- 读取
def load_groups(path: Path) -> tuple[list[str], dict[str, dict[str, float]]]:
    df = pd.read_excel(path, header=None)
    header = df.iloc[0].tolist()
    ncol = 0
    for c in range(df.shape[1]):
        if pd.notna(header[c]):
            ncol += 1
    if ncol not in (4, 6):
        sys.exit(f"列数必须为 4 或 6，实际有效列 {ncol}")

    names, groups = [], {}
    for i in range(0, ncol, 2):
        sub = df.iloc[1:, [i, i + 1]].dropna()
        sub.columns = ["g", "v"]
        sub["v"] = pd.to_numeric(sub["v"], errors="coerce")
        sub = sub.dropna()
        name = str(header[i]).strip()
        names.append(name)
        groups[name] = dict(zip(sub["g"].astype(str), sub["v"].astype(float)))
    return names, groups


def build_sets(groups: dict[str, dict[str, float]], cut: float) -> dict[str, dict[str, float]]:
    return {k: {g: v for g, v in d.items() if abs(v) >= cut} for k, d in groups.items()}


# ---------------------------------------------------------------- 统计
def region_stats(names, sets):
    rows = []
    for r in range(1, len(names) + 1):
        for combo in itertools.combinations(names, r):
            others = [n for n in names if n not in combo]
            reg = set(sets[combo[0]])
            for c in combo[1:]:
                reg &= set(sets[c])
            for o in others:
                reg -= set(sets[o])
            up = dn = cf = 0
            for g in reg:
                signs = {np.sign(sets[c][g]) for c in combo}
                if len(signs) > 1:
                    cf += 1
                elif next(iter(signs)) > 0:
                    up += 1
                else:
                    dn += 1
            rows.append({"region": " ∩ ".join(combo), "n": len(reg),
                         "UP": up, "DOWN": dn, "CONFLICT": cf,
                         "sets": combo})
    return rows


# ---------------------------------------------------------------- 几何
def centers_for(n: int) -> np.ndarray:
    if n == 3:
        # 第 1 组左下、第 2 组右下、第 3 组正上（与平台卡片布局一致）
        return np.array([[-D / 2, -D / (2 * np.sqrt(3))],
                         [D / 2, -D / (2 * np.sqrt(3))],
                         [0.0, D / np.sqrt(3)]])
    if n == 2:
        return np.array([[-D / 2, 0.0], [D / 2, 0.0]])
    raise ValueError(n)


def region_mask(px, py, combo, n, centers):
    m = np.ones(np.shape(px), dtype=bool)
    for i in range(n):
        ins = (px - centers[i][0]) ** 2 + (py - centers[i][1]) ** 2 <= R ** 2
        m &= ins if i in combo else ~ins
    return m


def rep_points(centers: np.ndarray, n: int) -> dict[tuple, tuple | None]:
    """为每个分区找小饼圆心：保证半径 PIE_R 的圆完整落在分区内，且尽量靠近分区形心。"""
    g = 240
    xs = np.linspace(-1.5, 1.5, g)
    ys = np.linspace(-1.4, 1.6, g)
    X, Y = np.meshgrid(xs, ys)
    ang = np.linspace(0, 2 * np.pi, 60, endpoint=False)
    out = {}
    for r in range(1, n + 1):
        for combo in itertools.combinations(range(n), r):
            m = region_mask(X, Y, combo, n, centers)
            if not m.any():
                out[combo] = None
                continue
            cx0, cy0 = X[m].mean(), Y[m].mean()
            for scale in (1.06, 0.9, 0.7, 0.5):
                rr = PIE_R * scale
                ok = np.ones_like(m)
                for a in ang:
                    ok &= region_mask(X + rr * np.cos(a), Y + rr * np.sin(a), combo, n, centers)
                if ok.any():
                    yy, xx = np.where(ok)
                    d = np.hypot(X[yy, xx] - cx0, Y[yy, xx] - cy0)
                    k = int(np.argmin(d))
                    out[combo] = (float(X[yy[k], xx[k]]), float(Y[yy[k], xx[k]]))
                    break
            else:  # 分区过小，退回形心
                out[combo] = (float(cx0), float(cy0))
    return out


# ---------------------------------------------------------------- 绘图
def draw(rows, names, path_stem):
    n = len(names)
    centers = centers_for(n)
    reps = rep_points(centers, n)
    stat = {tuple(names.index(x) for x in r["region"].split(" ∩ ")): r for r in rows}

    fig = plt.figure(figsize=(7.4, 5.4), dpi=300, facecolor="white")
    ax = fig.add_axes([0.005, 0.0, 0.70, 1.0])
    ax.set_xlim(-1.46, 1.46)
    ax.set_ylim(-1.30, 1.53)
    ax.set_aspect("equal")
    ax.axis("off")

    # 集合圆（按列序叠放，与平台一致：后画的在上）
    for i, (cx, cy) in enumerate(centers):
        ax.add_patch(Circle((cx, cy), R, facecolor=SET_COLORS[i % 3],
                            edgecolor="black", linewidth=1.05, alpha=0.5, zorder=1 + i))

    # 各分区小饼
    for combo, pt in reps.items():
        if pt is None:
            continue
        r = stat.get(tuple(combo))
        if r is None or r["n"] == 0:
            continue
        vals = [r["UP"], r["DOWN"], r["CONFLICT"]]
        cols = [UP_C, DOWN_C, CONF_C]
        total = sum(vals)
        theta = 90.0
        for v, c in zip(vals, cols):
            if v == 0:
                continue
            ext = -360.0 * v / total
            ax.add_patch(Wedge(pt, PIE_R, theta + ext, theta, width=None,
                               facecolor=c, edgecolor="black", linewidth=0.55, zorder=30))
            theta += ext
        ax.add_patch(Circle(pt, PIE_R, facecolor="none", edgecolor="black",
                            linewidth=0.7, zorder=31))
        # 数字：置于各扇形中角处；单一扇形时居中
        nonzero = [i for i, v in enumerate(vals) if v > 0]
        single = len(nonzero) == 1
        theta = 90.0
        for v, c in zip(vals, cols):
            if v == 0:
                continue
            ext = -360.0 * v / total
            mid = np.deg2rad(theta + ext / 2)
            tx = pt[0] + (0.0 if single else 0.55 * PIE_R * np.cos(mid))
            ty = pt[1] + (0.0 if single else 0.55 * PIE_R * np.sin(mid))
            ax.text(tx, ty, str(v), ha="center", va="center", fontsize=5.4,
                    color="black", zorder=32)
            theta += ext

    # 图例
    axl = fig.add_axes([0.715, 0.28, 0.27, 0.44])
    axl.set_xlim(0, 1)
    axl.set_ylim(0, 1)
    axl.axis("off")
    y = 0.97
    axl.text(0.0, y, "Group", fontsize=9.5, color=TXT_GRAY, va="top")
    y -= 0.115
    for i, nm in enumerate(names):
        axl.add_patch(Rectangle((0.0, y - 0.045), 0.075, 0.075,
                                facecolor=SET_COLORS[i % 3], alpha=0.5, edgecolor="none"))
        axl.text(0.115, y - 0.008, nm, fontsize=8.8, color=TXT_GRAY, va="center")
        y -= 0.105
    y -= 0.06
    axl.text(0.0, y, "UPDOWN", fontsize=9.5, color=TXT_GRAY, va="top")
    y -= 0.115
    for lab, c in (("UP", UP_C), ("DOWN", DOWN_C), ("CONFLICT", CONF_C)):
        axl.add_patch(Rectangle((0.005, y - 0.035), 0.062, 0.062,
                                facecolor=c, edgecolor="none"))
        axl.text(0.115, y - 0.002, lab, fontsize=8.8, color=TXT_GRAY, va="center")
        y -= 0.105

    OUTDIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(path_stem.with_suffix(".png"), dpi=300, facecolor="white", transparent=False)
    fig.savefig(path_stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(path_stem.with_suffix(".svg"), facecolor="white")
    fig.savefig(path_stem.with_suffix(".tif"), dpi=300, facecolor="white",
                pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)

    # 去 alpha 通道，统一为 RGB（投稿要求）
    from PIL import Image
    for ext, kw in ((".png", {"dpi": (300, 300)}),
                    (".tif", {"dpi": (300, 300), "compression": "tiff_lzw"})):
        f = path_stem.with_suffix(ext)
        Image.open(f).convert("RGB").save(f, **kw)


def main():
    names, groups = load_groups(XLSX)
    sets = build_sets(groups, LFC_CUT)
    rows = region_stats(names, sets)
    print(f"log2FC 阈值 |x| >= {LFC_CUT}")
    print(f"集合规模: " + ", ".join(f"{k}={len(v)}" for k, v in sets.items()))
    for r in rows:
        print(f"  {r['region']:<58} n={r['n']:>4}  UP={r['UP']:>4}  DOWN={r['DOWN']:>4}  CONFLICT={r['CONFLICT']:>4}")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{k: v for k, v in r.items() if k != "sets"} for r in rows]).to_csv(
        OUTDIR / f"{BASENAME}_分区统计.csv", index=False, encoding="utf-8-sig")
    draw(rows, names, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
