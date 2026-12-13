# -*- coding: utf-8 -*-
"""Edwards 五组韦恩图（圆 + 双圆角矩形 + 横向双瓣 + 四瓣）平台卡片复现

5 个形状均按"轮廓线 + 白底"绘制（与卡片一致），区域数字用数据精确计数。
形状参数经过搜索，保证数据的 9 个非空分区都能落位；该版式为非比例、非严格
韦恩图，32 种组合中只有 27 种在几何上存在，缺失组合会在图注与 CSV 中列出。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle, FancyBboxPatch
from scipy import ndimage

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/Edwards韦恩图宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/Edwards韦恩图长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/Edwards韦恩图_平台复现")
BASENAME = "Edwards韦恩图_五组"
PREVIEW = False
NOTE_MISSING = True

# 形状参数（单位：中心圆半径 = 1）
R1 = 1.17
RECT2 = (0.03, 1.64, -1.20, 1.34)      # G2: x0,x1,y0,y1
RECT3 = (-1.64, 1.73, -1.38, -0.17)    # G3
D4, R4 = 1.33, 1.05                    # G4: 左右双瓣
D5, R5 = 1.20, 0.60                    # G5: 四瓣（中心方形补实）
CORE = 0.68                            # G5 中心圆盘半径（补实中心，避免方块尖角）

COLORS = {1: "#3E8E58", 2: "#7FB2DC", 4: "#EE9AA0", 8: "#CBD96B", 16: "#F0A85A"}
NAMES = ["Group1", "Group2", "Group3", "Group4", "Group5"]
GRID = 1100
LIM = 2.62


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
    members: dict[str, set[int]] = {}
    for i, nm in enumerate(sets):
        for e in sets[nm]:
            members.setdefault(e, set()).add(i)
    counts: dict[int, int] = {}
    for idx in members.values():
        code = sum(1 << i for i in idx)
        counts[code] = counts.get(code, 0) + 1
    return members, counts


# ---------------------------------------------------------------- 几何
def shape_masks(X, Y):
    m = {}
    m[1] = X ** 2 + Y ** 2 <= R1 ** 2
    x0, x1, y0, y1 = RECT2
    m[2] = (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)
    x0, x1, y0, y1 = RECT3
    m[4] = (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)
    m[8] = ((X - D4) ** 2 + Y ** 2 <= R4 ** 2) | ((X + D4) ** 2 + Y ** 2 <= R4 ** 2)
    m[16] = (((X) ** 2 + (Y - D5) ** 2 <= R5 ** 2) | ((X) ** 2 + (Y + D5) ** 2 <= R5 ** 2) |
             ((X - D5) ** 2 + Y ** 2 <= R5 ** 2) | ((X + D5) ** 2 + Y ** 2 <= R5 ** 2) |
             (X ** 2 + Y ** 2 <= CORE ** 2))
    return m


def code_grid(X, Y):
    code = np.zeros(X.shape, np.int16)
    for k, mk in shape_masks(X, Y).items():
        code |= mk.astype(np.int16) * k
    return code


# ---------------------------------------------------------------- 绘制
def draw(names, counts, stem: Path):
    xs = np.linspace(-LIM, LIM, GRID)
    X, Y = np.meshgrid(xs, xs)
    masks = shape_masks(X, Y)
    code = code_grid(X, Y)
    pa = (xs[1] - xs[0]) ** 2

    # 依内容包围盒定画布（右侧留图例位）
    bx0 = min(RECT3[0], -D4 - R4, -R1) - 0.12
    bx1 = max(RECT2[1], RECT3[1], D4 + R4, R1) + 0.12
    by0 = min(RECT3[2], -D5 - R5, -R1) - 0.12
    by1 = max(RECT2[3], D5 + R5, R1) + 0.12
    w_in = (bx1 - bx0) * 1.0
    h_in = (by1 - by0) * 1.0
    fig = plt.figure(figsize=(w_in + 1.55, h_in + 0.25), dpi=(110 if PREVIEW else 300),
                     facecolor="white")
    ax = fig.add_axes([0.01, 0.02, w_in / (w_in + 1.55), 0.96])
    ax.set_xlim(bx0, bx1)
    ax.set_ylim(by0, by1)
    ax.set_aspect("equal")
    ax.axis("off")

    # 轮廓：圆、圆角矩形、双瓣/四瓣用轮廓多边形描边，避免内部接缝
    ax.add_patch(Circle((0, 0), R1, facecolor="none", edgecolor=COLORS[1], lw=1.3, zorder=5))
    for rect_key, wn in ((2, RECT2), (4, RECT3)):
        x0, x1, y0, y1 = wn
        ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0,
                                    boxstyle="round,pad=0,rounding_size=0.18",
                                    facecolor="none", edgecolor=COLORS[rect_key],
                                    lw=1.3, zorder=4))
    for k in (8, 16):
        tmp = plt.figure()
        tcs = plt.contour(xs, xs, masks[k].astype(float), levels=[0.5])
        seg = max(tcs.allsegs[0], key=len)
        plt.close(tmp)
        ax.plot(seg[:, 0], seg[:, 1], color=COLORS[k], lw=1.3, zorder=6,
                solid_joinstyle="round")

    total = sum(counts.values())
    # 区域数字
    for k in np.unique(code):
        if k == 0:
            continue
        m = code == k
        lab, n = ndimage.label(m)
        if n == 0:
            continue
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        j = int(np.argmax(sizes)) + 1
        if sizes[j - 1] * pa < 0.004:
            continue
        sub = lab == j
        dt = ndimage.distance_transform_edt(sub)
        iy, ix = np.unravel_index(int(np.argmax(dt)), dt.shape)
        v = counts.get(int(k), 0)
        if v > 0:
            ax.text(X[iy, ix], Y[iy, ix], str(v), fontsize=12, color="black",
                    ha="center", va="center", zorder=30)
        else:
            ax.text(X[iy, ix], Y[iy, ix], "0", fontsize=8, color="#b9b9b9",
                    ha="center", va="center", zorder=30)

    # 图例（比把组名挤在形状边缘更清晰）
    axl = fig.add_axes([(w_in + 0.20) / (w_in + 1.55), 0.30, 1.25 / (w_in + 1.55), 0.40])
    axl.set_xlim(0, 1)
    axl.set_ylim(0, 1)
    axl.axis("off")
    for i, (k, nm) in enumerate(zip((1, 2, 4, 8, 16), NAMES)):
        yy = 0.90 - i * 0.18
        axl.plot([0.02, 0.16], [yy, yy], color=COLORS[k], lw=1.6, solid_capstyle="round")
        axl.text(0.24, yy, nm, fontsize=10.5, color="#333333", va="center")

    if NOTE_MISSING:
        miss = [k for k, v in counts.items() if v > 0 and not (code == k).any()]
        if miss:
            txt = ";  ".join("∩".join(NAMES[i] for i in range(len(names)) if k >> i & 1) +
                             f" = {counts[k]}" for k in miss)
            fig.text(0.02, 0.015, f"Not drawable in this layout: {txt}", fontsize=7.5,
                     color="#8a8a8a", style="italic")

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
    xs = np.linspace(-LIM, LIM, 400)
    X, Y = np.meshgrid(xs, xs)
    code = code_grid(X, Y)
    print("分组:", {k: len(v) for k, v in sets.items()}, "并集:", len(members))
    for k, c in sorted(counts.items(), key=lambda kv: (-len(bin(kv[0])) if False else -kv[1])):
        lbl = "∩".join(names[i] for i in range(len(names)) if k >> i & 1)
        print(f"  {lbl:<28} n={c:<3} {'OK' if (code == k).any() else '<- 版式无法显示'}")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for k, c in counts.items():
        rows.append({"region": "∩".join(names[i] for i in range(len(names)) if k >> i & 1),
                     "n": c, "shown_in_figure": bool((code == k).any())})
    pd.DataFrame(rows).to_csv(OUTDIR / f"{BASENAME}_分区统计.csv", index=False,
                              encoding="utf-8-sig")
    draw(names, counts, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
