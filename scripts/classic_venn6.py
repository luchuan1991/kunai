# -*- coding: utf-8 -*-
"""经典韦恩图（6 组星形 asterisk 版式）平台卡片复现

输入：宽数据（每列一组，元素 ID）或长数据（两列：元素 / 分组）
输出：星形韦恩图 + "Size of each list" 条形图 + shared-by-k 统计条
      PNG(300dpi,RGB) / PDF / SVG / TIF

说明：6 组星形版式（jvenn 风格）为"准韦恩图"，能表达的成员组合是环上
      连续的一段（单组、相邻两组、相邻三组…）；非连续的组合（如 A∩D）
      无法画出，脚本会在控制台、CSV 和图注中显式列出。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import matplotlib.patheffects as pe
from matplotlib.patches import Polygon, Rectangle
from scipy import ndimage

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WIDE = Path(__file__).resolve().parents[1] / "data/venn/Classic韦恩图宽数据.xlsx"
LONG = Path(__file__).resolve().parents[1] / "data/venn/Classic韦恩图长数据.xlsx"
USE_LONG = False
OUTDIR = Path(r"D:/kunai/figures/Classic韦恩图_平台复现")
BASENAME = "经典韦恩图_六组星形"
PREVIEW = False
NOTE_MISSING = True          # 图内注明版式无法显示的分区

L, W, D = 1.02, 0.30, 0.085   # 花瓣长、基部半宽、基部后移
GRID = 1400

LETTERS = list("ABCDEF")
COLORS = ["#FF003F", "#FF00BF", "#2D2DFD", "#39DF00", "#FF7300", "#57F9F3"]
ALPHA = 0.5
ANG0 = 60.0                  # 花瓣实际朝向 = 90 + ANG0，随后每片递减 60°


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
        names = [str(c) for c in df.columns]
        sets = {str(c): set(df[c].dropna().astype(str)) for c in df.columns}
    return names, sets


def mask_table(sets):
    members: dict[str, set[int]] = {}
    for i, nm in enumerate(sets):
        for e in sets[nm]:
            members.setdefault(e, set()).add(i)
    counts: dict[tuple, int] = {}
    for idx in members.values():
        key = tuple(sorted(idx))
        counts[key] = counts.get(key, 0) + 1
    return members, counts


# ---------------------------------------------------------------- 几何
def triangles(n, L=L, W=W, D=D, ang0=ANG0):
    polys = []
    for k in range(n):
        a = np.deg2rad(ang0 - 60 * k)
        rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        polys.append(np.array([[0, L], [-W, -D], [W, -D]]) @ rot.T)
    return polys


def rasterize(polys, g=GRID, lim=1.30):
    xs = np.linspace(-lim, lim, g)
    ys = np.linspace(-lim, lim, g)
    X, Y = np.meshgrid(xs, ys)
    code = np.zeros((g, g), np.int16)
    with np.errstate(divide="ignore", invalid="ignore"):
        for i, p in enumerate(polys):
            m = np.zeros((g, g), bool)
            for k in range(3):
                x1, y1 = p[k]
                x2, y2 = p[(k + 1) % 3]
                m ^= ((y1 > Y) != (y2 > Y)) & (X < (x2 - x1) * (Y - y1) / (y2 - y1) + x1)
            code |= m.astype(np.int16) << i
    return X, Y, code, 2 * lim / (g - 1)


def find_cells(X, Y, code, unit):
    """返回每个成员组合的最大连通块：面积、内含最大圆圆心与半径。"""
    cells = []
    for c in np.unique(code):
        if c == 0:
            continue
        m = code == c
        lab, nlab = ndimage.label(m)
        if nlab == 0:
            continue
        sizes = ndimage.sum(m, lab, range(1, nlab + 1))
        k = int(np.argmax(sizes)) + 1
        if sizes[k - 1] < 40:
            continue
        sub = lab == k
        dt = ndimage.distance_transform_edt(sub)
        iy, ix = np.unravel_index(int(np.argmax(dt)), dt.shape)
        yy, xx = np.where(sub)
        cells.append({"mask": tuple(i for i in range(8) if c >> i & 1),
                      "area": float(sizes[k - 1]) * unit ** 2,
                      "x": float(X[iy, ix]), "y": float(Y[iy, ix]),
                      "r_in": float(dt[iy, ix]) * unit,
                      "cx": float(X[yy, xx].mean()), "cy": float(Y[yy, xx].mean())})
    return cells


# ---------------------------------------------------------------- 绘制
def draw(names, sets, counts, stem: Path):
    n = len(names)
    polys = triangles(n)
    X, Y, code, unit = rasterize(polys)
    cells = find_cells(X, Y, code, unit)
    lookup = {c["mask"]: c for c in cells}

    fig = plt.figure(figsize=(6.6, 7.8), dpi=(110 if PREVIEW else 300), facecolor="white")
    ax = fig.add_axes([0.03, 0.335, 0.62, 0.650])
    ax.set_xlim(-1.20, 1.20)
    ax.set_ylim(-1.20, 1.20)
    ax.set_aspect("equal")
    ax.axis("off")

    for i, p in enumerate(polys):
        ax.add_patch(Polygon(p, closed=True, facecolor=COLORS[i], alpha=ALPHA,
                             edgecolor=COLORS[i], linewidth=0.45, joinstyle="miter",
                             zorder=2 + i))
    for i, p in enumerate(polys):
        ax.text(p[0][0] * 1.045, p[0][1] * 1.045, LETTERS[i], color=COLORS[i],
                fontsize=11.5, ha="center", va="center", zorder=60)

    leaders = []
    for mask, cnt in counts.items():
        cell = lookup.get(mask)
        if cell is None:
            continue
        if cnt > 0:
            if cell["r_in"] >= 0.024:
                ax.text(cell["x"], cell["y"], str(cnt), fontsize=6.6, color="black",
                        ha="center", va="center", zorder=70,
                        path_effects=[pe.withStroke(linewidth=1.6, foreground="white")])
            else:
                leaders.append((cell, cnt))
        elif cell["r_in"] >= 0.05:
            ax.text(cell["x"], cell["y"], "0", fontsize=6.4, color="#b3b3b3",
                    ha="center", va="center", zorder=70,
                    path_effects=[pe.withStroke(linewidth=1.4, foreground="white")])

    if leaders:
        leaders.sort(key=lambda t: np.arctan2(t[0]["cy"], t[0]["cx"]))
        for cell, cnt in leaders:
            a = np.arctan2(cell["cy"], cell["cx"])
            d = cell["r_in"] + 0.15
            ax.annotate(str(cnt), xy=(cell["cx"], cell["cy"]),
                        xytext=(cell["cx"] + d * np.cos(a), cell["cy"] + d * np.sin(a)),
                        fontsize=6.8, color="black", ha="center", va="center", zorder=75,
                        path_effects=[pe.withStroke(linewidth=1.6, foreground="white")],
                        arrowprops=dict(arrowstyle="-", color="#a8a8a8", lw=0.5,
                                        shrinkA=1, shrinkB=2, connectionstyle="arc3,rad=0"))

    # ---- 条形图
    axb = fig.add_axes([0.13, 0.163, 0.47, 0.098])
    sizes = [len(sets[nm]) for nm in names]
    ymax = max(sizes)
    top = ymax * 1.20
    axb.set_xlim(-0.65, n - 0.35)
    axb.set_ylim(0, top)
    for i, s in enumerate(sizes):
        axb.bar(i, s, width=0.58, color=COLORS[i], alpha=0.60,
                edgecolor=COLORS[i], linewidth=1.1, zorder=3)
        axb.text(i, s * 0.96, str(s), ha="center", va="top",
                 color="white", fontsize=9.2, fontweight="bold", zorder=4)
    axb.set_xticks(range(n))
    axb.set_xticklabels(LETTERS[:n], fontsize=9.5)
    axb.set_yticks([0, ymax / 2, ymax])
    axb.set_yticklabels(["0", f"{ymax/2:g}", f"{ymax:g}"], fontsize=8.2)
    axb.tick_params(axis="both", length=3, width=0.8, colors="#333333", pad=2)
    for sp in ("top", "right"):
        axb.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        axb.spines[sp].set_linewidth(1.0)
        axb.spines[sp].set_color("#333333")
    axb.annotate("", xy=(-0.65, top), xytext=(-0.65, ymax * 1.02),
                 arrowprops=dict(arrowstyle="-|>", color="#333333", lw=1.0, mutation_scale=9))
    axb.annotate("", xy=(n - 0.34, 0), xytext=(n - 0.72, 0),
                 arrowprops=dict(arrowstyle="-|>", color="#333333", lw=1.0, mutation_scale=9))
    axb.set_title("Size of each list", fontsize=10.2, style="italic", pad=6, color="#222222")

    # ---- shared-by-k 统计条
    fig.text(0.125, 0.122,
             "Number of elements: specific (1) or shared by 2, 3, ... lists",
             fontsize=9.2, style="italic", color="#222222", ha="left", va="center")
    axt = fig.add_axes([0.13, 0.048, 0.47, 0.042])
    axt.set_xlim(0, 1)
    axt.set_ylim(0, 1)
    axt.axis("off")
    ktot: dict[int, int] = {}
    for mask, cnt in counts.items():
        ktot[len(mask)] = ktot.get(len(mask), 0) + cnt
    ks = [k for k in range(n, 0, -1) if ktot.get(k, 0) > 0]
    tot = sum(ktot[k] for k in ks) or 1
    x = 0.0
    for k in ks:
        w = ktot[k] / tot
        axt.add_patch(Rectangle((x, 0.45), w, 0.38, facecolor="#cbb7c9",
                                edgecolor="#8f7d8e", linewidth=0.8))
        if w > 0.05:
            axt.text(x + w / 2, 0.645, str(ktot[k]), ha="center", va="center",
                     color="white", fontsize=8.6, fontweight="bold")
            axt.text(x + w / 2, 0.25, str(k), ha="center", va="center",
                     color="#222222", fontsize=8.4)
        else:
            axt.text(x + w / 2, 0.25, f"{k} ({ktot[k]})", ha="center", va="center",
                     color="#222222", fontsize=7.8)
        x += w
    axt.plot([0, 1], [0.43, 0.43], color="#333333", lw=0.9)

    # ---- 图例
    axl = fig.add_axes([0.695, 0.50, 0.29, 0.22])
    axl.set_xlim(0, 1)
    axl.set_ylim(0, 1)
    axl.axis("off")
    for i, nm in enumerate(names):
        yy = 0.94 - i * 0.16
        axl.add_patch(Rectangle((0.02, yy - 0.048), 0.09, 0.09,
                                facecolor=COLORS[i], alpha=ALPHA, edgecolor="none"))
        axl.text(0.17, yy, f"{LETTERS[i]}   {nm}", fontsize=9.0, color="#333333", va="center")

    # ---- 版式局限注记
    if NOTE_MISSING:
        miss = [(m, c) for m, c in counts.items() if c > 0 and m not in lookup]
        if miss:
            txt = ";  ".join(f"{'∩'.join(LETTERS[i] for i in m)} = {c}" for m, c in miss)
            fig.text(0.03, 0.312, f"Regions not displayable in this layout: {txt}",
                     fontsize=7.2, color="#8a8a8a", ha="left", va="center", style="italic")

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
    members, counts = mask_table(sets)
    polys = triangles(len(names))
    X, Y, code, unit = rasterize(polys)
    avail = {c["mask"] for c in find_cells(X, Y, code, unit)}
    print("分组:", {k: len(v) for k, v in sets.items()})
    print("元素总数:", len(members))
    for mask, c in sorted(counts.items(), key=lambda kv: (-len(kv[0]), kv[0])):
        print("  ", "+".join(LETTERS[i] for i in mask), c,
              "" if mask in avail else "  <- 版式不可显示")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"region": "+".join(LETTERS[i] for i in m), "n": c,
                   "shown_in_figure": m in avail}
                  for m, c in sorted(counts.items(), key=lambda kv: (-len(kv[0]), kv[0]))]
                 ).to_csv(OUTDIR / f"{BASENAME}_分区统计.csv", index=False, encoding="utf-8-sig")
    draw(names, sets, counts, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
